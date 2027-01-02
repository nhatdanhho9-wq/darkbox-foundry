"""Accounts & Roles wizard: live status, safe import, device code, TOML save, hot reload."""
import json
import tempfile
import threading
import tomllib
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.web import create_hud_server


class AccountsWizard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.profiles = self.root / "iso-profiles"
        self.home.mkdir()
        self.profiles.mkdir()
        (self.home / ".codex").mkdir()
        (self.home / ".codex" / "auth.json").write_text('{"access_token":"codex-demo-token"}', encoding="utf-8")
        (self.home / ".ssh").mkdir()
        (self.home / ".ssh" / "id_ed25519").write_text("PRIVATE-SSH-KEY", encoding="utf-8")
        (self.home / ".aws").mkdir()
        (self.home / ".aws" / "credentials").write_text("aws_secret_access_key=nope", encoding="utf-8")
        self.options = prepare_demo(self.root / "demo")
        self.cfg = self.root / "foundry.toml"
        self.cfg.write_text(
            "\n".join([
                "[foundry]",
                'name = "keep-me"',
                'backend = "local"',
                'judge_backend = "host"',
                "",
                "[environment]",
                "gpu = false",
                'extra_env = { PYTHONUNBUFFERED = "1" }',
                "",
                "[[tools]]",
                'name = "python-runtime"',
                'kind = "cli"',
                'description = "kept tool"',
                "",
                "[ssh]",
                'host = "198.51.100.20"',
                'user = "foundry"',
                "port = 22",
                'remote_workspace = "/workspace"',
                'remote_arsenal = "/opt/evo-arsenal"',
                "",
                "[[builders]]",
                'id = "Old-Codex"',
                'adapter = "codex"',
                'profile_dir = "~/.darkbox-profiles/codex-main"',
                "",
            ]),
            encoding="utf-8",
        )

    def serve(self, **overrides):
        options = dict(self.options)
        options.update(overrides)
        server = create_hud_server(
            port=0,
            home_dir=self.home,
            profiles_root=self.profiles,
            **options,
        )
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return f"http://127.0.0.1:{server.server_port}"

    def call(self, base, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = Request(base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=15) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            raw = exc.read().decode()
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"error": raw}
            return exc.code, payload

    def _queue_during_worker(self, endpoint):
        from time import monotonic, sleep
        from darkbox_foundry.demo import demo_turn

        entered, release = threading.Event(), threading.Event()

        def hold_turn(*args, **kwargs):
            entered.set()
            if not release.wait(12):
                raise TimeoutError("Test did not release the worker")
            return demo_turn(*args, **kwargs)

        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host",
                          executor=hold_turn, max_rounds=1)
        original = self.cfg.read_bytes()
        _, before = self.call(base, "/api/live")
        vendor = {"adapter": "agy", "assignment_mode": "per_slot",
                  "profile_dirs": ["~/one", "~/two", "~/review", "~/advice"],
                  "slot_assignments": {"~/one": "builder_primary", "~/two": "builder_primary",
                                       "~/review": "judge_primary", "~/advice": "advisor"}}
        try:
            code, result = self.call(base, endpoint, {"project_epoch": before["project_epoch"]})
            self.assertEqual(code, 200, result)
            self.assertTrue(entered.wait(6), result)
            for model in ("first", "last"):
                vendor["model"] = model
                code, result = self.call(base, "/api/accounts/save", {"vendors": [vendor]})
                self.assertEqual(code, 200, result)
                self.assertTrue(result["ok"])
                self.assertTrue(result["queued"])
                self.assertFalse(result["saved_to_disk"])
                self.assertIn("auto-save to foundry.toml", result["message"])
            code, bad = self.call(base, "/api/accounts/save", {"vendors": [vendor, vendor]})
            self.assertEqual(code, 400, bad)
            self.assertIn("Duplicate", bad["error"])
            self.assertEqual(original, self.cfg.read_bytes())
            for path in ("/api/live", "/api/accounts"):
                _, pending = self.call(base, path)
                self.assertTrue(pending["pending_roles_save"])
                self.assertEqual([row["id"] for row in pending["builders"]],
                                 [row["id"] for row in before["builders"]])
            # Preserve unrelated edits made while the queue is waiting.
            with self.cfg.open("a", encoding="utf-8") as stream:
                stream.write('\n[custom]\nflag = true\n')
        finally:
            release.set()
            deadline = monotonic() + 12
            while (live := self.call(base, "/api/live")[1])["running"] and monotonic() < deadline:
                sleep(.03)
        self.assertFalse(live["running"])
        self.assertFalse(live["pending_roles_save"])
        self.assertFalse(live["worker_error"])
        saved = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertTrue(saved["custom"]["flag"])
        for key, count in (("builders", 2), ("judges", 1)):
            self.assertEqual([r["model"] for r in saved[key]], ["last"] * count)
            self.assertEqual([r["id"] for r in live[key]], [r["id"] for r in saved[key]])
        self.assertEqual(saved["advisor"]["adapter"], "agy")
        self.assertEqual(live["advisor"], "agy")
        self.assertFalse(self.call(base, "/api/accounts")[1]["pending_roles_save"])

    def test_pending_roles_after_full_run(self):
        self._queue_during_worker("/api/start")

    def test_pending_roles_after_judge_only(self):
        self._queue_during_worker("/api/judge")

    def test_queued_write_failure_preserves_roster_and_allows_retry(self):
        from time import monotonic, sleep

        active = threading.Event()
        active.set()
        base = self.serve(backend="local", external_running=active, config_path=self.cfg, ui_language="vi")
        before = self.call(base, "/api/live")[1]
        payload = {"vendors": [{"adapter": "agy", "builder": True, "profile_dirs": ["~/one"]}]}
        code, result = self.call(base, "/api/accounts/save", payload)
        self.assertEqual(code, 200, result)
        self.assertEqual(result["message"], "Đã xếp hàng đổi vai trò — sẽ tự lưu vào foundry.toml "
                                            "và áp dụng ngay khi lượt này kết thúc.")
        original = self.cfg.read_bytes()
        self.cfg.write_text("[broken", encoding="utf-8")
        active.clear()
        deadline = monotonic() + 4
        while (live := self.call(base, "/api/live")[1])["pending_roles_save"] and monotonic() < deadline:
            sleep(.03)
        self.assertIn("Could not save queued roles", live["roles_save_error"])
        self.assertEqual(self.cfg.read_bytes(), b"[broken")
        self.assertEqual([row["id"] for row in before["builders"]], [row["id"] for row in live["builders"]])
        self.cfg.write_bytes(original)
        code, result = self.call(base, "/api/accounts/save", payload)
        self.assertEqual(code, 200, result)
        self.assertTrue(result["saved_to_disk"])
        self.assertFalse(result["accounts"]["roles_save_error"])

    def test_pending_demo_roles_never_write_config(self):
        from time import monotonic, sleep

        active = threading.Event()
        active.set()
        base = self.serve(external_running=active, config_path=self.cfg, ui_language="vi")
        original = self.cfg.read_bytes()
        code, result = self.call(base, "/api/accounts/save", {
            "vendors": [{"adapter": "agy", "builder": True, "profile_dirs": ["~/one"]}]})
        self.assertEqual(code, 200, result)
        self.assertTrue(result["queued"])
        self.assertIn("bộ nhớ", result["message"])
        active.clear()
        deadline = monotonic() + 4
        while self.call(base, "/api/accounts")[1]["pending_roles_save"] and monotonic() < deadline:
            sleep(.03)
        live = self.call(base, "/api/live")[1]
        self.assertEqual([row["adapter"] for row in live["builders"]], ["agy"])
        self.assertEqual(original, self.cfg.read_bytes())

    def test_demo_lists_five_clis_and_device_login_without_writing_host_files(self):
        base = self.serve()
        html = urlopen(base + "/", timeout=15).read().decode()
        self.assertIn("Accounts &amp; Roles", html)
        self.assertIn("Not logged in", html)
        self.assertIn("Open Live App", html)
        code, data = self.call(base, "/api/accounts")
        self.assertEqual(code, 200)
        self.assertTrue(data["demo"])
        self.assertEqual([v["adapter"] for v in data["vendors"]], ["codex", "agy", "claude", "grok", "opencode"])
        by_name = {v["adapter"]: v for v in data["vendors"]}
        self.assertEqual(by_name["codex"]["status"], "connected")
        self.assertEqual(by_name["agy"]["status"], "not_logged_in")
        self.assertFalse(by_name["opencode"]["supports_judge"])
        self.assertIn("OpenCode", by_name["opencode"]["judge_warning"])
        code, login = self.call(base, "/api/accounts/connect", {
            "action": "device_login", "adapter": "codex", "slot_dir": "~/.darkbox-profiles/codex-main",
        })
        self.assertEqual(code, 200)
        self.assertTrue(login["demo"])
        session = login["session"]
        self.assertEqual(session["verification_url"], "https://auth.openai.com/codex/device")
        self.assertEqual(len(session["user_code"]), 9)
        self.assertNotIn("PRIVATE-SSH-KEY", json.dumps(login))
        code, imported = self.call(base, "/api/accounts/connect", {"action": "import_home", "adapter": "codex"})
        self.assertEqual(code, 200)
        self.assertFalse(any(self.profiles.rglob("*")))
        self.assertIn("host files untouched", imported["message"])
        code, cmd = self.call(base, "/api/accounts/connect", {"action": "login_command", "adapter": "opencode"})
        self.assertEqual(cmd["login_cmd"], "opencode auth login")

    def test_save_preserves_other_sections_reloads_roster_and_refuses_host_opencode_judge(self):
        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host", builders=[], judges=[])
        code, denied = self.call(base, "/api/accounts/save", {
            "copilot_adapter": "",
            "vendors": [{
                "adapter": "opencode",
                "builder": True,
                "judge": True,
                "profile_dirs": ["~/.darkbox-profiles/opencode-main"],
            }],
        })
        self.assertEqual(code, 400)
        self.assertIn("OpenCode", denied["error"])
        self.assertIn('id = "Old-Codex"', self.cfg.read_text(encoding="utf-8"))

        code, saved = self.call(base, "/api/accounts/save", {
            "copilot_adapter": "agy",
            "vendors": [
                {
                    "adapter": "codex",
                    "builder": True,
                    "judge": True,
                    "profile_dirs": ["~/.darkbox-profiles/codex-main", "~/.darkbox-profiles/codex-slot-2", "~/review"],
                    "role_profiles": {"builder": ["~/.darkbox-profiles/codex-main", "~/.darkbox-profiles/codex-slot-2"],
                                      "judge": ["~/review"]},
                    "model": "gpt-6.3-astra",
                    "focus": "blind_user_trial",
                },
                {
                    "adapter": "claude",
                    "builder": True,
                    "judge": False,
                    "profile_dirs": ["~/.darkbox-profiles/claude-main"],
                },
                {
                    "adapter": "agy",
                    "builder": False,
                    "judge": True,
                    "profile_dirs": ["~/.darkbox-profiles/agy-main", "~/advice"],
                    "role_profiles": {"judge": ["~/.darkbox-profiles/agy-main"], "copilot": ["~/advice"]},
                    "model": "gemini-4-neon-xhigh",
                },
            ],
        })
        self.assertEqual(code, 200, saved)
        self.assertTrue(saved["saved_to_disk"])
        parsed = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(parsed["foundry"]["name"], "keep-me")
        self.assertEqual(parsed["environment"]["extra_env"]["PYTHONUNBUFFERED"], "1")
        self.assertEqual(parsed["tools"][0]["name"], "python-runtime")
        self.assertEqual(parsed["ssh"]["host"], "198.51.100.20")
        self.assertEqual(parsed["ssh"]["remote_workspace"], "/workspace")
        self.assertEqual({row["id"] for row in parsed["builders"]}, {"Agent-Codex", "Agent-Claude"})
        self.assertEqual(parsed["builders"][0]["profile_dirs"][1], "~/.darkbox-profiles/codex-slot-2")
        self.assertEqual(parsed["advisor"]["adapter"], "agy")
        self.assertEqual(parsed["judges"][0]["focus"], "blind_user_trial")
        self.assertNotIn(".ssh", self.cfg.read_text(encoding="utf-8"))

        code, live = self.call(base, "/api/live")
        self.assertEqual({b["id"] for b in live["builders"]}, {"Agent-Codex", "Agent-Claude"})
        self.assertEqual(live["copilot"], "agy")
        code, accounts = self.call(base, "/api/accounts")
        codex = next(v for v in accounts["vendors"] if v["adapter"] == "codex")
        self.assertEqual(codex["roles"]["builder"], True)
        self.assertIn("~/.darkbox-profiles/codex-slot-2", codex["profile_dirs"])

    def test_same_vendor_peers_and_role_specific_failovers_survive_save(self):
        from darkbox_foundry.adapters import AgentSpec

        base = self.serve(
            backend="local", config_path=self.cfg, judge_backend="host",
            builders=[AgentSpec("First", "codex", "~/first", model="fast"),
                      AgentSpec("Second", "codex", "~/second", model="large")],
            judges=[AgentSpec("Trial", "codex", "~/trial", focus="blind_user_trial", model="review")],
            copilot={"adapter": "codex", "profile_dir": "~/pilot", "model": "chat"},
        )
        code, state = self.call(base, "/api/accounts")
        self.assertEqual(code, 200)
        vendor = next(v for v in state["vendors"] if v["adapter"] == "codex")
        self.assertEqual(vendor["role_profiles"], {
            "builder": ["~/first", "~/second"], "judge": ["~/trial"], "copilot": ["~/pilot"],
        })
        vendor["profile_dirs"].append("~/backup")
        vendor["role_profiles"]["builder"].append("~/backup")
        vendor["profile_dirs"].append("~/pilot-backup")
        vendor["role_profiles"]["copilot"].append("~/pilot-backup")
        code, saved = self.call(base, "/api/accounts/save", state)
        self.assertEqual(code, 200, saved)
        parsed = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual([(b["id"], b["model"]) for b in parsed["builders"]],
                         [("First", "fast"), ("Second", "large")])
        self.assertEqual(parsed["builders"][0]["profile_dirs"], ["~/first", "~/backup"])
        self.assertEqual(parsed["builders"][1]["profile_dir"], "~/second")
        self.assertEqual(parsed["judges"], [{"id": "Trial", "adapter": "codex", "model": "review",
                                             "profile_dir": "~/trial", "focus": "blind_user_trial"}])
        self.assertEqual(parsed["advisor"]["model"], "chat")
        self.assertEqual(parsed["advisor"]["profile_dirs"], ["~/pilot", "~/pilot-backup"])
        self.assertEqual(saved["slot_validation"]["builder_slots"], 2)
        original = self.cfg.read_bytes()
        code, state = self.call(base, "/api/accounts")
        code, saved = self.call(base, "/api/accounts/save", state)
        self.assertEqual(code, 200, saved)
        self.assertEqual(self.cfg.read_bytes(), original)

    def test_overlap_including_aliases_and_backups_rejected_before_save(self):
        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host")
        original = self.cfg.read_bytes()
        for alias in ("~/build", str(self.home / "build"), "~/build/nested"):
            code, result = self.call(base, "/api/accounts/save", {
                "vendors": [{"adapter": "codex", "builder": True, "judge": True,
                             "profile_dirs": ["~/build", "~/judge", alias],
                             "role_profiles": {"builder": ["~/build"], "judge": ["~/judge", alias]}}],
            })
            self.assertEqual(code, 400, result)
            self.assertIn("separate profile", result["error"])
            self.assertEqual(original, self.cfg.read_bytes())
        code, result = self.call(base, "/api/accounts/save", {
            "copilot_adapter": "codex", "vendors": [{"adapter": "codex", "builder": True}],
        })
        self.assertEqual(code, 400, result)
        self.assertIn("Command Advisor", result["error"])
        self.assertEqual(original, self.cfg.read_bytes())

    def test_saved_pools_select_only_their_own_host_and_docker_slots(self):
        from darkbox_foundry import advisor
        from darkbox_foundry.adapters import ExecResult, build_command_and_env, run_with_failover
        from darkbox_foundry.cli import _parse_specs

        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host")
        pools = {role: [str(self.profiles / f"{role}-{n}") for n in (1, 2)]
                 for role in ("builder", "judge", "copilot")}
        code, saved = self.call(base, "/api/accounts/save", {
            "copilot_adapter": "codex", "vendors": [{
                "adapter": "codex", "builder": True, "judge": True,
                "profile_dirs": sum(pools.values(), []), "role_profiles": pools,
            }],
        })
        self.assertEqual(code, 200, saved)
        parsed = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        specs = {"builder": _parse_specs(parsed["builders"])[0], "judge": _parse_specs(parsed["judges"])[0],
                 "copilot": advisor.configure(parsed["advisor"])}
        for role, spec in specs.items():
            seen = []

            def check_slot(slot, prompt, cwd):
                seen.append(slot.profile_dir)
                readonly = role != "builder"
                _, env = build_command_and_env(slot, prompt, cwd, read_only=readonly)
                self.assertEqual(env["HOME"], slot.profile_dir)
                self.assertEqual(env["CODEX_HOME"], slot.profile_dir)
                args, _ = build_command_and_env(slot, prompt, cwd, read_only=readonly, backend="docker",
                                                judge_backend="docker", allow_oauth_egress=True)
                self.assertEqual([a for a in args if a.endswith(":/profile:ro")],
                                 [slot.profile_dir + ":/profile:ro"])
                retry = len(seen) == 1
                return ExecResult(not retry, 75 if retry else 0, "", "", 0.01, retry, [])

            self.assertTrue(run_with_failover(check_slot, spec, "check", self.root).ok)
            self.assertEqual(seen, pools[role])

    def test_invalid_role_profile_rejected_before_disk_write(self):
        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host")
        original = self.cfg.read_bytes()
        for pool in ([], ["~/unlisted"]):
            code, result = self.call(base, "/api/accounts/save", {
                "vendors": [{"adapter": "codex", "builder": True, "profile_dirs": ["~/first"],
                             "role_profiles": {"builder": pool}}],
            })
            self.assertEqual(code, 400, result)
            self.assertEqual(self.cfg.read_bytes(), original)

    def test_import_home_copies_vendor_oauth_and_skips_ssh_and_aws(self):
        base = self.serve(backend="local", config_path=self.cfg)
        code, imported = self.call(base, "/api/accounts/connect", {"action": "import_home", "adapter": "codex"})
        self.assertEqual(code, 200, imported)
        copied = self.profiles / "codex-main" / "auth.json"
        self.assertTrue(copied.is_file())
        self.assertIn("codex-demo-token", copied.read_text(encoding="utf-8"))
        self.assertFalse((self.profiles / ".ssh").exists())
        self.assertFalse(any(path.name == "id_ed25519" for path in self.profiles.rglob("*")))
        self.assertFalse(any(path.name == "credentials" and ".aws" in path.parts for path in self.profiles.rglob("*")))
        blob = json.dumps(imported)
        self.assertNotIn("PRIVATE-SSH-KEY", blob)
        self.assertNotIn("aws_secret_access_key", blob)

    def test_real_codex_device_login_subprocess_ansi_and_slot_guard(self):
        import subprocess
        import sys
        import time
        from darkbox_foundry import accounts

        sample = (
            "\x1b[1mOpen \x1b[36mhttps://auth.openai.com/codex/device\x1b[0m\n"
            "Enter code: \x1b[1;32mW7K2-9PQ4X\x1b[0m\n"
        )
        self.assertEqual(
            accounts.parse_device_auth_output(sample),
            ("https://auth.openai.com/codex/device", "W7K2-9PQ4X"),
        )
        for bad in ("~", "~/.darkbox-profiles/../escape", "/tmp/outside-root"):
            with self.assertRaises(ValueError):
                accounts.resolve_isolated_slot_dir(
                    bad, adapter="codex", profiles_root=self.profiles, home_dir=self.home
                )

        fake_codex = self.root / "fake_codex.py"
        fake_codex.write_text(
            "import os, pathlib, sys, time\n"
            "assert sys.argv[1:3] == ['login', '--device-auth']\n"
            "print('Open https://auth.openai.com/codex/device', flush=True)\n"
            "print('Enter code: ABCD-12345', flush=True)\n"
            "time.sleep(0.12)\n"
            "home = pathlib.Path(os.environ['CODEX_HOME'])\n"
            "home.mkdir(parents=True, exist_ok=True)\n"
            "(home / 'auth.json').write_text('{\"access_token\":\"codex-device-9999\"}', encoding='utf-8')\n"
            "print('Logged in', flush=True)\n",
            encoding="utf-8",
        )

        def fake_popen(cmd, **kwargs):
            return subprocess.Popen([sys.executable, str(fake_codex), *cmd[1:]], **kwargs)

        dev_mgr = accounts.DeviceLoginManager(
            profiles_root=self.profiles,
            home_dir=self.home,
            which_fn=lambda name: f"/usr/bin/{name}" if name == "codex" else None,
            popen_fn=fake_popen,
        )
        base = self.serve(backend="local", config_path=self.cfg, device_manager=dev_mgr)
        target_slot = str(self.profiles / "codex-slot-2")
        code, dev = self.call(
            base,
            "/api/accounts/connect",
            {"action": "device_login", "adapter": "codex", "slot_dir": target_slot},
        )
        self.assertEqual(code, 200, dev)
        sess = dev["session"]
        self.assertEqual(sess["verification_url"], "https://auth.openai.com/codex/device")
        self.assertEqual(sess["user_code"], "ABCD-12345")
        logged_in = bool(sess["logged_in"])
        for _ in range(30):
            if logged_in:
                break
            time.sleep(0.05)
            _, polled = self.call(base, f"/api/accounts?session_id={sess['session_id']}")
            logged_in = bool((polled.get("session") or {}).get("logged_in"))
        self.assertTrue(logged_in, "Codex device login did not poll to logged_in")
        self.assertTrue((self.profiles / "codex-slot-2" / "auth.json").is_file())

    def test_hot_reloaded_copilot_works_after_accounts_save(self):
        from unittest.mock import patch
        from darkbox_foundry import advisor
        from darkbox_foundry.adapters import ExecResult

        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host")
        code, saved = self.call(
            base,
            "/api/accounts/save",
            {
                "copilot_adapter": "codex",
                "vendors": [
                    {
                        "adapter": "codex",
                        "builder": True,
                        "judge": True,
                        "profile_dirs": ["~/build", "~/review", "~/advice"],
                        "role_profiles": {"builder": ["~/build"], "judge": ["~/review"], "copilot": ["~/advice"]},
                    },
                    {
                        "adapter": "agy",
                        "builder": True,
                        "judge": True,
                        "profile_dirs": ["~/agy-build", "~/agy-review"],
                        "role_profiles": {"builder": ["~/agy-build"], "judge": ["~/agy-review"]},
                    },
                ],
            },
        )
        self.assertEqual(code, 200, saved)

        seen = []

        def fake_exec(spec, prompt, cwd, **kwargs):
            seen.append((spec.adapter, kwargs.get("judge_backend")))
            return ExecResult(True, 0, "Host Command Advisor hot-reloaded cleanly.", "", 0.02, False, [])

        with patch.object(advisor, "run_agent_local", fake_exec):
            code, cp = self.call(base, "/api/copilot", {"message": "Verify hot reload"})
        self.assertEqual(code, 200, cp)
        self.assertEqual(cp["label"], "codex")
        self.assertEqual(cp["reply"], "Host Command Advisor hot-reloaded cleanly.")
        self.assertEqual(seen, [("codex", "host")])

    def test_hud_distinguishes_idle_status_from_login_counts_and_keeps_mobile_modal_labels(self):
        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host")
        html = urlopen(base + "/", timeout=15).read().decode("utf-8")
        self.assertIn("'HUD idle'", html)
        self.assertIn('id="accountPill"', html)
        self.assertIn('id="profileStatus"', html)
        self.assertIn("selected profiles with login", html)
        self.assertIn("No Advisor</label>", html)
        self.assertIn("Choose Command Advisor from a role menu", html)
        self.assertIn("Nhập từ $HOME vào", html)
        self.assertIn("esc(v.default_slot)", html)
        # Both shells display escaped text with soft wrap points. Copy must
        # receive the original command, without any of the display markup.
        self.assertIn("const fmtCmd=s=>esc(s).replace(", html)
        for command, builder in (("cmd", "slotLoginCommand"), ("psCmd", "slotLoginCommandPs")):
            self.assertIn(f"const {command}={builder}(v,p)", html)
            self.assertIn("<code>${fmtCmd(" + command + ")}</code>", html)
            self.assertIn(f"copyText({command},", html)
        self.assertNotIn("data-copy-cmd=", html)
        self.assertIn("$('copilotNoneRadio').disabled=!advisorAd", html)
        self.assertNotIn('<span class="short-role">None</span>', html)
        self.assertIn(".acc-cmd,.acc-cmd code{font-size:15px", html)
        self.assertIn("CLI ${idx+1} of ${d.vendors.length}", html)
        self.assertIn("#accountsSummary{grid-column:1/-1;grid-row:1;font-size:13px", html)
        self.assertIn("data-slot-assign", html)
        self.assertIn("data-device-slot", html)
        self.assertIn("data-copy-slot-cmd", html)

    def test_parallel_same_vendor_peers_scale_up_backup_validate_and_scale_down(self):
        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host")
        original = self.cfg.read_bytes()

        # Reject 2 parallel builders with only 1 profile slot.
        code, bad = self.call(base, "/api/accounts/save", {
            "copilot_adapter": "",
            "vendors": [{
                "adapter": "codex",
                "builder": True,
                "judge": False,
                "peer_counts": {"builder": 2, "judge": 0},
                "profile_dirs": ["~/.darkbox-profiles/codex-main"],
                "role_profiles": {"builder": ["~/.darkbox-profiles/codex-main"]},
            }],
        })
        self.assertEqual(code, 400, bad)
        self.assertIn("at least 2 separate codex profiles", bad["error"])
        self.assertEqual(self.cfg.read_bytes(), original)

        # Reject sibling overlap across 2 parallel Codex builders.
        code, overlap = self.call(base, "/api/accounts/save", {
            "copilot_adapter": "",
            "vendors": [{
                "adapter": "codex",
                "builder": True,
                "judge": False,
                "peer_counts": {"builder": 2, "judge": 0},
                "profile_dirs": ["~/codex-a", "~/codex-a/nested"],
                "role_profiles": {"builder": ["~/codex-a", "~/codex-a/nested"]},
            }],
        })
        self.assertEqual(code, 400, overlap)
        self.assertIn("separate profile", overlap["error"])
        self.assertEqual(self.cfg.read_bytes(), original)

        # Scale up to 2 parallel OpenAI Codex builders + 1 failover backup + 2 parallel Codex judges.
        code, saved = self.call(base, "/api/accounts/save", {
            "copilot_adapter": "",
            "vendors": [{
                "adapter": "codex",
                "builder": True,
                "judge": True,
                "peer_counts": {"builder": 2, "judge": 2},
                "profile_dirs": [
                    "~/.darkbox-profiles/codex-main",
                    "~/.darkbox-profiles/codex-slot-2",
                    "~/.darkbox-profiles/codex-slot-3",
                    "~/.darkbox-profiles/codex-slot-4",
                    "~/.darkbox-profiles/codex-slot-5",
                ],
                "role_profiles": {
                    "builder": [
                        "~/.darkbox-profiles/codex-main",
                        "~/.darkbox-profiles/codex-slot-2",
                        "~/.darkbox-profiles/codex-slot-3",
                    ],
                    "judge": [
                        "~/.darkbox-profiles/codex-slot-4",
                        "~/.darkbox-profiles/codex-slot-5",
                    ],
                },
            }],
        })
        self.assertEqual(code, 200, saved)
        self.assertEqual(saved["slot_validation"]["builder_slots"], 2)
        self.assertTrue(saved["slot_validation"]["ok"])
        parsed = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(len(parsed["builders"]), 2)
        self.assertEqual(parsed["builders"][0]["profile_dirs"], [
            "~/.darkbox-profiles/codex-main",
            "~/.darkbox-profiles/codex-slot-3",
        ])
        self.assertEqual(parsed["builders"][1]["profile_dir"], "~/.darkbox-profiles/codex-slot-2")
        self.assertEqual([j["id"] for j in parsed["judges"]], ["Judge-Codex-1", "Judge-Codex-2"])
        self.assertEqual([j["profile_dir"] for j in parsed["judges"]], [
            "~/.darkbox-profiles/codex-slot-4",
            "~/.darkbox-profiles/codex-slot-5",
        ])

        code, state = self.call(base, "/api/accounts")
        self.assertEqual(code, 200)
        codex = next(v for v in state["vendors"] if v["adapter"] == "codex")
        self.assertEqual(codex["peer_counts"], {"builder": 2, "judge": 2})

        # Scale down 2 parallel judges -> 1 judge keeping both slots as failover backups.
        codex["peer_counts"]["judge"] = 1
        code, shrunk = self.call(base, "/api/accounts/save", state)
        self.assertEqual(code, 200, shrunk)
        parsed2 = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(len(parsed2["builders"]), 2)
        self.assertEqual(len(parsed2["judges"]), 1)
        self.assertEqual(parsed2["judges"][0]["id"], "Judge-Codex")
        self.assertEqual(parsed2["judges"][0]["profile_dirs"], [
            "~/.darkbox-profiles/codex-slot-4",
            "~/.darkbox-profiles/codex-slot-5",
        ])

    def test_per_slot_preserves_private_backups_and_each_peers_failover_order(self):
        def peer(name, *backups):
            return AgentSpec(name, "agy", profile_dirs=[str(self.home / p) for p in (name, *backups)])

        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host",
                          builders=[peer("agent-01"), peer("agent-03", "reserve")],
                          judges=[peer("judge-01", "x", "y"), peer("judge-03", "y", "x")],
                          advisor=None)
        for add_shared in (False, True, False):
            code, data = self.call(base, "/api/accounts")
            self.assertEqual(code, 200)
            agy = next(v for v in data["vendors"] if v["adapter"] == "agy")
            if add_shared:
                agy["profile_dirs"].append("~/new")
                agy["slot_assignments"]["~/new"] = "builder_backup"
            agy["assignment_mode"] = "per_slot"
            code, result = self.call(base, "/api/accounts/save", {"vendors": [agy]})
            self.assertEqual(code, 200, result)
            parsed = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
            extra = ["~/new"] if "~/new" in agy["profile_dirs"] else []
            self.assertEqual([row.get("profile_dirs") or [row["profile_dir"]] for row in parsed["builders"]],
                             [["~/agent-01", *extra], ["~/agent-03", "~/reserve", *extra]])
            self.assertEqual([row["profile_dirs"] for row in parsed["judges"]],
                             [["~/judge-01", "~/x", "~/y"], ["~/judge-03", "~/y", "~/x"]])
            self.assertEqual(agy["backup_for"]["~/reserve"], ["~/agent-03"])
            self.assertEqual(agy["backup_for"]["~/x"], ["~/judge-01", "~/judge-03"])
        self.assertEqual(agy["backup_for"]["~/new"], ["~/agent-01", "~/agent-03"])

    def test_per_slot_primary_and_shared_backup_pool(self):
        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host")
        original = self.cfg.read_bytes()

        # Backup without any Primary Builder for that CLI must be rejected cleanly.
        code, bad = self.call(base, "/api/accounts/save", {
            "copilot_adapter": "",
            "vendors": [{
                "adapter": "codex",
                "assignment_mode": "per_slot",
                "profile_dirs": ["~/.darkbox-profiles/codex-backup"],
                "slot_assignments": {"~/.darkbox-profiles/codex-backup": "builder_backup"},
            }],
        })
        self.assertEqual(code, 400, bad)
        self.assertIn("Primary Builder", bad["error"])
        self.assertEqual(self.cfg.read_bytes(), original)

        # 2 Primary Builders + 1 Shared Backup + 1 Primary Judge + 1 Advisor on distinct slots.
        code, saved = self.call(base, "/api/accounts/save", {
            "copilot_adapter": "codex",
            "vendors": [{
                "adapter": "codex",
                "assignment_mode": "per_slot",
                "profile_dirs": [
                    "~/.darkbox-profiles/codex-p1",
                    "~/.darkbox-profiles/codex-p2",
                    "~/.darkbox-profiles/codex-backup",
                    "~/.darkbox-profiles/codex-judge",
                    "~/.darkbox-profiles/codex-advisor",
                ],
                "slot_assignments": {
                    "~/.darkbox-profiles/codex-p1": "builder_primary",
                    "~/.darkbox-profiles/codex-p2": "builder_primary",
                    "~/.darkbox-profiles/codex-backup": "builder_backup",
                    "~/.darkbox-profiles/codex-judge": "judge_primary",
                    "~/.darkbox-profiles/codex-advisor": "advisor",
                },
            }],
        })
        self.assertEqual(code, 200, saved)
        parsed = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        # BOTH Primary Builders share codex-backup as automatic failover!
        self.assertEqual(len(parsed["builders"]), 2)
        self.assertEqual(parsed["builders"][0]["profile_dirs"], [
            "~/.darkbox-profiles/codex-p1",
            "~/.darkbox-profiles/codex-backup",
        ])
        self.assertEqual(parsed["builders"][1]["profile_dirs"], [
            "~/.darkbox-profiles/codex-p2",
            "~/.darkbox-profiles/codex-backup",
        ])
        self.assertEqual(parsed["judges"][0]["profile_dir"], "~/.darkbox-profiles/codex-judge")
        self.assertEqual(parsed["advisor"]["profile_dir"], "~/.darkbox-profiles/codex-advisor")

        # Reloading /api/accounts reflects exact primary vs backup slot_assignments.
        code, reloaded = self.call(base, "/api/accounts")
        self.assertEqual(code, 200)
        codex = next(v for v in reloaded["vendors"] if v["adapter"] == "codex")
        self.assertEqual(codex["slot_assignments"], {
            "~/.darkbox-profiles/codex-p1": "builder_primary",
            "~/.darkbox-profiles/codex-p2": "builder_primary",
            "~/.darkbox-profiles/codex-backup": "builder_backup",
            "~/.darkbox-profiles/codex-judge": "judge_primary",
            "~/.darkbox-profiles/codex-advisor": "advisor",
        })

    def test_grok_device_login_isolation_and_redacted_error_detail(self):
        import os
        import subprocess
        import sys
        import time
        from darkbox_foundry import accounts

        fake_grok = self.root / "fake_grok.py"
        fake_grok.write_text(
            "import os, pathlib, sys\n"
            "assert sys.argv[1:3] == ['login', '--device-auth']\n"
            "assert 'XAI_API_KEY' not in os.environ\n"
            "assert 'GROK_AUTH' not in os.environ\n"
            "assert 'GROK_AUTH_PATH' not in os.environ\n"
            "assert os.environ['GROK_HOME'].endswith('.grok')\n"
            "print('To sign in, open this URL in your browser:', file=sys.stderr, flush=True)\n"
            "print('  https://accounts.x.ai/oauth2/device?user_code=NC7T-3JFE', file=sys.stderr, flush=True)\n"
            "print('Waiting for authorization...', file=sys.stderr, flush=True)\n"
            "if os.environ.get('TEST_GROK_FAIL') == '1':\n"
            "    print('Error: OAuth token exchange failed: HTTP 500 Bearer secret_tok_123 xai-secretkey9876543210', file=sys.stderr, flush=True)\n"
            "    sys.exit(1)\n"
            "gdir = pathlib.Path(os.environ['GROK_HOME'])\n"
            "gdir.mkdir(parents=True, exist_ok=True)\n"
            "(gdir / 'auth.json').write_text('{\"https://auth.x.ai::cid\":{\"key\":\"tok\"}}', encoding='utf-8')\n"
            "print('Signed in', flush=True)\n",
            encoding="utf-8",
        )

        old_xai = os.environ.get("XAI_API_KEY")
        os.environ["XAI_API_KEY"] = "xai-should-not-leak-into-device-login"
        self.addCleanup(
            lambda: os.environ.__setitem__("XAI_API_KEY", old_xai)
            if old_xai is not None
            else os.environ.pop("XAI_API_KEY", None)
        )

        def fake_popen(cmd, **kwargs):
            return subprocess.Popen([sys.executable, str(fake_grok), *cmd[1:]], **kwargs)

        dev_mgr = accounts.DeviceLoginManager(
            profiles_root=self.profiles,
            home_dir=self.home,
            which_fn=lambda name: f"/usr/bin/{name}" if name == "grok" else None,
            popen_fn=fake_popen,
        )
        base = self.serve(backend="local", config_path=self.cfg, device_manager=dev_mgr)
        slot_fail = str(self.profiles / "grok-fail")
        os.environ["TEST_GROK_FAIL"] = "1"
        self.addCleanup(lambda: os.environ.pop("TEST_GROK_FAIL", None))
        code, dev = self.call(
            base,
            "/api/accounts/connect",
            {"action": "device_login", "adapter": "grok", "slot_dir": slot_fail},
        )
        self.assertEqual(code, 200, dev)
        sess = dev["session"]
        for _ in range(30):
            if sess["status"] == "failed":
                break
            time.sleep(0.05)
            _, polled = self.call(base, f"/api/accounts?session_id={sess['session_id']}")
            sess = polled.get("session") or sess
        self.assertEqual(sess["status"], "failed")
        self.assertIn("OAuth token exchange failed: HTTP 500", sess["error_detail"])
        self.assertIn("Bearer [REDACTED]", sess["error_detail"])
        self.assertNotIn("secret_tok_123", sess["message"])
        self.assertNotIn("xai-secretkey9876543210", sess["message"])

        os.environ.pop("TEST_GROK_FAIL", None)
        slot_ok = str(self.profiles / "grok-ok")
        code, dev2 = self.call(
            base,
            "/api/accounts/connect",
            {"action": "device_login", "adapter": "grok", "slot_dir": slot_ok},
        )
        self.assertEqual(code, 200, dev2)
        sess2 = dev2["session"]
        for _ in range(30):
            if sess2["logged_in"]:
                break
            time.sleep(0.05)
            _, polled2 = self.call(base, f"/api/accounts?session_id={sess2['session_id']}")
            sess2 = polled2.get("session") or sess2
        self.assertTrue(sess2["logged_in"], sess2)
        self.assertTrue((self.profiles / "grok-ok" / ".grok" / "auth.json").is_file())

    def test_inferred_profiles_root_inherits_configured_shared_directory(self):
        from darkbox_foundry import accounts

        service_home = self.root / "root-home"
        shared_root = self.root / "foundry-home" / ".darkbox-profiles"
        service_home.mkdir(parents=True)
        (shared_root / "grok-prem1" / ".grok").mkdir(parents=True)
        (shared_root / "grok-prem1" / ".grok" / "auth.json").write_text(
            '{"https://auth.x.ai::cid":{"key":"tok","email":"owner@example.com"}}',
            encoding="utf-8",
        )
        # This test exercises profile discovery. Provide quota telemetry so an
        # installed Grok CLI cannot start writing a cache during tempdir cleanup.
        (shared_root / "grok-prem1" / "quota_live.json").write_text(
            json.dumps({"h5_pct": 72, "week_pct": 65}), encoding="utf-8"
        )
        builders = [AgentSpec("Agent-Grok", "grok", str(shared_root / "grok-prem1"))]
        res_root, disp_root = accounts.infer_profiles_root(
            builders, [], None, home_dir=service_home, explicit_profiles_root=None
        )
        self.assertEqual(res_root, shared_root.resolve())
        self.assertEqual(disp_root, shared_root)

        server = create_hud_server(
            port=0,
            home_dir=service_home,
            profiles_root=None,
            **{**self.options, "backend": "local", "config_path": self.cfg, "builders": builders, "judges": []},
        )
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        base = f"http://127.0.0.1:{server.server_port}"

        code, acc = self.call(base, "/api/accounts")
        self.assertEqual(code, 200, acc)
        grok_v = next(v for v in acc["vendors"] if v["adapter"] == "grok")
        slot = next(row for row in grok_v["slots"] if row["path"].endswith("grok-prem1"))
        self.assertEqual(slot["quota"]["five_hour_pct"], 72)
        expected_prefix = shared_root.as_posix()
        self.assertTrue(grok_v["next_failover_slot"].startswith(expected_prefix + "/"), grok_v["next_failover_slot"])
        self.assertTrue(grok_v["default_slot"].startswith(expected_prefix + "/"), grok_v["default_slot"])
        # Existing shared slot resolves cleanly while host $HOME and outside paths remain blocked.
        resolved = accounts.resolve_isolated_slot_dir(
            str(shared_root / "grok-prem1"),
            adapter="grok",
            profiles_root=res_root,
            home_dir=service_home,
        )
        self.assertEqual(resolved, (shared_root / "grok-prem1").resolve())
        with self.assertRaises(ValueError):
            accounts.resolve_isolated_slot_dir(
                str(service_home), adapter="grok", profiles_root=res_root, home_dir=service_home
            )

    def test_hud_mounts_device_login_box_inline_inside_vendor_card(self):
        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host")
        html = urlopen(base + "/", timeout=15).read().decode("utf-8")
        self.assertIn('id="deviceBoxFallback"', html)
        self.assertIn("function mountDeviceBox(sess)", html)
        self.assertIn("data-slot-adapter=", html)
        self.assertIn("data-slot-path=", html)
        self.assertIn("retryDeviceLoginBtn", html)
        self.assertIn("closeDeviceBoxBtn", html)
        self.assertIn("Đăng nhập thiết bị thất bại (mã $1): $2", html)
        self.assertIn("pasteCodeForm", html)
        self.assertIn("scheduleAutoQuotaPoll", html)
        self.assertIn("data-manual-slot=", html)

    def test_agy_paste_code_and_opencode_device_login_trigger_auto_quota_callback(self):
        import subprocess
        import sys
        import time
        from darkbox_foundry import accounts

        fake_agy = self.root / "fake_agy.py"
        fake_agy.write_text(
            "import json, os, pathlib, sys\n"
            "assert sys.argv[1:3] == ['login', '--no-browser']\n"
            "print('Open this URL in a browser to sign in with Google:', flush=True)\n"
            "print('  https://accounts.google.com/o/oauth2/auth?client_id=test&state=abc123', flush=True)\n"
            "print('Paste the authorization code (or full callback URL) and press enter:', flush=True)\n"
            "code = sys.stdin.readline().strip()\n"
            "assert code == '4/0AGY-VALID-CODE'\n"
            "gdir = pathlib.Path(os.environ['HOME']) / '.gemini'\n"
            "gdir.mkdir(parents=True, exist_ok=True)\n"
            "(gdir / 'oauth_creds.json').write_text(json.dumps({'access_token': 'agy-tok'}), encoding='utf-8')\n"
            "print('Signed in', flush=True)\n",
            encoding="utf-8",
        )
        fake_oc = self.root / "fake_oc.py"
        fake_oc.write_text(
            "import json, os, pathlib, sys, time\n"
            "assert sys.argv[1:5] == ['auth', 'login', '-p', 'openai']\n"
            "print('Go to: https://auth.openai.com/codex/device', flush=True)\n"
            "print('Enter code: OC42-99ZZ', flush=True)\n"
            "time.sleep(0.1)\n"
            "odir = pathlib.Path(os.environ['HOME']) / '.local' / 'share' / 'opencode'\n"
            "odir.mkdir(parents=True, exist_ok=True)\n"
            "(odir / 'auth.json').write_text(json.dumps({'openai': {'access': 'oc-tok'}}), encoding='utf-8')\n",
            encoding="utf-8",
        )

        callbacks = []
        cb_evt = threading.Event()

        def on_ok(ad, path):
            callbacks.append((ad, path.name))
            cb_evt.set()

        def fake_popen(cmd, **kwargs):
            script = fake_agy if cmd[0].endswith("agy") else fake_oc
            return subprocess.Popen([sys.executable, str(script), *cmd[1:]], **kwargs)

        dev_mgr = accounts.DeviceLoginManager(
            profiles_root=self.profiles,
            home_dir=self.home,
            which_fn=lambda name: f"/usr/bin/{name}" if name in ("agy", "opencode") else None,
            popen_fn=fake_popen,
            on_login_success=on_ok,
        )
        base = self.serve(backend="local", config_path=self.cfg, device_manager=dev_mgr)

        # 1. AGY paste-code flow
        agy_slot = str(self.profiles / "agy-slot-2")
        code, dev = self.call(
            base,
            "/api/accounts/connect",
            {"action": "device_login", "adapter": "agy", "slot_dir": agy_slot},
        )
        self.assertEqual(code, 200, dev)
        sess = dev["session"]
        self.assertEqual(sess["login_mode"], "paste_code")
        self.assertIn("accounts.google.com/o/oauth2/auth", sess["verification_url"])
        self.assertEqual(sess["status"], "awaiting_code")

        code2, done = self.call(
            base,
            "/api/accounts/connect",
            {"action": "submit_device_code", "session_id": sess["session_id"], "code": "4/0AGY-VALID-CODE"},
        )
        self.assertEqual(code2, 200, done)
        self.assertTrue(done["session"]["logged_in"], done)
        self.assertTrue((self.profiles / "agy-slot-2" / ".gemini" / "oauth_creds.json").is_file())
        self.assertTrue(cb_evt.wait(2.0))
        self.assertIn(("agy", "agy-slot-2"), callbacks)

        # 2. OpenCode headless device-code flow
        oc_slot = str(self.profiles / "opencode-slot-2")
        code3, dev_oc = self.call(
            base,
            "/api/accounts/connect",
            {"action": "device_login", "adapter": "opencode", "slot_dir": oc_slot},
        )
        self.assertEqual(code3, 200, dev_oc)
        oc_sess = dev_oc["session"]
        self.assertEqual(oc_sess["user_code"], "OC42-99ZZ")
        for _ in range(30):
            if oc_sess["logged_in"]:
                break
            time.sleep(0.05)
            _, polled = self.call(base, f"/api/accounts?session_id={oc_sess['session_id']}")
            oc_sess = polled.get("session") or oc_sess
        self.assertTrue(oc_sess["logged_in"], oc_sess)

    def test_native_agy_and_codex_zero_token_quota_probes(self):
        import sys
        from darkbox_foundry import quota

        agy_prof = self.profiles / "agy-probe"
        agy_prof.mkdir(parents=True)
        fake_agy_cli = self.root / "fake_agy_usage.py"
        fake_agy_cli.write_text(
            "import json, sys\n"
            "assert sys.argv[1:3] == ['usage', '--json']\n"
            "print(json.dumps({'status': 'SUCCESS', 'command': {'name': 'usage', 'data': {'groups': [{'name': 'Gemini Models', 'buckets': [{'window': 'weekly', 'remaining_fraction': 0.94, 'reset_time': '2027-01-07T15:49:40Z'}, {'window': '5h', 'remaining_fraction': 0.86, 'reset_time': '2026-12-31T20:56:00Z'}]}]}}}))\n",
            encoding="utf-8",
        )
        # Wrap via small shim script executable or monkeypatch subprocess.run/Popen
        from unittest.mock import patch
        import subprocess
        orig_run = subprocess.run

        def run_shim(argv, **kwargs):
            if argv and argv[0] == "fake-agy":
                return orig_run([sys.executable, str(fake_agy_cli), *argv[1:]], **kwargs)
            return orig_run(argv, **kwargs)

        with patch.object(quota.subprocess, "run", side_effect=run_shim):
            snap = quota.probe_agy_usage(agy_prof, binary="fake-agy", timeout_sec=5.0)
        self.assertIsNotNone(snap)
        self.assertEqual(snap["h5_pct"], 86.0)
        self.assertEqual(snap["week_pct"], 94.0)
        read_back = quota.read_agy_quota(agy_prof)
        self.assertEqual(read_back["five_hour_remaining_pct"], 86.0)
        self.assertEqual(read_back["weekly_remaining_pct"], 94.0)

        # Codex zero-token app-server probe on a brand-new profile with 0 sessions
        cx_prof = self.profiles / "codex-probe"
        cx_prof.mkdir(parents=True)
        fake_cx_cli = self.root / "fake_cx_app.py"
        fake_cx_cli.write_text(
            "import json, sys\n"
            "assert sys.argv[1] == 'app-server'\n"
            "for line in sys.stdin:\n"
            "    msg = json.loads(line)\n"
            "    if msg.get('id') == 1:\n"
            "        print(json.dumps({'id': 1, 'result': {}}), flush=True)\n"
            "    elif msg.get('id') == 2:\n"
            "        print(json.dumps({'id': 2, 'result': {'rateLimits': {'primary': {'usedPercent': 18, 'windowDurationMins': 300, 'resetsAt': 1900000000}, 'secondary': {'usedPercent': 35, 'windowDurationMins': 10080, 'resetsAt': 1900100000}, 'planType': 'plus'}}}), flush=True)\n"
            "        break\n",
            encoding="utf-8",
        )
        orig_popen = subprocess.Popen

        def popen_shim(argv, **kwargs):
            if argv and argv[0] == "fake-codex":
                return orig_popen([sys.executable, str(fake_cx_cli), *argv[1:]], **kwargs)
            return orig_popen(argv, **kwargs)

        with patch.object(quota.subprocess, "Popen", side_effect=popen_shim):
            cx_snap = quota.probe_codex_rate_limits(cx_prof, binary="fake-codex", timeout_sec=5.0)
        self.assertIsNotNone(cx_snap)
        self.assertEqual(cx_snap["h5_pct"], 82.0)
        self.assertEqual(cx_snap["week_pct"], 65.0)
        cx_read = quota.read_codex_quota(cx_prof)
        self.assertEqual(cx_read["five_hour_remaining_pct"], 82.0)
        self.assertEqual(cx_read["weekly_remaining_pct"], 65.0)

    def test_clone_isolated_profile_allowlist_security_and_endpoint(self):
        import os
        from darkbox_foundry import accounts

        # 1. Codex profile with OAuth + relay config + quota + sensitive/session junk that MUST NOT be cloned
        cx_src = self.profiles / "codex-main"
        (cx_src / ".codex").mkdir(parents=True)
        (cx_src / ".codex" / "auth.json").write_text('{"tokens":{"access_token":"tok"}}', encoding="utf-8")
        (cx_src / ".codex" / "config.toml").write_text('model = "gpt-6.3-astra"\n', encoding="utf-8")
        (cx_src / "quota_live.json").write_text(
            json.dumps({"h5_pct": 88, "week_pct": 64, "updated_at": 1900000000}), encoding="utf-8"
        )
        (cx_src / ".ssh").mkdir()
        (cx_src / ".ssh" / "id_rsa").write_text("SECRET-SSH-KEY", encoding="utf-8")
        (cx_src / ".codex" / "sessions").mkdir()
        (cx_src / ".codex" / "sessions" / "old.jsonl").write_text("session-data", encoding="utf-8")

        cloned = accounts.clone_isolated_profile(
            "codex",
            str(cx_src),
            profiles_root=self.profiles,
            home_dir=self.home,
        )
        self.assertTrue(cloned["ok"])
        dst_path = cloned["target_path"]
        self.assertEqual(dst_path.name, "codex-slot-2")
        self.assertTrue((dst_path / ".codex" / "auth.json").is_file())
        self.assertTrue((dst_path / ".codex" / "config.toml").is_file())
        self.assertTrue((dst_path / "quota_live.json").is_file())
        self.assertFalse((dst_path / ".ssh").exists())
        self.assertFalse((dst_path / ".codex" / "sessions").exists())

        # Default ~/.darkbox-profiles tilde syntax + custom display_profiles_root preservation
        tilde_root = self.home / ".darkbox-profiles"
        tilde_src = tilde_root / "codex-main"
        (tilde_src / ".codex").mkdir(parents=True)
        (tilde_src / ".codex" / "auth.json").write_text('{"tokens":{"access_token":"tok"}}', encoding="utf-8")
        tilde_res = accounts.clone_isolated_profile(
            "codex",
            "~/.darkbox-profiles/codex-main",
            profiles_root=None,
            home_dir=self.home,
        )
        self.assertEqual(tilde_res["target_slot"], "~/.darkbox-profiles/codex-slot-2")
        self.assertTrue((tilde_root / "codex-slot-2" / ".codex" / "auth.json").is_file())

        disp_root = self.root / "display-profiles"
        disp_res = accounts.clone_isolated_profile(
            "codex",
            str(cx_src),
            profiles_root=self.profiles,
            display_profiles_root=disp_root,
            home_dir=self.home,
        )
        self.assertEqual(disp_res["target_slot"], (disp_root / "codex-slot-3").as_posix())

        # 2. AGY profile skips db/log/cache/conversations inside .gemini/antigravity-cli
        agy_src = self.profiles / "agy-main"
        (agy_src / ".gemini" / "antigravity-cli" / "conversations").mkdir(parents=True)
        (agy_src / ".gemini" / "antigravity-cli" / "credentials.json").write_text('{"token":"ok"}', encoding="utf-8")
        (agy_src / ".gemini" / "antigravity-cli" / "state.db").write_text("sqlite-junk", encoding="utf-8")
        (agy_src / ".gemini" / "antigravity-cli" / "debug.log").write_text("log-junk", encoding="utf-8")
        (agy_src / ".gemini" / "antigravity-cli" / "conversations" / "c1.json").write_text("{}", encoding="utf-8")
        (agy_src / ".gemini" / "oauth_creds.json").write_text('{"email":"agy@example.com"}', encoding="utf-8")
        agy_res = accounts.clone_isolated_profile(
            "agy",
            str(agy_src),
            profiles_root=self.profiles,
            home_dir=self.home,
        )
        agy_dst = agy_res["target_path"]
        self.assertTrue((agy_dst / ".gemini" / "antigravity-cli" / "credentials.json").is_file())
        self.assertTrue((agy_dst / ".gemini" / "oauth_creds.json").is_file())
        self.assertFalse((agy_dst / ".gemini" / "antigravity-cli" / "state.db").exists())
        self.assertFalse((agy_dst / ".gemini" / "antigravity-cli" / "debug.log").exists())
        self.assertFalse((agy_dst / ".gemini" / "antigravity-cli" / "conversations").exists())

        # 3. Grok profile clones auth + quota and rejects security boundary violations
        gk_src = self.profiles / "grok-main"
        (gk_src / ".grok").mkdir(parents=True)
        (gk_src / ".grok" / "auth.json").write_text(
            '{"https://auth.x.ai::cid":{"key":"tok","email":"gk@example.com"}}', encoding="utf-8"
        )
        (gk_src / "quota_live.json").write_text(json.dumps({"week_pct": 77}), encoding="utf-8")
        gk_res = accounts.clone_isolated_profile(
            "grok",
            str(gk_src),
            profiles_root=self.profiles,
            home_dir=self.home,
        )
        self.assertEqual(gk_res["email"], "gk@example.com")
        self.assertTrue((gk_res["target_path"] / ".grok" / "auth.json").is_file())
        self.assertTrue((gk_res["target_path"] / "quota_live.json").is_file())

        # Security rejections: $HOME, unauthenticated source, outside path, target already authed, path traversal
        with self.assertRaises(ValueError):
            accounts.clone_isolated_profile("codex", str(self.home), profiles_root=self.profiles, home_dir=self.home)
        unauth = self.profiles / "grok-empty"
        unauth.mkdir()
        with self.assertRaises(ValueError):
            accounts.clone_isolated_profile("grok", str(unauth), profiles_root=self.profiles, home_dir=self.home)
        outside = self.root / "outside-prof"
        (outside / ".grok").mkdir(parents=True)
        (outside / ".grok" / "auth.json").write_text('{"k":"v"}', encoding="utf-8")
        with self.assertRaises(ValueError):
            accounts.clone_isolated_profile("grok", str(outside), profiles_root=self.profiles, home_dir=self.home)
        with self.assertRaises(ValueError):
            accounts.clone_isolated_profile(
                "grok",
                str(gk_src),
                target_slot=str(gk_res["target_path"]),
                profiles_root=self.profiles,
                home_dir=self.home,
            )
        with self.assertRaises(ValueError):
            accounts.clone_isolated_profile("grok", "~/.darkbox-profiles/../escape", profiles_root=self.profiles, home_dir=self.home)

        # Symlinked auth file escaping source must be ignored (and fail closed if no real auth remains)
        if os.name != "nt":
            sym_src = self.profiles / "grok-sym"
            (sym_src / ".grok").mkdir(parents=True)
            secret_target = self.root / "host-secret.json"
            secret_target.write_text('{"secret":"nope"}', encoding="utf-8")
            (sym_src / ".grok" / "auth.json").symlink_to(secret_target)
            with self.assertRaises(ValueError):
                accounts.clone_isolated_profile("grok", str(sym_src), profiles_root=self.profiles, home_dir=self.home)

        # 4. HTTP endpoint in Demo mode (host untouched) and Real local mode + HUD markup
        demo_base = self.serve(backend="demo", config_path=None)
        code_d, res_d = self.call(
            demo_base,
            "/api/accounts/connect",
            {"action": "clone_profile", "adapter": "codex", "slot_dir": "~/.darkbox-profiles/codex-main"},
        )
        self.assertEqual(code_d, 200, res_d)
        self.assertTrue(res_d["demo"])
        self.assertTrue(res_d["target_slot"].startswith("~/.darkbox-profiles/codex-slot-"))

        local_mgr = accounts.DeviceLoginManager(
            profiles_root=self.profiles,
            home_dir=self.home,
            which_fn=lambda _: None,
        )
        local_base = self.serve(
            backend="local",
            config_path=self.cfg,
            builders=[AgentSpec("Agent-Grok", "grok", str(gk_src))],
            judges=[],
            device_manager=local_mgr,
        )
        code_l, res_l = self.call(
            local_base,
            "/api/accounts/connect",
            {"action": "clone_profile", "adapter": "grok", "slot_dir": str(gk_src)},
        )
        self.assertEqual(code_l, 200, res_l)
        self.assertFalse(res_l["demo"])
        self.assertEqual(res_l["email"], "gk@example.com")
        self.assertIn("grok-slot-3", res_l["target_slot"])
        self.assertTrue((self.profiles / "grok-slot-3" / ".grok" / "auth.json").is_file())

        html = urlopen(local_base + "/", timeout=15).read().decode("utf-8")
        self.assertIn("data-clone-slot=", html)
        self.assertIn("cloneProfileSlot", html)
        self.assertIn("'Clone':'Nhân bản'", html)
        self.assertIn("Đã nhân bản $1 sang $2 — chọn vai trò rồi bấm lưu.", html)


if __name__ == "__main__":
    unittest.main()

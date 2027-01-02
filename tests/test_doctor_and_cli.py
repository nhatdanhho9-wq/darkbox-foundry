"""Unit & integration tests for v0.4.0 doctor (`>= 2` CLI slots, `$HOME` OAuth, Docker image), Dockerfile.sandbox, and `foundry run --serve`."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import re
import sys
import tempfile
import tomllib
import unittest
import unittest.mock
import urllib.request

import darkbox_foundry
from darkbox_foundry import cli
from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.doctor import (
    MIN_CLI_SLOTS,
    generate_auto_config,
    run_doctor,
    seed_profiles_from_home,
    validate_cli_slots,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]


class TestDoctorAndCliV03(unittest.TestCase):
    def test_version_bumped_to_0_4_0_and_zero_runtime_deps(self) -> None:
        self.assertEqual(darkbox_foundry.__version__, "0.4.6")
        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyproject["project"]["version"], "0.4.6")
        self.assertEqual(pyproject["project"]["dependencies"], [])

        buf = io.StringIO()
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stdout(buf):
            cli.main(["--version"])
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("0.4.6", buf.getvalue())

    def test_doctor_detects_home_oauth_sessions_for_all_vendors(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fake_home = root / "home"
            proot = root / "profiles"

            # Populate realistic $HOME OAuth locations across all 5 supported vendors
            (fake_home / ".codex").mkdir(parents=True)
            (fake_home / ".codex" / "auth.json").write_text('{"tokens": {"access": "ok"}}\n', encoding="utf-8")

            (fake_home / ".claude").mkdir(parents=True)
            (fake_home / ".claude" / ".credentials.json").write_text('{"claudeAiOauth": {}}\n', encoding="utf-8")

            (fake_home / ".grok").mkdir(parents=True)
            (fake_home / ".grok" / "auth.json").write_text('{"session": "ok"}\n', encoding="utf-8")

            (fake_home / ".gemini" / "antigravity-cli").mkdir(parents=True)
            (fake_home / ".gemini" / "antigravity-cli" / "session.json").write_text("{}\n", encoding="utf-8")

            (fake_home / ".local" / "share" / "opencode").mkdir(parents=True)
            (fake_home / ".local" / "share" / "opencode" / "auth.json").write_text("{}\n", encoding="utf-8")

            fake_bins = {
                "codex": "/usr/local/bin/codex",
                "claude": "/usr/local/bin/claude",
                "grok": "/usr/local/bin/grok",
                "agy": "/usr/local/bin/agy",
                "opencode": "/usr/local/bin/opencode",
                "git": "/usr/bin/git",
            }
            rep = run_doctor(
                profiles_root=proot,
                home_dir=fake_home,
                env={},
                which_fn=lambda b: fake_bins.get(b),
                probe_versions=False,
                probe_docker_image=False,
            )
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["min_cli_slots"], 2)
            self.assertEqual(rep["detected_slots"], 5)
            self.assertTrue(rep["meets_min_slots"])
            self.assertTrue(rep["dual_zone_ready"])
            self.assertEqual(rep["authenticated_vendors"], ["codex", "claude", "grok", "agy", "opencode"])

            by_ad = {v["adapter"]: v for v in rep["vendors"]}
            for ad in ("codex", "claude", "grok", "agy", "opencode"):
                self.assertTrue(by_ad[ad]["auth_detected"], msg=f"expected auth_detected for {ad}")
                self.assertEqual(by_ad[ad]["auth_source"], "home")
                self.assertTrue(by_ad[ad]["home_auth_detected"])

            # Local Codex can reuse ~/.codex while Docker needs a dedicated mount.
            self.assertEqual(pathlib.Path(by_ad["codex"]["recommended_profile_dir"]).resolve(), (fake_home / ".codex").resolve())
            # Local auto-config reuses $HOME OAuth sessions rather than empty profile dirs
            toml_local = generate_auto_config(rep, project_name="home-auth-test", backend="local")
            parsed = tomllib.loads(toml_local)
            self.assertEqual(parsed["foundry"]["judge_timeout_sec"], 960)
            self.assertEqual(len(parsed["builders"]), 5)
            for judge in parsed["judges"]:
                self.assertEqual(pathlib.Path(judge["profile_dir"]), proot / (judge["adapter"] + "-judge"))
            b_map = {b["adapter"]: b["profile_dir"] for b in parsed["builders"]}
            self.assertEqual(pathlib.Path(b_map["codex"]).resolve(), (fake_home / ".codex").resolve())
            self.assertEqual(pathlib.Path(b_map["claude"]).resolve(), fake_home.resolve())
            self.assertEqual(pathlib.Path(b_map["agy"]).resolve(), fake_home.resolve())

    def test_doctor_enforces_and_advises_min_2_cli_slots_zero_single_and_2x_slots(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fake_home = root / "home"
            fake_home.mkdir()
            proot = root / "profiles"

            # Case 1: 0 installed CLIs -> not ready, advises >= 2 slots + foundry demo
            rep0 = run_doctor(
                profiles_root=proot,
                home_dir=fake_home,
                env={},
                which_fn=lambda b: "/usr/bin/git" if b == "git" else None,
                probe_versions=False,
                probe_docker_image=False,
            )
            self.assertFalse(rep0["meets_min_slots"])
            self.assertFalse(rep0["dual_zone_ready"])
            self.assertTrue(rep0["demo_ready"])
            codes0 = [d["code"] for d in rep0["diagnostics"]]
            self.assertIn("NO_CLIS_INSTALLED", codes0)
            cfg0 = tomllib.loads(generate_auto_config(rep0))
            self.assertGreaterEqual(len(cfg0["builders"]), MIN_CLI_SLOTS)

            # Case 2: 1 installed CLI (agy) with 1 $HOME auth -> advises >= 2 slots, generates 2x agy slots
            (fake_home / ".gemini" / "antigravity-cli").mkdir(parents=True)
            (fake_home / ".gemini" / "antigravity-cli" / "auth.json").write_text("{}\n", encoding="utf-8")
            rep1 = run_doctor(
                profiles_root=proot,
                home_dir=fake_home,
                env={},
                which_fn=lambda b: "/usr/local/bin/agy" if b == "agy" else ("/usr/bin/git" if b == "git" else None),
                probe_versions=False,
                probe_docker_image=False,
            )
            self.assertEqual(rep1["detected_slots"], 1)
            self.assertFalse(rep1["dual_zone_ready"])
            self.assertIn("SINGLE_CLI_BELOW_MIN_SLOTS", [d["code"] for d in rep1["diagnostics"]])
            cfg1 = tomllib.loads(generate_auto_config(rep1, backend="local"))
            self.assertEqual(len(cfg1["builders"]), 2)
            self.assertEqual([b["id"] for b in cfg1["builders"]], ["Agent-Agy-1", "Agent-Agy-2"])

            # Case 3: 2x agy authenticated slots -> dual_zone_ready=True!
            slot2 = proot / "agy-slot-2"
            (slot2 / ".gemini" / "antigravity-cli").mkdir(parents=True)
            (slot2 / ".gemini" / "antigravity-cli" / "auth.json").write_text("{}\n", encoding="utf-8")
            rep2x = run_doctor(
                profiles_root=proot,
                home_dir=fake_home,
                env={},
                which_fn=lambda b: "/usr/local/bin/agy" if b == "agy" else ("/usr/bin/git" if b == "git" else None),
                probe_versions=False,
                probe_docker_image=False,
            )
            self.assertEqual(rep2x["detected_slots"], 2)
            self.assertTrue(rep2x["meets_min_slots"])
            self.assertTrue(rep2x["dual_zone_ready"])
            cfg2x = tomllib.loads(generate_auto_config(rep2x, backend="local"))
            self.assertEqual(pathlib.Path(cfg2x["builders"][1]["profile_dir"]).resolve(), slot2.resolve())

    def test_doctor_checks_docker_sandbox_image_status(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fake_home = root / "home"
            fake_home.mkdir()
            fake_bins = {"codex": "/usr/local/bin/codex", "claude": "/usr/local/bin/claude", "docker": "/usr/bin/docker", "git": "/usr/bin/git"}

            # Daemon running, sandbox image missing
            rep_missing = run_doctor(
                profiles_root=root / "profiles",
                home_dir=fake_home,
                env={},
                which_fn=lambda b: fake_bins.get(b),
                probe_versions=False,
                docker_image="darkbox-foundry-sandbox:latest",
                docker_probe_fn=lambda _dp, img: {
                    "docker_daemon_running": True,
                    "docker_version": "27.5.1",
                    "docker_image": img,
                    "docker_image_built": False,
                    "docker_image_id": "",
                    "docker_error": "",
                },
            )
            self.assertTrue(rep_missing["docker_installed"])
            self.assertTrue(rep_missing["docker_daemon_running"])
            self.assertFalse(rep_missing["docker_image_built"])
            diag_map = {d["code"]: d for d in rep_missing["diagnostics"]}
            self.assertIn("DOCKER_IMAGE_NOT_BUILT", diag_map)
            self.assertIn("INSTALL_CLIS", diag_map["DOCKER_IMAGE_NOT_BUILT"]["action"])

            # Daemon running, sandbox image built
            rep_built = run_doctor(
                profiles_root=root / "profiles",
                home_dir=fake_home,
                env={},
                which_fn=lambda b: fake_bins.get(b),
                probe_versions=False,
                docker_image="darkbox-foundry-sandbox:latest",
                docker_probe_fn=lambda _dp, img: {
                    "docker_daemon_running": True,
                    "docker_version": "27.5.1",
                    "docker_image": img,
                    "docker_image_built": True,
                    "docker_image_id": "sha256:abcdef123456",
                    "docker_error": "",
                },
            )
            self.assertTrue(rep_built["docker_image_built"])
            self.assertIn("DOCKER_SANDBOX_READY", [d["code"] for d in rep_built["diagnostics"]])

    def test_seed_profiles_copies_only_vendor_oauth_never_ssh_or_aws(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fake_home = root / "home"
            proot = root / "profiles"

            (fake_home / ".codex").mkdir(parents=True)
            (fake_home / ".codex" / "auth.json").write_text('{"token":"codex"}\n', encoding="utf-8")
            (fake_home / ".claude").mkdir(parents=True)
            (fake_home / ".claude" / ".credentials.json").write_text('{"token":"claude"}\n', encoding="utf-8")
            (fake_home / ".ssh").mkdir(parents=True)
            (fake_home / ".ssh" / "id_rsa").write_text("SECRET_SSH_KEY\n", encoding="utf-8")
            (fake_home / ".aws").mkdir(parents=True)
            (fake_home / ".aws" / "credentials").write_text("SECRET_AWS\n", encoding="utf-8")

            res = seed_profiles_from_home(profiles_root=proot, home_dir=fake_home)
            self.assertTrue(res["ok"])
            self.assertTrue((proot / "codex-main" / "auth.json").is_file())
            self.assertTrue((proot / "claude-main" / ".claude" / ".credentials.json").is_file())

            # Credential boundary guarantee: .ssh and .aws must never appear inside profiles_root
            all_names = {p.name for p in proot.rglob("*")}
            self.assertNotIn(".ssh", all_names)
            self.assertNotIn("id_rsa", all_names)
            self.assertNotIn(".aws", all_names)
            self.assertNotIn("credentials", all_names)

            # Doctor now detects isolated profile auth directly
            rep = run_doctor(
                profiles_root=proot,
                home_dir=fake_home,
                env={},
                which_fn=lambda b: f"/usr/local/bin/{b}" if b in ("codex", "claude") else None,
                probe_versions=False,
                probe_docker_image=False,
            )
            by_ad = {v["adapter"]: v for v in rep["vendors"]}
            self.assertEqual(by_ad["codex"]["auth_source"], "profile")
            self.assertEqual(by_ad["claude"]["auth_source"], "profile")

    def test_dockerfile_sandbox_supports_selectable_install_clis(self) -> None:
        df = (REPO_ROOT / "Dockerfile.sandbox").read_text(encoding="utf-8")
        self.assertIn("ARG INSTALL_CLIS=", df)
        self.assertIn("ARG INSTALL_BROWSER=", df)
        self.assertIn("ARG INSTALL_TOOLCHAINS=", df)
        self.assertIn("PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers", df)
        self.assertIn("Unsupported INSTALL_TOOLCHAINS entry", df)
        self.assertIn("Unsupported INSTALL_BROWSER value", df)
        self.assertIn(f"DarkBox Foundry v{darkbox_foundry.__version__}", df)
        self.assertIn('ARG NODE_MAJOR="22"', df)
        self.assertIn("https://deb.nodesource.com/setup_${NODE_MAJOR:-22}.x", df)
        self.assertNotIn("setup_${NODE_MAJOR}.x", df)
        self.assertNotIn("setup_.x", df)
        bare = re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", df)
        self.assertEqual(bare, [], f"envsubst would blank: {bare}")
        self.assertIn("@openai/codex", df)
        self.assertIn("@anthropic-ai/claude-code", df)
        self.assertIn("opencode-ai", df)
        self.assertIn("command -v", df)
        self.assertIn("USER foundry", df)

        dc = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("INSTALL_CLIS:", dc)
        self.assertIn("INSTALL_BROWSER:", dc)
        self.assertIn("INSTALL_TOOLCHAINS:", dc)
        self.assertIn("network_mode: none", dc)
        self.assertIn("./evo-arsenal:/arsenal:ro", dc)

    def test_cli_run_enforces_min_2_cli_slots_and_validate_helper(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            single = validate_cli_slots([AgentSpec("A1", "codex", str(root / "p1"))])
            self.assertFalse(single["ok"])
            self.assertEqual(single["min_cli_slots"], 2)

            cfg_path = root / "foundry.toml"
            cfg_path.write_text(
                '[foundry]\nname = "single-slot-test"\nbackend = "local"\n'
                '[[builders]]\nid = "Agent-OnlyOne"\nadapter = "codex"\nprofile_dir = "./p1"\n',
                encoding="utf-8",
            )
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli.main(["-c", str(cfg_path), "run", "--max-rounds", "1"])
            self.assertEqual(rc, 2)
            payload = json.loads(buf.getvalue())
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"], "MIN_CLI_SLOTS_REQUIRED")
            self.assertEqual(payload["builder_slots"], 1)

    def test_cli_run_with_serve_hosts_live_hud_during_loop_and_cleans_up(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            cfg_path = root / "foundry.toml"
            cfg_path.write_text(
                '[foundry]\n'
                'name = "One-Terminal HUD Test"\n'
                'backend = "local"\n'
                '[environment]\n'
                'gpu = false\n'
                'extra_env = { FOUNDRY_SMOKE = "1" }\n'
                '[[tools]]\n'
                'name = "python-check"\n'
                'kind = "cli"\n'
                f'check_cmd = {json.dumps(f"{sys.executable} --version")}\n'
                'description = "Python interpreter check"\n'
                '[[builders]]\n'
                'id = "Agent-Codex"\n'
                'adapter = "codex"\n'
                'profile_dir = "./p1"\n'
                '[[builders]]\n'
                'id = "Agent-Claude"\n'
                'adapter = "claude"\n'
                'profile_dir = "./p2"\n',
                encoding="utf-8",
            )

            observed: dict = {}

            def fake_loop(**kwargs):
                observed["env_config"] = kwargs.get("env_config")
                observed["tools"] = kwargs.get("tools")
                # Parse HUD URL from stderr or check by discovering bound port via server
                return {"ok": True, "stop_reason": "TEST_DONE", "rounds_completed": 1, "rounds": []}

            orig_build = cli._build_hud_server
            captured_srv = {}

            def spy_build(*args, **kwargs):
                srv = orig_build(*args, **kwargs)
                captured_srv["srv"] = srv
                return srv

            def fake_loop_with_http(**kwargs):
                srv = captured_srv["srv"]
                url = f"http://127.0.0.1:{srv.server_port}"
                html = urllib.request.urlopen(f"{url}/", timeout=5).read().decode("utf-8")
                live = json.loads(urllib.request.urlopen(f"{url}/api/live", timeout=5).read().decode("utf-8"))
                observed["html_has_brand"] = "DarkBox Foundry" in html
                observed["live_ok"] = live["ok"]
                observed["live_running"] = live.get("running")
                observed["live_tools"] = live.get("capabilities", {}).get("tools", [])
                observed["live_name"] = live["name"]
                observed["env_config"] = kwargs.get("env_config")
                observed["tools"] = kwargs.get("tools")
                return {"ok": True, "stop_reason": "TEST_DONE", "rounds_completed": 1, "rounds": []}

            out_buf = io.StringIO()
            err_buf = io.StringIO()
            with (
                unittest.mock.patch.object(cli, "_build_hud_server", side_effect=spy_build),
                unittest.mock.patch.object(cli, "run_foundry_loop", side_effect=fake_loop_with_http),
                contextlib.redirect_stdout(out_buf),
                contextlib.redirect_stderr(err_buf),
            ):
                rc = cli.main(["-c", str(cfg_path), "run", "--serve", "0", "--serve-host", "127.0.0.1", "--max-rounds", "1"])

            self.assertEqual(rc, 0)
            self.assertTrue(observed.get("html_has_brand"))
            self.assertTrue(observed.get("live_ok"))
            self.assertTrue(observed.get("live_running"))
            self.assertEqual(len(observed.get("live_tools") or []), 1)
            self.assertEqual(observed["live_tools"][0]["status"], "online")
            self.assertEqual(observed.get("live_name"), "One-Terminal HUD Test")
            self.assertEqual(observed["env_config"].extra_env.get("FOUNDRY_SMOKE"), "1")
            self.assertEqual(len(observed["tools"]), 1)
            self.assertEqual(observed["tools"][0].name, "python-check")

            res = json.loads(out_buf.getvalue())
            self.assertTrue(res["ok"])
            self.assertTrue(res["hud_url"].startswith("http://127.0.0.1:"))
            self.assertIn("Live HUD listening on http://127.0.0.1:", err_buf.getvalue())

    def test_cli_missing_config_returns_clean_json_error_no_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            missing = pathlib.Path(td) / "does_not_exist.toml"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cli.main(["-c", str(missing), "capabilities"])
            self.assertEqual(rc, 2)
            payload = json.loads(buf.getvalue())
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["error"], "CONFIG_NOT_FOUND")
            self.assertIn("python3 -m darkbox_foundry.cli doctor --write-config foundry.toml", payload["hint"])

    def test_doctor_adapts_cli_commands_for_fresh_clone_vs_installed_entrypoint(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fake_home = root / "home"
            fake_home.mkdir()
            rep_fresh = run_doctor(
                profiles_root=root / "profiles",
                home_dir=fake_home,
                env={},
                which_fn=lambda b: "/usr/bin/git" if b == "git" else None,
                probe_versions=False,
                probe_docker_image=False,
            )
            self.assertFalse(rep_fresh["cli_entrypoint_installed"])
            self.assertEqual(rep_fresh["cli_command"], "python3 -m darkbox_foundry.cli")
            self.assertTrue(rep_fresh["demo_command"].startswith("python3 -m darkbox_foundry.cli demo"))

            rep_inst = run_doctor(
                profiles_root=root / "profiles",
                home_dir=fake_home,
                env={},
                which_fn=lambda b: "/usr/local/bin/foundry" if b == "foundry" else ("/usr/bin/git" if b == "git" else None),
                probe_versions=False,
                probe_docker_image=False,
            )
            self.assertTrue(rep_inst["cli_entrypoint_installed"])
            self.assertEqual(rep_inst["cli_command"], "foundry")
            self.assertTrue(rep_inst["demo_command"].startswith("foundry demo"))

    def test_doctor_does_not_misclassify_synced_skill_dirs_as_oauth_login(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fake_home = root / "home"
            fake_home.mkdir()
            proot = root / "profiles"
            # Populate synced rules/skills directories WITHOUT any actual OAuth credential files
            (proot / "grok-main" / ".grok" / "skills" / "demo").mkdir(parents=True)
            (proot / "grok-main" / ".grok" / "AGENTS.md").write_text("# rules\n", encoding="utf-8")
            (proot / "agy-main" / ".gemini" / "config" / "skills" / "demo").mkdir(parents=True)
            (fake_home / ".claude").mkdir(parents=True)
            (fake_home / ".claude" / "CLAUDE.md").write_text("# rules\n", encoding="utf-8")
            (proot / "opencode-main" / ".config" / "opencode").mkdir(parents=True)
            (proot / "opencode-main" / ".config" / "opencode" / "AGENTS.md").write_text("# rules\n", encoding="utf-8")

            fake_bins = {
                "claude": "/usr/local/bin/claude",
                "grok": "/usr/local/bin/grok",
                "agy": "/usr/local/bin/agy",
                "opencode": "/usr/local/bin/opencode",
            }
            rep = run_doctor(
                profiles_root=proot,
                home_dir=fake_home,
                env={},
                which_fn=lambda b: fake_bins.get(b),
                probe_versions=False,
                probe_docker_image=False,
            )
            self.assertEqual(rep["detected_slots"], 0)
            self.assertEqual(rep["authenticated_vendors"], [])
            for v in rep["vendors"]:
                self.assertFalse(v["auth_detected"], f"False OAuth hit on synced skills dir for {v['adapter']}")

    def test_doctor_detects_agy_unified_oauth_token_and_docker_blocks_parent_of_home(self) -> None:
        from darkbox_foundry.adapters import build_command_and_env

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fake_home = root / "home"
            tok = fake_home / ".gemini" / "antigravity-cli" / "antigravity-oauth-token-unified"
            tok.parent.mkdir(parents=True)
            tok.write_text('{"token":"active"}\n', encoding="utf-8")

            rep = run_doctor(
                profiles_root=root / "profiles",
                home_dir=fake_home,
                env={},
                which_fn=lambda b: "/usr/local/bin/agy" if b == "agy" else None,
                probe_versions=False,
                probe_docker_image=False,
            )
            self.assertEqual(rep["detected_slots"], 1)
            self.assertEqual(rep["authenticated_vendors"], ["agy"])
            agy_v = next(v for v in rep["vendors"] if v["adapter"] == "agy")
            self.assertTrue(agy_v["auth_detected"])
            self.assertEqual(agy_v["auth_source"], "home")
            self.assertEqual(pathlib.Path(agy_v["auth_path"]).resolve(), tok.resolve())

            # Docker Zone 1 must refuse both $HOME and any parent directory containing $HOME.
            parent_of_home = pathlib.Path.home().resolve().parent
            spec = AgentSpec("Agent-Codex", "codex", str(parent_of_home), model="gpt-6.3-astra")
            with self.assertRaises(ValueError) as ctx:
                build_command_and_env(spec, "work", root / "ws", read_only=False, backend="docker")
            self.assertIn("$HOME", str(ctx.exception))

    def test_doctor_detects_agy_standard_oauth_token_skips_heavy_history_and_checks_role_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fake_home = root / "home"
            proot = root / "profiles"
            tok = fake_home / ".gemini" / "antigravity-cli" / "antigravity-oauth-token"
            tok.parent.mkdir(parents=True)
            tok.write_text('{"token":"agy-live"}\n', encoding="utf-8")
            (tok.parent / "conversation_summaries.db").write_bytes(b"SQLITE_BIG_DB")
            (tok.parent / "conversations").mkdir()
            (tok.parent / "conversations" / "chat.jsonl").write_text("private chat\n", encoding="utf-8")
            (tok.parent / "brain").mkdir()
            (tok.parent / "brain" / "notes.md").write_text("private brain\n", encoding="utf-8")

            rep = run_doctor(
                profiles_root=proot,
                home_dir=fake_home,
                env={},
                which_fn=lambda b: "/usr/local/bin/agy" if b == "agy" else None,
                probe_versions=False,
                probe_docker_image=False,
            )
            agy_v = next(v for v in rep["vendors"] if v["adapter"] == "agy")
            self.assertTrue(agy_v["auth_detected"])
            self.assertEqual(pathlib.Path(agy_v["auth_path"]).resolve(), tok.resolve())

            seed_profiles_from_home(profiles_root=proot, home_dir=fake_home, adapters=["agy"])
            copied_tok = proot / "agy-main" / ".gemini" / "antigravity-cli" / "antigravity-oauth-token"
            self.assertTrue(copied_tok.is_file())
            self.assertFalse((proot / "agy-main" / ".gemini" / "antigravity-cli" / "conversation_summaries.db").exists())
            self.assertFalse((proot / "agy-main" / ".gemini" / "antigravity-cli" / "conversations").exists())
            self.assertFalse((proot / "agy-main" / ".gemini" / "antigravity-cli" / "brain").exists())

            shared = validate_cli_slots(
                [AgentSpec("B1", "codex", str(proot / "codex-main")), AgentSpec("B2", "agy", str(proot / "agy-main"))],
                [AgentSpec("J1", "codex", str(proot / "codex-main"))],
                copilot={"adapter": "agy", "profile_dir": str(proot / "agy-main")},
            )
            self.assertFalse(shared["role_isolation_ok"])
            self.assertEqual(shared["shared_role_profiles"], ["Builder/Judge", "Builder/Command Advisor"])
            self.assertTrue(any("Separate profile folders" in w for w in shared["warnings"]))

            isolated = validate_cli_slots(
                [AgentSpec("B1", "codex", str(proot / "codex-main")), AgentSpec("B2", "agy", str(proot / "agy-main"))],
                [AgentSpec("J1", "codex", str(proot / "codex-judge"))],
                copilot={"adapter": "agy", "profile_dir": str(proot / "agy-copilot")},
            )
            self.assertTrue(isolated["role_isolation_ok"])
            self.assertEqual(isolated["shared_role_profiles"], [])


if __name__ == "__main__":
    unittest.main()

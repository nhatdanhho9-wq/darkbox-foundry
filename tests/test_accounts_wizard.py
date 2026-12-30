"""Accounts & Roles wizard: live status, safe import, device code, TOML save, hot reload."""
import json
import tempfile
import threading
import tomllib
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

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
        base = self.serve(backend="local", config_path=self.cfg, judge_backend="host")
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
                    "profile_dirs": ["~/.darkbox-profiles/codex-main", "~/.darkbox-profiles/codex-slot-2"],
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
                    "profile_dirs": ["~/.darkbox-profiles/agy-main"],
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
        self.assertEqual(parsed["copilot"]["adapter"], "agy")
        self.assertEqual(parsed["judges"][0]["focus"], "blind_user_trial")
        self.assertNotIn(".ssh", self.cfg.read_text(encoding="utf-8"))

        code, live = self.call(base, "/api/live")
        self.assertEqual({b["id"] for b in live["builders"]}, {"Agent-Codex", "Agent-Claude"})
        self.assertEqual(live["copilot"], "agy")
        code, accounts = self.call(base, "/api/accounts")
        codex = next(v for v in accounts["vendors"] if v["adapter"] == "codex")
        self.assertEqual(codex["roles"]["builder"], True)
        self.assertIn("~/.darkbox-profiles/codex-slot-2", codex["profile_dirs"])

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


if __name__ == "__main__":
    unittest.main()

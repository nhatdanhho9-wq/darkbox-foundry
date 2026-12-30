"""Protect the live HUD configuration boundary across API, disk and demo state."""
import json
from pathlib import Path
import tempfile
import threading
import tomllib
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry import settings
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.web import create_hud_server


class SettingsBoundary(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / "foundry.toml"
        self.original = '# user comment\n[foundry]\nname = "X"\n[environment]\nextra_env = { SAMPLE = "yes" }\n'
        self.config.write_text(self.original, encoding="utf-8")
        self.options = prepare_demo(self.root)

    def serve(self, **options):
        server = create_hud_server(port=0, config_path=self.config, config_dir=self.root,
                                   **{**self.options, "backend": "local", **options})
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.base = f"http://127.0.0.1:{server.server_port}/api/"

    def call(self, route="live", data=None, **headers):
        body = None if data is None else json.dumps(data).encode()
        req = Request(self.base + route, body, headers={"Content-Type": "application/json", **headers})
        with urlopen(req, timeout=10) as response:
            return json.load(response)

    def test_ui_and_report_language_can_differ(self):
        self.serve()
        self.assertEqual(self.call()["ui_language"], "en")
        self.call("settings/language", {"ui_language": "vi"})
        self.assertEqual(self.call()["report_language"], "en")
        with self.assertRaises(HTTPError) as caught:
            self.call("settings/language", {"ui_language": "en", "report_language": "fr"})
        self.assertEqual(caught.exception.code, 400)
        self.assertEqual(self.call()["ui_language"], "vi")
        text = self.config.read_text(encoding="utf-8")
        self.assertIn("# user comment", text)
        self.assertEqual(tomllib.loads(text)["foundry"], dict(name="X", ui_language="vi"))

    def test_demo_conversation_follows_report_language_without_writing_to_disk(self):
        self.serve(backend="demo")
        self.assertFalse(self.call()["advisor"])
        self.call("settings/language", {"report_language": "vi"})
        for route in ("advisor", "copilot"):
            answer = self.call(route, {"message": "Kiểm tra gì tiếp?"})
            self.assertIn("Cố Vấn Điều Hành", answer["reply"])
        self.assertEqual(self.original, self.config.read_text(encoding="utf-8"))

    def test_tool_refresh_repairs_missing_map_and_preserves_other_settings(self):
        self.serve()
        tool = dict(name="Python runtime", kind="cli", usage_hint="Run python3 -m unittest",
                    check_cmd=["python3", "--version"], environment=dict(
                        gpu=True, extra_ports=["3000:3000"], extra_devices=["/dev/video0"],
                        extra_hosts=["host.docker.internal:host-gateway"],
                        extra_mounts=["./fixtures:/fixtures:ro"]))
        self.call("tools/add", tool)
        attached = self.call()["tools"][-1]
        self.assertEqual(attached["status"], "online")
        self.assertNotIn("check_cmd", attached)
        parsed = tomllib.loads(self.config.read_text(encoding="utf-8"))
        self.assertEqual(parsed["environment"]["extra_env"], {"SAMPLE": "yes"})
        cap = self.options["workspace_dir"] / "CAPABILITY_MAP.md"
        cap.unlink()
        self.call("capabilities/refresh", {})
        self.assertIn(tool["usage_hint"], cap.read_text(encoding="utf-8"))
        self.call("tools/remove", {"name": tool["name"]})
        self.assertNotIn(tool["usage_hint"], cap.read_text(encoding="utf-8"))

    def test_unsafe_environment_edits_do_not_mutate_disk(self):
        self.serve()
        for unsafe in (dict(check_cmd=["python3", "-c", "print(42)"]),
                       dict(environment={"extra_devices": ["/dev/sda"]}),
                       dict(environment={"extra_mounts": ["./ops:/inputs:ro"]}),
                       dict(environment={"extra_mounts": ["./profiles:/inputs:ro"]}),
                       dict(environment={"extra_env": {"PATH": "/workspace"}})):
            with self.assertRaises(HTTPError) as caught:
                self.call("tools/add", {"name": "test", **unsafe})
            self.assertEqual(caught.exception.code, 400)
        self.assertEqual(self.original, self.config.read_text(encoding="utf-8"))

    def test_token_reveal_is_local_and_never_in_live(self):
        self.serve(mcp_token="test-local-operator")
        self.assertNotIn("test-local-operator", json.dumps(self.call()))
        self.assertEqual(self.call("mcp/token", {})["token"], "test-local-operator")
        with self.assertRaises(HTTPError) as caught:
            self.call("mcp/token", {}, Host="example.org")
        self.assertEqual(caught.exception.code, 401)

    def test_multiline_config_preserves_siblings(self):
        original = '[foundry]\nverify_cmd = [\n  "python",\n  "--version"\n]\n[ssh]\nport=22\n'
        new = settings.patch_table(original, "foundry", {"verify_cmd": [], "report_language": "vi"})
        self.assertEqual(tomllib.loads(new), {"foundry": {"verify_cmd": [], "report_language": "vi"},
                                               "ssh": {"port": 22}})

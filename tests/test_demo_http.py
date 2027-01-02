"""Exercise disposable projects, sample source, and co-hosted run ownership."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.judge import run_hybrid_judge
from darkbox_foundry.web import create_hud_server


class DemoHTTP(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.options = prepare_demo(Path(root.name))
        self.running = threading.Event()
        server = create_hud_server(port=0, external_running=self.running, **self.options)
        self.base = f"http://127.0.0.1:{server.server_port}/api/"
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def api(self, action="live", body=None):
        if action == "inject" and "project_epoch" not in body:
            body = dict(body, project_epoch=self.api()["project_epoch"])
        req = Request(self.base + action, headers={"Content-Type": "application/json"},
                      data=None if body is None else json.dumps(body).encode())
        with urlopen(req, timeout=15) as response:
            return json.load(response)

    def test_demo_advice_reads_board_without_writing_it(self):
        self.api("inject", {"message": "Review empty windows"})
        before = self.api()
        data = self.api("copilot", {"message": "Which tests?"})
        self.assertIn("Demo Command Advisor", data["label"])
        for part in ("Review empty windows", "95.8", "None"):
            self.assertIn(part, data["reply"])
        self.assertEqual(before["board_md"], self.api()["board_md"])
        self.assertIn("pulse.png", before["screenshots"])

    def test_sample_code_is_executable_and_review_is_identified(self):
        result = subprocess.run([sys.executable, "-m", "unittest", "-v"], capture_output=True,
                                cwd=self.options["workspace_dir"], text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 2 tests", result.stderr)
        review = self.api()["latest_verdict"]
        self.assertTrue(review["demo"])
        self.assertEqual({j["adapter"] for j in review["layer2"]["judges"]}, {"claude", "codex", "grok"})

    def test_failed_verification_replaces_old_sample_pass(self):
        run_hybrid_judge(
            self.options["workspace_dir"], self.options["ops_room_dir"], [],
            verify_cmd=[sys.executable, "-c", "raise SystemExit(1)"],
        )
        latest = self.api()["latest_verdict"]
        self.assertFalse(latest["final_pass"])
        self.assertEqual(latest["layer2"]["reason"], "layer1_failed")

    def test_project_switch_restores_review_and_board(self):
        original = self.api()
        created = self.api("new-project", {"title": "Second project"})
        active = self.api()
        self.assertEqual(active["latest_verdict"], {})
        self.assertIn("CAPABILITY_MAP.md", active["files"])
        self.assertNotIn("pulse.py", active["files"])
        self.api("inject", {"message": "Second project note"})
        restored = self.api("switch-run", {
            "run_name": Path(created["archived_to"]).name, "project_epoch": active["project_epoch"]})
        self.assertTrue(restored["ok"])
        current = self.api()
        self.assertEqual(current["latest_verdict"], original["latest_verdict"])
        self.assertEqual(current["board_md"], original["board_md"])

    def test_standalone_hud_requires_two_slots_before_starting_or_archiving(self):
        options = dict(self.options, builders=self.options["builders"][:1], backend="local")
        with create_hud_server(port=0, **options) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            try:
                self.base = f"http://127.0.0.1:{server.server_port}/api/"
                original = self.api()
                for action, body in (
                    ("inject", {"message": "Begin"}),
                    ("new-project", {"title": "Another project", "goal": "Begin"}),
                ):
                    with self.assertRaises(HTTPError) as caught:
                        self.api(action, dict(body, auto_run=True))
                    self.assertEqual(caught.exception.code, 409)
                    self.assertEqual(json.load(caught.exception)["code"], "MIN_CLI_SLOTS_REQUIRED")
                self.assertEqual(self.api()["board_md"], original["board_md"])
                self.assertEqual(self.api()["runs"], original["runs"])
                self.api("inject", {"message": "Note without a run"})
                self.assertIn("Note without a run", self.api()["board_md"])
            finally:
                server.shutdown()
                thread.join()

    def test_cohosted_run_prevents_switching_and_allows_steering(self):
        self.running.set()
        self.assertTrue(self.api()["running"])
        with self.assertRaises(HTTPError) as caught:
            self.api("new-project", {"title": "Busy"})
        self.assertEqual(caught.exception.code, 409)
        self.api("inject", {"message": "Inspect the edge case"})
        self.assertIn("Inspect the edge case", self.api()["board_md"])
        self.running.clear()
        self.assertFalse(self.api()["running"])

    def test_hud_desktop_and_mobile_labels_and_board_layout_are_consistent(self):
        with urlopen(self.base.removesuffix("api/"), timeout=15) as response:
            html = response.read().decode("utf-8")
        self.assertIn("$('quickTools').textContent=count;", html)
        self.assertNotIn("+' declared'", html)
        self.assertIn('<div class="board-foot"><button id="historyBtn"', html)
        self.assertIn("#notice{position:relative;", html)
        self.assertNotIn("#notice{position:fixed;top:14px;", html)
        self.assertNotIn("#notice{position:fixed;bottom:14px;", html)

    def test_hud_html_uses_consistent_online_tool_labels_and_nonblocking_toast(self):
        with urlopen(self.base.replace("/api/", "/"), timeout=15) as response:
            html = response.read().decode("utf-8")
        self.assertIn("$('quickTools').textContent=count;", html)
        self.assertIn("$('toolStat').textContent='Declared tools · '+count;", html)
        self.assertNotIn("+' declared'", html)
        self.assertIn("#notice{position:relative;", html)
        self.assertIn("notice-close", html)
        self.assertIn("body:has(dialog[open]) #notice{display:none}", html)

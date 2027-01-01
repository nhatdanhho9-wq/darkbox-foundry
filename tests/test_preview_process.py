"""Check a real preview server across rounds, archives and shutdown."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from urllib.request import Request, urlopen

from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.preview import Preview
from darkbox_foundry.web import create_hud_server


class PreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.options = prepare_demo(Path(tmp.name))
        self.ws = self.options["workspace_dir"]
        self.command = [sys.executable, "-u", "timer_app.py"]
        (self.ws / "timer_app.py").write_text("""
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
with HTTPServer(('127.0.0.1', 0), SimpleHTTPRequestHandler) as server:
    Path('PREVIEW_URL.txt').write_text(f'http://127.0.0.1:{server.server_port}/')
    server.serve_forever()
""")
        (self.ws / "index.html").write_text("Pomodoro")

    def serve(self, backend):
        server = create_hud_server(port=0, preview_cmd=self.command, **dict(self.options, backend=backend))
        self.addCleanup(server.server_close)
        self.base = f"http://127.0.0.1:{server.server_port}/api/"
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def api(self, path="live", **body):
        req = Request(self.base + path, data=json.dumps(body).encode() if body else None)
        with urlopen(req, timeout=15) as res:
            return json.load(res)

    def wait_for_app(self):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            state = self.api()
            url = state["preview_url"]
            if url and not state["running"]:
                try:
                    with urlopen(url, timeout=1) as res:
                        self.assertEqual(res.read(), b"Pomodoro")
                        return url
                except OSError:
                    pass
            time.sleep(.05)
        self.fail(state["worker_error"] or "No live preview")

    def test_malformed_commands(self):
        for command in ("python timer_app.py", [], [""], [123]):
            with self.assertRaises(ValueError):
                Preview(self.ws, command)

    def test_demo_does_not_start_a_command(self):
        self.serve("demo")
        self.assertEqual(self.api()["preview_url"], "/demo/pulse")
        self.assertFalse((self.ws / "PREVIEW_URL.txt").exists())

    def test_missing_binary_reports_error(self):
        self.command = [str(self.ws / "missing-binary")]
        self.serve("local")
        self.assertIn("preview_cmd", self.api()["worker_error"])

    def test_app_survives_round_and_stops_on_project_change_and_close(self):
        server = self.serve("local")
        self.wait_for_app()
        self.assertTrue(self.api("inject", project_epoch=self.api()["project_epoch"], message="Build", auto_run=True, extra_rounds=1)["engine_started"])
        url = self.wait_for_app()
        archived = self.api("new-project", title="Next")["archived_to"]
        self.assertFalse(self.api()["preview_url"])
        with self.assertRaises(OSError):
            urlopen(url, timeout=1)
        self.api("switch-run", run_name=Path(archived).name, project_epoch=self.api()["project_epoch"])
        restored = self.wait_for_app()
        server.shutdown()
        server.server_close()
        with self.assertRaises(OSError):
            urlopen(restored, timeout=1)

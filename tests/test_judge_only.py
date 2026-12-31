"""Verify 1-click Zone 2 Judge-Only re-evaluation via HUD API (/api/judge) and MCP."""
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import init_workspace


class JudgeOnlyReEvaluationTests(unittest.TestCase):
    def _post(self, url: str, body: dict):
        req = Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=15) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_demo_judge_only_endpoint_hud_button_and_mcp_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            opts = prepare_demo(root / "demo")
            srv = create_hud_server(port=0, **opts)
            t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{srv.server_port}"
                html = urlopen(base + "/", timeout=10).read().decode("utf-8")
                self.assertIn('id="judgeBtn"', html)
                self.assertIn("Re-run Judge", html)

                code, bad = self._post(base + "/api/judge", {"mode": "invalid"})
                self.assertEqual(code, 400, bad)

                code, res = self._post(base + "/api/judge", {"mode": "council"})
                self.assertEqual(code, 200, res)
                self.assertTrue(res["judge_started"])

                # Poll until judge-only background run completes
                for _ in range(80):
                    live = json.loads(urlopen(base + "/api/live", timeout=10).read().decode("utf-8"))
                    if not live["running"] and "HOST GATE VERDICT — Judge Only" in live["board_md"]:
                        break
                    time.sleep(0.05)
                self.assertIn("HOST GATE VERDICT — Judge Only", live["board_md"])
                self.assertTrue(live["latest_verdict"]["final_pass"])

                # Also verify MCP darkbox_run_control(action="judge")
                mcp_req = {
                    "jsonrpc": "2.0",
                    "id": 7,
                    "method": "tools/call",
                    "params": {"name": "darkbox_run_control", "arguments": {"action": "judge", "mode": "fast"}},
                }
                code, mcp_res = self._post(base + "/mcp", mcp_req)
                self.assertEqual(code, 200, mcp_res)
                self.assertFalse(mcp_res["result"]["isError"], mcp_res)
                parsed = json.loads(mcp_res["result"]["content"][0]["text"])
                self.assertTrue(parsed["judge_started"])
                self.assertEqual(parsed["mode"], "fast")
                for _ in range(80):
                    live = json.loads(urlopen(base + "/api/live", timeout=10).read().decode("utf-8"))
                    if not live["running"]:
                        break
                    time.sleep(0.05)
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=3)

    def test_local_judge_only_skips_builders_and_runs_only_zone2_judges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws, arc, ars, ops = root / "ws", root / "arc", root / "ars", root / "ops"
            init_workspace(ws, arc, ars, run_title="Manual Human Edit", agent_count=2)
            (ws / "app.py").write_text("print('edited by human')\n", encoding="utf-8")

            called_ids = []

            def fake_exec(spec, prompt, cwd, **kwargs):
                called_ids.append((spec.id, kwargs.get("read_only")))
                verdict = json.dumps({
                    "pass": True,
                    "score": 94,
                    "blockers": [],
                    "strengths": ["Verified after manual human fix"],
                    "summary": "Pass after human fix.",
                })
                return ExecResult(True, 0, verdict, "", 0.05, False, [])

            srv = create_hud_server(
                port=0,
                backend="local",
                judge_backend="host",
                workspace_dir=ws,
                runs_archive_dir=arc,
                arsenal_dir=ars,
                ops_room_dir=ops,
                builders=[AgentSpec("Builder-A", "codex", str(root / "p1"))],  # Only 1 builder — still allowed for judge-only!
                judges=[
                    AgentSpec("Judge-A", "codex", str(root / "j1")),
                    AgentSpec("Judge-B", "agy", str(root / "j2")),
                ],
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                executor=fake_exec,
            )
            t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{srv.server_port}"
                code, started = self._post(base + "/api/judge", {"mode": "council"})
                self.assertEqual(code, 200, started)
                self.assertTrue(started["judge_started"])
                for _ in range(100):
                    live = json.loads(urlopen(base + "/api/live", timeout=10).read().decode("utf-8"))
                    if not live["running"] and live.get("latest_verdict"):
                        break
                    time.sleep(0.05)
                self.assertFalse(live["running"])
                self.assertEqual({cid for cid, _ in called_ids}, {"Judge-A", "Judge-B"})
                self.assertTrue(all(ro is True for _, ro in called_ids))
                self.assertTrue(live["latest_verdict"]["final_pass"])
                self.assertGreaterEqual(live["latest_verdict"]["final_score"], 90)
                self.assertIn("HOST GATE VERDICT — Judge Only", live["board_md"])
            finally:
                srv.shutdown()
                srv.server_close()
                t.join(timeout=3)

    def test_live_endpoint_reads_running_flag_before_board_snapshot(self):
        # Regression lock: /api/live must check running under worker_lock before calling state(),
        # preventing torn snapshots where running=False arrives with stale pre-verdict BOARD.md.
        web_src = (Path(__file__).resolve().parents[1] / "darkbox_foundry" / "web.py").read_text(encoding="utf-8")
        live_block = web_src.split('if parsed.path == "/api/live":', 1)[1].split('if parsed.path == "/api/accounts":', 1)[0]
        self.assertLess(live_block.index("running_now = _running()"), live_block.index("data = state()"))


if __name__ == "__main__":
    unittest.main()

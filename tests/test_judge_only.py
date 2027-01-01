"""Verify 1-click Zone 2 Judge-Only re-evaluation via HUD API (/api/judge) and MCP."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry import cli
from darkbox_foundry.adapters import AgentSpec, ExecResult, run_with_failover
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.judge import _collect_screenshots
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import init_workspace


class JudgeOnlyReEvaluationTests(unittest.TestCase):
    def test_primary_attachments_exclude_links_and_directories_in_small_projects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = root / "workspace"
            ws.mkdir()
            image = ws / "mobile.png"
            image.write_bytes(Path(__file__).resolve().parents[1].joinpath("darkbox_foundry/pulse.png").read_bytes())
            (ws / "directory.png").mkdir()
            outside = root / "unrelated.png"
            outside.write_bytes(image.read_bytes())
            try:
                (ws / "escape.png").symlink_to(outside)
                (ws / "duplicate.png").symlink_to(image)
            except OSError:
                if sys.platform != "win32":
                    raise
            self.assertEqual(_collect_screenshots(ws), [str(image)])

    def test_toml_reaches_host_judge_in_cli_and_full_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws = root / "workspace"
            ws.mkdir()
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")
            checkout = Path(__file__).resolve().parents[1]
            expected = {}
            for name in ("README.md", "install.sh", "install.ps1", "darkbox_foundry/web.py",
                         "darkbox_foundry/hud.py", "darkbox_foundry/judge.py"):
                data = (checkout / name).read_bytes()
                (ws / name).parent.mkdir(exist_ok=True)
                (ws / name).write_bytes(data)
                expected[name] = sha256(data).hexdigest()

            # A host reviewer must read the published files relative to its own cwd.
            review = (
                "from hashlib import sha256\n"
                "from pathlib import Path\n"
                f"for name, digest in {expected!r}.items():\n"
                "    if sha256(Path(name).read_bytes()).hexdigest() != digest:\n"
                "        raise SystemExit(name)\n"
                """print('{"pass":true,"score":96,"summary":"Sources readable"}')"""
            )
            config = root / "foundry.toml"
            config.write_text(
                '[foundry]\nbackend = "local"\njudge_backend = "host"\n'
                'judge_timeout_sec = 537\nround_timeout_sec = 713\nmax_rounds = 1\n'
                f'verify_cmd = {json.dumps([sys.executable, "-c", "print(1)"])}\n'
                '[[builders]]\nid = "Builder"\nadapter = "custom"\n'
                f'profile_dir = {json.dumps(str(root / "builder"))}\n'
                f'binary = {json.dumps(sys.executable)}\ncustom_args = ["-c", "print(1)"]\n'
                '[[judges]]\nid = "Reviewer"\nadapter = "custom"\n'
                f'profile_dir = {json.dumps(str(root / "reviewer"))}\n'
                f'binary = {json.dumps(sys.executable)}\ncustom_args = {json.dumps(["-c", review])}\n',
                encoding="utf-8",
            )
            verdict_dir = root / "release-ops" / "verdicts"
            for args in (["judge"], ["run", "--allow-single-slot"]):
                with self.subTest(command=args[0]), redirect_stdout(StringIO()), patch(
                    "darkbox_foundry.judge.run_with_failover", wraps=run_with_failover
                ) as launch:
                    previous = set(verdict_dir.glob("verdict_*.json"))
                    self.assertEqual(cli.main(["-c", str(config), *args]), 0)
                    launch.assert_called_once()
                    self.assertTrue(launch.call_args.kwargs["read_only"])
                    self.assertEqual(launch.call_args.kwargs["timeout_sec"], 537)
                    verdict, = set(verdict_dir.glob("verdict_*.json")) - previous
                    result = json.loads(verdict.read_text(encoding="utf-8"))
                    self.assertTrue(result["layer2"]["workspace_untouched"])
                    self.assertTrue(result["final_pass"], result["layer2"])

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

                with urlopen(base + "/api/live", timeout=10) as response:
                    epoch = json.load(response)["project_epoch"]
                code, bad = self._post(base + "/api/judge", {"project_epoch": epoch, "mode": "invalid"})
                self.assertEqual(code, 400, bad)

                code, res = self._post(base + "/api/judge", {"project_epoch": epoch, "mode": "council"})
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
            judge_options = []

            def fake_exec(spec, prompt, cwd, **kwargs):
                called_ids.append((spec.id, kwargs.get("read_only")))
                judge_options.append((cwd, kwargs["timeout_sec"]))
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
                judge_timeout_sec=563,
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
                with urlopen(base + "/api/live", timeout=10) as response:
                    epoch = json.load(response)["project_epoch"]
                code, started = self._post(base + "/api/judge", {"project_epoch": epoch, "mode": "council"})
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
                self.assertEqual(judge_options, [(ws, 563), (ws, 563)])
                self.assertTrue(live["latest_verdict"]["layer2"]["workspace_untouched"])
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

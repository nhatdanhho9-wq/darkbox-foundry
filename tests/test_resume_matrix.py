"""Exercise round continuation through the real HUD, MCP, Git merge and Layer 1."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from darkbox_foundry import judge
from darkbox_foundry.adapters import ExecResult
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.sandbox import read_pause_checkpoint
from darkbox_foundry.web import create_hud_server


class ResumeMatrix(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        opts = prepare_demo(Path(tmp.name))
        self.ws = opts["workspace_dir"]
        self.ops = opts["ops_room_dir"]
        self.signal = self.ops / "PAUSE_FOUNDRY"
        self.checkpoint = self.ops / "pause_checkpoint.json"
        self.builders = []
        self.reviews = []
        self.passes_at = 2
        self.hold_at = ""
        self.entered = threading.Event()
        self.release = threading.Event()
        opts.update(backend="local", executor=self.execute, judges=opts["judges"][:1],
                    builders=opts["builders"][:2], max_rounds=3,
                    verify_cmd=[sys.executable, "-c", "import pulse; assert pulse.availability([200]) == 100"])
        self.foreground = threading.Event()
        server = create_hud_server(host="127.0.0.1", port=0, **opts, external_running=self.foreground,
                                   external_mission="Check this foreground task")
        self.server = server
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.mcp = server.mcp
        self.api = server.mcp.api
        self.epoch = self.api("live")["project_epoch"]
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.finish)
        self.addCleanup(self.release.set)

    def hold(self, stage):
        if self.hold_at == stage:
            self.entered.set()
            if not self.release.wait(12):
                raise TimeoutError(stage)

    def execute(self, spec, prompt, cwd, **kwargs):
        if kwargs["read_only"]:
            self.reviews.append(prompt)
            self.hold("council")
            passed = len(self.reviews) >= self.passes_at
            output = json.dumps({"pass": passed, "score": 96 if passed else 45,
                                 "blockers": [] if passed else ["repair-index"],
                                 "strengths": [], "summary": "index checked"})
        else:
            self.builders.append(prompt)
            self.hold("build")
            (cwd / (spec.id + ".txt")).write_text(str(len(self.reviews)))
            output = "Results ready\nSTATUS: MISSION_COMPLETE"
        return ExecResult(True, 0, output, "", 0.01, False, [])

    def finish(self):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            live = self.api("live")
            if not live["running"]:
                self.assertFalse(live.get("worker_error"), live.get("worker_error"))
                return live
            time.sleep(.02)
        self.fail("worker did not stop")

    def pause_at(self, stage, rounds=3, action="start"):
        self.hold_at = stage
        self.api(action, {"project_epoch": self.epoch, "extra_rounds": rounds})
        self.assertTrue(self.entered.wait(12), stage)
        self.assertTrue(self.mcp.call("darkbox_run_control", {"action": "pause"})["paused"])
        self.release.set()
        return self.finish()

    def resume(self):
        return self.mcp.call("darkbox_run_control", {"action": "resume"})

    def assert_terminal(self, passed, count):
        data = self.finish()
        self.assertFalse(data["paused"])
        self.assertFalse(self.signal.exists())
        self.assertFalse(self.checkpoint.exists())
        self.assertEqual(len(self.reviews), count)
        self.assertEqual(len(self.builders), count * 2)
        self.assertIs(data["latest_verdict"]["final_pass"], passed)
        for rnd in range(1, count + 1):
            self.assertEqual(data["board_md"].count(f"HOST GATE VERDICT — Round {rnd:03d}"), 1)
        if count > 1:
            self.assertTrue(all("Round 002" in p and "repair-index" in p for p in self.builders[2:4]))

    def test_merge_resume_fail_build_pass(self):
        data = self.pause_at("build")
        self.assertEqual(data["resume_stage"], "layer1_council")
        self.assertEqual(read_pause_checkpoint(self.ops)["remaining_rounds"], 2)
        self.assertEqual(len(self.reviews), 0)
        with ThreadPoolExecutor(2) as pool:
            mcp = pool.submit(self.resume)
            hud = self.api("toggle-pause", {"project_epoch": self.epoch, "paused": False})
            self.assertEqual(sorted([mcp.result()["resumed_stage"], hud["resumed_stage"]]), ["", "layer1_council"])
        self.assert_terminal(True, 2)

    def test_pause_in_layer1(self):
        real = judge.run_layer1_checks

        def verify(*args, **kwargs):
            self.hold("layer1")
            return real(*args, **kwargs)

        with patch.object(judge, "run_layer1_checks", verify):
            self.assertEqual(self.pause_at("layer1")["resume_stage"], "build_team")
        state = self.mcp.call("darkbox_status", {})
        self.assertEqual((state["resume_stage"], state["resume_round"]), ("build_team", 2))
        self.assertEqual(self.resume()["resumed_stage"], "build_team")
        self.assert_terminal(True, 2)

    def test_pause_in_council_exhaust_budget(self):
        self.passes_at = 4
        self.assertEqual(self.pause_at("council", 2)["resume_stage"], "build_team")
        self.assertFalse(self.resume()["judge_started"])
        self.assert_terminal(False, 2)

    def test_pass_while_draining(self):
        self.passes_at = 1
        self.pause_at("council")
        self.assert_terminal(True, 1)

    def test_last_fail_while_draining(self):
        self.pause_at("council", 1)
        self.assert_terminal(False, 1)

    def test_judge_only_while_draining(self):
        self.assertFalse(self.pause_at("council", action="judge")["paused"])
        self.assertFalse(self.signal.exists())
        self.assertFalse(self.checkpoint.exists())
        self.assertEqual((len(self.builders), len(self.reviews)), (0, 1))

    def test_switch_drops_old_continuation(self):
        self.pause_at("build")
        self.api("switch", {"project_epoch": self.epoch, "run_name": "Status_page"})
        self.assertFalse(self.checkpoint.exists())
        self.assertFalse(self.resume()["resumed_stage"])
        self.assertEqual(len(self.reviews), 0)

    def test_stagnation_survives_two_pauses(self):
        self.passes_at = 4
        with patch("darkbox_foundry.workspace._commit_workspace", return_value=0):
            self.pause_at("build")
            self.assertEqual(read_pause_checkpoint(self.ops)["stagnant"], 1)
            self.hold_at = "council"
            self.entered.clear()
            self.release.clear()
            self.assertTrue(self.resume()["judge_started"])
            self.assertTrue(self.entered.wait(12))
            self.assertTrue(self.checkpoint.exists())
            self.mcp.call("darkbox_run_control", {"action": "pause"})
            self.release.set()
            self.assertEqual(self.finish()["resume_round"], 2)
            self.assertEqual(read_pause_checkpoint(self.ops)["stagnant"], 1)
            self.assertEqual(self.resume()["resumed_stage"], "build_team")
            self.assertTrue(self.finish()["stop_reason"].startswith("STAGNATION_AUTO_STOP"))
            self.assert_terminal(False, 2)

    def test_cancel_during_review_does_not_repeat_it(self):
        self.hold_at = "council"
        self.api("start", {"project_epoch": self.epoch, "extra_rounds": 2})
        self.assertTrue(self.entered.wait(12))
        self.assertTrue(self.mcp.call("darkbox_run_control", {"action": "pause"})["paused"])
        self.assertFalse(self.resume()["resumed_stage"])
        self.release.set()
        self.assert_terminal(True, 2)

    def test_cohosted_cli_keeps_hud_open_for_resume(self):
        from darkbox_foundry.sandbox import _write_pause_checkpoint

        self.foreground.set()
        self.signal.touch()
        _write_pause_checkpoint(self.ops, "build_team", 1, 1, [])
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(self.server.finish_foreground, dict(stop_reason="PAUSED_BY_OPERATOR(round=1)"))
            try:
                self.assertEqual(self.finish()["resume_stage"], "build_team")
                self.assertFalse(result.done())
                self.assertEqual(self.resume()["resumed_stage"], "build_team")
                self.assertTrue(result.result(timeout=15)["stop_reason"].startswith("HYBRID_JUDGE_PASSED"))
                self.assertTrue(all("Check this foreground task" in p for p in self.builders))
            finally:
                self.signal.unlink(missing_ok=True)
        self.assert_terminal(True, 2)

    def test_pause_before_first_dispatch_restarts_round_one(self):
        from darkbox_foundry import sandbox
        real_sync = sandbox.sync_all_profiles

        def sync(*args, **kwargs):
            self.hold("sync")
            return real_sync(*args, **kwargs)

        with patch.object(sandbox, "sync_all_profiles", sync):
            data = self.pause_at("sync", rounds=2)
        self.assertEqual((data["resume_stage"], data["resume_round"]), ("build_team", 1))
        self.assertEqual(self.builders, [])
        self.assertEqual(self.resume()["resumed_stage"], "build_team")
        self.assert_terminal(True, 2)

    def test_invalid_round_budget(self):
        valid = dict(next_stage="layer1_council", round=1, remaining_rounds=2,
                     builders=[dict(agent="peer", ok=True, rc=0)])
        for change in (dict(round=True), dict(round=0), dict(remaining_rounds=-1),
                       dict(remaining_rounds=1000000000), dict(remaining_rounds="3"),
                       dict(stagnant=[]), dict(next_stage="build_team"), dict(code_changes=-1)):
            with self.subTest(change=change):
                self.checkpoint.write_text(json.dumps({**valid, **change}))
                self.assertFalse(read_pause_checkpoint(self.ops))

    def test_checkpoint_blocks_judge_and_replacement_runs(self):
        self.pause_at("build", rounds=12)
        self.assertEqual(read_pause_checkpoint(self.ops)["remaining_rounds"], 11)
        saved = self.checkpoint.read_bytes()
        board = (self.ws / "BOARD.md").read_bytes()
        for action in ("judge", "start"):
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "Resume"):
                self.mcp.call("darkbox_run_control", {"action": action})
            self.assertEqual(self.checkpoint.read_bytes(), saved)
            self.assertTrue(self.signal.exists())
            self.assertEqual((self.ws / "BOARD.md").read_bytes(), board)
        self.assertTrue(self.resume()["judge_started"])
        self.assert_terminal(True, 2)

    def test_round_limit_before_any_dispatch(self):
        from darkbox_foundry.mcp_server import validate_patch
        for count in (0, -1, 13, True, 1.5, "12"):
            with self.subTest(count=count):
                with self.assertRaises(ValueError):
                    validate_patch({"max_rounds": count})
                with self.assertRaises(ValueError):
                    self.api("start", dict(project_epoch=self.epoch, extra_rounds=count))
        self.assertFalse(self.builders)

    def test_cli_round_limit_before_clear(self):
        import subprocess
        cfg = self.ops.parent / "test.toml"
        cfg.write_text('[foundry]\nmax_rounds=13\n')
        for extra in ([], ["--max-rounds", "13"], ["--max-rounds", "0"]):
            result = subprocess.run([sys.executable, "-m", "darkbox_foundry.cli", "-c", str(cfg),
                                     "run", "--serve", "0", *extra], capture_output=True, text=True, timeout=8)
            self.assertEqual(result.returncode, 2)
            self.assertIn("max_rounds", result.stderr)
            self.assertNotIn("listening", result.stderr)

    def test_real_cohosted_cli_at_max_rounds(self):
        import re
        import subprocess
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen

        root = self.ops.parent / "cohost"
        root.mkdir()
        config = root / "foundry.toml"
        build = """from pathlib import Path
import time
Path('../started').touch()
deadline = time.monotonic() + 20
while not Path('../release').exists():
    assert time.monotonic() < deadline
    time.sleep(.04)
Path('merged.txt').write_text('ready')
print('STATUS: MISSION_COMPLETE')
"""
        review = """from pathlib import Path
assert Path('merged.txt').read_text() == 'ready'
print('{"pass":true,"score":99,"summary":"checked merged result"}')
"""
        def role(group, name, source):
            return (f'[[{group}]]\nid="{name}"\nadapter="custom"\n'
                    f'profile_dir={json.dumps(str(root / name))}\nbinary={json.dumps(sys.executable)}\n'
                    f'custom_args={json.dumps(["-c", source])}\n')
        config.write_text('[foundry]\nbackend="local"\njudge_backend="host"\n'
                          f'verify_cmd={json.dumps([sys.executable, "-V"])}\n'
                          + role("builders", "Builder", build) + role("judges", "Reviewer", review))
        cli = [sys.executable, "-m", "darkbox_foundry.cli", "-c", str(config)]
        with (root / "cli.log").open("w") as log, subprocess.Popen(
                [*cli, "run", "--serve", "0", "--allow-single-slot", "--max-rounds", "12"],
                stdout=subprocess.PIPE, stderr=log, text=True) as proc:
            try:
                def wait_until(condition):
                    deadline = time.monotonic() + 20
                    while not condition():
                        self.assertIsNone(proc.poll(), "CLI stopped before Resume")
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(.04)
                wait_until((root / "started").exists)
                url = re.search(r"http://127\.0\.0\.1:\d+", (root / "cli.log").read_text())[0]

                def request(route, payload=None):
                    req = Request(url + "/api/" + route, data=json.dumps(payload).encode() if payload else None,
                                  headers={"Content-Type": "application/json"})
                    with urlopen(req, timeout=5) as response:
                        return json.load(response)

                epoch = request("live")["project_epoch"]
                self.assertTrue(request("toggle-pause", dict(project_epoch=epoch, paused=True))["paused"])
                (root / "release").touch()
                wait_until(lambda: not request("live")["running"])
                live = request("live")
                self.assertEqual((live["resume_stage"], live["remaining_rounds"]), ("layer1_council", 11))
                with self.assertRaises(HTTPError) as caught:
                    request("judge", dict(project_epoch=epoch))
                self.assertEqual(caught.exception.code, 409)
                caught.exception.close()
                for cmd in ("judge", "run"):
                    refused = subprocess.run([*cli, cmd], text=True, capture_output=True, timeout=10)
                    self.assertEqual(refused.returncode, 2)
                    self.assertIn("Resume", refused.stderr)
                self.assertTrue(request("toggle-pause", dict(project_epoch=epoch, paused=False))["judge_started"])
                stdout = proc.communicate(timeout=20)[0]
                self.assertEqual(proc.returncode, 0)
                result = json.loads(stdout)
                self.assertEqual(result["rounds_completed"], 1)
                self.assertEqual(result["rounds"][0]["ok_agents"], 1)
                self.assertTrue(result["rounds"][0]["judge_pass"])
            finally:
                (root / "release").touch()
                if proc.poll() is None:
                    proc.terminate()

"""Exercise live transitions, failover and the read-only HUD advisor."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from darkbox_foundry import advisor, live
from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.demo import demo_turn, prepare_demo
from darkbox_foundry.sandbox import run_foundry_loop
from darkbox_foundry.web import create_hud_server


class LivePipeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.options = prepare_demo(self.root)
        self.ws = self.options["workspace_dir"]
        self.ops = self.options["ops_room_dir"]

    def run_round(self, executor):
        options = dict(self.options, executor=executor, max_rounds=1, stagger_sec=0,
                       probe_capabilities=False)
        options.pop("name")
        return run_foundry_loop(**options)

    def test_transition_order_and_no_profile_paths(self):
        phases = []
        publish = live.Pipeline.publish

        def capture(pipeline):
            publish(pipeline)
            raw = pipeline.path.read_text()
            self.assertNotIn("profile", raw)
            stage = json.loads(raw)["phase"]
            if not phases or phases[-1] != stage:
                phases.append(stage)

        with patch.object(live.Pipeline, "publish", capture):
            self.run_round(demo_turn)
        self.assertEqual(phases, ["BUILD_TEAM", "MERGE_SYNC", "LAYER1_GATE", "ZONE2_COUNCIL", "IDLE"])
        final = live.snapshot(self.ops)
        self.assertEqual(len(final["builders"]), 3)
        self.assertTrue(all(j["read_only"] for j in final["judges"]))
        self.assertEqual(len(final["judges"]), 3)

    def test_failover_visible_before_return(self):
        for group in ("builders", "judges"):
            self.options[group][0] = AgentSpec(group, "codex", profile_dirs=[
                str(self.root / group / slot) for slot in ("one", "two")])

        def execute(spec, *args, **kwargs):
            if spec.adapter == "codex":
                if spec.profile_dir.endswith("one"):
                    return ExecResult(False, 1, "", "insufficient_quota", 0, True, [])
                row = next(r for r in live.snapshot(self.ops)[spec.id] if r["id"] == spec.id)
                self.assertEqual((row["active_slot"], row["failovers"], row["status"]), (2, 1, "running"))
            return demo_turn(spec, *args, **kwargs)

        self.run_round(execute)
        for group in ("builders", "judges"):
            self.assertTrue(any(r["failovers"] == 1 for r in live.snapshot(self.ops)[group]))

    def test_failed_executor_releases_pipeline(self):
        def fail(*args, **kwargs):
            raise RuntimeError("failed")
        with self.assertRaises(RuntimeError):
            self.run_round(fail)
        state = live.snapshot(self.ops)
        self.assertEqual(state["phase"], "IDLE")
        self.assertTrue(all(r["status"] == "interrupted" for r in state["builders"]))

    def test_preview_sources(self):
        (self.ws / "PREVIEW_URL.txt").write_text("https://example.org/app\n")
        self.assertEqual(advisor.preview(self.ws, "", None, 0), "https://example.org/app")
        self.assertEqual(advisor.preview(self.ws, "https://example.org/", None, 0), "https://example.org/")
        self.assertFalse(advisor.preview(self.ws, "javascript:alert(1)", None, 0))

    def test_preview_probes_real_http(self):
        with create_hud_server(port=0, **self.options) as server:
            thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
            thread.start()
            try:
                env = {"extra_ports": [f"{server.server_port}:8000"]}
                self.assertEqual(advisor.preview(self.ws, "", env, 0), f"http://127.0.0.1:{server.server_port}/")
            finally:
                server.shutdown()
                thread.join()

    def test_copilot_refuses_unknown_adapters(self):
        for name in ("custom", "opencode"):
            with self.assertRaises(ValueError):
                advisor.configure({"adapter": name, "profile_dir": "/tmp"})

    def test_copilot_never_mounts_the_real_workspace(self):
        spec = advisor.configure(dict(adapter="codex", profile_dir=str(self.root / "profile")))
        state = dict(latest_verdict={"final_score": 42}, backend="local", board_md="board note",
                     live_status=live.snapshot(self.ops))

        def check(spec, prompt, cwd, **kw):
            self.assertTrue(kw["read_only"])
            self.assertEqual(kw["judge_backend"], "docker")
            self.assertEqual(kw["arsenal_dir"], self.options["arsenal_dir"])
            self.assertFalse(cwd.is_relative_to(self.ws))
            self.assertEqual(list(cwd.iterdir()), [])
            for part in ("board note", "final_score", "CAPABILITY_MAP.md", "IDLE", "git log"):
                self.assertIn(part, prompt)
            return ExecResult(True, 0, "Review tests", "", 0, False, [])

        with patch.object(advisor, "run_agent_local", check):
            self.assertEqual(
                advisor.advise("Next?", state, self.ws, spec, "image", "none", arsenal_dir=self.options["arsenal_dir"]),
                "Review tests",
            )

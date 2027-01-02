"""Exercise live transitions, failover and the read-only HUD advisor."""
import json
import tempfile
import threading
import time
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
        # 1. Per-builder RuntimeError is isolated cleanly so peers are not killed, pipeline returns IDLE.
        def soft_fail(*args, **kwargs):
            raise RuntimeError("failed")
        res = self.run_round(soft_fail)
        self.assertFalse(res["rounds"][-1]["judge_pass"])
        state = live.snapshot(self.ops)
        self.assertEqual(state["phase"], "IDLE")
        self.assertTrue(all(r["status"] == "failed" for r in state["builders"]))

        # 2. Fatal ValueError aborts the round and releases the pipeline cleanly as interrupted.
        def fatal_fail(*args, **kwargs):
            raise ValueError("invalid sandbox config")
        with self.assertRaises(ValueError):
            self.run_round(fatal_fail)
        state2 = live.snapshot(self.ops)
        self.assertEqual(state2["phase"], "IDLE")
        self.assertTrue(all(r["status"] == "interrupted" for r in state2["builders"]))

    def test_pause_before_dispatch_has_no_merged_candidate(self):
        self.ops.mkdir(exist_ok=True)
        (self.ops / "PAUSE_FOUNDRY").touch()
        with patch("darkbox_foundry.sandbox.run_hybrid_judge") as judge:
            result = self.run_round(demo_turn)
        self.assertEqual(result["rounds_completed"], 0)
        judge.assert_not_called()
        self.assertFalse((self.ops / "pause_checkpoint.json").exists())

    def test_pause_after_merge_resume_continues_into_layer1_and_council(self):
        from urllib.request import Request, urlopen

        calls = []

        def fake_exec(spec, prompt, cwd, **kwargs):
            calls.append((spec.id, bool(kwargs.get("read_only"))))
            if kwargs.get("read_only"):
                return ExecResult(
                    True, 0,
                    json.dumps({"pass": True, "score": 95, "blockers": [], "advisories": [], "strengths": ["ok"], "summary": "Resumed Council pass"}),
                    "", 0.05, False, [],
                )
            (cwd / "feature.py").write_text("VALUE = 1\n", encoding="utf-8")
            (self.ops / "PAUSE_FOUNDRY").write_text("paused_from_hud\n", encoding="utf-8")
            return ExecResult(True, 0, "Built feature.py\nSTATUS: MISSION_COMPLETE\n", "", 0.05, False, [])

        # Round pauses right after BUILD_TEAM + MERGE_SYNC, writing pause_checkpoint.json
        res = self.run_round(fake_exec)
        self.assertEqual(res["stop_reason"], "PAUSED_BY_OPERATOR(round=1)")
        self.assertTrue((self.ops / "pause_checkpoint.json").is_file())
        self.assertFalse(any(ro for _, ro in calls), "Judges should not have run before resume")

        # Clicking Resume (/api/toggle-pause paused=false) continues straight into Layer 1 + Zone 2 Council
        opts = dict(self.options, backend="local", judge_backend="host", executor=fake_exec)
        with create_hud_server(port=0, **opts) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urlopen(f"{base}/api/live", timeout=10) as resp:
                    epoch = json.loads(resp.read().decode("utf-8"))["project_epoch"]
                req = Request(
                    f"{base}/api/toggle-pause",
                    data=json.dumps({"project_epoch": epoch, "paused": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                with urlopen(req, timeout=10) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(body["ok"])
                self.assertFalse(body["paused"])
                self.assertEqual(body["resumed_stage"], "layer1_council")
                self.assertTrue(body["judge_started"])

                # Wait for resumed Judge Council to finish
                deadline = time.time() + 15
                while time.time() < deadline:
                    with urlopen(f"{base}/api/live", timeout=10) as resp:
                        live_now = json.loads(resp.read().decode("utf-8"))
                    if not live_now["running"] and (live_now.get("latest_verdict") or {}).get("final_pass"):
                        break
                    time.sleep(0.1)
                self.assertTrue((live_now.get("latest_verdict") or {}).get("final_pass"))
                self.assertTrue(any(ro for _, ro in calls), "Resumed Council should have executed Judges")
                self.assertFalse((self.ops / "pause_checkpoint.json").exists())

                # Explicitly clicking Re-run Judge while paused also clears PAUSE_FOUNDRY cleanly
                (self.ops / "PAUSE_FOUNDRY").write_text("paused_from_hud\n", encoding="utf-8")
                req_j = Request(
                    f"{base}/api/judge",
                    data=json.dumps({"project_epoch": epoch, "mode": "council"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                with urlopen(req_j, timeout=10) as resp:
                    jbody = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(jbody["ok"])
                self.assertTrue(jbody["judge_started"])
                deadline2 = time.time() + 15
                while time.time() < deadline2:
                    with urlopen(f"{base}/api/live", timeout=10) as resp:
                        live_after = json.loads(resp.read().decode("utf-8"))
                    if not live_after["running"]:
                        break
                    time.sleep(0.1)
                self.assertFalse(live_after["paused"], "Re-run Judge must clear stale PAUSE_FOUNDRY instead of snapping back to Paused")
            finally:
                server.shutdown()
                thread.join(timeout=5)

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

    def test_copilot_mounts_real_workspace_readonly(self):
        spec = advisor.configure(dict(adapter="codex", profile_dir=str(self.root / "profile")))
        state = dict(latest_verdict={"final_score": 42}, backend="local", board_md="board note",
                     live_status=live.snapshot(self.ops))

        def check(spec, prompt, cwd, **kw):
            self.assertTrue(kw["read_only"])
            self.assertEqual(kw["judge_backend"], "docker")
            self.assertEqual(kw["arsenal_dir"], self.options["arsenal_dir"])
            self.assertEqual(cwd.resolve(), self.ws.resolve())
            self.assertIn("read-only access to the real project workspace", prompt)
            for part in ("board note", "final_score", "CAPABILITY_MAP.md", "IDLE", "git log"):
                self.assertIn(part, prompt)
            return ExecResult(True, 0, "Review tests", "", 0, False, [])

        with patch.object(advisor, "run_agent_local", check):
            self.assertEqual(
                advisor.advise("Next?", state, self.ws, spec, "image", "none", arsenal_dir=self.options["arsenal_dir"]),
                "Review tests",
            )

    def test_copilot_supports_host_mode_and_docker_mode_over_http(self):
        from urllib.request import Request, urlopen

        # 1. Host mode (judge_backend="host") works directly without Docker across supported CLIs
        for ad in ("agy", "codex", "claude", "grok"):
            spec = advisor.configure(dict(adapter=ad, profile_dir=str(self.root / f"prof-{ad}")))
            state = dict(latest_verdict={"final_score": 88}, backend="local", judge_backend="host",
                         board_md="host board note", live_status=live.snapshot(self.ops))

            def check_host(s, prompt, cwd, **kw):
                self.assertEqual(s.adapter, ad)
                self.assertTrue(kw["read_only"])
                self.assertEqual(kw["judge_backend"], "host")
                self.assertNotIn("docker_image", kw)
                self.assertEqual(cwd.resolve(), self.ws.resolve())
                if ad == "codex":
                    self.assertIn("codex -s read-only", prompt)
                else:
                    self.assertIn("do NOT call terminal, shell, or write tools", prompt)
                return ExecResult(True, 0, f"{ad} host advice", "", 0.02, False, [])

            with patch.object(advisor, "run_agent_local", check_host):
                reply = advisor.advise(
                    "Status?", state, self.ws, spec, "darkbox-foundry-sandbox:latest", "none",
                    arsenal_dir=self.options["arsenal_dir"], judge_backend="host",
                )
                self.assertEqual(reply, f"{ad} host advice")

        # 2. Docker mode forwards docker_image, docker_network, and allow_oauth_egress
        spec_docker = advisor.configure(dict(adapter="codex", profile_dir=str(self.root / "prof-docker")))
        state_docker = dict(latest_verdict={}, backend="docker", judge_backend="docker",
                            board_md="docker board note", live_status=live.snapshot(self.ops))

        def check_docker(s, prompt, cwd, **kw):
            self.assertTrue(kw["read_only"])
            self.assertEqual(kw["judge_backend"], "docker")
            self.assertEqual(kw["docker_image"], "custom-sandbox:v1")
            self.assertEqual(kw["docker_network"], "bridge")
            self.assertTrue(kw["allow_oauth_egress"])
            self.assertEqual(cwd.resolve(), self.ws.resolve())
            return ExecResult(True, 0, "docker advice", "", 0.02, False, [])

        with patch.object(advisor, "run_agent_local", check_docker):
            reply = advisor.advise(
                "Check build", state_docker, self.ws, spec_docker, "custom-sandbox:v1", "bridge",
                arsenal_dir=self.options["arsenal_dir"], judge_backend="docker", allow_oauth_egress=True,
            )
            self.assertEqual(reply, "docker advice")

        # 3. Live HUD POST /api/copilot respects backend="local", judge_backend="host" (no HTTP 502)
        captured = {}

        def fake_host_cli(s, prompt, cwd, **kw):
            captured.update(adapter=s.adapter, judge_backend=kw["judge_backend"], read_only=kw["read_only"])
            return ExecResult(True, 0, "Host Co-Pilot OK", "", 0.01, False, [])

        opts = dict(
            self.options,
            backend="local",
            judge_backend="host",
            copilot={"adapter": "agy", "profile_dir": str(self.root / "prof-agy")},
        )
        with patch.object(advisor, "run_agent_local", fake_host_cli):
            with create_hud_server(port=0, **opts) as server:
                thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
                thread.start()
                try:
                    req = Request(
                        f"http://127.0.0.1:{server.server_port}/api/copilot",
                        data=json.dumps({"message": "What failed?"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                    )
                    with urlopen(req, timeout=15) as resp:
                        self.assertEqual(resp.status, 200)
                        body = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(body["ok"])
                    self.assertEqual(body["reply"], "Host Co-Pilot OK")
                    self.assertEqual(captured, {"adapter": "agy", "judge_backend": "host", "read_only": True})
                finally:
                    server.shutdown()
                    thread.join()

    def test_pipeline_publish_concurrent_threads_and_windows_permission_retry(self):
        import os

        pipeline = live.Pipeline(self.ops)
        self.assertIsInstance(pipeline._publish_lock, type(threading.Lock()))
        errors = []
        specs = [
            AgentSpec(f"Agent-{i}", "codex", profile_dir=str(self.root / f"p{i}"))
            for i in range(6)
        ]

        def writer(idx):
            try:
                for step in range(25):
                    pipeline.agent(specs[idx], "builders", status="running" if step < 24 else "done")
                    if step % 5 == 0:
                        pipeline.phase("BUILD_TEAM", round=step // 5 + 1)
                    snap = live.snapshot(self.ops)
                    self.assertIn("phase", snap)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(len(specs))]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)
        self.assertEqual(errors, [], f"Concurrent publish/snapshot raised errors: {errors}")
        final = live.snapshot(self.ops)
        self.assertEqual(len(final["builders"]), len(specs))
        self.assertTrue(all(r["status"] == "done" for r in final["builders"]))
        self.assertEqual(list(self.ops.glob(".live_status_*.tmp")), [])

        # Transient PermissionError (Windows WinError 5) recovers via retry loop
        real_replace = os.replace
        calls = {"n": 0}

        def flaky_replace(src, dst):
            calls["n"] += 1
            if calls["n"] <= 3:
                raise PermissionError(13, "Access is denied")
            return real_replace(src, dst)

        with patch.object(live.os, "replace", side_effect=flaky_replace), patch.object(live.time, "sleep"):
            pipeline.phase("LAYER1_GATE")
        self.assertEqual(calls["n"], 4)
        self.assertEqual(live.snapshot(self.ops)["phase"], "LAYER1_GATE")
        self.assertEqual(list(self.ops.glob(".live_status_*.tmp")), [])

        # Persistent PermissionError cleans up temp file before propagating
        with patch.object(live.os, "replace", side_effect=PermissionError(13, "Access is denied")), patch.object(live.time, "sleep"):
            with self.assertRaises(PermissionError):
                pipeline.phase("ZONE2_COUNCIL")
        self.assertEqual(list(self.ops.glob(".live_status_*.tmp")), [])

"""Ordered profile pools and end-to-end live HUD tests using real subprocesses."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

from darkbox_foundry.adapters import AgentSpec, detect_rate_limit, run_agent_local, run_with_failover
from darkbox_foundry.cli import _parse_specs
from darkbox_foundry.judge import run_hybrid_judge
from darkbox_foundry.skill_sync import sync_all_profiles
from scripts.live_fixture import live_fixture


class ProfilePoolTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.pool = [str(self.root / name) for name in ("first", "second")]

    def test_quota_indicators(self):
        for message in ("429", "HTTP 429 Too Many Requests", "Rate limit", "usage limit",
                        "try again in", "insufficient_quota", "out of credits", "5-hour limit"):
            self.assertTrue(detect_rate_limit("", message), message)
        # Random hex Docker container hostnames containing "429" must never trigger rate-limit cooldown
        for benign in ("slot1_uid=10001 host=a3f429c81b02 ok", "commit 429a1f2 passed", "id=abc429"):
            self.assertFalse(detect_rate_limit(benign, ""), benign)

    def test_rules_and_skills_for_all_slots(self):
        spec, = _parse_specs([dict(id="writer", adapter="codex", profile_dirs=self.pool)])
        rule = self.root / "rule"
        rule.write_text("rules")
        skill = self.root / "skills" / "check"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("check")
        result = sync_all_profiles([spec], rules_file=rule, skill_roots=[skill.parent], portable=True)
        self.assertEqual(result["profiles_count"], 2)
        for path in self.pool:
            self.assertEqual((Path(path) / "AGENTS.md").read_text(), "rules")
            self.assertEqual((Path(path) / "skills/check/SKILL.md").read_text(), "check")

    def test_legacy_profile(self):
        spec = AgentSpec("writer", "codex", self.pool[0])
        self.assertEqual(spec.profile_dirs, self.pool[:1])

    def test_invalid_pool(self):
        for invalid in ("path", [" "], [False], []):
            with self.assertRaises(ValueError):
                AgentSpec("writer", "codex", profile_dirs=invalid)

    def test_real_subprocess_retries_once_and_skips_cooled_slot(self):
        script = """import os,sys
if os.environ['HOME'].endswith('first'): sys.exit('insufficient_quota')
print('completed')
"""
        agent = AgentSpec("writer", "custom", profile_dirs=self.pool, binary=sys.executable,
                          custom_args=["-c", script])
        for _ in range(2):
            result = run_with_failover(run_agent_local, agent, "run", self.root)
            self.assertTrue(result.ok, result)
            self.assertEqual(agent.slots(), dict(active_slot=2, slot_count=2, failovers=1))

    def test_all_slots_exhausted(self):
        spec = AgentSpec("reader", "custom", profile_dirs=self.pool, binary=sys.executable,
                         custom_args=["-c", "print('out of credits')"])
        result = run_with_failover(run_agent_local, spec, "review", self.root)
        self.assertFalse(result.ok)
        self.assertTrue(result.rate_limited)
        self.assertEqual(spec.slots()["active_slot"], 0)

    def test_judge_retries_same_review(self):
        script = """import os,sys,json
if os.environ['HOME'].endswith('first'): sys.exit('usage limit')
print(json.dumps({'pass': True, 'score': 96, 'summary': 'Reviewed'}))
"""
        spec = AgentSpec("reviewer", "custom", profile_dirs=self.pool, binary=sys.executable,
                         custom_args=["-c", script])
        ws = self.root / "ws"
        ws.mkdir()
        result = run_hybrid_judge(ws, self.root / "ops", [spec], verify_cmd=[sys.executable, "-V"])
        self.assertTrue(result["final_pass"], result)
        self.assertEqual(result["layer2"]["judges"][0]["active_slot"], 2)

    def test_hud_inject_runs_both_peers_and_publishes_verdict(self):
        with live_fixture("127.0.0.1") as (url, ws):
            with urlopen(url + "/api/live", timeout=5) as live:
                epoch = json.load(live)["project_epoch"]
            with urlopen(url + "/api/inject", json.dumps(dict(message="Check both peers", project_epoch=epoch,
                         auto_run=True, extra_rounds=1)).encode(), timeout=5) as response:
                self.assertTrue(json.load(response)["engine_started"])
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                with urlopen(url + "/api/live", timeout=5) as response:
                    data = json.load(response)
                if not data["running"]:
                    break
                time.sleep(.2)
            self.assertFalse(data["running"])
            self.assertFalse(data["worker_error"])
            self.assertEqual(data["builders"][0]["active_slot"], 2)
            self.assertEqual(data["builders"][0]["failovers"], 1)
            self.assertNotIn("profile_dir", data["builders"][0])
            verdict = data["latest_verdict"]
            self.assertTrue(verdict["final_pass"])
            self.assertEqual(len(verdict["layer1"]["builders"]), 2)
            self.assertEqual(verdict["layer2"]["judges_ok"], 1)
            for name in ("Alpha", "Beta"):
                self.assertIn(name + " completed", (ws / "BOARD.md").read_text())

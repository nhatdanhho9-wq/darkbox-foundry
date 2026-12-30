"""A first-time trial must not inherit implementation clues or gate scores."""
from pathlib import Path
import sys
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.judge import run_hybrid_judge


class TrialBoundary(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.ws, self.ops = root / "work", root / "ops"
        self.ws.mkdir()
        self.judges = [AgentSpec("Trial", "codex", str(root / "profile"), focus="blind_user_trial")]
        self.peers = [{"agent": "internal-one", "ok": True, "rc": 0},
                      {"agent": "internal-two", "ok": False, "rc": 1}]

    def test_trial_receives_only_user_facing_context(self):
        (self.ws / "README.md").write_text("Start using the green button")
        for filename in ("BOARD.md", "CAPABILITY_MAP.md", "internal-engine.py"):
            (self.ws / filename).write_text("internal-only")
        prompts = []

        def review(spec, prompt, cwd, **options):
            prompts.append(prompt)
            return ExecResult(True, 0, '{"score":90,"pass":true,"summary":"Works"}', "", 0, False, [])

        result = run_hybrid_judge(self.ws, self.ops, self.judges, executor=review,
                                  verify_cmd=[sys.executable, "-c", "print('verified')"],
                                  builder_results=self.peers)
        self.assertIn("PARTIAL_BUILDER_PARTICIPATION", str(result["layer1"]["warnings"]))
        self.assertEqual(len(prompts), 1)
        self.assertIn("Start using the green button", prompts[0])
        for spoiler in ("internal-", "LAYER 1 RESULT", "PARTIAL_BUILDER_PARTICIPATION", "WORKSPACE FILES"):
            self.assertNotIn(spoiler, prompts[0])

    def test_partial_run_without_verification_cannot_reach_review(self):
        result = run_hybrid_judge(self.ws, self.ops, self.judges, builder_results=self.peers,
                                  executor=lambda *a, **kw: self.fail("Unverified partial round"))
        self.assertTrue(result["layer2"]["skipped"])
        self.assertFalse(result["final_pass"])

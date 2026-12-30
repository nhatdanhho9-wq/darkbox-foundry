"""Fail closed on missing peer work and preserve auditable verification results."""
import json
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest

from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.doctor import generate_auto_config, run_doctor
from darkbox_foundry.judge import parse_judge_json, run_hybrid_judge, run_layer1_checks
from darkbox_foundry.sandbox import run_foundry_loop


class GateEvidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ws = self.root / "workspace"
        self.ws.mkdir()
        self.ops = self.root / "ops"

    def test_skipped_verification_cannot_earn_full_credit_or_pass_alone(self):
        result = run_hybrid_judge(self.ws, self.ops, [])
        self.assertFalse(result["final_pass"])
        layer = result["layer1"]
        self.assertEqual(layer["score"], 50)
        self.assertIsNone(layer["checks"]["verify_cmd_pass"])
        self.assertEqual(layer["verification"]["status"], "not_configured")
        self.assertIsNone(layer["verification"]["exit_code"])

    def test_private_verdict_keeps_real_exit_and_sanitized_output(self):
        token = "ghp_" + "v" * 32
        cmd = [sys.executable, "-c", "import sys; print('probe',sys.argv[1]); sys.exit(7)", token]
        result = run_hybrid_judge(self.ws, self.ops, [], verify_cmd=cmd)
        self.assertFalse(result["final_pass"])
        verdict = next((self.ops / "verdicts").glob("*.json")).read_text()
        self.assertNotIn(token, verdict)
        evidence = json.loads(verdict)["layer1"]["verification"]
        self.assertEqual(evidence["stdout"].strip(), "probe [redacted]")
        self.assertEqual(evidence["exit_code"], 7)
        self.assertEqual(evidence["status"], "failed")

    def test_empty_unittest_discovery_is_not_a_pass(self):
        layer = run_layer1_checks(self.ws, [sys.executable, "-m", "unittest", "discover", "-v"])
        self.assertFalse(layer["pass"])
        self.assertEqual(layer["verification"]["status"], "no_tests")
        self.assertIn("Ran 0 tests", layer["verification"]["stderr"])

    def test_verbose_test_names_and_exit_code_are_retained(self):
        (self.ws / "test_demo.py").write_text(
            "import unittest\nclass Sample(unittest.TestCase):\n"
            "    def test_utf8(self): self.assertEqual('é'.encode().decode(), 'é')\n", encoding="utf-8")
        result = run_layer1_checks(self.ws, [sys.executable, "-m", "unittest", "discover", "-v"])
        self.assertEqual(result["score"], 100)
        self.assertIn("test_utf8", result["verification"]["stderr"])
        self.assertEqual(result["verification"]["exit_code"], 0)

    def test_failed_peer_blocks_promotion_even_with_successful_verifier(self):
        peers = [AgentSpec(f"Peer-{rc}", "custom", str(self.root / f"p{rc}"),
                           binary=sys.executable, custom_args=["-c", f"raise SystemExit({rc})"])
                 for rc in (0, 3)]
        loop = run_foundry_loop(
            workspace_dir=self.ws, runs_archive_dir=self.root / "runs", arsenal_dir=self.root / "arsenal",
            ops_room_dir=self.ops, builders=peers, max_rounds=1, stagger_sec=0, probe_capabilities=False,
            verify_cmd=[sys.executable, "-c", "from pathlib import Path; assert Path('BOARD.md').is_file()"])
        turn = loop["rounds"][0]
        self.assertEqual([a["rc"] for a in turn["agents"]], [0, 3])
        self.assertFalse(turn["judge_pass"])
        self.assertIn("Council skipped (layer1_failed)", (self.ws / "BOARD.md").read_text(encoding="utf-8"))
        saved = json.loads(next((self.ops / "verdicts").glob("*.json")).read_text())
        self.assertTrue(saved["layer1"]["checks"]["verify_cmd_pass"])
        self.assertFalse(saved["layer1"]["checks"]["builders_ready"])
        self.assertFalse(saved["final_pass"])

    def test_unavailable_judges_leave_diagnostics_without_casting_votes(self):
        judges = [
            AgentSpec("Missing", "custom", str(self.root / "missing"),
                      binary=str(self.root / "no-such-executable")),
            AgentSpec("Malformed", "custom", str(self.root / "malformed"),
                      binary=sys.executable, custom_args=["-c", "print('private raw output')"]),
            AgentSpec("Failed", "custom", str(self.root / "failed"),
                      binary=sys.executable, custom_args=["-c", "raise SystemExit(7)"]),
        ]
        result = run_hybrid_judge(self.ws, self.ops, judges, verify_cmd=[sys.executable, "-V"])
        self.assertFalse(result["final_pass"])
        layer = result["layer2"]
        self.assertEqual((layer["pass_votes"], layer["judges_ok"], layer["judges_total"]), (0, 0, 3))
        self.assertIn("[Missing] JUDGE_LAUNCH_FAILED:FileNotFoundError", layer["blockers"])
        self.assertIn("[Malformed] UNPARSEABLE_JUDGE_JSON", layer["blockers"])
        self.assertIn("[Failed] JUDGE_EXIT:7", layer["blockers"])
        self.assertNotIn("private raw output", json.dumps(result))
        saved = json.loads(next((self.ops / "verdicts").glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual(saved["layer2"], layer)

        # One valid reply must survive another process failing to launch.
        judges[1].custom_args = ["-c", """print('{"pass":true,"score":94}')"""]
        partial = run_hybrid_judge(self.ws, self.ops, judges, verify_cmd=[sys.executable, "-V"])
        self.assertFalse(partial["final_pass"])
        votes = partial["layer2"]
        self.assertEqual((votes["pass_votes"], votes["judges_ok"], votes["quorum_needed"]), (1, 1, 2))
        self.assertEqual(votes["avg_score"], 94)

    def test_stderr_verdict_counts_and_auth_prompt_does_not_vote(self) -> None:
        payload = '{"pass": true, "score": 96, "blockers": [], "strengths": ["ok"], "summary": "ship"}'
        auth = "Authentication required. Please visit the URL to log in:\nhttps://example.invalid/oauth\n"

        def fake_exec(spec, prompt, cwd, **kwargs):
            if spec.id == "StderrJson":
                return ExecResult(True, 0, "", payload, 0.1, False, [])
            return ExecResult(True, 0, "   ", auth, 0.1, False, [])

        judges = [
            AgentSpec("StderrJson", "custom", str(self.root / "stderr-json"), binary="x"),
            AgentSpec("NeedsAuth", "custom", str(self.root / "needs-auth"), binary="x"),
        ]
        result = run_hybrid_judge(self.ws, self.ops, judges, verify_cmd=[sys.executable, "-V"], executor=fake_exec)
        layer = result["layer2"]
        self.assertEqual((layer["pass_votes"], layer["judges_ok"], layer["judges_total"]), (1, 1, 2))
        self.assertEqual(layer["avg_score"], 96.0)
        self.assertIn("[NeedsAuth] JUDGE_AUTH_REQUIRED", layer["blockers"])
        blob = json.dumps(result)
        self.assertNotIn("example.invalid", blob)
        self.assertNotIn("private raw output", blob)

        alone = run_hybrid_judge(
            self.ws, self.ops, judges[:1], verify_cmd=[sys.executable, "-V"], executor=fake_exec,
        )
        self.assertTrue(alone["final_pass"])
        self.assertEqual(alone["final_score"], 97.2)

    def test_string_false_cannot_cast_a_yes_vote(self):
        self.assertFalse(parse_judge_json('{"pass":"false","score":100}')["pass"])
        self.assertFalse(parse_judge_json('{"pass":true}')["pass"])

    def test_settings_and_empty_auth_files_do_not_supply_second_slot(self):
        for name in (".grok/user-settings.json", ".grok/settings.json", ".codex/auth.json"):
            file = self.root / name
            file.parent.mkdir(exist_ok=True)
            file.write_text("{}")
        (self.root / ".grok/auth.json").touch()
        rep = run_doctor(home_dir=self.root, profiles_root=self.root / "profiles", env={},
                         which_fn=lambda b: b if b in ("codex", "grok") else None,
                         probe_versions=False, probe_docker_image=False)
        self.assertEqual(rep["authenticated_vendors"], ["codex"])
        self.assertFalse(rep["meets_min_slots"])
        cfg = tomllib.loads(generate_auto_config(rep, backend="docker"))
        self.assertEqual(Path(cfg["builders"][0]["profile_dir"]), self.root / "profiles/codex-main")

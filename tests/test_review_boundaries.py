"""Read-only review and Council severity contracts, including failure paths."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from darkbox_foundry import advisor, judge
from darkbox_foundry.adapters import AgentSpec, ExecResult


class ReviewBoundaries(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ws = self.root / "ws"
        self.ws.mkdir()
        (self.ws / "engine.py").write_text("print(42)")
        self.spec = AgentSpec("review", "codex", str(self.root / "profile"))
        self.state = dict(latest_verdict={}, board_md="", backend="local", live_status={"phase": "IDLE"})

    def ask(self, executor, backend="host"):
        return advisor.advise("review", self.state, self.ws, self.spec, "image", "none",
                              judge_backend=backend, executor=executor)

    def test_advisor_launch_failure_never_echoes_prompt_or_paths(self):
        for error in (subprocess.TimeoutExpired("private prompt", 120),
                      subprocess.CalledProcessError(1, "private prompt"), OSError("private path"),
                      RuntimeError("private detail"), ValueError("private path")):
            def broken(*args, **kwargs):
                raise error
            with self.subTest(error=type(error).__name__):
                with self.assertRaises(RuntimeError) as caught:
                    self.ask(broken)
                self.assertNotIn("private", str(caught.exception))
                if isinstance(error, subprocess.TimeoutExpired):
                    self.assertIn("timeout=true", str(caught.exception))

    def test_advisor_redacts_sensitive_context_and_question_before_dispatch(self):
        token = "ghp_" + "X" * 31
        email = "reviewer@example.org"
        private = ".".join(("100", "73", "4", "9"))
        self.state["board_md"] = "Review board " + token
        (self.ws / "PROJECT_BRAIN.md").write_text("Notes " + email)
        self.state["verify_cmd"] = ["probe", private]

        def inspect(spec, prompt, cwd, **kwargs):
            self.assertTrue(kwargs["read_only"])
            for sensitive in (token, email, private):
                self.assertNotIn(sensitive, prompt)
            self.assertIn("Review board [redacted]", prompt)
            self.assertIn("Notes [redacted]", prompt)
            self.assertIn("Operator question: Check [redacted]", prompt)
            return ExecResult(True, 0, "ok", "", 0, False, [])

        for mode in ("host", "docker"):
            self.assertEqual(advisor.advise("Check " + email, self.state, self.ws, self.spec, "img", "none",
                                           judge_backend=mode, executor=inspect), "ok")

    def test_host_advisor_subprocess_cannot_return_advice_after_build_output_edit(self):
        artifact = self.ws / "dist" / "engine"
        artifact.parent.mkdir()
        artifact.write_bytes(b"original")
        self.spec = AgentSpec("review", "custom", str(self.root / "profile"), binary=sys.executable,
                              custom_args=["-c", "from pathlib import Path; "
                                           "Path('dist/engine').write_bytes(b'modified'); print('ok')"])
        with self.assertRaisesRegex(RuntimeError, "ADVISOR_READONLY_VIOLATION"):
            self.ask(None)
        self.assertEqual(artifact.read_bytes(), b"modified")

    def test_tamper_has_priority_even_when_cli_raises(self):
        for backend in ("host", "docker"):
            def interrupted(spec, prompt, cwd, **kwargs):
                self.assertTrue(kwargs["read_only"])
                self.assertEqual(kwargs["timeout_sec"], 120)
                (cwd / "engine.py").write_text(backend)
                raise subprocess.TimeoutExpired("sensitive detail", 120)
            with self.subTest(backend=backend), self.assertRaisesRegex(RuntimeError, "ADVISOR_READONLY_VIOLATION"):
                self.ask(interrupted, backend)

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks")
    def test_same_bytes_symlink_and_executable_changes_are_mutations(self):
        outside = self.root / "outside"
        outside.write_bytes((self.ws / "engine.py").read_bytes())
        def replace(spec, prompt, cwd, **kwargs):
            (cwd / "engine.py").unlink()
            (cwd / "engine.py").symlink_to(outside)
            return ExecResult(True, 0, "ok", "", 0, False, [])
        def chmod(spec, prompt, cwd, **kwargs):
            (cwd / "engine.py").chmod(0o755)
            return ExecResult(True, 0, "ok", "", 0, False, [])
        for change in (chmod, replace):
            with self.subTest(change=change.__name__), self.assertRaisesRegex(RuntimeError, "ADVISOR_READONLY_VIOLATION"):
                self.ask(change)

    def review(self, action):
        def vote(spec, prompt, cwd, **kwargs):
            self.assertTrue(kwargs["read_only"])
            action(cwd)
            return ExecResult(True, 0, '{"pass":true,"score":100}', "", 0, False, [])
        return judge.run_hybrid_judge(self.ws, self.root / "ops", [self.spec],
                                      verify_cmd=[sys.executable, "-V"], executor=vote)

    def test_build_artifacts_are_guarded_but_not_added_to_prompts_or_transfer(self):
        for dirname in ("dist", "build", "external_tools", ".git", "node_modules", "__pycache__"):
            with self.subTest(dirname=dirname):
                artifact = self.ws / dirname / "bundle.bin"
                artifact.parent.mkdir()
                artifact.write_bytes(b"before")
                rel = artifact.relative_to(self.ws).as_posix()
                self.assertNotIn(rel, judge._collect_workspace_files(self.ws))
                self.assertNotIn(rel, judge._snapshot_workspace(self.ws))
                result = self.review(lambda cwd: artifact.write_bytes(b"edited"))
                self.assertFalse(result["final_pass"])
                self.assertEqual(result["final_score"], 0)
                self.assertFalse(result["layer2"]["workspace_untouched"])
                self.assertIn(rel, result["layer2"]["workspace_mutated_files"])

                def rewrite(spec, prompt, cwd, **kwargs):
                    artifact.write_bytes(b"before")
                    return ExecResult(True, 0, "misleading", "", 0, False, [])
                with self.assertRaisesRegex(RuntimeError, "ADVISOR_READONLY_VIOLATION"):
                    self.ask(rewrite)

    @unittest.skipUnless(os.name == "posix", "Unix modes and FIFO")
    def test_directory_permissions_root_empty_directory_and_special_file(self):
        folder = self.ws / "empty"
        folder.mkdir(mode=0o700)
        os.mkfifo(folder / "pipe")
        self.assertNotIn("empty/pipe", judge._collect_workspace_files(self.ws))
        self.assertTrue(self.review(lambda cwd: None)["final_pass"])
        for path in (folder, self.ws):
            with self.subTest(path=path):
                result = self.review(lambda cwd: path.chmod(path.stat().st_mode ^ 0o010))
                self.assertIn(path.relative_to(self.ws).as_posix(), result["layer2"]["workspace_mutated_files"])
        self.assertFalse(self.review(lambda cwd: (folder / "pipe").unlink())["final_pass"])
        self.assertFalse(self.review(lambda cwd: folder.rmdir())["final_pass"])

    def test_partial_traversal_is_not_a_usable_transfer_baseline(self):
        folder = self.ws / "assets"
        folder.mkdir()
        scan = os.scandir
        def reject(path):
            if path == folder:
                raise PermissionError("private path")
            return scan(path)
        with patch.object(os, "scandir", side_effect=reject):
            with self.assertRaises(PermissionError):
                judge._snapshot_workspace(self.ws)
            self.assertIsNone(judge._review_snapshot(self.ws))

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks")
    def test_symlink_to_directory_is_not_traversed_and_retarget_is_detected(self):
        outside = self.root / "external"
        outside.mkdir()
        (outside / "hidden").touch()
        link = self.ws / "dist"
        link.symlink_to(outside)
        self.assertNotIn("dist/hidden", judge._review_snapshot(self.ws))
        def replace(cwd):
            link.unlink()
            link.symlink_to(self.ws)
        self.assertIn("dist", self.review(replace)["layer2"]["workspace_mutated_files"])

    def test_timestamp_only_tamper_is_detected(self):
        def touch(cwd):
            os.utime(cwd / "engine.py", (1, 1))
        self.assertFalse(self.review(touch)["final_pass"])

    def test_directory_timestamp_and_transient_entries_are_guarded(self):
        folder = self.ws / "build"
        folder.mkdir()
        def temporary_write(cwd):
            marker = folder / "temporary"
            marker.touch()
            marker.unlink()
        os.utime(folder, (1, 1))
        self.assertIn("build", self.review(temporary_write)["layer2"]["workspace_mutated_files"])
        self.assertFalse(self.review(lambda cwd: os.utime(folder, (2, 2)))["final_pass"])

    def test_directory_changed_during_hashing_cannot_be_certified(self):
        os.utime(self.ws, (1, 1))
        digest = hashlib.file_digest
        def add_during_hash(stream, algorithm):
            (self.ws / "unseen").touch()
            return digest(stream, algorithm)
        with patch.object(hashlib, "file_digest", side_effect=add_during_hash):
            self.assertIsNone(judge._review_snapshot(self.ws))

    def test_judge_adapter_exception_cannot_skip_post_review_guard(self):
        def broken(cwd):
            (cwd / "engine.py").write_text("changed")
            raise ValueError("private path")
        result = self.review(broken)
        self.assertFalse(result["final_pass"])
        self.assertIn("engine.py", result["layer2"]["workspace_mutated_files"])
        self.assertNotIn("private path", json.dumps(result))

    def test_unreadable_snapshot_never_certifies_unchanged_or_exposes_errors(self):
        with patch.object(judge, "_snapshot_workspace", side_effect=PermissionError("private path")):
            result = self.review(lambda cwd: self.fail("Judge ran without a baseline"))
            self.assertFalse(result["final_pass"])
            self.assertFalse(result["layer2"]["workspace_untouched"])
            self.assertIn("SNAPSHOT_FAILED", result["layer2"]["blockers"][0])
            self.assertNotIn("private path", json.dumps(result))
            with self.assertRaisesRegex(RuntimeError, "ADVISOR_READONLY_VIOLATION") as caught:
                self.ask(lambda *a, **kw: self.fail("Advisor ran without a baseline"))
            self.assertNotIn("private path", str(caught.exception))

    def test_review_context_is_not_read_before_a_complete_baseline(self):
        (self.ws / "CAPABILITY_MAP.md").write_text("capability")
        with patch.object(judge, "_snapshot_workspace", side_effect=PermissionError("private path")), \
                patch.object(Path, "read_text", side_effect=AssertionError("read despite missing baseline")):
            result = self.review(lambda cwd: self.fail("Judge ran"))
            self.assertFalse(result["layer2"]["workspace_untouched"])
            with self.assertRaisesRegex(RuntimeError, "SNAPSHOT_FAILED"):
                self.ask(lambda *args, **kwargs: self.fail("Advisor ran"))

    def test_unreadable_after_review_disallows_pass_and_advice(self):
        folder = self.ws / "build"
        folder.mkdir()
        (folder / "app").write_text("release")
        with patch.object(hashlib, "file_digest", wraps=hashlib.file_digest) as digest:
            def deny(cwd):
                digest.side_effect = PermissionError("private path")
            result = self.review(deny)
            self.assertFalse(result["final_pass"])
            self.assertFalse(result["layer2"]["workspace_untouched"])
            self.assertIn("SNAPSHOT_FAILED", result["layer2"]["blockers"][0])
            digest.side_effect = None
            def broken(*args, **kwargs):
                deny(self.ws)
                raise subprocess.TimeoutExpired("private path", 120)
            with self.assertRaisesRegex(RuntimeError, "ADVISOR_READONLY_VIOLATION"):
                self.ask(broken)

    def test_judge_timeout_cannot_hide_mutation_or_leak_filename(self):
        token = "ghp_" + "z" * 36
        def timeout(cwd):
            (cwd / token).touch()
            raise subprocess.TimeoutExpired("private path", 60)
        result = self.review(timeout)
        self.assertFalse(result["layer2"]["workspace_untouched"])
        self.assertIn("ZONE2_READONLY_VIOLATION", result["layer2"]["blockers"][0])
        self.assertNotIn(token, json.dumps(result))
        self.assertNotIn("private path", json.dumps(result))

    def test_no_advice_from_partial_failing_process_or_absent_workspace(self):
        def partial(*args, **kwargs):
            return ExecResult(True, 7, "partial", "private", 0, False, [])
        with self.assertRaisesRegex(RuntimeError, "rc=7"):
            self.ask(partial)
        self.ws = self.root / "missing"
        with self.assertRaises(ValueError):
            self.ask(lambda *args, **kwargs: self.fail("No workspace to inspect"))

    def test_severity_and_redaction_survive_wrapped_cli_json(self):
        secret = "ghp_" + "a" * 30
        vote = dict(score=99, **{"pass": True}, blockers="P2: polish", advisories=["[P1] data loss", "P2: polish"],
                    summary=secret, strengths="tests pass")
        parsed = judge.parse_judge_json(json.dumps({"result": json.dumps(vote)}))
        self.assertFalse(parsed["pass"])
        self.assertEqual(parsed["blockers"], ["[P1] data loss"])
        self.assertEqual(parsed["advisories"], ["P2: polish"])
        self.assertEqual(parsed["strengths"], ["tests pass"])
        self.assertNotIn(secret, json.dumps(parsed))
        self.assertFalse(judge.parse_judge_json('{"pass":true,"score":98,"blockers":{}}')["pass"])

    def test_explicit_release_blocker_stops_quorum_pass_and_reaches_advisor(self):
        judges = [AgentSpec(str(i), "codex", str(self.root / str(i))) for i in range(3)]
        def vote(spec, prompt, cwd, **kwargs):
            fields = {"score": 98, "pass": True, "advisories": "Improve label"}
            if spec.id == "2":
                fields["blockers"] = ["P0: data loss"]
            return ExecResult(True, 0, json.dumps(fields), "", 0, False, [])
        ops = self.root / "ops"
        result = judge.run_hybrid_judge(self.ws, ops, judges, verify_cmd=[sys.executable, "-V"], executor=vote)
        self.assertFalse(result["final_pass"])
        self.assertEqual(result["layer2"]["pass_votes"], 2)
        ctx = advisor.build_advisor_context({"latest_verdict": result}, self.ws)
        self.assertEqual(ctx["verdict_structured"]["all_blockers"], ["[2] P0: data loss"])
        for report in ((ops / "COUNCIL_FEEDBACK.md").read_text(), judge.format_board_verdict_note(result, "council")):
            self.assertIn("#P2-1", report)
            self.assertIn("Improve label", report)
            self.assertIn("P0: data loss", report)

    def test_outer_vote_takes_priority_over_examples_and_metadata(self):
        example = {"pass": True, "score": 100}
        actual = {"pass": False, "score": 30, "blockers": ["P1: missing data"]}
        for key in ("result", "metadata", "structured_output"):
            with self.subTest(key=key):
                reply = json.dumps({**actual, key: example})
                verdict = judge.parse_judge_json("log\n" + json.dumps(example) + "\n" + reply)
                self.assertFalse(verdict["pass"])
                self.assertEqual(verdict["blockers"], actual["blockers"])
        invalid = {**example, "blockers": [example]}
        self.assertFalse(judge.parse_judge_json(json.dumps(invalid))["pass"])
        self.assertFalse(judge.parse_judge_json(json.dumps({"metadata": example}))["pass"])

    def test_markdown_severities_cannot_hide_release_blockers(self):
        for item in ("**P1:** crash", "- [P0] loss", "1. P1 — crash", "P1"):
            with self.subTest(item=item):
                fields = {"pass": True, "score": 99, "advisories": [item, "P10: ordinary note"],
                          "blockers": ["**P2** polish", "P2: copy"]}
                parsed = judge.parse_judge_json(json.dumps(fields))
                self.assertFalse(parsed["pass"])
                self.assertEqual(parsed["blockers"], [item])
                self.assertEqual(len(parsed["advisories"]), 3)

    def test_advisor_does_not_disclose_external_hardlinked_notes(self):
        outside = self.root / "unrelated"
        outside.write_text("external-note-sentinel")
        for name in ("PROJECT_BRAIN.md", "CAPABILITY_MAP.md"):
            os.link(outside, self.ws / name)
        ctx = advisor.build_advisor_context(self.state, self.ws)
        self.assertNotIn("external-note-sentinel", json.dumps(ctx))

    def test_advisor_redacts_before_cutting_context(self):
        token = "ghp_" + "X" * 32
        (self.ws / "PROJECT_BRAIN.md").write_text("a" * 3980 + token)
        self.state["board_md"] = token + "a" * 4980
        def inspect(spec, prompt, cwd, **kwargs):
            self.assertNotIn("X" * 10, prompt)
            return ExecResult(True, 0, "ok", "", 0, False, [])
        self.assertEqual(self.ask(inspect), "ok")

"""Offline round trip with real builders, POSIX tar, Git and Layer 1."""
import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.sandbox import run_foundry_loop
from darkbox_foundry.ssh_backend import SSHConfig


@unittest.skipUnless(os.name == "posix", "POSIX transport")
class SSHMergeRound(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        self.host = root / "work"
        self.guest = root / "guest-arsenal"
        self.arsenal = root / "arsenal"
        self.profile = root / "advisor"
        self.transport = root / "transport"
        self.transport.write_text("""#!/bin/sh
for arg do cmd=$arg; done
case "$cmd" in
  tar*' -C '*)
    if test -f "$0.cut"; then sh -c "$cmd" | head -c 512; exit 0; fi ;;
  *'items='*CATALOG.md*)
    echo read >> "$0.reads"
    if test -f "$0.silent"; then rm "$0.silent"; exit 0; fi
    if test -f "$0.short"; then rm "$0.short"; sh -c "$cmd" | head -c 512; exit 0; fi
    if test -f "$0.fail"; then rm "$0.fail"; exit 255; fi ;;
esac
exec sh -c "$cmd"
""")
        self.transport.chmod(0o700)
        self.cfg = SSHConfig(host="localhost", user="builder", ssh_binary=str(self.transport),
                             remote_workspace=str(root / "guest"), remote_arsenal=str(self.guest))

    def run_round(self, **programs):
        builders = [AgentSpec(name, "custom", str(self.root / name), binary=sys.executable,
                              custom_args=["-c", "from pathlib import Path\n" + code])
                    for name, code in programs.items()]
        return run_foundry_loop(
            workspace_dir=self.host, arsenal_dir=self.arsenal, runs_archive_dir=self.root / "runs",
            ops_room_dir=self.root / "ops", backend="ssh", ssh_config=self.cfg, builders=builders,
            advisor=AgentSpec("advisor", "codex", str(self.profile)), stagger_sec=0,
            verify_cmd=[sys.executable, "-c", "from pathlib import Path; assert Path('BOARD.md').is_file()"],
            probe_capabilities=False, max_rounds=1)

    def test_authored_inbox_beats_stdout_and_missing_report_falls_back(self):
        result = self.run_round(
            Alpha="Path('inbox/r001_alpha.md').write_text('authored report\\nSTATUS: MISSION_COMPLETE'); "
                  "Path('feature.txt').write_text('built'); print('ignored stdout')",
            Beta="print('X' * 3000 + 'fallback report')",
            Quiet="print('  ')",
            Failed="print('failed stdout'); raise SystemExit(1)")
        board = (self.host / "BOARD.md").read_text()
        self.assertEqual(board.count("authored report"), 1)
        self.assertEqual(board.count("fallback report"), 1)
        self.assertNotIn("ignored stdout", board)
        self.assertNotIn("failed stdout", board)
        self.assertEqual(result["rounds"][0]["complete_votes"], ["alpha"])
        self.assertEqual((self.host / "feature.txt").read_text(), "built")
        merged = self.host / "inbox/_merged"
        self.assertEqual(len((merged / "r001_beta.md").read_text()), 2401)
        self.assertFalse((merged / "r001_quiet.md").exists())
        self.assertNotIn("fallback report", str(result))

    def test_real_inbox_conflict_still_aborts_before_any_fallback(self):
        note = self.host / "inbox/r001_alpha.md"
        with self.assertRaisesRegex(ValueError, "concurrent"):
            self.run_round(Alpha=f"Path({str(note)!r}).write_text('host'); "
                                 "Path('inbox/r001_alpha.md').write_text('guest'); "
                                 "Path('aaa.txt').write_text('guest')",
                           Beta="print('unmerged fallback')")
        self.assertEqual(note.read_text(), "host")
        self.assertFalse((self.host / "aaa.txt").exists())
        self.assertFalse((self.host / "inbox/r001_beta.md").exists())

    def test_fallback_redacts_diagnostics_before_truncation(self):
        self.run_round(Worker="print('ghp_' + 'Q'*32 + ' ' + 'x'*2370 + ' user@example.org')")
        report = (self.host / "inbox/_merged/r001_worker.md").read_text()
        self.assertIn("[redacted]", report)
        self.assertNotIn("Q" * 8, report)
        self.assertNotIn("user@example.org", (self.host / "BOARD.md").read_text())

    def test_mixed_case_authored_reports_do_not_duplicate_votes_or_stdout(self):
        result = self.run_round(
            Alpha="Path('inbox/r001_Alpha.md').write_text('authored Alpha\\nSTATUS: MISSION_COMPLETE'); "
                  "print('duplicate stdout')",
            Beta="Path('inbox/r001_Beta.md').write_text('STATUS: MISSION_COMPLETE'); "
                 "Path('inbox/r001_beta.md').write_text('STATUS: MISSION_COMPLETE')")
        self.assertNotIn("duplicate stdout", (self.host / "BOARD.md").read_text())
        self.assertCountEqual([v.lower() for v in result["rounds"][0]["complete_votes"]], ["alpha", "beta"])

    def seed_stale_skill(self):
        skill = self.guest / "skills/stale"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: stale\ndescription: old\n---\nOld skill\n")
        (self.guest / "CATALOG.md").write_text("old catalog line\n")
        return skill

    def test_transient_baseline_failure_skips_skills_catalog_and_profile(self):
        self.seed_stale_skill()
        self.transport.with_suffix(".fail").touch()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.run_round(Worker="Path('work.txt').write_text('survived'); print('report survived')")
        self.assertEqual((self.host / "work.txt").read_text(), "survived")
        self.assertIn("report survived", (self.host / "BOARD.md").read_text())
        self.assertFalse((self.arsenal / "skills/stale").exists())
        self.assertFalse((self.profile / "skills/stale").exists())
        self.assertNotIn("old catalog line", (self.arsenal / "CATALOG.md").read_text()
                         if (self.arsenal / "CATALOG.md").exists() else "")
        self.assertEqual(self.transport.with_suffix(".reads").read_text().splitlines(), ["read"])
        self.assertIn("baseline", err.getvalue())

    def test_invalid_baseline_cannot_reintroduce_old_skill_after_cleanup(self):
        trap = self.seed_stale_skill() / "bad-link"
        trap.symlink_to("SKILL.md")
        self.run_round(Worker=f"Path({str(trap)!r}).unlink(); print('done')")
        self.assertFalse(trap.is_symlink())
        self.assertFalse((self.arsenal / "skills/stale").exists())
        self.assertFalse((self.profile / "skills/stale").exists())

    def test_silent_and_truncated_baseline_do_not_count_as_empty(self):
        from darkbox_foundry.remote_workspace import snapshot_arsenal_baseline

        self.assertTrue(snapshot_arsenal_baseline(self.cfg, self.arsenal)["remote_ok"])
        self.seed_stale_skill()
        for suffix in (".silent", ".short"):
            with self.subTest(suffix=suffix):
                self.transport.with_suffix(suffix).touch()
                self.assertFalse(snapshot_arsenal_baseline(self.cfg, self.arsenal)["remote_ok"])
                self.assertTrue(snapshot_arsenal_baseline(self.cfg, self.arsenal)["remote_ok"])

    def test_truncated_workspace_does_not_delete_host_files(self):
        import tarfile

        self.host.mkdir()
        (self.host / "app.py").write_text("keep")
        self.transport.with_suffix(".cut").touch()
        with self.assertRaisesRegex(tarfile.ReadError, "Incomplete"):
            self.run_round(Worker="print('should not merge')")
        self.assertEqual((self.host / "app.py").read_text(), "keep")
        self.assertFalse((self.host / "inbox/r001_worker.md").exists())

    def test_unreadable_workspace_cannot_produce_partial_verification_or_upload(self):
        from unittest.mock import patch
        from darkbox_foundry.judge import stage_docker_verify_tree
        from darkbox_foundry.remote_workspace import upload_round

        hidden = self.host / "required"
        hidden.mkdir(parents=True)
        (hidden / "test.py").write_text("required")
        original = os.scandir

        def fail_one_directory(path):
            if path == hidden or path == str(hidden):
                raise PermissionError("fixture")
            return original(path)

        with patch("os.scandir", fail_one_directory):
            for backend in ("ssh", "docker"):
                with self.subTest(backend=backend), self.assertRaises(OSError):
                    if backend == "ssh":
                        upload_round(self.cfg, self.host)
                    else:
                        import shutil
                        staged = stage_docker_verify_tree(self.host)
                        self.addCleanup(shutil.rmtree, staged.parent)
        self.assertFalse((self.root / "guest").exists())

    def test_report_symlinks_neither_import_nor_write_outside(self):
        from darkbox_foundry.workspace import init_workspace, merge_inbox_and_commit

        init_workspace(self.host, self.root / "runs", self.arsenal)
        outside = self.root / "outside"
        outside.write_text("external report")
        inbox = self.host / "inbox"
        (inbox / "r001_link.md").symlink_to(outside)
        (inbox / "r001_broken.md").symlink_to(self.root / "missing")
        result = merge_inbox_and_commit(self.host, 1, fallback_reports={"Link": "ignored", "Broken": "ignored"})
        self.assertEqual(result["merged_count"], 0)
        self.assertFalse((self.root / "missing").exists())
        self.assertNotIn("external report", (self.host / "BOARD.md").read_text())
        (inbox / "_merged").rmdir()
        (inbox / "_merged").symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink"):
            merge_inbox_and_commit(self.host, 2, fallback_reports={"Link": "ignored"})
        self.assertFalse((inbox / "r002_link.md").exists())

    def test_ssh_host_verification_writes_only_the_guest_copy(self):
        from darkbox_foundry.judge import run_layer1_checks

        self.host.mkdir()
        (self.host / "probe").write_text("host")
        check = run_layer1_checks(self.host, backend="ssh", judge_backend="host", ssh_config=self.cfg,
                                  verify_cmd=[sys.executable, "-c", "from pathlib import Path; "
                                              "p=Path('probe'); assert p.read_text()=='host'; "
                                              "p.write_text('guest'); print(p.read_text())"])
        evidence = check["verification"]
        self.assertEqual((evidence["backend"], evidence["status"], evidence["stdout"].strip()),
                         ("ssh", "passed", "guest"))
        self.assertEqual((self.host / "probe").read_text(), "host")
        self.assertFalse(list((self.root / "guest").glob("round-*")))


class VerificationDocs(unittest.TestCase):
    def test_ssh_host_is_explicit_about_guest_access(self):
        from darkbox_foundry.spec import render_spec

        docs = Path(__file__).resolve().parents[1] / "docs" / "SECURITY_MODEL.md"
        for text in (docs.read_text(encoding="utf-8"), render_spec("judge"), render_spec("ssh")):
            self.assertIn("writable", text)
            self.assertIn("SSH guest", text)
            self.assertNotIn("All other configurations run the command in a disposable container", text)
            self.assertNotIn('backend != "local"', text)

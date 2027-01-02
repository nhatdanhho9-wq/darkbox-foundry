"""Exercise the pre-push gate against a disposable real Git object database."""
from pathlib import Path
import subprocess
import tempfile
import unittest

from darkbox_foundry.workspace import git_push_workspace


def git(root, *args):
    return subprocess.run(
        ["git", "-c", "user.name=Trial", "-c", "user.email=trial@example.org", *args],
        cwd=root, check=True, text=True, capture_output=True,
    ).stdout.strip()


class GitObjectGateTests(unittest.TestCase):
    sample = "ghp_" + "Q" * 32

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.ws = root / "work"
        self.remote = root / "origin.git"
        git(root, "init", "-q", "-b", "main", str(self.ws))
        git(root, "init", "--bare", "-q", str(self.remote))
        git(self.ws, "remote", "add", "origin", str(self.remote))
        (self.ws / "safe.txt").write_bytes(b"safe")
        git(self.ws, "add", "safe.txt")
        git(self.ws, "commit", "-qm", "initial")

    def push(self):
        return git_push_workspace(self.ws, target_branch="review", allow_local_remote=True)

    def assert_blocked(self):
        with self.assertRaisesRegex(ValueError, "Secret hygiene") as err:
            self.push()
        self.assertNotIn(self.sample, str(err.exception))
        self.assertEqual("", git(self.remote, "branch", "--list"))
        self.assertFalse((self.ws / "BOARD.md").exists())

    def test_large_and_binary_inputs_rejected_before_commit_then_clean_retry(self):
        head = git(self.ws, "rev-parse", "HEAD")
        for name, size in (("logo.png", 10), ("manual.txt", 262142), ("large.pdf", 1048575)):
            path = self.ws / name
            path.write_bytes(b"\0" * size + self.sample.encode() + b"\xff")
            self.assert_blocked()
            self.assertEqual(head, git(self.ws, "rev-parse", "HEAD"))
            path.write_bytes(b"\0" * size + b"safe")
        self.assertTrue(self.push()["committed"])
        self.assertEqual(git(self.ws, "rev-parse", "HEAD"), git(self.remote, "rev-parse", "review"))

    def test_github_marker_adjacent_to_binary_payload_without_separator(self):
        path = self.ws / "logo.png"
        path.write_bytes(b"x" * 260000 + self.sample.encode() + b"_")
        self.assert_blocked()

    def test_deleted_file_in_packed_history_even_with_stale_tracking_ref(self):
        path = self.ws / "old.png"
        path.write_bytes(b"\xff" * 262142 + self.sample.encode())
        git(self.ws, "add", "old.png")
        git(self.ws, "commit", "-qm", "first snapshot")
        git(self.ws, "update-ref", "refs/remotes/origin/old", "HEAD")
        git(self.ws, "rm", "old.png")
        git(self.ws, "commit", "-qm", "removed")
        git(self.ws, "gc", "--quiet")
        self.assert_blocked()

    def test_snapshot_content_checked_even_under_skipped_build_directory(self):
        before = git(self.ws, "rev-parse", "HEAD")
        (self.ws / "dist").mkdir()
        (self.ws / "dist" / "index.html").write_text(self.sample)
        self.assert_blocked()
        self.assertEqual(before, git(self.ws, "rev-parse", "HEAD"))
        (self.ws / "dist" / "index.html").write_bytes(b"safe")
        self.assertTrue(self.push()["committed"])

    def test_token_shaped_filename_is_never_in_error(self):
        (self.ws / self.sample).write_text(self.sample)
        self.assert_blocked()

    def test_incomplete_history_stops_publication(self):
        old = git(self.ws, "rev-parse", "HEAD:safe.txt")
        (self.ws / "safe.txt").write_text("new")
        git(self.ws, "commit", "-qam", "new version")
        obj = self.ws / ".git" / "objects" / old[:2] / old[2:]
        obj.chmod(0o600)
        obj.unlink()
        self.assert_blocked()

    def test_auto_follow_annotated_tags_does_not_publish_extra_objects(self):
        git(self.ws, "config", "push.followTags", "true")
        git(self.ws, "tag", "-a", "local-notes", "-m", self.sample)
        self.assertTrue(self.push()["ok"])
        self.assertEqual("", git(self.remote, "tag", "--list"))

    def test_secret_in_new_commit_message_or_branch_is_rejected_before_commit(self):
        before = git(self.ws, "rev-parse", "HEAD")
        (self.ws / "new.txt").write_bytes(b"safe")
        for field in ("commit_message", "target_branch"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Secret hygiene") as err:
                git_push_workspace(self.ws, allow_local_remote=True, **{field: self.sample})
            self.assertNotIn(self.sample, str(err.exception))
            self.assertEqual(before, git(self.ws, "rev-parse", "HEAD"))
            self.assertEqual("", git(self.remote, "branch", "--list"))

    def test_commit_message_in_history_is_scanned(self):
        git(self.ws, "commit", "--allow-empty", "-qm", self.sample)
        self.assert_blocked()

    def test_unrelated_private_branch_is_not_sent_or_scanned(self):
        git(self.ws, "checkout", "-qb", "local-only")
        git(self.ws, "commit", "--allow-empty", "-qm", self.sample)
        git(self.ws, "checkout", "-q", "main")
        self.assertTrue(self.push()["ok"])
        self.assertEqual("review", git(self.remote, "branch", "--format=%(refname:short)"))

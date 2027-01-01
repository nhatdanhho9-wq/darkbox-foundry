"""Real local Git and disposable profile regression tests for Council B8–B10."""
from __future__ import annotations

import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from darkbox_foundry import accounts, workspace


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Tester", "-c", "user.email=test@example.org", *args],
        cwd=root, check=True, text=True, capture_output=True,
    ).stdout.strip()


class WorkspaceSafetyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ws = self.root / "ws"
        self.ws.mkdir()
        self.remote = self.root / "remote.git"
        git(self.root, "init", "--bare", "-q", str(self.remote))
        self.args = (self.ws, self.root / "runs", self.root / "arsenal")

    def push(self, **kwargs):
        return workspace.git_push_workspace(
            self.ws, target_branch="review", remote_url=str(self.remote),
            allow_local_remote=True, **kwargs,
        )

    def write(self, *names):
        for name in names:
            p = self.ws / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("fixture\n", encoding="utf-8")

    def test_no_stale_push_on_commit_or_staging_error(self):
        workspace.init_workspace(*self.args)
        original = git(self.ws, "rev-parse", "HEAD")
        self.write("feature.py")
        lock = self.ws / ".git/index.lock"
        lock.touch()
        with self.assertRaisesRegex(ValueError, "Git .*failed"):
            self.push()
        lock.unlink()
        hook = self.ws / ".git/hooks/pre-commit"
        hook.write_bytes(b"#!/bin/sh\necho private-diagnostic >&2\nexit 1\n")
        hook.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "Git commit failed") as err:
            self.push()
        self.assertNotIn("private-diagnostic", str(err.exception))
        self.assertEqual(original, git(self.ws, "rev-parse", "HEAD"))
        self.assertEqual("", git(self.remote, "branch", "--list"))
        self.assertNotIn("[GIT PUSH", (self.ws / "BOARD.md").read_text(encoding="utf-8"))
        hook.unlink()
        self.assertTrue(self.push()["committed"])
        self.assertFalse(self.push()["committed"])
        self.assertEqual("fixture", git(self.remote, "show", "review:feature.py"))

    def test_failed_commit_with_existing_head_never_creates_remote_branch(self):
        workspace.init_workspace(*self.args)
        self.write("edited.py")
        hook = self.ws / ".git/hooks/pre-commit"
        hook.write_bytes(b"#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        try:
            self.push()
        except ValueError as exc:
            self.assertIn("Git commit failed", str(exc))
        self.assertEqual("", git(self.remote, "branch", "--list"))

    def test_initial_snapshot_round_push_and_zip_share_exclusions(self):
        self.write("app.py", ".env.staging", "nested/.env.dev", "private.key", "outbox/draft")
        workspace.init_workspace(*self.args)
        self.write("src/new.py", "nested/more/.ENV.local", "inbox/note.md", "CAPABILITY_MAP.md",
                   "outbox/report.md", "ssl/server.pem", ".envrc", "nested/.env.test.local")
        git(self.ws, "add", "CAPABILITY_MAP.md", "nested/.env.test.local", "outbox/report.md")
        result = workspace.merge_inbox_and_commit(self.ws, 1)
        self.assertEqual(1, result["merged_count"])
        self.assertEqual(1, result["code_changes"])
        self.write("nested/.env.sandbox", "inbox/late.md", "outbox/new", "last.py")
        git(self.ws, "add", "inbox/late.md", "nested/.env.sandbox")
        self.assertTrue(self.push()["committed"])
        expected = {"PROJECT_BRAIN.md", "app.py", "src/new.py", "last.py"}
        history = git(self.remote, "log", "--format=", "--name-only", "review")
        self.assertEqual(expected, set(history.split()))
        with zipfile.ZipFile(io.BytesIO(workspace.export_workspace_zip(self.ws))) as zf:
            self.assertEqual(expected, set(zf.namelist()))
        self.assertTrue((self.ws / "nested/.env.test.local").exists())
        self.assertTrue((self.ws / "inbox/_merged/note.md").exists())

    def test_older_local_commit_is_checked_even_if_private_file_was_removed(self):
        workspace.init_workspace(*self.args)
        self.write("nested/.env.staging")
        git(self.ws, "add", "nested/.env.staging")
        git(self.ws, "commit", "-m", "old round")
        git(self.ws, "rm", "nested/.env.staging")
        git(self.ws, "commit", "-m", "remove from working tree")
        with self.assertRaisesRegex(ValueError, "history"):
            self.push()
        self.assertEqual("", git(self.remote, "branch", "--list"))

    def test_explicit_runtime_opt_in_still_excludes_private_files(self):
        self.write("inbox/draft", "outbox/.env.staging", "BOARD.md", "app.py")
        self.assertTrue(self.push(include_runtime_files=True)["committed"])
        self.assertEqual(["BOARD.md", "app.py", "inbox/draft"],
                         git(self.remote, "ls-tree", "-r", "--name-only", "review").splitlines())

    def test_zip_omits_nested_variants_and_runtime_without_git(self):
        self.write("ok.py", ".env.staging", "data/.env.preview", "data/.ENV.PROD",
                   "BOARD.md", "CAPABILITY_MAP.md", "inbox/1.md", "outbox/2.md")
        with zipfile.ZipFile(io.BytesIO(workspace.export_workspace_zip(self.ws))) as zf:
            self.assertEqual(["ok.py"], zf.namelist())

    def test_unborn_branch_also_filters_prestaged_files(self):
        git(self.ws, "init", "-q")
        self.write("app.py", ".env.staging", "config/.env.local", "BOARD.md")
        git(self.ws, "add", ".")
        self.assertTrue(self.push()["committed"])
        self.assertEqual("app.py", git(self.remote, "ls-tree", "-r", "--name-only", "review"))

    def test_import_local_and_uploaded_folder_keep_blank_example(self):
        src = self.root / "project"
        src.mkdir()
        files = [("app.py", b"pass"), (".env.example", b"KEY="), (".env.preview", b"KEY=demo")]
        for name, data in files:
            (src / name).write_bytes(data)
        for method in ("local", "upload"):
            with self.subTest(method=method):
                if method == "local":
                    workspace.import_project(*self.args, str(src))
                else:
                    workspace.import_uploaded_project(*self.args, files=files)
                self.assertTrue((self.ws / ".env.example").is_file())
                self.assertFalse((self.ws / ".env.preview").exists())
                tracked = git(self.ws, "ls-files").splitlines()
                self.assertIn("app.py", tracked)
                self.assertNotIn("BOARD.md", tracked)


class CloneSafetyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / "profiles"
        self.src = self.root / "codex-main"
        self.src.mkdir(parents=True)
        (self.src / "auth.json").write_bytes(b"{}")
        self.dst = self.root / "codex-slot-2"

    def clone(self, target=None):
        return accounts.clone_isolated_profile(
            "codex", str(self.src), target_slot=str(target) if target else None,
            profiles_root=self.root, home_dir=self.home,
        )

    def test_existing_unauthenticated_slot_is_never_reused_or_deleted(self):
        self.dst.mkdir()
        old = self.dst / "config.toml"
        old.write_bytes(b"keep")
        before = self.dst.stat().st_mode
        with self.assertRaises(ValueError):
            self.clone(self.dst)
        self.assertEqual(b"keep", old.read_bytes())
        self.assertEqual(before, self.dst.stat().st_mode)
        self.assertFalse((self.dst / "auth.json").exists())
        self.assertEqual("codex-slot-3", self.clone()["target_path"].name)

    @unittest.skipIf(os.name == "nt", "symlink permissions vary on Windows")
    def test_failed_auth_copy_cannot_remove_existing_data(self):
        self.dst.mkdir()
        old = self.dst / "existing"
        old.write_bytes(b"keep")
        (self.src / "auth.json").rename(self.src / "other")
        (self.src / "auth.json").symlink_to("other")
        with self.assertRaises(ValueError):
            self.clone(self.dst)
        self.assertTrue(old.is_file())
        self.assertEqual(b"keep", old.read_bytes())

    def test_copy_error_removes_only_new_slot(self):
        (self.src / "config.toml").touch()
        copy_file = accounts.shutil.copy2

        def fail_second(src, dst):
            if src.name == "config.toml":
                raise OSError("disk full")
            return copy_file(src, dst)

        with patch.object(accounts.shutil, "copy2", side_effect=fail_second):
            with self.assertRaisesRegex(OSError, "disk full"):
                self.clone()
        self.assertFalse(self.dst.exists())
        self.assertEqual(b"{}", (self.src / "auth.json").read_bytes())

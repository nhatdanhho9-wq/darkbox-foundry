"""First Git pull after import must ignore the generated PROJECT_BRAIN.md only.

A repository that never contained PROJECT_BRAIN.md gets a Foundry scaffold on
import. That untracked scaffold must not block ``git merge --ff-only``. A real
edit, a staged copy, or any other dirty path still blocks the pull.
"""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from darkbox_foundry.workspace import (
    git_pull_workspace,
    import_project,
    init_workspace,
    workspace_git_status,
)


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )


class FirstPullTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="foundry-first-pull-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bare = self.root / "origin.git"
        self.seed = self.root / "seed"
        self.src = self.root / "src"
        self.ws = self.root / "workspace"
        self.runs = self.root / "runs"
        self.ars = self.root / "arsenal"
        _git(self.root, "init", "--bare", "-q", "-b", "main", str(self.bare))
        self.seed.mkdir()
        _git(self.seed, "init", "-q", "-b", "main")
        (self.seed / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
        _git(self.seed, "add", "app.py")
        _git(self.seed, "commit", "-q", "-m", "initial")
        _git(self.seed, "remote", "add", "origin", str(self.bare))
        _git(self.seed, "push", "-q", "-u", "origin", "main")
        _git(self.root, "clone", "-q", str(self.bare), str(self.src))

    def _upstream(self, name: str, text: str, message: str) -> None:
        (self.seed / name).write_text(text, encoding="utf-8")
        _git(self.seed, "add", name)
        _git(self.seed, "commit", "-q", "-m", message)
        _git(self.seed, "push", "-q", "origin", "main")

    def _import_git_repo(self) -> str:
        before = _git(self.src, "rev-parse", "HEAD").stdout.strip()
        res = import_project(
            self.ws, self.runs, self.ars, str(self.src),
            archive_label="prev", run_title="Pulse",
        )
        self.assertTrue(res["ok"])
        self.assertEqual(_git(self.ws, "rev-parse", "HEAD").stdout.strip(), before)
        porcelain = _git(self.ws, "status", "--porcelain").stdout
        self.assertIn("?? PROJECT_BRAIN.md", porcelain)
        self.assertNotIn("PROJECT_BRAIN.md", workspace_git_status(self.ws)["dirty_code_files"])
        return porcelain

    def test_imported_repo_without_brain_fast_forwards_and_keeps_scaffold(self) -> None:
        self._import_git_repo()
        scaffold = (self.ws / "PROJECT_BRAIN.md").read_text(encoding="utf-8")
        self.assertIn("Pulse", scaffold)
        self.assertIn("*(Audit existing repository modules and record verified behavior here)*", scaffold)
        self._upstream("app.py", "VALUE = 2\n", "upstream v2")

        pulled = git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertTrue(pulled["updated"])
        self.assertEqual((self.ws / "app.py").read_text(encoding="utf-8"), "VALUE = 2\n")
        self.assertEqual((self.ws / "PROJECT_BRAIN.md").read_text(encoding="utf-8"), scaffold)
        self.assertIn("GIT SYNC", (self.ws / "BOARD.md").read_text(encoding="utf-8"))
        self.assertIn("?? PROJECT_BRAIN.md", _git(self.ws, "status", "--porcelain").stdout)

        again = git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertFalse(again["updated"])
        self.assertEqual((self.ws / "PROJECT_BRAIN.md").read_text(encoding="utf-8"), scaffold)

    def test_first_pull_adopts_upstream_project_brain(self) -> None:
        self._import_git_repo()
        self._upstream("PROJECT_BRAIN.md", "# Real Brain\nVerified upstream.\n", "add real brain")
        self._upstream("app.py", "VALUE = 2\n", "upstream v2")

        pulled = git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertTrue(pulled["updated"])
        self.assertEqual((self.ws / "app.py").read_text(encoding="utf-8"), "VALUE = 2\n")
        self.assertEqual(
            (self.ws / "PROJECT_BRAIN.md").read_text(encoding="utf-8"),
            "# Real Brain\nVerified upstream.\n",
        )
        self.assertNotIn("PROJECT_BRAIN.md", _git(self.ws, "status", "--porcelain").stdout)

    def test_edited_brain_and_real_code_still_block_the_pull(self) -> None:
        self._import_git_repo()
        self._upstream("app.py", "VALUE = 2\n", "upstream v2")
        head = _git(self.ws, "rev-parse", "HEAD").stdout.strip()
        scaffold = (self.ws / "PROJECT_BRAIN.md").read_text(encoding="utf-8")

        (self.ws / "PROJECT_BRAIN.md").write_text(scaffold.replace("Pulse", "Pulse!", 1), encoding="utf-8")
        with self.assertRaises(ValueError) as titled:
            git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertIn("PROJECT_BRAIN.md", str(titled.exception))
        self.assertEqual((self.ws / "app.py").read_text(encoding="utf-8"), "VALUE = 1\n")

        (self.ws / "PROJECT_BRAIN.md").write_text("# Custom Brain\nOperator notes.\n", encoding="utf-8")
        with self.assertRaises(ValueError) as edited:
            git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertIn("PROJECT_BRAIN.md", str(edited.exception))
        self.assertIn("uncommitted code", str(edited.exception))
        self.assertEqual((self.ws / "app.py").read_text(encoding="utf-8"), "VALUE = 1\n")
        self.assertEqual(_git(self.ws, "rev-parse", "HEAD").stdout.strip(), head)
        self.assertEqual(
            (self.ws / "PROJECT_BRAIN.md").read_text(encoding="utf-8"),
            "# Custom Brain\nOperator notes.\n",
        )

        import_project(
            self.ws, self.runs, self.ars, str(self.src),
            archive_label="retry", run_title="Pulse",
        )
        (self.ws / "app.py").write_text("VALUE = 99\n", encoding="utf-8")
        with self.assertRaises(ValueError) as dirty:
            git_pull_workspace(self.ws, allow_local_remote=True)
        message = str(dirty.exception)
        self.assertIn("app.py", message)
        self.assertNotIn("PROJECT_BRAIN.md", message)
        self.assertIn("1 uncommitted", message)
        self.assertEqual((self.ws / "app.py").read_text(encoding="utf-8"), "VALUE = 99\n")

    def test_staged_scaffold_and_local_brain_commit_are_preserved(self) -> None:
        self._import_git_repo()
        self._upstream("app.py", "VALUE = 2\n", "upstream v2")
        _git(self.ws, "add", "PROJECT_BRAIN.md")
        with self.assertRaises(ValueError) as staged:
            git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertIn("PROJECT_BRAIN.md", str(staged.exception))
        self.assertEqual((self.ws / "app.py").read_text(encoding="utf-8"), "VALUE = 1\n")

        _git(self.ws, "commit", "-q", "-m", "keep local notes")
        local_head = _git(self.ws, "rev-parse", "HEAD").stdout.strip()
        with self.assertRaises(ValueError) as diverged:
            git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertIn("fast-forward", str(diverged.exception))
        self.assertEqual(_git(self.ws, "rev-parse", "HEAD").stdout.strip(), local_head)
        self.assertEqual((self.ws / "app.py").read_text(encoding="utf-8"), "VALUE = 1\n")
        self.assertTrue((self.ws / "PROJECT_BRAIN.md").is_file())

    def test_init_on_existing_clone_pulls_without_precommitting_brain(self) -> None:
        init_workspace(self.src, self.runs, self.ars)
        porcelain = _git(self.src, "status", "--porcelain").stdout
        self.assertIn("?? PROJECT_BRAIN.md", porcelain)
        self.assertNotIn("PROJECT_BRAIN.md", workspace_git_status(self.src)["dirty_code_files"])
        scaffold = (self.src / "PROJECT_BRAIN.md").read_text(encoding="utf-8")
        self.assertIn("*(Pending initial build and verification)*", scaffold)
        self._upstream("app.py", "VALUE = 2\n", "upstream v2")

        pulled = git_pull_workspace(self.src, allow_local_remote=True)
        self.assertTrue(pulled["updated"])
        self.assertEqual((self.src / "app.py").read_text(encoding="utf-8"), "VALUE = 2\n")
        self.assertEqual((self.src / "PROJECT_BRAIN.md").read_text(encoding="utf-8"), scaffold)

    def test_failed_fast_forward_restores_generated_brain(self) -> None:
        self._import_git_repo()
        scaffold = (self.ws / "PROJECT_BRAIN.md").read_text(encoding="utf-8")
        (self.ws / "app.py").write_text("VALUE = local\n", encoding="utf-8")
        _git(self.ws, "add", "app.py")
        _git(self.ws, "commit", "-q", "-m", "local edit")
        self._upstream("app.py", "VALUE = 2\n", "upstream v2")
        with self.assertRaises(ValueError) as ctx:
            git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertIn("fast-forward", str(ctx.exception))
        self.assertEqual((self.ws / "PROJECT_BRAIN.md").read_text(encoding="utf-8"), scaffold)
        self.assertIn("?? PROJECT_BRAIN.md", _git(self.ws, "status", "--porcelain").stdout)
        self.assertEqual((self.ws / "app.py").read_text(encoding="utf-8"), "VALUE = local\n")

    def test_symlinked_brain_still_blocks(self) -> None:
        self._import_git_repo()
        self._upstream("app.py", "VALUE = 2\n", "upstream v2")
        brain = self.ws / "PROJECT_BRAIN.md"
        target = self.root / "brain-target.md"
        target.write_text(brain.read_text(encoding="utf-8"), encoding="utf-8")
        brain.unlink()
        brain.symlink_to(target)
        with self.assertRaises(ValueError) as ctx:
            git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertIn("PROJECT_BRAIN.md", str(ctx.exception))
        self.assertTrue(brain.is_symlink())
        self.assertEqual((self.ws / "app.py").read_text(encoding="utf-8"), "VALUE = 1\n")

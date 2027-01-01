"""Tests for Workspace Git Sync (status, safe ff-only pull, secret-gated non-force push, and .zip export)."""
from __future__ import annotations

import io
import json
import subprocess
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import (
    GitHubDeviceLoginManager,
    _gh_credential_git_args,
    _github_compare_url,
    _validate_git_branch,
    export_workspace_zip,
    git_pull_workspace,
    git_push_workspace,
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


class GitSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="foundry-git-sync-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bare = self.root / "origin.git"
        self.seed = self.root / "seed"
        self.ws = self.root / "workspace"
        self.bare.mkdir()
        _git(self.bare, "init", "--bare", "-q", "-b", "main")
        self.seed.mkdir()
        _git(self.seed, "init", "-q", "-b", "main")
        (self.seed / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
        _git(self.seed, "add", "app.py")
        _git(self.seed, "commit", "-q", "-m", "initial commit")
        _git(self.seed, "remote", "add", "origin", str(self.bare))
        _git(self.seed, "push", "-q", "-u", "origin", "main")
        subprocess.run(
            ["git", "clone", "--depth", "1", "--single-branch", str(self.bare), str(self.ws)],
            capture_output=True,
            text=True,
            check=True,
        )
        (self.ws / "BOARD.md").write_text("# Shared Message Board — Demo\n", encoding="utf-8")
        (self.ws / "inbox" / "_merged").mkdir(parents=True, exist_ok=True)
        (self.ws / "inbox" / "_merged" / "r001.md").write_text("internal note\n", encoding="utf-8")

    def test_pull_fast_forwards_shallow_clone_and_logs_git_sync_to_board(self) -> None:
        # Upstream receives a new commit from the developer outside DarkBox.
        (self.seed / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
        _git(self.seed, "add", "app.py")
        _git(self.seed, "commit", "-q", "-m", "upstream feature v2")
        _git(self.seed, "push", "-q", "origin", "main")

        st_before = workspace_git_status(self.ws)
        self.assertTrue(st_before["is_repo"])
        self.assertEqual(st_before["branch"], "main")
        self.assertEqual(st_before["dirty_code_files"], [])
        self.assertIn("BOARD.md", st_before["dirty_runtime_files"])

        pulled = git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertTrue(pulled["ok"])
        self.assertTrue(pulled["updated"])
        self.assertNotEqual(pulled["old_head"], pulled["new_head"])
        self.assertEqual((self.ws / "app.py").read_text(encoding="utf-8"), "VALUE = 2\n")
        board_txt = (self.ws / "BOARD.md").read_text(encoding="utf-8")
        self.assertIn("GIT SYNC", board_txt)
        self.assertIn("upstream feature v2", board_txt)

        # Second pull is a clean no-op.
        again = git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertTrue(again["ok"])
        self.assertFalse(again["updated"])

    def test_pull_refuses_when_workspace_has_uncommitted_code_changes(self) -> None:
        (self.ws / "app.py").write_text("VALUE = 99\n", encoding="utf-8")
        with self.assertRaises(ValueError) as ctx:
            git_pull_workspace(self.ws, allow_local_remote=True)
        self.assertIn("uncommitted code", str(ctx.exception))

    def test_push_excludes_untracked_runtime_files_and_blocks_secrets(self) -> None:
        # 1. Secret hygiene blocks push if a leaked token is present (built dynamically so repo hygiene stays clean).
        fake_tok = "ghp_" + ("A" * 24)
        (self.ws / "leak.txt").write_text(f"token = {fake_tok}\n", encoding="utf-8")
        with self.assertRaises(ValueError) as ctx:
            git_push_workspace(self.ws, target_branch="darkbox/ai-pass", allow_local_remote=True)
        self.assertIn("Secret hygiene", str(ctx.exception))
        (self.ws / "leak.txt").unlink()

        # 2. Clean code edit pushes cleanly to a new PR branch without committing untracked BOARD.md/inbox/.
        (self.ws / "feature.py").write_text("def greet():\n    return 'hi'\n", encoding="utf-8")
        pushed = git_push_workspace(
            self.ws,
            target_branch="darkbox/ai-pass",
            commit_message="feat: add greet helper",
            allow_local_remote=True,
        )
        self.assertTrue(pushed["ok"])
        self.assertTrue(pushed["committed"])
        self.assertEqual(pushed["branch"], "darkbox/ai-pass")
        self.assertIn("GIT PUSH", (self.ws / "BOARD.md").read_text(encoding="utf-8"))

        # Verify remote bare repo received feature.py on darkbox/ai-pass and did NOT receive BOARD.md or inbox/.
        files_in_branch = _git(self.bare, "ls-tree", "-r", "--name-only", "darkbox/ai-pass").stdout.splitlines()
        self.assertIn("feature.py", files_in_branch)
        self.assertIn("app.py", files_in_branch)
        self.assertNotIn("BOARD.md", files_in_branch)
        self.assertFalse(any(f.startswith("inbox/") for f in files_in_branch), files_in_branch)

    def test_branch_validation_and_github_compare_url(self) -> None:
        self.assertEqual(_validate_git_branch("darkbox/sync-20261231"), "darkbox/sync-20261231")
        for bad in ("", "-bad", "a..b", "foo.lock", "bad branch", "refs@{0}"):
            with self.assertRaises(ValueError):
                _validate_git_branch(bad)
        self.assertEqual(
            _github_compare_url("https://github.com/org/demo.git", "darkbox/round-1", "main"),
            "https://github.com/org/demo/compare/darkbox/round-1?expand=1",
        )
        ssh_remote = "git" + "@" + "github.com:org/demo.git"
        self.assertEqual(_github_compare_url(ssh_remote, "darkbox/r2", "main"),
                         "https://github.com/org/demo/compare/darkbox/r2?expand=1")
        self.assertEqual(_github_compare_url("https://github.com/org/demo.git", "main", "main"), "")

    def test_export_zip_skips_git_secrets_and_merged_inbox(self) -> None:
        (self.ws / ".env").write_text("SECRET=123\n", encoding="utf-8")
        (self.ws / "feature.py").write_text("print('ok')\n", encoding="utf-8")
        raw = export_workspace_zip(self.ws)
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = set(zf.namelist())
        self.assertIn("app.py", names)
        self.assertIn("feature.py", names)
        self.assertNotIn(".env", names)
        self.assertFalse(any(n.startswith(".git/") for n in names))
        self.assertFalse(any(n.startswith("inbox/_merged/") for n in names))

    def test_http_endpoints_demo_guard_zip_download_and_hud_markup(self) -> None:
        opts = prepare_demo(self.root / "demo")
        server = create_hud_server(port=0, **opts)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        base = f"http://127.0.0.1:{server.server_port}"

        html = urlopen(base + "/", timeout=10).read().decode("utf-8")
        for marker in ('id="gitBtn"', 'id="gitModal"', 'id="gitPullBtn"', 'id="gitPushBtn"', '/api/workspace/download.zip', 'Đồng bộ &amp; Đẩy Git'.replace('&amp;', '&')):
            self.assertIn(marker, html)

        with urlopen(base + "/api/git/status", timeout=10) as resp:
            st = json.load(resp)
        self.assertTrue(st["ok"])
        self.assertTrue(st["demo"])

        with urlopen(base + "/api/workspace/download.zip", timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.headers.get_content_type(), "application/zip")
            raw_zip = resp.read()
        with zipfile.ZipFile(io.BytesIO(raw_zip)) as zf:
            self.assertIn("pulse.py", zf.namelist())

        for endpoint in ("/api/git/pull", "/api/git/push", "/api/git/login"):
            payload = json.dumps({"project_epoch": st["project_epoch"]}).encode()
            req = Request(base + endpoint, data=payload, headers={"Content-Type": "application/json"})
            with self.assertRaises(HTTPError) as exc:
                urlopen(req, timeout=10)
            self.assertEqual(exc.exception.code, 400)

    def test_gh_auto_bridge_and_github_device_login_manager(self) -> None:
        import sys
        import time
        from unittest.mock import patch

        with patch("darkbox_foundry.workspace.host_git_auth_status", return_value={"connected": True, "method": "gh", "user": "octocat", "gh_installed": True}):
            args = _gh_credential_git_args("https://github.com/org/repo.git", "", which_fn=lambda n: "/usr/bin/gh")
            self.assertTrue(any("auth git-credential" in a for a in args), args)
            # Manual PAT overrides gh auto-bridge
            self.assertEqual(_gh_credential_git_args("https://github.com/org/repo.git", "manual-pat", which_fn=lambda n: "/usr/bin/gh"), [])

        fake_gh = self.root / "fake_gh.py"
        fake_gh.write_text(
            "import sys, time\n"
            "print('! First copy your one-time code: 4A38-3338', flush=True)\n"
            "print('Open this URL to continue in your web browser: https://github.com/login/device', flush=True)\n"
            "time.sleep(0.15)\n"
            "print('Authentication complete.', flush=True)\n",
            encoding="utf-8",
        )
        orig_popen = subprocess.Popen

        def fake_popen(argv, **kwargs):
            return orig_popen([sys.executable, str(fake_gh), *argv[1:]], **kwargs)

        mgr = GitHubDeviceLoginManager(which_fn=lambda n: "/usr/bin/gh" if n == "gh" else None, popen_fn=fake_popen)
        with patch("darkbox_foundry.workspace.host_git_auth_status", return_value={"connected": True, "method": "gh", "user": "octocat", "gh_installed": True}):
            sess = mgr.start(initial_wait_sec=2.0)
            self.assertEqual(sess["verification_url"], "https://github.com/login/device")
            self.assertEqual(sess["user_code"], "4A38-3338")
            for _ in range(30):
                cur = mgr.get_session(sess["session_id"])
                if cur and cur["logged_in"]:
                    sess = cur
                    break
                time.sleep(0.05)
            self.assertTrue(sess["logged_in"], sess)
            self.assertEqual(sess["user"], "octocat")

    def test_host_git_env_restores_missing_home_for_systemd(self):
        import os
        from unittest.mock import patch
        from darkbox_foundry.workspace import _host_git_env

        with patch.dict(os.environ, {"PATH": "/usr/bin"}, clear=True), patch(
            "darkbox_foundry.workspace.pathlib.Path.home", return_value=Path("/fake-home")
        ):
            env = _host_git_env({"NO_COLOR": "1"})
        self.assertEqual(env.get("HOME"), str(Path("/fake-home")))
        self.assertEqual(env.get("NO_COLOR"), "1")


if __name__ == "__main__":
    unittest.main()

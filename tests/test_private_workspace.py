"""Regression coverage for nested private paths and the exact bytes sent in ZIPs."""
import io
import json
import os
import subprocess
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from darkbox_foundry import workspace
from darkbox_foundry.hud import HUD_HTML
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.web import create_hud_server


def git(root, *args):
    return subprocess.run(
        ["git", "-c", "user.name=Trial", "-c", "user.email=trial@example.org", *args],
        cwd=root, check=True, text=True, capture_output=True,
    ).stdout.strip()


class PrivateWorkspaceTests(unittest.TestCase):
    private = (".aws/credentials", "app/.ssh/config", "data/.darkbox-profiles/user/auth.json",
               "a/b/.GNUPG/config", "a/.Kube/config", "nested/.docker/config.json")
    public = ("app.py", "app/.ssh-guide/guide.md")
    sample = b"ghp_" + b"Z" * 30

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ws = self.root / "workspace"
        self.args = self.ws, self.root / "runs", self.root / "arsenal"
        self.remote = self.root / "remote.git"
        git(self.root, "init", "--bare", "-q", str(self.remote))

    def populate(self, root):
        for name in self.public + self.private:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")

    def push(self):
        return workspace.git_push_workspace(
            self.ws, target_branch="trial", remote_url=str(self.remote),
            include_runtime_files=True, allow_local_remote=True,
        )

    def test_browser_filter_matches_profile_rules_before_reading_files(self):
        start = HUD_HTML.index("const SKIP_UPLOAD_DIRS=")
        code = HUD_HTML[start:HUD_HTML.index("function showPickedUpload", start)]
        names = [f"Project/data/{part.upper()}/item" for part in
                 sorted(workspace._FORBIDDEN_IMPORT_NAMES | workspace.IMPORT_SKIP_DIRS)]
        names.extend([r"Project\.SSH\config", ".AWS/credentials", ".git/config", ".ENV.dev", "src/id_rsa",
                      ".env.example/subfile", "client.KEY", "C.PEM"])
        allowed = [".env.example", "app/.ssh-guide/hello.md", "Project/src/app.py"]
        code += "const paths=" + json.dumps(names + allowed) + ";"
        code += "console.log(JSON.stringify(paths.filter(webkitRelativePath=>canUploadFile({webkitRelativePath}))));"
        check = subprocess.run(["node", "-e", code], check=True, capture_output=True, text=True)
        self.assertEqual(allowed, json.loads(check.stdout))

    def test_import_folder_browser_and_zip(self):
        source = self.root / "src"
        self.populate(source)
        files = [("project/" + name, b"fixture") for name in self.public + self.private]
        files.append((r"project\nested\.AWS\config", b"fixture"))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for name, data in files:
                zf.writestr(name, data)
        for method in ("local", "files", "zip"):
            with self.subTest(method=method):
                if method == "local":
                    workspace.import_project(*self.args, str(source))
                else:
                    kwargs = {"files": files} if method == "files" else {"zip_bytes": buf.getvalue()}
                    workspace.import_uploaded_project(*self.args, **kwargs)
                self.assertEqual(set(self.public) | {"PROJECT_BRAIN.md"},
                                 set(git(self.ws, "ls-files").splitlines()))
                self.assertFalse(any(p.name.lower() in workspace._FORBIDDEN_IMPORT_NAMES
                                     for p in self.ws.rglob("*")))
        self.assertTrue(all((source / name).is_file() for name in self.private))

    def test_refuse_private_source_before_archive(self):
        source = self.root / ".AWS" / "project"
        self.populate(source)
        workspace.init_workspace(*self.args)
        with self.assertRaisesRegex(ValueError, "credential"):
            workspace.import_project(*self.args, str(source))
        self.assertEqual([], list(self.args[1].iterdir()))

    def test_repository_tracking_profiles_is_refused_before_archive(self):
        source = self.root / "repo"
        self.populate(source)
        git(source, "init", "-q")
        git(source, "add", ".")
        git(source, "commit", "-qm", "fixture")
        workspace.init_workspace(*self.args)
        # Exercise real git clone without a network or host credentials.
        url = "https://example.org/trial.git"
        with patch.dict(os.environ, GIT_CONFIG_COUNT="1", GIT_ALLOW_PROTOCOL="file",
                        GIT_CONFIG_KEY_0=f"url.{source.as_uri()}.insteadOf", GIT_CONFIG_VALUE_0=url):
            for origin in (str(source), url):
                with self.subTest(origin=origin), self.assertRaisesRegex(ValueError, "credential"):
                    workspace.import_project(*self.args, origin)
        self.assertEqual([], list(self.args[1].iterdir()))

    def test_staged_paths_initial_round_and_push_with_runtime_opt_in(self):
        self.populate(self.ws)
        workspace.init_workspace(*self.args)
        git(self.ws, "add", ".")
        workspace.merge_inbox_and_commit(self.ws, 1)
        self.assertEqual(set(self.public) | {"PROJECT_BRAIN.md"},
                         set(git(self.ws, "ls-files").splitlines()))
        git(self.ws, "add", ".")
        self.push()
        self.assertEqual(set(self.public) | {"PROJECT_BRAIN.md", "BOARD.md"},
                         set(git(self.remote, "log", "--format=", "--name-only", "trial").split()))
        self.assertTrue(all((self.ws / name).is_file() for name in self.private))

    def test_import_checks_git_index_before_replacing_workspace(self):
        source = self.root / "repo"
        self.populate(source)
        git(source, "init", "-q")
        git(source, "add", "app.py")
        git(source, "commit", "-qm", "clean")
        git(source, "add", ".aws/credentials")
        workspace.init_workspace(*self.args)
        with self.assertRaisesRegex(ValueError, "credential"):
            workspace.import_project(*self.args, str(source))
        self.assertEqual([], list(self.args[1].iterdir()))
        git(source, "reset", "-q", "--", ".aws/credentials")
        workspace.import_project(*self.args, str(source))
        self.assertEqual(git(source, "rev-parse", "HEAD"), git(self.ws, "rev-parse", "HEAD"))
        self.assertFalse((self.ws / ".aws").exists())

    def test_history_blocks_removed_profile_even_if_named_env_example(self):
        workspace.init_workspace(*self.args)
        old = "nested/.AWS/.env.example"
        path = self.ws / old
        path.parent.mkdir(parents=True)
        path.write_bytes(b"fixture")
        git(self.ws, "add", old)
        git(self.ws, "commit", "-qm", "fixture")
        git(self.ws, "rm", old)
        git(self.ws, "commit", "-qm", "remove")
        with self.assertRaisesRegex(ValueError, "history"):
            self.push()
        self.assertEqual("", git(self.remote, "branch", "--list"))

    def test_zip_filters_private_directories_before_content_checks(self):
        self.populate(self.ws)
        for name in self.private:
            (self.ws / name).write_bytes(self.sample)
        with zipfile.ZipFile(io.BytesIO(workspace.export_workspace_zip(self.ws))) as zf:
            self.assertEqual(set(self.public), set(zf.namelist()))

    def test_zip_checks_large_files_and_binary_extensions_and_preserves_modes(self):
        self.ws.mkdir()
        for name in ("notes.txt", "logo.png"):
            with self.subTest(name=name):
                path = self.ws / name
                path.write_bytes(b" " * 260_000 + self.sample)
                with self.assertRaisesRegex(ValueError, "Secret hygiene") as exc:
                    workspace.export_workspace_zip(self.ws)
                self.assertNotIn(self.sample.decode(), str(exc.exception))
                path.unlink()
        script = self.ws / "run.sh"
        script.write_bytes(b"#!/bin/sh\nexit 0\n")
        script.chmod(0o755)
        with zipfile.ZipFile(io.BytesIO(workspace.export_workspace_zip(self.ws))) as zf:
            self.assertEqual(script.read_bytes(), zf.read("run.sh"))
            if os.name == "posix":
                self.assertEqual(0o755, (zf.getinfo("run.sh").external_attr >> 16) & 0o777)

    def test_download_returns_redacted_error_then_clean_zip(self):
        opts = prepare_demo(self.root / "demo")
        server = create_hud_server(port=0, **opts)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}/api/workspace/download.zip"
        path = opts["workspace_dir"] / "notes.txt"
        path.write_bytes(b"first line\r\nsecond line\n" + self.sample)
        with self.assertRaises(HTTPError) as exc:
            urlopen(url, timeout=10)
        with exc.exception as response:
            self.assertEqual(400, response.status)
            self.assertEqual("application/json", response.headers.get_content_type())
            body = json.load(response)
            self.assertEqual(("notes.txt", 3), (body["file"], body["line"]))
            self.assertIn("Secret hygiene", body["error"])
            self.assertNotIn(self.sample.decode(), json.dumps(body))
        path.write_bytes(b"ready")
        with urlopen(url, timeout=10) as response:
            self.assertEqual(200, response.status)
            with zipfile.ZipFile(io.BytesIO(response.read())) as zf:
                self.assertEqual(b"ready", zf.read("notes.txt"))

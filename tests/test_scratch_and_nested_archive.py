"""P1 locks: Docker OAuth scratch must not materialize outside symlinks, and nested archives must not hide secrets."""
from __future__ import annotations

import gzip
import io
import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile
from pathlib import Path

from darkbox_foundry.adapters import _copy_tree_for_scratch
from darkbox_foundry.hygiene import scan_payload
from darkbox_foundry.judge import promote_clean_tree, scan_secret_hygiene

GATE = Path(__file__).resolve().parents[1] / "skills/darkbox-security-hygiene/scripts/secret_git_gate.py"
TOKEN = "ghp_" + "A" * 34
SENTINEL = "sentinel-b12-config-do-not-materialize"
PRIVATE = ".".join(("100", "75", "2", "9"))


def _zip_bytes(name: str, payload: bytes, compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compression) as archive:
        archive.writestr(name, payload)
    return buf.getvalue()


def _nest_zip(payload_name: str, payload: bytes, layers: int) -> bytes:
    data, name = payload, payload_name
    for i in range(layers):
        data = _zip_bytes(name, data)
        name = f"layer{i}.zip"
    return data


class NestedArchiveGate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self._saved_limits = {
            key: scan_payload.__globals__[key]
            for key in ("MAX_ARCHIVE_BYTES", "MAX_ARCHIVE_MEMBERS", "MAX_ARCHIVE_DEPTH")
        }
        self.addCleanup(self._restore_limits)

    def _restore_limits(self):
        scan_payload.__globals__.update(self._saved_limits)

    def _hits(self, data: bytes, suffix: str = "", *, private: bool = False):
        return scan_payload(io.BytesIO(data), len(data), check_private_ips=private, suffix=suffix)

    def _labels(self, data: bytes, suffix: str = "", *, private: bool = False):
        return [label for _, label in self._hits(data, suffix, private=private)]

    def test_zip_in_zip_gzip_in_zip_and_zip_in_gzip_reveal_token(self):
        cases = {
            "zip-in-zip": (_nest_zip("secret.txt", TOKEN.encode(), 2), ".zip"),
            "gzip-in-zip": (_zip_bytes("inner.gz", gzip.compress(TOKEN.encode())), ".zip"),
            "zip-in-gzip": (gzip.compress(_zip_bytes("secret.txt", TOKEN.encode())), ".gz"),
        }
        for name, (blob, suffix) in cases.items():
            with self.subTest(name=name):
                self.assertIn("github_token", self._labels(blob, suffix))
                self.assertNotIn(TOKEN, json.dumps(self._hits(blob, suffix)))

    def test_clean_nested_zip_stays_clean_and_filename_token_is_a_hit(self):
        self.assertEqual(self._labels(_nest_zip("readme.txt", b"hello", 2), ".zip"), [])
        named = _zip_bytes("wrap.zip", _zip_bytes(TOKEN, b"plain"))
        self.assertIn("github_token", self._labels(named, ".zip"))

    def test_depth_member_and_byte_budgets_fail_closed(self):
        deep = _nest_zip("secret.txt", TOKEN.encode(), 5)
        deep_labels = self._labels(deep, ".zip")
        self.assertIn("archive_limit", deep_labels)
        self.assertNotIn(TOKEN, json.dumps(self._hits(deep, ".zip")))

        scan_payload.__globals__["MAX_ARCHIVE_MEMBERS"] = 3
        outer = io.BytesIO()
        with zipfile.ZipFile(outer, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.writestr("a.txt", b"a")
            archive.writestr("inner.zip", _zip_of_two())
        self.assertIn("archive_limit", self._labels(outer.getvalue(), ".zip"))
        self.assertEqual(self._labels(_zip_bytes("only.txt", b"ok", zipfile.ZIP_STORED), ".zip"), [])

        scan_payload.__globals__["MAX_ARCHIVE_BYTES"] = 40
        wide = io.BytesIO()
        with zipfile.ZipFile(wide, "w", compression=zipfile.ZIP_STORED) as archive:
            archive.writestr("one.txt", b"x" * 30)
            archive.writestr("two.txt", b"y" * 30)
        self.assertIn("archive_limit", self._labels(wide.getvalue(), ".zip"))
        nested_fat = _zip_bytes("inner.zip", _zip_bytes("pad.txt", b"z" * 80, zipfile.ZIP_STORED), zipfile.ZIP_STORED)
        self.assertIn("archive_limit", self._labels(nested_fat, ".zip"))

        # The outer container fits the cap exactly. Charging the inner ZIP wrapper
        # plus its leaf would cross the cap and hide the token behind archive_limit.
        leaf = TOKEN.encode() + b"P" * (120 - len(TOKEN))
        inner = _zip_bytes("secret.txt", leaf, zipfile.ZIP_STORED)
        wrapped = _zip_bytes("inner.zip", inner, zipfile.ZIP_STORED)
        cap = len(wrapped)
        self.assertGreater(len(inner) + len(leaf), cap)
        self.assertLessEqual(len(inner), cap)
        scan_payload.__globals__["MAX_ARCHIVE_BYTES"] = cap
        labels = self._labels(wrapped, ".zip")
        self.assertIn("github_token", labels)
        self.assertNotIn("archive_limit", labels)

    def test_malformed_nested_forbidden_name_and_private_ip(self):
        broken = _zip_bytes("inner.zip", b"not a zip", zipfile.ZIP_STORED)
        self.assertIn("unreadable_archive", self._labels(broken, ".zip"))
        hidden_env = _nest_zip(".env", b"TOKEN=1\n", 2)
        self.assertIn("forbidden_secret_file", self._labels(hidden_env, ".zip"))
        buried_ip = _nest_zip("note.txt", PRIVATE.encode(), 2)
        self.assertIn("private_cgnat_ip", self._labels(buried_ip, ".zip", private=True))

    def test_hygiene_cli_zip_export_and_deleted_git_blob_share_the_scanner(self):
        path = self.root / "nested.zip"
        path.write_bytes(_nest_zip("secret.txt", TOKEN.encode(), 2))
        report = scan_secret_hygiene(self.root, check_private_ips=True)
        self.assertFalse(report["clean"])
        self.assertTrue(any("github_token" in hit for hit in report["hits"]))

        cli = subprocess.run(
            [sys.executable, str(GATE), "--root", str(self.root), "--check-private-ips"],
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(cli.returncode, 1, cli.stdout)
        self.assertNotIn(TOKEN, cli.stdout)
        self.assertTrue(any("github_pat" in hit for hit in json.loads(cli.stdout)["hits"]))

        from darkbox_foundry.workspace import ZipSecretError, export_workspace_zip

        with self.assertRaises(ZipSecretError):
            export_workspace_zip(self.root)

        path.unlink()
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True, timeout=10)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.root, check=True, timeout=10)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.root, check=True, timeout=10)
        path.write_bytes(_nest_zip("secret.txt", TOKEN.encode(), 2))
        subprocess.run(["git", "add", "nested.zip"], cwd=self.root, check=True, timeout=10)
        subprocess.run(["git", "commit", "-qm", "add nested"], cwd=self.root, check=True, timeout=10)
        path.unlink()
        subprocess.run(["git", "commit", "-qam", "remove nested"], cwd=self.root, check=True, timeout=10)
        hist = subprocess.run(
            [sys.executable, str(GATE), "--root", str(self.root), "--check-private-ips", "--check-git-history"],
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(hist.returncode, 1, hist.stdout)
        self.assertNotIn(TOKEN, hist.stdout)
        self.assertTrue(any("git-history:" in hit and "github_pat" in hit for hit in json.loads(hist.stdout)["hits"]))


def _zip_of_two() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("c.txt", b"c")
        archive.writestr("d.txt", b"d")
    return buf.getvalue()


class ScratchSymlinkIsolation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "ws"
        self.dst = self.root / "scratch"
        self.outside = self.root / "hosthome" / ".ssh"
        self.src.mkdir()
        self.outside.mkdir(parents=True)
        (self.outside / "id_rsa").write_text("-----BEGIN\x20OPENSSH PRIVATE KEY-----\n" + SENTINEL + "\n", encoding="utf-8")
        (self.outside / "config").write_text("Host example\n  IdentityFile " + SENTINEL + "\n", encoding="utf-8")
        (self.src / "app.py").write_text("print('ok')\n", encoding="utf-8")
        (self.src / "pkg").mkdir()
        (self.src / "pkg" / "main.py").write_text("print(1)\n", encoding="utf-8")
        (self.src / ".git").mkdir()
        (self.src / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (self.src / "sub").mkdir()
        (self.src / "sub" / ".git").mkdir()
        (self.src / "sub" / ".git" / "HEAD").write_text("ref\n", encoding="utf-8")

    def _tree_text(self, root: Path) -> str:
        chunks = []
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = [name for name in dirnames if not (Path(dirpath) / name).is_symlink()]
            for name in filenames:
                path = Path(dirpath) / name
                if path.is_symlink() or not path.is_file():
                    continue
                chunks.append(path.read_text(encoding="utf-8", errors="ignore"))
        return "\n".join(chunks)

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks, FIFO, and Unix sockets")
    def test_outside_file_dir_escape_and_chain_are_not_materialized(self):
        (self.src / "key").symlink_to(self.outside / "id_rsa")
        (self.src / "sshdir").symlink_to(self.outside, target_is_directory=True)
        (self.src / "rel").symlink_to("../hosthome/.ssh/config")
        (self.src / "mid").symlink_to(self.outside / "config")
        (self.src / "chain").symlink_to("mid")
        (self.src / "alias.py").symlink_to("pkg/main.py")
        (self.src / "gone").symlink_to("missing-file")
        (self.src / "loop").symlink_to(".", target_is_directory=True)
        os.mkfifo(self.src / "pipe")
        sock = socket.socket(socket.AF_UNIX)
        sock.bind(str(self.src / "dev.sock"))
        self.addCleanup(sock.close)

        _copy_tree_for_scratch(self.src, self.dst)
        _copy_tree_for_scratch(self.src, self.dst)

        blob = self._tree_text(self.dst)
        self.assertNotIn(SENTINEL, blob)
        self.assertNotIn("BEGIN OPENSSH", blob)
        self.assertFalse((self.dst / "key").exists())
        self.assertFalse((self.dst / "sshdir").exists())
        self.assertFalse((self.dst / "rel").exists())
        self.assertFalse((self.dst / "mid").exists())
        self.assertFalse((self.dst / "chain").exists())
        self.assertFalse((self.dst / "pipe").exists())
        self.assertFalse((self.dst / "dev.sock").exists())
        self.assertFalse((self.dst / ".git").exists())
        self.assertFalse((self.dst / "sub" / ".git").exists())
        self.assertEqual((self.dst / "app.py").read_text(encoding="utf-8"), "print('ok')\n")
        self.assertTrue((self.dst / "alias.py").is_symlink())
        self.assertEqual(os.readlink(self.dst / "alias.py"), "pkg/main.py")
        self.assertEqual((self.dst / "pkg" / "main.py").read_text(encoding="utf-8"), "print(1)\n")
        self.assertTrue((self.dst / "gone").is_symlink())
        self.assertTrue((self.dst / "loop").is_symlink())
        self.assertLess(sum(1 for _ in self.dst.rglob("*")), 20)

        promoted = self.root / "promoted"
        promote_clean_tree(self.dst, promoted)
        self.assertNotIn(SENTINEL, self._tree_text(promoted))
        self.assertFalse((promoted / "key").exists())
        self.assertEqual((promoted / "app.py").read_text(encoding="utf-8"), "print('ok')\n")

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks and os.geteuid")
    def test_root_chmod_does_not_follow_internal_symlink(self):
        import darkbox_foundry.adapters as adapters

        (self.src / "alias.py").symlink_to("pkg/main.py")
        with mock.patch.object(adapters.os, "geteuid", return_value=0):
            _copy_tree_for_scratch(self.src, self.dst)
        self.assertTrue((self.dst / "alias.py").is_symlink())
        self.assertEqual(os.readlink(self.dst / "alias.py"), "pkg/main.py")
        self.assertEqual(stat.S_IMODE((self.dst / "app.py").stat().st_mode), 0o666)
        self.assertNotIn(SENTINEL, self._tree_text(self.dst))


if __name__ == "__main__":
    unittest.main()

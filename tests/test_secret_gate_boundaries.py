"""Regression tests for the shared standalone/Foundry stream and history scanner."""
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from darkbox_foundry.judge import promote_clean_tree, scan_secret_hygiene

GATE = Path(__file__).resolve().parents[1] / "skills/darkbox-security-hygiene/scripts/secret_git_gate.py"
TOKEN = "ghp_" + "A" * 34
PRIVATE = ".".join(("100", "75", "2", "1"))


class GateBoundary(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                                        *args], cwd=self.root, timeout=10).decode().strip()

    def blocked(self, *args):
        result = subprocess.run([sys.executable, str(GATE), "--root", str(self.root), "--check-private-ips", *args],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn(TOKEN, result.stdout)
        self.assertNotIn(PRIVATE, result.stdout)
        report = json.loads(result.stdout)
        self.assertFalse(report["clean"])
        return report["hits"]

    def test_release_artifacts_use_same_scanner_in_cli_and_layer1(self):
        for folder in ("dist", "build", "external_tools"):
            with self.subTest(folder=folder):
                artifact = self.root / folder / "artifact"
                artifact.parent.mkdir()
                artifact.write_bytes(b"\0" * 250001 + TOKEN.encode())
                self.assertFalse(scan_secret_hygiene(self.root)["clean"])
                self.assertTrue(any(folder + "/artifact" in hit for hit in self.blocked()))
                artifact.unlink()

    def test_binary_large_split_and_redacted_names(self):
        for sample in (b"\0" + TOKEN.encode(), b" " * 262140 + TOKEN.encode(), b" " * 300000 + PRIVATE.encode()):
            with self.subTest(length=len(sample)):
                (self.root / "data").write_bytes(sample)
                self.blocked()
                self.assertFalse(scan_secret_hygiene(self.root)["clean"])
        (self.root / "data").unlink()
        (self.root / TOKEN).write_text(PRIVATE)
        self.blocked()

    def test_archives_detect_late_members_and_reject_unreadable_data(self):
        path = self.root / "data.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for i in range(65):
                archive.writestr(str(i), "")
            archive.writestr("tail", TOKEN)
        self.blocked()
        self.assertFalse(scan_secret_hygiene(self.root)["clean"])
        path.write_bytes(b"not a zip")
        self.blocked()
        path.unlink()
        (self.root / "data.gz").write_bytes(gzip.compress(b" " * 400000 + TOKEN.encode()))
        self.blocked()

    def test_history_checks_commit_messages_and_large_deleted_blobs(self):
        self.git("init", "-q")
        (self.root / "former").write_bytes(b"\0" * 400000 + TOKEN.encode())
        self.git("add", "former")
        self.git("commit", "-qm", "temporary")
        (self.root / "former").unlink()
        self.git("commit", "-qam", PRIVATE)
        hits = self.blocked("--check-git-history")
        self.assertTrue(any("git-history:" in h and "github_pat" in h for h in hits))
        self.assertTrue(any("git-history:" in h and "private_ip" in h for h in hits))

    def test_missing_git_or_root_does_not_claim_clean(self):
        self.blocked("--check-git-history")
        self.root = self.root / "absent"
        self.blocked()

    def test_promotion_cannot_outlive_hit_limit_or_follow_symlinks(self):
        scratch = self.root / "stage"
        scratch.mkdir()
        for i in range(24):
            (scratch / str(i)).write_text(TOKEN)
        dest = self.root / "dest"
        promote_clean_tree(scratch, dest)
        self.assertFalse(list(dest.iterdir()))
        if sys.platform != "win32":
            (scratch / "alias").symlink_to(self.root / "source")
            (self.root / "source").write_text("outside")
            (scratch / "target").write_text("new")
            (dest / "target").symlink_to(self.root / "source")
            promote_clean_tree(scratch, dest)
            self.assertFalse((dest / "alias").exists())
            self.assertEqual((self.root / "source").read_text(), "outside")

    def test_zip_export_and_cli_use_same_archive_checks(self):
        from darkbox_foundry.workspace import export_workspace_zip, ZipSecretError
        path = self.root / "review.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("details", TOKEN)
        self.blocked()
        with self.assertRaises(ZipSecretError) as error:
            export_workspace_zip(self.root)
        self.assertEqual(error.exception.filename, path.name)
        self.assertNotIn(TOKEN, str(error.exception))

    def test_email_in_reported_path_is_redacted(self):
        from darkbox_foundry.hygiene import redact_secret_patterns
        address = "reviewer" + "@" + "private.invalid"
        (self.root / address).write_text(TOKEN)
        self.assertNotIn(address, str(self.blocked()))
        self.assertNotIn(address, redact_secret_patterns(f"Reported by {address}"))

    def test_push_preflight_rejects_private_addresses_in_deleted_history(self):
        from darkbox_foundry.workspace import _check_push_objects

        self.git("init", "-q")
        (self.root / "note").write_text(PRIVATE)
        self.git("add", "note")
        self.git("commit", "-qm", "temporary")
        self.git("rm", "-q", "note")
        self.git("commit", "-qm", "removed")
        with self.assertRaisesRegex(ValueError, "private_cgnat_ip") as caught:
            _check_push_objects(self.root, self.git("rev-parse", "HEAD"))
        self.assertNotIn(PRIVATE, str(caught.exception))

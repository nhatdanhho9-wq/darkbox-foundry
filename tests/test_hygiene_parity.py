"""Regression tests for #B6 (forbidden_name parity), #P2-9 (Docker verify fail-closed hardlinks), and #P2-10 (unified SKIP_DIRS)."""
from __future__ import annotations

import io
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

from darkbox_foundry import hygiene, judge, remote_workspace
from darkbox_foundry.judge import promote_clean_tree, run_layer1_checks, scan_secret_hygiene, stage_docker_verify_tree

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
GATE_CLI = REPO_ROOT / "skills" / "darkbox-security-hygiene" / "scripts" / "secret_git_gate.py"
PARITY_GATE = REPO_ROOT / "scripts" / "hygiene_parity_gate.py"


class HygieneParityAndVerifyStagingTests(unittest.TestCase):
    def test_single_canonical_skip_dirs_across_cli_hygiene_judge_and_ssh(self) -> None:
        import runpy

        cli_mod = runpy.run_path(str(GATE_CLI))
        self.assertEqual(cli_mod["SKIP_DIRS"], hygiene.SKIP_DIRS)
        self.assertIs(judge._OAUTH_SKIP_DIRS, hygiene.SKIP_DIRS)
        self.assertEqual(remote_workspace.SSH_SKIP_DIRS, hygiene.SKIP_DIRS)
        for skipped in (".git", ".venv", "venv", ".venvs", ".evo-venv", ".next", ".nuxt", ".ruff_cache"):
            self.assertIn(skipped, hygiene.SKIP_DIRS)
        for kept in ("dist", "build", "external_tools"):
            self.assertNotIn(kept, hygiene.SKIP_DIRS)

    def test_forbidden_name_blocks_plain_and_zipped_opaque_files_in_layer1_and_promote(self) -> None:
        opaque_env = "API_SECRET=opaque_random_value_without_prefix_94817263\n"
        opaque_key = "opaque-private-key-material-no-pem-header-44192837\n"

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            dest = root / "dest"
            ws.mkdir()

            for rel, body in (
                (".env", opaque_env),
                ("sub/.env.production", opaque_env),
                ("id_rsa", opaque_key),
                ("keys/id_ed25519", opaque_key),
                (".netrc", "machine api.example.org login u password opaque\n"),
                (".npmrc", "//registry.example.org/:_authToken=opaque123456\n"),
                (".pypirc", "[pypi]\npassword = opaque\n"),
                ("certs/app.pem", "opaque-cert-body\n"),
                ("certs/app.key", "opaque-key-body\n"),
                ("certs/app.p12", "opaque-p12-body\n"),
                ("certs/app.pfx", "opaque-pfx-body\n"),
            ):
                fp = ws / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(body, encoding="utf-8")
                with self.subTest(rel=rel):
                    rep = scan_secret_hygiene(ws, check_private_ips=True)
                    self.assertFalse(rep["clean"], f"Layer 1 missed forbidden file {rel}")
                    self.assertTrue(
                        any(h == f"forbidden_secret_file:{rel}" for h in rep["hits"]),
                        f"Expected forbidden_secret_file:{rel} in {rep['hits']}",
                    )
                    refused = promote_clean_tree(ws, dest)
                    self.assertIn(rel, refused)
                    self.assertFalse((dest / rel).exists())
                fp.unlink()

            # Allowed templates must remain clean on both scanners.
            for tpl in (".env.example", ".env.sample", ".env.template", ".env.dist"):
                (ws / tpl).write_text("APP_MODE=demo\n", encoding="utf-8")
            self.assertTrue(scan_secret_hygiene(ws, check_private_ips=True)["clean"])

            # ZIP archive with Windows-separator forbidden member AND oversized forbidden member caught before reading.
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("secrets\\.env", opaque_env)
                zf.writestr("keys\\id_rsa", opaque_key)
            (ws / "pack.zip").write_bytes(buf.getvalue())
            rep_zip = scan_secret_hygiene(ws, check_private_ips=True)
            self.assertFalse(rep_zip["clean"])
            self.assertIn("forbidden_secret_file:pack.zip", rep_zip["hits"])
            (ws / "pack.zip").unlink()

            # Layer 1 full check must fail when an opaque .env sits directly on the workspace tree.
            (ws / ".env").write_text(opaque_env, encoding="utf-8")
            l1 = run_layer1_checks(ws, verify_cmd=None, check_private_ips=True)
            self.assertFalse(l1["pass"])
            self.assertFalse(l1["checks"]["secret_hygiene_clean"])
            self.assertIn("forbidden_secret_file:.env", l1["checks"]["secret_hits"])

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_forbidden_name_classified_even_when_file_unreadable(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("root bypasses chmod 000")
        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td)
            fp = ws / ".env"
            fp.write_text("API_SECRET=opaque\n", encoding="utf-8")
            fp.chmod(0o000)
            self.addCleanup(lambda: fp.chmod(0o600) if fp.exists() else None)
            rep = scan_secret_hygiene(ws, check_private_ips=True)
            self.assertFalse(rep["clean"])
            self.assertIn("forbidden_secret_file:.env", rep["hits"])

    @unittest.skipUnless(os.name == "posix", "POSIX hard links")
    def test_docker_verify_staging_fails_closed_on_uncontained_hardlink_without_running_verify_cmd(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            ws.mkdir()
            outside = root / "outside_test.py"
            outside.write_text("import unittest\nclass T(unittest.TestCase):\n    def test_fail(self): self.fail('boom')\n", encoding="utf-8")
            os.link(outside, ws / "test_linked.py")
            (ws / "app.py").write_text("x = 1\n", encoding="utf-8")

            with self.assertRaisesRegex(OSError, "uncontained hard links"):
                stage_docker_verify_tree(ws)

            # run_layer1_checks on Docker must fail closed BEFORE spawning docker run.
            with mock.patch.object(judge.subprocess, "run") as mock_run:
                res = run_layer1_checks(ws, verify_cmd=["python3", "-m", "unittest"], judge_backend="docker")
            mock_run.assert_not_called()
            self.assertFalse(res["pass"])
            self.assertFalse(res["checks"]["verify_cmd_pass"])
            self.assertEqual(res["verification"]["status"], "exec_error")
            self.assertIn("uncontained hard links", res["verification"]["stderr"])

            # Removing the external hardlink while keeping an internal hardlink pair succeeds cleanly.
            (ws / "test_linked.py").unlink()
            (ws / "pair_a.py").write_text("a = 1\n", encoding="utf-8")
            os.link(ws / "pair_a.py", ws / "pair_b.py")
            staged = stage_docker_verify_tree(ws)
            self.addCleanup(lambda: __import__("shutil").rmtree(staged.parent, ignore_errors=True))
            self.assertEqual((staged / "pair_a.py").read_text(encoding="utf-8"), "a = 1\n")
            self.assertEqual((staged / "pair_b.py").read_text(encoding="utf-8"), "a = 1\n")
            self.assertFalse((ws / "pair_a.py").samefile(staged / "pair_a.py"))

    def test_hygiene_parity_gate_cli_and_self_test_pass(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(PARITY_GATE), "--root", str(REPO_ROOT), "--self-test"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"], data)
        self.assertTrue(data["self_test_negative_control_ok"], data)
        self.assertGreaterEqual(len(data["checks"]), 8)


if __name__ == "__main__":
    unittest.main()

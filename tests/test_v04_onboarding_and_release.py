"""Verification tests for DarkBox Foundry v0.4.0 installers, `foundry up`, Field Notes & Security Model."""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from darkbox_foundry import cli
from darkbox_foundry.judge import scan_secret_hygiene

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestV04OnboardingAndRelease(unittest.TestCase):
    def test_install_sh_and_start_sh_syntax_check_and_headless_guidance(self) -> None:
        install_sh = REPO_ROOT / "install.sh"
        start_sh = REPO_ROOT / "start.sh"
        self.assertTrue(install_sh.is_file(), "Missing install.sh at repository root")
        self.assertTrue(start_sh.is_file(), "Missing start.sh at repository root")
        if os.name == "nt":
            self.skipTest("bash syntax and execution tests run on POSIX hosts")

        for script in (install_sh, start_sh):
            syn = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, timeout=10)
            self.assertEqual(syn.returncode, 0, f"{script.name} bash -n failed: {syn.stderr}")

        headless_env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        chk = subprocess.run(
            ["bash", str(install_sh), "--check"],
            cwd=str(REPO_ROOT),
            env=headless_env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(chk.returncode, 0, chk.stderr)
        self.assertIn("ssh -L 8787:127.0.0.1:8787", chk.stdout)
        self.assertIn("codex login --device-auth", chk.stdout)

        dry = subprocess.run(
            ["bash", str(install_sh), "--dry-run", "--no-docker-build"],
            cwd=str(REPO_ROOT),
            env=headless_env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("[dry-run]", dry.stdout)
        self.assertIn("--no-docker-build", dry.stdout)

    def test_install_ps1_and_start_bat_contain_winget_packages_and_flags(self) -> None:
        ps1 = (REPO_ROOT / "install.ps1").read_text(encoding="utf-8")
        bat = (REPO_ROOT / "start.bat").read_text(encoding="utf-8")
        for marker in (
            "Git.Git",
            "Python.Python.3.12",
            "OpenJS.NodeJS.LTS",
            "Docker.DockerDesktop",
            "$DryRun",
            "$Check",
            "$NoDockerBuild",
            "foundry",
        ):
            self.assertIn(marker, ps1, f"install.ps1 missing {marker}")
        self.assertIn("foundry up", bat)
        self.assertIn("darkbox_foundry.cli up", bat)

    def test_foundry_up_no_serve_prepares_config_workspace_and_demo_guidance(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-up-") as td:
            root = pathlib.Path(td)
            cfg_path = root / "foundry.toml"
            fake_doc = {
                "detected_slots": 0,
                "dual_zone_ready": False,
                "docker_daemon_running": False,
                "docker_image_built": False,
                "recommended_backend": "local",
                "docker_image": "darkbox-foundry-sandbox:latest",
                "vendors": [
                    {
                        "adapter": "codex",
                        "binary": "codex",
                        "installed": False,
                        "default_model": "gpt-6.3-astra",
                        "focus": "code_and_vision",
                        "profile_dir": str(root / "profiles" / "codex-main"),
                        "recommended_profile_dir": str(root / "profiles" / "codex-main"),
                        "auth_source": "none",
                        "login_cmd": "codex login",
                    },
                    {
                        "adapter": "claude",
                        "binary": "claude",
                        "installed": False,
                        "default_model": "claude-opus-4-6",
                        "focus": "architecture_and_code",
                        "profile_dir": str(root / "profiles" / "claude-main"),
                        "recommended_profile_dir": str(root / "profiles" / "claude-main"),
                        "auth_source": "none",
                        "login_cmd": "claude login",
                    },
                ],
            }
            out_lines = []
            with (
                patch.object(cli, "run_doctor", return_value=fake_doc),
                patch.dict(os.environ, {"DISPLAY": ""}, clear=False),
                patch("builtins.print", side_effect=lambda *a, **kw: out_lines.append(" ".join(str(x) for x in a))),
            ):
                rc = cli.main(["--config", str(cfg_path), "up", "--no-docker-build", "--no-serve"])
            self.assertEqual(rc, 0)
            self.assertTrue(cfg_path.is_file(), "foundry up did not create missing foundry.toml")
            self.assertTrue((root / "workspace" / "BOARD.md").is_file(), "foundry up did not initialize BOARD.md")
            self.assertTrue((root / "workspace" / "CAPABILITY_MAP.md").is_file(), "foundry up did not write CAPABILITY_MAP.md")
            joined = "\n".join(out_lines)
            self.assertIn("codex login --device-auth", joined)
            if sys.platform.startswith("linux"):
                self.assertIn("ssh -L 8787:127.0.0.1:8787", joined)

    def test_foundry_up_launches_serve_when_two_slots_ready_and_builds_docker_when_missing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-up-live-") as td:
            root = pathlib.Path(td)
            cfg_path = root / "foundry.toml"
            fake_doc = {
                "detected_slots": 2,
                "dual_zone_ready": True,
                "docker_daemon_running": True,
                "docker_image_built": False,
                "recommended_backend": "docker",
                "docker_image": "darkbox-foundry-sandbox:latest",
                "vendors": [
                    {
                        "adapter": "codex",
                        "binary": "codex",
                        "installed": True,
                        "default_model": "gpt-6.3-astra",
                        "focus": "code_and_vision",
                        "profile_dir": str(root / "profiles" / "codex-main"),
                        "recommended_profile_dir": str(root / "profiles" / "codex-main"),
                        "auth_source": "profile",
                        "login_cmd": "codex login",
                    },
                    {
                        "adapter": "claude",
                        "binary": "claude",
                        "installed": True,
                        "default_model": "claude-opus-4-6",
                        "focus": "architecture_and_code",
                        "profile_dir": str(root / "profiles" / "claude-main"),
                        "recommended_profile_dir": str(root / "profiles" / "claude-main"),
                        "auth_source": "profile",
                        "login_cmd": "claude login",
                    },
                ],
            }
            docker_calls = []
            launched = []
            real_main = cli.main

            real_run = subprocess.run

            def fake_subproc_run(cmd, *a, **kw):
                # Exercise the real index and NUL-delimited git diff in the temporary repository.
                if cmd[0] == "git":
                    return real_run(cmd, *a, **kw)
                docker_calls.append(cmd)
                return subprocess.CompletedProcess(cmd, 0)

            def spy_main(argv=None):
                if argv and "serve" in argv:
                    launched.append(list(argv))
                    return 0
                return real_main(argv)

            import contextlib
            import io

            with (
                patch.object(cli, "run_doctor", return_value=fake_doc),
                patch.object(cli.subprocess, "run", side_effect=fake_subproc_run),
                patch.object(cli, "main", side_effect=spy_main),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                rc = real_main(["--config", str(cfg_path), "up", "--host", "127.0.0.1", "--port", "9876"])
            self.assertEqual(rc, 0)
            self.assertTrue(any(c[:2] == ["docker", "build"] for c in docker_calls), f"Expected docker build call, got {docker_calls}")
            self.assertEqual(len(launched), 1)
            self.assertIn("serve", launched[0])
            self.assertIn("9876", launched[0])

    def test_v04_docs_field_notes_security_model_and_no_brittle_ms_locks(self) -> None:
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        field_notes = (REPO_ROOT / "docs" / "FIELD_NOTES.md").read_text(encoding="utf-8")
        security = (REPO_ROOT / "docs" / "SECURITY_MODEL.md").read_text(encoding="utf-8")
        evidence = (REPO_ROOT / "docs" / "VERIFICATION_EVIDENCE.md").read_text(encoding="utf-8")
        brain = (REPO_ROOT / "PROJECT_BRAIN.md").read_text(encoding="utf-8")

        readme_lines = readme.splitlines()
        self.assertGreaterEqual(len(readme_lines), 180)
        self.assertLessEqual(len(readme_lines), 350, f"README.md grew too long ({len(readme_lines)} lines)")

        for snippet in (
            "install.sh",
            "install.ps1",
            "foundry up",
            "start.sh",
            "start.bat",
            "docs/FIELD_NOTES.md",
            "profile_dirs",
            "[ssh]",
            "[copilot]",
            "Leader",
            "Peer-Flat",
            "Single-Vendor",
            "Multi-Vendor",
            "codex login --device-auth",
            "Accounts & Roles",
            "packs/mcp-and-bridge.toml",
            "blind_user_trial",
            "preview_cmd",
        ):
            self.assertIn(snippet, readme, f"README.md missing required v0.4.3 content: {snippet}")

        for marker in ("Leader", "Peer-Flat", "Single-Vendor", "Multi-Vendor", "v0.2.0", "v0.3.0", "v0.4.0", "v0.4.1", "blind_user_trial", "3-Role Verification Model"):
            self.assertIn(marker, field_notes, f"docs/FIELD_NOTES.md missing {marker}")

        for marker in ("Web HUD Control Plane", "Command Advisor", "127.0.0.1", "advisor.py"):
            self.assertIn(marker, security, f"docs/SECURITY_MODEL.md missing {marker}")
        self.assertNotIn("copilot.py", security)

        for doc_name, content in (
            ("README.md", readme),
            ("docs/VERIFICATION_EVIDENCE.md", evidence),
            ("PROJECT_BRAIN.md", brain),
            ("docs/FIELD_NOTES.md", field_notes),
        ):
            self.assertNotIn("27.444s", content, f"{doc_name} still contains brittle exact-ms test timing lock 27.444s")

        hygiene = scan_secret_hygiene(REPO_ROOT, check_private_ips=True)
        self.assertTrue(hygiene["clean"], f"Repo failed zero-leak/private-IP hygiene: {hygiene}")


if __name__ == "__main__":
    unittest.main()

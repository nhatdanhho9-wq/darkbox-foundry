"""Tests for v0.4.0 blank-machine installers, `foundry up`, docs contracts, and demo gallery."""
from __future__ import annotations

import contextlib
from http.server import ThreadingHTTPServer
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
from urllib.request import urlopen

from darkbox_foundry import cli
from darkbox_foundry.judge import scan_secret_hygiene

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestInstallersAndFoundryUp(unittest.TestCase):
    def test_install_sh_and_start_sh_syntax_check_dry_run_and_headless_guidance(self) -> None:
        install_sh = REPO_ROOT / "install.sh"
        start_sh = REPO_ROOT / "start.sh"
        self.assertTrue(install_sh.is_file(), "install.sh missing")
        self.assertTrue(start_sh.is_file(), "start.sh missing")

        if os.name != "nt":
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
            self.assertIn("agy login", chk.stdout)
            self.assertIn("grok login", chk.stdout)
            self.assertIn("opencode auth login", chk.stdout)
            self.assertNotIn("agy auth login", chk.stdout)
            self.assertNotIn("grok auth login", chk.stdout)
            self.assertIn("On your laptop", chk.stdout)
            self.assertIn("On this server", chk.stdout)
            self.assertIn("codex-slot-2", chk.stdout)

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
            self.assertIn("darkbox_foundry.cli up", dry.stdout)

    def test_install_ps1_and_start_bat_contract(self) -> None:
        ps1 = (REPO_ROOT / "install.ps1").read_text(encoding="utf-8")
        bat = (REPO_ROOT / "start.bat").read_text(encoding="utf-8")
        for marker in (
            "winget",
            "Git.Git",
            "Python.Python.3.12",
            "OpenJS.NodeJS.LTS",
            "Docker.DockerDesktop",
            "$DryRun",
            "$Check",
            "foundry",
        ):
            self.assertIn(marker, ps1, f"install.ps1 missing {marker}")
        self.assertIn("foundry up", bat)
        self.assertIn("darkbox_foundry.cli up", bat)

    def test_foundry_up_no_serve_writes_config_initializes_and_prints_demo_login_guide(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-up-test-") as td:
            root = pathlib.Path(td)
            cfg_path = root / "foundry.toml"
            fake_report = {
                "ok": True,
                "version": "0.4.0",
                "detected_slots": 0,
                "meets_min_slots": False,
                "docker_daemon_running": False,
                "docker_image_built": False,
                "docker_image": "darkbox-foundry-sandbox:latest",
                "recommended_backend": "local",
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
            buf = io.StringIO()
            with mock.patch.object(cli, "run_doctor", return_value=fake_report):
                with contextlib.redirect_stdout(buf):
                    rc = cli.main(["--config", str(cfg_path), "up", "--no-docker-build", "--no-serve"])
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertTrue(cfg_path.is_file(), "foundry up must generate foundry.toml when missing")
            self.assertTrue((root / "workspace" / "BOARD.md").is_file())
            self.assertTrue((root / "workspace" / "CAPABILITY_MAP.md").is_file())
            self.assertIn("codex login --device-auth", out)
            self.assertIn("Accounts & Roles", out)
            self.assertIn("serve --port", out)
            self.assertNotIn("Starting the disposable demo", out)

            # When `foundry` entrypoint is not installed, `cli_command` falls back cleanly to python -m
            fake_no_foundry = dict(fake_report, cli_command="python3 -m darkbox_foundry.cli")
            buf2 = io.StringIO()
            with mock.patch.object(cli, "run_doctor", return_value=fake_no_foundry):
                with contextlib.redirect_stdout(buf2):
                    rc2 = cli.main(["--config", str(cfg_path), "up", "--no-docker-build", "--no-serve"])
            self.assertEqual(rc2, 0)
            out2 = buf2.getvalue()
            self.assertIn("python3 -m darkbox_foundry.cli --config", out2)
            self.assertIn("`python3 -m darkbox_foundry.cli doctor`", out2)

    def test_up_live_opens_file_backed_hud_before_login_and_preserves_config(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry first start ") as td:
            cfg = pathlib.Path(td).resolve() / "custom.toml"
            args = ["-c", str(cfg), "up", "--no-docker-build", "--port", "0"]
            serve = ThreadingHTTPServer.serve_forever
            opened = []

            def check_hud(server):
                thread = threading.Thread(target=serve, args=(server, 0.02), daemon=True)
                thread.start()
                try:
                    with urlopen(f"http://127.0.0.1:{server.server_port}/api/accounts", timeout=10) as response:
                        accounts = json.load(response)
                    self.assertFalse(accounts["demo"])
                    self.assertTrue(accounts["can_save_file"])
                    opened.append(accounts["config_path"])
                finally:
                    server.shutdown()
                    thread.join()

            with (
                contextlib.redirect_stdout(io.StringIO()) as output,
                mock.patch.dict(os.environ, HOME=td, USERPROFILE=td, DISPLAY="", CODEX_HOME=""),
                mock.patch.object(cli, "run_doctor", return_value={"detected_slots": 0}),
                mock.patch.object(cli, "discover_capabilities", wraps=cli.discover_capabilities) as probes,
                mock.patch.object(ThreadingHTTPServer, "serve_forever", check_hud),
                mock.patch("darkbox_foundry.demo.serve_demo", return_value=0) as demo,
            ):
                self.assertEqual(cli.main(args + ["--live"]), 0)
                demo.assert_not_called()
                self.assertEqual(opened, [cfg.name])
                self.assertTrue(cfg.is_file())
                cfg.write_text('[foundry]\nname = "Saved project"\n', encoding="utf-8")
                self.assertEqual(cli.main(args + ["--live"]), 0)
                self.assertEqual(cli.load_config(cfg)["foundry"]["name"], "Saved project")
                self.assertEqual(cli.main(args), 0)
                demo.assert_called_once_with("127.0.0.1", 0)
                self.assertEqual(opened, [cfg.name, cfg.name])
                self.assertEqual(probes.call_count, 3, "each up must probe configured tools only once")
                self.assertTrue((cfg.parent / "workspace" / "CAPABILITY_MAP.md").is_file())
                self.assertNotIn("ssh -L 0:", output.getvalue())

    def test_live_start_is_documented_and_excludes_prepare_only_mode(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()), mock.patch.object(cli, "_up") as up, self.assertRaises(SystemExit) as result:
            cli.main(["up", "--live", "--no-serve"])
        self.assertEqual(result.exception.code, 2)
        up.assert_not_called()
        for name in ("README.md", "README.vi.md"):
            text = (REPO_ROOT / name).read_text(encoding="utf-8")
            self.assertIn("foundry up --live", text)
            self.assertIn("./start.sh --live", text)
            self.assertNotIn("--port 8788", text)

    def test_foundry_up_triggers_docker_build_when_daemon_ready_and_image_missing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-up-docker-") as td:
            root = pathlib.Path(td)
            cfg_path = root / "foundry.toml"
            fake_report = {
                "ok": True,
                "version": "0.4.0",
                "detected_slots": 2,
                "meets_min_slots": True,
                "docker_daemon_running": True,
                "docker_image_built": False,
                "docker_image": "darkbox-foundry-sandbox:latest",
                "recommended_backend": "local",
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
            calls = []

            real_run = subprocess.run

            def fake_subproc_run(cmd, *args, **kwargs):
                # Exercise the real index and NUL-delimited git diff in the temporary repository.
                if cmd[0] == "git":
                    return real_run(cmd, *args, **kwargs)
                calls.append(list(cmd))
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(cli, "run_doctor", return_value=fake_report):
                with mock.patch.object(cli.subprocess, "run", side_effect=fake_subproc_run):
                    rc = cli.main(["--config", str(cfg_path), "up", "--no-serve"])
            self.assertEqual(rc, 0)
            self.assertTrue(any(c[:2] == ["docker", "build"] for c in calls), f"Expected docker build call, got: {calls}")

    def test_v040_docs_field_notes_security_rows_and_no_brittle_ms_locks(self) -> None:
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        field_notes = (REPO_ROOT / "docs" / "FIELD_NOTES.md").read_text(encoding="utf-8")
        security = (REPO_ROOT / "docs" / "SECURITY_MODEL.md").read_text(encoding="utf-8")

        self.assertIn("docs/FIELD_NOTES.md", readme)
        self.assertIn("profile_dirs", readme)
        self.assertIn("[ssh]", readme)
        self.assertIn("[copilot]", readme)
        self.assertIn("install.sh", readme)
        self.assertIn("install.ps1", readme)
        self.assertIn("foundry up", readme)
        self.assertIn("Peer-Flat", readme)
        self.assertIn("Single-Vendor", readme)
        self.assertNotIn("27.444s", readme)

        self.assertIn("Peer-Flat", field_notes)
        self.assertIn("Leader", field_notes)
        self.assertIn("Single-Vendor", field_notes)

        self.assertIn("Web HUD Control Plane", security)
        self.assertIn("Command Advisor", security)
        self.assertIn("127.0.0.1", security)
        self.assertIn("read-only", security.lower())

        hygiene = scan_secret_hygiene(REPO_ROOT, check_private_ips=True)
        self.assertTrue(hygiene["clean"], f"Repo secret/private-IP hygiene failed: {hygiene}")


if __name__ == "__main__":
    unittest.main()

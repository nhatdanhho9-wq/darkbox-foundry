"""Cross-platform and Windows 11 safety checks (no Windows host required)."""
from __future__ import annotations

import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from darkbox_foundry import adapters, capabilities, preview
from darkbox_foundry.ssh_backend import validate_remote_posix_path


class TestWindowsCompat(unittest.TestCase):
    def test_copy_tree_for_scratch_works_without_os_geteuid(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            src = root / "src"
            dst = root / "dst"
            src.mkdir()
            (src / "app.py").write_text("print('ok')\n", encoding="utf-8")
            (src / ".git").mkdir()
            (src / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")

            # Simulate Windows where os.geteuid does not exist.
            with patch.object(adapters, "os", wraps=os) as fake_os:
                del fake_os.geteuid
                adapters._copy_tree_for_scratch(src, dst)

            self.assertTrue((dst / "app.py").is_file())
            self.assertFalse((dst / ".git").exists())

    def test_preview_stop_windows_branch_invokes_taskkill_and_ignores_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td)
            mgr = preview.Preview(ws, ["python", "app.py"])
            fake_proc = MagicMock()
            fake_proc.pid = 4242
            fake_proc.poll.side_effect = [None, 0]
            fake_proc.wait.side_effect = subprocess.TimeoutExpired(cmd="python", timeout=3)
            mgr.process = fake_proc

            with (
                patch.object(preview.os, "name", "nt"),
                patch.object(preview.subprocess, "run") as run_mock,
            ):
                mgr.stop()

            run_mock.assert_called_once_with(
                ["taskkill", "/PID", "4242", "/T", "/F"],
                capture_output=True,
                timeout=3,
            )
            self.assertIsNone(mgr.process)

    def test_preview_stop_posix_tolerates_permission_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td)
            mgr = preview.Preview(ws, ["python3", "app.py"])
            fake_proc = MagicMock()
            fake_proc.pid = 999999
            mgr.process = fake_proc

            with (
                patch.object(preview.os, "name", "posix"),
                patch.object(preview.os, "killpg", side_effect=PermissionError("denied"), create=True),
            ):
                mgr.stop()

            self.assertIsNone(mgr.process)
            fake_proc.wait.assert_called_once_with(timeout=3)

    def test_windows_drive_paths_normalized_for_mounts_and_rejected_as_remote_posix(self) -> None:
        self.assertEqual(
            capabilities.normalize_mount_spec(r"C:\Users\dev\fixtures:/fixtures:ro"),
            r"C:\Users\dev\fixtures:/fixtures:ro",
        )
        with self.assertRaises(ValueError):
            validate_remote_posix_path(r"C:\Users\dev\workspace", field_name="remote_workspace")
        self.assertEqual(
            validate_remote_posix_path("/tmp/foundry-remote-ws", field_name="remote_workspace"),
            "/tmp/foundry-remote-ws",
        )

    def test_run_agent_local_resolves_windows_cmd_shim(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            prof = root / "prof"
            ws.mkdir()
            prof.mkdir()
            spec = adapters.AgentSpec("Command Advisor", "codex", str(prof))
            captured: dict[str, object] = {}

            fake_proc = MagicMock()
            fake_proc.returncode = 0
            fake_proc.communicate.return_value = ("Windows Command Advisor OK", "")

            def fake_popen(cmd, **kwargs):
                captured["cmd"] = list(cmd)
                captured["start_new_session"] = kwargs.get("start_new_session")
                return fake_proc

            with (
                patch.object(adapters, "os", wraps=os) as fake_os,
                patch.object(adapters.shutil, "which", return_value=r"C:\Users\dev\npm\codex.cmd"),
                patch.object(adapters.subprocess, "Popen", side_effect=fake_popen),
            ):
                fake_os.name = "nt"
                res = adapters.run_agent_local(spec, "Check status", ws, read_only=True, judge_backend="host")

            self.assertTrue(res.ok)
            self.assertEqual(res.stdout, "Windows Command Advisor OK")
            self.assertEqual(captured["cmd"][0], r"C:\Users\dev\npm\codex.cmd")
            self.assertIsNone(captured["start_new_session"])

    def test_launcher_scripts_carry_v041_header(self) -> None:
        repo = pathlib.Path(__file__).resolve().parent.parent
        for fname in ("start.sh", "start.bat"):
            txt = (repo / fname).read_text(encoding="utf-8")
            self.assertIn("v0.4.4", txt, f"{fname} should carry v0.4.4 header")


if __name__ == "__main__":
    unittest.main()

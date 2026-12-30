"""Own a trusted local preview process for the lifetime of a standalone HUD."""
import os
import signal
import subprocess
import time


class Preview:
    """The HUD serializes lifecycle calls with its project lock."""

    def __init__(self, workspace, command):
        if command is not None and (
            not isinstance(command, (list, tuple)) or not command
            or any(not isinstance(arg, str) or "\0" in arg for arg in command)
            or not command[0].strip()
        ):
            raise ValueError("preview_cmd must be a nonempty argument array")
        self.workspace = workspace
        self.command = command
        self.process = None
        self.error = ""

    def start(self):
        if not self.command or not self.workspace.is_dir():
            return
        self.stop()
        options = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
                   if os.name == "nt" else {"start_new_session": True})
        try:
            self.process = subprocess.Popen(
                self.command, cwd=self.workspace, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
        except OSError as exc:
            self.error = f"Could not start preview_cmd ({type(exc).__name__})."

    def running(self):
        if self.process is None:
            return False
        rc = self.process.poll()
        if rc is not None:
            self.error = f"preview_cmd exited with code {rc}. Check the command and port."
            return False
        return True

    def stop(self):
        process, self.process = self.process, None
        self.error = ""
        if process is None:
            return
        if os.name == "nt":
            if process.poll() is None:
                try:
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                   capture_output=True, timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    pass
                if process.poll() is None:
                    process.kill()
        else:
            try:
                os.killpg(process.pid, signal.SIGTERM)
                deadline = time.monotonic() + 1
                while time.monotonic() < deadline:
                    process.poll()
                    os.killpg(process.pid, 0)
                    time.sleep(.02)
                os.killpg(process.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            pass

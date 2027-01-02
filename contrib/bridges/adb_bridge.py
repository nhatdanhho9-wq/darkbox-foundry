#!/usr/bin/env python3
"""1-Command Single-Device ADB HTTP Bridge for DarkBox Foundry (Zero external dependencies).

Safely exposes EXACTLY ONE chosen Android device, emulator (LDPlayer / BlueStacks / Android Studio),
or Redroid container over a Bearer-authenticated HTTP bridge so DarkBox Foundry (Local, Docker via
host.docker.internal, or remote SSH/KVM over LAN) can install APKs, capture screenshots, and run
safe dev shell commands without EVER touching any other connected Android device.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import pathlib
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import List, Optional, Tuple

ALLOWED_SUBCOMMANDS = frozenset({
    "get-state",
    "shell",
    "install",
    "uninstall",
    "logcat",
    "forward",
    "reverse",
    "push",
    "pull",
})
BLOCKED_SHELL_FRAGMENTS = ("rm -rf /", "dd if=", "/system/bin/su", "/sbin/su")
_BLOCKED_SHELL_RE = re.compile(
    r"(?:^|[\s;|&`($])(?:su|reboot|shutdown)\b|(?:^|[\s;|&`($])(?:ba)?sh\s+-c\b",
    re.IGNORECASE,
)


def _check_staging_host_path(raw_path: str, staging_dir: Optional[pathlib.Path]) -> Tuple[bool, str]:
    if staging_dir is None:
        return False, "Host file transfer requires --staging-dir to confine host paths."
    if "\x00" in raw_path:
        return False, "Host path contains NUL byte."
    root = staging_dir.resolve()
    cand = pathlib.Path(raw_path)
    if not cand.is_absolute():
        cand = root / cand
    if cand.is_symlink():
        return False, f"Refusing symlink host path: {raw_path!r}"
    try:
        resolved = cand.resolve()
    except OSError:
        return False, f"Invalid host path: {raw_path!r}"
    try:
        resolved.relative_to(root)
    except ValueError:
        return False, f"Host path must stay inside staging dir ({root}): {raw_path!r}"
    return True, ""


def list_online_devices(adb_bin: str) -> List[Tuple[str, str]]:
    out = subprocess.check_output([adb_bin, "devices", "-l"], text=True, errors="replace", timeout=10)
    devices: List[Tuple[str, str]] = []
    for line in out.splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append((parts[0], " ".join(parts[2:])))
    return devices


def detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("198.51.100.1", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def validate_adb_args(args: List[str], *, staging_dir: Optional[pathlib.Path] = None) -> Tuple[bool, str]:
    if not args or not all(isinstance(a, str) and a.strip() for a in args):
        return False, "Field 'args' must be a non-empty list of strings."
    sub = args[0].strip()
    if sub not in ALLOWED_SUBCOMMANDS:
        return False, f"Subcommand '{sub}' is not in allowlist: {', '.join(sorted(ALLOWED_SUBCOMMANDS))}."
    # Device targeting flags (-s/-d/-e/-H/-P) are only valid before the subcommand; since args[0] is locked to
    # ALLOWED_SUBCOMMANDS and we prepend `-s <serial>`, additionally reject explicit `-s`/`-H`/`-P` override attempts.
    if any(a in ("-s", "-H", "-P") for a in args[1:]) and sub != "shell":
        return False, "Device targeting flags are locked by the bridge."
    if sub == "logcat" and "-d" not in args[1:]:
        return False, "logcat requires '-d' (dump mode) to prevent hanging streams."
    if sub in ("install", "push", "pull"):
        positional = [a for a in args[1:] if not a.startswith("-")]
        if sub == "install":
            if not positional:
                return False, "install requires a local APK path inside staging_dir."
            host_paths = positional
        elif sub == "push":
            if len(positional) < 2:
                return False, "push requires <local_in_staging> <remote>."
            host_paths = positional[:-1]
        else:  # pull
            if len(positional) < 2:
                return False, "pull requires explicit <remote> <local_in_staging>."
            host_paths = [positional[-1]]
        for hp in host_paths:
            ok, err = _check_staging_host_path(hp, staging_dir)
            if not ok:
                return False, err
    joined = " ".join(args)
    joined_low = joined.lower()
    for bad in BLOCKED_SHELL_FRAGMENTS:
        if bad in joined_low:
            return False, f"Blocked dangerous fragment: {bad!r}"
    if sub == "shell" and _BLOCKED_SHELL_RE.search(joined):
        return False, "Blocked privileged or nested-shell command."
    return True, ""


def build_handler(adb_bin: str, serial: str, token: str, *, staging_dir: Optional[pathlib.Path] = None):
    class AdbBridgeHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            return

        def _send_json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _check_auth(self) -> bool:
            auth = self.headers.get("Authorization") or ""
            return auth.startswith("Bearer ") and hmac.compare_digest(auth[7:], token)

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0].rstrip("/") or "/"
            if path in ("/", "/health"):
                try:
                    st = subprocess.run(
                        [adb_bin, "-s", serial, "get-state"],
                        capture_output=True, text=True, timeout=6,
                    )
                    online = st.returncode == 0 and st.stdout.strip() == "device"
                    self._send_json(200 if online else 503, {
                        "ok": online,
                        "bridge": "darkbox-single-adb",
                        "serial": serial,
                        "state": st.stdout.strip() or st.stderr.strip(),
                    })
                except (OSError, subprocess.SubprocessError) as exc:
                    self._send_json(503, {"ok": False, "serial": serial, "error": str(exc)})
                return

            if path == "/screenshot":
                if not self._check_auth():
                    self._send_json(401, {"ok": False, "error": "Missing or invalid Bearer token."})
                    return
                try:
                    proc = subprocess.run(
                        [adb_bin, "-s", serial, "exec-out", "screencap", "-p"],
                        capture_output=True, timeout=15,
                    )
                    if proc.returncode != 0 or not proc.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
                        self._send_json(502, {"ok": False, "error": "Failed to capture PNG screenshot from device."})
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(proc.stdout)))
                    self.end_headers()
                    self.wfile.write(proc.stdout)
                except (OSError, subprocess.SubprocessError) as exc:
                    self._send_json(502, {"ok": False, "error": str(exc)})
                return

            self._send_json(404, {"ok": False, "error": "Use GET /health, GET /screenshot, or POST /adb."})

        def do_POST(self) -> None:
            path = self.path.split("?", 1)[0].rstrip("/") or "/"
            if path != "/adb":
                self._send_json(404, {"ok": False, "error": "Use POST /adb."})
                return
            if not self._check_auth():
                self._send_json(401, {"ok": False, "error": "Missing or invalid Bearer token."})
                return
            try:
                length = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                self._send_json(400, {"ok": False, "error": "Invalid Content-Length."})
                return
            if length <= 0 or length > 65536:
                self._send_json(400, {"ok": False, "error": "Request body must be 1..65536 bytes."})
                return
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                self._send_json(400, {"ok": False, "error": "Invalid JSON body."})
                return
            args = body.get("args")
            if not isinstance(args, list):
                self._send_json(400, {"ok": False, "error": "Field 'args' must be a list."})
                return
            ok, err = validate_adb_args(args, staging_dir=staging_dir)
            if not ok:
                self._send_json(400, {"ok": False, "error": err})
                return
            raw_timeout = body.get("timeout", 30)
            if isinstance(raw_timeout, bool):
                self._send_json(400, {"ok": False, "error": "Field 'timeout' must be an integer (5..180)."})
                return
            try:
                timeout = max(5, min(180, int(raw_timeout if raw_timeout is not None else 30)))
            except (TypeError, ValueError):
                self._send_json(400, {"ok": False, "error": "Field 'timeout' must be an integer (5..180)."})
                return
            run_cwd = str(staging_dir) if staging_dir is not None else None
            try:
                proc = subprocess.run(
                    [adb_bin, "-s", serial, *args],
                    cwd=run_cwd,
                    capture_output=True, text=True, errors="replace", timeout=timeout,
                )
                self._send_json(200, {
                    "ok": proc.returncode == 0,
                    "serial": serial,
                    "exit_code": proc.returncode,
                    "stdout": proc.stdout[-32768:],
                    "stderr": proc.stderr[-16384:],
                })
            except subprocess.TimeoutExpired:
                self._send_json(408, {"ok": False, "serial": serial, "timeout": True, "error": f"Timed out after {timeout}s"})
            except OSError as exc:
                self._send_json(500, {"ok": False, "serial": serial, "error": str(exc)})

    return AdbBridgeHandler


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DarkBox Foundry Single-Device ADB HTTP Bridge")
    parser.add_argument("--serial", default="", help="Exact ADB device serial to lock (prompts interactively if omitted)")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (use 0.0.0.0 for LAN/KVM access)")
    parser.add_argument("--port", type=int, default=8927, help="HTTP listen port (default: 8927)")
    parser.add_argument("--token", default="", help="Optional fixed Bearer token (random if omitted)")
    parser.add_argument(
        "--staging-dir",
        default=str(pathlib.Path(tempfile.gettempdir()) / "darkbox-adb-staging"),
        help="Host directory confining push/pull/install file transfers",
    )
    args = parser.parse_args(argv)
    staging_dir = pathlib.Path(args.staging_dir).expanduser().resolve()
    staging_dir.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        os.chmod(staging_dir, 0o700)

    adb_bin = shutil.which("adb")
    if not adb_bin:
        print("[ERROR] 'adb' not found on PATH. Install Android Platform Tools first.", file=sys.stderr)
        return 2

    devices = list_online_devices(adb_bin)
    serial = args.serial.strip()
    if not serial:
        if not devices:
            print("[ERROR] No authorized Android devices online (`adb devices` returned 0).", file=sys.stderr)
            return 1
        if len(devices) == 1:
            serial = devices[0][0]
            print(f"Auto-selected the only online device: {serial} ({devices[0][1]})")
        else:
            print("Online Android devices (pick EXACTLY ONE to expose):")
            for idx, (ser, info) in enumerate(devices, 1):
                print(f"  [{idx}] {ser}  {info}")
            choice = input("Enter number (1..N): ").strip()
            if not choice.isdigit() or not (1 <= int(choice) <= len(devices)):
                print("Aborted: invalid selection.", file=sys.stderr)
                return 1
            serial = devices[int(choice) - 1][0]

    token = args.token.strip() or secrets.token_urlsafe(24)
    lan_ip = detect_lan_ip()
    health_url = f"http://{lan_ip if args.host == '0.0.0.0' else args.host}:{args.port}/health"

    server = ThreadingHTTPServer((args.host, args.port), build_handler(adb_bin, serial, token, staging_dir=staging_dir))
    print("\n=================================================================")
    print(" DarkBox Foundry — Single-Device ADB Bridge READY")
    print("=================================================================")
    print(f" Locked Serial : {serial} (all other Android devices blocked)")
    print(f" Staging Dir   : {staging_dir} (push/pull/install confined here)")
    print(f" Listen        : http://{args.host}:{args.port}")
    print(f" Bearer Token  : {token}")
    print("\n Paste into DarkBox Web HUD -> '+ Attach Tool / Device' (+ Gan cong cu):")
    print("   Name       : android-adb-bridge")
    print("   Kind       : device")
    print(f"   Endpoint   : {health_url}")
    print(f"   Usage hint : GET /screenshot (PNG) or POST /adb with Bearer token & JSON {{\"args\":[\"shell\",\"getprop\",\"ro.build.version.release\"]}}. Docker URL: http://host.docker.internal:{args.port}")
    print("=================================================================\n", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

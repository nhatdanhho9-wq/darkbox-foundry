"""Unit tests for configurable Layer 1 verify_timeout_sec, ACTION_NEEDED dedup, and 1-command bridge kits."""
from __future__ import annotations

import importlib.util
import pathlib
import sys
import tempfile
import unittest

from darkbox_foundry.judge import (
    DEFAULT_VERIFY_TIMEOUT_SEC,
    normalize_verify_timeout,
    run_hybrid_judge,
)
from darkbox_foundry.mcp_server import LIMITS, validate_patch
from darkbox_foundry.web import _dedupe_action_needed

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]


class VerifyTimeoutActionDedupAndBridgesTests(unittest.TestCase):
    def test_verify_timeout_defaults_and_clamping(self) -> None:
        self.assertEqual(DEFAULT_VERIFY_TIMEOUT_SEC, 300)
        self.assertEqual(normalize_verify_timeout(None), 300)
        self.assertEqual(normalize_verify_timeout(True), 300)
        self.assertEqual(normalize_verify_timeout("bad"), 300)
        self.assertEqual(normalize_verify_timeout(15), 60)
        self.assertEqual(normalize_verify_timeout(600), 600)
        self.assertEqual(normalize_verify_timeout(99999), 1800)
        self.assertEqual(LIMITS["verify_timeout_sec"], (60, 1800))
        self.assertIsNone(validate_patch({"verify_timeout_sec": 600}))
        with self.assertRaises(ValueError):
            validate_patch({"verify_timeout_sec": 10})
        with self.assertRaises(ValueError):
            validate_patch({"verify_timeout_sec": 5000})

    def test_run_hybrid_judge_forwards_verify_timeout_sec(self) -> None:
        from unittest.mock import patch
        from darkbox_foundry import judge

        seen = []
        orig = judge.run_layer1_checks

        def spy(*args, **kwargs):
            seen.append(kwargs.get("timeout_sec"))
            return orig(*args, **kwargs)

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            (ws / "README.md").write_text("# Demo\n", encoding="utf-8")
            with patch.object(judge, "run_layer1_checks", side_effect=spy):
                run_hybrid_judge(
                    ws, ops, [],
                    verify_cmd=[sys.executable, "-c", "print('ok')"],
                    verify_timeout_sec=750,
                    backend="local", judge_backend="host",
                )
        self.assertEqual(seen, [750])

    def test_dedupe_action_needed_collapses_near_duplicates_and_keeps_distinct(self) -> None:
        raw = [
            "Cần Zone 2 chấm lại. Xác minh Windows gốc và dịch vụ ngoài cần máy Windows.",
            "Cần máy Windows có winget để kiểm thử gốc. Đăng nhập nhà cung cấp thật và đánh giá Hội đồng độc lập vẫn chờ. Chưa phát hành.",
            "Cần máy Windows có winget, máy macOS, tài khoản thử nhà cung cấp và Hội đồng Zone 2. Chưa phát hành.",
            "Cần máy Windows có winget, máy macOS, tài khoản thử nhà cung cấp và Hội đồng Zone 2 độc lập. Chưa phát hành.",
            "máy Windows có winget, máy macOS, đăng nhập nhà cung cấp thật, Hội đồng Zone 2 độc lập.",
            "android-adb-bridge chưa kết nối",
        ]
        deduped = _dedupe_action_needed(raw, limit=8)
        self.assertLessEqual(len(deduped), 3, deduped)
        self.assertTrue(any("×" in item for item in deduped), deduped)
        self.assertIn("android-adb-bridge chưa kết nối", deduped)

    def test_adb_bridge_validation_and_bridge_files_exist(self) -> None:
        for rel in (
            "contrib/bridges/win_sandbox_bridge.ps1",
            "contrib/bridges/adb_bridge.py",
            "contrib/bridges/adb_bridge.sh",
            "contrib/bridges/adb_bridge.ps1",
            "docs/CONNECT_DEVICES_GUIDE.md",
        ):
            self.assertTrue((REPO_ROOT / rel).is_file(), f"Missing {rel}")

        spec = importlib.util.spec_from_file_location("adb_bridge", REPO_ROOT / "contrib/bridges/adb_bridge.py")
        mod = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(mod)

        self.assertEqual(mod.validate_adb_args(["shell", "getprop", "ro.build.version.release"]), (True, ""))
        self.assertEqual(mod.validate_adb_args(["logcat", "-d", "-t", "50"]), (True, ""))
        self.assertFalse(mod.validate_adb_args(["logcat"])[0])
        self.assertFalse(mod.validate_adb_args(["reboot"])[0])
        self.assertFalse(mod.validate_adb_args(["-s", "other", "shell", "id"])[0])
        self.assertFalse(mod.validate_adb_args(["shell", "su -c id"])[0])
        self.assertFalse(mod.validate_adb_args(["shell", "su\nid"])[0])
        self.assertFalse(mod.validate_adb_args(["shell", "sh -c id"])[0])
        self.assertFalse(mod.validate_adb_args(["shell", "/system/bin/su"])[0])

        with tempfile.TemporaryDirectory() as td:
            staging = pathlib.Path(td).resolve()
            apk = staging / "app.apk"
            apk.write_bytes(b"PK")
            self.assertEqual(mod.validate_adb_args(["install", "-r", str(apk)], staging_dir=staging), (True, ""))
            self.assertEqual(mod.validate_adb_args(["push", "app.apk", "/data/local/tmp/app.apk"], staging_dir=staging), (True, ""))
            self.assertEqual(mod.validate_adb_args(["pull", "/sdcard/a.txt", "a.txt"], staging_dir=staging), (True, ""))
            self.assertFalse(mod.validate_adb_args(["install", "../escape.apk"], staging_dir=staging)[0])
            self.assertFalse(mod.validate_adb_args(["push", "/etc/passwd", "/sdcard/p"], staging_dir=staging)[0])
            self.assertFalse(mod.validate_adb_args(["pull", "/sdcard/a.txt"], staging_dir=staging)[0])
            self.assertFalse(mod.validate_adb_args(["pull", "/sdcard/a.txt", "../outside.txt"], staging_dir=staging)[0])

            import json
            import threading
            import urllib.error
            import urllib.request
            from http.server import ThreadingHTTPServer

            srv = ThreadingHTTPServer(("127.0.0.1", 0), mod.build_handler("adb", "SER1", "tok123", staging_dir=staging))
            th = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
            th.start()
            try:
                for bad_timeout in ("not-a-number", True):
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{srv.server_port}/adb",
                        data=json.dumps({"args": ["get-state"], "timeout": bad_timeout}).encode("utf-8"),
                        headers={"Authorization": "Bearer tok123", "Content-Type": "application/json"},
                        method="POST",
                    )
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(req, timeout=5)
                    self.assertEqual(ctx.exception.code, 400)
            finally:
                srv.shutdown()
                srv.server_close()

        ps_src = (REPO_ROOT / "contrib/bridges/win_sandbox_bridge.ps1").read_text(encoding="utf-8")
        self.assertIn("Test-FixedTimeEquals", ps_src)
        self.assertNotIn('$auth -ne "Bearer $Token"', ps_src)
        self.assertIn("TRUST BOUNDARY:", ps_src)


    def test_hud_completion_toasts_and_failed_worker_badge(self) -> None:
        from darkbox_foundry.hud import HUD_HTML

        for marker in (
            "#agents .failed .role-state",
            "r.status==='failed'",
            "'FAILED':'LỖI'",
            "prevRunningState===true&&!d.running",
            "if(ab.running)",
            "Council review finished (${sc}).",
            "Hội đồng đã chấm xong ($1).",
            "Council review finished",
            "Command Advisor updated the recommended plan.",
            "Hội đồng đã chấm xong ($1) — Cố Vấn đang tổng hợp đề xuất mới…",
            "Cố Vấn Điều Hành đã cập nhật đề xuất mới.",
        ):
            self.assertIn(marker, HUD_HTML, f"Missing HUD UX marker: {marker!r}")

    def test_builder_round_timeout_default_1800_and_ssh_keepalive(self) -> None:
        import tomllib
        from darkbox_foundry.sandbox import DEFAULT_ROUND_TIMEOUT_SEC
        from darkbox_foundry.ssh_backend import SSHConfig, build_ssh_argv

        self.assertEqual(DEFAULT_ROUND_TIMEOUT_SEC, 1800)
        example = tomllib.loads((REPO_ROOT / "foundry.example.toml").read_text(encoding="utf-8"))
        self.assertEqual(example["foundry"]["round_timeout_sec"], 1800)
        argv = build_ssh_argv(SSHConfig(host="198.51.100.20", user="foundry"), "true")
        self.assertIn("ServerAliveCountMax=6", argv)

if __name__ == "__main__":
    unittest.main()

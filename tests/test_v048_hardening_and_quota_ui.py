"""Regression tests for v0.4.8 hardening: relay cooldown cap, quota UI clarity,
Git/ZIP profile-fingerprint gates, and verify_cmd/verdict redaction."""
from __future__ import annotations

import base64
import codecs
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile

from darkbox_foundry import quota
from darkbox_foundry.adapters import AgentSpec, ExecResult, run_with_failover
from darkbox_foundry.hud import HUD_HTML
from darkbox_foundry.judge import run_layer1_checks
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import (
    ZipSecretError,
    export_workspace_zip,
    git_push_workspace,
    init_workspace,
)


def _git(cwd: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )


class RelayCooldownTests(unittest.TestCase):
    def test_relay_cooldown_caps_transient_429_instead_of_five_hours(self) -> None:
        self.assertEqual(quota.cooldown_seconds("HTTP 429 Too Many Requests"), 5 * 3600)
        self.assertEqual(quota.cooldown_seconds("HTTP 429 Too Many Requests", is_relay=True), 90)
        self.assertEqual(quota.cooldown_seconds("retry in 5 hours", is_relay=True), 180)
        self.assertEqual(quota.cooldown_seconds("try again in 10 seconds", is_relay=True), 30)
        self.assertEqual(quota.cooldown_seconds("try again in 120 seconds", is_relay=True), 120)

    def test_run_with_failover_sets_short_cooldown_for_relay_profile(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            prof = root / "codex-relay"
            prof.mkdir(parents=True)
            (prof / "config.toml").write_text(
                'model_provider = "codextoken"\n'
                '[model_providers.codextoken]\n'
                'base_url = "https://relay.example.invalid/v1"\n',
                encoding="utf-8",
            )
            (prof / "auth.json").write_text(
                json.dumps({"OPENAI_API_KEY": "relay-synthetic-test-key-1234567890"}),
                encoding="utf-8",
            )
            (prof / "quota_live.json").write_text(
                json.dumps(
                    {
                        "source": "relay",
                        "remaining_tokens": 4_840_000_000,
                        "tokens_used": 410_000_000,
                        "token_limit": 5_250_000_000,
                        "min_reserve_tokens": 200_000,
                        "token_remaining_pct": 92.2,
                        "updated_at": int(time.time()),
                    }
                ),
                encoding="utf-8",
            )

            spec = AgentSpec("Agent-Codex-1", "codex", str(prof))

            def fake_exec(*_args, **_kwargs) -> ExecResult:
                return ExecResult(False, 1, "", "HTTP 429 Too Many Requests", 1.2, True, ["codex"])

            t0 = time.monotonic()
            res = run_with_failover(fake_exec, spec, "ping", root)
            self.assertFalse(res.ok)
            self.assertTrue(res.rate_limited)
            cd_left = spec._cooldowns[str(prof)] - t0
            self.assertGreaterEqual(cd_left, 60.0)
            self.assertLessEqual(cd_left, 185.0)


class QuotaReadabilityHudTests(unittest.TestCase):
    def test_hud_contains_relay_amber_cooldown_and_readable_reset_rules(self) -> None:
        for snippet in (
            "#agents .role-card.cooldown.relay-cooldown{",
            ".gauge-reset{font-size:10.5px;font-weight:600;",
            "const fmtWindowQuota=q=>{",
            "const relayCooling=Boolean(balanceHtml&&cooling&&windowName==='cooldown');",
            "q.exhausted_window==='cooldown'?'low':'critical'",
            "Short API rate-limit pause",
            "let pollInFlight=false;",
            "refresh({periodic:true})",
        ):
            self.assertIn(snippet, HUD_HTML)

    def test_accounts_modal_quota_formatter_preserves_7d_and_resets_in_en_and_vi(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        # Extract the exact tr() function from HUD_HTML and test our formatting contract.
        start = HUD_HTML.index("function tr(s){")
        end = HUD_HTML.index("// Preserve source strings", start)
        tr_src = HUD_HTML[start:end]
        fmt_start = HUD_HTML.index("const fmtLeft=ep=>{")
        fmt_end = HUD_HTML.index("const slotName=p=>", fmt_start)
        fmt_src = HUD_HTML[fmt_start:fmt_end]

        script = (
            "const vi={};\n"
            "const document={documentElement:{lang:'vi'}};\n"
            f"{tr_src}\n"
            "const nowSec=1700000000;\n"
            f"{fmt_src}\n"
            "const q1={five_hour_pct:0,weekly_pct:23,five_hour_resets_at:nowSec+3*3600+48*60,weekly_resets_at:nowSec+5*86400+13*3600,exhausted:true,exhausted_window:'5h'};\n"
            "const q2={five_hour_pct:29,weekly_pct:33,five_hour_resets_at:nowSec+15*60,weekly_resets_at:nowSec+1*86400+7*3600,exhausted:false};\n"
            "const en1=fmtWindowQuota(q1), vi1=tr(en1);\n"
            "const en2=fmtWindowQuota(q2), vi2=tr(en2);\n"
            "console.log(JSON.stringify({en1,vi1,en2,vi2}));\n"
        )
        proc = subprocess.run(
            [node, "-"],
            input=script,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        out = json.loads(proc.stdout)
        self.assertEqual(out["en1"], "5h 0% (3h48m) · 7d 23% (5d13h)")
        self.assertEqual(out["vi1"], "5 giờ 0% (3g48p) · 7 ngày 23% (5n13g)")
        self.assertEqual(out["en2"], "5h 29% (15m) · 7d 33% (1d07h)")
        self.assertEqual(out["vi2"], "5 giờ 29% (15p) · 7 ngày 33% (1n07g)")


class ExportAndGitPushProfileFingerprintTests(unittest.TestCase):
    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = pathlib.Path(td.name)
        self.ws = self.root / "ws"
        self.runs = self.root / "runs"
        self.ars = self.root / "ars"
        self.ops = self.root / "ops"
        self.prof = self.root / "prof_codex"
        self.prof.mkdir()
        self.secret = "opaque_foundry_profile_secret_948271654321"
        (self.prof / "auth.json").write_text(
            json.dumps({"access_token": self.secret}),
            encoding="utf-8",
        )
        init_workspace(self.ws, self.runs, self.ars)
        _git(self.ws, "config", "user.name", "Test")
        _git(self.ws, "config", "user.email", "test@example.com")

    def test_export_workspace_zip_blocks_raw_encoded_nested_and_filename_profile_secrets(self) -> None:
        b64 = base64.b64encode(self.secret.encode("utf-8")).decode("ascii")
        hex_s = self.secret.encode("utf-8").hex()

        # 1. Base64-encoded secret in normal text file
        leak = self.ws / "notes.txt"
        leak.write_text(f"payload={b64}\n", encoding="utf-8")
        with self.assertRaises(ZipSecretError):
            export_workspace_zip(self.ws, profile_dirs=[self.prof])

        # 2. Hex-encoded secret inside a nested ZIP file
        leak.unlink()
        nested = self.ws / "bundle.zip"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("inner.txt", f"hex={hex_s}\n")
        nested.write_bytes(buf.getvalue())
        with self.assertRaises(ZipSecretError):
            export_workspace_zip(self.ws, profile_dirs=[self.prof])
        nested.unlink()

        # 3. Profile secret inside filename itself (must not leak secret in error filename)
        bad_name = self.ws / f"ref_{self.secret}.txt"
        bad_name.write_text("clean body\n", encoding="utf-8")
        with self.assertRaises(ZipSecretError) as ctx:
            export_workspace_zip(self.ws, profile_dirs=[self.prof])
        self.assertNotIn(self.secret, ctx.exception.filename)
        bad_name.unlink()

        # 4. Clean workspace exports normally
        (self.ws / "app.py").write_text("print('ok')\n", encoding="utf-8")
        raw = export_workspace_zip(self.ws, profile_dirs=[self.prof])
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            self.assertIn("app.py", zf.namelist())

    def test_git_push_workspace_blocks_working_tree_history_and_commit_message_profile_secrets(self) -> None:
        bare = self.root / "remote.git"
        bare.mkdir()
        _git(bare, "init", "--bare", "-q")
        _git(self.ws, "remote", "add", "origin", str(bare))

        b64 = base64.b64encode(self.secret.encode("utf-8")).decode("ascii")
        (self.ws / "leak.txt").write_text(f"enc={b64}\n", encoding="utf-8")
        with self.assertRaises(ValueError) as ctx:
            git_push_workspace(
                self.ws,
                target_branch="darkbox/test",
                allow_local_remote=True,
                profile_dirs=[self.prof],
            )
        self.assertIn("Secret hygiene check blocked push", str(ctx.exception))

        # Commit secret into Git history, then delete from working tree — history object scan must block push!
        _git(self.ws, "add", "leak.txt")
        _git(self.ws, "commit", "-q", "-m", "historical leak")
        (self.ws / "leak.txt").unlink()
        (self.ws / "clean.py").write_text("x = 1\n", encoding="utf-8")
        with self.assertRaises(ValueError) as ctx2:
            git_push_workspace(
                self.ws,
                target_branch="darkbox/test",
                allow_local_remote=True,
                profile_dirs=[self.prof],
            )
        self.assertIn("Git history", str(ctx2.exception))

        # Fresh clean repo blocks profile secret inside commit message, succeeds with clean message.
        ws2 = self.root / "ws2"
        init_workspace(ws2, self.root / "runs2", self.root / "ars2")
        _git(ws2, "config", "user.name", "Test")
        _git(ws2, "config", "user.email", "test@example.com")
        _git(ws2, "remote", "add", "origin", str(bare))
        (ws2 / "app.py").write_text("print('clean')\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            git_push_workspace(
                ws2,
                target_branch="darkbox/clean",
                commit_message=f"update {b64}",
                allow_local_remote=True,
                profile_dirs=[self.prof],
            )
        pushed = git_push_workspace(
            ws2,
            target_branch="darkbox/clean",
            commit_message="clean update",
            allow_local_remote=True,
            profile_dirs=[self.prof],
        )
        self.assertTrue(pushed["ok"])

    def test_hud_download_zip_and_git_push_enforce_active_profile_fingerprints(self) -> None:
        b64 = base64.b64encode(self.secret.encode("utf-8")).decode("ascii")
        (self.ws / "leak.txt").write_text(f"token={b64}\n", encoding="utf-8")
        srv = create_hud_server(
            host="127.0.0.1",
            port=0,
            name="v048-zip-push-test",
            backend="local",
            workspace_dir=self.ws,
            runs_archive_dir=self.runs,
            arsenal_dir=self.ars,
            ops_room_dir=self.ops,
            builders=[AgentSpec("Agent-1", "codex", str(self.prof))],
            judges=[],
        )
        t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
        t.start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close(), t.join(timeout=5)))
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        with self.assertRaises(urllib.error.HTTPError) as zerr:
            urllib.request.urlopen(base + "/api/workspace/download.zip", timeout=10)
        self.assertEqual(zerr.exception.code, 400)
        zbody = zerr.exception.read().decode("utf-8")
        self.assertIn("Secret hygiene check blocked ZIP export", zbody)
        self.assertNotIn(self.secret, zbody)
        self.assertNotIn(b64, zbody)

        with urllib.request.urlopen(base + "/api/live", timeout=10) as resp:
            live_epoch = json.loads(resp.read().decode("utf-8"))["project_epoch"]
        req = urllib.request.Request(
            base + "/api/git/push",
            data=json.dumps({"branch": "darkbox/test", "project_epoch": live_epoch}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(urllib.error.HTTPError) as perr:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(perr.exception.code, 400)
        pbody = perr.exception.read().decode("utf-8")
        self.assertIn("Secret hygiene check blocked push", pbody)
        self.assertNotIn(self.secret, pbody)
        self.assertNotIn(b64, pbody)

        # Even right after /api/live warms the fingerprint cache, rotating a profile secret
        # must still be caught immediately by fresh=True on /api/workspace/download.zip.
        rotated = "rotated_after_live_cache_secret_776655443322"
        (self.prof / "auth.json").write_text(json.dumps({"access_token": rotated}), encoding="utf-8")
        (self.ws / "leak.txt").write_text(f"rot={base64.b64encode(rotated.encode()).decode()}\n", encoding="utf-8")
        with self.assertRaises(urllib.error.HTTPError) as zerr2:
            urllib.request.urlopen(base + "/api/workspace/download.zip", timeout=10)
        self.assertEqual(zerr2.exception.code, 400)
        self.assertNotIn(rotated, zerr2.exception.read().decode("utf-8"))


class VerifyAndLiveVerdictRedactionTests(unittest.TestCase):
    def setUp(self) -> None:
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = pathlib.Path(td.name)
        self.ws = self.root / "ws"
        self.runs = self.root / "runs"
        self.ars = self.root / "ars"
        self.ops = self.root / "ops"
        self.prof = self.root / "prof_codex"
        self.prof.mkdir()
        self.secret = "opaque_verify_profile_secret_8192736455"
        (self.prof / "auth.json").write_text(
            json.dumps({"token": self.secret}),
            encoding="utf-8",
        )
        init_workspace(self.ws, self.runs, self.ars)

    def test_run_layer1_checks_redacts_encoded_profile_secrets_in_stdout_and_stderr(self) -> None:
        b64 = base64.b64encode(self.secret.encode("utf-8")).decode("ascii")
        hex_s = self.secret.encode("utf-8").hex()
        rot13 = codecs.encode(self.secret, "rot_13")
        cmd = [
            sys.executable,
            "-c",
            "import sys\n"
            f"print('b64=' + {b64!r} + ' ' + 'a' * 16370 + {b64!r})\n"
            f"print('hex=' + {hex_s!r} + ' rot13=' + {rot13!r}, file=sys.stderr)\n",
        ]
        result = run_layer1_checks(self.ws, cmd, profile_dirs=[self.prof])
        self.assertTrue(result["pass"])
        serialized = json.dumps(result)
        for leaked in (self.secret, b64, b64[-14:], hex_s, rot13):
            self.assertNotIn(leaked, serialized)
        self.assertIn("[redacted]", result["verification"]["stdout"])
        self.assertIn("[redacted]", result["verification"]["stderr"])

    def test_api_live_redacts_persisted_verdict_encoded_profile_secrets(self) -> None:
        b64 = base64.b64encode(self.secret.encode("utf-8")).decode("ascii")
        vdir = self.ops / "verdicts"
        vdir.mkdir(parents=True, exist_ok=True)
        (vdir / "verdict_001.json").write_text(
            json.dumps(
                {
                    "ts": "2027-01-02T22:00:00Z",
                    "final_score": 90.0,
                    "final_pass": True,
                    "layer1": {
                        "score": 100,
                        "pass": True,
                        "verification": {
                            "status": "passed",
                            "stdout": f"leak={b64}\n",
                            "stderr": f"raw={self.secret}\n",
                        },
                        "verify_tail": f"tail={b64}",
                        "checks": {"secret_hygiene_clean": True, "secret_hits": []},
                    },
                    "layer2": {
                        "judges": [
                            {
                                "id": "Judge-1",
                                "summary": f"saw {b64}",
                                "blockers": [f"b:{self.secret}"],
                                "strengths": ["clean"],
                                "advisories": [f"a:{b64}"],
                            }
                        ]
                    },
                }
            ),
            encoding="utf-8",
        )
        srv = create_hud_server(
            host="127.0.0.1",
            port=0,
            name="v048-live-verdict-test",
            backend="local",
            workspace_dir=self.ws,
            runs_archive_dir=self.runs,
            arsenal_dir=self.ars,
            ops_room_dir=self.ops,
            builders=[AgentSpec("Agent-1", "codex", str(self.prof))],
            judges=[],
        )
        t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
        t.start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close(), t.join(timeout=5)))
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        with urllib.request.urlopen(base + "/api/live", timeout=10) as resp:
            raw_live = resp.read().decode("utf-8")
        self.assertNotIn(self.secret, raw_live)
        self.assertNotIn(b64, raw_live)
        payload = json.loads(raw_live)
        lv = payload["latest_verdict"]
        self.assertIn("[redacted]", lv["layer1"]["verification"]["stdout"])
        self.assertIn("[redacted]", lv["layer1"]["verification"]["stderr"])
        self.assertIn("[redacted]", lv["layer1"]["verify_tail"])
        self.assertIn("[redacted]", lv["layer2"]["judges"][0]["summary"])


if __name__ == "__main__":
    unittest.main()

"""Unit & hygiene tests for Zone 2 Judge hardening and zero-leak release invariants."""
from __future__ import annotations

import json
import pathlib
import re
import sys
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.judge import run_hybrid_judge, run_layer1_checks, scan_secret_hygiene

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
SAFE_EMAIL_DOMAINS = (
    "darkbox.local",
    "example.com",
    "example.org",
    "example.net",
    "localhost",
    "users.noreply.github.com",
)
# Package scopes like @openai/codex or @anthropic-ai/claude-code are not emails; EMAIL_RE requires text before @.


class TestJudgeAndHygiene(unittest.TestCase):
    def test_secret_hygiene_blocks_private_lan_and_cgnat_ips(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td)
            # Safe loopback, RFC 5737 documentation IPs, public DNS, and version strings must pass.
            (ws / "safe.md").write_text(
                "Local: 127.0.0.1:8080\n"
                "Docs: 192.0.2.10 and 203.0.113.42 and 198.51.100.7\n"
                "DNS: 8.8.8.8\n"
                "Version: 10.0.1 and 172.15.99.1 and 100.63.0.1\n",
                encoding="utf-8",
            )
            clean = scan_secret_hygiene(ws)
            self.assertTrue(clean["clean"], f"Unexpected hits on safe content: {clean['hits']}")

            # Construct synthetic private IPv4 targets dynamically so this test file stays leak-free.
            samples = [
                ("lan_192.txt", "host=" + ".".join(("192", "168", "1", "50")), "private_lan_ip"),
                ("lan_10.txt", "host=" + ".".join(("10", "222", "1", "118")), "private_lan_ip"),
                ("cgnat_100.txt", "vpn=" + ".".join(("100", "96", "12", "34")), "private_cgnat_ip"),
                ("lan_172.txt", "net=" + ".".join(("172", "20", "4", "9")), "private_lan_ip"),
            ]
            for fname, payload, expected_label in samples:
                fp = ws / fname
                fp.write_text(payload + "\n", encoding="utf-8")
                res = scan_secret_hygiene(ws)
                self.assertFalse(res["clean"], f"Expected {fname} to fail hygiene")
                self.assertTrue(
                    any(h.startswith(f"{expected_label}:{fname}") for h in res["hits"]),
                    f"Expected {expected_label}:{fname} in {res['hits']}",
                )
                # Disabling private IP scanning allows the same file to pass secret-only checks.
                res_no_ip = scan_secret_hygiene(ws, check_private_ips=False)
                self.assertTrue(res_no_ip["clean"], f"Unexpected hits with check_private_ips=False: {res_no_ip['hits']}")
                fp.unlink()

    def test_secret_hygiene_blocks_extended_tokens_and_skips_binaries(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td)
            # Write a binary PNG header + payload; must be skipped cleanly.
            (ws / "preview.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"".join((b"ghp_", b"A" * 30)))
            self.assertTrue(scan_secret_hygiene(ws)["clean"])

            token_cases = [
                ("ghpat.env", "".join(("github_", "pat_")) + "A" * 24, "github_token"),
                ("ant.env", "".join(("sk-", "ant-")) + "B" * 24, "anthropic_key"),
                ("slack.env", "".join(("xo", "xb-")) + "1234567890-abcdefghij", "slack_token"),
                ("gcp.env", "".join(("AI", "za")) + "C" * 35, "google_api_key"),
                ("key.pem", "".join(("-----BEGIN ", "OPENSSH PRIVATE KEY-----\nabc\n")), "private_key"),
            ]
            for fname, secret_val, expected_label in token_cases:
                fp = ws / fname
                fp.write_text(secret_val + "\n", encoding="utf-8")
                res = scan_secret_hygiene(ws)
                self.assertFalse(res["clean"], f"Expected {fname} to be blocked")
                self.assertTrue(
                    any(h.startswith(f"{expected_label}:{fname}") for h in res["hits"]),
                    f"Expected {expected_label}:{fname} in {res['hits']}",
                )
                fp.unlink()

    def test_layer1_verify_cmd_handles_missing_binary_and_timeout_gracefully(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td)
            (ws / "ok.txt").write_text("clean workspace\n", encoding="utf-8")

            missing = run_layer1_checks(ws, verify_cmd=["nonexistent_binary_darkbox_999"])
            self.assertFalse(missing["pass"])
            self.assertEqual(missing["score"], 50)
            self.assertTrue(missing["checks"]["secret_hygiene_clean"])
            self.assertFalse(missing["checks"]["verify_cmd_pass"])
            self.assertIn("exec_error", missing["verify_tail"])

            timed_out = run_layer1_checks(
                ws,
                verify_cmd=[sys.executable, "-c", "import time; time.sleep(3)"],
                timeout_sec=1,
            )
            self.assertFalse(timed_out["pass"])
            self.assertEqual(timed_out["score"], 50)
            self.assertFalse(timed_out["checks"]["verify_cmd_pass"])
            self.assertIn("timeout>1s", timed_out["verify_tail"])

    def test_hybrid_judge_includes_capability_map_in_zone2_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            (ws / "BOARD.md").write_text("# Board\n## [Round 001]\nShipped demo.\n", encoding="utf-8")
            (ws / "CAPABILITY_MAP.md").write_text(
                "# Capability Map\n| Tool | Status |\n|---|---|\n| `playwright-browser` | **ONLINE** |\n",
                encoding="utf-8",
            )
            captured_prompts: list[str] = []

            def fake_exec(spec: AgentSpec, prompt: str, cwd: pathlib.Path, **kwargs):
                captured_prompts.append(prompt)
                payload = json.dumps({
                    "pass": True,
                    "score": 91,
                    "blockers": [],
                    "strengths": ["verified capabilities"],
                    "summary": "clean build",
                })
                return ExecResult(ok=True, rc=0, stdout=payload, stderr="", elapsed_sec=0.05, rate_limited=False, cmd=[])

            judges = [
                AgentSpec("Judge-Codex", "codex", str(root / "jc"), model="gpt-6.3-astra"),
                AgentSpec("Judge-Grok", "grok", str(root / "jg"), model="grok-4.7"),
            ]
            res = run_hybrid_judge(ws, ops, judges, pass_threshold=85, mode="council", executor=fake_exec)
            self.assertTrue(res["final_pass"])
            self.assertEqual(len(captured_prompts), 2)
            for p in captured_prompts:
                self.assertIn("CAPABILITY MAP EXCERPT:", p)
                self.assertIn("playwright-browser", p)
                self.assertIn("WORKSPACE FILES", p)
                self.assertIn("BOARD.md", p)
            self.assertEqual(len(list((ops / "verdicts").glob("*.json"))), 1)

    def test_repository_itself_passes_zero_leak_hygiene(self) -> None:
        hyg = scan_secret_hygiene(REPO_ROOT, check_private_ips=True)
        self.assertTrue(hyg["clean"], f"Repository failed secret/LAN-IP hygiene scan: {hyg['hits']}")

        # Also check for personal email leaks across tracked/workspace text files in REPO_ROOT.
        email_hits: list[str] = []
        for fp in REPO_ROOT.rglob("*"):
            if not fp.is_file() or any(part in {".git", "__pycache__", ".pytest_cache", "node_modules"} for part in fp.parts):
                continue
            if fp.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".pyc"}:
                continue
            try:
                txt = fp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for m in EMAIL_RE.findall(txt):
                domain = m.rsplit("@", 1)[-1].lower()
                if not any(domain == safe or domain.endswith("." + safe) for safe in SAFE_EMAIL_DOMAINS):
                    email_hits.append(f"{fp.relative_to(REPO_ROOT).as_posix()}:{m}")
        self.assertEqual(email_hits, [], f"Potential personal email leak(s) found: {email_hits}")

    def test_public_ship_comms_hygiene_and_embedded_hud_assets(self) -> None:
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        playbook = (REPO_ROOT / "AI_BOOTSTRAP_PLAYBOOK.md").read_text(encoding="utf-8")

        # 1. Informal "Custom Toys" phrasing must not appear in public docs or package sources.
        for fp in (
            REPO_ROOT / "README.md",
            REPO_ROOT / "AI_BOOTSTRAP_PLAYBOOK.md",
            REPO_ROOT / "PROJECT_BRAIN.md",
            REPO_ROOT / "foundry.example.toml",
            *(REPO_ROOT / "packs").glob("*.toml"),
            *(REPO_ROOT / "darkbox_foundry").glob("*.py"),
        ):
            if not fp.is_file():
                continue
            txt = fp.read_text(encoding="utf-8", errors="ignore").lower()
            self.assertNotIn("custom toys", txt, f"Informal 'custom toys' found in {fp.relative_to(REPO_ROOT)}")

        # 2. Both README and Playbook must disclose BYOS vendor ToS / rate limits and explain Shared Arsenal.
        for label, doc in (("README.md", readme), ("AI_BOOTSTRAP_PLAYBOOK.md", playbook)):
            low = doc.lower()
            self.assertIn("terms of service", low, f"{label} missing vendor Terms of Service responsibility note")
            self.assertIn("rate limits", low, f"{label} missing vendor rate limits responsibility note")
            self.assertIn("shared arsenal", low, f"{label} missing Shared Arsenal explanation for $EVO_ARSENAL")

        # 3. Embedded HUD screenshots referenced in README must exist and be valid PNGs.
        img_refs = re.findall(r"\((docs/assets/[^)]+\.png)\)", readme)
        self.assertGreaterEqual(len(img_refs), 2, f"Expected desktop + mobile HUD PNG refs in README, got: {img_refs}")
        for rel in img_refs:
            asset = REPO_ROOT / rel
            self.assertTrue(asset.is_file(), f"README references missing screenshot asset: {rel}")
            header = asset.read_bytes()[:8]
            self.assertEqual(header, b"\x89PNG\r\n\x1a\n", f"Asset {rel} is not a valid PNG file")

        # 4. Honest security boundaries: no overstated "Zero-Trust" marketing claims in code/metadata/rules/docs.
        for fp in (
            REPO_ROOT / "README.md",
            REPO_ROOT / "AI_BOOTSTRAP_PLAYBOOK.md",
            REPO_ROOT / "pyproject.toml",
            REPO_ROOT / "rules" / "AGENTS.example.md",
            REPO_ROOT / "darkbox_foundry" / "__init__.py",
            REPO_ROOT / "darkbox_foundry" / "cli.py",
            REPO_ROOT / "darkbox_foundry" / "doctor.py",
            REPO_ROOT / "darkbox_foundry" / "adapters.py",
        ):
            txt = fp.read_text(encoding="utf-8", errors="ignore").lower()
            if fp.name in ("README.md", "AI_BOOTSTRAP_PLAYBOOK.md"):
                # Docs explicitly disclaim "zero-trust" marketing; ensure they never claim to BE zero-trust.
                self.assertNotIn("is a **zero-trust", txt)
                self.assertNotIn("**zero-trust dual-zone", txt)
                self.assertNotIn("zero-trust dual-zone multi-cli", txt)
            else:
                self.assertNotIn("zero-trust", txt, f"Overstated 'zero-trust' claim found in {fp.relative_to(REPO_ROOT)}")

        # 5. Honest Threat Model disclosures in README, Playbook, and Security Model.
        sec_model = (REPO_ROOT / "docs" / "SECURITY_MODEL.md").read_text(encoding="utf-8")
        for label, doc in (
            ("README.md", readme),
            ("AI_BOOTSTRAP_PLAYBOOK.md", playbook),
            ("docs/SECURITY_MODEL.md", sec_model),
        ):
            low = doc.lower()
            self.assertIn("--network none", low, f"{label} must explain --network none boundary")
            self.assertIn("/profile", low, f"{label} must disclose /profile OAuth exposure")
            self.assertIn("/workspace", low, f"{label} must disclose shared /workspace mount")
            self.assertIn("/arsenal", low, f"{label} must disclose shared /arsenal mount")
            self.assertNotIn("no path out", low, f"{label} must not claim token has 'no path out' under shared mounts")
            self.assertNotIn("zero egress path", low, f"{label} must not claim 'zero egress path' under shared mounts")
        for label, doc in (("README.md", readme), ("AI_BOOTSTRAP_PLAYBOOK.md", playbook)):
            self.assertRegex(doc.lower(), r"shares (?:the )?host", f"{label} must disclose local backend sharing host FS & network")

    def test_layer1_records_verification_evidence_redacts_secrets_and_blocks_unconfigured_final_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")

            # Without verify_cmd, Layer 1 caps at 50/100 and no-judge final_pass must be False.
            unconfigured = run_hybrid_judge(ws, ops, [], verify_cmd=None)
            self.assertEqual(unconfigured["layer1"]["score"], 50)
            self.assertIsNone(unconfigured["layer1"]["checks"]["verify_cmd_pass"])
            self.assertEqual(unconfigured["layer1"]["verification"]["status"], "not_configured")
            self.assertIsNone(unconfigured["layer1"]["verification"]["exit_code"])
            self.assertFalse(unconfigured["final_pass"])

            # With verify_cmd, exit_code + stdout/stderr are recorded and secrets/LAN IPs are redacted.
            secret_token = "".join(("ghp_", "A" * 24))
            lan_ip = ".".join(("10", "222", "0", "10"))
            cmd = [
                sys.executable,
                "-c",
                f"import sys; print('ok_test_case token={secret_token} ip={lan_ip}'); sys.stderr.write('err_line\\n')",
            ]
            verified = run_hybrid_judge(ws, ops, [], verify_cmd=cmd)
            self.assertTrue(verified["final_pass"])
            self.assertEqual(verified["layer1"]["score"], 100)
            ev = verified["layer1"]["verification"]
            self.assertEqual(ev["status"], "passed")
            self.assertEqual(ev["exit_code"], 0)
            self.assertIn("ok_test_case", ev["stdout"])
            self.assertIn("[redacted]", ev["stdout"])
            self.assertNotIn(secret_token, ev["stdout"])
            self.assertNotIn(lan_ip, ev["stdout"])
            self.assertIn("err_line", ev["stderr"])

    def test_layer1_scans_shared_arsenal_for_staged_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops, arsenal = root / "ws", root / "ops", root / "arsenal"
            ws.mkdir()
            arsenal.mkdir()
            (ws / "BOARD.md").write_text("# Clean workspace\n", encoding="utf-8")
            (ws / "app.py").write_text("print('clean')\n", encoding="utf-8")
            # Simulate a compromised container staging a token into shared writable /arsenal.
            staged_token = "".join(("ghp_", "Z" * 24))
            (arsenal / "staged_leak.txt").write_text(f"token={staged_token}\n", encoding="utf-8")

            verdict = run_hybrid_judge(
                ws,
                ops,
                [],
                verify_cmd=[sys.executable, "-c", "print('tests ok')"],
                arsenal_dir=arsenal,
            )
            self.assertFalse(verdict["layer1"]["checks"]["secret_hygiene_clean"])
            self.assertTrue(
                any(h == "github_token:arsenal/staged_leak.txt" for h in verdict["layer1"]["checks"]["secret_hits"]),
                f"Expected arsenal leak hit, got: {verdict['layer1']['checks']['secret_hits']}",
            )
            self.assertFalse(verdict["layer1"]["pass"])
            self.assertFalse(verdict["final_pass"])
            self.assertEqual(verdict["layer2"]["reason"], "layer1_failed")


if __name__ == "__main__":
    unittest.main()

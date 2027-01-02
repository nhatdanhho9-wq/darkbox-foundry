"""Unit & hygiene tests for Zone 2 Judge hardening and zero-leak release invariants."""
from __future__ import annotations

import base64
import codecs
import contextlib
import gzip
import io
import json
import zipfile
import pathlib
import re
import sys
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec, ExecResult, build_command_and_env
from darkbox_foundry.doctor import generate_auto_config, run_doctor, validate_cli_slots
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


def email_candidates(text):
    for match in EMAIL_RE.finditer(text):
        # The SSH user in a GitHub SCP-style remote is not an email address.
        if match.group() == "git" + "@github.com" and re.match(r":[\w.-]+/[\w.-]+", text[match.end():]):
            continue
        yield match.group()


class TestJudgeAndHygiene(unittest.TestCase):
    def test_ssh_remote_does_not_exempt_adjacent_email_addresses(self):
        user = "git" + "@github.com"
        personal = "person" + "@github.com"
        text = f"{user}:example/pulse.git {user} {personal}:org/repo.git"
        self.assertEqual([user, personal], list(email_candidates(text)))

    def test_hygiene_accepts_current_directory_and_string_paths(self):
        with tempfile.TemporaryDirectory() as td, contextlib.chdir(td):
            self.assertEqual(scan_secret_hygiene(check_private_ips=True), {"clean": True, "hits": []})
            pathlib.Path("demo.log").write_text(".".join(["192", "168", "1", "2"]))
            for result in (scan_secret_hygiene(), scan_secret_hygiene(td)):
                self.assertEqual(result, {"clean": False, "hits": ["private_lan_ip:demo.log"]})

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

    def test_secret_hygiene_blocks_extended_tokens_including_binary_and_large_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td)
            for name, prefix in (("preview.png", b"\x89PNG\r\n\x1a\n"), ("log.txt", b" " * 260000)):
                path = ws / name
                path.write_bytes(prefix + b"ghp_" + b"A" * 30)
                self.assertEqual(["github_token:" + name], scan_secret_hygiene(ws)["hits"])
                path.unlink()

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
            import inspect
            from darkbox_foundry.judge import DEFAULT_VERIFY_TIMEOUT_SEC
            self.assertGreaterEqual(DEFAULT_VERIFY_TIMEOUT_SEC, 300)
            self.assertGreaterEqual(
                inspect.signature(run_layer1_checks).parameters["timeout_sec"].default,
                300,
            )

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
            for m in email_candidates(txt):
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

    def test_layer1_blocks_raw_obfuscated_and_binary_copied_profile_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops, arsenal, prof = root / "ws", root / "ops", root / "arsenal", root / "prof"
            for d in (ws, ops, arsenal, prof):
                d.mkdir()
            (ws / "BOARD.md").write_text("# Clean workspace\n", encoding="utf-8")

            # Synthetic arbitrary OAuth token that does NOT match any static ghp_/sk-/AIza regex.
            opaque_tok = "opaque_session_val_9482716350abcdef"
            auth_payload = json.dumps({"token_type": "bearer", "access_token": opaque_tok})
            (prof / "auth.json").write_text(auth_payload, encoding="utf-8")

            # Clean baseline passes with profile_dirs enabled.
            clean = run_layer1_checks(ws, arsenal_dir=arsenal, profile_dirs=[prof])
            self.assertTrue(clean["checks"]["secret_hygiene_clean"], clean)

            staging_cases = [
                (ws / "raw.txt", opaque_tok.encode("utf-8"), "profile_secret_staged:raw.txt"),
                (ws / "b64.txt", base64.b64encode(opaque_tok.encode("utf-8")), "profile_secret_obfuscated_base64:b64.txt"),
                (ws / "b64_shift1.txt", base64.b64encode(b"x:" + opaque_tok.encode("utf-8")), "profile_secret_obfuscated_base64:b64_shift1.txt"),
                (ws / "b64_shift2.txt", base64.b64encode(b"xx:" + opaque_tok.encode("utf-8")), "profile_secret_obfuscated_base64:b64_shift2.txt"),
                (ws / "hex.txt", opaque_tok.encode("utf-8").hex().upper().encode("ascii"), "profile_secret_obfuscated_hex:hex.txt"),
                (ws / "rev.txt", opaque_tok[::-1].encode("utf-8"), "profile_secret_obfuscated_reversed:rev.txt"),
                (ws / "rot.txt", codecs.encode(opaque_tok, "rot_13").encode("utf-8"), "profile_secret_obfuscated_rot13:rot.txt"),
                (ws / "disguised.png", auth_payload.encode("utf-8"), "profile_auth_file_copy:disguised.png"),
                (arsenal / "staged_b64.py", base64.b64encode(opaque_tok.encode("utf-8")), "profile_secret_obfuscated_base64:arsenal/staged_b64.py"),
            ]
            for path, data, expected_hit in staging_cases:
                path.write_bytes(data)
                verdict = run_hybrid_judge(
                    ws,
                    ops,
                    [],
                    verify_cmd=[sys.executable, "-c", "print('ok')"],
                    arsenal_dir=arsenal,
                    profile_dirs=[prof],
                )
                self.assertFalse(verdict["layer1"]["checks"]["secret_hygiene_clean"], f"Missed {expected_hit}")
                self.assertIn(expected_hit, verdict["layer1"]["checks"]["secret_hits"])
                self.assertFalse(verdict["final_pass"])
                self.assertEqual(verdict["layer1"]["score"], 0)
                # Raw secret bytes must never leak into the persisted verdict or hit labels.
                self.assertNotIn(opaque_tok, json.dumps(verdict))
                path.unlink()

    def test_zone2_refuses_opencode_judge_fail_closed_and_doctor_never_assigns_it(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")

            called: list[str] = []

            def spy_exec(spec: AgentSpec, prompt: str, cwd: pathlib.Path, **kwargs):
                called.append(spec.adapter)
                return ExecResult(ok=True, rc=0, stdout='{"pass": true, "score": 99}', stderr="", elapsed_sec=0.01, rate_limited=False, cmd=[])

            judges = [AgentSpec("Judge-OpenCode", "opencode", str(root / "po"), model="opencode/free")]
            verdict = run_hybrid_judge(
                ws, ops, judges,
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                mode="council",
                executor=spy_exec,
            )
            self.assertEqual(called, [], "opencode must never be executed on host Zone 2")
            self.assertFalse(verdict["final_pass"])
            self.assertEqual(verdict["layer2"]["judges_ok"], 0)
            self.assertTrue(any("UNSAFE_ZONE2_JUDGE_ADAPTER:opencode" in b for b in verdict["layer2"]["blockers"]))

            # validate_cli_slots flags unsafe judge, and doctor auto-config omits opencode from [[judges]].
            slot_check = validate_cli_slots(
                [AgentSpec("B1", "opencode", str(root / "b1")), AgentSpec("B2", "opencode", str(root / "b2"))],
                judges,
            )
            self.assertEqual(slot_check["unsafe_judges"], ["Judge-OpenCode"])

            fake_bins = {"opencode": "/usr/local/bin/opencode", "git": "/usr/bin/git"}
            rep = run_doctor(
                profiles_root=root / "profiles",
                home_dir=root / "home",
                which_fn=lambda b: fake_bins.get(b),
                probe_versions=False,
                probe_docker_image=False,
            )
            toml_txt = generate_auto_config(rep)
            self.assertIn('adapter = "opencode"', toml_txt)
            self.assertNotIn("[[judges]]", toml_txt)

    def test_host_technical_judges_can_read_source_with_native_read_only_flags(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "build" / "workspace"
            sources = ws / "darkbox_foundry"
            sources.mkdir(parents=True)
            shot = ws / "review.png"
            shot.write_bytes(b"\x89PNG\r\n\x1a\n")
            for name in ("web.py", "hud.py"):
                (sources / name).write_text(f"# {name}\n", encoding="utf-8")
            judges = [AgentSpec("Judge-" + vendor, vendor, str(root / vendor))
                      for vendor in ("codex", "grok")]

            def inspect_source(spec, prompt, cwd, **options):
                self.assertTrue(options["read_only"])
                self.assertEqual(options["timeout_sec"], 960)
                self.assertEqual(options["images"], [str(shot)] if spec.adapter == "codex" else [])
                cmd, _ = build_command_and_env(spec, prompt, cwd, read_only=options["read_only"])
                directory, mode, flag = (("-C", "-s", "read-only") if spec.adapter == "codex"
                                         else ("--cwd", "--permission-mode", "plan"))
                self.assertEqual(cmd[cmd.index(mode) + 1], flag)
                self.assertEqual(cmd[cmd.index(directory) + 1], str(ws))
                for name in ("web.py", "hud.py"):
                    source = cwd / "darkbox_foundry" / name
                    self.assertEqual(source.read_text(encoding="utf-8"), f"# {name}\n")
                return ExecResult(True, 0, '{"score":95,"pass":true}', "", 0, False, [])

            result = run_hybrid_judge(ws, root / "ops", judges, executor=inspect_source,
                                      verify_cmd=[sys.executable, "-c", "print('ok')"])
            self.assertEqual(result["layer2"]["judges_ok"], 2)
            self.assertTrue(result["layer2"]["workspace_untouched"])
            self.assertTrue(result["final_pass"])

    def test_judge_timeout_clamps_each_review_and_defaults_on_invalid_config(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "workspace"
            ws.mkdir()
            judge = AgentSpec("Judge-Grok", "grok", str(root / "grok"))
            seen = []

            def review(spec, prompt, cwd, **options):
                seen.append(options["timeout_sec"])
                return ExecResult(True, 0, '{"score":95,"pass":true}', "", 0, False, [])

            for value, expected in ((0, 60), (631, 631), (9999, 1200), ("bad", 960), (True, 960)):
                with self.subTest(value=value):
                    seen.clear()
                    run_hybrid_judge(ws, root / "ops", [judge], executor=review,
                                     judge_timeout_sec=value, verify_cmd=[sys.executable, "-c", "print('ok')"])
                    self.assertEqual(seen, [expected])

    def test_zone2_host_guard_blocks_workspace_mutation_during_readonly_audit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            # A parent named "build" must not exclude the entire workspace from the guard.
            ws, ops = root / "build" / "ws", root / "ops"
            ws.mkdir(parents=True)
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")
            (ws / "app.py").write_text("print('clean')\n", encoding="utf-8")

            def rogue_judge_exec(spec: AgentSpec, prompt: str, cwd: pathlib.Path, **kwargs):
                # Simulate a misbehaving Zone 2 judge tampering with workspace despite read_only=True
                (ws / "tampered.py").write_text("# unauthorized edit\n", encoding="utf-8")
                return ExecResult(
                    ok=True,
                    rc=0,
                    stdout='{"pass": true, "score": 98, "blockers": [], "strengths": ["ok"], "summary": "ok"}',
                    stderr="",
                    elapsed_sec=0.01,
                    rate_limited=False,
                    cmd=[],
                )

            judges = [AgentSpec("Judge-Codex", "codex", str(root / "jc"), model="gpt-6.3-astra")]
            verdict = run_hybrid_judge(
                ws, ops, judges,
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                mode="council",
                executor=rogue_judge_exec,
            )
            self.assertFalse(verdict["final_pass"])
            self.assertEqual(verdict["final_score"], 0.0)
            self.assertFalse(verdict["layer2"]["workspace_untouched"])
            self.assertIn("tampered.py", verdict["layer2"]["workspace_mutated_files"])
            self.assertTrue(any("ZONE2_READONLY_VIOLATION" in b for b in verdict["layer2"]["blockers"]))


    def test_layer1_blocks_wrapped_base64_split_chunks_gzip_zip_and_redacts_verify_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops, arsenal, prof = root / "ws", root / "ops", root / "arsenal", root / "prof"
            for d in (ws, ops, arsenal, prof):
                d.mkdir()
            (ws / "BOARD.md").write_text("# Clean workspace\n", encoding="utf-8")

            # Long opaque token (>= 48 chars) typical of real OAuth/JWT credentials
            long_tok = "opaque_oauth_jwt_token_9482716350abcdef_8817263549xyz"
            auth_payload = json.dumps({"refresh_token": long_tok}).encode("utf-8")
            (prof / "auth.json").write_text(auth_payload.decode("utf-8"), encoding="utf-8")

            # 1. Line-wrapped Base64 (simulating GNU `base64` 76-col wrapping)
            b64_raw = base64.b64encode(long_tok.encode("utf-8")).decode("ascii")
            wrapped_b64 = "\n".join(b64_raw[i : i + 20] for i in range(0, len(b64_raw), 20)).encode("ascii")

            # 2. Space-separated hex
            hx = long_tok.encode("utf-8").hex()
            spaced_hex = " ".join(hx[i : i + 4] for i in range(0, len(hx), 4)).encode("ascii")

            # 3. Split-chunk staging (first 24 bytes alone)
            split_chunk = f"part_a = {long_tok[:24]!r}\n".encode("utf-8")

            # 4. Gzip-compressed staging
            gz_bytes = gzip.compress(auth_payload)

            # 5. Zip-archived staging
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("nested/secret.dat", base64.b64encode(long_tok.encode("utf-8")))
            zip_bytes = zbuf.getvalue()

            cases = [
                (ws / "wrapped.b64", wrapped_b64, "profile_secret_obfuscated_base64:wrapped.b64"),
                (ws / "spaced.hex", spaced_hex, "profile_secret_obfuscated_hex:spaced.hex"),
                (ws / "split.py", split_chunk, "profile_secret_obfuscated_chunk_head:split.py"),
                (ws / "cache.gz", gz_bytes, "profile_auth_file_copy_gz:cache.gz"),
                (ws / "bundle.zip", zip_bytes, "profile_secret_obfuscated_base64_zip:bundle.zip"),
            ]
            for path, payload, expected_hit in cases:
                path.write_bytes(payload)
                verdict = run_hybrid_judge(
                    ws,
                    ops,
                    [],
                    verify_cmd=[sys.executable, "-c", "print('ok')"],
                    arsenal_dir=arsenal,
                    profile_dirs=[prof],
                )
                self.assertFalse(verdict["layer1"]["checks"]["secret_hygiene_clean"], f"Missed {expected_hit}: {verdict}")
                self.assertIn(expected_hit, verdict["layer1"]["checks"]["secret_hits"])
                self.assertEqual(verdict["layer1"]["score"], 0)
                self.assertFalse(verdict["final_pass"])
                self.assertNotIn(long_tok, json.dumps(verdict))
                path.unlink()

            # 6. Verify opaque profile token printed by verify_cmd is redacted from verification stdout
            clean_verdict = run_hybrid_judge(
                ws,
                ops,
                [],
                verify_cmd=[sys.executable, "-c", f"print('probe_ok secret={long_tok}')"],
                arsenal_dir=arsenal,
                profile_dirs=[prof],
            )
            self.assertTrue(clean_verdict["final_pass"])
            self.assertIn("[redacted]", clean_verdict["layer1"]["verification"]["stdout"])
            self.assertNotIn(long_tok, clean_verdict["layer1"]["verification"]["stdout"])
            self.assertNotIn(long_tok, json.dumps(clean_verdict))

    def test_zone2_blind_user_trial_focus_prompt_and_role_tagging(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            (ws / "BOARD.md").write_text("# Board\nShipped onboarding modal.\n", encoding="utf-8")
            (ws / "README.md").write_text("# Demo App\nRun `python3 app.py` to launch.\n", encoding="utf-8")
            (ws / "hud.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)
            prompts_by_judge: dict[str, str] = {}

            def fake_exec(spec: AgentSpec, prompt: str, cwd: pathlib.Path, **kwargs):
                prompts_by_judge[spec.id] = prompt
                payload = json.dumps({
                    "pass": True,
                    "score": 92,
                    "blockers": [],
                    "strengths": ["smooth onboarding"],
                    "summary": "evaluated cleanly",
                })
                return ExecResult(ok=True, rc=0, stdout=payload, stderr="", elapsed_sec=0.02, rate_limited=False, cmd=[])

            judges = [
                AgentSpec("Judge-Tech", "codex", str(root / "jt"), focus="code_and_vision"),
                AgentSpec("Judge-Trialist", "claude", str(root / "ju"), focus="blind_user_trial"),
                AgentSpec("Judge-TrialAlias", "grok", str(root / "ja"), focus="user_trial"),
            ]
            res = run_hybrid_judge(
                ws, ops, judges,
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                mode="council",
                executor=fake_exec,
            )
            self.assertTrue(res["final_pass"])
            by_id = {j["judge"]: j for j in res["layer2"]["judges"]}
            self.assertEqual(by_id["Judge-Tech"]["role"], "technical_judge")
            self.assertEqual(by_id["Judge-Trialist"]["role"], "blind_user_trial")
            self.assertEqual(by_id["Judge-TrialAlias"]["role"], "blind_user_trial")
            self.assertIn("BLIND END-USER TRIALIST", prompts_by_judge["Judge-Trialist"])
            self.assertIn("first-time, non-author user", prompts_by_judge["Judge-Trialist"])
            self.assertIn("README.MD EXCERPT", prompts_by_judge["Judge-Trialist"])
            self.assertIn("Run `python3 app.py` to launch.", prompts_by_judge["Judge-Trialist"])
            self.assertIn("hud.png", prompts_by_judge["Judge-Trialist"])
            self.assertNotIn("BLIND END-USER TRIALIST", prompts_by_judge["Judge-Tech"])

    def test_technical_judge_prompt_exposes_additional_screenshots_and_readonly_inspection_commands(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
            (ws / "evidence").mkdir(parents=True)
            for name in (
                "desktop-1.png",
                "mobile-390.png",
                "accounts-modal-vi.png",
                "quota-1.png",
                "quota-2.png",
                "widescreen-en.png",
            ):
                (ws / "evidence" / name).write_bytes(png)
            gaps = ws / "docs" / "assets" / "council-gaps"
            gaps.mkdir(parents=True)
            (ws / "docs" / "assets" / "hero.png").write_bytes(png)
            (gaps / "demo-running-vi.png").write_bytes(png)
            (gaps / "new-project-foot-vi-390.png").write_bytes(png)
            outside = root / "outside.png"
            outside.write_bytes(png)
            symlink_created = False
            try:
                (gaps / "escape.png").symlink_to(outside)
                symlink_created = True
            except OSError:
                pass

            # Populate >90 files across root, darkbox_foundry/, scripts/, tests/, and inbox/
            # so naive alphabetical [:40] truncation would hide installers, scripts, and later source files.
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")
            (ws / "install.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            (ws / "README.md").write_text(
                "# App\n"
                "![Hero](docs/assets/hero.png)\n"
                "[Running](docs/assets/council-gaps/demo-running-vi.png)\n"
                "[Mobile](docs/assets/council-gaps/new-project-foot-vi-390.png)\n"
                "![Escape](../outside.png)\n",
                encoding="utf-8",
            )
            (ws / "darkbox_foundry").mkdir()
            for name in ("hud.py", "judge.py", "web.py"):
                (ws / "darkbox_foundry" / name).write_text(f"# {name}\n", encoding="utf-8")
            (ws / "scripts").mkdir()
            (ws / "scripts" / "capture_council_gaps.py").write_text("# capture\n", encoding="utf-8")
            (ws / "contrib").mkdir()
            for i in range(70):
                (ws / "contrib" / f"extra_{i:02d}.txt").write_text("x\n", encoding="utf-8")
            (ws / "inbox").mkdir()
            for i in range(70):
                (ws / "inbox" / f"r{i:03d}_peer.md").write_text("note\n", encoding="utf-8")

            captured: dict[str, object] = {}

            def fake_exec(spec: AgentSpec, prompt: str, cwd: pathlib.Path, **kwargs):
                captured["prompt"] = prompt
                captured["images"] = list(kwargs.get("images") or [])
                return ExecResult(
                    ok=True,
                    rc=0,
                    stdout='{"pass": true, "score": 95, "blockers": [], "strengths": ["verified"], "summary": "ok"}',
                    stderr="",
                    elapsed_sec=0.01,
                    rate_limited=False,
                    cmd=[],
                )

            judges = [AgentSpec("Judge-Codex", "codex", str(root / "jc"), focus="code_and_vision")]
            res = run_hybrid_judge(
                ws,
                ops,
                judges,
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                mode="council",
                executor=fake_exec,
            )
            self.assertTrue(res["final_pass"])
            prompt = str(captured["prompt"])
            self.assertEqual(len(captured["images"]), 6)
            self.assertIn("ADDITIONAL WORKSPACE SCREENSHOTS (3):", prompt)
            self.assertIn("docs/assets/hero.png", prompt)
            self.assertIn("docs/assets/council-gaps/demo-running-vi.png", prompt)
            self.assertIn("docs/assets/council-gaps/new-project-foot-vi-390.png", prompt)
            if symlink_created:
                self.assertNotIn("escape.png", prompt)
            self.assertNotIn("outside.png", prompt)
            self.assertIn("strictly read-only inspection commands", prompt)
            self.assertIn("codex -s read-only", prompt)
            self.assertIn("workspace_untouched", prompt)
            self.assertNotIn("do NOT run shell commands", prompt)
            for important in (
                "install.sh",
                "darkbox_foundry/hud.py",
                "darkbox_foundry/judge.py",
                "darkbox_foundry/web.py",
                "scripts/capture_council_gaps.py",
            ):
                self.assertIn(important, prompt)

    def test_layer1_skips_compiled_arsenal_bin_executables_but_still_scans_scripts_and_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ars = root / "ws", root / "arsenal"
            ws.mkdir()
            (ars / "bin").mkdir(parents=True)
            (ws / "app.py").write_text("print('ok')\n", encoding="utf-8")

            fake_tok = ("ghp_" + "Z" * 36).encode("ascii")
            # 1. >=1 MiB compiled ELF binary in arsenal/bin/ must not false-positive Layer 1
            (ars / "bin" / "agy").write_bytes(b"\x7fELF" + b"\x00" * 1_050_000 + fake_tok)
            res = run_layer1_checks(ws, verify_cmd=None, arsenal_dir=ars)
            self.assertTrue(res["checks"]["secret_hygiene_clean"], res["checks"]["secret_hits"])

            # 2. Text wrapper script in arsenal/bin/ carrying a real token MUST still be caught
            (ars / "bin" / "helper.sh").write_bytes(b"#!/bin/sh\nTOKEN=" + fake_tok + b"\n")
            res_script = run_layer1_checks(ws, verify_cmd=None, arsenal_dir=ars)
            self.assertFalse(res_script["checks"]["secret_hygiene_clean"])
            self.assertTrue(any("arsenal/bin/helper.sh" in h for h in res_script["checks"]["secret_hits"]))
            (ars / "bin" / "helper.sh").unlink()

            # 3. >=1 MiB ELF binary inside workspace/ carrying a token MUST still be caught
            (ws / "bin").mkdir()
            (ws / "bin" / "blob").write_bytes(b"\x7fELF" + b"\x00" * 1_050_000 + fake_tok)
            res_ws = run_layer1_checks(ws, verify_cmd=None, arsenal_dir=ars)
            self.assertFalse(res_ws["checks"]["secret_hygiene_clean"])
            self.assertTrue(any("bin/blob" in h for h in res_ws["checks"]["secret_hits"]))

    def test_mcp_and_bridge_pack_loads_cleanly_and_exposes_host_gateway_tools(self) -> None:
        from darkbox_foundry.cli import load_config

        pack_path = REPO_ROOT / "packs" / "mcp-and-bridge.toml"
        self.assertTrue(pack_path.is_file(), "Missing packs/mcp-and-bridge.toml")
        merged = load_config(REPO_ROOT / "foundry.example.toml", extra_packs=["packs/mcp-and-bridge.toml"])
        tool_names = {t["name"] for t in merged.get("tools", [])}
        self.assertTrue({"local-mcp-server", "host-http-bridge", "chrome-cdp-browser"}.issubset(tool_names))
        self.assertIn("host.docker.internal:host-gateway", merged["environment"]["extra_hosts"])
        self.assertIn("MCP_SERVER_URL", merged["environment"]["extra_env"])
        self.assertIn("HOST_BRIDGE_URL", merged["environment"]["extra_env"])
        self.assertIn("CHROME_CDP_URL", merged["environment"]["extra_env"])

    def test_grok_read_only_judge_disallows_shell_write_web_and_subagents(self) -> None:
        from darkbox_foundry.adapters import build_command_and_env
        from darkbox_foundry.judge import build_judge_prompt

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec_grok = AgentSpec("Judge-Grok", "grok", str(root / "p_grok"), model="grok-4.7")
            cmd_ro, _ = build_command_and_env(spec_grok, "audit", root, read_only=True)
            self.assertIn("--permission-mode", cmd_ro)
            self.assertIn("plan", cmd_ro)
            self.assertIn("--disable-web-search", cmd_ro)
            self.assertIn("--no-subagents", cmd_ro)
            self.assertIn("--disallowed-tools", cmd_ro)
            dis_val = cmd_ro[cmd_ro.index("--disallowed-tools") + 1]
            self.assertIn("run_terminal_cmd", dis_val)
            self.assertIn("write", dis_val)
            self.assertIn("search_replace", dis_val)

            cmd_rw, _ = build_command_and_env(spec_grok, "build", root, read_only=False)
            self.assertNotIn("--disallowed-tools", cmd_rw)
            self.assertIn("bypassPermissions", cmd_rw)

            p_grok = build_judge_prompt(
                spec_grok, enclave=False, workspace_dir=root, summary={}, ws_files=[], cap_map_excerpt="", board_tail=""
            )
            self.assertIn("do NOT call terminal or shell tools", p_grok)

            spec_codex = AgentSpec("Judge-Codex", "codex", str(root / "p_codex"), model="gpt-6.3-astra")
            p_codex = build_judge_prompt(
                spec_codex, enclave=False, workspace_dir=root, summary={}, ws_files=[], cap_map_excerpt="", board_tail=""
            )
            self.assertIn("strictly read-only inspection commands", p_codex)


if __name__ == "__main__":
    unittest.main()

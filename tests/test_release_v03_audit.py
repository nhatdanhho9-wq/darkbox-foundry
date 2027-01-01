"""End-to-end DarkBox Foundry v0.4.5 release contract, security & zero-leak audit tests."""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import tomllib
import unittest
import urllib.error
import urllib.request

from darkbox_foundry import __version__
from darkbox_foundry.cli import load_config
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import init_workspace, switch_run

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", "dist", "build", ".venv", "venv"}
PRIVATE_IP_RE = re.compile(
    r"(?<![\d.])(?:192\.168\.\d{1,3}\.\d{1,3}|10\.222\.\d{1,3}\.\d{1,3}|100\.96\.\d{1,3}\.\d{1,3})(?![\d.])"
)
PERSONAL_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@(?:gmail|yahoo|hotmail|outlook|icloud|protonmail|proton)\.[A-Za-z]{2,}\b", re.IGNORECASE)
REAL_SECRET_RE = re.compile(
    r"(?:-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----|AKIA[0-9A-Z]{16}|sk-ant-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35})"
)


class TestReleaseV03Audit(unittest.TestCase):
    def test_version_041_parity_and_zero_runtime_deps(self) -> None:
        self.assertEqual(__version__, "0.4.5")
        pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyproject["project"]["version"], "0.4.5")
        self.assertEqual(pyproject["project"]["dependencies"], [])
        self.assertEqual(pyproject["project"]["requires-python"], ">=3.11")

        proc = subprocess.run(
            [sys.executable, "-m", "darkbox_foundry.cli", "--version"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("0.4.5", proc.stdout)

        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("0.4.5", readme)

    def test_all_shipped_packs_parse_and_merge_via_load_config(self) -> None:
        packs_dir = REPO_ROOT / "packs"
        expected = (
            "web-fullstack.toml",
            "rust-web3.toml",
            "gpu-ml.toml",
            "mobile-adb.toml",
            "mcp-and-bridge.toml",
        )
        for fname in expected:
            pack_path = packs_dir / fname
            self.assertTrue(pack_path.is_file(), f"Missing required pack: {fname}")
            raw = tomllib.loads(pack_path.read_text(encoding="utf-8"))
            self.assertIn("environment", raw, f"{fname} missing [environment]")
            self.assertIn("tools", raw, f"{fname} missing [[tools]]")
            self.assertGreaterEqual(len(raw["tools"]), 2, f"{fname} should declare >= 2 tools")

        merged = load_config(REPO_ROOT / "foundry.example.toml", extra_packs=["packs/gpu-ml.toml"])
        self.assertTrue(merged["environment"]["gpu"])
        tool_names = {t["name"] for t in merged["tools"]}
        self.assertIn("nvidia-gpu", tool_names)
        self.assertIn("python-runtime", tool_names)

    def test_cli_subcommands_and_flags_exist(self) -> None:
        expected_flags = {
            "up": ("--host", "--port", "--no-docker-build", "--no-serve"),
            "doctor": ("--write-config", "--seed-profiles", "--docker-image"),
            "demo": ("--host", "--port"),
            "run": ("--serve", "--serve-host", "--pack", "--allow-single-slot"),
            "capabilities": ("--pack", "--no-write"),
            "sync-skills": ("--pack",),
            "serve": ("--host", "--port", "--pack"),
            "judge": ("--mode", "--verify-cmd"),
            "init": ("--auto", "--new-run", "--pack"),
            "list-runs": (),
            "switch-run": ("--save-current-as",),
        }
        for subcmd, flags in expected_flags.items():
            proc = subprocess.run(
                [sys.executable, "-m", "darkbox_foundry.cli", subcmd, "--help"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(proc.returncode, 0, f"Subcommand {subcmd} failed --help: {proc.stderr}")
            for flag in flags:
                self.assertIn(flag, proc.stdout, f"Missing flag {flag} on `foundry {subcmd}`")

    def test_workspace_switch_run_blocks_dot_and_sibling_traversal_and_handles_collisions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, arc, ars = root / "ws", root / "runs", root / "arsenal"
            sibling = root / "runs_evil"
            sibling.mkdir()
            (sibling / "secret.txt").write_text("do not move", encoding="utf-8")

            init_workspace(ws, arc, ars, run_title="Alpha")
            (ws / "a.txt").write_text("alpha", encoding="utf-8")

            # Reject '.' and sibling prefix traversal '../runs_evil'
            bad_dot = switch_run(ws, arc, ".")
            self.assertFalse(bad_dot["ok"])
            bad_sib = switch_run(ws, arc, "../runs_evil")
            self.assertFalse(bad_sib["ok"])
            self.assertTrue((sibling / "secret.txt").is_file())
            self.assertTrue((ws / "a.txt").is_file())

            # Consecutive same-second switches must never nest workspaces inside an existing archive dir
            r2 = init_workspace(ws, arc, ars, new_run=True, archive_label="alpha", run_title="Beta")
            (ws / "b.txt").write_text("beta", encoding="utf-8")
            alpha_name = pathlib.Path(r2["archived_to"]).name

            sw1 = switch_run(ws, arc, alpha_name, save_current_as="same_label")
            self.assertTrue(sw1["ok"])
            beta_name = pathlib.Path(sw1["previous_saved_to"]).name
            sw2 = switch_run(ws, arc, beta_name, save_current_as="same_label")
            self.assertTrue(sw2["ok"])
            self.assertNotEqual(sw1["previous_saved_to"], sw2["previous_saved_to"])
            self.assertTrue((ws / "b.txt").is_file())

    def test_demo_workspace_and_live_hud_expose_capabilities_and_3vendor_council(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            opts = prepare_demo(pathlib.Path(td))
            ws = opts["workspace_dir"]
            self.assertTrue((ws / "BOARD.md").is_file())
            self.assertTrue((ws / "CAPABILITY_MAP.md").is_file())
            self.assertTrue((ws / "pulse.py").is_file())
            self.assertTrue((ws / "test_pulse.py").is_file())

            srv = create_hud_server(host="127.0.0.1", port=0, **opts)
            t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
            t.start()
            try:
                live = json.loads(
                    urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}/api/live", timeout=5).read().decode("utf-8")
                )
                self.assertTrue(live["ok"])
                self.assertEqual(live["backend"], "demo")
                self.assertEqual(live["latest_verdict"]["layer2"]["judges_total"], 3)
                self.assertIn("CAPABILITY_MAP.md", live["files"])
                caps = live["capabilities"]
                self.assertGreaterEqual(len(caps["tools"]), 2)
                self.assertTrue(any(item["status"] == "online" for item in caps["tools"]))
            finally:
                srv.shutdown()
                srv.server_close()

    def test_readme_sections_and_repo_zero_leak_hygiene(self) -> None:
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        for required_phrase in (
            "System Requirements",
            ">= 2",
            "1-Prompt AI Install",
            "AI_BOOTSTRAP_PLAYBOOK.md",
            "```mermaid",
            "foundry demo",
            "foundry doctor",
            "INSTALL_CLIS",
            "--serve",
            "packs/web-fullstack.toml",
            "packs/rust-web3.toml",
            "packs/gpu-ml.toml",
            "packs/mobile-adb.toml",
            "packs/mcp-and-bridge.toml",
            "host.docker.internal",
            "blind_user_trial",
            "Accounts & Roles",
            "preview_cmd",
            "docs/assets/foundry-hud-desktop.png",
            "docs/assets/foundry-hud-mobile.png",
            "Terms of Service",
            "rate limits",
            "arsenal_dir",
        ):
            self.assertIn(required_phrase, readme, f"README.md missing required section/reference: {required_phrase}")

        # Verify top-fold ordering: 2-line quickstart & embedded HUD screenshot appear ABOVE System Requirements & Architecture
        idx_quick = readme.index("python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080")
        idx_img = readme.index("![DarkBox Foundry Live Web HUD")
        idx_sysreq = readme.index("## System Requirements")
        idx_arch = readme.index("## Architecture")
        self.assertLess(idx_quick, idx_sysreq, "Quickstart must appear above System Requirements")
        self.assertLess(idx_img, idx_sysreq, "Embedded HUD screenshot must appear above System Requirements")
        self.assertLess(idx_img, idx_arch, "Embedded HUD screenshot must appear above Architecture")

        # Verify 1-Prompt AI Install uses fresh-clone consistent `python3 -m darkbox_foundry.cli` (no bare `foundry doctor`)
        prompt_match = re.search(r"## 1-Prompt AI Install.*?```text\n(.*?)\n```", readme, re.DOTALL)
        self.assertIsNotNone(prompt_match, "README.md missing 1-Prompt AI Install code block")
        prompt_body = prompt_match.group(1)
        self.assertIn("python3 -m darkbox_foundry.cli doctor --write-config foundry.toml", prompt_body)
        self.assertNotIn("`foundry doctor", prompt_body)

        # Verify embedded HUD screenshots exist in repo and are valid PNGs
        for asset in ("docs/assets/foundry-hud-desktop.png", "docs/assets/foundry-hud-mobile.png"):
            ap = REPO_ROOT / asset
            self.assertTrue(ap.is_file(), f"Missing embedded README screenshot: {asset}")
            self.assertTrue(ap.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), f"Invalid PNG header: {asset}")

        playbook_path = REPO_ROOT / "AI_BOOTSTRAP_PLAYBOOK.md"
        self.assertTrue(playbook_path.is_file(), "AI_BOOTSTRAP_PLAYBOOK.md must exist")
        playbook = playbook_path.read_text(encoding="utf-8")
        for phrase in ("0.4.5", "foundry doctor", "foundry demo", "INSTALL_CLIS", "CAPABILITY_MAP.md", "--serve", "Terms of Service", "rate limits", "arsenal_dir"):
            self.assertIn(phrase, playbook, f"AI_BOOTSTRAP_PLAYBOOK.md missing required reference: {phrase}")

        # Public-ship comms hygiene: zero informal "Custom Toys" phrasing anywhere in docs
        self.assertNotIn("custom toys", readme.lower(), "README.md must use 'Custom Tools', not 'Custom Toys'")
        self.assertNotIn("custom toys", playbook.lower(), "AI_BOOTSTRAP_PLAYBOOK.md must use 'Custom Tools', not 'Custom Toys'")

        leaks = []
        for fp in REPO_ROOT.rglob("*"):
            if not fp.is_file() or any(part in SKIP_DIRS for part in fp.parts):
                continue
            rel = fp.relative_to(REPO_ROOT).as_posix()
            # Skip synthetic leak fixture assertions inside test files
            if rel.startswith("tests/"):
                continue
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            if PRIVATE_IP_RE.search(txt):
                leaks.append(f"private_ip:{rel}")
            if PERSONAL_EMAIL_RE.search(txt):
                leaks.append(f"personal_email:{rel}")
            if REAL_SECRET_RE.search(txt):
                leaks.append(f"secret:{rel}")
        self.assertEqual(leaks, [], f"Leak(s) detected in repository files: {leaks}")

    def test_hud_external_running_event_blocks_concurrent_project_mutations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            opts = prepare_demo(pathlib.Path(td))
            active = threading.Event()
            active.set()
            srv = create_hud_server(host="127.0.0.1", port=0, external_running=active, **opts)
            t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{srv.server_port}"
                live = json.loads(urllib.request.urlopen(f"{base}/api/live", timeout=5).read().decode("utf-8"))
                self.assertTrue(live["running"])
                req = urllib.request.Request(
                    f"{base}/api/new-project",
                    data=json.dumps({"title": "Blocked While Running"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(req, timeout=5)
                self.assertEqual(ctx.exception.code, 409)
                active.clear()
                live2 = json.loads(urllib.request.urlopen(f"{base}/api/live", timeout=5).read().decode("utf-8"))
                self.assertFalse(live2["running"])
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()

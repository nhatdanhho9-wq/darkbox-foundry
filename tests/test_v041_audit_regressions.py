"""End-to-end v0.4.1 cross-audit regression tests (device-code parsing, example TOML round-trip, mixed Council boundaries)."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import tomllib
import unittest

from darkbox_foundry import accounts
from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.judge import run_hybrid_judge

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestV041AuditRegressions(unittest.TestCase):
    def test_device_auth_parser_ignores_prose_stopwords_and_prefers_real_codes(self) -> None:
        self.assertEqual(
            accounts.parse_device_auth_output(
                "Open https://auth.openai.com/codex/device and enter USER-CODE: 9K4X-7M2Q"
            ),
            ("https://auth.openai.com/codex/device", "9K4X-7M2Q"),
        )
        self.assertEqual(
            accounts.parse_device_auth_output(
                "1. Open https://auth.openai.com/codex/device\n"
                "2. Enter this ONE-TIME code (expires in 15 minutes):\n"
                "   WXYZ-12345\n"
            ),
            ("https://auth.openai.com/codex/device", "WXYZ-12345"),
        )
        self.assertEqual(
            accounts.parse_device_auth_output("Enter this one-time code:\n   ABCD-EFGH\n"),
            ("https://auth.openai.com/codex/device", "ABCD-EFGH"),
        )

    def test_update_foundry_toml_roles_round_trips_shipped_example_config(self) -> None:
        original = (REPO_ROOT / "foundry.example.toml").read_text(encoding="utf-8")
        builders = [
            AgentSpec(
                "Agent-Codex",
                "codex",
                profile_dirs=["~/.darkbox-profiles/codex-main", "~/.darkbox-profiles/codex-slot-2"],
                model="gpt-6.3-astra",
            ),
            AgentSpec("Agent-Agy", "agy", profile_dir="~/.darkbox-profiles/agy-main", model="gemini-4-neon-xhigh"),
        ]
        judges = [
            AgentSpec("Judge-Codex", "codex", profile_dir="~/.darkbox-profiles/codex-main", focus="code_and_vision"),
            AgentSpec("Judge-Claude", "claude", profile_dir="~/.darkbox-profiles/claude-main", focus="blind_user_trial"),
        ]
        copilot = {
            "adapter": "agy",
            "profile_dirs": ["~/.darkbox-profiles/agy-main"],
            "model": "gemini-4-neon-xhigh",
        }

        updated = accounts.update_foundry_toml_roles(
            original, builders=builders, judges=judges, copilot=copilot
        )
        parsed = tomllib.loads(updated)
        self.assertEqual(parsed["foundry"]["name"], "my-darkbox-foundry")
        self.assertEqual(parsed["environment"]["extra_hosts"], ["host.docker.internal:host-gateway"])
        self.assertEqual({t["name"] for t in parsed["tools"]}, {"python-runtime", "playwright-e2e"})
        self.assertEqual(len(parsed["builders"]), 2)
        self.assertEqual(len(parsed["builders"][0]["profile_dirs"]), 2)
        self.assertEqual(parsed["copilot"]["adapter"], "agy")
        self.assertEqual(parsed["judges"][1]["focus"], "blind_user_trial")

    def test_mixed_council_isolates_blind_trial_while_rc42_still_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            (ws / "README.md").write_text("# Timer App\nClick Start to begin a 25-minute session.\n", encoding="utf-8")
            (ws / "BOARD.md").write_text("# Board\nInternal architecture note secret-plan-42.\n", encoding="utf-8")
            (ws / "timer.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 16)

            prompts: dict[str, str] = {}

            def fake_exec(spec: AgentSpec, prompt: str, cwd: pathlib.Path, **kwargs) -> ExecResult:
                prompts[spec.id] = prompt
                return ExecResult(
                    True,
                    0,
                    json.dumps({"pass": True, "score": 91, "blockers": [], "strengths": ["ok"], "summary": "solid"}),
                    "",
                    0.02,
                    False,
                    [],
                )

            judges = [
                AgentSpec("Judge-Tech", "codex", str(root / "jt"), focus="code_and_vision"),
                AgentSpec("Judge-Trial", "claude", str(root / "ju"), focus="blind_user_trial"),
            ]
            partial = [
                {"agent": "Agent-Codex", "ok": True, "rc": 0},
                {"agent": "Agent-AGY", "ok": False, "rc": 1},
            ]
            res = run_hybrid_judge(
                ws,
                ops,
                judges,
                verify_cmd=[sys.executable, "-c", "print('9 tests ok')"],
                builder_results=partial,
                executor=fake_exec,
            )
            self.assertTrue(res["final_pass"])
            self.assertEqual(res["layer1"]["checks"]["builders_ready"], "1/2")
            self.assertIn("PARTIAL_BUILDER_PARTICIPATION", prompts["Judge-Tech"])
            self.assertNotIn("PARTIAL_BUILDER_PARTICIPATION", prompts["Judge-Trial"])
            self.assertNotIn("secret-plan-42", prompts["Judge-Trial"])
            self.assertIn("Click Start to begin a 25-minute session.", prompts["Judge-Trial"])

            # Security refusal rc=42 must ALWAYS fail closed at 0/100 even when a sibling succeeded.
            refused = [
                {"agent": "Agent-Codex", "ok": True, "rc": 0},
                {"agent": "Agent-Stage", "ok": False, "rc": 42},
            ]
            blocked = run_hybrid_judge(
                ws,
                root / "ops_rc42",
                judges,
                verify_cmd=[sys.executable, "-c", "print('9 tests ok')"],
                builder_results=refused,
                executor=lambda *a, **kw: self.fail("Zone 2 must not run on rc=42 staging refusal"),
            )
            self.assertFalse(blocked["final_pass"])
            self.assertEqual(blocked["final_score"], 0.0)
            self.assertTrue(blocked["layer1"]["checks"]["profile_staging_refused"])
            self.assertEqual(blocked["layer2"]["reason"], "layer1_failed")

    def test_mcp_and_bridge_pack_merges_and_installers_match_v041(self) -> None:
        from darkbox_foundry.cli import load_config

        merged = load_config(REPO_ROOT / "foundry.example.toml", extra_packs=["packs/mcp-and-bridge.toml"])
        env = merged["environment"]
        self.assertIn("host.docker.internal:host-gateway", env["extra_hosts"])
        for key in ("MCP_SERVER_URL", "HOST_BRIDGE_URL", "CHROME_CDP_URL"):
            self.assertIn("host.docker.internal", env["extra_env"][key])
        tool_names = {t["name"] for t in merged["tools"]}
        self.assertTrue({"local-mcp-server", "host-http-bridge", "chrome-cdp-browser"}.issubset(tool_names))

        for fname in ("install.sh", "install.ps1", "Dockerfile.sandbox"):
            txt = (REPO_ROOT / fname).read_text(encoding="utf-8")
            self.assertIn("v0.4.1", txt, f"{fname} should carry v0.4.1 release header")

    def test_hud_exposes_accounts_wizard_endpoints_and_labels(self) -> None:
        from darkbox_foundry.hud import HUD_HTML

        for marker in (
            "Accounts &amp; Roles",
            "Accounts & Roles",
            "/api/accounts",
            "/api/accounts/connect",
            "/api/accounts/save",
            "Import $HOME Login",
            "Device Login",
            "Save Roles to foundry.toml",
            "Preview only",
            "foundry.toml is not written",
            "Each profile can serve one role",
            "appearance:none",
            "https://auth.openai.com/codex/device",
            "HUD idle",
            'id="accountPill"',
            'id="profileStatus"',
            "selected profiles with login",
            "No Co-Pilot",
            ".acc-cmd,.acc-cmd code{font-size:15px",
            'data-position="CLI ',
        ):
            self.assertIn(marker, HUD_HTML, f"HUD_HTML missing {marker!r}")
        self.assertNotIn('<span class="short-role">None</span>', HUD_HTML)
        self.assertNotIn("#accountsSummary,#accountsModal .acc-bar p{display:none}", HUD_HTML)


if __name__ == "__main__":
    unittest.main()

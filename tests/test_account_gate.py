"""HUD account gate is separate from engine idle, and agy slots do not share a daemon."""
import hashlib
import pathlib
import sys
import tempfile
import unittest

from darkbox_foundry.accounts import roster_account_gate
from darkbox_foundry.adapters import AgentSpec, build_command_and_env, run_agent_local, run_with_failover


class AccountGateTests(unittest.TestCase):
    def test_demo_never_claims_accounts_ready(self):
        gate = roster_account_gate(
            backend="demo",
            builders=[AgentSpec("writer", "codex", "/tmp/codex-main")],
            judges=[AgentSpec("reviewer", "agy", "/tmp/agy-main")],
        )
        self.assertFalse(gate["ready"])
        self.assertTrue(gate["demo"])
        self.assertEqual(gate["label"], "Demo only")
        self.assertEqual(gate["required"], 0)

    def test_live_sign_in_until_every_role_has_a_login_file(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            home = root / "home"
            home.mkdir()
            agy = root / "agy-main"
            codex = root / "codex-main"
            token = agy / ".gemini" / "antigravity-cli"
            token.mkdir(parents=True)
            (token / "antigravity-oauth-token").write_text('{"access_token":"agy-a"}\n', encoding="utf-8")
            builders = [AgentSpec("Agent-AGY", "agy", str(agy))]
            judges = [AgentSpec("Judge-Codex", "codex", str(codex))]
            gate = roster_account_gate(
                backend="local", builders=builders, judges=judges, home_dir=home,
            )
            self.assertFalse(gate["ready"])
            self.assertEqual(gate["label"], "Sign in")
            self.assertEqual(gate["logged_in"], 1)
            self.assertEqual(gate["required"], 2)
            self.assertEqual(gate["missing"], ["Judge-Codex"])
            codex.mkdir()
            (codex / "auth.json").write_text('{"token":"codex-b"}\n', encoding="utf-8")
            ready = roster_account_gate(
                backend="local", builders=builders, judges=judges, home_dir=home,
            )
            self.assertTrue(ready["ready"])
            self.assertEqual(ready["label"], "Accounts OK")
            self.assertEqual(ready["logged_in"], 2)

            # $HOME-only auth paths (e.g. ~/.config/grok/auth.json) also count when profile_dir is "~"
            grok_cfg = home / ".config" / "grok"
            grok_cfg.mkdir(parents=True)
            (grok_cfg / "auth.json").write_text('{"token":"grok-home"}\n', encoding="utf-8")
            home_gate = roster_account_gate(
                backend="local",
                builders=[AgentSpec("Agent-Grok", "grok", "~")],
                judges=[],
                home_dir=home,
            )
            self.assertTrue(home_gate["ready"])
            self.assertEqual(home_gate["label"], "Accounts OK")

    def test_custom_cli_has_no_vendor_login_and_cannot_mask_missing_vendor(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            peer = AgentSpec("Host", "custom", str(root / "cli"), binary=sys.executable)
            gate = roster_account_gate(backend="local", builders=[peer], judges=[], home_dir=root)
            self.assertEqual((gate["ready"], gate["required"], gate["logged_in"]), (True, 0, 0))
            self.assertEqual(gate["label"], "Custom CLI")
            vendor = AgentSpec("Review", "codex", str(root / "empty"))
            mixed = roster_account_gate(backend="local", builders=[peer], judges=[vendor], home_dir=root)
            self.assertEqual((mixed["ready"], mixed["required"], mixed["missing"]), (False, 1, ["Review"]))
            self.assertFalse(roster_account_gate(backend="local", builders=[], judges=[])["ready"])

    def test_agy_slot_command_uses_its_own_server(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("Agent-AGY", "agy", str(root / "slot-a"), model="gemini-4-neon-low")
            cmd, env = build_command_and_env(spec, "ping", root / "ws", read_only=True, backend="local")
            self.assertEqual(cmd[0], "agy")
            self.assertIn("--no-server", cmd)
            self.assertEqual(env["HOME"], str((root / "slot-a").resolve()))

    def test_failover_reads_the_second_profile_auth_file(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            first = root / "first"
            second = root / "second"
            for path, blob in ((first, b"ACCOUNT-A"), (second, b"ACCOUNT-B")):
                path.mkdir()
                (path / "auth.bin").write_bytes(blob)
            script = """import hashlib, os, pathlib, sys
home = pathlib.Path(os.environ['HOME'])
blob = (home / 'auth.bin').read_bytes()
print(hashlib.sha256(blob).hexdigest()[:12])
if blob == b'ACCOUNT-A':
    sys.stderr.write('usage limit\\n')
    sys.exit(1)
"""
            agent = AgentSpec(
                "writer", "custom", profile_dirs=[str(first), str(second)],
                binary=sys.executable, custom_args=["-c", script],
            )
            result = run_with_failover(run_agent_local, agent, "run", root)
            self.assertTrue(result.ok, result.stderr)
            self.assertEqual(agent.slots()["active_slot"], 2)
            self.assertEqual(agent.slots()["failovers"], 1)
            self.assertEqual(result.stdout.strip(), hashlib.sha256(b"ACCOUNT-B").hexdigest()[:12])
            self.assertNotEqual(
                hashlib.sha256(b"ACCOUNT-A").hexdigest()[:12],
                hashlib.sha256(b"ACCOUNT-B").hexdigest()[:12],
            )


if __name__ == "__main__":
    unittest.main()

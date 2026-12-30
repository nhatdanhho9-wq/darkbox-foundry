"""Docker network default and OAuth mount policy."""
from __future__ import annotations

import pathlib
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec, build_command_and_env, describe_isolation


class TestOauthEgressPolicy(unittest.TestCase):
    def test_default_network_is_none_and_profile_is_read_only(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("c1", "codex", str(root / "profile"), model="gpt-6.3-astra")
            cmd, _ = build_command_and_env(
                spec, "build", root / "ws", backend="docker", arsenal_dir=root / "arsenal",
            )
            self.assertEqual(cmd[cmd.index("--network") + 1], "none")
            self.assertIn(f"{(root / 'profile').resolve()}:/profile:ro", cmd)
            self.assertIn("HOME=/profile", cmd)
            self.assertNotIn("FOUNDRY_OAUTH_MOUNT=denied", cmd)

    def test_open_network_omits_profile_until_egress_is_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("c1", "codex", str(root / "profile"))
            closed, _ = build_command_and_env(
                spec, "build", root / "ws", backend="docker", docker_network="bridge",
            )
            self.assertEqual(closed[closed.index("--network") + 1], "bridge")
            self.assertNotIn("HOME=/profile", closed)
            self.assertIn("FOUNDRY_OAUTH_MOUNT=denied", closed)
            self.assertFalse(any("/profile" in part for part in closed))

            opened, _ = build_command_and_env(
                spec, "build", root / "ws", backend="docker",
                docker_network="bridge", allow_oauth_egress=True,
            )
            self.assertIn(f"{(root / 'profile').resolve()}:/profile:ro", opened)
            self.assertIn("FOUNDRY_OAUTH_EGRESS=opt-in", opened)
            self.assertIn("sh", opened)
            self.assertIn("-i", opened)
            self.assertEqual(opened[-1], "-")
            self.assertTrue(any("/tmp/foundry-home" in part for part in opened))

    def test_local_backend_is_described_as_host_shared(self) -> None:
        local = describe_isolation(backend="local")
        self.assertEqual(local["filesystem"], "host-shared")
        self.assertEqual(local["network"], "host-shared")
        self.assertIn("shares the host filesystem", local["note"])
        closed = describe_isolation(backend="docker")
        self.assertEqual(closed["network"], "none")
        self.assertEqual(closed["oauth_mount"], "ro")
        self.assertIn("/workspace", closed["note"])
        self.assertIn("/arsenal", closed["note"])
        self.assertNotIn("no path out", closed["note"].lower())
        opened = describe_isolation(backend="docker", docker_network="bridge", allow_oauth_egress=False)
        self.assertEqual(opened["oauth_mount"], "denied")

    def test_network_none_docs_and_notes_disclose_shared_mount_staging(self) -> None:
        closed = describe_isolation(backend="docker", docker_network="none")
        note_low = closed["note"].lower()
        self.assertIn("/workspace", note_low)
        self.assertIn("/arsenal", note_low)
        self.assertNotIn("has no egress path", note_low)
        self.assertNotIn("has no path out", note_low)

        repo_root = pathlib.Path(__file__).resolve().parent.parent
        for rel in ("AI_BOOTSTRAP_PLAYBOOK.md", "README.md", "docs/SECURITY_MODEL.md"):
            txt = (repo_root / rel).read_text(encoding="utf-8").lower()
            self.assertNotIn("has no path out", txt, f"{rel} still claims token has no path out under --network none")
            self.assertIn("/workspace", txt, f"{rel} missing /workspace shared-mount disclosure")
            self.assertIn("/arsenal", txt, f"{rel} missing /arsenal shared-mount disclosure")


if __name__ == "__main__":
    unittest.main()

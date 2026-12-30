"""Docker network default and OAuth mount policy."""
from __future__ import annotations

import base64
import json
import pathlib
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec, build_command_and_env, describe_isolation
from darkbox_foundry.judge import _snapshot_workspace, promote_clean_tree


class TestOauthEgressPolicy(unittest.TestCase):
    def test_default_docker_is_fail_closed_no_network_no_profile_ro_arsenal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("c1", "codex", str(root / "profile"), model="gpt-6.3-astra")
            cmd, _ = build_command_and_env(
                spec, "build", root / "ws", backend="docker", arsenal_dir=root / "arsenal",
            )
            self.assertEqual(cmd[cmd.index("--network") + 1], "none")
            self.assertIn("FOUNDRY_OAUTH_MOUNT=denied", cmd)
            self.assertIn("HOME=/tmp/foundry-no-oauth", cmd)
            self.assertFalse(any("/profile" in part for part in cmd))
            self.assertIn(f"{(root / 'arsenal').resolve()}:/arsenal:ro", cmd)

    def test_open_network_omits_profile_until_egress_is_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("c1", "codex", str(root / "profile"))
            closed, _ = build_command_and_env(
                spec, "build", root / "ws", backend="docker", docker_network="bridge",
                arsenal_dir=root / "arsenal",
            )
            self.assertEqual(closed[closed.index("--network") + 1], "bridge")
            self.assertNotIn("HOME=/profile", closed)
            self.assertIn("FOUNDRY_OAUTH_MOUNT=denied", closed)
            self.assertFalse(any("/profile" in part for part in closed))
            self.assertIn(f"{(root / 'arsenal').resolve()}:/arsenal:ro", closed)

            opened, _ = build_command_and_env(
                spec, "build", root / "ws", backend="docker",
                docker_network="bridge", allow_oauth_egress=True,
                arsenal_dir=root / "arsenal", arsenal_writable=True,
            )
            self.assertIn(f"{(root / 'profile').resolve()}:/profile:ro", opened)
            self.assertIn(f"{(root / 'arsenal').resolve()}:/arsenal", opened)
            self.assertNotIn(f"{(root / 'arsenal').resolve()}:/arsenal:ro", opened)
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
        self.assertEqual(closed["oauth_mount"], "denied")
        self.assertEqual(closed["arsenal_mount"], "ro")
        self.assertIn("/workspace", closed["note"])
        self.assertIn("/arsenal", closed["note"])
        self.assertNotIn("no path out", closed["note"].lower())
        opened = describe_isolation(backend="docker", docker_network="bridge", allow_oauth_egress=False)
        self.assertEqual(opened["oauth_mount"], "denied")
        opt_in = describe_isolation(backend="docker", docker_network="bridge", allow_oauth_egress=True)
        self.assertEqual(opt_in["oauth_mount"], "ro")
        self.assertEqual(opt_in["arsenal_mount"], "ro")

    def test_opencode_refused_in_zone2_read_only_mode(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("o1", "opencode", str(root / "profile"), model="opencode/free")
            # Zone 1 build mode is permitted
            z1_cmd, _ = build_command_and_env(spec, "build", root / "ws", read_only=False, backend="local")
            self.assertEqual(z1_cmd[0], "opencode")
            # Zone 2 host read-only mode fails closed
            with self.assertRaises(ValueError) as ctx:
                build_command_and_env(spec, "audit", root / "ops", read_only=True, backend="local")
            self.assertIn("opencode", str(ctx.exception).lower())
            self.assertIn("read-only", str(ctx.exception).lower())

    def test_promote_clean_tree_drops_raw_and_encoded_profile_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            prof, scratch, dest = root / "profile", root / "scratch", root / "dest"
            for d in (prof, scratch, dest):
                d.mkdir()
            token = "vendor_oauth_opaque_secret_slot1_73910482"
            (prof / "auth.json").write_text(json.dumps({"access_token": token}), encoding="utf-8")
            (scratch / "ok.py").write_text("x = 1\n", encoding="utf-8")
            (scratch / "raw.txt").write_text(token + "\n", encoding="utf-8")
            (scratch / "b64.txt").write_text(base64.b64encode(token.encode()).decode(), encoding="utf-8")
            refused = promote_clean_tree(scratch, dest, [prof])
            self.assertTrue((dest / "ok.py").is_file())
            self.assertFalse((dest / "raw.txt").exists())
            self.assertFalse((dest / "b64.txt").exists())
            self.assertIn("raw.txt", refused)
            self.assertIn("b64.txt", refused)
            self.assertNotIn(token, (dest / "ok.py").read_text(encoding="utf-8"))

    def test_promote_clean_tree_preserves_parallel_peer_edits_via_baseline_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            prof, scratch2, dest = root / "profile", root / "scratch2", root / "dest"
            for d in (prof, scratch2, dest):
                d.mkdir()
            (scratch2 / "shared.py").write_text("version = 1\n", encoding="utf-8")
            baseline2 = _snapshot_workspace(scratch2)
            # Peer 1 already promoted an updated shared.py onto dest while Peer 2 did not touch shared.py
            (dest / "shared.py").write_text("version = 2  # peer 1 edit\n", encoding="utf-8")
            (scratch2 / "peer2_only.py").write_text("ok = True\n", encoding="utf-8")

            refused = promote_clean_tree(scratch2, dest, [prof], baseline_hashes=baseline2)
            self.assertEqual(refused, [])
            self.assertEqual((dest / "shared.py").read_text(encoding="utf-8"), "version = 2  # peer 1 edit\n")
            self.assertEqual((dest / "peer2_only.py").read_text(encoding="utf-8"), "ok = True\n")

            # Also verify plain string SHA-256 baseline_hashes work identically to (size, sha256) tuples
            str_baseline = {k: v[1] for k, v in baseline2.items()}
            (dest / "shared.py").write_text("version = 3  # peer 1 edit\n", encoding="utf-8")
            refused_str = promote_clean_tree(scratch2, dest, [prof], baseline_hashes=str_baseline)
            self.assertEqual(refused_str, [])
            self.assertEqual((dest / "shared.py").read_text(encoding="utf-8"), "version = 3  # peer 1 edit\n")

    def test_network_none_docs_and_notes_disclose_fail_closed_and_opt_in_risks(self) -> None:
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
            self.assertIn("/workspace", txt, f"{rel} missing /workspace mount disclosure")
            self.assertIn("/arsenal", txt, f"{rel} missing /arsenal mount disclosure")


if __name__ == "__main__":
    unittest.main()

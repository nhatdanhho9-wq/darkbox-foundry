"""Exercise round transfer with real POSIX tar and a subprocess transport."""
import os
import pathlib
import sys
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.sandbox import run_foundry_loop
from darkbox_foundry.ssh_backend import SSHConfig


class RemoteRound(unittest.TestCase):
    def test_transfer_and_merge(self):
        if os.name != "posix":
            self.skipTest("POSIX shell transport")
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            transport = root / "transport"
            transport.write_text('#!/bin/sh\nfor arg do cmd=$arg; done\nexec sh -c "$cmd"\n')
            transport.chmod(0o700)
            cfg = SSHConfig(host="example.org", user="builder", ssh_binary=str(transport),
                            remote_workspace=str(root / "guest"))
            program = """from pathlib import Path
import sys
assert (Path.cwd().parent.name == 'guest') and Path('BOARD.md').is_file()
name = sys.argv[1]
Path(name+'.txt').write_text(name)
Path('inbox/r001_'+name+'.md').write_text('Remote peer '+name)
"""
            builders = [AgentSpec(name, "custom", str(root / name), binary=sys.executable,
                                  custom_args=["-c", program, name]) for name in ("left", "right")]
            run_foundry_loop(workspace_dir=root / "work", arsenal_dir=root / "arsenal",
                             runs_archive_dir=root / "runs", ops_room_dir=root / "ops",
                             backend="ssh", ssh_config=cfg, builders=builders, stagger_sec=0,
                             probe_capabilities=False, max_rounds=1)
            for name in ("left", "right"):
                self.assertEqual((root / "work" / (name + ".txt")).read_text(), name)
                self.assertIn("Remote peer " + name, (root / "work/BOARD.md").read_text())

    def test_sync_ssh_profile_slot_allowlist_and_boundary(self):
        from unittest.mock import patch
        import io
        import tarfile
        from darkbox_foundry.remote_workspace import _remote_shell_dir, sync_ssh_builder_profiles, sync_ssh_profile_slot

        self.assertEqual(_remote_shell_dir("~/.darkbox-profiles/grok-slot-3"), '"$HOME"/.darkbox-profiles/grok-slot-3')
        self.assertEqual(_remote_shell_dir("/home/foundry/.darkbox-profiles/grok-slot-3"), "/home/foundry/.darkbox-profiles/grok-slot-3")
        for bad in ("~", "~/", "/", "/tmp/../etc", "relative/path", "/tmp/bad\npath"):
            with self.assertRaises(ValueError):
                _remote_shell_dir(bad)

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            src = root / "grok-slot-3"
            (src / ".grok").mkdir(parents=True)
            (src / ".grok" / "auth.json").write_text('{"https://auth.x.ai::1":{"key":"ok"}}', encoding="utf-8")
            (src / "quota_live.json").write_text('{"week_pct": 99}', encoding="utf-8")
            (src / ".ssh").mkdir()
            (src / ".ssh" / "id_rsa").write_text("MUST-NOT-SYNC", encoding="utf-8")
            (src / ".grok" / "sessions").mkdir()
            (src / ".grok" / "sessions" / "s1.json").write_text("skip", encoding="utf-8")

            captured = []

            def fake_run(argv, **kwargs):
                captured.append((argv, kwargs.get("input")))
                class _R:
                    returncode = 0
                return _R()

            cfg = SSHConfig(host="example.org", user="foundry", remote_workspace="/home/foundry/ws")
            with patch("darkbox_foundry.remote_workspace.subprocess.run", side_effect=fake_run):
                res = sync_ssh_profile_slot(cfg, "grok", src, "/home/foundry/.darkbox-profiles/grok-slot-3")
                self.assertTrue(res["synced"])
                self.assertEqual(sorted(res["files"]), [".grok/auth.json", "quota_live.json"])
                self.assertEqual(len(captured), 1)
                tf = tarfile.open(fileobj=io.BytesIO(captured[0][1]), mode="r:")
                names = sorted(tf.getnames())
                self.assertEqual(names, [".grok/auth.json", "quota_live.json"])
                self.assertFalse(any(".ssh" in n or "sessions" in n for n in names))

                # Unauthenticated / custom adapter slots are safely skipped without invoking SSH
                empty_slot = root / "grok-empty"
                empty_slot.mkdir()
                res_empty = sync_ssh_profile_slot(cfg, "grok", empty_slot, "/home/foundry/.darkbox-profiles/grok-empty")
                self.assertFalse(res_empty["synced"])
                res_custom = sync_ssh_profile_slot(cfg, "custom", src, "/home/foundry/.darkbox-profiles/custom-1")
                self.assertFalse(res_custom["synced"])
                self.assertEqual(len(captured), 1)

                # Builder list sync pushes configured slots cleanly (cross-platform POSIX remote paths)
                specs = [AgentSpec("Agent-Grok-2", "grok", "~/.darkbox-profiles/grok-slot-3")]
                batch = sync_ssh_builder_profiles(cfg, specs, home_dir=root, profiles_root=root)
                self.assertEqual(len(batch), 1)
                self.assertTrue(batch[0]["synced"])

                # AGY unified login sync auto-creates headless -session marker and includes GEMINI.md + skills
                agy_src = root / "agy-slot-4"
                (agy_src / ".gemini" / "antigravity-cli").mkdir(parents=True)
                (agy_src / ".gemini" / "antigravity-cli" / "antigravity-oauth-token-unified").write_text(
                    '{"unified": true, "id_token_email": "agy-sync@example.com"}', encoding="utf-8"
                )
                (agy_src / ".gemini" / "GEMINI.md").write_text("# Shared Rules\n", encoding="utf-8")
                (agy_src / ".gemini" / "config" / "skills" / "graphify").mkdir(parents=True)
                (agy_src / ".gemini" / "config" / "skills" / "graphify" / "SKILL.md").write_text("# Graphify\n", encoding="utf-8")
                (agy_src / ".ssh").mkdir()
                (agy_src / ".ssh" / "id_rsa").write_text("MUST-NOT-SYNC", encoding="utf-8")

                captured.clear()
                res_agy = sync_ssh_profile_slot(cfg, "agy", agy_src, "/home/foundry/.darkbox-profiles/agy-slot-4")
                self.assertTrue(res_agy["synced"])
                tf_agy = tarfile.open(fileobj=io.BytesIO(captured[0][1]), mode="r:")
                agy_names = set(tf_agy.getnames())
                self.assertIn(".gemini/antigravity-cli/antigravity-oauth-token-unified", agy_names)
                self.assertIn(".gemini/antigravity-cli/antigravity-oauth-token-unified-session", agy_names)
                self.assertIn(".gemini/GEMINI.md", agy_names)
                self.assertIn(".gemini/config/skills/graphify/SKILL.md", agy_names)
                self.assertFalse(any(".ssh" in n for n in agy_names))

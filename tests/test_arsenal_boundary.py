"""Verify SSH skill promotion with real tar bytes and isolated local profiles."""
import io
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from darkbox_foundry import remote_workspace as remote
from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.skill_sync import sync_all_profiles
from darkbox_foundry.ssh_backend import SSHConfig


class ArsenalBoundary(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.host = self.root / "host"
        self.cfg = SSHConfig(host="example.org", user="builder")

    def pull(self, members):
        def send(*args, stdout, **kwargs):
            with tarfile.open(fileobj=stdout, mode="w") as archive:
                for name, content in members:
                    info = tarfile.TarInfo(name)
                    if content is None:
                        info.type = tarfile.SYMTYPE
                        info.linkname = "SKILL.md"
                        archive.addfile(info)
                    else:
                        info.size = len(content)
                        archive.addfile(info, io.BytesIO(content))
        with patch.object(remote.subprocess, "run", side_effect=send):
            return remote.download_remote_arsenal_skills(self.cfg, self.host)

    def test_invalid_member_never_promotes_partial_skill(self):
        members = [("skills/clean/SKILL.md", b"ok")]
        for index, (name, content) in enumerate([
            ("scripts/link", None), ("../escape", b"x"),
            ("scripts/huge", b"x" * (remote._ARSENAL_MAX_FILE_BYTES + 1)),
            ("auth.json", b"{}"), ("SKILL.md", b"duplicate"),
            ("build/data", b"ghp_" + b"x" * 30),
            ("notes", b" " * 300_000 + b".".join([b"100", b"65", b"1", b"2"])),
        ]):
            prefix = f"skills/bad{index}/"
            members.extend([(prefix + "SKILL.md", b"title"), (prefix + name, content)])
        result = self.pull(members)
        self.assertEqual(result["synced_skills"], ["clean"])
        self.assertEqual(len(result["rejected"]), 7)
        self.assertEqual([p.name for p in (self.host / "skills").iterdir()], ["clean"])

    def test_over_budget_preserves_existing_skill(self):
        old = self.host / "skills" / "trial" / "SKILL.md"
        old.parent.mkdir(parents=True)
        old.write_bytes(b"old")
        with patch.object(remote, "_ARSENAL_MAX_FILES", 1):
            result = self.pull([("skills/trial/SKILL.md", b"new"), ("skills/trial/tool", b"run")])
        self.assertFalse(result["ok"])
        self.assertEqual(old.read_bytes(), b"old")

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks")
    def test_local_symlink_in_destination_never_receives_guest_files(self):
        for level in ("skills", "skills/trial", "skills/trial/scripts"):
            with self.subTest(level=level):
                self.host = self.root / level.replace("/", "_")
                outside = self.root / "outside"
                outside.mkdir(exist_ok=True)
                target = self.host / level
                target.parent.mkdir(parents=True)
                target.symlink_to(outside, target_is_directory=True)
                result = self.pull([("skills/trial/SKILL.md", b"new"), ("skills/trial/scripts/check", b"run")])
                self.assertEqual(result["synced_skills"], [])
                self.assertFalse(list(outside.iterdir()))
                self.assertFalse((self.host / "skills/trial/SKILL.md").exists())

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_portable_sync_refreshes_executable_only_change(self):
        source = self.root / "skills/demo"
        source.mkdir(parents=True)
        (source / "SKILL.md").write_bytes(b"demo")
        tool = source / "tool"
        tool.write_bytes(b"check")
        tool.chmod(0o644)
        for mode in (0o644, 0o755, 0o644):
            tool.chmod(mode)
            sync_all_profiles([AgentSpec("judge", "codex", str(self.host))],
                              rules_file=None, skill_roots=[source.parent], portable=True)
            self.assertEqual((self.host / "skills/demo/tool").stat().st_mode & 0o777, mode)

    def test_shell_paths_and_host_home_rejected_before_transfer(self):
        for value in ("/.", "~/.", "~/./", "//", "~/sub/..", "~/"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                remote._remote_shell_dir(value)
        (self.host / ".codex").mkdir(parents=True)
        (self.host / ".codex/auth.json").write_text("{}")
        with patch.object(Path, "home", return_value=self.host), patch.object(remote.subprocess, "run") as run:
            self.assertFalse(remote.sync_ssh_profile_slot(self.cfg, "codex", self.host, "/tmp/slot")["synced"])
            run.assert_not_called()

    def test_catalog_pull_preserves_existing_host_entries_and_is_idempotent(self):
        self.host.mkdir()
        catalog = self.host / "CATALOG.md"
        catalog.write_bytes(b"# Catalog\n- host\n")
        for _ in range(2):
            result = self.pull([("CATALOG.md", b"# Catalog\n- guest\n")])
            self.assertTrue(result["catalog_synced"])
            self.assertEqual(catalog.read_bytes(), b"# Catalog\n- host\n- guest\n")

    def test_private_paths_and_credential_files_never_promoted(self):
        name = "ghp_" + "x" * 24
        entries = [(f"skills/{name}/SKILL.md", b"no")]
        for i, leaf in enumerate((".ssh/config", "id_ed25519", ".npmrc", "scripts/.env.local")):
            entries.extend([(f"skills/test{i}/SKILL.md", b"no"), (f"skills/test{i}/{leaf}", b"private")])
        result = self.pull(entries)
        self.assertFalse(result["synced_skills"])
        self.assertNotIn(name, str(result))

    @unittest.skipUnless(os.name == "posix", "POSIX symlinks")
    def test_profile_skills_and_backup_roots_cannot_redirect_writes(self):
        source = self.root / "common" / "trial"
        source.mkdir(parents=True)
        (source / "SKILL.md").write_bytes(b"guide")
        outside = self.root / "outside"
        outside.mkdir()
        for subdir in (".claude", ".claude/skills", ".foundry-backups"):
            with self.subTest(target=subdir):
                target = self.host / subdir.replace("/", "-") / subdir
                profile = target.parents[len(Path(subdir).parts) - 1]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(outside, target_is_directory=True)
                with self.assertRaises(ValueError):
                    sync_all_profiles([AgentSpec("advisor", "claude", str(profile))],
                                      rules_file=None, skill_roots=[source.parent], portable=True)
                self.assertEqual(list(outside.iterdir()), [])

    def test_remote_edits_and_deletions_cannot_erase_concurrent_host_updates(self):
        self.host.mkdir()
        shared = self.host / "shared"
        for guest_action in ("edit", "delete"):
            shared.write_text("base")
            baseline = remote.snapshot_ssh_workspace(self.host)
            shared.write_text("host edit")

            def transfer(*args, stdout, **kwargs):
                with tarfile.open(fileobj=stdout, mode="w") as tar:
                    for name in (["other", "shared"] if guest_action == "edit" else ["other"]):
                        entry = tarfile.TarInfo(name)
                        entry.size = 1
                        tar.addfile(entry, io.BytesIO(b"x"))
            with self.subTest(action=guest_action), patch.object(remote.subprocess, "run", side_effect=transfer):
                with self.assertRaisesRegex(ValueError, "concurrent"):
                    remote.download_round(self.cfg, self.host, baseline)
                self.assertEqual(shared.read_text(), "host edit")
                self.assertFalse((self.host / "other").exists())

    def _run_download(self, workspace: Path, baseline: dict, files):
        def transfer(*args, stdout, **kwargs):
            with tarfile.open(fileobj=stdout, mode="w") as tar:
                for item in files:
                    name, data = item[0], item[1]
                    mode = item[2] if len(item) > 2 else 0o644
                    entry = tarfile.TarInfo(name)
                    entry.size = len(data)
                    entry.mode = mode
                    tar.addfile(entry, io.BytesIO(data))
        with patch.object(remote.subprocess, "run", side_effect=transfer):
            remote.download_round(self.cfg, workspace, baseline)

    def test_concurrent_new_file_on_host_and_guest_rejects_before_first_write(self):
        ws = self.root / "ws_new_conflict"
        ws.mkdir()
        (ws / "base.txt").write_text("base\n", encoding="utf-8")
        baseline = remote.snapshot_ssh_workspace(ws)

        # Both host and guest create the same brand-new file with different content.
        (ws / "note.md").write_text("host note\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "concurrent"):
            self._run_download(ws, baseline, [
                ("000_first.txt", b"must-not-write\n"),
                ("base.txt", b"base\n"),
                ("note.md", b"guest note\n"),
            ])
        self.assertEqual((ws / "note.md").read_text(encoding="utf-8"), "host note\n")
        self.assertFalse((ws / "000_first.txt").exists())

    def test_concurrent_new_file_identical_bytes_converges_and_exec_mismatch_conflicts(self):
        ws = self.root / "ws_new_converge"
        ws.mkdir()
        baseline = remote.snapshot_ssh_workspace(ws)

        same = ws / "same.txt"
        same.write_bytes(b"identical\n")
        if os.name == "posix":
            same.chmod(0o600)
        self._run_download(ws, baseline, [
            ("same.txt", b"identical\n", 0o644),
            ("guest_only.txt", b"from guest\n", 0o644),
        ])
        self.assertEqual((ws / "guest_only.txt").read_text(encoding="utf-8"), "from guest\n")
        if os.name == "posix":
            self.assertEqual(same.stat().st_mode & 0o777, 0o600)

        if os.name == "posix":
            baseline2 = remote.snapshot_ssh_workspace(ws)
            tool = ws / "tool.sh"
            tool.write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
            tool.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "concurrent"):
                self._run_download(ws, baseline2, [
                    ("000_other.txt", b"nope\n", 0o644),
                    ("same.txt", b"identical\n", 0o644),
                    ("guest_only.txt", b"from guest\n", 0o644),
                    ("tool.sh", b"#!/bin/sh\necho hi\n", 0o755),
                ])
            self.assertFalse((ws / "000_other.txt").exists())
            self.assertEqual(tool.stat().st_mode & 0o777, 0o644)

    def test_workspace_merge_handles_host_deletes_type_collisions_and_symlinks(self):
        ws = self.root / "ws_edges"
        ws.mkdir()
        (ws / "keep.txt").write_bytes(b"keep\n")
        (ws / "drop_on_host.txt").write_bytes(b"old\n")
        (ws / "swap_file").write_bytes(b"becomes dir\n")
        (ws / "swap_dir").mkdir()
        (ws / "swap_dir" / "old.txt").write_bytes(b"becomes file\n")
        if os.name == "posix":
            (ws / "pre_link.txt").symlink_to("keep.txt")
        baseline = remote.snapshot_ssh_workspace(ws)

        # Host deletes drop_on_host.txt while guest leaves it untouched -> keep deletion.
        # Guest refactors swap_file -> swap_file/child.txt and swap_dir/old.txt -> swap_dir.
        (ws / "drop_on_host.txt").unlink()
        self._run_download(ws, baseline, [
            ("keep.txt", b"keep\n"),
            ("drop_on_host.txt", b"old\n"),
            ("swap_file/child.txt", b"inside\n"),
            ("swap_dir", b"now regular\n"),
        ])
        self.assertFalse((ws / "drop_on_host.txt").exists())
        self.assertEqual((ws / "swap_file" / "child.txt").read_text(encoding="utf-8"), "inside\n")
        self.assertTrue((ws / "swap_dir").is_file())
        self.assertEqual((ws / "swap_dir").read_text(encoding="utf-8"), "now regular\n")
        if os.name == "posix":
            self.assertTrue((ws / "pre_link.txt").is_symlink())

        # Host deletes keep.txt while guest edits it -> conflict before any write.
        baseline2 = remote.snapshot_ssh_workspace(ws)
        (ws / "keep.txt").unlink()
        with self.assertRaisesRegex(ValueError, "concurrent"):
            self._run_download(ws, baseline2, [
                ("000_no.txt", b"no\n"),
                ("keep.txt", b"guest edited\n"),
                ("swap_file/child.txt", b"inside\n"),
                ("swap_dir", b"now regular\n"),
            ])
        self.assertFalse((ws / "000_no.txt").exists())
        self.assertFalse((ws / "keep.txt").exists())

        # Host creates file `box` while guest creates `box/item.txt` -> conflict before any write.
        baseline3 = remote.snapshot_ssh_workspace(ws)
        (ws / "box").write_text("host file\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "concurrent"):
            self._run_download(ws, baseline3, [
                ("000_no.txt", b"no\n"),
                ("box/item.txt", b"guest nested\n"),
                ("swap_file/child.txt", b"inside\n"),
                ("swap_dir", b"now regular\n"),
            ])
        self.assertFalse((ws / "000_no.txt").exists())
        self.assertTrue((ws / "box").is_file())

        # Host creates empty dir `empty_box/` while guest creates file `empty_box` -> conflict before any write.
        (ws / "empty_box").mkdir()
        with self.assertRaisesRegex(ValueError, "concurrent"):
            self._run_download(ws, baseline3, [
                ("000_no.txt", b"no\n"),
                ("empty_box", b"guest file\n"),
                ("swap_file/child.txt", b"inside\n"),
                ("swap_dir", b"now regular\n"),
            ])
        self.assertFalse((ws / "000_no.txt").exists())
        self.assertTrue((ws / "empty_box").is_dir())

        if os.name == "posix":
            # Pre-existing symlink target collides with guest regular file -> refused before any write.
            with self.assertRaisesRegex(ValueError, "symlink"):
                self._run_download(ws, baseline3, [
                    ("000_no.txt", b"no\n"),
                    ("pre_link.txt", b"overwrite link\n"),
                    ("swap_file/child.txt", b"inside\n"),
                    ("swap_dir", b"now regular\n"),
                ])
            self.assertFalse((ws / "000_no.txt").exists())
            self.assertTrue((ws / "pre_link.txt").is_symlink())

            # Symlinked ancestor directory collides with guest nested write -> refused before any write.
            outside = self.root / "outside_ws"
            outside.mkdir()
            (ws / "linked_sub").symlink_to(outside, target_is_directory=True)
            baseline4 = remote.snapshot_ssh_workspace(ws)
            with self.assertRaisesRegex(ValueError, "symlink"):
                self._run_download(ws, baseline4, [
                    ("000_no.txt", b"no\n"),
                    ("linked_sub/escape.txt", b"bad\n"),
                    ("swap_file/child.txt", b"inside\n"),
                    ("swap_dir", b"now regular\n"),
                ])
            self.assertFalse((ws / "000_no.txt").exists())
            self.assertEqual(list(outside.iterdir()), [])

    def _pull_with_baselines(self, members, *, baseline=None, remote_baseline=None, remote_catalog_lines=None):
        def send(*args, stdout, **kwargs):
            with tarfile.open(fileobj=stdout, mode="w") as archive:
                for item in members:
                    name, content = item[0], item[1]
                    mode = item[2] if len(item) > 2 else 0o644
                    info = tarfile.TarInfo(name)
                    info.size = len(content)
                    info.mode = mode
                    archive.addfile(info, io.BytesIO(content))
        with patch.object(remote.subprocess, "run", side_effect=send):
            return remote.download_remote_arsenal_skills(
                self.cfg,
                self.host,
                baseline=baseline,
                remote_baseline=remote_baseline,
                remote_catalog_lines=remote_catalog_lines,
            )

    def test_arsenal_3way_merge_blocks_stale_guest_and_concurrent_host_changes(self):
        gate = self.host / "skills" / "gate"
        (gate / "scripts").mkdir(parents=True)
        (gate / "SKILL.md").write_bytes(b"# Gate v2\n")
        (gate / "scripts" / "check.py").write_bytes(b"print('v2-host')\n")

        # 1. Direct call without baseline fails closed against existing host skill.
        res_nobase = self._pull_with_baselines([
            ("skills/gate/SKILL.md", b"# Gate v1\n"),
            ("skills/gate/scripts/check.py", b"print('v1-stale')\n", 0o755),
            ("skills/brand-new/SKILL.md", b"# New\n"),
        ])
        self.assertIn("gate", res_nobase["conflicts"])
        self.assertIn("skills/gate:version_conflict", res_nobase["rejected"])
        self.assertEqual(res_nobase["synced_skills"], ["brand-new"])
        self.assertEqual((gate / "scripts" / "check.py").read_bytes(), b"print('v2-host')\n")

        # 2. Reused guest with stale v1 (untouched OR edited from v1) is rejected; host v2 stays intact.
        host_base = remote.snapshot_arsenal_skills(self.host)
        stale_guest_dir = self.root / "stale_guest" / "skills" / "gate"
        (stale_guest_dir / "scripts").mkdir(parents=True)
        (stale_guest_dir / "SKILL.md").write_bytes(b"# Gate v1\n")
        (stale_guest_dir / "scripts" / "check.py").write_bytes(b"print('v1-stale')\n")
        (stale_guest_dir / "scripts" / "check.py").chmod(0o755)
        legacy_guest_dir = self.root / "stale_guest" / "skills" / "legacy-only"
        legacy_guest_dir.mkdir(parents=True)
        (legacy_guest_dir / "SKILL.md").write_bytes(b"# Legacy\n")
        remote_base = remote.snapshot_arsenal_skills(self.root / "stale_guest")

        # 2a. Untouched stale v1 + untouched legacy-only skill not on host.
        res_stale = self._pull_with_baselines([
            ("skills/gate/SKILL.md", b"# Gate v1\n"),
            ("skills/gate/scripts/check.py", b"print('v1-stale')\n", 0o755),
            ("skills/legacy-only/SKILL.md", b"# Legacy\n"),
        ], baseline=host_base, remote_baseline=remote_base)
        self.assertEqual(res_stale["synced_skills"], [])
        self.assertIn("skills/gate:stale_remote", res_stale["rejected"])
        self.assertFalse((self.host / "skills" / "legacy-only").exists())
        self.assertEqual((gate / "scripts" / "check.py").read_bytes(), b"print('v2-host')\n")

        # 2b. Guest edits stale v1 -> v1b while host has v2.
        res_diverged = self._pull_with_baselines([
            ("skills/gate/SKILL.md", b"# Gate v1b\n"),
            ("skills/gate/scripts/check.py", b"print('v1b-guest')\n", 0o755),
        ], baseline=host_base, remote_baseline=remote_base)
        self.assertEqual(res_diverged["synced_skills"], [])
        self.assertIn("skills/gate:stale_base_conflict", res_diverged["rejected"])
        self.assertEqual((gate / "scripts" / "check.py").read_bytes(), b"print('v2-host')\n")

        # 3. Aligned base, then concurrent host edit, host delete, and concurrent new skill creation.
        aligned_base = remote.snapshot_arsenal_skills(self.host)
        (gate / "scripts" / "check.py").write_bytes(b"print('v3-host')\n")
        (self.host / "skills" / "brand-new" / "SKILL.md").unlink()
        (self.host / "skills" / "brand-new").rmdir()
        race_skill = self.host / "skills" / "race-new"
        race_skill.mkdir()
        (race_skill / "SKILL.md").write_bytes(b"# Host race\n")

        res_conc = self._pull_with_baselines([
            ("skills/gate/SKILL.md", b"# Gate v3-guest\n"),
            ("skills/gate/scripts/check.py", b"print('v3-guest')\n", 0o755),
            ("skills/brand-new/SKILL.md", b"# Guest resurrected\n"),
            ("skills/race-new/SKILL.md", b"# Guest race\n"),
        ], baseline=aligned_base, remote_baseline=aligned_base)
        self.assertEqual(res_conc["synced_skills"], [])
        self.assertEqual(sorted(res_conc["conflicts"]), ["brand-new", "gate", "race-new"])
        self.assertEqual((gate / "scripts" / "check.py").read_bytes(), b"print('v3-host')\n")
        self.assertFalse((self.host / "skills" / "brand-new").exists())
        self.assertEqual((race_skill / "SKILL.md").read_bytes(), b"# Host race\n")

        # 4. Stale pre-round guest CATALOG.md lines are not re-appended onto host CATALOG.md.
        catalog = self.host / "CATALOG.md"
        catalog.write_bytes(b"# Catalog\n- host-entry\n")
        res_cat = self._pull_with_baselines(
            [("CATALOG.md", b"# Catalog\n- stale-old-guest\n- fresh-guest\n")],
            baseline=aligned_base,
            remote_baseline=aligned_base,
            remote_catalog_lines=frozenset({b"# Catalog", b"- stale-old-guest"}),
        )
        self.assertTrue(res_cat["catalog_synced"])
        self.assertEqual(catalog.read_bytes(), b"# Catalog\n- host-entry\n- fresh-guest\n")

    def test_arsenal_clean_fast_forward_replaces_entire_skill_directory_atomically(self):
        gate = self.host / "skills" / "gate"
        (gate / "scripts").mkdir(parents=True)
        (gate / "SKILL.md").write_bytes(b"# Gate v1\n")
        (gate / "scripts" / "obsolete.py").write_bytes(b"print('remove me')\n")
        (gate / "scripts" / "check.py").write_bytes(b"print('v1')\n")
        if os.name == "posix":
            (gate / "scripts" / "check.py").chmod(0o644)

        base = remote.snapshot_arsenal_skills(self.host)
        res = self._pull_with_baselines([
            ("skills/gate/SKILL.md", b"# Gate v2\n"),
            ("skills/gate/scripts/check.py", b"print('v2')\n", 0o755),
            ("skills/gate/scripts/helper.py", b"print('new')\n", 0o755),
        ], baseline=base, remote_baseline=base)

        self.assertEqual(res["synced_skills"], ["gate"])
        self.assertEqual(res["conflicts"], [])
        self.assertEqual((gate / "SKILL.md").read_bytes(), b"# Gate v2\n")
        self.assertEqual((gate / "scripts" / "check.py").read_bytes(), b"print('v2')\n")
        self.assertEqual((gate / "scripts" / "helper.py").read_bytes(), b"print('new')\n")
        self.assertFalse((gate / "scripts" / "obsolete.py").exists())
        if os.name == "posix":
            self.assertEqual((gate / "scripts" / "check.py").stat().st_mode & 0o777, 0o755)
        leftovers = [p.name for p in (self.host / "skills").iterdir() if p.name.startswith(".")]
        self.assertEqual(leftovers, [])

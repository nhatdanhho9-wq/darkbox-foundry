"""A late OAuth builder must not replace another builder's work."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from darkbox_foundry import adapters
from darkbox_foundry.judge import _snapshot_workspace, promote_clean_tree


class PromotionPreflight(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.host, self.guest, self.ars = (self.root / name for name in ("host", "scratch", "arsenal"))
        for tree in (self.host, self.guest, self.ars):
            tree.mkdir()
            (tree / "shared").write_text("base")
        self.base = _snapshot_workspace(self.guest)
        (self.guest / "aaa").write_text("sibling")

    def promote(self, baseline=None):
        return promote_clean_tree(self.guest, self.host,
                                  baseline_hashes=self.base if baseline is None else baseline)

    def test_edit_edit_and_new_file_collisions_before_first_copy(self):
        for base in (self.base, {"shared": self.base["shared"][1]}, {}):
            with self.subTest(base=base):
                (self.host / "shared").write_text("peer")
                (self.guest / "shared").write_text("late")
                self.assertIn("shared", self.promote(base))
                self.assertEqual((self.host / "shared").read_text(), "peer")
                self.assertFalse((self.host / "aaa").exists())

    def test_host_deletion_is_not_resurrected(self):
        (self.host / "shared").unlink()
        (self.guest / "shared").write_text("late")
        self.assertIn("shared", self.promote())
        self.assertFalse((self.host / "shared").exists())
        self.assertFalse((self.host / "aaa").exists())

    def test_convergence_keeps_host_mode_and_independent_changes(self):
        for tree in (self.host, self.guest):
            (tree / "shared").write_text("same")
        shared = self.host / "shared"
        shared.chmod(0o600)
        before = shared.stat()
        self.assertEqual([], self.promote())
        self.assertTrue(os.path.samestat(before, shared.stat()))
        self.assertEqual((self.host / "aaa").read_text(), "sibling")

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_exec_only_and_symlinked_parent_conflicts_are_not_partial(self):
        (self.guest / "shared").chmod(0o755)
        (self.host / "shared").write_text("peer")
        self.assertIn("shared", self.promote())
        self.assertFalse((self.host / "aaa").exists())
        (self.guest / "shared").chmod(0o644)
        (self.guest / "z").mkdir()
        (self.guest / "z" / "child").write_text("scratch")
        (self.host / "z").symlink_to(self.ars)
        self.assertTrue(self.promote())
        self.assertFalse((self.ars / "child").exists())
        self.assertFalse((self.host / "aaa").exists())

    def test_arsenal_conflict_blocks_workspace_and_cannot_become_quota_failover(self):
        specs = adapters.AgentSpec("builder", "custom", profile_dirs=[
            str(self.root / name) for name in ("slot1", "slot2")], binary=sys.executable)
        launches = []

        def command(spec, prompt, cwd, *, arsenal_dir, **kwargs):
            launches.append(spec.id)
            (self.ars / "shared").write_text("peer")
            (arsenal_dir / "shared").write_text("late")
            (cwd / "aaa").write_text("sibling")
            return [sys.executable, "-c", "print('HTTP 429'); raise SystemExit(1)"], dict(os.environ)

        with patch.object(adapters, "build_command_and_env", command):
            result = adapters.run_with_failover(
                adapters.run_agent_local, specs, "build", self.host, backend="docker",
                allow_oauth_egress=True, arsenal_dir=self.ars, arsenal_writable=True,
            )
        self.assertEqual(result.rc, 42)
        self.assertEqual(launches, ["builder"])
        self.assertIn("arsenal/shared", result.stderr)
        self.assertFalse((self.host / "aaa").exists())
        self.assertEqual((self.ars / "shared").read_text(), "peer")

    @unittest.skipUnless(os.name == "posix", "POSIX Docker mounts")
    def test_two_real_offline_containers_only_one_complete_change_set_lands(self):
        from concurrent.futures import ThreadPoolExecutor
        import shutil
        import subprocess
        import threading

        image = "darkbox-foundry-sandbox:latest"
        if not shutil.which("docker") or subprocess.run(
            ["docker", "image", "inspect", image], capture_output=True, timeout=10,
        ).returncode:
            self.skipTest("local sandbox image required")

        ready = threading.Barrier(2, timeout=20)
        command = adapters.build_command_and_env

        def synchronized(*args, **kwargs):
            argv = command(*args, **kwargs)
            ready.wait()  # both scratch snapshots exist before either container launches
            return argv

        def execute(name):
            slot = self.root / name
            slot.mkdir()
            spec = adapters.AgentSpec(name, "custom", str(slot), binary="python3",
                                      custom_args=["-c", "from pathlib import Path\n"
                                                   f"Path('aaa-{name}').write_text('ok')\n"
                                                   f"Path('shared').write_text('{name}')\n"
                                                   f"Path('/arsenal/only-{name}').write_text('ok')"])
            return adapters.run_agent_local(
                spec, "build", self.host, backend="docker", docker_image=image,
                docker_network="none", arsenal_dir=self.ars, arsenal_writable=True,
                allow_oauth_egress=True, timeout_sec=40,
            )

        names = ("left", "right")
        with patch.object(adapters, "build_command_and_env", synchronized), ThreadPoolExecutor(2) as pool:
            results = dict(zip(names, pool.map(execute, names)))
        self.assertCountEqual([result.rc for result in results.values()], [0, 42],
                              [result.stderr[-250:] for result in results.values()])
        for name, result in results.items():
            self.assertEqual(result.ok, (self.host / "shared").read_text() == name)
            self.assertEqual(result.ok, (self.host / ("aaa-" + name)).exists())
            self.assertEqual(result.ok, (self.ars / ("only-" + name)).exists())

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_root_staging_does_not_widen_host_file_access_or_strip_execution(self):
        for name, mode in (("shared", 0o600), ("tool", 0o700)):
            (self.host / name).write_text("old")
            (self.host / name).chmod(mode)
        with patch.object(os, "geteuid", return_value=0):
            adapters._copy_tree_for_scratch(self.host, self.guest)
        self.base = _snapshot_workspace(self.guest)
        for name in ("shared", "tool"):
            (self.guest / name).write_text("updated")
        self.assertEqual([], self.promote())
        for name, mode in (("shared", 0o600), ("tool", 0o700)):
            self.assertEqual((self.host / name).read_text(), "updated")
            self.assertEqual((self.host / name).stat().st_mode & 0o777, mode)

    @unittest.skipUnless(os.name == "posix", "POSIX hard links")
    def test_external_and_skipped_hard_links_never_reach_scratch(self):
        (self.host / ".git").mkdir()
        for index, source in enumerate((self.root / "outside", self.host / ".git" / "private")):
            source.write_text("external")
            os.link(source, self.host / f"alias-{index}")
            os.link(source, self.host / f"second-{index}")
        (self.host / "sub").mkdir()
        os.link(self.host / "shared", self.host / "sub" / "internal")
        scratch = self.root / "copy"
        adapters._copy_tree_for_scratch(self.host, scratch)
        self.assertEqual(sorted(p.relative_to(scratch).as_posix() for p in scratch.rglob("*")),
                         ["shared", "sub", "sub/internal"])
        self.assertEqual((scratch / "sub" / "internal").read_text(), "base")
        self.assertFalse((self.host / "shared").samefile(scratch / "shared"))

    def test_docker_build_outputs_share_scan_and_promotion_policy(self):
        for tree in (self.host, self.guest):
            (tree / "dist").mkdir()
            (tree / "dist" / "app").write_text("base")
        from darkbox_foundry.judge import snapshot_oauth_tree
        baseline = snapshot_oauth_tree(self.guest)
        (self.guest / "dist" / "app").write_text("edited")
        (self.guest / "dist" / "unsafe").write_text("ghp_" + "V" * 32)
        self.assertIn("dist/unsafe", self.promote(baseline))
        self.assertEqual("edited", (self.host / "dist" / "app").read_text())
        self.assertFalse((self.host / "dist" / "unsafe").exists())

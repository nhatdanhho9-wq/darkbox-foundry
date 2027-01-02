"""Regression tests for #B5 & #B8: single SSH skip list across upload, download, and snapshot."""
from __future__ import annotations

import io
import os
import pathlib
import stat
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from darkbox_foundry import judge, remote_workspace as remote
from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.sandbox import run_foundry_loop
from darkbox_foundry.ssh_backend import SSHConfig


@unittest.skipUnless(os.name == "posix", "POSIX remote paths and executable transport")
class SSHSkipParityTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.ws = self.root / "work"
        self.ws.mkdir()
        self.transport = self.root / "transport"
        if os.name == "posix":
            self.transport.write_text('#!/bin/sh\nfor arg do cmd=$arg; done\nexec sh -c "$cmd"\n', encoding="utf-8")
            self.transport.chmod(0o700)
        self.cfg = SSHConfig(
            host="example.org",
            user="builder",
            ssh_binary=str(self.transport),
            remote_workspace=str(self.root / "guest"),
            remote_arsenal=str(self.root / "guest-arsenal"),
        )

    def test_single_skip_set_contract_and_snapshot_parity(self) -> None:
        self.assertIs(remote._SSH_SKIP_DIRS, remote.SSH_SKIP_DIRS)
        for skipped in (
            ".git", ".venv", "venv", ".venvs", ".evo-venv", "node_modules", "__pycache__",
            ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next", ".nuxt", "target",
        ):
            self.assertIn(skipped, remote.SSH_SKIP_DIRS)
        for transferred in ("dist", "build", "external_tools"):
            self.assertNotIn(transferred, remote.SSH_SKIP_DIRS)

        # Seed every skipped cache dir (both root and nested) plus dist/build/external_tools.
        for d in sorted(remote.SSH_SKIP_DIRS):
            (self.ws / d).mkdir(exist_ok=True)
            (self.ws / d / "cache.dat").write_text(f"keep-{d}\n", encoding="utf-8")
        (self.ws / "apps" / "web" / ".next").mkdir(parents=True)
        (self.ws / "apps" / "web" / ".next" / "trace").write_text("nested-next\n", encoding="utf-8")
        for d in ("dist", "build", "external_tools"):
            (self.ws / d).mkdir()
            (self.ws / d / "artifact.txt").write_text(f"{d}-v1\n", encoding="utf-8")
        (self.ws / "src.py").write_text("x = 1\n", encoding="utf-8")

        ssh_snap = remote.snapshot_ssh_workspace(self.ws)
        self.assertEqual(
            sorted(ssh_snap.keys()),
            ["build/artifact.txt", "dist/artifact.txt", "external_tools/artifact.txt", "src.py"],
        )
        # Default _snapshot_workspace keeps SKIP_DIRS behavior for Docker OAuth callers, while integrity checks all.
        docker_snap = judge._snapshot_workspace(self.ws)
        self.assertNotIn("dist/artifact.txt", docker_snap)
        self.assertNotIn("build/artifact.txt", docker_snap)
        self.assertIn("dist/artifact.txt", judge._review_snapshot(self.ws))
        self.assertIn(".next/cache.dat", judge._review_snapshot(self.ws))

    @unittest.skipUnless(os.name == "posix", "POSIX tar transport")
    def test_upload_and_download_preserve_caches_and_roundtrip_build_outputs(self) -> None:
        caches = {
            ".next/cache.json": "host-next\n",
            "apps/web/.next/chunk.js": "nested-next\n",
            ".nuxt/build.mjs": "host-nuxt\n",
            ".venv/pyvenv.cfg": "home = /usr/bin\n",
            ".venvs/py312/cfg.txt": "venvs-keep\n",
            ".evo-venv/marker": "evo-keep\n",
            ".ruff_cache/0.1/state": "ruff-keep\n",
            "node_modules/pkg/index.js": "mod-keep\n",
            "target/debug/app": "rust-keep\n",
        }
        for rel, content in caches.items():
            fp = self.ws / rel
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(content, encoding="utf-8")
        # Even a symlinked .venv or unreadable file inside .venv must not break SSH snapshot or upload!
        outside = self.root / "outside_venv"
        outside.mkdir()
        (outside / "secret.txt").write_text("host-only\n", encoding="utf-8")
        (self.ws / ".venv" / "link_out").symlink_to(outside / "secret.txt")
        # Also test a top-level symlink named `.mypy_cache` pointing outside.
        (self.ws / ".mypy_cache").symlink_to(outside, target_is_directory=True)

        (self.ws / "dist").mkdir()
        (self.ws / "dist" / "bundle.js").write_text("dist-v1\n", encoding="utf-8")
        (self.ws / "build").mkdir()
        (self.ws / "build" / "out.txt").write_text("build-v1\n", encoding="utf-8")
        (self.ws / "build" / "obsolete.o").write_text("drop-me\n", encoding="utf-8")
        (self.ws / "external_tools").mkdir()
        helper = self.ws / "external_tools" / "tool.sh"
        helper.write_text("#!/bin/sh\necho v1\n", encoding="utf-8")
        helper.chmod(0o755)
        (self.ws / "src.py").write_text("v = 1\n", encoding="utf-8")

        baseline = remote.snapshot_ssh_workspace(self.ws)
        round_cfg = remote.upload_round(self.cfg, self.ws)
        guest_ws = pathlib.Path(round_cfg.remote_workspace)

        # None of the skipped cache trees should have been uploaded to guest.
        for rel in caches:
            self.assertFalse((guest_ws / rel).exists(), f"Skipped cache was uploaded: {rel}")
        self.assertFalse((guest_ws / ".mypy_cache").exists())

        # dist/, build/, external_tools/ MUST be present on guest and editable.
        self.assertEqual((guest_ws / "dist" / "bundle.js").read_text(encoding="utf-8"), "dist-v1\n")
        self.assertEqual((guest_ws / "build" / "out.txt").read_text(encoding="utf-8"), "build-v1\n")
        self.assertEqual((guest_ws / "external_tools" / "tool.sh").read_text(encoding="utf-8"), "#!/bin/sh\necho v1\n")

        # Guest mutates dist/, build/, external_tools/ AND creates its own .next/.venvs caches (with symlink!).
        (guest_ws / "dist" / "bundle.js").write_text("dist-v2\n", encoding="utf-8")
        (guest_ws / "dist" / "chunk.js").write_text("new-chunk\n", encoding="utf-8")
        (guest_ws / "build" / "out.txt").write_text("build-v2\n", encoding="utf-8")
        (guest_ws / "build" / "obsolete.o").unlink()
        (guest_ws / "external_tools" / "tool.sh").write_text("#!/bin/sh\necho v2\n", encoding="utf-8")
        (guest_ws / "external_tools" / "tool.sh").chmod(0o755)
        (guest_ws / ".next").mkdir()
        (guest_ws / ".next" / "cache.json").write_text("guest-must-not-overwrite\n", encoding="utf-8")
        (guest_ws / ".venvs" / "bin").mkdir(parents=True)
        (guest_ws / ".venvs" / "bin" / "python").symlink_to("/usr/bin/python3")

        remote.download_round(round_cfg, self.ws, baseline)

        # Every host cache file & symlink MUST survive completely untouched!
        for rel, content in caches.items():
            self.assertEqual((self.ws / rel).read_text(encoding="utf-8"), content, f"Cache altered/deleted: {rel}")
        self.assertTrue((self.ws / ".venv" / "link_out").is_symlink())
        self.assertTrue((self.ws / ".mypy_cache").is_symlink())

        # Every guest change in dist/, build/, external_tools/ MUST round-trip back to host!
        self.assertEqual((self.ws / "dist" / "bundle.js").read_text(encoding="utf-8"), "dist-v2\n")
        self.assertEqual((self.ws / "dist" / "chunk.js").read_text(encoding="utf-8"), "new-chunk\n")
        self.assertEqual((self.ws / "build" / "out.txt").read_text(encoding="utf-8"), "build-v2\n")
        self.assertFalse((self.ws / "build" / "obsolete.o").exists())
        self.assertEqual((self.ws / "external_tools" / "tool.sh").read_text(encoding="utf-8"), "#!/bin/sh\necho v2\n")
        self.assertEqual(stat.S_IMODE((self.ws / "external_tools" / "tool.sh").stat().st_mode), 0o755)

    @unittest.skipUnless(os.name == "posix", "POSIX tar transport")
    def test_dist_concurrent_conflict_blocks_before_first_write_and_symlink_in_dist_rejected(self) -> None:
        (self.ws / ".next").mkdir()
        (self.ws / ".next" / "state.json").write_text("keep\n", encoding="utf-8")
        (self.ws / "dist").mkdir()
        (self.ws / "dist" / "bundle.js").write_text("base\n", encoding="utf-8")
        baseline = remote.snapshot_ssh_workspace(self.ws)
        round_cfg = remote.upload_round(self.cfg, self.ws)
        guest_ws = pathlib.Path(round_cfg.remote_workspace)

        # Both host and guest edit dist/bundle.js concurrently -> must fail before writing 000_first.txt!
        (self.ws / "dist" / "bundle.js").write_text("host-edit\n", encoding="utf-8")
        (guest_ws / "000_first.txt").write_text("must-not-write\n", encoding="utf-8")
        (guest_ws / "dist" / "bundle.js").write_text("guest-edit\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "concurrent"):
            remote.download_round(round_cfg, self.ws, baseline)
        self.assertEqual((self.ws / "dist" / "bundle.js").read_text(encoding="utf-8"), "host-edit\n")
        self.assertFalse((self.ws / "000_first.txt").exists())
        self.assertEqual((self.ws / ".next" / "state.json").read_text(encoding="utf-8"), "keep\n")

        # Symlink inside dist/ in a downloaded tar must be rejected (unlike skipped caches like .venvs/).
        bad_buf = io.BytesIO()
        with tarfile.open(fileobj=bad_buf, mode="w") as tf:
            sym = tarfile.TarInfo("dist/evil_link")
            sym.type = tarfile.SYMTYPE
            sym.linkname = "/etc/passwd"
            tf.addfile(sym)
        tar_bytes = bad_buf.getvalue()

        def fake_tar(*args, stdout, **kwargs):
            stdout.write(tar_bytes)
            return type("R", (), {"returncode": 0})()

        with patch.object(remote.subprocess, "run", side_effect=fake_tar):
            with self.assertRaisesRegex(ValueError, "regular files"):
                remote.download_round(self.cfg, self.ws, remote.snapshot_ssh_workspace(self.ws))

    @unittest.skipUnless(os.name == "posix", "POSIX tar transport")
    def test_foundry_loop_ssh_preserves_next_and_venv_while_roundtripping_dist(self) -> None:
        (self.ws / ".next").mkdir()
        (self.ws / ".next" / "cache.json").write_text("host-next-intact\n", encoding="utf-8")
        (self.ws / ".venv").mkdir()
        (self.ws / ".venv" / "pyvenv.cfg").write_text("host-venv-intact\n", encoding="utf-8")
        (self.ws / ".venvs").mkdir()
        (self.ws / ".venvs" / "meta.txt").write_text("host-venvs-intact\n", encoding="utf-8")
        (self.ws / "dist").mkdir()
        (self.ws / "dist" / "app.js").write_text("console.log('v1');\n", encoding="utf-8")

        program = (
            "from pathlib import Path\n"
            "assert not Path('.next').exists() and not Path('.venv').exists() and not Path('.venvs').exists()\n"
            "assert Path('dist/app.js').read_text(encoding='utf-8').strip() == \"console.log('v1');\"\n"
            "Path('dist/app.js').write_text(\"console.log('v2');\\n\", encoding='utf-8')\n"
            "Path('build').mkdir(exist_ok=True)\n"
            "Path('build/manifest.json').write_text('{\"ok\":true}\\n', encoding='utf-8')\n"
            "Path('inbox/r001_worker.md').write_text('updated dist and build\\nSTATUS: MISSION_COMPLETE\\n', encoding='utf-8')\n"
        )
        builder = AgentSpec("worker", "custom", str(self.root / "worker"),
                            binary=sys.executable, custom_args=["-c", program])
        run_foundry_loop(
            workspace_dir=self.ws,
            arsenal_dir=self.root / "arsenal",
            runs_archive_dir=self.root / "runs",
            ops_room_dir=self.root / "ops",
            backend="ssh",
            ssh_config=self.cfg,
            builders=[builder],
            stagger_sec=0,
            verify_cmd=[sys.executable, "-c", "from pathlib import Path; assert 'v2' in Path('dist/app.js').read_text()"],
            probe_capabilities=False,
            max_rounds=1,
        )
        self.assertEqual((self.ws / ".next" / "cache.json").read_text(encoding="utf-8"), "host-next-intact\n")
        self.assertEqual((self.ws / ".venv" / "pyvenv.cfg").read_text(encoding="utf-8"), "host-venv-intact\n")
        self.assertEqual((self.ws / ".venvs" / "meta.txt").read_text(encoding="utf-8"), "host-venvs-intact\n")
        self.assertEqual((self.ws / "dist" / "app.js").read_text(encoding="utf-8"), "console.log('v2');\n")
        self.assertEqual((self.ws / "build" / "manifest.json").read_text(encoding="utf-8"), '{"ok":true}\n')


if __name__ == "__main__":
    unittest.main()

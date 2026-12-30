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

"""Layer 1 must inspect the candidate that will reach the Council."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.judge import run_hybrid_judge, run_layer1_checks


class PostVerifyHygiene(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.ws, self.arsenal, self.slot = [self.root / key for key in ("ws", "arsenal", "slot")]
        self.ws.mkdir()
        self.slot.mkdir()
        self.opaque = "synthetic_profile_value_735281496"
        (self.slot / "auth.json").write_text(json.dumps({"token": self.opaque}))

    def command(self, body):
        return [sys.executable, "-c", "from pathlib import Path\n"
                "token = 'ghp_' + 'V' * 32\n"
                "slot = Path('../slot/auth.json')\n"
                "ars = Path('../arsenal')\n" + body]

    def test_new_workspace_and_new_arsenal_leaks_block_council(self):
        cmd = self.command("Path('new').write_text(token)\nars.mkdir()\n"
                           "(ars/'helper').write_bytes(slot.read_bytes())")
        result = run_hybrid_judge(
            self.ws, self.root / "ops", [AgentSpec("review", "codex", str(self.slot))],
            verify_cmd=cmd, profile_dirs=[self.slot], arsenal_dir=self.arsenal,
            executor=lambda *args, **kwargs: self.fail("Council saw a dirty tree"),
        )
        self.assertEqual(result["layer1"]["verification"]["status"], "passed")
        self.assertEqual(result["layer1"]["score"], 0)
        self.assertFalse(result["final_pass"])
        self.assertEqual(result["layer2"]["reason"], "layer1_failed")
        self.assertCountEqual(result["layer1"]["checks"]["secret_hits"],
                              ["github_token:new", "profile_auth_file_copy:arsenal/helper"])
        self.assertNotIn(self.opaque, json.dumps(result))

    def test_preexisting_hits_survive_cleanup_and_diagnostics_are_deduplicated(self):
        for name in ("removed", "retained"):
            (self.ws / name).write_text("ghp_" + "A" * 32)
        result = run_layer1_checks(self.ws, self.command(
            "Path('removed').unlink()\nPath('created').write_text(token)"), arsenal_dir=self.ws)
        self.assertCountEqual(result["checks"]["secret_hits"],
                              ["github_token:" + name for name in ("removed", "retained", "created")])
        self.assertEqual(result["score"], 0)

    def test_profile_rotation_cannot_hide_old_or_new_staging(self):
        new_value = "synthetic_rotated_value_584619327"
        cmd = self.command("Path('old').write_bytes(slot.read_bytes())\n"
                           f"slot.write_text({json.dumps({'token': new_value})!r})\n"
                           "Path('new').write_bytes(slot.read_bytes())\nprint(slot.read_text())")
        result = run_layer1_checks(self.ws, cmd, profile_dirs=[self.slot])
        self.assertCountEqual(result["checks"]["secret_hits"],
                              ["profile_auth_file_copy:old", "profile_auth_file_copy:new"])
        self.assertNotIn(new_value, json.dumps(result))

    def test_failed_verification_still_reports_artifact_leaks(self):
        cmd = self.command("Path('dist').mkdir()\nPath('dist/app').write_text(token)\nraise SystemExit(3)")
        result = run_layer1_checks(self.ws, cmd)
        self.assertEqual(result["verification"]["exit_code"], 3)
        self.assertEqual(result["checks"]["secret_hits"], ["github_token:dist/app"])
        self.assertEqual(result["score"], 0)

    def test_clean_command_can_generate_outputs(self):
        result = run_layer1_checks(self.ws, self.command("Path('new').write_text('ok')"),
                                   profile_dirs=[self.slot], arsenal_dir=self.arsenal)
        self.assertTrue(result["pass"])
        self.assertEqual(result["score"], 100)

    def test_only_unchanged_preinstalled_binaries_keep_the_arsenal_exemption(self):
        bins = self.arsenal / "bin"
        bins.mkdir(parents=True)
        payload = b"\x7fELF" + bytes(1_050_000) + b"ghp_" + b"A" * 32
        for name in ("existing", "replaced"):
            (bins / name).write_bytes(payload)
        command = self.command(
            "data = (ars/'bin/existing').read_bytes()\n"
            "(ars/'bin/replaced').write_bytes(data[:-1] + b'B')\n"
            "(ars/'bin/new').write_bytes(data)\n"
        )
        result = run_layer1_checks(self.ws, command, arsenal_dir=self.arsenal)
        self.assertCountEqual(result["checks"]["secret_hits"],
                              ["github_token:arsenal/bin/new", "github_token:arsenal/bin/replaced"])
        self.assertFalse(result["pass"])

    def test_rotated_output_is_redacted_before_tail_truncation(self):
        new_value = "rotated_fixture_784092648317564098"
        cmd = self.command(f"slot.write_text({json.dumps({'token': new_value})!r})\n"
                           f"print('{new_value}' + 'x' * 16368)")
        result = run_layer1_checks(self.ws, cmd, profile_dirs=[self.slot])
        self.assertTrue(result["pass"])
        self.assertNotIn(new_value[-12:], json.dumps(result))

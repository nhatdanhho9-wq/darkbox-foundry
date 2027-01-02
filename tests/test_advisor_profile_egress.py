"""Advisor and pre-round Arsenal sync must use profile fingerprints, not regex alone."""
from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from darkbox_foundry import advisor
from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.sandbox import run_foundry_loop


def _secret(tag: str, n: int = 4) -> str:
    return f"opaque{tag}" + ("7c9e2b4d" * n)


def _seed(profile: Path, secret: str) -> None:
    profile.mkdir(parents=True, exist_ok=True)
    (profile / "auth.json").write_text(
        json.dumps({"access_token": secret}),
        encoding="utf-8",
    )


class AdvisorProfileEgressTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ws = self.root / "ws"
        self.ws.mkdir()
        (self.ws / "engine.py").write_text("print(1)\n", encoding="utf-8")

    def test_prompt_question_and_reply_drop_opaque_profile_secret(self) -> None:
        secret = _secret("live", 5)
        profile = self.root / "advisor-slot"
        _seed(profile, secret)
        (self.ws / "PROJECT_BRAIN.md").write_text("Brain holds " + secret + "\n", encoding="utf-8")
        state = {
            "backend": "local",
            "latest_verdict": {
                "mode": "council",
                "final_pass": False,
                "final_score": 40,
                "layer2": {
                    "judges": [{
                        "judge": "J",
                        "ok": True,
                        "verdict": {"pass": False, "score": 40, "summary": "saw " + secret, "blockers": []},
                    }],
                },
            },
            "board_md": "Board " + secret,
            "live_status": {"phase": "IDLE"},
        }
        spec = AgentSpec("Command Advisor", "codex", str(profile))
        encoded = base64.b64encode(secret.encode("utf-8")).decode("ascii")
        split_q = "Check " + secret[:18] + "\n" + secret[18:]

        def inspect(agent, prompt, cwd, **kwargs):
            self.assertTrue(kwargs["read_only"])
            self.assertNotIn(secret, prompt)
            self.assertNotIn(secret[:16], prompt)
            self.assertNotIn(encoded, prompt)
            self.assertIn("read-only", prompt)
            return ExecResult(True, 0, f"echo {secret} then {encoded}", "", 0.01, False, [])

        reply = advisor.advise(
            split_q, state, self.ws, spec, "image", "none",
            judge_backend="host", executor=inspect,
        )
        self.assertNotIn(secret, reply)
        self.assertNotIn(encoded, reply)
        self.assertIn("echo", reply)
        self.assertIn("[redacted]", reply)

    def test_short_prefix_is_not_treated_as_a_locked_substring(self) -> None:
        secret = _secret("short", 2)
        self.assertLess(len(secret), 40)
        profile = self.root / "short-slot"
        _seed(profile, secret)
        spec = AgentSpec("Command Advisor", "codex", str(profile))
        prefix = secret[:8]
        state = {"backend": "local", "latest_verdict": {}, "board_md": "", "live_status": {"phase": "IDLE"}}

        def inspect(agent, prompt, cwd, **kwargs):
            self.assertIn(prefix, prompt)
            self.assertNotIn(secret, prompt)
            return ExecResult(True, 0, "prefix " + prefix + " stays", "", 0.01, False, [])

        reply = advisor.advise(
            "Note " + prefix, state, self.ws, spec, "image", "none",
            judge_backend="host", executor=inspect,
        )
        self.assertIn(prefix, reply)
        self.assertNotIn(secret, reply)

    def test_demo_last_line_redacts_regex_token_and_opaque_profile_secret(self) -> None:
        secret = _secret("demo", 4)
        token = "ghp_" + "Q" * 32
        profile = self.root / "demo-slot"
        _seed(profile, secret)
        spec = AgentSpec("Command Advisor", "claude", str(profile))
        state = {
            "backend": "demo",
            "latest_verdict": {},
            "live_status": {"phase": "IDLE"},
            "files": [],
            "board_md": "note\n" + token + " " + secret,
        }
        reply = advisor.advise("Next?", state, self.ws, spec, "", "")
        self.assertIn("Demo Command Advisor", reply)
        self.assertNotIn(token, reply)
        self.assertNotIn(secret, reply)
        self.assertIn("[redacted]", reply)

    def test_missing_or_unreadable_profile_does_not_crash(self) -> None:
        missing = AgentSpec("Command Advisor", "codex", str(self.root / "missing-profile"))
        state = {"backend": "local", "latest_verdict": {}, "board_md": "", "live_status": {"phase": "IDLE"}}

        def ok(agent, prompt, cwd, **kwargs):
            return ExecResult(True, 0, "plain advice", "", 0.01, False, [])

        self.assertEqual(
            advisor.advise("Status?", state, self.ws, missing, "image", "none", judge_backend="host", executor=ok),
            "plain advice",
        )
        if os.name != "posix" or os.geteuid() == 0:
            return
        blocked = self.root / "blocked-profile"
        _seed(blocked, _secret("blocked", 3))
        blocked.chmod(0)
        self.addCleanup(lambda: os.chmod(blocked, 0o700))
        from darkbox_foundry.profile_egress import collect_roster_profile_fingerprints
        fp = collect_roster_profile_fingerprints([blocked])
        self.assertFalse(fp.get("raw_secrets"))
        self.assertFalse(fp.get("file_hashes"))

    def test_existing_dirty_skill_is_skipped_before_the_first_profile_write(self) -> None:
        secret = _secret("sync", 4)
        builder = self.root / "builder"
        judge = self.root / "judge"
        advisor_slot = self.root / "advisor"
        _seed(builder, secret)
        judge.mkdir()
        advisor_slot.mkdir()
        arsenal = self.root / "arsenal"
        poison = arsenal / "skills" / "poison-skill"
        clean = arsenal / "skills" / "clean-skill"
        poison.mkdir(parents=True)
        clean.mkdir(parents=True)
        (poison / "SKILL.md").write_text("---\nname: poison-skill\n---\n" + secret + "\n", encoding="utf-8")
        (clean / "SKILL.md").write_text("---\nname: clean-skill\n---\nok\n", encoding="utf-8")
        seen: list[set[str]] = []
        real_sync = __import__("darkbox_foundry.sandbox", fromlist=["sync_all_profiles"]).sync_all_profiles

        def wrapped(*args, **kwargs):
            seen.append(set(kwargs.get("skip_skills") or ()))
            return real_sync(*args, **kwargs)

        def execute(spec, prompt, cwd, **kwargs):
            if kwargs.get("read_only"):
                body = json.dumps({"pass": True, "score": 96, "blockers": [], "summary": "checked"})
                return ExecResult(True, 0, body, "", 0.01, False, [])
            (cwd / "app.py").write_text("x = 1\n", encoding="utf-8")
            return ExecResult(True, 0, "STATUS: MISSION_COMPLETE\n", "", 0.01, False, [])

        from darkbox_foundry import sandbox as sandbox_mod

        with patch.object(sandbox_mod, "sync_all_profiles", wrapped):
            run_foundry_loop(
                workspace_dir=self.root / "work",
                runs_archive_dir=self.root / "runs",
                arsenal_dir=arsenal,
                ops_room_dir=self.root / "ops",
                builders=[AgentSpec("Builder-1", "codex", str(builder))],
                judges=[AgentSpec("Judge-1", "codex", str(judge))],
                advisor=AgentSpec("Advisor", "claude", str(advisor_slot)),
                max_rounds=1,
                stagger_sec=0,
                probe_capabilities=False,
                verify_cmd=[sys.executable, "-c", "print(1)"],
                judge_backend="host",
                executor=execute,
            )
        self.assertGreaterEqual(len(seen), 1)
        self.assertIn("poison-skill", seen[0])
        self.assertNotIn("clean-skill", seen[0])
        self.assertFalse((judge / "skills" / "poison-skill").exists())
        self.assertTrue((judge / "skills" / "clean-skill" / "SKILL.md").is_file())
        self.assertFalse((advisor_slot / ".claude" / "skills" / "poison-skill").exists())
        board = (self.root / "work" / "BOARD.md").read_text(encoding="utf-8")
        self.assertNotIn(secret, board)

    def test_advisor_profile_egress_gate_cli(self) -> None:
        import subprocess
        script = Path(__file__).resolve().parents[1] / "scripts" / "advisor_profile_egress_gate.py"
        result = subprocess.run([sys.executable, str(script), "--self-test"], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertTrue(data["ok"])
        self.assertTrue(data["live_ok"])
        self.assertTrue(data["self_test_negative_control_ok"])

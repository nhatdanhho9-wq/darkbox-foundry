"""Regression coverage for reusing existing profiles and mounted Docker profiles."""
from pathlib import Path
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.skill_sync import sync_all_profiles


class ProfileSync(unittest.TestCase):
    def test_existing_rules_and_skills_survive_and_docker_copies_are_portable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profile = root / "profile"
            rules = root / "rules.md"
            rules.write_text("Team rules", encoding="utf-8")
            skill = root / "common" / "review"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("Review guide", encoding="utf-8")
            existing = profile / "skills" / "review"
            existing.mkdir(parents=True)
            (existing / "notes.md").write_text("My notes", encoding="utf-8")
            (profile / "AGENTS.md").write_text("My rules", encoding="utf-8")

            def sync(portable):
                report = sync_all_profiles(
                    [AgentSpec("test", "codex", str(profile))],
                    rules_file=rules, skill_roots=[skill.parent], portable=portable,
                )
                return [Path(p) for p in report["profiles"][0]["backups"]]

            prior_rules, prior_skill = sync(False)
            self.assertEqual(prior_rules.read_text(), "My rules")
            self.assertEqual((prior_skill / "notes.md").read_text(), "My notes")
            # Backups must live outside `skills/` so CLIs never load `.foundry-backup` as active skills
            self.assertEqual(prior_skill.parent, profile / ".foundry-backups")
            self.assertFalse(any(".foundry-backup" in p.name for p in (profile / "skills").iterdir()))
            self.assertEqual(sync(False), [])
            # Legacy `.foundry-backup` directories accidentally sitting inside `skills/` are quarantined automatically
            legacy = profile / "skills" / ".stale-skill.foundry-backup"
            legacy.mkdir(parents=True)
            (legacy / "SKILL.md").write_text("stale", encoding="utf-8")
            quarantined = sync(True)
            self.assertFalse(any(".foundry-backup" in p.name for p in (profile / "skills").iterdir()))
            self.assertTrue(any(p.parent == profile / ".foundry-backups" for p in quarantined))
            self.assertEqual(sync(True), [])
            self.assertFalse(existing.is_symlink())
            self.assertFalse((profile / "AGENTS.md").is_symlink())
            rules.unlink()
            (skill / "SKILL.md").unlink()
            self.assertEqual((profile / "AGENTS.md").read_text(), "Team rules")
            self.assertEqual((existing / "SKILL.md").read_text(), "Review guide")
            self.assertEqual(prior_rules.read_text(), "My rules")
            self.assertEqual((prior_skill / "notes.md").read_text(), "My notes")

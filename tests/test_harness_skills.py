"""Verify the 8 renovated Apache-2.0 starter skills and automatic PROJECT_BRAIN.md init."""
import pathlib
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.cli import main as cli_main
from darkbox_foundry.judge import scan_secret_hygiene
from darkbox_foundry.skill_sync import sync_all_profiles
from darkbox_foundry.spec import SPEC_TOPICS, render_spec
from darkbox_foundry.workspace import init_workspace

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
EXPECTED_SKILLS = (
    "darkbox-3d-bob",
    "darkbox-peer-coordination",
    "darkbox-plan-and-scope",
    "darkbox-security-hygiene",
    "darkbox-self-evolving-memory",
    "darkbox-self-trial",
    "darkbox-systematic-debugging",
    "darkbox-ui-craft",
    "verification-first",
)


class HarnessSkillsAndProjectBrainTests(unittest.TestCase):
    def test_all_8_starter_skills_have_frontmatter_and_clean_hygiene(self) -> None:
        skills_dir = REPO_ROOT / "skills"
        found = sorted(p.name for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
        self.assertEqual(found, sorted(EXPECTED_SKILLS))
        for name in EXPECTED_SKILLS:
            text = (skills_dir / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), f"{name}/SKILL.md missing YAML frontmatter")
            self.assertIn(f"name: {name}", text)
            self.assertIn("description:", text)
        hygiene = scan_secret_hygiene(skills_dir, check_private_ips=True)
        self.assertTrue(hygiene["clean"], hygiene)

    def test_init_workspace_creates_and_preserves_project_brain_and_syncs_all_8_skills(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, arc, ars = root / "ws", root / "arc", root / "ars"
            init_workspace(ws, arc, ars, run_title="Brain Memory Test", agent_count=2)
            brain = ws / "PROJECT_BRAIN.md"
            self.assertTrue(brain.is_file())
            self.assertIn("Brain Memory Test", brain.read_text(encoding="utf-8"))
            self.assertIn("Verified Implemented Features", brain.read_text(encoding="utf-8"))
            self.assertIn("Canonical Patterns & Do-Not-Copy Legacy", brain.read_text(encoding="utf-8"))

            # Re-initializing without new_run must never overwrite existing PROJECT_BRAIN.md
            brain.write_text("# Custom Brain\nDo not overwrite.\n", encoding="utf-8")
            init_workspace(ws, arc, ars, run_title="Brain Memory Test", agent_count=2)
            self.assertIn("Do not overwrite.", brain.read_text(encoding="utf-8"))

            # sync_all_profiles must sync all 8 starter skills + updated AGENTS.example.md
            prof = root / "prof-codex"
            sync_all_profiles(
                [AgentSpec("Test-Codex", "codex", str(prof))],
                rules_file=REPO_ROOT / "rules" / "AGENTS.example.md",
                skill_roots=[REPO_ROOT / "skills", ars / "skills"],
                portable=True,
            )
            agents_md = (prof / "AGENTS.md").read_text(encoding="utf-8")
            self.assertIn("PROJECT_BRAIN.md", agents_md)
            self.assertIn("Systematic Root-Cause Debugging", agents_md)
            for name in EXPECTED_SKILLS:
                self.assertTrue((prof / "skills" / name / "SKILL.md").is_file(), f"Missing synced skill {name}")

    def test_foundry_spec_compact_and_topics(self) -> None:
        core = render_spec()
        self.assertIn("DarkBox Foundry", core)
        self.assertIn("darkbox_projects", core)
        self.assertIn("Canonical Patterns", core)
        self.assertLess(len(core), 4500)
        for topic in SPEC_TOPICS:
            out = render_spec(topic)
            self.assertIn(f"foundry spec {topic}", out)
        with self.assertRaises(ValueError):
            render_spec("nonexistent-topic")
        self.assertEqual(cli_main(["spec"]), 0)
        self.assertEqual(cli_main(["spec", "bob"]), 0)
        self.assertEqual(cli_main(["spec", "nonexistent-topic"]), 2)


if __name__ == "__main__":
    unittest.main()

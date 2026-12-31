"""Verify the 8 renovated Apache-2.0 starter skills and automatic PROJECT_BRAIN.md init."""
import pathlib
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.cli import main as cli_main
from darkbox_foundry.hud import HUD_HTML
from darkbox_foundry.judge import _collect_screenshots, build_judge_prompt, scan_secret_hygiene
from darkbox_foundry.sandbox import build_peer_prompt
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
        self.assertIn("--probe-relay", core)
        self.assertLess(len(core), 4500)
        self.assertIn("judge_timeout_sec", render_spec("toml"))
        self.assertIn("judge_timeout_sec", render_spec("judge"))
        for topic in SPEC_TOPICS:
            out = render_spec(topic)
            self.assertIn(f"foundry spec {topic}", out)
        with self.assertRaises(ValueError):
            render_spec("nonexistent-topic")
        self.assertEqual(cli_main(["spec"]), 0)
        self.assertEqual(cli_main(["spec", "bob"]), 0)
        self.assertEqual(cli_main(["spec", "nonexistent-topic"]), 2)

    def test_zone2_collects_up_to_six_evidence_screenshots_and_prompts_retro_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            ev = ws / "evidence"
            ev.mkdir(parents=True)
            other = ws / "misc"
            other.mkdir(parents=True)
            for name in (
                "desktop-home.png",
                "mobile-home.png",
                "accounts-modal-vi.png",
                "switch-modal.png",
                "import-modal.png",
                "mcp-modal.png",
                "extra-shot.png",
            ):
                (ev / name).write_bytes(b"\x89PNG\r\n\x1a\n")
            (other / "unscoped.png").write_bytes(b"\x89PNG\r\n\x1a\n")

            shots = _collect_screenshots(ws)
            self.assertEqual(len(shots), 6)
            names = [pathlib.Path(s).name for s in shots]
            self.assertIn("mobile-home.png", names)
            self.assertIn("accounts-modal-vi.png", names)
            self.assertNotIn("unscoped.png", names)

            peer_prompt = build_peer_prompt("Agent-1", 1, 2, "", arsenal_dir=root / "ars")
            self.assertIn("MANDATORY RETROSPECTIVE", peer_prompt)
            self.assertIn("PROJECT_BRAIN.md", peer_prompt)
            self.assertIn("$EVO_ARSENAL/skills/", peer_prompt)
            self.assertIn("RETRO: no new reusable skill needed", peer_prompt)
            self.assertIn("User Mental Model", peer_prompt)

            judge_spec = AgentSpec("Judge-Vision", "codex", str(root / "jprof"), focus="UI/UX & architecture")
            j_prompt = build_judge_prompt(
                judge_spec,
                enclave=False,
                workspace_dir=ws,
                summary={"pass": True, "score": 100},
                ws_files=["app.py"],
                cap_map_excerpt="",
                board_tail="",
                shots=shots,
            )
            self.assertIn("ATTACHED SCREENSHOTS (6):", j_prompt)
            self.assertIn("UNVERIFIED", j_prompt)
            self.assertIn("mixed-language", j_prompt)

            trial_spec = AgentSpec("Judge-Trial", "codex", str(root / "tprof"), focus="blind_user_trial")
            t_prompt = build_judge_prompt(
                trial_spec,
                enclave=False,
                workspace_dir=ws,
                summary={"pass": True, "score": 100},
                ws_files=[],
                cap_map_excerpt="",
                board_tail="",
                readme_excerpt="# App",
                shots=shots,
            )
            self.assertIn("UNVERIFIED", t_prompt)
            self.assertIn("mixed-language", t_prompt)

    def test_sync_skills_cli_includes_advisor_profile_and_hud_vi_regex_order(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            b_prof = root / "builder-prof"
            a_prof = root / "advisor-prof"
            cfg = root / "foundry.toml"
            cfg.write_text(
                f"""[foundry]
workspace_dir = "{(root / 'ws').as_posix()}"
runs_archive_dir = "{(root / 'arc').as_posix()}"
arsenal_dir = "{(root / 'ars').as_posix()}"
ops_room_dir = "{(root / 'ops').as_posix()}"
rules_file = "{(REPO_ROOT / 'rules' / 'AGENTS.example.md').as_posix()}"
skills_dir = "{(REPO_ROOT / 'skills').as_posix()}"

[advisor]
adapter = "codex"
profile_dir = "{a_prof.as_posix()}"

[[builders]]
id = "Agent-1"
adapter = "codex"
profile_dir = "{b_prof.as_posix()}"
""",
                encoding="utf-8",
            )
            rc = cli_main(["-c", str(cfg), "sync-skills"])
            self.assertEqual(rc, 0)
            self.assertTrue((b_prof / "AGENTS.md").exists())
            self.assertTrue((a_prof / "AGENTS.md").exists())
            self.assertTrue((a_prof / "skills" / "darkbox-self-evolving-memory" / "SKILL.md").exists())

        # Ensure VI Selected: translation runs before the general judge replacement and translates trailing · Advisor
        idx_selected = HUD_HTML.find(".replace(/^Selected: (\\d+) builders?")
        idx_judge = HUD_HTML.find(".replace(/(\\d+) judges? \\+ (\\d+) backup/g")
        self.assertGreater(idx_selected, 0)
        self.assertGreater(idx_judge, idx_selected)
        self.assertIn(".replace(/ · Advisor\\b/g,' · Cố vấn')", HUD_HTML)

    def test_widescreen_layout_skill_and_quota_autohide_contracts(self) -> None:
        ui_skill = (REPO_ROOT / "skills" / "darkbox-ui-craft" / "SKILL.md").read_text(encoding="utf-8")
        for marker in (
            "Widescreen Dashboard Utilization",
            "1920x1080",
            "2K",
            "auto-fit",
            "0px",
            "Multi-Item Stress Test",
            ">= 12",
            "align-items: start",
            "max-height: 175px",
            "#pilot <= 260px",
            "#shots <= 320px",
        ):
            self.assertIn(marker, ui_skill, f"darkbox-ui-craft/SKILL.md missing {marker!r}")

        trial_skill = (REPO_ROOT / "skills" / "darkbox-self-trial" / "SKILL.md").read_text(encoding="utf-8")
        for marker in (
            "Multi-Item Stress Test",
            ">= 12",
            "at least 12 real items",
            "#pilot <= 260px",
            "#shots <= 320px",
        ):
            self.assertIn(marker, trial_skill, f"darkbox-self-trial/SKILL.md missing {marker!r}")

        # Widescreen CSS must not regress to the narrow 1510px cap or fixed 7-column ghost-gap track
        self.assertNotIn(".wrap{max-width:1510px", HUD_HTML)
        self.assertNotIn("#agents{grid-template-columns:repeat(7,minmax(0,1fr))}", HUD_HTML)
        for css_marker in (
            ".wrap{width:100%;max-width:2560px;margin:0 auto;padding:0 clamp(16px,1.4vw,28px)}",
            "#agents:empty{display:none}",
            "@media(min-width:1600px){",
            "repeat(auto-fit,minmax(min(100%,195px),1fr))",
        ):
            self.assertIn(css_marker, HUD_HTML, f"HUD_HTML missing widescreen CSS {css_marker!r}")

        self.assertNotIn("Đang tạm rút $1 tài khoản hết hạn mức", HUD_HTML)
        # Quota auto-hide strip + bilingual EN/VI controls + backup & recovery guards
        for hud_marker in (
            'id="quotaNotice"',
            'id="quotaCount"',
            'id="quotaDetails"',
            'id="toggleBenched"',
            "has_healthy_backup",
            "q.exhausted!==false",
            "'Show benched cards':'Hiện thẻ tạm rút'",
            "'Hide benched cards':'Ẩn thẻ tạm rút'",
            "'5h exhausted':'Hết 5 giờ'",
            "'7d exhausted':'Hết 7 ngày'",
            "'Resets in':'hồi sau'",
            "Đang tạm rút $1 tài khoản",
        ):
            self.assertIn(hud_marker, HUD_HTML, f"HUD_HTML missing quota auto-hide marker {hud_marker!r}")


if __name__ == "__main__":
    unittest.main()

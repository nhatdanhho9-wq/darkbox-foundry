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

    def test_builtin_hard_skill_scripts_and_soft_hard_mindset(self) -> None:
        import importlib.util
        import json
        import subprocess
        import sys
        import zipfile

        sec_script = REPO_ROOT / "skills" / "darkbox-security-hygiene" / "scripts" / "secret_git_gate.py"
        ui_script = REPO_ROOT / "skills" / "darkbox-ui-craft" / "scripts" / "ui_viewport_gate.py"
        self.assertTrue(sec_script.is_file())
        self.assertTrue(ui_script.is_file())

        # 1. Hard skill & Hard Box, Free Brains mindset across Worker, Judge (blind+tech), Advisor, and AGENTS.example.md
        peer_p = build_peer_prompt("Agent-1", 1, 2, "", arsenal_dir=REPO_ROOT / "ars")
        self.assertIn("Hard Skill", peer_p)
        self.assertIn("scripts/<tool>.py", peer_p)
        self.assertIn("HARD BOX, FREE BRAINS", peer_p)
        self.assertIn("100% OFFLINE LOCAL VERIFICATION", peer_p)
        self.assertIn("SINGLE SOURCE OF TRUTH", peer_p)
        self.assertIn("Ripple Trace", peer_p)
        self.assertIn("adversarial edge cases", peer_p)
        judge_p = build_judge_prompt(
            AgentSpec("Judge-1", "codex", str(REPO_ROOT / "jp")),
            enclave=False, workspace_dir=REPO_ROOT, summary={}, ws_files=[], cap_map_excerpt="", board_tail="",
        )
        self.assertIn("Hard Skill", judge_p)
        self.assertIn("Adversarial Principal Engineer", judge_p)
        self.assertIn("100% OFFLINE LOCAL-CANDIDATE BOUNDARY", judge_p)
        self.assertIn("cross-module ripple bugs", judge_p)
        blind_p = build_judge_prompt(
            AgentSpec("Judge-Blind", "agy", str(REPO_ROOT / "jp"), focus="blind_user_trial"),
            enclave=False, workspace_dir=REPO_ROOT, summary={}, ws_files=[], cap_map_excerpt="", board_tail="",
        )
        self.assertIn("first principles", blind_p)
        self.assertIn("100% OFFLINE LOCAL-CANDIDATE BOUNDARY", blind_p)
        agents_txt = (REPO_ROOT / "rules" / "AGENTS.example.md").read_text(encoding="utf-8")
        self.assertIn("Hard Skills", agents_txt)
        self.assertIn("Hard Box, Free Brains", agents_txt)
        self.assertIn("100% Offline Pre-Release Boundary", agents_txt)
        self.assertIn("Single Source of Truth", agents_txt)
        self.assertIn("Single Source of Truth", (REPO_ROOT / "skills" / "darkbox-plan-and-scope" / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("Hard Skill", (REPO_ROOT / "skills" / "darkbox-self-evolving-memory" / "SKILL.md").read_text(encoding="utf-8"))
        advisor_src = (REPO_ROOT / "darkbox_foundry" / "advisor.py").read_text(encoding="utf-8")
        self.assertIn("Hard Box, Free Brains", advisor_src)
        self.assertIn("NEVER micromanage line-by-line", advisor_src)
        self.assertIn("100% offline/local", advisor_src)
        self.assertIn("Single Source of Truth", advisor_src)

        # 2. secret_git_gate.py passes on clean dir and catches .env, zip leak, private IP, and git-history secret
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            (root / "app.py").write_text("print('clean')\n", encoding="utf-8")
            r_ok = subprocess.run([sys.executable, str(sec_script), "--root", str(root), "--check-private-ips"], capture_output=True, text=True)
            self.assertEqual(r_ok.returncode, 0, r_ok.stdout)
            self.assertTrue(json.loads(r_ok.stdout)["clean"])

            (root / ".env").write_text("SECRET=1\n", encoding="utf-8")
            r_env = subprocess.run([sys.executable, str(sec_script), "--root", str(root)], capture_output=True, text=True)
            self.assertEqual(r_env.returncode, 1)
            (root / ".env").unlink()

            fake_tok = "ghp_" + "Z" * 30
            with zipfile.ZipFile(root / "bundle.zip", "w") as zf:
                zf.writestr("leak.txt", f"TOKEN={fake_tok}\n")
            r_zip = subprocess.run([sys.executable, str(sec_script), "--root", str(root)], capture_output=True, text=True)
            self.assertEqual(r_zip.returncode, 1)
            self.assertTrue(any("bundle.zip!leak.txt:github_pat" in h for h in json.loads(r_zip.stdout)["hits"]))
            (root / "bundle.zip").unlink()

            # Deleted secret in Git history must still fail with --check-git-history
            subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "test@example.com"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Test"], check=True)
            (root / "tmp_secret.txt").write_text(f"KEY={fake_tok}\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(root), "add", "."], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", "leak"], check=True)
            (root / "tmp_secret.txt").unlink()
            subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", "remove"], check=True)
            r_hist = subprocess.run([sys.executable, str(sec_script), "--root", str(root), "--check-git-history"], capture_output=True, text=True)
            self.assertEqual(r_hist.returncode, 1)
            self.assertTrue(any("git-history:" in h and "github_pat" in h for h in json.loads(r_hist.stdout)["hits"]))

            # 3. sync_all_profiles copies executable Hard Skill scripts cleanly into every vendor profile
            prof = root / "prof-agy"
            sync_all_profiles(
                [AgentSpec("Agy-1", "agy", str(prof))],
                rules_file=REPO_ROOT / "rules" / "AGENTS.example.md",
                skill_roots=[REPO_ROOT / "skills"],
                portable=True,
            )
            self.assertTrue((prof / ".gemini" / "config" / "skills" / "darkbox-security-hygiene" / "scripts" / "secret_git_gate.py").is_file())
            self.assertTrue((prof / ".gemini" / "config" / "skills" / "darkbox-ui-craft" / "scripts" / "ui_viewport_gate.py").is_file())

        # 4. ui_viewport_gate.py helpers (viewports, WCAG contrast, gradient/alpha compositing, PNG IEND)
        spec = importlib.util.spec_from_file_location("ui_viewport_gate", ui_script)
        assert spec and spec.loader
        ui_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ui_mod)
        self.assertEqual(ui_mod.parse_viewports("1440x900,390x844"), [(1440, 900), (390, 844)])
        self.assertEqual(ui_mod.contrast_ratio((255, 255, 255), (0, 0, 0)), 21.0)
        self.assertLess(ui_mod.contrast_ratio((60, 65, 75), (30, 35, 45)), 3.5)
        # Gradient primary button (dark text on bright amber gradient over dark page) must pass contrast
        grad_ratio = ui_mod.effective_button_contrast(
            "rgb(17, 17, 17)",
            ["rgb(15, 18, 22)"],
            ["rgb(245, 158, 11)", "rgb(217, 119, 6)"],
        )
        self.assertIsNotNone(grad_ratio)
        self.assertGreaterEqual(grad_ratio, 4.5)
        # Translucent cyan pill over dark page with light text
        pill_ratio = ui_mod.effective_button_contrast(
            "rgb(224, 242, 254)",
            ["rgba(56, 189, 248, 0.18)", "rgb(15, 18, 22)"],
        )
        self.assertIsNotNone(pill_ratio)
        self.assertGreaterEqual(pill_ratio, 9.0)
        self.assertFalse(ui_mod.verify_png_bytes(b"\x89PNG\r\n\x1a\ntruncated")["valid"])
        # Package-data must bundle Hard Skill scripts into wheels
        pyproject_txt = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn("*/scripts/*.py", pyproject_txt)


if __name__ == "__main__":
    unittest.main()

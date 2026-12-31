"""Regression tests locking HUD widescreen utilization, quota auto-hide banner, and doc/skill gates."""
from __future__ import annotations

import json
import os
import pathlib
import re
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import urlopen

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.hud import HUD_HTML
from darkbox_foundry.judge import _collect_screenshots, scan_secret_hygiene
from darkbox_foundry.web import create_hud_server

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
CURATED_EVIDENCE_SHOTS = frozenset({
    "widescreen-1920x1080-12shots-vi.png",
    "quota-autohide-vi.png",
    "quota-revealed-vi.png",
    "widescreen-1920x1080-en.png",
    "accounts-modal-vi.png",
    "mobile-390x844.png",
})


def _slugify_heading(heading: str) -> str:
    slug = heading.strip().lower().replace("`", "")
    slug = re.sub(r"[^\w\s-]", "", slug, flags=re.UNICODE)
    return slug.replace(" ", "-")


class HudWidescreenAndAutoHideRegressionTests(unittest.TestCase):
    def test_widescreen_full_width_css_and_dynamic_agent_grid(self) -> None:
        # Must not cap desktop dashboard to the old narrow 1510px centered box
        self.assertNotIn("max-width:1510px", HUD_HTML)
        self.assertRegex(HUD_HTML, r"\.wrap\{width:100%;max-width:2560px;margin:0 auto;padding:0 clamp\(")

        # Must use dynamic auto-fit instead of fixed 7-column grid so hiding exhausted cards leaves no empty hole
        self.assertNotIn("#agents{grid-template-columns:repeat(7,minmax(0,1fr))}", HUD_HTML)
        self.assertIn("#agents:empty{display:none}", HUD_HTML)
        self.assertIn("@media(min-width:1300px){", HUD_HTML)
        self.assertIn("#agents{grid-template-columns:repeat(auto-fit,minmax(min(100%,172px),1fr))}", HUD_HTML)
        self.assertIn("@media(min-width:1600px){", HUD_HTML)
        self.assertIn(".brief,.grid{grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:18px}", HUD_HTML)
        self.assertIn("@media(min-width:2200px){", HUD_HTML)
        # Widescreen #runSelect override must appear after base #runSelect rule
        base_idx = HUD_HTML.index("#runSelect{min-width:0;min-height:30px;max-width:236px")
        wide_idx = HUD_HTML.index("@media(min-width:1600px){#runSelect{max-width:290px}}")
        self.assertGreater(wide_idx, base_idx)

    def test_quota_autohide_banner_markup_js_and_bilingual_vi_strings(self) -> None:
        for snippet in (
            '<aside id="quotaNotice" class="spread" hidden>',
            '<strong role="status" id="quotaCount"></strong>',
            '<span id="quotaDetails"></span>',
            'id="toggleBenched" aria-controls="agents" aria-expanded="false"',
            'data-open="accountsBtn"',
            "if(!sample&&cooling&&!a.has_healthy_backup){",
            "q.exhausted!==false&&(r.status==='benched'||a.active_slot===0)",
            "q.exhausted!==false&&r.status==='cooling'",
            "'Show benched cards':'Hiện thẻ tạm rút'",
            "'Hide benched cards':'Ẩn thẻ tạm rút'",
            "'5h':'5 giờ'",
            "'7d':'7 ngày'",
            "'5h exhausted':'Hết 5 giờ'",
            "'7d exhausted':'Hết 7 ngày'",
            "'Resets in':'hồi sau'",
            ".replace(/^(\\d+) accounts? temporarily benched$/,'Đang tạm rút $1 tài khoản')",
            "body.has-benched #quotaNotice,body.has-benched #agents{order:0}",
            "applyLanguage('vi');post('/api/settings/language'",
            "lastQuotaDetails='';",
            "renderRoles(latest,latest.live_status||{})",
        ):
            self.assertIn(snippet, HUD_HTML, f"Missing quota auto-hide contract snippet: {snippet}")
        self.assertNotIn("hết quota", HUD_HTML)
        self.assertNotIn("'5h exhausted':'Hết 5h'", HUD_HTML)
        self.assertNotIn("'7d exhausted':'Hết 7d'", HUD_HTML)
        self.assertNotIn("$('copilotNoneRadio').parentElement.hidden=!advisorAd;", HUD_HTML)

        # Banner must sit directly above #agents in the DOM
        self.assertLess(HUD_HTML.index('id="quotaNotice"'), HUD_HTML.index('<div id="agents"></div>'))
        # Inline SVG icon avoids missing-glyph tofu boxes on headless Linux hosts
        notice_block = HUD_HTML[HUD_HTML.index('id="quotaNotice"'):HUD_HTML.index('<div id="agents"></div>')]
        self.assertIn("<svg ", notice_block)

    def test_live_api_exposes_autohide_backup_and_recovery_state(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-autohide-") as td:
            root = pathlib.Path(td)
            profiles = root / ".darkbox-profiles"
            now = int(time.time())

            def make_profile(name: str, hours: int, week: int, *, authed: bool = True, week_reset: int | None = None) -> pathlib.Path:
                prof = profiles / name
                (prof / ".gemini").mkdir(parents=True, exist_ok=True)
                if authed:
                    (prof / ".gemini" / "oauth_creds.json").write_text(
                        json.dumps({"email": f"{name}@example.com"}), encoding="utf-8"
                    )
                (prof / "quota_live.json").write_text(
                    json.dumps({
                        "h5_pct": hours,
                        "week_pct": week,
                        "h5_reset": now + 7200,
                        "week_reset": now + 28720 if week_reset is None else week_reset,
                    }),
                    encoding="utf-8",
                )
                return prof

            p_ok = make_profile("agent-01", 80, 70)
            p_dead = make_profile("agent-03", 90, 0)
            p_backup = make_profile("reserve", 65, 55, authed=True)
            p_judge = make_profile("judge-01", 50, 60)

            opts = prepare_demo(root / "demo")
            b1 = AgentSpec("Agent-01", "agy", str(p_ok), model="Demo")
            b2 = AgentSpec("Agent-03", "agy", profile_dirs=[str(p_dead), str(p_backup)], model="Demo")
            j1 = AgentSpec("Judge-01", "agy", str(p_judge), model="Demo")
            opts.update(
                backend="local",
                home_dir=root,
                profiles_root=profiles,
                builders=[b1, b2],
                judges=[j1],
                advisor=None,
            )

            with patch.dict(os.environ, FOUNDRY_AGY_QUOTA_FILE="", FOUNDRY_GROK_QUOTA_FILE=""):
                with create_hud_server(host="127.0.0.1", port=0, **opts) as server:
                    thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
                    thread.start()
                    try:
                        url = f"http://127.0.0.1:{server.server_port}/api/live"

                        def fetch_agent03() -> dict:
                            with urlopen(url, timeout=10) as resp:
                                data = json.load(resp)
                            return next(row for row in data["builders"] if row["id"] == "Agent-03")

                        # 1. Exhausted primary WITH healthy authenticated backup -> stays in main grid
                        row_with_backup = fetch_agent03()
                        self.assertTrue(row_with_backup["quota"]["exhausted"])
                        self.assertEqual(row_with_backup["quota"]["exhausted_window"], "7d")
                        self.assertTrue(row_with_backup["has_healthy_backup"])
                        self.assertEqual(row_with_backup["account_email"], "agent-03@example.com")

                        # 2. Backup also runs out -> no healthy backup -> HUD auto-hides Agent-03
                        make_profile("reserve", 0, 55, authed=True)
                        row_no_backup = fetch_agent03()
                        self.assertTrue(row_no_backup["quota"]["exhausted"])
                        self.assertFalse(row_no_backup["has_healthy_backup"])
                        self.assertGreater(row_no_backup["quota"]["resets_at"], now)

                        # 3. Primary recovers (even if previous round left active_slot=0) -> auto-returns to grid
                        b2._active = 0
                        make_profile("agent-03", 85, 62)
                        row_recovered = fetch_agent03()
                        self.assertFalse(row_recovered["quota"]["exhausted"])
                        self.assertEqual(row_recovered["active_slot"], 1)
                    finally:
                        server.shutdown()
                        thread.join()

    def test_readmes_match_current_account_and_project_controls(self) -> None:
        labels = {
            "README.md": ("+ Add Account", "Builder · Primary", "Builder · Backup", "Start Run",
                          "Upload Folder", "Upload .zip",
                          "Show benched cards", "Hide benched cards"),
            "README.vi.md": ("+ Thêm tài khoản", "Xây dựng · Chính", "Xây dựng · Dự bị", "Bắt đầu chạy",
                             "Chọn thư mục từ máy", "Chọn tệp .zip",
                             "Hiện thẻ tạm rút", "Ẩn thẻ tạm rút"),
        }
        for name, controls in labels.items():
            guide = (REPO_ROOT / name).read_text(encoding="utf-8")
            self.assertFalse("auto-skips `.env*`" in guide or "tự bỏ qua `.env*`" in guide,
                             f"{name} overstates the importer's filename exclusions")
            for obsolete in (r"[−–-]\s*\d+\s*[×x]\s*\+", r"\bAdd\s+Failover\s+Slot\b"):
                with self.subTest(guide=name, removed=obsolete):
                    self.assertIsNone(re.search(obsolete, guide, re.I), f"{name} describes a removed control")
            for label in controls:
                with self.subTest(guide=name, label=label):
                    self.assertTrue(label in HUD_HTML, f"Missing HUD control {label!r}")
                    self.assertTrue(label in guide, f"{name} should document {label!r}")

    def test_config_flag_precedes_serve_in_account_guidance(self) -> None:
        # The CLI parses -c/--config on the global parser, before the subcommand.
        for name in ("README.md", "README.vi.md", "darkbox_foundry/hud.py"):
            with self.subTest(source=name):
                source = (REPO_ROOT / name).read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"\bfoundry\s+serve\s+(?:-c|--config)\b", source))

    def test_project_upload_copy_uses_vietnamese_server_term(self) -> None:
        # Check the translation for the actual modal helper, keeping English source text intact.
        modal = HUD_HTML.split('id="projectModal"', 1)[1].split("</dialog>", 1)[0]
        helper = re.search(r'id="projectSource"[^>]*>\s*<p class="sub">([^<]+)</p>', modal)
        self.assertIsNotNone(helper, "Missing upload guidance below the source field")
        translation = re.search(rf"'{re.escape(helper[1])}'\s*:\s*'([^']+)'", HUD_HTML)
        self.assertIsNotNone(translation, "Missing Vietnamese upload guidance")
        self.assertFalse("Nguồn mã nguồn" in HUD_HTML, "Redundant project source label")
        self.assertIn("máy chủ", translation[1])
        self.assertNotRegex(translation[1], r"(?i)\bservers?\b")

    def test_ui_craft_skill_readme_budget_links_and_hygiene(self) -> None:
        skill_text = (REPO_ROOT / "skills" / "darkbox-ui-craft" / "SKILL.md").read_text(encoding="utf-8")
        for required in ("Widescreen Dashboard Utilization", "1920x1080", "1440x900", "390x844", "auto-fit"):
            self.assertIn(required, skill_text)

        readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(readme_en.splitlines()), 350, "README.md must stay <= 350 lines")

        for name in ("README.md", "README.vi.md"):
            md_path = REPO_ROOT / name
            txt = md_path.read_text(encoding="utf-8")
            headings = {_slugify_heading(m.group(1)) for m in re.finditer(r"^#{1,6}\s+(.+)$", txt, re.M)}
            for link in re.findall(r"\]\(([^)\s]+)\)", txt):
                if link.startswith(("http://", "https://")):
                    continue
                if link.startswith("#"):
                    if link[1:]:
                        self.assertIn(link[1:], headings, f"Broken anchor in {name}: {link}")
                else:
                    target = md_path.parent / link.split("#")[0]
                    self.assertTrue(target.exists(), f"Broken local link in {name}: {link}")

        self.assertTrue((REPO_ROOT / "scripts" / "check_hud_layout.py").is_file())
        hygiene = scan_secret_hygiene(REPO_ROOT, check_private_ips=True)
        self.assertTrue(hygiene["clean"], hygiene)

    def test_gallery_12shots_compact_height_and_pending_roles_hud_contracts(self) -> None:
        for snippet in (
            ".brief{align-items:start;",
            "max-height:175px;overflow-y:auto",
            "#galleryBox img{width:clamp(120px,7vw,145px);height:76px;",
            '<aside id="rolesNotice" role="status" hidden></aside>',
            '<span id="shotCount"></span>',
            "d.pending_roles_save",
            "d.roles_save_error",
            "'Role changes queued until the current run finishes.':'Đã xếp hàng đổi vai trò. Sẽ áp dụng khi lượt này kết thúc.'",
            "'Saving again replaces the queued changes.':'Lưu lại sẽ thay thế thay đổi đang chờ.'",
            "'Could not save queued roles. Check the config and save again.':'Không lưu được vai trò đang chờ. Kiểm tra tệp cấu hình rồi lưu lại.'",
            ".replace(/^Demo · /,'Mô phỏng · ')",
        ):
            self.assertIn(snippet, HUD_HTML, f"Missing HUD contract snippet: {snippet}")

        layout_script = (REPO_ROOT / "scripts" / "check_hud_layout.py").read_text(encoding="utf-8")
        for marker in (
            'bounds["loaded"] != 12',
            'bounds["gallery"] > 175',
            'bounds["pilot"] > 260',
            'bounds["shots"] > 320',
            '"overflow-y", "auto"',
            "Mô phỏng ·",
        ):
            self.assertIn(marker, layout_script, f"check_hud_layout.py missing regression gate {marker!r}")

    def test_live_api_serves_12_real_screenshots_for_gallery_stress(self) -> None:
        sample_png = (REPO_ROOT / "darkbox_foundry" / "pulse.png").read_bytes()
        with tempfile.TemporaryDirectory(prefix="foundry-12shots-") as td:
            root = pathlib.Path(td)
            opts = prepare_demo(root / "demo")
            ws = opts["workspace_dir"]
            for i in range(1, 12):
                (ws / f"shot_{i:02d}.png").write_bytes(sample_png)
            with create_hud_server(host="127.0.0.1", port=0, **opts) as server:
                thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
                thread.start()
                try:
                    base = f"http://127.0.0.1:{server.server_port}"
                    with urlopen(f"{base}/api/live", timeout=10) as resp:
                        data = json.load(resp)
                    shots = data["screenshots"]
                    self.assertEqual(len(shots), 12, shots)
                    for rel in shots:
                        with urlopen(f"{base}/api/img?path={rel}", timeout=10) as img_resp:
                            self.assertEqual(img_resp.status, 200)
                            self.assertEqual(img_resp.headers.get_content_type(), "image/png")
                            self.assertTrue(img_resp.read(8) == PNG_MAGIC)
                finally:
                    server.shutdown()
                    thread.join()

    def test_v044_council_ux_four_fixes_and_scroll_affordance(self) -> None:
        # 1. Clean VI translations for built-in demo board messages, slot validation banners, and Demo · Read-only labels
        for snippet in (
            "const SAMPLE_BOARD_VI = {",
            "'All three judges approved the sample.':",
            "'Cả ba giám khảo đều đồng ý phê duyệt mẫu này.'",
            "Chưa chọn giám khảo. Hệ thống chỉ chạy kiểm tra tầng 1.",
            "'Demo · Read-only':'Mô phỏng · Chỉ đọc'",
            ".replace(/ · Demo(?= · |$)/g,' · Mẫu')",
            "if(typeof latest.board_md==='string')board(latest.board_md);",
        ):
            self.assertIn(snippet, HUD_HTML, f"Missing VI demo/board polish snippet: {snippet}")

        # 2. #shots scroll affordance (>4 images): EN/VI scroll label + visible scrollbar + bottom fade
        for snippet in (
            "#shots.has-scroll::after{",
            "#shots.has-scroll.at-bottom::after{opacity:0}",
            "#galleryBox::-webkit-scrollbar{width:7px}",
            "#shots.has-scroll #shotCount::after{content:\" ↓\"}",
            "`${shotTotal} shots · scroll`",
            ".replace(/^(\\d+) shots · scroll$/,'$1 ảnh · cuộn xem thêm')",
            "function syncShotsScroll(){",
        ):
            self.assertIn(snippet, HUD_HTML, f"Missing #shots scroll cue snippet: {snippet}")

        # 3. #pauseBtn disabled & muted when idle (!running && !paused)
        for snippet in (
            '<button id="pauseBtn" disabled>Pause</button>',
            "#pauseBtn:disabled{opacity:.48;",
            "const pauseActive=Boolean(d.running||d.paused);",
            "pauseBtn.disabled=!pauseActive;",
            "pauseBtn.classList.toggle('is-idle',!pauseActive);",
            "'Pause is available while a run is active':'Chỉ tạm dừng được khi hệ thống đang chạy'",
        ):
            self.assertIn(snippet, HUD_HTML, f"Missing #pauseBtn idle state snippet: {snippet}")

        # 4. Consistent EN/VI role labels in Accounts modal ("1 xây dựng · 1 giám khảo", not "1 chính")
        self.assertIn(
            "`${bp.length} builder${bp.length===1?'':'s'}${bb.length?` + ${bb.length} backup`:''}`",
            HUD_HTML,
        )
        self.assertIn(
            ".replace(/(\\d+) (?:builders?|primary) \\+ (\\d+) backup/g,'$1 xây dựng + $2 dự bị').replace(/(\\d+) (?:builders?|primary)\\b/g,'$1 xây dựng')",
            HUD_HTML,
        )
        self.assertNotIn("'$1 chính'", HUD_HTML)
        self.assertNotIn("'$1 chính + $2 dự bị'", HUD_HTML)

        # Layout gate enforces all 4 UX fixes on real Chromium
        layout_script = (REPO_ROOT / "scripts" / "check_hud_layout.py").read_text(encoding="utf-8")
        for marker in (
            '"12 ảnh · cuộn xem thêm"',
            '"12 shots · scroll"',
            'expect(loc("#pauseBtn")).to_be_disabled()',
            '"Grok · Mẫu · Chỉ đọc"',
            '"Cả ba giám khảo đều đồng ý phê duyệt mẫu này."',
            '"1 xây dựng · 1 giám khảo"',
            '"2 xây dựng + 1 dự bị · 2 giám khảo"',
        ):
            self.assertIn(marker, layout_script, f"check_hud_layout.py missing v0.4.4 UX gate {marker!r}")

    def test_vietnamese_host_verdict_is_scoped_and_exercised_after_a_run(self) -> None:
        # The initial tour contains no counters. Require the browser gate to
        # exercise the actual generated verdict and a lookalike operator note.
        layout = (REPO_ROOT / "scripts/check_hud_layout.py").read_text(encoding="utf-8")
        for marker in ('loc("#judgeBtn").click()', 'expect(messages.nth(1)).to_have_text(votes)',
                       'expect(messages.first).to_contain_text(votes)', '3/3 phiếu hợp lệ'):
            self.assertIn(marker, layout)
        for marker in ("g.title.startsWith('HOST GATE VERDICT — ')", "m.who==='Foundry'",
                       "phiếu hợp lệ", "Chỉ chấm lại", "Bỏ qua hội đồng"):
            self.assertIn(marker, HUD_HTML, f"Missing generated verdict guard or label: {marker}")

    def test_curated_six_evidence_pngs_and_multi_item_skills(self) -> None:
        evidence_dir = REPO_ROOT / "evidence"
        actual_pngs = {p.name for p in evidence_dir.glob("*.png")}
        self.assertEqual(actual_pngs, CURATED_EVIDENCE_SHOTS)
        for name in sorted(CURATED_EVIDENCE_SHOTS):
            blob = (evidence_dir / name).read_bytes()
            self.assertTrue(blob.startswith(PNG_MAGIC), name)
            self.assertGreater(len(blob), 8000, name)

        collected = {pathlib.Path(p).name for p in _collect_screenshots(REPO_ROOT, limit=6)}
        self.assertEqual(collected, CURATED_EVIDENCE_SHOTS)

        for rel in ("skills/darkbox-ui-craft/SKILL.md", "skills/darkbox-self-trial/SKILL.md"):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            for required in ("Multi-Item Stress Test", ">= 12", "#pilot <= 260px", "#shots <= 320px"):
                self.assertIn(required, txt, f"{rel} missing {required!r}")


if __name__ == "__main__":
    unittest.main()

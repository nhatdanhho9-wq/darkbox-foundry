"""#B5: Vietnamese Round 000 system notes follow the canned sentence, not the role label."""
from __future__ import annotations

import pathlib
import re
import shutil
import unittest

from darkbox_foundry.hud import HUD_HTML
from darkbox_foundry.spec import render_spec

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]


ONLINE = (
    "## [Round 000]\n"
    "Workspace is online. All 2 peer agents share this workspace, `BOARD.md`, `PROJECT_BRAIN.md`, and `$EVO_ARSENAL`.\n"
    "Write your round update to `inbox/r<ROUND>_<agent_id>.md` (merged into `BOARD.md` after each round).\n"
)
IMPORTED = (
    "## [Imported baseline]\n"
    "Existing project imported into workspace. All 5 peer agents share this workspace, `BOARD.md`, `PROJECT_BRAIN.md`, and `$EVO_ARSENAL`.\n"
    "Read existing code, `PROJECT_BRAIN.md`, and tests FIRST before making surgical edits.\n"
    "Write your round update to `inbox/r<ROUND>_<agent_id>.md` (merged into `BOARD.md` after each round).\n"
)
USER_NOTE = (
    "## [HUMAN OPERATOR — 21:29:37 31/12]\n"
    "Keep this note in English. Workspace is online for operators, not the canned system line.\n"
)


class SystemNoteViTests(unittest.TestCase):
    def test_readme_heroes_and_import_spec_name_both_token_fields(self) -> None:
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        alts = re.findall(
            r"!\[([^\]]+)\]\((docs/assets/foundry-hud-(?:desktop|mobile)\.png)\)",
            readme,
        )
        self.assertEqual(
            [path for _alt, path in alts],
            ["docs/assets/foundry-hud-desktop.png", "docs/assets/foundry-hud-mobile.png"],
        )
        for alt, path in alts:
            self.assertIn("English", alt, path)
            self.assertNotIn("Vietnamese", alt, path)
        self.assertNotIn("show the Vietnamese HUD", readme)

        spec = render_spec("import")
        self.assertIn("paste it in `+ New Project` or under Capabilities & Tools", spec)
        self.assertNotIn("paste Bearer token under Capabilities & Tools when accessing remotely", spec)

    def test_vi_board_translates_canned_system_lines_only(self) -> None:
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        hud = (REPO_ROOT / "darkbox_foundry" / "hud.py").read_text(encoding="utf-8")
        self.assertNotIn("g.title.trim()==='Round 000'&&m.who===tr('System')", hud)
        if not chrome:
            self.skipTest("Chrome/Chromium unavailable")
        try:
            from playwright.sync_api import sync_playwright
        except ModuleNotFoundError as exc:
            if exc.name != "playwright":
                raise
            self.skipTest("Playwright unavailable")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=chrome)
            try:
                page = browser.new_page()
                page.set_content(HUD_HTML, wait_until="domcontentloaded")
                online = self._board(page, ONLINE.replace("\n", "\r\n"), "vi")
                imported = self._board(page, IMPORTED, "vi")
                note = self._board(page, USER_NOTE, "vi")
                english = self._board(page, ONLINE, "en")
            finally:
                browser.close()
        self.assertIn("Không gian làm việc đã sẵn sàng. 2 tác nhân dùng chung thư mục này,", online)
        self.assertIn("Ghi báo cáo vòng vào inbox/r<ROUND>_<agent_id>.md", online)
        self.assertIn("$EVO_ARSENAL", online)
        self.assertNotIn("Workspace is online", online)
        self.assertNotIn("Vòng 000]", online)
        self.assertIn("Đã nhập dự án. 5 tác nhân dùng chung thư mục này,", imported)
        self.assertIn("Đọc mã nguồn, PROJECT_BRAIN.md và kiểm thử trước khi chỉnh sửa.", imported)
        self.assertNotIn("Existing project imported", imported)
        self.assertIn("Keep this note in English. Workspace is online for operators", note)
        self.assertNotIn("Không gian làm việc đã sẵn sàng", note)
        self.assertIn("Workspace is online. All 2 peer agents", english)
        self.assertNotIn("Không gian làm việc đã sẵn sàng", english)

    def _board(self, page, md: str, lang: str) -> str:
        return page.evaluate(
            """async ({md, lang}) => {
              applyLanguage(lang);
              board(md);
              await new Promise(r => setTimeout(r, 0));
              return document.querySelector('#boardPane').innerText;
            }""",
            {"md": md, "lang": lang},
        )


if __name__ == "__main__":
    unittest.main()

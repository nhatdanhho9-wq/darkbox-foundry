"""Lock capture scripts to the current Accounts sign-in controls."""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch

from darkbox_foundry.web import create_hud_server
from scripts.capture_council_gaps import config_fixture

ROOT = Path(__file__).resolve().parents[1]


class CaptureScriptContract(unittest.TestCase):
    def test_scripts_do_not_require_the_retired_login_label(self) -> None:
        capture = (ROOT / "scripts" / "capture_council_gaps.py").read_text(encoding="utf-8")
        layout = (ROOT / "scripts" / "check_hud_layout.py").read_text(encoding="utf-8")
        demo = (ROOT / "scripts" / "check_demo.py").read_text(encoding="utf-8")
        self.assertNotIn('to_have_text("Đăng nhập thiết bị")', capture)
        self.assertIn('to_have_text("Đăng nhập")', capture)
        self.assertNotIn("loc('[data-vendor=\"agy\"] [data-copy-slot-cmd]').first", layout)
        self.assertLess(layout.find("[data-manual-slot]"), layout.find("copyManualCmdBtn"))
        self.assertIn("expect_row_login(", layout)
        self.assertLess(demo.find("[data-manual-slot]"), demo.find(".acc-cmd code"))
        self.assertNotIn('for copy_button in loc("[data-copy-slot-cmd]").all()', demo)

    def test_chromium_sign_in_and_hidden_shell_command(self) -> None:
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        if not chrome:
            self.skipTest("Chrome/Chromium unavailable")
        try:
            from playwright.sync_api import sync_playwright
        except ModuleNotFoundError as exc:
            if exc.name != "playwright":
                raise
            self.skipTest("Playwright unavailable")
        from scripts.check_hud_layout import fixture

        with tempfile.TemporaryDirectory(prefix="foundry-capture-contract-") as folder:
            root = Path(folder)
            env = {"HOME": folder, "USERPROFILE": folder, "CODEX_HOME": "",
                   "FOUNDRY_AGY_QUOTA_FILE": "", "FOUNDRY_GROK_QUOTA_FILE": ""}
            with patch.dict(os.environ, env, clear=False):
                account_lab = config_fixture(root / "lab")
                layout_cfg, _primary, _backup = fixture(root / "layout")
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=chrome)
                    try:
                        self._assert_account_lab(browser, account_lab)
                        self._assert_layout_agy_row(browser, layout_cfg)
                    finally:
                        browser.close()

    def _serve(self, config):
        server = create_hud_server(host="127.0.0.1", port=0, **config)
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return f"http://127.0.0.1:{server.server_port}"

    def _assert_account_lab(self, browser, config) -> None:
        from playwright.sync_api import expect

        page = browser.new_page()
        try:
            page.goto(self._serve(config), wait_until="domcontentloaded")
            page.locator("#vi").click()
            expect(page.locator("html")).to_have_attribute("lang", "vi")
            page.locator("#accountsBtn").click()
            login = page.locator('[data-vendor="codex"] .slot-login').first
            expect(login).to_have_text("Đăng nhập", timeout=15000)
            expect(login).not_to_have_text("Đăng nhập thiết bị")
            expect(page.locator('[data-vendor="agy"] [data-clone-slot]').first).to_have_text("Nhân bản")
        finally:
            page.close()

    def _assert_layout_agy_row(self, browser, config) -> None:
        from playwright.sync_api import expect

        page = browser.new_page()
        try:
            page.goto(self._serve(config), wait_until="domcontentloaded")
            page.locator("#vi").click()
            page.locator("#accountsBtn").click()
            row = page.locator('[data-vendor="agy"] .slot-row').filter(has_text="agent-01")
            expect(row).to_be_visible(timeout=15000)
            expect(row.locator("[data-copy-slot-cmd]")).to_have_count(0)
            manual = row.locator("[data-manual-slot]")
            if manual.count():
                for needle in (".darkbox-profiles/agent-01", "agy login"):
                    expect(manual).to_have_attribute("title", re.compile(re.escape(needle)))
                manual.click()
                code = page.locator("#codexDeviceBox .acc-cmd code").first
                expect(code).to_contain_text(".darkbox-profiles/agent-01")
                expect(code).to_contain_text("agy login")
                expect(page.locator("#copyManualCmdBtn")).to_be_visible()
                expect(page.locator("#copyManualPsBtn")).to_be_visible()
                expect(page.locator("#codexDeviceBox .acc-cmd code").nth(1)).to_contain_text("USERPROFILE")
                return
            expect(row.locator("[data-device-slot]")).to_have_text(re.compile(r"^Đăng nhập(?: lại)?$"))
            expect(row.locator(".acc-cmd")).to_have_count(0)
        finally:
            page.close()

    def test_guides_match_hidden_shell_until_sign_in(self) -> None:
        en = (ROOT / "README.md").read_text(encoding="utf-8")
        vi = (ROOT / "README.vi.md").read_text(encoding="utf-8")
        install = (ROOT / "install.sh").read_text(encoding="utf-8")
        self.assertNotIn("**Copy login**", en)
        self.assertNotIn("Review the command below the row", en)
        self.assertNotIn("**`Chép lệnh`**", vi)
        self.assertNotIn("**`Đăng nhập thiết bị` / `Đăng nhập lại`**", vi)
        self.assertIn("PowerShell command only after that click", en)
        self.assertIn("PowerShell sau cú bấm đó", vi)
        self.assertIn("Sign in on each row", install)
        self.assertIn("agy login --no-browser", install)
        self.assertIn("grok login --device-auth", install)
        from darkbox_foundry.accounts import VENDOR_LOGIN_CMDS
        from darkbox_foundry.doctor import VENDOR_CATALOG

        catalog = {item["adapter"]: item["login_cmd"] for item in VENDOR_CATALOG}
        for adapter, cmd in VENDOR_LOGIN_CMDS.items():
            self.assertEqual(catalog[adapter], cmd, adapter)


if __name__ == "__main__":
    unittest.main()

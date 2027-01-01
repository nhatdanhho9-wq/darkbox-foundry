"""A later HUD poll must not dismiss an unacknowledged cancellation."""
from pathlib import Path
import shutil
import tempfile
import unittest

from darkbox_foundry.demo import prepare_demo


class RunWarningTests(unittest.TestCase):
    def test_poll_overlaps_project_changed_refresh(self):
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        if not chrome:
            self.skipTest("Chrome or Chromium required")
        try:
            from playwright.sync_api import expect, sync_playwright
        except ImportError:
            self.skipTest("Playwright required")
        from scripts.check_hud_layout import serve

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw, \
                pw.chromium.launch(executable_path=chrome) as browser, \
                serve("127.0.0.1", prepare_demo(Path(tmp))) as url:
            page = browser.new_page()
            page.set_default_timeout(5000)
            page.goto(url)
            page.wait_for_function("Number.isSafeInteger(latest.project_epoch)")
            # Control the order of two real /api/live responses. The second
            # request supersedes the first, but renders only after the alert.
            page.evaluate("""() => {
                const original = window.fetch;
                let count = 0;
                window.fetch = async (...args) => {
                    const response = await original(...args);
                    if (response.status === 409) count = 1;
                    if (args[0] === '/api/live' && count) {
                        if (count++ === 1) window.poll = refresh();
                        else if (count === 3) await new Promise(resolve => { window.releasePoll = resolve; });
                    }
                    return response;
                };
            }""")

            def switch(route):
                epoch = route.request.post_data_json["project_epoch"]
                response = page.request.post(url + "/api/new-project", data={"title": "Atlas", "project_epoch": epoch})
                self.assertTrue(response.ok)
                route.continue_()

            page.route("**/api/start", switch, times=1)
            with page.expect_response("**/api/start") as result:
                page.locator("#startRunBtn").click()
            self.assertEqual(result.value.status, 409)
            warning = page.locator("#runWarning")
            expect(warning).to_be_visible()
            page.wait_for_function("typeof window.releasePoll === 'function'")
            page.evaluate("async () => { window.releasePoll(); await window.poll; }")
            expect(page.locator("#foundryName")).to_contain_text("Atlas")
            expect(warning).to_be_visible()
            self.assertFalse(page.request.get(url + "/api/live").json()["running"])

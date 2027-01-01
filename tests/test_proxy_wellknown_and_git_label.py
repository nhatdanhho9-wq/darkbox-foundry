"""#B2 proxy discovery paths and #B3 Git remote label / GitHub device row."""
from __future__ import annotations

from pathlib import Path
import shutil
import unittest

from darkbox_foundry.hud import HUD_HTML


class ProxyAndGitLabelContractTests(unittest.TestCase):
    def test_remote_proxy_lists_oauth_discovery(self) -> None:
        self.assertIn(
            "only expose /mcp, /.well-known/oauth-* and /oauth/* via a trusted HTTPS proxy.",
            HUD_HTML,
        )
        self.assertIn(
            "chỉ mở /mcp, /.well-known/oauth-* và /oauth/* qua proxy HTTPS đáng tin cậy.",
            HUD_HTML,
        )
        self.assertNotIn("only expose /mcp and /oauth/*", HUD_HTML)
        self.assertNotIn("chỉ mở /mcp và /oauth/*", HUD_HTML)

    def test_empty_remote_word_is_outside_code(self) -> None:
        self.assertIn(
            "st.remote_url?`<code>${esc(st.remote_url)}</code>`:'<span>none</span>'",
            HUD_HTML,
        )
        self.assertIn(
            "st.branch?`<code>${esc(st.branch)}</code>`:'<span>(detached)</span>'",
            HUD_HTML,
        )
        self.assertNotIn("remote_url||'none'", HUD_HTML)
        self.assertNotIn("remote_url||tr('none')", HUD_HTML)
        self.assertIn("#gitDeviceBox .device-box-head b{flex:1 0 auto;min-width:max-content;white-space:nowrap", HUD_HTML)
        self.assertIn('class="device-code-row"', HUD_HTML)
        # The translator still ignores code, which is why the fallback cannot live there.
        self.assertIn("el.closest('script,style,code,pre", HUD_HTML)

    def test_live_github_login_row_and_remote_label(self) -> None:
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        if not chrome or not Path(chrome).exists():
            self.skipTest("Chrome/Chromium unavailable")
        try:
            import playwright.sync_api  # noqa: F401
        except ImportError:
            self.skipTest("Playwright unavailable")
        from scripts.check_github_login_layout import run

        run()


if __name__ == "__main__":
    unittest.main()

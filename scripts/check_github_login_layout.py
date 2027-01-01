"""Lock the GitHub device-login row and the empty remote label on desktop and mobile.

The empty remote word must stay outside <code> so Vietnamese mode shows "chưa có"
after a language switch. The copy button stays on the same row as the device code.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import tempfile
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.workspace import init_workspace
from scripts.capture_council_gaps import capture
from scripts.check_hud_layout import serve


def _metrics(page) -> dict:
    return page.evaluate(
        """() => {
          const title = document.querySelector('#gitDeviceBox .device-box-head b');
          const code = document.querySelector('#gitDeviceBox .device-code strong');
          const btn = document.querySelector('#copyGhCodeBtn');
          const modal = document.querySelector('#gitModal');
          const tr = title.getBoundingClientRect();
          const cr = code.getBoundingClientRect();
          const br = btn.getBoundingClientRect();
          return {
            titleLines: title.getClientRects().length,
            titleH: tr.height,
            sameRow: Math.abs((cr.top + cr.bottom) / 2 - (br.top + br.bottom) / 2) < 8,
            btnAfter: br.left >= cr.right - 1,
            modalOverflow: modal.scrollWidth - modal.clientWidth,
            titleOverflow: title.scrollWidth - title.clientWidth,
            rowOverflow: document.querySelector('#gitDeviceBox .device-code-row').scrollWidth
              - document.querySelector('#gitDeviceBox .device-code-row').clientWidth,
          };
        }"""
    )


def _open_login(page) -> None:
    loc = page.locator
    loc("#gitBtn").click()
    expect(loc("#gitModal")).to_be_visible()
    expect(loc("#gitHubLoginBtn")).to_be_visible()
    with page.expect_response("**/api/git/login") as login:
        loc("#gitHubLoginBtn").click()
    assert login.value.ok, login.value.text()
    body = login.value.json()
    assert body["session"]["status"] == "awaiting_auth", body
    expect(loc("#gitDeviceBox strong")).to_have_text("DEMO-ONLY")
    expect(loc("#copyGhCodeBtn")).to_be_visible()


def _lang(page, code: str) -> None:
    # The Git dialog sits in the top layer, so a normal click can miss the header control.
    page.locator(f"#{code}").evaluate("el => el.click()")
    expect(page.locator("html")).to_have_attribute("lang", code)


def check(page, url: str, output: Path | None) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    loc = page.locator
    page.set_viewport_size({"width": 1440, "height": 900})
    assert page.goto(url, wait_until="domcontentloaded").ok
    expect(loc("html")).to_have_attribute("lang", "en")
    _open_login(page)
    expect(loc("#gitMeta")).to_contain_text("Remote:")
    expect(loc("#gitMeta")).to_contain_text("none")
    assert "none" not in loc("#gitMeta code").all_text_contents()
    _lang(page, "vi")
    expect(loc("#gitMeta")).to_contain_text("Kho từ xa:")
    expect(loc("#gitMeta")).to_contain_text("chưa có")
    assert "none" not in loc("#gitMeta code").all_text_contents()
    assert "chưa có" not in loc("#gitMeta code").all_text_contents()
    _lang(page, "en")
    expect(loc("#gitMeta")).to_contain_text("none")
    expect(loc("#gitMeta")).not_to_contain_text("chưa có")
    _lang(page, "vi")
    shots = ((1440, 900), (390, 844), (1920, 1080))
    for width, height in shots:
        page.set_viewport_size({"width": width, "height": height})
        loc("#gitDeviceBox").evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
        expect(loc("#gitDeviceBox")).to_be_in_viewport(ratio=1)
        expect(loc("#copyGhCodeBtn")).to_be_in_viewport(ratio=1)
        metrics = _metrics(page)
        assert metrics["titleLines"] == 1 and metrics["titleH"] < 36, (width, metrics)
        assert metrics["sameRow"] and metrics["btnAfter"], (width, metrics)
        assert metrics["modalOverflow"] <= 1 and metrics["titleOverflow"] <= 1, (width, metrics)
        assert metrics["rowOverflow"] <= 1, (width, metrics)
        if output is not None:
            capture(page, output, f"github-login-vi-{width}.png")
    _lang(page, "en")
    if output is not None:
        for width, height in shots:
            page.set_viewport_size({"width": width, "height": height})
            loc("#gitDeviceBox").evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
            expect(loc("#copyGhCodeBtn")).to_be_visible()
            metrics = _metrics(page)
            assert metrics["titleLines"] == 1 and metrics["sameRow"] and metrics["btnAfter"], (width, metrics)
            assert metrics["modalOverflow"] <= 1 and metrics["rowOverflow"] <= 1, (width, metrics)
            capture(page, output, f"github-login-en-{width}.png")
    loc("#closeGitBtn").click()
    expect(loc("#gitModal")).to_be_hidden()
    loc("#mcpBtn").click()
    loc("#remoteMode").click()
    expect(loc("#remoteHint")).to_contain_text("/.well-known/oauth-*")
    expect(loc("#remoteHint")).to_contain_text("/mcp")
    expect(loc("#remoteHint")).to_contain_text("/oauth/*")
    _lang(page, "vi")
    expect(loc("#remoteHint")).to_contain_text("/.well-known/oauth-*")
    expect(loc("#remoteHint")).to_contain_text("chỉ mở /mcp")
    assert not errors, errors


def run(output: Path | None = None, browser: str | None = None) -> None:
    browser = browser or shutil.which("google-chrome") or shutil.which("chromium")
    if not browser or not Path(browser).exists():
        raise SystemExit("ACTION_NEEDED: Chrome/Chromium is required for the GitHub login layout check.")
    if output:
        output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="foundry-gh-login-") as folder:
        root = Path(folder)
        ws = root / "work"
        init_workspace(ws, root / "runs", root / "arsenal", run_title="Pulse", agent_count=0)
        fake = root / "bin"
        fake.mkdir()
        gh = fake / "gh"
        gh.write_text(
            "#!/bin/sh\n"
            '[ "$1 $2" = "auth login" ] || exit 1\n'
            'echo "https://github.com/login/device DEMO-ONLY"\n'
            "exec sleep 60\n",
            encoding="utf-8",
        )
        gh.chmod(0o700)
        empty = root / "gitconfig"
        empty.write_text("", encoding="utf-8")
        config = dict(
            workspace_dir=ws,
            runs_archive_dir=root / "runs",
            arsenal_dir=root / "arsenal",
            ops_room_dir=root / "ops",
            home_dir=root,
            profiles_root=root / "profiles",
            backend="local",
            builders=[],
            judges=[],
            ui_language="en",
        )
        env = dict(
            PATH=str(fake) + os.pathsep + os.environ.get("PATH", ""),
            HOME=str(root),
            USERPROFILE=str(root),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=str(empty),
            GH_CONFIG_DIR=str(root / "gh-config"),
        )
        with patch.dict(os.environ, env), serve("127.0.0.1", config) as url, sync_playwright() as pw:
            with pw.chromium.launch(executable_path=browser) as launched:
                page = launched.new_page()
                try:
                    check(page, url, output)
                finally:
                    page.close()
    print("GITHUB_LOGIN_LAYOUT_OK", "shots" if output else "dom-only", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--browser", default=None)
    args = parser.parse_args()
    run(args.output, args.browser)


if __name__ == "__main__":
    main()

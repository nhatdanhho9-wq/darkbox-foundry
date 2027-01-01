"""Real browser checks for the remaining HUD dialogs on disposable projects."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import tempfile
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.demo import prepare_demo
from scripts.capture_council_gaps import capture, config_fixture
from scripts.check_hud_layout import serve


def check(page, url, output, config):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    loc = page.locator
    page.goto(url)
    loc("#vi").click()
    expect(loc("html")).to_have_attribute("lang", "vi")

    def shots(state, selector):
        for w, h in ((1440, 900), (390, 844)):
            page.set_viewport_size({"width": w, "height": h})
            item = loc(selector).first
            item.evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
            expect(item).to_be_in_viewport(ratio=1)
            assert not page.evaluate("Array.from(document.querySelectorAll('dialog[open]')).some(d=>d.scrollWidth>d.clientWidth+1)")
            if state.startswith("login-"):
                expect(loc("#codexDeviceBox")).to_be_in_viewport(ratio=1)
                assert loc("#codexDeviceBox .device-box-head b").bounding_box()["height"] < 72
                expect(loc("#copyDeviceCodeBtn, #submitPasteCodeBtn")).to_be_in_viewport(ratio=1)
            capture(page, output, f"{state}-vi-{w}.png")
        page.set_viewport_size({"width": 1440, "height": 900})
        print(state, "1440 + 390", flush=True)

    loc("#mcpBtn").click()
    expect(loc("#mcpCode")).to_contain_text("darkbox_foundry.cli")
    local = json.loads(loc("#mcpCode").text_content())["mcpServers"]["darkbox"]
    assert Path(local["command"]).is_absolute()
    assert "PYTHONPATH" in (local.get("env") or {}), local
    expect(loc("#localHint")).to_contain_text("PYTHONPATH")
    if config["backend"] == "demo":
        assert "--demo" in local["args"]
        loc("#remoteMode").click()
        expect(loc("#mcpCode")).to_contain_text("/mcp")
        expect(loc("#mcpToken")).to_have_attribute("type", "password")
        expect(loc("#reveal")).to_be_hidden()
        expect(loc("#copyToken")).to_be_hidden()
        expect(loc("#mcpTokenHelp")).to_contain_text("ops_room/mcp.token")
        expect(loc("#mcpTokenHelp")).to_contain_text("FOUNDRY_MCP_TOKEN")
        expect(loc("#remoteHint")).to_contain_text("HUD")
        expect(loc("#remoteHint")).to_contain_text("/mcp")
        expect(loc("#remoteHint")).to_contain_text("/.well-known/oauth-*")
        expect(loc("#remoteHint")).to_contain_text("/oauth/*")
        loc("#mcpToken").fill("demo-probe-token")
        expect(loc("#reveal")).to_be_visible()
        expect(loc("#copyToken")).to_be_visible()
        loc("#mcpToken").fill("")
        expect(loc("#reveal")).to_be_hidden()
        expect(loc("#copyToken")).to_be_hidden()
        shots("mcp-http", "#remoteMode")
        loc("#mcpModal [data-close]").click()
        loc("#gitBtn").click()
        expect(loc("#gitPushForm")).to_contain_text("URL HTTPS kho từ xa")
        expect(loc("#gitPushForm")).not_to_contain_text("URL GitHub HTTPS")
        loc("#closeGitBtn").click()
        loc("#simulateLive").click()
        expect(loc("#agents .role-card.cooldown .state-pill").first).to_have_text("CHỜ HỒI")
        loc("#simulateLive").click()
        loc("#attachBtn").click()
        loc("#toolModal summary").click()
        expect(loc('[name="extra_mounts"]')).to_be_visible()
        shots("environment", '[name="extra_ports"]')
        loc("#toolModal [data-close]").click()
        loc("#filesBox").get_by_text("pulse.py", exact=True).click()
        expect(loc("#modalContent")).to_contain_text("def availability")
        shots("source", "#modalTitle")
        loc("#closeBtn").click()
        with page.expect_popup() as popup:
            loc("#galleryBox a").first.click()
        image = popup.value
        expect(image.locator("img")).to_be_visible()
        assert image.locator("img").evaluate("el=>el.naturalWidth") >= 600
        capture(image, output, "preview-image-vi-1440.png")
        image.close()
        loc("#accountsBtn").click()
        expect(loc('[data-vendor="opencode"]')).not_to_contain_text("judge_backend")
        for ad in ("codex", "grok", "agy", "opencode"):
            card = loc(f'[data-vendor="{ad}"]')
            with page.expect_response("**/api/accounts/connect") as resp:
                card.locator("[data-device-slot]").first.click()
            session = resp.value.json()["session"]
            assert session["demo"] and session["adapter"] == ad
            box = card.locator("#codexDeviceBox")
            expect(box).to_be_visible()
            expect(box).not_to_contain_text("Demo preview:")
            expect(box).not_to_contain_text("`")
            expect(box.locator("p code")).to_have_count(1)
            if ad == "opencode":
                expect(box.locator("a")).to_have_attribute("href", "https://opencode.ai/auth")
            if session["user_code"]:
                expect(box).to_contain_text(session["user_code"])
            else:
                expect(box.locator("#pasteCodeInput")).to_be_visible()
            shots("login-" + ad, "#codexDeviceBox")
            loc("#closeDeviceBoxBtn").click()
        loc("#closeAccountsBtn").click()
        saved = loc("#runSelect option[value]:not([value=''])").first
        epoch = page.evaluate("latest.project_epoch")
        loc("#runSelect").select_option(saved.get_attribute("value"))
        with page.expect_response("**/api/switch", timeout=30000) as response:
            loc("#spawnSeparate").click()
        assert response.value.request.post_data_json["project_epoch"] == epoch
        result = response.value.json()
        assert result.get("isolated"), result
        try:
            expect(loc("#separateLink")).to_have_attribute("href", result["url"])
            shots("separate", "#separateLink")
            with page.expect_popup() as child:
                loc("#separateLink").click()
            expect(child.value.locator("#foundryName")).to_be_visible()
            child.value.close()
        finally:
            assert page.request.post(url.rstrip("/") + "/api/separate-boxes/stop", data={"port":result["port"]}).ok
    else:
        assert local["args"][-1] == str(config["config_path"].resolve())
        shots("mcp-local", "#copyConfig")
        loc("#mcpModal [data-close]").click()
        loc("#accountsBtn").click()
        slot = loc('[data-vendor="agy"] [data-clone-slot]').first
        with page.expect_response("**/api/accounts/connect") as response:
            slot.click()
        data = response.value.json()
        assert data["ok"] and data["action"] == "clone_profile"
        clone = config["profiles_root"] / Path(data["target_slot"]).name
        assert (clone / ".gemini/oauth_creds.json").read_bytes() == (clone.parent / "builder/.gemini/oauth_creds.json").read_bytes()
        row = loc('[data-vendor="agy"] .slot-row').filter(has_text=clone.name)
        expect(row).to_have_count(1)
        assert row.evaluate("el=>el.getBoundingClientRect().height") <= 44
        expect(loc("#accountsModal .no-advisor-opt")).to_be_hidden()
        shots("clone", f'[data-slot-path$="/{clone.name}"]')
    assert not errors, errors


def check_bearer_field(browser, root, output):
    # A second loopback address exercises the non-default hostname UI without
    # exposing a listening socket to the LAN. No secret is entered or captured.
    config = config_fixture(root)
    config["mcp_token"] = secrets.token_urlsafe(32)
    with serve("127.0.0.2", config) as url:
        page = browser.new_page()
        try:
            page.goto(url)
            page.locator("#vi").click()
            field = page.locator("#operatorToken")
            expect(field).to_have_attribute("type", "password")
            expect(field).to_have_value("")
            expect(page.locator("#remoteAuth")).to_contain_text("ops_room/mcp.token")
            expect(page.locator("#remoteAuth")).to_contain_text("FOUNDRY_MCP_TOKEN")
            expect(page.locator("#councilPill")).to_be_hidden()
            for w, h in ((1440, 900), (390, 844)):
                page.set_viewport_size(dict(width=w, height=h))
                field.evaluate("el=>el.scrollIntoView({block:'center'})")
                expect(field).to_be_in_viewport(ratio=1)
                capture(page, output, f"bearer-field-vi-{w}.png")
            print("Bearer field 1440 + 390")
        finally:
            page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("screenshots"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp, USERPROFILE=tmp, CODEX_HOME=""):
        with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
            check_bearer_field(browser, Path(tmp) / "remote", args.output)
            for config in (config_fixture(Path(tmp)/"local"), prepare_demo(Path(tmp)/"demo")):
                with serve("127.0.0.1", config) as url:
                    page = browser.new_page(viewport={"width":1440, "height":900})
                    try:
                        check(page, url, args.output, config)
                    finally:
                        page.close()


if __name__ == "__main__":
    main()

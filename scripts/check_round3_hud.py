"""Exercise the release dialogs with an isolated local HUD, Chrome and real HTTP requests."""
import argparse
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import tempfile
import zipfile
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.workspace import init_workspace
from scripts.check_hud_layout import serve
from scripts.live_fixture import live_fixture

SIZES = ((390, 844), (1440, 900), (1920, 1080))


def photo(page, output, name, lang, width, dialog, controls):
    for control in controls:
        expect(page.locator(control)).to_be_in_viewport(ratio=1)
    assert page.locator(dialog).evaluate("""el => {
        const b=el.getBoundingClientRect();
        return document.documentElement.scrollWidth<=innerWidth && el.scrollWidth<=el.clientWidth+1 &&
          [...el.querySelectorAll('button:not([hidden])')].filter(e=>e.offsetWidth).every(e=>{
            const r=e.getBoundingClientRect();
            return r.bottom<=b.bottom+1 && r.top>=b.top-1 && e.scrollWidth<=e.clientWidth+1;
          })
    }"""), (name, lang, width)
    page.screenshot(path=output / f"{name}-{lang}-{width}.png", animations="disabled")


def dialogs(browser, root, output):
    ws = root / "work"
    init_workspace(ws, root / "runs", root / "ars", agent_count=2)
    token = secrets.token_urlsafe(32)
    opts = dict(workspace_dir=ws, runs_archive_dir=root / "runs", arsenal_dir=root / "ars",
                ops_room_dir=root / "ops", home_dir=root, profiles_root=root / "profiles",
                backend="local", mcp_token=token, builders=[], judges=[])
    with serve("127.0.0.2", opts) as url:
        page = browser.new_page(permissions=["clipboard-read", "clipboard-write"])
        errors = []
        page.set_default_timeout(7000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        loc = page.locator
        try:
            page.goto(url)
            page.wait_for_function("Number.isSafeInteger(latest.project_epoch)")
            for lang in ("vi", "en"):
                loc("#" + lang).click()
                for width, height in SIZES:
                    page.set_viewport_size(dict(width=width, height=height))
                    loc("#mcpBtn").click()
                    for mode in ("local", "remote"):
                        loc("#" + mode + "Mode").click()
                        expect(loc("#copyConfig")).to_be_in_viewport(ratio=1)
                        loc("#copyConfig").click()
                        expect(loc("#copyStatus")).to_have_text("Đã sao chép" if lang == "vi" else "Copied")
                        copied = json.loads(page.evaluate("navigator.clipboard.readText()"))
                        assert copied == json.loads(loc("#mcpCode").text_content())
                        spec = copied["mcpServers"]["darkbox"]
                        if mode == "remote":
                            hint = loc("#remoteHint").inner_text()
                            for required in ("PKCE", "/mcp", "/.well-known/oauth-*", "/oauth/*",
                                             "Giữ HUD" if lang == "vi" else "Keep the unauthenticated HUD"):
                                assert required in hint, (lang, width, required, hint)
                            assert loc("#mcpCode").evaluate(
                                "el => el.scrollHeight <= el.clientHeight + 1 && el.scrollWidth <= el.clientWidth + 1"
                            ), ("Remote JSON clipped", lang, width)
                            assert spec["type"] == "http" and spec["url"] == url.rstrip("/") + "/mcp"
                        else:
                            assert "--config" in spec["args"]
                        photo(page, output, "mcp-" + mode, lang, width, "#mcpModal",
                              ["#mcpTitle", "#copyConfig", "#copyStatus"])
                    loc("#mcpModal [data-close]").click()
                    loc("#attachBtn").click()
                    details = loc("#toolForm details")
                    if not details.evaluate("el=>el.open"):
                        details.locator("summary").click()
                    for key in ("ports", "hosts", "mounts", "devices"):
                        field = loc(f'[name="extra_{key}"]')
                        assert field.get_attribute("placeholder"), key
                    field.evaluate("el=>el.scrollIntoView({block:'end'})")
                    photo(page, output, "environment", lang, width, "#toolModal",
                          ["#toolTitle", "#toolCancel", "#toolForm button.primary", '[name="extra_devices"]'])
                    loc("#toolCancel").click()
                    expect(loc("#toolModal")).to_be_hidden()
                    for selector in ("#startRunBtn", "#compose button.primary", "#judgeBtn"):
                        expect(loc(selector)).to_be_disabled()
                    expect(loc("#noteBtn")).to_be_enabled()
                    if lang == "vi":
                        expect(loc("#boardPane")).not_to_contain_text("Workspace is online")
                    expect(loc("#notice")).to_be_hidden(timeout=8000)
                    loc("#operatorToken").evaluate("el=>el.scrollIntoView({block:'center'})")
                    expect(loc("#operatorToken")).to_be_in_viewport(ratio=1)
                    page.screenshot(path=output / f"bearer-field-{lang}-{width}.png", animations="disabled")
                    loc("#newBtn").click()
                    expect(loc("#projectToken")).to_be_visible()
                    expect(loc("#projectToken")).to_have_attribute("type", "password")
                    page.screenshot(path=output / f"new-remote-{lang}-{width}.png", animations="disabled")
                    expect(loc("#projectForm button.primary")).to_be_in_viewport(ratio=1)
                    loc("#cancelBtn").click()
                    print("DIALOGS_OK", lang, width, flush=True)
            for value, expected in (("invalid", 401), (token, 200)):
                print("Checking status",expected, flush=True)
                loc("#operatorToken").fill(value)
                with page.expect_response("**/api/operator/check") as check:
                    loc("#checkOperator").click()
                assert check.value.status == expected
                expect(loc("#operatorStatus")).to_have_text("Verified" if expected == 200 else "Invalid token")
            loc("#operatorToken").clear()
            print("Server import", flush=True)
            src = root / "incoming"
            src.mkdir()
            (src / "result.txt").write_text("from server")
            loc("#newBtn").click()
            loc("#title").fill("Import server")
            loc("#projectSource").fill(str(src))
            loc("#projectToken").fill(token)
            with page.expect_response("**/api/new-project") as result:
                loc("#projectForm button.primary").click()
            assert result.value.ok and token not in result.value.request.post_data
            assert (ws / "result.txt").read_text() == "from server"
            expect(loc("#projectModal")).to_be_hidden()
            expect(loc("#projectToken")).to_have_value("")
            print("ZIP upload", flush=True)
            data = io.BytesIO()
            with zipfile.ZipFile(data, "w") as archive:
                archive.writestr("archive/test.txt", b"from zip")
            loc("#newBtn").click()
            loc("#zipPicker").set_input_files(dict(name="archive.zip", mimeType="application/zip", buffer=data.getvalue()))
            loc("#title").fill("Archive")
            with page.expect_response("**/api/new-project-upload") as result:
                loc("#projectForm button.primary").click()
            assert result.value.ok and (ws / "test.txt").read_bytes() == b"from zip"
            assert not errors, errors
            print("BEARER_OK 401 200 SERVER_IMPORT_OK ZIP_UPLOAD_OK", flush=True)
        finally:
            page.close()


def running_switch(browser, output):
    with live_fixture("127.0.0.1") as (url, ws):
        root = ws.parent
        target = root / "runs" / "Status_page"
        target.mkdir()
        (target / "saved.txt").write_text("saved")
        page = browser.new_page()
        loc = page.locator
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        hold = ws / ".hold-build"
        try:
            page.goto(url)
            loc("#humanInput").fill("Check both peers")
            hold.touch()
            with page.expect_response("**/api/inject") as submit:
                loc("#compose button.primary").click()
            assert submit.value.json()["engine_started"]
            page.wait_for_function("latest.running")
            for lang in ("vi", "en"):
                loc("#" + lang).click()
                page.wait_for_function("document.getElementById('runSelect').dataset.archives.startsWith(document.documentElement.lang)")
                loc("#runSelect").select_option("Status_page")
                expect(loc("#switchTarget")).to_contain_text("đã lưu" if lang=="vi" else "archived")
                expect(loc("#stopSwitch")).to_have_text("Dừng, lưu và đổi tại đây" if lang=="vi" else "Stop, Archive & Switch Here")
                for width, height in SIZES:
                    page.set_viewport_size(dict(width=width, height=height))
                    photo(page, output, "switch-running", lang, width, "#switchModal",
                          ["#switchRunning", "#stopSwitch", "#cancelSwitch", "#spawnSeparate"])
                if lang == "vi":
                    loc("#cancelSwitch").click()
                    expect(loc("#runSelect")).to_have_value("")
            with page.expect_response("**/api/switch", timeout=45000) as result:
                loc("#stopSwitch").click()
                import time
                deadline = time.monotonic() + 8
                while not (root / "ops" / "PAUSE_FOUNDRY").exists():
                    assert time.monotonic() < deadline
                    page.wait_for_timeout(50)
                hold.unlink()
            body = result.value.json()
            assert body.get("stopped_active_run") and body["activated"] == "Status_page", body
            assert (ws / "saved.txt").read_text() == "saved"
            old = Path(body["previous_saved_to"])
            assert (old / "Alpha.txt").read_text() == "Alpha" and (old / "Beta.txt").read_text() == "Beta"
            assert not errors, errors
            print("STOP_SWITCH_OK archived=Alpha,Beta restored=Status_page", flush=True)
        finally:
            hold.unlink(missing_ok=True)
            page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("screenshots"))
    parser.add_argument("--only", choices=("dialogs", "switch"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, HOME=tmp, USERPROFILE=tmp):
        with sync_playwright() as pw, pw.chromium.launch(executable_path=shutil.which("google-chrome") or shutil.which("chromium")) as browser:
            if args.only != "dialogs":
                running_switch(browser, args.output)
            if args.only != "switch":
                dialogs(browser, Path(tmp), args.output)

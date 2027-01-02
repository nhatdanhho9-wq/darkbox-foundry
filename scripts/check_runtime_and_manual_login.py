"""Real Chromium verification for #runtimePanel (Docker/Judge toggles) and manual POSIX+PowerShell login drawers."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import tempfile
import tomllib
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

import darkbox_foundry.accounts as accounts_mod
from scripts.capture_council_gaps import capture, config_fixture
from scripts.check_hud_layout import serve


def _assert_no_modal_overflow(page, label: str) -> None:
    metrics = page.evaluate("""() => {
        const modal = document.querySelector('#accountsModal');
        const body = document.querySelector('#accountsModal .acc-body');
        const box = document.querySelector('#codexDeviceBox');
        const panel = document.querySelector('#runtimePanel');
        const commands = modal.querySelectorAll('.device-cmd-block .acc-cmd, .device-cmd-block code');
        return {
            docOverflow: document.documentElement.scrollWidth - window.innerWidth,
            modalOverflow: modal ? modal.scrollWidth - modal.clientWidth : 0,
            bodyOverflow: body ? body.scrollWidth - body.clientWidth : 0,
            boxOverflow: (box && !box.hidden) ? box.scrollWidth - box.clientWidth : 0,
            panelOverflow: panel ? panel.scrollWidth - panel.clientWidth : 0,
            commandOverflow: Math.max(0, ...Array.from(commands, el =>
                Math.max(el.scrollHeight - el.clientHeight, el.scrollWidth - el.clientWidth))),
        };
    }""")
    bad = {k: v for k, v in metrics.items() if v > 1}
    if bad:
        raise AssertionError(f"Clipped content in {label}: {bad}")


def check_runtime_and_claude(page, url: str, config: dict, output: Path) -> None:
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    loc = page.locator

    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(url, wait_until="domcontentloaded")
    loc("#vi").click()
    expect(loc("html")).to_have_attribute("lang", "vi")

    loc("#accountsBtn").click()
    expect(loc("#accountsModal")).to_be_visible()
    expect(loc("#accountsModeBadge")).to_have_text("Cấu hình thật")

    # 1. Expand #runtimePanel and verify VI labels + live toggle persistence.
    panel = loc("#runtimePanel")
    expect(panel).to_be_visible()
    expect(loc("#runtimeSummary")).to_have_text("Giám khảo: Máy chủ · Docker OAuth: Tắt")
    expect(loc('[data-vendor="opencode"] select[data-slot-assign] option[value="judge_primary"]')).to_be_disabled()

    panel.locator("summary").click()
    expect(loc("#judgeBackendSel")).to_be_visible()
    expect(loc("#dockerCloudChk")).to_be_visible()
    expect(panel).to_contain_text("Chế độ Giám khảo vùng 2")
    expect(panel).to_contain_text("Cho phép CLI đám mây đăng nhập OAuth trong Docker")
    expect(panel).to_contain_text("Mặc định Docker chạy cách ly ngoại tuyến")
    expect(panel).to_contain_text("Áp dụng và lưu ngay vào foundry.toml")

    with page.expect_response("**/api/settings/runtime") as r1:
        loc("#judgeBackendSel").select_option("docker")
    d1 = r1.value.json()
    assert r1.value.status == 200 and d1.get("saved_to_disk") is True, d1

    with page.expect_response("**/api/settings/runtime") as r2:
        loc("#dockerCloudChk").check()
    d2 = r2.value.json()
    assert r2.value.status == 200 and d2.get("saved_to_disk") is True, d2

    expect(loc("#runtimeSummary")).to_have_text("Giám khảo: Docker · Docker OAuth: Bật")
    expect(loc("#dockerCloudChk")).to_be_checked()
    bg_img = loc("#dockerCloudChk").evaluate("el => getComputedStyle(el).backgroundImage")
    assert "data:image/svg+xml" in bg_img, f"Checked OAuth box must draw an explicit SVG checkmark: {bg_img}"
    expect(loc("#accountsBanner")).to_contain_text("Đã lưu cấu hình chạy vào foundry.toml.")
    expect(loc('[data-vendor="opencode"] select[data-slot-assign] option[value="judge_primary"]')).to_be_enabled()

    parsed = tomllib.loads(Path(config["config_path"]).read_text(encoding="utf-8"))
    assert parsed["foundry"]["judge_backend"] == "docker", parsed
    assert parsed["foundry"]["docker_network"] == "bridge", parsed
    assert parsed["foundry"]["allow_oauth_egress"] is True, parsed

    for w, h in ((1440, 900), (390, 844)):
        page.set_viewport_size({"width": w, "height": h})
        if w == 1440:
            loc("#accountsBanner").evaluate("el => el.scrollIntoView({block:'start', behavior:'instant'})")
            expect(loc("#accountsBanner")).to_be_in_viewport(ratio=1)
        else:
            panel.evaluate("el => el.scrollIntoView({block:'start', behavior:'instant'})")
        expect(loc("#judgeBackendSel")).to_be_in_viewport(ratio=1)
        expect(loc("#dockerCloudChk")).to_be_in_viewport(ratio=1)
        _assert_no_modal_overflow(page, f"runtime-panel-{w}")
        capture(page, output, f"runtime-panel-vi-{w}.png")
    print("runtime-panel 1440 + 390 OK", flush=True)

    # Reload and verify runtime settings survive reload.
    page.set_viewport_size({"width": 1440, "height": 900})
    page.reload(wait_until="domcontentloaded")
    loc("#vi").click()
    loc("#accountsBtn").click()
    expect(loc("#runtimeSummary")).to_have_text("Giám khảo: Docker · Docker OAuth: Bật")
    expect(loc("#dockerCloudChk")).to_be_checked()
    bg_img = loc("#dockerCloudChk").evaluate("el => getComputedStyle(el).backgroundImage")
    assert "data:image/svg+xml" in bg_img, f"Checked OAuth box must draw an explicit SVG checkmark: {bg_img}"

    # 2. Open Claude manual login drawer and verify both POSIX + PowerShell commands in VI.
    claude_card = loc('[data-vendor="claude"]')
    claude_card.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
    claude_card.locator("[data-manual-slot]").first.click()
    box = claude_card.locator("#codexDeviceBox")
    expect(box).to_be_visible()
    expect(box).to_contain_text("Đăng nhập Claude qua terminal")
    expect(box).to_contain_text("macOS / Linux (bash/zsh):")
    expect(box).to_contain_text("Windows (PowerShell):")
    expect(box).not_to_contain_text("is not installed on PATH")
    expect(box).not_to_contain_text("Run this command in your host terminal")

    posix_cmd = box.locator(".acc-cmd code").nth(0).inner_text()
    ps_cmd = box.locator(".acc-cmd code").nth(1).inner_text()
    assert posix_cmd == 'CLAUDE_CONFIG_DIR="$HOME/.darkbox-profiles/claude-main/.claude" HOME="$HOME/.darkbox-profiles/claude-main" claude auth login', posix_cmd
    assert "$env:USERPROFILE\\.darkbox-profiles\\claude-main" in ps_cmd, ps_cmd
    assert "$env:CLAUDE_CONFIG_DIR" in ps_cmd and "finally {" in ps_cmd and "$env:CLAUDE_CONFIG_DIR=$occ" in ps_cmd, ps_cmd
    expect(box).to_contain_text("không có mã thiết bị")
    expect(loc("#copyManualCmdBtn")).to_have_text("Sao chép")
    expect(loc("#copyManualPsBtn")).to_have_text("Sao chép")

    for w, h in ((1440, 900), (390, 844)):
        page.set_viewport_size({"width": w, "height": h})
        box.evaluate("el => el.scrollIntoView({block:'start', behavior:'instant'})")
        expect(box.locator(".device-box-head")).to_be_in_viewport(ratio=1)
        expect(loc("#copyManualPsBtn")).to_be_in_viewport(ratio=1)
        for command in box.locator(".acc-cmd").all():
            expect(command).to_be_in_viewport(ratio=1)
            assert not command.evaluate("el => el.scrollHeight > el.clientHeight + 1"), f"Clipped manual command in claude-{w}"
        _assert_no_modal_overflow(page, f"manual-login-claude-{w}")
        capture(page, output, f"manual-login-claude-vi-{w}.png")
    print("manual-login-claude 1440 + 390 OK", flush=True)

    loc("#closeDeviceBoxBtn").click()
    expect(loc("#codexDeviceBox")).to_be_hidden()
    assert not errors, errors


def check_grok_manual_powershell(page, url: str, output: Path) -> None:
    """With grok absent from PATH, verify manual drawer emits GROK_HOME=\"$p\\.grok\" + finally restore."""
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    loc = page.locator

    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(url, wait_until="domcontentloaded")
    loc("#vi").click()
    expect(loc("html")).to_have_attribute("lang", "vi")
    loc("#accountsBtn").click()

    grok_card = loc('[data-vendor="grok"]')
    grok_card.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
    grok_card.locator("[data-manual-slot]").first.click()
    box = grok_card.locator("#codexDeviceBox")
    expect(box).to_be_visible()
    expect(box).to_contain_text("Đăng nhập Grok qua terminal")
    expect(box).to_contain_text("Chưa cài CLI grok trong PATH")
    expect(box.locator("p code")).to_have_text("grok")
    expect(box).not_to_contain_text("`")
    expect(box).not_to_contain_text("is not installed on PATH")
    expect(box).not_to_contain_text("Install Grok CLI from xAI")

    posix_cmd = box.locator(".acc-cmd code").nth(0).inner_text()
    ps_cmd = box.locator(".acc-cmd code").nth(1).inner_text()
    assert 'GROK_HOME="$HOME/.darkbox-profiles/grok-main/.grok"' in posix_cmd, posix_cmd
    assert '$env:GROK_HOME="$p\\.grok"' in ps_cmd, ps_cmd
    assert "$env:GROK_HOME=$p;" not in ps_cmd, ps_cmd
    assert "finally { $env:HOME=$oh; $env:USERPROFILE=$ou; $env:GROK_HOME=$og }" in ps_cmd, ps_cmd

    for w, h in ((1440, 900), (390, 844)):
        page.set_viewport_size({"width": w, "height": h})
        box.evaluate("el => el.scrollIntoView({block:'start', behavior:'instant'})")
        expect(box.locator(".device-box-head")).to_be_in_viewport(ratio=1)
        expect(loc("#copyManualPsBtn")).to_be_in_viewport(ratio=1)
        for command in box.locator(".acc-cmd").all():
            expect(command).to_be_in_viewport(ratio=1)
            assert not command.evaluate("el => el.scrollHeight > el.clientHeight + 1"), f"Clipped manual command in grok-{w}"
        _assert_no_modal_overflow(page, f"manual-login-grok-{w}")
        capture(page, output, f"manual-login-grok-vi-{w}.png")
    print("manual-login-grok 1440 + 390 OK", flush=True)
    assert not errors, errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("screenshots"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium") or "/opt/google/chrome/chrome")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="foundry-runtime-manual-") as tmp:
        env = {"HOME": tmp, "USERPROFILE": tmp, "CODEX_HOME": "", "FOUNDRY_AGY_QUOTA_FILE": "", "FOUNDRY_GROK_QUOTA_FILE": ""}
        with patch.dict(os.environ, env, clear=False):
            with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
                cfg1 = config_fixture(Path(tmp) / "runtime")
                with serve("127.0.0.1", cfg1) as url:
                    page = browser.new_page(viewport={"width": 1440, "height": 900})
                    try:
                        check_runtime_and_claude(page, url, cfg1, args.output)
                    finally:
                        page.close()

                grok_home = Path(tmp) / "grok-manual"
                cfg2 = config_fixture(grok_home)
                # doctor.run_doctor receives this callable. A module-level
                # shutil.which patch does not replace the default argument.
                cfg2["device_manager"] = accounts_mod.DeviceLoginManager(
                    home_dir=cfg2["home_dir"], profiles_root=cfg2["profiles_root"], which_fn=lambda _cmd: None,
                )
                with patch.dict(os.environ, {"HOME": str(grok_home), "USERPROFILE": str(grok_home)}, clear=False):
                    with serve("127.0.0.1", cfg2) as url:
                        page = browser.new_page(viewport={"width": 1440, "height": 900})
                        try:
                            check_grok_manual_powershell(page, url, args.output)
                        finally:
                            page.close()
    print("RUNTIME_AND_MANUAL_LOGIN_OK 6 shots errors=[]", flush=True)


if __name__ == "__main__":
    main()

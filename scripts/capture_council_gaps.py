"""Capture demo and config-backed flows the 6-shot layout pack does not show.

Runs a disposable ``foundry demo`` on an ephemeral port and writes the PNGs
listed in ``REQUIRED_SHOTS`` under ``docs/assets/council-gaps/`` so ``evidence/``
keeps only the 6 primary Zone 2 screenshots. No vendor CLI is called.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.workspace import init_workspace

REQUIRED_SHOTS = (
    "demo-vi-1440.png",
    "demo-vi-390.png",
    "demo-simulate-vi.png",
    "demo-running-vi.png",
    "demo-paused-vi.png",
    "demo-plan-sent-vi.png",
    "new-project-vi-1440.png",
    "new-project-vi-390.png",
    "new-project-foot-vi-390.png",
    "accounts-live-vi-1440.png",
    "accounts-backup-vi-1440.png",
    "accounts-backup-vi-390.png",
    "accounts-claude-vi-390.png",
    "accounts-grok-vi-390.png",
    "accounts-opencode-vi-390.png",
    "demo-advisor-vi.png",
    "preview-pulse-vi.png",
    "mcp-modal-vi-1440.png",
    "mcp-modal-vi-390.png",
    "switch-modal-vi-1440.png",
    "switch-modal-vi-390.png",
    "attach-tool-vi-1440.png",
    "attach-tool-vi-390.png",
    "capabilities-vi-1440.png",
    "accounts-opencode-vi.png",
    "accounts-foot-vi-390.png",
)


def capture(page, output: Path, name: str) -> None:
    emails = page.locator(".slot-email").all_text_contents()
    if any(email and not email.endswith("@example.com") for email in emails):
        raise AssertionError(f"Account outside the isolated fixture in {name}")
    overflow = page.evaluate("document.documentElement.scrollWidth - innerWidth")
    if overflow:
        raise AssertionError(f"Overflow {overflow}px in {name}")
    data = page.screenshot(type="png", animations="disabled")
    if len(data) < 8000 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssertionError(f"Shot {name} is not a real PNG")
    (output / name).write_bytes(data)


def monitor(page, errors: list[str]) -> None:
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(f"{msg.location} {msg.text}") if msg.type == "error" else None)


def check(page, url: str, output: Path) -> None:
    from playwright.sync_api import expect

    errors = []
    monitor(page, errors)
    loc = page.locator

    def shot(name: str) -> None:
        capture(page, output, name)

    page.set_viewport_size({"width": 1440, "height": 900})
    response = page.goto(url)
    if response is None or response.status != 200:
        raise AssertionError(f"HUD HTTP {None if response is None else response.status}")
    expect(loc("#foundryName")).to_have_text("Pulse Monitor")
    loc("#vi").click()
    expect(loc("html")).to_have_attribute("lang", "vi")
    expect(loc("#boardPane")).to_contain_text("Cả ba giám khảo đều đồng ý phê duyệt mẫu này.")
    expect(loc("#preview")).to_be_visible()
    expect(loc("#preview")).to_have_attribute("href", "/demo/pulse")
    expect(loc("#simulateLive")).to_be_visible()
    expect(loc("#simulateLive")).to_have_text("Mô phỏng hoạt động")
    expect(loc("#accountPill")).to_have_text("Chỉ mô phỏng")
    expect(loc("#pauseBtn")).to_be_disabled()
    shot("demo-vi-1440.png")

    page.set_viewport_size({"width": 390, "height": 844})
    page.keyboard.press("Control+Home")
    expect(loc("#simulateLive")).to_be_visible()
    expect(loc("#preview")).to_be_visible()
    shot("demo-vi-390.png")

    page.set_viewport_size({"width": 1440, "height": 900})
    loc("#simulateLive").click()
    expect(loc("#simulateLive")).to_have_attribute("aria-pressed", "true")
    expect(loc("#simulateLive")).to_have_text("Dừng mô phỏng · Hạn mức mẫu")
    expect(loc("#agents .gauge").first).to_be_visible()
    expect(loc(".advisor-card .identity")).to_have_text("Cố vấn mô phỏng")
    shot("demo-simulate-vi.png")
    loc("#simulateLive").click()
    expect(loc("#simulateLive")).to_have_attribute("aria-pressed", "false")

    with page.context.expect_event("response", lambda r: r.url == url.rstrip("/") + "/demo/pulse") as opened:
        with page.expect_popup() as popup:
            loc("#preview").click()
    pulse = popup.value
    monitor(pulse, errors)
    pulse.set_viewport_size({"width": 1440, "height": 900})
    if opened.value.status != 200:
        raise AssertionError("Open Live App target did not return HTTP 200")
    expect(pulse.locator("body")).to_contain_text("Pulse Monitor")
    expect(pulse.locator("body")).to_contain_text("75%")
    expect(pulse.locator("section .vi")).to_be_visible()
    expect(pulse.locator("section .en")).to_be_hidden()
    expect(pulse.locator('link[rel="icon"]')).to_have_attribute("href", re.compile("^data:image/"))
    capture(pulse, output, "preview-pulse-vi.png")
    pulse.close()

    loc("#question").click()
    page.keyboard.insert_text("Tiếp theo nên kiểm tra gì?")
    loc("#askBtn").click()
    expect(loc("#answer")).to_contain_text("Tiếp theo:", timeout=10000)
    expect(loc("#answer")).not_to_contain_text(re.compile(r"IDLE|PASS|All three judges"))
    expect(loc("#plan")).to_be_visible()
    loc("#plan").scroll_into_view_if_needed()
    expect(loc("#plan")).to_be_in_viewport(ratio=1)
    shot("demo-advisor-vi.png")
    loc("#plan").click()
    expect(loc("#boardPane")).to_contain_text(loc("#answer").inner_text(), timeout=10000)
    expect(loc("#plan")).to_be_hidden()
    loc("#boardPane").get_by_text("Tiếp theo:", exact=False).last.scroll_into_view_if_needed()
    expect(loc("#notice")).to_be_hidden(timeout=7000)
    shot("demo-plan-sent-vi.png")

    loc("#extraRounds").select_option("2")
    loc("#humanInput").click()
    page.keyboard.insert_text("Kiểm tra trường hợp chưa có dữ liệu và chuyển hướng")
    loc("#compose button[type=submit]").click()
    expect(loc("#statusPill")).to_have_text("Đang chạy", timeout=8000)
    page.evaluate("window.scrollTo(0,0)")
    expect(loc("#statusPill")).to_be_in_viewport()
    expect(loc("#pauseBtn")).to_have_class(re_class("is-live"))
    expect(loc("#pauseBtn")).to_be_in_viewport()
    expect(loc("#notice")).to_be_visible()
    if loc("#notice").evaluate("""notice => {
        const toast = notice.getBoundingClientRect();
        return ['statusPill', 'pauseBtn'].some(id => {
            const rect = document.getElementById(id).getBoundingClientRect();
            return rect.left < toast.right && rect.right > toast.left &&
                   rect.top < toast.bottom && rect.bottom > toast.top;
        });
    }"""):
        raise AssertionError("The start notification covers the run controls")
    expect(loc("#pipeline .active")).to_be_visible()
    shot("demo-running-vi.png")
    loc("#pauseBtn").click()
    expect(loc("#statusPill")).to_have_text("Đã tạm dừng")
    expect(loc("#pauseBtn")).to_have_text("Tiếp tục")
    expect(loc("#pauseBtn")).to_be_enabled()
    shot("demo-paused-vi.png")
    loc("#pauseBtn").click()
    expect(loc("#statusPill")).to_have_text("Đang chạy")
    expect(loc("#statusPill")).to_have_text("Đang nghỉ", timeout=30000)
    expect(loc("#boardPane")).to_contain_text("Đã nhận vòng mô phỏng.", timeout=10000)
    verdict = loc("#boardPane .msg").first
    votes_vi = "3/3 phiếu hợp lệ, 3 đồng ý, cần ít nhất 2"
    expect(verdict).to_contain_text(votes_vi)
    expect(verdict).not_to_contain_text(re.compile(r"valid votes|approved|Council:|required|PASS=|Layer1="))
    loc("#en").click()
    expect(verdict).to_contain_text("3/3 valid votes, 3 approved, 2 required")
    loc("#vi").click()
    expect(verdict).to_contain_text(votes_vi)

    loc("#mcpBtn").click()
    expect(loc("#mcpModal")).to_be_visible()
    expect(loc("#mcpTitle")).to_have_text("Kết nối AI (MCP)")
    expect(loc("#copyConfig")).to_have_text("Sao chép cấu hình MCP")
    expect(loc("#mcpCode")).to_contain_text("foundry.toml")
    loc("#copyConfig").click()
    expect(loc("#copyStatus")).to_have_text("Đã sao chép")
    shot("mcp-modal-vi-1440.png")
    page.set_viewport_size({"width": 390, "height": 844})
    shot("mcp-modal-vi-390.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    loc("#mcpModal [data-close]").click()
    expect(loc("#mcpModal")).to_be_hidden()

    loc("#attachBtn").click()
    expect(loc("#toolModal")).to_be_visible()
    expect(loc("#toolTitle")).to_contain_text("Gắn công cụ")
    shot("attach-tool-vi-1440.png")
    page.set_viewport_size({"width": 390, "height": 844})
    shot("attach-tool-vi-390.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    loc("#toolModal [data-close]").click()
    expect(loc("#toolModal")).to_be_hidden()

    loc("#capabilities").scroll_into_view_if_needed()
    expect(loc("#toolsBox")).to_contain_text("Python")
    expect(loc("#capabilities h2")).to_contain_text("Khả năng")
    expect(loc("#toolsBox")).to_contain_text("Chạy kiểm thử độ khả dụng")
    expect(loc("#toolsBox")).to_contain_text("Theo dõi thay đổi trong dự án")
    expect(verdict).to_be_in_viewport(ratio=1)
    expect(loc("#notice")).to_be_hidden(timeout=7000)
    shot("capabilities-vi-1440.png")

    saved = loc("#runSelect option[value]:not([value=''])")
    expect(saved.first).to_be_attached()
    loc("#runSelect").select_option(saved.first.get_attribute("value") or "")
    expect(loc("#switchModal")).to_be_visible()
    expect(loc("#switchTitle")).to_have_text("Đổi dự án")
    expect(loc("#spawnSeparate")).to_be_visible()
    shot("switch-modal-vi-1440.png")
    page.set_viewport_size({"width": 390, "height": 844})
    shot("switch-modal-vi-390.png")
    page.set_viewport_size({"width": 1440, "height": 900})
    loc("#cancelSwitch").click()
    expect(loc("#switchModal")).to_be_hidden()

    loc("#accountsBtn").click()
    expect(loc("#accountsModal")).to_be_visible()
    expect(loc("#accountsModeBadge")).to_have_text("Mô phỏng · không ghi tệp")
    expect(loc("#saveAccountsBtn")).to_have_text("Xem thử")
    expect(loc("#profileStatus")).to_have_text(re.compile(r"^Mô phỏng · \d+/\d+ hồ sơ được chọn đã đăng nhập$"))
    expect(loc("#accountsModal")).not_to_contain_text("Demo ·")
    card = loc('[data-vendor="opencode"]')
    card.scroll_into_view_if_needed()
    expect(card.locator('option[value="judge_primary"]')).to_be_disabled()
    expect(card.locator('option[value="judge_backup"]')).to_be_disabled()
    shot("accounts-opencode-vi.png")
    page.set_viewport_size({"width": 390, "height": 844})
    card.evaluate("el => el.scrollIntoView({block:'end', behavior:'instant'})")
    expect(card.locator("[data-slot-assign]").first).to_be_in_viewport(ratio=1)
    expect(loc("#profileStatus")).to_be_visible()
    expect(loc("#accountsSummary")).to_be_visible()
    shot("accounts-foot-vi-390.png")
    loc("#closeAccountsBtn").click()

    if errors:
        raise AssertionError(errors)


def config_fixture(root: Path) -> dict:
    """Exercise the local account editor without using vendor credentials."""
    from scripts.check_hud_layout import write_quota

    ws = root / "work"
    init_workspace(ws, root / "runs", root / "arsenal", run_title="Account Lab", agent_count=2)
    profiles = root / ".darkbox-profiles"
    pool = []
    for name, hours, week in (("builder", 72, 88), ("reserve", 90, 95)):
        profile = profiles / name
        auth = profile / ".gemini" / "oauth_creds.json"
        auth.parent.mkdir(parents=True)
        auth.write_text(json.dumps({"email": f"{name}@example.com"}), encoding="utf-8")
        write_quota(profile, hours, week)
        pool.append(str(profile))
    config = root / "foundry.toml"
    config.write_text('[foundry]\nname = "Account Lab"\nbackend = "local"\n', encoding="utf-8")
    return dict(workspace_dir=ws, runs_archive_dir=root / "runs", arsenal_dir=root / "arsenal",
                ops_room_dir=root / "ops", home_dir=root, profiles_root=profiles,
                backend="local", config_path=config, name="Account Lab",
                builders=[AgentSpec("Builder", "agy", profile_dirs=pool),
                          AgentSpec("Codex", "codex", str(profiles / "codex-main"))], judges=[])


def check_config(page, url: str, output: Path) -> None:
    from playwright.sync_api import expect

    errors = []
    monitor(page, errors)
    loc = page.locator
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(url)
    loc("#vi").click()
    expect(loc("html")).to_have_attribute("lang", "vi")
    loc("#newBtn").click()
    expect(loc("#projectModal")).to_be_visible()
    expect(loc("#startImmediately")).not_to_be_checked()
    for width, height in ((1440, 900), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        for control in ("#pickFolderBtn", "#pickZipBtn", "#projectSource"):
            expect(loc(control)).to_be_enabled()
            expect(loc(control)).to_be_in_viewport(ratio=1)
        capture(page, output, f"new-project-vi-{width}.png")
    dialog = loc("#projectModal")
    cancel = loc("#cancelBtn")
    create = loc("#projectForm button.primary")
    dialog.hover()
    page.mouse.wheel(0, 844)
    for button, label in ((cancel, "Hủy"), (create, "Tạo dự án")):
        expect(button).to_have_text(label)
        expect(button).to_be_enabled()
        expect(button).to_be_in_viewport(ratio=1)
        button.click(trial=True)
    capture(page, output, "new-project-foot-vi-390.png")
    create.click()
    expect(loc("#title")).to_be_focused()
    expect(loc("#title:invalid")).to_be_visible()
    expect(dialog).to_be_visible()
    cancel.click()
    expect(dialog).to_be_hidden()
    expect(loc("#foundryName")).to_have_text("Account Lab")
    loc("#newBtn").click()
    loc("#title").click()
    page.keyboard.type("Mobile project")
    expect(loc("#startImmediately")).not_to_be_checked()
    with page.expect_response(lambda r: r.url.endswith("/api/new-project")) as submitted:
        create.click()
    if not submitted.value.ok or submitted.value.json().get("engine_started") is not False:
        raise AssertionError(f"Expected a saved, idle project (HTTP {submitted.value.status})")
    expect(dialog).to_be_hidden()
    expect(loc("#foundryName")).to_have_text("Mobile project")
    page.reload()
    expect(loc("#foundryName")).to_have_text("Mobile project")
    page.set_viewport_size({"width": 1440, "height": 900})
    loc("#accountsBtn").click()
    expect(loc("#accountsModeBadge")).to_have_text("Cấu hình thật")
    expect(loc("#saveAccountsBtn")).to_have_text("Lưu vai trò vào foundry.toml")
    expect(loc("[data-device-slot]").first).to_have_text("Đăng nhập thiết bị")
    expect(loc("[data-device-slot]").first).to_be_in_viewport(ratio=1)
    expect(loc("#accountsBanner")).to_contain_text("Chưa chọn giám khảo")
    expect(loc("#accountsQuotaAlert")).to_contain_text("Đăng nhập vào hồ sơ đã chọn")
    expect(loc("#accountsQuotaAlert")).not_to_contain_text("Tạm rút")
    capture(page, output, "accounts-live-vi-1440.png")
    backup_sel = loc('[data-vendor="agy"] select[data-kind="builder_backup"]')
    expect(backup_sel).to_have_attribute("title", "Dự bị cho builder")
    for width, height in ((1440, 900), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        backup_sel.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
        expect(backup_sel).to_be_in_viewport(ratio=1)
        expect(loc("#saveAccountsBtn")).to_be_in_viewport(ratio=1)
        if width == 390:
            backup = backup_sel.locator("xpath=ancestor::div[contains(@class,'slot-row')]")
            email = backup.locator(".slot-email")
            expect(email).to_be_in_viewport(ratio=1)
            if email.evaluate("el => el.getClientRects().length") != 1:
                raise AssertionError("Mobile backup email split across lines")
            if backup.locator(".slot-actions").evaluate("el => el.clientHeight > 40"):
                raise AssertionError("Mobile backup controls split across rows")
        capture(page, output, f"accounts-backup-vi-{width}.png")
    for vendor in ("claude", "grok", "opencode"):
        card = loc(f'[data-vendor="{vendor}"]')
        card.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
        expect(card.locator(".acc-name")).to_be_in_viewport(ratio=1)
        expect(card.locator("[data-slot-assign]").first).to_be_in_viewport(ratio=1)
        expect(loc("#saveAccountsBtn")).to_be_in_viewport(ratio=1)
        capture(page, output, f"accounts-{vendor}-vi-390.png")
    with page.expect_response(lambda r: r.url.endswith("/api/accounts/save")) as saved:
        loc("#saveAccountsBtn").click()
    if not saved.value.ok or not saved.value.json().get("saved_to_disk"):
        raise AssertionError(f"Live role save failed (HTTP {saved.value.status})")
    expect(loc("#accountsModal")).to_be_hidden()
    page.reload()
    loc("#accountsBtn").click()
    expect(pair).to_contain_text("Dự bị cho builder")
    loc("#closeAccountsBtn").click()
    if errors:
        raise AssertionError(errors)


def re_class(token: str):
    return re.compile(rf"(?:^|\s){token}(?:\s|$)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--output", type=Path, default=Path("docs/assets/council-gaps"))
    parser.add_argument("--browser", default="/opt/google/chrome/chrome")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, HOME=folder, USERPROFILE=folder, CODEX_HOME="",
            FOUNDRY_AGY_QUOTA_FILE="", FOUNDRY_GROK_QUOTA_FILE="",
            FOUNDRY_DEMO_TURN_DELAY="1.5"):
        from playwright.sync_api import sync_playwright
        from scripts.check_hud_layout import serve

        root = Path(folder)
        staged = root / "captures"
        staged.mkdir()
        with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
            print("Chromium", browser.version)
            for trial, options in ((check, prepare_demo(root / "demo")),
                                   (check_config, config_fixture(root / "local"))):
                with serve(args.host, options) as url:
                    page = browser.new_page()
                    try:
                        trial(page, url, staged)
                    finally:
                        page.close()
        actual = {path.name for path in staged.glob("*.png")}
        if actual != set(REQUIRED_SHOTS):
            raise AssertionError(f"Unexpected or missing shots: {actual ^ set(REQUIRED_SHOTS)}")
        for name in REQUIRED_SHOTS:
            temporary = args.output / f".{name}.tmp"
            temporary.write_bytes((staged / name).read_bytes())
            temporary.replace(args.output / name)
    print("COUNCIL_GAP_OK", len(REQUIRED_SHOTS), "shots", "errors=[]")


if __name__ == "__main__":
    main()

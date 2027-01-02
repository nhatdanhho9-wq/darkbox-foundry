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
    expect(loc("#statusPill")).to_have_text("Đã tạm dừng", timeout=10000)
    expect(loc("#pauseBtn")).to_have_text("Tiếp tục")
    expect(loc("#pauseBtn")).to_be_enabled()
    if loc("#notice").is_visible():
        page.keyboard.press("Escape")
    shot("demo-paused-vi.png")
    loc("#pauseBtn").click()
    expect(loc("#statusPill")).to_have_text("Đang chạy", timeout=10000)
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
    expect(loc("#mcpCode")).to_contain_text("--demo")
    loc("#copyConfig").click()
    expect(loc("#copyStatus")).to_have_text("Đã sao chép")
    shot("mcp-modal-vi-1440.png")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(loc("#copyConfig")).to_be_in_viewport(ratio=1)
    expect(loc("#copyStatus")).to_be_in_viewport(ratio=1)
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
    login = loc('[data-vendor="codex"] .slot-login').first
    expect(login).to_have_text("Đăng nhập")
    expect(login).to_be_in_viewport(ratio=1)
    expect(loc('[data-vendor="agy"] [data-clone-slot]').first).to_have_text("Nhân bản")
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
    expect(backup_sel).to_have_attribute("title", "Dự bị cho builder")
    loc("#closeAccountsBtn").click()
    if errors:
        raise AssertionError(errors)


def re_class(token: str):
    return re.compile(rf"(?:^|\s){token}(?:\s|$)")


FLOW_SIZES = ((1440, 900), (390, 844), (1920, 1080))
FLOW_NAMES = ("github-login", "action-needed", "upload-folder", "upload-zip",
              "project-change", "roles-queued", "council-brief", "separate-open")


def flow_shots(page, output, language, name, focus, *controls):
    from playwright.sync_api import expect

    for width, height in FLOW_SIZES:
        page.set_viewport_size(dict(width=width, height=height))
        page.locator(focus).evaluate("el=>el.scrollIntoView({block:'center',behavior:'instant'})")
        for selector in (focus, *controls):
            item = page.locator(selector)
            expect(item).to_be_in_viewport(ratio=1)
            assert item.evaluate("""e => {
                const r=e.getBoundingClientRect();
                return e.scrollWidth<=e.clientWidth+1 &&
                    e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
            }"""), (name, language, width, selector)
        if name == "github-login":
            meta = page.locator("#gitMeta").inner_text()
            assert ("Kho từ xa: chưa có" if language == "vi" else "Remote: none") in meta, meta
            assert page.locator("#gitDeviceBox").evaluate("""box => {
                const heading = box.querySelector('.device-box-head b');
                const range = document.createRange();
                range.selectNodeContents(heading);
                const code = box.querySelector('.device-code strong').getBoundingClientRect();
                const copy = box.querySelector('#copyGhCodeBtn').getBoundingClientRect();
                return range.getClientRects().length === 1 && code.right < copy.left &&
                    Math.abs(code.top + code.height / 2 - copy.top - copy.height / 2) < 1;
            }"""), ("GitHub login layout", language, width)
        capture(page, output, f"{name}-{language}-{width}.png")
    print("FLOW_OK", language, name, flush=True)


def check_imports(page, root, language, output):
    """Exercise both native pickers and an old draft after the second tab imports."""
    import zipfile
    from playwright.sync_api import expect
    from scripts.check_hud_layout import serve

    options = config_fixture(root)
    options.update(builders=[], judges=[], ui_language=language, name="Pulse")
    workspace = options["workspace_dir"]
    folder = root / "Atlas"
    folder.mkdir()
    (folder / "atlas.py").write_text("name = 'Atlas'\n")
    (folder / ".env").write_text("private test data")
    data = root / "Orbit.zip"
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("Orbit/orbit.py", "name = 'Orbit'\n")

    # Feed a clearly fictitious code through the real device-output parser.
    # The offline process never authenticates or contacts a provider.
    gh = root / "gh"
    gh.write_text("""#!/bin/sh
[ "$1 $2" = "auth login" ] || exit 1
echo "https://github.com/login/device DEMO-ONLY"
exec sleep 60
""")
    gh.chmod(0o700)
    loc = page.locator
    with patch.dict(os.environ, PATH=str(root) + os.pathsep + os.environ["PATH"],
                    GIT_CONFIG_NOSYSTEM="1"), serve("127.0.0.1", options) as url:
        assert page.goto(url).ok
        expect(loc("html")).to_have_attribute("lang", language)
        expect(loc("#actionList")).not_to_be_empty()
        flow_shots(page, output, language, "action-needed", "#actions", "#actionList")
        loc("#gitBtn").click()
        with page.expect_response("**/api/git/login") as login:
            loc("#gitHubLoginBtn").click()
        assert login.value.ok and login.value.json()["session"]["status"] == "awaiting_auth"
        expect(loc("#gitDeviceBox strong")).to_have_text("DEMO-ONLY")
        expect(loc("#gitDeviceBox a")).to_have_attribute("href", "https://github.com/login/device")
        flow_shots(page, output, language, "github-login", "#gitDeviceBox", "#copyGhCodeBtn")
        page.keyboard.press("Escape")
        expect(loc("#gitModal")).to_be_hidden()
        page.set_viewport_size(dict(width=1440, height=900))
        peer = page.context.new_page()
        try:
            for tab, kind, path, file in ((page, "Folder", folder, "atlas.py"), (peer, "Zip", data, "orbit.py")):
                if tab == peer:
                    old_epoch = page.evaluate("latest.project_epoch")
                    loc("#humanInput").fill("Kiểm tra Atlas" if language == "vi" else "Review Atlas")
                    assert peer.goto(url).ok
                tab.bring_to_front()
                tab.locator("#newBtn").click()
                with tab.expect_file_chooser() as chooser:
                    tab.locator(f"#pick{kind}Btn").click()
                chooser.value.set_files(path)
                expect(tab.locator("#uploadLabel")).to_contain_text(path.name)
                expect(tab.locator("#startImmediately")).not_to_be_checked()
                flow_shots(tab, output, language, "upload-" + kind.lower(), "#uploadPicked",
                           "#projectForm button.primary")
                with tab.expect_response("**/api/new-project-upload") as response:
                    tab.locator("#projectForm button.primary").click()
                assert response.value.ok and response.value.json()["imported"]
                expect(tab.locator("#projectModal")).to_be_hidden()
                assert (workspace / file).read_text() == f"name = '{path.stem}'\n"
                assert not (workspace / ".env").exists()
        finally:
            peer.close()
        expect(loc("#foundryName")).to_have_text("Orbit")
        expect(loc("#draftWarning")).to_be_visible()
        assert page.evaluate("latest.builders.length === 0 && latest.judges.length === 0")
        for selector in ("#startRunBtn", "#compose button.primary", "#judgeBtn"):
            expect(loc(selector)).to_be_disabled()
            expect(loc(selector)).to_have_css("background-image", "none")
        expect(loc("#noteBtn")).to_be_enabled()
        flow_shots(page, output, language, "project-change", "#compose", "#draftWarning", "#noteBtn",
                   "#compose button.primary")
        # An old draft must fail even though the note button stays usable.
        stale = page.request.post(url.rstrip("/") + "/api/inject",
                                  data=dict(message="Old Atlas", project_epoch=old_epoch, auto_run=False))
        assert stale.status == 409 and stale.json()["error"] == "PROJECT_CHANGED"
        loc("#humanInput").clear()
        loc("#humanInput").fill("Orbit v2")
        with page.expect_response("**/api/inject") as sent:
            loc("#noteBtn").click()
        assert sent.value.ok and not sent.value.json()["engine_started"]
        board = (workspace / "BOARD.md").read_text()
        assert "Orbit v2" in board and "Old Atlas" not in board
        page.close()


def check_queue(page, root, language, output):
    import threading
    import tomllib
    from playwright.sync_api import expect
    from scripts.check_hud_layout import serve

    options = config_fixture(root)
    running = threading.Event()
    running.set()
    options.update(ui_language=language, external_running=running)
    config = options["config_path"]
    before = config.read_bytes()
    loc = page.locator
    with serve("127.0.0.1", options) as url:
        assert page.goto(url).ok
        page.wait_for_function("latest.running")
        loc("#accountsBtn").click()
        reserve = loc('[data-vendor="agy"] select[data-kind="builder_backup"]')
        reserve.select_option("builder_primary")
        with page.expect_response("**/api/accounts/save") as saved:
            loc("#saveAccountsBtn").click()
        assert saved.value.ok and saved.value.json()["queued"]
        assert not saved.value.json()["saved_to_disk"] and config.read_bytes() == before
        expect(loc("#accountsModal")).to_be_hidden()
        expect(loc("#rolesNotice")).to_contain_text("xếp hàng" if language == "vi" else "queued")
        flow_shots(page, output, language, "roles-queued", "#rolesNotice")
        running.clear()
        page.wait_for_function("!latest.running && !latest.pending_roles_save")
        expect(loc("#rolesNotice")).to_be_hidden()
        assert len(tomllib.loads(config.read_text())["builders"]) == 3
        page.close()


def check_brief_and_box(page, root, language, output):
    from playwright.sync_api import expect
    from scripts.check_hud_layout import serve

    options = prepare_demo(root)
    options.update(ui_language=language, report_language=language)
    loc = page.locator
    with serve("127.0.0.1", options) as url:
        assert page.goto(url).ok
        expect(loc("#foundryName")).to_have_text("Pulse Monitor")
        with page.expect_response("**/api/advisor/brief") as brief:
            loc("#briefBtn").click()
        answer = brief.value.json()["reply"]
        assert brief.value.ok and ("Trạng thái" if language == "vi" else "Status") in answer
        expect(loc("#answer")).to_have_text(answer)
        flow_shots(page, output, language, "council-brief", "#pilot", "#briefBtn", "#plan", "#planRun")
        loc("#runSelect").select_option("Status_page")
        with page.expect_response("**/api/switch") as switch:
            loc("#spawnSeparate").click()
        result = switch.value.json()
        assert switch.value.ok and result.get("isolated"), result
        try:
            link = loc("#separateLink")
            expect(link).to_have_attribute("href", result["url"])
            flow_shots(page, output, language, "separate-open", "#separateLink")
            with page.expect_popup() as child:
                link.click()
            expect(child.value.locator("#foundryName")).to_be_visible()
            assert child.value.url.rstrip("/") == result["url"].rstrip("/")
            child.value.close()
            expect(loc("#foundryName")).to_have_text("Pulse Monitor")
        finally:
            stopped = page.request.post(url.rstrip("/") + "/api/separate-boxes/stop", data={"port": result["port"]})
            assert stopped.ok and stopped.json()["ok"]
        page.close()


def capture_flows(browser, root, output):
    staged = root / "flows"
    staged.mkdir()
    for lang in ("en", "vi"):
        for trial in (check_imports, check_queue, check_brief_and_box):
            errors = []
            with browser.new_context() as context:
                context.on("page", lambda page: monitor(page, errors))
                context.set_default_timeout(10000)
                trial(context.new_page(), root / lang / trial.__name__, lang, staged)
            assert not errors, errors
    expected = {f"{name}-{lang}-{w}.png" for name in FLOW_NAMES
                for lang in ("en", "vi") for w, _ in FLOW_SIZES}
    assert {p.name for p in staged.iterdir()} == expected
    output.mkdir(parents=True, exist_ok=True)
    for name in sorted(expected):
        temporary = output / f".{name}.tmp"
        temporary.write_bytes((staged / name).read_bytes())
        temporary.replace(output / name)
    print("TRIAL_FLOWS_OK", len(expected), "shots errors=[]")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--output", type=Path, default=Path("docs/assets/council-gaps"))
    parser.add_argument("--browser", default="/opt/google/chrome/chrome")
    parser.add_argument("--flows", action="store_true", help="Capture the bilingual interaction gallery only")
    args = parser.parse_args()
    if args.flows and args.output == Path("docs/assets/council-gaps"):
        args.output = Path("screenshots")
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, HOME=folder, USERPROFILE=folder, CODEX_HOME="",
            FOUNDRY_AGY_QUOTA_FILE="", FOUNDRY_GROK_QUOTA_FILE="",
            FOUNDRY_DEMO_TURN_DELAY="2.5"):
        from playwright.sync_api import sync_playwright
        from scripts.check_hud_layout import serve

        root = Path(folder)
        staged = root / "captures"
        staged.mkdir()
        with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser, args=["--window-size=1440,900"]) as browser:
            print("Chromium", browser.version)
            if args.flows:
                capture_flows(browser, root, args.output)
                return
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

"""Exercise live HUD layout and quota polling on disposable profiles.

Run from the checkout with python3 -m scripts.check_hud_layout --output evidence
and optionally --host on a trusted LAN interface. No vendor CLI calls are needed.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from darkbox_foundry.accounts import DeviceLoginManager
from darkbox_foundry.adapters import AgentSpec, ExecResult, run_with_failover
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.hud_address import hud_url
from darkbox_foundry.live import Pipeline
from darkbox_foundry.web import create_hud_server


def write_quota(profile, hours, week):
    now = int(time.time())
    tmp = profile / "quota.tmp"
    tmp.write_text(json.dumps(dict(h5_pct=hours, week_pct=week,
                                   h5_reset=now + 8600, week_reset=now + 28720)), encoding="utf-8")
    tmp.replace(profile / "quota_live.json")


def add_pulse_gallery(browser, config):
    """Use actual Pulse Monitor viewports in the product gallery."""
    page = browser.new_page()
    try:
        page.goto((Path(__file__).resolve().parents[1] / "darkbox_foundry/pulse.html").as_uri())
        expect(page.locator("main")).to_contain_text("75%")
        for width in (360, 390, 414, 480, 640, 720, 768, 820, 1024, 1280, 1440):
            page.set_viewport_size(dict(width=width, height=900))
            page.locator("main").screenshot(path=config["workspace_dir"] / f"pulse-{width}.png")
    finally:
        page.close()


def fixture(root):
    config = prepare_demo(root)
    profiles = root / ".darkbox-profiles"

    def profile(name, vendor, hours, week):
        path = profiles / name
        auth = path / (".gemini/oauth_creds.json" if vendor == "agy" else ".grok/auth.json")
        auth.parent.mkdir(parents=True)
        auth.write_text(json.dumps({"email": name + "@example.com"}), encoding="utf-8")
        write_quota(path, hours, week)
        return str(path)

    builders, judges = [], []
    backup = profile("reserve", "agy", 84, 79)
    for i, vendor in enumerate(("agy", "grok", "agy"), 1):
        builder = profile(f"agent-{i:02}", vendor, 97 - 12 * i, 29 + 8 * i)
        judge = profile(f"judge-{i:02}", vendor, 44 + 10 * i, 93 - 11 * i)
        pool = [builder, backup] if i == 3 else [builder]
        builders.append(AgentSpec(f"Agent-{i:02}", vendor, profile_dirs=pool, model="Demo"))
        judges.append(AgentSpec(f"Judge-{i:02}", vendor, judge, model="Demo"))
    advisor = dict(adapter="grok", profile_dir=profile("advisor", "grok", 72, 91), model="Demo")
    # The disposable tour uses vendor names. Match its author headings and votes
    # to this numbered roster, leaving every original message intact.
    board = config["workspace_dir"] / "BOARD.md"
    messages = board.read_text(encoding="utf-8")
    for author, builder in zip(config["builders"], builders, strict=True):
        messages = messages.replace(f"### {author.id}\n", f"### {builder.id}\n")
    # Historical failures exercise counters that are absent from the passing tour.
    history = (
        "## [HOST GATE VERDICT — Round 000]\n"
        "PASS=False | Score=0.0/100 | mode=fast\n"
        'Layer1={"secret_hygiene_clean": true, "secret_hits": [], "verify_cmd_pass": false}\n'
        "Council skipped (layer1_failed)\n\n"
        "## [HOST GATE VERDICT — Round 001]\n"
        "PASS=False | Score=87.4/100 | mode=council\n"
        "Council: 1/3 valid votes, 0 approved, 2 required\n"
        "Blockers: [Judge-01] JUDGE_RATE_LIMITED\n\n"
    )
    first_group = messages.index("## [")
    board.write_text(messages[:first_group] + history + messages[first_group:], encoding="utf-8")
    sample = config["ops_room_dir"] / "verdicts" / "verdict_000_sample.json"
    verdict = json.loads(sample.read_text(encoding="utf-8"))
    for vote, judge in zip(verdict["layer2"]["judges"], judges, strict=True):
        vote.update(judge=judge.id, adapter=judge.adapter, model=judge.model)
    sample.write_text(json.dumps(verdict, indent=2), encoding="utf-8")

    cfg_file = root / "foundry.toml"
    cfg_file.write_text('[foundry]\nname = "Pulse Monitor"\nbackend = "local"\njudge_backend = "host"\n', encoding="utf-8")
    # Keep vendor binaries out of the local fixture so its manual drawer is deterministic.
    device_manager = DeviceLoginManager(home_dir=root, profiles_root=profiles, which_fn=lambda _: None)
    config.update(backend="local", home_dir=root, profiles_root=profiles, device_manager=device_manager,
                  config_path=cfg_file, builders=builders, judges=judges, advisor=advisor)
    # Old round results stay on disk. Live quota must win after a reset.
    previous = Pipeline(config["ops_room_dir"])
    previous.agent(builders[-1], "builders", "benched")
    previous.agent(judges[0], "judges", "cooling")
    return config, Path(builders[-1].profile_dir), Path(backup)


def check_gallery(page):
    gallery = page.locator("#galleryBox")
    images = gallery.locator("img")
    expect(images).to_have_count(12)
    lang = page.locator("html").get_attribute("lang") or "en"
    expected_badge = "12 ảnh · cuộn xem thêm" if lang == "vi" else "12 shots · scroll"
    expect(page.locator("#shotCount")).to_have_text(expected_badge)
    expect(page.locator("#shots")).to_have_class(re.compile(r"\bhas-scroll\b"))
    bounds = gallery.evaluate("""async box => {
        const images = [...box.querySelectorAll('img')];
        await Promise.all(images.map(image => image.decode()));
        const height = id => document.getElementById(id).getBoundingClientRect().height;
        return {width: innerWidth, pilot: height('pilot'), shots: height('shots'),
                gallery: height('galleryBox'), content: box.scrollHeight,
                overflow: box.scrollWidth - box.clientWidth,
                loaded: new Set(images.filter(i => i.naturalWidth > 0).map(i => i.currentSrc)).size};
    }""")
    print("Gallery", bounds)
    if (bounds["loaded"] != 12 or bounds["gallery"] > 175 or bounds["overflow"]
            or bounds["content"] <= bounds["gallery"] or bounds["pilot"] > 260 or bounds["shots"] > 320):
        raise AssertionError(bounds)
    expect(gallery).to_have_css("overflow-y", "auto")


def measure(page, count):
    expect(page.locator("#agents > .role-card")).to_have_count(count)
    metrics = page.evaluate("""() => {
        const rect = selector => document.querySelector(selector).getBoundingClientRect();
        const roster = rect('#agents'), last = rect('#agents > :last-child');
        const notice = rect('#quotaNotice');
        return {width: innerWidth, overflow: document.documentElement.scrollWidth - innerWidth,
                left: roster.left, right: innerWidth - roster.right,
                gap: roster.right - last.right, rows: new Set(Array.from(
                  document.querySelectorAll('#agents > *'), el => el.offsetTop)).size,
                noticeAbove: !notice.height || (notice.bottom <= roster.top &&
                  roster.top - notice.bottom <= 24 && document.querySelector('#quotaNotice + #agents') !== null),
                panels: [rect('#pilot').width, rect('#shots').width,
                         rect('.grid > .stack').width, rect('#review').width]};
    }""")
    print(count, "cards", metrics)
    if metrics["overflow"] or not metrics["noticeAbove"]:
        raise AssertionError(metrics)
    if metrics["width"] >= 1440:
        for selector in ("#noteBtn", "#orderBtn"):
            button = page.locator(selector)
            expect(button).to_be_visible()
            expect(button).not_to_have_css("border-top-color", "rgba(0, 0, 0, 0)")
            expect(button).not_to_have_css("border-top-width", "0px")
        if (max(metrics["left"], metrics["right"]) > 30 or abs(metrics["gap"]) > 1
                or metrics["rows"] != 1 or min(metrics["panels"]) < .35 * metrics["width"]):
            raise AssertionError(metrics)


def expect_row_login(row, page_loc, command=""):
    """Sign-in is the row action. The shell command stays hidden until manual login opens."""
    expect(row.locator("[data-copy-slot-cmd]")).to_have_count(0)
    manual = row.locator("[data-manual-slot]")
    if manual.count():
        if command:
            expect(manual).to_have_attribute("title", re.compile(re.escape(command)))
        manual.click()
        code = page_loc("#codexDeviceBox .acc-cmd code").first
        expect(code).to_be_visible()
        if command:
            expect(code).to_contain_text(command)
        expect(page_loc("#copyManualCmdBtn")).to_be_visible()
        expect(page_loc("#copyManualPsBtn")).to_be_visible()
        expect(page_loc("#codexDeviceBox .acc-cmd code").nth(1)).to_contain_text("USERPROFILE")
        page_loc("#closeDeviceBoxBtn").click()
        expect(page_loc("#codexDeviceBox")).to_be_hidden()
        return
    expect(row.locator("[data-device-slot]")).to_have_text(
        re.compile(r"^(?:Sign in|Re-login|Đăng nhập|Đăng nhập lại)$")
    )
    expect(row.locator(".acc-cmd")).to_have_count(0)


def check_project_placeholders(page):
    fields = page.locator("#projectSource, #projectVerify")
    expect(fields).to_have_count(2)
    clipped = fields.evaluate_all("""fields => {
        const ctx = document.createElement('canvas').getContext('2d');
        return fields.filter(field => {
            const style = getComputedStyle(field);
            const text = getComputedStyle(field, '::placeholder');
            ctx.font = text.fontWeight + ' ' + text.fontSize + ' ' + text.fontFamily;
            const width = field.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
            return ctx.measureText(field.placeholder).width > width;
        }).map(field => field.id);
    }""")
    if clipped:
        raise AssertionError(f"Clipped project placeholders at {page.viewport_size}: {clipped}")


def check(page, url, primary, backup):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    loc = page.locator
    notice, toggle = loc("#quotaNotice"), loc("#toggleBenched")
    agent = loc("#agents > .role-card").filter(has_text="Agent-03")

    page.set_viewport_size({"width": 1920, "height": 1080})
    response = page.goto(url)
    print("HTTP", response.status, "non-loopback", response.server_addr()["ipAddress"] not in ("127.0.0.1", "::1"))
    expect(agent).to_be_visible()
    expect(notice).to_be_hidden()
    expect(loc("html")).to_have_attribute("lang", "en")
    expect(loc("#en")).to_have_attribute("aria-pressed", "true")
    expect(loc("#reports")).to_have_value("en")
    expect(loc("#pauseBtn")).to_be_disabled()
    expect(loc("#pilotLabel")).to_have_text("Grok · Demo · Read-only")
    expect(loc("#boardPane .msg").first).to_contain_text("All three judges approved the sample.")
    expect(loc("#galleryBox img").first).to_be_visible()
    expect(loc("#boardPane .msg b").filter(has_text=re.compile("^Agent-"))).to_have_text(
        loc(".builder-card .role-top b").all_text_contents()[::-1])
    expect(loc("#councilBox .judge b")).to_have_text(loc(".judge-card .role-top b").all_text_contents())
    expect(loc("#review")).not_to_contain_text("Agent-03")
    measure(page, 7)
    check_gallery(page)
    page.set_viewport_size({"width": 390, "height": 844})
    loc("#newBtn").click()
    check_project_placeholders(page)
    loc("#cancelBtn").click()
    loc("#vi").click()
    expect(loc("html")).to_have_attribute("lang", "vi")
    expect(loc("#reports")).to_have_value("vi")
    expect(loc("#pauseBtn")).to_be_disabled()
    expect(loc("#pauseBtn")).to_have_text("Tạm dừng")
    expect(loc("#pilotLabel")).to_have_text("Grok · Mẫu · Chỉ đọc")
    expect(loc("#pilotLabel")).not_to_contain_text("Demo")
    expect(loc("#boardPane .msg").first).to_contain_text("Cả ba giám khảo đều đồng ý phê duyệt mẫu này.")
    expect(loc("#boardPane .msg").first).not_to_contain_text("All three judges")
    loc("#historyBtn").click()
    board = loc("#boardPane")
    expect(board).to_contain_text("Không đạt · Điểm 87.4/100 · Hội đồng")
    expect(board).to_contain_text("1/3 phiếu hợp lệ, 0 đồng ý, cần ít nhất 2")
    expect(board).to_contain_text("Vướng mắc: [Judge-01] JUDGE_RATE_LIMITED")
    expect(board).to_contain_text("Lệnh kiểm thử: không đạt")
    expect(board).to_contain_text("Bỏ qua hội đồng · Kiểm tra tầng 1 không đạt")
    loc("#historyBtn").click()
    page.keyboard.press("Control+Home")
    expect(loc("#councilBox .judge .sub").first).to_have_text("Xử lý được trường hợp chưa có mẫu.")
    expect(loc("#startRunBtn")).to_have_text("Bắt đầu chạy")
    expect(loc("#backendPill")).not_to_have_text("local")
    for w, h in ((390, 844), (1440, 900), (2560, 1440), (1920, 1080)):
        page.set_viewport_size({"width": w, "height": h})
        measure(page, 7)
        if w >= 1440:
            check_gallery(page)
        expect(loc("#humanInput")).to_be_in_viewport(ratio=1)
        if w == 390:
            loc("#newBtn").click()
            check_project_placeholders(page)
            loc("#cancelBtn").click()

    gallery = loc("#galleryBox")
    gallery.hover()
    page.mouse.wheel(0, 1500)
    expect(gallery.locator("a").last).to_be_in_viewport(ratio=1)
    with page.expect_popup() as original:
        gallery.locator("a").last.click()
    expect(original.value.locator("img")).to_be_visible()
    original.value.close()
    page.bring_to_front()
    gallery.locator("a").first.focus()
    expect(gallery.locator("a").first).to_be_in_viewport(ratio=1)
    page.keyboard.press("Control+Home")

    # Telemetry changes on disk. Only the normal /api/live poll updates the page.
    write_quota(primary, 71, 0)
    expect(agent.locator(".gauge.critical")).to_be_visible()
    expect(notice).to_be_hidden()
    write_quota(backup, 0, 80)
    expect(loc("#quotaCount")).to_contain_text("Đang tạm rút 1 tài khoản:")
    expect(notice).to_contain_text("Hết 7 ngày")
    expect(notice).not_to_contain_text(re.compile(r"\b(?:quota|5h|7d)\b", re.I))
    expect(notice).to_contain_text("Dự bị cũng hết hạn mức 5 giờ")
    expect(notice).to_contain_text("agent-03@example.com")
    expect(loc("#agents .gauge").first).to_contain_text("5 giờ")
    expect(loc("#agents .gauge time[data-kind=reset]").first).to_have_text(re.compile(r"\d+g \d{2}p"))
    expect(toggle).to_have_text("Hiện thẻ tạm rút")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(agent).to_have_count(0)
    timer = notice.locator("time")
    expect(timer).to_have_text(re.compile(r"\d+:\d{2}:\d{2}"))
    expect(timer).not_to_have_text(timer.inner_text(), timeout=3500)
    measure(page, 6)
    expect(notice).to_be_in_viewport(ratio=1)
    notice.locator('[data-open="accountsBtn"]').click()
    expect(loc("#accountsModalTitle")).to_have_text("Tài khoản & Vai trò")
    expect(loc("#accountsModeBadge")).to_have_text("Cấu hình thật")
    expect(loc("#accountsQuotaAlert")).to_contain_text("Hết 7 ngày", timeout=12000)
    expect(loc("#accountsQuotaAlert")).not_to_contain_text(re.compile(r"\b(?:5h|7d|\d+h\d+m)\b"))
    expect(loc('[data-vendor="agy"] .acc-top .sub')).to_contain_text("2 xây dựng + 1 dự bị · 2 giám khảo")
    expect(loc('[data-vendor="agy"] select[data-kind="builder_backup"]')).to_have_attribute("title", "Dự bị cho agent-03")
    expect_row_login(
        loc('[data-vendor="agy"] .slot-row').filter(has_text="agent-01"),
        loc,
        'HOME="$HOME/.darkbox-profiles/agent-01" agy login --no-browser',
    )
    expect(loc('[data-vendor="codex"] [data-import-one]')).to_contain_text("Nhập từ $HOME vào")
    expect(loc('[data-vendor="codex"] [data-import-one]')).to_contain_text("codex-main")
    expect(loc("#accountsModal")).not_to_contain_text("chính ·")
    expect(loc("#profileStatus")).not_to_contain_text("Demo ·")
    loc("#closeAccountsBtn").click()
    loc("#newBtn").click()
    expect(loc("#projectModal")).to_be_visible()
    expect(loc("#projectModal")).to_contain_text("máy chủ")
    expect(loc("#projectModal")).not_to_contain_text(re.compile(r"\bservers?\b", re.I))
    expect(loc("#pickFolderBtn")).to_be_visible()
    expect(loc("#pickZipBtn")).to_be_visible()
    expect(loc("#startImmediately")).not_to_be_checked()
    check_project_placeholders(page)
    loc("#title").click()
    page.keyboard.type("Pulse Monitor")
    expect(loc("#title")).to_have_value("Pulse Monitor")
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "sample.txt").write_text("sample", encoding="utf-8")
        with page.expect_file_chooser() as picker:
            loc("#pickFolderBtn").click()
        picker.value.set_files(folder)
        expect(loc("#uploadLabel")).to_contain_text("1 tệp")
        expect(loc("#clearUploadBtn")).to_have_accessible_name("Bỏ chọn")
        loc("#clearUploadBtn").click()
        expect(loc("#uploadPicked")).to_be_hidden()
        expect(loc("#title")).to_have_value("Pulse Monitor")
    loc("#cancelBtn").click()
    # The folder picker can restore focus below the header. Keep the before
    # and after captures at the same scroll position for direct comparison.
    page.keyboard.press("Control+Home")
    for w, h in ((1920, 1080), (2560, 1440), (1440, 900), (390, 844)):
        page.set_viewport_size({"width": w, "height": h})
        measure(page, 6)
        if w == 390:
            page.evaluate("window.scrollTo(0, 0)")
            expect(loc("header")).to_be_in_viewport(ratio=1)
            expect(notice).to_be_in_viewport(ratio=1)
            expect(loc("#agents > .role-card").first).to_be_in_viewport()
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        expect(toggle).to_have_text("Ẩn thẻ tạm rút")
        expect(agent).to_be_visible()
        if w == 1920:
            page.wait_for_event("requestfinished", predicate=lambda request: request.url.endswith("/api/live"))
            expect(toggle).to_be_focused()
            expect(agent.locator(".gauge.critical")).to_be_visible()
            expect(loc("header")).to_be_in_viewport(ratio=1)
            expect(notice).to_be_in_viewport(ratio=1)
            expect(agent).to_be_in_viewport(ratio=1)
        measure(page, 7)
        toggle.press("Enter")
        expect(agent).to_have_count(0)
        expect(toggle).to_have_text("Hiện thẻ tạm rút")
    loc("#en").click()
    expect(loc("#pilotLabel")).to_have_text("Grok · Demo · Read-only")
    expect(loc("#shotCount")).to_have_text("12 shots · scroll")
    expect(loc("#boardPane .msg").first).to_contain_text("All three judges approved the sample.")
    expect(loc("#councilBox .judge .sub").first).to_have_text("Handles an empty sample window.")
    expect(toggle).to_have_text("Show benched cards")
    expect(loc("#quotaCount")).to_contain_text("1 account temporarily benched:")
    expect(notice).to_contain_text("7d exhausted")
    expect(notice).to_contain_text("Backup also out of 5h quota")
    write_quota(primary, 0, 64)
    expect(notice).to_contain_text("5h exhausted")
    write_quota(primary, 82, 64)
    expect(notice).to_be_hidden()
    expect(agent).to_be_visible()
    measure(page, 7)
    if errors:
        raise AssertionError(errors)
    print("HUD layout, backup, auto-hide, controls and automatic recovery OK, errors=[]")


def check_demo_evidence(page, url, output, builder):
    """Capture the tour and its account editor from the same disposable server."""
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    loc = page.locator

    def capture(name):
        emails = loc(".slot-email").all_text_contents()
        if any(not email.endswith("@example.com") for email in emails):
            raise AssertionError("Account outside the isolated fixture")
        if page.evaluate("document.documentElement.scrollWidth - innerWidth"):
            raise AssertionError(f"Overflow in {name}")
        if errors:
            raise AssertionError(errors)
        if output:
            page.screenshot(path=output / (name + ".png"), animations="disabled")

    def check_header(vi, visible_cards=7):
        expect(loc("#foundryName")).to_have_text("Pulse Monitor")
        expect(loc("#accountPill")).to_have_text("Chỉ mô phỏng" if vi else "Demo only")
        expect(loc("#statusPill")).to_have_text("Đang nghỉ" if vi else "HUD idle")
        expect(loc("#pauseBtn")).to_be_disabled()
        expect(loc("#agents .gauge")).to_have_count(2 * visible_cards)
        expect(loc("#quickTeam")).to_have_text(f"{visible_cards - 1}/6")
        expect(loc("#agents")).not_to_contain_text("N/A")
        expect(loc(".builder-card .gauge").first).to_contain_text("Còn lại" if vi else "Remaining")
        expect(loc("#preview")).to_have_attribute("href", "/demo/pulse")
        for control, label in (("#preview", "Mở ứng dụng" if vi else "Open Live App"),
                               ("#simulateLive", "Mô phỏng hoạt động" if vi else "Simulate Live")):
            expect(loc(control)).to_have_text(label)
            expect(loc(control)).to_be_in_viewport(ratio=1)

    page.set_viewport_size({"width": 1920, "height": 1080})
    response = page.goto(url)
    assert response.ok
    check_header(False)
    measure(page, 7)
    check_gallery(page)
    capture("widescreen-1920x1080-en")
    loc("#vi").click()
    expect(loc("html")).to_have_attribute("lang", "vi")
    check_header(True)
    check_gallery(page)
    capture("widescreen-1920x1080-12shots-vi")

    # Compare actual rendered identities and both percentages, including judges.
    cards = {}
    for card in loc(".builder-card, .judge-card").all():
        email = card.locator(".slot-email").inner_text()
        limits = re.findall(r"\d+%", card.locator(".gauges").inner_text())
        if len(limits) != 2 or email in cards:
            raise AssertionError((email, limits))
        cards[email] = f"5 giờ {limits[0]} · 7 ngày {limits[1]}"
    assert len(cards) == 6
    expect(loc("#unbound")).to_be_visible()
    page.set_viewport_size({"width": 1440, "height": 900})
    loc("#accountsBtn").click()
    expect(loc("#accountsModeBadge")).to_have_text("Mô phỏng · không ghi tệp")
    expect(loc('[data-vendor="codex"] .acc-top .sub')).to_contain_text("1 xây dựng · 1 giám khảo")
    expect(loc("#accountsModal")).not_to_contain_text("1 chính")
    expect(loc("#accountsGuide")).to_contain_text("menu vai trò")
    expect(loc("#copilotNoneRadio")).to_be_disabled()
    expect(loc("#accountsSummary")).not_to_contain_text("Cố vấn: Không có")
    expect(loc('[data-vendor="codex"] [data-import-one]')).to_contain_text("Nhập từ $HOME vào ~/.darkbox-profiles/codex-main")
    for vendor in ("codex", "grok", "agy", "opencode"):
        card = loc(f'[data-vendor="{vendor}"]')
        expect(card.locator("[data-device-slot]").first).to_be_visible()
        expect(card.locator(".acc-cmd code")).to_have_count(0)
    expect(loc("[data-clone-slot]").first).to_have_text("Nhân bản")
    for width, height in ((1440, 900), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        expect(loc("#profileStatus")).to_have_text("Mô phỏng · 6/6 hồ sơ được chọn đã đăng nhập")
        expect(loc("#profileStatus")).to_be_in_viewport(ratio=1)
        expect(loc("#accountsModal")).not_to_contain_text("Demo ·")
        for email, limits in cards.items():
            row = loc("#accountsList .slot-row").filter(has_text=email)
            expect(row.locator(".slot-q")).to_have_text(limits)
        if loc("#accountsModal .acc-body").evaluate("e => e.scrollWidth > e.clientWidth") or errors:
            raise AssertionError((width, errors))
        if width == 1440:
            expect(loc('[data-vendor="agy"] [data-import-one]')).to_be_in_viewport(ratio=1)
            capture("accounts-modal-vi")
    loc("#closeAccountsBtn").click()

    # Exercise the real failover path against one simulated provider refusal.
    # Stay in demo mode and let ordinary /api/live polling publish the cooldown.
    page.set_viewport_size({"width": 1920, "height": 1080})
    page.keyboard.press("Control+Home")
    def rate_limited(*args, **kwargs):
        return ExecResult(False, 1, "", "Rate limit reached", 0, True, [])

    result = run_with_failover(rate_limited, builder, "", Path(builder.profile_dir).parent)
    assert result.rate_limited and builder.slots()["active_slot"] == 0
    notice, toggle = loc("#quotaNotice"), loc("#toggleBenched")
    expect(notice).to_contain_text("grok-1@example.com")
    expect(loc("#quotaCount")).to_have_text("Đang tạm rút 1 tài khoản:")
    expect(notice.locator("time")).to_be_visible()
    expect(toggle).to_have_text("Hiện thẻ tạm rút")
    expect(toggle).to_be_in_viewport(ratio=1)
    check_header(True, visible_cards=6)
    measure(page, 6)
    capture("quota-autohide-vi")
    toggle.click()
    expect(toggle).to_have_text("Ẩn thẻ tạm rút")
    expect(loc(".builder-card").filter(has_text=builder.id)).to_be_in_viewport(ratio=1)
    measure(page, 7)
    capture("quota-revealed-vi")
    toggle.click()
    page.set_viewport_size({"width": 390, "height": 844})
    page.keyboard.press("Control+Home")
    expect(notice).to_be_in_viewport(ratio=1)
    expect(loc("header")).to_be_in_viewport(ratio=1)
    check_header(True, visible_cards=6)
    measure(page, 6)
    capture("mobile-390x844")
    # A real re-run generates a multiline verdict, unlike the initial sample.
    # A matching operator note must still be shown verbatim in both languages.
    votes = "Council: 3/3 valid votes, 3 approved, 2 required"
    loc("#humanInput").click()
    page.keyboard.type(votes)
    loc("#noteBtn").click()
    messages = loc("#boardPane .msg p")
    expect(messages.first).to_have_text(votes)
    expect(loc("#boardPane .msg b").first).to_have_text("Người điều hành")
    loc("#judgeBtn").click()
    expect(loc("#boardPane .round-title").first).to_contain_text("Chỉ chấm lại", timeout=15000)
    expect(messages.first).to_contain_text("3/3 phiếu hợp lệ, 3 đồng ý, cần ít nhất 2")
    expect(messages.first).to_contain_text("Tầng 1")
    expect(messages.first).not_to_contain_text(re.compile(r"PASS=|Score=|mode=|Layer1=|valid votes|approved|required"))
    expect(messages.nth(1)).to_have_text(votes)
    loc("#en").click()
    expect(messages.first).to_contain_text(votes)
    expect(messages.first).to_contain_text("Layer1=")
    expect(loc("#boardPane .msg b").nth(1)).to_have_text("Operator")
    loc("#vi").click()
    expect(messages.first).to_contain_text("3/3 phiếu hợp lệ")
    expect(messages.nth(1)).to_have_text(votes)
    loc("#question").click()
    page.keyboard.insert_text("Kết quả thế nào?")
    loc("#askBtn").click()
    expect(loc("#answer")).to_contain_text("3/3 phiếu hợp lệ, 3 đồng ý, cần ít nhất 2")
    expect(loc("#answer")).not_to_contain_text("valid votes")
    if errors or page.evaluate("document.documentElement.scrollWidth - innerWidth"):
        raise AssertionError(("Mobile verdict", errors))
    print("One demo, six profiles, matching EN/VI sample quotas, cooldown and verdict controls OK, errors=[]")


@contextmanager
def serve(host, config):
    with create_hud_server(host=host, port=0, **config) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield hud_url(host, server.server_port)
        finally:
            server.shutdown()
            worker.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--browser", help="Optional local Chromium executable")
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        for stale in ("desktop-1440x900.png", "widescreen-1920x1080-vi.png", "new-project-modal-vi.png"):
            (args.output / stale).unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, HOME=folder, USERPROFILE=folder, CODEX_HOME="",
            FOUNDRY_AGY_QUOTA_FILE="", FOUNDRY_GROK_QUOTA_FILE=""):
        config, primary, backup = fixture(Path(folder))
        with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
            print("Chromium", browser.version)
            add_pulse_gallery(browser, config)
            with serve(args.host, config) as url:
                check(browser.new_page(), url, primary, backup)
            tour = prepare_demo(Path(folder) / "tour")
            add_pulse_gallery(browser, tour)
            with serve(args.host, tour) as url:
                check_demo_evidence(browser.new_page(), url, args.output, tour["builders"][-1])


if __name__ == "__main__":
    main()

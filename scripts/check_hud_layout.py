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
import shutil
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from darkbox_foundry.adapters import AgentSpec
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


def fixture(root):
    config = prepare_demo(root)
    # Serve distinct real browser captures through the normal workspace API.
    archive = Path(__file__).resolve().parents[1] / "docs" / "assets" / "council-gaps"
    images = sorted(archive.glob("*.png"))[:11]
    if len(images) != 11:
        raise AssertionError("Missing Council captures for the 12-image stress test")
    for source in images:
        shutil.copyfile(source, config["workspace_dir"] / source.name)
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
    board.write_text(messages, encoding="utf-8")
    sample = config["ops_room_dir"] / "verdicts" / "verdict_000_sample.json"
    verdict = json.loads(sample.read_text(encoding="utf-8"))
    for vote, judge in zip(verdict["layer2"]["judges"], judges, strict=True):
        vote.update(judge=judge.id, adapter=judge.adapter, model=judge.model)
    sample.write_text(json.dumps(verdict, indent=2), encoding="utf-8")

    cfg_file = root / "foundry.toml"
    cfg_file.write_text('[foundry]\nname = "Pulse Monitor"\nbackend = "local"\njudge_backend = "host"\n', encoding="utf-8")
    config.update(backend="local", home_dir=root, profiles_root=profiles,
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
    expect(page.locator("#shotCount")).to_have_text("12")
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


def check(page, url, primary, backup, output):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    loc = page.locator
    notice, toggle = loc("#quotaNotice"), loc("#toggleBenched")
    agent = loc("#agents > .role-card").filter(has_text="Agent-03")

    def capture(name):
        emails = loc(".slot-email").all_text_contents()
        if any(not email.endswith("@example.com") for email in emails):
            raise AssertionError("Account outside the isolated fixture")
        if page.evaluate("document.documentElement.scrollWidth - innerWidth"):
            raise AssertionError(f"Overflow in {name}")
        if output:
            page.screenshot(path=output / (name + ".png"), animations="disabled")

    page.set_viewport_size({"width": 1920, "height": 1080})
    response = page.goto(url)
    print("HTTP", response.status, "non-loopback", response.server_addr()["ipAddress"] not in ("127.0.0.1", "::1"))
    expect(agent).to_be_visible()
    expect(notice).to_be_hidden()
    expect(loc("html")).to_have_attribute("lang", "en")
    expect(loc("#en")).to_have_attribute("aria-pressed", "true")
    expect(loc("#reports")).to_have_value("en")
    expect(loc("#galleryBox img").first).to_be_visible()
    expect(loc("#boardPane .msg b").filter(has_text=re.compile("^Agent-"))).to_have_text(
        loc(".builder-card .role-top b").all_text_contents()[::-1])
    expect(loc("#councilBox .judge b")).to_have_text(loc(".judge-card .role-top b").all_text_contents())
    expect(loc("#review")).not_to_contain_text("Agent-03")
    measure(page, 7)
    check_gallery(page)
    capture("widescreen-1920x1080-en")
    page.set_viewport_size({"width": 390, "height": 844})
    loc("#newBtn").click()
    check_project_placeholders(page)
    loc("#cancelBtn").click()
    loc("#vi").click()
    expect(loc("html")).to_have_attribute("lang", "vi")
    expect(loc("#reports")).to_have_value("vi")
    expect(loc("#boardPane .msg").first).to_contain_text("All three judges approved")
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

    capture("widescreen-1920x1080-12shots-vi")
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
    expect(loc("#quotaCount")).to_contain_text("Đang tạm rút 1 tài khoản hết hạn mức:")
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
    capture("quota-autohide-vi")
    notice.locator('[data-open="accountsBtn"]').click()
    expect(loc("#accountsModalTitle")).to_have_text("Tài khoản & Vai trò")
    expect(loc("#accountsModeBadge")).to_have_text("Cấu hình thật")
    expect(loc("#accountsQuotaAlert")).to_contain_text("Hết 7 ngày", timeout=12000)
    expect(loc("#accountsQuotaAlert")).not_to_contain_text(re.compile(r"\b(?:5h|7d|\d+h\d+m)\b"))
    expect(loc('[data-vendor="agy"] .slot-pair')).to_contain_text("Dự bị cho agent-03")
    expect(loc('[data-vendor="agy"] [data-copy-slot-cmd]').first).to_have_attribute(
        "title", 'HOME="$HOME/.darkbox-profiles/agent-01" agy login')
    expect(loc('[data-vendor="codex"] .acc-cmd')).to_contain_text("Hồ sơ mặc định")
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
            capture("mobile-390x844")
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
            capture("quota-revealed-vi")
        measure(page, 7)
        toggle.press("Enter")
        expect(agent).to_have_count(0)
        expect(toggle).to_have_text("Hiện thẻ tạm rút")
    loc("#en").click()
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


def check_demo_footer(page, url, output):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(url)
    loc = page.locator
    expect(loc("#foundryName")).to_have_text("Pulse Monitor")
    loc("#vi").click()
    expect(loc("html")).to_have_attribute("lang", "vi")
    loc("#accountsBtn").click()
    expect(loc("#accountsModeBadge")).to_have_text("Mô phỏng · không ghi tệp")
    for width, height in ((1440, 900), (390, 844)):
        page.set_viewport_size({"width": width, "height": height})
        expect(loc("#profileStatus")).to_have_text(re.compile(r"^Mô phỏng · [0-9]+/[0-9]+ hồ sơ được chọn đã đăng nhập$"))
        expect(loc("#profileStatus")).to_be_in_viewport(ratio=1)
        expect(loc("#accountsModal")).not_to_contain_text("Demo ·")
        if loc("#accountsModal").evaluate("e => e.scrollWidth > e.clientWidth") or errors:
            raise AssertionError((width, errors))
        if output and width == 1440:
            page.screenshot(path=output / "accounts-modal-vi.png", animations="disabled")
    print("VI demo footer", loc("#profileStatus").inner_text(), "errors=[]")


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
            with serve(args.host, config) as url:
                check(browser.new_page(), url, primary, backup, args.output)
            with serve(args.host, prepare_demo(Path(folder) / "tour")) as url:
                check_demo_footer(browser.new_page(), url, args.output)


if __name__ == "__main__":
    main()

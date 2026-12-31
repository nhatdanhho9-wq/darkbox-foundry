"""Capture demo flows the 6-shot layout pack does not show.

Runs a disposable ``foundry demo`` on an ephemeral port and writes the PNGs
listed in ``REQUIRED_SHOTS`` under ``docs/assets/council-gaps/`` so ``evidence/``
keeps only the 6 primary Zone 2 screenshots. No vendor CLI is called.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.hud_address import hud_url
from darkbox_foundry.web import create_hud_server

REQUIRED_SHOTS = (
    "demo-vi-1440.png",
    "demo-vi-390.png",
    "demo-simulate-vi.png",
    "demo-running-vi.png",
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
    target = output / name
    tmp = output / f".{name}.tmp"
    page.screenshot(path=tmp, type="png", animations="disabled")
    if tmp.stat().st_size < 8000 or tmp.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
        tmp.unlink(missing_ok=True)
        raise AssertionError(f"Shot {name} is not a real PNG")
    tmp.replace(target)


def check(page, url: str, output: Path) -> None:
    from playwright.sync_api import expect

    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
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
    expect(loc("#boardPane")).to_contain_text("All three judges approved")
    expect(loc("#preview")).to_be_visible()
    expect(loc("#preview")).to_have_attribute("href", "/demo/pulse")
    expect(loc("#simulateLive")).to_be_visible()
    expect(loc("#simulateLive")).to_have_text("Mô phỏng hoạt động")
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
    shot("demo-simulate-vi.png")
    loc("#simulateLive").click()
    expect(loc("#simulateLive")).to_have_attribute("aria-pressed", "false")

    pulse = page.context.new_page()
    pulse.set_viewport_size({"width": 1440, "height": 900})
    opened = pulse.goto(url.rstrip("/") + "/demo/pulse")
    if opened is None or opened.status != 200:
        raise AssertionError("Open Live App target did not return HTTP 200")
    expect(pulse.locator("body")).to_contain_text("Pulse Monitor")
    expect(pulse.locator("body")).to_contain_text("75%")
    capture(pulse, output, "preview-pulse-vi.png")
    pulse.close()

    loc("#question").fill("What should we check next?")
    loc("#askBtn").click()
    expect(loc("#answer")).to_contain_text("Tiếp theo:", timeout=10000)
    expect(loc("#plan")).to_be_visible()
    shot("demo-advisor-vi.png")
    loc("#plan").click()
    expect(loc("#boardPane")).to_contain_text("Tiếp theo:", timeout=10000)

    loc("#extraRounds").select_option("2")
    loc("#humanInput").fill("Check the empty window and redirects")
    loc("#compose button[type=submit]").click()
    expect(loc("#statusPill")).to_have_text("Đang chạy", timeout=8000)
    page.evaluate("window.scrollTo(0,0)")
    expect(loc("#statusPill")).to_be_in_viewport()
    expect(loc("#pauseBtn")).to_have_class(re_class("is-live"))
    expect(loc("#pauseBtn")).to_be_in_viewport()
    shot("demo-running-vi.png")
    expect(loc("#statusPill")).to_have_text("Đang nghỉ", timeout=30000)
    expect(loc("#boardPane")).to_contain_text("Demo round received", timeout=10000)

    loc("#mcpBtn").click()
    expect(loc("#mcpModal")).to_be_visible()
    expect(loc("#mcpTitle")).to_have_text("Kết nối AI (MCP)")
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
    loc("#accountsModal .acc-foot").scroll_into_view_if_needed()
    expect(loc("#profileStatus")).to_be_visible()
    expect(loc("#accountsSummary")).to_be_visible()
    shot("accounts-foot-vi-390.png")
    loc("#closeAccountsBtn").click()

    if errors:
        raise AssertionError(errors)
    missing = [name for name in REQUIRED_SHOTS if not (output / name).is_file()]
    if missing:
        raise AssertionError(f"Missing shots: {missing}")
    print("COUNCIL_GAP_OK", len(REQUIRED_SHOTS), "shots", "errors=[]")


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
            FOUNDRY_DEMO_TURN_DELAY="0.8"):
        options = prepare_demo(Path(folder) / "demo")
        with create_hud_server(host=args.host, port=0, **options) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                from playwright.sync_api import sync_playwright

                with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
                    print("Chromium", browser.version)
                    context = browser.new_context()
                    check(context.new_page(), hud_url(args.host, server.server_port), args.output)
            finally:
                server.shutdown()
                worker.join()


if __name__ == "__main__":
    main()

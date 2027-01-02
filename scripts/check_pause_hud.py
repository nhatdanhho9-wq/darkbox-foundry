"""Exercise a complete pause and resume through the real local HUD."""
import argparse
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from scripts.capture_council_gaps import capture, config_fixture, monitor
from scripts.check_hud_layout import serve
from scripts.live_fixture import live_fixture

GATE = Path(__file__).resolve().parents[1] / "skills/darkbox-ui-craft/scripts/ui_viewport_gate.py"
gate = runpy.run_path(str(GATE))
SIZES = ((1440, 900), (390, 844))


def save_capture(page, output, filename, errors, reports):
    width, height = page.viewport_size.values()
    capture(page, output, filename)
    dom, low = gate["audit_page"](page, 4.5)
    png = gate["verify_png_bytes"]((output / filename).read_bytes())
    assert png["valid"] and (png["width"], png["height"]) == (width, height)
    reports[filename] = dict(png, file=filename, viewport=[width, height], route="/", buttons=len(dom["buttons"]), overflow_px=dom["overflowPx"],
                             clipped=dom["clipped"], low_contrast=low, errors=list(errors),
                             overlay_overlaps=dom["overlayOverlaps"])
    assert not dom["overlayOverlaps"], (filename, dom["overlayOverlaps"])
    if low or dom["clipped"] or errors:
        print(filename, low[:4], dom["clipped"][:4], errors[:2], flush=True)


def record(page, output, state, errors, reports):
    def shot(filename):
        # A poll can replace the cards between switching locale and capture.
        # Do not accept a Running header over a completely idle roster.
        expected = {
            "running": ("working",),
            "draining-turn-done": ("draining", "turn-done"),
            "paused": ("paused-idle", "paused-idle"),
            "idle": ("idle", "idle"),
        }.get(state, ())

        def observe():
            actual = page.locator(".builder-card").evaluate_all(
                "cards => cards.map(c => [...c.classList])")
            for name in set(expected):
                assert sum(name in classes for classes in actual) >= expected.count(name), (filename, actual)
            assert page.locator("html").get_attribute("lang") == lang, filename
            return actual

        cards = observe()
        save_capture(page, output, filename, errors, reports)
        observe()
        reports[filename].update(builder_classes=cards, lang=lang)

    for width, height in SIZES:
        page.set_viewport_size({"width": width, "height": height})
        for lang in ("en", "vi"):
            if state == "claude" and page.locator("#accountsModal").is_visible():
                page.locator("#closeAccountsBtn").click()
            page.locator("#" + lang).click()
            expect(page.locator("html")).to_have_attribute("lang", lang)
            if state == "claude":
                page.locator("#accountsBtn").click()
                page.locator('[data-vendor="claude"] [data-manual-slot]').first.click()
                box = page.locator("#codexDeviceBox")
                expect(box).to_contain_text("claude auth login")
                expect(box).to_contain_text("Cập nhật trạng thái" if lang == "vi" else "Refresh Status")
                box.evaluate("e => e.scrollIntoView({block:'start',behavior:'instant'})")
            else:
                page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
            page.wait_for_timeout(170)
            assert page.locator("#pipeline .pipe-stop").evaluate_all(
                "(els) => els.every(e => e.getBoundingClientRect().right <= e.parentElement.getBoundingClientRect().right)")
            if width == 390 and state != "claude":
                page.locator("#agents").evaluate("e => e.scrollIntoView({block:'center',behavior:'instant'})")
                expect(page.locator(".builder-card").first).to_be_in_viewport()
                shot(f"{state}-cards-{lang}-{width}x{height}.png")
                page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
            filename = f"{state}-{lang}-{width}x{height}.png"
            shot(filename)
    print(state, "captured", flush=True)


def verify(browser, output):
    root = Path(__file__).resolve().parents[1]
    sources = [root / "darkbox_foundry/hud.py", Path(__file__).resolve(), GATE]
    hashes = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    reports = {}
    errors = []
    with live_fixture("127.0.0.1") as (url, ws):
        subprocess.run([sys.executable, str(GATE), "--url", url, "--min-contrast", "4.5",
                        "--out", str(output / "gate")], check=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        monitor(page, errors)
        loc = page.locator
        page.goto(url, wait_until="networkidle")
        expect(loc(".builder-card.idle")).to_have_count(2)
        expect(loc("#accountPill")).to_have_text("Custom CLI")
        record(page, output, "idle", errors, reports)
        hold = ws / ".hold-Beta"
        hold.touch()
        try:
            loc("#humanInput").click()
            page.keyboard.type("Check both peers")
            loc("#compose button.primary").click()
            expect(loc(".builder-card.working").first).to_be_visible(timeout=12000)
            expect(loc(".builder-card.working").first).to_have_css("border-top-color", "rgb(251, 191, 36)")
            record(page, output, "running", errors, reports)
            expect(loc(".builder-card.working").filter(has_text="Beta")).to_be_visible(timeout=12000)
            loc("#pauseBtn").click()
            expect(loc(".builder-card.draining .role-state")).to_have_css("color", "rgb(125, 211, 252)")
            expect(loc(".builder-card.turn-done")).to_have_css("border-top-color", "rgb(16, 185, 129)")
            loc("#en").click()
            expect(loc(".builder-card.turn-done")).to_contain_text("1 failover")
            expect(loc(".builder-card.turn-done")).not_to_contain_text("1 failovers")
            record(page, output, "draining-turn-done", errors, reports)
        finally:
            hold.unlink(missing_ok=True)
        expect(loc(".builder-card.paused-idle")).to_have_count(2, timeout=15000)
        page.reload(wait_until="networkidle")
        expect(loc("#pipeline div:nth-child(3).paused")).to_be_visible()
        expect(loc(".builder-card.paused-idle").first).to_have_css("border-top-color", "rgb(139, 92, 246)")
        expect(loc(".paused-idle time[data-kind=elapsed]")).to_have_count(0)
        record(page, output, "paused", errors, reports)
        before = [(ws / f"{agent}.txt").stat().st_mtime_ns for agent in ("Alpha", "Beta")]
        with page.expect_response("**/api/toggle-pause") as response:
            loc("#pauseBtn").click()
        assert response.value.json()["resumed_stage"] == "layer1_council"
        loc("#en").click()
        expect(loc("#councilPill")).to_have_text("PASS", timeout=12000)
        # The fixture has no Advisor. A completed Council cannot promise an automatic brief.
        notice = loc("#notice").inner_text()
        assert "updating Command Advisor" not in notice and "đang tổng hợp" not in notice, notice
        assert before == [(ws / f"{agent}.txt").stat().st_mtime_ns for agent in ("Alpha", "Beta")]
        record(page, output, "resumed", errors, reports)
        page.close()
    with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"HOME": temp, "USERPROFILE": temp}):
        with serve("127.0.0.1", config_fixture(Path(temp))) as url:
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            monitor(page, errors)
            page.goto(url, wait_until="networkidle")
            record(page, output, "claude", errors, reports)
            page.close()
    assert all(hashlib.sha256((root / name).read_bytes()).hexdigest() == digest for name, digest in hashes.items())
    manifest = dict(source_sha256=hashes, captures=list(reports.values()), browser=browser.version,
                    min_contrast=4.5, headless=True, device_scale_factor=1)
    (output / "report.json").write_text(json.dumps(manifest, indent=2) + "\n")
    assert not errors, errors
    assert not any(r["clipped"] or r["low_contrast"] or r["overflow_px"] for r in reports.values())
    print("PAUSE_HUD_OK", len(reports), "shots errors=[]")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outbox/pause-hud"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium"))
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
        verify(browser, args.output)

"""Capture current EN and VI hero HUD screenshots on a disposable demo server.

Writes:
  - docs/assets/foundry-hud-desktop.png (1440x900, English — matches README.md default)
  - docs/assets/foundry-hud-mobile.png  (390x844, English)
  - docs/assets/vi-desktop.png          (1440x900, Vietnamese — matches README.vi.md)
  - docs/assets/vi-mobile.png           (390x844, Vietnamese)
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.demo import prepare_demo
from scripts.capture_council_gaps import capture, monitor
from scripts.check_hud_layout import serve


def capture_heroes(output: Path, browser_path: str | None) -> None:
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="foundry-hero-") as folder, patch.dict(
        os.environ,
        HOME=folder,
        USERPROFILE=folder,
        CODEX_HOME="",
        FOUNDRY_AGY_QUOTA_FILE="",
        FOUNDRY_GROK_QUOTA_FILE="",
    ):
        root = Path(folder)
        staged = root / "staged"
        staged.mkdir()
        opts = prepare_demo(root / "demo")
        with serve("127.0.0.1", opts) as url:
            with sync_playwright() as pw, pw.chromium.launch(executable_path=browser_path) as browser:
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors: list[str] = []
                monitor(page, errors)
                loc = page.locator
                try:
                    resp = page.goto(url)
                    if resp is None or resp.status != 200:
                        raise AssertionError(f"Hero HUD HTTP {None if resp is None else resp.status}")
                    expect(loc("#foundryName")).to_have_text("Pulse Monitor")
                    expect(loc("html")).to_have_attribute("lang", "en")
                    expect(loc("#accountPill")).to_have_text("Demo only")
                    expect(loc("#statusPill")).to_have_text("HUD idle")
                    expect(loc("#startRunBtn")).to_have_text("Start Run")
                    expect(loc("#gitBtn")).to_have_text("Git Sync")
                    expect(loc("#briefBtn")).to_have_text("Council Brief")
                    expect(loc("#pauseBtn")).to_be_disabled()
                    expect(loc("#galleryBox img").first).to_be_visible()
                    capture(page, staged, "foundry-hud-desktop.png")

                    page.set_viewport_size({"width": 390, "height": 844})
                    page.evaluate("window.scrollTo(0, 0)")
                    expect(loc("#startRunBtn")).to_be_in_viewport(ratio=1)
                    expect(loc("#gitBtn")).to_be_in_viewport(ratio=1)
                    capture(page, staged, "foundry-hud-mobile.png")

                    page.set_viewport_size({"width": 1440, "height": 900})
                    loc("#vi").click()
                    expect(loc("html")).to_have_attribute("lang", "vi")
                    expect(loc("#accountPill")).to_have_text("Chỉ mô phỏng")
                    expect(loc("#statusPill")).to_have_text("Đang nghỉ")
                    expect(loc("#startRunBtn")).to_have_text("Bắt đầu chạy")
                    expect(loc("#gitBtn")).to_have_text("Đồng bộ Git")
                    expect(loc("#briefBtn")).to_have_text("Tổng hợp đề xuất")
                    expect(loc("#pauseBtn")).to_be_disabled()
                    page.evaluate("window.scrollTo(0, 0)")
                    capture(page, staged, "vi-desktop.png")

                    page.set_viewport_size({"width": 390, "height": 844})
                    page.evaluate("window.scrollTo(0, 0)")
                    expect(loc("#startRunBtn")).to_be_in_viewport(ratio=1)
                    expect(loc("#gitBtn")).to_be_in_viewport(ratio=1)
                    capture(page, staged, "vi-mobile.png")
                finally:
                    page.close()
                if errors:
                    raise AssertionError(errors)

        for name in ("foundry-hud-desktop.png", "foundry-hud-mobile.png", "vi-desktop.png", "vi-mobile.png"):
            tmp = output / f".{name}.tmp"
            tmp.write_bytes((staged / name).read_bytes())
            tmp.replace(output / name)
    print("HERO_SHOTS_OK 4 shots (EN + VI, 1440 + 390) errors=[]")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("docs/assets"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium") or "/opt/google/chrome/chrome")
    args = parser.parse_args()
    capture_heroes(args.output, args.browser)


if __name__ == "__main__":
    main()

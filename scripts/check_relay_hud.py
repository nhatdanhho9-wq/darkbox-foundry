"""Check both languages and relay quota recovery through the actual HUD.

Run python3 -m scripts.check_relay_hud --host "$LAN" on a trusted interface.
All accounts, balances and login data are temporary fixtures. No relay calls.
"""
import argparse
import datetime as dt
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.adapters import AgentSpec, ExecResult, run_with_failover
from darkbox_foundry.quota import _atomic_write_json
from scripts.check_hud_layout import fixture, serve


def balance(profile, remaining, *, limit="token_limit"):
    _atomic_write_json(profile / "quota_live.json", {
        limit: 100_000_000,
        "tokens_used": 100_000_000 - remaining,
        "remaining_tokens": remaining,
        "min_reserve_tokens": 500,
        "expires_at": int(dt.datetime(2051, 6, 15, tzinfo=dt.timezone.utc).timestamp()),
    })


def check(page, url, primary, backup, output, relay):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    loc = page.locator
    response = page.goto(url)
    assert response.ok
    print("HTTP", response.status, "non-loopback", response.server_addr()["ipAddress"] not in ("127.0.0.1", "::1"))
    agent = loc("#agents .builder-card").filter(has_text="Relay")
    row = loc("#accountsList .slot-row").filter(has=loc(".identity").filter(has_text="codex-main"))

    def check_balance(element, label):
        expect(element).to_be_visible()
        expect(element).to_contain_text(label)
        expect(element).to_contain_text("2051")
        expect(element).not_to_contain_text("N/A")
        ring = element.locator(".balance-ring")
        expect(ring).to_have_text("80%")
        offset = ring.evaluate("""ring => {
            const text = document.createRange();
            text.selectNodeContents(ring.firstElementChild);
            const center = r => r.top + r.height / 2;
            return Math.abs(center(text.getBoundingClientRect()) - center(ring.getBoundingClientRect()));
        }""")
        if offset > 2:
            raise AssertionError(f"Percentage off-center by {offset}px at {page.viewport_size}")
        if element.evaluate("el => el.scrollWidth > el.clientWidth || document.documentElement.scrollWidth > innerWidth"):
            raise AssertionError((page.viewport_size, element.inner_text()))

    for lang, label in (("en", "80.0M left · 20.0M used"), ("vi", "Còn 80.0M · Dùng 20.0M")):
        loc("#" + lang).click()
        expect(loc("html")).to_have_attribute("lang", lang)
        for width, height in ((1920, 1080), (1440, 900), (390, 844)):
            page.set_viewport_size({"width": width, "height": height})
            check_balance(agent, label)
            loc("#accountsBtn").click()
            check_balance(row, label)
            if width >= 1440 and row.locator(".slot-pill").evaluate("el => el.clientHeight > 60"):
                raise AssertionError("Relay balance wrapped onto another desktop row")
            expect(loc("#accountsModal")).to_contain_text("70.0M")
            if output and lang == "vi" and width != 1920:
                row.evaluate("el => el.scrollIntoView({block:'center'})")
                expect(row).to_be_in_viewport(ratio=1)
                page.screenshot(path=output / f"relay-balance-vi-{width}.png", animations="disabled")
            loc("#closeAccountsBtn").click()
            print(lang, width, "card and account", label, "overflow=0")

    # Let ordinary live polling pick up reserve, backup depletion and top-up.
    balance(primary, 500)
    expect(agent).not_to_contain_text("80.0M")
    expect(agent).to_be_visible()
    expect(loc("#quotaNotice")).to_be_hidden()
    balance(backup, 0, limit="balance_tokens")
    expect(agent).to_have_count(0)
    expect(loc("#quotaNotice")).to_contain_text("Relay")
    loc("#toggleBenched").click()
    expect(agent).to_be_visible()
    balance(primary, 80_000_000, limit="balance_tokens")
    expect(loc("#quotaNotice")).to_be_hidden()
    check_balance(agent, "Còn 80.0M · Dùng 20.0M")
    # Execute a local JSON validation on the slot selected by real failover.
    def validate_snapshot(slot, prompt, cwd):
        cmd = [sys.executable, "-m", "json.tool", str(Path(slot.profile_dir) / "quota_live.json")]
        start = time.monotonic()
        done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
        return ExecResult(done.returncode == 0, done.returncode, done.stdout, done.stderr,
                          time.monotonic() - start, False, cmd)

    balance(backup, 70_000_000)
    balance(primary, 500)
    result = run_with_failover(validate_snapshot, relay, "", primary.parent)
    assert result.ok and relay.slots()["active_slot"] == 2, relay.slots()
    expect(agent).to_contain_text("70.0M", timeout=10000)
    if output:
        for width, height in ((1440, 900), (390, 844)):
            page.set_viewport_size({"width": width, "height": height})
            agent.evaluate("el => el.scrollIntoView({block:'center'})")
            expect(agent).to_be_in_viewport(ratio=1)
            page.screenshot(path=output / f"relay-reserve-vi-{width}.png", animations="disabled")
    if errors:
        raise AssertionError(errors)
    print("Relay reserve, backup, bench and top-up OK, errors=[]")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--browser", help="Optional local Chromium executable")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, HOME=folder, USERPROFILE=folder, CODEX_HOME="",
            FOUNDRY_AGY_QUOTA_FILE="", FOUNDRY_GROK_QUOTA_FILE=""):
        config, _, _ = fixture(Path(folder))
        paths = [config["profiles_root"] / name for name in ("codex-main", "codex-ctk-5b")]
        for path, count in zip(paths, (80_000_000, 70_000_000), strict=True):
            path.mkdir()
            (path / "config.toml").write_text(
                'model_provider = "relay"\n[model_providers.relay]\n'
                'base_url = "https://relay.example.com/v1"\nexperimental_bearer_token = "fixture"\n',
                encoding="utf-8")
            balance(path, count)
        config["builders"][0] = AgentSpec("Relay", "codex", profile_dirs=list(map(str, paths)), model="Demo")
        with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
            with serve(args.host, config) as url:
                check(browser.new_page(), url, *paths, args.output, config["builders"][0])


if __name__ == "__main__":
    main()

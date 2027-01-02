"""Verify non-blocking Council advice, board notes and Claude onboarding offline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.workspace import init_workspace
from scripts.capture_council_gaps import monitor
from scripts.check_hud_layout import serve
from scripts.check_pause_hud import GATE, SIZES, save_capture
from scripts.check_runtime_and_manual_login import _assert_no_modal_overflow

ROOT = Path(__file__).resolve().parents[1]
NOTES = {"en": "Add a keyboard shortcut for search.", "vi": "Thêm phím tắt để tìm kiếm."}


def fixture(root):
    ws = root / "work"
    init_workspace(ws, root / "runs", root / "arsenal", agent_count=2, run_title="Search")
    (ws / "readme.txt").write_text("Search", encoding="utf-8")
    # A real local subprocess must receive the selected report language, read
    # the workspace and return a P2 under blockers to exercise reclassification.
    review = f"""import json, pathlib, sys
assert pathlib.Path('readme.txt').read_text() == 'Search'
lang = 'vi' if 'advisories in Vietnamese' in sys.argv[1] else 'en'
summary = 'Tìm kiếm hoạt động.' if lang == 'vi' else 'Search works.'
print(json.dumps({{'pass': True, 'score': 96, 'summary': summary,
                  'blockers': ['P2: ' + {NOTES!r}[lang]]}}))
"""
    spec = AgentSpec("Atlas", "custom", str(root / "review"), binary=sys.executable,
                     custom_args=["-c", review, "{prompt}"])
    return dict(workspace_dir=ws, runs_archive_dir=root / "runs", arsenal_dir=root / "arsenal",
                ops_room_dir=root / "ops", home_dir=root, profiles_root=root / ".darkbox-profiles",
                config_path=root / "foundry.toml", name="Search", judges=[spec], verify_cmd=[sys.executable, "-c",
                    "from pathlib import Path; assert Path('readme.txt').read_text() == 'Search'"])


def record(page, output, errors, reports, state, lang, selector, text):
    target = page.locator(selector).filter(has_text=text).first
    expect(target).to_be_visible()
    if state == "claude-login":
        page.locator("#codexDeviceBox").evaluate("el => el.scrollIntoView({block:'start',behavior:'instant'})")
        commands = page.locator("#codexDeviceBox .acc-cmd code")
        expect(commands).to_have_count(2)
        for command in commands.all():
            expect(command).to_be_in_viewport(ratio=1)
        _assert_no_modal_overflow(page, state)
    else:
        target.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
    expect(target).to_be_in_viewport(ratio=1)
    width, height = page.viewport_size.values()
    filename = f"{state}-{lang}-{width}x{height}.png"

    def measure():
        obs = target.evaluate("""el => {
            const r=el.getBoundingClientRect(), lang=document.documentElement.lang;
            const visible=[.1,.5,.9].every(y => [.1,.5,.9].every(x => el.contains(
                document.elementFromPoint(r.x+r.width*x,r.y+r.height*y))));
            return {lang, selected:document.querySelector('#'+lang).getAttribute('aria-pressed'),
                reports:document.querySelector('#reports').value, visible, text:el.innerText,
                bounds:[r.left,r.top,r.right,r.bottom]};
        }""")
        assert obs["lang"] == obs["reports"] == lang and obs["selected"] == "true", obs
        assert text in obs["text"] and obs["visible"], obs
        return dict(obs, selector=selector)

    before = measure()
    save_capture(page, output, filename, errors, reports)
    assert measure() == before, filename
    reports[filename].update(state=f"{state}-{lang}", dom=before)
    assert not errors and not reports[filename]["clipped"] and not reports[filename]["low_contrast"]


def verify(browser, output):
    reports, errors = {}, []
    sources = [Path(__file__).resolve(), GATE, ROOT / "scripts/check_pause_hud.py",
               ROOT / "scripts/review_hud_contract.json", ROOT / "scripts/check_runtime_and_manual_login.py",
               ROOT / "scripts/capture_council_gaps.py", ROOT / "scripts/check_hud_layout.py",
               *(ROOT / "darkbox_foundry" / f"{name}.py" for name in ("hud", "judge", "web"))]
    hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    for lang, note in NOTES.items():
        with tempfile.TemporaryDirectory() as folder, patch.dict(
                os.environ, HOME=folder, USERPROFILE=folder, CODEX_HOME="",
                FOUNDRY_AGY_QUOTA_FILE="", FOUNDRY_GROK_QUOTA_FILE=""):
            cfg = fixture(Path(folder))
            with serve("127.0.0.1", cfg) as url:
                page = browser.new_page(viewport=dict(width=1440, height=900))
                page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=url)
                monitor(page, errors)
                loc = page.locator
                assert page.goto(url).ok
                expect(loc("#foundryName")).to_have_text("Search")
                with page.expect_response("**/api/settings/language") as changed:
                    loc("#" + lang).click()
                assert changed.value.ok
                expect(loc("#reports")).to_have_value(lang)
                page.reload()
                expect(loc("html")).to_have_attribute("lang", lang)
                expect(loc("#reports")).to_have_value(lang)
                with page.expect_response("**/api/judge") as submitted:
                    loc("#judgeBtn").click()
                assert submitted.value.ok
                expect(loc("#councilPill")).to_have_text("ĐẠT" if lang == "vi" else "PASS", timeout=15000)
                expect(loc("#boardPane")).to_contain_text("#P2-1")
                expect(loc("#councilBox > p.bad")).to_have_count(0)
                for path in (cfg["ops_room_dir"] / "COUNCIL_FEEDBACK.md", cfg["workspace_dir"] / "BOARD.md"):
                    report = path.read_text(encoding="utf-8")
                    assert "#P2-1" in report and note in report and "#B1" not in report
                subprocess.run([sys.executable, str(GATE), "--url", url, "--min-contrast", "4.5",
                                "--out", str(output / ("gate-" + lang))], check=True)
                for width, height in SIZES:
                    page.set_viewport_size(dict(width=width, height=height))
                    if loc("#notice").is_visible():
                        page.keyboard.press("Escape")
                    expect(loc("#notice")).to_be_hidden()
                    expect(loc("#councilBox .p2-tag")).to_have_text("P2")
                    record(page, output, errors, reports, "council-p2", lang, "#councilBox > p.p2-adv", note)
                    record(page, output, errors, reports, "board-p2", lang, "#boardPane .msg p", note)
                    loc("#accountsBtn").click()
                    loc('[data-vendor="claude"] [data-manual-slot]').first.click()
                    box = loc("#codexDeviceBox")
                    expect(box).to_contain_text("claude auth login")
                    expect(box).to_contain_text("Cập nhật trạng thái" if lang == "vi" else "Refresh Status")
                    record(page, output, errors, reports, "claude-login", lang, "#codexDeviceBox .device-box-head",
                           "Đăng nhập Claude qua terminal" if lang == "vi" else "Claude Terminal Login")
                    for command in box.locator(".device-cmd-block").all():
                        expected = command.locator("code").text_content()
                        assert "claude auth login" in expected and "CLAUDE_CONFIG_DIR" in expected
                        command.locator("button").click()
                        page.wait_for_function("async expected => await navigator.clipboard.readText() === expected",
                                               arg=expected, timeout=3000)
                    loc("#closeAccountsBtn").click()
                page.close()
    assert not errors and len(reports) == 12, errors
    drift = [p for p, h in hashes.items() if hashlib.sha256((ROOT / p).read_bytes()).hexdigest() != h]
    assert not drift, f"Sources changed during capture: {drift}"
    manifest = dict(source_sha256=hashes, captures=list(reports.values()), browser=browser.version,
                    min_contrast=4.5, headless=True, device_scale_factor=1)
    (output / "report.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("REVIEW_HUD_OK", len(reports), "shots errors=[]")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("outbox/r001_agent-codex-2/review"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium"))
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
        verify(browser, args.output)

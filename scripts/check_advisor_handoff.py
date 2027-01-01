"""Verify both plan buttons in English and Vietnamese through the real demo CLI."""
import argparse
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check(browser, output, language, width, height):
    with tempfile.TemporaryDirectory(prefix="advisor-hud-") as home:
        env = dict(os.environ, HOME=home, USERPROFILE=home, PYTHONPATH=str(ROOT), TMPDIR=home)
        with subprocess.Popen([sys.executable, "-m", "darkbox_foundry.cli", "demo", "--port", "0"],
                              cwd=home, env=env, stdout=subprocess.PIPE, text=True) as process:
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            try:
                first = process.stdout.readline()
                url = process.stdout.readline().removeprefix("Open: ").strip()
                assert url.startswith("http://127.0.0.1:"), (first, url)
                assert page.goto(url).status == 200
                loc = page.locator
                expect(loc("#foundryName")).to_have_text("Pulse Monitor")
                if language == "vi":
                    loc("#vi").click()
                expect(loc("html")).to_have_attribute("lang", language)
                if loc("#reports").input_value() != language:
                    loc("#reports").select_option(language)
                    page.wait_for_function("lang => latest.report_language === lang", arg=language)
                for button in ("plan", "planRun"):
                    with page.expect_response("**/api/advisor/brief") as brief:
                        loc("#briefBtn").click()
                    assert brief.value.status == 200
                    answer = brief.value.json()["reply"]
                    assert ("Trạng thái" if language == "vi" else "Status") in answer
                    expect(loc("#answer")).to_have_text(answer)
                    loc("#pilot").evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
                    checks = ["#question", "#askBtn", "#briefBtn", "#plan", "#planRun"]
                    for selector in checks:
                        expect(loc(selector)).to_be_enabled()
                        expect(loc(selector)).to_be_in_viewport(ratio=1)
                    bad = page.evaluate("""selectors => {
                      const boxes = selectors.map(id=>document.querySelector(id).getBoundingClientRect());
                      return selectors.filter((id,i)=>{
                        const e=document.querySelector(id), a=boxes[i];
                        return e.scrollWidth>e.clientWidth+1 || e.scrollHeight>e.clientHeight+1 ||
                          boxes.slice(i+1).some(b=>a.right>b.left && a.left<b.right && a.top<b.bottom && a.bottom>b.top);
                      });
                    }""", checks)
                    assert not bad, (language, width, bad)
                    assert not page.evaluate("document.documentElement.scrollWidth>innerWidth")
                    if button == "plan":
                        page.screenshot(path=output / f"advisor-{language}-{width}.png", animations="disabled")
                    with page.expect_response("**/api/inject") as sent:
                        loc("#"+button).click()
                    assert sent.value.status == 200, sent.value.text()
                    assert sent.value.json()["engine_started"] == (button == "planRun")
                    current = page.request.get(url+"api/live").json()
                    assert answer in current["board_md"]
                    assert not errors, errors
                page.wait_for_function("!latest.running", timeout=25000)
                fail = page.request.post(url+"api/advisor", data={"question": " "})
                assert fail.status == 400 and not fail.json()["ok"]
                print("ADVISOR_OK", language, width, "brief=200 plan=200 planRun=200 empty=400 errors=[]", flush=True)
            finally:
                page.close()
                if process.poll() is None:
                    if os.name == "posix":
                        process.send_signal(signal.SIGINT)
                    else:
                        process.terminate()
                    try:
                        process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium"))
    parser.add_argument("--output", type=Path, default=ROOT / "screenshots")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
        for lang in ("en", "vi"):
            for w, h in ((1440, 900), (390, 844)):
                check(browser, args.output, lang, w, h)

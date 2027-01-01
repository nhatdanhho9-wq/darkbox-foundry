"""Race HUD run controls against a second tab on a disposable demo server."""
import argparse
from pathlib import Path
import shutil
import tempfile
import threading
import time

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.demo import prepare_demo
from scripts.check_hud_layout import serve


def race(page, peer, url, config, action, output):
    active = config["external_running"]
    pause = config["ops_room_dir"] / "PAUSE_FOUNDRY"
    if action == "toggle-pause":
        active.set()
        page.evaluate("refresh()")
    epoch = page.evaluate("latest.project_epoch")
    button = page.locator({"start": "#startRunBtn", "judge": "#judgeBtn", "toggle-pause": "#pauseBtn"}[action])
    endpoint = "**/api/" + action
    draft = page.locator("#humanInput")
    draft.fill("Pulse Monitor")
    title = {"start": "Atlas", "judge": "Beacon", "toggle-pause": "Delta"}[action]
    snapshots = []

    def change_project(route):
        # Finish the previous external turn before switching, then resume on
        # the other project so the pause button should still be available.
        try:
            active.clear()
            response = peer.request.post(url + "/api/new-project", data={"title": title, "project_epoch": epoch})
            assert response.status == 200, response.text()
            if action == "toggle-pause":
                active.set()
                # Start a poll while the 409 handler is refreshing. Release
                # its real response only after the handler shows the warning.
                page.evaluate("""() => {
                    const read = refresh;
                    refresh = () => {
                        refresh = read;
                        const first = read();
                        const send = window.fetch;
                        const gate = new Promise(resolve => window.releasePoll = resolve);
                        window.fetch = async (...args) => {
                            window.fetch = send;
                            const response = await send(...args);
                            await gate;
                            return response;
                        };
                        window.nextPoll = read();
                        return first;
                    };
                }""")
            snapshots.append(peer.request.get(url + "/api/live").json())
        finally:
            route.continue_()

    page.route(endpoint, change_project, times=1)
    with page.expect_response(endpoint) as stale:
        button.click()
    assert stale.value.request.post_data_json["project_epoch"] == epoch
    if action == "toggle-pause":
        assert stale.value.request.post_data_json["paused"] is True
    assert stale.value.status == 409 and stale.value.json()["error"] == "PROJECT_CHANGED"
    snapshot, = snapshots
    assert snapshot["project_epoch"] != epoch and title in snapshot["board_md"]
    lang = config["ui_language"]
    notice = page.locator("#runWarning")
    expect(notice).to_contain_text("Đã hủy lệnh" if lang == "vi" else "Command canceled")
    if action == "toggle-pause":
        expect(notice).to_be_visible()
        page.evaluate("() => { releasePoll(); return nextPoll; }")
    expect(notice).to_be_in_viewport(ratio=1)
    expect(page.locator("#notice")).to_be_hidden()
    expect(page.locator("#foundryName")).to_contain_text(title)
    expect(page.locator("#foundryName")).to_be_in_viewport(ratio=1)
    expect(draft).to_have_value("Pulse Monitor")
    expect(page.locator("#draftWarning")).to_be_visible()
    assert page.evaluate("latest.project_epoch") == snapshot["project_epoch"]
    assert notice.evaluate("""n => {
        const box = n.getBoundingClientRect();
        for (const el of document.querySelectorAll('header, .project, button, textarea, select')) {
            const b = el.getBoundingClientRect();
            if (b.width && b.height && b.top < box.bottom && b.bottom > box.top &&
                b.left < box.right && b.right > box.left) return false;
        }
        return document.documentElement.scrollWidth <= innerWidth &&
            n.scrollWidth <= n.clientWidth && n.scrollHeight <= n.clientHeight;
    }""")
    state = page.request.get(url + "/api/live").json()
    for key in ("board_md", "latest_verdict", "running", "paused", "project_epoch"):
        assert snapshot[key] == state[key], key
    assert not pause.exists()
    width = page.viewport_size["width"]
    page.screenshot(path=output / f"{action}-stale-{lang}-{width}.png", animations="disabled")

    # Only an explicit second click may operate on the new project.
    with page.expect_response(endpoint) as fresh:
        button.click()
    expect(notice).to_be_hidden()
    assert fresh.value.request.post_data_json["project_epoch"] == state["project_epoch"]
    assert fresh.value.status == 200, fresh.value.text()
    assert fresh.value.json()[{"start": "engine_started", "judge": "judge_started", "toggle-pause": "paused"}[action]]
    if action == "toggle-pause":
        assert pause.exists()
        active.clear()
    deadline = time.monotonic() + 20
    while (result := page.request.get(url + "/api/live").json())["running"]:
        assert time.monotonic() < deadline, "Worker did not finish"
        time.sleep(.05)
    assert not result["worker_error"], result["worker_error"]
    if action != "toggle-pause":
        assert "HOST GATE VERDICT" in result["board_md"]
    print("RUN_EPOCH_OK", lang, width, action, "stale=409 fresh=200", flush=True)


def check(browser, output, lang, width, height):
    with tempfile.TemporaryDirectory() as root:
        config = prepare_demo(Path(root))
        config.update(ui_language=lang, external_running=threading.Event())
        with serve("127.0.0.1", config) as url, browser.new_context(viewport=dict(width=width, height=height)) as context:
            page, peer = context.new_page(), context.new_page()
            errors = []
            for tab in (page, peer):
                tab.on("pageerror", lambda exc: errors.append(str(exc)))
                assert tab.goto(url, wait_until="domcontentloaded").ok
                tab.wait_for_function("Number.isSafeInteger(latest.project_epoch)")
            for action in ("start", "judge", "toggle-pause"):
                page.evaluate("refresh()")
                race(page, peer, url, config, action, output)
                page.locator("#humanInput").clear()
            assert not errors, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("screenshots"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
        for lang in ("en", "vi"):
            for width, height in ((390, 844), (1440, 900), (1920, 1080)):
                check(browser, args.output, lang, width, height)

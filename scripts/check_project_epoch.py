"""Race a real browser request against a project change in a second tab.

Run python3 -m scripts.check_project_epoch. Only the timing of a request is
controlled. Both tabs use the real HUD and a disposable local Git repository.
"""
import argparse
from pathlib import Path
import shutil
import tempfile
import zipfile

from playwright.sync_api import expect, sync_playwright

from scripts.check_git_hud import git, repository


def check_creation(page, peer, url, workspace, output, language, width, upload):
    """Race New Project both before submit and after a ZIP has been read."""
    loc = page.locator
    old = page.evaluate("latest.project_epoch")
    loc("#newBtn").click()
    loc("#title").fill("Incoming")
    endpoint = "**/api/new-project" + ("-upload" if upload else "")
    submit = loc("#projectForm .primary")

    def change_project():
        response = peer.request.post(url + "/api/new-project", data={"title": "Winner", "project_epoch": old})
        assert response.status == 200, response.text()

    if upload:
        archive = workspace.parent / "incoming.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("incoming/sample.txt", "imported")
        loc("#zipPicker").set_input_files(archive)

        def change_during_upload(route):
            try:
                change_project()
            finally:
                route.continue_()

        page.route(endpoint, change_during_upload, times=1)
        with page.expect_response(endpoint) as stale:
            submit.click()
        assert stale.value.status == 409, stale.value.status
        assert stale.value.request.post_data_json["project_epoch"] == old
        assert stale.value.json()["error"] == "PROJECT_CHANGED"
    else:
        change_project()
        page.evaluate("refresh()")
        page.wait_for_function("old => latest.project_epoch !== old", arg=old)
        submit.click()

    alert = loc("#projectError")
    expect(alert).to_contain_text("Dự án đã đổi" if language == "vi" else "Project changed")
    expect(alert).to_be_in_viewport(ratio=1)
    expect(loc("#title")).to_have_value("Incoming")
    expect(loc("#cancelBtn")).to_be_in_viewport(ratio=1)
    assert alert.bounding_box()["y"] + alert.bounding_box()["height"] <= submit.bounding_box()["y"]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    state = page.request.get(url + "/api/live").json()
    assert "Winner" in state["board_md"] and "Incoming" not in state["board_md"]
    assert not (workspace / "sample.txt").exists()
    kind = "upload" if upload else "create"
    page.screenshot(path=output / f"{kind}-stale-{language}-{width}.png", animations="disabled")
    loc("#cancelBtn").click()
    loc("#newBtn").click()
    if upload:
        loc("#zipPicker").set_input_files(archive)
    with page.expect_response(endpoint) as fresh:
        submit.click()
    assert fresh.value.request.post_data_json["project_epoch"] == state["project_epoch"]
    assert fresh.value.status == 200, fresh.value.text()
    expect(loc("#projectModal")).to_be_hidden()
    if upload:
        assert (workspace / "sample.txt").read_text() == "imported"
    print("CREATE_EPOCH_OK", language, width, kind, "fresh=200", flush=True)


def check(context, output, width, language, action, url, workspace, remote):
    page, peer = context.new_page(), context.new_page()
    errors = []
    for tab in (page, peer):
        tab.on("pageerror", lambda exc: errors.append(str(exc)))
        assert tab.goto(url).status == 200
        tab.wait_for_function("Number.isSafeInteger(latest.project_epoch)")
    loc = page.locator
    if language == "en":
        loc("#en").click()
    expect(loc("html")).to_have_attribute("lang", language)
    epoch = page.evaluate("latest.project_epoch")
    old_head = git(remote, "rev-parse", "main")
    draft = "Kiểm tra Pulse Monitor" if language == "vi" else "Check Pulse Monitor"
    loc("#humanInput").fill(draft)
    loc("#gitBtn").click()
    control = loc("#gitPullBtn" if action == "pull" else "#gitPushBtn")
    expect(control).to_be_enabled()
    loc("#gitToken").fill("local-test-input")
    loc("#gitPushBranch").fill("darkbox/old-tab")
    link = loc("#gitDownloadZip").get_attribute("href")
    assert link.endswith(f"?project_epoch={epoch}")

    def switch_first(route):
        # The first tab has already serialized its form. Deliver it only after
        # the second tab's project creation has completed on the server.
        try:
            status = peer.evaluate("""async () => (await fetch('/api/new-project', {
              method:'POST', headers:{'Content-Type':'application/json'},
              body: JSON.stringify({title:'Atlas',auto_run:false})
            })).status""")
            assert status == 200
        finally:
            route.continue_()

    endpoint = "**/api/git/" + action
    page.route(endpoint, switch_first, times=1)
    with page.expect_response(endpoint) as result:
        control.click()
    assert result.value.request.post_data_json["project_epoch"] == epoch
    assert result.value.status == 409 and result.value.json()["error"] == "PROJECT_CHANGED"
    expect(loc("#gitModal")).to_be_hidden()
    expect(loc("#gitToken")).to_have_value("")
    expect(loc("#gitRemoteUrl")).to_have_value("")
    page.wait_for_function("old => latest.project_epoch !== old", arg=epoch)
    expect(loc("#humanInput")).to_have_value(draft)
    assert git(remote, "rev-parse", "main") == old_head
    assert not git(remote, "branch", "--list", "darkbox/old-tab")
    assert not (workspace / "app.py").exists()
    assert page.request.get(url + link).status == 409

    field = loc("#humanInput")
    field.evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
    with page.expect_response("**/api/inject") as stale:
        loc("#noteBtn").click()
    assert stale.value.request.post_data_json["project_epoch"] == epoch
    assert stale.value.status == 409 and stale.value.json()["error"] == "PROJECT_CHANGED"
    notice = loc("#draftWarning")
    expect(notice).to_contain_text("bản nháp cũ" if language == "vi" else "old draft")
    expect(notice).to_be_in_viewport(ratio=1)
    expect(field).to_have_value(draft)
    expect(loc("#notice")).to_be_hidden()
    if language == "vi":
        expect(loc("#boardPane")).not_to_contain_text("Workspace is online")
    assert draft not in (workspace / "BOARD.md").read_text(encoding="utf-8")
    assert page.evaluate("""() => {
      const n = document.querySelector('#draftWarning'), box = n.getBoundingClientRect();
      return document.documentElement.scrollWidth <= innerWidth && n.scrollWidth <= n.clientWidth &&
        ['#noteBtn','#humanInput'].every(id=>{
          const el=document.querySelector(id), b=el.getBoundingClientRect();
          return el.scrollWidth <= el.clientWidth+1 && (b.top >= box.bottom || b.bottom <= box.top);
        });
    }""")
    if action == "push":
        page.screenshot(path=output / f"project-change-{language}-{width}.png", animations="disabled")
    field.clear()
    expect(notice).to_be_hidden()
    field.fill("Atlas v2")
    with page.expect_response("**/api/inject") as fresh:
        loc("#noteBtn").click()
    assert fresh.value.status == 200 and not fresh.value.json()["engine_started"]
    expect(field).to_have_value("")
    assert "Atlas v2" in (workspace / "BOARD.md").read_text(encoding="utf-8")
    check_creation(page, peer, url, workspace, output, language, width, action == "push")
    assert not errors, errors
    print("EPOCH_OK", language, width, action, "git=409 zip=409 draft=409 fresh=200", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("screenshots"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
        for language in ("vi", "en"):
            for width, height in ((1440, 900), (390, 844)):
                for action in ("pull", "push"):
                    with tempfile.TemporaryDirectory() as root, repository(Path(root)) as (ws, remote, url):
                        with browser.new_context(viewport=dict(width=width, height=height)) as context:
                            check(context, args.output, width, language, action, url, ws, remote)


if __name__ == "__main__":
    main()

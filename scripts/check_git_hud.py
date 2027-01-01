"""Browser self-trial for Git Sync. Requires Git, signed-out gh, Chromium and Playwright.

Run python3 -m scripts.check_git_hud from the checkout. Git's transport runs the
real upload-pack and receive-pack against a disposable bare repository. No
network, account login, or PR creation is needed to verify the compare link.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
from unittest.mock import patch
import zipfile

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.workspace import init_workspace
from scripts.check_hud_layout import serve


def git(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Trial", "-c", "user.email=trial@example.org", *args],
        cwd=path, check=True, capture_output=True, text=True,
    ).stdout.strip()


@contextmanager
def repository(root: Path):
    remote = root / "origin.git"
    seed = root / "seed"
    ws = root / "workspace"
    # Only two fixed local Git services can run. Never invoke SSH or a credential helper.
    transport = root / "transport.sh"
    transport.write_text("""#!/bin/sh
case "$*" in
    *"git-upload-pack 'example/pulse-monitor.git'") exec git upload-pack "$TRIAL_ORIGIN" ;;
    *"git-receive-pack 'example/pulse-monitor.git'") exec git receive-pack "$TRIAL_ORIGIN" ;;
    *) exit 2 ;;
esac
""", encoding="utf-8")
    env = dict(PATH=os.environ["PATH"], HOME=str(root), GIT_CONFIG_NOSYSTEM="1",
               GIT_SSH_COMMAND=f"sh {shlex.quote(str(transport))}", GIT_SSH_VARIANT="ssh",
               GIT_ALLOW_PROTOCOL="file:ssh", TRIAL_ORIGIN=str(remote), GH_NO_UPDATE_NOTIFIER="1")
    with patch.dict(os.environ, env, clear=True):
        git(root, "init", "--bare", "-b", "main", str(remote))
        git(root, "init", "-b", "main", str(seed))
        (seed / "app.py").write_text("version = 1\n", encoding="utf-8")
        git(seed, "add", "app.py")
        git(seed, "commit", "-m", "Pulse Monitor")
        git(seed, "push", str(remote), "main")
        git(root, "clone", "git" + "@github.com:example/pulse-monitor.git", str(ws))
        init_workspace(ws, root / "runs", root / "arsenal")
        # Leave the generated PROJECT_BRAIN.md untracked. Committing it first
        # hides the refusal of the first fast-forward pull.
        assert "PROJECT_BRAIN.md" in git(ws, "status", "--porcelain")
        (seed / "app.py").write_text("version = 2\n", encoding="utf-8")
        git(seed, "commit", "-am", "Pulse Monitor v2")
        git(seed, "push", str(remote), "main")
        opts = dict(name="Pulse Monitor", workspace_dir=ws, runs_archive_dir=root / "runs",
                    arsenal_dir=root / "arsenal", ops_room_dir=root / "ops", home_dir=root,
                    profiles_root=root / "profiles", backend="local", ui_language="vi")
        with serve("127.0.0.1", opts) as url:
            yield ws, remote, url


def trial(page, output: Path, width: int, ws: Path, remote: Path, url: str):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    loc = page.locator
    modal = loc("#gitModal")

    def shot(state: str, *controls: str):
        for selector in controls:
            expect(loc(selector)).to_be_in_viewport(ratio=1)
        overflow = page.evaluate("""() => Math.max(document.documentElement.scrollWidth - innerWidth,
          ...Array.from(document.querySelectorAll('#gitModal[open], #gitModal[open] .git-card, #gitModal[open] button, #gitModal[open] a'), el => el.scrollWidth-el.clientWidth))""")
        assert overflow <= 1, (state, width, overflow)
        page.screenshot(path=output / f"git-{state}-vi-{width}.png", animations="disabled")

    page.goto(url)
    loc("#vi").click()
    expect(loc("#gitBtn")).to_have_text("Đồng bộ Git")
    loc("#gitBtn").scroll_into_view_if_needed()
    shot("button", "#gitBtn")
    loc("#gitBtn").click()
    expect(loc("#gitHubLoginBtn")).to_be_visible()
    expect(loc("#gitPullBtn")).to_be_enabled()
    expect(loc("#gitPrLink")).to_be_hidden()
    for label in ("main", "Nhánh:", "Kho từ xa:", "Đã sửa:"):
        expect(loc("#gitMeta")).to_contain_text(label)
    loc("#gitPullBtn").scroll_into_view_if_needed()
    expect(loc("#gitRemoteUrl")).to_have_value("")
    for selector in ("#startRunBtn", "#compose button.primary", "#judgeBtn"):
        expect(loc(selector)).to_be_disabled()
    shot("sync", "#gitHubLoginBtn", "#gitPullBtn")
    if width >= 1440:
        for selector in ("#gitToken", "#gitPushBtn", "#gitDownloadZip"):
            expect(loc(selector)).to_be_in_viewport(ratio=1)
    with page.expect_response("**/api/git/pull") as pull:
        loc("#gitPullBtn").click()
    assert pull.value.ok and pull.value.json()["updated"], pull.value.text()
    assert (ws / "app.py").read_text(encoding="utf-8") == "version = 2\n"
    expect(loc("#gitBanner")).to_contain_text("GIT SYNC")
    modal.evaluate("el => el.scrollTop=0")
    expect(loc("#gitHubLoginBtn")).to_be_visible()
    shot("pulled", "#gitBanner")
    (ws / ".env.staging").write_bytes(b"TEST=local")
    (ws / "feature.py").write_bytes(b"enabled = True\n")
    loc("#gitUsePrBranch").click()
    expect(loc("#gitPushBranch")).to_have_value(re.compile("^darkbox/sync-"))
    loc("#gitPushBranch").fill("darkbox/hud-trial")
    loc("#gitCommitMsg").fill("Pulse Monitor v3")
    modal.evaluate("el => el.scrollTop=el.scrollHeight")
    shot("export", "#gitDownloadZip", "#gitPushBtn", "#gitToken", "#closeGitBtn")
    assert loc("#gitToken").evaluate("""el=>{
      const ctx=document.createElement('canvas').getContext('2d');
      ctx.font=getComputedStyle(el).font;
      return ctx.measureText(el.placeholder).width<=el.clientWidth-26;
    }""")
    with page.expect_download() as download:
        loc("#gitDownloadZip").click()
    with zipfile.ZipFile(download.value.path()) as archive:
        assert set(archive.namelist()) == {"app.py", "feature.py", "PROJECT_BRAIN.md"}, archive.namelist()
        assert archive.read("feature.py") == (ws / "feature.py").read_bytes()
    hook = ws / ".git/hooks/pre-commit"
    hook.write_bytes(b"#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    with page.expect_response("**/api/git/push") as failed:
        loc("#gitPushBtn").click()
    assert failed.value.status == 400 and "Git commit failed" in failed.value.json()["error"]
    assert git(remote, "branch", "--list", "darkbox/hud-trial") == ""
    expect(loc("#gitBanner")).to_have_class(re.compile("warn"))
    expect(loc("#gitPrLink")).to_be_hidden()
    expect(loc("#gitBanner")).to_be_in_viewport(ratio=1)
    hook.unlink()
    with page.expect_response("**/api/git/push") as push:
        loc("#gitPushBtn").click()
    assert push.value.ok and push.value.json()["committed"], push.value.text()
    assert git(remote, "show", "darkbox/hud-trial:feature.py") == "enabled = True"
    assert git(remote, "ls-tree", "-r", "--name-only", "darkbox/hud-trial").splitlines() == [
        "PROJECT_BRAIN.md", "app.py", "feature.py"]
    expect(loc("#gitPrLink")).to_have_attribute(
        "href", "https://github.com/example/pulse-monitor/compare/darkbox/hud-trial?expand=1")
    expect(loc("#gitHubLoginBtn")).to_be_visible()
    shot("pr", "#gitBanner", "#gitPrLink")
    loc("#closeGitBtn").click()
    expect(modal).to_be_hidden()
    assert not errors, errors
    print(width, "pull=200 zip=3 files commit_failure=400 push=200 PR link verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("screenshots"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium"))
    args = parser.parse_args()
    if not shutil.which("gh"):
        raise SystemExit("ACTION_NEEDED: Install GitHub CLI (gh) to verify the sign-in button.")
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
        for width, height in ((1440, 900), (390, 844), (1920, 1080)):
            with tempfile.TemporaryDirectory() as tmp, repository(Path(tmp)) as (ws, remote, url):
                page = browser.new_page(viewport=dict(width=width, height=height))
                try:
                    trial(page, args.output, width, ws, remote, url)
                finally:
                    page.close()


if __name__ == "__main__":
    main()

"""Exercise download rejection and recovery through the demo CLI without accounts."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import zipfile

from playwright.sync_api import expect, sync_playwright


def check(page, url, workspace, output, lang, width):
    errors, downloads = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("download", downloads.append)
    assert page.goto(url).ok
    loc = page.locator
    expect(loc("#foundryName")).to_have_text("Pulse Monitor")
    loc("#" + lang).click()
    expect(loc("html")).to_have_attribute("lang", lang)
    loc("#gitBtn").click()
    banner = loc("#gitBanner")
    expect(banner).to_contain_text("mô phỏng" if lang == "vi" else "Demo preview")
    expect(loc("#gitCommits")).to_contain_text("Dự án mô phỏng" if lang == "vi" else "Demo preview workspace")
    link = loc("#gitDownloadZip")
    path = workspace / "notes.txt"
    path.write_bytes(b"notes\n\nghp_" + b"Z" * 30)
    statuses = []
    page.on("response", lambda r: statuses.append(r.status) if "/api/workspace/download.zip" in r.url else None)
    link.click()
    expect(banner).to_contain_text("Đã chặn tải ZIP" if lang == "vi" else "ZIP download blocked")
    expect(banner).to_be_in_viewport(ratio=1)
    expect(banner).to_contain_text("notes.txt · " + ("dòng 3" if lang == "vi" else "line 3"))
    assert statuses == [400], statuses
    assert "ZZZZ" not in banner.inner_text() and not downloads
    assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
      ['gitModal','gitBanner','gitDownloadZip'].every(id=>{
        const el=document.getElementById(id);
        return el.scrollWidth<=el.clientWidth+1;
      })""")
    page.screenshot(path=output / f"zip-blocked-{lang}-{width}.png", animations="disabled")
    path.write_bytes(b"ready")
    with page.expect_download() as download:
        link.click()
    assert download.value.suggested_filename.endswith(".zip")
    with zipfile.ZipFile(download.value.path()) as zf:
        assert zf.read("notes.txt") == b"ready"
        assert "pulse.py" in zf.namelist()
        assert all(".aws" not in name for name in zf.namelist())
    expect(banner).not_to_have_class("acc-banner warn")
    assert statuses == [400, 200], statuses
    assert len(downloads) == 1 and not errors, (downloads, errors)
    print("ZIP_HUD_OK", lang, width, "blocked=400 retry=200 downloads=1 errors=[]", flush=True)


def check_wheel_mcp(browser, url, output, home, env):
    """Exercise the exact demo config copied from an installed wheel."""
    page = browser.new_page(permissions=["clipboard-read", "clipboard-write"])
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    loc = page.locator
    try:
        assert page.goto(url).ok
        loc("#vi").click()
        expect(loc("#foundryName")).to_have_text("Pulse Monitor")
        for width, height in ((1440, 900), (390, 844)):
            page.set_viewport_size(dict(width=width, height=height))
            loc("#mcpBtn").click()
            expect(loc("#mcpCode")).to_contain_text("--demo")
            expect(loc("#copyConfig")).to_be_in_viewport(ratio=1)
            loc("#copyConfig").click()
            expect(loc("#copyStatus")).to_have_text("Đã sao chép")
            for control in ("#mcpTitle", "#copyConfig", "#copyStatus", "#mcpModal [data-close]"):
                expect(loc(control)).to_be_in_viewport(ratio=1)
            assert loc("#mcpModal").evaluate("el=>el.scrollWidth<=el.clientWidth && el.scrollHeight<=el.clientHeight+1")
            copied = json.loads(page.evaluate("navigator.clipboard.readText()"))
            spec = copied["mcpServers"]["darkbox"]
            assert spec == {"command": sys.executable, "args": ["-m", "darkbox_foundry.cli", "mcp", "--demo"]}
            request = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                       "params": {"protocolVersion": "2025-06-18"}}
            reply = subprocess.run([spec["command"], *spec["args"]], env=env, cwd=home, timeout=15,
                                   check=True, input=json.dumps(request) + "\n", text=True, capture_output=True)
            assert json.loads(reply.stdout)["result"]["protocolVersion"] == "2025-06-18"
            page.screenshot(path=output / f"mcp-modal-vi-{width}.png", animations="disabled")
            loc("#mcpModal [data-close]").click()
            assert not errors, errors
            print("MCP_WHEEL_OK", width, "clipboard=verified initialize=2025-06-18 errors=[]", flush=True)
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, help="Install this release in a temporary directory and run its foundry entry point")
    parser.add_argument("--mcp-output", type=Path, help="Also check and capture the installed wheel MCP config")
    parser.add_argument("--output", type=Path, default=Path("screenshots"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium"))
    args = parser.parse_args()
    if args.mcp_output and not args.wheel:
        parser.error("--mcp-output requires --wheel")
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="zip-hud-") as home:
        env = dict(PATH=os.environ["PATH"], HOME=home, USERPROFILE=home, TMPDIR=home,
                   TEMP=home, TMP=home, PYTHONNOUSERSITE="1")
        if os.name == "nt":
            env["SystemRoot"] = os.environ["SystemRoot"]
        if args.wheel:
            target = Path(home) / "installed"
            subprocess.run([sys.executable, "-m", "pip", "install", "--no-index", "--no-deps",
                            "--target", str(target), str(args.wheel.resolve(strict=True))],
                           cwd=home, env=env, check=True, timeout=60)
            env["PYTHONPATH"] = str(target)
            command = [str(target / ("Scripts/foundry.exe" if os.name == "nt" else "bin/foundry"))]
            version = subprocess.check_output([*command, "--version"], cwd=home, env=env, text=True, timeout=10)
            assert version.strip() == "darkbox-foundry " + args.wheel.name.split("-")[1], version
            print("WHEEL_CLI_OK", version.strip(), flush=True)
        else:
            env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
            command = [sys.executable, "-m", "darkbox_foundry.cli"]
        with subprocess.Popen([*command, "demo", "--port", "0"],
                              cwd=home, env=env, stdout=subprocess.PIPE, text=True) as proc:
            try:
                first = proc.stdout.readline()
                url = proc.stdout.readline().removeprefix("Open: ").strip()
                assert url.startswith("http://127.0.0.1:"), (first, url)
                workspace, = Path(home).glob("foundry-demo-*/workspace")
                private = workspace / "infra/.aws/credentials"
                private.parent.mkdir(parents=True)
                private.write_bytes(b"fixture")
                with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
                    if args.mcp_output:
                        args.mcp_output.mkdir(parents=True, exist_ok=True)
                        check_wheel_mcp(browser, url, args.mcp_output, home, env)
                    for lang in ("vi", "en"):
                        for width, height in ((1440, 900), (390, 844), (1920, 1080)):
                            page = browser.new_page(viewport=dict(width=width, height=height))
                            try:
                                check(page, url, workspace, args.output, lang, width)
                            finally:
                                page.close()
            finally:
                if proc.poll() is None:
                    if os.name == "posix":
                        proc.send_signal(signal.SIGINT)
                    else:
                        proc.terminate()
                    try:
                        proc.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()


if __name__ == "__main__":
    main()

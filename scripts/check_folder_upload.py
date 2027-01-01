"""Exercise actual file selection, outbound HTTP payload and import with temporary data."""
import argparse
import base64
import io
from pathlib import Path
import shutil
import struct
import tempfile
import zipfile

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.workspace import _FORBIDDEN_IMPORT_NAMES, init_workspace
from scripts.check_hud_layout import serve


def trial(page, session, root, output, lang, width, height):
    project = root / "Pulse"
    private = root / ".AWS"
    private.mkdir()
    (private / "data").write_bytes(b"hidden")
    public = {"app.py": b"pass", "src/.ssh-guide/usage.md": b"hello", ".env.example": b"KEY="}
    excluded = [f"src/{name}/user/data" for name in _FORBIDDEN_IMPORT_NAMES]
    excluded += [".aws/credentials", ".SSH/config", "src/.DoCker/x", ".env.test", "x.KEY",
                 "config.pem", "src/.env.example/config", "id_ed25519", "node_modules/test.js"]
    for name in [*public, *excluded]:
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(public.get(name, b"hidden"))
    work = root / "workspace"
    opts = dict(name="Home", workspace_dir=work, runs_archive_dir=root / "runs",
                arsenal_dir=root / "arsenal", ops_room_dir=root / "ops", profiles_root=root / "profiles",
                home_dir=root, ui_language=lang)
    init_workspace(work, opts["runs_archive_dir"], opts["arsenal_dir"])
    requests = []
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda req: requests.append(req.post_data_json)
            if "/api/new-project" in req.url and req.method == "POST" else None)
    page.add_init_script("""window.readPaths = [];
        const read = File.prototype.arrayBuffer;
        File.prototype.arrayBuffer = function(){
            window.readPaths.push(this.webkitRelativePath || this.name);
            return read.call(this);
        };""")
    loc = page.locator

    def choose(path, selector="#pickFolderBtn"):
        with page.expect_file_chooser() as picker:
            loc(selector).click()
        picker.value.set_files(path)

    def shot(state, selector):
        expect(loc(selector)).to_be_in_viewport(ratio=1)
        overflow = page.evaluate("""() => Math.max(document.documentElement.scrollWidth - innerWidth,
            ...['#projectModal','#projectForm','.upload-row','#uploadPicked'].map(
                key=>{const e=document.querySelector(key);return e.scrollWidth-e.clientWidth}))""")
        assert overflow <= 1, overflow
        assert page.evaluate("innerWidth") == width
        data = base64.b64decode(session.send("Page.captureScreenshot")["data"])
        assert struct.unpack(">II", data[16:24]) == (width, height)
        (output / f"folder-{state}-{lang}-{width}.png").write_bytes(data)

    with serve("127.0.0.1", opts) as url:
        page.goto(url)
        loc("#" + lang).click()
        loc("#newBtn").click()
        choose(project)
        expect(loc("#uploadPicked")).to_be_visible()
        with page.expect_response("**/api/new-project-upload") as reply:
            loc("#projectForm .primary").click()
        assert reply.value.status == 200, reply.value.status
        sent = {f["path"]: base64.b64decode(f["b64"]) for f in requests[0]["files"]}
        expected = {"Pulse/" + k: v for k, v in public.items()}
        assert sent == expected, ("unexpected HTTP paths", set(sent) ^ set(expected))
        assert sorted(page.evaluate("readPaths")) == sorted(expected)
        assert all((work / name).read_bytes() == data for name, data in public.items())
        expect(loc("#projectModal")).to_be_hidden()
        loc("#newBtn").click()
        loc("#title").fill("Pulse")
        choose(private)
        error = "Không có tệp" if lang == "vi" else "No eligible files"
        expect(loc("#uploadLabel")).to_contain_text(error)
        expect(loc("#projectForm .primary")).to_be_disabled()
        expect(loc("#projectForm .primary")).to_have_css("background-image", "none")
        loc("#title").press("Enter")
        assert len(requests) == 1 and sorted(page.evaluate("readPaths")) == sorted(expected)
        shot("blocked", "#uploadPicked")
        choose(project)
        expect(loc("#uploadLabel")).to_contain_text("3 tệp" if lang == "vi" else "3 files")
        expect(loc("#projectForm .primary")).to_be_enabled()
        shot("ready", "#uploadPicked")
        loc("#clearUploadBtn").click()
        expect(loc("#uploadPicked")).to_be_hidden()
        source = root / "Pulse.zip"
        with zipfile.ZipFile(source, "w") as z:
            z.writestr("pulse/notes.txt", "zip trial")
        choose(source, "#pickZipBtn")
        with page.expect_response("**/api/new-project-upload") as reply:
            loc("#projectForm .primary").click()
        assert reply.value.status == 200 and len(requests) == 2
        assert (work / "notes.txt").read_bytes() == b"zip trial"
        expect(loc("#projectModal")).to_be_hidden()
        loc("#gitBtn").click()
        with page.expect_download() as download:
            loc("#gitDownloadZip").click()
        with zipfile.ZipFile(io.BytesIO(download.value.path().read_bytes())) as z:
            assert z.read("notes.txt") == b"zip trial"
        assert not errors, errors
        print("FOLDER_UPLOAD_OK", lang, width, f"excluded={len(excluded)} sent=3 private_reads=0 zip=200 errors=[]")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("screenshots"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser, args=["--window-size=1440,900"]) as browser:
        for width, height in ((1440, 900), (390, 844), (1920, 1080)):
            for lang in ("vi", "en"):
                with tempfile.TemporaryDirectory() as tmp:
                    # Chromium needs a desktop-sized native window for its directory
                    # chooser. Emulate just the page viewport, including 390px mobile.
                    page = browser.new_page(no_viewport=True, reduced_motion="reduce")
                    session = page.context.new_cdp_session(page)
                    session.send("Emulation.setDeviceMetricsOverride",
                                 dict(width=width, height=height, deviceScaleFactor=1, mobile=False))
                    assert page.evaluate("[innerWidth, innerHeight]") == [width, height]
                    try:
                        trial(page, session, Path(tmp), args.output, lang, width, height)
                    finally:
                        page.close()


if __name__ == "__main__":
    main()

"""Capture OAuth consent from a local, disposable demo without granting access."""
import base64
import hashlib
from pathlib import Path
import secrets
import shutil
import tempfile
import threading
from urllib.parse import parse_qs, urlencode, urlsplit

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.web import create_hud_server


def check(browser, base, output):
    page = browser.new_page(locale="en-US")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append((message.text, message.location)) if message.type == "error" else None)
    redirect = "https://example.com/callback"
    registration = page.request.post(base + "/oauth/register", data={
        "client_name": "Atlas", "redirect_uris": [redirect],
        "token_endpoint_auth_method": "client_secret_post",
    })
    assert registration.status == 201, registration.status
    challenge = base64.urlsafe_b64encode(hashlib.sha256(secrets.token_bytes(48)).digest())
    params = dict(client_id=registration.json()["client_id"], redirect_uri=redirect,
                  response_type="code", scope="mcp", state=secrets.token_urlsafe(),
                  code_challenge=challenge.rstrip(b"=").decode(), code_challenge_method="S256")
    for lang in ("en", "vi"):
        # Keep the existing English filenames and test explicit Vietnamese on an English browser.
        vi = lang == "vi"
        query = urlencode({**params, "lang": "vi"} if vi else params)
        assert page.goto(base + "/oauth/authorize?" + query).status == 200
        expect(page.locator("html")).to_have_attribute("lang", lang)
        expect(page.locator("h1")).to_have_text(
            "Cấp quyền truy cập MCP DarkBox Foundry" if vi else "DarkBox Foundry MCP Access")
        expect(page.locator(".deny")).to_have_text("Từ chối" if vi else "Deny")
        expect(page.locator(".approve")).to_have_text("Cấp quyền & Kết nối" if vi else "Authorize & Connect")
        field = page.locator("#operator_token")
        expect(field).to_have_attribute("type", "password")
        expect(field).to_have_value("")
        expect(page.locator(".meta")).to_contain_text("Atlas")
        expect(page.locator(".meta")).to_contain_text("example.com")
        for width, height in ((1440, 900), (390, 844)):
            page.set_viewport_size({"width": width, "height": height})
            for selector in ("form", "#operator_token", ".deny", ".approve"):
                expect(page.locator(selector)).to_be_in_viewport(ratio=1, timeout=1500)
            assert page.evaluate("""() => {
                const deny = document.querySelector('.deny').getBoundingClientRect();
                const allow = document.querySelector('.approve').getBoundingClientRect();
                const singleLine = el => {
                    const range = document.createRange();
                    range.selectNodeContents(el);
                    return range.getClientRects().length === 1;
                };
                return [...document.querySelectorAll('button, .hint code')].every(singleLine) &&
                    (innerWidth < 600 || singleLine(document.querySelector('h1'))) &&
                    deny.right < allow.left && document.documentElement.scrollWidth === innerWidth &&
                    [...document.querySelectorAll('form, .meta, label, .hint, button')].every(el =>
                        el.scrollWidth <= el.clientWidth + 1);
            }"""), (lang, width)
            prefix = "oauth-consent-vi" if vi else "oauth-consent"
            page.screenshot(path=output / f"{prefix}-{width}.png")
            print(f"OAUTH_CONSENT_OK lang={lang} width={width} register=201 authorize=200")

        # Exercise rejection without leaving the disposable server or following the callback.
        form = page.locator("form").evaluate("el => Object.fromEntries(new FormData(el))")
        denied = page.request.post(base + "/oauth/authorize", form={**form, "decision": "deny"},
                                   max_redirects=0)
        assert denied.status in (302, 303), denied.status
        callback = urlsplit(denied.headers["location"])
        assert callback._replace(query="").geturl() == redirect
        assert parse_qs(callback.query) == {"error": ["access_denied"], "state": [params["state"]]}
        invalid = page.request.post(base + "/oauth/authorize",
                                    form={**form, "decision": "approve", "operator_token": "invalid"})
        assert invalid.status == 403
        assert ("Mã MCP DarkBox không hợp lệ." if vi else "Invalid DarkBox MCP token.") in invalid.text()
        print(f"OAUTH_REJECT_OK lang={lang} denied={denied.status} invalid={invalid.status}")
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    output = Path("screenshots")
    output.mkdir(exist_ok=True)
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    with tempfile.TemporaryDirectory() as td, sync_playwright() as pw, pw.chromium.launch(executable_path=chrome) as browser:
        with create_hud_server(host="127.0.0.1", port=0, mcp_token=secrets.token_urlsafe(), **prepare_demo(Path(td))) as server:
            worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
            worker.start()
            try:
                check(browser, f"http://127.0.0.1:{server.server_port}", output)
            finally:
                server.shutdown()
                worker.join(5)

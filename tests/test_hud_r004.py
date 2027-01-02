"""R004 regression tests for HUD/MCP UX fixes (#B1-#B5), switch epoch/timeout (#B7, #B9), and zero-agent locking (#B10)."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from darkbox_foundry import accounts, advisor
from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.hud import HUD_HTML
from darkbox_foundry.judge import _collect_screenshots, _prepare_trial_view
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import init_workspace

REPO_ROOT = Path(__file__).resolve().parents[1]
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class HudR004ContractAndApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="foundry-hud-r004-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _serve(self, host: str = "127.0.0.1", **opts):
        server = create_hud_server(
            host=host,
            port=0,
            home_dir=self.root / "home",
            profiles_root=self.root / "profiles",
            **opts,
        )
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return f"http://{host}:{server.server_port}"

    def _call(self, url: str, body: dict | None = None, **headers):
        data = None if body is None else json.dumps(body).encode("utf-8")
        hdrs = dict(headers)
        if data is not None:
            hdrs.setdefault("Content-Type", "application/json")
        req = Request(url, data=data, headers=hdrs)
        try:
            with urlopen(req, timeout=15) as resp:
                return resp.status, resp.read().decode("utf-8", "replace")
        except HTTPError as exc:
            return exc.code, exc.read().decode("utf-8", "replace")

    def test_b1_b2_b3_b4_b5_b7_b9_b10_hud_contracts_and_vi_translations(self) -> None:
        # #B1: checked checkbox renders an explicit SVG checkmark, not the old hollow box
        self.assertIn("data:image/svg+xml", HUD_HTML[HUD_HTML.index('#accountsModal input[type="checkbox"]:checked'):HUD_HTML.index('#accountsModal input[type="radio"]:checked')])
        self.assertNotIn("box-shadow:inset 0 0 0 3px #222325", HUD_HTML)
        self.assertIn("Applies and saves immediately to foundry.toml (separate from Save Roles / Cancel below).", HUD_HTML)
        self.assertIn("Áp dụng và lưu ngay vào foundry.toml (tách riêng với nút Lưu vai trò / Hủy bên dưới).", HUD_HTML)

        # #B2: cooldown is NEVER translated as "ĐANG CHỜ" / "Đang chờ"
        self.assertIn("'COOLDOWN':'CHỜ HỒI'", HUD_HTML)
        self.assertNotIn("'COOLDOWN':'ĐANG CHỜ'", HUD_HTML)
        self.assertNotIn("'Cooling down':'Đang chờ'", HUD_HTML)
        self.assertNotIn("'Cooldown':'Đang chờ'", HUD_HTML)
        self.assertIn("'Auto-benched · cooling down':'Tự tạm rút · chờ hồi'", HUD_HTML)

        # #B3: MCP remote token guidance, empty button hiding, private HUD warning, local PYTHONPATH copy
        self.assertIn('<button id="reveal" hidden disabled>Reveal</button><button id="copyToken" hidden disabled>Copy token</button>', HUD_HTML)
        self.assertIn('id="mcpTokenHelp"', HUD_HTML)
        self.assertIn("ops_room/mcp.token", HUD_HTML)
        self.assertIn("FOUNDRY_MCP_TOKEN", HUD_HTML)
        self.assertIn("Keep the unauthenticated HUD private", HUD_HTML)
        self.assertIn("Giữ HUD không đăng nhập ở mạng riêng", HUD_HTML)
        for warning in ("Keep the unauthenticated HUD private", "Giữ HUD không đăng nhập ở mạng riêng"):
            text = HUD_HTML.split(warning, 1)[1].split("<", 1)[0].split("'", 1)[0]
            for path in ("/mcp", "/.well-known/oauth-*", "/oauth/*"):
                self.assertIn(path, text)
        self.assertIn("latest.mcp_stdio&&latest.mcp_stdio.env&&latest.mcp_stdio.env.PYTHONPATH", HUD_HTML)

        # #B4: inline code formatting, no Codex fallback for opencode, no judge_backend in warning
        self.assertIn("const fmtInlineCode=s=>esc(tr(String(s||''))).replace(/\\x60([^\\x60\\n]+)\\x60/g,'<code>$1</code>');", HUD_HTML)
        self.assertIn("const defaultUrl=ad==='codex'?'https://auth.openai.com/codex/device':(ad==='grok'?'https://accounts.x.ai/oauth2/device':'');", HUD_HTML)
        self.assertNotIn("Hãy đặt judge_backend thành docker", HUD_HTML)

        # #B5: council pill hidden when empty, Git Sync VI remote HTTPS label
        self.assertIn("#councilPill:empty{display:none}", HUD_HTML)
        self.assertIn("$('councilPill').hidden=!v.layer1;", HUD_HTML)
        self.assertIn("'Remote HTTPS URL (optional if origin is already set)':'URL HTTPS kho từ xa (bỏ trống nếu đã có origin)'", HUD_HTML)
        self.assertNotIn("URL GitHub HTTPS", HUD_HTML)

        # #B7 & #B9: switchModal captures & posts project_epoch, guards queued close, and translates timeout codes
        self.assertIn("switchEpoch=latest.project_epoch;", HUD_HTML)
        self.assertIn("if($('switchModal').open)return;", HUD_HTML)
        self.assertIn("post('switch',{run_name:modal.dataset.run,mode,project_epoch:switchEpoch})", HUD_HTML)
        self.assertIn("ACTIVE_RUN_STOP_TIMEOUT:'Stop requested, but the active turn is still finishing. Retry or open a separate box.'", HUD_HTML)

        # #B10: build controls require >= 2 builders with at least one signed-in/custom builder; noteBtn stays enabled
        self.assertIn("const canBuild=gate.demo||(d.builders.length>=2&&d.builders.some(available));", HUD_HTML)
        self.assertIn("$('noteBtn').disabled=false;", HUD_HTML)

        # Verify tr() via real Node execution for key VI mappings
        node = shutil.which("node")
        self.assertIsNotNone(node)
        tr_match = re.search(r"(const vi=\{[\s\S]*?\nfunction tr\(s\)\{[\s\S]*?\n\})", HUD_HTML)
        self.assertIsNotNone(tr_match)
        js = (
            "const document = {documentElement: {lang: 'vi'}};\n"
            + tr_match.group(1)
            + "\n"
            + """
const inputs = [
  'COOLDOWN', 'Cooldown', 'Cooling down', 'Auto-benched · cooling down', 'Pending',
  'Cooldown · 4h59m',
  'Stop requested, but the active turn is still finishing. Retry or open a separate box.',
  'ACTIVE_RUN_STOP_TIMEOUT',
  'Project changed. Command canceled. Check the project before trying again.',
  'Waiting for sign-in…',
  'none',
  '(detached)',
  'Remote HTTPS URL (optional if origin is already set)',
  '⚠ OpenCode lacks a native read-only CLI flag and cannot run as a Host Zone 2 Judge. Switch Zone 2 Judges to Docker below or pick another provider.',
  'Applies and saves immediately to foundry.toml (separate from Save Roles / Cancel below).',
];
process.stdout.write(JSON.stringify(Object.fromEntries(inputs.map(k => [k, tr(k)]))));
"""
        )
        out = json.loads(subprocess.check_output([node, "-"], input=js, text=True, encoding="utf-8", timeout=15))
        self.assertEqual(out["COOLDOWN"], "CHỜ HỒI")
        self.assertEqual(out["Cooldown"], "Chờ hồi hạn mức")
        self.assertEqual(out["Cooling down"], "Chờ hồi hạn mức")
        self.assertEqual(out["Auto-benched · cooling down"], "Tự tạm rút · chờ hồi")
        self.assertEqual(out["Pending"], "Đang chờ")
        self.assertEqual(out["Cooldown · 4h59m"], "Chờ hồi · 4g59p")
        self.assertNotIn("ACTIVE_RUN_STOP_TIMEOUT", out["ACTIVE_RUN_STOP_TIMEOUT"])
        self.assertIn("yêu cầu dừng", out["Stop requested, but the active turn is still finishing. Retry or open a separate box."])
        self.assertEqual(out["Project changed. Command canceled. Check the project before trying again."], "Dự án đã đổi. Đã hủy lệnh. Hãy kiểm tra dự án trước khi thử lại.")
        self.assertEqual(out["Waiting for sign-in…"], "Chờ đăng nhập…")
        self.assertEqual(out["none"], "chưa có")
        self.assertEqual(out["(detached)"], "(tách nhánh)")
        self.assertEqual(out["Remote HTTPS URL (optional if origin is already set)"], "URL HTTPS kho từ xa (bỏ trống nếu đã có origin)")
        self.assertNotIn("judge_backend", out["⚠ OpenCode lacks a native read-only CLI flag and cannot run as a Host Zone 2 Judge. Switch Zone 2 Judges to Docker below or pick another provider."])
        self.assertIn("lưu ngay", out["Applies and saves immediately to foundry.toml (separate from Save Roles / Cancel below)."])

    def test_b4_b5_b3_backend_opencode_advisor_and_oauth_consent_en_vi(self) -> None:
        # #B5(1): Advisor demo label points to Accounts & Roles, not hand-editing [advisor]
        self.assertIn("Accounts & Roles", advisor.DEMO_LABEL)
        self.assertNotIn("configure [advisor] in foundry.toml", advisor.DEMO_LABEL)

        opts = prepare_demo(self.root / "demo")
        base = self._serve(mcp_token="r004-oauth-token-12345", **opts)

        # #B4: OpenCode demo login uses OpenCode URL and judge_warning omits raw judge_backend
        st_acc, raw_acc = self._call(base + "/api/accounts")
        self.assertEqual(st_acc, 200)
        acc = json.loads(raw_acc)
        oc = next(v for v in acc["vendors"] if v["adapter"] == "opencode")
        self.assertNotIn("judge_backend", oc["judge_warning"])
        self.assertIn("Docker", oc["judge_warning"])

        st_dev, raw_dev = self._call(
            base + "/api/accounts/connect",
            {"action": "device_login", "adapter": "opencode", "slot_dir": "~/.darkbox-profiles/opencode-main"},
        )
        self.assertEqual(st_dev, 200, raw_dev)
        sess = json.loads(raw_dev)["session"]
        self.assertEqual(sess["verification_url"], accounts.OPENCODE_DEVICE_URL)
        self.assertNotIn("openai.com", sess["verification_url"])

        # #B5(1): Demo advisor replies mention Accounts & Roles
        for ep, payload in (("/api/advisor", {"message": "Status?"}), ("/api/advisor/brief", {})):
            st_adv, raw_adv = self._call(base + ep, payload)
            self.assertEqual(st_adv, 200, raw_adv)
            reply = json.loads(raw_adv)["reply"]
            self.assertIn("Accounts & Roles", reply)
            self.assertNotIn("configure [advisor] in foundry.toml", reply)

        # #B3(1) + VI OAuth consent: token source hint in EN and VI
        redirect = "https://example.com/callback"
        st_reg, raw_reg = self._call(
            base + "/oauth/register",
            {"client_name": "Trial Client", "redirect_uris": [redirect], "token_endpoint_auth_method": "none"},
        )
        self.assertEqual(st_reg, 201, raw_reg)
        cid = json.loads(raw_reg)["client_id"]
        challenge = base64.urlsafe_b64encode(hashlib.sha256(b"verifier-0123456789abcdef0123456789abcdef").digest()).rstrip(b"=").decode()
        common = dict(client_id=cid, redirect_uri=redirect, response_type="code", scope="mcp",
                      state="s1", code_challenge=challenge, code_challenge_method="S256")

        st_en, html_en = self._call(base + "/oauth/authorize?" + urlencode(common))
        self.assertEqual(st_en, 200)
        self.assertIn('lang="en"', html_en)
        self.assertIn("ops_room/mcp.token", html_en)
        self.assertIn("FOUNDRY_MCP_TOKEN", html_en)

        st_vi, html_vi = self._call(base + "/oauth/authorize?" + urlencode({**common, "lang": "vi"}))
        self.assertEqual(st_vi, 200)
        self.assertIn('lang="vi"', html_vi)
        self.assertIn("Cấp quyền truy cập MCP DarkBox Foundry", html_vi)
        self.assertIn("ops_room/mcp.token", html_vi)
        self.assertIn("FOUNDRY_MCP_TOKEN", html_vi)

        # Accept-Language: vi header also selects Vietnamese
        st_hdr, html_hdr = self._call(base + "/oauth/authorize?" + urlencode(common), **{"Accept-Language": "vi-VN,vi;q=0.9"})
        self.assertEqual(st_hdr, 200)
        self.assertIn('lang="vi"', html_hdr)
        self.assertIn("Cấp quyền &amp; Kết nối", html_hdr)

    def test_r004_refreshed_screenshots_valid_and_in_trial_pack(self) -> None:
        expected = {
            "screenshots/login-codex-vi-1440.png": (1440, 900),
            "screenshots/login-codex-vi-390.png": (390, 844),
            "screenshots/login-grok-vi-1440.png": (1440, 900),
            "screenshots/login-grok-vi-390.png": (390, 844),
            "screenshots/login-agy-vi-1440.png": (1440, 900),
            "screenshots/login-agy-vi-390.png": (390, 844),
            "screenshots/login-opencode-vi-1440.png": (1440, 900),
            "screenshots/login-opencode-vi-390.png": (390, 844),
            "screenshots/mcp-http-vi-1440.png": (1440, 900),
            "screenshots/mcp-http-vi-390.png": (390, 844),
            "screenshots/runtime-panel-vi-1440.png": (1440, 900),
            "screenshots/runtime-panel-vi-390.png": (390, 844),
            "screenshots/zip-blocked-vi-1440.png": (1440, 900),
            "screenshots/zip-blocked-vi-390.png": (390, 844),
            "screenshots/zip-blocked-vi-1920.png": (1920, 1080),
            "screenshots/zip-blocked-en-1440.png": (1440, 900),
            "screenshots/zip-blocked-en-390.png": (390, 844),
            "screenshots/zip-blocked-en-1920.png": (1920, 1080),
            "screenshots/mcp-remote-en-1440.png": (1440, 900),
            "screenshots/mcp-remote-en-390.png": (390, 844),
            "screenshots/mcp-remote-vi-1440.png": (1440, 900),
            "screenshots/mcp-remote-vi-390.png": (390, 844),
            "screenshots/github-login-vi-1440.png": (1440, 900),
            "screenshots/github-login-vi-390.png": (390, 844),
            "screenshots/github-login-vi-1920.png": (1920, 1080),
            "screenshots/github-login-en-1440.png": (1440, 900),
            "screenshots/github-login-en-390.png": (390, 844),
            "screenshots/github-login-en-1920.png": (1920, 1080),
            "screenshots/start-stale-en-1440.png": (1440, 900),
            "screenshots/start-stale-en-390.png": (390, 844),
            "screenshots/start-stale-vi-1440.png": (1440, 900),
            "screenshots/start-stale-vi-390.png": (390, 844),
            "screenshots/oauth-consent-1440.png": (1440, 900),
            "screenshots/oauth-consent-390.png": (390, 844),
            "screenshots/oauth-consent-vi-1440.png": (1440, 900),
            "screenshots/oauth-consent-vi-390.png": (390, 844),
        }
        primary = _collect_screenshots(REPO_ROOT, limit=6)
        view, _attached, extra = _prepare_trial_view(self.root / "trial_ops", "HudR004", REPO_ROOT, primary)
        extra_set = set(extra)
        for rel, dims in expected.items():
            with self.subTest(screenshot=rel):
                src = REPO_ROOT / rel
                self.assertTrue(src.is_file(), f"Missing screenshot: {rel}")
                raw = src.read_bytes()
                self.assertTrue(raw.startswith(PNG_MAGIC), rel)
                self.assertGreater(len(raw), 8000, rel)
                self.assertEqual(struct.unpack(">II", raw[16:24]), dims, rel)
                self.assertIn(rel, extra_set, f"Not packaged into blind trial view: {rel}")
                self.assertEqual((view / rel).read_bytes(), raw, rel)
                if "oauth-consent-vi-" in rel:
                    english = view / rel.replace("consent-vi-", "consent-")
                    self.assertNotEqual(raw, english.read_bytes(), "Missing localized consent capture")

    def test_real_chromium_end_to_end_r004_blockers(self) -> None:
        chrome = shutil.which("google-chrome") or shutil.which("chromium") or "/opt/google/chrome/chrome"
        if not Path(chrome).exists():
            self.skipTest("Chrome/Chromium unavailable")
        try:
            from playwright.sync_api import expect, sync_playwright
        except ImportError:
            self.skipTest("Playwright unavailable")

        with sync_playwright() as pw, pw.chromium.launch(executable_path=chrome) as browser:
            # 1. Zero-builder and 1-builder live HUD: #B5(2) no red dash, #B3(1) remote MCP empty buttons hidden,
            #    #B10 run buttons disabled while Note only remains enabled and posts HTTP 200.
            ws = self.root / "zero_ws"
            init_workspace(ws, self.root / "zero_runs", self.root / "zero_ars", agent_count=0)
            token = secrets.token_urlsafe(32)
            base_zero = self._serve(
                host="127.0.0.2",
                workspace_dir=ws,
                runs_archive_dir=self.root / "zero_runs",
                arsenal_dir=self.root / "zero_ars",
                ops_room_dir=self.root / "zero_ops",
                backend="local",
                mcp_token=token,
                builders=[],
                judges=[],
            )
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            loc = page.locator
            try:
                page.goto(base_zero, wait_until="domcontentloaded")
                page.wait_for_function("Number.isSafeInteger(latest.project_epoch)")
                # #B5(2): No red dash when no review yet
                expect(loc("#councilBox")).to_contain_text("No review yet")
                expect(loc("#councilPill")).to_be_hidden()

                # #B10: 0 builders -> Send & Run, Start Run, Judge disabled; Note only enabled and works
                expect(loc("#startRunBtn")).to_be_disabled()
                expect(loc("#compose button.primary")).to_be_disabled()
                expect(loc("#judgeBtn")).to_be_disabled()
                expect(loc("#noteBtn")).to_be_enabled()
                loc("#humanInput").fill("Zero-agent note works")
                with page.expect_response("**/api/inject") as resp:
                    loc("#noteBtn").click()
                self.assertEqual(resp.value.status, 200)
                self.assertIn("Zero-agent note works", (ws / "BOARD.md").read_text(encoding="utf-8"))

                # #B3(1): Remote HTTP MCP modal hides Reveal/Copy token when empty, shows token hint & HUD warning
                loc("#mcpBtn").click()
                loc("#remoteMode").click()
                expect(loc("#reveal")).to_be_hidden()
                expect(loc("#copyToken")).to_be_hidden()
                expect(loc("#mcpTokenHelp")).to_contain_text("ops_room/mcp.token")
                expect(loc("#remoteHint")).to_contain_text("Keep the unauthenticated HUD private")
                expect(loc("#remoteHint")).to_contain_text("/.well-known/oauth-*")
                expect(loc("#remoteHint")).to_contain_text("/oauth/*")
                # Fits 390x844 with zero overflow
                page.set_viewport_size({"width": 390, "height": 844})
                expect(loc("#copyConfig")).to_be_in_viewport(ratio=1)
                self.assertFalse(loc("#mcpModal").evaluate("el=>el.scrollWidth>el.clientWidth+1||el.scrollHeight>el.clientHeight+1"))
                loc("#mcpToken").fill("test-token-value")
                expect(loc("#reveal")).to_be_visible()
                expect(loc("#copyToken")).to_be_visible()
                loc("#mcpModal [data-close]").click()
                self.assertEqual(errors, [])
            finally:
                page.close()

            # 2. Benched quota card (#B2) in VI: banner says "Tự tạm rút · chờ hồi", never "Đang chờ"
            prof_root = self.root / "q_profiles"
            now = int(time.time())
            for name, h5, w7, reset in (("a1", 80, 70, None), ("a2", 40, 60, now + 18000)):
                p = prof_root / name
                (p / ".gemini").mkdir(parents=True, exist_ok=True)
                (p / ".gemini" / "oauth_creds.json").write_text(json.dumps({"email": f"{name}@example.com"}), encoding="utf-8")
                payload = {"h5_pct": h5, "week_pct": w7}
                if reset:
                    payload["cooldown_resets_at"] = reset
                    payload["exhausted"] = True
                (p / "quota_live.json").write_text(json.dumps(payload), encoding="utf-8")
            q_opts = prepare_demo(self.root / "q_demo")
            b1 = AgentSpec("Agent-01", "agy", str(prof_root / "a1"), model="Demo")
            b2 = AgentSpec("Agent-02", "agy", str(prof_root / "a2"), model="Demo")
            b2._active = 0
            q_opts.update(backend="local", builders=[b1, b2], judges=[], advisor=None)
            with patch.dict(os.environ, FOUNDRY_AGY_QUOTA_FILE="", FOUNDRY_GROK_QUOTA_FILE=""):
                base_q = self._serve(**q_opts)
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                q_errors: list[str] = []
                page.on("pageerror", lambda exc: q_errors.append(str(exc)))
                try:
                    page.goto(base_q, wait_until="domcontentloaded")
                    page.locator("#vi").click()
                    expect(page.locator("#quotaNotice")).to_be_visible()
                    expect(page.locator("#quotaDetails")).to_contain_text("Tự tạm rút · chờ hồi")
                    expect(page.locator("#quotaDetails")).not_to_contain_text("Đang chờ")
                    page.locator("#toggleBenched").click()
                    expect(page.locator("#agents .role-card.cooldown .state-pill")).to_have_text("TẠM RÚT")
                    self.assertEqual(q_errors, [])
                finally:
                    page.close()

            # 3. Demo two-tab stale switch (#B7) + VI ACTIVE_RUN_STOP_TIMEOUT translation (#B9)
            sw_opts = prepare_demo(self.root / "sw_demo")
            running = threading.Event()
            running.set()
            base_sw = self._serve(external_running=running, **sw_opts)
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            tab_a, tab_b = ctx.new_page(), ctx.new_page()
            sw_errors: list[str] = []
            for t in (tab_a, tab_b):
                t.on("pageerror", lambda exc: sw_errors.append(str(exc)))
                t.goto(base_sw, wait_until="domcontentloaded")
                t.wait_for_function("Number.isSafeInteger(latest.project_epoch)")
            try:
                tab_a.locator("#vi").click()
                expect(tab_a.locator("html")).to_have_attribute("lang", "vi")
                # Exercise the real timeout response. Shorten only this request's deadline.
                def short_deadline(route):
                    payload = dict(route.request.post_data_json, stop_timeout_sec=0.2)
                    route.continue_(post_data=json.dumps(payload))

                tab_a.route("**/api/switch", short_deadline, times=1)
                saved_val = tab_a.locator("#runSelect option[value]:not([value=''])").first.get_attribute("value")
                epoch_a = tab_a.evaluate("latest.project_epoch")
                tab_a.locator("#runSelect").select_option(saved_val)
                with tab_a.expect_response("**/api/switch") as timeout:
                    tab_a.locator("#stopSwitch").click()
                self.assertEqual(timeout.value.request.post_data_json["project_epoch"], epoch_a)
                self.assertEqual(timeout.value.status, 409)
                self.assertEqual(timeout.value.json()["error"], "ACTIVE_RUN_STOP_TIMEOUT")
                running.clear()
                expect(tab_a.locator("#switchError")).to_contain_text("Đã gửi yêu cầu dừng")
                expect(tab_a.locator("#switchError")).not_to_contain_text("ACTIVE_RUN_STOP_TIMEOUT")

                # #B7: Tab B creates a new project while Tab A still holds its old switchModal;
                # Tab A sends stale epoch_a (not Tab B's new epoch).
                res_b = tab_b.evaluate("""async () => (await fetch('/api/new-project', {
                  method: 'POST', headers: {'Content-Type': 'application/json'},
                  body: JSON.stringify({title: 'Tab B Project', auto_run: false})
                })).status""")
                self.assertEqual(res_b, 200)
                with tab_a.expect_response("**/api/switch") as stale_sw:
                    tab_a.locator("#stopSwitch").click()
                self.assertEqual(stale_sw.value.request.post_data_json["project_epoch"], epoch_a)
                self.assertEqual(stale_sw.value.status, 409)
                self.assertEqual(stale_sw.value.json()["error"], "PROJECT_CHANGED")
                expect(tab_a.locator("#switchModal")).to_be_hidden()
                expect(tab_a.locator("#foundryName")).to_have_text("Tab B Project")

                # A native dialog queues close. Reopen in the same task and wait
                # for that old event before using the new confirmation.
                fresh_epoch = tab_a.evaluate("""async value => {
                    const modal = document.getElementById('switchModal');
                    const select = document.getElementById('runSelect');
                    select.value = value;
                    select.dispatchEvent(new Event('change'));
                    const closed = new Promise(resolve => modal.addEventListener('close', resolve, {once:true}));
                    modal.close();
                    select.value = value;
                    select.dispatchEvent(new Event('change'));
                    await closed;
                    return latest.project_epoch;
                }""", saved_val)
                self.assertNotEqual(fresh_epoch, epoch_a)
                with tab_a.expect_response("**/api/switch") as retry:
                    tab_a.locator("#stopSwitch").click()
                self.assertEqual(retry.value.request.post_data_json.get("project_epoch"), fresh_epoch)
                self.assertEqual(retry.value.status, 200)
                self.assertEqual(retry.value.json()["activated"], saved_val)
                self.assertFalse((sw_opts["ops_room_dir"] / "PAUSE_FOUNDRY").exists())
                self.assertEqual(sw_errors, [])
            finally:
                ctx.close()


if __name__ == "__main__":
    unittest.main()

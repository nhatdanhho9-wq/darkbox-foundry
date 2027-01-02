"""R002 regression tests for HUD toast positioning/i18n/lifecycle (#B1-#B3), resume copy (#B6), and language-sync race (#P2-1/#P2-2/#P2-3/#P2-9)."""
from __future__ import annotations

import json
import pathlib
import re
import runpy
import shutil
import subprocess
import tempfile
import threading
import unittest

from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.hud import HUD_HTML
from darkbox_foundry.web import create_hud_server

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
GATE_PATH = REPO_ROOT / "skills/darkbox-ui-craft/scripts/ui_viewport_gate.py"


class HudToastAndPauseR002Tests(unittest.TestCase):
    def test_vi_translation_for_run_finished_resume_stages_and_p2_labels(self) -> None:
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required to verify HUD JS tr()")
        tr_match = re.search(r"(const vi=\{[\s\S]*?\nfunction tr\(s\)\{[\s\S]*?\n\})", HUD_HTML)
        self.assertIsNotNone(tr_match)
        js = (
            "const document = {documentElement: {lang: 'vi'}};\n"
            + tr_match.group(1)
            + """
const inputs = [
  'Run finished (95.8/100 · PASS).',
  'Run finished (74/100 · FAIL).',
  'Run finished (80/100).',
  'Council review finished (95.8/100).',
  'Council review finished (95.8/100) — updating Command Advisor brief…',
  'Resuming from Layer 1 Gate & Zone 2 Council…',
  'Resuming next builder round…',
  'Pause cleared. Ready to start a new run.',
  'TURN DONE',
  'Stop after merge',
  'Dismiss notification',
  'Dismiss',
];
process.stdout.write(JSON.stringify(Object.fromEntries(inputs.map(k => [k, tr(k)]))));
"""
        )
        out = json.loads(subprocess.check_output([node, "-"], input=js, text=True, encoding="utf-8", timeout=15))
        self.assertEqual(out["Run finished (95.8/100 · PASS)."], "Lượt chạy đã hoàn tất (95.8/100 · ĐẠT).")
        self.assertNotIn("PASS", out["Run finished (95.8/100 · PASS)."])
        self.assertEqual(out["Run finished (74/100 · FAIL)."], "Lượt chạy đã hoàn tất (74/100 · KHÔNG ĐẠT).")
        self.assertNotIn("FAIL", out["Run finished (74/100 · FAIL)."])
        self.assertEqual(out["Run finished (80/100)."], "Lượt chạy đã hoàn tất (80/100).")
        self.assertEqual(out["Council review finished (95.8/100)."], "Hội đồng đã chấm xong (95.8/100).")
        self.assertEqual(out["Resuming next builder round…"], "Đang tiếp tục vòng xây dựng kế tiếp…")
        self.assertEqual(out["Pause cleared. Ready to start a new run."], "Đã xóa cờ tạm dừng. Sẵn sàng chạy lượt mới.")
        self.assertEqual(out["TURN DONE"], "XONG LƯỢT")
        self.assertNotIn("✓", out["TURN DONE"])
        self.assertEqual(out["Stop after merge"], "Dừng sau hợp nhất")
        self.assertEqual(out["Dismiss notification"], "Đóng thông báo")
        self.assertEqual(out["Dismiss"], "Đóng")

    def test_real_dom_toast_lifecycle_overlap_bilingual_resume_and_lang_race(self) -> None:
        try:
            from playwright.sync_api import expect, sync_playwright
        except ImportError:
            self.skipTest("playwright not installed")
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        if not chrome:
            self.skipTest("chromium not installed")

        gate = runpy.run_path(str(GATE_PATH))
        with tempfile.TemporaryDirectory(prefix="foundry-hud-r002-") as td:
            root = pathlib.Path(td)
            opts = prepare_demo(root / "demo")
            server = create_hud_server(
                host="127.0.0.1",
                port=0,
                home_dir=root / "home",
                profiles_root=root / "profiles",
                **opts,
            )
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}"
            try:
                with sync_playwright() as pw, pw.chromium.launch(executable_path=chrome) as browser:
                    page = browser.new_page(viewport={"width": 1440, "height": 900})
                    errors: list[str] = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                    page.goto(url, wait_until="networkidle")
                    loc = page.locator

                    # 1. #B1 & #B2: Run-finished toast sits at bottom (never covers header or card tops),
                    # has high-contrast close button, switches EN <-> VI with zero English PASS/FAIL leak.
                    page.evaluate("tell('Run finished (95.8/100 · PASS).', {kind:'completion', duration:60000})")
                    expect(loc("#notice")).to_be_visible()
                    expect(loc("#notice .notice-text")).to_have_text("Run finished (95.8/100 · PASS).")
                    expect(loc("#notice .notice-close")).to_be_visible()

                    for width, height in ((1440, 900), (390, 844)):
                        page.set_viewport_size({"width": width, "height": height})
                        dom, low = gate["audit_page"](page, 4.5)
                        self.assertEqual(dom["overflowPx"], 0, f"overflow at {width}x{height}")
                        self.assertEqual(dom["overlayOverlaps"], [], f"toast overlapped controls at {width}x{height}: {dom['overlayOverlaps']}")
                        self.assertEqual(low, [], f"low contrast at {width}x{height}: {low}")

                    page.set_viewport_size({"width": 1440, "height": 900})
                    # Switch EN -> VI -> EN while toast is visible
                    with page.expect_response("**/api/settings/language"):
                        loc("#vi").click()
                    expect(loc("html")).to_have_attribute("lang", "vi")
                    expect(loc("#reports")).to_have_value("vi")
                    expect(loc("#notice .notice-text")).to_have_text("Lượt chạy đã hoàn tất (95.8/100 · ĐẠT).")
                    self.assertNotIn("PASS", loc("#notice").inner_text())

                    # #P2-2: Demo model chip uses sans font (not monospace) so Vietnamese 'Mẫu' renders cleanly
                    font_family = loc(".model-chip.is-demo").first.evaluate("el => getComputedStyle(el).fontFamily")
                    self.assertNotIn("monospace", font_family.lower())

                    with page.expect_response("**/api/settings/language"):
                        loc("#en").click()
                    expect(loc("#notice .notice-text")).to_have_text("Run finished (95.8/100 · PASS).")
                    expect(loc("#reports")).to_have_value("en")

                    # #B1: Opening any modal hides #notice behind backdrop
                    loc("#accountsBtn").click()
                    expect(loc("#accountsModal")).to_be_visible()
                    expect(loc("#notice")).to_be_hidden()
                    loc("#closeAccountsBtn").click()
                    expect(loc("#notice")).to_be_visible()

                    # Dismiss via × button and via Escape key
                    loc("#notice .notice-close").click()
                    expect(loc("#notice")).to_be_hidden()
                    page.evaluate("tell('Run finished (74/100 · FAIL).', {kind:'completion', duration:60000})")
                    expect(loc("#notice")).to_be_visible()
                    page.keyboard.press("Escape")
                    expect(loc("#notice")).to_be_hidden()

                    # 2. #B3 & #P2-3: Stale completion toast is cleared immediately on working, draining, paused;
                    # idle Judges reset stale prior elapsed_sec to 0.0s; Send & Run disables while running/paused (Note only stays enabled).
                    page.evaluate("""() => {
                      const base = structuredClone(latest);
                      tell('Run finished (95.8/100 · PASS).', {kind:'completion', duration:60000});
                      render({
                        ...base,
                        running: true,
                        paused: false,
                        live_status: {
                          ...base.live_status,
                          phase: 'BUILD_TEAM',
                          judges: base.judges.map(j => ({id: j.id, status: 'idle', elapsed_sec: 18.0})),
                        },
                      });
                    }""")
                    expect(loc("#notice")).to_be_hidden()
                    expect(loc("#compose button.primary")).to_be_disabled()
                    expect(loc("#noteBtn")).to_be_enabled()
                    expect(loc(".judge-card time").first).to_have_text("0.0s")

                    page.evaluate("""() => {
                      const base = structuredClone(latest);
                      tell('Run finished (95.8/100 · PASS).', {kind:'completion', duration:60000});
                      render({
                        ...base,
                        running: false,
                        paused: true,
                        resume_stage: 'layer1_council',
                        live_status: {
                          ...base.live_status,
                          phase: 'IDLE',
                          judges: base.judges.map(j => ({id: j.id, status: 'idle', elapsed_sec: 18.0})),
                        },
                      });
                    }""")
                    expect(loc("#notice")).to_be_hidden()
                    expect(loc("#compose button.primary")).to_be_disabled()
                    expect(loc("#noteBtn")).to_be_enabled()
                    expect(loc(".judge-card time").first).to_have_text("0.0s")

                    # #P2-6 & #P2-8: #councilBox renders P2 badge once (strips redundant leading P2: prefix)
                    page.evaluate("""() => {
                      const base = structuredClone(latest);
                      const v = structuredClone(base.latest_verdict);
                      v.layer2.advisories = [
                        '[Judge-Review] P2: Add a keyboard shortcut.',
                        'P2: Polish empty state copy.',
                      ];
                      render({...base, running: false, paused: false, latest_verdict: v});
                    }""")
                    expect(loc("#councilBox > p.p2-adv")).to_have_count(2)
                    expect(loc("#councilBox > p.p2-adv").nth(0)).to_have_text("P2[Judge-Review] Add a keyboard shortcut.")
                    expect(loc("#councilBox > p.p2-adv").nth(1)).to_have_text("P2Polish empty state copy.")
                    self.assertNotIn("P2:", loc("#councilBox > p.p2-adv").nth(0).inner_text())

                    # #P2-1: Loopback MCP Remote HTTP help matches JSON (no <TOKEN> claim when headers omitted)
                    loc("#mcpBtn").click()
                    expect(loc("#mcpModal")).to_be_visible()
                    loc("#remoteMode").click()
                    expect(loc("#remoteIntro")).to_contain_text("replace the local address")
                    expect(loc("#mcpCode")).not_to_contain_text("Authorization")
                    expect(loc("#mcpTokenHelp")).not_to_contain_text("replace <TOKEN>")
                    expect(loc("#mcpTokenHelp")).to_contain_text("Authorization: Bearer")
                    loc("#mcpToken").fill("demo-secret-tok")
                    expect(loc("#mcpCode")).to_contain_text("Authorization")
                    expect(loc("#mcpTokenHelp")).to_contain_text("replace <TOKEN>")
                    loc("#mcpToken").fill("")
                    loc("#mcpModal [data-close]").click()
                    expect(loc("#mcpModal")).to_be_hidden()

                    # #P2-2 (R003): 0-builder / 0-judge cold-start caps single Command Advisor card <= 380px on 1440px desktop
                    page.evaluate("""() => {
                      const base = structuredClone(latest);
                      render({...base, builders: [], judges: [], advisor_agent: {adapter: '', model: '', quota: {}}});
                    }""")
                    expect(loc("#agents")).to_have_class(re.compile(r"\bsingle-card\b"))
                    card_w = loc("#agents > .role-card").first.evaluate("el => el.getBoundingClientRect().width")
                    self.assertLessEqual(card_w, 381.0, f"Single Advisor card stretched too wide: {card_w}")
                    page.evaluate("refresh()")

                    # #P2-1 (R003): Launching separate box disables #spawnSeparate and updates label so two active buttons don't compete
                    loc("#runSelect").select_option("Status_page")
                    expect(loc("#switchModal")).to_be_visible()
                    expect(loc("#spawnSeparate")).to_be_enabled()
                    page.route("**/api/switch", lambda route: route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps({"ok": True, "isolated": True, "port": 39999, "url": "http://127.0.0.1:39999/"}),
                    ), times=1)
                    loc("#spawnSeparate").click()
                    expect(loc("#separateLink")).to_be_visible()
                    expect(loc("#spawnSeparate")).to_be_disabled()
                    expect(loc("#spawnSeparate")).to_have_text("Separate Box Running")
                    loc("#cancelSwitch").click()
                    expect(loc("#switchModal")).to_be_hidden()

                    # Switching project while running must NOT emit a phantom Run finished toast
                    page.evaluate("""() => {
                      const base = structuredClone(latest);
                      prevRunningState = true;
                      clearNotice();
                      render({...base, project_epoch: (base.project_epoch || 0) + 1, running: false, paused: false});
                    }""")
                    expect(loc("#notice")).to_be_hidden()

                    # Worker error transitioning running -> false must NOT emit Run finished
                    page.evaluate("""() => {
                      const base = structuredClone(latest);
                      prevRunningState = true;
                      clearNotice();
                      render({...base, running: false, paused: false, worker_error: 'Builder process exited'});
                    }""")
                    expect(loc("#notice .notice-text")).to_have_text("Builder process exited")

                    # 3. #B6: pauseBtn honest feedback for build_team vs stale cleared pause (no checkpoint)
                    page.evaluate("clearNotice();")
                    with page.expect_response("**/api/settings/language"):
                        loc("#vi").click()

                    def _mock_paused_live(stage: str):
                        def _handler(route):
                            resp = route.fetch()
                            data = resp.json()
                            data["running"] = False
                            data["paused"] = True
                            data["resume_stage"] = stage
                            route.fulfill(status=200, content_type="application/json", body=json.dumps(data))
                        return _handler

                    h1 = _mock_paused_live("build_team")
                    page.route("**/api/live", h1)
                    try:
                        page.evaluate("refresh()")
                        expect(loc("#pauseBtn")).to_be_enabled()
                        expect(loc("#pauseBtn")).to_have_attribute("title", "Tiếp tục vòng xây dựng kế tiếp")
                        page.route("**/api/toggle-pause", lambda route: route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps({"ok": True, "paused": False, "resumed_stage": "build_team", "judge_started": False, "engine_started": True}),
                        ), times=1)
                        loc("#pauseBtn").click()
                        expect(loc("#notice .notice-text")).to_have_text("Đang tiếp tục vòng xây dựng kế tiếp…")
                    finally:
                        page.unroute("**/api/live", h1)

                    h2 = _mock_paused_live("")
                    page.route("**/api/live", h2)
                    try:
                        page.evaluate("refresh()")
                        expect(loc("#pauseBtn")).to_be_enabled()
                        page.route("**/api/toggle-pause", lambda route: route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps({"ok": True, "paused": False, "resumed_stage": "", "judge_started": False, "engine_started": False}),
                        ), times=1)
                        loc("#pauseBtn").click()
                        expect(loc("#notice .notice-text")).to_have_text("Đã xóa cờ tạm dừng. Sẵn sàng chạy lượt mới.")
                    finally:
                        page.unroute("**/api/live", h2)

                    # 4. #P2-1: Stale in-flight /api/live poll returning old EN language cannot revert a VI click
                    with page.expect_response("**/api/settings/language"):
                        loc("#en").click()
                    expect(loc("html")).to_have_attribute("lang", "en")
                    page.evaluate("""async () => {
                      const origFetch = window.fetch;
                      let releaseStale;
                      const staleReady = new Promise(r => { releaseStale = r; });
                      let interceptOnce = true;
                      window.fetch = async (u, init) => {
                        if (interceptOnce && String(u).startsWith('/api/live')) {
                          interceptOnce = false;
                          const realResp = await origFetch(u, init);
                          const data = await realResp.json();
                          data.ui_language = 'en';
                          data.report_language = 'en';
                          await staleReady;
                          return new Response(JSON.stringify(data), {status: 200, headers: {'Content-Type': 'application/json'}});
                        }
                        return origFetch(u, init);
                      };
                      const stalePoll = refresh();
                      document.getElementById('vi').click();
                      releaseStale();
                      await stalePoll;
                      window.fetch = origFetch;
                    }""")
                    expect(loc("html")).to_have_attribute("lang", "vi")
                    expect(loc("#reports")).to_have_value("vi")

                    self.assertEqual(errors, [])
                    page.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()

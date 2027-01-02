"""Real-DOM Chromium proof & regression capture for 5 HUD states, dismissible bottom toast, P2 Council, and Claude 390px drawer (EN/VI, 1440x900 & 390x844)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import init_workspace

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "skills/darkbox-ui-craft/scripts/ui_viewport_gate.py"
gate = runpy.run_path(str(GATE))
SIZES = ((1440, 900), (390, 844))


def _audit_and_shot(page, out_path: Path, errors: list[str], reports: dict, *, state: str, lang: str, expect_notice: bool = False) -> None:
    width, height = page.viewport_size.values()
    if expect_notice:
        expect(page.locator("#notice")).to_be_visible()
        expect(page.locator("#notice .notice-close")).to_be_visible()
    else:
        expect(page.locator("#notice")).to_be_hidden()
    expect(page.locator("html")).to_have_attribute("lang", lang)
    expect(page.locator("#reports")).to_have_value(lang)
    dom, low = gate["audit_page"](page, 4.5)
    assert dom["overflowPx"] <= 1, f"{out_path.name}: overflow {dom['overflowPx']}"
    assert not dom["clipped"], f"{out_path.name}: clipped {dom['clipped']}"
    assert not dom.get("overlayOverlaps"), f"{out_path.name}: overlayOverlaps {dom.get('overlayOverlaps')}"
    assert not low, f"{out_path.name}: low_contrast {low}"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    png_bytes = page.screenshot(path=str(out_path), animations="disabled")
    png = gate["verify_png_bytes"](png_bytes)
    assert png["valid"] and (png["width"], png["height"]) == (width, height), png
    assert not errors, f"{out_path.name}: browser errors {errors}"
    reports[str(out_path)] = dict(
        png,
        file=str(out_path),
        state=f"{state}-{lang}",
        lang=lang,
        viewport=[width, height],
        overflow_px=dom["overflowPx"],
        clipped=dom["clipped"],
        overlay_overlaps=dom.get("overlayOverlaps", []),
        low_contrast=low,
        errors=list(errors),
    )


def _set_lang(page, lang: str) -> None:
    cur = page.locator("html").get_attribute("lang")
    if cur != lang or page.locator("#reports").input_value() != lang:
        with page.expect_response("**/api/settings/language") as resp:
            page.locator(f"#{lang}").click()
        assert resp.value.ok, resp.value.status
    expect(page.locator("html")).to_have_attribute("lang", lang)
    expect(page.locator("#reports")).to_have_value(lang)


def _capture_demo_states_and_claude(browser, screenshots_dir: Path, outbox_dir: Path, reports: dict) -> None:
    with tempfile.TemporaryDirectory(prefix="foundry-r002-demo-") as td:
        root = Path(td)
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
            subprocess.run(
                [sys.executable, str(GATE), "--url", url, "--min-contrast", "4.5", "--out", str(outbox_dir / "ui-gate")],
                check=True,
            )
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

            # Intercept /api/live with a controllable state overlay so periodic polls never race captures
            live_override: dict = {}

            def _route_live(route):
                resp = route.fetch()
                data = resp.json()
                if live_override:
                    data.update(live_override)
                route.fulfill(status=200, content_type="application/json", body=json.dumps(data))

            page.route("**/api/live", _route_live)
            page.goto(url, wait_until="networkidle")
            base_live = page.evaluate("structuredClone(latest)")
            now = page.evaluate("Date.now()/1000")

            def _builders_with(statuses):
                out = []
                for idx, b in enumerate(base_live["builders"]):
                    st = statuses[idx] if idx < len(statuses) else "idle"
                    out.append({"id": b["id"], "status": st, "started_at": now - 14 - idx * 3 if st == "running" else None, "elapsed_sec": 18.0})
                return out

            def _judges_with(status_val):
                return [
                    {"id": j["id"], "status": status_val, "started_at": now - 9 if status_val == "running" else None,
                     "elapsed_sec": 18.0 if status_val == "done" else 0.0}
                    for j in base_live["judges"]
                ]

            state_payloads = {
                "working": {
                    "running": True, "paused": False, "resume_stage": "",
                    "live_status": {"phase": "BUILD_TEAM", "builders": _builders_with(["running", "running", "running"]), "judges": _judges_with("idle")},
                },
                "draining": {
                    "running": True, "paused": True, "resume_stage": "",
                    "live_status": {"phase": "BUILD_TEAM", "builders": _builders_with(["running", "done", "running"]), "judges": _judges_with("idle")},
                },
                "turndone": {
                    "running": True, "paused": True, "resume_stage": "",
                    "live_status": {"phase": "MERGE_SYNC", "builders": _builders_with(["done", "done", "done"]), "judges": _judges_with("idle")},
                },
                "paused": {
                    "running": False, "paused": True, "resume_stage": "layer1_council",
                    "live_status": {"phase": "IDLE", "builders": _builders_with(["done", "done", "done"]), "judges": _judges_with("idle")},
                },
                "idle": {
                    "running": False, "paused": False, "resume_stage": "",
                    "live_status": {"phase": "IDLE", "builders": _builders_with(["idle", "idle", "idle"]), "judges": _judges_with("idle")},
                },
            }

            outbox_map = {
                "idle": "hud-01-idle",
                "working": "hud-02-running",
                "draining": "hud-03-draining",
                "paused": "hud-04-paused-violet",
            }

            for state_name, payload in state_payloads.items():
                live_override.clear()
                live_override.update(payload)
                # Ensure a stale completion toast from prior state is auto-cleared on non-idle states
                if state_name != "idle":
                    page.evaluate("tell('Run finished (95.8/100 · PASS).', {kind:'completion', duration:60000})")
                page.evaluate("refresh()")
                page.wait_for_timeout(200)
                if state_name == "idle":
                    page.evaluate("clearNotice()")
                for lang in ("en", "vi"):
                    _set_lang(page, lang)
                    for w, h in SIZES:
                        page.set_viewport_size({"width": w, "height": h})
                        if w == 390:
                            page.locator("#agents").evaluate("e => e.scrollIntoView({block:'start', behavior:'instant'})")
                        else:
                            page.evaluate("window.scrollTo({top:0, behavior:'instant'})")
                        page.wait_for_timeout(120)
                        _audit_and_shot(
                            page,
                            screenshots_dir / f"r001-grok-state-{state_name}-{lang}-{w}.png",
                            errors,
                            reports,
                            state=f"r001-state-{state_name}",
                            lang=lang,
                            expect_notice=False,
                        )
                        if state_name in outbox_map:
                            if w == 390:
                                page.evaluate("window.scrollTo({top:0, behavior:'instant'})")
                                page.wait_for_timeout(80)
                            _audit_and_shot(
                                page,
                                outbox_dir / f"{outbox_map[state_name]}-{lang}-{w}x{h}.png",
                                errors,
                                reports,
                                state=outbox_map[state_name],
                                lang=lang,
                                expect_notice=False,
                            )

            # Explicit proof of bottom-right dismissible completion toast (EN PASS + VI ĐẠT, 0px overlap)
            live_override.clear()
            live_override.update(state_payloads["idle"])
            page.evaluate("refresh()")
            page.evaluate("tell('Run finished (95.8/100 · PASS).', {kind:'completion', duration:60000})")
            for lang in ("en", "vi"):
                _set_lang(page, lang)
                expected_toast = "Lượt chạy đã hoàn tất (95.8/100 · ĐẠT)." if lang == "vi" else "Run finished (95.8/100 · PASS)."
                expect(page.locator("#notice .notice-text")).to_have_text(expected_toast)
                if lang == "vi":
                    assert "PASS" not in page.locator("#notice").inner_text()
                for w, h in SIZES:
                    page.set_viewport_size({"width": w, "height": h})
                    page.evaluate("window.scrollTo({top:0, behavior:'instant'})")
                    page.wait_for_timeout(100)
                    _audit_and_shot(
                        page,
                        outbox_dir / f"hud-06-toast-finished-{lang}-{w}x{h}.png",
                        errors,
                        reports,
                        state="hud-06-toast-finished",
                        lang=lang,
                        expect_notice=True,
                    )

            # Claude manual login EN & VI (1440 & 390) — replaces broken r001-grok-claude-manual-vi-390.png (#B4)
            # Keep a toast active beforehand to also prove modal backdrop hides #notice (#B1)
            for lang in ("en", "vi"):
                page.set_viewport_size({"width": 1440, "height": 900})
                _set_lang(page, lang)
                page.evaluate("tell('Run finished (95.8/100 · PASS).', {kind:'completion', duration:60000})")
                page.locator("#accountsBtn").click()
                expect(page.locator("#accountsModal")).to_be_visible()
                expect(page.locator("#notice")).to_be_hidden()
                claude_card = page.locator('[data-vendor="claude"]')
                claude_card.locator("[data-manual-slot]").first.click()
                box = page.locator("#codexDeviceBox")
                expect(box).to_be_visible()
                expected_head = "Đăng nhập Claude qua terminal" if lang == "vi" else "Claude Terminal Login"
                expect(box).to_contain_text(expected_head)
                expect(page.locator("#copyManualCmdBtn")).to_have_text("Sao chép" if lang == "vi" else "Copy")
                for w, h in SIZES:
                    page.set_viewport_size({"width": w, "height": h})
                    box.evaluate("el => el.scrollIntoView({block:'start', behavior:'instant'})")
                    page.wait_for_timeout(120)
                    expect(page.locator("#accountsModalTitle")).to_be_in_viewport(ratio=1)
                    for cmd_el in box.locator(".acc-cmd").all():
                        expect(cmd_el).to_be_in_viewport(ratio=1)
                    _audit_and_shot(
                        page,
                        screenshots_dir / f"r001-grok-claude-manual-{lang}-{w}.png",
                        errors,
                        reports,
                        state="r001-claude-manual",
                        lang=lang,
                        expect_notice=False,
                    )
                page.locator("#closeAccountsBtn").click()
                expect(page.locator("#accountsModal")).to_be_hidden()

            page.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


def _capture_council_p2(browser, outbox_dir: Path, reports: dict) -> None:
    """Capture true EN & VI #councilBox P2 advisories + Live Board P2 at 1440x900 & 390x844 (#B11)."""
    notes = {
        "en": "Add a keyboard shortcut for quick search.",
        "vi": "Thêm phím tắt để tìm kiếm nhanh.",
    }
    for lang, note in notes.items():
        with tempfile.TemporaryDirectory(prefix=f"foundry-r002-p2-{lang}-") as td, patch.dict(
            os.environ,
            HOME=td,
            USERPROFILE=td,
            CODEX_HOME="",
            FOUNDRY_AGY_QUOTA_FILE="",
            FOUNDRY_GROK_QUOTA_FILE="",
        ):
            root = Path(td)
            ws = root / "work"
            init_workspace(ws, root / "runs", root / "arsenal", agent_count=1, run_title="Pulse Search")
            (ws / "readme.txt").write_text("Search", encoding="utf-8")
            review = (
                "import json, sys\n"
                "lang = 'vi' if 'advisories in Vietnamese' in sys.argv[1] else 'en'\n"
                f"note = {notes!r}[lang]\n"
                "summary = 'Kiểm thử tìm kiếm đạt.' if lang == 'vi' else 'Search checks pass.'\n"
                "print(json.dumps({'pass': True, 'score': 96, 'summary': summary, 'blockers': [], 'advisories': ['P2: ' + note]}))\n"
            )
            judge = AgentSpec("Judge-Review", "custom", str(root / "judge"), binary=sys.executable, custom_args=["-c", review, "{prompt}"])
            server = create_hud_server(
                host="127.0.0.1",
                port=0,
                workspace_dir=ws,
                runs_archive_dir=root / "runs",
                arsenal_dir=root / "arsenal",
                ops_room_dir=root / "ops",
                home_dir=root,
                profiles_root=root / ".darkbox-profiles",
                name="Pulse Search",
                judges=[judge],
                verify_cmd=[sys.executable, "-c", "print('ok')"],
            )
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            url = f"http://127.0.0.1:{server.server_port}"
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors: list[str] = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.goto(url, wait_until="networkidle")
                _set_lang(page, lang)
                with page.expect_response("**/api/judge") as r:
                    page.locator("#judgeBtn").click()
                assert r.value.ok
                expect(page.locator("#councilPill")).to_have_text("ĐẠT" if lang == "vi" else "PASS", timeout=15000)
                expect(page.locator("#councilBox > p.sub")).to_contain_text(note)
                expect(page.locator("#boardPane")).to_contain_text("#P2-1")
                page.evaluate("clearNotice()")
                for w, h in SIZES:
                    page.set_viewport_size({"width": w, "height": h})
                    target = page.locator("#councilBox > p.sub").first
                    target.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
                    expect(target).to_be_in_viewport(ratio=1)
                    page.wait_for_timeout(100)
                    _audit_and_shot(
                        page,
                        outbox_dir / f"hud-05-council-p2-{lang}-{w}x{h}.png",
                        errors,
                        reports,
                        state="hud-05-council-p2",
                        lang=lang,
                        expect_notice=False,
                    )
                page.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path, default=Path("screenshots"))
    parser.add_argument("--outbox", type=Path, default=Path("outbox/r001_agent-agy-2"))
    parser.add_argument("--browser", default=shutil.which("google-chrome") or shutil.which("chromium"))
    args = parser.parse_args()
    reports: dict = {}
    sources = [ROOT / "darkbox_foundry/hud.py", Path(__file__).resolve(), GATE]
    hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources}
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.browser) as browser:
        _capture_demo_states_and_claude(browser, args.screenshots, args.outbox, reports)
        _capture_council_p2(browser, args.outbox, reports)
    manifest = {
        "source_sha256": hashes,
        "min_contrast": 4.5,
        "captures": list(reports.values()),
    }
    args.outbox.mkdir(parents=True, exist_ok=True)
    (args.outbox / "report.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("HUD_R002_STATES_OK", len(reports), "shots errors=[]", flush=True)


if __name__ == "__main__":
    main()

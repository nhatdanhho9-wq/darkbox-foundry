"""Exercise a disposable demo through Chromium. Requires Playwright only on the test client."""
import argparse
import json
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check(browser, base, out, device, width, height):
    context = browser.new_context(permissions=["clipboard-read","clipboard-write"], viewport={"width": width, "height": height})
    context.tracing.start(screenshots=True, snapshots=True, sources=True)
    page = context.new_page()
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    report = {"viewport": [width, height], "browser": browser.version, "steps": [], "errors": errors}
    loc = page.locator

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def click(name, endpoint):
        start = monotonic()
        with page.expect_response(lambda r: r.request.method == "POST" and
                                  urlsplit(r.url).path == "/api/" + endpoint) as captured:
            button(name).click()
        response = captured.value
        body = response.json()
        report["steps"].append({"button": name, "path": "/api/" + endpoint,
                                "http": response.status, "body": body,
                                "ms": round((monotonic() - start) * 1000)})
        if response.status != 200 or not body["ok"]:
            raise RuntimeError(report["steps"][-1])
        return body

    try:
        with page.expect_response(lambda r: urlsplit(r.url).path == "/api/live") as live:
            root = page.goto(base, wait_until="networkidle")
        data = live.value.json()
        if data.get("backend") != "demo" or data["running"] or data["paused"]:
            raise RuntimeError("Only run against an idle, disposable Foundry demo.")
        srv_addr = root.server_addr() or {}
        srv_ip = str(srv_addr.get("ipAddress") or "")
        non_loopback = bool(srv_ip and srv_ip not in {"127.0.0.1", "::1", "0.0.0.0"})
        report.update(
            url=page.url,
            server=srv_addr,
            non_loopback=non_loopback,
            http=[root.status, live.value.status],
        )
        (out / f"{device}-live.json").write_bytes(live.value.body())
        (out / f"{device}-index.html").write_bytes(root.body())
        expect(loc("#foundryName")).to_have_text("Pulse Monitor")
        expect(loc("#councilBox")).to_contain_text("Sample verdict")
        expect(loc("#quick a[href='#review']")).to_have_text("Final Score Pass 95.8")
        expect(loc("#councilBox")).to_contain_text("Council · 94/100")
        expect(loc("#councilBox")).to_contain_text("Final Score")
        report["board_input"] = loc("#humanInput").bounding_box()
        if report["board_input"]["y"] + report["board_input"]["height"] > height:
            raise RuntimeError("Board input below the fold")
        expect(loc("#toolStat")).to_contain_text("Declared tools")
        expect(loc("#toolStat")).to_contain_text("2/2 online")
        expect(loc("#quickTools")).to_have_text("2/2 online")
        expect(loc("#chainStat")).to_contain_text("host PATH")
        expect(loc("#arsenalStat")).to_contain_text("$EVO_ARSENAL")
        report["labels"] = loc("#toolStat,#quickTools,#chainStat,#arsenalStat").all_inner_texts()
        expect(loc("#pipeline > div")).to_have_count(4)
        expect(loc("#agents > div")).to_have_count(7)
        expect(loc("#agents .gauge svg")).to_have_count(14)
        expect(loc("#quickTeam")).to_have_text("6/6")
        expect(loc("#savedLabel")).to_contain_text("Saved Projects")
        paints = loc("#mcpBtn,#accountsBtn,#newBtn,#preview,#pauseBtn").evaluate_all(
            "buttons=>buttons.map(b=>getComputedStyle(b).backgroundImage)")
        if len(set(paints)) != 5:
            raise RuntimeError(paints)
        button("Simulate Live").click()
        expect(loc("#pauseBtn")).to_be_disabled()
        for role in ("builder", "judge", "advisor"):
            card = loc(f".{role}-card.working").first
            expect(card.locator(".gauge")).to_have_count(2)
            expect(card).to_contain_text("5h")
            expect(card).to_contain_text("7d")
            expect(card.locator("time[data-kind=reset]")).to_have_count(2)
        timer = loc(".cooldown time[data-kind=cooldown]").first
        expect(timer).to_be_visible()
        expect(timer).not_to_have_text(timer.inner_text(), timeout=3500)
        def animations():
            return page.evaluate("() => document.getAnimations().map(a=>a.animationName)")
        report["preview_motion"] = animations()
        if not {"scanSweep", "pulseRing", "flow"} <= set(report["preview_motion"]):
            raise RuntimeError(report["preview_motion"])
        if page.evaluate("document.documentElement.scrollWidth-innerWidth"):
            raise RuntimeError("Live preview overflow")
        loc("#agents").screenshot(path=out / f"quota-{device}.png")
        page.emulate_media(reduced_motion="reduce")
        if set(animations()) & {"scanSweep", "pulseRing", "flow", "heat"}:
            raise RuntimeError("Motion persisted in reduced mode")
        page.emulate_media(reduced_motion="no-preference")
        loc("#simulateLive").click()
        expect(loc("#agents .working")).to_have_count(0)
        page.evaluate("scrollTo(0,0)")
        expect(loc("#galleryBox img")).to_be_visible()
        if not loc("#galleryBox img").first.evaluate("img => img.naturalWidth >= 600"):
            raise RuntimeError("Sample PNG did not load")
        page.screenshot(path=out / f"foundry-hud-{device}-{width}x{height}.png")
        for vendor in ("codex", "claude", "grok"):
            expect(loc(".builder-card .identity").filter(has_text=vendor)).to_have_text(
                f"Slot 1/1 · {vendor}-1@example.com")
        expect(loc("#unbound")).to_be_visible()
        expect(loc("#unbound")).to_contain_text("No advisor account")
        expect(loc("#actions")).to_be_hidden()
        report["theme"] = page.evaluate("""() => ({
          surface:getComputedStyle(document.body).backgroundColor,
          numeric:getComputedStyle(document.querySelector('.score strong')).fontVariantNumeric,
          keyframes:[...document.styleSheets[0].cssRules].filter(r=>r.type===7).map(r=>r.name)
        })""")
        if (report["theme"]["surface"] != "rgb(13, 14, 17)" or
                "tabular-nums" not in report["theme"]["numeric"] or
                not {"flow", "enter", "live", "flash"} <= set(report["theme"]["keyframes"])):
            raise RuntimeError(report["theme"])
        page.emulate_media(reduced_motion="reduce")
        expect(loc("#pilot")).to_have_css("animation-name", "none")
        page.emulate_media(reduced_motion="no-preference")
        page.evaluate("window.sameDocument=true")
        click("VI", "settings/language")
        expect(loc("#pilot h2")).to_have_text("Cố Vấn Điều Hành")
        expect(loc("#reports")).to_have_value("vi")
        expect(loc("#humanInput")).to_have_attribute("placeholder", "Tiếp theo nhóm nên làm gì?")
        if page.evaluate("document.documentElement.scrollWidth-innerWidth"):
            raise RuntimeError("Vietnamese HUD overflow")
        page.screenshot(path=out / f"vi-{device}.png", animations="disabled")
        expect(loc("#boardPane .round-title").first).to_contain_text("Kết quả kiểm tra")
        expect(loc("#boardPane .msg").first).to_contain_text("Cả ba giám khảo đều đồng ý phê duyệt mẫu này.")
        loc("#accountsBtn").click()
        expect(loc('[data-vendor="codex"] .slot-pill').first).to_contain_text("codex-1@example.com")
        expect(loc("#accountsModalTitle")).to_have_text("Tài khoản & Vai trò")
        expect(loc(".acc-warn").first).to_contain_text("không hỗ trợ chế độ chỉ đọc")
        card = loc('[data-vendor="codex"]')
        # Directly change roles on individual account rows (Primary vs Backup, zero hidden stepper math).
        card.locator('select[data-slot-assign]').first.select_option("judge_primary")
        expect(card.locator('select[data-slot-assign]').first).to_have_value("judge_primary")
        card.locator('select[data-slot-assign]').first.select_option("builder_primary")
        card.locator("[data-add-slot]").click()
        card.locator('select[data-slot-assign]').last.select_option("builder_backup")
        expect(card.locator('select[data-slot-assign]').last).to_have_value("builder_backup")
        vi_acc_summary = loc("#accountsSummary").inner_text()
        if any(bad in vi_acc_summary for bad in ("Selected:", "builder", "judge", "Advisor:")):
            raise RuntimeError(f"Mixed-language leak in VI accountsSummary: {vi_acc_summary!r}")
        vi_card_sub = card.locator(".acc-top .sub").inner_text()
        if "· Advisor" in vi_card_sub or "backup" in vi_card_sub or "primary" in vi_card_sub or "1 chính" in vi_card_sub:
            raise RuntimeError(f"Mixed-language leak in VI vendor header: {vi_card_sub!r}")
        if width >= 1000:
            row_heights = loc("#accountsModal .slot-row").evaluate_all("els => els.map(e => Math.round(e.getBoundingClientRect().height))")
            if any(h > 44 for h in row_heights):
                raise RuntimeError(f"Desktop .slot-row wrapped onto multiple lines: {row_heights}")
        if loc("#accountsModal .acc-body").evaluate("e=>e.scrollWidth-e.clientWidth"):
            raise RuntimeError("Vietnamese account rows overflow")
        # This draft is discarded. The minimum warning must clear in either language.
        for vendor in ("claude", "grok"):
            loc(f'[data-vendor="{vendor}"] select[data-slot-assign]').first.select_option("")
        expect(loc("#accountsBanner")).to_contain_text("Chọn ít nhất hai")
        loc('[data-vendor="claude"] select[data-slot-assign]').first.select_option("builder_primary")
        expect(loc("#accountsBanner")).to_be_hidden()
        loc("#closeAccountsBtn").click()
        loc("#attachBtn").click()
        expect(loc("#toolForm [name=usage_hint]")).to_have_attribute("placeholder", "Nhóm nên dùng công cụ này thế nào?")
        loc("#toolForm summary").click()
        expect(loc("#toolForm details")).to_contain_text("Thiết bị")
        loc("#toolForm summary").click()
        loc("#toolForm [name=name]").fill("   ")
        loc("#toolForm button.primary").click()
        expect(loc("#toolError")).to_have_text("Nhập tên ngắn gọn cho công cụ.")
        report["probe_validation_vi"] = loc("#toolError").inner_text()
        loc("#toolModal [data-close]").click()
        loc("#newBtn").click()
        loc("#title").fill("   ")
        loc("#projectForm button.primary").click()
        expect(loc("#projectError")).to_have_text("Nhập tên dự án.")
        loc("#cancelBtn").click()
        loc("#mcpBtn").click()
        expect(loc("#copyConfig")).to_have_text("Sao chép cấu hình MCP")
        loc("#remoteMode").click()
        expect(loc("#mcpToken")).to_have_attribute("placeholder", "Dán mã")
        loc("#mcpModal [data-close]").click()
        report["vi_dialogs"] = ["accounts", "tools", "project", "mcp"]
        click("EN", "settings/language")
        expect(loc("#boardPane .round-title").first).to_contain_text("Gate verdict")
        expect(loc("#boardPane .msg").first).to_contain_text("All three judges approved the sample.")
        expect(loc("#pilot h2")).to_have_text("Command Advisor")
        if not page.evaluate("window.sameDocument"):
            raise RuntimeError("Language change reloaded the HUD")
        loc("#unbound [data-open=mcpBtn]").click()
        expect(loc("#mcpCode")).to_contain_text("--demo")
        button("Copy MCP Config").click()
        expect(loc("#copyStatus")).to_have_text("Copied")
        if page.evaluate("window.isSecureContext"):
            copied = json.loads(page.evaluate("navigator.clipboard.readText()"))
            stdio = copied["mcpServers"]["darkbox"]
            if "darkbox_foundry.cli" not in stdio.get("args", []) or "--demo" not in stdio.get("args", []):
                raise RuntimeError(f"Unexpected local MCP config: {stdio}")
        button("Remote HTTP").click()
        expect(loc("#mcpCode")).to_contain_text("/mcp")
        expect(loc("#mcpToken")).to_have_attribute("type", "password")
        local_client = urlsplit(page.url).hostname in {"127.0.0.1", "localhost", "::1"}
        if local_client and data.get("mcp_token_required"):
            expect(loc("#mcpCode")).to_contain_text("Bearer ••••••••")
        page.screenshot(path=out / f"mcp-{device}.png", animations="disabled")
        button("Copy MCP Config").click()
        expect(loc("#copyStatus")).to_have_text("Copied")
        if page.evaluate("window.isSecureContext"):
            copied = json.loads(page.evaluate("navigator.clipboard.readText()"))
            if not copied["mcpServers"]["darkbox"]["url"].endswith("/mcp"):
                raise RuntimeError("Unexpected HTTP MCP config")
            if local_client:
                # Use the disposable demo's copied settings in-place. Keep credentials out of the report.
                report["clipboard_ping"] = page.evaluate("""async () => {
                  const {url, headers} = JSON.parse(await navigator.clipboard.readText()).mcpServers.darkbox;
                  if (url !== location.origin + '/mcp') throw Error("Expected the current demo");
                  const res = await fetch(url, {method:'POST', headers:{...headers,'Content-Type':'application/json'},
                    body:JSON.stringify({jsonrpc:'2.0',id:1,method:'ping'})});
                  const data = await res.json();
                  return res.ok && data.id === 1 && 'result' in data;
                }""")
                if not report["clipboard_ping"]:
                    raise RuntimeError("Copied MCP connection failed")
        loc("#mcpModal [data-close]").click()
        button("+ Attach Tool / Device").click()
        loc("#toolForm [name=name]").fill("BrowserProbe")
        loc("#toolForm [name=kind]").select_option("cli")
        loc("#toolForm [name=check_cmd]").fill("python3 --version")
        loc("#toolForm [name=usage_hint]").fill("Check the Python version")
        click("Attach tool", "tools/add")
        expect(loc("#toolsBox")).to_contain_text("BrowserProbe")
        click("Refresh Capabilities", "capabilities/refresh")
        remove = loc("[data-remove=BrowserProbe]")
        remove.focus()
        page.evaluate("refresh()")
        expect(remove).to_be_focused()
        report["tool_focus_after_refresh"] = True
        page.once("dialog", lambda dialog: dialog.accept())
        with page.expect_response(lambda r: r.url.endswith("/api/tools/remove")) as removed:
            loc("[data-remove=BrowserProbe]").click()
        if not removed.value.ok:
            raise RuntimeError("Could not remove probe")
        expect(loc("#toolsBox")).not_to_contain_text("BrowserProbe")
        with page.expect_popup() as popup:
            loc("#preview").click()
        expect(popup.value.locator("main")).to_contain_text("75%")
        popup.value.close()
        loc("#historyBtn").scroll_into_view_if_needed()
        metrics = page.evaluate("""() => {
          const box = s => document.querySelector(s).getBoundingClientRect()
          const lastMsg = box('#boardPane .msg:last-child')
          const hist = box('#historyBtn')
          return {dot:getComputedStyle(document.querySelector('#statusPill'),'::before').backgroundColor,
            overflow:document.documentElement.scrollWidth-innerWidth,
            historyTop:hist.top,
            historyBottom:hist.bottom,
            lastMsgBottom:lastMsg.bottom,
            clearance:box('#boardPane').bottom-lastMsg.bottom,
            historyOverlap:Math.max(0, lastMsg.bottom-hist.top),
            clipped:[...document.querySelectorAll('.msg,section,button,.chip,.judge,.tool')]
              .filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.innerText)}
        }""")
        report["geometry"] = metrics
        if (metrics["dot"] != "rgb(34, 197, 94)" or metrics["overflow"] or metrics["clipped"] or metrics["historyBottom"] > height
                or metrics["clearance"] < 0 or metrics["historyOverlap"] > 0):
            raise RuntimeError(metrics)
        loc("#historyBtn").click()
        expect(loc(".msg")).to_have_count(8)
        loc(".msg").last.scroll_into_view_if_needed()
        expanded_metrics = page.evaluate("""() => {
          const msgs = [...document.querySelectorAll('#boardPane .msg')]
          const hist = document.querySelector('#historyBtn').getBoundingClientRect()
          const lastEl = msgs[msgs.length - 1]
          const lastRect = lastEl.getBoundingClientRect()
          const cx = Math.min(window.innerWidth - 2, Math.max(2, lastRect.left + lastRect.width / 2))
          const cy = Math.min(window.innerHeight - 2, Math.max(2, lastRect.top + Math.min(20, lastRect.height / 2)))
          const hit = document.elementFromPoint(cx, cy)
          return {
            count: msgs.length,
            overflow: document.documentElement.scrollWidth - innerWidth,
            clipped: msgs.filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.innerText),
            maxMsgBottom: Math.max(...msgs.map(e => e.getBoundingClientRect().bottom)),
            historyTop: hist.top,
            overlapPx: Math.max(0, Math.max(...msgs.map(e => e.getBoundingClientRect().bottom)) - hist.top),
            lastMsgUnobstructed: Boolean(hit && lastEl.contains(hit)),
            lastMsgText: lastEl.innerText.trim(),
            scrollY: Math.round(window.scrollY),
          }
        }""")
        report["expanded_board"] = expanded_metrics
        if (expanded_metrics["count"] != 8 or expanded_metrics["overflow"] or expanded_metrics["clipped"]
                or expanded_metrics["overlapPx"] > 0 or not expanded_metrics["lastMsgUnobstructed"]):
            raise RuntimeError(expanded_metrics)
        page.screenshot(path=out / f"foundry-hud-{device}-expanded-{width}x{height}.png")
        loc("#historyBtn").click()
        expect(loc(".msg")).to_have_count(3 if width < 820 else 4)
        button("pulse.py").click()
        expect(loc("#modalContent")).to_contain_text("def availability(")
        button("Close").click()
        expect(loc("#pauseBtn")).to_be_disabled()
        button("+ New Project").click()
        expect(loc("#projectModal")).to_be_visible()
        report["steps"].append({"button": "+ New Project", "dom": loc("#projectModal h2").inner_text()})
        title = "Browser check " + device
        loc("#title").click()
        page.keyboard.type(title, delay=20)
        saved = click("Create project", "new-project")
        expect(loc("#foundryName")).to_have_text(title)
        report["steps"][-1]["dom"] = loc("#foundryName").inner_text()
        loc("#humanInput").fill("ACTION_NEEDED: Check redirects manually")
        click("Note only", "inject")
        expect(loc("#actions")).to_contain_text("Check redirects manually")
        loc("#actions [data-open=accountsBtn]").click()
        expect(loc("#accountsModal")).to_be_visible()
        loc("#closeAccountsBtn").click()
        message = "Check redirects and empty windows"
        loc("#humanInput").click()
        page.keyboard.type(message, delay=15)
        if not click("Send & Run", "inject")["engine_started"]:
            raise RuntimeError("The demo loop did not start")
        expect(loc("#statusPill")).to_have_text("HUD idle", timeout=18000)
        expect(loc("#boardPane")).to_contain_text("Demo round received", timeout=18000)
        if loc("#historyBtn").is_visible():
            loc("#historyBtn").click()
        expect(loc("#boardPane")).to_contain_text(message)
        expect(loc("#councilBox")).to_contain_text("Sample verdict")
        report["steps"][-1]["dom"] = loc("#boardPane").inner_text()
        loc("#question").click()
        page.keyboard.type("What should we check next?")
        click("Ask", "advisor")
        expect(loc("#answer")).to_contain_text("Next:")
        plan = loc("#answer").inner_text()
        click("Send Plan → Team Board", "inject")
        expect(loc("#boardPane")).to_contain_text(plan.splitlines()[-1])
        expect(loc("#notice")).to_be_hidden(timeout=8000)
        loc("#runSelect").scroll_into_view_if_needed()
        page.screenshot(path=out / f"switch-before-{device}.png")
        loc("#runSelect").select_option(value=Path(saved["archived_to"]).name)
        expect(loc("#switchModal")).to_be_visible()
        expect(loc("#switchTarget")).to_contain_text("archived")
        expect(loc("#spawnSeparate")).to_be_visible()
        if loc("#switchModal").evaluate("m=>m.scrollWidth-m.clientWidth"):
            raise RuntimeError("Switch dialog overflow")
        page.screenshot(path=out / f"switch-modal-{device}.png", animations="disabled")
        loc("#cancelSwitch").click()
        expect(loc("#switchModal")).to_be_hidden()
        loc("#runSelect").select_option(value=Path(saved["archived_to"]).name)
        expect(loc("#switchModal")).to_be_visible()
        click("Archive & Switch Here", "switch")
        expect(loc("#foundryName")).to_have_text("Pulse Monitor")
        expect(loc("#councilBox")).to_contain_text("95.8")
        expect(button("pulse.py")).to_be_visible()
        report["steps"][-1]["dom"] = loc("#foundryName").inner_text()
        loc("#foundryName").scroll_into_view_if_needed()
        page.screenshot(path=out / f"switch-after-{device}.png")
        loc("#accountsBtn").click()
        modal = loc("#accountsModal")
        expect(modal).to_be_visible()
        expect(loc("#accountsList [data-vendor]")).to_have_count(5)
        expect(loc('[data-vendor="opencode"] select[data-slot-assign] option[value="judge_primary"]')).to_be_disabled()
        if modal.evaluate("e => e.scrollWidth > e.clientWidth"):
            raise RuntimeError("Accounts panel overflows horizontally")
        expect(loc("#accountsSummary")).to_be_visible()
        expect(loc("#accountsSummary")).not_to_contain_text("Advisor: None")
        expect(loc("#copilotNoneRadio")).to_be_checked()
        expect(loc("#copilotNoneRadio")).to_be_disabled()
        expect(loc("#accountsGuide")).to_contain_text("Command Advisor")
        expect(loc('[data-vendor="codex"] [data-import-one]')).to_contain_text("codex-main")
        expect(loc('[data-vendor="codex"] [data-copy-cmd]')).to_have_count(0)
        expect(loc("[data-copy-slot-cmd]")).to_have_count(0)
        manual = loc('[data-vendor="claude"] [data-manual-slot]').first
        expect(manual).to_be_visible()
        manual.click()
        code = modal.locator(".acc-cmd code").first
        expect(code).to_be_visible()
        expect(code).to_contain_text("claude auth login")
        expect(code).to_have_css("font-size", "15px")
        expect(loc("#copyManualCmdBtn")).to_be_visible()
        expect(loc("#copyManualPsBtn")).to_be_visible()
        expect(modal.locator(".acc-cmd code").nth(1)).to_contain_text("USERPROFILE")
        loc("#closeDeviceBoxBtn").click()
        expect(loc("#codexDeviceBox")).to_be_hidden()
        expect(loc("#profileStatus")).to_contain_text("selected profiles with login")
        expect(modal.locator("label").filter(has_text="No Advisor")).to_be_visible()
        expect(loc("#accountPill")).to_have_text("Demo only")
        expect(loc("#statusPill")).to_have_text("HUD idle")
        loc('[data-vendor="agy"]').scroll_into_view_if_needed()
        fit = modal.evaluate("""() => {
          const card = document.querySelector('[data-vendor="agy"]');
          const foot = document.querySelector('#accountsModal .acc-foot');
          const body = document.querySelector('#accountsModal .acc-body');
          card.scrollIntoView({block:'end'});
          const cr = card.getBoundingClientRect();
          const fr = foot.getBoundingClientRect();
          const br = body.getBoundingClientRect();
          const overlap = Math.max(0, Math.min(cr.bottom, fr.bottom) - Math.max(cr.top, fr.top));
          return {overlap, cardBottom: cr.bottom, footTop: fr.top, bodyBottom: br.bottom};
        }""")
        if fit["overlap"] > 1 or fit["cardBottom"] > fit["footTop"] + 1:
            raise RuntimeError(fit)
        report["accounts_geometry"] = fit
        page.screenshot(path=out / f"accounts-{device}.png", animations="disabled")
        codex = loc('[data-vendor="codex"]')
        expect(button("Preview only")).to_be_visible()
        expect(loc("#saveHint")).to_contain_text("foundry.toml is not written")
        expect(button("Save Roles to foundry.toml")).to_have_count(0)
        expect(codex.locator(".slot-pill")).to_have_count(2)
        codex.locator("[data-add-slot]").click()
        codex.locator('select[data-slot-assign]').nth(2).select_option("advisor")
        codex.locator("[data-add-slot]").click()
        codex.locator('select[data-slot-assign]').nth(3).select_option("builder_backup")
        expect(codex.locator(".slot-pill")).to_have_count(4)

        def check_pools():
            for idx_s, val in ((0, "builder_primary"), (1, "judge_primary"), (2, "advisor"), (3, "builder_backup")):
                expect(codex.locator('select[data-slot-assign]').nth(idx_s)).to_have_value(val)

        check_pools()
        expect(loc("#accountsSummary")).to_contain_text("Advisor: codex")
        backup = codex.locator('select[data-slot-assign]').nth(3)
        status = loc("#profileStatus")
        original = status.inner_text()
        backup.select_option("")
        expect(status).not_to_have_text(original)
        backup.select_option("builder_backup")
        expect(status).to_have_text(original)
        ready = codex.locator(".slot-pill .good").count()
        target = codex.locator(".slot-row").filter(has_not=loc(".good")).last
        slot = target.locator(".identity").inner_text()
        with page.expect_response(lambda r: urlsplit(r.url).path == "/api/accounts/connect") as response:
            target.locator("[data-device-slot]").click()
        login = response.value.json()
        if login["session"]["slot_dir"] != slot:
            raise RuntimeError("Login targeted a different profile")
        expect(loc("#codexDeviceBox")).to_be_in_viewport()
        expect(loc("#codexDeviceBox a")).to_have_attribute("href", "https://auth.openai.com/codex/device")
        expect(loc(".device-code strong")).to_have_text("DEMO-9K4X")
        expect(loc("#codexDeviceBox")).to_contain_text("Logged in", timeout=12000)
        expect(codex.locator(".slot-pill .good")).to_have_count(ready + 1)
        expect(codex.locator(".slot-pill").filter(has_text=login["session"]["slot_dir"]).locator(".good")).to_have_count(1)
        codex.locator(".acc-top").evaluate("e => e.scrollIntoView({block:'start'})")
        if modal.locator(".acc-body").evaluate("e => e.scrollWidth > e.clientWidth"):
            raise RuntimeError("Slot controls overflow horizontally")
        page.screenshot(path=out / f"slot-roles-{device}.png")
        if width < 460:
            agy = loc('[data-vendor="agy"]')
            agy.evaluate("e => e.scrollIntoView({block:'start'})")
            expect(agy).to_be_in_viewport(ratio=1)
            expect(agy.locator('select[data-slot-assign]').first).to_be_in_viewport(ratio=1)
            page.screenshot(path=out / f"agy-{device}.png")
        saved = click("Preview only", "accounts/save")
        if saved["saved_to_disk"]:
            raise RuntimeError("Demo saved real configuration")
        expect(loc("#agents")).to_contain_text("Slot 1/2")
        expect(loc("#quickTeam")).to_have_text("7/7")
        loc("#accountsBtn").click()
        check_pools()
        loc("#copilotNoneRadio").check()
        expect(loc("#accountsSummary")).not_to_contain_text("Advisor:")
        expect(loc("#copilotNoneRadio")).to_be_checked()
        expect(loc("#copilotNoneRadio")).to_be_disabled()
        codex.locator('[data-rm-slot][aria-label$="codex-slot-4"]').click()
        click("Preview only", "accounts/save")
        expect(loc("#agents")).not_to_contain_text("Slot 1/2")
        expect(loc("#quickTeam")).to_have_text("6/6")
        if errors:
            raise RuntimeError(errors)
        report["complete"] = True
    finally:
        (out / f"{device}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        context.tracing.stop(path=out / f"{device}-trace.zip")
        context.close()
    print(device, report["http"], f"non_loopback={report.get('non_loopback')}", metrics, [step["button"] for step in report["steps"]], "errors", errors)


def check_live(browser, host, out):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.live_fixture import live_fixture

    with live_fixture(host) as (url, ws):
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        try:
            response = page.goto(url, wait_until="networkidle")
            expect(page.locator("#councilBox")).to_contain_text("No review yet")
            page.locator("#humanInput").click()
            page.keyboard.type("Check both peers", delay=20)
            hold = ws / ".hold-build"
            hold.touch()
            with page.expect_response(lambda r: r.url.endswith("/api/inject") and
                                      r.request.method == "POST") as post:
                page.get_by_role("button", name="Send & Run", exact=True).click()
            if not post.value.ok or not post.value.json()["engine_started"]:
                raise RuntimeError("Run did not start")
            motion = {}
            try:
                expect(page.locator(".running #pipeline .active")).to_be_visible(timeout=10000)
                pause = page.locator("#pauseBtn")
                expect(pause).to_be_enabled()
                pause.click()
                expect(page.locator("#statusPill")).to_have_text("Finishing turn")
                expect(pause).to_have_text("Resume")
                pause.click()
                expect(page.locator("#statusPill")).to_have_text("Running")
                for width, height in ((390, 844), (1440, 900)):
                    page.set_viewport_size({"width": width, "height": height})
                    for mode in ("reduce", "no-preference"):
                        page.emulate_media(reduced_motion=mode)
                        state = page.evaluate("""() => {
                          const name = selector =>
                            getComputedStyle(document.querySelector(selector), '::before').animationName;
                          return [name('#pipeline .active'), name('#statusPill'),
                                  document.documentElement.scrollWidth - innerWidth];
                        }""")
                        motion[f"{width}-{mode}"] = state
                        expected = ["none", "none", 0] if mode == "reduce" else ["flow", "live", 0]
                        if state != expected:
                            raise RuntimeError(motion)
            finally:
                hold.unlink(missing_ok=True)
            expect(page.locator("#councilBox")).to_contain_text("Verified both peer files", timeout=30000)
            expect(page.locator("#councilPill")).to_have_text("PASS")
            expect(page.locator("#slotState")).to_contain_text("Alpha · Slot 2/2 · 1 failover")
            expect(page.locator("#statusPill")).to_have_text("Ready to run")
            expect(page.locator("#accountPill")).to_have_text("Custom CLI")
            expect(pause).to_be_disabled()
            with page.expect_popup() as preview:
                page.locator("#preview").click()
            expect(preview.value.locator("body")).to_have_text("Alpha + Beta")
            preview_url = preview.value.url
            preview.value.close()
            if page.locator("#historyBtn").is_visible():
                page.locator("#historyBtn").click()
            for text in ("Check both peers", "Alpha completed", "Beta completed", "HOST GATE VERDICT"):
                if text not in (ws / "BOARD.md").read_text():
                    raise RuntimeError(text)
            report = {"motion": motion, "url": url, "server": response.server_addr(), "http": post.value.status,
                      "preview": preview_url, "preview_text": "Alpha + Beta",
                      "slots": page.locator("#slotState").inner_text(),
                      "board": page.locator("#boardPane").inner_text(),
                      "verdict": page.locator("#councilBox").inner_text()}
            (out / "two-peers.json").write_text(json.dumps(report, indent=2))
            expect(page.locator("#notice")).to_be_hidden(timeout=8000)
            page.screenshot(path=out / "two-peers.png")
            page.locator("#vi").click()
            expect(page.locator("#judgeBtn")).to_have_attribute(
                "title", "Chỉ chạy kiểm tra tầng 1 và hội đồng vùng 2, bỏ qua nhóm xây dựng")
            expect(page.locator("#councilBox .summary small")).to_have_text("Chấm nhanh · Mã thoát kiểm tra 0")
            gate = page.locator("#boardPane .msg p").first
            expect(gate).to_contain_text("Đạt · Điểm 97.2/100 · Chấm nhanh")
            expect(gate).to_contain_text("Nhóm xây dựng hoàn thành: 2/2")
            expect(gate).to_contain_text("1/1 phiếu hợp lệ, 1 đồng ý, cần ít nhất 1")
            expect(page.locator("#boardPane")).to_contain_text("Alpha completed its file.")
            page.locator("#en").click()
            expect(gate).to_contain_text("Council: 1/1 valid votes, 1 approved, 1 required")
            expect(page.locator("#councilBox .summary small")).to_have_text("fast · Verification exit 0")
            print(report)
        finally:
            page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="URL of a fresh demo, reachable from this client")
    parser.add_argument("output", type=Path, help="Private directory for traces and HTTP bodies")
    parser.add_argument("--live-host", help="Bind a separate disposable two-peer HUD to this trusted interface")
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    with sync_playwright() as pw:
        chromium = pw.chromium.launch()
        try:
            if args.live_host:
                check_live(chromium, args.live_host, args.output)
            check(chromium, args.url, args.output, "desktop", 1440, 900)
            check(chromium, args.url, args.output, "mobile", 390, 844)
        finally:
            chromium.close()

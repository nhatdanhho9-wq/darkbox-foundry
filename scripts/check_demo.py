"""Exercise a disposable demo through Chromium. Requires Playwright only on the test client."""
import argparse
import json
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check(browser, base, out, device, width, height):
    context = browser.new_context(viewport={"width": width, "height": height})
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
        expect(loc("#toolStat")).to_contain_text("Declared tools")
        expect(loc("#toolStat")).to_contain_text("2/2 online")
        expect(loc("#quickTools")).to_have_text("2/2 online")
        expect(loc("#chainStat")).to_contain_text("host PATH")
        expect(loc("#arsenalStat")).to_contain_text("$EVO_ARSENAL")
        report["labels"] = loc("#toolStat,#quickTools,#chainStat,#arsenalStat").all_inner_texts()
        metrics = page.evaluate("""() => {
          const box = s => document.querySelector(s).getBoundingClientRect()
          const lastMsg = box('#boardPane .msg:last-child')
          const hist = box('#historyBtn')
          return {overflow:document.documentElement.scrollWidth-innerWidth,
            historyTop:hist.top,
            historyBottom:hist.bottom,
            lastMsgBottom:lastMsg.bottom,
            clearance:box('#boardPane').bottom-lastMsg.bottom,
            historyOverlap:Math.max(0, lastMsg.bottom-hist.top),
            clipped:[...document.querySelectorAll('.msg,section,button,.chip,.judge,.tool')]
              .filter(e=>e.scrollWidth>e.clientWidth+1).map(e=>e.innerText)}
        }""")
        report["geometry"] = metrics
        if (metrics["overflow"] or metrics["clipped"] or metrics["historyBottom"] > height
                or metrics["clearance"] < 0 or metrics["historyOverlap"] > 0):
            raise RuntimeError(metrics)
        page.screenshot(path=out / f"foundry-hud-{device}-{width}x{height}.png")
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
        click("Pause", "toggle-pause")
        expect(loc("#statusPill")).to_have_text("Paused")
        report["steps"][-1]["dom"] = loc("#statusPill").inner_text()
        click("Resume", "toggle-pause")
        expect(loc("#statusPill")).to_have_text("Ready")
        report["steps"][-1]["dom"] = loc("#statusPill").inner_text()
        button("+ New Project").click()
        expect(loc("#projectModal")).to_be_visible()
        report["steps"].append({"button": "+ New Project", "dom": loc("#projectModal h2").inner_text()})
        title = "Browser check " + device
        loc("#title").press_sequentially(title, delay=20)
        saved = click("Create project", "new-project")
        expect(loc("#foundryName")).to_have_text(title)
        report["steps"][-1]["dom"] = loc("#foundryName").inner_text()
        message = "Check redirects and empty windows"
        loc("#humanInput").press_sequentially(message, delay=15)
        if not click("Send & Run", "inject")["engine_started"]:
            raise RuntimeError("The demo loop did not start")
        expect(loc("#statusPill")).to_have_text("Ready", timeout=18000)
        expect(loc("#boardPane")).to_contain_text("Demo round received", timeout=18000)
        if loc("#historyBtn").is_visible():
            loc("#historyBtn").click()
        expect(loc("#boardPane")).to_contain_text(message)
        expect(loc("#councilBox")).to_contain_text("Sample verdict")
        report["steps"][-1]["dom"] = loc("#boardPane").inner_text()
        loc("#runSelect").select_option(value=Path(saved["archived_to"]).name)
        click("Switch Project", "switch-run")
        expect(loc("#foundryName")).to_have_text("Pulse Monitor")
        expect(loc("#councilBox")).to_contain_text("95.8")
        expect(button("pulse.py")).to_be_visible()
        report["steps"][-1]["dom"] = loc("#foundryName").inner_text()
        if errors:
            raise RuntimeError(errors)
        report["complete"] = True
    finally:
        (out / f"{device}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        context.tracing.stop(path=out / f"{device}-trace.zip")
        context.close()
    print(device, report["http"], f"non_loopback={report.get('non_loopback')}", metrics, [step["button"] for step in report["steps"]], "errors", errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="URL of a fresh demo, reachable from this client")
    parser.add_argument("output", type=Path, help="Private directory for traces and HTTP bodies")
    args = parser.parse_args()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=True)
    with sync_playwright() as pw:
        chromium = pw.chromium.launch()
        try:
            check(chromium, args.url, args.output, "desktop", 1440, 900)
            check(chromium, args.url, args.output, "mobile", 390, 844)
        finally:
            chromium.close()

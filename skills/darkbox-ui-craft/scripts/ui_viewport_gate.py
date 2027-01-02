#!/usr/bin/env python3
"""DarkBox Hard Skill — Deterministic Real-DOM UI Overflow, Clipping, Contrast & PNG Gate.

Runs Playwright against any live URL or local HTML file across desktop/mobile viewports
(default 1440x900, 390x844), verifying:
  - 0px horizontal overflow (scrollWidth <= innerWidth + 1)
  - 0 console errors & 0 uncaught page errors
  - 0 clipped visible buttons/links/selects
  - WCAG luminance contrast >= min_contrast on visible interactive buttons
  - Valid PNG header + IEND trailer + SHA-256 on captured screenshots

Outputs structured JSON on stdout and exits 0 (PASS) or 1 (FAIL).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import struct
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
PNG_IEND = b"IEND\xaeB`\x82"
_RGB_RE = re.compile(r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)")


def parse_rgb(css_color: str) -> Optional[Tuple[int, int, int, float]]:
    m = _RGB_RE.search(css_color or "")
    if not m:
        return None
    r, g, b = int(float(m.group(1))), int(float(m.group(2))), int(float(m.group(3)))
    a = float(m.group(4)) if m.group(4) is not None else 1.0
    return max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)), max(0.0, min(1.0, a))


def relative_luminance(rgb: Tuple[int, int, int]) -> float:
    def _chan(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)


def blend_rgba(fg: Tuple[int, int, int, float], bg: Tuple[int, int, int]) -> Tuple[int, int, int]:
    a = max(0.0, min(1.0, fg[3]))
    return (
        int(round(fg[0] * a + bg[0] * (1.0 - a))),
        int(round(fg[1] * a + bg[1] * (1.0 - a))),
        int(round(fg[2] * a + bg[2] * (1.0 - a))),
    )


def effective_button_contrast(
    fg_css: str,
    bg_layers: Sequence[str],
    gradient_stops: Sequence[str] = (),
) -> Optional[float]:
    """Compute WCAG contrast compositing translucent ancestor/button layers and CSS gradients."""
    fg = parse_rgb(fg_css)
    if not fg:
        return None
    # Start from opaque canvas fallback (dark or light inferred from bottommost opaque layer)
    base: Tuple[int, int, int] = (255, 255, 255)
    for raw in reversed(list(bg_layers)):
        parsed = parse_rgb(raw)
        if parsed and parsed[3] > 0.0:
            base = blend_rgba(parsed, base)
    if gradient_stops:
        ratios: List[float] = []
        for raw_stop in gradient_stops:
            stop = parse_rgb(raw_stop)
            if stop:
                stop_rgb = blend_rgba(stop, base)
                fg_rgb = blend_rgba(fg, stop_rgb)
                ratios.append(contrast_ratio(fg_rgb, stop_rgb))
        if ratios:
            return min(ratios)
    fg_rgb = blend_rgba(fg, base)
    return contrast_ratio(fg_rgb, base)


def contrast_ratio(fg_rgb: Tuple[int, int, int], bg_rgb: Tuple[int, int, int]) -> float:
    l1 = relative_luminance(fg_rgb)
    l2 = relative_luminance(bg_rgb)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def verify_png_bytes(data: bytes) -> Dict[str, Any]:
    if not data.startswith(PNG_MAGIC) or len(data) < 33:
        return {"valid": False, "error": "invalid_png_header"}
    if not data.endswith(PNG_IEND):
        return {"valid": False, "error": "missing_png_iend"}
    width, height = struct.unpack(">II", data[16:24])
    return {
        "valid": width > 0 and height > 0,
        "width": width,
        "height": height,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def parse_viewports(raw: str) -> List[Tuple[int, int]]:
    out: List[Tuple[int, int]] = []
    for tok in (raw or "1440x900,390x844").split(","):
        tok = tok.strip().lower()
        if not tok:
            continue
        if "x" not in tok:
            raise ValueError(f"Invalid viewport {tok!r}; expected WIDTHxHEIGHT")
        w_s, h_s = tok.split("x", 1)
        w, h = int(w_s), int(h_s)
        if not (240 <= w <= 7680 and 240 <= h <= 4320):
            raise ValueError(f"Viewport out of bounds: {tok!r}")
        out.append((w, h))
    if not out:
        raise ValueError("At least one viewport is required")
    return out


_DOM_AUDIT_JS = """() => {
  const sw = document.documentElement.scrollWidth;
  const iw = window.innerWidth;
  const clipped = [];
  const buttons = [];
  const els = document.querySelectorAll('button, a, select, [role="button"]');
  const resolveBgLayers = (el) => {
    const layers = [];
    let cur = el;
    while (cur) {
      const bg = getComputedStyle(cur).backgroundColor;
      if (bg && bg !== 'transparent' && !bg.endsWith(', 0)') && !bg.endsWith(',0)')) {
        layers.push(bg);
        if (!bg.startsWith('rgba(') || bg.endsWith(', 1)') || bg.endsWith(',1)')) {
          break;
        }
      }
      cur = cur.parentElement;
    }
    if (!layers.length) {
      layers.push(getComputedStyle(document.body).backgroundColor || 'rgb(255, 255, 255)');
    }
    return layers;
  };
  const extractGradientStops = (cs) => {
    const img = cs.backgroundImage || '';
    if (!img || img === 'none' || !img.includes('gradient(')) return [];
    const matches = img.match(/rgba?\\([^)]+\\)/g);
    return matches ? matches : [];
  };
  for (const el of els) {
    const rect = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    if (rect.width < 4 || rect.height < 4 || cs.visibility === 'hidden' || cs.display === 'none' || parseFloat(cs.opacity || '1') < 0.1) {
      continue;
    }
    const label = (el.innerText || el.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ').slice(0, 60);
    if ((cs.overflowX === 'hidden' || cs.overflow === 'hidden') && el.scrollWidth > el.clientWidth + 2) {
      clipped.push({tag: el.tagName.toLowerCase(), id: el.id || '', label, scrollWidth: el.scrollWidth, clientWidth: el.clientWidth});
    }
    const isDisabled = Boolean(el.disabled) || el.getAttribute('aria-disabled') === 'true';
    if (!isDisabled && (el.tagName === 'BUTTON' || el.getAttribute('role') === 'button') && label) {
      buttons.push({
        id: el.id || '',
        label,
        fg: cs.color,
        bg_layers: resolveBgLayers(el),
        gradient_stops: extractGradientStops(cs),
      });
    }
  }
  const overlayOverlaps = [];
  const isVisible = (el, cs, r) =>
    r.width >= 4 && r.height >= 4 && cs.visibility !== 'hidden' && cs.display !== 'none' && parseFloat(cs.opacity || '1') >= 0.1;
  const overlays = Array.from(document.querySelectorAll('#notice, .toast, [role="status"], [role="alert"]')).filter(el => {
    if (el.closest('dialog')) return false;
    const cs = getComputedStyle(el);
    if (el.id !== 'notice' && cs.position !== 'fixed' && cs.position !== 'sticky') return false;
    const r = el.getBoundingClientRect();
    return isVisible(el, cs, r);
  });
  if (overlays.length) {
    const guarded = document.querySelectorAll(
      'header button, header a, header select, header .status, header [role="button"], ' +
      'nav button, nav a, .role-card .role-top, ' +
      '#compose button, #compose select, ' +
      '#councilBox .summary, #councilBox .score, #councilBox .judge, #councilBox button, #councilBox a'
    );
    for (const ov of overlays) {
      const o = ov.getBoundingClientRect();
      for (const ctl of guarded) {
        if (ov.contains(ctl) || ctl.contains(ov)) continue;
        const cs = getComputedStyle(ctl);
        const r = ctl.getBoundingClientRect();
        if (!isVisible(ctl, cs, r)) continue;
        if (r.left < o.right && r.right > o.left && r.top < o.bottom && r.bottom > o.top) {
          overlayOverlaps.push({
            overlay: ov.id || ov.getAttribute('role') || ov.className || 'overlay',
            target: ctl.id || (ctl.innerText || ctl.getAttribute('aria-label') || ctl.tagName).trim().slice(0, 40),
          });
        }
      }
    }
  }
  return {scrollWidth: sw, innerWidth: iw, overflowPx: Math.max(0, sw - iw), clipped: clipped.slice(0, 20), buttons, overlayOverlaps: overlayOverlaps.slice(0, 20)};
}"""


def audit_page(page, min_contrast: float = 4.5) -> Tuple[dict, List[Dict[str, Any]]]:
    """Audit an already open Playwright page, preserving dialogs and live state."""
    if not 1 <= min_contrast <= 21:
        raise ValueError("Contrast threshold must be between 1 and 21")
    dom = page.evaluate(_DOM_AUDIT_JS)

    low_contrast: List[Dict[str, Any]] = []
    for btn in dom.get("buttons", []):
        ratio = effective_button_contrast(
            btn.get("fg", ""),
            btn.get("bg_layers") or ([btn["bg"]] if btn.get("bg") else []),
            btn.get("gradient_stops") or (),
        )
        if ratio is None or ratio < min_contrast:
            low_contrast.append({"id": btn.get("id", ""), "label": btn.get("label", ""), "contrast": ratio})

    return dom, low_contrast


def run_ui_gate(
    url: str,
    *,
    viewports: Sequence[Tuple[int, int]] = ((1440, 900), (390, 844)),
    out_dir: Optional[pathlib.Path] = None,
    min_contrast: float = 3.5,
    wait_ms: int = 800,
    full_page: bool = False,
) -> Dict[str, Any]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        return {"ok": False, "url": url, "error": f"playwright_missing: {exc}", "failures": ["playwright_missing"]}

    target_url = url
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        target_url = pathlib.Path(url).expanduser().resolve().as_uri()

    chrome_bin = os.environ.get("CHROME_BIN") or shutil.which("google-chrome") or shutil.which("chromium")
    failures: List[str] = []
    vp_reports: List[Dict[str, Any]] = []
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        launch_kwargs: Dict[str, Any] = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
        try:
            browser = p.chromium.launch(**launch_kwargs)
        except Exception:
            if not chrome_bin:
                raise
            browser = p.chromium.launch(executable_path=chrome_bin, **launch_kwargs)
        try:
            for w, h in viewports:
                ctx = browser.new_context(viewport={"width": w, "height": h})
                page = ctx.new_page()
                console_errs: List[str] = []
                page_errs: List[str] = []
                page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: page_errs.append(str(e)))
                resp = page.goto(target_url, wait_until="networkidle", timeout=30000)
                if wait_ms > 0:
                    page.wait_for_timeout(wait_ms)
                dom, low_contrast = audit_page(page, min_contrast)
                if resp is not None and not resp.ok:
                    failures.append(f"{w}x{h}:http_status:{resp.status}")
                shot_meta: Optional[Dict[str, Any]] = None
                if out_dir is not None:
                    shot_path = out_dir / f"ui-{w}x{h}.png"
                    png_bytes = page.screenshot(path=str(shot_path), full_page=full_page)
                    shot_meta = {"file": shot_path.name, **verify_png_bytes(png_bytes)}
                    if not shot_meta.get("valid"):
                        failures.append(f"{w}x{h}:invalid_png:{shot_meta.get('error')}")

                if dom["overflowPx"] > 1:
                    failures.append(f"{w}x{h}:horizontal_overflow:{dom['overflowPx']}px")
                if console_errs:
                    failures.append(f"{w}x{h}:console_errors:{len(console_errs)}")
                if page_errs:
                    failures.append(f"{w}x{h}:page_errors:{len(page_errs)}")
                if dom["clipped"]:
                    failures.append(f"{w}x{h}:clipped_controls:{len(dom['clipped'])}")
                if dom.get("overlayOverlaps"):
                    failures.append(f"{w}x{h}:overlay_overlaps:{len(dom['overlayOverlaps'])}")
                if low_contrast:
                    failures.append(f"{w}x{h}:low_contrast_buttons:{len(low_contrast)}")

                vp_reports.append({
                    "viewport": f"{w}x{h}",
                    "http_status": resp.status if resp is not None else None,
                    "overflow_px": dom["overflowPx"],
                    "console_errors": console_errs[:10],
                    "page_errors": page_errs[:10],
                    "clipped": dom["clipped"],
                    "overlay_overlaps": dom.get("overlayOverlaps", []),
                    "low_contrast_buttons": low_contrast[:10],
                    "screenshot": shot_meta,
                })
                ctx.close()
        finally:
            browser.close()

    result = {
        "ok": len(failures) == 0,
        "url": target_url,
        "min_contrast": min_contrast,
        "viewports": vp_reports,
        "failures": failures,
    }
    if out_dir is not None:
        (out_dir / "ui-gate-report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DarkBox Hard Skill — Real-DOM UI Viewport & Contrast Gate")
    parser.add_argument("--url", required=True, help="Target HTTP(S) URL or local HTML file path")
    parser.add_argument("--viewports", default="1440x900,390x844", help="Comma-separated WIDTHxHEIGHT list")
    parser.add_argument("--out", default="", help="Optional output directory for PNGs and ui-gate-report.json")
    parser.add_argument("--min-contrast", type=float, default=3.5, help="Minimum button contrast ratio (default: 3.5)")
    parser.add_argument("--wait-ms", type=int, default=800, help="Extra settle wait in milliseconds after networkidle")
    parser.add_argument("--full-page", action="store_true", help="Capture full-page PNGs instead of viewport crops")
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.min_contrast <= 21 or args.wait_ms < 0:
            raise ValueError("Invalid contrast threshold or wait time")
        vps = parse_viewports(args.viewports)
        res = run_ui_gate(
            args.url,
            viewports=vps,
            out_dir=pathlib.Path(args.out) if args.out else None,
            min_contrast=args.min_contrast,
            wait_ms=args.wait_ms,
            full_page=args.full_page,
        )
    except Exception as exc:
        # Browser exceptions can include URLs with credentials or query strings.
        res = {"ok": False, "failures": [type(exc).__name__]}
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

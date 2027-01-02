"""The portable viewport gate must fail closed, including on invalid CLI input."""
import json
import runpy
import subprocess
import sys
import unittest
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / "skills/darkbox-ui-craft/scripts/ui_viewport_gate.py"


class ViewportCli(unittest.TestCase):
    def test_invalid_parameters_emit_json_failure_before_launch(self):
        for option, value in (("--min-contrast", "nan"), ("--min-contrast", "22"),
                              ("--viewports", "0x0"), ("--wait-ms", "-1")):
            with self.subTest(option=option, value=value):
                result = subprocess.run([sys.executable, str(GATE), "--url", str(GATE),
                                         option, value], capture_output=True, text=True)
                self.assertEqual(result.returncode, 1)
                self.assertFalse(json.loads(result.stdout)["ok"])

    def test_contrast_does_not_round_up_to_pass(self):
        gate = runpy.run_path(str(GATE))
        self.assertLess(gate["contrast_ratio"]((116, 119, 123), (255, 255, 255)), 4.5)

    def test_transparent_text_and_transparent_gradient_stop(self):
        ratio = runpy.run_path(str(GATE))["effective_button_contrast"]
        self.assertEqual(ratio("rgba(0,0,0,0)", ["rgb(255,255,255)"]), 1)
        self.assertEqual(ratio("rgb(0,0,0)", ["rgb(0,0,0)"],
                               ["rgb(255,255,255)", "rgba(0,0,0,0)"]), 1)

    def test_fixed_toast_overlapping_header_fails_gate_and_bottom_toast_passes(self):
        import shutil
        import tempfile
        try:
            import playwright  # noqa: F401
        except ImportError:
            self.skipTest("playwright not installed")
        if not (shutil.which("google-chrome") or shutil.which("chromium")):
            self.skipTest("chromium not installed")
        with tempfile.TemporaryDirectory(prefix="ui-gate-toast-") as td:
            bad_html = Path(td) / "bad.html"
            bad_html.write_text(
                "<!doctype html><html><body style='margin:0;background:#111;color:#fff'>"
                "<header style='display:flex;justify-content:flex-end;padding:12px'>"
                "<button id='accountsBtn' style='background:#222;color:#fff;padding:8px 12px'>Accounts</button></header>"
                "<div id='notice' role='status' style='position:fixed;top:10px;right:10px;background:#333;color:#fff;padding:10px'>Done</div>"
                "</body></html>",
                encoding="utf-8",
            )
            r_bad = subprocess.run(
                [sys.executable, str(GATE), "--url", str(bad_html), "--viewports", "1440x900", "--wait-ms", "50", "--min-contrast", "4.5"],
                capture_output=True, text=True, timeout=45,
            )
            self.assertEqual(r_bad.returncode, 1, r_bad.stdout)
            bad_data = json.loads(r_bad.stdout)
            self.assertFalse(bad_data["ok"])
            self.assertTrue(any("overlay_overlaps" in f for f in bad_data["failures"]), bad_data)

            good_html = Path(td) / "good.html"
            good_html.write_text(
                "<!doctype html><html><body style='margin:0;background:#111;color:#fff;min-height:900px'>"
                "<header style='display:flex;justify-content:flex-end;padding:12px'>"
                "<button id='accountsBtn' style='background:#222;color:#fff;padding:8px 12px'>Accounts</button></header>"
                "<div id='notice' role='status' style='position:fixed;bottom:14px;right:16px;background:#1e2430;color:#f8fafc;padding:10px'>Done</div>"
                "</body></html>",
                encoding="utf-8",
            )
            r_good = subprocess.run(
                [sys.executable, str(GATE), "--url", str(good_html), "--viewports", "1440x900", "--wait-ms", "50", "--min-contrast", "4.5"],
                capture_output=True, text=True, timeout=45,
            )
            self.assertEqual(r_good.returncode, 0, r_good.stdout)
            good_data = json.loads(r_good.stdout)
            self.assertTrue(good_data["ok"], good_data)

            compose_overlap_html = Path(td) / "compose_overlap.html"
            compose_overlap_html.write_text(
                "<!doctype html><html><body style='margin:0;background:#111;color:#fff;min-height:844px'>"
                "<form id='compose' style='position:fixed;bottom:12px;left:10px;right:10px'>"
                "<button id='sendRun' style='background:#f97316;color:#111;padding:8px 12px'>Send &amp; Run</button></form>"
                "<div id='notice' role='status' style='position:fixed;bottom:10px;left:10px;right:10px;background:#1e2430;color:#f8fafc;padding:10px'>Done</div>"
                "</body></html>",
                encoding="utf-8",
            )
            r_compose = subprocess.run(
                [sys.executable, str(GATE), "--url", str(compose_overlap_html), "--viewports", "390x844", "--wait-ms", "50", "--min-contrast", "4.5"],
                capture_output=True, text=True, timeout=45,
            )
            self.assertEqual(r_compose.returncode, 1, r_compose.stdout)
            compose_data = json.loads(r_compose.stdout)
            self.assertFalse(compose_data["ok"])
            self.assertTrue(any("overlay_overlaps" in f for f in compose_data["failures"]), compose_data)

            council_overlap_html = Path(td) / "council_overlap.html"
            council_overlap_html.write_text(
                "<!doctype html><html><body style='margin:0;background:#111;color:#fff;min-height:900px'>"
                "<section id='councilBox' style='position:fixed;bottom:12px;right:16px'>"
                "<div class='summary'><div class='score'>98.6</div></div></section>"
                "<div id='notice' role='status' style='position:fixed;bottom:14px;right:16px;background:#1e2430;color:#f8fafc;padding:10px'>Done</div>"
                "</body></html>",
                encoding="utf-8",
            )
            r_council = subprocess.run(
                [sys.executable, str(GATE), "--url", str(council_overlap_html), "--viewports", "1440x900", "--wait-ms", "50", "--min-contrast", "4.5"],
                capture_output=True, text=True, timeout=45,
            )
            self.assertEqual(r_council.returncode, 1, r_council.stdout)
            council_data = json.loads(r_council.stdout)
            self.assertFalse(council_data["ok"])
            self.assertTrue(any("overlay_overlaps" in f for f in council_data["failures"]), council_data)

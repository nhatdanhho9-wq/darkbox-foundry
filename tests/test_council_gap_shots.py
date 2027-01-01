"""Lock the demo evidence pack the Zone 2 council asked to see."""
from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from scripts.capture_council_gaps import REQUIRED_SHOTS

ROOT = Path(__file__).resolve().parents[1]
PNG = b"\x89PNG\r\n\x1a\n"


class CouncilGapShots(unittest.TestCase):
    def test_council_requested_states_have_distinct_captures(self) -> None:
        required = {
            "demo-paused-vi.png", "demo-plan-sent-vi.png", "demo-running-vi.png",
            "demo-simulate-vi.png", "demo-advisor-vi.png", "preview-pulse-vi.png",
            "capabilities-vi-1440.png", "new-project-vi-1440.png",
            "new-project-vi-390.png", "new-project-foot-vi-390.png",
            "accounts-live-vi-1440.png", "accounts-backup-vi-1440.png",
            "accounts-backup-vi-390.png", "accounts-claude-vi-390.png",
            "accounts-grok-vi-390.png", "accounts-opencode-vi-390.png",
        }
        self.assertFalse(required.difference(REQUIRED_SHOTS), required.difference(REQUIRED_SHOTS))
        self.assertEqual(len(set(REQUIRED_SHOTS)), len(REQUIRED_SHOTS))

    def test_trial_preserves_the_entire_published_gallery(self) -> None:
        from darkbox_foundry.judge import _collect_screenshots, _prepare_trial_view

        with tempfile.TemporaryDirectory() as tmp:
            primary = _collect_screenshots(ROOT, limit=6)
            view, attached, extra = _prepare_trial_view(Path(tmp), "Gallery", ROOT, primary)
            self.assertEqual(len(attached), 6)
            self.assertEqual((view / "README.md").read_bytes(), (ROOT / "README.md").read_bytes())
            for screenshot in (ROOT / "screenshots").glob("*.png"):
                rel = screenshot.relative_to(ROOT)
                with self.subTest(screenshot=rel.name):
                    self.assertIn(rel.as_posix(), extra)
                    self.assertEqual((view / rel).read_bytes(), screenshot.read_bytes())
            for name in REQUIRED_SHOTS:
                rel = Path("docs", "assets", "council-gaps", name)
                with self.subTest(name=name):
                    self.assertIn(rel.as_posix(), extra)
                    self.assertEqual((view / rel).read_bytes(), (ROOT / rel).read_bytes())

    def test_required_demo_shots_are_real_pngs(self) -> None:
        archive = ROOT / "docs" / "assets" / "council-gaps"
        evidence = ROOT / "evidence"
        seen = set()
        for name in REQUIRED_SHOTS:
            path = archive / name
            data = path.read_bytes()
            self.assertTrue(data.startswith(PNG), name)
            self.assertGreater(len(data), 8000, name)
            size = (390, 844) if name.endswith("-390.png") else (1440, 900)
            self.assertEqual(struct.unpack(">II", data[16:24]), size, name)
            self.assertFalse(data in seen, f"Duplicate screenshot at {name}")
            seen.add(data)
            self.assertFalse((evidence / name).exists(), f"{name} must live in docs/assets/council-gaps/, not evidence/")

    def test_capture_script_checks_the_unverified_flows(self) -> None:
        source = (ROOT / "scripts" / "capture_council_gaps.py").read_text(encoding="utf-8")
        for marker in (
            "Mô phỏng hoạt động",
            "/demo/pulse",
            "Tiếp theo:",
            "Đang chạy",
            "is-live",
            "Kết nối AI (MCP)",
            "Đổi dự án",
            "Gắn công cụ",
            "Xem thử",
            'data-vendor="opencode"',
            "judge_primary",
        ):
            self.assertIn(marker, source)


if __name__ == "__main__":
    unittest.main()

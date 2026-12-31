"""Lock the demo evidence pack the Zone 2 council asked to see."""
from __future__ import annotations

import unittest
from pathlib import Path

from scripts.capture_council_gaps import REQUIRED_SHOTS

ROOT = Path(__file__).resolve().parents[1]
PNG = b"\x89PNG\r\n\x1a\n"


class CouncilGapShots(unittest.TestCase):
    def test_required_demo_shots_are_real_pngs(self) -> None:
        archive = ROOT / "docs" / "assets" / "council-gaps"
        evidence = ROOT / "evidence"
        for name in REQUIRED_SHOTS:
            path = archive / name
            data = path.read_bytes()
            self.assertTrue(data.startswith(PNG), name)
            self.assertGreater(len(data), 8000, name)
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

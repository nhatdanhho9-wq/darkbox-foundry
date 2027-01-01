"""Regression tests locking README v0.4.5 parity, EN/VI hero captures, and full trial-pack visibility (#B3/#B5/#B6)."""
from __future__ import annotations

import pathlib
import re
import struct
import tempfile
import tomllib
import unittest

from darkbox_foundry.judge import _collect_screenshots, _prepare_trial_view

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class ReadmeAndHeroParityTests(unittest.TestCase):
    def test_readmes_use_v045_and_match_shared_backup_ui(self) -> None:
        readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        readme_vi = (REPO_ROOT / "README.vi.md").read_text(encoding="utf-8")

        self.assertLessEqual(len(readme_en.splitlines()), 350)
        self.assertLessEqual(len(readme_vi.splitlines()), 350)

        # #B5: No stale v0.4.4 verification header or obsolete paired-only backup wording
        self.assertNotIn("release verification (`v0.4.4`)", readme_en)
        self.assertIn("release verification (`v0.4.5`)", readme_en)
        self.assertNotIn("Bằng chứng kiểm chứng (`v0.4.4`)", readme_vi)
        self.assertIn("Bằng chứng kiểm chứng (`v0.4.5`)", readme_vi)

        self.assertNotIn("replace the primary it is paired with", readme_en)
        self.assertIn("New backups cover all primaries with the same CLI and role", readme_en)
        self.assertNotIn("[Paired backup]", readme_en)
        self.assertNotIn("[Device login and save]", readme_en)

        self.assertNotIn("thay tài khoản chính đã ghép", readme_vi)
        self.assertIn("dùng chung cho các tài khoản chính cùng CLI và vai trò", readme_vi)
        self.assertNotIn("[Ghép dự bị]", readme_vi)
        self.assertNotIn("[Đăng nhập thiết bị và lưu]", readme_vi)

    def test_en_and_vi_hero_screenshots_are_distinct_valid_pngs(self) -> None:
        readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        readme_vi = (REPO_ROOT / "README.vi.md").read_text(encoding="utf-8")

        self.assertIn("(docs/assets/foundry-hud-desktop.png)", readme_en)
        self.assertIn("(docs/assets/foundry-hud-mobile.png)", readme_en)
        self.assertIn("(docs/assets/vi-desktop.png)", readme_vi)
        self.assertIn("(docs/assets/vi-mobile.png)", readme_vi)

        expected_sizes = {
            "docs/assets/foundry-hud-desktop.png": (1440, 900),
            "docs/assets/foundry-hud-mobile.png": (390, 844),
            "docs/assets/vi-desktop.png": (1440, 900),
            "docs/assets/vi-mobile.png": (390, 844),
        }
        blobs = {}
        for rel, size in expected_sizes.items():
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), f"Missing hero PNG: {rel}")
            raw = path.read_bytes()
            self.assertTrue(raw.startswith(PNG_MAGIC), rel)
            self.assertGreater(len(raw), 15000, rel)
            self.assertEqual(struct.unpack(">II", raw[16:24]), size, rel)
            blobs[rel] = raw

        # English hero captures must not be byte-identical copies of Vietnamese captures
        self.assertNotEqual(blobs["docs/assets/foundry-hud-desktop.png"], blobs["docs/assets/vi-desktop.png"])
        self.assertNotEqual(blobs["docs/assets/foundry-hud-mobile.png"], blobs["docs/assets/vi-mobile.png"])

    def test_documented_modal_and_flow_screenshots_linked_and_not_truncated_in_trial_pack(self) -> None:
        readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        readme_vi = (REPO_ROOT / "README.vi.md").read_text(encoding="utf-8")

        required_en_links = (
            "evidence/widescreen-1920x1080-en.png",
            "evidence/widescreen-1920x1080-12shots-vi.png",
            "evidence/accounts-modal-vi.png",
            "evidence/quota-autohide-vi.png",
            "evidence/quota-revealed-vi.png",
            "evidence/mobile-390x844.png",
            "screenshots/mcp-remote-en-1440.png",
            "screenshots/oauth-consent-1440.png",
            "screenshots/bearer-field-en-1440.png",
            "screenshots/new-remote-en-1440.png",
            "screenshots/switch-running-en-1440.png",
            "screenshots/environment-en-1440.png",
            "screenshots/git-sync-vi-1440.png",
            "screenshots/git-export-vi-1440.png",
            "screenshots/git-pr-vi-1440.png",
            "screenshots/login-codex-vi-1440.png",
            "screenshots/login-grok-vi-1440.png",
            "screenshots/login-agy-vi-1440.png",
            "screenshots/login-opencode-vi-1440.png",
            "screenshots/runtime-panel-vi-1440.png",
            "screenshots/manual-login-claude-vi-1440.png",
            "screenshots/clone-vi-1440.png",
            "screenshots/relay-balance-vi-1440.png",
        )
        for rel in required_en_links:
            with self.subTest(guide="README.md", link=rel):
                self.assertIn(f"({rel})", readme_en)
                self.assertTrue((REPO_ROOT / rel).is_file(), f"Linked screenshot missing: {rel}")

        for rel in (
            "screenshots/mcp-remote-vi-1440.png",
            "screenshots/oauth-consent-vi-1440.png",
            "screenshots/oauth-consent-vi-390.png",
            "screenshots/switch-running-vi-1440.png",
            "screenshots/environment-vi-1440.png",
            "screenshots/bearer-field-vi-1440.png",
            "screenshots/new-remote-vi-1440.png",
            "screenshots/runtime-panel-vi-1440.png",
            "screenshots/git-export-vi-1440.png",
            "screenshots/login-codex-vi-1440.png",
        ):
            with self.subTest(guide="README.vi.md", link=rel):
                self.assertIn(f"({rel})", readme_vi)
                self.assertTrue((REPO_ROOT / rel).is_file(), f"Linked screenshot missing: {rel}")

        # Verify ALL 6 evidence/ captures and ALL screenshots/*.png enter the blind trial pack without truncation
        with tempfile.TemporaryDirectory(prefix="foundry-trial-all-") as td:
            primary = _collect_screenshots(REPO_ROOT, limit=6)
            self.assertEqual(len(primary), 6)
            view, attached, extra = _prepare_trial_view(pathlib.Path(td), "BlindTrial", REPO_ROOT, primary)
            self.assertEqual(len(attached), 6)
            ev_files = sorted(p.name for p in (view / "evidence").glob("*.png"))
            self.assertEqual(len(ev_files), 6, ev_files)
            all_screenshots = sorted(p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / "screenshots").glob("*.png"))
            missing = [s for s in all_screenshots if s not in extra or not (view / s).is_file()]
            self.assertEqual(missing, [], f"Screenshots truncated from blind trial view: {missing}")

    def test_r004_github_mcp_guidance_and_linked_images_enter_trial_pack(self) -> None:
        readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        readme_vi = (REPO_ROOT / "README.vi.md").read_text(encoding="utf-8")
        version = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        package = (REPO_ROOT / "darkbox_foundry" / "__init__.py").read_text(encoding="utf-8")

        self.assertEqual(version, "0.4.5")
        self.assertIn(f'__version__ = "{version}"', package)
        self.assertIn(f"version-{version}", readme_en)
        self.assertIn(f"version-{version}", readme_vi)
        self.assertLessEqual(len(readme_en.splitlines()), 350)
        self.assertLessEqual(len(readme_vi.splitlines()), 350)
        self.assertNotIn("configure [advisor] in foundry.toml for live CLI", readme_en)
        self.assertNotIn("URL GitHub HTTPS", readme_en)
        self.assertNotIn("URL GitHub HTTPS", readme_vi)

        for guide, phrases in (
            (readme_en, (
                "Sign in to GitHub",
                "does not run `gh auth setup-git`",
                "Remote HTTPS URL",
                "GitLab",
                "env.PYTHONPATH",
                "ops_room_dir/mcp.token",
                "FOUNDRY_MCP_TOKEN",
                "Bearer <TOKEN>",
                "Do not publish the unauthenticated HUD",
                "Before the first review the Council mark is neutral, not a failed gate.",
                "writes `foundry.toml` only after the run ends",
                "An unbound advisor points at **Accounts & Roles**",
                "Open Separate Box",
                "Action Needed",
                "Council Brief",
                "screenshots/zip-blocked-en-1440.png",
                "screenshots/git-sync-vi-1440.png",
                "screenshots/git-button-vi-1440.png",
                "screenshots/separate-vi-1440.png",
                "screenshots/folder-ready-en-1440.png",
                "integer `project_epoch`",
                "POST /api/switch-run",
                "HTTP 409 `PROJECT_CHANGED`",
                "With no signed-in agents",
                "screenshots/github-login-en-1440.png",
                "screenshots/council-brief-en-1440.png",
                "screenshots/action-needed-en-1440.png",
                "screenshots/upload-folder-en-1440.png",
                "screenshots/upload-zip-en-1440.png",
                "screenshots/separate-open-en-1440.png",
                "screenshots/roles-queued-en-1440.png",
                "screenshots/start-stale-en-390.png",
                "screenshots/start-stale-en-1440.png",
                "screenshots/project-change-en-390.png",
            )),
            (readme_vi, (
                "Đăng nhập GitHub",
                "không chạy `gh auth setup-git`",
                "URL HTTPS từ xa",
                "GitLab",
                "env.PYTHONPATH",
                "ops_room_dir/mcp.token",
                "FOUNDRY_MCP_TOKEN",
                "Bearer <TOKEN>",
                "Không mở công khai HUD không đăng nhập",
                "dấu trung tính trên thẻ Hội đồng, không phải cổng lỗi",
                "chỉ ghi `foundry.toml` sau khi lượt kết thúc",
                "Tài khoản & Vai trò",
                "Mở hộp riêng",
                "Cần Bạn Hỗ Trợ",
                "Tổng hợp đề xuất",
                "screenshots/zip-blocked-vi-390.png",
                "screenshots/git-sync-vi-1440.png",
                "screenshots/folder-ready-vi-1440.png",
                "screenshots/separate-vi-1440.png",
                "số nguyên `project_epoch`",
                "POST /api/switch-run",
                "HTTP 409 `PROJECT_CHANGED`",
                "Khi chưa có tác nhân",
                "screenshots/github-login-vi-1440.png",
                "screenshots/council-brief-vi-1440.png",
                "screenshots/action-needed-vi-1440.png",
                "screenshots/upload-folder-vi-1440.png",
                "screenshots/upload-zip-vi-1440.png",
                "screenshots/separate-open-vi-1440.png",
                "screenshots/roles-queued-vi-1440.png",
                "screenshots/start-stale-vi-390.png",
                "screenshots/start-stale-vi-1440.png",
                "screenshots/project-change-vi-390.png",
            )),
        ):
            for phrase in (*phrases, "POST /api/start", "POST /api/judge", "POST /api/toggle-pause",
                           '"paused": true', '"paused": false', "darkbox_run_control"):
                with self.subTest(phrase=phrase):
                    self.assertIn(phrase, guide)

        must_pack = (
            "screenshots/zip-blocked-en-1440.png",
            "screenshots/zip-blocked-en-390.png",
            "screenshots/git-sync-vi-1440.png",
            "screenshots/git-button-vi-1440.png",
            "screenshots/separate-vi-1440.png",
            "screenshots/folder-ready-en-1440.png",
            "screenshots/folder-ready-vi-1440.png",
            "docs/assets/council-gaps/accounts-live-vi-1440.png",
            "docs/assets/council-gaps/accounts-backup-vi-1440.png",
            "docs/assets/council-gaps/accounts-backup-vi-390.png",
            "docs/assets/council-gaps/accounts-claude-vi-390.png",
            "docs/assets/council-gaps/accounts-grok-vi-390.png",
            "docs/assets/council-gaps/accounts-opencode-vi-390.png",
            "docs/assets/council-gaps/accounts-opencode-vi.png",
            "docs/assets/council-gaps/accounts-foot-vi-390.png",
        )
        linked_en = set(re.findall(r"\]\(([^)\s]+\.(?:png|jpg|jpeg|webp))\)", readme_en, flags=re.I))
        linked_vi = set(re.findall(r"\]\(([^)\s]+\.(?:png|jpg|jpeg|webp))\)", readme_vi, flags=re.I))
        self.assertTrue((set(must_pack) - {"screenshots/zip-blocked-en-390.png"}).issubset(linked_en | linked_vi))
        for rel in linked_en | linked_vi:
            self.assertTrue((REPO_ROOT / rel).is_file(), rel)

        with tempfile.TemporaryDirectory(prefix="foundry-trial-r004-") as td:
            primary = _collect_screenshots(REPO_ROOT, limit=6)
            view, attached, extra = _prepare_trial_view(pathlib.Path(td), "R004Links", REPO_ROOT, primary)
            packed = set(extra)
            primary_names = {pathlib.Path(shot).name for shot in attached}
            for rel in sorted(linked_en | set(must_pack)):
                with self.subTest(packed=rel):
                    self.assertTrue((REPO_ROOT / rel).is_file(), rel)
                    rel_path = pathlib.Path(rel)
                    in_view = (view / rel).is_file() or (rel_path.name in primary_names and (view / rel_path.name).is_file())
                    self.assertTrue(in_view, rel)
                    if rel in must_pack:
                        self.assertIn(rel, packed, rel)
                        self.assertEqual((view / rel).read_bytes(), (REPO_ROOT / rel).read_bytes())


if __name__ == "__main__":
    unittest.main()

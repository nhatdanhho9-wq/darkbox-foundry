"""Lock Git banner copy so Vietnamese mode does not leave the new ZIP warnings in English."""
from __future__ import annotations

import unittest
from pathlib import Path

HUD = (Path(__file__).resolve().parents[1] / "darkbox_foundry" / "hud.py").read_text(encoding="utf-8")


class GitBannerI18nTests(unittest.TestCase):
    def test_git_banner_translates_dynamic_text(self) -> None:
        self.assertIn("el.textContent=tr(msg||'');", HUD)
        self.assertIn(
            "'Demo preview: Git pull and push are disabled (Download .zip still works).':'Bản mô phỏng: đã tắt kéo và đẩy Git (vẫn tải được tệp .zip).'",
            HUD,
        )
        self.assertIn(
            "'ZIP download blocked. Remove tokens or private keys from your files and try again.':'Đã chặn tải ZIP. Hãy xóa mã truy cập hoặc khóa riêng trong tệp rồi thử lại.'",
            HUD,
        )

    def test_manual_powershell_restores_grok_home(self) -> None:
        self.assertIn('apply.push(\'$env:GROK_HOME="$p\\\\.grok"\');', HUD)
        self.assertIn("restore.push('$env:GROK_HOME=$og');", HUD)
        self.assertIn("finally { ${restore.join('; ')} }", HUD)
        self.assertNotIn("'; $env:GROK_HOME=$p'", HUD)


if __name__ == "__main__":
    unittest.main()

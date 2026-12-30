"""Published setup instructions and defaults must agree with the shipped CLI."""
import json
import pathlib
import re
import subprocess
import sys
import tomllib
import unittest

from darkbox_foundry.doctor import generate_auto_config

ROOT = pathlib.Path(__file__).resolve().parents[1]


class ReleaseDocsTests(unittest.TestCase):
    def test_language_defaults_in_example_and_generated_configs(self):
        for text in (generate_auto_config({}), (ROOT / "foundry.example.toml").read_text(encoding="utf-8")):
            cfg = tomllib.loads(text)
            self.assertEqual(cfg["foundry"]["ui_language"], "en")
            self.assertEqual(cfg["foundry"]["report_language"], "en")
            self.assertEqual(cfg["environment"]["extra_devices"], [])

    def test_both_language_guides_link_existing_files_and_explain_mcp(self):
        for name in ("README.md", "README.vi.md"):
            guide = (ROOT / name).read_text(encoding="utf-8")
            with self.subTest(guide=name):
                self.assertIn("English", guide[:150])
                self.assertIn("Tiếng Việt", guide[:150])
                other = "README.md" if name == "README.vi.md" else "README.vi.md"
                self.assertIn(f"]({other})", guide[:150])
                for required in ("Commander AI", "foundry mcp", "POST /mcp",
                                 "FOUNDRY_MCP_TOKEN", "blind_user_trial", "usage_hint",
                                 "report_language", "[advisor]", "extra_devices", "darkbox_screenshot"):
                    self.assertIn(required, guide)
                for link in re.findall(r"\]\(([^)\s]+)\)", guide):
                    if not link.startswith(("https://", "http://", "#")):
                        self.assertTrue((ROOT / link.split("#")[0]).is_file(), link)

    def test_example_mcp_args_match_installed_helper(self):
        example = json.loads((ROOT / ".mcp.json.example").read_text(encoding="utf-8"))["mcpServers"]["darkbox"]
        result = subprocess.run(
            [sys.executable, "-m", "darkbox_foundry.cli", "mcp", "--config", "foundry.example.toml", "--print-config"],
            cwd=ROOT, capture_output=True, check=True, timeout=10,
        )
        entry = json.loads(result.stdout)["mcpServers"]["darkbox"]
        self.assertEqual(example["command"], "foundry")
        self.assertEqual(entry["args"][-3:-1], example["args"][:-1])
        self.assertEqual(pathlib.Path(entry["args"][-1]), ROOT / "foundry.example.toml")

"""Check onboarding from a project outside the source tree."""
from pathlib import Path
import tempfile
import unittest

from darkbox_foundry.cli import _resolve_paths, load_config


class StarterAssets(unittest.TestCase):
    def test_external_project_finds_pack_rules_and_skill(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "foundry.toml"
            config.write_text('[foundry]\npacks = ["gpu-ml"]\n', encoding="utf-8")
            loaded = load_config(config)
            self.assertTrue(loaded["environment"]["gpu"])
            paths = _resolve_paths(loaded, root)
            self.assertTrue(paths["rules_file"].is_file())
            self.assertTrue((paths["skills_dir"] / "verification-first" / "SKILL.md").is_file())
            self.assertEqual(paths["workspace_dir"], root.resolve() / "workspace")

    def test_project_overrides_win_and_missing_custom_paths_stay_explicit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "foundry.toml"
            config.write_text('[foundry]\nrules_file = "team.md"\n', encoding="utf-8")
            (root / "skills").mkdir()
            (root / "packs").mkdir()
            (root / "packs" / "gpu-ml.toml").write_text("[environment]\ngpu = false\n", encoding="utf-8")
            loaded = load_config(config, ["gpu-ml"])
            self.assertFalse(loaded["environment"]["gpu"])
            paths = _resolve_paths(loaded, root)
            self.assertEqual(paths["rules_file"], root.resolve() / "team.md")
            self.assertEqual(paths["skills_dir"], root.resolve() / "skills")
            with self.assertRaises(FileNotFoundError):
                load_config(config, ["custom/web-fullstack.toml"])

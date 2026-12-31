"""A first-time trial must not inherit implementation clues or gate scores."""
from pathlib import Path
import sys
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec, ExecResult, build_command_and_env
from darkbox_foundry.judge import run_hybrid_judge


class TrialBoundary(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.ws, self.ops = root / "work", root / "ops"
        self.ws.mkdir()
        self.judges = [AgentSpec("Trial", "codex", str(root / "profile"), focus="blind_user_trial")]
        self.peers = [{"agent": "internal-one", "ok": True, "rc": 0},
                      {"agent": "internal-two", "ok": False, "rc": 1}]

    def test_trial_receives_only_user_facing_context(self):
        (self.ws / "README.md").write_text("Start using the green button")
        for filename in ("BOARD.md", "CAPABILITY_MAP.md", "internal-engine.py"):
            (self.ws / filename).write_text("internal-only")
        prompts = []
        seen = []

        def review(spec, prompt, cwd, **options):
            prompts.append(prompt)
            seen.append(Path(cwd))
            return ExecResult(True, 0, '{"score":90,"pass":true,"summary":"Works"}', "", 0, False, [])

        result = run_hybrid_judge(self.ws, self.ops, self.judges, executor=review,
                                  verify_cmd=[sys.executable, "-c", "print('verified')"],
                                  builder_results=self.peers)
        self.assertIn("PARTIAL_BUILDER_PARTICIPATION", str(result["layer1"]["warnings"]))
        self.assertEqual(len(prompts), 1)
        self.assertIn("Start using the green button", prompts[0])
        self.assertIn("user-facing pack", prompts[0])
        self.assertIn("do NOT run shell commands", prompts[0])
        for spoiler in ("internal-", "LAYER 1 RESULT", "PARTIAL_BUILDER_PARTICIPATION", "WORKSPACE FILES"):
            self.assertNotIn(spoiler, prompts[0])
        self.assertEqual(len(seen), 1)
        pack = seen[0]
        self.assertEqual(sorted(p.name for p in pack.iterdir()), ["README.md"])
        self.assertNotIn(self.ws.resolve(), pack.resolve().parents)
        self.assertEqual((pack / "README.md").read_text(encoding="utf-8"), "Start using the green button")
        command, _env = build_command_and_env(
            self.judges[0], "review", pack, read_only=True, judge_backend="docker",
            docker_image="darkbox-foundry-sandbox:latest",
        )
        joined = " ".join(command)
        self.assertIn(f"{pack.resolve()}:/workspace:ro", joined)
        self.assertNotIn(f"{self.ws.resolve()}:/workspace", joined)
        self.assertNotIn(":/arsenal", joined)

    def test_trial_packages_readme_referenced_images_without_leaking_code_or_symlinks(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
        (self.ws / "evidence").mkdir()
        for i in range(1, 7):
            (self.ws / "evidence" / f"main-{i}.png").write_bytes(png)
        assets = self.ws / "docs" / "assets"
        gaps = assets / "council-gaps"
        gaps.mkdir(parents=True)
        (assets / "hero.png").write_bytes(png)
        (gaps / "modal-a.png").write_bytes(png)
        (gaps / "modal-b.png").write_bytes(png)
        # Non-image files in the referenced directory must NEVER enter the trial pack.
        (gaps / "secret.py").write_text("SECRET = 1\n", encoding="utf-8")
        (gaps / "notes.md").write_text("internal note\n", encoding="utf-8")
        (gaps / ".hidden.png").write_bytes(png)
        # Out-of-tree target and symlink must NEVER enter the trial pack.
        outside = self.ws.parent / "outside.png"
        outside.write_bytes(png)
        symlink_created = False
        try:
            (gaps / "escape.png").symlink_to(outside)
            symlink_created = True
        except OSError:
            pass
        (self.ws / "BOARD.md").write_text("internal board\n", encoding="utf-8")
        (self.ws / "CAPABILITY_MAP.md").write_text("internal caps\n", encoding="utf-8")
        (self.ws / "README.md").write_text(
            "# App\n"
            "![Hero](docs/assets/hero.png)\n"
            "![Escape](../outside.png)\n"
            "Extra shots live in `docs/assets/council-gaps/` and `[board](BOARD.md)`.\n",
            encoding="utf-8",
        )

        captured = {}

        def review(spec, prompt, cwd, **options):
            captured["prompt"] = prompt
            captured["cwd"] = Path(cwd)
            captured["images"] = list(options.get("images") or [])
            return ExecResult(True, 0, '{"score":92,"pass":true,"summary":"Verified"}', "", 0, False, [])

        result = run_hybrid_judge(
            self.ws,
            self.ops,
            self.judges,
            executor=review,
            verify_cmd=[sys.executable, "-c", "print('verified')"],
        )
        self.assertTrue(result["final_pass"])
        pack = captured["cwd"]
        # Codex -i image attachments stay bounded to the 6 curated primary shots.
        self.assertEqual(len(captured["images"]), 6)
        # README-referenced user-facing images are copied at their relative paths.
        self.assertTrue((pack / "docs" / "assets" / "hero.png").is_file())
        self.assertTrue((pack / "docs" / "assets" / "council-gaps" / "modal-a.png").is_file())
        self.assertTrue((pack / "docs" / "assets" / "council-gaps" / "modal-b.png").is_file())
        # Non-images, hidden files, symlinks, path-traversal targets, and internal files stay out.
        for forbidden in (
            pack / "BOARD.md",
            pack / "CAPABILITY_MAP.md",
            pack / "outside.png",
            pack / "docs" / "assets" / "council-gaps" / "secret.py",
            pack / "docs" / "assets" / "council-gaps" / "notes.md",
            pack / "docs" / "assets" / "council-gaps" / ".hidden.png",
        ):
            self.assertFalse(forbidden.exists(), f"Leaked into trial view: {forbidden}")
        if symlink_created:
            self.assertFalse((pack / "docs" / "assets" / "council-gaps" / "escape.png").exists())
        self.assertIn("docs/assets/hero.png", captured["prompt"])
        self.assertIn("docs/assets/council-gaps/modal-a.png", captured["prompt"])
        self.assertIn("Additional README-referenced screenshots", captured["prompt"])

        # When > 6 extra screenshots are referenced, prompt summarizes by directory cleanly.
        for j in range(1, 9):
            (gaps / f"extra-{j:02d}.png").write_bytes(png)
        captured.clear()
        result2 = run_hybrid_judge(
            self.ws,
            self.ops,
            self.judges,
            executor=review,
            verify_cmd=[sys.executable, "-c", "print('verified')"],
        )
        self.assertTrue(result2["final_pass"])
        self.assertEqual(len(captured["images"]), 6)
        self.assertIn("docs/assets/council-gaps/ (10 images)", captured["prompt"])
        self.assertIn("modal-a.png", captured["prompt"])
        self.assertIn("extra-08.png", captured["prompt"])
        self.assertTrue((captured["cwd"] / "docs" / "assets" / "council-gaps" / "extra-08.png").is_file())

    def test_partial_run_without_verification_cannot_reach_review(self):
        result = run_hybrid_judge(self.ws, self.ops, self.judges, builder_results=self.peers,
                                  executor=lambda *a, **kw: self.fail("Unverified partial round"))
        self.assertTrue(result["layer2"]["skipped"])
        self.assertFalse(result["final_pass"])

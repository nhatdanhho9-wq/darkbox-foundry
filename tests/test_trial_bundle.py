"""Regression gates for the physical blind trial directory and browser evidence."""
from pathlib import Path
import struct
import tempfile
import unittest

from darkbox_foundry.judge import _collect_screenshots, _prepare_trial_view
from scripts.capture_council_gaps import FLOW_NAMES, FLOW_SIZES, REQUIRED_SHOTS

ROOT = Path(__file__).resolve().parents[1]


class TrialBundle(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ops = Path(temp.name) / "ops"
        self.ws = self.ops.parent / "app"
        self.ws.mkdir()

    def image(self, rel):
        path = self.ws / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + rel.encode())
        return path

    def test_short_readme_keeps_complete_galleries_at_original_paths(self):
        primary = [self.image(f"evidence/{i}.png") for i in range(6)]
        gaps = [self.image("docs/assets/council-gaps/" + name) for name in REQUIRED_SHOTS]
        screens = [self.image(f"screenshots/{i}.png") for i in range(145)]
        screens.append(self.image("screenshots/zip-blocked-en-1440.png"))
        (self.ws / "README.md").write_text("[ZIP](screenshots/zip-blocked-en-1440.png)")
        view, shots, extra = _prepare_trial_view(self.ops, "Trial", self.ws, _collect_screenshots(self.ws))
        self.assertEqual(len(shots), 6)
        self.assertCountEqual(extra, [p.relative_to(self.ws).as_posix() for p in gaps + screens])
        for src in primary + gaps + screens:
            self.assertEqual((view / src.relative_to(self.ws)).read_bytes(), src.read_bytes())

    def test_six_primary_images_do_not_consume_extra_budget(self):
        primary = [self.image(f"evidence/{i}.png") for i in range(6)]
        for i in range(260):
            self.image(f"screenshots/{i:03}.png")
        (self.ws / "README.md").write_text("See `evidence/`, `screenshots/` and [last](screenshots/259.png)")
        view, shots, extra = _prepare_trial_view(self.ops, "Trial", self.ws, list(map(str, primary)))
        self.assertEqual((len(shots), len(set(extra))), (6, 256))
        self.assertIn("screenshots/259.png", extra)
        self.assertEqual(len(list((view / "screenshots").glob("*.png"))), 256)

    def test_translated_guide_image_links_keep_their_paths_without_old_assets(self):
        image = self.image("docs/assets/vi-mobile.png")
        other = self.image("custom/logo.png")
        self.image("docs/assets/obsolete.png")
        (self.ws / "README.md").write_text("See ([logo](custom/logo.png))")
        (self.ws / "README.vi.md").write_text("See ([mobile](docs/assets/vi-mobile.png))")
        view, shots, extra = _prepare_trial_view(self.ops, "Trial", self.ws, [str(other)])
        self.assertEqual(extra, ["docs/assets/vi-mobile.png"])
        self.assertEqual((view / extra[0]).read_bytes(), image.read_bytes())
        self.assertEqual((view / "custom/logo.png").read_bytes(), other.read_bytes())
        self.assertFalse((view / "README.vi.md").exists())

    def test_published_flows_are_bilingual_at_native_sizes(self):
        for name in FLOW_NAMES:
            for lang in ("en", "vi"):
                for width, height in FLOW_SIZES:
                    path = ROOT / "screenshots" / f"{name}-{lang}-{width}.png"
                    with self.subTest(image=path.name):
                        data = path.read_bytes()
                        self.assertGreater(len(data), 8000)
                        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                        self.assertEqual(struct.unpack(">II", data[16:24]), (width, height))

    def test_internal_round_images_stay_out_even_when_linked_or_attached(self):
        public = self.image("screenshots/visible.png")
        internal = [self.image(rel) for rel in (
            "inbox/peer.png", "outbox/evidence/draft.png", "ops_room/verdicts/private.png",
            "release-ops/trial_views/earlier.png", "OUTBOX/review.png",
        )]
        (self.ws / "README.md").write_text(
            "[draft](outbox/evidence/draft.png) [peer](inbox/peer.png) "
            "[private](ops_room/verdicts/private.png) [review](OUTBOX/review.png)")
        (self.ws / "README.vi.md").write_text("See `release-ops/trial_views/`")
        view, attached, extra = _prepare_trial_view(
            self.ops, "Trial", self.ws, list(map(str, internal + [public])))
        self.assertEqual([Path(p).name for p in attached], [public.name])
        self.assertEqual(extra, [])
        self.assertEqual({p.name for p in view.rglob("*.png")}, {public.name})
        self.assertEqual(_collect_screenshots(self.ws), [str(public)])

    def test_runtime_directories_do_not_take_public_evidence_slots(self):
        published = {str(self.image(f"evidence/{i}.png")) for i in range(6)}
        draft = self.image("outbox/evidence/mobile-review.png")
        self.assertEqual(set(_collect_screenshots(self.ws)), published)
        view, _, extra = _prepare_trial_view(self.ops, "Trial", self.ws, [])
        self.assertEqual(len(extra), 6)
        self.assertFalse((view / draft.relative_to(self.ws)).exists())

    def test_private_and_indirect_attachments_stay_out(self):
        good = self.image("screenshots/visible.png")
        private = self.image("screenshots/.aws/photo.png")
        large = self.image("screenshots/large.png")
        with large.open("ab") as stream:
            stream.truncate(5_000_001)
        linked = self.ws / "docs"
        linked.symlink_to(self.ws / "internal", target_is_directory=True)
        self.image("internal/assets/council-gaps/linked.png")
        (self.ws / "README.md").write_text("See `docs/assets/council-gaps/` and `screenshots/`")
        bad = [private, large, linked / "assets/council-gaps/linked.png", self.ws / "README.md"]
        view, shots, extra = _prepare_trial_view(self.ops, "Trial", self.ws, list(map(str, bad + [good])))
        self.assertEqual([Path(p).name for p in shots], [good.name])
        self.assertEqual(extra, [])
        self.assertEqual({p.name for p in view.rglob("*") if p.is_file()}, {"README.md", good.name})


if __name__ == "__main__":
    unittest.main()

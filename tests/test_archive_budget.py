"""Every expanded byte, including intermediate compressed files, consumes the same budget."""
import gzip
import io
import unittest
import zipfile
from unittest.mock import patch

from darkbox_foundry.hygiene import scan_payload


def zipped(*members):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for i, member in enumerate(members):
            archive.writestr(f"part-{i}", member)
    return out.getvalue()


class ArchiveBudget(unittest.TestCase):
    def check_boundary(self, payload, expanded):
        for offset in (0, -1):
            with self.subTest(limit=expanded + offset), patch.dict(
                    scan_payload.__globals__, MAX_EXPANDED_BYTES=expanded + offset):
                labels = scan_payload(io.BytesIO(payload), len(payload), check_private_ips=True)
                self.assertEqual(labels, [] if not offset else [("", "archive_limit")])

    def test_intermediate_bytes_count_at_exact_limit(self):
        leaf = b"X" * 4096
        for inner in (zipped(leaf), gzip.compress(leaf)):
            for outer in (zipped(inner), gzip.compress(inner)):
                with self.subTest(inner=inner[:2], outer=outer[:2]):
                    self.check_boundary(outer, len(inner) + len(leaf))

    def test_sibling_archives_share_one_budget(self):
        leaf = b"X" * 4096
        a, b = gzip.compress(leaf), zipped(leaf)
        self.check_boundary(zipped(a, b), len(a) + len(b) + 2 * len(leaf))

"""The regular-file streaming path must retain OAuth staging checks."""
import base64
import io
import json
from pathlib import Path
import tempfile
import unittest

from darkbox_foundry.hygiene import scan_payload
from darkbox_foundry.judge import promote_clean_tree, scan_secret_hygiene


class ProfileStream(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.ws, self.slot, self.dest = [root / name for name in ("scratch", "slot", "host")]
        self.ws.mkdir()
        self.slot.mkdir()
        self.secret = b"opaque_fixture_67518423-89562401"
        self.auth = self.slot / "auth.json"
        self.auth.write_text(json.dumps({"access_token": self.secret.decode()}))

    def assert_blocked(self, data):
        (self.ws / "artifact").write_bytes(data)
        result = scan_secret_hygiene(self.ws, profile_dirs=[self.slot])
        self.assertFalse(result["clean"])
        self.assertIn("profile_", result["hits"][0])
        self.assertNotIn(self.secret.decode(), json.dumps(result))
        self.assertIn("artifact", promote_clean_tree(self.ws, self.dest, [self.slot]))
        self.assertFalse((self.dest / "artifact").exists())

    def test_threshold_and_late_payload(self):
        for size in (249999, 250000, 250001, 1000003):
            with self.subTest(size=size):
                self.assert_blocked(b"\0" * (size - len(self.secret)) + self.secret)

    def test_raw_and_wrapped_variants_split_across_multiple_chunks(self):
        for variant in (self.secret, base64.b64encode(self.secret), self.secret.hex().upper().encode()):
            with self.subTest(length=len(variant)):
                midpoint = len(variant) // 2
                self.assert_blocked(b"\0" * (262144 - midpoint) + variant + b"\0" * 100)
                self.assert_blocked(b"\0" * 262100 + variant[:midpoint] + b" \n" * 200000 + variant[midpoint:])

    def test_whole_profile_copy_above_parse_limit(self):
        self.auth.write_bytes(b" " * 300000 + b'{"data": 7}')
        self.assert_blocked(self.auth.read_bytes())

    def test_substring_from_oversized_profile_is_documented_parse_limit(self):
        # SECURITY_MODEL: auth files >250_000 bytes are fingerprinted by full-file SHA-256 only.
        # Exact file copies are caught, while an opaque non-regex substring extracted from an
        # oversized auth file is intentionally outside the in-memory substring parse cap.
        opaque_only = b"oversized_profile_opaque_9182736455"
        self.auth.write_bytes(b" " * 260000 + json.dumps({"access_token": opaque_only.decode()}).encode())
        self.assert_blocked(self.auth.read_bytes())

        (self.ws / "artifact").write_bytes(b"note=" + opaque_only + b"\n")
        result = scan_secret_hygiene(self.ws, profile_dirs=[self.slot])
        self.assertTrue(result["clean"], result)

    def test_clean_large_file_is_read_in_bounded_chunks(self):
        class Limited(io.BytesIO):
            def read(self, n=-1):
                if not 0 <= n <= 262144:
                    raise AssertionError("unbounded stream read")
                return super().read(n)
        size = 3000000
        window_lengths = []
        def probe(data):
            window_lengths.append(len(data))
            return "matched" if self.secret in data else None
        stream = Limited(b"0" * size)
        self.assertEqual([], scan_payload(stream, size, profile_match=probe, max_profile_bytes=250000,
                                          check_private_ips=False))
        self.assertGreater(len(window_lengths), 1)
        self.assertLess(max(window_lengths), size)
        self.assertEqual(stream.tell(), size)

    def test_short_stream_still_rejected_after_first_match(self):
        with self.assertRaises(EOFError):
            scan_payload(io.BytesIO(self.secret + b"0" * 300000), 400000,
                         profile_match=lambda data: "matched" if self.secret in data else None,
                         max_profile_bytes=250000, check_private_ips=False)

    def test_profile_parent_does_not_exempt_entire_workspace(self):
        (self.ws / "staged").write_bytes(self.secret)
        result = scan_secret_hygiene(self.ws, profile_dirs=[self.ws.parent])
        self.assertFalse(result["clean"])

    def test_encoded_profile_filename_is_blocked_and_redacted(self):
        name = self.secret.hex()
        (self.ws / name).write_text("ordinary")
        refused = promote_clean_tree(self.ws, self.dest, [self.slot])
        self.assertTrue(refused)
        self.assertNotIn(name, json.dumps(refused))
        self.assertFalse((self.dest / name).exists())

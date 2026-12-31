"""The transport must use the exact validated destination, even if DNS changes."""
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from darkbox_foundry.quota import probe_codex_relay_quota


class RelayTransportTests(unittest.TestCase):
    def test_connect_uses_checked_address_without_resolving_host_again(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory)
            for scheme, port in (("http", 80), ("https", 443)):
                with self.subTest(scheme=scheme):
                    (profile / "config.toml").write_text(
                        'model_provider="relay"\n[model_providers.relay]\n'
                        f'base_url="{scheme}://relay.example.com/v1"\n'
                        'experimental_bearer_token="fixture"\n', encoding="utf-8")
                    answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", port))]
                    with patch("socket.getaddrinfo", return_value=answer) as dns, patch(
                        "socket.create_connection", side_effect=OSError("offline")
                    ) as connect:
                        self.assertIsNone(probe_codex_relay_quota(profile))
                    dns.assert_called_once()
                    self.assertEqual(connect.call_args.args[0], ("8.8.8.8", port))

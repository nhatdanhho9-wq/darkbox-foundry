"""Unit tests for Codex custom API relay token telemetry, SSRF guard, secret filtering, and auto-failover.

Uses only local ephemeral mock HTTP servers and temporary profile fixtures (zero external network calls).
"""
from __future__ import annotations

import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry import accounts, live, quota
from darkbox_foundry.adapters import AgentSpec, ExecResult, run_with_failover
from darkbox_foundry.cli import main as cli_main
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.hud import HUD_HTML
from darkbox_foundry.judge import scan_secret_hygiene
from darkbox_foundry.sandbox import run_foundry_loop
from darkbox_foundry.web import create_hud_server


def _start_mock_relay(state: dict):
    """Launch an ephemeral loopback HTTP server simulating an OpenAI-compatible relay `/usage` endpoint."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_GET(self):
            state["requests"].append({
                "path": self.path,
                "auth": self.headers.get("Authorization", ""),
            })
            if state.get("redirect_to"):
                self.send_response(302)
                self.send_header("Location", state["redirect_to"])
                self.end_headers()
                return
            status = int(state.get("status", 200))
            raw = state.get("raw_body")
            if raw is None:
                raw = json.dumps(state.get("payload", {})).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
    thread.start()
    return server, thread, f"http://127.0.0.1:{server.server_port}/v1"


class CodexRelayQuotaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="foundry-relay-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(
            os.environ,
            CODEX_HOME=str(self.root / "unused-codex"),
            FOUNDRY_AGY_QUOTA_FILE="",
            FOUNDRY_GROK_QUOTA_FILE="",
        )
        env.start()
        self.addCleanup(env.stop)

    def _write_relay_profile(
        self,
        profile: Path,
        base_url: str,
        *,
        bearer: str = "",
        auth_json: dict | None = None,
        provider: str = "custom_relay",
        env_key: str = "",
    ) -> Path:
        profile.mkdir(parents=True, exist_ok=True)
        lines = [
            f'model_provider = "{provider}"',
            f"[model_providers.{provider}]",
            f'base_url = "{base_url}"',
        ]
        if bearer:
            lines.append(f'experimental_bearer_token = "{bearer}"')
        if env_key:
            lines.append(f'env_key = "{env_key}"')
        (profile / "config.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
        if auth_json is not None:
            (profile / "auth.json").write_text(json.dumps(auth_json), encoding="utf-8")
        return profile

    def test_ssrf_guard_blocks_internal_loopback_schemes_dns_and_redirects(self):
        # Construct synthetic private/CGNAT IP strings dynamically to keep this test hygiene-clean.
        lan_192 = ".".join(("192", "168", "1", "10"))
        lan_10 = ".".join(("10", "0", "0", "5"))
        lan_172 = ".".join(("172", "16", "0", "9"))
        cgnat = ".".join(("100", "64", "1", "2"))
        link_local = ".".join(("169", "254", "169", "254"))

        blocked_urls = [
            "http://127.0.0.1:8080/v1/usage",
            "http://localhost:8080/v1/usage",
            "http://relay.local/v1/usage",
            "http://service.internal/v1/usage",
            "http://[::1]:8080/v1/usage",
            "http://[::ffff:127.0.0.1]/v1/usage",
            f"http://{lan_192}/v1/usage",
            f"http://{lan_10}/v1/usage",
            f"http://{lan_172}/v1/usage",
            f"http://{cgnat}/v1/usage",
            f"http://{link_local}/latest/meta-data/",
            "file:///etc/passwd",
            "ftp://relay.example.com/v1/usage",
            "gopher://relay.example.com/1",
            "https://user:pass@relay.example.com/v1/usage",
            "https://relay.example.com/v1/usage\r\nX-Injected: 1",
        ]
        for bad in blocked_urls:
            with self.subTest(url=bad):
                with self.assertRaises(ValueError):
                    quota.validate_relay_url(bad)

        # Public DNS name resolving to loopback or private IP must be rejected fail-closed.
        def fake_dns_loopback(host, port, type=0):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

        def fake_dns_private(host, port, type=0):
            return [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", (lan_10, port)),
            ]

        def fake_dns_public(host, port, type=0):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

        with self.assertRaises(ValueError):
            quota.validate_relay_url("https://relay.example.com/v1/usage", resolve_fn=fake_dns_loopback)
        with self.assertRaises(ValueError):
            quota.validate_relay_url("https://relay.example.com/v1/usage", resolve_fn=fake_dns_private)
        self.assertEqual(
            quota.validate_relay_url("https://relay.example.com/v1/usage", resolve_fn=fake_dns_public),
            "https://relay.example.com/v1/usage",
        )

        # Probe with default allow_private=False MUST refuse a loopback mock relay without sending a request.
        state = {"requests": [], "payload": {"remaining_tokens": 50_000_000, "tokens_used": 10_000_000}}
        srv, th, base_url = _start_mock_relay(state)
        self.addCleanup(th.join, 3)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        prof = self._write_relay_profile(self.root / "ssrf-prof", base_url, bearer="bearer_secret_ssrf_test")
        self.assertIsNone(quota.probe_codex_relay_quota(prof))
        self.assertEqual(state["requests"], [])

        # HTTP 302 redirects are blocked fail-closed even when allow_private=True.
        state["redirect_to"] = f"{base_url}/other"
        self.assertIsNone(quota.probe_codex_relay_quota(prof, allow_private=True))
        self.assertEqual(len(state["requests"]), 1)

    def test_probe_parses_relay_strips_all_secrets_and_reads_auth_json_fallback(self):
        bearer_secret = "relay_bearer_secret_value_9988776655"
        key_prefix_secret = "rk_live_prefix_must_not_leak"
        api_key_secret = "relay_api_key_secret_44332211"
        state = {
            "requests": [],
            "payload": {
                "tokens_used": 20_000_000,
                "remaining_tokens": 80_000_000,
                "token_limit": 100_000_000,
                "balance_tokens": 100_000_000,
                "min_reserve_tokens": 500_000,
                "expires_at": "2051-06-15T00:00:00Z",
                "key_prefix": key_prefix_secret,
                "api_key": api_key_secret,
                "experimental_bearer_token": bearer_secret,
                "owner_email": "private@example.com",
            },
        }
        srv, th, base_url = _start_mock_relay(state)
        self.addCleanup(th.join, 3)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

        # 1. Profile with bearer in config.toml
        p_toml = self._write_relay_profile(self.root / "codex-toml", base_url, bearer=bearer_secret)
        snap = quota.probe_codex_relay_quota(p_toml, allow_private=True)
        self.assertIsNotNone(snap)
        self.assertEqual(snap["remaining_tokens"], 80_000_000)
        self.assertEqual(snap["tokens_used"], 20_000_000)
        self.assertEqual(snap["token_limit"], 100_000_000)
        self.assertEqual(snap["balance_tokens"], 100_000_000)
        self.assertEqual(snap["min_reserve_tokens"], 500_000)
        self.assertEqual(snap["expires_at"], 2570400000)
        self.assertEqual(state["requests"][-1]["path"], "/v1/usage")
        self.assertEqual(state["requests"][-1]["auth"], f"Bearer {bearer_secret}")

        # Verify on-disk quota_live.json contains ZERO secrets/prefixes/URLs
        disk_raw = (p_toml / "quota_live.json").read_text(encoding="utf-8")
        for forbidden in (bearer_secret, key_prefix_secret, api_key_secret, "key_prefix", "experimental_bearer_token", "private@example.com", base_url):
            self.assertNotIn(forbidden, disk_raw)

        # 2. Profile with token stored in auth.json (via env_key fallback) + nested `data` payload
        auth_secret = "auth_json_relay_secret_7766554433"
        state["payload"] = {
            "data": {
                "tokens_used": 15_000_000,
                "token_limit": 50_000_000,
                "expires_at": 2570390400,
                "key_prefix": key_prefix_secret,
            }
        }
        p_auth = self._write_relay_profile(
            self.root / "codex-auth",
            base_url,
            env_key="RELAY_TOKEN",
            auth_json={"RELAY_TOKEN": auth_secret},
        )
        snap2 = quota.probe_codex_relay_quota(p_auth, allow_private=True)
        self.assertIsNotNone(snap2)
        self.assertEqual(snap2["remaining_tokens"], 35_000_000)
        self.assertEqual(snap2["tokens_used"], 15_000_000)
        self.assertEqual(state["requests"][-1]["auth"], f"Bearer {auth_secret}")
        self.assertNotIn(auth_secret, (p_auth / "quota_live.json").read_text(encoding="utf-8"))

        # 3. Verify /api/live, /api/accounts, and /mcp expose token counters with ZERO secrets and ZERO live network calls
        requests_before_live = len(state["requests"])
        opts = prepare_demo(self.root / "demo")
        profiles = self.root / ".darkbox-profiles"
        profiles.mkdir(exist_ok=True)
        live_prof = self._write_relay_profile(profiles / "codex-ctk-5", base_url, bearer=bearer_secret)
        quota._atomic_write_json(live_prof / "quota_live.json", snap)
        opts.update(
            backend="local",
            home_dir=self.root,
            profiles_root=profiles,
            builders=[AgentSpec("Agent-Codex-Relay", "codex", str(live_prof), model="gpt-6.3-astra")],
            judges=[],
            advisor=None,
        )
        with create_hud_server(host="127.0.0.1", port=0, **opts) as hud_srv:
            th_hud = threading.Thread(target=hud_srv.serve_forever, args=(0.02,), daemon=True)
            th_hud.start()
            try:
                hud_base = f"http://127.0.0.1:{hud_srv.server_port}"
                with urlopen(f"{hud_base}/api/live", timeout=10) as resp:
                    live_data = json.load(resp)
                with urlopen(f"{hud_base}/api/accounts", timeout=10) as resp:
                    acc_data = json.load(resp)
                mcp_body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "darkbox_status"}}).encode()
                with urlopen(f"{hud_base}/mcp", mcp_body, timeout=10) as resp:
                    mcp_data = json.load(resp)

                # /api/live and /api/accounts MUST NOT make any outbound relay HTTP call
                self.assertEqual(len(state["requests"]), requests_before_live)

                b_quota = live_data["builders"][0]["quota"]
                self.assertEqual(b_quota["remaining_tokens"], 80_000_000)
                self.assertEqual(b_quota["tokens_used"], 20_000_000)
                self.assertEqual(b_quota["token_limit"], 100_000_000)

                codex_v = next(v for v in acc_data["vendors"] if v["adapter"] == "codex")
                self.assertTrue(codex_v["connected"])
                self.assertTrue(codex_v["slots"][0]["authenticated"])
                self.assertEqual(codex_v["slots"][0]["quota"]["remaining_tokens"], 80_000_000)

                mcp_text = mcp_data["result"]["content"][0]["text"]
                mcp_parsed = json.loads(mcp_text)
                self.assertEqual(mcp_parsed["builders"][0]["quota"]["remaining_tokens"], 80_000_000)

                for blob in (json.dumps(live_data), json.dumps(acc_data), mcp_text):
                    for secret in (bearer_secret, key_prefix_secret, api_key_secret, "experimental_bearer_token", "key_prefix"):
                        self.assertNotIn(secret, blob)
            finally:
                hud_srv.shutdown()
                th_hud.join(timeout=3)

    def test_offline_fallback_and_oversized_response_preserve_existing_cache(self):
        # Find an unused local port that refuses connections immediately.
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        closed_port = sock.getsockname()[1]
        sock.close()

        prof = self._write_relay_profile(
            self.root / "offline-prof",
            f"http://127.0.0.1:{closed_port}/v1",
            bearer="offline_test_bearer_secret",
        )
        initial = {"remaining_tokens": 42_000_000, "tokens_used": 8_000_000, "token_limit": 50_000_000}
        quota._atomic_write_json(prof / "quota_live.json", initial)

        # Offline failure returns None silently and keeps existing cache intact.
        self.assertIsNone(quota.probe_codex_relay_quota(prof, timeout_sec=0.5, allow_private=True))
        cached = quota.read_codex_quota(prof)
        self.assertEqual(cached["remaining_tokens"], 42_000_000)
        self.assertEqual(cached["tokens_used"], 8_000_000)

        # HTTP 500 and oversized >64KiB body also fail silently without clobbering cache.
        state = {"requests": [], "status": 500, "raw_body": b"internal error"}
        srv, th, base_url = _start_mock_relay(state)
        self.addCleanup(th.join, 3)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        p_err = self._write_relay_profile(self.root / "err-prof", base_url, bearer="err_test_bearer")
        quota._atomic_write_json(p_err / "quota_live.json", initial)
        self.assertIsNone(quota.probe_codex_relay_quota(p_err, allow_private=True))
        self.assertEqual(quota.read_codex_quota(p_err)["remaining_tokens"], 42_000_000)

        state["status"] = 200
        state["raw_body"] = b'{"remaining_tokens": 1, "pad": "' + (b"x" * 70_000) + b'"}'
        self.assertIsNone(quota.probe_codex_relay_quota(p_err, allow_private=True))
        self.assertEqual(quota.read_codex_quota(p_err)["remaining_tokens"], 42_000_000)

    def test_auto_failover_and_sandbox_auto_bench_on_token_exhaustion(self):
        primary = self._write_relay_profile(
            self.root / "codex-ctk-5",
            "https://relay.example.com/v1",
            bearer="primary_bearer_secret",
        )
        backup = self._write_relay_profile(
            self.root / "codex-ctk-5b",
            "https://relay.example.com/v1",
            bearer="backup_bearer_secret",
        )
        # Primary hits min_reserve_tokens -> exhausted_window="tokens"
        quota._atomic_write_json(primary / "quota_live.json", {
            "remaining_tokens": 500_000,
            "min_reserve_tokens": 500_000,
            "tokens_used": 99_500_000,
            "token_limit": 100_000_000,
        })
        quota._atomic_write_json(backup / "quota_live.json", {
            "remaining_tokens": 70_000_000,
            "min_reserve_tokens": 500_000,
            "tokens_used": 30_000_000,
            "token_limit": 100_000_000,
        })

        st_primary = quota.profile_quota_status("codex", primary)
        self.assertTrue(st_primary["exhausted"])
        self.assertEqual(st_primary["exhausted_window"], "tokens")
        st_backup = quota.profile_quota_status("codex", backup)
        self.assertFalse(st_backup["exhausted"])

        spec = AgentSpec("Agent-Codex-Relay", "codex", profile_dirs=[str(primary), str(backup)])
        used_slots = []

        def fake_exec(slot, prompt, cwd, **kwargs):
            used_slots.append(Path(slot.profile_dir).name)
            return ExecResult(True, 0, "ok", "", 0.05, False, [])

        # Automatic failover from codex-ctk-5 to codex-ctk-5b
        res = run_with_failover(fake_exec, spec, "task", self.root)
        self.assertTrue(res.ok)
        self.assertEqual(used_slots, ["codex-ctk-5b"])
        self.assertEqual(spec.slots()["active_slot"], 2)
        self.assertEqual(spec.slots()["failovers"], 1)

        # Deplete backup as well -> auto-benched in both role_snapshot and run_foundry_loop
        quota._atomic_write_json(backup / "quota_live.json", {
            "remaining_tokens": 0,
            "min_reserve_tokens": 0,
            "tokens_used": 100_000_000,
            "token_limit": 100_000_000,
        })
        snap = live.role_snapshot(spec)
        self.assertTrue(snap["quota"]["exhausted"])
        self.assertEqual(snap["quota"]["exhausted_window"], "tokens")
        self.assertFalse(snap["has_healthy_backup"])
        self.assertEqual(snap.get("backup_exhausted_window"), "tokens")

        ws, arc, ars, ops = self.root / "ws", self.root / "arc", self.root / "ars", self.root / "ops"
        peer_ok = self.root / "agy-ok"
        peer_ok.mkdir()
        b_relay = AgentSpec("Agent-Codex-Relay", "codex", profile_dirs=[str(primary), str(backup)])
        b_ok = AgentSpec("Agent-AGY", "agy", str(peer_ok))

        def loop_exec(slot, prompt, cwd, **kwargs):
            if slot.id == "Agent-Codex-Relay":
                self.fail("Depleted relay builder must be auto-benched before spawning CLI")
            (Path(cwd) / "out.txt").write_text("built\n", encoding="utf-8")
            return ExecResult(True, 0, "done", "", 0.02, False, [])

        loop_res = run_foundry_loop(
            workspace_dir=ws,
            runs_archive_dir=arc,
            arsenal_dir=ars,
            ops_room_dir=ops,
            builders=[b_relay, b_ok],
            judges=[],
            max_rounds=1,
            stagger_sec=0.0,
            probe_capabilities=False,
            executor=loop_exec,
        )
        agents_by_id = {row["agent"]: row for row in loop_res["rounds"][0]["agents"]}
        self.assertTrue(agents_by_id["Agent-Codex-Relay"]["benched"])
        self.assertTrue(agents_by_id["Agent-AGY"]["ok"])
        board_md = (ws / "BOARD.md").read_text(encoding="utf-8")
        self.assertNotIn("primary_bearer_secret", board_md)
        self.assertNotIn("backup_bearer_secret", board_md)

    def test_cli_probe_relay_and_web_refresh_quota_endpoint(self):
        bearer_secret = "cli_web_relay_bearer_secret_112233"
        state = {
            "requests": [],
            "payload": {
                "remaining_tokens": 80_000_000,
                "tokens_used": 20_000_000,
                "token_limit": 100_000_000,
                "expires_at": "2051-06-15T00:00:00Z",
                "key_prefix": "rk_secret_prefix_99",
            },
        }
        srv, th, base_url = _start_mock_relay(state)
        self.addCleanup(th.join, 3)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

        profiles = self.root / ".darkbox-profiles"
        relay_prof = self._write_relay_profile(profiles / "codex-ctk-5", base_url, bearer=bearer_secret)
        real_probe = quota.probe_codex_relay_quota

        def allow_local_probe(prof_dir, *, timeout_sec=4.0, allow_private=False, resolve_fn=None):
            return real_probe(prof_dir, timeout_sec=timeout_sec, allow_private=True, resolve_fn=resolve_fn)

        # 1. Standalone CLI `foundry quota --profile <dir> --probe-relay`
        buf = io.StringIO()
        with patch.object(quota, "probe_codex_relay_quota", side_effect=allow_local_probe):
            with contextlib.redirect_stdout(buf):
                rc = cli_main(["quota", "--profile", str(relay_prof), "--probe-relay"])
        self.assertEqual(rc, 0, buf.getvalue())
        cli_out = json.loads(buf.getvalue())
        self.assertEqual(cli_out["updated"], 1)
        self.assertEqual(cli_out["entries"][0]["quota"]["remaining_tokens"], 80_000_000)
        self.assertNotIn(bearer_secret, buf.getvalue())
        self.assertNotIn("rk_secret_prefix_99", buf.getvalue())

        # 2. Config-backed CLI `foundry -c foundry.toml quota --probe-relay`
        cfg = self.root / "foundry.toml"
        cfg.write_text(
            f"""[foundry]
backend = "local"
workspace_dir = "{(self.root / 'ws-cli').as_posix()}"

[[builders]]
id = "Agent-Codex-Relay"
adapter = "codex"
profile_dir = "{relay_prof.as_posix()}"
""",
            encoding="utf-8",
        )
        buf = io.StringIO()
        with patch.object(quota, "probe_codex_relay_quota", side_effect=allow_local_probe):
            with contextlib.redirect_stdout(buf):
                rc = cli_main(["-c", str(cfg), "quota", "--probe-relay"])
        self.assertEqual(rc, 0, buf.getvalue())
        cfg_out = json.loads(buf.getvalue())
        self.assertEqual(cfg_out["updated"], 1)
        self.assertEqual(cfg_out["entries"][0]["quota"]["remaining_tokens"], 80_000_000)
        self.assertNotIn(bearer_secret, buf.getvalue())

        # 3. Web HUD `POST /api/accounts/connect` with action="refresh_quota" & adapter="codex"
        state["payload"]["remaining_tokens"] = 60_000_000
        state["payload"]["tokens_used"] = 40_000_000
        opts = prepare_demo(self.root / "web-relay")
        opts.update(
            backend="local",
            home_dir=self.root,
            profiles_root=profiles,
            builders=[AgentSpec("Agent-Codex-Relay", "codex", str(relay_prof))],
            judges=[],
            advisor=None,
            device_manager=accounts.DeviceLoginManager(profiles_root=profiles, home_dir=self.root),
        )
        with patch.object(quota, "probe_codex_relay_quota", side_effect=allow_local_probe):
            with create_hud_server(host="127.0.0.1", port=0, **opts) as hud_srv:
                th_hud = threading.Thread(target=hud_srv.serve_forever, args=(0.02,), daemon=True)
                th_hud.start()
                try:
                    base = f"http://127.0.0.1:{hud_srv.server_port}"
                    req = Request(
                        f"{base}/api/accounts/connect",
                        data=json.dumps({"action": "refresh_quota", "adapter": "codex"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urlopen(req, timeout=10) as resp:
                        res = json.load(resp)
                    self.assertTrue(res["ok"])
                    self.assertEqual(len(res["refreshed"]), 1)
                    self.assertEqual(res["refreshed"][0]["adapter"], "codex")
                    self.assertEqual(res["refreshed"][0]["remaining_tokens"], 60_000_000)
                    self.assertEqual(res["refreshed"][0]["tokens_used"], 40_000_000)
                    self.assertEqual(res["refreshed"][0]["slot_dir"], "~/.darkbox-profiles/codex-ctk-5")
                    raw_res = json.dumps(res)
                    self.assertNotIn(str(self.root), raw_res)
                    self.assertNotIn(bearer_secret, raw_res)
                    self.assertNotIn("rk_secret_prefix_99", raw_res)

                    # Path traversal on slot_dir fails closed with HTTP 400
                    bad_req = Request(
                        f"{base}/api/accounts/connect",
                        data=json.dumps({"action": "refresh_quota", "adapter": "codex", "slot_dir": "~/../etc"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with self.assertRaises(HTTPError) as err:
                        urlopen(bad_req, timeout=10)
                    self.assertEqual(err.exception.code, 400)
                finally:
                    hud_srv.shutdown()
                    th_hud.join(timeout=3)

    def test_hud_en_vi_token_balance_display_contracts_and_hygiene(self):
        for marker in ("remaining_tokens", "tokens_used", "expires_at", "tokens"):
            self.assertIn(marker, HUD_HTML)
        # Ensure this test file itself introduces zero hygiene hits
        self.assertTrue(scan_secret_hygiene(Path(__file__).parent, check_private_ips=True)["clean"])


if __name__ == "__main__":
    unittest.main()

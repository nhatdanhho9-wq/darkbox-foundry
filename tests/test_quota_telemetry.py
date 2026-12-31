"""Exercise the local telemetry readers and both public transports."""
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry import accounts, live, quota
from darkbox_foundry.adapters import AgentSpec, ExecResult, run_with_failover
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.mcp_server import clean
from darkbox_foundry.web import create_hud_server


def event(used=12.34, weekly=99, total=123):
    return {"type": "event_msg", "payload": {
        "type": "token_count", "info": {"total_token_usage": {"total_tokens": total}},
        "rate_limits": {
            "primary": {"window_minutes": 300, "used_percent": used, "resets_at": 1900000000},
            "secondary": {"window_minutes": 10080, "used_percent": weekly, "resets_at": 1900100000},
            "private": "unrelated-value"}}}


class QuotaTelemetry(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = self.root / "sessions" / "2026" / "12" / "log.jsonl"
        self.log.parent.mkdir(parents=True)
        env = patch.dict(os.environ, CODEX_HOME=str(self.root), FOUNDRY_AGY_QUOTA_FILE="")
        env.start()
        self.addCleanup(env.stop)

    def write(self, *events):
        self.log.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")

    def test_latest_complete_record_and_live_append(self):
        self.write(event(65), event(), dict(event(3), type="other"), {"text": "x" * 1200000})
        with self.log.open("ab") as out:
            out.write(b'{"payload":"token_count"')
        data = quota.read_codex_quota()
        self.assertEqual((data["five_hour_remaining_pct"], data["weekly_remaining_pct"]), (87.7, 1))
        self.assertEqual((data["five_hour_resets_at"], data["weekly_resets_at"]), (1900000000, 1900100000))
        self.assertEqual(data["total_tokens"], 123)
        self.assertNotIn("unrelated-value", json.dumps(data))
        with self.log.open("a") as out:
            out.write("\n" + json.dumps(event(-1, 123)))
        data = quota.read_codex_quota()
        self.assertEqual((data["five_hour_remaining_pct"], data["weekly_remaining_pct"]), (100, 0))

    def test_file_order_and_unreported_limits(self):
        self.write(event())
        newer = self.log.parent / "b.jsonl"
        newer.write_text(json.dumps(event(10, 20, 456)))
        os.utime(self.log, (100, 100))
        self.assertEqual(quota.read_codex_quota()["total_tokens"], 456)
        newer.unlink()
        e = event(15, "NaN")
        e["payload"]["rate_limits"]["primary"]["window_minutes"] = 60
        self.write(e, [], {"payload": "token_count"})
        data = quota.read_codex_quota()
        self.assertEqual(data["source"], "unavailable")
        self.assertIsNone(data["weekly_remaining_pct"])
        self.assertIsNone(data["five_hour_remaining_pct"])
        self.assertEqual(data["total_tokens"], 123)
        json.dumps(data, allow_nan=False)

    def test_reset_only_report_supersedes_old_percentages(self):
        update = event(None, None)
        update["payload"]["rate_limits"]["primary"]["resets_at"] = 1900001234
        self.write(event(), update)
        data = quota.read_codex_quota()
        self.assertEqual(data["source"], "unavailable")
        self.assertEqual(data["five_hour_resets_at"], 1900001234)
        self.assertEqual(data["weekly_resets_at"], 1900100000)
        self.assertIsNone(data["five_hour_remaining_pct"])
        self.assertIsNone(data["weekly_remaining_pct"])

    def test_profile_isolation_and_demo(self):
        self.write(event())
        for vendor in ("codex", "grok", "claude", "custom", "agy"):
            spec = AgentSpec("slot", vendor, str(self.root / "other"))
            self.assertEqual(quota.agent_quota(spec), quota.unavailable())
        self.assertEqual(quota.agent_quota(AgentSpec("a", "codex", str(self.root)), demo=True),
                         quota.unavailable())

    def test_agy_profile_and_override(self):
        local = self.root / "quota_live.json"
        local.write_text(json.dumps(dict(h5_pct=54, week_pct=20, week_reset=1920000000)))
        self.assertEqual(quota.read_agy_quota(self.root)["weekly_resets_at"], 1920000000)
        cache = self.root / "cache.json"
        os.environ["FOUNDRY_AGY_QUOTA_FILE"] = str(cache)
        cache.write_text('{"h5_pct": 0, "h5_reset": 1920000000, "week_pct": "91.2"}')
        data = quota.read_agy_quota(self.root)
        self.assertEqual((data["five_hour_remaining_pct"], data["weekly_remaining_pct"]), (0, 91.2))
        cache.write_text("bad")
        self.assertEqual(quota.read_agy_quota(self.root), quota.unavailable())

    def test_retry_messages(self):
        for msg, secs in [("429 Resets in 1h 42m 10s", 6130), ("try again in 2 minutes and 3 seconds", 123),
                          ("retry in 2.5s", 3), ("429", 18000)]:
            self.assertEqual(quota.cooldown_seconds(msg), secs)

    def test_turn_and_cooldown(self):
        spec = AgentSpec("agent", "claude", str(self.root))
        def limited(*args):
            self.assertIsNotNone(quota.agent_quota(spec)["started_at"])
            return ExecResult(False, 1, "", "429 Resets in 2m 3s", 4.5, True, [])
        for _ in range(2):
            run_with_failover(limited, spec, "", self.root)
        data = quota.agent_quota(spec)
        self.assertAlmostEqual(data["resets_at"] - time.time(), 123, delta=2)
        self.assertEqual((data["turns"], data["elapsed_sec"]), (1, 4.5))
        self.assertIsNone(data["five_hour_remaining_pct"])
        self.assertEqual(data["source"], "unavailable")

    def test_failover_uses_only_active_slot(self):
        self.write(event())
        spec = AgentSpec("writer", "codex", profile_dirs=[str(self.root), str(self.root / "other")])
        def attempt(slot, *args):
            retry = slot.profile_dir == str(self.root)
            return ExecResult(not retry, int(retry), "", "", 0.5, retry, [])
        run_with_failover(attempt, spec, "", self.root)
        data = quota.agent_quota(spec)
        self.assertEqual((data["turns"], data["elapsed_sec"]), (1, 1.0))
        self.assertIsNone(data["resets_at"])
        self.assertIsNone(data["weekly_remaining_pct"])

    def test_hud_backup_requires_login_and_available_quota(self):
        primary, backup = self.root / "primary", self.root / "backup"
        for profile in (primary, backup):
            (profile / ".gemini").mkdir(parents=True)
        (primary / "quota_live.json").write_text('{"week_pct": 0}')
        (backup / "quota_live.json").write_text('{"week_pct": 75}')
        spec = AgentSpec("peer", "agy", profile_dirs=[str(primary), str(backup)])
        self.assertFalse(live.role_snapshot(spec)["has_healthy_backup"])
        (backup / ".gemini/oauth_creds.json").write_text('{"email":"backup@example.com"}')
        row = live.role_snapshot(spec)
        self.assertTrue(row["has_healthy_backup"])
        self.assertEqual(row["quota"]["exhausted_window"], "7d")
        self.assertEqual(row["active_slot"], 1)
        self.assertNotIn("backup@example.com", json.dumps(row))
        self.assertNotIn(str(backup), json.dumps(row))
        spec._cooldowns[str(backup)] = time.monotonic() + 300
        self.assertFalse(live.role_snapshot(spec)["has_healthy_backup"])
        spec._cooldowns.clear()
        (backup / "quota_live.json").write_text('{"h5_pct": 0}')
        self.assertFalse(live.role_snapshot(spec)["has_healthy_backup"])
        blocked = live.role_snapshot(spec)
        self.assertEqual(blocked["backup_exhausted_window"], "5h")
        self.assertEqual(blocked["quota"]["exhausted_window"], "7d")
        self.assertNotIn("backup@example.com", json.dumps(blocked))
        self.assertNotIn(str(backup), json.dumps(blocked))
        self.assertNotIn("backup_exhausted_window", row)

    def test_backup_window_only_describes_a_uniform_quota_block(self):
        paths = [self.root / name for name in ("primary", "reserve1", "reserve2")]
        for path in paths:
            (path / ".gemini").mkdir(parents=True)
            (path / ".gemini/oauth_creds.json").write_text('{"email":"user@example.com"}')
            (path / "quota_live.json").write_text('{"week_pct": 0}')
        spec = AgentSpec("peer", "agy", profile_dirs=list(map(str, paths)))
        self.assertEqual(live.role_snapshot(spec)["backup_exhausted_window"], "7d")
        (paths[-1] / "quota_live.json").write_text('{"h5_pct": 0}')
        self.assertNotIn("backup_exhausted_window", live.role_snapshot(spec))
        (paths[-1] / ".gemini/oauth_creds.json").unlink()
        self.assertNotIn("backup_exhausted_window", live.role_snapshot(spec))

    def test_hud_benched_identity_and_recovery_without_another_turn(self):
        paths = []
        now = int(time.time())
        for name, seconds in (("first", 7200), ("second", 300)):
            profile = self.root / name
            paths.append(str(profile))
            (profile / ".gemini").mkdir(parents=True)
            (profile / ".gemini/oauth_creds.json").write_text(json.dumps({"email": name + "@example.com"}))
            (profile / "quota_live.json").write_text(json.dumps({"h5_pct": 0, "h5_reset": now + seconds}))
        spec = AgentSpec("peer", "agy", profile_dirs=paths)
        result = run_with_failover(self.fail, spec, "", self.root)
        self.assertEqual(result.rc, 75)
        row = live.role_snapshot(spec)
        self.assertEqual(row["active_slot"], 0)
        self.assertEqual(row["account_email"], "second@example.com")
        self.assertAlmostEqual(row["quota"]["resets_at"], now + 300, delta=2)
        self.assertFalse(row["has_healthy_backup"])
        with patch.object(time, "time", return_value=now + 305), patch.object(
                time, "monotonic", return_value=time.monotonic() + 305):
            recovered = live.role_snapshot(spec)
        self.assertFalse(recovered["quota"]["exhausted"])
        self.assertEqual(recovered["active_slot"], 2)
        self.assertEqual(recovered["account_email"], "second@example.com")
        self.assertEqual(spec.slots()["active_slot"], 0, "HUD reads must not switch the executor")

    def test_hud_custom_cli_backup_does_not_require_vendor_login(self):
        paths = [str(self.root / name) for name in ("first", "second")]
        spec = AgentSpec("peer", "custom", profile_dirs=paths, binary="python3")
        spec._cooldowns[paths[0]] = time.monotonic() + 300
        self.assertTrue(live.role_snapshot(spec)["has_healthy_backup"])
        spec._cooldowns[paths[1]] = time.monotonic() + 600
        self.assertFalse(live.role_snapshot(spec)["has_healthy_backup"])

    def test_only_numeric_token_totals_can_pass_mcp_filter(self):
        self.assertEqual(clean(dict(total_tokens="private", access_token="private")), {})
        self.assertEqual(clean(dict(total_tokens=42, access_token="private")), {"total_tokens": 42})

    def test_all_roles_http_and_mcp(self):
        self.write(event())
        (self.root / "quota_live.json").write_text('{"h5_pct": 33}')
        opts = prepare_demo(self.root / "demo")
        opts.update(backend="host", builders=[AgentSpec("builder", "codex", str(self.root))],
                    judges=[AgentSpec("judge", "agy", str(self.root))],
                    advisor=dict(adapter="grok", profile_dir=str(self.root / "grok")))
        with create_hud_server(host="127.0.0.1", port=0, **opts) as server:
            thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                for route in ["live", "accounts", "darkbox_status", "darkbox_accounts"]:
                    with self.subTest(route=route):
                        if route.startswith("darkbox"):
                            body = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=route))
                            with urlopen(base + "/mcp", json.dumps(body).encode(), timeout=10) as response:
                                block = json.load(response)["result"]
                            self.assertFalse(block["isError"], block)
                            data = json.loads(block["content"][0]["text"])
                        else:
                            with urlopen(base + "/api/" + route, timeout=10) as response:
                                data = json.load(response)
                        self.assertEqual(data["builders"][0]["quota"]["weekly_remaining_pct"], 1)
                        self.assertEqual(data["builders"][0]["quota"]["total_tokens"], 123)
                        self.assertEqual(data["judges"][0]["quota"]["five_hour_remaining_pct"], 33)
                        advisor = data["advisor_agent" if route == "live" else "advisor"]
                        self.assertEqual(advisor["quota"]["source"], "unavailable")
                        self.assertNotIn("unrelated-value", json.dumps(data))
            finally:
                server.shutdown()
                thread.join()

    def test_accounts_connect_refresh_quota_endpoint_demo_and_grok_probe(self):
        profiles = self.root / ".darkbox-profiles"
        grok_prof = profiles / "grok-main"
        (grok_prof / ".grok").mkdir(parents=True)
        (grok_prof / ".grok" / "auth.json").write_text('{"email":"grok@example.com"}', encoding="utf-8")

        def post_connect(base, body):
            req = Request(
                base + "/api/accounts/connect",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req, timeout=10) as resp:
                return json.load(resp)

        # 1. Demo mode skips host probing safely
        demo_opts = prepare_demo(self.root / "demo-rq")
        with create_hud_server(host="127.0.0.1", port=0, **demo_opts) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            try:
                res = post_connect(f"http://127.0.0.1:{server.server_port}", {"action": "refresh_quota", "adapter": "grok"})
                self.assertTrue(res["ok"])
                self.assertTrue(res["demo"])
                self.assertEqual(res["refreshed"], [])
                self.assertIn("skipped", res["message"].lower())
            finally:
                server.shutdown()
                thread.join()

        # 2. Local mode probes authenticated Grok profile and updates returned accounts telemetry
        def fake_probe(prof_dir, *, binary="grok", timeout_sec=6.0):
            snap = {"week_pct": 63.5, "used_percent": 36.5, "week_reset": int(time.time()) + 7200}
            (Path(prof_dir) / "quota_live.json").write_text(json.dumps(snap), encoding="utf-8")
            return snap

        live_opts = prepare_demo(self.root / "live-rq")
        live_opts.update(
            backend="local",
            home_dir=self.root,
            profiles_root=profiles,
            builders=[AgentSpec("Agent-Grok", "grok", str(grok_prof))],
            judges=[],
            advisor=None,
            device_manager=accounts.DeviceLoginManager(
                profiles_root=profiles,
                home_dir=self.root,
                which_fn=lambda cmd: "/usr/bin/grok" if cmd == "grok" else None,
            ),
        )
        with patch.object(quota, "probe_grok_billing", side_effect=fake_probe) as probed:
            with create_hud_server(host="127.0.0.1", port=0, **live_opts) as server:
                thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
                thread.start()
                try:
                    base = f"http://127.0.0.1:{server.server_port}"
                    res = post_connect(base, {"action": "refresh_quota", "adapter": "grok"})
                    self.assertTrue(res["ok"])
                    self.assertFalse(res["demo"])
                    if os.name == "posix":
                        self.assertEqual(probed.call_count, 1)
                        self.assertEqual(len(res["refreshed"]), 1)
                        self.assertEqual(res["refreshed"][0]["slot_dir"], "~/.darkbox-profiles/grok-main")
                        self.assertEqual(res["refreshed"][0]["weekly_remaining_pct"], 63.5)
                        self.assertNotIn(str(self.root), json.dumps(res))
                        grok_vendor = next(v for v in res["accounts"]["vendors"] if v["adapter"] == "grok")
                        self.assertEqual(grok_vendor["slots"][0]["quota"]["weekly_pct"], 63.5)

                    # Reject path traversal on slot_dir fail-closed
                    bad_req = Request(
                        base + "/api/accounts/connect",
                        data=json.dumps({"action": "refresh_quota", "adapter": "grok", "slot_dir": "~/../etc"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with self.assertRaises(HTTPError) as err:
                        urlopen(bad_req, timeout=10)
                    self.assertEqual(err.exception.code, 400)
                finally:
                    server.shutdown()
                    thread.join()

    def test_write_quota_snapshot_validation_and_recovery(self):
        prof = self.root / "agy-slot-1"
        future = int(time.time()) + 7200
        snap = quota.write_quota_snapshot(
            prof, h5_pct=0, week_pct=42.5, h5_reset=future, cooldown_resets_at=future
        )
        self.assertEqual(snap["h5_pct"], 0.0)
        self.assertEqual(snap["week_pct"], 42.5)
        self.assertEqual(snap["cooldown_resets_at"], future)
        st_zero = quota.profile_quota_status("agy", prof)
        self.assertTrue(st_zero["exhausted"])
        self.assertEqual(st_zero["exhausted_window"], "5h")

        # Updating only h5_pct to a healthy value preserves week_pct and clears stale cooldown
        recovered = quota.write_quota_snapshot(
            prof, h5_pct=88, week_reset="2030-01-01T00:00:00Z"
        )
        self.assertEqual(recovered["h5_pct"], 88.0)
        self.assertEqual(recovered["week_pct"], 42.5)
        self.assertEqual(recovered["week_reset"], 1893456000)
        self.assertNotIn("cooldown_resets_at", recovered)
        self.assertFalse(quota.profile_quota_status("agy", prof)["exhausted"])

        # Reject out-of-range values, empty updates, and symlink targets
        with self.assertRaises(ValueError):
            quota.write_quota_snapshot(prof)
        with self.assertRaises(ValueError):
            quota.write_quota_snapshot(prof, h5_pct=105)
        with self.assertRaises(ValueError):
            quota.write_quota_snapshot(prof, week_reset="not-a-timestamp")
        if os.name == "posix":
            link_prof = self.root / "symlink-prof"
            link_prof.symlink_to(prof)
            with self.assertRaises(ValueError):
                quota.write_quota_snapshot(link_prof, h5_pct=50)

    def test_cli_quota_write_inspect_and_probe_grok(self):
        import contextlib
        import io
        from darkbox_foundry.cli import main as cli_main

        agy_prof = self.root / "cli-agy"
        grok_prof = self.root / "cli-grok"
        grok_prof.mkdir(parents=True)
        future = int(time.time()) + 5400

        # 1. Standalone --write without foundry.toml
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main([
                "quota", "--write", str(agy_prof),
                "--h5", "76", "--week", "31.5", "--h5-reset", str(future),
            ])
        self.assertEqual(rc, 0, buf.getvalue())
        written = json.loads(buf.getvalue())
        self.assertTrue(written["ok"])
        self.assertEqual(written["snapshot"]["h5_pct"], 76.0)
        self.assertEqual(written["snapshot"]["week_pct"], 31.5)

        # 2. Standalone --profile inspection without foundry.toml
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main(["quota", "--profile", str(agy_prof), "--adapter", "agy"])
        self.assertEqual(rc, 0, buf.getvalue())
        inspected = json.loads(buf.getvalue())
        self.assertEqual(inspected["entries"][0]["quota"]["five_hour_pct"], 76.0)
        self.assertEqual(inspected["entries"][0]["quota"]["weekly_pct"], 31.5)

        # 3. Config-backed `foundry -c foundry.toml quota --probe-grok`
        cfg = self.root / "foundry.toml"
        cfg.write_text(
            f"""[foundry]
backend = "local"
workspace_dir = "{(self.root / 'ws').as_posix()}"

[[builders]]
id = "Agent-AGY"
adapter = "agy"
profile_dir = "{agy_prof.as_posix()}"

[[builders]]
id = "Agent-Grok"
adapter = "grok"
profile_dir = "{grok_prof.as_posix()}"

[advisor]
adapter = "grok"
profile_dir = "{grok_prof.as_posix()}"
""",
            encoding="utf-8",
        )

        def fake_probe(profile_dir, *, binary="grok", timeout_sec=10.0):
            snap = {"week_pct": 58.0, "used_percent": 42.0, "week_reset": future}
            (Path(profile_dir) / "quota_live.json").write_text(json.dumps(snap), encoding="utf-8")
            return snap

        buf = io.StringIO()
        with patch.object(quota, "probe_grok_billing", side_effect=fake_probe) as probed:
            with contextlib.redirect_stdout(buf):
                rc = cli_main(["-c", str(cfg), "quota", "--probe-grok"])
        self.assertEqual(rc, 0, buf.getvalue())
        rep = json.loads(buf.getvalue())
        self.assertTrue(rep["ok"])
        if os.name == "posix":
            # Duplicate grok profile across builder + advisor is probed once
            self.assertEqual(probed.call_count, 1)
            self.assertEqual(rep["updated"], 1)
            grok_entry = next(e for e in rep["entries"] if e["id"] == "Agent-Grok")
            self.assertEqual(grok_entry["quota"]["weekly_pct"], 58.0)

        # 4. README must document CLI quota commands rather than raw Python helper calls
        readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("foundry -c foundry.toml quota --probe-grok", readme)
        self.assertIn("foundry quota --write", readme)
        self.assertNotIn("darkbox_foundry.quota.probe_grok_billing(", readme)

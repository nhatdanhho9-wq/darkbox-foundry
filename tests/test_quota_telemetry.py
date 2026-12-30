"""Exercise the local telemetry readers and both public transports."""
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

from darkbox_foundry import quota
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

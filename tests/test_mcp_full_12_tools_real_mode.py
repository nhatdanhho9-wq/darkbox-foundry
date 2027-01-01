"""Exhaustive 12-tool real-mode (non-demo foundry.toml) MCP E2E audit over OAuth 2.1 + chunked HTTP."""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import pathlib
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from darkbox_foundry import adapters, web
from darkbox_foundry.workspace import init_workspace


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _req(url: str, *, method: str = "GET", data: bytes | None = None, headers: dict | None = None):
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with opener.open(req, timeout=10) as r:
            return int(r.status), dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return int(e.code), dict(e.headers), e.read().decode("utf-8", "replace")


def _chunked_mcp_call(port: int, access_token: str, req_id: int, name: str, arguments: dict):
    """Send POST /mcp with Transfer-Encoding: chunked (exact Google Gemini wire format)."""
    body = json.dumps({
        "jsonrpc": "2.0",
        "id": req_id,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }).encode("utf-8")
    mid = max(1, len(body) // 2)
    chunks = (
        f"{mid:x}\r\n".encode("ascii") + body[:mid] + b"\r\n"
        + f"{len(body) - mid:x}\r\n".encode("ascii") + body[mid:] + b"\r\n"
        + b"0\r\n\r\n"
    )
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    conn.putrequest("POST", "/mcp")
    conn.putheader("Host", f"127.0.0.1:{port}")
    conn.putheader("Content-Type", "application/json")
    conn.putheader("Transfer-Encoding", "chunked")
    conn.putheader("MCP-Protocol-Version", "2025-11-25")
    conn.putheader("Authorization", f"Bearer {access_token}")
    conn.endheaders()
    conn.send(chunks)
    resp = conn.getresponse()
    raw = resp.read().decode("utf-8", "replace")
    conn.close()
    assert resp.status == 200, f"HTTP {resp.status}: {raw}"
    return json.loads(raw)["result"]


class TestMCPFull12ToolsRealMode(unittest.TestCase):
    def test_all_12_tools_in_real_persisted_foundry_toml_mode(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-real12-") as td:
            root = pathlib.Path(td)
            ws = root / "workspace"
            runs = root / "runs"
            ars = root / "arsenal"
            ops = root / "ops"
            cfg_path = root / "foundry.toml"
            p1 = root / "profiles" / "codex-1"
            p2 = root / "profiles" / "claude-1"
            p1.mkdir(parents=True)
            p2.mkdir(parents=True)

            init_workspace(ws, runs, ars, run_title="Alpha Real Project", agent_count=2)
            (ws / "MISSION.md").write_text("Initial alpha mission.\n", encoding="utf-8")
            (ws / "PROJECT_BRAIN.md").write_text("# Brain\nVerified state.\n", encoding="utf-8")
            (ws / "app.py").write_text("print('hello real workspace')\n", encoding="utf-8")
            # Minimal valid 1x1 PNG inside workspace
            png_1x1 = base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
            )
            (ws / "shots").mkdir()
            (ws / "shots" / "ui.png").write_bytes(png_1x1)
            (ops / "verdicts").mkdir(parents=True)
            (ops / "verdicts" / "verdict_001.json").write_text(
                json.dumps({"final_pass": True, "final_score": 91.5, "layer1": {"score": 100}}),
                encoding="utf-8",
            )

            cfg_path.write_text(
                '[foundry]\n'
                'name = "Real Audit Box"\n'
                'backend = "local"\n'
                'max_rounds = 4\n'
                'ui_language = "en"\n'
                'report_language = "en"\n'
                f'workspace_dir = "{ws.as_posix()}"\n'
                f'runs_archive_dir = "{runs.as_posix()}"\n'
                f'arsenal_dir = "{ars.as_posix()}"\n'
                f'ops_room_dir = "{ops.as_posix()}"\n\n'
                '[[builders]]\n'
                'id = "Agent-Codex"\n'
                'adapter = "codex"\n'
                f'profile_dir = "{p1.as_posix()}"\n\n'
                '[[builders]]\n'
                'id = "Agent-Claude"\n'
                'adapter = "claude"\n'
                f'profile_dir = "{p2.as_posix()}"\n',
                encoding="utf-8",
            )

            b1 = adapters.AgentSpec("Agent-Codex", "codex", str(p1))
            b2 = adapters.AgentSpec("Agent-Claude", "claude", str(p2))
            master_tok = "real-mode-master-token-99887766"
            srv = web.create_hud_server(
                host="127.0.0.1",
                port=0,
                workspace_dir=ws,
                runs_archive_dir=runs,
                arsenal_dir=ars,
                ops_room_dir=ops,
                builders=[b1, b2],
                judges=[],
                backend="local",
                name="Real Audit Box",
                config_path=cfg_path,
                mcp_token=master_tok,
            )
            port = srv.server_port
            base = f"http://127.0.0.1:{port}"
            t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
            t.start()
            try:
                # Authenticate via FULL OAuth 2.1 DCR + PKCE S256
                redir = "https://oauth-redirect.googleusercontent.com/r/real-12-audit"
                st_r, _, b_r = _req(
                    f"{base}/oauth/register", method="POST",
                    data=json.dumps({"client_name": "Audit Client", "redirect_uris": [redir]}).encode(),
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(st_r, 201)
                c = json.loads(b_r)
                verifier = "audit-pkce-verifier-0123456789-abcdefghijklmnopqrstuvwxyz"
                challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
                form = urllib.parse.urlencode({
                    "client_id": c["client_id"], "redirect_uri": redir, "response_type": "code",
                    "scope": "mcp", "state": "s1", "code_challenge": challenge,
                    "code_challenge_method": "S256", "decision": "approve", "operator_token": master_tok,
                }).encode()
                st_a, h_a, _ = _req(f"{base}/oauth/authorize", method="POST", data=form,
                                    headers={"Content-Type": "application/x-www-form-urlencoded"})
                self.assertEqual(st_a, 302)
                code = urllib.parse.parse_qs(urllib.parse.urlsplit(h_a["Location"]).query)["code"][0]
                t_form = urllib.parse.urlencode({
                    "grant_type": "authorization_code", "code": code, "redirect_uri": redir,
                    "client_id": c["client_id"], "client_secret": c["client_secret"], "code_verifier": verifier,
                }).encode()
                st_t, _, b_t = _req(f"{base}/oauth/token", method="POST", data=t_form,
                                    headers={"Content-Type": "application/x-www-form-urlencoded"})
                self.assertEqual(st_t, 200)
                at = json.loads(b_t)["access_token"]

                def call(i, tool_name, args):
                    res = _chunked_mcp_call(port, at, i, tool_name, args)
                    return res

                # 1. darkbox_status
                r1 = call(1, "darkbox_status", {})
                self.assertFalse(r1["isError"])
                d1 = json.loads(r1["content"][0]["text"])
                self.assertIn("Alpha Real Project", d1["project_title"])

                # 2. darkbox_doctor
                r2 = call(2, "darkbox_doctor", {})
                self.assertFalse(r2["isError"])
                d2 = json.loads(r2["content"][0]["text"])
                self.assertIn("isolation", d2)

                # 3. darkbox_read_board (verifies board + mission + project_brain!)
                r3 = call(3, "darkbox_read_board", {"tail_lines": 50})
                self.assertFalse(r3["isError"])
                d3 = json.loads(r3["content"][0]["text"])
                self.assertIn("Alpha Real Project", d3["board"])
                self.assertIn("Initial alpha mission", d3["mission"])
                self.assertIn("Verified state", d3["project_brain"])

                # 4. darkbox_read_verdict
                r4 = call(4, "darkbox_read_verdict", {})
                self.assertFalse(r4["isError"])
                d4 = json.loads(r4["content"][0]["text"])
                self.assertEqual(d4["final_score"], 91.5)

                # 5. darkbox_workspace_read (list, read, and traversal block)
                r5a = call(5, "darkbox_workspace_read", {})
                self.assertIn("app.py", json.loads(r5a["content"][0]["text"])["files"])
                r5b = call(6, "darkbox_workspace_read", {"path": "app.py"})
                self.assertIn("hello real workspace", json.loads(r5b["content"][0]["text"])["content"])
                r5c = call(7, "darkbox_workspace_read", {"path": "../foundry.toml"})
                self.assertTrue(r5c["isError"])

                # 6. darkbox_screenshot (list + real PNG image block)
                r6a = call(8, "darkbox_screenshot", {})
                self.assertIn("shots/ui.png", json.loads(r6a["content"][0]["text"])["screenshots"])
                r6b = call(9, "darkbox_screenshot", {"path": "shots/ui.png"})
                self.assertEqual(r6b["content"][0]["type"], "image")
                self.assertEqual(base64.b64decode(r6b["content"][0]["data"]), png_1x1)

                # 7. darkbox_config (read + persisted patch including cargo test + reject shell RCE)
                r7a = call(10, "darkbox_config", {"action": "patch", "patch": {"max_rounds": 6, "report_language": "vi", "verify_cmd": ["cargo", "test"]}})
                self.assertFalse(r7a["isError"], r7a)
                d7a = json.loads(r7a["content"][0]["text"])
                self.assertTrue(d7a["persisted"])
                self.assertEqual(d7a["settings"]["verify_cmd"], ["cargo", "test"])
                self.assertIn('report_language = "vi"', cfg_path.read_text(encoding="utf-8"))
                r7b = call(11, "darkbox_config", {"action": "patch", "patch": {"verify_cmd": ["bash", "-c", "id"]}})
                self.assertTrue(r7b["isError"])

                # 8. darkbox_tools (attach -> persisted to foundry.toml -> refresh -> remove)
                r8a = call(12, "darkbox_tools", {
                    "action": "attach",
                    "name": "local-echo-bridge",
                    "kind": "service",
                    "endpoint": "http://127.0.0.1:9999/health",
                    "usage_hint": "GET /health to check local bridge",
                    "description": "Test service",
                })
                self.assertFalse(r8a["isError"], r8a)
                self.assertIn("local-echo-bridge", (ws / "CAPABILITY_MAP.md").read_text(encoding="utf-8"))
                r8b = call(13, "darkbox_tools", {"action": "refresh"})
                self.assertFalse(r8b["isError"])
                r8c = call(14, "darkbox_tools", {"action": "remove", "name": "local-echo-bridge"})
                self.assertFalse(r8c["isError"])

                # 9. darkbox_accounts (list + check + isolation guardrail + valid assign without exposing secrets)
                r9a = call(15, "darkbox_accounts", {"action": "list"})
                self.assertFalse(r9a["isError"])
                self.assertNotIn(master_tok, r9a["content"][0]["text"])
                # Sharing one profile folder across builder + advisor MUST be rejected for isolation
                r9_bad = call(16, "darkbox_accounts", {"action": "assign", "adapter": "codex", "roles": ["builder", "advisor"]})
                self.assertTrue(r9_bad["isError"])
                # Assigning a separate adapter as advisor MUST succeed and persist cleanly
                r9b = call(25, "darkbox_accounts", {"action": "assign", "adapter": "grok", "roles": ["advisor"]})
                self.assertFalse(r9b["isError"], r9b)
                adv_obj = json.loads(r9b["content"][0]["text"])["advisor"]
                self.assertEqual(adv_obj["adapter"], "grok")

                # 10. darkbox_directive (board note + MISSION.md update)
                r10 = call(17, "darkbox_directive", {"message": "Focus on edge tests now.", "update_mission": True, "trigger_rounds": 0})
                self.assertFalse(r10["isError"], r10)
                self.assertIn("Focus on edge tests now.", (ws / "MISSION.md").read_text(encoding="utf-8"))
                self.assertIn("Focus on edge tests now.", (ws / "BOARD.md").read_text(encoding="utf-8"))

                # 11. darkbox_run_control (pause & resume)
                r11a = call(18, "darkbox_run_control", {"action": "pause"})
                self.assertFalse(r11a["isError"])
                self.assertTrue(json.loads(r11a["content"][0]["text"])["paused"])
                r11b = call(19, "darkbox_run_control", {"action": "resume"})
                self.assertFalse(r11b["isError"])
                self.assertFalse(json.loads(r11b["content"][0]["text"])["paused"])

                # 12. darkbox_projects (new -> list -> spawn_separate -> verify HTTP 200 -> stop_separate -> stop_and_switch)
                r12a = call(20, "darkbox_projects", {"action": "new", "title": "Beta Real Project", "mission": "Build Beta cleanly"})
                self.assertFalse(r12a["isError"], r12a)
                r12b = call(21, "darkbox_projects", {"action": "list"})
                archived = json.loads(r12b["content"][0]["text"])["archived_runs"]
                self.assertTrue(archived, f"Expected archived Alpha run: {archived}")
                alpha_run = archived[0]["name"]

                r12c = call(22, "darkbox_projects", {"action": "switch", "run_name": alpha_run, "mode": "spawn_separate"})
                self.assertFalse(r12c["isError"], r12c)
                sep = json.loads(r12c["content"][0]["text"])
                sep_port = int(sep["port"])
                st_sep, _, _ = _req(f"http://127.0.0.1:{sep_port}/api/live")
                self.assertEqual(st_sep, 200)

                r12d = call(23, "darkbox_projects", {"action": "stop_separate", "port": sep_port})
                self.assertFalse(r12d["isError"], r12d)
                self.assertTrue(json.loads(r12d["content"][0]["text"])["ok"])

                r12e = call(24, "darkbox_projects", {"action": "switch", "run_name": alpha_run, "mode": "stop_and_switch"})
                self.assertFalse(r12e["isError"], r12e)
                self.assertIn("Alpha Real Project", (ws / "BOARD.md").read_text(encoding="utf-8"))
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()

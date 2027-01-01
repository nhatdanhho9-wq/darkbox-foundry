"""End-to-end tests for the built-in DarkBox Foundry MCP server (stdio + Streamable HTTP)."""
from __future__ import annotations

import base64
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import threading
import tomllib
import unittest
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry import __version__
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.mcp_server import TOOLS, resolve_token
from darkbox_foundry.web import create_hud_server
from scripts.mcp_fixture import remote_mcp_target

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestMCPServerE2E(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="foundry-mcp-")
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.profiles = self.root / "profiles"
        self.home.mkdir()
        self.profiles.mkdir()
        self.secret_token = "sk-" + "ant-api03-" + "x" * 40
        (self.profiles / "codex-main").mkdir()
        (self.profiles / "codex-main" / "auth.json").write_text(
            json.dumps({"access_token": self.secret_token}), encoding="utf-8"
        )
        self.options = prepare_demo(self.root / "demo")

    def _start_hud(self, *, host: str = "127.0.0.1", **overrides):
        opts = dict(self.options)
        opts.update(overrides)
        server = create_hud_server(
            host=host,
            port=0,
            home_dir=self.home,
            profiles_root=self.profiles,
            **opts,
        )
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return server

    def _post_mcp(self, port: int, payload: dict, *, token: str | None = None, origin: str | None = None,
                  host: str = "127.0.0.1", extra_headers=None):
        headers = {"Content-Type": "application/json", **(extra_headers or {})}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if origin is not None:
            headers["Origin"] = origin
        req = Request(
            f"http://{host}:{port}/mcp",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, (json.loads(raw) if raw.strip() else None)
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw) if raw.strip() else None
            except json.JSONDecodeError:
                body = {"raw": raw}
            return exc.code, body

    def test_rejected_directive_does_not_write_mission_before_epoch_check(self):
        from unittest.mock import patch

        server = self._start_hud()
        api = server.mcp.api
        workspace = self.options["workspace_dir"]
        mission = workspace / "MISSION.md"
        mission.write_text("original", encoding="utf-8")

        def switch_before_write(route, payload=None):
            if route == "inject":
                api("switch", {"run_name": "Status_page", "project_epoch": payload["project_epoch"]})
            return api(route, payload)

        with patch.object(server.mcp, "api", switch_before_write):
            with self.assertRaisesRegex(ValueError, "PROJECT_CHANGED"):
                server.mcp.call("darkbox_directive", {"message": "stale", "update_mission": True})
        self.assertFalse(mission.exists())
        archived = list(self.options["runs_archive_dir"].glob("*/MISSION.md"))
        self.assertEqual([p.read_text(encoding="utf-8") for p in archived], ["original"])
        server.mcp.call("darkbox_directive", {"message": "fresh", "update_mission": True})
        self.assertEqual(mission.read_text(encoding="utf-8"), "fresh\n")

    def test_example_config_and_cli_print_config(self) -> None:
        example_path = REPO_ROOT / ".mcp.json.example"
        self.assertTrue(example_path.is_file(), "Missing .mcp.json.example at repo root")
        example = json.loads(example_path.read_text(encoding="utf-8"))
        self.assertIn("mcpServers", example)
        self.assertIn("darkbox", example["mcpServers"])

        cfg = self.root / "my-foundry.toml"
        proc = subprocess.run(
            [sys.executable, "-m", "darkbox_foundry.cli", "mcp", "--config", str(cfg), "--print-config"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        printed = json.loads(proc.stdout)
        entry = printed["mcpServers"]["darkbox"]
        self.assertEqual(entry["command"], sys.executable)
        self.assertIn(str(cfg.resolve()), entry["args"])
        self.assertIn("mcp", entry["args"])

        mod_proc = subprocess.run(
            [sys.executable, "-m", "darkbox_foundry.mcp_server", "--config", str(cfg), "--print-config"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(mod_proc.returncode, 0, mod_proc.stderr)
        self.assertEqual(json.loads(mod_proc.stdout), printed)

    def test_non_loopback_http_mcp_fails_closed_401_and_persists_0600_token(self) -> None:
        server = self._start_hud(host="0.0.0.0")
        port = server.server_port
        token_file = pathlib.Path(self.options["ops_room_dir"]) / "mcp.token"
        self.assertTrue(token_file.is_file(), "Non-loopback HUD must auto-generate ops_room_dir/mcp.token")
        if os.name != "nt":
            mode = stat.S_IMODE(token_file.stat().st_mode)
            self.assertEqual(mode, 0o600, f"Expected 0600 perms on mcp.token, got {oct(mode)}")
        token = token_file.read_text(encoding="ascii").strip()
        self.assertGreaterEqual(len(token), 40)
        self.assertEqual(server.mcp.token, token)

        init_req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-06-18"},
        }
        # Exercise the TCP peer check independently of Host, even when
        # the container only has a loopback network interface.
        remote = SimpleNamespace(client_address=("192.0.2.2", 1234), headers={"Host": "127.0.0.1"})
        self.assertFalse(server.mcp.authorized(remote))
        peer, remote_headers = remote_mcp_target()
        code_no_auth, body_no_auth = self._post_mcp(port, init_req, host=peer, extra_headers=remote_headers)
        self.assertEqual(code_no_auth, 401, body_no_auth)

        code_bad_auth, body_bad_auth = self._post_mcp(port, init_req, token="wrong-token-12345")
        self.assertEqual(code_bad_auth, 401, body_bad_auth)

        for headers in ({"X-Forwarded-Proto": "https"}, {"Host": "proxy.example"}):
            req = Request(f"http://127.0.0.1:{port}/mcp", data=json.dumps(init_req).encode(), headers=headers)
            with self.assertRaises(HTTPError) as rejected:
                urlopen(req, timeout=5)
            self.assertEqual(rejected.exception.code, 401)

        code_local, body_local = self._post_mcp(port, init_req)
        self.assertEqual(code_local, 200, body_local)
        self.assertEqual(body_local["result"]["serverInfo"]["name"], "darkbox-foundry")

        code_ok, body_ok = self._post_mcp(port, init_req, token=token, host=peer, extra_headers=remote_headers)
        self.assertEqual(code_ok, 200, body_ok)
        self.assertEqual(body_ok["result"]["serverInfo"]["name"], "darkbox-foundry")
        self.assertEqual(body_ok["result"]["serverInfo"]["version"], __version__)
        self.assertTrue(body_ok["result"]["instructions"])

        # Notification returns HTTP 202 with empty body
        code_notif, body_notif = self._post_mcp(
            port, {"jsonrpc": "2.0", "method": "notifications/initialized"}, token=token
        )
        self.assertEqual(code_notif, 202)
        self.assertIsNone(body_notif)

        # Cross-origin browser request must be rejected with 403
        code_origin, _ = self._post_mcp(port, {"jsonrpc": "2.0", "id": 2, "method": "ping"}, token=token, origin="https://evil.example")
        self.assertEqual(code_origin, 403)

    def test_loopback_http_mcp_covers_all_12_tools_screenshot_image_and_security_guards(self) -> None:
        ws = pathlib.Path(self.options["workspace_dir"])
        (ws / "PROJECT_BRAIN.md").write_text("# Brain\nKnown state ok.\n", encoding="utf-8")
        (ws / ".env").write_text(f"API_KEY={self.secret_token}\n", encoding="utf-8")
        outside = self.root / "outside_secret.txt"
        outside.write_text("TOP_SECRET_OUTSIDE_WORKSPACE", encoding="utf-8")
        if os.name != "nt":
            (ws / "link_escape.txt").symlink_to(outside)

        server = self._start_hud(host="127.0.0.1")
        port = server.server_port
        self.assertEqual(server.mcp.token, "")

        # 1. tools/list returns all 12 expected tools
        code, listed = self._post_mcp(port, {"jsonrpc": "2.0", "id": 10, "method": "tools/list", "params": {}})
        self.assertEqual(code, 200)
        tool_names = [t["name"] for t in listed["result"]["tools"]]
        self.assertEqual(len(tool_names), 12)
        expected = {
            "darkbox_status",
            "darkbox_doctor",
            "darkbox_read_board",
            "darkbox_read_verdict",
            "darkbox_workspace_read",
            "darkbox_screenshot",
            "darkbox_projects",
            "darkbox_directive",
            "darkbox_run_control",
            "darkbox_config",
            "darkbox_accounts",
            "darkbox_tools",
        }
        self.assertEqual(set(tool_names), expected)
        self.assertEqual(len(TOOLS), 12)
        patch_schema = next(t for t in listed["result"]["tools"] if t["name"] == "darkbox_config")["inputSchema"]["properties"]["patch"]
        self.assertIs(patch_schema.get("additionalProperties"), False)
        self.assertNotIn("additionalProperties", patch_schema["properties"])

        def call_tool(name: str, arguments: dict | None = None, req_id: int = 1):
            c, body = self._post_mcp(
                port,
                {"jsonrpc": "2.0", "id": req_id, "method": "tools/call", "params": {"name": name, "arguments": arguments or {}}},
            )
            self.assertEqual(c, 200, body)
            return body["result"]

        # 2. darkbox_status
        st = call_tool("darkbox_status")
        self.assertFalse(st["isError"])
        st_data = json.loads(st["content"][0]["text"])
        self.assertEqual(st_data["backend"], "demo")
        self.assertIn("capabilities", st_data)
        self.assertIn("action_needed", st_data)

        # 3. darkbox_doctor (no secret leakage)
        doc = call_tool("darkbox_doctor")
        self.assertFalse(doc["isError"])
        self.assertNotIn(self.secret_token, doc["content"][0]["text"])

        # 4. darkbox_read_board with round & tail_lines
        brd_round = call_tool("darkbox_read_board", {"round": 1})
        self.assertFalse(brd_round["isError"])
        brd_data = json.loads(brd_round["content"][0]["text"])
        self.assertIn("Round 001", brd_data["board"])
        self.assertIn("Known state ok.", brd_data["project_brain"])
        brd_tail = call_tool("darkbox_read_board", {"tail_lines": 3})
        self.assertFalse(brd_tail["isError"])
        self.assertLessEqual(len(json.loads(brd_tail["content"][0]["text"])["board"].splitlines()), 3)

        # 5. darkbox_read_verdict
        verd = call_tool("darkbox_read_verdict")
        self.assertFalse(verd["isError"])
        verd_data = json.loads(verd["content"][0]["text"])
        self.assertEqual(verd_data["final_score"], 95.8)

        # 6. darkbox_workspace_read (list + read + block traversal / .env / symlink)
        ws_list = json.loads(call_tool("darkbox_workspace_read")["content"][0]["text"])["files"]
        self.assertIn("pulse.py", ws_list)
        self.assertNotIn(".env", ws_list)
        ws_file = json.loads(call_tool("darkbox_workspace_read", {"path": "pulse.py"})["content"][0]["text"])
        self.assertIn("def availability", ws_file["content"])
        for bad_path in ("../outside_secret.txt", ".env", ".git/HEAD", "link_escape.txt"):
            bad = call_tool("darkbox_workspace_read", {"path": bad_path})
            self.assertTrue(bad["isError"], f"Expected path rejection for {bad_path!r}: {bad}")
            self.assertNotIn("TOP_SECRET", bad["content"][0]["text"])
            self.assertNotIn(self.secret_token, bad["content"][0]["text"])

        # 7. darkbox_screenshot (list + real PNG base64 image content block)
        shots = json.loads(call_tool("darkbox_screenshot")["content"][0]["text"])["screenshots"]
        self.assertIn("pulse.png", shots)
        img_res = call_tool("darkbox_screenshot", {"path": "pulse.png"})
        self.assertFalse(img_res["isError"])
        block = img_res["content"][0]
        self.assertEqual(block["type"], "image")
        self.assertEqual(block["mimeType"], "image/png")
        decoded = base64.b64decode(block["data"])
        self.assertTrue(decoded.startswith(b"\x89PNG\r\n\x1a\n"))

        # 8. darkbox_tools (attach + refresh + reject arbitrary shell + remove)
        att = call_tool(
            "darkbox_tools",
            {
                "action": "attach",
                "name": "mcp-py-probe",
                "kind": "cli",
                "check_cmd": "python3 --version",
                "description": "Python check via MCP",
                "usage_hint": "Use python3 -m unittest",
            },
        )
        self.assertFalse(att["isError"], att)
        att_data = json.loads(att["content"][0]["text"])
        self.assertTrue(any(t["name"] == "mcp-py-probe" and t["usage_hint"] == "Use python3 -m unittest" for t in att_data["tools"]))
        shell_err = call_tool("darkbox_tools", {"action": "attach", "name": "evil", "check_cmd": "id; cat /etc/passwd"})
        self.assertTrue(shell_err["isError"])
        rem = call_tool("darkbox_tools", {"action": "remove", "name": "mcp-py-probe"})
        self.assertFalse(rem["isError"], rem)

        # 9. darkbox_config (patch allowed setting + reject shell verify_cmd)
        cfg_ok = call_tool("darkbox_config", {"action": "patch", "patch": {"max_rounds": 5, "report_language": "vi"}})
        self.assertFalse(cfg_ok["isError"], cfg_ok)
        cfg_data = json.loads(cfg_ok["content"][0]["text"])
        self.assertEqual(cfg_data["settings"]["max_rounds"], 5)
        self.assertEqual(cfg_data["settings"]["report_language"], "vi")
        cfg_bad = call_tool("darkbox_config", {"action": "patch", "patch": {"verify_cmd": ["sh", "-c", "id"]}})
        self.assertTrue(cfg_bad["isError"])

        # 10. darkbox_accounts (list/check never leaks raw OAuth tokens)
        acc = call_tool("darkbox_accounts", {"action": "list"})
        self.assertFalse(acc["isError"])
        self.assertNotIn(self.secret_token, acc["content"][0]["text"])
        self.assertIn("vendors", json.loads(acc["content"][0]["text"]))

        # 11. darkbox_directive + update_mission + darkbox_run_control pause/resume
        dir_res = call_tool("darkbox_directive", {"message": "Audit edge cases", "update_mission": True, "trigger_rounds": 0})
        self.assertFalse(dir_res["isError"], dir_res)
        self.assertIn("Audit edge cases", (ws / "MISSION.md").read_text(encoding="utf-8"))
        self.assertIn("Audit edge cases", (ws / "BOARD.md").read_text(encoding="utf-8"))

        paused = json.loads(call_tool("darkbox_run_control", {"action": "pause"})["content"][0]["text"])
        self.assertTrue(paused["paused"])
        resumed = json.loads(call_tool("darkbox_run_control", {"action": "resume"})["content"][0]["text"])
        self.assertFalse(resumed["paused"])

        # 12. darkbox_projects (list + new + switch)
        plist = json.loads(call_tool("darkbox_projects", {"action": "list"})["content"][0]["text"])
        self.assertTrue(plist["archived_runs"])
        pnew = json.loads(
            call_tool(
                "darkbox_projects",
                {"action": "new", "title": "MCP Created App", "mission": "Build API", "report_language": "en"},
            )["content"][0]["text"]
        )
        self.assertTrue(pnew["ok"])
        self.assertIn("Build API", (ws / "MISSION.md").read_text(encoding="utf-8"))
        archived_name = pathlib.Path(pnew["archived_to"]).name
        psw = json.loads(call_tool("darkbox_projects", {"action": "switch", "run_name": archived_name})["content"][0]["text"])
        self.assertTrue(psw["ok"])

    def test_stdio_cli_subprocess_e2e_initialize_tools_config_and_screenshot(self) -> None:
        ws = self.root / "stdio-ws"
        runs = self.root / "stdio-runs"
        ars = self.root / "stdio-ars"
        ops = self.root / "stdio-ops"
        ws.mkdir()
        (ws / "BOARD.md").write_text("# Shared Message Board — Stdio Proof\n", encoding="utf-8")
        (ws / "shot.png").write_bytes((REPO_ROOT / "darkbox_foundry" / "pulse.png").read_bytes())
        cfg = self.root / "stdio-foundry.toml"
        cfg.write_text(
            "\n".join([
                "[foundry]",
                'name = "Stdio Proof"',
                'backend = "local"',
                'judge_backend = "host"',
                f'workspace_dir = "{ws.as_posix()}"',
                f'runs_archive_dir = "{runs.as_posix()}"',
                f'arsenal_dir = "{ars.as_posix()}"',
                f'ops_room_dir = "{ops.as_posix()}"',
                "max_rounds = 4",
                'ui_language = "en"',
                'report_language = "en"',
                "",
                "[[builders]]",
                'id = "Agent-Codex"',
                'adapter = "codex"',
                f'profile_dir = "{(self.profiles / "codex-main").as_posix()}"',
                "",
                "[[builders]]",
                'id = "Agent-Claude"',
                'adapter = "claude"',
                f'profile_dir = "{(self.profiles / "claude-main").as_posix()}"',
                "",
            ]) + "\n",
            encoding="utf-8",
        )

        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "darkbox_status", "arguments": {}}},
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "darkbox_tools",
                    "arguments": {
                        "action": "attach",
                        "name": "stdio-py",
                        "kind": "cli",
                        "check_cmd": "python3 --version",
                        "usage_hint": "Run python3 -m unittest",
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "darkbox_config", "arguments": {"action": "patch", "patch": {"max_rounds": 6}}},
            },
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {"name": "darkbox_screenshot", "arguments": {"path": "shot.png"}},
            },
        ]
        stdin_blob = "\n".join(json.dumps(r) for r in requests) + "\n"
        proc = subprocess.run(
            [sys.executable, "-m", "darkbox_foundry.cli", "mcp", "--config", str(cfg)],
            input=stdin_blob,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        by_id = {msg["id"]: msg for msg in lines}
        self.assertEqual(len(lines), 7)  # 7 requests with id; notification produced no response line
        self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "darkbox-foundry")
        self.assertEqual(by_id[2]["result"], {})
        self.assertEqual(len(by_id[3]["result"]["tools"]), 12)
        self.assertFalse(by_id[4]["result"]["isError"])
        self.assertFalse(by_id[5]["result"]["isError"], by_id[5])
        self.assertFalse(by_id[6]["result"]["isError"], by_id[6])
        self.assertEqual(tomllib.loads(cfg.read_text(encoding="utf-8"))["foundry"]["max_rounds"], 6)
        img_block = by_id[7]["result"]["content"][0]
        self.assertEqual(img_block["type"], "image")
        self.assertEqual(img_block["mimeType"], "image/png")
        self.assertTrue(base64.b64decode(img_block["data"]).startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertNotIn(self.secret_token, proc.stdout)

    def test_resolve_token_loopback_vs_explicit_and_non_loopback(self) -> None:
        ops = self.root / "tok-ops" / "nested"
        self.assertEqual(resolve_token("127.0.0.1", ops), "")
        self.assertEqual(resolve_token("localhost", ops), "")
        self.assertEqual(resolve_token("127.0.0.1", ops, "explicit-token-abc"), "explicit-token-abc")
        auto = resolve_token("0.0.0.0", ops)
        self.assertGreaterEqual(len(auto), 40)
        self.assertEqual(resolve_token("0.0.0.0", ops), auto)

    def test_stdio_without_config_uses_disposable_demo_and_explicit_missing_config_fails(self) -> None:
        empty_cwd = self.root / "no-config-cwd"
        empty_cwd.mkdir()
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": None},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": None},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "darkbox_status", "arguments": None}},
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "darkbox_tools",
                    "arguments": {
                        "action": "attach",
                        "name": "cam-probe",
                        "kind": "device",
                        "check_cmd": "ffmpeg -version",
                        "usage_hint": "Capture from /dev/video0",
                        "extra_devices": ["/dev/video0"],
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "darkbox_config",
                    "arguments": {"action": "patch", "patch": {"verify_cmd": ["python3", "-m", "unittest", "discover", "-v"]}},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "darkbox_screenshot", "arguments": {"path": "pulse.png"}},
            },
        ]
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        proc = subprocess.run(
            [sys.executable, "-m", "darkbox_foundry.cli", "mcp"],
            input="\n\n".join(json.dumps(r) for r in requests) + "\n\n",
            cwd=str(empty_cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(list(empty_cwd.iterdir()), [], "Demo stdio fallback must not write files into cwd")
        stdout_lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(stdout_lines), 6, stdout_lines)
        by_id = {msg["id"]: msg for msg in (json.loads(ln) for ln in stdout_lines)}
        self.assertEqual(len(by_id[2]["result"]["tools"]), 12)
        self.assertFalse(by_id[3]["result"]["isError"])
        self.assertFalse(by_id[4]["result"]["isError"], by_id[4])
        self.assertFalse(by_id[5]["result"]["isError"], by_id[5])
        self.assertEqual(by_id[6]["result"]["content"][0]["type"], "image")
        self.assertTrue(base64.b64decode(by_id[6]["result"]["content"][0]["data"]).startswith(b"\x89PNG\r\n\x1a\n"))

        # Explicit missing --config must remain fail-closed (rc=2)
        missing = subprocess.run(
            [sys.executable, "-m", "darkbox_foundry.cli", "mcp", "--config", str(empty_cwd / "missing.toml")],
            input='{"jsonrpc":"2.0","id":1,"method":"ping"}\n',
            cwd=str(empty_cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(missing.returncode, 2)
        self.assertIn("CONFIG_NOT_FOUND", missing.stderr)

    def test_mcp_edge_cases_read_only_config_tail_1_and_get_mcp_method_guard(self) -> None:
        server = self._start_hud(host="0.0.0.0")
        port = server.server_port
        token = server.mcp.token

        # Off-box GET /mcp without Bearer fails closed with 401.
        # A loopback peer is already authorized, so GET is 405 Method Not Allowed.
        peer, remote_headers = remote_mcp_target()
        with self.assertRaises(HTTPError) as remote_get:
            urlopen(Request(f"http://{peer}:{port}/mcp", headers=remote_headers, method="GET"), timeout=10)
        self.assertEqual(remote_get.exception.code, 401)
        with self.assertRaises(HTTPError) as no_auth:
            urlopen(Request(f"http://127.0.0.1:{port}/mcp", method="GET"), timeout=10)
        self.assertEqual(no_auth.exception.code, 405)
        with self.assertRaises(HTTPError) as wrong_method:
            urlopen(
                Request(f"http://127.0.0.1:{port}/mcp", headers={"Authorization": f"Bearer {token}"}, method="GET"),
                timeout=10,
            )
        self.assertEqual(wrong_method.exception.code, 405)

        # Streamable HTTP: an unsupported protocol version is rejected after auth.
        bad_version = Request(
            f"http://127.0.0.1:{port}/mcp",
            data=b'{"jsonrpc":"2.0","id":9,"method":"ping"}',
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                     "MCP-Protocol-Version": "1999-01-01"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as unsupported:
            urlopen(bad_version, timeout=10)
        self.assertEqual(unsupported.exception.code, 400)

        # DELETE is not a session terminator: 401 off-box without a token, 405 on loopback.
        with self.assertRaises(HTTPError) as delete_remote:
            urlopen(Request(f"http://{peer}:{port}/mcp", headers=remote_headers, method="DELETE"), timeout=10)
        self.assertEqual(delete_remote.exception.code, 401)
        with self.assertRaises(HTTPError) as delete_anon:
            urlopen(Request(f"http://127.0.0.1:{port}/mcp", method="DELETE"), timeout=10)
        self.assertEqual(delete_anon.exception.code, 405)
        with self.assertRaises(HTTPError) as delete_auth:
            urlopen(Request(f"http://127.0.0.1:{port}/mcp", headers={"Authorization": f"Bearer {token}"}, method="DELETE"), timeout=10)
        self.assertEqual(delete_auth.exception.code, 405)
        self.assertIn("POST", delete_auth.exception.headers.get("Allow", ""))

        # tail_lines=1 with round filter returns exactly 1 heading line (not the whole round)
        code, brd = self._post_mcp(
            port,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "darkbox_read_board", "arguments": {"round": 1, "tail_lines": 1}}},
            token=token,
        )
        self.assertEqual(code, 200)
        lines = json.loads(brd["result"]["content"][0]["text"])["board"].splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("Round 001", lines[0])

        # darkbox_config action="read" must not apply an accompanying patch
        code, cfg_read = self._post_mcp(
            port,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "darkbox_config", "arguments": {"action": "read", "patch": {"max_rounds": 99}}}},
            token=token,
        )
        self.assertEqual(code, 200)
        cfg_settings = json.loads(cfg_read["result"]["content"][0]["text"])["settings"]
        self.assertNotEqual(cfg_settings.get("max_rounds"), 99)
        self.assertEqual(cfg_settings.get("judge_timeout_sec"), 960)

        # darkbox_config allows judge_timeout_sec in [60, 1200] and rejects out-of-range values
        code, cfg_jt_ok = self._post_mcp(
            port,
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "darkbox_config", "arguments": {"action": "patch", "patch": {"judge_timeout_sec": 600}}}},
            token=token,
        )
        self.assertEqual(code, 200)
        self.assertFalse(cfg_jt_ok["result"]["isError"], cfg_jt_ok)
        self.assertEqual(json.loads(cfg_jt_ok["result"]["content"][0]["text"])["settings"]["judge_timeout_sec"], 600)

        for bad_timeout in (59, 1201):
            code, cfg_jt_bad = self._post_mcp(
                port,
                {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "darkbox_config", "arguments": {"action": "patch", "patch": {"judge_timeout_sec": bad_timeout}}}},
                token=token,
            )
            self.assertEqual(code, 200)
            self.assertTrue(cfg_jt_bad["result"]["isError"], (bad_timeout, cfg_jt_bad))

    def test_clean_allows_numeric_relay_token_metrics_and_strips_relay_secrets(self) -> None:
        from darkbox_foundry.mcp_server import clean

        dirty = {
            "remaining_tokens": 80_000_000,
            "tokens_used": 20_000_000,
            "token_limit": 100_000_000,
            "balance_tokens": None,
            "min_reserve_tokens": 500_000,
            "total_tokens": 1234,
            "exhausted_window": "tokens",
            "experimental_bearer_token": "secret-relay-value",
            "api_key": "relay-secret-key",
            "key_prefix": "rk_live_1234",
            "authorization": "Bearer supersecret",
            "access_token": "opaque",
        }
        sanitized = clean(dirty)
        self.assertEqual(sanitized["remaining_tokens"], 80_000_000)
        self.assertEqual(sanitized["tokens_used"], 20_000_000)
        self.assertEqual(sanitized["token_limit"], 100_000_000)
        self.assertIsNone(sanitized["balance_tokens"])
        self.assertEqual(sanitized["min_reserve_tokens"], 500_000)
        self.assertEqual(sanitized["total_tokens"], 1234)
        self.assertEqual(sanitized["exhausted_window"], "tokens")
        for forbidden in ("experimental_bearer_token", "api_key", "key_prefix", "authorization", "access_token"):
            self.assertNotIn(forbidden, sanitized)
        # Non-int values on token telemetry keys are still stripped fail-closed
        self.assertEqual(clean({"remaining_tokens": "secret-string", "tokens_used": True}), {})


if __name__ == "__main__":
    unittest.main()

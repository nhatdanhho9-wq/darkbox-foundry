"""Capture actual MCP exchanges, omitting the HTTP authorization header."""
import base64
import errno
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import tomllib
import unittest
from unittest.mock import patch

from darkbox_foundry.demo import prepare_demo, _advertised_urls
from darkbox_foundry.hud_address import hud_url
from darkbox_foundry.mcp_server import MCPServer, resolve_token, validate_patch
from darkbox_foundry.web import create_hud_server
from scripts.mcp_fixture import remote_mcp_target


def rpc(method, **params):
    return {"jsonrpc": "2.0", "method": method, "id": 1, "params": params}


def call(tool, **args):
    return rpc("tools/call", name="darkbox_" + tool, arguments=args)


def content(response):
    return response["result"]["content"][0]


class MCPTests(unittest.TestCase):
    proof = {}

    @classmethod
    def tearDownClass(cls):
        path = os.environ.get("FOUNDRY_MCP_EVIDENCE")
        if path:
            Path(path).write_text(json.dumps(cls.proof, indent=2), encoding="utf-8")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.opts = prepare_demo(self.base)
        self.ws = self.opts["workspace_dir"]
        self.ops = self.opts["ops_room_dir"]
        self.config = self.base / "foundry.toml"
        self.config.write_text('[foundry]\nmax_rounds=2\n', encoding="utf-8")
        self.png = (self.ws / "pulse.png").read_bytes()
        self.server = MCPServer(self.ws, self.ops, self.config, lambda: ("127.0.0.1", 0), "")
        env = patch.dict(os.environ, {"FOUNDRY_MCP_TOKEN": ""})
        env.start()
        self.addCleanup(env.stop)

    def start(self, host, token=None):
        server = create_hud_server(host=host, port=0, mcp_token=token, **self.opts)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.port = server.server_port
        self.log = []
        self.proof[self._testMethodName] = {"binding": list(server.server_address), "exchanges": self.log}

    def post(self, request, token="", expected=200, host="127.0.0.1", extra_headers=None):
        conn = http.client.HTTPConnection(host, self.port, timeout=20)
        headers = {"Content-Type": "application/json", **(extra_headers or {})}
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            conn.request("POST", "/mcp", json.dumps(request), headers)
            response = conn.getresponse()
            payload = json.loads(response.read() or b"null")
            self.log.append({"request": request, "status": response.status,
                             "bearer_supplied": bool(token), "body": payload})
            self.assertEqual(response.status, expected)
            return payload
        finally:
            conn.close()

    def check_image(self, response):
        block = content(response)
        self.assertEqual(block["type"], "image")
        self.assertEqual(block["mimeType"], "image/png")
        self.assertEqual(base64.b64decode(block["data"], validate=True), self.png)

    def test_stdio(self):
        requests = [rpc("initialize", protocolVersion="2025-06-18"),
                    {"jsonrpc": "2.0", "method": "notifications/initialized"},
                    rpc("tools/list"), call("status"),
                    call("tools", action="attach", name="Interpreter", kind="cli",
                         check_cmd="python3 --version", usage_hint="Check the interpreter version"),
                    call("tools", action="refresh"),
                    call("config", action="patch", patch={"max_rounds": 4}),
                    call("screenshot", path="pulse.png"), call("tools", action="remove", name="Interpreter")]
        cmd = [sys.executable, "-m", "darkbox_foundry.cli", "mcp", "--config", str(self.config)]
        proc = subprocess.run(cmd, input="".join(json.dumps(r) + "\n" for r in requests),
                              text=True, capture_output=True, timeout=30)
        self.proof["stdio"] = dict(command=cmd, requests=requests, stdout=proc.stdout,
                                   stderr=proc.stderr, exit_code=proc.returncode)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        responses = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual(len(responses), len(requests)-1)
        self.assertIn("instructions", responses[0]["result"])
        self.assertGreaterEqual(len(responses[1]["result"]["tools"]), 12)
        for response in responses[2:]:
            self.assertFalse(response["result"]["isError"], response)
        self.assertIn("phase", content(responses[2])["text"])
        self.assertIn("Interpreter", content(responses[4])["text"])
        self.assertEqual(tomllib.loads(self.config.read_text())["foundry"]["max_rounds"], 4)
        self.check_image(responses[6])
        self.assertNotIn("Interpreter", content(responses[7])["text"])

    def test_named_loopback_uses_local_listener(self):
        self.start("LOCALHOST")
        self.assertEqual(self.proof[self._testMethodName]["binding"][0], "127.0.0.1")
        self.assertGreaterEqual(len(self.post(rpc("tools/list"))["result"]["tools"]), 12)
        status = json.loads(content(self.post(call("status")))["text"])
        self.assertEqual(status["hud_url"], f"http://127.0.0.1:{self.port}/")
        self.check_image(self.post(call("screenshot", path="pulse.png")))

    def test_listener_urls_and_redirected_logs(self):
        self.assertEqual(hud_url("::1", 1234), "http://[::1]:1234")
        self.assertEqual(resolve_token("::1", self.ops), "")
        self.assertTrue(resolve_token("::", self.ops))
        with patch("darkbox_foundry.demo.sys.stdout") as stream, patch("darkbox_foundry.demo.socket.socket") as sock:
            stream.isatty.return_value = False
            self.assertEqual(_advertised_urls("0.0.0.0", 1234), ["http://127.0.0.1:1234/"])
            sock.assert_not_called()

    def test_http_loopback(self):
        self.start("127.0.0.1")
        self.assertIn("serverInfo", self.post(rpc("initialize"))["result"])
        self.post({"jsonrpc": "2.0", "method": "notifications/initialized"}, expected=202)
        self.assertEqual(self.post(rpc("ping"))["result"], {})
        self.assertIn("board", content(self.post(call("read_board", tail_lines=2)))["text"])
        self.assertIn("95.8", content(self.post(call("read_verdict")))["text"])
        self.assertIn("pulse.png", content(self.post(call("screenshot")))["text"])
        self.check_image(self.post(call("screenshot", path="pulse.png")))

    def test_offline_verifier_uses_real_http_with_nonlocal_host(self):
        self.start("0.0.0.0")
        with patch("scripts.mcp_fixture.socket.socket") as factory:
            connect = factory.return_value.__enter__.return_value.connect
            connect.side_effect = OSError(errno.ENETUNREACH, "offline")
            host, headers = remote_mcp_target()
            connect.side_effect = PermissionError(errno.EACCES, "denied")
            with self.assertRaises(PermissionError):
                remote_mcp_target()
        self.assertEqual(host, "127.0.0.1")
        self.post(rpc("ping"), host=host, extra_headers=headers, expected=401)
        token = (self.ops / "mcp.token").read_text().strip()
        self.assertEqual(self.post(rpc("ping"), token, host=host, extra_headers=headers)["result"], {})

    def test_http_non_loopback(self):
        self.start("0.0.0.0")
        token_file = self.ops / "mcp.token"
        if os.name == "posix":
            self.assertEqual(token_file.stat().st_mode & 0o777, 0o600)
        token = token_file.read_text().strip()
        self.assertEqual(resolve_token("0.0.0.0", self.ops), token)
        peer, headers = remote_mcp_target()
        self.proof[self._testMethodName]["transport"] = "loopback proxy" if headers else "routed"
        self.post(rpc("initialize"), expected=401, host=peer, extra_headers=headers)
        self.post(rpc("initialize"), "wrong", 401)
        self.assertIn("serverInfo", self.post(rpc("initialize"))["result"])
        self.post(rpc("initialize"), token, host=peer, extra_headers=headers)
        self.assertGreaterEqual(len(self.post(rpc("tools/list"), token)["result"]["tools"]), 12)
        marker = "dummy-value-for-mcp"
        (self.ws / "auth.json").write_text(marker)
        (self.ws / "notes.txt").write_text("access_token=" + marker)
        for request in [call("status"), call("tools"), call("config"), call("accounts", action="check"),
                        call("workspace_read", path="notes.txt"), call("workspace_read")]:
            response = self.post(request, token)
            self.assertFalse(response["result"]["isError"], response)
            self.assertNotIn(marker, str(response))
            self.assertNotIn(token, str(response))
        for path in ["../foundry.toml", "auth.json", ".git/config", "/etc/passwd", "a/../pulse.py"]:
            self.assertTrue(self.post(call("workspace_read", path=path), token)["result"]["isError"])
        self.check_image(self.post(call("screenshot", path="pulse.png"), token))

    def test_loopback_explicit(self):
        self.start("127.0.0.1", "example")
        self.post(rpc("ping"), expected=401)
        self.post(rpc("ping"), "example")

    def test_projects_and_directive(self):
        self.start("127.0.0.1")
        for request in [call("projects", action="new", title="My app", mission="First task", report_language="vi"),
                        call("directive", message="Next task", update_mission=True)]:
            self.assertFalse(self.post(request)["result"]["isError"])
        self.assertEqual((self.ws / "MISSION.md").read_text().strip(), "Next task")
        self.assertIn("Next task", (self.ws / "BOARD.md").read_text())
        self.assertIn("Status_page", content(self.post(call("projects")))["text"])
        self.assertFalse(self.post(call("projects", action="switch", run_name="Status_page"))["result"]["isError"])
        self.assertTrue((self.ws / "index.html").is_file())

    def test_pause_resume(self):
        self.start("127.0.0.1")
        for action in ["pause", "pause", "resume", "resume"]:
            self.assertFalse(self.post(call("run_control", action=action))["result"]["isError"])
            self.assertEqual((self.ops / "PAUSE_FOUNDRY").exists(), action == "pause")

    def test_invalid_settings(self):
        for values in ({"verify_cmd": ["sh", "-c", "date"]}, {"workspace_dir": "."},
                       {"max_rounds": True}, {"pass_threshold": 101}, {"backend": "invalid"}):
            with self.assertRaises(ValueError):
                validate_patch(values)

    def test_invalid_path(self):
        for name in (".env", ".ssh/id_rsa", "secrets.json", "test.pem", "C:/file", "..\\a"):
            with self.assertRaises(ValueError):
                self.server.path(name)

    def test_invalid_request(self):
        self.assertEqual(self.server.process(b"{")["error"]["code"], -32700)
        self.assertEqual(self.server.dispatch([])["error"]["code"], -32600)
        self.assertEqual(self.server.dispatch(rpc("oops"))["error"]["code"], -32601)
        self.assertEqual(self.server.dispatch(call("shell"))["error"]["code"], -32602)

    def test_board_round(self):
        (self.ws / "BOARD.md").write_text("## [Round 001]\nExample A\n## [Round 002]\nExample B\n")
        (self.ws / "PROJECT_BRAIN.md").write_text("Memo")
        result = content(self.server.dispatch(call("read_board", round=1)))["text"]
        self.assertIn("Example A", result)
        self.assertNotIn("Example B", result)
        self.assertIn("Memo", result)

    def test_account_roles(self):
        self.start("127.0.0.1")
        request = call("accounts", action="assign", adapter="codex", roles=["advisor"],
                       role_slots={"advisor": [1]})
        response = self.post(request)
        self.assertFalse(response["result"]["isError"], response)
        public = json.loads(content(response)["text"])
        vendor = next(v for v in public["vendors"] if v["adapter"] == "codex")
        self.assertTrue(vendor["roles"]["advisor"])
        self.assertNotIn("path", str(public))

    def test_doctor(self):
        self.start("127.0.0.1")
        response = self.post(call("doctor"))
        self.assertFalse(response["result"]["isError"], response)
        self.assertIn("isolation", content(response)["text"])

    def test_custom_command_hidden(self):
        self.config.write_text('[foundry]\nverify_cmd=["custom", "sensitive-argument"]\n')
        self.assertNotIn("sensitive-argument", str(self.server.dispatch(call("config"))))

    def test_refuse_symlink(self):
        if os.name == "posix":
            (self.ws / "linked.txt").symlink_to(self.config)
            self.assertTrue(self.server.dispatch(call("workspace_read", path="linked.txt"))["result"]["isError"])
            self.assertNotIn("linked.txt", self.server.files(False))

    def test_version_and_language_settings(self):
        response = self.server.dispatch(call("config", patch={"verify_cmd": ["python3", "--version"],
                                                             "report_language": "vi", "ui_language": "vi"}))
        self.assertFalse(response["result"]["isError"], response)
        self.assertEqual(tomllib.loads(self.config.read_text())["foundry"]["ui_language"], "vi")

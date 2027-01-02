"""End-to-end tests for Safe Project Switching (409 guard, stop_and_switch, spawn_separate) and MCP mode."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import tempfile
import threading
import time
import unittest
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import (
    init_workspace,
    list_runs,
    prepare_separate_box,
    resolve_archived_run,
)
from scripts.mcp_fixture import remote_mcp_target


def _workspace_fingerprint(root: pathlib.Path) -> dict[str, str]:
    snap: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if ".git/" in rel or rel == ".git":
            continue
        if path.is_file() and not path.is_symlink():
            snap[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return snap


def _http_json(
    url: str,
    payload: dict | None = None,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict]:
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, headers=req_headers, method="GET" if payload is None else "POST")
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        return exc.code, json.loads(raw)


class TestSafeProjectSwitch(unittest.TestCase):
    def _start_server(self, **kwargs):
        server = create_hud_server(host="127.0.0.1", port=0, **kwargs)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def _transition_fixture(self):
        tmp = tempfile.TemporaryDirectory(prefix="foundry-transition-")
        self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name)
        ws, runs, ops = root / "work", root / "runs", root / "ops"
        init_workspace(ws, runs, root / "ars", run_title="Original")
        (ws / "original.txt").write_bytes(b"unsaved")
        server = self._start_server(backend="local", workspace_dir=ws, runs_archive_dir=runs,
                                    arsenal_dir=root / "ars", ops_room_dir=ops, builders=[], judges=[])
        url = f"http://127.0.0.1:{server.server_port}/api/"
        epoch = _http_json(url + "live")[1]["project_epoch"]
        return ws, runs, ops, url, epoch

    def test_failed_upload_never_exposes_half_initialized_workspace(self):
        ws, runs, ops, url, epoch = self._transition_fixture()
        before = _workspace_fingerprint(ws)
        for name, expected in (("inbox", 500), ("outbox", 500), ("BOARD.md/child", 400), ("PROJECT_BRAIN.md/child", 500)):
            with self.subTest(name=name):
                status, response = _http_json(url + "new-project-upload", {
                    "project_epoch": epoch, "title": "Invalid", "files": [
                        {"path": name, "b64": "YQ=="}, {"path": "other.txt", "b64": "Yg=="}]})
                self.assertEqual(status, expected, response)
                self.assertFalse(response.get("ok"), response)
                self.assertEqual(_workspace_fingerprint(ws), before)
                self.assertEqual(list(runs.iterdir()), [])
                self.assertEqual(_http_json(url + "live")[1]["project_epoch"], epoch)
                self.assertFalse(list(ws.parent.glob(".foundry-*")))
        status, result = _http_json(url + "inject", {"message": "still original", "project_epoch": epoch})
        self.assertEqual(status, 200, result)
        self.assertIn("still original", (ws / "BOARD.md").read_text(encoding="utf-8"))

    def test_failed_commit_preserves_workspace_for_local_upload_and_blank(self):
        from unittest.mock import patch
        ws, runs, ops, url, epoch = self._transition_fixture()
        src = ws.parent / "incoming"
        src.mkdir()
        (src / "new.txt").write_bytes(b"new")
        before = _workspace_fingerprint(ws)
        for payload in ({"source": str(src)}, {"files": [{"path": "new.txt", "b64": "YQ=="}]}, {}):
            with self.subTest(payload=payload), patch("darkbox_foundry.workspace._commit_workspace",
                                                     side_effect=ValueError("Git commit failed")) as commit:
                code, body = _http_json(url + "new-project", dict(payload, title="Incoming", project_epoch=epoch))
                commit.assert_called_once()
                self.assertEqual(code, 400, body)
                self.assertEqual(_workspace_fingerprint(ws), before)
                self.assertEqual(list(runs.iterdir()), [])
                self.assertEqual(_http_json(url + "live")[1]["project_epoch"], epoch)
                self.assertFalse(list(ws.parent.glob(".foundry-*")))

    def test_failed_activation_restores_original_and_keeps_saved_target(self):
        from unittest.mock import patch
        ws, runs, ops, url, epoch = self._transition_fixture()
        target = runs / "Saved"
        target.mkdir()
        (target / "saved.txt").write_bytes(b"saved")
        before = _workspace_fingerprint(ws)
        rename = os.rename

        def fail_publish(src, dst, *args, **kwargs):
            if pathlib.Path(src) == target and pathlib.Path(dst) == ws:
                raise PermissionError("busy")
            return rename(src, dst, *args, **kwargs)

        with patch("os.rename", fail_publish):
            code, result = _http_json(url + "switch", {"run_name": "Saved", "project_epoch": epoch})
        self.assertEqual(code, 500, result)
        self.assertEqual(_workspace_fingerprint(ws), before)
        self.assertEqual(list(runs.iterdir()), [target])
        self.assertEqual((target / "saved.txt").read_bytes(), b"saved")
        self.assertEqual(_http_json(url + "live")[1]["project_epoch"], epoch)

    def test_error_after_activation_still_invalidates_old_tab(self):
        ws, runs, ops, url, epoch = self._transition_fixture()
        (ops / "project_verify_cmd.json").mkdir(parents=True)
        status, result = _http_json(url + "new-project", {"title": "Replacement", "project_epoch": epoch})
        self.assertEqual(status, 500, result)
        self.assertIn("Replacement", (ws / "BOARD.md").read_text(encoding="utf-8"))
        self.assertNotEqual(_http_json(url + "live")[1]["project_epoch"], epoch)
        status, result = _http_json(url + "inject", {"message": "stale note", "project_epoch": epoch})
        self.assertEqual((status, result.get("error")), (409, "PROJECT_CHANGED"))
        self.assertNotIn("stale note", (ws / "BOARD.md").read_text(encoding="utf-8"))
        self.assertEqual(next(runs.glob("*/original.txt")).read_bytes(), b"unsaved")

    def test_workspace_helpers_title_validation_and_separate_box_clone(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-ws-helper-") as td:
            root = pathlib.Path(td)
            ws = root / "workspace"
            arc = root / "runs"
            ars = root / "arsenal"
            ops = root / "ops"
            init_workspace(ws, arc, ars, run_title="Alpha Service", agent_count=2)
            (ws / "alpha.txt").write_text("alpha-v1\n", encoding="utf-8")
            init_res = init_workspace(
                ws, arc, ars, new_run=True, archive_label="alpha", run_title="Beta Service", agent_count=2
            )
            (ws / "beta.txt").write_text("beta-v1\n", encoding="utf-8")
            archived_name = pathlib.Path(init_res["archived_to"]).name

            saved_verdict_dir = ops / "project_verdicts" / archived_name
            saved_verdict_dir.mkdir(parents=True)
            (saved_verdict_dir / "verdict_001.json").write_text(
                json.dumps({"final_pass": True, "final_score": 91.5}), encoding="utf-8"
            )

            runs = list_runs(ws, arc, ars)
            self.assertEqual(len(runs["archived_runs"]), 1)
            self.assertEqual(runs["archived_runs"][0]["name"], archived_name)
            self.assertEqual(runs["archived_runs"][0]["title"], "Alpha Service")

            self.assertIsNone(resolve_archived_run(arc, ""))
            self.assertIsNone(resolve_archived_run(arc, "."))
            self.assertIsNone(resolve_archived_run(arc, "../workspace"))
            self.assertIsNone(resolve_archived_run(arc, "a/b"))
            self.assertEqual(resolve_archived_run(arc, archived_name), (arc / archived_name).resolve())

            before = _workspace_fingerprint(ws)
            box = prepare_separate_box(arc, archived_name, verdicts_archive_dir=ops / "project_verdicts")
            self.assertTrue(box["ok"])
            self.assertEqual(box["title"], "Alpha Service")
            self.assertEqual(_workspace_fingerprint(ws), before)
            box_ws = pathlib.Path(box["workspace_dir"])
            box_ops = pathlib.Path(box["ops_room_dir"])
            self.assertTrue((box_ws / "alpha.txt").is_file())
            self.assertFalse((box_ws / "beta.txt").exists())
            self.assertTrue((box_ops / "verdicts" / "verdict_001.json").is_file())
            # Archived original remains intact
            self.assertTrue((arc / archived_name / "alpha.txt").is_file())

    def test_running_switch_without_mode_returns_409_and_protects_workspace(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-sw-guard-") as td:
            opts = prepare_demo(pathlib.Path(td))
            ws = pathlib.Path(opts["workspace_dir"])
            running_ev = threading.Event()
            running_ev.set()
            srv = self._start_server(external_running=running_ev, **opts)
            base = f"http://127.0.0.1:{srv.server_port}"

            before = _workspace_fingerprint(ws)
            epoch = _http_json(f"{base}/api/live")[1]["project_epoch"]
            for endpoint in ("/api/switch", "/api/switch-run"):
                code, body = _http_json(f"{base}{endpoint}", {"run_name": "Status_page", "project_epoch": epoch})
                self.assertEqual(code, 409, body)
                self.assertFalse(body["ok"])
                self.assertTrue(body["running"])
                self.assertEqual(body["error"], "ACTIVE_RUN_IN_PROGRESS")
                self.assertEqual(body["choices"], ["stop_and_switch", "spawn_separate"])

            # Invalid mode and missing run_name return 400
            code_bad_mode, body_bad_mode = _http_json(
                f"{base}/api/switch", {"run_name": "Status_page", "mode": "force_delete"}
            )
            self.assertEqual(code_bad_mode, 400)
            self.assertEqual(body_bad_mode["error"], "invalid_switch_mode")

            code_missing, _ = _http_json(f"{base}/api/switch", {})
            self.assertEqual(code_missing, 400)

            # Stop timeout when external runner does not exit fails safe without mutating workspace
            code_to, body_to = _http_json(
                f"{base}/api/switch",
                {"run_name": "Status_page", "project_epoch": epoch, "mode": "stop_and_switch", "stop_timeout_sec": 0.2},
            )
            self.assertEqual(code_to, 409)
            self.assertTrue(body_to["running"])
            self.assertTrue(body_to["stop_requested"])
            self.assertEqual(body_to["error"], "ACTIVE_RUN_STOP_TIMEOUT")
            self.assertEqual(_workspace_fingerprint(ws), before)

    def test_stop_and_switch_stops_live_background_run_cleanly_and_restores_target(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-stop-switch-") as td:
            root = pathlib.Path(td)
            ws = root / "workspace"
            arc = root / "runs"
            ars = root / "arsenal"
            ops = root / "ops"
            init_workspace(ws, arc, ars, run_title="Archived Target", agent_count=2)
            (ws / "target_marker.txt").write_text("target-ok\n", encoding="utf-8")
            init_res = init_workspace(
                ws, arc, ars, new_run=True, archive_label="archived_target", run_title="Active Build", agent_count=2
            )
            archived_name = pathlib.Path(init_res["archived_to"]).name
            (ws / "active_base.txt").write_text("active-v1\n", encoding="utf-8")

            entered = threading.Event()
            release = threading.Event()
            calls: list[str] = []

            def blocking_executor(spec, prompt, cwd, **kwargs):
                calls.append(spec.id)
                (pathlib.Path(cwd) / "in_flight.txt").write_text("saved-before-switch\n", encoding="utf-8")
                entered.set()
                release.wait(timeout=10.0)
                return ExecResult(True, 0, f"{spec.id} finished round safely", "", 0.05, False, [])

            srv = self._start_server(
                backend="local",
                workspace_dir=ws,
                runs_archive_dir=arc,
                arsenal_dir=ars,
                ops_room_dir=ops,
                builders=[
                    AgentSpec("Agent-A", "codex", str(root / "p1")),
                    AgentSpec("Agent-B", "claude", str(root / "p2")),
                ],
                executor=blocking_executor,
            )
            base = f"http://127.0.0.1:{srv.server_port}"

            epoch = _http_json(f"{base}/api/live")[1]["project_epoch"]
            code, started = _http_json(
                f"{base}/api/inject",
                {"project_epoch": epoch,
                 "message": "Run 3 rounds", "auto_run": True, "extra_rounds": 3},
            )
            self.assertEqual(code, 200)
            self.assertTrue(started["engine_started"])
            self.assertTrue(entered.wait(timeout=5.0), "Background builder never started")

            # While active, switch without mode MUST fail with 409
            code_409, body_409 = _http_json(f"{base}/api/switch", {"run_name": archived_name, "project_epoch": epoch})
            self.assertEqual(code_409, 409)
            self.assertEqual(body_409["error"], "ACTIVE_RUN_IN_PROGRESS")

            # Trigger stop_and_switch concurrently, then release the in-flight turn
            result_holder: dict = {}

            def _do_stop_and_switch():
                result_holder["res"] = _http_json(
                    f"{base}/api/switch",
                    {"run_name": archived_name, "project_epoch": epoch, "mode": "stop_and_switch", "stop_timeout_sec": 10.0},
                )

            sw_thread = threading.Thread(target=_do_stop_and_switch)
            sw_thread.start()
            # Wait until PAUSE_FOUNDRY signal is written by stop_and_switch
            deadline = time.monotonic() + 5.0
            while not (ops / "PAUSE_FOUNDRY").exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue((ops / "PAUSE_FOUNDRY").exists(), "stop_and_switch must write PAUSE_FOUNDRY")
            release.set()
            sw_thread.join(timeout=10.0)
            self.assertFalse(sw_thread.is_alive())

            sw_code, sw_body = result_holder["res"]
            self.assertEqual(sw_code, 200, sw_body)
            self.assertTrue(sw_body["ok"])
            self.assertEqual(sw_body["mode"], "stop_and_switch")
            self.assertTrue(sw_body["stopped_active_run"])
            self.assertEqual(sw_body["activated"], archived_name)
            # Target workspace restored cleanly, pause cleared, and active work preserved in archive!
            self.assertTrue((ws / "target_marker.txt").is_file())
            self.assertFalse((ws / "active_base.txt").exists())
            self.assertFalse((ops / "PAUSE_FOUNDRY").exists())
            archived_prev = pathlib.Path(sw_body["previous_saved_to"])
            self.assertTrue((archived_prev / "active_base.txt").is_file())
            self.assertTrue((archived_prev / "in_flight.txt").is_file())
            # Never entered round 2 (at most 2 builder invocations from round 1)
            self.assertLessEqual(len(calls), 2)

    def test_spawn_separate_launches_independent_live_server_without_touching_active_workspace(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-spawn-sep-") as td:
            opts = prepare_demo(pathlib.Path(td))
            ws = pathlib.Path(opts["workspace_dir"])
            running_ev = threading.Event()
            running_ev.set()
            srv = self._start_server(external_running=running_ev, **opts)
            parent_port = srv.server_port
            base = f"http://127.0.0.1:{parent_port}"

            before_ws = _workspace_fingerprint(ws)
            code, spawned = _http_json(
                f"{base}/api/switch",
                {"run_name": "Status_page", "mode": "spawn_separate", "project_epoch": _http_json(f"{base}/api/live")[1]["project_epoch"]},
            )
            self.assertEqual(code, 200, spawned)
            self.assertTrue(spawned["ok"])
            self.assertEqual(spawned["mode"], "spawn_separate")
            self.assertEqual(spawned["run_name"], "Status_page")
            self.assertIsInstance(spawned["port"], int)
            self.assertNotEqual(spawned["port"], parent_port)
            self.assertEqual(spawned["url"], f"http://127.0.0.1:{spawned['port']}")
            self.assertNotEqual(spawned["pid"], os.getpid(), "Demo separate box must run in an independent OS process")
            sep_ws = pathlib.Path(spawned["workspace"])
            self.assertTrue(sep_ws.is_dir())
            self.assertNotEqual(sep_ws.resolve(), ws.resolve())
            self.assertFalse(sep_ws.resolve().is_relative_to(ws.resolve()))

            # Live HTTP 200 check on independent second port
            with urlopen(f"{spawned['url']}/", timeout=10) as html_resp:
                self.assertEqual(html_resp.status, 200)
                self.assertIn("DarkBox Foundry", html_resp.read().decode("utf-8"))

            sep_code, sep_live = _http_json(f"{spawned['url']}/api/live")
            self.assertEqual(sep_code, 200)
            self.assertTrue(sep_live["ok"])
            self.assertFalse(sep_live["running"])
            self.assertIn("index.html", sep_live["files"])
            self.assertNotIn("pulse.py", sep_live["files"])

            # Mutating the separate box NEVER touches a single byte of the primary active workspace
            inj_code, inj_res = _http_json(
                f"{spawned['url']}/api/inject",
                {"project_epoch": sep_live["project_epoch"], "message": "Note strictly inside separate box", "auto_run": False},
            )
            self.assertEqual(inj_code, 200)
            self.assertTrue(inj_res["ok"])
            self.assertIn("Note strictly inside separate box", (sep_ws / "BOARD.md").read_text(encoding="utf-8"))
            self.assertNotIn("Note strictly inside separate box", (ws / "BOARD.md").read_text(encoding="utf-8"))
            self.assertEqual(_workspace_fingerprint(ws), before_ws)

            # Parent /api/live reports the running separate box
            _, parent_live = _http_json(f"{base}/api/live")
            self.assertTrue(parent_live["running"])
            self.assertEqual(len(parent_live["separate_boxes"]), 1)
            self.assertEqual(parent_live["separate_boxes"][0]["port"], spawned["port"])

            # Explicit stop cleanly closes the separate box process & port
            stop_code, stop_res = _http_json(f"{base}/api/separate-boxes/stop", {"port": spawned["port"]})
            self.assertEqual(stop_code, 200)
            self.assertTrue(stop_res["ok"])
            self.assertEqual(stop_res["separate_boxes"], [])
            with self.assertRaises((URLError, OSError)):
                urlopen(f"{spawned['url']}/api/live", timeout=2)

    def test_parent_shutdown_terminates_spawned_separate_box_and_non_loopback_child_stays_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-sep-cleanup-") as td:
            opts = prepare_demo(pathlib.Path(td))
            srv = create_hud_server(host="0.0.0.0", port=0, **opts)
            th = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
            th.start()
            sep_url = ""
            try:
                base = f"http://127.0.0.1:{srv.server_port}"
                code, spawned = _http_json(
                    f"{base}/api/switch",
                    {"run_name": "Status_page", "mode": "spawn_separate", "project_epoch": _http_json(f"{base}/api/live")[1]["project_epoch"]},
                )
                self.assertEqual(code, 200, spawned)
                sep_url = spawned["url"]
                # Off-box clients of the child still fail closed. Loopback stays open.
                peer, headers = remote_mcp_target()
                remote = f"http://{peer}:{urlsplit(sep_url).port}/mcp"
                mcp_code, _ = _http_json(
                    remote, {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {}}, headers=headers,
                )
                self.assertEqual(mcp_code, 401)
                local_code, local_body = _http_json(
                    f"{sep_url}/mcp",
                    {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {}},
                )
                self.assertEqual(local_code, 200, local_body)
                self.assertEqual(local_body.get("result"), {})
            finally:
                srv.shutdown()
                srv.server_close()
                th.join(timeout=5.0)

            self.assertTrue(sep_url)
            with self.assertRaises((URLError, OSError)):
                urlopen(f"{sep_url}/api/live", timeout=2)

    def test_mcp_darkbox_projects_exposes_mode_and_supports_spawn_separate(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-mcp-switch-") as td:
            opts = prepare_demo(pathlib.Path(td))
            ws = pathlib.Path(opts["workspace_dir"])
            running_ev = threading.Event()
            running_ev.set()
            srv = self._start_server(external_running=running_ev, **opts)
            base = f"http://127.0.0.1:{srv.server_port}"

            # 1. Verify schema exposes mode enum
            _, listed = _http_json(
                f"{base}/mcp",
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            proj_tool = next(t for t in listed["result"]["tools"] if t["name"] == "darkbox_projects")
            mode_prop = proj_tool["inputSchema"]["properties"]["mode"]
            self.assertEqual(mode_prop["enum"], ["stop_and_switch", "spawn_separate"])

            # 2. Switch without mode while running returns clean MCP error naming ACTIVE_RUN_IN_PROGRESS
            _, err_resp = _http_json(
                f"{base}/mcp",
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "darkbox_projects",
                        "arguments": {"action": "switch", "run_name": "Status_page"},
                    },
                },
            )
            self.assertTrue(err_resp["result"]["isError"])
            err_text = err_resp["result"]["content"][0]["text"]
            self.assertIn("ACTIVE_RUN_IN_PROGRESS", err_text)
            self.assertIn("spawn_separate", err_text)

            # 3. Switch with mode="spawn_separate" while running succeeds and exposes live separate box
            before_ws = _workspace_fingerprint(ws)
            _, sep_resp = _http_json(
                f"{base}/mcp",
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "darkbox_projects",
                        "arguments": {
                            "action": "switch",
                            "run_name": "Status_page",
                            "mode": "spawn_separate",
                        },
                    },
                },
            )
            self.assertFalse(sep_resp["result"]["isError"], sep_resp)
            sep_data = json.loads(sep_resp["result"]["content"][0]["text"])
            self.assertEqual(sep_data["mode"], "spawn_separate")
            self.assertTrue(sep_data["url"].startswith("http://127.0.0.1:"))
            self.assertEqual(_workspace_fingerprint(ws), before_ws)

            sep_code, sep_live = _http_json(f"{sep_data['url']}/api/live")
            self.assertEqual(sep_code, 200)
            self.assertIn("index.html", sep_live["files"])

            # 4. darkbox_status exposes separate_boxes
            _, st_resp = _http_json(
                f"{base}/mcp",
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "darkbox_status", "arguments": {}},
                },
            )
            self.assertFalse(st_resp["result"]["isError"])
            st_data = json.loads(st_resp["result"]["content"][0]["text"])
            self.assertEqual(len(st_data["separate_boxes"]), 1)
            self.assertEqual(st_data["separate_boxes"][0]["port"], sep_data["port"])

            # 5. Once idle, mode="stop_and_switch" switches cleanly via MCP
            running_ev.clear()
            _, sw_resp = _http_json(
                f"{base}/mcp",
                {
                    "jsonrpc": "2.0",
                    "id": 5,
                    "method": "tools/call",
                    "params": {
                        "name": "darkbox_projects",
                        "arguments": {
                            "action": "switch",
                            "run_name": "Status_page",
                            "mode": "stop_and_switch",
                        },
                    },
                },
            )
            self.assertFalse(sw_resp["result"]["isError"], sw_resp)
            sw_data = json.loads(sw_resp["result"]["content"][0]["text"])
            self.assertEqual(sw_data["activated"], "Status_page")
            self.assertEqual(sw_data["mode"], "stop_and_switch")
            self.assertTrue((ws / "index.html").is_file())


if __name__ == "__main__":
    unittest.main()

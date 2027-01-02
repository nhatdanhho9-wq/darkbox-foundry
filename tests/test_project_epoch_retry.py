"""Exercise saved-project confirmations and cooperative stop retries over real HTTP."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.web import create_hud_server


class ProjectEpochRetry(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        opts = prepare_demo(Path(tmp.name))
        self.pause = opts["ops_room_dir"] / "PAUSE_FOUNDRY"
        self.ws = opts["workspace_dir"]
        self.runs = opts["runs_archive_dir"]
        self.running = threading.Event()
        server = create_hud_server(host="127.0.0.1", port=0, external_running=self.running, **opts)
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.server = server
        self.base = f"http://127.0.0.1:{server.server_port}/api/"
        self.epoch = self.live()["project_epoch"]
        self.confirm = dict(project_epoch=self.epoch, run_name="Status_page", mode="stop_and_switch",
                            stop_timeout_sec=0.2)

    def request(self, path, body=None):
        try:
            with urlopen(self.base + path, None if body is None else json.dumps(body).encode(), timeout=10) as r:
                return r.status, json.load(r)
        except HTTPError as error:
            return error.code, json.load(error)

    def live(self):
        code, state = self.request("live")
        self.assertEqual(code, 200)
        return state

    @unittest.skipUnless(os.name == "posix", "POSIX links")
    def test_linked_board_never_feeds_live_or_receives_operator_writes(self):
        board = self.ws / "BOARD.md"
        outside = self.ws.parent / "outside"
        outside.write_text("outside sentinel")
        for kind in ("symlink", "hardlink", "dangling"):
            with self.subTest(kind=kind):
                board.unlink()
                if kind == "hardlink":
                    board.hardlink_to(outside)
                else:
                    board.symlink_to(outside if kind == "symlink" else self.ws.parent / "missing")
                self.assertNotIn("outside sentinel", json.dumps(self.live()))
                status, result = self.request("inject", dict(project_epoch=self.epoch, message="note"))
                self.assertEqual(status, 409)
                self.assertFalse(result["ok"])
                self.assertEqual(outside.read_text(), "outside sentinel")
                self.assertFalse((self.ws.parent / "missing").exists())

    def test_live_does_not_walk_ignored_trees_while_holding_switch_lock(self):
        hidden = [self.ws / ".git", self.ws / "sub" / "node_modules", self.ws / ".cache"]
        for path in hidden:
            path.mkdir(parents=True, exist_ok=True)
            (path / "hidden.txt").write_text("ignored")
        with patch("os.scandir", wraps=os.scandir) as scan:
            snapshot = self.live()
        visited = {Path(c.args[0]) for c in scan.call_args_list if not isinstance(c.args[0], int)}
        self.assertIn(self.ws, visited)
        self.assertFalse(set(hidden) & visited)
        self.assertEqual(snapshot["project_epoch"], self.epoch)
        self.assertIn("pulse.py", snapshot["files"])
        self.assertIn("pulse.png", snapshot["screenshots"])

    def test_live_and_file_routes_exclude_private_paths_and_link_aliases(self):
        folder = self.ws / "notes"
        folder.mkdir()
        (folder / "release.KEY").write_text("local data")
        (folder / "cert.pem").write_text("local data")
        (folder / "public.txt").write_text("public")
        (self.ws / "alias.txt").symlink_to(folder / "public.txt")
        (self.ws / "alias").symlink_to(folder, target_is_directory=True)
        (self.ws / "alias.png").symlink_to(self.ws / "pulse.png")
        snapshot = self.live()
        self.assertEqual(self.request("file?path=notes/public.txt")[1]["content"], "public")
        for rel in ("notes/release.KEY", "notes/cert.pem", "alias.txt", "alias/public.txt"):
            with self.subTest(rel=rel):
                self.assertNotIn(rel, snapshot["files"])
                self.assertEqual(self.request("file?path=" + rel)[0], 404)
        self.assertNotIn("alias.png", snapshot["screenshots"])
        with self.assertRaises(HTTPError) as rejected:
            with urlopen(self.base + "img?path=alias.png", timeout=5):
                self.fail("image alias accepted")
        self.assertEqual(rejected.exception.code, 404)

    def test_malformed_checkpoint_cannot_launch_or_disconnect_resume(self):
        checkpoint = self.pause.with_name("pause_checkpoint.json")
        for raw in ("null", "[]", "{", '{"next_stage":"layer1_council","builders":[{}]}', " " * 1_100_000):
            self.pause.write_text("paused_from_hud\n")
            checkpoint.write_text(raw)
            code, body = self.request("toggle-pause", dict(project_epoch=self.epoch, paused=False))
            self.assertEqual((code, body["paused"], body["judge_started"]), (200, False, False))
            self.assertFalse(checkpoint.exists())

    def test_resume_during_worker_teardown_consumes_checkpoint_once(self):
        from darkbox_foundry.sandbox import _write_pause_checkpoint
        self.running.set()
        self.pause.write_text("paused_from_hud\n")
        _write_pause_checkpoint(self.pause.parent, "layer1_council", 1, 0,
                                [{"agent": "Alpha", "ok": False, "rc": 42}])
        self.assertEqual(self.live()["resume_stage"], "layer1_council")
        with patch("darkbox_foundry.sandbox.run_hybrid_judge", return_value={
            "layer1": {"checks": {}, "builders": [{"agent": "Alpha", "ok": False, "rc": 42}]}, "layer2": {"skipped": True, "reason": "layer1_failed"}, "final_score": 0, "final_pass": False,
        }) as judge:
            for _ in range(2):
                code, result = self.request("toggle-pause", dict(project_epoch=self.epoch, paused=False))
                self.assertEqual((code, result["paused"]), (200, False))
            judge.assert_not_called()
            self.running.clear()
            deadline = time.monotonic() + 5
            while (not judge.called or self.live()["running"]) and time.monotonic() < deadline:
                time.sleep(.04)
            judge.assert_called_once()
            self.assertEqual(judge.call_args.kwargs["builder_results"][0]["rc"], 42)
            self.assertFalse(self.pause.with_name("pause_checkpoint.json").exists())

    def test_bad_epochs_fail_before_archive_lookup_or_pause(self):
        self.running.set()
        for route in ("switch", "switch-run"):
            for fields in ({}, *({"project_epoch": value} for value in
                                (None, False, str(self.epoch), float(self.epoch), self.epoch - 1))):
                with self.subTest(route=route, fields=fields):
                    code, res = self.request(route, dict(run_name="unknown", mode="stop_and_switch", **fields))
                    self.assertEqual((code, res.get("error")), (409, "PROJECT_CHANGED"))
        self.assertFalse(self.pause.exists())

    def test_run_controls_reject_bad_epochs_before_busy_or_validation_checks(self):
        self.running.set()
        for route in ("start", "judge", "toggle-pause"):
            for fields in ({}, *({"project_epoch": value} for value in
                                (None, True, str(self.epoch), float(self.epoch), self.epoch - 1))):
                with self.subTest(route=route, fields=fields):
                    code, result = self.request(route, dict(fields, mode="invalid"))
                    self.assertEqual((code, result.get("error")), (409, "PROJECT_CHANGED"))
                    self.assertFalse(self.pause.exists())

    def test_run_controls_reject_old_tab_after_switch(self):
        self.assertEqual(self.request("switch", self.confirm)[0], 200)
        before = self.live()
        self.assertNotEqual(before["project_epoch"], self.epoch)
        self.pause.write_text("manual\n")
        for route in ("toggle-pause", "start", "judge"):
            with self.subTest(route=route):
                code, result = self.request(route, dict(project_epoch=self.epoch, extra_rounds=1))
                if code == 200:
                    deadline = time.monotonic() + 15
                    while self.live()["running"] and time.monotonic() < deadline:
                        time.sleep(.05)
                self.assertEqual((code, result.get("error")), (409, "PROJECT_CHANGED"))
                self.assertEqual(self.pause.read_text(), "manual\n")
                after = self.live()
                for key in ("board_md", "running", "project_epoch", "latest_verdict"):
                    self.assertEqual(after[key], before[key])
        code, result = self.request("toggle-pause", {"project_epoch": before["project_epoch"]})
        self.assertEqual((code, result["paused"]), (200, False))

    def test_mcp_run_controls_bind_to_the_live_snapshot(self):
        api = self.server.mcp.api

        def switch_after_read(route, payload=None):
            data = api(route, payload)
            if route == "live":
                api("new-project", dict(title="Other tab", project_epoch=data["project_epoch"]))
            return data

        with patch.object(self.server.mcp, "api", switch_after_read):
            for action in ("pause", "start", "judge", "resume"):
                with self.subTest(action=action):
                    if action == "resume":
                        self.pause.write_text("manual\n")
                    with self.assertRaisesRegex(ValueError, "PROJECT_CHANGED"):
                        self.server.mcp.call("darkbox_run_control", dict(action=action))
                    self.assertEqual(self.pause.exists(), action == "resume")
                    self.assertFalse(self.live()["running"])
                    self.assertNotIn("Start requested", self.live()["board_md"])

    def test_concurrent_pause_or_resume_does_not_reverse_operator_intent(self):
        api = self.server.mcp.api

        def operator_acts_first(route, payload=None):
            data = api(route, payload)
            if route == "live":
                api("toggle-pause", {"project_epoch": self.epoch})
            return data

        for action in ("pause", "resume"):
            with patch.object(self.server.mcp, "api", operator_acts_first):
                result = self.server.mcp.call("darkbox_run_control", {"action": action})
            self.assertEqual(result["paused"], action == "pause")
            self.assertEqual(self.pause.exists(), action == "pause")

    def test_pause_target_must_be_boolean_and_repeated_pause_preserves_signal(self):
        self.pause.write_text("manual\n")
        for value in (0, 1, "false", None):
            code, result = self.request("toggle-pause", dict(project_epoch=self.epoch, paused=value))
            self.assertEqual((code, result["error"]), (400, "invalid_pause_state"))
        self.assertEqual(self.request("toggle-pause", dict(project_epoch=self.epoch, paused=True))[0], 200)
        self.assertEqual(self.pause.read_text(), "manual\n")

    def test_mcp_pause_noop_still_checks_epoch_after_another_tab_switches(self):
        # Even an idempotent pause must check the epoch under the worker lock.
        self.assertEqual(self.request("toggle-pause", {"project_epoch": self.epoch})[0], 200)
        self.assertTrue(self.pause.is_file())
        same = self.server.mcp.call("darkbox_run_control", {"action": "pause"})
        self.assertTrue(same["paused"])
        self.assertEqual(self.pause.read_text(), "paused_from_hud\n")
        api = self.server.mcp.api

        def switch_after_read(route, payload=None):
            data = api(route, payload)
            if route == "live":
                api("new-project", dict(title="Other tab", project_epoch=data["project_epoch"]))
            return data

        with patch.object(self.server.mcp, "api", switch_after_read):
            with self.assertRaisesRegex(ValueError, "PROJECT_CHANGED"):
                self.server.mcp.call("darkbox_run_control", {"action": "pause"})
        self.assertIn("Other tab", self.live()["board_md"])
        self.assertEqual(self.pause.read_text(), "paused_from_hud\n")

        # A resume while the current project is not paused is the other no-op.
        # Another tab switching during that read must not report success.
        current = self.live()["project_epoch"]
        self.assertEqual(self.request("toggle-pause", {"project_epoch": current})[0], 200)
        self.assertFalse(self.pause.exists())
        clear = self.server.mcp.call("darkbox_run_control", {"action": "resume"})
        self.assertFalse(clear["paused"])

        def switch_after_clear(route, payload=None):
            data = api(route, payload)
            if route == "live":
                api("new-project", dict(title="Later tab", project_epoch=data["project_epoch"]))
            return data

        with patch.object(self.server.mcp, "api", switch_after_clear):
            with self.assertRaisesRegex(ValueError, "PROJECT_CHANGED"):
                self.server.mcp.call("darkbox_run_control", {"action": "resume"})
        self.assertIn("Later tab", self.live()["board_md"])
        self.assertFalse(self.pause.exists())

    def test_old_confirmation_cannot_stop_archive_or_clone_after_other_tab_changes_project(self):
        code, result = self.request("new-project", dict(title="Tab B", project_epoch=self.epoch))
        self.assertEqual(code, 200, result)
        before = self.live()
        self.assertNotEqual(self.epoch, before["project_epoch"])
        for route, mode, active in (("switch", "stop_and_switch", True),
                                    ("switch-run", "spawn_separate", True),
                                    ("switch-run", "stop_and_switch", False)):
            with self.subTest(route=route, mode=mode, active=active):
                if active:
                    self.running.set()
                else:
                    self.running.clear()
                status, body = self.request(route, dict(self.confirm, mode=mode))
                self.assertEqual((status, body.get("error")), (409, "PROJECT_CHANGED"))
                self.assertFalse(self.pause.exists())
                after = self.live()
                for key in ("project_epoch", "runs", "board_md", "separate_boxes"):
                    self.assertEqual(after[key], before[key])

    def test_old_new_project_form_cannot_archive_the_winning_tab(self):
        self.assertEqual(self.request("new-project", dict(title="Winner", project_epoch=self.epoch))[0], 200)
        before = self.live()
        for route, fields in (("new-project", {}), ("new-project", {"source": "incoming"}),
                              ("new-project-upload", {"zip_b64": "invalid"}),
                              ("new-project-upload", {"files": [{"path": "a.txt", "b64": "YQ=="}]})):
            with self.subTest(route=route, fields=fields):
                payload = dict(title="Incoming", project_epoch=self.epoch, **fields)
                status, result = self.request(route, payload)
                self.assertEqual((status, result.get("error")), (409, "PROJECT_CHANGED"))
                after = self.live()
                for key in ("project_epoch", "board_md", "runs"):
                    self.assertEqual(after[key], before[key])

    def test_mcp_switch_uses_epoch_from_its_archive_listing(self):
        api = self.server.mcp.api

        def change_after_listing(route, payload=None):
            data = api(route, payload)
            if route == "live":
                api("new-project", dict(title="Other tab", project_epoch=data["project_epoch"]))
            return data

        with patch.object(self.server.mcp, "api", change_after_listing):
            with self.assertRaisesRegex(ValueError, "PROJECT_CHANGED"):
                self.server.mcp.call("darkbox_projects", dict(action="switch", run_name="Status_page"))
        self.assertIn("Other tab", self.live()["board_md"])
        self.assertTrue((self.runs / "Status_page" / "index.html").exists())

    def test_separate_box_startup_does_not_block_parent_after_copy(self):
        copied, release = threading.Event(), threading.Event()
        spawn = self.server.separate_boxes.spawn

        def wait_before_spawn(**kwargs):
            copied.set()
            self.assertTrue(release.wait(8))
            return spawn(**kwargs)

        with ThreadPoolExecutor(2) as pool, patch.object(self.server.separate_boxes, "spawn", wait_before_spawn):
            pending = pool.submit(self.request, "switch", dict(self.confirm, mode="spawn_separate"))
            try:
                self.assertTrue(copied.wait(5))
                self.assertEqual(pool.submit(self.live).result(timeout=3)["project_epoch"], self.epoch)
            finally:
                release.set()
            status, result = pending.result(timeout=8)
        self.assertEqual(status, 200, result)
        self.assertTrue(result["isolated"])
        self.assertFalse(self.pause.exists())

    def test_recheck_after_wait_if_another_tab_wins(self):
        self.running.set()
        waiting, release = threading.Event(), threading.Event()

        def wait_for_peer(_seconds):
            waiting.set()
            self.assertTrue(release.wait(5))

        # Hold only the external runner's polling delay. Both transitions use the real server.
        with ThreadPoolExecutor(1) as pool, patch("darkbox_foundry.web.time", wraps=time) as clock:
            clock.sleep.side_effect = wait_for_peer
            first = pool.submit(self.request, "switch", dict(self.confirm, stop_timeout_sec=8))
            try:
                self.assertTrue(waiting.wait(5))
                self.assertTrue(self.pause.exists())
                self.running.clear()
                status, peer = self.request("new-project", dict(project_epoch=self.epoch, title="Winner"))
                self.assertEqual(status, 200, peer)
            finally:
                release.set()
            code, body = first.result(timeout=5)
        self.assertEqual((code, body.get("error")), (409, "PROJECT_CHANGED"))
        self.assertIn("Winner", self.live()["board_md"])
        self.assertTrue((self.runs / "Status_page" / "index.html").exists())
        self.assertFalse(self.pause.exists())

    def timeout(self):
        self.running.set()
        code, body = self.request("switch", self.confirm)
        self.assertEqual((code, body["error"]), (409, "ACTIVE_RUN_STOP_TIMEOUT"))
        self.assertTrue(body["stop_requested"])
        self.assertTrue(self.pause.exists())
        self.assertEqual(self.live()["project_epoch"], self.epoch)
        self.assertTrue((self.ws / "pulse.py").exists())
        self.running.clear()

    def retry(self):
        code, body = self.request("switch-run", self.confirm)
        self.assertEqual(code, 200, body)
        self.assertTrue((self.ws / "index.html").exists())
        self.assertTrue((Path(body["previous_saved_to"]) / "pulse.py").exists())
        self.assertNotEqual(self.live()["project_epoch"], self.epoch)

    def test_timeout_then_retry_clears_only_switch_pause(self):
        self.timeout()
        self.retry()
        self.assertFalse(self.pause.exists())
        self.assertFalse(self.live()["paused"])

    def test_operator_pause_before_stop_survives_timeout_and_retry(self):
        self.assertTrue(self.request("toggle-pause", {"project_epoch": self.epoch})[1]["paused"])
        original = self.pause.read_bytes()
        self.timeout()
        self.assertEqual(self.pause.read_bytes(), original)
        self.retry()
        self.assertEqual(self.pause.read_bytes(), original)
        self.assertTrue(self.live()["paused"])

    def test_operator_pause_replacing_stop_signal_survives_retry(self):
        self.timeout()
        self.assertFalse(self.request("toggle-pause", {"project_epoch": self.epoch})[1]["paused"])
        self.assertTrue(self.request("toggle-pause", {"project_epoch": self.epoch})[1]["paused"])
        original = self.pause.read_bytes()
        self.retry()
        self.assertEqual(self.pause.read_bytes(), original)

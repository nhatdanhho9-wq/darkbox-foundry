"""Tests for bilingual EN/VI settings, report_language wiring, Command Advisor aliases, Action Needed, and hotplug tools."""
from __future__ import annotations

import json
import pathlib
import tempfile
import threading
import tomllib
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry import advisor
from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.judge import build_judge_prompt
from darkbox_foundry.sandbox import build_peer_prompt
from darkbox_foundry.web import create_hud_server


class TestI18nAdvisorAndHotplug(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="foundry-i18n-")
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.profiles = self.root / "profiles"
        self.home.mkdir()
        self.profiles.mkdir()
        self.options = prepare_demo(self.root / "demo")
        self.cfg = self.root / "foundry.toml"
        self.cfg.write_text(
            "\n".join([
                "[foundry]",
                'name = "I18n Hotplug Test"',
                'backend = "local"',
                'judge_backend = "host"',
                'ui_language = "en"',
                'report_language = "en"',
                "",
                "[environment]",
                "gpu = false",
                "",
                "[[tools]]",
                'name = "base-python"',
                'kind = "cli"',
                'check_cmd = "python3 --version"',
                'description = "Base Python probe"',
                "",
                "[[builders]]",
                'id = "Agent-Codex"',
                'adapter = "codex"',
                'profile_dir = "~/.darkbox-profiles/codex-main"',
                "",
                "[[builders]]",
                'id = "Agent-Claude"',
                'adapter = "claude"',
                'profile_dir = "~/.darkbox-profiles/claude-main"',
                "",
            ]) + "\n",
            encoding="utf-8",
        )

    def _serve(self, **overrides):
        opts = dict(self.options)
        opts.update(overrides)
        server = create_hud_server(
            host="127.0.0.1",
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
        return f"http://127.0.0.1:{server.server_port}"

    def _call(self, base: str, path: str, body: dict | None = None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = Request(base + path, data=data, headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=15) as resp:
                return resp.status, json.load(resp)
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"error": raw}
            return exc.code, payload

    def test_language_toggle_persists_to_toml_and_stays_in_memory_for_demo(self) -> None:
        demo_base = self._serve()
        code, resp = self._call(demo_base, "/api/settings/language", {"ui_language": "vi", "report_language": "vi"})
        self.assertEqual(code, 200, resp)
        self.assertFalse(resp["saved_to_disk"])
        self.assertEqual(resp["ui_language"], "vi")
        self.assertEqual(resp["report_language"], "vi")
        _, live_demo = self._call(demo_base, "/api/live")
        self.assertEqual(live_demo["ui_language"], "vi")
        self.assertEqual(live_demo["report_language"], "vi")

        code_bad, _ = self._call(demo_base, "/api/settings/language", {"ui_language": "fr"})
        self.assertEqual(code_bad, 400)

        live_base = self._serve(backend="local", config_path=self.cfg)
        code, saved = self._call(live_base, "/api/settings/language", {"ui_language": "vi", "report_language": "vi"})
        self.assertEqual(code, 200, saved)
        self.assertTrue(saved["saved_to_disk"])
        parsed = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(parsed["foundry"]["ui_language"], "vi")
        self.assertEqual(parsed["foundry"]["report_language"], "vi")

    def test_pulse_app_tracks_hud_language_and_has_its_own_icon(self) -> None:
        base = self._serve()
        for language in ("en", "vi", "en"):
            self.assertEqual(self._call(base, "/api/settings/language", {"ui_language": language})[0], 200)
            with urlopen(base + "/demo/pulse", timeout=5) as response:
                html = response.read().decode()
            self.assertIn(f'<html lang="{language}">', html)
            self.assertIn('rel="icon" href="data:image/svg+xml', html)

    def test_vietnamese_demo_advice_translates_sample_only(self) -> None:
        sample = "All three judges approved the sample."
        state = dict(backend="demo", latest_verdict=dict(final_pass=True, final_score=95.8),
                     live_status=dict(phase="IDLE"), files=["pulse.py"], board_md=sample)

        def reply(language):
            return advisor.advise("Next?", state, self.root, None, "", "", report_language=language)

        self.assertIn(sample, reply("en"))
        self.assertIn("Cả ba giám khảo đều đồng ý phê duyệt mẫu này.", reply("vi"))
        self.assertIn("Đang nghỉ", reply("vi"))
        self.assertNotRegex(reply("vi"), r"IDLE|PASS|All three judges")
        state.update(board_md="Keep this operator note.", latest_verdict={})
        self.assertIn("Keep this operator note.", reply("vi"))
        self.assertNotIn("pending", reply("vi"))
        state.update(board_md="", latest_verdict=dict(final_pass=False, final_score=40))
        self.assertNotRegex(reply("vi"), r"FAIL|No board notes")

    def test_demo_advice_localizes_only_generated_vote_lines(self) -> None:
        votes = "Council: 1/3 valid votes, 0 approved, 2 required"
        gate = "## [HOST GATE VERDICT — Round 002]\nPASS=False | Score=87.4/100 | mode=council\n"

        def reply(board, language="vi"):
            state = dict(backend="demo", latest_verdict=dict(final_pass=False, final_score=87.4),
                         live_status=dict(phase="IDLE"), files=["pulse.py"], board_md=board)
            return advisor.advise("Next?", state, self.root, None, "", "", report_language=language)

        self.assertIn("1/3 phiếu hợp lệ, 0 đồng ý, cần ít nhất 2", reply(gate + votes))
        self.assertIn("1/3 phiếu hợp lệ, 0 đồng ý, cần ít nhất 2", reply(gate + votes + "\nVotes: Judge-Codex=80/100"))
        self.assertIn(votes, reply(gate + votes, "en"))
        self.assertIn(votes, reply(gate + votes + "\n\n## [HUMAN OPERATOR — 14:20]\n" + votes))
        self.assertIn("Bỏ qua hội đồng", reply(gate + "Council skipped (layer1_failed)"))

    def test_report_language_wired_into_sandbox_judge_and_advisor_prompts(self) -> None:
        ws = self.root / "ws"
        ars = self.root / "ars"
        ws.mkdir()
        ars.mkdir()
        peer_en = build_peer_prompt("Agent-1", 1, 2, "", arsenal_dir=ars, report_language="en")
        peer_vi = build_peer_prompt("Agent-1", 1, 2, "", arsenal_dir=ars, report_language="vi")
        self.assertIn("Write reports in English.", peer_en)
        self.assertIn("Write reports in Vietnamese.", peer_vi)

        spec = AgentSpec("Judge-1", "codex", str(self.profiles / "codex-judge"), focus="code_and_vision")
        j_en = build_judge_prompt(spec, enclave=False, workspace_dir=ws, summary={}, ws_files=[], cap_map_excerpt="", board_tail="", report_language="en")
        j_vi = build_judge_prompt(spec, enclave=False, workspace_dir=ws, summary={}, ws_files=[], cap_map_excerpt="", board_tail="", report_language="vi")
        self.assertIn("English", j_en)
        self.assertIn("Vietnamese", j_vi)

        captured: list[str] = []

        def fake_exec(s, prompt, cwd, **kwargs):
            captured.append(prompt)
            return ExecResult(True, 0, "Đã kiểm tra xong.", "", 0.01, False, [])

        state = {"backend": "local", "judge_backend": "host", "latest_verdict": {}, "live_status": {"phase": "IDLE"}, "board_md": "# Board\n", "files": []}
        adv_spec = AgentSpec("Command Advisor", "codex", str(self.profiles / "codex-adv"))
        with patch.object(advisor, "run_agent_local", fake_exec):
            reply = advisor.advise("Tình hình thế nào?", state, ws, adv_spec, "img", "none", judge_backend="host", report_language="vi")
        self.assertEqual(reply, "Đã kiểm tra xong.")
        self.assertTrue(captured and "Vietnamese" in captured[0])

    def test_advisor_endpoint_alias_and_unbound_notice_error(self) -> None:
        # Unbound live HUD returns 409 with helpful guidance pointing to Accounts & Roles / MCP
        live_base = self._serve(backend="local", config_path=self.cfg, copilot=None, advisor_config=None)
        for ep in ("/api/advisor", "/api/copilot"):
            code, err = self._call(live_base, ep, {"message": "Status?"})
            self.assertEqual(code, 409, err)
            self.assertIn("Command Advisor", err["error"])
            self.assertIn("MCP", err["error"])

        # Bound live HUD works through BOTH /api/advisor and backward-compatible /api/copilot
        bound_base = self._serve(
            backend="local",
            config_path=self.cfg,
            advisor_config={"adapter": "codex", "profile_dir": str(self.profiles / "codex-adv")},
        )
        with patch.object(
            advisor,
            "run_agent_local",
            return_value=ExecResult(True, 0, "Advisor reply OK", "", 0.01, False, []),
        ):
            for ep in ("/api/advisor", "/api/copilot"):
                code, resp = self._call(bound_base, ep, {"message": "Next step?"})
                self.assertEqual(code, 200, resp)
                self.assertEqual(resp["reply"], "Advisor reply OK")

    def test_hotplug_tools_add_remove_refresh_usage_hint_and_action_needed(self) -> None:
        ws = pathlib.Path(self.options["workspace_dir"])
        with (ws / "BOARD.md").open("a", encoding="utf-8") as fh:
            fh.write("\nACTION_NEEDED: Connect Android USB debugging on test phone\n")

        base = self._serve(backend="local", config_path=self.cfg, config_dir=self.root)
        # Attach valid tool with usage_hint + extra_devices override
        code, added = self._call(
            base,
            "/api/tools/add",
            {
                "name": "usb-cam-check",
                "kind": "device",
                "check_cmd": "python3 --version",
                "description": "Camera probe",
                "usage_hint": "Read frames from /dev/video0",
                "environment": {"extra_devices": ["/dev/video0"]},
            },
        )
        self.assertEqual(code, 200, added)
        self.assertTrue(added["saved_to_disk"])

        parsed = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(parsed["environment"]["extra_devices"], ["/dev/video0"])
        self.assertTrue(any(t["name"] == "usb-cam-check" and t["usage_hint"] == "Read frames from /dev/video0" for t in parsed["tools"]))

        cap_md = (ws / "CAPABILITY_MAP.md").read_text(encoding="utf-8")
        self.assertIn("usb-cam-check", cap_md)
        self.assertIn("Read frames from /dev/video0", cap_md)
        self.assertIn("/dev/video0", cap_md)

        # Reject arbitrary shell command injection over HTTP
        code_shell, _ = self._call(base, "/api/tools/add", {"name": "bad-shell", "check_cmd": "sh -c 'whoami'"})
        self.assertEqual(code_shell, 400)

        # Reject unsafe host mount outside project root
        code_mnt, _ = self._call(
            base,
            "/api/tools/add",
            {"name": "bad-mnt", "check_cmd": "python3 --version", "environment": {"extra_mounts": ["/etc:/etc:ro"]}},
        )
        self.assertEqual(code_mnt, 400)

        # Refresh capabilities endpoint + Action Needed strip telemetry
        code_ref, ref = self._call(base, "/api/capabilities/refresh", {})
        self.assertEqual(code_ref, 200, ref)
        _, live = self._call(base, "/api/live")
        self.assertIn("Connect Android USB debugging on test phone", live["action_needed"])
        self.assertTrue(any(t["name"] == "usb-cam-check" and t["usage_hint"] == "Read frames from /dev/video0" for t in live["tools"]))
        self.assertEqual(live["capabilities"]["environment"]["extra_devices"], ["/dev/video0"])
        self.assertNotIn("extra_env", live["capabilities"]["environment"])

        # Remove tool cleanly
        code_rm, rm = self._call(base, "/api/tools/remove", {"name": "usb-cam-check"})
        self.assertEqual(code_rm, 200, rm)
        parsed_after = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertFalse(any(t["name"] == "usb-cam-check" for t in parsed_after.get("tools", [])))

        # Flat top-level extra_devices on /api/tools/add is also accepted and validated
        code_flat, flat = self._call(
            base,
            "/api/tools/add",
            {
                "name": "serial-probe",
                "kind": "device",
                "check_cmd": "python3 --version",
                "usage_hint": "Read telemetry from /dev/ttyUSB0",
                "extra_devices": ["/dev/ttyUSB0"],
            },
        )
        self.assertEqual(code_flat, 200, flat)
        parsed_flat = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(parsed_flat["environment"]["extra_devices"], ["/dev/ttyUSB0"])
        self.assertEqual(self._call(base, "/api/tools/remove", {"name": "serial-probe"})[0], 200)


if __name__ == "__main__":
    unittest.main()

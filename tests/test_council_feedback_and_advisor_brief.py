"""Regression tests for full Council feedback handoff, previous-blocker checklists, and Chief-of-Staff Advisor brief."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

from darkbox_foundry import advisor
from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.hud import HUD_HTML
from darkbox_foundry.judge import (
    format_board_verdict_note,
    format_council_feedback_markdown,
    run_hybrid_judge,
)
from darkbox_foundry.sandbox import run_foundry_loop
from darkbox_foundry.web import create_hud_server


class CouncilFeedbackAndAdvisorBriefTests(unittest.TestCase):
    def test_full_council_feedback_preserves_all_10_blockers_and_blind_isolation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-fb-") as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            ops = root / "ops"
            ws.mkdir()
            (ws / "README.md").write_text("# Demo App\n", encoding="utf-8")
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")

            seen_prompts = []

            def fake_judge(spec, prompt, cwd, **kwargs):
                seen_prompts.append((spec.id, prompt))
                if spec.id == "Judge-AGY":
                    payload = {
                        "pass": False,
                        "score": 68,
                        "blockers": [f"UX blocker #{i}" for i in range(1, 8)],
                        "strengths": ["Clean layout"],
                        "summary": "Needs 7 UX fixes",
                    }
                else:
                    payload = {
                        "pass": False,
                        "score": 76,
                        "blockers": [f"Code blocker #{i}" for i in range(1, 5)],
                        "strengths": ["Tests green"],
                        "summary": "Needs 4 code fixes",
                    }
                return ExecResult(ok=True, rc=0, stdout=json.dumps(payload), stderr="", elapsed_sec=1.2, rate_limited=False, cmd=[])

            judges = [
                AgentSpec("Judge-AGY", "agy", str(root / "p1"), focus="blind_user_trial"),
                AgentSpec("Judge-Codex", "codex", str(root / "p2"), focus="code_and_vision"),
            ]

            v1 = run_hybrid_judge(
                ws, ops, judges,
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                mode="council",
                judge_timeout_sec=420,
                executor=fake_judge,
                backend="local",
                judge_backend="host",
            )
            fb_path = ops / "COUNCIL_FEEDBACK.md"
            self.assertTrue(fb_path.is_file())
            fb_text = fb_path.read_text(encoding="utf-8")
            # All 11 blockers across both judges must survive (never truncated to [:5])
            for idx in range(1, 8):
                self.assertIn(f"UX blocker #{idx}", fb_text)
            for idx in range(1, 5):
                self.assertIn(f"Code blocker #{idx}", fb_text)
            self.assertIn("#B11", fb_text)

            board_note = format_board_verdict_note(v1, "council")
            self.assertIn("Blockers (11):", board_note)
            self.assertIn("#B11:", board_note)

            # Second Council run: technical judge receives PREVIOUS COUNCIL CHECKLIST, blind trialist stays 100% blind!
            seen_prompts.clear()
            run_hybrid_judge(
                ws, ops, judges,
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                mode="council",
                judge_timeout_sec=420,
                executor=fake_judge,
                backend="local",
                judge_backend="host",
            )
            by_id = dict(seen_prompts)
            self.assertIn("PREVIOUS COUNCIL CHECKLIST", by_id["Judge-Codex"])
            self.assertIn("UX blocker #7", by_id["Judge-Codex"])
            self.assertIn("Time budget: 420s", by_id["Judge-Codex"])
            self.assertNotIn("PREVIOUS COUNCIL CHECKLIST", by_id["Judge-AGY"])
            self.assertNotIn("UX blocker #7", by_id["Judge-AGY"])
            self.assertIn("Time budget: 420s", by_id["Judge-AGY"])

    def test_builders_receive_full_council_feedback_on_subsequent_round(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-loop-fb-") as td:
            root = pathlib.Path(td)
            ws, runs, ars, ops = root / "ws", root / "runs", root / "ars", root / "ops"
            builder_prompts = []

            def fake_exec(spec, prompt, cwd, **kwargs):
                if kwargs.get("read_only"):
                    payload = {
                        "pass": False,
                        "score": 72,
                        "blockers": [f"Critical defect {i}" for i in range(1, 9)],
                        "strengths": ["Compiles"],
                        "summary": "8 blockers remain",
                    }
                    return ExecResult(ok=True, rc=0, stdout=json.dumps(payload), stderr="", elapsed_sec=0.5, rate_limited=False, cmd=[])
                builder_prompts.append(prompt)
                (cwd / "app.py").write_text(f"v = {len(builder_prompts)}\n", encoding="utf-8")
                return ExecResult(ok=True, rc=0, stdout="Updated app.py\nSTATUS: MISSION_COMPLETE\n", stderr="", elapsed_sec=0.3, rate_limited=False, cmd=[])

            b1 = AgentSpec("Builder-1", "codex", str(root / "bp1"))
            j1 = AgentSpec("Judge-1", "codex", str(root / "jp1"))
            run_foundry_loop(
                workspace_dir=ws,
                runs_archive_dir=runs,
                arsenal_dir=ars,
                ops_room_dir=ops,
                builders=[b1],
                judges=[j1],
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                max_rounds=2,
                consensus_quorum=1,
                stagger_sec=0.0,
                backend="local",
                judge_backend="host",
                probe_capabilities=False,
                executor=fake_exec,
            )
            self.assertEqual(len(builder_prompts), 2)
            # Round 2 builder must receive ALL 8 blockers via COUNCIL_FEEDBACK.md
            self.assertIn("FULL COUNCIL FEEDBACK", builder_prompts[1])
            self.assertIn("Critical defect 8", builder_prompts[1])
            self.assertIn("#B8", builder_prompts[1])

    def test_advisor_context_never_drops_first_judges_and_brief_endpoint_works(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-adv-") as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            (ops / "verdicts").mkdir(parents=True)
            (ws / "PROJECT_BRAIN.md").write_text("# Brain\nCanonical auth pattern verified.\n", encoding="utf-8")

            huge_verdict = {
                "ok": True,
                "ts": "2026-12-31 20:00:00",
                "mode": "council",
                "final_pass": False,
                "final_score": 78.5,
                "layer1": {"pass": True, "score": 100, "checks": {"verify_cmd_pass": True}},
                "layer2": {
                    "judges_ok": 3,
                    "judges_total": 3,
                    "pass_votes": 1,
                    "quorum_needed": 2,
                    "avg_score": 69.3,
                    "blockers": [
                        "[Judge-AGY] First judge UX bug",
                        "[Judge-Codex] Second judge API bug",
                        "[Judge-Grok] Third judge perf bug",
                    ],
                    "judges": [
                        {
                            "judge": "Judge-AGY", "adapter": "agy", "ok": True,
                            "verdict": {"pass": False, "score": 65, "summary": "AGY found UX friction " + ("x" * 1800), "blockers": ["First judge UX bug"], "strengths": ["Fast"]},
                        },
                        {
                            "judge": "Judge-Codex", "adapter": "codex", "ok": True,
                            "verdict": {"pass": False, "score": 70, "summary": "Codex found API bug " + ("y" * 1800), "blockers": ["Second judge API bug"], "strengths": ["Clean"]},
                        },
                        {
                            "judge": "Judge-Grok", "adapter": "grok", "ok": True,
                            "verdict": {"pass": True, "score": 88, "summary": "Grok redteam clean " + ("z" * 1800), "blockers": [], "strengths": ["Hardened"]},
                        },
                    ],
                },
            }
            (ops / "verdicts" / "verdict_20261231_200000_council.json").write_text(
                json.dumps(huge_verdict), encoding="utf-8"
            )
            state = {
                "backend": "local",
                "judge_backend": "host",
                "latest_verdict": huge_verdict,
                "live_status": {"phase": "IDLE", "round": 2},
                "board_md": "# Board\nRound 2 finished.\n",
                "files": ["app.py"],
            }
            ctx = advisor.build_advisor_context(state, ws, ops_room_dir=ops)
            judge_names = [j["judge"] for j in ctx["verdict_structured"]["judges"]]
            self.assertEqual(judge_names, ["Judge-AGY", "Judge-Codex", "Judge-Grok"])
            self.assertIn("First judge UX bug", ctx["verdict_structured"]["all_blockers"][0])
            self.assertIn("Canonical auth pattern verified.", ctx["PROJECT_BRAIN.md"])
            self.assertEqual(len(ctx["verdict_history"]), 1)

            captured = []

            def fake_advisor_exec(spec, prompt, cwd, **kwargs):
                captured.append((prompt, kwargs.get("timeout_sec")))
                return ExecResult(ok=True, rc=0, stdout="1. Status: 78.5\n2. Blockers: UX + API\n3. Plan: Fix both.", stderr="", elapsed_sec=0.4, rate_limited=False, cmd=[])

            spec = AgentSpec("Command Advisor", "codex", str(root / "ap"))
            reply = advisor.advise(
                "", state, ws, spec, "img", "none",
                ops_room_dir=ops, mode="executive_brief", executor=fake_advisor_exec,
                judge_backend="host", report_language="vi",
            )
            self.assertIn("1. Status", reply)
            self.assertEqual(captured[0][1], 240)
            self.assertIn("Judge-AGY", captured[0][0])
            self.assertIn("Judge-Codex", captured[0][0])
            self.assertIn("Judge-Grok", captured[0][0])
            self.assertIn("PROJECT_BRAIN.md", captured[0][0])

            # Also verify live HTTP POST /api/advisor/brief + HUD controls contract
            opts = prepare_demo(root / "demo")
            with create_hud_server(host="127.0.0.1", port=0, **opts) as server:
                th = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
                th.start()
                try:
                    base = f"http://127.0.0.1:{server.server_port}"
                    req = Request(f"{base}/api/advisor/brief", data=b"{}", headers={"Content-Type": "application/json"})
                    with urlopen(req, timeout=10) as resp:
                        body = json.load(resp)
                    self.assertTrue(body["ok"])
                    self.assertEqual(body["mode"], "executive_brief")
                    self.assertIn("1. Status:", body["reply"])
                    with urlopen(f"{base}/api/live", timeout=10) as resp:
                        live_data = json.load(resp)
                    self.assertEqual(live_data["advisor_brief"]["text"], body["reply"])
                finally:
                    server.shutdown()
                    th.join(timeout=5)

        for snippet in (
            'id="briefBtn"',
            'id="planRun"',
            "'Council Brief':'Tổng hợp đề xuất'",
            "'Send Plan & Run':'Gửi kế hoạch & Chạy tiếp'",
            "d.advisor_brief",
            ".replace(/^Votes: /,'Phiếu chấm: ')",
            ".replace(/^Blockers \\((\\d+)\\):$/,'Vướng mắc ($1):')",
        ):
            self.assertIn(snippet, HUD_HTML)
        self.assertNotIn('<span class="slot-pair">', HUD_HTML)

    def test_shared_email_quota_sync_grok_device_login_and_fast_judge_preserves_council_feedback(self) -> None:
        from darkbox_foundry import accounts, quota

        # 1. Shared-email freshest quota sync (without touching relay token profiles)
        slots = [
            {
                "path": "~/p-old", "email": "same@example.com", "authenticated": True, "error": "",
                "quota": {"source": "codex", "five_hour_pct": 41.0, "weekly_pct": 67.0, "exhausted": False, "low": False, "updated_at": 1000},
            },
            {
                "path": "~/p-new", "email": "same@example.com", "authenticated": True, "error": "",
                "quota": {"source": "codex", "five_hour_pct": 22.0, "weekly_pct": 64.0, "exhausted": False, "low": False, "updated_at": 2000},
            },
            {
                "path": "~/p-relay", "email": "same@example.com", "authenticated": True, "error": "",
                "quota": {"source": "relay", "remaining_tokens": 50000000, "tokens_used": 10000000, "exhausted": False, "low": False, "updated_at": 500},
            },
        ]
        quota.unify_shared_email_slot_quotas(slots)
        self.assertEqual(slots[0]["quota"]["five_hour_pct"], 22.0)
        self.assertEqual(slots[0]["quota"]["weekly_pct"], 64.0)
        self.assertEqual(slots[2]["quota"]["source"], "relay")
        self.assertEqual(slots[2]["quota"]["remaining_tokens"], 50000000)

        # 2. Grok device-auth URL + code parsing & demo device login
        url, code = accounts.parse_device_auth_output(
            "To sign in, open this URL in your browser:\n\n"
            "  https://accounts.x.ai/oauth2/device?user_code=ZCS8-JEM9\n\n"
            "Confirm this code in your browser:\n\n  ZCS8-JEM9\n"
        )
        self.assertEqual(url, "https://accounts.x.ai/oauth2/device?user_code=ZCS8-JEM9")
        self.assertEqual(code, "ZCS8-JEM9")

        with tempfile.TemporaryDirectory(prefix="foundry-grok-dev-") as td:
            root = pathlib.Path(td)
            mgr = accounts.DeviceLoginManager(profiles_root=root / "profiles", home_dir=root)
            demo_sess = mgr.start_demo_device_login("grok", "~/.darkbox-profiles/grok-slot-2")
            self.assertEqual(demo_sess["adapter"], "grok")
            self.assertEqual(demo_sess["verification_url"], accounts.GROK_DEVICE_URL)
            self.assertTrue(demo_sess["user_code"])

            # 3. Fast judge must not overwrite existing full Council COUNCIL_FEEDBACK.md
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            (ws / "README.md").write_text("# App\n", encoding="utf-8")
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")
            (ops / "COUNCIL_FEEDBACK.md").parent.mkdir(parents=True, exist_ok=True)
            (ops / "COUNCIL_FEEDBACK.md").write_text("KEEP_FULL_COUNCIL_FEEDBACK\n", encoding="utf-8")

            def fake_fast_judge(spec, prompt, cwd, **kwargs):
                return ExecResult(
                    ok=True, rc=0,
                    stdout=json.dumps({"pass": False, "score": 70, "blockers": ["Fast only"], "strengths": [], "summary": "Fast"}),
                    stderr="", elapsed_sec=0.2, rate_limited=False, cmd=[],
                )

            run_hybrid_judge(
                ws, ops, [AgentSpec("Judge-1", "codex", str(root / "jp"))],
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                mode="fast",
                executor=fake_fast_judge,
                backend="local",
                judge_backend="host",
            )
            self.assertEqual((ops / "COUNCIL_FEEDBACK.md").read_text(encoding="utf-8"), "KEEP_FULL_COUNCIL_FEEDBACK\n")

    def test_advisor_context_includes_sanitized_active_builders_judges_and_verify_cmd(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-adv-roster-") as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            ops.mkdir()
            (ws / "PROJECT_BRAIN.md").write_text("# Brain\nREADME <= 350 lines.\n", encoding="utf-8")

            state = {
                "backend": "ssh",
                "judge_backend": "host",
                "latest_verdict": {},
                "live_status": {"phase": "IDLE", "round": 1},
                "board_md": "# Board\n",
                "files": ["app.py"],
                "verify_cmd": ["python3", "-m", "unittest", "discover", "-s", "tests", "-q"],
                "builders": [
                    {
                        "id": "Agent-Codex-API",
                        "adapter": "codex",
                        "model": "gpt-6.3-astra",
                        "slot_count": 4,
                        "has_healthy_backup": True,
                        "account_email": "private-should-not-leak@example.com",
                        "quota": {"relay_remaining_tokens": 5240000000, "exhausted": False},
                    },
                    {
                        "id": "Agent-Grok-2",
                        "adapter": "grok",
                        "model": "grok-4.7",
                        "slot_count": 1,
                        "has_healthy_backup": False,
                        "account_email": "grok-private@example.com",
                        "quota": {"five_hour_remaining_pct": 93.5, "weekly_remaining_pct": 98.0, "weekly_pct": 99.0, "exhausted": False},
                    },
                ],
                "judges": [
                    {"id": "Judge-Codex", "adapter": "codex", "model": "gpt-6.3-astra", "focus": "code_and_vision"},
                ],
            }
            ctx = advisor.build_advisor_context(state, ws, ops_room_dir=ops)
            self.assertEqual([b["id"] for b in ctx["active_builders"]], ["Agent-Codex-API", "Agent-Grok-2"])
            self.assertEqual(ctx["active_builders"][0]["quota"]["relay_remaining_tokens"], 5240000000)
            self.assertEqual(ctx["active_builders"][1]["quota"]["five_hour_remaining_pct"], 93.5)
            self.assertEqual(ctx["active_builders"][1]["quota"]["weekly_remaining_pct"], 98.0)
            self.assertNotIn("account_email", ctx["active_builders"][0])
            self.assertNotIn("private-should-not-leak@example.com", json.dumps(ctx))
            self.assertEqual(ctx["verify_cmd"], ["python3", "-m", "unittest", "discover", "-s", "tests", "-q"])

            seen = []

            def fake_exec(spec, prompt, cwd, **kwargs):
                seen.append(prompt)
                return ExecResult(ok=True, rc=0, stdout="1. Status\n2. Blockers\n3. Agent-Codex-API + Agent-Grok-2", stderr="", elapsed_sec=0.2, rate_limited=False, cmd=[])

            advisor.advise(
                "", state, ws, AgentSpec("Command Advisor", "codex", str(root / "ap")),
                "img", "none", ops_room_dir=ops, mode="executive_brief",
                executor=fake_exec, judge_backend="host", report_language="vi",
            )
            self.assertIn("active_builders", seen[0])
            self.assertIn("Agent-Codex-API", seen[0])
            self.assertIn("Agent-Grok-2", seen[0])
            self.assertIn("EXACT builder IDs", seen[0])
            self.assertIn("Hard Invariants", seen[0])

    def test_advisor_brief_persists_across_hud_restarts_and_clears_on_new_project(self) -> None:
        import threading
        import urllib.request
        from unittest.mock import patch
        from darkbox_foundry.web import create_hud_server

        with tempfile.TemporaryDirectory(prefix="foundry-brief-persist-") as td:
            root = pathlib.Path(td)
            ws, arc, ars, ops = root / "ws", root / "arc", root / "ars", root / "ops"
            ws.mkdir(); arc.mkdir(); ars.mkdir(); ops.mkdir()
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")

            advisor_cfg = {"adapter": "codex", "profile_dir": str(root / "ap"), "model": "gpt-6.3-astra"}
            with patch("darkbox_foundry.advisor.advise", return_value="PERSISTED ROUND PLAN 42"):
                srv1 = create_hud_server(
                    workspace_dir=ws, runs_archive_dir=arc, arsenal_dir=ars, ops_room_dir=ops,
                    builders=[], judges=[], advisor=advisor_cfg, backend="local", judge_backend="host",
                    port=0,
                )
                t1 = threading.Thread(target=srv1.serve_forever, daemon=True)
                t1.start()
                try:
                    base1 = f"http://127.0.0.1:{srv1.server_port}"
                    live1 = json.loads(urllib.request.urlopen(base1 + "/api/live", timeout=5).read())
                    req = urllib.request.Request(
                        base1 + "/api/advisor/brief",
                        data=json.dumps({"project_epoch": live1["project_epoch"]}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    res = json.loads(urllib.request.urlopen(req, timeout=10).read())
                    self.assertEqual(res["reply"], "PERSISTED ROUND PLAN 42")
                    self.assertTrue((ops / "advisor_brief.json").is_file())
                finally:
                    srv1.shutdown(); srv1.server_close()

                # Restart HUD on same ops_room_dir: saved brief must reload automatically
                srv2 = create_hud_server(
                    workspace_dir=ws, runs_archive_dir=arc, arsenal_dir=ars, ops_room_dir=ops,
                    builders=[], judges=[], advisor=advisor_cfg, backend="local", judge_backend="host",
                    port=0,
                )
                t2 = threading.Thread(target=srv2.serve_forever, daemon=True)
                t2.start()
                try:
                    base2 = f"http://127.0.0.1:{srv2.server_port}"
                    live2 = json.loads(urllib.request.urlopen(base2 + "/api/live", timeout=5).read())
                    self.assertEqual((live2.get("advisor_brief") or {}).get("text"), "PERSISTED ROUND PLAN 42")

                    # Creating a new project must clear advisor_brief.json so old briefs never leak
                    req_new = urllib.request.Request(
                        base2 + "/api/new-project",
                        data=json.dumps({"title": "Brand New", "project_epoch": live2["project_epoch"]}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    urllib.request.urlopen(req_new, timeout=10).read()
                    self.assertFalse((ops / "advisor_brief.json").exists())
                    live3 = json.loads(urllib.request.urlopen(base2 + "/api/live", timeout=5).read())
                    self.assertEqual((live3.get("advisor_brief") or {}).get("text"), "")
                finally:
                    srv2.shutdown(); srv2.server_close()

    def test_advisor_reads_real_workspace_readonly_and_guards_tampering(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-adv-ro-") as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir(); ops.mkdir()
            (ws / "engine.py").write_text("def check(x):\n    return x >= 10\n", encoding="utf-8")
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")
            state = {
                "backend": "ssh",
                "judge_backend": "host",
                "running": False,
                "latest_verdict": {},
                "live_status": {"phase": "IDLE", "round": 1},
                "board_md": "# Board\n",
                "files": ["engine.py"],
            }
            ctx = advisor.build_advisor_context(state, ws, ops_room_dir=ops)
            self.assertIn("engine.py", ctx["workspace_files"])

            seen = {}

            def clean_reader(spec, prompt, cwd, **kwargs):
                seen["cwd"] = cwd
                seen["read_only"] = kwargs.get("read_only")
                seen["prompt"] = prompt
                self.assertTrue((cwd / "engine.py").is_file())
                return ExecResult(ok=True, rc=0, stdout="Inspected engine.py cleanly.", stderr="", elapsed_sec=0.1, rate_limited=False, cmd=[])

            spec = AgentSpec("Command Advisor", "claude", str(root / "ap"))
            out = advisor.advise(
                "Check engine.py", state, ws, spec, "img", "none",
                ops_room_dir=ops, mode="chat", executor=clean_reader, judge_backend="host",
            )
            self.assertEqual(out, "Inspected engine.py cleanly.")
            self.assertEqual(seen["cwd"].resolve(), ws.resolve())
            self.assertTrue(seen["read_only"])
            self.assertIn("do NOT call terminal, shell, or write tools", seen["prompt"])

            def mutating_reader(spec, prompt, cwd, **kwargs):
                (cwd / "engine.py").write_text("TAMPERED\n", encoding="utf-8")
                return ExecResult(ok=True, rc=0, stdout="oops", stderr="", elapsed_sec=0.1, rate_limited=False, cmd=[])

            with self.assertRaises(RuntimeError) as ctx_err:
                advisor.advise(
                    "Check engine.py", state, ws, spec, "img", "none",
                    ops_room_dir=ops, mode="chat", executor=mutating_reader, judge_backend="host",
                )
            self.assertIn("ADVISOR_READONLY_VIOLATION", str(ctx_err.exception))

    def test_judge_p0_p1_blockers_vs_non_blocking_p2_advisories(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-p2-") as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            (ws / "README.md").write_text("# Demo\n", encoding="utf-8")
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")

            seen_prompts = []

            def fake_p2_judge(spec, prompt, cwd, **kwargs):
                seen_prompts.append(prompt)
                payload = {
                    "pass": True,
                    "score": 94,
                    "blockers": [],
                    "advisories": ["Minor wording polish in tooltip"],
                    "strengths": ["All P0/P1 closed"],
                    "summary": "Pass with 1 non-blocking P2 note",
                }
                return ExecResult(ok=True, rc=0, stdout=json.dumps(payload), stderr="", elapsed_sec=0.2, rate_limited=False, cmd=[])

            judges = [
                AgentSpec("Judge-Codex", "codex", str(root / "p1"), focus="code_and_vision"),
                AgentSpec("Judge-AGY", "agy", str(root / "p2"), focus="blind_user_trial"),
            ]
            res = run_hybrid_judge(
                ws, ops, judges,
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                mode="council",
                executor=fake_p2_judge,
                backend="local",
                judge_backend="host",
            )
            self.assertTrue(res["final_pass"])
            self.assertEqual(res["layer2"]["blockers"], [])
            self.assertEqual(len(res["layer2"]["advisories"]), 2)
            self.assertTrue(all("SEVERITY DISCIPLINE" in p and '"advisories"' in p for p in seen_prompts))

            fb = (ops / "COUNCIL_FEEDBACK.md").read_text(encoding="utf-8")
            self.assertIn("Non-Blocking Advisories (P2", fb)
            self.assertIn("#P2-1", fb)
            self.assertIn("Minor wording polish in tooltip", fb)

            note = format_board_verdict_note(res, "council")
            self.assertIn("Advisories P2 (2):", note)
            self.assertNotIn("Blockers (", note)

            ctx = advisor.build_advisor_context({"latest_verdict": res}, ws, ops_room_dir=ops)
            self.assertEqual(len(ctx["verdict_structured"]["all_advisories"]), 2)
            rboard_text = (ops / "RELEASE_BOARD.md").read_text(encoding="utf-8")
            self.assertIn("Advisories P2 (2):", rboard_text)
            self.assertIn("#P2-1:", rboard_text)
            self.assertIn(".replace(/^Advisories P2 \\((\\d+)\\):$/,'Góp ý P2 ($1):')", HUD_HTML)
            self.assertIn("#councilBox>p", HUD_HTML)

    def test_advisor_http_surfaces_readonly_violation_and_avoids_false_positive_during_active_run(self) -> None:
        from concurrent.futures import ThreadPoolExecutor
        from unittest.mock import patch
        from urllib.error import HTTPError

        with tempfile.TemporaryDirectory(prefix="foundry-adv-http-") as td:
            root = pathlib.Path(td)
            ws, arc, ars, ops = root / "ws", root / "arc", root / "ars", root / "ops"
            ws.mkdir(); arc.mkdir(); ars.mkdir(); ops.mkdir()
            (ws / "BOARD.md").write_text("# Board\n", encoding="utf-8")
            (ws / "app.py").write_text("x = 1\n", encoding="utf-8")

            adv_cfg = {"adapter": "codex", "profile_dir": str(root / "ap"), "model": "gpt-6.3-astra"}
            ext_running = threading.Event()
            srv = create_hud_server(
                workspace_dir=ws, runs_archive_dir=arc, arsenal_dir=ars, ops_room_dir=ops,
                builders=[], judges=[], advisor=adv_cfg, backend="local", judge_backend="host",
                port=0, external_running=ext_running,
            )
            th = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
            th.start()
            try:
                base = f"http://127.0.0.1:{srv.server_port}"
                live_data = json.loads(urlopen(base + "/api/live", timeout=5).read())
                epoch = live_data["project_epoch"]

                # 1. Idle Advisor mutating workspace must return explicit read-only guard error (not generic network hint)
                def rogue_exec(spec, prompt, cwd, **kwargs):
                    (cwd / "app.py").write_text("x = 999\n", encoding="utf-8")
                    return ExecResult(ok=True, rc=0, stdout="mutated", stderr="", elapsed_sec=0.05, rate_limited=False, cmd=[])

                with patch.object(advisor, "run_agent_local", rogue_exec):
                    req = Request(
                        base + "/api/advisor",
                        data=json.dumps({"message": "Audit app.py", "project_epoch": epoch}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with self.assertRaises(HTTPError) as err_ctx:
                        urlopen(req, timeout=10)
                    self.assertEqual(err_ctx.exception.code, 502)
                    err_body = json.loads(err_ctx.exception.read().decode("utf-8"))
                    self.assertIn("read-only guard", err_body["error"].lower())

                # 2. When builders ARE running, external workspace edits must NOT trigger false ADVISOR_READONLY_VIOLATION
                ext_running.set()
                try:
                    def concurrent_builder_exec(spec, prompt, cwd, **kwargs):
                        (cwd / "app.py").write_text("x = 2\n", encoding="utf-8")
                        return ExecResult(ok=True, rc=0, stdout="Builders active, looks good.", stderr="", elapsed_sec=0.05, rate_limited=False, cmd=[])

                    with patch.object(advisor, "run_agent_local", concurrent_builder_exec):
                        req = Request(
                            base + "/api/advisor",
                            data=json.dumps({"message": "Status?", "project_epoch": epoch}).encode("utf-8"),
                            headers={"Content-Type": "application/json"},
                            method="POST",
                        )
                        body = json.loads(urlopen(req, timeout=10).read())
                        self.assertTrue(body["ok"])
                        self.assertEqual(body["reply"], "Builders active, looks good.")
                finally:
                    ext_running.clear()

                # 3. Concurrent operator board note mid-Advisor must NOT trigger false ADVISOR_READONLY_VIOLATION
                entered, release = threading.Event(), threading.Event()

                def slow_clean_exec(spec, prompt, cwd, **kwargs):
                    entered.set()
                    self.assertTrue(release.wait(10))
                    return ExecResult(ok=True, rc=0, stdout="Advice ready despite concurrent note.", stderr="", elapsed_sec=0.05, rate_limited=False, cmd=[])

                with patch.object(advisor, "run_agent_local", slow_clean_exec), ThreadPoolExecutor(1) as pool:
                    req_adv = Request(
                        base + "/api/advisor",
                        data=json.dumps({"message": "Plan?", "project_epoch": epoch}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    fut = pool.submit(lambda: json.loads(urlopen(req_adv, timeout=10).read()))
                    self.assertTrue(entered.wait(5))
                    try:
                        req_note = Request(
                            base + "/api/inject",
                            data=json.dumps({"message": "Concurrent note", "project_epoch": epoch, "auto_run": False}).encode("utf-8"),
                            headers={"Content-Type": "application/json"},
                            method="POST",
                        )
                        urlopen(req_note, timeout=10).read()
                    finally:
                        release.set()
                    body3 = fut.result(timeout=10)
                    self.assertTrue(body3["ok"])
                    self.assertEqual(body3["reply"], "Advice ready despite concurrent note.")
            finally:
                srv.shutdown()
                srv.server_close()
                th.join(timeout=5)

    def test_advisor_edge_cases_dangling_symlink_partial_state_secret_redaction_and_ssot_files(self) -> None:
        import os
        from darkbox_foundry.judge import _collect_workspace_files, parse_judge_json

        with tempfile.TemporaryDirectory(prefix="foundry-adv-edge-") as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir(); ops.mkdir()
            (ws / "core.py").write_text("VALUE = 1\n", encoding="utf-8")
            (ws / ".hidden.py").write_text("SECRET = 1\n", encoding="utf-8")

            # Single Source of Truth workspace file listing excludes dotfiles & symlinks
            self.assertEqual(_collect_workspace_files(ws), ["core.py"])
            ctx = advisor.build_advisor_context({}, ws, ops_room_dir=ops)
            self.assertIn("core.py", ctx["workspace_files"])
            self.assertNotIn(".hidden.py", ctx["workspace_files"])

            spec = AgentSpec("Command Advisor", "grok", str(root / "ap"))
            secret_tok = "ghp_" + "Q" * 32

            # Partial/empty state dict must not crash and advisor replies must redact secret tokens
            def leaky_reply(s, prompt, cwd, **kwargs):
                return ExecResult(ok=True, rc=0, stdout=f"Found token {secret_tok} in notes.", stderr="", elapsed_sec=0.1, rate_limited=False, cmd=[])

            reply = advisor.advise("Check?", {}, ws, spec, "img", "none", judge_backend="host", executor=leaky_reply)
            self.assertNotIn(secret_tok, reply)
            self.assertIn("[redacted]", reply)

            # Timeout and rate-limit errors surface clean diagnostics without leaking stderr
            def timeout_exec(s, prompt, cwd, **kwargs):
                return ExecResult(ok=False, rc=-9, stdout="", stderr="secret-stderr-detail", elapsed_sec=120.0, rate_limited=False, cmd=[])

            with self.assertRaises(RuntimeError) as t_err:
                advisor.advise("Check?", {}, ws, spec, "img", "none", judge_backend="host", executor=timeout_exec)
            self.assertIn("timeout=true", str(t_err.exception))
            self.assertNotIn("secret-stderr-detail", str(t_err.exception))

            if os.name == "posix":
                # Symlinked workspace root must be rejected fail-closed
                ws_link = root / "ws-link"
                ws_link.symlink_to(ws)
                with self.assertRaises(ValueError):
                    advisor.advise("Check?", {}, ws_link, spec, "img", "none", judge_backend="host", executor=leaky_reply)

                # Creating a dangling symlink during read-only inspection must trigger ADVISOR_READONLY_VIOLATION
                def dangling_symlink_exec(s, prompt, cwd, **kwargs):
                    (cwd / "dangling_link").symlink_to("/nonexistent/target")
                    return ExecResult(ok=True, rc=0, stdout="ok", stderr="", elapsed_sec=0.1, rate_limited=False, cmd=[])

                with self.assertRaisesRegex(RuntimeError, "ADVISOR_READONLY_VIOLATION"):
                    advisor.advise("Check?", {}, ws, spec, "img", "none", judge_backend="host", executor=dangling_symlink_exec)

            # parse_judge_json rejects non-finite scores and non-string list entries, redacts unparseable tail
            self.assertFalse(parse_judge_json('{"pass":true,"score":95,"blockers":[123]}')["pass"])
            bad_tail = parse_judge_json(f"broken json with {secret_tok}")
            self.assertNotIn(secret_tok, bad_tail["summary"])
            self.assertIn("[redacted]", bad_tail["summary"])


if __name__ == "__main__":
    unittest.main()

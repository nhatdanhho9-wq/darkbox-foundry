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
            self.assertEqual(captured[0][1], 120)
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
        ):
            self.assertIn(snippet, HUD_HTML)


if __name__ == "__main__":
    unittest.main()

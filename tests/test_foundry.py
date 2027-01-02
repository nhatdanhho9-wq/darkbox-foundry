"""Unit & integration tests for DarkBox Foundry (zero external deps, zero network)."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
import urllib.request

from darkbox_foundry.adapters import AgentSpec, ExecResult, build_command_and_env
from darkbox_foundry.doctor import generate_auto_config, run_doctor
from darkbox_foundry.judge import parse_judge_json, run_hybrid_judge, scan_secret_hygiene
from darkbox_foundry.sandbox import run_foundry_loop
from darkbox_foundry.skill_sync import sync_all_profiles
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import init_workspace, list_runs, merge_inbox_and_commit, switch_run


class TestDarkBoxFoundry(unittest.TestCase):
    def test_adapters_build_commands_for_all_vendors(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ars = root / "arsenal"
            specs = [
                AgentSpec("c1", "codex", str(root / "p_codex"), model="gpt-6.3-astra", reasoning_effort="high"),
                AgentSpec("g1", "grok", str(root / "p_grok"), model="grok-4.7"),
                AgentSpec("cl1", "claude", str(root / "p_claude"), model="claude-opus-4-6"),
                AgentSpec("a1", "agy", str(root / "p_agy"), model="gemini-4-neon-xhigh"),
                AgentSpec("o1", "opencode", str(root / "p_oc"), model="opencode/free"),
            ]
            for s in specs:
                if s.adapter == "opencode":
                    with self.assertRaises(ValueError):
                        build_command_and_env(s, "hello", root, read_only=True, images=["shot.png"], arsenal_dir=ars)
                    oc_cmd, oc_env = build_command_and_env(s, "hello", root, read_only=False, arsenal_dir=ars)
                    self.assertEqual(oc_cmd[0], "opencode")
                    self.assertEqual(oc_env["EVO_ARSENAL"], str(ars.resolve()))
                    continue
                cmd, env = build_command_and_env(s, "hello", root, read_only=True, images=["shot.png"], arsenal_dir=ars)
                self.assertEqual(env["EVO_ARSENAL"], str(ars.resolve()))
                self.assertIn(str((ars / "bin").resolve()), env["PATH"])
                if s.adapter == "codex":
                    self.assertIn("-i", cmd)
                    self.assertIn("read-only", cmd)
                    self.assertIn("--effort", cmd)
                    self.assertEqual(cmd[-2:], ["--", "-"])
                    self.assertIn("CODEX_HOME", env)
                elif s.adapter == "grok":
                    self.assertIn("plan", cmd)
                elif s.adapter == "claude":
                    self.assertIn("plan", cmd)
                    self.assertEqual(env["CLAUDE_CONFIG_DIR"], str(root / "p_claude" / ".claude"))
                    denied, _ = build_command_and_env(
                        s, "hello", root, backend="docker", read_only=False, arsenal_dir=ars,
                    )
                    self.assertIn("CLAUDE_CONFIG_DIR=/tmp/foundry-no-oauth/.claude", denied)
                    self.assertNotIn("CLAUDE_CONFIG_DIR=/profile/.claude", denied)
                    enclave, _ = build_command_and_env(
                        s, "hello", root, backend="docker", read_only=True,
                        judge_backend="docker", arsenal_dir=ars,
                    )
                    self.assertIn("CLAUDE_CONFIG_DIR=/profile/.claude", enclave)
                    self.assertIn("/tmp/foundry-home/.claude", " ".join(enclave))
                elif s.adapter == "agy":
                    self.assertIn("plan", cmd)

    def test_parse_judge_json_handles_noisy_prose_and_multiple_objects(self) -> None:
        raw = (
            'Note: checked {"unrelated": 1} first.\n'
            'Final verdict:\n```json\n'
            '{"pass": true, "score": 91, "blockers": [], "strengths": ["clean"], "summary": "solid build"}\n'
            '```\nDone.'
        )
        v = parse_judge_json(raw)
        self.assertTrue(v["pass"])
        self.assertEqual(v["score"], 91)
        self.assertEqual(v["summary"], "solid build")

        wrapped = json.dumps({"type": "result", "result": '{"pass": false, "score": 41, "blockers": ["math drift"], "strengths": [], "summary": "redteam fail"}'})
        v2 = parse_judge_json(wrapped)
        self.assertFalse(v2["pass"])
        self.assertEqual(v2["score"], 41)
        self.assertEqual(v2["blockers"], ["math drift"])

    def test_universal_skill_and_rule_sync(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            rules = root / "AGENTS.md"
            rules.write_text("# Universal Rules\nZero stubs.\n", encoding="utf-8")
            sk_dir = root / "skills" / "demo-skill"
            sk_dir.mkdir(parents=True)
            (sk_dir / "SKILL.md").write_text("# Demo Skill\n", encoding="utf-8")

            agents = [
                AgentSpec("c", "codex", str(root / "codex_p")),
                AgentSpec("g", "grok", str(root / "grok_p")),
                AgentSpec("cl", "claude", str(root / "claude_p")),
                AgentSpec("a", "agy", str(root / "agy_p")),
            ]
            res = sync_all_profiles(agents, rules_file=rules, skill_roots=[root / "skills"])
            self.assertTrue(res["ok"])
            self.assertEqual(res["profiles_count"], 4)
            self.assertTrue((root / "codex_p" / "AGENTS.md").is_file())
            self.assertTrue((root / "codex_p" / "skills" / "demo-skill" / "SKILL.md").is_file())
            self.assertTrue((root / "grok_p" / ".grok" / "AGENTS.md").is_file())
            self.assertTrue((root / "grok_p" / ".grok" / "skills" / "demo-skill" / "SKILL.md").is_file())
            self.assertTrue((root / "claude_p" / ".claude" / "CLAUDE.md").is_file())
            self.assertTrue((root / "agy_p" / ".gemini" / "GEMINI.md").is_file())
            self.assertTrue((root / "agy_p" / ".gemini" / "config" / "skills" / "demo-skill" / "SKILL.md").is_file())

    def test_archive_first_never_deletes_prior_runs_and_preserves_arsenal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, arc, ars = root / "ws", root / "runs", root / "arsenal"
            init_workspace(ws, arc, ars, run_title="Project Alpha")
            (ws / "alpha.txt").write_text("precious alpha code", encoding="utf-8")
            (ars / "bin" / "mytool").write_text("#!/bin/sh\necho hi\n", encoding="utf-8")

            r2 = init_workspace(ws, arc, ars, new_run=True, archive_label="alpha", run_title="Project Beta")
            self.assertTrue(r2["archived_to"])
            self.assertFalse((ws / "alpha.txt").exists())
            self.assertTrue((pathlib.Path(r2["archived_to"]) / "alpha.txt").is_file())
            # Shared Arsenal survives new_run intact!
            self.assertTrue((ars / "bin" / "mytool").is_file())

            runs = list_runs(ws, arc, ars)
            self.assertEqual(len(runs["archived_runs"]), 1)
            sw = switch_run(ws, arc, runs["archived_runs"][0]["name"], save_current_as="beta")
            self.assertTrue(sw["ok"])
            self.assertTrue((ws / "alpha.txt").is_file())

    def test_secret_hygiene_blocks_leaked_tokens_and_hybrid_council_quorum(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ops = root / "ws", root / "ops"
            ws.mkdir()
            (ws / "BOARD.md").write_text("# Board\nAll good.\n", encoding="utf-8")
            (ws / "leak.env").write_text("".join(("TOKEN=", "ghp_", "1234567890abcdefghijklmnop\n")), encoding="utf-8")

            hyg = scan_secret_hygiene(ws)
            self.assertFalse(hyg["clean"])
            self.assertTrue(any("github_token" in h for h in hyg["hits"]))

            judges = [
                AgentSpec("Judge-Codex", "codex", str(root / "jc"), model="gpt-6.3-astra"),
                AgentSpec("Judge-Grok", "grok", str(root / "jg"), model="grok-4.7"),
                AgentSpec("Judge-AGY", "agy", str(root / "ja"), model="gemini-4-neon-xhigh"),
            ]
            # Layer 1 must block Layer 2 when secret leak exists
            blocked = run_hybrid_judge(ws, ops, judges)
            self.assertFalse(blocked["final_pass"])
            self.assertTrue(blocked["layer2"]["skipped"])

            # Remove leak -> test 2/3 quorum PASS via stubbed executor
            (ws / "leak.env").unlink()
            def fake_exec(spec, prompt, cwd, **kwargs):
                score = 92 if spec.id != "Judge-Grok" else 84
                passed = spec.id != "Judge-Grok"
                out = json.dumps({"pass": passed, "score": score, "blockers": [] if passed else ["minor note"], "strengths": ["clean"], "summary": "verified"})
                return ExecResult(ok=True, rc=0, stdout=out, stderr="", elapsed_sec=0.1, rate_limited=False, cmd=[])

            ok_res = run_hybrid_judge(ws, ops, judges, pass_threshold=85, mode="council", executor=fake_exec,
                                      verify_cmd=[sys.executable, "-c", "assert open('BOARD.md').read().startswith('# Board')"])
            self.assertTrue(ok_res["final_pass"])
            self.assertEqual(ok_res["layer2"]["pass_votes"], 2)
            self.assertGreaterEqual(ok_res["final_score"], 90.0)

    def test_end_to_end_foundry_loop_auto_stops_on_hybrid_judge(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            builders = [
                AgentSpec("Agent-Codex", "codex", str(root / "bc"), model="gpt-6.3-astra"),
                AgentSpec("Agent-Grok", "grok", str(root / "bg"), model="grok-4.7"),
            ]
            judges = [
                AgentSpec("Judge-Codex", "codex", str(root / "jc"), model="gpt-6.3-astra"),
                AgentSpec("Judge-Grok", "grok", str(root / "jg"), model="grok-4.7"),
            ]
            def fake_exec(spec, prompt, cwd, **kwargs):
                if kwargs.get("read_only"):
                    return ExecResult(ok=True, rc=0, stdout='{"pass": true, "score": 94, "blockers": [], "strengths": ["solid"], "summary": "ship it"}', stderr="", elapsed_sec=0.05, rate_limited=False, cmd=[])
                (pathlib.Path(cwd) / f"{spec.id}.py").write_text("print('ok')\n", encoding="utf-8")
                return ExecResult(ok=True, rc=0, stdout=f"{spec.id} shipped code.\nSTATUS: MISSION_COMPLETE\n", stderr="", elapsed_sec=0.05, rate_limited=False, cmd=[])

            res = run_foundry_loop(
                workspace_dir=root / "ws",
                runs_archive_dir=root / "runs",
                arsenal_dir=root / "arsenal",
                ops_room_dir=root / "ops",
                builders=builders,
                judges=judges,
                max_rounds=5,
                consensus_quorum=2,
                stagger_sec=0.0,
                executor=fake_exec,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["rounds_completed"], 1)
            self.assertIn("HYBRID_JUDGE_PASSED", res["stop_reason"])

    def test_docker_zone1_isolation_wraps_builder_only_with_hardened_flags(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("c1", "codex", str(root / "p_codex"), model="gpt-6.3-astra", reasoning_effort="high")
            # Zone 1 build turn -> hardened docker container
            dcmd, _ = build_command_and_env(
                spec, "build it", root / "ws",
                read_only=False, arsenal_dir=root / "arsenal",
                backend="docker", docker_image="darkbox-foundry-sandbox:latest", docker_network="none",
            )
            self.assertEqual(dcmd[:3], ["docker", "run", "--rm"])
            if sys.platform == "linux" and os.geteuid() and os.getegid():
                self.assertEqual(dcmd[dcmd.index("--user") + 1], f"{os.geteuid()}:{os.getegid()}")
            else:
                self.assertNotIn("--user", dcmd)
            self.assertIn("--cap-drop=ALL", dcmd)
            self.assertIn("--security-opt=no-new-privileges", dcmd)
            self.assertIn("none", dcmd)
            self.assertIn("darkbox-foundry-sandbox:latest", dcmd)
            self.assertIn("-i", dcmd)
            # Zone 2 read-only judge stays on clean host enclave (not wrapped in docker)
            jcmd, _ = build_command_and_env(spec, "audit it", root / "ops", read_only=True, backend="docker")
            self.assertNotEqual(jcmd[0], "docker")
            self.assertIn("read-only", jcmd)

    def test_doctor_detects_installed_clis_and_generates_valid_toml(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fake_bins = {"codex": "/usr/local/bin/codex", "claude": "/usr/local/bin/claude", "docker": "/usr/bin/docker", "git": "/usr/bin/git"}
            rep = run_doctor(profiles_root=root / "profiles", which_fn=lambda b: fake_bins.get(b), probe_versions=False)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["recommended_backend"], "docker")
            self.assertEqual(rep["installed_vendors"], ["codex", "claude"])
            toml_text = generate_auto_config(rep, project_name="smoke-foundry")
            self.assertIn('backend = "docker"', toml_text)
            self.assertIn('id = "Agent-Codex"', toml_text)
            self.assertIn('id = "Agent-Claude"', toml_text)
            self.assertNotIn('id = "Agent-Grok"', toml_text)

    def test_live_web_hud_serves_html_api_inject_and_pause(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, arc, ars, ops = root / "ws", root / "runs", root / "arsenal", root / "ops"
            init_workspace(ws, arc, ars, run_title="HUD Live Smoke")
            (ws / "hello.py").write_text("print('foundry')\n", encoding="utf-8")
            (ops / "verdicts").mkdir(parents=True, exist_ok=True)
            (ops / "verdicts" / "verdict_001.json").write_text(json.dumps({
                "mode": "council", "final_pass": True, "final_score": 93.0,
                "layer1": {"score": 100, "pass": True},
                "layer2": {"avg_score": 90.0, "pass_votes": 2, "judges_total": 2, "judges": []},
            }), encoding="utf-8")

            def fake_bg_exec(spec, prompt, cwd, **kwargs):
                (pathlib.Path(cwd) / "auto_resumed.txt").write_text("woke up\n", encoding="utf-8")
                return ExecResult(ok=True, rc=0, stdout="resumed ok\nSTATUS: MISSION_COMPLETE\n", stderr="", elapsed_sec=0.02, rate_limited=False, cmd=[])

            srv = create_hud_server(
                host="127.0.0.1", port=0, name="Test Foundry", backend="docker",
                workspace_dir=ws, runs_archive_dir=arc, arsenal_dir=ars, ops_room_dir=ops,
                builders=[
                    AgentSpec("Agent-Codex", "codex", str(root / "p1"), model="gpt-6.3-astra"),
                    AgentSpec("Agent-Claude", "claude", str(root / "p2")),
                ],
                executor=fake_bg_exec,
            )
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
            t.start()
            try:
                base = f"http://127.0.0.1:{port}"
                html_body = urllib.request.urlopen(f"{base}/", timeout=5).read().decode("utf-8")
                self.assertIn("DarkBox Foundry", html_body)
                self.assertIn("+ New Project", html_body)
                self.assertIn("Send &amp; Run", html_body)

                live = json.loads(urllib.request.urlopen(f"{base}/api/live", timeout=5).read().decode("utf-8"))
                self.assertTrue(live["ok"])
                self.assertEqual(live["backend"], "docker")
                self.assertEqual(live["latest_verdict"]["final_score"], 93.0)
                self.assertIn("hello.py", live["files"])

                # 1. Create a new project -> old project auto-archived cleanly
                np_req = urllib.request.Request(
                    f"{base}/api/new-project",
                    data=json.dumps({"title": "Project Two", "goal": "", "auto_run": False}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                np_res = json.loads(urllib.request.urlopen(np_req, timeout=5).read().decode("utf-8"))
                self.assertTrue(np_res["ok"])
                self.assertTrue(np_res["archived_to"])
                self.assertFalse((ws / "hello.py").exists())

                # 2. Switch back to archived project one -> hello.py restored
                archived_name = pathlib.Path(np_res["archived_to"]).name
                with urllib.request.urlopen(f"{base}/api/live", timeout=5) as current:
                    epoch = json.load(current)["project_epoch"]
                sw_req = urllib.request.Request(
                    f"{base}/api/switch-run",
                    data=json.dumps({"run_name": archived_name, "project_epoch": epoch}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                sw_res = json.loads(urllib.request.urlopen(sw_req, timeout=5).read().decode("utf-8"))
                self.assertTrue(sw_res["ok"])
                self.assertTrue((ws / "hello.py").is_file())

                # 3. Send instruction with auto_run=True -> wakes background AI loop immediately!
                with urllib.request.urlopen(f"{base}/api/live", timeout=5) as live:
                    epoch = json.load(live)["project_epoch"]
                req = urllib.request.Request(
                    f"{base}/api/inject",
                    data=json.dumps({"project_epoch": epoch, "message": "Operator steering test", "auto_run": True, "extra_rounds": 1}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                inj_res = json.loads(urllib.request.urlopen(req, timeout=5).read().decode("utf-8"))
                self.assertTrue(inj_res["ok"])
                self.assertTrue(inj_res["engine_started"])
                import time
                # The builder writes its marker before the merge and Git commit.
                # Wait for the HUD worker before disposing of its workspace.
                deadline = time.monotonic() + 15
                while True:
                    with urllib.request.urlopen(f"{base}/api/live", timeout=5) as response:
                        state = json.load(response)
                    if not state["running"]:
                        break
                    self.assertLess(time.monotonic(), deadline, "HUD worker did not finish")
                    time.sleep(0.05)
                self.assertFalse(state["worker_error"])
                self.assertIn("HOST GATE VERDICT", state["board_md"])
                self.assertTrue((ws / "auto_resumed.txt").is_file())
                self.assertIn("Operator steering test", (ws / "BOARD.md").read_text(encoding="utf-8"))

                p_req = urllib.request.Request(
                    f"{base}/api/toggle-pause", data=json.dumps({"project_epoch": epoch}).encode(),
                    headers={"Content-Type": "application/json"},
                )
                self.assertTrue(json.loads(urllib.request.urlopen(p_req, timeout=5).read().decode("utf-8"))["paused"])

                f_res = json.loads(urllib.request.urlopen(f"{base}/api/file?path=hello.py", timeout=5).read().decode("utf-8"))
                self.assertTrue(f_res["ok"])
                self.assertIn("foundry", f_res["content"])
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()

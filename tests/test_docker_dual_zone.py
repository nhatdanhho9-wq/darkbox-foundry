"""Real Docker Zone 1 multi-slot collaboration, isolation & independent Zone 2 Judge tests.

Uses the real `run_agent_local` executor (no mocked executor) against
`darkbox-foundry-sandbox:latest` when Docker and the sandbox image are available.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec, build_command_and_env
from darkbox_foundry.sandbox import run_foundry_loop

DOCKER_IMAGE = "darkbox-foundry-sandbox:latest"


def _docker_sandbox_ready() -> tuple[bool, str]:
    docker_bin = shutil.which("docker")
    if not docker_bin:
        return False, "docker binary not installed"
    r = subprocess.run(
        [docker_bin, "image", "inspect", DOCKER_IMAGE, "--format", "{{.Id}}"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if r.returncode != 0 or not (r.stdout or "").strip():
        return False, f"docker image {DOCKER_IMAGE} not available locally"
    return True, (r.stdout or "").strip()


class TestDockerDualZone(unittest.TestCase):
    def test_docker_refuses_mounting_host_home_directly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("Agent-Codex", "codex", str(pathlib.Path.home()), model="gpt-6.3-astra")
            with self.assertRaises(ValueError) as ctx:
                build_command_and_env(
                    spec,
                    "audit",
                    root / "ws",
                    read_only=False,
                    backend="docker",
                    docker_image=DOCKER_IMAGE,
                )
            self.assertIn("$HOME", str(ctx.exception))
            self.assertIn("--seed-profiles", str(ctx.exception))

            # Local backend and Zone 2 read_only=True are still permitted to reuse $HOME.
            local_cmd, _ = build_command_and_env(spec, "audit", root / "ws", read_only=False, backend="local")
            self.assertNotEqual(local_cmd[0], "docker")
            ro_cmd, _ = build_command_and_env(spec, "audit", root / "ws", read_only=True, backend="docker")
            self.assertNotEqual(ro_cmd[0], "docker")

    def test_all_vendor_adapters_emit_read_only_flags_and_stay_outside_docker_in_zone2(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            cases = (
                ("codex", ("-s", "read-only"), ("--dangerously-bypass-approvals-and-sandbox",)),
                ("claude", ("--permission-mode", "plan"), ("--dangerously-skip-permissions",)),
                ("grok", ("--permission-mode", "plan"), ("bypassPermissions",)),
                ("agy", ("--mode", "plan"), ("--dangerously-skip-permissions", "accept-edits")),
            )
            for adapter, must_have, must_not_have in cases:
                spec = AgentSpec(f"Judge-{adapter}", adapter, str(root / f"prof-{adapter}"), model="test-model")
                cmd, _ = build_command_and_env(
                    spec,
                    "review workspace",
                    root / "ops",
                    read_only=True,
                    backend="docker",
                    docker_image=DOCKER_IMAGE,
                )
                self.assertNotEqual(cmd[0], "docker", f"Zone 2 {adapter} should run outside Zone 1 Docker")
                for token in must_have:
                    self.assertIn(token, cmd, f"Zone 2 {adapter} missing read-only flag {token!r}: {cmd}")
                for forbidden in must_not_have:
                    self.assertNotIn(forbidden, cmd, f"Zone 2 {adapter} leaked write flag {forbidden!r}: {cmd}")

    def test_docker_sandbox_image_runs_non_root_with_vendor_clis_in_path(self) -> None:
        ready, reason = _docker_sandbox_ready()
        if not ready:
            self.skipTest(reason)

        proc = subprocess.run(
            [
                "docker", "run", "--rm", "--init",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--network", "none",
                DOCKER_IMAGE,
                "sh", "-c",
                "id -u && command -v codex && codex --version && command -v claude && claude --version",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, f"Sandbox CLI probe failed:\nstdout={proc.stdout}\nstderr={proc.stderr}")
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        self.assertEqual(lines[0], "10001", f"Expected non-root UID 10001, got: {lines}")
        self.assertTrue(any("codex" in ln.lower() for ln in lines[1:]), f"Missing codex output: {lines}")
        self.assertTrue(any("claude" in ln.lower() for ln in lines[1:]), f"Missing claude output: {lines}")

    def test_real_docker_two_slot_dual_zone_collaboration_isolation_and_zone2_judge(self) -> None:
        ready, reason = _docker_sandbox_ready()
        if not ready:
            self.skipTest(reason)

        with tempfile.TemporaryDirectory(prefix="foundry-docker-dz-") as td:
            root = pathlib.Path(td)
            ws = root / "workspace"
            runs = root / "runs"
            arsenal = root / "arsenal"
            ops = root / "ops"
            prof1 = root / "prof-slot-1"
            prof2 = root / "prof-slot-2"
            jprof1 = root / "prof-judge-1"
            jprof2 = root / "prof-judge-2"
            for d in (ws, ws / "inbox", runs, arsenal, ops, prof1, prof2, jprof1, jprof2):
                d.mkdir(parents=True, exist_ok=True)

            # Distinct profile sentinels and a Zone 2-only file that Zone 1 containers must NEVER see.
            (prof1 / "slot1_only.token").write_text("slot1-isolated-token\n", encoding="utf-8")
            (prof2 / "slot2_only.token").write_text("slot2-isolated-token\n", encoding="utf-8")
            zone2_secret = ops / "zone2_only_enclave.txt"
            zone2_secret.write_text("zone2-host-enclave-only\n", encoding="utf-8")

            # When host test runs as root, Docker keeps image default UID 10001; grant write access on temp bind mounts.
            if os.geteuid() == 0:
                for d in (root, ws, ws / "inbox", arsenal, prof1, prof2):
                    os.chmod(d, 0o777)

            slot1_script = (
                "import os, pathlib, sys; "
                "assert os.geteuid() != 0, f'expected non-root UID, got {os.geteuid()}'; "
                "assert pathlib.Path('/profile/slot1_only.token').is_file(), 'missing own profile token'; "
                "assert not pathlib.Path('/profile/slot2_only.token').exists(), 'cross-slot profile leak!'; "
                f"assert not pathlib.Path({str(zone2_secret)!r}).exists(), 'Zone 2 enclave visible in Zone 1!'; "
                "pathlib.Path('/workspace/peer_math.py').write_text("
                "'def add(a, b): return a + b\\ndef multiply(a, b): return a * b\\n', encoding='utf-8'); "
                "pathlib.Path('/workspace/inbox/r001_agent-slot-1.md').write_text("
                "'Agent-Slot-1 implemented peer_math.py inside non-root Docker Zone 1 (uid=' + str(os.geteuid()) + ').\\n"
                "STATUS: MISSION_COMPLETE\\n', encoding='utf-8'); "
                "print('slot1_uid=' + str(os.geteuid()) + ' ok')"
            )
            slot2_script = (
                "import os, pathlib, sys; "
                "assert os.geteuid() != 0, f'expected non-root UID, got {os.geteuid()}'; "
                "assert pathlib.Path('/profile/slot2_only.token').is_file(), 'missing own profile token'; "
                "assert not pathlib.Path('/profile/slot1_only.token').exists(), 'cross-slot profile leak!'; "
                f"assert not pathlib.Path({str(zone2_secret)!r}).exists(), 'Zone 2 enclave visible in Zone 1!'; "
                "pathlib.Path('/workspace/test_peer_math.py').write_text("
                "'import unittest\\nfrom peer_math import add, multiply\\n"
                "class TestPeerMath(unittest.TestCase):\\n"
                "    def test_add(self): self.assertEqual(add(2, 3), 5)\\n"
                "    def test_multiply(self): self.assertEqual(multiply(4, 5), 20)\\n', encoding='utf-8'); "
                "pathlib.Path('/workspace/inbox/r001_agent-slot-2.md').write_text("
                "'Agent-Slot-2 added unittest suite test_peer_math.py inside non-root Docker Zone 1 (uid=' + str(os.geteuid()) + ').\\n"
                "STATUS: MISSION_COMPLETE\\n', encoding='utf-8'); "
                "print('slot2_uid=' + str(os.geteuid()) + ' ok')"
            )
            judge_script = (
                "import json, pathlib, sys; "
                f"ws = pathlib.Path({str(ws)!r}); "
                f"z2 = pathlib.Path({str(zone2_secret)!r}); "
                "board = (ws / 'BOARD.md').read_text(encoding='utf-8'); "
                "cap = (ws / 'CAPABILITY_MAP.md').is_file(); "
                "both = ('Agent-Slot-1' in board and 'Agent-Slot-2' in board); "
                "code_ok = (ws / 'peer_math.py').is_file() and (ws / 'test_peer_math.py').is_file(); "
                "ok = bool(both and code_ok and cap and z2.is_file()); "
                "print(json.dumps({'pass': ok, 'score': 94 if ok else 20, 'blockers': [] if ok else ['missing peer output'], "
                "'strengths': ['verified 2 Docker Zone 1 slots + Zone 2 enclave separation'], "
                "'summary': 'Dual-Zone Docker 2-slot audit passed.'}))"
            )

            builders = [
                AgentSpec("Agent-Slot-1", "custom", str(prof1), binary="python3", custom_args=["-c", slot1_script, "{prompt}"]),
                AgentSpec("Agent-Slot-2", "custom", str(prof2), binary="python3", custom_args=["-c", slot2_script, "{prompt}"]),
            ]
            judges = [
                AgentSpec("Judge-Enclave-1", "custom", str(jprof1), binary=sys.executable, custom_args=["-c", judge_script, "{prompt}"]),
                AgentSpec("Judge-Enclave-2", "custom", str(jprof2), binary=sys.executable, custom_args=["-c", judge_script, "{prompt}"]),
            ]

            # Real `run_agent_local` executor: Zone 1 runs inside real Docker containers (`--network none`),
            # Zone 2 runs on the host outside Docker (`read_only=True`).
            res = run_foundry_loop(
                workspace_dir=ws,
                runs_archive_dir=runs,
                arsenal_dir=arsenal,
                ops_room_dir=ops,
                builders=builders,
                judges=judges,
                verify_cmd=[sys.executable, "-m", "unittest", "discover", "-v"],
                run_title="Real Docker Dual-Zone 2-Slot Audit",
                max_rounds=2,
                consensus_quorum=2,
                pass_threshold=85,
                stagger_sec=0.0,
                backend="docker",
                docker_image=DOCKER_IMAGE,
                docker_network="none",
                probe_capabilities=False,
            )

            self.assertTrue(res["ok"], f"run_foundry_loop failed: {res}")
            self.assertEqual(res["rounds_completed"], 1, f"Expected 1 round pass, got: {res}")
            self.assertIn("HYBRID_JUDGE_PASSED", res["stop_reason"], f"Unexpected stop_reason: {res}")
            self.assertTrue((ws / "peer_math.py").is_file())
            self.assertTrue((ws / "test_peer_math.py").is_file())

            board = (ws / "BOARD.md").read_text(encoding="utf-8")
            self.assertIn("### agent-slot-1", board.lower())
            self.assertIn("### agent-slot-2", board.lower())
            self.assertIn("HOST GATE VERDICT", board)

            verdict_files = sorted((ops / "verdicts").glob("*.json"))
            self.assertEqual(len(verdict_files), 1)
            verdict = json.loads(verdict_files[0].read_text(encoding="utf-8"))
            self.assertTrue(verdict["final_pass"])
            self.assertTrue(verdict["layer1"]["checks"]["secret_hygiene_clean"])
            self.assertTrue(verdict["layer1"]["checks"]["verify_cmd_pass"])
            self.assertEqual(verdict["layer1"]["verification"]["exit_code"], 0)
            combined_out = verdict["layer1"]["verification"]["stdout"] + "\n" + verdict["layer1"]["verification"]["stderr"]
            self.assertIn("test_add", combined_out)
            self.assertIn("OK", combined_out)
            self.assertEqual(verdict["layer2"]["judges_ok"], 2)
            self.assertEqual(verdict["layer2"]["pass_votes"], 2)

    def test_real_docker_stagnation_auto_stop_and_operator_pause(self) -> None:
        ready, reason = _docker_sandbox_ready()
        if not ready:
            self.skipTest(reason)

        with tempfile.TemporaryDirectory(prefix="foundry-docker-stag-") as td:
            root = pathlib.Path(td)
            ws, runs, arsenal, ops = root / "ws", root / "runs", root / "arsenal", root / "ops"
            prof1, prof2, jprof = root / "p1", root / "p2", root / "jp"
            for d in (ws, ws / "inbox", runs, arsenal, ops, prof1, prof2, jprof):
                d.mkdir(parents=True, exist_ok=True)
            if os.geteuid() == 0:
                for d in (root, ws, ws / "inbox", arsenal, prof1, prof2):
                    os.chmod(d, 0o777)

            # Builders make zero substantive code changes on every round to exercise STAGNATION_AUTO_STOP.
            noop_script = (
                "import os, pathlib, re, sys; "
                "assert os.geteuid() != 0; "
                "m = re.search(r'Round\\s+(\\d+)', sys.argv[-1]); "
                "rnd = int(m.group(1)) if m else 1; "
                "agent = sys.argv[1]; "
                "pathlib.Path(f'/workspace/inbox/r{rnd:03d}_{agent.lower()}.md').write_text("
                "f'{agent} round {rnd}: no code delta produced.\\n', encoding='utf-8'); "
                "print(f'{agent} r{rnd} noop')"
            )
            fail_judge_script = (
                "import json; "
                "print(json.dumps({'pass': False, 'score': 40, "
                "'blockers': ['no substantive code progress'], 'strengths': [], "
                "'summary': 'Stagnant workspace rejected.'}))"
            )
            builders = [
                AgentSpec("Agent-Noop-1", "custom", str(prof1), binary="python3", custom_args=["-c", noop_script, "Agent-Noop-1", "{prompt}"]),
                AgentSpec("Agent-Noop-2", "custom", str(prof2), binary="python3", custom_args=["-c", noop_script, "Agent-Noop-2", "{prompt}"]),
            ]
            judges = [
                AgentSpec("Judge-Stag", "custom", str(jprof), binary=sys.executable, custom_args=["-c", fail_judge_script, "{prompt}"]),
            ]

            res = run_foundry_loop(
                workspace_dir=ws,
                runs_archive_dir=runs,
                arsenal_dir=arsenal,
                ops_room_dir=ops,
                builders=builders,
                judges=judges,
                verify_cmd=[sys.executable, "-c", "print('baseline ok')"],
                run_title="Real Docker Stagnation Auto-Stop Audit",
                max_rounds=4,
                stagnation_limit=2,
                consensus_quorum=2,
                pass_threshold=85,
                stagger_sec=0.0,
                backend="docker",
                docker_image=DOCKER_IMAGE,
                docker_network="none",
                probe_capabilities=False,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["rounds_completed"], 2, f"Expected early stagnation stop at round 2: {res}")
            self.assertEqual(res["stop_reason"], "STAGNATION_AUTO_STOP(2_empty_rounds,round=2)")
            self.assertEqual([r["code_changes"] for r in res["rounds"]], [0, 0])
            self.assertFalse(res["rounds"][-1]["judge_pass"])

            # Operator pause flag in Zone 2 ops_room_dir halts loop before executing round 1.
            (ops / "PAUSE_FOUNDRY").write_text("paused_for_test\n", encoding="utf-8")
            paused = run_foundry_loop(
                workspace_dir=ws,
                runs_archive_dir=runs,
                arsenal_dir=arsenal,
                ops_room_dir=ops,
                builders=builders,
                judges=judges,
                max_rounds=3,
                stagger_sec=0.0,
                backend="docker",
                docker_image=DOCKER_IMAGE,
                docker_network="none",
                probe_capabilities=False,
            )
            self.assertEqual(paused["rounds_completed"], 0)
            self.assertEqual(paused["stop_reason"], "PAUSED_BY_OPERATOR(round=1)")


if __name__ == "__main__":
    unittest.main()

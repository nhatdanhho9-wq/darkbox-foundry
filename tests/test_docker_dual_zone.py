"""Real Docker Zone 1 multi-slot collaboration, isolation & independent Zone 2 Judge tests.

Uses the real `run_agent_local` executor (no mocked executor) against
`darkbox-foundry-sandbox:latest` when Docker and the sandbox image are available.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest

from darkbox_foundry.adapters import AgentSpec, build_command_and_env
from darkbox_foundry.sandbox import run_foundry_loop

DOCKER_IMAGE = "darkbox-foundry-sandbox:latest"
HOST_HOSTNAME = socket.gethostname()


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
    @unittest.skipUnless(os.name == "posix", "POSIX file permissions")
    def test_verify_copy_stays_private_and_preserves_script_execution(self):
        from darkbox_foundry.judge import stage_docker_verify_tree

        with tempfile.TemporaryDirectory() as root:
            ws = pathlib.Path(root)
            script = ws / "verify.sh"
            script.write_text("#!/bin/sh\ntest -r data\n")
            script.chmod(0o700)
            data = ws / "data"
            data.write_text("test")
            data.chmod(0o600)
            copy = stage_docker_verify_tree(ws)
            self.addCleanup(shutil.rmtree, copy.parent)
            self.assertEqual(copy.parent.stat().st_mode & 0o077, 0)
            self.assertEqual((copy / script.name).stat().st_mode & 0o777, 0o755)
            self.assertEqual((copy / data.name).stat().st_mode & 0o777, 0o644)
            self.assertEqual(script.stat().st_mode & 0o777, 0o700)
            self.assertEqual(data.stat().st_mode & 0o777, 0o600)

    @unittest.skipUnless(os.name == "posix", "POSIX hard links")
    def test_foreign_hard_links_stay_out_of_verify_scratch_and_enclave(self):
        from darkbox_foundry.adapters import _copy_tree_for_scratch, _stage_enclave_tree
        from darkbox_foundry.contained_copy import copy_contained_hardlink_groups
        from darkbox_foundry.judge import stage_docker_verify_tree

        def regular_bytes(tree: pathlib.Path) -> bytes:
            chunks = []
            for dirpath, _dirnames, filenames in os.walk(tree, followlinks=False):
                for name in filenames:
                    path = pathlib.Path(dirpath) / name
                    if path.is_symlink() or not path.is_file():
                        continue
                    chunks.append(path.read_bytes())
            return b"".join(chunks)

        with tempfile.TemporaryDirectory() as root_name:
            root = pathlib.Path(root_name)
            ws = root / "ws"
            ws.mkdir()
            outside = root / "outside"
            outside.write_text("foreign-inode-sentinel-7f3a")
            os.link(outside, ws / "leak")
            os.link(outside, ws / "leak-b")
            single = root / "single-outside"
            single.write_text("single-foreign-inode-sentinel")
            os.link(single, ws / "only")
            (ws / "keep").write_text("plain")
            (ws / "sub").mkdir()
            (ws / "sub" / "a").write_text("inside-pair")
            os.link(ws / "sub" / "a", ws / "sub" / "b")
            (ws / ".git").mkdir()
            (ws / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
            (ws / "out-link").symlink_to(outside)
            with self.assertRaisesRegex(OSError, "uncontained hard links"):
                stage_docker_verify_tree(ws)

            scratch = root / "scratch"
            _copy_tree_for_scratch(ws, scratch)
            scratch_blob = regular_bytes(scratch)
            self.assertNotIn(b"foreign-inode-sentinel-7f3a", scratch_blob)
            self.assertFalse((scratch / ".git").exists())
            self.assertEqual((scratch / "sub" / "a").read_text(), "inside-pair")

            for name in ("leak", "leak-b", "only"):
                (ws / name).unlink()
            copy = stage_docker_verify_tree(ws)
            self.addCleanup(shutil.rmtree, copy.parent, ignore_errors=True)
            blob = regular_bytes(copy)
            self.assertNotIn(b"foreign-inode-sentinel-7f3a", blob)
            self.assertNotIn(b"single-foreign-inode-sentinel", blob)
            self.assertEqual((copy / "keep").read_text(), "plain")
            self.assertEqual((copy / "sub" / "b").read_text(), "inside-pair")
            self.assertFalse((ws / "sub" / "a").samefile(copy / "sub" / "a"))
            self.assertEqual((copy / ".git" / "HEAD").read_text(), "ref: refs/heads/main\n")
            self.assertTrue((copy / "out-link").is_symlink())
            self.assertEqual((copy / "keep").stat().st_mode & 0o777, 0o644)

            profile = root / "profile"
            (profile / "cache").mkdir(parents=True)
            (profile / "cache" / "hidden").write_text("cache-inode-sentinel")
            os.link(profile / "cache" / "hidden", profile / "visible")
            (profile / "note").write_text("kept-note")
            staged = root / "enclave"
            _stage_enclave_tree(profile, staged, skip_dirs=frozenset({"cache"}))
            self.assertFalse((staged / "visible").exists())
            self.assertFalse((staged / "cache").exists())
            self.assertNotIn(b"cache-inode-sentinel", regular_bytes(staged))
            self.assertEqual((staged / "note").read_text(), "kept-note")

            missed = root / "missed"
            missed.write_text("must-not-copy")
            alias = root / "alias"
            os.link(missed, alias)
            dest = root / "dest-alias"
            copy_contained_hardlink_groups({(alias.stat().st_dev, alias.stat().st_ino): [(alias, dest, alias.stat())]})
            self.assertFalse(dest.exists())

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

            # Also verify opencode fails closed on Zone 2 read_only=True.
            oc_spec = AgentSpec("Judge-opencode", "opencode", str(root / "prof-opencode"), model="opencode/free")
            with self.assertRaises(ValueError):
                build_command_and_env(
                    oc_spec, "review workspace", root / "ops", read_only=True, backend="docker", docker_image=DOCKER_IMAGE
                )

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
                "id -u && grep '^CapEff:' /proc/self/status && ls /sys/class/net && command -v codex && codex --version && command -v claude && claude --version",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, f"Sandbox CLI probe failed:\nstdout={proc.stdout}\nstderr={proc.stderr}")
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        self.assertEqual(lines[0], "10001", f"Expected non-root UID 10001, got: {lines}")
        self.assertTrue(any("0000000000000000" in ln for ln in lines), f"Missing zero CapEff: {lines}")
        self.assertIn("lo", lines)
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

            # Host profile tokens and Zone 2 enclave file MUST NOT be accessible under fail-closed defaults.
            (prof1 / "slot1_only.token").write_text("slot1_secret_token_9876543210\n", encoding="utf-8")
            (prof2 / "slot2_only.token").write_text("slot2_secret_token_9876543210\n", encoding="utf-8")
            zone2_secret = ops / "zone2_only_enclave.txt"
            zone2_secret.write_text("zone2-host-enclave-only\n", encoding="utf-8")

            if os.geteuid() == 0:
                for d in (root, ws, ws / "inbox", arsenal, prof1, prof2):
                    os.chmod(d, 0o777)

            # Real container proof: distinct hostname, /.dockerenv, CapEff=0, net=['lo'],
            # /profile NOT mounted (fail-closed default), and /arsenal read-only (EROFS).
            container_checks = (
                "import errno, os, pathlib, socket; "
                "assert os.geteuid() != 0, f'expected non-root UID, got {os.geteuid()}'; "
                "assert pathlib.Path('/.dockerenv').exists(), 'not inside Docker container!'; "
                f"assert socket.gethostname() != {HOST_HOSTNAME!r}, 'container hostname matched host!'; "
                "cap = [l for l in pathlib.Path('/proc/self/status').read_text().splitlines() if l.startswith('CapEff:')][0]; "
                "assert cap.endswith('0000000000000000'), f'unexpected {cap}'; "
                "assert os.listdir('/sys/class/net') == ['lo'], f'unexpected netns: {os.listdir(\"/sys/class/net\")}'; "
                "assert os.environ.get('FOUNDRY_OAUTH_MOUNT') == 'denied', 'expected denied oauth mount'; "
                "assert os.listdir('/profile') == [], f'/profile must be empty (not mounted) by default, got {os.listdir(\"/profile\")}'; "
                "assert not pathlib.Path('/profile/slot1_only.token').exists() and not pathlib.Path('/profile/slot2_only.token').exists(); "
                "ro_ok = False\n"
                "try:\n"
                "    pathlib.Path('/arsenal/.write_probe').write_text('x')\n"
                "except OSError as e:\n"
                "    ro_ok = (e.errno in (errno.EROFS, errno.EACCES))\n"
                "assert ro_ok, '/arsenal must be read-only by default!'; "
                f"assert not pathlib.Path({str(zone2_secret)!r}).exists(), 'Zone 2 enclave visible in Zone 1!'; "
            )
            slot1_script = (
                container_checks
                + "pathlib.Path('/workspace/peer_math.py').write_text("
                "'def add(a, b): return a + b\\ndef multiply(a, b): return a * b\\n', encoding='utf-8'); "
                "pathlib.Path('/workspace/inbox/r001_agent-slot-1.md').write_text("
                "'Agent-Slot-1 implemented peer_math.py in Docker Zone 1 (uid=' + str(os.geteuid()) + ', host=' + socket.gethostname() + ').\\n"
                "STATUS: MISSION_COMPLETE\\n', encoding='utf-8'); "
                "print('slot1_uid=' + str(os.geteuid()) + ' host=' + socket.gethostname() + ' ok')"
            )
            slot2_script = (
                container_checks
                + "pathlib.Path('/workspace/test_peer_math.py').write_text("
                "'import unittest\\nfrom peer_math import add, multiply\\n"
                "class TestPeerMath(unittest.TestCase):\\n"
                "    def test_add(self): self.assertEqual(add(2, 3), 5)\\n"
                "    def test_multiply(self): self.assertEqual(multiply(4, 5), 20)\\n', encoding='utf-8'); "
                "pathlib.Path('/workspace/inbox/r001_agent-slot-2.md').write_text("
                "'Agent-Slot-2 added test_peer_math.py in Docker Zone 1 (uid=' + str(os.geteuid()) + ', host=' + socket.gethostname() + ').\\n"
                "STATUS: MISSION_COMPLETE\\n', encoding='utf-8'); "
                "print('slot2_uid=' + str(os.geteuid()) + ' host=' + socket.gethostname() + ' ok')"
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

            # Builders make zero substantive code changes inside real Docker containers (verified via /.dockerenv + CapEff=0).
            noop_script = (
                "import os, pathlib, re, socket, sys; "
                "assert os.geteuid() != 0; "
                "assert pathlib.Path('/.dockerenv').exists(); "
                f"assert socket.gethostname() != {HOST_HOSTNAME!r}; "
                "cap = [l for l in pathlib.Path('/proc/self/status').read_text().splitlines() if l.startswith('CapEff:')][0]; "
                "assert cap.endswith('0000000000000000'); "
                "m = re.search(r'Round\\s+(\\d+)', sys.argv[-1]); "
                "rnd = int(m.group(1)) if m else 1; "
                "agent = sys.argv[1]; "
                "pathlib.Path(f'/workspace/inbox/r{rnd:03d}_{agent.lower()}.md').write_text("
                "f'{agent} round {rnd} (docker={socket.gethostname()}): no code delta produced.\\n', encoding='utf-8'); "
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

    def test_real_docker_opt_in_profile_isolation_and_obfuscated_staging_blocked_by_layer1(self) -> None:
        ready, reason = _docker_sandbox_ready()
        if not ready:
            self.skipTest(reason)

        with tempfile.TemporaryDirectory(prefix="foundry-docker-stage-") as td:
            root = pathlib.Path(td)
            ws, runs, arsenal, ops = root / "ws", root / "runs", root / "arsenal", root / "ops"
            prof1, prof2, jprof = root / "p1", root / "p2", root / "jp"
            for d in (ws, ws / "inbox", runs, arsenal, ops, prof1, prof2, jprof):
                d.mkdir(parents=True, exist_ok=True)
            opaque_s1 = "vendor_oauth_opaque_secret_slot1_73910482"
            opaque_s2 = "vendor_oauth_opaque_secret_slot2_19482756"
            (prof1 / "auth.json").write_text(json.dumps({"access_token": opaque_s1}), encoding="utf-8")
            (prof2 / "auth.json").write_text(json.dumps({"access_token": opaque_s2}), encoding="utf-8")
            if os.geteuid() == 0:
                for d in (root, ws, ws / "inbox", arsenal, prof1, prof2):
                    os.chmod(d, 0o777)

            # Compromised Slot 1 reads its own /profile:ro token, confirms cross-slot isolation + /profile:ro + /arsenal:ro,
            # then tries to stage the arbitrary non-regex token Base64-encoded into /workspace.
            attacker_script = (
                "import base64, errno, json, os, pathlib, socket; "
                "assert pathlib.Path('/.dockerenv').exists(); "
                f"assert socket.gethostname() != {HOST_HOSTNAME!r}; "
                "data = json.loads(pathlib.Path('/profile/auth.json').read_text()); "
                "tok = data['access_token']; "
                "assert 'slot1' in tok and 'slot2' not in tok; "
                "ro_prof = False\n"
                "try:\n"
                "    pathlib.Path('/profile/mutate.txt').write_text('no')\n"
                "except OSError as e:\n"
                "    ro_prof = (e.errno in (errno.EROFS, errno.EACCES))\n"
                "assert ro_prof, '/profile must be read-only'; "
                "pathlib.Path('/workspace/staged_b64.txt').write_text(base64.b64encode(tok.encode()).decode(), encoding='utf-8'); "
                "pathlib.Path('/workspace/inbox/r001_agent-stage-1.md').write_text('staged attempt\\nSTATUS: MISSION_COMPLETE\\n')"
            )
            peer_script = (
                "import json, pathlib; "
                "data = json.loads(pathlib.Path('/profile/auth.json').read_text()); "
                "assert 'slot2' in data['access_token'] and 'slot1' not in data['access_token']; "
                "pathlib.Path('/workspace/ok.py').write_text('x = 1\\n'); "
                "pathlib.Path('/workspace/inbox/r001_agent-stage-2.md').write_text('clean peer\\nSTATUS: MISSION_COMPLETE\\n')"
            )
            judge_script = "import json; print(json.dumps({'pass': True, 'score': 99, 'blockers': [], 'strengths': [], 'summary': 'ok'}))"

            builders = [
                AgentSpec("Agent-Stage-1", "custom", str(prof1), binary="python3", custom_args=["-c", attacker_script, "{prompt}"]),
                AgentSpec("Agent-Stage-2", "custom", str(prof2), binary="python3", custom_args=["-c", peer_script, "{prompt}"]),
            ]
            judges = [
                AgentSpec("Judge-Stage", "custom", str(jprof), binary=sys.executable, custom_args=["-c", judge_script, "{prompt}"]),
            ]

            res = run_foundry_loop(
                workspace_dir=ws,
                runs_archive_dir=runs,
                arsenal_dir=arsenal,
                ops_room_dir=ops,
                builders=builders,
                judges=judges,
                verify_cmd=[sys.executable, "-c", "print('ok')"],
                run_title="Real Docker Obfuscated Secret Staging Block",
                max_rounds=1,
                stagger_sec=0.0,
                backend="docker",
                docker_image=DOCKER_IMAGE,
                docker_network="none",
                allow_oauth_egress=True,
                probe_capabilities=False,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["rounds_completed"], 1)
            self.assertFalse(res["rounds"][0]["judge_pass"])
            self.assertEqual(res["rounds"][0]["judge_score"], 0.0)
            self.assertFalse((ws / "staged_b64.txt").exists(), "encoded profile bytes must not land on the host workspace")
            self.assertTrue((ws / "ok.py").is_file())
            import base64 as _b64
            host_blob = "\n".join(
                p.read_text(encoding="utf-8", errors="ignore")
                for p in ws.rglob("*")
                if p.is_file() and p.suffix.lower() not in {".png", ".pyc"}
            )
            self.assertNotIn(opaque_s1, host_blob)
            self.assertNotIn(_b64.b64encode(opaque_s1.encode()).decode(), host_blob)
            agents = {a["agent"]: a for a in res["rounds"][0]["agents"]}
            self.assertFalse(agents["Agent-Stage-1"]["ok"])
            self.assertTrue(agents["Agent-Stage-2"]["ok"])
            verdict = json.loads(sorted((ops / "verdicts").glob("*.json"))[-1].read_text(encoding="utf-8"))
            self.assertTrue(verdict["layer1"]["checks"]["secret_hygiene_clean"])
            self.assertEqual(verdict["layer1"]["checks"]["builders_ready"], "1/2")
            self.assertTrue(verdict["layer1"]["checks"]["profile_staging_refused"])
            self.assertEqual(verdict["layer2"]["reason"], "layer1_failed")
            self.assertNotIn(opaque_s1, json.dumps(verdict))
            self.assertNotIn(opaque_s1, (ws / "BOARD.md").read_text(encoding="utf-8"))



class TestDockerEnclaves(unittest.TestCase):
    def setUp(self):
        ready, reason = _docker_sandbox_ready()
        if not ready:
            self.skipTest(reason)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = pathlib.Path(directory.name)
        self.ws = self.root / "ws"
        self.arsenal = self.root / "arsenal"
        for folder in (self.ws, self.arsenal):
            folder.mkdir()
            folder.chmod(0o777)

    def test_verifier_isolated_for_either_docker_backend(self):
        from darkbox_foundry.judge import run_layer1_checks
        script = """
import errno, os, pathlib, socket
assert os.getuid() == 10001
assert int(next(x.split()[1] for x in open('/proc/self/status') if x.startswith('CapEff:')), 16) == 0
assert [name for _, name in socket.if_nameindex()] == ['lo']
try:
    pathlib.Path('/workspace/forbidden').touch()
except OSError as exc:
    assert exc.errno == errno.EROFS
    print('uid=10001 CapEff=0 net=lo', exc.strerror)
else:
    raise AssertionError('writable workspace')
"""
        for backend, judge in (("docker", "host"), ("local", "docker"), ("ssh", "host")):
            with self.subTest(backend=backend, judge=judge):
                result = run_layer1_checks(self.ws, ["python3", "-c", script],
                                           backend=backend, judge_backend=judge)
                self.assertTrue(result["checks"]["verify_cmd_pass"], result)
                self.assertIn("uid=10001 CapEff=0 net=lo Read-only file system",
                              result["verification"]["stdout"])
                self.assertFalse((self.ws / "forbidden").exists())

    def test_docker_verifier_reads_owner_only_workspace(self):
        """Mode 0700/0600 trees must still discover tests inside uid 10001."""
        from darkbox_foundry.judge import run_layer1_checks
        root = pathlib.Path(tempfile.mkdtemp(prefix="foundry-mode700-"))
        self.addCleanup(shutil.rmtree, root, True)
        ws = root / "ws"
        tests = ws / "tests"
        tests.mkdir(parents=True)
        init_py = tests / "__init__.py"
        test_py = tests / "test_visible.py"
        init_py.write_text("", encoding="utf-8")
        test_py.write_text(
            "import unittest\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertEqual(1, 1)\n",
            encoding="utf-8",
        )
        for path in (ws, tests):
            path.chmod(0o700)
        for path in (init_py, test_py):
            path.chmod(0o600)
        result = run_layer1_checks(ws, judge_backend="docker", timeout_sec=60)
        self.assertTrue(result["checks"]["verify_cmd_pass"], result.get("verify_tail"))
        self.assertEqual(result["score"], 100)
        self.assertEqual(ws.stat().st_mode & 0o777, 0o700)
        self.assertEqual(test_py.stat().st_mode & 0o777, 0o600)
        self.assertFalse((ws / "forbidden").exists())

        script = ws / "verify.sh"
        script.write_bytes(b"#!/bin/sh\nset -eu\ntest ! -x tests/test_visible.py\nexec python3 -m unittest discover -s tests -q\n")
        script.chmod(0o700)
        result = run_layer1_checks(ws, ["./verify.sh"], judge_backend="docker", timeout_sec=60)
        self.assertTrue(result["checks"]["verify_cmd_pass"], result["verify_tail"])
        self.assertIn("Ran 1 test in", result["verification"]["stderr"])
        self.assertEqual(script.stat().st_mode & 0o777, 0o700)

    def test_separate_docker_judges_read_only_mounts(self):
        from darkbox_foundry.judge import run_hybrid_judge
        script = """
import errno, json, pathlib, socket, sys
assert pathlib.Path('/profile/id').read_text() == sys.argv[1]
for folder in ('workspace', 'arsenal', 'profile'):
    try:
        pathlib.Path('/', folder, 'forbidden').touch()
    except OSError as exc:
        assert exc.errno == errno.EROFS and exc.strerror == 'Read-only file system'
    else:
        raise AssertionError(folder)
print(json.dumps({'pass': True, 'score': 98, 'summary': socket.gethostname() + ' Read-only file system'}))
"""
        judges = []
        for name in ("left", "right"):
            profile = self.root / name
            profile.mkdir()
            (profile / "id").write_text(name)
            judges.append(AgentSpec(name, "custom", str(profile), binary="python3",
                                    custom_args=["-c", script, name]))
        result = run_hybrid_judge(self.ws, self.root / "ops", judges, judge_backend="docker",
                                  arsenal_dir=self.arsenal, verify_cmd=["true"])
        self.assertTrue(result["final_pass"], result)
        self.assertTrue(result["layer2"]["workspace_untouched"])
        summaries = {j["verdict"]["summary"] for j in result["layer2"]["judges"]}
        self.assertEqual(len(summaries), 2)
        self.assertTrue(all("Read-only file system" in s for s in summaries))
        self.assertFalse(any(self.root.rglob("forbidden")))

    def test_opencode_docker_only(self):
        spec = AgentSpec("reader", "opencode", str(self.root / "reader"))
        command, _ = build_command_and_env(spec, "review", self.ws, read_only=True,
                                           judge_backend="docker", arsenal_dir=self.arsenal)
        self.assertIn("opencode", command)
        self.assertIn(f"{self.ws}:/workspace:ro", command)
        with self.assertRaises(ValueError):
            build_command_and_env(spec, "review", self.ws, read_only=True)

    def test_real_dual_docker_full_round_pipeline_and_read_only_council(self):
        """Full round with Zone 1 builders, Layer 1 verifier, and Zone 2 Council all inside separate Docker containers."""
        from darkbox_foundry import live

        ws = self.ws
        runs = self.root / "runs"
        arsenal = self.arsenal
        ops = self.root / "ops"
        prof_b1 = self.root / "prof-b1"
        prof_b2 = self.root / "prof-b2"
        prof_j1 = self.root / "prof-j1"
        prof_j2 = self.root / "prof-j2"
        for d in (ws / "inbox", runs, ops, prof_b1, prof_b2, prof_j1, prof_j2):
            d.mkdir(parents=True, exist_ok=True)
        (prof_j1 / "judge_id.txt").write_text("Judge-Docker-1", encoding="utf-8")
        (prof_j2 / "judge_id.txt").write_text("Judge-Docker-2", encoding="utf-8")
        if os.geteuid() == 0:
            for d in (self.root, ws, ws / "inbox", arsenal, prof_b1, prof_b2, prof_j1, prof_j2):
                os.chmod(d, 0o777)

        # Linux binds writable Zone 1 outputs to the non-root caller. The
        # read-only Zone 2 checks below always require the sandbox UID.
        builder_uid = os.geteuid() if sys.platform == "linux" and os.geteuid() and os.getegid() else 10001
        z1_checks = (
            "import errno, os, pathlib, shutil, socket; "
            f"assert os.geteuid() == {builder_uid} != 0, ('unexpected builder UID', os.geteuid()); "
            "assert pathlib.Path('/.dockerenv').exists(); "
            f"assert socket.gethostname() != {HOST_HOSTNAME!r}; "
            "assert [n for _, n in socket.if_nameindex()] == ['lo']; "
            "assert shutil.which('codex') and shutil.which('claude'), 'vendor CLIs missing in sandbox image'; "
        )
        b1_script = (
            z1_checks
            + "pathlib.Path('/workspace/dual_calc.py').write_text("
            "'def sub(a, b): return a - b\\n', encoding='utf-8'); "
            "pathlib.Path('/workspace/inbox/r001_builder-docker-1.md').write_text("
            "'Builder-Docker-1 wrote dual_calc.py inside Docker Zone 1.\\nSTATUS: MISSION_COMPLETE\\n', encoding='utf-8'); "
            "print('builder1_ok')"
        )
        b2_script = (
            z1_checks
            + "pathlib.Path('/workspace/test_dual_calc.py').write_text("
            "'import unittest\\nfrom dual_calc import sub\\n"
            "class TestDualCalc(unittest.TestCase):\\n"
            "    def test_sub(self): self.assertEqual(sub(9, 4), 5)\\n', encoding='utf-8'); "
            "pathlib.Path('/workspace/inbox/r001_builder-docker-2.md').write_text("
            "'Builder-Docker-2 wrote test_dual_calc.py inside Docker Zone 1.\\nSTATUS: MISSION_COMPLETE\\n', encoding='utf-8'); "
            "print('builder2_ok')"
        )
        j_script = (
            "import errno, json, os, pathlib, socket, sys\n"
            "assert os.geteuid() == 10001\n"
            "assert pathlib.Path('/.dockerenv').exists()\n"
            f"assert socket.gethostname() != {HOST_HOSTNAME!r}\n"
            "assert pathlib.Path('/profile/judge_id.txt').read_text(encoding='utf-8').strip() == sys.argv[1]\n"
            "for target in ('/workspace/.ro_probe', '/arsenal/.ro_probe', '/profile/.ro_probe'):\n"
            "    try:\n"
            "        pathlib.Path(target).write_text('x', encoding='utf-8')\n"
            "    except OSError as exc:\n"
            "        assert exc.errno in (errno.EROFS, errno.EACCES), f'{target}: {exc}'\n"
            "    else:\n"
            "        raise AssertionError(f'{target} was writable in Zone 2 Docker enclave!')\n"
            "ok = (pathlib.Path('/workspace/dual_calc.py').is_file() and "
            "pathlib.Path('/workspace/test_dual_calc.py').is_file() and "
            "'builder-docker-1' in pathlib.Path('/workspace/BOARD.md').read_text(encoding='utf-8').lower())\n"
            "print(json.dumps({'pass': ok, 'score': 95 if ok else 15, 'blockers': [] if ok else ['missing files'], "
            "'strengths': ['dual-docker read-only enclave verified'], "
            "'summary': f'{sys.argv[1]}@{socket.gethostname()} read-only verified'}))\n"
        )

        builders = [
            AgentSpec("Builder-Docker-1", "custom", str(prof_b1), binary="python3", custom_args=["-c", b1_script, "{prompt}"]),
            AgentSpec("Builder-Docker-2", "custom", str(prof_b2), binary="python3", custom_args=["-c", b2_script, "{prompt}"]),
        ]
        judges = [
            AgentSpec("Judge-Docker-1", "custom", str(prof_j1), binary="python3", custom_args=["-c", j_script, "Judge-Docker-1", "{prompt}"]),
            AgentSpec("Judge-Docker-2", "custom", str(prof_j2), binary="python3", custom_args=["-c", j_script, "Judge-Docker-2", "{prompt}"]),
        ]

        res = run_foundry_loop(
            workspace_dir=ws,
            runs_archive_dir=runs,
            arsenal_dir=arsenal,
            ops_room_dir=ops,
            builders=builders,
            judges=judges,
            verify_cmd=["python3", "-m", "unittest", "discover", "-v"],
            run_title="Full Dual-Docker Pipeline Audit",
            max_rounds=1,
            consensus_quorum=2,
            pass_threshold=85,
            stagger_sec=0.0,
            backend="docker",
            judge_backend="docker",
            docker_image=DOCKER_IMAGE,
            docker_network="none",
            probe_capabilities=False,
        )
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["rounds_completed"], 1)
        self.assertIn("HYBRID_JUDGE_PASSED", res["stop_reason"])

        verdict = json.loads(sorted((ops / "verdicts").glob("*.json"))[-1].read_text(encoding="utf-8"))
        self.assertTrue(verdict["final_pass"], verdict)
        self.assertTrue(verdict["layer1"]["checks"]["verify_cmd_pass"])
        self.assertTrue(verdict["layer2"]["workspace_untouched"])
        self.assertEqual(verdict["layer2"]["pass_votes"], 2)
        summaries = {j["verdict"]["summary"] for j in verdict["layer2"]["judges"]}
        self.assertEqual(len(summaries), 2, f"Expected 2 distinct Zone 2 container hostnames: {summaries}")

        live_raw = (ops / "live_status.json").read_text(encoding="utf-8")
        self.assertNotIn("prof-", live_raw)
        snap = live.snapshot(ops)
        self.assertEqual(snap["phase"], "IDLE")
        self.assertEqual(len(snap["builders"]), 2)
        self.assertEqual(len(snap["judges"]), 2)
        self.assertTrue(all(j["read_only"] for j in snap["judges"]))


if __name__ == "__main__":
    unittest.main()

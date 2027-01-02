"""v0.4.7 audit regression tests: Docker read-only enclave 0700 staging, MCP resume_stage/P2, and doc/spec parity."""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from darkbox_foundry import adapters, advisor, judge, spec, web
from darkbox_foundry.adapters import (
    AgentSpec,
    ExecResult,
    _ENCLAVE_PROFILE_SKIP_DIRS,
    _needs_uid_10001_staging,
    _stage_enclave_tree,
    run_agent_local,
)
from darkbox_foundry.demo import prepare_demo

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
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


class TestDockerEnclaveStagingV047(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "POSIX permissions & symlinks")
    def test_enclave_staging_helpers_edge_cases(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-enclave-unit-") as td:
            root = pathlib.Path(td)
            open_dir = root / "open"
            open_dir.mkdir(mode=0o755)
            open_dir.chmod(0o755)
            f_open = open_dir / "a.txt"
            f_open.write_text("ok\n", encoding="utf-8")
            f_open.chmod(0o644)
            if os.geteuid() != 10001:
                self.assertFalse(_needs_uid_10001_staging(open_dir))

            priv_dir = root / "priv"
            priv_dir.mkdir(mode=0o700)
            priv_dir.chmod(0o700)
            (priv_dir / "cache").mkdir(mode=0o700)
            (priv_dir / "cache" / "skip.bin").write_bytes(b"123")
            data_f = priv_dir / "auth.json"
            data_f.write_text('{"k":1}\n', encoding="utf-8")
            data_f.chmod(0o600)
            exec_f = priv_dir / "run.sh"
            exec_f.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
            exec_f.chmod(0o700)
            outside = root / "outside.txt"
            outside.write_text("secret\n", encoding="utf-8")
            (priv_dir / "link.txt").symlink_to(outside)

            # Create a real Unix domain socket to prove staging skips special files cleanly.
            sock_path = priv_dir / "agent.sock"
            srv_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                srv_sock.bind(str(sock_path))
                if os.geteuid() != 10001:
                    self.assertTrue(
                        _needs_uid_10001_staging(
                            priv_dir, skip_dirs=_ENCLAVE_PROFILE_SKIP_DIRS, case_insensitive_skip=True
                        )
                    )
                staged = root / "staged"
                _stage_enclave_tree(
                    priv_dir, staged, skip_dirs=_ENCLAVE_PROFILE_SKIP_DIRS, case_insensitive_skip=True
                )
            finally:
                srv_sock.close()

            self.assertEqual((staged / "auth.json").stat().st_mode & 0o777, 0o644)
            self.assertEqual((staged / "run.sh").stat().st_mode & 0o777, 0o755)
            self.assertTrue((staged / "link.txt").is_symlink())
            self.assertEqual(os.readlink(staged / "link.txt"), str(outside))
            self.assertFalse((staged / "cache").exists())
            self.assertFalse((staged / "agent.sock").exists())
            # Source host modes untouched
            self.assertEqual(priv_dir.stat().st_mode & 0o777, 0o700)
            self.assertEqual(data_f.stat().st_mode & 0o777, 0o600)
            self.assertEqual(exec_f.stat().st_mode & 0o777, 0o700)

    def test_enclave_refuses_host_home_and_cleans_up_on_error(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-enclave-err-") as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            ws.mkdir(mode=0o700)
            home_spec = AgentSpec("Judge-Home", "codex", str(pathlib.Path.home()))
            with self.assertRaises(ValueError) as ctx:
                run_agent_local(
                    home_spec, "audit", ws, read_only=True, judge_backend="docker", docker_image=DOCKER_IMAGE
                )
            self.assertIn("$HOME", str(ctx.exception))

            # Verify staging directory is always removed if Popen raises OSError
            prof = root / "prof"
            prof.mkdir(mode=0o700)
            (ws / "a.py").write_text("x = 1\n", encoding="utf-8")
            (ws / "a.py").chmod(0o600)
            created_dirs: list[pathlib.Path] = []
            real_mkdtemp = tempfile.mkdtemp

            def track_mkdtemp(*args, **kwargs):
                p = real_mkdtemp(*args, **kwargs)
                created_dirs.append(pathlib.Path(p))
                return p

            spec_ok = AgentSpec("Judge-Err", "custom", str(prof), binary="python3", custom_args=["-V"])
            with (
                patch("darkbox_foundry.adapters.tempfile.mkdtemp", side_effect=track_mkdtemp),
                patch("darkbox_foundry.adapters.subprocess.Popen", side_effect=OSError("docker unavailable")),
            ):
                with self.assertRaises(OSError):
                    run_agent_local(
                        spec_ok, "audit", ws, read_only=True, judge_backend="docker", docker_image=DOCKER_IMAGE
                    )
            for d in created_dirs:
                self.assertFalse(d.exists(), f"Leaked enclave staging dir: {d}")

    @unittest.skipUnless(os.name == "posix", "POSIX UID 10001 permissions")
    def test_real_docker_enclave_reads_owner_only_0700_workspace_profile_and_arsenal(self) -> None:
        ready, reason = _docker_sandbox_ready()
        if not ready:
            self.skipTest(reason)

        with tempfile.TemporaryDirectory(prefix="foundry-enclave-real-") as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            prof = root / "prof"
            ars = root / "ars"
            ops = root / "ops"
            for d in (ws, prof, ars, ops):
                d.mkdir(mode=0o700)
                d.chmod(0o700)
            (ws / "app.py").write_text("ANSWER = 42\n", encoding="utf-8")
            (ws / "app.py").chmod(0o600)
            (ws / "README.md").write_text("# Private Workspace\n", encoding="utf-8")
            (ws / "README.md").chmod(0o600)
            (prof / "auth.json").write_text('{"token":"judge_slot_ready"}\n', encoding="utf-8")
            (prof / "auth.json").chmod(0o600)
            (prof / "cache").mkdir(mode=0o700)
            (prof / "cache" / "heavy.tmp").write_text("skip-me\n", encoding="utf-8")
            (ars / "CATALOG.md").write_text("# Arsenal\n", encoding="utf-8")
            (ars / "CATALOG.md").chmod(0o600)

            probe_script = (
                "import errno, json, os, pathlib\n"
                "assert os.geteuid() == 10001\n"
                "assert 'ANSWER = 42' in pathlib.Path('/workspace/app.py').read_text(encoding='utf-8')\n"
                "assert 'judge_slot_ready' in pathlib.Path('/profile/auth.json').read_text(encoding='utf-8')\n"
                "assert not pathlib.Path('/profile/cache/heavy.tmp').exists()\n"
                "assert '# Arsenal' in pathlib.Path('/arsenal/CATALOG.md').read_text(encoding='utf-8')\n"
                "for target in ('/workspace/.ro', '/profile/.ro', '/arsenal/.ro'):\n"
                "    try:\n"
                "        pathlib.Path(target).write_text('no', encoding='utf-8')\n"
                "    except OSError as exc:\n"
                "        assert exc.errno in (errno.EROFS, errno.EACCES)\n"
                "    else:\n"
                "        raise AssertionError(target)\n"
                "print(json.dumps({'pass': True, 'score': 96, 'blockers': [], 'advisories': ['Optional polish'], "
                "'strengths': ['UID 10001 read-only enclave verified on 0700 trees'], 'summary': '0700 enclave ok'}))\n"
            )
            j_spec = AgentSpec("Judge-Priv", "custom", str(prof), binary="python3", custom_args=["-c", probe_script])
            res = judge.run_hybrid_judge(
                ws, ops, [j_spec],
                verify_cmd=["python3", "-c", "import app; assert app.ANSWER == 42"],
                judge_backend="docker",
                docker_image=DOCKER_IMAGE,
                docker_network="none",
                arsenal_dir=ars,
                mode="council",
            )
            self.assertTrue(res["final_pass"], res)
            self.assertTrue(res["layer2"]["workspace_untouched"])
            self.assertEqual(res["layer2"]["advisories"], ["[Judge-Priv] Optional polish"])
            artifact = ws / "dist" / "bundle"
            artifact.parent.mkdir()
            artifact.write_bytes(b"release")
            advisor_probe = AgentSpec(
                "Advisor", "custom", str(prof), binary="python3",
                custom_args=["-c", "import pathlib, errno, os\n"
                             "assert os.geteuid() == 10001\n"
                             "artifact = pathlib.Path('dist/bundle')\n"
                             "assert artifact.read_bytes() == b'release'\n"
                             "try: artifact.write_bytes(b'changed')\n"
                             "except OSError as e: assert e.errno in (errno.EROFS, errno.EACCES)\n"
                             "else: raise AssertionError('writable mount')\n"
                             "print('read-only artifact verified')"])
            reply = advisor.advise("Inspect release", {}, ws, advisor_probe, DOCKER_IMAGE, "none",
                                   judge_backend="docker", arsenal_dir=ars)
            self.assertEqual(reply, "read-only artifact verified")
            self.assertEqual(artifact.read_bytes(), b"release")
            # Host 0700/0600 permissions must remain untouched
            self.assertEqual(ws.stat().st_mode & 0o777, 0o700)
            self.assertEqual((ws / "app.py").stat().st_mode & 0o777, 0o600)
            self.assertEqual(prof.stat().st_mode & 0o777, 0o700)
            self.assertEqual((prof / "auth.json").stat().st_mode & 0o777, 0o600)
            self.assertEqual(ars.stat().st_mode & 0o777, 0o700)


class TestMCPResumeStageAndP2V047(unittest.TestCase):
    def test_mcp_status_resume_stage_and_verdict_advisories_redaction(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-mcp-v047-") as td:
            root = pathlib.Path(td)
            opts = prepare_demo(root / "demo")
            ops = opts["ops_room_dir"]
            from darkbox_foundry.sandbox import _write_pause_checkpoint

            (ops / "PAUSE_FOUNDRY").write_text("paused_from_hud\n", encoding="utf-8")
            _write_pause_checkpoint(
                ops, "layer1_council", 1, 1,
                [{"agent": "Agent-Codex", "adapter": "codex", "ok": True, "rc": 0}],
            )
            fake_tok = "ghp_" + "Z" * 30
            verdicts_dir = ops / "verdicts"
            verdicts_dir.mkdir(parents=True, exist_ok=True)
            (verdicts_dir / "verdict_99999999_999999_council.json").write_text(
                json.dumps({
                    "ok": True,
                    "mode": "council",
                    "final_pass": True,
                    "final_score": 93.0,
                    "layer1": {"pass": True, "score": 100, "checks": {}},
                    "layer2": {
                        "pass_votes": 2,
                        "judges_total": 2,
                        "blockers": [],
                        "advisories": [f"[Judge-1] Minor polish near {fake_tok}"],
                    },
                }),
                encoding="utf-8",
            )

            called_judges = []

            def fake_exec(sp, prompt, cwd, **kw):
                called_judges.append((sp.id, bool(kw.get("read_only"))))
                return ExecResult(
                    True, 0,
                    json.dumps({
                        "pass": True, "score": 95, "blockers": [],
                        "advisories": ["Keep spacing tidy"], "strengths": ["ok"], "summary": "Resumed ok",
                    }),
                    "", 0.02, False, [],
                )

            srv_opts = dict(opts, backend="local", judge_backend="host", executor=fake_exec)
            with web.create_hud_server(host="127.0.0.1", port=0, **srv_opts) as srv:
                th = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
                th.start()
                try:
                    # 1. darkbox_status exposes resume_stage="layer1_council" while paused
                    st_resp = srv.mcp.dispatch({
                        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                        "params": {"name": "darkbox_status", "arguments": {}},
                    })
                    self.assertFalse(st_resp["result"]["isError"], st_resp)
                    st_data = json.loads(st_resp["result"]["content"][0]["text"])
                    self.assertTrue(st_data["paused"])
                    self.assertEqual(st_data["resume_stage"], "layer1_council")

                    # 2. darkbox_read_verdict preserves P2 advisories and redacts secrets
                    v_resp = srv.mcp.dispatch({
                        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
                        "params": {"name": "darkbox_read_verdict", "arguments": {}},
                    })
                    self.assertFalse(v_resp["result"]["isError"], v_resp)
                    v_text = v_resp["result"]["content"][0]["text"]
                    self.assertNotIn(fake_tok, v_text)
                    v_data = json.loads(v_text)
                    self.assertEqual(len(v_data["layer2"]["advisories"]), 1)
                    self.assertIn("[redacted]", v_data["layer2"]["advisories"][0])

                    # 3. darkbox_run_control(action="resume") resumes straight into layer1_council
                    r_resp = srv.mcp.dispatch({
                        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                        "params": {"name": "darkbox_run_control", "arguments": {"action": "resume"}},
                    })
                    self.assertFalse(r_resp["result"]["isError"], r_resp)
                    r_data = json.loads(r_resp["result"]["content"][0]["text"])
                    self.assertTrue(r_data["ok"])
                    self.assertEqual(r_data["resumed_stage"], "layer1_council")
                    self.assertTrue(r_data["judge_started"])

                    deadline = time.time() + 10
                    while time.time() < deadline:
                        if called_judges and not (ops / "pause_checkpoint.json").exists():
                            break
                        time.sleep(0.05)
                    self.assertTrue(any(ro for _, ro in called_judges))
                finally:
                    srv.shutdown()
                    th.join(timeout=5)


class TestV047DocsAndSpecParity(unittest.TestCase):
    def test_security_model_readmes_installer_and_spec_match_v047(self) -> None:
        readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        readme_vi = (REPO_ROOT / "README.vi.md").read_text(encoding="utf-8")
        sec_md = (REPO_ROOT / "docs" / "SECURITY_MODEL.md").read_text(encoding="utf-8")
        inst_sh = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")

        self.assertLessEqual(len(readme_en.splitlines()), 350)
        self.assertLessEqual(len(readme_vi.splitlines()), 350)

        # No stale "empty scratch" Command Advisor descriptions
        self.assertNotIn("empty scratch dir", readme_en.lower())
        self.assertNotIn("empty scratch directory", sec_md.lower())
        self.assertNotIn("empty disposable scratch directory", sec_md.lower())
        self.assertIn("# DarkBox Foundry v0.4.7", sec_md)
        self.assertIn("ADVISOR_READONLY_VIOLATION", sec_md)
        self.assertIn("download_remote_arsenal_skills()", sec_md)

        # README VI mentions read-only code inspection + P0/P1 vs P2 + Pause->Resume checkpoint
        self.assertIn("SHA-256", readme_vi)
        self.assertIn("layer1_council", readme_vi)
        self.assertIn("P0/P1", readme_vi)
        self.assertIn("P2", readme_vi)

        # Installer matches canonical claude auth login + CLAUDE_CONFIG_DIR
        self.assertIn("claude auth login", inst_sh)
        self.assertIn("CLAUDE_CONFIG_DIR", inst_sh)

        # Compact foundry spec covers v0.4.7 capabilities
        self.assertIn("advisories", spec.render_spec("judge"))
        self.assertIn("resume_stage", spec.render_spec("judge"))
        self.assertIn("secret_git_gate.py", spec.render_spec("skills"))
        self.assertIn("ui_viewport_gate.py", spec.render_spec("skills"))
        self.assertIn("CATALOG.md", spec.render_spec("ssh"))


if __name__ == "__main__":
    unittest.main()

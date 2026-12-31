"""Regression tests for Grok email/quota telemetry, existing-project import, and SSH cache filtering."""
from __future__ import annotations

import http.client
import io
import json
import os
import pathlib
import tarfile
import tempfile
import threading
import unittest
from unittest import mock

from darkbox_foundry.accounts import collect_accounts_state, profile_email
from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.judge import detect_verify_cmd, run_layer1_checks
from darkbox_foundry.quota import agent_quota, read_grok_quota
from darkbox_foundry.remote_workspace import download_round, upload_round
from darkbox_foundry.ssh_backend import SSHConfig
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import import_project, init_workspace


class GrokEmailAndQuotaTests(unittest.TestCase):
    def test_grok_nested_auth_email_detected(self):
        with tempfile.TemporaryDirectory() as td:
            prof = pathlib.Path(td) / "grok-slot"
            (prof / ".grok").mkdir(parents=True)
            (prof / ".grok" / "auth.json").write_text(
                json.dumps({
                    "https://auth.x.ai::11111111-2222-3333-4444-555555555555": {
                        "email": "grok-builder@example.com",
                        "user_id": "uid-123",
                        "key": "not-a-real-key",
                    }
                }),
                encoding="utf-8",
            )
            self.assertEqual(profile_email("grok", prof), "grok-builder@example.com")

    def test_custom_isolated_profile_marks_vendor_connected_and_counts_slots(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            empty_home = root / "empty-home"
            empty_home.mkdir()
            custom_root = root / "custom-profiles"
            p1 = custom_root / "codex-slot-a"
            p2 = custom_root / "codex-slot-b"
            p1.mkdir(parents=True)
            p2.mkdir(parents=True)
            (p1 / "auth.json").write_text(json.dumps({"email": "slot-a@example.com"}), encoding="utf-8")
            (p2 / "auth.json").write_text(json.dumps({"email": "slot-b@example.com"}), encoding="utf-8")
            b1 = AgentSpec("A1", "codex", profile_dirs=[str(p1), str(p2)], model="gpt-6.3-astra")
            state = collect_accounts_state(
                builders=[b1], judges=[], copilot=None,
                backend="ssh", judge_backend="host",
                home_dir=empty_home, profiles_root=empty_home / ".darkbox-profiles",
            )
            codex = next(v for v in state["vendors"] if v["adapter"] == "codex")
            self.assertTrue(codex["connected"])
            self.assertEqual(codex["status"], "connected")
            self.assertEqual(codex["isolated_profile_count"], 2)

    def test_read_grok_quota_and_agent_quota_routing(self):
        with tempfile.TemporaryDirectory() as td:
            prof = pathlib.Path(td) / "grok-slot"
            prof.mkdir()
            (prof / "quota_live.json").write_text(
                json.dumps({
                    "credit_usage_percent": 44.0,
                    "week_reset": "2027-01-01T03:49:40.965+00:00",
                    "subscription_tier": "SuperGrok",
                }),
                encoding="utf-8",
            )
            q = read_grok_quota(prof)
            self.assertEqual(q["source"], "grok")
            self.assertEqual(q["weekly_remaining_pct"], 56.0)
            self.assertEqual(q["weekly_resets_at"], 1798775380)

            spec = AgentSpec(id="Agent-Grok", adapter="grok", profile_dir=str(prof), model="grok-4.7")
            aq = agent_quota(spec)
            self.assertEqual(aq["source"], "grok")
            self.assertEqual(aq["weekly_remaining_pct"], 56.0)

    def test_read_grok_quota_explicit_week_pct_and_env_override(self):
        with tempfile.TemporaryDirectory() as td:
            qf = pathlib.Path(td) / "grok_override.json"
            qf.write_text(json.dumps({"week_pct": 72.5, "week_reset": 1800000000}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"FOUNDRY_GROK_QUOTA_FILE": str(qf)}):
                q = read_grok_quota(None)
            self.assertEqual(q["source"], "grok")
            self.assertEqual(q["weekly_remaining_pct"], 72.5)
            self.assertEqual(q["weekly_resets_at"], 1800000000)


class ImportExistingProjectTests(unittest.TestCase):
    def test_import_local_folder_preserves_brain_skips_secrets_and_caches(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "workspace"
            runs = root / "runs"
            ars = root / "arsenal"
            init_workspace(ws, runs, ars, run_title="Old Active Project")
            (ws / "old.txt").write_text("keep-in-archive\n", encoding="utf-8")

            src = root / "existing-app"
            src.mkdir()
            (src / "app.py").write_text("print('hello')\n", encoding="utf-8")
            (src / "PROJECT_BRAIN.md").write_text("# Existing Brain\nVerified feature X\n", encoding="utf-8")
            (src / ".env").write_text("API_SECRET=should-never-copy\n", encoding="utf-8")
            (src / ".env.example").write_text("API_SECRET=\n", encoding="utf-8")
            (src / "node_modules" / "pkg").mkdir(parents=True)
            (src / "node_modules" / "pkg" / "index.js").write_text("x=1\n", encoding="utf-8")
            (src / ".venv" / "bin").mkdir(parents=True)
            (src / ".venv" / "bin" / "python").write_text("bin\n", encoding="utf-8")

            res = import_project(ws, runs, ars, str(src), archive_label="old_active", run_title="Existing App")
            self.assertTrue(res["ok"])
            self.assertTrue(res["imported"])
            self.assertEqual(res["source_kind"], "local")
            self.assertTrue(pathlib.Path(res["archived_to"]).is_dir())
            self.assertTrue((pathlib.Path(res["archived_to"]) / "old.txt").is_file())

            self.assertTrue((ws / "app.py").is_file())
            self.assertTrue((ws / ".env.example").is_file())
            self.assertFalse((ws / ".env").exists())
            self.assertFalse((ws / "node_modules").exists())
            self.assertFalse((ws / ".venv").exists())
            self.assertIn("Verified feature X", (ws / "PROJECT_BRAIN.md").read_text(encoding="utf-8"))
            self.assertIn("Existing App", (ws / "BOARD.md").read_text(encoding="utf-8"))

    def test_import_rejects_unsafe_sources_without_touching_workspace(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "workspace"
            runs = root / "runs"
            ars = root / "arsenal"
            init_workspace(ws, runs, ars, run_title="Keep Safe")
            (ws / "precious.txt").write_text("intact\n", encoding="utf-8")

            priv_ip = ".".join(("192", "168", "1", "10"))
            bad_sources = [
                "file:///etc/passwd",
                "ssh://git@example.com/org/repo.git",
                "https://user:pass@example.com/org/repo.git",
                "https://127.0.0.1/org/repo.git",
                f"https://{priv_ip}/org/repo.git",
                "https://localhost/org/repo.git",
                str(root / "does-not-exist"),
                str(pathlib.Path.home()),
                str(ws),
            ]
            for bad in bad_sources:
                with self.assertRaises(ValueError, msg=f"Should reject {bad}"):
                    import_project(ws, runs, ars, bad, run_title="Bad")
            self.assertEqual((ws / "precious.txt").read_text(encoding="utf-8"), "intact\n")
            self.assertEqual(list(runs.iterdir()), [])

    def test_web_api_and_mcp_import_project(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "workspace"
            runs = root / "runs"
            ars = root / "arsenal"
            ops = root / "ops"
            init_workspace(ws, runs, ars, run_title="Initial")

            src = root / "my-repo"
            src.mkdir()
            (src / "main.py").write_text("x = 42\n", encoding="utf-8")
            (src / ".env").write_text("SECRET=123\n", encoding="utf-8")

            b1 = AgentSpec("A1", "codex", str(root / "p1"), model="gpt-6.3-astra")
            b2 = AgentSpec("A2", "agy", str(root / "p2"), model="gemini-4-neon-xhigh")
            srv = create_hud_server(
                host="127.0.0.1", port=0, name="Import Test", backend="local",
                workspace_dir=ws, runs_archive_dir=runs, arsenal_dir=ars, ops_room_dir=ops,
                builders=[b1, b2], judges=[], mcp_token="test-token-1234567890abcdef1234567890abcd",
            )
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                port = srv.server_port
                # Test MCP darkbox_projects(action="import")
                req = {
                    "jsonrpc": "2.0", "id": 1, "method": "tools/call",
                    "params": {
                        "name": "darkbox_projects",
                        "arguments": {"action": "import", "title": "My Imported Repo", "source": str(src)},
                    },
                }
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
                conn.request(
                    "POST", "/mcp", json.dumps(req),
                    {"Content-Type": "application/json", "Authorization": "Bearer test-token-1234567890abcdef1234567890abcd"},
                )
                resp = conn.getresponse()
                body = json.loads(resp.read().decode("utf-8"))
                conn.close()
                self.assertEqual(resp.status, 200)
                self.assertFalse(body["result"]["isError"])
                payload = json.loads(body["result"]["content"][0]["text"])
                self.assertTrue(payload["imported"])
                self.assertEqual(payload["source_kind"], "local")
                self.assertTrue((ws / "main.py").is_file())
                self.assertFalse((ws / ".env").exists())
            finally:
                srv.shutdown()
                th.join(timeout=5)
                srv.server_close()


class RemoteWorkspaceCacheSkipTests(unittest.TestCase):
    def test_download_round_skips_cache_symlinks_but_rejects_source_symlinks(self):
        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td) / "ws"
            ws.mkdir()
            cfg = SSHConfig(host="example.org", user="foundry", remote_workspace="/workspace/round-1")

            # Archive with a regular source file + symlink inside .venv (must be ignored!)
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as tf:
                ti = tarfile.TarInfo("app.py")
                data = b"ok = True\n"
                ti.size = len(data)
                tf.addfile(ti, io.BytesIO(data))
                sym = tarfile.TarInfo(".venv/bin/python")
                sym.type = tarfile.SYMTYPE
                sym.linkname = "/usr/bin/python3"
                tf.addfile(sym)
            good_tar = buf.getvalue()

            def fake_run_ok(argv, stdout=None, **kw):
                stdout.write(good_tar)
                return mock.Mock(returncode=0)

            with mock.patch("darkbox_foundry.remote_workspace.subprocess.run", side_effect=fake_run_ok):
                download_round(cfg, ws, {})
            self.assertEqual((ws / "app.py").read_text(encoding="utf-8"), "ok = True\n")
            self.assertFalse((ws / ".venv").exists())

            # Archive with a malicious symlink in source code (must STILL be rejected!)
            bad_buf = io.BytesIO()
            with tarfile.open(fileobj=bad_buf, mode="w") as tf:
                sym2 = tarfile.TarInfo("evil_link.txt")
                sym2.type = tarfile.SYMTYPE
                sym2.linkname = "/etc/passwd"
                tf.addfile(sym2)
            bad_tar = bad_buf.getvalue()

            def fake_run_bad(argv, stdout=None, **kw):
                stdout.write(bad_tar)
                return mock.Mock(returncode=0)

            with mock.patch("darkbox_foundry.remote_workspace.subprocess.run", side_effect=fake_run_bad):
                with self.assertRaises(ValueError):
                    download_round(cfg, ws, {})


class AutoVerifyAndSSHLayer1Tests(unittest.TestCase):
    def test_detect_verify_cmd_covers_stacks_and_empty_workspace(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            # Empty workspace -> None (never fake-pass)
            empty = root / "empty"
            empty.mkdir()
            (empty / "BOARD.md").write_text("# Board\n", encoding="utf-8")
            self.assertIsNone(detect_verify_cmd(empty))

            # Python unittest under tests/
            py_ws = root / "py"
            (py_ws / "tests").mkdir(parents=True)
            (py_ws / "tests" / "test_ok.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_one(self): self.assertEqual(1, 1)\n",
                encoding="utf-8",
            )
            self.assertEqual(detect_verify_cmd(py_ws), ["python3", "-m", "unittest", "discover", "-s", "tests", "-q"])

            # Layer 1 auto-detects and awards 100/100 without manual foundry.toml verify_cmd!
            l1 = run_layer1_checks(py_ws, verify_cmd=None, backend="local", judge_backend="host")
            self.assertTrue(l1["pass"])
            self.assertEqual(l1["score"], 100)
            self.assertTrue(l1["verification"]["auto_detected"])
            self.assertEqual(l1["verification"]["status"], "passed")

            # Rust Cargo.toml
            rs_ws = root / "rs"
            rs_ws.mkdir()
            (rs_ws / "Cargo.toml").write_text('[package]\nname = "demo"\n', encoding="utf-8")
            self.assertEqual(detect_verify_cmd(rs_ws), ["cargo", "test"])

            # Go go.mod + *_test.go
            go_ws = root / "go"
            go_ws.mkdir()
            (go_ws / "go.mod").write_text("module example.com/demo\n", encoding="utf-8")
            (go_ws / "main_test.go").write_text("package main\n", encoding="utf-8")
            self.assertEqual(detect_verify_cmd(go_ws), ["go", "test", "./..."])

            # Node package.json real script vs default placeholder
            js_ws = root / "js"
            js_ws.mkdir()
            (js_ws / "package.json").write_text(json.dumps({"scripts": {"test": "echo \"Error: no test specified\" && exit 1"}}), encoding="utf-8")
            self.assertIsNone(detect_verify_cmd(js_ws))
            (js_ws / "package.json").write_text(json.dumps({"scripts": {"test": "vitest run"}}), encoding="utf-8")
            self.assertEqual(detect_verify_cmd(js_ws), ["npm", "test"])

    def test_ssh_backend_layer1_uses_ssh_not_docker_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td) / "ws"
            (ws / "tests").mkdir(parents=True)
            (ws / "tests" / "test_ok.py").write_text("import unittest\n", encoding="utf-8")
            cfg = SSHConfig(host="example.org", user="foundry", remote_workspace="/workspace")
            remote_cfg = SSHConfig(host="example.org", user="foundry", remote_workspace="/workspace/round-abc")

            seen_argvs = []

            def fake_subproc(argv, **kw):
                seen_argvs.append(list(argv))
                return mock.Mock(returncode=0, stdout="Ran 1 test in 0.01s\nOK\n", stderr="")

            with mock.patch("darkbox_foundry.remote_workspace.upload_round", return_value=remote_cfg), \
                 mock.patch("darkbox_foundry.judge.subprocess.run", side_effect=fake_subproc):
                l1 = run_layer1_checks(ws, verify_cmd=None, backend="ssh", judge_backend="host", ssh_config=cfg)

            self.assertTrue(l1["pass"])
            self.assertEqual(l1["score"], 100)
            self.assertEqual(l1["verification"]["backend"], "ssh")
            self.assertTrue(l1["verification"]["auto_detected"])
            self.assertTrue(seen_argvs, "Expected SSH command invocation")
            self.assertNotEqual(seen_argvs[0][0], "docker")
            self.assertTrue(any("rm -rf /workspace/round-abc" in " ".join(a) for a in seen_argvs))

    def test_hud_locks_vendor_badges_1step_switch_1line_accounts_and_verify_input(self):
        from darkbox_foundry.hud import HUD_HTML

        # Hard-Gate UI regression locks for human-caught UX fixes:
        self.assertIn("vendor-pill", HUD_HTML)
        self.assertIn("model-chip", HUD_HTML)
        self.assertIn("$('runSelect').onchange=()=>openSwitchModal();", HUD_HTML)
        self.assertNotIn('<button id="switchBtn">', HUD_HTML)
        self.assertIn('class="slot-actions"', HUD_HTML)
        self.assertIn('data-slot-assign', HUD_HTML)
        self.assertIn('+ Add Account', HUD_HTML)
        self.assertNotIn('data-peer-delta', HUD_HTML)
        self.assertIn('id="projectSource"', HUD_HTML)
        self.assertIn('id="projectVerify"', HUD_HTML)


if __name__ == "__main__":
    unittest.main()

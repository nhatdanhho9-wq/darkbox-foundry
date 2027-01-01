"""Unit & integration tests for 3-Layer Pluggable Environments, Custom Tools & Packs."""
from __future__ import annotations

import pathlib
import re
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from darkbox_foundry.adapters import AgentSpec, ExecResult, build_command_and_env
from darkbox_foundry.capabilities import (
    EnvironmentConfig,
    ToolSpec,
    discover_capabilities,
    list_available_packs,
    load_pack_file,
    merge_pack_config,
    normalize_mount_spec,
    parse_environment_config,
    parse_tool_specs,
    probe_tool,
    render_capability_prompt_summary,
    write_capability_map,
)
from darkbox_foundry.sandbox import run_foundry_loop
from darkbox_foundry.skill_sync import sync_all_profiles
from darkbox_foundry.workspace import init_workspace, merge_inbox_and_commit, switch_run

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestCapabilitiesAndEnvironment(unittest.TestCase):
    def test_environment_docker_flags_gpu_mounts_ports_hosts_env(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            cfg_dir = root / "cfg"
            cfg_dir.mkdir()
            env_cfg = EnvironmentConfig(
                gpu=True,
                extra_mounts=["./fixtures:/fixtures:ro", "cargo-cache:/cargo:rw"],
                extra_ports=["8080:8080", "127.0.0.1:5173:5173"],
                extra_hosts=["host.docker.internal:host-gateway"],
                extra_env={"CUDA_VISIBLE_DEVICES": "0", "RUST_BACKTRACE": "1", "HOME": "/should_not_override"},
                extra_skill_dirs=["./extra_skills"],
            )
            spec = AgentSpec("c1", "codex", str(root / "p_codex"), model="gpt-6.3-astra")
            dcmd, _ = build_command_and_env(
                spec,
                "build app",
                root / "ws",
                read_only=False,
                arsenal_dir=root / "arsenal",
                backend="docker",
                env_config=env_cfg,
                config_dir=cfg_dir,
            )
            self.assertEqual(dcmd[:3], ["docker", "run", "--rm"])
            gpu_idx = dcmd.index("--gpus")
            self.assertEqual(dcmd[gpu_idx + 1], "all")
            expected_mount = f"{(cfg_dir / 'fixtures').resolve()}:/fixtures:ro"
            self.assertIn(expected_mount, dcmd)
            self.assertIn("cargo-cache:/cargo:rw", dcmd)
            self.assertIn("8080:8080", dcmd)
            self.assertIn("127.0.0.1:5173:5173", dcmd)
            self.assertIn("host.docker.internal:host-gateway", dcmd)
            self.assertIn("CUDA_VISIBLE_DEVICES=0", dcmd)
            self.assertIn("RUST_BACKTRACE=1", dcmd)
            self.assertNotIn("HOME=/should_not_override", dcmd)
            self.assertIn("HOME=/tmp/foundry-no-oauth", dcmd)
            self.assertIn("FOUNDRY_OAUTH_MOUNT=denied", dcmd)
            self.assertIn(f"{(root / 'arsenal').resolve()}:/arsenal:ro", dcmd)

            dcmd_optin, _ = build_command_and_env(
                spec,
                "build app",
                root / "ws",
                read_only=False,
                arsenal_dir=root / "arsenal",
                backend="docker",
                allow_oauth_egress=True,
                env_config=env_cfg,
                config_dir=cfg_dir,
            )
            self.assertIn("HOME=/profile", dcmd_optin)

            # Zone 2 read-only judge stays on host (not Docker) and keeps isolated HOME
            jcmd, jenv = build_command_and_env(
                spec,
                "audit",
                root / "ops",
                read_only=True,
                backend="docker",
                env_config=env_cfg,
                config_dir=cfg_dir,
            )
            self.assertNotEqual(jcmd[0], "docker")
            self.assertEqual(jenv["CUDA_VISIBLE_DEVICES"], "0")
            self.assertEqual(jenv["HOME"], str((root / "p_codex").resolve()))

    def test_environment_local_mode_injects_extra_env_preserves_home(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("a1", "agy", str(root / "p_agy"), model="gemini-4-neon-xhigh")
            env_cfg = parse_environment_config({
                "environment": {
                    "gpu": False,
                    "extra_env": {"FOO_MODE": "strict", "HOME": "/tmp/evil"},
                }
            })
            cmd, env = build_command_and_env(spec, "hi", root / "ws", backend="local", env_config=env_cfg)
            self.assertEqual(cmd[0], "agy")
            self.assertEqual(env["FOO_MODE"], "strict")
            self.assertEqual(env["HOME"], str((root / "p_agy").resolve()))

    def test_probe_tool_online_offline_and_http_fallback(self) -> None:
        ok_tool = ToolSpec(
            name="py-ok",
            kind="cli",
            check_cmd=f'"{sys.executable}" -c "print(\'ready-312\')"',
            description="Healthy tool check",
        )
        r_ok = probe_tool(ok_tool)
        self.assertEqual(r_ok["status"], "online")
        self.assertIn("ready-312", r_ok["detail"])

        bad_tool = ToolSpec(
            name="py-fail",
            kind="cli",
            check_cmd=f'"{sys.executable}" -c "import sys; sys.stderr.write(\'down\\n\'); sys.exit(2)"',
            description="Failing tool check",
        )
        r_bad = probe_tool(bad_tool)
        self.assertEqual(r_bad["status"], "offline")
        self.assertIn("down", r_bad["detail"])

        # Real HTTP endpoint probe (without check_cmd)
        class OkHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")

        srv = HTTPServer(("127.0.0.1", 0), OkHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
        t.start()
        try:
            http_tool = ToolSpec(name="local-api", kind="http", endpoint=f"http://127.0.0.1:{port}/health")
            r_http = probe_tool(http_tool)
            self.assertEqual(r_http["status"], "online")
            self.assertEqual(r_http["detail"], "HTTP 200")
        finally:
            srv.shutdown()
            srv.server_close()

        r_closed = probe_tool(ToolSpec(name="local-api", kind="http", endpoint=f"http://127.0.0.1:{port}/health"))
        self.assertEqual(r_closed["status"], "offline")

        # PATH fallback
        r_path = probe_tool(
            ToolSpec(name="my-custom-bin", kind="cli"),
            which_fn=lambda b: "/usr/local/bin/my-custom-bin" if b == "my-custom-bin" else None,
        )
        self.assertEqual(r_path["status"], "online")
        self.assertEqual(r_path["detail"], "/usr/local/bin/my-custom-bin")

    def test_discover_capabilities_writes_capability_map_and_redacts_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws, ars = root / "ws", root / "arsenal"
            (ars / "bin").mkdir(parents=True)
            (ars / "bin" / "fast-lint").write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
            (ars / "skills" / "triage").mkdir(parents=True)
            (ars / "skills" / "triage" / "SKILL.md").write_text("# Triage\n", encoding="utf-8")

            env_cfg = EnvironmentConfig(
                gpu=True,
                extra_ports=["8000:8000"],
                extra_env={"RUST_BACKTRACE": "1", "SERVICE_API_TOKEN": "super-secret-value"},
            )
            tools = [
                ToolSpec("python-check", "cli", "", f'"{sys.executable}" --version', "Python runtime"),
                ToolSpec("missing-svc", "http", "http://127.0.0.1:9", f'"{sys.executable}" -c "raise SystemExit(1)"', "Offline service"),
            ]
            cap = discover_capabilities(
                workspace_dir=ws,
                arsenal_dir=ars,
                env_config=env_cfg,
                tools=tools,
                which_fn=lambda b: f"/usr/bin/{b}" if b in ("python3", "git") else None,
                probe_versions=False,
            )
            self.assertEqual(cap["tools_online"], 1)
            self.assertEqual(cap["tools_total"], 2)
            self.assertEqual(cap["environment"]["extra_env_preview"]["RUST_BACKTRACE"], "1")
            self.assertEqual(cap["environment"]["extra_env_preview"]["SERVICE_API_TOKEN"], "<redacted>")
            self.assertEqual(cap["arsenal"]["bin"], ["fast-lint"])
            self.assertEqual(cap["arsenal"]["skills"], ["triage"])

            out_md = write_capability_map(ws, cap)
            self.assertTrue(out_md.is_file())
            md_text = out_md.read_text(encoding="utf-8")
            self.assertIn("# Capability Map", md_text)
            self.assertIn("`python-check`", md_text)
            self.assertIn("**ONLINE**", md_text)
            self.assertIn("**OFFLINE**", md_text)
            self.assertIn("`RUST_BACKTRACE=1`", md_text)
            self.assertIn("`SERVICE_API_TOKEN=<redacted>`", md_text)
            self.assertNotIn("super-secret-value", md_text)

            summary = render_capability_prompt_summary(cap, max_chars=900)
            self.assertLessEqual(len(summary), 900)
            self.assertIn("CAPABILITY_MAP.md", summary)
            self.assertIn("[ONLINE] python-check", summary)
            self.assertIn("[OFFLINE] missing-svc", summary)
            self.assertIn("GPU=--gpus all", summary)

    def test_skill_sync_includes_extra_skill_dirs_across_all_vendors(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            cfg_dir = root / "project"
            core_sk = cfg_dir / "skills" / "core-skill"
            extra_sk = cfg_dir / "team_skills" / "gpu-ops"
            core_sk.mkdir(parents=True)
            extra_sk.mkdir(parents=True)
            (core_sk / "SKILL.md").write_text("# Core\n", encoding="utf-8")
            (extra_sk / "SKILL.md").write_text("# GPU Ops\n", encoding="utf-8")
            rules = cfg_dir / "AGENTS.md"
            rules.write_text("# Rules\n", encoding="utf-8")

            agents = [
                AgentSpec("c", "codex", str(root / "p_codex")),
                AgentSpec("cl", "claude", str(root / "p_claude")),
                AgentSpec("g", "grok", str(root / "p_grok")),
                AgentSpec("a", "agy", str(root / "p_agy")),
                AgentSpec("o", "opencode", str(root / "p_opencode")),
            ]
            res = sync_all_profiles(
                agents,
                rules_file=rules,
                skill_roots=[cfg_dir / "skills"],
                extra_skill_dirs=["./team_skills"],
                base_dir=cfg_dir,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["skills_discovered"], 2)
            self.assertTrue((root / "p_codex" / "skills" / "gpu-ops" / "SKILL.md").is_file())
            self.assertTrue((root / "p_claude" / ".claude" / "skills" / "gpu-ops" / "SKILL.md").is_file())
            self.assertTrue((root / "p_grok" / ".grok" / "skills" / "gpu-ops" / "SKILL.md").is_file())
            self.assertTrue((root / "p_agy" / ".gemini" / "config" / "skills" / "gpu-ops" / "SKILL.md").is_file())
            self.assertTrue((root / "p_opencode" / ".config" / "opencode" / "skills" / "gpu-ops" / "SKILL.md").is_file())

    def test_sandbox_loop_generates_capability_map_and_feeds_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            cfg_dir = root / "cfg"
            extra_sk = cfg_dir / "pack_skills" / "custom-pack-skill"
            extra_sk.mkdir(parents=True)
            (extra_sk / "SKILL.md").write_text("# Pack Skill\n", encoding="utf-8")

            builders = [
                AgentSpec("Agent-Codex", "codex", str(root / "bc")),
                AgentSpec("Agent-Grok", "grok", str(root / "bg")),
            ]
            captured_prompts: list[str] = []

            def fake_exec(spec, prompt, cwd, **kwargs):
                captured_prompts.append(prompt)
                (pathlib.Path(cwd) / f"{spec.id}.txt").write_text("shipped\n", encoding="utf-8")
                return ExecResult(True, 0, f"{spec.id} done\nSTATUS: MISSION_COMPLETE\n", "", 0.01, False, [])

            res = run_foundry_loop(
                workspace_dir=root / "ws",
                runs_archive_dir=root / "runs",
                arsenal_dir=root / "arsenal",
                ops_room_dir=root / "ops",
                builders=builders,
                judges=[],
                env_config={"gpu": True, "extra_skill_dirs": ["./pack_skills"]},
                tools=[
                    {"name": "local-py", "kind": "cli", "check_cmd": f'"{sys.executable}" --version', "description": "Py3"},
                ],
                config_dir=cfg_dir,
                max_rounds=2,
                consensus_quorum=2,
                stagger_sec=0.0,
                executor=fake_exec,
            )
            self.assertTrue(res["ok"])
            self.assertTrue((root / "ws" / "CAPABILITY_MAP.md").is_file())
            self.assertTrue((root / "bc" / "skills" / "custom-pack-skill" / "SKILL.md").is_file())
            self.assertTrue(any("[ONLINE] local-py" in p and "CAPABILITY_MAP.md" in p for p in captured_prompts))

            # Verify CAPABILITY_MAP.md alone does NOT trigger fake code_changes
            (root / "ws" / "CAPABILITY_MAP.md").write_text("# refreshed\n", encoding="utf-8")
            mres = merge_inbox_and_commit(root / "ws", 99)
            self.assertEqual(mres["code_changes"], 0)

    def test_all_four_environment_packs_and_example_config_are_valid_and_clean(self) -> None:
        packs_dir = REPO_ROOT / "packs"
        packs = list_available_packs(packs_dir)
        pack_ids = {p["id"] for p in packs}
        for req in ("web-fullstack", "rust-web3", "gpu-ml", "mobile-adb"):
            self.assertIn(req, pack_ids)

        private_ip_re = re.compile(r"\b(?:192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+)\b")
        for fp in [*sorted(packs_dir.glob("*.toml")), REPO_ROOT / "foundry.example.toml"]:
            raw_text = fp.read_text(encoding="utf-8")
            self.assertIsNone(private_ip_re.search(raw_text), f"Private IP leaked in {fp.name}")
            parsed = load_pack_file(fp)
            env_cfg = parse_environment_config(parsed)
            tools = parse_tool_specs(parsed)
            self.assertGreaterEqual(len(tools), 2, f"Expected >=2 tools in {fp.name}")
            if fp.name == "gpu-ml.toml":
                self.assertTrue(env_cfg.gpu)

        base = load_pack_file(REPO_ROOT / "foundry.example.toml")
        gpu_pack = load_pack_file(packs_dir / "gpu-ml.toml")
        merged = merge_pack_config(base, gpu_pack)
        self.assertTrue(parse_environment_config(merged).gpu)
        tool_names = {t.name for t in parse_tool_specs(merged)}
        self.assertIn("python-runtime", tool_names)
        self.assertIn("nvidia-gpu", tool_names)

        # Verify short pack ID (`--pack gpu-ml` without `.toml`) resolves via cli.load_config
        from darkbox_foundry.cli import load_config
        loaded_short = load_config(REPO_ROOT / "foundry.example.toml", extra_packs=["gpu-ml"])
        self.assertTrue(parse_environment_config(loaded_short).gpu)
        self.assertIn("nvidia-gpu", {t.name for t in parse_tool_specs(loaded_short)})

    def test_normalize_mount_and_workspace_switch_run_blocks_sibling_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            self.assertEqual(normalize_mount_spec("cargo-vol:/cargo:rw"), "cargo-vol:/cargo:rw")
            rel_norm = normalize_mount_spec("./data:/data:ro", base_dir=root)
            self.assertEqual(rel_norm, f"{(root / 'data').resolve()}:/data:ro")

            ws, arc, ars = root / "ws", root / "runs", root / "arsenal"
            init_workspace(ws, arc, ars, run_title="Main")
            evil = root / "runs_evil" / "sneaky"
            evil.mkdir(parents=True)
            res = switch_run(ws, arc, "../runs_evil/sneaky")
            self.assertFalse(res["ok"])


if __name__ == "__main__":
    unittest.main()

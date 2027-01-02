"""DarkBox Foundry CLI (`foundry spec | up | doctor | demo | init | sync-skills | capabilities | quota | run | serve | judge | mcp | list-runs | switch-run`)."""
from __future__ import annotations

import argparse
import contextlib
import io
import sysconfig
import os
import subprocess
import json
import pathlib
import shlex
import signal
import sys
import tempfile
import threading
from typing import Any, Dict, List, Optional, Sequence

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

from . import __version__
from .adapters import AgentSpec
from .capabilities import (
    EnvironmentConfig,
    ToolSpec,
    discover_capabilities,
    load_pack_file,
    merge_pack_config,
    parse_environment_config,
    parse_tool_specs,
    write_capability_map,
)
from .advisor import configure as configure_advisor
from .doctor import (
    DEFAULT_DOCKER_IMAGE,
    generate_auto_config,
    run_doctor,
    seed_profiles_from_home,
    validate_cli_slots,
)
from .judge import move_project_verdicts, normalize_judge_timeout, normalize_verify_timeout, run_hybrid_judge
from .quota import (
    collect_quota_report,
    probe_configured_grok_quotas,
    probe_configured_relay_quotas,
    profile_quota_status,
    write_quota_snapshot,
)
from .sandbox import clear_pause_state, read_pause_checkpoint, run_foundry_loop
from .settings import round_count
from .skill_sync import sync_all_profiles
from .spec import SPEC_TOPICS, render_spec
from .ssh_backend import SSHConfig, parse_ssh_config
from .web import create_hud_server
from .hud_address import hud_url as format_hud_url
from .workspace import import_project, init_workspace, list_runs, switch_run


# A wheel bundles the same starter files that live at the checkout root.
_PACKAGE = pathlib.Path(__file__).resolve().parent
_STARTERS = _PACKAGE if (_PACKAGE / "packs").is_dir() else _PACKAGE.parent


def load_config(path: pathlib.Path, extra_packs: Sequence[str] = ()) -> Dict[str, Any]:
    if tomllib is None:
        raise RuntimeError("Python 3.11+ (stdlib tomllib) is required to parse TOML configs.")
    with path.open("rb") as fh:
        cfg = tomllib.load(fh)

    fcfg = cfg.get("foundry") or {}
    pack_refs: List[str] = []
    raw_packs = fcfg.get("packs") or []
    if isinstance(raw_packs, str):
        pack_refs.append(raw_packs)
    elif isinstance(raw_packs, list):
        pack_refs.extend(str(p) for p in raw_packs if str(p).strip())
    pack_refs.extend(str(p) for p in extra_packs if str(p).strip())

    for raw_pack in pack_refs:
        p = pathlib.Path(raw_pack).expanduser()
        if not p.is_absolute():
            cand = (path.parent / p).resolve()
            if not cand.is_file():
                for alt in (
                    path.parent / "packs" / p.name,
                    path.parent / "packs" / f"{raw_pack}.toml",
                    path.parent / f"{raw_pack}.toml",
                ):
                    if alt.is_file():
                        cand = alt.resolve()
                        break
            if not cand.is_file() and p.parent in (pathlib.Path("."), pathlib.Path("packs")):
                bundled = _STARTERS / "packs" / (p.name if p.suffix else f"{p.name}.toml")
                if bundled.is_file():
                    cand = bundled
            p = cand
        pack_cfg = load_pack_file(p)
        cfg = merge_pack_config(cfg, pack_cfg)
    return cfg


def _parse_specs(items: List[Dict[str, Any]]) -> List[AgentSpec]:
    return [
        AgentSpec(
            id=str(it["id"]),
            adapter=str(it["adapter"]),
            profile_dir=str(it.get("profile_dir") or ""),
            profile_dirs=it.get("profile_dirs", []),
            model=str(it.get("model") or ""),
            reasoning_effort=str(it.get("reasoning_effort") or ""),
            binary=str(it.get("binary") or ""),
            custom_args=list(it.get("custom_args") or []),
            focus=str(it.get("focus") or ""),
        )
        for it in items
    ]


def _cfg_bool(fcfg: Dict[str, Any], key: str) -> bool:
    val = fcfg.get(key, False)
    if isinstance(val, str):
        return val.strip().lower() in {"1", "true", "yes", "on"}
    return bool(val)


def _resolve_paths(cfg: Dict[str, Any], cfg_dir: pathlib.Path) -> Dict[str, pathlib.Path]:
    f = cfg.get("foundry") or {}

    def _p(key: str, default: str) -> pathlib.Path:
        raw = pathlib.Path(str(f.get(key) or default)).expanduser()
        local = raw if raw.is_absolute() else (cfg_dir / raw).resolve()
        if key in ("rules_file", "skills_dir") and raw == pathlib.Path(default) and not local.exists():
            return _STARTERS / raw
        return local

    return {
        "workspace_dir": _p("workspace_dir", "./workspace"),
        "runs_archive_dir": _p("runs_archive_dir", "./darkbox-runs"),
        "arsenal_dir": _p("arsenal_dir", "./evo-arsenal"),
        "ops_room_dir": _p("ops_room_dir", "./release-ops"),
        "rules_file": _p("rules_file", "./rules/AGENTS.example.md"),
        "skills_dir": _p("skills_dir", "./skills"),
    }


def _build_hud_server(
    *,
    host: str,
    port: int,
    fcfg: Dict[str, Any],
    paths: Dict[str, pathlib.Path],
    builders: Sequence[AgentSpec],
    judges: Sequence[AgentSpec],
    env_cfg: EnvironmentConfig,
    tools: Sequence[ToolSpec],
    config_dir: pathlib.Path,
    config_path: Optional[pathlib.Path] = None,
    ssh_cfg: Optional[SSHConfig] = None,
    external_running: Optional[threading.Event] = None,
    external_mission: str = "",
):
    """Use the same environment and tools for standalone and co-hosted HUDs."""
    kwargs: Dict[str, Any] = {
        "host": host,
        "port": port,
        "copilot": fcfg.get("copilot"),
        "ui_language": fcfg.get("ui_language", "en"),
        "report_language": fcfg.get("report_language", "en"),
        "max_rounds": int(fcfg.get("max_rounds", 3)),
        "stagnation_limit": int(fcfg.get("stagnation_limit", 2)),
        "consensus_quorum": int(fcfg.get("consensus_quorum", 2)),
        "round_timeout_sec": int(fcfg.get("round_timeout_sec", 1800)),
        "judge_timeout_sec": normalize_judge_timeout(fcfg.get("judge_timeout_sec")),
        "verify_timeout_sec": normalize_verify_timeout(fcfg.get("verify_timeout_sec")),
        "mcp_token": fcfg.get("_mcp_token"),
        "preview_cmd": fcfg.get("preview_cmd") or None,
        "preview_url": str(fcfg.get("preview_url") or ""),
        "name": str(fcfg.get("name") or "DarkBox Foundry"),
        "backend": str(fcfg.get("backend") or "local"),
        "judge_backend": fcfg.get("judge_backend", "host"),
        "verify_cmd": fcfg.get("verify_cmd"),
        "pass_threshold": int(fcfg.get("pass_threshold", 85)),
        "workspace_dir": paths["workspace_dir"],
        "runs_archive_dir": paths["runs_archive_dir"],
        "arsenal_dir": paths["arsenal_dir"],
        "ops_room_dir": paths["ops_room_dir"],
        "builders": builders,
        "judges": judges,
        "rules_file": paths["rules_file"],
        "skills_dir": paths["skills_dir"],
        "docker_image": str(fcfg.get("docker_image") or DEFAULT_DOCKER_IMAGE),
        "docker_network": str(fcfg.get("docker_network") or "none"),
        "allow_oauth_egress": _cfg_bool(fcfg, "allow_oauth_egress"),
        "arsenal_writable": _cfg_bool(fcfg, "arsenal_writable"),
        "ssh_config": ssh_cfg,
    }
    return create_hud_server(
        **kwargs, env_config=env_cfg, tools=tools, config_dir=config_dir,
        config_path=config_path, external_running=external_running, external_mission=external_mission,
    )


def _up(args: argparse.Namespace) -> int:
    """Use the same setup commands as manual onboarding and preserve existing settings."""
    config = pathlib.Path(args.config).expanduser().resolve()
    report = run_doctor(probe_versions=False)
    slots = report["detected_slots"]
    print(f"Doctor found {slots} authenticated CLI slot(s).", flush=True)
    if not args.no_docker_build and report["docker_daemon_running"] and not report["docker_image_built"]:
        recipe = _STARTERS / "Dockerfile.sandbox"
        if not recipe.exists():
            recipe = pathlib.Path(sysconfig.get_path("data")) / "share" / "darkbox-foundry" / recipe.name
        # Build from stdin. The recipe has no COPY directives and needs no user files.
        try:
            subprocess.run(
                ["docker", "build", "--build-arg", "NODE_MAJOR=22",
                 "--build-arg", "INSTALL_CLIS=codex claude",
                 "-t", DEFAULT_DOCKER_IMAGE, "-"],
                input=recipe.read_bytes(), check=True)
        except (OSError, subprocess.CalledProcessError):
            print("Sandbox build failed. Check Docker before using the Docker backend.", file=sys.stderr)
    if not config.exists():
        config.parent.mkdir(parents=True, exist_ok=True)
        with config.open("x", encoding="utf-8") as stream:
            stream.write(generate_auto_config(report))
        print(f"Created {config}")
    prefix = ["--config", str(config)]
    # init already probes configured tools and writes CAPABILITY_MAP.md.
    for command in ("init", "sync-skills"):
        print(f"Running foundry {command}", flush=True)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = main(prefix + [command])
        if result:
            print(output.getvalue(), file=sys.stderr)
            return result
    cli_cmd = str(report.get("cli_command") or "foundry").strip() or "foundry"
    launch = "serve" if args.live or slots >= 2 else "demo"
    if launch == "demo":
        if not args.no_serve:
            print("Starting the disposable demo. Changes here are previews only. Press Ctrl+C to exit.")
            print(f"Use `{cli_cmd} up --live` to open Live config on port {args.port} before signing in.")
        command = [*shlex.split(cli_cmd), "--config", str(config), "serve", "--port", str(args.port)]
        launch_hint = subprocess.list2cmdline(command) if os.name == "nt" else shlex.join(command)
        print(f"To connect real accounts, run {launch_hint} and open Accounts & Roles. Select two builders.")
        from .accounts import VENDOR_LOGIN_CMDS
        print(f"Use {VENDOR_LOGIN_CMDS['codex']} or {VENDOR_LOGIN_CMDS['claude']} (per isolated slot). Check readiness with `{cli_cmd} doctor`.")
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        if args.port:
            print(f"On your workstation, open an SSH tunnel: ssh -L {args.port}:127.0.0.1:{args.port} user@host")
        print("On this server, sign in per isolated slot via Accounts & Roles -> Device Login or `codex login --device-auth`.")
    if args.no_serve:
        return 0
    return main(prefix + [launch, "--host", args.host, "--port", str(args.port)] + (["--mcp-token", args.mcp_token] if args.mcp_token else []))


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="foundry",
        description="DarkBox Foundry — Dual-Zone Multi-CLI Agent Factory",
    )
    ap.add_argument("-V", "--version", action="version", version=f"darkbox-foundry {__version__}")
    ap.add_argument("-c", "--config", default=None, help="Path to foundry TOML config (default: foundry.toml)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_spec = sub.add_parser("spec", help="Print a compact AI-agent specification (~750 tokens) or a focused topic")
    p_spec.add_argument("topic", nargs="?", default="", help=f"Optional topic: {', '.join(SPEC_TOPICS)}")

    p_up = sub.add_parser("up", help="Prepare Foundry and launch the HUD or credential-free demo")
    p_up.add_argument("--no-docker-build", action="store_true", help="Skip the optional sandbox build")
    launch_mode = p_up.add_mutually_exclusive_group()
    launch_mode.add_argument("--live", action="store_true", help="Open the config-backed HUD even before signing in")
    launch_mode.add_argument("--no-serve", action="store_true", help="Prepare the project and exit")
    p_up.add_argument("--host", default="127.0.0.1")
    p_up.add_argument("--port", type=int, default=8787)

    p_doc = sub.add_parser("doctor", help="Detect installed vendor CLIs (>= 2 slots), $HOME OAuth sessions & Docker/SSH sandbox readiness")
    p_doc.add_argument("--write-config", default="", help="Optional path to auto-generate a ready-to-run foundry.toml")
    p_doc.add_argument("--backend", choices=["local", "docker", "ssh"], default="", help="Override recommended Zone 1 backend")
    p_doc.add_argument("--judge-backend", choices=["host", "docker"], default="host", help="Zone 2 Judge backend for generated config/checks")
    p_doc.add_argument("--docker-image", default=DEFAULT_DOCKER_IMAGE, help="Zone 1 Docker image tag to check locally")
    p_doc.add_argument("--seed-profiles", action="store_true", help="Copy vendor OAuth dirs from $HOME into ~/.darkbox-profiles/ (never ~/.ssh or ~/.aws)")

    p_init = sub.add_parser("init", help="Initialize workspace & Persistent Arsenal (Archive-First, never deletes prior runs)")
    p_init.add_argument("--auto", action="store_true", help="Auto-generate foundry.toml from installed CLIs if missing")
    p_init.add_argument("--new-run", action="store_true", help="Archive current workspace before creating a fresh one")
    p_init.add_argument("--archive-label", default="prev_run")
    p_init.add_argument("--title", default="DarkBox Foundry Run")
    p_init.add_argument("--from", dest="import_from", default="", help="Optional existing local folder or https:// Git URL to import into active workspace")
    p_init.add_argument("--pack", action="append", default=[], help="Optional environment pack TOML to merge")

    p_sync = sub.add_parser("sync-skills", help="Sync shared AGENTS.md, SKILL.md library, and [environment].extra_skill_dirs across all CLIs")
    p_sync.add_argument("--pack", action="append", default=[], help="Optional environment pack TOML to merge")

    p_cap = sub.add_parser("capabilities", help="Probe declared [[tools]], toolchains & Shared Arsenal ($EVO_ARSENAL) and write /workspace/CAPABILITY_MAP.md")
    p_cap.add_argument("--pack", action="append", default=[], help="Optional environment pack TOML to merge")
    p_cap.add_argument("--no-write", action="store_true", help="Print discovered capabilities JSON without writing CAPABILITY_MAP.md")

    p_quota = sub.add_parser("quota", help="Inspect local 5h/7d or Codex relay token telemetry, probe Grok/relay, or write quota_live.json")
    p_quota.add_argument("--probe-grok", action="store_true", help="Refresh Grok weekly billing snapshots via the official grok CLI (POSIX)")
    p_quota.add_argument("--probe-relay", action="store_true", help="Refresh Codex custom API relay token balances via GET <base_url>/usage")
    p_quota.add_argument("--write", default="", metavar="PROFILE_DIR", help="Atomically write quota_live.json inside PROFILE_DIR (for agy/grok)")
    p_quota.add_argument("--h5", type=float, default=None, help="Remaining 5-hour quota percentage (0-100) for --write")
    p_quota.add_argument("--week", type=float, default=None, help="Remaining weekly quota percentage (0-100) for --write")
    p_quota.add_argument("--h5-reset", default=None, help="5-hour reset time (Unix epoch or ISO-8601 UTC, or 'clear') for --write")
    p_quota.add_argument("--week-reset", default=None, help="Weekly reset time (Unix epoch or ISO-8601 UTC, or 'clear') for --write")
    p_quota.add_argument("--cooldown-reset", default=None, help="Optional cooldown reset time (Unix epoch, ISO-8601 UTC, or 'clear') for --write")
    p_quota.add_argument("--profile", action="append", default=[], help="Target one or more profile directories directly without foundry.toml")
    p_quota.add_argument("--adapter", choices=["codex", "agy", "grok", "claude", "opencode"], default="agy", help="Adapter when inspecting --profile without foundry.toml")
    p_quota.add_argument("--timeout", type=float, default=10.0, help="Per-profile timeout seconds for --probe-grok / --probe-relay")

    p_run = sub.add_parser("run", help="Run the Dual-Zone multi-vendor build + judge loop (supports --serve <PORT> one-terminal HUD)")
    p_run.add_argument("--mission-file", default="", help="Optional markdown mission brief (omit for blank zero-scripting mode)")
    p_run.add_argument("--verify-cmd", default="", help="Optional Layer-1 verification command (e.g. 'pytest -q')")
    p_run.add_argument("--backend", choices=["local", "docker", "ssh"], default="", help="Zone 1 isolation backend (overrides foundry.toml)")
    p_run.add_argument("--new-run", action="store_true")
    p_run.add_argument("--archive-label", default="prev_run")
    p_run.add_argument("--title", default="DarkBox Foundry Run")
    p_run.add_argument("--max-rounds", type=int)
    p_run.add_argument("--serve", type=int, default=None, metavar="PORT", help="Also serve the Live Web HUD on PORT in the same terminal")
    p_run.add_argument("--serve-host", default="127.0.0.1", help="Bind host when --serve is specified (default: 127.0.0.1)")
    p_run.add_argument("--pack", action="append", default=[], help="Merge one or more environment pack TOML files")
    p_run.add_argument("--allow-single-slot", action="store_true", help="Override the minimum >= 2 CLI slots guardrail")
    p_run.add_argument("--docker-network", default="", help="Override Docker network. Default is none (no egress).")
    p_run.add_argument("--allow-oauth-egress", action="store_true", help="Explicitly mount /profile:ro into Docker Zone 1 containers.")
    p_run.add_argument("--arsenal-writable", action="store_true", help="Mount /arsenal read-write in Docker Zone 1 (default: read-only).")

    p_demo = sub.add_parser("demo", help="Explore a disposable Live HUD with sample reviews and no AI credentials")
    p_demo.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1; pass 0.0.0.0 only on a trusted LAN)")
    p_demo.add_argument("--port", type=int, default=8080)

    p_serve = sub.add_parser("serve", help="Start the built-in zero-dependency Live Web HUD")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8787)
    p_serve.add_argument("--pack", action="append", default=[], help="Optional environment pack TOML to merge")

    p_judge = sub.add_parser("judge", help="Run Zone 2 Hybrid 2-Layer Judge (Layer 1 deterministic + Layer 2 AI Council)")
    p_judge.add_argument("--mode", choices=["fast", "council"], default="council")
    p_judge.add_argument("--verify-cmd", default="")
    for subparser in (p_run, p_judge, p_serve):
        subparser.add_argument("--judge-backend", choices=["host", "docker"])

    sub.add_parser("list-runs", help="List active workspace, archived runs, and Shared Arsenal artifacts")

    p_sw = sub.add_parser("switch-run", help="Swap an archived run back into active workspace without deleting current work")
    p_sw.add_argument("run_name")
    p_sw.add_argument("--save-current-as", default="paused_run")

    p_mcp = sub.add_parser("mcp", help="Run the newline-delimited MCP server over stdio")
    p_mcp.add_argument("-c", "--config", default=argparse.SUPPRESS)
    p_mcp.add_argument("--demo", action="store_true", help="Serve a disposable zero-credential demo workspace over stdio")
    p_mcp.add_argument("--print-config", action="store_true", help="Print a client configuration and exit")
    for subparser in (p_demo, p_run, p_serve, p_up):
        subparser.add_argument("--mcp-token", help="Bearer token for POST /mcp (prefer FOUNDRY_MCP_TOKEN)")

    args = ap.parse_args(argv)
    if args.cmd == "spec":
        try:
            print(render_spec(args.topic), end="")
            return 0
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    config_explicit = args.config is not None
    args.config = args.config or "foundry.toml"
    if args.cmd == "mcp":
        if args.print_config:
            from .mcp_server import stdio_entry

            print(json.dumps({"mcpServers": {"darkbox": stdio_entry(args.config, demo=args.demo)}}, indent=2))
            return 0
        args.host, args.port = "127.0.0.1", 0
        default_cfg = pathlib.Path(args.config).expanduser().resolve()
        if args.demo or (not config_explicit and not default_cfg.is_file()):
            from .demo import prepare_demo

            with tempfile.TemporaryDirectory(prefix="foundry-mcp-demo-") as temp:
                options = prepare_demo(pathlib.Path(temp))
                with create_hud_server(host="127.0.0.1", port=0, **options) as srv:
                    worker = threading.Thread(target=srv.serve_forever, daemon=True)
                    worker.start()
                    try:
                        srv.mcp.stdio()
                    finally:
                        srv.shutdown()
                        worker.join()
            return 0
    if args.cmd == "up":
        return _up(args)

    if args.cmd == "demo":
        from .demo import serve_demo
        return serve_demo(args.host, args.port, **({"mcp_token": args.mcp_token} if args.mcp_token else {}))

    if args.cmd == "quota" and (args.write or args.profile):
        if args.write:
            try:
                snap = write_quota_snapshot(
                    args.write,
                    h5_pct=args.h5,
                    week_pct=args.week,
                    h5_reset=args.h5_reset,
                    week_reset=args.week_reset,
                    cooldown_resets_at=args.cooldown_reset,
                )
            except (ValueError, OSError) as exc:
                print(json.dumps({"ok": False, "error": str(exc)}, indent=2, ensure_ascii=False))
                return 2
            payload = {
                "ok": True,
                "action": "write",
                "profile_dir": str(pathlib.Path(args.write).expanduser()),
                "quota_file": str(pathlib.Path(args.write).expanduser() / "quota_live.json"),
                "snapshot": snap,
            }
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return 0
        if args.probe_relay and not args.probe_grok:
            payload = probe_configured_relay_quotas(profile_dirs=args.profile, timeout_sec=args.timeout)
            payload["entries"] = [
                {"role": "profile", "id": pathlib.Path(p).name or p, "adapter": "codex", "profile_dir": p,
                 "quota": profile_quota_status("codex", p)}
                for p in args.profile
            ]
        elif args.probe_grok and not args.probe_relay:
            payload = probe_configured_grok_quotas(profile_dirs=args.profile, timeout_sec=args.timeout)
            payload["entries"] = [
                {"role": "profile", "id": pathlib.Path(p).name or p, "adapter": "grok", "profile_dir": p,
                 "quota": profile_quota_status("grok", p)}
                for p in args.profile
            ]
        elif args.probe_grok and args.probe_relay:
            grok_res = probe_configured_grok_quotas(profile_dirs=args.profile, timeout_sec=args.timeout)
            relay_res = probe_configured_relay_quotas(profile_dirs=args.profile, timeout_sec=args.timeout)
            payload = {
                "ok": True,
                "grok": grok_res,
                "relay": relay_res,
                "updated": int(grok_res.get("updated", 0)) + int(relay_res.get("updated", 0)),
                "failed": int(grok_res.get("failed", 0)) + int(relay_res.get("failed", 0)),
                "probed": [*(grok_res.get("probed") or []), *(relay_res.get("probed") or [])],
                "entries": [
                    {"role": "profile", "id": pathlib.Path(p).name or p, "adapter": args.adapter, "profile_dir": p,
                     "quota": profile_quota_status(args.adapter, p)}
                    for p in args.profile
                ],
            }
        else:
            payload = {
                "ok": True,
                "entries": [
                    {"role": "profile", "id": pathlib.Path(p).name or p, "adapter": args.adapter, "profile_dir": p,
                     "quota": profile_quota_status(args.adapter, p)}
                    for p in args.profile
                ],
            }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "doctor":
        seeded: Optional[Dict[str, Any]] = None
        if args.seed_profiles:
            seeded = seed_profiles_from_home()
        doc_ssh_cfg: Optional[SSHConfig] = None
        cfg_cand = pathlib.Path(args.config).resolve()
        if cfg_cand.is_file():
            try:
                doc_ssh_cfg = parse_ssh_config(load_config(cfg_cand))
            except Exception:
                doc_ssh_cfg = None
        rep = run_doctor(
            docker_image=args.docker_image,
            judge_backend=args.judge_backend,
            ssh_config=doc_ssh_cfg,
            probe_ssh=bool(doc_ssh_cfg is not None and args.backend == "ssh"),
        )
        if seeded is not None:
            rep["seeded_profiles"] = seeded
        if args.write_config:
            out_cfg = pathlib.Path(args.write_config).expanduser().resolve()
            out_cfg.write_text(
                generate_auto_config(rep, backend=args.backend or None, judge_backend=args.judge_backend),
                encoding="utf-8",
            )
            rep["wrote_config"] = str(out_cfg)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0

    cfg_path = pathlib.Path(args.config).expanduser().resolve()
    if args.cmd == "init" and args.auto and not cfg_path.is_file():
        rep = run_doctor(probe_versions=False)
        cfg_path.write_text(generate_auto_config(rep), encoding="utf-8")

    if not cfg_path.is_file():
        err_payload = {
            "ok": False,
            "error": "CONFIG_NOT_FOUND",
            "config": str(cfg_path),
            "hint": (
                "Generate a starter config with `python3 -m darkbox_foundry.cli doctor --write-config foundry.toml` "
                "(or `foundry doctor --write-config foundry.toml` after `pip install -e .`), "
                "or run `python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080` for a zero-AI preview."
            ),
        }
        print(json.dumps(err_payload, indent=2, ensure_ascii=False), file=sys.stderr if args.cmd == "mcp" else sys.stdout)
        return 2

    extra_packs = list(getattr(args, "pack", None) or [])
    cfg = load_config(cfg_path, extra_packs=extra_packs)
    paths = _resolve_paths(cfg, cfg_path.parent)
    fcfg = dict(cfg.get("foundry") or {})
    if args.cmd in ("run", "serve", "mcp"):
        requested = getattr(args, "max_rounds", None)
        try:
            fcfg["max_rounds"] = round_count(
                requested if requested is not None else fcfg.get("max_rounds", 8 if args.cmd == "run" else 3)
            )
        except ValueError as exc:
            ap.error(str(exc))
    if args.cmd in ("judge", "run") and not getattr(args, "new_run", False):
        ops = paths["ops_room_dir"]
        if (ops / "PAUSE_FOUNDRY").exists() and read_pause_checkpoint(ops):
            ap.error("Resume the paused run in the HUD before starting another run or review.")
    fcfg["copilot"] = cfg.get("advisor", cfg.get("copilot"))
    fcfg["_mcp_token"] = getattr(args, "mcp_token", None)
    judge_backend = getattr(args, "judge_backend", None) or fcfg.get("judge_backend", "host")
    fcfg["judge_backend"] = judge_backend
    vcmd = getattr(args, "verify_cmd", "") or fcfg.get("verify_cmd")
    if isinstance(vcmd, str):
        vcmd = shlex.split(vcmd) or None
    if vcmd is not None and (not isinstance(vcmd, list) or not all(isinstance(s, str) for s in vcmd)):
        raise ValueError("verify_cmd must be a string or array of strings")
    fcfg["verify_cmd"] = vcmd
    builders = _parse_specs(cfg.get("builders") or [])
    judges = _parse_specs(cfg.get("judges") or [])
    env_cfg = parse_environment_config(cfg)
    tools = parse_tool_specs(cfg)
    ssh_cfg = parse_ssh_config(cfg)

    if args.cmd in ("serve", "mcp"):
        srv = _build_hud_server(
            host=args.host,
            port=args.port,
            fcfg=fcfg,
            paths=paths,
            builders=builders,
            judges=judges,
            env_cfg=env_cfg,
            tools=tools,
            config_dir=cfg_path.parent,
            config_path=cfg_path,
            ssh_cfg=ssh_cfg,
        )
        if args.cmd == "mcp":
            # Reuse the same ephemeral loopback HUD state machine and action locks.
            with srv:
                worker = threading.Thread(target=srv.serve_forever, daemon=True)
                worker.start()
                try:
                    srv.mcp.stdio()
                finally:
                    srv.shutdown()
                    worker.join()
            return 0
        print(f"DarkBox Foundry Live HUD listening on {format_hud_url(args.host, srv.server_port)}", flush=True)
        # Route service-manager termination through the preview cleanup path.
        previous = None
        if threading.current_thread() is threading.main_thread():
            previous = signal.signal(signal.SIGTERM, signal.default_int_handler)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if previous is not None:
                signal.signal(signal.SIGTERM, previous)
            srv.server_close()
        return 0

    if args.cmd == "init":
        if getattr(args, "import_from", ""):
            res = import_project(
                paths["workspace_dir"],
                paths["runs_archive_dir"],
                paths["arsenal_dir"],
                args.import_from,
                archive_label=args.archive_label,
                run_title=args.title if args.title != "DarkBox Foundry Run" else "",
                agent_count=len(builders),
            )
        else:
            res = init_workspace(
                paths["workspace_dir"],
                paths["runs_archive_dir"],
                paths["arsenal_dir"],
                new_run=args.new_run,
                archive_label=args.archive_label,
                run_title=args.title,
                agent_count=len(builders),
            )
        if args.new_run or args.import_from:
            clear_pause_state(paths["ops_room_dir"])
            move_project_verdicts(paths["ops_room_dir"], res["archived_to"])
        caps = discover_capabilities(
            workspace_dir=paths["workspace_dir"],
            arsenal_dir=paths["arsenal_dir"],
            env_config=env_cfg,
            tools=tools,
        )
        cap_path = write_capability_map(paths["workspace_dir"], caps)
        res["capability_map"] = str(cap_path)
    elif args.cmd == "sync-skills":
        advisor_spec = None
        if fcfg.get("copilot"):
            try:
                advisor_spec = configure_advisor(fcfg.get("copilot"))
            except ValueError:
                advisor_spec = None
        targets = [*builders, *judges, *([advisor_spec] if advisor_spec else [])]
        res = sync_all_profiles(
            targets,
            rules_file=paths["rules_file"],
            skill_roots=[paths["skills_dir"], paths["arsenal_dir"] / "skills"],
            extra_skill_dirs=env_cfg.extra_skill_dirs,
            base_dir=cfg_path.parent,
            portable=fcfg.get("backend", "local") != "local" or judge_backend == "docker",
        )
    elif args.cmd == "capabilities":
        caps = discover_capabilities(
            workspace_dir=paths["workspace_dir"],
            arsenal_dir=paths["arsenal_dir"],
            env_config=env_cfg,
            tools=tools,
        )
        if not args.no_write:
            cap_path = write_capability_map(paths["workspace_dir"], caps)
            caps["written_to"] = str(cap_path)
        res = {"ok": True, "capabilities": caps}
    elif args.cmd == "quota":
        if args.probe_grok and args.probe_relay:
            grok_res = probe_configured_grok_quotas(
                builders, judges, fcfg.get("copilot"), timeout_sec=args.timeout
            )
            relay_res = probe_configured_relay_quotas(
                builders, judges, fcfg.get("copilot"), timeout_sec=args.timeout
            )
            rep = collect_quota_report(builders, judges, fcfg.get("copilot"))
            res = {
                "ok": True,
                "grok": grok_res,
                "relay": relay_res,
                "updated": int(grok_res.get("updated", 0)) + int(relay_res.get("updated", 0)),
                "failed": int(grok_res.get("failed", 0)) + int(relay_res.get("failed", 0)),
                "probed": [*(grok_res.get("probed") or []), *(relay_res.get("probed") or [])],
                "entries": rep["entries"],
            }
        elif args.probe_relay:
            probe_res = probe_configured_relay_quotas(
                builders, judges, fcfg.get("copilot"), timeout_sec=args.timeout
            )
            rep = collect_quota_report(builders, judges, fcfg.get("copilot"))
            res = {**probe_res, "entries": rep["entries"]}
        elif args.probe_grok:
            probe_res = probe_configured_grok_quotas(
                builders, judges, fcfg.get("copilot"), timeout_sec=args.timeout
            )
            rep = collect_quota_report(builders, judges, fcfg.get("copilot"))
            res = {**probe_res, "entries": rep["entries"]}
        else:
            res = collect_quota_report(builders, judges, fcfg.get("copilot"))
    elif args.cmd == "judge":
        builder_profiles = [pathlib.Path(p).expanduser() for b in builders for p in b.profile_dirs]
        clear_pause_state(paths["ops_room_dir"])
        res = run_hybrid_judge(
            paths["workspace_dir"],
            paths["ops_room_dir"],
            judges,
            verify_cmd=vcmd,
            pass_threshold=int(fcfg.get("pass_threshold", 85)),
            mode=args.mode,
            judge_timeout_sec=normalize_judge_timeout(fcfg.get("judge_timeout_sec")),
            verify_timeout_sec=normalize_verify_timeout(fcfg.get("verify_timeout_sec")),
            backend=fcfg.get("backend", "local"), judge_backend=judge_backend,
            docker_image=fcfg.get("docker_image", DEFAULT_DOCKER_IMAGE),
            docker_network=fcfg.get("docker_network", "none"),
            arsenal_dir=paths["arsenal_dir"],
            profile_dirs=builder_profiles,
            report_language=fcfg.get("report_language", "en"),
            ssh_config=ssh_cfg,
        )
    elif args.cmd == "list-runs":
        res = list_runs(paths["workspace_dir"], paths["runs_archive_dir"], paths["arsenal_dir"])
    elif args.cmd == "switch-run":
        res = switch_run(
            paths["workspace_dir"],
            paths["runs_archive_dir"],
            args.run_name,
            save_current_as=args.save_current_as,
        )
        if res["ok"]:
            clear_pause_state(paths["ops_room_dir"])
            move_project_verdicts(paths["ops_room_dir"], res["previous_saved_to"], args.run_name)
    elif args.cmd == "run":
        slot_check = validate_cli_slots(builders, judges, judge_backend=judge_backend)
        if not slot_check["ok"] and not args.allow_single_slot:
            err_payload = {
                "ok": False,
                "error": "MIN_CLI_SLOTS_REQUIRED",
                **slot_check,
                "hint": "Configure >= 2 [[builders]] via `foundry doctor --write-config foundry.toml`, pass `--allow-single-slot` to override, or run `foundry demo` for a zero-AI preview.",
            }
            print(json.dumps(err_payload, indent=2, ensure_ascii=False))
            return 2

        mission_text = pathlib.Path(args.mission_file).read_text(encoding="utf-8") if args.mission_file else ""

        clear_pause_state(paths["ops_room_dir"])
        hud_srv = None
        hud_thread: Optional[threading.Thread] = None
        run_active = threading.Event()
        hud_url = ""
        if args.serve is not None:
            run_active.set()
            hud_srv = _build_hud_server(
                host=args.serve_host,
                port=args.serve,
                fcfg={**fcfg, "backend": args.backend or fcfg.get("backend", "local"),
                      "docker_network": args.docker_network or fcfg.get("docker_network", "none"),
                      "allow_oauth_egress": args.allow_oauth_egress or _cfg_bool(fcfg, "allow_oauth_egress"),
                      "arsenal_writable": args.arsenal_writable or _cfg_bool(fcfg, "arsenal_writable")},
                paths=paths,
                builders=builders,
                judges=judges,
                env_cfg=env_cfg,
                tools=tools,
                config_dir=cfg_path.parent,
                config_path=cfg_path,
                ssh_cfg=ssh_cfg,
                external_running=run_active, external_mission=mission_text,
            )
            hud_url = format_hud_url(args.serve_host, hud_srv.server_port)
            hud_thread = threading.Thread(target=hud_srv.serve_forever, daemon=True)
            hud_thread.start()
            print(
                f"DarkBox Foundry Live HUD listening on {hud_url} (co-hosted with `foundry run`)",
                file=sys.stderr,
                flush=True,
            )

        try:
            res = run_foundry_loop(
                workspace_dir=paths["workspace_dir"],
                runs_archive_dir=paths["runs_archive_dir"],
                arsenal_dir=paths["arsenal_dir"],
                ops_room_dir=paths["ops_room_dir"],
                builders=builders,
                judges=judges,
                advisor=configure_advisor(fcfg.get("copilot")),
                rules_file=paths["rules_file"],
                skills_dir=paths["skills_dir"],
                mission_text=mission_text,
                report_language=fcfg.get("report_language", "en"),
                verify_cmd=vcmd,
                new_run=args.new_run,
                archive_label=args.archive_label,
                run_title=args.title,
                max_rounds=fcfg["max_rounds"],
                checkpoint_before_dispatch=hud_srv is not None,
                stagnation_limit=int(fcfg.get("stagnation_limit", 2)),
                consensus_quorum=int(fcfg.get("consensus_quorum", 2)),
                pass_threshold=int(fcfg.get("pass_threshold", 85)),
                round_timeout_sec=int(fcfg.get("round_timeout_sec", 1800)),
                judge_timeout_sec=normalize_judge_timeout(fcfg.get("judge_timeout_sec")),
                verify_timeout_sec=normalize_verify_timeout(fcfg.get("verify_timeout_sec")),
                judge_backend=judge_backend,
                backend=args.backend or str(fcfg.get("backend") or "local"),
                docker_image=str(fcfg.get("docker_image") or DEFAULT_DOCKER_IMAGE),
                docker_network=args.docker_network or str(fcfg.get("docker_network") or "none"),
                allow_oauth_egress=bool(args.allow_oauth_egress) or _cfg_bool(fcfg, "allow_oauth_egress"),
                arsenal_writable=bool(args.arsenal_writable) or _cfg_bool(fcfg, "arsenal_writable"),
                env_config=env_cfg,
                tools=tools,
                config_dir=cfg_path.parent,
                ssh_config=ssh_cfg,
            )
            if hud_srv is not None:
                res = hud_srv.finish_foreground(res)
                res["hud_url"] = hud_url
            if slot_check["warnings"]:
                res["slot_warnings"] = slot_check["warnings"]
        finally:
            run_active.clear()
            if hud_srv is not None:
                hud_srv.shutdown()
                hud_srv.server_close()
            if hud_thread is not None:
                hud_thread.join(timeout=3)
    else:
        raise ValueError(f"Unhandled cmd: {args.cmd}")

    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res.get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

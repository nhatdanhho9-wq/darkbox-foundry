"""DarkBox Foundry CLI (`foundry init | sync-skills | run | judge | list-runs | switch-run`)."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any, Dict, List

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

from .adapters import AgentSpec
from .doctor import generate_auto_config, run_doctor
from .judge import run_hybrid_judge
from .sandbox import run_foundry_loop
from .skill_sync import sync_all_profiles
from .web import create_hud_server
from .workspace import init_workspace, list_runs, switch_run


def load_config(path: pathlib.Path) -> Dict[str, Any]:
    if tomllib is None:
        raise RuntimeError("Python 3.11+ (stdlib tomllib) is required to parse TOML configs.")
    with path.open("rb") as fh:
        return tomllib.load(fh)


def _parse_specs(items: List[Dict[str, Any]]) -> List[AgentSpec]:
    return [
        AgentSpec(
            id=str(it["id"]),
            adapter=str(it["adapter"]),
            profile_dir=str(it["profile_dir"]),
            model=str(it.get("model") or ""),
            reasoning_effort=str(it.get("reasoning_effort") or ""),
            binary=str(it.get("binary") or ""),
            custom_args=list(it.get("custom_args") or []),
            focus=str(it.get("focus") or ""),
        )
        for it in items
    ]


def _resolve_paths(cfg: Dict[str, Any], cfg_dir: pathlib.Path) -> Dict[str, pathlib.Path]:
    f = cfg.get("foundry") or {}
    def _p(key: str, default: str) -> pathlib.Path:
        raw = pathlib.Path(str(f.get(key) or default)).expanduser()
        return raw if raw.is_absolute() else (cfg_dir / raw).resolve()
    return {
        "workspace_dir": _p("workspace_dir", "./workspace"),
        "runs_archive_dir": _p("runs_archive_dir", "./darkbox-runs"),
        "arsenal_dir": _p("arsenal_dir", "./evo-arsenal"),
        "ops_room_dir": _p("ops_room_dir", "./release-ops"),
        "rules_file": _p("rules_file", "./rules/AGENTS.example.md"),
        "skills_dir": _p("skills_dir", "./skills"),
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="foundry", description="DarkBox Foundry — Zero-Trust Dual-Zone Multi-CLI Agent Factory")
    ap.add_argument("-c", "--config", default="foundry.toml", help="Path to foundry TOML config")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_doc = sub.add_parser("doctor", help="Detect installed vendor CLIs (codex/claude/grok/agy/opencode) & Docker readiness")
    p_doc.add_argument("--write-config", default="", help="Optional path to auto-generate a ready-to-run foundry.toml")
    p_doc.add_argument("--backend", choices=["local", "docker"], default="", help="Override recommended Zone 1 backend")

    p_init = sub.add_parser("init", help="Initialize workspace & Persistent Arsenal (Archive-First, never deletes prior runs)")
    p_init.add_argument("--auto", action="store_true", help="Auto-generate foundry.toml from installed CLIs if missing")
    p_init.add_argument("--new-run", action="store_true", help="Archive current workspace before creating a fresh one")
    p_init.add_argument("--archive-label", default="prev_run")
    p_init.add_argument("--title", default="DarkBox Foundry Run")

    sub.add_parser("sync-skills", help="Sync shared AGENTS.md and SKILL.md library into all configured CLI vendor profiles")

    p_run = sub.add_parser("run", help="Run the Dual-Zone multi-vendor build + judge loop")
    p_run.add_argument("--mission-file", default="", help="Optional markdown mission brief (omit for blank zero-scripting mode)")
    p_run.add_argument("--verify-cmd", default="", help="Optional Layer-1 verification command (e.g. 'pytest -q')")
    p_run.add_argument("--backend", choices=["local", "docker"], default="", help="Zone 1 isolation backend (overrides foundry.toml)")
    p_run.add_argument("--new-run", action="store_true")
    p_run.add_argument("--archive-label", default="prev_run")
    p_run.add_argument("--title", default="DarkBox Foundry Run")
    p_run.add_argument("--max-rounds", type=int, default=0)

    p_serve = sub.add_parser("serve", help="Start the built-in zero-dependency 4-Block Live Web HUD")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8787)

    p_judge = sub.add_parser("judge", help="Run Zone 2 Hybrid 2-Layer Judge (Layer 1 deterministic + Layer 2 AI Council)")
    p_judge.add_argument("--mode", choices=["fast", "council"], default="council")
    p_judge.add_argument("--verify-cmd", default="")

    sub.add_parser("list-runs", help="List active workspace, archived runs, and Shared Arsenal artifacts")

    p_sw = sub.add_parser("switch-run", help="Swap an archived run back into active workspace without deleting current work")
    p_sw.add_argument("run_name")
    p_sw.add_argument("--save-current-as", default="paused_run")

    args = ap.parse_args(argv)
    if args.cmd == "doctor":
        rep = run_doctor()
        if args.write_config:
            out_cfg = pathlib.Path(args.write_config).expanduser().resolve()
            out_cfg.write_text(generate_auto_config(rep, backend=args.backend or None), encoding="utf-8")
            rep["wrote_config"] = str(out_cfg)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0

    cfg_path = pathlib.Path(args.config).resolve()
    if args.cmd == "init" and args.auto and not cfg_path.is_file():
        rep = run_doctor(probe_versions=False)
        cfg_path.write_text(generate_auto_config(rep), encoding="utf-8")

    cfg = load_config(cfg_path)
    paths = _resolve_paths(cfg, cfg_path.parent)
    fcfg = cfg.get("foundry") or {}
    builders = _parse_specs(cfg.get("builders") or [])
    judges = _parse_specs(cfg.get("judges") or [])

    if args.cmd == "serve":
        srv = create_hud_server(
            host=args.host,
            port=args.port,
            name=str(fcfg.get("name") or "DarkBox Foundry"),
            backend=str(fcfg.get("backend") or "local"),
            workspace_dir=paths["workspace_dir"],
            runs_archive_dir=paths["runs_archive_dir"],
            arsenal_dir=paths["arsenal_dir"],
            ops_room_dir=paths["ops_room_dir"],
            builders=builders,
            judges=judges,
            rules_file=paths["rules_file"],
            skills_dir=paths["skills_dir"],
            docker_image=str(fcfg.get("docker_image") or "darkbox-foundry-sandbox:latest"),
            docker_network=str(fcfg.get("docker_network") or "bridge"),
        )
        print(f"DarkBox Foundry Live HUD listening on http://{args.host}:{args.port}", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()
        return 0

    if args.cmd == "init":
        res = init_workspace(
            paths["workspace_dir"], paths["runs_archive_dir"], paths["arsenal_dir"],
            new_run=args.new_run, archive_label=args.archive_label, run_title=args.title, agent_count=len(builders),
        )
    elif args.cmd == "sync-skills":
        res = sync_all_profiles(
            [*builders, *judges],
            rules_file=paths["rules_file"],
            skill_roots=[paths["skills_dir"], paths["arsenal_dir"] / "skills"],
        )
    elif args.cmd == "judge":
        vcmd = args.verify_cmd.split() if args.verify_cmd.strip() else None
        res = run_hybrid_judge(
            paths["workspace_dir"], paths["ops_room_dir"], judges,
            verify_cmd=vcmd, pass_threshold=int(fcfg.get("pass_threshold", 85)),
            mode=args.mode, arsenal_dir=paths["arsenal_dir"],
        )
    elif args.cmd == "list-runs":
        res = list_runs(paths["workspace_dir"], paths["runs_archive_dir"], paths["arsenal_dir"])
    elif args.cmd == "switch-run":
        res = switch_run(paths["workspace_dir"], paths["runs_archive_dir"], args.run_name, save_current_as=args.save_current_as)
    elif args.cmd == "run":
        mission_text = pathlib.Path(args.mission_file).read_text(encoding="utf-8") if args.mission_file else ""
        vcmd = args.verify_cmd.split() if args.verify_cmd.strip() else None
        res = run_foundry_loop(
            workspace_dir=paths["workspace_dir"],
            runs_archive_dir=paths["runs_archive_dir"],
            arsenal_dir=paths["arsenal_dir"],
            ops_room_dir=paths["ops_room_dir"],
            builders=builders,
            judges=judges,
            rules_file=paths["rules_file"],
            skills_dir=paths["skills_dir"],
            mission_text=mission_text,
            verify_cmd=vcmd,
            new_run=args.new_run,
            archive_label=args.archive_label,
            run_title=args.title,
            max_rounds=args.max_rounds or int(fcfg.get("max_rounds", 8)),
            stagnation_limit=int(fcfg.get("stagnation_limit", 2)),
            consensus_quorum=int(fcfg.get("consensus_quorum", 2)),
            pass_threshold=int(fcfg.get("pass_threshold", 85)),
            round_timeout_sec=int(fcfg.get("round_timeout_sec", 900)),
            backend=args.backend or str(fcfg.get("backend") or "local"),
            docker_image=str(fcfg.get("docker_image") or "darkbox-foundry-sandbox:latest"),
            docker_network=str(fcfg.get("docker_network") or "bridge"),
        )
    else:
        raise ValueError(f"Unhandled cmd: {args.cmd}")

    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res.get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

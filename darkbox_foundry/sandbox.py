"""Zone 1 — Self-Organizing Peer Multi-Agent Sandbox Orchestrator.

Runs configured multi-vendor CLI builders (`codex`, `grok`, `claude`, `agy`, `opencode`)
in parallel rounds over a shared `BOARD.md`, syncs new Arsenal skills after every round,
invokes Zone 2 Hybrid Judge feedback, and auto-stops cleanly on:
  1. Hybrid Judge PASS (Layer 1 + AI Council quorum >= pass_threshold)
  2. Stagnation (N consecutive rounds with 0 substantive code changes)
  3. Max Rounds safety cap
"""
from __future__ import annotations

import concurrent.futures
import json
import pathlib
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Union

from .live import tracked
from .settings import report_name
from .adapters import AgentSpec, ExecResult, run_agent_local, run_with_failover
from .capabilities import (
    EnvironmentConfig,
    ToolSpec,
    discover_capabilities,
    parse_environment_config,
    parse_tool_specs,
    render_capability_prompt_summary,
    write_capability_map,
)
from .judge import (
    DEFAULT_JUDGE_TIMEOUT_SEC,
    DEFAULT_VERIFY_TIMEOUT_SEC,
    _snapshot_workspace,
    format_board_verdict_note,
    move_project_verdicts,
    normalize_verify_timeout,
    restore_council_feedback,
    run_hybrid_judge,
)
from .remote_workspace import (
    download_remote_arsenal_skills,
    download_round,
    sync_ssh_builder_profiles,
    upload_round,
)
from .skill_sync import sync_all_profiles
from .ssh_backend import SSHConfig, parse_ssh_config
from .workspace import init_workspace, inject_board_note, merge_inbox_and_commit


DEFAULT_ROUND_TIMEOUT_SEC = 1800


def build_peer_prompt(
    agent_id: str,
    round_num: int,
    agent_count: int,
    board_tail: str,
    *,
    mission_text: str = "",
    report_language: str = "en",
    arsenal_dir: pathlib.Path,
    timeout_sec: int = DEFAULT_ROUND_TIMEOUT_SEC,
    capability_summary: str = "",
    council_feedback: str = "",
) -> str:
    inbox_rel = f"inbox/r{round_num:03d}_{agent_id.lower()}.md"
    mission_block = (
        f"MISSION BRIEF:\n{mission_text.strip()}\n\n"
        if mission_text.strip()
        else "OPEN WORKSPACE (ZERO-SCRIPTING MODE):\nNo fixed persona or role is scripted. Self-organize freely on `BOARD.md` with your peers.\n\n"
    )
    cap_block = f"{capability_summary.strip()}\n\n" if capability_summary.strip() else ""
    feedback_block = (
        f"--- FULL COUNCIL FEEDBACK (ALL JUDGES — RESOLVE EVERY OPEN BLOCKER) ---\n"
        f"{council_feedback.strip()}\n\n"
        if council_feedback.strip()
        else ""
    )
    return (
        f"=== DARKBOX FOUNDRY ({agent_count} PEER AGENTS) | Round {round_num:03d} | You are {agent_id} ===\n"
        f"You share this workspace, `BOARD.md`, and the persistent Shared Arsenal (`{arsenal_dir}`).\n\n"
        f"{mission_block}"
        f"{cap_block}"
        f"SHARED PERSISTENT ARSENAL (`$EVO_ARSENAL`, survives across ALL runs — Soft & Hard Skills auto-synced on local/docker/ssh):\n"
        f"- `$EVO_ARSENAL/bin/` (in `$PATH`): compiled C/C++/Rust/CLI tools\n"
        f"- `$EVO_ARSENAL/lib/` (in `$PYTHONPATH`): reusable libraries\n"
        f"- `$EVO_ARSENAL/skills/<name>/SKILL.md` (+ optional executable `scripts/<tool>.py` Hard Skill): auto-synced to all builders & judges after every round\n\n"
        f"AUTONOMOUS OWNERSHIP, RIPPLE TRACE & EDGE-CASE HUNTING (HARD BOX, FREE BRAINS):\n"
        f"- Security & verification boundaries are hard walls, but inside the sandbox you have full Principal Engineer autonomy — NEVER act as a passive ticket-taker.\n"
        f"- 100% OFFLINE LOCAL VERIFICATION: Build, start web/API apps on an ephemeral local port (`127.0.0.1`/sandbox), run real browser/CLI/unit tests, and prove everything 100% offline inside the workspace. NEVER make `verify_cmd` or completion depend on external production domains or GitHub pushes (publishing happens ONCE after Zone 2 approves the local candidate).\n"
        f"- SINGLE SOURCE OF TRUTH (ZERO PARALLEL LOGIC DRIFT): Route all surfaces (CLI, Web, Extension, Bot) through ONE shared core engine/module — never build duplicate parsers, scanners, file walkers, or parallel regex-vs-AST implementations of the same rule.\n"
        f"- Write reports in {report_name(report_language)}. Keep machine-readable markers unchanged.\n"
        f"- Write your concise round update (8-18 lines) to `{inbox_rel}` (include which callers/flows you ripple-checked and which adversarial edge cases you tested). Do NOT edit `BOARD.md` directly.\n"
        f"- Self-organize lightly with peers to avoid editing the same large file concurrently, WITHOUT treating slices as blinders: whenever you fix a bug or add a feature, trace upstream/downstream callers & cross-module state (Ripple Trace), probe at least 3 adversarial edge cases beyond the brief (empty/oversized/malformed inputs, double-actions/races, cold-start 0-config users), and proactively fix adjacent real defects or UX dead-ends you uncover.\n"
        f"- Before coding any new UI or interactive workflow, post a 5-line User Mental Model check (controls, clicks, zero-config defaults) so peers catch friction before implementation.\n"
        f"- Do NOT stay locked on one narrow sub-module for >2 consecutive rounds once tests pass; rotate to cross-audit peer code, challenge fragile assumptions, or fix any failing `[HOST GATE VERDICT]` item.\n"
        f"- Emit `STATUS: MISSION_COMPLETE` ONLY when all deliverables are built and verified with real tests (zero stubs).\n"
        f"- Keep each turn scoped within {timeout_sec}s.\n\n"
        f"BEFORE EMITTING `STATUS: MISSION_COMPLETE` (MANDATORY RETROSPECTIVE — SOFT + HARD SKILLS):\n"
        f"1. Update `PROJECT_BRAIN.md` (Verified Features, Canonical Patterns & Do-Not-Copy Legacy, Known Limits, Exact Test Commands).\n"
        f"2. Convert any defect caught by tests, Zone 2 Judges, or the Operator into a deterministic automated test / hard gate first (never rely on prose alone).\n"
        f"3. Distill any genuinely reusable cross-project capability into `$EVO_ARSENAL/skills/<name>/SKILL.md` + `$EVO_ARSENAL/CATALOG.md` — prefer a **Hard Skill** (bundle an executable `scripts/<tool>.py` returning exit `0/1` + JSON) whenever the check can be automated, or a lean **Soft Skill** (`SKILL.md`) for design/judgment workflows (auto-synced to all vendor CLIs after every round). Write `RETRO: no new reusable skill needed` in `{inbox_rel}` only if nothing genuinely reusable emerged.\n\n"
        f"{feedback_block}"
        f"--- RECENT BOARD.MD ---\n{board_tail}\n"
    )


def _write_pause_checkpoint(ops_room_dir: pathlib.Path, next_stage: str, round_num: int, remaining_rounds: int) -> None:
    ckpt = ops_room_dir / "pause_checkpoint.json"
    tmp = ops_room_dir / ".pause_checkpoint.tmp"
    payload = {
        "next_stage": next_stage,
        "round": int(round_num),
        "remaining_rounds": max(0, int(remaining_rounds)),
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
        tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp.replace(ckpt)
    except OSError:
        pass


def _clear_pause_checkpoint(ops_room_dir: pathlib.Path) -> None:
    try:
        (ops_room_dir / "pause_checkpoint.json").unlink(missing_ok=True)
    except OSError:
        pass


@tracked
def run_foundry_loop(
    *,
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    arsenal_dir: pathlib.Path,
    ops_room_dir: pathlib.Path,
    builders: Sequence[AgentSpec],
    judges: Sequence[AgentSpec] = (),
    rules_file: Optional[pathlib.Path] = None,
    skills_dir: Optional[pathlib.Path] = None,
    mission_text: str = "",
    report_language: str = "en",
    verify_cmd: Optional[Sequence[str]] = None,
    new_run: bool = False,
    archive_label: str = "prev_run",
    run_title: str = "DarkBox Foundry Run",
    max_rounds: int = 8,
    stagnation_limit: int = 2,
    consensus_quorum: int = 2,
    pass_threshold: int = 85,
    round_timeout_sec: int = DEFAULT_ROUND_TIMEOUT_SEC,
    judge_timeout_sec: int = DEFAULT_JUDGE_TIMEOUT_SEC,
    verify_timeout_sec: int = DEFAULT_VERIFY_TIMEOUT_SEC,
    stagger_sec: float = 2.0,
    backend: str = "local",
    judge_backend: str = "host",
    docker_image: str = "darkbox-foundry-sandbox:latest",
    docker_network: str = "none",
    allow_oauth_egress: bool = False,
    arsenal_writable: bool = False,
    env_config: Optional[Union[EnvironmentConfig, Dict[str, Any]]] = None,
    tools: Sequence[Union[ToolSpec, Dict[str, Any]]] = (),
    config_dir: Optional[pathlib.Path] = None,
    ssh_config: Optional[Union[SSHConfig, Dict[str, Any]]] = None,
    probe_capabilities: bool = True,
    pipeline=None,
    executor: Callable[..., ExecResult] = run_agent_local,
) -> Dict[str, Any]:
    """Execute the full Dual-Zone build + judge loop and return structured run telemetry."""
    eff_ssh_cfg = parse_ssh_config(ssh_config, require_host=(backend == "ssh")) if (ssh_config is not None or backend == "ssh") else None
    if backend == "ssh" and (eff_ssh_cfg is None or not eff_ssh_cfg.host):
        raise ValueError("backend='ssh' requires a valid [ssh] configuration (host, user)")
    init_res = init_workspace(
        workspace_dir,
        runs_archive_dir,
        arsenal_dir,
        new_run=new_run,
        archive_label=archive_label,
        run_title=run_title,
        agent_count=len(builders),
    )

    if new_run:
        move_project_verdicts(ops_room_dir, init_res["archived_to"])
    eff_env_cfg = parse_environment_config(env_config)
    tool_specs = parse_tool_specs(tools)
    skill_roots = [p for p in (skills_dir, arsenal_dir / "skills") if p is not None]
    if backend == "ssh":
        local_builders: List[AgentSpec] = []
        for b in builders:
            existing_dirs = [p for p in b.profile_dirs if pathlib.Path(p).expanduser().is_dir()]
            if existing_dirs:
                local_builders.append(
                    AgentSpec(id=b.id, adapter=b.adapter, model=b.model, profile_dirs=existing_dirs)
                )
        local_sync_targets = [*local_builders, *judges]
    else:
        local_sync_targets = [*builders, *judges]
    sync_all_profiles(
        local_sync_targets,
        rules_file=rules_file,
        skill_roots=skill_roots,
        extra_skill_dirs=eff_env_cfg.extra_skill_dirs,
        base_dir=config_dir,
        portable=backend != "local" or judge_backend == "docker",
    )

    cap_data = discover_capabilities(
        workspace_dir=workspace_dir,
        arsenal_dir=arsenal_dir,
        env_config=eff_env_cfg,
        tools=tool_specs,
        probe_versions=probe_capabilities,
        probe_tools=probe_capabilities,
    )
    write_capability_map(workspace_dir, cap_data)
    cap_summary = render_capability_prompt_summary(cap_data)

    stagnant = 0
    rounds_log: List[Dict[str, Any]] = []
    stop_reason = f"MAX_ROUNDS_REACHED({max_rounds}/{max_rounds})"
    _clear_pause_checkpoint(ops_room_dir)

    for rnd in range(1, max_rounds + 1):
        if (ops_room_dir / "PAUSE_FOUNDRY").exists():
            _write_pause_checkpoint(ops_room_dir, "layer1_council", rnd, max(0, max_rounds - rnd))
            stop_reason = f"PAUSED_BY_OPERATOR(round={rnd})"
            break
        pipeline.phase("BUILD_TEAM", round=rnd, builders=[], judges=[])
        board_text = (workspace_dir / "BOARD.md").read_text(encoding="utf-8", errors="ignore")
        board_tail = board_text[-9000:]
        fb_file = ops_room_dir / "COUNCIL_FEEDBACK.md"
        restore_council_feedback(ops_room_dir)
        council_feedback = (
            fb_file.read_text(encoding="utf-8", errors="ignore")
            if fb_file.is_file() and not fb_file.is_symlink()
            else ""
        )

        remote = backend == "ssh" and executor is run_agent_local
        round_cfg = eff_ssh_cfg
        if remote:
            try:
                sync_ssh_builder_profiles(eff_ssh_cfg, builders)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                import sys as _sys
                print(f"[darkbox-foundry] ssh builder profile sync skipped: {type(exc).__name__}", file=_sys.stderr)
            baseline = _snapshot_workspace(workspace_dir)
            round_cfg = upload_round(eff_ssh_cfg, workspace_dir)

        def _invoke(idx: int, spec: AgentSpec) -> Dict[str, Any]:
            if stagger_sec > 0 and idx > 0:
                deadline = time.monotonic() + idx * stagger_sec
                while time.monotonic() < deadline:
                    if (ops_room_dir / "PAUSE_FOUNDRY").exists():
                        return {**spec.slots(), "agent": spec.id, "adapter": spec.adapter, "ok": False, "rc": 0, "elapsed_sec": 0.0, "rate_limited": False}
                    time.sleep(min(0.1, max(0.0, deadline - time.monotonic())))
            if (ops_room_dir / "PAUSE_FOUNDRY").exists():
                return {**spec.slots(), "agent": spec.id, "adapter": spec.adapter, "ok": False, "rc": 0, "elapsed_sec": 0.0, "rate_limited": False}
            prompt = build_peer_prompt(
                spec.id, rnd, len(builders), board_tail,
                mission_text=mission_text, report_language=report_language,
                arsenal_dir=round_cfg.remote_arsenal if remote else arsenal_dir,
                timeout_sec=round_timeout_sec,
                capability_summary=cap_summary,
                council_feedback=council_feedback,
            )
            exec_kwargs: Dict[str, Any] = {"read_only": False, "arsenal_dir": arsenal_dir, "timeout_sec": round_timeout_sec}
            if executor is run_agent_local:
                exec_kwargs.update({
                    "backend": backend,
                    "docker_image": docker_image,
                    "docker_network": docker_network,
                    "allow_oauth_egress": allow_oauth_egress,
                    "arsenal_writable": arsenal_writable,
                    "env_config": eff_env_cfg,
                    "config_dir": config_dir,
                    "ssh_config": round_cfg,
                })
            try:
                res = run_with_failover(executor, spec, prompt, workspace_dir,
                                        on_slot=lambda s: pipeline.agent(s, "builders"), **exec_kwargs)
            except ValueError:
                raise
            except Exception as exc:
                import sys as _sys
                print(
                    f"[darkbox-foundry] builder {spec.id} crashed: {type(exc).__name__}: {exc}",
                    file=_sys.stderr,
                )
                res = ExecResult(
                    ok=False,
                    rc=-1,
                    stdout="",
                    stderr=f"{type(exc).__name__}: {exc}",
                    elapsed_sec=0.0,
                    rate_limited=False,
                    cmd=[],
                )
            benched = bool(not res.ok and res.rc == 75 and res.rate_limited)
            pipeline.agent(spec, "builders", "done" if res.ok else ("benched" if benched else "failed"))
            inbox_path = workspace_dir / "inbox" / f"r{rnd:03d}_{spec.id.lower()}.md"
            if res.ok and res.stdout.strip() and not inbox_path.is_file():
                inbox_path.write_text(res.stdout.strip()[-2400:] + "\n", encoding="utf-8")
            return {
                **spec.slots(),
                "agent": spec.id,
                "adapter": spec.adapter,
                "ok": res.ok,
                "rc": res.rc,
                "elapsed_sec": res.elapsed_sec,
                "rate_limited": res.rate_limited,
                "benched": benched,
                "bench_reason": res.stderr if benched else "",
            }

        turn_results: List[Dict[str, Any]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(builders))) as ex:
            futs = [ex.submit(_invoke, i, spec) for i, spec in enumerate(builders)]
            for fut in concurrent.futures.as_completed(futs):
                turn_results.append(fut.result())

        pipeline.phase("MERGE_SYNC")
        if remote:
            download_round(round_cfg, workspace_dir, baseline)
            try:
                download_remote_arsenal_skills(round_cfg, arsenal_dir)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                import sys as _sys
                print(f"[darkbox-foundry] ssh arsenal skill pull skipped: {type(exc).__name__}", file=_sys.stderr)
        merge_res = merge_inbox_and_commit(workspace_dir, rnd)
        # Re-sync any newly created Arsenal soft & hard skills across all vendors immediately
        sync_all_profiles(
            local_sync_targets,
            rules_file=rules_file,
            skill_roots=skill_roots,
            extra_skill_dirs=eff_env_cfg.extra_skill_dirs,
            base_dir=config_dir,
            portable=backend != "local" or judge_backend == "docker",
        )
        if remote:
            try:
                sync_ssh_builder_profiles(eff_ssh_cfg, builders)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                import sys as _sys
                print(f"[darkbox-foundry] ssh post-round profile sync skipped: {type(exc).__name__}", file=_sys.stderr)
        if (ops_room_dir / "PAUSE_FOUNDRY").exists():
            _write_pause_checkpoint(ops_room_dir, "layer1_council", rnd, max(0, max_rounds - rnd))
            stop_reason = f"PAUSED_BY_OPERATOR(round={rnd})"
            break

        votes = merge_res["complete_votes"]
        code_changes = int(merge_res["code_changes"])
        stagnant = 0 if code_changes > 0 else (stagnant + 1)

        reached_stagnation = stagnation_limit > 0 and rnd >= 2 and stagnant >= stagnation_limit
        final_review = backend == "demo" or len(votes) >= consensus_quorum or rnd >= max_rounds or reached_stagnation
        jmode = "council" if final_review else "fast"
        builder_profiles = [pathlib.Path(p).expanduser() for b in builders for p in b.profile_dirs]
        judge_res = run_hybrid_judge(
            workspace_dir,
            ops_room_dir,
            judges,
            verify_cmd=verify_cmd,
            pass_threshold=pass_threshold,
            mode=jmode, report_language=report_language,
            judge_timeout_sec=judge_timeout_sec,
            verify_timeout_sec=normalize_verify_timeout(verify_timeout_sec),
            arsenal_dir=arsenal_dir,
            profile_dirs=builder_profiles,
            executor=executor,
            builder_results=turn_results, pipeline=pipeline,
            demo=backend == "demo",
            backend=backend, judge_backend=judge_backend, docker_image=docker_image, docker_network=docker_network,
            ssh_config=eff_ssh_cfg,
        )
        verdict_msg = format_board_verdict_note(judge_res, jmode)
        inject_board_note(workspace_dir, f"HOST GATE VERDICT — Round {rnd:03d}", verdict_msg)

        rounds_log.append({
            "round": rnd,
            "ok_agents": sum(1 for t in turn_results if t["ok"]),
            "total_agents": len(builders),
            "agents": judge_res["layer1"]["builders"],
            "code_changes": code_changes,
            "complete_votes": votes,
            "judge_pass": judge_res["final_pass"],
            "judge_score": judge_res["final_score"],
        })

        if judge_res["final_pass"]:
            stop_reason = f"HYBRID_JUDGE_PASSED(score={judge_res['final_score']},round={rnd})"
            break
        if reached_stagnation:
            stop_reason = f"STAGNATION_AUTO_STOP({stagnant}_empty_rounds,round={rnd})"
            break

    return {
        "ok": True,
        "init": init_res,
        "capabilities": cap_data,
        "stop_reason": stop_reason,
        "rounds_completed": len(rounds_log),
        "rounds": rounds_log,
    }

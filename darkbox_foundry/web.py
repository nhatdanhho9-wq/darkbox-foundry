"""Live HUD server with workspace, Council, project controls and host tool telemetry."""
from __future__ import annotations

import dataclasses
import hmac
import ipaddress
import json
import mimetypes
import os
import pathlib
import re
import secrets
import shlex
import socket
import stat
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Sequence

from .adapters import AgentSpec, ExecResult, describe_isolation, run_agent_local
from .capabilities import EnvironmentConfig, ToolSpec, discover_capabilities, write_capability_map
from .capabilities import parse_environment_config, parse_tool_specs
from .doctor import seed_profiles_from_home, validate_cli_slots
from .hud import HUD_HTML
from .hud_address import bind_host
from .preview import Preview
from . import accounts, advisor as advisor_api, live, quota, settings
from .http_body import read_http_body
from .judge import (
    DEFAULT_JUDGE_TIMEOUT_SEC,
    DEFAULT_VERIFY_TIMEOUT_SEC,
    detect_verify_cmd,
    format_board_verdict_note,
    move_project_verdicts,
    normalize_judge_timeout,
    normalize_verify_timeout,
    restore_council_feedback,
    run_hybrid_judge,
)
from .mcp_server import PROTOCOL_VERSIONS, stdio_entry, validate_patch
from .profile_egress import collect_roster_profile_fingerprints, redact_profile_text
from .sandbox import clear_pause_state, read_pause_checkpoint, run_foundry_loop
from .separate_box import SeparateBoxManager
from .ssh_backend import SSHConfig, parse_ssh_config
from .workspace import (
    GitHubDeviceLoginManager,
    _private_name,
    board_is_safe,
    ensure_arsenal,
    export_workspace_zip,
    ZipSecretError,
    git_pull_workspace,
    git_push_workspace,
    host_git_auth_status,
    import_project,
    import_uploaded_project,
    init_workspace,
    inject_board_note,
    list_runs,
    prepare_separate_box,
    read_board,
    resolve_archived_run,
    switch_run,
    workspace_git_status,
)

SKIP_DIRS = {".git", "node_modules", "target", ".venvs", "venv", "__pycache__"}


def _public_environment(env: Dict[str, Any]) -> Dict[str, Any]:
    """Expose device and mount overrides. Never send raw environment values."""
    return {
        "gpu": bool(env.get("gpu")),
        "extra_devices": list(env.get("extra_devices") or []),
        "extra_mounts": list(env.get("extra_mounts") or []),
        "extra_ports": list(env.get("extra_ports") or []),
        "extra_hosts": list(env.get("extra_hosts") or []),
        "extra_env_preview": dict(env.get("extra_env_preview") or {}),
    }


def _hud_visible(name: str) -> bool:
    return not (name.startswith(".") or name in SKIP_DIRS or _private_name(name))


def _safe_workspace_path(workspace_dir: pathlib.Path, rel: str) -> Optional[pathlib.Path]:
    try:
        root = workspace_dir.resolve()
        path = pathlib.Path(rel)
        if path.anchor or not path.parts:
            return None
        target = root
        for part in path.parts:
            if not _hud_visible(part):
                return None
            target /= part
            if target.is_symlink():
                return None
        if target.resolve().is_relative_to(root) and target.is_file() and target.stat().st_nlink == 1:
            return target
    except (OSError, RuntimeError, ValueError):
        return None
    return None


def _collect_workspace_state(
    *,
    name: str,
    backend: str,
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    arsenal_dir: pathlib.Path,
    ops_room_dir: pathlib.Path,
    fingerprints: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    pause_file = ops_room_dir / "PAUSE_FOUNDRY"
    paused = pause_file.exists()
    checkpoint = read_pause_checkpoint(ops_room_dir) if paused else {}
    raw_board = read_board(workspace_dir)
    if backend != "demo":
        raw_board = redact_profile_text(raw_board, fingerprints)
    board_md = raw_board[-40000:]

    screenshots: List[str] = []
    files: List[str] = []
    if workspace_dir.is_dir():
        # A merge can move an inbox file between directory enumeration and stat.
        all_files = []
        # /api/live holds the project lock. Prune before descending so a large
        # dependency tree or Git history cannot stall a pending switch.
        for parent, dirs, names in os.walk(workspace_dir):
            folder = pathlib.Path(parent)
            dirs[:] = [d for d in dirs if _hud_visible(d) and not (folder / d).is_symlink()]
            for name_in_dir in names:
                if not _hud_visible(name_in_dir):
                    continue
                path = folder / name_in_dir
                try:
                    info = path.lstat()
                except FileNotFoundError:
                    continue
                if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    all_files.append((info.st_mtime, path))
        for _, fp in sorted(all_files, reverse=True):
            rel = fp.relative_to(workspace_dir).as_posix()
            if rel.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                if len(screenshots) < 12:
                    screenshots.append(rel)
            elif len(files) < 60:
                files.append(rel)

    latest_verdict: Dict[str, Any] = {}
    vdir = ops_room_dir / "verdicts"
    if vdir.is_dir():
        vs = sorted(vdir.glob("*.json"))
        if vs:
            try:
                latest_verdict = json.loads(vs[-1].read_text(encoding="utf-8"))
                # Redact profile & pattern secrets BEFORE bounding the HTTP transcript.
                layer = latest_verdict.get("layer1") or {}
                evidence = layer.get("verification") if isinstance(layer, dict) else None
                if backend != "demo":
                    if isinstance(layer, dict):
                        if isinstance(evidence, dict):
                            for key in ("stdout", "stderr"):
                                if key in evidence and isinstance(evidence[key], str):
                                    evidence[key] = redact_profile_text(evidence[key], fingerprints)
                        if isinstance(layer.get("verify_tail"), str):
                            layer["verify_tail"] = redact_profile_text(layer["verify_tail"], fingerprints)
                        checks = layer.get("checks")
                        if isinstance(checks, dict) and isinstance(checks.get("secret_hits"), list):
                            checks["secret_hits"] = [
                                redact_profile_text(str(item), fingerprints) for item in checks["secret_hits"]
                            ]
                    l2 = latest_verdict.get("layer2")
                    if isinstance(l2, dict) and isinstance(l2.get("judges"), list):
                        for jrow in l2["judges"]:
                            if not isinstance(jrow, dict):
                                continue
                            if isinstance(jrow.get("summary"), str):
                                jrow["summary"] = redact_profile_text(jrow["summary"], fingerprints)
                            for list_key in ("blockers", "strengths", "advisories"):
                                if isinstance(jrow.get(list_key), list):
                                    jrow[list_key] = [
                                        redact_profile_text(str(item), fingerprints) for item in jrow[list_key]
                                    ]
                # Keep a bounded transcript in the HTTP body. The verdict file keeps the full log.
                if isinstance(evidence, dict):
                    for key in ("stdout", "stderr"):
                        raw = str(evidence.get(key) or "")
                        if len(raw) > 1800:
                            evidence[key] = raw[:400] + "\n…\n" + raw[-1200:]
            except Exception:
                pass

    return {
        "ok": True,
        "name": name,
        "backend": backend,
        "paused": paused,
        "resume_stage": checkpoint.get("next_stage", ""),
        "resume_round": checkpoint.get("round", 0),
        "remaining_rounds": checkpoint.get("remaining_rounds", 0),
        "board_md": board_md,
        "screenshots": screenshots,
        "files": files,
        "latest_verdict": latest_verdict,
        "arsenal": ensure_arsenal(arsenal_dir),
        "runs": list_runs(workspace_dir, runs_archive_dir, arsenal_dir),
    }


def _dedupe_action_needed(alerts: Sequence[str], *, limit: int = 8) -> List[str]:
    """Collapse exact and near-duplicate ACTION_NEEDED reminders across rounds into concise entries."""
    groups: List[Dict[str, Any]] = []
    for raw in alerts:
        text = " ".join(str(raw or "").split()).strip(" -*•")
        if not text:
            continue
        norm = re.sub(r"[^\w\s]+", " ", text.lower(), flags=re.UNICODE)
        tokens = {tok for tok in norm.split() if len(tok) >= 3}
        matched = None
        for grp in groups:
            if grp["norm"] == norm:
                matched = grp
                break
            g_tokens = grp["tokens"]
            if tokens and g_tokens:
                shared = len(tokens & g_tokens)
                smaller = min(len(tokens), len(g_tokens))
                if smaller >= 3 and (shared / smaller) >= 0.55:
                    matched = grp
                    break
        if matched is not None:
            matched["count"] += 1
            matched["text"] = text
            matched["tokens"] |= tokens
        else:
            groups.append({"text": text, "norm": norm, "tokens": set(tokens), "count": 1})
    rendered = [
        f"{g['text']} (×{g['count']})" if g["count"] > 1 else g["text"]
        for g in groups
    ]
    return rendered[-max(1, int(limit)):]


def create_hud_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8787,
    name: str = "DarkBox Foundry",
    backend: str = "local",
    judge_backend: str = "host",
    verify_cmd: Optional[Sequence[str]] = None,
    pass_threshold: int = 85,
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    arsenal_dir: pathlib.Path,
    ops_room_dir: pathlib.Path,
    builders: Sequence[AgentSpec] = (),
    judges: Sequence[AgentSpec] = (),
    rules_file: Optional[pathlib.Path] = None,
    skills_dir: Optional[pathlib.Path] = None,
    docker_image: str = "darkbox-foundry-sandbox:latest",
    docker_network: str = "none",
    allow_oauth_egress: bool = False,
    arsenal_writable: bool = False,
    env_config: Optional[EnvironmentConfig | Dict[str, Any]] = None,
    tools: Sequence[ToolSpec | Dict[str, Any]] = (),
    config_dir: Optional[pathlib.Path] = None,
    config_path: Optional[pathlib.Path] = None,
    profiles_root: Optional[pathlib.Path] = None,
    home_dir: Optional[pathlib.Path] = None,
    device_manager: Optional[accounts.DeviceLoginManager] = None,
    ssh_config: Optional[SSHConfig | Dict[str, Any]] = None,
    preview_url: str = "",
    preview_cmd: Optional[Sequence[str]] = None,
    copilot: Optional[dict] = None,
    advisor: Optional[dict] = None,
    advisor_config: Optional[dict] = None,
    ui_language: str = "en",
    report_language: str = "en",
    max_rounds: int = 3,
    stagnation_limit: int = 2,
    consensus_quorum: int = 2,
    round_timeout_sec: int = 1800,
    judge_timeout_sec: int = DEFAULT_JUDGE_TIMEOUT_SEC,
    verify_timeout_sec: int = DEFAULT_VERIFY_TIMEOUT_SEC,
    mcp_token: Optional[str] = None,
    external_running: Optional[threading.Event] = None,
    external_mission: str = "",
    executor: Callable[..., ExecResult] = run_agent_local,
) -> ThreadingHTTPServer:
    from .mcp_server import MCPServer, resolve_token

    host = bind_host(host)
    ops_room_dir.mkdir(parents=True, exist_ok=True)
    if advisor_config is not None:
        advisor = advisor_config
    if advisor is not None:
        copilot = advisor
    env_config = parse_environment_config(env_config)
    tools = parse_tool_specs(tools)
    languages = {"ui_language": settings.language(ui_language), "report_language": settings.language(report_language)}
    tuning = dict(max_rounds=settings.round_count(max_rounds), consensus_quorum=consensus_quorum,
                  round_timeout_sec=round_timeout_sec, pass_threshold=pass_threshold,
                  judge_timeout_sec=normalize_judge_timeout(judge_timeout_sec),
                  verify_timeout_sec=normalize_verify_timeout(verify_timeout_sec))
    pause_file = ops_room_dir / "PAUSE_FOUNDRY"
    switch_pause = "stop_and_switch\n"
    verify_override_file = ops_room_dir / "project_verify_cmd.json"

    def _effective_verify_cmd() -> Optional[List[str]]:
        if verify_override_file.is_file() and not verify_override_file.is_symlink():
            try:
                saved = json.loads(verify_override_file.read_text(encoding="utf-8"))
                if isinstance(saved, list) and saved and all(isinstance(s, str) and s.strip() for s in saved):
                    return list(saved)
            except (OSError, ValueError):
                pass
        return list(verify_cmd) if verify_cmd else None

    def _set_project_verify_cmd(cmd: Optional[Sequence[str]]) -> None:
        if cmd:
            verify_override_file.write_text(json.dumps(list(cmd)), encoding="utf-8")
        else:
            verify_override_file.unlink(missing_ok=True)

    builders_list: List[AgentSpec] = list(builders)
    judges_list: List[AgentSpec] = list(judges)
    copilot_cfg: Optional[dict] = dict(copilot) if copilot else None
    pilot = advisor_api.configure(copilot_cfg)
    pilot_lock = threading.Lock()
    # Serialize CLI turns separately. State polling and role edits need the roster lock.
    advice_lock = threading.Lock()
    demo_connected = {"codex", "claude", "grok"}
    auto_quota_lock = threading.Lock()
    auto_quota_last: Dict[str, float] = {}
    auto_quota_inflight: set[str] = set()

    def _schedule_quota_probe(adapter: str, profile_path: pathlib.Path, *, force: bool = False) -> None:
        if backend == "demo" or closed:
            return
        ad = str(adapter or "").strip().lower()
        if ad not in ("codex", "agy", "grok"):
            return
        if ad == "grok" and os.name != "posix":
            return
        try:
            resolved = profile_path.expanduser().resolve()
        except OSError:
            return
        if not resolved.is_dir():
            return
        if ad == "codex" and not quota.has_codex_relay_config(resolved) and not dev_mgr.which_fn("codex"):
            return
        if ad in ("agy", "grok") and not dev_mgr.which_fn(ad):
            return
        key = f"{ad}:{resolved}"
        now_m = time.monotonic()
        with auto_quota_lock:
            if key in auto_quota_inflight:
                return
            if not force and (now_m - auto_quota_last.get(key, 0.0)) < 120.0:
                return
            auto_quota_inflight.add(key)
            auto_quota_last[key] = now_m

        def _run_probe() -> None:
            try:
                quota.probe_slot_quota(ad, resolved, which_fn=dev_mgr.which_fn, timeout_sec=8.0)
            except Exception:
                pass
            finally:
                with auto_quota_lock:
                    auto_quota_inflight.discard(key)
                    auto_quota_last[key] = time.monotonic()

        threading.Thread(target=_run_probe, daemon=True).start()

    def _sync_slot_rules_and_skills(adapter: str, profile_path: pathlib.Path) -> None:
        if backend == "demo" or closed:
            return
        ad = str(adapter or "").strip().lower()
        if ad not in accounts.SUPPORTED_ADAPTERS:
            return
        try:
            accounts.ensure_adapter_headless_auth_files(ad, profile_path)
            from .skill_sync import sync_all_profiles
            skill_roots = [p for p in (skills_dir, arsenal_dir / "skills") if p is not None]
            sync_all_profiles(
                [AgentSpec(id=profile_path.name, adapter=ad, model="default", profile_dir=str(profile_path))],
                rules_file=rules_file,
                skill_roots=skill_roots,
                extra_skill_dirs=env_config.extra_skill_dirs,
                base_dir=config_dir,
                portable=(backend != "local" or judge_backend == "docker"),
            )
        except Exception as exc:
            import sys as _sys
            print(f"[darkbox-foundry] slot skill sync skipped adapter={ad}: {type(exc).__name__}", file=_sys.stderr)

    def _schedule_ssh_profile_sync(adapter: str, profile_path: pathlib.Path, remote_slot: Optional[str] = None) -> None:
        if backend != "ssh" or ssh_config is None or closed:
            return
        ad = str(adapter or "").strip().lower()
        if ad not in accounts.SUPPORTED_ADAPTERS:
            return
        try:
            eff_ssh = parse_ssh_config(ssh_config)
        except (ValueError, TypeError):
            return
        disp_remote = remote_slot or accounts._display_slot_under_root(
            profile_path,
            profiles_root=dev_mgr.profiles_root,
            display_profiles_root=getattr(dev_mgr, "display_profiles_root", None),
            home_dir=dev_mgr.home_dir,
        )

        def _run_ssh_sync() -> None:
            try:
                _sync_slot_rules_and_skills(ad, profile_path)
                from .remote_workspace import sync_ssh_profile_slot
                sync_ssh_profile_slot(eff_ssh, ad, profile_path, disp_remote)
            except Exception as exc:
                import sys as _sys
                print(f"[darkbox-foundry] ssh profile sync failed adapter={ad} slot={disp_remote}: {type(exc).__name__}", file=_sys.stderr)

        threading.Thread(target=_run_ssh_sync, daemon=True).start()

    def _on_slot_authed(ad: str, p: pathlib.Path) -> None:
        _sync_slot_rules_and_skills(ad, p)
        _schedule_quota_probe(ad, p, force=True)
        _schedule_ssh_profile_sync(ad, p)

    if device_manager is not None:
        dev_mgr = device_manager
        if dev_mgr.on_login_success is None:
            dev_mgr.on_login_success = _on_slot_authed
    else:
        eff_profiles_root, eff_display_root = (
            (profiles_root, profiles_root)
            if backend == "demo"
            else accounts.infer_profiles_root(
                builders_list,
                judges_list,
                copilot_cfg,
                home_dir=home_dir,
                explicit_profiles_root=profiles_root,
            )
        )
        dev_mgr = accounts.DeviceLoginManager(
            profiles_root=eff_profiles_root,
            display_profiles_root=eff_display_root,
            home_dir=home_dir,
            on_login_success=_on_slot_authed,
        )
    gh_login_mgr = GitHubDeviceLoginManager(which_fn=dev_mgr.which_fn)

    def role_telemetry(builders, judges, advisor):
        demo_profiles = {}

        def row(spec):
            return live.role_snapshot(
                spec,
                demo=backend == "demo",
                demo_profiles=demo_profiles,
                home_dir=dev_mgr.home_dir,
                demo_connected=demo_connected,
            )

        b_rows = [row(b) for b in builders]
        j_rows = [dict(row(j), focus=j.focus) for j in judges]
        a_row = row(advisor)
        if backend != "demo":
            quota.unify_shared_email_role_quotas([*b_rows, *j_rows, a_row])
        return dict(builders=b_rows, judges=j_rows, advisor_agent=a_row)

    # One complete, validated roster per HUD. A newer valid save replaces the
    # pending one. Keep the running worker's snapshot intact until it exits.
    pending_roles_save = None
    roles_save_error = ""
    persist_roles = backend != "demo" and config_path is not None

    def _apply_roles(new_builders, new_judges, new_copilot, new_pilot):
        """Commit under worker_lock. Publish only after a successful disk write."""
        nonlocal copilot_cfg, pilot, roles_save_error
        preview_text = ""
        if persist_roles or backend == "demo":
            current = config_path.read_text(encoding="utf-8") if persist_roles and config_path.is_file() else ""
            preview_text = accounts.update_foundry_toml_roles(
                current, builders=new_builders, judges=new_judges, copilot=new_copilot)
            if persist_roles:
                accounts.write_toml_atomic(config_path, preview_text)
        builders_list[:] = new_builders
        judges_list[:] = new_judges
        with pilot_lock:
            copilot_cfg = new_copilot
            pilot = new_pilot
        roles_save_error = ""
        if backend != "demo" and not closed:
            roster_specs: List[AgentSpec] = [*new_builders, *new_judges]
            if new_copilot and str(new_copilot.get("adapter") or "").strip():
                ad_c = str(new_copilot.get("adapter") or "").strip().lower()
                c_dirs = [str(p).strip() for p in (new_copilot.get("profile_dirs") or ([new_copilot.get("profile_dir")] if new_copilot.get("profile_dir") else [])) if str(p or "").strip()]
                if c_dirs:
                    roster_specs.append(AgentSpec(id="Command Advisor", adapter=ad_c, model="default", profile_dirs=c_dirs))
            seen_sync: set[tuple[str, str]] = set()
            for spec in roster_specs:
                ad_s = str(spec.adapter or "").strip().lower()
                if ad_s not in accounts.SUPPORTED_ADAPTERS:
                    continue
                for raw_p in spec.profile_dirs:
                    p_str = str(raw_p or "").strip()
                    if not p_str or p_str == "~" or (ad_s, p_str) in seen_sync:
                        continue
                    seen_sync.add((ad_s, p_str))
                    local_p = (dev_mgr.home_dir / p_str[2:]) if p_str.startswith("~/") else pathlib.Path(p_str).expanduser()
                    if local_p.is_dir():
                        _sync_slot_rules_and_skills(ad_s, local_p)
                        if spec in new_builders:
                            _schedule_ssh_profile_sync(ad_s, local_p, remote_slot=p_str)
        return preview_text

    def _flush_pending_roles():
        nonlocal pending_roles_save, roles_save_error
        if pending_roles_save is None or _running():
            return
        roles, pending_roles_save = pending_roles_save, None
        try:
            _apply_roles(*roles)
            _invalidate_fp_cache()
        except (OSError, ValueError):
            roles_save_error = "Could not save queued roles. Check the config and save again."

    def _roster_snapshot():
        with worker_lock:
            # A co-hosted foreground run can finish between HTTP polls.
            _flush_pending_roles()
            status = dict(pending_roles_save=pending_roles_save is not None, roles_save_error=roles_save_error)
            return (list(builders_list), list(judges_list), pilot,
                    dict(copilot_cfg) if copilot_cfg else None, status)

    def _active_profile_dirs(
        cur_builders: Sequence[AgentSpec],
        cur_judges: Sequence[AgentSpec],
        cur_pilot: Optional[AgentSpec],
    ) -> List[pathlib.Path]:
        if backend == "demo":
            return []
        return [
            pathlib.Path(p).expanduser()
            for agent in (*cur_builders, *cur_judges, *([cur_pilot] if cur_pilot else ()))
            for p in agent.profile_dirs
            if p
        ]

    fp_cache: Dict[str, Any] = {"key": None, "at": 0.0, "fp": None}
    fp_cache_lock = threading.Lock()

    def _invalidate_fp_cache() -> None:
        with fp_cache_lock:
            fp_cache["at"] = 0.0
            fp_cache["fp"] = None

    def _active_profile_fingerprints(
        cur_builders: Sequence[AgentSpec],
        cur_judges: Sequence[AgentSpec],
        cur_pilot: Optional[AgentSpec],
        *,
        fresh: bool = False,
    ) -> Dict[str, Any]:
        if backend == "demo":
            return {}
        b_dirs = [pathlib.Path(p).expanduser() for b in cur_builders for p in b.profile_dirs]
        other_dirs = [
            pathlib.Path(p).expanduser()
            for agent in (*cur_judges, *([cur_pilot] if cur_pilot else ()))
            for p in agent.profile_dirs
        ]
        cache_key = (tuple(str(p) for p in b_dirs), tuple(str(p) for p in other_dirs))
        now_m = time.monotonic()
        if not fresh:
            with fp_cache_lock:
                if fp_cache["fp"] is not None and fp_cache["key"] == cache_key and (now_m - fp_cache["at"]) < 15.0:
                    return fp_cache["fp"]
        fp = collect_roster_profile_fingerprints(b_dirs, other_dirs)
        with fp_cache_lock:
            fp_cache["key"] = cache_key
            fp_cache["at"] = time.monotonic()
            fp_cache["fp"] = fp
        return fp

    def state():
        cur_builders, cur_judges, cur_pilot, cur_copilot, status = _roster_snapshot()
        active_fp = _active_profile_fingerprints(cur_builders, cur_judges, cur_pilot)
        data = _collect_workspace_state(
            name=name, backend=backend, workspace_dir=workspace_dir,
            runs_archive_dir=runs_archive_dir, arsenal_dir=arsenal_dir,
            ops_room_dir=ops_room_dir, fingerprints=active_fp,
        )
        data["live_status"] = live.snapshot(ops_room_dir)
        data["stop_reason"] = (worker_state.get("last_result") or {}).get("stop_reason", "")
        data["judge_backend"] = judge_backend
        data.update(status)
        data["copilot"] = advisor_api.DEMO_LABEL if backend == "demo" else (cur_pilot.adapter if cur_pilot else "")
        data["advisor"] = cur_pilot.adapter if cur_pilot else ""
        data.update(role_telemetry(cur_builders, cur_judges, cur_pilot))
        data["advisor_quota"] = data["advisor_agent"]["quota"]
        data.update(languages)
        data["mcp_token_required"] = bool(mcp.token)
        cur_vcmd = _effective_verify_cmd()
        data["verify_cmd"] = cur_vcmd
        data["detected_verify_cmd"] = None if cur_vcmd else detect_verify_cmd(
            workspace_dir, use_host_python=(backend in ("local", "demo") and judge_backend == "host")
        )
        data["account_gate"] = accounts.roster_account_gate(
            backend=backend,
            builders=cur_builders,
            judges=cur_judges,
            copilot=cur_copilot,
            home_dir=dev_mgr.home_dir,
        )
        return data

    def _accounts_state(*, trigger_auto_quota: bool = False) -> Dict[str, Any]:
        cur_builders, cur_judges, cur_pilot, cur_copilot, status = _roster_snapshot()
        data = accounts.collect_accounts_state(
            backend=backend,
            judge_backend=judge_backend,
            builders=cur_builders,
            judges=cur_judges,
            copilot=cur_copilot,
            config_path=config_path,
            profiles_root=dev_mgr.profiles_root,
            display_profiles_root=getattr(dev_mgr, "display_profiles_root", None),
            home_dir=dev_mgr.home_dir,
            device_manager=dev_mgr,
            demo_connected=demo_connected,
            which_fn=dev_mgr.which_fn,
        )

        data.update(role_telemetry(cur_builders, cur_judges, cur_pilot))
        data.update(status)
        data["advisor"] = data["advisor_agent"]
        data["docker_network"] = docker_network
        data["allow_oauth_egress"] = allow_oauth_egress
        if trigger_auto_quota and backend != "demo" and not closed:
            for v in data.get("vendors") or []:
                vad = str(v.get("adapter") or "")
                if vad not in ("codex", "agy", "grok"):
                    continue
                for slot in v.get("slots") or []:
                    if not slot.get("authenticated"):
                        continue
                    q = slot.get("quota") or {}
                    missing_q = (
                        q.get("five_hour_pct") is None
                        and q.get("weekly_pct") is None
                        and q.get("remaining_tokens") is None
                    )
                    if not missing_q:
                        continue
                    raw_p = str(slot.get("path") or "").strip()
                    if not raw_p:
                        continue
                    target_p = (dev_mgr.home_dir / raw_p[2:]) if raw_p.startswith("~/") else pathlib.Path(raw_p)
                    _schedule_quota_probe(vad, target_p, force=False)
        return data

    worker_lock = threading.RLock()

    def apply_settings(patch):
        with worker_lock:
            for key in languages.keys() & patch.keys():
                languages[key] = settings.language(patch[key])
            for key in tuning.keys() & patch.keys():
                tuning[key] = int(patch[key])

    explicit_mcp = bool((mcp_token or os.environ.get("FOUNDRY_MCP_TOKEN", "")).strip())
    mcp_secret = resolve_token(host, ops_room_dir, mcp_token)
    mcp = MCPServer(
        workspace_dir,
        ops_room_dir,
        config_path,
        lambda: server.server_address,
        mcp_secret,
        apply_settings,
        defaults={
            **tuning,
            **languages,
            "backend": backend,
            "judge_backend": judge_backend,
            "docker_network": docker_network,
        },
        loopback_open=bool(mcp_secret) and not explicit_mcp,
    )
    preview = Preview(workspace_dir, preview_cmd if backend == "local" else None)
    box_manager = SeparateBoxManager()
    closed = False
    capability_lock = threading.Lock()
    last_probe = 0.0
    snapshot: Dict[str, Any] = {}

    def _capabilities(*, refresh: bool = False) -> Dict[str, Any]:
        # Share bounded host probes across tabs. Never send command strings to the browser.
        nonlocal snapshot, last_probe
        with capability_lock:
            if refresh or not snapshot or time.monotonic() - last_probe >= 15:
                snapshot = discover_capabilities(
                    workspace_dir=workspace_dir, arsenal_dir=arsenal_dir,
                    env_config=env_config, tools=tools, probe_versions=False, tool_timeout_sec=2,
                )
                last_probe = time.monotonic()
            return snapshot

    brief_file = ops_room_dir / "advisor_brief.json"

    def _load_persisted_brief() -> Dict[str, Any]:
        empty = {"text": "", "ts": "", "source_verdict_ts": "", "running": False, "error": ""}
        if backend == "demo" or not brief_file.is_file():
            return empty
        try:
            raw = json.loads(brief_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return empty
        if not isinstance(raw, dict) or not str(raw.get("text") or "").strip():
            return empty
        return {
            "text": str(raw.get("text") or ""),
            "ts": str(raw.get("ts") or ""),
            "source_verdict_ts": str(raw.get("source_verdict_ts") or ""),
            "running": False,
            "error": "",
        }

    def _save_persisted_brief(payload: Dict[str, Any]) -> None:
        if backend == "demo":
            return
        try:
            ops_room_dir.mkdir(parents=True, exist_ok=True)
            tmp = ops_room_dir / f".advisor_brief.{os.getpid()}.{secrets.token_hex(4)}.tmp"
            tmp.write_text(
                json.dumps(
                    {
                        "text": str(payload.get("text") or ""),
                        "ts": str(payload.get("ts") or ""),
                        "source_verdict_ts": str(payload.get("source_verdict_ts") or ""),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            os.replace(tmp, brief_file)
        except OSError:
            pass

    advisor_brief: Dict[str, Any] = _load_persisted_brief()
    # Old tabs can survive a HUD restart on the same port. Keep the random
    # starting point and subsequent increments exact in JavaScript numbers.
    project_epoch = secrets.randbits(52)
    workspace_write_seq = 0

    def _mark_workspace_write() -> None:
        nonlocal workspace_write_seq
        workspace_write_seq += 1

    def _clear_advisor_brief() -> None:
        nonlocal project_epoch
        project_epoch += 1
        _mark_workspace_write()
        advisor_brief.update({"text": "", "ts": "", "source_verdict_ts": "", "running": False, "error": ""})
        if backend != "demo":
            try:
                brief_file.unlink(missing_ok=True)
            except OSError:
                pass

    def _refresh_active_roster_quotas() -> None:
        if backend == "demo" or closed or executor is not run_agent_local:
            return
        with worker_lock:
            specs = [*builders_list, *judges_list]
            cp = dict(copilot_cfg) if copilot_cfg else None
        seen: set[str] = set()
        for spec in specs:
            ad = str(spec.adapter or "").strip().lower()
            if ad not in ("codex", "agy", "grok"):
                continue
            for raw_p in spec.profile_dirs:
                key = f"{ad}:{raw_p}"
                if key in seen:
                    continue
                seen.add(key)
                p = (dev_mgr.home_dir / raw_p[2:]) if str(raw_p).startswith("~/") else pathlib.Path(str(raw_p))
                _schedule_quota_probe(ad, p, force=True)
        if cp and str(cp.get("adapter") or "").strip().lower() in ("codex", "agy", "grok"):
            ad = str(cp["adapter"]).strip().lower()
            for raw_p in (cp.get("profile_dirs") or ([cp["profile_dir"]] if cp.get("profile_dir") else [])):
                p = (dev_mgr.home_dir / raw_p[2:]) if str(raw_p).startswith("~/") else pathlib.Path(str(raw_p))
                _schedule_quota_probe(ad, p, force=True)

    def _publish_brief(epoch: int, context: dict, reply: str) -> bool:
        # Project transitions and publication share the same lock. Never hold it during CLI I/O.
        with worker_lock:
            if epoch != project_epoch:
                return False
            advisor_brief.update({
                "text": reply,
                "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                "source_verdict_ts": str((context.get("latest_verdict") or {}).get("ts") or ""),
                "running": False,
                "error": "",
            })
            _save_persisted_brief(advisor_brief)
            return True

    def _trigger_auto_brief() -> None:
        """Synthesize a post-run executive brief automatically via Command Advisor in the background."""
        if closed or backend == "demo" or executor is not run_agent_local:
            return
        with pilot_lock:
            cur_pilot = pilot
        if not cur_pilot:
            return
        with worker_lock:
            if advisor_brief.get("running"):
                return
            brief_epoch = project_epoch
            advisor_brief.update(running=True, error="")

        def _bg_brief() -> None:
            try:
                with advice_lock:
                    with worker_lock:
                        if brief_epoch != project_epoch:
                            return
                        ctx = state()
                        ctx["running"] = _running()
                        start_write_seq = workspace_write_seq
                    ctx["copilot"] = cur_pilot.adapter
                    ctx["judge_backend"] = judge_backend
                    reply = advisor_api.advise(
                        advisor_api.BRIEF_DEFAULT_QUESTION,
                        ctx, workspace_dir, cur_pilot,
                        docker_image, docker_network, arsenal_dir=arsenal_dir,
                        ops_room_dir=ops_room_dir, mode="executive_brief",
                        judge_backend=judge_backend, report_language=languages["report_language"],
                        allow_oauth_egress=allow_oauth_egress,
                        tamper_check_valid=lambda: (
                            not _running() and project_epoch == brief_epoch and workspace_write_seq == start_write_seq
                        ),
                    )
                    _publish_brief(brief_epoch, ctx, reply)
            except Exception as exc:
                with worker_lock:
                    if brief_epoch == project_epoch:
                        advisor_brief.update(running=False, error=f"Auto-brief skipped ({type(exc).__name__}).")

        threading.Thread(target=_bg_brief, daemon=True).start()

    def _running() -> bool:
        return bool(worker_state["running"] or (external_running and external_running.is_set()))

    worker_state: Dict[str, Any] = {"running": False, "last_result": None, "thread": None}

    def _infer_current_slug() -> str:
        board = read_board(workspace_dir)
        if board:
            first = board.splitlines()[0]
            first = re.sub(r"^#\s*Shared Message Board\s*[-—:]?\s*", "", first, flags=re.IGNORECASE).strip()[:48]
            slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", first).strip("_").lower()
            if slug:
                return slug
        return "saved_project"

    def _launch_background_rounds(extra_rounds: int, checkpoint=None) -> bool:
        with worker_lock:
            if not builders_list:
                return False
            if _running():
                return True
            run_builders = list(builders_list)
            run_language = languages["report_language"]
            limits = dict(tuning)
            limits["max_rounds"] = settings.round_count(extra_rounds or tuning["max_rounds"])
            run_judges = list(judges_list)
            run_advisor = pilot
            preview.stop()
            if not checkpoint:
                clear_pause_state(ops_room_dir)
            worker_state["resume_pending"] = False
            if not checkpoint:
                worker_state["rounds_before_pause"] = []
            worker_state["last_result"] = None
            worker_state["running"] = True
            worker_state["error"] = ""
            _mark_workspace_write()

        def _bg() -> None:
            try:
                mission = workspace_dir / "MISSION.md"
                brief = ""
                if mission.is_file() and not mission.is_symlink() and mission.stat().st_size <= 1_000_000:
                    brief = mission.read_text(encoding="utf-8", errors="replace")
                if checkpoint and external_mission and project_epoch == initial_epoch:
                    brief = external_mission
                res = run_foundry_loop(
                    mission_text=brief, report_language=run_language, **limits,
                    resume_checkpoint=checkpoint, stagnation_limit=stagnation_limit,
                    checkpoint_before_dispatch=True,
                    workspace_dir=workspace_dir,
                    runs_archive_dir=runs_archive_dir,
                    arsenal_dir=arsenal_dir,
                    ops_room_dir=ops_room_dir,
                    builders=run_builders,
                    judges=run_judges,
                    advisor=run_advisor,
                    rules_file=rules_file,
                    skills_dir=skills_dir,
                    judge_backend=judge_backend,
                    verify_cmd=(verify_cmd if checkpoint and external_running is not None
                                and project_epoch == initial_epoch else _effective_verify_cmd()),
                    backend=backend,
                    docker_image=docker_image,
                    docker_network=docker_network,
                    allow_oauth_egress=allow_oauth_egress,
                    arsenal_writable=arsenal_writable,
                    stagger_sec=0.0 if executor is not run_agent_local else 2.0,
                    env_config=env_config, tools=tools, config_dir=config_dir,
                    ssh_config=ssh_config,
                    executor=executor,
                )
                if checkpoint and worker_state.get("rounds_before_pause"):
                    res["rounds"] = worker_state["rounds_before_pause"] + res["rounds"]
                    res["rounds_completed"] = len(res["rounds"])
                worker_state["rounds_before_pause"] = res.get("rounds", [])
                worker_state["last_result"] = res
            except Exception as error:
                worker_state["error"] = f"Run failed ({type(error).__name__}). Check the server log."
                raise
            finally:
                should_brief = False
                with worker_lock:
                    worker_state["running"] = False
                    worker_state["thread"] = None
                    # A late Pause may arrive between the terminal verdict and this lock.
                    stopped = (worker_state["last_result"] or {}).get("stop_reason", "")
                    held = stopped.startswith("PAUSED_BY_OPERATOR")
                    if worker_state["error"] and checkpoint and read_pause_checkpoint(ops_room_dir):
                        # An interrupted review is retryable until the verdict is recorded.
                        pause_file.touch(exist_ok=True)
                        worker_state["resume_pending"] = False
                    elif not held:
                        clear_pause_state(ops_room_dir)
                        worker_state["resume_pending"] = False
                    _flush_pending_roles()
                    if not closed and not worker_state["error"] and not _resume_if_pending():
                        preview.start()
                        should_brief = not held
                if should_brief:
                    _trigger_auto_brief()
                    _refresh_active_roster_quotas()

        bg_thread = threading.Thread(target=_bg, daemon=True)
        with worker_lock:
            worker_state["thread"] = bg_thread
        bg_thread.start()
        return True

    def _resume_if_pending() -> str:
        # Request and teardown both hold worker_lock. Only one may restart the loop.
        if closed or _running() or not worker_state.pop("resume_pending", False) or pause_file.exists():
            return ""
        checkpoint = read_pause_checkpoint(ops_room_dir)
        if not checkpoint:
            (ops_room_dir / "pause_checkpoint.json").unlink(missing_ok=True)
            return ""
        if not _launch_background_rounds(0, checkpoint):
            pause_file.touch(exist_ok=True)
            return ""
        return checkpoint["next_stage"]

    def _launch_judge_only(mode: str = "council") -> bool:
        with worker_lock:
            if _running():
                return False
            run_builders = list(builders_list)
            run_judges = list(judges_list)
            run_language = languages["report_language"]
            pass_thr = int(tuning["pass_threshold"])
            judge_timeout = tuning["judge_timeout_sec"]
            verify_timeout = tuning["verify_timeout_sec"]
            clear_pause_state(ops_room_dir)
            worker_state["resume_pending"] = False
            worker_state["last_result"] = None
            worker_state["running"] = True
            worker_state["error"] = ""
            _mark_workspace_write()

        def _bg_judge() -> None:
            pipeline = live.Pipeline(ops_room_dir)
            try:
                builder_profiles = [pathlib.Path(p).expanduser() for b in run_builders for p in b.profile_dirs]
                judge_res = run_hybrid_judge(
                    workspace_dir,
                    ops_room_dir,
                    run_judges,
                    verify_cmd=_effective_verify_cmd(),
                    pass_threshold=pass_thr,
                    judge_timeout_sec=judge_timeout,
                    verify_timeout_sec=verify_timeout,
                    mode=mode,
                    report_language=run_language,
                    arsenal_dir=arsenal_dir,
                    profile_dirs=builder_profiles,
                    executor=executor,
                    pipeline=pipeline,
                    demo=backend == "demo",
                    backend=backend,
                    judge_backend=judge_backend,
                    docker_image=docker_image,
                    docker_network=docker_network,
                    ssh_config=ssh_config,
                )
                verdict_msg = format_board_verdict_note(judge_res, mode, suffix=" (judge-only)")
                inject_board_note(workspace_dir, "HOST GATE VERDICT — Judge Only", verdict_msg)
                worker_state["last_result"] = {
                    "ok": True,
                    "mode": "judge_only",
                    "judge_mode": mode,
                    "judge": judge_res,
                    "stop_reason": f"JUDGE_ONLY_DONE(score={judge_res['final_score']})",
                }
            except Exception as error:
                worker_state["error"] = f"Judge run failed ({type(error).__name__}). Check the server log."
                raise
            finally:
                should_brief = False
                try:
                    pipeline.phase("IDLE")
                finally:
                    with worker_lock:
                        worker_state["running"] = False
                        worker_state["thread"] = None
                        clear_pause_state(ops_room_dir)
                        worker_state["resume_pending"] = False
                        _flush_pending_roles()
                        should_brief = not closed and not worker_state["error"]
                if should_brief:
                    _trigger_auto_brief()
                    _refresh_active_roster_quotas()

        bg_thread = threading.Thread(target=_bg_judge, daemon=True)
        with worker_lock:
            worker_state["thread"] = bg_thread
        bg_thread.start()
        return True

    class HudHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send(self, code: int, body: bytes, ctype: str = "text/html; charset=utf-8") -> None:
            self.send_response(code)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _mcp_method_not_allowed(self) -> None:
            if not mcp.authorized(self):
                body = b'{"error":"Bearer token required"}'
                self.send_response(401)
                self.send_header("Content-Type", "application/json")
                if mcp.oauth:
                    self.send_header("WWW-Authenticate", mcp.oauth.www_authenticate(self))
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            negotiated = self.headers.get("MCP-Protocol-Version")
            if negotiated is not None and negotiated not in PROTOCOL_VERSIONS:
                self._send(400, b'{"error":"Unsupported MCP-Protocol-Version"}', "application/json")
                return
            self.send_response(405)
            self.send_header("Allow", "POST")
            self.send_header("Content-Type", "application/json")
            body = b'{"error":"Use POST /mcp with JSON-RPC 2.0"}'
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_DELETE(self) -> None:
            if urllib.parse.urlparse(self.path).path == "/mcp":
                self._mcp_method_not_allowed()
                return
            self._send(404, b"not found", "text/plain")

        def do_HEAD(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/mcp":
                if not mcp.authorized(self):
                    self.send_response(401)
                    if mcp.oauth:
                        self.send_header("WWW-Authenticate", mcp.oauth.www_authenticate(self))
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("MCP-Protocol-Version", PROTOCOL_VERSIONS[-1])
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(
                200 if parsed.path in (
                    "/",
                    "/index.html",
                    "/.well-known/oauth-protected-resource",
                    "/.well-known/oauth-protected-resource/mcp",
                    "/.well-known/oauth-authorization-server",
                    "/.well-known/openid-configuration",
                ) else 404
            )
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_OPTIONS(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/mcp" or parsed.path.startswith(("/.well-known/", "/oauth/")):
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, MCP-Protocol-Version")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send(404, b"not found", "text/plain")

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if mcp.oauth and mcp.oauth.handle_get(self, parsed.path, parsed.query):
                return
            if parsed.path in ("/", "/index.html"):
                self._send(200, HUD_HTML.encode("utf-8"))
                return
            if parsed.path == "/mcp":
                self._mcp_method_not_allowed()
                return
            if parsed.path == "/demo/pulse" and backend == "demo":
                pulse = pathlib.Path(__file__).with_name("pulse.html").read_bytes()
                if languages["ui_language"] == "vi":
                    pulse = pulse.replace(b'<html lang="en">', b'<html lang="vi">', 1)
                self._send(200, pulse)
                return
            if parsed.path == "/api/live":
                # Sample running state under worker_lock BEFORE reading BOARD.md / verdicts so
                # running=False never returns a torn pre-verdict board snapshot.
                with worker_lock:
                    running_now = _running()
                    active_epoch = project_epoch
                    brief_snapshot = dict(advisor_brief)
                    preview_down = bool(preview.command and not preview.running())
                    preview_err = preview.error
                    worker_err = worker_state.get("error") or ""
                    # Keep the board, project title and brief on the same epoch.
                    data = state()
                sample = backend == "demo" and "pulse.png" in data["screenshots"]
                data["preview_url"] = "" if preview_down else (
                    "/demo/pulse" if sample else advisor_api.preview(
                        workspace_dir, preview_url, env_config, self.server.server_port
                    )
                )
                data["preview_error"] = preview_err
                data["judge_backend"] = judge_backend
                data["running"] = running_now
                if self._trusted_operator():
                    data["mcp_stdio"] = stdio_entry(config_path, demo=backend == "demo")
                data["advisor_brief"] = brief_snapshot
                data["project_epoch"] = active_epoch
                data["separate_boxes"] = box_manager.list_boxes()
                data["worker_error"] = redact_profile_text(
                    worker_err or preview_err,
                    _active_profile_fingerprints(*_roster_snapshot()[:3]),
                ) if backend != "demo" and (worker_err or preview_err) else (worker_err or preview_err)
                data["isolation"] = describe_isolation(
                    backend=backend,
                    docker_network=docker_network,
                    allow_oauth_egress=allow_oauth_egress,
                    arsenal_writable=arsenal_writable,
                    ssh_config=ssh_config,
                )
                caps = _capabilities()
                data["capabilities"] = {
                    "generated_at": caps["generated_at"], "tools_online": caps["tools_online"],
                    "tools_total": caps["tools_total"], "toolchains_count": caps["toolchains_count"],
                    "scopes": {
                        "tools_online": "Declared [[tools]] probes that passed check_cmd or an endpoint. Not host toolchains.",
                        "toolchains_count": "Compilers and runtimes found on the host PATH. Not the container image and not arsenal bin/.",
                        "arsenal_binaries": "Files in arsenal_dir/bin ($EVO_ARSENAL/bin). Independent of the toolchain count.",
                    },
                    "toolchains": [{"name": c["name"], "status": c["status"]} for c in caps["toolchains"]],
                    "tools": [{k: t.get(k, "") for k in ("name", "kind", "description", "usage_hint", "status", "latency_ms")}
                              for t in caps["tools"]],
                    "environment": _public_environment(caps.get("environment") or {}),
                    "arsenal": data["arsenal"],
                }
                data["tools"] = data["capabilities"]["tools"]
                alerts = re.findall(r"(?im)^[ \t>*#-]*ACTION_NEEDED:[ \t]*(.+)$", data["board_md"])
                if backend != "demo" and not data["account_gate"]["ready"]:
                    alerts.append("Đăng nhập trước khi chạy." if languages["ui_language"] == "vi"
                                  else "Sign in before starting a round.")
                for tool in data["tools"]:
                    if tool["status"] == "offline":
                        alerts.append(tool["name"] + (" chưa kết nối" if languages["ui_language"] == "vi" else " offline"))
                data["action_needed"] = _dedupe_action_needed(alerts, limit=8)
                self._send(200, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return
            if parsed.path == "/api/accounts":
                qs = urllib.parse.parse_qs(parsed.query)
                sid = (qs.get("session_id") or [""])[0].strip()
                session_view = dev_mgr.get_session(sid) if sid else None
                if backend == "demo" and session_view and session_view.get("logged_in"):
                    demo_connected.add("codex")
                payload = _accounts_state(trigger_auto_quota=True)
                if sid:
                    payload["session"] = session_view
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return
            if parsed.path == "/api/git/status":
                qs = urllib.parse.parse_qs(parsed.query)
                gh_sid = (qs.get("session_id") or [""])[0].strip()
                if backend == "demo":
                    with worker_lock:
                        git_epoch = project_epoch
                    payload = {
                        "ok": True,
                        "demo": True,
                        "is_repo": True,
                        "branch": "main",
                        "head": "demo000",
                        "head_subject": "Demo preview workspace",
                        "remote_name": "origin",
                        "remote_url": "https://github.com/example/pulse-monitor.git",
                        "has_remote": True,
                        "upstream": "origin/main",
                        "ahead": 0,
                        "behind": 0,
                        "dirty_code_files": [],
                        "dirty_runtime_files": [],
                        "recent_commits": ["demo000 Demo preview workspace"],
                        "suggested_branch": "darkbox/demo-sync",
                        "git_auth": {"connected": False, "method": "none", "user": "", "gh_installed": False},
                        "github_login": None,
                        "running": _running(),
                    }
                else:
                    with worker_lock:
                        git_epoch = project_epoch
                        payload = workspace_git_status(workspace_dir)
                    payload["demo"] = False
                    payload["git_auth"] = host_git_auth_status(which_fn=dev_mgr.which_fn)
                    payload["github_login"] = (
                        gh_login_mgr.get_session(gh_sid) if gh_sid else gh_login_mgr.latest()
                    )
                    payload["running"] = _running()
                payload["project_epoch"] = git_epoch
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return
            if parsed.path == "/api/workspace/download.zip":
                qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
                try:
                    with worker_lock:
                        if "project_epoch" in qs and qs["project_epoch"] != [str(project_epoch)]:
                            self._send(409, b'{"ok":false,"error":"PROJECT_CHANGED"}', "application/json")
                            return
                        _flush_pending_roles()
                        active_dirs = _active_profile_dirs(list(builders_list), list(judges_list), pilot)
                        active_fp = (
                            _active_profile_fingerprints(list(builders_list), list(judges_list), pilot, fresh=True)
                            if backend != "demo"
                            else None
                        )
                        raw_zip = export_workspace_zip(
                            workspace_dir,
                            profile_dirs=active_dirs,
                            fingerprints=active_fp,
                        )
                        slug = _infer_current_slug() or "workspace"
                except ZipSecretError as exc:
                    self._send(400, json.dumps({"ok": False, "error": str(exc), "file": exc.filename,
                                                "line": exc.line}).encode("utf-8"), "application/json")
                    return
                except (ValueError, OSError) as exc:
                    self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{slug}.zip"')
                self.send_header("Content-Length", str(len(raw_zip)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw_zip)
                return
            if parsed.path == "/api/file":
                rel = (urllib.parse.parse_qs(parsed.query).get("path") or [""])[0]
                fp = _safe_workspace_path(workspace_dir, rel)
                if not fp:
                    self._send(404, b'{"ok":false,"error":"not_found"}', "application/json")
                    return
                with fp.open(encoding="utf-8", errors="replace") as stream:
                    content = stream.read(120512)
                if backend != "demo":
                    cur_builders, cur_judges, cur_pilot, _, _ = _roster_snapshot()
                    active_fp = _active_profile_fingerprints(cur_builders, cur_judges, cur_pilot, fresh=True)
                    content = redact_profile_text(content, active_fp, include_patterns=False)
                content = content[:120000]
                self._send(200, json.dumps({"ok": True, "path": rel, "content": content}, ensure_ascii=False).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/img":
                rel = (urllib.parse.parse_qs(parsed.query).get("path") or [""])[0]
                fp = _safe_workspace_path(workspace_dir, rel)
                if not fp:
                    self._send(404, b"not found", "text/plain")
                    return
                ctype = mimetypes.guess_type(str(fp))[0]
                if ctype not in {"image/png", "image/jpeg", "image/webp"}:
                    self._send(404, b"not found", "text/plain")
                    return
                self._send(200, fp.read_bytes(), ctype)
                return
            self._send(404, b"not found", "text/plain")

        def _trusted_operator(self):
            # A forwarded Host or a DNS rebinding request must not disclose the token.
            try:
                hostname = urllib.parse.urlsplit("//" + self.headers.get("Host", "")).hostname
            except ValueError:
                return False
            if (ipaddress.ip_address(self.client_address[0]).is_loopback
                    and hostname in {"localhost", "127.0.0.1", "::1"}
                    and not any(key.lower().startswith(("forwarded", "x-forwarded-", "x-real-ip"))
                                for key in self.headers)):
                return True
            supplied = self.headers.get("Authorization", "").encode()
            return bool(mcp.token and hmac.compare_digest(supplied, ("Bearer " + mcp.token).encode()))

        def _handle_settings(self, path, body):
            nonlocal tools, env_config, judge_backend, docker_network, allow_oauth_egress
            persistent = backend != "demo" and config_path is not None
            if path == "/api/settings/language":
                patch = {k: settings.language(body[k]) for k in languages if k in body}
                if not patch and ("language" in body or "lang" in body):
                    chosen = body["language"] if "language" in body else body["lang"]
                    patch = dict.fromkeys(languages, settings.language(chosen))
                if not patch:
                    raise ValueError("Choose ui_language or report_language.")
                if persistent:
                    text = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
                    accounts.write_toml_atomic(config_path, settings.patch_table(text, "foundry", patch))
                apply_settings(patch)
                return dict(ok=True, saved_to_disk=persistent, **languages)
            if path == "/api/settings/runtime":
                if _running():
                    raise ValueError("Wait for the current run to finish before changing runtime settings.")
                patch: Dict[str, Any] = {}
                new_judge_backend = judge_backend
                new_docker_network = docker_network
                new_allow_oauth_egress = allow_oauth_egress
                if "judge_backend" in body:
                    jb = str(body["judge_backend"]).strip().lower()
                    if jb not in ("host", "docker"):
                        raise ValueError("judge_backend must be 'host' or 'docker'.")
                    new_judge_backend = jb
                    patch["judge_backend"] = jb
                if "docker_cloud_oauth" in body:
                    val = body["docker_cloud_oauth"]
                    if not isinstance(val, bool):
                        raise ValueError("docker_cloud_oauth requires a boolean.")
                    new_docker_network = "bridge" if val else "none"
                    new_allow_oauth_egress = val
                    patch["docker_network"] = new_docker_network
                    patch["allow_oauth_egress"] = new_allow_oauth_egress
                if not patch:
                    raise ValueError("Choose judge_backend or docker_cloud_oauth.")
                if persistent:
                    text = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
                    accounts.write_toml_atomic(config_path, settings.patch_table(text, "foundry", patch))
                judge_backend = new_judge_backend
                docker_network = new_docker_network
                allow_oauth_egress = new_allow_oauth_egress
                return dict(
                    ok=True,
                    saved_to_disk=persistent,
                    judge_backend=judge_backend,
                    docker_network=docker_network,
                    allow_oauth_egress=allow_oauth_egress,
                    docker_cloud_oauth=bool(allow_oauth_egress and docker_network == "bridge"),
                    accounts=_accounts_state(trigger_auto_quota=False),
                )
            if (workspace_dir / "CAPABILITY_MAP.md").is_symlink():
                raise ValueError("Expected a regular capability map.")
            if path != "/api/capabilities/refresh":
                if _running():
                    raise ValueError("Wait for the current run to finish before changing tools.")
                name, spec, overrides = settings.tool_request(body, remove=path.endswith("/remove"))
                updated = [t for t in tools if t.name != name]
                if spec:
                    updated.append(spec)
                elif len(updated) == len(tools):
                    raise ValueError("Unknown tool.")
                for mount in overrides.get("extra_mounts", []):
                    base = (config_dir or pathlib.Path.cwd()).resolve()
                    source = (base / mount.split(":", 1)[0]).resolve()
                    protected = [ops_room_dir.resolve(), dev_mgr.profiles_root.resolve(), runs_archive_dir.resolve()]
                    protected.extend(pathlib.Path(p).expanduser().resolve()
                                     for agent in [*builders_list, *judges_list] for p in agent.profile_dirs)
                    if pilot:
                        protected.extend(pathlib.Path(p).expanduser().resolve() for p in pilot.profile_dirs)
                    if any(source.is_relative_to(p) or p.is_relative_to(source) for p in protected):
                        raise ValueError("Mounts cannot include private factory directories.")
                    if not source.is_relative_to(base) or source == base:
                        raise ValueError("Only read-only project subdirectories can be mounted.")
                if persistent:
                    text = config_path.read_text(encoding="utf-8") if config_path.exists() else ""
                    text = settings.patch_tool(text, name, spec)
                    if overrides:
                        text = settings.patch_table(text, "environment", overrides)
                    accounts.write_toml_atomic(config_path, text)
                with capability_lock:
                    tools = updated
                    env_config = dataclasses.replace(env_config, **overrides)
            caps = _capabilities(refresh=True)
            _mark_workspace_write()
            write_capability_map(workspace_dir, caps)
            return dict(ok=True, tools_online=caps["tools_online"], tools_total=caps["tools_total"],
                        saved_to_disk=persistent and path != "/api/capabilities/refresh")

        def _current_project(self, body: dict) -> bool:
            # Hold worker_lock from this check through the write. JSON booleans
            # and floats compare equal to Python integers but are not epochs.
            epoch = body.get("project_epoch")
            if type(epoch) is int and epoch == project_epoch:
                return True
            self._send(409, b'{"ok":false,"error":"PROJECT_CHANGED"}', "application/json")
            return False

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/mcp":
                return mcp.http(self)
            origin = self.headers.get("Origin")
            host = self.headers.get("Host", "")
            if origin and origin not in ("http://" + host, "https://" + host):
                try:
                    read_http_body(self, limit=65536)
                except (ValueError, OverflowError, OSError):
                    pass
                self._send(403, b'{"ok":false,"error":"origin_mismatch"}', "application/json")
                return
            if mcp.oauth and mcp.oauth.handle_post(self, parsed.path):
                return
            try:
                max_body = 60_000_000 if parsed.path == "/api/new-project-upload" else 100_000
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 <= n <= max_body:
                    raise ValueError
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
                rounds = body.get("extra_rounds", tuning["max_rounds"])
            except (ValueError, TypeError, OverflowError):
                self._send(400, b'{"ok":false,"error":"invalid_request"}', "application/json")
                return
            if parsed.path == "/api/operator/check":
                if not self._trusted_operator():
                    self._send(401, b'{"ok":false}', "application/json")
                else:
                    self._send(200, b'{"ok":true}', "application/json")
                return
            if parsed.path == "/api/mcp/token":
                if not self._trusted_operator():
                    self._send(401, b'{"ok":false,"error":"Open this HUD locally to reveal the token."}', "application/json")
                    return
                self._send(200, json.dumps(dict(ok=True, token=mcp.token or "")).encode(), "application/json")
                return
            if parsed.path in {"/api/settings/language", "/api/settings/runtime", "/api/tools/add", "/api/tools/remove",
                               "/api/capabilities/refresh"}:
                if backend != "demo" and parsed.path in {"/api/tools/add", "/api/tools/remove", "/api/settings/runtime"} and not self._trusted_operator():
                    self._send(401, b'{"ok":false,"error":"Local access or a valid Bearer token required."}', "application/json")
                    return
                try:
                    with worker_lock:
                        result = self._handle_settings(parsed.path, body)
                except (ValueError, TypeError) as exc:
                    self._send(400, json.dumps(dict(ok=False, error=str(exc))).encode(), "application/json")
                    return
                except OSError:
                    self._send(500, b'{"ok":false,"error":"Unable to save settings or capability map."}', "application/json")
                    return
                self._send(200, json.dumps(result).encode(), "application/json")
                return
            if parsed.path in ("/api/advisor", "/api/copilot", "/api/advisor/brief"):
                is_brief = parsed.path == "/api/advisor/brief"
                with worker_lock:
                    # Legacy API clients can still request advice on the active
                    # project. The HUD always supplies its displayed epoch.
                    if "project_epoch" in body and not self._current_project(body):
                        return
                    request_epoch = project_epoch
                raw_msg = body.get("message") or body.get("question")
                message = (
                    str(raw_msg).strip() if isinstance(raw_msg, str) and raw_msg.strip()
                    else (advisor_api.BRIEF_DEFAULT_QUESTION if is_brief else "")
                )
                if not 0 < len(message) <= 3000:
                    self._send(400, b'{"ok":false,"error":"Enter 1 to 3000 characters."}', "application/json")
                    return
                with pilot_lock:
                    cur_pilot = pilot
                if not cur_pilot and backend != "demo":
                    self._send(409, b'{"ok":false,"error":"Assign a Command Advisor in Accounts & Roles or connect an AI via MCP."}', "application/json")
                    return
                try:
                    with advice_lock:
                        with worker_lock:
                            if request_epoch != project_epoch:
                                self._send(409, b'{"ok":false,"error":"PROJECT_CHANGED"}', "application/json")
                                return
                            context = state()
                            context["running"] = _running()
                            start_write_seq = workspace_write_seq
                        if backend != "demo":
                            context["copilot"] = cur_pilot.adapter
                        context["judge_backend"] = judge_backend
                        reply = advisor_api.advise(
                            message, context, workspace_dir, cur_pilot,
                            docker_image, docker_network, arsenal_dir=arsenal_dir,
                            ops_room_dir=ops_room_dir,
                            mode="executive_brief" if is_brief else "chat",
                            judge_backend=judge_backend, report_language=languages["report_language"],
                            allow_oauth_egress=allow_oauth_egress,
                            tamper_check_valid=lambda: (
                                not _running() and project_epoch == request_epoch and workspace_write_seq == start_write_seq
                            ),
                        )
                        if is_brief:
                            current = _publish_brief(request_epoch, context, reply)
                        else:
                            with worker_lock:
                                current = request_epoch == project_epoch
                    if not current:
                        self._send(409, b'{"ok":false,"error":"PROJECT_CHANGED"}', "application/json")
                        return
                    payload = dict(ok=True, reply=reply, label=context["copilot"], mode="executive_brief" if is_brief else "chat")
                    self._send(200, json.dumps(payload).encode(), "application/json")
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                    if "ADVISOR_READONLY_VIOLATION" in str(exc):
                        hint = "Command Advisor read-only guard blocked a workspace modification."
                    else:
                        hint = (
                            "Command Advisor CLI failed in host mode. Check the CLI login, binary on PATH, and network."
                            if judge_backend == "host"
                            else "Check the Docker image, CLI login and network."
                        )
                    self._send(502, json.dumps({"ok": False, "error": hint}).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/accounts/connect":
                self._handle_accounts_connect(body)
                return
            if parsed.path == "/api/accounts/save":
                self._handle_accounts_save(body)
                return
            if parsed.path == "/api/git/login":
                if backend == "demo":
                    self._send(400, b'{"ok":false,"error":"GitHub login is disabled in demo mode."}', "application/json")
                    return
                try:
                    sess = gh_login_mgr.start()
                except FileNotFoundError as exc:
                    self._send(400, json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8"), "application/json")
                    return
                except OSError as exc:
                    self._send(502, json.dumps({"ok": False, "error": f"Failed to start GitHub login ({type(exc).__name__})."}).encode("utf-8"), "application/json")
                    return
                self._send(200, json.dumps({"ok": True, "session": sess}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return
            if parsed.path in ("/api/git/pull", "/api/git/push"):
                with worker_lock:
                    if not self._current_project(body):
                        return
                    if backend == "demo":
                        self._send(400, b'{"ok":false,"error":"Git pull/push is disabled in demo mode."}', "application/json")
                        return
                    if _running():
                        self._send(409, b'{"ok":false,"error":"Wait for the current run to finish."}', "application/json")
                        return
                    try:
                        if parsed.path == "/api/git/pull":
                            _mark_workspace_write()
                            res = git_pull_workspace(
                                workspace_dir,
                                branch=str(body.get("branch") or ""),
                                token=str(body.get("token") or ""),
                            )
                            res["message"] = (
                                f"Pulled {len(res['commits'])} commit(s) ({res['old_head']} -> {res['new_head']}) and logged [GIT SYNC] to BOARD.md."
                                if res["updated"]
                                else f"Already up to date on {res['branch']} ({res['new_head']})."
                            )
                        else:
                            _mark_workspace_write()
                            _flush_pending_roles()
                            active_dirs = _active_profile_dirs(list(builders_list), list(judges_list), pilot)
                            active_fp = _active_profile_fingerprints(
                                list(builders_list), list(judges_list), pilot, fresh=True
                            )
                            res = git_push_workspace(
                                workspace_dir,
                                target_branch=str(body.get("branch") or ""),
                                remote_url=str(body.get("remote_url") or ""),
                                commit_message=str(body.get("commit_message") or ""),
                                token=str(body.get("token") or ""),
                                include_runtime_files=bool(body.get("include_runtime_files", False)),
                                profile_dirs=active_dirs,
                                fingerprints=active_fp,
                            )
                            res["message"] = f"Pushed {res['head']} to origin/{res['branch']}."
                    except ValueError as exc:
                        self._send(400, json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8"), "application/json")
                        return
                    except (OSError, subprocess.SubprocessError) as exc:
                        self._send(500, json.dumps({"ok": False, "error": f"Git operation failed ({type(exc).__name__})."}).encode("utf-8"), "application/json")
                        return
                self._send(200, json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return
            if parsed.path in ("/api/switch", "/api/switch-run"):
                self._handle_switch(body)
                return
            if parsed.path == "/api/separate-boxes/stop":
                try:
                    target_port = int(body.get("port") or 0)
                except (TypeError, ValueError):
                    target_port = 0
                if target_port <= 0:
                    self._send(400, b'{"ok":false,"error":"invalid_port"}', "application/json")
                    return
                stopped = box_manager.stop_box(target_port)
                self._send(
                    200 if stopped else 404,
                    json.dumps({"ok": stopped, "port": target_port, "separate_boxes": box_manager.list_boxes()}).encode("utf-8"),
                    "application/json",
                )
                return
            with worker_lock:
                # Validate the displayed project before even flushing queued roles.
                # Keep the lock through worker startup and pause-file changes.
                if parsed.path in ("/api/start", "/api/judge", "/api/toggle-pause"):
                    if not self._current_project(body):
                        return
                if parsed.path in ("/api/inject", "/api/new-project", "/api/new-project-upload"):
                    check_epoch = parsed.path == "/api/inject" or body.get("update_mission") or "project_epoch" in body
                    if check_epoch and not self._current_project(body):
                        return
                    if body.get("update_mission") and not self._trusted_operator():
                        self._send(401, b'{"ok":false,"error":"Operator access required."}', "application/json")
                        return
                _flush_pending_roles()
                if parsed.path in ("/api/new-project", "/api/new-project-upload", "/api/judge", "/api/start") and _running():
                    self._send(409, b'{"ok":false,"error":"Wait for the current run to finish."}', "application/json")
                    return
                starts_run = (
                    parsed.path == "/api/start"
                    or (
                        body.get("auto_run") and (
                            parsed.path == "/api/inject"
                            or (parsed.path in ("/api/new-project", "/api/new-project-upload") and str(body.get("goal") or "").strip())
                        )
                    )
                )
                if starts_run:
                    try:
                        settings.round_count(rounds)
                    except ValueError as exc:
                        self._send(400, json.dumps(dict(ok=False, error=str(exc))).encode(), "application/json")
                        return
                if (parsed.path in ("/api/start", "/api/judge") or (parsed.path == "/api/inject" and starts_run)):
                    if pause_file.exists() and read_pause_checkpoint(ops_room_dir):
                        self._send(409, b'{"ok":false,"error":"Resume the paused run before starting another run or review."}', "application/json")
                        return
                if starts_run and not _running():
                    slots = validate_cli_slots(builders_list, judges_list, judge_backend=judge_backend)
                    if not slots["ok"]:
                        # Reject before archiving a project or writing an instruction.
                        reason = {"ok": False, "code": "MIN_CLI_SLOTS_REQUIRED",
                                  "error": slots["warnings"][0]}
                        self._send(409, json.dumps(reason).encode("utf-8"), "application/json")
                        return
                self._action(parsed, body, rounds)

        def _handle_accounts_connect(self, body: dict) -> None:
            action = str(body.get("action") or "").strip().lower()
            adapter = str(body.get("adapter") or "").strip().lower()
            slot_dir = str(body.get("slot_dir") or "").strip() or None

            if action == "import_home":
                if adapter and adapter not in accounts.SUPPORTED_ADAPTERS:
                    self._send(400, b'{"ok":false,"error":"Unsupported CLI adapter."}', "application/json")
                    return
                if backend == "demo":
                    targets = [adapter] if adapter else ["codex", "agy", "claude", "grok"]
                    demo_connected.update(targets)
                    seeded = [
                        {"adapter": a, "profile_dir": f"~/.darkbox-profiles/{a}-main", "copied": ["demo-preview"]}
                        for a in targets
                    ]
                    payload = {
                        "ok": True,
                        "demo": True,
                        "action": "import_home",
                        "seeded": seeded,
                        "message": "Demo preview: simulated $HOME OAuth import (host files untouched).",
                        "accounts": _accounts_state(),
                    }
                    self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                    return
                res = seed_profiles_from_home(
                    profiles_root=dev_mgr.profiles_root,
                    home_dir=dev_mgr.home_dir,
                    adapters=[adapter] if adapter else None,
                    overwrite=bool(body.get("overwrite", False)),
                )
                seeded = res.get("seeded") or []
                for item in seeded:
                    s_ad = str(item.get("adapter") or "").strip().lower()
                    s_dst = str(item.get("target") or item.get("profile_dir") or "").strip()
                    if s_ad and s_dst:
                        p_dst = (dev_mgr.home_dir / s_dst[2:]) if s_dst.startswith("~/") else pathlib.Path(s_dst)
                        _schedule_ssh_profile_sync(s_ad, p_dst, remote_slot=s_dst)
                msg = (
                    f"Imported OAuth session(s) for {', '.join(s['adapter'] for s in seeded)} into isolated profiles."
                    if seeded
                    else "No new $HOME OAuth sessions were copied (already imported or not logged in on $HOME)."
                )
                payload = {
                    "ok": True,
                    "demo": False,
                    "action": "import_home",
                    "seeded": seeded,
                    "message": msg,
                    "accounts": _accounts_state(),
                }
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                return

            if action == "device_login":
                target_ad = adapter or "codex"
                if target_ad not in accounts.DEVICE_LOGIN_ADAPTERS:
                    cmd = accounts.VENDOR_LOGIN_CMDS.get(target_ad, f"{target_ad} login")
                    self._send(
                        400,
                        json.dumps({
                            "ok": False,
                            "error": f"Browser Device Login is supported for Codex, Grok, AGY, and OpenCode. For {target_ad}, run `{cmd}` in your terminal.",
                            "login_cmd": cmd,
                        }).encode("utf-8"),
                        "application/json",
                    )
                    return
                if backend == "demo":
                    sess = dev_mgr.start_demo_device_login(target_ad, slot_dir)
                    payload = {
                        "ok": True,
                        "demo": True,
                        "action": "device_login",
                        "session": sess,
                        "accounts": _accounts_state(),
                    }
                    self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                    return
                try:
                    sess = dev_mgr.start_device_login(target_ad, slot_dir)
                except (ValueError, FileNotFoundError) as exc:
                    self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                    return
                except OSError as exc:
                    self._send(
                        502,
                        json.dumps({"ok": False, "error": f"Failed to start {target_ad} device login ({type(exc).__name__})."}).encode("utf-8"),
                        "application/json",
                    )
                    return
                payload = {
                    "ok": True,
                    "demo": False,
                    "action": "device_login",
                    "session": sess,
                    "accounts": _accounts_state(),
                }
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                return

            if action == "submit_device_code":
                sid = str(body.get("session_id") or "").strip()
                code_val = str(body.get("code") or "").strip()
                if not sid:
                    self._send(400, b'{"ok":false,"error":"Missing login session_id."}', "application/json")
                    return
                try:
                    sess = dev_mgr.submit_device_code(sid, code_val)
                except KeyError:
                    self._send(404, b'{"ok":false,"error":"Device login session not found."}', "application/json")
                    return
                except ValueError as exc:
                    self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                    return
                if backend == "demo" and sess.get("logged_in"):
                    demo_connected.add(sess.get("adapter") or "agy")
                payload = {
                    "ok": True,
                    "demo": backend == "demo",
                    "action": "submit_device_code",
                    "session": sess,
                    "accounts": _accounts_state(),
                }
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                return

            if action == "poll_device":
                sid = str(body.get("session_id") or "").strip()
                sess = dev_mgr.get_session(sid) if sid else None
                if sess is None:
                    self._send(404, b'{"ok":false,"error":"Device login session not found."}', "application/json")
                    return
                if backend == "demo" and sess.get("logged_in"):
                    demo_connected.add(sess.get("adapter") or "codex")
                payload = {
                    "ok": True,
                    "demo": backend == "demo",
                    "action": "poll_device",
                    "session": sess,
                    "accounts": _accounts_state(),
                }
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                return

            if action == "login_command":
                if adapter not in accounts.SUPPORTED_ADAPTERS:
                    self._send(400, b'{"ok":false,"error":"Unsupported CLI adapter."}', "application/json")
                    return
                payload = {
                    "ok": True,
                    "action": "login_command",
                    "adapter": adapter,
                    "login_cmd": accounts.VENDOR_LOGIN_CMDS[adapter],
                    "install_hint": accounts.VENDOR_META[adapter]["install_hint"],
                }
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                return

            if action == "clone_profile":
                if adapter not in accounts.SUPPORTED_ADAPTERS:
                    self._send(400, b'{"ok":false,"error":"Unsupported CLI adapter."}', "application/json")
                    return
                if not slot_dir:
                    self._send(400, b'{"ok":false,"error":"Missing source profile slot_dir."}', "application/json")
                    return
                target_slot_arg = str(body.get("target_slot") or "").strip() or None
                if backend == "demo":
                    acc_now = _accounts_state()
                    v_now = next((v for v in acc_now.get("vendors") or [] if v.get("adapter") == adapter), {})
                    used_slots = set(v_now.get("profile_dirs") or [])
                    idx = 2
                    cand = target_slot_arg or f"~/.darkbox-profiles/{adapter}-slot-{idx}"
                    while cand in used_slots:
                        idx += 1
                        cand = f"~/.darkbox-profiles/{adapter}-slot-{idx}"
                    payload = {
                        "ok": True,
                        "demo": True,
                        "action": "clone_profile",
                        "adapter": adapter,
                        "source_slot": slot_dir,
                        "target_slot": cand,
                        "copied": ["demo"],
                        "message": f"Demo preview: cloned {adapter} into {cand} (host files untouched).",
                        "accounts": acc_now,
                    }
                    self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                    return
                cur_builders, cur_judges, _cur_pilot, cur_copilot, _st = _roster_snapshot()
                allowed_dirs: List[pathlib.Path] = []
                for spec in (*cur_builders, *cur_judges):
                    if spec.adapter.strip().lower() == adapter:
                        for raw_p in (spec.profile_dir, *(spec.profile_dirs or ())):
                            if raw_p:
                                p_str = str(raw_p).strip()
                                allowed_dirs.append(
                                    (dev_mgr.home_dir / p_str[2:]) if p_str.startswith("~/") else pathlib.Path(p_str)
                                )
                if cur_copilot and str(cur_copilot.get("adapter") or "").strip().lower() == adapter:
                    for raw_p in (cur_copilot.get("profile_dir"), *(cur_copilot.get("profile_dirs") or ())):
                        if raw_p:
                            p_str = str(raw_p).strip()
                            allowed_dirs.append(
                                (dev_mgr.home_dir / p_str[2:]) if p_str.startswith("~/") else pathlib.Path(p_str)
                            )
                try:
                    res = accounts.clone_isolated_profile(
                        adapter,
                        slot_dir,
                        target_slot=target_slot_arg,
                        profiles_root=dev_mgr.profiles_root,
                        display_profiles_root=getattr(dev_mgr, "display_profiles_root", None),
                        home_dir=dev_mgr.home_dir,
                        allowed_source_dirs=allowed_dirs,
                    )
                except ValueError as exc:
                    self._send(400, json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8"), "application/json")
                    return
                except OSError as exc:
                    self._send(500, json.dumps({"ok": False, "error": f"Failed to clone profile ({type(exc).__name__})."}).encode("utf-8"), "application/json")
                    return
                target_path = res.pop("target_path", None)
                if isinstance(target_path, pathlib.Path):
                    _sync_slot_rules_and_skills(adapter, target_path)
                    if adapter in ("codex", "agy", "grok") and "quota_live.json" not in (res.get("copied") or ()):
                        _schedule_quota_probe(adapter, target_path, force=False)
                    _schedule_ssh_profile_sync(adapter, target_path, remote_slot=res.get("target_slot"))
                payload = {
                    **res,
                    "demo": False,
                    "action": "clone_profile",
                    "message": f"Cloned {res['source_slot']} into {res['target_slot']} — assign a role and save.",
                    "accounts": _accounts_state(),
                }
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                return

            if action in ("refresh_quota", "probe_quota"):
                if adapter and adapter not in accounts.SUPPORTED_ADAPTERS:
                    self._send(400, b'{"ok":false,"error":"Unsupported CLI adapter."}', "application/json")
                    return
                if backend == "demo":
                    payload = {
                        "ok": True,
                        "demo": True,
                        "action": action,
                        "refreshed": [],
                        "skipped": [],
                        "message": "Demo preview: local quota refresh skipped (host files untouched).",
                        "accounts": _accounts_state(),
                    }
                    self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                    return
                refreshed: List[Dict[str, Any]] = []
                skipped: List[Dict[str, Any]] = []
                targets: List[pathlib.Path] = []
                relay_targets: List[pathlib.Path] = []
                grok_bin: Optional[str] = None
                acc_before: Optional[Dict[str, Any]] = None
                if adapter in ("", "grok"):
                    if slot_dir:
                        try:
                            targets = [accounts.resolve_isolated_slot_dir(
                                slot_dir,
                                adapter="grok",
                                profiles_root=dev_mgr.profiles_root,
                                home_dir=dev_mgr.home_dir,
                            )]
                        except ValueError as exc:
                            self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                            return
                    else:
                        acc_before = _accounts_state()
                        grok_vendor = next((v for v in acc_before.get("vendors") or [] if v.get("adapter") == "grok"), None)
                        seen_targets: set[pathlib.Path] = set()
                        for item in (grok_vendor or {}).get("slots") or []:
                            if not item.get("authenticated"):
                                continue
                            raw_slot = str(item.get("path") or "").strip()
                            if not raw_slot:
                                continue
                            try:
                                resolved = (
                                    (dev_mgr.home_dir / raw_slot[2:]).resolve()
                                    if raw_slot.startswith("~/")
                                    else pathlib.Path(raw_slot).expanduser().resolve()
                                )
                            except OSError:
                                continue
                            if resolved not in seen_targets and resolved.is_dir():
                                seen_targets.add(resolved)
                                targets.append(resolved)
                    if os.name != "posix":
                        if targets or adapter == "grok":
                            skipped.append({"adapter": "grok", "reason": "posix_only"})
                    else:
                        grok_bin = dev_mgr.which_fn("grok")
                        if not grok_bin:
                            if targets or adapter == "grok":
                                skipped.append({"adapter": "grok", "reason": "binary_missing"})
                        else:
                            for target_path in targets[:16]:
                                with auto_quota_lock:
                                    auto_quota_last[f"grok:{target_path}"] = time.monotonic()
                                disp = accounts._display_path(target_path, dev_mgr.home_dir)
                                snap = quota.probe_grok_billing(target_path, binary=grok_bin, timeout_sec=6.0)
                                if isinstance(snap, dict):
                                    refreshed.append({
                                        "adapter": "grok",
                                        "slot_dir": disp,
                                        "weekly_remaining_pct": snap.get("week_pct"),
                                        "week_reset": snap.get("week_reset"),
                                    })
                                else:
                                    skipped.append({"adapter": "grok", "slot_dir": disp, "reason": "unavailable"})
                if adapter in ("", "agy"):
                    agy_targets: List[pathlib.Path] = []
                    if slot_dir:
                        try:
                            agy_targets = [accounts.resolve_isolated_slot_dir(
                                slot_dir,
                                adapter="agy",
                                profiles_root=dev_mgr.profiles_root,
                                home_dir=dev_mgr.home_dir,
                            )]
                        except ValueError as exc:
                            self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                            return
                    else:
                        if acc_before is None:
                            acc_before = _accounts_state()
                        agy_vendor = next((v for v in acc_before.get("vendors") or [] if v.get("adapter") == "agy"), None)
                        seen_agy: set[pathlib.Path] = set()
                        for item in (agy_vendor or {}).get("slots") or []:
                            if not item.get("authenticated"):
                                continue
                            raw_slot = str(item.get("path") or "").strip()
                            if not raw_slot:
                                continue
                            try:
                                resolved = (
                                    (dev_mgr.home_dir / raw_slot[2:]).resolve()
                                    if raw_slot.startswith("~/")
                                    else pathlib.Path(raw_slot).expanduser().resolve()
                                )
                            except OSError:
                                continue
                            if resolved not in seen_agy and resolved.is_dir():
                                seen_agy.add(resolved)
                                agy_targets.append(resolved)
                    agy_bin = dev_mgr.which_fn("agy")
                    if not agy_bin:
                        if agy_targets or adapter == "agy":
                            skipped.append({"adapter": "agy", "reason": "binary_missing"})
                    else:
                        for target_path in agy_targets[:16]:
                            with auto_quota_lock:
                                auto_quota_last[f"agy:{target_path}"] = time.monotonic()
                            disp = accounts._display_path(target_path, dev_mgr.home_dir)
                            snap = quota.probe_agy_usage(target_path, binary=agy_bin, timeout_sec=8.0)
                            if isinstance(snap, dict):
                                refreshed.append({
                                    "adapter": "agy",
                                    "slot_dir": disp,
                                    "five_hour_pct": snap.get("h5_pct"),
                                    "weekly_pct": snap.get("week_pct"),
                                })
                            else:
                                skipped.append({"adapter": "agy", "slot_dir": disp, "reason": "unavailable"})
                if adapter in ("", "codex"):
                    codex_official_targets: List[pathlib.Path] = []
                    if slot_dir:
                        try:
                            one = accounts.resolve_isolated_slot_dir(
                                slot_dir,
                                adapter="codex",
                                profiles_root=dev_mgr.profiles_root,
                                home_dir=dev_mgr.home_dir,
                            )
                            if quota.has_codex_relay_config(one):
                                relay_targets = [one]
                            else:
                                codex_official_targets = [one]
                        except ValueError as exc:
                            self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                            return
                    else:
                        if acc_before is None:
                            acc_before = _accounts_state()
                        codex_vendor = next((v for v in acc_before.get("vendors") or [] if v.get("adapter") == "codex"), None)
                        seen_cx: set[pathlib.Path] = set()
                        for item in (codex_vendor or {}).get("slots") or []:
                            if not item.get("authenticated"):
                                continue
                            raw_slot = str(item.get("path") or "").strip()
                            if not raw_slot:
                                continue
                            try:
                                resolved = (
                                    (dev_mgr.home_dir / raw_slot[2:]).resolve()
                                    if raw_slot.startswith("~/")
                                    else pathlib.Path(raw_slot).expanduser().resolve()
                                )
                            except OSError:
                                continue
                            if resolved in seen_cx or not resolved.is_dir():
                                continue
                            seen_cx.add(resolved)
                            if quota.has_codex_relay_config(resolved):
                                relay_targets.append(resolved)
                            else:
                                codex_official_targets.append(resolved)
                    for target_path in relay_targets[:16]:
                        with auto_quota_lock:
                            auto_quota_last[f"codex:{target_path}"] = time.monotonic()
                        disp = accounts._display_path(target_path, dev_mgr.home_dir)
                        snap = quota.probe_codex_relay_quota(target_path, timeout_sec=4.0)
                        if isinstance(snap, dict):
                            refreshed.append({
                                "adapter": "codex",
                                "slot_dir": disp,
                                "remaining_tokens": snap.get("remaining_tokens"),
                                "tokens_used": snap.get("tokens_used"),
                                "token_limit": snap.get("token_limit"),
                                "balance_tokens": snap.get("balance_tokens"),
                                "expires_at": snap.get("expires_at"),
                            })
                        else:
                            skipped.append({"adapter": "codex", "slot_dir": disp, "reason": "unavailable"})
                    codex_bin = dev_mgr.which_fn("codex")
                    if codex_bin and codex_official_targets:
                        for target_path in codex_official_targets[:16]:
                            with auto_quota_lock:
                                auto_quota_last[f"codex:{target_path}"] = time.monotonic()
                            disp = accounts._display_path(target_path, dev_mgr.home_dir)
                            snap = quota.probe_codex_rate_limits(target_path, binary=codex_bin, timeout_sec=6.0)
                            if isinstance(snap, dict):
                                refreshed.append({
                                    "adapter": "codex",
                                    "slot_dir": disp,
                                    "five_hour_pct": snap.get("h5_pct"),
                                    "weekly_pct": snap.get("week_pct"),
                                })
                            else:
                                skipped.append({"adapter": "codex", "slot_dir": disp, "reason": "unavailable"})
                grok_count = sum(1 for item in refreshed if item.get("adapter") == "grok")
                agy_count = sum(1 for item in refreshed if item.get("adapter") == "agy")
                codex_count = sum(1 for item in refreshed if item.get("adapter") == "codex")
                if grok_count and not codex_count and not agy_count:
                    msg = f"Refreshed Grok quota for {grok_count} profile(s)."
                elif codex_count and not grok_count and not agy_count:
                    msg = (
                        f"Refreshed Codex relay quota for {codex_count} profile(s)."
                        if relay_targets and not codex_official_targets
                        else f"Refreshed Codex quota for {codex_count} profile(s)."
                    )
                elif agy_count and not grok_count and not codex_count:
                    msg = f"Refreshed AGY quota for {agy_count} profile(s)."
                elif refreshed:
                    msg = f"Refreshed quota for {len(refreshed)} profile(s)."
                elif adapter == "grok" and not targets:
                    msg = "No logged-in Grok profiles found to probe."
                elif adapter == "codex" and not relay_targets and not codex_official_targets:
                    msg = "No Codex relay profiles found to probe."
                elif any(s.get("reason") == "posix_only" for s in skipped):
                    msg = "Refreshed local quota files (automatic Grok billing probe requires POSIX)."
                elif any(s.get("reason") == "binary_missing" for s in skipped):
                    msg = "Refreshed local quota files (`grok` CLI not found on PATH)."
                else:
                    msg = "Refreshed local quota files."
                payload = {
                    "ok": True,
                    "demo": False,
                    "action": action,
                    "refreshed": refreshed,
                    "skipped": skipped,
                    "message": msg,
                    "accounts": _accounts_state(),
                }
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                return

            self._send(400, b'{"ok":false,"error":"Unsupported connect action."}', "application/json")

        def _handle_accounts_save(self, body: dict) -> None:
            nonlocal pending_roles_save, roles_save_error
            with worker_lock:
                _flush_pending_roles()
                try:
                    new_builders, new_judges, new_copilot = accounts.build_roles_from_payload(
                        body,
                        judge_backend=judge_backend,
                        existing_builders=builders_list,
                        existing_judges=judges_list,
                        existing_copilot=copilot_cfg,
                        profiles_root=dev_mgr.profiles_root,
                        home_dir=dev_mgr.home_dir,
                    )
                    new_pilot = advisor_api.configure(new_copilot)
                except ValueError as exc:
                    self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                    return

                roles = (new_builders, new_judges, new_copilot, new_pilot)
                if _running():
                    pending_roles_save = roles
                    roles_save_error = ""
                    if persist_roles:
                        message = (f"Queued role changes — will auto-save to {config_path.name} and apply "
                                   "as soon as the current run finishes.")
                        message_vi = (f"Đã xếp hàng đổi vai trò — sẽ tự lưu vào {config_path.name} "
                                      "và áp dụng ngay khi lượt này kết thúc.")
                    else:
                        message = "Queued role changes — will apply in memory when the current run finishes."
                        message_vi = "Đã xếp hàng đổi vai trò — sẽ áp dụng trong bộ nhớ khi lượt này kết thúc."
                    payload = dict(ok=True, demo=backend == "demo", queued=True, saved_to_disk=False,
                                   pending_roles_save=True,
                                   message=message_vi if languages["ui_language"] == "vi" else message)
                else:
                    try:
                        toml_preview = _apply_roles(*roles)
                    except (OSError, ValueError) as exc:
                        self._send(500, json.dumps(dict(ok=False, error=f"Could not save config ({type(exc).__name__}).")).encode(),
                                   "application/json")
                        return
                    acc = _accounts_state()
                    payload = dict(ok=True, demo=backend == "demo", queued=False, saved_to_disk=persist_roles,
                                   accounts=acc, slot_validation=acc["slot_validation"])
                    if backend == "demo":
                        payload.update(toml_preview=toml_preview,
                                       message="Demo preview: roles applied in memory (host files untouched).")
                    else:
                        payload.update(config_path=config_path.name if config_path else "",
                                       message=(f"Saved roles to {config_path.name} and reloaded live roster."
                                                if persist_roles else
                                                "Reloaded live roster in memory (no config file path attached)."))
            self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")

        def _handle_switch(self, body: dict) -> None:
            rname = str(body.get("run_name") or "").strip()
            if not rname:
                self._send(400, b'{"ok":false,"error":"missing_run_name"}', "application/json")
                return
            raw_mode = body.get("mode")
            mode = "" if raw_mode is None else str(raw_mode).strip().lower()
            if mode and mode not in ("stop_and_switch", "spawn_separate"):
                self._send(
                    400,
                    json.dumps({
                        "ok": False,
                        "error": "invalid_switch_mode",
                        "choices": ["stop_and_switch", "spawn_separate"],
                    }).encode("utf-8"),
                    "application/json",
                )
                return

            with worker_lock:
                if not self._current_project(body):
                    return
                if resolve_archived_run(runs_archive_dir, rname) is None:
                    self._send(
                        404,
                        json.dumps({"ok": False, "error": f"Archived run not found: {rname}"}).encode("utf-8"),
                        "application/json",
                    )
                    return
                if mode == "spawn_separate":
                    # Copy the selected archive and snapshot settings on the same epoch.
                    if not box_manager.has_capacity():
                        self._send(
                            429,
                            json.dumps({
                                "ok": False,
                                "error": "SEPARATE_BOX_LIMIT_REACHED",
                                "message": "Maximum number of parallel separate boxes is already running.",
                            }).encode("utf-8"),
                            "application/json",
                        )
                        return
                    box_info = prepare_separate_box(
                        runs_archive_dir,
                        rname,
                        verdicts_archive_dir=ops_room_dir / "project_verdicts",
                    )
                    if not box_info.get("ok"):
                        self._send(404, json.dumps(box_info, ensure_ascii=False).encode("utf-8"), "application/json")
                        return
                    cur_builders = list(builders_list)
                    cur_judges = list(judges_list)
                    cur_langs = dict(languages)
                    cur_tuning = dict(tuning)
                    cur_env = env_config
                    cur_tools = list(tools)
                    with pilot_lock:
                        cur_advisor = dict(copilot_cfg) if copilot_cfg else None
                    cur_judge_backend = judge_backend
                    cur_oauth = allow_oauth_egress
                    cur_network = docker_network
                stopped_active = mode == "stop_and_switch" and _running()
                if stopped_active:
                    # A pre-existing operator pause also stops the worker. Never replace it.
                    try:
                        with pause_file.open("x", encoding="utf-8") as signal:
                            signal.write(switch_pause)
                    except FileExistsError:
                        pass
                    except OSError:
                        self._send(500, b'{"ok":false,"error":"Cannot request a stop."}', "application/json")
                        return

            if mode == "spawn_separate":
                # The child is now independent. Its startup must not stall the parent HUD.
                restore_council_feedback(pathlib.Path(box_info["ops_room_dir"]))
                try:
                    spawned = box_manager.spawn(
                        box_info=box_info,
                        host=host,
                        parent_port=int(self.server.server_port),
                        backend=backend,
                        judge_backend=cur_judge_backend,
                        verify_cmd=verify_cmd,
                        pass_threshold=cur_tuning["pass_threshold"],
                        arsenal_dir=arsenal_dir,
                        builders=cur_builders,
                        judges=cur_judges,
                        rules_file=rules_file,
                        skills_dir=skills_dir,
                        docker_image=docker_image,
                        docker_network=cur_network,
                        allow_oauth_egress=cur_oauth,
                        arsenal_writable=arsenal_writable,
                        env_config=cur_env,
                        tools=cur_tools,
                        config_dir=config_dir,
                        profiles_root=dev_mgr.profiles_root,
                        home_dir=dev_mgr.home_dir,
                        ssh_config=ssh_config,
                        preview_url=preview_url,
                        preview_cmd=preview_cmd,
                        advisor=cur_advisor,
                        ui_language=cur_langs["ui_language"],
                        report_language=cur_langs["report_language"],
                        max_rounds=cur_tuning["max_rounds"],
                        consensus_quorum=cur_tuning["consensus_quorum"],
                        round_timeout_sec=cur_tuning["round_timeout_sec"],
                        judge_timeout_sec=cur_tuning["judge_timeout_sec"],
                        verify_timeout_sec=cur_tuning["verify_timeout_sec"],
                        executor=executor,
                    )
                except OverflowError:
                    self._send(
                        429,
                        json.dumps({
                            "ok": False,
                            "error": "SEPARATE_BOX_LIMIT_REACHED",
                            "message": "Maximum number of parallel separate boxes is already running.",
                        }).encode("utf-8"),
                        "application/json",
                    )
                    return
                except Exception as exc:
                    self._send(
                        500,
                        json.dumps({"ok": False, "error": f"Failed to spawn separate box ({type(exc).__name__})."}).encode("utf-8"),
                        "application/json",
                    )
                    return
                resp = {
                    "ok": True,
                    "mode": "spawn_separate",
                    "run_name": spawned["run_name"],
                    "title": spawned["title"],
                    "url": spawned["url"],
                    "port": spawned["port"],
                    "workspace": spawned["workspace"],
                    "ops_room": spawned["ops_room"],
                    "pid": spawned["pid"],
                    "isolated": True,
                    "shared_note": spawned["shared_note"],
                }
                self._send(200, json.dumps(resp, ensure_ascii=False).encode("utf-8"), "application/json")
                return

            if stopped_active:
                # The worker needs worker_lock to finish. A competing tab can win while we wait.
                try:
                    timeout_sec = float(body.get("stop_timeout_sec", 15.0))
                except (TypeError, ValueError, OverflowError):
                    timeout_sec = 15.0
                timeout_sec = max(0.2, min(timeout_sec, 60.0))
                deadline = time.monotonic() + timeout_sec
                while project_epoch == body["project_epoch"] and _running() and time.monotonic() < deadline:
                    th = worker_state.get("thread")
                    if th is not None and th.is_alive():
                        th.join(timeout=min(0.05, max(0.01, deadline - time.monotonic())))
                    else:
                        time.sleep(min(0.05, max(0.01, deadline - time.monotonic())))

            with worker_lock:
                if not self._current_project(body):
                    return
                if stopped_active and _running():
                    self._send(
                        409,
                        json.dumps({
                            "ok": False,
                            "running": True,
                            "stop_requested": True,
                            "error": "ACTIVE_RUN_STOP_TIMEOUT",
                            "message": "Stop requested, but the active turn is still finishing. Retry or open a separate box.",
                            "choices": ["stop_and_switch", "spawn_separate"],
                        }).encode("utf-8"),
                        "application/json",
                    )
                    return
                if _running():
                    self._send(
                        409,
                        json.dumps({
                            "ok": False,
                            "running": True,
                            "error": "ACTIVE_RUN_IN_PROGRESS",
                            "message": "A build run is currently active. Choose stop_and_switch or spawn_separate.",
                            "choices": ["stop_and_switch", "spawn_separate"],
                        }).encode("utf-8"),
                        "application/json",
                    )
                    return
                preview.stop()
                try:
                    res = switch_run(workspace_dir, runs_archive_dir, rname, save_current_as=_infer_current_slug())
                except OSError:
                    preview.start()
                    self._send(500, b'{"ok":false,"error":"Cannot activate saved project."}', "application/json")
                    return
                if res["ok"]:
                    if not self._project_activated(res["previous_saved_to"], restore=rname):
                        return
                    res["mode"] = mode or "stop_and_switch"
                    res["stopped_active_run"] = stopped_active
                    self._send(200, json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json")
                    return
                preview.start()
                self._send(404, json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json")

        def _project_activated(self, archived_to: str, cmd=None, restore: str = "") -> bool:
            # Under worker_lock, expire old tabs before any fallible post-switch I/O.
            _clear_advisor_brief()
            worker_state["rounds_before_pause"] = []
            worker_state["last_result"] = None
            worker_state["resume_pending"] = False
            worker_state["error"] = ""
            try:
                # A timed-out stop must remain effective until the worker exits. The
                # successful activation may be a later request, including a retry.
                if not pause_file.is_symlink() and pause_file.is_file():
                    with pause_file.open(encoding="utf-8", errors="replace") as signal:
                        owned = signal.read(len(switch_pause) + 1) == switch_pause
                    if owned:
                        pause_file.unlink(missing_ok=True)
                _set_project_verify_cmd(cmd)
                (ops_room_dir / "live_status.json").unlink(missing_ok=True)
                (ops_room_dir / "pause_checkpoint.json").unlink(missing_ok=True)
                move_project_verdicts(ops_room_dir, archived_to, restore)
                capabilities = _capabilities(refresh=True)
                if not restore:
                    write_capability_map(workspace_dir, capabilities)
            except OSError:
                self._send(500, b'{"ok":false,"error":"Project changed, but setup failed. Reload before continuing."}', "application/json")
                return False
            if restore:
                preview.start()
            return True

        def _save_mission(self, message: str) -> bool:
            # The caller owns worker_lock through both mission and board writes.
            try:
                mcp.mission(message)
            except (OSError, ValueError):
                self._send(500, b'{"ok":false,"error":"Cannot save MISSION.md."}', "application/json")
                return False
            return True

        def _action(self, parsed: urllib.parse.ParseResult, body: dict, rounds: int) -> None:
            if parsed.path == "/api/inject":
                msg = str(body.get("message") or "").strip()
                if not msg:
                    self._send(400, b'{"ok":false,"error":"empty_message"}', "application/json")
                    return
                workspace_dir.mkdir(parents=True, exist_ok=True)
                if not board_is_safe(workspace_dir):
                    self._send(409, b'{"ok":false,"error":"Use a regular file without links for BOARD.md."}', "application/json")
                    return
                _mark_workspace_write()
                if body.get("update_mission") and not self._save_mission(msg):
                    return
                try:
                    inject_board_note(workspace_dir, "HUMAN OPERATOR", msg)
                except (OSError, ValueError):
                    self._send(409, b'{"ok":false,"error":"Check write access to BOARD.md and try again."}', "application/json")
                    return
                started = _launch_background_rounds(rounds) if body.get("auto_run") else False
                self._send(200, json.dumps({"ok": True, "engine_started": started}).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/start":
                started = _launch_background_rounds(rounds)
                self._send(200, json.dumps({"ok": True, "engine_started": started, "rounds": rounds}).encode("utf-8"), "application/json")
                return
            if parsed.path in ("/api/new-project", "/api/new-project-upload"):
                title = str(body.get("title") or "").strip()
                goal = str(body.get("goal") or "").strip()
                source = str(body.get("source") or "").strip()
                zip_b64 = body.get("zip_b64")
                uploaded_files = body.get("files")
                is_upload = parsed.path == "/api/new-project-upload" or zip_b64 is not None or uploaded_files is not None
                raw_vcmd = body.get("verify_cmd")
                parsed_vcmd: Optional[List[str]] = None
                if raw_vcmd:
                    if isinstance(raw_vcmd, str):
                        try:
                            parsed_vcmd = shlex.split(raw_vcmd.strip())
                        except ValueError:
                            self._send(400, b'{"ok":false,"error":"Invalid verify_cmd syntax."}', "application/json")
                            return
                    elif isinstance(raw_vcmd, list) and all(isinstance(s, str) and s.strip() for s in raw_vcmd):
                        parsed_vcmd = [s.strip() for s in raw_vcmd]
                    else:
                        self._send(400, b'{"ok":false,"error":"Invalid verify_cmd format."}', "application/json")
                        return
                    if parsed_vcmd:
                        if backend != "demo" and not self._trusted_operator():
                            try:
                                validate_patch({"verify_cmd": parsed_vcmd})
                            except ValueError as exc:
                                self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                                return
                if not title:
                    self._send(400, b'{"ok":false,"error":"missing_title"}', "application/json")
                    return
                if is_upload:
                    if backend == "demo":
                        self._send(400, b'{"ok":false,"error":"Importing projects is disabled in demo mode."}', "application/json")
                        return
                    import base64 as _b64
                    preview.stop()
                    try:
                        if zip_b64 is not None:
                            zraw = _b64.b64decode(str(zip_b64), validate=True)
                            res = import_uploaded_project(
                                workspace_dir, runs_archive_dir, arsenal_dir,
                                zip_bytes=zraw, archive_label=_infer_current_slug(),
                                run_title=title, agent_count=len(builders_list),
                            )
                        else:
                            if not isinstance(uploaded_files, list) or not uploaded_files:
                                raise ValueError("Select at least one file to upload.")
                            pairs = []
                            for item in uploaded_files:
                                if not isinstance(item, dict) or not item.get("path"):
                                    continue
                                pairs.append((str(item["path"]), _b64.b64decode(str(item.get("b64") or ""), validate=True)))
                            res = import_uploaded_project(
                                workspace_dir, runs_archive_dir, arsenal_dir,
                                files=pairs, archive_label=_infer_current_slug(),
                                run_title=title, agent_count=len(builders_list),
                            )
                    except (ValueError, TypeError) as exc:
                        preview.start()
                        self._send(400, json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8"), "application/json")
                        return
                    except (OSError, subprocess.SubprocessError) as exc:
                        preview.start()
                        self._send(500, json.dumps({"ok": False, "error": f"Upload import failed ({type(exc).__name__})."}).encode("utf-8"), "application/json")
                        return
                elif source:
                    if backend == "demo":
                        self._send(400, b'{"ok":false,"error":"Importing projects is disabled in demo mode."}', "application/json")
                        return
                    is_https_url = source.lower().startswith("https://")
                    if not is_https_url and not self._trusted_operator():
                        self._send(401, b'{"ok":false,"error":"Server folder paths require local access or a valid Bearer token (use Upload Folder/.zip or https:// GitHub URL instead)."}', "application/json")
                        return
                    preview.stop()
                    try:
                        res = import_project(
                            workspace_dir, runs_archive_dir, arsenal_dir, source,
                            archive_label=_infer_current_slug(), run_title=title, agent_count=len(builders_list),
                            allow_local_paths=self._trusted_operator(),
                        )
                    except ValueError as exc:
                        preview.start()
                        self._send(400, json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8"), "application/json")
                        return
                    except (OSError, subprocess.SubprocessError) as exc:
                        preview.start()
                        self._send(500, json.dumps({"ok": False, "error": f"Import failed ({type(exc).__name__})."}).encode("utf-8"), "application/json")
                        return
                else:
                    preview.stop()
                    try:
                        res = init_workspace(
                            workspace_dir, runs_archive_dir, arsenal_dir, new_run=True,
                            archive_label=_infer_current_slug(), run_title=title, agent_count=len(builders_list),
                        )
                    except ValueError as exc:
                        preview.start()
                        self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                        return
                    except (OSError, subprocess.SubprocessError):
                        preview.start()
                        self._send(500, b'{"ok":false,"error":"Cannot initialize project."}', "application/json")
                        return
                if not self._project_activated(res["archived_to"], parsed_vcmd):
                    return
                if goal:
                    if body.get("update_mission") and not self._save_mission(goal):
                        return
                    inject_board_note(workspace_dir, "HUMAN OPERATOR", f"NEW PROJECT GOAL ({title}):\n{goal}")
                res["engine_started"] = _launch_background_rounds(rounds) if (body.get("auto_run") and goal) else False
                self._send(200, json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/judge":
                jmode = str(body.get("mode") or "council").strip().lower()
                if jmode not in ("fast", "council"):
                    self._send(400, b'{"ok":false,"error":"invalid_judge_mode"}', "application/json")
                    return
                started = _launch_judge_only(jmode)
                self._send(200, json.dumps({"ok": True, "judge_started": started, "mode": jmode}).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/toggle-pause":
                # Explicit targets make simultaneous HUD and MCP commands
                # idempotent. Legacy clients may still request a toggle.
                paused = pause_file.exists()
                target = body.get("paused", not paused)
                if type(target) is not bool:
                    self._send(400, b'{"ok":false,"error":"invalid_pause_state"}', "application/json")
                    return
                resumed_stage = ""
                if target and not paused:
                    worker_state["resume_pending"] = False
                    if not _running():
                        (ops_room_dir / "pause_checkpoint.json").unlink(missing_ok=True)
                    with pause_file.open("x", encoding="utf-8") as signal:
                        signal.write("paused_from_hud\n")
                elif paused and not target:
                    pause_file.unlink(missing_ok=True)
                    worker_state["resume_pending"] = True
                    resumed_stage = _resume_if_pending()
                self._send(
                    200,
                    json.dumps({
                        "ok": True,
                        "paused": pause_file.exists(),
                        "resumed_stage": resumed_stage,
                        "judge_started": resumed_stage == "layer1_council",
                        "engine_started": bool(resumed_stage),
                        "running": _running(),
                    }).encode("utf-8"),
                    "application/json",
                )
                return
            self._send(404, b'{"ok":false}', "application/json")

    initial_epoch = project_epoch

    class HudServer(ThreadingHTTPServer):
        address_family = socket.AF_INET6 if ":" in host else socket.AF_INET

        def finish_foreground(self, result):
            """Keep run --serve available for Resume until this project finishes."""
            with worker_lock:
                worker_state["last_result"] = result
                worker_state["rounds_before_pause"] = result.get("rounds", [])
                external_running.clear()
                if not result.get("stop_reason", "").startswith("PAUSED_BY_OPERATOR"):
                    clear_pause_state(ops_room_dir)
                    worker_state["resume_pending"] = False
                    return result
                _flush_pending_roles()
                _resume_if_pending()
            while True:
                with worker_lock:
                    if closed or project_epoch != initial_epoch:
                        return result
                    if not _running():
                        if worker_state.get("error"):
                            return dict(result, ok=False, error=worker_state["error"])
                        latest = worker_state["last_result"] or result
                        if not pause_file.exists() or not read_pause_checkpoint(ops_room_dir):
                            return latest
                time.sleep(0.1)

        def service_actions(self):
            # run --serve has an external completion event instead of a HUD worker.
            if external_running is not None and (pending_roles_save is not None or worker_state.get("resume_pending")):
                with worker_lock:
                    _flush_pending_roles()
                    _resume_if_pending()

        def _stop_preview(self):
            nonlocal closed
            with worker_lock:
                closed = True
                _flush_pending_roles()
                preview.stop()
            box_manager.shutdown_all()
            dev_mgr.close_all()
            gh_login_mgr.close_all()

        def shutdown(self):
            super().shutdown()
            self._stop_preview()

        def server_close(self):
            self._stop_preview()
            super().server_close()

    server = HudServer((host, port), HudHandler)
    server.mcp = mcp
    server.separate_boxes = box_manager
    if not _running():
        preview.start()
    return server

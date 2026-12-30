"""Live HUD server with workspace, Council, project controls and host tool telemetry."""
from __future__ import annotations

import json
import mimetypes
import pathlib
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Sequence

from .adapters import AgentSpec, ExecResult, describe_isolation, run_agent_local
from .capabilities import EnvironmentConfig, ToolSpec, discover_capabilities, write_capability_map
from .doctor import seed_profiles_from_home, validate_cli_slots
from .hud import HUD_HTML
from .preview import Preview
from . import accounts, advisor, live
from .sandbox import run_foundry_loop
from .ssh_backend import SSHConfig
from .workspace import ensure_arsenal, init_workspace, inject_board_note, list_runs, switch_run

SKIP_DIRS = {".git", "node_modules", "target", ".venvs", "venv", "__pycache__"}


def _safe_workspace_path(workspace_dir: pathlib.Path, rel: str) -> Optional[pathlib.Path]:
    try:
        root = workspace_dir.resolve()
        target = (root / rel).resolve()
        if target.is_relative_to(root) and target.is_file() and not any(
            part.startswith(".") or part in SKIP_DIRS for part in target.relative_to(root).parts
        ):
            return target
    except Exception:
        pass
    return None


def _collect_workspace_state(
    *,
    name: str,
    backend: str,
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    arsenal_dir: pathlib.Path,
    ops_room_dir: pathlib.Path,
    builders: Sequence[AgentSpec],
    judges: Sequence[AgentSpec],
) -> Dict[str, Any]:
    pause_file = ops_room_dir / "PAUSE_FOUNDRY"
    board_md = ""
    if (workspace_dir / "BOARD.md").is_file():
        board_md = (workspace_dir / "BOARD.md").read_text(encoding="utf-8", errors="ignore")[-40000:]

    screenshots: List[str] = []
    files: List[str] = []
    if workspace_dir.is_dir():
        # A merge can move an inbox file between directory enumeration and stat.
        all_files = []
        for path in workspace_dir.rglob("*"):
            if any(part.startswith(".") or part in SKIP_DIRS for part in path.relative_to(workspace_dir).parts):
                continue
            try:
                if path.is_file() and not path.is_symlink():
                    all_files.append((path.stat().st_mtime, path))
            except FileNotFoundError:
                continue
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
                # Keep a bounded transcript in the HTTP body. The verdict file keeps the full log.
                layer = latest_verdict.get("layer1") or {}
                evidence = layer.get("verification")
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
        "paused": pause_file.exists(),
        "board_md": board_md,
        "screenshots": screenshots,
        "files": files,
        "latest_verdict": latest_verdict,
        "arsenal": ensure_arsenal(arsenal_dir),
        "runs": list_runs(workspace_dir, runs_archive_dir, arsenal_dir),
        "builders": [{**b.slots(), "id": b.id, "adapter": b.adapter, "model": b.model} for b in builders],
        "judges": [{**j.slots(), "id": j.id, "adapter": j.adapter, "model": j.model, "focus": j.focus} for j in judges],
    }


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
    external_running: Optional[threading.Event] = None,
    executor: Callable[..., ExecResult] = run_agent_local,
) -> ThreadingHTTPServer:
    ops_room_dir.mkdir(parents=True, exist_ok=True)
    pause_file = ops_room_dir / "PAUSE_FOUNDRY"
    builders_list: List[AgentSpec] = list(builders)
    judges_list: List[AgentSpec] = list(judges)
    copilot_cfg: Optional[dict] = dict(copilot) if copilot else None
    pilot = advisor.configure(copilot_cfg)
    pilot_lock = threading.Lock()
    # Serialize CLI turns separately. State polling and role edits need the roster lock.
    advice_lock = threading.Lock()
    demo_connected = {"codex", "claude", "grok"}
    dev_mgr = device_manager or accounts.DeviceLoginManager(
        profiles_root=profiles_root,
        home_dir=home_dir,
    )

    def state():
        with worker_lock:
            cur_builders = list(builders_list)
            cur_judges = list(judges_list)
        data = _collect_workspace_state(
            name=name, backend=backend, workspace_dir=workspace_dir,
            runs_archive_dir=runs_archive_dir, arsenal_dir=arsenal_dir,
            ops_room_dir=ops_room_dir, builders=cur_builders, judges=cur_judges,
        )
        data["live_status"] = live.snapshot(ops_room_dir)
        data["judge_backend"] = judge_backend
        with pilot_lock:
            cur_pilot = pilot
        data["copilot"] = advisor.DEMO_LABEL if backend == "demo" else (cur_pilot.adapter if cur_pilot else "")
        data["account_gate"] = accounts.roster_account_gate(
            backend=backend,
            builders=cur_builders,
            judges=cur_judges,
            copilot=dict(copilot_cfg) if copilot_cfg else None,
            home_dir=dev_mgr.home_dir,
        )
        return data

    def _accounts_state() -> Dict[str, Any]:
        with worker_lock:
            cur_builders = list(builders_list)
            cur_judges = list(judges_list)
        with pilot_lock:
            cur_copilot = dict(copilot_cfg) if copilot_cfg else None
        return accounts.collect_accounts_state(
            backend=backend,
            judge_backend=judge_backend,
            builders=cur_builders,
            judges=cur_judges,
            copilot=cur_copilot,
            config_path=config_path,
            profiles_root=dev_mgr.profiles_root,
            home_dir=dev_mgr.home_dir,
            device_manager=dev_mgr,
            demo_connected=demo_connected,
            which_fn=dev_mgr.which_fn,
        )

    worker_lock = threading.RLock()
    preview = Preview(workspace_dir, preview_cmd if backend == "local" else None)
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

    def _move_verdicts(archived_to: str, restore: str = "") -> None:
        # Keep Council results in Zone 2 when switching projects.
        (ops_room_dir / "live_status.json").unlink(missing_ok=True)
        archive = ops_room_dir / "project_verdicts"
        active = ops_room_dir / "verdicts"
        if archived_to and active.is_dir():
            archive.mkdir(exist_ok=True)
            shutil.move(str(active), str(archive / pathlib.Path(archived_to).name))
        if restore:
            saved = archive / pathlib.Path(restore).name
            if saved.is_dir():
                shutil.move(str(saved), str(active))

    def _running() -> bool:
        return bool(worker_state["running"] or (external_running and external_running.is_set()))

    worker_state: Dict[str, Any] = {"running": False, "last_result": None}

    def _infer_current_slug() -> str:
        if (workspace_dir / "BOARD.md").is_file():
            first = ((workspace_dir / "BOARD.md").read_text(encoding="utf-8", errors="ignore").splitlines() or [""])[0]
            first = re.sub(r"^#\s*Shared Message Board\s*[-—:]?\s*", "", first, flags=re.IGNORECASE).strip()[:48]
            slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", first).strip("_").lower()
            if slug:
                return slug
        return "saved_project"

    def _launch_background_rounds(extra_rounds: int) -> bool:
        with worker_lock:
            if not builders_list:
                return False
            if _running():
                return True
            run_builders = list(builders_list)
            run_judges = list(judges_list)
            preview.stop()
            worker_state["running"] = True
            worker_state["error"] = ""
        if pause_file.exists():
            pause_file.unlink()

        def _bg() -> None:
            try:
                res = run_foundry_loop(
                    workspace_dir=workspace_dir,
                    runs_archive_dir=runs_archive_dir,
                    arsenal_dir=arsenal_dir,
                    ops_room_dir=ops_room_dir,
                    builders=run_builders,
                    judges=run_judges,
                    rules_file=rules_file,
                    skills_dir=skills_dir,
                    judge_backend=judge_backend, verify_cmd=verify_cmd, pass_threshold=pass_threshold,
                    max_rounds=max(1, min(int(extra_rounds or 3), 12)),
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
                worker_state["last_result"] = res
            except Exception as error:
                worker_state["error"] = f"Run failed ({type(error).__name__}). Check the server log."
                raise
            finally:
                with worker_lock:
                    worker_state["running"] = False
                    if not closed and not worker_state["error"]:
                        preview.start()

        threading.Thread(target=_bg, daemon=True).start()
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

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self._send(200, HUD_HTML.encode("utf-8"))
                return
            if parsed.path == "/demo/pulse" and backend == "demo":
                self._send(200, pathlib.Path(__file__).with_name("pulse.html").read_bytes())
                return
            if parsed.path == "/api/live":
                data = state()
                sample = backend == "demo" and "pulse.png" in data["screenshots"]
                data["preview_url"] = "/demo/pulse" if sample else advisor.preview(
                    workspace_dir, preview_url, env_config, self.server.server_port)
                with worker_lock:
                    if preview.command and not preview.running():
                        data["preview_url"] = ""
                    data["preview_error"] = preview.error
                data["judge_backend"] = judge_backend
                data["running"] = _running()
                data["worker_error"] = worker_state.get("error") or data["preview_error"]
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
                    "tools": [{k: t[k] for k in ("name", "kind", "description", "status", "latency_ms")}
                              for t in caps["tools"]],
                    "environment": {"gpu": caps["environment"]["gpu"]},
                    "arsenal": data["arsenal"],
                }
                data["tools"] = data["capabilities"]["tools"]
                self._send(200, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return
            if parsed.path == "/api/accounts":
                qs = urllib.parse.parse_qs(parsed.query)
                sid = (qs.get("session_id") or [""])[0].strip()
                session_view = dev_mgr.get_session(sid) if sid else None
                if backend == "demo" and session_view and session_view.get("logged_in"):
                    demo_connected.add("codex")
                payload = _accounts_state()
                if sid:
                    payload["session"] = session_view
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return
            if parsed.path == "/api/file":
                rel = (urllib.parse.parse_qs(parsed.query).get("path") or [""])[0]
                fp = _safe_workspace_path(workspace_dir, rel)
                if not fp:
                    self._send(404, b'{"ok":false,"error":"not_found"}', "application/json")
                    return
                with fp.open(encoding="utf-8", errors="replace") as stream:
                    content = stream.read(120000)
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

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            origin = self.headers.get("Origin")
            if origin and urllib.parse.urlparse(origin).netloc != self.headers.get("Host"):
                self._send(403, b'{"ok":false,"error":"origin_mismatch"}', "application/json")
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 <= n <= 100_000:
                    raise ValueError
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
                rounds = int(body.get("extra_rounds") or 3)
            except (ValueError, TypeError, OverflowError):
                self._send(400, b'{"ok":false,"error":"invalid_request"}', "application/json")
                return
            if parsed.path == "/api/copilot":
                message = body.get("message") or body.get("question")
                if not isinstance(message, str) or not 0 < len(message.strip()) <= 3000:
                    self._send(400, b'{"ok":false,"error":"Enter 1 to 3000 characters."}', "application/json")
                    return
                with pilot_lock:
                    cur_pilot = pilot
                if not cur_pilot and backend != "demo":
                    self._send(409, b'{"ok":false,"error":"Configure [copilot] first."}', "application/json")
                    return
                try:
                    with advice_lock:
                        context = state()
                        if backend != "demo":
                            context["copilot"] = cur_pilot.adapter
                        context["judge_backend"] = judge_backend
                        reply = advisor.advise(
                            message.strip(), context, workspace_dir, cur_pilot,
                            docker_image, docker_network, arsenal_dir=arsenal_dir,
                            judge_backend=judge_backend,
                            allow_oauth_egress=allow_oauth_egress,
                        )
                    payload = dict(ok=True, reply=reply, label=context["copilot"])
                    self._send(200, json.dumps(payload).encode(), "application/json")
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                    hint = (
                        "Co-Pilot CLI failed in host mode. Check the CLI login, binary on PATH, and network."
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
            with worker_lock:
                if parsed.path in ("/api/new-project", "/api/switch-run") and _running():
                    self._send(409, b'{"ok":false,"error":"Wait for the current run to finish."}', "application/json")
                    return
                starts_run = body.get("auto_run") and (
                    parsed.path == "/api/inject"
                    or (parsed.path == "/api/new-project" and str(body.get("goal") or "").strip())
                )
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
                if target_ad != "codex":
                    cmd = accounts.VENDOR_LOGIN_CMDS.get(target_ad, f"{target_ad} login")
                    self._send(
                        400,
                        json.dumps({
                            "ok": False,
                            "error": f"Browser Device Login is supported for Codex. For {target_ad}, run `{cmd}` in your terminal.",
                            "login_cmd": cmd,
                        }).encode("utf-8"),
                        "application/json",
                    )
                    return
                if backend == "demo":
                    sess = dev_mgr.start_demo_codex_login(slot_dir)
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
                    sess = dev_mgr.start_codex_login(slot_dir)
                except (ValueError, FileNotFoundError) as exc:
                    self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                    return
                except OSError as exc:
                    self._send(
                        502,
                        json.dumps({"ok": False, "error": f"Failed to start Codex device login ({type(exc).__name__})."}).encode("utf-8"),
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

            if action == "poll_device":
                sid = str(body.get("session_id") or "").strip()
                sess = dev_mgr.get_session(sid) if sid else None
                if sess is None:
                    self._send(404, b'{"ok":false,"error":"Device login session not found."}', "application/json")
                    return
                if backend == "demo" and sess.get("logged_in"):
                    demo_connected.add("codex")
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

            self._send(400, b'{"ok":false,"error":"Unsupported connect action."}', "application/json")

        def _handle_accounts_save(self, body: dict) -> None:
            nonlocal copilot_cfg, pilot
            with worker_lock:
                if _running():
                    self._send(409, b'{"ok":false,"error":"Wait for the current run to finish before changing roles."}', "application/json")
                    return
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
                    new_pilot = advisor.configure(new_copilot)
                except ValueError as exc:
                    self._send(400, json.dumps({"ok": False, "error": str(exc)}).encode("utf-8"), "application/json")
                    return

                if backend == "demo":
                    toml_preview = accounts.update_foundry_toml_roles(
                        "",
                        builders=new_builders,
                        judges=new_judges,
                        copilot=new_copilot,
                    )
                    builders_list[:] = new_builders
                    judges_list[:] = new_judges
                    with pilot_lock:
                        copilot_cfg = new_copilot
                        pilot = new_pilot
                    acc = _accounts_state()
                    payload = {
                        "ok": True,
                        "demo": True,
                        "saved_to_disk": False,
                        "toml_preview": toml_preview,
                        "message": "Demo preview: roles applied in memory (host files untouched).",
                        "accounts": acc,
                        "slot_validation": acc["slot_validation"],
                    }
                    self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")
                    return

                saved_to_disk = False
                if config_path is not None:
                    try:
                        existing_text = config_path.read_text(encoding="utf-8") if config_path.is_file() else ""
                        updated_toml = accounts.update_foundry_toml_roles(
                            existing_text,
                            builders=new_builders,
                            judges=new_judges,
                            copilot=new_copilot,
                        )
                        accounts.write_toml_atomic(config_path, updated_toml)
                        saved_to_disk = True
                    except (OSError, ValueError) as exc:
                        self._send(
                            500,
                            json.dumps({"ok": False, "error": f"Could not save config ({type(exc).__name__})."}).encode("utf-8"),
                            "application/json",
                        )
                        return

                builders_list[:] = new_builders
                judges_list[:] = new_judges
                with pilot_lock:
                    copilot_cfg = new_copilot
                    pilot = new_pilot
                acc = _accounts_state()
                payload = {
                    "ok": True,
                    "demo": False,
                    "saved_to_disk": saved_to_disk,
                    "config_path": config_path.name if config_path else "",
                    "message": (
                        f"Saved roles to {config_path.name} and reloaded live roster."
                        if saved_to_disk
                        else "Reloaded live roster in memory (no config file path attached)."
                    ),
                    "accounts": acc,
                    "slot_validation": acc["slot_validation"],
                }
                self._send(200, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json")

        def _action(self, parsed: urllib.parse.ParseResult, body: dict, rounds: int) -> None:
            if parsed.path == "/api/inject":
                msg = str(body.get("message") or "").strip()
                if not msg:
                    self._send(400, b'{"ok":false,"error":"empty_message"}', "application/json")
                    return
                workspace_dir.mkdir(parents=True, exist_ok=True)
                inject_board_note(workspace_dir, "HUMAN OPERATOR", msg)
                started = _launch_background_rounds(rounds) if body.get("auto_run") else False
                self._send(200, json.dumps({"ok": True, "engine_started": started}).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/new-project":
                title = str(body.get("title") or "").strip()
                goal = str(body.get("goal") or "").strip()
                if not title:
                    self._send(400, b'{"ok":false,"error":"missing_title"}', "application/json")
                    return
                preview.stop()
                res = init_workspace(
                    workspace_dir, runs_archive_dir, arsenal_dir,
                    new_run=True, archive_label=_infer_current_slug(), run_title=title, agent_count=len(builders_list),
                )
                _move_verdicts(res["archived_to"])
                write_capability_map(workspace_dir, _capabilities(refresh=True))
                if goal:
                    inject_board_note(workspace_dir, "HUMAN OPERATOR", f"NEW PROJECT GOAL ({title}):\n{goal}")
                res["engine_started"] = _launch_background_rounds(rounds) if (body.get("auto_run") and goal) else False
                self._send(200, json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/toggle-pause":
                if pause_file.exists():
                    pause_file.unlink()
                else:
                    pause_file.write_text("paused_from_hud\n", encoding="utf-8")
                self._send(200, json.dumps({"ok": True, "paused": pause_file.exists()}).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/switch-run":
                rname = str(body.get("run_name") or "").strip()
                preview.stop()
                res = switch_run(workspace_dir, runs_archive_dir, rname, save_current_as=_infer_current_slug())
                preview.start()
                if res["ok"]:
                    _move_verdicts(res["previous_saved_to"], rname)
                    _capabilities(refresh=True)
                self._send(200, json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json")
                return
            self._send(404, b'{"ok":false}', "application/json")

    class HudServer(ThreadingHTTPServer):
        def _stop_preview(self):
            nonlocal closed
            with worker_lock:
                closed = True
                preview.stop()
            dev_mgr.close_all()

        def shutdown(self):
            super().shutdown()
            self._stop_preview()

        def server_close(self):
            self._stop_preview()
            super().server_close()

    server = HudServer((host, port), HudHandler)
    if not _running():
        preview.start()
    return server

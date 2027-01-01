"""Isolated parallel DarkBox HUD server manager and subprocess entrypoint.

Spawns an independent DarkBox HUD server for an archived project inside its own
sibling workspace and ops_room directory on an ephemeral/next free port without
touching the active running workspace or process. Files and server processes are
100% isolated; only AI account quotas are shared across boxes.
"""
from __future__ import annotations

import dataclasses
import json
import os
import pathlib
import signal
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

from .adapters import AgentSpec, ExecResult, run_agent_local
from .capabilities import EnvironmentConfig, ToolSpec, parse_environment_config, parse_tool_specs
from .hud_address import hud_url
from .judge import DEFAULT_JUDGE_TIMEOUT_SEC, DEFAULT_VERIFY_TIMEOUT_SEC
from .ssh_backend import SSHConfig, parse_ssh_config

MAX_SEPARATE_BOXES = 8
SHARED_ISOLATION_NOTE = (
    "Files and server processes are 100% isolated from the primary box; "
    "only AI account quotas are shared."
)


def _serialize_spec(spec: AgentSpec) -> Dict[str, Any]:
    return {
        "id": spec.id,
        "adapter": spec.adapter,
        "profile_dir": spec.profile_dir,
        "profile_dirs": list(spec.profile_dirs),
        "model": spec.model,
        "reasoning_effort": spec.reasoning_effort,
        "binary": spec.binary,
        "custom_args": list(spec.custom_args),
        "focus": spec.focus,
    }


def _deserialize_spec(raw: Dict[str, Any]) -> AgentSpec:
    return AgentSpec(
        id=str(raw["id"]),
        adapter=str(raw["adapter"]),
        profile_dir=str(raw.get("profile_dir") or ""),
        profile_dirs=list(raw.get("profile_dirs") or []),
        model=str(raw.get("model") or ""),
        reasoning_effort=str(raw.get("reasoning_effort") or ""),
        binary=str(raw.get("binary") or ""),
        custom_args=list(raw.get("custom_args") or []),
        focus=str(raw.get("focus") or ""),
    )


def _serialize_env(env_cfg: EnvironmentConfig) -> Dict[str, Any]:
    return dataclasses.asdict(env_cfg)


def _serialize_tool(tool: ToolSpec) -> Dict[str, Any]:
    return dataclasses.asdict(tool)


def _serialize_ssh(ssh_cfg: Optional[SSHConfig | Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if ssh_cfg is None:
        return None
    if isinstance(ssh_cfg, SSHConfig):
        return dataclasses.asdict(ssh_cfg)
    parsed = parse_ssh_config(ssh_cfg)
    return dataclasses.asdict(parsed) if parsed is not None else None


def _public_url(host: str, port: int) -> str:
    return hud_url((host or "").strip(), port)


def _bind_hud_server(create_hud_server, *, host: str, preferred_port: int, kwargs: Dict[str, Any]):
    """Bind on the next free port starting at preferred_port, falling back to ephemeral port 0."""
    candidates: List[int] = []
    if 1024 <= preferred_port <= 65500:
        candidates.extend(range(preferred_port, min(preferred_port + 30, 65535)))
    candidates.append(0)
    last_exc: Optional[OSError] = None
    for cand in candidates:
        try:
            return create_hud_server(host=host, port=cand, **kwargs)
        except OSError as exc:
            last_exc = exc
            continue
    if last_exc is not None:
        raise last_exc
    raise OSError("Could not bind a free port for separate box.")


class _BoxHandle:
    def __init__(
        self,
        *,
        run_name: str,
        title: str,
        url: str,
        port: int,
        workspace: str,
        ops_room: str,
        pid: int,
        proc: Optional[subprocess.Popen] = None,
        server: Any = None,
        thread: Optional[threading.Thread] = None,
    ) -> None:
        self.run_name = run_name
        self.title = title
        self.url = url
        self.port = port
        self.workspace = workspace
        self.ops_room = ops_room
        self.pid = pid
        self.started_at = time.time()
        self.proc = proc
        self.server = server
        self.thread = thread
        self._closed = False

    def is_alive(self) -> bool:
        if self._closed:
            return False
        if self.proc is not None:
            return self.proc.poll() is None
        if self.thread is not None:
            return self.thread.is_alive()
        return False

    def info(self) -> Dict[str, Any]:
        return {
            "run_name": self.run_name,
            "title": self.title,
            "url": self.url,
            "port": self.port,
            "workspace": self.workspace,
            "ops_room": self.ops_room,
            "pid": self.pid,
            "started_at": self.started_at,
            "isolated": True,
            "shared_note": SHARED_ISOLATION_NOTE,
        }

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.proc is not None:
            try:
                if self.proc.stdin is not None and not self.proc.stdin.closed:
                    self.proc.stdin.close()
            except OSError:
                pass
            if self.proc.poll() is None:
                try:
                    self.proc.terminate()
                except OSError:
                    pass
                try:
                    self.proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    try:
                        self.proc.kill()
                        self.proc.wait(timeout=2.0)
                    except OSError:
                        pass
            for stream in (self.proc.stdout, self.proc.stderr):
                try:
                    if stream is not None and not stream.closed:
                        stream.close()
                except OSError:
                    pass
        if self.server is not None:
            try:
                self.server.shutdown()
            except Exception:
                pass
            try:
                self.server.server_close()
            except Exception:
                pass
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=3.0)


class SeparateBoxManager:
    """Tracks independent DarkBox HUD instances spawned from a parent HUD."""

    def __init__(self, *, max_boxes: int = MAX_SEPARATE_BOXES) -> None:
        self._max_boxes = max_boxes
        self._lock = threading.Lock()
        self._boxes: List[_BoxHandle] = []
        self._closed = False

    def _prune_locked(self) -> None:
        alive: List[_BoxHandle] = []
        for box in self._boxes:
            if box.is_alive():
                alive.append(box)
            else:
                box.close()
        self._boxes = alive

    def has_capacity(self) -> bool:
        with self._lock:
            self._prune_locked()
            return (not self._closed) and len(self._boxes) < self._max_boxes

    def list_boxes(self) -> List[Dict[str, Any]]:
        with self._lock:
            self._prune_locked()
            return [b.info() for b in self._boxes]

    def spawn(
        self,
        *,
        box_info: Dict[str, Any],
        host: str,
        parent_port: int,
        backend: str,
        judge_backend: str,
        verify_cmd: Optional[Sequence[str]],
        pass_threshold: int,
        arsenal_dir: pathlib.Path,
        builders: Sequence[AgentSpec],
        judges: Sequence[AgentSpec],
        rules_file: Optional[pathlib.Path],
        skills_dir: Optional[pathlib.Path],
        docker_image: str,
        docker_network: str,
        allow_oauth_egress: bool,
        arsenal_writable: bool,
        env_config: EnvironmentConfig,
        tools: Sequence[ToolSpec],
        config_dir: Optional[pathlib.Path],
        profiles_root: Optional[pathlib.Path],
        home_dir: Optional[pathlib.Path],
        ssh_config: Optional[SSHConfig | Dict[str, Any]],
        preview_url: str,
        preview_cmd: Optional[Sequence[str]],
        advisor: Optional[Dict[str, Any]],
        ui_language: str,
        report_language: str,
        max_rounds: int,
        consensus_quorum: int,
        round_timeout_sec: int,
        judge_timeout_sec: int = DEFAULT_JUDGE_TIMEOUT_SEC,
        verify_timeout_sec: int = DEFAULT_VERIFY_TIMEOUT_SEC,
        executor: Callable[..., ExecResult],
    ) -> Dict[str, Any]:
        from .demo import demo_turn
        from .web import create_hud_server

        with self._lock:
            if self._closed:
                raise RuntimeError("Parent HUD server is shutting down.")
            self._prune_locked()
            if len(self._boxes) >= self._max_boxes:
                raise OverflowError("SEPARATE_BOX_LIMIT_REACHED")
            next_port = max([parent_port, *(b.port for b in self._boxes)]) + 1

        use_subprocess = executor in (run_agent_local, demo_turn)
        if use_subprocess:
            payload = {
                "host": host,
                "preferred_port": next_port,
                "name": box_info["title"],
                "backend": backend,
                "judge_backend": judge_backend,
                "verify_cmd": list(verify_cmd) if verify_cmd else None,
                "pass_threshold": pass_threshold,
                "workspace_dir": box_info["workspace_dir"],
                "runs_archive_dir": box_info["runs_archive_dir"],
                "arsenal_dir": str(arsenal_dir),
                "ops_room_dir": box_info["ops_room_dir"],
                "builders": [_serialize_spec(b) for b in builders],
                "judges": [_serialize_spec(j) for j in judges],
                "rules_file": str(rules_file) if rules_file else None,
                "skills_dir": str(skills_dir) if skills_dir else None,
                "docker_image": docker_image,
                "docker_network": docker_network,
                "allow_oauth_egress": bool(allow_oauth_egress),
                "arsenal_writable": bool(arsenal_writable),
                "env_config": _serialize_env(env_config),
                "tools": [_serialize_tool(t) for t in tools],
                "config_dir": str(config_dir) if config_dir else None,
                "profiles_root": str(profiles_root) if profiles_root else None,
                "home_dir": str(home_dir) if home_dir else None,
                "ssh_config": _serialize_ssh(ssh_config),
                "preview_url": preview_url,
                "preview_cmd": list(preview_cmd) if preview_cmd else None,
                "advisor": dict(advisor) if advisor else None,
                "ui_language": ui_language,
                "report_language": report_language,
                "max_rounds": max_rounds,
                "consensus_quorum": consensus_quorum,
                "round_timeout_sec": round_timeout_sec,
                "judge_timeout_sec": judge_timeout_sec,
                "verify_timeout_sec": verify_timeout_sec,
            }
            handle = self._spawn_subprocess(box_info=box_info, host=host, payload=payload)
        else:
            kwargs: Dict[str, Any] = {
                "name": box_info["title"],
                "backend": backend,
                "judge_backend": judge_backend,
                "verify_cmd": list(verify_cmd) if verify_cmd else None,
                "pass_threshold": pass_threshold,
                "workspace_dir": pathlib.Path(box_info["workspace_dir"]),
                "runs_archive_dir": pathlib.Path(box_info["runs_archive_dir"]),
                "arsenal_dir": arsenal_dir,
                "ops_room_dir": pathlib.Path(box_info["ops_room_dir"]),
                "builders": [dataclasses.replace(b) for b in builders],
                "judges": [dataclasses.replace(j) for j in judges],
                "rules_file": rules_file,
                "skills_dir": skills_dir,
                "docker_image": docker_image,
                "docker_network": docker_network,
                "allow_oauth_egress": allow_oauth_egress,
                "arsenal_writable": arsenal_writable,
                "env_config": env_config,
                "tools": list(tools),
                "config_dir": config_dir,
                "config_path": None,
                "profiles_root": profiles_root,
                "home_dir": home_dir,
                "ssh_config": ssh_config,
                "preview_url": preview_url,
                "preview_cmd": list(preview_cmd) if preview_cmd else None,
                "advisor": dict(advisor) if advisor else None,
                "ui_language": ui_language,
                "report_language": report_language,
                "max_rounds": max_rounds,
                "consensus_quorum": consensus_quorum,
                "round_timeout_sec": round_timeout_sec,
                "judge_timeout_sec": judge_timeout_sec,
                "verify_timeout_sec": verify_timeout_sec,
                "executor": executor,
            }
            child_server = _bind_hud_server(
                create_hud_server, host=host, preferred_port=next_port, kwargs=kwargs
            )
            bound_port = int(child_server.server_address[1])
            child_thread = threading.Thread(
                target=child_server.serve_forever, args=(0.05,), daemon=True
            )
            child_thread.start()
            handle = _BoxHandle(
                run_name=box_info["run_name"],
                title=box_info["title"],
                url=_public_url(host, bound_port),
                port=bound_port,
                workspace=box_info["workspace_dir"],
                ops_room=box_info["ops_room_dir"],
                pid=os.getpid(),
                server=child_server,
                thread=child_thread,
            )

        with self._lock:
            if self._closed:
                handle.close()
                raise RuntimeError("Parent HUD server shut down while spawning separate box.")
            self._boxes.append(handle)
        return handle.info()

    def _spawn_subprocess(
        self,
        *,
        box_info: Dict[str, Any],
        host: str,
        payload: Dict[str, Any],
    ) -> _BoxHandle:
        proc = subprocess.Popen(
            [sys.executable, "-m", "darkbox_foundry.separate_box"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        assert proc.stdin is not None and proc.stdout is not None
        try:
            proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            proc.stdin.flush()
        except OSError as exc:
            proc.kill()
            proc.wait(timeout=2.0)
            raise RuntimeError(f"Failed to configure separate box process: {exc}") from exc

        line_box: List[str] = []

        def _read_handshake() -> None:
            try:
                line_box.append(proc.stdout.readline())
            except OSError:
                line_box.append("")

        reader = threading.Thread(target=_read_handshake, daemon=True)
        reader.start()
        reader.join(timeout=12.0)

        raw_line = line_box[0].strip() if line_box else ""
        if not raw_line:
            err = ""
            try:
                proc.kill()
                _, err = proc.communicate(timeout=2.0)
            except Exception:
                pass
            raise RuntimeError(f"Separate box failed to start ({err.strip()[:240] or 'timeout'})")

        try:
            handshake = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            proc.kill()
            proc.wait(timeout=2.0)
            raise RuntimeError(f"Invalid separate box handshake: {raw_line[:160]}") from exc

        if not isinstance(handshake, dict) or not handshake.get("ok") or not handshake.get("port"):
            proc.kill()
            proc.wait(timeout=2.0)
            raise RuntimeError(str(handshake.get("error") or "Separate box handshake rejected"))

        port = int(handshake["port"])
        pid = int(handshake.get("pid") or proc.pid)
        return _BoxHandle(
            run_name=box_info["run_name"],
            title=box_info["title"],
            url=_public_url(host, port),
            port=port,
            workspace=box_info["workspace_dir"],
            ops_room=box_info["ops_room_dir"],
            pid=pid,
            proc=proc,
        )

    def stop_box(self, port: int) -> bool:
        target: Optional[_BoxHandle] = None
        with self._lock:
            for idx, box in enumerate(self._boxes):
                if box.port == port:
                    target = self._boxes.pop(idx)
                    break
        if target is None:
            return False
        target.close()
        return True

    def shutdown_all(self) -> None:
        with self._lock:
            self._closed = True
            boxes = list(self._boxes)
            self._boxes.clear()
        for box in boxes:
            box.close()


def _main() -> int:
    """Subprocess entrypoint for an isolated separate DarkBox HUD instance."""
    from .demo import demo_turn
    from .web import create_hud_server

    raw = sys.stdin.readline()
    if not raw.strip():
        print(json.dumps({"ok": False, "error": "empty_config"}), flush=True)
        return 2
    try:
        cfg = json.loads(raw)
        backend = str(cfg.get("backend") or "local")
        host = str(cfg.get("host") or "127.0.0.1")
        preferred_port = int(cfg.get("preferred_port") or 0)
        kwargs: Dict[str, Any] = {
            "name": str(cfg.get("name") or "DarkBox Foundry"),
            "backend": backend,
            "judge_backend": str(cfg.get("judge_backend") or "host"),
            "verify_cmd": cfg.get("verify_cmd") or None,
            "pass_threshold": int(cfg.get("pass_threshold") or 85),
            "workspace_dir": pathlib.Path(cfg["workspace_dir"]),
            "runs_archive_dir": pathlib.Path(cfg["runs_archive_dir"]),
            "arsenal_dir": pathlib.Path(cfg["arsenal_dir"]),
            "ops_room_dir": pathlib.Path(cfg["ops_room_dir"]),
            "builders": [_deserialize_spec(b) for b in (cfg.get("builders") or [])],
            "judges": [_deserialize_spec(j) for j in (cfg.get("judges") or [])],
            "rules_file": pathlib.Path(cfg["rules_file"]) if cfg.get("rules_file") else None,
            "skills_dir": pathlib.Path(cfg["skills_dir"]) if cfg.get("skills_dir") else None,
            "docker_image": str(cfg.get("docker_image") or "darkbox-foundry-sandbox:latest"),
            "docker_network": str(cfg.get("docker_network") or "none"),
            "allow_oauth_egress": bool(cfg.get("allow_oauth_egress")),
            "arsenal_writable": bool(cfg.get("arsenal_writable")),
            "env_config": parse_environment_config(cfg.get("env_config")),
            "tools": parse_tool_specs(cfg.get("tools") or []),
            "config_dir": pathlib.Path(cfg["config_dir"]) if cfg.get("config_dir") else None,
            "config_path": None,
            "profiles_root": pathlib.Path(cfg["profiles_root"]) if cfg.get("profiles_root") else None,
            "home_dir": pathlib.Path(cfg["home_dir"]) if cfg.get("home_dir") else None,
            "ssh_config": parse_ssh_config(cfg.get("ssh_config")) if cfg.get("ssh_config") else None,
            "preview_url": str(cfg.get("preview_url") or ""),
            "preview_cmd": cfg.get("preview_cmd") or None,
            "advisor": cfg.get("advisor") or None,
            "ui_language": str(cfg.get("ui_language") or "en"),
            "report_language": str(cfg.get("report_language") or "en"),
            "max_rounds": int(cfg.get("max_rounds") or 3),
            "consensus_quorum": int(cfg.get("consensus_quorum") or 2),
            "round_timeout_sec": int(cfg.get("round_timeout_sec") or 1800),
            "judge_timeout_sec": cfg.get("judge_timeout_sec", DEFAULT_JUDGE_TIMEOUT_SEC),
            "verify_timeout_sec": cfg.get("verify_timeout_sec", DEFAULT_VERIFY_TIMEOUT_SEC),
            "executor": demo_turn if backend == "demo" else run_agent_local,
        }
        server = _bind_hud_server(
            create_hud_server, host=host, preferred_port=preferred_port, kwargs=kwargs
        )
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}), flush=True)
        return 1

    stop_once = threading.Event()

    def _trigger_shutdown(*_args: Any) -> None:
        if stop_once.is_set():
            return
        stop_once.set()
        threading.Thread(target=server.shutdown, daemon=True).start()

    for sig_name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _trigger_shutdown)
            except (OSError, ValueError):
                pass

    def _watch_parent_stdin() -> None:
        try:
            while sys.stdin.read(1):
                pass
        except Exception:
            pass
        _trigger_shutdown()

    threading.Thread(target=_watch_parent_stdin, daemon=True).start()

    print(
        json.dumps({"ok": True, "port": int(server.server_address[1]), "pid": os.getpid()}),
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.1)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())

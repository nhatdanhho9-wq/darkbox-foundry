"""Pluggable Multi-Vendor CLI Adapters (BYOS / OAuth-First).

Normalizes headless command execution across:
  - OpenAI Codex CLI (`codex`)
  - xAI Grok Build CLI (`grok`)
  - Anthropic Claude Code CLI (`claude`)
  - Google Antigravity CLI (`agy`)
  - OpenCode CLI (`opencode`)
  - Any custom CLI via `custom` command template

Every adapter accepts an isolated `profile_dir` (OAuth token home), `cwd`,
`read_only` mode (for Zone 2 Judges), optional `images` (multimodal `-i`),
`reasoning_effort`, and injects `$EVO_ARSENAL/bin` into `PATH`.
"""
from __future__ import annotations

import dataclasses
import os
import pathlib
import shlex
import signal
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional, Sequence, Union

from .capabilities import EnvironmentConfig, normalize_mount_spec, parse_environment_config


@dataclasses.dataclass
class AgentSpec:
    id: str
    adapter: str
    profile_dir: str
    model: str = ""
    reasoning_effort: str = ""
    binary: str = ""
    custom_args: List[str] = dataclasses.field(default_factory=list)
    focus: str = ""


@dataclasses.dataclass
class ExecResult:
    ok: bool
    rc: int
    stdout: str
    stderr: str
    elapsed_sec: float
    rate_limited: bool
    cmd: List[str]


RATE_LIMIT_MARKERS = (
    "429",
    "rate limit",
    "too many requests",
    "quota exceeded",
    "resource_exhausted",
    "usage limit",
)


def detect_rate_limit(stdout: str, stderr: str) -> bool:
    low = f"{stdout}\n{stderr}".lower()
    return any(m in low for m in RATE_LIMIT_MARKERS)


def build_command_and_env(
    spec: AgentSpec,
    prompt: str,
    cwd: pathlib.Path,
    *,
    read_only: bool = False,
    images: Sequence[str] = (),
    arsenal_dir: Optional[pathlib.Path] = None,
    base_env: Optional[Dict[str, str]] = None,
    backend: str = "local",
    docker_image: str = "darkbox-foundry-sandbox:latest",
    docker_network: str = "bridge",
    env_config: Optional[Union[EnvironmentConfig, Dict[str, Any]]] = None,
    config_dir: Optional[pathlib.Path] = None,
) -> tuple[List[str], Dict[str, str]]:
    """Return `(argv, env)` tailored to the chosen vendor CLI without shell quoting.

    When `backend == "docker"` and `read_only == False` (Zone 1 build turn), wraps
    execution in an unprivileged container (`--cap-drop=ALL`, `--security-opt=no-new-privileges`)
    mounting ONLY workspace, persistent arsenal, the agent's isolated OAuth profile,
    and explicitly declared `[environment]` overrides (GPU, extra mounts/ports/hosts/env).
    Never mounts host `~/.ssh`, `~/.aws`, or production tokens implicitly.
    """
    adapter = spec.adapter.strip().lower()
    prof = pathlib.Path(spec.profile_dir).expanduser().resolve()
    use_docker = (backend.strip().lower() == "docker" and not read_only)
    eff_cwd = pathlib.Path("/workspace") if use_docker else cwd
    eff_prof = pathlib.Path("/profile") if use_docker else prof
    eff_env_cfg = parse_environment_config(env_config)
    env = dict(base_env if base_env is not None else os.environ)
    for k, v in eff_env_cfg.extra_env.items():
        if k != "HOME":
            env[k] = v
    env["HOME"] = str(eff_prof)
    env["PWD"] = str(eff_cwd)

    if arsenal_dir is not None:
        ars = pathlib.Path("/arsenal") if use_docker else arsenal_dir.resolve()
        env["EVO_ARSENAL"] = str(ars)
        env["PATH"] = f"{ars / 'bin'}{os.pathsep}{env.get('PATH', '')}"
        prev_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{ars / 'lib'}{os.pathsep}{prev_pp}" if prev_pp else str(ars / "lib")

    def _wrap(cmd_inner: List[str]) -> tuple[List[str], Dict[str, str]]:
        if not use_docker:
            return cmd_inner, env
        dcmd = [
            "docker", "run", "--rm", "--init",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--network", docker_network or "bridge",
            "-w", "/workspace",
            "-v", f"{cwd.resolve()}:/workspace",
            "-v", f"{prof}:/profile",
            "-e", "HOME=/profile",
        ]
        # Bind mounts retain Linux ownership. Never forward a root UID or group.
        if sys.platform == "linux" and os.geteuid() and os.getegid():
            dcmd.extend(["--user", f"{os.geteuid()}:{os.getegid()}"])
        if eff_env_cfg.gpu:
            dcmd.extend(["--gpus", "all"])
        for m in eff_env_cfg.extra_mounts:
            dcmd.extend(["-v", normalize_mount_spec(m, base_dir=config_dir)])
        for p in eff_env_cfg.extra_ports:
            dcmd.extend(["-p", p])
        for h in eff_env_cfg.extra_hosts:
            dcmd.extend(["--add-host", h])
        for k, v in sorted(eff_env_cfg.extra_env.items()):
            if k != "HOME":
                dcmd.extend(["-e", f"{k}={v}"])
        if adapter == "codex":
            dcmd.extend(["-e", "CODEX_HOME=/profile"])
        if adapter == "agy":
            dcmd.extend([
                "-e", "XDG_CONFIG_HOME=/profile/.config",
                "-e", "XDG_DATA_HOME=/profile/.local/share",
                "-e", "XDG_CACHE_HOME=/profile/.cache",
                "-e", "SSH_CONNECTION=127.0.0.1 0 127.0.0.1 22",
            ])
        if arsenal_dir is not None:
            dcmd.extend([
                "-v", f"{arsenal_dir.resolve()}:/arsenal",
                "-e", "EVO_ARSENAL=/arsenal",
                "-e", "PYTHONPATH=/arsenal/lib",
            ])
        if cmd_inner and cmd_inner[-1] == "-":
            dcmd.append("-i")
        dcmd.append(docker_image)
        dcmd.extend(cmd_inner)
        return dcmd, dict(base_env if base_env is not None else os.environ)

    if adapter == "codex":
        env["CODEX_HOME"] = str(eff_prof)
        bin_name = spec.binary or "codex"
        cmd = [bin_name, "exec", "-C", str(eff_cwd), "--skip-git-repo-check"]
        if spec.model:
            cmd.extend(["-m", spec.model])
        if spec.reasoning_effort:
            cmd.extend(["--effort", spec.reasoning_effort])
        if read_only:
            cmd.extend(["-c", 'approval_policy="never"', "-s", "read-only"])
        else:
            cmd.append("--dangerously-bypass-approvals-and-sandbox")
        for img in images:
            cmd.extend(["-i", str(img)])
        cmd.extend(["--", "-"])
        return _wrap(cmd)

    if adapter == "grok":
        bin_name = spec.binary or "grok"
        cmd = [bin_name, "--cwd", str(eff_cwd), "--output-format", "plain", "--no-memory"]
        if spec.model:
            cmd.extend(["-m", spec.model])
        if spec.reasoning_effort:
            cmd.extend(["--reasoning-effort", spec.reasoning_effort])
        if read_only:
            cmd.extend(["--permission-mode", "plan", "--always-approve"])
        else:
            cmd.extend(["--permission-mode", "bypassPermissions", "--always-approve"])
        cmd.extend(["-p", prompt])
        return _wrap(cmd)

    if adapter == "claude":
        bin_name = spec.binary or "claude"
        cmd = [bin_name, "-p", prompt, "--output-format", "text"]
        if spec.model:
            cmd.extend(["--model", spec.model])
        if read_only:
            cmd.extend(["--permission-mode", "plan"])
        else:
            cmd.append("--dangerously-skip-permissions")
        return _wrap(cmd)

    if adapter == "agy":
        env["XDG_CONFIG_HOME"] = str(eff_prof / ".config")
        env["XDG_DATA_HOME"] = str(eff_prof / ".local" / "share")
        env["XDG_CACHE_HOME"] = str(eff_prof / ".cache")
        env.setdefault("SSH_CONNECTION", "127.0.0.1 0 127.0.0.1 22")
        bin_name = spec.binary or "agy"
        cmd = [bin_name, "-p", prompt, "--output-format", "text"]
        if spec.model:
            cmd.extend(["--model", spec.model])
        if read_only:
            cmd.extend(["--mode", "plan"])
        else:
            cmd.extend(["--mode", "accept-edits", "--dangerously-skip-permissions"])
        return _wrap(cmd)

    if adapter == "opencode":
        bin_name = spec.binary or "opencode"
        cmd = [bin_name, "run", "--dir", str(eff_cwd)]
        if spec.model:
            cmd.extend(["-m", spec.model])
        cmd.append(prompt)
        return _wrap(cmd)

    if adapter == "custom":
        if not spec.binary:
            raise ValueError(f"Custom adapter for {spec.id} requires `binary`")
        resolved_args = [
            a.replace("{prompt}", prompt).replace("{cwd}", str(eff_cwd)).replace("{model}", spec.model)
            for a in spec.custom_args
        ]
        if not any("{prompt}" in a for a in spec.custom_args):
            resolved_args.append(prompt)
        return _wrap([spec.binary, *resolved_args])

    raise ValueError(f"Unsupported adapter: {spec.adapter!r} (expected codex|grok|claude|agy|opencode|custom)")


def run_agent_local(
    spec: AgentSpec,
    prompt: str,
    cwd: pathlib.Path,
    *,
    read_only: bool = False,
    images: Sequence[str] = (),
    arsenal_dir: Optional[pathlib.Path] = None,
    timeout_sec: int = 900,
    backend: str = "local",
    docker_image: str = "darkbox-foundry-sandbox:latest",
    docker_network: str = "bridge",
    env_config: Optional[Union[EnvironmentConfig, Dict[str, Any]]] = None,
    config_dir: Optional[pathlib.Path] = None,
) -> ExecResult:
    """Execute an agent process (local or Docker Zone 1) with process-group timeout cleanup."""
    cmd, env = build_command_and_env(
        spec,
        prompt,
        cwd,
        read_only=read_only,
        images=images,
        arsenal_dir=arsenal_dir,
        backend=backend,
        docker_image=docker_image,
        docker_network=docker_network,
        env_config=env_config,
        config_dir=config_dir,
    )
    uses_stdin = (spec.adapter.strip().lower() == "codex" and cmd and cmd[-1] == "-")
    t0 = time.time()
    popen_kwargs: Dict[str, object] = {
        "stdin": subprocess.PIPE if uses_stdin else subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "cwd": str(cwd),
        "env": env,
    }
    if os.name != "nt":
        popen_kwargs["start_new_session"] = True

    proc = subprocess.Popen(cmd, **popen_kwargs)  # type: ignore[arg-type]
    try:
        out, err = proc.communicate(input=prompt if uses_stdin else None, timeout=timeout_sec)
        rc = int(proc.returncode)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                proc.kill()
        else:
            proc.kill()
        try:
            out, err = proc.communicate(timeout=5)
        except Exception:
            out, err = "", ""
        err = f"timeout>{timeout_sec}s\n{err}"
        rc = -9

    return ExecResult(
        ok=(rc == 0),
        rc=rc,
        stdout=out or "",
        stderr=err or "",
        elapsed_sec=round(time.time() - t0, 2),
        rate_limited=detect_rate_limit(out or "", err or ""),
        cmd=[shlex.quote(c) if i > 0 else c for i, c in enumerate(cmd[:-1])] + ["<prompt>"],
    )

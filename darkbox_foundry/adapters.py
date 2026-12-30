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
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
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


def normalize_docker_network(docker_network: Optional[str]) -> str:
    """Default is `none` (no egress). An empty value does not fall open to bridge."""
    raw = "" if docker_network is None else str(docker_network).strip().lower()
    return raw or "none"


_PROMOTE_LOCK = threading.Lock()
UNSAFE_ZONE2_ADAPTERS = frozenset({"opencode"})
ZONE2_READ_ONLY_ADAPTERS = frozenset({"codex", "claude", "grok", "agy", "custom"})


def oauth_mount_mode(docker_network: Optional[str], allow_oauth_egress: bool) -> str:
    """`ro` mounts `/profile` read-only ONLY when `allow_oauth_egress` is explicitly enabled.

    When `allow_oauth_egress` is False (default — including `--network none`), `/profile`
    is NOT mounted into Zone 1 containers (`denied`) so no host OAuth credentials exist
    inside the container to stage into `/workspace` or `/arsenal`.
    """
    return "ro" if allow_oauth_egress else "denied"


def describe_isolation(
    *,
    backend: str,
    docker_network: Optional[str] = None,
    allow_oauth_egress: bool = False,
    arsenal_writable: bool = False,
    read_only: bool = False,
) -> Dict[str, Any]:
    """Honest boundary for the HUD and doctor. Local mode shares the host."""
    kind = (backend or "local").strip().lower()
    if kind == "demo":
        return {
            "backend": "demo",
            "network": "none",
            "oauth_mount": "absent",
            "arsenal_mount": "absent",
            "filesystem": "disposable-temp",
            "note": "Demo never starts a vendor CLI and does not read host credentials.",
        }
    if kind != "docker":
        return {
            "backend": "local",
            "network": "host-shared",
            "oauth_mount": "host-profile",
            "arsenal_mount": "host-shared",
            "filesystem": "host-shared",
            "note": "Local backend shares the host filesystem and host network. It is not a container boundary.",
        }
    network = normalize_docker_network(docker_network)
    mount = oauth_mount_mode(network, allow_oauth_egress)
    arsenal_mount = "rw" if arsenal_writable else "ro"
    if mount == "denied" and network == "none":
        note = (
            f"Docker network is none (direct egress blocked), /profile is not mounted (denied), "
            f"and /arsenal is mounted {arsenal_mount}; only /workspace is writable by default so "
            f"container processes cannot read or stage host OAuth credentials."
        )
    elif mount == "denied":
        note = (
            f"Docker network is {network} and allow_oauth_egress is false: /profile is not mounted (denied) "
            f"and /arsenal is mounted {arsenal_mount}."
        )
    elif network == "none":
        note = (
            f"allow_oauth_egress is true under --network none: /profile is mounted read-only and /arsenal is {arsenal_mount}. "
            f"Direct packet egress is blocked. Zone 1 writes go to a scratch /workspace and are promoted only when "
            f"profile file hashes and raw, base64, hex, reversed, urlencoded, and rot13 copies are absent. "
            f"A custom cipher of a token can still be written into /workspace."
        )
    else:
        note = (
            f"allow_oauth_egress is true on network {network}: /profile is mounted read-only and /arsenal is {arsenal_mount}. "
            f"A builder can read /profile and send bytes over the network. Scratch promote refuses profile file hashes "
            f"and raw, base64, hex, reversed, urlencoded, and rot13 copies before they reach host /workspace or /arsenal. "
            f"A custom cipher can still be written into /workspace."
        )
    return {
        "backend": "docker",
        "network": network,
        "oauth_mount": mount,
        "arsenal_mount": arsenal_mount,
        "filesystem": "container",
        "workspace_mount": "ro" if read_only else "rw",
        "note": note,
    }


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
    docker_network: str = "none",
    allow_oauth_egress: bool = False,
    arsenal_writable: bool = False,
    env_config: Optional[Union[EnvironmentConfig, Dict[str, Any]]] = None,
    config_dir: Optional[pathlib.Path] = None,
) -> tuple[List[str], Dict[str, str]]:
    """Return `(argv, env)` tailored to the chosen vendor CLI without shell quoting.

    When `backend == "docker"` and `read_only == False` (Zone 1 build turn), wraps
    execution in an unprivileged container (`--cap-drop=ALL`, `--security-opt=no-new-privileges`).
    Fail-closed defaults: `--network none`, `/profile` NOT mounted (`FOUNDRY_OAUTH_MOUNT=denied`)
    unless `allow_oauth_egress=True`, and `/arsenal` mounted read-only (`:ro`) unless
    `arsenal_writable=True`. Refuses to mount host `$HOME` directly so `~/.ssh`, `~/.aws`,
    and `~/.gnupg` stay off-limits.
    Zone 2 (`read_only=True`) stays on the host and refuses adapters lacking a native read-only CLI flag.
    """
    adapter = spec.adapter.strip().lower()
    prof = pathlib.Path(spec.profile_dir).expanduser().resolve()
    use_docker = (backend.strip().lower() == "docker" and not read_only)
    home_res = pathlib.Path.home().resolve()
    if use_docker and (prof == home_res or home_res.is_relative_to(prof)):
        raise ValueError(
            "Refusing to mount host $HOME (or a parent directory containing $HOME) directly into Docker Zone 1 `/profile` "
            "(would expose ~/.ssh, ~/.aws, and ~/.gnupg). Use an isolated profile_dir "
            "via `foundry doctor --seed-profiles`."
        )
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
        network = normalize_docker_network(docker_network)
        mount_oauth = oauth_mount_mode(network, allow_oauth_egress) == "ro"
        dcmd = [
            "docker", "run", "--rm", "--init",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--network", network,
            "-w", "/workspace",
            "-v", f"{cwd.resolve()}:/workspace",
        ]
        if mount_oauth:
            dcmd.extend(["-v", f"{prof}:/profile:ro", "-e", "HOME=/profile"])
            if allow_oauth_egress and network != "none":
                dcmd.extend(["-e", "FOUNDRY_OAUTH_EGRESS=opt-in"])
        else:
            dcmd.extend(["-e", "HOME=/tmp/foundry-no-oauth", "-e", "FOUNDRY_OAUTH_MOUNT=denied"])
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
        if mount_oauth and adapter == "codex":
            dcmd.extend(["-e", "CODEX_HOME=/profile"])
        if mount_oauth and adapter == "agy":
            dcmd.extend([
                "-e", "XDG_CONFIG_HOME=/profile/.config",
                "-e", "XDG_DATA_HOME=/profile/.local/share",
                "-e", "XDG_CACHE_HOME=/profile/.cache",
                "-e", "SSH_CONNECTION=127.0.0.1 0 127.0.0.1 22",
            ])
        if arsenal_dir is not None:
            ars_mode = "" if arsenal_writable else ":ro"
            dcmd.extend([
                "-v", f"{arsenal_dir.resolve()}:/arsenal{ars_mode}",
                "-e", "EVO_ARSENAL=/arsenal",
                "-e", "PYTHONPATH=/arsenal/lib",
            ])
        if cmd_inner and cmd_inner[-1] == "-":
            dcmd.append("-i")
        dcmd.append(docker_image)
        if mount_oauth and allow_oauth_egress and network != "none" and adapter != "custom":
            # Keep host /profile strictly read-only while giving real vendor CLIs a writable
            # container-ephemeral HOME (/tmp/foundry-home) for session logs & caches.
            ephemeral_boot = (
                'mkdir -p /tmp/foundry-home && cp -a /profile/. /tmp/foundry-home/ 2>/dev/null || true; '
                'export HOME=/tmp/foundry-home; '
                'if [ -n "${CODEX_HOME:-}" ]; then export CODEX_HOME=/tmp/foundry-home; fi; '
                'if [ -n "${XDG_CONFIG_HOME:-}" ]; then '
                'export XDG_CONFIG_HOME=/tmp/foundry-home/.config '
                'XDG_DATA_HOME=/tmp/foundry-home/.local/share '
                'XDG_CACHE_HOME=/tmp/foundry-home/.cache; fi; '
                'exec "$@"'
            )
            dcmd.extend(["sh", "-c", ephemeral_boot, "--", *cmd_inner])
        else:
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
            cmd.extend(["--permission-mode", "plan"])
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
        if read_only:
            raise ValueError(
                "Adapter 'opencode' has no verified native read-only CLI flag and is refused for host Zone 2 "
                "(read_only=True) judging. Use 'codex', 'claude', 'grok', or 'agy' for [[judges]], "
                "or run 'opencode' only as a Zone 1 builder."
            )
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


def _copy_tree_for_scratch(src: pathlib.Path, dst: pathlib.Path) -> None:
    """Copy a host tree into a Zone 1 scratch dir. Skip VCS metadata."""
    dst.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(
            src,
            dst,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns(".git", "__pycache__"),
        )
    if os.geteuid() == 0:
        for dirpath, _dirnames, filenames in os.walk(dst):
            os.chmod(dirpath, 0o777)
            for name in filenames:
                try:
                    os.chmod(os.path.join(dirpath, name), 0o666)
                except OSError:
                    pass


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
    docker_network: str = "none",
    allow_oauth_egress: bool = False,
    arsenal_writable: bool = False,
    env_config: Optional[Union[EnvironmentConfig, Dict[str, Any]]] = None,
    config_dir: Optional[pathlib.Path] = None,
) -> ExecResult:
    """Execute an agent process (local or Docker Zone 1) with process-group timeout cleanup.

    When Docker mounts `/profile` (`allow_oauth_egress=True`), the container writes to a
    scratch copy. Profile credential bytes are refused before promote back to the host.
    """
    use_scratch = backend.strip().lower() == "docker" and not read_only and bool(allow_oauth_egress)
    scratch_root: Optional[pathlib.Path] = None
    exec_cwd = cwd
    exec_ars = arsenal_dir
    baseline_cwd: Optional[Dict[str, str]] = None
    baseline_ars: Optional[Dict[str, str]] = None
    if use_scratch:
        from .judge import _snapshot_workspace

        scratch_root = pathlib.Path(tempfile.mkdtemp(prefix="foundry-z1-"))
        exec_cwd = scratch_root / "workspace"
        _copy_tree_for_scratch(cwd, exec_cwd)
        baseline_cwd = _snapshot_workspace(exec_cwd)
        if arsenal_writable and arsenal_dir is not None:
            exec_ars = scratch_root / "arsenal"
            _copy_tree_for_scratch(arsenal_dir, exec_ars)
            baseline_ars = _snapshot_workspace(exec_ars)
    cmd, env = build_command_and_env(
        spec,
        prompt,
        exec_cwd,
        read_only=read_only,
        images=images,
        arsenal_dir=exec_ars,
        backend=backend,
        docker_image=docker_image,
        docker_network=docker_network,
        allow_oauth_egress=allow_oauth_egress,
        arsenal_writable=arsenal_writable,
        env_config=env_config,
        config_dir=config_dir,
    )
    uses_stdin = (spec.adapter.strip().lower() == "codex" and cmd and cmd[-1] == "-")
    t0 = time.time()
    host_cwd = cwd if cwd.is_dir() else exec_cwd
    popen_kwargs: Dict[str, object] = {
        "stdin": subprocess.PIPE if uses_stdin else subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "cwd": str(host_cwd),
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

    refused: List[str] = []
    if use_scratch and scratch_root is not None:
        try:
            from .judge import promote_clean_tree

            prof = pathlib.Path(spec.profile_dir).expanduser()
            with _PROMOTE_LOCK:
                refused.extend(promote_clean_tree(exec_cwd, cwd, [prof], baseline_hashes=baseline_cwd))
                if exec_ars is not arsenal_dir and exec_ars is not None and arsenal_dir is not None:
                    for rel in promote_clean_tree(exec_ars, arsenal_dir, [prof], baseline_hashes=baseline_ars):
                        refused.append(f"arsenal/{rel}")
        finally:
            shutil.rmtree(scratch_root, ignore_errors=True)
    if refused:
        err = (err or "") + "\nprofile staging refused on promote: " + ",".join(refused[:12])
        if rc == 0:
            rc = 42

    return ExecResult(
        ok=(rc == 0),
        rc=rc,
        stdout=out or "",
        stderr=err or "",
        elapsed_sec=round(time.time() - t0, 2),
        rate_limited=detect_rate_limit(out or "", err or ""),
        cmd=[shlex.quote(c) if i > 0 else c for i, c in enumerate(cmd[:-1])] + ["<prompt>"],
    )

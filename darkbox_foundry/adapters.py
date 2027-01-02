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
import re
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
from .quota import cooldown_seconds, quota_backoff_seconds
from .ssh_backend import SSHConfig, build_ssh_command, parse_ssh_config


@dataclasses.dataclass
class AgentSpec:
    id: str
    adapter: str
    profile_dir: str = ""
    model: str = ""
    reasoning_effort: str = ""
    binary: str = ""
    custom_args: List[str] = dataclasses.field(default_factory=list)
    focus: str = ""
    profile_dirs: List[str] = dataclasses.field(default_factory=list)
    _cooldowns: Dict[str, float] = dataclasses.field(default_factory=dict, init=False, repr=False, compare=False)
    _active: int = dataclasses.field(default=1, init=False, repr=False, compare=False)
    _failovers: int = dataclasses.field(default=0, init=False, repr=False, compare=False)

    _turns: int = dataclasses.field(default=0, init=False, repr=False, compare=False)
    _turn_started: Optional[float] = dataclasses.field(default=None, init=False, repr=False, compare=False)
    _elapsed_sec: float = dataclasses.field(default=0., init=False, repr=False, compare=False)

    def __post_init__(self):
        paths = self.profile_dirs or [self.profile_dir]
        if not isinstance(paths, list) or any(not isinstance(p, str) or not p.strip() for p in paths):
            raise ValueError("Expected profile_dir or a nonempty profile_dirs array")
        self.profile_dirs = list(dict.fromkeys(paths))
        self.profile_dir = self.profile_dirs[0]

    def slots(self):
        return {"active_slot": self._active, "slot_count": len(self.profile_dirs),
                "failovers": self._failovers}


def run_with_failover(executor, spec, prompt, cwd, *, on_slot=None, **kwargs):
    """Keep cooldowns on the logical agent across rounds. Never expose profile paths.

    Pre-checks local quota telemetry (5h/7d or token balance) before spawning a CLI so exhausted primaries
    auto-failover to a healthy Backup immediately or auto-bench cleanly until quota resets.
    """
    elapsed = 0.0
    result = None
    skipped_reasons: List[str] = []
    skipped_any = False
    for index, path in enumerate(spec.profile_dirs, 1):
        if spec._cooldowns.get(path, 0) > time.monotonic():
            skipped_any = True
            skipped_reasons.append("cooldown")
            continue
        exhausted, backoff_sec, reason = quota_backoff_seconds(spec.adapter, path)
        if exhausted:
            if backoff_sec > 0:
                spec._cooldowns[path] = time.monotonic() + backoff_sec
            skipped_any = True
            skipped_reasons.append(reason)
            continue
        if result is not None or (skipped_any and spec._active != index):
            spec._failovers += 1
        spec._active = index
        if on_slot:
            on_slot(spec)
        slot = dataclasses.replace(spec, profile_dir=path, profile_dirs=[path])
        if result is None:
            spec._turns += 1
        spec._turn_started = time.time() - elapsed
        try:
            result = executor(slot, prompt, cwd, **kwargs)
            elapsed += result.elapsed_sec
            spec._elapsed_sec = round(elapsed, 2)
        finally:
            spec._turn_started = None
        is_rl = bool(result.rate_limited or detect_rate_limit(result.stdout, result.stderr))
        # Do not falsely mark a clean rc=0 full agent report as rate-limited just because test logs mention "429"
        if result.ok and len((result.stdout or "").strip()) >= 300:
            is_rl = False
        if not is_rl:
            return dataclasses.replace(result, elapsed_sec=round(elapsed, 2), rate_limited=False)
        spec._cooldowns[path] = time.monotonic() + cooldown_seconds(f"{result.stderr}\n{result.stdout}")
    spec._active = 0
    detail = ", ".join(dict.fromkeys(skipped_reasons)) if skipped_reasons else "rate limited"
    return ExecResult(False, 75, "", f"Auto-benched ({detail})", round(elapsed, 2), True, [])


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
    "usage limit", "out of credits", "insufficient_quota", "try again in",
    "5-hour limit", "5 hour limit", "credit balance is too low",
)


_HTTP_429_RE = re.compile(r"(?<![a-z0-9])429(?![a-z0-9])")


def detect_rate_limit(stdout: str, stderr: str) -> bool:
    low = f"{stdout}\n{stderr}".lower()
    if _HTTP_429_RE.search(low):
        return True
    return any(m in low for m in RATE_LIMIT_MARKERS if m != "429")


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
    ssh_config: Optional[Union[SSHConfig, Dict[str, Any]]] = None,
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
    if kind == "ssh":
        cfg = parse_ssh_config(ssh_config) if ssh_config else None
        host_label = f"{cfg.user}@{cfg.host}:{cfg.port}" if cfg else "unconfigured"
        return {
            "backend": "ssh",
            "network": "remote-vm",
            "oauth_mount": "remote-profile",
            "arsenal_mount": "remote-shared",
            "filesystem": "remote-vm",
            "remote_host": cfg.host if cfg else "",
            "remote_port": cfg.port if cfg else 22,
            "remote_workspace": cfg.remote_workspace if cfg else "",
            "strict_host_key_checking": cfg.strict_host_key_checking if cfg else "",
            "note": (
                f"SSH backend executes Zone 1 turns on remote VM/VPS ({host_label}); "
                "filesystem and network isolation depend on the remote guest OS and host-side L3 firewall."
            ),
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
    judge_backend: str = "host",
    docker_image: str = "darkbox-foundry-sandbox:latest",
    docker_network: str = "none",
    allow_oauth_egress: bool = False,
    arsenal_writable: bool = False,
    env_config: Optional[Union[EnvironmentConfig, Dict[str, Any]]] = None,
    config_dir: Optional[pathlib.Path] = None,
    ssh_config: Optional[Union[SSHConfig, Dict[str, Any]]] = None,
    ssh_binary: Optional[str] = None,
) -> tuple[List[str], Dict[str, str]]:
    """Return `(argv, env)` tailored to the chosen vendor CLI without shell quoting.

    When `backend == "docker"` and `read_only == False` (Zone 1 build turn), wraps
    execution in an unprivileged container (`--cap-drop=ALL`, `--security-opt=no-new-privileges`).
    When `backend == "ssh"` and `read_only == False`, wraps execution over OpenSSH targeting
    the configured remote Linux VM/VPS (`[ssh]` block) with strict POSIX `shlex.quote()` safety.
    Fail-closed defaults: `--network none`, `/profile` NOT mounted (`FOUNDRY_OAUTH_MOUNT=denied`)
    unless `allow_oauth_egress=True`, and `/arsenal` mounted read-only (`:ro`) unless
    `arsenal_writable=True`. Refuses to mount host `$HOME` directly so `~/.ssh`, `~/.aws`,
    and `~/.gnupg` stay off-limits.
    Docker Judges get separate read-only mounts. Host Judges require native read-only flags.
    """
    adapter = spec.adapter.strip().lower()
    prof = pathlib.Path(spec.profile_dir).expanduser().resolve()
    if judge_backend not in ("host", "docker") or backend not in ("docker", "local", "ssh"):
        raise ValueError("Unknown execution backend")
    enclave = read_only and judge_backend == "docker"
    use_ssh = (backend == "ssh" and not read_only)
    use_docker = enclave or (backend == "docker" and not read_only)
    parsed_ssh: Optional[SSHConfig] = None
    if use_ssh:
        parsed_ssh = parse_ssh_config(ssh_config, require_host=True)
        if parsed_ssh is None or not parsed_ssh.host:
            raise ValueError("backend='ssh' requires a valid [ssh] configuration (host, user)")
    if use_docker and (not docker_image or docker_image.startswith("-")):
        raise ValueError("Invalid Docker image")
    home_res = pathlib.Path.home().resolve()
    if use_docker and (prof == home_res or home_res.is_relative_to(prof)):
        raise ValueError(
            "Refusing to mount host $HOME (or a parent directory containing $HOME) directly into Docker Zone 1 `/profile` "
            "(would expose ~/.ssh, ~/.aws, and ~/.gnupg). Use an isolated profile_dir "
            "via `foundry doctor --seed-profiles`."
        )
    eff_cwd: Any = (
        pathlib.PurePosixPath(parsed_ssh.remote_workspace)
        if use_ssh and parsed_ssh is not None
        else (pathlib.Path("/workspace") if use_docker else cwd)
    )
    eff_prof: Any = (
        pathlib.PurePosixPath(spec.profile_dir)
        if use_ssh
        else (pathlib.Path("/profile") if use_docker else prof)
    )
    eff_env_cfg = parse_environment_config(None if enclave else env_config)
    env = dict(base_env if base_env is not None else os.environ)
    for k, v in eff_env_cfg.extra_env.items():
        if k != "HOME":
            env[k] = v
    env["HOME"] = str(eff_prof)
    if os.name == "nt" and not use_docker and not use_ssh:
        env["USERPROFILE"] = str(eff_prof)
        prof_drive = getattr(eff_prof, "drive", "")
        if prof_drive:
            env["HOMEDRIVE"] = prof_drive
            env["HOMEPATH"] = str(eff_prof)[len(prof_drive):] or "\\"
    env["PWD"] = str(eff_cwd)

    if arsenal_dir is not None and not use_ssh:
        ars = pathlib.Path("/arsenal") if use_docker else arsenal_dir.resolve()
        env["EVO_ARSENAL"] = str(ars)
        env["PATH"] = f"{ars / 'bin'}{os.pathsep}{env.get('PATH', '')}"
        prev_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{ars / 'lib'}{os.pathsep}{prev_pp}" if prev_pp else str(ars / "lib")

    def _wrap(cmd_inner: List[str]) -> tuple[List[str], Dict[str, str]]:
        if use_ssh and parsed_ssh is not None:
            scmd = build_ssh_command(
                parsed_ssh,
                cmd_inner,
                adapter=adapter,
                profile_dir=spec.profile_dir,
                extra_env=eff_env_cfg.extra_env,
                uses_stdin=(adapter == "codex" and bool(cmd_inner) and cmd_inner[-1] == "-"),
                ssh_binary=ssh_binary,
            )
            return scmd, dict(base_env if base_env is not None else os.environ)
        if not use_docker:
            return cmd_inner, env
        network = normalize_docker_network(docker_network)
        mount_oauth = enclave or oauth_mount_mode(network, allow_oauth_egress) == "ro"
        dcmd = [
            "docker", "run", "--rm", "--init",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--network", network,
            "-w", "/workspace",
            "-v", f"{cwd.resolve()}:/workspace" + (":ro" if enclave else ""),
        ]
        if mount_oauth:
            dcmd.extend(["-v", f"{prof}:/profile:ro", "-e", "HOME=/profile"])
            if allow_oauth_egress and network != "none":
                dcmd.extend(["-e", "FOUNDRY_OAUTH_EGRESS=opt-in"])
        else:
            dcmd.extend(["-e", "HOME=/tmp/foundry-no-oauth", "-e", "FOUNDRY_OAUTH_MOUNT=denied"])
        # Bind mounts retain Linux ownership. Never forward a root UID or group.
        if enclave:
            dcmd.extend(["--user", "10001:10001"])
        elif sys.platform == "linux" and os.geteuid() and os.getegid():
            dcmd.extend(["--user", f"{os.geteuid()}:{os.getegid()}"])
        if eff_env_cfg.gpu:
            dcmd.extend(["--gpus", "all"])
        for device in eff_env_cfg.extra_devices:
            dcmd.extend(["--device", device])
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
            ars_mode = "" if arsenal_writable and not enclave else ":ro"
            dcmd.extend([
                "-v", f"{arsenal_dir.resolve()}:/arsenal{ars_mode}",
                "-e", "EVO_ARSENAL=/arsenal",
                "-e", "PYTHONPATH=/arsenal/lib",
            ])
        if cmd_inner and cmd_inner[-1] == "-":
            dcmd.append("-i")
        dcmd.append(docker_image)
        if (enclave or (mount_oauth and allow_oauth_egress and network != "none")) and adapter != "custom":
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
            # In non-interactive `--permission-mode plan`, invoking shell/write/subagent
            # tools triggers an immediate "User cancelled the execution" abort (rc=0, no JSON).
            cmd.extend([
                "--permission-mode", "plan",
                "--disable-web-search",
                "--no-subagents",
                "--disallowed-tools", "run_terminal_cmd,write,search_replace",
            ])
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
        if not use_ssh:
            try:
                tok = prof / ".gemini" / "antigravity-cli" / "antigravity-oauth-token-unified"
                sess = prof / ".gemini" / "antigravity-cli" / "antigravity-oauth-token-unified-session"
                if tok.is_file() and not tok.is_symlink() and not sess.exists() and not sess.is_symlink():
                    sess.touch(exist_ok=True)
                    if os.name == "posix":
                        sess.chmod(0o600)
            except OSError:
                pass
        bin_name = spec.binary or "agy"
        # `--no-server` keeps each profile_dir on its own OAuth home. Without it,
        # every slot attaches to one shared agy daemon and failover cannot switch accounts.
        cmd = [bin_name, "--no-server", "-p", prompt, "--output-format", "text"]
        if spec.model:
            cmd.extend(["--model", spec.model])
        if read_only:
            cmd.extend(["--mode", "plan"])
        else:
            cmd.extend(["--mode", "accept-edits", "--dangerously-skip-permissions"])
        return _wrap(cmd)

    if adapter == "opencode":
        if read_only and not enclave:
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
    if hasattr(os, "geteuid") and os.geteuid() == 0:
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
    timeout_sec: int = 1800,
    backend: str = "local",
    judge_backend: str = "host",
    docker_image: str = "darkbox-foundry-sandbox:latest",
    docker_network: str = "none",
    allow_oauth_egress: bool = False,
    arsenal_writable: bool = False,
    env_config: Optional[Union[EnvironmentConfig, Dict[str, Any]]] = None,
    config_dir: Optional[pathlib.Path] = None,
    ssh_config: Optional[Union[SSHConfig, Dict[str, Any]]] = None,
    ssh_binary: Optional[str] = None,
) -> ExecResult:
    """Execute an agent process (local, Docker Zone 1, or remote SSH VM) with process-group timeout cleanup.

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
        judge_backend=judge_backend,
        docker_image=docker_image,
        docker_network=docker_network,
        allow_oauth_egress=allow_oauth_egress,
        arsenal_writable=arsenal_writable,
        env_config=env_config,
        config_dir=config_dir,
        ssh_config=ssh_config,
        ssh_binary=ssh_binary,
    )
    uses_stdin = (
        spec.adapter.strip().lower() == "codex"
        and ((bool(cmd) and cmd[-1] == "-") or (backend.strip().lower() == "ssh" and not read_only))
    )
    if os.name == "nt" and cmd:
        resolved = shutil.which(cmd[0], path=env.get("PATH"))
        if resolved:
            cmd = [resolved, *cmd[1:]]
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

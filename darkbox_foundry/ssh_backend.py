"""Universal Remote VM/VPS SSH Execution Backend (`backend = "ssh"`).

Runs Zone 1 peer agents on ANY remote Linux KVM VM, Proxmox guest, Hyper-V VM,
or cloud VPS over standard OpenSSH (`ssh`) with zero OS lock-in and zero external
Python runtime dependencies.

Security & hygiene guarantees:
  - Strict input validation on `host`, `user`, `port`, `key_path`, `remote_workspace`,
    `remote_arsenal`, `strict_host_key_checking`, and `ssh_binary` (rejecting
    OpenSSH `-o` option injection, control characters, relative paths, spaces/metachars,
    and `..` traversal).
  - Zero local `shell=True`; every remote argument and env value is POSIX-escaped
    via `shlex.quote()`.
  - Non-interactive hardened OpenSSH flags (`-T`, `BatchMode=yes`, `ConnectTimeout`,
    `ServerAliveInterval`, `IdentitiesOnly=yes` when `key_path` is set, `--` before
    destination).
"""
from __future__ import annotations

import dataclasses
import ipaddress
import pathlib
import re
import shlex
import shutil
import subprocess
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Union

_USER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9._-]{0,63}$")
_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_DNS_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
_ALL_DIGITS_DOT_RE = re.compile(r"^[0-9.]+$")
_SAFE_POSIX_SEG_RE = re.compile(r"^[A-Za-z0-9._@:+-]+$")
_VALID_STRICT_HOST_KEY = frozenset({"yes", "accept-new", "no"})


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


def validate_ssh_host(host: str) -> str:
    """Validate an SSH host (IPv4, IPv6, or RFC 1123 hostname) and reject option injection."""
    if not isinstance(host, str):
        raise ValueError("SSH host must be a string")
    raw = host.strip()
    if not raw:
        raise ValueError("SSH host is required when backend = 'ssh'")
    if len(raw) > 253 or _has_control_chars(raw) or any(ch.isspace() for ch in raw):
        raise ValueError(f"Malformed SSH host: {host!r}")
    if raw.startswith("-"):
        raise ValueError(f"SSH host must not start with '-' (option injection rejected): {host!r}")
    if "@" in raw or "/" in raw or "\\" in raw:
        raise ValueError(f"SSH host must not contain '@', '/', or '\\\\': {host!r}")

    candidate_ip = raw[1:-1] if (raw.startswith("[") and raw.endswith("]")) else raw
    try:
        ipaddress.ip_address(candidate_ip)
        return candidate_ip
    except ValueError:
        pass

    if raw.startswith("[") or raw.endswith("]") or ":" in raw:
        raise ValueError(f"Malformed IPv6/SSH host: {host!r}")
    if _ALL_DIGITS_DOT_RE.match(raw):
        raise ValueError(f"Malformed IPv4 SSH host: {host!r}")
    if raw.startswith(".") or raw.endswith(".") or ".." in raw:
        raise ValueError(f"Malformed DNS SSH host: {host!r}")

    labels = raw.split(".")
    if not all(_DNS_LABEL_RE.match(lbl) for lbl in labels):
        raise ValueError(f"Malformed SSH host: {host!r}")
    return raw


def validate_ssh_user(user: str, *, allow_empty: bool = False) -> str:
    if not isinstance(user, str):
        raise ValueError("SSH user must be a string")
    raw = user.strip()
    if not raw:
        if allow_empty:
            return ""
        raise ValueError("SSH user is required when backend = 'ssh'")
    if _has_control_chars(raw) or not _USER_RE.match(raw):
        raise ValueError(f"Malformed SSH user: {user!r}")
    return raw


def validate_ssh_port(port: Any) -> int:
    if isinstance(port, bool):
        raise ValueError(f"Invalid SSH port: {port!r}")
    try:
        num = int(port)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid SSH port: {port!r}") from exc
    if not (1 <= num <= 65535):
        raise ValueError(f"SSH port out of range (1-65535): {port!r}")
    return num


def validate_ssh_key_path(key_path: str) -> str:
    if not isinstance(key_path, str):
        raise ValueError("SSH key_path must be a string")
    if not key_path:
        return ""
    raw = key_path.strip()
    if not raw:
        raise ValueError("SSH key_path must not be whitespace-only")
    if _has_control_chars(raw) or raw.startswith("-"):
        raise ValueError(f"Malformed SSH key_path: {key_path!r}")
    return raw


def validate_remote_posix_path(
    path: str,
    *,
    field_name: str,
    allow_empty: bool = False,
    allow_tilde: bool = False,
) -> str:
    if not isinstance(path, str):
        raise ValueError(f"{field_name} must be a string")
    if path == "":
        if allow_empty:
            return ""
        raise ValueError(f"{field_name} must be a non-empty absolute POSIX path")
    if _has_control_chars(path) or path != path.strip() or any(ch.isspace() for ch in path):
        raise ValueError(f"Malformed {field_name}: {path!r}")
    if path.startswith("-"):
        raise ValueError(f"{field_name} must not start with '-': {path!r}")

    if allow_tilde and (path == "~" or path.startswith("~/")):
        rest = path[2:] if path.startswith("~/") else ""
        if rest:
            segs = rest.rstrip("/").split("/")
            for seg in segs:
                if not seg or seg in (".", "..") or not _SAFE_POSIX_SEG_RE.fullmatch(seg):
                    raise ValueError(f"{field_name} contains disallowed path segment: {path!r}")
        return path

    if not path.startswith("/"):
        raise ValueError(f"{field_name} must be an absolute POSIX path starting with '/': {path!r}")
    norm = path.rstrip("/")
    if not norm:
        raise ValueError(f"{field_name} must not be filesystem root '/'")
    if "//" in norm:
        raise ValueError(f"Malformed {field_name} (duplicate '/'): {path!r}")
    for seg in norm.lstrip("/").split("/"):
        if seg in (".", "..") or not _SAFE_POSIX_SEG_RE.fullmatch(seg):
            raise ValueError(f"{field_name} contains disallowed segment or metacharacters: {path!r}")
    return norm


def normalize_strict_host_key_checking(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("yes", "true"):
            return "yes"
        if low == "accept-new":
            return "accept-new"
        if low in ("no", "false"):
            return "no"
    raise ValueError(
        f"Invalid strict_host_key_checking={value!r} (expected 'yes', 'accept-new', 'no', or bool)"
    )


def validate_ssh_binary(binary: str) -> str:
    if not isinstance(binary, str):
        raise ValueError("ssh_binary must be a string")
    raw = binary.strip()
    if not raw or _has_control_chars(raw) or any(ch.isspace() for ch in raw) or raw.startswith("-"):
        raise ValueError(f"Malformed ssh_binary: {binary!r}")
    return raw


@dataclasses.dataclass
class SSHConfig:
    host: str
    user: str
    port: int = 22
    key_path: str = ""
    remote_workspace: str = "/workspace"
    remote_arsenal: str = "/opt/evo-arsenal"
    strict_host_key_checking: Any = "accept-new"
    connect_timeout_sec: int = 15
    ssh_binary: str = "ssh"

    def __post_init__(self) -> None:
        self.host = validate_ssh_host(self.host)
        self.user = validate_ssh_user(self.user, allow_empty=False)
        self.port = validate_ssh_port(self.port)
        self.key_path = validate_ssh_key_path(self.key_path)
        self.remote_workspace = validate_remote_posix_path(
            self.remote_workspace, field_name="remote_workspace", allow_empty=False
        )
        self.remote_arsenal = validate_remote_posix_path(
            self.remote_arsenal, field_name="remote_arsenal", allow_empty=True
        )
        self.strict_host_key_checking = normalize_strict_host_key_checking(self.strict_host_key_checking)
        if isinstance(self.connect_timeout_sec, bool):
            raise ValueError("connect_timeout_sec must be an integer")
        try:
            cto = int(self.connect_timeout_sec)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid connect_timeout_sec: {self.connect_timeout_sec!r}") from exc
        if not (1 <= cto <= 300):
            raise ValueError(f"connect_timeout_sec out of range (1-300): {cto}")
        self.connect_timeout_sec = cto
        self.ssh_binary = validate_ssh_binary(self.ssh_binary)

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


# Compatibility alias
SshConfig = SSHConfig


def parse_ssh_config(
    raw: Optional[Union[SSHConfig, Mapping[str, Any]]],
    *,
    require_host: bool = False,
) -> Optional[SSHConfig]:
    """Parse `[ssh]` config block from a full TOML dict, `[ssh]` mapping, or `SSHConfig`.

    Returns `None` when no `[ssh]` configuration is present (unless `require_host=True`).
    """
    if raw is None:
        if require_host:
            raise ValueError("backend='ssh' requires a valid [ssh] configuration (host, user)")
        return None

    if isinstance(raw, SSHConfig):
        return dataclasses.replace(raw)

    if not isinstance(raw, Mapping):
        raise ValueError(f"Unsupported ssh_config type: {type(raw).__name__}")

    if "ssh" in raw:
        section = raw.get("ssh")
        if section is None or (isinstance(section, Mapping) and not section):
            if require_host:
                raise ValueError("backend='ssh' requires a non-empty [ssh] configuration")
            return None
        if not isinstance(section, Mapping):
            raise ValueError("[ssh] configuration block must be a table/mapping")
    elif any(k in raw for k in ("host", "user", "port", "key_path", "remote_workspace", "remote_arsenal")):
        section = raw
    else:
        if require_host:
            raise ValueError("backend='ssh' requires a [ssh] configuration block")
        return None

    return SSHConfig(
        host=str(section.get("host", "") or ""),
        user=str(section.get("user", "") or ""),
        port=section.get("port", 22),  # type: ignore[arg-type]
        key_path=str(section.get("key_path", "") or ""),
        remote_workspace=str(section.get("remote_workspace", "/workspace") if "remote_workspace" in section else "/workspace"),
        remote_arsenal=str(section.get("remote_arsenal", "/opt/evo-arsenal") if "remote_arsenal" in section else "/opt/evo-arsenal"),
        strict_host_key_checking=section.get("strict_host_key_checking", "accept-new"),
        connect_timeout_sec=section.get("connect_timeout_sec", 15),  # type: ignore[arg-type]
        ssh_binary=str(section.get("ssh_binary", "ssh") or "ssh"),
    )


def validate_ssh_config(cfg: SSHConfig) -> SSHConfig:
    """Strictly validate an `SSHConfig` instance before executing any SSH subprocess."""
    parsed = parse_ssh_config(cfg, require_host=True)
    assert parsed is not None
    return parsed


def _remote_shell_path_expr(path: str) -> str:
    """Render a validated POSIX path as a safe remote `sh` expression (preserving remote `~`)."""
    if path == "~":
        return '"$HOME"'
    if path.startswith("~/"):
        return '"$HOME"/' + shlex.quote(path[2:])
    return shlex.quote(path)


def build_remote_shell_command(
    inner_cmd: Sequence[str],
    ssh_cfg: SSHConfig,
    *,
    profile_dir: str = "",
    adapter: str = "",
    extra_env: Optional[Mapping[str, str]] = None,
) -> str:
    """Construct a POSIX `sh`-safe remote command string with strict `shlex.quote` escaping."""
    cfg = validate_ssh_config(ssh_cfg)
    if not inner_cmd:
        raise ValueError("Remote SSH command cannot be empty")
    if any("\x00" in str(arg) for arg in inner_cmd):
        raise ValueError("Remote command contains NUL byte")

    parts: List[str] = []
    if profile_dir:
        rprof = validate_remote_posix_path(
            profile_dir, field_name="profile_dir", allow_empty=False, allow_tilde=True
        )
        prof_expr = _remote_shell_path_expr(rprof)
        parts.append(f"export HOME={prof_expr}")
        ad = adapter.strip().lower()
        if ad == "codex":
            parts.append('export CODEX_HOME="$HOME"')
        elif ad == "claude":
            parts.append('export CLAUDE_CONFIG_DIR="$HOME/.claude"')
        elif ad == "agy":
            parts.append(
                'export XDG_CONFIG_HOME="$HOME/.config" '
                'XDG_DATA_HOME="$HOME/.local/share" '
                'XDG_CACHE_HOME="$HOME/.cache"'
            )

    parts.append(f"export PWD={shlex.quote(cfg.remote_workspace)}")
    if cfg.remote_arsenal:
        ars_q = shlex.quote(cfg.remote_arsenal)
        parts.append(f"export EVO_ARSENAL={ars_q}")
        parts.append('export PATH="$EVO_ARSENAL/bin:$PATH"')
        parts.append('export PYTHONPATH="$EVO_ARSENAL/lib${PYTHONPATH:+:$PYTHONPATH}"')

    if extra_env:
        for k in sorted(extra_env):
            if k in ("HOME", "PWD", "PATH", "PYTHONPATH", "EVO_ARSENAL", "CODEX_HOME", "CLAUDE_CONFIG_DIR"):
                continue
            if not _ENV_KEY_RE.match(k):
                raise ValueError(f"Invalid environment variable name for SSH backend: {k!r}")
            v = str(extra_env[k])
            if "\x00" in v:
                raise ValueError(f"NUL byte in SSH environment variable {k!r}")
            parts.append(f"export {k}={shlex.quote(v)}")

    quoted_cmd = " ".join(shlex.quote(str(tok)) for tok in inner_cmd)
    parts.append(f"cd {shlex.quote(cfg.remote_workspace)}")
    parts.append(f"exec {quoted_cmd}")
    return " && ".join(parts)


def build_ssh_argv(
    ssh_cfg: SSHConfig,
    remote_shell_cmd: str,
    *,
    uses_stdin: bool = False,
    ssh_binary: Optional[str] = None,
) -> List[str]:
    """Build hardened OpenSSH `argv` without local shell interpretation."""
    cfg = validate_ssh_config(ssh_cfg)
    if not remote_shell_cmd or "\x00" in remote_shell_cmd:
        raise ValueError("Invalid remote SSH command")
    eff_bin = validate_ssh_binary(ssh_binary) if ssh_binary else cfg.ssh_binary

    argv: List[str] = [
        eff_bin,
        "-T",
        "-o", "BatchMode=yes",
        "-o", f"StrictHostKeyChecking={cfg.strict_host_key_checking}",
        "-o", f"ConnectTimeout={cfg.connect_timeout_sec}",
        "-o", "ServerAliveInterval=30",
        "-o", "ServerAliveCountMax=6",
        "-p", str(cfg.port),
    ]
    if not uses_stdin:
        argv.append("-n")
    if cfg.key_path:
        expanded_key = str(pathlib.Path(cfg.key_path).expanduser())
        argv.extend(["-i", expanded_key, "-o", "IdentitiesOnly=yes"])

    dest = f"{cfg.user}@{cfg.host}" if cfg.user else cfg.host
    argv.extend(["--", dest, remote_shell_cmd])
    return argv


def build_ssh_command(
    ssh_cfg: SSHConfig,
    inner_cmd: Sequence[str],
    *,
    adapter: str = "",
    profile_dir: str = "",
    extra_env: Optional[Mapping[str, str]] = None,
    uses_stdin: bool = False,
    ssh_binary: Optional[str] = None,
) -> List[str]:
    """Build a hardened, quoting-safe OpenSSH argv executing `inner_cmd` on the remote VM."""
    remote_shell = build_remote_shell_command(
        inner_cmd,
        ssh_cfg,
        profile_dir=profile_dir,
        adapter=adapter,
        extra_env=extra_env,
    )
    return build_ssh_argv(
        ssh_cfg,
        remote_shell,
        uses_stdin=uses_stdin,
        ssh_binary=ssh_binary,
    )


def probe_ssh_connection(
    ssh_cfg: SSHConfig,
    *,
    ssh_binary: Optional[str] = None,
    timeout_sec: int = 10,
) -> Dict[str, Any]:
    """Non-interactive SSH reachability and remote workspace probe for `foundry doctor`."""
    cfg = validate_ssh_config(ssh_cfg)
    eff_bin = validate_ssh_binary(ssh_binary) if ssh_binary else cfg.ssh_binary
    probe_cmd = f"test -d {shlex.quote(cfg.remote_workspace)} && echo WORKSPACE_OK || echo WORKSPACE_MISSING"
    argv = build_ssh_argv(cfg, probe_cmd, uses_stdin=False, ssh_binary=eff_bin)
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_sec)
        if r.returncode == 0:
            ws_ok = "WORKSPACE_OK" in (r.stdout or "")
            return {"reachable": True, "workspace_exists": ws_ok, "error": ""}
        err = ((r.stderr or r.stdout or "").strip().splitlines() or [f"ssh exit {r.returncode}"])[0][:160]
        return {"reachable": False, "workspace_exists": False, "error": err}
    except subprocess.TimeoutExpired:
        return {"reachable": False, "workspace_exists": False, "error": f"ssh probe timeout>{timeout_sec}s"}
    except OSError as exc:
        return {"reachable": False, "workspace_exists": False, "error": str(exc)[:160]}


def describe_ssh_isolation(
    ssh_cfg: Optional[Union[SSHConfig, Mapping[str, Any]]] = None,
    *,
    read_only: bool = False,
) -> Dict[str, Any]:
    """Honest isolation boundary telemetry for `backend = "ssh"`."""
    try:
        cfg = parse_ssh_config(ssh_cfg, require_host=False)
    except ValueError:
        cfg = None
    host_label = f"{cfg.user}@{cfg.host}:{cfg.port}" if cfg else "unconfigured"
    return {
        "backend": "ssh",
        "network": "remote-vm",
        "oauth_mount": "remote-profile",
        "arsenal_mount": "remote-shared",
        "filesystem": "remote-vm",
        "workspace_mount": "ro" if read_only else "rw",
        "remote_host": cfg.host if cfg else "",
        "remote_port": cfg.port if cfg else 22,
        "remote_workspace": cfg.remote_workspace if cfg else "",
        "remote_arsenal": cfg.remote_arsenal if cfg else "",
        "strict_host_key_checking": cfg.strict_host_key_checking if cfg else "",
        "note": (
            f"SSH backend executes Zone 1 turns on remote VM/VPS ({host_label}); "
            "filesystem and network isolation depend on the remote guest OS and host-side L3 firewall."
        ),
    }


def probe_ssh_readiness(
    ssh_cfg: Optional[Union[SSHConfig, Mapping[str, Any]]] = None,
    *,
    which_fn: Callable[[str], Optional[str]] = shutil.which,
) -> Dict[str, Any]:
    """Inspect local OpenSSH client availability and optional `[ssh]` config validity."""
    ssh_bin_name = "ssh"
    cfg_valid = True
    cfg_error = ""
    key_exists: Optional[bool] = None
    parsed: Optional[SSHConfig] = None

    if ssh_cfg is not None:
        try:
            parsed = parse_ssh_config(ssh_cfg, require_host=False)
            if parsed is not None:
                ssh_bin_name = parsed.ssh_binary
                if parsed.key_path:
                    key_exists = pathlib.Path(parsed.key_path).expanduser().is_file()
        except ValueError as exc:
            cfg_valid = False
            cfg_error = str(exc)

    ssh_path = which_fn(ssh_bin_name)
    return {
        "ssh_installed": bool(ssh_path),
        "ssh_path": ssh_path or "",
        "ssh_config_valid": cfg_valid,
        "ssh_config_error": cfg_error,
        "ssh_host": parsed.host if parsed else "",
        "ssh_port": parsed.port if parsed else 22,
        "ssh_key_exists": key_exists,
    }


def render_ssh_toml_block(ssh_cfg: Optional[SSHConfig] = None) -> List[str]:
    """Render an example `[ssh]` TOML section using RFC 5737 documentation addresses only."""
    cfg = ssh_cfg or SSHConfig(
        host="198.51.100.20",
        user="foundry",
        port=22,
        key_path="~/.ssh/darkbox_foundry_ed25519",
        remote_workspace="/workspace",
        remote_arsenal="/opt/evo-arsenal",
        strict_host_key_checking="accept-new",
    )
    return [
        '# Optional Remote VM/VPS Zone 1 Backend (used when backend = "ssh")',
        "# Works with any Linux KVM VM, Proxmox, Hyper-V VM, or cloud VPS (RFC 5737 placeholder IP below).",
        "[ssh]",
        f'host = "{cfg.host}"',
        f'user = "{cfg.user}"',
        f"port = {cfg.port}",
        f'key_path = "{cfg.key_path or "~/.ssh/darkbox_foundry_ed25519"}"',
        f'remote_workspace = "{cfg.remote_workspace}"',
        f'remote_arsenal = "{cfg.remote_arsenal}"',
        f'strict_host_key_checking = "{cfg.strict_host_key_checking}"  # "yes", "accept-new", or "no"',
    ]

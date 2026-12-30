"""Pluggable Environment Config, Custom Tool Probing & Capability Discovery.

Supports the 3-layer DarkBox Foundry environment model:
  1. `[environment]` in `foundry.toml`:
     - `gpu = true|false` (injects `--gpus all` in Docker Zone 1 mode)
     - `extra_devices = ["/dev/video0", ...]` (Docker Zone 1 only)
     - `extra_mounts = ["host_path:container_path:ro", ...]`
     - `extra_ports = ["8080:8080", ...]`
     - `extra_hosts = ["host.docker.internal:host-gateway", ...]`
     - `extra_env = { KEY = "VAL" }`
     - `extra_skill_dirs = ["./custom-skills", ...]`
  2. `[[tools]]` declarative entries (`name`, `kind`, `endpoint`, `check_cmd`, `description`, `usage_hint`):
     - Probed via `check_cmd` (or HTTP endpoint / `$PATH` fallback) -> `"online"` | `"offline"`
  3. Automatic local toolchain & `$EVO_ARSENAL` discovery:
     - Generates `/workspace/CAPABILITY_MAP.md`
     - Produces a concise summary for Zone 1 agent prompts
     - Supplies live `capabilities` JSON for the Live Web HUD (`/api/live`)
"""
from __future__ import annotations

import concurrent.futures
import dataclasses
import datetime as dt
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

SENSITIVE_ENV_RE = re.compile(r"(?:KEY|TOKEN|SECRET|PASS|PWD|AUTH|CREDENTIAL|PRIVATE)", re.IGNORECASE)

TOOLCHAIN_PROBES: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("python3", ("--version",)),
    ("node", ("--version",)),
    ("npm", ("--version",)),
    ("rustc", ("--version",)),
    ("cargo", ("--version",)),
    ("anchor", ("--version",)),
    ("solana", ("--version",)),
    ("go", ("version",)),
    ("gcc", ("--version",)),
    ("clang", ("--version",)),
    ("cmake", ("--version",)),
    ("make", ("--version",)),
    ("docker", ("--version",)),
    ("git", ("--version",)),
    ("playwright", ("--version",)),
    ("ffmpeg", ("-version",)),
    ("adb", ("version",)),
    ("nvidia-smi", ("--query-gpu=name,memory.total", "--format=csv,noheader")),
    ("rg", ("--version",)),
)


@dataclasses.dataclass
class EnvironmentConfig:
    gpu: bool = False
    extra_mounts: List[str] = dataclasses.field(default_factory=list)
    extra_ports: List[str] = dataclasses.field(default_factory=list)
    extra_hosts: List[str] = dataclasses.field(default_factory=list)
    extra_env: Dict[str, str] = dataclasses.field(default_factory=dict)
    extra_skill_dirs: List[str] = dataclasses.field(default_factory=list)
    extra_devices: List[str] = dataclasses.field(default_factory=list)

    def has_overrides(self) -> bool:
        return bool(
            self.gpu
            or self.extra_devices
            or self.extra_mounts
            or self.extra_ports
            or self.extra_hosts
            or self.extra_env
            or self.extra_skill_dirs
        )

    def safe_env_preview(self) -> Dict[str, str]:
        out: Dict[str, str] = {}
        for k, v in sorted(self.extra_env.items()):
            out[k] = "<redacted>" if SENSITIVE_ENV_RE.search(k) else str(v)
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gpu": bool(self.gpu),
            "extra_devices": list(self.extra_devices),
            "extra_mounts": list(self.extra_mounts),
            "extra_ports": list(self.extra_ports),
            "extra_hosts": list(self.extra_hosts),
            "extra_env_keys": sorted(self.extra_env.keys()),
            "extra_env_preview": self.safe_env_preview(),
            "extra_skill_dirs": list(self.extra_skill_dirs),
        }


@dataclasses.dataclass
class ToolSpec:
    name: str
    kind: str = "cli"
    endpoint: str = ""
    check_cmd: str = ""
    description: str = ""
    usage_hint: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "endpoint": self.endpoint,
            "check_cmd": self.check_cmd,
            "description": self.description,
            "usage_hint": self.usage_hint,
        }


def _clean_str_list(raw: Any) -> List[str]:
    if not raw:
        return []
    if isinstance(raw, (str, pathlib.Path)):
        s = str(raw).strip()
        return [s] if s else []
    out: List[str] = []
    for item in raw:
        s = str(item or "").strip()
        if s:
            out.append(s)
    return out


def parse_environment_config(cfg: Optional[Any]) -> EnvironmentConfig:
    """Parse `[environment]` from a full TOML config dict, sub-dict, or EnvironmentConfig."""
    if cfg is None:
        return EnvironmentConfig()
    if isinstance(cfg, EnvironmentConfig):
        return cfg
    if not isinstance(cfg, Mapping):
        raise TypeError(f"Expected mapping or EnvironmentConfig, got {type(cfg).__name__}")
    raw = cfg.get("environment") if "environment" in cfg and isinstance(cfg.get("environment"), Mapping) else cfg
    if not isinstance(raw, Mapping):
        return EnvironmentConfig()
    raw_env = raw.get("extra_env") or {}
    extra_env: Dict[str, str] = {}
    if isinstance(raw_env, Mapping):
        for k, v in raw_env.items():
            ks = str(k or "").strip()
            if ks:
                extra_env[ks] = str(v)
    return EnvironmentConfig(
        gpu=bool(raw.get("gpu", False)),
        extra_devices=_clean_str_list(raw.get("extra_devices")),
        extra_mounts=_clean_str_list(raw.get("extra_mounts")),
        extra_ports=_clean_str_list(raw.get("extra_ports")),
        extra_hosts=_clean_str_list(raw.get("extra_hosts")),
        extra_env=extra_env,
        extra_skill_dirs=_clean_str_list(raw.get("extra_skill_dirs")),
    )


def parse_tool_specs(cfg: Optional[Any]) -> List[ToolSpec]:
    """Parse `[[tools]]` from a full TOML config dict or a sequence of ToolSpec/dicts."""
    if not cfg:
        return []
    raw_items: Any = cfg.get("tools") if isinstance(cfg, Mapping) else cfg
    if not raw_items:
        return []
    specs: List[ToolSpec] = []
    for item in raw_items:
        if isinstance(item, ToolSpec):
            if item.name.strip():
                specs.append(item)
            continue
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        specs.append(
            ToolSpec(
                name=name,
                kind=str(item.get("kind") or "cli").strip() or "cli",
                endpoint=str(item.get("endpoint") or "").strip(),
                check_cmd=str(item.get("check_cmd") or "").strip(),
                description=str(item.get("description") or "").strip(),
                usage_hint=str(item.get("usage_hint") or "").strip(),
            )
        )
    return specs


def resolve_extra_skill_dirs(
    env_config: Optional[EnvironmentConfig],
    *,
    base_dir: Optional[pathlib.Path] = None,
) -> List[pathlib.Path]:
    """Resolve `environment.extra_skill_dirs` entries into normalized filesystem paths."""
    if env_config is None:
        return []
    out: List[pathlib.Path] = []
    for raw in env_config.extra_skill_dirs:
        p = pathlib.Path(raw).expanduser()
        if not p.is_absolute() and base_dir is not None:
            p = (base_dir / p).resolve()
        else:
            p = p.resolve()
        if p not in out:
            out.append(p)
    return out


def normalize_mount_spec(mount: str, *, base_dir: Optional[pathlib.Path] = None) -> str:
    """Normalize `host_path:container_path[:opts]` expanding `~` and relative host paths."""
    text = str(mount or "").strip()
    if not text or ":" not in text:
        return text
    # Preserve Windows drive letter prefix if ever passed (e.g. C:\path:/dst:ro)
    if len(text) >= 3 and text[1] == ":" and text[2] in ("\\", "/"):
        drive = text[:2]
        rest = text[2:]
        parts = rest.split(":", 2)
        host_raw = drive + parts[0]
        tail = parts[1:]
    else:
        parts = text.split(":", 2)
        host_raw = parts[0]
        tail = parts[1:]

    if host_raw.startswith("~"):
        host_norm = str(pathlib.Path(host_raw).expanduser().resolve())
    elif host_raw.startswith(("./", "../")) or host_raw in (".", ".."):
        anchor = base_dir.resolve() if base_dir is not None else pathlib.Path.cwd()
        host_norm = str((anchor / host_raw).resolve())
    elif host_raw.startswith("/"):
        host_norm = host_raw
    else:
        # Named Docker volume (e.g. cargo-cache:/usr/local/cargo)
        host_norm = host_raw
    return ":".join([host_norm, *tail])


def merge_pack_config(base_cfg: Mapping[str, Any], pack_cfg: Mapping[str, Any]) -> Dict[str, Any]:
    """Merge an environment pack TOML dict into a base config dict (base values win on conflicts)."""
    merged: Dict[str, Any] = {k: v for k, v in base_cfg.items()}

    pack_env = parse_environment_config(pack_cfg)
    base_env = parse_environment_config(base_cfg)

    def _dedup(items: Iterable[str]) -> List[str]:
        seen: set[str] = set()
        res: List[str] = []
        for it in items:
            if it not in seen:
                seen.add(it)
                res.append(it)
        return res

    combined_env: Dict[str, str] = dict(pack_env.extra_env)
    combined_env.update(base_env.extra_env)

    merged["environment"] = {
        "gpu": bool(pack_env.gpu or base_env.gpu),
        "extra_devices": _dedup([*pack_env.extra_devices, *base_env.extra_devices]),
        "extra_mounts": _dedup([*pack_env.extra_mounts, *base_env.extra_mounts]),
        "extra_ports": _dedup([*pack_env.extra_ports, *base_env.extra_ports]),
        "extra_hosts": _dedup([*pack_env.extra_hosts, *base_env.extra_hosts]),
        "extra_env": combined_env,
        "extra_skill_dirs": _dedup([*pack_env.extra_skill_dirs, *base_env.extra_skill_dirs]),
    }

    existing_tools = parse_tool_specs(base_cfg)
    pack_tools = parse_tool_specs(pack_cfg)
    seen_names = {t.name.lower() for t in existing_tools}
    combined_tools = [t.to_dict() for t in existing_tools]
    for t in pack_tools:
        if t.name.lower() not in seen_names:
            combined_tools.append(t.to_dict())
            seen_names.add(t.name.lower())
    merged["tools"] = combined_tools
    return merged


def load_pack_file(pack_path: pathlib.Path) -> Dict[str, Any]:
    """Load a TOML environment pack file using stdlib tomllib."""
    if tomllib is None:
        raise RuntimeError("Python 3.11+ (stdlib tomllib) is required to parse pack files.")
    with pack_path.open("rb") as fh:
        return tomllib.load(fh)


def list_available_packs(packs_dir: pathlib.Path) -> List[Dict[str, Any]]:
    """Return metadata for all `.toml` environment packs in `packs_dir`."""
    packs: List[Dict[str, Any]] = []
    if not packs_dir.is_dir():
        return packs
    for fp in sorted(packs_dir.glob("*.toml")):
        try:
            raw = load_pack_file(fp)
            meta = raw.get("pack") if isinstance(raw.get("pack"), Mapping) else {}
            env = parse_environment_config(raw)
            tools = parse_tool_specs(raw)
            packs.append({
                "id": fp.stem,
                "path": str(fp),
                "name": str(meta.get("name") or fp.stem),
                "description": str(meta.get("description") or ""),
                "gpu": env.gpu,
                "tools_count": len(tools),
                "tools": [t.name for t in tools],
            })
        except Exception:
            continue
    return packs


def _first_line(text: str, limit: int = 160) -> str:
    for line in (text or "").splitlines():
        s = line.strip()
        if s:
            return s[:limit]
    return ""


def probe_tool(
    spec: ToolSpec,
    *,
    cwd: Optional[pathlib.Path] = None,
    env: Optional[Dict[str, str]] = None,
    timeout_sec: float = 5.0,
    which_fn: Callable[[str], Optional[str]] = shutil.which,
) -> Dict[str, Any]:
    """Probe a single declared `[[tools]]` entry and return `online`/`offline` telemetry."""
    t0 = time.monotonic()
    status = "offline"
    detail = ""

    if spec.check_cmd:
        try:
            # Simple version/device probes, including API-approved checks, need no shell.
            # Use the current interpreter on Windows where "python3" may be a Store alias.
            cmd = spec.check_cmd.strip()
            argv = None
            python_check = re.fullmatch(r'python3 -c "([^"]+)"', cmd)
            if re.fullmatch(r"[A-Za-z0-9_+-]+ +(?:--version|-version|-V|devices|version)", cmd):
                argv = cmd.split()
                if argv[0] in ("python3", "python"):
                    argv[0] = sys.executable
            elif cmd in {
                "nvidia-smi --query-gpu=name,memory.total --format=csv,noheader",
                "python3 -I --version",
                "python -I --version",
            }:
                argv = cmd.split()
                if argv[0] in ("python3", "python"):
                    argv[0] = sys.executable
            elif python_check:
                argv = [sys.executable, "-c", python_check[1]]
            # Other compound commands are for trusted local TOML only.
            proc = subprocess.run(
                argv or cmd,
                shell=argv is None,
                cwd=str(cwd) if (cwd and cwd.is_dir()) else None,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout_sec,
            )
            if proc.returncode == 0:
                status = "online"
                detail = _first_line(proc.stdout) or _first_line(proc.stderr) or "ok"
            else:
                status = "offline"
                detail = _first_line(proc.stderr) or _first_line(proc.stdout) or f"exit {proc.returncode}"
        except subprocess.TimeoutExpired:
            status = "offline"
            detail = f"timeout>{timeout_sec}s"
        except OSError as exc:
            status = "offline"
            detail = str(exc)[:160]
    elif spec.endpoint.startswith(("http://", "https://")):
        try:
            req = urllib.request.Request(spec.endpoint, method="GET")
            with urllib.request.urlopen(req, timeout=min(timeout_sec, 3.0)) as resp:
                code = int(getattr(resp, "status", 200))
                status = "online" if 200 <= code < 400 else "offline"
                detail = f"HTTP {code}"
        except urllib.error.HTTPError as exc:
            status = "offline"
            detail = f"HTTP {exc.code}"
        except Exception as exc:
            status = "offline"
            detail = str(exc)[:160]
    else:
        found = which_fn(spec.name)
        if found:
            status = "online"
            detail = found
        else:
            status = "offline"
            detail = f"{spec.name} not found in PATH"

    elapsed_ms = round((time.monotonic() - t0) * 1000.0, 1)
    return {
        **spec.to_dict(),
        "status": status,
        "detail": detail,
        "latency_ms": elapsed_ms,
    }


def _probe_toolchain_one(
    name: str,
    version_args: Tuple[str, ...],
    *,
    which_fn: Callable[[str], Optional[str]] = shutil.which,
    probe_versions: bool = True,
    timeout_sec: float = 3.0,
) -> Optional[Dict[str, Any]]:
    path = which_fn(name)
    if not path:
        return None
    version = ""
    if probe_versions:
        try:
            proc = subprocess.run(
                [path, *version_args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=timeout_sec,
            )
            if proc.returncode == 0:
                version = _first_line(proc.stdout) or _first_line(proc.stderr)
            else:
                version = _first_line(proc.stderr) or _first_line(proc.stdout)
        except Exception:
            version = ""
    return {
        "name": name,
        "path": path,
        "version": version[:100],
        "status": "online",
    }


def discover_toolchains(
    *,
    which_fn: Callable[[str], Optional[str]] = shutil.which,
    probe_versions: bool = True,
    timeout_sec: float = 3.0,
) -> List[Dict[str, Any]]:
    """Discover installed build toolchains and runtime binaries in parallel."""
    found: List[Dict[str, Any]] = []
    if not probe_versions:
        for name, args in TOOLCHAIN_PROBES:
            item = _probe_toolchain_one(name, args, which_fn=which_fn, probe_versions=False)
            if item is not None:
                found.append(item)
        return found

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(TOOLCHAIN_PROBES))) as ex:
        futs = [
            ex.submit(_probe_toolchain_one, name, args, which_fn=which_fn, probe_versions=True, timeout_sec=timeout_sec)
            for name, args in TOOLCHAIN_PROBES
        ]
        for fut in futs:
            item = fut.result()
            if item is not None:
                found.append(item)
    return found


def inspect_arsenal_readonly(arsenal_dir: Optional[pathlib.Path]) -> Dict[str, Any]:
    """Read-only inspection of Persistent Shared Arsenal (`$EVO_ARSENAL`)."""
    if arsenal_dir is None:
        return {"arsenal_dir": "", "bin": [], "lib": [], "skills": []}
    bins = sorted(p.name for p in (arsenal_dir / "bin").iterdir() if p.is_file()) if (arsenal_dir / "bin").is_dir() else []
    libs = sorted(p.name for p in (arsenal_dir / "lib").iterdir() if not p.name.startswith("__")) if (arsenal_dir / "lib").is_dir() else []
    skills = (
        sorted(p.name for p in (arsenal_dir / "skills").iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
        if (arsenal_dir / "skills").is_dir()
        else []
    )
    return {
        "arsenal_dir": str(arsenal_dir),
        "bin": bins,
        "lib": libs,
        "skills": skills,
    }


def discover_capabilities(
    *,
    workspace_dir: Optional[pathlib.Path] = None,
    arsenal_dir: Optional[pathlib.Path] = None,
    env_config: Optional[EnvironmentConfig] = None,
    tools: Sequence[ToolSpec] = (),
    which_fn: Callable[[str], Optional[str]] = shutil.which,
    probe_versions: bool = True,
    probe_tools: bool = True,
    tool_timeout_sec: float = 5.0,
) -> Dict[str, Any]:
    """Probe declared `[[tools]]`, discover local toolchains & `$EVO_ARSENAL`, and return structured capabilities."""
    eff_env = parse_environment_config(env_config)
    tool_specs = parse_tool_specs(tools)

    probe_env = dict(os.environ)
    if arsenal_dir is not None:
        probe_env["EVO_ARSENAL"] = str(arsenal_dir.resolve())
        probe_env["PATH"] = f"{arsenal_dir.resolve() / 'bin'}{os.pathsep}{probe_env.get('PATH', '')}"
    for k, v in eff_env.extra_env.items():
        if k != "HOME":
            probe_env[k] = v

    probed_tools: List[Dict[str, Any]] = []
    if tool_specs:
        if probe_tools:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(tool_specs))) as ex:
                futs = [
                    ex.submit(
                        probe_tool,
                        spec,
                        cwd=workspace_dir,
                        env=probe_env,
                        timeout_sec=tool_timeout_sec,
                        which_fn=which_fn,
                    )
                    for spec in tool_specs
                ]
                probed_tools = [f.result() for f in futs]
        else:
            probed_tools = [
                {
                    **spec.to_dict(),
                    "status": "offline",
                    "detail": "unprobed",
                    "latency_ms": 0.0,
                }
                for spec in tool_specs
            ]

    toolchains = discover_toolchains(which_fn=which_fn, probe_versions=probe_versions)
    arsenal_info = inspect_arsenal_readonly(arsenal_dir)
    online_count = sum(1 for t in probed_tools if t.get("status") == "online")

    return {
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "environment": eff_env.to_dict(),
        "tools": probed_tools,
        "tools_online": online_count,
        "tools_total": len(probed_tools),
        "toolchains": toolchains,
        "toolchains_count": len(toolchains),
        "arsenal": arsenal_info,
        "capability_map_path": str(workspace_dir / "CAPABILITY_MAP.md") if workspace_dir is not None else "",
    }


def _md_cell(text: str) -> str:
    return " ".join(str(text or "-").splitlines()).replace("|", "\\|").strip() or "-"


def render_capability_map_markdown(capabilities: Mapping[str, Any]) -> str:
    """Render structured capabilities into a clean `/workspace/CAPABILITY_MAP.md` document."""
    generated_at = str(capabilities.get("generated_at") or dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    env_info = capabilities.get("environment") or {}
    tools = list(capabilities.get("tools") or [])
    toolchains = list(capabilities.get("toolchains") or [])
    arsenal = capabilities.get("arsenal") or {}

    online = sum(1 for t in tools if t.get("status") == "online")
    lines = [
        "# Capability Map (`CAPABILITY_MAP.md`)",
        f"- Generated: `{generated_at}`",
        f"- Declared Tools: `{online}/{len(tools)} online` | Detected Toolchains: `{len(toolchains)}` | GPU Passthrough: `{'enabled' if env_info.get('gpu') else 'disabled'}`",
        "- **Count scopes:** `online` is only declared `[[tools]]` probes. Toolchain count is host `$PATH` compilers. Arsenal `bin/` is files in `$EVO_ARSENAL/bin`. These three numbers are separate.",
        "",
        "## 1. Declared Custom Tools (`[[tools]]`)",
    ]

    if tools:
        lines.extend([
            "| Tool | Kind | Status | Endpoint | Description | Usage hint | Probe Detail |",
            "|---|---|---|---|---|---|---|",
        ])
        for t in tools:
            st = "ONLINE" if t.get("status") == "online" else "OFFLINE"
            lines.append(
                f"| `{_md_cell(t.get('name', ''))}` "
                f"| `{_md_cell(t.get('kind', 'cli'))}` "
                f"| **{st}** "
                f"| `{_md_cell(t.get('endpoint', '-'))}` "
                f"| {_md_cell(t.get('description', '-'))} "
                f"| {_md_cell(t.get('usage_hint', '-'))} "
                f"| {_md_cell(t.get('detail', '-'))} |"
            )
    else:
        lines.append("_No custom `[[tools]]` declared in `foundry.toml`. Add `[[tools]]` entries or merge a pack from `packs/`._")

    lines.extend([
        "",
        "## 2. Environment Profile (`[environment]`)",
        f"- **GPU (`--gpus all`):** `{bool(env_info.get('gpu'))}`",
        f"- **Extra Devices:** `{', '.join(env_info.get('extra_devices') or []) or 'none'}`",
        f"- **Extra Mounts:** `{', '.join(env_info.get('extra_mounts') or []) or 'none'}`",
        f"- **Extra Ports:** `{', '.join(env_info.get('extra_ports') or []) or 'none'}`",
        f"- **Extra Hosts:** `{', '.join(env_info.get('extra_hosts') or []) or 'none'}`",
        f"- **Extra Skill Dirs:** `{', '.join(env_info.get('extra_skill_dirs') or []) or 'none'}`",
    ])
    env_preview = env_info.get("extra_env_preview") or {}
    if env_preview:
        kv = ", ".join(f"`{k}={v}`" for k, v in env_preview.items())
        lines.append(f"- **Extra Env:** {kv}")
    else:
        lines.append("- **Extra Env:** `none`")

    lines.extend([
        "",
        "## 3. Detected Build Toolchains",
    ])
    if toolchains:
        lines.extend([
            "| Toolchain | Version | Path |",
            "|---|---|---|",
        ])
        for tc in toolchains:
            lines.append(
                f"| `{_md_cell(tc.get('name', ''))}` "
                f"| {_md_cell(tc.get('version', '-'))} "
                f"| `{_md_cell(tc.get('path', '-'))}` |"
            )
    else:
        lines.append("_No standard build toolchains detected in `$PATH`._")

    lines.extend([
        "",
        "## 4. Persistent Shared Arsenal (`$EVO_ARSENAL`)",
        f"- **Directory:** `{arsenal.get('arsenal_dir') or 'not configured'}`",
        f"- **bin/:** `{', '.join(arsenal.get('bin') or []) or 'empty'}`",
        f"- **lib/:** `{', '.join(arsenal.get('lib') or []) or 'empty'}`",
        f"- **skills/:** `{', '.join(arsenal.get('skills') or []) or 'empty'}`",
        "",
    ])
    return "\n".join(lines)


def write_capability_map(workspace_dir: pathlib.Path, capabilities: Mapping[str, Any]) -> pathlib.Path:
    """Write `CAPABILITY_MAP.md` into `workspace_dir` and return its path."""
    workspace_dir.mkdir(parents=True, exist_ok=True)
    out_path = workspace_dir / "CAPABILITY_MAP.md"
    out_path.write_text(render_capability_map_markdown(capabilities), encoding="utf-8")
    return out_path


def render_capability_prompt_summary(capabilities: Mapping[str, Any], *, max_chars: int = 1600) -> str:
    """Render a compact capability summary suitable for injecting into Zone 1 agent prompts."""
    env_info = capabilities.get("environment") or {}
    tools = list(capabilities.get("tools") or [])
    toolchains = list(capabilities.get("toolchains") or [])
    arsenal = capabilities.get("arsenal") or {}

    lines = ["AVAILABLE ENVIRONMENT & CAPABILITIES (full details in `CAPABILITY_MAP.md`):"]

    env_flags: List[str] = []
    if env_info.get("gpu"):
        env_flags.append("GPU=--gpus all")
    if env_info.get("extra_devices"):
        env_flags.append(f"devices={','.join(env_info['extra_devices'][:4])}")
    if env_info.get("extra_mounts"):
        env_flags.append(f"mounts={len(env_info['extra_mounts'])}")
    if env_info.get("extra_ports"):
        env_flags.append(f"ports={','.join(env_info['extra_ports'][:4])}")
    if env_info.get("extra_hosts"):
        env_flags.append(f"hosts={len(env_info['extra_hosts'])}")
    if env_info.get("extra_env_keys"):
        env_flags.append(f"env_keys={','.join(env_info['extra_env_keys'][:6])}")
    if env_flags:
        lines.append("- Environment: " + " | ".join(env_flags))

    if tools:
        lines.append("- Declared Tools:")
        for t in tools[:10]:
            st = "ONLINE" if t.get("status") == "online" else "OFFLINE"
            ep = f" ({t['endpoint']})" if t.get("endpoint") else ""
            desc = f" — {t['description']}" if t.get("description") else ""
            hint = " ".join(str(t.get("usage_hint") or "").split())
            usage = f" | Usage: {hint}" if hint else ""
            lines.append(f"  * [{st}] {t.get('name')} [{t.get('kind', 'cli')}]{ep}{usage}{desc}")
    else:
        lines.append("- Declared Tools: none configured")

    if toolchains:
        tc_names = ", ".join(str(tc.get("name")) for tc in toolchains[:14])
        lines.append(f"- Toolchains in PATH: {tc_names}")

    ars_bins = arsenal.get("bin") or []
    ars_skills = arsenal.get("skills") or []
    if ars_bins or ars_skills:
        lines.append(
            f"- Shared Arsenal: bin=[{', '.join(ars_bins[:6])}] skills=[{', '.join(ars_skills[:6])}]"
        )

    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[: max_chars - 32].rstrip() + "\n... (see CAPABILITY_MAP.md)"
    return text

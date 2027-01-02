"""Environment diagnostics, OAuth session discovery & auto-config generator (`foundry doctor`).

Core product principle (v0.4.7):
  - DarkBox Foundry is a multi-agent Dual-Zone orchestrator requiring a **minimum
    of `>= 2` CLI slots** for real peer collaboration and independent adversarial
    judging (e.g., `2x agy`, `agy + codex`, `claude + codex`, `codex + grok`).
  - Users without AI credentials yet can run `foundry demo` for an instant
    zero-AI Live Web HUD preview.
  - Detects existing OAuth login sessions in `$HOME` (as well as isolated
    `~/.darkbox-profiles/*` slots) so users already logged into `codex`, `claude`,
    `grok`, `agy`, or `opencode` do NOT hit "Not logged in" against an empty
    profile directory.
  - Verifies Docker daemon health and whether the local Zone 1 sandbox image
    (`darkbox-foundry-sandbox:latest`) is built.
"""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from . import __version__
from .adapters import UNSAFE_ZONE2_ADAPTERS, AgentSpec
from .judge import DEFAULT_JUDGE_TIMEOUT_SEC
from .ssh_backend import SSHConfig, parse_ssh_config, probe_ssh_connection

MIN_CLI_SLOTS = 2
DEFAULT_DOCKER_IMAGE = "darkbox-foundry-sandbox:latest"
RECOMMENDED_SLOT_PAIRS: Tuple[str, ...] = (
    "2x agy",
    "agy + codex",
    "claude + codex",
    "codex + grok",
)

VENDOR_CATALOG: Tuple[Dict[str, Any], ...] = (
    {
        "adapter": "codex",
        "binary": "codex",
        "default_model": "gpt-6.3-astra",
        "focus": "code_and_vision",
        "auth_hint": ".codex/auth.json",
        "profile_auth_paths": ("auth.json", "credentials.json", ".codex/auth.json"),
        "home_auth_paths": (".codex/auth.json", ".codex/credentials.json", "auth.json"),
        "login_cmd": "codex login --device-auth",
        "install_hint": "npm install -g @openai/codex",
    },
    {
        "adapter": "claude",
        "binary": "claude",
        "default_model": "claude-opus-4-6",
        "focus": "architecture_and_code",
        "auth_hint": ".claude/.credentials.json",
        "profile_auth_paths": (
            ".claude/.credentials.json",
            ".claude/credentials.json",
            ".claude/oauth_tokens.json",
            ".claude.json",
            ".credentials.json",
        ),
        "home_auth_paths": (
            ".claude/.credentials.json",
            ".claude/credentials.json",
            ".claude/oauth_tokens.json",
            ".claude.json",
            ".config/claude/credentials.json",
        ),
        "login_cmd": "claude auth login",
        "install_hint": "npm install -g @anthropic-ai/claude-code",
    },
    {
        "adapter": "grok",
        "binary": "grok",
        "default_model": "grok-4.7",
        "focus": "redteam_and_benchmarks",
        "auth_hint": ".grok/auth.json",
        "profile_auth_paths": (
            ".grok/auth.json",
            ".grok/credentials.json",
        ),
        "home_auth_paths": (
            ".grok/auth.json",
            ".grok/credentials.json",
            ".config/grok/auth.json",
        ),
        "login_cmd": "grok login --device-auth",
        "install_hint": "Install Grok CLI from xAI CLI distribution",
    },
    {
        "adapter": "agy",
        "binary": "agy",
        "default_model": "gemini-4-neon-xhigh",
        "focus": "product_and_comms",
        "auth_hint": ".gemini/antigravity-cli/antigravity-oauth-token-unified",
        "profile_auth_paths": (
            ".gemini/antigravity-cli/antigravity-oauth-token-unified",
            ".gemini/antigravity-cli/antigravity-oauth-token",
            ".gemini/antigravity-cli/auth.json",
            ".gemini/antigravity-cli/session.json",
            ".gemini/antigravity-cli/oauth_creds.json",
            ".gemini/oauth_creds.json",
            ".gemini/google_accounts.json",
        ),
        "home_auth_paths": (
            ".gemini/antigravity-cli/antigravity-oauth-token-unified",
            ".gemini/antigravity-cli/antigravity-oauth-token",
            ".gemini/antigravity-cli/auth.json",
            ".gemini/antigravity-cli/session.json",
            ".gemini/antigravity-cli/oauth_creds.json",
            ".gemini/oauth_creds.json",
            ".gemini/google_accounts.json",
        ),
        "login_cmd": "agy login --no-browser",
        "install_hint": "Install Google Antigravity CLI (`agy`)",
    },
    {
        "adapter": "opencode",
        "binary": "opencode",
        "default_model": "opencode/deepseek-v4.1-flash-free",
        "focus": "fast_worker",
        "auth_hint": ".local/share/opencode/auth.json",
        "profile_auth_paths": (
            ".local/share/opencode/auth.json",
            ".config/opencode/auth.json",
        ),
        "home_auth_paths": (
            ".local/share/opencode/auth.json",
            ".config/opencode/auth.json",
        ),
        "login_cmd": "opencode auth login",
        "install_hint": "npm install -g opencode-ai",
    },
)


def _probe_version(binary_path: str) -> str:
    try:
        r = subprocess.run([binary_path, "--version"], capture_output=True, text=True, timeout=5)
        out = (r.stdout or r.stderr or "").strip().splitlines()
        return out[0][:80] if out else ""
    except Exception:
        return ""


def _path_indicates_auth(path: pathlib.Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _find_first_auth(base: pathlib.Path, rel_paths: Sequence[str]) -> Optional[pathlib.Path]:
    for rel in rel_paths:
        cand = base / rel
        if _path_indicates_auth(cand):
            return cand
    return None


def _detect_vendor_auth(
    item: Mapping[str, Any],
    *,
    profile_dir: pathlib.Path,
    profiles_root: pathlib.Path,
    home_dir: pathlib.Path,
    env: Mapping[str, str],
) -> Dict[str, Any]:
    """Detect OAuth login sessions in both isolated profiles and `$HOME`."""
    adapter = str(item["adapter"])
    prof_hit = _find_first_auth(profile_dir, item["profile_auth_paths"])

    home_hit: Optional[pathlib.Path] = None
    if adapter == "codex" and env.get("CODEX_HOME"):
        codex_home = pathlib.Path(env["CODEX_HOME"]).expanduser()
        home_hit = _find_first_auth(codex_home, ("auth.json", "credentials.json"))
    if home_hit is None:
        home_hit = _find_first_auth(home_dir, item["home_auth_paths"])

    # Scan for additional pre-authenticated slots under profiles_root (e.g. agy-slot-2, agy-worker-1)
    extra_slots: List[str] = []
    if profiles_root.is_dir():
        prefix = f"{adapter}-"
        for child in sorted(profiles_root.iterdir()):
            if not child.is_dir() or child.resolve() == profile_dir.resolve():
                continue
            if child.name.startswith(prefix) and _find_first_auth(child, item["profile_auth_paths"]) is not None:
                extra_slots.append(str(child))

    if prof_hit is not None:
        auth_source = "profile"
        auth_path = str(prof_hit)
        recommended_profile_dir = str(profile_dir)
    elif home_hit is not None:
        auth_source = "home"
        auth_path = str(home_hit)
        if adapter == "codex" and home_hit.parent.resolve() != home_dir.resolve():
            # The local CLI can reuse its own home. Docker gets a dedicated mount.
            recommended_profile_dir = str(home_hit.parent)
        else:
            # Reuse host `$HOME` directly in local mode so existing OAuth sessions work immediately
            recommended_profile_dir = str(home_dir)
    else:
        auth_source = "none"
        auth_path = ""
        recommended_profile_dir = str(profile_dir)

    return {
        "auth_detected": bool(prof_hit is not None or home_hit is not None or extra_slots),
        "auth_source": auth_source,
        "auth_path": auth_path,
        "home_auth_detected": bool(home_hit is not None),
        "home_auth_path": str(home_hit) if home_hit is not None else "",
        "profile_auth_detected": bool(prof_hit is not None),
        "recommended_profile_dir": recommended_profile_dir,
        "extra_auth_slots": extra_slots,
    }


def _probe_docker_status(docker_path: str, docker_image: str) -> Dict[str, Any]:
    """Check whether Docker daemon is reachable and `docker_image` is built locally."""
    daemon_ok = False
    docker_ver = ""
    image_built = False
    image_id = ""
    error = ""

    try:
        r_info = subprocess.run(
            [docker_path, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if r_info.returncode == 0:
            daemon_ok = True
            docker_ver = (r_info.stdout or "").strip().splitlines()[0][:60] if (r_info.stdout or "").strip() else ""
        else:
            error = ((r_info.stderr or r_info.stdout or "").strip().splitlines() or ["docker daemon unreachable"])[0][:140]
    except Exception as exc:
        error = str(exc)[:140]

    if daemon_ok:
        try:
            r_img = subprocess.run(
                [docker_path, "image", "inspect", docker_image, "--format", "{{.Id}}"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if r_img.returncode == 0 and (r_img.stdout or "").strip():
                image_built = True
                image_id = (r_img.stdout or "").strip().splitlines()[0][:32]
        except Exception as exc:
            error = str(exc)[:140]

    return {
        "docker_daemon_running": daemon_ok,
        "docker_version": docker_ver,
        "docker_image": docker_image,
        "docker_image_built": image_built,
        "docker_image_id": image_id,
        "docker_error": error,
    }


def seed_profiles_from_home(
    *,
    profiles_root: Optional[pathlib.Path] = None,
    home_dir: Optional[pathlib.Path] = None,
    adapters: Optional[Sequence[str]] = None,
    overwrite: bool = False,
) -> Dict[str, Any]:
    """Copy ONLY vendor OAuth config/auth files from `$HOME` into isolated profiles.

    Strictly never copies `~/.ssh`, `~/.aws`, `~/.gnupg`, or `.gitconfig`, keeping
    Docker Zone 1 profile mounts separated from host credentials while eliminating "Not logged in" errors.
    """
    home = (home_dir or pathlib.Path.home()).expanduser().resolve()
    proot = (profiles_root or (home / ".darkbox-profiles")).expanduser().resolve()
    proot.mkdir(parents=True, exist_ok=True)
    wanted = {a.strip().lower() for a in adapters} if adapters else {str(v["adapter"]) for v in VENDOR_CATALOG}

    copy_map: Dict[str, Tuple[Tuple[str, str], ...]] = {
        "codex": ((".codex/auth.json", "auth.json"), (".codex/config.toml", "config.toml")),
        "claude": ((".claude", ".claude"), (".claude.json", ".claude.json")),
        "grok": ((".grok", ".grok"),),
        "agy": ((".gemini", ".gemini"),),
        "opencode": ((".config/opencode", ".config/opencode"), (".local/share/opencode", ".local/share/opencode")),
    }

    agy_ignore = shutil.ignore_patterns(
        "brain", "conversations", "cache", "crashes", "log",
        "media_cas", "persistent_terminals", "updater",
        "*.db", "*.db-*", "*.log", "*.pb",
    )

    seeded: List[Dict[str, Any]] = []
    for ad, pairs in copy_map.items():
        if ad not in wanted:
            continue
        prof = proot / f"{ad}-main"
        copied: List[str] = []
        for src_rel, dst_rel in pairs:
            src = home / src_rel
            if not src.exists():
                continue
            dst = prof / dst_rel
            if dst.exists() and not overwrite:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(src, dst, symlinks=True, ignore=agy_ignore if ad == "agy" else None)
            else:
                shutil.copy2(src, dst)
            copied.append(dst_rel)
        if copied:
            seeded.append({"adapter": ad, "profile_dir": str(prof), "copied": copied})

    return {"ok": True, "profiles_root": str(proot), "seeded": seeded}


def validate_cli_slots(
    builders: Sequence[AgentSpec],
    judges: Sequence[AgentSpec] = (),
    *,
    judge_backend: str = "host",
    min_cli_slots: int = MIN_CLI_SLOTS,
    copilot: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Validate whether configured builders satisfy the minimum `>= 2` CLI slots architecture."""
    builder_count = len(builders)
    unique_slots = {
        (b.adapter.strip().lower(), str(pathlib.Path(b.profile_dir).expanduser().resolve()), b.id.strip())
        for b in builders
    }
    distinct_adapters = sorted({b.adapter.strip().lower() for b in builders})
    distinct_profiles = {
        (b.adapter.strip().lower(), str(pathlib.Path(b.profile_dir).expanduser().resolve()))
        for b in builders
    }
    meets_min = builder_count >= min_cli_slots
    reuses_same_profile = builder_count >= min_cli_slots and len(distinct_profiles) < min_cli_slots

    role_owners: Dict[pathlib.Path, str] = {}
    shared_role_profiles: List[str] = []

    def _check_role_paths(role_name: str, paths: Sequence[str]) -> None:
        for raw in paths:
            if not raw:
                continue
            resolved = pathlib.Path(raw).expanduser().resolve()
            for prev_path, prev_role in role_owners.items():
                if prev_role != role_name and (resolved.is_relative_to(prev_path) or prev_path.is_relative_to(resolved)):
                    pair = f"{prev_role}/{role_name}"
                    if pair not in shared_role_profiles:
                        shared_role_profiles.append(pair)
            role_owners[resolved] = role_name

    for b in builders:
        _check_role_paths("Builder", b.profile_dirs)
    for j in judges:
        _check_role_paths("Judge", j.profile_dirs)
    if copilot:
        cp_paths = copilot.get("profile_dirs") or ([copilot["profile_dir"]] if copilot.get("profile_dir") else [])
        _check_role_paths("Command Advisor", [str(p) for p in cp_paths if p])

    warnings: List[str] = []
    if not meets_min:
        warnings.append(
            f"DarkBox Foundry requires at least {min_cli_slots} CLI slots for real peer collaboration and "
            f"Dual-Zone verification (found {builder_count}). Configure >= {min_cli_slots} [[builders]] "
            f"(e.g. {', '.join(RECOMMENDED_SLOT_PAIRS)}), or run `foundry demo` for a zero-AI Live HUD preview."
        )
    elif reuses_same_profile:
        warnings.append(
            "Multiple builder slots point to the same adapter+profile_dir. Give each peer its own profile_dir "
            "or mix vendors (e.g. agy + codex, claude + codex) to avoid auth lock contention and enable true cross-vendor judging."
        )
    if shared_role_profiles:
        warnings.append(
            f"Separate profile folders are required across roles ({', '.join(shared_role_profiles)} share or nest a profile_dir). "
            "Keep Zone 1 Builders, Zone 2 Judges, and Command Advisor on distinct isolated profiles per SECURITY_MODEL.md."
        )
    unsafe_judges = [j.id for j in judges if judge_backend == "host" and j.adapter.strip().lower() in UNSAFE_ZONE2_ADAPTERS]
    if not judges:
        warnings.append("No [[judges]] configured; Zone 2 will run Layer 1 deterministic checks only.")
    elif unsafe_judges:
        warnings.append(
            f"Unsafe Zone 2 judge adapter(s) configured ({', '.join(unsafe_judges)}): "
            "opencode has no native read-only CLI mode and is refused on host Zone 2. "
            "Use codex, claude, grok, or agy for [[judges]]."
        )

    return {
        "ok": meets_min,
        "min_cli_slots": min_cli_slots,
        "builder_slots": builder_count,
        "unique_slots": len(unique_slots),
        "distinct_profiles": len(distinct_profiles),
        "distinct_adapters": distinct_adapters,
        "judge_slots": len(judges),
        "unsafe_judges": unsafe_judges,
        "role_isolation_ok": not shared_role_profiles,
        "shared_role_profiles": shared_role_profiles,
        "warnings": warnings,
    }


def run_doctor(
    *,
    profiles_root: Optional[pathlib.Path] = None,
    home_dir: Optional[pathlib.Path] = None,
    env: Optional[Mapping[str, str]] = None,
    which_fn: Callable[[str], Optional[str]] = shutil.which,
    probe_versions: bool = True,
    docker_image: str = DEFAULT_DOCKER_IMAGE,
    probe_docker_image: bool = True,
    docker_probe_fn: Optional[Callable[[str, str], Dict[str, Any]]] = None,
    judge_backend: str = "host",
    ssh_config: Optional[Union[SSHConfig, Mapping[str, Any]]] = None,
    probe_ssh: bool = False,
    ssh_probe_fn: Optional[Callable[[SSHConfig], Dict[str, Any]]] = None,
    min_cli_slots: int = MIN_CLI_SLOTS,
) -> Dict[str, Any]:
    """Inspect installed multi-vendor CLIs, `$HOME` OAuth sessions, Docker sandbox image, and `>= 2` CLI slot readiness."""
    eff_home = (home_dir or pathlib.Path.home()).expanduser().resolve()
    proot = (profiles_root or (eff_home / ".darkbox-profiles")).expanduser()
    eff_env = env if env is not None else os.environ

    vendors: List[Dict[str, Any]] = []
    ready_adapters: List[str] = []
    authenticated_adapters: List[str] = []
    detected_auth_slots = 0

    for item in VENDOR_CATALOG:
        bin_path = which_fn(item["binary"])
        prof = proot / f"{item['adapter']}-main"
        auth = _detect_vendor_auth(
            item,
            profile_dir=prof,
            profiles_root=proot,
            home_dir=eff_home,
            env=eff_env,
        )
        installed = bool(bin_path)
        vendor_slot_count = 0
        if installed and auth["auth_detected"]:
            vendor_slot_count = (1 if (auth["profile_auth_detected"] or auth["home_auth_detected"]) else 0) + len(auth["extra_auth_slots"])
            detected_auth_slots += vendor_slot_count

        info: Dict[str, Any] = {
            "adapter": item["adapter"],
            "binary": item["binary"],
            "installed": installed,
            "path": bin_path or "",
            "version": _probe_version(bin_path) if (bin_path and probe_versions) else "",
            "default_model": item["default_model"],
            "focus": item["focus"],
            "profile_dir": str(prof),
            "recommended_profile_dir": auth["recommended_profile_dir"],
            "auth_detected": auth["auth_detected"],
            "auth_source": auth["auth_source"],
            "auth_path": auth["auth_path"],
            "home_auth_detected": auth["home_auth_detected"],
            "home_auth_path": auth["home_auth_path"],
            "extra_auth_slots": auth["extra_auth_slots"],
            "ready_slots": vendor_slot_count,
            "login_cmd": item["login_cmd"],
            "install_hint": item["install_hint"],
        }
        vendors.append(info)
        if installed:
            ready_adapters.append(item["adapter"])
            if auth["auth_detected"]:
                authenticated_adapters.append(item["adapter"])

    docker_path = which_fn("docker")
    git_path = which_fn("git")
    ssh_path = which_fn("ssh")
    foundry_path = which_fn("foundry")
    cli_cmd = "foundry" if foundry_path else "python3 -m darkbox_foundry.cli"

    ssh_status: Dict[str, Any] = {
        "ssh_installed": bool(ssh_path),
        "configured": False,
        "reachable": False,
        "host": "",
        "port": 22,
        "user": "",
        "remote_workspace": "",
        "error": "",
    }
    parsed_ssh: Optional[SSHConfig] = None
    if ssh_config is not None:
        try:
            parsed_ssh = parse_ssh_config(ssh_config)
        except ValueError as exc:
            ssh_status["error"] = str(exc)
    if parsed_ssh is not None:
        ssh_status.update({
            "configured": True,
            "host": parsed_ssh.host,
            "port": parsed_ssh.port,
            "user": parsed_ssh.user,
            "remote_workspace": parsed_ssh.remote_workspace,
        })
        if probe_ssh and ssh_path:
            if ssh_probe_fn is not None:
                ssh_status.update(ssh_probe_fn(parsed_ssh))
            else:
                ssh_status.update(probe_ssh_connection(parsed_ssh, ssh_binary=ssh_path))

    docker_status: Dict[str, Any] = {
        "docker_daemon_running": False,
        "docker_version": "",
        "docker_image": docker_image,
        "docker_image_built": False,
        "docker_image_id": "",
        "docker_error": "",
    }
    if docker_path and probe_docker_image:
        probe_fn = docker_probe_fn or _probe_docker_status
        docker_status = probe_fn(docker_path, docker_image)

    installed_count = len(ready_adapters)
    dual_zone_ready = detected_auth_slots >= min_cli_slots

    diagnostics: List[Dict[str, str]] = []
    if installed_count == 0:
        diagnostics.append({
            "level": "error",
            "code": "NO_CLIS_INSTALLED",
            "message": (
                f"No supported AI CLIs found in $PATH. Dual-Zone production requires >= {min_cli_slots} CLI slots "
                f"(e.g., {', '.join(RECOMMENDED_SLOT_PAIRS)})."
            ),
            "action": f"Run `{cli_cmd} demo --port 8080` for an instant zero-AI HUD preview, or install >= 2 CLI slots (e.g. `npm install -g @openai/codex @anthropic-ai/claude-code`).",
        })
    elif detected_auth_slots < min_cli_slots:
        unauth_installed = [v for v in vendors if v["installed"] and not v["auth_detected"]]
        if installed_count == 1:
            only_ad = ready_adapters[0]
            diagnostics.append({
                "level": "warn",
                "code": "SINGLE_CLI_BELOW_MIN_SLOTS",
                "message": (
                    f"Only 1 vendor CLI installed (`{only_ad}`, {detected_auth_slots} authenticated slot). "
                    f"Running a single CLI slot defeats peer collaboration and independent adversarial judging (minimum >= {min_cli_slots} CLI slots required)."
                ),
                "action": (
                    f"Either configure 2x isolated `{only_ad}` profile slots (e.g. `{only_ad}-main` + `{only_ad}-slot-2`), "
                    f"or install a second vendor CLI ({', '.join(RECOMMENDED_SLOT_PAIRS)}). For instant UI preview without extra logins, run `{cli_cmd} demo`."
                ),
            })
        else:
            missing_login = ", ".join(f"`{v['login_cmd']}`" for v in unauth_installed) or "your vendor CLI login"
            diagnostics.append({
                "level": "warn",
                "code": "INSUFFICIENT_AUTHENTICATED_SLOTS",
                "message": (
                    f"Found {installed_count} installed CLIs ({', '.join(ready_adapters)}), but only "
                    f"{detected_auth_slots} authenticated slot(s) detected (need >= {min_cli_slots} for Dual-Zone runs)."
                ),
                "action": f"Sign in via {missing_login} (detected automatically from $HOME), or run `{cli_cmd} demo` for zero-AI preview.",
            })
    else:
        diagnostics.append({
            "level": "ok",
            "code": "MIN_CLI_SLOTS_READY",
            "message": f"Dual-Zone ready: {detected_auth_slots} authenticated CLI slot(s) across {len(authenticated_adapters)} vendor(s) (minimum >= {min_cli_slots}).",
            "action": f"Run `{cli_cmd} doctor --write-config foundry.toml` then `{cli_cmd} run --serve 8787`.",
        })

    home_only_vendors = [v["adapter"] for v in vendors if v["installed"] and v["auth_source"] == "home"]
    if home_only_vendors:
        diagnostics.append({
            "level": "ok",
            "code": "HOME_OAUTH_DETECTED",
            "message": f"Detected existing $HOME OAuth sessions for: {', '.join(home_only_vendors)}.",
            "action": (
                "Local backend reuses these sessions automatically (shares host filesystem & network); "
                "for isolated Docker Zone 1 profile mounts, "
                f"run `{cli_cmd} doctor --seed-profiles` to copy only vendor OAuth dirs into ~/.darkbox-profiles/ (never ~/.ssh or ~/.aws)."
            ),
        })

    if not git_path:
        diagnostics.append({
            "level": "warn",
            "code": "GIT_MISSING",
            "message": "git is not installed; per-round workspace commits and code-delta tracking require git.",
            "action": "Install git (`apt install git` / `brew install git`).",
        })

    if not docker_path:
        diagnostics.append({
            "level": "warn",
            "code": "DOCKER_NOT_INSTALLED",
            "message": "Docker is not installed; Zone 1 will fall back to `--backend local` (shares host filesystem & network).",
            "action": "Install Docker Engine / Docker Desktop for hardened Zone 1 container isolation, or proceed with `--backend local`.",
        })
    elif probe_docker_image:
        if not docker_status["docker_daemon_running"]:
            diagnostics.append({
                "level": "warn",
                "code": "DOCKER_DAEMON_UNREACHABLE",
                "message": f"Docker binary found, but daemon is not reachable ({docker_status['docker_error'] or 'permission/stopped'}).",
                "action": "Start Docker daemon (or add user to `docker` group), or run with `--backend local`.",
            })
        elif not docker_status["docker_image_built"]:
            cli_list = " ".join(a for a in ready_adapters if a in ("codex", "claude", "opencode")) or "codex claude"
            diagnostics.append({
                "level": "warn",
                "code": "DOCKER_IMAGE_NOT_BUILT",
                "message": f"Local Zone 1 sandbox image `{docker_image}` is not built yet.",
                "action": f"Build once: `docker build -f Dockerfile.sandbox --build-arg INSTALL_CLIS=\"{cli_list}\" -t {docker_image} .`",
            })
        else:
            diagnostics.append({
                "level": "ok",
                "code": "DOCKER_SANDBOX_READY",
                "message": f"Zone 1 Docker sandbox image `{docker_image}` is built and ready ({docker_status['docker_image_id']}).",
                "action": (
                    "Fail-closed Docker defaults: docker_network=\"none\", /profile is NOT mounted (allow_oauth_egress=false), "
                    "and /arsenal is mounted read-only (arsenal_writable=false) so containers cannot stage host OAuth tokens. "
                    "Set docker_network=\"bridge\" and allow_oauth_egress=true only when a vendor CLI must call its API."
                ),
            })

    if parsed_ssh is not None:
        if not ssh_path:
            diagnostics.append({
                "level": "error",
                "code": "SSH_CLIENT_MISSING",
                "message": "SSH backend configured in [ssh], but `ssh` client binary was not found in $PATH.",
                "action": "Install OpenSSH client (`apt install openssh-client` / macOS / Windows OpenSSH).",
            })
        elif probe_ssh and ssh_status.get("reachable"):
            diagnostics.append({
                "level": "ok",
                "code": "SSH_TARGET_READY",
                "message": f"Remote SSH VM `{parsed_ssh.user}@{parsed_ssh.host}:{parsed_ssh.port}` is reachable.",
                "action": f"Run `{cli_cmd} run --backend ssh --serve 8787` to execute Zone 1 remotely.",
            })
        elif probe_ssh:
            diagnostics.append({
                "level": "warn",
                "code": "SSH_TARGET_UNREACHABLE",
                "message": f"Remote SSH VM `{parsed_ssh.user}@{parsed_ssh.host}:{parsed_ssh.port}` probe failed ({ssh_status.get('error') or 'unreachable'}).",
                "action": "Verify VM network, key_path permissions (`chmod 600`), and sshd status on the target VM/VPS.",
            })
    elif ssh_status.get("error"):
        diagnostics.append({
            "level": "error",
            "code": "SSH_CONFIG_INVALID",
            "message": f"Invalid [ssh] configuration: {ssh_status['error']}",
            "action": "Fix host, user, port, remote_workspace, or strict_host_key_checking under [ssh] in foundry.toml.",
        })

    return {
        "ok": True,
        "version": __version__,
        "cli_entrypoint_installed": bool(foundry_path),
        "cli_command": cli_cmd,
        "min_cli_slots": min_cli_slots,
        "git_installed": bool(git_path),
        "ssh_installed": bool(ssh_path),
        "ssh": ssh_status,
        "docker_installed": bool(docker_path),
        "docker_daemon_running": bool(docker_status["docker_daemon_running"]),
        "docker_version": docker_status["docker_version"],
        "docker_image": docker_image,
        "docker_image_built": bool(docker_status["docker_image_built"]),
        "docker_image_id": docker_status["docker_image_id"],
        "recommended_backend": "docker" if docker_path else "local",
        "installed_vendors": ready_adapters,
        "authenticated_vendors": authenticated_adapters,
        "detected_slots": detected_auth_slots,
        "meets_min_slots": dual_zone_ready,
        "dual_zone_ready": dual_zone_ready,
        "demo_ready": True,
        "demo_command": f"{cli_cmd} demo --host 127.0.0.1 --port 8080",
        "recommended_pairs": list(RECOMMENDED_SLOT_PAIRS),
        "diagnostics": diagnostics,
        "vendors": vendors,
    }


def _select_profile_for_backend(vendor: Mapping[str, Any], backend: str) -> Tuple[str, str]:
    """Choose the safest working `profile_dir` for `backend` + optional inline comment."""
    ad = str(vendor["adapter"])
    auth_src = str(vendor.get("auth_source") or "none")
    iso_prof = pathlib.Path(str(vendor["profile_dir"])).as_posix()
    rec_prof = pathlib.Path(str(vendor.get("recommended_profile_dir") or iso_prof)).as_posix()

    if auth_src == "profile":
        return iso_prof, ""
    if auth_src == "home":
        if backend == "local":
            return rec_prof, "# reuses existing $HOME OAuth session (zero 'Not logged in' friction)"
        return iso_prof, "# run `foundry doctor --seed-profiles` once to copy $HOME OAuth into this isolated Docker profile"
    return iso_prof, f"# sign in once with `{vendor.get('login_cmd', ad + ' login')}`"


def generate_auto_config(
    doctor_report: Dict[str, Any],
    *,
    project_name: str = "my-darkbox-foundry",
    backend: Optional[str] = None,
    judge_backend: str = "host",
    min_cli_slots: int = MIN_CLI_SLOTS,
) -> str:
    """Render a runnable v0.4.7 `foundry.toml` enforcing the `>= 2` CLI slots architecture."""
    eff_backend = backend or str(doctor_report.get("recommended_backend") or "local")
    all_vendors = list(doctor_report.get("vendors") or [])
    if not all_vendors:
        all_vendors = [dict(v, profile_dir=f"~/.darkbox-profiles/{v['adapter']}-main")
                       for v in VENDOR_CATALOG]
    installed = [v for v in all_vendors if v.get("installed")]
    fallback_mode = False
    if not installed:
        fallback_mode = True
        installed = all_vendors[: max(2, min_cli_slots)]

    # Build >= min_cli_slots builder entries
    builder_entries: List[Tuple[str, Dict[str, Any], str, str]] = []
    if len(installed) >= min_cli_slots:
        for v in installed:
            ad = str(v["adapter"])
            pdir, note = _select_profile_for_backend(v, eff_backend)
            builder_entries.append((f"Agent-{ad.capitalize()}", v, pdir, note))
    else:
        # Single vendor installed -> emit 2 distinct slots (e.g. 2x agy) so >= 2 CLI slots principle is explicit
        only_v = installed[0]
        ad = str(only_v["adapter"])
        pdir1, note1 = _select_profile_for_backend(only_v, eff_backend)
        builder_entries.append((f"Agent-{ad.capitalize()}-1", only_v, pdir1, note1))

        extra_slots = list(only_v.get("extra_auth_slots") or [])
        if extra_slots:
            pdir2 = pathlib.Path(extra_slots[0]).as_posix()
            note2 = "# detected 2nd authenticated slot"
        else:
            pdir2 = (pathlib.Path(str(only_v["profile_dir"])).parent / f"{ad}-slot-2").as_posix()
            note2 = f"# 2nd CLI slot (required >= {min_cli_slots} slots): sign in here or add another vendor CLI"
        builder_entries.append((f"Agent-{ad.capitalize()}-2", only_v, pdir2, note2))

    # Build judge entries (prefer distinct read-only-capable vendors; opencode allowed only in Docker Zone 2)
    ro_installed = [
        v for v in installed
        if judge_backend == "docker" or str(v["adapter"]).strip().lower() not in UNSAFE_ZONE2_ADAPTERS
    ]
    judge_entries: List[Tuple[str, Dict[str, Any], str, str]] = []
    used = {pathlib.Path(path).expanduser().resolve() for _, _, path, _ in builder_entries}
    for vendor in ro_installed[:3]:
        ad = str(vendor["adapter"])
        judge_path = pathlib.Path(str(vendor["profile_dir"])).parent / f"{ad}-judge"
        index = 1
        while judge_path.expanduser().resolve() in used:
            index += 1
            judge_path = judge_path.with_name(f"{ad}-judge-{index}")
        judge_entries.append((f"Judge-{ad.capitalize()}", vendor, judge_path.as_posix(),
                              "# sign in separately for read-only review"))

    docker_image = str(doctor_report.get("docker_image") or DEFAULT_DOCKER_IMAGE)
    quorum = max(1, min(2, len(builder_entries)))
    slot_banner = (
        f"# NOTE: No installed CLIs were detected; generated a {min_cli_slots}-slot starter template. Try `foundry demo` for zero-AI preview."
        if fallback_mode
        else (
            f"# NOTE: Single vendor installed; generated 2x `{installed[0]['adapter']}` slots to uphold the >= {min_cli_slots} CLI slots architecture."
            if len(installed) < min_cli_slots
            else f"# Detected {len(installed)} vendor CLI(s): {', '.join(str(v['adapter']) for v in installed)} (verify >= {min_cli_slots} signed-in slots before running)."
        )
    )

    lines = [
        f"# Auto-generated by `foundry doctor --write-config` (DarkBox Foundry v{__version__})",
        slot_banner,
        "[foundry]",
        f'name = "{project_name}"',
        f'backend = "{eff_backend}"  # "docker" (recommended), "local", or "ssh" (remote Linux VM/VPS)',
        f'judge_backend = "{judge_backend}"  # "docker" (read-only Judge enclave) or "host"',
        f'docker_image = "{docker_image}"',
        'docker_network = "none"  # default: no egress. Set "bridge" together with allow_oauth_egress = true for cloud CLIs',
        "allow_oauth_egress = false  # false omits /profile entirely (fail-closed); true mounts /profile:ro",
        "arsenal_writable = false  # false mounts /arsenal:ro in Docker Zone 1 (prevents persistent staging)",
        'workspace_dir = "./workspace"',
        'runs_archive_dir = "./darkbox-runs"',
        'arsenal_dir = "./evo-arsenal"',
        'ops_room_dir = "./release-ops"',
        'rules_file = "./rules/AGENTS.example.md"',
        'skills_dir = "./skills"',
        'ui_language = "en"',
        'report_language = "en"',
        "max_rounds = 8",
        "stagnation_limit = 2",
        f"consensus_quorum = {quorum}",
        "round_timeout_sec = 1800",
        f"judge_timeout_sec = {DEFAULT_JUDGE_TIMEOUT_SEC}",
        "pass_threshold = 85",
        "",
        "# Optional Layer 2: Pluggable Environment (or merge a starter pack from ./packs/*.toml)",
        "[environment]",
        "gpu = false",
        "extra_devices = []",
        "extra_mounts = []",
        "extra_ports = []",
        'extra_hosts = ["host.docker.internal:host-gateway"]',
        "extra_skill_dirs = []",
        "",
        "[environment.extra_env]",
        'FOUNDRY_ENV = "dev"',
        "",
    ]

    if eff_backend == "ssh":
        lines.extend([
            "# Universal Remote VM/VPS Backend (KVM, Proxmox, Hyper-V, or cloud VPS)",
            "# Uses RFC 5737 documentation host placeholder — replace with your VM IP or DNS hostname.",
            "[ssh]",
            'host = "198.51.100.20"',
            'user = "foundry"',
            "port = 22",
            'key_path = "~/.ssh/darkbox_foundry_ed25519"',
            'remote_workspace = "/workspace"',
            'remote_arsenal = "/opt/evo-arsenal"',
            'strict_host_key_checking = "accept-new"',
            "",
        ])

    lines.append("# Zone 1: Peer Build Agents (minimum >= 2 CLI slots for real peer collaboration)")

    for agent_id, v, pdir, note in builder_entries:
        ad = str(v["adapter"])
        lines.extend([
            "[[builders]]",
            f'id = "{agent_id}"',
            f'adapter = "{ad}"',
            f'profile_dir = "{pdir}"' + (f"  {note}" if note else ""),
            f'model = "{v["default_model"]}"',
        ])
        if ad == "codex":
            lines.append('reasoning_effort = "high"')
        lines.append("")

    lines.append("# Zone 2: Host judges enforce native read-only/plan CLI flags (codex, claude, grok, agy; opencode is refused)")
    if not judge_entries:
        lines.append("# NOTE: No read-only-capable judge CLI detected (opencode lacks a native read-only flag and is refused on Zone 2).")
        lines.append("# Install codex, claude, grok, or agy to enable Layer 2 AI Council judging.")
        lines.append("")
    for judge_id, v, pdir, note in judge_entries:
        ad = str(v["adapter"])
        lines.extend([
            "[[judges]]",
            f'id = "{judge_id}"',
            f'adapter = "{ad}"',
            f'profile_dir = "{pdir}"' + (f"  {note}" if note else ""),
            f'model = "{v["default_model"]}"',
            f'focus = "{v["focus"]}"',
        ])
        if ad in ("codex", "grok"):
            lines.append('reasoning_effort = "high"')
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"

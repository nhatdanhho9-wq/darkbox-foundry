"""Accounts & Roles management for the Web HUD connect wizard.

Provides:
  - Live detection of all 5 supported CLIs (`codex`, `agy`, `claude`, `grok`, `opencode`)
    with `$HOME` vs isolated profile slot status.
  - Safe 1-click `$HOME` OAuth import via `seed_profiles_from_home` (never `~/.ssh` or `~/.aws`).
  - Managed `codex login --device-auth` launcher capturing verification URL + one-time code
    for browser display and polling until authenticated.
  - Surgical stdlib-only TOML role updates (`[[builders]]`, `[[judges]]`, `[advisor]`) that
    preserve `[foundry]`, `[environment]`, `[[tools]]`, `[ssh]`, and comments verbatim.
"""
from __future__ import annotations

from dataclasses import replace
import base64
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import uuid
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from .adapters import UNSAFE_ZONE2_ADAPTERS, AgentSpec
from .quota import has_codex_relay_config, profile_quota_status, unify_shared_email_slot_quotas
from .doctor import (
    VENDOR_CATALOG,
    _find_first_auth,
    run_doctor,
    seed_profiles_from_home,
    validate_cli_slots,
)

SUPPORTED_ADAPTERS: Tuple[str, ...] = ("codex", "agy", "claude", "grok", "opencode")
COPILOT_ADAPTERS = frozenset({"codex", "agy", "claude", "grok"})
DEVICE_LOGIN_ADAPTERS = frozenset({"codex", "grok", "agy", "opencode"})
PASTE_CODE_ADAPTERS = frozenset({"agy"})
CODEX_DEVICE_URL = "https://auth.openai.com/codex/device"
GROK_DEVICE_URL = "https://accounts.x.ai/oauth2/device"
AGY_OAUTH_URL = "https://accounts.google.com/o/oauth2/auth"
OPENCODE_DEVICE_URL = "https://opencode.ai/auth"

VENDOR_META: Dict[str, Dict[str, Any]] = {
    str(v["adapter"]): dict(v) for v in VENDOR_CATALOG
}
VENDOR_LABELS: Dict[str, str] = {
    "codex": "OpenAI Codex",
    "agy": "Google Antigravity (AGY)",
    "claude": "Anthropic Claude Code",
    "grok": "xAI Grok",
    "opencode": "OpenCode",
}
VENDOR_LOGIN_CMDS: Dict[str, str] = {
    ad: meta["login_cmd"] for ad, meta in VENDOR_META.items()
}

_ANSI_RE = re.compile(r"\x1b(?:\[[0-9;?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\))")
_URL_RE = re.compile(r"https://auth\.openai\.com/codex/device[^\s\)\"']*", re.IGNORECASE)
_GOOGLE_OAUTH_URL_RE = re.compile(r"https://accounts\.google\.com/o/oauth2/[^\s\)\"']+", re.IGNORECASE)
_FALLBACK_URL_RE = re.compile(r"https://[^\s\)\"']*device[^\s\)\"']*", re.IGNORECASE)
_CODE_RE = re.compile(r"\b([A-Z0-9]{4}-[A-Z0-9]{4,5})\b")
_FALLBACK_CODE_RE = re.compile(r"(?:code|enter)[^A-Z0-9\n]{0,24}\b([A-Z0-9]{3,5}-[A-Z0-9]{4,5})\b", re.IGNORECASE)
_PROSE_CODE_STOPWORDS = frozenset({
    "USER-CODE", "AUTH-CODE", "SIGN-CODE", "ONE-TIME", "OPEN-LINK", "STEP-CODE",
})
_DEVICE_BOILERPLATE_RE = re.compile(
    r"^(?:to sign in|open this url|confirm this code|only continue with|"
    r"waiting for authorization|then enter this code|enter this one-time code|"
    r"follow these steps|use your browser|visit this url|\(could not open browser|"
    r"once authorized|press enter|ctrl\+c)",
    re.IGNORECASE,
)
_DEVICE_ERR_HINT_RE = re.compile(
    r"(?:^error\b|^fatal\b|\bfailed\b|\bdenied\b|\bexpired\b|\bunauthorized\b|"
    r"\bforbidden\b|\binvalid\b|\brejected\b|\bsubscription\b|\bsupergrok\b|"
    r"\bhttp\s+\d{3}\b|\btimed?\s*out\b|\brefused\b|\bunable\b|\bcannot\b|\bcould not\b)",
    re.IGNORECASE,
)
_SECRET_BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._\-~+/]+=*", re.IGNORECASE)
_SECRET_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]{4,})?")
_SECRET_PREFIX_RE = re.compile(r"\b(?:sk|xai|ghp|gho|ghu|AIza)[A-Za-z0-9_-]{12,}\b")
_SECRET_KV_RE = re.compile(
    r"\b(access_token|refresh_token|id_token|client_secret|device_code|api_key)\s*([:=])\s*[\"']?[^\s\"',}]+",
    re.IGNORECASE,
)
_TABLE_HEADER_RE = re.compile(r"^\s*(\[\[?\s*[A-Za-z0-9_.\-\"' ]+\s*\]\]?)\s*(?:#.*)?$")
_SAVE_LOCK = threading.Lock()


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text or "")


def parse_device_auth_output(text: str, adapter: str = "") -> Tuple[str, str]:
    """Extract `(verification_url, user_code)` from CLI browser/device-auth output."""
    clean = strip_ansi(text)
    ad = str(adapter or "").strip().lower()
    if ad == "agy":
        gmatch = _GOOGLE_OAUTH_URL_RE.search(clean)
        return (gmatch.group(0).rstrip(".,;:") if gmatch else ""), ""
    url_match = _URL_RE.search(clean) or _FALLBACK_URL_RE.search(clean) or _GOOGLE_OAUTH_URL_RE.search(clean)
    url = url_match.group(0).rstrip(".,;:") if url_match else ""
    scrubbed = re.sub(r"https?://\S+", " ", clean)

    def _usable(cand: str) -> bool:
        up = cand.upper()
        if up in _PROSE_CODE_STOPWORDS or up.startswith(("HTTP-", "UTF-", "TLS-", "SHA-")):
            return False
        return any(c.isalpha() for c in up) or any(c.isdigit() for c in up)

    code = ""
    # Prefer digit-bearing codes after "code"/"enter" first, then anywhere, before pure-letter fallbacks.
    alpha_fallback = ""
    for m in _FALLBACK_CODE_RE.finditer(scrubbed):
        raw_cand = m.group(1)
        cand = raw_cand.upper()
        if not _usable(cand):
            continue
        if any(c.isdigit() for c in cand):
            code = cand
            break
        if not alpha_fallback and raw_cand == cand:
            alpha_fallback = cand
    if not code:
        for m in _CODE_RE.finditer(scrubbed):
            cand = m.group(1)
            if not _usable(cand):
                continue
            if any(c.isdigit() for c in cand):
                code = cand
                break
            if not alpha_fallback:
                alpha_fallback = cand
    if not code:
        code = alpha_fallback
    if code and not url:
        url = CODEX_DEVICE_URL
    return url, code


def profile_email(
    adapter: str,
    profile_dir: str | pathlib.Path,
    *,
    home_dir: Optional[pathlib.Path] = None,
) -> str:
    """Read a display hint only. An ID token payload is never proof of login."""
    ad = str(adapter or "").strip().lower()
    if not profile_dir or ad not in VENDOR_META:
        return ""
    eff_home = home_dir.expanduser().resolve() if home_dir is not None else None
    try:
        raw_dir = str(profile_dir).strip()
        if eff_home is not None and raw_dir == "~":
            root = eff_home.resolve(strict=True)
        elif eff_home is not None and raw_dir.startswith("~/"):
            root = (eff_home / raw_dir[2:]).resolve(strict=True)
        else:
            root = pathlib.Path(profile_dir).expanduser().resolve(strict=True)
    except (OSError, ValueError, RuntimeError):
        return ""
    meta = VENDOR_META[ad]
    rel_paths = (
        tuple(dict.fromkeys((*meta["profile_auth_paths"], *meta["home_auth_paths"])))
        if (eff_home is not None and root == eff_home)
        else meta["profile_auth_paths"]
    )
    for rel in rel_paths:
        is_agy_unified = ad == "agy" and rel.endswith(("antigravity-oauth-token-unified", "antigravity-oauth-token"))
        if not rel.endswith(".json") and not is_agy_unified:
            continue
        try:
            path = (root / rel).resolve(strict=True)
            if not path.is_relative_to(root) or not path.is_file():
                continue
            with path.open("rb") as stream:
                raw = stream.read(1_048_577)
            if len(raw) > 1_048_576:
                continue
            data = json.loads(raw)
            if not isinstance(data, dict):
                continue
            candidates = [data.get("email"), data.get("id_token_email")]
            for key in ("oauthAccount", "account", "user"):
                account = data.get(key)
                if isinstance(account, dict):
                    candidates.extend((account.get("emailAddress"), account.get("email")))
                elif key == "account":
                    candidates.append(account)
            if ad == "agy" and rel.endswith("google_accounts.json"):
                candidates.append(data.get("active"))
            if ad in ("opencode", "grok"):
                for val in data.values():
                    if isinstance(val, dict):
                        candidates.extend((val.get("email"), val.get("emailAddress"), val.get("account")))
            if ad in ("codex", "agy"):
                tokens = data.get("tokens")
                identity = (tokens.get("id_token") if isinstance(tokens, dict) else None) or data.get("id_token")
                if isinstance(identity, str) and identity.count(".") == 2:
                    payload = identity.split(".")[1]
                    try:
                        claims = json.loads(base64.b64decode(payload + "=" * (-len(payload) % 4),
                                                            altchars=b"-_", validate=True))
                        if isinstance(claims, dict):
                            profile_claim = claims.get("https://api.openai.com/profile")
                            if isinstance(profile_claim, dict):
                                candidates.insert(0, profile_claim.get("email"))
                            candidates.insert(0, claims.get("email"))
                    except (ValueError, RecursionError):
                        pass
            for value in candidates:
                if isinstance(value, str):
                    cleaned = value.strip()
                    if len(cleaned) <= 254 and re.fullmatch(
                        r"[a-zA-Z0-9_+.'%-]{1,64}@[a-zA-Z0-9-]+(?:[.][a-zA-Z0-9-]+)+", cleaned
                    ):
                        return cleaned
        except (OSError, ValueError, RuntimeError):
            continue
    return ""


def demo_email(adapter: str, profile: str, index: int) -> str:
    """Keep the same sample identity across role moves and reordered pools."""
    if adapter not in VENDOR_META:
        return ""
    name = pathlib.Path(profile).name
    if name in (adapter, f"{adapter}-main"):
        index = 1
    elif name == f"{adapter}-judge":
        index = 2
    elif match := re.fullmatch(rf"{adapter}-slot-([0-9]{{1,4}})", name):
        index = match[1]
    return f"{adapter}-{index}@example.com"


def demo_quota(email: str) -> Dict[str, Any]:
    """Use the same illustrative limits for a sample identity in every role."""
    hours, week = {
        "codex-1@example.com": (74, 52), "codex-2@example.com": (89, 12),
        "claude-1@example.com": (12, 29), "claude-2@example.com": (62, 70),
        "grok-1@example.com": (39, 81), "grok-2@example.com": (24, 91),
    }.get(email, (92, 34))
    return {"source": "demo", "five_hour_pct": hours, "weekly_pct": week,
            "low": False, "exhausted": False}


def _sanitize_device_error(chunks: Sequence[str]) -> str:
    """Extract a concise, secret-redacted error line from device-login CLI output."""
    clean = strip_ansi("".join(chunks))
    candidates: List[str] = []
    for raw_line in clean.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line or len(line) < 4:
            continue
        if re.fullmatch(r"https?://\S+", line, re.IGNORECASE):
            continue
        if re.fullmatch(r"[A-Z0-9]{3,5}-[A-Z0-9]{4,5}", line):
            continue
        if _DEVICE_BOILERPLATE_RE.match(line):
            continue
        candidates.append(line)
    if not candidates:
        return ""
    chosen = ""
    for line in reversed(candidates):
        if _DEVICE_ERR_HINT_RE.search(line):
            chosen = line
            break
    if not chosen:
        chosen = candidates[-1]
    chosen = _SECRET_BEARER_RE.sub("Bearer [REDACTED]", chosen)
    chosen = _SECRET_JWT_RE.sub("[REDACTED_JWT]", chosen)
    chosen = _SECRET_PREFIX_RE.sub("[REDACTED_KEY]", chosen)
    chosen = _SECRET_KV_RE.sub(r"\1\2[REDACTED]", chosen)
    if len(chosen) > 220:
        chosen = chosen[:217].rstrip() + "..."
    return chosen


def infer_profiles_root(
    builders: Sequence[AgentSpec],
    judges: Sequence[AgentSpec],
    copilot: Optional[Mapping[str, Any]] = None,
    *,
    home_dir: Optional[pathlib.Path] = None,
    explicit_profiles_root: Optional[pathlib.Path] = None,
) -> Tuple[pathlib.Path, pathlib.Path]:
    """Return `(resolved_root, display_root)` for isolated CLI profiles.

    When `explicit_profiles_root` is omitted and the roster already stores slots under a
    shared dedicated directory (for example `/home/foundry/.darkbox-profiles/` while the HUD
    service runs under a different `$HOME`), inherit that directory while keeping symlink
    display paths intact and refusing host `$HOME`.
    """
    eff_home = (home_dir or pathlib.Path.home()).expanduser().resolve()
    if explicit_profiles_root is not None:
        disp = pathlib.Path(explicit_profiles_root).expanduser()
        return disp.resolve(), disp

    default_disp = eff_home / ".darkbox-profiles"
    raw_paths: List[str] = []
    for spec in [*builders, *judges]:
        raw_paths.extend(str(p) for p in spec.profile_dirs if str(p).strip())
    if copilot:
        cp_dirs = copilot.get("profile_dirs") or ([copilot["profile_dir"]] if copilot.get("profile_dir") else [])
        raw_paths.extend(str(p) for p in cp_dirs if str(p).strip())

    counts: Dict[str, Tuple[int, bool, pathlib.Path, pathlib.Path]] = {}
    for raw in raw_paths:
        text = raw.strip()
        if not text or text == "~":
            continue
        try:
            p = (eff_home / text[2:]) if text.startswith("~/") else pathlib.Path(text).expanduser()
            parent_disp = p.parent
            parent_res = parent_disp.resolve()
        except OSError:
            continue
        if parent_res == eff_home or eff_home.is_relative_to(parent_res):
            continue
        key = str(parent_res)
        is_named = parent_disp.name == ".darkbox-profiles"
        prev = counts.get(key)
        if prev is None:
            counts[key] = (1, is_named, parent_res, parent_disp)
        else:
            counts[key] = (prev[0] + 1, prev[1] or is_named, prev[2], prev[3])

    named = [v for v in counts.values() if v[1]]
    if named:
        named.sort(key=lambda item: item[0], reverse=True)
        return named[0][2], named[0][3]
    shared = [v for v in counts.values() if v[0] >= 2]
    if shared:
        shared.sort(key=lambda item: item[0], reverse=True)
        return shared[0][2], shared[0][3]
    return default_disp.resolve(), default_disp


def _display_slot_under_root(
    target: pathlib.Path,
    *,
    profiles_root: pathlib.Path,
    display_profiles_root: Optional[pathlib.Path],
    home_dir: pathlib.Path,
) -> str:
    """Format `target` preserving symlinked `display_profiles_root` when applicable."""
    proot = profiles_root.expanduser().resolve()
    disp_root = (display_profiles_root or profiles_root).expanduser()
    try:
        resolved = target.expanduser().resolve()
        if resolved.is_relative_to(proot) and resolved != proot:
            rel = resolved.relative_to(proot)
            candidate = disp_root / rel
            if disp_root.resolve().is_relative_to(home_dir.expanduser().resolve()):
                return _display_path(candidate, home_dir)
            return candidate.as_posix()
    except OSError:
        pass
    return _display_path(target, home_dir)


def _display_path(path: pathlib.Path | str, home_dir: pathlib.Path) -> str:
    raw = str(path or "").strip()
    if not raw:
        return ""
    if raw.startswith("~/"):
        return raw.replace("\\", "/")
    try:
        resolved = pathlib.Path(raw).expanduser().resolve()
        home_res = home_dir.expanduser().resolve()
        if resolved == home_res:
            return "~"
        if resolved.is_relative_to(home_res):
            return "~/" + resolved.relative_to(home_res).as_posix()
    except OSError:
        pass
    return raw.replace("\\", "/")


def _validate_slot_string(raw: str) -> str:
    val = str(raw or "").strip()
    if not val or any(ch in val for ch in ("\n", "\r", "\0")):
        raise ValueError("Invalid profile slot path")
    parts = pathlib.PurePosixPath(val.replace("\\", "/")).parts
    if ".." in parts:
        raise ValueError("Profile slot path must not contain '..'")
    return val


def resolve_isolated_slot_dir(
    slot_dir: Optional[str],
    *,
    adapter: str,
    profiles_root: pathlib.Path,
    home_dir: pathlib.Path,
) -> pathlib.Path:
    """Resolve a safe slot directory strictly inside `profiles_root` (never host `$HOME`)."""
    ad = adapter.strip().lower()
    if ad not in SUPPORTED_ADAPTERS:
        raise ValueError(f"Unsupported CLI adapter: {adapter}")
    proot = profiles_root.expanduser().resolve()
    home_res = home_dir.expanduser().resolve()
    if not slot_dir:
        return proot / f"{ad}-main"
    clean = _validate_slot_string(slot_dir)
    if clean.startswith("~/"):
        cand = (home_res / clean[2:]).resolve()
    else:
        cand = pathlib.Path(clean).expanduser().resolve()
    if cand == home_res or home_res.is_relative_to(cand):
        raise ValueError("Refusing to target host $HOME for isolated CLI login.")
    if not cand.is_relative_to(proot) or cand == proot:
        raise ValueError(f"Slot directory must live inside { _display_path(proot, home_res) }.")
    return cand


def _check_adapter_auth(adapter: str, slot_dir: pathlib.Path) -> bool:
    ad = str(adapter or "codex").strip().lower()
    meta = VENDOR_META.get(ad)
    if not meta:
        return False
    return _find_first_auth(slot_dir, meta["profile_auth_paths"]) is not None


def _check_codex_auth(slot_dir: pathlib.Path) -> bool:
    return _check_adapter_auth("codex", slot_dir)


_CLONE_ALLOWLIST: Dict[str, Tuple[str, ...]] = {
    "codex": (
        "auth.json",
        "config.toml",
        "credentials.json",
        ".codex/auth.json",
        ".codex/config.toml",
        ".codex/credentials.json",
        "quota_live.json",
    ),
    "grok": (
        ".grok/auth.json",
        ".grok/credentials.json",
        ".grok/config.json",
        "quota_live.json",
    ),
    "agy": (
        ".gemini/antigravity-cli",
        ".gemini/oauth_creds.json",
        ".gemini/google_accounts.json",
        "quota_live.json",
    ),
    "claude": (
        ".claude/.credentials.json",
        ".claude/credentials.json",
        ".claude/oauth_tokens.json",
        ".claude/settings.json",
        ".claude.json",
        ".credentials.json",
    ),
    "opencode": (
        ".local/share/opencode/auth.json",
        ".config/opencode/auth.json",
        ".config/opencode/opencode.json",
        ".config/opencode/config.json",
    ),
}
_CLONE_SKIP_DIRS = frozenset({
    "brain", "conversations", "cache", "crashes", "log", "logs",
    "media_cas", "persistent_terminals", "updater", "sessions",
})
_CLONE_SKIP_SUFFIXES = (".db", ".db-wal", ".db-shm", ".db-journal", ".log", ".pb", ".lock")


def ensure_adapter_headless_auth_files(
    adapter: str,
    profile_dir: str | pathlib.Path,
) -> List[str]:
    """Ensure adapter-specific headless marker files exist for SSH/non-interactive execution.

    AGY (`composite_token_storage.go`) switches to file-based token storage when `SSH_CONNECTION`
    is set and requires the 0-byte marker `.gemini/antigravity-cli/antigravity-oauth-token-unified-session`
    beside `antigravity-oauth-token-unified`; without it `agy --no-server -p` fails with
    `silent auth failed under unified login`.
    """
    ad = str(adapter or "").strip().lower()
    if ad != "agy":
        return []
    try:
        root = pathlib.Path(profile_dir).expanduser().resolve(strict=True)
    except OSError:
        return []
    if not root.is_dir():
        return []
    token_file = root / ".gemini" / "antigravity-cli" / "antigravity-oauth-token-unified"
    if token_file.is_symlink() or not token_file.is_file():
        return []
    try:
        if not token_file.resolve(strict=True).is_relative_to(root):
            return []
    except OSError:
        return []
    marker = root / ".gemini" / "antigravity-cli" / "antigravity-oauth-token-unified-session"
    if marker.is_symlink() or marker.exists():
        return []
    try:
        marker.touch(exist_ok=True)
        if os.name == "posix":
            marker.chmod(0o600)
        return [".gemini/antigravity-cli/antigravity-oauth-token-unified-session"]
    except OSError:
        return []


def clone_isolated_profile(
    adapter: str,
    source_slot: str,
    *,
    target_slot: Optional[str] = None,
    profiles_root: Optional[pathlib.Path] = None,
    display_profiles_root: Optional[pathlib.Path] = None,
    home_dir: Optional[pathlib.Path] = None,
    allowed_source_dirs: Optional[Sequence[pathlib.Path]] = None,
) -> Dict[str, Any]:
    """Clone allowlisted vendor OAuth/config files from an authenticated slot into a new isolated slot.

    Strictly refuses symlinks, host `$HOME`, `~/.ssh`, `~/.aws`, `~/.gnupg`, and session/cache/lock files.
    The cloned slot runs as an independent CLI profile (own `HOME`, role, and session state) while sharing
    the upstream account's quota pool.
    """
    ad = str(adapter or "").strip().lower()
    if ad not in SUPPORTED_ADAPTERS:
        raise ValueError(f"Unsupported CLI adapter: {adapter}")
    home_res = (home_dir or pathlib.Path.home()).expanduser().resolve()
    raw_root = pathlib.Path(profiles_root).expanduser() if profiles_root is not None else (home_res / ".darkbox-profiles")
    proot = raw_root.resolve()
    disp_root = pathlib.Path(display_profiles_root).expanduser() if display_profiles_root is not None else raw_root

    clean_src = _validate_slot_string(source_slot)
    src_cand = (home_res / clean_src[2:]).resolve() if clean_src.startswith("~/") else pathlib.Path(clean_src).expanduser().resolve()
    if src_cand == home_res or home_res.is_relative_to(src_cand):
        raise ValueError("Refusing to clone host $HOME directly; import from $HOME instead.")
    allowed_set = {p.expanduser().resolve() for p in (allowed_source_dirs or ())}
    if not ((src_cand.is_relative_to(proot) and src_cand != proot) or src_cand in allowed_set):
        raise ValueError("Source profile must belong to isolated profiles or configured slots.")
    if not src_cand.is_dir():
        raise ValueError("Source profile directory does not exist.")
    if not _check_adapter_auth(ad, src_cand):
        raise ValueError("Source profile is not signed in yet.")

    proot.mkdir(parents=True, exist_ok=True)
    if target_slot:
        dst_cand = resolve_isolated_slot_dir(target_slot, adapter=ad, profiles_root=proot, home_dir=home_res)
        raw = target_slot.strip()
        target = (home_res / raw[2:]) if raw.startswith("~/") else pathlib.Path(raw).expanduser()
        if target.is_symlink() or dst_cand == src_cand or dst_cand.is_relative_to(src_cand):
            raise ValueError("Target must be a new slot separate from the source profile.")
        try:
            dst_cand.mkdir(mode=0o700, parents=True)
        except FileExistsError as exc:
            raise ValueError("Target slot already exists. Pick a new slot name.") from exc
    else:
        n = 2
        while True:
            dst_cand = proot / f"{ad}-slot-{n}"
            try:
                dst_cand.mkdir(mode=0o700)
                break
            except FileExistsError:
                n += 1

    # Only a successful exclusive mkdir gives this invocation ownership of cleanup.
    try:
        copied = _copy_profile_files(ad, src_cand, dst_cand)
        created_markers = ensure_adapter_headless_auth_files(ad, dst_cand)
        for m in created_markers:
            if m not in copied:
                copied.append(m)
        if not copied or not _check_adapter_auth(ad, dst_cand):
            raise ValueError("No allowlisted OAuth credentials were found to clone.")
    except Exception:
        shutil.rmtree(dst_cand)
        raise

    disp_src = _display_slot_under_root(src_cand, profiles_root=proot, display_profiles_root=disp_root, home_dir=home_res)
    disp_dst = _display_slot_under_root(dst_cand, profiles_root=proot, display_profiles_root=disp_root, home_dir=home_res)
    return {
        "ok": True,
        "adapter": ad,
        "source_slot": disp_src,
        "target_slot": disp_dst,
        "target_path": dst_cand,
        "copied": copied,
        "email": profile_email(ad, dst_cand, home_dir=home_res),
    }


def _copy_profile_files(ad: str, src_cand: pathlib.Path, dst_cand: pathlib.Path) -> List[str]:
    copied: List[str] = []
    for rel in _CLONE_ALLOWLIST[ad]:
        src_item = src_cand / rel
        if src_item.is_symlink() or not src_item.exists():
            continue
        try:
            src_real = src_item.resolve(strict=True)
        except OSError:
            continue
        if not src_real.is_relative_to(src_cand):
            continue
        if src_item.is_file():
            dst_item = dst_cand / rel
            dst_item.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_item, dst_item)
            copied.append(rel)
        elif src_item.is_dir():
            for root_s, dirs, files in os.walk(src_item, followlinks=False):
                root_p = pathlib.Path(root_s)
                dirs[:] = [
                    d for d in sorted(dirs)
                    if d not in _CLONE_SKIP_DIRS and not (root_p / d).is_symlink()
                ]
                for fname in sorted(files):
                    low = fname.lower()
                    if any(low.endswith(sfx) for sfx in _CLONE_SKIP_SUFFIXES):
                        continue
                    fp = root_p / fname
                    if fp.is_symlink() or not fp.is_file():
                        continue
                    try:
                        if not fp.resolve(strict=True).is_relative_to(src_cand):
                            continue
                    except OSError:
                        continue
                    sub_rel = fp.relative_to(src_cand).as_posix()
                    dst_fp = dst_cand / sub_rel
                    dst_fp.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(fp, dst_fp)
                    copied.append(sub_rel)
    return copied


class DeviceLoginManager:
    """Manage background inline browser/device login sessions safely per isolated CLI slot."""

    def __init__(
        self,
        *,
        profiles_root: Optional[pathlib.Path] = None,
        display_profiles_root: Optional[pathlib.Path] = None,
        home_dir: Optional[pathlib.Path] = None,
        which_fn: Callable[[str], Optional[str]] = shutil.which,
        popen_fn: Callable[..., Any] = subprocess.Popen,
        timeout_sec: int = 900,
        on_login_success: Optional[Callable[[str, pathlib.Path], None]] = None,
    ) -> None:
        self.home_dir = (home_dir or pathlib.Path.home()).expanduser().resolve()
        raw_root = pathlib.Path(profiles_root).expanduser() if profiles_root is not None else (self.home_dir / ".darkbox-profiles")
        self.profiles_root = raw_root.resolve()
        self.display_profiles_root = (
            pathlib.Path(display_profiles_root).expanduser()
            if display_profiles_root is not None
            else raw_root
        )
        self.which_fn = which_fn
        self.popen_fn = popen_fn
        self.timeout_sec = max(30, int(timeout_sec))
        self.on_login_success = on_login_success
        self._lock = threading.Lock()
        self._sessions: Dict[str, Dict[str, Any]] = {}

    @staticmethod
    def _adapter_label(adapter: str) -> str:
        return {"codex": "Codex", "grok": "Grok", "agy": "AGY", "opencode": "OpenCode"}.get(adapter, adapter.title())

    def _notify_login_success(self, session: Dict[str, Any]) -> None:
        if session.get("_notified_success") or session.get("demo"):
            return
        session["_notified_success"] = True
        cb = self.on_login_success
        slot_path = session.get("_slot_path")
        ad = str(session.get("adapter") or "").strip().lower()
        if isinstance(slot_path, pathlib.Path):
            ensure_adapter_headless_auth_files(ad, slot_path)
        if cb is not None and isinstance(slot_path, pathlib.Path):
            threading.Thread(target=cb, args=(ad, slot_path), daemon=True).start()

    def _public_view(self, session: Dict[str, Any]) -> Dict[str, Any]:
        slot_path = session.get("_slot_path")
        ad = str(session.get("adapter") or "codex").strip().lower()
        label = self._adapter_label(ad)
        if (
            not session.get("demo")
            and session.get("status") in ("starting", "awaiting_auth", "awaiting_code", "completing")
            and isinstance(slot_path, pathlib.Path)
            and _check_adapter_auth(ad, slot_path)
        ):
            session["status"] = "logged_in"
            session["logged_in"] = True
            session["message"] = f"{label} authenticated in isolated profile slot."
            self._notify_login_success(session)
        return {
            "session_id": session["session_id"],
            "adapter": ad,
            "login_mode": str(session.get("login_mode") or ("paste_code" if ad in PASTE_CODE_ADAPTERS else "device_code")),
            "slot_dir": session["slot_dir"],
            "status": session["status"],
            "verification_url": session["verification_url"],
            "user_code": session["user_code"],
            "logged_in": bool(session["logged_in"]),
            "demo": bool(session.get("demo", False)),
            "message": session["message"],
            "error_detail": str(session.get("error_detail") or ""),
            "elapsed_sec": round(max(0.0, time.monotonic() - session["_started"]), 1),
        }

    def start_demo_device_login(self, adapter: str = "codex", slot_dir: Optional[str] = None) -> Dict[str, Any]:
        ad = str(adapter or "codex").strip().lower()
        if ad not in DEVICE_LOGIN_ADAPTERS:
            raise ValueError(f"Browser Device Login is supported for Codex, Grok, AGY, and OpenCode, not {adapter!r}.")
        display_slot = _validate_slot_string(slot_dir) if slot_dir else f"~/.darkbox-profiles/{ad}-main"
        sid = "demo-" + uuid.uuid4().hex[:10]
        is_paste = ad in PASTE_CODE_ADAPTERS
        url = (
            GROK_DEVICE_URL if ad == "grok"
            else (AGY_OAUTH_URL if ad == "agy" else (OPENCODE_DEVICE_URL if ad == "opencode" else CODEX_DEVICE_URL))
        )
        code = "" if is_paste else ("GROK-7X2P" if ad == "grok" else ("OPEN-4K9M" if ad == "opencode" else "DEMO-9K4X"))
        msg_map = {
            "grok": "Demo preview: real mode spawns `grok login --device-auth` with isolated HOME.",
            "agy": "Demo preview: real mode spawns `agy login --no-browser` and accepts the Google authorization code.",
            "opencode": "Demo preview: real mode spawns `opencode auth login` headless device flow.",
            "codex": "Demo preview: real mode spawns `codex login --device-auth` with isolated CODEX_HOME.",
        }
        rec = {
            "session_id": sid,
            "adapter": ad,
            "login_mode": "paste_code" if is_paste else "device_code",
            "slot_dir": display_slot,
            "status": "awaiting_code" if is_paste else "awaiting_auth",
            "verification_url": url,
            "user_code": code,
            "logged_in": False,
            "demo": True,
            "message": msg_map.get(ad, msg_map["codex"]),
            "_started": time.monotonic(),
            "_polls": 0,
        }
        with self._lock:
            self._sessions[sid] = rec
            return self._public_view(rec)

    def start_demo_codex_login(self, slot_dir: Optional[str] = None) -> Dict[str, Any]:
        return self.start_demo_device_login("codex", slot_dir)

    def start_device_login(
        self,
        adapter: str = "codex",
        slot_dir: Optional[str] = None,
        *,
        initial_wait_sec: float = 2.5,
    ) -> Dict[str, Any]:
        ad = str(adapter or "codex").strip().lower()
        if ad not in DEVICE_LOGIN_ADAPTERS:
            raise ValueError(f"Browser Device Login is supported for Codex, Grok, AGY, and OpenCode, not {adapter!r}.")
        target = resolve_isolated_slot_dir(
            slot_dir,
            adapter=ad,
            profiles_root=self.profiles_root,
            home_dir=self.home_dir,
        )
        binary = self.which_fn(ad)
        if not binary:
            hint = str(VENDOR_META.get(ad, {}).get("install_hint") or f"install {ad}")
            raise FileNotFoundError(f"`{ad}` CLI not found in PATH. Install with: {hint}")
        target.mkdir(parents=True, exist_ok=True)
        display_slot = _display_slot_under_root(
            target,
            profiles_root=self.profiles_root,
            display_profiles_root=self.display_profiles_root,
            home_dir=self.home_dir,
        )
        label = self._adapter_label(ad)
        login_mode = "paste_code" if ad in PASTE_CODE_ADAPTERS else "device_code"
        default_url = GROK_DEVICE_URL if ad == "grok" else (CODEX_DEVICE_URL if ad == "codex" else "")

        # Terminate any prior pending login targeting the same slot to prevent lock contention.
        with self._lock:
            for existing in self._sessions.values():
                if existing.get("_slot_path") == target and existing.get("_proc") is not None:
                    proc = existing["_proc"]
                    if proc.poll() is None:
                        try:
                            proc.terminate()
                        except OSError:
                            pass

        env = dict(os.environ)
        if ad == "codex":
            env["CODEX_HOME"] = str(target)
        elif ad == "grok":
            env["GROK_HOME"] = str(target / ".grok")
            for host_var in ("GROK_AUTH", "GROK_AUTH_PATH", "XAI_API_KEY"):
                env.pop(host_var, None)
        env["HOME"] = str(target)
        if os.name == "nt":
            env["USERPROFILE"] = str(target)
            drive, rest = os.path.splitdrive(str(target))
            if drive:
                env["HOMEDRIVE"] = drive
                env["HOMEPATH"] = rest or "\\"
        env["NO_COLOR"] = "1"
        env["TERM"] = "dumb"

        if ad == "agy":
            argv = [binary, "login", "--no-browser"]
            stdin_mode = subprocess.PIPE
            start_msg = "Starting `agy login --no-browser`…"
        elif ad == "opencode":
            argv = [binary, "auth", "login", "-p", "openai", "-m", "ChatGPT Pro/Plus (headless)"]
            stdin_mode = subprocess.DEVNULL
            start_msg = "Starting `opencode auth login`…"
        else:
            argv = [binary, "login", "--device-auth"]
            stdin_mode = subprocess.DEVNULL
            start_msg = f"Starting `{ad} login --device-auth`…"

        proc = self.popen_fn(
            argv,
            stdin=stdin_mode,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )

        sid = uuid.uuid4().hex[:12]
        ready = threading.Event()
        done_evt = threading.Event()
        rec: Dict[str, Any] = {
            "session_id": sid,
            "adapter": ad,
            "login_mode": login_mode,
            "slot_dir": display_slot,
            "status": "starting",
            "verification_url": default_url,
            "user_code": "",
            "logged_in": False,
            "demo": False,
            "message": start_msg,
            "error_detail": "",
            "_started": time.monotonic(),
            "_slot_path": target,
            "_proc": proc,
            "_ready": ready,
            "_done": done_evt,
            "_notified_success": False,
        }
        with self._lock:
            self._sessions[sid] = rec

        def _reader() -> None:
            chunks: List[str] = []
            try:
                stream = proc.stdout
                if stream is not None:
                    for line in stream:
                        chunks.append(line)
                        joined = "".join(chunks[-40:])
                        url, code = parse_device_auth_output(joined, adapter=ad)
                        with self._lock:
                            if url and not (ad == "grok" and url == CODEX_DEVICE_URL):
                                rec["verification_url"] = url
                            if login_mode == "paste_code" and url:
                                if rec["status"] == "starting":
                                    rec["status"] = "awaiting_code"
                                    rec["message"] = "Open the sign-in link in your browser, then paste the authorization code or callback URL below."
                                ready.set()
                            if code:
                                rec["user_code"] = code
                                if rec["status"] == "starting":
                                    rec["status"] = "awaiting_auth"
                                    rec["message"] = "Open the verification link and enter the one-time code."
                                ready.set()
                            if _check_adapter_auth(ad, target):
                                rec["status"] = "logged_in"
                                rec["logged_in"] = True
                                rec["message"] = f"{label} authenticated in isolated profile slot."
                                self._notify_login_success(rec)
                                ready.set()
                rc = proc.wait(timeout=max(5, self.timeout_sec))
                with self._lock:
                    if rc == 0 or _check_adapter_auth(ad, target):
                        rec["status"] = "logged_in"
                        rec["logged_in"] = True
                        rec["message"] = f"{label} authenticated in isolated profile slot."
                        self._notify_login_success(rec)
                    elif rec["status"] != "logged_in":
                        detail = _sanitize_device_error(chunks)
                        rec["status"] = "failed"
                        rec["error_detail"] = detail
                        rec["message"] = (
                            f"Device login exited with status {rc}: {detail}"
                            if detail
                            else f"Device login exited with status {rc}."
                        )
                        try:
                            sys.stderr.write(
                                f"[darkbox-foundry] device_login failed adapter={ad} slot={display_slot} rc={rc}"
                                + (f" detail={detail}" if detail else "")
                                + "\n"
                            )
                        except OSError:
                            pass
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass
                with self._lock:
                    if rec["status"] != "logged_in":
                        rec["status"] = "failed"
                        rec["message"] = "Device login timed out before authorization completed."
            except OSError as exc:
                with self._lock:
                    if rec["status"] != "logged_in":
                        rec["status"] = "failed"
                        rec["message"] = f"Device login error ({type(exc).__name__})."
            finally:
                ready.set()
                done_evt.set()
                if proc.stdout is not None:
                    proc.stdout.close()

        def _watchdog() -> None:
            deadline = rec["_started"] + self.timeout_sec
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    return
                with self._lock:
                    if rec["status"] == "logged_in":
                        return
                time.sleep(0.5)
            if proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    pass

        threading.Thread(target=_reader, daemon=True).start()
        threading.Thread(target=_watchdog, daemon=True).start()

        ready.wait(timeout=max(0.05, float(initial_wait_sec)))
        with self._lock:
            return self._public_view(rec)

    def submit_device_code(self, session_id: str, code: str, *, wait_sec: float = 3.0) -> Dict[str, Any]:
        """Submit pasted OAuth authorization code / callback URL for `paste_code` sessions (e.g. AGY)."""
        clean = str(code or "").strip()
        if not clean or len(clean) > 2048 or any(ch in clean for ch in ("\n", "\r", "\0")):
            raise ValueError("Enter a valid authorization code or callback URL.")
        with self._lock:
            rec = self._sessions.get(session_id)
            if rec is None:
                raise KeyError("Login session not found.")
            if rec.get("demo"):
                rec["status"] = "logged_in"
                rec["logged_in"] = True
                lbl = self._adapter_label(str(rec.get("adapter") or "agy"))
                rec["message"] = f"Demo preview: simulated {lbl} authentication complete."
                return self._public_view(rec)
            if rec.get("login_mode") != "paste_code":
                raise ValueError("This login session does not accept pasted codes.")
            proc = rec.get("_proc")
            if proc is None or proc.poll() is not None or proc.stdin is None:
                raise ValueError("Login session already ended; click Retry to start a new link.")
            try:
                proc.stdin.write(clean + "\n")
                proc.stdin.flush()
                proc.stdin.close()
            except OSError as exc:
                raise ValueError(f"Could not deliver code to CLI ({type(exc).__name__}).") from exc
            rec["status"] = "completing"
            rec["message"] = "Exchanging authorization code…"
            done_evt = rec.get("_done")
        if isinstance(done_evt, threading.Event):
            done_evt.wait(timeout=max(0.2, float(wait_sec)))
        with self._lock:
            return self._public_view(rec)

    def start_codex_login(
        self,
        slot_dir: Optional[str] = None,
        *,
        initial_wait_sec: float = 2.5,
    ) -> Dict[str, Any]:
        return self.start_device_login("codex", slot_dir, initial_wait_sec=initial_wait_sec)

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            rec = self._sessions.get(session_id)
            if rec is None:
                return None
            if rec.get("demo") and rec.get("login_mode") != "paste_code":
                rec["_polls"] = int(rec.get("_polls", 0)) + 1
                if rec["_polls"] >= 2 and not rec["logged_in"]:
                    rec["status"] = "logged_in"
                    rec["logged_in"] = True
                    lbl = self._adapter_label(str(rec.get("adapter") or "codex"))
                    rec["message"] = f"Demo preview: simulated {lbl} device authentication complete."
            return self._public_view(rec)

    def list_sessions(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [self._public_view(s) for s in self._sessions.values()]

    def close_all(self) -> None:
        with self._lock:
            for rec in self._sessions.values():
                proc = rec.get("_proc")
                if proc is not None and proc.poll() is None:
                    try:
                        proc.terminate()
                    except OSError:
                        pass


def _next_failover_slot(
    adapter: str,
    existing_slots: Sequence[str],
    *,
    profiles_root: pathlib.Path,
    home_dir: pathlib.Path,
) -> str:
    ad = adapter.strip().lower()
    if ad not in SUPPORTED_ADAPTERS:
        raise ValueError(f"Unsupported adapter: {adapter}")
    norm_existing = {s.replace("\\", "/").rstrip("/") for s in existing_slots}
    base = _display_path(profiles_root, home_dir).rstrip("/")
    for idx in range(2, 50):
        cand = f"{base}/{ad}-slot-{idx}"
        if cand not in norm_existing:
            return cand
    return f"{base}/{ad}-slot-{uuid.uuid4().hex[:6]}"


def _profile_has_auth(
    adapter: str,
    profile: pathlib.Path,
    *,
    home_dir: Optional[pathlib.Path] = None,
) -> bool:
    meta = next((item for item in VENDOR_CATALOG if item["adapter"] == adapter), None)
    if meta is None:
        return False
    try:
        base = profile.expanduser().resolve()
    except OSError:
        return False
    if home_dir is not None and base == home_dir:
        paths = tuple(dict.fromkeys((*meta["profile_auth_paths"], *meta["home_auth_paths"])))
    else:
        paths = meta["profile_auth_paths"]
    return _find_first_auth(base, paths) is not None or (adapter == "codex" and has_codex_relay_config(base))


def roster_account_gate(
    *,
    backend: str,
    builders: Sequence[AgentSpec],
    judges: Sequence[AgentSpec],
    copilot: Optional[Mapping[str, Any]] = None,
    home_dir: Optional[pathlib.Path] = None,
) -> Dict[str, Any]:
    """Separate "the HUD is up" from "the roster can run".

    Demo never reports ready. A live roster is ready only when each vendor role has a login file.
    Custom CLIs handle their own authentication outside the vendor wizard.
    """
    if (backend or "").strip().lower() == "demo":
        return {
            "ready": False,
            "demo": True,
            "label": "Demo only",
            "detail": "HUD is up. Demo preview does not use host CLI logins.",
            "logged_in": 0,
            "required": 0,
            "missing": [],
        }
    eff_home = (home_dir or pathlib.Path.home()).expanduser().resolve()
    members: List[Tuple[str, str, Sequence[str]]] = []
    for spec in list(builders) + list(judges):
        members.append((spec.id, spec.adapter.strip().lower(), list(spec.profile_dirs)))
    if copilot and str(copilot.get("adapter") or "").strip():
        dirs = [str(p) for p in (copilot.get("profile_dirs") or []) if str(p).strip()]
        if not dirs and str(copilot.get("profile_dir") or "").strip():
            dirs = [str(copilot["profile_dir"])]
        members.append(("copilot", str(copilot["adapter"]).strip().lower(), dirs))

    def _logged(adapter: str, dirs: Sequence[str]) -> bool:
        targets = list(dirs) or ["~"]
        for raw in targets:
            text = str(raw).strip()
            if text in {"", "~"}:
                path = eff_home
            elif text.startswith("~/"):
                path = eff_home / text[2:]
            else:
                path = pathlib.Path(text).expanduser()
            if _profile_has_auth(adapter, path, home_dir=eff_home):
                return True
        return False

    missing: List[str] = []
    logged_in = 0
    vendor_roles = [member for member in members if member[1] != "custom"]
    for ident, adapter, dirs in vendor_roles:
        if _logged(adapter, dirs):
            logged_in += 1
        else:
            missing.append(ident)
    required = len(vendor_roles)
    ready = bool(members) and logged_in == required
    if ready and not required:
        label = "Custom CLI"
        detail = "Custom CLIs manage their own authentication."
    elif ready:
        label = "Accounts OK"
        detail = f"HUD is up. {logged_in}/{required} roster roles are logged in and ready to run."
    else:
        label = "Sign in"
        detail = (
            f"HUD is up. {logged_in}/{required} roster roles are logged in. "
            "Sign in under Accounts & Roles before starting a round."
        )
    return {
        "ready": ready,
        "demo": False,
        "label": label,
        "detail": detail,
        "logged_in": logged_in,
        "required": required,
        "missing": missing,
    }


def collect_accounts_state(
    *,
    backend: str,
    judge_backend: str,
    builders: Sequence[AgentSpec],
    judges: Sequence[AgentSpec],
    copilot: Optional[Mapping[str, Any]] = None,
    config_path: Optional[pathlib.Path] = None,
    profiles_root: Optional[pathlib.Path] = None,
    display_profiles_root: Optional[pathlib.Path] = None,
    home_dir: Optional[pathlib.Path] = None,
    device_manager: Optional[DeviceLoginManager] = None,
    demo_connected: Optional[set[str]] = None,
    which_fn: Callable[[str], Optional[str]] = shutil.which,
) -> Dict[str, Any]:
    """Build the `/api/accounts` inventory for all 5 supported CLIs and their live role assignments."""
    is_demo = backend == "demo"
    eff_home = (home_dir or pathlib.Path.home()).expanduser().resolve()
    if is_demo:
        eff_proot = (profiles_root or (eff_home / ".darkbox-profiles")).expanduser().resolve()
        disp_proot = eff_home / ".darkbox-profiles"
    elif profiles_root is not None:
        raw_p = pathlib.Path(profiles_root).expanduser()
        eff_proot = raw_p.resolve()
        disp_proot = pathlib.Path(display_profiles_root).expanduser() if display_profiles_root is not None else raw_p
    else:
        eff_proot, disp_proot = infer_profiles_root(
            builders, judges, copilot, home_dir=eff_home, explicit_profiles_root=None
        )
        if display_profiles_root is not None:
            disp_proot = pathlib.Path(display_profiles_root).expanduser()

    builder_by_ad: Dict[str, List[AgentSpec]] = {}
    cooldown_by_path: Dict[str, float] = {}
    now_epoch = time.time()
    now_mono = time.monotonic()
    for spec in [*builders, *judges]:
        for raw_p, cd_mono in getattr(spec, "_cooldowns", {}).items():
            rem = cd_mono - now_mono
            if rem > 0:
                try:
                    k = str(pathlib.Path(raw_p).expanduser().resolve())
                except OSError:
                    k = str(raw_p)
                cooldown_by_path[k] = max(cooldown_by_path.get(k, 0.0), now_epoch + rem)
    for spec in builders:
        builder_by_ad.setdefault(spec.adapter.strip().lower(), []).append(spec)
    judge_by_ad: Dict[str, List[AgentSpec]] = {}
    for spec in judges:
        judge_by_ad.setdefault(spec.adapter.strip().lower(), []).append(spec)
    copilot_ad = str((copilot or {}).get("adapter") or "").strip().lower()

    doctor_by_ad: Dict[str, Dict[str, Any]] = {}
    if not is_demo:
        rep = run_doctor(
            profiles_root=eff_proot,
            home_dir=eff_home,
            which_fn=which_fn,
            probe_versions=False,
            probe_docker_image=False,
            judge_backend=judge_backend,
        )
        doctor_by_ad = {str(v["adapter"]): v for v in rep.get("vendors") or []}

    demo_ready_set = set(demo_connected or {"codex", "claude", "grok"})
    sessions = device_manager.list_sessions() if device_manager is not None else []
    vendors_out: List[Dict[str, Any]] = []

    for ad in SUPPORTED_ADAPTERS:
        meta = VENDOR_META[ad]
        b_specs = builder_by_ad.get(ad, [])
        j_specs = judge_by_ad.get(ad, [])
        is_copilot = copilot_ad == ad

        configured_raw: List[str] = []
        demo_paths: Dict[str, str] = {}

        def display_pool(paths: Sequence[str]) -> List[str]:
            pool = []
            for path in paths:
                if is_demo:
                    raw = str(path).replace("\\", "/")
                    if raw not in demo_paths:
                        suffix = "main" if not demo_paths else f"slot-{len(demo_paths) + 1}"
                        demo_paths[raw] = raw if raw.startswith("~/") else f"~/.darkbox-profiles/{ad}-{suffix}"
                    disp = demo_paths[raw]
                else:
                    disp = _display_path(path, eff_home)
                if disp and disp not in configured_raw:
                    configured_raw.append(disp)
                if disp and disp not in pool:
                    pool.append(disp)
            return pool

        cp_dirs = []
        if is_copilot and copilot:
            cp_dirs = copilot.get("profile_dirs") or ([copilot["profile_dir"]] if copilot.get("profile_dir") else [])
        role_profiles = {
            "builder": display_pool([p for spec in b_specs for p in spec.profile_dirs]),
            "judge": display_pool([p for spec in j_specs for p in spec.profile_dirs]),
            "copilot": display_pool(cp_dirs),
        }
        slot_assignments: Dict[str, str] = {}
        backup_for: Dict[str, List[str]] = {}
        for spec in b_specs:
            bpaths = display_pool(spec.profile_dirs)
            if bpaths:
                slot_assignments[bpaths[0]] = "builder_primary"
                for bp in bpaths[1:]:
                    slot_assignments.setdefault(bp, "builder_backup")
                    backup_for.setdefault(bp, []).append(bpaths[0])
        for spec in j_specs:
            jpaths = display_pool(spec.profile_dirs)
            if jpaths:
                slot_assignments[jpaths[0]] = "judge_primary"
                for jp in jpaths[1:]:
                    slot_assignments.setdefault(jp, "judge_backup")
                    backup_for.setdefault(jp, []).append(jpaths[0])
        cpaths = display_pool(cp_dirs)
        if cpaths:
            slot_assignments[cpaths[0]] = "advisor"
            for cp in cpaths[1:]:
                slot_assignments.setdefault(cp, "advisor_backup")
                backup_for.setdefault(cp, []).append(cpaths[0])

        default_slot = (
            f"~/.darkbox-profiles/{ad}-main"
            if is_demo
            else _display_slot_under_root(
                eff_proot / f"{ad}-main",
                profiles_root=eff_proot,
                display_profiles_root=disp_proot,
                home_dir=eff_home,
            )
        )
        if is_demo:
            if not configured_raw:
                configured_raw = [default_slot]
            connected = ad in demo_ready_set
            installed = True
            auth_source = "profile" if connected else "none"
            home_auth = False
            ready_paths = {default_slot} if connected else set()
            if connected:
                ready_paths.update(p for p in configured_raw if p.endswith(f"/{ad}-slot-2"))
            ready_paths.update(session["slot_dir"] for session in sessions
                               if session["adapter"] == ad and session["logged_in"])
            isolated_count = len(ready_paths)
            slot_details = []
            for i, path in enumerate(dict.fromkeys([*configured_raw, *sorted(ready_paths)]), 1):
                ready = path in ready_paths
                email = demo_email(ad, path, i) if ready else ""
                slot_details.append({
                    "path": path, "email": email, "authenticated": ready,
                    "source": "profile" if ready else "none",
                    "quota": demo_quota(email) if ready else None, "error": "",
                })
        else:
            dv = doctor_by_ad.get(ad, {})
            installed = bool(dv.get("installed"))
            connected = bool(dv.get("auth_detected"))
            auth_source = str(dv.get("auth_source") or "none")
            home_auth = bool(dv.get("home_auth_detected"))
            detected_isolated: List[pathlib.Path] = []
            if eff_proot.is_dir():
                for child in sorted(eff_proot.iterdir()):
                    if child.is_dir() and child.name.startswith(f"{ad}-"):
                        if _profile_has_auth(ad, child, home_dir=eff_home):
                            detected_isolated.append(child)
            isolated_count = len(detected_isolated)

            if not configured_raw:
                rec = str(dv.get("recommended_profile_dir") or "")
                configured_raw = [
                    _display_slot_under_root(
                        pathlib.Path(rec),
                        profiles_root=eff_proot,
                        display_profiles_root=disp_proot,
                        home_dir=eff_home,
                    )
                    if rec
                    else default_slot
                ]
                for extra in dv.get("extra_auth_slots") or []:
                    disp = _display_slot_under_root(
                        pathlib.Path(extra),
                        profiles_root=eff_proot,
                        display_profiles_root=disp_proot,
                        home_dir=eff_home,
                    )
                    if disp not in configured_raw:
                        configured_raw.append(disp)

            slot_details = []
            # A completed login may belong to an unsaved draft failover.
            detected_paths = [
                _display_slot_under_root(
                    path,
                    profiles_root=eff_proot,
                    display_profiles_root=disp_proot,
                    home_dir=eff_home,
                )
                for path in detected_isolated
            ]
            for s in dict.fromkeys([*configured_raw, *detected_paths]):
                try:
                    resolved = (eff_home / s[2:]).resolve() if s.startswith("~/") else pathlib.Path(s).expanduser().resolve()
                    is_home_ref = resolved == eff_home
                    auth_ok = (
                        home_auth
                        if is_home_ref
                        else _profile_has_auth(ad, resolved, home_dir=eff_home)
                    )
                    src = "home" if (is_home_ref and auth_ok) else ("profile" if auth_ok else "none")
                except OSError:
                    auth_ok = False
                    src = "none"
                q_st = profile_quota_status(
                    ad,
                    str(resolved),
                    cooldown_until_epoch=cooldown_by_path.get(str(resolved)),
                    now=now_epoch,
                ) if auth_ok else None
                assigned_role = slot_assignments.get(s, "")
                slot_err = (
                    "auth_missing"
                    if (not auth_ok and assigned_role)
                    else ("quota_exhausted" if (q_st and q_st.get("exhausted")) else "")
                )
                slot_details.append({"path": s, "authenticated": auth_ok, "source": src,
                                     "email": profile_email(ad, resolved, home_dir=eff_home) if auth_ok else "",
                                     "quota": q_st, "error": slot_err})
            unify_shared_email_slot_quotas(slot_details)
            authed_isolated = sum(1 for item in slot_details if item["authenticated"] and item["source"] == "profile")
            if authed_isolated > isolated_count:
                isolated_count = authed_isolated
            if any(item["authenticated"] for item in slot_details):
                connected = True
                if auth_source == "none":
                    auth_source = "profile"

        supports_judge = not (judge_backend == "host" and ad in UNSAFE_ZONE2_ADAPTERS)
        judge_warning = (
            "OpenCode lacks a native read-only CLI flag and cannot run as a Host Zone 2 Judge. "
            "Switch Zone 2 Judges to Docker below or pick another provider."
            if not supports_judge
            else ""
        )
        primary_spec = (b_specs or j_specs or [None])[0]
        model = (primary_spec.model if primary_spec and primary_spec.model else "") or (
            str((copilot or {}).get("model") or "") if is_copilot else ""
        ) or str(meta["default_model"])
        effort = (primary_spec.reasoning_effort if primary_spec and primary_spec.reasoning_effort else "") or (
            str((copilot or {}).get("reasoning_effort") or "") if is_copilot else ""
        )
        focus = (j_specs[0].focus if j_specs and j_specs[0].focus else "") or str(meta["focus"])

        vendors_out.append({
            "adapter": ad,
            "label": VENDOR_LABELS[ad],
            "installed": installed,
            "connected": connected,
            "status": "connected" if connected else "not_logged_in",
            "auth_source": auth_source,
            "home_auth_detected": home_auth,
            "isolated_profile_count": isolated_count,
            "profile_dirs": configured_raw,
            "role_profiles": role_profiles,
            "slot_assignments": slot_assignments,
            "backup_for": backup_for,
            "peer_counts": {"builder": len(b_specs), "judge": len(j_specs)},
            "slots": slot_details,
            "default_slot": default_slot,
            "next_failover_slot": _next_failover_slot(
                ad,
                configured_raw,
                profiles_root=(eff_home / ".darkbox-profiles") if is_demo else disp_proot,
                home_dir=eff_home,
            ),
            "default_model": str(meta["default_model"]),
            "model": model,
            "reasoning_effort": effort,
            "focus": focus,
            "login_cmd": VENDOR_LOGIN_CMDS[ad],
            "install_hint": str(meta["install_hint"]),
            "supports_device_login": ad in DEVICE_LOGIN_ADAPTERS,
            "supports_judge": supports_judge,
            "judge_warning": judge_warning,
            "supports_copilot": ad in COPILOT_ADAPTERS,
            "roles": {
                "builder": bool(b_specs),
                "judge": bool(j_specs),
                "copilot": is_copilot,
            },
        })

    slot_check = validate_cli_slots(builders, judges, judge_backend=judge_backend, copilot=copilot)
    return {
        "ok": True,
        "demo": is_demo,
        "backend": backend,
        "judge_backend": judge_backend,
        "config_path": "" if is_demo or not config_path else config_path.name,
        "can_save_file": bool(config_path) and not is_demo,
        "copilot_adapter": copilot_ad,
        "advisor_adapter": copilot_ad,
        "vendors": vendors_out,
        "slot_validation": slot_check,
        "device_sessions": sessions,
    }


def _toml_str(value: str) -> str:
    return json.dumps(str(value), ensure_ascii=False)


def _toml_str_list(items: Sequence[str]) -> str:
    return "[" + ", ".join(_toml_str(x) for x in items) + "]"


def _format_role_sections(
    builders: Sequence[AgentSpec],
    judges: Sequence[AgentSpec],
    copilot: Optional[Mapping[str, Any]],
) -> str:
    lines: List[str] = []
    if copilot and copilot.get("adapter"):
        lines.append("[advisor]")
        lines.append(f'adapter = {_toml_str(str(copilot["adapter"]))}')
        cp_dirs = list(copilot.get("profile_dirs") or ([copilot["profile_dir"]] if copilot.get("profile_dir") else []))
        if len(cp_dirs) > 1:
            lines.append(f"profile_dirs = {_toml_str_list(cp_dirs)}")
        elif cp_dirs:
            lines.append(f"profile_dir = {_toml_str(cp_dirs[0])}")
        if copilot.get("model"):
            lines.append(f'model = {_toml_str(str(copilot["model"]))}')
        if copilot.get("reasoning_effort"):
            lines.append(f'reasoning_effort = {_toml_str(str(copilot["reasoning_effort"]))}')
        lines.append("")

    for spec in builders:
        lines.append("[[builders]]")
        lines.append(f"id = {_toml_str(spec.id)}")
        lines.append(f"adapter = {_toml_str(spec.adapter)}")
        if len(spec.profile_dirs) > 1:
            lines.append(f"profile_dirs = {_toml_str_list(spec.profile_dirs)}")
        else:
            lines.append(f"profile_dir = {_toml_str(spec.profile_dir)}")
        if spec.model:
            lines.append(f"model = {_toml_str(spec.model)}")
        if spec.reasoning_effort:
            lines.append(f"reasoning_effort = {_toml_str(spec.reasoning_effort)}")
        if spec.binary:
            lines.append(f"binary = {_toml_str(spec.binary)}")
        if spec.custom_args:
            lines.append(f"custom_args = {_toml_str_list(spec.custom_args)}")
        lines.append("")

    for spec in judges:
        lines.append("[[judges]]")
        lines.append(f"id = {_toml_str(spec.id)}")
        lines.append(f"adapter = {_toml_str(spec.adapter)}")
        if len(spec.profile_dirs) > 1:
            lines.append(f"profile_dirs = {_toml_str_list(spec.profile_dirs)}")
        else:
            lines.append(f"profile_dir = {_toml_str(spec.profile_dir)}")
        if spec.model:
            lines.append(f"model = {_toml_str(spec.model)}")
        if spec.reasoning_effort:
            lines.append(f"reasoning_effort = {_toml_str(spec.reasoning_effort)}")
        if spec.focus:
            lines.append(f"focus = {_toml_str(spec.focus)}")
        if spec.binary:
            lines.append(f"binary = {_toml_str(spec.binary)}")
        if spec.custom_args:
            lines.append(f"custom_args = {_toml_str_list(spec.custom_args)}")
        lines.append("")

    return "\n".join(lines).rstrip() + ("\n" if lines else "")


def _section_root_name(header_token: str) -> str:
    inner = header_token.strip()
    if inner.startswith("[[") and inner.endswith("]]"):
        inner = inner[2:-2]
    elif inner.startswith("[") and inner.endswith("]"):
        inner = inner[1:-1]
    return inner.strip().split(".", 1)[0].strip().strip("\"'").lower()


def strip_role_sections(toml_text: str) -> str:
    """Remove `[advisor]`, `[[builders]]`, and `[[judges]]` blocks while preserving all other TOML."""
    if not toml_text.strip():
        return ""
    kept: List[str] = []
    skipping = False
    in_multiline: Optional[str] = None
    for line in toml_text.splitlines(keepends=True):
        if in_multiline is not None:
            if not skipping:
                kept.append(line)
            if in_multiline in line:
                in_multiline = None
            continue
        m = _TABLE_HEADER_RE.match(line)
        if m:
            root = _section_root_name(m.group(1))
            skipping = root in {"builders", "judges", "copilot", "advisor"}
            if not skipping:
                kept.append(line)
            continue
        for delim in ('"""', "'''"):
            if line.count(delim) % 2 == 1:
                in_multiline = delim
                break
        if not skipping:
            kept.append(line)
    # Trim trailing whitespace/comment dividers left solely by removed trailing role sections
    body = "".join(kept).rstrip()
    return (body + "\n\n") if body else ""


def update_foundry_toml_roles(
    existing_toml: str,
    *,
    builders: Sequence[AgentSpec],
    judges: Sequence[AgentSpec],
    copilot: Optional[Mapping[str, Any]],
) -> str:
    """Return a valid TOML document updating only `[advisor]`, `[[builders]]`, and `[[judges]]`."""
    if existing_toml.strip():
        tomllib.loads(existing_toml)
    preserved = strip_role_sections(existing_toml)
    roles_block = _format_role_sections(builders, judges, copilot)
    merged = (preserved + roles_block).rstrip() + "\n"
    # Mandatory round-trip validation before writing to disk
    tomllib.loads(merged)
    return merged


def build_roles_from_payload(
    payload: Mapping[str, Any],
    *,
    judge_backend: str,
    existing_builders: Sequence[AgentSpec] = (),
    existing_judges: Sequence[AgentSpec] = (),
    existing_copilot: Optional[Mapping[str, Any]] = None,
    profiles_root: Optional[pathlib.Path] = None,
    home_dir: Optional[pathlib.Path] = None,
) -> Tuple[List[AgentSpec], List[AgentSpec], Optional[Dict[str, Any]]]:
    """Validate and construct `(builders, judges, copilot_dict)` from `/api/accounts/save` payload."""
    raw_vendors = payload.get("vendors")
    if not isinstance(raw_vendors, list) or not raw_vendors:
        raise ValueError("Expected a non-empty `vendors` list.")

    eff_home = (home_dir or pathlib.Path.home()).expanduser().resolve()
    eff_proot = (profiles_root or (eff_home / ".darkbox-profiles")).expanduser().resolve()
    base_disp = _display_path(eff_proot, eff_home).rstrip("/")

    custom_builders = [s for s in existing_builders if s.adapter.strip().lower() not in SUPPORTED_ADAPTERS]
    custom_judges = [s for s in existing_judges if s.adapter.strip().lower() not in SUPPORTED_ADAPTERS]

    has_explicit_copilot = "copilot_adapter" in payload or "advisor_adapter" in payload
    explicit_copilot = payload.get("advisor_adapter", payload.get("copilot_adapter"))
    copilot_adapter = str(explicit_copilot).strip().lower() if isinstance(explicit_copilot, str) else ""

    new_builders: List[AgentSpec] = []
    new_judges: List[AgentSpec] = []
    copilot_cfg: Optional[Dict[str, Any]] = None
    seen_adapters: set[str] = set()
    owners: Dict[pathlib.Path, Tuple[str, str, bool]] = {}

    def reserve_profile(raw: str, owner_label: str, *, role_group: str, is_primary: bool) -> None:
        if raw == "~" or raw.startswith("~/"):
            path = eff_home / raw[2:]
        else:
            path = pathlib.Path(raw)
        try:
            resolved = path.expanduser().resolve()
        except (OSError, RuntimeError) as exc:
            raise ValueError(f"Cannot resolve the selected {owner_label} profile.") from exc
        for other, (other_label, other_group, other_primary) in owners.items():
            if not (resolved.is_relative_to(other) or other.is_relative_to(resolved)):
                continue
            if other_group != role_group:
                raise ValueError(f"Choose separate profile folders for {other_label} and {owner_label}, including backups.")
            # Within the same role group, multiple active peers may share the exact same
            # Backup (failover) slot, but Primary profiles must NEVER overlap or nest.
            if is_primary or other_primary or resolved != other:
                if other_label != owner_label:
                    raise ValueError(f"Choose separate profile folders for {other_label} and {owner_label}, including backups.")
        if resolved not in owners or is_primary:
            owners[resolved] = (owner_label, role_group, is_primary)

    for entry in raw_vendors:
        if not isinstance(entry, Mapping):
            raise ValueError("Each vendor entry must be an object.")
        ad = str(entry.get("adapter") or "").strip().lower()
        if ad not in SUPPORTED_ADAPTERS:
            raise ValueError(f"Unsupported adapter: {ad!r}")
        if ad in seen_adapters:
            raise ValueError(f"Duplicate adapter entry: {ad!r}")
        seen_adapters.add(ad)

        meta = VENDOR_META[ad]
        raw_slots = entry.get("profile_dirs")
        if raw_slots is None and entry.get("profile_dir"):
            raw_slots = [entry["profile_dir"]]
        slots: List[str] = []
        if isinstance(raw_slots, list):
            for s in raw_slots:
                clean = _validate_slot_string(str(s))
                if clean not in slots:
                    slots.append(clean)
        if not slots:
            slots = [f"{base_disp}/{ad}-main"]

        model = str(entry.get("model") or "").strip() or str(meta["default_model"])
        effort = str(entry.get("reasoning_effort") or "").strip()
        focus = str(entry.get("focus") or "").strip() or str(meta["focus"])

        raw_assignments = entry.get("slot_assignments")
        use_explicit_slots = isinstance(raw_assignments, Mapping) and (
            entry.get("assignment_mode") == "per_slot" or "role_profiles" not in entry
        )
        if use_explicit_slots:
            valid_assigns = frozenset({
                "", "off", "builder_primary", "builder_backup",
                "judge_primary", "judge_backup", "advisor", "advisor_backup",
            })
            norm_assign: Dict[str, str] = {}
            for k, v in raw_assignments.items():
                sk = _validate_slot_string(str(k))
                sv = str(v or "").strip().lower()
                if sv == "off":
                    sv = ""
                if sv not in valid_assigns:
                    raise ValueError(f"Invalid slot role assignment {sv!r} for {ad}.")
                if sk not in slots:
                    raise ValueError(f"Assigned slot {sk!r} is not listed under {ad} profile_dirs.")
                norm_assign[sk] = sv

            b_prim = [p for p in slots if norm_assign.get(p) == "builder_primary"]
            b_back = [p for p in slots if norm_assign.get(p) == "builder_backup"]
            j_prim = [p for p in slots if norm_assign.get(p) == "judge_primary"]
            j_back = [p for p in slots if norm_assign.get(p) == "judge_backup"]
            a_prim = [p for p in slots if norm_assign.get(p) == "advisor"]
            a_back = [p for p in slots if norm_assign.get(p) == "advisor_backup"]

            if b_back and not b_prim:
                raise ValueError(f"Select at least one Primary Builder account for {ad} before adding a Backup.")
            if j_back and not j_prim:
                raise ValueError(f"Select at least one Primary Judge account for {ad} before adding a Backup.")
            if a_back and not a_prim:
                raise ValueError(f"Select an Advisor account for {ad} before adding an Advisor Backup.")
            if len(a_prim) > 1:
                raise ValueError(f"Select at most one Command Advisor profile for {ad}.")
            if j_prim and judge_backend == "host" and ad in UNSAFE_ZONE2_ADAPTERS:
                raise ValueError(
                    "OpenCode has no verified native read-only CLI flag and cannot be assigned as a Host Zone 2 Judge."
                )

            def _build_from_explicit(role: str, primaries: List[str], backups: List[str], existing: Sequence[AgentSpec]) -> List[AgentSpec]:
                if not primaries:
                    return []
                peers = [spec for spec in existing if spec.adapter.strip().lower() == ad]
                by_first = {_display_path(spec.profile_dirs[0], eff_home): spec for spec in peers if spec.profile_dirs}
                # The flat dropdown list loses both membership and failover order.
                # Keep each surviving primary's ordered pool, then share only
                # backups with no remaining owner in this vendor and role.
                retained = {}
                for primary in primaries:
                    peer = by_first.get(primary)
                    previous = [_display_path(path, eff_home) for path in peer.profile_dirs[1:]] if peer else []
                    retained[primary] = [path for path in previous if path in backups]
                assigned = {path for pool in retained.values() for path in pool}
                shared = [path for path in backups if path not in assigned]
                prefix = "Agent" if role == "builder" else "Judge"
                cap = ad.capitalize()
                used_ids: set[str] = set()
                out_specs: List[AgentSpec] = []
                seq = 1
                for p in primaries:
                    group = [p, *retained[p], *shared]
                    matched = by_first.get(p)
                    if matched is not None and matched.id not in used_ids:
                        new_id = matched.id
                        if len(primaries) > 1 and new_id == f"{prefix}-{cap}":
                            new_id = f"{prefix}-{cap}-1"
                        elif len(primaries) == 1 and new_id == f"{prefix}-{cap}-1":
                            new_id = f"{prefix}-{cap}"
                        used_ids.add(new_id)
                        out_specs.append(replace(matched, id=new_id, profile_dirs=group))
                    else:
                        if len(primaries) == 1 and f"{prefix}-{cap}" not in used_ids:
                            new_id = f"{prefix}-{cap}"
                        else:
                            while f"{prefix}-{cap}-{seq}" in used_ids:
                                seq += 1
                            new_id = f"{prefix}-{cap}-{seq}"
                        used_ids.add(new_id)
                        out_specs.append(AgentSpec(
                            id=new_id, adapter=ad, profile_dirs=group, model=model,
                            reasoning_effort=effort, focus=focus if role == "judge" else "",
                        ))
                return out_specs

            if a_prim:
                if ad not in COPILOT_ADAPTERS:
                    raise ValueError(f"Adapter {ad!r} is not supported for Command Advisor.")
                if copilot_cfg is not None:
                    raise ValueError("Select at most one Command Advisor adapter.")
                copilot_cfg = {
                    "adapter": ad,
                    "profile_dirs": [a_prim[0], *a_back],
                    "model": model,
                }
                if effort:
                    copilot_cfg["reasoning_effort"] = effort
                if existing_copilot and existing_copilot.get("adapter") == ad:
                    for key in ("model", "reasoning_effort"):
                        if key in existing_copilot:
                            copilot_cfg[key] = existing_copilot[key]
                        else:
                            copilot_cfg.pop(key, None)
            new_builders.extend(_build_from_explicit("builder", b_prim, b_back, existing_builders))
            new_judges.extend(_build_from_explicit("judge", j_prim, j_back, existing_judges))
            continue

        roles = entry.get("roles") if isinstance(entry.get("roles"), Mapping) else entry
        is_builder = bool(roles.get("builder"))
        is_judge = bool(roles.get("judge"))
        is_copilot = (copilot_adapter == ad) if has_explicit_copilot else bool(roles.get("advisor", roles.get("copilot")))

        # Older clients send one common pool. The wizard can narrow each role
        # independently, retaining the failover order for that role.
        pools = entry.get("role_profiles")
        if isinstance(pools, Mapping) and "advisor" in pools:
            pools = {**pools, "copilot": pools["advisor"]}
        raw_peer_counts = entry.get("peer_counts")

        def requested_peer_count(role: str) -> Optional[int]:
            if not isinstance(raw_peer_counts, Mapping) or role not in raw_peer_counts:
                return None
            val = raw_peer_counts[role]
            if val is None:
                return None
            if isinstance(val, bool) or not isinstance(val, int):
                raise ValueError(f"Invalid peer count for {ad} {role}.")
            if val == 0:
                return None
            if val < 1 or val > 16:
                raise ValueError(f"Parallel {role} count for {ad} must be between 1 and 16.")
            return val

        def selected(role: str) -> List[str]:
            if pools is None:
                return list(slots)
            values = pools.get(role) if isinstance(pools, Mapping) else None
            if not isinstance(values, list) or not values or any(p not in slots for p in values):
                raise ValueError(f"Select at least one listed {ad} profile for {role}.")
            return list(dict.fromkeys(values))

        def assign_peers(role: str, existing: Sequence[AgentSpec]) -> List[AgentSpec]:
            paths = selected(role)
            peers = [spec for spec in existing if spec.adapter.strip().lower() == ad]
            prefix = "Agent" if role == "builder" else "Judge"
            cap = ad.capitalize()
            req_count = requested_peer_count(role)
            if req_count is not None:
                if req_count > len(paths):
                    raise ValueError(
                        f"Select at least {req_count} separate {ad} profiles to run {req_count} parallel {role}s."
                    )
                target_count = req_count
            else:
                target_count = min(len(peers), len(paths)) if peers else 1

            if target_count == 1:
                if not peers:
                    return [AgentSpec(id=f"{prefix}-{cap}", adapter=ad,
                                      profile_dirs=paths, model=model, reasoning_effort=effort,
                                      focus=focus if role == "judge" else "")]
                peer = peers[0]
                new_id = f"{prefix}-{cap}" if (len(peers) > 1 and peer.id == f"{prefix}-{cap}-1") else peer.id
                if pools is None and len(peers) == 1:
                    return [replace(peer, id=new_id, profile_dirs=paths, model=model, reasoning_effort=effort,
                                    focus=focus if role == "judge" else peer.focus)]
                return [replace(peer, id=new_id, profile_dirs=paths)]

            # target_count > 1: build or preserve distinct same-vendor parallel peers.
            kept_peers: List[AgentSpec] = list(peers[:target_count])
            if len(kept_peers) == 1 and kept_peers[0].id == f"{prefix}-{cap}":
                kept_peers[0] = replace(kept_peers[0], id=f"{prefix}-{cap}-1")
            used_ids = {p.id for p in kept_peers}
            new_ids: List[str] = []
            seq = 1
            while len(kept_peers) + len(new_ids) < target_count:
                while f"{prefix}-{cap}-{seq}" in used_ids:
                    seq += 1
                new_id = f"{prefix}-{cap}-{seq}"
                used_ids.add(new_id)
                new_ids.append(new_id)

            old_lists = [[_display_path(x, eff_home) for x in peer.profile_dirs] for peer in kept_peers]
            old_lists.extend([] for _ in new_ids)
            groups: List[List[str]] = [[] for _ in range(target_count)]
            claimed: set[str] = set()
            for idx, old_paths in enumerate(old_lists):
                for p in old_paths:
                    if p in paths and p not in claimed:
                        groups[idx].append(p)
                        claimed.add(p)
                        break
            for idx in range(target_count):
                if not groups[idx]:
                    for p in paths:
                        if p not in claimed:
                            groups[idx].append(p)
                            claimed.add(p)
                            break
            for idx, old_paths in enumerate(old_lists):
                for p in old_paths:
                    if p in paths and p not in claimed:
                        groups[idx].append(p)
                        claimed.add(p)
            rr = 0
            for p in paths:
                if p not in claimed:
                    groups[rr % len(groups)].append(p)
                    claimed.add(p)
                    rr += 1
            built: List[AgentSpec] = [
                replace(peer, profile_dirs=group)
                for peer, group in zip(kept_peers, groups[:len(kept_peers)])
            ]
            for new_id, group in zip(new_ids, groups[len(kept_peers):]):
                built.append(AgentSpec(
                    id=new_id, adapter=ad, profile_dirs=group, model=model,
                    reasoning_effort=effort, focus=focus if role == "judge" else "",
                ))
            return built

        if is_judge and judge_backend == "host" and ad in UNSAFE_ZONE2_ADAPTERS:
            raise ValueError(
                "OpenCode has no verified native read-only CLI flag and cannot be assigned as a Host Zone 2 Judge."
            )
        if is_copilot:
            if ad not in COPILOT_ADAPTERS:
                raise ValueError(f"Adapter {ad!r} is not supported for Command Advisor.")
            if copilot_cfg is not None:
                raise ValueError("Select at most one Command Advisor adapter.")
            copilot_cfg = {
                "adapter": ad,
                "profile_dirs": selected("copilot"),
                "model": model,
            }
            if effort:
                copilot_cfg["reasoning_effort"] = effort

            if pools is not None and existing_copilot and existing_copilot.get("adapter") == ad:
                for key in ("model", "reasoning_effort"):
                    if key in existing_copilot:
                        copilot_cfg[key] = existing_copilot[key]
                    else:
                        copilot_cfg.pop(key, None)

        if is_builder:
            new_builders.extend(assign_peers("builder", existing_builders))
        if is_judge:
            new_judges.extend(assign_peers("judge", existing_judges))

    if copilot_adapter and copilot_adapter not in COPILOT_ADAPTERS:
        raise ValueError(f"Adapter {copilot_adapter!r} is not supported for Command Advisor.")

    new_builders.extend(custom_builders)
    new_judges.extend(custom_judges)
    for role, peers in (("Builder", new_builders), ("Judge", new_judges)):
        for peer in peers:
            owner = f"{role} ({peer.id})" if len(peers) > 1 else role
            for idx, path in enumerate(peer.profile_dirs):
                reserve_profile(path, owner, role_group=role, is_primary=(idx == 0))
    if copilot_cfg:
        for idx, path in enumerate(copilot_cfg["profile_dirs"]):
            reserve_profile(path, "Command Advisor", role_group="Command Advisor", is_primary=(idx == 0))
    return new_builders, new_judges, copilot_cfg


def write_toml_atomic(config_path: pathlib.Path, content: str) -> None:
    """Atomically write validated TOML with Windows-safe retry on transient PermissionError."""
    tomllib.loads(content)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    with _SAVE_LOCK:
        tmp_path: Optional[pathlib.Path] = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=config_path.parent,
                mode="w",
                encoding="utf-8",
                prefix=".foundry-toml-",
                suffix=".tmp",
                delete=False,
            ) as fh:
                fh.write(content)
                tmp_path = pathlib.Path(fh.name)
            for attempt in range(8):
                try:
                    os.replace(tmp_path, config_path)
                    tmp_path = None
                    return
                except PermissionError:
                    if attempt == 7:
                        raise
                    time.sleep(0.015 * (attempt + 1))
        finally:
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass

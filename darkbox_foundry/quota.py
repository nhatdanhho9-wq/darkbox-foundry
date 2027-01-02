"""Quota telemetry. Live reads stay on local files. Relay probes are explicit and secret-free."""
from __future__ import annotations

import datetime as dt
import http.client
import ipaddress
import json
import math
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import tomllib
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit


def unavailable():
    return dict(source="unavailable", five_hour_remaining_pct=None, weekly_remaining_pct=None,
                five_hour_resets_at=None, weekly_resets_at=None, total_tokens=None,
                resets_at=None, cooldown_resets_at=None, turns=0, elapsed_sec=0, started_at=None,
                remaining_tokens=None, tokens_used=None, token_limit=None, balance_tokens=None,
                expires_at=None, min_reserve_tokens=None, token_remaining_pct=None,
                balance_label_en=None, balance_label_vi=None)


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _epoch(value):
    if isinstance(value, str):
        raw = value.strip()
        if raw and ("T" in raw or "-" in raw):
            try:
                ts = dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
                return int(ts) if 0 < ts < 253402300800 else None
            except ValueError:
                pass
    n = _number(value)
    return int(n) if n is not None and 0 < n < 253402300800 else None


def _window(out, name, pct, reset):
    out[name + "_resets_at"] = _epoch(reset)
    if pct is not None:
        out[name + "_remaining_pct"] = round(max(0., min(100., pct)), 1)


def _tail_lines(stream):
    """Read backwards in blocks, dropping oversized lines such as image payloads."""
    pos = stream.seek(0, 2)
    partial = b""
    while pos:
        size = min(pos, 65536)
        pos -= size
        stream.seek(pos)
        lines = stream.read(size).split(b"\n")
        if partial is not None:
            lines[-1] += partial
        if len(lines) > 1:
            if partial is not None:
                yield lines[-1]
            yield from reversed(lines[1:-1])
            partial = lines[0]
        elif partial is not None:
            partial = lines[0]
        if partial and len(partial) > 1024 * 1024:
            partial = None
    if partial:
        yield partial


def _obj(value):
    return value if isinstance(value, dict) else {}


def _has_window(row):
    # A reset-only update supersedes older percentages. Keep its real countdown.
    return (row["source"] == "codex" or row["five_hour_resets_at"] is not None
            or row["weekly_resets_at"] is not None)


@lru_cache(maxsize=128)
def _session(path, mtime_ns, size):
    # Keyed by file revision. Never cache CLI output, prompts or account metadata.
    out = unavailable()
    with path.open("rb") as stream:
        for line in _tail_lines(stream):
            if b"token_count" not in line:
                continue
            try:
                event = _obj(json.loads(line))
            except (ValueError, RecursionError):
                continue
            payload = _obj(event.get("payload"))
            if event.get("type") != "event_msg" or payload.get("type") != "token_count":
                continue
            usage = _obj(_obj(payload.get("info")).get("total_token_usage"))
            tokens = _number(usage.get("total_tokens"))
            if out["total_tokens"] is None and tokens is not None and tokens >= 0 and tokens.is_integer():
                out["total_tokens"] = int(tokens)
            limits = _obj(payload.get("rate_limits"))
            for key, minutes, name in (("primary", 300, "five_hour"), ("secondary", 10080, "weekly")):
                window = _obj(limits.get(key))
                if _number(window.get("window_minutes")) != minutes:
                    continue
                used = _number(window.get("used_percent"))
                _window(out, name, None if used is None else 100. - used, window.get("resets_at"))
                if used is not None:
                    out["source"] = "codex"
            if _has_window(out):
                break
    return out


_BALANCE_KEYS = ("remaining_tokens", "tokens_used", "token_limit", "balance_tokens", "min_reserve_tokens")
_RELAY_ALLOWED_SCHEMES = frozenset({"http", "https"})
_RELAY_MAX_BYTES = 65536


def _is_public_relay_ip(ip_obj) -> bool:
    """Return True only for globally routable public unicast IPv4/IPv6 addresses."""
    if isinstance(ip_obj, ipaddress.IPv6Address):
        if ip_obj.ipv4_mapped is not None:
            ip_obj = ip_obj.ipv4_mapped
        elif ip_obj.sixtofour is not None and not _is_public_relay_ip(ip_obj.sixtofour):
            return False
        elif ip_obj.teredo is not None:
            server_ip, client_ip = ip_obj.teredo
            if not (_is_public_relay_ip(server_ip) and _is_public_relay_ip(client_ip)):
                return False
    return bool(
        ip_obj.is_global
        and not ip_obj.is_private
        and not ip_obj.is_loopback
        and not ip_obj.is_link_local
        and not ip_obj.is_multicast
        and not ip_obj.is_reserved
        and not ip_obj.is_unspecified
    )


def validate_relay_url(url: str, *, allow_private: bool = False, resolve_fn=None) -> str:
    """Fail-closed SSRF guard for Codex custom relay URLs.

    Rejects non-http(s) schemes, embedded credentials, loopback/private/link-local/
    CGNAT/reserved IP literals, local hostnames, and DNS names resolving to any
    non-public address unless `allow_private=True` is explicitly opted in for tests.
    """
    raw = str(url or "").strip()
    if not raw or any(ch.isspace() or ord(ch) < 32 for ch in raw):
        raise ValueError("SSRF_BLOCKED: invalid relay URL")
    parsed = urlsplit(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in _RELAY_ALLOWED_SCHEMES:
        raise ValueError(f"SSRF_BLOCKED: unsupported relay scheme {scheme!r}")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("SSRF_BLOCKED: relay URL must not contain embedded credentials")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise ValueError("SSRF_BLOCKED: relay URL missing host")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("SSRF_BLOCKED: invalid relay port") from exc
    if port is not None and not (1 <= port <= 65535):
        raise ValueError("SSRF_BLOCKED: relay port out of range")

    if not allow_private:
        if host in ("localhost", "ip6-localhost", "ip6-loopback") or host.endswith(
            (".localhost", ".local", ".internal", ".home.arpa")
        ):
            raise ValueError("SSRF_BLOCKED: local relay hostname rejected")
        ip_literal = None
        try:
            ip_literal = ipaddress.ip_address(host)
        except ValueError:
            ip_literal = None
        if ip_literal is not None:
            if not _is_public_relay_ip(ip_literal):
                raise ValueError("SSRF_BLOCKED: non-public relay IP rejected")
        else:
            resolver = resolve_fn or socket.getaddrinfo
            try:
                infos = resolver(host, port or (443 if scheme == "https" else 80), type=socket.SOCK_STREAM)
            except OSError as exc:
                raise ValueError("SSRF_BLOCKED: unable to resolve relay host") from exc
            if not infos:
                raise ValueError("SSRF_BLOCKED: relay host resolved to no addresses")
            for info in infos:
                sockaddr = info[4]
                if not sockaddr:
                    raise ValueError("SSRF_BLOCKED: malformed DNS resolution entry")
                addr_str = str(sockaddr[0]).split("%", 1)[0]
                try:
                    resolved_ip = ipaddress.ip_address(addr_str)
                except ValueError as exc:
                    raise ValueError("SSRF_BLOCKED: invalid resolved relay IP") from exc
                if not _is_public_relay_ip(resolved_ip):
                    raise ValueError("SSRF_BLOCKED: relay host resolves to non-public IP")
    return raw


def _read_profile_auth_token(profile: Path, env_key: str = "") -> str:
    """Read an optional bearer/API key from `<profile>/auth.json` without logging it."""
    auth_path = profile / "auth.json"
    try:
        if profile.is_symlink() or auth_path.is_symlink() or not auth_path.is_file():
            return ""
        with auth_path.open("rb") as stream:
            raw = stream.read(262145)
        if len(raw) > 262144:
            return ""
        data = _obj(json.loads(raw))
    except (OSError, ValueError, RecursionError):
        return ""
    keys = []
    if env_key:
        keys.append(env_key)
    keys.extend((
        "OPENAI_API_KEY", "api_key", "experimental_bearer_token",
        "bearer_token", "access_token", "token",
    ))
    for k in keys:
        val = data.get(k)
        if isinstance(val, str) and val.strip():
            return val.strip()
    tokens = _obj(data.get("tokens"))
    for k in ("access_token", "api_key", "token"):
        val = tokens.get(k)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def detect_codex_relay_config(profile_dir):
    """Detect custom Codex `model_provider` relay config + token inside `<profile_dir>`.

    Internal helper only — callers MUST NEVER log, print, or serialize the returned token.
    """
    if not profile_dir:
        return None
    profile = Path(profile_dir).expanduser()
    cfg_path = profile / "config.toml"
    try:
        if profile.is_symlink() or cfg_path.is_symlink() or not cfg_path.is_file():
            return None
        with cfg_path.open("rb") as stream:
            raw = stream.read(262145)
        if len(raw) > 262144:
            return None
        data = tomllib.loads(raw.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    provider = data.get("model_provider")
    providers = data.get("model_providers")
    if not isinstance(provider, str) or not provider.strip() or not isinstance(providers, dict):
        return None
    section = providers.get(provider.strip())
    if not isinstance(section, dict):
        return None
    base_url = section.get("base_url")
    if not isinstance(base_url, str) or not base_url.strip():
        return None
    base_clean = base_url.strip().rstrip("/")
    explicit_usage = section.get("usage_url")
    if isinstance(explicit_usage, str) and explicit_usage.strip():
        usage_url = explicit_usage.strip()
    else:
        usage_url = base_clean if base_clean.endswith("/usage") else f"{base_clean}/usage"
    token = ""
    for key in ("experimental_bearer_token", "bearer_token", "api_key", "token"):
        val = section.get(key)
        if isinstance(val, str) and val.strip():
            token = val.strip()
            break
    if not token:
        env_key = str(section.get("env_key") or "").strip()
        token = _read_profile_auth_token(profile, env_key=env_key)
    if not token:
        return None
    return {
        "provider": provider.strip(),
        "base_url": base_clean,
        "usage_url": usage_url,
        "token": token,
    }


def has_codex_relay_config(profile_dir) -> bool:
    """Return True if `<profile_dir>` configures a custom Codex API relay (exposes no secrets)."""
    return detect_codex_relay_config(profile_dir) is not None


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Fail-closed redirect blocker so external relays cannot redirect onto internal IPs."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "Relay redirects disabled", headers, fp)


def _derive_remaining_tokens(counters):
    """Use the same reserve calculation for fresh probes and local snapshots."""
    if "remaining_tokens" in counters or "tokens_used" not in counters:
        return
    cap = counters.get("token_limit")
    if cap is None:
        cap = counters.get("balance_tokens")
    if cap is not None:
        counters["remaining_tokens"] = max(0, cap - counters["tokens_used"])


def _parse_relay_usage_payload(raw_data):
    """Extract strictly allowlisted numeric token balance counters + expires_at from relay JSON."""
    top = _obj(raw_data)
    if not top:
        return None
    candidates = [top]
    for subkey in ("data", "usage", "quota", "balance"):
        sub = top.get(subkey)
        if isinstance(sub, dict):
            candidates.append(sub)
    counters = {}
    expires_at = None
    for src in candidates:
        for key in _BALANCE_KEYS:
            if key in counters:
                continue
            val = _number(src.get(key))
            if val is not None and abs(val) <= 2**53 - 1:
                counters[key] = max(0, int(round(val)))
        if expires_at is None and "expires_at" in src:
            expires_at = _epoch(src.get("expires_at"))
    _derive_remaining_tokens(counters)
    if "remaining_tokens" not in counters and "tokens_used" not in counters:
        return None
    out = {"source": "relay", "updated_at": int(time.time()), **counters}
    if expires_at is not None:
        out["expires_at"] = expires_at
    return out


def _pinned_relay_opener(address):
    """Use the validated address for TCP and the original name for TLS and Host."""
    def connection_factory(cls):
        def connect(host, **kwargs):
            conn = cls(host, **kwargs)
            def dial(endpoint, timeout, source_address=None):
                return socket.create_connection((address, endpoint[1]), timeout, source_address)
            conn._create_connection = dial
            return conn
        return connect

    class DirectHTTP(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(connection_factory(http.client.HTTPConnection), req)

    class DirectHTTPS(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(connection_factory(http.client.HTTPSConnection), req)

    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirectHandler(),
                                       DirectHTTP(), DirectHTTPS())


def probe_codex_relay_quota(
    profile_dir,
    *,
    timeout_sec: float = 4.0,
    allow_private: bool = False,
    resolve_fn=None,
    opener=None,
):
    """Actively query `GET <base_url>/usage` for a custom Codex relay profile and update `quota_live.json`.

    Enforces SSRF validation (blocking private/loopback/non-http(s)/redirects unless `allow_private=True`),
    strips all secret/non-allowlisted fields, writes `<profile_dir>/quota_live.json` atomically, and falls
    back silently (`None`) on offline/network/parse errors without overwriting an existing valid cache.
    """
    prof = Path(profile_dir).expanduser()
    if prof.is_symlink() or not prof.is_dir():
        return None
    target = prof / "quota_live.json"
    if target.is_symlink():
        return None
    cfg = detect_codex_relay_config(prof)
    if cfg is None:
        return None
    try:
        addresses = []
        def resolve(*args, **kwargs):
            infos = (resolve_fn or socket.getaddrinfo)(*args, **kwargs)
            addresses.extend(row[4][0] for row in infos if row[4])
            return infos

        url = validate_relay_url(cfg["usage_url"], allow_private=allow_private, resolve_fn=resolve)
        parsed_url = urlsplit(url)
        if parsed_url.query or parsed_url.fragment or "%" in parsed_url.netloc or "\\" in parsed_url.netloc:
            return None
        address = addresses[0] if addresses else parsed_url.hostname.rstrip(".")
    except (ValueError, OSError):
        return None

    if not cfg["token"].isascii() or any(ord(ch) < 33 or ord(ch) == 127 for ch in cfg["token"]):
        return None
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Bearer {cfg['token']}",
            "Accept": "application/json",
            "User-Agent": "DarkBox-Foundry",
        },
    )
    opener = opener or _pinned_relay_opener(address)
    eff_timeout = max(0.5, min(15.0, float(timeout_sec)))
    try:
        with opener.open(req, timeout=eff_timeout) as resp:
            status = getattr(resp, "status", 200)
            if status != 200:
                return None
            raw = resp.read(_RELAY_MAX_BYTES + 1)
        if len(raw) > _RELAY_MAX_BYTES:
            return None
        parsed = _parse_relay_usage_payload(json.loads(raw.decode("utf-8")))
        if parsed is None:
            return None
        _atomic_write_json(target, parsed)
        return parsed
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        return None


def _read_token_balance(profile):
    """Read only numeric counters. No config or network access on the HUD path."""
    path = profile / "quota_live.json"
    try:
        if profile.is_symlink() or path.is_symlink() or not path.is_file():
            return {}
        with path.open("rb") as stream:
            raw = stream.read(_RELAY_MAX_BYTES + 1)
        if len(raw) > _RELAY_MAX_BYTES:
            return {}
        data = _obj(json.loads(raw))
    except (OSError, ValueError, RecursionError):
        return {}
    counters = {}
    for key in _BALANCE_KEYS:
        value = _number(data.get(key))
        if value is not None and value.is_integer() and abs(value) <= 2**53 - 1:
            counters[key] = max(0, int(value))
    _derive_remaining_tokens(counters)
    if "remaining_tokens" not in counters and "tokens_used" not in counters:
        return {}
    return dict(counters, expires_at=_epoch(data.get("expires_at")), source="relay")


def _is_token_mode(row):
    """Token balance applies only when the profile has no 5h/7d window."""
    if not isinstance(row, dict):
        return False
    if row.get("remaining_tokens") is None and row.get("tokens_used") is None:
        return False
    if row.get("five_hour_remaining_pct") is not None or row.get("weekly_remaining_pct") is not None:
        return False
    if row.get("five_hour_resets_at") is not None or row.get("weekly_resets_at") is not None:
        return False
    return True


def _token_pct(remaining, limit, balance):
    cap = limit if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0 else None
    if cap is None and isinstance(balance, int) and not isinstance(balance, bool) and balance > 0:
        cap = balance
    if cap is None or not isinstance(remaining, int) or isinstance(remaining, bool) or cap <= 0:
        return None
    return round(max(0.0, min(100.0, 100.0 * remaining / cap)), 1)


def format_token_amount(value):
    """Compact token count: 80000000 -> 80.0M. Missing values stay `--`."""
    if isinstance(value, bool) or value is None:
        return "--"
    try:
        n = float(value)
    except (TypeError, ValueError, OverflowError):
        return "--"
    if not math.isfinite(n) or n < 0:
        return "--"
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(int(round(n)))


def format_token_balance(remaining, used, lang="en"):
    left = format_token_amount(remaining)
    spent = format_token_amount(used)
    if str(lang or "en").lower().startswith("vi"):
        return f"Còn {left} · Dùng {spent}"
    return f"{left} left · {spent} used"


def _decorate_token_row(row):
    if not _is_token_mode(row):
        row["token_remaining_pct"] = None
        row["balance_label_en"] = None
        row["balance_label_vi"] = None
        return row
    row["token_remaining_pct"] = _token_pct(row.get("remaining_tokens"), row.get("token_limit"), row.get("balance_tokens"))
    row["balance_label_en"] = format_token_balance(row.get("remaining_tokens"), row.get("tokens_used"), "en")
    row["balance_label_vi"] = format_token_balance(row.get("remaining_tokens"), row.get("tokens_used"), "vi")
    if row.get("source") in (None, "", "unavailable"):
        row["source"] = "relay"
    return row


def _apply_relay_cache(row, profile):
    """Overlay the atomic token cache only when the session has no 5h/7d window."""
    if _has_window(row):
        return row
    balance = _read_token_balance(profile)
    if not balance:
        return row
    merged = {**row, **balance}
    if row.get("total_tokens") is not None:
        merged["total_tokens"] = row["total_tokens"]
    return _decorate_token_row(merged)


def _read_codex_window_cache(profile: Path):
    """Read optional 5h/7d window snapshot written by `probe_codex_rate_limits` (`quota_live.json`)."""
    path = profile / "quota_live.json"
    out = unavailable()
    try:
        if profile.is_symlink() or path.is_symlink() or not path.is_file():
            return out
        mtime = int(path.stat().st_mtime)
        with path.open("rb") as stream:
            data = _obj(json.loads(stream.read(65537)))
    except (OSError, ValueError, RecursionError):
        return out
    if str(data.get("source") or "").strip().lower() == "relay":
        return out
    for key, name in (("h5", "five_hour"), ("week", "weekly")):
        pct = _number(data.get(key + "_pct"))
        _window(out, name, pct, data.get(key + "_reset"))
        if pct is not None:
            out["source"] = "codex"
    if not _has_window(out):
        return unavailable()
    out["updated_at"] = _epoch(data.get("updated_at")) or mtime
    return out


def read_codex_quota(codex_home=None):
    """Use the effective CODEX_HOME, defaulting to the CLI's home for standalone calls.

    Session 5h/7d windows and live `codex app-server` window caches are compared by
    freshest `updated_at`. Relay token numbers stay in `quota_live.json` without network calls.
    """
    profile = Path(codex_home or os.environ.get("CODEX_HOME") or "~/.codex").expanduser()
    root = profile / "sessions"
    files = []
    result = unavailable()
    session_row = None
    if not root.is_symlink():
        for base, _, names in os.walk(root, followlinks=False):
            for name in names:
                if not name.endswith(".jsonl"):
                    continue
                path = Path(base) / name
                try:
                    if path.is_file() and not path.is_symlink():
                        stat = path.stat()
                        files.append((stat.st_mtime_ns, path, stat.st_size))
                except OSError:
                    continue
        for stamp, path, size in sorted(files, reverse=True):
            try:
                row = _session(path, stamp, size)
            except OSError:
                continue
            if result["total_tokens"] is None:
                result["total_tokens"] = row["total_tokens"]
            if _has_window(row):
                session_row = dict(row, total_tokens=result["total_tokens"], updated_at=int(stamp // 1_000_000_000))
                break

    cached_win = _read_codex_window_cache(profile)
    if session_row is not None and _has_window(cached_win):
        if int(cached_win.get("updated_at") or 0) > int(session_row.get("updated_at") or 0):
            return dict(cached_win, total_tokens=session_row.get("total_tokens"))
        return session_row
    if session_row is not None:
        return session_row
    if _has_window(cached_win):
        return dict(cached_win, total_tokens=result["total_tokens"])
    return _apply_relay_cache(result, profile)


def probe_codex_rate_limits(profile_dir, *, binary="codex", timeout_sec: float = 8.0):
    """Query official Codex 5h/7d rate limits via `codex app-server` JSON-RPC (0 LLM tokens).

    Skips custom relay profiles (which use `probe_codex_relay_quota`). Atomically writes
    `<profile_dir>/quota_live.json` on success or returns `None` when unavailable.
    """
    prof = Path(profile_dir).expanduser()
    if prof.is_symlink() or not prof.is_dir() or has_codex_relay_config(prof):
        return None
    target = prof / "quota_live.json"
    if target.is_symlink():
        return None
    resolved = prof.resolve()
    env = dict(os.environ, HOME=str(resolved), CODEX_HOME=str(resolved), NO_COLOR="1")
    if os.name == "nt":
        env["USERPROFILE"] = str(resolved)
    proc = None
    try:
        proc = subprocess.Popen(
            [binary, "app-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=tempfile.gettempdir(),
            env=env,
        )
        found: dict = {}
        done = threading.Event()

        def _reader() -> None:
            stream = proc.stdout
            if stream is None:
                done.set()
                return
            try:
                for raw in stream:
                    line = raw.strip()
                    if not line or not line.startswith("{"):
                        continue
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(msg, dict) and msg.get("id") == 2:
                        found["msg"] = msg
                        done.set()
                        return
            except OSError:
                pass
            finally:
                done.set()

        t = threading.Thread(target=_reader, daemon=True)
        t.start()
        assert proc.stdin is not None
        for req in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"clientInfo": {"name": "darkbox-foundry", "version": "0.4.7"}}},
            {"jsonrpc": "2.0", "method": "initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "account/rateLimits/read", "params": {}},
        ):
            proc.stdin.write(json.dumps(req) + "\n")
            proc.stdin.flush()
        done.wait(timeout=max(2.0, float(timeout_sec)))
    except (OSError, ValueError):
        return None
    finally:
        if proc is not None:
            try:
                if proc.stdin is not None:
                    proc.stdin.close()
            except OSError:
                pass
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            try:
                if proc.stdout is not None:
                    proc.stdout.close()
            except OSError:
                pass

    msg = _obj(found.get("msg"))
    result = _obj(msg.get("result"))
    rl = _obj(result.get("rateLimits"))
    if not rl:
        by_id = _obj(result.get("rateLimitsByLimitId"))
        rl = _obj(by_id.get("codex")) or next((_obj(v) for v in by_id.values() if isinstance(v, dict)), {})
    if not rl:
        return None
    payload: dict = {"source": "codex", "updated_at": int(time.time())}
    for key, prefix, mins in (("primary", "h5", 300), ("secondary", "week", 10080)):
        win = _obj(rl.get(key))
        wmins = _number(win.get("windowDurationMins"))
        if wmins is not None and int(round(wmins)) != mins:
            continue
        used = _number(win.get("usedPercent"))
        if used is not None:
            payload[f"{prefix}_pct"] = round(max(0.0, min(100.0, 100.0 - used)), 1)
        res_at = _epoch(win.get("resetsAt"))
        if res_at is not None:
            payload[f"{prefix}_reset"] = res_at
    if "h5_pct" not in payload and "week_pct" not in payload:
        return None
    plan = str(rl.get("planType") or "").strip()
    if plan:
        payload["subscription_tier"] = plan
    _atomic_write_json(target, payload)
    return payload


def probe_agy_usage(profile_dir, *, binary="agy", timeout_sec: float = 10.0):
    """Query official Antigravity (`agy`) 5h/7d quota via `agy usage --json` (0 LLM tokens).

    Atomically writes `<profile_dir>/quota_live.json` on success or returns `None`.
    """
    prof = Path(profile_dir).expanduser()
    if prof.is_symlink() or not prof.is_dir():
        return None
    target = prof / "quota_live.json"
    if target.is_symlink():
        return None
    resolved = prof.resolve()
    env = dict(os.environ, HOME=str(resolved), NO_COLOR="1")
    if os.name == "nt":
        env["USERPROFILE"] = str(resolved)
    try:
        res = subprocess.run(
            [binary, "usage", "--json"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=tempfile.gettempdir(),
            env=env,
            timeout=max(2.0, float(timeout_sec)),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0 or not res.stdout.strip():
        return None
    try:
        data = json.loads(res.stdout)
    except ValueError:
        return None
    groups = _obj(_obj(_obj(data).get("command")).get("data")).get("groups")
    if not isinstance(groups, list) or not groups:
        return None
    chosen = next(
        (g for g in groups if isinstance(g, dict) and "gemini" in str(g.get("name") or "").lower()),
        groups[0] if isinstance(groups[0], dict) else {},
    )
    buckets = chosen.get("buckets") if isinstance(chosen, dict) else None
    if not isinstance(buckets, list):
        return None
    payload: dict = {"source": "agy", "updated_at": int(time.time())}
    for b in buckets:
        if not isinstance(b, dict):
            continue
        win = str(b.get("window") or "").strip().lower()
        frac = _number(b.get("remaining_fraction"))
        if frac is None:
            continue
        pct = round(max(0.0, min(100.0, frac * 100.0 if frac <= 1.0 else frac)), 1)
        res_at = _epoch(b.get("reset_time"))
        if win == "5h":
            payload["h5_pct"] = pct
            if res_at is not None:
                payload["h5_reset"] = res_at
        elif win in ("weekly", "7d", "week"):
            payload["week_pct"] = pct
            if res_at is not None:
                payload["week_reset"] = res_at
    if "h5_pct" not in payload and "week_pct" not in payload:
        return None
    if payload.get("week_pct") == 0.0 and payload.get("week_reset"):
        payload["cooldown_resets_at"] = payload["week_reset"]
    elif payload.get("h5_pct") == 0.0 and payload.get("h5_reset"):
        payload["cooldown_resets_at"] = payload["h5_reset"]
    _atomic_write_json(target, payload)
    return payload


def probe_slot_quota(adapter: str, profile_dir, *, which_fn=shutil.which, timeout_sec: float = 8.0):
    """Unified zero-LLM-token quota probe for a single authenticated isolated profile slot."""
    ad = str(adapter or "").strip().lower()
    if ad == "grok":
        if os.name != "posix":
            return None
        binary = which_fn("grok")
        return probe_grok_billing(profile_dir, binary=binary, timeout_sec=timeout_sec) if binary else None
    if ad == "agy":
        binary = which_fn("agy")
        return probe_agy_usage(profile_dir, binary=binary, timeout_sec=timeout_sec) if binary else None
    if ad == "codex":
        if has_codex_relay_config(profile_dir):
            return probe_codex_relay_quota(profile_dir, timeout_sec=min(5.0, float(timeout_sec)))
        binary = which_fn("codex")
        return probe_codex_rate_limits(profile_dir, binary=binary, timeout_sec=timeout_sec) if binary else None
    return None


def read_agy_quota(profile_dir=None):
    out = unavailable()
    override = os.environ.get("FOUNDRY_AGY_QUOTA_FILE")
    if not override and not profile_dir:
        return out
    path = Path(override).expanduser() if override else Path(profile_dir).expanduser() / "quota_live.json"
    try:
        if path.is_symlink() or not path.is_file():
            return out
        mtime = int(path.stat().st_mtime)
        with path.open("rb") as stream:
            data = _obj(json.loads(stream.read(65537)))
    except (OSError, ValueError, RecursionError):
        return out
    for key, name in (("h5", "five_hour"), ("week", "weekly")):
        pct = _number(data.get(key + "_pct"))
        _window(out, name, pct, data.get(key + "_reset"))
        if pct is not None:
            out["source"] = "agy"
    reset = _epoch(data.get("cooldown_resets_at") or data.get("resets_at"))
    if reset and reset > time.time():
        out["resets_at"] = out["cooldown_resets_at"] = reset
    upd = _epoch(data.get("updated_at")) or mtime
    if out.get("source") != "unavailable":
        out["updated_at"] = upd
    return out


def read_grok_quota(profile_dir=None):
    """Read local Grok plan quota snapshot (`<profile>/quota_live.json` or `FOUNDRY_GROK_QUOTA_FILE`)."""
    out = unavailable()
    override = os.environ.get("FOUNDRY_GROK_QUOTA_FILE")
    if not override and not profile_dir:
        return out
    path = Path(override).expanduser() if override else Path(profile_dir).expanduser() / "quota_live.json"
    try:
        if path.is_symlink() or not path.is_file():
            return out
        mtime = int(path.stat().st_mtime)
        with path.open("rb") as stream:
            data = _obj(json.loads(stream.read(65537)))
    except (OSError, ValueError, RecursionError):
        return out
    for key, name in (("h5", "five_hour"), ("week", "weekly")):
        pct = _number(data.get(key + "_pct"))
        _window(out, name, pct, data.get(key + "_reset"))
        if pct is not None:
            out["source"] = "grok"
    if out["weekly_remaining_pct"] is None:
        used = _number(data.get("credit_usage_percent"))
        if used is None:
            used = _number(data.get("used_percent"))
        if used is not None:
            _window(out, "weekly", 100.0 - used, data.get("week_reset") or data.get("billing_period_end"))
            out["source"] = "grok"
    reset = _epoch(data.get("cooldown_resets_at") or data.get("resets_at"))
    if reset and reset > time.time():
        out["resets_at"] = out["cooldown_resets_at"] = reset
    upd = _epoch(data.get("updated_at")) or mtime
    if out.get("source") != "unavailable":
        out["updated_at"] = upd
    return out


_GROK_BILLING_RE = re.compile(r'received "ext_method" response:\s*(\{"config":\{.*?"creditUsagePercent".*)')


def probe_grok_billing(profile_dir, *, binary="grok", timeout_sec=10.0):
    """Query the official `grok` CLI startup billing snapshot without burning LLM tokens (POSIX only).

    Parses `x.ai/billing` from a temporary debug log and atomically writes `<profile>/quota_live.json`.
    Returns the parsed payload dict on success, or `None` when unsupported or unavailable.
    """
    if os.name != "posix":
        return None
    try:
        import fcntl
        import pty
        import select
        import struct
        import termios
    except ImportError:
        return None
    prof = Path(profile_dir).expanduser().resolve()
    if not prof.is_dir():
        return None
    fd, dbg_name = tempfile.mkstemp(prefix="foundry-grok-quota-", suffix=".log")
    os.close(fd)
    dbg_path = Path(dbg_name)
    master = None
    proc = None
    try:
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 120, 0, 0))
        env = dict(os.environ, HOME=str(prof), TERM="xterm-256color")
        proc = subprocess.Popen(
            [binary, "--no-memory", "--debug", "--debug-file", str(dbg_path)],
            stdin=slave, stdout=slave, stderr=slave, env=env, cwd=tempfile.gettempdir(), close_fds=True,
        )
        os.close(slave)
        deadline = time.monotonic() + max(2.0, float(timeout_sec))
        found = None
        while time.monotonic() < deadline:
            r, _, _ = select.select([master], [], [], 0.2)
            if r:
                try:
                    chunk = os.read(master, 8192)
                    if b"\x1b[6n" in chunk:
                        os.write(master, b"\x1b[1;1R")
                except OSError:
                    break
            if dbg_path.is_file():
                try:
                    text = dbg_path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    text = ""
                for m in _GROK_BILLING_RE.finditer(text):
                    try:
                        parsed = json.loads(m.group(1))
                    except ValueError:
                        continue
                    cfg = _obj(parsed.get("config"))
                    used = _number(cfg.get("creditUsagePercent"))
                    if used is not None:
                        period = _obj(cfg.get("currentPeriod"))
                        end_raw = period.get("end") or cfg.get("billingPeriodEnd")
                        found = {
                            "week_pct": round(max(0.0, min(100.0, 100.0 - used)), 1),
                            "used_percent": round(max(0.0, min(100.0, used)), 1),
                            "week_reset": _epoch(end_raw),
                            "period_type": str(period.get("type") or "USAGE_PERIOD_TYPE_WEEKLY"),
                            "subscription_tier": str(parsed.get("subscription_tier") or ""),
                            "updated_at": int(time.time()),
                        }
                        if found["week_pct"] <= 0.0 and found["week_reset"]:
                            found["cooldown_resets_at"] = found["week_reset"]
                        break
            if found is not None:
                break
        if found is None:
            return None
        target = prof / "quota_live.json"
        tmp = prof / ".quota_live.json.tmp"
        tmp.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")
        tmp.replace(target)
        return found
    except (OSError, ValueError):
        return None
    finally:
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if master is not None:
            try:
                os.close(master)
            except OSError:
                pass
        dbg_path.unlink(missing_ok=True)


_RETRY = re.compile(r"\b(?:resets?|try again|retry)\s+in\s+", re.I)
_UNIT = re.compile(r"(\d{1,8}(?:\.\d+)?)\s*(days?|d|hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)(?![a-z])"
                   r"(?:[\s,]*(?:and\s+)?)", re.I)


def cooldown_seconds(message, *, is_relay=False):
    """Called only for a rate-limited turn.

    Window-based plans default to the existing five-hour backoff when no retry
    delay is stated. Token-metered relay APIs hit short RPM/TPM bursts rather
    than 5-hour windows, so cap their transient cooldown to 30–180s (default 90s).
    """
    for marker in _RETRY.finditer(message):
        pos, seconds = marker.end(), 0
        while unit := _UNIT.match(message, pos):
            seconds += float(unit[1]) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[unit[2][0].lower()]
            pos = unit.end()
        if seconds:
            parsed = math.ceil(seconds)
            return max(30, min(parsed, 180)) if is_relay else parsed
    return 90 if is_relay else 5 * 3600


def _read_profile_quota(adapter, profile_dir):
    ad = str(adapter or "").strip().lower()
    if ad == "codex":
        return read_codex_quota(profile_dir)
    if ad == "agy":
        return read_agy_quota(profile_dir)
    if ad == "grok":
        return read_grok_quota(profile_dir)
    return unavailable()


def profile_quota_status(adapter, profile_dir, *, cooldown_until_epoch=None, now=None):
    """Return normalized quota & exhaustion state for one isolated profile directory."""
    q = _read_profile_quota(adapter, profile_dir)
    return _snapshot_status(q, time.time() if now is None else float(now), cooldown_until_epoch)


def _snapshot_status(q, now_ts, cooldown_until_epoch=None):
    """Derive exhaustion from the same revision as the displayed balance."""
    h5 = q.get("five_hour_remaining_pct")
    w7 = q.get("weekly_remaining_pct")
    h5_reset = q.get("five_hour_resets_at")
    w7_reset = q.get("weekly_resets_at")
    cd_reset = q.get("cooldown_resets_at") or q.get("resets_at")
    if cooldown_until_epoch is not None and cooldown_until_epoch > now_ts:
        cd_reset = max(int(cd_reset or 0), int(round(cooldown_until_epoch)))

    h5_zero = h5 is not None and h5 <= 0.0 and (h5_reset is None or h5_reset > now_ts)
    w7_zero = w7 is not None and w7 <= 0.0 and (w7_reset is None or w7_reset > now_ts)
    cd_active = cd_reset is not None and cd_reset > now_ts

    exhausted_window = ""
    resets_at = None
    if w7_zero:
        exhausted_window = "7d"
        resets_at = w7_reset or (cd_reset if cd_active else None)
    elif h5_zero:
        exhausted_window = "5h"
        resets_at = h5_reset or (cd_reset if cd_active else None)
    elif _is_token_mode(q) and q.get("remaining_tokens") is not None and q["remaining_tokens"] <= max(0, q.get("min_reserve_tokens") or 0):
        exhausted_window = "tokens"
    elif cd_active:
        exhausted_window = "cooldown"
        resets_at = cd_reset

    exhausted = bool(exhausted_window)
    rem_tok = q.get("remaining_tokens")
    tot_tok = q.get("token_limit") or q.get("balance_tokens")
    if tot_tok is None and rem_tok is not None and q.get("tokens_used") is not None:
        tot_tok = rem_tok + q["tokens_used"]
    token_low = bool(
        rem_tok is not None and tot_tok and tot_tok > 0 and (rem_tok / tot_tok) * 100.0 <= 10.0
    )
    low = (not exhausted) and (
        (h5 is not None and h5 <= 10.0 and (h5_reset is None or h5_reset > now_ts))
        or (w7 is not None and w7 <= 10.0 and (w7_reset is None or w7_reset > now_ts))
        or token_low
    )
    res = {
        "source": q.get("source", "unavailable"),
        **{key: q[key] for key in (*_BALANCE_KEYS, "expires_at") if key in q},
        "token_remaining_pct": q.get("token_remaining_pct") if _is_token_mode(q) else None,
        "balance_label_en": q.get("balance_label_en") if _is_token_mode(q) else None,
        "balance_label_vi": q.get("balance_label_vi") if _is_token_mode(q) else None,
        "five_hour_pct": h5,
        "weekly_pct": w7,
        "five_hour_resets_at": h5_reset,
        "weekly_resets_at": w7_reset,
        "resets_at": int(resets_at) if resets_at is not None else None,
        "exhausted": exhausted,
        "exhausted_window": exhausted_window,
        "low": low,
    }
    if q.get("updated_at") is not None:
        res["updated_at"] = int(q["updated_at"])
    return res


def unify_shared_email_slot_quotas(slot_details):
    """Align window-based quota snapshots across isolated profiles signed into the exact same email.

    When multiple CLI profiles share one vendor account (e.g. a Builder + Judge both logged into
    the same ChatGPT Plus email), each profile writes its own session log. Pick the freshest CLI
    snapshot (highest `updated_at`) per email so every row displays the same up-to-date quota.
    Relay token-balance profiles keep their independent API-key balances untouched.
    """
    best_by_email = {}
    for item in slot_details:
        email = str(item.get("email") or "").strip().lower()
        q = item.get("quota")
        if not email or not isinstance(q, dict):
            continue
        if q.get("source") in (None, "", "unavailable", "relay", "demo"):
            continue
        if q.get("five_hour_pct") is None and q.get("weekly_pct") is None:
            continue
        upd = int(q.get("updated_at") or 0)
        cur = best_by_email.get(email)
        if cur is None or upd > cur[0]:
            best_by_email[email] = (upd, q)
    if not best_by_email:
        return slot_details
    shared_keys = (
        "source", "five_hour_pct", "weekly_pct", "five_hour_resets_at",
        "weekly_resets_at", "resets_at", "exhausted", "exhausted_window", "low", "updated_at",
    )
    for item in slot_details:
        email = str(item.get("email") or "").strip().lower()
        q = item.get("quota")
        if not email or email not in best_by_email or not isinstance(q, dict):
            continue
        if q.get("source") == "relay":
            continue
        best_q = best_by_email[email][1]
        if best_q is q:
            continue
        for k in shared_keys:
            if k in best_q:
                q[k] = best_q[k]
        if item.get("error") in ("", "quota_exhausted"):
            item["error"] = "quota_exhausted" if q.get("exhausted") else ""
    return slot_details


def unify_shared_email_role_quotas(role_rows):
    """Apply the freshest CLI window snapshot across live HUD cards sharing the same `(adapter, email)`."""
    best = {}
    for row in role_rows:
        if not isinstance(row, dict):
            continue
        ad = str(row.get("adapter") or "").strip().lower()
        email = str(row.get("account_email") or "").strip().lower()
        q = row.get("quota")
        if not ad or not email or not isinstance(q, dict):
            continue
        if q.get("source") in (None, "", "unavailable", "relay", "demo"):
            continue
        if q.get("five_hour_remaining_pct") is None and q.get("weekly_remaining_pct") is None:
            continue
        upd = int(q.get("updated_at") or 0)
        key = (ad, email)
        cur = best.get(key)
        if cur is None or upd > cur[0]:
            best[key] = (upd, q)
    if not best:
        return role_rows
    shared_keys = (
        "source", "five_hour_remaining_pct", "weekly_remaining_pct",
        "five_hour_resets_at", "weekly_resets_at", "resets_at",
        "cooldown_resets_at", "exhausted", "exhausted_window", "updated_at",
    )
    for row in role_rows:
        if not isinstance(row, dict):
            continue
        ad = str(row.get("adapter") or "").strip().lower()
        email = str(row.get("account_email") or "").strip().lower()
        q = row.get("quota")
        key = (ad, email)
        if not ad or not email or key not in best or not isinstance(q, dict):
            continue
        if q.get("source") == "relay":
            continue
        best_q = best[key][1]
        if best_q is q:
            continue
        for k in shared_keys:
            if k in best_q:
                q[k] = best_q[k]
    return role_rows


def quota_backoff_seconds(adapter, profile_dir, *, now=None):
    """Return `(is_exhausted, remaining_sec, reason)` from local quota telemetry."""
    now_ts = time.time() if now is None else float(now)
    st = profile_quota_status(adapter, profile_dir, now=now_ts)
    if not st["exhausted"]:
        return False, 0, ""
    # A balance has no timed reset. Recheck the atomic snapshot on every turn
    # so a top-up takes effect immediately, even for a previously benched slot.
    if st["exhausted_window"] == "tokens":
        return True, 0, "token reserve reached"
    reset = st.get("resets_at")
    if reset is not None and reset > now_ts:
        remaining = max(60, int(math.ceil(reset - now_ts)))
    else:
        remaining = 3600
    win = st["exhausted_window"]
    reason = f"0% {win} quota" if win in ("5h", "7d") else "quota cooldown"
    return True, remaining, reason


def agent_quota(spec, demo=False, *, active_slot=None):
    """Snapshot one logical agent. Never substitute a different account's telemetry."""
    out = unavailable()
    if spec is None:
        return out
    now, tick = time.time(), time.monotonic()
    paths = spec.profile_dirs
    active = spec.slots()["active_slot"] if active_slot is None else active_slot
    profile = paths[active - 1] if active else min(paths, key=lambda p: spec._cooldowns.get(p, 0))
    if not demo:
        out = _read_profile_quota(spec.adapter, profile)
        st = _snapshot_status(out, now)
        if st["exhausted"]:
            if st["resets_at"] and st["resets_at"] > now:
                out["resets_at"] = out["cooldown_resets_at"] = max(int(out.get("cooldown_resets_at") or 0), st["resets_at"])
            out["exhausted"] = True
            out["exhausted_window"] = st["exhausted_window"]
    remaining = spec._cooldowns.get(profile, 0) - tick
    if remaining > 0:
        out["resets_at"] = out["cooldown_resets_at"] = round(now + remaining)
        out["exhausted"] = True
    started = spec._turn_started
    out.update(turns=spec._turns, started_at=started,
               elapsed_sec=round(max(0, now - started), 2) if started else spec._elapsed_sec)
    return out


_SNAPSHOT_KEYS = ("h5_pct", "week_pct", "h5_reset", "week_reset", "cooldown_resets_at",
                  "period_type", "subscription_tier")


def _atomic_write_json(target: Path, payload: dict) -> None:
    raw = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".quota_live.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(raw)
        for attempt in range(8):
            try:
                tmp_path.replace(target)
                return
            except PermissionError:
                if attempt == 7:
                    raise
                time.sleep(0.02 * (attempt + 1))
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def write_quota_snapshot(
    profile_dir,
    *,
    h5_pct=None,
    week_pct=None,
    h5_reset=None,
    week_reset=None,
    cooldown_resets_at=None,
):
    """Validate and atomically write `<profile_dir>/quota_live.json` for local AGY/Grok telemetry."""
    if all(v is None for v in (h5_pct, week_pct, h5_reset, week_reset, cooldown_resets_at)):
        raise ValueError("Provide at least one quota field (--h5, --week, --h5-reset, --week-reset, or --cooldown-reset).")
    prof = Path(profile_dir).expanduser()
    if prof.is_symlink():
        raise ValueError("Refusing to write quota snapshot into a symlink directory.")
    prof.mkdir(parents=True, exist_ok=True)
    target = prof / "quota_live.json"
    if target.is_symlink():
        raise ValueError("Refusing to overwrite a symlink quota_live.json.")

    payload = {}
    if target.is_file():
        try:
            with target.open("rb") as stream:
                existing = _obj(json.loads(stream.read(65537)))
            for key in _SNAPSHOT_KEYS:
                if key in existing and existing[key] is not None:
                    payload[key] = existing[key]
        except (OSError, ValueError, RecursionError):
            pass

    for field, raw_val in (("h5_pct", h5_pct), ("week_pct", week_pct)):
        if raw_val is None:
            continue
        num = _number(raw_val)
        if num is None or num < 0.0 or num > 100.0:
            raise ValueError(f"{field} must be a finite number between 0 and 100.")
        payload[field] = round(num, 1)

    for field, raw_val in (
        ("h5_reset", h5_reset),
        ("week_reset", week_reset),
        ("cooldown_resets_at", cooldown_resets_at),
    ):
        if raw_val is None:
            continue
        if isinstance(raw_val, str) and raw_val.strip().lower() in ("", "clear", "none"):
            payload.pop(field, None)
            continue
        ep = _epoch(raw_val)
        if ep is None:
            raise ValueError(f"{field} must be a valid Unix epoch or ISO-8601 UTC timestamp.")
        payload[field] = ep

    if cooldown_resets_at is None:
        h5_cur = _number(payload.get("h5_pct"))
        w7_cur = _number(payload.get("week_pct"))
        if (h5_cur is None or h5_cur > 0.0) and (w7_cur is None or w7_cur > 0.0):
            payload.pop("cooldown_resets_at", None)

    payload["updated_at"] = int(time.time())
    _atomic_write_json(target, payload)
    return payload


def _iter_role_profiles(builders=(), judges=(), advisor=None):
    for role, specs in (("builder", builders or ()), ("judge", judges or ())):
        for spec in specs:
            adapter = str(getattr(spec, "adapter", "") or "").strip().lower()
            ident = str(getattr(spec, "id", "") or role)
            dirs = list(getattr(spec, "profile_dirs", ()) or ())
            if not dirs and getattr(spec, "profile_dir", ""):
                dirs = [str(spec.profile_dir)]
            for prof in dirs:
                yield role, ident, adapter, str(prof)
    if advisor:
        if isinstance(advisor, dict):
            adapter = str(advisor.get("adapter") or "").strip().lower()
            dirs = [str(p) for p in (advisor.get("profile_dirs") or ()) if str(p).strip()]
            if not dirs and str(advisor.get("profile_dir") or "").strip():
                dirs = [str(advisor["profile_dir"])]
        else:
            adapter = str(getattr(advisor, "adapter", "") or "").strip().lower()
            dirs = list(getattr(advisor, "profile_dirs", ()) or ())
            if not dirs and getattr(advisor, "profile_dir", ""):
                dirs = [str(advisor.profile_dir)]
        if adapter:
            for prof in dirs:
                yield "advisor", "Command Advisor", adapter, str(prof)


def collect_quota_report(builders=(), judges=(), advisor=None, *, now=None):
    """Collect sanitized local 5h/7d quota telemetry across configured roles (no network calls)."""
    entries = []
    for role, ident, adapter, prof in _iter_role_profiles(builders, judges, advisor):
        entries.append({
            "role": role,
            "id": ident,
            "adapter": adapter,
            "profile_dir": prof,
            "quota": profile_quota_status(adapter, prof, now=now),
        })
    return {"ok": True, "entries": entries}


def probe_configured_grok_quotas(
    builders=(),
    judges=(),
    advisor=None,
    *,
    profile_dirs=None,
    binary="grok",
    timeout_sec=10.0,
    probe_fn=None,
):
    """Probe weekly SuperGrok billing snapshots for explicit or configured Grok profiles."""
    targets = []
    seen = set()
    if profile_dirs:
        raw_list = [str(p) for p in profile_dirs if str(p).strip()]
    else:
        raw_list = [prof for _, _, ad, prof in _iter_role_profiles(builders, judges, advisor) if ad == "grok"]
    for raw in raw_list:
        try:
            key = str(Path(raw).expanduser().resolve())
        except OSError:
            key = raw
        if key not in seen:
            seen.add(key)
            targets.append(raw)

    if probe_fn is None and os.name != "posix":
        return {
            "ok": True,
            "supported": False,
            "updated": 0,
            "failed": 0,
            "probed": [],
            "message": "Automatic Grok billing probe requires POSIX; use `foundry quota --write` to update quota_live.json.",
        }

    runner = probe_fn or probe_grok_billing
    probed = []
    updated = 0
    failed = 0
    for prof in targets:
        snap = runner(prof, binary=binary, timeout_sec=timeout_sec)
        ok = isinstance(snap, dict)
        if ok:
            updated += 1
        else:
            failed += 1
        probed.append({
            "profile_dir": prof,
            "updated": ok,
            "snapshot": snap if ok else None,
        })
    return {
        "ok": True,
        "supported": True,
        "updated": updated,
        "failed": failed,
        "probed": probed,
    }


def probe_configured_relay_quotas(
    builders=(),
    judges=(),
    advisor=None,
    *,
    profile_dirs=None,
    timeout_sec: float = 4.0,
    allow_private: bool = False,
    probe_fn=None,
):
    """Probe custom Codex API relay token balances for explicit or configured Codex profiles."""
    targets = []
    seen = set()
    explicit = bool(profile_dirs)
    if explicit:
        raw_list = [str(p) for p in profile_dirs if str(p).strip()]
    else:
        raw_list = [prof for _, _, ad, prof in _iter_role_profiles(builders, judges, advisor) if ad == "codex"]
    for raw in raw_list:
        try:
            key = str(Path(raw).expanduser().resolve())
        except OSError:
            key = raw
        if key in seen:
            continue
        if not explicit and probe_fn is None and not has_codex_relay_config(raw):
            continue
        seen.add(key)
        targets.append(raw)

    runner = probe_fn or probe_codex_relay_quota
    probed = []
    updated = 0
    failed = 0
    for prof in targets:
        if probe_fn is not None:
            snap = runner(prof, timeout_sec=timeout_sec)
        else:
            snap = runner(prof, timeout_sec=timeout_sec, allow_private=allow_private)
        ok = isinstance(snap, dict)
        if ok:
            updated += 1
        else:
            failed += 1
        probed.append({
            "profile_dir": prof,
            "updated": ok,
            "snapshot": snap if ok else None,
        })
    return {
        "ok": True,
        "updated": updated,
        "failed": failed,
        "probed": probed,
    }

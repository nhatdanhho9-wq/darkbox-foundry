"""Local-only quota telemetry. Only allowlisted numbers leave a profile."""
from __future__ import annotations

import json
import math
import os
import re
import time
from functools import lru_cache
from pathlib import Path


def unavailable():
    return dict(source="unavailable", five_hour_remaining_pct=None, weekly_remaining_pct=None,
                five_hour_resets_at=None, weekly_resets_at=None, total_tokens=None,
                resets_at=None, cooldown_resets_at=None, turns=0, elapsed_sec=0, started_at=None)


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _epoch(value):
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


def read_codex_quota(codex_home=None):
    """Use the effective CODEX_HOME, defaulting to the CLI's home for standalone calls."""
    root = Path(codex_home or os.environ.get("CODEX_HOME") or "~/.codex").expanduser() / "sessions"
    files = []
    result = unavailable()
    if root.is_symlink():
        return result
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
            return dict(row, total_tokens=result["total_tokens"])
    return result


def read_agy_quota(profile_dir=None):
    out = unavailable()
    override = os.environ.get("FOUNDRY_AGY_QUOTA_FILE")
    if not override and not profile_dir:
        return out
    path = Path(override).expanduser() if override else Path(profile_dir).expanduser() / "quota_live.json"
    try:
        if path.is_symlink() or not path.is_file():
            return out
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
    return out


_RETRY = re.compile(r"\b(?:resets?|try again|retry)\s+in\s+", re.I)
_UNIT = re.compile(r"(\d{1,8}(?:\.\d+)?)\s*(days?|d|hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)(?![a-z])"
                   r"(?:[\s,]*(?:and\s+)?)", re.I)


def cooldown_seconds(message):
    """Called only for a rate-limited turn. Default to the existing five-hour backoff."""
    for marker in _RETRY.finditer(message):
        pos, seconds = marker.end(), 0
        while unit := _UNIT.match(message, pos):
            seconds += float(unit[1]) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[unit[2][0].lower()]
            pos = unit.end()
        if seconds:
            return math.ceil(seconds)
    return 5 * 3600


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
        if spec.adapter == "codex":
            out = read_codex_quota(profile)
        elif spec.adapter == "agy":
            out = read_agy_quota(profile)
    remaining = spec._cooldowns.get(profile, 0) - tick
    if remaining > 0:
        out["resets_at"] = out["cooldown_resets_at"] = round(now + remaining)
    started = spec._turn_started
    out.update(turns=spec._turns, started_at=started,
               elapsed_sec=round(max(0, now - started), 2) if started else spec._elapsed_sec)
    return out

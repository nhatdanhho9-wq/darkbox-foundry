"""Local-only quota telemetry. Only allowlisted numbers leave a profile."""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import subprocess
import tempfile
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


def profile_quota_status(adapter, profile_dir, *, cooldown_until_epoch=None, now=None):
    """Return normalized quota & exhaustion state for one isolated profile directory."""
    ad = str(adapter or "").strip().lower()
    now_ts = time.time() if now is None else float(now)
    if ad == "codex":
        q = read_codex_quota(profile_dir)
    elif ad == "agy":
        q = read_agy_quota(profile_dir)
    elif ad == "grok":
        q = read_grok_quota(profile_dir)
    else:
        q = unavailable()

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
    elif cd_active:
        exhausted_window = "cooldown"
        resets_at = cd_reset

    exhausted = bool(exhausted_window)
    low = (not exhausted) and (
        (h5 is not None and h5 <= 10.0 and (h5_reset is None or h5_reset > now_ts))
        or (w7 is not None and w7 <= 10.0 and (w7_reset is None or w7_reset > now_ts))
    )
    return {
        "source": q.get("source", "unavailable"),
        "five_hour_pct": h5,
        "weekly_pct": w7,
        "five_hour_resets_at": h5_reset,
        "weekly_resets_at": w7_reset,
        "resets_at": int(resets_at) if resets_at is not None else None,
        "exhausted": exhausted,
        "exhausted_window": exhausted_window,
        "low": low,
    }


def quota_backoff_seconds(adapter, profile_dir, *, now=None):
    """Return `(is_exhausted, remaining_sec, reason)` from local quota telemetry."""
    now_ts = time.time() if now is None else float(now)
    st = profile_quota_status(adapter, profile_dir, now=now_ts)
    if not st["exhausted"]:
        return False, 0, ""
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
        if spec.adapter == "codex":
            out = read_codex_quota(profile)
        elif spec.adapter == "agy":
            out = read_agy_quota(profile)
        elif spec.adapter == "grok":
            out = read_grok_quota(profile)
        # Reflect live 0% 5h/7d exhaustion as an active cooldown deadline so HUD alerts immediately
        st = profile_quota_status(spec.adapter, profile, now=now)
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

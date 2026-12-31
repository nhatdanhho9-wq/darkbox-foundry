"""Publish coherent snapshots across concurrent builder and judge threads."""
import json
import os
import threading
import time
from functools import wraps
from inspect import signature
from pathlib import Path
from tempfile import NamedTemporaryFile

_REPLACE_RETRIES = 8


def _backup_status(spec, profile, home_dir):
    """Report a shared quota limit only when it explains every unavailable alternative."""
    from . import accounts, quota

    adapter = spec.adapter.strip().lower()
    tick = time.monotonic()
    windows = set()
    for path in spec.profile_dirs:
        if path == profile:
            continue
        if spec._cooldowns.get(path, 0) > tick:
            windows.add("cooldown")
            continue
        if adapter == "custom":
            return {"has_healthy_backup": bool(spec.binary)}
        home = (home_dir or Path.home()).expanduser().resolve()
        target = Path(path)
        if path == "~" or path.startswith("~/"):
            target = home / path[2:]
        if not accounts._profile_has_auth(adapter, target, home_dir=home):
            windows.add("unavailable")
            continue
        status = quota.profile_quota_status(adapter, target)
        if not status["exhausted"]:
            return {"has_healthy_backup": True}
        windows.add(status["exhausted_window"])
    result = {"has_healthy_backup": False}
    if windows in ({"5h"}, {"7d"}, {"tokens"}):
        result["backup_exhausted_window"] = windows.pop()
    return result


def role_snapshot(spec, *, demo=False, demo_profiles=None, home_dir=None, demo_connected=None):
    """Add the display identity only to the response, never the on-disk pipeline."""
    from . import accounts, quota

    slots = spec.slots() if spec else {}
    active = slots.get("active_slot", 0)
    email = ""
    metrics = quota.unavailable()
    if spec and spec.profile_dirs:
        # While benched, show one consistent identity, reason and earliest retry.
        profile = (spec.profile_dirs[active - 1] if active else
                   min(spec.profile_dirs, key=lambda p: spec._cooldowns.get(p, 0)))
        index = active or spec.profile_dirs.index(profile) + 1
        metrics = quota.agent_quota(spec, demo=demo, active_slot=index)
        if demo:
            ad = spec.adapter.strip().lower()
            if demo_connected is None or ad in demo_connected:
                pool = demo_profiles.setdefault(ad, {}) if demo_profiles is not None else {}
                for path in spec.profile_dirs:
                    pool.setdefault(path, len(pool) + 1)
                email = accounts.demo_email(ad, profile, pool[profile])
                sample = accounts.demo_quota(email)
                metrics.update(source=sample["source"], five_hour_remaining_pct=sample["five_hour_pct"],
                               weekly_remaining_pct=sample["weekly_pct"])
        else:
            metrics.setdefault("exhausted", False)
            if metrics["exhausted"]:
                slots.update(_backup_status(spec, profile, home_dir))
            elif not active:
                # A past pipeline row can still say "benched" until the next run.
                # Mark the recovered slot in this response only.
                slots["active_slot"] = index
            email = accounts.profile_email(spec.adapter, profile, home_dir=home_dir)
    return dict(id=spec.id if spec else "Command Advisor",
                adapter=spec.adapter if spec else "", model=spec.model if spec else "",
                account_email=email, quota=metrics,
                **slots)


class Pipeline:
    def __init__(self, ops):
        self.path = Path(ops) / "live_status.json"
        self.lock = threading.RLock()
        self._publish_lock = threading.Lock()
        self.data = {"phase": "IDLE", "builders": [], "judges": []}

    def publish(self):
        with self.lock, self._publish_lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.data["updated_at"] = time.time()
            tmp_path = None
            try:
                with NamedTemporaryFile(
                    dir=self.path.parent,
                    prefix=".live_status_",
                    suffix=".tmp",
                    mode="w",
                    encoding="utf-8",
                    delete=False,
                ) as out:
                    tmp_path = Path(out.name)
                    json.dump(self.data, out)
                    out.flush()
                for attempt in range(_REPLACE_RETRIES):
                    try:
                        os.replace(tmp_path, self.path)
                        tmp_path = None
                        break
                    except PermissionError:
                        if attempt == _REPLACE_RETRIES - 1:
                            raise
                        time.sleep(min(0.05, 0.015 + attempt * 0.005))
            finally:
                if tmp_path is not None:
                    try:
                        tmp_path.unlink(missing_ok=True)
                    except OSError:
                        pass

    def phase(self, name, **fields):
        with self.lock:
            self.data.update(phase=name, **fields)
            self.publish()

    def agent(self, spec, group, status="running", vision=False):
        with self.lock:
            rows = self.data[group]
            row = next((r for r in rows if r["id"] == spec.id), None)
            if row is None:
                row = dict(id=spec.id, adapter=spec.adapter, model=spec.model,
                           read_only=group == "judges", started_at=time.time())
                rows.append(row)
            row.update(status=status, vision=vision, **spec.slots())
            row["elapsed_sec"] = round(time.time() - row["started_at"], 2)
            self.publish()


def tracked(fn):
    """Standalone judges and the outer run own cleanup, including exceptions."""
    sig = signature(fn)

    @wraps(fn)
    def run(*args, **kwargs):
        if kwargs.get("pipeline") is not None:
            return fn(*args, **kwargs)
        pipeline = Pipeline(sig.bind(*args, **kwargs).arguments["ops_room_dir"])
        try:
            return fn(*args, pipeline=pipeline, **kwargs)
        finally:
            with pipeline.lock:
                for group in ("builders", "judges"):
                    for row in pipeline.data[group]:
                        if row["status"] == "running":
                            row["status"] = "interrupted"
                pipeline.phase("IDLE")
    return run


def snapshot(ops):
    try:
        data = json.loads((Path(ops) / "live_status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Pipeline(ops).data
    for row in data["builders"] + data["judges"]:
        if row["status"] == "running":
            row["elapsed_sec"] = round(time.time() - row["started_at"], 1)
    return data

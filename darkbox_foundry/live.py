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


def role_snapshot(spec, *, demo=False, demo_profiles=None, home_dir=None, demo_connected=None):
    """Add the display identity only to the response, never the on-disk pipeline."""
    from . import accounts, quota

    slots = spec.slots() if spec else {}
    active = slots.get("active_slot", 0)
    email = ""
    if spec and spec.profile_dirs:
        profile = spec.profile_dirs[active - 1] if active else spec.profile_dirs[0]
        if demo:
            ad = spec.adapter.strip().lower()
            if demo_connected is None or ad in demo_connected:
                pool = demo_profiles.setdefault(ad, {}) if demo_profiles is not None else {}
                for path in spec.profile_dirs:
                    pool.setdefault(path, len(pool) + 1)
                email = accounts.demo_email(ad, profile, pool[profile])
        else:
            email = accounts.profile_email(spec.adapter, profile, home_dir=home_dir)
    return dict(id=spec.id if spec else "Command Advisor",
                adapter=spec.adapter if spec else "", model=spec.model if spec else "",
                account_email=email, quota=quota.agent_quota(spec, demo=demo, active_slot=active),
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

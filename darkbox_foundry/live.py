"""Publish coherent snapshots across concurrent builder and judge threads."""
import json
import threading
import time
from functools import wraps
from inspect import signature
from pathlib import Path
from tempfile import NamedTemporaryFile


class Pipeline:
    def __init__(self, ops):
        self.path = ops / "live_status.json"
        self.lock = threading.Lock()
        self.data = {"phase": "IDLE", "builders": [], "judges": []}

    def publish(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data["updated_at"] = time.time()
        with NamedTemporaryFile(dir=self.path.parent, mode="w", delete=False) as out:
            json.dump(self.data, out)
        Path(out.name).replace(self.path)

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
            for group in ("builders", "judges"):
                for row in pipeline.data[group]:
                    if row["status"] == "running":
                        row["status"] = "interrupted"
            pipeline.phase("IDLE")
    return run


def snapshot(ops):
    try:
        data = json.loads((ops / "live_status.json").read_text())
    except (OSError, ValueError):
        return Pipeline(ops).data
    for row in data["builders"] + data["judges"]:
        if row["status"] == "running":
            row["elapsed_sec"] = round(time.time() - row["started_at"], 1)
    return data

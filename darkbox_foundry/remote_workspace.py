"""Transfer a dedicated round directory over the same OpenSSH connection settings."""
from __future__ import annotations

import dataclasses
import pathlib
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import uuid

from .judge import _snapshot_workspace
from .ssh_backend import SSHConfig, build_ssh_argv


_SSH_SKIP_DIRS = frozenset({
    ".git", ".venv", "venv", ".evo-venv", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next", ".nuxt", "target",
})


def _is_skipped_part(parts) -> bool:
    return any(p in _SSH_SKIP_DIRS for p in parts)


def upload_round(cfg: SSHConfig, workspace: pathlib.Path) -> SSHConfig:
    """Keep each project and round separate, including on a reused guest."""
    remote = cfg.remote_workspace.rstrip("/") + "/round-" + uuid.uuid4().hex
    quoted = shlex.quote(remote)
    command = f"umask 077 && mkdir -p {shlex.quote(cfg.remote_workspace)} && mkdir {quoted} && tar -xf - -C {quoted}"
    with tempfile.TemporaryFile() as stream:
        with tarfile.open(fileobj=stream, mode="w", dereference=False) as archive:
            for path in workspace.rglob("*"):
                rel = path.relative_to(workspace)
                if _is_skipped_part(rel.parts) or path.is_symlink():
                    continue
                if path.is_dir() or path.is_file():
                    archive.add(path, arcname=rel.as_posix(), recursive=False)
        stream.seek(0)
        subprocess.run(build_ssh_argv(cfg, command, uses_stdin=True), stdin=stream, check=True, timeout=120)
    return dataclasses.replace(cfg, remote_workspace=remote)


def download_round(cfg: SSHConfig, workspace: pathlib.Path, baseline: dict) -> None:
    """Validate the entire archive before copying ordinary files into the local review tree."""
    excludes = " ".join(f"--exclude={shlex.quote(d)}" for d in sorted(_SSH_SKIP_DIRS))
    cmd = f"tar {excludes} -cf - -C {shlex.quote(cfg.remote_workspace)} ."
    with tempfile.TemporaryFile() as stream, tempfile.TemporaryDirectory() as scratch:
        subprocess.run(build_ssh_argv(cfg, cmd), stdout=stream, check=True, timeout=120)
        stream.seek(0)
        root = pathlib.Path(scratch)
        with tarfile.open(fileobj=stream, mode="r:") as archive:
            for item in archive:
                rel = pathlib.PurePosixPath(item.name)
                if rel.is_absolute() or ".." in rel.parts or "\\" in item.name or ":" in item.name:
                    raise ValueError("Invalid path in SSH workspace")
                if _is_skipped_part(rel.parts) or item.isdir():
                    continue
                if not item.isfile() or not rel.parts:
                    raise ValueError("SSH workspace requires regular files")
                target = root.joinpath(*rel.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(item) as source, target.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
                target.chmod(0o755 if item.mode & 0o111 else 0o644)
        remote_snap = _snapshot_workspace(root)
        ws_root = workspace.resolve()
        for name, fingerprint in remote_snap.items():
            if baseline.get(name) == fingerprint:
                continue
            target = workspace / name
            if target.resolve() != ws_root / name:
                raise ValueError("Refusing to follow a local symlink")
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as output:
                temp = pathlib.Path(output.name)
            try:
                shutil.copy2(root / name, temp)
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
        for name in sorted(set(baseline) - set(remote_snap)):
            rel = pathlib.PurePosixPath(name)
            if not rel.parts or rel.is_absolute() or ".." in rel.parts or _is_skipped_part(rel.parts):
                continue
            target = workspace / name
            if target.is_symlink() or not target.is_file():
                continue
            if target.resolve() != ws_root / name:
                raise ValueError("Refusing to follow a local symlink")
            target.unlink(missing_ok=True)

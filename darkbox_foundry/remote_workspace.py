"""Transfer a dedicated round directory over the same OpenSSH connection settings."""
from __future__ import annotations

import dataclasses
import io
import os
import pathlib
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import uuid
from typing import Any, Dict, List, Optional, Sequence

from .accounts import _CLONE_ALLOWLIST, _CLONE_SKIP_DIRS, _CLONE_SKIP_SUFFIXES, _validate_slot_string
from .adapters import AgentSpec
from .judge import _snapshot_workspace, scan_secret_hygiene
from .ssh_backend import SSHConfig, build_ssh_argv


_SSH_SKIP_DIRS = frozenset({
    ".git", ".venv", "venv", ".evo-venv", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next", ".nuxt", "target",
})
_ARSENAL_SKILL_NAME_RE = __import__("re").compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_ARSENAL_MAX_FILE_BYTES = 1_048_576
_ARSENAL_MAX_FILES = 300
_ARSENAL_SECRET_NAMES = frozenset({".env", "auth.json", "oauth_creds.json", "credentials.json"})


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


def _remote_shell_dir(remote_slot: str) -> str:
    """Validate and shell-quote a remote POSIX profile path (`~/...` or `/abs/...`)."""
    clean = _validate_slot_string(remote_slot).replace("\\", "/")
    if clean == "~" or clean.rstrip("/") in ("", "/"):
        raise ValueError("Refusing to target remote $HOME or filesystem root for profile sync.")
    if clean.startswith("~/"):
        rel = clean[2:].lstrip("/")
        if not rel:
            raise ValueError("Refusing to target remote $HOME for profile sync.")
        return '"$HOME"/' + shlex.quote(rel)
    if not clean.startswith("/"):
        raise ValueError("Remote SSH profile slot must be an absolute path or start with '~/'.")
    return shlex.quote(clean)


def sync_ssh_profile_slot(
    cfg: SSHConfig,
    adapter: str,
    local_slot: pathlib.Path,
    remote_slot: str,
    *,
    include_rules_and_skills: bool = True,
    timeout_sec: int = 30,
) -> Dict[str, Any]:
    """Push allowlisted vendor OAuth/config files plus synced rules & skills from a local profile slot to SSH.

    Strictly mirrors `clone_isolated_profile` security boundaries: never copies symlinks, `~/.ssh`,
    `~/.aws`, `~/.gnupg`, sessions, SQLite `.db`, `.log`, or lock files. Returns `synced=False`
    without raising when the adapter is unsupported (e.g. `custom`) or no local auth files exist.
    """
    from .accounts import ensure_adapter_headless_auth_files
    from .skill_sync import _vendor_targets

    ad = str(adapter or "").strip().lower()
    allowlist = _CLONE_ALLOWLIST.get(ad)
    if not allowlist:
        return {"ok": True, "synced": False, "adapter": ad, "remote_slot": remote_slot, "files": []}
    try:
        src_cand = pathlib.Path(local_slot).expanduser().resolve(strict=True)
    except OSError:
        return {"ok": True, "synced": False, "adapter": ad, "remote_slot": remote_slot, "files": []}
    if not src_cand.is_dir():
        return {"ok": True, "synced": False, "adapter": ad, "remote_slot": remote_slot, "files": []}

    ensure_adapter_headless_auth_files(ad, src_cand)

    remote_expr = _remote_shell_dir(remote_slot)
    buf = io.BytesIO()
    copied: List[str] = []
    seen_arc: set[str] = set()

    def _add_file(tf: tarfile.TarFile, fp: pathlib.Path, arcname: str) -> None:
        if arcname in seen_arc or fp.is_symlink() or not fp.is_file():
            return
        try:
            if not fp.resolve(strict=True).is_relative_to(src_cand):
                return
        except OSError:
            return
        tf.add(fp, arcname=arcname, recursive=False)
        seen_arc.add(arcname)
        copied.append(arcname)

    with tarfile.open(fileobj=buf, mode="w", dereference=False) as tf:
        for rel in allowlist:
            item = src_cand / rel
            if item.is_symlink() or not item.exists():
                continue
            try:
                if not item.resolve(strict=True).is_relative_to(src_cand):
                    continue
            except OSError:
                continue
            if item.is_file():
                _add_file(tf, item, rel)
            elif item.is_dir():
                for root_s, dirs, files in os.walk(item, followlinks=False):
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
                        sub_rel = fp.relative_to(src_cand).as_posix()
                        _add_file(tf, fp, sub_rel)

        if include_rules_and_skills and copied:
            rule_targets, skill_target_dir = _vendor_targets(ad, src_cand)
            for rt in rule_targets:
                if rt.exists() and not rt.is_symlink() and rt.is_file():
                    _add_file(tf, rt, rt.relative_to(src_cand).as_posix())
            if skill_target_dir.is_dir() and not skill_target_dir.is_symlink():
                for root_s, dirs, files in os.walk(skill_target_dir, followlinks=False):
                    root_p = pathlib.Path(root_s)
                    dirs[:] = [
                        d for d in sorted(dirs)
                        if d not in {".system", "__pycache__", "node_modules"}
                        and not d.startswith(".foundry-backup")
                        and not (root_p / d).is_symlink()
                    ]
                    for fname in sorted(files):
                        low = fname.lower()
                        if fname.startswith(".foundry-backup") or any(low.endswith(sfx) for sfx in _CLONE_SKIP_SUFFIXES):
                            continue
                        fp = root_p / fname
                        sub_rel = fp.relative_to(src_cand).as_posix()
                        _add_file(tf, fp, sub_rel)

    if not copied:
        return {"ok": True, "synced": False, "adapter": ad, "remote_slot": remote_slot, "files": []}

    cmd = f"umask 077 && mkdir -p {remote_expr} && chmod 700 {remote_expr} && tar -xf - -C {remote_expr}"
    subprocess.run(
        build_ssh_argv(cfg, cmd, uses_stdin=True),
        input=buf.getvalue(),
        check=True,
        timeout=timeout_sec,
        capture_output=True,
    )
    return {"ok": True, "synced": True, "adapter": ad, "remote_slot": remote_slot, "files": copied}


def sync_ssh_builder_profiles(
    cfg: SSHConfig,
    builders: Sequence[AgentSpec],
    *,
    home_dir: Optional[pathlib.Path] = None,
    profiles_root: Optional[pathlib.Path] = None,
    timeout_sec: int = 30,
) -> List[Dict[str, Any]]:
    """Ensure every configured SSH builder profile (and backup) with local OAuth files is synced to the remote host."""
    home_res = (home_dir or pathlib.Path.home()).expanduser().resolve()
    proot = pathlib.Path(profiles_root).expanduser() if profiles_root is not None else None
    results: List[Dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for spec in builders:
        ad = str(spec.adapter or "").strip().lower()
        if ad not in _CLONE_ALLOWLIST:
            continue
        for raw_p in spec.profile_dirs:
            slot_str = str(raw_p or "").strip()
            if not slot_str or slot_str == "~" or (ad, slot_str) in seen:
                continue
            seen.add((ad, slot_str))
            local_cand = (home_res / slot_str[2:]) if slot_str.startswith("~/") else pathlib.Path(slot_str).expanduser()
            if not local_cand.is_dir() and proot is not None:
                alt = proot / pathlib.Path(slot_str).name
                if alt.is_dir():
                    local_cand = alt
            if not local_cand.is_dir():
                continue
            results.append(sync_ssh_profile_slot(cfg, ad, local_cand, slot_str, timeout_sec=timeout_sec))
    return results


def download_remote_arsenal_skills(
    cfg: SSHConfig,
    arsenal_dir: pathlib.Path,
    *,
    timeout_sec: int = 60,
) -> Dict[str, Any]:
    """Pull newly authored Zone 1 soft & hard skills (`skills/<name>/` + `CATALOG.md`) from SSH back to host.

    Fail-closed security boundary:
      - Accepts only regular files (no symlinks, no `..`, no secret suffixes, <= 1 MiB/file).
      - Runs `scan_secret_hygiene(check_private_ips=True)` on every candidate skill directory
        and `CATALOG.md` BEFORE copying anything into host `arsenal_dir`.
      - Preserves executable bits (`0o755`) on `scripts/` so Hard Skill CLIs remain runnable.
    """
    if not cfg.remote_arsenal:
        return {"ok": True, "synced_skills": [], "catalog_synced": False, "rejected": []}

    ars_q = shlex.quote(cfg.remote_arsenal)
    excludes = " ".join(f"--exclude={shlex.quote(d)}" for d in sorted(_SSH_SKIP_DIRS))
    cmd = (
        f"if [ -d {ars_q} ]; then "
        f"cd {ars_q} && items=''; "
        f"[ -d skills ] && items=\"$items skills\"; "
        f"[ -f CATALOG.md ] && items=\"$items CATALOG.md\"; "
        f"if [ -n \"$items\" ]; then tar {excludes} --exclude='.foundry-backup*' -cf - $items; fi; "
        f"fi"
    )
    with tempfile.TemporaryFile() as stream, tempfile.TemporaryDirectory() as scratch:
        subprocess.run(build_ssh_argv(cfg, cmd), stdout=stream, check=True, timeout=timeout_sec)
        size = stream.tell()
        if size == 0:
            return {"ok": True, "synced_skills": [], "catalog_synced": False, "rejected": []}
        stream.seek(0)
        root = pathlib.Path(scratch)
        extracted = 0
        with tarfile.open(fileobj=stream, mode="r:") as archive:
            for item in archive:
                rel = pathlib.PurePosixPath(item.name)
                if rel.is_absolute() or ".." in rel.parts or "\\" in item.name or ":" in item.name:
                    continue
                if _is_skipped_part(rel.parts) or any(p.startswith(".foundry-backup") for p in rel.parts):
                    continue
                if item.isdir():
                    continue
                if not item.isfile() or not rel.parts or item.size > _ARSENAL_MAX_FILE_BYTES:
                    continue
                fname_low = rel.name.lower()
                if (
                    fname_low in _ARSENAL_SECRET_NAMES
                    or fname_low.startswith(".env.")
                    or any(fname_low.endswith(sfx) for sfx in _CLONE_SKIP_SUFFIXES)
                    or any(fname_low.endswith(ext) for ext in (".pem", ".key", ".p12", ".pfx"))
                ):
                    continue
                if extracted >= _ARSENAL_MAX_FILES:
                    break
                target = root.joinpath(*rel.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(item) as source, target.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
                target.chmod(0o755 if item.mode & 0o111 else 0o644)
                extracted += 1

        ars_root = arsenal_dir.resolve()
        skills_dst_root = ars_root / "skills"
        synced_skills: List[str] = []
        rejected: List[str] = []
        skills_src_root = root / "skills"
        if skills_src_root.is_dir():
            skills_dst_root.mkdir(parents=True, exist_ok=True)
            for cand in sorted(skills_src_root.iterdir()):
                if not cand.is_dir() or not _ARSENAL_SKILL_NAME_RE.fullmatch(cand.name):
                    continue
                if not (cand / "SKILL.md").is_file():
                    continue
                hyg = scan_secret_hygiene(cand, check_private_ips=True)
                if not hyg.get("clean"):
                    rejected.append(f"skills/{cand.name}:secret_hygiene")
                    continue
                dst_skill = skills_dst_root / cand.name
                dst_skill.mkdir(parents=True, exist_ok=True)
                for fp in sorted(cand.rglob("*")):
                    if fp.is_symlink() or not fp.is_file():
                        continue
                    rel_sub = fp.relative_to(cand)
                    out_fp = dst_skill / rel_sub
                    out_fp.parent.mkdir(parents=True, exist_ok=True)
                    with tempfile.NamedTemporaryFile(dir=out_fp.parent, delete=False) as tf_out:
                        tmp_fp = pathlib.Path(tf_out.name)
                    try:
                        shutil.copy2(fp, tmp_fp)
                        tmp_fp.replace(out_fp)
                    finally:
                        tmp_fp.unlink(missing_ok=True)
                synced_skills.append(cand.name)

        catalog_synced = False
        cat_src = root / "CATALOG.md"
        if cat_src.is_file():
            with tempfile.TemporaryDirectory() as cat_chk:
                shutil.copy2(cat_src, pathlib.Path(cat_chk) / "CATALOG.md")
                if scan_secret_hygiene(pathlib.Path(cat_chk), check_private_ips=True).get("clean"):
                    ars_root.mkdir(parents=True, exist_ok=True)
                    out_cat = ars_root / "CATALOG.md"
                    with tempfile.NamedTemporaryFile(dir=ars_root, delete=False) as tf_cat:
                        tmp_cat = pathlib.Path(tf_cat.name)
                    try:
                        shutil.copy2(cat_src, tmp_cat)
                        tmp_cat.replace(out_cat)
                    finally:
                        tmp_cat.unlink(missing_ok=True)
                    catalog_synced = True
                else:
                    rejected.append("CATALOG.md:secret_hygiene")

        return {
            "ok": True,
            "synced_skills": synced_skills,
            "catalog_synced": catalog_synced,
            "rejected": rejected,
        }

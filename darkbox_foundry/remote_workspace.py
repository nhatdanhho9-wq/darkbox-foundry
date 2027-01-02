"""Transfer a dedicated round directory over the same OpenSSH connection settings."""
from __future__ import annotations

import dataclasses
import hashlib
import io
import os
import pathlib
import re
import shlex
import shutil
import stat
import subprocess
import tarfile
import tempfile
import uuid
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Sequence, Set, Tuple

from .workspace_merge import _atomic_copy, _preflight_workspace_merge, apply_workspace_merge
from .accounts import _CLONE_ALLOWLIST, _CLONE_SKIP_DIRS, _CLONE_SKIP_SUFFIXES
from .adapters import AgentSpec
from .contained_copy import is_hardlink_group_contained, iter_contained_hardlink_items, raise_walk_error
from .hygiene import SKIP_DIRS as HYGIENE_SKIP_DIRS, forbidden_name, iter_files, redact_secret_patterns
from .judge import SKIP_DIRS, _match_fingerprint_payload, _snapshot_workspace, collect_profile_fingerprints, scan_secret_hygiene
from .ssh_backend import SSHConfig, _remote_shell_path_expr, build_ssh_argv, validate_remote_posix_path


# Single Source of Truth skip list shared with secret_git_gate.py, Layer 1 OAuth, and SSH sync.
# Build outputs (`dist`, `build`, `external_tools`) are intentionally NOT skipped so guest edits round-trip.
SSH_SKIP_DIRS: FrozenSet[str] = HYGIENE_SKIP_DIRS
_SSH_SKIP_DIRS = SSH_SKIP_DIRS
_ARSENAL_SKILL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_ARSENAL_MAX_FILE_BYTES = 1_048_576
_ARSENAL_MAX_FILES = 300
_ARSENAL_SECRET_NAMES = frozenset({
    ".env", ".ssh", ".aws", ".gnupg", ".netrc", ".credentials.json",
    "auth.json", "oauth_creds.json", "credentials.json", "oauth_tokens.json",
})


def _is_skipped_part(parts) -> bool:
    return any(p in SSH_SKIP_DIRS for p in parts)


def _collect_ssh_hardlinks(
    workspace: pathlib.Path,
) -> Tuple[
    List[Tuple[pathlib.Path, str, os.stat_result]],
    Dict[tuple, List[Tuple[pathlib.Path, pathlib.Path, os.stat_result]]],
    List[str],
]:
    """Walk ``workspace`` pruning ``SSH_SKIP_DIRS`` and symlinked dirs, separating hard-link groups."""
    singles: List[Tuple[pathlib.Path, str, os.stat_result]] = []
    groups: Dict[tuple, List[Tuple[pathlib.Path, pathlib.Path, os.stat_result]]] = {}
    dir_rels: List[str] = []
    for dp, dirs, files in os.walk(workspace, followlinks=False, onerror=raise_walk_error):
        dp_path = pathlib.Path(dp)
        kept_dirs: List[str] = []
        for d in sorted(dirs):
            cand = dp_path / d
            if d in SSH_SKIP_DIRS or cand.is_symlink():
                continue
            kept_dirs.append(d)
            dir_rels.append(cand.relative_to(workspace).as_posix())
        dirs[:] = kept_dirs
        for fname in sorted(files):
            if fname in SSH_SKIP_DIRS:
                continue
            fp = dp_path / fname
            st = fp.lstat()
            if not stat.S_ISREG(st.st_mode):
                continue
            rel = fp.relative_to(workspace).as_posix()
            if st.st_nlink > 1:
                groups.setdefault((st.st_dev, st.st_ino), []).append((fp, pathlib.Path(rel), st))
            else:
                singles.append((fp, rel, st))
    return singles, groups, dir_rels


def _add_regular_tar_member(
    archive: tarfile.TarFile,
    fp: pathlib.Path,
    arcname: str,
    st: os.stat_result,
) -> None:
    """Write ``fp`` as an independent ``REGTYPE`` tar member without following symlinks or linking inodes."""
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_BINARY", 0)
    )
    with open(fp, "rb", opener=lambda p_s, base: os.open(p_s, base | flags)) as fh:
        fst = os.fstat(fh.fileno())
        if not os.path.samestat(st, fst) or not stat.S_ISREG(fst.st_mode):
            raise OSError(f"Workspace file changed during SSH upload: {arcname}")
        info = tarfile.TarInfo(name=arcname)
        info.type = tarfile.REGTYPE
        info.size = fst.st_size
        info.mode = fst.st_mode & 0o777
        info.mtime = int(fst.st_mtime)
        archive.addfile(info, fh)


def snapshot_ssh_workspace(workspace: pathlib.Path) -> Dict[str, Tuple[Any, ...]]:
    """Fingerprint an SSH workspace using the exact same `SSH_SKIP_DIRS` and inode rules as upload & download."""
    snap = _snapshot_workspace(workspace, skip_dirs=SSH_SKIP_DIRS)
    if not workspace.is_dir() or workspace.is_symlink():
        return snap
    _, groups, _ = _collect_ssh_hardlinks(workspace)
    for group in groups.values():
        if not is_hardlink_group_contained(group):
            for _, rel_path, _ in group:
                snap[rel_path.as_posix()] = ("external_hardlink",)
    return snap


def _unsafe_skill_path(parts: Sequence[str]) -> bool:
    return any(
        part.lower() in _ARSENAL_SECRET_NAMES or part.lower().startswith(".env.")
        or ".foundry-backup" in part or forbidden_name(part)
        or part.lower().endswith(_CLONE_SKIP_SUFFIXES) or redact_secret_patterns(part) != part
        for part in parts
    )


def upload_round(cfg: SSHConfig, workspace: pathlib.Path) -> SSHConfig:
    """Keep each project and round separate, including on a reused guest.

    Uses ``contained_copy.iter_contained_hardlink_items`` so contained internal hard links
    are transmitted as independent regular files and external hard links never leave the host.
    """
    remote = cfg.remote_workspace.rstrip("/") + "/round-" + uuid.uuid4().hex
    quoted = shlex.quote(remote)
    command = f"umask 077 && mkdir -p {shlex.quote(cfg.remote_workspace)} && mkdir {quoted} && tar -xf - -C {quoted}"
    singles, groups, dir_rels = _collect_ssh_hardlinks(workspace)
    with tempfile.TemporaryFile() as stream:
        with tarfile.open(fileobj=stream, mode="w", dereference=False) as archive:
            for d_rel in dir_rels:
                archive.add(workspace / d_rel, arcname=d_rel, recursive=False)
            for fp, rel, st in singles:
                _add_regular_tar_member(archive, fp, rel, st)
            for fp, rel_path, current_st in iter_contained_hardlink_items(groups):
                _add_regular_tar_member(archive, fp, rel_path.as_posix(), current_st)
        stream.seek(0)
        subprocess.run(build_ssh_argv(cfg, command, uses_stdin=True), stdin=stream, check=True, timeout=120)
    return dataclasses.replace(cfg, remote_workspace=remote)


def _require_tar_end(archive: tarfile.TarFile) -> None:
    # tarfile accepts EOF between members. A missing tail could look like guest deletions.
    archive.fileobj.seek(archive.offset)
    if archive.fileobj.read(1024) != bytes(1024):
        raise tarfile.ReadError("Incomplete SSH tar stream")


def download_round(cfg: SSHConfig, workspace: pathlib.Path, baseline: dict) -> None:
    """Validate the entire archive and run a 3-way preflight before writing any local file."""
    excludes = " ".join(f"--exclude={shlex.quote(d)}" for d in sorted(SSH_SKIP_DIRS))
    cmd = f"tar {excludes} -cf - -C {shlex.quote(cfg.remote_workspace)} ."
    with tempfile.TemporaryFile() as stream, tempfile.TemporaryDirectory() as scratch:
        subprocess.run(build_ssh_argv(cfg, cmd), stdout=stream, check=True, timeout=120)
        stream.seek(0)
        root = pathlib.Path(scratch)
        extracted_regular: Dict[Tuple[str, ...], pathlib.Path] = {}
        with tarfile.open(fileobj=stream, mode="r:") as archive:
            for item in archive:
                rel = pathlib.PurePosixPath(item.name)
                if rel.is_absolute() or ".." in rel.parts or "\\" in item.name or ":" in item.name:
                    raise ValueError("Invalid path in SSH workspace")
                if _is_skipped_part(rel.parts) or item.isdir():
                    continue
                if not rel.parts:
                    raise ValueError("SSH workspace requires regular files")
                target = root.joinpath(*rel.parts)
                if item.isfile():
                    try:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with archive.extractfile(item) as source, target.open("xb") as dest:
                            shutil.copyfileobj(source, dest)
                    except (FileExistsError, NotADirectoryError, IsADirectoryError) as exc:
                        raise ValueError("Invalid archive member in SSH workspace") from exc
                    target.chmod(0o755 if item.mode & 0o111 else 0o644)
                    extracted_regular[rel.parts] = target
                elif item.islnk():
                    link_rel = pathlib.PurePosixPath(item.linkname)
                    if (
                        item.size != 0
                        or not item.linkname
                        or link_rel.is_absolute()
                        or ".." in link_rel.parts
                        or "\\" in item.linkname
                        or ":" in item.linkname
                        or not link_rel.parts
                        or _is_skipped_part(link_rel.parts)
                        or link_rel.parts not in extracted_regular
                    ):
                        raise ValueError("Invalid hard link in SSH workspace")
                    src_target = extracted_regular[link_rel.parts]
                    try:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with src_target.open("rb") as source, target.open("xb") as dest:
                            shutil.copyfileobj(source, dest)
                    except (FileExistsError, NotADirectoryError, IsADirectoryError) as exc:
                        raise ValueError("Invalid archive member in SSH workspace") from exc
                    target.chmod(0o755 if (src_target.stat().st_mode & 0o111) else 0o644)
                    extracted_regular[rel.parts] = target
                else:
                    raise ValueError("SSH workspace requires regular files")
            _require_tar_end(archive)
        remote_snap = snapshot_ssh_workspace(root)
        # Preflight ALL 3-way conflicts (edits, deletions, concurrent new files, type & symlink collisions)
        # before the first local write or unlink.
        current = snapshot_ssh_workspace(workspace)
        plan = _preflight_workspace_merge(
            workspace, baseline, current, remote_snap, skip_parts=_is_skipped_part
        )
        apply_workspace_merge(root, workspace, plan)


def _remote_shell_dir(remote_slot: str) -> str:
    """Validate and shell-quote a remote POSIX profile path (`~/...` or `/abs/...`)."""
    clean = validate_remote_posix_path(remote_slot, field_name="profile_dir", allow_tilde=True)
    if clean in ("~", "~/"):
        raise ValueError("Refusing to target remote $HOME for profile sync.")
    return _remote_shell_path_expr(clean)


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
    if not src_cand.is_dir() or src_cand == pathlib.Path.home().resolve() or src_cand == src_cand.parent:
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
            if fp.resolve(strict=True) != src_cand / arcname:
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
                if item.resolve(strict=True) != item:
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
            if skill_target_dir.is_dir() and skill_target_dir.resolve() == skill_target_dir:
                skipped = SSH_SKIP_DIRS | SKIP_DIRS | {".system"}
                for fp in iter_files(skill_target_dir, skipped):
                    if _unsafe_skill_path(fp.relative_to(skill_target_dir).parts):
                        continue
                    _add_file(tf, fp, fp.relative_to(src_cand).as_posix())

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


def _snapshot_skill_tree(skill_dir: pathlib.Path) -> Dict[str, Tuple[Any, ...]]:
    """Fingerprint a single skill directory without following symlinks (exec bit normalized)."""
    if skill_dir.is_symlink():
        try:
            return {"": ("symlink", os.readlink(skill_dir))}
        except OSError:
            return {"": ("symlink", "")}
    if not skill_dir.is_dir():
        return {"": ("non_dir",)}
    snap: Dict[str, Tuple[Any, ...]] = {}
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    for dp, dirs, files in os.walk(skill_dir, followlinks=False):
        dp_path = pathlib.Path(dp)
        kept_dirs: List[str] = []
        for d in sorted(dirs):
            cand = dp_path / d
            if cand.is_symlink():
                rel = cand.relative_to(skill_dir).as_posix()
                try:
                    snap[rel] = ("symlink", os.readlink(cand))
                except OSError:
                    snap[rel] = ("symlink", "")
                continue
            kept_dirs.append(d)
        dirs[:] = kept_dirs
        for fname in sorted(files):
            fp = dp_path / fname
            rel = fp.relative_to(skill_dir).as_posix()
            if fp.is_symlink():
                try:
                    snap[rel] = ("symlink", os.readlink(fp))
                except OSError:
                    snap[rel] = ("symlink", "")
                continue
            try:
                st = fp.lstat()
                if not stat.S_ISREG(st.st_mode):
                    snap[rel] = ("special",)
                    continue
                with open(fp, "rb", opener=lambda p_s, base: os.open(p_s, base | flags)) as stream:
                    if not os.path.samestat(st, os.fstat(stream.fileno())):
                        snap[rel] = ("unreadable",)
                        continue
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                snap[rel] = (st.st_size, digest, bool(st.st_mode & 0o111))
            except OSError:
                snap[rel] = ("unreadable",)
    return snap


def snapshot_arsenal_skills(arsenal_dir: pathlib.Path) -> Dict[str, Dict[str, Tuple[Any, ...]]]:
    """Capture deterministic pre-round fingerprints for all skills under `<arsenal_dir>/skills`."""
    if arsenal_dir.is_symlink() or not arsenal_dir.is_dir():
        return {}
    skills_root = arsenal_dir / "skills"
    if skills_root.is_symlink() or not skills_root.is_dir():
        return {}
    snaps: Dict[str, Dict[str, Tuple[Any, ...]]] = {}
    for cand in sorted(skills_root.iterdir()):
        if cand.name.startswith(".") or not _ARSENAL_SKILL_NAME_RE.fullmatch(cand.name):
            continue
        snaps[cand.name] = _snapshot_skill_tree(cand)
    return snaps


def _extract_remote_arsenal_archive(
    cfg: SSHConfig,
    root: pathlib.Path,
    *,
    timeout_sec: int = 60,
) -> Dict[str, Any]:
    """Stream and validate `<remote_arsenal>/skills` + `CATALOG.md` into `root`."""
    if not cfg.remote_arsenal:
        return {"ok": True, "empty": True, "invalid": set(), "rejected": []}

    ars_q = shlex.quote(cfg.remote_arsenal)
    excludes = " ".join(f"--exclude={shlex.quote(d)}" for d in sorted(SSH_SKIP_DIRS))
    cmd = (
        f"items=''; if [ -d {ars_q} ]; then "
        f"cd {ars_q} || exit 1; "
        f"if [ -L skills ] || [ -L CATALOG.md ]; then exit 1; fi; "
        f"[ -d skills ] && items=\"$items skills\"; "
        f"[ -f CATALOG.md ] && items=\"$items CATALOG.md\"; "
        f"fi; "
        f"if [ -n \"$items\" ]; then tar {excludes} --exclude='.foundry-backup*' -cf - $items; "
        f"else tar -cf - -T /dev/null; fi"
    )
    with tempfile.TemporaryFile() as stream:
        subprocess.run(build_ssh_argv(cfg, cmd), stdout=stream, check=True, timeout=timeout_sec)
        stream.seek(0)
        rejected: List[str] = []
        invalid: Set[str] = set()
        count = 0
        with tarfile.open(fileobj=stream, mode="r:") as archive:
            for item in archive:
                rel = pathlib.PurePosixPath(item.name)
                parts = rel.parts
                if rel == pathlib.PurePosixPath("CATALOG.md"):
                    group = "CATALOG.md"
                elif len(parts) >= 2 and parts[0] == "skills" and _ARSENAL_SKILL_NAME_RE.fullmatch(parts[1]):
                    group = f"skills/{parts[1]}"
                else:
                    continue
                if redact_secret_patterns(group) != group:
                    rejected.append("skills/[redacted]:invalid_member")
                    continue
                if group in invalid or item.isdir():
                    continue
                count += 1
                if count > _ARSENAL_MAX_FILES:
                    return {"ok": False, "empty": False, "invalid": invalid,
                            "rejected": ["archive:too_many_files"]}
                # Never publish a partial skill or a file excluded by the hygiene walker.
                target = root.joinpath(*parts)
                if (
                    not item.isfile() or not 0 <= item.size <= _ARSENAL_MAX_FILE_BYTES
                    or ".." in parts or "\\" in item.name or ":" in item.name or target.exists()
                    or _is_skipped_part(parts) or any(p in SKIP_DIRS for p in parts)
                    or _unsafe_skill_path(parts)
                ):
                    invalid.add(group)
                    rejected.append(f"{group}:invalid_member")
                    continue
                try:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(item) as source, target.open("xb") as dest:
                        shutil.copyfileobj(source, dest)
                except (FileExistsError, NotADirectoryError):
                    invalid.add(group)
                    rejected.append(f"{group}:invalid_member")
                    continue
                target.chmod(0o755 if item.mode & 0o111 else 0o644)
            _require_tar_end(archive)
    return {"ok": True, "empty": not count and not rejected, "invalid": invalid, "rejected": rejected}


def snapshot_remote_arsenal_skills(
    cfg: SSHConfig,
    *,
    timeout_sec: int = 60,
) -> Dict[str, Any]:
    """Capture pre-round fingerprints of remote `<remote_arsenal>/skills` and `CATALOG.md`."""
    if not cfg.remote_arsenal:
        return {"ok": True, "skills": {}, "catalog_lines": frozenset()}
    with tempfile.TemporaryDirectory() as scratch:
        root = pathlib.Path(scratch)
        extracted = _extract_remote_arsenal_archive(cfg, root, timeout_sec=timeout_sec)
        # A rejected pre-existing skill must never look newly authored on the next pull.
        if not extracted["ok"] or extracted["rejected"]:
            return {"ok": False, "skills": {}, "catalog_lines": frozenset()}
        skills: Dict[str, Dict[str, Tuple[Any, ...]]] = {}
        skills_src = root / "skills"
        if skills_src.is_dir():
            for cand in sorted(skills_src.iterdir()):
                if not cand.is_dir() or not _ARSENAL_SKILL_NAME_RE.fullmatch(cand.name):
                    continue
                skills[cand.name] = _snapshot_skill_tree(cand)
        cat_src = root / "CATALOG.md"
        cat_lines: FrozenSet[bytes] = (
            frozenset(line for line in cat_src.read_bytes().splitlines() if line)
            if cat_src.is_file()
            else frozenset()
        )
        return {"ok": True, "skills": skills, "catalog_lines": cat_lines}


def snapshot_arsenal_baseline(
    cfg: SSHConfig,
    arsenal_dir: pathlib.Path,
    *,
    timeout_sec: int = 60,
) -> Dict[str, Any]:
    """Capture paired host + remote Arsenal fingerprints before dispatching an SSH round."""
    host_snaps = snapshot_arsenal_skills(arsenal_dir)
    try:
        remote_res = snapshot_remote_arsenal_skills(cfg, timeout_sec=timeout_sec)
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError):
        remote_res = {"ok": False, "skills": {}, "catalog_lines": frozenset()}
    remote_ok = bool(remote_res.get("ok"))
    return {
        "host": host_snaps if remote_ok else None,
        "remote": remote_res["skills"] if remote_ok else None,
        "remote_catalog_lines": remote_res["catalog_lines"] if remote_ok else None,
        "remote_ok": remote_ok,
    }


def _skill_destination_is_safe(arsenal_dir: pathlib.Path, name: str) -> bool:
    """Verify `<arsenal_dir>/skills/<name>` has no symlinks or non-regular traps before writing."""
    if arsenal_dir.is_symlink() or (os.path.lexists(arsenal_dir) and not arsenal_dir.is_dir()):
        return False
    try:
        ars_root = arsenal_dir.resolve()
    except (OSError, RuntimeError):
        return False
    skills_dst_root = ars_root / "skills"
    if skills_dst_root.is_symlink() or (os.path.lexists(skills_dst_root) and not skills_dst_root.is_dir()):
        return False
    dst_skill = skills_dst_root / name
    if dst_skill.is_symlink() or (os.path.lexists(dst_skill) and not dst_skill.is_dir()):
        return False
    if dst_skill.is_dir():
        try:
            if dst_skill.resolve() != skills_dst_root / name:
                return False
        except (OSError, RuntimeError):
            return False
        for dp, dirs, files in os.walk(dst_skill, followlinks=False):
            dp_path = pathlib.Path(dp)
            if dp_path.is_symlink():
                return False
            for d in dirs:
                if (dp_path / d).is_symlink():
                    return False
            for fname in files:
                fp = dp_path / fname
                if fp.is_symlink():
                    return False
                try:
                    if not stat.S_ISREG(fp.lstat().st_mode):
                        return False
                except OSError:
                    return False
    return True


def _replace_skill_dir_atomic(src_skill: pathlib.Path, dst_skill: pathlib.Path) -> None:
    """Replace an entire skill directory atomically with rollback so no stale files remain."""
    skills_dst_root = dst_skill.parent
    skills_dst_root.mkdir(parents=True, exist_ok=True)
    stage_dir = pathlib.Path(tempfile.mkdtemp(prefix=f".{dst_skill.name}.stage-", dir=skills_dst_root))
    backup_dir: Optional[pathlib.Path] = None
    try:
        stage_dir.chmod(0o755)
        for fp in iter_files(src_skill):
            rel = fp.relative_to(src_skill)
            out = stage_dir / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fp, out)
        if os.path.lexists(dst_skill):
            backup_dir = skills_dst_root / f".{dst_skill.name}.old-{uuid.uuid4().hex}"
            dst_skill.rename(backup_dir)
        try:
            stage_dir.rename(dst_skill)
        except BaseException:
            if backup_dir is not None and backup_dir.exists() and not os.path.lexists(dst_skill):
                backup_dir.rename(dst_skill)
            raise
    finally:
        if stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)
        if backup_dir is not None and backup_dir.exists() and dst_skill.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)


def download_remote_arsenal_skills(
    cfg: SSHConfig,
    arsenal_dir: pathlib.Path,
    *,
    baseline: Optional[Mapping[str, Mapping[str, Tuple[Any, ...]]]] = None,
    remote_baseline: Optional[Mapping[str, Mapping[str, Tuple[Any, ...]]]] = None,
    remote_catalog_lines: Optional[FrozenSet[bytes]] = None,
    profile_dirs: Sequence[pathlib.Path] = (),
    fingerprints: Optional[Dict[str, Any]] = None,
    timeout_sec: int = 60,
) -> Dict[str, Any]:
    """Pull newly authored or cleanly fast-forwarded Zone 1 skills from SSH back to host.

    Fail-closed 3-way security & version boundary:
      - Accepts only regular files (no symlinks, no `..`, no secret suffixes, <= 1 MiB/file).
      - Runs `scan_secret_hygiene(check_private_ips=True, profile_dirs=..., fingerprints=...)`
        on every candidate skill directory and `CATALOG.md` BEFORE touching host `arsenal_dir`.
      - Compares pre-round host & remote skill fingerprints and rejects stale or concurrent
        conflicts BEFORE replacing an entire skill directory atomically.
      - Preserves executable bits (`0o755`) on `scripts/` so Hard Skill CLIs remain runnable.
    """
    if not cfg.remote_arsenal:
        return {"ok": True, "synced_skills": [], "catalog_synced": False, "rejected": [], "conflicts": []}

    eff_fingerprints = fingerprints
    if eff_fingerprints is None and profile_dirs:
        eff_fingerprints = collect_profile_fingerprints(profile_dirs)
    has_fp = bool(eff_fingerprints and (eff_fingerprints.get("file_hashes") or eff_fingerprints.get("encoded_variants")))

    with tempfile.TemporaryDirectory() as scratch:
        root = pathlib.Path(scratch)
        extracted = _extract_remote_arsenal_archive(cfg, root, timeout_sec=timeout_sec)
        if not extracted["ok"]:
            return {
                "ok": False,
                "synced_skills": [],
                "catalog_synced": False,
                "rejected": list(extracted["rejected"]),
                "conflicts": [],
            }
        if extracted["empty"]:
            return {"ok": True, "synced_skills": [], "catalog_synced": False, "rejected": [], "conflicts": []}

        rejected: List[str] = list(extracted["rejected"])
        invalid: Set[str] = set(extracted["invalid"])
        conflicts: List[str] = []
        synced_skills: List[str] = []

        host_now = snapshot_arsenal_skills(arsenal_dir)
        ready_to_install: List[Tuple[str, pathlib.Path]] = []
        skills_src_root = root / "skills"
        if skills_src_root.is_dir():
            for cand in sorted(skills_src_root.iterdir()):
                if not cand.is_dir() or not _ARSENAL_SKILL_NAME_RE.fullmatch(cand.name):
                    continue
                name = cand.name
                if f"skills/{name}" in invalid or not (cand / "SKILL.md").is_file():
                    continue
                if has_fp and _match_fingerprint_payload(os.fsencode(name), eff_fingerprints):
                    rejected.append("skills/[redacted]:secret_hygiene")
                    continue
                hyg = scan_secret_hygiene(
                    cand,
                    max_file_bytes=_ARSENAL_MAX_FILE_BYTES,
                    check_private_ips=True,
                    profile_dirs=profile_dirs,
                    fingerprints=eff_fingerprints,
                )
                if not hyg.get("clean"):
                    rejected.append(f"skills/{name}:secret_hygiene")
                    continue
                if not _skill_destination_is_safe(arsenal_dir, name):
                    rejected.append(f"skills/{name}:unsafe_destination")
                    continue

                guest_fp = _snapshot_skill_tree(cand)
                local_fp = host_now.get(name)
                host_base_fp = baseline.get(name) if baseline is not None else None
                remote_base_fp = remote_baseline.get(name) if remote_baseline is not None else None

                # Already identical on host -> nothing to replace.
                if local_fp is not None and local_fp == guest_fp:
                    continue
                # Untouched pre-existing skill on a reused SSH guest: never overwrite host or resurrect.
                if remote_baseline is not None and remote_base_fp is not None and guest_fp == remote_base_fp:
                    if local_fp is not None:
                        conflicts.append(name)
                        rejected.append(f"skills/{name}:stale_remote")
                    continue
                # Without a pre-round baseline, refuse to overwrite any existing host skill.
                if local_fp is not None and baseline is None:
                    conflicts.append(name)
                    rejected.append(f"skills/{name}:version_conflict")
                    continue
                # Host modified, created, or deleted this skill concurrently during the round.
                if baseline is not None and local_fp != host_base_fp:
                    conflicts.append(name)
                    rejected.append(f"skills/{name}:concurrent_conflict")
                    continue
                # Reused guest started from a different (older or missing) base than host.
                if remote_baseline is not None and local_fp is not None and remote_base_fp != local_fp:
                    conflicts.append(name)
                    rejected.append(f"skills/{name}:stale_base_conflict")
                    continue

                ready_to_install.append((name, cand))

        if ready_to_install:
            ars_root = arsenal_dir.resolve()
            skills_dst_root = ars_root / "skills"
            for name, cand in ready_to_install:
                _replace_skill_dir_atomic(cand, skills_dst_root / name)
                synced_skills.append(name)

        catalog_synced = False
        cat_src = root / "CATALOG.md"
        if "CATALOG.md" not in invalid and cat_src.is_file():
            if arsenal_dir.is_symlink() or (os.path.lexists(arsenal_dir) and not arsenal_dir.is_dir()):
                rejected.append("CATALOG.md:unsafe_destination")
            else:
                ars_root = arsenal_dir.resolve()
                out_cat = ars_root / "CATALOG.md"
                with tempfile.TemporaryDirectory() as cat_chk:
                    staged = pathlib.Path(cat_chk) / "CATALOG.md"
                    shutil.copy2(cat_src, staged)
                    if out_cat.is_symlink() or out_cat.is_dir():
                        rejected.append("CATALOG.md:unsafe_destination")
                    elif not scan_secret_hygiene(
                        staged.parent,
                        max_file_bytes=_ARSENAL_MAX_FILE_BYTES,
                        check_private_ips=True,
                        profile_dirs=profile_dirs,
                        fingerprints=eff_fingerprints,
                    )["clean"]:
                        rejected.append("CATALOG.md:secret_hygiene")
                    else:
                        # A reused guest may only know a subset (or stale entries) of the host catalog.
                        prior_remote = remote_catalog_lines or frozenset()
                        if out_cat.is_file():
                            current = out_cat.read_bytes()
                            known = set(current.splitlines())
                            incoming = [
                                line for line in staged.read_bytes().splitlines()
                                if line and line not in known and line not in prior_remote
                            ]
                            if incoming:
                                staged.write_bytes(current.rstrip(b"\r\n") + b"\n" + b"\n".join(incoming) + b"\n")
                            else:
                                catalog_synced = True
                        elif prior_remote:
                            incoming = [
                                line for line in staged.read_bytes().splitlines()
                                if line and line not in prior_remote
                            ]
                            if incoming:
                                staged.write_bytes(b"\n".join(incoming) + b"\n")
                            else:
                                catalog_synced = True
                        if not catalog_synced:
                            staged.chmod(0o644)
                            _atomic_copy(staged, out_cat)
                            catalog_synced = True

        return {
            "ok": True,
            "synced_skills": synced_skills,
            "catalog_synced": catalog_synced,
            "rejected": rejected,
            "conflicts": conflicts,
        }

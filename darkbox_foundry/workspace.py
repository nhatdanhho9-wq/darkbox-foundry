"""Archive-First Workspace Manager & Persistent Shared Arsenal.

Design guarantees:
  1. ZERO `rm -rf` on prior runs: starting a new run atomically moves `/workspace`
     into `<runs_archive_dir>/<YYYYMMDD_HHMMSS>_<label>/` so every prior project,
     git history, and `BOARD.md` remains switchable in <0.1s.
  2. Persistent Shared Arsenal (`<arsenal_dir>/{bin,lib,skills}` + `CATALOG.md`):
     survives across ALL runs so compiled tools, libraries, and skills created by
     agents in Run N are automatically inherited by all agents in Run N+1.
  3. Structured `BOARD.md` inbox merge + per-round Git commit snapshot +
     substantive code-delta & `STATUS: MISSION_COMPLETE` vote counting.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import errno
import fnmatch
import hashlib
import io
import ipaddress
import os
import pathlib
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import urllib.parse
import uuid
import zipfile
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple


def _git_command(workspace_dir: pathlib.Path, *args: str) -> List[str]:
    return [
        "git",
        "-c", f"safe.directory={workspace_dir.resolve()}",
        "-c", "user.name=darkbox-foundry",
        "-c", "user.email=foundry@darkbox.local",
        *args,
    ]


def _git(workspace_dir: pathlib.Path, *args: str, **kwargs: Any) -> subprocess.CompletedProcess:
    """Run git against workspace_dir safely even across Docker/host UID boundaries and unconfigured hosts."""
    return subprocess.run(_git_command(workspace_dir, *args), cwd=str(workspace_dir), **kwargs)


def _safe_slug(raw: str, default: str = "prev_run") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(raw or "")).strip("_")
    return cleaned or default


def ensure_arsenal(arsenal_dir: pathlib.Path) -> Dict[str, Any]:
    for sub in ("bin", "lib", "skills"):
        (arsenal_dir / sub).mkdir(parents=True, exist_ok=True)
    cat = arsenal_dir / "CATALOG.md"
    if not cat.is_file():
        cat.write_text(
            "# Persistent Shared Arsenal\n"
            "Survives across ALL DarkBox Foundry runs (never wiped on new run).\n"
            "- `bin/` (injected into `$PATH`): verified compiled C/C++/Rust/CLI tools\n"
            "- `lib/` (injected into `$PYTHONPATH`): reusable libraries\n"
            "- `skills/<name>/SKILL.md` (auto-synced to all vendor CLIs): reusable playbooks\n\n"
            "## Registered Artifacts\n",
            encoding="utf-8",
        )
    bins = sorted(p.name for p in (arsenal_dir / "bin").iterdir() if p.is_file())
    libs = sorted(p.name for p in (arsenal_dir / "lib").iterdir() if not p.name.startswith("__"))
    skills = sorted(p.name for p in (arsenal_dir / "skills").iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
    return {"arsenal_dir": str(arsenal_dir), "bin": bins, "lib": libs, "skills": skills}


def init_workspace(
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    arsenal_dir: pathlib.Path,
    *,
    new_run: bool = False,
    archive_label: str = "prev_run",
    run_title: str = "DarkBox Foundry Run",
    agent_count: int = 4,
) -> Dict[str, Any]:
    """Initialize workspace with strict Archive-First protection (never deletes prior runs)."""
    arsenal_info = ensure_arsenal(arsenal_dir)
    runs_archive_dir.mkdir(parents=True, exist_ok=True)
    archived_to = ""
    if new_run:
        workspace_dir.parent.mkdir(parents=True, exist_ok=True)
        stage = pathlib.Path(tempfile.mkdtemp(prefix=".foundry-new-", dir=workspace_dir.parent))
        try:
            _initialize_project(stage / "proj", run_title, agent_count)
            archived_to = _activate_project(stage / "proj", workspace_dir, runs_archive_dir, archive_label)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
    else:
        _initialize_project(workspace_dir, run_title, agent_count)
    return {"ok": True, "archived_to": archived_to, "workspace": str(workspace_dir), "arsenal": arsenal_info}


def _move_project(source: pathlib.Path, destination: pathlib.Path) -> None:
    """Publish a whole tree. Even across volumes never copy into the live path."""
    try:
        source.rename(destination)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        temp = pathlib.Path(tempfile.mkdtemp(prefix=".foundry-move-", dir=destination.parent))
        try:
            shutil.copytree(source, temp / "proj", symlinks=True)
            (temp / "proj").rename(destination)
        finally:
            shutil.rmtree(temp, ignore_errors=True)
        # The complete copy is now authoritative. A cleanup failure must never
        # report a failed activation after the new workspace is already visible.
        shutil.rmtree(source, ignore_errors=True)


def _activate_project(ready: pathlib.Path, workspace: pathlib.Path,
                      archives: pathlib.Path, label: str) -> str:
    """Archive only after successful preparation, and undo a failed publication."""
    previous = None
    existed = workspace.exists()
    if existed and any(workspace.iterdir()):
        stem = dt.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + _safe_slug(label)
        previous = archives / stem
        suffix = 1
        while previous.exists() or previous.is_symlink():
            previous = archives / f"{stem}_{suffix}"
            suffix += 1
        _move_project(workspace, previous)
    elif existed:
        workspace.rmdir()
    try:
        _move_project(ready, workspace)
    except OSError:
        if previous is not None:
            _move_project(previous, workspace)
        elif existed:
            workspace.mkdir(exist_ok=True)
        raise
    return str(previous) if previous is not None else ""


def _init_project_brain_text(run_title: str) -> str:
    return (
        f"# Project Brain — {run_title}\n\n"
        "Keep this file concise and factual so every new round or Commander AI inherits verified state.\n\n"
        "## Verified Implemented Features\n"
        "- *(Pending initial build and verification)*\n\n"
        "## Canonical Patterns & Do-Not-Copy Legacy\n"
        "- *(Record the single preferred API/error/test pattern here and flag any legacy workarounds or dead code not to imitate)*\n\n"
        "## Known Limits & Open Blockers\n"
        "- *(None recorded yet)*\n\n"
        "## Architecture Decisions & Next Steps\n"
        "- Read `BOARD.md` and `CAPABILITY_MAP.md`, claim a non-overlapping slice, and verify with real tests.\n"
    )


def _import_project_brain_text(title: str, origin: str, source_kind: str, imported_files: int) -> str:
    return (
        f"# Project Brain — {title}\n\n"
        f"Imported from {origin} {source_kind} project (`{imported_files}` files). "
        "Audit existing architecture and tests before changing code.\n\n"
        "## Verified Implemented Features\n"
        "- *(Audit existing repository modules and record verified behavior here)*\n\n"
        "## Canonical Patterns & Do-Not-Copy Legacy\n"
        "- *(Lock the single preferred API/form/error/test pattern before editing; flag stale comments, dead code, or legacy workarounds not to copy)*\n\n"
        "## Known Limits & Open Blockers\n"
        "- *(None recorded yet)*\n\n"
        "## Architecture Decisions & Next Steps\n"
        "- Run existing test suite first, record baseline output, then execute requested changes surgically.\n"
    )


def _mark_generated_brain(workspace_dir: pathlib.Path) -> None:
    """Remember the scaffold hash inside .git so a later edit still blocks pull."""
    git_dir = workspace_dir / ".git"
    path = workspace_dir / "PROJECT_BRAIN.md"
    if not git_dir.is_dir() or git_dir.is_symlink() or path.is_symlink() or not path.is_file():
        return
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    (git_dir / "foundry-brain-scaffold").write_text(digest + "\n", encoding="ascii")


def _untracked_generated_brain(workspace_dir: pathlib.Path) -> bool:
    """An untracked scaffold is not a user change until its bytes differ."""
    path = workspace_dir / "PROJECT_BRAIN.md"
    marker = workspace_dir / ".git" / "foundry-brain-scaffold"
    if path.is_symlink() or marker.is_symlink() or not path.is_file() or not marker.is_file():
        return False
    tracked = _git(
        workspace_dir, "ls-files", "--error-unmatch", "--", "PROJECT_BRAIN.md",
        capture_output=True, check=False,
    )
    if tracked.returncode == 0:
        return False
    try:
        current = hashlib.sha256(path.read_bytes()).hexdigest()
        expected = marker.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return False
    return bool(expected) and current == expected


def _single_file(info: os.stat_result) -> bool:
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1


def board_is_safe(workspace_dir: pathlib.Path) -> bool:
    try:
        return _single_file((workspace_dir / "BOARD.md").lstat())
    except FileNotFoundError:
        return True
    except OSError:
        return False


def _report_opener(path: str, flags: int) -> int:
    """Reject links and special files before reading or appending to a report."""
    try:
        before = os.lstat(path)
    except FileNotFoundError:
        before = None
        flags |= os.O_EXCL
    if before is not None and not _single_file(before):
        raise ValueError("Unsafe report file")
    fd = os.open(path, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0), 0o600)
    try:
        actual = os.fstat(fd)
        if not _single_file(actual) or (before is not None and not os.path.samestat(before, actual)):
            raise ValueError("Report file changed while opening")
        return fd
    except BaseException:
        os.close(fd)
        raise


def read_board(workspace_dir: pathlib.Path, *, strict: bool = False) -> str:
    try:
        with open(workspace_dir / "BOARD.md", encoding="utf-8", errors="ignore", opener=_report_opener) as fh:
            return fh.read()
    except (ValueError, OSError):
        if strict:
            raise
        return ""


def _initialize_project(workspace_dir: pathlib.Path, run_title: str, agent_count: int) -> None:
    workspace_dir.mkdir(parents=True, exist_ok=True)
    (workspace_dir / "inbox").mkdir(exist_ok=True)
    (workspace_dir / "outbox").mkdir(exist_ok=True)

    board = workspace_dir / "BOARD.md"
    if not board_is_safe(workspace_dir):
        raise ValueError("Unsafe BOARD.md")
    if not board.is_file():
        now_s = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        board.write_text(
            f"# Shared Message Board — {run_title}\n"
            f"- Initialized: `{now_s}`\n\n"
            f"## [Round 000]\n"
            f"Workspace is online. All {agent_count} peer agents share this workspace, `BOARD.md`, `PROJECT_BRAIN.md`, and `$EVO_ARSENAL`.\n"
            f"Write your round update to `inbox/r<ROUND>_<agent_id>.md` (merged into `BOARD.md` after each round).\n\n",
            encoding="utf-8",
        )

    brain = workspace_dir / "PROJECT_BRAIN.md"
    if not brain.is_file():
        brain.write_text(_init_project_brain_text(run_title), encoding="utf-8")
        _mark_generated_brain(workspace_dir)

    _initialize_git(workspace_dir, "init workspace")


def _initialize_git(root: pathlib.Path, message: str) -> None:
    if (root / ".git").is_dir():
        return
    for args in (("init", "-q"), ("config", "user.email", "foundry@darkbox.local"),
                 ("config", "user.name", "darkbox-foundry")):
        result = _git(root, *args, capture_output=True, check=False)
        if result.returncode:
            raise ValueError(f"Git {args[0]} failed (exit {result.returncode}).")
    _commit_workspace(root, message)


IMPORT_SKIP_DIRS = frozenset({
    ".venv", "venv", ".evo-venv", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next", ".nuxt",
    "dist", "build", "target", ".tox",
})
_FORBIDDEN_IMPORT_NAMES = frozenset({".ssh", ".aws", ".gnupg", ".darkbox-profiles", ".kube", ".docker"})
_RUNTIME_ONLY_TOP = frozenset({"BOARD.md", "CAPABILITY_MAP.md", "inbox", "outbox"})
_SECRET_GLOBS = (".env*", "*.pem", "*.key", *sorted(_FORBIDDEN_IMPORT_NAMES))


def _private_name(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name.lower(), pattern) for pattern in _SECRET_GLOBS)


def _nested_patterns(names: Sequence[str]) -> List[str]:
    return [pattern for name in names for pattern in (f"**/{name}", f"**/{name}/**")]


def _protected_patterns(include_runtime_files: bool) -> List[str]:
    patterns = _nested_patterns(_SECRET_GLOBS)
    if not include_runtime_files:
        patterns.extend(sorted(_RUNTIME_ONLY_TOP))
    return patterns


def _check_profile_history(root: pathlib.Path, *, commit: str = "") -> None:
    """Filtering a checkout cannot remove credentials already stored in Git objects."""
    paths = [f":(top,glob,icase){p}" for p in _nested_patterns(sorted(_FORBIDDEN_IMPORT_NAMES))]
    if not commit:
        # Local imports preserve the index, including changes not committed yet.
        staged = _git(root, "ls-files", "-z", "--", *paths, capture_output=True, check=False)
        if staged.returncode or staged.stdout:
            raise ValueError("Check Git index for credential or profile directories before importing.")
    history = _git(root, "log", "--full-history", "-1", "--format=%H", commit or "--all", "--", *paths,
                   capture_output=True, check=False)
    if history.returncode or history.stdout.strip():
        raise ValueError("Check Git history for credential or profile directories before importing or publishing.")


def _resolve_profile_fingerprints(
    profile_dirs: Sequence[pathlib.Path] = (),
    fingerprints: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    if fingerprints is not None:
        return fingerprints
    if not profile_dirs:
        return None
    from .judge import collect_profile_fingerprints

    return collect_profile_fingerprints([pathlib.Path(p).expanduser() for p in profile_dirs if p])


def _commit_workspace(workspace_dir: pathlib.Path, message: str, *, include_runtime_files: bool = False,
                      for_push: bool = False,
                      profile_dirs: Sequence[pathlib.Path] = (),
                      fingerprints: Optional[Dict[str, Any]] = None) -> int:
    """Commit only deliverable changes, returning the number of staged paths."""
    # Match at every depth, including an unborn branch and already staged entries.
    patterns = _protected_patterns(include_runtime_files)

    def run(*args: str) -> bytes:
        result = _git(workspace_dir, *args, capture_output=True, check=False)
        if result.returncode:
            # Hook output can contain private data. Keep it out of HTTP responses.
            raise ValueError(f"Git {args[0]} failed (exit {result.returncode}). Check the local repository and hooks.")
        return result.stdout

    run("reset", "-q", "--", *(f":(top,glob,icase){p}" for p in patterns))
    run("add", "-A", "--", ".", *(f":(top,glob,icase,exclude){p}" for p in patterns))
    count = run("diff", "--cached", "--name-only", "-z").count(b"\0")
    if count:
        if for_push:
            # Also cover tracked build outputs and clean-filter results before
            # creating a local commit that would prevent a simple clean retry.
            eff_fp = _resolve_profile_fingerprints(profile_dirs, fingerprints)
            _check_push_objects(
                workspace_dir,
                run("write-tree").strip().decode("ascii"),
                fingerprints=eff_fp,
            )
        run("commit", "-q", "-m", message)
    return count


def _validate_git_url(raw: str) -> str:
    url = urllib.parse.urlsplit(raw)
    if url.scheme != "https" or not url.hostname:
        raise ValueError("Only public https:// Git URLs are supported for remote import.")
    if url.username is not None or url.password is not None:
        raise ValueError("Git URL must not embed credentials.")
    if any(ch.isspace() or ord(ch) < 32 for ch in raw) or raw.startswith("-"):
        raise ValueError("Malformed Git URL.")
    host = url.hostname.strip().lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        raise ValueError("Refusing to clone from loopback or local hostname.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("Refusing to clone from private or loopback IP address.")
    except ValueError as exc:
        if "Refusing" in str(exc):
            raise
    if not url.path or url.path == "/":
        raise ValueError("Git URL must point to a repository path.")
    return raw


def _validate_local_import_dir(
    raw: str,
    *,
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    arsenal_dir: pathlib.Path,
) -> pathlib.Path:
    if any(ord(ch) < 32 for ch in raw) or raw.startswith("-"):
        raise ValueError("Invalid local source path.")
    cand = pathlib.Path(raw).expanduser()
    if cand.is_symlink():
        raise ValueError("Refusing to import a symlink directory.")
    if not cand.exists() or not cand.is_dir():
        raise ValueError(f"Source directory not found: {raw}")
    resolved = cand.resolve()
    home = pathlib.Path.home().resolve()
    if resolved == resolved.parent or resolved == home:
        raise ValueError("Refusing to import filesystem root or $HOME directly.")
    if any(part.lower() in _FORBIDDEN_IMPORT_NAMES for part in resolved.parts):
        raise ValueError("Refusing to import credential or profile directories.")
    for blocked in (workspace_dir.resolve(), runs_archive_dir.resolve(), arsenal_dir.resolve()):
        if resolved == blocked or blocked.is_relative_to(resolved):
            raise ValueError("Source directory cannot overlap active Foundry factory directories.")
    return resolved


def _copy_import_tree(src: pathlib.Path, dst: pathlib.Path) -> Tuple[int, List[str]]:
    """Copy a local project directory safely, skipping heavy caches, symlinks, and .env secrets."""
    copied = 0
    skipped: List[str] = []
    dst.mkdir(parents=True, exist_ok=True)
    for root_s, dirs, files in os.walk(src, followlinks=False):
        root_p = pathlib.Path(root_s)
        rel_root = root_p.relative_to(src)
        keep_dirs: List[str] = []
        for d in sorted(dirs):
            dp = root_p / d
            if d in IMPORT_SKIP_DIRS or _private_name(d) or dp.is_symlink():
                skipped.append((rel_root / d).as_posix() + "/")
                continue
            keep_dirs.append(d)
        dirs[:] = keep_dirs
        target_dir = dst / rel_root
        target_dir.mkdir(parents=True, exist_ok=True)
        for name in sorted(files):
            fp = root_p / name
            rel = (rel_root / name).as_posix()
            if fp.is_symlink():
                skipped.append(rel)
                continue
            if (_private_name(name) and name != ".env.example") or (rel_root.parts[:1] == (".git",) and "hooks" in rel_root.parts):
                skipped.append(rel)
                continue
            try:
                if fp.is_file():
                    shutil.copy2(fp, target_dir / name)
                    copied += 1
            except OSError:
                skipped.append(rel)
    return copied, skipped


def _prepare_import(workspace_dir: pathlib.Path, eff_title: str, agent_count: int,
                    source_kind: str, src_note: str, imported_files: int, skipped: int) -> None:
    """Finish all fallible initialization inside the disposable staging directory."""
    origin = "uploaded" if source_kind in ("zip", "folder_upload") else "existing"
    (workspace_dir / "inbox").mkdir(exist_ok=True)
    (workspace_dir / "outbox").mkdir(exist_ok=True)

    board = workspace_dir / "BOARD.md"
    if not board_is_safe(workspace_dir):
        raise ValueError("Unsafe BOARD.md")
    if not board.is_file():
        now_s = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        skip_note = f" Skipped {skipped} cache/symlink/secret entries." if skipped else ""
        board.write_text(
            f"# Shared Message Board — {eff_title}\n"
            f"- Imported ({source_kind}): {src_note} at `{now_s}` ({imported_files} files).{skip_note}\n\n"
            f"## [Round 000]\n"
            f"Existing project imported into workspace. All {agent_count} peer agents share this workspace, `BOARD.md`, `PROJECT_BRAIN.md`, and `$EVO_ARSENAL`.\n"
            f"Read existing code, `PROJECT_BRAIN.md`, and tests FIRST before making surgical edits.\n"
            f"Write your round update to `inbox/r<ROUND>_<agent_id>.md` (merged into `BOARD.md` after each round).\n\n",
            encoding="utf-8",
        )

    brain = workspace_dir / "PROJECT_BRAIN.md"
    if not brain.is_file():
        brain.write_text(
            _import_project_brain_text(eff_title, origin, source_kind, imported_files),
            encoding="utf-8",
        )
        _mark_generated_brain(workspace_dir)

    _initialize_git(workspace_dir, f"import {eff_title}")


def import_project(
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    arsenal_dir: pathlib.Path,
    source: str,
    *,
    archive_label: str = "prev_run",
    run_title: str = "",
    agent_count: int = 4,
    allow_local_paths: bool = True,
) -> Dict[str, Any]:
    """Import an existing local folder or public https:// Git repo into active workspace (Archive-First).

    Stages the import into a temporary directory BEFORE archiving the active workspace so a
    missing path or failed git clone never disturbs current work.
    """
    raw = str(source or "").strip()
    if not raw:
        raise ValueError("Import source path or https:// Git URL is required.")
    is_url = bool(re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", raw))
    if not is_url and not allow_local_paths:
        raise ValueError("Local filesystem imports require trusted local access.")

    arsenal_info = ensure_arsenal(arsenal_dir)
    runs_archive_dir.mkdir(parents=True, exist_ok=True)
    parent = workspace_dir.resolve().parent
    parent.mkdir(parents=True, exist_ok=True)
    stage_root = pathlib.Path(tempfile.mkdtemp(prefix=".foundry-import-", dir=str(parent)))
    stage_dir = stage_root / "proj"
    skipped: List[str] = []
    source_kind = "git" if is_url else "local"
    imported_files = 0
    inferred_name = ""

    try:
        if is_url:
            clean_url = _validate_git_url(raw)
            inferred_name = pathlib.PurePosixPath(urllib.parse.urlsplit(clean_url).path).name
            if inferred_name.endswith(".git"):
                inferred_name = inferred_name[:-4]
            env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
            r = subprocess.run(
                ["git", "clone", "--depth", "1", "--single-branch", "--", clean_url, str(stage_dir)],
                capture_output=True, text=True, timeout=120, env=env,
            )
            if r.returncode != 0:
                err_tail = ((r.stderr or r.stdout or "").strip().splitlines() or ["git clone failed"])[-1][:180]
                raise ValueError(f"Git clone failed: {err_tail}")
            # Remove symlinks from the checkout. Check tracked profile paths below.
            for p in list(stage_dir.rglob("*")):
                if p.is_symlink():
                    skipped.append(p.relative_to(stage_dir).as_posix())
                    p.unlink(missing_ok=True)
            imported_files = sum(1 for p in stage_dir.rglob("*") if p.is_file() and ".git" not in p.relative_to(stage_dir).parts)
        else:
            src_dir = _validate_local_import_dir(
                raw, workspace_dir=workspace_dir, runs_archive_dir=runs_archive_dir, arsenal_dir=arsenal_dir
            )
            inferred_name = src_dir.name
            imported_files, skipped = _copy_import_tree(src_dir, stage_dir)

        if (stage_dir / ".git").is_dir():
            # Preserve history only when the import can safely keep it intact.
            _check_profile_history(stage_dir)

        eff_title = (run_title or "").strip() or inferred_name or "Imported Project"
        src_note = raw if source_kind == "git" else pathlib.Path(raw).name
        _prepare_import(stage_dir, eff_title, agent_count, source_kind, f"`{src_note}`", imported_files, len(skipped))
        archived_to = _activate_project(stage_dir, workspace_dir, runs_archive_dir, archive_label)
    finally:
        shutil.rmtree(stage_root, ignore_errors=True)

    return {
        "ok": True,
        "imported": True,
        "source_kind": source_kind,
        "title": eff_title,
        "imported_files": imported_files,
        "skipped_count": len(skipped),
        "skipped_sample": skipped[:12],
        "archived_to": archived_to,
        "workspace": str(workspace_dir),
        "arsenal": arsenal_info,
    }


def _safe_upload_relpath(raw: str) -> Optional[pathlib.PurePosixPath]:
    """Validate an uploaded relative path; reject traversal, absolute paths, and skipped caches/secrets."""
    clean = str(raw or "").replace("\\", "/").strip().lstrip("/")
    if not clean or "\x00" in clean or ":" in clean.split("/", 1)[0]:
        return None
    parts = [p for p in clean.split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        return None
    if any(p in IMPORT_SKIP_DIRS or p == ".git" or _private_name(p) for p in parts[:-1]):
        return None
    if (_private_name(parts[-1]) and parts[-1] != ".env.example") or parts[-1] in IMPORT_SKIP_DIRS:
        return None
    return pathlib.PurePosixPath(*parts)


def import_uploaded_project(
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    arsenal_dir: pathlib.Path,
    *,
    files: Optional[Sequence[Tuple[str, bytes]]] = None,
    zip_bytes: Optional[bytes] = None,
    archive_label: str = "prev_run",
    run_title: str = "",
    agent_count: int = 4,
    max_total_bytes: int = 45 * 1024 * 1024,
    max_files: int = 4000,
) -> Dict[str, Any]:
    """Import a browser-uploaded folder or .zip archive into the active workspace (Archive-First).

    Stages files into a temporary directory before archiving the current workspace, stripping
    any common single top-level folder prefix and automatically skipping secrets/caches/symlinks.
    """
    raw_entries: List[Tuple[str, bytes]] = []
    skipped = 0
    total_bytes = 0

    if zip_bytes is not None:
        try:
            with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                        skipped += 1
                        continue
                    if info.file_size > max_total_bytes:
                        raise ValueError("Uploaded archive exceeds the 45 MB limit.")
                    rel = _safe_upload_relpath(info.filename)
                    if rel is None:
                        skipped += 1
                        continue
                    data = zf.read(info)
                    total_bytes += len(data)
                    if total_bytes > max_total_bytes or len(raw_entries) >= max_files:
                        raise ValueError("Uploaded project exceeds safety size/file limits (45 MB / 4,000 files).")
                    raw_entries.append((rel.as_posix(), data))
        except zipfile.BadZipFile as exc:
            raise ValueError("Invalid .zip file.") from exc
    elif files is not None:
        for raw_path, data in files:
            rel = _safe_upload_relpath(raw_path)
            if rel is None:
                skipped += 1
                continue
            total_bytes += len(data)
            if total_bytes > max_total_bytes or len(raw_entries) >= max_files:
                raise ValueError("Uploaded folder exceeds safety size/file limits (45 MB / 4,000 files).")
            raw_entries.append((rel.as_posix(), data))
    else:
        raise ValueError("No uploaded files or .zip archive provided.")

    if not raw_entries:
        raise ValueError("No importable source files found after skipping .env, .git, and cache folders.")

    top_segments = {p.split("/", 1)[0] for p, _ in raw_entries if "/" in p}
    inferred_name = ""
    if len(top_segments) == 1 and all("/" in p for p, _ in raw_entries):
        prefix = next(iter(top_segments))
        inferred_name = prefix
        raw_entries = [(p.split("/", 1)[1], d) for p, d in raw_entries if p.split("/", 1)[1]]

    arsenal_info = ensure_arsenal(arsenal_dir)
    runs_archive_dir.mkdir(parents=True, exist_ok=True)
    parent = workspace_dir.resolve().parent
    parent.mkdir(parents=True, exist_ok=True)
    stage_root = pathlib.Path(tempfile.mkdtemp(prefix=".foundry-upload-", dir=str(parent)))
    stage_dir = stage_root / "proj"
    try:
        stage_dir.mkdir(parents=True, exist_ok=True)
        stage_resolved = stage_dir.resolve()
        for rel_s, data in raw_entries:
            dest = (stage_dir / rel_s).resolve()
            if not dest.is_relative_to(stage_resolved):
                skipped += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)

        eff_title = (run_title or "").strip() or inferred_name or "Uploaded Project"
        source_kind = "zip" if zip_bytes is not None else "folder_upload"
        _prepare_import(stage_dir, eff_title, agent_count, source_kind, "browser upload", len(raw_entries), skipped)
        archived_to = _activate_project(stage_dir, workspace_dir, runs_archive_dir, archive_label)
    finally:
        shutil.rmtree(stage_root, ignore_errors=True)

    return {
        "ok": True,
        "imported": True,
        "source_kind": source_kind,
        "title": eff_title,
        "imported_files": len(raw_entries),
        "skipped_count": skipped,
        "archived_to": archived_to,
        "workspace": str(workspace_dir),
        "arsenal": arsenal_info,
    }


def _read_board_title(workspace_dir: pathlib.Path) -> str:
    lines = read_board(workspace_dir).splitlines()
    if not lines:
        return ""
    first = lines[0].lstrip("# ").strip()
    cleaned = re.sub(r"^Shared Message Board\s*[-—:]?\s*", "", first, flags=re.IGNORECASE).strip()
    return cleaned or first


def resolve_archived_run(runs_archive_dir: pathlib.Path, run_name: str) -> Optional[pathlib.Path]:
    """Validate and resolve an archived run directory strictly within runs_archive_dir."""
    name = str(run_name or "").strip()
    if not name or "/" in name or "\\" in name or "\0" in name:
        return None
    root = runs_archive_dir.resolve()
    candidate = runs_archive_dir / name
    if candidate.is_symlink():
        return None
    try:
        target = candidate.resolve()
    except OSError:
        return None
    if target == root or not target.is_relative_to(root) or not target.is_dir():
        return None
    return target


def list_runs(workspace_dir: pathlib.Path, runs_archive_dir: pathlib.Path, arsenal_dir: pathlib.Path) -> Dict[str, Any]:
    archived: List[Dict[str, str]] = []
    if runs_archive_dir.is_dir():
        for d in sorted(runs_archive_dir.iterdir()):
            if d.is_dir() and not d.is_symlink():
                title = _read_board_title(d) or d.name.replace("_", " ")
                archived.append({"name": d.name, "path": str(d), "title": title})
    lines = read_board(workspace_dir).splitlines()
    title = lines[0].lstrip("# ").strip() if lines else ""
    return {
        "ok": True,
        "active_workspace": {"path": str(workspace_dir), "title": title},
        "archived_runs": archived,
        "arsenal": ensure_arsenal(arsenal_dir),
    }


def switch_run(
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    run_name: str,
    save_current_as: str = "paused_run",
) -> Dict[str, Any]:
    target = resolve_archived_run(runs_archive_dir, run_name)
    if target is None:
        return {"ok": False, "error": f"Archived run not found: {run_name}"}
    saved_to = _activate_project(target, workspace_dir, runs_archive_dir, save_current_as)
    return {"ok": True, "activated": run_name, "previous_saved_to": saved_to}


def prepare_separate_box(
    runs_archive_dir: pathlib.Path,
    run_name: str,
    *,
    boxes_root: Optional[pathlib.Path] = None,
    verdicts_archive_dir: Optional[pathlib.Path] = None,
) -> Dict[str, Any]:
    """Copy an archived project into an isolated sibling box without touching the active workspace."""
    target = resolve_archived_run(runs_archive_dir, run_name)
    if target is None:
        return {"ok": False, "error": f"Archived run not found: {run_name}"}
    root = (boxes_root or (runs_archive_dir.parent / "darkbox-boxes")).resolve()
    root.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = _safe_slug(run_name, default="box")
    box_dir = root / f"{ts}_{slug}"
    suffix = 1
    while box_dir.exists():
        box_dir = root / f"{ts}_{slug}_{suffix}"
        suffix += 1
    box_dir.mkdir(parents=True, exist_ok=False)
    box_workspace = box_dir / "workspace"
    box_ops = box_dir / "ops"
    box_runs = box_dir / "runs"
    shutil.copytree(target, box_workspace, symlinks=True)
    box_ops.mkdir(parents=True, exist_ok=True)
    box_runs.mkdir(parents=True, exist_ok=True)
    if verdicts_archive_dir is not None and verdicts_archive_dir.is_dir():
        vroot = verdicts_archive_dir.resolve()
        saved_verdicts = verdicts_archive_dir / target.name
        try:
            vresolved = saved_verdicts.resolve()
        except OSError:
            vresolved = None
        if (
            vresolved is not None
            and not saved_verdicts.is_symlink()
            and vresolved != vroot
            and vresolved.is_relative_to(vroot)
            and vresolved.is_dir()
        ):
            shutil.copytree(vresolved, box_ops / "verdicts", symlinks=False)
    title = _read_board_title(box_workspace) or run_name.replace("_", " ")
    return {
        "ok": True,
        "run_name": run_name,
        "title": title,
        "box_dir": str(box_dir),
        "workspace_dir": str(box_workspace),
        "ops_room_dir": str(box_ops),
        "runs_archive_dir": str(box_runs),
    }


def inject_board_note(workspace_dir: pathlib.Path, heading: str, message: str) -> None:
    board = workspace_dir / "BOARD.md"
    now_s = dt.datetime.now().strftime("%H:%M:%S %d/%m")
    with open(board, "a", encoding="utf-8", opener=_report_opener) as fh:
        fh.write(f"\n## [{heading} — {now_s}]\n{message.strip()}\n\n")


def _normalize_agent_vote_key(name: str) -> str:
    return re.sub(r"[-_]+", "-", str(name or "").strip()).casefold()


def merge_inbox_and_commit(
    workspace_dir: pathlib.Path,
    round_num: int,
    *,
    fallback_reports: Optional[Dict[str, str]] = None,
    valid_agents: Optional[Sequence[str]] = None,
    redact_fn: Optional[Callable[[str], str]] = None,
) -> Dict[str, Any]:
    """Prefer authored reports, redact secrets, merge the inbox into BOARD.md and commit the round."""
    from .hygiene import redact_secret_patterns

    eff_redact = redact_fn or redact_secret_patterns
    inbox = workspace_dir / "inbox"
    merged_dir = inbox / "_merged"
    board = workspace_dir / "BOARD.md"
    if inbox.is_symlink() or merged_dir.is_symlink() or not board_is_safe(workspace_dir):
        raise ValueError("Unsafe symlink in round report paths")
    merged_dir.mkdir(parents=True, exist_ok=True)

    # A case-sensitive guest can preserve the display ID (Alpha) even
    # though the prompt requests a lower-case filename (alpha).
    authored = {fp.name.casefold() for fp in inbox.iterdir() if fp.suffix.lower() == ".md"}
    for agent, report in (fallback_reports or {}).items():
        if any(c in agent for c in "/\\:"):
            raise ValueError("Invalid agent ID for round report")
        path = inbox / f"r{round_num:03d}_{agent.lower()}.md"
        if path.name.casefold() in authored:
            continue
        clean_report = eff_redact(report)
        try:
            with path.open("x", encoding="utf-8") as stream:
                stream.write(clean_report + "\n")
        except FileExistsError:
            pass  # An authored report wins, including a concurrent creation.

    allowed_voters: Optional[set[str]] = (
        {_normalize_agent_vote_key(a) for a in valid_agents if str(a or "").strip()}
        if valid_agents is not None
        else None
    )

    files = sorted(f for f in inbox.iterdir() if f.suffix.lower() == ".md" and _single_file(f.lstat()))
    merged: List[str] = []
    redacted_files: List[str] = []
    complete_votes: List[str] = []
    voted: set[str] = set()

    def _archive_report(src_fp: pathlib.Path, clean_content: str, changed: bool, idx: int) -> str:
        safe_name = src_fp.name
        if eff_redact(safe_name) != safe_name:
            safe_name = f"r{round_num:03d}_redacted_{idx:02d}.md"
            changed = True
        dest = merged_dir / safe_name
        if not changed:
            src_fp.replace(dest)
            return safe_name
        with tempfile.NamedTemporaryFile(dir=merged_dir, mode="w", encoding="utf-8", delete=False) as out:
            tmp = pathlib.Path(out.name)
            try:
                out.write(clean_content)
                out.close()
                tmp.replace(dest)
            finally:
                out.close()
                tmp.unlink(missing_ok=True)
        src_fp.unlink(missing_ok=True)
        return safe_name

    if files:
        now_s = dt.datetime.now().strftime("%H:%M:%S %d/%m")
        parts = [f"\n## [Round {round_num:03d} — {now_s}]\n"]
        for idx, fp in enumerate(files):
            with open(fp, encoding="utf-8", errors="ignore", opener=_report_opener) as fh:
                raw_txt = fh.read()
            clean_txt = eff_redact(raw_txt)
            changed = clean_txt != raw_txt
            txt = clean_txt.strip()
            archived_name = _archive_report(fp, clean_txt, changed, idx)
            if changed or archived_name != fp.name:
                redacted_files.append(archived_name)
            if not txt:
                continue
            m = re.fullmatch(r"r(\d+)_(.+)", fp.stem, re.IGNORECASE)
            round_matches = bool(m and int(m.group(1)) == round_num)
            raw_stem = m.group(2) if m else re.sub(r"^r\d+_", "", fp.stem)
            vote_key = _normalize_agent_vote_key(raw_stem)
            label = eff_redact(raw_stem.replace("_", "-"))
            if (
                round_matches
                and (allowed_voters is None or vote_key in allowed_voters)
                and vote_key not in voted
                and re.search(r"STATUS\s*:\s*MISSION_COMPLETE\b", txt, re.IGNORECASE)
            ):
                voted.add(vote_key)
                complete_votes.append(label)
            parts.append(f"### {label}\n{txt[:3500]}\n")
            merged.append(archived_name)
        if len(parts) > 1:
            with open(board, "a", encoding="utf-8", opener=_report_opener) as fh:
                fh.write("\n".join(parts) + "\n")

    code_changes = _commit_workspace(workspace_dir, f"round {round_num:03d}")
    return {
        "ok": True,
        "merged_count": len(merged),
        "files": merged,
        "redacted_files": redacted_files,
        "code_changes": code_changes,
        "complete_votes": complete_votes,
    }


_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,120}$")
_SSH_SCP_REMOTE_RE = re.compile(r"^[A-Za-z0-9._-]+@[A-Za-z0-9.-]+:[A-Za-z0-9._/@-]+$")


def _sanitize_remote_url(raw: str) -> str:
    val = str(raw or "").strip()
    if not val:
        return ""
    if "://" in val:
        try:
            parts = urllib.parse.urlsplit(val)
            host = parts.hostname or ""
            if parts.port:
                host = f"{host}:{parts.port}"
            return urllib.parse.urlunsplit((parts.scheme, host, parts.path, parts.query, ""))
        except ValueError:
            return val
    return val


def _validate_git_branch(raw: str) -> str:
    val = str(raw or "").strip()
    if not val or not _BRANCH_RE.fullmatch(val):
        raise ValueError("Invalid Git branch name.")
    if (
        val.startswith(("-", "/", "."))
        or val.endswith(("/", ".", ".lock"))
        or ".." in val
        or "//" in val
        or "@{" in val
    ):
        raise ValueError("Invalid Git branch name.")
    return val


def _validate_existing_remote_url(raw: str, *, allow_local_remote: bool = False) -> str:
    val = str(raw or "").strip()
    if not val:
        raise ValueError("No Git remote 'origin' configured for this workspace.")
    if any(ord(ch) < 32 for ch in val) or val.startswith("-"):
        raise ValueError("Malformed Git remote URL.")
    if val.lower().startswith(("http://", "https://")):
        return _validate_git_url(val)
    if _SSH_SCP_REMOTE_RE.fullmatch(val) or val.lower().startswith("ssh://"):
        host = val.split("@", 1)[1].split(":", 1)[0] if _SSH_SCP_REMOTE_RE.fullmatch(val) else (urllib.parse.urlsplit(val).hostname or "")
        low = host.strip().lower()
        if not low or low in ("localhost", "localhost.localdomain") or low.endswith(".local"):
            raise ValueError("Refusing local SSH remote.")
        try:
            ip = ipaddress.ip_address(low)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                raise ValueError("Refusing private or loopback SSH remote.")
        except ValueError as exc:
            if "Refusing" in str(exc):
                raise
        return val
    if allow_local_remote:
        return val
    raise ValueError("Only public https:// or host SSH Git remotes are supported.")


def _is_github_https_remote(remote_url: str) -> bool:
    clean = _sanitize_remote_url(remote_url).lower()
    try:
        parsed = urllib.parse.urlsplit(clean)
        return parsed.scheme == "https" and (parsed.hostname or "").rstrip(".") == "github.com"
    except ValueError:
        return False


def _host_git_env(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Build host Git/gh subprocess env, ensuring HOME is set even under minimal systemd services."""
    env = dict(os.environ)
    if not str(env.get("HOME") or "").strip():
        try:
            env["HOME"] = str(pathlib.Path.home())
        except RuntimeError:
            pass
    if extra:
        env.update(extra)
    return env


def host_git_auth_status(*, which_fn=shutil.which) -> Dict[str, Any]:
    """Check whether the host already has GitHub CLI (`gh`) or Git credential helper auth."""
    gh_bin = which_fn("gh")
    base_env = _host_git_env({"NO_COLOR": "1"})
    if gh_bin:
        try:
            r = subprocess.run(
                [gh_bin, "auth", "status", "--hostname", "github.com"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=4,
                env=base_env,
            )
            combined = (r.stdout or "") + "\n" + (r.stderr or "")
            if r.returncode == 0:
                m = re.search(r"Logged in to github\.com account\s+([A-Za-z0-9._-]+)", combined)
                user = m.group(1) if m else ""
                return {"connected": True, "method": "gh", "user": user, "gh_installed": True}
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        r2 = subprocess.run(
            ["git", "config", "--get-all", "credential.helper"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=3,
            env=base_env,
        )
        helpers = [ln.strip() for ln in (r2.stdout or "").splitlines() if ln.strip()]
        if r2.returncode == 0 and helpers:
            return {"connected": True, "method": "credential_helper", "user": "", "gh_installed": bool(gh_bin)}
    except (OSError, subprocess.SubprocessError):
        pass
    return {"connected": False, "method": "none", "user": "", "gh_installed": bool(gh_bin)}


def _gh_credential_git_args(remote_url: str, token: str, *, which_fn=shutil.which) -> List[str]:
    """Auto-bridge signed-in `gh` CLI credentials into Git for github.com HTTPS remotes."""
    if str(token or "").strip() or not _is_github_https_remote(remote_url):
        return []
    gh_bin = which_fn("gh")
    if not gh_bin:
        return []
    st = host_git_auth_status(which_fn=which_fn)
    if not (st.get("connected") and st.get("method") == "gh"):
        return []
    helper = f"!{gh_bin} auth git-credential" if " " not in gh_bin else f'!"{gh_bin}" auth git-credential'
    return ["-c", "credential.https://github.com.helper=", "-c", f"credential.https://github.com.helper={helper}"]


_GH_DEVICE_URL_RE = re.compile(r"https://github\.com/login/device[^\s\)\"']*", re.IGNORECASE)
_GH_DEVICE_CODE_RE = re.compile(r"\b([A-Z0-9]{4}-[A-Z0-9]{4})\b")


class GitHubDeviceLoginManager:
    """Manage 1-click host GitHub Device Login via `gh auth login --web` inside the Git Sync modal."""

    def __init__(
        self,
        *,
        which_fn=shutil.which,
        popen_fn=subprocess.Popen,
        timeout_sec: int = 600,
    ) -> None:
        self.which_fn = which_fn
        self.popen_fn = popen_fn
        self.timeout_sec = max(30, int(timeout_sec))
        self._lock = threading.Lock()
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._latest_id: str = ""

    def _public(self, rec: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "session_id": rec["session_id"],
            "status": rec["status"],
            "verification_url": rec["verification_url"],
            "user_code": rec["user_code"],
            "logged_in": bool(rec["logged_in"]),
            "user": str(rec.get("user") or ""),
            "message": rec["message"],
            "elapsed_sec": round(max(0.0, time.monotonic() - rec["_started"]), 1),
        }

    def start(self, *, initial_wait_sec: float = 3.0) -> Dict[str, Any]:
        gh_bin = self.which_fn("gh")
        if not gh_bin:
            raise FileNotFoundError("GitHub CLI (`gh`) is not installed on the host. Install `gh` or paste a one-time GitHub PAT below.")
        with self._lock:
            for existing in self._sessions.values():
                proc = existing.get("_proc")
                if proc is not None and proc.poll() is None:
                    try:
                        proc.terminate()
                    except OSError:
                        pass

        env = _host_git_env({"BROWSER": "true", "NO_COLOR": "1", "GH_PROMPT_DISABLED": "0"})
        proc = self.popen_fn(
            [gh_bin, "auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )
        sid = "gh-" + uuid.uuid4().hex[:10]
        ready = threading.Event()
        rec: Dict[str, Any] = {
            "session_id": sid,
            "status": "starting",
            "verification_url": "https://github.com/login/device",
            "user_code": "",
            "logged_in": False,
            "user": "",
            "message": "Starting GitHub Device Login…",
            "_started": time.monotonic(),
            "_proc": proc,
        }
        with self._lock:
            self._sessions[sid] = rec
            self._latest_id = sid

        def _nudge_enter() -> None:
            time.sleep(0.8)
            if proc.poll() is None and proc.stdin is not None:
                try:
                    proc.stdin.write("\n")
                    proc.stdin.flush()
                except OSError:
                    pass

        def _reader() -> None:
            chunks: List[str] = []
            try:
                stream = proc.stdout
                if stream is not None:
                    for line in stream:
                        chunks.append(line)
                        joined = "".join(chunks[-30:])
                        um = _GH_DEVICE_URL_RE.search(joined)
                        cm = _GH_DEVICE_CODE_RE.search(re.sub(r"https?://\S+", " ", joined))
                        with self._lock:
                            if um:
                                rec["verification_url"] = um.group(0).rstrip(".,;:")
                            if cm:
                                rec["user_code"] = cm.group(1)
                                if rec["status"] == "starting":
                                    rec["status"] = "awaiting_auth"
                                    rec["message"] = "Open GitHub in your browser and enter the one-time code."
                                ready.set()
                rc = proc.wait(timeout=max(5, self.timeout_sec))
                if rc == 0:
                    try:
                        subprocess.run(
                            [gh_bin, "auth", "setup-git", "--hostname", "github.com"],
                            stdin=subprocess.DEVNULL,
                            capture_output=True,
                            timeout=5,
                            env=_host_git_env(),
                        )
                    except (OSError, subprocess.SubprocessError):
                        pass
                    auth_st = host_git_auth_status(which_fn=self.which_fn)
                    with self._lock:
                        rec["status"] = "logged_in"
                        rec["logged_in"] = True
                        rec["user"] = str(auth_st.get("user") or "")
                        rec["message"] = (
                            f"Signed in to GitHub as {rec['user']} — push/pull works without pasting tokens."
                            if rec["user"]
                            else "Signed in to GitHub — push/pull works without pasting tokens."
                        )
                else:
                    lines = [ln.strip() for ln in "".join(chunks).splitlines() if ln.strip()]
                    tail = lines[-1][:180] if lines else f"exited with status {rc}"
                    with self._lock:
                        rec["status"] = "failed"
                        rec["message"] = f"GitHub login failed: {tail}"
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass
                with self._lock:
                    rec["status"] = "failed"
                    rec["message"] = "GitHub login timed out before authorization completed."
            except OSError as exc:
                with self._lock:
                    rec["status"] = "failed"
                    rec["message"] = f"GitHub login error ({type(exc).__name__})."
            finally:
                ready.set()
                if proc.stdout is not None:
                    proc.stdout.close()
                if proc.stdin is not None:
                    try:
                        proc.stdin.close()
                    except OSError:
                        pass

        threading.Thread(target=_nudge_enter, daemon=True).start()
        threading.Thread(target=_reader, daemon=True).start()
        ready.wait(timeout=max(0.05, float(initial_wait_sec)))
        with self._lock:
            return self._public(rec)

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            rec = self._sessions.get(session_id)
            return self._public(rec) if rec is not None else None

    def latest(self) -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self._latest_id or self._latest_id not in self._sessions:
                return None
            return self._public(self._sessions[self._latest_id])

    def close_all(self) -> None:
        with self._lock:
            for rec in self._sessions.values():
                proc = rec.get("_proc")
                if proc is not None and proc.poll() is None:
                    try:
                        proc.terminate()
                    except OSError:
                        pass


def _github_compare_url(remote_url: str, branch: str, default_branch: str = "main") -> str:
    clean = _sanitize_remote_url(remote_url)
    if not clean or not branch or branch == default_branch:
        return ""
    m = re.search(r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$", clean, re.IGNORECASE)
    if not m:
        return ""
    slug = m.group(1)
    return f"https://github.com/{slug}/compare/{urllib.parse.quote(branch, safe='/')}?expand=1"


@contextlib.contextmanager
def _ephemeral_git_env(token: str = "") -> Iterator[Tuple[Dict[str, str], Any]]:
    """Build a non-interactive Git env using a diskless-token ephemeral GIT_ASKPASS helper."""
    env = _host_git_env({"GIT_TERMINAL_PROMPT": "0"})
    clean_tok = str(token or "").strip()
    if clean_tok and any(ch in clean_tok for ch in ("\n", "\r", "\0")):
        raise ValueError("Invalid Git token.")

    def _scrub(text: str) -> str:
        out = str(text or "")
        if clean_tok:
            out = out.replace(clean_tok, "[REDACTED]")
            enc = urllib.parse.quote(clean_tok, safe="")
            if enc != clean_tok:
                out = out.replace(enc, "[REDACTED]")
        return out

    if not clean_tok:
        yield env, _scrub
        return

    tmp_dir = pathlib.Path(tempfile.mkdtemp(prefix=".foundry-askpass-"))
    try:
        if os.name == "posix":
            os.chmod(tmp_dir, 0o700)
            script = tmp_dir / "askpass.sh"
            script.write_text(
                "#!/bin/sh\n"
                "case \"$1\" in\n"
                "  *Username*|*username*) printf '%s\\n' \"$DARKBOX_GIT_USER\" ;;\n"
                "  *) printf '%s\\n' \"$DARKBOX_GIT_TOKEN\" ;;\n"
                "esac\n",
                encoding="utf-8",
            )
            os.chmod(script, stat.S_IRUSR | stat.S_IXUSR)
        else:
            script = tmp_dir / "askpass.cmd"
            script.write_text(
                "@echo off\r\n"
                "echo %~1 | findstr /I \"Username\" >nul\r\n"
                "if %errorlevel%==0 (\r\n"
                "  echo %DARKBOX_GIT_USER%\r\n"
                ") else (\r\n"
                "  echo %DARKBOX_GIT_TOKEN%\r\n"
                ")\r\n",
                encoding="utf-8",
            )
        env["GIT_ASKPASS"] = str(script)
        env["DARKBOX_GIT_USER"] = "x-access-token"
        env["DARKBOX_GIT_TOKEN"] = clean_tok
        yield env, _scrub
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _classify_dirty_files(workspace_dir: pathlib.Path) -> Tuple[List[str], List[str]]:
    res = _git(workspace_dir, "status", "--porcelain", capture_output=True, text=True, check=False)
    code_dirty: List[str] = []
    runtime_dirty: List[str] = []
    if res.returncode != 0:
        return code_dirty, runtime_dirty
    skip_brain = _untracked_generated_brain(workspace_dir)
    for raw in res.stdout.splitlines():
        if len(raw) < 4:
            continue
        rel = raw[3:].strip().strip('"')
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1].strip().strip('"')
        if skip_brain and rel == "PROJECT_BRAIN.md":
            continue
        top = rel.split("/", 1)[0]
        if top in _RUNTIME_ONLY_TOP or rel in _RUNTIME_ONLY_TOP:
            runtime_dirty.append(rel)
        else:
            code_dirty.append(rel)
    return code_dirty, runtime_dirty


def workspace_git_status(workspace_dir: pathlib.Path) -> Dict[str, Any]:
    """Inspect active workspace Git branch, remote, ahead/behind counts, and dirty file summary."""
    is_repo = workspace_dir.is_dir() and (workspace_dir / ".git").is_dir()
    now_tag = dt.datetime.now().strftime("%Y%m%d-%H%M")
    suggested = f"darkbox/sync-{now_tag}"
    if not is_repo:
        return {
            "ok": True,
            "is_repo": False,
            "branch": "",
            "head": "",
            "head_subject": "",
            "remote_name": "",
            "remote_url": "",
            "has_remote": False,
            "upstream": "",
            "ahead": 0,
            "behind": 0,
            "dirty_code_files": [],
            "dirty_runtime_files": [],
            "recent_commits": [],
            "suggested_branch": suggested,
        }

    def _out(*args: str) -> str:
        r = _git(workspace_dir, *args, capture_output=True, text=True, check=False)
        return r.stdout.strip() if r.returncode == 0 else ""

    branch = _out("symbolic-ref", "--short", "HEAD")
    head = _out("rev-parse", "--short", "HEAD")
    head_subject = _out("log", "-1", "--pretty=%s")[:120]
    remote_raw = _out("remote", "get-url", "origin")
    remote_url = _sanitize_remote_url(remote_raw)
    upstream = _out("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    ahead, behind = 0, 0
    if upstream:
        counts = _out("rev-list", "--left-right", "--count", f"{upstream}...HEAD").split()
        if len(counts) == 2 and counts[0].isdigit() and counts[1].isdigit():
            behind, ahead = int(counts[0]), int(counts[1])
    log_out = _out("log", "-5", "--oneline")
    recent = [ln.strip() for ln in log_out.splitlines() if ln.strip()][:5]
    code_dirty, runtime_dirty = _classify_dirty_files(workspace_dir)
    return {
        "ok": True,
        "is_repo": True,
        "branch": branch,
        "head": head,
        "head_subject": head_subject,
        "remote_name": "origin" if remote_raw else "",
        "remote_url": remote_url,
        "has_remote": bool(remote_raw),
        "upstream": upstream,
        "ahead": ahead,
        "behind": behind,
        "dirty_code_files": code_dirty[:40],
        "dirty_runtime_files": runtime_dirty[:20],
        "recent_commits": recent,
        "suggested_branch": suggested,
    }


def git_pull_workspace(
    workspace_dir: pathlib.Path,
    *,
    branch: str = "",
    token: str = "",
    allow_local_remote: bool = False,
) -> Dict[str, Any]:
    """Safely fast-forward active workspace from `origin` and record `[GIT SYNC]` in `BOARD.md`."""
    if not (workspace_dir / ".git").is_dir():
        raise ValueError("Active workspace is not a Git repository.")
    rem = _git(workspace_dir, "remote", "get-url", "origin", capture_output=True, text=True, check=False)
    remote_raw = rem.stdout.strip() if rem.returncode == 0 else ""
    _validate_existing_remote_url(remote_raw, allow_local_remote=allow_local_remote)

    code_dirty, _ = _classify_dirty_files(workspace_dir)
    if code_dirty:
        sample = ", ".join(code_dirty[:4])
        raise ValueError(
            f"Workspace has {len(code_dirty)} uncommitted code file(s) ({sample}). "
            "Commit or Push/Export your work before pulling from Git."
        )

    cur_branch_res = _git(workspace_dir, "symbolic-ref", "--short", "HEAD", capture_output=True, text=True, check=False)
    cur_branch = cur_branch_res.stdout.strip() if cur_branch_res.returncode == 0 else ""
    target_branch = _validate_git_branch(branch) if branch.strip() else (cur_branch or "main")
    old_head_res = _git(workspace_dir, "rev-parse", "--short", "HEAD", capture_output=True, text=True, check=False)
    old_head = old_head_res.stdout.strip() if old_head_res.returncode == 0 else ""

    gh_args = _gh_credential_git_args(remote_raw, token)
    with _ephemeral_git_env(token) as (env, scrub):
        fetch = _git(
            workspace_dir, *gh_args, "fetch", "--prune", "origin",
            capture_output=True, text=True, timeout=60, env=env, check=False,
        )
        if fetch.returncode != 0:
            err = scrub(((fetch.stderr or fetch.stdout or "").strip().splitlines() or ["git fetch failed"])[-1])[:220]
            raise ValueError(f"Git fetch failed: {err}")

        # Verify remote ref exists before merging.
        ref_check = _git(
            workspace_dir, "rev-parse", "--verify", f"origin/{target_branch}",
            capture_output=True, text=True, check=False,
        )
        if ref_check.returncode != 0:
            raise ValueError(f"Remote branch `origin/{target_branch}` not found.")

        # Park only the untouched scaffold. A remote PROJECT_BRAIN.md must be
        # able to land; any other uncommitted path already blocked this pull.
        brain_path = workspace_dir / "PROJECT_BRAIN.md"
        parked_brain: Optional[str] = None
        try:
            if _untracked_generated_brain(workspace_dir):
                parked_brain = brain_path.read_text(encoding="utf-8")
                brain_path.unlink()
            merge = _git(
                workspace_dir, "merge", "--ff-only", f"origin/{target_branch}",
                capture_output=True, text=True, timeout=30, env=env, check=False,
            )
            if merge.returncode != 0:
                err = scrub(((merge.stderr or merge.stdout or "").strip().splitlines() or ["git merge --ff-only failed"])[-1])[:220]
                raise ValueError(
                    f"Cannot fast-forward cleanly ({err}). Push your local branch or start a New Project from GitHub instead."
                )
        finally:
            if parked_brain is not None and not brain_path.exists():
                brain_path.write_text(parked_brain, encoding="utf-8")

    new_head_res = _git(workspace_dir, "rev-parse", "--short", "HEAD", capture_output=True, text=True, check=False)
    new_head = new_head_res.stdout.strip() if new_head_res.returncode == 0 else ""
    commits: List[str] = []
    if old_head and new_head and old_head != new_head:
        clog = _git(workspace_dir, "log", "--oneline", f"{old_head}..{new_head}", capture_output=True, text=True, check=False)
        commits = [ln.strip() for ln in clog.stdout.splitlines() if ln.strip()][:15]
        summary_lines = "\n".join(f"- `{c}`" for c in commits[:8])
        inject_board_note(
            workspace_dir,
            "GIT SYNC",
            f"Pulled latest commits from `origin/{target_branch}` (`{old_head}` -> `{new_head}`, {len(commits)} commit(s)):\n{summary_lines}",
        )

    return {
        "ok": True,
        "updated": bool(old_head != new_head),
        "branch": target_branch,
        "old_head": old_head,
        "new_head": new_head,
        "commits": commits,
        "status": workspace_git_status(workspace_dir),
    }


def _check_push_objects(
    root: pathlib.Path,
    commit_id: str,
    *,
    fingerprints: Optional[Dict[str, Any]] = None,
) -> None:
    """Scan every unique reachable object, even if origin tracking refs are stale."""
    from .hygiene import scan_git_objects
    from .profile_egress import profile_scan_kwargs

    try:
        hits = scan_git_objects(
            root,
            commit_id,
            git=_git_command(root),
            check_private_ips=True,
            **profile_scan_kwargs(fingerprints),
        )
    except (EOFError, OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ValueError("Secret hygiene check blocked push. Could not verify Git history.") from exc
    if hits:
        oid, label = hits[0]
        raise ValueError(f"Secret hygiene check blocked push ({label} in Git history, object {oid}).")


def git_push_workspace(
    workspace_dir: pathlib.Path,
    *,
    target_branch: str = "",
    remote_url: str = "",
    commit_message: str = "",
    token: str = "",
    include_runtime_files: bool = False,
    allow_local_remote: bool = False,
    profile_dirs: Sequence[pathlib.Path] = (),
    fingerprints: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Safely commit code changes (with secret-hygiene gate) and push non-force to Git remote."""
    from .judge import SECRET_PATTERNS, scan_secret_hygiene
    from .profile_egress import profile_text_contains_secret

    if not workspace_dir.is_dir():
        raise ValueError("Workspace directory not found.")
    if not (workspace_dir / ".git").is_dir():
        _git(workspace_dir, "init", "-q", check=False)

    eff_fp = _resolve_profile_fingerprints(profile_dirs, fingerprints)
    hygiene = scan_secret_hygiene(
        workspace_dir,
        check_private_ips=True,
        profile_dirs=profile_dirs,
        fingerprints=eff_fp,
    )
    if not hygiene.get("clean"):
        raw_hits = hygiene.get("hits") or []
        # `_commit_workspace(..., for_push=True)` excludes `_private_name` files (`.env*`, `*.key`, `*.pem`,
        # `.ssh`, etc.) from Git staging and checks Git history separately; keep blocking every other
        # forbidden file (`id_rsa`, `.netrc`, `.npmrc`, `.pypirc`, `.p12`, ...) and every content hit.
        hits = []
        for h in raw_hits:
            if isinstance(h, str) and h.startswith("forbidden_secret_file:"):
                rel = h.split(":", 1)[1]
                if any(_private_name(part) for part in pathlib.PurePosixPath(rel).parts):
                    continue
            hits.append(h)
        if hits:
            sample = "; ".join(
                f"{h.get('file')}:{h.get('rule')}" if isinstance(h, dict) else str(h)
                for h in hits[:3]
            )
            raise ValueError(f"Secret hygiene check blocked push ({len(hits)} hit(s): {sample}). Remove secrets first.")

    clean_remote_arg = str(remote_url or "").strip()
    existing = _git(workspace_dir, "remote", "get-url", "origin", capture_output=True, text=True, check=False)
    existing_raw = existing.stdout.strip() if existing.returncode == 0 else ""
    if clean_remote_arg and clean_remote_arg != _sanitize_remote_url(existing_raw):
        validated_url = (
            _validate_existing_remote_url(clean_remote_arg, allow_local_remote=allow_local_remote)
            if allow_local_remote
            else _validate_git_url(clean_remote_arg)
        )
        if existing.returncode == 0:
            _git(workspace_dir, "remote", "set-url", "origin", validated_url, check=True)
        else:
            _git(workspace_dir, "remote", "add", "origin", validated_url, check=True)
        remote_raw = validated_url
    else:
        remote_raw = existing_raw
        _validate_existing_remote_url(remote_raw, allow_local_remote=allow_local_remote)

    cur_branch_res = _git(workspace_dir, "symbolic-ref", "--short", "HEAD", capture_output=True, text=True, check=False)
    cur_branch = cur_branch_res.stdout.strip() if cur_branch_res.returncode == 0 else "main"
    eff_branch = _validate_git_branch(target_branch) if target_branch.strip() else f"darkbox/sync-{dt.datetime.now().strftime('%Y%m%d-%H%M')}"

    msg = str(commit_message or "").strip()[:160] or f"DarkBox Foundry AI update ({eff_branch})"
    if (
        any(pattern.search(value) for _, pattern in SECRET_PATTERNS for value in (msg, eff_branch))
        or any(profile_text_contains_secret(value, eff_fp) for value in (msg, eff_branch))
    ):
        raise ValueError("Secret hygiene check blocked push. Check the branch and commit message.")
    committed = bool(
        _commit_workspace(
            workspace_dir,
            msg,
            include_runtime_files=include_runtime_files,
            for_push=True,
            profile_dirs=profile_dirs,
            fingerprints=eff_fp,
        )
    )
    revision = _git(workspace_dir, "rev-parse", "--verify", "HEAD", capture_output=True, text=True)
    if revision.returncode:
        raise ValueError("Nothing to commit in workspace before pushing.")
    commit_id = revision.stdout.strip()

    # A file deleted from the working tree may still be in an older local
    # snapshot. Never publish that history or rewrite it on the user's behalf.
    history = _git(
        workspace_dir, "log", "--full-history", "-1", "--format=%H", commit_id,
        "--not", "--remotes=origin", "--",
        *(f":(top,glob,icase){p}" for p in _protected_patterns(include_runtime_files)),
        ":(top,glob,exclude)**/.env.example", capture_output=True, check=False,
    )
    if history.returncode or history.stdout.strip():
        raise ValueError("Git push blocked. Check local history for private or runtime files before publishing.")

    # Even an existing remote ref or a template called .env.example must
    # never exempt a credential directory from the history check.
    _check_profile_history(workspace_dir, commit=commit_id)
    _check_push_objects(workspace_dir, commit_id, fingerprints=eff_fp)
    gh_args = _gh_credential_git_args(remote_raw, token)
    with _ephemeral_git_env(token) as (env, scrub):
        push = _git(
            workspace_dir, *gh_args, "push", "--no-follow-tags", "origin", f"{commit_id}:refs/heads/{eff_branch}",
            capture_output=True, text=True, timeout=90, env=env, check=False,
        )
        if push.returncode != 0:
            err = scrub(((push.stderr or push.stdout or "").strip().splitlines() or ["git push failed"])[-1])[:220]
            raise ValueError(f"Git push failed: {err}")

    head = _git(workspace_dir, "rev-parse", "--short", commit_id, capture_output=True, text=True, check=True).stdout.strip()
    safe_remote = _sanitize_remote_url(remote_raw)
    pr_url = _github_compare_url(safe_remote, eff_branch, default_branch=cur_branch or "main")
    inject_board_note(
        workspace_dir,
        "GIT PUSH",
        f"Pushed commit `{head}` to `origin/{eff_branch}` (`{safe_remote}`).",
    )
    return {
        "ok": True,
        "branch": eff_branch,
        "head": head,
        "committed": committed,
        "remote_url": safe_remote,
        "pr_url": pr_url,
        "status": workspace_git_status(workspace_dir),
    }


class ZipSecretError(ValueError):
    """Expose only a relative filename and line, never the matching text."""

    def __init__(self, filename: str, line: int, label: str):
        super().__init__(f"Secret hygiene check blocked ZIP export ({label}). Remove secrets first.")
        self.filename = filename
        self.line = line


def export_workspace_zip(
    workspace_dir: pathlib.Path,
    *,
    max_bytes: int = 80 * 1024 * 1024,
    profile_dirs: Sequence[pathlib.Path] = (),
    fingerprints: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Filter paths, then check the exact bytes archived against the shared secret rules."""
    from .hygiene import SECRET_PATTERNS, scan_payload
    from .profile_egress import profile_scan_kwargs, redact_profile_text

    if not workspace_dir.is_dir():
        raise ValueError("Workspace directory not found.")
    eff_fp = _resolve_profile_fingerprints(profile_dirs, fingerprints)
    fp_kwargs = profile_scan_kwargs(eff_fp)
    buf = io.BytesIO()
    total = 0
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root_s, dirs, files in os.walk(workspace_dir, followlinks=False):
            root_p = pathlib.Path(root_s)
            rel_root = root_p.relative_to(workspace_dir)
            keep_dirs = []
            for d in sorted(dirs):
                dp = root_p / d
                if d == ".git" or d in IMPORT_SKIP_DIRS or _private_name(d) or dp.is_symlink():
                    continue
                if not rel_root.parts and d in _RUNTIME_ONLY_TOP:
                    continue
                keep_dirs.append(d)
            dirs[:] = keep_dirs
            for name in sorted(files):
                fp = root_p / name
                if not rel_root.parts and name in _RUNTIME_ONLY_TOP:
                    continue
                if fp.is_symlink() or _private_name(name) or not fp.is_file():
                    continue
                arcname = (rel_root / name).as_posix()
                info = zipfile.ZipInfo.from_file(fp, arcname, strict_timestamps=False)
                remaining = max_bytes - total
                if info.file_size > remaining:
                    raise ValueError("Workspace exceeds 80 MB export limit.")
                # No extension or small-file cutoff here. Archive the checked
                # buffer rather than reopening the path after the scan.
                with fp.open("rb") as stream:
                    payload = stream.read(remaining + 1)
                total += len(payload)
                if total > max_bytes:
                    raise ValueError("Workspace exceeds 80 MB export limit.")
                safe_name = redact_profile_text(arcname, eff_fp)
                if safe_name != arcname:
                    raise ZipSecretError(safe_name, 1, "sensitive_path")
                hits = scan_payload(
                    io.BytesIO(payload),
                    len(payload),
                    suffix=fp.suffix.lower(),
                    check_private_ips=True,
                    **fp_kwargs,
                )
                if hits:
                    member, label = hits[0]
                    # Locate the first offending line for the HUD only after classification.
                    pattern = dict(SECRET_PATTERNS).get(label)
                    text = payload.decode("utf-8", errors="replace") if not member and pattern else ""
                    match = pattern.search(text) if pattern else None
                    line = text.count("\n", 0, match.start()) + 1 if match else 1
                    raise ZipSecretError(safe_name, line, label)
                zf.writestr(info, payload, compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()

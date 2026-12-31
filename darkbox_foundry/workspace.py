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
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple


def _git(workspace_dir: pathlib.Path, *args: str, **kwargs: Any) -> subprocess.CompletedProcess:
    """Run git against workspace_dir safely even across Docker/host UID boundaries and unconfigured hosts."""
    return subprocess.run(
        [
            "git",
            "-c", f"safe.directory={workspace_dir.resolve()}",
            "-c", "user.name=darkbox-foundry",
            "-c", "user.email=foundry@darkbox.local",
            *args,
        ],
        cwd=str(workspace_dir),
        **kwargs,
    )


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

    if new_run and workspace_dir.exists() and any(workspace_dir.iterdir()):
        ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        slug = _safe_slug(archive_label)
        dst = runs_archive_dir / f"{ts}_{slug}"
        suffix = 1
        while dst.exists():
            dst = runs_archive_dir / f"{ts}_{slug}_{suffix}"
            suffix += 1
        shutil.move(str(workspace_dir), str(dst))
        archived_to = str(dst)

    workspace_dir.mkdir(parents=True, exist_ok=True)
    (workspace_dir / "inbox").mkdir(exist_ok=True)
    (workspace_dir / "outbox").mkdir(exist_ok=True)

    board = workspace_dir / "BOARD.md"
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
        brain.write_text(
            f"# Project Brain — {run_title}\n\n"
            "Keep this file concise and factual so every new round or Commander AI inherits verified state.\n\n"
            "## Verified Implemented Features\n"
            "- *(Pending initial build and verification)*\n\n"
            "## Canonical Patterns & Do-Not-Copy Legacy\n"
            "- *(Record the single preferred API/error/test pattern here and flag any legacy workarounds or dead code not to imitate)*\n\n"
            "## Known Limits & Open Blockers\n"
            "- *(None recorded yet)*\n\n"
            "## Architecture Decisions & Next Steps\n"
            "- Read `BOARD.md` and `CAPABILITY_MAP.md`, claim a non-overlapping slice, and verify with real tests.\n",
            encoding="utf-8",
        )

    if not (workspace_dir / ".git").is_dir():
        _git(workspace_dir, "init", "-q", check=False)
        _git(workspace_dir, "config", "user.email", "foundry@darkbox.local", check=False)
        _git(workspace_dir, "config", "user.name", "darkbox-foundry", check=False)
        _git(workspace_dir, "add", "-A", check=False)
        _git(workspace_dir, "commit", "-q", "-m", "init workspace", check=False)

    return {"ok": True, "archived_to": archived_to, "workspace": str(workspace_dir), "arsenal": arsenal_info}


IMPORT_SKIP_DIRS = frozenset({
    ".venv", "venv", ".evo-venv", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next", ".nuxt",
    "dist", "build", "target", ".tox",
})
_FORBIDDEN_IMPORT_NAMES = frozenset({".ssh", ".aws", ".gnupg", ".darkbox-profiles", ".kube", ".docker"})
_SKIP_SECRET_FILES = frozenset({".env", ".env.local", ".env.production", ".env.prod"})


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
    if any(part in _FORBIDDEN_IMPORT_NAMES for part in resolved.parts):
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
            if d in IMPORT_SKIP_DIRS or dp.is_symlink():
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
            if name in _SKIP_SECRET_FILES or (rel_root.parts[:1] == (".git",) and "hooks" in rel_root.parts):
                skipped.append(rel)
                continue
            try:
                if fp.is_file():
                    shutil.copy2(fp, target_dir / name)
                    copied += 1
            except OSError:
                skipped.append(rel)
    return copied, skipped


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
            # Remove any symlinks or cache directories pulled in by git clone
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

        eff_title = (run_title or "").strip() or inferred_name or "Imported Project"
        archived_to = ""
        if workspace_dir.exists() and any(workspace_dir.iterdir()):
            ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            slug = _safe_slug(archive_label)
            dst = runs_archive_dir / f"{ts}_{slug}"
            suffix = 1
            while dst.exists():
                dst = runs_archive_dir / f"{ts}_{slug}_{suffix}"
                suffix += 1
            shutil.move(str(workspace_dir), str(dst))
            archived_to = str(dst)
        elif workspace_dir.exists():
            shutil.rmtree(workspace_dir)

        shutil.move(str(stage_dir), str(workspace_dir))
    finally:
        shutil.rmtree(stage_root, ignore_errors=True)

    (workspace_dir / "inbox").mkdir(exist_ok=True)
    (workspace_dir / "outbox").mkdir(exist_ok=True)

    board = workspace_dir / "BOARD.md"
    if not board.is_file():
        now_s = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        src_note = raw if source_kind == "git" else pathlib.Path(raw).name
        skip_note = f" Skipped {len(skipped)} cache/symlink/secret entries." if skipped else ""
        board.write_text(
            f"# Shared Message Board — {eff_title}\n"
            f"- Imported ({source_kind}): `{src_note}` at `{now_s}` ({imported_files} files).{skip_note}\n\n"
            f"## [Round 000]\n"
            f"Existing project imported into workspace. All {agent_count} peer agents share this workspace, `BOARD.md`, `PROJECT_BRAIN.md`, and `$EVO_ARSENAL`.\n"
            f"Read existing code, `PROJECT_BRAIN.md`, and tests FIRST before making surgical edits.\n"
            f"Write your round update to `inbox/r<ROUND>_<agent_id>.md` (merged into `BOARD.md` after each round).\n\n",
            encoding="utf-8",
        )

    brain = workspace_dir / "PROJECT_BRAIN.md"
    if not brain.is_file():
        brain.write_text(
            f"# Project Brain — {eff_title}\n\n"
            f"Imported from existing {source_kind} project (`{imported_files}` files). Audit existing architecture and tests before changing code.\n\n"
            "## Verified Implemented Features\n"
            "- *(Audit existing repository modules and record verified behavior here)*\n\n"
            "## Canonical Patterns & Do-Not-Copy Legacy\n"
            "- *(Lock the single preferred API/form/error/test pattern before editing; flag stale comments, dead code, or legacy workarounds not to copy)*\n\n"
            "## Known Limits & Open Blockers\n"
            "- *(None recorded yet)*\n\n"
            "## Architecture Decisions & Next Steps\n"
            "- Run existing test suite first, record baseline output, then execute requested changes surgically.\n",
            encoding="utf-8",
        )

    if not (workspace_dir / ".git").is_dir():
        _git(workspace_dir, "init", "-q", check=False)
        _git(workspace_dir, "config", "user.email", "foundry@darkbox.local", check=False)
        _git(workspace_dir, "config", "user.name", "darkbox-foundry", check=False)
        _git(workspace_dir, "add", "-A", check=False)
        _git(workspace_dir, "commit", "-q", "-m", f"import {eff_title}", check=False)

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
    if any(p in IMPORT_SKIP_DIRS or p == ".git" for p in parts[:-1]):
        return None
    if parts[-1] in _SKIP_SECRET_FILES or parts[-1] in IMPORT_SKIP_DIRS:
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
    stage_dir.mkdir(parents=True, exist_ok=True)
    try:
        stage_resolved = stage_dir.resolve()
        for rel_s, data in raw_entries:
            dest = (stage_dir / rel_s).resolve()
            if not dest.is_relative_to(stage_resolved):
                skipped += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)

        eff_title = (run_title or "").strip() or inferred_name or "Uploaded Project"
        archived_to = ""
        if workspace_dir.exists() and any(workspace_dir.iterdir()):
            ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            slug = _safe_slug(archive_label)
            dst = runs_archive_dir / f"{ts}_{slug}"
            suffix = 1
            while dst.exists():
                dst = runs_archive_dir / f"{ts}_{slug}_{suffix}"
                suffix += 1
            shutil.move(str(workspace_dir), str(dst))
            archived_to = str(dst)
        elif workspace_dir.exists():
            shutil.rmtree(workspace_dir)

        shutil.move(str(stage_dir), str(workspace_dir))
    finally:
        shutil.rmtree(stage_root, ignore_errors=True)

    (workspace_dir / "inbox").mkdir(exist_ok=True)
    (workspace_dir / "outbox").mkdir(exist_ok=True)
    source_kind = "zip" if zip_bytes is not None else "folder_upload"
    board = workspace_dir / "BOARD.md"
    if not board.is_file():
        now_s = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        skip_note = f" Skipped {skipped} cache/symlink/secret entries." if skipped else ""
        board.write_text(
            f"# Shared Message Board — {eff_title}\n"
            f"- Imported ({source_kind}): browser upload at `{now_s}` ({len(raw_entries)} files).{skip_note}\n\n"
            f"## [Round 000]\n"
            f"Existing project imported into workspace. All {agent_count} peer agents share this workspace, `BOARD.md`, `PROJECT_BRAIN.md`, and `$EVO_ARSENAL`.\n"
            f"Read existing code, `PROJECT_BRAIN.md`, and tests FIRST before making surgical edits.\n"
            f"Write your round update to `inbox/r<ROUND>_<agent_id>.md` (merged into `BOARD.md` after each round).\n\n",
            encoding="utf-8",
        )
    brain = workspace_dir / "PROJECT_BRAIN.md"
    if not brain.is_file():
        brain.write_text(
            f"# Project Brain — {eff_title}\n\n"
            f"Imported from uploaded {source_kind} project (`{len(raw_entries)}` files). Audit existing architecture and tests before changing code.\n\n"
            "## Verified Implemented Features\n"
            "- *(Audit existing repository modules and record verified behavior here)*\n\n"
            "## Canonical Patterns & Do-Not-Copy Legacy\n"
            "- *(Lock the single preferred API/form/error/test pattern before editing; flag stale comments, dead code, or legacy workarounds not to copy)*\n\n"
            "## Known Limits & Open Blockers\n"
            "- *(None recorded yet)*\n\n"
            "## Architecture Decisions & Next Steps\n"
            "- Run existing test suite first, record baseline output, then execute requested changes surgically.\n",
            encoding="utf-8",
        )

    _git(workspace_dir, "init", "-q", check=False)
    _git(workspace_dir, "config", "user.email", "foundry@darkbox.local", check=False)
    _git(workspace_dir, "config", "user.name", "darkbox-foundry", check=False)
    _git(workspace_dir, "add", "-A", check=False)
    _git(workspace_dir, "commit", "-q", "-m", f"import {eff_title}", check=False)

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
    board = workspace_dir / "BOARD.md"
    if not board.is_file() or board.is_symlink():
        return ""
    lines = board.read_text(encoding="utf-8", errors="ignore").splitlines()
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
    title = ""
    if (workspace_dir / "BOARD.md").is_file():
        lines = (workspace_dir / "BOARD.md").read_text(encoding="utf-8", errors="ignore").splitlines()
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
    saved_to = ""
    if workspace_dir.exists() and any(workspace_dir.iterdir()):
        ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        slug = _safe_slug(save_current_as)
        dst = runs_archive_dir / f"{ts}_{slug}"
        suffix = 1
        while dst.exists():
            dst = runs_archive_dir / f"{ts}_{slug}_{suffix}"
            suffix += 1
        shutil.move(str(workspace_dir), str(dst))
        saved_to = str(dst)
    elif workspace_dir.exists():
        shutil.rmtree(workspace_dir)
    shutil.move(str(target), str(workspace_dir))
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
    with board.open("a", encoding="utf-8") as fh:
        fh.write(f"\n## [{heading} — {now_s}]\n{message.strip()}\n\n")


def merge_inbox_and_commit(workspace_dir: pathlib.Path, round_num: int) -> Dict[str, Any]:
    """Merge `inbox/*.md` into `BOARD.md`, count `STATUS: MISSION_COMPLETE` votes and substantive file changes, then git commit."""
    inbox = workspace_dir / "inbox"
    merged_dir = inbox / "_merged"
    merged_dir.mkdir(parents=True, exist_ok=True)
    board = workspace_dir / "BOARD.md"

    files = sorted(f for f in inbox.glob("*.md") if f.is_file()) if inbox.is_dir() else []
    merged: List[str] = []
    complete_votes: List[str] = []

    if files:
        now_s = dt.datetime.now().strftime("%H:%M:%S %d/%m")
        parts = [f"\n## [Round {round_num:03d} — {now_s}]\n"]
        for fp in files:
            txt = fp.read_text(encoding="utf-8", errors="ignore").strip()
            if not txt:
                shutil.move(str(fp), str(merged_dir / fp.name))
                continue
            stem = re.sub(r"^r\d+_", "", fp.stem)
            label = stem.replace("_", "-")
            if re.search(r"STATUS\s*:\s*MISSION_COMPLETE\b", txt, re.IGNORECASE):
                complete_votes.append(label)
            parts.append(f"### {label}\n{txt[:3500]}\n")
            merged.append(fp.name)
            shutil.move(str(fp), str(merged_dir / fp.name))
        if len(parts) > 1:
            with board.open("a", encoding="utf-8") as fh:
                fh.write("\n".join(parts) + "\n")

    st = _git(workspace_dir, "status", "--porcelain", capture_output=True, text=True).stdout
    code_changes = 0
    for ln in st.splitlines():
        rel = ln[3:].strip().strip('"')
        if rel and rel not in ("BOARD.md", "CAPABILITY_MAP.md") and not rel.startswith("inbox/"):
            code_changes += 1

    _git(workspace_dir, "add", "-A", check=False)
    _git(workspace_dir, "commit", "-q", "-m", f"round {round_num:03d}", check=False)
    return {
        "ok": True,
        "merged_count": len(merged),
        "files": merged,
        "code_changes": code_changes,
        "complete_votes": complete_votes,
    }


_RUNTIME_ONLY_TOP = frozenset({"BOARD.md", "CAPABILITY_MAP.md", "inbox", "outbox"})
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
    for raw in res.stdout.splitlines():
        if len(raw) < 4:
            continue
        rel = raw[3:].strip().strip('"')
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1].strip().strip('"')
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

        merge = _git(
            workspace_dir, "merge", "--ff-only", f"origin/{target_branch}",
            capture_output=True, text=True, timeout=30, env=env, check=False,
        )
        if merge.returncode != 0:
            err = scrub(((merge.stderr or merge.stdout or "").strip().splitlines() or ["git merge --ff-only failed"])[-1])[:220]
            raise ValueError(
                f"Cannot fast-forward cleanly ({err}). Push your local branch or start a New Project from GitHub instead."
            )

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


def git_push_workspace(
    workspace_dir: pathlib.Path,
    *,
    target_branch: str = "",
    remote_url: str = "",
    commit_message: str = "",
    token: str = "",
    include_runtime_files: bool = False,
    allow_local_remote: bool = False,
) -> Dict[str, Any]:
    """Safely commit code changes (with secret-hygiene gate) and push non-force to Git remote."""
    from .judge import scan_secret_hygiene

    if not workspace_dir.is_dir():
        raise ValueError("Workspace directory not found.")
    if not (workspace_dir / ".git").is_dir():
        _git(workspace_dir, "init", "-q", check=False)

    hygiene = scan_secret_hygiene(workspace_dir, check_private_ips=False)
    if not hygiene.get("clean"):
        hits = hygiene.get("hits") or []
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

    has_head = _git(workspace_dir, "rev-parse", "--verify", "HEAD", capture_output=True, text=True, check=False).returncode == 0
    # Stage workspace changes, excluding untracked runtime files and .env secrets.
    tracked_runtime = set()
    if not include_runtime_files and has_head:
        for rt in _RUNTIME_ONLY_TOP:
            chk = _git(workspace_dir, "ls-files", "--error-unmatch", rt, capture_output=True, text=True, check=False)
            if chk.returncode == 0:
                tracked_runtime.add(rt)

    _git(workspace_dir, "add", "-A", check=False)
    unstage_paths: List[str] = list(_SKIP_SECRET_FILES)
    if not include_runtime_files:
        for rt in _RUNTIME_ONLY_TOP:
            if rt not in tracked_runtime:
                unstage_paths.append(rt)
    for rel_path in unstage_paths:
        if has_head:
            _git(workspace_dir, "reset", "-q", "HEAD", "--", rel_path, check=False)
        else:
            _git(workspace_dir, "rm", "-q", "--cached", "-r", "--ignore-unmatch", "--", rel_path, check=False)

    staged_diff = (
        _git(workspace_dir, "diff", "--cached", "--quiet", check=False).returncode != 0
        if has_head
        else bool(_git(workspace_dir, "ls-files", "--cached", capture_output=True, text=True, check=False).stdout.strip())
    )
    committed = False
    if staged_diff or not has_head:
        msg = str(commit_message or "").strip()[:160] or f"DarkBox Foundry AI update ({eff_branch})"
        c_res = _git(workspace_dir, "commit", "-q", "-m", msg, capture_output=True, text=True, check=False)
        if c_res.returncode == 0:
            committed = True
        elif not has_head:
            raise ValueError("Nothing to commit in workspace before pushing.")

    gh_args = _gh_credential_git_args(remote_raw, token)
    with _ephemeral_git_env(token) as (env, scrub):
        push = _git(
            workspace_dir, *gh_args, "push", "origin", f"HEAD:refs/heads/{eff_branch}",
            capture_output=True, text=True, timeout=90, env=env, check=False,
        )
        if push.returncode != 0:
            err = scrub(((push.stderr or push.stdout or "").strip().splitlines() or ["git push failed"])[-1])[:220]
            raise ValueError(f"Git push failed: {err}")

    head = _git(workspace_dir, "rev-parse", "--short", "HEAD", capture_output=True, text=True, check=False).stdout.strip()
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


def export_workspace_zip(workspace_dir: pathlib.Path, *, max_bytes: int = 80 * 1024 * 1024) -> bytes:
    """Package active workspace files into a clean .zip archive (skipping .git, caches, symlinks, and .env secrets)."""
    if not workspace_dir.is_dir():
        raise ValueError("Workspace directory not found.")
    buf = io.BytesIO()
    total = 0
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root_s, dirs, files in os.walk(workspace_dir, followlinks=False):
            root_p = pathlib.Path(root_s)
            rel_root = root_p.relative_to(workspace_dir)
            keep_dirs = []
            for d in sorted(dirs):
                dp = root_p / d
                if d == ".git" or d in IMPORT_SKIP_DIRS or dp.is_symlink():
                    continue
                if rel_root.parts == ("inbox",) and d == "_merged":
                    continue
                keep_dirs.append(d)
            dirs[:] = keep_dirs
            for name in sorted(files):
                fp = root_p / name
                if fp.is_symlink() or name in _SKIP_SECRET_FILES or not fp.is_file():
                    continue
                try:
                    size = fp.stat().st_size
                except OSError:
                    continue
                total += size
                if total > max_bytes:
                    raise ValueError("Workspace exceeds 80 MB export limit.")
                arcname = (rel_root / name).as_posix()
                zf.write(fp, arcname)
    return buf.getvalue()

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

import datetime as dt
import io
import ipaddress
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import zipfile
from typing import Any, Dict, List, Optional, Sequence, Tuple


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

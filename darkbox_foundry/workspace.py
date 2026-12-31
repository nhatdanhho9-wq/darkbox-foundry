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
import pathlib
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional


def _git(workspace_dir: pathlib.Path, *args: str, **kwargs: Any) -> subprocess.CompletedProcess:
    """Run git against workspace_dir safely even across Docker/host UID boundaries."""
    return subprocess.run(
        ["git", "-c", f"safe.directory={workspace_dir.resolve()}", *args],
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

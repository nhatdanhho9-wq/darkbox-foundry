"""Universal Rule & Skill Synchronizer across multi-vendor CLI profiles.

Write ONE shared `AGENTS.md` (rules) and ONE `skills/<name>/SKILL.md` library,
and sync them automatically into the native discovery paths of every vendor:
  - codex:    `<profile>/AGENTS.md` + `<profile>/skills/<name>`
  - grok:     `<profile>/.grok/AGENTS.md` + `<profile>/.grok/GROK.md` + `<profile>/.grok/skills/<name>`
  - claude:   `<profile>/.claude/CLAUDE.md` + `<profile>/.claude/skills/<name>`
  - agy:      `<profile>/.gemini/GEMINI.md` + `<profile>/.gemini/config/skills/<name>`
  - opencode: `<profile>/.config/opencode/AGENTS.md` + `<profile>/.config/opencode/skills/<name>`
"""
from __future__ import annotations

import filecmp
import os
import pathlib
import shutil
from typing import Dict, Iterable, List, Optional, Union

from .adapters import AgentSpec


def _matches_copy(src: pathlib.Path, dst: pathlib.Path) -> bool:
    if src.is_symlink() or dst.is_symlink():
        return src.is_symlink() and dst.is_symlink() and src.readlink() == dst.readlink()
    if src.is_file():
        return (dst.is_file() and (src.stat().st_mode ^ dst.stat().st_mode) & 0o111 == 0
                and filecmp.cmp(src, dst, shallow=False))
    if not src.is_dir() or not dst.is_dir():
        return False
    names = {p.name for p in src.iterdir()}
    return names == {p.name for p in dst.iterdir()} and all(
        _matches_copy(src / name, dst / name) for name in names
    )


def _next_backup_path(backup_dir: pathlib.Path, stem: str) -> pathlib.Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / f"{stem}.foundry-backup"
    suffix = 1
    while os.path.lexists(backup):
        backup = backup_dir / f"{stem}.foundry-backup-{suffix}"
        suffix += 1
    return backup


def _quarantine_legacy_backups(skill_target_dir: pathlib.Path, backup_root: pathlib.Path) -> List[str]:
    """Move legacy `.foundry-backup*` entries OUT of `skills/` so CLIs never load them as active skills."""
    moved: List[str] = []
    if not skill_target_dir.is_dir():
        return moved
    for item in sorted(skill_target_dir.iterdir()):
        if ".foundry-backup" not in item.name:
            continue
        stem = item.name.lstrip(".").split(".foundry-backup")[0] or "legacy"
        dest = _next_backup_path(backup_root, stem)
        try:
            item.rename(dest)
            moved.append(str(dest))
        except OSError:
            continue
    return moved


def _link_or_copy(
    src: pathlib.Path,
    dst: pathlib.Path,
    *,
    portable: bool,
    backups: List[str],
    backup_root: Optional[pathlib.Path] = None,
) -> str:
    """Keep previous user files outside vendor `skills/` directories so CLIs never double-load backups."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.resolve() == src and (not portable or not dst.is_symlink()):
        return "unchanged"
    if not dst.is_symlink() and dst.exists() and _matches_copy(src, dst):
        return "unchanged"
    if src.is_dir() and (src in dst.parents or dst in src.parents):
        raise ValueError(f"Overlapping skill directories: {src} and {dst}")

    backup = None
    if dst.is_symlink() or dst.exists():
        if backup_root is not None:
            backup = _next_backup_path(backup_root, dst.name)
        else:
            backup = dst.with_name(f".{dst.name}.foundry-backup")
            suffix = 1
            while os.path.lexists(backup):
                backup = dst.with_name(f".{dst.name}.foundry-backup-{suffix}")
                suffix += 1
        dst.rename(backup)
        backups.append(str(backup))
    try:
        if not portable:
            try:
                dst.symlink_to(src, target_is_directory=src.is_dir())
                return "symlink"
            except OSError:
                pass  # Symlinks may be unavailable on Windows.
        if src.is_dir():
            shutil.copytree(src, dst, symlinks=True)
        else:
            shutil.copy2(src, dst)
        return "copy"
    except OSError:
        if backup and not os.path.lexists(dst):
            backup.rename(dst)
        raise


def _vendor_targets(adapter: str, profile_dir: pathlib.Path) -> tuple[List[pathlib.Path], pathlib.Path]:
    ad = adapter.strip().lower()
    if ad == "codex":
        return [profile_dir / "AGENTS.md"], profile_dir / "skills"
    if ad == "grok":
        return [profile_dir / ".grok" / "AGENTS.md", profile_dir / ".grok" / "GROK.md"], profile_dir / ".grok" / "skills"
    if ad == "claude":
        return [profile_dir / ".claude" / "CLAUDE.md"], profile_dir / ".claude" / "skills"
    if ad == "agy":
        return [profile_dir / ".gemini" / "GEMINI.md"], profile_dir / ".gemini" / "config" / "skills"
    if ad == "opencode":
        return [profile_dir / ".config" / "opencode" / "AGENTS.md"], profile_dir / ".config" / "opencode" / "skills"
    return [profile_dir / "AGENTS.md"], profile_dir / "skills"


def discover_skill_dirs(skill_roots: Iterable[pathlib.Path]) -> List[pathlib.Path]:
    """Collect unique `<name>/SKILL.md` directories across static + Arsenal skill roots."""
    found: Dict[str, pathlib.Path] = {}
    for root in skill_roots:
        if not root.is_dir():
            continue
        for item in sorted(root.iterdir()):
            metadata = item / "SKILL.md"
            if not item.is_symlink() and item.is_dir() and not metadata.is_symlink() and metadata.is_file():
                found[item.name] = item.resolve()
    return [found[k] for k in sorted(found)]


def resolve_skill_roots(
    skill_roots: Iterable[pathlib.Path],
    *,
    extra_skill_dirs: Iterable[Union[str, pathlib.Path]] = (),
    base_dir: Optional[pathlib.Path] = None,
) -> List[pathlib.Path]:
    """Combine core skill roots with `[environment].extra_skill_dirs` cleanly."""
    resolved: List[pathlib.Path] = []
    for root in skill_roots:
        p = pathlib.Path(root).expanduser().resolve()
        if p not in resolved:
            resolved.append(p)
    for raw in extra_skill_dirs:
        s = str(raw or "").strip()
        if not s:
            continue
        p = pathlib.Path(s).expanduser()
        if not p.is_absolute() and base_dir is not None:
            p = (base_dir / p).resolve()
        else:
            p = p.resolve()
        if p not in resolved:
            resolved.append(p)
    return resolved


def sync_all_profiles(
    agents: Iterable[AgentSpec],
    *,
    rules_file: Optional[pathlib.Path],
    skill_roots: Iterable[pathlib.Path],
    extra_skill_dirs: Iterable[Union[str, pathlib.Path]] = (),
    base_dir: Optional[pathlib.Path] = None,
    portable: bool = False,
    skip_skills: Iterable[str] = (),
) -> Dict[str, object]:
    """Sync one canonical rules file and all `SKILL.md` directories into every agent profile."""
    combined_roots = resolve_skill_roots(skill_roots, extra_skill_dirs=extra_skill_dirs, base_dir=base_dir)
    skipped_names = {str(name) for name in skip_skills if name}
    skill_dirs = [sd for sd in discover_skill_dirs(combined_roots) if sd.name not in skipped_names]
    synced_profiles: List[Dict[str, object]] = []
    seen_profiles: set[tuple[str, str]] = set()

    for spec, path in ((agent, p) for agent in agents for p in agent.profile_dirs):
        prof = pathlib.Path(path).expanduser().resolve()
        key = (spec.adapter.lower(), str(prof))
        if key in seen_profiles:
            continue
        seen_profiles.add(key)
        prof.mkdir(parents=True, exist_ok=True)
        rule_targets, skill_target_dir = _vendor_targets(spec.adapter, prof)
        backup_root = prof / ".foundry-backups"
        if skill_target_dir.resolve() != skill_target_dir or backup_root.is_symlink():
            raise ValueError("Refusing to sync through a symlinked profile directory")
        skill_target_dir.mkdir(parents=True, exist_ok=True)

        backups: List[str] = _quarantine_legacy_backups(skill_target_dir, backup_root)
        rule_modes: List[str] = []
        if rules_file and rules_file.is_file():
            src_rule = rules_file.resolve()
            for rt in rule_targets:
                rule_modes.append(
                    _link_or_copy(src_rule, rt, portable=portable, backups=backups, backup_root=backup_root)
                )

        linked_skills = 0
        for sd in skill_dirs:
            # Never overwrite vendor bundled `.system` folders
            if sd.name.startswith("."):
                continue
            _link_or_copy(
                sd, skill_target_dir / sd.name, portable=portable, backups=backups, backup_root=backup_root
            )
            linked_skills += 1

        synced_profiles.append({
            "adapter": spec.adapter,
            "profile_dir": str(prof),
            "rules_synced": len(rule_modes),
            "skills_synced": linked_skills,
            "backups": backups,
        })

    return {
        "ok": True,
        "profiles_count": len(synced_profiles),
        "skills_discovered": len(skill_dirs),
        "skill_roots": [str(p) for p in combined_roots],
        "profiles": synced_profiles,
    }

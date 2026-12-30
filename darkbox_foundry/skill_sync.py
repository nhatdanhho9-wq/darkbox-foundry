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

import os
import pathlib
import shutil
from typing import Dict, Iterable, List, Optional

from .adapters import AgentSpec


def _link_or_copy(src: pathlib.Path, dst: pathlib.Path) -> str:
    """Create a symlink where supported, falling back cleanly to file/dir copy on restricted Windows."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_symlink():
        dst.unlink()
    elif dst.exists():
        if dst.is_dir():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    try:
        dst.symlink_to(src, target_is_directory=src.is_dir())
        return "symlink"
    except OSError:
        if src.is_dir():
            shutil.copytree(src, dst)
        else:
            shutil.copy2(src, dst)
        return "copy"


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
            if item.is_dir() and (item / "SKILL.md").is_file():
                found[item.name] = item.resolve()
    return [found[k] for k in sorted(found)]


def sync_all_profiles(
    agents: Iterable[AgentSpec],
    *,
    rules_file: Optional[pathlib.Path],
    skill_roots: Iterable[pathlib.Path],
) -> Dict[str, object]:
    """Sync one canonical rules file and all `SKILL.md` directories into every agent profile."""
    skill_dirs = discover_skill_dirs(skill_roots)
    synced_profiles: List[Dict[str, object]] = []
    seen_profiles: set[tuple[str, str]] = set()

    for spec in agents:
        prof = pathlib.Path(spec.profile_dir).expanduser().resolve()
        key = (spec.adapter.lower(), str(prof))
        if key in seen_profiles:
            continue
        seen_profiles.add(key)
        prof.mkdir(parents=True, exist_ok=True)
        rule_targets, skill_target_dir = _vendor_targets(spec.adapter, prof)
        skill_target_dir.mkdir(parents=True, exist_ok=True)

        rule_modes: List[str] = []
        if rules_file and rules_file.is_file():
            src_rule = rules_file.resolve()
            for rt in rule_targets:
                rule_modes.append(_link_or_copy(src_rule, rt))

        linked_skills = 0
        for sd in skill_dirs:
            # Never overwrite vendor bundled `.system` folders
            if sd.name.startswith("."):
                continue
            _link_or_copy(sd, skill_target_dir / sd.name)
            linked_skills += 1

        synced_profiles.append({
            "adapter": spec.adapter,
            "profile_dir": str(prof),
            "rules_synced": len(rule_modes),
            "skills_synced": linked_skills,
        })

    return {
        "ok": True,
        "profiles_count": len(synced_profiles),
        "skills_discovered": len(skill_dirs),
        "profiles": synced_profiles,
    }

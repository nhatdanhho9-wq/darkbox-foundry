---
name: darkbox-self-evolving-memory
description: Continuously capture verified project memory (PROJECT_BRAIN.md) and reusable cross-project tools, libraries, and skills into $EVO_ARSENAL so the factory compounds capability over time.
---

# DarkBox Self-Evolving Memory & Arsenal Skill

Turn every finished round into compounding institutional memory without bloating context windows:

1. **Per-project memory (`PROJECT_BRAIN.md`):** Keep a concise, factual root summary of what is verified working, known limits, live URLs/endpoints, architectural decisions, and open blockers. Replace stale notes instead of appending endless logs.
2. **Dual Skill Standard in Shared Arsenal (`$EVO_ARSENAL` — Soft Skill + Hard Skill):**
   - **Soft Skill (`$EVO_ARSENAL/skills/<name>/SKILL.md`):** concise playbook, mental model, judgment criteria, and anti-patterns for decisions that require engineering taste.
   - **Hard Skill (`$EVO_ARSENAL/skills/<name>/SKILL.md` + executable `$EVO_ARSENAL/skills/<name>/scripts/<tool>.py` or `$EVO_ARSENAL/bin/<tool>`):** deterministic, self-contained CLI/script that checks or automates a recurring cross-project workflow and exits cleanly with `0` (PASS) or `1` (FAIL) plus structured JSON output.
   - **Rule of thumb:** NEVER stop at a prose-only Soft Skill when a check can be mechanized! Whenever a recurring bug, UI overflow/contrast flaw, secret leak, manifest drift, or onboarding check can be verified programmatically across projects, **ship it as a Hard Skill** (`SKILL.md` + tested `scripts/<tool>.py` inside `$EVO_ARSENAL/skills/<name>/`, or a compiled CLI in `$EVO_ARSENAL/bin/` + library in `$EVO_ARSENAL/lib/`).
   - Record a concise 1–3 line entry in `$EVO_ARSENAL/CATALOG.md` with exact invocation syntax and verification proof. Every clean skill directory under `$EVO_ARSENAL/skills/<name>/` (including its `scripts/`) is auto-synced to ALL vendor CLIs across `local`, `docker`, and `ssh` backends after every round.
3. **Hard-Gate-First (`Error → Gate`, never rely on prose rules alone):** Whenever the Operator or Zone 2 Council catches a recurring mistake more than once, **convert it into a deterministic hard guardrail** first — an automated regression test, linter/typecheck rule, Layer 1 `verify_cmd` check, or reusable Hard Skill script that fails automatically. Add prose rules only for judgment calls that cannot be checked mechanically.
4. **Mandatory Completion Distillation Gate (before `STATUS: MISSION_COMPLETE`):** Every run that finishes a milestone MUST execute this 3-part retrospective:
   - **Update `.md` memory:** Refresh `PROJECT_BRAIN.md` (Verified Features, Canonical Patterns & Do-Not-Copy Legacy, Known Limits, Exact Test Commands).
   - **Lock recurring traps as tests:** Confirm every defect caught by tests, Judges, or Operator has an automated regression gate.
   - **Distill reusable Soft or Hard Skill (if earned):** If a reusable tool, verification script, debugging recipe, or workflow pattern emerged, package a lean **Hard Skill** (`$EVO_ARSENAL/skills/<name>/SKILL.md` + `scripts/<tool>.py`) or **Soft Skill** (`SKILL.md`) + `$EVO_ARSENAL/CATALOG.md` entry (auto-synced to all vendors after every round); if nothing genuinely reusable emerged, explicitly record `RETRO: no new reusable skill needed` instead of creating fluff.
5. **Stay lean & clean:** Keep every `SKILL.md` short, concrete, and non-overlapping (avoid skill bloat); never write secrets, OAuth tokens, private emails, or internal LAN IPs into `PROJECT_BRAIN.md`, `CATALOG.md`, or skills.

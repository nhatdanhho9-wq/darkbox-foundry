---
name: darkbox-self-evolving-memory
description: Continuously capture verified project memory (PROJECT_BRAIN.md) and reusable cross-project tools, libraries, and skills into $EVO_ARSENAL so the factory compounds capability over time.
---

# DarkBox Self-Evolving Memory & Arsenal Skill

Turn every finished round into compounding institutional memory without bloating context windows:

1. **Per-project memory (`PROJECT_BRAIN.md`):** Keep a concise, factual root summary of what is verified working, known limits, live URLs/endpoints, architectural decisions, and open blockers. Replace stale notes instead of appending endless logs.
2. **Cross-project Shared Arsenal (`$EVO_ARSENAL`):** When you build a verified, reusable CLI binary, helper library, or debugging playbook that future projects will benefit from:
   - Place compiled tools in `$EVO_ARSENAL/bin/` (`$PATH`), reusable libraries in `$EVO_ARSENAL/lib/` (`$PYTHONPATH`), and reusable playbooks in `$EVO_ARSENAL/skills/<skill-name>/SKILL.md`.
   - Record a concise 1–3 line entry in `$EVO_ARSENAL/CATALOG.md` with exact invocation syntax and verification proof.
3. **Hard-Gate-First (`Error → Gate`, never rely on prose rules alone):** Whenever the Operator or Zone 2 Council catches a recurring mistake more than once, **convert it into a deterministic hard guardrail** first — an automated regression test, linter/typecheck rule, or Layer 1 `verify_cmd` check that fails the build automatically. Then add a crisp 1-line rule or focused `SKILL.md` only for judgment calls that cannot be checked mechanically.
4. **Mandatory Completion Distillation Gate (before `STATUS: MISSION_COMPLETE`):** Every run that finishes a milestone MUST execute this 3-part retrospective:
   - **Update `.md` memory:** Refresh `PROJECT_BRAIN.md` (Verified Features, Canonical Patterns & Do-Not-Copy Legacy, Known Limits, Exact Test Commands).
   - **Lock recurring traps as tests:** Confirm every defect caught by tests, Judges, or Operator has an automated regression gate.
   - **Distill reusable skill (if earned):** If a reusable tool, debugging recipe, or workflow pattern emerged, write a lean `$EVO_ARSENAL/skills/<skill-name>/SKILL.md` + `$EVO_ARSENAL/CATALOG.md` entry (auto-synced to all vendors after every round); if nothing genuinely reusable emerged, explicitly record `RETRO: no new reusable skill needed` instead of creating fluff.
5. **Stay lean & clean:** Keep every `SKILL.md` short, concrete, and non-overlapping (avoid skill bloat); never write secrets, OAuth tokens, private emails, or internal LAN IPs into `PROJECT_BRAIN.md`, `CATALOG.md`, or skills.

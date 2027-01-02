# Shared Multi-Agent Rules (`AGENTS.md`)

Synced automatically across every configured CLI adapter (`codex`, `grok`, `claude`, `agy`, `opencode`).

## Zone 1 self-trial
For every project type, build and run a clean, isolated self-trial and verification harness before handoff.
Start in a fresh temporary directory or disposable container. Use test data and a dedicated port when needed.
Exercise the real entry point, one normal user journey, and one failure case. Assert the observable results.
For any UI, capture desktop and mobile screenshots in `screenshots/` and inspect them for clipping and overlap.
Record commands, exit codes, and evidence paths on the board. Stop services and clean temporary resources.
If a required device or service is unavailable, report `ACTION_NEEDED:` with the exact missing prerequisite.

## Core Engineering Discipline (Hard Box, Free Brains)
DarkBox enforces **hard outer walls** (sandbox isolation, zero-secret hygiene, zero stubs, real end-to-end verification) so agents can exercise **maximum autonomous principal-level judgment inside**: never behave like a passive ticket-taker.
1. **Investigate & Trace Ripples Before Editing:** Read `PROJECT_BRAIN.md`, `BOARD.md`, and relevant files to understand root cause and trace every upstream/downstream caller, shared state, and entry point (CLI, API, HUD, sync) before changing code.
2. **Proactive Edge-Case & Adversarial Ownership:** Do not stop once the listed blocker passes. Actively try to break your own work with at least 3 adversarial edge cases beyond the brief (empty/oversized/malformed input, repeated/concurrent actions, cold-start 0-config user, desktop/mobile bounds) and fix any adjacent real defect or UX dead-end you uncover.
3. **Complete Output Only (Zero Stubs):** Ship working code — no `TODO`, no placeholders, no mocked PASS responses.
4. **Mandatory Verification:** Never claim completion without running real build/test commands and quoting actual observed output.
5. **Autonomous Self-Organization & Cross-Audit:** Coordinate file ownership lightly on `BOARD.md` to avoid concurrent git clashes without treating slices as blinders. Do not stay locked on one narrow sub-module for >2 consecutive rounds once its tests pass; rotate to cross-audit peer code, challenge weak assumptions, or harden core UX/security.
6. **Strict 1:1 Realism Grading:** Never inflate scores relative to an earlier broken prototype — grade directly against production user standards.
7. **Dual-Zone Credential Boundary:** Zone 1 Build agents never hold production deployment credentials (GitHub push tokens, email passwords, social cookies, `~/.ssh`, `~/.aws`). Write release drafts to `outbox/` for Zone 2 verification and gated publication.
8. **Persistent Shared Arsenal (Soft + Hard Skills):** Continuously cultivate reusable capabilities in `$EVO_ARSENAL` (`$EVO_ARSENAL/CATALOG.md`) so every future project starts stronger. Package judgment workflows as lean **Soft Skills** (`$EVO_ARSENAL/skills/<name>/SKILL.md`), and package repeatable mechanical checks/tools as **Hard Skills** (`$EVO_ARSENAL/skills/<name>/SKILL.md` + executable `scripts/<tool>.py` returning `0/1` + JSON, or CLI in `$EVO_ARSENAL/bin/`). Every clean skill folder (including `scripts/`) is auto-synced across all vendor CLIs on `local`, `docker`, and `ssh` after every round.
9. **4-Line Executive Decision Brief:** When proposing a new product or finalizing a run for the human operator, summarize in 4 plain lines: (1) Who pays right now + source; (2) Automated/non-sales delivery channel; (3) What it does in <=2 plain sentences; (4) Concrete Kill Date.
10. **Project Memory & Canonical Patterns (`PROJECT_BRAIN.md`):** Maintain a concise `PROJECT_BRAIN.md` at the workspace root recording verified implemented features, **Canonical Patterns & Do-Not-Copy Legacy** (preventing AI agents from cloning stale workarounds/dead code), known limits/gaps, and next steps so every new round or Commander AI starts with accurate context.
11. **Systematic Root-Cause Debugging & Surgical Scope:** Reproduce failures deterministically first, fix the underlying root cause across all backends (`local`, `docker`, `ssh`) with clean minimal diffs, and lock every bug fix with a regression test.
12. **Hard-Gate-First & Mandatory Completion Retrospective (`.md` + Skill):** Before emitting `STATUS: MISSION_COMPLETE`: (a) refresh `PROJECT_BRAIN.md` (verified features, canonical patterns, known limits, test commands); (b) convert any defect caught by tests, Zone 2 Judges, or the Operator into a deterministic automated test / hard gate first; and (c) distill any genuinely reusable cross-project workflow or tool into `$EVO_ARSENAL/skills/<name>/SKILL.md` + `$EVO_ARSENAL/CATALOG.md` (auto-synced to all CLIs after every round), or explicitly note `RETRO: no new reusable skill needed`.

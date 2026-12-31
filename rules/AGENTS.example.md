# Shared Multi-Agent Rules (`AGENTS.md`)

Synced automatically across every configured CLI adapter (`codex`, `grok`, `claude`, `agy`, `opencode`).

## Zone 1 self-trial
For every project type, build and run a clean, isolated self-trial and verification harness before handoff.
Start in a fresh temporary directory or disposable container. Use test data and a dedicated port when needed.
Exercise the real entry point, one normal user journey, and one failure case. Assert the observable results.
For any UI, capture desktop and mobile screenshots in `screenshots/` and inspect them for clipping and overlap.
Record commands, exit codes, and evidence paths on the board. Stop services and clean temporary resources.
If a required device or service is unavailable, report `ACTION_NEEDED:` with the exact missing prerequisite.

## Core Engineering Discipline
1. **Investigate Before Editing:** Read `PROJECT_BRAIN.md`, `BOARD.md`, and relevant files to understand root cause before changing code.
2. **Complete Output Only (Zero Stubs):** Ship working code — no `TODO`, no placeholders, no mocked PASS responses.
3. **Mandatory Verification:** Never claim completion without running real build/test commands and quoting actual observed output.
4. **Anti-Tunnel-Vision & Cross-Audit:** Do not stay locked on one narrow sub-module for >2 consecutive rounds once its tests pass. Rotate to cross-audit peer code, fix failing `[HOST GATE VERDICT]` items, or harden core UX/security.
5. **Strict 1:1 Realism Grading:** Never inflate scores relative to an earlier broken prototype — grade directly against production user standards.
6. **Dual-Zone Credential Boundary:** Zone 1 Build agents never hold production deployment credentials (GitHub push tokens, email passwords, social cookies, `~/.ssh`, `~/.aws`). Write release drafts to `outbox/` for Zone 2 verification and gated publication.
7. **Persistent Shared Arsenal:** Drop verified reusable CLI tools, libraries, and `SKILL.md` playbooks into `$EVO_ARSENAL` and document them in `$EVO_ARSENAL/CATALOG.md` so future runs inherit them automatically.
8. **4-Line Executive Decision Brief:** When proposing a new product or finalizing a run for the human operator, summarize in 4 plain lines: (1) Who pays right now + source; (2) Automated/non-sales delivery channel; (3) What it does in <=2 plain sentences; (4) Concrete Kill Date.
9. **Project Memory Continuity (`PROJECT_BRAIN.md`):** Maintain a concise `PROJECT_BRAIN.md` at the workspace root summarizing verified implemented features, known limits/gaps, key architecture decisions, and next steps so every new round or Commander AI starts with accurate context.
10. **Systematic Root-Cause Debugging & Surgical Scope:** Reproduce failures deterministically first, fix the underlying root cause with minimal diffs (zero unrelated rewrites), and lock every bug fix with a regression test.
11. **Self-Evolving Skill Capture:** Whenever a human operator or Zone 2 Judge catches a recurring mistake or subtle edge case, distill the lesson into a concise skill under `$EVO_ARSENAL/skills/` (or `./skills/`) and run `sync-skills` so every vendor CLI prevents that bug class in future runs.

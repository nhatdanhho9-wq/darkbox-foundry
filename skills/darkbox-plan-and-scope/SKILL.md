---
name: darkbox-plan-and-scope
description: Think before coding: clarify assumptions, slice multi-file work cleanly, make surgical minimal edits, and keep PROJECT_BRAIN.md current.
---

# DarkBox Plan & Scope Discipline Skill

Prevent wasted turns, over-engineering, and regressions across multi-agent rounds:

1. **Read before touching code:** Inspect `PROJECT_BRAIN.md`, `BOARD.md`, `git status`, `git log -n 5`, and the exact target files before proposing or applying edits.
2. **Pre-flight hygiene & Canonical Patterns (especially on imported/legacy repos):** The codebase is part of your working memory — never blindly copy legacy workarounds, stale comments, or competing patterns. Before writing new modules, record the **single canonical pattern** (API calls, auth, error handling, test harness) in `PROJECT_BRAIN.md` under `## Canonical Patterns & Do-Not-Copy Legacy`, and flag dead code rather than imitating it.
3. **3-Second User Mental Model (before coding UI or workflows):** Before implementing any new screen, modal, or CLI command, write a concise 5-line check in your round note: (a) what the user wants in 1 sentence; (b) the minimum controls & clicks required; (c) zero-config defaults (never force manual TOML edits when auto-detection works); (d) what happens on change-your-mind / error; (e) exact desktop & mobile evidence screenshot paths.
4. **State assumptions & pick the simplest working design:** Do not invent speculative abstractions, unused factories, or extra config layers for single-use code. When a requirement is ambiguous and a wrong guess would waste a full round, emit `ACTION_NEEDED:` for the Operator; otherwise pick the sensible standard default and record it in `PROJECT_BRAIN.md`.
5. **Ripple-aware surgical edits & adversarial edge-case hunting:** Keep diffs clean and focused without acting like a passive ticket-taker — always trace upstream/downstream callers & shared state (Ripple Trace) and probe at least 3 adversarial edge cases beyond the brief (empty/oversized/malformed inputs, double-actions/races, cold-start 0-config users), updating callers and regression tests in the same commit. Never reformat unrelated files or strip existing comments/docstrings.
6. **Slice before implementing:** For features touching 3+ files, break work into small, verifiable milestones with explicit success criteria (compiler/unit test/DOM assertion) and execute them in order.
7. **Update `PROJECT_BRAIN.md` at handoff:** After landing verified code, update `PROJECT_BRAIN.md` (verified implemented features, canonical patterns, known gaps, exact test commands/results, and next steps) so the next round or a freshly connected Commander AI inherits accurate truth in seconds.

---
name: darkbox-plan-and-scope
description: Think before coding: clarify assumptions, slice multi-file work cleanly, make surgical minimal edits, and keep PROJECT_BRAIN.md current.
---

# DarkBox Plan & Scope Discipline Skill

Prevent wasted turns, over-engineering, and regressions across multi-agent rounds:

1. **Read before touching code:** Inspect `PROJECT_BRAIN.md`, `BOARD.md`, `git status`, `git log -n 5`, and the exact target files before proposing or applying edits.
2. **State assumptions & pick the simplest working design:** Do not invent speculative abstractions, unused factories, or extra config layers for single-use code. When a requirement is ambiguous and a wrong guess would waste a full round, emit `ACTION_NEEDED:` for the Operator; otherwise pick the sensible standard default and record it in `PROJECT_BRAIN.md`.
3. **Surgical diffs only:** Modify only lines directly required by your claimed slice. Never reformat unrelated files, strip existing comments/docstrings, or silently alter sibling interfaces without updating callers and tests in the same commit.
4. **Slice before implementing:** For features touching 3+ files, break work into small, verifiable milestones with explicit success criteria (compiler/unit test/DOM assertion) and execute them in order.
5. **Update `PROJECT_BRAIN.md` at handoff:** After landing verified code, update `PROJECT_BRAIN.md` (verified implemented features, known gaps, exact test commands/results, and next steps) so the next round or a freshly connected Commander AI inherits accurate truth in seconds.

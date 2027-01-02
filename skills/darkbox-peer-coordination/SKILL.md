---
name: darkbox-peer-coordination
description: Enforce non-destructive concurrency, slice ownership, ephemeral-port testing, and surgical commits across equal-rank peer-flat multi-agent teams.
---

# DarkBox Peer-Flat Coordination Skill

In DarkBox Foundry, Zone 1 builders operate as **equal-rank peers** sharing one workspace with no LLM middle-manager. Follow these rules every round so parallel peers amplify velocity without colliding or interrupting siblings:

1. **Read before claiming an outcome slice (Hard Box, Free Brains):** Inspect `BOARD.md`, `git status`, and `git log -n 5` at the start of every turn. Use lightweight file-collision guardrails (avoid two concurrent builders editing the same huge module like `hud.py` or `web.py` at once) WITHOUT treating slices as blinders — trace cross-module ripples, test >=3 adversarial edge cases beyond the brief, fix adjacent real defects you uncover, and state your claimed ownership clearly in your inbox report.
2. **Never run broad process kills (`no pkill -f` / `killall`):** Never kill `python3`, `node`, `foundry`, or shared preview servers by name — doing so kills sibling peer test servers or interrupts active peers (`error: interrupted`). Always launch test servers on an **ephemeral port (`port=0`)** and terminate only the exact child PID or server instance you started.
3. **Surgical Git staging & clean release hygiene:** Stage only the exact files you modified (`git add <file1> <file2>`). Never run `git add -A`, `git reset --hard`, or `git checkout -- .` over a sibling peer's concurrent edits, and never commit transient `outbox/`, `inbox/`, runtime `BOARD.md`/`CAPABILITY_MAP.md`, or unreferenced temp screenshots into clean release commits. Keep auto-generated `PROJECT_BRAIN.md` scaffold hashes in `.git/foundry-brain-scaffold` (never inject marker comments into worktree files) so first `git pull --ff-only` stays clean. If a sibling committed while you worked, re-read the updated files and merge cleanly before committing.
4. **Cross-audit sibling work constructively:** If your slice finishes early or a sibling left a blocker open in `[HOST GATE VERDICT]` or `FULL COUNCIL FEEDBACK` (`COUNCIL_FEEDBACK.md`), read their diff, verify it with real tests, and resolve EVERY numbered blocker (`#B1..#BN`) instead of rewriting unrelated code.
5. **Use Judge-Only re-evaluation after human/surgical fixes:** Once a small fix is verified and committed, let the Operator or Commander AI trigger **Re-run Judge** (`POST /api/judge` or MCP `darkbox_run_control(action="judge")`) instead of burning another full multi-builder round unnecessarily.
6. **Inherit manual Commander syncs cleanly:** Always inspect recent `[COMMANDER SYNC]` notes on `BOARD.md` and `PROJECT_BRAIN.md` before editing so you build on top of human/Commander patches rather than reverting them.

---
name: verification-first
description: Enforce evidence-before-assertions verification across full test suites, real browser DOM, and security hygiene before claiming any task complete.
---

# Verification-First Skill

Before emitting `STATUS: MISSION_COMPLETE` or signing off on a deliverable:
1. **Run the full test suite with adequate timeout headroom:** Execute the stack's real compiler/linter and full test discovery (`python -m unittest discover`, `pytest`, `cargo test`, `npm run build`, etc.) and capture exit code `0` so doc contracts and cross-module regressions are caught immediately. Configure `[foundry].verify_timeout_sec` (`300s` default, up to `1800s`) for large suites so Layer 1 never fails falsely on a slow full run, and build/install a fresh wheel outside the source tree (`pip wheel` -> isolated venv) before cutting releases.
2. **Inspect real rendered output:** For web/UI deliverables, verify from outside localhost when applicable, click real controls in a headless browser (`0` console errors, `0px` horizontal overflow on desktop & mobile), and visually inspect the captured PNG screenshots before declaring PASS.
3. **Real protocol, daemon & benchmark evidence:** For external tool benchmarks, services, or protocol integrations (MCP/OAuth/SSH/Docker/systemd), execute real binaries and probe the **actual running daemon/service endpoints** (not only unit tests inheriting an interactive shell `$HOME`) so minimal-environment bugs (such as missing `HOME` breaking `gh`/`git` auth) are caught before sign-off. Never extrapolate metrics or rely solely on synthetic mocks.
4. **Mandatory hygiene gate:** Confirm zero secrets, private keys, personal emails, or internal private/CGNAT IP addresses exist in tracked release artifacts before committing.
5. **Docs-UI parity & curated evidence:** Cross-check `README.md`, localized guides, and CLI specs against the live DOM and rendered screenshots so retired controls never remain documented; lock parity with an automated regression test and remove stale/redundant screenshots from `evidence/` before sign-off so Vision Judges inspect the exact current set.
6. **Keep paired screenshots comparable.** Capture the default state before any interaction. Use the same viewport and scroll position for both sides of a toggle. Check that the control and its label are fully visible, that the target appears or disappears as expected, and that the change survives a normal refresh. Match sample identities across the roster, activity feed and review panel.

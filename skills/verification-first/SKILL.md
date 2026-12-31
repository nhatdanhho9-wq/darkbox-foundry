---
name: verification-first
description: Enforce evidence-before-assertions verification across full test suites, real browser DOM, and security hygiene before claiming any task complete.
---

# Verification-First Skill

Before emitting `STATUS: MISSION_COMPLETE` or signing off on a deliverable:
1. **Run the full test suite, not just one file:** Execute the stack's real compiler/linter and full test discovery (`python -m unittest discover`, `pytest`, `cargo test`, `npm run build`, etc.) and capture exit code `0` so doc contracts and cross-module regressions are caught immediately.
2. **Inspect real rendered output:** For web/UI deliverables, verify from outside localhost when applicable, click real controls in a headless browser (`0` console errors, `0px` horizontal overflow on desktop & mobile), and visually inspect the captured PNG screenshots before declaring PASS.
3. **Real protocol & benchmark evidence:** For external tool benchmarks or protocol integrations (MCP/OAuth/SSH/Docker), execute real binaries and real transports — never extrapolate metrics or rely solely on synthetic mocks.
4. **Mandatory hygiene gate:** Confirm zero secrets, private keys, personal emails, or internal private/CGNAT IP addresses exist in tracked release artifacts before committing.

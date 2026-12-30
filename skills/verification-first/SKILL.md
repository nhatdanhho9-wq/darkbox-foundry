---
name: verification-first
description: Enforce evidence-before-assertions verification before claiming any task, build, benchmark, or UI deliverable is complete.
---

# Verification-First Skill

Before emitting `STATUS: MISSION_COMPLETE` or signing off on a deliverable:
1. Run the stack's real compiler/linter/test suite (`pytest`, `unittest`, `cargo test`, `npm run build`, etc.) and capture exit code `0`.
2. For web/UI deliverables, verify from outside localhost when applicable and capture real headless browser screenshots (`0` console errors, `0px` horizontal overflow on desktop & mobile).
3. For benchmarks comparing external tools, execute real binaries on identical inputs and persist raw stdout/stderr logs — never extrapolate or fabricate metrics.
4. Confirm zero secrets, private keys, or internal LAN IP addresses exist in tracked release artifacts.

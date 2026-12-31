---
name: darkbox-self-trial
description: Build and run a clean, isolated end-user self-trial harness (browser/CLI/API) before declaring any project complete.
---

# DarkBox Self-Trial Skill

Before reporting `STATUS: MISSION_COMPLETE`, verify the product as a first-time user who has never read the source code:
1. Start the real built artifact in an isolated temp directory or test port (never rely only on unit mocks).
2. Exercise the primary user journey end-to-end:
   - **Web / Dashboard:** Prefer a lightweight CDP CLI (`agent-browser` if installed on `PATH`) or headless Chromium/Playwright. Click real controls, submit real forms, assert `0` console/page errors, and save desktop (`1440x900`) + mobile (`390x844`) PNG screenshots.
   - **CLI / API / MCP:** Spawn the real binary/subprocess, test both happy-path and invalid/unauthorized inputs, and check exit codes.
   - **Mobile / External Hardware:** If an external bridge, ADB device/emulator (physical phone, LDPlayer, Android Emulator), USB bridge, or SSH target is online in `CAPABILITY_MAP.md`, install/run the built artifact and verify live steps; if offline, state the exact missing dependency honestly without faking PASS.
3. Clean up any temporary test servers or temp files once evidence is recorded.

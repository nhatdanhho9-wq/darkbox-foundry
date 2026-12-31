---
name: darkbox-self-trial
description: Build and run a clean, isolated end-user & adversarial UX self-trial harness (browser/CLI/API/MCP) before declaring any project complete.
---

# DarkBox Self-Trial Skill

Before reporting `STATUS: MISSION_COMPLETE`, verify the product as an impatient first-time user who has never read the source code — not just an author clicking the happy path.

## 1. Real Artifact Execution (No Mock-Only Sign-Off)
1. Start the real built artifact in an isolated temp directory or ephemeral port (never rely solely on unit mocks).
2. Clean up every temporary test server, background process, and temp directory once evidence is recorded.

## 2. Adversarial Human UX & Deadlock Trial (Web / Dashboard)
Run a real headless browser (`agent-browser` if on `PATH`, or Chromium/Playwright) and deliberately try to break interactive workflows:
- **Change-your-mind / Reassign tests:** Switch an existing item from Role A to Role B, unassign the last selected item, remove an assigned row with `×`, and add/assign/unassign per-row Primary vs. Backup roles. Any two-way deadlock ("cannot assign B while A is checked" + "cannot uncheck A because A needs 1 item") is a **hard FAIL** — implement 1-click move/auto-swap or clean fallback instead.
- **Per-row targeting & 1-line geometry check:** When a list holds multiple homogeneous rows (accounts, slots, devices, jobs), verify row-specific actions (Login, Re-login, Copy command, role selectors) live directly on each row, operate on that exact row, and stay on **one desktop horizontal line** (measure `.getBoundingClientRect().height <= 44px` on `1440x900` — wrapped orphan controls are a FAIL).
- **1-step interactive controls, visible button affordance & clear identity:** Verify every agent/worker card displays explicit vendor + model identity (never force users to hover or cross-reference another panel), verify desktop secondary/ghost buttons keep a visible border so they never look like static text labels, and verify action dropdowns (like Saved Projects) trigger their confirmation modal immediately on change and reset cleanly on Cancel without a redundant extra submit button.
- **Docs-vs-UI parity check:** Cross-check `README.md` / localized guides against live DOM and captured screenshots before sign-off so removed controls never remain documented; lock parity with an automated regression test.
- **Zero manual config tax for common workflows:** Verify a new user can start a config-backed session in one command (`foundry up --live` -> `Live config`), refresh/inspect local quota telemetry via CLI or UI/API (`foundry quota` / `refresh_quota` rather than raw Python calls), and import an existing repo/folder and run Layer 1 verification without hand-editing TOML (`verify_cmd` auto-detected when blank, custom profile paths outside `~/.darkbox-profiles` accurately counted as `Connected`).
- **Scroll & feedback visibility:** Trigger actions near the bottom of scrollable modals/lists and verify status banners or login code boxes scroll cleanly into view.
- **Multi-Item Stress Test (`>= 12` real items, never 1-item-only QA):** Never sign off any screenshot gallery, file list, card grid, or table after inspecting only 1 sample item. Always populate every repeating container (e.g., `#galleryBox` screenshots, files, tools, accounts) with **at least 12 real items** on desktop (`1440x900`) and widescreen (`1920x1080`), then measure bounding boxes of adjacent grid panels (for example `#pilot <= 260px` and `#shots <= 320px`) to prove CSS Grid stretch never balloons a neighboring panel into empty space or pushes the primary board/verdict below the fold. Lock these thresholds with an automated regression test.
- **Bilingual & responsive pixel audit:** Verify `0` console/page errors, `0px` horizontal overflow, zero mixed-language leaks (e.g. untranslated English words inside Vietnamese mode), and zero clipped text on both desktop (`1440x900`) and mobile (`390x844`) across all shipped UI languages. Save real PNG screenshots of **every modified screen and modal** into `evidence/` or `screenshots/` so Zone 2 Vision Judges can inspect them directly.

## 3. Real CLI, Protocol & Cross-Platform Trial
- **CLI / Subprocess:** Spawn real binaries/entrypoints against isolated profiles. On Windows, verify `USERPROFILE` / `HOMEDRIVE` / `HOMEPATH` are isolated alongside `HOME`, and verify HTTP 4xx early rejections do not trigger Winsock TCP RST (`WinError 10053`).
- **HTTP / MCP / OAuth:** Test both static Bearer auth and OAuth 2.1 discovery (`/.well-known/oauth-protected-resource`, DCR, PKCE `S256`), `HEAD` probes, `Transfer-Encoding: chunked` requests without `Content-Length`, and unauthorized `401` / cross-origin `403` rejections.
- **Mobile / External Hardware:** If an ADB device/emulator (physical USB phone, LDPlayer, BlueStacks, Android Emulator), USB device, or SSH target is online in `CAPABILITY_MAP.md`, test the real path; if offline, state the exact missing dependency honestly — never fake PASS.

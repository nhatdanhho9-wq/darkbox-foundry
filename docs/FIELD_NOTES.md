# DarkBox Foundry — Engineering Field Notes (v0.2.0 -> v0.4.3)

These field notes record concrete architectural lessons from dogfooding DarkBox Foundry on its own codebase across `v0.2.0`, `v0.3.0`, `v0.4.0`, `v0.4.1`, `v0.4.2`, and `v0.4.3`. Every pattern below comes from real multi-agent runs, independent host gates, 3-vendor Zone 2 reviews, blind end-user trials, and live human-in-the-loop protocol & UX testing.

---

## 1. Hierarchical Leader-Worker Tickets vs Peer-Flat + Shared Harness

Most multi-agent frameworks copy a traditional software org chart: one **Leader / Manager agent** breaks work into tickets and dispatches **Worker sub-agents** who report back only to the leader. That topology ships code, but three structural failure modes show up repeatedly once a repository passes ~2,000 lines:

| Dimension | Hierarchical Leader -> Worker Tickets | Peer-Flat + Shared Harness (`AGENTS.md` + `SKILL.md` + `BOARD.md`) + Zone 2 Council |
|---|---|---|
| **Context bottleneck** | Every architectural invariant, diff, and error must funnel through the single Leader's context window; compaction drops subtle details. | Every peer reads the real repository, `CAPABILITY_MAP.md`, and `BOARD.md` directly. No manager summarization tax. |
| **Turn overhead** | Multi-turn ticket drafting, assignment, status polling, and re-triage burn 30–40% of agent turns before code moves. | Peers self-claim non-overlapping slices in Round 1 and land tested code immediately. |
| **Cross-audit & stub catching** | Workers only see their own ticket; nobody checks whether a sibling shipped a stub, broke a shared contract, or hardcoded a workaround. | Peers read each other's commits and `BOARD.md` updates, rotating upward to fix failing `[HOST GATE VERDICT]` items and audit sibling modules. |
| **Who holds command?** | The Leader LLM acts as middle management, often drifting from operator intent. | **1 Human Operator + 1 Realtime Read-Only Command Advisor CLI** (`[advisor]`, with backward-compatible `[copilot]` alias) or external Commander AI via built-in MCP holds strategic command without sitting inside the builder loop as a bottleneck. |
| **Quality enforcement** | Leader grades its own delegated work (high risk of self-congratulatory PASS). | **Zone 2 Hybrid Judge** runs outside Zone 1: Layer 1 deterministic checks (`verify_cmd` + zero-leak/profile hygiene) + Layer 2 independent multi-vendor read-only Council. |

### Why Human + 1 Command Advisor + Peer-Flat Works in Practice

Removing the LLM middle-manager does **not** mean removing direction. The Operator still steers goals, pauses runs, switches archived projects, and reviews verdicts in the Web HUD. Adding a single optional **read-only Command Advisor** (`[advisor]` + `POST /api/advisor`, with backward-compatible `[copilot]` / `POST /api/copilot` aliases) gives the human a fast Chief-of-Staff that reads `BOARD.md`, the latest Zone 2 verdict, `CAPABILITY_MAP.md`, live pipeline telemetry, and recent git history — and drafts a crisp instruction that the human approves with one click (**Send Plan -> Team Board**).

---

## 2. Single-Vendor vs 2–3 Multi-Vendor Teams (Real Measured Catches)

Running 4–6 instances of one model family (for example, all Gemini or all Claude) is fast and homogeneous, which makes it tempting. Our dogfooding across `v0.2.0 -> v0.4.0` exposed the exact tradeoff:

| Setup | Strengths | Blind Spots Observed in Production |
|---|---|---|
| **Single-Vendor Fleet** (e.g., all Gemini or all Codex) | Uniform tool conventions, predictable formatting, lower onboarding friction when only 1 subscription is active. | **Correlated blind spots:** peers from the same vendor frequently share the same visual aesthetic tolerance, skip the same edge-case tests, and agree with each other's optimistic doc wording. |
| **2–3 Vendor Fleet + Multi-Vendor Zone 2 Council** (e.g., Codex + Claude/Gemini + Grok) | Genuine adversarial diversity: Vision QA, systems/security auditing, and skeptical red-teaming catch orthogonal classes of defects. | Slightly higher setup effort (`>= 2` CLI slots or multi-vendor logins), mitigated by `foundry doctor`, `install.sh`/`install.ps1`, and `profile_dirs` failover. |

### Real Cross-Vendor Catches Recorded While Building DarkBox Foundry

1. **Multimodal Vision QA (`Judge-Astra` / Codex `-i` screenshots):**
   - **Mobile HUD contrast & status-dot mismatch (`v0.3.0 -> v0.4.0`):** Pure text/unit tests passed, and single-vendor code review looked clean, yet Vision inspection of the real `390x844` Chromium render flagged low-contrast mobile input borders and a muted status indicator — resolved by enforcing `#22C55E` (`rgb(34, 197, 94)`) for Ready and `#C9D1E3` mobile borders, verified via Playwright `getComputedStyle`.
   - **Host `verify_cmd` execution exposure (`v0.3.0 -> v0.4.0`):** Caught that `verify_cmd` running on the host when Zone 1 builders ran in Docker allowed untrusted repo test code to execute outside the container. Fixed in `v0.4.0` by isolating `verify_cmd` inside a disposable `--network none --cap-drop=ALL --user 10001:10001 /workspace:ro` container whenever `backend != "local"` or `judge_backend == "docker"`.
   - **Web HUD Control Plane threat disclosure (`v0.4.0` R1 -> R2):** Flagged that `docs/SECURITY_MODEL.md` documented Zone 1/Zone 2 boundaries thoroughly but lacked an explicit row for the unauthenticated Web HUD control plane and Command Advisor read-only boundary.
2. **Adversarial Red-Team (`Judge-Grok`):**
   - **Cumulative vs wall-clock timing math (`v0.3.0 -> v0.4.0`):** Caught a doc summary conflating cumulative multi-agent compute time (`53.78 + 60.09 + 29.86 = 143.73s`) with elapsed wall-clock time (`~90s` with parallel builders) and flagged brittle exact-millisecond test duration locks in release docs.
   - **OAuth staging & obfuscation bypasses (`v0.3.0`):** Demonstrated that mounting `/profile:ro` inside a writable Zone 1 workspace lets a compromised builder exfiltrate tokens via Base64/Hex/wrapped/zipped copies. Led directly to fail-closed default (`allow_oauth_egress = false`, `/profile` omitted, `/arsenal:ro`) plus `promote_clean_tree()` and multi-encoding host fingerprinting in `judge.py`.
   - **Uncommitted release tree & real loopback SSH proof (`v0.4.0` R1 -> R2):** Flagged that Round 1 left modified/untracked files uncommitted on top of tag `v0.3.0` and tested SSH transport only via POSIX shell shims rather than a real OpenSSH `sshd` loopback handshake.

---

## 3. The 3-Role Verification Model (Builder Team + Technical/Security Judges + Blind End-User Trialist)

Unit tests and code/security judges catch bugs inside the repository, yet a real first-time user can still hit broken buttons, 502 errors, platform file locks, or 65-line config-editing friction on cold start. DarkBox Foundry v0.4.1 formalizes a **3-Role Verification Model**:

| Role | Zone & Execution | What It Evaluates |
|---|---|---|
| **1. Builder Team** (`[[builders]]`) | Zone 1 (Docker / SSH / Local parallel peers) | Designs, implements, writes real tests, cross-audits sibling commits, and emits `STATUS: MISSION_COMPLETE` only after passing verification. |
| **2. Technical & Security Judges** (`[[judges]]`) | Zone 2 (`read_only=True`, Docker `:ro` or host plan mode) | Audits architecture, edge cases, hygiene/secret boundaries, benchmarks, and multimodal UI screenshots (`-i` Vision QA). |
| **3. Blind End-User Trialist** (`focus = "blind_user_trial"`) | Zone 2 (`read_only=True`, strict first-time user persona) | Tests strictly as a **non-author first-time user**. The working directory is a pack with **only** `README.md` and live HUD screenshots — not the source tree — covering web clicks, CLI cold-start, desktop/mobile UX, or ADB/device trial, and catching onboarding friction, missing UI controls, and broken buttons before shipping. |

### Real Catches from the v0.4.0 -> v0.4.1 Blind Real-User Trial (Windows 11 + Fresh-Clone `AGY + Codex`)

Running a blind first-time user trial on Windows 11 (`Python 3.14`) and a fresh-clone `AGY + Codex` Pomodoro app build immediately surfaced 5 real production UX/platform bugs that Linux unit tests had missed:

1. **Windows 11 parallel snapshot crash (`live.py`):** Concurrent builder threads replacing `live_status.json` raised `PermissionError: [WinError 5] Access is denied` (fixed with `threading.RLock` + bounded `PermissionError` retry/cleanup, plus fixing `test_ssh_backend.py` passing Windows `C:\...` temp paths to POSIX path validators and hardening `adapters.py` against missing `os.geteuid` on Windows).
2. **Command Advisor HTTP 502 in host mode (`advisor.py`):** Hardcoding `judge_backend="docker"` broke `Ask` immediately for local/host users without Docker (fixed to respect configured `judge_backend` across both host read-only and Docker `:ro` modes).
3. **Config-editing wall for non-expert users:** Users had to hand-edit 65 lines of `foundry.toml` before connecting accounts (fixed with the Web HUD **Accounts & Roles** connect wizard: 1-click `$HOME` OAuth import, Codex device-auth URL + one-time code polling, role checkboxes, `+ Add Failover Slot`, and atomic TOML saving with instant HUD roster hot-reload).
4. **Harsh `builders_ready` wipeout & dying `Open Live App`:** When `Agent-Codex` shipped a working Pomodoro app passing `9/9` tests and `Agent-AGY` hit a transient `rc=1`, Layer 1 wiped the score to `0/100` and skipped Zone 2; and the built web app exited with the agent turn (fixed with partial-participation `builders_ready` + `PARTIAL_BUILDER_PARTICIPATION` warning for Zone 2 Judges while still failing closed on `0` successful builders, plus HUD-managed `preview_cmd`).
5. **Hidden host tools & MCP servers:** Users had no ready-to-copy template for local HTTP/SSE MCP servers, Windows host bridges, or Chrome CDP (fixed with `packs/mcp-and-bridge.toml` + `CAPABILITY_MAP.md` auto-probing).
6. **Green `Ready` while CLIs were logged out:** The header dot said the HUD was ready even when Codex and AGY were `Not logged in` with `0 isolated profiles`. The header now keeps **HUD idle** / **Running** / **Paused** for the loop, and a separate chip (**Sign in**, **Accounts OK**, or **Demo only**). **Ready to run** is shown only when every roster role has a login file. Isolated `agy` slots also pass `--no-server`, because a shared daemon was ignoring `profile_dir` and could not switch accounts.

### Real Catches from the v0.4.3 Live Gemini Web MCP & Human Adversarial UX Trial

Even after 217 automated tests passed and the 3-Vendor Zone 2 Council approved `v0.4.3`, putting a real human in the driver's seat against live consumer Gemini Web and Windows 11 exposed 5 high-value lessons that synthetic tests missed — and every one of them was codified straight back into `skills/`:

1. **Live Consumer Gemini Web MCP protocol quirks (`mcp_oauth.py` + `web.py` + `mcp_server.py`):** Consumer `gemini.google.com` (`Settings -> Connectors -> + Custom`) offers no static Bearer header box; it requires HTTPS + **OAuth 2.1 + RFC 7591 Dynamic Client Registration + PKCE `S256`**, sends `HEAD /mcp` probes, and posts JSON-RPC frames using **`Transfer-Encoding: chunked`** (omitting `Content-Length`). Implementing all three natively with zero third-party deps enabled full live 12-tool discovery and project creation directly from Gemini Web.
2. **Windows 11 Node CLI profile leak & Winsock early-4xx TCP RST (`adapters.py`, `accounts.py`, `mcp_server.py`):** On Windows, Node-based CLIs (`claude.CMD`, `codex`, `opencode`) consult `USERPROFILE` rather than `HOME`; and returning an HTTP 400/401/403 before draining a small buffered POST body causes Windows Winsock to emit TCP RST (`WinError 10053`). Setting `USERPROFILE` / `HOMEDRIVE` / `HOMEPATH` and draining up to 64 KiB on early HTTP rejections fixed both cleanly.
3. **Same-vendor parallel scaling vs. failover slots (`accounts.py` + `hud.py`):** Users with multiple subscriptions of the same CLI (e.g., `2× OpenAI Codex` or `4× AGY`) could previously only add sequential failover slots in the UI. Adding the compact **`[ −  N×  + ]`** parallel peer stepper automatically provisions distinct isolated profiles and writes distinct `[[builders]]` / `[[judges]]` entries without touching `foundry.toml` by hand.
4. **Per-row `Device Login` targeting & 1-click Role Move/Swap (`hud.py`):** Automated tests enforced "1 profile = 1 role" via blocking banners, creating a real-user deadlock where switching `codex-main` from `Builder` to `Judge` was rejected on both checkboxes, while a single global `Device Login` button left users with 6–8 slots guessing which slot would authenticate. Moving `Device Login` / `Re-login` (and per-slot `Copy login`) directly onto every profile row and turning slot role toggles into 1-click move/auto-swap eliminated the friction completely.
5. **Demo host-path hygiene & closed-loop skill upgrades (`accounts.py` + `skills/`):** Real-DOM screenshot inspection caught a demo failover slot inheriting a temp host path (`C:\Users\...\profiles\codex-slot-2`), fixed immediately so demo always stays under `~/.darkbox-profiles/`. All five lessons were then written directly into [`skills/darkbox-self-trial/SKILL.md`](../skills/darkbox-self-trial/SKILL.md), [`skills/darkbox-ui-craft/SKILL.md`](../skills/darkbox-ui-craft/SKILL.md), [`skills/darkbox-security-hygiene/SKILL.md`](../skills/darkbox-security-hygiene/SKILL.md), and [`skills/verification-first/SKILL.md`](../skills/verification-first/SKILL.md) so future AI builder and judge rounds test adversarially like real humans.

### Real Catches from Live KVM Dogfooding (`backend = "ssh"` on Ubuntu 24.04 Guest)

Deploying `darkbox-foundry` as our own daily KVM factory exposed 6 subtle production gaps that unit tests alone did not catch — every one was converted into both a Hard-Gate regression test and an updated skill rule:

1. **Cloud-init YAML comment-placeholder corruption (`contrib/kvm-cloudinit/user-data.tmpl`):** A comment header mentioning `__EXTRA_PROVISIONING__` got expanded by string replacement into invalid top-level YAML on first KVM boot; fixed and locked with a template-rendering assertion in `tests/test_ssh_backend.py`.
2. **Missing Grok email & live weekly usage (`accounts.py`, `quota.py`):** `.grok/auth.json` nests user metadata under `https://auth.x.ai::<uuid>`, and `grok usage --json` is disabled in CLI `1.0.122`, while a zero-token startup billing probe (`x.ai/billing`) returns exact `creditUsagePercent` + weekly reset timestamp (`probe_grok_billing`).
3. **Unlabeled agent cards & confusing 2-step project switch (`hud.py`):** Operators could not tell at a glance which vendor/model backed each card (`Agent-01..06`), and picking a project in `Saved Projects` still required clicking a second `Switch Project` button. Added color-coded vendor + model badges on every role card and made selecting an archived project open the switch modal immediately (resetting to placeholder on cancel).
4. **Wrapped Accounts rows & false `Not logged in` on custom profile paths (`hud.py`, `accounts.py`):** Long profile paths + emails pushed role checkboxes onto a second line, and `collect_accounts_state()` only counted profiles under `~/.darkbox-profiles` instead of configured custom paths. Fixed with a fixed right-hand `.slot-actions` column (`980px` desktop modal, `<= 32px` single-line rows) and authenticated-slot counting from actual resolved `slot_details`.
5. **Existing-project import & `backend = "ssh"` Layer 1 Docker bug (`workspace.py`, `remote_workspace.py`, `judge.py`, `web.py`):** Loading an existing codebase previously required manual folder copying and hand-editing `verify_cmd`, while `run_layer1_checks()` erroneously forced `docker run` even on KVM-only `backend = "ssh"` hosts. Added 3-way existing-project import (HUD / CLI `--from` / MCP `action="import"` skipping `.env*`, `.git/hooks`, symlinks, and heavy caches), auto-detected per-project `verify_cmd` (`unittest`, `pytest`, `cargo test`, `go test`, `npm test`), and remote SSH execution of Layer 1 inside the KVM guest.
6. **Progressive-disclosure agent onboarding & Hard-Gate-First discipline (`spec.py`, `skills/`):** Added `foundry spec [topic]` (~750-token agent cheat-sheet), `Canonical Patterns & Do-Not-Copy Legacy` in `PROJECT_BRAIN.md`, **Hard-Gate-First** in `darkbox-self-evolving-memory`, and optional 3D asset workflow skill `darkbox-3d-bob`.

---

## 4. Dogfooding Timeline (`v0.2.0 -> v0.3.0 -> v0.4.0 -> v0.4.1 -> v0.4.2 -> v0.4.3`)

| Release | Key Engineering Upgrades | Verified Hardening Outcomes |
|---|---|---|
| **`v0.2.0`** | Dual-Zone loop, Archive-First workspaces, Universal `sync-skills`, zero-dep Live HUD. | Baseline multi-CLI orchestration without vendor lock-in or pip dependencies. |
| **`v0.3.0`** | Fail-closed Docker defaults (`--network none`, `/profile` denied, `/arsenal:ro`), scratch promote + profile fingerprinting, `opencode` host Zone 2 refusal, SHA-256 read-only guard, 3-layer Pluggable Environments (`packs/` + `CAPABILITY_MAP.md`), Desktop + Mobile Playwright E2E. | Passed full 78-test suite + real Docker non-root (`UID 10001`, `CapEff=0`) + real browser DOM clicks across a separate Docker network namespace. |
| **`v0.4.0`** | Dual-Docker Zone 2 (`judge_backend = "docker"` + sandboxed `verify_cmd`), ordered `profile_dirs` 5-hour quota failover, universal `backend = "ssh"` + optional `contrib/kvm-cloudinit/` kit, zero-prereq `install.sh`/`install.ps1` + `foundry up`, atomic `live_status.json` 4-stage pipeline + `Open Live App` preview, and read-only Realtime Command Advisor (`[advisor]`, legacy `[copilot]`). | Clean git release tagged `v0.4.0`, zero secret/private-IP leaks, real loopback OpenSSH test, full Playwright desktop/mobile E2E, and `119/119` passing tests with `0` skipped on Linux + Docker. |
| **`v0.4.1`** | Web HUD **Accounts & Roles** connect wizard (`/api/accounts*` + Codex device-auth + TOML preservation + hot-reload), Windows 11 atomic `live.py` lock/retry + test parity, host & Docker Command Advisor (`judge_backend` aware), `builders_ready` partial-participation scoring (`PARTIAL_BUILDER_PARTICIPATION`), persistent HUD-owned `preview_cmd`, `packs/mcp-and-bridge.toml`, and first-class Zone 2 `focus = "blind_user_trial"`. | Closed all 5 real Windows 11 + fresh-clone `AGY + Codex` blind-user bugs; verified with `155` passing tests (`0` skipped), zero-leak hygiene, and Desktop + Mobile Chromium E2E exercising the Accounts wizard, Command Advisor, and Open Live App. |
| **`v0.4.2`** | Built-in zero-dep **DarkBox MCP Control Plane** (`stdio` + fail-closed `POST /mcp` Bearer auth on non-loopback, 12 safe tools incl. PNG `image` blocks), Precision Industrial Foundry carbon/copper HUD overhaul with `@keyframes` & `prefers-reduced-motion`, open-port `+ Attach Tool / Device` + `extra_devices` + cross-platform `packs/`, **Command Advisor** (`Cố Vấn Điều Hành`) unbound onboarding + **Action Needed** strip, and full bilingual `EN | VI` HUD + `report_language` + `README.vi.md`. | Verified with full stdlib unit & MCP E2E suite (`0` skipped), real `stdio` + non-loopback HTTP `401`/`200` transcripts, zero-leak hygiene, and Desktop + Mobile Chromium real-DOM bilingual/MCP checks. |
| **`v0.4.3`** | Live 5h/weekly quota gauges + working pulse indicators + Safe Project Switch (`stop_and_switch` / `spawn_separate`), zero-dep **OAuth 2.1 + RFC 7591 DCR + PKCE `S256`** + `HEAD /mcp` + chunked HTTP (live-verified on consumer Gemini Web across all 12 tools), Windows 11 `USERPROFILE` isolation + early-4xx drain, `− N× +` same-vendor parallel peer stepper, **per-row `Device Login` / `Copy login`**, **1-click role move/auto-swap**, **1-click `Re-run Judge`** (`POST /api/judge` + MCP `darkbox_run_control(action="judge")`), logged-in profile emails on Slot cards, two-way `docs/MCP_GUIDE.md`, and 5 Apache-2.0 starter `skills/`. | Layer 1 Host Gate `100/100` (`228+` Linux tests `0` skipped, zero-leak hygiene), Windows 11 test & real-DOM Playwright verification, live Gemini Web OAuth 2.1 + 12-tool trial, and 3-Vendor Zone 2 Council (`Judge-AGY` `93/100 PASS`). |

---

## 5. Operational Rules of Thumb

1. **Start fail-closed, widen deliberately:** Keep `backend = "docker"`, `judge_backend = "docker"`, `docker_network = "none"`, `allow_oauth_egress = false`, and `arsenal_writable = false` until a workflow specifically requires cloud egress or writable shared tools.
2. **Plan failover with `profile_dirs`.** Use separate accounts for independent quota pools. Two profiles signed into the same account share its 5h and weekly limits. Check the email next to each slot before relying on a backup.
3. **Verify outside-in:** Always exercise the Web HUD and generated apps with real browser clicks and keyboard input from outside the container — never trust API-only mocks for visual layout, contrast, or overflow.
4. **Keep the HUD off public interfaces:** Default to `127.0.0.1`. On headless VPS/KVM servers, forward port `8787` over SSH (`ssh -L 8787:127.0.0.1:8787 user@host`) or place an authenticating reverse proxy in front of it.

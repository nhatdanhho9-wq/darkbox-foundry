# DarkBox Foundry

> **AI has no limits. Only your imagination does.**

[English](README.md) | [Tiếng Việt](README.vi.md)

**Dual-Zone Multi-CLI Agent Factory: give two or more coding CLIs a shared workspace, a live 4-stage pipeline HUD, a read-only Command Advisor, and an independent multi-vendor Judge Council.**

[![Version](https://img.shields.io/badge/version-0.4.7-F59E0B?style=flat-square)](#) [![Python >= 3.11](https://img.shields.io/badge/python-%3E%3D3.11-22C55E?style=flat-square)](#system-requirements) [![Runtime Deps: 0](https://img.shields.io/badge/runtime%20deps-0-14F195?style=flat-square)](#verification--zero-leak-hygiene) [![CLI Slots: >= 2](https://img.shields.io/badge/CLI%20slots-%3E%3D2%20%280%20for%20demo%29-A78BFA?style=flat-square)](#why-peer-flat--multi-vendor--3-role-verification) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-22C55E?style=flat-square)](LICENSE)

![DarkBox Foundry Live Web HUD in English](docs/assets/foundry-hud-desktop.png)
![English HUD, mobile 390×844. English is the default language.](docs/assets/foundry-hud-mobile.png)

**Sign-in and shared quotas.** Foundry invokes each vendor’s official CLI directly. Sign in normally and follow the vendor’s Terms of Service and rate limits. Foundry uses no unofficial scraping, reverse-engineered proxies or unauthorized token-sharing wrappers.

You can sign the same account into multiple isolated CLI profiles, for example a Builder and a Judge or two parallel slots. All slots signed into that account share a single 5h / weekly quota pool where those limits apply. Use separate accounts for independent quota pools. The HUD shows the signed-in email when the CLI provides it. Share the HUD only with trusted operators.

**What DarkBox is for (Software Factory vs. Live ERP/CRM):** DarkBox Foundry is an **autonomous software & R&D factory**, not a live accounting or ERP runtime. If you want a custom mini-company stack (backend, frontend, CRM, inventory, invoicing, cash flow, profit reporting, or email-triage assistants), use DarkBox to **build, verify, patch, and continuously upgrade** that deterministic application and its database — then run the finished system independently in production instead of letting LLM rounds keep inventory or financial ledgers directly in prompts.

## 3 Onboarding Paths

### Path 1 — New machine
Run one block on the machine that will host Foundry. Review the downloaded installer before running it. This example installs Codex, prepares two builder profiles on a clean machine and opens [Live config on port 8787](http://127.0.0.1:8787/). For an existing checkout use Path 2.

**Linux, macOS or VPS** (Bash and curl)
```bash
curl -fsSLo install.sh https://raw.githubusercontent.com/nhatdanhho9-wq/darkbox-foundry/HEAD/install.sh
bash install.sh --check
bash install.sh --repo "https://github.com/nhatdanhho9-wq/darkbox-foundry.git" --install-clis codex --no-launch
cd "$HOME/darkbox-foundry" && ./start.sh --live
```
**Windows 10/11** (PowerShell and winget)
```powershell
Invoke-WebRequest https://raw.githubusercontent.com/nhatdanhho9-wq/darkbox-foundry/HEAD/install.ps1 -OutFile install.ps1
.\install.ps1 -Check
.\install.ps1 -RepoUrl "https://github.com/nhatdanhho9-wq/darkbox-foundry.git" -InstallClis codex -NoLaunch
Set-Location "$HOME\darkbox-foundry"
.\start.bat --live
```
**VPS only.** Leave the server running. On your laptop open a second terminal and use your SSH destination in place of `user@host`. Keep the tunnel open and use the same 8787 link in your laptop browser. The HUD has no login of its own. Keep it on loopback ([security model](docs/SECURITY_MODEL.md)).
```bash
ssh -N -L 8787:127.0.0.1:8787 user@host
```

### Path 2 — Existing checkout with Git and Python 3.11+
Run one command from the project root. On Windows use `py -3` for `python3`. No package installation is required.

| Mode | Command | Open |
|---|---|---|
| Disposable demo, no login | `python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080` | [Pulse Monitor](http://127.0.0.1:8080/) |
| Live config, even before login | `./start.sh --live` or Windows `.\start.bat --live` | [Accounts & Roles](http://127.0.0.1:8787/) |

Without `--live`, `./start.sh` uses 8787 for both modes and falls back to the demo below two signed-in slots. When later examples use the optional `foundry` command, substitute `python3 -m darkbox_foundry.cli` from the checkout.

**First live run for either path.** In **Accounts & Roles** check **Live config**. Set `codex-main` and `codex-slot-2` to **Builder · Primary**. Use **+ Add Account** if needed. Click **Sign in** on each row separately and confirm each code in your browser (Foundry runs `codex login --device-auth`, `grok login --device-auth`, `agy login --no-browser`, or `opencode auth login` inline). Sign in separately for `codex-judge` and other roles — or click **Clone** on any signed-in row to create an independent role folder sharing its quota without signing in again. Check the signed-in count and click **Save Roles to foundry.toml**.

**Docker and cloud CLIs.** Docker starts offline (`docker_network = "none"`, `allow_oauth_egress = false`). Only for trusted builds, toggle **Docker & Judge Runtime Settings** inside **Accounts & Roles** ([screenshot](screenshots/runtime-panel-vi-1440.png)), or set `docker_network = "bridge"` and `allow_oauth_egress = true` under `[foundry]` and restart the HUD, or use `run --docker-network bridge --allow-oauth-egress` for a single CLI run. To reuse existing host logins, `python3 -m darkbox_foundry.cli doctor --seed-profiles` populates the main profiles only.

## 1-Prompt AI Install (Path 3 — You Don't Need to Learn DarkBox; Your Agent Does)

Paste this prompt into **Antigravity, Claude Code, Codex, Cursor, or Grok** inside a fresh clone (full guide: [`AI_BOOTSTRAP_PLAYBOOK.md`](AI_BOOTSTRAP_PLAYBOOK.md)):

```text
Open darkbox-foundry, run `python3 -m darkbox_foundry.cli spec` to load the compact agent cheat-sheet, then read AI_BOOTSTRAP_PLAYBOOK.md.
1. Run `python3 -m darkbox_foundry.cli doctor` to audit Python, Git, Docker, $HOME OAuth sessions, and >= 2 CLI slots.
2. If < 2 slots are logged in, start `python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080` for an instant preview and show my sign-in options (`2x agy`, `agy + codex`, `claude + codex`, `codex + grok`).
3. Generate `foundry.toml` (`python3 -m darkbox_foundry.cli doctor --write-config foundry.toml`), attach any pack from `packs/`, build `Dockerfile.sandbox` if Docker is available, run `init` + `sync-skills`, and verify the test suite.
```

## Recommended Operating Model: 3-Tier Commander + Built-in MCP

| Tier | People and models | Responsibility |
|---|---|---|
| **Tier 0 — Commander AI** | A human directing Antigravity, Claude Code, Cursor, Codex CLI, Grok CLI, or MCP-capable ChatGPT, Claude or Gemini Web | Plan host setup and device wiring. With separate host permission, install dependencies. Use MCP to steer the mission, inspect evidence and resolve human decisions. |
| **Tier 1 — Peer Builders** | 2–3 coding CLIs from different vendors in Zone 1 | Split work on `BOARD.md`, cross-audit changes, run an isolated self-trial and capture screenshots. |
| **Tier 2 — Independent Judge Council** | A strong reasoning model for review, a vision model for Visual QA, and a Blind User Trialist (`focus = "blind_user_trial"`) | Check the build, review real screenshots and try the documented workflow from a clean start. Report blockers independently of the builders. |

For example, have the Commander ask for a mobile checkout screen, have peers implement and test it, then have the trialist complete a purchase with test data. Inspect the resulting PNG and verdict before starting the next round. The [field notes](docs/FIELD_NOTES.md) document where independent review caught real defects.

### Connect AI (MCP)

- **Local stdio** — An installed `foundry` uses `foundry mcp --print-config` or [`.mcp.json.example`](.mcp.json.example) with an absolute config path. **Path 2, from source:** in the checkout run `python3 -m darkbox_foundry.cli mcp --config foundry.toml --print-config` and copy the whole JSON, including `env.PYTHONPATH`. “Run from any directory” is true only with that variable. Without it a client started elsewhere cannot import the package. `--demo --print-config` is a separate sample project.
- **Remote HTTP** — **Connect AI (MCP) → Remote HTTP → Copy MCP Config** copies `POST /mcp`. Replace `localhost` only in that MCP URL, and only with an HTTPS name you control. Do not publish the unauthenticated HUD on the same public host as `/mcp`. The MCP token does not protect `/` or `/api/*`. Keep the HUD on `127.0.0.1` or behind a separate login ([security model](docs/SECURITY_MODEL.md)).
- **Token** — An empty Bearer field is not a secret. Copied JSON keeps `Bearer <TOKEN>` until a real value is loaded. Read `ops_room_dir/mcp.token` (POSIX mode `0600`) or the value of `FOUNDRY_MCP_TOKEN` / `--mcp-token`. Reveal and Copy apply only after that secret exists. Loopback may call `/mcp` without the auto-generated file. Every other client must send it. An explicit token is required for every peer, including loopback. Missing or wrong credentials get HTTP 401.
- **Web clients and first call** — Gemini (`+ Custom`, empty Client ID/Secret), ChatGPT, and Claude.ai use `https://<your-domain>/mcp` with OAuth 2.1 DCR and PKCE `S256`. Approve on the consent page with the same DarkBox MCP token. Then call `darkbox_status`, `darkbox_read_verdict`, and `darkbox_screenshot`. Clear any `ACTION_NEEDED:` entry first. MCP can steer the factory and return PNGs. It is not a host root shell. Grant it only to trusted clients, and never paste the token on the board. Client recipes: [`docs/MCP_GUIDE.md`](docs/MCP_GUIDE.md).

The **EN | VI** switch changes both the HUD and the report language. Choose **AI reports** in Command Advisor to override the report language separately. In `[foundry]`, set `ui_language` and `report_language` to `"en"` or `"vi"` for independent defaults. Both default to English. The two pictures above use that English default. Existing `[copilot]` and `POST /api/copilot` integrations remain supported. Use `[advisor]` and `POST /api/advisor` for new setups.

## Why Peer-Flat + Multi-Vendor + 3-Role Verification?

Real engineering lessons from dogfooding DarkBox Foundry across `v0.2.0 -> v0.4.7` — read the full deep-dive and measured evidence in **[`docs/FIELD_NOTES.md`](docs/FIELD_NOTES.md)**.

### What the Council covers, and what stays with you

Across 13+ rounds the builders and Council cover architecture, tests, Docker/MCP boundaries, secrets, and desktop/mobile contrast (~85%). People still catch role-swap deadlocks, a login control that must sit on each row, live client quirks (`HEAD /mcp`, OAuth DCR, chunked bodies), and product scope (~15%). Those catches go into the [9 starter skills](#built-in-md-harness-foundry-spec--9-renovated-skills) and `foundry sync-skills`. After a direct edit, **Re-run Judge** (`POST /api/judge` or `darkbox_run_control(action="judge")`) reruns Layer 1 and Zone 2 only.

### 3-Role Verification Model (Builder Team + Technical/Security Judges + Blind End-User Trialist)

- **Role 1 — Builder Team (`[[builders]]`, Zone 1):** Parallel flat peers read `BOARD.md`, `CAPABILITY_MAP.md`, and Git directly and cross-audit sibling diffs. If at least 1 builder succeeds and `verify_cmd` passes while a sibling hits a transient exit, Layer 1 attaches `PARTIAL_BUILDER_PARTICIPATION` for Zone 2 Judges instead of wiping valid work to `0/100` (still fail-closed at `0/100` on `0` successful builders or profile-staging refusal).
- **Role 2 — Technical & Security Judges (`[[judges]]`, Zone 2):** Independent read-only multi-vendor reviewers (`codex -i` Vision QA, `grok` red-team, `claude`/`agy` architecture) audit code, security, and hygiene.
- **Role 3 — Blind End-User Trialist (`focus = "blind_user_trial"`, Zone 2):** Evaluates strictly as a **first-time non-author user**. The working directory is a pack that contains **only** `README.md` and live HUD screenshots (no source tree, `BOARD.md`, Layer 1 scores, or capability map) — catching broken buttons, config walls, and cold-start friction before shipping.

### Hierarchical Leader-Worker Tickets vs. Peer-Flat & Single-Vendor vs. Multi-Vendor

| Dimension / Setup | Legacy / Narrow Approach | DarkBox Foundry (`v0.4.7`) |
|---|---|---|
| **Coordination** | Hierarchical Leader → Worker tickets bottleneck context and leave workers blind to sibling stubs. | **Peer-Flat + Shared Harness** (`BOARD.md` + `CAPABILITY_MAP.md`) steered by **1 Human Operator + 1 Read-Only Command Advisor (`[advisor]`)** via 1-click **Send Plan → Team Board**. |
| **Vendor Diversity** | **Single-Vendor** (`2x agy`, `2x codex`) meets the `>= 2` slot minimum quickly but shares correlated blind spots. | **2–3 Multi-Vendor** (`codex` + `claude`/`agy` + `grok`) caught real `390×844` mobile contrast/Ready-dot bugs, host `verify_cmd` exposure, timing-math errors, and Windows/UX defects in dogfooding. |

## Reading a live run

1. Open **Pulse Monitor** in `foundry demo`. The gallery shows four HTTP responses (`3/4` pass because redirects count as healthy).
   **Simulate Live** previews activity in the demo. **Open Live App** opens `/demo/pulse` in the demo or the configured preview in a live project. The sample board follows EN/VI. Real posts keep their original language.
2. Ask the Command Advisor or click **Council Brief** (`POST /api/advisor/brief`, also auto-run after live rounds finish) to synthesize all Judges, score progression, and `PROJECT_BRAIN.md`, then click **Send Plan → Team Board** (saves a note) or **Send Plan & Run** (dispatches and starts builders immediately). An unbound advisor points at **Accounts & Roles** above the chat. Switching projects discards pending replies. The demo row below shows the brief and the plan landing on the board. [Desktop](screenshots/advisor-en-1440.png) · [Mobile](screenshots/advisor-en-390.png) · [Brief result](screenshots/council-brief-en-1440.png)
3. Click **Start Run** in the header to launch rounds on the current project, or use **Send & Run** in the board composer to post a new directive and start builders (**Note only** saves without running). With no signed-in agents, **Start Run** and **Send & Run** stay disabled while **Note only** still posts ([shot](screenshots/project-change-en-390.png)).
4. Watch the 4-stage pipeline and agent cards as builders finish: slot numbers identify the active account without publishing profile paths, failed cards show a red **FAILED** badge (never ambiguous idle), completion toasts announce finished runs, **Re-run Judge** verdicts, and **Command Advisor** briefs, and repeated `ACTION_NEEDED:` reminders auto-deduplicate (`(×N)`). On widescreen (`1920×1080` / `2K`) the dashboard fills the full window width and remaining cards expand smoothly across one row when a card drops out.
   If an account hits a 5h, 7d, or relay token-balance limit or enters cooldown with no healthy backup available, the HUD hides its card and shows a notice strip above the team with account, reason and reset countdown when available. Click **Show benched cards** to inspect it (button switches to **Hide benched cards**) or **Accounts & Roles** to manage backups. The card returns automatically when quota recovers.
5. Check Layer 1 before reading Council votes. Before the first review the Council mark is neutral, not a failed gate. A failed gate skips the Council, a fast review can be provisional, and the pipeline returns to idle when the loop stops. Every Council run writes a full deduplicated `COUNCIL_FEEDBACK.md` (all numbered blockers across all Judges, passed to next-round Builders and as a prior-blocker checklist to technical Judges while keeping Blind Trialists isolated; per-judge timeout is `[foundry].judge_timeout_sec`, default `960`s, max `1200`s).

The six captures in `evidence/` ([EN widescreen](evidence/widescreen-1920x1080-en.png) · [VI 12-shot](evidence/widescreen-1920x1080-12shots-vi.png) · [Accounts](evidence/accounts-modal-vi.png) · [Auto-bench](evidence/quota-autohide-vi.png) · [Revealed](evidence/quota-revealed-vi.png) · [Mobile](evidence/mobile-390x844.png)) show one demo with 12 images, sample limits and a simulated rate-limit cooldown. With more than four images, **12 shots · scroll** marks the scrollable gallery. **Pause** is disabled while idle. Hero captures above match the English default; step-by-step walkthrough shots below use Vietnamese alongside EN/VI captures in `screenshots/`.
- **Demo** · [Desktop](docs/assets/council-gaps/demo-vi-1440.png) · [Mobile](docs/assets/council-gaps/demo-vi-390.png) · [Pulse Monitor](docs/assets/council-gaps/preview-pulse-vi.png) · [Simulation](docs/assets/council-gaps/demo-simulate-vi.png) · [Running](docs/assets/council-gaps/demo-running-vi.png) · [Paused](docs/assets/council-gaps/demo-paused-vi.png) · [Advisor reply](docs/assets/council-gaps/demo-advisor-vi.png) · [Plan on board](docs/assets/council-gaps/demo-plan-sent-vi.png)
- **Projects and tools** · [Connect AI](docs/assets/council-gaps/mcp-modal-vi-1440.png) · [Mobile MCP](docs/assets/council-gaps/mcp-modal-vi-390.png) · [Remote HTTP MCP](screenshots/mcp-remote-en-1440.png) · [OAuth consent](screenshots/oauth-consent-1440.png) · [New project](docs/assets/council-gaps/new-project-vi-1440.png) · [Mobile import](docs/assets/council-gaps/new-project-vi-390.png) · [Mobile cancel and create](docs/assets/council-gaps/new-project-foot-vi-390.png) · [Remote Bearer](screenshots/bearer-field-en-1440.png) · [Remote import](screenshots/new-remote-en-1440.png) · [Folder selected](screenshots/folder-ready-en-1440.png) · [Switch](docs/assets/council-gaps/switch-modal-vi-1440.png) · [Mobile switch](docs/assets/council-gaps/switch-modal-vi-390.png) · [Switch while running](screenshots/switch-running-en-1440.png) · [Separate box](screenshots/separate-vi-1440.png) · [Capabilities](docs/assets/council-gaps/capabilities-vi-1440.png) · [Attach tool](docs/assets/council-gaps/attach-tool-vi-1440.png) · [Mobile tools](docs/assets/council-gaps/attach-tool-vi-390.png) · [Environment overrides](screenshots/environment-en-1440.png) · [Action Needed](screenshots/git-button-vi-1440.png) · [Git Sync](screenshots/git-sync-vi-1440.png) · [Push, PAT & ZIP](screenshots/git-export-vi-1440.png) · [PR link](screenshots/git-pr-vi-1440.png) · [GitHub device login](screenshots/github-login-en-1440.png) · [Council Brief](screenshots/council-brief-en-1440.png) · [Action Needed sharp](screenshots/action-needed-en-1440.png) · [Folder chosen](screenshots/upload-folder-en-1440.png) · [ZIP chosen](screenshots/upload-zip-en-1440.png) · [Separate box open](screenshots/separate-open-en-1440.png) · [Roles queued](screenshots/roles-queued-en-1440.png) · [Zero agents](screenshots/project-change-en-390.png) · `screenshots/` (local Git transport and test profiles, no external login or PR creation)
- **Accounts** · [Live config & save](docs/assets/council-gaps/accounts-live-vi-1440.png) · [Codex login](screenshots/login-codex-vi-1440.png) · [Grok login](screenshots/login-grok-vi-1440.png) · [AGY login](screenshots/login-agy-vi-1440.png) · [OpenCode login](screenshots/login-opencode-vi-1440.png) · [Docker & Judge runtime](screenshots/runtime-panel-vi-1440.png) · [Manual POSIX/PowerShell](screenshots/manual-login-claude-vi-1440.png) · [Clone](screenshots/clone-vi-1440.png) · [Relay balance](screenshots/relay-balance-vi-1440.png) · [Backup roles](docs/assets/council-gaps/accounts-backup-vi-1440.png) · [Mobile backup](docs/assets/council-gaps/accounts-backup-vi-390.png) · [Claude](docs/assets/council-gaps/accounts-claude-vi-390.png) · [Grok](docs/assets/council-gaps/accounts-grok-vi-390.png) · [OpenCode](docs/assets/council-gaps/accounts-opencode-vi-390.png) · [Demo roles](docs/assets/council-gaps/accounts-opencode-vi.png) · [Mobile footer](docs/assets/council-gaps/accounts-foot-vi-390.png)

### Connecting Accounts & Live Command Advisor (Web UI Wizard + Host/Docker Modes)

Run `foundry up --live` or `./start.sh --live` once. Open the [HUD](http://127.0.0.1:8787/), click **Accounts & Roles** and check for **Live config**. The CLI attaches `foundry.toml` automatically. Click **Sign in** on each row (`codex`, `grok`, `agy`, and `opencode` confirm the code in the browser; `claude` opens a POSIX command and a PowerShell command only after that click). Import an existing `$HOME` login into the profile named on the button, or **Clone** a signed-in row. Each row shows login status and any available 5h/7d quota data. Click **+ Add Account** to add a profile. Choose **Off (Unused)**, **Builder · Primary**, **Builder · Backup**, **Judge · Primary**, **Judge · Backup** or **Command Advisor** in its dropdown. Host mode disables judge roles for `opencode`. Primary accounts run in parallel. New backups cover all primaries with the same CLI and role on errors or quota limits (legacy per-primary pools in `foundry.toml` keep their paired primary). Click **Save Roles to foundry.toml** to keep changes across restarts. While a run is active, Save Roles queues the change and writes `foundry.toml` only after the run ends ([shot](screenshots/roles-queued-en-1440.png)). **Apply in Memory** appears only on an embedded HUD without a config file. **Preview only** in the demo never writes roles.

The header splits engine state (**HUD idle** / **Ready to run** / **Running** / **Finishing turn** / **Paused**) from logins (**Sign in** / **Accounts OK** / **Demo only**); clicking **Pause** while running enters sky-cyan **Finishing turn** (**Stop after merge** / **TURN DONE** cards; **Resume** cancels the pause) before holding in violet **Paused** until **Resume** continues from the saved checkpoint. Each profile belongs to one role (older shared folders are split in draft); `agy` passes `--no-server` so each `profile_dir` uses its own OAuth home. Docker starts offline (`docker_network = "bridge"` + `allow_oauth_egress = true` is opt-in for trusted cloud builds), and `preview_cmd` runs only with `backend = "local"`. **Command Advisor** respects `judge_backend` (`"host"` read-only on the real workspace with a SHA-256 tamper guard, or `"docker"` `:ro` enclave). Claude Code sign-in is `claude auth login` with `CLAUDE_CONFIG_DIR` pinned to the slot. To reopen an existing config without setup, run `foundry -c foundry.toml serve`.

## System Requirements

| Tier | CLI Slots | OS | Runtime | CPU / RAM / Disk | Isolation |
|---|---|---|---|---|---|
| **Demo (`demo`)** | **0** | Linux, macOS, Win11/WSL2 | Python `>=3.11`, Git | 2c / 2 GiB / 200 MB | Disposable temp workspace |
| **Local (`local`)** | **`>= 2`** | Linux, macOS, Win11/WSL2 | Python `>=3.11`, Git, CLIs | 4c / 8 GiB / 10 GiB | Isolated `HOME`; shares host FS & network |
| **Docker (Rec.)** | **`>= 2`** (2–4) | Linux, macOS, WSL2 | Python `>=3.11`, Git, Docker `>=24` | 4–8c / 16 GiB / 30 GiB | Non-root `--cap-drop=ALL`, default `--network none` |
| **SSH / KVM Fleet** | **4–6** | Linux KVM / Proxmox / VPS | Python `>=3.11`, OpenSSH, Docker | 16–32c / 24–32 GiB / 100+ GiB | Full VM kernel + optional host L3 firewall |

## Architecture (Dual-Zone Sandbox + Live 4-Stage Pipeline)

```mermaid
flowchart LR
  OP["Human Operator + Read-Only Command Advisor ([advisor])"] -->|1-click Send Plan| BOARD
  subgraph Z1["Zone 1: Build Sandbox (Docker / SSH / Local)"]
    B1["Peer Builders 1..N (profile_dirs failover)"] <--> BOARD["BOARD.md + Git + darkbox-runs/"]
    ENV["[environment] + [[tools]] -> CAPABILITY_MAP.md"] --> B1
    B1 <--> ARS["Shared Arsenal (arsenal_dir -> $EVO_ARSENAL)"]
  end
  subgraph Z2["Zone 2: Verification & Read-Only Council"]
    L1["Layer 1: Hygiene + verify_cmd (Docker, SSH or host)"] --> L2["Layer 2: Read-Only Council (Docker :ro / Host)"] --> HUD["Live Web HUD (4-Stage Pipeline + Open Live App)"]
  end
  BOARD -. "Code, CAPABILITY_MAP.md, screenshots" .-> L1
  L2 -. "[HOST GATE VERDICT] + live_status.json" .-> BOARD
```

- **Live 4-Stage Pipeline (`ops_room_dir/live_status.json` -> `/api/live`):** Atomic phase updates (`BUILD_TEAM` → `MERGE_SYNC` → `LAYER1_GATE` → `ZONE2_COUNCIL` → `IDLE`) and live per-builder/per-judge cards showing active slot, model, read-only/Vision mode, elapsed seconds, and failover count.
- **Open Live App (`preview_url`):** Configure `[foundry].preview_url`, write a URL into `workspace/PREVIEW_URL.txt`, or expose a live HTTP port in `[environment].extra_ports` to show the header **Open Live App** button (`foundry demo` ships with a live sample Pulse preview + bundled `pulse.png` gallery).
- **100% Offline Local-Candidate Verification (No Pre-Deploy Deadlock):** Even after cloning from GitHub, Zone 1 builds, spins up any web/API app on an ephemeral local port (`127.0.0.1`/sandbox), runs real browser/CLI tests, and Zone 2 approves the **local workspace candidate 100% offline** — never blocking PASS on undeployed external domains or remote pushes. Push/deploy once after Council `PASS`.
- **Shared Arsenal (`$EVO_ARSENAL`):** Persistent cross-project `bin/` (`PATH`), `lib/` (`PYTHONPATH`), and Soft + Hard `skills/` (`SKILL.md` + `scripts/<tool>.py`, auto-pulled from SSH/KVM under fail-closed secret hygiene and synced to all Builders, Judges & Advisor).

---

### Switch projects or run two boxes

Select a project under **Saved Projects** to open the **Switch Project** dialog. **Stop, Archive & Switch Here** waits for the running turn and archives the current workspace. **Keep Running & Open Separate Box** opens a copy with isolated project files, ops directory and HUD process. Both boxes share AI account quotas. After the copy starts, **Open Separate Box** is the link to the new port ([shot](screenshots/separate-vi-1440.png), [opened](screenshots/separate-open-en-1440.png)).

For `POST /api/start`, `POST /api/judge` and `POST /api/toggle-pause`, include the integer `project_epoch` from the `GET /api/live` snapshot you acted on. On `/api/toggle-pause`, send `"paused": true` to pause or `"paused": false` to resume. Omitting this field toggles the state. A missing, invalid or stale epoch returns HTTP 409 `PROJECT_CHANGED`. Review the current project before issuing a new command. The HUD and MCP `darkbox_run_control` supply the epoch automatically. See the warning on [desktop](screenshots/start-stale-en-1440.png) and [mobile](screenshots/start-stale-en-390.png).

For `POST /api/switch` or `POST /api/switch-run`, send the integer `project_epoch` from the `GET /api/live` response used to select the archive, its `run_name` and `mode` (`stop_and_switch` or `spawn_separate`). If you get HTTP 409 `PROJECT_CHANGED`, refresh and confirm the project again. MCP `darkbox_projects` with action `switch` includes the epoch automatically. Omitting the mode during a run returns HTTP 409. In `foundry demo`, **Simulate Live** previews activity, cooldowns and sample quota rings without running a CLI.

### Keep a local app running between rounds

For a trusted local workspace, add these lines to the existing `[foundry]` table and run `foundry serve`. Use the port your app listens on.

```toml
backend = "local"
preview_cmd = ["python3", "timer_app.py"]
preview_url = "http://127.0.0.1:3000/"
```

The HUD starts the foreground command in the workspace, stops it before a build or project change, and restarts it after the run or archive restore. Closing the HUD server stops the process. Use `python` on Windows if needed. This runs generated code with your host permissions. Demo, Docker and SSH workspaces never launch this command on the host. For those backends, use an already running app with a reachable preview URL.

## Key v0.4.7 Configuration Snippets (`foundry.toml`)

See [`foundry.example.toml`](foundry.example.toml) for the full annotated template and [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md) for every mount, network, Web HUD, and Command Advisor security boundary.

### 1. Dual-Docker Isolation + Ordered `profile_dirs` Failover + `preview_url`
```toml
[foundry]
backend = "docker"           # "docker" (recommended), "local", or "ssh"
judge_backend = "docker"     # separate read-only /workspace:ro Judge enclaves (or host read-only; judge_timeout_sec = 960, clamped [60, 1200])
docker_network = "none"      # default offline; set "bridge" + allow_oauth_egress = true for cloud CLIs
allow_oauth_egress = false   # opt-in mounts /profile:ro; preview_cmd runs only in backend = "local"
verify_cmd = ["python3", "-m", "unittest", "discover", "-v"]  # verify_timeout_sec = 300 (clamped [60, 1800])
preview_url = ""             # optional live app URL (or workspace/PREVIEW_URL.txt / extra_ports)

[[builders]]
id = "Agent-Codex"
adapter = "codex"
profile_dirs = ["~/.darkbox-profiles/codex-slot-1", "~/.darkbox-profiles/codex-slot-2"]  # retry interval from CLI, 5h fallback
model = "gpt-6.3-astra"
reasoning_effort = "high"
```

#### Reading local quota data

The 5h and weekly gauges show **remaining** percentages from the active profile. Codex uses that profile as `CODEX_HOME` and writes `sessions/**/*.jsonl`; for custom OpenAI-compatible Codex API relays (`model_provider` + `base_url`), run `foundry -c foundry.toml quota --probe-relay` (or `POST /api/accounts/connect` with `action: "refresh_quota"`) to cache sanitized `remaining_tokens`/`tokens_used` in `quota_live.json` (SSRF-blocked, zero API keys/prefixes serialized, auto-failover when depleted). For Antigravity (`agy`) and xAI Grok (`grok`), run `foundry -c foundry.toml quota` to inspect local snapshots, `foundry -c foundry.toml quota --probe-grok` (POSIX) to refresh Grok's weekly SuperGrok snapshot via the official `grok` CLI without spending LLM tokens, or `foundry quota --write <profile_dir> --h5 <pct> --week <pct> --h5-reset <ts> --week-reset <ts>` to update `quota_live.json` atomically (`FOUNDRY_AGY_QUOTA_FILE` / `FOUNDRY_GROK_QUOTA_FILE` overrides also apply per adapter).

The reader makes no network requests during HUD rendering. A missing local record, including sessions written only inside a container or remote VM, can leave a gauge unavailable. A rate-limited slot waits for the CLI's retry interval or five hours if none is reported. Turn counts and cooldowns live in the running server. They reset when you restart it or replace the roster.

### 2. Realtime Read-Only Command Advisor (`[advisor]`) & Remote VM (`backend = "ssh"`)
```toml
[advisor]
adapter = "codex"            # "agy", "claude", "codex", or "grok" (strictly read-only; never mutates /workspace)
profile_dirs = ["~/.darkbox-profiles/codex-advisor"]
model = "gpt-6.3-astra"
reasoning_effort = "medium"

# Optional remote KVM / Proxmox / VPS backend (set backend = "ssh" in [foundry]):
[ssh]
host = "198.51.100.20"       # RFC 5737 placeholder — replace with your VM IP or DNS hostname
user = "foundry"
port = 22
key_path = "~/.ssh/darkbox_foundry_ed25519"
remote_workspace = "/workspace"
remote_arsenal = "/opt/evo-arsenal"
strict_host_key_checking = "accept-new"
```
Command Advisor reads bounded live context via `POST /api/advisor` (1-click **Send Plan → Team Board**; roster-aware exclusive file assignments; deterministic zero-credential advisor in `foundry demo`). `backend = "ssh"` streams the workspace (excluding `.git/`) over OpenSSH + `tar` each round and auto-syncs allowlisted Builder OAuth profiles to the remote VM; optional KVM/cloud-init/L3 firewall kit lives in [`contrib/kvm-cloudinit/README.md`](contrib/kvm-cloudinit/README.md).

## Full Production CLI Workflow

Docker defaults are fail-closed (`docker_network = "none"`, `/profile` omitted, `/arsenal:ro`). For trusted projects where cloud CLIs inside Docker need outbound API access, explicitly pass `--docker-network bridge --allow-oauth-egress` and seed isolated profiles with `foundry doctor --seed-profiles` (never copies `~/.ssh`, `~/.aws`, or `~/.gnupg`).

```bash
# 1. Audit CLIs, $HOME OAuth sessions, >= 2 slot readiness, & Docker image
python3 -m darkbox_foundry.cli doctor --write-config foundry.toml

# 2. Build the hardened Zone 1 sandbox image (add INSTALL_BROWSER=1 for Chromium/Playwright QA and INSTALL_TOOLCHAINS for rust/go/ffmpeg/adb/db)
docker build -f Dockerfile.sandbox \
  --build-arg INSTALL_CLIS="codex claude" \
  --build-arg INSTALL_BROWSER=1 \
  --build-arg INSTALL_TOOLCHAINS="rust go ffmpeg adb db" \
  -t darkbox-foundry-sandbox:latest .

# 3. Initialize Archive-First workspace & sync universal rules/skills across every vendor
python3 -m darkbox_foundry.cli -c foundry.toml init --title "My First Dual-Zone Run"
python3 -m darkbox_foundry.cli -c foundry.toml sync-skills

# 4. Run the Dual-Zone loop + Live Web HUD in one terminal (or `foundry serve` / `foundry judge`)
python3 -m darkbox_foundry.cli -c foundry.toml run --serve 8787 --verify-cmd "python3 -m unittest discover -v"
```

> **Docker Sandbox vs. Sidecar Services (Postgres/Redis) vs. KVM:** DarkBox intentionally **never mounts `/var/run/docker.sock`** into Zone 1 builders (mounting `docker.sock` grants instant host-root escape). For 90% of projects, a single `Dockerfile.sandbox` container (`INSTALL_BROWSER=1` + needed `INSTALL_TOOLCHAINS`) is everything the AI team needs. If your project needs extra test services (PostgreSQL, Redis, MinIO, or another test container), run them on the host (`docker compose up -d`) and attach them via `host.docker.internal` + **+ Attach Tool / Device** (`[[tools]]`) — builders can also post `ACTION_NEEDED:` when a host service is missing. Only projects that must run Docker-in-Docker or `systemd` inside the sandbox itself need `backend = "ssh"` pointing to an isolated KVM VM (`contrib/kvm-cloudinit/`).

> **Minimum `>= 2` CLI Slots Enforcement:** `run` validates `>= 2` builder slots before launching (`MIN_CLI_SLOTS_REQUIRED`, exit code `2` if `< 2`; pass `--allow-single-slot` only for single-agent debugging, or use `foundry demo` for zero-AI preview).

## Pluggable Environment Packs (`packs/`), Skill Sync & Archive-First

Attach packs via `--pack packs/<name>.toml` or `packs = [...]` under `[foundry]`, and declare custom `[[tools]]` probes rendered into `/workspace/CAPABILITY_MAP.md` and the HUD:

| Pack File | Target Stack | Key Settings & Declared `[[tools]]` Probes |
|---|---|---|
| [`packs/web-fullstack.toml`](packs/web-fullstack.toml) | Node / TS / Python Web + E2E | Ports `3000/5173/8080`, `node-runtime`, `playwright-browser`, `local-dev-server`, `postgres-local` |
| [`packs/rust-web3.toml`](packs/rust-web3.toml) | Rust, Anchor, Solana / EVM | Cargo cache mount, RPC ports `8899/8545`, `rust-toolchain`, `cargo-clippy`, `anchor-cli`, `local-rpc-validator` |
| [`packs/gpu-ml.toml`](packs/gpu-ml.toml) | PyTorch CUDA & Local Inference | `gpu = true` (`--gpus all`), HuggingFace cache, `nvidia-gpu`, `pytorch-cuda`, `local-inference-api`, `ffmpeg-media` |
| [`packs/mobile-adb.toml`](packs/mobile-adb.toml) | Android ADB, Flutter, RN | Host ADB probes, optional private bridge, `adb-bridge`, `adb-connected-device`, `flutter-sdk`, `metro-bundler` |
| [`packs/mcp-and-bridge.toml`](packs/mcp-and-bridge.toml) | MCP Server, Host Bridge, Chrome CDP | `host.docker.internal`, `local-mcp-server` (HTTP/SSE), `host-http-bridge`, `chrome-cdp-browser` |

### Plugging In MCP Servers, Windows/Host Bridges & Android Phones (`[[tools]]` + `host.docker.internal`)
Plug in the device or start the local service. Ask **Command Advisor** or an external Commander connected via MCP to help wire and verify it. Choose **+ Attach Tool / Device**, supply a health endpoint or supported version check, and put a concrete invocation in `usage_hint`. **Refresh Capabilities** updates the HUD and `CAPABILITY_MAP.md`. The hint also reaches builder prompts. Use [`packs/mcp-and-bridge.toml`](packs/mcp-and-bridge.toml) for external services. The built-in MCP server works independently.

An online host probe alone cannot prove Docker access. On Linux, a trusted `[environment]` setting such as `extra_devices = ["/dev/video0"]` maps a device into Docker Zone 1 via `--device`. For **1-command Windows & Android/Redroid setup**, run the zero-dep Bearer-authenticated bridges in `contrib/bridges/` (`win_sandbox_bridge.ps1` for Windows apps/builds, `adb_bridge.ps1` / `adb_bridge.sh` pinned to one ADB serial) — full 3-minute step-by-step guide in **[`docs/CONNECT_DEVICES_GUIDE.md`](docs/CONNECT_DEVICES_GUIDE.md)**. For remote Linux hosts over Direct SSH or Tailscale SSH, configure `[ssh]` (`backend = "ssh"`) or attach a `[[tools]]` entry; MCP recipes live in **[`docs/MCP_GUIDE.md`](docs/MCP_GUIDE.md)**. Never expose the ADB port publicly. Review trusted TOML probes carefully because compound commands execute on the host.

### Built-in `.md` Harness, `foundry spec` & 9 Renovated Skills
Run `python3 -m darkbox_foundry.cli spec [topic]` for a ~750-token agent cheat-sheet (`toml|mcp|import|skills|judge|ssh|docker|bob`). `foundry init` + `foundry sync-skills` auto-provisions the shared `.md` harness and syncs **9 Apache-2.0 skills** across all 5 vendor CLIs:

| Markdown File | Created / Synced By | What It Holds & How It Helps the AI Team |
|---|---|---|
| [`rules/AGENTS.example.md`](rules/AGENTS.example.md) | `sync-skills` → `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` / `GROK.md` | **Global Operating Laws (12 rules, Hard Box Free Brains + 100% Offline Pre-Release):** enforces hard security/verification walls while empowering autonomous Ripple Traces, `>=3` edge-case probes, zero stubs, and `PROJECT_BRAIN.md` continuity. |
| `workspace/PROJECT_BRAIN.md` | Auto-created by `foundry init` | **Long-term per-project memory:** tracks verified implemented features, known gaps, architectural decisions, and next steps so every new round or freshly connected Commander AI understands the project in seconds. |
| `workspace/BOARD.md` | Auto-created by `foundry init` | **Shared peer message board:** merges every agent's round report (`inbox/`), human directives, `ACTION_NEEDED:` alerts, and `[HOST GATE VERDICT]` blockers into one chronological timeline. |
| `workspace/CAPABILITY_MAP.md` | Auto-generated by `foundry capabilities` | **Live environment & hardware map:** tells every builder which runtimes, tools, ADB devices, bridges, and external MCP endpoints are online right now and how to invoke them (`usage_hint`). |
| `evo-arsenal/CATALOG.md` | Auto-created in `arsenal_dir` (`$EVO_ARSENAL`) | **Cross-project reusable asset index:** survives across ALL projects (`init --new-run`), indexing compiled `bin/` tools, `lib/` helpers, and custom `skills/` so later projects inherit earlier wins automatically. |
| `workspace/MISSION.md` | Optional (`--mission-file` / MCP) | **Active project brief:** defines goals, constraints, and hard PASS/FAIL acceptance criteria for the current run. |

**9 Renovated Apache-2.0 Starter Skills (`skills/*/SKILL.md` — full lifecycle + optional 3D):**

| Skill | Lifecycle Stage | What It Prevents / Improves |
|---|---|---|
| [`darkbox-plan-and-scope`](skills/darkbox-plan-and-scope/SKILL.md) | Plan & Hygiene | Pre-flight legacy audit, locks **Canonical Patterns** in `PROJECT_BRAIN.md`, slices multi-file work cleanly, prevents over-engineering. |
| [`darkbox-peer-coordination`](skills/darkbox-peer-coordination/SKILL.md) | Parallel Build | Non-overlapping slice ownership, **bans broad `pkill -f`** (ephemeral `port=0` tests), surgical `git add`, `Re-run Judge` after manual fixes. |
| [`darkbox-systematic-debugging`](skills/darkbox-systematic-debugging/SKILL.md) | Debug & Fix | Reproduces failures first, traces true root cause (incl. OS quirks), bans blind retries, locks every fix with a regression test. |
| [`darkbox-ui-craft`](skills/darkbox-ui-craft/SKILL.md) | Frontend & UX (**Hard CLI**) | Anti-slop UI + bundled [`ui_viewport_gate.py`](skills/darkbox-ui-craft/scripts/ui_viewport_gate.py) (Playwright real-DOM overflow, clipping, gradient WCAG AA contrast & PNG `IEND` gate). |
| [`darkbox-self-trial`](skills/darkbox-self-trial/SKILL.md) | Offline Self-Trial | Starts the real built app on an ephemeral local port (`127.0.0.1`/sandbox) and stress-tests UX, OAuth/HTTP, and device bridges 100% offline. |
| [`darkbox-security-hygiene`](skills/darkbox-security-hygiene/SKILL.md) | Security (**Hard CLI**) | Per-role isolation + bundled zero-dep [`secret_git_gate.py`](skills/darkbox-security-hygiene/scripts/secret_git_gate.py) (working tree, `.zip`/`.gz`, private IPs & full Git history). |
| [`verification-first`](skills/verification-first/SKILL.md) | Pre-Signoff | Requires full test suite discovery (`rc=0`), real rendered screenshot inspection, and hygiene scan before emitting `STATUS: MISSION_COMPLETE`. |
| [`darkbox-self-evolving-memory`](skills/darkbox-self-evolving-memory/SKILL.md) | Hard-Gate Memory | **Hard-Gate-First (`Error → Gate`)**: turns recurring mistakes into automated `verify_cmd`/lint checks first, then captures `$EVO_ARSENAL` tools & skills. |
| [`darkbox-3d-bob`](skills/darkbox-3d-bob/SKILL.md) | Optional 3D/GLB | Drives optional single-binary MIT `bndrwe/bob` (`bob spec` + geometry self-checks + `--preview`) for GLB/STL/OBJ/STEP/FBX, Three.js & Remotion 3D assets. |

**Practical Advice on Using & Growing Your `.md` Files and Skills:**
1. **Stay lean & Hard-Gate-First:** We ship **9 focused skills** so prompts stay crisp. Never patch repeated AI mistakes with prose alone — turn recurring errors into a deterministic test/lint rule in `verify_cmd` first, and add short `SKILL.md` playbooks to `./skills/` or `$EVO_ARSENAL/skills/` only for judgment calls.
2. **Keep private company/infra rules outside public Git:** Drop private `<name>/SKILL.md` folders or a private `rules.md` into the git-ignored [`custom-skills/`](custom-skills/README.md) starter folder (or any local path), point `[foundry].rules_file` and `[environment].extra_skill_dirs` to it, and run `foundry sync-skills` — synced cleanly into every vendor (`codex`, `claude`, `grok`, `agy`, `opencode`) without ever pushing private workflows to Git. You can also drop community skills (`npx skills add ...`) into `custom-skills/` or `./skills/` and re-sync.

### Archive-First (Zero `rm -rf`) & Importing an Existing Project
New projects (`init --new-run` or HUD **+ New Project**) archive the active workspace into `darkbox-runs/<YYYYMMDD_HHMMSS>_<label>/` while keeping `$EVO_ARSENAL` intact. Outside `demo`, you can import code in **3 ways**. A server folder keeps its Git history, an HTTPS clone takes the latest commit, and browser uploads omit `.git`. Existing `PROJECT_BRAIN.md` files carry over.
1. **Web HUD (`+ New Project` & `Git Sync`):** Click **`Upload Folder`** or **`Upload .zip`** from your browser (works with remote servers; browser folder upload skips `.git`, private credential folders, common `.env`/key files, and caches before sending), or paste a public `https://` GitHub/GitLab URL or server folder path (remote paths need local access or pasting the Bearer token directly in `+ New Project` or **Capabilities & Tools**). Leave verify command blank to auto-detect, then click **Start Run** when ready (or check immediate start). Use **`Git Sync`** anytime to fast-forward pull new GitHub commits (auto-logging `[GIT SYNC]` to `BOARD.md`), push AI work to a safe PR branch (secret-hygiene gated, non-force, memory-only PAT or host SSH/`gh`), or **Download `.zip`**.
2. **CLI / Manual Archive:** Run `foundry -c foundry.toml init --new-run --title "<Name>" --from <folder-or-https-url>` (or copy a clean folder into `darkbox-runs/<slug>/` and pick it in **Saved Projects**).
3. **Commander AI (MCP):** Call `darkbox_projects(action="import", title="<Name>", source="<folder-or-https-url>", mission="...")`.

**Sign in to GitHub.** In **Git Sync**, **Sign in to GitHub** appears when this host has no `gh` login ([button](screenshots/git-sync-vi-1440.png), [device code](screenshots/github-login-en-1440.png)). Click it, open the GitHub device page, and enter the one-time code. Foundry then uses that login for pull and push. It does not run `gh auth setup-git`, and it does not write the code on the board. Leave the one-time PAT blank to use `gh` or host SSH. The remote field is **Remote HTTPS URL** for GitHub or GitLab (`https://` only, not SSH). GitLab does not use the GitHub button. Paste an HTTPS URL and a one-time PAT, or use host SSH. A sharp [Action Needed](screenshots/action-needed-en-1440.png) strip ([also](screenshots/git-button-vi-1440.png)) appears above the board when a login or tool needs you, and stays hidden otherwise. [Folder selected](screenshots/folder-ready-en-1440.png) shows the file count before create ([folder](screenshots/upload-folder-en-1440.png), [ZIP](screenshots/upload-zip-en-1440.png)).

| Include / Exclude | Exact Files & Folders (Manual & AI-Assisted Import) |
|---|---|
| **MUST INCLUDE** | Source code, tests, dependency manifests/lockfiles (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`). |
| **STRONGLY RECOMMENDED** | `PROJECT_BRAIN.md` (verified features, known bugs, next steps — verified locally offline, never gating local PASS on undeployed prod URLs), `MISSION.md` / goal + local `verify_cmd`, `.env.example` (blank keys), small test fixtures, optional `.git/` and project `AGENTS.md`/`skills/`. |
| **NEVER PUSH** | Real secrets (`.env`, `.env.local`, `*.pem`, `*.key`, OAuth/API tokens, production database dumps). Review files before importing. Foundry skips credential folders such as `.aws` and `.ssh` at every depth and rejects imports that keep them in the Git index or history. If [ZIP download is blocked](screenshots/zip-blocked-en-1440.png), remove any exposed keys or tokens and retry. |
| **DO NOT PUSH** | Heavy caches & symlinks (`node_modules/`, `.venv/`, `venv/`, `.venvs/`, `.evo-venv/`, `target/`, `.next/`, `.nuxt/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/` — auto-skipped by `import` & SSH sync; `dist/`, `build/` & `external_tools/` are skipped by `import` but round-tripped in SSH rounds). Mount >100 MB datasets/media read-only via `[environment].extra_mounts`. |

> **AI Push Prompt:** *"Audit `<folder>`: exclude `.env`/keys and caches (`node_modules`, `.venv`, `target`), write/update `PROJECT_BRAIN.md` (working features, gaps, exact test cmd), call `darkbox_projects(action='import', title='...', source='...')`, then run `darkbox_run_control(action='judge', mode='council')` for a baseline before editing."*

```bash
python3 -m darkbox_foundry.cli -c foundry.toml init --new-run --title "Existing App" --from /path/to/my-repo
python3 -m darkbox_foundry.cli -c foundry.toml init --new-run --title "GitHub App" --from https://github.com/org/repo.git
python3 -m darkbox_foundry.cli -c foundry.toml list-runs && python3 -m darkbox_foundry.cli -c foundry.toml switch-run <run>
```

## Verification & Zero-Leak Hygiene
```bash
# 1. Syntax & full stdlib test suite (0 external Python deps)
python3 -m py_compile darkbox_foundry/*.py tests/*.py scripts/*.py
python3 -m unittest discover -s tests -v

# 2. Blank-machine installer check & browser E2E (on a trusted LAN or local loopback)
bash -n install.sh start.sh && ./install.sh --check
python3 scripts/check_demo.py "http://127.0.0.1:8080/" "$HOME/foundry-browser-proof" --live-host 127.0.0.1
python3 -m scripts.check_hud_layout --output evidence
```

- **Linux + Docker release verification (`v0.4.7`):** All unit, Codex relay token telemetry & failover, configurable `judge_timeout_sec` + host read-only workspace audit, built-in MCP (`stdio` + fail-closed `HTTP 401` Bearer token), bilingual `EN | VI` + `report_language`, hotplug `+ Attach Tool / Device` + `extra_devices`, cross-platform `packs/`, Windows 11 concurrency/compat, Accounts & Roles wizard, host/Docker Command Advisor, partial `builders_ready`, `blind_user_trial`, `preview_cmd`, Dual-Docker enclave, real loopback OpenSSH (`sshd`), and HTTP tests pass with `0 skipped`; see [`docs/VERIFICATION_EVIDENCE.md`](docs/VERIFICATION_EVIDENCE.md) and [`docs/FIELD_NOTES.md`](docs/FIELD_NOTES.md).
- **Browser acceptance (`scripts/check_demo.py`):** Exercises Desktop (`1440×900`) and Mobile (`390×844`) Chromium views (Precision Foundry theme + `@keyframes` & `prefers-reduced-motion`, live `EN <-> VI` toggle, `Connect AI (MCP)` modal + `Copy MCP Config`, `Command Advisor` unbound notice + `Send Plan → Team Board`, `Action Needed` strip, `+ Attach Tool / Device` + `Refresh Capabilities`, **Accounts & Roles** wizard, **Switch Project**, `overflow=0`, `overlapPx=0`, `errors=[]`).
- **Built-in Layer 1 Release Hygiene (`darkbox_foundry/judge.py`):** Blocks Zone 2 promotion on leaked private keys, cloud/vendor tokens, staged/obfuscated profile credentials, or RFC 1918 / RFC 6598 private LAN IP addresses.

## License

[Apache License 2.0](LICENSE) — built for systems engineers, teams, and solo builders who want sovereign, auditable, multi-vendor AI factories. See [`NOTICE`](NOTICE) for attribution.

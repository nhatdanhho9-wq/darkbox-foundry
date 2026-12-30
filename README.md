# DarkBox Foundry

[English](README.md) | [Tiếng Việt](README.vi.md)

**Dual-Zone Multi-CLI Agent Factory: give two or more coding CLIs a shared workspace, a live 4-stage pipeline HUD, a read-only Command Advisor, and an independent multi-vendor Judge Council.**

[![Version](https://img.shields.io/badge/version-0.4.2-F59E0B?style=flat-square)](#) [![Python >= 3.11](https://img.shields.io/badge/python-%3E%3D3.11-22C55E?style=flat-square)](#system-requirements) [![Runtime Deps: 0](https://img.shields.io/badge/runtime%20deps-0-14F195?style=flat-square)](#verification--zero-leak-hygiene) [![CLI Slots: >= 2](https://img.shields.io/badge/CLI%20slots-%3E%3D2%20%280%20for%20demo%29-A78BFA?style=flat-square)](#why-peer-flat--multi-vendor) [![License: MIT](https://img.shields.io/badge/license-MIT-22C55E?style=flat-square)](LICENSE)

![DarkBox Foundry Live Web HUD — Desktop 1440×900](docs/assets/foundry-hud-desktop.png)
![DarkBox Foundry Live Web HUD — Mobile 390×844](docs/assets/foundry-hud-mobile.png)

> **BYOS Notice:** Live runs use your own CLI subscriptions (`codex`, `claude`, `grok`, `agy`, `opencode`); you remain responsible for each vendor's Terms of Service and rate limits. Zero external Python runtime dependencies.

---

## 3 Onboarding Paths

### Path 1 — Zero-Prereq Blank Machine (`install.sh` / `install.ps1`)
Download just `install.sh` or `install.ps1` from your trusted repository (no Git checkout needed; both accept `FOUNDRY_REPO_URL`). On fresh Linux (Ubuntu/Debian/Fedora/Arch), macOS, headless VPS, or clean Windows 10/11 (`winget` for Git, Python, Node.js LTS), it installs prerequisites, optional Docker and vendor CLIs (`codex`, `claude`, `opencode`), clones/updates the repo, and launches `foundry up` (allow time for package downloads and the first Docker build).

```bash
# Linux / macOS / headless VPS (supports --check and --dry-run)
bash install.sh --check
printf "Repository HTTPS clone URL: "
read -r repo
bash install.sh --repo "$repo" --install-clis "codex claude"

# Headless Linux server ($DISPLAY empty): keep HUD on 127.0.0.1 and tunnel from your laptop
ssh -L 8787:127.0.0.1:8787 <user>@<your-server-host>
# Headless CLI OAuth sign-in without a local browser:
codex login --device-auth
```

```powershell
# Clean Windows 10/11 via winget (supports -Check and -DryRun)
.\install.ps1 -Check
.\install.ps1 -RepoUrl (Read-Host "Repository HTTPS clone URL") -InstallClis "codex claude"
```

### Path 2 — 1-Command Launcher (`foundry up` / `start.sh` / `start.bat`) or 0-Credential `demo`
Inside a fresh clone (Python `>= 3.11` + Git, zero `pip` deps required):

```bash
# Instant 0-credential interactive HUD (4-Stage Pipeline + Demo Command Advisor + sample Pulse gallery + Open Live App)
python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080

# 1-command onboarding: runs doctor, builds sandbox image if Docker is running (skip with --no-docker-build),
# writes foundry.toml if missing, runs init + sync-skills + capabilities, and opens the HUD
# (falls back gracefully to interactive demo + login guide if < 2 authenticated CLI slots are ready)
./start.sh                    # or: start.bat on Windows
# Optional editable install for the short `foundry` command.
# A venv avoids PEP 668 on Ubuntu 24.04 / Debian 12+. Keep build isolation
# enabled so pip can install setuptools in a fresh Python 3.12 environment.
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e . && foundry up --host 127.0.0.1 --port 8787
```

Open [http://127.0.0.1:8080/](http://127.0.0.1:8080/) (or `:8787` with `foundry up`). The Web HUD has no built-in login and binds loopback (`127.0.0.1`) by default; pass `--host 0.0.0.0` only on a trusted LAN or behind an authenticated reverse proxy (see [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md)).

## 1-Prompt AI Install (Path 3 — Hand to Antigravity, Claude Code, Codex, or Grok)

Clone this repository and paste this prompt into your AI assistant (full guide: [`AI_BOOTSTRAP_PLAYBOOK.md`](AI_BOOTSTRAP_PLAYBOOK.md)):

```text
Open this repository (darkbox-foundry) and read AI_BOOTSTRAP_PLAYBOOK.md from start to finish.
1. Run `python3 -m darkbox_foundry.cli doctor` to audit my Python version, Git, Docker daemon/image, existing $HOME OAuth login sessions, and whether I have >= 2 CLI slots ready.
2. If I have < 2 authenticated CLI slots, explain my exact options (`2x agy`, `agy + codex`, `claude + codex`, or `codex + grok`) and start `python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080` so I can preview the Live Web HUD locally at `http://127.0.0.1:8080/` immediately (use `--host 0.0.0.0` only on a trusted LAN).
3. Generate `foundry.toml` via `python3 -m darkbox_foundry.cli doctor --write-config foundry.toml`, help me attach an environment pack from `packs/` (`web-fullstack.toml`, `rust-web3.toml`, `gpu-ml.toml`, `mobile-adb.toml`, or `mcp-and-bridge.toml`) plus any custom `[[tools]]` I need, build `Dockerfile.sandbox` with `--build-arg INSTALL_CLIS="codex claude"` if Docker is available, run `init` + `sync-skills`, and verify the full test suite before reporting exact observed output.
```

---

## Recommended Operating Model: 3-Tier Commander + Built-in MCP

| Tier | People and models | Responsibility |
|---|---|---|
| **Tier 0 — Commander AI** | A human directing Antigravity, Claude Code, Cursor, Codex CLI, Grok CLI, or MCP-capable ChatGPT, Claude or Gemini Web | Plan host setup and device wiring. With separate host permission, install dependencies. Use MCP to steer the mission, inspect evidence and resolve human decisions. |
| **Tier 1 — Peer Builders** | 2–3 coding CLIs from different vendors in Zone 1 | Split work on `BOARD.md`, cross-audit changes, run an isolated self-trial and capture screenshots. |
| **Tier 2 — Independent Judge Council** | A strong reasoning model for review, a vision model for Visual QA, and a Blind User Trialist (`focus = "blind_user_trial"`) | Check the build, review real screenshots and try the documented workflow from a clean start. Report blockers independently of the builders. |

For example, have the Commander ask for a mobile checkout screen, have peers implement and test it, then have the trialist complete a purchase with test data. Inspect the resulting PNG and verdict before starting the next round. The [field notes](docs/FIELD_NOTES.md) document where independent review caught real defects.

### Connect AI (MCP)

- **Local stdio** — from an installed checkout, use `foundry mcp --print-config` or [`.mcp.json.example`](.mcp.json.example). Give the client an absolute config path. From source, run `python3 -m darkbox_foundry.cli mcp --config foundry.toml`.
- **Remote HTTP** — use **Connect AI (MCP) → Copy MCP Config** in the HUD. Configure a reachable HTTPS endpoint for `POST /mcp` on a client that supports this transport and authentication method. Non-loopback binds require `Authorization: Bearer <token>` and reject invalid or missing credentials with HTTP 401. Set `FOUNDRY_MCP_TOKEN` or `--mcp-token`, or use the generated `mcp.token` in `ops_room_dir` (POSIX mode `0600`). Loopback access is open unless a token is configured.
- **First call** — ask the client to call `darkbox_status`, inspect `darkbox_read_verdict`, then list and retrieve a PNG via `darkbox_screenshot`. Review any `ACTION_NEEDED:` entries before starting a round.
- **Trust boundary** — MCP gives full factory control and visual inspection without an arbitrary host root shell. Rounds can execute project code. Use isolation and grant access only to trusted clients. Keep the rest of the HUD private behind a separate login. Never publish the token or put it in a shared board.

The **EN | VI** switch changes both the HUD and the report language. Choose **AI reports** in Command Advisor to override the report language separately. In `[foundry]`, set `ui_language` and `report_language` to `"en"` or `"vi"` for independent defaults. Both default to English. Existing `[copilot]` and `POST /api/copilot` integrations remain supported. Use `[advisor]` and `POST /api/advisor` for new setups.

## Why Peer-Flat + Multi-Vendor + 3-Role Verification?

Real engineering lessons from dogfooding DarkBox Foundry across `v0.2.0 -> v0.4.1` — read the full deep-dive and measured evidence in **[`docs/FIELD_NOTES.md`](docs/FIELD_NOTES.md)**.

### 3-Role Verification Model (Builder Team + Technical/Security Judges + Blind End-User Trialist)

- **Role 1 — Builder Team (`[[builders]]`, Zone 1):** Parallel flat peers read `BOARD.md`, `CAPABILITY_MAP.md`, and Git directly and cross-audit sibling diffs. If at least 1 builder succeeds and `verify_cmd` passes while a sibling hits a transient exit, Layer 1 attaches `PARTIAL_BUILDER_PARTICIPATION` for Zone 2 Judges instead of wiping valid work to `0/100` (still fail-closed at `0/100` on `0` successful builders or profile-staging refusal).
- **Role 2 — Technical & Security Judges (`[[judges]]`, Zone 2):** Independent read-only multi-vendor reviewers (`codex -i` Vision QA, `grok` red-team, `claude`/`agy` architecture) audit code, security, and hygiene.
- **Role 3 — Blind End-User Trialist (`focus = "blind_user_trial"`, Zone 2):** Evaluates strictly as a **first-time non-author user**. The working directory is a pack that contains **only** `README.md` and live HUD screenshots (no source tree, `BOARD.md`, Layer 1 scores, or capability map) — catching broken buttons, config walls, and cold-start friction before shipping.

### Hierarchical Leader-Worker Tickets vs. Peer-Flat & Single-Vendor vs. Multi-Vendor

| Dimension / Setup | Legacy / Narrow Approach | DarkBox Foundry (`v0.4.2`) |
|---|---|---|
| **Coordination** | Hierarchical Leader → Worker tickets bottleneck context and leave workers blind to sibling stubs. | **Peer-Flat + Shared Harness** (`BOARD.md` + `CAPABILITY_MAP.md`) steered by **1 Human Operator + 1 Read-Only Command Advisor (`[advisor]`)** via 1-click **Send Plan → Team Board**. |
| **Vendor Diversity** | **Single-Vendor** (`2x agy`, `2x codex`) meets the `>= 2` slot minimum quickly but shares correlated blind spots. | **2–3 Multi-Vendor** (`codex` + `claude`/`agy` + `grok`) caught real `390×844` mobile contrast/Ready-dot bugs, host `verify_cmd` exposure, timing-math errors, and Windows/UX defects in dogfooding. |

---

## Reading a live run

1. Open **Pulse Monitor** in the demo: the gallery shows four HTTP responses (`3/4` pass because redirects count as healthy), and **Open Live App** opens the sample page in a new tab.
2. Ask the Command Advisor how to test the empty window, review the proposed plan, and send it to the board (saves a note without launching a round).
3. Use **Send & Run** to start builders (demo runs simulate turns; real runs require signed-in profiles and a working backend).
4. Watch the 4-stage pipeline and agent cards as builders finish: slot numbers identify the active account without publishing profile paths, and failover counts span the current process.
5. Check Layer 1 before reading Council votes: a failed gate skips the Council, a fast review can be provisional, and the pipeline returns to idle when the loop stops.

### Connecting Accounts & Live Command Advisor (Web UI Wizard + Host/Docker Modes)

If `foundry up` opens the disposable demo, exit with Ctrl+C and run `foundry serve` in the same directory. Visit http://127.0.0.1:8787/ to connect real accounts. A failover slot backs up one builder and does not count as a second peer.

Click **`Accounts & Roles`** in the HUD header (`/api/accounts`, `/api/accounts/connect`, `/api/accounts/save`) to configure all 5 CLIs (`codex`, `agy`, `claude`, `grok`, `opencode`) without hand-editing `foundry.toml`: import `$HOME` OAuth logins safely (never touches `~/.ssh` or `~/.aws`), run 1-click Codex `Device Login` (`codex login --device-auth` with live verification link + one-time code polling), checkbox-assign **Builder Team**, **Zone 2 Judge** (`opencode` disabled in host mode), and **Command Advisor**, append `+ Add Failover Slot`, and click **Save Roles to foundry.toml** to hot-reload immediately (interactive preview only in `demo` mode).

The header splits the engine from logins. **HUD idle**, **Running**, and **Paused** describe only the foundry loop. **Sign in** means the roster is not logged in. **Ready to run** and **Accounts OK** appear only when every builder, judge, and Command Advisor profile has a login file. **Demo only** is a preview and is never a live login. The login count inside **Accounts & Roles** counts selected profile folders. Several folders can still be the same account. On a phone, the vendor list scrolls above the footer so the next CLI card is not covered. `agy` slots pass `--no-server` so each `profile_dir` uses its own OAuth home instead of one shared daemon.

Docker starts offline. For trusted cloud builds only, set `docker_network = "bridge"` and `allow_oauth_egress = true` under `[foundry]`. This gives the container network access and read-only access to the selected profile. **Open Live App** starts `preview_cmd` only with `backend = "local"`. For Docker, provide a running app and a reachable preview URL.

Each profile belongs to one role. Pick a role before clicking **+ Add Failover Slot**. If several peers use the same CLI, the first remaining peer in that role gets the backup. Use separate logins for independent review. The wizard separates shared folders in older configurations for you to review before saving. **Preview only** changes the demo only.

**Command Advisor** respects your configured `judge_backend`: `"host"` runs read-only directly on the host over an empty scratch directory (so `agy`, `codex`, `claude`, and `grok` work out-of-the-box without Docker); `"docker"` runs in a disposable `:ro` container using `docker_image`, `docker_network`, and `allow_oauth_egress`. Treat Command Advisor questions and board context as data shared with the chosen vendor; see [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md).

### Repeating setup

Run `foundry up --no-docker-build --no-serve` to prepare the project without building the image or opening a listener; existing configuration is preserved.

## System Requirements

| Tier | CLI Slots | OS | Runtime | CPU / RAM / Disk | Isolation |
|---|---|---|---|---|---|
| **Demo (`demo`)** | **0** | Linux, macOS, Win11/WSL2 | Python `>=3.11`, Git | 2c / 2 GiB / 200 MB | Disposable temp workspace |
| **Local (`local`)** | **`>= 2`** | Linux, macOS, Win11/WSL2 | Python `>=3.11`, Git, CLIs | 4c / 8 GiB / 10 GiB | Isolated `HOME`; shares host FS & network |
| **Docker (Rec.)** | **`>= 2`** (2–4) | Linux, macOS, WSL2 | Python `>=3.11`, Git, Docker `>=24` | 4–8c / 16 GiB / 30 GiB | Non-root `--cap-drop=ALL`, default `--network none` |
| **SSH / KVM Fleet** | **4–6** | Linux KVM / Proxmox / VPS | Python `>=3.11`, OpenSSH, Docker | 16–32c / 24–32 GiB / 100+ GiB | Full VM kernel + optional host L3 firewall |

---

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
    L1["Layer 1: Hygiene + Sandboxed verify_cmd"] --> L2["Layer 2: Read-Only Council (Docker :ro / Host)"] --> HUD["Live Web HUD (4-Stage Pipeline + Open Live App)"]
  end
  BOARD -. "Code, CAPABILITY_MAP.md, screenshots" .-> L1
  L2 -. "[HOST GATE VERDICT] + live_status.json" .-> BOARD
```

- **Live 4-Stage Pipeline (`ops_room_dir/live_status.json` -> `/api/live`):** Atomic phase updates (`BUILD_TEAM` → `MERGE_SYNC` → `LAYER1_GATE` → `ZONE2_COUNCIL` → `IDLE`) and live per-builder/per-judge cards showing active slot, model, read-only/Vision mode, elapsed seconds, and failover count.
- **Open Live App (`preview_url`):** Configure `[foundry].preview_url`, write a URL into `workspace/PREVIEW_URL.txt`, or expose a live HTTP port in `[environment].extra_ports` to show the header **Open Live App** button (`foundry demo` ships with a live sample Pulse preview + bundled `pulse.png` gallery).
- **Shared Arsenal (`$EVO_ARSENAL`):** Persistent tools directory configured via `arsenal_dir` (default `./evo-arsenal`, mounted `/arsenal:ro` by default in Docker) storing `bin/` (`PATH`), `lib/` (`PYTHONPATH`), and `skills/` across Archive-First project switches.

---

### Keep a local app running between rounds

For a trusted local workspace, add these lines to the existing `[foundry]` table and run `foundry serve`. Use the port your app listens on.

```toml
backend = "local"
preview_cmd = ["python3", "timer_app.py"]
preview_url = "http://127.0.0.1:3000/"
```

The HUD starts the foreground command in the workspace, stops it before a build or project change, and restarts it after the run or archive restore. Closing the HUD server stops the process. Use `python` on Windows if needed. This runs generated code with your host permissions. Demo, Docker and SSH workspaces never launch this command on the host. For those backends, use an already running app with a reachable preview URL.

## Key v0.4.2 Configuration Snippets (`foundry.toml`)

See [`foundry.example.toml`](foundry.example.toml) for the full annotated template and [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md) for every mount, network, Web HUD, and Command Advisor security boundary.

### 1. Dual-Docker Isolation + Ordered `profile_dirs` Failover + `preview_url`
```toml
[foundry]
backend = "docker"           # "docker" (recommended), "local", or "ssh"
judge_backend = "docker"     # separate read-only /workspace:ro Judge enclaves
docker_network = "none"      # default offline; set "bridge" + allow_oauth_egress = true for cloud CLIs
allow_oauth_egress = false   # opt-in mounts /profile:ro; preview_cmd runs only in backend = "local"
verify_cmd = ["python3", "-m", "unittest", "discover", "-v"]
preview_url = ""             # optional live app URL (or workspace/PREVIEW_URL.txt / auto-detected extra_ports)

[[builders]]
id = "Agent-Codex"
adapter = "codex"
# Immediate in-turn failover across accounts on 429 / 5-hour quota / credit limits (5h cooldown)
profile_dirs = [
  "~/.darkbox-profiles/codex-slot-1",
  "~/.darkbox-profiles/codex-slot-2",
]
model = "gpt-6.3-astra"
reasoning_effort = "high"
```

### 2. Realtime Read-Only Command Advisor (`[advisor]`)
```toml
[advisor]
adapter = "codex"            # "agy", "claude", "codex", or "grok" (strictly read-only; never mutates /workspace)
profile_dirs = ["~/.darkbox-profiles/codex-advisor"]
model = "gpt-6.3-astra"
reasoning_effort = "medium"
```
Chats with live context (`BOARD.md` tail, latest Zone 2 verdict, `CAPABILITY_MAP.md`, 4-stage pipeline status, recent `git log`) via `POST /api/advisor` and offers a 1-click **Send Plan → Team Board** button. In `foundry demo`, runs a deterministic zero-credential advisor labeled `Demo Command Advisor — configure [advisor] in foundry.toml for live CLI`.

### 3. Universal Remote VM / VPS Backend (`backend = "ssh"`)
```toml
[foundry]
backend = "ssh"
judge_backend = "docker"

[ssh]
host = "198.51.100.20"       # RFC 5737 placeholder — replace with your KVM/Proxmox/VPS host
user = "foundry"
port = 22
key_path = "~/.ssh/darkbox_foundry_ed25519"
remote_workspace = "/workspace"
remote_arsenal = "/opt/evo-arsenal"
strict_host_key_checking = "accept-new"
```
Each round streams the workspace (excluding `.git/`) over OpenSSH + `tar` into a fresh directory under `remote_workspace` and pulls back new/changed regular files before Zone 2 review. Optional Linux KVM + cloud-init + L3 firewall kit lives in [`contrib/kvm-cloudinit/README.md`](contrib/kvm-cloudinit/README.md) with CI dry runs and a separate Debian 12 KVM test of OpenSSH, tar and nftables.

---

## Full Production CLI Workflow

Docker defaults are fail-closed (`docker_network = "none"`, `/profile` omitted, `/arsenal:ro`). For trusted projects where cloud CLIs inside Docker need outbound API access, explicitly pass `--docker-network bridge --allow-oauth-egress` and seed isolated profiles with `foundry doctor --seed-profiles` (never copies `~/.ssh`, `~/.aws`, or `~/.gnupg`).

```bash
# 1. Audit CLIs, $HOME OAuth sessions, >= 2 slot readiness, & Docker image
python3 -m darkbox_foundry.cli doctor --write-config foundry.toml

# 2. Build the hardened Zone 1 sandbox image with selectable vendor CLIs (codex, claude, opencode, all, none)
docker build -f Dockerfile.sandbox \
  --build-arg INSTALL_CLIS="codex claude" \
  -t darkbox-foundry-sandbox:latest .

# 3. Initialize Archive-First workspace & sync universal rules/skills across every vendor
python3 -m darkbox_foundry.cli -c foundry.toml init --title "My First Dual-Zone Run"
python3 -m darkbox_foundry.cli -c foundry.toml sync-skills

# 4. Run the Dual-Zone loop + Live Web HUD in one terminal (or `foundry serve` / `foundry judge`)
python3 -m darkbox_foundry.cli -c foundry.toml run --serve 8787 --verify-cmd "python3 -m unittest discover -v"
```

> **Minimum `>= 2` CLI Slots Enforcement:** `run` validates `>= 2` builder slots before launching (`MIN_CLI_SLOTS_REQUIRED`, exit code `2` if `< 2`; pass `--allow-single-slot` only for single-agent debugging, or use `foundry demo` for zero-AI preview).

---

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

An online host probe alone cannot prove Docker access. On Linux, a trusted `[environment]` setting such as `extra_devices = ["/dev/video0"]` maps a device into Docker Zone 1 via `--device`. Check permissions first. On Windows, install the right driver and verify a private bridge from the container. For ADB, enable USB debugging and authorize the phone before running `adb devices`. Never expose the ADB port publicly. Review trusted TOML probes carefully because compound commands execute on the host.

### Universal Rule & Skill Sync (`sync-skills`)
One `AGENTS.md` + `skills/<name>/SKILL.md` (plus `[environment].extra_skill_dirs` and `$EVO_ARSENAL/skills/`) syncs automatically across every vendor (real copies in Docker/SSH mode; hidden `.foundry-backup` backups for conflicts):

| Vendor Adapter | Synced Rules Path | Synced Skills Directory |
|---|---|---|
| `codex` | `<profile>/AGENTS.md` | `<profile>/skills/<name>` |
| `claude` | `<profile>/.claude/CLAUDE.md` | `<profile>/.claude/skills/<name>` |
| `grok` | `<profile>/.grok/AGENTS.md` & `<profile>/.grok/GROK.md` | `<profile>/.grok/skills/<name>` |
| `agy` | `<profile>/.gemini/GEMINI.md` | `<profile>/.gemini/config/skills/<name>` |
| `opencode` | `<profile>/.config/opencode/AGENTS.md` | `<profile>/.config/opencode/skills/<name>` |

### Archive-First Guarantee (Zero `rm -rf`)
Starting a new project (`init --new-run` or HUD **+ New Project**) atomically archives the active workspace into `darkbox-runs/<YYYYMMDD_HHMMSS>_<label>/` while keeping `arsenal_dir` (`$EVO_ARSENAL`) intact:

```bash
python3 -m darkbox_foundry.cli -c foundry.toml init --new-run --archive-label alpha --title "Project Beta"
python3 -m darkbox_foundry.cli -c foundry.toml list-runs
python3 -m darkbox_foundry.cli -c foundry.toml switch-run <archived_run_name>
```

---

## Verification & Zero-Leak Hygiene

```bash
# 1. Syntax & full stdlib test suite (0 external Python deps)
python3 -m py_compile darkbox_foundry/*.py tests/*.py scripts/*.py
python3 -m unittest discover -s tests -v

# 2. Blank-machine installer check & browser E2E (on a trusted LAN or local loopback)
bash -n install.sh start.sh && ./install.sh --check
python3 scripts/check_demo.py "http://127.0.0.1:8080/" "$HOME/foundry-browser-proof" --live-host 127.0.0.1
```

- **Linux + Docker release verification (`v0.4.2`):** All unit, built-in MCP (`stdio` + fail-closed `HTTP 401` Bearer token), bilingual `EN | VI` + `report_language`, hotplug `+ Attach Tool / Device` + `extra_devices`, cross-platform `packs/`, Windows 11 concurrency/compat, Accounts & Roles wizard, host/Docker Command Advisor, partial `builders_ready`, `blind_user_trial`, `preview_cmd`, Dual-Docker enclave, real loopback OpenSSH (`sshd`), and HTTP tests pass with `0 skipped`; see [`docs/VERIFICATION_EVIDENCE.md`](docs/VERIFICATION_EVIDENCE.md) and [`docs/FIELD_NOTES.md`](docs/FIELD_NOTES.md).
- **Browser acceptance (`scripts/check_demo.py`):** Exercises Desktop (`1440×900`) and Mobile (`390×844`) Chromium views (Precision Foundry theme + `@keyframes` & `prefers-reduced-motion`, live `EN <-> VI` toggle, `Connect AI (MCP)` modal + `Copy MCP Config`, `Command Advisor` unbound notice + `Send Plan → Team Board`, `Action Needed` strip, `+ Attach Tool / Device` + `Refresh Capabilities`, **Accounts & Roles** wizard, **Switch Project**, `overflow=0`, `overlapPx=0`, `errors=[]`).
- **Built-in Layer 1 Release Hygiene (`darkbox_foundry/judge.py`):** Blocks Zone 2 promotion on leaked private keys, cloud/vendor tokens, staged/obfuscated profile credentials, or RFC 1918 / RFC 6598 private LAN IP addresses.

## License

[MIT](LICENSE) — built for systems engineers and solo builders who want sovereign, auditable, multi-vendor AI factories.

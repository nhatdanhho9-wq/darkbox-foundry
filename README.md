# DarkBox Foundry

**Give two or more coding assistants a shared workspace and review their changes in one dashboard.**

[![Version](https://img.shields.io/badge/version-0.3.0-38BDF8?style=flat-square)](#) [![Python >= 3.11](https://img.shields.io/badge/python-%3E%3D3.11-22C55E?style=flat-square)](#system-requirements) [![Runtime Deps: 0](https://img.shields.io/badge/runtime%20deps-0-14F195?style=flat-square)](#verification--zero-leak-hygiene) [![CLI Slots: >= 2](https://img.shields.io/badge/CLI%20slots-%3E%3D2%20%280%20for%20demo%29-A78BFA?style=flat-square)](#why-minimum--2-cli-slots) [![License: MIT](https://img.shields.io/badge/license-MIT-22C55E?style=flat-square)](LICENSE)

## Quickstart

Fresh clone (Python `>= 3.11` + Git, zero `pip` deps; no `foundry` command yet):

```bash
cd darkbox-foundry
python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080
```

Open [http://127.0.0.1:8080/](http://127.0.0.1:8080/). Optional editable install for the short `foundry` command:

```bash
python3 -m pip install -e .
foundry demo --host 127.0.0.1 --port 8080
foundry doctor
```

![DarkBox Foundry Live Web HUD — Desktop 1440×900](docs/assets/foundry-hud-desktop.png)
![DarkBox Foundry Live Web HUD — Mobile 390×844](docs/assets/foundry-hud-mobile.png)

> **BYOS Notice:** Live runs use your own CLI subscriptions; you remain responsible for each vendor's Terms of Service and rate limits.

## Isolation Modes, Code Audit & Verified v0.3.0 Proof

DarkBox Foundry splits **Zone 1 (Build Sandbox)** from **Zone 2 (Host Verification & Judge Council)** with explicit boundaries (not air-gapped "zero-trust" marketing; full threat matrix in [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md)):

- **Docker Zone 1 (`adapters.py`, `sandbox.py`):** Non-root UID `10001` (or caller non-root UID:GID on Linux), `--cap-drop=ALL --security-opt=no-new-privileges`, refuses host `$HOME` and its parents (blocks `~/.ssh`, `~/.aws`, `~/.gnupg`). Default `docker_network = "none"` blocks direct container network egress (`lo` only) with `/profile:ro`, **not** indirect staging into shared writable `/workspace` or `/arsenal` mounts (Layer 1 scans both mounts for known tokens/keys/LAN IPs, but obfuscated staging remains a residual risk). Open networks (`bridge`) omit `/profile` (`FOUNDRY_OAUTH_MOUNT=denied`) unless `allow_oauth_egress = true` is explicitly set (enabling both direct network egress and shared-mount staging).
- **Local Subprocess (`backend = "local"`):** Isolates `HOME`/`CODEX_HOME` only — shares the host filesystem and host network.
- **Zone 2 Host Gate (`judge.py`):** Layer 1 scans `/workspace` + `/arsenal` for secrets/private LAN IPs and runs `verify_cmd` recording `exit_code` and redacted `stdout`/`stderr` (unconfigured verify caps at `50/100` and never passes alone). Layer 2 runs Judges on the host (`cwd = ops_room_dir`, `read_only = True`: `codex -s read-only`, `claude`/`grok --permission-mode plan`, `agy --mode plan`; `opencode` lacks a native read-only flag). Loop auto-stops on `HYBRID_JUDGE_PASSED`, `STAGNATION_AUTO_STOP`, or `PAUSED_BY_OPERATOR`.

| Verification Check (full raw logs in [`docs/VERIFICATION_EVIDENCE.md`](docs/VERIFICATION_EVIDENCE.md)) | Observed Result |
|---|---|
| Stdlib unit & integration suite (`python3 -m unittest discover -s tests -v`) | **`70/70` tests OK (`rc=0`, `0` skipped, `0` external runtime deps)** |
| Real Docker Zone 1 (`2x agy` live CLIs) + Host Zone 2 `Judge-AGY` | `uid=10001`, `CapEff=0`, `/profile:ro`; Layer 1 `unittest` `exit_code=0` (3/3); Zone 2 `94/100` -> `HYBRID_JUDGE_PASSED(95.8,round=1)` |
| Real Docker Dual-Zone Stagnation & Pause Auto-Stop (`test_docker_dual_zone.py`) | `STAGNATION_AUTO_STOP(2_empty_rounds,round=2)` (stopped at R2 of 4) & `PAUSED_BY_OPERATOR(round=1)` |
| External-client LAN `:8080` Chromium DOM (`scripts/check_demo.py`, `1440×900` & `390×844`) | `HTTP 200/200`, `overflow=0`, `clipped=[]`, `errors=[]`, Desktop & Mobile `2/2 online`, expanded 8-message scroll `overlapPx=0`, Pause/Resume/+New/Send&Run/Switch all `200 ok=true` |
| Secret & Private-IP Hygiene (`scan_secret_hygiene(check_private_ips=True)`) | `{"clean": true, "hits": []}` across repo + `/arsenal` staged-leak test blocked |

## System Requirements

| Tier | CLI Slots | OS | Runtime | CPU / RAM / Disk | Isolation |
|---|---|---|---|---|---|
| **Demo (`demo`)** | **0** | Linux, macOS, Win11/WSL2 | Python `>=3.11`, Git | 2c / 2 GiB / 200 MB | Disposable temp workspace |
| **Local (`local`)** | **`>= 2`** | Linux, macOS, Win11/WSL2 | Python `>=3.11`, Git, CLIs | 4c / 8 GiB / 10 GiB | Isolated `HOME`; shares host FS & network |
| **Docker (Rec.)** | **`>= 2`** (2–4) | Linux, macOS, WSL2 | Python `>=3.11`, Git, Docker `>=24` | 4–8c / 16 GiB / 30 GiB | Non-root `--cap-drop=ALL`, default `--network none` |
| **KVM Fleet** | **4–6** | Linux KVM guest VM | Python `>=3.11`, Docker, GPU/ADB | 16–32c / 24–32 GiB / 100+ GiB | Full kernel + L3 firewall |

Optional add-ons: NVIDIA Container Toolkit (`packs/gpu-ml.toml`, `--gpus all`), host `adb`/USB (`packs/mobile-adb.toml`).

## Architecture (Dual-Zone Sandbox + Pluggable Environments)

```mermaid
flowchart LR
  subgraph Z1["Zone 1: Build Sandbox (Docker / Local / KVM)"]
    B1["Peer Slot 1..N"] <--> BOARD["BOARD.md + Git + darkbox-runs/"]
    ENV["[environment] + [[tools]] -> CAPABILITY_MAP.md"] --> B1
    B1 <--> ARS["Shared Arsenal (arsenal_dir -> $EVO_ARSENAL)"]
  end
  subgraph Z2["Zone 2: Host Verification & Council"]
    L1["Layer 1: Hygiene (/workspace+/arsenal) + verify_cmd"] --> L2["Layer 2: Host Read-Only Council"] --> HUD["Live Web HUD (:8080 / --serve)"]
  end
  BOARD -. "Code, CAPABILITY_MAP.md, screenshots" .-> L1
  L2 -. "[HOST GATE VERDICT]" .-> BOARD
```

> **Shared Arsenal (`$EVO_ARSENAL`):** Persistent local tools directory configured via `arsenal_dir` (default `./evo-arsenal`, mounted at `/arsenal` in Docker), holding `bin/` (`PATH`), `lib/` (`PYTHONPATH`), and `skills/` across project switches.

## 1-Prompt AI Install (Hand to Antigravity, Claude Code, Codex, or Grok)

Clone this repository and paste this prompt into your AI assistant (full guide: [`AI_BOOTSTRAP_PLAYBOOK.md`](AI_BOOTSTRAP_PLAYBOOK.md)):

```text
Open this repository (darkbox-foundry) and read AI_BOOTSTRAP_PLAYBOOK.md from start to finish.
1. Run `python3 -m darkbox_foundry.cli doctor` to audit my Python version, Git, Docker daemon/image, existing $HOME OAuth login sessions, and whether I have >= 2 CLI slots ready.
2. If I have < 2 authenticated CLI slots, explain my exact options (`2x agy`, `agy + codex`, `claude + codex`, or `codex + grok`) and start `python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080` so I can preview the Live Web HUD immediately.
3. Generate `foundry.toml` via `python3 -m darkbox_foundry.cli doctor --write-config foundry.toml`, help me attach an environment pack from `packs/` (`web-fullstack.toml`, `rust-web3.toml`, `gpu-ml.toml`, or `mobile-adb.toml`) plus any custom `[[tools]]` I need, build `Dockerfile.sandbox` with `--build-arg INSTALL_CLIS="codex claude"` if Docker is available, run `init` + `sync-skills`, and verify the full test suite before reporting exact observed output.
```

## Why Minimum `>= 2` CLI Slots?

Running a single AI CLI inside an orchestrator defeats peer collaboration and independent adversarial review. Configure **`>= 2` CLI slots** (`claude + codex`, `agy + codex`, `codex + grok`, or `2x agy` in separate `profile_dir`s) for production Dual-Zone runs, or run `python3 -m darkbox_foundry.cli demo` (`foundry demo` after editable install) with **0** credentials for instant HUD preview.

## Full Production Setup (Dual-Zone Multi-Vendor)

Docker starts offline. Cloud CLIs need a network and a working login in each dedicated profile. For a trusted project with approved access, add `--docker-network bridge --allow-oauth-egress` to the run command below. These options let builders read their profiles and send network requests. Review all configured mounts and use dedicated accounts. The [security model](docs/SECURITY_MODEL.md) describes the limits. Check the [test results](docs/VERIFICATION_EVIDENCE.md) for the difference between the offline Docker test and live vendor coverage.

```bash
# 1. (Optional) Install the short `foundry` CLI command in editable mode (0 external runtime deps)
python3 -m pip install -e .

# 2. Audit installed CLIs, $HOME OAuth sessions, >= 2 slot readiness, & Docker sandbox image
python3 -m darkbox_foundry.cli doctor --write-config foundry.toml

# 3. (Recommended for Docker Zone 1) Build the hardened sandbox image with real vendor CLIs in $PATH
#    Select any subset: codex, claude, opencode, all, none
docker build -f Dockerfile.sandbox \
  --build-arg INSTALL_CLIS="codex claude" \
  -t darkbox-foundry-sandbox:latest .

# 4. Initialize Archive-First workspace & Shared Arsenal, and sync universal rules/skills
python3 -m darkbox_foundry.cli -c foundry.toml init --title "My First Dual-Zone Run"
python3 -m darkbox_foundry.cli -c foundry.toml sync-skills

# 5. Run the autonomous Dual-Zone loop + Live Web HUD in ONE single terminal!
python3 -m darkbox_foundry.cli -c foundry.toml run \
  --serve 8787 \
  --verify-cmd "python3 -m unittest discover -v"
```

You can also run capabilities discovery, the standalone HUD, or the Judge Council on demand:

```bash
# Probe declared [[tools]], local toolchains & Shared Arsenal ($EVO_ARSENAL) into /workspace/CAPABILITY_MAP.md
python3 -m darkbox_foundry.cli -c foundry.toml capabilities --pack packs/web-fullstack.toml

# Standalone Live Web HUD (http://127.0.0.1:8787)
python3 -m darkbox_foundry.cli -c foundry.toml serve --host 127.0.0.1 --port 8787

# Standalone Zone 2 Hybrid Judge (Layer 1 deterministic + Layer 2 Multi-Vendor Council)
python3 -m darkbox_foundry.cli -c foundry.toml judge --mode council --verify-cmd "python3 -m unittest"
```

> **Minimum `>= 2` CLI Slots Enforcement:** `run` validates `>= 2` builder slots before launching (`MIN_CLI_SLOTS_REQUIRED`, exit code `2` if `< 2`; pass `--allow-single-slot` only for intentional single-agent debugging, or use `demo` for zero-AI preview).

> **Existing `$HOME` OAuth Logins:** `doctor` checks real vendor OAuth paths in `$HOME` (`~/.codex/auth.json`, `~/.claude/.credentials.json` / `~/.claude.json`, `~/.grok/`, `~/.gemini/antigravity-cli`, `~/.local/share/opencode/auth.json`) in addition to `~/.darkbox-profiles/`. In `local` mode, generated configs reuse your live `$HOME` login automatically; for `docker` mode, run `python3 -m darkbox_foundry.cli doctor --seed-profiles` to copy **only** vendor OAuth dirs into isolated `~/.darkbox-profiles/` (never `~/.ssh`, `~/.aws`, or `~/.gnupg`).

---

## 3-Layer Pluggable Environments, Custom Tools & Starter Packs (`packs/`)

Attach domain hardware, services, mounts, custom skills, and diagnostic probes cleanly in `foundry.toml`:

```toml
[environment]
gpu = false                                       # true injects `--gpus all` in Docker Zone 1 mode
extra_mounts = ["./fixtures:/fixtures:ro"]        # read-only or cache mounts (`~` and relative paths expanded)
extra_ports = ["3000:3000", "8080:8080"]
extra_hosts = ["host.docker.internal:host-gateway"]
extra_env = { NODE_ENV = "development", PYTHONUNBUFFERED = "1" }
extra_skill_dirs = ["./custom-skills"]            # auto-synced across every vendor CLI by `sync-skills`

[[tools]]
name = "playwright-browser"
kind = "browser"
endpoint = ""
check_cmd = "playwright --version"
description = "Headless Chromium/Playwright runner for real-DOM checks and desktop/mobile screenshots."
```

Before each run (and in `/api/live`), DarkBox Foundry probes declared `[[tools]]` (`ONLINE` / `OFFLINE`), discovers available toolchains and Shared Arsenal (`$EVO_ARSENAL`) artifacts, writes **`/workspace/CAPABILITY_MAP.md`**, injects a concise capability summary into Zone 1 agent prompts and Zone 2 Judge context, and displays live tool status inside the **Capabilities & Tools** panel of the Live Web HUD.

### Shipped Environment Packs (`packs/`)

Attach any starter pack on the CLI (`--pack packs/web-fullstack.toml` on `init`, `sync-skills`, `capabilities`, `run`, or `serve`), list `packs = ["packs/web-fullstack.toml"]` under `[foundry]` in `foundry.toml`, or copy its `[environment]` and `[[tools]]` blocks directly:

| Pack File | Target Stack | Key Environment Settings | Declared `[[tools]]` Probes |
|---|---|---|---|
| [`packs/web-fullstack.toml`](packs/web-fullstack.toml) | Node.js / TypeScript / Python Web + E2E | Ports `3000`, `5173`, `8080`; `NODE_ENV=development` | `node-runtime`, `playwright-browser`, `local-dev-server`, `postgres-local` |
| [`packs/rust-web3.toml`](packs/rust-web3.toml) | Rust, Anchor, Solana / EVM Smart Contracts | Cargo cache mount; RPC ports `8899`, `8545`; `RUST_BACKTRACE=1` | `rust-toolchain`, `cargo-clippy`, `anchor-cli`, `local-rpc-validator` |
| [`packs/gpu-ml.toml`](packs/gpu-ml.toml) | PyTorch CUDA, Local Inference & Media | `gpu = true` (`--gpus all`), HuggingFace cache mount, ports `8000/8100/8888` | `nvidia-gpu`, `pytorch-cuda`, `local-inference-api`, `ffmpeg-media` |
| [`packs/mobile-adb.toml`](packs/mobile-adb.toml) | Android ADB, Flutter & React Native | `/dev/bus/usb` mount, `ADB_SERVER_SOCKET=tcp:host.docker.internal:5037`, ports `5037/8081` | `adb-bridge`, `adb-connected-device`, `flutter-sdk`, `metro-bundler` |

---

## Universal Rule & Skill Sync (`sync-skills`)

Local profiles use symlinks when supported; Docker profiles receive real file copies so rules and skills resolve cleanly inside mounted container profiles. Conflicting originals are preserved beside their replacements as hidden `.foundry-backup` files or directories (listed under `backups` in the sync report).

Author **one** `AGENTS.md` and **one** `skills/<name>/SKILL.md` library (plus any `[environment].extra_skill_dirs` and Shared Arsenal `$EVO_ARSENAL/skills/`) — DarkBox Foundry syncs them into every vendor CLI's native discovery path automatically:

| Vendor Adapter | Synced Rules Path | Synced Skills Directory |
|---|---|---|
| `codex` | `<profile>/AGENTS.md` | `<profile>/skills/<name>` |
| `claude` | `<profile>/.claude/CLAUDE.md` | `<profile>/.claude/skills/<name>` |
| `grok` | `<profile>/.grok/AGENTS.md` & `<profile>/.grok/GROK.md` | `<profile>/.grok/skills/<name>` |
| `agy` | `<profile>/.gemini/GEMINI.md` | `<profile>/.gemini/config/skills/<name>` |
| `opencode` | `<profile>/.config/opencode/AGENTS.md` | `<profile>/.config/opencode/skills/<name>` |

---

## Archive-First Guarantee (Zero `rm -rf`)

Starting a new project never deletes prior work — DarkBox Foundry atomically moves the active workspace into `darkbox-runs/<YYYYMMDD_HHMMSS>_<label>/` while keeping the Shared Arsenal (`arsenal_dir` / `$EVO_ARSENAL`) intact across all runs:

```bash
# Archive current workspace safely and start a fresh project
python3 -m darkbox_foundry.cli -c foundry.toml init --new-run --archive-label project_alpha --title "Project Beta"

# List archived runs & Shared Arsenal contents, or switch back in <0.1s
python3 -m darkbox_foundry.cli -c foundry.toml list-runs
python3 -m darkbox_foundry.cli -c foundry.toml switch-run <archived_run_name>
```

All three workflows (**`+ New Project`**, **`Switch Project`**, and **`Send & Run`**) are also available 1-click inside the responsive Desktop & Mobile Live Web HUD.

---

## Browser verification

Use a disposable demo on a trusted network. The dashboard has no login. The optional browser test needs Playwright and Chromium on the test client. Set `DEMO_URL` to the server’s reachable LAN URL and run the command below from that client. For a local check, use `http://127.0.0.1:8080/`.

```bash
python3 scripts/check_demo.py "$DEMO_URL" "$HOME/foundry-browser-proof"
```

Chromium opens a file, expands the board, pauses and resumes the demo, creates a project, types an instruction, clicks **Send & Run**, checks the resulting board text and restores **Pulse Monitor**. It leaves the test projects in the disposable archive. The output directory contains traces, HTTP bodies and screenshots for both screen sizes. Keep it private because it includes live URLs and paths.

See [the orchestrator](darkbox_foundry/sandbox.py), [the judge](darkbox_foundry/judge.py) and [the command builder](darkbox_foundry/adapters.py). Each saved verdict includes verification status, exit code and up to 16,384 characters from each output stream. Review these logs before sharing them. An omitted command earns no verification points. A clean scan alone cannot pass a run without judges. A fast review by one member of a larger Council is provisional.

## Verification & Zero-Leak Hygiene

Every change is verifiable locally with zero external Python packages:

```bash
# 1. Syntax check all modules and tests
python3 -m py_compile darkbox_foundry/*.py tests/*.py

# 2. Run full unit & HTTP/integration test suite (stdlib unittest only)
python3 -m unittest discover -s tests -v

# 3. Inspect local machine readiness (JSON diagnostics)
python3 -m darkbox_foundry.cli doctor
```

**Built-in Layer 1 Release Hygiene (`darkbox_foundry/judge.py`):** Automatically blocks Zone 2 promotion if any workspace file contains leaked PEM private keys, GitHub/OpenAI/Anthropic/AWS/Google/Slack tokens, or private RFC 1918 / RFC 6598 LAN IP addresses.

---

## License

[MIT](LICENSE) — built for systems engineers and solo builders who want sovereign, auditable, multi-vendor AI factories.

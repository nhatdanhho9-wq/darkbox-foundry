# DarkBox Foundry

**Give two or more coding assistants a shared workspace and review their changes in one dashboard.**

[![Version](https://img.shields.io/badge/version-0.3.0-38BDF8?style=flat-square)](#)
[![Python >= 3.11](https://img.shields.io/badge/python-%3E%3D3.11-22C55E?style=flat-square)](#system-requirements)
[![Runtime Dependencies: 0](https://img.shields.io/badge/runtime%20deps-0-14F195?style=flat-square)](#verification--zero-leak-hygiene)
[![Minimum CLI Slots: >= 2](https://img.shields.io/badge/CLI%20slots-%3E%3D2%20%280%20for%20demo%29-A78BFA?style=flat-square)](#why-minimum--2-cli-slots)
[![License: MIT](https://img.shields.io/badge/license-MIT-22C55E?style=flat-square)](LICENSE)

Foundry runs your coding tools side by side. You can follow the conversation, give instructions and see what the tests and independent reviewers found.

## Quickstart

From a fresh clone, use Python 3.11 or newer and Git. No `pip install` and no `foundry` command yet.

```bash
cd darkbox-foundry
python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080
```

Open [the live dashboard](http://127.0.0.1:8080/). Press Ctrl+C to stop. Install the short command only when you want it:

```bash
python3 -m pip install -e .
foundry demo --host 127.0.0.1 --port 8080
foundry doctor
```

`foundry doctor` is only valid after that install. A fresh clone uses `python3 -m darkbox_foundry.cli doctor`.

![DarkBox Foundry Live Web HUD — Desktop 1440×900](docs/assets/foundry-hud-desktop.png)

![DarkBox Foundry Live Web HUD — Mobile 390×844](docs/assets/foundry-hud-mobile.png)

---

For live runs, bring your own subscriptions (BYOS). You remain responsible for each vendor’s Terms of Service and rate limits.

## 1-Prompt AI Install (Hand to Antigravity, Claude Code, Codex, or Grok)

Clone this repository and paste this prompt directly into your AI assistant:

```text
Open this repository (darkbox-foundry) and read AI_BOOTSTRAP_PLAYBOOK.md from start to finish.
1. Run `python3 -m darkbox_foundry.cli doctor` to audit my Python version, Git, Docker daemon/image, existing $HOME OAuth login sessions, and whether I have >= 2 CLI slots ready.
2. If I have < 2 authenticated CLI slots, explain my exact options (`2x agy`, `agy + codex`, `claude + codex`, or `codex + grok`) and start `python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080` so I can preview the Live Web HUD immediately.
3. Generate `foundry.toml` via `python3 -m darkbox_foundry.cli doctor --write-config foundry.toml`, help me attach an environment pack from `packs/` (`web-fullstack.toml`, `rust-web3.toml`, `gpu-ml.toml`, or `mobile-adb.toml`) plus any custom `[[tools]]` I need, build `Dockerfile.sandbox` with `--build-arg INSTALL_CLIS="codex claude"` if Docker is available, run `init` + `sync-skills`, and verify the full test suite before reporting exact observed output.
```

Full step-by-step operator and AI setup instructions live in [`AI_BOOTSTRAP_PLAYBOOK.md`](AI_BOOTSTRAP_PLAYBOOK.md).

---

## Why Minimum `>= 2` CLI Slots?

Running a single AI CLI inside a multi-agent orchestrator defeats peer collaboration and independent adversarial review — one model cannot reliably catch its own blind spots or break single-vendor tunnel vision.

- **Production Dual-Zone Runs:** Configure **`>= 2` CLI slots** — either mixed vendors (`claude + codex`, `agy + codex`, `codex + grok`, `claude + grok`) or two isolated OAuth profiles of one CLI (`2x agy` in separate `profile_dir`s). `python3 -m darkbox_foundry.cli doctor` checks slot readiness, detects existing `$HOME` OAuth sessions (so already-logged-in users do not hit false `"Not logged in"` errors), and generates valid multi-slot starter configs.
- **Zero-AI Instant Preview:** Run `python3 -m darkbox_foundry.cli demo` (or `foundry demo` after editable install) with **0 AI credentials** to explore the Live Web HUD, `BOARD.md`, `CAPABILITY_MAP.md`, sample code, illustrative 3-vendor Council verdicts, `+ New Project`, `Switch Project`, and `Send & Run`.

---

## System Requirements

Use these estimates for planning. Builds and local models may require more memory or disk space.

| Tier | CLI Slots | OS | Python & Runtime | CPU | RAM | Free Disk | Isolation Boundary |
|---|---|---|---|---|---|---|---|
| **Demo / UI Preview** (`demo`) | **0** (no logins) | Linux, macOS, Windows 11 / WSL2 | Python `>= 3.11`, Git (`0` pip deps) | 2 cores | 2 GiB | 200 MB | Disposable temp workspace |
| **Local Mode (Minimum)** (`backend = "local"`) | **`>= 2` CLI slots** | Linux, macOS, Windows 11 / WSL2 | Python `>= 3.11`, Git, vendor CLIs | 4 cores | 8 GiB | 10 GiB | Isolated `HOME`/`CODEX_HOME` profiles; shares host FS & network |
| **Docker Zone 1 (Recommended)** (`backend = "docker"`) | **`>= 2` CLI slots** (2–4 ideal) | Linux (Ubuntu 22.04+/Debian 12+), macOS (Docker Desktop), Windows 11 WSL2 | Python `>= 3.11`, Git, Docker Engine `>= 24` | 4–8 cores | 16 GiB | 30 GiB | Unprivileged container (`--cap-drop=ALL`, `--security-opt=no-new-privileges`, default `--network none`); never mounts `~/.ssh` or `~/.aws` |
| **KVM / Dedicated VM (Heavy Fleet)** | **4–6 multi-vendor slots** | Linux KVM host + isolated Linux guest VM | Python `>= 3.11`, Docker, optional NVIDIA Container Toolkit / USB ADB | 16–32 vCPU | 24–32 GiB | 100+ GiB NVMe | Full kernel + L3 firewall isolation; parallel Rust/Node/Playwright builds |

**Optional Hardware Add-Ons:**
- **GPU Passthrough (`packs/gpu-ml.toml`):** NVIDIA GPU + host NVIDIA drivers + NVIDIA Container Toolkit (`[environment] gpu = true` injects `--gpus all` in Docker mode).
- **Android / Mobile Testing (`packs/mobile-adb.toml`):** Host `adb` server (`host.docker.internal:5037`) or `/dev/bus/usb` passthrough.

---

## Architecture (Dual-Zone Sandbox + Pluggable Environments)

```mermaid
flowchart LR
    subgraph Z1["Zone 1: Build Sandbox (Docker / Local / KVM — Zero Prod Secrets)"]
        B1["Peer Slot 1 (e.g. Codex / Claude)"]
        B2["Peer Slot 2..N (e.g. Grok / AGY)"]
        ENV["Pluggable Environment & Packs ([environment] + [[tools]] -> CAPABILITY_MAP.md)"]
        BOARD["Shared BOARD.md + Git Snapshots + Archive-First darkbox-runs/"]
        ARS["Shared Arsenal (arsenal_dir -> $EVO_ARSENAL: bin, lib, skills)"]
        B1 <--> BOARD
        B2 <--> BOARD
        ENV --> B1
        ENV --> B2
        B1 <--> ARS
        B2 <--> ARS
    end

    subgraph Z2["Zone 2: Host verification and Council review"]
        L1["Layer 1: Deterministic Gate (0 tokens: verify_cmd + secret & LAN-IP scan)"]
        L2["Layer 2: Multi-Vendor AI Judge Council (Code Diff + Vision -i + Red-Team)"]
        HUD["Built-in Live Web HUD (serve / run --serve / demo)"]
        L1 --> L2
        L2 --> HUD
    end

    BOARD -. "Source files, CAPABILITY_MAP.md and screenshots" .-> L1
    L2 -. "[HOST GATE VERDICT] blockers injected" .-> BOARD
```

> **What is the Shared Arsenal (`$EVO_ARSENAL`)?** Every workspace shares a persistent local tools directory configured via `arsenal_dir` in `foundry.toml` (default `./evo-arsenal`, mounted at `/arsenal` in Docker and exported to agents as `$EVO_ARSENAL` for backwards compatibility). It holds `bin/` (prepended to `PATH`), `lib/` (prepended to `PYTHONPATH`), and `skills/` so compiled helpers and reusable skills survive across project switches.

### Isolation Modes & Honest Threat Model

DarkBox Foundry separates Zone 1 build execution from Zone 2 verification, and explicitly scopes each isolation boundary rather than claiming air-gapped sandboxing when outbound network access and mounted OAuth credentials coexist:

| Mode | Config / Flag | What Is Isolated | Known Trade-Offs & Recommended Use |
|---|---|---|---|
| **Docker Zone 1 (Recommended)** | `backend = "docker"` + `Dockerfile.sandbox` | Non-root container (`10001` default, or caller's non-root UID/GID on Linux) with `--cap-drop=ALL` and `--security-opt=no-new-privileges` (`darkbox_foundry/adapters.py`); mounts **only** `/workspace`, `/arsenal`, and declared `[environment]` items — **never** host `~/.ssh`, `~/.aws`, `~/.gnupg`, or Zone 2 `ops_room_dir` | Default `docker_network = "none"` (no egress). `/profile` is mounted read-only only on that closed network, or when `allow_oauth_egress = true` on an open network. An open network without that flag does not mount `/profile`. Setting the flag restores token egress: a prompt can read `/profile` and send it out. |
| **Local Subprocess** | `backend = "local"` | Separate `HOME` / `CODEX_HOME` profile directories and separate Zone 2 `ops_room_dir` | **Not a filesystem or network sandbox** — builders share the host filesystem and host network. Use only on trusted repos or inside an already-isolated VM. |
| **KVM / Dedicated VM** | Isolated VM + host-side Zone 2 | Full kernel, rootfs, and L3 firewall isolation + optional GPU/ADB passthrough | High-parallelism 4–6 agent factories and untrusted builds with strict egress firewall rules. |

**How Zone 1 & Zone 2 Enforcement Works in Code:**
- **Zone 1 (`darkbox_foundry/adapters.py`, `darkbox_foundry/sandbox.py`):** `build_command_and_env()` wraps Docker execution ONLY when `backend == "docker"` and `read_only == False` (`use_docker`), applying `--rm --init --cap-drop=ALL --security-opt=no-new-privileges --network <docker_network>`. `run_foundry_loop()` orchestrates parallel builders, merges `inbox/` into `BOARD.md`, commits per round, and invokes `run_hybrid_judge()` outside the builder loop.
- **Zone 2 (`darkbox_foundry/judge.py`):** `run_layer1_checks()` scans for leaked secrets/private LAN IPs and runs `verify_cmd`, capturing real `exit_code`, `stdout`, and `stderr` (never granting 100/100 without a passing `verify_cmd`). `run_hybrid_judge()` executes Judges on the host with `cwd=ops_room_dir` (outside `workspace_dir`) and `read_only=True`, passing vendor read-only CLI flags (`codex -s read-only`, `claude --permission-mode plan`, `grok --permission-mode plan`, `agy --mode plan`). Note: host-side read-only mode relies on CLI permission enforcement and separate working directories rather than kernel sandboxing. See [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md) for the full threat matrix and code cross-reference.

---

## Foundry 0.3.0 Release Verification

| Check | Observed Result |
|---|---|
| Python 3.12 stdlib suite | All unit, CLI, security, and HTTP integration tests passed (`0` external runtime deps) |
| Wheel install | `foundry --version` returned `darkbox-foundry 0.3.0` |
| Docker Zone 1 sandbox | Non-root UID `10001` with `codex` and `claude` verified on `$PATH` inside `--cap-drop=ALL` container |
| Docker bind mounts on Linux | Two offline Python processes ran as custom builders. Each saw its own profile and wrote to the shared workspace. The host ran the resulting tests and separate review processes. |
| Chromium desktop & mobile | The board left 96 px below the last message at `1440×900` and 72 px at `390×844`. Both views had zero horizontal overflow. The “more messages” control stayed fully inside each viewport. |
| Live demo HUD (`:8080`) | Project creation, note/Send & Run, file preview, pause/resume, and archive restore verified in Chromium and across network namespaces |

*Note: `foundry demo` displays illustrative Council scores and runs zero paid AI calls. Full verbatim test stdout (`65` tests), HTTP headers/bodies, LAN real-DOM click logs, real Docker 2-slot Dual-Zone execution proof, and auditable `adapters.py`/`sandbox.py`/`judge.py` source excerpts are published in [`docs/VERIFICATION_EVIDENCE.md`](docs/VERIFICATION_EVIDENCE.md).*

---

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

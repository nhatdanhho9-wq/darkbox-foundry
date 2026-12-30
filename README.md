# DarkBox Foundry

**Give two or more coding assistants a shared workspace and review their changes in one dashboard.**

[![Version](https://img.shields.io/badge/version-0.3.0-38BDF8?style=flat-square)](#)
[![Python >= 3.11](https://img.shields.io/badge/python-%3E%3D3.11-22C55E?style=flat-square)](#system-requirements)
[![Runtime Dependencies: 0](https://img.shields.io/badge/runtime%20deps-0-14F195?style=flat-square)](#verification--zero-leak-hygiene)
[![Minimum CLI Slots: >= 2](https://img.shields.io/badge/CLI%20slots-%3E%3D2%20%280%20for%20demo%29-A78BFA?style=flat-square)](#why-minimum--2-cli-slots)
[![License: MIT](https://img.shields.io/badge/license-MIT-22C55E?style=flat-square)](LICENSE)

Foundry runs your coding tools side by side. You can follow the conversation, give instructions and see what the tests and independent reviewers found.

## Quickstart

Clone this repository with Git. From the directory containing your clone, run these two commands with Python 3.11 or newer. The demo needs no AI accounts or Python packages.

```bash
cd darkbox-foundry
python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080
```

Open [the live dashboard](http://127.0.0.1:8080/) to explore a disposable project. Try **Send & Run** for a simulated review. Press Ctrl+C in the terminal to stop the demo.

Use `python3 -m darkbox_foundry.cli` from the checkout. To enable the shorter `foundry demo` and `foundry doctor` commands, run `python3 -m pip install -e .` in a virtual environment.

![DarkBox Foundry Live Web HUD — Desktop 1440×900](docs/assets/foundry-hud-desktop.png)

*Live Web HUD on desktop (`1440×900`) — also responsive on mobile ([view `390×844` screenshot](docs/assets/foundry-hud-mobile.png)) with zero horizontal clipping.*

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
| **Docker Zone 1 (Recommended)** (`backend = "docker"`) | **`>= 2` CLI slots** (2–4 ideal) | Linux (Ubuntu 22.04+/Debian 12+), macOS (Docker Desktop), Windows 11 WSL2 | Python `>= 3.11`, Git, Docker Engine `>= 24` | 4–8 cores | 16 GiB | 30 GiB | Unprivileged container (`--cap-drop=ALL`, `--security-opt=no-new-privileges`, optional `--network none`); never mounts `~/.ssh` or `~/.aws` |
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

    subgraph Z2["Zone 2: Clean Judge & Release Enclave (Read-Only into Zone 1)"]
        L1["Layer 1: Deterministic Gate (0 tokens: verify_cmd + secret & LAN-IP scan)"]
        L2["Layer 2: Multi-Vendor AI Judge Council (Code Diff + Vision -i + Red-Team)"]
        HUD["Built-in Live Web HUD (serve / run --serve / demo)"]
        L1 --> L2
        L2 --> HUD
    end

    BOARD -. "Read-only code, CAPABILITY_MAP.md & screenshots" .-> L1
    L2 -. "[HOST GATE VERDICT] blockers injected" .-> BOARD
```

> **What is the Shared Arsenal (`$EVO_ARSENAL`)?** Every workspace shares a persistent local tools directory configured via `arsenal_dir` in `foundry.toml` (default `./evo-arsenal`, mounted at `/arsenal` in Docker and exported to agents as `$EVO_ARSENAL` for backwards compatibility). It holds `bin/` (prepended to `PATH`), `lib/` (prepended to `PYTHONPATH`), and `skills/` so compiled helpers and reusable skills survive across project switches.

### Isolation Modes (Honest Security Boundaries)

| Mode | Config / Flag | What Is Isolated | Recommended For |
|---|---|---|---|
| **Docker Zone 1 (Recommended)** | `backend = "docker"` + `Dockerfile.sandbox` | Non-root container (image default UID `10001`, matching the caller’s non-root UID and GID on Linux) (`--cap-drop=ALL`, `--security-opt=no-new-privileges`, optional `docker_network = "none"`); mounts **only** `/workspace`, `/arsenal`, explicit OAuth profile dir, and declared `[environment]` mounts — **never host `~/.ssh`, `~/.aws`, or push tokens** | Daily unattended autonomous loops with `--dangerously-skip-permissions` |
| **Local Subprocess** | `backend = "local"` | Separate `HOME` / `CODEX_HOME` profile directories; shares host filesystem & network | Fast local iteration inside trusted development repos or machines without Docker |
| **KVM / Dedicated VM** | Isolated VM + host-side Zone 2 | Full kernel, rootfs, and firewall isolation + optional GPU/ADB passthrough | High-parallelism 4–6 agent factories and untrusted builds |

---

## Real-World Proof: Why a 3-Vendor Hybrid Judge Beats Python-Only Gates

In a live production benchmark against a real Solana Anchor static analyzer (`SolGuard Studio v2.0`), our deterministic **Layer 1 Hard Gate** scored **`100/100 PASS`** (web live, API healthy, unit tests green, `17` Playwright screenshots, `0` secret leaks). Convening the **Zone 2 3-Vendor AI Judge Council** in parallel (`208.6s`) caught real defects that deterministic checks missed:

| Verification Layer / Judge | Model & Lens | Score | Verdict | Real Defects Caught (`[VERIFIED]` Live Run) |
|---|---|---:|---|---|
| **Layer 1 Hard Gate** | Deterministic Python + Secret/Hygiene Scan (`0` tokens) | **100/100** | `PASS` | Web/API HTTP 200, test suite green, `0` leaked keys/tokens |
| **Judge-AGY** (Vendor 1) | `gemini-4-neon-xhigh` · Product & Distribution | **89/100** | `PASS` | Verified self-serve adoption channels; flagged Rust/Python divergence disclosures |
| **Judge-Astra** (Vendor 2) | `gpt-6.3-astra` · Code + **Vision `-i`** (`1440x900` + `390x844`) | **78/100** | `FAIL` | Measured mobile header eating **`437/844px`** (editor pushed to `716px`), mid-identifier wrap, and swapped benchmark timings |
| **Judge-Grok** (Vendor 3) | `grok-4.7` · Adversarial Red-Team & Math | **44/100** | `FAIL` | Caught confusion-matrix sum mismatch (`42+0+0+39 = 81 != 92`) and stale intermediate totals across report drafts |
| **Weighted Hybrid Gate** | `30% Layer 1 + 70% Council Avg` (`>= 2/3` quorum) | **79.2/100** | **`FAIL`** | **Blocked defective release before publish** — after fixing the mobile header (`437px -> 119px`) and reconciling timings, every defect was independently re-verified |

### Foundry 0.3.0 Release Verification

| Check | Observed Result |
|---|---|
| Python 3.12 stdlib suite | All unit, CLI, security, and HTTP integration tests passed (`0` external runtime deps) |
| Wheel install | `foundry --version` returned `darkbox-foundry 0.3.0` |
| Docker Zone 1 sandbox | Non-root UID `10001` with `codex` and `claude` verified on `$PATH` inside `--cap-drop=ALL` container |
| Docker bind mounts on Linux | A builder running as UID `12345` wrote to the workspace, profile and shared tools directories, each owned by that user with mode `0700`. |
| Chromium desktop & mobile | The board left 56 px below the last message at `1440×900` and 32 px at `390×844`. Both views had zero horizontal overflow. |
| Live demo HUD (`:8080`) | Project creation, note/Send & Run, file preview, pause/resume, and archive restore verified in Chromium and across network namespaces |

*Note: `foundry demo` displays illustrative Council scores and runs zero paid AI calls.*

---

## Full Production Setup (Dual-Zone Multi-Vendor)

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
  --verify-cmd "python3 -m unittest"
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

# DarkBox Foundry

**Zero-Trust Dual-Zone Multi-CLI Agent Factory — Bring Your Own OAuth Subscriptions (BYOS)**

[![Version](https://img.shields.io/badge/version-0.2.0-38BDF8?style=flat-square)](#)
[![Python >= 3.11](https://img.shields.io/badge/python-%3E%3D3.11-22C55E?style=flat-square)](#60-second-quickstart)
[![Runtime Dependencies: 0](https://img.shields.io/badge/runtime%20deps-0-14F195?style=flat-square)](#)
[![License: MIT](https://img.shields.io/badge/license-MIT-22C55E?style=flat-square)](LICENSE)

Run **OpenAI Codex (`gpt-6.3-astra`)**, **xAI Grok (`grok-4.7`)**, **Anthropic Claude Code**, **Google Antigravity (`agy`)**, and **OpenCode** together inside an isolated **Zone 1 Build Sandbox** (`Docker` or `Local`) — while isolating all production credentials inside an independent **Zone 2 Multi-Vendor AI Judge & Release Enclave** with a built-in **Zero-Dependency Live Web HUD (`foundry serve`)**.

**Zero external Python dependencies. Zero API-key pay-per-token lock-in. Works with 1 to 5 flat-rate CLI subscriptions you already pay for.**

---

## Real-World Proof: Why a 3-Vendor Hybrid Judge Beats Python-Only Gates

In a live production benchmark against a real Solana Anchor static analyzer (`SolGuard Studio v2.0`), our deterministic **Layer 1 Hard Gate** scored **`100/100 PASS`** (web live, API healthy, unit tests green, `17` Playwright screenshots, `0` secret leaks). Convening the **Zone 2 3-Vendor AI Judge Council** in parallel (`208.6s`) exposed real defects that single-layer scripts completely missed:

| Verification Layer / Judge | Model & Lens | Score | Verdict | Real Defects Caught (`[VERIFIED]` Live Run) |
|---|---|---:|---|---|
| **Layer 1 Hard Gate** | Deterministic Python + Secret Scan (`0` tokens) | **100/100** | `PASS` | Web/API HTTP 200, test suite green, `0` leaked keys/tokens |
| **Judge-AGY** (Vendor 1) | `gemini-4-neon-xhigh` · Product & Distribution | **89/100** | `PASS` | Verified self-serve adoption channels; flagged Rust/Python divergence disclosures |
| **Judge-Astra** (Vendor 2) | `gpt-6.3-astra` · Code + **Vision `-i`** (`1440x900` + `390x844`) | **78/100** | `FAIL` | Measured mobile header eating **`437/844px`** (editor pushed to `716px`), mid-identifier line wrap, and swapped benchmark timings |
| **Judge-Grok** (Vendor 3) | `grok-4.7` · Adversarial Red-Team & Math | **44/100** | `FAIL` | Caught confusion-matrix sum mismatch (`42+0+0+39 = 81 != 92`) and stale intermediate totals across report drafts |
| **Weighted Hybrid Gate** | `30% Layer 1 + 70% Council Avg` (`>=2/3` quorum) | **79.2/100** | **`FAIL`** | **Blocked defective release before publish** — after fixing the mobile header (`437px -> 119px`) and reconciling timings, every defect was independently re-verified |

---

## Architecture (Zero-Trust Dual-Zone)

```mermaid
flowchart LR
    subgraph Z1["Zone 1: Build Sandbox (Docker / KVM — 0 Production Secrets)"]
        B1["Codex CLI<br/>gpt-6.3-astra"]
        B2["Claude / Grok / AGY<br/>Multi-Vendor Peers"]
        BOARD["BOARD.md + Git Commits<br/>Archive-First: darkbox-runs/"]
        ARS["Persistent Shared Arsenal<br/>$EVO_ARSENAL/{bin,lib,skills}"]
        B1 & B2 <--> BOARD
        B1 & B2 <--> ARS
    end

    subgraph Z2["Zone 2: Clean Judge & Release Enclave (Read-Only into Z1)"]
        L1["Layer 1: Deterministic Gate<br/>Verify Command + Secret Hygiene (0 tokens)"]
        L2["Layer 2: Multi-Vendor AI Judge Council<br/>Code Diff + Vision (-i) + Adversarial Red-Team"]
        HUD["Built-in Live Web HUD (`foundry serve :8787`)<br/>Board · Council Scores · Gallery · Human Inject"]
        L1 --> L2 --> HUD
    end

    BOARD -. "Read-only evidence + screenshots" .-> L1
    L2 -. "[HOST GATE VERDICT] blockers injected" .-> BOARD
```

### Isolation Modes (Honest Security Boundaries)

| Mode | Command / Config | What Is Isolated | Recommended For |
|---|---|---|---|
| **Docker Zone 1 (Recommended)** | `backend = "docker"` + `Dockerfile.sandbox` | Unprivileged container (`--cap-drop=ALL`, `--security-opt=no-new-privileges`, optional `--network none`); mounts **only** `/workspace`, `/arsenal`, and explicit OAuth profile dir — **never mounts host `~/.ssh`, `~/.aws`, or `.gitconfig`** | Daily unattended autonomous runs with `--dangerously-skip-permissions` |
| **Local Subprocess** | `backend = "local"` | Runs directly on host with isolated `HOME`/`CODEX_HOME` profile dirs; shares host filesystem & network | Quick local testing in trusted repos without Docker |
| **KVM / Dedicated VM** | External SSH bridge (advanced) | Full kernel & L3 firewall isolation (`iptables` blocking private LANs + optional GPU/Android device passthrough) | Heavy multi-agent bare-metal servers |

---

## 60-Second Quickstart

Works with **1, 2, or 5 vendor CLIs** — `foundry doctor` detects whatever you already have installed:

```bash
git clone https://github.com/<your-handle>/darkbox-foundry.git
cd darkbox-foundry

# 1. Auto-detect installed CLIs (codex/claude/grok/agy/opencode) & Docker, and generate foundry.toml
python3 -m darkbox_foundry.cli doctor --write-config foundry.toml

# 2. (Optional, recommended) Build the unprivileged Zone 1 Docker sandbox image once
docker build -f Dockerfile.sandbox -t darkbox-foundry-sandbox:latest .

# 3. Initialize Archive-First workspace & Persistent Arsenal, and sync shared rules/skills across all CLIs
python3 -m darkbox_foundry.cli -c foundry.toml init --title "My First Multi-Vendor Run"
python3 -m darkbox_foundry.cli -c foundry.toml sync-skills

# 4. Launch the 4-Block Live Web HUD in one terminal (http://127.0.0.1:8787)
python3 -m darkbox_foundry.cli -c foundry.toml serve --port 8787

# 5. Start the autonomous Dual-Zone build + Hybrid Judge loop in another terminal
python3 -m darkbox_foundry.cli -c foundry.toml run --verify-cmd "python3 -m unittest"
```

### Universal Rule & Skill Sync (`foundry sync-skills`)
Write **one** `AGENTS.md` and **one** `skills/<name>/SKILL.md` library — DarkBox Foundry maps them automatically into every vendor's native discovery path:
- **Codex:** `<profile>/AGENTS.md` + `<profile>/skills/<name>`
- **Claude Code:** `<profile>/.claude/CLAUDE.md` + `<profile>/.claude/skills/<name>`
- **Grok:** `<profile>/.grok/{AGENTS,GROK}.md` + `<profile>/.grok/skills/<name>`
- **Antigravity (`agy`):** `<profile>/.gemini/GEMINI.md` + `<profile>/.gemini/config/skills/<name>`
- **OpenCode:** `<profile>/.config/opencode/AGENTS.md` + `<profile>/.config/opencode/skills/<name>`

### Archive-First Guarantee (Zero `rm -rf`)
```bash
# Never wipes prior work — atomically archives to darkbox-runs/<timestamp>_<label>/
python3 -m darkbox_foundry.cli -c foundry.toml init --new-run --archive-label project_alpha --title "Project Beta"

# Switch back to any previous run in <0.1s (while keeping $EVO_ARSENAL intact!)
python3 -m darkbox_foundry.cli -c foundry.toml list-runs
python3 -m darkbox_foundry.cli -c foundry.toml switch-run <archived_run_name>
```

---

## Verification (Zero External Dependencies)

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — built for systems engineers and solo builders who want sovereign, auditable, multi-vendor AI factories.

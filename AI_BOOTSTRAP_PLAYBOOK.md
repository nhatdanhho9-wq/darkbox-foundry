# DarkBox Foundry v0.4.7 — AI Bootstrap Playbook

> **Audience:** Developers or operators handing this repo to an AI assistant (`agy`, `claude`, `codex`, `grok`, or `opencode`) to audit the host, configure `>= 2` CLI slots, attach custom tools/environments, and run a verified loop.
> **Zero external Python runtime deps** (`Python >= 3.11` stdlib, Apache-2.0). **BYOS:** users remain responsible for vendor CLI Terms of Service and rate limits. **Shared Arsenal:** `arsenal_dir` (default `./evo-arsenal`, mounted at `/arsenal` in Docker, exported as `$EVO_ARSENAL`) stores persistent local `bin/`, `lib/`, and `skills/`.

## Copy-Paste Handoff Prompt (Give This to Your AI)

```text
Read AI_BOOTSTRAP_PLAYBOOK.md and execute Phases 0-6 on this machine.
1. Run real commands and quote observed output at every phase.
2. Pause ONLY for interactive OAuth login (`codex/claude/grok/agy login`), Docker daemon start, or GPU/USB permissions.
3. Prefer `--backend docker` when Docker is available; fall back to `--backend local` only if Docker cannot run.
4. Confirm `py_compile`, `unittest`, `doctor`, `capabilities`, and either `demo` or a 2-slot smoke run exit 0 (`python3 -m darkbox_foundry.cli ...`, or `foundry ...` after `python3 -m venv .venv && . .venv/bin/activate && python -m pip install -e .`).
```

## Architecture Briefing & Honest Threat Model

DarkBox Foundry is a **Dual-Zone Multi-CLI Agent Factory** with explicit, audited boundaries (not overstated "zero-trust" marketing):

1. **Minimum `>= 2` CLI Slots:** Single-CLI runs defeat peer cross-auditing. `foundry run` enforces `>= 2` `[[builders]]` (`MIN_CLI_SLOTS_REQUIRED`, exit `2` unless `--allow-single-slot`), e.g. `2x agy`, `agy + codex`, `claude + codex`, or `codex + grok`. Use `python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080` (`foundry demo` after editable install) for 0-credential HUD preview on loopback (pass `--host 0.0.0.0` only on a trusted LAN).
2. **Zone 1 (Build Sandbox — `adapters.py`, `sandbox.py`):** Parallel builders edit `/workspace`, write `inbox/r<ROUND>_<agent_id>.md` (merged into `BOARD.md` + git-committed per round), and share `/arsenal` (`$EVO_ARSENAL`).
   - **Docker mode (`--backend docker`):** Runs non-root (UID `10001`, or caller's non-root UID:GID on Linux) with `--cap-drop=ALL --security-opt=no-new-privileges`; mounts only `/workspace` (`rw` in default fail-closed mode, or a per-turn scratch copy when `allow_oauth_egress = true`), `/arsenal` (`ro` by default unless `arsenal_writable = true`), and declared `[environment]` items; refuses host `$HOME` or its parents (blocking `~/.ssh`, `~/.aws`, `~/.gnupg`).
   - **Fail-closed default (`docker_network = "none"` / `--network none`, `allow_oauth_egress = false`, `arsenal_writable = false`):** Disables direct container network egress (`lo` only), **omits `/profile` completely (`FOUNDRY_OAUTH_MOUNT=denied`, `HOME=/tmp/foundry-no-oauth`)**, and mounts `/arsenal:ro` — closing the default secret-staging surface into `/workspace` and `/arsenal` at the mount boundary.
   - **Explicit OAuth opt-in (`allow_oauth_egress = true`, with `docker_network = "bridge"` for cloud CLIs):** Mounts `/profile:ro` (copied to ephemeral `/tmp/foundry-home` on networked vendor runs) while keeping `/arsenal:ro` unless `arsenal_writable = true`. Builder writes go into a per-turn scratch `/workspace` (and scratch `/arsenal` if `arsenal_writable = true`); `promote_clean_tree()` copies changed files back to the host tree only if they contain no profile-file hash and no raw, Base64/Base64URL, Hex, reversed, URL-encoded, ROT13, or compressed copy of a profile secret, and skips untouched files via baseline hashes to prevent parallel overwrite races. Host Layer 1 also scans `/workspace` and `/arsenal` (`score = 0` on any hit); custom-cipher staging and network egress under `bridge` remain residual risks requiring dedicated low-privilege sandbox accounts and an egress allowlist.
   - **`--backend local`:** NOT a filesystem or network sandbox — isolates `HOME`/`CODEX_HOME` only and shares the host filesystem and network.
3. **Zone 2 (Host Verification & Judge Council — `judge.py`, `doctor.py`):** Set `[foundry].judge_backend = "docker"` to run each reviewer with read-only workspace, Arsenal and Judge profile mounts. OpenCode is supported in that mode. Verification uses offline Docker unless both local builders and host review are selected. Host technical Judges start in the workspace with vendor read-only modes (`codex -s read-only`, `claude`/`grok --permission-mode plan`, `agy --mode plan`). **`opencode` lacks a native read-only CLI flag and is refused fail-closed on host Zone 2** (`ValueError` in `adapters.py`, `UNSAFE_ZONE2_JUDGE_ADAPTER` in `judge.py`, omitted from `[[judges]]` in `doctor.py`).
   - **Layer 1 (0 tokens):** Scans `/workspace` + `/arsenal` for PEM keys, API/GitHub/AWS/Slack/Google tokens, private RFC 1918/6598 IPs, and exact/encoded/SHA-256 profile-secret fingerprints (forcing `score = 0` on any hit); runs `--verify-cmd` capturing `status`, `exit_code`, and redacted `stdout`/`stderr` (unconfigured verify caps at `50/100` and cannot pass alone). Records `builders_ready = "<ok>/<total>"`: when `>= 1` builder succeeds and `verify_cmd` passes while a peer fails transiently, attaches `PARTIAL_BUILDER_PARTICIPATION` for Zone 2 Judges (still fail-closed at `0/100` on `0` successful builders or `rc=42` staging refusal).
   - **Layer 2 (AI Council + Blind End-User Trialist):** `[foundry].judge_timeout_sec` sets the deadline for each attempt (default 960 seconds, range 60 to 1200). Parallel Judges audit `BOARD.md`, `CAPABILITY_MAP.md`, workspace files, and up to 6 screenshots (`-i` on Codex); Judges with `focus = "blind_user_trial"` evaluate strictly as a first-time non-author user. Their working directory contains only `README.md` and screenshots (no source tree, board, or gate spoilers). `final_score = 0.30*L1 + 0.70*CouncilAvg`. Loop auto-stops on `HYBRID_JUDGE_PASSED`, `STAGNATION_AUTO_STOP`, or `PAUSED_BY_OPERATOR`.
4. **Pluggable Environments & Custom Tools (`capabilities.py`, `packs/`):** `[environment]` sets `gpu` (`--gpus all`), `extra_mounts`, `extra_ports`, `extra_hosts`, `extra_env`, `extra_skill_dirs`; `[[tools]]` probes `online`/`offline` via `check_cmd` into `/workspace/CAPABILITY_MAP.md`, agent/judge prompts, and `/api/live`.
5. **Archive-First Workspace + Shared Arsenal (`workspace.py`, `skill_sync.py`):** `--new-run` / HUD `+ New Project` atomically archives into `darkbox-runs/` (zero `rm -rf`; `<0.1s` restore via `switch-run`), keeping Shared Arsenal (`arsenal_dir` / `$EVO_ARSENAL`) intact and auto-syncing rules/skills across all 5 vendor CLIs.
6. **Repository Module Map:**

| Path | Responsibility |
|---|---|
| `darkbox_foundry/cli.py` | CLI entrypoint (`up`, `doctor`, `demo`, `init`, `sync-skills`, `capabilities`, `run`, `serve`, `judge`, `mcp`, `list-runs`, `switch-run`) |
| `darkbox_foundry/doctor.py` | `>= 2` CLI slot checks, `$HOME` & isolated profile OAuth discovery, `--seed-profiles`, Docker daemon/image checks, `foundry.toml` generator |
| `darkbox_foundry/adapters.py` | Headless command & env builder for `codex`, `claude`, `grok`, `agy`, `opencode`, `custom` (local, Docker Zone 1/2, SSH flags, and `profile_dirs` slot failover) |
| `darkbox_foundry/ssh_backend.py` | Universal remote Linux VM/VPS SSH execution backend (`backend = "ssh"`, `[ssh]` strict validation, POSIX `shlex.quote()` safety) |
| `darkbox_foundry/remote_workspace.py` | OpenSSH `tar` round-trip workspace upload/download sync (`upload_round`, `download_round`) for `backend = "ssh"` |
| `contrib/kvm-cloudinit/` | Optional headless Linux KVM + cloud-init VM bootstrap and host-side L3 `nftables`/`iptables` firewall templates (RFC 5737 placeholders only) |
| `darkbox_foundry/capabilities.py` | `[environment]` & `[[tools]]` parsing, pack merging, tool/toolchain probing, `CAPABILITY_MAP.md` & prompt summary renderer |
| `darkbox_foundry/accounts.py` | Web HUD **Accounts & Roles** connect wizard backend (5-CLI status, `$HOME` OAuth import, Codex device-auth URL/code polling, surgical TOML writer & hot-reload) |
| `darkbox_foundry/live.py` | Thread-safe Windows/POSIX atomic `ops_room_dir/live_status.json` writer (`RLock` + `PermissionError` retry) for the 4-stage live pipeline and slot/failover telemetry |
| `darkbox_foundry/preview.py` | Managed foreground `preview_cmd` process lifecycle for trusted local workspaces (stops on builds, project switches, and HUD shutdown) |
| `darkbox_foundry/advisor.py` | Read-only Realtime Command Advisor (`[advisor]`, respects `judge_backend = "host" | "docker"` over an empty scratch dir, plus demo grounded advisor) and `preview_url` discovery |
| `darkbox_foundry/sandbox.py` | Parallel round orchestrator, prompt builder, auto-sync, Hybrid Judge loop, stagnation & quorum auto-stop |
| `darkbox_foundry/judge.py` | Zone 2 Layer 1 secret/LAN-IP hygiene + partial `builders_ready` + sandboxed verify command + Layer 2 parallel AI Judge Council & `blind_user_trial` trialist |
| `darkbox_foundry/skill_sync.py` | Universal `AGENTS.md` + `SKILL.md` + `extra_skill_dirs` synchronizer across all 5 vendor discovery paths |
| `darkbox_foundry/workspace.py` | Archive-First `init_workspace`, `list_runs`, `switch_run`, `ensure_arsenal`, `merge_inbox_and_commit` |
| `darkbox_foundry/mcp_server.py` | Built-in MCP via `foundry mcp --config foundry.toml` (stdio) or `POST /mcp` (HTTP). Use `foundry mcp --print-config` for client settings. Keep tokens out of the workspace. |
| `darkbox_foundry/web.py` + `hud.py` | Zero-dependency `ThreadingHTTPServer` Live Web HUD (`/`, `/demo/pulse`, `/api/live`, `/api/accounts*`, `/api/advisor`, `/api/file`, `/api/img`, `/api/inject`, `/api/new-project`, `/api/switch-run`, `/api/toggle-pause`) |
| `darkbox_foundry/demo.py` | Zero-credential disposable demo workspace (`foundry demo`) with sample Pulse preview & `pulse.png` gallery |
| `install.sh`, `install.ps1`, `start.sh`, `start.bat` | Zero-prereq blank-machine installers (Linux/macOS/VPS + Windows `winget`) and 1-command `foundry up` launchers |
| `Dockerfile.sandbox` + `docker-compose.yml` | Hardened Zone 1 container image with `ARG INSTALL_CLIS`, `ARG INSTALL_BROWSER` (`chromium`/`chrome`), and `ARG INSTALL_TOOLCHAINS` (`rust`, `go`, `ffmpeg`, `adb`, `db`) |
| `packs/*.toml` | 5 ready-to-use environment packs (`web-fullstack`, `rust-web3`, `gpu-ml`, `mobile-adb`, `mcp-and-bridge`) |

---

## Phase 0 — Host Machine & System Requirements Audit

Verify the host meets honest baseline requirements before installing anything:

| Tier | CLI Slots | OS | CPU / RAM | Disk | Isolation Backend |
|---|---:|---|---|---|---|
| **Instant UI Preview** | `0` (`foundry demo`) | Linux / macOS / WSL2 | 2 cores / 2 GiB | 200 MB | Built-in demo sandbox |
| **Minimum Production** | `>= 2` slots | Linux / macOS / WSL2 | 4 cores / 8 GiB | 10 GiB free | `local` or `docker` |
| **Recommended Team / Docker** | `2–4` mixed vendors | Linux / macOS (Docker) | 8 cores / 16 GiB | 30 GiB free | `docker` (`Dockerfile.sandbox`) |
| **Heavy / GPU / KVM Factory** | `4–6` peers + 3 judges | Linux KVM VM (optional GPU) | 16–32 vCPU / 24–32 GiB | 100+ GiB free | Dedicated VM / Docker `--gpus all` |

**AI Action — Run Host Probe:**

```bash
python3 --version
git --version
uname -a
df -h .
docker info --format 'docker={{.ServerVersion}}' 2>&1 || echo "docker=unavailable"
for cli in codex claude grok agy opencode; do
  printf "%-10s %s\n" "$cli" "$(command -v "$cli" || echo 'MISSING')"
done
```

**Gate Criteria:**
- `python3` MUST be `>= 3.11` (required for stdlib `tomllib`).
- `git` MUST be installed (required for per-round commits and code-delta stagnation tracking).
- Record whether Docker daemon is reachable and which vendor CLIs are present.

---

## Phase 1 — Install DarkBox Foundry & Run Zero-Dependency Self-Test

DarkBox Foundry has **zero external Python dependencies**. You can run it directly via `python3 -m darkbox_foundry.cli` OR install the `foundry` console script editable into your active Python environment:

```bash
# Option A: Zero-pip execution from repo root (works offline immediately)
python3 -m darkbox_foundry.cli --version

# Option B: Editable console script install inside a venv (`foundry` on PATH; avoids PEP 668 on Ubuntu 24.04/Debian 12+)
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
foundry --version
```

**AI Action — Verify Code Compilation & Full Unit Test Suite:**

```bash
python3 -m py_compile darkbox_foundry/*.py tests/*.py
python3 -m unittest discover -s tests -v
```

**Gate Criteria:**
- Version prints `darkbox-foundry 0.4.5`.
- `py_compile` exits `0`.
- `unittest` passes all tests with `0` failures and `0` errors.

**AI Action — Instant Zero-AI Demo Smoke Test (Optional but Recommended):**

Verify the Live Web HUD end-to-end before touching any OAuth login:

```bash
python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080 >/tmp/foundry-demo.log 2>&1 &
DEMO_PID=$!
sleep 2
curl -sf http://127.0.0.1:8080/ | head -n 5
curl -sf http://127.0.0.1:8080/api/live | python3 -c 'import json,sys; d=json.load(sys.stdin); print("ok:", d["ok"], "backend:", d["backend"], "tools:", len(d["capabilities"]["tools"]), "verdict:", d["latest_verdict"]["final_score"])'
kill "$DEMO_PID" 2>/dev/null || true
```

Expected output: `ok: True backend: demo tools: 2 verdict: 95.8`.

---

## Phase 2 — Detect OAuth Sessions, Configure `>= 2` CLI Slots & Generate `foundry.toml`

Run `foundry doctor` first. Unlike naive tools that fail against empty profile directories, `foundry doctor` inspects **both** `~/.darkbox-profiles/<adapter>-main` AND standard `$HOME` OAuth locations:

| Adapter | Binary | `$HOME` OAuth Paths Inspected | Isolated Profile Target | Interactive Login Command |
|---|---|---|---|---|
| `codex` | `codex` | `~/.codex/auth.json`, `~/.codex/credentials.json`, `$CODEX_HOME/auth.json` | `~/.darkbox-profiles/codex-main` | `codex login` |
| `claude` | `claude` | `~/.claude/.credentials.json`, `~/.claude.json` | `~/.darkbox-profiles/claude-main` | `claude auth login` |
| `grok` | `grok` | `~/.grok/auth.json`, `~/.grok/credentials.json` | `~/.darkbox-profiles/grok-main` | `grok login` |
| `agy` | `agy` | `~/.gemini/antigravity-cli`, `~/.gemini/oauth_creds.json`, `~/.gemini/google_accounts.json` | `~/.darkbox-profiles/agy-main` | `agy login` |
| `opencode` | `opencode` | `~/.local/share/opencode/auth.json`, `~/.config/opencode/auth.json` | `~/.darkbox-profiles/opencode-main` | `opencode auth login` |

**AI Action — Run Doctor & Inspect Diagnostics:**

```bash
python3 -m darkbox_foundry.cli doctor
```

Inspect these JSON fields:
- `installed_vendors`: binaries found on `$PATH`
- `authenticated_vendors`: installed binaries with detected OAuth sessions (`auth_source`: `"profile"` or `"home"`)
- `detected_slots` & `dual_zone_ready`: MUST be `>= 2` (`dual_zone_ready: true`) for real production runs
- `docker_daemon_running` & `docker_image_built`: whether Zone 1 Docker image is built
- `diagnostics`: exact ordered remediation actions

**Decision Tree for the AI:**

1. **If `detected_slots >= 2` and `auth_source == "home"`:**
   - For **`--backend local`**: `foundry doctor --write-config foundry.toml --backend local` automatically points to existing `$HOME` / `~/.codex` sessions so you never hit `"Not logged in"`.
   - For **`--backend docker` (Recommended)**: run `--seed-profiles` once to copy **only** vendor OAuth dirs into `~/.darkbox-profiles/` (strictly never copying `~/.ssh`, `~/.aws`, `~/.gnupg`, or `.gitconfig`):
     ```bash
     python3 -m darkbox_foundry.cli doctor --seed-profiles --write-config foundry.toml --backend docker
     ```
2. **If only 1 vendor CLI is installed (e.g. only `codex` or only `agy`):**
   - **Preferred:** Ask the user if they want to install a second vendor CLI (`npm install -g @openai/codex` or `npm install -g @anthropic-ai/claude-code` or `npm install -g opencode-ai`) and run its login command.
   - **Same-vendor 2-slot option (e.g. `2x agy`):** `foundry doctor --write-config foundry.toml` automatically emits `Agent-<Vendor>-1` and `Agent-<Vendor>-2` with separate `profile_dir` paths (`<vendor>-main` and `<vendor>-slot-2`). Pause and ask the user to sign in once with `HOME=~/.darkbox-profiles/<vendor>-slot-2 <vendor> login` (or `CODEX_HOME=~/.darkbox-profiles/codex-slot-2 codex login` for Codex).
3. **If 0 vendor CLIs are installed:**
   - Stop and guide the user to install at least two CLI subscriptions (or keep `foundry demo` running for UI evaluation).

---

## Phase 3 — Build the Hardened Zone 1 Docker Sandbox (Recommended)

Skip this phase **only** if running with `--backend local` on a machine without Docker.

`Dockerfile.sandbox` installs Node.js 22 LTS, Python 3, `build-essential`, `git`, `ripgrep`, `jq`, and selectable vendor CLIs via `ARG INSTALL_CLIS` into `/usr/local/bin` for the non-root `foundry` user (UID `10001`). Add `--build-arg INSTALL_BROWSER=1` (or `chrome`) for headless browser QA inside Docker and `--build-arg INSTALL_TOOLCHAINS="rust go ffmpeg adb db"` for optional language/runtime toolchains.

**AI Action — Build Image Matching the User's Installed CLIs & Stack:**

```bash
# Default (installs @openai/codex + @anthropic-ai/claude-code):
docker build -f Dockerfile.sandbox -t darkbox-foundry-sandbox:latest .

# Or select CLIs + headless Chromium/Playwright + optional toolchains (rust|go|ffmpeg|adb|db|all):
docker build -f Dockerfile.sandbox \
  --build-arg INSTALL_CLIS="codex claude opencode" \
  --build-arg INSTALL_BROWSER=1 \
  --build-arg INSTALL_TOOLCHAINS="rust go ffmpeg adb db" \
  -t darkbox-foundry-sandbox:latest .

# Optional extra global npm tooling inside the sandbox:
docker build -f Dockerfile.sandbox \
  --build-arg INSTALL_CLIS="codex claude" \
  --build-arg EXTRA_NPM_PACKAGES="typescript tsx" \
  -t darkbox-foundry-sandbox:latest .
```

> **Note for standalone CLIs (`grok`, `agy`):** Standalone binaries distributed outside npm can be placed into your Shared Arsenal bin directory (`./evo-arsenal/bin/`, mounted into containers as `/arsenal/bin` at the front of `$PATH`) or added in a small downstream `Dockerfile` starting with `FROM darkbox-foundry-sandbox:latest`.

**AI Action — Verify Built Image & CLI Visibility Inside Container:**

```bash
docker run --rm darkbox-foundry-sandbox:latest sh -c 'id && command -v codex claude python3 node git'
python3 -m darkbox_foundry.cli doctor | python3 -c 'import json,sys; d=json.load(sys.stdin); print("docker_image_built:", d["docker_image_built"], "id:", d["docker_image_id"])'
```

Expected: non-root `uid=10001(foundry)`, binaries resolved in `/usr/local/bin`, and `docker_image_built: True`.

---

## Phase 4 — Attach Pluggable Environments, Custom Tools & Ready-to-Use Packs

DarkBox Foundry ships **5 ready-to-use environment packs** under `packs/`:

| Pack File | Target Workload | Key `[environment]` Settings | Declared `[[tools]]` Probed |
|---|---|---|---|
| `packs/web-fullstack.toml` | Node/TS/Python web apps + E2E | Ports `3000`, `5173`, `8080`; `NODE_ENV=development`; `host.docker.internal` | `node-runtime`, `playwright-browser`, `local-dev-server`, `postgres-local` |
| `packs/rust-web3.toml` | Rust, Cargo Clippy, Solana/Anchor | Cargo registry cache mount; ports `8899`, `8545`; `RUST_BACKTRACE=1` | `rust-toolchain`, `cargo-clippy`, `anchor-cli`, `local-rpc-validator` |
| `packs/gpu-ml.toml` | CUDA training & local LLM triage | **`gpu = true`** (`--gpus all`); HuggingFace cache mount; ports `8000`, `8100`, `8888` | `nvidia-gpu`, `pytorch-cuda`, `local-inference-api`, `ffmpeg-media` |
| `packs/mobile-adb.toml` | Android ADB, Flutter, React Native | No USB bus mount and no published `5037` port. Host probes are `adb version` and a Python `adb devices` check. Map one node with `extra_devices` only after checking permissions. | `adb-bridge`, `adb-connected-device`, `flutter-sdk`, `metro-bundler` |
| `packs/mcp-and-bridge.toml` | MCP Servers (HTTP/SSE), Host Bridge, Chrome CDP | `host.docker.internal`; `MCP_SERVER_URL`, `HOST_BRIDGE_URL`, `CHROME_CDP_URL` | `local-mcp-server`, `host-http-bridge`, `chrome-cdp-browser` |

### Way 1 — Attach a Pack Permanently in `foundry.toml`

Add `packs = [...]` inside `[foundry]`:

```toml
[foundry]
name = "my-project-foundry"
backend = "docker"
packs = ["packs/web-fullstack.toml"]
```

### Way 2 — Layer Packs Per Command via `--pack`

`--pack` is repeatable and supported across `init`, `sync-skills`, `capabilities`, `run`, and `serve`:

```bash
python3 -m darkbox_foundry.cli -c foundry.toml capabilities --pack packs/web-fullstack.toml
```

### Way 3 — Attach Your Own Custom Tools & Environment Overrides

Append or customize `[environment]` and `[[tools]]` directly in `foundry.toml` (base config values always override merged pack defaults):

```toml
[environment]
gpu = false
extra_mounts = ["./fixtures:/fixtures:ro"]
extra_ports = ["8080:8080"]
extra_hosts = ["host.docker.internal:host-gateway"]
extra_env = { APP_ENV = "sandbox", PYTHONUNBUFFERED = "1" }
extra_skill_dirs = ["./team-skills"]

[[tools]]
name = "local-api-mock"
kind = "http"
endpoint = "http://127.0.0.1:8080/health"
check_cmd = "curl -sf http://127.0.0.1:8080/health"
description = "Local staging API health probe for integration tests."

[[tools]]
name = "ruff-linter"
kind = "cli"
endpoint = ""
check_cmd = "ruff --version"
description = "Fast Python linter available to Zone 1 builders."
```

> **Security Hygiene Note:** Never hardcode secret values directly in tracked `foundry.toml` files or private LAN IPs in workspace outputs. Sensitive env keys matching `KEY|TOKEN|SECRET|PASS|PWD|AUTH|CREDENTIAL|PRIVATE` are automatically redacted (`<redacted>`) when rendering `CAPABILITY_MAP.md`.

**AI Action — Sync Universal Rules/Skills & Generate `/workspace/CAPABILITY_MAP.md`:**

```bash
python3 -m darkbox_foundry.cli -c foundry.toml init --title "Bootstrap Verification"
python3 -m darkbox_foundry.cli -c foundry.toml sync-skills
python3 -m darkbox_foundry.cli -c foundry.toml capabilities
cat workspace/CAPABILITY_MAP.md
```

Verify:
- `sync-skills` reports `ok: true` and synced rules + skills into every configured vendor profile (`AGENTS.md`, `CLAUDE.md`, `GROK.md`, `GEMINI.md`, `opencode/AGENTS.md` + vendor `skills/`).
- `workspace/CAPABILITY_MAP.md` exists and lists declared `[[tools]]` (`ONLINE`/`OFFLINE`), `[environment]` settings, detected toolchains, and the Shared Arsenal (`$EVO_ARSENAL`).

---

On Linux, run Foundry as the regular user that owns the workspace, shared tools and isolated profiles. The Docker adapter forwards that user's non-root UID and GID for bind mounts. When launched by root, the image keeps its default UID 10001. With a remote or rootless daemon, check the daemon's UID mapping and write access before running the builders. Keep profile permissions private.

## Phase 5 — Run a Verified End-to-End Smoke Loop (One Terminal!)

Create a small, deterministic mission brief to verify real multi-vendor collaboration, Zone 2 Hybrid Judging, Archive-First preservation, and the co-hosted Live Web HUD in a single command:

```bash
cat <<'EOF' > mission_smoke.md
# Bootstrap Smoke Mission
Create a tiny zero-dependency Python module `calculator.py` with `add(a, b)` and `safe_div(a, b)` (raising `ZeroDivisionError` on `b == 0`), plus `test_calculator.py` using `unittest`.
Verify with `python3 -m unittest -v`. Emit `STATUS: MISSION_COMPLETE` only after all tests pass.
EOF
```

**Before starting the smoke loop**, check each CLI with its own account. File detection cannot verify an active login. Docker defaults to offline execution. For cloud builders, add `--docker-network bridge --allow-oauth-egress` to the following command only with the account owner's approval for network access to the mounted profile. Keep credentials out of test output.

**Launch the smoke loop and dashboard together**

```bash
python3 -m darkbox_foundry.cli -c foundry.toml run \
  --new-run \
  --archive-label bootstrap_prev \
  --title "Bootstrap Smoke Loop" \
  --mission-file mission_smoke.md \
  --verify-cmd "python3 -m unittest discover -v" \
  --max-rounds 2 \
  --serve 8787
```

While running, the Live Web HUD is reachable in the same terminal at **`http://127.0.0.1:8787/`** (showing `BOARD.md`, Capabilities & Tools, Zone 2 Council verdicts, Roster/Arsenal, Screenshots/Code Explorer, `+ New Project`, `Switch Project`, and `Send & Run`).

**AI Action — Post-Run Verification:**

```bash
# 1. Confirm Archive-First history and Shared Arsenal
python3 -m darkbox_foundry.cli -c foundry.toml list-runs

# 2. Confirm Zone 2 verdicts were recorded cleanly
ls -la release-ops/verdicts/
tail -n 20 release-ops/RELEASE_BOARD.md

# 3. Run an independent Zone 2 Council audit on demand
python3 -m darkbox_foundry.cli -c foundry.toml judge --mode council --verify-cmd "python3 -m unittest discover -v"
```

> **Tip for persistent Live HUD:** To keep the HUD open between runs (or steer projects from the browser with `Send & Run` / `+ New Project`), launch:
> ```bash
> python3 -m darkbox_foundry.cli -c foundry.toml serve --host 127.0.0.1 --port 8787
> ```

---

## Phase 6 — Troubleshooting & Fast Recovery Matrix

| Symptom / Error | Root Cause | Exact Fix |
|---|---|---|
| `MIN_CLI_SLOTS_REQUIRED` (exit code `2`) | `< 2` `[[builders]]` configured in `foundry.toml` | Add a 2nd CLI slot (`foundry doctor --write-config foundry.toml`), run `foundry demo` for 0-AI preview, or pass `--allow-single-slot` only for single-agent debugging |
| `"Not logged in"` inside Docker container | Host `$HOME` OAuth session wasn't seeded into `~/.darkbox-profiles/<vendor>-main` | Run `foundry doctor --seed-profiles` (copies only vendor auth dirs, never `~/.ssh`/`~/.aws`), or sign in directly with `HOME=~/.darkbox-profiles/<vendor>-main <vendor> login` |
| `executable file not found in $PATH` in Docker | Sandbox image built without the configured vendor CLI | Rebuild with `docker build -f Dockerfile.sandbox --build-arg INSTALL_CLIS="codex claude opencode" -t darkbox-foundry-sandbox:latest .` (or place standalone `grok`/`agy` binaries in `./evo-arsenal/bin/`, the Shared Arsenal bin directory) |
| `DOCKER_IMAGE_NOT_BUILT` in `foundry doctor` | `darkbox-foundry-sandbox:latest` has not been built locally | Run the `docker build -f Dockerfile.sandbox ...` command from Phase 3 |
| `DOCKER_DAEMON_UNREACHABLE` | Docker Desktop/daemon stopped or user lacks socket permissions | Start Docker (`sudo systemctl start docker` or Docker Desktop), or use `--backend local` |
| Layer 1 `secret_hygiene_clean: false` | Workspace contains a private key, API/GitHub token, or private LAN/CGNAT IP (RFC 1918 / RFC 6598 ranges) | Inspect `layer1.checks.secret_hits`, remove/redact the leaked string (use `127.0.0.1` or RFC 5737 `192.0.2.x` in docs/tests), and re-run `foundry judge` |
| `UNPARSEABLE_JUDGE_JSON` | A Judge CLI exited non-zero, hit a rate limit, or returned non-JSON text | Check `verdict_*.json` -> `layer2.judges[*].rc`, verify that judge's OAuth login/quota, and re-run `foundry judge --mode council` |
| Docker `--gpus all` fails (`gpu-ml.toml`) | Host lacks NVIDIA Container Toolkit (`nvidia-ctk`) | Install NVIDIA Container Toolkit and restart Docker, or set `gpu = false` in `[environment]` |
| `adb-connected-device` shows `OFFLINE` (`mobile-adb.toml`) | Host ADB server isn't running or USB device isn't authorized | Run `adb devices` on host, accept USB debugging prompt on device, and start `adb -a nodaemon server start` when bridging into Docker |

---

## Final Bootstrap Sign-Off Checklist (Print to Operator)

Before declaring the host ready, the bootstrapping AI must report real observed evidence for every item:

- [ ] `python3 --version` `>= 3.11` and `git --version` confirmed
- [ ] `python3 -m py_compile darkbox_foundry/*.py tests/*.py` exited `0`
- [ ] `python3 -m unittest discover -s tests -v` passed (`0` failures)
- [ ] `foundry doctor` ran; reported `installed_vendors`, `detected_slots`, `dual_zone_ready`, and `docker_image_built`
- [ ] `foundry.toml` generated with `>= 2` CLI slots and verified OAuth sessions (or `foundry demo` verified for zero-AI preview)
- [ ] Zone 1 Docker image built with `INSTALL_CLIS` (if using `--backend docker`)
- [ ] Rules & skills synced (`foundry sync-skills`) and `workspace/CAPABILITY_MAP.md` generated (`foundry capabilities`)
- [ ] Smoke loop (`foundry run --serve <PORT>`) or `foundry demo` verified via HTTP `/` and `/api/live`

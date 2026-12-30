# DarkBox Foundry v0.3.0 — AI Bootstrap Playbook

> **Audience:** Any developer, operator, or non-expert who wants to hand this repository to their own AI assistant (**Antigravity (`agy`)**, **Claude Code (`claude`)**, **OpenAI Codex (`codex`)**, **xAI Grok (`grok`)**, or **OpenCode**) so the AI can audit the host machine, install DarkBox Foundry, configure `>= 2` CLI slots, attach custom tools/environments, and run a verified end-to-end test loop from scratch.
>
> **Zero external Python runtime dependencies.** Pure Python `>= 3.11` stdlib. MIT licensed.
>
> **BYOS Responsibility:** DarkBox Foundry orchestrates your locally installed and authenticated vendor CLIs. BYOS users remain responsible for vendor CLI terms and rate limits, including each vendor's Terms of Service and subscription rate limits.
>
> **Shared Arsenal:** `$EVO_ARSENAL` is the environment name of the local persistent tools directory (`arsenal_dir` in `foundry.toml`, default `./evo-arsenal`, mounted at `/arsenal` in Docker). It holds `bin/`, `lib/`, and `skills/`. It is not a private network address.

---

## Copy-Paste Handoff Prompt (Give This to Your AI)

```text
Read AI_BOOTSTRAP_PLAYBOOK.md in this repository and execute Phases 0 through 6 step-by-step on this machine.
Rules:
1. Run real shell commands and quote real observed output at every phase — never assume or skip checks.
2. Pause and ask me ONLY if interactive browser OAuth login (`codex login`, `claude login`, `grok login`, `agy login`), Docker daemon start, or hardware permission (GPU/USB) is required.
3. Prefer `--backend docker` when Docker is available; fall back to `--backend local` only if Docker cannot run.
4. Do not claim setup complete until `py_compile`, `unittest`, `doctor`, `capabilities`, and either `demo` or a real 2-slot smoke run pass with exit code 0 (using `python3 -m darkbox_foundry.cli ...`, or `foundry ...` after `python3 -m pip install --no-build-isolation --no-deps -e .`).
```

---

## Architecture Briefing (Read First Before Running Commands)

DarkBox Foundry is a **Dual-Zone Isolated Multi-CLI Agent Factory** built around five strict engineering invariants (with an explicit, honest threat model — not overstated "zero-trust" marketing):

1. **Minimum `>= 2` CLI Slots (Core Principle):**
   - Running a single AI CLI inside an orchestrator defeats peer collaboration, cross-auditing, and independent adversarial verification.
   - `foundry run` enforces `>= 2` `[[builders]]` slots by default (returning `MIN_CLI_SLOTS_REQUIRED`, exit code `2` if `< 2`, unless explicitly overridden with `--allow-single-slot`).
   - Recommended combinations: **`2x agy`** (two separate profile dirs), **`agy + codex`**, **`claude + codex`**, **`codex + grok`**, or 3–5 mixed vendors.
   - Zero AI credentials yet? Run **`python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080`** (or **`foundry demo`** after editable install) for a credential-free Live Web HUD preview.
2. **Dual-Zone Isolation & Honest Threat Model:**
   - **Zone 1 (Build Sandbox):** Parallel peer builder CLIs edit `/workspace`, coordinate via `inbox/r<ROUND>_<agent_id>.md` (merged into `BOARD.md` + git-committed every round), and share a persistent Shared Arsenal directory (`arsenal_dir` in `foundry.toml`, mounted at `/arsenal` in Docker and exported as `$EVO_ARSENAL` for historical compatibility).
     - In **Docker mode (`--backend docker`)**, containers run as a non-root user (image default UID `10001`, matching the caller's non-root UID and GID on Linux) with `--cap-drop=ALL` and `--security-opt=no-new-privileges`, mounting **only** `/workspace`, `/arsenal`, the agent's isolated OAuth `/profile` directory, and explicitly declared `[environment]` items. The Docker adapter explicitly refuses to mount host `$HOME` directly so `~/.ssh`, `~/.aws`, `~/.gnupg`, and `.gitconfig` stay off-limits.
     - **Honest Boundaries (Do Not Confuse With Air-Gapped Zero-Trust):**
       - **`--network none` is the default (`docker_network = "none"`).** The container has no egress. `/profile` is mounted read-only in that mode, so the token has no path out. Cloud vendor CLIs that must reach an API need `docker_network = "bridge"` **and** `allow_oauth_egress = true`.
       - **Open network does not mount `/profile` unless `allow_oauth_egress = true`.** With that flag, `/profile` is read-only and a prompt can still read the token and send it out. Use a dedicated low-privilege account, and never store `~/.ssh`, `~/.aws`, or GitHub push tokens in the profile.
       - **`--backend local` is NOT a filesystem or network sandbox:** It separates `HOME`/`CODEX_HOME` profile directories only and shares host files and network access. Use it only in trusted repos or dev machines without Docker.
   - **Zone 2 (Host Verification & Judge Council):** Runs on the host **outside** the Zone 1 container (`ops_room_dir` is never mounted into Zone 1), invoking vendor CLI review modes with `read_only=True` flags where supported (`codex -s read-only`, `claude --permission-mode plan`, `grok --permission-mode plan`, `agy --mode plan`).
     - **Layer 1 (Deterministic, 0 tokens):** `scan_secret_hygiene()` blocks private keys, API/GitHub/Slack/AWS tokens, and private LAN/CGNAT IPv4 leaks (RFC 1918 & RFC 6598 private ranges), executes `--verify-cmd`, and records exit code, redacted stdout/stderr, and status inside the persisted verdict JSON.
     - **Layer 2 (Multi-Vendor AI Judge Council):** Runs independent Judges in parallel, reads `BOARD.md` + `CAPABILITY_MAP.md` + up to 2 UI screenshots (`-i` for multimodal judges like Codex), computes `final_score = 0.30 * Layer1 + 0.70 * CouncilAvg`, and writes structured verdicts to `release-ops/verdicts/*.json`.
3. **3-Layer Pluggable Environments & Custom Tools:**
   - `[environment]` controls GPU (`--gpus all`), `extra_mounts`, `extra_ports`, `extra_hosts`, `extra_env`, and `extra_skill_dirs`.
   - `[[tools]]` declares custom CLIs, HTTP services, databases, RPC nodes, GPUs, or ADB devices probed via `check_cmd` into `online` / `offline`.
   - `packs/` ships ready-to-use TOML profiles merged via `--pack` or `[foundry] packs = [...]`.
   - Discovery writes `/workspace/CAPABILITY_MAP.md`, feeds a concise summary into Zone 1 builder & Zone 2 judge prompts, and exposes live tool status in `/api/live` and the Web HUD.
4. **Archive-First Workspace + Persistent Shared Arsenal:**
   - Starting a new run (`--new-run` or HUD `+ New Project`) **never** runs `rm -rf`; it atomically moves the current workspace into `darkbox-runs/<YYYYMMDD_HHMMSS>_<label>/` so any project can be restored in `< 0.1s` via `foundry switch-run`.
   - The Shared Arsenal directory (`arsenal_dir`, default `./evo-arsenal`, exported to agents as `$EVO_ARSENAL` for backwards compatibility with earlier DarkBox Foundry toolchains; layout: `bin/`, `lib/`, `skills/`, `CATALOG.md`) persists across **all** runs; newly added skills are auto-synced across every configured vendor CLI after every round.
5. **Repository Module Map:**

| Path | Responsibility |
|---|---|
| `darkbox_foundry/cli.py` | CLI entrypoint (`doctor`, `demo`, `init`, `sync-skills`, `capabilities`, `run`, `serve`, `judge`, `list-runs`, `switch-run`) |
| `darkbox_foundry/doctor.py` | `>= 2` CLI slot checks, `$HOME` & isolated profile OAuth discovery, `--seed-profiles`, Docker daemon/image checks, `foundry.toml` generator |
| `darkbox_foundry/adapters.py` | Headless command & env builder for `codex`, `claude`, `grok`, `agy`, `opencode`, `custom` (local & Docker Zone 1 flags) |
| `darkbox_foundry/capabilities.py` | `[environment]` & `[[tools]]` parsing, pack merging, tool/toolchain probing, `CAPABILITY_MAP.md` & prompt summary renderer |
| `darkbox_foundry/sandbox.py` | Parallel round orchestrator, prompt builder, auto-sync, Hybrid Judge loop, stagnation & quorum auto-stop |
| `darkbox_foundry/judge.py` | Zone 2 Layer 1 secret/LAN-IP hygiene + verify command + Layer 2 parallel AI Judge Council |
| `darkbox_foundry/skill_sync.py` | Universal `AGENTS.md` + `SKILL.md` + `extra_skill_dirs` synchronizer across all 5 vendor discovery paths |
| `darkbox_foundry/workspace.py` | Archive-First `init_workspace`, `list_runs`, `switch_run`, `ensure_arsenal`, `merge_inbox_and_commit` |
| `darkbox_foundry/web.py` + `hud.py` | Zero-dependency `ThreadingHTTPServer` Live Web HUD (`/`, `/api/live`, `/api/file`, `/api/img`, `/api/inject`, `/api/new-project`, `/api/switch-run`, `/api/toggle-pause`) |
| `darkbox_foundry/demo.py` | Zero-credential disposable demo workspace (`foundry demo`) |
| `Dockerfile.sandbox` + `docker-compose.yml` | Hardened Zone 1 container image with `ARG INSTALL_CLIS` selectable vendor CLI installation |
| `packs/*.toml` | 4 ready-to-use environment packs (`web-fullstack`, `rust-web3`, `gpu-ml`, `mobile-adb`) |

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

# Option B: Editable console script install (`foundry` on PATH)
python3 -m pip install --no-build-isolation --no-deps -e .
foundry --version
```

**AI Action — Verify Code Compilation & Full Unit Test Suite:**

```bash
python3 -m py_compile darkbox_foundry/*.py tests/*.py
python3 -m unittest discover -s tests -v
```

**Gate Criteria:**
- Version prints `darkbox-foundry 0.3.0`.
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
| `claude` | `claude` | `~/.claude/.credentials.json`, `~/.claude.json` | `~/.darkbox-profiles/claude-main` | `claude login` |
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

`Dockerfile.sandbox` installs Node.js 22 LTS, Python 3, `build-essential`, `git`, `ripgrep`, `jq`, and selectable vendor CLIs via `ARG INSTALL_CLIS` into `/usr/local/bin` for the non-root `foundry` user (UID `10001`).

**AI Action — Build Image Matching the User's Installed CLIs:**

```bash
# Default (installs @openai/codex + @anthropic-ai/claude-code):
docker build -f Dockerfile.sandbox -t darkbox-foundry-sandbox:latest .

# Or select specific npm-distributed CLIs (codex | claude | opencode | all | none):
docker build -f Dockerfile.sandbox \
  --build-arg INSTALL_CLIS="codex claude opencode" \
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

DarkBox Foundry ships **4 ready-to-use environment packs** under `packs/`:

| Pack File | Target Workload | Key `[environment]` Settings | Declared `[[tools]]` Probed |
|---|---|---|---|
| `packs/web-fullstack.toml` | Node/TS/Python web apps + E2E | Ports `3000`, `5173`, `8080`; `NODE_ENV=development`; `host.docker.internal` | `node-runtime`, `playwright-browser`, `local-dev-server`, `postgres-local` |
| `packs/rust-web3.toml` | Rust, Cargo Clippy, Solana/Anchor | Cargo registry cache mount; ports `8899`, `8545`; `RUST_BACKTRACE=1` | `rust-toolchain`, `cargo-clippy`, `anchor-cli`, `local-rpc-validator` |
| `packs/gpu-ml.toml` | CUDA training & local LLM triage | **`gpu = true`** (`--gpus all`); HuggingFace cache mount; ports `8000`, `8100`, `8888` | `nvidia-gpu`, `pytorch-cuda`, `local-inference-api`, `ffmpeg-media` |
| `packs/mobile-adb.toml` | Android ADB, Flutter, React Native | `/dev/bus/usb` mount; ports `5037`, `8081`; `ADB_SERVER_SOCKET=tcp:host.docker.internal:5037` | `adb-bridge`, `adb-connected-device`, `flutter-sdk`, `metro-bundler` |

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

# DarkBox Foundry v0.3.0 — Security Model & Isolation Boundaries

DarkBox Foundry enforces a **Dual-Zone** split between **Zone 1 (Build Sandbox)** and **Zone 2 (Host Verification & Judge Council)**. This document states the exact controls implemented in code and their known residual risks — without claiming air-gapped guarantees where outbound network access and mounted credentials coexist.

---

## 1. Isolation Matrix (Exact Code Behavior)

| Configuration | Filesystem Boundary | Process & Capabilities | Outbound Network | Zone 1 OAuth Profile (`/profile`) | Known Residual Risks |
|---|---|---|---|---|---|
| **`backend = "docker"`, `docker_network = "none"` (Default)** | Container mounts **only** `/workspace` (`rw`), `/arsenal` (`rw`), `/profile` (`ro`), and declared `[environment].extra_mounts`. Host `$HOME` (and any parent containing `$HOME`) is explicitly refused. | Non-root user (UID `10001` default, or caller's non-root UID/GID on Linux), `--rm --init --cap-drop=ALL --security-opt=no-new-privileges`. | **Direct egress blocked (`--network none`)**. | Mounted **read-only (`/profile:ro`)**. | **Shared-Mount Staging Risk:** `--network none` blocks direct outbound connections from the container, **not** indirect staging into shared writable mounts (`/workspace` and `/arsenal`). A compromised container could copy readable `/profile` files into `/workspace` or `/arsenal` (including obfuscated/encoded copies) for later exfiltration by host tools or a subsequent networked run. Layer 1 `scan_secret_hygiene()` deterministically scans **both** `/workspace` and `/arsenal` for known tokens/keys/LAN IPs, but obfuscated staging remains a residual risk — use dedicated low-privilege sandbox accounts and audit workspace diffs before pushing. Offline mode also blocks cloud BYOS API calls. |
| **`backend = "docker"`, `docker_network = "bridge"`, `allow_oauth_egress = false` (Default when bridge)** | Same container mounts, minus `/profile`. | Same non-root, `CapEff=0`, `no-new-privileges`. | Open (`--network bridge`). | **Not mounted (`FOUNDRY_OAUTH_MOUNT=denied`, `HOME=/tmp/foundry-no-oauth`)**. | Cloud BYOS CLIs inside Zone 1 cannot authenticate using host OAuth profiles unless `allow_oauth_egress = true` or a host proxy is used. |
| **`backend = "docker"`, `docker_network = "bridge"`, `allow_oauth_egress = true` (Explicit Opt-In)** | Same container mounts + `/profile:ro`. | Same non-root, `CapEff=0`, `no-new-privileges`. | Open (`--network bridge`). | Mounted **read-only (`/profile:ro`)** with `FOUNDRY_OAUTH_EGRESS=opt-in`. | **Credential Egress Surface:** A prompt-injected or compromised Zone 1 process can still read `/profile` files and transmit them over the network. Mitigate with dedicated low-privilege sandbox accounts and a host/KVM egress allowlist restricting traffic to vendor API domains. |
| **`backend = "local"`** | **Host-shared** — separates only `HOME` / `CODEX_HOME` env vars. | Host user process with no container namespace isolation. | **Host-shared**. | Direct host profile directory. | **Not a filesystem or network sandbox.** Use only on trusted repositories or inside an already-isolated VM. |
| **Dedicated KVM VM + Host-Side Zone 2** | Full VM rootfs/kernel separation. | Separate Linux kernel & VM boundary. | Controlled by host-side L3 firewall / egress allowlist. | Isolated per-agent profiles inside guest; production deploy keys stay outside VM. | Highest isolation tier for unattended 4–6 agent loops. |

---

## 2. Exact Code Cross-Reference (`adapters.py`, `sandbox.py`, `judge.py`, `workspace.py`)

Auditors can verify every boundary directly in the source tree:

### A. Zone 1 Container & OAuth Policy — `darkbox_foundry/adapters.py`
- **`normalize_docker_network()` / `oauth_mount_mode()`**: Defaults `docker_network` to `"none"`. Mounts `/profile:ro` only when `docker_network == "none"` OR `allow_oauth_egress=True`; otherwise omits `/profile` (`FOUNDRY_OAUTH_MOUNT=denied`).
- **`describe_isolation()`**: Returns structured, honest isolation telemetry for `doctor`, `web.py` (`/api/live`), and operators (explicitly tagging `local` as `filesystem="host-shared"`, `network="host-shared"`).
- **`build_command_and_env()`**:
  - Wraps execution in Docker ONLY when `backend == "docker"` and `read_only == False` (`use_docker`).
  - Explicitly raises `ValueError` if `profile_dir` resolves to host `$HOME` or any ancestor directory containing `$HOME` (blocking accidental exposure of `~/.ssh`, `~/.aws`, `~/.gnupg`).
  - Applies `--rm --init --cap-drop=ALL --security-opt=no-new-privileges --network <network>`.
  - On Linux, forwards non-root caller `uid:gid` (`--user`) so bind mounts match host ownership; never forwards root `0:0` (falls back to image UID `10001`).

### B. Dual-Zone Round Loop — `darkbox_foundry/sandbox.py`
- **`run_foundry_loop()`**:
  - Runs Zone 1 builders in parallel (`read_only=False`), passing `backend`, `docker_image`, `docker_network`, `allow_oauth_egress`, and `env_config`.
  - Merges `inbox/r<ROUND>_<agent_id>.md` into `BOARD.md` and commits per round via `darkbox_foundry/workspace.py` (`_git()` passes `-c safe.directory=<workspace_dir>` so cross-UID Docker bind mounts never break `git status`/`commit` or trigger false stagnation).
  - Invokes `run_hybrid_judge()` **after** builders complete, passing `builder_results` so failed peers block promotion even if a test command passes.

### C. Zone 2 Verification & Read-Only Judging — `darkbox_foundry/judge.py`
- **Layer 1 (`run_layer1_checks()` + `scan_secret_hygiene()`)**:
  - Scans **both** `workspace_dir` and `arsenal_dir` (when configured) for PEM private keys, GitHub/OpenAI/Anthropic/AWS/Slack/Google tokens, and RFC 1918 / RFC 6598 private LAN/CGNAT IPv4 leaks (mitigating accidental or plaintext token staging across shared mounts).
  - Executes `verify_cmd` and persists structured evidence (`status`, `exit_code`, redacted `stdout` and `stderr` via `_safe_output()`).
  - Never grants 100/100 or standalone PASS when `verify_cmd` is unconfigured (`score = 50`, `verify_cmd_pass = None`, `final_pass = False`) or when `unittest` discovers 0 tests.
- **Layer 2 (`run_hybrid_judge()`)**:
  - Runs Judges **on the host outside Zone 1 containers** (`cwd = ops_room_dir`, never mounted into Zone 1) with `read_only=True`.
  - Passes vendor read-only CLI modes in `adapters.py`:
    - `codex`: `-c approval_policy="never" -s read-only`
    - `claude`: `--permission-mode plan`
    - `grok`: `--permission-mode plan`
    - `agy`: `--mode plan`
    - `opencode`: **no native read-only CLI flag** (application-level limitation; do not rely on `opencode` alone for strict read-only auditing without OS/container `:ro` mounts).
  - Provides explicit workspace file listings in the Zone 2 prompt and instructs Judges to use read-only file inspection without executing shell commands.
  - Strict JSON schema check in `parse_judge_json()` requires boolean `pass` and numeric `score` (rejecting `"pass": "false"` or malformed objects).

---

## 3. Reproducible Verification Commands

```bash
# 1. Syntax & full test suite (includes Docker isolation, OAuth egress policy, Layer 1 evidence & zero-leak tests)
python3 -m py_compile darkbox_foundry/*.py tests/*.py scripts/*.py
python3 -m unittest discover -s tests -v

# 2. Verify non-root UID 10001 and zero Linux capabilities (CapEff = 0000000000000000) inside Docker Zone 1
docker run --rm --init --cap-drop=ALL --security-opt=no-new-privileges --network none \
  darkbox-foundry-sandbox:latest sh -c 'id && grep CapEff /proc/self/status'
```

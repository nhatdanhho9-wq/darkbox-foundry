# DarkBox Foundry v0.3.0 — Security Model & Isolation Boundaries

DarkBox Foundry enforces a **Dual-Zone** split between **Zone 1 (Build Sandbox)** and **Zone 2 (Host Verification & Judge Council)**. This document states the exact controls implemented in code and their known residual risks — without claiming air-gapped guarantees where outbound network access and mounted credentials coexist.

---

## 1. Isolation Matrix (Exact Code Behavior)

| Configuration | Filesystem & Arsenal Boundary | Process & Capabilities | Outbound Network | Zone 1 OAuth Profile (`/profile`) | Known Residual Risks |
|---|---|---|---|---|---|
| **`backend = "docker"`, `docker_network = "none"`, `allow_oauth_egress = false`, `arsenal_writable = false` (Fail-Closed Default)** | Container mounts **only** `/workspace` (`rw`), `/arsenal` (**`ro`**), and declared `[environment].extra_mounts`. Host `$HOME` (and any parent containing `$HOME`) is explicitly refused. | Non-root user (UID `10001` default, or caller's non-root UID/GID on Linux), `--rm --init --cap-drop=ALL --security-opt=no-new-privileges`. | **Direct egress blocked (`--network none`, `lo` only)**. | **Not mounted (`FOUNDRY_OAUTH_MOUNT=denied`, `HOME=/tmp/foundry-no-oauth`)**. | **Zero OAuth credential staging surface:** no host credentials exist inside the container and `/arsenal` is read-only. Offline mode cannot call cloud BYOS APIs until you explicitly opt into network + OAuth. |
| **`backend = "docker"`, `docker_network = "bridge"`, `allow_oauth_egress = false` (Default when bridge)** | Same container mounts (`/workspace` `rw`, `/arsenal` `ro`, no `/profile`). | Same non-root, `CapEff=0`, `no-new-privileges`. | Open (`--network bridge`). | **Not mounted (`FOUNDRY_OAUTH_MOUNT=denied`, `HOME=/tmp/foundry-no-oauth`)**. | Cloud BYOS CLIs inside Zone 1 cannot authenticate using host OAuth profiles unless `allow_oauth_egress = true` or a host proxy is used. |
| **`backend = "docker"`, `allow_oauth_egress = true` (`none` or `bridge` — Explicit Opt-In)** | `/workspace` (`rw`), `/arsenal` (**`ro`** unless `arsenal_writable = true`), plus `/profile:ro` (copied to container-ephemeral `/tmp/foundry-home` on networked vendor runs). | Same non-root, `CapEff=0`, `no-new-privileges`. | Blocked under `none`; open under `bridge`. | Mounted **read-only (`/profile:ro`)** with `FOUNDRY_OAUTH_EGRESS=opt-in` when networked. | **Opt-In Credential Exposure:** A compromised builder can read `/profile`. Zone 1 writes go to a scratch tree. `promote_clean_tree()` copies a file onto host `/workspace` or `/arsenal` only when it has no profile-file hash and no raw, Base64, Base64URL, Hex, reversed, URL-encoded, or ROT13 copy. Layer 1 scans both trees again. A custom cipher can still be written into `/workspace`, and `bridge` can still send the token over the network. Use a dedicated low-privilege account and an egress allowlist for that opt-in. |
| **`backend = "local"`** | **Host-shared** — separates only `HOME` / `CODEX_HOME` env vars. | Host user process with no container namespace isolation. | **Host-shared**. | Direct host profile directory. | **Not a filesystem or network sandbox.** Use only on trusted repositories or inside an already-isolated VM. |
| **Dedicated KVM VM + Host-Side Zone 2** | Full VM rootfs/kernel separation. | Separate Linux kernel & VM boundary. | Controlled by host-side L3 firewall / egress allowlist. | Isolated per-agent profiles inside guest; production deploy keys stay outside VM. | Highest isolation tier for unattended 4–6 agent loops. |

---

## 2. Exact Code Cross-Reference (`adapters.py`, `sandbox.py`, `judge.py`, `doctor.py`, `workspace.py`)

Auditors can verify every boundary directly in the source tree:

### A. Zone 1 Container, Arsenal & OAuth Policy — `darkbox_foundry/adapters.py`
- **`normalize_docker_network()` / `oauth_mount_mode()`**: Defaults `docker_network` to `"none"` and `allow_oauth_egress` to `False`. Mounts `/profile:ro` **only** when `allow_oauth_egress=True`; otherwise omits `/profile` completely (`FOUNDRY_OAUTH_MOUNT=denied`, `HOME=/tmp/foundry-no-oauth`), even under `--network none`.
- **Read-Only `/arsenal:ro` Default**: Mounts `arsenal_dir` at `/arsenal:ro` by default so Zone 1 containers cannot stage secrets or drop trojan scripts into the persistent Shared Arsenal unless `arsenal_writable=True` (`--arsenal-writable`) is explicitly enabled.
- **`describe_isolation()`**: Returns structured, honest isolation telemetry (`network`, `oauth_mount`, `arsenal_mount`, `filesystem`, `note`) for `doctor`, `web.py` (`/api/live`), and operators.
- **`build_command_and_env()`**:
  - Wraps execution in Docker ONLY when `backend == "docker"` and `read_only == False` (`use_docker`).
  - Explicitly raises `ValueError` if `profile_dir` resolves to host `$HOME` or any ancestor directory containing `$HOME` (blocking accidental exposure of `~/.ssh`, `~/.aws`, `~/.gnupg`).
  - Applies `--rm --init --cap-drop=ALL --security-opt=no-new-privileges --network <network>`.
  - On Linux, forwards non-root caller `uid:gid` (`--user`) so bind mounts match host ownership; never forwards root `0:0` (falls back to image UID `10001`).
  - **Fail-Closed Zone 2 Adapter Enforcement**: Raises `ValueError` when `adapter == "opencode"` and `read_only=True` because `opencode` lacks a verified native read-only CLI flag.

### B. Dual-Zone Round Loop — `darkbox_foundry/sandbox.py`
- **`run_foundry_loop()`**:
  - Runs Zone 1 builders in parallel (`read_only=False`), passing `backend`, `docker_image`, `docker_network`, `allow_oauth_egress`, `arsenal_writable`, and `env_config`.
  - Merges `inbox/r<ROUND>_<agent_id>.md` into `BOARD.md` and commits per round via `darkbox_foundry/workspace.py` (`_git()` passes `-c safe.directory=<workspace_dir>` so cross-UID Docker bind mounts never break `git status`/`commit` or trigger false stagnation).
  - Invokes `run_hybrid_judge()` **after** builders complete, passing `builder_results` and builder `profile_dirs` so failed peers or staged profile secrets block promotion with `score=0`.

### C. Zone 2 Verification & Read-Only Judging — `darkbox_foundry/judge.py` & `doctor.py`
- **Layer 1 (`run_layer1_checks()` + `scan_secret_hygiene()` + `collect_profile_fingerprints()`)**:
  - Scans **both** `workspace_dir` and `arsenal_dir` for PEM private keys, GitHub/OpenAI/Anthropic/AWS/Slack/Google tokens, and RFC 1918 / RFC 6598 private LAN/CGNAT IPv4 leaks.
  - When `profile_dirs` are supplied (automatic in `sandbox.py` and `cli.py judge`), fingerprints auth files from builder profiles in memory without logging raw secret bytes, blocking exact SHA-256 file copies (including inside binary `.png` disguises) plus raw, Base64, Base64URL, Hex, reversed, URL-encoded, and ROT13 secret staging.
  - Any hygiene violation forces `layer1.score = 0`, `layer1.pass = False`, skips Layer 2 (`layer1_failed`), and blocks promotion (`final_pass = False`).
  - Executes `verify_cmd` and persists structured evidence (`status`, `exit_code`, redacted `stdout` and `stderr` via `_safe_output()`).
  - Never grants 100/100 or standalone PASS when `verify_cmd` is unconfigured (`score = 50`, `verify_cmd_pass = None`, `final_pass = False`) or when `unittest` discovers 0 tests.
- **Layer 2 (`run_hybrid_judge()`)**:
  - Runs Judges **on the host outside Zone 1 containers** (`cwd = ops_room_dir`, never mounted into Zone 1) with `read_only=True`.
  - Passes verified vendor read-only CLI modes in `adapters.py`:
    - `codex`: `-c approval_policy="never" -s read-only`
    - `claude`: `--permission-mode plan`
    - `grok`: `--permission-mode plan`
    - `agy`: `--mode plan`
    - `opencode`: **refused fail-closed** on host Zone 2 (`UNSAFE_ZONE2_JUDGE_ADAPTER:opencode`, never executed by `run_hybrid_judge()`, `ValueError` in `build_command_and_env(..., read_only=True)`, and excluded from `[[judges]]` in `foundry doctor --write-config`).
  - Provides explicit workspace file listings in the Zone 2 prompt and instructs Judges to use read-only file inspection without executing shell commands.
  - Pre/post SHA-256 workspace snapshot (`_snapshot_workspace()`) enforces host-side read-only immutability across ALL Zone 2 Judges: any file mutation triggers `ZONE2_READONLY_VIOLATION`, `final_score = 0.0`, and `final_pass = False`.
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

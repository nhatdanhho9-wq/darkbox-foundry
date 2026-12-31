# DarkBox Foundry v0.4.4 — Security Model & Isolation Boundaries

DarkBox Foundry enforces a **Dual-Zone** split between **Zone 1 (Build Sandbox)** and **Zone 2 (Host Verification & Judge Council)**. This document states the exact controls implemented in code and their known residual risks — without claiming air-gapped guarantees where outbound network access and mounted credentials coexist.

---

## 1. Isolation Matrix (Exact Code Behavior)

| Configuration | Filesystem & Arsenal Boundary | Process & Capabilities | Outbound Network | Zone 1 OAuth Profile (`/profile`) | Known Residual Risks |
|---|---|---|---|---|---|
| **`backend = "docker"`, `docker_network = "none"`, `allow_oauth_egress = false`, `arsenal_writable = false` (Fail-Closed Default)** | Container mounts **only** `/workspace` (`rw`), `/arsenal` (**`ro`**), and declared `[environment].extra_mounts`. Host `$HOME` (and any parent containing `$HOME`) is explicitly refused. | Non-root user (UID `10001` default, or caller's non-root UID/GID on Linux), `--rm --init --cap-drop=ALL --security-opt=no-new-privileges`. | **Direct egress blocked (`--network none`, `lo` only)**. | **Not mounted (`FOUNDRY_OAUTH_MOUNT=denied`, `HOME=/tmp/foundry-no-oauth`)**. | Zero default `/profile` mount; `[environment].extra_mounts` remains operator-controlled. Offline mode cannot call cloud BYOS APIs until you explicitly opt into network + OAuth. |
| **`backend = "docker"`, `docker_network = "bridge"`, `allow_oauth_egress = false` (Default when bridge)** | Same container mounts (`/workspace` `rw`, `/arsenal` `ro`, no `/profile`). | Same non-root, `CapEff=0`, `no-new-privileges`. | Open (`--network bridge`). | **Not mounted (`FOUNDRY_OAUTH_MOUNT=denied`, `HOME=/tmp/foundry-no-oauth`)**. | Cloud BYOS CLIs inside Zone 1 cannot authenticate using host OAuth profiles unless `allow_oauth_egress = true` or a host proxy is used. |
| **`backend = "docker"`, `allow_oauth_egress = true` (`none` or `bridge` — Explicit Opt-In)** | `/workspace` (`rw`), `/arsenal` (**`ro`** unless `arsenal_writable = true`), plus `/profile:ro` (copied to container-ephemeral `/tmp/foundry-home` on networked vendor runs). | Same non-root, `CapEff=0`, `no-new-privileges`. | Blocked under `none`; open under `bridge`. | Mounted **read-only (`/profile:ro`)** with `FOUNDRY_OAUTH_EGRESS=opt-in` when networked. | **Opt-In Credential Exposure:** A compromised builder can read `/profile`. Zone 1 writes go to a scratch tree. `promote_clean_tree()` copies a file onto host `/workspace` or `/arsenal` only when it has no profile-file hash and no raw, Base64, Base64URL, Hex, reversed, URL-encoded, or ROT13 copy. Layer 1 scans both trees again. A custom cipher can still be written into `/workspace`, and `bridge` can still send the token over the network. Use a dedicated low-privilege account and an egress allowlist for that opt-in. |
| **`judge_backend = "docker"` (Read-Only Docker Zone 2 Enclave + Sandboxed `verify_cmd`)** | Ephemeral per-Judge container mounts `/workspace:ro`, `/arsenal:ro`, and Judge's own `/profile:ro` (`[environment].extra_mounts` excluded). Layer 1 `verify_cmd` runs in its own offline `--network none` container with `/workspace:ro` whenever `backend != "local"` or `judge_backend == "docker"`. | Non-root UID `10001:10001`, `--rm --init --cap-drop=ALL --security-opt=no-new-privileges`. | Configurable (`--network none` default; open if networked Judge CLI requires API access). | Separate Judge `/profile:ro` (copied to ephemeral `/tmp/foundry-home`). Host `~/.ssh`/`~/.aws` unreachable; `opencode` safely permitted in Docker `:ro` mode. | Kernel `:ro` blocks workspace/arsenal mutation (plus host SHA-256 tamper guard as defense-in-depth). A networked Judge can still transmit readable workspace contents over the network; restrict egress and use dedicated Judge accounts. |
| **`backend = "ssh"` (`[ssh]` Remote VM/VPS)** | Executes Zone 1 builders on a remote Linux KVM, Proxmox, Hyper-V, or cloud VPS guest in validated `remote_workspace` / `remote_arsenal` over OpenSSH (`BatchMode=yes`, `StrictHostKeyChecking`, strict POSIX `shlex.quote()`). | Remote guest OS user/kernel boundary (no local `shell=True`; malformed hosts/ports/paths rejected). | Controlled by remote VM/VPS L3 firewall (`contrib/kvm-cloudinit/firewall_l3.sh` optional). | Remote guest profile paths (`profile_dir` / `profile_dirs`). | Isolation strength depends on the remote guest OS hardening, SSH host-key verification policy, and host-side L3 firewall rules. |
| **`backend = "local"`** | **Host-shared** — separates only `HOME` / `CODEX_HOME` env vars. | Host user process with no container namespace isolation. | **Host-shared**. | Direct host profile directory. | **Not a filesystem or network sandbox.** Use only on trusted repositories or inside an already-isolated VM. |
| **Dedicated KVM VM + Host-Side Zone 2 (`contrib/kvm-cloudinit/`)** | Full VM rootfs/kernel separation. | Separate Linux kernel & VM boundary. | Controlled by host-side L3 firewall / egress allowlist. | Isolated per-agent profiles inside guest; production deploy keys stay outside VM. | Highest isolation tier for unattended 4–6 agent loops. Note: in CI/container test suites without nested KVM, `contrib/kvm-cloudinit/` scripts are verified via `bash -n` and `--dry-run`, while real OpenSSH transport + tar sync is exercised against a live loopback `sshd` instance. |
| **Web HUD Control Plane & Accounts Wizard (`foundry serve` / `foundry up` / `foundry demo`)** | Serves workspace files (via `_safe_workspace_path` blocking `..`, dotfiles, `.git`, and symlinks), screenshots, live pipeline telemetry (`/api/live`), Archive-First project controls, and the **Accounts & Roles** connect wizard (`/api/accounts`, `/api/accounts/connect`, `/api/accounts/save`). Optional `[foundry].preview_cmd` runs **only** under trusted `backend = "local"` (never in `demo`, `docker`, or `ssh`) and stops before builds, project switches, and shutdown. | Host Python `ThreadingHTTPServer` process with CSRF `Origin`/`Host` header check on all `POST` endpoints. `Import $HOME Login` copies only vendor OAuth dirs (never `~/.ssh`, `~/.aws`, `~/.gnupg`); `demo` mode previews Accounts actions without writing host files or spawning CLIs. | **Binds `127.0.0.1` loopback by default.** No built-in user login or session auth. | Never exposes raw profile token bytes over HTTP; masks secret patterns in verification logs; Codex device login runs with isolated `CODEX_HOME=<slot_dir>` and refuses path traversal; `opencode` is rejected as a host Zone 2 Judge. | **No Built-In Auth:** Anyone who can reach the bound HTTP port can inject `BOARD.md` notes, edit roles in `foundry.toml`, start/pause runs, or switch projects. Keep the default `127.0.0.1` bind on shared or public hosts (`ssh -L 8787:127.0.0.1:8787 <user>@<host>`); bind `0.0.0.0` only on a trusted LAN or behind an authenticated reverse proxy (Caddy/Nginx/Tailscale). |
| **Command Advisor (`[advisor]` + `POST /api/advisor`)** | **Strictly read-only**: passes bounded context (`BOARD.md` tail, latest Zone 2 verdict, `CAPABILITY_MAP.md`, live 4-stage pipeline status, recent `git log`) to 1 chosen Chief-of-Staff CLI (`agy`, `claude`, `codex`, or `grok`) in native `read_only=True` mode over an empty scratch directory (never mounts or mutates `/workspace`). | Respects configured `judge_backend`: `"docker"` runs an ephemeral read-only container (`:ro`, `CapEff=0`, `no-new-privileges`) with `docker_network` and `allow_oauth_egress`; `"host"` runs read-only directly on the host via native plan/read-only flags over the empty scratch directory; `opencode` rejected; `demo` mode uses a zero-CLI deterministic grounded advisor. | Uses configured `docker_network` in Docker mode or host network in host mode (zero network in `demo` mode). | The wizard reserves separate Command Advisor profiles. Check manually edited TOML for reuse across roles. | Command Advisor replies are advisory only until the Operator explicitly clicks **"Send Plan → Team Board"** (`POST /api/inject`). Same HUD control-plane access boundary applies: keep on `127.0.0.1` or behind an authenticated reverse proxy. |

---

## 2. Exact Code Cross-Reference (`adapters.py`, `ssh_backend.py`, `sandbox.py`, `judge.py`, `doctor.py`, `workspace.py`)

Auditors can verify every boundary directly in the source tree:

### A. Zone 1 Container, Arsenal & OAuth Policy — `darkbox_foundry/adapters.py`
- **`normalize_docker_network()` / `oauth_mount_mode()`**: Defaults `docker_network` to `"none"` and `allow_oauth_egress` to `False`. Mounts `/profile:ro` **only** when `allow_oauth_egress=True`; otherwise omits `/profile` completely (`FOUNDRY_OAUTH_MOUNT=denied`, `HOME=/tmp/foundry-no-oauth`), even under `--network none`.
- **Read-Only `/arsenal:ro` Default**: Mounts `arsenal_dir` at `/arsenal:ro` by default so Zone 1 containers cannot stage secrets or drop trojan scripts into the persistent Shared Arsenal unless `arsenal_writable=True` (`--arsenal-writable`) is explicitly enabled.
- **`describe_isolation()`**: Returns structured, honest isolation telemetry (`network`, `oauth_mount`, `arsenal_mount`, `filesystem`, `note`) for `doctor`, `web.py` (`/api/live`), and operators.
- **`build_command_and_env()`**:
  - Wraps builders when `backend = "docker"` and reviewers when `judge_backend = "docker"`.
  - Explicitly raises `ValueError` if `profile_dir` resolves to host `$HOME` or any ancestor directory containing `$HOME` (blocking accidental exposure of `~/.ssh`, `~/.aws`, `~/.gnupg`).
  - Applies `--rm --init --cap-drop=ALL --security-opt=no-new-privileges --network <network>`.
  - On Linux, forwards non-root caller `uid:gid` (`--user`) so bind mounts match host ownership; never forwards root `0:0` (falls back to image UID `10001`).
  - **Fail-Closed Zone 2 Adapter Enforcement**: Raises `ValueError` in host mode when `adapter == "opencode"` and `read_only=True` because `opencode` lacks a verified native read-only CLI flag.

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
  - Only local builders with host Judges run verification directly on the host. All other configurations run the command in a disposable container with UID 10001, no capabilities, no new privileges, `--network none`, and only the workspace mounted read-only.
  - Executes `verify_cmd` and persists structured evidence (`status`, `exit_code`, redacted `stdout` and `stderr` via `_safe_output()`).
  - Never grants 100/100 or standalone PASS when `verify_cmd` is unconfigured (`score = 50`, `verify_cmd_pass = None`, `final_pass = False`) or when `unittest` discovers 0 tests.
- **Layer 2 (`run_hybrid_judge()`)**:
  - Docker runs each Judge in a separate container. The workspace, Arsenal and selected Judge profile are read-only. Builder extra mounts are excluded. A networked reviewer can transmit readable content. Restrict network access and use dedicated accounts. OpenCode is allowed here.
  - Host technical Judges start in the workspace with `read_only=True` so relative paths resolve to project files. Blind trialists start in a separate directory under `ops_room_dir/trial_views` containing only the README and screenshots. Host mode relies on the vendor CLI for read-only behavior. Only use trusted executables for custom adapters.
  - Passes verified vendor read-only CLI modes in `adapters.py`:
    - `codex`: `-c approval_policy="never" -s read-only`
    - `claude`: `--permission-mode plan`
    - `grok`: `--permission-mode plan`
    - `agy`: `--mode plan`
    - `opencode`: **refused fail-closed** on host Zone 2 (`UNSAFE_ZONE2_JUDGE_ADAPTER:opencode`, never executed by `run_hybrid_judge()`, `ValueError` in `build_command_and_env(..., read_only=True)`, and excluded from `[[judges]]` in `foundry doctor --write-config`).
  - Provides explicit workspace file listings in the Zone 2 prompt and instructs Judges to use read-only file inspection without executing shell commands.
  - Pre/post SHA-256 workspace snapshot (`_snapshot_workspace()`) detects changes visible at the end of review. A detected change triggers `ZONE2_READONLY_VIOLATION`, `final_score = 0.0`, and `final_pass = False`.
  - Strict JSON schema check in `parse_judge_json()` requires boolean `pass` and numeric `score` (rejecting `"pass": "false"` or malformed objects).

### Built-in MCP control

The stdio client runs with the privileges of the user who starts `foundry mcp`. A remote client can steer projects, start rounds, change settings, assign roles and inspect screenshots. Treat MCP credentials as administrative access to this factory. Review workspace contents and screenshots for confidential data before connecting an external provider. There is no general-purpose host shell tool. Builders and test commands can still execute project code under the selected backend.

For `POST /mcp`, off-box clients of a wildcard listener require a Bearer token and receive HTTP 401 when it is missing or wrong. A loopback TCP peer may call MCP without the auto-generated `ops_room_dir/mcp.token` (POSIX mode `0600`). `FOUNDRY_MCP_TOKEN` or `--mcp-token` applies to every peer, including loopback. Never publish an unauthenticated loopback listener through a proxy. Require HTTPS, set an explicit token, and restrict other routes separately. The MCP token alone does not secure the HUD or its other APIs.

Only trusted administrators should edit local TOML. Compound `check_cmd` entries can execute on the host even with Docker builders. Avoid credentials in commands, URLs, hints, probe output or screenshots. Check device permissions and review every mount before opting in. Zone 2 Docker judges do not receive Zone 1 device mappings.

### D. Web HUD Control Plane, Accounts Wizard & Command Advisor — `darkbox_foundry/web.py`, `accounts.py`, `preview.py` & `advisor.py`
- **Loopback Default & CSRF Guard**: `foundry serve`, `foundry demo`, `foundry up`, and `foundry run --serve` default to `127.0.0.1` (`localhost`). All `POST` endpoints reject cross-origin requests where the `Origin` header host does not match `Host` (`403 origin_mismatch`) and enforce payload size limits.
- **Accounts & Roles Wizard (`/api/accounts*`)**: `Import $HOME Login` delegates to `doctor.seed_profiles_from_home()` (strictly skipping `~/.ssh`, `~/.aws`, `~/.gnupg`); Codex device login launches `codex login --device-auth` with an explicit validated `CODEX_HOME`; `Save Roles to foundry.toml` validates TOML via `tomllib.loads()` before atomic replace and refuses `opencode` as a host Zone 2 Judge; `demo` mode previews all actions in memory without writing host files or spawning CLIs.
- **Read-Only Command Advisor Boundary**: `POST /api/advisor` invokes the configured `[advisor]` CLI (`codex`, `claude`, `grok`, or `agy`) with `read_only=True` over an empty disposable scratch directory (never mounting `/workspace`), honoring configured `judge_backend` (`"host"` native plan/read-only flags or `"docker"` `:ro` enclave with `docker_network` and `allow_oauth_egress`). Writing a refined plan onto `BOARD.md` requires an explicit Operator click (**"Send Plan → Team Board"** -> `POST /api/inject`). In `foundry demo` (0 credentials), `/api/advisor` executes a pure-Python deterministic grounded advisor with zero external network or subprocess calls.
- **Trusted Local Preview Process (`preview_cmd`)**: Managed by `darkbox_foundry/preview.py` only when `backend = "local"` (never launched in `demo`, `docker`, or `ssh`). Terminates the preview process group before builds, project switches, and HUD shutdown.
- **No Built-In Login**: Because the Web HUD is a local-first operator console without built-in authentication, expose it across networks only via an SSH local port forward (`ssh -L 8787:127.0.0.1:8787 <user>@<host>`), VPN/Tailscale, or an authenticated TLS reverse proxy.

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


### Role profiles in 0.4.2

The wizard rejects equal or nested profile directories across Builder, Judge and Command Advisor, including failover paths, before changing the roster or writing TOML. Paths are resolved on the HUD host. A legacy shared assignment opens as a draft with separate slots. Review the draft and sign in to each new slot before running. The wizard does not duplicate the original login into the new slots.

`run_with_failover` in [adapters.py](../darkbox_foundry/adapters.py) passes one path at a time to the executor. `build_command_and_env` sets the host process's `HOME` and Codex's `CODEX_HOME`. A Docker judge or advisor gets its own `/profile:ro` and an ephemeral copy for writes. The builder receives no profile unless explicitly enabled. For a blind trial the Arsenal is omitted, so install the reviewer CLI in the image.

Distinct folders do not prove distinct vendor identities. Use different accounts for independent review. Host execution shares the OS user and inherited environment. Hand-edited TOML bypasses wizard validation, and SSH profiles must also be checked on the remote machine.


### Local telemetry in 0.4.3

Quota data in the HUD and MCP includes numeric usage, reset times and turn counters. The quota reader opens local session logs or the AGY cache and emits only selected fields. It makes no network calls. Anyone able to read HUD status can see these metrics. Parallel boxes use separate project and operations directories and share the configured AI accounts. Keep the HUD on a trusted network.

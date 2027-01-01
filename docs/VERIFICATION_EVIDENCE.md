# DarkBox Foundry 0.4.5 verification

## Final v0.4.5 Release Verification (Multi-Tab Epoch Safety, Principal Advisor, SSH Auto-Sync, 1-Command Bridges & Compose/KVM Hardening)

- **Linux full suite & zero-leak hygiene (`5c46f1c` + docs/skills distillation):** `python3 -m unittest discover -s tests -q` passed **`447` tests (`0` failures)** on Linux; `scan_secret_hygiene(Path("."), check_private_ips=True)` returned `{"clean": true, "hits": []}`; both `README.md` (`<= 350` lines) and `README.vi.md` (`<= 350` lines) pass all parity, hero-screenshot, blind-trial-pack, and onboarding contract suites.
- **Multi-vendor Zone 2 Council (`db61f9d` pre-consolidation run with `verify_timeout_sec = 300`):** Layer 1 Host Gate scored **`100/100 PASS`** (`440` tests in `128.043s`, `secret_hits=[]`); **`Judge-Grok`** returned **`96/100 PASS`** (`0` blockers); **`Judge-Codex`** scored **`96/100`** (`0` code/UI bugs; noted only Host/LAN DOM verification). Native Windows `winget` and macOS host hardware verification remain outside the Linux test VM.
- **Production Fleet & Security Cross-Audit Verification:** Verified live `systemd` HUD deployment (`darkbox-foundry-hud.service`, 5 parallel Builders + 3 Judges + 1 Command Advisor, `18/18` authenticated accounts, `gh` connected, `16` Xeon + `13` KVM profiles synced via `foundry sync-skills`), 1-command `contrib/bridges/win_sandbox_bridge.ps1` + single-serial `adb_bridge.{py,sh,ps1}` regression tests, and fail-closed `docker-compose.yml` + IPv6/YAML/opt-in-docker KVM hardening (`tests/test_verify_timeout_and_bridges.py`, `tests/test_ssh_backend.py`, `tests/test_docker_dual_zone.py`).

## Round 014 · Final v0.4.3 Release Verification (OAuth 2.1 DCR, Profile Emails, Per-Row Login, Judge-Only)

- **Linux `lab-box` (`a608ca9`):** Layer 1 Host Gate scored **`100/100` (`PASS`)** with **`228` passing tests (`0` failures, `0` skipped)** in 62.053s, `scan_secret_hygiene(check_private_ips=True)` returned `{"clean": true, "hits": []}`, and Chromium verified 32 refreshed desktop (`1440×900`) and mobile (`390×844`) EN/VI captures (`0px` overflow, `0` console errors). The independent 3-Vendor Zone 2 Council ran live across all 3 vendors (`Judge-AGY` `93/100 PASS`, `Judge-Astra` `82/100`, `Judge-Grok` `67/100`, hybrid `86.5/100`).
- **Live Consumer Gemini Web MCP & Windows 11 Verification:** Consumer `gemini.google.com` completed live HTTPS OAuth 2.1 DCR + PKCE `S256` (`/.well-known/*`, `/oauth/register`, `/oauth/authorize`, `/oauth/token`), `HEAD /mcp`, and `Transfer-Encoding: chunked` JSON-RPC across all 12 tools (verified via `tests/test_mcp_oauth.py` and `tests/test_mcp_full_12_tools_real_mode.py`). Windows 11 verified isolated `USERPROFILE`/`HOMEDRIVE`/`HOMEPATH` CLI execution, early-4xx HTTP body draining, same-vendor parallel peer scaling (`− N× +`), per-row `Device Login` / `Copy login`, 1-click role move/auto-swap, and 1-click **Re-run Judge** (`POST /api/judge` + MCP `darkbox_run_control(action="judge")`, verified in `tests/test_judge_only.py`).

## Round 013 · Loopback and local telemetry

The Linux suite passed 217 tests in 58.650 seconds with no skips. Fresh CLI demos accepted MCP initialization, tool listing, status and PNG reads over IPv4 loopback, lowercase and uppercase localhost, and IPv6 loopback. The IPv6 test used an isolated network namespace because the VM disables IPv6 on its main loopback device. The wildcard listener returned HTTP 401 for missing and incorrect tokens and HTTP 200 for the configured token.

Scanning the checkout with `scan_secret_hygiene(check_private_ips=True)` returned `{"clean": true, "hits": []}`. The scanner still detects private addresses in logs. Redirected demo output no longer prints automatically discovered LAN addresses.

A live Codex session supplied both windows, reset epochs and token totals through both HTTP and MCP. The Chromium runs measured zero horizontal overflow and no console errors at 1440×900 and 390×844. Each separate box served HTTP 200, preserved hashes for all 31 original files and shut down after the check. Both screenshot directories matched for all 32 names. These local results leave the independent gate verdict pending.

## Round 012 · Quotas, motion and project switches

The Linux suite passed 213 tests in 58.918 seconds with no skips. The quota checks cover malformed records, profile isolation, retries, AGY reads, token counts and all four HTTP and MCP views. A separate run read real Codex session data with both windows and valid reset times across those views. The test account with no available reading returned null percentages. Raw sessions and authentication data stay outside this repository.

Chromium at 1440×900 and 390×844 measured zero horizontal overflow and no clipped controls in English or Vietnamese. The lowest measured text contrast at the primary button gradient endpoints was 5.48 to 1. The demo showed 14 rings, running clocks, cooldown and pipeline motion. Reduced motion stopped the continuous animations. The two screenshots below show **sample percentages** from Simulate Live.

[Desktop gauges](assets/quota-desktop.png) · [Mobile gauges](assets/quota-mobile.png) · [Switch confirmation](assets/switch-modal-desktop.png) · [Separate box in Vietnamese](assets/separate-390.png)

The running guard returned HTTP 409. Tests exercised both switch modes and verified that the active worker finishes before the workspace moves. At each viewport the separate-box link opened a second HTTP 200 server, all 31 original workspace files retained their hashes, and the child was shut down. The lab keeps the browser reports and hash manifest under `/workspace/evidence/r012-agent05/release/`. The 32 published filenames represent 26 distinct screenshots.

## Round 011 · Live pipeline and keyboard checks

Chromium measured the active stage and status light during a two-peer build. At 1440×900 and 390×844 the computed animation names were `flow` and `live`. Both changed to `none` with reduced motion enabled. All four measurements showed zero horizontal overflow. The fixture completed with a 97.2/100 verdict and served the output of both peers. This fixture uses a local test reviewer. The independent host gate last reported 90/100 in round 010 with no council votes. A follow-up check rejects `MCP-Protocol-Version: 1999-01-01` with HTTP 400 and returns 401 then 405 for `DELETE /mcp`. `AI_BOOTSTRAP_PLAYBOOK.md` no longer documents `/dev/bus/usb` or a published ADB port.

At each width the Vietnamese project and tool dialogs rejected whitespace-only names in place. The Remove button retained focus through a live refresh. Both copied MCP configurations passed the HTTP ping. There were no console errors, clipped controls or history overlap. A separate live Accounts test saved four distinct profile paths, reloaded the HUD and checked the roles in TOML. The 26 PNG filenames in both screenshot directories match by SHA-256 and represent 20 distinct captures.

Python compilation succeeded and 198 Linux tests passed in 53.754 seconds with no skips (including `python3 -m darkbox_foundry.mcp_server`, flat top-level `extra_devices` on `POST /api/tools/add`, `MCP-Protocol-Version` validation, `DELETE /mcp` 401/405, and concise 289-line `README.md`). The stdio transcript contains 12 tools and a 25,667-byte PNG. The first three non-loopback HTTP requests returned 401, 401 and 200 for absent, incorrect and valid credentials. The lab stores the transcript at `/workspace/evidence/r009_v042_mcp_e2e.json` and the browser reports, role checks and hash manifest in `/workspace/evidence/r011-agent05/verified/`.

## Round 010 · Bilingual dialogs and MCP clipboard verification

Chromium 161 opened the Accounts, Attach Tool and Connect AI dialogs in Vietnamese on both 1440×900 and 390×844 viewports. Removing two builders raised the translated warning. Restoring a second builder cleared it. Switching to English restored board headings and preserved the original messages.

The test client reached a disposable demo bound to all interfaces via loopback. At both widths, the HUD displayed a masked token and Chromium sent a successful JSON-RPC ping using the copied HTTP configuration. The browser reports record the result as `clipboard_ping`. Keep the output directory private because browser traces can contain temporary credentials.

The refreshed screenshots below match all 15 files with the same names in the lab screenshot directory. Both runs measured zero horizontal overflow, clipped controls, account footer overlap and console errors. The Linux suite passed 195 tests in 52.560 seconds. The lab stores this run's separate MCP transcript, geometry reports and SHA-256 manifest in `/workspace/evidence/r010-agent05/`. The earlier host gate reported 80/100 without a breakdown or council votes. These local checks do not establish an independent release verdict.

## Round 010 · MCP schema, live devices, and stdio without a config file

`darkbox_config` publishes `additionalProperties: false` beside `properties`, not inside that object. `GET /mcp` returns 401 without a Bearer token on a non-loopback bind, and 405 when the token is valid. `foundry mcp` with no config file serves a disposable demo over stdio and leaves the working directory empty. An explicit missing `--config` still exits 2 with `CONFIG_NOT_FOUND`. `/api/live` reports `extra_devices`, mounts, ports, and hosts, and omits raw environment values. Approved probes such as `ffmpeg -version`, `python3 -I --version`, and the GPU `nvidia-smi` query run without a shell.

A later Linux run passed **197 tests in 55.433 seconds** (`0` failures, `0` skipped), including `tests/test_mcp_server.py`, `tests/test_i18n_and_hotplug.py`, and `tests/test_packs_cross_platform.py`. `scan_secret_hygiene(check_private_ips=True)` returned `{"clean": true, "hits": []}`. `docs/assets/` and `/workspace/screenshots/` each contain 26 PNG names and the SHA-256 of every shared name matches. Eleven of those names are byte-identical aliases of the 15 captures above (`foundry-hud-desktop-1440x900.png`, `foundry-hud-mobile-390x844.png`, and the role and two-peer aliases). This note does not replace a new host-gate score.

## Round 009 · Built-in MCP

On Linux, the subprocess and live HUD checks passed with temporary workspaces. Reproduce them from the repository root with the following command. The optional evidence file contains the actual requests and response bodies, including the Base64 image. It records whether authorization was supplied and omits the credential.

```sh
FOUNDRY_MCP_EVIDENCE=/tmp/r009_v042_mcp_e2e.json python3 -m unittest discover -s tests -p 'test_mcp_server*.py' -v
```

| Transport | Observed result |
| --- | --- |
| `python3 -m darkbox_foundry.cli mcp --config …` | Exit 0. Initialization, 12 listed tools, live status, attach, capability refresh, config patch, screenshot and removal succeeded. Reading the TOML independently confirmed `max_rounds = 4`. |
| HTTP bound to `127.0.0.1` | Initialization and ping returned 200. The initialized notification returned 202. An explicit token changed the unauthenticated result to 401. |
| HTTP bound to `0.0.0.0`, client on the same VM | Missing and incorrect Bearer credentials each returned 401. The generated credential had file mode 0600 and returned 200. Restricted and traversing paths returned MCP tool errors. A synthetic OAuth marker was absent from account, config and workspace responses. |
| All three paths | The `image/png` content block decoded byte-for-byte to the bundled Pulse PNG. |

The lab transcript is in `/workspace/evidence/r009_v042_mcp_e2e.json`. These checks used a standard-library client and did not require a paid account or external MCP service.

## Round 009 · Full 0.4.2 Suite & Playwright Chromium Proof

- **Syntax & stdlib test suite:** `python3 -m py_compile darkbox_foundry/*.py tests/*.py scripts/*.py` exited `0`, `bash -n install.sh start.sh && ./install.sh --check` exited `0`, and `python3 -m unittest discover -s tests -q` passed all **195 tests (`0` failures, `0` skipped)** — covering `tests/test_mcp_server.py`, `tests/test_mcp_server_proof.py`, `tests/test_i18n_and_hotplug.py`, `tests/test_hud_settings.py`, `tests/test_packs_cross_platform.py`, `tests/test_release_v042.py`, and all prior `v0.4.1` regression suites.
- **Secret & private-IP hygiene:** `scan_secret_hygiene(REPO_ROOT, check_private_ips=True)` returned `{"clean": true, "hits": []}`.

## Round 009 · Control Studio acceptance

The live Chromium run used a disposable demo bound to all interfaces and a separate loopback two-peer fixture. Run the browser test on a fresh demo with the following command.

```sh
python3 scripts/check_demo.py http://127.0.0.1:18185 /tmp/foundry-check --live-host 127.0.0.1
```

| Viewport | English | Vietnamese | Remote HTTP | Accounts | Horizontal overflow | Board clearance | Footer overlap | Console errors |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 1440×900 | [HUD](assets/foundry-hud-desktop.png) | [VI](assets/vi-desktop.png) | [MCP](assets/mcp-desktop.png) | [Roles](assets/accounts-desktop.png) | 0 px | 22 px | 0 px | 0 |
| 390×844 | [HUD](assets/foundry-hud-mobile.png) | [VI](assets/vi-mobile.png) | [MCP](assets/mcp-mobile.png) | [Roles](assets/accounts-mobile.png) | 0 px | 26 px | 0 px | 0 |

Chromium 161 changed EN → VI → EN without reloading and checked the report selector, translated prompt, tabular numerals, animation rules and reduced-motion setting. It opened MCP from the unbound advisor notice and read back both JSON configurations from the clipboard. It attached a Python version probe, refreshed capabilities, removed the probe and opened Accounts from a live `ACTION_NEEDED:` note. It ran the demo project, asked the simulated advisor, posted the plan and switched back to Pulse Monitor. The deterministic two-peer fixture passed at 97.2 and served the verified output in a new tab.

A separate real configuration check saved four distinct Codex profiles and reloaded the roster at both viewport sizes. This exercised local file persistence without signing in to any provider. In the lab, `/workspace/evidence/r009-agent05/` contains the geometry reports, logs and SHA-256 manifest for 15 matching screenshots. Physical Windows and macOS operation and the independent three-vendor release verdict remain unverified.

## Round 008 · 0.4.1 history

Linux on lab-box passed compilation, the installer check and all 155 tests (0 skipped), including `tests/test_account_gate.py` (`roster_account_gate`, `agy --no-server` per-slot server isolation, and dual-slot failover auth-file verification) and HUD label regression checks. The repository scan with private IP detection returned zero hits.

Chromium tested a disposable demo at 1440×900 and 390×844. Both runs opened the Pulse preview, created a project, sent a build request, used Ask and sent the plan to the board. The browser then selected the archived Pulse project and clicked **Switch Project**. The HUD restored Pulse Monitor, its 95.8 score and its pulse.py file. Both viewports had zero horizontal overflow, zero board overlap, zero AGY footer overlap and no browser errors.

| Viewport | Before clicking | POST /api/switch-run | Restored HUD | Local configuration |
| --- | --- | --- | --- | --- |
| 1440×900 | [Browser check desktop](assets/switch-before-desktop.png) | HTTP 200 | [Pulse Monitor](assets/switch-after-desktop.png) | [Saved roles](assets/live-roles-desktop.png) |
| 390×844 | [Browser check mobile](assets/switch-before-mobile.png) | HTTP 200 | [Pulse Monitor](assets/switch-after-mobile.png) | [Saved roles](assets/live-roles-mobile.png) |

The demo test toggled an individual backup and verified that the login count changed and recovered. It checked `#accountPill` (`Demo only`), `#statusPill` (`HUD idle`), the role totals, the `No Command Advisor` label and `15 px` commands. After scrolling, the [entire AGY card](assets/agy-mobile.png) and its builder control were within the mobile viewport with zero footer overlap. A separate local HUD saved and reloaded real TOML on both screens, preserving `[environment]` and four distinct Codex directories. The header separates the worker state (**HUD idle** / **Ready to run**) from account readiness (**Sign in** / **Accounts OK** / **Demo only**), and the local screenshots show amber **Sign in**, amber **HUD idle**, and `0/5 selected profiles with login`.

The two-peer fixture served Alpha + Beta after a simulated quota error and scored 97.2.

In a separate **authenticated AGY** run after `d6ca33a` and `f996395` (`agy 1.6.6`, `gemini-4-neon-low`, `--mode plan`, host Zone 2, isolated profile seeded via `seed_profiles_from_home`), three live `focus = "blind_user_trial"` checks executed with zero `JUDGE_EMPTY_OUTPUT` errors and `workspace_untouched = true`:

| Live `blind_user_trial` pack | Layer 1 (`builders_ready`) | Judge verdict (`rc`, time) | Outcome |
| --- | --- | --- | --- |
| Incomplete README (`pulse.png` only, no launch steps) + internal files excluded | `100` (`1/2`, `PARTIAL_BUILDER_PARTICIPATION`) | `20/100 FAIL` (`rc=0`, `23.15s`) | Caught missing setup/launch steps and static sample card |
| Pre-fix `13f6e99` `README.md` + old HUD screenshots | `100` (`2/2`) | `68/100 FAIL` (`rc=0`, `33.49s`) | Independently caught green `Ready` with 0 logins, mobile `None`, and missing mobile summary |
| Post-fix `f996395` `README.md` + updated HUD screenshots | `100` (`2/2`) | `88/100 PASS`, `blockers: []` (`rc=0`, `28.62s`) | Confirmed clean desktop/mobile layout, `0/5` login warning, `CLI 1 of 5 ↓`, and Docker/preview caveats |

Two distinct AGY OAuth homes on this VM completed one `run_with_failover` handoff (evidence: `/workspace/evidence/r008-agent06/real_slot_failover.json`). Slot `acc6` returned `RESOURCE_EXHAUSTED (code 429)` in 7.25s with `rate_limited=true`. Slot `ultra5` then returned `PONG` (`rc=0`, 7.19s). The token fingerprints differ (`c30368345e90` vs `5db5b03440c1`). Final state: `active_slot=2`, `failovers=1`, `elapsed_sec=14.44`. Both calls used `agy --no-server` with that slot's `HOME`, so the backup account was not the shared daemon. Signed-in multi-vendor Council approval and native Windows 11 / macOS hardware runs remain outside this Linux VM.

## Round 007

The unmodified `192b3ba` baseline ran 147 tests in 43.038s. With the role separation, AGY detection and trial prompt changes in `d6ca33a`, Linux with Python 3.12 and Docker reported `Ran 150 tests in 43.584s`, `OK`, zero skips. Compilation passed. The repository scan with `check_private_ips=True` returned `{'clean': True, 'hits': []}`.

Chromium in a separate Docker network namespace reached the host at 1440×900 and 390×844. On a **local HUD with a disposable home**, both browsers selected Codex and AGY builders, a Codex judge and a Codex Command Advisor, added a builder backup, clicked **Save Roles to foundry.toml** and reloaded. Both saves returned HTTP 200 and `saved_to_disk=true`. Independent TOML reads confirmed the environment section survived. The mobile header and footer occupied 15.4% of the dialog. Both sizes had zero horizontal overflow and all three per-slot role controls on one line.

| Saved Codex role | Directory under `~/.darkbox-profiles` | Offline Docker probe |
| --- | --- | --- |
| Builder | `codex-main` | `builder-1` |
| Builder backup | `codex-slot-4` | `builder-2` |
| Judge | `codex-slot-2` | `judge-1` |
| Command Advisor | `codex-slot-3` | `copilot-1` |

[Desktop save](assets/live-roles-desktop.png) and [mobile save](assets/live-roles-mobile.png) show the reloaded configuration with empty login folders. Four offline containers ran a marker reader through the Codex command builder with a simulated first-slot quota error. Each ran as UID 10001 and saw only its expected marker in `/profile:ro`. The reviewer and advisor read the same marker in `/tmp/foundry-home`. These probes verify folder routing, not account identity.

Slot transfer is `run_with_failover` in `darkbox_foundry/adapters.py`. On a rate limit it advances `_active`, increments `_failovers`, and calls the executor with that directory alone:

```python
slot = dataclasses.replace(spec, profile_dir=path, profile_dirs=[path])
result = executor(slot, prompt, cwd, **kwargs)
```

Isolation execution is `_wrap` inside `build_command_and_env`. A Docker turn always drops capabilities. `/profile:ro` is mounted only for a Docker judge or when `allow_oauth_egress` is true. Otherwise the process gets no host profile:

```python
dcmd = [
    "docker", "run", "--rm", "--init",
    "--cap-drop=ALL", "--security-opt=no-new-privileges",
    "--network", network, "-w", "/workspace",
    "-v", f"{cwd.resolve()}:/workspace" + (":ro" if enclave else ""),
]
if mount_oauth:
    dcmd.extend(["-v", f"{prof}:/profile:ro", "-e", "HOME=/profile"])
else:
    dcmd.extend(["-e", "HOME=/tmp/foundry-no-oauth", "-e", "FOUNDRY_OAUTH_MOUNT=denied"])
if enclave:
    dcmd.extend(["--user", "10001:10001"])
```

`describe_isolation()` reports the same choice: `oauth_mount` is `denied` unless egress is explicitly enabled. `tests/test_accounts_wizard.py` checks that a saved builder, judge, and Command Advisor each receive only their own `HOME`, `CODEX_HOME`, and `/profile:ro` mount, including the failover slot.

In a separate **signed-in host** check, `codex login status` returned `Logged in using ChatGPT`. Chromium clicked Ask at 390×844 and displayed the 182-character Codex response (HTTP 200). A Council run on the Pulse sample passed Layer 1 at 100. Codex returned a valid negative verdict in 19.74s. AGY and Grok exited 1 without a login in that environment. The Council failed. This was an existing session, not a completed new device authorization. A later recheck on the default home of this VM did not reproduce that login: `codex login status` reported that the CLI was not logged in. The same recheck ran `Ran 150 tests in 43.455s`, `OK`, with zero skips, and `scan_secret_hygiene(check_private_ips=True)` returned `{"clean": true, "hits": []}`.

A separate authenticated AGY run saved two builders, two judges and one Command Advisor with no shared profiles. The Pomodoro preview rendered “25:00” and the host Command Advisor returned HTTP 200. Layer 1 reported 2/2 builders and 100 points. The technical judge passed with 95 but the trialist cast no valid vote, so the round failed at 96.5. In a separate Pulse trial AGY returned a valid negative verdict (45) because the README omitted launch instructions. The live Codex device flow reached `awaiting_auth`. Its CLI emitted a ten-character code, which the HUD preserved verbatim.

The **demo** browser run exercised Device Login, Preview only, roster reload, Ask, Send Plan and Open Live App on both screens. Board history clearance was 22 px and 26 px with no overlap or browser errors. A separate local two-peer fixture served `Alpha + Beta` after the round and closed its preview port on shutdown. Native Windows 11 and signed-in multi-vendor release approval remain unverified.

## Earlier 0.4.0 verification

## Linux release checks

**119/119 tests OK (~38s, 0 skipped).** The full run used Python 3.12 and the local Docker Engine after a no-cache build of the default sandbox. The browser client uses Playwright separately from the standard-library runtime.

```bash
python3 -m py_compile darkbox_foundry/*.py tests/*.py scripts/*.py
python3 -m unittest discover -s tests -v
```

A fresh Ubuntu 24.04 container started without Git or Python. A standalone copy
of `install.sh` ran with `--repo file:///upstream --no-launch` against a read-only
Git snapshot. It installed Git 2.43.0 and Python 3.12.3, cloned the repository,
created `foundry.toml`, ran init, skill sync and capabilities, and printed the
headless tunnel and device login instructions. The test stopped before serving.

A fresh Python 3.12 virtual environment installed the editable package with
`python -m pip install -e .` and ran `foundry --help`. Disabling build isolation
in that environment failed because setuptools was absent.

The unavailable-judge tests start two Python subprocesses and request a third
executable that does not exist, plus verify that a valid JSON verdict emitted on
stderr counts while an exit-0 OAuth login prompt with empty stdout records
`JUDGE_AUTH_REQUIRED` without leaking raw CLI output. The persisted verdict
records malformed output, exit code 7 and a launch error, with zero valid votes.
This checks diagnostics only. Independent release approval requires the external
Council.

## Clean sandbox build

```bash
docker build --no-cache -f Dockerfile.sandbox -t darkbox-foundry-sandbox:latest .
docker run --rm --init --cap-drop=ALL --security-opt=no-new-privileges --network none \
  darkbox-foundry-sandbox:latest sh -ec 'id -u; grep CapEff /proc/self/status; node --version; codex --version; claude --version'
```

The default no-cache build from Ubuntu 24.04 on the final `Dockerfile.sandbox`
(with `${NODE_MAJOR:-22}` and `${INSTALL_CLIS:-codex claude}` defaults) returned
`Successfully built 7403d04774ac`. The offline container check returned `10001`,
`CapEff: 0000000000000000`, `v22.24.0`, `codex-cli 0.180.0` and `2.1.358 (Claude Code)`.
Versions may change on a new build. The installer download has its own exit check
and the build verifies the Node major.

## Isolation and execution

- Docker verification reported `uid=10001 CapEff=0 net=lo`. The workspace rejected a write with `Read-only file system`. Two Judge containers returned distinct hostnames and rejected writes to the workspace, Arsenal and separate profiles.
- The SSH tests covered input validation, quoting, stdin, timeout handling and local shell execution. The transfer test ran two peers in a separate directory and returned ordinary files and inbox entries using tar. An ephemeral loopback OpenSSH server also authenticated a temporary key, executed a command, and transferred a workspace with tar in both directions. The CI suite uses dry runs for the KVM kit.
- A separate Linux host test booted a SHA-512 checked Debian 12 genericcloud image with the [KVM kit](../contrib/kvm-cloudinit/README.md) and `--qemu --offline --iface ens3`. The guest reported `status: done`, kernel `6.1.0-59-cloud-amd64` and UID 1000. Foundry uploaded a seed to a new round under `/workspace`, executed a key-authenticated SSH command and downloaded the guest hostname, kernel and seed via tar.
- The VM bridge and a routed HTTP listener occupied isolated network namespaces. Guest IPv4 HTTP returned `controlled destination` before the test, timed out with nftables `--block-all-egress`, then returned the original response after teardown. Management SSH succeeded under the policy. This covers one routed IPv4 path. External VPS, IPv6, libvirt and live iptables behavior remain unverified.
- Repository hygiene with private-IP checking returned `{"clean": true, "hits": []}`.

## Browser acceptance

Chromium reached the HUD through the VM LAN interface from a separate Docker network namespace. The demo labels 95.8 as Final Score and 94/100 as Council. Both viewports returned HTTP 200 for the document and live data. Both rendered the Ready dot as `rgb(34, 197, 94)`. Pause, Resume, project creation, Send & Run, asking the Command Advisor, sending its plan to the board and switching back succeeded. The preview opened in another tab and showed 75% availability. The browser scrolled to the history control before measuring its distance from the last visible message.

| Viewport | Horizontal overflow | Expanded overlap | Board clearance | Browser errors |
|---|---:|---:|---:|---:|
| 1440 × 900 | 0 px | 0 px | 22 px | 0 |
| 390 × 844 | 0 px | 0 px | 26 px | 0 |

On a fresh local HUD, Chromium typed `Check both peers` with `page.keyboard.type` and clicked Send & Run. The POST to `/api/inject` returned HTTP 200. Alpha retried on slot 2. Alpha and Beta each wrote a file and a board entry. Verification exited 0. The same page displayed `Verified both peer files` and 97.2 from a deterministic reviewer. This fixture exercises the browser loop and slot failover, not a vendor Council.

## Live authenticated Dual-Docker + Command Advisor run

A live full-round run executed real authenticated `agy` (`gemini-4-neon-low`, binary mounted read-only via `/arsenal/bin/agy:ro`) with both `backend = "docker"` and `judge_backend = "docker"` (`docker_network = "bridge"`, `allow_oauth_egress = true`, `arsenal_writable = false`):

- **Zone 1 Builders (Docker):** `Agent-AGY-1` (`40.81s`, container `79d06728a886`) implemented `semver_util.py` and `Agent-AGY-2` (`43.48s`, container `5e6bd7dcb1b8`) implemented `test_semver_util.py` in parallel (`UID 10001`, `CapEff = 0000000000000000`, `/profile:ro`, `/arsenal:ro`).
- **Zone 2 Layer 1 (`verify_cmd` in offline Docker):** `python3 -m unittest discover -v` ran inside a disposable `--network none --user 10001:10001 /workspace:ro` container (`backend: "docker"`, `exit_code: 0`, `Ran 4 tests ... OK`), `secret_hygiene_clean: true` (`100/100`).
- **Zone 2 Layer 2 Judge (Docker `:ro`):** `Judge-AGY-Docker` (`--mode plan`, `20.67s`) audited `/workspace:ro`, `/arsenal:ro`, and `/profile:ro` (`workspace_untouched: true`) and returned `pass: true`, `score: 96/100`, `blockers: []`, resulting in `HYBRID_JUDGE_PASSED(score=97.2,round=1)` and `live_status.json` returning to `IDLE`.
- **Live Read-Only Command Advisor (`advisor.advise()`):** Real authenticated `agy` ran inside a disposable empty `:ro` Docker mount (`16.49s`), summarizing the container IDs, `4/4` passing tests, and the judge's minor gap without mutating `/workspace`. Total end-to-end wall-clock duration (Dual-Docker round + Command Advisor) was `84.88s`; sanitized evidence hygiene returned `{"clean": true, "hits": []}`.
- **Scope note:** This live Dual-Docker run exercised one authenticated vendor (`agy`); multi-vendor live Council runs (`codex` + `claude`/`agy` + `grok`) require signed-in accounts for each vendor on the operator host. The earlier v0.3.0 authenticated `2x agy` Zone 1 Docker + Host Zone 2 run recorded `53.78 + 60.09 + 29.86 = 143.73s` cumulative agent time (~`90s` wall-clock with parallel builders).

The live SemVer score happens to match the deterministic browser fixture.
Neither score represents independent approval of this release.
A separate stats exercise passed Layer 1 but returned `UNPARSEABLE_JUDGE_JSON`
and failed with 30/100. A zero exit code alone cannot approve a review.

## Reproduce the browser check

On the trusted test host, start an idle disposable demo with
`python3 -m darkbox_foundry.cli demo --host 0.0.0.0 --port 8080`.
From a separate Playwright client, set `DEMO_URL` to the published URL and run
`python3 scripts/check_demo.py "$DEMO_URL" "$HOME/foundry-browser-proof"`.
Use a fresh demo to avoid changing an active project. Keep the output private.
The browser writes traces, JSON reports and PNGs for both viewports.

The wheel build included the Pulse HTML and PNG and the sandbox Dockerfile.
The Linux tests exercise the Windows installer contract as text. They do not
establish a clean Windows or macOS installation or vendor authentication.

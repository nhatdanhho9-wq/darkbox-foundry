# DarkBox Foundry 0.4.1

## Current release

The Python 3.11+ package uses the standard library at runtime. The CLI accepts TOML configuration, requires two builder slots by default, and supports local, Docker and SSH execution. The five packs under `packs/` (`web-fullstack`, `rust-web3`, `gpu-ml`, `mobile-adb`, `mcp-and-bridge`) add environments and tool probes. The board, workspace, archive, Arsenal and independent verdicts are separate directories.

The zero-credential demo runs in a disposable directory. Start it with `python3 -m darkbox_foundry.cli demo` and open http://127.0.0.1:8080/. The HUD polls every two seconds and caches host tool checks for 15 seconds. Demo scores illustrate a three-vendor review. Demo actions never start an AI CLI. The regular `run --serve 8787` HUD shares the foreground run's lifetime.

The board previews three complete messages on small screens and four on desktop. The history control is in normal flow under those messages, and expanding it shows the rest without covering them. Chromium on the published demo measured a 22 px gap at 1440×900 and a 26 px gap at 390×844, overlap 0, and horizontal overflow 0. Both viewports label declared tools `2/2 online`. The standalone HUD validates the same two-slot minimum before starting a run or archiving a project with a goal.

Wheel installs include all five packs, the example rules and the verification skill. Files beside the project configuration take precedence over these bundled defaults.

## Changes in 0.4.0

The installers and launchers call `foundry up`. The HUD reads atomic `live_status.json` snapshots and supports HTTP previews, a bundled Pulse screenshot and board plans from the advisor. The advisor uses a disposable Docker directory, with a deterministic zero-credential demo. Chromium opened the preview and sent an advisor plan through the DOM at both viewport sizes. Loopback OpenSSH ran a key-authenticated command and tar round trip. The Ubuntu 24.04 installer bootstrapped Git and Python in a fresh container. Native Windows/macOS installation and independent release Council approval remain unverified.

Linux and Docker returned 119/119 tests OK (~38s, 0 skipped). See docs/VERIFICATION_EVIDENCE.md. SSH transfers ordinary files via tar. Remote workspace deletion, remote profile provisioning and guest storage cleanup remain operator responsibilities. OpenSSH and tar ran over loopback and to a Debian 12 KVM guest. Direct QEMU uses a serial log and supports offline provisioning. A controlled IPv4 request timed out under the nftables egress policy and succeeded after teardown. Libvirt and iptables remain dry-run checks.

Docker verification runs in a separate offline container. Docker Judges mount the project, Arsenal and their own profile read-only. The host option still rejects OpenCode. Builders and reviewers support ordered profile pools with in-process cooldowns. The HUD forwards the configured verification command and reports slot changes.
The browser fixture runs two Python builders and a reviewer from Send & Run. The first builder retries after a deterministic quota error. A separate live Dual-Docker SemVer run with two AGY builders and one AGY judge scored 97.2. A Zone 2 reply printed only on stderr is parsed and counted. An exit-0 auth prompt with empty stdout is recorded as `JUDGE_AUTH_REQUIRED` and does not cast a vote. The earlier stats exercise failed when that stdout was empty. A live AGY advisor summarized that failure without changing the workspace. A three-vendor release review and public release remain outstanding.

## Operational decisions

- Docker Zone 1 is fail-closed by default: `--network none` (direct egress blocked, `lo` only), `/profile` is **not mounted** (`FOUNDRY_OAUTH_MOUNT=denied`, `allow_oauth_egress = false`), and `/arsenal` is mounted **read-only** (`:ro`, `arsenal_writable = false`). Opting into `allow_oauth_egress = true` mounts `/profile:ro` and activates host Layer 1 profile-secret fingerprinting (SHA-256 auth-file copy even in binaries + raw/Base64/Base64URL/Hex/reversed/URL-encoded/ROT13 matching across `/workspace` and `/arsenal`, scoring `0/100` on any hit); custom-cipher staging and network egress under `bridge` remain opt-in residual risks. Local mode shares the host filesystem and network.
- Zone 2 host Judges enforce verified native read-only CLI modes (`codex -s read-only`, `claude`/`grok --permission-mode plan`, `agy --mode plan`). `opencode` lacks a native read-only CLI flag and is refused fail-closed (`ValueError` in `adapters.py`, `UNSAFE_ZONE2_JUDGE_ADAPTER:opencode` in `judge.py`, omitted from `[[judges]]` in `doctor.py`).
- Keep the HUD on a trusted interface. It has operator controls and no user authentication.
- Skill sync preserves conflicting originals as hidden backups. Docker uses real copies because host symlink targets can be outside the container.
- A failed verification replaces previous Council results in the HUD. Project changes through the HUD archive the previous verdicts separately from the build workspace.
- Local processes and host tool probes require trusted configuration. Login file detection does not validate session expiry. Docker needs a compatible image and writable mounts. Linux builders inherit a non-root caller’s UID and GID. Root launches keep the image default and require separately provisioned mount access.

## Verification and next steps

Run `python3 -m py_compile darkbox_foundry/*.py tests/*.py` and `python3 -m unittest discover -s tests -v` from the checkout. The release was exercised on Python 3.12 with Chromium at 1440×900 and 390×844. Check the selected vendor CLIs inside the sandbox and validate the chosen accounts before starting a production mission. See AI_BOOTSTRAP_PLAYBOOK.md. No public deployment or submission is recorded.

A no-cache build of the default Docker image reported Node.js 22.24.0. With networking disabled the image reported UID 10001, Codex CLI 0.180.0 and Claude Code 2.1.358. The browser checks covered both requested viewport sizes and a separate Docker client reached the demo on port 8080.


### Browser and gate checks

Run `python3 scripts/check_demo.py "$DEMO_URL" "$HOME/foundry-browser-proof"` against an idle demo. Both Chromium viewports completed pause, resume, project creation, keyboard entry, Send & Run and archive restore across a separate network namespace. The output includes private HTTP bodies and browser traces. The dashboard distinguishes host probes, host PATH and Arsenal contents.

Unconfigured commands earn no verification points. Empty unittest discovery or zero successful builders prevent promotion. Partial participation requires a passing verification command. A fast review by a single member of a larger Council is provisional. Both the offline Dual-Docker integration (`tests/test_docker_dual_zone.py`) and the live authenticated `2x agy` Dual-Docker run (`backend="docker"` + `judge_backend="docker"`, `UID 10001`, `CapEff=0`, `/workspace:ro` Judge, `workspace_untouched=true`, `HYBRID_JUDGE_PASSED(score=97.2,round=1)`, plus live `:ro` Docker Co-Pilot in `16.49s`) passed; multi-vendor signed-in live Council runs require signed-in accounts for each vendor on the operator host.

The board reports why a Council was skipped or how many votes were valid and approved. A missing judge executable, failed process or malformed response now records an unavailable vote without dropping the other reviewers. The independent host reported Layer 1 at 93 and no Layer 2 result in round 003. No root cause or independent approval is confirmed.

## Changes in 0.4.1

- **Web HUD Accounts & Roles Connect Wizard (`accounts.py`, `web.py`, `hud.py`, `cli.py`):** Top-bar `Accounts & Roles` modal covering all 5 CLIs (`codex`, `agy`, `claude`, `grok`, `opencode`) with live `Connected`/`Not logged in` detection (`$HOME` vs isolated profile count), 1-click `Import $HOME Login` (never touches `~/.ssh`/`~/.aws`), Codex `Device Login` (`codex login --device-auth` URL + 9-char code display & polling), role checkboxes (`Builder Team`, `Zone 2 Judge` with host-mode `opencode` warning/disable, single `Operator Co-Pilot` radio), `+ Add Failover Slot`, surgical TOML preservation + atomic write, and instant HUD roster hot-reload (interactive preview only in `demo` mode).
- **Windows 11 Concurrency & Compatibility (`live.py`, `adapters.py`, `preview.py`, `tests/`):** Serialized `Pipeline.publish()` with `threading.RLock`, guaranteed temp-file close before `os.replace`, 8-attempt `PermissionError` backoff retry + temp cleanup, `hasattr(os, "geteuid")` guard in `adapters._copy_tree_for_scratch`, POSIX remote path fix in `tests/test_ssh_backend.py`, and `timeout=15` in `tests/test_demo_http.py`.
- **Host & Docker Operator Co-Pilot (`advisor.py`, `web.py`):** Respects configured `judge_backend` (`host` runs read-only directly on host over an empty scratch dir without Docker; `docker` runs `:ro` with `docker_network` & `allow_oauth_egress`).
- **Partial `builders_ready` + Persistent `preview_cmd` (`judge.py`, `preview.py`, `web.py`):** Requires `>= 1` successful builder plus passing `verify_cmd` to proceed to Zone 2 with `builders_ready = "<ok>/<total>"` and `PARTIAL_BUILDER_PARTICIPATION` warning (still fail-closed at `0/100` on `0` builders or `rc=42` staging refusal). Standalone local HUD manages `[foundry].preview_cmd`, stopping before builds/switches/shutdown and restarting after rounds or archive restores (never launched on host in `demo`, `docker`, or `ssh`).
- **MCP/Bridge Pack & Blind End-User Trialist (`packs/mcp-and-bridge.toml`, `judge.py`, `README.md`, `docs/FIELD_NOTES.md`):** Added 5th pack for local MCP servers (HTTP/SSE), Windows/host HTTP bridges, and Chrome CDP via `host.docker.internal`, plus first-class Zone 2 `focus = "blind_user_trial"` (working directory contains only `README.md` and screenshots, with zero source tree, board, or gate spoilers).
- **HUD Final Score & Mobile Polish:** Council score ring labels `Final Score` clearly; on narrow screens the board composer sits above the fold ahead of roster and gallery. External Chromium verified live preview (`Alpha + Beta`), Accounts & Roles modal, Co-Pilot, and zero overflow/overlap.

Round 006 reproduced a wizard save that merged two same-vendor builders and mixed their profiles with the judge. Role-specific profile lists now survive login polling and repeated saves. Existing peers retain IDs, models, review focus and separate failover pools. New backups go to the first remaining peer per selected role. The round 005 host score was 94/100 without a breakdown or Council votes. Independent acceptance remains pending.

Round 007 separates primary and failover profiles across roles in the wizard, gives generated judges separate directories, and labels demo changes Preview only (not written). Linux ran 149 tests without skips. External Chromium saved and reloaded real TOML on both viewports. A signed-in Codex Co-Pilot answered over HTTP. The three-vendor Pulse check returned one valid verdict and failed. Native Windows and independent Council approval remain open. See docs/VERIFICATION_EVIDENCE.md.

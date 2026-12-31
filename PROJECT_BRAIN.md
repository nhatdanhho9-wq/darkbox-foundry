# DarkBox Foundry 0.4.4

## Full Council Feedback, Chief-of-Staff Command Advisor & Relay Token Telemetry

### Verified Features

- **Full Council Feedback & Judge Continuity (`judge.py`, `sandbox.py`, `web.py`, `tests/test_council_feedback_and_advisor_brief.py`):** Zone 2 now persists a complete deduplicated `ops_room/COUNCIL_FEEDBACK.md` (all Judges, all numbered `#B1..#B24` blockers — never truncated to `[:5]`) and injects it directly into Zone 1 Builders on subsequent rounds (`FULL COUNCIL FEEDBACK`) and into Technical Judges as a `PREVIOUS COUNCIL CHECKLIST` (while keeping `blind_user_trial` Judges 100% isolated/blind). Both blind and technical Judge prompts include an explicit time-budget notice tied to `judge_timeout_sec` (default `420s`) to prevent `JUDGE_EXIT:-9` timeouts.
- **Chief-of-Staff Command Advisor & Auto Post-Run Brief (`advisor.py`, `web.py`, `hud.py`):** Replaced raw `verdict[-3000:]` slicing with structured `build_advisor_context()` covering ALL Judges, `verdict_history` (last 3 scores), `PROJECT_BRAIN.md`, and `BOARD.md`; added `POST /api/advisor/brief` (`mode="executive_brief"`), background Auto Post-Run Brief after real runs finish (`advisor_brief` in `/api/live`), and HUD `Council Brief` (`Tổng hợp đề xuất`) + `Send Plan & Run` (`Gửi kế hoạch & Chạy tiếp`) buttons with scrollable `#answer` (`max-height: 130px`) keeping `#pilot` compact.
- The Vietnamese board and demo advisor now show vote counts after a run or judge rerun. Chromium verified 1/1 and 3/3 approvals, a failed 1/3 review, a skipped review and a matching English operator note that stayed unchanged. A Python host reviewer checked the bytes of `README.md`, both installers, `web.py`, `hud.py` and `judge.py` in an isolated workspace during both CLI paths. Each returned `workspace_untouched=True`.
- Round 003 browser checks cover the complete Vietnamese vote line across VI → EN → VI and both ends of the 390×844 project dialog. See `docs/assets/council-gaps/new-project-foot-vi-390.png`. The disposable project test checks the empty title, cancellation, keyboard entry, creation with the engine off and persistence after reload. Run `python3 -m unittest discover -s tests -p test_council_gap_shots.py -q` to check the six primary attachments and all 26 supporting PNGs in the blind trial pack. Browser checks use local fixtures and do not authenticate with providers.

- Round 003 Zone 2 Judge prompt & symlink hardening (`darkbox_foundry/judge.py`, `tests/test_judge_and_hygiene.py`, `tests/test_trial_boundary.py`, `tests/test_judge_only.py`): technical judges (`trial_role=False`) now receive `ADDITIONAL WORKSPACE SCREENSHOTS` (28 README-referenced PNGs: 2 hero + 26 `docs/assets/council-gaps/*.png`) while keeping `-i` capped at 6 curated `evidence/` shots, receive balanced `WORKSPACE FILES` (prioritizing root files, `darkbox_foundry/*.py`, and `scripts/*.py` over `inbox/` so all 26 core modules and installers stay visible), and allow strictly read-only inspection commands (`ls`, `cat`, `head`, `sed`, `rg`, `wc`) for CLIs without a dedicated file-read tool (`codex -s read-only`) under the pre/post SHA-256 `workspace_untouched` guard; `blind_user_trial` keeps its shell ban while listing exact filenames for grouped `> 6` extra shots; symlinked files/dirs are excluded from `ws_files`, `_collect_screenshots`, and `_collect_additional_screenshots`.
- Full verification passed on Linux: `python3 -m py_compile darkbox_foundry/*.py scripts/*.py tests/*.py` exit `0`, `bash -n install.sh start.sh` exit `0`, `python3 -m unittest discover -s tests -q` → `Ran 309 tests in 79.023s` (`OK`, 0 failures, 0 skipped), `scan_secret_hygiene(Path("."), check_private_ips=True)` → `{'clean': True, 'hits': []}`.
- Round 002 Council blocker remediation verified end-to-end: (1) `accounts.demo_quota` + `live.role_snapshot` + `scripts/check_hud_layout.py` keep all 6 `evidence/` PNGs on one consistent Pulse Monitor demo server (`Demo` / `Demo only` / `HUD idle`, visible `Open Live App` & `Simulate Live`, matching 5h/7d quotas across cards and Accounts modal); (2) Accounts modal clarifies per-row login commands (`HOME="$HOME/.darkbox-profiles/..." <cmd>`), explicit `Import $HOME into <slot>` target, advisor selection guide, and Vietnamese translations for all `validate_cli_slots()` banners; (3) `install.sh`, `cli.py` `_up`, `README.md` (348 lines `<= 350`), and `README.vi.md` (350 lines) fix headless CLI login commands (`agy login`, `grok login`, `opencode auth login`), use dynamic `cli_command`, separate workstation SSH tunnel from server multi-slot sign-in, and document direct installer URLs + opt-in Docker egress; (4) `judge.py` `_prepare_trial_view` safely packages README-referenced user-facing PNGs (25 captures in `docs/assets/council-gaps/`) while keeping 6 `-i` attachments and blocking symlinks/source leaks.
- The CLI reports `darkbox-foundry 0.4.4`. Technical host Judges read workspace source using native read-only flags. The blind trial keeps its own user-facing pack. The per-attempt `judge_timeout_sec` defaults to 420 seconds and clamps to 60–1200, independently of verification and builder timeouts.
- Chromium on a LAN interface exercised Judge-only runs with a temporary Python reviewer at 1920×1080, 1440×900 and 390×844. All three returned HTTP 200, `workspace_untouched=True` and zero horizontal overflow. The live two-peer fixture exercised Pause and Resume while builders were active.
- The relay HUD check exercised EN/VI balances (`80.0M left · 20.0M used` / `Còn 80.0M · Dùng 20.0M`), expiry, percentage alignment, backup depletion, auto-hide and top-up at all three sizes (`overflow=0`, `errors=[]`). SSRF guard (`validate_relay_url` + DNS-pinned transport + redirect blocking), secret redaction across `/api/live`, `/api/accounts`, `/mcp`, and `quota_live.json`, `foundry quota --probe-relay`, and `POST /api/accounts/connect` (`action="refresh_quota"`) are locked in `tests/test_relay_quota.py` and `tests/test_relay_transport.py`.
- All 4 Council UX fixes verified in Chromium (`scripts/check_hud_layout.py`, `scripts/check_demo.py`, `scripts/capture_council_gaps.py`) and locked in `tests/test_hud_ux_widescreen.py`: (1) clean VI built-in demo board/labels (`Cả ba giám khảo đều đồng ý phê duyệt mẫu này.`, `Grok · Mẫu · Chỉ đọc`, `Mô phỏng · Chỉ đọc`) while leaving real project `BOARD.md` untouched; (2) `#shots` scroll cue when `> 4` images (`12 shots · scroll` / `12 ảnh · cuộn xem thêm ↓` + thin scrollbar + bottom fade; `#pilot=150px <= 260px`, `#shots=236.8px <= 320px` at 1920×1080); (3) `#pauseBtn` muted and `disabled` whenever `!running && !paused`; (4) Accounts modal VI role headers (`1 xây dựng · 1 giám khảo`, `2 xây dựng + 1 dự bị · 2 giám khảo`). The six demo captures use an unbound advisor, so the advisor panel measures 228.7 px there. The local test with a configured advisor measures 150 px. Both guides keep their slogans.

- Chromium returned `COUNCIL_GAP_OK 26 shots errors=[]` on a LAN interface. The capture script checks the Pulse Monitor popup, MCP copy feedback, advisor plan on the board, unobstructed Pause and Resume, project inputs and a role save with a reload using a disposable local configuration. It stages a complete set before updating the gallery. Device login is a visibility check only.

### Canonical Patterns & Do-Not-Copy Legacy

- Match the account email and both quota windows in the same demo session before capturing any evidence. Keep the separate local configuration for testing cache refresh, paired backups and role persistence. The mobile team count excludes an unassigned advisor. A cooldown can coexist with a positive quota balance.

- Check a popup's console separately and verify the run notification does not cover Pause. A fresh staging directory prevents old screenshots from satisfying a failed capture.

- Derive the displayed balance and exhaustion from one local read per card. When remaining tokens are missing, compute them from the limit or balance and tokens used. Session windows take priority. The next poll picks up a concurrent top-up.
- Test attachment selection below the cap as well as above it. The small gallery regression keeps one real PNG and excludes two symbolic links and a directory named like a PNG.
- Filter ignored directories relative to the workspace. A parent directory named `build` previously hid all screenshots and changes from review. Keep the pre/post snapshot check even when native read-only flags are enabled.
- Keep live polling local. Refresh via `foundry -c foundry.toml quota --probe-relay`. Only allowlisted counters and timestamps belong in the relay snapshot. Recheck the reserve on the next turn without discarding a real CLI rate-limit cooldown.
- Use `SAMPLE_BOARD_VI` for fixed samples and `verdictLineVi` for generated host results. Check the demo advisor separately because it reads the original last board line. Preserve the raw board, reviewer comments and diagnostic codes. Keep `#pauseBtn` disabled strictly on `!(d.running || d.paused)` and `#shots` scroll affordance (`has-scroll` / `at-bottom`) without increasing `#shots` height past 320 px.

### Known Limits

The Bash onboarding commands were checked with a temporary home and dry-run installation. Native Windows and macOS installation and real provider authentication remain unverified. The independent Round 002 Council failed with one valid vote out of three. Round 003 awaits external review.

The browser checks use disposable profiles. They verify role persistence in temporary TOML and leave device authentication to the account owner. No production relay or signed-in vendor was contacted. Host read-only behavior depends on the CLI and custom executables must be trusted. No deployment or submission was made.

### Exact Test Commands

- Run `python3 -m unittest discover -s tests -p test_judge_only.py -q` for host reads and `python3 -m unittest discover -s tests -p test_i18n_and_hotplug.py -k generated_vote_lines -q` for advisor localization.
- From the checkout, run `python3 -m unittest discover -s tests -p test_onboarding_docs.py -q` to check the published commands and both galleries.
- With a trusted interface in `LAN`, run `python3 -m scripts.capture_council_gaps --host "$LAN" --output docs/assets/council-gaps` before `python3 -m scripts.check_hud_layout --output evidence --host "$LAN"`. The layout test uses eleven gallery images and the original Pulse Monitor image.

Run `python3 -m unittest discover -s tests -p test_quota_telemetry.py -q` for the concurrent top-up and partial-cache regressions.

Run `python3 -m unittest discover -s tests -q`, `python3 -m scripts.check_hud_layout --output evidence`, and `python3 -m scripts.check_relay_hud --host "$LAN"` with a trusted local interface. Use `PLAYWRIGHT_BROWSERS_PATH=/tmp/pw-browsers` on this checkout.

## Previous release 0.4.3

## HUD polish · Gallery and pending role saves

### Verified Features

Linux verification passed with `Ran 277 tests in 74.262s` and `OK`. `scan_secret_hygiene(check_private_ips=True)` on the checkout returned `{'clean': True, 'hits': []}`. Chromium 159 ran `scripts/check_demo.py` against the disposable demo at `127.0.0.1` with `PLAYWRIGHT_BROWSERS_PATH=/tmp/pw-browsers` (`/opt/pw-browsers` is absent here; the cached shell symlinks to `/opt/google/chrome/chrome`). Desktop 1440×900 and mobile 390×844 returned HTTP 200, `overflow=0`, `historyOverlap=0`, `clipped=[]`, `errors=[]`, and `non_loopback=False` on this host. The two-peer fixture preview rendered `Alpha + Beta` at 97.2.

- The scrollable preview grid has a 175 px limit. Chromium decoded 12 distinct images through the workspace API. At widths 1440, 1920 and 2560 px the advisor stayed at 150 px and preview measured 241, 237 and 237 px respectively. Opening the last image, keyboard focus, quota recovery and the Vietnamese demo footer passed.
- Account saves validate immediately. A valid request during a run returns HTTP 200 with `queued=true` and `saved_to_disk=false`. An invalid request returns 400 and preserves the previous selection. Tests cover full runs, judge-only runs, external completion, demo isolation and write failure. A browser check removed the advisor during a running fixture and verified the roster and config after completion.
- Keep only the six Zone 2 captures in `evidence/`, including `widescreen-1920x1080-12shots-vi.png`. Store the 26 supporting browser captures in `docs/assets/council-gaps/`. Both self-trial and UI craft now require the Multi-Item Stress Test.

- **Docs-UI parity locked by regression tests:** Synced `README.md` (350 lines `<= 350`), `README.vi.md` (350 lines), and `darkbox_foundry/spec.py` (`import` topic) with the shipped HUD: removed retired `− 2× +` / `+ Add Failover Slot` descriptions, documented per-row `Primary`/`Backup` (`Chính`/`Dự bị`) role selectors, `+ Add Account` (`+ Thêm tài khoản`), 5h/7d quota chips, `#quotaNotice` (`Show benched cards` / `Hide benched cards` & `Hiện thẻ tạm rút` / `Ẩn thẻ tạm rút`), dedicated `Start Run` (`Bắt đầu chạy`), direct browser `Upload Folder` / `Upload .zip` (noting demo disables import and browser folder upload skips `.git` and common secret/cache files), valid CLI flag order (`foundry -c foundry.toml serve`), and widescreen layout. Locked in `tests/test_hud_ux_widescreen.py`.
- **HUD desktop affordance, VI consistency & Council/Quota clarity (`darkbox_foundry/hud.py`, `darkbox_foundry/live.py`):**
  - Added visible desktop borders and surface tint to `#noteBtn` (`Note only` / `Ghi chú`) and `#orderBtn` (`Newest first` / `Mới nhất trước`) so secondary controls read unmistakably as buttons. `#pauseBtn` is red only with `.is-live` during an active run, so an idle **Ready to run** / **Sẵn sàng** header is not paired with a red **Pause**.
  - Unified Vietnamese static labels (`#backendPill` → `Cục bộ`, `#pilotLabel` → `Grok · Demo · Chỉ đọc`, `#projectModal` using `máy chủ` / `tệp .zip` / `Mã nguồn` + unclipped placeholder + localized `1 tệp` / `Bỏ chọn`, separated `.slot-rm` `×` button outside `.slot-pill`, translated fixed demo sample judge summaries while keeping original `BOARD.md` messages untouched for `scripts/check_demo.py`).
  - Moved `#slotState` out of `#review` (Zone 2 Council) into Team & Arsenal (preserving `#slotState` id for `scripts/check_demo.py`), added `backup_exhausted_window` in `live.role_snapshot` so `#quotaNotice` explains when backups are also exhausted (`Dự bị cũng hết hạn mức 5 giờ` / `Backup also out of 5h quota`), and aligned `scripts/check_hud_layout.py` fixture roster names.

- Onboarding check on a clean profile passed with `python3 -m darkbox_foundry.cli up --no-serve` followed by `python3 -m darkbox_foundry.cli -c foundry.toml serve --host "$LAN" --port 0`. Opening Accounts & Roles in Chrome showed `Live config` and `Save Roles to foundry.toml` over HTTP 200.


### Canonical Patterns & Do-Not-Copy Legacy

- Keep grid tracks aligned at the start and scroll the gallery internally. Measure both adjacent panels with 12 decoded images at desktop and widescreen sizes.
- Commit the last valid roster under `worker_lock` in both worker finalizers. Read the latest TOML before writing atomically. Publish the roster only after success. A failed write leaves the active roster intact and shows a retry message.

- Global CLI flags (`-c` / `--config`) MUST precede subcommands (`foundry -c foundry.toml serve`, never `foundry serve -c foundry.toml`); locked by `test_config_flag_precedes_serve_in_account_guidance`.
- Never reintroduce retired stepper/checkbox wizard controls (`− 2× +`, `+ Add Failover Slot`) into `README.md` or `README.vi.md`; locked by `test_readmes_match_current_account_and_project_controls`.
- Keep `.ghost` desktop buttons bordered and `.slot-rm` (`×`) outside `.slot-pill` so destructive actions never sit flush against quota chips.
- Keep `#slotState` outside `#review` (inside Team & Arsenal) while preserving `#slotState` text format for `scripts/check_demo.py`.
- In `web.py` `/api/live`, sample `running` and preview status under `worker_lock` BEFORE reading `BOARD.md` / `verdicts/*.json` so `running=False` can never return a torn pre-verdict board snapshot (locked in `tests/test_judge_only.py`).
- Use `live.role_snapshot` for consistent identity, `has_healthy_backup`, and `backup_exhausted_window` (only reporting a uniform backup limit without leaking backup paths or emails). Fresh `quota.exhausted=false` supersedes stale pipeline results without mutating executor state.
- When an SSH verification request lacks a target, Layer 1 uses the isolated Docker verifier. Writable Linux builders inherit the calling non-root UID/GID; the default image, read-only verifier, and Docker Council use UID 10001.
- For browser evidence, isolate `HOME` and `USERPROFILE`, clear `CODEX_HOME` and vendor quota overrides, reject non-`example.com` emails, and remove stale PNGs from `evidence/` before capturing the final 6 screenshots.
- `scripts/check_hud_layout.py` measures the source and test command placeholders against usable input width at 390 px in both languages. It also selects a real folder on desktop and checks the Vietnamese file count and clear button. A separate LAN test imported a folder and ZIP without launching a round, then started it through **Start Run**.

### Known Limits

The HUD lists the 12 newest image files even in a 50-image workspace. Pending changes live in the HUD process until the run ends. A process crash loses the queue. Demo and embedded sessions without a config path apply roles in memory. Next release check should repeat the browser tests on native Windows and macOS.

Backup readiness uses locally available login and quota data. Session expiry requires vendor confirmation. Missing reset times omit the countdown. Browser tests use disposable local telemetry and simulated CLI turns. Native Windows and macOS remain unverified in this round.

### Exact Test Commands

Run from the checkout. The Docker image is needed for the eight container checks. For the browser checks, set `LAN` to a trusted local interface address and `DEMO_URL` to a fresh demo on that interface. Keep traces outside the project.

```sh
docker build -f Dockerfile.sandbox -t darkbox-foundry-sandbox:latest .
python3 -m py_compile darkbox_foundry/*.py scripts/*.py tests/*.py
python3 -m unittest discover -s tests -q
# This checkout host has no /opt/pw-browsers. Point Playwright at the cache that symlinks to system Chrome:
PLAYWRIGHT_BROWSERS_PATH=/tmp/pw-browsers python3 scripts/check_demo.py "$DEMO_URL" "$HOME/foundry-browser-proof" --live-host "$LAN"
python3 -m scripts.check_hud_layout --host "$LAN" --browser /usr/bin/google-chrome --output evidence
python3 scripts/capture_council_gaps.py --output docs/assets/council-gaps --browser /opt/google/chrome/chrome
python3 -c 'from darkbox_foundry.judge import scan_secret_hygiene as scan; result=scan(check_private_ips=True); print(result); assert result["clean"]'
```

## Current release

Round 014 reads a display email from the active isolated CLI profile at request time. HUD role rows use `account_email` and account slots use `email`. Missing identities stay blank, including the unbound Command Advisor. The demo uses example.com addresses. CLI profiles isolate files while accounts determine quota pools. Keep the HUD private. MCP filters profile emails from tool responses.

MCP and OAuth share a bounded HTTP request reader. OAuth requires S256, exact redirect matching and single-use refresh tokens. Forwarded traffic on a wildcard listener requires authorization. Linux verification: `python3 -m unittest discover -s tests -p "test_*.py" -q` ran 228 tests OK (0 skipped). Playwright `scripts/check_demo.py` on a disposable demo passed English and Vietnamese at 1440×900 and 390×844 (`overflow=0`, `errors=[]`), including project switch and the two-peer motion check. Native Windows and independent release approval still need confirmation.

Round 013 pins localhost names to loopback and supports IPv6 HUD addresses. A wildcard listener still auto-creates `mcp.token` for off-box clients (HTTP 401 without it). A loopback TCP peer can call `/mcp` without that auto token. An operator-set `FOUNDRY_MCP_TOKEN` or `--mcp-token` is required for every peer, including loopback. Redirected demo logs omit automatically discovered LAN addresses. Run `scan_secret_hygiene(check_private_ips=True)` from the checkout to scan the current directory, or pass an explicit path. Codex reset-only records retain their countdown and clear older percentages.

Round 012 introduces local quota telemetry in `quota.py`. HTTP and MCP expose the active builder and judge profiles plus Command Advisor. The HUD preserves the existing `advisor` string on `/api/live` and adds `advisor_agent.quota`. The demo motion preview is local to each browser tab.

Use `POST /api/switch` with `run_name` and an explicit `mode` for active runs. An omitted mode during a run returns HTTP 409. `stop_and_switch` waits for the worker to finish before archiving. `spawn_separate` copies the archive into another box with its own HUD and ops directory. Both boxes draw on the same AI accounts.

Round 011 rejects an unsupported `MCP-Protocol-Version` with HTTP 400, answers `DELETE /mcp` with 401 or 405, exposes `python3 -m darkbox_foundry.mcp_server` + `ui_language`/`report_language` in `darkbox_status`, accepts flat top-level environment overrides (`extra_devices`, `gpu`, etc.) on `POST /api/tools/add`, trims `README.md` to 289 lines, and removes `/dev/bus/usb` / published ADB port 5037 from `AI_BOOTSTRAP_PLAYBOOK.md`. Round 011 also adds inline project and tool validation in English and Vietnamese, keeps keyboard focus across unchanged tool refreshes, and verifies active pipeline animations (`flow` / `live` and `none` under reduced motion) on 1440×900 and 390×844 Chromium (`198/198` tests OK, 0 skipped).

Round 009 adds a shared 12-tool MCP dispatcher for local stdio and HTTP. Non-loopback HTTP requires a Bearer token. Local operators can copy client configuration from Connect AI (MCP). Network callers can request approved probes and constrained environment changes. Review other commands in the local configuration before restarting. See [the security model](docs/SECURITY_MODEL.md).

The carbon and copper HUD has an animated four-stage rail with reduced-motion support, a separate Action Needed strip, Command Advisor onboarding and a device panel. EN and VI switch the display and default report language together. Use AI reports to override the report language. The English and Vietnamese guides document the Commander, peer builders and independent Council workflow. The two languages share the same underlying board, project files and verdicts. Round 010 localizes board headings, account warnings and accessible control names while preserving message text and tool names. The MCP copy button waits for local token retrieval. Chromium verifies a ping using the copied connection on both desktop and mobile.

Builders can receive explicit Docker device mappings. The capability map now includes tool usage hints. The sample ADB and GPU packs check available software and connected services. Device access still depends on the host, drivers and authorization. `/api/live` reports those device, mount, port and host overrides, and redacts environment values. The `darkbox_config` patch schema rejects unknown keys. `foundry mcp` without a config file speaks stdio against a disposable demo. `GET /mcp` is rejected.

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

Unconfigured commands earn no verification points. Empty unittest discovery or zero successful builders prevent promotion. Partial participation requires a passing verification command. A fast review by a single member of a larger Council is provisional. Both the offline Dual-Docker integration (`tests/test_docker_dual_zone.py`) and the live authenticated `2x agy` Dual-Docker run (`backend="docker"` + `judge_backend="docker"`, `UID 10001`, `CapEff=0`, `/workspace:ro` Judge, `workspace_untouched=true`, `HYBRID_JUDGE_PASSED(score=97.2,round=1)`, plus live `:ro` Docker Advisor in `16.49s`) passed; multi-vendor signed-in live Council runs require signed-in accounts for each vendor on the operator host.

The board reports why a Council was skipped or how many votes were valid and approved. A missing judge executable, failed process or malformed response now records an unavailable vote without dropping the other reviewers. The independent host reported Layer 1 at 93 and no Layer 2 result in round 003. No root cause or independent approval is confirmed.

## Changes in 0.4.1

- **Web HUD Accounts & Roles Connect Wizard (`accounts.py`, `web.py`, `hud.py`, `cli.py`):** Top-bar `Accounts & Roles` modal covering all 5 CLIs (`codex`, `agy`, `claude`, `grok`, `opencode`) with live `Connected`/`Not logged in` detection (`$HOME` vs isolated profile count), 1-click `Import $HOME Login` (never touches `~/.ssh`/`~/.aws`), Codex `Device Login` (`codex login --device-auth` URL + 9-char code display & polling), role checkboxes (`Builder Team`, `Zone 2 Judge` with host-mode `opencode` warning/disable, single `Command Advisor` radio), `+ Add Failover Slot`, surgical TOML preservation + atomic write, and instant HUD roster hot-reload (interactive preview only in `demo` mode).
- **Windows 11 Concurrency & Compatibility (`live.py`, `adapters.py`, `preview.py`, `tests/`):** Serialized `Pipeline.publish()` with `threading.RLock`, guaranteed temp-file close before `os.replace`, 8-attempt `PermissionError` backoff retry + temp cleanup, `hasattr(os, "geteuid")` guard in `adapters._copy_tree_for_scratch`, POSIX remote path fix in `tests/test_ssh_backend.py`, and `timeout=15` in `tests/test_demo_http.py`.
- **Host & Docker Command Advisor (`advisor.py`, `web.py`):** Respects configured `judge_backend` (`host` runs read-only directly on host over an empty scratch dir without Docker; `docker` runs `:ro` with `docker_network` & `allow_oauth_egress`).
- **Partial `builders_ready` + Persistent `preview_cmd` (`judge.py`, `preview.py`, `web.py`):** Requires `>= 1` successful builder plus passing `verify_cmd` to proceed to Zone 2 with `builders_ready = "<ok>/<total>"` and `PARTIAL_BUILDER_PARTICIPATION` warning (still fail-closed at `0/100` on `0` builders or `rc=42` staging refusal). Standalone local HUD manages `[foundry].preview_cmd`, stopping before builds/switches/shutdown and restarting after rounds or archive restores (never launched on host in `demo`, `docker`, or `ssh`).
- **MCP/Bridge Pack & Blind End-User Trialist (`packs/mcp-and-bridge.toml`, `judge.py`, `README.md`, `docs/FIELD_NOTES.md`):** Added 5th pack for local MCP servers (HTTP/SSE), Windows/host HTTP bridges, and Chrome CDP via `host.docker.internal`, plus first-class Zone 2 `focus = "blind_user_trial"` (working directory contains only `README.md` and screenshots, with zero source tree, board, or gate spoilers).
- **HUD Final Score & Mobile Polish:** Council score ring labels `Final Score` clearly; on narrow screens the board composer sits above the fold ahead of roster and gallery. External Chromium verified live preview (`Alpha + Beta`), Accounts & Roles modal, Advisor, and zero overflow/overlap.

Round 006 reproduced a wizard save that merged two same-vendor builders and mixed their profiles with the judge. Role-specific profile lists now survive login polling and repeated saves. Existing peers retain IDs, models, review focus and separate failover pools. New backups go to the first remaining peer per selected role. The round 005 host score was 94/100 without a breakdown or Council votes. Independent acceptance remains pending.

Round 007 separates primary and failover profiles across roles in the wizard, gives generated judges separate directories, and labels demo changes Preview only. Linux ran 150 tests without skips. External Chromium saved and reloaded real TOML on both viewports. A signed-in Codex Advisor answered over HTTP. The three-vendor Pulse check returned one valid verdict and failed. Native Windows and independent Council approval remain open. See docs/VERIFICATION_EVIDENCE.md.

Round 008 separates engine state (`HUD idle` / `Ready to run` / `Paused` / `Running`) from account login readiness (`#accountPill`: `Sign in` / `Accounts OK` / `Demo only` via `accounts.roster_account_gate()`, plus modal `#profileStatus` selected-profile login counts), enforces `agy --no-server` so each `profile_dir` runs its own OAuth home instead of sharing one daemon, restores mobile role totals, `No Advisor`, `15px` login commands, `CLI N of 5 ↓` scroll cues, and zero-sliver mobile card spacing (`gap: 28px`), captures before/after Chromium **Switch Project** proof on `1440×900` and `390×844`, and verifies `155/155` Linux + Docker tests (`0` skipped), live post-`d6ca33a` authenticated `agy 1.6.6` `blind_user_trial` runs (`20/100 FAIL`, pre-fix `68/100 FAIL`, post-fix `88/100 PASS`, `blockers: []`), and live `run_with_failover` handoff across distinct AGY OAuth profiles (`429 RESOURCE_EXHAUSTED` → backup slot `rc=0`). Signed-in multi-vendor Council approval and native Windows 11 / macOS hardware runs remain out-of-VM release checks. See docs/VERIFICATION_EVIDENCE.md.

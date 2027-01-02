---
name: darkbox-security-hygiene
description: Enforce fail-closed secret hygiene, per-role profile isolation, strict sandbox/MCP OAuth boundaries, and zero fabricated telemetry across all builds.
---

# DarkBox Security & Hygiene Skill

Apply these hard boundaries on every commit and control-plane endpoint:
1. **Zero secret, personal-data, or host-path leaks:** Never commit API keys, OAuth tokens, PEM private keys, personal emails, or internal private/CGNAT IPs (RFC 1918 / RFC 6598) into tracked files, logs, or screenshots. Use RFC 5737 documentation IPs (`198.51.100.x`) in examples. Demo/preview APIs must never expose real host filesystem paths (`C:\Users\...`, `/tmp/...`, `/home/...`). When scanning `$EVO_ARSENAL` in Layer 1, skip only `>= 1 MiB` compiled native executables (`ELF`/`PE`/`Mach-O`) under `arsenal/bin/` so third-party CLI binaries never trigger false-positive regex blocks while still scanning every script and 100% of `workspace/`.
2. **Strict per-role & per-peer profile isolation, atomic cloning & remote SSH sync:** Every parallel agent and every role (Zone 1 Builder, Zone 2 Judge, Command Advisor) must use a separate isolated `profile_dir` (isolating `HOME`, vendor homes like `CODEX_HOME`/`GROK_HOME`, Windows `USERPROFILE`, stripping leaked host API keys during OAuth login, and passing `agy --no-server`). OAuth `$HOME` import, 1-click profile `Clone`, and automatic `backend="ssh"` remote builder profile sync MUST copy only vendor-allowlisted auth/config files (plus `quota_live.json`) into a `0700` isolated slot — strictly refusing symlinks, host `$HOME`, `~/.ssh`, `~/.aws`, `~/.gnupg`, conversation/session histories, `.db`, and lock files — and cleanup on failure MUST remove only directories created by that exclusive `mkdir` call (never `rmtree` a pre-existing directory).
3. **Fail-closed MCP, OAuth 2.1, Workspace Git, Compose/KVM & Bridge boundaries:** Non-loopback MCP/HTTP control endpoints must fail closed (`HTTP 401` + `WWW-Authenticate` when missing/invalid auth), enforce PKCE `S256` and operator-token-gated `/oauth/authorize` consent, reject mismatched cross-origin `Origin` headers, block workspace path traversal, and never expose arbitrary host shell execution. Workspace Git push and ZIP export must enforce mandatory pre-flight secret scanning across both the staged `write-tree` and all reachable Git history objects (excluding `.env*`, credential folders at every depth, and runtime `BOARD.md`/`CAPABILITY_MAP.md`/`inbox/`/`outbox/`), push non-force to a PR branch, and pass optional PATs solely through an ephemeral `0700` `GIT_ASKPASS` deleted in `finally:` (never persisted to `.git/config`). Keep Compose/KVM templates fail-closed by default (`network_mode: none`, `/arsenal:ro`, `cap_drop: [ALL]`, `no-new-privileges:true`, IPv6 `fc00::/7` & `fe80::/10` L3 firewall drops alongside IPv4, YAML-escaped SSH pubkeys, opt-in guest `docker` group), and lock host Windows/ADB helper bridges to loopback by default with Bearer auth, single-serial pinning, and allowlisted subcommands (zero raw shell passthrough).
4. **Honest telemetry:** Never fabricate percentages, benchmarks, or test passes. When an upstream CLI or probe does not provide a metric, report `N/A` / `unavailable` explicitly.

## Built-In Hard Skill Gate (`scripts/secret_git_gate.py`)
Run the bundled zero-dependency CLI before any commit, ZIP export, or release handoff (returns JSON + exit `0` clean / `1` blocked):
```bash
python3 skills/darkbox-security-hygiene/scripts/secret_git_gate.py --root . --check-private-ips --check-git-history
```

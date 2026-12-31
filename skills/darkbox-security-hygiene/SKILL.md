---
name: darkbox-security-hygiene
description: Enforce fail-closed secret hygiene, per-role profile isolation, strict sandbox/MCP OAuth boundaries, and zero fabricated telemetry across all builds.
---

# DarkBox Security & Hygiene Skill

Apply these hard boundaries on every commit and control-plane endpoint:
1. **Zero secret, personal-data, or host-path leaks:** Never commit API keys, OAuth tokens, PEM private keys, personal emails, or internal private/CGNAT IPs (RFC 1918 / RFC 6598) into tracked files, logs, or screenshots. Use RFC 5737 documentation IPs (`198.51.100.x`) in examples. Demo/preview APIs must never expose real host filesystem paths (`C:\Users\...`, `/tmp/...`, `/home/...`).
2. **Strict per-role & per-peer profile isolation & allowlisted cloning:** Every parallel agent and every role (Zone 1 Builder, Zone 2 Judge, Command Advisor) must use a separate isolated `profile_dir` (isolating `HOME`, vendor homes like `CODEX_HOME`/`GROK_HOME`, Windows `USERPROFILE`, stripping leaked host API keys during OAuth login, and passing `agy --no-server`). OAuth `$HOME` import and 1-click profile `Clone` MUST copy only vendor-allowlisted auth/config files (plus `quota_live.json`) into a `0700` isolated slot — strictly refusing symlinks, host `$HOME`, `~/.ssh`, `~/.aws`, `~/.gnupg`, conversation/session histories, `.db`, and lock files.
3. **Fail-closed MCP, OAuth 2.1 & Workspace Git push boundaries:** Non-loopback MCP/HTTP control endpoints must fail closed (`HTTP 401` + `WWW-Authenticate` when missing/invalid auth), enforce PKCE `S256` and operator-token-gated `/oauth/authorize` consent, reject mismatched cross-origin `Origin` headers, block workspace path traversal, and never expose arbitrary host shell execution. Workspace Git push must enforce a mandatory pre-flight `scan_secret_hygiene` gate, exclude runtime artifacts (`BOARD.md`, `CAPABILITY_MAP.md`, `inbox/`, `outbox/`, `.env*`), push non-force to a PR branch, and pass optional PATs solely through an ephemeral `0700` `GIT_ASKPASS` deleted in `finally:` (never persisted to `.git/config`).
4. **Honest telemetry:** Never fabricate percentages, benchmarks, or test passes. When an upstream CLI or probe does not provide a metric, report `N/A` / `unavailable` explicitly.

---
name: darkbox-security-hygiene
description: Enforce fail-closed secret hygiene, strict sandbox/MCP boundaries, and zero fabricated telemetry across all builds.
---

# DarkBox Security & Hygiene Skill

Apply these hard boundaries on every commit and control-plane endpoint:
1. **Zero secret or private-network leaks:** Never commit API keys, OAuth tokens, PEM private keys, personal emails, or internal private/CGNAT IPs (RFC 1918 / RFC 6598) into tracked files, logs, or screenshots. Use RFC 5737 documentation IPs (`198.51.100.x`) in examples.
2. **Fail-closed control planes:** Non-loopback MCP/HTTP control endpoints must require a valid Bearer token (`HTTP 401` when missing or wrong), block workspace path traversal, never expose raw host OAuth credentials, and never expose arbitrary host shell execution.
3. **Honest telemetry:** Never fabricate percentages, benchmarks, or test passes. When an upstream CLI or probe does not provide a metric, report `N/A` / `unavailable` explicitly.

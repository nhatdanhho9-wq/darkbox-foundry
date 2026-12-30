# DarkBox Foundry — Engineering Field Notes (v0.2.0 -> v0.4.0)

These field notes record concrete architectural lessons from dogfooding DarkBox Foundry on its own codebase across `v0.2.0`, `v0.3.0`, and `v0.4.0`. Every pattern below comes from real multi-agent runs, independent host gates, and 3-vendor Zone 2 reviews.

---

## 1. Hierarchical Leader-Worker Tickets vs Peer-Flat + Shared Harness

Most multi-agent frameworks copy a traditional software org chart: one **Leader / Manager agent** breaks work into tickets and dispatches **Worker sub-agents** who report back only to the leader. That topology ships code, but three structural failure modes show up repeatedly once a repository passes ~2,000 lines:

| Dimension | Hierarchical Leader -> Worker Tickets | Peer-Flat + Shared Harness (`AGENTS.md` + `SKILL.md` + `BOARD.md`) + Zone 2 Council |
|---|---|---|
| **Context bottleneck** | Every architectural invariant, diff, and error must funnel through the single Leader's context window; compaction drops subtle details. | Every peer reads the real repository, `CAPABILITY_MAP.md`, and `BOARD.md` directly. No manager summarization tax. |
| **Turn overhead** | Multi-turn ticket drafting, assignment, status polling, and re-triage burn 30–40% of agent turns before code moves. | Peers self-claim non-overlapping slices in Round 1 and land tested code immediately. |
| **Cross-audit & stub catching** | Workers only see their own ticket; nobody checks whether a sibling shipped a stub, broke a shared contract, or hardcoded a workaround. | Peers read each other's commits and `BOARD.md` updates, rotating upward to fix failing `[HOST GATE VERDICT]` items and audit sibling modules. |
| **Who holds command?** | The Leader LLM acts as middle management, often drifting from operator intent. | **1 Human Operator + 1 Realtime Read-Only Co-Pilot CLI** (`[copilot]`) holds strategic command without sitting inside the builder loop as a bottleneck. |
| **Quality enforcement** | Leader grades its own delegated work (high risk of self-congratulatory PASS). | **Zone 2 Hybrid Judge** runs outside Zone 1: Layer 1 deterministic checks (`verify_cmd` + zero-leak/profile hygiene) + Layer 2 independent multi-vendor read-only Council. |

### Why Human + 1 Co-Pilot + Peer-Flat Works in Practice

Removing the LLM middle-manager does **not** mean removing direction. The Operator still steers goals, pauses runs, switches archived projects, and reviews verdicts in the Web HUD. Adding a single optional **read-only Operator Co-Pilot** (`[copilot]` + `POST /api/copilot`) gives the human a fast Chief-of-Staff that reads `BOARD.md`, the latest Zone 2 verdict, `CAPABILITY_MAP.md`, live pipeline telemetry, and recent git history — and drafts a crisp instruction that the human approves with one click (**Send Plan -> Team Board**).

---

## 2. Single-Vendor vs 2–3 Multi-Vendor Teams (Real Measured Catches)

Running 4–6 instances of one model family (for example, all Gemini or all Claude) is fast and homogeneous, which makes it tempting. Our dogfooding across `v0.2.0 -> v0.4.0` exposed the exact tradeoff:

| Setup | Strengths | Blind Spots Observed in Production |
|---|---|---|
| **Single-Vendor Fleet** (e.g., all Gemini or all Codex) | Uniform tool conventions, predictable formatting, lower onboarding friction when only 1 subscription is active. | **Correlated blind spots:** peers from the same vendor frequently share the same visual aesthetic tolerance, skip the same edge-case tests, and agree with each other's optimistic doc wording. |
| **2–3 Vendor Fleet + Multi-Vendor Zone 2 Council** (e.g., Codex + Claude/Gemini + Grok) | Genuine adversarial diversity: Vision QA, systems/security auditing, and skeptical red-teaming catch orthogonal classes of defects. | Slightly higher setup effort (`>= 2` CLI slots or multi-vendor logins), mitigated by `foundry doctor`, `install.sh`/`install.ps1`, and `profile_dirs` failover. |

### Real Cross-Vendor Catches Recorded While Building DarkBox Foundry

1. **Multimodal Vision QA (`Judge-Astra` / Codex `-i` screenshots):**
   - **Mobile HUD contrast & status-dot mismatch (`v0.3.0 -> v0.4.0`):** Pure text/unit tests passed, and single-vendor code review looked clean, yet Vision inspection of the real `390x844` Chromium render flagged low-contrast mobile input borders and a muted status indicator — resolved by enforcing `#22C55E` (`rgb(34, 197, 94)`) for Ready and `#C9D1E3` mobile borders, verified via Playwright `getComputedStyle`.
   - **Host `verify_cmd` execution exposure (`v0.3.0 -> v0.4.0`):** Caught that `verify_cmd` running on the host when Zone 1 builders ran in Docker allowed untrusted repo test code to execute outside the container. Fixed in `v0.4.0` by isolating `verify_cmd` inside a disposable `--network none --cap-drop=ALL --user 10001:10001 /workspace:ro` container whenever `backend != "local"` or `judge_backend == "docker"`.
   - **Web HUD Control Plane threat disclosure (`v0.4.0` R1 -> R2):** Flagged that `docs/SECURITY_MODEL.md` documented Zone 1/Zone 2 boundaries thoroughly but lacked an explicit row for the unauthenticated Web HUD control plane and Co-Pilot read-only boundary.
2. **Adversarial Red-Team (`Judge-Grok`):**
   - **Cumulative vs wall-clock timing math (`v0.3.0 -> v0.4.0`):** Caught a doc summary conflating cumulative multi-agent compute time (`53.78 + 60.09 + 29.86 = 143.73s`) with elapsed wall-clock time (`~90s` with parallel builders) and flagged brittle exact-millisecond test duration locks in release docs.
   - **OAuth staging & obfuscation bypasses (`v0.3.0`):** Demonstrated that mounting `/profile:ro` inside a writable Zone 1 workspace lets a compromised builder exfiltrate tokens via Base64/Hex/wrapped/zipped copies. Led directly to fail-closed default (`allow_oauth_egress = false`, `/profile` omitted, `/arsenal:ro`) plus `promote_clean_tree()` and multi-encoding host fingerprinting in `judge.py`.
   - **Uncommitted release tree & real loopback SSH proof (`v0.4.0` R1 -> R2):** Flagged that Round 1 left modified/untracked files uncommitted on top of tag `v0.3.0` and tested SSH transport only via POSIX shell shims rather than a real OpenSSH `sshd` loopback handshake.

---

## 3. Dogfooding Timeline (`v0.2.0 -> v0.3.0 -> v0.4.0`)

| Release | Key Engineering Upgrades | Verified Hardening Outcomes |
|---|---|---|
| **`v0.2.0`** | Dual-Zone loop, Archive-First workspaces, Universal `sync-skills`, zero-dep Live HUD. | Baseline multi-CLI orchestration without vendor lock-in or pip dependencies. |
| **`v0.3.0`** | Fail-closed Docker defaults (`--network none`, `/profile` denied, `/arsenal:ro`), scratch promote + profile fingerprinting, `opencode` host Zone 2 refusal, SHA-256 read-only guard, 3-layer Pluggable Environments (`packs/` + `CAPABILITY_MAP.md`), Desktop + Mobile Playwright E2E. | Passed full 78-test suite + real Docker non-root (`UID 10001`, `CapEff=0`) + real browser DOM clicks across a separate Docker network namespace. |
| **`v0.4.0`** | Dual-Docker Zone 2 (`judge_backend = "docker"` + sandboxed `verify_cmd`), ordered `profile_dirs` 5-hour quota failover, universal `backend = "ssh"` + optional `contrib/kvm-cloudinit/` kit, zero-prereq `install.sh`/`install.ps1` + `foundry up`, atomic `live_status.json` 4-stage pipeline + `Open Live App` preview, and read-only Realtime Operator Co-Pilot (`[copilot]` + `POST /api/copilot`). | Clean git release tagged `v0.4.0`, zero secret/private-IP leaks, real loopback OpenSSH test, full Playwright desktop/mobile E2E, and `>= 105` passing tests with `0` skipped on Linux + Docker. |

---

## 4. Operational Rules of Thumb

1. **Start fail-closed, widen deliberately:** Keep `backend = "docker"`, `judge_backend = "docker"`, `docker_network = "none"`, `allow_oauth_egress = false`, and `arsenal_writable = false` until a workflow specifically requires cloud egress or writable shared tools.
2. **Pool quotas with `profile_dirs`:** Configure 2+ OAuth profiles per high-throughput vendor slot so 429 / 5-hour limits fail over within the same turn instead of aborting a round.
3. **Verify outside-in:** Always exercise the Web HUD and generated apps with real browser clicks and keyboard input from outside the container — never trust API-only mocks for visual layout, contrast, or overflow.
4. **Keep the HUD off public interfaces:** Default to `127.0.0.1`. On headless VPS/KVM servers, forward port `8787` over SSH (`ssh -L 8787:127.0.0.1:8787 user@host`) or place an authenticating reverse proxy in front of it.

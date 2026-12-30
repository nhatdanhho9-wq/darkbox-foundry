# Gate notes (Round 004 -> superseded by Round 005 hardening)

Short record aligned with `docs/VERIFICATION_EVIDENCE.md` and `docs/SECURITY_MODEL.md`.

## Isolation (Round 005 fail-closed behavior)

- **Default Docker Zone 1 (`docker_network = "none"`, `allow_oauth_egress = false`, `arsenal_writable = false`):** Direct packet egress is blocked (`net=lo`), `/profile` is **not mounted** (`FOUNDRY_OAUTH_MOUNT=denied`, `/profile` empty inside container), and `/arsenal` is mounted **read-only (`:ro`)** — closing the default secret-staging surface into `/workspace` and `/arsenal` at the mount boundary.
- **Opt-in OAuth (`allow_oauth_egress = true`):** Container writes go to an ephemeral scratch copy; `promote_clean_tree()` drops profile auth-file SHA-256 copies and raw/Base64/Hex/reversed/URL-encoded/ROT13/gzip/zip/chunked secret staging before promotion (`rc=42`), and Zone 2 Layer 1 scans both `/workspace` and `/arsenal` (`score = 0` on any hit) while redacting profile secrets from `verify_cmd` output. Custom-cipher staging and open-network egress under `bridge` remain opt-in residual risks.
- **Zone 2 host Judges (`read_only = True`):** `codex`, `claude`, `grok`, and `agy` enforce native read-only/plan flags plus a host-side SHA-256 workspace integrity guard (`ZONE2_READONLY_VIOLATION`). `opencode` lacks a native read-only flag and is **refused fail-closed** on host Zone 2 (`ValueError` in `adapters.py`, `UNSAFE_ZONE2_JUDGE_ADAPTER:opencode` in `judge.py`, omitted from `doctor` `[[judges]]`).

## Loop stops observed by re-running `tests/test_docker_dual_zone.py`

```json
[
  {
    "title": "Real Docker Dual-Zone 2-Slot Audit",
    "backend": "docker",
    "docker_network": "none",
    "stop_reason": "HYBRID_JUDGE_PASSED(score=95.8,round=1)",
    "rounds_completed": 1,
    "ok_agents": [
      2
    ],
    "code_changes": [
      2
    ],
    "judge_pass": [
      true
    ],
    "judge_score": [
      95.8
    ]
  },
  {
    "title": "Real Docker Stagnation Auto-Stop Audit",
    "backend": "docker",
    "docker_network": "none",
    "stop_reason": "STAGNATION_AUTO_STOP(2_empty_rounds,round=2)",
    "rounds_completed": 2,
    "ok_agents": [
      2,
      2
    ],
    "code_changes": [
      0,
      0
    ],
    "judge_pass": [
      false,
      false
    ],
    "judge_score": [
      58.0,
      58.0
    ]
  },
  {
    "title": null,
    "backend": "docker",
    "docker_network": "none",
    "stop_reason": "PAUSED_BY_OPERATOR(round=1)",
    "rounds_completed": 0,
    "ok_agents": [],
    "code_changes": [],
    "judge_pass": [],
    "judge_score": []
  }
]
```

Two container processes finished `rc=0` on `--network none`. The host judge then stopped the loop with `HYBRID_JUDGE_PASSED`. A second run with no code delta stopped with `STAGNATION_AUTO_STOP(2_empty_rounds,round=2)`. A pause file in the host ops room stopped before round 1 with `PAUSED_BY_OPERATOR(round=1)`.

## HUD

`scripts/check_demo.py` against the published demo on port 8080 finished `complete: true` for 1440x900 and 390x844. Both labels read `2/2 online`. History overlap was 0. Expanding the board showed 8 messages and the control stayed below the last message (`lastMsgUnobstructed: true`). Pause, Resume, + New Project, Send & Run, and Switch Project each returned HTTP 200 with `ok: true`. Screenshots: `/workspace/screenshots/foundry-hud-desktop-1440x900.png`, `/workspace/screenshots/foundry-hud-mobile-390x844.png`, plus the `expanded` pair.

## This sandbox

`foundry doctor` reports one authenticated vendor session. A second signed-in vendor CLI is not available here, so this note does not claim a live two-vendor OAuth run.

# Round 004 gate notes

Short record so a review can see the whole result without a truncated paste.

## Isolation

`--network none` blocks packet egress. It does not seal credentials. `/workspace` and `/arsenal` are shared writable mounts. A process that can read `/profile` can copy those bytes onto either mount. Layer 1 scans both trees for known token and private-address patterns. Obfuscated copies remain a residual risk. Open Docker networks do not mount `/profile` unless `allow_oauth_egress` is set.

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

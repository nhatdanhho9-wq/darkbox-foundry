"""Compact progressive-disclosure specification for AI agents (`foundry spec [topic]`).

Lets any coding agent (Antigravity, Claude Code, Codex, Cursor, Grok) learn
DarkBox Foundry in a single ~750-token call without reading long documentation,
then drill into a specific topic on demand (`foundry spec mcp`, `foundry spec import`, ...).
"""
from __future__ import annotations

from typing import Dict, Tuple

from . import __version__

SPEC_TOPICS: Tuple[str, ...] = ("toml", "mcp", "import", "skills", "judge", "ssh", "docker", "bob")

_CORE_SPEC = f"""# DarkBox Foundry v{__version__} — Agent Spec (Compact)
Dual-Zone multi-CLI agent factory: Zone 1 (peer builders) + Zone 2 (Layer 1 verification + read-only Judge Council).
Zero external Python runtime dependencies (Python >= 3.11 stdlib + Git).

## CLI Commands (short `foundry` or `python3 -m darkbox_foundry.cli`)
- `foundry spec [topic]`             Compact agent spec; topics: {", ".join(SPEC_TOPICS)}
- `foundry doctor [--write-config foundry.toml] [--backend local|docker|ssh] [--seed-profiles]`
- `foundry up [--live] [--port 8787]`  Prepare and open HUD (demo below 2 logins unless --live)
- `foundry demo [--port 8080]`       Zero-credential interactive Live Web HUD preview
- `foundry init [--new-run] [--title NAME] [--from PATH_OR_HTTPS_GIT]`  Archive-First init or import
- `foundry sync-skills`              Sync 1 rules file + SKILL.md library into all vendor CLI profiles
- `foundry capabilities`             Probe [[tools]], PATH toolchains & $EVO_ARSENAL -> CAPABILITY_MAP.md
- `foundry quota [--probe-grok | --probe-relay | --write DIR]`  Inspect or update local 5h/7d & relay token snapshots
- `foundry run --serve 8787 [--verify-cmd "pytest -q"] [--mission-file MISSION.md]`
- `foundry serve --host 127.0.0.1 --port 8787`   Start Live Web HUD + HTTP MCP (`/mcp`)
- `foundry judge [--mode fast|council]`          Run Layer 1 + Zone 2 Judge Council only (skip Builders)
- `foundry mcp [--config foundry.toml] [--print-config]`  Stdio MCP server (12 tools)
- `foundry list-runs` / `foundry switch-run <name>`       Zero `rm -rf` Archive-First project switching

## Shared Workspace Contract
- `BOARD.md`           Peer timeline; builders write round updates to `inbox/r<NNN>_<agent>.md` (never edit BOARD.md directly).
- `PROJECT_BRAIN.md`   Concise per-project memory: Verified Features, Canonical Patterns & Do-Not-Copy Legacy, Known Limits, Next Steps.
- `CAPABILITY_MAP.md`  Auto-generated live map of `[[tools]]`, PATH toolchains, and `$EVO_ARSENAL`.
- `MISSION.md`         Optional active brief + hard PASS/FAIL criteria.
- `$EVO_ARSENAL`       Persistent cross-project `bin/` (`$PATH`), `lib/` (`$PYTHONPATH`), `skills/`, `CATALOG.md`.

## Hard Rules for Agents
1. Read `PROJECT_BRAIN.md`, `BOARD.md`, and target code before editing; lock Canonical Patterns before touching legacy repos.
2. Zero stubs/TODOs; never run broad `pkill -f`; use `port=0` in server tests; surgical `git add`.
3. Hard-Gate-First: any defect caught twice MUST become a deterministic test/lint check in `verify_cmd`, not just prose in `.md`.
4. After manual/Commander edits, trigger Judge-only (`foundry judge` or MCP `darkbox_run_control(action="judge")`).
5. Never copy real `.env`/keys/tokens or private LAN IPs into workspace; Layer 1 Hygiene blocks leaks automatically.

## 12 MCP Tools (stdio or Bearer-authenticated `POST /mcp`)
`darkbox_status`, `darkbox_doctor`, `darkbox_read_board`, `darkbox_read_verdict`, `darkbox_workspace_read`,
`darkbox_screenshot`, `darkbox_projects` (`list|new|import|switch|stop_separate`), `darkbox_directive`,
`darkbox_run_control` (`start|judge|pause|resume`), `darkbox_config` (`read|patch`), `darkbox_accounts`, `darkbox_tools`.

Run `foundry spec <topic>` for detailed rules on: {", ".join(SPEC_TOPICS)}.
"""

_VERIFY_LOCATION = (
    "Docker builders or Docker Judges run verification offline with a read-only workspace. "
    "With host Judges, local builders use the writable host workspace and configured SSH builders "
    "use a fresh writable copy on the SSH guest with the remote user's permissions and network."
)

_TOPIC_SPECS: Dict[str, str] = {
    "toml": """# foundry spec toml
[foundry]
name = "my-factory"
backend = "docker"           # "docker" (recommended) | "local" | "ssh"
judge_backend = "host"       # "host" (read-only CLI flags) | "docker" (enclave /workspace:ro)
docker_network = "none"      # default fail-closed; use "bridge" + allow_oauth_egress=true for cloud CLIs
ui_language = "en"           # "en" | "vi"
report_language = "en"       # "en" | "vi"
rules_file = "./rules/AGENTS.example.md"
skills_dir = "./skills"
verify_cmd = ["python3", "-m", "unittest", "discover", "-v"]
max_rounds = 6               # pass_threshold = 85, consensus_quorum = 2, round_timeout_sec = 1800, judge_timeout_sec = 960, verify_timeout_sec = 300

[environment]
gpu = false                  # extra_mounts, extra_ports, extra_hosts, extra_devices, extra_skill_dirs, extra_env

[[builders]]                 # >= 2 peer slots required (use profile_dirs = [...] for multi-slot failover)
id = "Agent-01"
adapter = "codex"            # codex | agy | claude | grok | opencode | custom
profile_dir = "~/.darkbox-profiles/codex-main"
model = "gpt-6.3-astra"

[[judges]]                   # Separate profile_dir from builders (1 profile = 1 role; opencode blocked on host)
id = "Judge-01"
adapter = "agy"
profile_dir = "~/.darkbox-profiles/agy-judge"
focus = "blind_user_trial"   # blind_user_trial | code_and_vision | redteam_and_benchmarks

[advisor]                    # Optional read-only Web HUD advisor (codex | agy | claude | grok)
adapter = "codex"
profile_dir = "~/.darkbox-profiles/codex-advisor"
""",
    "mcp": """# foundry spec mcp
Transports:
- Local stdio: `foundry mcp --config /abs/path/foundry.toml` (print config via `foundry mcp --print-config`).
- Remote HTTP: `POST http(s)://<host>:<port>/mcp` with `Authorization: Bearer <ops_room/mcp.token>` (or built-in OAuth 2.1 DCR + PKCE S256 for Gemini/ChatGPT/Claude Web).
  Non-loopback requests without valid Bearer/OAuth fail closed with HTTP 401.

Key workflows:
1. Inspect state: `darkbox_status` -> `darkbox_read_board` -> `darkbox_read_verdict` -> `darkbox_screenshot`.
2. Import existing repo: `darkbox_projects(action="import", title="App", source="/path/or/https-url", mission="...")`.
3. Steer & run: `darkbox_directive(message="...", update_mission=true, trigger_rounds=3)`.
4. Re-grade after manual edit: `darkbox_run_control(action="judge", mode="council")` (skips Zone 1 Builders).
5. Hotplug tool/device: `darkbox_tools(action="attach", name="...", endpoint="...", usage_hint="...")`.
""",
    "import": """# foundry spec import
3 ways to load an existing codebase (Archive-First: current workspace is archived before swap; disabled in `demo`; folder/URL imports preserve `.git` & `PROJECT_BRAIN.md`):
1. Web HUD: `+ New Project` -> `Upload Folder` or `Upload .zip` directly from the browser (works remotely; folder upload skips `.git`, common `.env`/key files & caches), or paste a local server folder path / public `https://` GitHub/GitLab URL (when that server asks for a token, paste it in `+ New Project` or under Capabilities & Tools).
2. CLI: `foundry -c foundry.toml init --new-run --title "<Name>" --from <folder-or-https-url>`
   (or copy clean folder into `darkbox-runs/<slug>/` and pick it in HUD Saved Projects).
3. MCP: `darkbox_projects(action="import", title="<Name>", source="<folder-or-https-url>", mission="...")`.

MUST INCLUDE: source code, tests, lockfiles (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`), `PROJECT_BRAIN.md` (with Canonical Patterns), `MISSION.md` / `verify_cmd`, `.env.example`.
NEVER PUSH: real `.env*`, `*.pem`, `*.key`, OAuth/API tokens, prod DB dumps (auto-skipped/blocked).
DO NOT PUSH: `node_modules/`, `.venv/`, `venv/`, `.venvs/`, `.evo-venv/`, `target/`, `.next/`, `.nuxt/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/` (auto-skipped by import & SSH sync; `dist/`, `build/` & `external_tools/` are skipped by import but round-tripped in SSH rounds). Mount >100 MB data read-only via `[environment].extra_mounts`.
""",
    "skills": """# foundry spec skills
`foundry sync-skills` syncs ONE rules file + all `SKILL.md` dirs from `skills_dir`, `$EVO_ARSENAL/skills`, and `[environment].extra_skill_dirs` into every vendor native path:
- codex:    `<profile>/AGENTS.md` + `<profile>/skills/<name>`
- claude:   `<profile>/.claude/CLAUDE.md` + `<profile>/.claude/skills/<name>`
- grok:     `<profile>/.grok/AGENTS.md|GROK.md` + `<profile>/.grok/skills/<name>`
- agy:      `<profile>/.gemini/GEMINI.md` + `<profile>/.gemini/config/skills/<name>`
- opencode: `<profile>/.config/opencode/AGENTS.md` + `<profile>/.config/opencode/skills/<name>`

Built-in 9 Apache-2.0 skills: `darkbox-plan-and-scope`, `darkbox-peer-coordination`, `darkbox-systematic-debugging`,
`darkbox-ui-craft` (bundled `scripts/ui_viewport_gate.py`), `darkbox-self-trial`,
`darkbox-security-hygiene` (bundled `scripts/secret_git_gate.py`), `verification-first`,
`darkbox-self-evolving-memory`, `darkbox-3d-bob`.
Keep private org rules/skills outside public Git via `rules_file` and `[environment].extra_skill_dirs`.
""",
    "judge": """# foundry spec judge
Zone 2 Hybrid 2-Layer Judge:
- Layer 1 runs secret/private-IP/profile-leak checks and `verify_cmd`. A leak or failed test blocks Council review. """ + _VERIFY_LOCATION + """
- Layer 2 (independent multi-vendor AI Council): reads source, Layer 1 output, `CAPABILITY_MAP.md`, and real workspace PNGs (`-i` vision).
  Per-judge timeout is `[foundry].judge_timeout_sec` (default `960`s, clamped `[60, 1200]`). Technical host judges inspect workspace read-only under `workspace_untouched` and receive prior blockers (`PREVIOUS COUNCIL CHECKLIST`); `focus = "blind_user_trial"` stays strictly isolated (`README.md` + screenshots only). Release-blocking P0/P1 `blockers` are separated from non-blocking P2 `advisories` across Judge JSON, `COUNCIL_FEEDBACK.md`, `BOARD.md`, HUD, and read-only code-inspecting Command Advisor (`POST /api/advisor/brief`).
- Post-merge Pause -> Resume checkpoint: pausing after `MERGE_SYNC` writes `ops_room/pause_checkpoint.json` (`resume_stage="layer1_council"`); Resume (`POST /api/toggle-pause` / MCP `darkbox_run_control(action="resume")`) continues directly into Layer 1 + Council. A failed review uses the remaining builder rounds. A pause during review takes effect before the next build (`resume_stage="build_team"`) if one is due. Terminal verdicts clear the pause. `resume_round` is the next round to enter and `remaining_rounds` counts rounds after it.
- Trigger Judge-only (skipping Builders): CLI `foundry judge --mode council`, HUD `Re-run Judge`, or MCP `darkbox_run_control(action="judge", mode="council")`.
""",
    "ssh": """# foundry spec ssh
Set `backend = "ssh"` in `[foundry]` and configure `[ssh]` (`host`, `user`, `port`, `key_path`, `remote_workspace`, `remote_arsenal`, `strict_host_key_checking = "accept-new"`).
Each round uploads workspace via tar-over-SSH into `<remote_workspace>/round-<uuid>` (skipping `.git`, `.venv`, `node_modules`, `target`, symlinks), executes builders inside the guest with `$EVO_ARSENAL/bin` on `$PATH`, downloads validated regular files back to the host, and pulls newly authored `$EVO_ARSENAL/skills/*` + `CATALOG.md` under fail-closed secret hygiene before re-syncing all vendor profiles.
An incomplete pre-round Arsenal snapshot skips skill and catalog import for that round.
""" + _VERIFY_LOCATION + """
Use `contrib/kvm-cloudinit/create_kvm_vm.sh` to provision a non-root Ubuntu 24.04 KVM VM with Docker, Chrome/Playwright, and toolchains.
""",
    "docker": """# foundry spec docker
Build hardened non-root Zone 1 image (never mounts `/var/run/docker.sock`):
  docker build -f Dockerfile.sandbox --build-arg INSTALL_CLIS="codex claude" --build-arg INSTALL_BROWSER=chrome --build-arg INSTALL_TOOLCHAINS="rust go ffmpeg adb db" -t darkbox-foundry-sandbox:latest .
Fail-closed defaults: `--cap-drop=ALL --security-opt=no-new-privileges --network none`, `/profile` omitted, `/arsenal:ro`.
Pass `--docker-network bridge --allow-oauth-egress` only for trusted runs where cloud CLIs need outbound API access.
Run DB/Redis sidecars on the host and attach them via `host.docker.internal` + `[[tools]]`.
""",
    "bob": """# foundry spec bob
Optional MIT 3D modeling/rendering engine (`bndrwe/bob`, single ~1.4 MB static binary, zero deps):
- Check `command -v bob` (install only SHA-256 verified release binary into `$EVO_ARSENAL/bin/bob`, never run untrusted host installers).
- Progressive disclosure: run `bob spec` (~1,200 tokens) first, then `bob spec <topic>` (e.g. `gear`, `photo`, `fur`, `rig`).
- Read Bob's compact geometry self-checks (closed solid, holes, volume, bounding box) and `--preview` / `--fast` before final path-traced render or `GLB`/`STL`/`OBJ`/`STEP`/`FBX` export.
- See `skills/darkbox-3d-bob/SKILL.md` for full agent workflow.
""",
}


def render_spec(topic: str = "") -> str:
    """Return the compact DarkBox agent specification or a focused topic spec."""
    key = str(topic or "").strip().lower()
    if not key:
        return _CORE_SPEC
    if key in _TOPIC_SPECS:
        return _TOPIC_SPECS[key]
    raise ValueError(f"Unknown spec topic {topic!r}. Choose one of: {', '.join(SPEC_TOPICS)}")

# DarkBox Foundry v0.3.0 — Verification Evidence

> Python >=3.11 stdlib only (`0` external deps). Private RFC 1918/6598 IPs are omitted here (`scan_secret_hygiene(check_private_ips=True)` clean); `foundry demo` prints live URLs at runtime.

## 0. Uncut Executive Proof (Current Tree)

- **Compile + Full Suite (`0` skipped, `0` failures):** `py_compile` `rc=0` | `unittest discover -s tests -v`:
```text
Ran 78 tests in 16.233s
OK
```
- **Local Docker Container Suite (`tests/test_docker_dual_zone.py`):** `Ran 6 tests in 4.132s — OK` (`python3 -c` in real cached `docker run --rm` containers, NOT live LLMs; separate live `2x agy` run = `~144s`).
- **Docker Zone 1 Probe (`--cap-drop=ALL --security-opt=no-new-privileges --network none`):**
```text
host=9af8a968631d uid=10001(foundry) CapEff=0000000000000000 net=lo profile_entries=0
codex-cli 0.180.0 | 2.1.358 (Claude Code)
```
- **Chromium Non-Loopback LAN DOM (`demo --host 0.0.0.0 --port 8080`, `1440×900` & `390×844`):**
```text
Docker bridge->:8080: GET / 200 (24148B), /api/live 200 (ok=True tools=2/2 score=95.8 arsenal_mount=absent)
desktop [200,200] non_loopback=True overflow=0 clearance=22 historyOverlap=0 expanded=8 overlapPx=0 unobstructed=True errors=[]
mobile  [200,200] non_loopback=True overflow=0 clearance=26 historyOverlap=0 expanded=8 overlapPx=0 unobstructed=True errors=[]
Actions 200 ok: Pause, Resume, + New Project, Create project, Send & Run, Switch Project
```
- **Security & Zero-Leak JSON:** default `/profile` unmounted (`FOUNDRY_OAUTH_MOUNT=denied`) & `/arsenal:ro`; opt-in scratch `promote_clean_tree()` + Layer 1 3-phase Base64/Hex/rev/ROT13/SHA-256 block (`score=0`); `opencode` refused on Zone 2; SHA-256 `ZONE2_READONLY_VIOLATION` guard.
```json
{"clean": true, "hits": []}
```

## 1. Full Verbatim Unit & Integration Suite Output (78/78 OK)

Command: `python3 -m py_compile darkbox_foundry/*.py tests/*.py scripts/*.py && python3 -m unittest discover -s tests -v`

```text
test_all_four_environment_packs_and_example_config_are_valid_and_clean (test_capabilities_env.TestCapabilitiesAndEnvironment.test_all_four_environment_packs_and_example_config_are_valid_and_clean) ... ok
test_discover_capabilities_writes_capability_map_and_redacts_secrets (test_capabilities_env.TestCapabilitiesAndEnvironment.test_discover_capabilities_writes_capability_map_and_redacts_secrets) ... ok
test_environment_docker_flags_gpu_mounts_ports_hosts_env (test_capabilities_env.TestCapabilitiesAndEnvironment.test_environment_docker_flags_gpu_mounts_ports_hosts_env) ... ok
test_environment_local_mode_injects_extra_env_preserves_home (test_capabilities_env.TestCapabilitiesAndEnvironment.test_environment_local_mode_injects_extra_env_preserves_home) ... ok
test_normalize_mount_and_workspace_switch_run_blocks_sibling_traversal (test_capabilities_env.TestCapabilitiesAndEnvironment.test_normalize_mount_and_workspace_switch_run_blocks_sibling_traversal) ... ok
test_probe_tool_online_offline_and_http_fallback (test_capabilities_env.TestCapabilitiesAndEnvironment.test_probe_tool_online_offline_and_http_fallback) ... ok
test_sandbox_loop_generates_capability_map_and_feeds_prompt (test_capabilities_env.TestCapabilitiesAndEnvironment.test_sandbox_loop_generates_capability_map_and_feeds_prompt) ... ok
test_skill_sync_includes_extra_skill_dirs_across_all_vendors (test_capabilities_env.TestCapabilitiesAndEnvironment.test_skill_sync_includes_extra_skill_dirs_across_all_vendors) ... ok
test_cohosted_run_prevents_switching_and_allows_steering (test_demo_http.DemoHTTP.test_cohosted_run_prevents_switching_and_allows_steering) ... ok
test_failed_verification_replaces_old_sample_pass (test_demo_http.DemoHTTP.test_failed_verification_replaces_old_sample_pass) ... ok
test_hud_desktop_and_mobile_labels_and_board_layout_are_consistent (test_demo_http.DemoHTTP.test_hud_desktop_and_mobile_labels_and_board_layout_are_consistent) ... ok
test_hud_html_uses_consistent_online_tool_labels_and_nonblocking_toast (test_demo_http.DemoHTTP.test_hud_html_uses_consistent_online_tool_labels_and_nonblocking_toast) ... ok
test_project_switch_restores_review_and_board (test_demo_http.DemoHTTP.test_project_switch_restores_review_and_board) ... ok
test_sample_code_is_executable_and_review_is_identified (test_demo_http.DemoHTTP.test_sample_code_is_executable_and_review_is_identified) ... ok
test_standalone_hud_requires_two_slots_before_starting_or_archiving (test_demo_http.DemoHTTP.test_standalone_hud_requires_two_slots_before_starting_or_archiving) ... ok
test_all_vendor_adapters_emit_read_only_flags_and_stay_outside_docker_in_zone2 (test_docker_dual_zone.TestDockerDualZone.test_all_vendor_adapters_emit_read_only_flags_and_stay_outside_docker_in_zone2) ... ok
test_docker_refuses_mounting_host_home_directly (test_docker_dual_zone.TestDockerDualZone.test_docker_refuses_mounting_host_home_directly) ... ok
test_docker_sandbox_image_runs_non_root_with_vendor_clis_in_path (test_docker_dual_zone.TestDockerDualZone.test_docker_sandbox_image_runs_non_root_with_vendor_clis_in_path) ... ok
test_real_docker_opt_in_profile_isolation_and_obfuscated_staging_blocked_by_layer1 (test_docker_dual_zone.TestDockerDualZone.test_real_docker_opt_in_profile_isolation_and_obfuscated_staging_blocked_by_layer1) ... ok
test_real_docker_stagnation_auto_stop_and_operator_pause (test_docker_dual_zone.TestDockerDualZone.test_real_docker_stagnation_auto_stop_and_operator_pause) ... ok
test_real_docker_two_slot_dual_zone_collaboration_isolation_and_zone2_judge (test_docker_dual_zone.TestDockerDualZone.test_real_docker_two_slot_dual_zone_collaboration_isolation_and_zone2_judge) ... ok
test_cli_missing_config_returns_clean_json_error_no_traceback (test_doctor_and_cli.TestDoctorAndCliV03.test_cli_missing_config_returns_clean_json_error_no_traceback) ... ok
test_cli_run_enforces_min_2_cli_slots_and_validate_helper (test_doctor_and_cli.TestDoctorAndCliV03.test_cli_run_enforces_min_2_cli_slots_and_validate_helper) ... ok
test_cli_run_with_serve_hosts_live_hud_during_loop_and_cleans_up (test_doctor_and_cli.TestDoctorAndCliV03.test_cli_run_with_serve_hosts_live_hud_during_loop_and_cleans_up) ... ok
test_dockerfile_sandbox_supports_selectable_install_clis (test_doctor_and_cli.TestDoctorAndCliV03.test_dockerfile_sandbox_supports_selectable_install_clis) ... ok
test_doctor_adapts_cli_commands_for_fresh_clone_vs_installed_entrypoint (test_doctor_and_cli.TestDoctorAndCliV03.test_doctor_adapts_cli_commands_for_fresh_clone_vs_installed_entrypoint) ... ok
test_doctor_checks_docker_sandbox_image_status (test_doctor_and_cli.TestDoctorAndCliV03.test_doctor_checks_docker_sandbox_image_status) ... ok
test_doctor_detects_agy_unified_oauth_token_and_docker_blocks_parent_of_home (test_doctor_and_cli.TestDoctorAndCliV03.test_doctor_detects_agy_unified_oauth_token_and_docker_blocks_parent_of_home) ... ok
test_doctor_detects_home_oauth_sessions_for_all_vendors (test_doctor_and_cli.TestDoctorAndCliV03.test_doctor_detects_home_oauth_sessions_for_all_vendors) ... ok
test_doctor_does_not_misclassify_synced_skill_dirs_as_oauth_login (test_doctor_and_cli.TestDoctorAndCliV03.test_doctor_does_not_misclassify_synced_skill_dirs_as_oauth_login) ... ok
test_doctor_enforces_and_advises_min_2_cli_slots_zero_single_and_2x_slots (test_doctor_and_cli.TestDoctorAndCliV03.test_doctor_enforces_and_advises_min_2_cli_slots_zero_single_and_2x_slots) ... ok
test_seed_profiles_copies_only_vendor_oauth_never_ssh_or_aws (test_doctor_and_cli.TestDoctorAndCliV03.test_seed_profiles_copies_only_vendor_oauth_never_ssh_or_aws) ... ok
test_version_bumped_to_0_3_0_and_zero_runtime_deps (test_doctor_and_cli.TestDoctorAndCliV03.test_version_bumped_to_0_3_0_and_zero_runtime_deps) ... ok
test_adapters_build_commands_for_all_vendors (test_foundry.TestDarkBoxFoundry.test_adapters_build_commands_for_all_vendors) ... ok
test_archive_first_never_deletes_prior_runs_and_preserves_arsenal (test_foundry.TestDarkBoxFoundry.test_archive_first_never_deletes_prior_runs_and_preserves_arsenal) ... ok
test_docker_zone1_isolation_wraps_builder_only_with_hardened_flags (test_foundry.TestDarkBoxFoundry.test_docker_zone1_isolation_wraps_builder_only_with_hardened_flags) ... ok
test_doctor_detects_installed_clis_and_generates_valid_toml (test_foundry.TestDarkBoxFoundry.test_doctor_detects_installed_clis_and_generates_valid_toml) ... ok
test_end_to_end_foundry_loop_auto_stops_on_hybrid_judge (test_foundry.TestDarkBoxFoundry.test_end_to_end_foundry_loop_auto_stops_on_hybrid_judge) ... ok
test_live_web_hud_serves_html_api_inject_and_pause (test_foundry.TestDarkBoxFoundry.test_live_web_hud_serves_html_api_inject_and_pause) ... ok
test_parse_judge_json_handles_noisy_prose_and_multiple_objects (test_foundry.TestDarkBoxFoundry.test_parse_judge_json_handles_noisy_prose_and_multiple_objects) ... ok
test_secret_hygiene_blocks_leaked_tokens_and_hybrid_council_quorum (test_foundry.TestDarkBoxFoundry.test_secret_hygiene_blocks_leaked_tokens_and_hybrid_council_quorum) ... ok
test_universal_skill_and_rule_sync (test_foundry.TestDarkBoxFoundry.test_universal_skill_and_rule_sync) ... ok
test_empty_unittest_discovery_is_not_a_pass (test_gate_evidence.GateEvidence.test_empty_unittest_discovery_is_not_a_pass) ... ok
test_failed_peer_blocks_promotion_even_with_successful_verifier (test_gate_evidence.GateEvidence.test_failed_peer_blocks_promotion_even_with_successful_verifier) ... ok
test_private_verdict_keeps_real_exit_and_sanitized_output (test_gate_evidence.GateEvidence.test_private_verdict_keeps_real_exit_and_sanitized_output) ... ok
test_settings_and_empty_auth_files_do_not_supply_second_slot (test_gate_evidence.GateEvidence.test_settings_and_empty_auth_files_do_not_supply_second_slot) ... ok
test_skipped_verification_cannot_earn_full_credit_or_pass_alone (test_gate_evidence.GateEvidence.test_skipped_verification_cannot_earn_full_credit_or_pass_alone) ... ok
test_string_false_cannot_cast_a_yes_vote (test_gate_evidence.GateEvidence.test_string_false_cannot_cast_a_yes_vote) ... ok
test_verbose_test_names_and_exit_code_are_retained (test_gate_evidence.GateEvidence.test_verbose_test_names_and_exit_code_are_retained) ... ok
test_hybrid_judge_includes_capability_map_in_zone2_prompt (test_judge_and_hygiene.TestJudgeAndHygiene.test_hybrid_judge_includes_capability_map_in_zone2_prompt) ... ok
test_layer1_blocks_raw_obfuscated_and_binary_copied_profile_secrets (test_judge_and_hygiene.TestJudgeAndHygiene.test_layer1_blocks_raw_obfuscated_and_binary_copied_profile_secrets) ... ok
test_layer1_blocks_wrapped_base64_split_chunks_gzip_zip_and_redacts_verify_stdout (test_judge_and_hygiene.TestJudgeAndHygiene.test_layer1_blocks_wrapped_base64_split_chunks_gzip_zip_and_redacts_verify_stdout) ... ok
test_layer1_records_verification_evidence_redacts_secrets_and_blocks_unconfigured_final_pass (test_judge_and_hygiene.TestJudgeAndHygiene.test_layer1_records_verification_evidence_redacts_secrets_and_blocks_unconfigured_final_pass) ... ok
test_layer1_scans_shared_arsenal_for_staged_secrets (test_judge_and_hygiene.TestJudgeAndHygiene.test_layer1_scans_shared_arsenal_for_staged_secrets) ... ok
test_layer1_verify_cmd_handles_missing_binary_and_timeout_gracefully (test_judge_and_hygiene.TestJudgeAndHygiene.test_layer1_verify_cmd_handles_missing_binary_and_timeout_gracefully) ... ok
test_public_ship_comms_hygiene_and_embedded_hud_assets (test_judge_and_hygiene.TestJudgeAndHygiene.test_public_ship_comms_hygiene_and_embedded_hud_assets) ... ok
test_repository_itself_passes_zero_leak_hygiene (test_judge_and_hygiene.TestJudgeAndHygiene.test_repository_itself_passes_zero_leak_hygiene) ... ok
test_secret_hygiene_blocks_extended_tokens_and_skips_binaries (test_judge_and_hygiene.TestJudgeAndHygiene.test_secret_hygiene_blocks_extended_tokens_and_skips_binaries) ... ok
test_secret_hygiene_blocks_private_lan_and_cgnat_ips (test_judge_and_hygiene.TestJudgeAndHygiene.test_secret_hygiene_blocks_private_lan_and_cgnat_ips) ... ok
test_zone2_host_guard_blocks_workspace_mutation_during_readonly_audit (test_judge_and_hygiene.TestJudgeAndHygiene.test_zone2_host_guard_blocks_workspace_mutation_during_readonly_audit) ... ok
test_zone2_refuses_opencode_judge_fail_closed_and_doctor_never_assigns_it (test_judge_and_hygiene.TestJudgeAndHygiene.test_zone2_refuses_opencode_judge_fail_closed_and_doctor_never_assigns_it) ... ok
test_default_docker_is_fail_closed_no_network_no_profile_ro_arsenal (test_oauth_egress_policy.TestOauthEgressPolicy.test_default_docker_is_fail_closed_no_network_no_profile_ro_arsenal) ... ok
test_local_backend_is_described_as_host_shared (test_oauth_egress_policy.TestOauthEgressPolicy.test_local_backend_is_described_as_host_shared) ... ok
test_network_none_docs_and_notes_disclose_fail_closed_and_opt_in_risks (test_oauth_egress_policy.TestOauthEgressPolicy.test_network_none_docs_and_notes_disclose_fail_closed_and_opt_in_risks) ... ok
test_open_network_omits_profile_until_egress_is_explicit (test_oauth_egress_policy.TestOauthEgressPolicy.test_open_network_omits_profile_until_egress_is_explicit) ... ok
test_opencode_refused_in_zone2_read_only_mode (test_oauth_egress_policy.TestOauthEgressPolicy.test_opencode_refused_in_zone2_read_only_mode) ... ok
test_promote_clean_tree_drops_raw_and_encoded_profile_bytes (test_oauth_egress_policy.TestOauthEgressPolicy.test_promote_clean_tree_drops_raw_and_encoded_profile_bytes) ... ok
test_promote_clean_tree_preserves_parallel_peer_edits_via_baseline_hashes (test_oauth_egress_policy.TestOauthEgressPolicy.test_promote_clean_tree_preserves_parallel_peer_edits_via_baseline_hashes) ... ok
test_existing_rules_and_skills_survive_and_docker_copies_are_portable (test_profile_sync.ProfileSync.test_existing_rules_and_skills_survive_and_docker_copies_are_portable) ... ok
test_all_shipped_packs_parse_and_merge_via_load_config (test_release_v03_audit.TestReleaseV03Audit.test_all_shipped_packs_parse_and_merge_via_load_config) ... ok
test_cli_subcommands_and_flags_exist (test_release_v03_audit.TestReleaseV03Audit.test_cli_subcommands_and_flags_exist) ... ok
test_demo_workspace_and_live_hud_expose_capabilities_and_3vendor_council (test_release_v03_audit.TestReleaseV03Audit.test_demo_workspace_and_live_hud_expose_capabilities_and_3vendor_council) ... ok
test_hud_external_running_event_blocks_concurrent_project_mutations (test_release_v03_audit.TestReleaseV03Audit.test_hud_external_running_event_blocks_concurrent_project_mutations) ... ok
test_readme_sections_and_repo_zero_leak_hygiene (test_release_v03_audit.TestReleaseV03Audit.test_readme_sections_and_repo_zero_leak_hygiene) ... ok
test_version_030_parity_and_zero_runtime_deps (test_release_v03_audit.TestReleaseV03Audit.test_version_030_parity_and_zero_runtime_deps) ... ok
test_workspace_switch_run_blocks_dot_and_sibling_traversal_and_handles_collisions (test_release_v03_audit.TestReleaseV03Audit.test_workspace_switch_run_blocks_dot_and_sibling_traversal_and_handles_collisions) ... ok
test_external_project_finds_pack_rules_and_skill (test_starter_assets.StarterAssets.test_external_project_finds_pack_rules_and_skill) ... ok
test_project_overrides_win_and_missing_custom_paths_stay_explicit (test_starter_assets.StarterAssets.test_project_overrides_win_and_missing_custom_paths_stay_explicit) ... ok

----------------------------------------------------------------------
Ran 78 tests in 16.233s

OK
```

## 2. Outside-In LAN Real-DOM Playwright & Live HTTP Verification (`:8080`)

### 2.1 Live HTTP Status & Headers (`python3 -m darkbox_foundry.cli demo --host 0.0.0.0 --port 8080`)

```http
GET / HTTP/1.0 200 OK
Server: BaseHTTP/0.6 Python/3.12.3
X-Content-Type-Options: nosniff
Cache-Control: no-store
Content-Type: text/html; charset=utf-8
Content-Length: 23995

GET /api/live HTTP/1.0 200 OK
Server: BaseHTTP/0.6 Python/3.12.3
X-Content-Type-Options: nosniff
Cache-Control: no-store
Content-Type: application/json; charset=utf-8
Content-Length: 5076
```

Observed `/api/live` JSON payload excerpt:

```json
{
  "ok": true,
  "name": "DarkBox Foundry",
  "backend": "demo",
  "paused": false,
  "running": false,
  "files": ["CAPABILITY_MAP.md", "test_pulse.py", "BOARD.md", "pulse.py"],
  "latest_verdict": {
    "mode": "council",
    "demo": true,
    "final_pass": true,
    "final_score": 95.8,
    "layer1": {"score": 100, "pass": true, "checks": {"verify_cmd_pass": true, "secret_hygiene_clean": true}},
    "layer2": {"avg_score": 94, "pass_votes": 3, "judges_total": 3, "judges_ok": 3, "quorum_needed": 2, "blockers": []}
  },
  "capabilities": {
    "tools_online": 2,
    "tools_total": 2,
    "toolchains_count": 16,
    "tools": [
      {"name": "Python", "kind": "cli", "description": "Run the availability tests", "status": "online"},
      {"name": "Git", "kind": "cli", "description": "Track workspace changes", "status": "online"}
    ],
    "environment": {"gpu": false}
  }
}
```

### 2.2 Real-DOM Playwright Click, Scroll & Cross-Namespace Verification on Non-Loopback LAN Interface (`enp0s2`)

Executed `scripts/check_demo.py http://<VM_LAN_IP>:8080/ /workspace/evidence/r004-lan-dom` using Chromium `161.0.8219.4` (real user clicks, sequential keyboard typing, full 8-message board expansion & scroll occlusion checks, and response assertions on BOTH Desktop `1440×900` and Mobile `390×844`), plus cross-namespace verification from an isolated Docker bridge container reaching `http://<VM_LAN_IP>:8080/` (`root_http=200`, `live_http=200`, `tools_online="2/2"`, `verdict_score=95.8`):

```text
desktop [200, 200] {'overflow': 0, 'historyTop': 720.875, 'historyBottom': 758.875, 'lastMsgBottom': 698.875, 'clearance': 22, 'historyOverlap': 0, 'clipped': []} ['Pause', 'Resume', '+ New Project', 'Create project', 'Send & Run', 'Switch Project'] errors []
mobile [200, 200] {'overflow': 0, 'historyTop': 711.84375, 'historyBottom': 751.84375, 'lastMsgBottom': 685.84375, 'clearance': 26, 'historyOverlap': 0, 'clipped': []} ['Pause', 'Resume', '+ New Project', 'Create project', 'Send & Run', 'Switch Project'] errors []
```

Verified unified metric scope labels across BOTH Desktop and Mobile DOM (zero `2/2 declared` vs `2/2 online` mismatch):
- Mobile quick summary (`#quickTools`): **`2/2 online`**
- Desktop & Mobile card header (`#toolStat`): **`Declared tools · 2/2 online`**
- Host toolchains (`#chainStat`): **`16 toolchains found on the host PATH`**
- Shared Arsenal (`#arsenalStat`): **`$EVO_ARSENAL · bin/ 0 · lib/ 0 · skills/ 0`**

Verified full Live Board expansion & scrolling with zero overlap (`elementFromPoint` confirmed `lastMsgUnobstructed: true` on both viewports):
- **Desktop `1440×900` expanded (`scrollY=505`):** `count=8`, `overflow=0`, `clipped=[]`, `maxMsgBottom=649.8125`, `historyTop=671.8125`, `overlapPx=0`, `lastMsgUnobstructed=true` (oldest `Round 000 System` message fully readable above `Show latest 4 messages`).
- **Mobile `390×844` expanded (`scrollY=895`):** `count=8`, `overflow=0`, `clipped=[]`, `maxMsgBottom=519.796875`, `historyTop=545.796875`, `overlapPx=0`, `lastMsgUnobstructed=true` (oldest `Round 000 System` message fully readable above `Show latest 3 messages`).

Verified per-action real DOM + HTTP `200` state transitions (Desktop `1440×900` / Mobile `390×844`):

| Action (Real DOM Click/Type) | Endpoint | HTTP | Observed JSON Response | Observed DOM State |
|---|---|---:|---|---|
| `Pause` (`#pauseBtn`) | `POST /api/toggle-pause` | `200` | `{"ok": true, "paused": true}` | `#statusPill` -> `Paused` (`70ms` / `52ms`) |
| `Resume` (`#pauseBtn`) | `POST /api/toggle-pause` | `200` | `{"ok": true, "paused": false}` | `#statusPill` -> `Ready` (`68ms` / `58ms`) |
| `+ New Project` -> type title -> `Create project` | `POST /api/new-project` | `200` | `{"ok": true, "archived_to": "..._pulse_monitor", "engine_started": false}` | `#foundryName` -> `Browser check desktop` / `Browser check mobile` (`132ms` / `103ms`) |
| Type `"Check redirects and empty windows"` into `#humanInput` -> `Send & Run` | `POST /api/inject` | `200` | `{"ok": true, "engine_started": true}` | `#boardPane` renders typed instruction, `Demo round received` across all 3 peers, and `Gate verdict — Round 001` (`60ms` / `66ms`) |
| Select archived `Pulse Monitor` in `#runSelect` -> `Switch Project` | `POST /api/switch-run` | `200` | `{"ok": true, "activated": "..._pulse_monitor"}` | `#foundryName` -> `Pulse Monitor`, `#councilBox` -> `95.8`, `pulse.py` visible (`98ms` / `90ms`) |

Screenshots from the LAN demo, visually verified via `read_file` and matched to the distributed PNGs by SHA256:
- `docs/assets/foundry-hud-desktop.png` (`1440×900`, SHA256 `a788789457345f8c60b19bc302dcc62417ba311ba1766b9067c07a58a6fe7d36`)
- `docs/assets/foundry-hud-mobile.png` (`390×844`, SHA256 `c3ebc238950d71ea8132ad8a43c1835798b39c9e04e55f36d449ecf58f8a0f89`)
- Expanded-board proofs saved in `/workspace/screenshots/`: `foundry-hud-desktop-expanded-1440x900.png` (`4f6403a46014a53cda2efa8c48fc2f1ef69c58728d2cee3cff0bc04e34b1e906`) and `foundry-hud-mobile-expanded-390x844.png` (`a56f37b2f8548b0ea0b4d92be0a341feaad603e500674476137eae925fe1fda3`).

---

## 3. Real Docker Zone 1 (2-Slot) + Independent Zone 2 Execution Proof

### 3.1 Real Sandbox Image Non-Root & Vendor CLI Probe

```bash
docker run --rm --init --cap-drop=ALL --security-opt=no-new-privileges --network none \
  darkbox-foundry-sandbox:latest sh -c 'echo "uid=$(id -u) gid=$(id -g)"; command -v codex; codex --version; command -v claude; claude --version'
```

Observed output (`rc=0`):

```text
uid=10001 gid=10001
/usr/local/bin/codex
codex-cli 0.180.0
/usr/local/bin/claude
2.1.358 (Claude Code)
```

### 3.2 Real 2-Slot Docker Zone 1 Collaboration, Isolation & Zone 2 Judge (`tests/test_docker_dual_zone.py`)

Executed via the real `run_agent_local` executor (zero mocked executor) in `test_real_docker_two_slot_dual_zone_collaboration_isolation_and_zone2_judge`:
- Launched **2 separate Docker Zone 1 containers** (`Agent-Slot-1` and `Agent-Slot-2`) on `darkbox-foundry-sandbox:latest` with `--cap-drop=ALL --security-opt=no-new-privileges --network none` and separate `/profile:ro` directories.
- Each container asserted `os.geteuid() != 0` (`uid=10001`), verified its own `/profile` token was present while the peer's `/profile` token was absent (cross-slot profile isolation), and verified the host Zone 2 `ops_room_dir` sentinel file did **not** exist inside Zone 1.
- `Agent-Slot-1` created `/workspace/peer_math.py`; `Agent-Slot-2` created `/workspace/test_peer_math.py`; both wrote round inboxes merged into `BOARD.md` and git-committed by `sandbox.py`.
- Independent **Zone 2 (`judge.py`)** ran on the host outside Docker (`read_only=True`, `cwd=ops_room_dir`):
  - Layer 1 ran `python3 -m unittest discover -v` inside workspace -> `exit_code=0`, `status="passed"`, `secret_hygiene_clean=True`, `builders_ready=True`, retaining verbatim test names (`test_add`, `OK`).
  - Layer 2 executed 2 independent Zone 2 Judges -> `pass_votes=2/2`, `final_pass=True`, `final_score=95.8/100`, `stop_reason="HYBRID_JUDGE_PASSED(score=95.8,round=1)"`.

### 3.3 Real 2-Slot Authenticated `agy` Docker Zone 1 + Independent Zone 2 `Judge-AGY` Run (`HYBRID_JUDGE_PASSED`)

Executed end-to-end via `python3 -m darkbox_foundry.cli -c foundry.toml run --mission-file mission.md --verify-cmd "python3 -m unittest discover -v" --max-rounds 2` with `backend = "docker"`, `docker_network = "bridge"`, `allow_oauth_egress = true`, read-only `/usr/local/bin/agy:/usr/local/bin/agy:ro`, two isolated `2x agy` Zone 1 containers (`Agent-AGY-1`, `Agent-AGY-2`), and an independent host-side Zone 2 `Judge-AGY` (`read_only=True`, `--mode plan`, `cwd=ops_room_dir`):

- **Zone 1 Container Isolation Verified Inside Both Live Slots:**
  - `id`: `uid=10001(foundry) gid=10001(foundry) groups=10001(foundry)`
  - `grep CapEff /proc/self/status`: `CapEff: 0000000000000000`
  - `touch /profile/.ro_test`: `Read-only file system` (confirming `/profile:ro`)
  - `~/.ssh` and `~/.aws`: absent (`No such file or directory`)
- **Peer Collaboration & Per-Round Git Commit (`code_changes = 3`):**
  - `Agent-AGY-1` (`rc=0`, `41.92s`) implemented `/workspace/calc.py`; `Agent-AGY-2` (`rc=0`, `44.17s`) implemented `/workspace/test_calc.py` and cross-verified `calc.py`; both inboxes merged into `BOARD.md` and committed (`round 001`, 8 files changed, 140 insertions).
- **Independent Zone 2 Hybrid Verdict (`HYBRID_JUDGE_PASSED(score=95.8,round=1)`):**
  - **Layer 1:** `score=100`, `secret_hygiene_clean=true`, `builders_ready=true`, `verification.status="passed"`, `verification.exit_code=0`, `Ran 3 tests in 0.000s / OK` (`test_add`, `test_safe_div`, `test_safe_div_zero`).
  - **Layer 2 (`Judge-AGY`, host-side `--mode plan`, `rc=0`, `35.14s`):** `pass=true`, `score=94`, `blockers=[]` (independently audited `calc.py`, `test_calc.py`, `BOARD.md`, and container isolation outputs).

Verbatim Zone 2 verdict excerpt (`/workspace/evidence/r003-agent01/verdict_council.json` + Round 004 reproduction `/workspace/evidence/r004-agent04/live_2x_agy_dual_zone.json` at `2026-12-30 04:45:10` with `Agent-AGY-1` `53.78s`, `Agent-AGY-2` `60.09s`, `Judge-AGY` `29.86s`, `adder.py` + `test_adder.py` `Ran 3 tests in 0.000s — OK`, `HYBRID_JUDGE_PASSED(score=95.8,round=1)`):

```json
{
  "stop_reason": "HYBRID_JUDGE_PASSED(score=95.8,round=1)",
  "rounds_completed": 1,
  "builders": [
    {"agent": "Agent-AGY-1", "adapter": "agy", "ok": true, "rc": 0, "elapsed_sec": 41.92},
    {"agent": "Agent-AGY-2", "adapter": "agy", "ok": true, "rc": 0, "elapsed_sec": 44.17}
  ],
  "layer1": {"pass": true, "score": 100, "verification": {"status": "passed", "exit_code": 0}},
  "layer2": {"judges_ok": 1, "pass_votes": 1, "avg_score": 94.0, "blockers": []},
  "final_pass": true,
  "final_score": 95.8
}
```

### 3.4 Real Docker Stagnation Auto-Stop & Operator Pause (`test_real_docker_stagnation_auto_stop_and_operator_pause`)

Verified via real `run_agent_local` Docker Zone 1 containers (`--network none`, `stagnation_limit=2`, `max_rounds=4`) when both peers produce `0` substantive code changes across two consecutive rounds and Zone 2 rejects the stagnant workspace (`score=40, pass=False`):
- Loop stops early at Round 2 (never burning Rounds 3–4): `rounds_completed=2`, `code_changes=[0, 0]`, `stop_reason="STAGNATION_AUTO_STOP(2_empty_rounds,round=2)"` (full verbatim telemetry saved in `/workspace/evidence/r004-agent04/docker_stagnation_auto_stop.json`).
- Setting `ops_room_dir / "PAUSE_FOUNDRY"` halts before Round 1: `rounds_completed=0`, `stop_reason="PAUSED_BY_OPERATOR(round=1)"`.
- Staging a synthetic secret into shared writable `arsenal_dir` is also deterministically caught by Layer 1 (`test_layer1_scans_shared_arsenal_for_staged_secrets`: `secret_hygiene_clean=False`, hit `github_token:arsenal/staged_leak.txt`, `layer2.reason="layer1_failed"`).

> **Multi-Vendor Account Note:** This isolated VM had 1 live OAuth account (`agy`), so the live run above verified the documented **`2x agy`** two-slot mode in separate `/profile:ro` directories alongside the offline 2-container Docker tests (`HYBRID_JUDGE_PASSED`, `STAGNATION_AUTO_STOP`, and `PAUSED_BY_OPERATOR`) in `tests/test_docker_dual_zone.py`. Cross-vendor two-account runs (`codex + claude`, `agy + codex`, `codex + grok`) use the same `run_foundry_loop` path on an operator host with 2 signed-in vendor CLIs.

---

## 4. Auditable Implementation Source Excerpts (`adapters.py`, `sandbox.py`, `judge.py`)

### 4.1 `darkbox_foundry/adapters.py` — Fail-Closed Docker Network, OAuth Mount Policy & Zone 2 Read-Only Flags

Lines 68–269 (`normalize_docker_network`, `oauth_mount_mode`, host `$HOME` refusal, Docker wrapper, vendor read-only flags):

```python
def normalize_docker_network(docker_network: Optional[str]) -> str:
    """Default is `none` (no egress). An empty value does not fall open to bridge."""
    raw = "" if docker_network is None else str(docker_network).strip().lower()
    return raw or "none"

def oauth_mount_mode(docker_network: Optional[str], allow_oauth_egress: bool) -> str:
    """`ro` mounts the profile read-only. `denied` leaves it off the container."""
    if normalize_docker_network(docker_network) == "none" or allow_oauth_egress:
        return "ro"
    return "denied"

# Inside build_command_and_env():
use_docker = (backend.strip().lower() == "docker" and not read_only)
home_res = pathlib.Path.home().resolve()
if use_docker and (prof == home_res or home_res.is_relative_to(prof)):
    raise ValueError(
        "Refusing to mount host $HOME (or a parent directory containing $HOME) directly into Docker Zone 1 `/profile` ..."
    )

network = normalize_docker_network(docker_network)
mount_oauth = oauth_mount_mode(network, allow_oauth_egress) == "ro"
dcmd = [
    "docker", "run", "--rm", "--init",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    "--network", network,
    "-w", "/workspace",
    "-v", f"{cwd.resolve()}:/workspace",
]
if mount_oauth:
    dcmd.extend(["-v", f"{prof}:/profile:ro", "-e", "HOME=/profile"])
    if allow_oauth_egress and network != "none":
        dcmd.extend(["-e", "FOUNDRY_OAUTH_EGRESS=opt-in"])
else:
    dcmd.extend(["-e", "HOME=/tmp/foundry-no-oauth", "-e", "FOUNDRY_OAUTH_MOUNT=denied"])

# Vendor Zone 2 read-only flags (when read_only=True, use_docker is False):
# codex:  ["-c", 'approval_policy="never"', "-s", "read-only"]
# grok:   ["--permission-mode", "plan"]
# claude: ["--permission-mode", "plan"]
# agy:    ["--mode", "plan"]
```

### 4.2 `darkbox_foundry/sandbox.py` — Parallel Zone 1 Rounds & Independent Zone 2 Invocation

Lines 140–232 (`run_foundry_loop`):

```python
def _invoke(idx: int, spec: AgentSpec) -> Dict[str, Any]:
    ...
    exec_kwargs = {"read_only": False, "arsenal_dir": arsenal_dir, "timeout_sec": round_timeout_sec}
    if executor is run_agent_local:
        exec_kwargs.update({
            "backend": backend,
            "docker_image": docker_image,
            "docker_network": docker_network,
            "allow_oauth_egress": allow_oauth_egress,
            "env_config": eff_env_cfg,
            "config_dir": config_dir,
        })
    res = executor(spec, prompt, workspace_dir, **exec_kwargs)
    ...

with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, len(builders))) as ex:
    futs = [ex.submit(_invoke, i, spec) for i, spec in enumerate(builders)]
    for fut in concurrent.futures.as_completed(futs):
        turn_results.append(fut.result())

merge_res = merge_inbox_and_commit(workspace_dir, rnd)
sync_all_profiles([*builders, *judges], rules_file=rules_file, skill_roots=skill_roots,
                  extra_skill_dirs=eff_env_cfg.extra_skill_dirs, base_dir=config_dir,
                  portable=backend == "docker")

judge_res = run_hybrid_judge(
    workspace_dir, ops_room_dir, judges,
    verify_cmd=verify_cmd, pass_threshold=pass_threshold, mode=jmode,
    arsenal_dir=arsenal_dir, executor=executor,
    builder_results=turn_results, demo=backend == "demo",
)
```

### 4.3 `darkbox_foundry/judge.py` — Layer 1 Verbatim Evidence Capture & Zone 2 Read-Only Council

Lines 87–318 (`_safe_output`, `run_layer1_checks`, `parse_judge_json`, `run_hybrid_judge`):

```python
def _safe_output(text: str) -> str:
    """Filter known secrets and private addresses before publishing verification logs."""
    for _, pattern in SECRET_PATTERNS + PRIVATE_IP_PATTERNS:
        text = pattern.sub("[redacted]", text)
    return text

# Inside run_layer1_checks():
empty_suite = bool(re.search(r"^Ran 0 tests? in ", proc.stderr, re.MULTILINE))
verify_ok = proc.returncode == 0 and not empty_suite
status = "no_tests" if empty_suite else "passed" if verify_ok else "failed"
evidence.update(
    status=status,
    exit_code=proc.returncode,
    stdout=_safe_output(proc.stdout)[-16384:],
    stderr=_safe_output(proc.stderr)[-16384:],
)
# Unconfigured verify_cmd yields score=50 (not 100) and cannot final_pass alone.

# Inside parse_judge_json():
if isinstance(obj, dict) and type(obj.get("pass")) is bool and type(obj.get("score")) in (int, float):
    return {"pass": obj["pass"], "score": max(0, min(100, int(obj.get("score", 0)))), ...}

# Inside run_hybrid_judge():
if builder_results is not None:
    l1["builders"] = sorted(builder_results, key=lambda r: r["agent"])
    successful = {r["agent"] for r in builder_results if r["ok"] and r["rc"] == 0}
    peers_ok = len(successful) >= (1 if len(builder_results) == 1 else 2)
    l1["checks"]["builders_ready"] = peers_ok
    if not peers_ok:
        l1["pass"] = False
        l1["score"] = 0

# Zone 2 Judges execute on host in ops_room_dir (outside workspace_dir) with read_only=True:
res = executor(spec, prompt, ops_room_dir, read_only=True, images=imgs, arsenal_dir=arsenal_dir, timeout_sec=240)
provisional = builder_results is not None and len(selected) < len(judges)
final_pass = bool(not provisional and l1["pass"] and sum(passes) >= quorum and avg_ai >= pass_threshold)
```

---

## 5. Zero-Leak Secret & Private-IP Hygiene Scan

Executed `scan_secret_hygiene(Path("/workspace/darkbox-foundry"), check_private_ips=True)` (enforced in `test_repository_itself_passes_zero_leak_hygiene`):
- Result: **`{"clean": true, "hits": []}`** (`0` private keys, `0` API/GitHub/AWS/Slack/Google tokens, `0` private RFC 1918 / RFC 6598 IPv4 addresses, `0` personal email leaks).

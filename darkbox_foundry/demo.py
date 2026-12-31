"""Disposable, credential-free tour. All Council scores here are illustrative."""
from __future__ import annotations

import json
import os
import socket
import sys
import time
from pathlib import Path
import tempfile

from .capabilities import ToolSpec, discover_capabilities, write_capability_map
from .adapters import AgentSpec, ExecResult
from .web import create_hud_server
from .hud_address import hud_url
from .workspace import init_workspace

SAMPLE = '''"""Compute a service's availability from chronological HTTP results."""

def availability(status_codes):
    codes = list(status_codes)
    if not codes:
        return None
    return round(100 * sum(200 <= code < 400 for code in codes) / len(codes), 2)
'''

SAMPLE_TEST = '''import unittest
from pulse import availability


class TestAvailability(unittest.TestCase):
    def test_empty(self):
        self.assertIsNone(availability([]))

    def test_redirects_and_failures(self):
        self.assertEqual(availability([200, 302, 503, 200]), 75)
'''

BOARD = """
## [HUMAN OPERATOR — 14:02]
Build a small uptime monitor. Count redirects as healthy and show an empty state when there are no samples.

## [Round 001 — 14:04]
### Agent-Codex
Added the availability calculation in `pulse.py`. Each probe contributes one status code to the rolling window.
### Agent-Claude
Found an edge case in the first window. Returning zero before the first probe would trigger a false alarm.

## [Round 002 — 14:09]
### Agent-Grok
3 of 4 probes passed (75% availability).
### Agent-Claude
Added tests for redirects and empty windows. Both pass.
### Agent-Codex
`availability()` now returns `None` until the first probe, preventing a false outage alert.

## [HOST GATE VERDICT — 14:10]
All three judges approved the sample.
"""

REVIEWS = (
    ("Codex", "Code", 96, "Handles an empty sample window."),
    ("Claude", "Product", 94, "No false outage before the first probe."),
    ("Grok", "Tests", 92, "Redirect and failure cases covered."),
)


def demo_turn(spec: AgentSpec, prompt: str, cwd: Path, **options) -> ExecResult:
    """Preview a round without invoking models, shell commands or user code."""
    # Evidence capture holds Running long enough for one HUD poll. Unset in normal use.
    raw_delay = os.environ.get("FOUNDRY_DEMO_TURN_DELAY", "")
    if raw_delay:
        try:
            delay_val = float(raw_delay)
        except ValueError:
            delay_val = 0.0
        if delay_val > 0.0:
            time.sleep(min(delay_val, 3.0))
    if options.get("read_only"):
        sample = {name.lower(): (score, summary) for name, _focus, score, summary in REVIEWS}
        score, summary = sample.get(spec.adapter.strip().lower(), (92, "Sample review."))
        text = json.dumps({
            "pass": True,
            "score": score,
            "blockers": [],
            "strengths": ["sample review"],
            "summary": f"{summary} Sample review only. No live model was called.",
        })
    else:
        text = "Demo round received. No vendor CLI ran and no source files were modified."
    return ExecResult(True, 0, text, "", 0.0, False, [])


def prepare_demo(root: Path) -> dict:
    paths = dict(workspace_dir=root / "workspace", runs_archive_dir=root / "runs",
                 arsenal_dir=root / "arsenal", ops_room_dir=root / "ops")
    ws = paths["workspace_dir"]
    archived = paths["runs_archive_dir"] / "Status_page"
    init_workspace(archived, paths["runs_archive_dir"], paths["arsenal_dir"],
                   run_title="Status page", agent_count=3)
    (archived / "index.html").write_text(
        '<!doctype html><title>Service health</title><h1>Awaiting first probe</h1>\n', encoding="utf-8"
    )
    init_workspace(ws, paths["runs_archive_dir"], paths["arsenal_dir"],
                   run_title="Pulse Monitor", agent_count=3)
    with (ws / "BOARD.md").open("a", encoding="utf-8") as board:
        board.write(BOARD)
    (ws / "pulse.py").write_text(SAMPLE, encoding="utf-8")
    (ws / "test_pulse.py").write_text(SAMPLE_TEST, encoding="utf-8")
    (ws / "pulse.png").write_bytes(Path(__file__).with_name("pulse.png").read_bytes())
    tools = [
        ToolSpec("Python", check_cmd="python3 -I --version", description="Run the availability tests"),
        ToolSpec("Git", check_cmd="git --version", description="Track workspace changes"),
    ]
    capabilities = discover_capabilities(workspace_dir=ws, arsenal_dir=paths["arsenal_dir"],
                                         tools=tools, probe_versions=False)
    write_capability_map(ws, capabilities)
    write_capability_map(archived, capabilities)
    builders, judges, votes = [], [], []
    for vendor, focus, score, summary in REVIEWS:
        adapter = vendor.lower()
        profile = str(root / "profiles" / adapter)
        builders.append(AgentSpec("Agent-" + vendor, adapter, profile, model="Demo"))
        judge = AgentSpec("Judge-" + vendor, adapter, profile + "-judge", model="Demo", focus=focus)
        judges.append(judge)
        votes.append({"judge": judge.id, "adapter": adapter, "model": judge.model, "ok": True,
                      "verdict": {"pass": True, "score": score, "summary": summary, "blockers": []}})
    verdict = {"mode": "council", "demo": True, "final_pass": True, "final_score": 95.8,
               "layer1": {"score": 100, "pass": True, "checks": {"verify_cmd_pass": True, "secret_hygiene_clean": True}},
               "layer2": {"avg_score": 94, "pass_votes": 3, "judges_total": 3, "judges_ok": 3,
                          "quorum_needed": 2, "judges": votes, "blockers": []}}
    out = paths["ops_room_dir"] / "verdicts"
    out.mkdir(parents=True)
    (out / "verdict_000_sample.json").write_text(json.dumps(verdict, indent=2), encoding="utf-8")
    return dict(**paths, tools=tools, builders=builders, judges=judges, executor=demo_turn, backend="demo", name="DarkBox Foundry")


def _advertised_urls(host: str, port: int) -> list[str]:
    """URLs a browser can open. Runtime only. Do not write the addresses into the repo."""
    urls = [hud_url(host, port) + "/"]
    # Keep automatically discovered private addresses out of redirected logs.
    if host not in ("0.0.0.0", "") or not sys.stdout.isatty():
        return urls
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("192.0.2.1", 9))
        ip = sock.getsockname()[0]
    except OSError:
        ip = ""
    finally:
        sock.close()
    if ip and not ip.startswith("127."):
        urls.append(f"http://{ip}:{port}/")
    return urls


def serve_demo(host: str, port: int, mcp_token: str | None = None) -> int:
    with tempfile.TemporaryDirectory(prefix="foundry-demo-") as temp:
        options = prepare_demo(Path(temp))
        with create_hud_server(host=host, port=port, mcp_token=mcp_token, **options) as server:
            bound = server.server_address[1]
            urls = ", ".join(_advertised_urls(host, bound))
            print(f"Foundry demo (sample reviews, no AI) listening on {host}:{bound}", flush=True)
            print(f"Open: {urls}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    return 0

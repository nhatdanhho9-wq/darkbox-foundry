"""Shared CLI and HUD release contract."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import tomllib
import unittest
from urllib.request import urlopen

from darkbox_foundry import __version__
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.judge import DEFAULT_JUDGE_TIMEOUT_SEC
from darkbox_foundry.web import create_hud_server

ROOT = Path(__file__).resolve().parents[1]


class ReleaseContract(unittest.TestCase):
    def test_council_defaults(self):
        self.assertEqual(__version__, "0.4.7")
        example = tomllib.loads((ROOT / "foundry.example.toml").read_text(encoding="utf-8"))
        self.assertEqual(DEFAULT_JUDGE_TIMEOUT_SEC, 960)
        self.assertEqual(example["foundry"]["judge_timeout_sec"], DEFAULT_JUDGE_TIMEOUT_SEC)
        grok = next(j for j in example["judges"] if j["id"] == "Judge-Grok")
        self.assertEqual(grok["reasoning_effort"], "high")

    def test_stdio_from_unrelated_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            opts = prepare_demo(root / "demo")
            with create_hud_server(host="127.0.0.1", port=0, **opts) as server:
                worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
                worker.start()
                try:
                    with urlopen(f"http://127.0.0.1:{server.server_port}/api/live", timeout=8) as response:
                        entry = json.load(response)["mcp_stdio"]
                finally:
                    server.shutdown()
                    worker.join(5)
            self.assertEqual(entry["command"], sys.executable)
            self.assertIn("--demo", entry["args"])
            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            req = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                              "clientInfo": {"name": "trial", "version": "1"}}}
            proc = subprocess.run([entry["command"], *entry["args"]], cwd=root,
                                  input=json.dumps(req) + "\n", env={**env, **entry.get("env", {})},
                                  timeout=20, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["result"]["serverInfo"]["version"], __version__)

    def test_cli_and_hud_live_config_match(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            opts = prepare_demo(root / "demo")
            opts["backend"] = "local"
            cfg = root / "custom name.toml"
            cfg.write_text('[foundry]\nbackend="local"\n')
            opts["config_path"] = cfg
            with create_hud_server(host="127.0.0.1", port=0, **opts) as server:
                worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
                worker.start()
                try:
                    with urlopen(f"http://127.0.0.1:{server.server_port}/api/live", timeout=8) as response:
                        entry = json.load(response)["mcp_stdio"]
                finally:
                    server.shutdown()
                    worker.join(5)
            cli = subprocess.check_output([sys.executable, "-m", "darkbox_foundry.cli", "mcp",
                                           "--config", str(cfg), "--print-config"], cwd=ROOT, timeout=10)
            self.assertEqual(entry, json.loads(cli)["mcpServers"]["darkbox"])
            self.assertIn(str(cfg.resolve()), entry["args"])

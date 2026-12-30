"""Exercise portable pack probes and device scoping without requiring hardware."""

import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from darkbox_foundry import capabilities as caps
from darkbox_foundry.adapters import AgentSpec, build_command_and_env

PACKS = pathlib.Path(__file__).resolve().parents[1] / "packs"


class PackTests(unittest.TestCase):
    def test_no_shell_pipeline_or_curl_dependency(self):
        for name in ("mobile-adb", "gpu-ml"):
            pack = caps.load_pack_file(PACKS / f"{name}.toml")
            for spec in caps.parse_tool_specs(pack):
                with self.subTest(name=spec.name):
                    self.assertNotIn("|", spec.check_cmd)
                    self.assertNotIn("curl ", spec.check_cmd)
                    if spec.kind == "http":
                        self.assertEqual(spec.check_cmd, "")
                        self.assertTrue(spec.endpoint.startswith("http://"))

    def test_playbook_does_not_reintroduce_usb_bus_or_adb_publish(self):
        playbook = (PACKS.parent / "AI_BOOTSTRAP_PLAYBOOK.md").read_text(encoding="utf-8")
        self.assertNotIn("/dev/bus/usb", playbook)
        self.assertNotIn("5037:5037", playbook)
        self.assertIn("extra_devices", playbook)
        for name in ("mobile-adb.toml", "gpu-ml.toml"):
            text = (PACKS / name).read_text(encoding="utf-8")
            self.assertNotIn("/dev/bus/usb", text)
            self.assertNotIn("5037:5037", text)
            self.assertNotIn("| grep", text)
            self.assertNotIn("| head", text)

    def test_mobile_host_probe_keeps_local_adb_server(self):
        cfg = caps.parse_environment_config(caps.load_pack_file(PACKS / "mobile-adb.toml"))
        self.assertFalse(cfg.extra_devices or cfg.extra_mounts)
        self.assertNotIn("ADB_SERVER_SOCKET", cfg.extra_env)
        self.assertFalse(any("5037" in port for port in cfg.extra_ports))

    def test_authorization_states_and_multiple_devices(self):
        pack = caps.load_pack_file(PACKS / "mobile-adb.toml")
        check = next(t for t in caps.parse_tool_specs(pack) if t.name == "adb-connected-device")
        # Replay adb output through the pack's actual Python command on this platform.
        for rows, expected in [("", "offline"), ("id\tunauthorized", "offline"),
                               ("id\toffline", "offline"), ("id\toffline\r\nid2\tdevice", "online")]:
            with self.subTest(rows=rows), tempfile.TemporaryDirectory() as td:
                root = pathlib.Path(td)
                (root / "devices.py").write_text(
                    f"print('List of devices attached'); print({rows!r})", encoding="utf-8"
                )
                probe = caps.ToolSpec(
                    "fixture", check_cmd=check.check_cmd.replace("['adb','devices']", "[sys.executable,'devices.py']")
                )
                self.assertNotEqual(probe.check_cmd, check.check_cmd)
                self.assertEqual(caps.probe_tool(probe, cwd=root)["status"], expected)

    def test_version_probe_avoids_shell(self):
        spec = caps.ToolSpec("runtime", check_cmd="python3 --version")
        with patch.object(subprocess, "run", wraps=subprocess.run) as run:
            result = caps.probe_tool(spec)
        self.assertEqual(result["status"], "online")
        self.assertIn("Python", result["detail"])
        self.assertFalse(run.call_args.kwargs["shell"])

    def test_device_merge_preserves_order_and_removes_duplicates(self):
        cfg = caps.merge_pack_config({"environment": {"extra_devices": [" /dev/video0 ", "/dev/ttyUSB0"]}},
                                     {"environment": {"extra_devices": ["/dev/video0"]}})
        env = caps.parse_environment_config(cfg)
        self.assertTrue(env.has_overrides())
        self.assertEqual(env.to_dict()["extra_devices"], ["/dev/video0", "/dev/ttyUSB0"])
        self.assertFalse(caps.EnvironmentConfig().has_overrides())

    def test_only_zone_one_docker_receives_devices(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("builder", "codex", str(root / "profile"))
            devices = ["/dev/video0", "/dev/ttyUSB0:/dev/ttyUSB1:r"]
            for backend, read_only in (("docker", False), ("docker", True), ("local", False)):
                with self.subTest(backend=backend, read_only=read_only):
                    cmd, _ = build_command_and_env(
                        spec, "review", root / "work", backend=backend, read_only=read_only,
                        judge_backend="docker", env_config=caps.EnvironmentConfig(extra_devices=devices),
                    )
                    args = [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "--device"]
                    self.assertEqual(args, devices if backend == "docker" and not read_only else [])

    def test_usage_hint_survives_merge_probe_markdown_and_prompt(self):
        cfg = caps.merge_pack_config({}, {"tools": [
            {"name": "runtime", "check_cmd": "python3 --version", "usage_hint": "Run python3 | check\noutput"},
        ]})
        data = caps.discover_capabilities(
            tools=caps.parse_tool_specs(cfg), env_config=caps.EnvironmentConfig(extra_devices=["/dev/video0"]),
            probe_versions=False,
        )
        self.assertEqual(data["tools_online"], 1)
        with tempfile.TemporaryDirectory() as td:
            doc = caps.write_capability_map(pathlib.Path(td), data).read_text(encoding="utf-8")
        self.assertIn(r"Run python3 \| check output", doc)
        self.assertIn("/dev/video0", doc)
        prompt = caps.render_capability_prompt_summary(data)
        self.assertIn("Run python3 | check output", prompt)
        self.assertIn("devices=/dev/video0", prompt)


if __name__ == "__main__":
    unittest.main()

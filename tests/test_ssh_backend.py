"""Unit & integration tests for Universal Remote VM/VPS SSH Backend (`backend = "ssh"`) and `contrib/kvm-cloudinit/`."""
from __future__ import annotations

import getpass
import os
import pathlib
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
import unittest.mock

from darkbox_foundry.adapters import AgentSpec, ExecResult, build_command_and_env, describe_isolation, run_agent_local
from darkbox_foundry.doctor import generate_auto_config, run_doctor
from darkbox_foundry.judge import scan_secret_hygiene
from darkbox_foundry.remote_workspace import (
    download_remote_arsenal_skills, download_round, snapshot_ssh_workspace, sync_ssh_profile_slot, upload_round,
)
from darkbox_foundry.skill_sync import sync_all_profiles
from darkbox_foundry.sandbox import run_foundry_loop
from darkbox_foundry.ssh_backend import (
    SSHConfig,
    SshConfig,
    build_ssh_command,
    parse_ssh_config,
    probe_ssh_connection,
    validate_ssh_config,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestSSHBackend(unittest.TestCase):
    def _sample_ssh(self, **overrides) -> SSHConfig:
        base = {
            "host": "198.51.100.20",
            "user": "foundry",
            "port": 2222,
            "key_path": "~/.ssh/darkbox_foundry_ed25519",
            "remote_workspace": "/workspace",
            "remote_arsenal": "/opt/evo-arsenal",
            "strict_host_key_checking": "accept-new",
        }
        base.update(overrides)
        return SSHConfig(**base)

    def test_ssh_config_accepts_valid_hosts_ports_paths_and_ipv6(self) -> None:
        cfg_v4 = self._sample_ssh()
        self.assertEqual(cfg_v4.host, "198.51.100.20")
        self.assertEqual(cfg_v4.port, 2222)
        self.assertEqual(cfg_v4.strict_host_key_checking, "accept-new")

        cfg_dns = self._sample_ssh(host="z1-worker-01.example.net", strict_host_key_checking=True)
        self.assertEqual(cfg_dns.host, "z1-worker-01.example.net")
        self.assertEqual(cfg_dns.strict_host_key_checking, "yes")

        cfg_v6 = self._sample_ssh(host="[2001:db8::20]", strict_host_key_checking=False)
        self.assertEqual(cfg_v6.host, "2001:db8::20")
        self.assertEqual(cfg_v6.strict_host_key_checking, "no")

        parsed = parse_ssh_config({"ssh": cfg_v4.to_dict()})
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.host, "198.51.100.20")
        self.assertIsNone(parse_ssh_config({"foundry": {"backend": "docker"}}))

    def test_ssh_config_rejects_malformed_hosts_users_ports_paths_and_flags(self) -> None:
        bad_hosts = [
            "",
            "   ",
            "-oProxyCommand=id",
            "198.51.100.20;rm -rf /",
            "host name",
            "root@198.51.100.20",
            "host\nProxyCommand=id",
            "bad/host",
        ]
        for host in bad_hosts:
            with self.assertRaises(ValueError, msg=f"Should reject host {host!r}"):
                validate_ssh_config(self._sample_ssh(host=host))

        for user in ("-o", "foundry;id", "bad user", "123numeric", "user\nid"):
            with self.assertRaises(ValueError, msg=f"Should reject user {user!r}"):
                self._sample_ssh(user=user)

        for port in (0, -22, 65536, 99999, True, False, "not-a-port"):
            with self.assertRaises(ValueError, msg=f"Should reject port {port!r}"):
                self._sample_ssh(port=port)

        for path in ("", "relative/workspace", "/", "/workspace/../etc", "/workspace;id", "/work space", "/ws\nid"):
            with self.assertRaises(ValueError, msg=f"Should reject remote_workspace {path!r}"):
                self._sample_ssh(remote_workspace=path)

        for path in ("relative/arsenal", "/", "/opt/../root", "/opt/arsenal|cat"):
            with self.assertRaises(ValueError, msg=f"Should reject remote_arsenal {path!r}"):
                self._sample_ssh(remote_arsenal=path)

        for key_path in ("-oProxyCommand=id", "/tmp/key\n-oEvil=1"):
            with self.assertRaises(ValueError, msg=f"Should reject key_path {key_path!r}"):
                self._sample_ssh(key_path=key_path)

        for mode in ("maybe", "yes -oProxyCommand=id", "ask", ""):
            with self.assertRaises(ValueError, msg=f"Should reject strict_host_key_checking {mode!r}"):
                self._sample_ssh(strict_host_key_checking=mode)

        with self.assertRaises(ValueError):
            build_ssh_command(
                self._sample_ssh(),
                ["python3", "-V"],
                adapter="custom",
                profile_dir="~/.darkbox-profiles/../../etc",
            )

        with self.assertRaises(ValueError):
            build_ssh_command(
                self._sample_ssh(),
                ["python3", "-V"],
                adapter="custom",
                profile_dir="~/.darkbox-profiles/c1",
                extra_env={"BAD;KEY": "1"},
            )

    def test_build_command_and_env_ssh_construction_and_quoting_safety(self) -> None:
        cfg = self._sample_ssh()
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            ws.mkdir()
            marker_file = root / "pwned_marker"
            hostile_prompt = (
                f"fix bug'; touch {marker_file}; $(touch {marker_file}) "
                f"`touch {marker_file}` \"$HOME\" \\n line2"
            )

            # 1. Codex uses stdin (must omit -n, include -- and user@host)
            codex_spec = AgentSpec("Agent-Codex", "codex", "~/.darkbox-profiles/codex-1", model="gpt-6.3-astra")
            codex_cmd, _ = build_command_and_env(
                codex_spec,
                hostile_prompt,
                ws,
                backend="ssh",
                ssh_config=cfg,
                env_config={"extra_env": {"FOUNDRY_TAG": "v0.4.0;safe"}},
            )
            self.assertEqual(codex_cmd[0], "ssh")
            self.assertIn("BatchMode=yes", codex_cmd)
            self.assertIn("StrictHostKeyChecking=accept-new", codex_cmd)
            self.assertIn("-p", codex_cmd)
            self.assertEqual(codex_cmd[codex_cmd.index("-p") + 1], "2222")
            self.assertIn("-i", codex_cmd)
            self.assertNotIn("-n", codex_cmd)
            sep_idx = codex_cmd.index("--")
            self.assertEqual(codex_cmd[sep_idx + 1], "foundry@198.51.100.20")
            self.assertIn('export CODEX_HOME="$HOME"', codex_cmd[-1])
            self.assertIn("export EVO_ARSENAL=/opt/evo-arsenal", codex_cmd[-1])
            self.assertIn("export FOUNDRY_TAG='v0.4.0;safe'", codex_cmd[-1])
            claude_spec = AgentSpec("Agent-Claude", "claude", "~/.darkbox-profiles/claude-1")
            claude_cmd, _ = build_command_and_env(
                claude_spec,
                "inspect",
                ws,
                backend="ssh",
                ssh_config=cfg,
                env_config={"extra_env": {"CLAUDE_CONFIG_DIR": "/tmp/other-account"}},
            )
            self.assertIn('export CLAUDE_CONFIG_DIR="$HOME/.claude"', claude_cmd[-1])
            self.assertNotIn("/tmp/other-account", claude_cmd[-1])

            # 2. Custom/Claude/Grok non-stdin CLI with hostile prompt executed under real POSIX /bin/sh
            probe_ws = root / "remote_ws"
            probe_ars = root / "remote_ars"
            probe_home = root / "remote_home"
            for d in (probe_ws, probe_ars / "bin", probe_ars / "lib", probe_home):
                d.mkdir(parents=True)
            remote_ws_posix = "/tmp/foundry-remote-ws" if os.name == "nt" else probe_ws.as_posix()
            remote_ars_posix = "/tmp/foundry-remote-ars" if os.name == "nt" else probe_ars.as_posix()
            real_cfg = self._sample_ssh(
                remote_workspace=remote_ws_posix,
                remote_arsenal=remote_ars_posix,
            )
            custom_spec = AgentSpec(
                "Agent-Quote",
                "custom",
                "~/.darkbox-profiles/quote-1",
                binary=sys.executable,
                custom_args=[
                    "-c",
                    "import json, os, sys; print(json.dumps({'cwd': os.getcwd(), 'home': os.environ['HOME'], 'ars': os.environ['EVO_ARSENAL'], 'prompt': sys.argv[1]}))",
                    "{prompt}",
                ],
            )
            ssh_cmd, _ = build_command_and_env(
                custom_spec,
                hostile_prompt,
                ws,
                backend="ssh",
                ssh_config=real_cfg,
            )
            self.assertIn("-n", ssh_cmd)
            remote_script = ssh_cmd[-1]

            # Execute remote_script directly with POSIX /bin/sh to verify 100% quoting safety and env wiring
            if os.name != "nt":
                sh_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(probe_home)}
                proc = subprocess.run(
                    ["/bin/sh", "-c", remote_script],
                    capture_output=True,
                    text=True,
                    env=sh_env,
                    timeout=15,
                )
                self.assertEqual(proc.returncode, 0, f"POSIX sh execution failed: {proc.stderr}")
                import json

                payload = json.loads(proc.stdout.strip())
                self.assertEqual(payload["cwd"], str(probe_ws))
                self.assertEqual(payload["home"], str(probe_home / ".darkbox-profiles" / "quote-1"))
                self.assertEqual(payload["ars"], str(probe_ars))
                self.assertEqual(payload["prompt"], hostile_prompt)
                self.assertFalse(marker_file.exists(), "Shell metacharacters in prompt executed unexpectedly!")

    def test_ssh_requires_config_and_zone2_stays_outside_ssh(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            spec = AgentSpec("Agent-1", "codex", str(root / "prof"))
            with self.assertRaises(ValueError):
                build_command_and_env(spec, "work", root / "ws", backend="ssh", ssh_config=None)

            # Zone 2 read_only=True stays on host (or Docker judge enclave), never wrapped in Zone 1 SSH
            ro_cmd, _ = build_command_and_env(spec, "audit", root / "ops", read_only=True, backend="ssh", ssh_config=None)
            self.assertNotEqual(ro_cmd[0], "ssh")
            self.assertIn("-s", ro_cmd)
            self.assertIn("read-only", ro_cmd)

    def test_run_agent_local_ssh_stdin_and_timeout_handling(self) -> None:
        if os.name == "nt":
            self.skipTest("POSIX executable shim test runs on Linux/macOS")
        cfg = self._sample_ssh()
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            ws.mkdir()

            # Fake ssh shim that echoes stdin + argv to verify codex stdin transport over SSH
            echo_shim = root / "fake_ssh_echo.sh"
            echo_shim.write_text("#!/bin/sh\nprintf 'ARGS=%s\\nSTDIN=' \"$*\"\ncat\n", encoding="utf-8")
            echo_shim.chmod(echo_shim.stat().st_mode | stat.S_IEXEC)

            codex_spec = AgentSpec("Agent-Codex", "codex", "~/.darkbox-profiles/codex-1", model="gpt-6.3-astra")
            res = run_agent_local(
                codex_spec,
                "hello via ssh stdin",
                ws,
                backend="ssh",
                ssh_config=cfg,
                ssh_binary=str(echo_shim),
                timeout_sec=10,
            )
            self.assertTrue(res.ok, res.stderr)
            self.assertIn("foundry@198.51.100.20", res.stdout)
            self.assertIn("STDIN=hello via ssh stdin", res.stdout)
            self.assertEqual(res.cmd[-1], "<prompt>")

            # Fake ssh shim that sleeps -> verify clean process-group timeout cleanup
            sleep_shim = root / "fake_ssh_sleep.sh"
            sleep_shim.write_text("#!/bin/sh\nsleep 30\n", encoding="utf-8")
            sleep_shim.chmod(sleep_shim.stat().st_mode | stat.S_IEXEC)

            t_res = run_agent_local(
                codex_spec,
                "timeout test",
                ws,
                backend="ssh",
                ssh_config=cfg,
                ssh_binary=str(sleep_shim),
                timeout_sec=1,
            )
            self.assertFalse(t_res.ok)
            self.assertEqual(t_res.rc, -9)
            self.assertIn("timeout>1s", t_res.stderr)

    def test_ssh_isolation_doctor_auto_config_and_sandbox_loop(self) -> None:
        cfg = self._sample_ssh()
        iso = describe_isolation(backend="ssh", ssh_config=cfg)
        self.assertEqual(iso["backend"], "ssh")
        self.assertEqual(iso["filesystem"], "remote-vm")
        self.assertEqual(iso["remote_host"], "198.51.100.20")
        self.assertEqual(iso["strict_host_key_checking"], "accept-new")

        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            fake_home = root / "home"
            fake_home.mkdir()
            rep = run_doctor(
                profiles_root=root / "profiles",
                home_dir=fake_home,
                env={},
                which_fn=lambda b: "/usr/bin/ssh" if b == "ssh" else ("/usr/bin/git" if b == "git" else None),
                probe_versions=False,
                probe_docker_image=False,
                ssh_config=cfg,
                probe_ssh=True,
                ssh_probe_fn=lambda c: {"reachable": True, "workspace_exists": True, "error": ""},
            )
            self.assertTrue(rep["ssh_installed"])
            self.assertTrue(rep["ssh"]["configured"])
            self.assertTrue(rep["ssh"]["reachable"])
            self.assertIn("SSH_TARGET_READY", [d["code"] for d in rep["diagnostics"]])

            rep_missing = run_doctor(
                profiles_root=root / "profiles",
                home_dir=fake_home,
                env={},
                which_fn=lambda b: None,
                probe_versions=False,
                probe_docker_image=False,
                ssh_config=cfg,
                probe_ssh=True,
            )
            self.assertFalse(rep_missing["ssh_installed"])
            self.assertIn("SSH_CLIENT_MISSING", [d["code"] for d in rep_missing["diagnostics"]])

            # probe_ssh_connection handles missing binary cleanly
            p_res = probe_ssh_connection(cfg, ssh_binary="/nonexistent/ssh-bin-xyz", timeout_sec=2)
            self.assertFalse(p_res["reachable"])
            self.assertTrue(p_res["error"])

            # generate_auto_config(backend="ssh") emits valid TOML with RFC 5737 placeholder (no private IPs)
            toml_text = generate_auto_config(rep, project_name="ssh-kvm-test", backend="ssh", judge_backend="docker")
            parsed = tomllib.loads(toml_text)
            self.assertEqual(parsed["foundry"]["backend"], "ssh")
            self.assertEqual(parsed["foundry"]["judge_backend"], "docker")
            self.assertEqual(parsed["ssh"]["host"], "198.51.100.20")
            self.assertEqual(parsed["ssh"]["user"], "foundry")
            self.assertEqual(parsed["ssh"]["remote_workspace"], "/workspace")

            # CLI --help exposes ssh backend option on run & doctor
            for subcmd in ("run", "doctor"):
                proc = subprocess.run(
                    [sys.executable, "-m", "darkbox_foundry.cli", subcmd, "--help"],
                    cwd=str(REPO_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("ssh", proc.stdout)

            # run_foundry_loop rejects backend="ssh" without ssh_config, and succeeds with ssh_config
            ws, runs, ars, ops = root / "ws", root / "runs", root / "ars", root / "ops"
            builders = [
                AgentSpec("Agent-1", "codex", "/nonexistent/remote-only/slot1"),
                AgentSpec("Agent-2", "grok", "/nonexistent/remote-only/slot2"),
            ]
            with self.assertRaises(ValueError):
                run_foundry_loop(
                    workspace_dir=ws, runs_archive_dir=runs, arsenal_dir=ars, ops_room_dir=ops,
                    builders=builders, backend="ssh", ssh_config=None, probe_capabilities=False,
                )

            def fake_exec(spec, prompt, cwd, **kwargs):
                (cwd / f"{spec.id.lower()}.py").write_text("ok = True\n", encoding="utf-8")
                return ExecResult(True, 0, f"{spec.id} done\nSTATUS: MISSION_COMPLETE\n", "", 0.05, False, [])

            loop_res = run_foundry_loop(
                workspace_dir=ws, runs_archive_dir=runs, arsenal_dir=ars, ops_room_dir=ops,
                builders=builders, judges=[], backend="ssh", ssh_config=cfg,
                verify_cmd=[sys.executable, "-c", "print('ssh ok')"],
                max_rounds=1, stagger_sec=0.0, probe_capabilities=False, executor=fake_exec,
            )
            self.assertTrue(loop_res["ok"])
            self.assertEqual(loop_res["rounds_completed"], 1)

    def test_contrib_kvm_cloudinit_templates_scripts_and_zero_private_ips(self) -> None:
        kit = REPO_ROOT / "contrib" / "kvm-cloudinit"
        required_files = (
            "README.md",
            "create_kvm_vm.sh",
            "user-data.tmpl",
            "network-config.tmpl",
            "firewall_l3.sh",
        )
        for fname in required_files:
            fp = kit / fname
            self.assertTrue(fp.is_file(), f"Missing contrib/kvm-cloudinit/{fname}")

        hygiene = scan_secret_hygiene(kit, check_private_ips=True)
        self.assertTrue(hygiene["clean"], f"contrib/kvm-cloudinit failed secret/private-IP hygiene: {hygiene}")

        if os.name != "nt":
            for script in ("create_kvm_vm.sh", "firewall_l3.sh"):
                syn = subprocess.run(["bash", "-n", str(kit / script)], capture_output=True, text=True, timeout=10)
                self.assertEqual(syn.returncode, 0, f"{script} syntax error: {syn.stderr}")

            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            # Dry runs only interpolate a public key. No private key or SSH client is needed.
            key = pathlib.Path(directory.name) / "id_ed25519.pub"
            public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIB4dYBU01XAltRP2/gzyaO4t+PECNwTHyp35q952eX5j cloud-init-test"
            key.write_text(public_key + "\n", encoding="ascii")
            dry_virt = subprocess.run(
                [
                    "bash", str(kit / "create_kvm_vm.sh"),
                    "--base-image", "/tmp/ubuntu.img",
                    "--ssh-pubkey", str(key), "--work-dir", directory.name,
                    "--runtime", "libvirt",
                    "--install-clis", "codex claude",
                    "--install-browser",
                    "--install-toolchains", "rust go adb db",
                    "--dry-run",
                ],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(dry_virt.returncode, 0, dry_virt.stderr)
            self.assertIn("virt-install", dry_virt.stdout)
            self.assertIn("cloud-localds", dry_virt.stdout)
            self.assertIn('backend = "ssh"', dry_virt.stdout)
            self.assertIn('host = "198.51.100.20"', dry_virt.stdout)

            user_data = key.parent / "user-data"
            ud_text = user_data.read_text(encoding="utf-8")
            self.assertIn(public_key, ud_text)
            # Header comments must never receive multi-line runcmd substitution (YAML corruption guard)
            self.assertNotIn("  - ", ud_text.split("hostname:", 1)[0])
            self.assertIn("groups: []", ud_text)
            self.assertNotIn("groups: [docker]", ud_text)
            self.assertIn("package_update: true", ud_text)
            self.assertIn("@openai/codex", ud_text)
            self.assertIn("@anthropic-ai/claude-code", ud_text)
            self.assertIn("playwright install-deps chromium", ud_text)
            self.assertIn("PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT=180000", ud_text)
            self.assertIn("golang-go", ud_text)
            self.assertIn("sh.rustup.rs", ud_text)
            dry_qemu = subprocess.run(
                [
                    "bash", str(kit / "create_kvm_vm.sh"),
                    "--base-image", "/tmp/ubuntu.img",
                    "--ssh-pubkey", str(key), "--work-dir", directory.name,
                    "--runtime", "qemu", "--offline",
                    "--dry-run",
                ],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(dry_qemu.returncode, 0, dry_qemu.stderr)
            self.assertIn("qemu-system-x86_64", dry_qemu.stdout)
            self.assertIn("package_update: false", user_data.read_text(encoding="utf-8"))
            self.assertNotIn("packages:", user_data.read_text(encoding="utf-8"))
            self.assertIn("-display none", dry_qemu.stdout)
            self.assertNotIn("-nographic", dry_qemu.stdout)

            bad_combo = subprocess.run(
                [
                    "bash", str(kit / "create_kvm_vm.sh"),
                    "--base-image", "/tmp/ubuntu.img",
                    "--ssh-pubkey", str(key), "--work-dir", directory.name,
                    "--offline", "--install-browser", "--dry-run",
                ],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(bad_combo.returncode, 2)

            for fw_backend, marker in (("nft", "darkbox_foundry_l3"), ("iptables", "DARKBOX_FOUNDRY_Z1")):
                fw = subprocess.run(
                    ["bash", str(kit / "firewall_l3.sh"), "--backend", fw_backend, "--block-rfc1918", "--dry-run"],
                    capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(fw.returncode, 0, fw.stderr)
                self.assertIn(marker, fw.stdout)
                self.assertIn("fc00::/7", fw.stdout)
                self.assertIn("fe80::/10", fw.stdout)
                if fw_backend == "iptables":
                    self.assertIn("DARKBOX_FOUNDRY_Z1_IN", fw.stdout)
                    self.assertIn("--dport 53 -j ACCEPT", fw.stdout)
                    self.assertIn("--dport 67 -j ACCEPT", fw.stdout)

            # Pubkey containing quotes must be safely JSON/YAML-escaped without corrupting user-data
            quoted_pub = key.parent / "quoted.pub"
            quoted_pub.write_text('ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITest "quoted-comment"\n', encoding="utf-8")
            dry_q = subprocess.run(
                [
                    "bash", str(kit / "create_kvm_vm.sh"),
                    "--base-image", "/tmp/ubuntu.img",
                    "--ssh-pubkey", str(quoted_pub), "--work-dir", directory.name,
                    "--runtime", "qemu", "--offline", "--dry-run",
                ],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(dry_q.returncode, 0, dry_q.stderr)
            self.assertIn(r'\"quoted-comment\"', user_data.read_text(encoding="utf-8"))

    def test_real_loopback_openssh_command_and_tar_workspace_sync(self) -> None:
        if os.name == "nt":
            self.skipTest("OpenSSH loopback sshd test runs on POSIX hosts")
        sshd_bin = shutil.which("sshd") or ("/usr/sbin/sshd" if pathlib.Path("/usr/sbin/sshd").is_file() else "")
        ssh_bin = shutil.which("ssh") or ""
        keygen_bin = shutil.which("ssh-keygen") or ""
        if not (sshd_bin and ssh_bin and keygen_bin):
            self.skipTest("OpenSSH server/client binaries (sshd, ssh, ssh-keygen) not installed")

        with tempfile.TemporaryDirectory(prefix="foundry-sshd-") as td:
            root = pathlib.Path(td)
            host_key = root / "ssh_host_ed25519_key"
            client_key = root / "client_ed25519"
            auth_keys = root / "authorized_keys"
            pid_file = root / "sshd.pid"
            sshd_cfg = root / "sshd_config"
            client_home = root / "client_home"
            (client_home / ".ssh").mkdir(parents=True, mode=0o700)

            subprocess.run([keygen_bin, "-q", "-t", "ed25519", "-N", "", "-f", str(host_key)], check=True, timeout=10)
            subprocess.run([keygen_bin, "-q", "-t", "ed25519", "-N", "", "-f", str(client_key)], check=True, timeout=10)
            host_key.chmod(0o600)
            client_key.chmod(0o600)
            auth_keys.write_text(client_key.with_suffix(".pub").read_text(encoding="utf-8"), encoding="utf-8")
            auth_keys.chmod(0o600)

            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind(("127.0.0.1", 0))
                port = int(sock.getsockname()[1])

            sshd_cfg.write_text(
                "\n".join([
                    f"Port {port}",
                    "ListenAddress 127.0.0.1",
                    f"HostKey {host_key}",
                    f"PidFile {pid_file}",
                    f"AuthorizedKeysFile {auth_keys}",
                    "PubkeyAuthentication yes",
                    "PasswordAuthentication no",
                    "KbdInteractiveAuthentication no",
                    f"UsePAM {'yes' if os.geteuid() == 0 else 'no'}",
                    "PermitRootLogin prohibit-password",
                    "StrictModes no",
                    "LogLevel ERROR",
                    "",
                ]),
                encoding="utf-8",
            )

            proc = subprocess.Popen(
                [sshd_bin, "-D", "-e", "-f", str(sshd_cfg)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                ready = False
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        err = proc.stderr.read() if proc.stderr else ""
                        self.fail(f"Ephemeral loopback sshd exited early (rc={proc.returncode}): {err}")
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                            ready = True
                            break
                    except OSError:
                        time.sleep(0.05)
                self.assertTrue(ready, f"Loopback sshd did not start listening on 127.0.0.1:{port}")

                local_ws = root / "local_ws"
                remote_ws = root / "remote_ws"
                remote_ars = root / "remote_arsenal"
                remote_prof = root / "remote_profile"
                for d in (local_ws, remote_ws, remote_ars / "bin", remote_ars / "lib", remote_prof):
                    d.mkdir(parents=True, exist_ok=True)
                (local_ws / "seed.txt").write_text("from-local-zone1\n", encoding="utf-8")

                cfg = SSHConfig(
                    host="127.0.0.1",
                    user=getpass.getuser(),
                    port=port,
                    key_path=str(client_key),
                    remote_workspace=str(remote_ws),
                    remote_arsenal=str(remote_ars),
                    strict_host_key_checking="accept-new",
                    ssh_binary=ssh_bin,
                )

                probe = probe_ssh_connection(cfg, ssh_binary=ssh_bin, timeout_sec=10)
                self.assertTrue(probe["reachable"], f"Loopback SSH probe failed: {probe}")
                self.assertTrue(probe["workspace_exists"], f"Remote workspace check failed: {probe}")

                (local_ws / "seed.txt").chmod(0o600)
                (local_ws / ".next").mkdir()
                (local_ws / ".next" / "cache.json").write_text("host-next-keep\n", encoding="utf-8")
                (local_ws / "dist").mkdir()
                (local_ws / "dist" / "bundle.js").write_text("v1\n", encoding="utf-8")
                baseline = snapshot_ssh_workspace(local_ws)
                round_cfg = upload_round(cfg, local_ws)
                self.assertTrue((pathlib.Path(round_cfg.remote_workspace) / "seed.txt").is_file())
                self.assertFalse((pathlib.Path(round_cfg.remote_workspace) / ".next").exists())
                self.assertTrue((pathlib.Path(round_cfg.remote_workspace) / "dist" / "bundle.js").is_file())

                spec = AgentSpec(
                    "Agent-Loopback",
                    "custom",
                    str(remote_prof),
                    binary=sys.executable,
                    custom_args=[
                        "-c",
                        (
                            "import os, pathlib, sys; "
                            "seed = pathlib.Path('seed.txt').read_text(encoding='utf-8').strip(); "
                            "pathlib.Path('remote_output.txt').write_text(f'{seed}|prompt={sys.argv[1]}|ars={os.environ[\"EVO_ARSENAL\"]}\\n', encoding='utf-8'); "
                            "pathlib.Path('inbox').mkdir(exist_ok=True); "
                            "pathlib.Path('inbox/r001_agent-loopback.md').write_text('loopback ok\\n', encoding='utf-8'); "
                            "print('LOOPBACK_SSH_EXEC_OK')"
                        ),
                        "{prompt}",
                    ],
                )
                res = run_agent_local(
                    spec,
                    "verify-real-ssh;echo_safe",
                    local_ws,
                    backend="ssh",
                    ssh_config=round_cfg,
                    ssh_binary=ssh_bin,
                    timeout_sec=15,
                )
                self.assertTrue(res.ok, f"Loopback SSH command failed: rc={res.rc} stderr={res.stderr}")
                self.assertIn("LOOPBACK_SSH_EXEC_OK", res.stdout)

                (local_ws / "seed.txt").write_text("concurrent host edit")
                (pathlib.Path(round_cfg.remote_workspace) / "dist" / "bundle.js").write_text("v2-from-ssh\n", encoding="utf-8")
                download_round(round_cfg, local_ws, baseline)
                self.assertEqual((local_ws / "seed.txt").read_text(), "concurrent host edit")
                self.assertEqual((local_ws / "seed.txt").stat().st_mode & 0o777, 0o600)
                self.assertEqual((local_ws / ".next" / "cache.json").read_text(encoding="utf-8"), "host-next-keep\n")
                self.assertEqual((local_ws / "dist" / "bundle.js").read_text(encoding="utf-8"), "v2-from-ssh\n")
                self.assertTrue((local_ws / "remote_output.txt").is_file())
                out_txt = (local_ws / "remote_output.txt").read_text(encoding="utf-8")
                self.assertIn("from-local-zone1|prompt=verify-real-ssh;echo_safe|", out_txt)
                self.assertIn(str(remote_ars), out_txt)
                self.assertEqual(
                    (local_ws / "inbox" / "r001_agent-loopback.md").read_text(encoding="utf-8").strip(),
                    "loopback ok",
                )
                # Pull the guest's executable through sshd, then send it to another profile.
                guest_skill = remote_ars / "skills" / "review"
                (guest_skill / "scripts").mkdir(parents=True)
                (guest_skill / "SKILL.md").write_text("# Review")
                tool = guest_skill / "scripts" / "check"
                tool.write_text("#!/bin/sh\necho verified\n")
                tool.chmod(0o755)
                local_ars = root / "host-arsenal"
                pulled = download_remote_arsenal_skills(cfg, local_ars)
                self.assertEqual(pulled["synced_skills"], ["review"])
                slot = root / "isolated"
                sync_all_profiles([AgentSpec("builder", "codex", str(slot))], rules_file=None,
                                  skill_roots=[local_ars / "skills"], portable=True)
                (slot / "auth.json").write_text("{}")
                (slot / "skills/review/.env").write_text("private")
                pushed = sync_ssh_profile_slot(cfg, "codex", slot, str(remote_prof))
                self.assertTrue(pushed["synced"])
                self.assertFalse((remote_prof / "skills/review/.env").exists())
                result = subprocess.check_output([remote_prof / "skills/review/scripts/check"], timeout=5)
                self.assertEqual(result, b"verified\n")

                # Real OpenSSH 3-way conflict check: concurrent new file on host & guest blocks before any write.
                conflict_base = snapshot_ssh_workspace(local_ws)
                round_cfg2 = upload_round(cfg, local_ws)
                (local_ws / "concurrent_new.md").write_text("host new note\n", encoding="utf-8")
                (pathlib.Path(round_cfg2.remote_workspace) / "000_guest_first.txt").write_text("nope\n", encoding="utf-8")
                (pathlib.Path(round_cfg2.remote_workspace) / "concurrent_new.md").write_text("guest new note\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "concurrent"):
                    download_round(round_cfg2, local_ws, conflict_base)
                self.assertEqual((local_ws / "concurrent_new.md").read_text(encoding="utf-8"), "host new note\n")
                self.assertFalse((local_ws / "000_guest_first.txt").exists())

                # Real OpenSSH Arsenal conflict check: stale guest skill cannot overwrite newer host skill.
                from darkbox_foundry.remote_workspace import snapshot_arsenal_baseline
                (local_ars / "skills" / "review" / "scripts" / "check").write_text("#!/bin/sh\necho host-v2\n")
                ars_base = snapshot_arsenal_baseline(cfg, local_ars)
                stale_pull = download_remote_arsenal_skills(
                    cfg,
                    local_ars,
                    baseline=ars_base["host"],
                    remote_baseline=ars_base["remote"],
                    remote_catalog_lines=ars_base["remote_catalog_lines"],
                )
                self.assertIn("review", stale_pull["conflicts"])
                self.assertIn("host-v2", (local_ars / "skills" / "review" / "scripts" / "check").read_text(encoding="utf-8"))

                # Real OpenSSH hard-link round-trip (#B3): contained host hard link, external hard link omission,
                # and guest-created hard-link pair packed by real POSIX tar over loopback sshd.
                hl_a = local_ws / "hl_a.txt"
                hl_a.write_text("internal-hl-v1\n", encoding="utf-8")
                hl_b = local_ws / "hl_b.txt"
                os.link(hl_a, hl_b)
                outside_hl = root / "outside_hl_secret.txt"
                outside_hl.write_text("MUST_NOT_UPLOAD_SSH\n", encoding="utf-8")
                os.link(outside_hl, local_ws / "hl_external.txt")

                hl_base = snapshot_ssh_workspace(local_ws)
                self.assertEqual(hl_base["hl_external.txt"], ("external_hardlink",))
                hl_round = upload_round(cfg, local_ws)
                hl_guest = pathlib.Path(hl_round.remote_workspace)
                self.assertTrue((hl_guest / "hl_a.txt").is_file())
                self.assertTrue((hl_guest / "hl_b.txt").is_file())
                self.assertFalse((hl_guest / "hl_external.txt").exists())
                # Create a brand-new hard-link pair inside the remote SSH workspace so real tar emits LNKTYPE!
                (hl_guest / "guest_hl1.txt").write_text("from-ssh-guest-hl\n", encoding="utf-8")
                os.link(hl_guest / "guest_hl1.txt", hl_guest / "guest_hl2.txt")
                download_round(hl_round, local_ws, hl_base)
                self.assertEqual((local_ws / "hl_a.txt").read_text(encoding="utf-8"), "internal-hl-v1\n")
                self.assertEqual((local_ws / "hl_b.txt").read_text(encoding="utf-8"), "internal-hl-v1\n")
                self.assertEqual((local_ws / "hl_external.txt").read_text(encoding="utf-8"), "MUST_NOT_UPLOAD_SSH\n")
                self.assertEqual((local_ws / "guest_hl1.txt").read_text(encoding="utf-8"), "from-ssh-guest-hl\n")
                self.assertEqual((local_ws / "guest_hl2.txt").read_text(encoding="utf-8"), "from-ssh-guest-hl\n")
                self.assertEqual((local_ws / "guest_hl2.txt").lstat().st_nlink, 1)

                # Real OpenSSH profile-fingerprint Arsenal gate (#B1): opaque OAuth secret blocked before write/sync.
                opaque_tok = "opaque_sshd_" + ("9a8b7c6d" * 4)
                (slot / "auth.json").write_text(f'{{"access_token":"{opaque_tok}"}}', encoding="utf-8")
                dirty_sk = remote_ars / "skills" / "opaque-leak"
                dirty_sk.mkdir(parents=True)
                (dirty_sk / "SKILL.md").write_text(f"---\nname: opaque-leak\n---\n{opaque_tok}\n", encoding="utf-8")
                (remote_ars / "CATALOG.md").write_text(f"# Catalog\n- {opaque_tok}\n", encoding="utf-8")
                fp_pull = download_remote_arsenal_skills(cfg, local_ars, profile_dirs=[slot])
                self.assertNotIn("opaque-leak", fp_pull["synced_skills"])
                self.assertFalse((local_ars / "skills" / "opaque-leak").exists())
                self.assertFalse(fp_pull["catalog_synced"])
                self.assertIn("CATALOG.md:secret_hygiene", fp_pull["rejected"])
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
                if proc.stdout:
                    proc.stdout.close()
                if proc.stderr:
                    proc.stderr.close()
                subprocess.run(
                    [keygen_bin, "-R", f"[127.0.0.1]:{port}"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )

    def test_agy_build_command_handles_ssh_pure_posix_path_and_docker_host_session(self) -> None:
        cfg = self._sample_ssh()
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            ws.mkdir()

            # 1. SSH backend uses PurePosixPath for eff_prof — must never call .is_file() on it
            agy_ssh_spec = AgentSpec("Agent-Agy-1", "agy", "~/.darkbox-profiles/agy-slot-4", model="gemini-4-neon-xhigh")
            ssh_cmd, _ = build_command_and_env(
                agy_ssh_spec,
                "audit ui",
                ws,
                backend="ssh",
                ssh_config=cfg,
            )
            self.assertEqual(ssh_cmd[0], "ssh")
            self.assertIn('export XDG_CONFIG_HOME="$HOME/.config"', ssh_cmd[-1])
            self.assertIn("agy --no-server -p", ssh_cmd[-1])

            # 2. Docker backend keeps eff_prof='/profile' but ensures host prof gets -unified-session
            host_prof = root / "agy-host-prof"
            cli_dir = host_prof / ".gemini" / "antigravity-cli"
            cli_dir.mkdir(parents=True)
            (cli_dir / "antigravity-oauth-token-unified").write_text('{"id_token_email":"a@example.com"}', encoding="utf-8")
            agy_docker_spec = AgentSpec("Agent-Agy-2", "agy", str(host_prof), model="gemini-4-neon-xhigh")
            docker_cmd, _ = build_command_and_env(
                agy_docker_spec,
                "audit ui",
                ws,
                backend="docker",
                docker_network="bridge",
                allow_oauth_egress=True,
            )
            self.assertEqual(docker_cmd[0], "docker")
            self.assertTrue((cli_dir / "antigravity-oauth-token-unified-session").is_file())

    def test_builder_runtime_exception_does_not_abort_sibling_work(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            ws = root / "ws"
            ws.mkdir()
            (ws / "README.md").write_text("seed\n", encoding="utf-8")

            def mixed_executor(spec, prompt, cwd, **kwargs):
                if spec.id == "Agent-Broken":
                    raise RuntimeError("boom in one builder")
                (cwd / "sibling_saved.txt").write_text("saved\n", encoding="utf-8")
                return ExecResult(ok=True, rc=0, stdout="sibling ok", stderr="", elapsed_sec=0.1, rate_limited=False, cmd=[])

            res = run_foundry_loop(
                workspace_dir=ws,
                runs_archive_dir=root / "runs",
                arsenal_dir=root / "arsenal",
                ops_room_dir=root / "ops",
                builders=[
                    AgentSpec("Agent-Broken", "agy", str(root / "p1")),
                    AgentSpec("Agent-Good", "codex", str(root / "p2")),
                ],
                max_rounds=1,
                stagger_sec=0.0,
                probe_capabilities=False,
                executor=mixed_executor,
            )
            self.assertTrue((ws / "sibling_saved.txt").is_file())
            self.assertEqual(res["rounds"][0]["ok_agents"], 1)
            self.assertEqual(res["rounds"][0]["total_agents"], 2)
            turns = {t["agent"]: t for t in res["rounds"][0]["agents"]}
            self.assertFalse(turns["Agent-Broken"]["ok"])
            self.assertEqual(turns["Agent-Broken"]["rc"], -1)
            self.assertTrue(turns["Agent-Good"]["ok"])


if __name__ == "__main__":
    unittest.main()

"""Regression tests for Builder 3 HUD status consistency, MCP/PowerShell guidance, mobile/VI polish, and runtime toggles."""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import tomllib
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.hud import HUD_HTML
from darkbox_foundry.judge import _collect_screenshots, _prepare_trial_view
from darkbox_foundry.web import create_hud_server

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class HudRuntimeSettingsAndStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="foundry-hud-runtime-")
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.cfg = self.root / "foundry.toml"
        self.original = (
            "# preserve comment\n"
            "[foundry]\n"
            'name = "Runtime Toggle Test"\n'
            'backend = "docker"\n'
            'judge_backend = "host"\n'
            'docker_network = "none"\n'
            "allow_oauth_egress = false\n"
        )
        self.cfg.write_text(self.original, encoding="utf-8")
        self.opts = prepare_demo(self.root / "demo")

    def _serve(self, **overrides):
        opts = dict(self.opts)
        opts.update(overrides)
        server = create_hud_server(
            host="127.0.0.1",
            port=0,
            home_dir=self.root / "home",
            profiles_root=self.root / "profiles",
            **opts,
        )
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return f"http://127.0.0.1:{server.server_port}"

    def _call(self, base: str, path: str, body: dict | None = None, **headers):
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = Request(base + path, data=data, headers={"Content-Type": "application/json", **headers})
        try:
            with urlopen(req, timeout=15) as resp:
                return resp.status, json.load(resp)
        except HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"error": raw}
            return exc.code, payload

    def test_runtime_settings_toggle_persists_live_and_unlocks_opencode_judge(self) -> None:
        base = self._serve(
            backend="docker",
            judge_backend="host",
            docker_network="none",
            allow_oauth_egress=False,
            config_path=self.cfg,
            config_dir=self.root,
        )
        # Initial state: host judge blocks OpenCode judge, Docker is offline fail-closed
        code, acc = self._call(base, "/api/accounts")
        self.assertEqual(code, 200)
        self.assertEqual(acc["judge_backend"], "host")
        self.assertEqual(acc["docker_network"], "none")
        self.assertFalse(acc["allow_oauth_egress"])
        oc_before = next(v for v in acc["vendors"] if v["adapter"] == "opencode")
        self.assertFalse(oc_before["supports_judge"])

        # Switch judge_backend to docker + enable docker_cloud_oauth
        code, res = self._call(
            base,
            "/api/settings/runtime",
            {"judge_backend": "docker", "docker_cloud_oauth": True},
        )
        self.assertEqual(code, 200, res)
        self.assertTrue(res["saved_to_disk"])
        self.assertEqual(res["judge_backend"], "docker")
        self.assertEqual(res["docker_network"], "bridge")
        self.assertTrue(res["allow_oauth_egress"])
        oc_after = next(v for v in res["accounts"]["vendors"] if v["adapter"] == "opencode")
        self.assertTrue(oc_after["supports_judge"])

        text = self.cfg.read_text(encoding="utf-8")
        self.assertIn("# preserve comment", text)
        parsed = tomllib.loads(text)
        self.assertEqual(parsed["foundry"]["judge_backend"], "docker")
        self.assertEqual(parsed["foundry"]["docker_network"], "bridge")
        self.assertTrue(parsed["foundry"]["allow_oauth_egress"])

        # Disable docker_cloud_oauth reverts back to fail-closed none/false
        code, res2 = self._call(base, "/api/settings/runtime", {"docker_cloud_oauth": False})
        self.assertEqual(code, 200, res2)
        self.assertEqual(res2["docker_network"], "none")
        self.assertFalse(res2["allow_oauth_egress"])
        parsed2 = tomllib.loads(self.cfg.read_text(encoding="utf-8"))
        self.assertEqual(parsed2["foundry"]["docker_network"], "none")
        self.assertFalse(parsed2["foundry"]["allow_oauth_egress"])

    def test_runtime_settings_security_validation_and_demo_isolation(self) -> None:
        live_base = self._serve(
            backend="local",
            config_path=self.cfg,
            config_dir=self.root,
            mcp_token="secret-op-token",
        )
        # Non-local host without Bearer token is denied (fail closed)
        code, _ = self._call(live_base, "/api/settings/runtime", {"judge_backend": "docker"}, Host="example.org")
        self.assertEqual(code, 401)
        # With valid Bearer token succeeds
        code, ok_res = self._call(
            live_base,
            "/api/settings/runtime",
            {"judge_backend": "docker"},
            Host="example.org",
            Authorization="Bearer secret-op-token",
        )
        self.assertEqual(code, 200, ok_res)
        # Invalid inputs rejected with 400
        for bad in ({}, {"judge_backend": "ssh"}, {"docker_cloud_oauth": "yes"}):
            code, _ = self._call(live_base, "/api/settings/runtime", bad)
            self.assertEqual(code, 400, bad)

        # Demo mode never writes to disk
        self.cfg.write_text(self.original, encoding="utf-8")
        demo_base = self._serve(backend="demo", config_path=self.cfg)
        code, demo_res = self._call(demo_base, "/api/settings/runtime", {"judge_backend": "docker", "docker_cloud_oauth": True})
        self.assertEqual(code, 200, demo_res)
        self.assertFalse(demo_res["saved_to_disk"])
        self.assertEqual(self.cfg.read_text(encoding="utf-8"), self.original)

    @unittest.skipUnless(shutil.which("node"), "Node is required for JS syntax checks")
    def test_hud_script_parses(self):
        for script in re.findall(r"<script>(.*?)</script>", HUD_HTML, re.S):
            result = subprocess.run(["node", "--check"], input=script, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_claude_command_comes_from_doctor_catalog(self):
        from darkbox_foundry.accounts import VENDOR_LOGIN_CMDS, VENDOR_META
        self.assertEqual(VENDOR_LOGIN_CMDS["claude"], "claude auth login")
        for vendor, cmd in VENDOR_LOGIN_CMDS.items():
            self.assertEqual(cmd, VENDOR_META[vendor]["login_cmd"])
        self.assertIn("Claude Code", HUD_HTML)
        self.assertIn("đăng nhập trong trình duyệt", HUD_HTML)

    def test_hud_contracts_for_status_mcp_powershell_git_vi_and_mobile(self) -> None:
        for snippet in (
            # #B14 Git VI labels
            "'Branch:':'Nhánh:'",
            "'Remote:':'Kho từ xa:'",
            "'Modified:':'Đã sửa:'",
            "'(detached)':'(tách nhánh)'",
            "'Not a Git repository yet (will initialize on Push).':'Chưa là kho Git (sẽ tự khởi tạo khi Đẩy lên Git).'",
            # #B17/#B22 Advisor wrap + controls
            "#pilot form{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}",
            "#pilot #question{flex:1 1 200px;min-width:0}",
            'id="briefBtn"',
            'id="planRun"',
            # #B18/#B24/#B3 Unified Paused, 3-State Draining Pause, Simulating & Switch Modal states
            "#pipeline div.paused{",
            "#pipeline div.draining{",
            "#pipeline div.dimmed{",
            "#agents .role-card.paused{",
            "#agents .role-card.draining{",
            "#agents .role-card.turn-done{",
            "#agents .role-card.paused-idle{",
            "#pipeline .pipe-stop.pipe-paused{",
            "#statusPill.is-paused-hold{",
            "@keyframes drainBreath{",
            "'PAUSED':'TẠM DỪNG'",
            "'FINISHING TURN':'ĐANG CHỐT LƯỢT'",
            "'TURN DONE':'XONG LƯỢT'",
            "'Stop after merge':'Dừng sau hợp nhất'",
            "'Simulating':'Đang mô phỏng'",
            "'Simulating…':'Đang mô phỏng…'",
            "'Run paused.':'Đã tạm dừng lượt chạy.'",
            "'Run resumed.':'Đã tiếp tục lượt chạy.'",
            "function syncSwitchModalLabels(",
            "'Archive & Switch Here':'Lưu hiện tại và đổi tại đây'",
            "'Open in Separate Box':'Mở trong hộp riêng'",
            "'Status page':'Trang trạng thái'",
            'class="gauge-reset"',
            "'Reset':'Hồi'",
            # #B19/#B23/#B4 MCP resolved stdio + Remote HTTP OAuth hint + PowerShell manual login
            "latest.mcp_stdio&&latest.mcp_stdio.command",
            "'-m','darkbox_foundry.cli','mcp'",
            "OAuth 2.1 with DCR + PKCE",
            "function slotLoginCommandPs(v,p)",
            "Windows (PowerShell):",
            'id="copyManualPsBtn"',
            # #B20/#B6/#B5 Mobile Close button, dialog .sub contrast, Kind dropdown, pulse contain, runtime panel
            '<div class="spread"><h2>New project</h2><button type="button" data-close>Close</button></div>',
            "dialog .sub,dialog small{font-size:13px;color:#b8bcc4;font-weight:400;line-height:1.42}",
            '<select name="kind" required><option value="service" selected>Service</option>',
            "'Service':'Dịch vụ'",
            "object-fit:contain;background:#0b0d12",
            'id="runtimePanel"',
            'id="judgeBackendSel"',
            'id="dockerCloudChk"',
            'data-switch-judge-docker="1"',
            "/api/settings/runtime",
        ):
            self.assertIn(snippet, HUD_HTML, f"Missing HUD Builder 3 contract snippet: {snippet!r}")
        # Must NOT hardcode bare foundry + relative foundry.toml anymore
        self.assertNotIn("{command:'foundry',args:['mcp','--config','foundry.toml']}", HUD_HTML)
        self.assertNotIn('<input name="kind" value="service" required>', HUD_HTML)
        # Must NOT emit un-restored PowerShell env mutation or bare GROK_HOME=$p (#B3)
        self.assertNotIn("$env:GROK_HOME=$p'", HUD_HTML)
        self.assertIn('$env:GROK_HOME="$p\\\\.grok"', HUD_HTML)

    def test_manual_login_powershell_and_posix_commands_restore_env_and_grok_subdir(self) -> None:
        node = shutil.which("node")
        self.assertIsNotNone(node, "node must be available on PATH to execute HUD JS helpers")
        match = re.search(
            r"(function slotLoginCommand\(v,p\)\{[\s\S]*?\n\}\nfunction slotLoginCommandPs\(v,p\)\{[\s\S]*?\n\})",
            HUD_HTML,
        )
        self.assertIsNotNone(match, "Could not locate slotLoginCommand / slotLoginCommandPs in HUD_HTML")
        js = match.group(1) + "\n" + """
const cases = [
  {adapter: 'claude', login_cmd: 'claude auth login', path: '~/.darkbox-profiles/claude-main'},
  {adapter: 'codex', login_cmd: 'codex login --device-auth', path: '~/.darkbox-profiles/codex-main/'},
  {adapter: 'grok', login_cmd: 'grok login --device-auth', path: '~/.darkbox-profiles/grok-main'},
  {adapter: 'grok', login_cmd: 'grok login --device-auth', path: '/srv/profiles/grok-2/'},
  {adapter: 'agy', login_cmd: 'agy login --no-browser', path: '~/.darkbox-profiles/agent-01'},
  {adapter: 'opencode', login_cmd: 'opencode auth login', path: '~/.darkbox-profiles/opencode-main'},
];
const out = cases.map(c => ({
  adapter: c.adapter,
  path: c.path,
  posix: slotLoginCommand(c, c.path),
  ps: slotLoginCommandPs(c, c.path),
}));
process.stdout.write(JSON.stringify(out));
"""
        proc = subprocess.run([node, "-e", js], capture_output=True, text=True, check=True, timeout=15)
        rows = json.loads(proc.stdout)
        by_key = {(r["adapter"], r["path"]): r for r in rows}

        # Claude / AGY / OpenCode: save + try/finally restore HOME and USERPROFILE
        claude = by_key[("claude", "~/.darkbox-profiles/claude-main")]
        self.assertEqual(
            claude["posix"],
            'CLAUDE_CONFIG_DIR="$HOME/.darkbox-profiles/claude-main/.claude" '
            'HOME="$HOME/.darkbox-profiles/claude-main" claude auth login',
        )
        self.assertEqual(
            claude["ps"],
            '$p="$env:USERPROFILE\\.darkbox-profiles\\claude-main"; '
            "$oh=$env:HOME; $ou=$env:USERPROFILE; $occ=$env:CLAUDE_CONFIG_DIR; "
            "try { $env:HOME=$p; $env:USERPROFILE=$p; $env:CLAUDE_CONFIG_DIR=\"$p\\.claude\"; claude auth login } "
            "finally { $env:HOME=$oh; $env:USERPROFILE=$ou; $env:CLAUDE_CONFIG_DIR=$occ }",
        )

        # Codex: strips trailing slash, sets + restores CODEX_HOME=$p
        codex = by_key[("codex", "~/.darkbox-profiles/codex-main/")]
        self.assertEqual(
            codex["posix"],
            'CODEX_HOME="$HOME/.darkbox-profiles/codex-main" HOME="$HOME/.darkbox-profiles/codex-main" codex login --device-auth',
        )
        self.assertEqual(
            codex["ps"],
            '$p="$env:USERPROFILE\\.darkbox-profiles\\codex-main"; '
            "$oh=$env:HOME; $ou=$env:USERPROFILE; $oc=$env:CODEX_HOME; "
            "try { $env:HOME=$p; $env:USERPROFILE=$p; $env:CODEX_HOME=$p; codex login --device-auth } "
            "finally { $env:HOME=$oh; $env:USERPROFILE=$ou; $env:CODEX_HOME=$oc }",
        )

        # Grok: GROK_HOME points to .grok subdir (matching accounts.py:760 & doctor.py:80-81) and restores $og
        grok = by_key[("grok", "~/.darkbox-profiles/grok-main")]
        self.assertEqual(
            grok["posix"],
            'GROK_HOME="$HOME/.darkbox-profiles/grok-main/.grok" HOME="$HOME/.darkbox-profiles/grok-main" grok login --device-auth',
        )
        self.assertEqual(
            grok["ps"],
            '$p="$env:USERPROFILE\\.darkbox-profiles\\grok-main"; '
            "$oh=$env:HOME; $ou=$env:USERPROFILE; $og=$env:GROK_HOME; "
            'try { $env:HOME=$p; $env:USERPROFILE=$p; $env:GROK_HOME="$p\\.grok"; grok login --device-auth } '
            "finally { $env:HOME=$oh; $env:USERPROFILE=$ou; $env:GROK_HOME=$og }",
        )
        self.assertNotIn("$env:GROK_HOME=$p;", grok["ps"])

        grok_abs = by_key[("grok", "/srv/profiles/grok-2/")]
        self.assertIn('$p="\\srv\\profiles\\grok-2";', grok_abs["ps"])
        self.assertIn('$env:GROK_HOME="$p\\.grok";', grok_abs["ps"])

        agy = by_key[("agy", "~/.darkbox-profiles/agent-01")]
        self.assertEqual(agy["posix"], 'HOME="$HOME/.darkbox-profiles/agent-01" agy login --no-browser')
        self.assertIn("finally { $env:HOME=$oh; $env:USERPROFILE=$ou }", agy["ps"])

        # Exercise the generated shell syntax with synthetic homes. Replace
        # the login executable with an environment probe, never a real CLI.
        for adapter, row in (("codex", codex), ("grok", grok)):
            vendor = adapter.upper() + "_HOME"
            slot = ".darkbox-profiles/" + adapter + "-main"
            suffix = "/.grok" if adapter == "grok" else ""
            login = adapter + " login --device-auth"
            if shutil.which("bash") and shutil.which("env"):
                with self.subTest(shell="bash", adapter=adapter):
                    cmd = row["posix"].removesuffix(login) + "env"
                    home = str(self.root / "temporary home")
                    result = subprocess.run(
                        ["bash", "--noprofile", "--norc", "-c", cmd], check=True,
                        env={"HOME": home, vendor: "old"}, capture_output=True, text=True, timeout=10,
                    )
                    actual = dict(line.split("=", 1) for line in result.stdout.splitlines())
                    self.assertEqual(actual["HOME"], home + "/" + slot)
                    self.assertEqual(actual[vendor], home + "/" + slot + suffix)
            if shutil.which("pwsh"):
                with self.subTest(shell="pwsh", adapter=adapter):
                    # A terminating error must also restore the caller's session.
                    win_slot = pathlib.PureWindowsPath("C:/Trial User") / slot
                    win_vendor = win_slot / ".grok" if adapter == "grok" else win_slot
                    script = rf"""
$ErrorActionPreference='Stop'
$env:HOME='original'
$env:USERPROFILE='C:\Trial User'
$env:{vendor}='old'
function {adapter} {{
    if ($env:HOME -ne '{win_slot}') {{ throw 'wrong home' }}
    if ($env:USERPROFILE -ne $env:HOME) {{ throw 'wrong profile' }}
    if ($env:{vendor} -ne '{win_vendor}') {{ throw 'wrong vendor home' }}
    throw 'trial failure'
}}
try {{ {row["ps"]} }} catch {{
    if ($_.Exception.Message -ne 'trial failure') {{ throw }}
    Write-Output 'checked'
}}
if ($env:HOME -ne 'original' -or $env:USERPROFILE -ne 'C:\Trial User' -or $env:{vendor} -ne 'old') {{
    throw 'session changed'
}}
"""
                    result = subprocess.run(
                        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", script],
                        capture_output=True, text=True, timeout=15,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.strip(), "checked")

    def test_runtime_panel_and_manual_login_screenshots_exist_and_enter_trial_pack(self) -> None:
        expected = (
            ("runtime-panel-vi-1440.png", (1440, 900)),
            ("runtime-panel-vi-390.png", (390, 844)),
            ("manual-login-claude-vi-1440.png", (1440, 900)),
            ("manual-login-claude-vi-390.png", (390, 844)),
            ("manual-login-grok-vi-1440.png", (1440, 900)),
            ("manual-login-grok-vi-390.png", (390, 844)),
        )
        shots_dir = REPO_ROOT / "screenshots"
        seen = set()
        for name, size in expected:
            path = shots_dir / name
            self.assertTrue(path.is_file(), f"Missing #B4 verification PNG: {path}")
            raw = path.read_bytes()
            self.assertTrue(raw.startswith(PNG_MAGIC), name)
            self.assertGreater(len(raw), 8000, name)
            self.assertEqual(struct.unpack(">II", raw[16:24]), size, name)
            self.assertNotIn(raw, seen, f"Duplicate PNG bytes for {name}")
            seen.add(raw)
        with tempfile.TemporaryDirectory(prefix="foundry-trial-pack-") as tmp:
            primary = _collect_screenshots(REPO_ROOT, limit=6)
            _view, _attached, extra = _prepare_trial_view(pathlib.Path(tmp), "RuntimeManual", REPO_ROOT, primary)
            for name, _size in expected:
                self.assertIn(f"screenshots/{name}", extra)


if __name__ == "__main__":
    unittest.main()

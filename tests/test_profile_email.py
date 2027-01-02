"""Profile identity stays local to the HUD response."""
import base64
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import urlopen

from darkbox_foundry import accounts, live
from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.demo import prepare_demo
from darkbox_foundry.mcp_server import clean
from darkbox_foundry.web import create_hud_server


class ProfileIdentity(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_codex_id_token_and_active_slot(self):
        payload = base64.urlsafe_b64encode(b'{"email":"pilot+2@example.com"}').decode().rstrip("=")
        self.write("second/auth.json", {"tokens": {"id_token": f"h.{payload}.s",
                                                  "access_token": "must-stay-local"}})
        spec = AgentSpec("A", "codex", profile_dirs=[str(self.root), str(self.root / "second")])
        self.assertEqual(live.role_snapshot(spec)["account_email"], "")
        spec._active = 2
        row = live.role_snapshot(spec)
        self.assertEqual(row["account_email"], "pilot+2@example.com")
        self.assertNotIn("must-stay-local", json.dumps(row))
        self.assertNotIn(payload, json.dumps(row))
        self.assertNotIn("account_email", clean(row))
        spec._active = 0
        self.assertEqual(live.role_snapshot(spec)["account_email"], "")

    def test_vendor_files(self):
        address = "profile@example.com"
        for adapter, name, data in [
            ("codex", "auth.json", {"email": address}),
            ("claude", ".claude.json", {"oauthAccount": {"emailAddress": address}}),
            ("claude", ".credentials.json", {"oauthAccount": {"emailAddress": address}}),
            ("agy", ".gemini/google_accounts.json", {"active": address}),
            ("agy", ".gemini/antigravity-cli/auth.json", {"email": address}),
            ("grok", ".grok/auth.json", {"account": address}),
            ("opencode", ".local/share/opencode/auth.json", {"account": {"email": address}}),
        ]:
            with self.subTest(name=name):
                self.write(name, data)
                self.assertEqual(accounts.profile_email(adapter, self.root), address)
                (self.root / name).unlink()

    def test_reject_corrupt_missing_foreign_and_unrelated_fields(self):
        self.assertEqual(accounts.profile_email("codex", self.root), "")
        for text in ("{", "null", "[]", '{"tokens":{"id_token":"a.!.c"}}',
                     '{"refresh_token":"secret@example.com","account":"private-value"}',
                     '{"email":"Bearer secret@example.com"}'):
            (self.root / "auth.json").write_text(text)
            self.assertEqual(accounts.profile_email("codex", self.root), "")
        self.write("auth.json", {"email": "other@example.com"})
        (self.root / "child").mkdir()
        (self.root / "child/auth.json").symlink_to(self.root / "auth.json")
        self.assertEqual(accounts.profile_email("codex", self.root / "child"), "")

    def check_api(self, opts):
        with create_hud_server(host="127.0.0.1", port=0, **opts) as server:
            thread = threading.Thread(target=server.serve_forever, args=(.02,))
            thread.start()
            try:
                for route in ("live", "accounts"):
                    with urlopen(f"http://127.0.0.1:{server.server_port}/api/{route}", timeout=10) as response:
                        data = json.load(response)
                    self.assertNotIn("must-stay-local", json.dumps(data))
                    for role in ("builders", "judges"):
                        for row in data[role]:
                            self.assertTrue(row["account_email"].endswith("@example.com"))
                    self.assertEqual(data["advisor_agent"]["account_email"],
                                     "" if opts["backend"] == "demo" else "pilot@example.com")
                    if route == "accounts":
                        vendor = next(v for v in data["vendors"] if v["adapter"] == "codex")
                        self.assertEqual(vendor["slots"][0]["email"], data["builders"][0]["account_email"])
                        if opts["backend"] == "demo":
                            slots = {s["email"]: s for v in data["vendors"] for s in v["slots"]
                                     if s["authenticated"]}
                            self.assertEqual(len(slots), 6)
                            self.assertFalse(data["advisor_adapter"])
                            for agent in data["builders"] + data["judges"]:
                                slot = slots[agent["account_email"]]
                                self.assertEqual(agent["quota"]["source"], "demo")
                                self.assertEqual(slot["quota"]["source"], "demo")
                                for key in ("five_hour", "weekly"):
                                    value = agent["quota"][key + "_remaining_pct"]
                                    self.assertTrue(0 < value <= 100)
                                    self.assertEqual(slot["quota"][key + "_pct"], value)

            finally:
                server.shutdown()
                thread.join()

    def test_demo(self):
        self.check_api(prepare_demo(self.root))

    def test_local(self):
        opts = prepare_demo(self.root)
        self.write("a/auth.json", {"email": "worker@example.com", "access_token": "must-stay-local"})
        self.write("b/.claude.json", {"oauthAccount": {"emailAddress": "review@example.com"}})
        self.write("c/.grok/auth.json", {"account": "pilot@example.com"})
        opts.update(backend="host", builders=[AgentSpec("A", "codex", str(self.root / "a"))],
                    judges=[AgentSpec("B", "claude", str(self.root / "b"))],
                    advisor=dict(adapter="grok", profile_dir=str(self.root / "c")))
        self.check_api(opts)

    def test_custom_home_dir_agy_jwt_and_demo_unconnected(self):
        payload = base64.urlsafe_b64encode(b'{"email":"agy-jwt@example.com"}').decode().rstrip("=")
        self.write("fakehome/.darkbox-profiles/agy-main/.gemini/oauth_creds.json",
                   {"id_token": f"h.{payload}.s", "access_token": "never-expose-token"})
        self.write("fakehome/.config/grok/auth.json", {"user": {"email": "grok-home@example.com"}})
        fake_home = self.root / "fakehome"
        self.assertEqual(
            accounts.profile_email("AGY", "~/.darkbox-profiles/agy-main", home_dir=fake_home),
            "agy-jwt@example.com",
        )
        self.assertEqual(
            accounts.profile_email("grok", "~", home_dir=fake_home),
            "grok-home@example.com",
        )
        spec_agy = AgentSpec("Agent-AGY", "agy", "~/.darkbox-profiles/agy-main")
        self.assertEqual(
            live.role_snapshot(spec_agy, demo=False, home_dir=fake_home)["account_email"],
            "agy-jwt@example.com",
        )
        self.assertEqual(
            live.role_snapshot(spec_agy, demo=True, demo_connected={"codex", "claude", "grok"})["account_email"],
            "",
        )

    def test_readmes_document_official_cli_and_shared_quota_notice(self):
        repo_root = Path(__file__).resolve().parents[1]
        en = (repo_root / "README.md").read_text(encoding="utf-8").lower()
        vi = (repo_root / "README.vi.md").read_text(encoding="utf-8").lower()
        self.assertIn("official cli", en)
        self.assertIn("unofficial scraping", en)
        self.assertIn("5h / weekly quota pool", en)
        self.assertIn("cli chính thức", vi)
        self.assertIn("dùng chung hạn mức 5 giờ và hằng tuần", vi)

    def test_codex_nested_openai_profile_claim_opencode_provider_and_vi_vision(self):
        from darkbox_foundry.hud import HUD_HTML

        nested_claims = json.dumps({
            "https://api.openai.com/profile": {"email": "codex-nested@example.com"},
            "sub": "user-123",
        }).encode("utf-8")
        payload = base64.urlsafe_b64encode(nested_claims).decode("ascii").rstrip("=")
        self.write("codex_nested/auth.json", {
            "tokens": {"id_token": f"hdr.{payload}.sig", "access_token": "tok-secret-never-leak"}
        })
        self.assertEqual(
            accounts.profile_email("codex", self.root / "codex_nested"),
            "codex-nested@example.com",
        )

        self.write("opencode_nested/.local/share/opencode/auth.json", {
            "openai": {"type": "oauth", "email": "opencode-prov@example.com", "access": "secret-oc-tok"}
        })
        self.assertEqual(
            accounts.profile_email("opencode", self.root / "opencode_nested"),
            "opencode-prov@example.com",
        )
        self.assertIn("'Vision':'Thị giác'", HUD_HTML)

    def test_agy_unified_token_email_and_headless_session_marker_on_clone(self):
        fake_home = self.root / "agyhome"
        proot = fake_home / ".darkbox-profiles"
        src = proot / "agy-slot-4"
        tok_path = src / ".gemini" / "antigravity-cli" / "antigravity-oauth-token-unified"
        tok_path.parent.mkdir(parents=True, exist_ok=True)
        tok_path.write_text(json.dumps({
            "token": {"access_token": "secret-agy-tok", "token_type": "Bearer"},
            "auth_method": "consumer",
            "unified": True,
            "id_token_email": "unified-agy@example.com",
            "tier_display_name": "Google AI Pro",
        }), encoding="utf-8")

        self.assertEqual(accounts.profile_email("agy", src, home_dir=fake_home), "unified-agy@example.com")

        res = accounts.clone_isolated_profile(
            "agy",
            "~/.darkbox-profiles/agy-slot-4",
            target_slot="~/.darkbox-profiles/agy-slot-5",
            profiles_root=proot,
            home_dir=fake_home,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["email"], "unified-agy@example.com")
        dst = proot / "agy-slot-5"
        self.assertTrue((dst / ".gemini" / "antigravity-cli" / "antigravity-oauth-token-unified-session").is_file())
        self.assertEqual(accounts.profile_email("agy", dst, home_dir=fake_home), "unified-agy@example.com")

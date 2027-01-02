"""Unit and live HTTP tests for built-in MCP OAuth 2.1 + DCR (RFC 7591) + PKCE (S256)."""
from __future__ import annotations

import base64
import hashlib
import json
import pathlib
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

from darkbox_foundry import demo, web


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _req(url: str, *, method: str = "GET", data: bytes | None = None, headers: dict | None = None):
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with opener.open(req, timeout=8) as r:
            return int(r.status), dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return int(e.code), dict(e.headers), e.read().decode("utf-8", "replace")


class TestMCPOAuth(unittest.TestCase):
    def test_full_dcr_pkce_oauth_flow_and_project_creation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="foundry-oauth-") as td:
            root = pathlib.Path(td)
            opts = demo.prepare_demo(root)
            ws = opts["workspace_dir"]
            srv = web.create_hud_server(
                host="127.0.0.1",
                port=0,
                mcp_token="master-secret-token-for-oauth-test-12345",
                **opts,
            )
            port = srv.server_port
            base = f"http://127.0.0.1:{port}"
            t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
            t.start()
            try:
                # 1. Unauthenticated POST /mcp returns 401 + WWW-Authenticate RFC 9728 header
                st, hdrs, _ = _req(
                    f"{base}/mcp",
                    method="POST",
                    data=b'{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}',
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(st, 401)
                self.assertIn("resource_metadata=", hdrs.get("WWW-Authenticate", ""))

                # 2. Protected resource & AS discovery metadata
                st_pr, _, body_pr = _req(f"{base}/.well-known/oauth-protected-resource")
                self.assertEqual(st_pr, 200)
                pr = json.loads(body_pr)
                self.assertEqual(pr["resource"], f"{base}/mcp")

                st_as, _, body_as = _req(f"{base}/.well-known/oauth-authorization-server")
                self.assertEqual(st_as, 200)
                as_meta = json.loads(body_as)
                self.assertEqual(as_meta["registration_endpoint"], f"{base}/oauth/register")
                self.assertIn("S256", as_meta["code_challenge_methods_supported"])

                # 3. Dynamic Client Registration (RFC 7591)
                redirect_uri = "https://oauth-redirect.googleusercontent.com/r/test-callback"
                st_reg, _, body_reg = _req(
                    f"{base}/oauth/register",
                    method="POST",
                    data=json.dumps({
                        "client_name": "Gemini Web Test",
                        "redirect_uris": [redirect_uri],
                        "token_endpoint_auth_method": "client_secret_post",
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(st_reg, 201)
                client = json.loads(body_reg)
                cid, csec = client["client_id"], client["client_secret"]

                incomplete = urllib.parse.urlencode(dict(client_id=cid, redirect_uri=redirect_uri,
                                                         response_type="code"))
                self.assertEqual(_req(f"{base}/oauth/authorize?{incomplete}")[0], 400)
                self.assertEqual(_req(f"{base}/oauth/register", method="POST", data=b"{}",
                                      headers={"Origin": "https://other.example"})[0], 403)
                self.assertEqual(_req(f"{base}/mcp", method="HEAD")[0], 401)
                headers = {"Authorization": "Bearer master-secret-token-for-oauth-test-12345"}
                self.assertEqual(_req(f"{base}/mcp", method="HEAD", headers=headers)[0], 200)
                ping = iter([b'{"jsonrpc":"2.0",', b'"id":1,"method":"ping"}'])
                self.assertEqual(_req(f"{base}/mcp", method="POST", data=ping, headers=headers)[0], 200)
                self.assertEqual(_req(f"{base}/oauth/register", method="POST",
                                      data=iter([b'{"redirect_uris":', b'["https://example.com/cb"]}']))[0], 201)

                # 4. PKCE S256 challenge + consent page GET
                verifier = "pkce-verifier-abcdefghijklmnopqrstuvwxyz-0123456789"
                challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
                q = urllib.parse.urlencode({
                    "client_id": cid,
                    "redirect_uri": redirect_uri,
                    "response_type": "code",
                    "scope": "mcp",
                    "state": "st-999",
                    "code_challenge": challenge,
                    "code_challenge_method": "S256",
                })
                st_get, _, html_get = _req(f"{base}/oauth/authorize?{q}")
                self.assertEqual(st_get, 200)
                self.assertIn("DarkBox Foundry MCP Access", html_get)

                # 5. Wrong operator token MUST fail closed (403)
                bad_form = urllib.parse.urlencode({
                    "client_id": cid, "redirect_uri": redirect_uri, "response_type": "code",
                    "scope": "mcp", "state": "st-999", "code_challenge": challenge,
                    "code_challenge_method": "S256", "decision": "approve", "operator_token": "wrong",
                }).encode("utf-8")
                st_bad, _, _ = _req(
                    f"{base}/oauth/authorize", method="POST", data=bad_form,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                self.assertEqual(st_bad, 403)

                # 6. Correct operator token redirects 302 with single-use authorization code
                ok_form = urllib.parse.urlencode({
                    "client_id": cid, "redirect_uri": redirect_uri, "response_type": "code",
                    "scope": "mcp", "state": "st-999", "code_challenge": challenge,
                    "code_challenge_method": "S256", "decision": "approve",
                    "operator_token": "master-secret-token-for-oauth-test-12345",
                }).encode("utf-8")
                st_ok, hdrs_ok, _ = _req(
                    f"{base}/oauth/authorize", method="POST", data=ok_form,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                self.assertEqual(st_ok, 302)
                loc = hdrs_ok.get("Location", "")
                self.assertTrue(loc.startswith(redirect_uri + "?"))
                cb_qs = urllib.parse.parse_qs(urllib.parse.urlsplit(loc).query)
                self.assertEqual(cb_qs["state"][0], "st-999")
                auth_code = cb_qs["code"][0]

                # 7. Exchange code + PKCE verifier -> access_token + refresh_token
                tok_form = urllib.parse.urlencode({
                    "grant_type": "authorization_code",
                    "code": auth_code,
                    "redirect_uri": redirect_uri,
                    "client_id": cid,
                    "client_secret": csec,
                    "code_verifier": verifier,
                }).encode("utf-8")
                st_tok, _, body_tok = _req(
                    f"{base}/oauth/token", method="POST", data=tok_form,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                self.assertEqual(st_tok, 200)
                tok_json = json.loads(body_tok)
                access_token = tok_json["access_token"]
                refresh_token = tok_json["refresh_token"]
                self.assertTrue(access_token.startswith("dbf_at_"))

                # 8. Replaying used code MUST fail (single-use)
                st_replay, _, _ = _req(
                    f"{base}/oauth/token", method="POST", data=tok_form,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                self.assertEqual(st_replay, 400)

                # 9. Use issued OAuth access_token on POST /mcp to create a new DarkBox project!
                mcp_new = json.dumps({
                    "jsonrpc": "2.0", "id": 7, "method": "tools/call",
                    "params": {"name": "darkbox_projects", "arguments": {"action": "new", "title": "Gemini Web OAuth Project"}},
                }).encode("utf-8")
                st_mcp, _, body_mcp = _req(
                    f"{base}/mcp", method="POST", data=mcp_new,
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {access_token}"},
                )
                self.assertEqual(st_mcp, 200)
                mcp_res = json.loads(body_mcp)["result"]
                self.assertFalse(mcp_res["isError"])
                self.assertIn("Gemini Web OAuth Project", (ws / "BOARD.md").read_text(encoding="utf-8"))

                # 10. Refresh token works cleanly
                ref_form = urllib.parse.urlencode({
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                    "client_id": cid,
                    "client_secret": csec,
                }).encode("utf-8")
                st_ref, _, body_ref = _req(
                    f"{base}/oauth/token", method="POST", data=ref_form,
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
                self.assertEqual(st_ref, 200)
                self.assertEqual(_req(f"{base}/oauth/token", method="POST", data=ref_form)[0], 400)
                self.assertTrue(json.loads(body_ref)["access_token"].startswith("dbf_at_"))

                # 11. Discovery HEAD parity, Host header sanitization & malformed chunk rejection
                self.assertEqual(_req(f"{base}/.well-known/oauth-protected-resource/mcp", method="HEAD")[0], 200)
                self.assertEqual(_req(f"{base}/.well-known/openid-configuration", method="HEAD")[0], 200)
                st_host, hdrs_host, _ = _req(
                    f"{base}/mcp",
                    method="POST",
                    data=b"{}",
                    headers={"Host": 'evil.example" injected="1', "Content-Type": "application/json"},
                )
                self.assertEqual(st_host, 401)
                self.assertNotIn("evil.example", hdrs_host.get("WWW-Authenticate", ""))
                self.assertIn("127.0.0.1", hdrs_host.get("WWW-Authenticate", ""))
                st_neg, _, _ = _req(
                    f"{base}/oauth/register",
                    method="POST",
                    data=b"-1\r\n",
                    headers={"Transfer-Encoding": "chunked", "Content-Type": "application/json"},
                )
                self.assertEqual(st_neg, 400)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_base_url_honors_pinned_public_url_and_loopback_only_forwarded_proto(self) -> None:
        import os
        from unittest.mock import patch
        from darkbox_foundry.mcp_oauth import _base_url

        class _FakeHandler:
            def __init__(self, headers, client_address):
                self.headers = headers
                self.client_address = client_address

        with patch.dict(os.environ, {"FOUNDRY_PUBLIC_BASE_URL": "https://mcp.example.com/"}, clear=False):
            h = _FakeHandler({"Host": "evil.example", "X-Forwarded-Proto": "http"}, ("127.0.0.1", 1234))
            self.assertEqual(_base_url(h), "https://mcp.example.com")

        with patch.dict(os.environ, {"FOUNDRY_PUBLIC_BASE_URL": ""}, clear=False):
            # Non-loopback peer cannot spoof X-Forwarded-Proto=http on a non-local Host
            h_remote = _FakeHandler({"Host": "foundry.example.com", "X-Forwarded-Proto": "http"}, ("198.51.100.9", 5555))
            self.assertEqual(_base_url(h_remote), "https://foundry.example.com")
            # Loopback reverse proxy (e.g. cloudflared/nginx on 127.0.0.1) is honored
            h_local = _FakeHandler({"Host": "foundry.example.com", "X-Forwarded-Proto": "http"}, ("127.0.0.1", 5555))
            self.assertEqual(_base_url(h_local), "http://foundry.example.com")


if __name__ == "__main__":
    unittest.main()

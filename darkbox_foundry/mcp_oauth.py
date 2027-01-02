"""Zero-dependency MCP OAuth 2.1 + Dynamic Client Registration (RFC 7591) + PKCE (S256).

Enables Web AI clients that require OAuth 2.1 discovery (Gemini Web `+ Custom`,
ChatGPT Web MCP Connectors, Claude.ai Connectors) to connect securely to `POST /mcp`
without any external Identity Provider or third-party packages.

Security model:
- The interactive `/oauth/authorize` consent page requires the DarkBox Operator's
  MCP token (`secrets.compare_digest`), so only the server owner can approve a client.
- Authorization codes are single-use (5 min TTL) and bound to `client_id`,
  `redirect_uri`, and PKCE `S256` `code_challenge`.
- Issued `access_token` values are verified in constant time and expire after 24h.
"""
from __future__ import annotations

import base64
import hashlib
import html
import ipaddress
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

from .http_body import read_http_body


_CONSENT_HTML = """<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{page_title}</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 36 36'%3E%3Cpath fill='%23ff6b2c' d='M2 5h32l-5 7H7zM8 15h20l-5 7h-2v9h-6v-9h-2z'/%3E%3C/svg%3E">
<style>
  :root{{color-scheme:dark}}
  body{{margin:0;min-height:100vh;box-sizing:border-box;display:grid;grid-template-columns:minmax(0,1fr);place-items:center;background:#0d0e11;color:#f5f2eb;font:14px/1.5 "Segoe UI",system-ui,sans-serif;padding:20px}}
  .card{{box-sizing:border-box;width:min(550px,100%);background:#15171c;border:1px solid #353841;border-top:3px solid #f59e0b;border-radius:12px;padding:24px;box-shadow:0 24px 64px rgba(0,0,0,.6)}}
  h1{{margin:0 0 6px;font-size:20px;color:#fff}}
  .sub{{margin:0 0 16px;color:#b4b7c0;font-size:13px}}
  .hint{{margin:6px 0 0;color:#b4b7c0;font-size:12.5px;line-height:1.45}}
  .hint code{{white-space:nowrap;font:.92em ui-monospace,monospace;color:#ffbf65;background:#27282a;padding:1px 4px;border-radius:4px}}
  .meta{{background:#0d0e11;border:1px solid #2a2d36;border-radius:8px;padding:12px;margin-bottom:16px;font-size:13px}}
  .meta div{{margin:4px 0;word-break:break-all}}
  .meta b{{color:#ffb34d}}
  label{{display:block;font-weight:600;margin:0 0 6px}}
  input[type=password]{{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:8px;border:1px solid #454a57;background:#0d0e11;color:#fff;font:14px ui-monospace,monospace}}
  .err{{margin:10px 0 0;padding:8px 10px;border-radius:8px;background:#2f1318;border:1px solid #ef4444;color:#fecaca;font-size:13px}}
  .row{{display:flex;gap:10px;margin-top:16px}}
  button{{flex:1;padding:10px 14px;border-radius:8px;border:1px solid #454a57;font-weight:700;cursor:pointer;font-size:14px}}
  .approve{{flex:1.6;background:linear-gradient(#ffba51,#f59e0b);border-color:#ffc16b;color:#181006}}
  @media(max-width:360px){{.row{{flex-direction:column}}}}
  .deny{{background:#1c1f26;color:#d5d7dc}}
</style>
</head>
<body>
<form class="card" method="POST" action="/oauth/authorize">
  <h1>{heading}</h1>
  <p class="sub">{subtitle}</p>
  <div class="meta">
    <div><b>{client_label}</b> {client_name}</div>
    <div><b>{callback_label}</b> {redirect_host}</div>
    <div><b>{scope_label}</b> {scope}</div>
  </div>
  {hidden_fields}
  <label for="operator_token">{token_label}</label>
  <input id="operator_token" name="operator_token" type="password" autocomplete="off" required autofocus placeholder="{token_placeholder}">
  <p class="hint">{token_hint}</p>
  {error_block}
  <div class="row">
    <button class="deny" type="submit" name="decision" value="deny" formnovalidate>{deny_label}</button>
    <button class="approve" type="submit" name="decision" value="approve">{approve_label}</button>
  </div>
</form>
</body>
</html>
"""

_CONSENT_COPY = {
    "en": {
        "page_title": "Authorize MCP Client — DarkBox Foundry",
        "heading": "DarkBox Foundry MCP Access",
        "subtitle": "An external AI client is requesting access to your 12 DarkBox MCP tools (projects, runs, verdicts, screenshots).",
        "client_label": "Client:",
        "callback_label": "Callback host:",
        "scope_label": "Scope:",
        "token_label": "Enter your DarkBox MCP Token to approve",
        "token_placeholder": "Paste DarkBox MCP token",
        "token_hint": "Find this token in <code>ops_room/mcp.token</code> or <code>FOUNDRY_MCP_TOKEN</code> / <code>--mcp-token</code> on the DarkBox host.",
        "deny_label": "Deny",
        "approve_label": "Authorize &amp; Connect",
        "invalid_token": "Invalid DarkBox MCP token.",
    },
    "vi": {
        "page_title": "Cấp quyền máy khách MCP — DarkBox Foundry",
        "heading": "Cấp quyền truy cập MCP DarkBox Foundry",
        "subtitle": "Một ứng dụng AI bên ngoài đang xin quyền truy cập 12 công cụ MCP của DarkBox (dự án, lượt chạy, biên bản chấm, ảnh chụp).",
        "client_label": "Ứng dụng:",
        "callback_label": "Máy chủ gọi lại:",
        "scope_label": "Phạm vi:",
        "token_label": "Nhập mã MCP DarkBox để phê duyệt",
        "token_placeholder": "Dán mã MCP DarkBox",
        "token_hint": "Lấy mã tại <code>ops_room/mcp.token</code> hoặc biến <code>FOUNDRY_MCP_TOKEN</code> / <code>--mcp-token</code> trên máy chạy DarkBox.",
        "deny_label": "Từ chối",
        "approve_label": "Cấp quyền &amp; Kết nối",
        "invalid_token": "Mã MCP DarkBox không hợp lệ.",
    },
}


def _consent_lang(handler: Any, params: Dict[str, str]) -> str:
    raw = str(params.get("lang") or "").strip().lower()
    if raw in ("vi", "en"):
        return raw
    accept = str(handler.headers.get("Accept-Language") or "").lower()
    if accept.startswith("vi") or ",vi" in accept:
        return "vi"
    return "en"


def _is_valid_redirect_uri(uri: str) -> bool:
    if not isinstance(uri, str) or not uri or len(uri) > 2048:
        return False
    try:
        p = urllib.parse.urlsplit(uri)
        if not p.hostname or p.username is not None or p.port == 0:
            return False
    except ValueError:
        return False
    if p.fragment or re.search(r"[\\\s\x00-\x1f\x7f]", uri):
        return False
    if p.scheme == "https" and bool(p.netloc):
        return True
    if p.scheme == "http" and (p.hostname or "").lower() in ("127.0.0.1", "localhost", "::1"):
        return True
    return False


def _b64url_sha256(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


_SAFE_HOST_RE = re.compile(r"^(?:\[[0-9a-fA-F:]+\]|[A-Za-z0-9.-]+)(?::\d{1,5})?$")


def _validated_public_base_url(raw: str) -> str:
    val = (raw or "").strip().rstrip("/")
    if not val:
        return ""
    try:
        p = urllib.parse.urlsplit(val)
    except ValueError:
        return ""
    if p.scheme not in ("http", "https") or not p.netloc or p.username or p.password:
        return ""
    if p.path not in ("", "/") or p.query or p.fragment:
        return ""
    if not _SAFE_HOST_RE.fullmatch(p.netloc):
        return ""
    return f"{p.scheme}://{p.netloc}"


def _peer_is_loopback(handler: Any) -> bool:
    addr = getattr(handler, "client_address", None)
    if not addr or not isinstance(addr, (tuple, list)) or not addr[0]:
        return False
    host = str(addr[0]).split("%", 1)[0]
    try:
        ip = ipaddress.ip_address(host)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        return ip.is_loopback
    except ValueError:
        return False


def _base_url(handler: Any) -> str:
    pinned = _validated_public_base_url(os.environ.get("FOUNDRY_PUBLIC_BASE_URL", ""))
    if pinned:
        return pinned
    raw_host = (handler.headers.get("Host") or "127.0.0.1").strip()
    host = raw_host if _SAFE_HOST_RE.fullmatch(raw_host) else "127.0.0.1"
    xf_proto = (
        (handler.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
        if _peer_is_loopback(handler)
        else ""
    )
    if xf_proto in ("http", "https"):
        proto = xf_proto
    else:
        hostname = (urllib.parse.urlsplit("//" + host).hostname or "").lower()
        try:
            is_local = ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            is_local = hostname in ("localhost", "")
        proto = "http" if is_local else "https"
    return f"{proto}://{host}"


def _send_json(handler: Any, code: int, payload: Dict[str, Any], extra_headers: Optional[Dict[str, str]] = None) -> None:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Pragma", "no-cache")
    handler.send_header("Access-Control-Allow-Origin", "*")
    if extra_headers:
        for k, v in extra_headers.items():
            handler.send_header(k, v)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _send_html(handler: Any, code: int, html_text: str) -> None:
    body = html_text.encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Frame-Options", "DENY")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _send_redirect(handler: Any, location: str) -> None:
    handler.send_response(302)
    handler.send_header("Location", location)
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", "0")
    handler.end_headers()


class MCPOAuthProvider:
    """In-memory OAuth 2.1 + DCR + PKCE S256 provider gated by the DarkBox MCP token."""

    MANUAL_CLIENT_ID = "darkbox-mcp"

    def __init__(self, master_token: str) -> None:
        self.master_token = master_token
        self._lock = threading.Lock()
        self._clients: Dict[str, Dict[str, Any]] = {}
        self._codes: Dict[str, Dict[str, Any]] = {}
        self._access_tokens: Dict[str, Dict[str, Any]] = {}
        self._refresh_tokens: Dict[str, Dict[str, Any]] = {}

    def www_authenticate(self, handler: Any) -> str:
        base = _base_url(handler)
        return f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource"'

    def verify_access_token(self, token: str) -> bool:
        if not token:
            return False
        now = time.time()
        with self._lock:
            expired = [k for k, v in self._access_tokens.items() if v["expires_at"] <= now]
            for k in expired:
                self._access_tokens.pop(k, None)
            matched = False
            for k in list(self._access_tokens.keys()):
                if secrets.compare_digest(token.encode("utf-8"), k.encode("utf-8")):
                    matched = True
            return matched

    def handle_get(self, handler: Any, path: str, query: str) -> bool:
        if path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp"):
            base = _base_url(handler)
            _send_json(handler, 200, {
                "resource": f"{base}/mcp",
                "authorization_servers": [base],
                "bearer_methods_supported": ["header"],
                "scopes_supported": ["mcp"],
            })
            return True
        if path in ("/.well-known/oauth-authorization-server", "/.well-known/openid-configuration"):
            base = _base_url(handler)
            _send_json(handler, 200, {
                "issuer": base,
                "authorization_endpoint": f"{base}/oauth/authorize",
                "token_endpoint": f"{base}/oauth/token",
                "registration_endpoint": f"{base}/oauth/register",
                "response_types_supported": ["code"],
                "grant_types_supported": ["authorization_code", "refresh_token"],
                "code_challenge_methods_supported": ["S256"],
                "token_endpoint_auth_methods_supported": ["client_secret_post", "client_secret_basic", "none"],
                "scopes_supported": ["mcp"],
            })
            return True
        if path == "/oauth/authorize":
            params = {k: v[-1] for k, v in urllib.parse.parse_qs(query, keep_blank_values=True).items()}
            self._render_authorize(handler, params)
            return True
        return False

    def handle_post(self, handler: Any, path: str) -> bool:
        if path not in ("/oauth/register", "/oauth/authorize", "/oauth/token"):
            return False
        try:
            raw = read_http_body(handler, limit=65536)
        except (ValueError, OverflowError, OSError):
            _send_json(handler, 400, {"error": "invalid_request"})
            return True
        if path == "/oauth/register":
            self._handle_register(handler, raw)
            return True
        if path == "/oauth/authorize":
            params = {k: v[-1] for k, v in urllib.parse.parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True).items()}
            self._handle_authorize_post(handler, params)
            return True
        if path == "/oauth/token":
            self._handle_token(handler, raw)
            return True
        return False

    def _handle_register(self, handler: Any, raw: bytes) -> None:
        try:
            data = json.loads(raw or b"{}")
            if not isinstance(data, dict):
                raise ValueError
        except ValueError:
            _send_json(handler, 400, {"error": "invalid_client_metadata"})
            return
        uris = data.get("redirect_uris")
        if not isinstance(uris, list) or not uris or not all(_is_valid_redirect_uri(u) for u in uris):
            _send_json(handler, 400, {"error": "invalid_redirect_uri"})
            return
        auth_method = str(data.get("token_endpoint_auth_method") or "client_secret_post")
        if auth_method not in ("client_secret_post", "client_secret_basic", "none"):
            auth_method = "client_secret_post"
        client_name = str(data.get("client_name") or "External MCP Client")[:120]
        client_id = "dbf_" + secrets.token_hex(12)
        client_secret = "" if auth_method == "none" else ("dbf_cs_" + secrets.token_urlsafe(24))
        issued_at = int(time.time())
        record: Dict[str, Any] = {
            "client_id": client_id,
            "client_name": client_name,
            "redirect_uris": list(uris),
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": auth_method,
            "client_id_issued_at": issued_at,
        }
        if client_secret:
            record["client_secret"] = client_secret
            record["client_secret_expires_at"] = 0
        with self._lock:
            if len(self._clients) >= 256:
                oldest = next(iter(self._clients))
                self._clients.pop(oldest, None)
            self._clients[client_id] = record
        _send_json(handler, 201, record)

    def _validate_authorize_params(self, params: Dict[str, str]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        client_id = params.get("client_id", "").strip()
        redirect_uri = params.get("redirect_uri", "").strip()
        response_type = params.get("response_type", "").strip()
        challenge = params.get("code_challenge", "").strip()
        method = params.get("code_challenge_method", "").strip()
        if response_type != "code":
            return None, "Unsupported response_type (expected 'code')."
        if not _is_valid_redirect_uri(redirect_uri):
            return None, "Invalid redirect_uri."
        if method != "S256" or not re.fullmatch(r"[A-Za-z0-9_-]{43}", challenge):
            return None, "Only PKCE S256 is supported."
        with self._lock:
            client = self._clients.get(client_id)
        if client is not None:
            if redirect_uri not in client["redirect_uris"]:
                return None, "redirect_uri does not match registered client."
            return client, None
        if client_id == self.MANUAL_CLIENT_ID:
            return {"client_id": client_id, "client_name": "Manual OAuth MCP Client", "manual": True}, None
        return None, "Unknown client_id."

    def _render_authorize(self, handler: Any, params: Dict[str, str], *, error_msg: str = "", status: int = 200) -> None:
        client, err = self._validate_authorize_params(params)
        if err or client is None:
            _send_html(handler, 400, f"<h1>Invalid OAuth request</h1><p>{html.escape(err or 'Bad request')}</p>")
            return
        lang = _consent_lang(handler, params)
        copy = _CONSENT_COPY[lang]
        keep_keys = ("client_id", "redirect_uri", "response_type", "scope", "state",
                     "code_challenge", "code_challenge_method", "resource", "lang")
        hidden = "\n".join(
            f'<input type="hidden" name="{html.escape(k)}" value="{html.escape(params.get(k, ""))}">'
            for k in keep_keys if params.get(k)
        )
        redirect_host = urllib.parse.urlsplit(params.get("redirect_uri", "")).netloc
        error_block = f'<div class="err">{html.escape(error_msg)}</div>' if error_msg else ""
        page = _CONSENT_HTML.format(
            lang=lang,
            client_name=html.escape(str(client.get("client_name") or client["client_id"])),
            redirect_host=html.escape(redirect_host),
            scope=html.escape(params.get("scope") or "mcp"),
            hidden_fields=hidden,
            error_block=error_block,
            **copy,
        )
        _send_html(handler, status, page)

    def _handle_authorize_post(self, handler: Any, params: Dict[str, str]) -> None:
        client, err = self._validate_authorize_params(params)
        if err or client is None:
            _send_html(handler, 400, f"<h1>Invalid OAuth request</h1><p>{html.escape(err or 'Bad request')}</p>")
            return
        redirect_uri = params["redirect_uri"].strip()
        state = params.get("state", "")

        def _cb(extra: Dict[str, str]) -> str:
            parts = urllib.parse.urlsplit(redirect_uri)
            q = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
            for k, v in extra.items():
                if v:
                    q.append((k, v))
            return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(q), ""))

        if params.get("decision") == "deny":
            _send_redirect(handler, _cb({"error": "access_denied", "state": state}))
            return
        supplied = params.get("operator_token", "").strip()
        if not self.master_token or not secrets.compare_digest(supplied.encode("utf-8"), self.master_token.encode("utf-8")):
            lang = _consent_lang(handler, params)
            self._render_authorize(handler, params, error_msg=_CONSENT_COPY[lang]["invalid_token"], status=403)
            return
        code = secrets.token_urlsafe(32)
        with self._lock:
            now = time.time()
            for k in [c for c, v in self._codes.items() if v["expires_at"] <= now]:
                self._codes.pop(k, None)
            self._codes[code] = {
                "client_id": params["client_id"].strip(),
                "redirect_uri": redirect_uri,
                "code_challenge": params.get("code_challenge", "").strip(),
                "code_challenge_method": params.get("code_challenge_method", "S256").strip() or "S256",
                "scope": params.get("scope") or "mcp",
                "expires_at": now + 300.0,
            }
        _send_redirect(handler, _cb({"code": code, "state": state}))

    def _extract_client_auth(self, handler: Any, params: Dict[str, str]) -> Tuple[str, str]:
        cid = params.get("client_id", "").strip()
        csec = params.get("client_secret", "").strip()
        auth = handler.headers.get("Authorization", "")
        if auth.lower().startswith("basic "):
            try:
                decoded = base64.b64decode(auth[6:].strip()).decode("utf-8")
                if ":" in decoded:
                    b_id, b_sec = decoded.split(":", 1)
                    cid = cid or urllib.parse.unquote_plus(b_id)
                    csec = csec or urllib.parse.unquote_plus(b_sec)
            except Exception:
                pass
        return cid, csec

    def _verify_client_secret(self, client_id: str, client_secret: str) -> bool:
        with self._lock:
            client = self._clients.get(client_id)
        if client is not None:
            expected = str(client.get("client_secret") or "")
            if not expected:
                return True
            return secrets.compare_digest(client_secret.encode("utf-8"), expected.encode("utf-8"))
        if client_id == self.MANUAL_CLIENT_ID:
            return bool(self.master_token) and secrets.compare_digest(
                client_secret.encode("utf-8"), self.master_token.encode("utf-8")
            )
        return False

    def _issue_tokens(self, client_id: str, scope: str) -> Dict[str, Any]:
        now = time.time()
        access_token = "dbf_at_" + secrets.token_urlsafe(32)
        refresh_token = "dbf_rt_" + secrets.token_urlsafe(32)
        ttl = 86400
        with self._lock:
            for store in (self._access_tokens, self._refresh_tokens):
                for k in [tok for tok, meta in store.items() if meta["expires_at"] <= now]:
                    store.pop(k, None)
                while len(store) >= 1024:
                    store.pop(next(iter(store)), None)
            self._access_tokens[access_token] = {"client_id": client_id, "scope": scope, "expires_at": now + ttl}
            self._refresh_tokens[refresh_token] = {"client_id": client_id, "scope": scope, "expires_at": now + 30 * 86400}
        return {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": ttl,
            "refresh_token": refresh_token,
            "scope": scope,
        }

    def _handle_token(self, handler: Any, raw: bytes) -> None:
        ctype = (handler.headers.get("Content-Type") or "").lower()
        if "application/json" in ctype:
            try:
                parsed = json.loads(raw or b"{}")
                params = {str(k): str(v) for k, v in parsed.items()} if isinstance(parsed, dict) else {}
            except ValueError:
                params = {}
        else:
            params = {k: v[-1] for k, v in urllib.parse.parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True).items()}

        grant_type = params.get("grant_type", "").strip()
        client_id, client_secret = self._extract_client_auth(handler, params)

        if grant_type == "authorization_code":
            code = params.get("code", "").strip()
            redirect_uri = params.get("redirect_uri", "").strip()
            verifier = params.get("code_verifier", "").strip()
            with self._lock:
                entry = self._codes.pop(code, None)
            if not entry or entry["expires_at"] <= time.time():
                _send_json(handler, 400, {"error": "invalid_grant", "error_description": "Invalid or expired code."})
                return
            eff_client = client_id or entry["client_id"]
            if eff_client != entry["client_id"]:
                _send_json(handler, 400, {"error": "invalid_grant", "error_description": "client_id mismatch."})
                return
            if redirect_uri != entry["redirect_uri"]:
                _send_json(handler, 400, {"error": "invalid_grant", "error_description": "redirect_uri mismatch."})
                return
            if not self._verify_client_secret(eff_client, client_secret):
                _send_json(handler, 401, {"error": "invalid_client"})
                return
            if entry["code_challenge"]:
                if not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", verifier) or not secrets.compare_digest(
                        _b64url_sha256(verifier), entry["code_challenge"]):
                    _send_json(handler, 400, {"error": "invalid_grant", "error_description": "PKCE verification failed."})
                    return
            _send_json(handler, 200, self._issue_tokens(eff_client, entry["scope"]))
            return

        if grant_type == "refresh_token":
            rt = params.get("refresh_token", "").strip()
            with self._lock:
                entry = self._refresh_tokens.get(rt)
            if not entry or entry["expires_at"] <= time.time():
                _send_json(handler, 400, {"error": "invalid_grant"})
                return
            eff_client = client_id or entry["client_id"]
            if eff_client != entry["client_id"] or not self._verify_client_secret(eff_client, client_secret):
                _send_json(handler, 401, {"error": "invalid_client"})
                return
            with self._lock:
                consumed = self._refresh_tokens.pop(rt, None)
            if consumed is None:
                _send_json(handler, 400, {"error": "invalid_grant"})
                return
            _send_json(handler, 200, self._issue_tokens(eff_client, entry["scope"]))
            return

        _send_json(handler, 400, {"error": "unsupported_grant_type"})

# DarkBox Foundry — MCP & Universal Plug-In Guide

DarkBox Foundry works in **two MCP directions** so you can steer the factory from any AI client and plug any local device, emulator, SSH host, or external MCP server into your AI team.

---

## Direction 1 — Connect Any AI Client INTO DarkBox (`AI -> DarkBox`)

DarkBox ships a zero-dependency JSON-RPC 2.0 MCP server with **12 tools** (`darkbox_status`, `darkbox_doctor`, `darkbox_read_board`, `darkbox_read_verdict`, `darkbox_workspace_read`, `darkbox_screenshot`, `darkbox_projects`, `darkbox_directive`, `darkbox_run_control`, `darkbox_config`, `darkbox_accounts`, `darkbox_tools`).

### Option A — Local `stdio` (Same Machine: Antigravity, Claude Code, Cursor, Codex CLI, Grok CLI)

Run this in the checkout and copy the complete result. The generated entry uses the current Python executable and an absolute configuration path. Keep the generated `env.PYTHONPATH` when running from source so a GUI client can launch from its own directory. The shorter examples below assume the package is installed in the selected Python environment. For a separate disposable project use `python3 -m darkbox_foundry.cli mcp --demo --print-config`. To control an existing demo session, use its HTTP endpoint.

```bash
python3 -m darkbox_foundry.cli mcp --print-config --config /absolute/path/to/foundry.toml
```

- **Antigravity / Cursor / Generic `.mcp.json`** (drop into your client's MCP config or `.mcp.json`):
  ```json
  {
    "mcpServers": {
      "darkbox": {
        "command": "python3",
        "args": ["-m", "darkbox_foundry.cli", "mcp", "--config", "/absolute/path/to/foundry.toml"]
      }
    }
  }
  ```
  *(On Windows, replace `"python3"` with `"python"` or `"py"` and use `"C:/path/to/foundry.toml"`.)*

- **Claude Code CLI:**
  ```bash
  claude mcp add darkbox -- python3 -m darkbox_foundry.cli mcp --config /absolute/path/to/foundry.toml
  ```

- **OpenAI Codex CLI (`~/.codex/config.toml`):**
  ```toml
  [mcp_servers.darkbox]
  command = "python3"
  args = ["-m", "darkbox_foundry.cli", "mcp", "--config", "/absolute/path/to/foundry.toml"]
  ```

- **xAI Grok CLI / Any `stdio` MCP host:** Register the exact command `python3 -m darkbox_foundry.cli mcp --config /absolute/path/to/foundry.toml` as a `stdio` MCP server.

### Option B — Streamable HTTP `POST /mcp` + Built-in OAuth 2.1 DCR (Remote Server, Tailscale, or Web AI Clients)

Before approving access, check the client name and callback host on the [desktop](../screenshots/oauth-consent-1440.png) or [mobile](../screenshots/oauth-consent-390.png) consent page. Choose **Deny** for any unexpected request. A Vietnamese browser or `lang=vi` on the authorization request displays the [Vietnamese desktop](../screenshots/oauth-consent-vi-1440.png) or [mobile](../screenshots/oauth-consent-vi-390.png) form.

Start the HUD with an explicit Bearer token (or let DarkBox generate one at `ops_room_dir/mcp.token` with `0600` permissions):

```bash
python3 -m darkbox_foundry.cli -c foundry.toml serve --host 0.0.0.0 --port 8787 --mcp-token "<long-random-secret>"
```

- **Remote CLI / Desktop AI (over LAN or Tailscale):** Point your MCP HTTP client to `http://<your-host-or-tailscale-name>:8787/mcp` with header `Authorization: Bearer <long-random-secret>`.
- **Web AI Clients — Built-in Zero-Dependency OAuth 2.1 + DCR (RFC 7591) + PKCE (`S256`):**
  DarkBox serves `/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`, `/oauth/register`, `/oauth/authorize`, and `/oauth/token` natively (plus `HEAD /mcp` and HTTP `Transfer-Encoding: chunked`).
  1. Set an explicit `FOUNDRY_MCP_TOKEN` before starting behind a proxy. Route only `/mcp`, `/.well-known/oauth-*` and `/oauth/*` over **HTTPS**. Preserve the public Host and set `X-Forwarded-Proto: https`. Keep the HUD and `/api/*` private because they include account emails and operator controls. Clients must supply an S256 challenge, repeat the original redirect URI at exchange and replace the refresh token after each refresh.
  2. **Gemini Web (`gemini.google.com` -> `Settings` -> `Connectors` -> `+ Custom`):**
     - Paste `https://<your-domain>/mcp` into **MCP Server URL**.
     - Leave **Client ID** and **Client secret** **empty** (Gemini discovers DarkBox's OAuth 2.1 metadata and registers automatically via DCR).
     - Click **Next** -> confirm -> when DarkBox's **MCP Access** consent page opens, paste your **DarkBox MCP Token** and click **Authorize & Connect**.
     - All **12 DarkBox tools** appear immediately (`darkbox_projects`, `darkbox_status`, `darkbox_directive`, `darkbox_run_control`, `darkbox_screenshot`, etc.) so you can create projects, steer runs, or trigger a **Judge-only re-evaluation** (`darkbox_run_control(action="judge", mode="council")`, skipping Zone 1 builders) directly from Gemini Web!
  3. **ChatGPT Web & Claude.ai Web:** Add `https://<your-domain>/mcp` as a custom remote MCP connector; both support the same OAuth 2.1 DCR + PKCE `S256` flow (or static `Authorization: Bearer <token>` where supported).
- **Security rule:** Off-box requests to `POST /mcp` without a valid Bearer token or OAuth access token fail closed with **`HTTP 401`** and a RFC 9728 `WWW-Authenticate` header. Only the holder of the DarkBox MCP Token can approve the `/oauth/authorize` consent screen. MCP never exposes an arbitrary host root shell and never returns raw OAuth credentials.

---

## Direction 2 — Plug Any External Tool, Device, SSH Host, or External MCP INTO DarkBox (`Tools -> DarkBox`)

DarkBox intentionally avoids rigid device presets that fail when OS drivers or USB debugging are missing. Instead, it exposes universal attach ports (`[[tools]]` + `[environment]` in `foundry.toml`, HUD **`+ Attach Tool / Device`**, or MCP **`darkbox_tools`**) and automatically renders every probe + `usage_hint` into `/workspace/CAPABILITY_MAP.md` for all builders.

### 1. Android Phone or PC Emulator (ADB — Physical USB Phone, LDPlayer, BlueStacks, Android Studio Emulator)
1. Enable **USB Debugging** on a physical phone (or enable **ADB Debugging** inside LDPlayer / BlueStacks / Android Emulator settings).
2. Confirm on the host that `adb devices` prints `<serial> device` (not `unauthorized`).
3. Merge [`packs/mobile-adb.toml`](../packs/mobile-adb.toml) or add via **`+ Attach Tool / Device`**:
   - **Direct on PC (`backend = "local"`):** Builders call `adb -s <serial> ...` directly.
   - **Inside Docker (`backend = "docker"`):** Keep ADB on the host and point the container to your private host bridge (`extra_hosts = ["host.docker.internal:host-gateway"]`, `extra_env = { ADB_SERVER_SOCKET = "tcp:host.docker.internal:5037" }`) — never expose port `5037` publicly.

### 2. USB Hardware / Webcam / Serial / IoT Devices
- **Linux Docker:** Pass the specific host device path under `[environment]` after verifying permissions:
  ```toml
  [environment]
  extra_devices = ["/dev/video0", "/dev/ttyUSB0"]
  ```
- **Windows / macOS:** Docker Desktop does not pass USB/webcam devices directly into Linux containers. Either run `backend = "local"` on the host OS or expose a tiny local HTTP/RTSP/MCP bridge on the host and register its URL in `[[tools]]` with a clear `usage_hint`.

### 3. Direct SSH or Tailscale SSH Targets
- **Run the entire Zone 1 Sandbox on a remote Linux VM / server over Direct SSH or Tailscale SSH:** Set `backend = "ssh"` and configure `[ssh]` (`host`, `user`, `port`, `key_path`, `remote_workspace`) in `foundry.toml`. Both standard LAN/VPS SSH and Tailscale SSH hostnames/IPs work identically.
- **Give Zone 1 access to an external SSH host or tunneled service:** Declare a `[[tools]]` entry (`kind = "ssh"`, `endpoint = "ssh://user@example-host"`, `check_cmd = "ssh -o BatchMode=yes user@example-host true"`, `usage_hint = "Use SSH alias or forwarded local port to run remote checks"`).

### 4. Connecting Another External MCP Server (Browser, Database, Cloud, Custom Hardware)
Run any external HTTP/SSE MCP server on the host (or behind a private tunnel) and declare it via [`packs/mcp-and-bridge.toml`](../packs/mcp-and-bridge.toml) or **`+ Attach Tool / Device`**:

```toml
[[tools]]
name = "custom-hardware-mcp"
kind = "mcp"
endpoint = "http://127.0.0.1:3100/health"
check_cmd = "python3 -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:3100/health', timeout=3)\""
usage_hint = "External MCP endpoint at http://127.0.0.1:3100/sse (or http://host.docker.internal:3100/sse from Docker Zone 1)."
description = "Custom host-side MCP server bridging local hardware or internal apps."
```

Click **`Refresh Capabilities`** (or call MCP `darkbox_tools(action="refresh")`) anytime you plug in a new device or start a bridge — `/workspace/CAPABILITY_MAP.md` updates immediately for the next round.

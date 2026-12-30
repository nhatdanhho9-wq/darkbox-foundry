"""Host names used by the HUD listener and its local clients."""


def bind_host(host: str) -> str:
    # Pin localhost to loopback before deciding whether MCP requires a token.
    return "127.0.0.1" if host.lower() in ("localhost", "localhost.") else host


def client_host(host: str) -> str:
    if host == "::":
        return "::1"
    return "127.0.0.1" if host in ("", "0.0.0.0") else bind_host(host)


def hud_url(host: str, port: int) -> str:
    host = client_host(host)
    if ":" in host:
        host = f"[{host}]"
    return f"http://{host}:{port}"

"""Real HTTP targets for the remote MCP checks, including an offline verifier."""
import errno
import ipaddress
import socket


def remote_mcp_target() -> tuple[str, dict[str, str]]:
    """Use a routed interface if available, otherwise test a reverse proxy on loopback."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            # Ask the kernel for a source address. UDP connect sends no packets.
            sock.connect(("192.0.2.1", 9))
        except OSError as exc:
            if exc.errno != errno.ENETUNREACH:
                raise
            # Docker --network none has no off-box interface. Keep the real
            # HTTP challenge, including on the independent child server.
            return "127.0.0.1", {"Host": "remote.example"}
        host = sock.getsockname()[0]
    if ipaddress.ip_address(host).is_loopback:
        raise AssertionError("expected a non-loopback route")
    return host, {}

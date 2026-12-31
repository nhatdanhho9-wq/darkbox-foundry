"""Bounded HTTP request framing shared by MCP and OAuth."""
import re


def read_http_body(handler, *, limit):
    stream = handler.rfile
    lengths = handler.headers.get_all("Content-Length", [])
    transfers = handler.headers.get_all("Transfer-Encoding", [])
    if not transfers:
        if len(lengths) > 1 or (lengths and not re.fullmatch("[0-9]+", lengths[0])):
            raise ValueError("Invalid content length")
        size = int(lengths[0]) if lengths else 0
        if size > limit:
            raise OverflowError
        body = stream.read(size)
        if len(body) != size:
            raise ValueError("Incomplete request")
        return body

    if lengths or len(transfers) != 1 or transfers[0].lower().strip() != "chunked":
        raise ValueError("Ambiguous transfer encoding")
    body = bytearray()
    while True:
        line = stream.readline(1024)
        digits = line[:-2].split(b";", 1)[0]
        if not line.endswith(b"\r\n") or not re.fullmatch(b"[0-9a-fA-F]+", digits):
            raise ValueError("Invalid chunk length")
        size = int(digits, 16)
        if len(body) + size > limit:
            raise OverflowError
        if not size:
            for _ in range(64):
                line = stream.readline(1024)
                if line == b"\r\n":
                    return bytes(body)
                if not line.endswith(b"\r\n"):
                    break
            raise ValueError("Invalid trailers")
        chunk = stream.read(size)
        if len(chunk) != size or stream.read(2) != b"\r\n":
            raise ValueError("Incomplete chunk")
        body.extend(chunk)

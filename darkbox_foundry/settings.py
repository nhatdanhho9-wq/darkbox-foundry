"""Surgical TOML changes and restricted probes for API-supplied tool definitions."""
from __future__ import annotations

import json
import re
import tomllib
from urllib.parse import urlsplit

from .capabilities import ToolSpec


MAX_ROUNDS = 12


def round_count(value: int) -> int:
    if type(value) is not int or not 1 <= value <= MAX_ROUNDS:
        raise ValueError(f"max_rounds must be an integer from 1 to {MAX_ROUNDS}.")
    return value


def language(value):
    if value not in ("en", "vi"):
        raise ValueError("Language must be en or vi.")
    return value


def report_name(value):
    return "Vietnamese" if language(value) == "vi" else "English"


def _literal(value):
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def patch_table(text: str, table: str, patch: dict) -> str:
    """Keep unrelated values and comments intact. Reject ambiguous TOML rewrites."""
    expected = tomllib.loads(text)
    if table not in expected:
        text = text.rstrip() + f"\n\n[{table}]\n"
    expected.setdefault(table, {}).update(patch)
    lines = text.splitlines(keepends=True)
    start = next((i+1 for i, s in enumerate(lines)
                  if re.fullmatch(rf"\s*\[\s*{re.escape(table)}\s*\]\s*(?:#.*)?\s*", s)), None)
    if start is None:
        raise ValueError("Expected an explicit TOML table.")
    stop = next((i for i in range(start, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    for key, value in patch.items():
        if not re.fullmatch(r"[a-z_]+", key):
            raise ValueError("Invalid setting.")
        new = f"{key} = {_literal(value)}\n"
        for i in range(start, stop):
            if re.match(rf"\s*{key}\s*=", lines[i]):
                # Consume multiline arrays as one value.
                for end in range(i+1, len(lines)+1):
                    try:
                        tomllib.loads("".join(lines[i:end]))
                    except ValueError:
                        continue
                    lines[i:end] = [new] + [""] * (end-i-1)
                    break
                break
        else:
            lines.insert(start, new)
            stop += 1
    result = "".join(lines)
    if tomllib.loads(result) != expected:
        raise ValueError("Cannot safely edit these TOML settings.")
    return result


def patch_tool(text: str, name: str, tool: ToolSpec | None) -> str:
    """Update one local tool without copying pack declarations into foundry.toml."""
    expected = tomllib.loads(text)
    items = expected.get("tools", [])
    remaining = [t for t in items if t.get("name") != name]
    if not tool and len(remaining) == len(items):
        raise ValueError("Remove inherited tools in their source pack.")
    if len(remaining) != len(items):
        parts = re.split(r"(?m)(?=^[ \t]*\[)", text)
        text = "".join(p for p in parts if not (
            re.match(r"\s*\[\[\s*tools\s*\]\]", p)
            and tomllib.loads(p)["tools"][0].get("name") == name))
    if tool:
        remaining.append(tool.to_dict())
        text = text.rstrip() + "\n\n[[tools]]\n" + "".join(
            f"{k} = {_literal(v)}\n" for k, v in tool.to_dict().items())
    if remaining:
        expected["tools"] = remaining
    else:
        expected.pop("tools", None)
    if tomllib.loads(text) != expected:
        raise ValueError("Cannot safely edit these TOML tool declarations.")
    return text


def tool_request(body, remove=False):
    """Only preapproved non-interactive probes may be introduced over the network."""
    raw = body.get("tool", body)
    if not isinstance(raw, dict):
        raise ValueError("Expected a tool definition.")
    name = raw.get("name")
    if not isinstance(name, str) or not re.fullmatch(r"[\w][\w .+-]{0,95}", name.strip()):
        raise ValueError("Enter a short tool name.")
    name = name.strip()
    if remove:
        return name, None, {}
    fields = {}
    for k in ("kind", "description", "usage_hint", "endpoint", "check_cmd"):
        value = raw.get(k, "")
        if k == "check_cmd" and isinstance(value, list) and all(isinstance(v, str) for v in value):
            value = " ".join(value)
        if not isinstance(value, str) or len(value) > 1500 or "\x00" in value:
            raise ValueError(f"Invalid {k}.")
        fields[k] = value.strip()
    fields["kind"] = fields["kind"] or "cli"
    command = fields["check_cmd"]
    if command and not re.fullmatch(
        r"(?:python3?|node|npm|git|playwright|docker|go|rustc|cargo|adb|ffmpeg|flutter|anchor|solana|cmake|make|java|gcc|clang|rg|uv|ollama) (?:--version|-V)"
        r"|python3? -I --version|ffmpeg -version|adb (?:devices|version)|go version"
        r"|nvidia-smi (?:--version|--query-gpu=name,memory\.total --format=csv,noheader)", command
    ):
        raise ValueError("Use a version probe such as python3 --version, adb devices, or an HTTP endpoint.")
    if fields["endpoint"]:
        url = urlsplit(fields["endpoint"])
        if url.username is not None or url.password is not None or url.query or url.fragment:
            raise ValueError("Supply an endpoint without credentials, query or fragment.")
    raw_env = body.get("environment")
    if raw_env is not None and not isinstance(raw_env, dict):
        raise ValueError("Unsupported environment override.")
    env = dict(raw_env or {})
    env_keys = ("gpu", "extra_devices", "extra_ports", "extra_hosts", "extra_mounts")
    for k in env_keys:
        if k in body and k not in env:
            env[k] = body[k]
    patterns = {
        "extra_devices": r"/dev/(?:video|ttyUSB|ttyACM|ttyS|hidraw|dri/renderD)\d+",
        "extra_ports": r"(?:127\.0\.0\.1:)?\d{1,5}:\d{1,5}(?:/(?:udp|tcp))?",
        "extra_hosts": r"[a-zA-Z0-9.-]+:(?:host-gateway|[0-9a-fA-F:.]+)",
        "extra_mounts": r"\./[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*:/[a-zA-Z0-9_/-]+:ro",
    }
    if set(env) - {"gpu", *patterns}:
        raise ValueError("Unsupported environment override.")
    if "gpu" in env and not isinstance(env["gpu"], bool):
        raise ValueError("gpu requires a boolean.")
    for key, pattern in patterns.items():
        values = env.get(key, [])
        if not isinstance(values, list) or len(values) > 32 or not all(
            isinstance(v, str) and re.fullmatch(pattern, v) for v in values
        ):
            raise ValueError(f"Unsupported {key}. Configure trusted exceptions in foundry.toml.")
    return name, ToolSpec(name, **fields), env

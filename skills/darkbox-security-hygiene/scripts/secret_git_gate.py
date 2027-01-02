#!/usr/bin/env python3
"""DarkBox Hard Skill — Deterministic Secret, Archive & Git-History Hygiene Gate.

Zero external dependencies (Python 3.11+ stdlib). Returns structured JSON on stdout
and exits 0 when clean or 1 when any secret, forbidden file, archive leak, private IP,
or Git history secret is detected.
"""
from __future__ import annotations

import argparse
import gzip
import io
import ipaddress
import json
import pathlib
import re
import subprocess
import sys
import zipfile
from typing import Any, Dict, List, Sequence, Tuple

SKIP_DIRS = frozenset({
    ".git", ".venv", "venv", ".evo-venv", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next", ".nuxt", "target", "dist", "build",
})
ALLOWED_ENV_TEMPLATES = frozenset({".env.example", ".env.sample", ".env.template", ".env.dist"})
FORBIDDEN_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".jks", ".kdbx")
FORBIDDEN_NAMES = frozenset({"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", ".netrc", ".npmrc", ".pypirc"})
MAX_FILE_BYTES = 250_000
MAX_ARCHIVE_BYTES = 2_000_000
MAX_ARCHIVE_MEMBERS = 64

SECRET_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("private_key_header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----")),
    ("github_pat", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("openai_key", re.compile(r"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{24,}\b")),
    ("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{16,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("telegram_bot_token", re.compile(r"\b\d{8,11}:AA[0-9A-Za-z_-]{30,}\b")),
)
IPV4_RE = re.compile(r"(?<![0-9.])(\d{1,3}(?:\.\d{1,3}){3})(?![0-9.])")
DOC_NETWORKS = (
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
)
RFC1918_NETS = (
    ipaddress.IPv4Network(((10 << 24), 8)),
    ipaddress.IPv4Network(((172 << 24) | (16 << 16), 12)),
    ipaddress.IPv4Network(((192 << 24) | (168 << 16), 16)),
)
CGNAT_NET = ipaddress.IPv4Network(((100 << 24) | (64 << 16), 10))


def _is_disallowed_ip(ip_str: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if not isinstance(addr, ipaddress.IPv4Address):
        return False
    if addr.is_loopback or addr.is_unspecified or addr.is_link_local:
        return False
    if any(addr in net for net in DOC_NETWORKS):
        return False
    return any(addr in net for net in RFC1918_NETS) or (addr in CGNAT_NET)


def scan_text(label: str, text: str, *, check_private_ips: bool = False) -> List[str]:
    hits: List[str] = []
    for name, rx in SECRET_PATTERNS:
        if rx.search(text):
            hits.append(f"{label}:{name}")
    if check_private_ips:
        for m in IPV4_RE.finditer(text):
            ip_s = m.group(1)
            if _is_disallowed_ip(ip_s):
                hits.append(f"{label}:private_ip:{ip_s}")
                break
    return hits


def _scan_bytes(label: str, data: bytes, *, check_private_ips: bool) -> List[str]:
    if b"\x00" in data[:4096]:
        return []
    return scan_text(label, data.decode("utf-8", errors="ignore"), check_private_ips=check_private_ips)


def _scan_archive(path: pathlib.Path, rel: str, *, check_private_ips: bool) -> List[str]:
    hits: List[str] = []
    low = path.name.lower()
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        return hits
    try:
        if low.endswith(".gz") and not low.endswith(".tar.gz"):
            with gzip.open(path, "rb") as gz:
                blob = gz.read(MAX_FILE_BYTES)
            hits.extend(_scan_bytes(f"{rel}!<gz>", blob, check_private_ips=check_private_ips))
        elif low.endswith(".zip"):
            with zipfile.ZipFile(path, "r") as zf:
                for info in zf.infolist()[:MAX_ARCHIVE_MEMBERS]:
                    if info.is_dir() or info.file_size > MAX_FILE_BYTES:
                        continue
                    # Skip zip symlinks (Unix mode 0120000)
                    if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                        continue
                    blob = zf.read(info)
                    hits.extend(_scan_bytes(f"{rel}!{info.filename}", blob, check_private_ips=check_private_ips))
    except (OSError, zipfile.BadZipFile, EOFError):
        return hits
    return hits


def scan_git_history(root: pathlib.Path, *, check_private_ips: bool = False) -> List[str]:
    if not (root / ".git").exists():
        return []
    rev = subprocess.run(
        ["git", "-C", str(root), "rev-list", "--objects", "--all"],
        capture_output=True, text=True, timeout=60,
    )
    if rev.returncode != 0:
        return []
    oid_map: Dict[str, str] = {}
    for line in rev.stdout.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            oid_map[parts[0]] = parts[1]
    if not oid_map:
        return []
    proc = subprocess.Popen(
        ["git", "-C", str(root), "cat-file", "--batch"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    assert proc.stdin and proc.stdout
    for oid in oid_map:
        proc.stdin.write((oid + "\n").encode("ascii"))
    proc.stdin.close()

    hits: List[str] = []
    while True:
        hdr = proc.stdout.readline()
        if not hdr:
            break
        tokens = hdr.decode("ascii", errors="replace").strip().split()
        if len(tokens) < 3 or tokens[1] == "missing":
            continue
        oid, obj_type, size_s = tokens[0], tokens[1], tokens[2]
        size = int(size_s)
        blob = proc.stdout.read(size)
        proc.stdout.read(1)  # trailing LF
        if obj_type != "blob" or size > MAX_FILE_BYTES:
            continue
        rel = oid_map.get(oid, oid[:12])
        hits.extend(_scan_bytes(f"git-history:{oid[:10]}:{rel}", blob, check_private_ips=check_private_ips))
        if len(hits) >= 40:
            break
    proc.wait(timeout=30)
    return hits


def scan_workspace(
    root: pathlib.Path,
    *,
    check_private_ips: bool = False,
    check_git_history: bool = False,
) -> Dict[str, Any]:
    root = root.resolve()
    hits: List[str] = []
    scanned_files = 0
    for path in sorted(root.rglob("*")):
        rel_p = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel_p.parts) or path.is_symlink() or not path.is_file():
            continue
        rel = rel_p.as_posix()
        name_low = path.name.lower()
        scanned_files += 1
        if (
            name_low in FORBIDDEN_NAMES
            or ((name_low == ".env" or name_low.startswith(".env.")) and name_low not in ALLOWED_ENV_TEMPLATES)
            or any(name_low.endswith(sfx) for sfx in FORBIDDEN_SUFFIXES)
        ):
            hits.append(f"{rel}:forbidden_secret_file")
            continue
        if name_low.endswith((".zip", ".gz")):
            hits.extend(_scan_archive(path, rel, check_private_ips=check_private_ips))
            continue
        try:
            size = path.stat().st_size
            if size > MAX_FILE_BYTES:
                continue
            blob = path.read_bytes()
        except OSError:
            continue
        hits.extend(_scan_bytes(rel, blob, check_private_ips=check_private_ips))

    if check_git_history:
        hits.extend(scan_git_history(root, check_private_ips=check_private_ips))

    deduped = sorted(set(hits))
    return {
        "clean": len(deduped) == 0,
        "root": str(root),
        "scanned_files": scanned_files,
        "checked_git_history": bool(check_git_history),
        "checked_private_ips": bool(check_private_ips),
        "hits": deduped,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DarkBox Hard Skill — Secret, Archive & Git-History Gate")
    parser.add_argument("--root", default=".", help="Workspace root directory to scan (default: .)")
    parser.add_argument("--check-private-ips", action="store_true", help="Flag private RFC1918 and CGNAT IPv4 addresses")
    parser.add_argument("--check-git-history", action="store_true", help="Scan all reachable Git object history")
    args = parser.parse_args(argv)
    report = scan_workspace(
        pathlib.Path(args.root),
        check_private_ips=args.check_private_ips,
        check_git_history=args.check_git_history,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["clean"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

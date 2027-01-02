#!/usr/bin/env python3
"""DarkBox Hard Skill — Deterministic Secret, Archive & Git-History Hygiene Gate.

Zero external dependencies (Python 3.11+ stdlib). Returns structured JSON on stdout
and exits 0 when clean or 1 when any secret, forbidden file, archive leak, private IP,
or Git history secret is detected.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import pathlib
import re
import subprocess
import zipfile
import zlib
from typing import Any, BinaryIO, Dict, List, Optional, Sequence, Tuple

SKIP_DIRS = frozenset({
    ".git", ".venv", "venv", ".venvs", ".evo-venv", "node_modules", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next", ".nuxt", "target",
})
ALLOWED_ENV_TEMPLATES = frozenset({".env.example", ".env.sample", ".env.template", ".env.dist"})
FORBIDDEN_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".jks", ".kdbx")
FORBIDDEN_NAMES = frozenset({"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", ".netrc", ".npmrc", ".pypirc"})
MAX_ARCHIVE_BYTES = 2_000_000
# Separate processing limit across all layers, including intermediate archives.
# A large number of highly compressed wrappers can contain almost no leaf data.
MAX_EXPANDED_BYTES = 2_000_000
MAX_ARCHIVE_MEMBERS = 1024
MAX_ARCHIVE_DEPTH = 4

SECRET_PATTERNS = (
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |ENCRYPTED |PGP )?PRIVATE KEY-----")),
    # These distinctive prefixes also occur next to arbitrary bytes in binary files.
    ("github_token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}")),
    ("openai_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}\b")),
    ("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("aws_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{16,}\b")),
    ("telegram_bot_token", re.compile(r"\b\d{8,11}:AA[0-9A-Za-z_-]{30,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
)
PRIVATE_IP_PATTERNS = (
    (
        "private_lan_ip",
        re.compile(r"(?<![\d.])192\.168\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![\d.])"),
    ),
    (
        "private_lan_ip",
        re.compile(r"(?<![\d.])10\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![\d.])"),
    ),
    (
        "private_cgnat_ip",
        re.compile(r"(?<![\d.])100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![\d.])"),
    ),
    (
        "private_lan_ip",
        re.compile(r"(?<![\d.])172\.(?:1[6-9]|2\d|3[01])\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![\d.])"),
    ),
)

# Byte patterns also work after non-UTF8 data. A chunk overlap covers the
# longest required token prefix and its context, including a split PEM header.
# Search for required literals first. This avoids repeating a regex word
# boundary check at every byte of media files. New rules default to a full scan.
_SECRET_LITERALS = {
    "github_token": (b"gh", b"github_pat_"), "aws_key": (b"AKIA", b"ASIA"),
    "private_key": b"-----BEGIN ", "openai_key": b"sk-",
    "anthropic_key": b"sk-ant-", "telegram_bot_token": b":AA", "slack_token": b"xox", "google_api_key": b"AIza",
}
_SECRET_BYTES = tuple((label, _SECRET_LITERALS.get(label, b""), re.compile(rx.pattern.encode("ascii")))
                      for label, rx in SECRET_PATTERNS)


_IP_BYTES = tuple((label, prefix, re.compile(rx.pattern.encode("ascii")))
                  for prefix, (label, rx) in zip((b"192.168.", b"10.", b"100.", b"172."),
                                                 PRIVATE_IP_PATTERNS, strict=True))
_CLI_LABELS = {
    "github_token": "github_pat", "aws_key": "aws_access_key", "private_key": "private_key_header",
    "private_lan_ip": "private_ip", "private_cgnat_ip": "private_ip",
}


_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,}\b")


def redact_secret_patterns(text: str) -> str:
    for _, pattern in SECRET_PATTERNS + PRIVATE_IP_PATTERNS:
        text = pattern.sub("[redacted]", text)
    return _EMAIL.sub("[redacted]", text)


def scan_secret_stream(stream: BinaryIO, size: Optional[int] = None, *,
                       check_private_ips: bool = False, prefix: bytes = b"",
                       profile_match=None, profile_overlap: int = 128, profile_hashes=()) -> List[str]:
    """Read one file or one size-delimited Git object, including arbitrary binary bytes."""
    tail = prefix
    profile_tail = prefix
    profile_label = None
    digest = hashlib.sha256(prefix) if profile_hashes else None
    found: List[str] = []
    rules = _SECRET_BYTES + _IP_BYTES if check_private_ips else _SECRET_BYTES
    while size is None or size > 0:
        chunk = stream.read(262144 if size is None else min(size, 262144))
        if not chunk:
            if size is not None:
                raise EOFError("Incomplete Git object")
            break
        if size is not None:
            size -= len(chunk)
        if digest is not None:
            digest.update(chunk)
        if profile_match and not profile_label:
            # The matcher accepts whitespace-wrapped encodings. Keep enough
            # non-whitespace bytes to bridge even a whole chunk of line breaks.
            window = profile_tail + chunk
            profile_label = profile_match(window)
            profile_tail = window.translate(None, b" \t\r\n\v\f")[-max(1, profile_overlap):]
        data = tail + chunk
        for label, literal, rx in rules:
            present = any(part in data for part in literal) if isinstance(literal, tuple) else literal in data
            if label not in found and present and rx.search(data):
                found.append(label)
        tail = data[-128:]
    if digest is not None and digest.hexdigest() in profile_hashes:
        found.append("profile_auth_file_copy")
    elif profile_label:
        found.append(profile_label)
    return found


def iter_files(root: pathlib.Path, skip_dirs=SKIP_DIRS, *, onerror=None):
    """Prune excluded trees before descending. Never open symlinks, sockets or FIFOs."""
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
        parent = pathlib.Path(directory)
        dirs[:] = [d for d in sorted(dirs) if d not in skip_dirs and not (parent / d).is_symlink()]
        for name in sorted(names):
            path = parent / name
            if not path.is_symlink() and path.is_file():
                yield path


def forbidden_name(name: str) -> bool:
    low = pathlib.PurePosixPath(str(name).replace("\\", "/")).name.lower()
    return (low in FORBIDDEN_NAMES or low.endswith(FORBIDDEN_SUFFIXES)
            or (low == ".env" or low.startswith(".env.")) and low not in ALLOWED_ENV_TEMPLATES)


def _format_hits(label: str, labels: Sequence[str]) -> List[str]:
    return [f"{redact_secret_patterns(label)}:{_CLI_LABELS.get(kind, kind)}" for kind in labels]


def scan_text(label: str, text: str, *, check_private_ips: bool = False) -> List[str]:
    return _format_hits(label, scan_secret_stream(io.BytesIO(text.encode()), check_private_ips=check_private_ips))


def _payload_kind(data: bytes, suffix: str = "") -> str:
    """Classify a nested blob. Magic or a claiming suffix; unknown bytes stay leaves."""
    if data.startswith(b"\x1f\x8b") or suffix in {".gz", ".tgz"}:
        return "gz"
    if data.startswith(b"PK\x03\x04") or suffix == ".zip":
        return "zip"
    return ""


def scan_payload(stream: BinaryIO, size: int, *, check_private_ips: bool, suffix: str = "",
                 profile_match=None, max_profile_bytes: int = 0,
                 profile_overlap: int = 128, profile_hashes=()) -> List[Tuple[str, str]]:
    """Inspect one file or Git object, including nested ZIP and gzip members.

    One shared budget covers every level: ``MAX_ARCHIVE_BYTES`` uncompressed leaf
    bytes, ``MAX_ARCHIVE_MEMBERS`` ZIP central-directory entries, and
    ``MAX_ARCHIVE_DEPTH`` opened archives. Archive wrappers are not charged twice.
    A separate ``MAX_EXPANDED_BYTES`` work limit includes all intermediate bytes.
    A gzip blob or ZIP member larger than ``MAX_ARCHIVE_BYTES`` is refused before
    it is expanded. Crossing a budget or hitting an unreadable archive is a hit,
    so a secret past the cap cannot look clean.
    """
    prefix = stream.read(min(size, 4))
    if len(prefix) != min(size, 4):
        raise EOFError("Incomplete file")
    kind = _payload_kind(prefix, suffix)
    if not kind and (not profile_match or size > max(max_profile_bytes, len(prefix))):
        labels = scan_secret_stream(
            stream, size - len(prefix), check_private_ips=check_private_ips, prefix=prefix,
            profile_match=profile_match, profile_overlap=profile_overlap, profile_hashes=profile_hashes,
        )
        return [("", label) for label in labels]
    if kind and size > MAX_ARCHIVE_BYTES:
        scan_secret_stream(stream, size - len(prefix))
        return [("", "archive_limit")]
    raw = prefix + stream.read(size - len(prefix))
    if len(raw) != size:
        raise EOFError("Incomplete file")

    hits: List[Tuple[str, str]] = []
    budget = {"bytes": MAX_ARCHIVE_BYTES, "members": MAX_ARCHIVE_MEMBERS, "work": MAX_EXPANDED_BYTES}

    def limit() -> bool:
        if not any(label == "archive_limit" for _, label in hits):
            hits.append(("", "archive_limit"))
        return True

    def inspect(member: str, data: bytes, container_kind: str) -> None:
        labels = scan_secret_stream(io.BytesIO(data), check_private_ips=check_private_ips)
        hits.extend((member, label) for label in labels)
        if profile_match:
            match = profile_match(data)
            if match:
                hits.append((member, f"{match}_{container_kind}" if member else match))

    def open_archive(data: bytes, archive_kind: str, depth: int, member: str, charge_member: bool) -> bool:
        if depth > MAX_ARCHIVE_DEPTH:
            return limit()
        try:
            if archive_kind == "gz":
                if charge_member:
                    if budget["members"] < 1:
                        return limit()
                    budget["members"] -= 1
                room = min(MAX_ARCHIVE_BYTES, budget["work"])
                with gzip.GzipFile(fileobj=io.BytesIO(data)) as archive:
                    blob = archive.read(room + 1)
                if len(blob) > room:
                    return limit()
                budget["work"] -= len(blob)
                child = f"{member}!<gz>" if member else "!<gz>"
                child_kind = _payload_kind(blob, "")
                if child_kind:
                    if depth + 1 > MAX_ARCHIVE_DEPTH:
                        return limit()
                    inspect(child, blob, "gz")
                    return open_archive(blob, child_kind, depth + 1, child, False)
                if len(blob) > budget["bytes"]:
                    return limit()
                budget["bytes"] -= len(blob)
                inspect(child, blob, "gz")
                return False
            if archive_kind != "zip":
                return False
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                entries = archive.infolist()
                if len(entries) > budget["members"]:
                    return limit()
                budget["members"] -= len(entries)
                for info in entries:
                    child = f"{member}!{info.filename}" if member else f"!{info.filename}"
                    if info.is_dir() and not info.file_size:
                        continue
                    if forbidden_name(info.filename):
                        hits.append((child, "forbidden_secret_file"))
                    name_labels = scan_secret_stream(
                        io.BytesIO(info.filename.encode("utf-8", "surrogateescape")),
                        check_private_ips=check_private_ips,
                    )
                    hits.extend((child, label) for label in name_labels)
                    if info.file_size > min(MAX_ARCHIVE_BYTES, budget["work"]):
                        return limit()
                    budget["work"] -= info.file_size
                    try:
                        payload = archive.read(info)
                    except (RuntimeError, zipfile.BadZipFile, zlib.error, EOFError):
                        hits.append((child, "unreadable_archive"))
                        continue
                    if len(payload) > MAX_ARCHIVE_BYTES:
                        return limit()
                    suffix_name = pathlib.PurePosixPath(info.filename.replace("\\", "/")).suffix.lower()
                    child_kind = _payload_kind(payload, suffix_name)
                    if child_kind:
                        if depth + 1 > MAX_ARCHIVE_DEPTH:
                            return limit()
                        inspect(child, payload, "zip")
                        if open_archive(payload, child_kind, depth + 1, child, False):
                            return True
                        continue
                    need = max(info.file_size, len(payload))
                    if need > budget["bytes"]:
                        return limit()
                    budget["bytes"] -= need
                    inspect(child, payload, "zip")
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, EOFError, zlib.error):
            hits.append((member, "unreadable_archive"))
        return False

    inspect("", raw, kind)
    if kind:
        open_archive(raw, kind, 1, "", kind == "gz")
    return hits


def scan_git_objects(root: pathlib.Path, revision: str, *, check_private_ips: bool = False,
                     git: Sequence[str] = ("git",),
                     profile_match=None, max_profile_bytes: int = 0,
                     profile_overlap: int = 128, profile_hashes=()) -> List[Tuple[str, str]]:
    """Stream revision IDs directly into cat-file while draining its output concurrently."""
    base = [*git, "--no-replace-objects"]
    listing = [*base, "rev-list", "--objects", "--no-object-names", revision]
    hits: List[Tuple[str, str]] = []
    count = 0
    with subprocess.Popen(listing, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as ids:
        with subprocess.Popen([*base, "cat-file", "--batch"], cwd=root, stdin=ids.stdout,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as reader:
            ids.stdout.close()
            stream = reader.stdout
            while header := stream.readline(128):
                fields = header.split()
                if len(fields) != 3 or not fields[2].isdigit():
                    raise ValueError("Invalid Git object header")
                if not count and revision != "--all" and fields[0] != revision.encode("ascii"):
                    raise ValueError("Unexpected first Git object")
                labels = scan_payload(
                    stream, int(fields[2]), check_private_ips=check_private_ips,
                    profile_match=profile_match, max_profile_bytes=max_profile_bytes,
                    profile_overlap=profile_overlap, profile_hashes=profile_hashes,
                )
                if stream.read(1) != b"\n":
                    raise ValueError("Incomplete Git object")
                if len(hits) < 40:
                    hits.extend((fields[0][:12].decode("ascii"), label) for _, label in labels)
                count += 1
            if reader.wait() or ids.wait() or (not count and revision != "--all"):
                raise ValueError("Could not read Git history")
    return hits


def scan_git_history(root: pathlib.Path, *, check_private_ips: bool = False) -> List[str]:
    if not (root / ".git").exists():
        return ["git-history:missing_repository"]
    try:
        objects = scan_git_objects(root, "--all", check_private_ips=check_private_ips)
    except (OSError, EOFError, ValueError, subprocess.SubprocessError):
        return ["git-history:unreadable"]
    return [f"git-history:{oid}:{_CLI_LABELS.get(kind, kind)}" for oid, kind in objects]


def scan_workspace(
    root: pathlib.Path,
    *,
    check_private_ips: bool = False,
    check_git_history: bool = False,
) -> Dict[str, Any]:
    root = root.resolve()
    hits: List[str] = []
    scanned_files = 0
    for path in iter_files(root, onerror=lambda err: hits.append("unreadable_directory")):
        rel = path.relative_to(root).as_posix()
        scanned_files += 1
        if forbidden_name(path.name):
            hits.extend(_format_hits(rel, ["forbidden_secret_file"]))
            continue
        hits.extend(scan_text("filename", rel, check_private_ips=check_private_ips))
        try:
            with path.open("rb") as stream:
                labels = scan_payload(stream, os.fstat(stream.fileno()).st_size,
                                      check_private_ips=check_private_ips, suffix=path.suffix.lower())
                for member, kind in labels:
                    hits.extend(_format_hits(rel + member, [kind]))
        except (OSError, EOFError):
            hits.extend(_format_hits(rel, ["unreadable_file"]))

    if check_git_history:
        hits.extend(scan_git_history(root, check_private_ips=check_private_ips))

    return {
        "clean": not hits,
        "root": redact_secret_patterns(str(root)),
        "scanned_files": scanned_files,
        "checked_git_history": bool(check_git_history),
        "checked_private_ips": bool(check_private_ips),
        "hits": sorted(set(hits)),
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

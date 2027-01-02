"""Shared profile-fingerprint merging and text redaction (Single Source of Truth).

Reuses ``judge.collect_profile_fingerprints``, ``judge._match_fingerprint_payload``,
and ``hygiene.redact_secret_patterns`` so SSH Arsenal pulls, Builder stdout fallbacks,
authored inbox reports, ``BOARD.md``, Command Advisor, and live HUD responses share one
consistent fail-closed secret filter.
"""
from __future__ import annotations

import hashlib
import pathlib
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .hygiene import redact_secret_patterns
from .judge import _match_fingerprint_payload, collect_profile_fingerprints


def merge_profile_fingerprints(*fps: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Combine multiple fingerprint dicts without losing hashes or encoded variants."""
    file_hashes: Set[str] = set()
    encoded_variants: List[Tuple[str, bytes, bool]] = []
    seen_variants: Set[Tuple[str, bytes, bool]] = set()
    raw_set: Set[str] = set()
    for fp in fps:
        if not fp:
            continue
        file_hashes.update(fp.get("file_hashes") or ())
        for item in fp.get("encoded_variants") or ():
            if item not in seen_variants:
                seen_variants.add(item)
                encoded_variants.append(item)
        raw_set.update(fp.get("raw_secrets") or ())
    raw_secrets = sorted(raw_set, key=len, reverse=True)
    return {
        "file_hashes": file_hashes,
        "encoded_variants": encoded_variants,
        "raw_secrets": raw_secrets,
        "secret_count": len(raw_secrets),
    }


def collect_roster_profile_fingerprints(
    primary_dirs: Sequence[pathlib.Path],
    extra_dirs: Sequence[pathlib.Path] = (),
    *,
    max_file_bytes: int = 250_000,
) -> Dict[str, Any]:
    """Collect fingerprints for primary profiles first, then merge optional extra roles."""
    primary_list = [pathlib.Path(p).expanduser() for p in primary_dirs if p]
    primary_fp = (
        collect_profile_fingerprints(primary_list, max_file_bytes=max_file_bytes)
        if primary_list
        else merge_profile_fingerprints()
    )
    if not extra_dirs:
        return primary_fp
    seen: Set[pathlib.Path] = set()
    for p in primary_list:
        try:
            seen.add(p.resolve())
        except OSError:
            pass
    extras: List[pathlib.Path] = []
    for raw in extra_dirs:
        if not raw:
            continue
        cand = pathlib.Path(raw).expanduser()
        try:
            resolved = cand.resolve()
        except OSError:
            continue
        if resolved not in seen:
            seen.add(resolved)
            extras.append(cand)
    if not extras:
        return primary_fp
    extra_fp = collect_profile_fingerprints(extras, max_file_bytes=max_file_bytes)
    return merge_profile_fingerprints(primary_fp, extra_fp)


def _has_fingerprints(fingerprints: Optional[Dict[str, Any]]) -> bool:
    return bool(
        fingerprints
        and (
            fingerprints.get("file_hashes")
            or fingerprints.get("encoded_variants")
            or fingerprints.get("raw_secrets")
        )
    )


def profile_scan_kwargs(
    fingerprints: Optional[Dict[str, Any]],
    *,
    max_profile_bytes: int = 250_000,
) -> Dict[str, Any]:
    """Build keyword arguments for ``scan_payload`` / ``scan_git_objects`` from profile fingerprints."""
    if not _has_fingerprints(fingerprints):
        return {}
    assert fingerprints is not None
    overlap = max((len(v) for _, v, _ in fingerprints.get("encoded_variants") or ()), default=1)
    return {
        "profile_match": lambda data: _match_fingerprint_payload(data, fingerprints),
        "max_profile_bytes": max_profile_bytes,
        "profile_overlap": overlap,
        "profile_hashes": fingerprints.get("file_hashes") or (),
    }


def _matches_file_hash(text: str, file_hashes: Set[str]) -> bool:
    if not file_hashes:
        return False
    raw_bytes = text.encode("utf-8", errors="ignore")
    if hashlib.sha256(raw_bytes).hexdigest() in file_hashes:
        return True
    stripped_bytes = text.strip().encode("utf-8", errors="ignore")
    if not stripped_bytes:
        return False
    for cand in (stripped_bytes, stripped_bytes + b"\n", stripped_bytes + b"\r\n"):
        if cand != raw_bytes and hashlib.sha256(cand).hexdigest() in file_hashes:
            return True
    return False


def profile_text_contains_secret(text: str, fingerprints: Optional[Dict[str, Any]]) -> bool:
    """Return True if ``text`` matches any raw, encoded, or file-hash profile fingerprint."""
    if not text or not _has_fingerprints(fingerprints):
        return False
    assert fingerprints is not None
    raw_bytes = text.encode("utf-8", errors="ignore")
    if _match_fingerprint_payload(raw_bytes, fingerprints):
        return True
    if _matches_file_hash(text, fingerprints.get("file_hashes") or set()):
        return True
    for sec in fingerprints.get("raw_secrets") or ():
        if sec and sec in text:
            return True
    return False


def _redact_compact_spans(text: str, needles: Sequence[Tuple[str, bool]]) -> str:
    """Replace direct and whitespace-split matches of ``needles`` in one non-overlapping pass."""
    chars: List[str] = []
    idxs: List[int] = []
    for idx, ch in enumerate(text):
        if not ch.isspace():
            chars.append(ch)
            idxs.append(idx)
    if not chars:
        return text
    compact = "".join(chars)
    compact_lower = compact.lower()
    spans: List[Tuple[int, int]] = []
    for needle, ci in needles:
        if not needle:
            continue
        hay = compact_lower if ci else compact
        ndl = needle.lower() if ci else needle
        pos = 0
        while True:
            found = hay.find(ndl, pos)
            if found < 0:
                break
            spans.append((idxs[found], idxs[found + len(ndl) - 1] + 1))
            pos = found + len(ndl)
    if not spans:
        return text
    spans.sort()
    merged: List[Tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    out: List[str] = []
    last = 0
    for start, end in merged:
        out.append(text[last:start])
        out.append("[redacted]")
        last = end
    out.append(text[last:])
    return "".join(out)


def redact_profile_text(
    text: str,
    fingerprints: Optional[Dict[str, Any]] = None,
    *,
    include_patterns: bool = True,
) -> str:
    """Redact regex secret patterns AND opaque/obfuscated profile secrets fail-closed."""
    if not text:
        return ""
    out = redact_secret_patterns(text) if include_patterns else text
    if not _has_fingerprints(fingerprints):
        return out
    assert fingerprints is not None
    # Fast path: C-level byte check skips character projection on clean text.
    if not profile_text_contains_secret(out, fingerprints):
        return out

    if _matches_file_hash(out, fingerprints.get("file_hashes") or set()):
        return "[redacted:profile_secret]"

    # Build longest-first needle list so full secrets/encodings redact before 24-byte chunks.
    needle_map: Dict[Tuple[str, bool], str] = {}
    for sec in fingerprints.get("raw_secrets") or ():
        if sec:
            compact_sec = "".join(sec.split())
            if compact_sec:
                needle_map[(compact_sec, False)] = compact_sec
            if sec in out:
                out = out.replace(sec, "[redacted]")
    for _kind, needle_b, ci in fingerprints.get("encoded_variants") or ():
        needle = needle_b.decode("utf-8", errors="ignore")
        if needle:
            compact_ndl = "".join(needle.split())
            if compact_ndl:
                needle_map[(compact_ndl, bool(ci))] = compact_ndl

    needles = sorted(needle_map.keys(), key=lambda item: len(item[0]), reverse=True)
    if needles:
        out = _redact_compact_spans(out, needles)

    # Fail-closed final verification: never return text that still trips the fingerprint matcher.
    if profile_text_contains_secret(out, fingerprints):
        return "[redacted:profile_secret]"
    return out

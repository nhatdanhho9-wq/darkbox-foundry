"""Zone 2 — Host verification and Council review.

Runs on the host. CLI review modes request read-only inspection where supported.
  - Layer 1 (Deterministic, 0 tokens):
      * Secret & private-key leak scanner (blocks PEM keys, GitHub tokens, API keys)
      * Optional custom verification command (`verify_cmd`) returning exit code 0
  - Layer 2 (Independent Multi-Vendor AI Judge Council):
      * Runs configured Judges in `read_only=True` mode with full synced Rules + Skills
      * Passes discovered UI screenshots directly via `-i` for multimodal Judges (e.g. Codex)
      * Computes weighted score (`30% Layer 1 + 70% Council Average`) + Quorum PASS/FAIL
      * Logs structured verdicts to `<ops_room_dir>/verdicts/` and `<ops_room_dir>/RELEASE_BOARD.md`
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import json
import pathlib
import re
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional, Sequence

from .adapters import AgentSpec, ExecResult, run_agent_local

SECRET_PATTERNS = (
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{22,})\b")),
    ("openai_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}\b")),
    ("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{16,}\b")),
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
SKIP_DIRS = {".git", "node_modules", "target", ".venvs", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", "dist", "build"}
BINARY_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".pdf", ".zip", ".tar", ".gz", ".whl", ".pyc", ".so", ".dylib", ".dll", ".exe", ".wasm", ".db", ".sqlite", ".sqlite3"}


def scan_secret_hygiene(
    workspace_dir: pathlib.Path,
    max_file_bytes: int = 250_000,
    *,
    check_private_ips: bool = True,
) -> Dict[str, Any]:
    """Scan workspace text files for accidental private keys, API tokens, or private LAN IPs."""
    patterns = SECRET_PATTERNS + (PRIVATE_IP_PATTERNS if check_private_ips else ())
    hits: List[str] = []
    if workspace_dir.is_dir():
        for fp in workspace_dir.rglob("*"):
            if not fp.is_file() or any(part in SKIP_DIRS for part in fp.parts):
                continue
            if fp.suffix.lower() in BINARY_EXTS:
                continue
            try:
                if fp.stat().st_size > max_file_bytes:
                    continue
                txt = fp.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            rel = fp.relative_to(workspace_dir).as_posix()
            for label, rx in patterns:
                if rx.search(txt):
                    hits.append(f"{label}:{rel}")
                    if len(hits) >= 20:
                        return {"clean": False, "hits": hits}
    return {"clean": len(hits) == 0, "hits": hits}


def _safe_output(text: str) -> str:
    """Filter known secrets and private addresses before publishing verification logs."""
    for _, pattern in SECRET_PATTERNS + PRIVATE_IP_PATTERNS:
        text = pattern.sub("[redacted]", text)
    return text


def run_layer1_checks(
    workspace_dir: pathlib.Path,
    verify_cmd: Optional[Sequence[str]] = None,
    timeout_sec: int = 120,
    *,
    check_private_ips: bool = True,
    arsenal_dir: Optional[pathlib.Path] = None,
) -> Dict[str, Any]:
    """Run deterministic 0-token checks: secret/LAN-IP hygiene (workspace + optional arsenal) + verification command."""
    hygiene = scan_secret_hygiene(workspace_dir, check_private_ips=check_private_ips)
    hits = list(hygiene["hits"])
    if arsenal_dir is not None and arsenal_dir.is_dir():
        try:
            same_dir = arsenal_dir.resolve() == workspace_dir.resolve()
        except OSError:
            same_dir = False
        if not same_dir:
            ars_hyg = scan_secret_hygiene(arsenal_dir, check_private_ips=check_private_ips)
            for h in ars_hyg["hits"]:
                label, _, rel = h.partition(":")
                hits.append(f"{label}:arsenal/{rel}" if rel else f"arsenal:{h}")
                if len(hits) >= 20:
                    break
    hygiene_clean = len(hits) == 0
    score = 50 if hygiene_clean else 0
    verify_ok = None
    verify_tail = "not configured"
    evidence = {"status": "not_configured", "exit_code": None, "stdout": "", "stderr": ""}

    if verify_cmd:
        try:
            proc = subprocess.run(
                list(verify_cmd),
                cwd=str(workspace_dir),
                capture_output=True,
                text=True, errors="replace",
                timeout=timeout_sec,
            )
            empty_suite = bool(re.search(r"^Ran 0 tests? in ", proc.stderr, re.MULTILINE))
            verify_ok = proc.returncode == 0 and not empty_suite
            status = "no_tests" if empty_suite else "passed" if verify_ok else "failed"
            evidence.update(status=status, exit_code=proc.returncode,
                            stdout=_safe_output(proc.stdout)[-16384:], stderr=_safe_output(proc.stderr)[-16384:])
            verify_tail = (evidence["stdout"] + "\n" + evidence["stderr"]).strip()[-400:]
        except subprocess.TimeoutExpired:
            verify_ok = False
            verify_tail = f"timeout>{timeout_sec}s"
            evidence.update(status="timeout", stderr=verify_tail)
        except OSError as exc:
            verify_ok = False
            verify_tail = _safe_output(f"exec_error: {exc}")
            evidence.update(status="exec_error", stderr=verify_tail)
    if verify_ok:
        score += 50

    return {
        "ok": True,
        "pass": bool(hygiene_clean and verify_ok is not False),
        "verification": evidence,
        "score": score,
        "checks": {
            "secret_hygiene_clean": hygiene_clean,
            "secret_hits": hits,
            "verify_cmd_pass": verify_ok,
        },
        "verify_tail": verify_tail,
    }


def parse_judge_json(raw: str) -> Dict[str, Any]:
    """Balanced-brace JSON extractor (immune to prose or multiple `{...}` blocks)."""
    txt = (raw or "").strip()
    decoder = json.JSONDecoder()
    starts = [i for i, ch in enumerate(txt) if ch == "{"]
    for pos in reversed(starts):
        try:
            obj, _ = decoder.raw_decode(txt, pos)
            if isinstance(obj, dict):
                for wrap_key in ("structured_output", "result", "response", "text", "output"):
                    inner = obj.get(wrap_key)
                    if isinstance(inner, dict) and ("score" in inner or "pass" in inner):
                        obj = inner
                        break
                    if isinstance(inner, str) and ("score" in inner or "pass" in inner):
                        sub = parse_judge_json(inner)
                        if "UNPARSEABLE_JUDGE_JSON" not in sub.get("blockers", []):
                            return sub
            if isinstance(obj, dict) and type(obj.get("pass")) is bool and type(obj.get("score")) in (int, float):
                return {
                    "pass": obj["pass"],
                    "score": max(0, min(100, int(obj.get("score", 0)))),
                    "blockers": [str(x) for x in (obj.get("blockers") or [])],
                    "strengths": [str(x) for x in (obj.get("strengths") or [])],
                    "summary": str(obj.get("summary") or ""),
                }
        except Exception:
            continue
    return {"pass": False, "score": 0, "blockers": ["UNPARSEABLE_JUDGE_JSON"], "strengths": [], "summary": txt[-200:]}


def _collect_screenshots(workspace_dir: pathlib.Path, limit: int = 2) -> List[str]:
    shots = sorted(
        (p for p in workspace_dir.rglob("*.png") if not any(s in SKIP_DIRS for s in p.parts)),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if limit >= 2 and len(shots) >= 2:
        desktop = next((p for p in shots if "mobile" not in p.name.lower()), None)
        mobile = next((p for p in shots if "mobile" in p.name.lower()), None)
        picked = [p for p in (desktop, mobile) if p is not None]
        for p in shots:
            if len(picked) >= limit:
                break
            if p not in picked:
                picked.append(p)
        return [str(p) for p in picked[:limit]]
    return [str(p) for p in shots[:limit]]


def run_hybrid_judge(
    workspace_dir: pathlib.Path,
    ops_room_dir: pathlib.Path,
    judges: Sequence[AgentSpec],
    *,
    verify_cmd: Optional[Sequence[str]] = None,
    pass_threshold: int = 85,
    mode: str = "council",
    arsenal_dir: Optional[pathlib.Path] = None,
    executor: Callable[..., ExecResult] = run_agent_local,
    builder_results: Optional[Sequence[Dict[str, Any]]] = None,
    demo: bool = False,
) -> Dict[str, Any]:
    """Run Layer 1 deterministic checks followed by Layer 2 independent AI Judges."""
    t0 = time.time()
    ops_room_dir.mkdir(parents=True, exist_ok=True)
    verdicts_dir = ops_room_dir / "verdicts"
    verdicts_dir.mkdir(parents=True, exist_ok=True)
    rboard = ops_room_dir / "RELEASE_BOARD.md"
    if not rboard.is_file():
        rboard.write_text("# Zone 2 — Judge & Release Enclave Board\n\n", encoding="utf-8")

    def persist(result: Dict[str, Any]) -> None:
        if demo:
            result["demo"] = True
        # Fast and Council checks may finish within one second. Publish only complete JSON.
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        dest = verdicts_dir / f"verdict_{stamp}_{mode}.json"
        pending = dest.with_suffix(".tmp")
        pending.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        pending.replace(dest)

    l1 = run_layer1_checks(workspace_dir, verify_cmd=verify_cmd, arsenal_dir=arsenal_dir)
    if builder_results is not None:
        l1["builders"] = sorted(builder_results, key=lambda r: r["agent"])
        successful = {r["agent"] for r in builder_results if r["ok"] and r["rc"] == 0}
        peers_ok = len(successful) >= (1 if len(builder_results) == 1 else 2)
        l1["checks"]["builders_ready"] = peers_ok
        if not peers_ok:
            l1["pass"] = False
            l1["score"] = 0
    if not l1["pass"] or not judges:
        skipped = {
            "ok": True,
            "mode": mode,
            "layer1": l1,
            "layer2": {"skipped": True, "reason": "layer1_failed" if not l1["pass"] else "no_judges_configured"},
            "final_pass": bool(l1["pass"] and not judges and l1["checks"]["verify_cmd_pass"]),
            "final_score": float(l1["score"]),
            "elapsed_sec": round(time.time() - t0, 2),
        }

        persist(skipped)
        return skipped

    selected = list(judges[:1]) if mode == "fast" else list(judges)
    board_tail = ""
    if (workspace_dir / "BOARD.md").is_file():
        board_tail = (workspace_dir / "BOARD.md").read_text(encoding="utf-8", errors="ignore")[-8000:]
    cap_map_excerpt = ""
    if (workspace_dir / "CAPABILITY_MAP.md").is_file():
        cap_map_excerpt = (workspace_dir / "CAPABILITY_MAP.md").read_text(encoding="utf-8", errors="ignore")[:3000]
    shots = _collect_screenshots(workspace_dir, limit=2)
    ws_files: List[str] = []
    if workspace_dir.is_dir():
        ws_files = sorted(
            p.relative_to(workspace_dir).as_posix()
            for p in workspace_dir.rglob("*")
            if p.is_file()
            and not any(part in SKIP_DIRS or part.startswith(".") for part in p.relative_to(workspace_dir).parts)
        )

    schema_hint = (
        'Return ONLY one valid JSON object: '
        '{"pass": true/false, "score": 0-100, "blockers": ["..."], "strengths": ["..."], "summary": "concise verdict"}'
    )

    # Keep the detailed streams in the verdict. Send only the bounded tail to reviewers.
    summary = {k: v for k, v in l1.items() if k != "verification"}
    summary["verification"] = {k: l1["verification"][k] for k in ("status", "exit_code")}

    def _run_one(spec: AgentSpec) -> Dict[str, Any]:
        focus = spec.focus or "adversarial code, security, and product quality audit"
        cap_section = f"CAPABILITY MAP EXCERPT:\n{cap_map_excerpt}\n\n" if cap_map_excerpt else ""
        files_section = (
            f"WORKSPACE FILES ({len(ws_files)}): {', '.join(ws_files[:40])}\n\n"
            if ws_files
            else ""
        )
        prompt = (
            f"You are an INDEPENDENT ZONE-2 JUDGE (`{spec.id}`, focus: `{focus}`).\n"
            f"Inspect the workspace read-only (`{workspace_dir}`). Read files directly using read-only file-reading tools; "
            f"do NOT run shell commands or modify any workspace files. Do not inflate scores; flag real blockers.\n\n"
            f"LAYER 1 RESULT: {json.dumps(summary, ensure_ascii=False)}\n\n"
            f"{files_section}"
            f"{cap_section}"
            f"RECENT BOARD.MD:\n{board_tail}\n\n{schema_hint}"
        )
        imgs = shots if spec.adapter.lower() == "codex" else []
        res = executor(spec, prompt, ops_room_dir, read_only=True, images=imgs, arsenal_dir=arsenal_dir, timeout_sec=240)
        verdict = parse_judge_json(res.stdout)
        parsed_ok = "UNPARSEABLE_JUDGE_JSON" not in verdict.get("blockers", [])
        return {
            "judge": spec.id,
            "adapter": spec.adapter,
            "model": spec.model,
            "ok": bool(res.ok and parsed_ok),
            "rc": res.rc,
            "elapsed_sec": res.elapsed_sec,
            "verdict": verdict,
        }

    judge_results: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(selected)) as ex:
        for fut in concurrent.futures.as_completed([ex.submit(_run_one, s) for s in selected]):
            judge_results.append(fut.result())
    judge_results.sort(key=lambda r: r["judge"])

    valid = [r for r in judge_results if r["ok"]]
    scores = [int(r["verdict"].get("score") or 0) for r in valid]
    passes = [bool(r["verdict"].get("pass")) for r in valid]
    avg_ai = round(sum(scores) / len(scores), 1) if scores else 0.0
    quorum = 1 if len(selected) == 1 else (len(selected) // 2 + 1)
    blockers = [
        f"[{r['judge']}] {str(b).strip()}"
        for r in valid
        for b in (r["verdict"].get("blockers") or [])
        if str(b).strip()
    ]

    final_score = round(0.30 * float(l1["score"]) + 0.70 * avg_ai, 1)
    # A fast review is advisory when the loop has a larger Council available.
    provisional = builder_results is not None and len(selected) < len(judges)
    final_pass = bool(not provisional and l1["pass"] and sum(passes) >= quorum and avg_ai >= pass_threshold)

    out = {
        "ok": True,
        "ts": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "mode": mode,
        "layer1": l1,
        "layer2": {
            "provisional": provisional,
            "judges_ok": len(valid),
            "judges_total": len(selected),
            "pass_votes": sum(passes),
            "quorum_needed": quorum,
            "avg_score": avg_ai,
            "screenshots_inspected": [pathlib.Path(s).name for s in shots],
            "blockers": blockers,
            "judges": judge_results,
        },
        "final_pass": final_pass,
        "final_score": final_score,
        "elapsed_sec": round(time.time() - t0, 2),
    }

    persist(out)
    with rboard.open("a", encoding="utf-8") as fh:
        fh.write(
            f"\n## [HYBRID JUDGE — {out['ts']} — mode={mode}]\n"
            f"- Final: `PASS={final_pass}` | Score: `{final_score}/100` (L1=`{l1['score']}`, Council=`{avg_ai}`, Votes=`{sum(passes)}/{len(selected)}`)\n"
        )
        if blockers:
            fh.write("- Blockers: " + " ; ".join(blockers[:6]) + "\n")
    return out

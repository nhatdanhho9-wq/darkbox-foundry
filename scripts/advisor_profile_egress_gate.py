#!/usr/bin/env python3
"""Fail if Command Advisor prompt or reply still carries an opaque profile secret.

Exit 0 and ``{"ok": true}`` only when live advice redacts the secret and a
negative control (redaction disabled) is detected as a leak. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path


def _bootstrap(root: Path) -> bool:
    resolved = root.resolve()
    if not (resolved / "darkbox_foundry" / "__init__.py").is_file():
        return False
    text = str(resolved)
    if text not in sys.path:
        sys.path.insert(0, text)
    return True


def _secret() -> str:
    return "opaquegate" + ("7c9e2b4d" * 4)


def _run_once(redact: bool) -> dict:
    from darkbox_foundry import advisor
    from darkbox_foundry.adapters import AgentSpec, ExecResult

    secret = _secret()
    encoded_bits = secret.encode("utf-8")
    leaks: list[str] = []
    with tempfile.TemporaryDirectory(prefix="advisor-egress-") as raw:
        root = Path(raw)
        profile = root / "slot"
        profile.mkdir()
        (profile / "auth.json").write_text(
            json.dumps({"access_token": secret}),
            encoding="utf-8",
        )
        ws = root / "ws"
        ws.mkdir()
        (ws / "engine.py").write_text("print(1)\n", encoding="utf-8")
        (ws / "PROJECT_BRAIN.md").write_text("holds " + secret + "\n", encoding="utf-8")
        state = {
            "backend": "local",
            "latest_verdict": {},
            "board_md": "board " + secret,
            "live_status": {"phase": "IDLE"},
        }
        spec = AgentSpec("Command Advisor", "codex", str(profile))

        def inspect(agent, prompt, cwd, **kwargs):
            if secret in prompt or secret[:16] in prompt:
                leaks.append("prompt")
            if not kwargs.get("read_only"):
                leaks.append("not_read_only")
            return ExecResult(True, 0, "echo " + secret, "", 0.01, False, [])

        original = advisor.redact_profile_text
        if not redact:
            advisor.redact_profile_text = lambda text, fingerprints=None, **kwargs: text or ""
        try:
            reply = advisor.advise(
                "Check " + secret[:20] + "\n" + secret[20:],
                state,
                ws,
                spec,
                "image",
                "none",
                judge_backend="host",
                executor=inspect,
            )
        finally:
            advisor.redact_profile_text = original
        if secret in reply or secret[:16] in reply:
            leaks.append("reply")
        return {
            "redact": redact,
            "leaks": leaks,
            "reply_has_marker": "[redacted]" in reply,
            "secret_bytes": len(encoded_bits),
        }


def run_gate() -> dict:
    live = _run_once(True)
    negative = _run_once(False)
    live_ok = not live["leaks"] and live["reply_has_marker"]
    negative_ok = bool(negative["leaks"])
    return {
        "ok": live_ok and negative_ok,
        "live_ok": live_ok,
        "self_test_negative_control_ok": negative_ok,
        "live": {k: v for k, v in live.items() if k != "secret_bytes"},
        "negative_leak_count": len(negative["leaks"]),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Advisor profile-egress gate")
    parser.add_argument("--root", default="", help="Foundry checkout that contains darkbox_foundry/")
    parser.add_argument("--self-test", action="store_true", help="Included for callers; the gate always self-tests")
    args = parser.parse_args(argv)
    here = Path(__file__).resolve()
    candidates = [Path(args.root)] if args.root else []
    candidates.extend((here.parents[1], Path.cwd()))
    if not any(_bootstrap(path) for path in candidates):
        json.dump({"ok": False, "error": "darkbox_foundry_not_found"}, sys.stdout, indent=2, sort_keys=True)
        sys.stdout.write("\n")
        return 1
    report = run_gate()
    json.dump(report, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Deterministic parity gate between secret_git_gate.scan_workspace and judge.scan_secret_hygiene.

Fails (exit 1 + JSON) whenever the CLI gate flags a forbidden secret file or skipped-tree
policy differently from Layer 1 ``scan_secret_hygiene`` / ``promote_clean_tree``, including:
- Opaque ``.env`` and ``id_rsa`` (no PEM header / no regex token) directly on the tree
- Same opaque ``.env`` and ``id_rsa`` inside single-layer and nested ZIP archives (POSIX & ``\\``)
- Other forbidden filenames/suffixes (``.netrc``, ``.npmrc``, ``.pypirc``, ``.pem``, ``.key``, ``.p12``, ``.pfx``)
- Allowed template files (``.env.example``, ``.env.sample``, ``.env.template``, ``.env.dist``)
- Canonical ``SKIP_DIRS`` parity across CLI, ``hygiene``, ``judge._OAUTH_SKIP_DIRS``, and SSH
- ``--self-test`` negative control proving drift between scanners is caught and returns exit 1
"""
from __future__ import annotations

import argparse
import io
import json
import pathlib
import runpy
import sys
import tempfile
import zipfile
from typing import Any, Callable, Dict, List


def _zip_bytes(entries: Dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _check_parity(
    root: pathlib.Path,
    scan_workspace: Callable[..., Dict[str, Any]],
    scan_secret_hygiene: Callable[..., Dict[str, Any]],
    promote_clean_tree: Callable[..., List[str]],
    *,
    cli_skip_dirs: frozenset,
    hygiene_skip_dirs: frozenset,
    oauth_skip_dirs: frozenset,
    ssh_skip_dirs: frozenset,
) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    def run_fixture(
        name: str,
        files: Dict[str, bytes],
        *,
        expect_clean: bool,
        expect_refused: List[str] | None = None,
    ) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            ws = base / "ws"
            dest = base / "dest"
            ws.mkdir()
            for rel, raw in files.items():
                fp = ws / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_bytes(raw)
            cli_rep = scan_workspace(ws, check_private_ips=True)
            l1_rep = scan_secret_hygiene(ws, check_private_ips=True)
            cli_clean = bool(cli_rep.get("clean"))
            l1_clean = bool(l1_rep.get("clean"))
            parity = (cli_clean == l1_clean) and (cli_clean is expect_clean)
            refused: List[str] = []
            promote_ok = True
            if expect_refused is not None:
                refused = promote_clean_tree(ws, dest)
                promote_ok = all(item in refused for item in expect_refused) and all(
                    not (dest / item).exists() for item in expect_refused
                )
            checks.append({
                "name": name,
                "ok": parity and promote_ok,
                "expect_clean": expect_clean,
                "cli_clean": cli_clean,
                "layer1_clean": l1_clean,
                "cli_hits": cli_rep.get("hits", []),
                "layer1_hits": l1_rep.get("hits", []),
                "refused": refused,
            })

    opaque_env = b"API_SECRET=opaque_fixture_value_no_regex_prefix_94817263\n"
    opaque_key = b"opaque-ssh-key-material-without-pem-header-44192837\n"

    # 1. Plain forbidden files with opaque (non-regex) content
    run_fixture("plain_dot_env_opaque", {".env": opaque_env}, expect_clean=False, expect_refused=[".env"])
    run_fixture("plain_id_rsa_no_pem", {"id_rsa": opaque_key}, expect_clean=False, expect_refused=["id_rsa"])
    run_fixture(
        "plain_other_forbidden_names",
        {
            ".env.local": opaque_env,
            "keys/id_ed25519": opaque_key,
            ".netrc": b"machine example.org login ops password opaque_pw\n",
            ".npmrc": b"//registry.example.org/:_authToken=opaque_token_123456\n",
            ".pypirc": b"[pypi]\npassword = opaque_pypi_pass\n",
            "certs/server.pem": b"opaque-pem-bytes\n",
            "certs/server.key": b"opaque-key-bytes\n",
            "certs/bundle.p12": b"opaque-p12-bytes\n",
            "certs/bundle.pfx": b"opaque-pfx-bytes\n",
        },
        expect_clean=False,
        expect_refused=[".env.local", "keys/id_ed25519", "certs/server.pem", "certs/server.key"],
    )

    # 2. Same opaque .env and id_rsa inside ZIP and nested ZIP (incl. Windows separator)
    run_fixture(
        "zip_opaque_dot_env",
        {"bundle.zip": _zip_bytes({".env": opaque_env})},
        expect_clean=False,
        expect_refused=["bundle.zip"],
    )
    run_fixture(
        "zip_opaque_id_rsa_nested",
        {"outer.zip": _zip_bytes({"inner.zip": _zip_bytes({"keys\\id_rsa": opaque_key})})},
        expect_clean=False,
        expect_refused=["outer.zip"],
    )

    # 3. Allowed templates stay clean on both scanners
    run_fixture(
        "allowed_env_templates_clean",
        {
            ".env.example": b"API_URL=https://example.com\n",
            ".env.sample": b"MODE=demo\n",
            ".env.template": b"LOG_LEVEL=info\n",
            ".env.dist": b"PORT=8080\n",
            "app.py": b"print('ok')\n",
        },
        expect_clean=True,
    )

    # 4. Skip-dir parity across CLI, hygiene, Layer 1 OAuth, and SSH
    skip_parity = (
        cli_skip_dirs == hygiene_skip_dirs == oauth_skip_dirs == ssh_skip_dirs
        and ".venvs" in cli_skip_dirs
        and ".next" in cli_skip_dirs
        and ".venv" in cli_skip_dirs
        and ".evo-venv" in cli_skip_dirs
        and ".ruff_cache" in cli_skip_dirs
        and "dist" not in cli_skip_dirs
        and "build" not in cli_skip_dirs
        and "external_tools" not in cli_skip_dirs
    )
    checks.append({
        "name": "single_skip_dirs_parity",
        "ok": skip_parity,
        "count": len(cli_skip_dirs),
    })

    # Both scanners skip .venvs and .next identically, while both catch secrets inside dist/
    run_fixture(
        "skip_dirs_venvs_and_next_match",
        {
            ".venvs/py312/.env": opaque_env,
            ".next/cache/.env": opaque_env,
            "src/app.py": b"x = 1\n",
        },
        expect_clean=True,
    )
    run_fixture(
        "dist_secret_caught_by_both",
        {"dist/.env": opaque_env, "dist/app.js": b"console.log(1);\n"},
        expect_clean=False,
        expect_refused=["dist/.env"],
    )

    return {
        "ok": all(bool(item["ok"]) for item in checks),
        "root": str(root.resolve()),
        "checks": checks,
    }


def run_gate(root: pathlib.Path, *, self_test: bool = False) -> Dict[str, Any]:
    resolved = root.resolve()
    if str(resolved) not in sys.path:
        sys.path.insert(0, str(resolved))
    gate_path = resolved / "skills" / "darkbox-security-hygiene" / "scripts" / "secret_git_gate.py"
    gate_mod = runpy.run_path(str(gate_path))
    from darkbox_foundry import hygiene, judge, remote_workspace

    report = _check_parity(
        resolved,
        gate_mod["scan_workspace"],
        judge.scan_secret_hygiene,
        judge.promote_clean_tree,
        cli_skip_dirs=gate_mod["SKIP_DIRS"],
        hygiene_skip_dirs=hygiene.SKIP_DIRS,
        oauth_skip_dirs=judge._OAUTH_SKIP_DIRS,
        ssh_skip_dirs=remote_workspace.SSH_SKIP_DIRS,
    )
    if self_test:
        # Negative control: simulate broken Layer 1 returning clean when CLI reports dirty.
        broken = _check_parity(
            resolved,
            gate_mod["scan_workspace"],
            lambda *a, **kw: {"clean": True, "hits": []},
            lambda *a, **kw: [],
            cli_skip_dirs=gate_mod["SKIP_DIRS"],
            hygiene_skip_dirs=hygiene.SKIP_DIRS,
            oauth_skip_dirs=judge._OAUTH_SKIP_DIRS,
            ssh_skip_dirs=remote_workspace.SSH_SKIP_DIRS,
        )
        neg_ok = (not broken["ok"]) and any(
            (not c["cli_clean"]) and c["layer1_clean"] and (not c["ok"])
            for c in broken["checks"]
            if "cli_clean" in c
        )
        report["self_test_negative_control_ok"] = neg_ok
        report["ok"] = bool(report["ok"] and neg_ok)
    return report


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify parity between secret_git_gate CLI and Layer 1 scan_secret_hygiene")
    parser.add_argument("--root", default=".", help="Foundry repository root containing darkbox_foundry/")
    parser.add_argument("--self-test", action="store_true", help="Also run negative control verifying drift fails exit 1")
    args = parser.parse_args(argv)
    report = run_gate(pathlib.Path(args.root), self_test=args.self_test)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

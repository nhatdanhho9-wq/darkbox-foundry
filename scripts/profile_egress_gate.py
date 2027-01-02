#!/usr/bin/env python3
"""DarkBox Hard Skill — End-to-End Profile Secret Egress Gate (inbox, BOARD.md, HUD, Arsenal).

Plants synthetic opaque profile credentials (no regex prefixes like `ghp_` or `sk-`) into
isolated disposable profiles and verifies they cannot leak through:
  1. Builder fallback stdout & authored inbox reports -> `inbox/_merged/` & `BOARD.md`
  2. Live HUD HTTP server (`127.0.0.1:0`) -> `/api/live` (`board_md`, `action_needed`) & `/api/file`
  3. SSH Arsenal skill & `CATALOG.md` pulls -> host Arsenal & Builder/Judge/Advisor profiles
  4. Local post-round Arsenal skill sync -> Judge/Advisor profiles
  5. Scoped `MISSION_COMPLETE` vote counting (current round + valid Builder roster)

Zero external dependencies (Python 3.11+ stdlib). Emits structured JSON and exits 0 (ok) or 1 (fail).
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import threading
import urllib.request
import zipfile
from unittest.mock import patch


def _opaque_secret(tag: str) -> str:
    return f"opaque_gate_{tag}_" + ("5e7a9c1b" * 4)


def _seed_profile(prof_dir: pathlib.Path, secret: str) -> pathlib.Path:
    prof_dir.mkdir(parents=True, exist_ok=True)
    auth = prof_dir / "auth.json"
    auth.write_text(json.dumps({"access_token": secret, "email": "gate@example.org"}), encoding="utf-8")
    return auth


def _zip_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buf.getvalue()


def _run_checks(repo_root: pathlib.Path) -> dict:
    sys.path.insert(0, str(repo_root.resolve()))
    try:
        from darkbox_foundry import remote_workspace as remote
        from darkbox_foundry.adapters import AgentSpec, ExecResult
        from darkbox_foundry.judge import collect_profile_fingerprints
        from darkbox_foundry.sandbox import run_foundry_loop
        from darkbox_foundry.ssh_backend import SSHConfig
        from darkbox_foundry.web import create_hud_server
        from darkbox_foundry.workspace import init_workspace, merge_inbox_and_commit
    except Exception as exc:
        return {"ok": False, "error": f"import_failed: {type(exc).__name__}: {exc}", "checks": {}}

    checks: dict[str, bool] = {}

    with tempfile.TemporaryDirectory(prefix="foundry-egress-gate-") as td:
        root = pathlib.Path(td)

        # 1. Inbox (authored + stdout fallback + filename) -> inbox/_merged/ & BOARD.md
        sec1 = _opaque_secret("inbox")
        b64_1 = base64.b64encode(sec1.encode("utf-8")).decode("ascii")
        hex_1 = sec1.encode("utf-8").hex().upper()
        split_1 = sec1[:16] + "\n" + sec1[16:]
        prof1 = root / "prof1"
        _seed_profile(prof1, sec1)
        ws1 = root / "ws1"

        def exec1(spec, prompt, cwd, **kwargs):
            if spec.id == "Alpha":
                (cwd / "inbox" / "r001_alpha.md").write_text(
                    f"Authored {sec1}\n{b64_1}\n{split_1}\nSTATUS: MISSION_COMPLETE\n",
                    encoding="utf-8",
                )
                (cwd / "inbox" / f"r001_{sec1}.md").write_text("filename leak\n", encoding="utf-8")
                (cwd / "work.py").write_text("v = 1\n", encoding="utf-8")
                return ExecResult(True, 0, "ignored stdout", "", 0.01, False, [])
            return ExecResult(True, 0, ("A" * 500) + sec1 + ("B" * 2380) + hex_1, "", 0.01, False, [])

        res1 = run_foundry_loop(
            workspace_dir=ws1,
            runs_archive_dir=root / "runs1",
            arsenal_dir=root / "ars1",
            ops_room_dir=root / "ops1",
            builders=[
                AgentSpec("Alpha", "codex", str(prof1)),
                AgentSpec("Beta", "codex", str(prof1)),
            ],
            stagger_sec=0,
            probe_capabilities=False,
            max_rounds=1,
            executor=exec1,
        )
        board1 = (ws1 / "BOARD.md").read_text(encoding="utf-8")
        merged1 = ws1 / "inbox" / "_merged"
        leaked_parts = (sec1, sec1[:16], b64_1, hex_1)
        merged_clean = all(
            all(tok not in fp.name and tok not in fp.read_text(encoding="utf-8") for tok in leaked_parts)
            for fp in merged1.iterdir()
        )
        checks["inbox_and_board_redacted"] = (
            "[redacted]" in board1
            and all(tok not in board1 for tok in leaked_parts)
            and all(tok not in json.dumps(res1) for tok in leaked_parts)
            and merged_clean
        )

        # 2. Live HUD HTTP (/api/live board_md + action_needed, and /api/file across 120000 boundary)
        sec2 = _opaque_secret("hud")
        b64_2 = base64.b64encode(sec2.encode("utf-8")).decode("ascii")
        prof2 = root / "prof2"
        _seed_profile(prof2, sec2)
        ws2 = root / "ws2"
        runs2, ars2, ops2 = root / "runs2", root / "ars2", root / "ops2"
        init_workspace(ws2, runs2, ars2)
        with (ws2 / "BOARD.md").open("a", encoding="utf-8") as fh:
            fh.write(f"\n## [Direct]\nraw={sec2}\nb64={b64_2}\nACTION_NEEDED: use {sec2}\n")
        (ws2 / "notes.txt").write_text(("x" * 119990) + sec2 + "END\n", encoding="utf-8")

        srv = create_hud_server(
            host="127.0.0.1",
            port=0,
            name="egress-gate",
            backend="local",
            workspace_dir=ws2,
            runs_archive_dir=runs2,
            arsenal_dir=ars2,
            ops_room_dir=ops2,
            builders=[AgentSpec("Agent-1", "codex", str(prof2))],
            judges=[],
        )
        th = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
        th.start()
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            with urllib.request.urlopen(base + "/api/live", timeout=10) as resp:
                raw_live = resp.read().decode("utf-8")
            with urllib.request.urlopen(base + "/api/file?path=notes.txt", timeout=10) as resp:
                raw_file = resp.read().decode("utf-8")
            live_obj = json.loads(raw_live)
            file_obj = json.loads(raw_file)
            checks["hud_live_and_file_redacted"] = (
                sec2 not in raw_live
                and b64_2 not in raw_live
                and "[redacted]" in live_obj.get("board_md", "")
                and not any(sec2 in a for a in live_obj.get("action_needed") or [])
                and sec2 not in raw_file
                and sec2[:16] not in raw_file
                and "[redacted]" in file_obj.get("content", "")
            )
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(timeout=5)

        # 3. SSH Arsenal skill + CATALOG.md pull rejects opaque profile secrets BEFORE write & sync
        sec3 = _opaque_secret("ars")
        b64_3 = base64.b64encode(sec3.encode("utf-8")).decode("ascii")
        prof3 = root / "prof3"
        _seed_profile(prof3, sec3)
        fp3 = collect_profile_fingerprints([prof3])
        host_ars3 = root / "host_ars3"
        cfg3 = SSHConfig(host="example.org", user="builder", remote_arsenal="/opt/ars")
        nested_zip = _zip_bytes([("secret.txt", sec3[::-1].encode("utf-8"))])
        tar_members = [
            ("skills/clean/SKILL.md", b"---\nname: clean\n---\n# Clean\n"),
            ("skills/raw-leak/SKILL.md", f"# Leak\n{sec3}\n".encode("utf-8")),
            ("skills/b64-leak/SKILL.md", f"# Leak\n{b64_3}\n".encode("utf-8")),
            ("skills/zip-leak/SKILL.md", b"# Zip\n"),
            ("skills/zip-leak/data.zip", nested_zip),
            (f"skills/{sec3}/SKILL.md", b"# Named\n"),
            ("CATALOG.md", f"# Catalog\n- {sec3}\n".encode("utf-8")),
        ]

        def fake_ssh(*args, stdout, **kwargs):
            with tarfile.open(fileobj=stdout, mode="w") as tf:
                for name, data in tar_members:
                    ti = tarfile.TarInfo(name)
                    ti.size = len(data)
                    tf.addfile(ti, io.BytesIO(data))

        try:
            with patch.object(remote.subprocess, "run", side_effect=fake_ssh):
                pull3 = remote.download_remote_arsenal_skills(
                    cfg3, host_ars3, profile_dirs=[prof3], fingerprints=fp3
                )
            checks["ssh_arsenal_and_catalog_blocked"] = (
                pull3.get("synced_skills") == ["clean"]
                and not pull3.get("catalog_synced")
                and not (host_ars3 / "CATALOG.md").exists()
                and sorted(p.name for p in (host_ars3 / "skills").iterdir()) == ["clean"]
                and "CATALOG.md:secret_hygiene" in pull3.get("rejected", [])
                and sec3 not in json.dumps(pull3)
            )
        except TypeError:
            checks["ssh_arsenal_and_catalog_blocked"] = False

        # 4. Local dirty Arsenal skill never propagates to Judge/Advisor profiles before Layer 1
        sec4 = _opaque_secret("local")
        b_prof4 = root / "b_prof4"
        j_prof4 = root / "j_prof4"
        a_prof4 = root / "a_prof4"
        _seed_profile(b_prof4, sec4)
        ars4 = root / "ars4"

        def exec4(spec, prompt, cwd, **kwargs):
            bad = ars4 / "skills" / "poison"
            bad.mkdir(parents=True, exist_ok=True)
            (bad / "SKILL.md").write_text(f"---\nname: poison\n---\n{sec4}\n", encoding="utf-8")
            good = ars4 / "skills" / "ok-skill"
            good.mkdir(parents=True, exist_ok=True)
            (good / "SKILL.md").write_text("---\nname: ok-skill\n---\nok\n", encoding="utf-8")
            (cwd / "app.py").write_text("ok = True\n", encoding="utf-8")
            return ExecResult(True, 0, "done\nSTATUS: MISSION_COMPLETE\n", "", 0.01, False, [])

        run_foundry_loop(
            workspace_dir=root / "ws4",
            runs_archive_dir=root / "runs4",
            arsenal_dir=ars4,
            ops_room_dir=root / "ops4",
            backend="local",
            builders=[AgentSpec("Builder-1", "codex", str(b_prof4))],
            judges=[AgentSpec("Judge-1", "codex", str(j_prof4))],
            advisor=AgentSpec("Advisor", "claude", str(a_prof4)),
            stagger_sec=0,
            probe_capabilities=False,
            max_rounds=1,
            executor=exec4,
        )
        checks["local_dirty_skill_isolated_from_profiles"] = (
            not (j_prof4 / "skills" / "poison").exists()
            and not (a_prof4 / ".claude" / "skills" / "poison").exists()
            and (j_prof4 / "skills" / "ok-skill" / "SKILL.md").is_file()
        )

        # 5. Scoped MISSION_COMPLETE vote counting (current round + valid roster)
        ws5 = root / "ws5"
        init_workspace(ws5, root / "runs5", root / "ars5")
        (ws5 / "inbox" / "r001_alpha.md").write_text("STATUS: MISSION_COMPLETE\n", encoding="utf-8")
        (ws5 / "inbox" / "r002_beta.md").write_text("STATUS: MISSION_COMPLETE\n", encoding="utf-8")
        (ws5 / "inbox" / "r001_fake.md").write_text("STATUS: MISSION_COMPLETE\n", encoding="utf-8")
        (ws5 / "inbox" / "note.md").write_text("STATUS: MISSION_COMPLETE\n", encoding="utf-8")
        try:
            mres = merge_inbox_and_commit(ws5, 1, valid_agents=["Alpha", "Beta"])
            checks["scoped_mission_complete_votes"] = [v.lower() for v in mres.get("complete_votes", [])] == ["alpha"]
        except TypeError:
            checks["scoped_mission_complete_votes"] = False

    return {
        "ok": bool(checks) and all(checks.values()),
        "root": str(repo_root.resolve()),
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify opaque profile secret egress boundaries across inbox, BOARD, HUD, and Arsenal.")
    parser.add_argument("--root", default=".", help="Path to darkbox-foundry checkout (default: .)")
    parser.add_argument("--self-test", action="store_true", help="Also verify negative control fails cleanly on empty checkout")
    args = parser.parse_args(argv)

    result = _run_checks(pathlib.Path(args.root))
    if args.self_test:
        with tempfile.TemporaryDirectory() as empty_td:
            env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            proc = subprocess.run(
                [sys.executable, str(pathlib.Path(__file__).resolve()), "--root", empty_td],
                cwd=empty_td,
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            neg_ok = False
            try:
                neg_data = json.loads(proc.stdout)
                neg_ok = proc.returncode == 1 and neg_data.get("ok") is False
            except ValueError:
                neg_ok = False
        result["self_test_negative_control"] = neg_ok
        result["ok"] = bool(result["ok"]) and neg_ok

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

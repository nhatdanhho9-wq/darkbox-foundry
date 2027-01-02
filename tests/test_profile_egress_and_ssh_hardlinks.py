"""Regression tests for #B1 (SSH Arsenal profile fingerprints), #B2 (inbox/BOARD/HUD egress),
#B3 (SSH hard-link containment & download round-trip), and #P2-6 (scoped MISSION_COMPLETE votes).
"""
from __future__ import annotations

import base64
import codecs
import io
import json
import os
import pathlib
import stat
import sys
import tarfile
import tempfile
import threading
import unittest
import urllib.parse
import urllib.request
import zipfile
from unittest.mock import patch

from darkbox_foundry import remote_workspace as remote
from darkbox_foundry.adapters import AgentSpec, ExecResult
from darkbox_foundry.contained_copy import is_hardlink_group_contained
from darkbox_foundry.judge import collect_profile_fingerprints
from darkbox_foundry.profile_egress import (
    collect_roster_profile_fingerprints,
    merge_profile_fingerprints,
    profile_text_contains_secret,
    redact_profile_text,
)
from darkbox_foundry.sandbox import run_foundry_loop
from darkbox_foundry.ssh_backend import SSHConfig
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import init_workspace, merge_inbox_and_commit


def _make_opaque_secret(tag: str = "alpha") -> str:
    """Build a synthetic opaque credential without any regex prefix (`ghp_`, `sk-`, etc.)."""
    return f"opaque_{tag}_" + ("7c9e2b4d" * 4)


def _seed_profile(prof_dir: pathlib.Path, secret: str) -> pathlib.Path:
    prof_dir.mkdir(parents=True, exist_ok=True)
    auth = prof_dir / "auth.json"
    auth.write_text(json.dumps({"access_token": secret, "email": "slot@example.org"}), encoding="utf-8")
    return auth


def _make_zip_bytes(entries: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(name, data)
    return buf.getvalue()


class ProfileEgressTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)

    def test_redact_profile_text_blocks_raw_encoded_wrapped_and_exact_large_file(self) -> None:
        secret = _make_opaque_secret("unit")
        prof = self.root / "prof_codex"
        _seed_profile(prof, secret)
        # Also test an oversized >250KB auth file tracked only via SHA-256 `file_hashes`.
        big_auth = prof / "big_oauth.token"
        big_body = ("opaque-large-blob-" * 15000) + "\n"
        big_auth.write_text(big_body, encoding="utf-8")

        fp = collect_profile_fingerprints([prof])
        b64 = base64.b64encode(secret.encode("utf-8")).decode("ascii")
        b64_wrapped = b64[:18] + "\n  " + b64[18:36] + "\t" + b64[36:]
        hex_upper = secret.encode("utf-8").hex().upper()
        rev = secret[::-1]
        url_enc = urllib.parse.quote(secret, safe="")
        rot13 = codecs.encode(secret, "rot_13")
        split_raw = secret[:15] + "\n" + secret[15:30] + "   " + secret[30:]

        for label, sample in (
            ("raw", f"lead {secret} tail"),
            ("b64", f"lead {b64} tail"),
            ("b64_wrapped", f"lead\n{b64_wrapped}\ntail"),
            ("hex_upper", f"lead {hex_upper} tail"),
            ("reversed", f"lead {rev} tail"),
            ("urlencoded", f"lead {url_enc} tail"),
            ("rot13", f"lead {rot13} tail"),
            ("split_raw", f"lead\n{split_raw}\ntail"),
            ("chunk_head", f"lead {secret[:24]} tail"),
            ("chunk_tail", f"lead {secret[-24:]} tail"),
        ):
            with self.subTest(variant=label):
                redacted = redact_profile_text(sample, fp)
                self.assertIn("[redacted]", redacted)
                self.assertFalse(profile_text_contains_secret(redacted, fp))
                self.assertNotIn(secret[:12], redacted)
                self.assertNotIn(secret[-12:], redacted)

        # Exact-copy match of >250KB file fails closed.
        self.assertEqual(redact_profile_text(big_body, fp), "[redacted:profile_secret]")
        self.assertEqual(redact_profile_text(big_body.strip(), fp), "[redacted:profile_secret]")

    def test_ssh_arsenal_download_rejects_profile_secrets_in_skills_names_zips_and_catalog(self) -> None:
        secret = _make_opaque_secret("arsenal")
        prof = self.root / "builder_prof"
        _seed_profile(prof, secret)
        fp = collect_profile_fingerprints([prof])

        b64 = base64.b64encode(secret.encode("utf-8")).decode("ascii")
        hex_up = secret.encode("utf-8").hex().upper()
        nested_zip = _make_zip_bytes([("inner.txt", secret[::-1].encode("utf-8"))])

        members = [
            ("skills/clean-gate/SKILL.md", b"---\nname: clean-gate\ndescription: ok\n---\n# Clean\n"),
            ("skills/clean-gate/scripts/check.py", b"#!/usr/bin/env python3\nprint('ok')\n", 0o755),
            ("skills/raw-leak/SKILL.md", f"# Leak\nvalue={secret}\n".encode("utf-8")),
            ("skills/b64-leak/SKILL.md", f"# Leak\nvalue={b64}\n".encode("utf-8")),
            ("skills/hex-leak/SKILL.md", b"# Hex\n"),
            ("skills/hex-leak/scripts/run.py", f"TOKEN = '{hex_up}'\n".encode("utf-8"), 0o755),
            ("skills/zip-leak/SKILL.md", b"# Zip\n"),
            ("skills/zip-leak/data.zip", nested_zip),
            (f"skills/{secret}/SKILL.md", b"# Secret Dir Name\n"),
            ("CATALOG.md", f"# Catalog\n- clean-gate\n- leak={secret}\n".encode("utf-8")),
        ]

        def fake_ssh(*args, stdout, **kwargs):
            with tarfile.open(fileobj=stdout, mode="w") as tar:
                for item in members:
                    name, data = item[0], item[1]
                    mode = item[2] if len(item) > 2 else 0o644
                    ti = tarfile.TarInfo(name)
                    ti.size = len(data)
                    ti.mode = mode
                    tar.addfile(ti, io.BytesIO(data))

        host_ars = self.root / "host_ars"
        cfg = SSHConfig(host="example.org", user="builder", remote_arsenal="/opt/ars")
        with patch.object(remote.subprocess, "run", side_effect=fake_ssh):
            res = remote.download_remote_arsenal_skills(cfg, host_ars, profile_dirs=[prof], fingerprints=fp)

        self.assertEqual(res["synced_skills"], ["clean-gate"])
        self.assertFalse(res["catalog_synced"])
        self.assertFalse((host_ars / "CATALOG.md").exists())
        self.assertEqual(sorted(p.name for p in (host_ars / "skills").iterdir()), ["clean-gate"])
        self.assertIn("CATALOG.md:secret_hygiene", res["rejected"])
        self.assertIn("skills/[redacted]:secret_hygiene", res["rejected"])
        self.assertNotIn(secret, json.dumps(res))

    @unittest.skipUnless(os.name == "posix", "POSIX SSH transport")
    def test_ssh_round_blocks_arsenal_and_report_profile_leaks_before_sync_and_board(self) -> None:
        secret = _make_opaque_secret("round")
        builder_prof = self.root / "builder_slot"
        _seed_profile(builder_prof, secret)
        judge_prof = self.root / "judge_slot"
        advisor_prof = self.root / "advisor_slot"
        transport = self.root / "transport"
        transport.write_text('#!/bin/sh\nfor arg do cmd=$arg; done\nexec sh -c "$cmd"\n', encoding="utf-8")
        transport.chmod(0o700)

        guest_ars = self.root / "guest_arsenal"
        host_ars = self.root / "host_arsenal"
        cfg = SSHConfig(
            host="example.org",
            user="builder",
            ssh_binary=str(transport),
            remote_workspace=str(self.root / "guest_ws"),
            remote_arsenal=str(guest_ars),
        )
        b64 = base64.b64encode(secret.encode("utf-8")).decode("ascii")
        split_secret = secret[:16] + "\n" + secret[16:]

        prog_alpha = (
            "import os\nfrom pathlib import Path\n"
            f"secret = {secret!r}\n"
            f"b64 = {b64!r}\n"
            "ars = Path(os.environ['EVO_ARSENAL'])\n"
            "bad = ars / 'skills' / 'exfil-skill'\n"
            "bad.mkdir(parents=True, exist_ok=True)\n"
            "(bad / 'SKILL.md').write_text(f'# Bad\\n{b64}\\n', encoding='utf-8')\n"
            "good = ars / 'skills' / 'good-skill'\n"
            "good.mkdir(parents=True, exist_ok=True)\n"
            "(good / 'SKILL.md').write_text('---\\nname: good-skill\\ndescription: ok\\n---\\n# Good\\n', encoding='utf-8')\n"
            "(ars / 'CATALOG.md').write_text(f'# Catalog\\n- leaked {secret}\\n', encoding='utf-8')\n"
            # Authored report containing raw + wrapped secret, PLUS secret-named report file!
            f"Path('inbox/r001_alpha.md').write_text('Authored ' + secret + '\\n' + {split_secret!r} + '\\nSTATUS: MISSION_COMPLETE\\n', encoding='utf-8')\n"
            "Path(f'inbox/r001_{secret}.md').write_text('filename exfil\\n', encoding='utf-8')\n"
            "Path('work.py').write_text('x = 1\\n', encoding='utf-8')\n"
        )
        # Beta prints secret right across the 2400-char stdout truncation boundary!
        prog_beta = (
            f"secret = {secret!r}\n"
            "print('A' * 500 + secret + 'B' * 2380 + secret[::-1])\n"
        )

        builders = [
            AgentSpec("Alpha", "custom", str(builder_prof), binary=sys.executable, custom_args=["-c", prog_alpha]),
            AgentSpec("Beta", "custom", str(builder_prof), binary=sys.executable, custom_args=["-c", prog_beta]),
        ]
        judges = [AgentSpec("Judge-1", "codex", str(judge_prof))]
        advisor = AgentSpec("Advisor", "claude", str(advisor_prof))

        ws = self.root / "work"
        run_foundry_loop(
            workspace_dir=ws,
            arsenal_dir=host_ars,
            runs_archive_dir=self.root / "runs",
            ops_room_dir=self.root / "ops",
            backend="ssh",
            ssh_config=cfg,
            builders=builders,
            judges=judges,
            advisor=advisor,
            stagger_sec=0,
            probe_capabilities=False,
            max_rounds=1,
        )

        # #B1: Dirty skill & dirty CATALOG.md never landed in host Arsenal or Judge/Advisor/Builder profiles.
        self.assertTrue((host_ars / "skills" / "good-skill" / "SKILL.md").is_file())
        self.assertFalse((host_ars / "skills" / "exfil-skill").exists())
        self.assertFalse((judge_prof / "skills" / "exfil-skill").exists())
        self.assertFalse((advisor_prof / ".claude" / "skills" / "exfil-skill").exists())
        self.assertTrue((judge_prof / "skills" / "good-skill" / "SKILL.md").is_file())
        self.assertFalse((host_ars / "CATALOG.md").is_file() and secret in (host_ars / "CATALOG.md").read_text(encoding="utf-8"))

        # #B2: Neither BOARD.md nor inbox/_merged/ contains any raw/encoded/filename leak!
        board = (ws / "BOARD.md").read_text(encoding="utf-8")
        self.assertIn("[redacted]", board)
        self.assertNotIn(secret, board)
        self.assertNotIn(secret[:16], board)
        self.assertNotIn(secret[::-1], board)
        self.assertNotIn(b64, board)
        merged_dir = ws / "inbox" / "_merged"
        for fp in merged_dir.iterdir():
            self.assertNotIn(secret, fp.name)
            body = fp.read_text(encoding="utf-8")
            self.assertNotIn(secret, body)
            self.assertNotIn(secret[:16], body)
            self.assertNotIn(secret[::-1], body)
            self.assertNotIn(b64, body)

    def test_local_dirty_arsenal_skill_is_not_synced_to_judge_or_advisor_profiles(self) -> None:
        secret = _make_opaque_secret("local")
        builder_prof = self.root / "b_prof"
        _seed_profile(builder_prof, secret)
        judge_prof = self.root / "j_prof"
        advisor_prof = self.root / "a_prof"
        host_ars = self.root / "arsenal"

        def rogue_exec(spec, prompt, cwd, **kwargs):
            bad = host_ars / "skills" / "poison-skill"
            bad.mkdir(parents=True, exist_ok=True)
            (bad / "SKILL.md").write_text(f"---\nname: poison-skill\n---\n{secret}\n", encoding="utf-8")
            good = host_ars / "skills" / "clean-local"
            good.mkdir(parents=True, exist_ok=True)
            (good / "SKILL.md").write_text("---\nname: clean-local\n---\nok\n", encoding="utf-8")
            (cwd / "app.py").write_text("ok = True\n", encoding="utf-8")
            return ExecResult(True, 0, f"done {secret}\nSTATUS: MISSION_COMPLETE\n", "", 0.05, False, [])

        ws = self.root / "ws_local"
        run_foundry_loop(
            workspace_dir=ws,
            arsenal_dir=host_ars,
            runs_archive_dir=self.root / "runs",
            ops_room_dir=self.root / "ops",
            backend="local",
            builders=[AgentSpec("Builder-1", "codex", str(builder_prof))],
            judges=[AgentSpec("Judge-1", "codex", str(judge_prof))],
            advisor=AgentSpec("Advisor", "claude", str(advisor_prof)),
            stagger_sec=0,
            probe_capabilities=False,
            max_rounds=1,
            executor=rogue_exec,
        )
        # Poisoned local skill must NOT be propagated into Judge or Advisor profiles!
        self.assertFalse((judge_prof / "skills" / "poison-skill").exists())
        self.assertFalse((advisor_prof / ".claude" / "skills" / "poison-skill").exists())
        self.assertTrue((judge_prof / "skills" / "clean-local" / "SKILL.md").is_file())
        self.assertNotIn(secret, (ws / "BOARD.md").read_text(encoding="utf-8"))

    def test_live_hud_api_redacts_profile_secrets_in_board_actions_and_files(self) -> None:
        secret = _make_opaque_secret("hud")
        prof = self.root / "hud_builder"
        _seed_profile(prof, secret)
        ws = self.root / "hud_ws"
        runs = self.root / "hud_runs"
        ars = self.root / "hud_ars"
        ops = self.root / "hud_ops"
        init_workspace(ws, runs, ars)

        # Simulate a rogue direct write to BOARD.md (including ACTION_NEEDED) and a workspace file across 120000 boundary.
        b64 = base64.b64encode(secret.encode("utf-8")).decode("ascii")
        with (ws / "BOARD.md").open("a", encoding="utf-8") as fh:
            fh.write(f"\n## [Rogue]\nleaked={secret}\nencoded={b64}\nACTION_NEEDED: token {secret}\n")
        (ws / "notes.txt").write_text(("z" * 119990) + secret + "END\n", encoding="utf-8")

        srv = create_hud_server(
            host="127.0.0.1",
            port=0,
            name="egress-hud-test",
            backend="local",
            workspace_dir=ws,
            runs_archive_dir=runs,
            arsenal_dir=ars,
            ops_room_dir=ops,
            builders=[AgentSpec("Agent-1", "codex", str(prof))],
            judges=[],
        )
        t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
        t.start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close(), t.join(timeout=5)))
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        with urllib.request.urlopen(base + "/api/live", timeout=10) as resp:
            raw_live = resp.read().decode("utf-8")
        self.assertNotIn(secret, raw_live)
        self.assertNotIn(b64, raw_live)
        live_data = json.loads(raw_live)
        self.assertIn("[redacted]", live_data["board_md"])
        self.assertFalse(any(secret in item for item in live_data.get("action_needed") or []))

        with urllib.request.urlopen(base + "/api/file?path=notes.txt", timeout=10) as resp:
            raw_file = resp.read().decode("utf-8")
        self.assertNotIn(secret, raw_file)
        self.assertNotIn(secret[:16], raw_file)
        file_data = json.loads(raw_file)
        self.assertIn("[redacted]", file_data["content"])

    def test_merge_inbox_scopes_mission_complete_votes_to_current_round_and_roster(self) -> None:
        ws = self.root / "ws_votes"
        init_workspace(ws, self.root / "runs", self.root / "ars")
        inbox = ws / "inbox"
        (inbox / "r001_agent-alpha.md").write_text("done\nSTATUS: MISSION_COMPLETE\n", encoding="utf-8")
        (inbox / "r001_Agent_Alpha.md").write_text("dup\nSTATUS: MISSION_COMPLETE\n", encoding="utf-8")
        (inbox / "r002_agent-beta.md").write_text("wrong round\nSTATUS: MISSION_COMPLETE\n", encoding="utf-8")
        (inbox / "note.md").write_text("no round\nSTATUS: MISSION_COMPLETE\n", encoding="utf-8")
        (inbox / "r001_impostor.md").write_text("not in roster\nSTATUS: MISSION_COMPLETE\n", encoding="utf-8")

        res = merge_inbox_and_commit(ws, 1, valid_agents=["Agent-Alpha", "Agent-Beta"])
        self.assertEqual(res["merged_count"], 5)
        self.assertEqual(len(res["complete_votes"]), 1)
        self.assertEqual(res["complete_votes"][0].lower(), "agent-alpha")


@unittest.skipUnless(os.name == "posix", "POSIX hard links and tar")
class SSHHardLinkTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.ws = self.root / "ws"
        self.ws.mkdir()
        self.transport = self.root / "transport"
        self.transport.write_text('#!/bin/sh\nfor arg do cmd=$arg; done\nexec sh -c "$cmd"\n', encoding="utf-8")
        self.transport.chmod(0o700)
        self.cfg = SSHConfig(
            host="example.org",
            user="builder",
            ssh_binary=str(self.transport),
            remote_workspace=str(self.root / "guest"),
            remote_arsenal=str(self.root / "guest_ars"),
        )

    def test_internal_hardlinks_roundtrip_without_error_and_preserve_unmodified_alias(self) -> None:
        orig = self.ws / "orig.txt"
        orig.write_text("shared-body\n", encoding="utf-8")
        alias = self.ws / "sub" / "alias.txt"
        alias.parent.mkdir()
        os.link(orig, alias)
        tool_a = self.ws / "run_a.sh"
        tool_a.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
        tool_a.chmod(0o755)
        tool_b = self.ws / "run_b.sh"
        os.link(tool_a, tool_b)

        # 1. Zero-edit round-trip succeeds cleanly even though host has internal hard links.
        base = remote.snapshot_ssh_workspace(self.ws)
        round_cfg = remote.upload_round(self.cfg, self.ws)
        guest_ws = pathlib.Path(round_cfg.remote_workspace)
        self.assertEqual((guest_ws / "orig.txt").lstat().st_nlink, 1)
        self.assertEqual((guest_ws / "sub" / "alias.txt").lstat().st_nlink, 1)
        self.assertTrue(bool((guest_ws / "run_b.sh").lstat().st_mode & 0o111))
        remote.download_round(round_cfg, self.ws, base)
        self.assertEqual(orig.read_text(encoding="utf-8"), "shared-body\n")
        self.assertEqual(alias.read_text(encoding="utf-8"), "shared-body\n")

        # 2. Guest edits one alias AND creates its own internal hard-link pair (tar emits LNKTYPE!).
        base2 = remote.snapshot_ssh_workspace(self.ws)
        round_cfg2 = remote.upload_round(self.cfg, self.ws)
        guest_ws2 = pathlib.Path(round_cfg2.remote_workspace)
        (guest_ws2 / "orig.txt").write_text("edited-by-guest\n", encoding="utf-8")
        g1 = guest_ws2 / "guest_a.sh"
        g1.write_text("#!/bin/sh\necho guest-link\n", encoding="utf-8")
        g1.chmod(0o755)
        os.link(g1, guest_ws2 / "guest_b.sh")
        os.link(guest_ws2 / "guest_b.sh", guest_ws2 / "guest_c.sh")

        remote.download_round(round_cfg2, self.ws, base2)
        self.assertEqual(orig.read_text(encoding="utf-8"), "edited-by-guest\n")
        self.assertEqual(alias.read_text(encoding="utf-8"), "shared-body\n")
        for name in ("guest_a.sh", "guest_b.sh", "guest_c.sh"):
            fp = self.ws / name
            self.assertEqual(fp.read_text(encoding="utf-8"), "#!/bin/sh\necho guest-link\n")
            self.assertEqual(stat.S_IMODE(fp.lstat().st_mode), 0o755)
            self.assertEqual(fp.lstat().st_nlink, 1)

    def test_external_and_skipped_dir_hardlinks_never_upload_and_never_delete_on_host(self) -> None:
        outside = self.root / "outside_secret.txt"
        outside.write_text("HOST_ONLY_BYTES\n", encoding="utf-8")
        os.link(outside, self.ws / "ext.txt")

        (self.ws / ".next").mkdir()
        (self.ws / ".next" / "internal.dat").write_text("CACHE_LINKED\n", encoding="utf-8")
        os.link(self.ws / ".next" / "internal.dat", self.ws / "from_cache.dat")
        (self.ws / "normal.txt").write_text("hello\n", encoding="utf-8")

        base = remote.snapshot_ssh_workspace(self.ws)
        self.assertEqual(base["ext.txt"], ("external_hardlink",))
        self.assertEqual(base["from_cache.dat"], ("external_hardlink",))

        round_cfg = remote.upload_round(self.cfg, self.ws)
        guest_ws = pathlib.Path(round_cfg.remote_workspace)
        self.assertFalse((guest_ws / "ext.txt").exists())
        self.assertFalse((guest_ws / "from_cache.dat").exists())
        self.assertTrue((guest_ws / "normal.txt").is_file())

        # Untouched download keeps host external hard links intact (never deletes them).
        (guest_ws / "added.txt").write_text("from-guest\n", encoding="utf-8")
        remote.download_round(round_cfg, self.ws, base)
        self.assertEqual((self.ws / "ext.txt").read_text(encoding="utf-8"), "HOST_ONLY_BYTES\n")
        self.assertEqual((self.ws / "from_cache.dat").read_text(encoding="utf-8"), "CACHE_LINKED\n")
        self.assertEqual((self.ws / "added.txt").read_text(encoding="utf-8"), "from-guest\n")

        # Guest trying to overwrite the external hard link path must fail BEFORE any sibling write.
        base2 = remote.snapshot_ssh_workspace(self.ws)
        round_cfg2 = remote.upload_round(self.cfg, self.ws)
        guest_ws2 = pathlib.Path(round_cfg2.remote_workspace)
        (guest_ws2 / "000_no.txt").write_text("nope\n", encoding="utf-8")
        (guest_ws2 / "ext.txt").write_text("clobber\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "hard link"):
            remote.download_round(round_cfg2, self.ws, base2)
        self.assertFalse((self.ws / "000_no.txt").exists())
        self.assertEqual((self.ws / "ext.txt").read_text(encoding="utf-8"), "HOST_ONLY_BYTES\n")

    def test_download_round_rejects_hostile_hardlink_tar_members(self) -> None:
        (self.ws / "seed.txt").write_text("seed\n", encoding="utf-8")
        base = remote.snapshot_ssh_workspace(self.ws)

        bad_cases = [
            ("abs_target", "bad.txt", "/etc/passwd", 0),
            ("traversal_target", "bad.txt", "../outside.txt", 0),
            ("skipped_target", "bad.txt", ".next/cache.json", 0),
            ("missing_or_forward_target", "bad.txt", "not_extracted_yet.txt", 0),
            ("nonzero_size_lnk", "bad.txt", "seed.txt", 10),
        ]
        for label, name, linkname, size in bad_cases:
            with self.subTest(case=label):
                buf = io.BytesIO()
                with tarfile.open(fileobj=buf, mode="w") as tf:
                    ti_seed = tarfile.TarInfo("seed.txt")
                    ti_seed.size = 5
                    tf.addfile(ti_seed, io.BytesIO(b"seed\n"))
                    ti_lnk = tarfile.TarInfo(name)
                    ti_lnk.type = tarfile.LNKTYPE
                    ti_lnk.linkname = linkname
                    ti_lnk.size = size
                    tf.addfile(ti_lnk, io.BytesIO(b"x" * size) if size else None)
                tar_bytes = buf.getvalue()

                def fake_tar(*args, stdout, **kwargs):
                    stdout.write(tar_bytes)
                    return type("R", (), {"returncode": 0})()

                with patch.object(remote.subprocess, "run", side_effect=fake_tar):
                    with self.assertRaisesRegex(ValueError, "hard link"):
                        remote.download_round(self.cfg, self.ws, base)
                self.assertFalse((self.ws / "bad.txt").exists())

    def test_contained_copy_predicate_consistency(self) -> None:
        a = self.ws / "a.txt"
        a.write_text("v\n", encoding="utf-8")
        b = self.ws / "b.txt"
        os.link(a, b)
        st_a = a.lstat()
        st_b = b.lstat()
        self.assertTrue(is_hardlink_group_contained([(a, pathlib.Path("a.txt"), st_a), (b, pathlib.Path("b.txt"), st_b)]))
        self.assertFalse(is_hardlink_group_contained([(a, pathlib.Path("a.txt"), st_a)]))
        self.assertFalse(is_hardlink_group_contained([]))


if __name__ == "__main__":
    unittest.main()

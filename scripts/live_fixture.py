"""Disposable, deterministic CLI peers for the browser acceptance test."""
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from darkbox_foundry.adapters import AgentSpec
from darkbox_foundry.web import create_hud_server
from darkbox_foundry.workspace import init_workspace


@contextmanager
def live_fixture(host):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        ws = root / "work"
        init_workspace(ws, root / "runs", root / "arsenal", agent_count=2)
        builders = []
        for name in ("Alpha", "Beta"):
            script = """import sys, pathlib
name, prompt = sys.argv[1:]
import os
if os.environ['HOME'].endswith('limited'):
    sys.exit('insufficient_quota')
assert 'Check both peers' in prompt
pathlib.Path(name + '.txt').write_text(name)
print(name + ' completed its file.')
"""
            pool = [str(root / name)]
            if name == "Alpha":
                pool.insert(0, str(root / "limited"))
            builders.append(AgentSpec(name, "custom", profile_dirs=pool, binary=sys.executable,
                                      custom_args=["-c", script, name, "{prompt}"]))
        audit = """import sys, json
prompt = sys.argv[1]
assert all(x + ' completed its file.' in prompt for x in ('Alpha', 'Beta'))
assert '"exit_code": 0' in prompt
print(json.dumps(dict(score=96, summary='Verified both peer files', blockers=[], strengths=[],
                      **{'pass': True})))
"""
        judge = AgentSpec("File reviewer", "custom", str(root / "review"), binary=sys.executable,
                          custom_args=["-c", audit, "{prompt}"])
        verify = [sys.executable, "-c", "from pathlib import Path; "
                  "assert all(Path(n+'.txt').read_text()==n for n in ('Alpha','Beta'))"]
        server = create_hud_server(host=host, port=0, workspace_dir=ws, runs_archive_dir=root / "runs",
                                   arsenal_dir=root / "arsenal", ops_room_dir=root / "ops",
                                   builders=builders, judges=[judge], verify_cmd=verify)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://{host}:{server.server_port}", ws
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

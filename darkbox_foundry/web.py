"""Built-in Zero-Dependency Live Web HUD (`foundry serve --port 8787`).

Clean 4-Block Operator Dashboard (Python stdlib `ThreadingHTTPServer` only):
  1. Left Pane: Live `BOARD.md` timeline + Human Operator Inject Box + Pause/Resume + Run Switcher
  2. Right Block 1: Zone 2 Multi-Vendor Hybrid Judge Council verdicts (`verdicts/*.json`)
  3. Right Block 2: Builders / Judges Roster + Shared Persistent Arsenal (`$EVO_ARSENAL`)
  4. Right Block 3: Live Product Showcase (Screenshot Gallery + Workspace Code Explorer)
"""
from __future__ import annotations

import json
import mimetypes
import pathlib
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Sequence

from .adapters import AgentSpec, ExecResult, run_agent_local
from .sandbox import run_foundry_loop
from .workspace import ensure_arsenal, init_workspace, inject_board_note, list_runs, switch_run

SKIP_DIRS = {".git", "node_modules", "target", ".venvs", "venv", "__pycache__"}

HUD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DarkBox Foundry — Dual-Zone Live HUD</title>
<style>
  :root {
    --bg: #080c12; --panel: #0f1520; --panel2: #151e2e; --border: #223047;
    --text: #eaf0f8; --muted: #a6b9d2; --sol: #14f195; --blue: #58a6ff;
    --violet: #b68aff; --warn: #ffb02e; --crit: #ff5575;
    --mono: ui-monospace, SFMono-Regular, Consolas, monospace;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--text); font-family: system-ui, -apple-system, sans-serif; font-size: 13.5px; }
  header {
    display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px;
    padding: 10px 18px; background: #0c121c; border-bottom: 1px solid var(--border); position: sticky; top: 0; z-index: 20;
  }
  .brand { display: flex; align-items: center; gap: 10px; }
  .logo {
    width: 30px; height: 30px; border-radius: 8px; background: var(--sol); color: #04120b;
    display: grid; place-items: center; font-weight: 900; font-family: var(--mono);
  }
  .brand h1 { margin: 0; font-size: 15.5px; font-weight: 700; }
  .sub { font-size: 11.5px; color: var(--muted); }
  .bar-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .pill {
    display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px;
    border: 1px solid var(--border); background: var(--panel); font-family: var(--mono); font-size: 11.5px; font-weight: 600;
  }
  .pill.run { border-color: #1b5c42; background: #0b241b; color: var(--sol); }
  .pill.pause { border-color: #66441b; background: #261a0c; color: var(--warn); }
  .pill.fail { border-color: #6e2236; background: #290e17; color: var(--crit); }
  .btn {
    padding: 6px 12px; border-radius: 7px; border: 1px solid #2b3f5e; background: #162235;
    color: var(--text); font-size: 12px; font-weight: 600; cursor: pointer;
  }
  .btn:hover { background: #1d2d46; }
  .btn.primary { background: var(--sol); color: #04120b; border-color: var(--sol); }

  .layout {
    display: grid; grid-template-columns: 1.15fr 0.95fr; gap: 14px;
    padding: 14px 18px; max-width: 1860px; margin: 0 auto;
  }
  .col { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
  .card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
    display: flex; flex-direction: column; overflow: hidden; min-width: 0;
  }
  .card-h {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 9px 14px; background: var(--panel2); border-bottom: 1px solid var(--border);
    font-weight: 700; font-size: 13px;
  }
  .card-b { padding: 12px 14px; }
  .inject-box { display: flex; gap: 8px; padding: 10px 14px; background: #0c121b; border-bottom: 1px solid var(--border); }
  .inject-box textarea {
    flex: 1; min-height: 42px; max-height: 92px; resize: vertical; padding: 8px 10px;
    border-radius: 7px; border: 1px solid var(--border); background: #070b11; color: var(--text); font-size: 12.5px;
  }
  .board-scroll { max-height: calc(100vh - 185px); overflow-y: auto; }
  .round-blk { margin-bottom: 12px; border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
  .round-hdr { padding: 6px 11px; background: #121b2a; font-family: var(--mono); font-size: 12px; font-weight: 700; color: var(--blue); border-bottom: 1px solid var(--border); }
  .round-hdr.human { color: var(--warn); background: #21190c; }
  .round-hdr.gate { color: var(--violet); background: #1a122e; }
  .msg { padding: 8px 11px; border-bottom: 1px dashed #1c283c; }
  .msg:last-child { border-bottom: none; }
  .msg-who { font-family: var(--mono); font-size: 11.5px; font-weight: 700; color: var(--sol); margin-bottom: 3px; }
  .msg-body { white-space: pre-wrap; word-break: break-word; font-size: 12.5px; color: #d5e0ee; line-height: 1.48; }

  .council-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 8px; margin-top: 8px; }
  .jcard { background: #0b1019; border: 1px solid var(--border); border-radius: 8px; padding: 9px 10px; }
  .jcard.pass { border-color: #1b5c42; }
  .jcard.fail { border-color: #6b2235; }
  .jscore { font-size: 18px; font-weight: 800; font-family: var(--mono); margin: 4px 0; }
  .jscore.pass { color: var(--sol); }
  .jscore.fail { color: var(--crit); }
  .jsum { font-size: 11.5px; color: var(--muted); line-height: 1.4; }
  .blocker-list { margin: 8px 0 0; padding-left: 16px; font-size: 11.5px; color: #ff9eb0; }

  .roster { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 7px; }
  .acard { padding: 7px 9px; border-radius: 7px; background: #0b1019; border: 1px solid var(--border); border-left: 3px solid var(--sol); font-family: var(--mono); font-size: 11px; }
  .acard.judge { border-left-color: var(--violet); }
  .gallery { display: grid; grid-template-columns: repeat(auto-fill, minmax(130px, 1fr)); gap: 8px; margin-bottom: 10px; }
  .thumb { border: 1px solid var(--border); border-radius: 7px; overflow: hidden; background: #06090e; cursor: pointer; }
  .thumb img { width: 100%; height: 80px; object-fit: cover; object-position: top; display: block; }
  .thumb span { display: block; padding: 4px 6px; font-family: var(--mono); font-size: 10px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .file-list { display: flex; flex-wrap: wrap; gap: 5px; max-height: 150px; overflow-y: auto; }
  .fchip { padding: 3px 8px; border-radius: 5px; border: 1px solid var(--border); background: #0b1019; font-family: var(--mono); font-size: 11px; color: #bcd0ea; cursor: pointer; }
  .fchip:hover { border-color: var(--blue); color: #fff; }

  .modal-bg { display: none; position: fixed; inset: 0; background: rgba(0,0,0,.78); z-index: 50; align-items: center; justify-content: center; padding: 20px; }
  .modal { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; width: min(920px, 95vw); max-height: 86vh; display: flex; flex-direction: column; overflow: hidden; }
  .modal pre { margin: 0; padding: 14px; overflow: auto; font-family: var(--mono); font-size: 12px; color: #dce7f5; background: #070b11; }
  @media (max-width: 1024px) { .layout { grid-template-columns: 1fr; } .board-scroll { max-height: 55vh; } }
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="logo">DF</div>
    <div>
      <h1 id="foundryName">DarkBox Foundry — Live HUD</h1>
      <div class="sub">Zero-Trust Dual-Zone Multi-CLI Agent Factory · Zone 1 Build · Zone 2 Hybrid Judge</div>
    </div>
  </div>
  <div class="bar-right">
    <span class="pill run" id="statusPill">READY</span>
    <span class="pill" id="backendPill">backend: local</span>
    <button class="btn" onclick="newProject()" title="Archive current workspace and start a clean new project">+ New Project</button>
    <select id="runSelect" class="btn" style="max-width:210px"></select>
    <button class="btn" onclick="switchRun()">Switch Project</button>
    <button class="btn" id="pauseBtn" onclick="togglePause()">Pause</button>
  </div>
</header>

<div class="layout">
  <div class="col">
    <div class="card">
      <div class="card-h">
        <span>1. Live Shared Board & Operator Steering (BOARD.md)</span>
        <button class="btn" id="orderBtn" onclick="toggleOrder()" style="padding:3px 8px;font-size:11px">Newest First</button>
      </div>
      <div class="inject-box" style="flex-wrap:wrap;align-items:center">
        <textarea id="humanInput" placeholder="Describe what to build or fix next... Click 'Send & Run' and the multi-vendor team wakes up immediately!"></textarea>
        <div style="display:flex;flex-direction:column;gap:5px">
          <div style="display:flex;gap:5px;align-items:center">
            <select id="extraRounds" class="btn" style="padding:4px 7px;font-size:11.5px">
              <option value="2">+2 rounds</option>
              <option value="3" selected>+3 rounds</option>
              <option value="5">+5 rounds</option>
            </select>
            <button class="btn primary" onclick="sendHuman(true)">▶ Send &amp; Run</button>
          </div>
          <button class="btn" onclick="sendHuman(false)" style="padding:4px 8px;font-size:11px">Note Only (no auto-run)</button>
        </div>
      </div>
      <div class="card-b board-scroll" id="boardPane">Loading BOARD.md...</div>
    </div>
  </div>

  <div class="col">
    <div class="card">
      <div class="card-h">
        <span>2. Zone 2 Hybrid Judge Council (Layer 1 + Multi-Vendor AI)</span>
        <span class="pill" id="councilPill">No verdict yet</span>
      </div>
      <div class="card-b" id="councilBox">Run `foundry judge` or `foundry run` to populate Zone 2 verdicts.</div>
    </div>

    <div class="card">
      <div class="card-h">
        <span>3. Multi-Vendor Roster & Persistent Shared Arsenal</span>
        <span id="arsenalStat" style="font-family:var(--mono);font-size:11px;color:var(--muted)"></span>
      </div>
      <div class="card-b">
        <div class="roster" id="rosterBox"></div>
        <div style="margin-top:10px;padding-top:8px;border-top:1px solid var(--border);font-family:var(--mono);font-size:11.5px;color:var(--muted)" id="arsenalDetail"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-h">
        <span>4. Live Product Showcase (Screenshots & Workspace Files)</span>
        <span style="font-size:11px;color:var(--muted)">Click thumbnail or file</span>
      </div>
      <div class="card-b">
        <div class="gallery" id="galleryBox"></div>
        <div class="file-list" id="filesBox"></div>
      </div>
    </div>
  </div>
</div>

<div class="modal-bg" id="fileModal" onclick="if(event.target===this)this.style.display='none'">
  <div class="modal">
    <div class="card-h"><span id="modalTitle">File</span><button class="btn" onclick="document.getElementById('fileModal').style.display='none'">Close</button></div>
    <pre id="modalContent"></pre>
  </div>
</div>

<script>
let newestFirst = true;
function esc(s){return String(s||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function toggleOrder(){newestFirst=!newestFirst;document.getElementById('orderBtn').textContent=newestFirst?'Newest First':'Oldest First';refreshAll();}
function parseBoard(md){
  const out=[]; let curR=null, curM=null;
  for(const ln of String(md||'').split('\n')){
    if(ln.startsWith('## [')){
      const t=ln.replace(/^##\s*/,'');
      curR={title:t, kind:t.includes('OPERATOR')?'human':(t.includes('HOST GATE')?'gate':'round'), msgs:[]};
      out.push(curR); curM=null;
    } else if(ln.startsWith('### ') && curR){
      curM={who:ln.replace(/^###\s*/,'').trim(), body:[]}; curR.msgs.push(curM);
    } else if(curR){
      if(!curM){curM={who:'SYSTEM', body:[]}; curR.msgs.push(curM);}
      curM.body.push(ln);
    }
  }
  return out;
}

async function refreshAll(){
  const r = await fetch('/api/live');
  const d = await r.json();
  document.getElementById('foundryName').textContent = (d.name || 'DarkBox Foundry') + ' — Live HUD';
  document.getElementById('backendPill').textContent = 'zone1: ' + (d.backend || 'local');
  const sp = document.getElementById('statusPill');
  sp.textContent = d.paused ? 'PAUSED' : (d.running ? 'RUNNING' : 'READY');
  sp.className = 'pill ' + (d.paused ? 'pause' : 'run');
  document.getElementById('pauseBtn').textContent = d.paused ? 'Resume' : 'Pause';
  const runs = (d.runs && d.runs.archived_runs) ? d.runs.archived_runs : [];
  const rsel = document.getElementById('runSelect');
  if (rsel && rsel.dataset.sig !== JSON.stringify(runs.map(x=>x.name))) {
    rsel.dataset.sig = JSON.stringify(runs.map(x=>x.name));
    rsel.innerHTML = '<option value="">Archived Projects (' + runs.length + ')</option>' +
      runs.map(x => `<option value="${esc(x.name)}">${esc(x.name)}</option>`).join('');
  }

  // Council
  const c = d.latest_verdict || {};
  const cp = document.getElementById('councilPill');
  const cb = document.getElementById('councilBox');
  if (c.layer1) {
    cp.textContent = `${c.final_pass ? 'PASS' : 'FAIL'} · ${c.final_score}/100`;
    cp.className = 'pill ' + (c.final_pass ? 'run' : 'fail');
    const l2 = c.layer2 || {};
    const judges = l2.judges || [];
    let html = `<div style="font-size:12px;color:var(--muted)">Mode: <b>${esc(c.mode)}</b> · Layer 1: <b>${c.layer1.score}/100</b> · Council Avg: <b>${l2.avg_score ?? '-'}</b> · Votes: <b>${l2.pass_votes ?? 0}/${l2.judges_total ?? 0}</b></div>`;
    if (judges.length) {
      html += '<div class="council-grid">' + judges.map(j => {
        const v = j.verdict || {}; const cls = v.pass ? 'pass' : 'fail';
        return `<div class="jcard ${cls}"><div style="font-family:var(--mono);font-size:11px;font-weight:700">${esc(j.judge)} <span style="color:var(--muted)">(${esc(j.model)})</span></div><div class="jscore ${cls}">${v.score ?? 0}/100 ${v.pass ? 'PASS' : 'FAIL'}</div><div class="jsum">${esc(v.summary || '')}</div></div>`;
      }).join('') + '</div>';
    }
    const blks = (l2.blockers || []).slice(0, 4);
    if (blks.length) html += '<ul class="blocker-list">' + blks.map(b => `<li>${esc(b.slice(0, 220))}</li>`).join('') + '</ul>';
    cb.innerHTML = html;
  }

  // Roster + Arsenal
  const builders = (d.builders || []).map(a => `<div class="acard"><div><b>${esc(a.id)}</b></div><div style="color:var(--muted)">Z1 · ${esc(a.adapter)} · ${esc(a.model)}</div></div>`);
  const judges = (d.judges || []).map(a => `<div class="acard judge"><div><b>${esc(a.id)}</b></div><div style="color:var(--muted)">Z2 · ${esc(a.adapter)} · ${esc(a.model)}</div></div>`);
  document.getElementById('rosterBox').innerHTML = builders.concat(judges).join('') || '<span style="color:var(--muted)">No agents configured.</span>';
  const ars = d.arsenal || {};
  document.getElementById('arsenalStat').textContent = `bin:${(ars.bin||[]).length} · lib:${(ars.lib||[]).length} · skills:${(ars.skills||[]).length}`;
  document.getElementById('arsenalDetail').textContent = `Arsenal: bin=[${(ars.bin||[]).join(', ')}] | lib=[${(ars.lib||[]).join(', ')}] | skills=[${(ars.skills||[]).join(', ')}]`;

  // Board
  let rounds = parseBoard(d.board_md || '');
  if (newestFirst) rounds = rounds.slice().reverse();
  document.getElementById('boardPane').innerHTML = rounds.slice(0, 14).map(r => `
    <div class="round-blk"><div class="round-hdr ${r.kind}">${esc(r.title)}</div>
    ${r.msgs.map(m => `<div class="msg"><div class="msg-who">${esc(m.who)}</div><div class="msg-body">${esc(m.body.join('\n').trim())}</div></div>`).join('')}
    </div>`).join('') || '<span style="color:var(--muted)">BOARD.md is empty. Run `foundry init` first.</span>';

  // Showcase
  const shots = d.screenshots || [];
  document.getElementById('galleryBox').innerHTML = shots.map(p => {
    const enc = encodeURIComponent(p);
    return `<div class="thumb" onclick="window.open('/api/img?path=${enc}','_blank')"><img src="/api/img?path=${enc}" loading="lazy"><span>${esc(p.split('/').pop())}</span></div>`;
  }).join('') || '<span style="color:var(--muted);font-size:12px">No PNG screenshots found in workspace yet.</span>';

  document.getElementById('filesBox').innerHTML = (d.files || []).map(p =>
    `<span class="fchip" onclick="openFile(${JSON.stringify(p)})">${esc(p)}</span>`
  ).join('');
}

async function openFile(p){
  document.getElementById('modalTitle').textContent = p;
  document.getElementById('modalContent').textContent = 'Loading...';
  document.getElementById('fileModal').style.display = 'flex';
  const r = await fetch('/api/file?path=' + encodeURIComponent(p));
  const j = await r.json();
  document.getElementById('modalContent').textContent = j.ok ? j.content : ('Error: ' + j.error);
}
async function sendHuman(autoRun = true){
  const el = document.getElementById('humanInput'); const msg = el.value.trim(); if(!msg) return;
  const extra = parseInt(document.getElementById('extraRounds')?.value || '3', 10) || 3;
  const r = await fetch('/api/inject', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({message:msg, auto_run:Boolean(autoRun), extra_rounds:extra})});
  if ((await r.json()).ok) { el.value=''; refreshAll(); }
}
async function newProject(){
  const title = prompt('New project name (current project is auto-archived safely):', '');
  if(!title || !title.trim()) return;
  const goal = prompt('Initial goal (leave blank to just create workspace):', '') || '';
  const r = await fetch('/api/new-project', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({title:title.trim(), goal:goal.trim(), auto_run:Boolean(goal.trim()), extra_rounds:3})});
  const j = await r.json();
  if (j.ok) { refreshAll(); } else { alert('Error: ' + (j.error||'failed')); }
}
async function switchRun(){
  const name = document.getElementById('runSelect')?.value || ''; if(!name) return;
  if(!confirm('Switch workspace to ' + name + '? Current workspace will be archived automatically.')) return;
  const r = await fetch('/api/switch-run', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({run_name:name})});
  if ((await r.json()).ok) { refreshAll(); }
}
async function togglePause(){ await fetch('/api/toggle-pause', {method:'POST'}); refreshAll(); }
refreshAll();
setInterval(refreshAll, 5000);
</script>
</body>
</html>
"""


def _safe_workspace_path(workspace_dir: pathlib.Path, rel: str) -> Optional[pathlib.Path]:
    try:
        root = workspace_dir.resolve()
        target = (root / rel).resolve()
        if str(target).startswith(str(root)) and target.is_file():
            return target
    except Exception:
        pass
    return None


def _collect_workspace_state(
    *,
    name: str,
    backend: str,
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    arsenal_dir: pathlib.Path,
    ops_room_dir: pathlib.Path,
    builders: Sequence[AgentSpec],
    judges: Sequence[AgentSpec],
) -> Dict[str, Any]:
    pause_file = ops_room_dir / "PAUSE_FOUNDRY"
    board_md = ""
    if (workspace_dir / "BOARD.md").is_file():
        board_md = (workspace_dir / "BOARD.md").read_text(encoding="utf-8", errors="ignore")[-40000:]

    screenshots: List[str] = []
    files: List[str] = []
    if workspace_dir.is_dir():
        all_files = sorted(
            (p for p in workspace_dir.rglob("*") if p.is_file() and not any(s in SKIP_DIRS for s in p.parts)),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for fp in all_files:
            rel = fp.relative_to(workspace_dir).as_posix()
            if rel.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                if len(screenshots) < 12:
                    screenshots.append(rel)
            elif len(files) < 60:
                files.append(rel)

    latest_verdict: Dict[str, Any] = {}
    vdir = ops_room_dir / "verdicts"
    if vdir.is_dir():
        vs = sorted(vdir.glob("*.json"))
        if vs:
            try:
                latest_verdict = json.loads(vs[-1].read_text(encoding="utf-8"))
            except Exception:
                pass

    return {
        "ok": True,
        "name": name,
        "backend": backend,
        "paused": pause_file.exists(),
        "board_md": board_md,
        "screenshots": screenshots,
        "files": files,
        "latest_verdict": latest_verdict,
        "arsenal": ensure_arsenal(arsenal_dir),
        "runs": list_runs(workspace_dir, runs_archive_dir, arsenal_dir),
        "builders": [{"id": b.id, "adapter": b.adapter, "model": b.model} for b in builders],
        "judges": [{"id": j.id, "adapter": j.adapter, "model": j.model, "focus": j.focus} for j in judges],
    }


def create_hud_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8787,
    name: str = "DarkBox Foundry",
    backend: str = "local",
    workspace_dir: pathlib.Path,
    runs_archive_dir: pathlib.Path,
    arsenal_dir: pathlib.Path,
    ops_room_dir: pathlib.Path,
    builders: Sequence[AgentSpec] = (),
    judges: Sequence[AgentSpec] = (),
    rules_file: Optional[pathlib.Path] = None,
    skills_dir: Optional[pathlib.Path] = None,
    docker_image: str = "darkbox-foundry-sandbox:latest",
    docker_network: str = "bridge",
    executor: Callable[..., ExecResult] = run_agent_local,
) -> ThreadingHTTPServer:
    ops_room_dir.mkdir(parents=True, exist_ok=True)
    pause_file = ops_room_dir / "PAUSE_FOUNDRY"
    worker_lock = threading.Lock()
    worker_state: Dict[str, Any] = {"running": False, "last_result": None}

    def _infer_current_slug() -> str:
        if (workspace_dir / "BOARD.md").is_file():
            first = ((workspace_dir / "BOARD.md").read_text(encoding="utf-8", errors="ignore").splitlines() or [""])[0]
            first = re.sub(r"^#\s*Shared Message Board\s*[-—:]?\s*", "", first, flags=re.IGNORECASE).strip()[:48]
            slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", first).strip("_").lower()
            if slug:
                return slug
        return "saved_project"

    def _launch_background_rounds(extra_rounds: int) -> bool:
        if not builders:
            return False
        with worker_lock:
            if worker_state["running"]:
                return True
            worker_state["running"] = True
        if pause_file.exists():
            pause_file.unlink()

        def _bg() -> None:
            try:
                res = run_foundry_loop(
                    workspace_dir=workspace_dir,
                    runs_archive_dir=runs_archive_dir,
                    arsenal_dir=arsenal_dir,
                    ops_room_dir=ops_room_dir,
                    builders=builders,
                    judges=judges,
                    rules_file=rules_file,
                    skills_dir=skills_dir,
                    max_rounds=max(1, min(int(extra_rounds or 3), 12)),
                    backend=backend,
                    docker_image=docker_image,
                    docker_network=docker_network,
                    stagger_sec=0.0 if executor is not run_agent_local else 2.0,
                    executor=executor,
                )
                worker_state["last_result"] = res
            finally:
                with worker_lock:
                    worker_state["running"] = False

        threading.Thread(target=_bg, daemon=True).start()
        return True

    class HudHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send(self, code: int, body: bytes, ctype: str = "text/html; charset=utf-8") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self._send(200, HUD_HTML.encode("utf-8"))
                return
            if parsed.path == "/api/live":
                data = _collect_workspace_state(
                    name=name,
                    backend=backend,
                    workspace_dir=workspace_dir,
                    runs_archive_dir=runs_archive_dir,
                    arsenal_dir=arsenal_dir,
                    ops_room_dir=ops_room_dir,
                    builders=builders,
                    judges=judges,
                )
                data["running"] = bool(worker_state["running"])
                self._send(200, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
                return
            if parsed.path == "/api/file":
                rel = (urllib.parse.parse_qs(parsed.query).get("path") or [""])[0]
                fp = _safe_workspace_path(workspace_dir, rel)
                if not fp:
                    self._send(404, b'{"ok":false,"error":"not_found"}', "application/json")
                    return
                content = fp.read_text(encoding="utf-8", errors="replace")[:120000]
                self._send(200, json.dumps({"ok": True, "path": rel, "content": content}, ensure_ascii=False).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/img":
                rel = (urllib.parse.parse_qs(parsed.query).get("path") or [""])[0]
                fp = _safe_workspace_path(workspace_dir, rel)
                if not fp:
                    self._send(404, b"not found", "text/plain")
                    return
                ctype = mimetypes.guess_type(str(fp))[0] or "image/png"
                self._send(200, fp.read_bytes(), ctype)
                return
            self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n > 0 else b"{}"
            try:
                body = json.loads(raw.decode("utf-8", errors="ignore") or "{}")
            except Exception:
                body = {}
            if parsed.path == "/api/inject":
                msg = str(body.get("message") or "").strip()
                if not msg:
                    self._send(400, b'{"ok":false,"error":"empty_message"}', "application/json")
                    return
                workspace_dir.mkdir(parents=True, exist_ok=True)
                inject_board_note(workspace_dir, "HUMAN OPERATOR", msg)
                started = _launch_background_rounds(int(body.get("extra_rounds") or 3)) if body.get("auto_run") else False
                self._send(200, json.dumps({"ok": True, "engine_started": started}).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/new-project":
                title = str(body.get("title") or "").strip()
                goal = str(body.get("goal") or "").strip()
                if not title:
                    self._send(400, b'{"ok":false,"error":"missing_title"}', "application/json")
                    return
                res = init_workspace(
                    workspace_dir, runs_archive_dir, arsenal_dir,
                    new_run=True, archive_label=_infer_current_slug(), run_title=title, agent_count=len(builders),
                )
                if goal:
                    inject_board_note(workspace_dir, "HUMAN OPERATOR", f"NEW PROJECT GOAL ({title}):\n{goal}")
                res["engine_started"] = _launch_background_rounds(int(body.get("extra_rounds") or 3)) if (body.get("auto_run") and goal) else False
                self._send(200, json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/toggle-pause":
                if pause_file.exists():
                    pause_file.unlink()
                else:
                    pause_file.write_text("paused_from_hud\n", encoding="utf-8")
                self._send(200, json.dumps({"ok": True, "paused": pause_file.exists()}).encode("utf-8"), "application/json")
                return
            if parsed.path == "/api/switch-run":
                rname = str(body.get("run_name") or "").strip()
                res = switch_run(workspace_dir, runs_archive_dir, rname, save_current_as=_infer_current_slug())
                self._send(200, json.dumps(res, ensure_ascii=False).encode("utf-8"), "application/json")
                return
            self._send(404, b'{"ok":false}', "application/json")

    return ThreadingHTTPServer((host, port), HudHandler)

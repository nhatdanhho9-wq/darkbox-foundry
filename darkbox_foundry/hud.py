"""Self-contained HUD assets for offline and wheel installs."""

HUD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DarkBox Foundry • Live HUD</title>
<style>
:root{
 color-scheme:dark;
 --bg:#0d0f15;--panel:#161922;--sink:#10121a;--line:#2c303d;--text:#f2f3fc;
 --muted:#c2c7da;--accent:#b6a3ff;--mint:#68e4ba;--red:#ff8c97;--gold:#ffc881;
 --mono:ui-monospace,"SFMono-Regular",Consolas,monospace;
}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.52 "Inter","Segoe UI",Arial,sans-serif;overflow-wrap:anywhere}
button,select,textarea,input{font:inherit;color:inherit;border:1px solid #818ba8;border-radius:8px;background:#202430;padding:0 13px;min-height:38px}
button,select{cursor:pointer;font-weight:600;font-size:13px}
button{display:inline-flex;align-items:center;justify-content:center;gap:7px}
button:hover,select:hover{background:#2a2e40}
button.primary{background:#b7a4ff;color:#19132d;border-color:transparent}
button.primary:hover{background:#d2c5ff}
button:disabled{opacity:.55;cursor:default}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
svg{vertical-align:middle;flex:none}
h1,h2,h3,p{margin:0}
h1{font-size:28px;letter-spacing:-.8px;line-height:1.2}
h2{font-size:16px;letter-spacing:-.25px;display:flex;align-items:center;gap:10px}
h2 svg{color:var(--accent)}
.sub,small{font-size:14px;color:#dce1f2}
.wrap{max-width:1510px;margin:auto;padding:0 3.6vw}
.flex,.spread,.brand{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.spread{justify-content:space-between}
header{border-bottom:1px solid var(--line);background:#12141c}
.capbar{display:none;gap:6px;flex-wrap:wrap;align-items:center;padding:8px 3.6vw;border-bottom:1px solid var(--line);background:#10131b}
.capbar b{font-size:13px;font-weight:700}
header .wrap{min-height:66px}
.brand{font-size:18px;letter-spacing:-.45px;font-weight:700;gap:11px}
#backendPill{color:var(--muted);font-weight:500;letter-spacing:0;font-size:13px;padding-left:13px;border-left:1px solid #494d5e}
.status{color:var(--mint);font-size:13px;font-weight:600}
#statusPill:not(.warn):not(.bad){color:#22C55E}
.status:before{content:"";display:inline-block;width:7px;height:7px;background:currentColor;border-radius:50%;vertical-align:2px;margin-right:7px}
.warn{color:var(--gold)}
.good{color:var(--mint)}
.bad{color:var(--red)}
#pauseBtn{margin-left:9px;min-height:32px}
.project{padding:24px 0 22px}
#quick{display:none}
#review,#capabilities{scroll-margin-top:12px}
#runSelect{max-width:185px;background:var(--panel)}
.grid{display:grid;grid-template-columns:minmax(0,1.32fr) minmax(0,1fr);gap:20px;align-items:start;padding-bottom:30px}
.stack{display:grid;gap:18px}
section,dialog{background:var(--panel);border:1px solid var(--line);border-radius:14px;color:inherit}
.head{padding:16px 20px;border-bottom:1px solid var(--line);min-height:58px}
.pad{padding:18px 20px}
.ghost{background:transparent;border-color:transparent;color:var(--muted);min-height:30px;padding:0 4px}
.compose{margin:18px 20px 0;background:var(--sink);border:1px solid #818ba8;border-radius:10px;padding:12px}
textarea,input{background:var(--sink);display:block;width:100%}
textarea{resize:vertical;min-height:62px;padding:8px}
textarea::placeholder,input::placeholder{color:#979db2}
#humanInput{border:none;padding:1px 3px;min-height:55px;margin-bottom:8px}
#extraRounds{background:var(--sink);font-weight:500;color:#d4d7e4;padding:0 6px}
#boardPane{padding-top:10px;padding-bottom:14px;overflow:visible}
.msg:last-child{margin-bottom:8px}
.board-foot{padding:0 20px 16px}
#historyBtn{display:flex;width:100%;min-height:38px;border:1px solid #818ba8;border-radius:8px;color:#d6ccff;background:#1b1f2d;font-size:13px;font-weight:600}
#historyBtn:hover{background:#252a3c;border-color:#a89bdf}
#historyBtn[hidden]{display:none}
.round-title{display:flex;gap:10px;align-items:center;color:var(--muted);font-size:13px;font-weight:600;margin:15px 0}
.round-title:after{content:"";background:var(--line);height:1px;flex:1}
.msg{display:flex;gap:13px;margin:15px 0 20px}
.avatar{width:32px;height:32px;flex:none;display:grid;place-items:center;border-radius:10px;font-weight:700;color:#a6c8ff;background:#253653}
.avatar.c1{background:#46302a;color:#ffb585}
.avatar.c2{background:#332c50;color:#c9b3ff}
.avatar.c3{background:#183c36;color:var(--mint)}
.msg p{white-space:pre-wrap;color:#d3d6e4;margin-top:3px;line-height:1.56}
code{font: .92em var(--mono);color:#d4c7ff;background:#26243a;padding:1px 4px;border-radius:4px}
.gate{color:var(--mint)}
.judge b{display:block}
.judge{display:grid;grid-template-columns:1fr auto;gap:4px 12px;align-items:center;padding-top:11px;margin-top:11px;border-top:1px solid var(--line)}
.judge .sub{margin-left:8px;font-size:14px;color:#e4e8f6}
.points{font-variant-numeric:tabular-nums;font-size:15px;font-weight:700}
.summary{display:flex;align-items:center;gap:20px}
.score{position:relative;width:86px;flex:none}
.score svg{width:100%;display:block}
.score strong{position:absolute;inset:0;display:grid;place-items:center;font-size:22px;letter-spacing:-.7px;color:var(--text)}
.vote{font-size:18px;font-weight:700;margin-bottom:4px}
#councilPill{font-size:13px;font-weight:700;background:#ffffff09;padding:3px 10px;border-radius:6px}
.tool{display:flex;align-items:center;justify-content:space-between;gap:10px}
.tool+.tool{margin-top:11px}
.tool p{font-size:13px;color:var(--muted)}
.chips{display:flex;gap:7px;flex-wrap:wrap}
.chip{border-radius:6px;border:1px solid #343947;background:var(--sink);font:13px/1.5 var(--mono);padding:4px 8px;color:#d4d8e7;max-width:100%;min-height:0}
#capLegend{margin-bottom:10px}
#chainStat{margin:14px 0 8px;border-top:1px solid var(--line);padding-top:10px}
#arsenalDetail:not(:empty){margin-top:14px}
#rosterBox{display:grid;grid-template-columns:1fr 1fr;gap:14px}
#rosterBox p{margin-top:5px}
#galleryBox img{width:120px;max-width:100%;height:76px;object-fit:cover;border-radius:6px;margin-bottom:10px}
dialog{width:min(470px,94vw);padding:20px;max-height:90vh}
dialog::backdrop{background:#060810c9}
dialog label{display:block;margin:15px 0 6px}
dialog form>.flex{justify-content:end;margin-top:18px}
#fileModal{width:min(920px,94vw)}
#accountsBtn{min-height:32px;border-color:#697293;background:#1e2232;color:#e9e6ff}
#accountsBtn:hover{background:#292f45;border-color:var(--accent)}
#accountsModal{width:min(880px,96vw);padding:0;overflow:hidden}
#accountsModal .acc-wrap{display:flex;flex-direction:column;max-height:min(88vh,90dvh);overflow:hidden}
#accountsModal .acc-head,#accountsModal .acc-foot{flex:none;padding:16px 20px;border-bottom:1px solid var(--line);background:#121520}
#accountsModal .acc-foot{border-bottom:none;border-top:1px solid var(--line);position:relative;z-index:3}
#accountsModal .acc-body{flex:1 1 auto;min-height:0;padding:16px 20px;overflow:auto;display:grid;gap:14px}
#accountsModal label{display:inline-flex;align-items:center;gap:7px;margin:0;cursor:pointer;font-size:13px;color:var(--text)}
#accountsModal input[type="checkbox"],#accountsModal input[type="radio"]{appearance:none;-webkit-appearance:none;width:18px;height:18px;min-height:18px;padding:0;display:inline-block;cursor:pointer;flex:none;border:2px solid #e7eefc;background:#10141e;border-radius:4px}
#accountsModal input[type="radio"]{border-radius:50%}
#accountsModal input[type="checkbox"]:checked{background:#d9ccff;border-color:#fff;box-shadow:inset 0 0 0 3px #241b3d}
#accountsModal input[type="radio"]:checked{border-color:#fff;background:radial-gradient(circle at center,#241b3d 0 4px,#d9ccff 5px)}
#accountsModal input:disabled{border-color:#c5d0e4;background:#2a3144;opacity:1}
#accountsModal label{white-space:nowrap}
#accountsSummary{font-size:13px;line-height:1.4}
.acc-cmd,.acc-cmd code{font-size:15px;line-height:1.45}
#accountPill{font-size:12px;font-weight:700;border-radius:999px;padding:2px 8px;border:1px solid #695434;background:#261f14}
#accountPill.good{border-color:#2a725a;background:#132c24}
#accountPill:empty{display:none}
#accountsModal .acc-body{overscroll-behavior:contain;scroll-padding-block:12px}
#accountsModeBadge{max-width:100%;overflow-wrap:anywhere}
.acc-head>div,.acc-card,.slot-row{min-width:0}
.acc-bar{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:12px 14px;background:var(--sink);border:1px solid var(--line);border-radius:10px}
.acc-banner{padding:10px 14px;border-radius:8px;border:1px solid #49506a;background:#1b2030;font-size:13px;color:#e4e8f6}
.acc-banner.warn{border-color:#7d6237;background:#261f14;color:var(--gold)}
.acc-banner.good{border-color:#2b6b58;background:#132622;color:var(--mint)}
.acc-card{background:var(--sink);border:1px solid var(--line);border-radius:12px;padding:14px 16px;display:grid;gap:11px}
.acc-top{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.acc-name{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.acc-badge{display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:700;border:1px solid #3a4054;background:#1b1f2d;color:var(--muted)}
.acc-badge.ok{border-color:#2a725a;background:#132c24;color:var(--mint)}
.acc-badge.off{border-color:#695434;background:#261f14;color:var(--gold)}
.acc-roles{display:flex;align-items:center;gap:16px;flex-wrap:wrap;padding:9px 12px;background:#151824;border-radius:8px;border:1px solid #262b3b}
.acc-roles label.disabled{opacity:1;color:#d5dced;cursor:not-allowed}
.acc-warn{font-size:12px;color:var(--gold)}
.acc-slots{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.slot-pill{display:inline-flex;align-items:center;gap:6px;border-radius:6px;border:1px solid #343947;background:#171b27;font:12px/1.4 var(--mono);padding:4px 8px;color:#d4d8e7;max-width:100%}
.slot-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;width:100%;min-width:0}
.slot-row .slot-pill{overflow-wrap:anywhere}
.slot-pill button{min-height:0;padding:0 5px;border:none;background:transparent;color:var(--muted);font-size:14px}
.slot-pill button:hover{color:var(--red);background:transparent}
.acc-actions{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.acc-cmd{display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:15px;color:#e7eefc}
.acc-mini{min-height:30px;padding:0 10px;font-size:12px}
.device-box{padding:12px 14px;border-radius:10px;border:1px solid #48688c;background:#121d2b;display:grid;gap:8px}
.device-box a{color:var(--mint);font-weight:700;word-break:break-all}
.device-code{display:inline-flex;align-items:center;gap:10px;flex-wrap:wrap}
.device-code strong{font:700 20px/1.2 var(--mono);letter-spacing:2px;padding:6px 12px;border-radius:8px;background:#0b111a;border:1px solid #426085;color:#fff}
@media(max-width:460px){
 #accountsModal .acc-wrap{max-height:90dvh}
 #accountsModal .acc-head,#accountsModal .acc-foot,#accountsModal .acc-body{padding:8px 10px;gap:6px}
 #accountsSubtitle,.acc-roles .long-role,.long-role,#accountsModal .acc-bar p{display:none}
 #accountsModal .acc-foot .spread{display:grid;grid-template-columns:auto 1fr}
 #accountsModal .acc-foot .spread>div:first-child{display:contents}
 #accountsModal .acc-foot .spread>div:last-child{justify-self:end}
 #accountsSummary{grid-column:1/-1;grid-row:1;font-size:13px;color:#f7f8ff}
 #accountsModal .acc-bar{padding:8px}
 #accountsModal .acc-bar button{font-size:12px;min-height:34px;padding:0 8px}
 #accountsModal .acc-body{scrollbar-gutter:stable;min-height:0}
 #accountsModal .acc-wrap{overflow:hidden}
 #accountsList{display:grid;gap:28px;min-width:0}
 #accountsList .acc-top::after{content:attr(data-position);color:#dce1f2;font-size:13px;font-weight:650}
 #accountsModal .acc-card{scroll-margin-block:4px}
 #accountsModalTitle{font-size:16px;margin:0}
 #accountsModal .acc-head{display:flex;align-items:center;justify-content:space-between}
 #accountsModal .acc-head .flex,#accountsModal .acc-foot .flex{gap:6px;flex-wrap:nowrap}
 #accountsModal .acc-foot{display:grid;grid-template-columns:minmax(0,1fr);gap:5px}
 #accountsModal .acc-foot .spread{gap:5px}
 #profileStatus,#saveHint{margin:0;font-size:12px;line-height:1.3}
 #accountsModal .acc-foot button{white-space:nowrap}
 #accountsModal .acc-head button,#accountsModal .acc-foot button{min-height:32px;padding:0 8px;font-size:12px}
 #accountsModal label{font-size:12px;gap:5px;min-height:26px}
 .acc-card{padding:10px;gap:8px}
 .acc-roles,.slot-row{gap:4px 10px}
 .acc-roles{padding:5px 8px}
 .slot-row .slot-pill{flex-basis:100%;width:100%}
}
@media(max-width:375px){
 #accountsModal .acc-foot .spread{grid-template-columns:1fr}
 #accountsModal .acc-foot .spread>div:last-child{justify-self:stretch;justify-content:space-between}
}
pre{white-space:pre-wrap;background:var(--sink);padding:14px;border-radius:6px;max-height:65vh;overflow:auto}
#notice{position:fixed;top:14px;right:16px;z-index:40;max-width:min(420px,92vw);pointer-events:none;background:#303548;color:white;border:1px solid #49506a;border-radius:10px;padding:10px 16px;box-shadow:0 5px 22px #0006}
#notice:empty{display:none}
@media(max-width:1020px){
 .wrap{padding:0 2vw}.grid{gap:14px;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr)}
 .judge .sub{display:block;margin:0}
 .compose{margin:14px 14px 0}.head,.pad{padding:14px}
}
@media(max-width:820px){
 .wrap{padding:0 14px}.capbar{display:flex;padding:8px 14px}.grid{grid-template-columns:100%}
 header .wrap{min-height:58px;padding-top:8px;padding-bottom:8px}.brand{font-size:16px;gap:10px}
 button:not(.primary),select,textarea,input,.compose{border-color:#C9D1E3}
 #statusPill.status:not(.warn):not(.bad){color:#22C55E}
 .project{padding:2px 0 4px;display:block}.project .flex{margin-top:4px;display:grid;grid-template-columns:auto 1fr auto;gap:6px}
 #runSelect{max-width:100%;width:100%;text-overflow:ellipsis}
 h1{font-size:22px}.summary{gap:14px}
 .head{min-height:40px;padding:6px 12px}
 .stack{display:contents}
 #boardPane{padding-top:6px;padding-bottom:10px;overflow:visible;max-height:none}
 .board-foot{padding:0 12px 12px}
 #historyBtn{font-size:14px;min-height:40px;color:#d6ccff;background:#1b1f2d}
 .capbar .chip{font-family:inherit;font-size:15px;padding:4px 8px}
 .sub,small,.round-title,.tool p,.judge .sub,#fileCount,#toolStat,#arsenalStat,#backendPill{font-size:15px;color:#f7f8ff;font-weight:600}
 #workspace{order:2}
 #quick{display:flex;gap:8px;margin-bottom:4px}
 #quick a{flex:1;color:#f7f8ff;text-decoration:none;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:15px}
 #quick b{float:right}
 button,select{font-size:15px;min-height:40px;padding:0 10px}
 textarea,input{font-size:16px}#humanInput{min-height:40px}
 .compose{padding:6px;margin:6px 10px 0}.compose .flex{gap:5px}
 #pauseBtn,#accountsBtn{margin:0;min-height:36px}
 #backendPill{border:none;padding:0;font-size:15px;color:#f7f8ff}
 .status{font-size:15px}
 .msg{gap:10px;margin:6px 0 10px}
 .msg:last-child{margin-bottom:16px}
 .round-title{margin:6px 0;font-size:15px;color:#f7f8ff}.msg p{font-size:16px;line-height:1.5;color:#f4f6ff}
 .msg b{font-size:16px}
}
@media(max-width:460px){
 .wrap{padding:0 10px}.brand{font-size:16px}.brand svg{width:23px}
 header .wrap{gap:10px;padding:8px 10px;min-height:58px}
 header .wrap{display:grid;grid-template-columns:1fr auto auto;gap:8px}
 header .flex{display:contents}
 header .brand{grid-column:1/3;gap:8px;font-size:15px}
 header #statusPill{grid-column:3;grid-row:1;justify-self:end}
 header #preview{text-align:center}
 header #preview[hidden]+#accountsBtn{grid-column:1/3}
 #accountsBtn,#pauseBtn{min-height:34px;padding:0 9px;font-size:13px}
 #preview{padding:4px 9px;font-size:13px}
 #statusPill.status:not(.warn):not(.bad){color:#22C55E}
 .project .flex{grid-template-columns:1fr 1fr}
 #runSelect{grid-column:1/-1;grid-row:2}
 .compose{margin:8px 8px 0}.compose .spread{gap:6px}
 .compose button{padding:0 10px}#extraRounds{padding:0 4px;font-size:14px}
 .msg{font-size:16px}.avatar{width:28px;height:28px}
 .msg b{font-size:16px}
 .score{width:76px}.score strong{font-size:20px}
 #backendPill{font-size:15px;color:#f7f8ff}
}

#preview{color:var(--mint);text-decoration:none;font-weight:650;border:1px solid #428875;padding:6px 12px;border-radius:7px}
#preview:after{content:" ↗"}
#pipeline,.brief,#agents{display:grid;gap:10px;margin-bottom:14px}
#pipeline{grid-template-columns:repeat(4,1fr)}
#pipeline div{background:#1e2231;padding:10px 14px;border-radius:6px;border-top:3px solid #525971;font-weight:600}
#pipeline .active{border-color:var(--mint);color:var(--mint);background:#19312e}
#agents{grid-template-columns:repeat(auto-fit,minmax(175px,1fr))}
#agents div{padding:9px 12px;background:var(--panel);border:1px solid var(--line);border-radius:9px;font-size:13px}
#agents small{font-size:12px;display:block;margin-top:3px}
#agents b{color:var(--accent)}
.brief{grid-template-columns:1.32fr 1fr;gap:20px}
#pilot,#shots{padding:15px 20px}
#askBtn{flex:none;min-width:68px}
#pilot form{display:flex;gap:10px;margin-top:12px}
#pilotLabel{font-size:13px;color:var(--muted);margin-top:5px}
#answer{white-space:pre-wrap;margin:8px 0}
#galleryBox{gap:12px;margin-top:8px}
#galleryBox img{width:180px;height:auto;display:block;margin:0}
#galleryBox a{display:flex;gap:16px;align-items:center;text-decoration:none;color:var(--muted)}
.project{padding:14px 0}
@media(max-width:820px){
 #pipeline{grid-template-columns:repeat(2,1fr);gap:6px}
 #pipeline div{padding:7px 9px;font-size:13px}
 #agents{grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
 #agents div{padding:7px}
 .brief,.grid{display:contents}
 #pilot,#shots{padding:10px 12px}
 #galleryBox a{width:100%;flex-direction:column;gap:6px;align-items:start}
 #galleryBox img{width:100%}
 main.wrap{display:flex;flex-direction:column;padding-bottom:16px}
 main section{margin-bottom:12px}
 #shots{order:1}
 #agents,#review{order:2}
 #workspace,#capabilities,#arsenal,#insights section:not(#review){order:3}
 .project{padding:8px 0}
 header .flex{flex:1 1 100%;justify-content:space-between}
 .capbar{display:none}
}
[hidden]{display:none!important}
</style>
</head>
<body>
<header><div class="wrap spread">
 <div class="brand">
 <svg width="30" height="32" viewBox="0 0 30 32" aria-hidden="true"><path fill="#d2c6ff" d="M15 0 29 8 15 16 1 8Z"/><path fill="#a68afa" d="m1 10 13 7.5V32L1 24.5Z"/><path fill="#7556db" d="m16 17.5 13-7.5v14.5L16 32Z"/><path fill="#171523" d="M15 5 20 8 15 11 10 8Z"/></svg>
 DarkBox Foundry <span id="backendPill"></span><span id="accountPill" title=""></span></div>
 <div class="flex"><a id="preview" hidden target="_blank" rel="noopener noreferrer">Open Live App</a><button id="accountsBtn" type="button">Accounts &amp; Roles</button><span class="status" id="statusPill">Connecting</span><button id="pauseBtn">Pause</button></div>
</div></header>
<div class="capbar" id="capStrip" aria-label="Capabilities and tools"><b>Capabilities</b></div>
<main class="wrap">
 <div class="project spread">
  <h1 id="foundryName">Workspace</h1>
  <div class="flex">
   <select id="runSelect" aria-label="Archived projects"></select>
   <button id="switchBtn">Switch Project</button><button id="newBtn">+ New Project</button>
  </div>
 </div>
 <nav id="quick" aria-label="Project overview">
  <a href="#review">Final Score <b id="quickScore"></b></a>
  <a href="#capabilities">Tools <b id="quickTools"></b></a>
 </nav>
 <div id="pipeline" aria-label="Live pipeline"></div>
 <div id="agents"></div>
 <div class="brief">
  <section id="pilot">
   <div class="spread"><h2><i data-icon="team"></i>Operator Co-Pilot</h2><span class="good">Read-only</span></div>
   <p id="pilotLabel"></p>
   <form id="ask"><input id="question" aria-label="Ask Co-Pilot" required maxlength="3000" placeholder="What should we check next?"><button class="primary" id="askBtn">Ask</button></form>
   <p id="answer" role="status"></p><button id="plan" hidden>Send Plan → Team Board</button>
  </section>
  <section id="shots"><h2><i data-icon="files"></i>Screenshots Gallery</h2><div id="galleryBox" class="chips"></div></section>
 </div>
 <div class="grid">
 <div class="stack">
  <section>
   <div class="head spread"><h2><i data-icon="board"></i>Live board</h2><button class="ghost" id="orderBtn">Newest first</button></div>
   <form id="compose" class="compose">
    <textarea id="humanInput" aria-label="Instruction for the team" rows="2" required placeholder="What should the team work on next?"></textarea>
    <div class="spread">
     <select id="extraRounds" aria-label="Round limit"><option value="2">2 rounds</option><option value="3" selected>3 rounds</option><option value="5">5 rounds</option></select>
     <div class="flex"><button type="button" class="ghost" id="noteBtn">Note only</button><button class="primary" type="submit"><i data-icon="play"></i>Send &amp; Run</button></div>
    </div>
   </form>
   <div class="pad" id="boardPane" role="region" aria-label="Messages">Loading BOARD.md…</div>
   <div class="board-foot"><button id="historyBtn" aria-controls="boardPane" aria-expanded="false" hidden></button></div>
  </section>
  <section id="workspace"><div class="head spread"><h2><i data-icon="files"></i>Workspace files</h2><span class="sub" id="fileCount"></span></div>
   <div class="pad"><div class="chips" id="filesBox"></div></div>
  </section>
 </div>
 <div class="stack" id="insights">
  <section id="review"><div class="head spread"><h2><i data-icon="shield"></i>Judge Council</h2><span id="councilPill"></span></div>
   <div class="pad" id="councilBox"></div>
   <div class="pad" id="slotState" hidden></div>
  </section>
  <section id="capabilities"><div class="head spread"><h2><i data-icon="box"></i>Capabilities &amp; Tools</h2><span class="sub" id="toolStat"></span></div>
   <div class="pad"><p class="sub" id="capLegend">Declared [[tools]], host PATH toolchains, and $EVO_ARSENAL bin/ are three separate counts. Online means that tool's check passed.</p><div id="toolsBox"></div><p id="chainStat" class="sub"></p><div id="chainBox" class="chips"></div></div>
  </section>
  <section><div class="head spread"><h2><i data-icon="team"></i>Team &amp; Arsenal</h2><span class="sub" id="arsenalStat"></span></div>
   <div class="pad"><div id="rosterBox"></div><div class="sub" id="arsenalDetail"></div></div>
  </section>
 </div>
 </div>
</main>
<dialog id="projectModal"><form id="projectForm">
 <h2>New project</h2><p class="sub">Your current workspace will be archived. Switch back at any time.</p>
 <label for="title">Project name</label><input id="title" required maxlength="96" autofocus>
 <label for="goal">Initial goal (optional, starts a run)</label><textarea id="goal" rows="4"></textarea>
 <div class="flex"><button type="button" id="cancelBtn">Cancel</button><button class="primary">Create project</button></div>
</form></dialog>
<dialog id="fileModal"><div class="spread"><h2 id="modalTitle">File</h2><button id="closeBtn">Close</button></div><pre id="modalContent"></pre></dialog>
<dialog id="accountsModal" aria-labelledby="accountsModalTitle">
 <div class="acc-wrap">
  <div class="acc-head spread">
   <div>
    <h2 id="accountsModalTitle"><i data-icon="team"></i>Accounts &amp; Roles</h2>
    <p class="sub" id="accountsSubtitle">Connect CLI accounts, assign Builder / Judge / Co-Pilot roles, and save straight to foundry.toml.</p>
   </div>
   <div class="flex">
    <span class="acc-badge" id="accountsModeBadge">Loading…</span>
    <button type="button" id="closeAccountsBtn">Close</button>
   </div>
  </div>
  <div class="acc-body" tabindex="0" role="region" aria-label="CLI accounts">
   <div class="acc-bar">
    <div>
     <b>1-Click $HOME OAuth Import</b>
     <p class="sub">Copies only vendor OAuth files into <code>~/.darkbox-profiles/</code> — never touches <code>~/.ssh</code> or <code>~/.aws</code>.</p>
    </div>
    <div class="flex">
     <button type="button" id="importHomeBtn">Import $HOME Login</button>
     <button type="button" id="refreshAccountsBtn">Refresh Status</button>
    </div>
   </div>
   <div id="accountsBanner" class="acc-banner" hidden></div>
   <div id="codexDeviceBox" class="device-box" hidden></div>
   <div id="accountsList" class="stack"></div>
  </div>
  <div class="acc-foot">
   <p id="profileStatus" role="status"></p>
   <p class="sub" id="saveHint">Writes foundry.toml and reloads the roster.</p>
   <div class="spread">
    <div class="flex">
     <label><input type="radio" name="copilotVendor" value="" id="copilotNoneRadio" aria-label="No Co-Pilot"> No Co-Pilot</label>
     <span class="sub" id="accountsSummary" aria-live="polite"></span>
    </div>
    <div class="flex">
     <button type="button" id="cancelAccountsBtn">Cancel</button>
     <button type="button" class="primary" id="saveAccountsBtn">Save Roles to foundry.toml</button>
    </div>
   </div>
  </div>
 </div>
</dialog>
<div role="status" id="notice"></div>
<script>
const $ = id => document.getElementById(id);
const icons = {
  board:'M3 4h18v13H9l-6 4z M7 9h10m-10 4h6',
  shield:'M12 2l9 4v5q-1 8-9 11Q4 19 3 11V6z M8 12l3 3 5-6',
  box:'M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5m-9 5v10M8 4l9 5',
  team:'M15 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2M12 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M16 4q7 3 0 7m1 4q5 1 5 6',
  files:'M2 5h7l3 3h10v12H2z',
  play:'M6 4l13 8-13 8z'
};
for(const i of document.querySelectorAll('[data-icon]')){
  i.innerHTML = `<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8"><path d="${icons[i.dataset.icon]}"/></svg>`;
}
const esc = s => String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;");
let newest = true, latest = {}, seq = 0, timer;
function tell(message){
  $('notice').textContent = message;
  clearTimeout(timer);
  timer=setTimeout(()=>$('notice').textContent='',4500);
}
// Limit the preview by whole messages, leaving scrolling to the page.
const compactBoard = matchMedia('(max-width:820px)');
let expanded = false;
function board(md){
  const groups=[];
  let group, msg;
  for(const line of md.split('\n')){
    if(line.startsWith('## [')){
      const title=line.slice(4).replace(/\]$/,'');
      group={title,messages:[]};
      groups.push(group);
      msg=null;
    }else if(group){
      if(line.startsWith('### ')){
        msg={who:line.slice(4),lines:[]};
        group.messages.push(msg);
      }else if(line.trim()||msg){
        if(!msg){
          const who=group.title.includes('OPERATOR')?'Operator':group.title.includes('HOST GATE')?'Foundry':'System';
          msg={who,lines:[]};
          group.messages.push(msg);
        }
        msg.lines.push(line);
      }
    }
  }
  if(newest) groups.reverse();
  const count=groups.reduce((n,g)=>n+g.messages.length,0);
  const limit=compactBoard.matches?3:4;
  const history=$('historyBtn');
  history.hidden=count<=limit;
  history.setAttribute('aria-expanded',String(expanded));
  const more=Math.max(0,count-limit);
  history.textContent=expanded?`Show latest ${limit} messages`:`Show all ${count} messages (${more} older)`;
  let remaining=expanded?count:limit;
  $('boardPane').innerHTML=groups.map(g=>{
    if(!remaining||!g.messages.length)return '';
    const visible=g.messages.slice(0,remaining);
    remaining-=visible.length;
    const title=g.title.replace('HOST GATE VERDICT','Gate verdict').replace('HUMAN OPERATOR','Operator note');
    const messages=visible.map(m=>{
      const who=m.who.replace(/^agent-/i,'');
      const style=({claude:1,grok:2,foundry:3,operator:2})[who.toLowerCase()]||0;
      const text=esc(m.lines.join('\n').trim()).replace(/\x60([^\x60\n]+)\x60/g,'<code>$1</code>');
      return `<div class="msg"><span aria-hidden="true" class="avatar c${Number(style)}">${esc(who.slice(0,1).toUpperCase())}</span><div><b>${esc(m.who)}</b><p>${text}</p></div></div>`;
    }).join('');
    return `<div class="round-title">${esc(title)}</div>${messages}`;
  }).join('') || 'Send a note to start the board.';
}
function council(v){
  const l=v.layer2||{}, passed=v.final_pass;
  const state=l.provisional?'Review':passed?'Pass':'Fail';
  const tone=l.provisional?'warn':passed?'good':'bad';
  $('quickScore').textContent=v.layer1?state+' '+v.final_score:'Pending';
  $('quickScore').className=v.layer1?tone:'';
  $('councilPill').className=tone;
  $('councilPill').textContent=v.layer1?state.toUpperCase():'';
  if(!v.layer1){
    $('councilBox').textContent='No review yet. Run a round to see the verdict.';
    return;
  }
  const score=Math.min(100,Math.max(0,Number(v.final_score)||0));
  const label=l.skipped?'Review skipped':`${Number(l.pass_votes)||0} of ${Number(l.judges_total)||0} approved`;
  const check=v.layer1.verification;
  const evidence=check?.status==='no_tests'?'No tests discovered':check?.status==='not_configured'?'No verification command':
    check?.exit_code!=null?'Verification exit '+check.exit_code:check?.status;
  const detail=l.provisional?'Council pending':l.reason||v.mode;
  $('councilBox').innerHTML=`
    <div class="summary">
      <div style="text-align:center;flex:none"><div class="score ${tone}">
        <svg viewBox="0 0 100 100" fill="none" stroke-width="7" aria-label="Score out of 100">
          <circle cx="50" cy="50" r="44" stroke="#303544"/>
          <circle cx="50" cy="50" r="44" stroke="currentColor" stroke-linecap="round" pathLength="100" stroke-dasharray="${score} 100" transform="rotate(-90 50 50)"/>
        </svg><strong>${score}</strong>
      </div><b>Final Score</b></div>
      <div><div class="vote">${label}</div><div class="sub">Layer 1 · ${esc(v.layer1.score)}/100 &nbsp; Council · ${esc(l.avg_score??'—')}/100</div>
      <small>${v.demo?'Sample verdict':esc([detail,evidence].filter(Boolean).join(' · '))}</small></div>
    </div>`+
    (l.judges||[]).map(j=>{
      const r=j.verdict||{}, ok=j.ok!==false&&r.pass;
      return `<div class="judge"><div><b>${esc(j.judge)}</b><span class="sub">${esc(r.summary)}</span></div>
      <span class="points ${ok?'good':'bad'}">${j.ok===false?'Unavailable':esc(r.score)+' / 100'}</span></div>`;
    }).join('')+(l.blockers||[]).map(s=>`<p class="bad">${esc(s)}</p>`).join('');
}
let projectEpoch=0;
$('ask').onsubmit=async e=>{
  e.preventDefault();
  const epoch=projectEpoch;
  $('plan').hidden=true;
  $('askBtn').disabled=true;
  $('answer').textContent='Reading the board…';
  const result=await post('copilot',{message:$('question').value});
  $('askBtn').disabled=false;
  if(epoch!==projectEpoch)return;
  $('answer').textContent=result?.reply||'No reply received.';
  $('plan').hidden=!result;
};
$('plan').onclick=async()=>{
  $('plan').disabled=true;
  if(await post('inject',{message:$('answer').textContent,auto_run:false})){
    $('plan').hidden=true;
    tell('Plan added to the team board.');
  }
  $('plan').disabled=false;
};
function render(d){
  const status=d.live_status||{phase:'IDLE',builders:[],judges:[]};
  if(latest.runs?.active_workspace.title!==d.runs.active_workspace.title){
    projectEpoch++;
    $('answer').textContent='';
    $('question').value='';
    $('plan').hidden=true;
  }
  $('pilotLabel').textContent=d.copilot||'Configure [copilot] in foundry.toml for live CLI';
  $('question').disabled=!d.copilot;
  $('askBtn').hidden=!d.copilot;
  $('preview').hidden=!d.preview_url;
  $('preview').href=d.preview_url||'';
  $('pipeline').innerHTML=['Builders','Merge & Git','Layer 1 Gate','Zone 2 Council'].map((label,i)=>
    `<div class="${status.phase===['BUILD_TEAM','MERGE_SYNC','LAYER1_GATE','ZONE2_COUNCIL'][i]?'active':''}">${i+1}. ${label}</div>`).join('');
  $('agents').innerHTML=['builders','judges'].map(k=>d[k].map(a=>{
    const rows=Array.isArray(status[k])?status[k]:[];
    const r=rows.find(b=>b.id===a.id)||a;
    const mode=k==='judges'?'Read-only'+(r.vision?' · Vision':''):'Builder';
    return `<div><b>${esc(a.id)}</b> · ${esc(r.status||'idle')}<small>${esc(a.model||a.adapter)} · ${mode}</small><small>Slot ${r.active_slot}/${r.slot_count} · ${r.elapsed_sec||0}s · ${r.failovers} failovers</small></div>`;
  }).join('')).join('');
  const name=d.runs.active_workspace.title.replace(/^Shared Message Board\s*[-—:]?\s*/,'');
  $('foundryName').textContent=name||d.name;
  $('backendPill').textContent=d.backend==='demo'?'Demo':d.backend;
  if(d.worker_error && latest.worker_error!==d.worker_error)tell(d.worker_error);
  const gate=d.account_gate||{};
  let engine='HUD idle', engineCls='status';
  if(d.paused){engine='Paused';engineCls='status warn';}
  else if(d.running){engine='Running';engineCls='status';}
  else if(!gate.demo && gate.ready){engine='Ready to run';engineCls='status';}
  else if(!gate.demo && gate.ready===false){engine='HUD idle';engineCls='status warn';}
  $('statusPill').textContent=engine;
  $('statusPill').className=engineCls;
  $('statusPill').title=gate.detail||'The foundry loop is idle. This is not an account login.';
  const accountPill=$('accountPill');
  accountPill.textContent=gate.label||'';
  accountPill.className='status '+(gate.ready?'good':'warn');
  accountPill.title=gate.detail||'';
  $('pauseBtn').textContent=d.paused?'Resume':'Pause';
  const runs=d.runs.archived_runs, select=$('runSelect');
  const archives=JSON.stringify(runs.map(r=>r.name));
  if(select.dataset.archives!==archives){
    select.dataset.archives=archives;
    select.replaceChildren(...runs.slice().reverse().map(r=>new Option(r.name.replace(/^\d{8}_\d{6}_/,'').replaceAll('_',' '),r.name)));
    if(!runs.length) select.add(new Option('No archived projects',''));
    select.disabled=!runs.length;
  }
  $('switchBtn').disabled=d.running||!runs.length;
  $('newBtn').disabled=d.running;
  if(latest.board_md!==d.board_md){
    if(latest.runs?.active_workspace.title!==d.runs.active_workspace.title)expanded=false;
    board(d.board_md);
  }
  council(d.latest_verdict);
  const pools=[...d.builders,...d.judges].filter(a=>a.slot_count>1);
  $('slotState').hidden=!pools.length;
  $('slotState').innerHTML=pools.map(a=>`<div class="sub">${esc(a.id)} · ${a.active_slot?'Slot '+a.active_slot+'/'+a.slot_count:'Cooling down'} · ${a.failovers} failover${a.failovers===1?'':'s'}</div>`).join('');
  const caps=d.capabilities||{}, tools=caps.tools||[], chains=caps.toolchains||[];
  const strip=$('capStrip');
  if(strip){
    const chips=tools.slice(0,2).map(t=>`<span class="chip">${esc(t.name)} · ${esc(t.status)}</span>`);
    strip.innerHTML='<b>Declared tools</b>'+(chips.join('')||'<span class="chip">none declared</span>');
  }
  const count=tools.length ? `${caps.tools_online}/${tools.length} online` : 'None';
  $('quickTools').textContent=count;
  $('quickTools').className=caps.tools_online===tools.length?'good':'warn';
  $('toolStat').textContent='Declared tools · '+count;
  $('chainStat').textContent=`${chains.length} toolchains found on the host PATH`;
  $('toolsBox').innerHTML=tools.map(t=>
    `<div class="tool"><div><b>${esc(t.name)}</b><p>${esc(t.description||t.kind)}</p></div>
    <span class="status ${t.status==='online'?'':'warn'}">${esc(t.status)}</span></div>`).join('')||'<small>No custom tools configured.</small>';
  $('chainBox').innerHTML=chains.map(c=>`<span class="chip">${esc(c.name)}</span>`).join('');
  $('rosterBox').innerHTML=['builders','judges'].map((k,i)=>
    `<div><b>${i?'Judges':'Builders'} (${d[k].length})</b>`+d[k].map(a=>`<p>${esc(a.id)} <small>${esc(a.model||a.adapter)}</small></p>`).join('')+'</div>').join('');
  const a=d.arsenal;
  $('arsenalStat').textContent=`$EVO_ARSENAL · bin/ ${a.bin.length} · lib/ ${a.lib.length} · skills/ ${a.skills.length}`;
  $('arsenalDetail').textContent=[...a.bin,...a.lib,...a.skills].join(', ');
  $('fileCount').textContent=d.files.length+' listed';
  if(JSON.stringify(d.files)!==JSON.stringify(latest.files)){
    $('filesBox').replaceChildren(...d.files.map(path=>{
      const b=document.createElement('button');
      b.className='chip';
      b.textContent=path;
      b.onclick=()=>openFile(path);
      return b;
    }));
  }
  if(JSON.stringify(d.screenshots)!==JSON.stringify(latest.screenshots))$('galleryBox').innerHTML=d.screenshots.map(p=>{
    const url='/api/img?path='+encodeURIComponent(p);
    return `<a href="${url}" target="_blank" rel="noopener"><img src="${url}" alt="${esc(p)}">${esc(p)}</a>`;
  }).join('');
  if(!d.screenshots.length)$('galleryBox').textContent='No screenshots yet.';
  latest=d;
}
async function refresh(){
  const n=++seq;
  try{
    const r=await fetch('/api/live',{cache:'no-store'});
    if(!r.ok) throw Error(r.statusText);
    const data=await r.json();
    if(n===seq)render(data);
  }catch(e){
    $('statusPill').className='status bad';
    $('statusPill').textContent='Offline';
    console.error(e);
  }
}
async function post(path,data={}){
  try{
    const url=path.startsWith('/')?path:'/api/'+path;
    const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    const result=await r.json();
    if(!result.ok)throw Error(result.error||r.statusText);
    await refresh();
    return result;
  }catch(e){
    if($('accountsModal').open){
      showAccBanner(e.message,'warn');
      $('accountsBanner').scrollIntoView({block:'nearest'});
    }else tell(e.message);
  }
}
async function openFile(path){
  $('modalTitle').textContent=path;
  $('modalContent').textContent='Loading…';
  $('fileModal').showModal();
  try{
    const r=await fetch('/api/file?path='+encodeURIComponent(path));
    const f=await r.json();
    $('modalContent').textContent=f.ok?f.content:f.error;
  }catch(e){$('modalContent').textContent=e.message;}
}
async function send(run){
  const message=$('humanInput').value.trim();
  if(!message){$('humanInput').focus();return;}
  const result=await post('inject',{message,auto_run:run,extra_rounds:Number($('extraRounds').value)});
  if(result){
    $('humanInput').value='';
    tell(run?(result.engine_started?(latest.backend==='demo'?'Demo round started. No AI connected.':'Instruction sent.'):'Note saved. No builders started.'):'Note saved.');
  }
}
$('compose').onsubmit=e=>{e.preventDefault();send(true);};
$('noteBtn').onclick=()=>send(false);
$('pauseBtn').onclick=()=>post('toggle-pause');
$('orderBtn').onclick=()=>{
  newest=!newest;
  $('orderBtn').textContent=newest?'Newest first':'Oldest first';
  board(latest.board_md||'');
};
compactBoard.addEventListener('change',()=>board(latest.board_md||''));
$('historyBtn').onclick=()=>{
  expanded=!expanded;
  board(latest.board_md||'');
  if(!expanded)$('historyBtn').scrollIntoView({block:'nearest'});
};
$('newBtn').onclick=()=>$('projectModal').showModal();
$('cancelBtn').onclick=()=>$('projectModal').close();
$('closeBtn').onclick=()=>$('fileModal').close();
$('projectForm').onsubmit=async e=>{
  e.preventDefault();
  const title=$('title').value.trim(), goal=$('goal').value.trim();
  if(!title)return;
  if(await post('new-project',{title,goal,auto_run:!!goal,extra_rounds:3})){
    $('projectModal').close();
    $('projectForm').reset();
    $('humanInput').value='';
  }
};
$('switchBtn').onclick=async()=>{
  if(await post('switch-run',{run_name:$('runSelect').value}))$('humanInput').value='';
};
let accountsDraft=null, devicePollTimer=null, activeDeviceSession=null;
function stopDevicePoll(){
  if(devicePollTimer){clearInterval(devicePollTimer);devicePollTimer=null;}
}
function showAccBanner(msg,tone=''){
  const el=$('accountsBanner');
  el.hidden=!msg;
  el.className='acc-banner'+(tone?' '+tone:'');
  el.textContent=msg||'';
}
async function copyText(text,label='Copied'){
  try{
    if(navigator.clipboard?.writeText){await navigator.clipboard.writeText(text);}
    else{
      const ta=document.createElement('textarea');
      ta.value=text;ta.style.position='fixed';ta.style.opacity='0';
      document.body.appendChild(ta);ta.select();document.execCommand('copy');ta.remove();
    }
    tell(label+': '+text);
  }catch(e){tell('Copy manually: '+text);}
}
function renderDeviceBox(sess){
  const box=$('codexDeviceBox');
  if(!sess){box.hidden=true;box.innerHTML='';return;}
  activeDeviceSession=sess;
  box.hidden=false;
  const done=!!sess.logged_in||sess.status==='logged_in';
  const failed=sess.status==='failed';
  const badge=done?'<span class="acc-badge ok">Logged in</span>':failed?'<span class="acc-badge off">Failed</span>':'<span class="acc-badge off">Waiting for browser login…</span>';
  const url=sess.verification_url||'https://auth.openai.com/codex/device';
  const code=sess.user_code||'';
  box.innerHTML=`
    <div class="spread"><b>Codex Device Login (${esc(sess.slot_dir)})</b>${badge}</div>
    <p class="sub">${esc(sess.message||'')}</p>
    ${done?'':`<div>1. Open <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)} ↗</a></div>`}
    ${code&&!done?`<div class="device-code"><span>2. Enter one-time code:</span><strong>${esc(code)}</strong><button type="button" class="acc-mini" id="copyDeviceCodeBtn">Copy Code</button></div>`:''}
  `;
  const copyBtn=$('copyDeviceCodeBtn');
  if(copyBtn) copyBtn.onclick=()=>copyText(code,'Copied Codex device code');
}
const MIN_SLOTS_WARN='Select at least two builders. Failover profiles back up a builder and do not count as peers.';
function updateAccountsSummary(){
  if(!accountsDraft)return;
  const count=role=>accountsDraft.vendors.reduce((n,v)=>n+(v.roles[role]?(v.peer_counts[role]||1):0),0);
  const bs=count('builder'), js=count('judge');
  const cp=accountsDraft.copilot_adapter||'None';
  const selected=accountsDraft.vendors.flatMap(v=>Object.entries(v.role_profiles)
    .filter(([role])=>v.roles[role])
    .flatMap(([,paths])=>paths.map(path=>v.slots.some(s=>s.path===path&&s.authenticated))));
  const loggedIn=selected.filter(Boolean).length;
  const login=$('profileStatus');
  login.textContent=selected.length ? (accountsDraft.demo?'Demo · ':'')+loggedIn+'/'+selected.length+' selected profiles with login' : 'No profiles selected';
  login.className=loggedIn<selected.length?'warn':'';
  $('accountsSummary').textContent=`Selected: ${bs} builder${bs===1?'':'s'} · ${js} judge${js===1?'':'s'} · Co-Pilot: ${cp}`;
  $('copilotNoneRadio').checked=!accountsDraft.copilot_adapter;
  if(bs<2){
    showAccBanner(MIN_SLOTS_WARN,'warn');
  }else if($('accountsBanner').textContent===MIN_SLOTS_WARN){
    showAccBanner('');
  }
}
function addSlot(v){
  const used=new Set(v.profile_dirs);
  let next=v.next_failover_slot;
  let n=2;
  const root=next.slice(0,next.lastIndexOf('/'));
  while(used.has(next))next=`${root}/${v.adapter}-slot-${n++}`;
  v.profile_dirs.push(next);
  if(!v.slots.some(s=>s.path===next))v.slots.push({path:next,authenticated:false,source:'none'});
  return next;
}
function assignRole(v,role,enabled){
  v.roles[role]=enabled;
  v.role_profiles[role]=[];
  if(!enabled)return;
  const used=new Set(Object.values(v.role_profiles).flat());
  const free=v.profile_dirs.find(p=>!used.has(p));
  v.role_profiles[role]=[free||addSlot(v)];
}
function renderAccountsModal(){
  if(!accountsDraft)return;
  const d=accountsDraft;
  $('accountsModeBadge').textContent=d.demo?'Demo · nothing written':(d.config_path?'Live config':'Memory only');
  $('accountsModeBadge').title=d.config_path||'';
  $('saveAccountsBtn').textContent=d.demo?'Preview only':(d.config_path?'Save Roles to foundry.toml':'Apply in Memory');
  $('saveHint').textContent=d.demo?'Demo only. foundry.toml is not written.':(d.config_path?'Writes '+d.config_path+' and reloads the roster.':'Applies the roster in memory. No config file is attached.');
  $('accountsSubtitle').textContent=d.demo
    ?'Interactive preview: test role assignments and connect actions safely without touching host files.'
    :`Manage all 5 CLIs (${d.backend} builders · ${d.judge_backend} judges) without hand-editing foundry.toml.`;
  $('accountsList').innerHTML=d.vendors.map((v,idx)=>{
    const connBadge=v.connected?'<span class="acc-badge ok">Connected</span>':'<span class="acc-badge off">Not logged in</span>';
    const srcBits=[];
    if(!v.installed&&!d.demo) srcBits.push('CLI not on PATH');
    if(v.home_auth_detected) srcBits.push('$HOME session');
    if(v.isolated_profile_count>0) srcBits.push(`${v.isolated_profile_count} isolated profile${v.isolated_profile_count===1?'':'s'}`);
    if(!srcBits.length) srcBits.push(v.connected?'Profile ready':'0 isolated profiles');
    const activeRoles=Object.keys(v.role_profiles).filter(role=>v.roles[role]);
    const target=activeRoles.length>1?`<select class="acc-mini" aria-label="Failover role for ${esc(v.adapter)}" data-backup-role="${idx}">
      ${activeRoles.map(role=>`<option value="${role}">${role==='copilot'?'Co-Pilot':role==='judge'?'Judge':'Builder'}</option>`).join('')}</select>`:'';
    const slotsHtml=v.profile_dirs.map((p,si)=>{
      const detail=(v.slots||[]).find(s=>s.path===p);
      const mark=detail?.authenticated?'✓':'○';
      const rm=si>0?`<button type="button" title="Remove failover slot" data-rm-slot="${idx}:${si}" aria-label="Remove slot ${esc(p)}">×</button>`:'';
      const pill=`<span class="slot-pill"><span class="${detail?.authenticated?'good':''}">${mark}</span>${esc(p)}${rm}</span>`;
      if(v.profile_dirs.length===1)return pill;
      const choices=Object.entries({builder:'Builder',judge:'Judge',copilot:'Co-Pilot'})
        .filter(([role])=>v.roles[role])
        .map(([role,label])=>`<label><input type="checkbox" data-slot-role="${role}" data-slot="${idx}:${si}"
          aria-label="${label} for ${esc(p)}" ${v.role_profiles[role].includes(p)?'checked':''}> ${label}</label>`).join('');
      return `<div class="slot-row">${pill}${choices}</div>`;
    }).join('');
    const connectControl=v.supports_device_login
      ?`<button type="button" class="acc-mini primary" data-device-login="${idx}">Device Login</button>
        <span class="acc-cmd"><code>${esc(v.login_cmd)}</code><button type="button" class="acc-mini" data-copy-cmd="${idx}">Copy</button></span>`
      :`<span class="acc-cmd">Terminal login: <code>${esc(v.login_cmd)}</code><button type="button" class="acc-mini" data-copy-cmd="${idx}">Copy</button></span>`;
    return `<div class="acc-card" data-vendor="${esc(v.adapter)}">
      <div class="acc-top" data-position="CLI ${idx+1} of ${d.vendors.length}${idx+1<d.vendors.length?' ↓':''}">
        <div class="acc-name"><b>${esc(v.label)}</b><code>${esc(v.adapter)}</code>${connBadge}</div>
        <span class="sub">${esc(srcBits.join(' · '))}</span>
      </div>
      <div class="acc-roles">
        <label><input type="checkbox" data-role="builder" data-idx="${idx}" ${v.roles.builder?'checked':''} aria-label="Zone 1 Builder Team"> <span><span class="long-role">Zone 1 </span>Builder<span class="long-role"> Team</span></span></label>
        <label class="${v.supports_judge?'':'disabled'}"><input type="checkbox" data-role="judge" data-idx="${idx}" ${v.roles.judge?'checked':''} ${v.supports_judge?'':'disabled'} aria-label="Zone 2 Judge"> <span><span class="long-role">Zone 2 </span>Judge</span></label>
        <label class="${v.supports_copilot?'':'disabled'}"><input type="radio" name="copilotVendor" value="${esc(v.adapter)}" data-role="copilot" data-idx="${idx}" ${d.copilot_adapter===v.adapter?'checked':''} ${v.supports_copilot?'':'disabled'} aria-label="Operator Co-Pilot"> <span><span class="long-role">Operator </span>Co-Pilot</span></label>
      </div>
      ${v.judge_warning?`<div class="acc-warn">⚠ ${esc(v.judge_warning)}</div>`:''}
      <div class="acc-slots">
        <span class="sub">Slots:</span>${slotsHtml}
        ${target}<button type="button" class="acc-mini" data-add-slot="${idx}">+ Add Failover Slot</button>
      </div>
      <div class="acc-actions">
        <div class="flex">${connectControl}</div>
        <button type="button" class="acc-mini" data-import-one="${idx}">Import $HOME</button>
      </div>
    </div>`;
  }).join('');
  for(const inp of $('accountsList').querySelectorAll('input[data-role]')){
    inp.onchange=()=>{
      const idx=Number(inp.dataset.idx), role=inp.dataset.role;
      const v=accountsDraft.vendors[idx];
      if(role==='copilot'){
        accountsDraft.copilot_adapter=inp.value;
        accountsDraft.vendors.forEach(item=>{
          assignRole(item,'copilot',item.adapter===inp.value);
        });
      }else{
        assignRole(v,role,inp.checked);
      }
      renderAccountsModal();
    };
  }
  for(const inp of $('accountsList').querySelectorAll('input[data-slot-role]')){
    inp.onchange=()=>{
      const [vi,si]=inp.dataset.slot.split(':').map(Number);
      const v=accountsDraft.vendors[vi], role=inp.dataset.slotRole, pool=v.role_profiles[role];
      const path=v.profile_dirs[si];
      if(inp.checked){
        const owner=Object.keys(v.role_profiles).find(r=>r!==role&&v.role_profiles[r].includes(path));
        if(owner){
          inp.checked=false;
          showAccBanner('Each profile can serve one role. Add a failover slot or free this profile first.','warn');
          $('accountsBanner').scrollIntoView({block:'nearest'});
          return;
        }
        pool.push(path);
      }
      else if(pool.length===1){
        inp.checked=true;
        showAccBanner('Keep one profile for each selected role, or turn off the role above.','warn');
      }else v.role_profiles[role]=pool.filter(p=>p!==path);
      updateAccountsSummary();
    };
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-add-slot]')){
    btn.onclick=()=>{
      const v=accountsDraft.vendors[Number(btn.dataset.addSlot)];
      const role=btn.parentElement.querySelector('[data-backup-role]')?.value||Object.keys(v.roles).find(r=>v.roles[r]);
      const next=addSlot(v);
      if(role)v.role_profiles[role].push(next);
      renderAccountsModal();
    };
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-rm-slot]')){
    btn.onclick=()=>{
      const [vi,si]=btn.dataset.rmSlot.split(':').map(Number);
      const v=accountsDraft.vendors[vi];
      if(si>0&&si<v.profile_dirs.length){
        const removed=v.profile_dirs[si];
        if(Object.values(v.role_profiles).some(pool=>pool.length===1&&pool.includes(removed))){
          showAccBanner('Assign another profile or turn off its role before removing this slot.','warn');
          return;
        }
        v.profile_dirs.splice(si,1);
        for(const role of Object.keys(v.role_profiles)){
          v.role_profiles[role]=v.role_profiles[role].filter(p=>p!==removed);
        }
        v.slots=(v.slots||[]).filter(s=>s.path!==removed);
        renderAccountsModal();
      }
    };
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-copy-cmd]')){
    btn.onclick=()=>{
      const v=accountsDraft.vendors[Number(btn.dataset.copyCmd)];
      copyText(v.login_cmd,'Copied login command');
    };
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-import-one]')){
    btn.onclick=()=>importHomeLogin(accountsDraft.vendors[Number(btn.dataset.importOne)].adapter);
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-device-login]')){
    btn.onclick=()=>startCodexDeviceLogin(accountsDraft.vendors[Number(btn.dataset.deviceLogin)]);
  }
  updateAccountsSummary();
}
function mergeAccountStatusPreservingDraft(fresh){
  if(!accountsDraft){accountsDraft=fresh;return;}
  const byAd=Object.fromEntries(accountsDraft.vendors.map(v=>[v.adapter,v]));
  fresh.vendors=fresh.vendors.map(fv=>{
    const prev=byAd[fv.adapter];
    if(!prev)return fv;
    return {...fv,roles:{...prev.roles},role_profiles:prev.role_profiles,profile_dirs:[...prev.profile_dirs]};
  });
  fresh.copilot_adapter=accountsDraft.copilot_adapter;
  accountsDraft=fresh;
}
async function loadAccounts(preserveDraft=false){
  try{
    const r=await fetch('/api/accounts',{cache:'no-store'});
    const data=await r.json();
    if(!data.ok)throw Error(data.error||r.statusText);
    if(preserveDraft) mergeAccountStatusPreservingDraft(data);
    else accountsDraft=data;
    if(!preserveDraft){
      const warns=data.slot_validation?.warnings||[];
      // Older configurations used one profile for multiple roles. Prepare a
      // separate draft for review without touching the config or copying logins.
      let changed=false;
      for(const v of data.vendors){
        const used=new Set();
        for(const role of ['builder','judge','copilot']){
          v.role_profiles[role]=v.role_profiles[role].map(path=>{
            if(path==='~'||used.has(path)){
              changed=true;
              if(path==='~'&&!v.profile_dirs.includes(v.default_slot)){
                v.profile_dirs.push(v.default_slot);
                path=v.default_slot;
              }else path=addSlot(v);
            }
            used.add(path);
            return path;
          });
        }
        v.profile_dirs=v.profile_dirs.map(p=>p==='~'?v.default_slot:p);
        v.profile_dirs=[...new Set(v.profile_dirs)];
      }
      if(changed)warns.unshift('Shared profiles were separated in this draft. Import your home login for the main profile and sign in separately for each new slot.');
      showAccBanner(warns[0]||'',warns.length?'warn':'');
      const liveSess=(data.device_sessions||[]).slice(-1)[0];
      if(liveSess&&liveSess.status==='awaiting_auth') renderDeviceBox(liveSess);
      else renderDeviceBox(null);
    }
    renderAccountsModal();
  }catch(e){showAccBanner('Failed to load accounts: '+e.message,'warn');}
}
async function importHomeLogin(adapter=''){
  showAccBanner('Importing $HOME OAuth session(s)…');
  const res=await post('/api/accounts/connect',{action:'import_home',adapter});
  if(res){
    if(res.accounts) mergeAccountStatusPreservingDraft(res.accounts);
    renderAccountsModal();
    showAccBanner(res.message||'Imported $HOME login.','good');
  }
}
async function startCodexDeviceLogin(vendor){
  stopDevicePoll();
  const unauth=(vendor.profile_dirs||[]).find(p=>!(vendor.slots||[]).find(s=>s.path===p&&s.authenticated));
  const slot=unauth||(vendor.profile_dirs&&vendor.profile_dirs[0])||'~/.darkbox-profiles/codex-main';
  showAccBanner('Starting Codex Device Login…');
  const res=await post('/api/accounts/connect',{action:'device_login',adapter:'codex',slot_dir:slot});
  if(!res||!res.session)return;
  renderDeviceBox(res.session);
  showAccBanner('Complete sign-in in your browser using the verification link and one-time code below.','good');
  if(!res.session.logged_in){
    const sid=res.session.session_id;
    devicePollTimer=setInterval(async()=>{
      if(!$('accountsModal').open){stopDevicePoll();return;}
      try{
        const r=await fetch('/api/accounts?session_id='+encodeURIComponent(sid),{cache:'no-store'});
        const data=await r.json();
        if(data.session) renderDeviceBox(data.session);
        if(data.ok){mergeAccountStatusPreservingDraft(data);renderAccountsModal();}
        if(data.session&&(data.session.logged_in||data.session.status==='failed')){
          stopDevicePoll();
          showAccBanner(data.session.message||'Codex login updated.',data.session.logged_in?'good':'warn');
        }
      }catch(_e){}
    },2000);
  }
}
$('accountsBtn').onclick=async()=>{
  accountsDraft=null;
  $('accountsModal').showModal();
  $('accountsList').parentElement.scrollTop=0;
  await loadAccounts(false);
};
$('closeAccountsBtn').onclick=$('cancelAccountsBtn').onclick=()=>{stopDevicePoll();$('accountsModal').close();};
$('accountsModal').addEventListener('close',stopDevicePoll);
$('importHomeBtn').onclick=()=>importHomeLogin('');
$('refreshAccountsBtn').onclick=()=>loadAccounts(true);
$('copilotNoneRadio').onchange=()=>{
  if(!accountsDraft)return;
  accountsDraft.copilot_adapter='';
  accountsDraft.vendors.forEach(v=>{v.roles.copilot=false;v.role_profiles.copilot=[];});
  renderAccountsModal();
};
$('saveAccountsBtn').onclick=async()=>{
  if(!accountsDraft)return;
  $('saveAccountsBtn').disabled=true;
  const payload={
    copilot_adapter:accountsDraft.copilot_adapter||'',
    vendors:accountsDraft.vendors.map(v=>({
      adapter:v.adapter,
      builder:!!v.roles.builder,
      judge:!!v.roles.judge,
      copilot:accountsDraft.copilot_adapter===v.adapter,
      profile_dirs:v.profile_dirs,
      role_profiles:v.role_profiles,
      model:v.model,
      reasoning_effort:v.reasoning_effort,
      focus:v.focus,
    })),
  };
  const res=await post('/api/accounts/save',payload);
  $('saveAccountsBtn').disabled=false;
  if(res){
    stopDevicePoll();
    $('accountsModal').close();
    tell(res.message||'Saved Accounts & Roles to foundry.toml.');
  }
};
refresh();
setInterval(refresh,2000);
</script>
</body>
</html>
"""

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
 --bg:#0d0e11;--panel:#15171c;--sink:#0d0e11;--line:#34363a;--text:#f5f2eb;
 --muted:#c4c5c7;--accent:#ffb34d;--mint:#46dfab;--red:#ff8178;--gold:#ffc881;
 --amber:#f59e0b;--copper:#ff6b2c;--live:#10b981;--fail:#ef4444;
 --mono:ui-monospace,"SFMono-Regular",Consolas,monospace;
}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--text);font:14px/1.52 "Inter","Segoe UI",Arial,sans-serif;overflow-wrap:anywhere}
button,select,textarea,input{font:inherit;color:inherit;border:1px solid #8a8b8d;border-radius:8px;background:#242527;padding:0 13px;min-height:38px}
button,select{cursor:pointer;font-weight:600;font-size:13px}
button{display:inline-flex;align-items:center;justify-content:center;gap:7px}
button:hover,select:hover{background:#2e2f31}
button.primary{background:#ffbf65;color:#18191b;border-color:transparent}
button.primary:hover{background:#ffbf65}
button:disabled{opacity:.55;cursor:default}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
svg{vertical-align:middle;flex:none}
h1,h2,h3,p{margin:0}
h1{font-size:28px;letter-spacing:-.8px;line-height:1.2}
h2{font-size:16px;letter-spacing:-.25px;display:flex;align-items:center;gap:10px}
h2 svg{color:var(--accent)}
.sub,small{font-size:14px;color:#e1e2e4}
.wrap{max-width:1510px;margin:auto;padding:0 3.6vw}
.flex,.spread,.brand{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.spread{justify-content:space-between}
header{border-bottom:1px solid var(--line);background:#141517}
.capbar{display:none;gap:6px;flex-wrap:wrap;align-items:center;padding:8px 3.6vw;border-bottom:1px solid var(--line);background:#131416}
.capbar b{font-size:13px;font-weight:700}
header .wrap{min-height:66px}
.brand{font-size:18px;letter-spacing:-.45px;font-weight:700;gap:11px}
#backendPill{color:var(--muted);font-weight:500;letter-spacing:0;font-size:13px;padding-left:13px;border-left:1px solid #4d4e50}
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
.compose{margin:18px 20px 0;background:var(--sink);border:1px solid #8a8b8d;border-radius:10px;padding:12px}
textarea,input{background:var(--sink);display:block;width:100%}
textarea{resize:vertical;min-height:62px;padding:8px}
textarea::placeholder,input::placeholder{color:#9d9ea0}
#humanInput{border:none;padding:1px 3px;min-height:55px;margin-bottom:8px}
#extraRounds{background:var(--sink);font-weight:500;color:#d7d8da;padding:0 6px}
#boardPane{padding-top:10px;padding-bottom:14px;overflow:visible}
.msg:last-child{margin-bottom:8px}
.board-foot{padding:0 20px 16px}
#historyBtn{display:flex;width:100%;min-height:38px;border:1px solid #8a8b8d;border-radius:8px;color:#d5d6d8;background:#1f2022;font-size:13px;font-weight:600}
#historyBtn:hover{background:#2a2b2d;border-color:#ffbf65}
#historyBtn[hidden]{display:none}
.round-title{display:flex;gap:10px;align-items:center;color:var(--muted);font-size:13px;font-weight:600;margin:15px 0}
.round-title:after{content:"";background:var(--line);height:1px;flex:1}
.msg{display:flex;gap:13px;margin:15px 0 20px}
.avatar{width:32px;height:32px;flex:none;display:grid;place-items:center;border-radius:10px;font-weight:700;color:#ffbf65;background:#333436}
.avatar.c1{background:#46302a;color:#ffb585}
.avatar.c2{background:#323335;color:#ffbf65}
.avatar.c3{background:#183c36;color:var(--mint)}
.msg p{white-space:pre-wrap;color:#d6d7d9;margin-top:3px;line-height:1.56}
code{font: .92em var(--mono);color:#ffbf65;background:#27282a;padding:1px 4px;border-radius:4px}
.gate{color:var(--mint)}
.judge b{display:block}
.judge{display:grid;grid-template-columns:1fr auto;gap:4px 12px;align-items:center;padding-top:11px;margin-top:11px;border-top:1px solid var(--line)}
.judge .sub{margin-left:8px;font-size:14px;color:#e8e9eb}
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
.chip{border-radius:6px;border:1px solid #393a3c;background:var(--sink);font:13px/1.5 var(--mono);padding:4px 8px;color:#d8d9db;max-width:100%;min-height:0}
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
#accountsBtn{min-height:32px;border-color:#727375;background:#222325;color:#eaebed}
#accountsBtn:hover{background:#2f3032;border-color:var(--accent)}
#accountsModal{width:min(980px,96vw);padding:0;overflow:hidden}
#accountsModal .acc-wrap{display:flex;flex-direction:column;max-height:min(88vh,90dvh);overflow:hidden}
#accountsModal .acc-head,#accountsModal .acc-foot{flex:none;padding:16px 20px;border-bottom:1px solid var(--line);background:#151618}
#accountsModal .acc-foot{border-bottom:none;border-top:1px solid var(--line);position:relative;z-index:3}
#accountsModal .acc-body{flex:1 1 auto;min-height:0;padding:16px 20px;overflow:auto;display:grid;gap:14px}
#accountsModal label{display:inline-flex;align-items:center;gap:7px;margin:0;cursor:pointer;font-size:13px;color:var(--text)}
#accountsModal input[type="checkbox"],#accountsModal input[type="radio"]{appearance:none;-webkit-appearance:none;width:18px;height:18px;min-height:18px;padding:0;display:inline-block;cursor:pointer;flex:none;border:2px solid #edeef0;background:#141517;border-radius:4px}
#accountsModal input[type="radio"]{border-radius:50%}
#accountsModal input[type="checkbox"]:checked{background:#d6d7d9;border-color:#fff;box-shadow:inset 0 0 0 3px #222325}
#accountsModal input[type="radio"]:checked{border-color:#fff;background:radial-gradient(circle at center,#222325 0 4px,#d6d7d9 5px)}
#accountsModal input:disabled{border-color:#cecfd1;background:#303133;opacity:1}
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
.acc-banner{padding:10px 14px;border-radius:8px;border:1px solid #505153;background:#202123;font-size:13px;color:#e8e9eb}
.acc-banner.warn{border-color:#7d6237;background:#261f14;color:var(--gold)}
.acc-banner.good{border-color:#2b6b58;background:#132622;color:var(--mint)}
.acc-card{background:var(--sink);border:1px solid var(--line);border-radius:12px;padding:14px 16px;display:grid;gap:11px}
.acc-top{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.acc-name{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.acc-badge{display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:700;border:1px solid #404143;background:#1f2022;color:var(--muted)}
.acc-badge.ok{border-color:#2a725a;background:#132c24;color:var(--mint)}
.acc-badge.off{border-color:#695434;background:#261f14;color:var(--gold)}
.acc-roles{display:flex;align-items:center;gap:16px;flex-wrap:wrap;padding:9px 12px;background:#18191b;border-radius:8px;border:1px solid #2b2c2e}
.acc-roles label.disabled{opacity:1;color:#dbdcde;cursor:not-allowed}
.role-item{display:inline-flex;align-items:center;gap:6px}
.peer-step{display:inline-flex;align-items:center;gap:2px;padding:1px 4px;border-radius:6px;border:1px solid #494b4f;background:#111215;font:700 12px var(--mono);color:var(--accent)}
.peer-step button{min-height:22px;min-width:22px;padding:0 5px;border:none;border-radius:4px;background:#23252a;color:#f3f4f6;font:700 13px/1 var(--mono);cursor:pointer}
.peer-step button:hover:not(:disabled){background:#3a3224;color:var(--accent);transform:none;box-shadow:none}
.peer-step button:disabled{opacity:.42;background:transparent;color:#78797e;cursor:default}
.peer-step strong{min-width:22px;text-align:center;font-weight:700;color:#ffc06a}
.acc-warn{font-size:12px;color:var(--gold)}
.acc-slots{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.slot-pill{display:inline-flex;align-items:center;gap:6px;border-radius:6px;border:1px solid #393a3c;background:#1b1c1e;font:12px/1.4 var(--mono);padding:5px 9px;color:#d8d9db;max-width:100%;min-width:0}
.slot-row{display:flex;align-items:center;gap:10px;flex-wrap:nowrap;width:100%;min-width:0}
.slot-row .slot-pill{flex:1 1 0;min-width:0}
.slot-actions{display:inline-flex;align-items:center;gap:10px;flex:none;white-space:nowrap}
.slot-actions .slot-login{min-width:92px;text-align:center}
.slot-pill button{min-height:0;padding:0 5px;border:none;background:transparent;color:var(--muted);font-size:14px;flex:none}
.slot-pill button:hover{color:var(--red);background:transparent}
.acc-actions{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.acc-cmd{display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:15px;color:#edeef0}
.acc-mini{min-height:30px;padding:0 10px;font-size:12px}
.slot-login{min-height:26px;padding:0 9px;font-size:12px}
.device-box{padding:12px 14px;border-radius:10px;border:1px solid #606163;background:#1b1c1e;display:grid;gap:8px}
.device-box a{color:var(--mint);font-weight:700;word-break:break-all}
.device-code{display:inline-flex;align-items:center;gap:10px;flex-wrap:wrap}
.device-code strong{font:700 20px/1.2 var(--mono);letter-spacing:2px;padding:6px 12px;border-radius:8px;background:#101113;border:1px solid #595a5c;color:#fff}
@media(max-width:460px){
 #accountsModal .acc-wrap{max-height:90dvh}
 #accountsModal .acc-head,#accountsModal .acc-foot,#accountsModal .acc-body{padding:8px 10px;gap:6px}
 #accountsSubtitle,.acc-roles .long-role,.long-role,#accountsModal .acc-bar p{display:none}
 #accountsModal .acc-foot .spread{display:grid;grid-template-columns:auto 1fr}
 #accountsModal .acc-foot .spread>div:first-child{display:contents}
 #accountsModal .acc-foot .spread>div:last-child{justify-self:end}
 #accountsSummary{grid-column:1/-1;grid-row:1;font-size:13px;color:#f8f9fb}
 #accountsModal .acc-bar{padding:8px}
 #accountsModal .acc-bar button{font-size:12px;min-height:34px;padding:0 8px}
 #accountsModal .acc-body{scrollbar-gutter:stable;min-height:0}
 #accountsModal .acc-wrap{overflow:hidden}
 #accountsList{display:grid;gap:28px;min-width:0}
 #accountsList .acc-top::after{content:attr(data-position);color:#e1e2e4;font-size:13px;font-weight:650}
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
 .acc-roles,.slot-row{gap:6px 10px;flex-wrap:wrap}
 .acc-roles{padding:5px 8px}
 .slot-row .slot-pill{flex:1 1 100%;width:100%}
 .slot-actions{flex-wrap:wrap;width:100%;gap:6px 10px}
}
@media(max-width:375px){
 #accountsModal .acc-foot .spread{grid-template-columns:1fr}
 #accountsModal .acc-foot .spread>div:last-child{justify-self:stretch;justify-content:space-between}
}
pre{white-space:pre-wrap;background:var(--sink);padding:14px;border-radius:6px;max-height:65vh;overflow:auto}
#notice{position:fixed;top:14px;right:16px;z-index:40;max-width:min(420px,92vw);pointer-events:none;background:#353638;color:white;border:1px solid #505153;border-radius:10px;padding:10px 16px;box-shadow:0 5px 22px #0006}
#notice:empty{display:none}
@media(max-width:1020px){
 .wrap{padding:0 2vw}.grid{gap:14px;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr)}
 .judge .sub{display:block;margin:0}
 .compose{margin:14px 14px 0}.head,.pad{padding:14px}
}
@media(max-width:820px){
 .wrap{padding:0 14px}.capbar{display:flex;padding:8px 14px}.grid{grid-template-columns:100%}
 header .wrap{min-height:58px;padding-top:8px;padding-bottom:8px}.brand{font-size:16px;gap:10px}
 button:not(.primary),select,textarea,input,.compose{border-color:#d0d1d3}
 #statusPill.status:not(.warn):not(.bad){color:#22C55E}
 .project{padding:2px 0 4px;display:block}.project .flex{margin-top:4px;display:grid;grid-template-columns:auto 1fr auto;gap:6px}
 #runSelect{max-width:100%;width:100%;text-overflow:ellipsis}
 h1{font-size:22px}.summary{gap:14px}
 .head{min-height:40px;padding:6px 12px}
 .stack{display:contents}
 #boardPane{padding-top:6px;padding-bottom:10px;overflow:visible;max-height:none}
 .board-foot{padding:0 12px 12px}
 #historyBtn{font-size:14px;min-height:40px;color:#d5d6d8;background:#1f2022}
 .capbar .chip{font-family:inherit;font-size:15px;padding:4px 8px}
 .sub,small,.round-title,.tool p,.judge .sub,#fileCount,#toolStat,#arsenalStat,#backendPill{font-size:15px;color:#f8f9fb;font-weight:600}
 #workspace{order:2}
 #quick{display:flex;gap:8px;margin-bottom:4px}
 #quick a{flex:1;color:#f8f9fb;text-decoration:none;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:15px}
 #quick b{float:right}
 button,select{font-size:15px;min-height:40px;padding:0 10px}
 textarea,input{font-size:16px}#humanInput{min-height:40px}
 .compose{padding:6px;margin:6px 10px 0}.compose .flex{gap:5px}
 #pauseBtn,#accountsBtn{margin:0;min-height:36px}
 #backendPill{border:none;padding:0;font-size:15px;color:#f8f9fb}
 .status{font-size:15px}
 .msg{gap:10px;margin:6px 0 10px}
 .msg:last-child{margin-bottom:16px}
 .round-title{margin:6px 0;font-size:15px;color:#f8f9fb}.msg p{font-size:16px;line-height:1.5;color:#f6f7f9}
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
 #backendPill{font-size:15px;color:#f8f9fb}
}

#preview{color:var(--mint);text-decoration:none;font-weight:650;border:1px solid #428875;padding:6px 12px;border-radius:7px}
#preview:after{content:" ↗"}
#pipeline,.brief,#agents{display:grid;gap:10px;margin-bottom:14px}
#pipeline{grid-template-columns:repeat(4,1fr)}
#pipeline div{background:#222325;padding:10px 14px;border-radius:6px;border-top:3px solid #595a5c;font-weight:600}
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
/* Cast surfaces and instrument markings */
body{font-family:"Aptos","Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums;background-image:linear-gradient(#ffffff03 1px,transparent 1px),linear-gradient(90deg,#ffffff03 1px,transparent 1px);background-size:28px 28px}
header{background:#111215;border-bottom:1px solid #3c3c3d}
header .wrap{min-height:70px}
.brand{font-size:19px}
button,select,input,textarea,#preview,#accountsBtn,#historyBtn{border-radius:6px;border-color:#707177}
button,select,#accountsBtn{background:#1c1f26;box-shadow:inset 0 1px #ffffff0c}
button,#preview,section,.status{transition:background .18s,border-color .18s,transform .18s,box-shadow .18s,color .18s}
button:hover:not(:disabled),#preview:hover{transform:translateY(-1px);border-color:var(--accent);background:#303035;box-shadow:0 4px 12px #0004}
button:active:not(:disabled){transform:translateY(1px)}
button.primary,button.primary:hover:not(:disabled){color:#191006;background:linear-gradient(#ffba51,#f59e0b);border-color:#ffc16b;box-shadow:inset 0 1px #ffe7a5}
button.primary:hover:not(:disabled){background:#ffc167}
button:disabled,select:disabled{opacity:1;color:#afb0b5;background:#18191d}
textarea::placeholder,input::placeholder{color:#acadb1}
#mcpBtn,#newBtn{border-color:#ae7430;background:#2a2015;color:#ffc06a}
#lang{display:flex;border-radius:6px;border:1px solid #66686b;padding:2px;background:var(--sink)}
#lang button{font:700 12px var(--mono);padding:0 8px;min-height:27px;border:0;border-radius:4px;background:none;color:var(--muted)}
#lang button[aria-pressed=true],button[aria-pressed=true],button[aria-pressed=true]:hover:not(:disabled){background:var(--amber);color:#15100a}
.project{position:relative;isolation:isolate;padding:22px 0}
#forge{position:absolute;left:24%;height:100%;width:42%;z-index:-1;mask-image:linear-gradient(90deg,transparent,#000 23%,#000 76%,transparent);pointer-events:none}
.kicker{display:flex;align-items:center;gap:9px;font:700 11px var(--mono);letter-spacing:1.8px;color:var(--accent);text-transform:uppercase;margin-bottom:5px}
.hatch{width:27px;height:10px;background:repeating-linear-gradient(118deg,var(--amber) 0 3px,transparent 3px 6px)}
h1{font-size:34px;letter-spacing:-1.2px;text-shadow:0 2px 6px #000}
h2{font-size:17px;letter-spacing:-.35px}
section,dialog{border-radius:10px;box-shadow:inset 0 1px #ffffff08,0 6px 15px #0002}
section:hover{border-color:#55565b}
.head{background:linear-gradient(100deg,#1c1f26,transparent);border-radius:10px 10px 0 0}
#pipeline{gap:0;border:1px solid #47484a;border-radius:8px;background:#181a1e;margin-bottom:10px}
#pipeline div{display:flex;gap:12px;align-items:center;position:relative;border:0;background:transparent;padding:13px 24px}
#pipeline span{font:700 13px var(--mono);color:var(--accent);border:1px solid #8a5d2c;background:#302317;border-radius:5px;padding:4px 6px}
#pipeline div:not(:last-child):after{content:"";position:absolute;right:0;width:15px;height:15px;transform:rotate(45deg);border:solid #737477;border-width:1px 1px 0 0}
#pipeline div.active{background:linear-gradient(105deg,#452c16,#221c15);color:#ffcb85}
#pipeline div.active span{background:var(--amber);color:#15110b}
#pipeline div.active:before{content:"";position:absolute;bottom:0;left:0;width:100%;height:3px;background:linear-gradient(90deg,var(--copper),#ffe099,var(--amber),var(--copper));background-size:220%;animation:flow 1.6s linear infinite}
#pipeline .done span{color:var(--mint);background:#122f26;border-color:#287d61}
#agents{margin-bottom:18px;gap:8px}
#agents div{border-radius:6px;background:#131417;padding:10px 12px}
#agents b{color:var(--text)}
#agents em{font:12px var(--mono);color:#b8b9bd;float:right}
#agents small{color:#c1c1c3;font:12px/1.45 var(--mono)}
.running #statusPill:before{animation:live 1.5s infinite}
#pilot{border-top:2px solid var(--copper)}
.reports{color:var(--muted);font-size:13px}
#reports{min-height:28px;padding:0 3px;margin-left:4px;font:12px var(--mono)}
#unbound p,#guidance,#mcpModal p{margin:10px 0;color:#d6d6d8}
#unbound button{min-height:32px}
#unbound small{display:block;font-size:12px;margin-top:7px;color:#bfbfc2}
#answer:empty{display:none}
#actions{padding:12px 16px;margin-bottom:14px;border:1px solid #945931;border-left:4px solid var(--copper);border-radius:6px;background:#281d14;display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
#actions b{color:#ffc06a}
#actionList{white-space:pre-line}
#galleryBox img{border:1px solid #46484d;width:220px}
#galleryBox a{font:13px var(--mono);color:var(--accent);max-width:100%}
#councilPill{font:700 13px var(--mono);letter-spacing:1px}
#councilPill.good{background:#12352b;border:1px solid #25684e}
#councilPill.bad{box-shadow:inset 0 -2px var(--fail)}
.points,.round-title,.score strong{font-family:var(--mono)}
.score svg{filter:drop-shadow(0 0 6px #10b9811c)}
.judge .sub{display:block;margin:2px 0 0;color:#c5c6c9}
dialog{border-color:#545559;box-shadow:0 25px 80px #000b}
dialog::backdrop{background:#060606bd;backdrop-filter:blur(5px)}
#mcpModal,#toolModal{width:min(560px,94vw)}
#mcpToken{flex:1 1 140px}
#toolForm label{margin:10px 0 6px}
#toolForm input,#toolForm textarea{margin-top:4px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:10px}
summary{cursor:pointer;color:var(--accent)}
.tool{flex-wrap:wrap}
.tool>div{flex:1 1 150px}
.tool .status{margin-left:auto}
@keyframes flow{to{background-position:220% 0}}
@keyframes live{0%,100%{box-shadow:0 0 0 0 #10b98180}70%{box-shadow:0 0 0 7px #10b98100}}
@keyframes enter{from{opacity:0;transform:translateY(6px)}}
@keyframes flash{from{background-color:#f59e0b24}}
section,dialog[open],.status{animation:enter .26s ease-out backwards}
#shots{animation-delay:45ms}
#review,.grid .stack:first-child section{animation-delay:85ms}
.changed{animation:flash .55s ease-out}
@media(max-width:1100px){#forge{width:32%;left:20%}header .wrap{padding-block:10px}}
@media(max-width:820px){
 #forge{left:auto;right:0;top:0;width:48%;height:66px}
 .project{padding:12px 0}
 h1{font-size:26px}
 .project .flex{margin-top:10px}
 #pipeline div{padding:8px 10px;gap:8px}
 #pipeline div:nth-child(2):after{display:none}
 #pipeline span{font-size:12px;padding:2px 4px}
 #galleryBox img{width:100%}
 #quick{margin-bottom:8px}
 #quick a{font-size:14px}
 #unbound small{font-size:13px}
 #pilot button,#actions button{font-size:13px;padding:0 8px}
 #agents div{padding:8px}
 .controls{gap:6px}
}
@media(max-width:460px){
 header .wrap{display:flex;gap:7px}
 header .brand{font-size:16px;flex:1 1 100%;gap:6px}
 #backendPill{font-size:12px}
 #accountPill{margin-left:auto}
 header .controls{display:flex;flex:1 1 100%}
 header .controls>*{order:1}
 header #lang,header #accountsBtn,header #mcpBtn{order:0}
 header #mcpBtn i,#backendPill{display:none}
 header #mcpBtn,header #accountsBtn,#pauseBtn,#preview{padding:0 7px;min-height:34px;font-size:13px}
 #preview{line-height:32px}
 #lang button{padding:0 6px}
 #statusPill{font-size:13px}
 #accountsModal .acc-foot .spread{grid-template-columns:1fr}
 #accountsModal .acc-foot .spread>div:last-child{justify-self:stretch;justify-content:space-between}
 #accountsModal .acc-foot button{white-space:normal}
 #accountsModal .acc-foot .spread>div:first-child{display:flex;flex-wrap:wrap}
 #accountsModal label{white-space:normal}
 #accountsSummary{font-size:12px}
 .compose button{font-size:14px}
 .reports{font-size:12px}
 #unbound .flex{gap:5px}
}
@media(prefers-reduced-motion:reduce){
 *,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important}
}
@media(min-width:821px){
 #galleryBox a{flex-wrap:wrap}
 #galleryBox img{width:310px;max-width:100%}
}
#pipeline div:not(:last-child):after{right:4px}
#pipeline div:last-child:after{display:none}
#agents small{font-size:12px}
#pilotLabel{font-size:12px}
#unbound small{font-weight:400}
@media(max-width:460px){
 #pilotLabel{margin:3px 0 0}
 header .wrap{padding-block:5px}
 .project{padding:8px 0}
 .project .flex{margin-top:6px}
 #humanInput{height:42px;margin-bottom:5px}
 #pilot{margin-bottom:8px}
 #unbound p{margin:6px 0}
 #unbound small{font-size:12px}
 #pilot form{margin-top:7px}
 .project .flex{grid-template-columns:1fr 1fr}
}
/* Account instruments & v0.4.3 alive multi-color control deck */
#agents{grid-template-columns:repeat(auto-fit,minmax(min(100%,172px),1fr));gap:9px;margin-bottom:14px}
#agents .role-card{display:flex;flex-direction:column;--role:#f59e0b;--role-tint:rgba(245,158,11,.14);--role-pill-bg:#2a1d0b;--role-pill-bd:#925810;--role-pill-fg:#fcd34d;position:relative;overflow:hidden;min-width:0;padding:10px 10px 9px;background:linear-gradient(160deg,#161820,#101218);border:1px solid #2d313d;border-radius:10px;box-shadow:inset 0 2px color-mix(in srgb,var(--role) 35%,transparent);transition:border-color .22s,box-shadow .22s,background .22s,opacity .22s}
#agents .judge-card{--role:#34d399;--role-tint:rgba(16,185,129,.15);--role-pill-bg:#0a2a21;--role-pill-bd:#15785a;--role-pill-fg:#6ee7b7}
#agents .advisor-card{--role:#fbbf24;--role-tint:rgba(129,140,248,.18);--role-pill-bg:#1e2144;--role-pill-bd:#6366f1;--role-pill-fg:#fde68a;background:linear-gradient(160deg,#181b30,#11131b);border-color:#3a3f66;box-shadow:inset 0 2px rgba(251,191,36,.42)}
#agents .role-card.idle{background:#0f1116;border-color:#262a34;box-shadow:inset 0 2px color-mix(in srgb,var(--role) 22%,transparent);opacity:.88}
#agents .role-card.advisor-card.idle{background:linear-gradient(160deg,#131625,#0e1017);border-color:#2f3454}
#agents .role-top{border:0;background:none;padding:0;display:flex;align-items:center;justify-content:space-between;gap:5px}
#agents .role-card b{color:var(--role);display:block;font-size:13px;letter-spacing:-.15px;overflow-wrap:anywhere}
#agents .advisor-card .role-tag{display:none}
.role-tag{font:700 9.5px/1 var(--mono);letter-spacing:.4px;text-transform:uppercase;padding:2.5px 5px;border-radius:4px;border:1px solid var(--role-pill-bd);background:var(--role-pill-bg);color:var(--role-pill-fg);flex:none}
#agents .role-card small{display:block;color:#bfc6d4;min-width:0;max-width:100%;overflow:hidden}
#agents .vendor-row{display:flex;align-items:center;gap:5px;margin:4px 0 3px;min-width:0}
#agents .vendor-pill{font:700 9.5px/1 var(--mono);letter-spacing:.35px;text-transform:uppercase;padding:2.5px 5px;border-radius:4px;border:1px solid #3f4656;background:#1a1e28;color:#dbe4f3;flex:none}
#agents .vendor-pill.v-agy{border-color:#0284c7;background:#0d2538;color:#7dd3fc}
#agents .vendor-pill.v-codex{border-color:#059669;background:#0c2c22;color:#6ee7b7}
#agents .vendor-pill.v-grok{border-color:#7c3aed;background:#22193d;color:#ddd6fe}
#agents .vendor-pill.v-claude{border-color:#ea580c;background:#341d0c;color:#fdba74}
#agents .vendor-pill.v-opencode{border-color:#0891b2;background:#0e2b33;color:#67e8f9}
#agents .model-chip{font:600 10.5px/1.25 var(--mono);color:#9fb0c9;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
#agents .identity,.slot-pill .identity{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0;max-width:100%}
#agents .identity{display:block;font:11.5px/1.45 Arial,sans-serif;white-space:normal;overflow-wrap:anywhere;color:#bfc6d4}
#agents .identity .slot-sep{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
#agents .identity .slot-email{display:block;font:11px/1.35 var(--mono);color:#dce4f2;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:1px}
.slot-pill .identity{flex:1 1 0;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.slot-pill .slot-email{display:inline;color:#f1f5f9}
.slot-pill button{flex:none}
@media(max-width:680px){
 .slot-row{flex-wrap:wrap;gap:6px 10px}
 .slot-row .slot-pill{flex:1 1 100%;width:100%}
 .slot-pill .identity{white-space:normal;overflow-wrap:anywhere}
 .slot-actions{flex-wrap:wrap;width:100%;gap:6px 10px}
}
#agents .role-state{display:flex;align-items:center;gap:6px;margin:auto 0 8px;padding-top:6px;font:700 10.5px/16px var(--mono);letter-spacing:.35px;color:#9aa3b4}
.role-state .state-pill{padding:1px 5px;border-radius:4px;border:1px solid #2e3444;background:#161922;white-space:nowrap}
.role-state time{margin-left:auto;font-size:12px;font-variant-numeric:tabular-nums;color:#cbd5e1}
.role-state i{width:7px;height:7px;border-radius:50%;background:currentColor;flex:none}
#agents .role-card.working{background:linear-gradient(160deg,color-mix(in srgb,var(--role) 14%,#171a22),#11131a);border-color:var(--role);box-shadow:0 0 0 1px color-mix(in srgb,var(--role) 55%,transparent),0 6px 20px color-mix(in srgb,var(--role) 22%,transparent);opacity:1}
#agents .role-card.advisor-card.working{background:linear-gradient(160deg,#232448,#131522);border-color:#fbbf24;box-shadow:0 0 0 1px rgba(129,140,248,.65),0 6px 22px rgba(129,140,248,.28)}
#agents .working .role-state{color:var(--role)}
#agents .working .role-state .state-pill{border-color:color-mix(in srgb,var(--role) 65%,transparent);background:color-mix(in srgb,var(--role) 18%,#0f1218);color:#fff}
#agents .working .role-state time{color:var(--role)}
.role-card.working:before{content:"";position:absolute;top:0;left:0;width:100%;height:3px;background:linear-gradient(90deg,transparent 30%,var(--role) 47%,#fff8e1 51%,transparent 70%) 0 0/300% 100%;animation:scanSweep 2.1s linear infinite}
.working .role-state i{animation:pulseRing 1.55s ease-out infinite}
#agents .role-card.cooldown{background:linear-gradient(160deg,#2e1318,#160c0f);border-color:#ef4444;box-shadow:0 0 0 1px rgba(239,68,68,.45),0 6px 20px rgba(239,68,68,.26);opacity:1}
.role-card.cooldown:before{content:"";position:absolute;top:0;left:0;width:100%;height:3px;background:linear-gradient(90deg,transparent 25%,#ef4444 46%,#f59e0b 54%,transparent 75%) 0 0/300% 100%;animation:scanSweep 2.6s linear infinite}
#agents .cooldown .role-state{color:#fca5a5;animation:heat 1.5s ease-in-out infinite}
#agents .cooldown .role-state .state-pill{border-color:#ef4444;background:#4a131a;color:#fecaca}
#agents .cooldown .role-state time{color:#fecaca}
.gauges{display:grid;grid-template-columns:1fr 1fr;gap:5px;border-top:1px solid rgba(148,163,184,.16);padding-top:7px}
.gauge{display:grid;justify-items:center;gap:2px;padding:3px 2px 2px;border-radius:6px;background:rgba(9,11,16,.48);font:600 10.5px/1.2 var(--mono);color:#b8c2d4}
.gauge svg{width:42px;height:42px}
.gauge.na circle:first-child{stroke:#4e5870;stroke-dasharray:3 3}
.gauge time{color:#e2e8f0;font-variant-numeric:tabular-nums}
.gauge.na time{color:#b8c2d4}
.gauge.full{color:#34d399}.gauge.low{color:#fbbf24}.gauge.critical{color:#f87171}.gauge.critical svg{animation:heat 1.4s ease-in-out infinite}
@keyframes pulseRing{from{box-shadow:0 0 0 0 currentColor}to{box-shadow:0 0 0 8px transparent}}
@keyframes scanSweep{from{background-position:100% 0}to{background-position:0 0}}
@keyframes heat{50%{filter:drop-shadow(0 0 5px #ef4444)}}
.project-title-row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
#simulateLive{font-size:12px;min-height:30px;padding:0 11px;gap:6px;border-radius:999px;font-weight:700}
#simulateLive:before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor;flex:none}
#simulateLive[aria-pressed=false]{color:#6ee7b7;border-color:#10b981;background:linear-gradient(180deg,#10372b,#0a241c);box-shadow:inset 0 1px rgba(167,243,208,.2),0 0 12px rgba(16,185,129,.18)}
#simulateLive[aria-pressed=true],#simulateLive[aria-pressed=true]:hover:not(:disabled){color:#140c03;border-color:#fde68a;background:linear-gradient(180deg,#fbbf24,#f59e0b);box-shadow:0 0 16px rgba(245,158,11,.42)}
#simulateLive[aria-pressed=true]:before{background:#140c03;animation:pulseRing 1.4s ease-out infinite}
#newBtn,button.primary{background:linear-gradient(180deg,#fbbf24 0%,#f59e0b 52%,#ea580c 100%);color:#130b03;font-weight:700;border-color:#fcd34d;box-shadow:inset 0 1px #fef3c785,0 3px 14px rgba(245,158,11,.30)}
#preview,#pauseBtn.is-paused{color:#6ee7b7;background:linear-gradient(180deg,#123e30,#0c2820);border-color:#10b981;box-shadow:inset 0 1px rgba(167,243,208,.2),0 0 14px rgba(16,185,129,.20)}
#mcpBtn,[data-open="mcpBtn"],#probeBtn{color:#7dd3fc;background:linear-gradient(180deg,#13364b,#0d2434);border-color:#38bdf8;box-shadow:inset 0 1px rgba(186,230,253,.2),0 0 12px rgba(56,189,248,.16)}
#switchBtn{color:#bae6fd;background:linear-gradient(180deg,#172d44,#0f1f30);border-color:#38bdf8;box-shadow:inset 0 1px rgba(186,230,253,.16),0 0 10px rgba(56,189,248,.14)}
#accountsBtn,[data-open="accountsBtn"]{color:#fde68a;background:linear-gradient(180deg,#443217,#2c1f0c);border-color:#fbbf24;box-shadow:inset 0 1px rgba(254,240,138,.2),0 0 12px rgba(251,191,36,.16)}
[data-open="attachBtn"]{color:#fcd34d;background:linear-gradient(180deg,#3d260b,#261807);border-color:#f59e0b}
#pauseBtn,#stopSwitch{color:#fca5a5;background:linear-gradient(180deg,#4a1e24,#2e1217);border-color:#ef4444;box-shadow:inset 0 1px rgba(254,202,202,.16),0 0 12px rgba(239,68,68,.18)}
[data-remove]:hover:not(:disabled){border-color:#ef4444;color:#fca5a5;background:#341319}
:is(#newBtn,#preview,#mcpBtn,[data-open="mcpBtn"],#switchBtn,#probeBtn,#accountsBtn,[data-open="accountsBtn"],[data-open="attachBtn"],#pauseBtn,#stopSwitch,#spawnSeparate,#simulateLive,button.primary):hover:not(:disabled){filter:brightness(1.13);transform:translateY(-1px)}
:is(#newBtn,#preview,#mcpBtn,[data-open="mcpBtn"],#switchBtn,#probeBtn,#accountsBtn,[data-open="accountsBtn"],[data-open="attachBtn"],#pauseBtn,#stopSwitch,#spawnSeparate,#simulateLive,button.primary):active:not(:disabled){filter:brightness(.97);transform:translateY(1px)}
#separateBoxes{display:flex;flex-wrap:wrap;gap:7px;margin-top:7px}
#separateBoxes:empty{display:none}
.sep-box-pill{display:inline-flex;align-items:center;gap:6px;padding:3px 6px 3px 10px;border-radius:999px;border:1px solid #10b981;background:linear-gradient(180deg,#0f3b2d,#09241c);box-shadow:0 0 12px rgba(16,185,129,.22)}
.sep-box-pill a{color:#6ee7b7;text-decoration:none;font-weight:700;font-size:12px;display:inline-flex;align-items:center;gap:5px}
.sep-box-pill a:hover{color:#a7f3d0}
.sep-box-pill small{font:600 11px var(--mono);color:#a7f3d0}
.sep-box-pill button{min-height:0;padding:1px 6px;border-radius:999px;border:1px solid transparent;background:transparent;color:#a7f3d0;font-size:13px;line-height:1}
.sep-box-pill button:hover{color:#fca5a5;border-color:#ef4444;background:#351318}
@media(max-width:820px){
 #agents{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}
 #agents .advisor-card:last-child:nth-child(odd){grid-column:1/-1}
}
@media(min-width:1300px){
 #agents{grid-template-columns:repeat(7,minmax(0,1fr))}
 .project{padding-block:11px}
}
#switchModal{width:min(480px,94vw);padding:22px}
#switchModal p{margin:10px 0;color:#d5d6da}
#switchModal strong{display:block;color:#ffd289;overflow-wrap:anywhere}
#switchRunning{padding:9px 12px;border-radius:8px;border:1px solid #ef4444;border-left:4px solid #ef4444;background:#2e1217;color:#fecaca;font-weight:600}
#switchModal button,#separateLink{display:block;width:100%;margin-top:10px;white-space:normal;padding:9px 12px}
#separateLink,#spawnSeparate{color:#6ee7b7;font-weight:700;background:linear-gradient(180deg,#113e30,#0a271f);border:1px solid #10b981;text-align:center;border-radius:7px;text-decoration:none}
#switchError{color:#ffb7b7}
#savedLabel{display:inline-flex;align-items:center;gap:8px;padding:3px 4px 3px 10px;border-radius:8px;border:1px solid #354963;background:#121824;font:700 11.5px var(--mono);letter-spacing:.35px;color:#7dd3fc;min-width:0}
#runSelect{min-width:0;min-height:30px;max-width:236px;border-color:#3f5675;background:#0c111a;color:#f1f5f9}
@media(max-width:820px){
 #savedLabel{grid-column:1/-1;grid-row:1;width:100%;justify-content:space-between}
 #runSelect{flex:1;max-width:none}
 .project .flex{grid-template-columns:1fr 1fr}
 .project-title-row{justify-content:space-between;gap:8px}
}
@media(max-width:460px){
 #simulateLive{min-height:28px;padding:0 9px;font-size:11.5px}
 .gauge svg{width:38px;height:38px}
}
</style>
</head>
<body>
<header><div class="wrap spread">
 <div class="brand">
 <svg width="34" height="34" viewBox="0 0 36 36" aria-hidden="true"><path fill="#ff6b2c" d="M2 5h32l-5 7H7zM8 15h20l-5 7h-2v9h-6v-9h-2z"/><path fill="#ffc152" d="M2 5h32l-2 3H4zM8 15h20l-2 3H10z"/></svg>
 DarkBox Foundry <span id="backendPill"></span><span id="accountPill" title=""></span></div>
 <div class="flex controls"><div id="lang"><button id="en" lang="en" aria-pressed="true">EN</button><button lang="vi" id="vi" aria-pressed="false">VI</button></div>
 <button id="mcpBtn"><i data-icon="plug"></i>Connect AI (MCP)</button><a id="preview" hidden target="_blank" rel="noopener noreferrer">Open Live App</a><button id="accountsBtn" type="button">Accounts &amp; Roles</button><span class="status" id="statusPill">Connecting</span><button id="pauseBtn">Pause</button></div>
</div></header>
<div class="capbar" id="capStrip" aria-label="Capabilities and tools"><b>Capabilities</b></div>
<main class="wrap">
 <div class="project spread">
  <div><div class="kicker"><span class="hatch"></span> Active project</div><div class="project-title-row"><h1 id="foundryName">Workspace</h1><button id="simulateLive" hidden aria-pressed="false">Simulate Live</button></div><div id="separateBoxes" aria-live="polite"></div></div>
  <svg id="forge" viewBox="0 0 560 110" aria-hidden="true" fill="none" stroke="#ff903c"></svg>
  <div class="flex">
   <label id="savedLabel">Saved Projects <select id="runSelect" aria-label="Saved Projects"></select></label>
   <button id="newBtn">+ New Project</button>
  </div>
 </div>
 <nav id="quick" aria-label="Project overview">
  <a href="#review">Final Score <b id="quickScore"></b></a>
  <a href="#capabilities">Tools <b id="quickTools"></b></a>
 </nav>
 <div id="pipeline" aria-label="Live pipeline"></div>
 <div id="agents"></div>
 <aside id="actions" hidden role="status"><div><b>Action Needed</b><div id="actionList"></div></div>
  <div class="flex"><button data-open="accountsBtn">Accounts &amp; Roles</button><button data-open="attachBtn">+ Attach Tool</button><button data-open="mcpBtn">Connect MCP</button></div></aside>
 <div class="brief">
  <section id="pilot">
   <div class="spread"><h2><i data-icon="team"></i>Command Advisor</h2><label class="reports">AI reports <select id="reports"><option value="en">EN</option><option value="vi">VI</option></select></label></div>
   <p id="pilotLabel"></p>
   <div id="unbound" hidden><p>No advisor account is bound yet. Assign a CLI or AGY slot for web chat, or connect your own AI.</p>
    <div class="flex"><button data-open="accountsBtn">Accounts &amp; Roles</button><button data-open="mcpBtn">Connect AI (MCP)</button></div>
    <small>Antigravity · Claude Code · Codex CLI · Cursor · Grok CLI · ChatGPT / Claude / Gemini with MCP</small>
   </div>
   <form id="ask"><input id="question" aria-label="Ask Advisor" required maxlength="3000" placeholder="What should we check next?"><button class="primary" id="askBtn">Ask</button></form>
   <p id="answer" role="status"></p><button id="plan" hidden>Send Plan → Team Board</button>
  </section>
  <section id="shots"><h2><i data-icon="files"></i>Product Preview</h2><div id="galleryBox" class="chips"></div></section>
 </div>
 <div class="grid">
 <div class="stack">
  <section>
   <div class="head spread"><h2><i data-icon="board"></i>Live Board</h2><button class="ghost" id="orderBtn">Newest first</button></div>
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
  <section id="review"><div class="head spread"><h2><i data-icon="shield"></i>Zone 2 Council</h2><div class="flex"><button type="button" class="acc-mini" id="judgeBtn" title="Run Layer 1 + Zone 2 Judge Council without running Zone 1 Builders">Re-run Judge</button><span id="councilPill"></span></div></div>
   <div class="pad" id="councilBox"></div>
   <div class="pad" id="slotState" hidden></div>
  </section>
  <section id="capabilities"><div class="head spread"><h2><i data-icon="box"></i>Capabilities &amp; Tools</h2><span class="sub" id="toolStat"></span></div>
   <div class="pad"><div class="flex"><button class="primary" id="attachBtn">+ Attach Tool / Device</button><button id="probeBtn">Refresh Capabilities</button></div>
   <label id="remoteAuth" hidden>Bearer token<input type="password" id="operatorToken" autocomplete="off" placeholder="Paste token"></label>
   <p id="guidance">Plug in your device or local service, then ask Command Advisor or connect your own AI (Antigravity / Claude Code / Codex / Cursor / Grok / Web MCP) via MCP to wire and verify it in DarkBox.</p>
   <p class="sub" id="capLegend">Declared [[tools]], host PATH toolchains, and $EVO_ARSENAL bin/ are three separate counts. Online means that tool's check passed.</p><div id="toolsBox"></div><p id="chainStat" class="sub"></p><div id="chainBox" class="chips"></div></div>
  </section>
  <section><div class="head spread"><h2><i data-icon="team"></i>Team &amp; Arsenal</h2><span class="sub" id="arsenalStat"></span></div>
   <div class="pad"><div id="rosterBox"></div><div class="sub" id="arsenalDetail"></div></div>
  </section>
 </div>
 </div>
</main>
<dialog id="mcpModal" aria-labelledby="mcpTitle">
 <div class="spread"><h2 id="mcpTitle"><i data-icon="plug"></i>Connect AI (MCP)</h2><button data-close>Close</button></div>
 <p>Only connect trusted clients. They can control projects, start runs and inspect screenshots.</p>
 <div class="flex"><button id="localMode" aria-pressed="true">Local stdio</button><button id="remoteMode" aria-pressed="false">Remote HTTP</button></div>
 <p id="localHint">Run from the project directory in Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI.</p>
 <div id="remoteHint" hidden>
  <p>Use a trusted HTTPS endpoint for Web AI. Replace localhost with your reachable server address.</p>
  <label for="mcpToken">Bearer token</label>
  <div class="flex"><input id="mcpToken" type="password" autocomplete="off" placeholder="Paste token"><button id="reveal">Reveal</button><button id="copyToken">Copy token</button></div>
 </div>
 <pre id="mcpCode"></pre>
 <div class="flex"><button class="primary" id="copyConfig">Copy MCP Config</button><span role="status" id="copyStatus"></span></div>
</dialog>
<dialog id="toolModal" aria-labelledby="toolTitle"><form id="toolForm">
 <div class="spread"><h2 id="toolTitle">+ Attach Tool / Device</h2><button type="button" data-close>Close</button></div>
 <div class="pair"><label>Name<input name="name" required maxlength="80"></label><label>Kind<input name="kind" value="service" required></label></div>
 <label>Endpoint<input name="endpoint" placeholder="URL or device path"></label>
 <label>Description<input name="description"></label>
 <label>Check command<input name="check_cmd" placeholder="Executable and arguments"></label>
 <label>Usage hint<textarea name="usage_hint" rows="2" placeholder="How should builders use this tool?"></textarea></label>
 <details><summary>Environment overrides</summary>
 <p>Use one entry per line. Only grant access to trusted devices and paths.</p>
 <label>GPU<select name="gpu"><option value="">Default</option><option value="true">On</option><option value="false">Off</option></select></label>
 <div class="pair"><label>Ports<textarea name="extra_ports"></textarea></label><label>Hosts<textarea name="extra_hosts"></textarea></label>
 <label>Mounts<textarea name="extra_mounts"></textarea></label><label>Devices<textarea name="extra_devices"></textarea></label></div>
 </details>
 <p class="bad" id="toolError" role="alert"></p>
 <div class="flex"><button class="primary">Attach tool</button></div>
</form></dialog>
<dialog id="projectModal"><form id="projectForm">
 <h2>New project</h2><p class="sub">Your current workspace will be archived. Switch back at any time.</p>
 <label for="title">Project name</label><input id="title" required maxlength="96" autofocus>
 <label for="projectSource">Import existing folder or GitHub URL (optional)</label><input id="projectSource" maxlength="512" placeholder="/path/to/repo or https://github.com/org/repo.git">
 <p class="sub">Skips .env secrets, symlinks, node_modules, .venv and target/ automatically. Preserves existing PROJECT_BRAIN.md and Git history.</p>
 <label for="projectVerify">Test / verify command (optional — auto-detected if blank)</label><input id="projectVerify" maxlength="200" placeholder="Auto-detect (unittest, pytest, npm test, cargo test, go test)">
 <label for="goal">Initial goal (optional, starts a run)</label><textarea id="goal" rows="4"></textarea>
 <p class="bad" id="projectError" role="alert"></p>
 <div class="flex"><button type="button" id="cancelBtn">Cancel</button><button class="primary">Create project</button></div>
</form></dialog>
<dialog id="switchModal" aria-labelledby="switchTitle">
 <h2 id="switchTitle">Switch Project</h2>
 <p>Current project<strong id="switchCurrent"></strong></p>
 <p>Saved project<strong id="switchTarget"></strong></p>
 <p id="switchRunning" class="warn">This project is running. Switching here waits for the current turn to finish.</p>
 <p>Separate boxes isolate project files and processes. They share AI account quotas.</p>
 <div id="switchError" role="alert"></div>
 <button id="stopSwitch">Stop, Archive &amp; Switch Here</button>
 <button id="spawnSeparate">Keep Running &amp; Open Separate Box</button>
 <a id="separateLink" hidden target="_blank" rel="noopener noreferrer">Open Separate Box ↗</a>
 <button id="cancelSwitch" autofocus>Cancel</button>
</dialog>
<dialog id="fileModal" ><div class="spread"><h2 id="modalTitle">File</h2><button id="closeBtn">Close</button></div><pre id="modalContent"></pre></dialog>
<dialog id="accountsModal" aria-labelledby="accountsModalTitle">
 <div class="acc-wrap">
  <div class="acc-head spread">
   <div>
    <h2 id="accountsModalTitle"><i data-icon="team"></i>Accounts &amp; Roles</h2>
    <p class="sub" id="accountsSubtitle">Connect CLI accounts, assign Builder / Judge / Advisor roles, and save straight to foundry.toml.</p>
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
     <label><input type="radio" name="copilotVendor" value="" id="copilotNoneRadio" aria-label="No Advisor"> No Advisor</label>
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
  plug:'M8 3v5m8-5v5M5 8h14v3a7 7 0 0 1-14 0zM12 18v4',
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
          <circle cx="50" cy="50" r="44" stroke="#353638"/>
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
  $('answer').textContent=tr('Reading the board…');
  const result=await post('/api/advisor',{message:$('question').value});
  $('askBtn').disabled=false;
  if(epoch!==projectEpoch)return;
  $('answer').textContent=result?.reply||tr('No reply received.');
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
let simulatedAt=0;
const two=n=>String(n).padStart(2,'0');
function tickRoles(){
  const now=Date.now()/1000;
  for(const clock of document.querySelectorAll('#agents time[data-epoch]')){
    const kind=clock.dataset.kind;
    const elapsed=kind==='elapsed';
    const secs=Math.max(0,Math.floor((Number(clock.dataset.epoch)-now)*(elapsed?-1:1)));
    const hours=Math.floor(secs/3600),mins=Math.floor(secs/60)%60;
    const text=kind==='reset'
      ?(hours>=24?Math.floor(hours/24)+'d '+two(hours%24)+'h':hours?two(hours)+'h '+two(mins)+'m':two(mins)+'m '+two(secs%60)+'s')
      :(hours?two(hours)+':':'')+two(mins)+':'+two(secs%60);
    if(clock.textContent!==text)clock.textContent=text;
  }
}
setInterval(tickRoles,1000);
function gauge(label,value,reset){
  const known=Number.isFinite(value),pct=known?Math.max(0,Math.min(100,value)):0;
  const tone=!known?'na':pct>40?'full':pct>=15?'low':'critical';
  const amount=known?Math.round(pct)+'%':'--';
  return `<span class="gauge ${tone}"><span>${label}</span>
    <svg role="img" aria-label="${label} ${known?value+'%':'N/A'}" viewBox="0 0 48 48">
    <circle cx="24" cy="24" r="21" fill="none" stroke="#343946" stroke-width="3.2"/>
    ${known?`<circle cx="24" cy="24" r="21" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" pathLength="100" stroke-dasharray="${pct} 100" transform="rotate(-90 24 24)"/>`:''}
    <text x="24" y="28" fill="currentColor" text-anchor="middle" font-size="12">${amount}</text></svg>
    ${reset?`<time data-kind="reset" data-epoch="${Number(reset)}"></time>`:'<time>N/A</time>'}</span>`;
}
function renderRoles(d,status){
  $('simulateLive').hidden=d.backend!=='demo';
  if(d.running&&simulatedAt){
    simulatedAt=0;
    $('simulateLive').setAttribute('aria-pressed','false');
    $('simulateLive').textContent='Simulate Live';
  }
  $('simulateLive').disabled=d.running;
  const sample=d.backend==='demo'&&simulatedAt;
  const now=Date.now()/1000;
  function card(a,role,i){
    const r=status[role]?.find?.(x=>x.id===a.id)||a;
    const advisor=role==='advisor';
    let q=a.quota||{};
    if(sample)q={five_hour_remaining_pct:[74,12,39,89,62,24,92][i%7],weekly_remaining_pct:[52,29,81,12,70,91,34][i%7],
      five_hour_resets_at:sample+6130+i*151,weekly_resets_at:sample+581240-i*5600,
      started_at:i%3===0||advisor?sample-84-i*17:null,resets_at:i===1?sample+6130:null};
    const deadline=q.cooldown_resets_at||q.resets_at;
    const cooling=deadline>now;
    const started=q.started_at||(!sample&&r.status==='running'?r.started_at:null);
    const state=cooling?'cooldown':started?'working':'idle';
    const timer=started||cooling?`<time data-kind="${cooling?'cooldown':'elapsed'}" data-epoch="${Number(cooling?deadline:started)}"></time>`:
      `<time>${Number(q.elapsed_sec||r.elapsed_sec||0).toFixed(1)}s</time>`;
    const label=advisor?'Command Advisor':a.id;
    const roleTag=role==='builders'?'Builder':advisor?'Advisor':'Judge';
    const ad=String(a.adapter||'').toLowerCase();
    const vendorNames={agy:'AGY',codex:'CODEX',grok:'GROK',claude:'CLAUDE',opencode:'OPENCODE',custom:'CLI'};
    const vendorLabel=vendorNames[ad]||(ad?ad.toUpperCase():'');
    const vendorRow=vendorLabel?`<div class="vendor-row"><span class="vendor-pill v-${esc(ad)}">${esc(vendorLabel)}</span>${a.model?`<span class="model-chip" title="${esc(a.model)}">${esc(a.model)}</span>`:''}</div>`:'';
    const slot=a.active_slot?`Slot ${a.active_slot}/${a.slot_count}`:(a.adapter?'Cooling down':'Unbound');
    const detail=slot+(a.account_email?' · '+a.account_email:'');
    const extra=[a.failovers?a.failovers+' failovers':'',r.vision?'Vision':''].filter(Boolean).join(' · ');
    const identityHtml=`${esc(slot)}${a.account_email?` <span class="slot-sep">·</span> <span class="slot-email">${esc(a.account_email)}</span>`:''}`;
    return `<div class="role-card ${role==='builders'?'builder':advisor?'advisor':'judge'}-card ${state}" data-role-type="${role}">
      <div class="role-top"><b title="${esc(a.model||a.adapter||'')}">${esc(label)}</b><span class="role-tag">${roleTag}</span></div>
      ${vendorRow}
      <small><span class="identity" title="${esc(detail)}">${identityHtml}</span>${esc(extra)}</small>
      <span class="role-state"><i></i><span class="state-pill">${cooling?'COOLDOWN':started?'WORKING':'IDLE'}</span>${timer}</span>
      <span class="gauges">${gauge('5h',q.five_hour_remaining_pct,q.five_hour_resets_at)}${gauge('7d',q.weekly_remaining_pct,q.weekly_resets_at)}</span></div>`;
  }
  const html=d.builders.map((a,i)=>card(a,'builders',i)).join('')+
    d.judges.map((a,i)=>card(a,'judges',i+d.builders.length)).join('')+card(d.advisor_agent||{},'advisor',6);
  if(html!==lastRoles){$('agents').innerHTML=html;lastRoles=html;}
  tickRoles();
}
function renderSeparateBoxes(d){
  const boxes=Array.isArray(d.separate_boxes)?d.separate_boxes:[];
  const markup=boxes.map(b=>{
    const label=b.title||String(b.run_name||'').replace(/^\d{8}_\d{6}_/,'').replaceAll('_',' ');
    return `<span class="sep-box-pill"><a href="${esc(b.url)}" target="_blank" rel="noopener noreferrer">Open Separate Box ↗ <small>:${esc(b.port)}${label?' · '+esc(label):''}</small></a><button type="button" data-stop-box="${esc(b.port)}" title="Stop separate box" aria-label="Stop separate box :${esc(b.port)}">×</button></span>`;
  }).join('');
  if($('separateBoxes').dataset.markup!==markup){
    $('separateBoxes').dataset.markup=markup;
    $('separateBoxes').innerHTML=markup;
  }
}
$('separateBoxes').onclick=async e=>{
  const port=Number(e.target.dataset.stopBox||0);
  if(!port)return;
  if(await post('separate-boxes/stop',{port}))tell('Separate box stopped.');
};
let lastRoles;
$('simulateLive').onclick=()=>{
  simulatedAt=simulatedAt?0:Date.now()/1000;
  $('simulateLive').setAttribute('aria-pressed',String(!!simulatedAt));
  $('simulateLive').textContent=simulatedAt?'Stop simulation · Sample quota':'Simulate Live';
  render(latest);
};
let lastToolMarkup;
function render(d){
  const status=d.live_status||{phase:'IDLE',builders:[],judges:[]};
  if(latest.runs?.active_workspace.title!==d.runs.active_workspace.title){
    projectEpoch++;
    $('answer').textContent='';
    $('question').value='';
    $('plan').hidden=true;
  }
  const advisor=d.backend==='demo'?d.copilot||'Demo':d.advisor??d.copilot;
  $('pilotLabel').textContent=d.backend==='demo'?'Demo chat · simulated replies':advisor||'';
  $('unbound').hidden=!!(d.advisor??d.copilot);
  $('ask').hidden=!advisor;
  $('question').disabled=!advisor;
  $('askBtn').hidden=!advisor;
  applyLanguage(d.ui_language||'en');
  $('reports').value=d.report_language||'en';
  renderAlerts(d);
  $('remoteAuth').hidden=d.backend==='demo'||!d.mcp_token_required||['localhost','127.0.0.1','[::1]'].includes(location.hostname);
  $('preview').hidden=!d.preview_url;
  $('preview').href=d.preview_url||'';
  const phase=simulatedAt&&!d.running?0:['BUILD_TEAM','MERGE_SYNC','LAYER1_GATE','ZONE2_COUNCIL'].indexOf(status.phase);
  document.body.classList.toggle('running',(!!d.running||!!(d.backend==='demo'&&simulatedAt))&&!d.paused);
  if($('pipeline').dataset.phase!==String(phase)){
    $('pipeline').dataset.phase=phase;
    $('pipeline').innerHTML=['Builders','Merge & Git','Layer 1 Gate','Zone 2 Council'].map((label,i)=>
      `<div class="${phase===i?'active':phase>i?'done':''}"><span>0${i+1}</span><b>${label}</b></div>`).join('');
  }
  renderRoles(d,status);
  const name=d.runs.active_workspace.title.replace(/^Shared Message Board\s*[-—:]?\s*/,'');
  $('foundryName').textContent=name||d.name;
  renderSeparateBoxes(d);
  $('backendPill').textContent=d.backend==='demo'?'Demo':d.backend;
  if(d.worker_error && latest.worker_error!==d.worker_error)tell(d.worker_error);
  const gate=d.account_gate||{};
  let engine='HUD idle', engineCls='status';
  if(d.paused){engine='Paused';engineCls='status warn';}
  else if(d.running||(d.backend==='demo'&&simulatedAt)){engine='Running';engineCls='status';}
  else if(!gate.demo && gate.ready){engine='Ready to run';engineCls='status';}
  else if(!gate.demo && gate.ready===false){engine='HUD idle';engineCls='status warn';}
  $('statusPill').textContent=engine;
  $('statusPill').className=engineCls;
  $('statusPill').title=tr(gate.detail||'The foundry loop is idle. This is not an account login.');
  const accountPill=$('accountPill');
  accountPill.textContent=gate.label||'';
  accountPill.className='status '+(gate.ready?'good':'warn');
  accountPill.title=tr(gate.detail||'');
  $('pauseBtn').textContent=d.paused?'Resume':'Pause';
  $('pauseBtn').classList.toggle('is-paused',!!d.paused);
  const runs=d.runs.archived_runs, select=$('runSelect');
  const archives=document.documentElement.lang+JSON.stringify(runs.map(r=>r.name));
  if(select.dataset.archives!==archives){
    select.dataset.archives=archives;
    const opts=[new Option(tr(runs.length?'Select saved project...':'No archived projects'),'')];
    for(const r of runs.slice().reverse()){
      opts.push(new Option(r.name.replace(/^\d{8}_\d{6}_/,'').replaceAll('_',' ')+' ('+tr('archived')+')',r.name));
    }
    select.replaceChildren(...opts);
    select.value='';
    select.disabled=!runs.length;
  }
  $('switchRunning').hidden=!d.running;
  $('newBtn').disabled=d.running;
  $('judgeBtn').disabled=!!d.running;
  if(latest.board_md!==d.board_md){
    if(latest.runs?.active_workspace.title!==d.runs.active_workspace.title)expanded=false;
    board(d.board_md);
    flash($('boardPane'));
  }
  if(JSON.stringify(latest.latest_verdict)!==JSON.stringify(d.latest_verdict)){
    council(d.latest_verdict);
    flash($('councilBox'));
  }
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
  // Probe latencies change on refresh. Keep focused controls when the visible list is unchanged.
  const toolMarkup=tools.map(t=>
    `<div class="tool"><div><b>${esc(t.name)}</b><p>${esc(t.description||t.kind)}</p></div>
    <span class="status ${t.status==='online'?'':'warn'}">${esc(t.status)}</span><button class="acc-mini" data-remove="${esc(t.name)}">Remove</button></div>`).join('')||'<small>No custom tools configured.</small>';
  if(toolMarkup!==lastToolMarkup){
    $('toolsBox').innerHTML=toolMarkup;
    lastToolMarkup=toolMarkup;
  }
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
    const headers={'Content-Type':'application/json'};
    if((url.startsWith('/api/tools/')||url==='/api/new-project')&&$('operatorToken').value)headers.Authorization='Bearer '+$('operatorToken').value;
    const r=await fetch(url,{method:'POST',headers,body:JSON.stringify(data)});
    const result=await r.json();
    if(!result.ok)throw Error(result.error||r.statusText);
    await refresh();
    return result;
  }catch(e){
    if($('accountsModal').open){
      showAccBanner(e.message,'warn');
      $('accountsBanner').scrollIntoView({block:'nearest'});
    }else if($('switchModal').open)$('switchError').textContent=e.message;
    else if($('toolModal').open)$('toolError').textContent=e.message;
    else if($('projectModal').open)$('projectError').textContent=e.message;
    else tell(e.message);
  }
}
async function openFile(path){
  $('modalTitle').textContent=path;
  $('modalContent').textContent=tr('Loading…');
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
$('judgeBtn').onclick=async()=>{
  $('judgeBtn').disabled=true;
  const r=await post('judge',{mode:'council'});
  if(r)tell(latest.backend==='demo'?'Demo Judge re-run started.':'Zone 2 Judge re-run started (Builders skipped).');
  else $('judgeBtn').disabled=!!latest.running;
};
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
$('newBtn').onclick=()=>{
  $('projectError').textContent='';
  $('projectModal').showModal();
};
$('cancelBtn').onclick=()=>$('projectModal').close();
$('closeBtn').onclick=()=>$('fileModal').close();
$('projectForm').onsubmit=async e=>{
  e.preventDefault();
  const title=$('title').value.trim(), goal=$('goal').value.trim(), source=$('projectSource').value.trim(), vcmd=$('projectVerify').value.trim();
  if(!title){
    $('projectError').textContent='Enter a project name.';
    $('title').focus();
    return;
  }
  const payload={title,goal,auto_run:!!goal,extra_rounds:3};
  if(source)payload.source=source;
  if(vcmd)payload.verify_cmd=vcmd;
  const res=await post('new-project',payload);
  if(res){
    $('projectModal').close();
    $('projectForm').reset();
    $('humanInput').value='';
    if(res.imported)tell('Project imported.');
  }
};
function openSwitchModal(){
  const select=$('runSelect'),modal=$('switchModal');
  if(!select.value)return;
  modal.dataset.run=select.value;
  $('switchCurrent').textContent=$('foundryName').textContent;
  $('switchTarget').textContent=select.selectedOptions[0].text;
  $('switchError').textContent='';
  $('separateLink').hidden=true;
  $('cancelSwitch').textContent='Cancel';
  modal.showModal();
}
$('runSelect').onchange=()=>openSwitchModal();
$('cancelSwitch').onclick=()=>$('switchModal').close();
$('switchModal').onclose=()=>{$('runSelect').value='';};
$('switchModal').oncancel=e=>{if($('cancelSwitch').disabled)e.preventDefault();};
async function switchProject(mode){
  const modal=$('switchModal'),buttons=modal.querySelectorAll('button');
  buttons.forEach(b=>b.disabled=true);
  $('switchError').textContent='';
  try{
    const result=await post('switch',{run_name:modal.dataset.run,mode});
    if(!result)return;
    if(mode==='spawn_separate'){
      const link=$('separateLink');
      link.href=result.url;
      link.hidden=false;
      $('cancelSwitch').textContent='Close';
      link.focus();
    }else{
      $('humanInput').value='';
      modal.close();
    }
  }finally{buttons.forEach(b=>b.disabled=false);}
}
$('stopSwitch').onclick=()=>switchProject('stop_and_switch');
$('spawnSeparate').onclick=()=>switchProject('spawn_separate');
let accountsDraft=null, devicePollTimer=null, activeDeviceSession=null;
function stopDevicePoll(){
  if(devicePollTimer){clearInterval(devicePollTimer);devicePollTimer=null;}
}
function showAccBanner(msg,tone=''){
  const el=$('accountsBanner');
  el.hidden=!msg;
  el.className='acc-banner'+(tone?' '+tone:'');
  el.dataset.minimumWarning=String(msg===MIN_SLOTS_WARN);
  el.textContent=msg||'';
}
async function copyText(text,label='Copied'){
  try{
    let copied=false;
    if(navigator.clipboard?.writeText){
      try{await navigator.clipboard.writeText(text);copied=true;}catch{}
    }
    if(!copied){
      const ta=document.createElement('textarea');
      ta.value=text;ta.style.position='fixed';ta.style.opacity='0';
      (document.querySelector('dialog[open]')||document.body).appendChild(ta);
      try{ta.select();if(!document.execCommand('copy'))throw Error();}finally{ta.remove();}
    }
    tell(label);return true;
  }catch(e){tell('Copy manually');return false;}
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
  $('accountsSummary').textContent=`Selected: ${bs} builder${bs===1?'':'s'} · ${js} judge${js===1?'':'s'} · Advisor: ${cp}`;
  $('copilotNoneRadio').checked=!accountsDraft.copilot_adapter;
  if(bs<2){
    showAccBanner(MIN_SLOTS_WARN,'warn');
  }else if($('accountsBanner').dataset.minimumWarning==='true'){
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
  if(!v.peer_counts)v.peer_counts={builder:0,judge:0};
  if(role==='builder'||role==='judge')v.peer_counts[role]=enabled?1:0;
  if(!enabled)return;
  const used=new Set(Object.values(v.role_profiles).flat());
  const free=v.profile_dirs.find(p=>!used.has(p));
  v.role_profiles[role]=[free||addSlot(v)];
}
function setPeerCount(v,role,delta){
  if(!v.roles[role])return;
  if(!v.peer_counts)v.peer_counts={builder:0,judge:0};
  const cur=Math.max(1,Number(v.peer_counts[role]||1));
  const next=Math.max(1,Math.min(8,cur+delta));
  if(next===cur)return;
  v.peer_counts[role]=next;
  const pool=v.role_profiles[role]||(v.role_profiles[role]=[]);
  while(pool.length<next){
    const used=new Set(Object.values(v.role_profiles).flat());
    const free=v.profile_dirs.find(p=>!used.has(p));
    pool.push(free||addSlot(v));
  }
  renderAccountsModal();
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
      ${activeRoles.map(role=>`<option value="${role}">${role==='copilot'?'Advisor':role==='judge'?'Judge':'Builder'}</option>`).join('')}</select>`:'';
    const slotsHtml=v.profile_dirs.map((p,si)=>{
      const detail=(v.slots||[]).find(s=>s.path===p);
      const authed=!!detail?.authenticated;
      const mark=authed?'✓':'○';
      const rm=si>0?`<button type="button" title="Remove failover slot" data-rm-slot="${idx}:${si}" aria-label="Remove slot ${esc(p)}">×</button>`:'';
      const identity=p+(authed&&detail.email?' · '+detail.email:'');
      const pill=`<span class="slot-pill"><span class="${authed?'good':''}">${mark}</span><span class="identity" title="${esc(identity)}">${esc(p)}${authed&&detail.email?' <span class="slot-email">· '+esc(detail.email)+'</span>':''}</span>${rm}</span>`;
      const rowLogin=v.supports_device_login
        ?`<button type="button" class="acc-mini slot-login${authed?'':' primary'}" data-device-slot="${idx}:${si}" aria-label="Device Login for ${esc(p)}" title="Run Codex Device Login for ${esc(p)}">${authed?'Re-login':'Device Login'}</button>`
        :(v.profile_dirs.length>1?`<button type="button" class="acc-mini slot-login" data-copy-slot-cmd="${idx}:${si}" aria-label="Copy login command for ${esc(p)}" title="Copy isolated terminal login command for ${esc(p)}">Copy login</button>`:'');
      const choices=v.profile_dirs.length>1
        ?Object.entries({builder:'Builder',judge:'Judge',copilot:'Advisor'})
          .filter(([role])=>v.roles[role])
          .map(([role,label])=>`<label><input type="checkbox" data-slot-role="${role}" data-slot="${idx}:${si}"
            aria-label="${label} for ${esc(p)}" ${v.role_profiles[role].includes(p)?'checked':''}> ${label}</label>`).join('')
        :'';
      const actions=(rowLogin||choices)?`<span class="slot-actions">${rowLogin}${choices}</span>`:'';
      return `<div class="slot-row">${pill}${actions}</div>`;
    }).join('');
    const connectControl=v.supports_device_login
      ?`<span class="acc-cmd"><code>${esc(v.login_cmd)}</code><button type="button" class="acc-mini" data-copy-cmd="${idx}">Copy</button></span>`
      :`<span class="acc-cmd">Terminal login: <code>${esc(v.login_cmd)}</code><button type="button" class="acc-mini" data-copy-cmd="${idx}">Copy</button></span>`;
    const bCount=v.roles.builder?Math.max(1,Number(v.peer_counts?.builder||1)):0;
    const jCount=v.roles.judge?Math.max(1,Number(v.peer_counts?.judge||1)):0;
    return `<div class="acc-card" data-vendor="${esc(v.adapter)}">
      <div class="acc-top" data-position="CLI ${idx+1} of ${d.vendors.length}${idx+1<d.vendors.length?' ↓':''}">
        <div class="acc-name"><b>${esc(v.label)}</b><code>${esc(v.adapter)}</code>${connBadge}</div>
        <span class="sub">${esc(srcBits.join(' · '))}</span>
      </div>
      <div class="acc-roles">
        <span class="role-item">
          <label><input type="checkbox" data-role="builder" data-idx="${idx}" ${v.roles.builder?'checked':''} aria-label="Zone 1 Builder Team"> <span><span class="long-role">Zone 1 </span>Builder<span class="long-role"> Team</span></span></label>
          ${v.roles.builder?`<span class="peer-step" title="Parallel builders from this CLI (each uses a separate profile)"><button type="button" data-peer-delta="${idx}:builder:-1" aria-label="Decrease parallel builders for ${esc(v.adapter)}" ${bCount<=1?'disabled':''}>−</button><strong data-peer-count="${idx}:builder">${bCount}×</strong><button type="button" data-peer-delta="${idx}:builder:1" aria-label="Add parallel builder for ${esc(v.adapter)}" ${bCount>=8?'disabled':''}>+</button></span>`:''}
        </span>
        <span class="role-item">
          <label class="${v.supports_judge?'':'disabled'}"><input type="checkbox" data-role="judge" data-idx="${idx}" ${v.roles.judge?'checked':''} ${v.supports_judge?'':'disabled'} aria-label="Zone 2 Judge"> <span><span class="long-role">Zone 2 </span>Judge</span></label>
          ${v.roles.judge?`<span class="peer-step" title="Parallel judges from this CLI (each uses a separate profile)"><button type="button" data-peer-delta="${idx}:judge:-1" aria-label="Decrease parallel judges for ${esc(v.adapter)}" ${jCount<=1?'disabled':''}>−</button><strong data-peer-count="${idx}:judge">${jCount}×</strong><button type="button" data-peer-delta="${idx}:judge:1" aria-label="Add parallel judge for ${esc(v.adapter)}" ${jCount>=8?'disabled':''}>+</button></span>`:''}
        </span>
        <label class="${v.supports_copilot?'':'disabled'}"><input type="radio" name="copilotVendor" value="${esc(v.adapter)}" data-role="copilot" data-idx="${idx}" ${d.copilot_adapter===v.adapter?'checked':''} ${v.supports_copilot?'':'disabled'} aria-label="Command Advisor"> <span><span class="long-role">Command </span>Advisor</span></label>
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
  for(const btn of $('accountsList').querySelectorAll('button[data-peer-delta]')){
    btn.onclick=()=>{
      const [vi,role,delta]=btn.dataset.peerDelta.split(':');
      setPeerCount(accountsDraft.vendors[Number(vi)],role,Number(delta));
    };
  }
  const roleTitle=r=>tr(r==='copilot'?'Advisor':r==='judge'?'Judge':'Builder');
  const slotName=p=>String(p||'').split('/').pop()||p;
  for(const inp of $('accountsList').querySelectorAll('input[data-slot-role]')){
    inp.onchange=()=>{
      const [vi,si]=inp.dataset.slot.split(':').map(Number);
      const v=accountsDraft.vendors[vi], role=inp.dataset.slotRole, pool=v.role_profiles[role];
      const path=v.profile_dirs[si];
      if(inp.checked){
        const owner=Object.keys(v.role_profiles).find(r=>r!==role&&v.role_profiles[r].includes(path));
        if(owner){
          const ownerPool=v.role_profiles[owner];
          if(ownerPool.length>1){
            v.role_profiles[owner]=ownerPool.filter(p=>p!==path);
            if((owner==='builder'||owner==='judge')&&v.peer_counts&&v.peer_counts[owner]>v.role_profiles[owner].length){
              v.peer_counts[owner]=v.role_profiles[owner].length;
            }
            pool.push(path);
            showAccBanner(`Each profile can serve one role: moved ${slotName(path)} from ${roleTitle(owner)} to ${roleTitle(role)}.`,'good');
          }else{
            const used=new Set(Object.values(v.role_profiles).flat());
            const free=v.profile_dirs.find(x=>x!==path&&!used.has(x));
            if(free){
              v.role_profiles[owner]=[free];
              pool.push(path);
              showAccBanner(`Each profile can serve one role: moved ${slotName(path)} to ${roleTitle(role)} (${slotName(free)} now serves ${roleTitle(owner)}).`,'good');
            }else if(pool.length>=1){
              const swapped=pool[0];
              v.role_profiles[owner]=[swapped];
              v.role_profiles[role]=[path,...pool.slice(1)];
              showAccBanner(`Each profile can serve one role: swapped ${slotName(path)} (${roleTitle(role)}) and ${slotName(swapped)} (${roleTitle(owner)}).`,'good');
            }else{
              v.role_profiles[owner]=[addSlot(v)];
              pool.push(path);
              showAccBanner(`Each profile can serve one role: moved ${slotName(path)} to ${roleTitle(role)}.`,'good');
            }
          }
        }else{
          pool.push(path);
        }
        renderAccountsModal();
        return;
      }
      if(pool.length>1){
        v.role_profiles[role]=pool.filter(p=>p!==path);
        if((role==='builder'||role==='judge')&&v.peer_counts&&v.peer_counts[role]>v.role_profiles[role].length){
          v.peer_counts[role]=v.role_profiles[role].length;
        }
      }else{
        const used=new Set(Object.values(v.role_profiles).flat());
        const free=v.profile_dirs.find(x=>x!==path&&!used.has(x));
        if(free){
          v.role_profiles[role]=[free];
          showAccBanner(`Moved ${roleTitle(role)} to ${slotName(free)} so ${slotName(path)} is now unassigned.`,'good');
        }else{
          v.roles[role]=false;
          v.role_profiles[role]=[];
          if(role==='builder'||role==='judge')v.peer_counts[role]=0;
          if(role==='copilot')accountsDraft.copilot_adapter='';
          showAccBanner(`Turned off ${roleTitle(role)} because its last profile was unassigned.`,'good');
        }
      }
      renderAccountsModal();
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
        v.profile_dirs.splice(si,1);
        v.slots=(v.slots||[]).filter(s=>s.path!==removed);
        for(const role of Object.keys(v.role_profiles)){
          v.role_profiles[role]=v.role_profiles[role].filter(p=>p!==removed);
          if(v.roles[role]&&v.role_profiles[role].length===0){
            const used=new Set(Object.values(v.role_profiles).flat());
            const free=v.profile_dirs.find(x=>!used.has(x));
            if(free){
              v.role_profiles[role]=[free];
              if(role==='builder'||role==='judge')v.peer_counts[role]=1;
            }else{
              v.roles[role]=false;
              if(role==='builder'||role==='judge')v.peer_counts[role]=0;
              if(role==='copilot')accountsDraft.copilot_adapter='';
            }
          }else if((role==='builder'||role==='judge')&&v.peer_counts&&v.peer_counts[role]>v.role_profiles[role].length){
            v.peer_counts[role]=Math.max(v.roles[role]?1:0,v.role_profiles[role].length);
          }
        }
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
  for(const btn of $('accountsList').querySelectorAll('button[data-copy-slot-cmd]')){
    btn.onclick=()=>{
      const [vi,si]=btn.dataset.copySlotCmd.split(':').map(Number);
      const v=accountsDraft.vendors[vi], p=v.profile_dirs[si];
      const hp=p.startsWith('~/')?'$HOME/'+p.slice(2):p;
      copyText(`HOME="${hp}" ${v.login_cmd}`,`Copied login command for ${slotName(p)}`);
    };
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-import-one]')){
    btn.onclick=()=>importHomeLogin(accountsDraft.vendors[Number(btn.dataset.importOne)].adapter);
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-device-slot]')){
    btn.onclick=()=>{
      const [vi,si]=btn.dataset.deviceSlot.split(':').map(Number);
      const v=accountsDraft.vendors[vi];
      startCodexDeviceLogin(v,v.profile_dirs[si]);
    };
  }
  updateAccountsSummary();
}
function mergeAccountStatusPreservingDraft(fresh){
  if(!accountsDraft){accountsDraft=fresh;return;}
  const byAd=Object.fromEntries(accountsDraft.vendors.map(v=>[v.adapter,v]));
  fresh.vendors=fresh.vendors.map(fv=>{
    const prev=byAd[fv.adapter];
    if(!prev)return fv;
    return {...fv,roles:{...prev.roles},peer_counts:{...(prev.peer_counts||{})},role_profiles:prev.role_profiles,profile_dirs:[...prev.profile_dirs]};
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
async function startCodexDeviceLogin(vendor,targetSlot=''){
  stopDevicePoll();
  const unauth=(vendor.profile_dirs||[]).find(p=>!(vendor.slots||[]).find(s=>s.path===p&&s.authenticated));
  const slot=targetSlot||unauth||(vendor.profile_dirs&&vendor.profile_dirs[0])||'~/.darkbox-profiles/codex-main';
  showAccBanner('Starting Codex Device Login…');
  const res=await post('/api/accounts/connect',{action:'device_login',adapter:'codex',slot_dir:slot});
  if(!res||!res.session)return;
  renderDeviceBox(res.session);
  $('codexDeviceBox').scrollIntoView({behavior:'smooth',block:'nearest'});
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
      peer_counts:{
        builder:v.roles.builder?Math.max(1,Number(v.peer_counts?.builder||1)):0,
        judge:v.roles.judge?Math.max(1,Number(v.peer_counts?.judge||1)):0,
      },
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
// Axonometric drawing of the stacked dies, rendered entirely offline.
const forge=$('forge');
for(let i=-9;i<=9;i++){
  const y=55+i*9;
  forge.innerHTML+=`<path d="M0 ${y}l560 145M0 ${y}l560 -145" opacity=".12" stroke-width=".75"/>`;
}
for(const x of [120,200,280,360,440]){
  const layers=x===280?5:Math.abs(x-280)===80?3:1;
  for(let i=0;i<layers;i++){
    const y=55+5*(layers-1)-10*i;
    forge.innerHTML+=`<g transform="translate(${x} ${y})" opacity="${layers===5?1:.55}" stroke-width=".85">
      <path d="M-48 0v6L0 25l48-19V0" fill="#54250d"/><path d="M0 19v6M0 19l48-19V6L0 25" fill="#913708"/>
      <path d="M-48 0 0-19 48 0 0 19Z M-22 0 0-9 22 0 0 9Z" fill-rule="evenodd" fill="${i===4?'#ff9d27':'#291d17'}"/>
      <path d="M-22 0 0-9 22 0 0 9Z" fill="#151413"/></g>`;
  }
}
function flash(node){
  node.classList.remove('changed');
  requestAnimationFrame(()=>requestAnimationFrame(()=>node.classList.add('changed')));
}
function renderAlerts(d){
  const items=d.action_needed||[];
  $('actions').hidden=!items.length;
  $('actionList').textContent=items.join('\n');
}
for(const button of document.querySelectorAll('[data-open]'))button.onclick=()=>$(button.dataset.open).click();
for(const button of document.querySelectorAll('[data-close]'))button.onclick=()=>button.closest('dialog').close();
$('attachBtn').onclick=()=>{
  $('toolError').textContent='';
  $('toolModal').showModal();
};
$('toolForm').onsubmit=async event=>{
  event.preventDefault();
  const form=event.target;
  const tool=Object.fromEntries(new FormData(form));
  if(!tool.name.trim()){
    $('toolError').textContent='Enter a short tool name.';
    form.elements.namedItem('name').focus();
    return;
  }
  const environment={};
  for(const key of ['extra_ports','extra_mounts','extra_hosts','extra_devices']){
    if(tool[key].trim())environment[key]=tool[key].split('\n').map(x=>x.trim()).filter(Boolean);
    delete tool[key];
  }
  if(tool.gpu)environment.gpu=tool.gpu==='true';
  delete tool.gpu;
  if(await post('/api/tools/add',{...tool,environment})){
    form.reset();
    $('toolModal').close();
    tell('Tool attached');
  }
};
$('toolsBox').onclick=async event=>{
  const name=event.target.dataset.remove;
  if(name&&confirm(tr('Remove')+' '+name+'?'))await post('/api/tools/remove',{name});
};
$('probeBtn').onclick=async()=>{
  $('probeBtn').disabled=true;
  if(await post('/api/capabilities/refresh'))tell('Capabilities refreshed');
  $('probeBtn').disabled=false;
};
let remote=false, tokenRequest=0;
function configText(mask=true){
  const token=$('mcpToken').value;
  const spec=remote?{type:'http',url:location.origin+'/mcp'}:{command:'foundry',args:['mcp','--config','foundry.toml']};
  if(remote&&(token||latest.mcp_token_required))spec.headers={Authorization:'Bearer '+(token?(mask?'••••••••':token):'<TOKEN>')};
  return JSON.stringify({mcpServers:{darkbox:spec}},null,2);
}
function drawConfig(){
  $('mcpCode').textContent=configText();
  $('copyStatus').textContent='';
  $('copyToken').disabled=!$('mcpToken').value;
}
function setMode(http){
  tokenRequest++;
  $('copyConfig').disabled=false;
  remote=http;
  $('localMode').setAttribute('aria-pressed',String(!http));
  $('remoteMode').setAttribute('aria-pressed',String(http));
  $('remoteHint').hidden=!http;
  $('localHint').hidden=http;
  drawConfig();
}
$('mcpBtn').onclick=()=>{
  setMode(false);
  $('mcpModal').showModal();
};
$('mcpModal').onclose=()=>{
  $('mcpToken').value='';
  $('mcpToken').type='password';
  $('reveal').textContent='Reveal';
};
$('localMode').onclick=()=>setMode(false);
$('remoteMode').onclick=async()=>{
  setMode(true);
  if(latest.mcp_token_required&&!$('mcpToken').value&&['localhost','127.0.0.1','[::1]'].includes(location.hostname)){
    const request=tokenRequest;
    $('copyConfig').disabled=true;
    const result=await post('/api/mcp/token');
    if(request!==tokenRequest)return;
    $('copyConfig').disabled=false;
    if(result&&$('mcpModal').open&&!$('mcpToken').value){
      $('mcpToken').value=result.token;
      drawConfig();
    }
  }
};
$('mcpToken').oninput=drawConfig;
$('reveal').onclick=()=>{
  const show=$('mcpToken').type==='password';
  $('mcpToken').type=show?'text':'password';
  $('reveal').textContent=show?'Hide':'Reveal';
};
async function copyMcp(text){
  $('copyStatus').textContent=await copyText(text)?'Copied':'Copy manually';
}
$('copyConfig').onclick=()=>copyMcp(configText(false));
$('copyToken').onclick=()=>copyMcp($('mcpToken').value);
$('en').onclick=()=>post('/api/settings/language',{ui_language:'en',report_language:'en'});
$('vi').onclick=()=>post('/api/settings/language',{ui_language:'vi',report_language:'vi'});
$('reports').onchange=()=>post('/api/settings/language',{ui_language:document.documentElement.lang,report_language:$('reports').value});
const vi={
 'Enter a project name.':'Nhập tên dự án.',
 'Enter a short tool name.':'Nhập tên ngắn gọn cho công cụ.',
 'Use a version probe such as python3 --version, adb devices, or an HTTP endpoint.':'Hãy dùng lệnh kiểm tra như python3 --version, adb devices hoặc nhập địa chỉ HTTP.',
 'Supply an endpoint without credentials, query or fragment.':'Nhập địa chỉ không chứa thông tin đăng nhập, chuỗi truy vấn hoặc phần sau dấu #.',
 'Remove inherited tools in their source pack.':'Hãy gỡ công cụ trong gói cấu hình gốc.',
 'Unable to save settings or capability map.':'Không lưu được cấu hình hoặc bản đồ khả năng.',
 'Wait for the current run to finish.':'Vui lòng chờ lượt chạy hiện tại kết thúc.',
 'Wait for the current run to finish before changing tools.':'Chờ lượt chạy hiện tại kết thúc rồi thay đổi công cụ.',
 'Wait for the current run to finish before changing roles.':'Chờ lượt chạy hiện tại kết thúc rồi đổi vai trò.',
 'Mounts cannot include private factory directories.':'Không được gắn thư mục riêng của hệ thống.',
 'Only read-only project subdirectories can be mounted.':'Chỉ được gắn thư mục con của dự án ở chế độ chỉ đọc.',
 'Command Advisor CLI failed in host mode. Check the CLI login, binary on PATH, and network.':'Không chạy được CLI của cố vấn trên máy chủ. Kiểm tra đăng nhập, chương trình trong PATH và kết nối mạng.',
 'Check the Docker image, CLI login and network.':'Kiểm tra ảnh Docker, đăng nhập CLI và kết nối mạng.',
 'Assign a Command Advisor in Accounts & Roles or connect an AI via MCP.':'Chọn cố vấn trong Tài khoản & Vai trò hoặc kết nối AI qua MCP.',
 'Enter 1 to 3000 characters.':'Nhập từ 1 đến 3000 ký tự.',
 'HUD is up. Demo preview does not use host CLI logins.':'Bảng điều khiển đang hoạt động. Bản mô phỏng không dùng tài khoản CLI trên máy chủ.',
 'The foundry loop is idle. This is not an account login.':'Hệ thống đang nghỉ. Trạng thái này không cho biết bạn đã đăng nhập hay chưa.',
 '⚠ OpenCode lacks a native read-only CLI flag and is disabled for Host Zone 2 Judges (switch judge_backend to docker or pick another vendor).':'⚠ OpenCode không hỗ trợ chế độ chỉ đọc nên không thể làm giám khảo vùng 2 trên máy chủ. Hãy đặt judge_backend thành docker hoặc chọn nhà cung cấp khác.',
 'Copied login command':'Đã sao chép lệnh đăng nhập','Copied Codex device code':'Đã sao chép mã thiết bị Codex',
 'Demo preview: simulated $HOME OAuth import (host files untouched).':'Mô phỏng nhập phiên OAuth từ $HOME. Không thay đổi tệp trên máy chủ.',
 'Demo preview: roles applied in memory (host files untouched).':'Đã áp dụng vai trò trong bộ nhớ mô phỏng. Không thay đổi tệp trên máy chủ.',
 'Demo preview: real mode spawns `codex login --device-auth` with isolated CODEX_HOME.':'Đang mô phỏng. Khi chạy thật, hệ thống dùng `codex login --device-auth` với CODEX_HOME riêng.',
 'Demo preview: simulated Codex device authentication complete.':'Đã mô phỏng xong việc xác thực thiết bị Codex.',
 'Starting `codex login --device-auth`…':'Đang chạy `codex login --device-auth`…',
 'Codex authenticated in isolated profile slot.':'Đã xác thực Codex trong hồ sơ riêng.',
 'Open the verification link and enter the one-time code.':'Mở liên kết xác thực và nhập mã dùng một lần.',
 'Device login timed out before authorization completed.':'Đã hết thời gian đăng nhập thiết bị trước khi cấp quyền xong.',
 'No new $HOME OAuth sessions were copied (already imported or not logged in on $HOME).':'Không có phiên OAuth mới để sao chép. Phiên đã được nhập hoặc bạn chưa đăng nhập trong $HOME.',
 'Reloaded live roster in memory (no config file path attached).':'Đã cập nhật danh sách trong bộ nhớ. Chưa liên kết tệp cấu hình.',
 'Open this HUD locally to reveal the token.':'Mở bảng điều khiển trên máy chủ để xem mã.',
 'Local access or a valid Bearer token required.':'Cần truy cập cục bộ hoặc mã Bearer hợp lệ.',
 'Unknown tool.':'Không tìm thấy công cụ.',
 'Imported $HOME login.':'Đã nhập phiên đăng nhập từ $HOME.','Codex login updated.':'Đã cập nhật đăng nhập Codex.',
 'Saved Accounts & Roles to foundry.toml.':'Đã lưu tài khoản và vai trò vào foundry.toml.',
 'Loading BOARD.md…':'Đang tải BOARD.md…','Review':'Xem lại','running':'đang chạy','done':'hoàn tất','failed':'thất bại','pending':'đang chờ',
 'Sign in before starting a round.':'Đăng nhập trước khi chạy.',
 'Project overview':'Tổng quan dự án','Live pipeline':'Quy trình trực tiếp','Round limit':'Số vòng tối đa','Messages':'Tin nhắn','CLI accounts':'Tài khoản CLI',
 'Zone 1 Builder Team':'Nhóm xây dựng vùng 1','Zone 2 Judge':'Giám khảo vùng 2','Remove failover slot':'Xóa hồ sơ dự phòng',
 'Parallel builders from this CLI (each uses a separate profile)':'Số agent xây dựng chạy song song từ CLI này (mỗi agent dùng một hồ sơ riêng)',
 'Parallel judges from this CLI (each uses a separate profile)':'Số giám khảo chạy song song từ CLI này (mỗi giám khảo dùng một hồ sơ riêng)',
 'Select at least two builders. Failover profiles back up a builder and do not count as peers.':'Chọn ít nhất hai thành viên xây dựng. Hồ sơ dự phòng không được tính là thành viên riêng.',
 'Each profile can serve one role. Add a failover slot or free this profile first.':'Mỗi hồ sơ chỉ đảm nhiệm một vai trò. Hãy thêm hồ sơ dự phòng hoặc bỏ vai trò hiện tại.',
 'Keep one profile for each selected role, or turn off the role above.':'Giữ một hồ sơ cho mỗi vai trò đã chọn hoặc bỏ chọn vai trò ở trên.',
 'Assign another profile or turn off its role before removing this slot.':'Chọn hồ sơ khác hoặc bỏ chọn vai trò trước khi xóa hồ sơ này.',
 'Shared profiles were separated in this draft. Import your home login for the main profile and sign in separately for each new slot.':'Các hồ sơ dùng chung đã được tách trong bản nháp. Nhập phiên đăng nhập chính rồi đăng nhập riêng từng hồ sơ mới.',
 '1. Open':'1. Mở','2. Enter one-time code:':'2. Nhập mã dùng một lần:','Importing $HOME OAuth session(s)…':'Đang nhập phiên OAuth từ $HOME…',
 'Starting Codex Device Login…':'Đang đăng nhập Codex bằng thiết bị…','Complete sign-in in your browser using the verification link and one-time code below.':'Hoàn tất đăng nhập trong trình duyệt bằng liên kết và mã dùng một lần bên dưới.',
 'Applies the roster in memory. No config file is attached.':'Áp dụng danh sách trong bộ nhớ. Chưa liên kết tệp cấu hình.',
 'CLI not on PATH':'Không tìm thấy CLI trên PATH','Profile ready':'Hồ sơ sẵn sàng','Demo round started. No AI connected.':'Đã bắt đầu vòng mô phỏng. Chưa kết nối AI.',
 'Instruction sent.':'Đã gửi chỉ dẫn.','Note saved. No builders started.':'Đã lưu ghi chú. Nhóm chưa bắt đầu chạy.',
 'Score out of 100':'Điểm trên thang 100','Send a note to start the board.':'Gửi ghi chú đầu tiên lên bảng tin.',
 'File':'Tệp','Capabilities and tools':'Khả năng và công cụ','Capabilities':'Khả năng','Declared tools':'Công cụ đã khai báo','none declared':'Chưa khai báo','None':'Không có',

 'Demo chat · simulated replies':'Trò chuyện mô phỏng','idle':'nghỉ','Demo':'Mẫu',
 'Active project':'Dự án hiện tại','Connect AI (MCP)':'Kết nối AI (MCP)','Accounts & Roles':'Tài khoản & Vai trò',
 'Open Live App':'Mở ứng dụng','Demo only':'Chỉ mô phỏng','HUD idle':'Đang nghỉ','Ready to run':'Sẵn sàng','Sign in':'Đăng nhập','Accounts OK':'Đã đăng nhập',
 'Pause':'Tạm dừng','Resume':'Tiếp tục','Paused':'Đã tạm dừng','Running':'Đang chạy','Connecting':'Đang kết nối','Offline':'Mất kết nối',
 'Saved Projects':'Kho dự án','archived':'đã lưu','Current project':'Dự án hiện tại','Saved project':'Dự án đã lưu',
 'This project is running. Switching here waits for the current turn to finish.':'Dự án đang chạy. Nếu đổi tại đây, hệ thống sẽ đợi lượt hiện tại kết thúc.',
 'Separate boxes isolate project files and processes. They share AI account quotas.':'Mỗi hộp có tệp dự án và tiến trình riêng. Các hộp dùng chung hạn mức tài khoản AI.',
 'Stop, Archive & Switch Here':'Dừng, lưu và đổi tại đây','Keep Running & Open Separate Box':'Tiếp tục chạy và mở hộp riêng','Open Separate Box ↗':'Mở hộp riêng ↗',
 'Simulate Live':'Xem thử chạy sống','Stop simulation · Sample quota':'Dừng mô phỏng · Hạn mức mẫu',
 'WORKING':'ĐANG CHẠY','IDLE':'NGHỈ','COOLDOWN':'ĐANG CHỜ','429 · COOLDOWN':'429 · CHỜ HỒI','Cooling down':'Đang chờ','Vision':'Thị giác',
 'Unbound':'Chưa gán','Stop separate box':'Đóng hộp riêng','Separate box stopped.':'Đã đóng hộp riêng.',
 'Switch Project':'Đổi dự án','+ New Project':'+ Dự án mới','No archived projects':'Chưa có dự án lưu','Select saved project...':'Chọn dự án đã lưu...','Archived projects':'Dự án đã lưu',
 'Final Score':'Điểm tổng','Tools':'Công cụ','Builders':'Nhóm xây dựng','Merge & Git':'Hợp nhất & Git','Layer 1 Gate':'Kiểm tra tầng 1','Zone 2 Council':'Hội đồng vùng 2',
 'Re-run Judge':'Chấm lại','Run Layer 1 + Zone 2 Judge Council without running Zone 1 Builders':'Chỉ chạy Kiểm tra tầng 1 + Hội đồng Giám khảo Zone 2 (bỏ qua đội Builder Zone 1)',
 'Zone 2 Judge re-run started (Builders skipped).':'Đã chạy lại Hội đồng Giám khảo Zone 2 (bỏ qua đội Builder).','Demo Judge re-run started.':'Đã chạy lại vòng chấm mô phỏng.',
 'Action Needed':'Cần Bạn Hỗ Trợ','+ Attach Tool':'+ Gắn công cụ','Connect MCP':'Kết nối MCP',
 'Command Advisor':'Cố Vấn Điều Hành','AI reports':'Báo cáo AI','Read-only':'Chỉ đọc','Ask Advisor':'Hỏi cố vấn',
 'No advisor account is bound yet. Assign a CLI or AGY slot for web chat, or connect your own AI.':'Chưa gán tài khoản cho cố vấn. Chọn tài khoản CLI hoặc AGY để trò chuyện trên web, hoặc kết nối AI của bạn.',
 'Antigravity · Claude Code · Codex CLI · Cursor · Grok CLI · ChatGPT / Claude / Gemini with MCP':'Antigravity · Claude Code · Codex CLI · Cursor · Grok CLI · ChatGPT / Claude / Gemini qua MCP',
 'What should we check next?':'Tiếp theo nên kiểm tra gì?','Ask':'Hỏi','Send Plan → Team Board':'Gửi kế hoạch lên bảng nhóm','Product Preview':'Xem trước sản phẩm','No screenshots yet.':'Chưa có ảnh chụp.',
 'Live Board':'Bảng tin trực tiếp','Newest first':'Mới nhất trước','Oldest first':'Cũ nhất trước','Instruction for the team':'Chỉ dẫn cho nhóm','What should the team work on next?':'Tiếp theo nhóm nên làm gì?',
 'Note only':'Ghi chú','Send & Run':'Gửi và chạy','Workspace files':'Tệp dự án','No review yet. Run a round to see the verdict.':'Chưa có đánh giá. Hãy chạy một vòng để xem kết quả.',
 'Sample verdict':'Kết quả mẫu','PASS':'ĐẠT','FAIL':'KHÔNG ĐẠT','REVIEW':'XEM LẠI','Pending':'Đang chờ','Review skipped':'Đã bỏ qua đánh giá','Unavailable':'Không khả dụng',
 'Capabilities & Tools':'Khả năng & Công cụ','+ Attach Tool / Device':'+ Gắn công cụ / thiết bị','Refresh Capabilities':'Kiểm tra lại khả năng',
 'Plug in your device or local service, then ask Command Advisor or connect your own AI (Antigravity / Claude Code / Codex / Cursor / Grok / Web MCP) via MCP to wire and verify it in DarkBox.':'Cắm thiết bị hoặc khởi động dịch vụ cục bộ, rồi nhờ Cố Vấn Điều Hành hoặc kết nối AI của bạn (Antigravity / Claude Code / Codex / Cursor / Grok / Web MCP) qua MCP để thiết lập và kiểm tra trong DarkBox.',
 'Declared [[tools]], host PATH toolchains, and $EVO_ARSENAL bin/ are three separate counts. Online means that tool\'s check passed.':'Công cụ đã khai báo, bộ công cụ trên PATH và $EVO_ARSENAL bin/ được đếm riêng. Trực tuyến nghĩa là kiểm tra thành công.',
 'Team & Arsenal':'Nhóm & Kho công cụ','Remove':'Gỡ','online':'trực tuyến','offline':'ngoại tuyến','No custom tools configured.':'Chưa cấu hình công cụ riêng.',
 'New project':'Dự án mới','Your current workspace will be archived. Switch back at any time.':'Dự án hiện tại sẽ được lưu. Bạn có thể quay lại bất cứ lúc nào.','Project name':'Tên dự án','Import existing folder or GitHub URL (optional)':'Nhập thư mục có sẵn hoặc link GitHub (tùy chọn)','/path/to/repo or https://github.com/org/repo.git':'/duong/dan/du-an hoặc https://github.com/org/repo.git','Skips .env secrets, symlinks, node_modules, .venv and target/ automatically. Preserves existing PROJECT_BRAIN.md and Git history.':'Tự động bỏ qua file bí mật .env, symlink, node_modules, .venv và target/. Giữ nguyên PROJECT_BRAIN.md và lịch sử Git có sẵn.','Test / verify command (optional — auto-detected if blank)':'Lệnh kiểm thử (tùy chọn — bỏ trống sẽ tự nhận diện)','Auto-detect (unittest, pytest, npm test, cargo test, go test)':'Tự nhận diện (unittest, pytest, npm test, cargo test, go test)','Project imported.':'Đã nhập dự án có sẵn.','Importing projects is disabled in demo mode.':'Chế độ mô phỏng không hỗ trợ nhập dự án.','Initial goal (optional, starts a run)':'Mục tiêu ban đầu (nếu nhập sẽ bắt đầu chạy)','Cancel':'Hủy','Create project':'Tạo dự án','Close':'Đóng',
 'Only connect trusted clients. They can control projects, start runs and inspect screenshots.':'Chỉ kết nối ứng dụng đáng tin cậy. Ứng dụng có thể điều khiển dự án, chạy tác vụ và xem ảnh chụp.',
 'Local stdio':'stdio cục bộ','Remote HTTP':'HTTP từ xa','Run from the project directory in Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI.':'Chạy từ thư mục dự án trong Antigravity, Claude Code, Cursor, Codex CLI hoặc Grok CLI.',
 'Use a trusted HTTPS endpoint for Web AI. Replace localhost with your reachable server address.':'Dùng HTTPS đáng tin cậy cho AI trên web. Thay localhost bằng địa chỉ máy chủ có thể truy cập.',
 'Bearer token':'Mã Bearer','Paste token':'Dán mã','Reveal':'Hiện','Hide':'Ẩn','Copy token':'Sao chép mã','Copy MCP Config':'Sao chép cấu hình MCP','Copied':'Đã sao chép','Copy manually':'Sao chép thủ công',
 'Name':'Tên','Kind':'Loại','Endpoint':'Địa chỉ kết nối','URL or device path':'URL hoặc đường dẫn thiết bị','Description':'Mô tả','Check command':'Lệnh kiểm tra','Executable and arguments':'Tên chương trình và tham số','Usage hint':'Hướng dẫn sử dụng','How should builders use this tool?':'Nhóm nên dùng công cụ này thế nào?',
 'Environment overrides':'Tùy chỉnh môi trường','Use one entry per line. Only grant access to trusted devices and paths.':'Mỗi dòng một mục. Chỉ cấp quyền cho thiết bị và đường dẫn đáng tin cậy.','Ports':'Cổng','Hosts':'Máy chủ','Mounts':'Thư mục gắn kết','Devices':'Thiết bị','Default':'Mặc định','On':'Bật','Off':'Tắt','Attach tool':'Gắn công cụ',
 'No Advisor':'Không dùng cố vấn','Advisor':'Cố vấn','Judge':'Giám khảo','Builder':'Xây dựng','Zone 1':'Vùng 1','Zone 2':'Vùng 2','Team':'','Command':'','Loading…':'Đang tải…','1-Click $HOME OAuth Import':'Nhập OAuth từ $HOME',
 'Copies only vendor OAuth files into':'Chỉ sao chép tệp OAuth của nhà cung cấp vào','— never touches':'— không đụng đến','or':'hoặc','Import $HOME Login':'Nhập đăng nhập $HOME','Refresh Status':'Cập nhật trạng thái','Demo · nothing written':'Mô phỏng · không ghi tệp','Live config':'Cấu hình thật','Memory only':'Trong bộ nhớ',
 'Preview only':'Xem thử','Save Roles to foundry.toml':'Lưu vai trò vào foundry.toml','Apply in Memory':'Áp dụng trong bộ nhớ','Demo only. foundry.toml is not written.':'Chế độ mô phỏng. Không ghi vào foundry.toml.',
 'Interactive preview: test role assignments and connect actions safely without touching host files.':'Thử gán vai trò và kết nối mà không thay đổi tệp trên máy chủ.',
 'Connected':'Đã kết nối','Not logged in':'Chưa đăng nhập','Slots:':'Hồ sơ:','+ Add Failover Slot':'+ Thêm hồ sơ dự phòng','Import $HOME':'Nhập $HOME','Terminal login:':'Đăng nhập ở terminal:','Device Login':'Đăng nhập thiết bị','Re-login':'Đăng nhập lại','Copy login':'Chép lệnh','Copy':'Sao chép','Logged in':'Đã đăng nhập','Failed':'Thất bại','Waiting for browser login…':'Chờ đăng nhập trên trình duyệt…','Copy Code':'Sao chép mã','No profiles selected':'Chưa chọn hồ sơ',
 'Tool attached':'Đã gắn công cụ','Capabilities refreshed':'Đã kiểm tra lại','Note saved.':'Đã lưu ghi chú.','Plan added to the team board.':'Đã gửi kế hoạch lên bảng nhóm.','Reading the board…':'Đang đọc bảng tin…','No reply received.':'Chưa nhận được phản hồi.'
};
function tr(s){
  if(document.documentElement.lang!=='vi')return s;
  return vi[s]??s.replace(/^Manage all 5 CLIs \((.+) builders · (.+) judges\) without hand-editing foundry.toml\.$/,'Quản lý 5 CLI (xây dựng trên $1 · đánh giá trên $2) mà không cần sửa tay foundry.toml.')
    .replace(/^Unsupported (extra_\w+)\. Configure trusted exceptions in foundry\.toml\.$/,'Không hỗ trợ giá trị $1 này. Cấu hình ngoại lệ đáng tin cậy trong foundry.toml.')
    .replace(/^Invalid (kind|description|usage_hint|endpoint|check_cmd)\.$/,'Trường $1 không hợp lệ.')
    .replace(/^DarkBox Foundry requires at least (\d+) CLI slots .*?\(found (\d+)\).*$/,'Cần ít nhất $1 tài khoản CLI cho nhóm xây dựng, hiện có $2. Mở Tài khoản & Vai trò để thêm thành viên hoặc chạy foundry demo để xem thử.')
    .replace(/^HUD is up\. (\d+\/\d+) roster roles are logged in and ready to run\.$/,'Đã đăng nhập $1 vai trò. Sẵn sàng chạy.')
    .replace(/^HUD is up\. (\d+\/\d+) roster roles are logged in\. Sign in under Accounts & Roles before starting a round\.$/,'Đã đăng nhập $1 vai trò. Mở Tài khoản & Vai trò để đăng nhập trước khi chạy.')
    .replace(/^Gate verdict\b/,'Kết quả kiểm tra').replace(/^(Kết quả kiểm tra — )?Round (\d+)/,'$1Vòng $2').replace(/^Operator note\b/,'Ghi chú của người điều hành')
    .replace(/^Review /,'Xem lại ').replace(/^Council pending/,'Đang chờ hội đồng')
    .replace(/No tests discovered$/,'Không tìm thấy bài kiểm tra').replace(/No verification command$/,'Chưa đặt lệnh kiểm tra').replace(/Verification exit (-?\d+)$/,'Mã thoát kiểm tra $1')
    .replace(/^Failover role for /,'Vai trò dự phòng cho ').replace(/^Remove slot /,'Xóa hồ sơ ')
    .replace(/^Add parallel builder for /,'Thêm agent xây dựng song song cho ').replace(/^Decrease parallel builders for /,'Giảm agent xây dựng song song cho ')
    .replace(/^Add parallel judge for /,'Thêm giám khảo song song cho ').replace(/^Decrease parallel judges for /,'Giảm giám khảo song song cho ')
    .replace(/^Select at least (\d+) separate (\w+) profiles to run (\d+) parallel (builder|judge)s\.$/,'Chọn ít nhất $1 hồ sơ $2 riêng để chạy $3 $4 song song.')
    .replace(/^Each profile can serve one role: moved (.+) from (.+) to (.+)\.$/,'Mỗi hồ sơ một vai trò: đã chuyển $1 từ $2 sang $3.')
    .replace(/^Each profile can serve one role: moved (.+) to (.+) \((.+) now serves (.+)\)\.$/,'Mỗi hồ sơ một vai trò: đã chuyển $1 sang $2 ($3 nhận vai $4).')
    .replace(/^Each profile can serve one role: swapped (.+) \((.+)\) and (.+) \((.+)\)\.$/,'Mỗi hồ sơ một vai trò: đã hoán đổi $1 ($2) và $3 ($4).')
    .replace(/^Each profile can serve one role: moved (.+) to (.+)\.$/,'Mỗi hồ sơ một vai trò: đã chuyển $1 sang $2.')
    .replace(/^Moved (.+) to (.+) so (.+) is now unassigned\.$/,'Đã chuyển $1 sang $2; $3 hiện không gán vai trò.')
    .replace(/^Turned off (.+) because its last profile was unassigned\.$/,'Đã tắt vai trò $1 do bỏ gán hồ sơ cuối cùng.')
    .replace(/^Run Codex Device Login for /,'Đăng nhập thiết bị Codex cho ')
    .replace(/^Copy isolated terminal login command for /,'Sao chép lệnh đăng nhập riêng cho ')
    .replace(/^Device Login for /,'Đăng nhập thiết bị cho ')
    .replace(/^Copy login command for /,'Sao chép lệnh đăng nhập cho ')
    .replace(/^Copied login command for /,'Đã sao chép lệnh đăng nhập cho ')
    .replace(/^Builder for /,'Xây dựng với ').replace(/^Judge for /,'Giám khảo với ').replace(/^Advisor for /,'Cố vấn với ')
    .replace(/^Device login exited with status (.+)\.$/,'Đăng nhập thiết bị kết thúc với mã $1.').replace(/^Device login error /,'Lỗi đăng nhập thiết bị ')
    .replace(/^Failed to load accounts: /,'Không tải được tài khoản: ').replace(/CLI not on PATH · /,'Không tìm thấy CLI trên PATH · ').replace(/\$HOME session/,'Phiên $HOME')
    .replace(/^Saved roles to (.+) and reloaded live roster\.$/,'Đã lưu vai trò vào $1 và cập nhật danh sách.')
    .replace(/^Imported OAuth session\(s\) for (.+) into isolated profiles\.$/,'Đã nhập phiên OAuth của $1 vào hồ sơ riêng.')
    .replace(/^Writes (.+) and reloads the roster\.$/,'Ghi $1 và tải lại danh sách.')
    .replace(/^Codex Device Login/,'Đăng nhập thiết bị Codex')
    .replace(/^Slot (\d+\/\d+)/,'Hồ sơ $1').replace(/ failovers?\b/,' lần chuyển')
    .replace(/^(\d+) rounds$/,'$1 vòng').replace(/^(\d+) of (\d+) approved$/,'$1/$2 đồng ý')
    .replace(/^Layer 1 · (.*)Council · /,'Tầng 1 · $1Hội đồng · ').replace(/^Pass /,'Đạt ').replace(/^Fail /,'Không đạt ')
    .replace(/^Declared tools · None$/,'Chưa khai báo công cụ').replace(/^Declared tools · /,'Đã khai báo · ').replace(/ online$/,' trực tuyến').replace(/ toolchains found on the host PATH$/,' bộ công cụ trên PATH của máy chủ')
    .replace(/^(\d+) listed$/,'$1 tệp').replace(/^Show all (\d+) messages \((\d+) older\)$/,'Xem cả $1 tin ($2 tin cũ)').replace(/^Show latest (\d+) messages$/,'Xem $1 tin mới nhất')
    .replace(/^CLI (\d+) of /,'CLI $1 / ').replace(/^Selected: (\d+) builders? · (\d+) judges? · Advisor: /,'Đã chọn $1 xây dựng · $2 giám khảo · Cố vấn: ').replace(/Cố vấn: None$/,'Cố vấn: Không có').replace(/ selected profiles with login$/,' hồ sơ đã đăng nhập')
    .replace(/ isolated profiles?/g,' hồ sơ riêng').replace(/^Judges \(/,'Giám khảo (').replace(/^Builders \(/,'Nhóm xây dựng (')
    .replace(/ · Slot (\d+\/\d+) · /,' · Hồ sơ $1 · ').replace(/ · Cooling down · /,' · Đang chờ · ').replace(/ · Read-only/,' · Chỉ đọc').replace(/ · Builder$/,' · Xây dựng').replace(/ · Vision$/,' · Thị giác');
}
// Preserve source strings for switching back, without replacing nodes or losing form state.
const originals=new WeakMap();
function translateNode(node){
  const el=node.nodeType===3?node.parentElement:node;
  if(!el||!el.closest||el.closest('script,style,code,pre,svg,time,#foundryName,#runSelect option:not([value=""]),#boardPane .msg,#answer,#filesBox,#galleryBox a,.judge .sub,#mcpCode,#modalTitle,#actionList,.tool b,.tool p,#chainBox,#arsenalDetail,.role-card:not(.advisor-card) .role-top b,.vendor-row,#switchCurrent,#switchTarget,#separateBoxes small'))return;
  // Preserve profile paths even if they happen to match a translated word.
  if(node.nodeType===3 && el.closest('.slot-pill'))return;
  const saved=originals.get(node)||{};
  for(const key of node.nodeType===3?['text']:['placeholder','aria-label','data-position','title']){
    const value=key==='text'?node.nodeValue:el.getAttribute(key);
    if(!value && !(value==='' && saved[key]?.last===''))continue;
    const source=saved[key]?.last===value?saved[key].source:value;
    const last=source.replace(/\S(?:[\s\S]*\S)?/,tr);
    saved[key]={source,last};
    if(last!==value){
      if(key==='text')node.nodeValue=last;
      else el.setAttribute(key,last);
    }
  }
  originals.set(node,saved);
}
function translateTree(root){
  translateNode(root);
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT|NodeFilter.SHOW_ELEMENT);
  while(walker.nextNode())translateNode(walker.currentNode);
}
function applyLanguage(lang){
  if(document.documentElement.lang===lang)return;
  document.documentElement.lang=lang;
  for(const code of ['en','vi'])$(code).setAttribute('aria-pressed',String(lang===code));
  translateTree(document.body);
  flash(document.querySelector('main'));
}
new MutationObserver(records=>{
  if(document.documentElement.lang==='vi')for(const record of records){
    for(const node of record.addedNodes)translateTree(node);
  }
}).observe(document.body,{subtree:true,childList:true});
refresh();
setInterval(refresh,2000);
</script>
</body>
</html>
"""

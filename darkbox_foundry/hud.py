"""Self-contained HUD assets for offline and wheel installs."""

HUD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DarkBox Foundry • Live HUD</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 36 36'%3E%3Cpath fill='%23ff6b2c' d='M2 5h32l-5 7H7zM8 15h20l-5 7h-2v9h-6v-9h-2z'/%3E%3C/svg%3E">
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
.wrap{width:100%;max-width:2560px;margin:0 auto;padding:0 clamp(16px,1.4vw,28px)}
.flex,.spread,.brand{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.spread{justify-content:space-between}
header{border-bottom:1px solid var(--line);background:#141517}
.capbar{display:none;gap:6px;flex-wrap:wrap;align-items:center;padding:8px clamp(16px,1.4vw,28px);border-bottom:1px solid var(--line);background:#131416}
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
#review,#capabilities,#agents{scroll-margin-top:12px}
#runSelect{max-width:185px;background:var(--panel)}
.grid{display:grid;grid-template-columns:minmax(0,1.32fr) minmax(0,1fr);gap:20px;align-items:start;padding-bottom:30px}
.stack{display:grid;gap:18px}
section,dialog{background:var(--panel);border:1px solid var(--line);border-radius:14px;color:inherit}
.head{padding:16px 20px;border-bottom:1px solid var(--line);min-height:58px}
.pad{padding:18px 20px}
.ghost{background:#181a21;border-color:#525766;color:#dfe2ea;min-height:32px;padding:0 11px}
.ghost:hover:not(:disabled){border-color:var(--accent);background:#282c36;color:var(--text)}
#draftWarning{margin:0 0 10px;color:#ffbf65;font-size:14px;line-height:1.45}
#noteBtn{min-height:38px;padding:0 12px}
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
#galleryBox img{width:120px;max-width:100%;height:76px;object-fit:contain;background:#0b0d12;border-radius:6px;margin-bottom:10px}
dialog{width:min(470px,94vw);padding:20px;max-height:90vh}
dialog::backdrop{background:#060810c9}
dialog label{display:block;margin:15px 0 6px}
dialog form>.flex{justify-content:end;margin-top:18px}
#fileModal{width:min(920px,94vw)}
#accountsBtn{min-height:32px;border-color:#727375;background:#222325;color:#eaebed}
#accountsBtn:hover{background:#2f3032;border-color:var(--accent)}
#accountsModal{width:min(1120px,96vw);padding:0;overflow:hidden}
#accountsModal .acc-wrap{display:flex;flex-direction:column;max-height:min(88vh,90dvh);overflow:hidden}
#accountsModal .acc-head,#accountsModal .acc-foot{flex:none;padding:16px 20px;border-bottom:1px solid var(--line);background:#151618}
#accountsModal .acc-foot{border-bottom:none;border-top:1px solid var(--line);position:relative;z-index:3}
#accountsModal .acc-body{flex:1 1 auto;min-height:0;padding:16px 20px;overflow:auto;display:grid;gap:14px}
#accountsModal label{display:inline-flex;align-items:center;gap:7px;margin:0;cursor:pointer;font-size:13px;color:var(--text)}
#accountsModal input[type="checkbox"],#accountsModal input[type="radio"]{appearance:none;-webkit-appearance:none;width:18px;height:18px;min-height:18px;padding:0;display:inline-block;cursor:pointer;flex:none;border:2px solid #8c92a4;background:#0f1116;border-radius:4px}
#accountsModal input[type="radio"]{border-radius:50%}
#accountsModal input[type="checkbox"]:checked{border-color:#fcd34d;background:#f59e0b url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Cpath fill='none' stroke='%23140c03' stroke-width='2.8' stroke-linecap='round' stroke-linejoin='round' d='M3 8.5l3.2 3.2L13 4.8'/%3E%3C/svg%3E") center/13px 13px no-repeat;box-shadow:0 0 0 1px rgba(245,158,11,.35)}
#accountsModal input[type="radio"]:checked{border-color:#fff;background:radial-gradient(circle at center,#222325 0 4px,#d6d7d9 5px)}
#accountsModal input:disabled{cursor:default;opacity:.5}
#accountsModal input[type="radio"]:disabled{opacity:.42;border-color:#686c75;background:#1b1d22}
#accountsModal label{white-space:nowrap}
#accountsModal label[hidden]{display:none}
#accountsModal .acc-foot label{padding:4px 9px;border:1px solid var(--line);border-radius:6px}
#accountsModal .acc-foot p{margin:0 0 6px}
#accountsModal #profileStatus{font-size:13px}
#accountsModal #saveHint{font-size:12px}
#accountsSummary{font-size:13px;line-height:1.4}
.no-advisor-opt{padding:4px 9px;border-radius:6px;border:1px solid #404452;background:#1b1d24}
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
.slot-pill .warn{color:#fbbf24}
.slot-pill.slot-exhausted{border-color:#991b1b;background:#261216}
.slot-pill.slot-low{border-color:#854d0e;background:#21190c}
.slot-q{flex:none;white-space:nowrap;font:700 11px/1.15 var(--mono);padding:2px 6px;border-radius:4px}
.slot-q.bad{color:#fecaca;background:#450a0a;border:1px solid #b91c1c}
.slot-q.warn{color:#fde68a;background:#36240c;border:1px solid #a16207}
.slot-q.ok{color:#86efac;background:#0d261d;border:1px solid #1f4d3b}
#accountsQuotaAlert{margin:0;padding:8px 11px;border-radius:8px;border:1px solid #991b1b;border-left:4px solid #ef4444;background:#291216;color:#fecaca;font-size:12.5px;line-height:1.45}
#startRunBtn{background:linear-gradient(180deg,#10b981,#059669);border-color:#34d399;color:#041c13;font-weight:700;display:inline-flex;align-items:center;gap:6px}
#startRunBtn:hover:not(:disabled){background:linear-gradient(180deg,#34d399,#10b981);border-color:#6ee7b7;color:#02140d}
#startRunBtn:disabled{background:#182420;border-color:#264037;color:#6b8f82}
.upload-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:6px 0}
.upload-chip{display:inline-flex;align-items:center;gap:6px;padding:4px 8px;border-radius:6px;border:1px solid #354963;background:#121824;color:#bae6fd;font:12px/1.2 var(--mono)}
.upload-chip button{min-height:0;padding:0 4px;border:0;background:transparent;color:#94a3b8;font-size:14px}
.upload-chip button:hover{color:#f87171;background:transparent}
.upload-chip.bad{color:var(--red);border-color:var(--red)}
.chk-inline{display:flex;align-items:center;gap:8px;margin-top:8px;font-size:13px;color:#cbd5e1;cursor:pointer}
.chk-inline input{width:15px;height:15px;margin:0;accent-color:var(--amber)}
.slot-row{display:flex;align-items:center;gap:8px;flex-wrap:nowrap;width:100%;min-width:0}
.slot-row .slot-pill{flex:1 1 0;min-width:0}
.slot-pair{color:#fbd498;font:600 12px/1.4 var(--sans);max-width:24%;overflow-wrap:anywhere}
@media(max-width:960px){
 .slot-row:has(.slot-pair){flex-wrap:wrap}
 .slot-pair{max-width:100%;flex-basis:100%;order:1}
}
.slot-actions{display:inline-flex;align-items:center;gap:8px;flex:none;white-space:nowrap}
.slot-actions .slot-login{min-width:92px;text-align:center}
.slot-rm{min-height:30px;min-width:28px;padding:0 7px;border:1px solid #3f4656;background:#181a20;color:#9aa3b4;font-size:15px;line-height:1}
.slot-rm:hover:not(:disabled){border-color:#ef4444;color:#fca5a5;background:#341319}
.slot-role-select{min-height:30px;min-width:168px;padding:4px 8px;border-radius:6px;border:1px solid #3f4656;background:#181a20;color:#cbd5e1;font:600 12.5px/1.2 var(--sans);cursor:pointer}
.slot-role-select[data-kind="builder_primary"]{border-color:#f59e0b;background:#2b1e0a;color:#fde68a}
.slot-role-select[data-kind="builder_backup"]{border-color:#925810;border-style:dashed;background:#1d160b;color:#f3c478}
.slot-role-select[data-kind="judge_primary"]{border-color:#10b981;background:#0a2c21;color:#6ee7b7}
.slot-role-select[data-kind="judge_backup"]{border-color:#15785a;border-style:dashed;background:#091f18;color:#a7f3d0}
.slot-role-select[data-kind="advisor"],.slot-role-select[data-kind="advisor_backup"]{border-color:#6366f1;background:#1b1f3f;color:#fde68a}
.acc-guide{margin:0;padding:8px 11px;border-radius:8px;border:1px solid #2b3242;background:#141720;color:#cbd5e1;font-size:12.5px;line-height:1.45}
.acc-runtime{padding:8px 12px;border-radius:10px;border:1px solid var(--line);background:var(--sink)}
.acc-runtime summary{font-weight:600;font-size:13px;color:var(--accent);display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;cursor:pointer}
.acc-runtime-grid{display:grid;gap:9px;margin-top:9px;padding-top:9px;border-top:1px solid var(--line)}
.acc-runtime-row{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.acc-runtime-row select{min-height:30px;padding:3px 8px;font-size:12.5px}
.acc-warn-row{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.slot-pill button{min-height:0;padding:0 5px;border:none;background:transparent;color:var(--muted);font-size:14px;flex:none}
.slot-pill button:hover{color:var(--red);background:transparent}
.acc-actions{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.acc-cmd{display:block;width:100%;min-width:0;color:#edeef0;overflow-wrap:anywhere}
.acc-cmd code,.acc-actions code{white-space:pre-wrap;overflow-wrap:anywhere}
.acc-actions [data-import-one]{white-space:normal;overflow-wrap:anywhere;min-width:0}
#accountsModal .no-advisor-opt:has(:disabled){display:none}
.acc-mini{min-height:30px;padding:0 10px;font-size:12px}
.slot-login,.slot-clone{min-height:26px;padding:0 9px;font-size:12px}
.slot-clone{border-color:#4b5568;color:#dbe4f3}
.device-box{width:100%;min-width:0;padding:12px 14px;margin:2px 0 4px;border-radius:10px;border:1px solid #606163;border-left:3px solid var(--amber);background:#181a1f;display:grid;gap:8px}
.device-box.done{border-left-color:var(--mint);background:#11221d}
.device-box.failed{border-left-color:#ef4444;background:#261317}
.device-box a{color:var(--mint);font-weight:700;word-break:break-all}
.device-box-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.device-box-head b{flex:1 1 0;min-width:0;overflow-wrap:anywhere}
.device-box-actions{display:inline-flex;align-items:center;gap:6px}
.device-code{display:inline-flex;align-items:center;gap:10px;flex-wrap:wrap;min-width:0;max-width:100%}
.device-cmd-block{display:grid;gap:4px;min-width:0;max-width:100%}
.device-cmd-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.device-box .acc-cmd code{display:block;line-height:1.32;padding:5px 7px;border-radius:6px;overflow-wrap:break-word;word-break:normal}
.device-code strong{font:700 20px/1.2 var(--mono);letter-spacing:2px;padding:6px 12px;border-radius:8px;background:#101113;border:1px solid #595a5c;color:#fff}
#gitDeviceBox .device-box-head b{flex:1 0 auto;min-width:max-content;white-space:nowrap;overflow-wrap:normal}
#gitDeviceBox .device-code{display:flex;flex-direction:column;align-items:flex-start;gap:6px}
#gitDeviceBox .device-code-row{display:inline-flex;align-items:center;gap:8px;flex-wrap:nowrap;max-width:100%}
.device-paste{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.device-paste input{flex:1 1 240px;min-width:0;min-height:32px;padding:5px 9px;font:12.5px var(--mono)}
.git-auth-row{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding-top:6px;border-top:1px solid rgba(148,163,184,.16)}
@media(max-width:460px){
 #accountsModal,#accountsModal .acc-wrap{max-height:90dvh}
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
 #accountsModal .acc-foot{display:grid;grid-template-columns:minmax(0,1fr);gap:3px;padding:6px 10px}
 #accountsModal .acc-foot .spread{gap:4px}
 #profileStatus,#saveHint{margin:0;font-size:11px;line-height:1.25}
 #accountsModal .acc-foot button{white-space:nowrap}
 #accountsModal .acc-head button,#accountsModal .acc-foot button{min-height:32px;padding:0 8px;font-size:12px}
 #accountsModal label{font-size:12px;gap:5px;min-height:26px}
 .acc-card{padding:10px;gap:8px}
 .acc-roles,.slot-row{gap:6px 10px;flex-wrap:wrap}
 .acc-roles{padding:5px 8px}
 .slot-row .slot-pill{flex:1 1 100%;width:100%}
 .slot-actions{flex-wrap:wrap;width:100%;gap:6px 10px}
 .device-box{padding:8px 10px;gap:5px}
 .device-box-head b,#gitDeviceBox .device-box-head b{flex-basis:100%}
 .device-box-actions{width:100%;justify-content:space-between}
 .device-box.manual-box{padding:7px 8px;gap:4px}
 .device-box.manual-box .device-box-head{flex-wrap:nowrap;align-items:flex-start}
 .device-box.manual-box .device-box-head b{flex:1 1 auto;flex-basis:auto}
 .device-box.manual-box .device-box-actions{width:auto;flex:none}
 .device-box.manual-box .acc-cmd code{line-height:1.22;padding:3px 5px}
 .device-box p.sub{margin:0;font-size:12px;line-height:1.25}
 .device-code{gap:4px}
 .device-code .acc-mini{min-height:28px;padding:0 8px}
 .device-cmd-block{gap:3px}
 .device-box .acc-cmd code{line-height:1.25;padding:3px 4px}
}
@media(max-width:375px){
 #accountsModal .acc-foot .spread{grid-template-columns:1fr}
 #accountsModal .acc-foot .spread>div:last-child{justify-self:stretch;justify-content:space-between}
}
pre{white-space:pre-wrap;background:var(--sink);padding:14px;border-radius:6px;max-height:65vh;overflow:auto}
#notice{position:relative;z-index:20;margin:10px 0 0;width:100%;display:flex;align-items:center;justify-content:space-between;gap:10px;background:#1e2430;color:#f8fafc;border:1px solid #475569;border-radius:10px;padding:8px 10px 8px 14px;box-shadow:0 4px 16px rgba(0,0,0,.35);font-size:13.5px;line-height:1.4}
#notice[hidden],#notice:empty{display:none}
body:has(dialog[open]) #notice{display:none}
#notice .notice-text{flex:1 1 auto;min-width:0}
#notice .notice-close{flex:none;min-height:28px;min-width:28px;padding:0 7px;border-radius:6px;border:1px solid #64748b;background:#2b3445;color:#f8fafc;font-size:15px;line-height:1;cursor:pointer}
#notice .notice-close:hover{background:#3b465c;border-color:#94a3b8}
#councilBox>p.bad{margin-top:8px;padding:6px 10px;border-left:3px solid var(--fail);background:rgba(239,68,68,.09);border-radius:0 6px 6px 0}
#councilBox>p.p2-adv{margin-top:7px;padding:6px 10px;border-left:3px solid #38bdf8;background:rgba(56,189,248,.08);border-radius:0 6px 6px 0;color:#dbeafe;font-size:13.5px}
#councilBox .p2-tag{display:inline-block;font:700 10.5px/1.2 var(--mono);padding:1.5px 5px;margin-right:6px;border-radius:4px;border:1px solid #38bdf8;background:#0c2d42;color:#bae6fd;vertical-align:1px}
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
 dialog .sub,dialog small{font-size:13px;color:#b8bcc4;font-weight:400;line-height:1.42}
 #projectModal label{margin:8px 0 4px;font-size:13.5px}
 #projectModal #goal{min-height:44px}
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
.brief{align-items:start;grid-template-columns:minmax(0,1.32fr) minmax(0,1fr);gap:20px}
#pilot,#shots{padding:15px 20px}
#askBtn,#briefBtn{flex:none;white-space:nowrap}
#askBtn{min-width:68px}
#pilot form{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}
#pilot #question{flex:1 1 200px;min-width:0}
#pilotLabel{font-size:13px;color:var(--muted);margin-top:5px}
#answer{white-space:pre-wrap;margin:8px 0;max-height:130px;overflow-y:auto;font-size:13px;line-height:1.45}
.plan-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:6px}
.plan-actions:empty{display:none}
@media(max-width:520px){#pilot form{flex-wrap:wrap}#pilot #question{flex:1 1 100%}}
#shots{position:relative}
#shots.has-scroll::after{content:"";position:absolute;left:18px;right:26px;bottom:13px;height:28px;pointer-events:none;background:linear-gradient(to bottom,rgba(21,23,28,0),rgba(21,23,28,.92));border-radius:0 0 6px 6px;transition:opacity .18s}
#shots.has-scroll.at-bottom::after{opacity:0}
#galleryBox{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,254px),1fr));gap:9px 14px;margin-top:8px;max-height:175px;overflow-y:auto;scrollbar-width:thin;scrollbar-color:#7c8294 #12141b;padding-right:4px}
#shots.has-scroll #galleryBox{padding-bottom:14px}
#galleryBox::-webkit-scrollbar{width:7px}
#galleryBox::-webkit-scrollbar-track{background:#12141b;border-radius:999px}
#galleryBox::-webkit-scrollbar-thumb{background:#5c6378;border-radius:999px;border:1px solid #12141b}
#galleryBox::-webkit-scrollbar-thumb:hover{background:#ffb34d}
#galleryBox a{min-width:0;padding:2px;border-radius:6px}
#galleryBox a:hover,#galleryBox a:focus-visible{background:#ffffff0e;outline-offset:-2px}
#galleryBox span{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;overflow-wrap:anywhere;max-width:100%}
#shotCount{font:12px var(--mono);color:var(--muted);margin-left:auto;white-space:nowrap}
#shots.has-scroll #shotCount{color:#fcd34d;background:#261d12;border:1px solid #6b4c24;padding:2px 8px;border-radius:999px;font:600 11.5px/1.3 var(--mono)}
#shots.has-scroll #shotCount::after{content:" ↓"}
#rolesNotice,#runWarning{padding:9px 12px;margin-bottom:12px;border-left:3px solid var(--copper);background:#2b2119;color:#ffd8ad}
#galleryBox img{width:clamp(120px,7vw,145px);height:76px;display:block;flex:none;margin:0}
#galleryBox a{display:flex;gap:10px;align-items:center;text-decoration:none;color:var(--muted)}
.project{padding:14px 0}
@media(max-width:820px){
 #pipeline{grid-template-columns:repeat(2,1fr);gap:6px}
 #pipeline div{padding:7px 9px;font-size:13px}
 #agents{grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}
 #agents div{padding:7px}
 .brief,.grid{display:contents}
 #pilot,#shots{padding:10px 12px}
 #shots.has-scroll::after{left:12px;right:20px;bottom:10px}
 #galleryBox{grid-template-columns:repeat(auto-fit,minmax(min(100%,135px),1fr))}
 #galleryBox a{width:100%;flex-direction:column;gap:6px;align-items:start}
 #galleryBox img{width:100%}
 main.wrap{display:flex;flex-direction:column;padding-bottom:16px}
 main section{margin-bottom:12px}
 #shots{order:1}
 #quotaNotice,#agents,#review{order:2}
 body.has-benched #quotaNotice,body.has-benched #agents{order:0}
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
#judgeBtn{border-color:#e59732;background:linear-gradient(180deg,#473015,#2d1e0d);color:#ffe0a8;font-weight:700;padding:5px 12px;box-shadow:inset 0 1px #ffd49133,0 2px 8px #0005}
#judgeBtn:hover:not(:disabled){border-color:#ffb84d;background:linear-gradient(180deg,#5c3d1a,#3c2810);color:#fff4dc;box-shadow:0 0 14px #f59e0b50}
#briefBtn{border-color:#38bdf8;background:linear-gradient(180deg,#16384a,#0f2633);color:#bae6fd;font-weight:700;padding:0 14px;box-shadow:inset 0 1px #7dd3fc26,0 2px 8px #0004}
#briefBtn:hover:not(:disabled){border-color:#7dd3fc;background:linear-gradient(180deg,#1d4c63,#143445);color:#e0f2fe;box-shadow:0 0 12px #38bdf840}
#briefBtn:disabled{color:#8fa3b0;background:#161c21;border-color:#38444d;box-shadow:none}
#lang{display:flex;border-radius:6px;border:1px solid #66686b;padding:2px;background:var(--sink)}
#lang button{font:700 12px var(--mono);padding:0 8px;min-height:27px;border:0;border-radius:4px;background:none;color:var(--muted)}
#lang button[aria-pressed=true],button[aria-pressed=true],button[aria-pressed=true]:hover:not(:disabled){background:var(--amber);color:#15100a}
.project{position:relative;isolation:isolate;padding:22px 0}
#forge{position:absolute;left:24%;height:100%;width:42%;z-index:-1;mask-image:linear-gradient(90deg,transparent,#000 23%,#000 76%,transparent);pointer-events:none}
.kicker{display:flex;align-items:center;gap:9px;font:700 11px var(--mono);letter-spacing:1.8px;color:var(--accent);text-transform:uppercase;margin-bottom:5px}
.hatch{width:27px;height:10px;background:repeating-linear-gradient(118deg,var(--amber) 0 3px,transparent 3px 6px)}
h1{font-size:34px;letter-spacing:-1.2px;text-shadow:0 2px 6px #000}
h2{font-size:17px;letter-spacing:-.35px}
section,dialog{border-radius:11px;border-color:#3a3e48;box-shadow:inset 0 1px rgba(255,255,255,.07),0 8px 22px rgba(0,0,0,.32)}
section:hover{border-color:#5a6070}
.head{background:linear-gradient(100deg,#1d212b,#15171e 72%,transparent);border-radius:11px 11px 0 0}
#pipeline{gap:0;border:1px solid #474c58;border-radius:9px;background:#161920;margin-bottom:10px;overflow:hidden;box-shadow:inset 0 1px rgba(255,255,255,.05)}
#pipeline div{display:flex;gap:12px;align-items:center;position:relative;border:0;background:transparent;padding:13px 24px;transition:background .25s,color .25s,opacity .25s}
#pipeline span{font:700 13px var(--mono);color:var(--accent);border:1px solid #8a5d2c;background:#302317;border-radius:5px;padding:4px 6px;flex-shrink:0}
#pipeline div:not(:last-child):after{content:"";position:absolute;right:0;width:15px;height:15px;transform:rotate(45deg);border:solid #737477;border-width:1px 1px 0 0;transition:border-color .25s}
#pipeline div.active{background:linear-gradient(105deg,#4f3116,#2c1e12 55%,#4f3116);background-size:200% 100%;animation:scanSweep 2.4s linear infinite;color:#ffe2b3;box-shadow:inset 0 0 22px #f59e0b22}
#pipeline div.active span{background:var(--amber);color:#15110b;border-color:#ffd48a;box-shadow:0 0 12px #f59e0b88}
#pipeline div.active b{color:#fff0d4}
#pipeline div.active:not(:last-child):after{border-color:#f59e0b}
#pipeline div.active:before{content:"";position:absolute;bottom:0;left:0;width:100%;height:3px;background:linear-gradient(90deg,var(--copper),#fff1c2,var(--amber),var(--copper));background-size:220%;animation:flow 1.3s linear infinite;box-shadow:0 0 10px #f59e0baa}
#pipeline .pipe-dot{width:8px;height:8px;border-radius:50%;background:#fbbf24;margin-left:auto;flex-shrink:0;box-shadow:0 0 0 0 #fbbf2499;animation:pulseRing 1.35s ease-out infinite}
#pipeline div.paused{background:linear-gradient(105deg,#251a45,#171426 55%,#251a45);color:#ede9fe;box-shadow:inset 0 0 20px rgba(139,92,246,.2)}
#pipeline div.paused span{background:#7c3aed;color:#f5f3ff;border-color:#c4b5fd;box-shadow:0 0 10px rgba(167,139,250,.48)}
#pipeline div.paused b{color:#f5f3ff}
#pipeline div.paused:not(:last-child):after{border-color:#a78bfa}
#pipeline div.paused:before{content:"";position:absolute;bottom:0;left:0;width:100%;height:3px;background:linear-gradient(90deg,#6d28d9,#ddd6fe,#8b5cf6);box-shadow:0 0 8px rgba(139,92,246,.55)}
#pipeline div.draining{background:linear-gradient(105deg,#10344b,#112030 55%,#10344b);background-size:200% 100%;animation:scanSweep 2.6s linear infinite,drainBreath 2.1s ease-in-out infinite;color:#e0f2fe;box-shadow:inset 0 0 22px rgba(56,189,248,.18)}
#pipeline div.draining span{background:#38bdf8;color:#081826;border-color:#bae6fd;box-shadow:0 0 12px rgba(56,189,248,.55)}
#pipeline div.draining b{color:#f0f9ff}
#pipeline div.draining:not(:last-child):after{border-color:#38bdf8}
#pipeline div.draining:before{content:"";position:absolute;bottom:0;left:0;width:100%;height:3px;background:linear-gradient(90deg,#0284c7,#e0f2fe,#38bdf8,#0284c7);background-size:220%;animation:flow 1.6s linear infinite;box-shadow:0 0 10px rgba(56,189,248,.65)}
#pipeline .pipe-stop{margin-left:auto;font:700 10.5px/1.2 var(--mono);padding:3px 8px;border-radius:999px;border:1px solid #38bdf8;background:#0c2d42;color:#bae6fd;white-space:nowrap}
@media(max-width:1250px){
 #pipeline div.paused{flex-wrap:wrap;align-content:center;row-gap:5px}
 #pipeline div.paused b{flex:1;min-width:0;overflow-wrap:anywhere}
 #pipeline div.paused .pipe-stop{margin-inline:0 auto;flex-basis:100%;text-align:center;white-space:normal;overflow-wrap:anywhere}
}
#pipeline .pipe-stop.pipe-paused{border-color:#a78bfa;background:#2e1d5c;color:#f5f3ff}
#pipeline div.dimmed{opacity:.38;filter:saturate(.35)}
#pipeline div.done{background:linear-gradient(105deg,#112620,#171c1d);color:#a7f3d0}
#pipeline div.done:not(:last-child):after{border-color:#287d61}
#pipeline .done span{color:var(--mint);background:#122f26;border-color:#287d61}
#pipeline .done:before{content:"";position:absolute;bottom:0;left:0;width:100%;height:2px;background:#10b98166}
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
#quotaNotice{margin-bottom:10px;padding:8px 12px;background:#231b13;border:1px solid #77502a;border-left:3px solid #ffb358;border-radius:6px;font-size:13px}
#quotaNotice>div:first-child{flex:1 1 420px;max-height:8em;overflow:auto}
#quotaNotice strong,#quotaNotice time,#quotaNotice svg{color:#ffca80}
#quotaNotice svg{vertical-align:-2px;margin-right:6px}
#quotaNotice time{font:600 13px var(--mono);font-variant-numeric:tabular-nums}
#quotaNotice button{min-height:32px;padding:0 9px}
@media(max-width:460px){
 #quotaNotice .flex{width:100%;gap:6px}
 #quotaNotice button{flex:1 1 auto;min-height:38px;padding:0 6px}
}
#actionList{white-space:pre-line}
#galleryBox img{border:1px solid #46484d}
#galleryBox a{font:13px var(--mono);color:var(--accent);max-width:100%}
#councilPill{font:700 13px var(--mono);letter-spacing:1px}
#councilPill:empty{display:none}
#councilPill.good{background:#12352b;border:1px solid #25684e}
#councilPill.bad{box-shadow:inset 0 -2px var(--fail)}
.points,.round-title,.score strong{font-family:var(--mono)}
.score svg{filter:drop-shadow(0 0 6px #10b9811c)}
.judge .sub{display:block;margin:2px 0 0;color:#c5c6c9}
dialog{border-color:#545559;box-shadow:0 25px 80px #000b}
dialog::backdrop{background:#060606bd;backdrop-filter:blur(5px)}
#mcpModal,#toolModal{width:min(560px,94vw)}
#mcpToken{flex:1 1 140px;min-width:0}
#mcpTokenHelp,.acc-runtime-note{font-size:12.5px;line-height:1.4;color:#bfc6d4;margin:6px 0 0}
.acc-runtime-note{color:#fcd34d;margin:0}
#mcpModal[open],#toolForm{display:flex;flex-direction:column;max-height:90dvh;overflow:hidden}
#mcpModal>*:not(pre),#toolForm>:not(.tool-body){flex:none}
#mcpCode{min-height:0;overflow:auto;overflow-wrap:anywhere;margin:12px 0}
#toolModal{padding:0;overflow:hidden}
#toolForm>.spread,#toolForm>.flex{margin:0;padding:12px 16px;background:#1c1f26}
#toolForm .tool-body{min-height:0;overflow:auto;padding:0 16px 12px;scroll-padding:12px}
#toolForm .pair{grid-template-columns:repeat(2,minmax(0,1fr))}
#toolForm details textarea{min-height:58px;font:13px var(--mono)}
#toolForm details p{margin:6px 0}
#toolForm #toolError:empty{display:none}
#toolForm #toolError{padding:6px 16px;margin:0}
#remoteAuth{margin-top:14px;border-top:1px solid var(--line);padding-top:12px}
#remoteAuth p,#projectAuth p{margin:6px 0 10px}
#operatorToken{min-width:0;flex:1 1 120px}
#operatorStatus{display:block;margin:6px 0}
#projectModal[open]{width:min(610px,94vw);max-height:min(92dvh,100%);margin:auto;padding:0;overflow:hidden;display:flex;flex-direction:column}
#projectForm{display:flex;flex-direction:column;min-height:0;max-height:inherit;margin:0}
#projectForm>.spread{flex:none;padding:12px 16px 0}
#projectForm .project-body{min-height:0;overflow:auto;padding:0 16px 8px}
#projectForm>#projectError:empty{display:none}
#projectForm>#projectError{flex:none;margin:0 16px}
#projectForm>.flex{flex:none;margin:0;padding:10px 16px 12px;background:#1c1f26}
#projectForm:has(#projectAuth:not([hidden])) label{margin:8px 0 4px}
#projectForm:has(#projectAuth:not([hidden])) .sub{margin:4px 0;line-height:1.35}
#projectForm:has(#projectAuth:not([hidden])) #goal{height:52px;min-height:44px}
#projectError:empty{display:none}
#gitBanner{overflow-wrap:anywhere}
@media(max-width:600px){
 #mcpModal{padding:14px}
 #mcpModal p{font-size:14px;margin:6px 0}
 #mcpModal label{margin:6px 0}
 #mcpCode{padding:9px;font-size:13px;line-height:1.35;margin:8px 0}
 #toolForm details .pair{grid-template-columns:1fr;gap:0}
 #toolForm details textarea{min-height:44px}
}
@media(max-height:580px){#mcpModal[open]{overflow:auto}#mcpCode{min-height:90px}#mcpModal>.flex:last-child{position:sticky;bottom:0;background:var(--panel);padding:6px 0}}
#toolForm label{margin:10px 0 6px}
#toolForm input,#toolForm textarea,#toolForm select{margin-top:4px;display:block;width:100%}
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
 #pilot{min-height:150px}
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
#agents .role-card{display:flex;flex-direction:column;--role:#f59e0b;--role-tint:rgba(245,158,11,.14);--role-pill-bg:#2a1d0b;--role-pill-bd:#925810;--role-pill-fg:#fcd34d;position:relative;overflow:hidden;min-width:0;padding:10px 10px 9px;background:linear-gradient(160deg,#161922,#101218);border:1px solid #303544;border-radius:10px;box-shadow:inset 0 2px color-mix(in srgb,var(--role) 35%,transparent),0 4px 12px rgba(0,0,0,.22);transition:border-color .22s,box-shadow .22s,background .22s,opacity .22s,transform .18s}
#agents .role-card:hover{border-color:color-mix(in srgb,var(--role) 55%,#4b5563);transform:translateY(-1px)}
#agents .judge-card{--role:#34d399;--role-tint:rgba(16,185,129,.15);--role-pill-bg:#0a2a21;--role-pill-bd:#15785a;--role-pill-fg:#6ee7b7}
#agents .advisor-card{--role:#fbbf24;--role-tint:rgba(129,140,248,.18);--role-pill-bg:#1e2144;--role-pill-bd:#6366f1;--role-pill-fg:#fde68a;background:linear-gradient(160deg,#181b30,#11131b);border-color:#3a3f66;box-shadow:inset 0 2px rgba(251,191,36,.42)}
#agents .role-card.idle{background:#12161d;border-color:#64748b;box-shadow:inset 0 2px #94a3b8;opacity:1}
#agents .idle .role-state{color:#e2e8f0}
#agents .idle .role-state .state-pill{border-color:#64748b;background:#1e293b;color:#f8fafc}
#agents .idle .role-state time{color:#e2e8f0}
#agents .role-card.advisor-card.idle{background:linear-gradient(160deg,#131820,#10141b);border-color:#64748b}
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
#agents .model-chip.is-demo{font-family:"Inter","Segoe UI",Arial,sans-serif;font-size:11.5px}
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
 .slot-pill:has(.slot-q){flex-wrap:wrap}
 .slot-pill .slot-email{display:block}
 .slot-pill .slot-q{margin-left:17px;flex-basis:fit-content}
 .slot-pill:has(.slot-q) .identity{flex-basis:calc(100% - 20px)}
 #accountsModal .slot-actions{flex-wrap:wrap;width:100%;gap:3px}
 #accountsModal .slot-actions .acc-mini{font:600 11px Arial,sans-serif;padding:0 3px}
 #accountsModal .acc-card{padding:9px 6px}
 #accountsModal .acc-body{padding-inline:6px}
 .slot-actions .slot-login,.slot-actions .slot-clone{min-width:0;padding:0 4px;font-size:11.5px;min-height:32px}
 .slot-actions .slot-role-select{flex:1;min-width:118px;padding:3px;font-size:11.5px;min-height:32px}
 .acc-actions [data-import-one]{display:flex;flex-direction:column;gap:3px;padding:5px 8px}
}
#agents .role-state{display:flex;align-items:center;gap:6px;margin:auto 0 8px;padding-top:6px;font:700 10.5px/16px var(--mono);letter-spacing:.35px;color:#9aa3b4}
.role-state .state-pill{padding:1px 5px;border-radius:4px;border:1px solid #2e3444;background:#161922;white-space:nowrap}
.role-state time{white-space:nowrap;margin-left:auto;font-size:12px;font-variant-numeric:tabular-nums;color:#cbd5e1}
.role-state i{width:7px;height:7px;border-radius:50%;background:currentColor;flex:none}
#agents .role-card.working{--role:#fbbf24;background:linear-gradient(160deg,color-mix(in srgb,var(--role) 14%,#171a22),#11131a);border-color:var(--role);box-shadow:0 0 0 1px color-mix(in srgb,var(--role) 55%,transparent),0 6px 20px color-mix(in srgb,var(--role) 22%,transparent);opacity:1}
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
#agents .role-card.cooldown.relay-cooldown{background:linear-gradient(160deg,#291e0d,#14120c);border-color:#d97706;box-shadow:0 0 0 1px rgba(245,158,11,.42),0 6px 18px rgba(245,158,11,.18)}
.role-card.cooldown.relay-cooldown:before{background:linear-gradient(90deg,transparent 25%,#f59e0b 46%,#fde68a 54%,transparent 75%) 0 0/300% 100%}
#agents .cooldown.relay-cooldown .role-state{color:#fcd34d;animation:none}
#agents .cooldown.relay-cooldown .role-state .state-pill{border-color:#d97706;background:#3a270c;color:#fef3c7}
#agents .cooldown.relay-cooldown .role-state time{color:#fde68a}
#agents .role-card.paused{background:linear-gradient(160deg,#241d12,#121318);border-color:#d97706;box-shadow:0 0 0 1px rgba(217,119,6,.38);opacity:1}
#agents .paused .role-state{color:#fcd34d}
#agents .paused .role-state .state-pill{border-color:#d97706;background:#3a270c;color:#fef3c7}
#agents .paused .role-state time{color:#fde68a}
#agents .role-card.draining{background:linear-gradient(160deg,#112d42,#101520);border:1px solid #38bdf8;box-shadow:0 0 0 1px rgba(56,189,248,.55),0 6px 22px rgba(56,189,248,.22);animation:drainBreath 1.85s ease-in-out infinite;opacity:1}
.role-card.draining:before{content:"";position:absolute;top:0;left:0;width:100%;height:3px;background:linear-gradient(90deg,transparent 28%,#38bdf8 47%,#e0f2fe 51%,transparent 72%) 0 0/300% 100%;animation:scanSweep 2.1s linear infinite}
#agents .draining .role-state{color:#7dd3fc}
#agents .draining .role-state i{background:#38bdf8;animation:pulseRing 1.55s ease-out infinite}
#agents .draining .role-state .state-pill{border-color:#38bdf8;background:#0e334d;color:#f0f9ff}
#agents .draining .role-state time{color:#7dd3fc}
#agents .role-card.turn-done{background:linear-gradient(160deg,#0f2922,#101419);border-color:#10b981;box-shadow:0 0 0 1px rgba(16,185,129,.35);opacity:1}
#agents .turn-done .role-state{color:#6ee7b7}
#agents .turn-done .role-state .state-pill{border-color:#10b981;background:#0c3126;color:#d1fae5}
#agents .turn-done .role-state time{color:#a7f3d0}
#agents .role-card.paused-idle{background:linear-gradient(160deg,#20173a,#12131d);border:1px solid #8b5cf6;box-shadow:inset 0 2px #a78bfa,0 0 0 1px rgba(139,92,246,.42),0 6px 18px rgba(139,92,246,.16);opacity:1}
#agents .paused-idle .role-state{color:#c4b5fd}
#agents .paused-idle .role-state i{background:#a78bfa;box-shadow:0 0 8px rgba(167,139,250,.7)}
#agents .paused-idle .role-state .state-pill{border-color:#a78bfa;background:#2e1d5c;color:#f5f3ff}
#agents .paused-idle .role-state time{color:#ddd6fe}
#agents .failed .role-state{color:#fca5a5}
#agents .failed .role-state .state-pill{border-color:#ef4444;background:#4a131a;color:#fecaca}
#agents .failed .role-state time{color:#fecaca}
.balance{display:flex;gap:6px;flex-wrap:wrap;align-items:center;justify-content:center;text-align:center;color:#d7e6fa;font:600 11px/1.45 var(--mono);padding:4px 0;white-space:normal;overflow-wrap:anywhere;--ring:#34d399}
.balance.critical{color:#fca5a5;--ring:#f87171}
.balance.low{color:#fcd34d;--ring:#fbbf24}
.balance-ring{display:grid;place-items:center;width:39px;height:39px;border-radius:50%;background:conic-gradient(var(--ring) var(--portion),#343946 0)}
.balance-ring strong{display:grid;place-items:center;width:33px;height:33px;background:#10151d;border-radius:50%}
.balance small{display:block;color:#b8c2d4;font-size:10px}
.slot-pill .balance{justify-content:start;text-align:left}
@media(max-width:960px){
 .slot-pill:has(.balance){flex-wrap:wrap}
 .slot-pill .balance{flex-basis:100%}
}
@media(max-width:680px){
 .slot-row:has(.balance) .slot-actions{gap:5px}
 .slot-row:has(.balance) .slot-login{min-width:0;padding:0 5px}
}
.gauges{display:grid;grid-template-columns:1fr 1fr;gap:5px;border-top:1px solid rgba(148,163,184,.16);padding-top:7px}
.gauge{display:grid;justify-items:center;gap:2px;padding:3px 2px 2px;border-radius:6px;background:rgba(9,11,16,.48);font:600 10.5px/1.2 var(--mono);color:#b8c2d4}
.gauge svg{width:42px;height:42px}
.gauge.na circle:first-child{stroke:#4e5870;stroke-dasharray:3 3}
.gauge time{color:#e2e8f0;font-variant-numeric:tabular-nums}
.gauge.na time{color:#b8c2d4}
.gauge-reset{font-size:10.5px;font-weight:600;line-height:1.25;letter-spacing:-.2px;white-space:nowrap;color:#e2e8f0}
.gauge-reset time{font-size:10.5px;font-weight:700;color:#f8fafc}
.gauge.full{color:#34d399}.gauge.low{color:#fbbf24}.gauge.critical{color:#f87171}.gauge.critical svg{animation:heat 1.4s ease-in-out infinite}
@keyframes pulseRing{from{box-shadow:0 0 0 0 currentColor}to{box-shadow:0 0 0 8px transparent}}
@keyframes drainBreath{0%,100%{border-color:#0ea5e9;box-shadow:0 0 0 1px rgba(56,189,248,.28),inset 0 0 12px rgba(56,189,248,.06),0 4px 14px rgba(56,189,248,.12)}50%{border-color:#7dd3fc;box-shadow:0 0 0 2px rgba(125,211,252,.78),inset 0 0 26px rgba(56,189,248,.22),0 8px 26px rgba(56,189,248,.34)}}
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
#pauseBtn.is-draining{border-color:#38bdf8;color:#e0f2fe;background:linear-gradient(180deg,#123e57,#0c283b);box-shadow:inset 0 1px rgba(186,230,253,.24),0 0 14px rgba(56,189,248,.28)}
#statusPill.status.is-draining{color:#7dd3fc}
#statusPill.status.is-paused-hold:not(.warn):not(.bad){color:#ddd6fe}
body.running #statusPill.status:not(.warn):not(.bad){color:#fbbf24}
#statusPill.is-draining:before{animation:pulseRing 2.2s ease-out infinite}
#statusPill.is-paused-hold{color:#ddd6fe}
#statusPill.is-paused-hold:before{background:#a78bfa;box-shadow:0 0 8px rgba(167,139,250,.7)}
#mcpBtn,[data-open="mcpBtn"],#probeBtn,#gitBtn{color:#7dd3fc;background:linear-gradient(180deg,#13364b,#0d2434);border-color:#38bdf8;box-shadow:inset 0 1px rgba(186,230,253,.2),0 0 12px rgba(56,189,248,.16)}
#switchBtn{color:#bae6fd;background:linear-gradient(180deg,#172d44,#0f1f30);border-color:#38bdf8;box-shadow:inset 0 1px rgba(186,230,253,.16),0 0 10px rgba(56,189,248,.14)}
#accountsBtn,[data-open="accountsBtn"]{color:#fde68a;background:linear-gradient(180deg,#443217,#2c1f0c);border-color:#fbbf24;box-shadow:inset 0 1px rgba(254,240,138,.2),0 0 12px rgba(251,191,36,.16)}
[data-open="attachBtn"]{color:#fcd34d;background:linear-gradient(180deg,#3d260b,#261807);border-color:#f59e0b}
#stopSwitch,#pauseBtn.is-live{color:#fca5a5;background:linear-gradient(180deg,#4a1e24,#2e1217);border-color:#ef4444;box-shadow:inset 0 1px rgba(254,202,202,.16),0 0 12px rgba(239,68,68,.18)}
#pauseBtn:disabled{opacity:.48;color:#8e929c;background:#15171c;border-color:#353842;box-shadow:none;cursor:not-allowed}
[data-remove]:hover:not(:disabled){border-color:#ef4444;color:#fca5a5;background:#341319}
:is(#newBtn,#preview,#mcpBtn,[data-open="mcpBtn"],#switchBtn,#probeBtn,#gitBtn,#accountsBtn,[data-open="accountsBtn"],[data-open="attachBtn"],#pauseBtn,#stopSwitch,#spawnSeparate,#simulateLive,button.primary):hover:not(:disabled){filter:brightness(1.13);transform:translateY(-1px)}
:is(#newBtn,#preview,#mcpBtn,[data-open="mcpBtn"],#switchBtn,#probeBtn,#gitBtn,#accountsBtn,[data-open="accountsBtn"],[data-open="attachBtn"],#pauseBtn,#stopSwitch,#spawnSeparate,#simulateLive,button.primary):active:not(:disabled){filter:brightness(.97);transform:translateY(1px)}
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
#agents:empty{display:none}
@media(min-width:1300px){
 header .wrap{min-height:60px}
 #agents{grid-template-columns:repeat(auto-fit,minmax(min(100%,172px),1fr))}
 .project{padding-block:10px}
 #pipeline div{padding:10px 18px}
 #forge{width:40%;left:26%}
}
@media(min-width:1600px){
 #agents{grid-template-columns:repeat(auto-fit,minmax(min(100%,195px),1fr));gap:10px;margin-bottom:14px}
 .brief,.grid{grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:18px}
 .brief{margin-bottom:14px}
 .grid{padding-bottom:24px}
 .stack,#insights{gap:14px}
 #pilot,#shots{padding:13px 18px}
 .head{padding:12px 18px;min-height:48px}
 .pad{padding:14px 18px}
 .compose{margin:14px 18px 0;padding:10px 12px}
 #toolsBox{display:grid;grid-template-columns:repeat(auto-fit,minmax(310px,1fr));gap:10px}
 #toolsBox .tool{margin-top:0;padding:9px 11px;border:1px solid #262933;border-radius:8px;background:#101218}
 .judge{grid-template-columns:minmax(0,1fr) auto}
 .judge b{display:inline}
 .judge .sub{display:inline;margin:0 0 0 10px}
}
@media(min-width:2200px){
 .brief,.grid{grid-template-columns:minmax(0,1.45fr) minmax(0,1fr);gap:20px}
}
#agents.single-card{grid-template-columns:minmax(0,min(100%,380px))}
#switchModal{width:min(480px,94vw);padding:22px}
#switchModal p{margin:10px 0;color:#d5d6da}
#switchModal strong{display:block;color:#ffd289;overflow-wrap:anywhere}
#switchRunning{padding:9px 12px;border-radius:8px;border:1px solid #ef4444;border-left:4px solid #ef4444;background:#2e1217;color:#fecaca;font-weight:600}
#switchModal button,#separateLink{display:block;width:100%;margin-top:10px;white-space:normal;padding:9px 12px}
#separateLink,#spawnSeparate{color:#6ee7b7;font-weight:700;background:linear-gradient(180deg,#113e30,#0a271f);border:1px solid #10b981;text-align:center;border-radius:7px;text-decoration:none}
#spawnSeparate:disabled{color:#a3aec2;background:#171a22;border-color:#353b4a;cursor:default;box-shadow:none}
#switchError{color:#ffb7b7}
#savedLabel{display:inline-flex;align-items:center;gap:8px;padding:3px 4px 3px 10px;border-radius:8px;border:1px solid #354963;background:#121824;font:700 11.5px var(--mono);letter-spacing:.35px;color:#7dd3fc;min-width:0}
#runSelect{min-width:0;min-height:30px;max-width:236px;border-color:#3f5675;background:#0c111a;color:#f1f5f9;padding:0 8px;font-size:12.5px}
@media(min-width:1600px){#runSelect{max-width:290px}}
@media(max-width:820px){
 #savedLabel{grid-column:1/-1;grid-row:1;width:100%;justify-content:space-between}
 #runSelect{flex:1;max-width:none}
 .project .flex{grid-template-columns:1fr 1fr}
 #gitBtn{grid-column:1/-1}
 .project-title-row{justify-content:space-between;gap:8px}
}
#gitModal{width:min(960px,95vw);padding:0 18px 18px;scroll-padding-top:66px}
#gitModal>.spread{position:sticky;top:0;z-index:1;padding:14px 0 10px;background:var(--panel)}
#gitBanner{margin-top:10px}
#gitDeviceBox .device-code strong{font-size:18px;padding:6px 8px;letter-spacing:1px}
#gitPushForm label{margin:5px 0 0}
#gitPushForm>.flex{margin:8px 0 0}
#gitDownloadZip{min-height:38px}
@media(min-width:900px){
 .git-sections{display:grid;grid-template-columns:1fr 1.1fr;gap:12px;align-items:start}
}
.git-card{padding:12px 14px;border-radius:10px;border:1px solid var(--line);background:var(--sink);display:grid;gap:8px;margin-top:12px}
.git-meta{display:flex;flex-wrap:wrap;gap:6px 12px;font:12px/1.4 var(--mono);color:#cbd5e1}
.git-meta code{color:#7dd3fc}
.git-commits{margin:0;padding-left:18px;font:11.5px/1.45 var(--mono);color:var(--muted)}
.git-branch-presets{display:flex;flex-wrap:wrap;gap:6px;margin-top:4px}
#gitPrLink{display:inline-flex;align-items:center;gap:6px;color:var(--mint);font-weight:700;text-decoration:none}
#gitPrLink:hover{text-decoration:underline}
@media(max-width:460px){
 #simulateLive{min-height:28px;padding:0 9px;font-size:11.5px}
 .gauge svg{width:38px;height:38px}
 #quick a{display:flex;flex-direction:column;gap:2px;padding:6px 8px;font-size:12.5px}
 #quick b{float:none;font-size:13px}
}
#startRunBtn:disabled,#compose button.primary:disabled,#judgeBtn:disabled,#planRun:disabled,#projectForm button.primary:disabled,#gitPushBtn:disabled{color:#a3a7ad;background:#191b20;border-color:#454951;box-shadow:none;cursor:not-allowed}
</style>
</head>
<body>
<header><div class="wrap spread">
 <div class="brand">
 <svg width="34" height="34" viewBox="0 0 36 36" aria-hidden="true"><path fill="#ff6b2c" d="M2 5h32l-5 7H7zM8 15h20l-5 7h-2v9h-6v-9h-2z"/><path fill="#ffc152" d="M2 5h32l-2 3H4zM8 15h20l-2 3H10z"/></svg>
 DarkBox Foundry <span id="backendPill"></span><span id="accountPill" title=""></span></div>
 <div class="flex controls"><div id="lang"><button id="en" lang="en" aria-pressed="true">EN</button><button lang="vi" id="vi" aria-pressed="false">VI</button></div>
 <button id="mcpBtn"><i data-icon="plug"></i>Connect AI (MCP)</button><a id="preview" hidden target="_blank" rel="noopener noreferrer">Open Live App</a><button id="accountsBtn" type="button">Accounts &amp; Roles</button><span class="status" id="statusPill">Connecting</span><button id="pauseBtn" disabled>Pause</button></div>
</div></header>
<div class="capbar" id="capStrip" aria-label="Capabilities and tools"><b>Capabilities</b></div>
<main class="wrap">
 <div role="status" aria-live="polite" id="notice" hidden></div>
 <div class="project spread">
  <div><div class="kicker"><span class="hatch"></span> Active project</div><div class="project-title-row"><h1 id="foundryName">Workspace</h1><button id="simulateLive" hidden aria-pressed="false">Simulate Live</button></div><div id="separateBoxes" aria-live="polite"></div></div>
  <svg id="forge" viewBox="0 0 560 110" aria-hidden="true" fill="none" stroke="#ff903c"></svg>
  <div class="flex">
   <label id="savedLabel">Saved Projects <select id="runSelect" aria-label="Saved Projects"></select></label>
   <button id="gitBtn" type="button" title="Pull latest code from Git, push AI changes back, or download .zip">Git Sync</button>
   <button id="startRunBtn" type="button" disabled title="Start AI team rounds on the current project"><i data-icon="play"></i><span>Start Run</span></button>
   <button id="newBtn" disabled>+ New Project</button>
  </div>
 </div>
 <aside id="runWarning" role="alert" hidden>Project changed. Command canceled. Check the project before trying again.</aside>
 <nav id="quick" aria-label="Project overview">
  <a href="#review">Final Score <b id="quickScore"></b></a>
  <a href="#capabilities">Tools <b id="quickTools"></b></a>
  <a href="#agents">AI Team <b id="quickTeam"></b></a>
 </nav>
 <aside id="rolesNotice" role="status" hidden></aside>
 <div id="pipeline" aria-label="Live pipeline"></div>
 <aside id="quotaNotice" class="spread" hidden>
  <div><svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16" fill="currentColor"><rect x="3" y="2.5" width="3.5" height="11" rx="1"/><rect x="9.5" y="2.5" width="3.5" height="11" rx="1"/></svg><strong role="status" id="quotaCount"></strong> <span id="quotaDetails"></span></div>
  <div class="flex">
   <button type="button" id="toggleBenched" aria-controls="agents" aria-expanded="false">Show benched cards</button>
   <button type="button" data-open="accountsBtn">Accounts &amp; Roles</button>
  </div>
 </aside>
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
   <form id="ask"><input id="question" aria-label="Ask Advisor" required maxlength="3000" placeholder="What should we check next?"><button class="primary" id="askBtn">Ask</button><button type="button" class="ghost" id="briefBtn" title="Synthesize all Judges into a next-round plan">Council Brief</button></form>
   <p id="answer" role="status"></p><div class="plan-actions"><button id="plan" hidden>Send Plan → Team Board</button><button id="planRun" class="primary" hidden>Send Plan &amp; Run</button></div>
  </section>
  <section id="shots"><h2><i data-icon="files"></i>Product Preview <span id="shotCount"></span></h2><div id="galleryBox" class="chips"></div></section>
 </div>
 <div class="grid">
 <div class="stack">
  <section>
   <div class="head spread"><h2><i data-icon="board"></i>Live Board</h2><button class="ghost" id="orderBtn">Newest first</button></div>
   <form id="compose" class="compose">
    <div id="draftWarning" role="alert" hidden>Project changed. Nothing sent. Clear the old draft before writing a new note.</div>
    <textarea id="humanInput" aria-describedby="draftWarning" aria-label="Instruction for the team" rows="2" required placeholder="What should the team work on next?"></textarea>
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
  <section id="review"><div class="head spread"><h2><i data-icon="shield"></i>Zone 2 Council</h2><div class="flex"><button type="button" class="acc-mini" id="judgeBtn" disabled title="Run Layer 1 + Zone 2 Judge Council without running Zone 1 Builders">Re-run Judge</button><span id="councilPill"></span></div></div>
   <div class="pad" id="councilBox"></div>
  </section>
  <section id="capabilities"><div class="head spread"><h2><i data-icon="box"></i>Capabilities &amp; Tools</h2><span class="sub" id="toolStat"></span></div>
   <div class="pad"><div class="flex"><button class="primary" id="attachBtn">+ Attach Tool / Device</button><button id="probeBtn">Refresh Capabilities</button></div>
   <div id="remoteAuth" hidden>
    <label for="operatorToken">Bearer token</label>
    <p class="sub">For server paths, tools and runtime settings (token in ops_room/mcp.token or FOUNDRY_MCP_TOKEN). Applied automatically in this tab until cleared or reloaded.</p>
    <div class="flex"><input type="password" id="operatorToken" autocomplete="off" placeholder="Paste token"><button id="checkOperator" disabled>Check token</button></div>
    <span role="status" id="operatorStatus"></span>
   </div>
   <p id="guidance">Plug in your device or local service, then ask Command Advisor or connect your own AI (Antigravity / Claude Code / Codex / Cursor / Grok / Web MCP) via MCP to wire and verify it in DarkBox.</p>
   <p class="sub" id="capLegend">Declared [[tools]], host PATH toolchains, and $EVO_ARSENAL bin/ are three separate counts. Online means that tool's check passed.</p><div id="toolsBox"></div><p id="chainStat" class="sub"></p><div id="chainBox" class="chips"></div></div>
  </section>
  <section><div class="head spread"><h2><i data-icon="team"></i>Team &amp; Arsenal</h2><span class="sub" id="arsenalStat"></span></div>
   <div class="pad"><div id="rosterBox"></div><div class="sub" id="arsenalDetail"></div></div>
   <div class="pad" id="slotState" hidden style="border-top:1px solid var(--line)"></div>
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
  <p id="remoteIntro">For Web AI, replace the local address with your HTTPS server (OAuth 2.1 with DCR + PKCE or Bearer token). Keep the unauthenticated HUD private (LAN/SSH/Tailscale) — only expose /mcp, /.well-known/oauth-* and /oauth/* via a trusted HTTPS proxy.</p>
  <label for="mcpToken">Bearer token</label>
  <div class="flex"><input id="mcpToken" type="password" autocomplete="off" placeholder="Paste token"><button id="reveal" hidden disabled>Reveal</button><button id="copyToken" hidden disabled>Copy token</button></div>
  <p class="sub" id="mcpTokenHelp">Find the token in ops_room/mcp.token or FOUNDRY_MCP_TOKEN / --mcp-token. Paste it above to replace &lt;TOKEN&gt; in the JSON.</p>
 </div>
 <pre id="mcpCode"></pre>
 <div class="flex"><button class="primary" id="copyConfig">Copy MCP Config</button><span role="status" id="copyStatus"></span></div>
</dialog>
<dialog id="toolModal" aria-labelledby="toolTitle"><form id="toolForm">
 <div class="spread"><h2 id="toolTitle">+ Attach Tool / Device</h2><button type="button" data-close>Close</button></div>
 <div class="tool-body">
 <div class="pair"><label>Name<input name="name" required maxlength="80"></label><label>Kind<select name="kind" required><option value="service" selected>Service</option><option value="cli">CLI</option><option value="http">HTTP API</option><option value="mcp">MCP Server</option><option value="browser">Browser</option><option value="device">Device</option></select></label></div>
 <label>Endpoint<input name="endpoint" placeholder="URL or device path"></label>
 <label>Description<input name="description"></label>
 <label>Check command<input name="check_cmd" placeholder="Executable and arguments"></label>
 <label>Usage hint<textarea name="usage_hint" rows="2" placeholder="How should builders use this tool?"></textarea></label>
 <details><summary>Environment overrides</summary>
 <p>Use one entry per line. Only grant access to trusted devices and paths.</p>
 <label>GPU<select name="gpu"><option value="">Default</option><option value="true">On</option><option value="false">Off</option></select></label>
 <div class="pair"><label>Ports<textarea name="extra_ports" placeholder="8080:80"></textarea></label><label>Hosts<textarea name="extra_hosts" placeholder="host.docker.internal:host-gateway"></textarea></label>
 <label>Mounts<textarea name="extra_mounts" placeholder="./data:/data:ro"></textarea></label><label>Devices<textarea name="extra_devices" placeholder="/dev/video0"></textarea></label></div>
 </details>
 </div>
 <p class="bad" id="toolError" role="alert"></p>
 <div class="flex"><button type="button" id="toolCancel">Cancel</button><button class="primary">Attach tool</button></div>
</form></dialog>
<dialog id="projectModal"><form id="projectForm">
 <div class="spread"><h2>New project</h2><button type="button" data-close>Close</button></div>
 <div class="project-body"><p class="sub">Your current workspace will be archived. Switch back at any time.</p>
 <label for="title">Project name</label><input id="title" required maxlength="96" autofocus>
 <label for="projectSource">Source (leave blank for an empty project)</label>
 <div class="upload-row">
  <button type="button" class="acc-mini" id="pickFolderBtn">📁 Upload Folder</button>
  <button type="button" class="acc-mini" id="pickZipBtn">📦 Upload .zip</button>
  <span class="upload-chip" id="uploadPicked" hidden><span id="uploadLabel"></span><button type="button" id="clearUploadBtn" title="Clear selected upload" aria-label="Clear selected upload">×</button></span>
  <input type="file" id="folderPicker" webkitdirectory multiple hidden>
  <input type="file" id="zipPicker" accept=".zip" hidden>
 </div>
 <input id="projectSource" maxlength="512" placeholder="GitHub URL or server path">
 <p class="sub">Upload a folder or .zip, or paste a public GitHub HTTPS URL or server path. Skips .env files, symlinks, node_modules, .venv and target/.</p>
 <div id="projectAuth" hidden>
  <label for="projectToken">Bearer token for server paths</label>
  <input type="password" id="projectToken" autocomplete="off" placeholder="Paste token">
  <p class="sub">Only for server paths (token in ops_room/mcp.token or FOUNDRY_MCP_TOKEN). You can also use the token in Capabilities &amp; Tools.</p>
 </div>
 <label for="projectVerify">Test command (auto-detected if blank)</label><input id="projectVerify" maxlength="200" placeholder="Example: pytest or npm test">
 <label for="goal">Initial goal (optional — saved to the board until you click Start Run)</label><textarea id="goal" rows="4"></textarea>
 <label class="chk-inline"><input type="checkbox" id="startImmediately"> Start AI team immediately after creating</label>
 </div>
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
<dialog id="gitModal" aria-labelledby="gitTitle">
 <div class="spread"><h2 id="gitTitle">Git Sync &amp; Push</h2><button type="button" id="closeGitBtn">Close</button></div>
 <p class="sub">Pull your latest GitHub commits into the active workspace, push AI team changes to a safe branch, or download the source as .zip.</p>
 <div id="gitBanner" class="acc-banner" hidden role="status"></div>
 <a id="gitPrLink" hidden target="_blank" rel="noopener noreferrer">Open Pull Request ↗</a>
 <div class="git-sections">
 <div>
 <div class="git-card" id="gitStatusCard">
  <div class="spread"><b>Workspace Repository</b><button type="button" class="acc-mini" id="gitRefreshBtn">Refresh</button></div>
  <div class="git-meta" id="gitMeta">Loading…</div>
  <div class="git-auth-row" id="gitAuthRow">
   <span class="sub" id="gitAuthBadge">Checking host Git auth…</span>
   <button type="button" class="acc-mini primary" id="gitHubLoginBtn" hidden>Sign in to GitHub</button>
  </div>
  <div id="gitDeviceBox" class="device-box" hidden></div>
  <ul class="git-commits" id="gitCommits"></ul>
 </div>
 <div class="git-card">
  <b>1. Pull latest from Git</b>
  <p class="sub">Fast-forwards clean commits from origin and logs [GIT SYNC] to BOARD.md so Builders and Command Advisor see updates immediately.</p>
  <div class="flex"><button type="button" id="gitPullBtn">Pull Latest from Git</button></div>
 </div>
 </div>
 <form id="gitPushForm" class="git-card">
  <b>2. Push AI work to Git</b>
  <p class="sub">Runs secret-hygiene check before pushing. Never force-pushes and never saves your token to disk.</p>
  <label for="gitRemoteUrl">Remote HTTPS URL (optional if origin is already set)</label>
  <input id="gitRemoteUrl" maxlength="512" placeholder="https://github.com/org/repo.git">
  <label for="gitPushBranch">Target branch</label>
  <input id="gitPushBranch" required maxlength="120" placeholder="darkbox/sync-branch">
  <div class="git-branch-presets">
   <button type="button" class="acc-mini" id="gitUsePrBranch">Use safe PR branch</button>
   <button type="button" class="acc-mini" id="gitUseCurBranch">Use current branch</button>
  </div>
  <label for="gitCommitMsg">Commit message (if workspace has new changes)</label>
  <input id="gitCommitMsg" maxlength="160" placeholder="DarkBox AI team update">
  <label for="gitToken">One-time GitHub Token / PAT (optional — leave blank to use host SSH or gh login)</label>
  <input id="gitToken" type="password" autocomplete="off" placeholder="Token (memory only)">
  <div class="flex">
   <button type="submit" class="primary" id="gitPushBtn">Push to Git</button>
   <a class="acc-mini" id="gitDownloadZip" href="/api/workspace/download.zip" download style="display:inline-flex;align-items:center;text-decoration:none;border:1px solid #707177;border-radius:6px;background:#1c1f26;color:#f8f9fb">Download .zip</a>
  </div>
 </form>
 </div>
</dialog>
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
     <p class="sub">Import fills each CLI’s main profile without replacing existing files.</p>
    </div>
    <div class="flex">
     <button type="button" id="importHomeBtn">Import $HOME Login</button>
     <button type="button" id="refreshQuotaBtn">Refresh Quota</button>
     <button type="button" id="refreshAccountsBtn">Refresh Status</button>
    </div>
   </div>
   <div id="accountsBanner" class="acc-banner" hidden></div>
   <div id="accountsQuotaAlert" hidden role="status"></div>
   <p class="acc-guide" id="accountsGuide">Choose Command Advisor from a role menu to assign one profile. Primary accounts run in parallel. New backups cover all primaries with the same CLI and role.</p>
   <details id="runtimePanel" class="acc-runtime">
    <summary><span>Docker &amp; Judge Runtime Settings</span><span class="sub" id="runtimeSummary"></span></summary>
    <div class="acc-runtime-grid">
     <div class="acc-runtime-row">
      <label for="judgeBackendSel">Zone 2 Judge mode</label>
      <select id="judgeBackendSel">
       <option value="host">Host (read-only CLI)</option>
       <option value="docker">Docker (:ro enclave · enables OpenCode)</option>
      </select>
     </div>
     <div class="acc-runtime-row">
      <label class="chk-inline" for="dockerCloudChk"><input type="checkbox" id="dockerCloudChk"> Allow Docker cloud CLI OAuth (bridge + /profile:ro)</label>
     </div>
     <p class="sub">Docker defaults to offline isolation (network=none, no /profile mount). Enable cloud CLI OAuth only when running cloud CLIs inside Docker Zone 1.</p>
     <p class="sub acc-runtime-note">Applies and saves immediately to foundry.toml (separate from Save Roles / Cancel below).</p>
    </div>
   </details>
   <div id="deviceBoxFallback" hidden><div id="codexDeviceBox" class="device-box" hidden></div></div>
   <div id="accountsList" class="stack"></div>
  </div>
  <div class="acc-foot">
   <p id="profileStatus" role="status"></p>
   <p class="sub" id="saveHint">Writes foundry.toml and reloads the roster.</p>
   <div class="spread">
    <div class="flex">
     <span class="sub" id="accountsSummary" aria-live="polite"></span>
     <label class="no-advisor-opt" title="Clear the advisor role from all profiles"><input type="radio" name="copilotVendor" value="" id="copilotNoneRadio" aria-label="No Advisor"> No Advisor</label>
    </div>
    <div class="flex">
     <button type="button" id="cancelAccountsBtn">Cancel</button>
     <button type="button" class="primary" id="saveAccountsBtn">Save Roles to foundry.toml</button>
    </div>
   </div>
  </div>
 </div>
</dialog>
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
let newest = true, latest = {}, seq = 0, timer, noticeKind = '', langSync = 0;
function clearNotice(){
  clearTimeout(timer);
  noticeKind = '';
  const el = $('notice');
  if(el){el.hidden = true; el.replaceChildren();}
}
function tell(message, opts={}){
  clearTimeout(timer);
  const raw = String(message || '').trim();
  if(!raw){clearNotice(); return;}
  noticeKind = opts.kind || 'info';
  const el = $('notice');
  const span = document.createElement('span');
  span.className = 'notice-text';
  span.textContent = raw;
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'notice-close';
  btn.setAttribute('aria-label', 'Dismiss notification');
  btn.title = 'Dismiss';
  btn.textContent = '×';
  btn.onclick = clearNotice;
  el.replaceChildren(span, btn);
  el.hidden = false;
  if(document.documentElement.lang === 'vi') translateTree(el);
  timer = setTimeout(clearNotice, opts.duration ?? 4500);
}
document.addEventListener('keydown', e => {
  if(e.key === 'Escape' && !document.querySelector('dialog[open]') && !$('notice').hidden) clearNotice();
});
// Limit the preview by whole messages, leaving scrolling to the page.
const compactBoard = matchMedia('(max-width:820px)');
let expanded = false;
const SAMPLE_BOARD_VI = {
  'Build a small uptime monitor. Count redirects as healthy and show an empty state when there are no samples.':
    'Xây dựng công cụ theo dõi uptime gọn nhẹ. Tính chuyển hướng là hoạt động bình thường và hiển thị trạng thái trống khi chưa có mẫu.',
  'Added the availability calculation in `pulse.py`. Each probe contributes one status code to the rolling window.':
    'Đã thêm hàm tính độ khả dụng trong `pulse.py`. Mỗi lần kiểm tra đóng góp một mã trạng thái vào khung trượt.',
  'Found an edge case in the first window. Returning zero before the first probe would trigger a false alarm.':
    'Phát hiện trường hợp biên ở khung đầu tiên. Trả về 0 trước lần kiểm tra đầu sẽ gây báo động giả.',
  '3 of 4 probes passed (75% availability).':
    '3/4 lần kiểm tra đạt (độ khả dụng 75%).',
  'Added tests for redirects and empty windows. Both pass.':
    'Đã thêm bài kiểm thử cho chuyển hướng và khung rỗng. Cả hai đều đạt.',
  '`availability()` now returns `None` until the first probe, preventing a false outage alert.':
    '`availability()` hiện trả về `None` cho tới lần kiểm tra đầu tiên, tránh báo nhầm sự cố.',
  'All three judges approved the sample.':
    'Cả ba giám khảo đều đồng ý phê duyệt mẫu này.',
  'Demo round received. No vendor CLI ran and no source files were modified.':
    'Đã nhận vòng mô phỏng. Không chạy CLI của hãng và không sửa tệp mã nguồn.'
};
// Translate only generated verdict lines. Keep the stored report, user notes
// and free-form reviewer feedback intact when switching languages.
function verdictLineVi(line){
  if(line.startsWith('Layer1=')){
    let checks;
    try{checks=JSON.parse(line.slice(7));}catch{return line;}
    if(!checks||typeof checks!=='object'||Array.isArray(checks))return line;
    const labels={
      secret_hygiene_clean:'Kiểm tra dữ liệu nhạy cảm',secret_hits:'Phát hiện',
      verify_cmd_pass:'Lệnh kiểm thử',builders_ready:'Nhóm xây dựng hoàn thành',
      builders_succeeded:'Đã hoàn thành',builders_total:'Tổng số thành viên',
      builders_benched:'Tạm rút',profile_staging_refused:'Từ chối sao chép hồ sơ',
      partial_builder_participation:'Chỉ một phần nhóm tham gia'
    };
    const parts=[];
    for(const [key,value] of Object.entries(checks)){
      if(key==='secret_hits'&&Array.isArray(value)&&!value.length)continue;
      if((key==='builders_succeeded'||key==='builders_total')&&
          checks.builders_ready===checks.builders_succeeded+'/'+checks.builders_total)continue;
      let status=value;
      if(value===null)status='chưa chạy';
      else if(typeof value==='boolean'){
        const test=key==='verify_cmd_pass'||key==='secret_hygiene_clean';
        status=test?(value?'đạt':'không đạt'):(value?'có':'không');
      }else if(typeof value==='object')status=JSON.stringify(value);
      parts.push((Object.hasOwn(labels,key)?labels[key]:key)+': '+status);
    }
    return 'Tầng 1 · '+parts.join(' · ');
  }
  return line
    .replace(/^PASS=(True|False) \| Score=([\d.]+)\/100 \| mode=(council|fast)( \(judge-only\))?$/,
      (_,pass,score,mode,rerun)=>(pass==='True'?'Đạt':'Không đạt')+' · Điểm '+score+'/100 · '+tr(mode)+(rerun?' · Chỉ chấm lại':''))
    .replace(/^Council: (\d+\/\d+) valid votes, (\d+) approved, (\d+) required$/,
      'Hội đồng: $1 phiếu hợp lệ, $2 đồng ý, cần ít nhất $3')
    .replace(/^Council skipped \((layer1_failed|no_judges_configured)\)$/,(_,reason)=>'Bỏ qua hội đồng · '+tr(reason))
    .replace(/^Votes: /,'Phiếu chấm: ')
    .replace(/^Blockers \((\d+)\):$/,'Vướng mắc ($1):')
    .replace(/^Advisories P2 \((\d+)\):$/,'Góp ý P2 ($1):')
    .replace(/^Warnings: /,'Cảnh báo: ').replace(/^Blockers: /,'Vướng mắc: ');
}
function board(md){
  const groups=[];
  let group, msg;
  for(const line of md.replaceAll('\r','').split('\n')){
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
          const who=group.title.includes('OPERATOR')?tr('Operator'):group.title.includes('HOST GATE')?'Foundry':tr('System');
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
      const rawBody=m.lines.join('\n').trim();
      let body=rawBody;
      if(document.documentElement.lang==='vi'){
        if(Object.hasOwn(SAMPLE_BOARD_VI,rawBody))body=SAMPLE_BOARD_VI[rawBody];
        else if(/^(?:Workspace is online|Existing project imported into workspace)\. All \d+ peer agents share this workspace, /.test(rawBody)){
          body=rawBody.replace(/^Workspace is online\. All (\d+) peer agents share this workspace, /,
            'Không gian làm việc đã sẵn sàng. $1 tác nhân dùng chung thư mục này, ')
            .replace(/^Existing project imported into workspace\. All (\d+) peer agents share this workspace, /,
              'Đã nhập dự án. $1 tác nhân dùng chung thư mục này, ')
            .replace('Read existing code, \x60PROJECT_BRAIN.md\x60, and tests FIRST before making surgical edits.', 'Đọc mã nguồn, \x60PROJECT_BRAIN.md\x60 và kiểm thử trước khi chỉnh sửa.')
            .replace('and \x60$EVO_ARSENAL\x60.', 'và \x60$EVO_ARSENAL\x60.')
            .replace('Write your round update to ', 'Ghi báo cáo vòng vào ')
            .replace('(merged into \x60BOARD.md\x60 after each round).', '(tự gộp vào \x60BOARD.md\x60 sau mỗi vòng).');
        }
        else if(g.title.startsWith('HOST GATE VERDICT — ')&&m.who==='Foundry')
          body=rawBody.split('\n').map(verdictLineVi).join('\n');
      }
      const text=esc(body).replace(/\x60([^\x60\n]+)\x60/g,'<code>$1</code>');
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
  $('councilPill').className=v.layer1?tone:'';
  $('councilPill').textContent=v.layer1?state.toUpperCase():'';
  $('councilPill').hidden=!v.layer1;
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
      return `<div class="judge"><div><b>${esc(j.judge)}</b><span class="sub${v.demo?' sample-summary':''}">${esc(r.summary)}</span></div>
      <span class="points ${ok?'good':'bad'}">${j.ok===false?'Unavailable':esc(r.score)+' / 100'}</span></div>`;
    }).join('')+(l.blockers||[]).map(s=>`<p class="bad">${esc(s)}</p>`).join('')+(l.advisories||[]).map(s=>{
      const orig=String(s||'').trim();
      let clean=orig.replace(/^#?P2(?:-\d+)?\s*[:\-–—]?\s*/i,'');
      clean=clean.replace(/^(\[[^\]]+\]\s*)#?P2(?:-\d+)?\s*[:\-–—]?\s*/i,'$1').trim()||orig;
      return `<p class="sub p2-adv"><span class="p2-tag">P2</span>${esc(clean)}</p>`;
    }).join('');
}
let projectEpoch=0, lastBriefTs='', prevRunningState=null, hadInitialLive=false;
$('ask').onsubmit=async e=>{
  e.preventDefault();
  const epoch=projectEpoch;
  $('plan').hidden=true;
  $('planRun').hidden=true;
  $('askBtn').disabled=true;
  $('briefBtn').disabled=true;
  $('answer').textContent=tr('Reading the board…');
  const result=await post('/api/advisor',{project_epoch:latest.project_epoch,message:$('question').value});
  $('askBtn').disabled=false;
  $('briefBtn').disabled=false;
  if(epoch!==projectEpoch)return;
  $('answer').textContent=result?.reply||tr('No reply received.');
  $('plan').hidden=!result;
  $('planRun').hidden=!result;
};
$('briefBtn').onclick=async()=>{
  const epoch=projectEpoch;
  $('plan').hidden=true;
  $('planRun').hidden=true;
  $('askBtn').disabled=true;
  $('briefBtn').disabled=true;
  $('answer').textContent=tr('Synthesizing Council brief…');
  const result=await post('/api/advisor/brief',{project_epoch:latest.project_epoch});
  $('askBtn').disabled=false;
  $('briefBtn').disabled=false;
  if(epoch!==projectEpoch)return;
  $('answer').textContent=result?.reply||tr('No reply received.');
  $('plan').hidden=!result;
  $('planRun').hidden=!result;
};
$('plan').onclick=async()=>{
  $('plan').disabled=true;
  if(await post('inject',{message:$('answer').textContent,project_epoch:latest.project_epoch,auto_run:false})){
    $('plan').hidden=true;
    $('planRun').hidden=true;
    tell('Plan added to the team board.');
  }
  $('plan').disabled=false;
};
let sendingPlan=false;
$('planRun').onclick=async()=>{
  sendingPlan=true;
  $('planRun').disabled=true;
  $('plan').disabled=true;
  const extra=Number($('extraRounds').value)||3;
  if(await post('inject',{message:$('answer').textContent,project_epoch:latest.project_epoch,auto_run:true,extra_rounds:extra})){
    $('plan').hidden=true;
    $('planRun').hidden=true;
    tell('Plan sent and AI team started.');
  }
  sendingPlan=false;
  $('planRun').disabled=$('compose').querySelector('button.primary').disabled;
  $('plan').disabled=false;
};
let simulatedAt=0, showBenched=false, lastQuotaDetails='';
$('toggleBenched').onclick=()=>{
  showBenched=!showBenched;
  renderRoles(latest,latest.live_status||{});
  if(compactBoard.matches&&showBenched)$('agents').scrollIntoView({behavior:'smooth',block:'nearest'});
};
const two=n=>String(n).padStart(2,'0');
function tickRoles(){
  const now=Date.now()/1000;
  const isVi=document.documentElement.lang==='vi';
  for(const clock of document.querySelectorAll('#agents time[data-epoch],#quotaDetails time[data-epoch]')){
    const kind=clock.dataset.kind;
    const elapsed=kind==='elapsed';
    const secs=Math.max(0,Math.floor((Number(clock.dataset.epoch)-now)*(elapsed?-1:1)));
    const hours=Math.floor(secs/3600),mins=Math.floor(secs/60)%60;
    const text=kind==='reset'
      ?(isVi
        ?(hours>=24?Math.floor(hours/24)+'n'+two(hours%24)+'g':hours?hours+'g'+two(mins)+'p':mins+'p'+two(secs%60)+'s')
        :(hours>=24?Math.floor(hours/24)+'d'+two(hours%24)+'h':hours?hours+'h'+two(mins)+'m':mins+'m'+two(secs%60)+'s'))
      :(hours||kind==='cooldown'?two(hours)+':':'')+two(mins)+':'+two(secs%60);
    if(clock.textContent!==text)clock.textContent=text;
  }
}
setInterval(tickRoles,1000);
function tokenBalance(q){
  if(!q || Number.isFinite(q.five_hour_remaining_pct ?? q.five_hour_pct) ||
     Number.isFinite(q.weekly_remaining_pct ?? q.weekly_pct))return '';
  const left=q.remaining_tokens, used=q.tokens_used;
  if(!Number.isFinite(left)&&!Number.isFinite(used))return '';
  const vi=document.documentElement.lang==='vi';
  function compact(n){
    if(n>=1e9)return (n/1e9).toFixed(1)+'B';
    if(n>=1e6)return (n/1e6).toFixed(1)+'M';
    if(n>=1e4)return (n/1e3).toFixed(1)+'K';
    return String(n);
  }
  const parts=[];
  if(Number.isFinite(left))parts.push(vi?'Còn '+compact(left):compact(left)+' left');
  if(Number.isFinite(used))parts.push(vi?'Dùng '+compact(used):compact(used)+' used');
  const limit=q.token_limit || q.balance_tokens;
  const ratio=Number.isFinite(left)?left:limit-used;
  const pct=Number.isFinite(limit)&&limit>0?Math.min(100,Math.max(0,Math.round(100*ratio/limit))):null;
  const expiry=Number.isFinite(q.expires_at)?new Date(q.expires_at*1000):null;
  const day=expiry&&Number.isFinite(expiry.getTime())?expiry.toISOString().slice(0,10):'';
  const ring=pct===null?'':'<span class="balance-ring" style="--portion:'+pct+'%"><strong>'+pct+'%</strong></span>';
  const end=day?'<small>'+(vi?'Hết hạn ':'Expires ')+day+' UTC</small>':'';
  const balCls=q.exhausted?(q.exhausted_window==='cooldown'?'low':'critical'):(pct!==null&&pct<=10?'low':'');
  return '<span class="balance '+balCls+'">'+ring+
    '<span>'+esc(parts.join(' · '))+end+'</span></span>';
}
function gauge(label,value,reset){
  const known=Number.isFinite(value),pct=known?Math.max(0,Math.min(100,value)):0;
  const tone=!known?'na':pct>40?'full':pct>=15?'low':'critical';
  const amount=known?Math.round(pct)+'%':'--';
  return `<span class="gauge ${tone}"><span>${label}</span>
    <svg role="img" aria-label="${tr(label)} ${known?value+'%':'—'}" viewBox="0 0 48 48">
    <circle cx="24" cy="24" r="21" fill="none" stroke="#343946" stroke-width="3.2"/>
    ${known?`<circle cx="24" cy="24" r="21" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" pathLength="100" stroke-dasharray="${pct} 100" transform="rotate(-90 24 24)"/>`:''}
    <text x="24" y="28" fill="currentColor" text-anchor="middle" font-size="12">${amount}</text></svg>
    ${reset?`<span class="gauge-reset" title="Time until quota resets">Reset <time data-kind="reset" data-epoch="${Number(reset)}"></time></span>`:`<time>${known?tr('Remaining'):'—'}</time>`}</span>`;
}
function renderQuotaNotice(items){
  const count=items.length;
  $('quotaNotice').hidden=!count;
  document.body.classList.toggle('has-benched',count>0);
  if(!count)showBenched=false;
  const summary=count?tr(count+' '+(count===1?'account':'accounts')+' temporarily benched')+':':'';
  if($('quotaCount').textContent!==summary)$('quotaCount').textContent=summary;
  const details=items.join(' · ');
  if(details!==lastQuotaDetails){
    $('quotaDetails').innerHTML=details;
    lastQuotaDetails=details;
  }
  const toggle=$('toggleBenched');
  toggle.setAttribute('aria-expanded',String(showBenched));
  const text=tr(showBenched?'Hide benched cards':'Show benched cards');
  if(toggle.textContent!==text)toggle.textContent=text;
}
function renderRoles(d,status){
  $('simulateLive').hidden=d.backend!=='demo';
  if(d.running&&simulatedAt){
    simulatedAt=0;
    $('simulateLive').setAttribute('aria-pressed','false');
    $('simulateLive').textContent=tr('Simulate Live');
  }
  $('simulateLive').disabled=d.running;
  const sample=d.backend==='demo'&&simulatedAt;
  const now=Date.now()/1000;
  const withdrawn=[];
  function card(a,role,i){
    const r=status[role]?.find?.(x=>x.id===a.id)||a;
    const advisor=role==='advisor';
    let q=a.quota||{};
    if(sample)q={five_hour_remaining_pct:q.five_hour_remaining_pct??92,weekly_remaining_pct:q.weekly_remaining_pct??34,
      five_hour_resets_at:sample+6130+i*151,weekly_resets_at:sample+581240-i*5600,
      started_at:i%3===0||advisor?sample-84-i*17:null,resets_at:i===1?sample+6130:null};
    const windowName=q.exhausted_window;
    const deadline=q.cooldown_resets_at||q.resets_at||
      (windowName==='7d'?q.weekly_resets_at:windowName==='5h'?q.five_hour_resets_at:null);
    // A completed round can still say "benched" after the live quota has recovered.
    const benched=!sample&&q.exhausted!==false&&(r.status==='benched'||a.active_slot===0);
    const cooling=benched||deadline>now||(!sample&&(q.exhausted||(q.exhausted!==false&&r.status==='cooling')));
    const label=advisor?'Command Advisor':a.id;
    if(!sample&&cooling&&!a.has_healthy_backup){
      const reason=tr(windowName==='tokens'?'Token reserve reached':windowName==='5h'?'5h exhausted':windowName==='7d'?'7d exhausted':(benched?'Auto-benched · cooling down':'Cooldown'));
      const reset=deadline>now?` · ${tr('Resets in')} <time data-kind="cooldown" data-epoch="${Number(deadline)}"></time>`:'';
      const email=a.account_email?esc(a.account_email)+' · ':'';
      const limit=a.backup_exhausted_window;
      const backup=limit==='tokens'?'Backup also at token reserve':limit==='5h'?'Backup also out of 5h quota':limit==='7d'?'Backup also out of 7d quota':
        a.slot_count>1?'No backup available':'';
      withdrawn.push(`<b>${esc(advisor?tr(label):label)}</b> (${email}${reason}${reset})${backup?' · '+tr(backup):''}`);
      if(!showBenched)return '';
    }
    const paused=Boolean(d.paused)&&!sample&&!advisor;
    const draining=Boolean(d.running)&&paused;
    const pausedIdle=!d.running&&paused&&!advisor;
    const failed=!sample&&!benched&&!cooling&&r.status==='failed';
    const turnDone=draining&&!benched&&!cooling&&!failed&&r.status==='done';
    const started=!benched&&!failed&&!turnDone&&!pausedIdle&&(q.started_at||(!sample&&r.status==='running'?r.started_at:null));
    const state=cooling?'cooldown':(failed?'failed':(started&&draining?'draining':(turnDone?'turn-done':(pausedIdle?'paused-idle':(started?'working':'idle')))));
    const waitingForTurn=(role==='judges'&&((d.running&&['BUILD_TEAM','MERGE_SYNC','LAYER1_GATE'].includes(status.phase))||(pausedIdle&&d.resume_stage==='layer1_council')))||r.status==='idle';
    const elapsedVal=waitingForTurn?0:Number(q.elapsed_sec||r.elapsed_sec||0);
    const timer=((draining||!paused)&&started)||(deadline>now)?`<time data-kind="${deadline>now?'cooldown':'elapsed'}" data-epoch="${Number(deadline>now?deadline:started)}"></time>`:
      `<time>${elapsedVal.toFixed(1)}s</time>`;
    const roleTag=role==='builders'?'Builder':advisor?'Advisor':'Judge';
    const ad=String(a.adapter||'').toLowerCase();
    const vendorNames={agy:'AGY',codex:'CODEX',grok:'GROK',claude:'CLAUDE',opencode:'OPENCODE',custom:'CLI'};
    const vendorLabel=vendorNames[ad]||(ad?ad.toUpperCase():'');
    const isDemoModel=a.model==='Demo';
    const modelDisplay=isDemoModel?tr('Demo'):a.model;
    const vendorRow=vendorLabel?`<div class="vendor-row"><span class="vendor-pill v-${esc(ad)}">${esc(vendorLabel)}</span>${modelDisplay?`<span class="model-chip${isDemoModel?' is-demo':''}" title="${esc(modelDisplay)}">${esc(modelDisplay)}</span>`:''}</div>`:'';
    const slot=a.active_slot?(a.slot_count>1?`Slot ${a.active_slot}/${a.slot_count} (+${a.slot_count-1} backup)`:`Slot ${a.active_slot}/${a.slot_count}`):(a.adapter?'Auto-benched':sample&&advisor?'Simulated advisor':'Unbound');
    const detail=slot+(a.account_email?' · '+a.account_email:'');
    const extra=[a.failovers?a.failovers+(a.failovers===1?' failover':' failovers'):'',r.vision?'Vision':''].filter(Boolean).join(' · ');
    const identityHtml=`${esc(slot)}${a.account_email?` <span class="slot-sep">·</span> <span class="slot-email">${esc(a.account_email)}</span>`:''}`;
    const balanceHtml=tokenBalance(q);
    const relayCooling=Boolean(balanceHtml&&cooling&&windowName==='cooldown');
    const stateLabel=benched?'BENCHED':cooling?'COOLDOWN':(failed?'FAILED':(started&&draining?'FINISHING TURN':(turnDone?'TURN DONE':((started&&paused)||pausedIdle?'PAUSED':(started?'WORKING':'IDLE')))));
    return `<div class="role-card ${role==='builders'?'builder':advisor?'advisor':'judge'}-card ${state}${relayCooling?' relay-cooldown':''}" data-role-type="${role}">
      <div class="role-top"><b title="${esc(a.model||a.adapter||'')}">${esc(label)}</b><span class="role-tag">${roleTag}</span></div>
      ${vendorRow}
      <small><span class="identity" title="${esc(detail)}">${identityHtml}</span>${esc(extra)}</small>
      <span class="role-state"><i></i><span class="state-pill">${stateLabel}</span>${timer}</span>
      ${balanceHtml||`<span class="gauges">${gauge('5h',q.five_hour_remaining_pct,q.five_hour_resets_at)}${gauge('7d',q.weekly_remaining_pct,q.weekly_resets_at)}</span>`}</div>`;
  }
  const html=d.builders.map((a,i)=>card(a,'builders',i)).join('')+
    d.judges.map((a,i)=>card(a,'judges',i+d.builders.length)).join('')+card(d.advisor_agent||{},'advisor',6);
  if(html!==lastRoles){$('agents').innerHTML=html;lastRoles=html;}
  $('agents').classList.toggle('single-card',$('agents').children.length===1);
  // The unbound advisor card is an invitation, not an assigned team member.
  const totalCards=d.builders.length+d.judges.length+(d.advisor_agent?.adapter?1:0);
  const activeCards=Math.max(0,totalCards-withdrawn.length);
  const qt=$('quickTeam');
  if(qt){
    qt.textContent=`${activeCards}/${totalCards}`;
    qt.className=withdrawn.length?'warn':'good';
  }
  renderQuotaNotice(withdrawn);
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
  $('simulateLive').textContent=tr(simulatedAt?'Stop simulation · Sample quota':'Simulate Live');
  render(latest);
};
let lastToolMarkup;
function render(d){
  const status=d.live_status||{phase:'IDLE',builders:[],judges:[]};
  const epochChanged=latest.project_epoch!==d.project_epoch||latest.runs?.active_workspace.title!==d.runs.active_workspace.title;
  if(epochChanged){
    projectEpoch++;
    if(noticeKind==='completion'||noticeKind==='brief')clearNotice();
    // A poll can win the refresh after a 409. Leave the cancellation visible
    // until the operator explicitly retries a run control.
    $('draftWarning').hidden=draftEpoch===undefined||draftEpoch===d.project_epoch;
    if($('gitModal').open && gitEpoch!==d.project_epoch){
      closeGit();
      tell('Project changed. Reopen Git Sync for the current project.');
    }
    if($('switchModal').open && switchEpoch!==undefined && switchEpoch!==d.project_epoch){
      $('switchError').textContent=tr('Project changed. Close and reopen Switch Project for the current workspace.');
    }
    lastBriefTs='';
    showBenched=false;
    $('answer').textContent='';
    $('question').value='';
    $('plan').hidden=true;
    $('planRun').hidden=true;
  }
  const advisor=d.backend==='demo'?d.copilot||'Demo':d.advisor??d.copilot;
  const advAgent=d.advisor_agent||{};
  const advVendor={agy:'AGY',codex:'Codex',grok:'Grok',claude:'Claude',opencode:'OpenCode'}[String(advisor||'').toLowerCase()]||advisor||'';
  const advModel=advAgent.model?` · ${advAgent.model}`:'';
  const pilotSrc=d.backend==='demo'?'Demo chat · simulated replies':(advVendor?`${advVendor}${advModel} · Read-only`:'');
  if($('pilotLabel').dataset.src!==pilotSrc){$('pilotLabel').dataset.src=pilotSrc;$('pilotLabel').textContent=pilotSrc;}
  const backendSrc=d.backend==='demo'?'Demo':d.backend;
  if($('backendPill').dataset.src!==backendSrc){$('backendPill').dataset.src=backendSrc;$('backendPill').textContent=backendSrc;}
  const simActive=Boolean(d.backend==='demo'&&simulatedAt&&!d.running&&!d.paused);
  $('unbound').hidden=Boolean(d.advisor||(d.backend!=='demo'&&d.copilot)||simActive);
  $('ask').hidden=!advisor;
  $('question').disabled=!advisor;
  $('askBtn').hidden=!advisor;
  $('briefBtn').hidden=!advisor;
  const ab=d.advisor_brief||{};
  if(ab.text&&ab.ts&&ab.ts!==lastBriefTs){
    const notifyBrief=hadInitialLive&&!epochChanged&&!d.running&&!d.paused&&Boolean(lastBriefTs||prevRunningState!==null);
    lastBriefTs=ab.ts;
    $('answer').textContent=ab.text;
    $('plan').hidden=false;
    $('planRun').hidden=false;
    if(notifyBrief)tell('Command Advisor updated the recommended plan.',{kind:'brief'});
  }
  if(d.running||d.paused||simActive){
    if(noticeKind==='completion'||noticeKind==='brief')clearNotice();
  }else if(prevRunningState===true&&!d.running&&!d.paused&&!epochChanged&&!d.worker_error&&!String(d.stop_reason||'').toUpperCase().includes('PAUSE')){
    const lv=d.latest_verdict||{};
    const sc=lv.final_score!=null?`${lv.final_score}/100`:'—';
    if(String(d.stop_reason||'').startsWith('JUDGE_ONLY_DONE')){
      if(ab.running)tell(`Council review finished (${sc}) — updating Command Advisor brief…`,{kind:'completion'});
      else tell(`Council review finished (${sc}).`,{kind:'completion'});
    }else if(lv.final_score!=null){
      const verdictTag=lv.final_pass===true?' · PASS':(lv.final_pass===false?' · FAIL':'');
      tell(`Run finished (${sc}${verdictTag}).`,{kind:'completion'});
    }
  }
  prevRunningState=Boolean(d.running);
  hadInitialLive=true;
  if(!langSync){
    applyLanguage(d.ui_language||'en');
    $('reports').value=d.report_language||'en';
  }
  renderAlerts(d);
  const roleStatus=d.roles_save_error||(d.pending_roles_save?'Role changes queued until the current run finishes.':'');
  if($('rolesNotice').dataset.src!==roleStatus){
    $('rolesNotice').dataset.src=roleStatus;
    $('rolesNotice').textContent=roleStatus;
    $('rolesNotice').hidden=!roleStatus;
  }
  $('remoteAuth').hidden=d.backend==='demo'||!d.mcp_token_required||['localhost','127.0.0.1','[::1]'].includes(location.hostname);
  $('projectAuth').hidden=$('remoteAuth').hidden;
  $('preview').hidden=!d.preview_url;
  $('preview').href=d.preview_url||'';
  const rawPhase=simActive?0:['BUILD_TEAM','MERGE_SYNC','LAYER1_GATE','ZONE2_COUNCIL'].indexOf(status.phase);
  const drainingRun=Boolean(d.running&&d.paused);
  const pausedHold=Boolean(!d.running&&d.paused);
  const phase=pausedHold?(d.resume_stage==='layer1_council'?2:0):rawPhase;
  document.body.classList.toggle('running',(!!d.running||simActive)&&!d.paused);
  const phaseKey=`${phase}:${drainingRun?'draining':(pausedHold?'paused-hold':(d.paused?'paused':'live'))}`;
  if($('pipeline').dataset.phase!==phaseKey){
    $('pipeline').dataset.phase=phaseKey;
    $('pipeline').innerHTML=['Builders','Merge & Git','Layer 1 Gate','Zone 2 Council'].map((label,i)=>{
      const cls=phase===i?(drainingRun?'draining paused':(d.paused?'paused':'active')):phase>i?'done':((drainingRun&&i>Math.max(phase,1))||(pausedHold&&i>phase)?'dimmed':'');
      const num=phase>i?`✓ 0${i+1}`:`0${i+1}`;
      const badge=cls==='active'?'<i class="pipe-dot" aria-hidden="true"></i>':(drainingRun&&phase===i?`<em class="pipe-stop">${phase<2?'Stop after merge':'Stop after review'}</em>`:(pausedHold&&phase===i?'<em class="pipe-stop pipe-paused">Paused</em>':''));
      return `<div class="${cls}"><span>${num}</span><b>${label}</b>${badge}</div>`;
    }).join('');
    if(document.documentElement.lang==='vi')translateTree($('pipeline'));
  }
  renderRoles(d,status);
  const name=d.runs.active_workspace.title.replace(/^Shared Message Board\s*[-—:]?\s*/,'');
  $('foundryName').textContent=name||d.name;
  renderSeparateBoxes(d);
  if(d.worker_error && latest.worker_error!==d.worker_error)tell(d.worker_error);
  const gate=d.account_gate||{};
  let engine='HUD idle', engineCls='status';
  if(d.paused){engine=drainingRun?'Finishing turn':'Paused';engineCls=drainingRun?'status warn is-draining':'status is-paused-hold';}
  else if(d.running){engine='Running';engineCls='status';}
  else if(simActive){engine='Simulating';engineCls='status warn';}
  else if(!gate.demo && gate.ready){engine='Ready to run';engineCls='status';}
  else if(!gate.demo && gate.ready===false){engine='HUD idle';engineCls='status warn';}
  if($('statusPill').dataset.src!==engine){
    $('statusPill').dataset.src=engine;
    $('statusPill').textContent=engine;
    if(document.documentElement.lang==='vi')translateTree($('statusPill'));
  }
  $('statusPill').className=engineCls;
  $('statusPill').title=tr(gate.detail||'The foundry loop is idle. This is not an account login.');
  const accountPill=$('accountPill');
  accountPill.textContent=gate.label||'';
  accountPill.className='status '+(gate.ready?'good':'warn');
  accountPill.title=tr(gate.detail||'');
  const pauseActive=Boolean(d.running||d.paused);
  const pauseBtn=$('pauseBtn');
  pauseBtn.disabled=!pauseActive;
  pauseBtn.classList.toggle('is-idle',!pauseActive);
  pauseBtn.classList.toggle('is-paused',!!d.paused);
  pauseBtn.classList.toggle('is-draining',drainingRun);
  pauseBtn.classList.toggle('is-live',!!d.running&&!d.paused);
  const pauseText=d.paused?'Resume':'Pause';
  if(pauseBtn.dataset.src!==pauseText){
    pauseBtn.dataset.src=pauseText;
    pauseBtn.textContent=pauseText;
    if(document.documentElement.lang==='vi')translateTree(pauseBtn);
  }
  const pauseTitle=pauseActive?(drainingRun?'Cancel pause and continue after this round':(d.paused?(d.resume_stage==='layer1_council'?'Resume from Layer 1 Gate & Zone 2 Council':(d.resume_stage==='build_team'?'Resume next builder round':'Resume the active run')):'Pause after the current step')):(simActive?'Pause applies only to active runs, not live simulation':'Pause is available while a run is active');
  const pauseTitleKey=document.documentElement.lang+':'+pauseTitle;
  if(pauseBtn.dataset.titleKey!==pauseTitleKey){pauseBtn.dataset.titleKey=pauseTitleKey;pauseBtn.title=tr(pauseTitle);}
  renderRunOptions(d);
  syncSwitchModalLabels(Boolean(d.running));
  $('newBtn').disabled=d.running;
  $('gitBtn').disabled=false;
  const available=role=>role.adapter==='custom'||!gate.missing?.includes(role.id);
  const canBuild=gate.demo||(d.builders.length>=2&&d.builders.some(available));
  const canJudge=gate.demo||d.judges.some(available);
  const runBusy=Boolean(d.running||d.paused||simActive||!canBuild);
  const sendRunBtn=$('compose').querySelector('button.primary');
  const sendRunBlocked=Boolean(!canBuild||d.running||d.paused);
  sendRunBtn.disabled=sendRunBlocked;
  const sendRunTitle=drainingRun?'Turn is finishing. Use Note only to queue a directive, or click Resume to cancel pause.':(pausedHold?'Run is paused at checkpoint. Use Note only to add guidance, or click Resume to continue.':(d.running?'A run is already in progress. Use Note only to post guidance to the board.':'Post directive to BOARD.md and start builders'));
  const sendRunTitleKey=document.documentElement.lang+':'+sendRunTitle;
  if(sendRunBtn.dataset.titleKey!==sendRunTitleKey){sendRunBtn.dataset.titleKey=sendRunTitleKey;sendRunBtn.title=tr(sendRunTitle);}
  $('noteBtn').disabled=false;
  $('planRun').disabled=sendRunBlocked||sendingPlan;
  $('startImmediately').disabled=!canBuild;
  if(!canBuild)$('startImmediately').checked=false;
  $('startRunBtn').disabled=runBusy;
  const runState=drainingRun?'draining':d.paused?'paused':(d.running?'run':(simActive?'sim':'idle'));
  if($('startRunBtn').dataset.runState!==runState){
    $('startRunBtn').dataset.runState=runState;
    const runSpan=$('startRunBtn').querySelector('span');
    runSpan.textContent=runState==='draining'?'Finishing turn':runState==='paused'?'Paused':(runState==='run'?'Running…':(runState==='sim'?'Simulating…':'Start Run'));
    if(document.documentElement.lang==='vi')translateTree(runSpan);
  }
  $('judgeBtn').disabled=!!d.running||!!d.resume_stage||!canJudge;
  $('judgeBtn').title=tr(d.resume_stage?'Resume the paused run before starting another run or review.':'Run Layer 1 + Zone 2 Judge Council without running Zone 1 Builders');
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
  $('slotState').innerHTML=pools.map(a=>`<div class="sub">${esc(a.id)} · ${(a.quota?.exhausted&&!a.has_healthy_backup)?'Auto-benched':(a.active_slot?'Slot '+a.active_slot+'/'+a.slot_count:'Cooling down')} · ${a.failovers} failover${a.failovers===1?'':'s'}</div>`).join('');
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
    `<div class="tool"><div><b>${esc(t.name)}</b><p${d.backend==='demo'&&(t.description==='Run the availability tests'||t.description==='Track workspace changes')?' class="sample-description"':''}>${esc(t.description||t.kind)}</p></div>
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
  const shotTotal=d.screenshots.length;
  const shotText=shotTotal?(shotTotal>4?`${shotTotal} shots · scroll`:`${shotTotal} ${shotTotal===1?'shot':'shots'}`):'';
  if($('shotCount').dataset.src!==shotText){$('shotCount').dataset.src=shotText;$('shotCount').textContent=shotText;}
  $('shots').classList.toggle('has-scroll',shotTotal>4);
  if(JSON.stringify(d.screenshots)!==JSON.stringify(latest.screenshots)){
    $('galleryBox').innerHTML=d.screenshots.map(p=>{
      const url='/api/img?path='+encodeURIComponent(p);
      return `<a href="${url}" target="_blank" rel="noopener" title="${esc(p)}"><img src="${url}" alt=""><span>${esc(p)}</span></a>`;
    }).join('');
    requestAnimationFrame(syncShotsScroll);
  }
  if(!d.screenshots.length){$('galleryBox').textContent='No screenshots yet.';$('shots').classList.remove('has-scroll','at-bottom');}
  else syncShotsScroll();
  latest=d;
}
function syncShotsScroll(){
  const box=$('galleryBox');
  const atBottom=box.scrollHeight<=box.clientHeight+4||box.scrollTop+box.clientHeight>=box.scrollHeight-4;
  $('shots').classList.toggle('at-bottom',atBottom);
}
$('galleryBox').addEventListener('scroll',syncShotsScroll,{passive:true});
let pollInFlight=false;
async function refresh({periodic=false}={}){
  if(periodic&&pollInFlight)return;
  const n=++seq;
  pollInFlight=true;
  try{
    const r=await fetch('/api/live',{cache:'no-store'});
    if(!r.ok) throw Error(r.statusText);
    const data=await r.json();
    if(n===seq)render(data);
  }catch(e){
    if(n===seq){
      $('statusPill').className='status bad';
      $('statusPill').textContent='Offline';
    }
    console.error(e);
  }finally{
    if(n===seq)pollInFlight=false;
  }
}
const ERROR_MESSAGES={
  ACTIVE_RUN_STOP_TIMEOUT:'Stop requested, but the active turn is still finishing. Retry or open a separate box.',
  ACTIVE_RUN_IN_PROGRESS:'A build run is currently active. Choose stop and switch or open a separate box.',
  SEPARATE_BOX_LIMIT_REACHED:'Maximum number of parallel separate boxes is already running.',
};
async function post(path,data={}){
  try{
    const url=path.startsWith('/')?path:'/api/'+path;
    const runControl=['/api/start','/api/judge','/api/toggle-pause'].includes(url);
    if(runControl)$('runWarning').hidden=true;
    const headers={'Content-Type':'application/json'};
    const project=url==='/api/new-project'||url==='/api/new-project-upload';
    const token=(project&&$('projectToken').value.trim())||$('operatorToken').value.trim();
    if(token&&(project||url.startsWith('/api/tools/')||url==='/api/settings/runtime'))headers.Authorization='Bearer '+token;
    const r=await fetch(url,{method:'POST',headers,body:JSON.stringify(data)});
    const result=await r.json();
    if(result.error==='PROJECT_CHANGED'){
      await refresh();
      if(project){
        if(newProjectEpoch===data.project_epoch)showProjectChanged();
      }else if(runControl){
        tell('');
        $('runWarning').hidden=false;
        document.querySelector('.project').scrollIntoView({block:'center'});
      }else if(url==='/api/switch'||url==='/api/switch-run'){
        $('switchModal').close();
        tell('Project changed. Select the saved project again for the current workspace.');
      }else if(path.startsWith('/api/git/')){
        closeGit();
        tell('Project changed. Reopen Git Sync for the current project.');
      }else if(path.startsWith('/api/advisor')){
        tell('Project changed. Ask again for the current project.');
      }else{
        if(draftEpoch===data.project_epoch){
          $('draftWarning').hidden=false;
          $('draftWarning').scrollIntoView({block:'nearest'});
        }else{
          tell('Project changed. Nothing sent.');
        }
      }
      return;
    }
    if(!result.ok){
      const rawErr=ERROR_MESSAGES[result.error]||result.message||result.error||r.statusText;
      throw Error(rawErr);
    }
    await refresh();
    return result;
  }catch(e){
    const rawMsg=e.message||'Request failed.';
    const msg=tr(rawMsg);
    if($('accountsModal').open){
      showAccBanner(msg,'warn');
      $('accountsBanner').scrollIntoView({block:'nearest'});
    }else if($('gitModal').open){
      showGitBanner(msg,'warn');
    }else if($('switchModal').open)$('switchError').textContent=msg;
    else if($('toolModal').open)$('toolError').textContent=msg;
    else if($('projectModal').open)$('projectError').textContent=msg;
    else tell(rawMsg,{kind:'error'});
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
// Background refresh must never relabel a draft as belonging to a new project.
let draftEpoch;
$('humanInput').oninput=()=>{
  if(!$('humanInput').value.trim()){
    draftEpoch=undefined;
    $('draftWarning').hidden=true;
  }
  else draftEpoch??=latest.project_epoch;
};
function clearDraft(){
  $('draftWarning').hidden=true;
  $('humanInput').value='';
  draftEpoch=undefined;
}
async function send(run){
  const message=$('humanInput').value.trim();
  if(!message){$('humanInput').focus();return;}
  const epoch=draftEpoch??latest.project_epoch;
  const result=await post('inject',{message,project_epoch:epoch,auto_run:run,extra_rounds:Number($('extraRounds').value)});
  if(result && epoch===latest.project_epoch){
    if($('humanInput').value.trim()===message)clearDraft();
    tell(run?(result.engine_started?(latest.backend==='demo'?'Demo round started. No AI connected.':'Instruction sent.'):'Note saved. No builders started.'):'Note saved.');
  }
}
$('compose').onsubmit=e=>{e.preventDefault();if(!$('compose').querySelector('button.primary').disabled)send(true);};
$('noteBtn').onclick=()=>send(false);
$('pauseBtn').onclick=async()=>{
  const r=await post('toggle-pause',{project_epoch:latest.project_epoch,paused:!latest.paused});
  if(!r)return;
  if(r.resumed_stage==='layer1_council'){
    tell('Resuming from Layer 1 Gate & Zone 2 Council…');
  }else if(r.resumed_stage==='build_team'){
    tell('Resuming next builder round…');
  }else if(r.paused){
    tell(latest.running?'Pause requested.':'Run paused.');
  }else if(r.judge_started||r.engine_started||r.resumed||latest.running){
    tell('Run resumed.');
  }else{
    tell('Pause cleared. Ready to start a new run.');
  }
};
$('judgeBtn').onclick=async()=>{
  $('judgeBtn').disabled=true;
  const r=await post('judge',{project_epoch:latest.project_epoch,mode:'council'});
  if(r)tell(latest.backend==='demo'?'Demo Judge re-run started.':'Zone 2 Judge re-run started (Builders skipped).');
  else{
    const g=latest.account_gate||{};
    const canJ=g.demo||(latest.judges||[]).some(role=>role.adapter==='custom'||!g.missing?.includes(role.id));
    $('judgeBtn').disabled=!!latest.running||!!latest.resume_stage||!canJ;
  }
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
$('startRunBtn').onclick=async()=>{
  $('startRunBtn').disabled=true;
  const r=await post('start',{project_epoch:latest.project_epoch,extra_rounds:Number($('extraRounds').value||3)});
  if(r)tell(latest.backend==='demo'?'Demo round started. No AI connected.':'AI team started.');
  else{
    const g=latest.account_gate||{};
    const canB=g.demo||((latest.builders||[]).length>=2&&(latest.builders||[]).some(role=>role.adapter==='custom'||!g.missing?.includes(role.id)));
    $('startRunBtn').disabled=!!latest.running||!!latest.paused||!canB;
  }
};
let pickedUpload=null; // {kind:'folder'|'zip', files:[File], label:string}
const SKIP_UPLOAD_DIRS=new Set(['.git','node_modules','.venv','venv','.evo-venv','__pycache__','target','dist','build','.next','.nuxt','.tox','.pytest_cache','.mypy_cache','.ruff_cache',
  '.aws','.ssh','.gnupg','.kube','.docker','.darkbox-profiles']);
function canUploadFile(f){
  const parts=String(f.webkitRelativePath||f.name).replaceAll('\\','/').split('/').filter(Boolean);
  return parts.length>0&&parts.every((part,i)=>{
    const name=part.toLowerCase();
    if(SKIP_UPLOAD_DIRS.has(name)||name==='..'||name==='id_rsa'||name==='id_ed25519')return false;
    if(name.startsWith('.env'))return i===parts.length-1&&part==='.env.example';
    return !name.endsWith('.pem')&&!name.endsWith('.key');
  });
}
function showPickedUpload(blocked=false){
  $('projectForm').querySelector('button.primary').disabled=blocked;
  $('uploadPicked').classList.toggle('bad',blocked);
  $('uploadLabel').textContent=pickedUpload?tr(pickedUpload.label):'';
  $('uploadPicked').hidden=!pickedUpload;
}
function clearPickedUpload(){
  pickedUpload=null;
  $('folderPicker').value='';
  $('zipPicker').value='';
  showPickedUpload();
}
function bytesToBase64(buf){
  const bytes=new Uint8Array(buf);
  let out='';
  for(let i=0;i<bytes.length;i+=0x8000) out+=String.fromCharCode(...bytes.subarray(i,i+0x8000));
  return btoa(out);
}
function fmtBytes(n){return n>=1048576?(n/1048576).toFixed(1)+' MB':Math.max(1,Math.round(n/1024))+' KB';}
$('pickFolderBtn').onclick=()=>$('folderPicker').click();
$('pickZipBtn').onclick=()=>$('zipPicker').click();
$('clearUploadBtn').onclick=()=>clearPickedUpload();
$('projectSource').oninput=()=>{if($('projectSource').value.trim())clearPickedUpload();};
$('folderPicker').onchange=()=>{
  const raw=[...($('folderPicker').files||[])];
  if(!raw.length)return;
  const kept=raw.filter(canUploadFile);
  const bytes=kept.reduce((sum,f)=>sum+f.size,0);
  const top=(raw[0]?.webkitRelativePath||'').split('/')[0]||'folder';
  pickedUpload={kind:'folder',files:kept,label:`${top} (${kept.length} ${kept.length===1?'file':'files'} · ${fmtBytes(bytes)})`};
  $('projectSource').value='';
  if(!kept.length)pickedUpload.label='No eligible files. Choose another folder.';
  else if(!$('title').value.trim())$('title').value=top.replace(/[_-]+/g,' ');
  showPickedUpload(!kept.length);
};
$('zipPicker').onchange=()=>{
  const f=$('zipPicker').files?.[0];
  if(!f)return;
  pickedUpload={kind:'zip',files:[f],label:`${f.name} (${fmtBytes(f.size)})`};
  $('projectSource').value='';
  if(!$('title').value.trim())$('title').value=f.name.replace(/\.zip$/i,'').replace(/[_-]+/g,' ');
  showPickedUpload();
};
let newProjectEpoch;
function showProjectChanged(){
  $('projectError').textContent=tr('Project changed. Close and reopen New Project before continuing.');
}
$('projectModal').onclose=()=>{
  if($('projectModal').open)return;
  $('projectToken').value='';
  newProjectEpoch=undefined;
};
$('operatorToken').oninput=()=>{
  $('checkOperator').disabled=!$('operatorToken').value.trim();
  $('operatorStatus').textContent='';
};
$('checkOperator').onclick=async()=>{
  const token=$('operatorToken').value.trim(), status=$('operatorStatus');
  $('checkOperator').disabled=true;
  try{
    const r=await fetch('/api/operator/check',{method:'POST',headers:{Authorization:'Bearer '+token}});
    if(token===$('operatorToken').value.trim()){
      status.textContent=tr(r.ok?'Verified':(r.status===401?'Invalid token':'Cannot check token'));
      status.className=r.ok?'good':'bad';
    }
  }catch{status.textContent=tr('Cannot check token');status.className='bad';}
  finally{$('checkOperator').disabled=!$('operatorToken').value.trim();}
};
$('newBtn').onclick=()=>{
  newProjectEpoch=latest.project_epoch;
  $('projectToken').value='';
  $('projectError').textContent='';
  clearPickedUpload();
  $('startImmediately').checked=false;
  $('projectModal').showModal();
};
$('cancelBtn').onclick=()=>$('projectModal').close();
$('closeBtn').onclick=()=>$('fileModal').close();
let lastGitStatus=null, ghLoginPollTimer=null, gitEpoch;
function closeGit(){
  stopGhLoginPoll();
  gitEpoch=undefined;
  lastGitStatus=null;
  $('gitPushForm').reset();
  $('gitModal').close();
}
function stopGhLoginPoll(){
  if(ghLoginPollTimer){clearInterval(ghLoginPollTimer);ghLoginPollTimer=null;}
}
function showGitBanner(msg,tone=''){
  const el=$('gitBanner');
  el.hidden=!msg;
  el.className='acc-banner'+(tone?' '+tone:'');
  el.textContent=tr(msg||'');
  if(msg&&tone&&$('gitModal').open)$('gitModal').scrollTop=0;
}
function renderGitDeviceBox(sess){
  const box=$('gitDeviceBox');
  if(!box)return;
  if(!sess){box.hidden=true;box.className='device-box';box.innerHTML='';return;}
  box.hidden=false;
  const done=!!sess.logged_in||sess.status==='logged_in';
  const failed=sess.status==='failed';
  box.className='device-box'+(done?' done':failed?' failed':'');
  const badge=done?'<span class="acc-badge ok">Logged in</span>':failed?'<span class="acc-badge off">Failed</span>':'<span class="acc-badge off">Waiting for sign-in…</span>';
  const url=sess.verification_url||'https://github.com/login/device';
  const code=sess.user_code||'';
  box.innerHTML=`
    <div class="device-box-head"><b>GitHub Device Login</b><span class="device-box-actions">${badge}<button type="button" class="slot-rm" id="closeGhBoxBtn" aria-label="Close" title="Close">×</button></span></div>
    <p class="sub">${esc(sess.message||'')}</p>
    ${done?'':`<div>1. Open <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)} ↗</a></div>`}
    ${code&&!done?`<div class="device-code"><span>2. Enter one-time code:</span><span class="device-code-row"><strong>${esc(code)}</strong><button type="button" class="acc-mini" id="copyGhCodeBtn">Copy Code</button></span></div>`:''}
  `;
  const cp=$('copyGhCodeBtn');
  if(cp)cp.onclick=()=>copyText(code,'Copied GitHub device code');
  const cl=$('closeGhBoxBtn');
  if(cl)cl.onclick=()=>{stopGhLoginPoll();renderGitDeviceBox(null);};
}
function renderGitStatus(st){
  // Pull and push return repository metadata only. Retain the last host login check.
  if(!st.git_auth&&lastGitStatus?.git_auth)st={...st,git_auth:lastGitStatus.git_auth};
  lastGitStatus=st;
  const bits=[];
  if(st.is_repo){
    // translateNode skips code/pre, so empty Branch/Remote words stay outside <code>.
    bits.push(`<span><span>Branch:</span> ${st.branch?`<code>${esc(st.branch)}</code>`:'<span>(detached)</span>'}</span>`);
    if(st.head)bits.push(`<span>HEAD: <code>${esc(st.head)}</code></span>`);
    bits.push(`<span><span>Remote:</span> ${st.remote_url?`<code>${esc(st.remote_url)}</code>`:'<span>none</span>'}</span>`);
    if(st.ahead||st.behind)bits.push(`<span>+${st.ahead} / -${st.behind}</span>`);
    bits.push(`<span>Modified: <code>${(st.dirty_code_files||[]).length}</code></span>`);
  }else{
    bits.push('<span>Not a Git repository yet (will initialize on Push).</span>');
  }
  $('gitMeta').innerHTML=bits.join('');
  const ga=st.git_auth||{};
  const authEl=$('gitAuthBadge'), loginBtn=$('gitHubLoginBtn');
  if(st.demo){
    authEl.innerHTML='<span class="acc-badge">Demo · no host Git auth</span>';
    loginBtn.hidden=true;
  }else if(ga.connected&&ga.method==='gh'){
    authEl.innerHTML=`<span class="acc-badge ok">✓ GitHub connected${ga.user?' ('+esc(ga.user)+')':''}</span> <span class="sub">Leave Token blank to push directly.</span>`;
    loginBtn.hidden=true;
  }else if(ga.connected){
    authEl.innerHTML='<span class="acc-badge ok">✓ Host Git credentials ready</span> <span class="sub">Leave Token blank to push directly.</span>';
    loginBtn.hidden=true;
  }else if(ga.gh_installed){
    authEl.innerHTML='<span class="acc-badge off">Not signed in to GitHub on host</span>';
    loginBtn.hidden=false;
  }else{
    authEl.innerHTML='<span class="acc-badge off">No host Git login (paste a one-time PAT or install gh)</span>';
    loginBtn.hidden=true;
  }
  if(st.github_login&&(st.github_login.status==='awaiting_auth'||st.github_login.status==='starting')){
    renderGitDeviceBox(st.github_login);
  }
  $('gitCommits').innerHTML=(st.recent_commits||[]).map(c=>`<li>${esc(st.demo?tr(c):c)}</li>`).join('');
  if(!$('gitRemoteUrl').value.trim()&&/^https:\/\//i.test(st.remote_url||''))$('gitRemoteUrl').value=st.remote_url;
  if(!$('gitPushBranch').value.trim())$('gitPushBranch').value=st.suggested_branch||st.branch||'darkbox/sync';
  const busy=Boolean(st.running||latest.running||st.demo);
  $('gitPullBtn').disabled=busy||!st.has_remote;
  $('gitPushBtn').disabled=busy;
  if(st.demo)showGitBanner('Demo preview: Git pull and push are disabled (Download .zip still works).','');
  else if(st.running||latest.running)showGitBanner('Wait for the current run to finish before pulling or pushing.','warn');
}
async function loadGitStatus(sid=''){
  const epoch=gitEpoch;
  if(!sid)$('gitMeta').textContent=tr('Loading…');
  try{
    const url=sid?'/api/git/status?session_id='+encodeURIComponent(sid):'/api/git/status';
    const r=await fetch(url,{cache:'no-store'});
    const data=await r.json();
    if(!data.ok)throw Error(data.error||r.statusText);
    if(epoch!==gitEpoch||!$('gitModal').open)return null;
    if(data.project_epoch!==epoch){
      closeGit();
      tell('Project changed. Reopen Git Sync for the current project.');
      await refresh();
      return null;
    }
    renderGitStatus(data);
    return data;
  }catch(e){showGitBanner('Failed to read Git status: '+e.message,'warn');return null;}
}
$('gitBtn').onclick=async()=>{
  stopGhLoginPoll();
  showGitBanner('');
  renderGitDeviceBox(null);
  $('gitPrLink').hidden=true;
  gitEpoch=latest.project_epoch;
  lastGitStatus=null;
  $('gitPushForm').reset();
  $('gitPullBtn').disabled=$('gitPushBtn').disabled=true;
  $('gitDownloadZip').href='/api/workspace/download.zip?project_epoch='+gitEpoch;
  $('gitCommits').textContent='';
  $('gitAuthBadge').textContent='';
  $('gitHubLoginBtn').hidden=true;
  $('gitModal').showModal();
  await loadGitStatus();
};
$('closeGitBtn').onclick=closeGit;
$('gitModal').addEventListener('cancel',closeGit);
$('gitRefreshBtn').onclick=()=>loadGitStatus();
$('gitDownloadZip').onclick=async e=>{
  e.preventDefault();
  const link=e.currentTarget, epoch=gitEpoch;
  if(link.ariaBusy==='true'||epoch===undefined)return;
  link.ariaBusy='true';
  try{
    const response=await fetch(link.href,{cache:'no-store'});
    if(epoch!==gitEpoch)return;
    if(response.status===409){
      closeGit();
      tell('Project changed. Reopen Git Sync for the current project.');
      await refresh();
      return;
    }
    if(!response.ok){
      const {error,file,line}=await response.json();
      if(epoch!==gitEpoch)return;
      if(error?.startsWith('Secret hygiene')){
        showGitBanner('ZIP download blocked. Remove tokens or private keys from your files and try again.','warn');
        if(file&&line){
          const location=document.createElement('strong');
          location.textContent=file+' · '+(document.documentElement.lang==='vi'?'dòng ':'line ')+line;
          $('gitBanner').prepend(location,document.createElement('br'));
        }
      }else showGitBanner(error||'Could not download ZIP. Try again.','warn');
      return;
    }
    const data=await response.blob();
    if(epoch!==gitEpoch)return;
    const save=document.createElement('a');
    save.download=response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1]||'workspace.zip';
    save.href=URL.createObjectURL(data);
    save.click();
    setTimeout(()=>URL.revokeObjectURL(save.href),30000);
    showGitBanner('ZIP download started.','good');
  }catch{
    if(epoch===gitEpoch)showGitBanner('Could not download ZIP. Try again.','warn');
  }finally{link.ariaBusy='false';}
};
$('gitHubLoginBtn').onclick=async()=>{
  stopGhLoginPoll();
  $('gitHubLoginBtn').disabled=true;
  renderGitDeviceBox({status:'starting',verification_url:'https://github.com/login/device',user_code:'',logged_in:false,message:'Starting GitHub Device Login…'});
  try{
    const res=await post('/api/git/login',{});
    if(!res||!res.session){renderGitDeviceBox(null);return;}
    renderGitDeviceBox(res.session);
    if(!res.session.logged_in){
      const sid=res.session.session_id;
      ghLoginPollTimer=setInterval(async()=>{
        if(!$('gitModal').open){stopGhLoginPoll();return;}
        const st=await loadGitStatus(sid);
        if(st?.github_login){
          renderGitDeviceBox(st.github_login);
          if(st.github_login.logged_in||st.github_login.status==='failed'){
            stopGhLoginPoll();
            if(st.github_login.logged_in)showGitBanner(st.github_login.message||'Signed in to GitHub.','good');
          }
        }
      },2000);
    }
  }finally{$('gitHubLoginBtn').disabled=false;}
};
$('gitUsePrBranch').onclick=()=>{if(lastGitStatus)$('gitPushBranch').value=lastGitStatus.suggested_branch||'darkbox/sync';};
$('gitUseCurBranch').onclick=()=>{if(lastGitStatus)$('gitPushBranch').value=lastGitStatus.branch||'main';};
$('gitPullBtn').onclick=async()=>{
  $('gitPullBtn').disabled=true;
  $('gitPrLink').hidden=true;
  showGitBanner('Pulling latest commits from origin…');
  try{
    const epoch=gitEpoch;
    const res=await post('/api/git/pull',{project_epoch:epoch,token:$('gitToken').value});
    if(epoch!==gitEpoch)return;
    $('gitToken').value='';
    if(res){
      if(res.status)renderGitStatus(res.status);
      showGitBanner(res.message||'Pulled latest commits.','good');
    }
  }finally{$('gitPullBtn').disabled=false;}
};
$('gitPushForm').onsubmit=async e=>{
  e.preventDefault();
  $('gitPushBtn').disabled=true;
  $('gitPrLink').hidden=true;
  showGitBanner('Checking secret hygiene and pushing to Git…');
  try{
    const remoteInput=$('gitRemoteUrl').value.trim();
    const epoch=gitEpoch;
    const res=await post('/api/git/push',{
      project_epoch:epoch,
      branch:$('gitPushBranch').value.trim(),
      remote_url:remoteInput===(lastGitStatus?.remote_url||'')?'':remoteInput,
      commit_message:$('gitCommitMsg').value.trim(),
      token:$('gitToken').value,
    });
    if(epoch!==gitEpoch)return;
    $('gitToken').value='';
    if(res){
      if(res.status)renderGitStatus(res.status);
      showGitBanner(res.message||'Pushed to Git.','good');
      if(res.pr_url){
        $('gitPrLink').href=res.pr_url;
        $('gitPrLink').hidden=false;
      }
    }
  }finally{$('gitPushBtn').disabled=false;}
};
$('projectForm').onsubmit=async e=>{
  e.preventDefault();
  // Reject a known stale form before reading files. The server checks again after upload.
  if(!Number.isSafeInteger(newProjectEpoch)||newProjectEpoch!==latest.project_epoch){
    showProjectChanged();
    return;
  }
  if(pickedUpload&&!pickedUpload.files.length)return;
  const title=$('title').value.trim(), goal=$('goal').value.trim(), source=$('projectSource').value.trim(), vcmd=$('projectVerify').value.trim();
  const startNow=Boolean($('startImmediately').checked);
  if(!title){
    $('projectError').textContent='Enter a project name.';
    $('title').focus();
    return;
  }
  const submitBtn=$('projectForm').querySelector('button.primary');
  submitBtn.disabled=true;
  $('projectError').textContent='';
  try{
    const payload={title,goal,project_epoch:newProjectEpoch,auto_run:startNow&&!!goal,extra_rounds:Number($('extraRounds').value||3)};
    if(vcmd)payload.verify_cmd=vcmd;
    let res;
    if(pickedUpload){
      if(pickedUpload.kind==='zip'){
        const buf=await pickedUpload.files[0].arrayBuffer();
        payload.zip_b64=bytesToBase64(buf);
      }else{
        const items=[];
        for(const f of pickedUpload.files){
          const buf=await f.arrayBuffer();
          items.push({path:String(f.webkitRelativePath||f.name).replaceAll('\\','/'),b64:bytesToBase64(buf)});
        }
        payload.files=items;
      }
      res=await post('new-project-upload',payload);
    }else{
      if(source)payload.source=source;
      res=await post('new-project',payload);
    }
    if(res){
      $('projectModal').close();
      $('projectForm').reset();
      clearPickedUpload();
      clearDraft();
      if(res.engine_started)tell(res.imported?'Project imported and AI team started.':'Project created and AI team started.');
      else tell(res.imported?'Project imported. Click Start Run when ready.':'Project ready. Click Start Run when ready.');
    }
  }finally{
    submitBtn.disabled=false;
  }
};
function syncSwitchModalLabels(runningNow=Boolean(latest.running)){
  $('switchRunning').hidden=!runningNow;
  const separateStarted=$('switchModal').dataset.separateStarted==='1';
  const stopTxt=runningNow?'Stop, Archive & Switch Here':'Archive & Switch Here';
  const sepTxt=separateStarted?'Separate Box Running':(runningNow?'Keep Running & Open Separate Box':'Open in Separate Box');
  if($('stopSwitch').dataset.src!==stopTxt){
    $('stopSwitch').dataset.src=stopTxt;
    $('stopSwitch').textContent=stopTxt;
    if(document.documentElement.lang==='vi')translateTree($('stopSwitch'));
  }
  if($('spawnSeparate').dataset.src!==sepTxt){
    $('spawnSeparate').dataset.src=sepTxt;
    $('spawnSeparate').textContent=sepTxt;
    if(document.documentElement.lang==='vi')translateTree($('spawnSeparate'));
  }
  $('spawnSeparate').disabled=separateStarted;
}
function renderRunOptions(d){
  const runs=d.runs.archived_runs, select=$('runSelect');
  const archives=document.documentElement.lang+JSON.stringify(runs.map(r=>r.name));
  if(select.dataset.archives!==archives){
    select.dataset.archives=archives;
    const opts=[new Option(tr(runs.length?'Select saved project':'No archived projects'),'')];
    for(const r of runs.slice().reverse()){
      const raw=r.name.replace(/^\d{8}_\d{6}_/,'').replaceAll('_',' ');
      const title=(d.backend==='demo'&&raw==='Status page')?tr('Status page'):raw;
      opts.push(new Option(title+' ('+tr('archived')+')',r.name));
    }
    select.replaceChildren(...opts);
    select.value='';
    select.disabled=!runs.length;
  }
}
let switchEpoch;
function openSwitchModal(){
  const select=$('runSelect'),modal=$('switchModal');
  if(!select.value)return;
  switchEpoch=latest.project_epoch;
  modal.dataset.run=select.value;
  delete modal.dataset.separateStarted;
  $('switchCurrent').textContent=$('foundryName').textContent;
  $('switchTarget').textContent=select.selectedOptions[0].text;
  $('switchError').textContent='';
  $('separateLink').hidden=true;
  $('spawnSeparate').disabled=false;
  syncSwitchModalLabels(Boolean(latest.running));
  $('cancelSwitch').textContent='Cancel';
  if(document.documentElement.lang==='vi')translateTree($('cancelSwitch'));
  modal.showModal();
}
$('runSelect').onchange=()=>openSwitchModal();
$('cancelSwitch').onclick=()=>$('switchModal').close();
$('switchModal').onclose=()=>{
  // A queued close can arrive after the user has opened a new confirmation.
  if($('switchModal').open)return;
  $('runSelect').value='';switchEpoch=undefined;
};
$('switchModal').oncancel=e=>{if($('cancelSwitch').disabled)e.preventDefault();};
async function switchProject(mode){
  const modal=$('switchModal'),buttons=modal.querySelectorAll('button');
  buttons.forEach(b=>b.disabled=true);
  $('switchError').textContent='';
  try{
    const result=await post('switch',{run_name:modal.dataset.run,mode,project_epoch:switchEpoch});
    if(!result)return;
    if(mode==='spawn_separate'){
      modal.dataset.separateStarted='1';
      syncSwitchModalLabels(Boolean(latest.running));
      const link=$('separateLink');
      link.href=result.url;
      link.hidden=false;
      $('cancelSwitch').textContent=tr('Close');
      link.focus();
    }else{
      clearDraft();
      modal.close();
    }
  }finally{buttons.forEach(b=>b.disabled=(b.id==='spawnSeparate'&&modal.dataset.separateStarted==='1'));}
}
$('stopSwitch').onclick=()=>switchProject('stop_and_switch');
$('spawnSeparate').onclick=()=>switchProject('spawn_separate');
let accountsDraft=null, devicePollTimer=null, activeDeviceSession=null, autoQuotaTimers=[];
function stopAutoQuotaTimers(){
  for(const t of autoQuotaTimers)clearTimeout(t);
  autoQuotaTimers=[];
}
function stopDevicePoll(){
  if(devicePollTimer){clearInterval(devicePollTimer);devicePollTimer=null;}
}
function scheduleAutoQuotaPoll(){
  stopAutoQuotaTimers();
  if(!accountsDraft||accountsDraft.demo||!$('accountsModal').open)return;
  const needsQuota=(accountsDraft.vendors||[]).some(v=>
    ['codex','agy','grok'].includes(v.adapter)&&(v.slots||[]).some(s=>{
      if(!s.authenticated)return false;
      const q=s.quota||{};
      return !Number.isFinite(q.five_hour_pct)&&!Number.isFinite(q.weekly_pct)&&!Number.isFinite(q.remaining_tokens);
    })
  );
  if(!needsQuota)return;
  for(const ms of [3500,8500]){
    autoQuotaTimers.push(setTimeout(()=>{if($('accountsModal').open)loadAccounts(true);},ms));
  }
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
function mountDeviceBox(sess){
  const box=$('codexDeviceBox'), fallback=$('deviceBoxFallback');
  if(!box||!fallback)return;
  if(!sess||box.hidden){
    if(box.parentElement!==fallback)fallback.appendChild(box);
    fallback.hidden=true;
    return;
  }
  const ad=String(sess.adapter||'codex').toLowerCase();
  const slot=String(sess.slot_dir||'');
  const tail=slot.split('/').pop()||slot;
  const card=$('accountsList')?.querySelector(`.acc-card[data-vendor="${CSS.escape(ad)}"]`);
  let anchor=null;
  if(card){
    const rows=[...card.querySelectorAll('.slot-row[data-slot-path]')];
    anchor=rows.find(r=>r.dataset.slotPath===slot)||rows.find(r=>(r.dataset.slotPath||'').split('/').pop()===tail)||null;
  }
  if(anchor){
    anchor.insertAdjacentElement('afterend',box);
    fallback.hidden=true;
  }else if(card&&card.querySelector('.acc-slots')){
    card.querySelector('.acc-slots').appendChild(box);
    fallback.hidden=true;
  }else{
    if(box.parentElement!==fallback)fallback.appendChild(box);
    fallback.hidden=false;
  }
}
function renderDeviceBox(sess){
  const box=$('codexDeviceBox');
  if(!box)return;
  if(!sess){
    activeDeviceSession=null;
    box.hidden=true;
    box.className='device-box';
    box.innerHTML='';
    mountDeviceBox(null);
    return;
  }
  activeDeviceSession=sess;
  box.hidden=false;
  const ad=String(sess.adapter||'codex').toLowerCase();
  const adLabel={grok:'Grok',agy:'AGY',opencode:'OpenCode',claude:'Claude',codex:'Codex'}[ad]||ad;
  const closeBtn=`<button type="button" class="slot-rm" id="closeDeviceBoxBtn" aria-label="Close" title="Close">×</button>`;
  const fmtInlineCode=s=>esc(tr(String(s||''))).replace(/\x60([^\x60\n]+)\x60/g,'<code>$1</code>');
  if(sess.login_mode==='manual_cmd'){
    const v=(accountsDraft?.vendors||[]).find(item=>item.adapter===ad)||{adapter:ad,login_cmd:`${ad} login`,install_hint:''};
    const p=sess.slot_dir||'';
    const cmd=slotLoginCommand(v,p);
    const psCmd=slotLoginCommandPs(v,p);
    const fmtCmd=s=>esc(s).replace(/([/\\=])/g,'$1<wbr>');
    box.className='device-box manual-box';
    box.innerHTML=`
      <div class="device-box-head"><b>${esc(adLabel)} Terminal Login (${esc(p)})</b><span class="device-box-actions">${closeBtn}</span></div>
      <p class="sub" data-inline-code="1">${fmtInlineCode(sess.message||'Run this command in your host terminal to sign in this isolated profile:')}</p>
      <div class="device-cmd-block"><div class="device-cmd-head"><span class="sub">macOS / Linux (bash/zsh):</span><button type="button" class="acc-mini" data-copy-slot-cmd="inline" id="copyManualCmdBtn">Copy</button></div><span class="acc-cmd"><code>${fmtCmd(cmd)}</code></span></div>
      <div class="device-cmd-block"><div class="device-cmd-head"><span class="sub">Windows (PowerShell):</span><button type="button" class="acc-mini" data-copy-slot-ps="inline" id="copyManualPsBtn">Copy</button></div><span class="acc-cmd"><code>${fmtCmd(psCmd)}</code></span></div>
    `;
    const cp=$('copyManualCmdBtn');
    if(cp)cp.onclick=()=>copyText(cmd,`Copied login command for ${String(p).split('/').pop()||p}`);
    const cpPs=$('copyManualPsBtn');
    if(cpPs)cpPs.onclick=()=>copyText(psCmd,`Copied login command for ${String(p).split('/').pop()||p}`);
    const dismissBtn=$('closeDeviceBoxBtn');
    if(dismissBtn)dismissBtn.onclick=()=>{stopDevicePoll();renderDeviceBox(null);};
    mountDeviceBox(sess);
    return;
  }
  const done=!!sess.logged_in||sess.status==='logged_in';
  const failed=sess.status==='failed';
  const starting=sess.status==='starting';
  const pasteMode=sess.login_mode==='paste_code'||ad==='agy';
  box.className='device-box'+(done?' done':failed?' failed':'');
  const badge=done?'<span class="acc-badge ok">Logged in</span>':failed?'<span class="acc-badge off">Failed</span>':(sess.status==='completing'?'<span class="acc-badge off">Verifying…</span>':'<span class="acc-badge off">Waiting for browser login…</span>');
  const defaultUrl=ad==='codex'?'https://auth.openai.com/codex/device':(ad==='grok'?'https://accounts.x.ai/oauth2/device':'');
  const url=sess.verification_url||defaultUrl;
  const code=sess.user_code||'';
  const retryBtn=failed?`<button type="button" class="acc-mini" id="retryDeviceLoginBtn">Retry</button>`:'';
  const step1=!done&&!starting&&url?`<div>1. Open <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)} ↗</a></div>`:'';
  const step2=done||starting?'':(pasteMode
    ?`<form class="device-paste" id="pasteCodeForm"><input id="pasteCodeInput" required autocomplete="off" placeholder="Paste authorization code or callback URL"><button type="submit" class="acc-mini primary" id="submitPasteCodeBtn">Submit Code</button></form>`
    :(code?`<div class="device-code"><span>2. Enter one-time code:</span><strong>${esc(code)}</strong><button type="button" class="acc-mini" id="copyDeviceCodeBtn">Copy Code</button></div>`:''));
  box.innerHTML=`
    <div class="device-box-head"><b>${esc(adLabel)} Device Login (${esc(sess.slot_dir)})</b><span class="device-box-actions">${badge}${retryBtn}${closeBtn}</span></div>
    <p class="sub" data-inline-code="1">${fmtInlineCode(sess.message||'')}</p>
    ${step1}${step2}
  `;
  const copyBtn=$('copyDeviceCodeBtn');
  if(copyBtn) copyBtn.onclick=()=>copyText(code,`Copied ${adLabel} device code`);
  const pasteForm=$('pasteCodeForm');
  if(pasteForm){
    pasteForm.onsubmit=async e=>{
      e.preventDefault();
      const val=$('pasteCodeInput')?.value.trim()||'';
      if(!val)return;
      const btn=$('submitPasteCodeBtn');
      if(btn)btn.disabled=true;
      const res=await post('/api/accounts/connect',{action:'submit_device_code',session_id:sess.session_id,code:val});
      if(btn)btn.disabled=false;
      if(res?.session){
        renderDeviceBox(res.session);
        if(res.accounts){mergeAccountStatusPreservingDraft(res.accounts);renderAccountsModal();}
        if(res.session.logged_in){stopDevicePoll();scheduleAutoQuotaPoll();}
      }
    };
  }
  const dismissBtn=$('closeDeviceBoxBtn');
  if(dismissBtn) dismissBtn.onclick=()=>{stopDevicePoll();renderDeviceBox(null);};
  const retry=$('retryDeviceLoginBtn');
  if(retry) retry.onclick=()=>{
    const v=(accountsDraft?.vendors||[]).find(item=>item.adapter===ad);
    if(v)startCodexDeviceLogin(v,sess.slot_dir);
  };
  mountDeviceBox(sess);
}
const MIN_SLOTS_WARN='Select at least two Primary Builder accounts. Backup accounts only step in on errors or quota limits.';
function ensureAssignments(v){
  if(!v.slot_assignments||typeof v.slot_assignments!=='object'){
    v.slot_assignments={};
    const bp=(v.role_profiles?.builder||[]), jp=(v.role_profiles?.judge||[]), cp=(v.role_profiles?.copilot||[]);
    const bn=Math.max(1,Number(v.peer_counts?.builder||1)), jn=Math.max(1,Number(v.peer_counts?.judge||1));
    if(v.roles?.builder) bp.forEach((p,i)=>{v.slot_assignments[p]=i<bn?'builder_primary':'builder_backup';});
    if(v.roles?.judge) jp.forEach((p,i)=>{v.slot_assignments[p]=i<jn?'judge_primary':'judge_backup';});
    if(v.roles?.copilot&&cp[0]) v.slot_assignments[cp[0]]='advisor';
  }
  for(const p of v.profile_dirs){
    if(!(p in v.slot_assignments)) v.slot_assignments[p]='';
  }
  return v.slot_assignments;
}
function syncDerivedFromAssignments(v){
  const a=ensureAssignments(v);
  const bp=[], bb=[], jp=[], jb=[], ap=[], ab=[];
  for(const p of v.profile_dirs){
    const k=a[p]||'';
    if(k==='builder_primary')bp.push(p);
    else if(k==='builder_backup')bb.push(p);
    else if(k==='judge_primary')jp.push(p);
    else if(k==='judge_backup')jb.push(p);
    else if(k==='advisor')ap.push(p);
    else if(k==='advisor_backup')ab.push(p);
  }
  v.roles={builder:bp.length>0,judge:jp.length>0,copilot:ap.length>0};
  v.peer_counts={builder:bp.length,judge:jp.length};
  v.role_profiles={builder:[...bp,...bb],judge:[...jp,...jb],copilot:[...ap,...ab]};
  return {bp,bb,jp,jb,ap,ab};
}
function updateAccountsSummary(){
  if(!accountsDraft)return;
  let bs=0, bBack=0, js=0, jBack=0;
  let advisorAd='';
  let backupWarn='';
  const selectedAuth=[];
  for(const v of accountsDraft.vendors){
    const {bp,bb,jp,jb,ap,ab}=syncDerivedFromAssignments(v);
    bs+=bp.length; bBack+=bb.length;
    js+=jp.length; jBack+=jb.length;
    if(ap.length) advisorAd=v.adapter;
    if(!backupWarn && bb.length && !bp.length) backupWarn=`Select at least one Primary Builder account for ${v.adapter} before assigning a Backup.`;
    if(!backupWarn && jb.length && !jp.length) backupWarn=`Select at least one Primary Judge account for ${v.adapter} before assigning a Backup.`;
    for(const p of [...bp,...bb,...jp,...jb,...ap,...ab]){
      selectedAuth.push(v.slots.some(s=>s.path===p&&s.authenticated));
    }
  }
  accountsDraft.copilot_adapter=advisorAd;
  const loggedIn=selectedAuth.filter(Boolean).length;
  const login=$('profileStatus');
  login.textContent=selectedAuth.length ? (accountsDraft.demo?'Demo · ':'')+loggedIn+'/'+selectedAuth.length+' selected profiles with login' : 'No profiles selected';
  login.className=loggedIn<selectedAuth.length?'warn':'';
  const bTxt=`${bs} builder${bs===1?'':'s'}${bBack?` (+${bBack} backup)`:''}`;
  const jTxt=`${js} judge${js===1?'':'s'}${jBack?` (+${jBack} backup)`:''}`;
  $('accountsSummary').textContent=`Selected: ${bTxt} · ${jTxt}`+(advisorAd?' · Advisor: '+advisorAd:'');
  $('copilotNoneRadio').disabled=!advisorAd;
  $('copilotNoneRadio').checked=!advisorAd;
  if(backupWarn){
    showAccBanner(backupWarn,'warn');
  }else if(bs<2){
    showAccBanner(MIN_SLOTS_WARN,'warn');
  }else if($('accountsBanner').dataset.minimumWarning==='true' || $('accountsBanner').textContent.includes('before assigning a Backup')){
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
  ensureAssignments(v)[next]='';
  if(!v.slots.some(s=>s.path===next))v.slots.push({path:next,authenticated:false,source:'none'});
  return next;
}
function slotLoginCommand(v,p){
  const clean=String(p||'').replace(/\/+$/,'');
  const hp=clean.startsWith('~/')?'$HOME/'+clean.slice(2):clean;
  // Bash expands assignments left to right. Resolve the vendor path before changing HOME.
  const extra=v.adapter==='codex'?`CODEX_HOME="${hp}" `:(v.adapter==='grok'?`GROK_HOME="${hp}/.grok" `:(v.adapter==='claude'?`CLAUDE_CONFIG_DIR="${hp}/.claude" `:''));
  return `${extra}HOME="${hp}" ${v.login_cmd}`;
}
function slotLoginCommandPs(v,p){
  const clean=String(p||'').replace(/[\\/]+$/,'');
  const win=clean.startsWith('~/')?'$env:USERPROFILE\\'+clean.slice(2).replaceAll('/','\\'):clean.replaceAll('/','\\');
  const save=['$oh=$env:HOME','$ou=$env:USERPROFILE'];
  const apply=['$env:HOME=$p','$env:USERPROFILE=$p'];
  const restore=['$env:HOME=$oh','$env:USERPROFILE=$ou'];
  if(v.adapter==='codex'){
    save.push('$oc=$env:CODEX_HOME');
    apply.push('$env:CODEX_HOME=$p');
    restore.push('$env:CODEX_HOME=$oc');
  }else if(v.adapter==='grok'){
    save.push('$og=$env:GROK_HOME');
    apply.push('$env:GROK_HOME="$p\\.grok"');
    restore.push('$env:GROK_HOME=$og');
  }else if(v.adapter==='claude'){
    save.push('$occ=$env:CLAUDE_CONFIG_DIR');
    apply.push('$env:CLAUDE_CONFIG_DIR="$p\\.claude"');
    restore.push('$env:CLAUDE_CONFIG_DIR=$occ');
  }
  return `$p="${win}"; ${save.join('; ')}; try { ${apply.join('; ')}; ${v.login_cmd} } finally { ${restore.join('; ')} }`;
}
function renderAccountsModal(){
  if(!accountsDraft)return;
  const d=accountsDraft;
  $('accountsModeBadge').textContent=d.demo?'Demo · nothing written':(d.config_path?'Live config':'Memory only');
  $('accountsModeBadge').title=d.config_path||'';
  $('saveAccountsBtn').textContent=d.demo?'Preview only':(d.config_path?'Save Roles to foundry.toml':'Apply in Memory');
  $('saveHint').textContent=d.pending_roles_save?'Saving again replaces the queued changes.':d.demo?'Demo only. foundry.toml is not written.':(d.config_path?'Writes '+d.config_path+' and reloads the roster.':'Changes last until shutdown. To save roles, start with foundry -c foundry.toml serve and assign them there.');
  $('accountsSubtitle').textContent=d.demo
    ?'Interactive preview: test account roles and connect actions safely without touching host files.'
    :`Manage all 5 CLIs (${d.backend} builders · ${d.judge_backend} judges) without hand-editing foundry.toml.`;
  const jbMode=d.judge_backend==='docker'?'docker':'host';
  const dockerCloudOn=Boolean(d.allow_oauth_egress&&d.docker_network==='bridge');
  if($('judgeBackendSel'))$('judgeBackendSel').value=jbMode;
  if($('dockerCloudChk'))$('dockerCloudChk').checked=dockerCloudOn;
  if($('runtimeSummary')){
    const rtTxt=`Judge: ${jbMode==='docker'?'Docker':'Host'} · Docker OAuth: ${dockerCloudOn?'On':'Off'}`;
    if($('runtimeSummary').dataset.src!==rtTxt){
      $('runtimeSummary').dataset.src=rtTxt;
      $('runtimeSummary').textContent=rtTxt;
      if(document.documentElement.lang==='vi')translateTree($('runtimeSummary'));
    }
  }
  const nowSec=Date.now()/1000;
  const fmtLeft=ep=>{
    if(!ep||ep<=nowSec)return '';
    const s=Math.max(60,Math.round(ep-nowSec));
    const d=Math.floor(s/86400), h=Math.floor((s%86400)/3600), m=Math.floor((s%3600)/60);
    if(d>0)return `${d}d${String(h).padStart(2,'0')}h`;
    if(h>0)return `${h}h${String(m).padStart(2,'0')}m`;
    return `${Math.max(1,m)}m`;
  };
  const fmtWindowQuota=q=>{
    if(!q)return '';
    const bits=[];
    if(Number.isFinite(q.five_hour_pct)){
      const h5Left=fmtLeft(q.five_hour_resets_at||(q.exhausted_window==='5h'?q.resets_at:null));
      bits.push(h5Left?`5h ${Math.round(q.five_hour_pct)}% (${h5Left})`:`5h ${Math.round(q.five_hour_pct)}%`);
    }
    if(Number.isFinite(q.weekly_pct)){
      const w7Left=fmtLeft(q.weekly_resets_at||(q.exhausted_window==='7d'?q.resets_at:null));
      bits.push(w7Left?`7d ${Math.round(q.weekly_pct)}% (${w7Left})`:`7d ${Math.round(q.weekly_pct)}%`);
    }
    return bits.join(' · ');
  };
  const slotName=p=>String(p||'').split('/').pop()||p;
  const quotaAlerts=[], missingLogins=[];
  const devBox=$('codexDeviceBox'), devFallback=$('deviceBoxFallback');
  if(devBox&&devFallback&&$('accountsList').contains(devBox))devFallback.appendChild(devBox);
  $('accountsList').innerHTML=d.vendors.map((v,idx)=>{
    const {bp,bb,jp,jb,ap}=syncDerivedFromAssignments(v);
    const connBadge=v.connected?'<span class="acc-badge ok">Connected</span>':'<span class="acc-badge off">Not logged in</span>';
    const srcBits=[];
    if(!v.installed&&!d.demo) srcBits.push('CLI not on PATH');
    if(v.home_auth_detected) srcBits.push('$HOME session');
    if(v.isolated_profile_count>0) srcBits.push(`${v.isolated_profile_count} isolated profile${v.isolated_profile_count===1?'':'s'}`);
    if(bp.length||bb.length) srcBits.push(`${bp.length} builder${bp.length===1?'':'s'}${bb.length?` + ${bb.length} backup`:''}`);
    if(jp.length||jb.length) srcBits.push(`${jp.length} judge${jp.length===1?'':'s'}${jb.length?` + ${jb.length} backup`:''}`);
    if(ap.length) srcBits.push('Advisor');
    if(!srcBits.length) srcBits.push(v.connected?'Profile ready':'0 isolated profiles');
    // The API groups profiles by role after saving. Keep numbered demo rows in
    // their original order without reordering the underlying failover pool.
    const rows=v.profile_dirs.map((p,si)=>({p,si}));
    if(d.demo)rows.sort((a,b)=>a.p.localeCompare(b.p,'en',{numeric:true}));
    const slotsHtml=rows.map(({p,si})=>{
      const detail=(v.slots||[]).find(s=>s.path===p);
      const authed=!!detail?.authenticated;
      const curRole=v.slot_assignments[p]||'';
      const q=detail?.quota||null;
      const balance=tokenBalance(q);
      const exhausted=!!q?.exhausted;
      const low=!!q?.low;
      const shortName=String(p||'').split('/').pop()||p;
      let pillCls='slot-pill', mark=authed?'✓':'○', markCls=authed?'good':'', qBadge='';
      if(!authed&&curRole){
        pillCls+=' slot-exhausted'; mark='⚠'; markCls='bad';
        qBadge='<span class="slot-q bad">No login</span>';
        missingLogins.push(shortName);
      }else if(balance){
        qBadge=balance;
        if(exhausted&&q.exhausted_window==='cooldown'){
          pillCls+=' slot-low'; mark='⏳'; markCls='warn';
          const left=fmtLeft(q.resets_at);
          const cdTxt=left?`Cooldown · ${left}`:'Cooldown';
          qBadge+=`<span class="slot-q warn" title="Short API rate-limit pause — auto-retries automatically">${esc(cdTxt)}</span>`;
        }else if(exhausted){
          pillCls+=' slot-exhausted'; mark='⛔'; markCls='bad';
          if(curRole)quotaAlerts.push(shortName+' ('+tr('Token reserve reached')+')');
        }
      }else if(exhausted){
        pillCls+=' slot-exhausted'; mark='⛔'; markCls='bad';
        const left=fmtLeft(q.resets_at);
        const winTxt=fmtWindowQuota(q);
        let txt='';
        if(q.exhausted_window==='cooldown'){
          const cd=left?`Cooldown · ${left}`:'Cooldown';
          txt=winTxt?`${cd} · ${winTxt}`:cd;
        }else if(winTxt){
          txt=winTxt;
        }else{
          const w=q.exhausted_window==='7d'?'0% 7d':(q.exhausted_window==='5h'?'0% 5h':'Cooldown');
          txt=left?`${w} · ${left}`:w;
        }
        qBadge=`<span class="slot-q bad" title="Exhausted — auto-failover or auto-benched during runs">${esc(txt)}</span>`;
        if(curRole)quotaAlerts.push(`${shortName} (${txt})`);
      }else if(low){
        pillCls+=' slot-low';
        const txt=fmtWindowQuota(q);
        if(txt)qBadge=`<span class="slot-q warn" title="Low quota — time in parentheses is reset countdown">${esc(txt)}</span>`;
      }else if(q&&(Number.isFinite(q.five_hour_pct)||Number.isFinite(q.weekly_pct))){
        const txt=fmtWindowQuota(q);
        if(txt)qBadge=`<span class="slot-q ok" title="Remaining quota — time in parentheses is reset countdown">${esc(txt)}</span>`;
      }
      const rm=v.profile_dirs.length>1?`<button type="button" class="slot-rm" title="Remove account slot" data-rm-slot="${idx}:${si}" aria-label="Remove slot ${esc(p)}">×</button>`:'';
      const identity=p+(authed&&detail.email?' · '+detail.email:'');
      const pill=`<span class="${pillCls}"><span class="${markCls}">${mark}</span><span class="identity" title="${esc(identity)}">${esc(p)}${authed&&detail.email?' <span class="slot-email">· '+esc(detail.email)+'</span>':''}</span>${qBadge}</span>`;
      const adTitle={grok:'Grok',agy:'AGY',opencode:'OpenCode',claude:'Claude',codex:'Codex'}[v.adapter]||v.adapter;
      const canInline=Boolean(v.supports_device_login&&(v.installed||d.demo));
      const rowLogin=canInline
        ?`<button type="button" class="acc-mini slot-login${authed?'':' primary'}" data-device-slot="${idx}:${si}" aria-label="Device Login for ${esc(p)}" title="Run ${esc(adTitle)} Device Login for ${esc(p)}">${authed?'Re-login':'Sign in'}</button>`
        :`<button type="button" class="acc-mini slot-login${authed?'':' primary'}" data-manual-slot="${idx}:${si}" aria-label="Show login command for ${esc(p)}" title="${esc(slotLoginCommand(v,p))}">${authed?'Re-login':'Sign in'}</button>`;
      const rowClone=authed
        ?`<button type="button" class="acc-mini slot-clone" data-clone-slot="${idx}:${si}" aria-label="Clone profile ${esc(p)}" title="Clone this login into a new independent profile folder (shares upstream quota; assign any role without signing in again)">Clone</button>`
        :'';
      let pairTip='';
      if(curRole.endsWith('_backup')){
        const primaries=curRole==='builder_backup'?bp:curRole==='judge_backup'?jp:ap;
        const previous=v.backup_for?.[p]||[];
        const retained=primaries.filter(path=>previous.includes(path));
        const targets=retained.length?retained:primaries;
        const names=targets.map(path=>primaries.some(other=>other!==path&&slotName(other)===slotName(path))?path:slotName(path));
        if(names.length)pairTip=`Backup for ${names.join(', ')}`;
      }
      const roleSelect=`<select class="slot-role-select" data-slot-assign="${idx}:${si}" data-kind="${esc(curRole)}" aria-label="Role for ${esc(p)}"${pairTip?` title="${esc(pairTip)}"`:''}>
        <option value="" ${curRole===''?'selected':''}>Off (Unused)</option>
        <option value="builder_primary" ${curRole==='builder_primary'?'selected':''}>Builder · Primary</option>
        <option value="builder_backup" ${curRole==='builder_backup'?'selected':''}>Builder · Backup</option>
        <option value="judge_primary" ${curRole==='judge_primary'?'selected':''} ${v.supports_judge?'':'disabled'}>Judge · Primary</option>
        <option value="judge_backup" ${curRole==='judge_backup'?'selected':''} ${v.supports_judge?'':'disabled'}>Judge · Backup</option>
        <option value="advisor" ${curRole==='advisor'?'selected':''} ${v.supports_copilot?'':'disabled'}>Command Advisor</option>
        ${curRole==='advisor_backup'?'<option value="advisor_backup" selected>Advisor · Backup</option>':''}
      </select>`;
      return `<div class="slot-row" data-slot-adapter="${esc(v.adapter)}" data-slot-path="${esc(p)}">${pill}<span class="slot-actions">${rowLogin}${rowClone}${roleSelect}${rm}</span></div>`;
    }).join('');
    return `<div class="acc-card" data-vendor="${esc(v.adapter)}">
      <div class="acc-top" data-position="CLI ${idx+1} of ${d.vendors.length}${idx+1<d.vendors.length?' ↓':''}">
        <div class="acc-name"><b>${esc(v.label)}</b><code>${esc(v.adapter)}</code>${connBadge}</div>
        <span class="sub">${esc(srcBits.join(' · '))}</span>
      </div>
      ${v.judge_warning?`<div class="acc-warn acc-warn-row"><span>⚠ ${esc(v.judge_warning)}</span>${v.adapter==='opencode'&&d.judge_backend!=='docker'?'<button type="button" class="acc-mini" data-switch-judge-docker="1">Switch Judge to Docker</button>':''}</div>`:''}
      <div class="acc-slots">
        <span class="sub">Accounts:</span>${slotsHtml}
      </div>
      <div class="acc-actions">
        <button type="button" class="acc-mini" data-add-slot="${idx}">+ Add Account</button>
        <button type="button" class="acc-mini" data-import-one="${idx}">Import $HOME into <code>${esc(v.default_slot)}</code></button>
      </div>
    </div>`;
  }).join('');
  const qAlert=$('accountsQuotaAlert');
  const alerts=[];
  if(missingLogins.length)alerts.push(tr('Sign in to the selected profiles')+' · '+missingLogins.join(', '));
  if(quotaAlerts.length)alerts.push(tr(`⚠ Auto-bench active: ${quotaAlerts.join(', ')} — runs auto-failover to Backup or bench exhausted accounts until quota resets.`));
  qAlert.textContent=alerts.join(' · ');
  qAlert.hidden=!alerts.length;
  for(const sel of $('accountsList').querySelectorAll('select[data-slot-assign]')){
    sel.onchange=()=>{
      const [vi,si]=sel.dataset.slotAssign.split(':').map(Number);
      const v=accountsDraft.vendors[vi], path=v.profile_dirs[si], next=sel.value;
      if(next==='advisor'){
        for(const other of accountsDraft.vendors){
          ensureAssignments(other);
          for(const [op,ov] of Object.entries(other.slot_assignments)){
            if(ov==='advisor'||ov==='advisor_backup') other.slot_assignments[op]='';
          }
        }
      }
      v.slot_assignments[path]=next;
      renderAccountsModal();
    };
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-add-slot]')){
    btn.onclick=()=>{
      const v=accountsDraft.vendors[Number(btn.dataset.addSlot)];
      const added=addSlot(v);
      renderAccountsModal();
      if(v.supports_device_login && v.installed && !accountsDraft.demo){
        startCodexDeviceLogin(v,added);
      }
    };
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-rm-slot]')){
    btn.onclick=()=>{
      const [vi,si]=btn.dataset.rmSlot.split(':').map(Number);
      const v=accountsDraft.vendors[vi];
      if(v.profile_dirs.length>1 && si>=0 && si<v.profile_dirs.length){
        const removed=v.profile_dirs[si];
        v.profile_dirs.splice(si,1);
        delete ensureAssignments(v)[removed];
        v.slots=(v.slots||[]).filter(s=>s.path!==removed);
        if(activeDeviceSession&&activeDeviceSession.adapter===v.adapter&&activeDeviceSession.slot_dir===removed){
          stopDevicePoll();
          renderDeviceBox(null);
        }
        renderAccountsModal();
      }
    };
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-manual-slot]')){
    btn.onclick=()=>{
      const [vi,si]=btn.dataset.manualSlot.split(':').map(Number);
      const v=accountsDraft.vendors[vi], p=v.profile_dirs[si];
      stopDevicePoll();
      const note=(!v.installed&&!accountsDraft.demo)
        ?`\`${v.adapter}\` CLI is not installed on PATH (${v.install_hint||'install CLI first'}). After installing, run:`
        :(v.adapter==='claude'
          ?'Claude Code has no device code here. Run in a terminal, approve browser login, then click Refresh Status. HOME and CLAUDE_CONFIG_DIR stay isolated (no API key).'
          :'Run this command in your host terminal to sign in this isolated profile:');
      renderDeviceBox({adapter:v.adapter,slot_dir:p,login_mode:'manual_cmd',status:'manual',message:note});
      $('codexDeviceBox')?.scrollIntoView({behavior:'smooth',block:'nearest'});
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
  for(const btn of $('accountsList').querySelectorAll('button[data-clone-slot]')){
    btn.onclick=()=>{
      const [vi,si]=btn.dataset.cloneSlot.split(':').map(Number);
      const v=accountsDraft.vendors[vi];
      cloneProfileSlot(v,v.profile_dirs[si],btn);
    };
  }
  for(const btn of $('accountsList').querySelectorAll('button[data-switch-judge-docker]')){
    btn.onclick=()=>saveRuntimeSettings({judge_backend:'docker'});
  }
  updateAccountsSummary();
  if(activeDeviceSession)mountDeviceBox(activeDeviceSession);
}
function mergeAccountStatusPreservingDraft(fresh){
  if(!accountsDraft){accountsDraft=fresh;return;}
  const byAd=Object.fromEntries(accountsDraft.vendors.map(v=>[v.adapter,v]));
  fresh.vendors=fresh.vendors.map(fv=>{
    const prev=byAd[fv.adapter];
    if(!prev)return fv;
    return {...fv,roles:{...prev.roles},peer_counts:{...(prev.peer_counts||{})},role_profiles:prev.role_profiles,slot_assignments:{...ensureAssignments(prev)},profile_dirs:[...prev.profile_dirs]};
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
        ensureAssignments(v);
        const used=new Set();
        for(const role of ['builder','judge','copilot']){
          v.role_profiles[role]=v.role_profiles[role].map(path=>{
            if(path==='~'||used.has(path)){
              changed=true;
              const oldKind=v.slot_assignments[path]||'';
              if(path==='~'&&!v.profile_dirs.includes(v.default_slot)){
                v.profile_dirs.push(v.default_slot);
                path=v.default_slot;
              }else path=addSlot(v);
              if(oldKind) v.slot_assignments[path]=oldKind;
            }
            used.add(path);
            return path;
          });
        }
        v.profile_dirs=v.profile_dirs.map(p=>p==='~'?v.default_slot:p);
        v.profile_dirs=[...new Set(v.profile_dirs)];
        if('~' in v.slot_assignments){
          v.slot_assignments[v.default_slot]=v.slot_assignments['~'];
          delete v.slot_assignments['~'];
        }
      }
      if(changed)warns.unshift('Shared profiles were separated in this draft. Import your home login for the main profile and sign in separately for each new slot.');
      showAccBanner(warns[0]||'',warns.length?'warn':'');
      const liveSess=(data.device_sessions||[]).slice(-1)[0];
      if(liveSess&&(liveSess.status==='awaiting_auth'||liveSess.status==='awaiting_code')) renderDeviceBox(liveSess);
      else renderDeviceBox(null);
    }
    renderAccountsModal();
    if(!preserveDraft)scheduleAutoQuotaPoll();
  }catch(e){showAccBanner('Failed to load accounts: '+e.message,'warn');}
}
async function importHomeLogin(adapter=''){
  showAccBanner('Importing $HOME OAuth session(s)…');
  const res=await post('/api/accounts/connect',{action:'import_home',adapter});
  if(res){
    if(res.accounts){
      mergeAccountStatusPreservingDraft(res.accounts);
      for(const v of accountsDraft?.vendors||[]){
        if(v.default_slot&&!v.profile_dirs.includes(v.default_slot)&&(v.slots||[]).some(s=>s.path===v.default_slot&&s.authenticated)){
          v.profile_dirs.push(v.default_slot);
          ensureAssignments(v)[v.default_slot]=ensureAssignments(v)[v.default_slot]||'';
        }
      }
    }
    renderAccountsModal();
    showAccBanner(res.message||'Imported $HOME login.','good');
  }
}
async function cloneProfileSlot(vendor,sourceSlot,triggerBtn=null){
  if(triggerBtn)triggerBtn.disabled=true;
  showAccBanner('Cloning profile…');
  try{
    const res=await post('/api/accounts/connect',{action:'clone_profile',adapter:vendor.adapter,slot_dir:sourceSlot});
    if(res&&res.target_slot){
      const srcDetail=(vendor.slots||[]).find(s=>s.path===sourceSlot)||null;
      if(res.accounts) mergeAccountStatusPreservingDraft(res.accounts);
      const curV=accountsDraft?.vendors?.find(x=>x.adapter===vendor.adapter);
      if(curV){
        if(!curV.profile_dirs.includes(res.target_slot)){
          const srcIdx=curV.profile_dirs.indexOf(sourceSlot);
          if(srcIdx>=0) curV.profile_dirs.splice(srcIdx+1,0,res.target_slot);
          else curV.profile_dirs.push(res.target_slot);
        }
        ensureAssignments(curV)[res.target_slot]='';
        const existingSlot=(curV.slots||[]).find(s=>s.path===res.target_slot);
        if(!existingSlot){
          curV.slots.push({
            path:res.target_slot,
            authenticated:true,
            source:'profile',
            email:res.email||srcDetail?.email||'',
            quota:srcDetail?.quota||null,
          });
        }else{
          if(!existingSlot.email&&(res.email||srcDetail?.email))existingSlot.email=res.email||srcDetail.email;
          if(!existingSlot.quota&&srcDetail?.quota)existingSlot.quota=srcDetail.quota;
        }
      }
      renderAccountsModal();
      showAccBanner(res.message||`Cloned ${sourceSlot} into ${res.target_slot} — assign a role and save.`,'good');
      if(!accountsDraft?.demo)scheduleAutoQuotaPoll();
    }
  }finally{
    if(triggerBtn)triggerBtn.disabled=false;
  }
}
async function startCodexDeviceLogin(vendor,targetSlot=''){
  stopDevicePoll();
  const ad=vendor.adapter||'codex';
  const adLabel={grok:'Grok',agy:'AGY',opencode:'OpenCode',codex:'Codex'}[ad]||ad;
  const unauth=(vendor.profile_dirs||[]).find(p=>!(vendor.slots||[]).find(s=>s.path===p&&s.authenticated));
  const slot=targetSlot||unauth||(vendor.profile_dirs&&vendor.profile_dirs[0])||`~/.darkbox-profiles/${ad}-main`;
  renderDeviceBox({
    adapter:ad,
    login_mode:ad==='agy'?'paste_code':'device_code',
    slot_dir:slot,
    status:'starting',
    verification_url:'',
    user_code:'',
    logged_in:false,
    message:`Starting ${adLabel} Device Login…`,
  });
  $('codexDeviceBox')?.scrollIntoView({behavior:'smooth',block:'nearest'});
  const res=await post('/api/accounts/connect',{action:'device_login',adapter:ad,slot_dir:slot});
  if(!res||!res.session){
    renderDeviceBox(null);
    return;
  }
  renderDeviceBox(res.session);
  $('codexDeviceBox')?.scrollIntoView({behavior:'smooth',block:'nearest'});
  if(res.session.logged_in){
    scheduleAutoQuotaPoll();
    return;
  }
  if(res.session.login_mode!=='paste_code'){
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
          if(data.session.logged_in)scheduleAutoQuotaPoll();
        }
      }catch(_e){}
    },2000);
  }
}
async function refreshQuota(adapter=''){
  const btn=$('refreshQuotaBtn');
  if(btn)btn.disabled=true;
  showAccBanner(tr('Refreshing quota…'));
  try{
    const res=await post('/api/accounts/connect',{action:'refresh_quota',adapter});
    if(res){
      if(res.accounts) mergeAccountStatusPreservingDraft(res.accounts);
      renderAccountsModal();
      showAccBanner(tr(res.message||'Refreshed local quota files.'),res.refreshed?.length?'good':'');
    }
  }finally{
    if(btn)btn.disabled=false;
  }
}
$('accountsBtn').onclick=async()=>{
  accountsDraft=null;
  $('accountsModal').showModal();
  $('accountsList').parentElement.scrollTop=0;
  await loadAccounts(false);
};
$('closeAccountsBtn').onclick=$('cancelAccountsBtn').onclick=()=>{stopDevicePoll();stopAutoQuotaTimers();$('accountsModal').close();};
$('accountsModal').addEventListener('close',()=>{stopDevicePoll();stopAutoQuotaTimers();});
async function saveRuntimeSettings(patch){
  const res=await post('/api/settings/runtime',patch);
  if(res){
    if(res.accounts) mergeAccountStatusPreservingDraft(res.accounts);
    renderAccountsModal();
    const msg=res.saved_to_disk
      ?'Saved runtime settings to foundry.toml.'
      :(accountsDraft?.demo
        ?'Demo preview: runtime settings updated in memory (host files untouched).'
        :'Updated runtime settings in memory.');
    showAccBanner(msg,'good');
  }else{
    renderAccountsModal();
  }
}
$('judgeBackendSel').onchange=()=>saveRuntimeSettings({judge_backend:$('judgeBackendSel').value});
$('dockerCloudChk').onchange=()=>saveRuntimeSettings({docker_cloud_oauth:$('dockerCloudChk').checked});
$('importHomeBtn').onclick=()=>importHomeLogin('');
$('refreshQuotaBtn').onclick=()=>refreshQuota('');
$('refreshAccountsBtn').onclick=()=>loadAccounts(true);
$('copilotNoneRadio').onchange=()=>{
  if(!accountsDraft)return;
  accountsDraft.copilot_adapter='';
  accountsDraft.vendors.forEach(v=>{
    ensureAssignments(v);
    for(const [p,k] of Object.entries(v.slot_assignments)){
      if(k==='advisor'||k==='advisor_backup') v.slot_assignments[p]='';
    }
  });
  renderAccountsModal();
};
$('saveAccountsBtn').onclick=async()=>{
  if(!accountsDraft)return;
  $('saveAccountsBtn').disabled=true;
  const payload={
    copilot_adapter:accountsDraft.copilot_adapter||'',
    vendors:accountsDraft.vendors.map(v=>({
      adapter:v.adapter,
      assignment_mode:'per_slot',
      profile_dirs:v.profile_dirs,
      slot_assignments:ensureAssignments(v),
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
  $('toolForm').querySelector('.tool-body').scrollTop=0;
};
$('toolCancel').onclick=()=>$('toolModal').close();
$('toolForm').querySelector('details').ontoggle=e=>{
  if(e.target.open)e.target.scrollIntoView({block:'start',behavior:'instant'});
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
  const fallbackLocal=latest.backend==='demo'
    ?{command:'python3',args:['-m','darkbox_foundry.cli','mcp','--demo']}
    :{command:'python3',args:['-m','darkbox_foundry.cli','mcp','--config','/path/to/foundry.toml']};
  const localSpec=latest.mcp_stdio&&latest.mcp_stdio.command&&Array.isArray(latest.mcp_stdio.args)
    ?latest.mcp_stdio:fallbackLocal;
  const spec=remote?{type:'http',url:location.origin+'/mcp'}:localSpec;
  if(remote&&(token||latest.mcp_token_required))spec.headers={Authorization:'Bearer '+(token?(mask?'••••••••':token):'<TOKEN>')};
  return JSON.stringify({mcpServers:{darkbox:spec}},null,2);
}
function drawConfig(){
  const hasResolved=Boolean(latest.mcp_stdio&&latest.mcp_stdio.command);
  const hasPyPath=Boolean(latest.mcp_stdio&&latest.mcp_stdio.env&&latest.mcp_stdio.env.PYTHONPATH);
  const localMsg=latest.backend==='demo'
    ?(hasPyPath
      ?'Paste into Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI. Runs the disposable demo from any directory (PYTHONPATH is prefilled for this source checkout); for live projects use an absolute --config path.'
      :'Paste into Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI. Runs the installed package from any directory (add env.PYTHONPATH if running uninstalled from source); for live projects use an absolute --config path.')
    :(hasResolved
      ?(hasPyPath
        ?'Paste into Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI. Uses your resolved Python, PYTHONPATH, and absolute foundry.toml path from any directory.'
        :'Paste into Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI. Uses your installed Python and absolute foundry.toml path from any directory (add env.PYTHONPATH if running uninstalled from source).')
      :'Paste into Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI. Replace /path/to/foundry.toml with your absolute config path (add env.PYTHONPATH if running uninstalled from source).');
  if($('localHint').dataset.src!==localMsg){
    $('localHint').dataset.src=localMsg;
    $('localHint').textContent=localMsg;
    if(document.documentElement.lang==='vi')translateTree($('localHint'));
  }
  $('mcpCode').textContent=configText();
  $('copyStatus').textContent='';
  const hasTok=Boolean($('mcpToken').value);
  const jsonHasAuth=Boolean(hasTok||latest.mcp_token_required);
  const tokHelp=jsonHasAuth
    ?'Find the token in ops_room/mcp.token or FOUNDRY_MCP_TOKEN / --mcp-token. Paste it above to replace <TOKEN> in the JSON.'
    :'Loopback calls work without a token by default. For an HTTPS proxy, find the token in ops_room/mcp.token or FOUNDRY_MCP_TOKEN / --mcp-token and paste it above to add the Authorization: Bearer header to the JSON.';
  if($('mcpTokenHelp').dataset.src!==tokHelp){
    $('mcpTokenHelp').dataset.src=tokHelp;
    $('mcpTokenHelp').textContent=tokHelp;
    if(document.documentElement.lang==='vi')translateTree($('mcpTokenHelp'));
  }
  $('reveal').hidden=!hasTok;
  $('reveal').disabled=!hasTok;
  $('copyToken').hidden=!hasTok;
  $('copyToken').disabled=!hasTok;
  if(!hasTok){
    $('mcpToken').type='password';
    $('reveal').textContent=tr('Reveal');
  }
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
  $('reveal').textContent=tr('Reveal');
  $('reveal').hidden=true;
  $('reveal').disabled=true;
  $('copyToken').hidden=true;
  $('copyToken').disabled=true;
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
  $('reveal').textContent=tr(show?'Hide':'Reveal');
};
async function copyMcp(text){
  $('copyStatus').textContent=await copyText(text)?'Copied':'Copy manually';
}
$('copyConfig').onclick=()=>copyMcp(configText(false));
$('copyToken').onclick=()=>copyMcp($('mcpToken').value);
$('en').onclick=()=>{$('reports').value='en';++seq;langSync++;applyLanguage('en');post('/api/settings/language',{ui_language:'en',report_language:'en'}).finally(()=>{langSync=Math.max(0,langSync-1);});};
$('vi').onclick=()=>{$('reports').value='vi';++seq;langSync++;applyLanguage('vi');post('/api/settings/language',{ui_language:'vi',report_language:'vi'}).finally(()=>{langSync=Math.max(0,langSync-1);});};
$('reports').onchange=()=>{++seq;langSync++;post('/api/settings/language',{ui_language:document.documentElement.lang,report_language:$('reports').value}).finally(()=>{langSync=Math.max(0,langSync-1);});};
const vi={
 'Token reserve reached':'Đã chạm ngưỡng token dự phòng',
 'Backup also at token reserve':'Tài khoản dự bị cũng đã chạm ngưỡng token',
 'Clear selected upload':'Bỏ chọn',
 'Secret hygiene check blocked push. Could not verify Git history.':'Đã chặn đẩy Git vì không kiểm tra được lịch sử.',
 'Secret hygiene check blocked push. Check the branch and commit message.':'Đã chặn đẩy Git. Hãy kiểm tra tên nhánh và nội dung commit.',
 'Enter a project name.':'Nhập tên dự án.',
 'No eligible files. Choose another folder.':'Không có tệp phù hợp. Hãy chọn thư mục khác.',
 'Enter a short tool name.':'Nhập tên ngắn gọn cho công cụ.',
 'Use a version probe such as python3 --version, adb devices, or an HTTP endpoint.':'Hãy dùng lệnh kiểm tra như python3 --version, adb devices hoặc nhập địa chỉ HTTP.',
 'Supply an endpoint without credentials, query or fragment.':'Nhập địa chỉ không chứa thông tin đăng nhập, chuỗi truy vấn hoặc phần sau dấu #.',
 'Remove inherited tools in their source pack.':'Hãy gỡ công cụ trong gói cấu hình gốc.',
 'Unable to save settings or capability map.':'Không lưu được cấu hình hoặc bản đồ khả năng.',
 'Wait for the current run to finish.':'Vui lòng chờ lượt chạy hiện tại kết thúc.',
 'Use a regular file without links for BOARD.md.':'Hãy dùng tệp thường, không có liên kết cho BOARD.md.',
 'Check write access to BOARD.md and try again.':'Kiểm tra quyền ghi vào BOARD.md rồi thử lại.',
 'Wait for the current run to finish before changing tools.':'Chờ lượt chạy hiện tại kết thúc rồi thay đổi công cụ.',
 'Wait for the current run to finish before changing roles.':'Chờ lượt chạy hiện tại kết thúc rồi đổi vai trò.',
 'Wait for the current run to finish before changing runtime settings.':'Chờ lượt chạy hiện tại kết thúc rồi thay đổi cấu hình chạy.',
 'Docker & Judge Runtime Settings':'Cấu hình chạy Docker & Giám khảo',
 'Zone 2 Judge mode':'Chế độ Giám khảo vùng 2',
 'Host (read-only CLI)':'Trên máy chủ (CLI chỉ đọc)',
 'Docker (:ro enclave · enables OpenCode)':'Trong Docker (:ro · bật OpenCode)',
 'Allow Docker cloud CLI OAuth (bridge + /profile:ro)':'Cho phép CLI đám mây đăng nhập OAuth trong Docker (bridge + /profile:ro)',
 'Docker defaults to offline isolation (network=none, no /profile mount). Enable cloud CLI OAuth only when running cloud CLIs inside Docker Zone 1.':'Mặc định Docker chạy cách ly ngoại tuyến (network=none, không gắn /profile). Chỉ bật OAuth đám mây khi chạy CLI đám mây trong Docker vùng 1.',
 'Applies and saves immediately to foundry.toml (separate from Save Roles / Cancel below).':'Áp dụng và lưu ngay vào foundry.toml (tách riêng với nút Lưu vai trò / Hủy bên dưới).',
 'Switch Judge to Docker':'Chuyển giám khảo sang Docker',
 'Saved runtime settings to foundry.toml.':'Đã lưu cấu hình chạy vào foundry.toml.',
 'Updated runtime settings in memory.':'Đã cập nhật cấu hình chạy trong bộ nhớ.',
 'Demo preview: runtime settings updated in memory (host files untouched).':'Bản mô phỏng: đã cập nhật cấu hình chạy trong bộ nhớ (không chạm tệp trên máy).',
 'Mounts cannot include private factory directories.':'Không được gắn thư mục riêng của hệ thống.',
 'Only read-only project subdirectories can be mounted.':'Chỉ được gắn thư mục con của dự án ở chế độ chỉ đọc.',
 'Command Advisor read-only guard blocked a workspace modification.':'Lớp bảo vệ chỉ đọc của Cố Vấn Điều Hành đã chặn thao tác sửa đổi không gian làm việc.',
 'Command Advisor CLI failed in host mode. Check the CLI login, binary on PATH, and network.':'Không chạy được CLI của cố vấn trên máy chủ. Kiểm tra đăng nhập, chương trình trong PATH và kết nối mạng.',
 'Check the Docker image, CLI login and network.':'Kiểm tra ảnh Docker, đăng nhập CLI và kết nối mạng.',
 'Assign a Command Advisor in Accounts & Roles or connect an AI via MCP.':'Chọn cố vấn trong Tài khoản & Vai trò hoặc kết nối AI qua MCP.',
 'Enter 1 to 3000 characters.':'Nhập từ 1 đến 3000 ký tự.',
 'HUD is up. Demo preview does not use host CLI logins.':'Bảng điều khiển đang hoạt động. Bản mô phỏng không dùng tài khoản CLI trên máy chủ.',
 'The foundry loop is idle. This is not an account login.':'Hệ thống đang nghỉ. Trạng thái này không cho biết bạn đã đăng nhập hay chưa.',
 '⚠ OpenCode lacks a native read-only CLI flag and cannot run as a Host Zone 2 Judge. Switch Zone 2 Judges to Docker below or pick another provider.':'⚠ OpenCode không hỗ trợ chế độ chỉ đọc nên không thể làm giám khảo vùng 2 trên máy chạy Foundry. Bấm "Chuyển giám khảo sang Docker" bên dưới hoặc chọn nhà cung cấp khác.',
 '⚠ OpenCode lacks a native read-only CLI flag and is disabled for Host Zone 2 Judges (switch judge_backend to docker or pick another vendor).':'⚠ OpenCode không hỗ trợ chế độ chỉ đọc nên không thể làm giám khảo vùng 2 trên máy chạy Foundry. Bấm "Chuyển giám khảo sang Docker" bên dưới hoặc chọn nhà cung cấp khác.',
 'Copied login command':'Đã sao chép lệnh đăng nhập','Copied Codex device code':'Đã sao chép mã thiết bị Codex','Copied Grok device code':'Đã sao chép mã thiết bị Grok','Copied OpenCode device code':'Đã sao chép mã thiết bị OpenCode','Copied GitHub device code':'Đã sao chép mã thiết bị GitHub',
 'Demo preview: simulated $HOME OAuth import (host files untouched).':'Mô phỏng nhập phiên OAuth từ $HOME. Không thay đổi tệp trên máy chủ.',
 'Role changes queued until the current run finishes.':'Đã xếp hàng đổi vai trò. Sẽ áp dụng khi lượt này kết thúc.',
 'Saving again replaces the queued changes.':'Lưu lại sẽ thay thế thay đổi đang chờ.',
 'Could not save queued roles. Check the config and save again.':'Không lưu được vai trò đang chờ. Kiểm tra tệp cấu hình rồi lưu lại.',
 'Demo preview: roles applied in memory (host files untouched).':'Đã áp dụng vai trò trong bộ nhớ mô phỏng. Không thay đổi tệp trên máy chủ.',
 'Demo preview: real mode spawns `grok login --device-auth` with isolated HOME.':'Đang mô phỏng. Khi chạy thật, hệ thống dùng `grok login --device-auth` với HOME riêng.',
 'Demo preview: real mode spawns `agy login --no-browser` and accepts the Google authorization code.':'Đang mô phỏng. Khi chạy thật, hệ thống dùng `agy login --no-browser` và nhận mã xác thực Google.',
 'Demo preview: real mode spawns `opencode auth login` headless device flow.':'Đang mô phỏng. Khi chạy thật, hệ thống dùng `opencode auth login` để đăng nhập bằng mã thiết bị.',
 'Demo preview: real mode spawns `codex login --device-auth` with isolated CODEX_HOME.':'Đang mô phỏng. Khi chạy thật, hệ thống dùng `codex login --device-auth` với CODEX_HOME riêng.',
 'Demo preview: simulated Codex device authentication complete.':'Đã mô phỏng xong việc xác thực thiết bị Codex.',
 'Starting `codex login --device-auth`…':'Đang chạy `codex login --device-auth`…','Starting `grok login --device-auth`…':'Đang chạy `grok login --device-auth`…','Starting `agy login --no-browser`…':'Đang chạy `agy login --no-browser`…','Starting `opencode auth login`…':'Đang chạy `opencode auth login`…','Starting GitHub Device Login…':'Đang mở đăng nhập thiết bị GitHub…',
 'Codex authenticated in isolated profile slot.':'Đã xác thực Codex trong hồ sơ riêng.','Grok authenticated in isolated profile slot.':'Đã xác thực Grok trong hồ sơ riêng.','AGY authenticated in isolated profile slot.':'Đã xác thực AGY trong hồ sơ riêng.','OpenCode authenticated in isolated profile slot.':'Đã xác thực OpenCode trong hồ sơ riêng.',
 'Open the verification link and enter the one-time code.':'Mở liên kết xác thực và nhập mã dùng một lần.','Open the sign-in link in your browser, then paste the authorization code or callback URL below.':'Mở liên kết đăng nhập trên trình duyệt, sau đó dán mã xác thực (hoặc URL callback) vào ô bên dưới.','Open GitHub in your browser and enter the one-time code.':'Mở GitHub trên trình duyệt và nhập mã dùng một lần.','Exchanging authorization code…':'Đang xác thực mã…','Paste authorization code or callback URL':'Dán mã xác thực hoặc URL callback','Submit Code':'Xác nhận mã','Verifying…':'Đang xác thực…','Sign in to GitHub':'Đăng nhập GitHub','Waiting for sign-in…':'Chờ đăng nhập…','GitHub Device Login':'Đăng nhập thiết bị GitHub','Checking host Git auth…':'Đang kiểm tra xác thực Git trên máy chủ…','Leave Token blank to push directly.':'Bỏ trống ô Token để đẩy thẳng lên GitHub.','Not signed in to GitHub on host':'Chưa đăng nhập GitHub trên máy chủ','No host Git login (paste a one-time PAT or install gh)':'Chưa đăng nhập Git trên máy chủ (dán PAT dùng một lần hoặc cài gh)','Demo · no host Git auth':'Mô phỏng · không dùng Git máy chủ','✓ Host Git credentials ready':'✓ Đã có xác thực Git trên máy chủ','Run this command in your host terminal to sign in this isolated profile:':'Chạy lệnh này trên terminal máy chủ để đăng nhập hồ sơ riêng này:',
 'Device login timed out before authorization completed.':'Đã hết thời gian đăng nhập thiết bị trước khi cấp quyền xong.',
 'No new $HOME OAuth sessions were copied (already imported or not logged in on $HOME).':'Không có phiên OAuth mới để sao chép. Phiên đã được nhập hoặc bạn chưa đăng nhập trong $HOME.',
 'Reloaded live roster in memory (no config file path attached).':'Đã cập nhật danh sách trong bộ nhớ. Chưa liên kết tệp cấu hình.',
 'Open this HUD locally to reveal the token.':'Mở bảng điều khiển trên máy chủ để xem mã.',
 'Local access or a valid Bearer token required.':'Cần truy cập cục bộ hoặc mã Bearer hợp lệ.',
 'Unknown tool.':'Không tìm thấy công cụ.',
 'Imported $HOME login.':'Đã nhập phiên đăng nhập từ $HOME.','Codex login updated.':'Đã cập nhật đăng nhập Codex.',
 'Saved Accounts & Roles to foundry.toml.':'Đã lưu tài khoản và vai trò vào foundry.toml.',
 'Loading BOARD.md…':'Đang tải BOARD.md…','Review':'Xem lại','running':'đang chạy','done':'hoàn tất','failed':'thất bại','pending':'đang chờ',
 'Custom CLI':'CLI tùy chỉnh','Custom CLIs manage their own authentication.':'CLI tùy chỉnh tự quản lý việc xác thực.',
 'Sign in before starting a round.':'Đăng nhập trước khi chạy.',
 'Project overview':'Tổng quan dự án','Live pipeline':'Quy trình trực tiếp','Round limit':'Số vòng tối đa','Messages':'Tin nhắn','CLI accounts':'Tài khoản CLI',
 'Zone 1 Builder Team':'Nhóm xây dựng vùng 1','Zone 2 Judge':'Giám khảo vùng 2','Remove failover slot':'Xóa hồ sơ dự phòng',
 'Parallel builders from this CLI (each uses a separate profile)':'Số agent xây dựng chạy song song từ CLI này (mỗi agent dùng một hồ sơ riêng)',
 'Parallel judges from this CLI (each uses a separate profile)':'Số giám khảo chạy song song từ CLI này (mỗi giám khảo dùng một hồ sơ riêng)',
 'Select at least two Primary Builder accounts. Backup accounts only step in on errors or quota limits.':'Chọn ít nhất hai tài khoản Xây dựng · Chính. Tài khoản Dự bị chỉ tự thay khi lỗi hoặc hết hạn mức.',
 'Choose Command Advisor from a role menu to assign one profile. Primary accounts run in parallel. New backups cover all primaries with the same CLI and role.':'Chọn Cố vấn điều hành trong menu vai trò của một hồ sơ để gán cố vấn. Các tài khoản chính chạy song song. Dự bị mới dùng chung cho các tài khoản chính cùng CLI và vai trò.',
 'Off (Unused)':'Không dùng','Builder · Primary':'Xây dựng · Chính','Builder · Backup':'Xây dựng · Dự bị',
 'Judge · Primary':'Giám khảo · Chính','Judge · Backup':'Giám khảo · Dự bị','Command Advisor':'Cố vấn điều hành','Advisor · Backup':'Cố vấn · Dự bị',
 'Accounts:':'Tài khoản:','+ Add Account':'+ Thêm tài khoản','Remove account slot':'Xóa hồ sơ tài khoản',
 'Interactive preview: test account roles and connect actions safely without touching host files.':'Thử gán vai trò từng tài khoản và kết nối mà không thay đổi tệp trên máy chủ.',
 'Each profile can serve one role. Add a failover slot or free this profile first.':'Mỗi hồ sơ chỉ đảm nhiệm một vai trò. Hãy thêm hồ sơ dự phòng hoặc bỏ vai trò hiện tại.',
 'Keep one profile for each selected role, or turn off the role above.':'Giữ một hồ sơ cho mỗi vai trò đã chọn hoặc bỏ chọn vai trò ở trên.',
 'Assign another profile or turn off its role before removing this slot.':'Chọn hồ sơ khác hoặc bỏ chọn vai trò trước khi xóa hồ sơ này.',
 'Shared profiles were separated in this draft. Import your home login for the main profile and sign in separately for each new slot.':'Các hồ sơ dùng chung đã được tách trong bản nháp. Nhập phiên đăng nhập chính rồi đăng nhập riêng từng hồ sơ mới.',
 '1. Open':'1. Mở','2. Enter one-time code:':'2. Nhập mã dùng một lần:','Importing $HOME OAuth session(s)…':'Đang nhập phiên OAuth từ $HOME…',
 'Starting Codex Device Login…':'Đang đăng nhập Codex bằng thiết bị…','Starting Grok Device Login…':'Đang đăng nhập Grok bằng thiết bị…','Starting AGY Device Login…':'Đang mở liên kết đăng nhập AGY…','Starting OpenCode Device Login…':'Đang đăng nhập OpenCode bằng thiết bị…','Grok login updated.':'Đã cập nhật đăng nhập Grok.','Complete sign-in in your browser using the verification link and one-time code below.':'Hoàn tất đăng nhập trong trình duyệt bằng liên kết và mã dùng một lần bên dưới.',
 'Applies the roster in memory. No config file is attached.':'Áp dụng danh sách trong bộ nhớ. Chưa liên kết tệp cấu hình.',
 'Changes last until shutdown. To save roles, start with foundry -c foundry.toml serve and assign them there.':'Thay đổi chỉ có hiệu lực đến khi tắt. Để lưu, chạy foundry -c foundry.toml serve rồi gán vai trò trong phiên đó.',
 'CLI not on PATH':'Không tìm thấy CLI trên PATH','Profile ready':'Hồ sơ sẵn sàng','Demo round started. No AI connected.':'Đã bắt đầu vòng mô phỏng. Chưa kết nối AI.',
 'Instruction sent.':'Đã gửi chỉ dẫn.','Note saved. No builders started.':'Đã lưu ghi chú. Nhóm chưa bắt đầu chạy.',
 'Operator':'Người điều hành','System':'Hệ thống',
 'Score out of 100':'Điểm trên thang 100','Send a note to start the board.':'Gửi ghi chú đầu tiên lên bảng tin.',
 'File':'Tệp','Capabilities and tools':'Khả năng và công cụ','Capabilities':'Khả năng','Declared tools':'Công cụ đã khai báo','none declared':'Chưa khai báo','None':'Không có',

 'Demo chat · simulated replies':'Trò chuyện mô phỏng','Demo · Read-only':'Mô phỏng · Chỉ đọc','idle':'nghỉ','Demo':'Mẫu','local':'Cục bộ','host':'Máy chủ',
 'Active project':'Dự án hiện tại','Connect AI (MCP)':'Kết nối AI (MCP)','Accounts & Roles':'Tài khoản & Vai trò',
 'Open Live App':'Mở ứng dụng','Demo only':'Chỉ mô phỏng','HUD idle':'Đang nghỉ','Ready to run':'Sẵn sàng','Sign in':'Đăng nhập','Accounts OK':'Đã đăng nhập',
 'Finishing turn':'Đang chốt lượt','Pause requested.':'Đã yêu cầu tạm dừng.','Pause':'Tạm dừng','Resume':'Tiếp tục','Paused':'Đã tạm dừng','PAUSED':'TẠM DỪNG','FINISHING TURN':'ĐANG CHỐT LƯỢT','TURN DONE':'XONG LƯỢT','Stop after merge':'Dừng sau hợp nhất','Stop after review':'Dừng sau khi chấm','Cancel pause and continue after this round':'Hủy tạm dừng và tiếp tục sau vòng này','Running':'Đang chạy','Simulating':'Đang mô phỏng','Simulating…':'Đang mô phỏng…','Run paused.':'Đã tạm dừng lượt chạy.','Run resumed.':'Đã tiếp tục lượt chạy.','Pause cleared. Ready to start a new run.':'Đã xóa cờ tạm dừng. Sẵn sàng chạy lượt mới.','Resuming from Layer 1 Gate & Zone 2 Council…':'Đang tiếp tục từ Kiểm tra tầng 1 & Hội đồng vùng 2…','Resuming next builder round…':'Đang tiếp tục vòng xây dựng kế tiếp…','Resume from Layer 1 Gate & Zone 2 Council':'Tiếp tục từ Kiểm tra tầng 1 & Hội đồng vùng 2','Resume next builder round':'Tiếp tục vòng xây dựng kế tiếp','Dismiss notification':'Đóng thông báo','Dismiss':'Đóng','Connecting':'Đang kết nối','Offline':'Mất kết nối',
 'Pause is available while a run is active':'Chỉ tạm dừng được khi hệ thống đang chạy','Pause applies only to active runs, not live simulation':'Tạm dừng chỉ áp dụng cho lượt chạy thật, không áp dụng khi mô phỏng','Pause after the current step':'Tạm dừng sau bước hiện tại','Resume the active run':'Tiếp tục lượt chạy đang tạm dừng',
 'Saved Projects':'Kho dự án','archived':'đã lưu','Status page':'Trang trạng thái','Current project':'Dự án hiện tại','Saved project':'Dự án đã lưu',
 'This project is running. Switching here waits for the current turn to finish.':'Dự án đang chạy. Nếu đổi tại đây, hệ thống sẽ đợi lượt hiện tại kết thúc.',
 'Separate boxes isolate project files and processes. They share AI account quotas.':'Mỗi hộp có tệp dự án và tiến trình riêng. Các hộp dùng chung hạn mức tài khoản AI.',
 'Stop, Archive & Switch Here':'Dừng, lưu và đổi tại đây','Keep Running & Open Separate Box':'Tiếp tục chạy và mở hộp riêng','Archive & Switch Here':'Lưu hiện tại và đổi tại đây','Open in Separate Box':'Mở trong hộp riêng','Separate Box Running':'Hộp riêng đang chạy','Open Separate Box ↗':'Mở hộp riêng ↗',
 'Simulate Live':'Mô phỏng hoạt động','Stop simulation · Sample quota':'Dừng mô phỏng · Hạn mức mẫu',
 'WORKING':'ĐANG CHẠY','IDLE':'NGHỈ','COOLDOWN':'CHỜ HỒI','429 · COOLDOWN':'429 · CHỜ HỒI','Cooling down':'Chờ hồi hạn mức','Vision':'Thị giác',
 'Unbound':'Chưa gán','Simulated advisor':'Cố vấn mô phỏng','Stop separate box':'Đóng hộp riêng','Separate box stopped.':'Đã đóng hộp riêng.',
 'Switch Project':'Đổi dự án','+ New Project':'+ Dự án mới','Git Sync':'Đồng bộ Git','Git Sync & Push':'Đồng bộ & Đẩy Git','Pull latest code from Git, push AI changes back, or download .zip':'Kéo code mới từ Git, đẩy code AI lên Git hoặc tải tệp .zip','Pull your latest GitHub commits into the active workspace, push AI team changes to a safe branch, or download the source as .zip.':'Kéo commit mới từ Git vào dự án hiện tại, đẩy code đội AI lên nhánh an toàn hoặc tải mã nguồn .zip.','Workspace Repository':'Kho Git của dự án','Refresh':'Làm mới','1. Pull latest from Git':'1. Kéo bản mới nhất từ Git','Fast-forwards clean commits from origin and logs [GIT SYNC] to BOARD.md so Builders and Command Advisor see updates immediately.':'Tự kéo fast-forward an toàn từ origin và ghi [GIT SYNC] vào BOARD.md để đội AI và Cố vấn biết ngay có code mới.','Pull Latest from Git':'Kéo bản mới từ Git','2. Push AI work to Git':'2. Đẩy code đội AI lên Git','Runs secret-hygiene check before pushing. Never force-pushes and never saves your token to disk.':'Tự quét bí mật/API key trước khi đẩy. Không bao giờ force-push và không lưu token xuống đĩa.','Remote HTTPS URL (optional if origin is already set)':'URL HTTPS kho từ xa (bỏ trống nếu đã có origin)','Target branch':'Nhánh đích','Use safe PR branch':'Dùng nhánh PR an toàn','Use current branch':'Dùng nhánh hiện tại','Commit message (if workspace has new changes)':'Nội dung commit (nếu có thay đổi mới)','One-time GitHub Token / PAT (optional — leave blank to use host SSH or gh login)':'Token GitHub / PAT dùng một lần (tùy chọn — bỏ trống để dùng SSH hoặc gh đã đăng nhập trên máy chủ)','Push to Git':'Đẩy lên Git','Download .zip':'Tải .zip mã nguồn','Open Pull Request ↗':'Mở Pull Request trên GitHub ↗','Demo preview: Git pull and push are disabled (Download .zip still works).':'Bản mô phỏng: tắt kéo/đẩy Git (vẫn tải được .zip).','Wait for the current run to finish before pulling or pushing.':'Đợi lượt chạy hiện tại kết thúc rồi mới kéo hoặc đẩy Git.','Pulling latest commits from origin…':'Đang kéo commit mới từ origin…','Checking secret hygiene and pushing to Git…':'Đang quét bí mật và đẩy lên Git…','Git pull/push is disabled in demo mode.':'Chế độ mô phỏng không hỗ trợ kéo/đẩy Git.','No archived projects':'Chưa có dự án lưu','Select saved project':'Chọn dự án đã lưu','Select saved project...':'Chọn dự án đã lưu','Archived projects':'Dự án đã lưu',
 'Branch:':'Nhánh:','Remote:':'Kho từ xa:','Modified:':'Đã sửa:','(detached)':'(tách nhánh)','none':'chưa có','Not a Git repository yet (will initialize on Push).':'Chưa là kho Git (sẽ tự khởi tạo khi Đẩy lên Git).','DarkBox AI team update':'Cập nhật từ đội AI DarkBox','Token (memory only)':'Mã chỉ dùng trong RAM','Signed in to GitHub.':'Đã đăng nhập GitHub.','Pulled latest commits.':'Đã kéo các commit mới nhất.','Pushed to Git.':'Đã đẩy lên Git.',
 'Final Score':'Điểm tổng','Tools':'Công cụ','AI Team':'Đội AI','Builders':'Nhóm xây dựng','Merge & Git':'Hợp nhất & Git','Layer 1 Gate':'Kiểm tra tầng 1','Zone 2 Council':'Hội đồng vùng 2',
 'Resume the paused run before starting another run or review.':'Bấm Tiếp tục để hoàn tất lượt đang tạm dừng trước khi chạy hoặc chấm lại.',
 'Re-run Judge':'Chấm lại','Run Layer 1 + Zone 2 Judge Council without running Zone 1 Builders':'Chỉ chạy kiểm tra tầng 1 và hội đồng vùng 2, bỏ qua nhóm xây dựng',
 'Zone 2 Judge re-run started (Builders skipped).':'Hội đồng vùng 2 đang chấm lại. Đã bỏ qua nhóm xây dựng.','Demo Judge re-run started.':'Đã chạy lại vòng chấm mô phỏng.',
 'Action Needed':'Cần Bạn Hỗ Trợ','+ Attach Tool':'+ Gắn công cụ','Connect MCP':'Kết nối MCP',
 'Command Advisor':'Cố Vấn Điều Hành','AI reports':'Báo cáo AI','Read-only':'Chỉ đọc','Ask Advisor':'Hỏi cố vấn',
 'No advisor account is bound yet. Assign a CLI or AGY slot for web chat, or connect your own AI.':'Chưa gán tài khoản cho cố vấn. Chọn tài khoản CLI hoặc AGY để trò chuyện trên web, hoặc kết nối AI của bạn.',
 'Antigravity · Claude Code · Codex CLI · Cursor · Grok CLI · ChatGPT / Claude / Gemini with MCP':'Antigravity · Claude Code · Codex CLI · Cursor · Grok CLI · ChatGPT / Claude / Gemini qua MCP',
 'What should we check next?':'Tiếp theo nên kiểm tra gì?','Ask':'Hỏi','Council Brief':'Tổng hợp đề xuất','Synthesize all Judges into a next-round plan':'Tổng hợp nhận xét các giám khảo thành kế hoạch vòng tiếp theo','Send Plan → Team Board':'Gửi kế hoạch lên bảng nhóm','Send Plan & Run':'Gửi kế hoạch & Chạy tiếp','Plan sent and AI team started.':'Đã gửi kế hoạch và bắt đầu chạy đội AI.','Synthesizing Council brief…':'Đang tổng hợp báo cáo hội đồng…','Product Preview':'Xem trước sản phẩm','No screenshots yet.':'Chưa có ảnh chụp.',
 'Live Board':'Bảng tin trực tiếp','Newest first':'Mới nhất trước','Oldest first':'Cũ nhất trước','Instruction for the team':'Chỉ dẫn cho nhóm','What should the team work on next?':'Tiếp theo nhóm nên làm gì?',
 'Note only':'Ghi chú','Send & Run':'Gửi và chạy','Workspace files':'Tệp dự án','No review yet. Run a round to see the verdict.':'Chưa có đánh giá. Hãy chạy một vòng để xem kết quả.',
 'Handles an empty sample window.':'Xử lý được trường hợp chưa có mẫu.',
 'No false outage before the first probe.':'Không báo nhầm sự cố trước lần kiểm tra đầu tiên.',
 'Redirect and failure cases covered.':'Đã kiểm thử cả chuyển hướng và lỗi.',
 'Sample review.':'Đánh giá mẫu.',
 'Sample verdict':'Kết quả mẫu','PASS':'ĐẠT','FAIL':'KHÔNG ĐẠT','REVIEW':'XEM LẠI','Pending':'Đang chờ','Review skipped':'Đã bỏ qua đánh giá','Unavailable':'Không khả dụng',
 'Capabilities & Tools':'Khả năng & Công cụ','+ Attach Tool / Device':'+ Gắn công cụ / thiết bị','Refresh Capabilities':'Kiểm tra lại khả năng',
 'Plug in your device or local service, then ask Command Advisor or connect your own AI (Antigravity / Claude Code / Codex / Cursor / Grok / Web MCP) via MCP to wire and verify it in DarkBox.':'Cắm thiết bị hoặc khởi động dịch vụ cục bộ, rồi nhờ Cố Vấn Điều Hành hoặc kết nối AI của bạn (Antigravity / Claude Code / Codex / Cursor / Grok / Web MCP) qua MCP để thiết lập và kiểm tra trong DarkBox.',
 'Declared [[tools]], host PATH toolchains, and $EVO_ARSENAL bin/ are three separate counts. Online means that tool\'s check passed.':'Công cụ đã khai báo, bộ công cụ trên PATH và $EVO_ARSENAL bin/ được đếm riêng. Trực tuyến nghĩa là kiểm tra thành công.',
 'Project changed. Ask again for the current project.':'Dự án đã đổi. Hãy hỏi lại cho dự án hiện tại.',
 'Project changed. Close and reopen New Project before continuing.':'Dự án đã đổi. Hãy đóng và mở lại Dự án mới trước khi tiếp tục.',
 'Project changed. Reopen Git Sync for the current project.':'Dự án đã đổi. Hãy mở lại Đồng bộ Git cho dự án hiện tại.',
 'Project changed. Select the saved project again for the current workspace.':'Dự án đã đổi. Hãy chọn lại dự án đã lưu cho không gian làm việc hiện tại.',
 'Project changed. Close and reopen Switch Project for the current workspace.':'Dự án đã đổi. Hãy đóng và mở lại Đổi dự án cho không gian làm việc hiện tại.',
 'ACTIVE_RUN_STOP_TIMEOUT':'Đã gửi yêu cầu dừng nhưng lượt chạy hiện tại vẫn đang hoàn tất. Hãy thử lại hoặc mở hộp riêng.',
 'Stop requested, but the active turn is still finishing. Retry or open a separate box.':'Đã gửi yêu cầu dừng nhưng lượt chạy hiện tại vẫn đang hoàn tất. Hãy thử lại hoặc mở hộp riêng.',
 'A build run is currently active. Choose stop and switch or open a separate box.':'Đang có lượt chạy hoạt động. Hãy chọn dừng rồi đổi dự án hoặc mở hộp riêng.',
 'A build run is currently active. Choose stop_and_switch or spawn_separate.':'Đang có lượt chạy hoạt động. Hãy chọn dừng rồi đổi dự án hoặc mở hộp riêng.',
 'Maximum number of parallel separate boxes is already running.':'Đã đạt số lượng hộp riêng chạy song song tối đa.',
 'Demo preview: Git pull and push are disabled (Download .zip still works).':'Bản mô phỏng: đã tắt kéo và đẩy Git (vẫn tải được tệp .zip).',
 'ZIP download blocked. Remove tokens or private keys from your files and try again.':'Đã chặn tải ZIP. Hãy xóa mã truy cập hoặc khóa riêng trong tệp rồi thử lại.',
 'ZIP download started.':'Đã bắt đầu tải ZIP.',
 'demo000 Demo preview workspace':'demo000 Dự án mô phỏng',
 'Could not download ZIP. Try again.':'Không tải được ZIP. Hãy thử lại.',
 'Workspace exceeds 80 MB export limit.':'Dự án vượt giới hạn xuất ZIP 80 MB.',
 'Check Git history for credential or profile directories before importing or publishing.':'Hãy kiểm tra các thư mục thông tin đăng nhập hoặc hồ sơ trong lịch sử Git trước khi nhập hoặc đẩy dự án.',
 'Check Git index for credential or profile directories before importing.':'Hãy kiểm tra các thư mục thông tin đăng nhập hoặc hồ sơ đang chờ commit trong Git trước khi nhập dự án.',
 'Project changed. Command canceled. Check the project before trying again.':'Dự án đã đổi. Đã hủy lệnh. Hãy kiểm tra dự án trước khi thử lại.',
 'Project changed. Nothing sent.':'Dự án đã đổi. Chưa gửi gì.',
 'Project changed. Nothing sent. Clear the old draft before writing a new note.':'Dự án đã đổi. Chưa gửi gì. Hãy xóa bản nháp cũ trước khi viết ghi chú mới.',
 'Team & Arsenal':'Nhóm & Kho công cụ','Remove':'Gỡ','online':'trực tuyến','offline':'ngoại tuyến','No custom tools configured.':'Chưa cấu hình công cụ riêng.',
 'New project':'Dự án mới','Your current workspace will be archived. Switch back at any time.':'Dự án hiện tại sẽ được lưu. Bạn có thể quay lại bất cứ lúc nào.','Project name':'Tên dự án','Source (leave blank for an empty project)':'Mã nguồn (tùy chọn)','📁 Upload Folder':'📁 Chọn thư mục từ máy','📦 Upload .zip':'📦 Chọn tệp .zip','GitHub URL or server path':'URL GitHub hoặc đường dẫn','Upload a folder or .zip, or paste a public GitHub HTTPS URL or server path. Skips .env files, symlinks, node_modules, .venv and target/.':'Chọn thư mục hoặc tệp .zip trên máy của bạn, kể cả khi kết nối từ xa. Bạn cũng có thể dán liên kết GitHub công khai (https://) hoặc đường dẫn trên máy chủ. Hệ thống bỏ qua .env, liên kết tượng trưng, node_modules, .venv và target/.','Import existing folder or GitHub URL (optional)':'Nhập thư mục có sẵn hoặc link GitHub (tùy chọn)','/path/to/repo or https://github.com/org/repo.git':'/duong/dan/du-an hoặc https://github.com/org/repo.git','Skips .env secrets, symlinks, node_modules, .venv and target/ automatically. Preserves existing PROJECT_BRAIN.md and Git history.':'Tự động bỏ qua file bí mật .env, symlink, node_modules, .venv và target/. Giữ nguyên PROJECT_BRAIN.md và lịch sử Git có sẵn.','Test command (auto-detected if blank)':'Lệnh kiểm thử (tùy chọn — bỏ trống sẽ tự nhận diện)','Example: pytest or npm test':'Ví dụ: pytest hoặc npm test','Project imported.':'Đã nhập dự án có sẵn.','Project imported. Click Start Run when ready.':'Đã nhập xong dự án. Kiểm tra xong hãy bấm Bắt đầu chạy.','Project ready. Click Start Run when ready.':'Đã tạo xong dự án. Kiểm tra xong hãy bấm Bắt đầu chạy.','Project imported and AI team started.':'Đã nhập dự án và bắt đầu chạy đội AI.','Project created and AI team started.':'Đã tạo dự án và bắt đầu chạy đội AI.','AI team started.':'Đội AI đã bắt đầu chạy.','Start Run':'Bắt đầu chạy','Running…':'Đang chạy…','Start AI team rounds on the current project':'Bắt đầu cho đội AI chạy trên dự án hiện tại','Start AI team immediately after creating':'Bắt đầu chạy đội AI ngay sau khi tạo','Initial goal (optional — saved to the board until you click Start Run)':'Mục tiêu ban đầu (tùy chọn — lưu sẵn lên bảng tin, bấm Bắt đầu chạy khi sẵn sàng)','Importing projects is disabled in demo mode.':'Chế độ mô phỏng không hỗ trợ nhập dự án.','Initial goal (optional, starts a run)':'Mục tiêu ban đầu (nếu nhập sẽ bắt đầu chạy)','Cancel':'Hủy','Create project':'Tạo dự án','Close':'Đóng',
 'BENCHED':'TẠM RÚT','FAILED':'LỖI','Auto-benched':'Tự tạm rút','Auto-benched · cooling down':'Tự tạm rút · chờ hồi','No login':'Chưa đăng nhập','Cooldown':'Chờ hồi hạn mức',
 'Show benched cards':'Hiện thẻ tạm rút','Hide benched cards':'Ẩn thẻ tạm rút',
 'Backup also out of 5h quota':'Dự bị cũng hết hạn mức 5 giờ','Backup also out of 7d quota':'Dự bị cũng hết hạn mức 7 ngày',
 'No backup available':'Không có tài khoản dự bị khả dụng','Backup for':'Dự bị cho',
 '5h':'5 giờ','7d':'7 ngày','Remaining':'Còn lại','Reset':'Hồi','Time until quota resets':'Thời gian tới khi hồi hạn mức',
 '5h exhausted':'Hết 5 giờ','7d exhausted':'Hết 7 ngày','Resets in':'hồi sau',
 'After signing in, click Refresh Status and assign a role.':'Sau khi đăng nhập trong trình duyệt, bấm Cập nhật trạng thái rồi chọn vai trò.',
 'Refresh Quota':'Cập nhật hạn mức','Refreshing quota…':'Đang cập nhật hạn mức…',
 'Demo preview: local quota refresh skipped (host files untouched).':'Bản mô phỏng: bỏ qua quét hạn mức cục bộ (không chạm tệp trên máy).',
 'No Codex relay profiles found to probe.':'Không có hồ sơ chuyển tiếp Codex để kiểm tra.',
 'No logged-in Grok profiles found to probe.':'Không có hồ sơ Grok nào đã đăng nhập để quét.',
 'Refreshed local quota files.':'Đã tải lại tệp hạn mức cục bộ.',
 'Refreshed local quota files (automatic Grok billing probe requires POSIX).':'Đã tải lại tệp hạn mức cục bộ (quét Grok tự động chỉ hỗ trợ POSIX).',
 'Refreshed local quota files (`grok` CLI not found on PATH).':'Đã tải lại tệp hạn mức cục bộ (không tìm thấy CLI `grok` trong PATH).',
 'Only connect trusted clients. They can control projects, start runs and inspect screenshots.':'Chỉ kết nối ứng dụng đáng tin cậy. Ứng dụng có thể điều khiển dự án, chạy tác vụ và xem ảnh chụp.',
 'Local stdio':'stdio cục bộ','Remote HTTP':'HTTP từ xa','Run from the project directory in Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI.':'Chạy từ thư mục dự án trong Antigravity, Claude Code, Cursor, Codex CLI hoặc Grok CLI.',
 'Paste into Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI. Runs the disposable demo from any directory (PYTHONPATH is prefilled for this source checkout); for live projects use an absolute --config path.':'Dán vào Antigravity, Claude Code, Cursor, Codex CLI hoặc Grok CLI. Chạy bản mô phỏng từ bất kỳ thư mục nào (đã điền sẵn PYTHONPATH cho bản mã nguồn này); với dự án thật hãy dùng đường dẫn tuyệt đối cho --config.',
 'Paste into Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI. Runs the installed package from any directory (add env.PYTHONPATH if running uninstalled from source); for live projects use an absolute --config path.':'Dán vào Antigravity, Claude Code, Cursor, Codex CLI hoặc Grok CLI. Chạy bản đã cài gói từ mọi thư mục (nếu chạy từ mã nguồn chưa cài gói, thêm env.PYTHONPATH); với dự án thật hãy dùng đường dẫn tuyệt đối cho --config.',
 'Paste into Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI. Uses your resolved Python, PYTHONPATH, and absolute foundry.toml path from any directory.':'Dán vào Antigravity, Claude Code, Cursor, Codex CLI hoặc Grok CLI. Đã điền sẵn Python, PYTHONPATH và đường dẫn foundry.toml tuyệt đối để chạy từ mọi thư mục.',
 'Paste into Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI. Uses your installed Python and absolute foundry.toml path from any directory (add env.PYTHONPATH if running uninstalled from source).':'Dán vào Antigravity, Claude Code, Cursor, Codex CLI hoặc Grok CLI. Dùng Python đã cài gói và đường dẫn foundry.toml tuyệt đối (nếu chạy từ mã nguồn chưa cài gói, thêm env.PYTHONPATH).',
 'Paste into Antigravity, Claude Code, Cursor, Codex CLI or Grok CLI. Replace /path/to/foundry.toml with your absolute config path (add env.PYTHONPATH if running uninstalled from source).':'Dán vào Antigravity, Claude Code, Cursor, Codex CLI hoặc Grok CLI. Thay /path/to/foundry.toml bằng đường dẫn tuyệt đối (nếu chạy từ mã nguồn chưa cài gói, thêm env.PYTHONPATH).',
 'Use a trusted HTTPS endpoint for Web AI. Replace localhost with your reachable server address.':'Dùng HTTPS đáng tin cậy cho AI trên web. Thay localhost bằng địa chỉ máy chủ có thể truy cập.',
 'For Web AI, replace the local address with your HTTPS server (OAuth 2.1 with DCR + PKCE or Bearer token). Keep the unauthenticated HUD private (LAN/SSH/Tailscale) — only expose /mcp, /.well-known/oauth-* and /oauth/* via a trusted HTTPS proxy.':'Với AI trên web, thay địa chỉ cục bộ bằng máy chủ HTTPS của bạn (OAuth 2.1 DCR + PKCE hoặc mã Bearer). Giữ HUD không đăng nhập ở mạng riêng (LAN/SSH/Tailscale) — chỉ mở /mcp, /.well-known/oauth-* và /oauth/* qua proxy HTTPS đáng tin cậy.',
 'Find the token in ops_room/mcp.token or FOUNDRY_MCP_TOKEN / --mcp-token. Paste it above to replace <TOKEN> in the JSON.':'Lấy mã tại ops_room/mcp.token hoặc biến FOUNDRY_MCP_TOKEN / --mcp-token. Dán vào ô trên để thay <TOKEN> trong JSON.',
 'Loopback calls work without a token by default. For an HTTPS proxy, find the token in ops_room/mcp.token or FOUNDRY_MCP_TOKEN / --mcp-token and paste it above to add the Authorization: Bearer header to the JSON.':'Kết nối nội bộ mặc định không cần mã. Khi dùng qua proxy HTTPS, lấy mã tại ops_room/mcp.token hoặc biến FOUNDRY_MCP_TOKEN / --mcp-token rồi dán vào ô trên để thêm header Authorization: Bearer vào JSON.',
 'Turn is finishing. Use Note only to queue a directive, or click Resume to cancel pause.':'Đang chốt lượt. Dùng Ghi chú để thêm chỉ dẫn cho vòng sau, hoặc bấm Tiếp tục để hủy tạm dừng.',
 'Run is paused at checkpoint. Use Note only to add guidance, or click Resume to continue.':'Lượt chạy đang tạm dừng ở mốc lưu. Dùng Ghi chú để bổ sung hướng dẫn, hoặc bấm Tiếp tục.',
 'A run is already in progress. Use Note only to post guidance to the board.':'Đang có lượt chạy. Dùng Ghi chú để gửi thêm hướng dẫn lên bảng tin.',
 'Post directive to BOARD.md and start builders':'Gửi chỉ dẫn lên BOARD.md và chạy đội xây dựng',
 'Check token':'Kiểm tra mã','Verified':'Mã hợp lệ','Invalid token':'Mã không hợp lệ','Cannot check token':'Không thể kiểm tra mã',
 'For server paths, tools and runtime settings (token in ops_room/mcp.token or FOUNDRY_MCP_TOKEN). Applied automatically in this tab until cleared or reloaded.':'Dùng cho đường dẫn máy chủ, công cụ và cấu hình chạy (lấy mã từ ops_room/mcp.token hoặc FOUNDRY_MCP_TOKEN). Tự áp dụng trong thẻ này đến khi xóa hoặc tải lại trang.',
 'Bearer token for server paths':'Mã Bearer cho đường dẫn máy chủ',
 'Only for server paths (token in ops_room/mcp.token or FOUNDRY_MCP_TOKEN). You can also use the token in Capabilities & Tools.':'Chỉ cần cho đường dẫn máy chủ (lấy mã từ ops_room/mcp.token hoặc FOUNDRY_MCP_TOKEN). Có thể dùng mã ở Khả năng & Công cụ.',
 'Bearer token':'Mã Bearer','Paste token':'Dán mã','Reveal':'Hiện','Hide':'Ẩn','Copy token':'Sao chép mã','Copy MCP Config':'Sao chép cấu hình MCP','Copied':'Đã sao chép','Copy manually':'Sao chép thủ công',
 'Name':'Tên','Kind':'Loại','Service':'Dịch vụ','CLI':'Công cụ CLI','HTTP API':'API HTTP','MCP Server':'Máy chủ MCP','Browser':'Trình duyệt','Device':'Thiết bị','Endpoint':'Địa chỉ kết nối','URL or device path':'URL hoặc đường dẫn thiết bị','Description':'Mô tả','Check command':'Lệnh kiểm tra','Executable and arguments':'Tên chương trình và tham số','Usage hint':'Hướng dẫn sử dụng','How should builders use this tool?':'Nhóm nên dùng công cụ này thế nào?',
 'macOS / Linux (bash/zsh):':'macOS / Linux (bash/zsh):','Windows (PowerShell):':'Windows (PowerShell):',
 'Environment overrides':'Tùy chỉnh môi trường','Use one entry per line. Only grant access to trusted devices and paths.':'Mỗi dòng một mục. Chỉ cấp quyền cho thiết bị và đường dẫn đáng tin cậy.','Ports':'Cổng','Hosts':'Máy chủ','Mounts':'Thư mục gắn kết','Devices':'Thiết bị','Default':'Mặc định','On':'Bật','Off':'Tắt','Attach tool':'Gắn công cụ',
 'Clear the advisor role from all profiles':'Gỡ vai trò cố vấn khỏi mọi hồ sơ','No Advisor':'Không dùng cố vấn','Advisor':'Cố vấn','Judge':'Giám khảo','Builder':'Xây dựng','Zone 1':'Vùng 1','Zone 2':'Vùng 2','Team':'','Command':'','Loading…':'Đang tải…','1-Click $HOME OAuth Import':'Nhập OAuth từ $HOME',
 'Run the availability tests':'Chạy kiểm thử độ khả dụng','Track workspace changes':'Theo dõi thay đổi trong dự án',
 'Sign in to the selected profiles':'Đăng nhập vào hồ sơ đã chọn',
 'Import fills each CLI’s main profile without replacing existing files.':'Nhập vào hồ sơ chính của từng CLI, giữ nguyên các tệp đã có.','or':'hoặc','Import $HOME Login':'Nhập tất cả từ $HOME','Refresh Status':'Cập nhật trạng thái','Demo · nothing written':'Mô phỏng · không ghi tệp','Live config':'Cấu hình thật','Memory only':'Trong bộ nhớ',
 'Preview only':'Xem thử','Save Roles to foundry.toml':'Lưu vai trò vào foundry.toml','Apply in Memory':'Áp dụng trong bộ nhớ','Demo only. foundry.toml is not written.':'Chế độ mô phỏng. Không ghi vào foundry.toml.',
 'Interactive preview: test account roles and connect actions safely without touching host files.':'Thử gán vai trò và kết nối mà không thay đổi tệp trên máy chủ.',
 'Connected':'Đã kết nối','Not logged in':'Chưa đăng nhập','Profile ready':'Hồ sơ sẵn sàng','Slots:':'Hồ sơ:','+ Add Failover Slot':'+ Thêm hồ sơ dự phòng','Import $HOME into':'Nhập từ $HOME vào','Device Login':'Đăng nhập thiết bị','Re-login':'Đăng nhập lại','Clone':'Nhân bản','Cloning profile…':'Đang nhân bản hồ sơ…','Clone this login into a new independent profile folder (shares upstream quota; assign any role without signing in again)':'Nhân bản đăng nhập này sang thư mục hồ sơ độc lập mới (dùng chung hạn mức gốc; chọn vai trò dùng ngay không cần đăng nhập lại)','Retry':'Thử lại','Copy login':'Chép lệnh','Copy':'Sao chép','Logged in':'Đã đăng nhập','Failed':'Thất bại','Waiting for browser login…':'Chờ đăng nhập trên trình duyệt…','Copy Code':'Sao chép mã','No profiles selected':'Chưa chọn hồ sơ',
 'Tool attached':'Đã gắn công cụ','Capabilities refreshed':'Đã kiểm tra lại','Note saved.':'Đã lưu ghi chú.','Plan added to the team board.':'Đã gửi kế hoạch lên bảng nhóm.','Reading the board…':'Đang đọc bảng tin…','No reply received.':'Chưa nhận được phản hồi.','Command Advisor updated the recommended plan.':'Cố Vấn Điều Hành đã cập nhật đề xuất mới.'
};
function tr(s){
  if(document.documentElement.lang!=='vi')return s;
  return vi[s]??s.replace(/^Manage all 5 CLIs \((.+) builders · (.+) judges\) without hand-editing foundry.toml\.$/,(_,b,j)=>`Nhóm xây dựng chạy ${b==='local'?'trên máy chạy Foundry':b==='docker'?'trong Docker':'qua SSH'}. Giám khảo chạy ${j==='host'?'trên máy chạy Foundry':'trong Docker'}.`)
    .replace(/^(\d+) accounts? temporarily benched$/,'Đang tạm rút $1 tài khoản')
    .replace(/^Refreshed Codex quota for (\d+) profile\(s\)\.$/,'Đã cập nhật hạn mức Codex cho $1 hồ sơ.')
    .replace(/^Refreshed AGY quota for (\d+) profile\(s\)\.$/,'Đã cập nhật hạn mức AGY cho $1 hồ sơ.')
    .replace(/^Refreshed Codex relay quota for (\d+) profile\(s\)\.$/,'Đã cập nhật số dư token cho $1 hồ sơ chuyển tiếp Codex.')
    .replace(/^Refreshed quota for (\d+) profile\(s\)\.$/,'Đã cập nhật hạn mức cho $1 hồ sơ.')
    .replace(/^Refreshed Grok quota for (\d+) profile\(s\)\.$/,'Đã cập nhật hạn mức Grok cho $1 hồ sơ.')
    .replace(/\((\d+) files? · (?=[\d.]+ [KM]B\)$)/,'($1 tệp · ')
    .replace(/^Unsupported (extra_\w+)\. Configure trusted exceptions in foundry\.toml\.$/,'Không hỗ trợ giá trị $1 này. Cấu hình ngoại lệ đáng tin cậy trong foundry.toml.')
    .replace(/^Invalid (kind|description|usage_hint|endpoint|check_cmd)\.$/,'Trường $1 không hợp lệ.')
    .replace(/^No \[\[judges\]\] configured;.*$/,'Chưa chọn giám khảo. Hệ thống chỉ chạy kiểm tra tầng 1.')
    .replace(/^Multiple builder slots point to the same adapter\+profile_dir\..*$/,'Nhiều thành viên đang dùng chung hồ sơ. Hãy chọn một hồ sơ riêng cho mỗi thành viên để tránh xung đột đăng nhập.')
    .replace(/^Separate profile folders are required across roles \((.+) share or nest a profile_dir\)\..*$/, 'Các vai trò dùng chung thư mục hồ sơ hoặc thư mục lồng nhau. Chọn thư mục riêng cho mỗi vai trò.')
    .replace(/^Unsafe Zone 2 judge adapter\(s\) configured \((.+)\):.*$/,'Không thể dùng $1 để chấm trên máy chủ vì OpenCode thiếu chế độ chỉ đọc. Chọn Codex, Claude, Grok hoặc AGY.')
    .replace(/^DarkBox Foundry requires at least (\d+) CLI slots .*?\(found (\d+)\).*$/,'Cần ít nhất $1 tài khoản CLI cho nhóm xây dựng, hiện có $2. Mở Tài khoản & Vai trò để thêm thành viên hoặc chạy foundry demo để xem thử.')
    .replace(/^HUD is up\. (\d+\/\d+) roster roles are logged in and ready to run\.$/,'Đã đăng nhập $1 vai trò. Sẵn sàng chạy.')
    .replace(/^HUD is up\. (\d+\/\d+) roster roles are logged in\. Sign in under Accounts & Roles before starting a round\.$/,'Đã đăng nhập $1 vai trò. Mở Tài khoản & Vai trò để đăng nhập trước khi chạy.')
    .replace(/^Gate verdict — Judge Only\b/,'Kết quả kiểm tra — Chỉ chấm lại')
    .replace(/^Gate verdict\b/,'Kết quả kiểm tra').replace(/^(Kết quả kiểm tra — )?Round (\d+)/,'$1Vòng $2').replace(/^Operator note\b/,'Ghi chú của người điều hành')
    .replace(/^Review /,'Xem lại ').replace(/^Council pending/,'Đang chờ hội đồng')
    .replace(/^council(?= · |$)/,'Hội đồng').replace(/^fast(?= · |$)/,'Chấm nhanh')
    .replace(/^layer1_failed(?= · |$)/,'Kiểm tra tầng 1 không đạt').replace(/^no_judges_configured(?= · |$)/,'Chưa cấu hình giám khảo')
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
    .replace(/^Run (Codex|Grok|AGY|OpenCode) Device Login for /,'Đăng nhập thiết bị $1 cho ')
    .replace(/^Council review finished \((.+)\) — updating Command Advisor brief…$/,'Hội đồng đã chấm xong ($1) — Cố Vấn đang tổng hợp đề xuất mới…')
    .replace(/^Council review finished \((.+)\)\.$/,'Hội đồng đã chấm xong ($1).')
    .replace(/^Run finished \((.+?) · PASS\)\.$/,'Lượt chạy đã hoàn tất ($1 · ĐẠT).')
    .replace(/^Run finished \((.+?) · FAIL\)\.$/,'Lượt chạy đã hoàn tất ($1 · KHÔNG ĐẠT).')
    .replace(/^Run finished \((.+)\)\.$/,'Lượt chạy đã hoàn tất ($1).')
    .replace(/^✓ GitHub connected \((.+)\)$/,'✓ Đã kết nối GitHub ($1)').replace(/^✓ GitHub connected$/,'✓ Đã kết nối GitHub')
    .replace(/^Signed in to GitHub as (.+) — push\/pull works without pasting tokens\.$/,'Đã đăng nhập GitHub ($1) — đẩy/kéo không cần dán token nữa.')
    .replace(/^Signed in to GitHub — push\/pull works without pasting tokens\.$/,'Đã đăng nhập GitHub — đẩy/kéo không cần dán token nữa.')
    .replace(/^Backup for /,'Dự bị cho ')
    .replace(/^Device Login for /,'Đăng nhập thiết bị cho ')
    .replace(/^Show login command for /,'Hiện lệnh đăng nhập cho ')
    .replace(/^Clone profile /,'Nhân bản hồ sơ ')
    .replace(/^Cloned (.+) into (.+) — assign a role and save\.$/,'Đã nhân bản $1 sang $2 — chọn vai trò rồi bấm lưu.')
    .replace(/^Demo preview: cloned (.+) into (.+) \(host files untouched\)\.$/,'Bản mô phỏng: đã nhân bản $1 sang $2 (không chạm tệp trên máy).')
    .replace(/^`([^`]+)` CLI is not installed on PATH \((.+)\)\. After installing, run:$/,(_,a,h)=>{const hint=h==='Install Grok CLI from xAI CLI distribution'?'Cài Grok CLI từ bản phân phối xAI CLI':(h==='Install Google Antigravity CLI (`agy`)'?'Cài Google Antigravity CLI (`agy`)':(h==='install CLI first'?'cài CLI trước':h));return `Chưa cài CLI \`${a}\` trong PATH (${hint}). Sau khi cài, chạy lệnh sau:`;})
    .replace(/^Claude Code has no device code here\. Run in a terminal, approve browser login, then click Refresh Status\. HOME and CLAUDE_CONFIG_DIR stay isolated \(no API key\)\.$/,'Claude Code không có mã thiết bị ở đây. Chạy trong terminal, xác nhận trên trình duyệt, rồi bấm Cập nhật trạng thái. HOME và CLAUDE_CONFIG_DIR giữ tách riêng (không cần API key).')
    .replace(/^(Codex|Grok|AGY|OpenCode|Claude) Terminal Login/,'Đăng nhập $1 qua terminal')
    .replace(/^(Codex|Grok|AGY|OpenCode) Device Login/,'Đăng nhập $1')
    .replace(/^Copy login command for /,'Sao chép lệnh đăng nhập cho ')
    .replace(/^Copied login command for /,'Đã sao chép lệnh đăng nhập cho ')
    .replace(/^Builder for /,'Xây dựng với ').replace(/^Judge for /,'Giám khảo với ').replace(/^Advisor for /,'Cố vấn với ')
    .replace(/^Pulled (\d+) commit\(s\) \((.+) -> (.+)\) and logged \[GIT SYNC\] to BOARD\.md\.$/,'Đã kéo $1 commit ($2 -> $3) và ghi [GIT SYNC] vào BOARD.md.')
    .replace(/^Already up to date on (.+) \((.+)\)\.$/,'Nhánh $1 ($2) đã ở bản mới nhất.')
    .replace(/^Git (reset|add|diff|commit) failed \(exit (\d+)\)\. Check the local repository and hooks\.$/,'Lệnh git $1 thất bại (mã $2). Hãy kiểm tra kho cục bộ và các hook Git.')
    .replace(/^Pushed (.+) to origin\/(.+)\.$/,'Đã đẩy $1 lên origin/$2.')
    .replace(/^Workspace has (\d+) uncommitted code file\(s\) \((.+)\)\. Commit or Push\/Export your work before pulling from Git\.$/,'Dự án còn $1 tệp mã nguồn chưa commit ($2). Hãy đẩy hoặc xuất code trước khi kéo từ Git.')
    .replace(/^Cannot fast-forward cleanly \((.+)\)\. Push your local branch or start a New Project from GitHub instead\.$/,'Không thể kéo fast-forward tự động ($1). Hãy đẩy nhánh hiện tại hoặc tạo Dự án mới từ GitHub.')
    .replace(/^Secret hygiene check blocked push \((\w+) in Git history, object ([0-9a-f]+)\)\.$/,'Đã chặn đẩy Git. Phát hiện $1 trong lịch sử Git, đối tượng $2.')
    .replace(/^Secret hygiene check blocked push \((\d+) hit\(s\): (.+)\)\. Remove secrets first\.$/,'Đã chặn đẩy Git vì phát hiện $1 bí mật/khóa ($2). Hãy xóa bí mật trước.')
    .replace(/^Device login exited with status (-?\d+): (.+)$/,'Đăng nhập thiết bị thất bại (mã $1): $2')
    .replace(/^Device login exited with status (.+)\.$/,'Đăng nhập thiết bị kết thúc với mã $1.').replace(/^Device login error /,'Lỗi đăng nhập thiết bị ')
    .replace(/^Failed to load accounts: /,'Không tải được tài khoản: ').replace(/^Failed to read Git status: /,'Không đọc được trạng thái Git: ').replace(/CLI not on PATH · /,'Không tìm thấy CLI trên PATH · ').replace(/\$HOME session/,'Phiên $HOME')
    .replace(/^Saved roles to (.+) and reloaded live roster\.$/,'Đã lưu vai trò vào $1 và cập nhật danh sách.')
    .replace(/^Imported OAuth session\(s\) for (.+) into isolated profiles\.$/,'Đã nhập phiên OAuth của $1 vào hồ sơ riêng.')
    .replace(/^Writes (.+) and reloads the roster\.$/,'Ghi $1 và tải lại danh sách.')
    .replace(/^(Codex|Grok) Device Login/,'Đăng nhập thiết bị $1')
    .replace(/^Select at least one Primary (Builder|Judge) account for (\w+) before assigning a Backup\.$/,(_,r,a)=>`Chọn ít nhất 1 tài khoản ${r==='Builder'?'Xây dựng':'Giám khảo'} · Chính cho ${a} trước khi gắn Dự bị.`)
    .replace(/^Select at least one Primary (Builder|Judge) account for (\w+) before adding a Backup\.$/,(_,r,a)=>`Chọn ít nhất 1 tài khoản ${r==='Builder'?'Xây dựng':'Giám khảo'} · Chính cho ${a} trước khi gắn Dự bị.`)
    .replace(/^Role for /,'Vai trò cho ')
    .replace(/^⚠ Auto-bench active: (.+) — runs auto-failover to Backup or bench exhausted accounts until quota resets\.$/,'⚠ Tạm rút $1. Khi chạy, hệ thống chuyển sang tài khoản dự bị nếu có, hoặc chờ hạn mức được cấp lại.')
    .replace(/^0% 7d\b/,'Hết 7 ngày').replace(/^0% 5h\b/,'Hết 5 giờ').replace(/^Cooldown\b/,'Chờ hồi')
    .replace(/\(0% 7d/g,'(Hết 7 ngày').replace(/\(0% 5h/g,'(Hết 5 giờ').replace(/\(No login\)/g,'(Chưa đăng nhập)')
    .replace(/\b5h (\d+%)/g,'5 giờ $1').replace(/\b7d (\d+%)/g,'7 ngày $1')
    .replace(/\b(\d+)d(\d{2})h\b/g,'$1n$2g').replace(/\b(\d+)h(\d{2})m\b/g,'$1g$2p').replace(/(?<=· |\()(\d+)m\b/g,'$1p')
    .replace(/^Selected: (\d+) builders?(?: \(\+(\d+) backup\))? · (\d+) judges?(?: \(\+(\d+) backup\))? · Advisor: /,(_,b,bb,j,jb)=>`Đã chọn: ${b} xây dựng${bb?` (+${bb} dự bị)`:''} · ${j} giám khảo${jb?` (+${jb} dự bị)`:''} · Cố vấn: `)
    .replace(/^Selected: /,'Đã chọn: ')
    .replace(/ \(\+(\d+) backup\)/g,' (+$1 dự bị)')
    .replace(/(\d+) (?:builders?|primary) \+ (\d+) backup/g,'$1 xây dựng + $2 dự bị').replace(/(\d+) (?:builders?|primary)\b/g,'$1 xây dựng')
    .replace(/(\d+) judges? \+ (\d+) backup/g,'$1 giám khảo + $2 dự bị').replace(/(\d+) judges?\b/g,'$1 giám khảo')
    .replace(/^(\d+) shots · scroll$/,'$1 ảnh · cuộn xem thêm').replace(/^(\d+) shots?$/,'$1 ảnh')
    .replace(/^Handles an empty sample window\. Sample review only\. No live model was called\.$/,'Xử lý được trường hợp chưa có mẫu. Chỉ là đánh giá mẫu, không gọi mô hình thật.')
    .replace(/^No false outage before the first probe\. Sample review only\. No live model was called\.$/,'Không báo nhầm sự cố trước lần kiểm tra đầu tiên. Chỉ là đánh giá mẫu, không gọi mô hình thật.')
    .replace(/^Redirect and failure cases covered\. Sample review only\. No live model was called\.$/,'Đã kiểm thử cả chuyển hướng và lỗi. Chỉ là đánh giá mẫu, không gọi mô hình thật.')
    .replace(/ Sample review only\. No live model was called\.$/,' Chỉ là đánh giá mẫu, không gọi mô hình thật.')
    .replace(/ · Advisor\b/g,' · Cố vấn')
    .replace(/^Slot (\d+\/\d+)/,'Hồ sơ $1').replace(/ failovers?\b/,' lần chuyển')
    .replace(/^(\d+) rounds$/,'$1 vòng').replace(/^(\d+) of (\d+) approved$/,'$1/$2 đồng ý')
    .replace(/^Layer 1 · (.*)Council · /,'Tầng 1 · $1Hội đồng · ').replace(/^Pass /,'Đạt ').replace(/^Fail /,'Không đạt ')
    .replace(/^Declared tools · None$/,'Chưa khai báo công cụ').replace(/^Declared tools · /,'Đã khai báo · ').replace(/ online$/,' trực tuyến').replace(/ toolchains found on the host PATH$/,' bộ công cụ trên PATH của máy chủ')
    .replace(/^(\d+) listed$/,'$1 tệp').replace(/^Show all (\d+) messages \((\d+) older\)$/,'Xem cả $1 tin ($2 tin cũ)').replace(/^Show latest (\d+) messages$/,'Xem $1 tin mới nhất')
    .replace(/^CLI (\d+) of /,'CLI $1 / ').replace(/^Judge: (Docker|Host) · Docker OAuth: (On|Off)$/,(_,j,o)=>`Giám khảo: ${j==='Docker'?'Docker':'Máy chủ'} · Docker OAuth: ${o==='On'?'Bật':'Tắt'}`).replace(/Cố vấn: None$/,'Cố vấn: Không có').replace(/^Demo · /,'Mô phỏng · ').replace(/ selected profiles with login$/,' hồ sơ được chọn đã đăng nhập')
    .replace(/ isolated profiles?/g,' hồ sơ riêng').replace(/^Judges \(/,'Giám khảo (').replace(/^Builders \(/,'Nhóm xây dựng (')
    .replace(/^Demo · Read-only$/,'Mẫu · Chỉ đọc').replace(/ · Demo(?= · |$)/g,' · Mẫu')
    .replace(/ · Slot (\d+\/\d+) · /,' · Hồ sơ $1 · ').replace(/ · Auto-benched · /,' · Tự tạm rút · ').replace(/ · Cooling down · /,' · Chờ hồi hạn mức · ').replace(/ · Read-only/,' · Chỉ đọc').replace(/ · Builder$/,' · Xây dựng').replace(/ · Vision$/,' · Thị giác');
}
// Preserve source strings for switching back, without replacing nodes or losing form state.
const originals=new WeakMap();
function translateNode(node){
  const el=node.nodeType===3?node.parentElement:node;
  if(el?.closest?.('#quotaDetails,[data-inline-code]'))return;
  if(!el||!el.closest||el.closest('script,style,code,pre,svg,time,#foundryName,#runSelect option:not([value=""]),#boardPane .msg,#answer,#filesBox,#galleryBox a,.judge .sub:not(.sample-summary),#councilBox>p,#mcpCode,#modalTitle,#actionList,.tool b,.tool p:not(.sample-description),#chainBox,#arsenalDetail,.role-card:not(.advisor-card) .role-top b,.vendor-row,#switchCurrent,#switchTarget,#separateBoxes small,#gitCommits'))return;
  // Preserve profile paths even if they happen to match a translated word, while translating quota chips.
  if(node.nodeType===3 && el.closest('.slot-pill') && !el.closest('.slot-q'))return;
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
  if(typeof latest.board_md==='string')board(latest.board_md);
  translateTree(document.body);
  if($('pauseBtn')){
    const pt=$('pauseBtn').dataset.titleKey?.split(':').slice(1).join(':');
    if(pt){$('pauseBtn').dataset.titleKey=lang+':'+pt;$('pauseBtn').title=tr(pt);}
  }
  // Quota copy is built with tr() at render time, so a language click must rebuild
  // #quotaNotice immediately instead of waiting for the next /api/live poll.
  if(Array.isArray(latest.builders)&&Array.isArray(latest.judges)){
    lastQuotaDetails='';
    renderRoles(latest,latest.live_status||{});
  }
  if(latest.runs)renderRunOptions(latest);
  if($('accountsModal').open&&accountsDraft){
    renderAccountsModal();
    if(activeDeviceSession)renderDeviceBox(activeDeviceSession);
  }
  if($('gitModal').open&&lastGitStatus)renderGitStatus(lastGitStatus);
  if($('mcpModal').open)drawConfig();
  tickRoles();
  flash(document.querySelector('main'));
}
new MutationObserver(records=>{
  if(document.documentElement.lang==='vi')for(const record of records){
    for(const node of record.addedNodes)translateTree(node);
  }
}).observe(document.body,{subtree:true,childList:true});
refresh();
setInterval(()=>refresh({periodic:true}),2000);
</script>
</body>
</html>
"""

# -*- coding: utf-8 -*-
"""内嵌单页界面。整页就是一个字符串，改界面只动这里。"""

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>HiFi 播放列表工具</title>
<style>
:root{
  --bg:#12141a; --panel:#191c24; --panel2:#1f232d; --line:#2b3040;
  --fg:#e6e9f0; --dim:#8b93a7; --acc:#4c8dff; --acc2:#3ad29f; --warn:#ffb020; --danger:#ff5d5d;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
  font:13px/1.5 "Microsoft YaHei UI","Segoe UI",system-ui,sans-serif;height:100vh;display:flex;flex-direction:column;overflow:hidden}
header{padding:10px 14px;border-bottom:1px solid var(--line);display:flex;gap:8px;align-items:center;flex-wrap:wrap;background:var(--panel)}
h1{font-size:15px;margin:0 10px 0 0;font-weight:600;letter-spacing:.5px}
h1 span{color:var(--acc)}
.tabs{display:flex;gap:2px;padding:0 14px;background:var(--panel);border-bottom:1px solid var(--line)}
.prog{height:24px;position:relative;background:#0f1218;border-bottom:1px solid var(--line);overflow:hidden;flex:none}
.progfill{position:absolute;left:0;top:0;bottom:0;width:0;background:linear-gradient(90deg,#274a78,#4c8dff);transition:width .35s ease}
#progtxt{position:relative;display:block;padding:0 12px;font-size:11px;line-height:24px;color:#dfe8ff;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;text-shadow:0 1px 2px #0008}
.badmark{color:#ff6b6b;font-size:10px;border:1px solid #ff6b6b55;border-radius:3px;padding:0 3px;margin-left:4px;flex:none}
.tab{padding:8px 16px;cursor:pointer;color:var(--dim);border-bottom:2px solid transparent;font-size:13px}
.tab.on{color:var(--fg);border-bottom-color:var(--acc)}
.wrap{flex:1;display:flex;min-height:0;min-width:0}
.page{flex:1;display:none;flex-direction:column;min-height:0;min-width:0}
.page.on{display:flex}
.split{flex:1;display:flex;min-height:0;min-width:0}
.col{display:flex;flex-direction:column;min-width:0;min-height:0}
.col.left{flex:1.15;border-right:1px solid var(--line)}
.col.right{flex:1;background:var(--panel)}
.bar{padding:8px 10px;display:flex;gap:6px;align-items:center;flex-wrap:wrap;border-bottom:1px solid var(--line)}
input,select,button{font-family:inherit;font-size:12px;color:var(--fg);background:var(--panel2);
  border:1px solid var(--line);border-radius:5px;padding:5px 8px;outline:none}
input:focus,select:focus{border-color:var(--acc)}
input[type=text]{min-width:0}
button{cursor:pointer;white-space:nowrap}
button:hover{border-color:#3d465e;background:#252a36}
button.pri{background:var(--acc);border-color:var(--acc);color:#fff;font-weight:600}
button.pri:hover{background:#5f9bff}
button.ghost{background:transparent}
button:disabled{opacity:.4;cursor:not-allowed}
.list{flex:1;overflow:auto;min-height:0}
.row{display:flex;gap:8px;align-items:center;padding:4px 10px;cursor:pointer;border-bottom:1px solid #1d2129}
.row:hover{background:#20252f}
.row.sel{background:#233050}
.row input[type=checkbox]{accent-color:var(--acc);margin:0;flex:none}
.row .nm{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .dr{color:var(--dim);font-size:11px;max-width:42%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;direction:rtl;text-align:right}
.row .sz{color:#6f7891;font-size:11px;width:56px;text-align:right;flex:none}
.row .sb{color:var(--dim);font-size:11px;max-width:44%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:none}
.row .play{flex:none;color:#5c6579;font-size:11px;cursor:pointer;padding:0 3px;line-height:1}
.row .play:hover{color:var(--acc)}
.dim2{color:#6f7891;font-size:11px}
/* 音质档位徽标：只说明容器/采样率档位，不代表「真假无损」——那个得看频谱 */
.q{flex:none;font-size:10px;line-height:1.5;padding:0 4px;border-radius:3px;border:1px solid;white-space:nowrap}
.q-dsd{color:#ffc46b;border-color:#ffc46b55;background:#3a2f14}
.q-hi{color:#8fb8ff;border-color:#8fb8ff55;background:#1b2740}
.q-ll{color:#6fcf97;border-color:#6fcf9755;background:#16281f}
.q-ly{color:#8b93a7;border-color:#8b93a755;background:#20242c}
.plrow{display:flex;gap:8px;align-items:center;padding:5px 10px;border-bottom:1px solid #1d2129;cursor:grab}
.plrow:hover{background:#20252f}
.plrow.drag{opacity:.35}
.plrow.over{border-top:2px solid var(--acc)}
.plrow .idx{color:var(--dim);width:26px;font-size:11px;flex:none;text-align:right}
.plrow .ck{accent-color:var(--acc);margin:0;flex:none}
.plrow .play{flex:none;color:#5c6579;font-size:11px;cursor:pointer;padding:0 3px;line-height:1}
.plrow .play:hover{color:var(--acc)}
.plrow .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.plrow .x{opacity:.5;padding:0 4px;background:none;border:none;color:var(--danger);font-size:14px}
.plrow .x:hover{opacity:1}
.empty{padding:24px;color:var(--dim);text-align:center;font-size:12px}
footer{border-top:1px solid var(--line);background:var(--panel);padding:8px 10px;display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.tag{font-size:11px;color:var(--dim);padding:2px 6px;border:1px solid var(--line);border-radius:4px}
.badge{font-size:11px;padding:1px 6px;border-radius:10px;background:#233050;color:#9dc0ff}
pre{margin:0;padding:8px 10px;background:#0d0f14;border-top:1px solid var(--line);
  font:11px/1.55 Consolas,"Cascadia Mono",monospace;color:#a9b4cc;height:118px;flex:none;overflow:auto;white-space:pre-wrap;word-break:break-all}
.toast{position:fixed;right:16px;bottom:16px;background:#22303f;border:1px solid #35526e;
  color:#dff0ff;padding:9px 14px;border-radius:6px;box-shadow:0 6px 24px #0008;opacity:0;transition:.2s;font-size:12px;max-width:520px}
.toast.on{opacity:1}
.cfg{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 10px;border-bottom:1px solid var(--line);background:#151821}
.cfg label{color:var(--dim);font-size:11px}
/* 按钮单独成组靠右：留在那条长队里会跟输入框抢宽度，窗口一窄「保存 m3u」就被挤到边缘外
   （v1.6.7 实测 2040px 窗口下整行刚好占 2030px，只剩 10px 余量）。margin-left:auto 让它
   自己有地方就靠右、不够就整组换行，绝不会被裁掉半个。 */
.cfg .acts{display:flex;gap:6px;flex:none;margin-left:auto}
.hint{color:#6f7891;font-size:11px;padding:0 10px 8px}
.ver{font-size:11px;color:#6f7891;font-weight:400;margin-left:2px}
.kbd{background:#262b36;padding:0 4px;border-radius:3px;border:1px solid #333a4a;font-size:11px}
/* 顶部「更多」菜单：增量扫描 / 补全标签 / 校验索引 / 重建全部收在这里 */
.more{position:relative}
.menu{position:absolute;right:0;top:100%;margin-top:5px;background:#1b1f28;border:1px solid var(--line);
  border-radius:6px;min-width:196px;padding:4px;display:none;z-index:40;box-shadow:0 10px 28px #0009}
.menu.on{display:block}
.menu .mi{padding:7px 10px;border-radius:4px;cursor:pointer;font-size:12px;white-space:nowrap}
.menu .mi:hover{background:#243348}
.menu .mi span{display:block;color:#6f7891;font-size:10px;margin-top:2px}
.menu .mi.off{opacity:.35;pointer-events:none}
/* 页5 统计：一行一条，中间一条按比例的细条 */
.srow{display:flex;gap:10px;align-items:center;padding:6px 12px;border-bottom:1px solid #1d2129;font-size:12px}
.srow:hover{background:#1b2029}
.srow .rk{flex:none;width:26px;text-align:right;color:var(--dim);font-size:11px}
.srow .nm{flex:none;max-width:40%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.srow .sbar{flex:1;min-width:46px;height:6px;background:#1b2029;border-radius:3px;overflow:hidden}
.srow .sbar i{display:block;height:100%;background:var(--acc);opacity:.5}
.srow .vl{flex:none;min-width:62px;text-align:right;color:#9dc0ff;font-size:11px}
.srow .ex{flex:none;color:#6f7891;font-size:11px;max-width:32%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

.dgroup{border:1px solid var(--line);border-radius:8px;margin:8px 0;background:#171b23;overflow:hidden}
.dghead{display:flex;align-items:center;gap:8px;padding:8px 10px;background:#1b2029;border-bottom:1px solid var(--line);cursor:pointer}
.dgtitle{font-weight:600;color:#e6ecf7;font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:380px}
.dgnote{color:#7f8aa3;font-size:11px;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chip{font-size:10px;padding:2px 7px;border-radius:9px;flex:none;font-weight:600}
.chip.confirm{background:#173d28;color:#6ee7a0;border:1px solid #235c3c}
.chip.version{background:#3b3217;color:#e8c46a;border:1px solid #6a5a24}
.chip.suspect{background:#3a2136;color:#e79ad4;border:1px solid #6b3a60}
.dbody{display:none;padding:4px 0}
.dgroup.open .dbody{display:block}
.ditem{display:flex;align-items:center;gap:8px;padding:5px 10px;font-size:12px;border-top:1px solid #1d222c}
.ditem:first-child{border-top:0}
.ditem .nm{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#cfd8e8}
.ditem .ar{width:132px;color:#8e9ab3;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:none}
.ditem .al{width:132px;color:#79859c;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:none}
.ditem .me{width:58px;color:#7f8aa3;text-align:right;flex:none}
.ditem .sz{width:62px;color:#6f7891;text-align:right;flex:none}
.ditem .ex{width:32px;color:#6f7891;flex:none}
.ditem .dr{width:112px;color:#5f6a80;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:none}
.ditem.keep{background:#16281f}
.keepbadge{font-size:10px;color:#6ee7a0;border:1px solid #235c3c;border-radius:8px;padding:0 6px;flex:none}
.dopts{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:2px 16px;padding:8px 12px;border-bottom:1px solid var(--line);background:var(--panel)}
.dopts label{font-size:12px;color:#a9b4cc;display:flex;align-items:flex-start;gap:6px;line-height:1.45;padding:2px 0}
.dopts label input{margin-top:2px}
.dopts label input{accent-color:#4c8dff}
.dopts .lock{color:#6f7891}
.dbar{display:flex;align-items:center;gap:8px;padding:6px 12px;border-bottom:1px solid var(--line);background:#141821;flex-wrap:wrap}
.dbar #dstat{white-space:nowrap;flex:none}
.dbar button{white-space:nowrap;flex-shrink:0}
@media (max-width: 880px){ #clist .ditem .dr, #tlist .ditem .dr{display:none} }
.ditem .nm{min-width:0}
.dbar #dmove,.dbar #drestore{white-space:nowrap}
.danger{background:#5a2230;border:1px solid #8d3546;color:#ffd6dc;padding:6px 12px;border-radius:6px;cursor:pointer}
.danger:disabled{opacity:.4;cursor:not-allowed}
.revbar{background:#191d26;border-top:1px solid var(--line)}
.revbar b{font-size:12px;color:#cfd8e8}
.revlist{max-height:32vh;min-height:56px;flex:0 0 auto;border-top:1px solid var(--line);overflow:auto}
.mask{position:fixed;inset:0;background:rgba(6,9,14,.66);display:none;z-index:60;align-items:center;justify-content:center}
.mask.on{display:flex}
.mbox{background:var(--panel);border:1px solid var(--line);border-radius:8px;min-width:min(620px,92vw);max-width:92vw;max-height:72vh;display:flex;flex-direction:column;overflow:hidden}
.mhead{display:flex;align-items:center;gap:10px;padding:9px 12px;border-bottom:1px solid var(--line);font-size:12px;color:#cfd8e8}
.mhead b{font-weight:600}
.mbody{overflow:auto}
.mrow{display:flex;align-items:center;gap:10px;padding:8px 12px;border-bottom:1px solid #1b212c;cursor:pointer;font-size:12px}
.mrow:hover{background:#1d2432}
.mrow .nm{flex:0 0 auto;max-width:38%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#e6edf9}
.mrow .dr{flex:1;min-width:0;color:#7f8aa3;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px}
.mrow .sz{flex:none;color:#8b93a7;font-size:11px}
.plrow.miss .nm{color:#ff9b9b}
/* 按列表选歌手 / 专辑 */
.col.left{position:relative}
.fbar{border-top:1px solid var(--line);padding-top:6px;padding-bottom:6px}
.fbar .hint{color:#8b93a7;font-size:11px}
.fbtn.on{border-color:var(--acc);color:#dfe8ff;background:#1d2a44}
.fchip{display:inline-flex;align-items:center;gap:4px;font-size:11px;background:#1d2a44;border:1px solid #2f4a7a;
  color:#cfdfff;border-radius:10px;padding:1px 7px;max-width:280px}
.fchip b{font-weight:600;color:#eaf1ff;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:200px}
.fchip i{cursor:pointer;font-style:normal;color:#8fa6cc;padding:0 2px}
.fchip i:hover{color:#fff}
.pop{position:absolute;z-index:40;background:var(--panel);border:1px solid var(--line);border-radius:8px;
  box-shadow:0 14px 34px #000a;display:none;flex-direction:column;width:min(410px,94%);
  max-height:min(62vh,520px);overflow:hidden}
.pop.on{display:flex}
.pophead{display:flex;gap:6px;align-items:center;padding:7px 8px;border-bottom:1px solid var(--line)}
.pophead input{flex:1;min-width:0}
.pophead select{flex:none;padding:4px 2px}
.poplist{overflow:auto;flex:1;min-height:0}
.alpha{display:flex;flex-wrap:wrap;gap:1px;padding:5px 7px;border-bottom:1px solid var(--line);background:#141924}
.alpha b{flex:0 0 auto;width:23px;text-align:center;font-size:10px;font-weight:400;
  color:#4d5668;border:1px solid transparent;border-radius:4px;padding:1px 0;user-select:none}
.alpha b.on{color:#9fb0cc;cursor:pointer}
.alpha b.on:hover{background:#1d2432;border-color:var(--line);color:#e6eefc}
.alpha b.sel{background:#233050;border-color:#33527f;color:#cfe1ff}
.poprow{display:flex;gap:8px;align-items:center;padding:5px 10px;font-size:12px;cursor:pointer;border-bottom:1px solid #1b212c}
.poprow:hover{background:#1d2432}
.poprow.on{background:#233050}
.poprow .n{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#dfe7f5}
.poprow .s{flex:none;color:#6f7891;font-size:11px;max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.poprow .c{flex:none;color:#7f8aa3;font-size:11px;min-width:34px;text-align:right}
.popnone{padding:20px;text-align:center;color:var(--dim);font-size:12px}
.plrow .warn{color:#ff9b9b;font-size:11px;flex:none}
.fixbtn{flex:none;font-size:11px;padding:1px 6px;border-radius:4px;cursor:pointer;
  background:#1e2a3d;border:1px solid #2f4560;color:#8fb6e8}
.fixbtn:hover{background:#243348;color:#cfe1ff}
.plalt{display:flex;gap:8px;align-items:center;padding:4px 10px 4px 44px;font-size:11px;
  background:#141a24;border-bottom:1px solid #1a1f28;cursor:pointer}
.plalt:hover{background:#1b2431}
.plalt .why{flex:none;color:#7f8aa3;border:1px solid #2b3444;border-radius:3px;padding:0 4px}
.plalt .nm{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#b9c7dd}
.plalt .sb{flex:none;color:#66708a;max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.plalt .du{flex:none;color:#66708a}
/* 页6 歌词管理 */
.lyrow{display:flex;gap:8px;align-items:center;padding:5px 10px;border-bottom:1px solid #1d2129;font-size:12px}
.lyrow:hover{background:#1b2029}
.lyrow .lnm{flex:0 1 30%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#e6ecf7}
.lyrow .lar{flex:0 1 16%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#8e9ab3;font-size:11px}
.lyrow .lb{flex:none;font-size:10px;padding:1px 6px;border-radius:9px;border:1px solid #8b93a755;color:#8b93a7;background:#20242c}
.lyrow .lb.same{color:#6fcf97;border-color:#6fcf9755;background:#16281f}
.lyrow .lb.lrc{color:#8fb8ff;border-color:#8fb8ff55;background:#1b2740}
.lyrow .lb.root{color:#ffc46b;border-color:#ffc46b55;background:#3a2f14}
.lyrow .lf{flex:none;max-width:210px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#66708a;font-size:11px}
.lyrow .lact{flex:none;display:flex;gap:4px;margin-left:auto}
.lyrow .lact button{padding:2px 7px;font-size:11px}
.lyrow .lp{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#8e9ab3;font-size:11px}
.lyrow .lyck{flex:none;accent-color:#4c8dff;margin:0}
.lyrow.on{background:#1c2a3f}
.lymrow{display:flex;gap:8px;align-items:flex-start;padding:6px 10px;border-bottom:1px solid #1d2129;font-size:12px}
.lymrow .lf{flex:0 1 34%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#8e9ab3}
.lymrow .lt{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#e6ecf7}
.lymrow .lm{flex:none;font-size:10px;padding:1px 6px;border-radius:9px;border:1px solid #8b93a755;color:#8b93a7}
.lymrow .lm.ok{color:#6fcf97;border-color:#6fcf9755}
.lymrow .lm.no{color:#ff8f8f;border-color:#ff8f8f55}
.kindtag{flex:none;font-size:10px;padding:0 5px;border-radius:3px;border:1px solid #8b93a755;color:#9fb0cc}
/* 页② 列表体检 */
.chkrow{display:flex;gap:8px;align-items:center;padding:5px 10px;border-bottom:1px solid #1d2129;font-size:12px}
.chkrow:hover{background:#1b2029}
.chkrow input[type=checkbox]{accent-color:var(--acc);margin:0;flex:none}
.chkrow .nm{flex:0 1 26%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#e6ecf7}
.chkrow .dr{flex:1;min-width:0;color:#66708a;font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;direction:rtl;text-align:right}
.chkrow .ct{flex:none;color:#8b93a7;font-size:11px;white-space:nowrap}
.chkrow .ct b.bad{color:#ff9b9b}
.chkrow .ct b.fix{color:#6fcf97}
.chkrow button{padding:2px 7px;font-size:11px;flex:none}
.chkdet{display:flex;gap:8px;align-items:center;padding:4px 10px 4px 34px;font-size:11px;background:#141a24;border-bottom:1px solid #1a1f28}
.chkdet .old{flex:0 1 38%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#ff9b9b}
.chkdet select{flex:1;min-width:0;font-size:11px;padding:2px 4px}
.chkdet .noalt{flex:1;color:#66708a}
/* 页⑥ 批量补齐缺词 */
.lybrow{display:flex;gap:8px;align-items:center;padding:5px 10px;border-bottom:1px solid #1d2129;font-size:12px}
.lybrow:hover{background:#1b2029}
.lybrow input[type=checkbox]{accent-color:var(--acc);margin:0;flex:none}
.lybrow .lnm{flex:0 1 24%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#e6ecf7}
.lybrow .lar{flex:0 1 13%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#8e9ab3;font-size:11px}
.lybrow .lm{flex:none;font-size:10px;padding:1px 6px;border-radius:9px;border:1px solid #8b93a755;color:#8b93a7;cursor:help}
.lybrow .lm.ok{color:#6fcf97;border-color:#6fcf9755}
.lybrow .lm.mid{color:#e8c46a;border-color:#6a5a24}
.lybrow .lm.no{color:#ff8f8f;border-color:#ff8f8f55}
.lybrow .lc{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#8e9ab3;font-size:11px}
.lybrow button{padding:2px 7px;font-size:11px;flex:none}
.lybprev{padding:6px 10px 6px 34px;background:#141a24;border-bottom:1px solid #1a1f28}
.lybprev pre{height:150px;border-top:none}
</style></head><body>

<header>
  <h1>HiFi <span>播放列表工具</span> <span class="ver">v__VER__</span></h1>
  <span class="tag">卡根目录</span>
  <select id="drv" style="min-width:250px"></select>
  <button class="ghost" onclick="refreshDrives()">刷新盘符</button>
  <button class="ghost" onclick="pick('')">浏览…</button>
  <button class="pri" id="scanBtn" onclick="loadIndex()">扫描 / 载入</button>
  <div class="more" id="more">
    <button class="ghost" id="moreBtn" onclick="toggleMore(event)" title="不常用的索引维护操作">更多 ▾</button>
    <div class="menu" id="moreMenu">
      <div class="mi" id="incBtn" onclick="incScan()">增量扫描…<span>只补这次新加的文件</span></div>
      <div class="mi" id="fixBtn" onclick="repairTags()">补全标签<span>重读还没有标签的曲目</span></div>
      <div class="mi" id="retagBtn" onclick="retagAll()">重读标签<span>解析逻辑更新后用：全部重读，不扫目录</span></div>
      <div class="mi" id="verBtn" onclick="verifyIndex()">校验索引<span>剔掉卡上已删除的条目</span></div>
      <div class="mi" id="reBtn" onclick="startJob('')">重建全部<span>重读每首歌的标签，最慢</span></div>
    </div>
  </div>
  <button class="ghost" id="stopBtn" onclick="stopJob()" style="display:none;color:#ff9b9b">停止</button>
  <span id="stat" class="tag">未扫描</span>
  <span id="tagstale" class="tag" style="display:none;cursor:pointer" onclick="retagAll()"
    title="这份索引是旧版标签解析器写的，点这里重读全部标签（不重新扫目录，比「重建全部」快）">标签待更新</span>
</header>
<div class="prog" id="prog" style="display:none"><div class="progfill" id="progfill"></div><span id="progtxt"></span></div>

<div class="tabs">
  <div class="tab on" data-p="p1">① 生成播放列表</div>
  <div class="tab" data-p="p2">② 修复已有 m3u（改盘符）</div>
  <div class="tab" data-p="p3">③ 查重复</div>
  <div class="tab" data-p="p4">④ 清理空文件夹</div>
  <div class="tab" data-p="p5">⑤ 统计</div>
  <div class="tab" data-p="p6">⑥ 歌词</div>
</div>

<div class="wrap">
  <!-- ================= 页1 ================= -->
  <div class="page on" id="p1">
    <div class="split">
      <div class="col left">
        <div class="bar">
          <input id="q" type="text" placeholder="搜索：歌名 / 文件夹（空格分词）" style="flex:1" oninput="renderFiles()">
          <button onclick="checkAll(true)">全选结果</button>
          <button onclick="checkAll(false)">取消勾选</button>
          <label style="color:#8b93a7;font-size:11px;display:flex;align-items:center;gap:4px">
            <input type="checkbox" id="onlybad" style="accent-color:#ff6b6b" onchange="renderFiles()">只看损坏</label>
        </div>
        <div class="bar fbar">
          <span class="hint">按列表选</span>
          <button class="ghost fbtn" id="fartBtn" onclick="facetOpen('art')" title="从歌手列表里挑，不用打字">歌手 ▾</button>
          <button class="ghost fbtn" id="falbBtn" onclick="facetOpen('alb')" title="从专辑列表里挑，不用打字">专辑 ▾</button>
          <select id="fqual" onchange="renderFiles();saveState()" style="min-width:108px"
                  title="按音质档位筛。只标档位（DSD / Hi-Res / 无损 / 有损），不代表真假无损">
            <option value="">品质：全部</option>
            <option value="hires">Hi-Res 及以上</option>
            <option value="ll">仅无损</option>
            <option value="ly">仅有损</option>
            <option value="dsd">仅 DSD</option>
          </select>
          <span id="fchips" style="display:flex;gap:6px;flex-wrap:wrap"></span>
          <span style="flex:1"></span>
          <button class="ghost" id="fclear" onclick="facetReset()" style="display:none">清除筛选</button>
        </div>
        <div class="bar" style="border-top:1px solid var(--line)">
          <span id="fcnt" class="tag">0 个文件</span>
          <button class="ghost" onclick="sortFiles('name')">按文件名</button>
          <button class="ghost" onclick="sortFiles('dir')">按文件夹</button>
          <button class="ghost" onclick="sortFiles('size')">按大小</button>
          <span style="flex:1"></span>
          <button class="pri" onclick="addChecked()">加入列表 →</button>
        </div>
        <div class="pop" id="pop">
          <div class="pophead">
            <input id="popq" type="text" placeholder="在列表里找…" oninput="popRender()">
            <select id="popsort" onchange="popRender()">
              <option value="name">按名称</option>
              <option value="count">按数量</option>
            </select>
            <button class="ghost" onclick="popClose()" title="关闭">×</button>
          </div>
          <div class="alpha" id="popalpha"></div>
          <div class="poplist" id="poplist"></div>
        </div>
        <div class="list" id="files"><div class="empty">先选择卡根目录，点「扫描歌曲」<br>（插上卡后选对应的盘符即可，A 盘是播放器内部的叫法）</div></div>
      </div>
      <div class="col right">
        <div class="bar">
          <b>播放列表</b> <span id="pcnt" class="badge">0 首</span>
          <span id="loadTag" class="tag" style="display:none"></span>
          <span style="flex:1"></span>
          <button class="ghost" id="playAll" onclick="playAll()"
            title="整个列表交给系统默认播放器，由它自己排队">▶ 全部</button>
          <button class="ghost" onclick="m3uPick()" title="从卡上选一个已有 m3u 读进来，改完可另存或覆盖原文件">载入 m3u…</button>
          <button class="ghost" id="fixAll" style="display:none" onclick="fixAllAlts()"
            title="把所有「缺」的条目换成找到的同曲候选（每首取第一个）">替换失效</button>
          <button class="ghost" onclick="clearPl()">清空</button>
        </div>
        <div class="bar">
          <input id="plq" type="text" placeholder="搜索列表（空格分词）"
                 title="匹配歌名 / 歌手 / 专辑 / 所在文件夹，空格分隔多个关键字"
                 style="flex:1;min-width:110px" oninput="renderPl()">
          <span id="plcnt" class="tag" style="display:none"></span>
          <button class="ghost" onclick="plCheckAll()" title="勾选 / 取消当前搜索结果里的全部条目">全选</button>
          <button class="ghost" onclick="moveSel(-1)">↑</button>
          <button class="ghost" onclick="moveSel(1)">↓</button>
          <button class="ghost" onclick="sortPl()">按名排序</button>
          <button class="ghost" id="plPlaySel" onclick="playSel()" disabled
            title="把勾选的条目一次交给系统播放器">▶ 选中 (0)</button>
          <button class="ghost" id="plRmSel" onclick="rmSel()" disabled
            title="从列表里去掉勾选的条目（不动文件）">移除 (0)</button>
        </div>
        <div class="bar">
          <button class="ghost" onclick="plDedup()" title="去掉列表里重复的条目（保留第一次出现的位置）">去重</button>
          <button class="ghost" onclick="plShuffle()" title="随机打乱顺序（ Fisher-Yates 洗牌）">洗牌</button>
          <button class="ghost" id="plDurBtn" onclick="plSortDur()"
            title="按标签时长排序；没有时长的排在最后。再点一次反向">按时长排序</button>
          <button class="ghost" onclick="plSplitOpen()"
            title="每 N 首拆成一个 m3u 分别保存（播放器对单个列表长度有限制时用）">拆分保存…</button>
          <span style="flex:1"></span>
          <span id="plCap" class="dim2" title="列表总大小 / 卡剩余空间（剩余以最近一次刷新盘符为准）"></span>
        </div>
        <div class="list" id="pl"><div class="empty">左边勾歌 → 「加入列表」<br>列表内可拖动排序</div></div>
      </div>
    </div>

    <div class="cfg">
      <label>保存到</label>
      <select id="outmode" style="min-width:150px">
        <option value="Playlist">Playlist 文件夹（默认）</option>
        <option value="">卡根目录</option>
        <option value="__custom">自定义…</option>
      </select>
      <input id="outdir" type="text" style="width:168px;display:none" placeholder="相对卡根目录，如 Playlist">
      <button class="ghost" id="outpick" style="display:none" onclick="pick('outdir')">…</button>
      <label>文件名</label>
      <input id="fname" type="text" value="Playlist1" style="width:130px">
      <label>路径写法</label>
      <select id="mode">
        <option value="device">设备路径 A:\（推荐，和现在一样）</option>
        <option value="relative">相对路径（不含盘符）</option>
        <option value="local">本机绝对路径（当前盘符）</option>
      </select>
      <label>前缀</label>
      <input id="prefix" type="text" value="A:" style="width:52px">
      <label>分隔符</label>
      <select id="sep"><option value="\">\ 反斜杠</option><option value="/">/ 斜杠</option></select>
      <label>编码</label>
      <select id="enc">
        <option value="utf-8">UTF-8（与原文件一致）</option>
        <option value="utf-8-sig">UTF-8 带 BOM</option>
        <option value="gb18030">GB18030 / GBK</option>
      </select>
      <label>头部</label>
      <select id="header"><option value="none">无（裸路径）</option><option value="extm3u">#EXTM3U</option><option value="extinf">#EXTM3U + #EXTINF</option></select>
      <label>并发</label>
      <select id="workers"><option>4</option><option selected>8</option><option>12</option><option>16</option></select>
      <span class="acts">
        <button onclick="preview()">预览</button>
        <button class="pri" onclick="save()">保存 m3u</button>
        <button class="pri" id="ovBtn" style="display:none" onclick="save(true)"
                title="直接写回刚才载入的那个文件，写前自动备份 .bak">覆盖原文件</button>
      </span>
    </div>
    <pre id="pv">预览区：生成后的前若干行会显示在这里。</pre>
  </div>

  <!-- ================= 页2 ================= -->
  <div class="page" id="p2">
    <div class="bar">
      <span class="tag">卡根目录</span>
      <select id="drv2" style="min-width:230px"></select>
      <button class="ghost" onclick="syncDrv2()">同步上面的选择</button>
      <button class="pri" onclick="findM3U()">扫描卡上的 m3u</button>
      <button class="ghost" onclick="m3uCheck()"
        title="一次检查卡上所有 m3u：统计死链、找同曲候选，可批量换版本">体检所有列表</button>
      <span id="mstat" class="tag">未扫描</span>
      <span style="flex:1"></span>
      <button class="ghost" onclick="checkM(true)">全选</button>
      <button class="ghost" onclick="checkM(false)">取消</button>
    </div>
    <div class="list" id="mlist"><div class="empty">扫描后勾选要修的播放列表，多选可批量处理</div></div>
    <div id="chkWrap" style="display:none;flex:none;border-top:1px solid var(--line)">
      <div class="bar" style="background:#141821">
        <b style="font-size:12px">列表体检</b>
        <span id="chkSum" class="tag"></span>
        <span style="flex:1"></span>
        <button class="ghost" onclick="chkPickAll(true)">全选可修</button>
        <button class="ghost" onclick="chkPickAll(false)">全不选</button>
        <button class="ghost" onclick="m3uCheck()">重新体检</button>
        <button class="pri" id="chkFix" onclick="chkFixSel()" disabled>修复勾选的列表</button>
      </div>
      <div class="list" id="chkList" style="max-height:34vh;flex:none"></div>
    </div>
    <div class="cfg">
      <label>改成</label>
      <select id="rmode">
        <option value="device">设备路径（A:\ 开头）</option>
        <option value="local">当前盘符（在本机播放用）</option>
        <option value="relative">相对路径（不含盘符）</option>
      </select>
      <label>前缀</label>
      <input id="rprefix" type="text" value="A:" style="width:52px">
      <label>分隔符</label>
      <select id="rsep"><option value="\">\</option><option value="/">/</option></select>
      <label>编码</label>
      <select id="renc">
        <option value="utf-8">UTF-8</option>
        <option value="utf-8-sig">UTF-8 BOM</option>
        <option value="gb18030">GB18030</option>
      </select>
      <label><input type="checkbox" id="bak" checked style="accent-color:#4c8dff"> 备份为 .bak</label>
      <span class="acts">
        <button onclick="rewrite(true)">预览改动</button>
        <button class="pri" onclick="rewrite(false)">执行</button>
      </span>
    </div>
    <pre id="rpv">预览区：勾选文件后点「预览改动」，会显示改写前后的前几行。</pre>
  </div>

  <!-- ================= 页3 查重复 ================= -->
  <div class="page" id="p3">
    <div class="dopts" id="dopts">
      <label><input type="checkbox" data-opt="diff_artist"> 歌手不同也算疑似（同名同长）</label>
      <label><input type="checkbox" data-opt="same_artist_diff_dur" checked> 同歌手同名·时长不同 → 版本</label>
      <label><input type="checkbox" data-opt="remaster" checked> remaster / 重制 → 版本</label>
      <label><input type="checkbox" data-opt="offvocal" checked> Off Vocal / No Lead / アカペラ / 卡拉OK → 版本</label>
      <label><input type="checkbox" data-opt="instrumental" checked> Instrumental（单独一项）→ 版本</label>
      <label><input type="checkbox" data-opt="size" checked> TV / Anime / Game Size → 版本</label>
      <label><input type="checkbox" data-opt="chorus" checked> 合唱 / 独唱 / ソロ / デュエット → 版本</label>
      <label><input type="checkbox" data-opt="other" checked> 其它版本（ver./mix/live/acoustic…）→ 版本</label>
      <label><input type="checkbox" data-opt="merge_alias" checked> 括号里是译名 → 当作同一首</label>
      <label><input type="checkbox" data-opt="drop_source" checked> 括号里是来源说明 → 当噪音</label>
      <label><input type="checkbox" data-opt="merge_case" checked> 大小写/标点/全半角差异 → 视为同名</label>
      <label><input type="checkbox" data-opt="merge_artist" checked> 歌手多值/译名 → 视为同一歌手</label>
      <label class="lock"><input type="checkbox" checked disabled> 数字/罗马数字/调性/符号不同 → 永不合并</label>
    </div>
    <div class="dbar">
      <button class="pri" id="dgo" onclick="dupFind()">开始查找</button>
      <span id="dstat" class="tag">未查找</span>
      <span style="flex:1"></span>
      <select id="dtier" onchange="dupRender()">
        <option value="all">全部</option>
        <option value="confirm">只看确认重复</option>
        <option value="version">只看版本</option>
        <option value="suspect">只看疑似</option>
      </select>
      <button class="ghost" onclick="dupSelectAll(true)">全选待移</button>
      <button class="ghost" onclick="dupSelectAll(false)">全不选</button>
      <button class="ghost" id="drestore" onclick="revFold()" disabled>复核区（空）</button>
      <button class="danger" id="dmove" onclick="dupMove()" disabled title="移到卡上 _dupes_review，保留原目录结构，不删除">移动勾选的</button>
    </div>
    <div class="list" id="dlist"><div class="empty">点「开始查找」，按上面的开关决定哪些算重复、哪些算版本</div></div>

    <div id="revbody" style="display:none">
      <div class="dbar revbar">
        <b>复核区</b>
        <span id="rstat" class="tag">空</span>
        <span style="flex:1"></span>
        <button class="ghost" onclick="revLoad()">刷新</button>
        <button class="ghost" onclick="revAll(true)">全选</button>
        <button class="ghost" onclick="revAll(false)">全不选</button>
        <button class="ghost" id="rrestore" onclick="revRestore()" disabled>恢复勾选</button>
        <button class="danger" id="rpurge" onclick="revPurge()" disabled title="直接删除，不进回收站，同时从索引移除">彻底删除勾选</button>
      </div>
      <div class="list revlist" id="rlist"></div>
    </div>
  </div>

  <!-- ================= 页4 清理空文件夹 ================= -->
  <div class="page" id="p4">
    <div class="dopts" id="copts">
      <label><input type="checkbox" data-opt="keep_lyrics" checked onchange="cleanOptsChanged()"> 排除歌词文件夹（只放 .lrc，或目录名带 Lyrics / 歌词）</label>
      <label><input type="checkbox" data-opt="keep_playlists" checked onchange="cleanOptsChanged()"> 排除播放列表文件夹（只放 .m3u，或目录名带 Playlist / 歌单）</label>
    </div>
    <div class="dbar">
      <button class="pri" id="cgo" onclick="cleanFind()">开始查找</button>
      <span id="cstat" class="tag">未查找</span>
      <span style="flex:1"></span>
      <select id="ccls" onchange="cleanRender()">
        <option value="all">全部</option>
        <option value="empty">真空目录</option>
        <option value="media">只剩封面/文档</option>
        <option value="other">含其它文件</option>
      </select>
      <button class="ghost" onclick="cleanPick('safe')">勾选空 + 封面</button>
      <button class="ghost" onclick="cleanPick(false)">全不选</button>
      <button class="ghost" id="ctrash" onclick="trashFold()" disabled>回收区（空）</button>
      <button class="danger" id="cmove" onclick="cleanMove()" disabled title="移到卡上 _empty_trash，可恢复">清理勾选的</button>
    </div>
    <div class="list" id="clist"><div class="empty">点「开始查找」：列出整棵子树里<strong>没有任何音乐文件</strong>的目录<br>只剩封面图、说明文档、网址快捷方式的也算——列表里会写明里面还剩什么<br>歌词文件夹和播放列表文件夹默认不列（上面两个开关可以取消排除）</div></div>

    <div id="trbody" style="display:none">
      <div class="dbar revbar">
        <b>回收区</b>
        <span id="tstat" class="tag">空</span>
        <span style="flex:1"></span>
        <button class="ghost" onclick="trashLoad()">刷新</button>
        <button class="ghost" onclick="trashAll(true)">全选</button>
        <button class="ghost" onclick="trashAll(false)">全不选</button>
        <button class="ghost" id="trestore" onclick="trashRestore()" disabled>恢复勾选</button>
        <button class="danger" id="tpurge" onclick="trashPurge()" disabled title="整棵目录直接删除，不进回收站">彻底删除勾选</button>
      </div>
      <div class="list revlist" id="tlist"></div>
    </div>
  </div>

  <!-- ================= 页5 统计 ================= -->
  <div class="page" id="p5">
    <div class="bar">
      <b>索引统计</b>
      <span id="stSum" class="tag">还没有载入索引</span>
      <span style="flex:1"></span>
      <button class="ghost on" data-st="art" onclick="setStat('art')">歌手 Top 20</button>
      <button class="ghost" data-st="alb" onclick="setStat('alb')">专辑 Top 20</button>
      <button class="ghost" data-st="ext" onclick="setStat('ext')">格式分布</button>
      <button class="ghost" data-st="qual" onclick="setStat('qual')">品质分布</button>
      <button class="ghost" data-st="big" onclick="setStat('big')">最大的文件</button>
      <button class="ghost" data-st="dir" onclick="setStat('dir')">目录 Top 20</button>
    </div>
    <div class="list" id="statBody"><div class="empty">先在页① 选卡根目录并「扫描 / 载入」</div></div>
  </div>

  <!-- ================= 页6 歌词 ================= -->
  <div class="page" id="p6">
    <div class="bar">
      <b>歌词管理</b>
      <span id="lyStat" class="tag">未检测</span>
      <span style="flex:1"></span>
      <span class="dim2">根歌词目录</span>
      <input id="lyDir" type="text" placeholder=".downpic" style="width:104px"
             title="卡根下的歌词汇总目录（山灵 M1s 的在线歌词存在 .downpic）">
      <select id="lyWhere" title="在线搜到歌词后默认保存到哪里">
        <option value="same">存到同目录同名（推荐）</option>
        <option value="lrc">存到同目录 LRC 子目录</option>
        <option value="root">存到根歌词目录</option>
      </select>
      <button class="pri" onclick="lyScan()">检测歌词</button>
      <button class="ghost" id="lyBatchBtn" onclick="lyBatchOpen()"
        title="给所有缺歌词的歌排队搜双源，按歌名/歌手/时长挑最优，预览后批量保存">批量补齐缺词…</button>
    </div>
    <div class="bar">
      <input id="lyQ" type="text" placeholder="搜索：歌名 / 歌手 / 文件夹（空格分词）" oninput="lyRender()" style="flex:1;min-width:140px">
      <select id="lyFilter" onchange="lyRender()">
        <option value="miss">缺歌词</option>
        <option value="have">已有歌词</option>
        <option value="all">全部歌曲</option>
        <option value="orphan">歌词没对上歌曲</option>
      </select>
      <span id="lyHint" class="dim2"></span>
    </div>
    <div class="bar" id="lyOrphanBar" style="display:none">
      <label style="display:flex;align-items:center;gap:5px;font-size:12px;cursor:pointer">
        <input type="checkbox" id="lyOrphanAll" onchange="lyOrphanAllToggle(this.checked)" style="accent-color:#4c8dff"> 全选</label>
      <span id="lyOrphanCnt" class="dim2">已选 0 个</span>
      <span style="flex:1"></span>
      <button class="ghost" id="lyOrphanHide" disabled onclick="lyHideSel()"
              title="改名为 .lrc.bak，不再被当成歌词（文件还在，不会删除）">隐藏（改后缀）</button>
      <button class="pri" id="lyOrphanGo" disabled onclick="lyMatchOpen()"
              title="只配给还没有歌词的歌曲，不抢已有歌词；纯音乐/伴奏跳过">匹配到缺词歌曲…</button>
    </div>
    <div class="list" id="lyList"><div class="empty">先在页① 扫描 / 载入索引，再点「检测歌词」<br>会核对每首歌的：同目录同名 .lrc ｜ 同目录 LRC 子目录 ｜ 卡根歌词目录（默认 .downpic）</div></div>
  </div>
</div>

<div class="mask" id="mask"><div class="mbox">
  <div class="mhead"><b id="maskTitle"></b><span style="flex:1"></span>
    <button class="ghost" onclick="closeMask()">关闭</button></div>
  <div class="mbody" id="maskBody"></div>
</div></div>

<div class="toast" id="toast"></div>

<script>
const $ = s => document.querySelector(s);
let files = [], chosen = new Set(), pl = [], drives = [], m3us = [], mChosen = new Set();
let plCursor = -1;
let plAlts = {};        // rel(失效项) -> 同曲候选，载入 m3u 时由后端给
let plMiss = {};        // rel -> true：载入时确认过文件已不在（索引可能还没更新）
let plAltOpen = -1;     // 正在展开候选的行号
let plSel = new Set();  // 播放列表里勾选的 rel；按 rel 记，排序/拖动都不会错位
let lyData = null;      // 页6 最近一次 lyric scan 的结果
let lyRoot = '';        // 检测时的 root（换了卡就作废重测）

function toast(msg, ms=3200){ const t=$('#toast'); t.textContent=msg; t.classList.add('on');
  clearTimeout(t._h); t._h=setTimeout(()=>t.classList.remove('on'), ms); }
const fmtSize = b => b >= 1073741824 ? (b/1073741824).toFixed(1)+'G' : (b>1048576 ? (b/1048576).toFixed(1)+'M' : (b>1024 ? Math.round(b/1024)+'K' : b+'B'));
window.onerror = (m,s,l,c,e) => toast('脚本错误：'+m+'（行 '+l+'）', 8000);
window.onunhandledrejection = e => toast('请求失败：'+(e.reason && e.reason.message || e.reason), 8000);

async function api(path, body){
  const r = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(body||{})});
  return await r.json();
}

/* ---------- 盘符 ---------- */
const normRoot = p => String(p || '').replace(/[\\/]+$/, '').toLowerCase();
function driveOf(root){
  const r = normRoot(root);
  if (!r) return null;
  return drives.find(x => normRoot(x.root) === r
                      || r.startsWith(normRoot(x.root) + '\\')
                      || r.startsWith(normRoot(x.root) + '/')) || null;
}
function relOf(root, base){
  let r = String(root).replace(/\//g, '\\');
  const b = String(base).replace(/[\\/]+$/, '');
  if (!r.toLowerCase().startsWith(b.toLowerCase())) return '';
  return r.slice(b.length).replace(/^\\+/, '').replace(/\\/g, '/');
}
async function refreshDrives(){
  const j = await api('/api/drives');
  drives = j.drives || [];
  const opts = drives.map(d =>
    `<option value="${d.root}">${d.letter}  ${d.type}${d.label?' · '+d.label:''}${d.total_gb?'  ['+d.free_gb+'/'+d.total_gb+'G]':''}</option>`).join('');
  $('#drv').innerHTML = opts + `<option value="">— 手动输入 —</option>`;
  $('#drv2').innerHTML = opts;

  // 优先按「卷序列号」找回上次那张卡：盘符会变，序列号不会
  const s = loadState();
  let sel = '';
  if (s && s.vol){
    const d = drives.find(x => x.serial === s.vol);
    if (d) sel = d.root + (s.rel || '').replace(/\//g, '\\');
  }
  if (!sel){
    const ved = drives.find(d => d.type.includes('可移动') && d.total_gb > 0)
              || drives.find(d => d.type.includes('可移动')) || drives[0];
    if (ved) sel = ved.root;
  }
  if (sel) setRoot(sel);
  if (s && s.vol){
    const d = drives.find(x => x.serial === s.vol);
    if (d && normRoot(d.root) !== normRoot(s.root || ''))
      toast(`按卷序列号找回上次的卡：${(s.root || '').replace(/\\+$/, '')} → ${d.letter}`);
  }
  syncDrv2();
}
function syncDrv2(){
  const v = $('#drv').value;
  if (v && ![...$('#drv2').options].some(o => o.value === v))
    $('#drv2').innerHTML += `<option value="${v}">${v}</option>`;
  $('#drv2').value = v;
}
function setRoot(v){
  if (!v) return;
  v = String(v).replace(/\//g, '\\');
  const d = driveOf(v);
  if (d && normRoot(v) === normRoot(d.root)) v = d.root;   // 'G:' / 'g:/' 统一成 'G:\'
  if (![...$('#drv').options].some(o => o.value === v)){
    const label = d ? `${d.letter}  ${d.type}${d.label ? ' · ' + d.label : ''}` : v;
    $('#drv').innerHTML += `<option value="${v}">${label}</option>`;
  }
  $('#drv').value = v;
  localStorage.setItem('m3u_root', v);
  cleanScanned = false;
  facetArt = facetAlb = null; popClose(); facetSync();   // 换卡后筛选条件作废
  resetLoaded();                     // 换卡后旧的 m3u 来源失效              // 换卡后旧结果作废，改开关不该触发重扫
  const vv = volRel();
  if (vv.vol) localStorage.setItem('m3u_vol', vv.vol + '|' + vv.rel);
  syncDrv2();
}
$('#drv').addEventListener('change', () => {
  const v = $('#drv').value;
  if (!v) { const t = prompt('输入卡根目录，例如 E:\\'); if (t) setRoot(t); return; }
  setRoot(v);
});

async function pick(target){
  const init = $('#drv').value || '';
  toast('正在打开「选择文件夹」窗口…', 8000);
  const j = await api('/api/pick_folder', {initial: init});
  if (j.path){
    if (target === 'outdir'){
      $('#outmode').value = '__custom'; $('#outdir').value = j.path;
      toggleOutdir(); saveState();
    }
    else setRoot(j.path);
  } else toast('没选到目录（可以直接在下拉框里选盘符）');
}

/* ---------- 页1 ---------- */
let curJob = null, badCache = 0, tagsLoaded = false, lastRefresh = 0;
let loadedM3U = null;   // 从已有 m3u 载入时记下来源，用于「覆盖原文件」

const fmtT = s => s < 60 ? Math.round(s) + 's'
  : Math.floor(s/60) + '分' + String(Math.round(s%60)).padStart(2,'0') + '秒';
const countBad = () => files.filter(f => f.bad).length;

function setBusy(on){
  // 四个维护操作收在「更多」菜单里，是 div 不收 disabled，所以统一用 .off 类挡点击
  ['scanBtn','moreBtn'].forEach(id => { const el = $('#'+id); if (el) el.disabled = on; });
  document.querySelectorAll('#moreMenu .mi').forEach(el => el.classList.toggle('off', on));
  if (on) moreClose();
  const ts = $('#tagstale');
  if (ts) ts.style.pointerEvents = on ? 'none' : '';
  $('#stopBtn').style.display = on ? '' : 'none';
  $('#prog').style.display = on ? '' : 'none';
}

function toggleMore(e){
  e.stopPropagation();
  const m = $('#moreMenu');
  m.classList.toggle('on');
}
function moreClose(){ $('#moreMenu').classList.remove('on'); }
document.addEventListener('click', e => {
  const m = $('#moreMenu');
  if (!m || !m.classList.contains('on')) return;
  if (!e.target.isConnected) return;
  if (m.contains(e.target) || e.target.closest('#moreBtn') || e.target.closest('#more')) return;
  moreClose();
});
// 点菜单里的任何一项后自动收起（onclick 里也会调 moreClose，这里兜底）
$('#moreMenu').addEventListener('click', e => { if (e.target.closest('.mi')) setTimeout(moreClose, 0); });

function updateProg(j){
  let pct, txt;
  if (j.phase === 'enum'){
    pct = 8;
    txt = `枚举文件… 已发现 ${j.found} 个 · 已用 ${fmtT(j.elapsed)}`;
  } else {
    pct = j.total ? Math.round(j.done * 100 / j.total) : 0;
    const eta = j.done > 0 ? Math.max(0, (j.total - j.done) * j.elapsed / j.done) : 0;
    const verb = j.kind === 'repair' ? '补读标签' : (j.kind === 'verify' ? '校验索引' : '读取标签');
    txt = `${verb} ${j.done}/${j.total} · ${pct}% · 已用 ${fmtT(j.elapsed)}`
        + (j.total ? ` · 剩余约 ${fmtT(eta)}` : '')
        + (j.bad ? ` · 读不出 ${j.bad}` : '');
  }
  $('#progfill').style.width = Math.max(4, Math.min(100, pct)) + '%';
  $('#progtxt').textContent = txt + (j.current ? '   ' + j.current : '');
}

async function loadIndex(){
  const root = $('#drv').value;
  if (!root) return;
  const j = await api('/api/scan', {root});
  if (j.error){
    // 记忆里的路径可能已经被删/换盘（比如临时目录），退回盘符根再试一次，不要卡死
    const d = driveOf(root);
    if (j.error.indexOf('目录不存在') === 0 && d && normRoot(d.root) !== normRoot(root)){
      setRoot(d.root);
      return loadIndex();
    }
    return toast(j.error);
  }
  if (!j.cached || !j.count){ if (!curJob) startJob(''); return; }
  files = j.files;
  lyData = null;                     // 索引变了，歌词检测结果也作废
  buildFacets();                     // 歌手 / 专辑列表跟着索引重建
  badCache = j.bad || countBad();
  const alive = new Set(files.map(f => f.rel));
  chosen = new Set([...chosen].filter(r => alive.has(r)));
  // 从 m3u 载入的列表可能含已删文件，保留给用户看（列表里标「缺」），不要静默吞掉
  if (!loadedM3U) pl = pl.filter(r => alive.has(r));
  $('#stat').textContent = `${j.count} 首 · ${j.timed} 有时长 · ${j.tagged} 有曲名`
    + (badCache ? ` · ${badCache} 损坏` : '') + ` · 缓存 ${hm(j.ts)}`;
  // 缓存是旧版解析器写的 → 挂个提示，让用户决定什么时候重读（不强制）
  const stale = j.tagver !== undefined && j.tagver < j.tagver_now;
  const st = $('#tagstale');
  if (st){
    st.style.display = stale ? '' : 'none';
    st.style.color = '#ffd479';
    st.style.borderColor = '#5a4a22';
    st.textContent = '标签待更新';
  }
  renderFiles(); renderPl();
}

async function startJob(sub){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  const j = await api('/api/scan_start', {root, sub: sub || '', workers: +($('#workers').value || 8)});
  if (j.error) return toast(j.error);
  curJob = j.job; tagsLoaded = false; lastRefresh = 0; setBusy(true); pollJob();
}

async function pollJob(){
  if (!curJob) return;
  const j = await api('/api/scan_status', {id: curJob});
  if (j.error){ setBusy(false); curJob = null; return toast(j.error); }
  updateProg(j);
  // 枚举一完成就先出列表，标签边读边补
  if (j.phase === 'tags' && j.total > 0 && j.kind !== 'repair'){
    if (!tagsLoaded){ tagsLoaded = true; await loadIndex(); }
    else if (Date.now() - lastRefresh > 6000){ lastRefresh = Date.now(); await loadIndex(); }
  }
  if (j.phase === 'done' || j.phase === 'cancelled' || j.phase === 'error'){
    const id = curJob; curJob = null; setBusy(false);
    await loadIndex();
    if (j.phase === 'done'){
      tooltipDone(j);
    } else if (j.phase === 'cancelled'){
      toast('已停止（本次结果未写入索引）');
    } else toast('扫描出错：' + (j.error || '未知'));
    return;
  }
  setTimeout(pollJob, 450);
}

function tooltipDone(j){
  if (j.kind === 'repair')
    return toast(j.total ? `补全标签完成：补回 ${j.added} 首 · 用时 ${j.elapsed}s`
                         : '没有需要补全的标签（曲名/歌手/专辑都齐）', 6000);
  if (j.kind === 'retag')
    return toast(`标签已重读：${j.total} 首里有 ${j.added} 首发生变化 · 用时 ${j.elapsed}s`, 6500);
  if (j.kind === 'verify')
    return toast(j.removed ? `索引校验完成：剔除 ${j.removed} 条已不存在的记录 · 剩下 ${j.count} 首 · 用时 ${j.elapsed}s`
                           : `索引校验完成：${j.count} 首全部都在 · 用时 ${j.elapsed}s`, 6500);
  toast(`索引完成：${j.count} 首 · 用时 ${j.elapsed}s` + (j.bad ? ` · ${j.bad} 个文件读取失败` : ''), 6500);
}

async function verifyIndex(){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  const j = await api('/api/verify_index', {root, workers: +($('#workers').value || 8)});
  if (j.error) return toast(j.error);
  curJob = j.job; tagsLoaded = true; lastRefresh = 0; setBusy(true); pollJob();
}

async function repairTags(){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  const j = await api('/api/repair_tags', {root, workers: +($('#workers').value || 8)});
  if (j.error) return toast(j.error);
  curJob = j.job; tagsLoaded = false; lastRefresh = 0; setBusy(true); pollJob();
}

// 标签解析器更新后，把索引里所有条目的标签重读一遍（不重新遍历目录）
async function retagAll(){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  if (!files.length) return toast('先载入索引');
  if (!confirm('重读全部 ' + files.length + ' 首的标签？\n\n'
    + '只重新打开每个文件读标签头，不改动音频文件本身，也不重新遍历目录，'
    + '所以比「重建全部」快。读完索引里的曲名/歌手/时长会以当前解析逻辑为准。')) return;
  const j = await api('/api/retag', {root, workers: +($('#workers').value || 8)});
  if (j.error) return toast(j.error);
  curJob = j.job; tagsLoaded = true; lastRefresh = 0; setBusy(true); pollJob();
}

async function stopJob(){
  if (!curJob) return;
  await api('/api/scan_cancel', {id: curJob});
  toast('正在停止…', 1500);
}

async function incScan(){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  const j = await api('/api/pick_folder', {initial: root});
  if (!j.path) return;
  const norm = p => p.replace(/\//g, '\\').replace(/\\+$/, '');
  const R = norm(root), P = norm(j.path);
  if (P.toLowerCase() !== R.toLowerCase() && !P.toLowerCase().startsWith(R.toLowerCase() + '\\'))
    return toast('选的文件夹不在当前卡根目录里');
  const rel = P.slice(R.length).replace(/^\\+/, '').replace(/\\/g, '/');
  if (!rel) return startJob('');
  toast('只扫描：' + rel, 4000);
  startJob(rel);
}

const hm = ts => { const d = new Date(ts*1000);
  return `${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')} ${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`; };
const mmss = s => `${Math.floor(s/60)}:${String(Math.round(s%60)).padStart(2,'0')}`;

// ==== 按列表选歌手 / 专辑（外文名字打不出来时用）====
const NOKEY = '\u0000';                       // 「无歌手 / 无专辑」这一档的内部键
let facetArt = null, facetAlb = null;         // 当前筛选条件，null = 不限
let popMode = 'art', popItems = [];           // popItems 是当前弹层里渲染的条目（供下标点击）
let popLetter = null;                          // 字母条选中的组，null = 不按首字母筛
let fArt = [], fAlbAll = [], fAlbByArt = new Map();

// ==== 首字母分组（汉字按拼音、假名按罗马音）====
// 汉字不内置拼音表：拿每个字母的「代表字」当锚点，用中文排序器二分——ICU 的 zh 排序本身就按
// 拼音，所以「字排在哪两个锚点之间」就等于它的拼音首字母。锚点不是随手挑的：是在 20892 个
// 基本区汉字上按「本组被误判到上一组的字数最少」逐个搜出来的最优下界字（同音字在 ICU 里仍有
// 先后，锚点必须取组内排序最靠前的那个，否则「西」「希」会掉进 W）。实测全量错判 0.56%，
// 而曲库里 548 个汉字开头的歌手/专辑名 0 错分。
const C_ZH = new Intl.Collator('zh');
const PY_ANCHORS = ['阿','八','擦','搭','讹','发','嘎','哈','讥','咖','垃','妈','拿','哦','趴','七','然','撒','他','挖','夕','丫','匝'];
const PY_LETTERS = 'abcdefghjklmnopqrstwxyz';          // 拼音没有 i / u / v 开头
const ALPHA_ROWS = ('ABCDEFGHIJKLMNOPQRSTUVWXYZ#').split('');

// 假名只有几十个，直接给表比用排序器可靠：排序器把 が 和 か 当成同一个音，分不出浊音；
// 而按罗马音 が 该进 G、ざ 进 Z。废除假名 ゐ/ゑ 归 W（ヰ世界情緒 → W）。
const KANA_ROW = {
  'あ':'a','い':'i','う':'u','え':'e','お':'o',
  'か':'k','き':'k','く':'k','け':'k','こ':'k',
  'が':'g','ぎ':'g','ぐ':'g','げ':'g','ご':'g',
  'さ':'s','し':'s','す':'s','せ':'s','そ':'s',
  'ざ':'z','じ':'z','ず':'z','ぜ':'z','ぞ':'z',
  'た':'t','ち':'t','つ':'t','て':'t','と':'t',
  'だ':'d','ぢ':'d','づ':'d','で':'d','ど':'d',
  'な':'n','に':'n','ぬ':'n','ね':'n','の':'n',
  'は':'h','ひ':'h','ふ':'h','へ':'h','ほ':'h',
  'ば':'b','び':'b','ぶ':'b','べ':'b','ぼ':'b',
  'ぱ':'p','ぴ':'p','ぷ':'p','ぺ':'p','ぽ':'p',
  'ま':'m','み':'m','む':'m','め':'m','も':'m',
  'や':'y','ゆ':'y','よ':'y',
  'ら':'r','り':'r','る':'r','れ':'r','ろ':'r',
  'わ':'w','ゐ':'w','ゑ':'w','を':'w','ん':'n','ゔ':'v',
  'ぁ':'a','ぃ':'i','ぅ':'u','ぇ':'e','ぉ':'o','ゃ':'y','ゅ':'y','ょ':'y','っ':'t','ゎ':'w'
};

// 返回「最后一个 <= c 的锚点」下标；-1 表示比所有锚点都小
function anchorIdx(c, anchors){
  let lo = 0, hi = anchors.length;
  while (lo < hi){ const m = (lo + hi) >> 1; if (C_ZH.compare(anchors[m], c) <= 0) lo = m + 1; else hi = m; }
  return lo - 1;
}

function groupOf(name){
  // 跳过名字开头的引号 / 括号，否则「[测试]xx」会全掉进 # 组
  const c = String(name || '').replace(/^[\s"'“”‘’(\[【]+/, '')[0];
  if (!c) return '#';
  if (/[A-Za-z]/.test(c)) return c.toUpperCase();
  const cp = c.codePointAt(0);
  if ((cp >= 0x3041 && cp <= 0x3096) || (cp >= 0x30a1 && cp <= 0x30fa)){
    const base = cp >= 0x30a1 ? String.fromCharCode(cp - 0x60) : c;   // 片假名折回平假名
    const r = KANA_ROW[base];
    return r ? r.toUpperCase() : '#';
  }
  if ((cp >= 0x3400 && cp <= 0x9fff) || (cp >= 0xf900 && cp <= 0xfaff) || (cp >= 0x20000 && cp <= 0x2ffff)){
    const i = anchorIdx(c, PY_ANCHORS);
    // 拼音不存在比 a 更靠前的，所以 i<0 只能是「啊」这类排在锚点「阿」之前的同组字
    return (i < 0 ? PY_LETTERS[0] : PY_LETTERS[Math.min(i, PY_LETTERS.length - 1)]).toUpperCase();
  }
  return '#';
}

const gRank = g => g === '#' ? 91 : g.charCodeAt(0);   // '#' 组排最后（'Z' 是 90）

// 歌手串切成可选的「人」。规则来自本卡 880 个歌手串的实际分布：
//   拆：; ； 、 , ， / ／ & ＆ × 与 feat./ft./featuring
//   不拆：+ （ak+q 是名字）、with （MAN WITH A MISSION）、・ （リチャード・クレイダーマン）
// 括号分两种：「（）」是修饰，里面的 CV 要当合作者提取出来；「[]【】」是列表，继续展开。
// 所以愛城華恋(CV：小山百代) 会同时得到「愛城華恋」和「小山百代」两个可搜的项。
const FEAT_RE = /(?<![a-z])(?:feat(?:uring)?|ft)\.?(?![a-z])/gi;
const CV_RE = /^\s*(?:cv|ｃｖ|声優|声优|配音)\s*[:：.．,，\s]\s*(.+?)\s*$/i;
const SEP_TOP = /[、,，\/／&＆×;；]+/;
const SEP_LIST = /[、,，・\/／&＆×;；]+/;      // 方括号内「・」才算分隔（角色列表）
const BR_PAIR = {'(': ')', '（': '）', '[': ']', '【': '】'};

// 把括号内容抽出来，主体返回（括号位置留空格，避免两个名字粘成一个）
function takeBrackets(s, mods, lists){
  let main = '', i = 0;
  while (i < s.length){
    const c = s[i], close = BR_PAIR[c];
    if (close){
      let depth = 1, j = i + 1;
      while (j < s.length){
        if (s[j] === c) depth++;
        else if (s[j] === close && --depth === 0) break;
        j++;
      }
      const inner = s.slice(i + 1, j);
      if (close === ']' || close === '】') lists.push(inner); else mods.push(inner);
      main += '/';                       // 留分隔符而不是空格：防止 SawanoHiroyuki :mizuki 粘成一坨
      i = j + 1;
    } else { main += c; i++; }
  }
  return main;
}

const splitBy = (str, re) => str.split(re).map(x => x.trim()).filter(Boolean);

function artTokens(s){
  const res = [], seen = new Set();
  const add = v => {
    // 首尾的冒号要清掉（SawanoHiroyuki[nZk]:mizuki 拆出 :mizuki），但名字中间的不能动
    // —— BE:FIRST / BE:First 是团名，冒号是名字的一部分
    v = String(v || '').replace(/^[\s\-–—~〜'":：]+|[\s\-–—~〜'":：]+$/g, '');
    if (v && !seen.has(v)){ seen.add(v); res.push(v); }
  };
  const walk = (str, inList) => {
    str = str.replace(FEAT_RE, '/');
    const mods = [], lists = [];
    const main = takeBrackets(str, mods, lists);
    splitBy(main, inList ? SEP_LIST : SEP_TOP).forEach(add);
    mods.forEach(m => {
      const cv = m.match(CV_RE);
      if (cv) splitBy(cv[1], SEP_LIST).forEach(add);
    });
    lists.forEach(l => walk(l, true));
  };
  walk(String(s || ''), false);
  return res;
}

function buildFacets(){
  const am = new Map(), al = new Map(), byArt = new Map();
  let noArt = 0, noAlb = 0;
  for (const f of files){
    const t = f.tag || {};
    const toks = artTokens(t.artist);
    if (!toks.length) noArt++;
    toks.forEach(a => am.set(a, (am.get(a) || 0) + 1));
    const alb = (t.album || '').trim();
    if (alb){
      const e = al.get(alb) || {count: 0, arts: new Set()};
      e.count++;
      toks.forEach(a => e.arts.add(a));
      al.set(alb, e);
      // 无歌手的歌也要能按「无歌手标签」这一档列专辑
      const owners = toks.length ? toks : [NOKEY];
      owners.forEach(a => {
        const m = byArt.get(a) || new Map();
        m.set(alb, (m.get(alb) || 0) + 1);
        byArt.set(a, m);
      });
    } else noAlb++;
  }
  fArt = [...am.entries()].map(([n, c]) => ({key: n, name: n, count: c, g: groupOf(n)}));
  if (noArt) fArt.push({key: NOKEY, name: '（没有歌手标签）', count: noArt, g: '#'});
  fAlbAll = [...al.entries()].map(([n, e]) => ({
    key: n, name: n, count: e.count, g: groupOf(n), sub: [...e.arts].slice(0, 2).join(' / ')
  }));
  if (noAlb) fAlbAll.push({key: NOKEY, name: '（没有专辑标签）', count: noAlb, g: '#'});
  fAlbByArt = byArt;
  // 重扫 / 换卡后原来选的那项可能没了
  if (facetArt && !fArt.some(x => x.key === facetArt)) facetArt = null;
  if (facetAlb && !fAlbAll.some(x => x.key === facetAlb)) facetAlb = null;
  facetSync();
}

const escA = s => esc(s).replace(/"/g, '&quot;').replace(/'/g, '&#39;');

function facetSync(){
  const chip = (k, v, w) => `<span class="fchip">${k}：<b title="${escA(v)}">${esc(v)}</b>` +
    `<i onclick="facetClear('${w}')" title="去掉这个条件">×</i></span>`;
  const out = [];
  if (facetArt) out.push(chip('歌手', facetArt === NOKEY ? '（没有歌手标签）' : facetArt, 'art'));
  if (facetAlb) out.push(chip('专辑', facetAlb === NOKEY ? '（没有专辑标签）' : facetAlb, 'alb'));
  $('#fchips').innerHTML = out.join('');
  $('#fartBtn').classList.toggle('on', !!facetArt);
  $('#falbBtn').classList.toggle('on', !!facetAlb);
  $('#fclear').style.display = (facetArt || facetAlb) ? '' : 'none';
}

function facetMatch(f){
  if (!facetArt && !facetAlb) return true;
  const t = f.tag || {};
  if (facetArt){
    const toks = artTokens(t.artist);
    if (facetArt === NOKEY){ if (toks.length) return false; }
    else if (!toks.includes(facetArt)) return false;
  }
  if (facetAlb){
    const alb = (t.album || '').trim();
    if (facetAlb === NOKEY){ if (alb) return false; }
    else if (alb !== facetAlb) return false;
  }
  return true;
}

function facetOpen(mode){
  const pop = $('#pop');
  if (popMode === mode && pop.classList.contains('on')) return popClose();
  popMode = mode;
  const col = document.querySelector('.col.left').getBoundingClientRect();
  const btn = (mode === 'art' ? $('#fartBtn') : $('#falbBtn')).getBoundingClientRect();
  pop.style.left = Math.max(6, Math.min(btn.left - col.left, col.width - 416)) + 'px';
  pop.style.top = Math.round(btn.bottom - col.top + 4) + 'px';
  pop.classList.add('on');
  $('#popq').value = '';
  popLetter = null;                        // 每次打开都从「全部」开始
  $('#popq').placeholder = (mode === 'art' ? '在歌手列表里找…' : '在专辑列表里找…');
  popRender();
  setTimeout(() => $('#popq').focus(), 30);
}

function popClose(){ $('#pop').classList.remove('on'); }

function renderAlpha(arr){
  const has = new Map();
  for (const x of arr){ const g = x.g || '#'; has.set(g, (has.get(g) || 0) + 1); }
  $('#popalpha').innerHTML = ALPHA_ROWS.map(g => {
    const n = has.get(g) || 0;
    return `<b class="${n ? 'on' : ''}${popLetter === g ? ' sel' : ''}"` +
      (n ? ` onclick="popPickLetter('${g}')"` : '') +
      ` title="${g}：${n ? n + ' 项' : '无'}">${g}</b>`;
  }).join('');
}

function popPickLetter(g){
  popLetter = popLetter === g ? null : g;
  popRender();
}

function popRender(){
  const q = ($('#popq').value || '').trim().toLowerCase();
  let arr;
  if (popMode === 'art') arr = fArt.slice();
  else if (facetArt){
    const m = fAlbByArt.get(facetArt) || new Map();
    arr = [...m.entries()].map(([n, c]) => ({key: n, name: n, count: c, g: groupOf(n)}));
  } else arr = fAlbAll.slice();
  if (q) arr = arr.filter(x => x.name.toLowerCase().includes(q));
  renderAlpha(arr);                        // 字母条反映「搜索之后」还剩哪些组
  if (popLetter && !arr.some(x => (x.g || '#') === popLetter)){ popLetter = null; renderAlpha(arr); }
  if (popLetter) arr = arr.filter(x => (x.g || '#') === popLetter);
  const byCount = $('#popsort').value === 'count';
  arr.sort(byCount
    ? (a, b) => b.count - a.count || a.name.localeCompare(b.name, 'zh')
    : (a, b) => (a.key === NOKEY) - (b.key === NOKEY) ||
                gRank(a.g || '#') - gRank(b.g || '#') || a.name.localeCompare(b.name, 'zh'));
  // 兜底截断：只在大规模曲库时才生效，且必须在列表末尾明说。
  // 曾经的 800 是静默截断——按名称排序时 ヰ 这种已废止假名会被 ICU 排到最末
  // （实测 885 个歌手里排第 881），于是整项从列表里"消失"，很容易被当成丢数据。
  const cap = 3000;
  popItems = arr.length > cap ? arr.slice(0, cap) : arr;
  const cur = popMode === 'art' ? facetArt : facetAlb;
  const tip = popMode === 'alb' && facetArt
    ? `<div class="popnone" style="padding:6px 10px;text-align:left">只列「${esc(facetArt === NOKEY ? '没有歌手标签' : facetArt)}」名下的专辑` +
      `<i class="fchip" style="margin-left:6px"><i onclick="facetClear('art')">去掉歌手条件</i></i></div>` : '';
  $('#poplist').innerHTML = tip + (popItems.length ? popItems.map((x, i) => `
    <div class="poprow ${x.key === cur ? 'on' : ''}" onclick="facetPick(${i})">
      <span class="n">${esc(x.name)}</span>
      ${x.sub ? `<span class="s">${esc(x.sub)}</span>` : ''}
      <span class="c">${x.count}</span>
    </div>`).join('')
    : '<div class="popnone">没匹配的项</div>')
    + (arr.length > popItems.length
      ? `<div class="popnone" style="text-align:left;padding:8px 10px">仅显示前 ${cap} 项，输入关键字缩小范围</div>` : '');
}

function facetPick(i){
  const x = popItems[i];
  if (!x) return;
  if (popMode === 'art'){
    facetArt = facetArt === x.key ? null : x.key;
    // 换了歌手，原来选的专辑若不属于他就取消
    if (facetAlb && facetAlb !== NOKEY && !(fAlbByArt.get(facetArt) || new Map()).has(facetAlb)) facetAlb = null;
  } else {
    facetAlb = facetAlb === x.key ? null : x.key;
  }
  popClose();
  facetSync();
  renderFiles();
  saveState();
}

function facetClear(which){
  if (which === 'art') facetArt = null;
  if (which === 'alb') facetAlb = null;
  facetSync();
  if ($('#pop').classList.contains('on')) popRender();
  renderFiles();
  saveState();
}

function facetReset(){
  facetArt = facetAlb = null;
  popClose();
  facetSync();
  renderFiles();
  saveState();
}

document.addEventListener('click', e => {
  const pop = $('#pop');
  if (!pop || !pop.classList.contains('on')) return;
  if (!e.target.isConnected) return;      // 点在弹层里，但它已被重绘（元素脱离 DOM），别当成点外面
  if (pop.contains(e.target) || e.target.closest('#fartBtn,#falbBtn')) return;
  popClose();
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') popClose(); });

function filtered(){
  const qs = $('#q').value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const onlyBad = $('#onlybad').checked;
  const fq = ($('#fqual') || {}).value || '';
  let base = (facetArt || facetAlb) ? files.filter(facetMatch) : files;
  if (onlyBad) base = base.filter(f => f.bad);
  if (fq) base = base.filter(f => qualHit(f, fq));
  if (!qs.length) return base;
  return base.filter(f => { const t = f.tag || {};
    const s = (f.name+' '+f.dir+' '+(t.title||'')+' '+(t.artist||'')+' '+(t.album||'')).toLowerCase();
    return qs.every(q => s.includes(q)); });
}

/* ---------- 音质档位：只看容器和头部写的采样率/位深 ---------- */
// 注意：这里判的是「档位」，不是「真假」。128k 转出来的 FLAC 一样是 24/96，
// 数据层看不出来；要判真假只能画频谱。所以别拿这个结果当「真无损」用。
const LOSSY_EXTS = ['.mp3', '.aac', '.ogg', '.opus', '.wma', '.mp2', '.ac3', '.dts'];
const LOSSLESS_EXTS = ['.flac', '.ape', '.wav', '.aif', '.aiff', '.wv', '.tak', '.alac', '.m4b'];
// 索引里 ext 存的是不带点的（flac），测试假数据里带点，两种都认
const extOf = f => { const e = String(f.ext || '').toLowerCase(); return e && e[0] !== '.' ? '.' + e : e; };
function qualOf(f){
  const t = f.tag || {}, ext = extOf(f);
  if (ext === '.dsf' || ext === '.dff' || t.codec === 'dsd') return 'dsd';
  let ll;
  if (['.m4a', '.mp4', '.m4b'].includes(ext)) ll = t.codec === 'alac' ? true : (t.codec === 'aac' ? false : null);
  else if (LOSSY_EXTS.includes(ext)) ll = false;
  else if (LOSSLESS_EXTS.includes(ext)) ll = true;
  else ll = null;
  if (ll === null) return '';                       // 老索引里没有 codec，重读标签后就知道了
  // 无损容器但一个规格字段都没有：要么索引还是重读标签之前的（v1.6.8 才把 sr/bd 写进索引），
  // 要么文件 0 字节/读不到。这种情况不给「无损」这个结论——否则整库看着全是无损。
  if (ll && !t.sr && !t.bd) return '';
  if (ll && ((t.sr || 0) > 48000 || (t.bd || 0) > 16)) return 'hi';
  return ll ? 'll' : 'ly';
}
const QUAL_LABEL = {dsd: 'DSD', hi: 'Hi-Res', ll: '无损', ly: '有损'};
function qualHit(f, mode){
  const q = qualOf(f);
  if (mode === 'hires') return q === 'hi' || q === 'dsd';
  if (mode === 'dsd') return q === 'dsd';
  return q === mode;
}
function kbpsOf(f){
  const d = (f.tag || {}).dur || 0;
  return d > 0 && f.size ? Math.round(f.size * 8 / d / 1000) : 0;
}
function fmtSr(sr){
  if (sr >= 1000000) return (sr / 1000000).toFixed(1).replace(/\.0$/, '') + 'MHz';
  return (sr / 1000).toFixed(sr % 1000 ? 1 : 0) + 'kHz';
}
function qBadge(f){
  const q = qualOf(f);
  if (!q) return '';
  const t = f.tag || {}, bits = [];
  if (t.bd) bits.push(t.bd + 'bit');
  if (t.sr) bits.push(fmtSr(t.sr));
  const kb = kbpsOf(f);
  if (kb) bits.push('平均 ' + kb + ' kbps');
  const tip = (bits.join(' / ') || '按扩展名判定') + '　只标档位，不代表真假无损（判真假要看频谱）';
  return `<span class="q q-${q}" title="${esc(tip)}">${QUAL_LABEL[q]}</span>`;
}

function renderFiles(){
  const arr = filtered(), box = $('#files');
  const noTag = files.filter(f => !f.tag).length;
  $('#fcnt').textContent = `${arr.length} 个文件` + (chosen.size?` · 已选 ${chosen.size}`:'')
    + (noTag ? ` · ${noTag} 首无标签` : '');
  if (!arr.length){ box.innerHTML = '<div class="empty">没有匹配的文件</div>'; return; }
  const cap = 700, show = arr.slice(0, cap);
  box.innerHTML = show.map(f => {
    const t = f.tag || {}, main = t.title || f.name.replace(/\.[^.]+$/, '');
    const sub = [t.artist, t.album].filter(Boolean).join(' · ') || (f.dir || '—');
    const right = f.empty ? '0 字节' : (f.bad ? '读不出' : (t.dur ? mmss(t.dur) : fmtSize(f.size)));
    return `
    <div class="row ${chosen.has(f.rel)?'sel':''}" data-rel="${esc(f.rel)}" title="${esc(f.rel)}" ondblclick="addOne(this.dataset.rel)">
      <input type="checkbox" ${chosen.has(f.rel)?'checked':''} onclick="event.stopPropagation();toggle(this.dataset.rel,this.checked)" data-rel="${esc(f.rel)}">
      <span class="nm">${esc(main)}${f.bad?`<span class="badmark">${f.empty?'空文件':'损坏'}</span>`:''}</span>
      <span class="sb">${esc(sub)}</span>
      ${f.empty ? '' : qBadge(f)}
      ${f.empty ? '' : `<span class="play" data-rel="${esc(f.rel)}" title="用系统默认播放器打开"
        onclick="event.stopPropagation();playIt(this.dataset.rel)">▶</span>`}
      <span class="sz" ${f.bad?'style="color:#ff6b6b"':''}>${right}</span>
    </div>`; }).join('')
    + (arr.length>cap ? `<div class="empty">仅显示前 ${cap} 条，输入关键字继续缩小范围</div>` : '');
}
const esc = s => String(s).replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));

function toggle(rel, on){ on ? chosen.add(rel) : chosen.delete(rel); renderFiles(); saveState(); }
function checkAll(on){ filtered().forEach(f => on ? chosen.add(f.rel) : chosen.delete(f.rel)); renderFiles(); saveState(); }
function sortFiles(k){
  const cmp = k==='size' ? (a,b)=>b.size-a.size
    : k==='dir' ? (a,b)=> (a.dir+a.name).localeCompare(b.dir+b.name,'zh')
    : (a,b)=> a.name.localeCompare(b.name,'zh');
  files.sort(cmp); renderFiles();
}
function addOne(rel){
  if (pl.includes(rel)) return toast('已在列表里');
  pl.push(rel); renderPl();
}
async function playIt(rel){
  const j = await api('/api/play', {root: $('#drv').value, rel});
  if (j.error) toast('打不开：' + j.error, 4000);
}

/* ---------- 页5 统计（全部在前端算，不再读盘） ---------- */
let statMode = 'art';
const STAT_TOP = 20;

function setStat(m){
  statMode = m;
  document.querySelectorAll('[data-st]').forEach(b => b.classList.toggle('on', b.dataset.st === m));
  renderStat();
}

function statRow(rk, name, val, pct, ex){
  return `<div class="srow">
    <span class="rk">${rk}</span>
    <span class="nm" title="${esc(name)}">${esc(name)}</span>
    <span class="sbar"><i style="width:${Math.max(1, Math.round(pct * 100))}%"></i></span>
    <span class="vl">${esc(val)}</span>
    ${ex ? `<span class="ex" title="${esc(ex)}">${esc(ex)}</span>` : ''}
  </div>`;
}

// 按「拆分后的歌手 / 专辑 / 格式 / 目录」聚合，返回 [{name, n, size}]
function statAgg(kind){
  const m = new Map();
  let noKey = 0;
  const bump = (k, f) => {
    const e = m.get(k) || {n: 0, size: 0};
    e.n++; e.size += f.size || 0;
    m.set(k, e);
  };
  for (const f of files){
    const t = f.tag || {};
    if (kind === 'art'){
      const toks = artTokens(t.artist);       // 和歌手列表同一套拆分，合作串才不会被算成一个人
      if (!toks.length){ noKey++; continue; }
      toks.forEach(a => bump(a, f));
    } else if (kind === 'alb'){
      const alb = (t.album || '').trim();
      if (!alb){ noKey++; continue; }
      bump(alb, f);
    } else if (kind === 'ext'){
      bump((f.ext || '?').toLowerCase(), f);
    } else if (kind === 'qual'){
      const q = qualOf(f);
      if (!q){ noKey++; continue; }
      bump(QUAL_LABEL[q], f);
    } else {
      bump(f.dir || '（卡根目录）', f);
    }
  }
  if (noKey) m.set(kind === 'alb' ? '（没有专辑标签）' : (kind === 'qual' ? '（没有可判定档位）' : '（没有歌手标签）'), {n: noKey, size: 0});
  const list = [...m.entries()].map(([name, e]) => ({name, n: e.n, size: e.size}))
    .sort((a, b) => b.n - a.n);
  // 「没有标签」不是一位歌手/一张专辑，统计榜里不参与排名，单独提一句就够了
  const raw = list.filter(x => !x.name.startsWith('（没有'));
  return {list: raw, noKey};
}

function renderStat(){
  const box = $('#statBody'), sum = $('#stSum');
  if (!files.length){
    sum.textContent = '还没有载入索引';
    box.innerHTML = '<div class="empty">先在页① 选卡根目录并「扫描 / 载入」</div>';
    return;
  }
  const size = files.reduce((s, f) => s + (f.size || 0), 0);
  const dur = files.reduce((s, f) => s + ((f.tag || {}).dur || 0), 0);
  sum.textContent = `${files.length} 首 · ${fmtSize(size)}` + (dur ? ` · ${Math.round(dur / 3600)} 小时` : '');
  let rows = [], note = '';

  if (statMode === 'big'){
    const list = files.slice().sort((a, b) => (b.size || 0) - (a.size || 0)).slice(0, STAT_TOP);
    const max = list.length ? (list[0].size || 1) : 1;
    rows = list.map((f, i) => {
      const t = f.tag || {};
      return statRow(i + 1, t.title || f.name, fmtSize(f.size), (f.size || 0) / max,
        [t.artist, t.dur ? mmss(t.dur) : ''].filter(Boolean).join(' · ') || f.dir);
    });
    note = '按单个文件大小排，前 ' + STAT_TOP + ' 个';
  } else {
    const {list, noKey} = statAgg(statMode);
    const max = list.length ? list[0].n : 1;
    const szCol = statMode === 'ext' || statMode === 'qual';
    rows = list.slice(0, STAT_TOP).map((x, i) =>
      statRow(i + 1,
        statMode === 'ext' ? x.name.toUpperCase() : x.name,
        x.n + ' 首', x.n / max,
        szCol ? fmtSize(x.size) : `${Math.round(x.n / files.length * 1000) / 10}%`));
    const unit = {art: '位歌手', alb: '张专辑', ext: '种格式', qual: '个品质档位', dir: '个文件夹'}[statMode];
    const noKeyWhat = {alb: '专辑', qual: '可判定的品质档位'}[statMode] || '歌手';
    note = `共 ${list.length} ${unit}，这里列前 ${Math.min(STAT_TOP, list.length)} 项；`
      + (szCol ? '右侧是这一档占用的空间' : '右侧是她/它占全库曲目数的比例')
      + (noKey ? `。另有 ${noKey} 首没有${noKeyWhat}，未计入排名` : '')
      + (statMode === 'qual' ? '。档位只看容器与头部写的采样率/位深，不代表真假无损（判真假要看频谱）；判不出的多半是 0 字节/读不到的文件，或者索引还没重读标签' : '');
  }
  box.innerHTML = rows.join('') + `<div class="hint" style="padding:10px 12px">${note}</div>`;
}
function addChecked(){
  const arr = [...chosen];
  if (!arr.length) return toast('先勾选歌曲');
  let n = 0;
  arr.forEach(rel => { if (!pl.includes(rel)) { pl.push(rel); n++; } });
  renderPl(); toast(`加入 ${n} 首` + (n<arr.length?`（${arr.length-n} 首重复已跳过）`:''));
}
/* ---------- 播放列表：搜索、勾选、批量播放 ---------- */
function plQuery(){ return ($('#plq').value || '').trim().toLowerCase().split(/\s+/).filter(Boolean); }
function plMatch(rel, qs, byRel){
  if (!qs.length) return true;
  const t = ((byRel[rel] || {}).tag) || {};
  const s = (rel + ' ' + (t.title || '') + ' ' + (t.artist || '') + ' ' + (t.album || '')).toLowerCase();
  return qs.every(q => s.includes(q));
}

function renderPl(){
  const box = $('#pl');
  const byRel = {}; files.forEach(f => byRel[f.rel] = f);
  $('#pcnt').textContent = `${pl.length} 首`;
  const fixable = pl.filter(r => (plAlts[r] || []).length).length;
  const fb = $('#fixAll');
  fb.style.display = fixable ? '' : 'none';
  fb.textContent = `替换失效 (${fixable})`;
  // 换过版本、清空过的条目要从勾选里剔掉，否则「移除」会移走看不见的东西
  const alive = new Set(pl);
  [...plSel].forEach(r => { if (!alive.has(r)) plSel.delete(r); });
  const selN = plSel.size;
  // 按钮常驻、按勾选数禁用：显示/隐藏会让工具条换行，列表内容跟着上下跳
  const pb = $('#plPlaySel'), rb = $('#plRmSel');
  pb.disabled = !selN; pb.textContent = `▶ 选中 (${selN})`;
  rb.disabled = !selN; rb.textContent = `移除 (${selN})`;
  const pa = $('#playAll');
  pa.disabled = !pl.length; pa.textContent = `▶ 全部`;
  updPlCap(byRel);

  const qs = plQuery();
  const vis = [];
  pl.forEach((rel, i) => { if (plMatch(rel, qs, byRel)) vis.push(i); });
  const cnt = $('#plcnt');
  cnt.style.display = qs.length ? '' : 'none';
  if (qs.length) cnt.textContent = `${vis.length}/${pl.length} 匹配`;

  if (!pl.length){
    box.innerHTML = '<div class="empty">左边勾歌 → 「加入列表」<br>列表内可拖动排序</div>';
    saveState(); return;
  }
  if (!vis.length){
    box.innerHTML = `<div class="empty">列表里没有匹配「${esc(qs.join(' '))}」的条目</div>`;
    saveState(); return;
  }
  // 搜索状态下关掉拖动：拖到一条被隐藏的行前后会让顺序变得没法预期
  const canDrag = !qs.length;
  box.innerHTML = vis.map(i => {
    const rel = pl[i], f = byRel[rel], t = (f && f.tag) || {};
    const name = t.title || rel.split('/').pop();
    const sub = [t.artist].filter(Boolean).join('');
    const miss = !f || plMiss[rel] === true;   // 索引里没有，或载入时确认文件已不在
    const alts = plAlts[rel] || [];
    const row = `<div class="plrow${miss ? ' miss' : ''}" draggable="${canDrag}" data-i="${i}"
      title="${esc(rel)}${miss ? '（索引里没有，可能已删除）' : ''}">
      <input type="checkbox" class="ck" ${plSel.has(rel) ? 'checked' : ''} data-rel="${esc(rel)}"
        onclick="event.stopPropagation();plToggle(this.dataset.rel,this.checked)" title="勾选后可批量播放 / 移除">
      <span class="idx">${i+1}</span>
      <span class="nm">${esc(name)}${sub?` <span class="dim2">— ${esc(sub)}</span>`:''}</span>
      ${miss ? '<span class="warn">缺</span>' : ''}
      ${alts.length ? `<span class="fixbtn" onclick="event.stopPropagation();toggleAlts(${i})">换版本 ${alts.length}</span>` : ''}
      ${qBadge(f || {ext: (rel.match(/\.[^./]+$/) || [''])[0].toLowerCase()})}
      ${miss ? '' : `<span class="play" data-rel="${esc(rel)}" title="用系统默认播放器播这首"
        onclick="event.stopPropagation();playOne(this.dataset.rel)">▶</span>`}
      <button class="x" onclick="event.stopPropagation();rmOne(${i})">×</button></div>`;
    if (plAltOpen !== i || !alts.length) return row;
    return row + alts.map((a, j) => `
      <div class="plalt" data-alt="${i}:${j}" title="${esc(a.rel)}">
        <span class="why">${esc(a.why)}</span>
        <span class="nm">${esc(a.title)}</span>
        <span class="sb">${esc([a.artist, a.album].filter(Boolean).join(' · '))}</span>
        <span class="du">${a.dur ? mmss(a.dur) : fmtSize(a.size)}</span>
      </div>`).join('');
  }).join('');
  box.querySelectorAll('.plalt').forEach(el => {
    el.onclick = () => { const [i, j] = el.dataset.alt.split(':').map(Number); pickAlt(i, j); };
  });
  box.querySelectorAll('.plrow').forEach(el => {
    el.onclick = e => {
      if (['BUTTON','INPUT'].includes(e.target.tagName) || e.target.classList.contains('fixbtn')
          || e.target.classList.contains('play')) return;
      plCursor = +el.dataset.i;
      box.querySelectorAll('.plrow').forEach(x=>x.style.background='');
      el.style.background = '#233050'; };
    if (!canDrag) return;
    el.ondragstart = e => { e.dataTransfer.setData('text/plain', el.dataset.i); el.classList.add('drag'); };
    el.ondragend = () => el.classList.remove('drag');
    el.ondragover = e => { e.preventDefault(); el.classList.add('over'); };
    el.ondragleave = () => el.classList.remove('over');
    el.ondrop = e => { e.preventDefault(); el.classList.remove('over');
      const from = +e.dataTransfer.getData('text/plain'), to = +el.dataset.i;
      if (from===to) return;
      const [m] = pl.splice(from,1); pl.splice(to,0,m); plAltOpen = -1; renderPl(); };
  });
  saveState();
}

function plToggle(rel, on){ on ? plSel.add(rel) : plSel.delete(rel); renderPl(); }

// 全选 / 取消：只作用于当前搜索结果，避免想勾 3 首却把 300 首全勾上
function plCheckAll(){
  const byRel = {}; files.forEach(f => byRel[f.rel] = f);
  const qs = plQuery();
  const vis = pl.filter(rel => plMatch(rel, qs, byRel));
  if (!vis.length) return toast('列表里没有可勾选的条目');
  const allOn = vis.every(r => plSel.has(r));
  vis.forEach(r => allOn ? plSel.delete(r) : plSel.add(r));
  renderPl();
}
function rmSel(){
  const n = plSel.size;
  if (!n) return;
  if (!confirm(`从列表里移除勾选的 ${n} 首？（只改列表，不动卡上的文件）`)) return;
  pl = pl.filter(r => !plSel.has(r));
  plSel.clear(); plAltOpen = -1; renderPl();
}

async function playRels(rels){
  if (!rels.length) return toast('列表是空的');
  const j = await api('/api/play', {root: $('#drv').value, rels});
  if (j.error) return toast('打不开：' + j.error, 4000);
  if (j.skipped_count)
    return toast(`已交给播放器 ${j.played} 首，另有 ${j.skipped_count} 首不在卡上被跳过`, 7000);
  toast(`已交给系统播放器 ${j.played} 首（由播放器自己排队）`);
}
function playAll(){ playRels(pl.slice()); }
function playSel(){ playRels(pl.filter(r => plSel.has(r))); }
function playOne(rel){ playRels([rel]); }

function toggleAlts(i){ plAltOpen = (plAltOpen === i ? -1 : i); renderPl(); }

// 把第 i 行换成候选 j；候选列表只留「还没用过」的，换完这一行就不再标缺
function pickAlt(i, j){
  const rel = pl[i], a = (plAlts[rel] || [])[j];
  if (!a) return;
  pl[i] = a.rel;
  if (plSel.has(rel)) { plSel.delete(rel); plSel.add(a.rel); }   // 勾选跟着条目走
  delete plAlts[rel];
  plAltOpen = -1;
  renderPl();
  toast(`已换成：${a.title}${a.artist ? ' — ' + a.artist : ''}`);
}

function fixAllAlts(){
  const n = pl.filter(r => (plAlts[r] || []).length).length;
  if (!n) return toast('没有可替换的失效条目');
  if (!confirm(`把 ${n} 首失效条目换成找到的同曲版本（每首取第一个候选），继续？`)) return;
  pl = pl.map(rel => {
    const a = (plAlts[rel] || [])[0];
    if (!a) return rel;
    delete plAlts[rel];
    if (plSel.has(rel)) { plSel.delete(rel); plSel.add(a.rel); }
    return a.rel;
  });
  plAltOpen = -1;
  renderPl();
  toast(`已替换 ${n} 首，保存前可以先听一眼对不对`);
}
function rmOne(i){ pl.splice(i,1); plAltOpen = -1; renderPl(); }
function clearPl(){ if (pl.length && confirm('清空播放列表？')) { pl=[]; plAlts={}; plMiss={}; plSel.clear(); plAltOpen=-1; resetLoaded(); renderPl(); } }
function moveSel(d){
  if (plCursor<0 || plCursor>=pl.length) return toast('先点选一首');
  const to = plCursor + d;
  if (to<0 || to>=pl.length) return;
  const [m] = pl.splice(plCursor,1); pl.splice(to,0,m);
  plCursor = to; renderPl();
  const el = $('#pl').querySelector(`.plrow[data-i="${to}"]`); if (el) el.style.background='#233050';
}
function sortPl(){ pl.sort((a,b)=> a.split('/').pop().localeCompare(b.split('/').pop(),'zh')); renderPl(); }

/* ---------- 队列小工具：去重 / 洗牌 / 时长排序 / 拆分 + 容量对照 ---------- */
/* queue-pure-begin */
function plDedupArr(arr){ const seen = new Set(), out = [];
  for (const r of arr){ if (!seen.has(r)){ seen.add(r); out.push(r); } } return out; }
function shuffleArr(arr, rnd){ rnd = rnd || Math.random; const a = arr.slice();
  for (let i = a.length - 1; i > 0; i--){ const j = Math.floor(rnd() * (i + 1));
    const t = a[i]; a[i] = a[j]; a[j] = t; } return a; }
function splitArr(arr, n){ n = Math.max(1, Math.floor(Number(n) || 1)); const out = [];
  for (let i = 0; i < arr.length; i += n) out.push(arr.slice(i, i + n)); return out; }
function durSortArr(arr, byRel, desc){
  const durOf = r => (((byRel[r] || {}).tag) || {}).dur || 0;
  return arr.slice().sort((a, b) => { const da = durOf(a), db = durOf(b);
    if (!da && !db) return 0; if (!da) return 1; if (!db) return -1;   // 没时长的永远排最后
    return desc ? db - da : da - db; }); }
function plCapacity(list, byRel, freeBytes){
  let size = 0, dur = 0, unknown = 0;
  for (const r of list){ const f = byRel[r];
    if (!f){ unknown++; continue; } size += f.size || 0; dur += (f.tag || {}).dur || 0; }
  return {size, dur, unknown, free: freeBytes || 0, over: !!freeBytes && size > freeBytes}; }
/* queue-pure-end */
const fmtDurLong = s => s >= 3600 ? (s/3600).toFixed(1) + ' 小时' : fmtT(s);
function updPlCap(byRel){
  if (!byRel){ byRel = {}; files.forEach(f => byRel[f.rel] = f); }
  const drv = driveOf($('#drv').value);
  const freeB = drv && drv.free_gb ? Math.round(drv.free_gb * 1073741824) : 0;
  const cap = plCapacity(pl, byRel, freeB);
  const el = $('#plCap');
  el.textContent = pl.length
    ? `${fmtSize(cap.size)}${cap.dur ? ' · ' + fmtDurLong(cap.dur) : ''}`
      + (cap.unknown ? ` · ${cap.unknown} 首不在索引` : '')
      + (freeB ? ` / 卡剩 ${fmtSize(freeB)}` : '')
    : '';
  el.style.color = cap.over ? '#ff9b9b' : '';
  el.title = cap.over ? '列表总大小已超过卡剩余空间（剩余以最近一次刷新盘符为准）'
                      : '列表总大小 / 卡剩余空间（剩余以最近一次刷新盘符为准）';
}
function plDedup(){
  const n = pl.length; pl = plDedupArr(pl);
  plAltOpen = -1; renderPl();
  toast(n - pl.length ? `已去掉 ${n - pl.length} 条重复条目` : '列表里没有重复条目');
}
function plShuffle(){
  if (pl.length < 2) return toast('列表至少要有 2 首才能洗牌');
  pl = shuffleArr(pl); plAltOpen = -1; renderPl(); toast('已随机打乱顺序');
}
let plDurDesc = false;
function plSortDur(){
  if (!pl.length) return toast('列表是空的');
  const byRel = {}; files.forEach(f => byRel[f.rel] = f);
  pl = durSortArr(pl, byRel, plDurDesc);
  plDurDesc = !plDurDesc;
  $('#plDurBtn').textContent = plDurDesc ? '时长 ↓' : '时长 ↑';
  plAltOpen = -1; renderPl();
}
function plSplitOpen(){
  if (!pl.length) return toast('列表是空的');
  openMask('拆分保存', `
    <div style="padding:12px;display:flex;flex-direction:column;gap:8px;min-width:min(520px,86vw)">
      <div class="dim2">当前列表 ${pl.length} 首。每 N 首拆成一个 m3u 分别保存，文件名自动加 _part01、_part02…<br>
      保存位置、路径写法、编码等跟随页① 下方当前设置（${esc(outDir() || '卡根目录')} / ${esc($('#mode').value)} / ${esc($('#enc').value)}）。</div>
      <div style="display:flex;gap:6px;align-items:center">
        <span class="dim2">每份首数</span>
        <input id="plSplitN" type="number" min="1" value="100" style="width:90px" oninput="plSplitUpd()">
        <span id="plSplitInfo" class="dim2"></span>
      </div>
      <div style="display:flex;gap:6px;justify-content:flex-end">
        <button class="ghost" onclick="closeMask()">取消</button>
        <button class="pri" onclick="plSplitDo()">拆分并保存</button>
      </div>
    </div>`);
  plSplitUpd();
}
function plSplitUpd(){
  const n = Math.max(1, Math.floor(+($('#plSplitN').value) || 0));
  const el = $('#plSplitInfo');
  if (el) el.textContent = `将拆成 ${Math.ceil(pl.length / n)} 份`;
}
async function plSplitDo(){
  const n = Math.floor(+($('#plSplitN').value) || 0);
  if (n < 1) return toast('每份至少 1 首');
  const parts = splitArr(pl, n);
  if (!confirm(`把 ${pl.length} 首拆成 ${parts.length} 份（每份 ≤ ${n} 首），保存到「${outDir() || '卡根目录'}」，继续？`)) return;
  const chk = await api('/api/check_missing', {root: $('#drv').value, rels: pl});
  if (chk.error) return toast(chk.error);
  if ((chk.missing || []).length &&
      !confirm(`有 ${chk.missing.length} 条指向的文件已不存在，会被原样写进列表。仍要继续？`)) return;
  const fname = $('#fname').value.trim() || 'Playlist1';
  const base = fname.replace(/\.m3u8?$/i, '');
  const is8 = /\.m3u8$/i.test(fname);
  let okN = 0; const errs = [];
  for (let i = 0; i < parts.length; i++){
    const body = Object.assign(cfg(), {rels: parts[i], overwrite: '',
      name: `${base}_part${String(i + 1).padStart(2, '0')}${is8 ? '.m3u8' : '.m3u'}`});
    const j = await api('/api/save', body);
    if (j.error){ errs.push(`第 ${i + 1} 份：${j.error}`); break; }
    okN++;
  }
  closeMask();
  toast(`拆分保存：${okN}/${parts.length} 份成功` + (errs.length ? `，${errs[0]}` : '')
    + (okN ? `（${base}_part01…）` : ''), 8000);
}
async function quietDrives(){
  // 只刷新盘符数据（容量对照用）。绝不能走 refreshDrives/setRoot——那会重置已载入的 m3u 来源
  try{ const j = await api('/api/drives'); if (j.drives) drives = j.drives; }catch(e){}
}

function outDir(){
  const v = $('#outmode').value;
  return v === '__custom' ? $('#outdir').value.trim() : v;
}
function toggleOutdir(){
  const c = $('#outmode').value === '__custom';
  $('#outdir').style.display = c ? '' : 'none';
  $('#outpick').style.display = c ? '' : 'none';
}
$('#outmode').addEventListener('change', () => { toggleOutdir(); saveState(); });
function cfg(){
  return { root: $('#drv').value, rels: pl, out_dir: outDir(),
    name: $('#fname').value.trim() || 'Playlist1', mode: $('#mode').value,
    prefix: $('#prefix').value || 'A:', sep: $('#sep').value,
    encoding: $('#enc').value, header: $('#header').value,
    ext: $('#fname').value.toLowerCase().endsWith('m3u8') ? '' : '.m3u' };
}
async function preview(){
  if (!pl.length) return toast('列表是空的');
  await quietDrives(); updPlCap();
  const j = await api('/api/save', Object.assign(cfg(), {dry_run:true}));
  if (j.error) return toast(j.error);
  const miss = j.missing || [];
  $('#pv').textContent = j.lines.join('\n') + (j.lines.length>=400?'\n…':'' )
    + (miss.length ? `\n\n# 注意：其中 ${miss.length} 条指向的文件在卡上找不到，这些行会原样写进去：\n`
        + miss.slice(0, 12).map(r => '#' + r).join('\n')
        + (miss.length>12 ? `\n# …另有 ${miss.length-12} 条` : '') : '');
  if (miss.length) toast(`有 ${miss.length} 条指向不存在的文件，预览区底部已列出`, 6000);
  else if (j.warns && j.warns.length) toast(j.warns[0], 6000);
}
async function save(overwrite){
  if (!pl.length) return toast('列表是空的');
  await quietDrives(); updPlCap();
  const body = cfg();
  // 写盘前先确认列表里没有「指向空气」的行：换版本之后仍可能剩下几条没候选的
  const chk = await api('/api/check_missing', {root: body.root, rels: body.rels});
  if (chk.error) return toast(chk.error);
  const miss = chk.missing || [];
  if (miss.length){
    const names = miss.slice(0, 5).map(r => r.split('/').pop()).join('、');
    if (!confirm(`还有 ${miss.length} 条指向的文件在卡上找不到：\n${names}`
        + (miss.length > 5 ? ` 等 ${miss.length} 条` : '')
        + '\n\n它们会被原样写进 m3u，播放器走到会跳过。仍要保存？')) return;
  }
  if (overwrite){
    if (!loadedM3U) return toast('还没有载入 m3u');
    if (!confirm(`覆盖 ${loadedM3U.name}？\n\n会先把原文件备份成同名 .bak，再把整份内容重写。`)) return;
    body.overwrite = loadedM3U.path;
  }
  const j = await api('/api/save', body);
  if (j.error) return toast(j.error);
  $('#pv').textContent = j.preview.join('\n');
  toast(`${j.overwrote ? '已覆盖' : '已保存'} ${j.count} 首 → ${j.path}（${j.bytes} 字节，${$('#enc').value}）`
        + (j.backup ? `，原文件已备份为 ${j.backup}` : '')
        + ((j.missing || []).length ? `　其中 ${j.missing.length} 条指向不存在的文件` : '')
        + '　拔卡前记得先「安全弹出」', 8000);
  if (j.warns && j.warns.length) toast(j.warns[0], 6000);
}

/* ---------- 载入已有 m3u（页1） ---------- */
let maskItems = [];
function openMask(title, html){
  $('#maskTitle').textContent = title;
  $('#maskBody').innerHTML = html;
  $('#mask').classList.add('on');
}
function closeMask(){ $('#mask').classList.remove('on'); }

async function m3uPick(){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  const j = await api('/api/find_m3u', {root});
  if (j.error) return toast(j.error);
  if (!j.items.length) return toast('这个目录下没有找到 .m3u / .m3u8', 5000);
  maskItems = j.items;
  openMask(`选择要载入的 m3u（共 ${j.items.length} 个${j.truncated ? '，达到上限仅显示前 ' + j.items.length + ' 个' : ''}）`,
    j.items.map((m, i) => `
      <div class="mrow" data-i="${i}">
        <span class="nm">${esc(m.name)}</span>
        <span class="dr">${esc(m.rel)}</span>
        <span class="sz">${fmtSize(m.size)}</span>
      </div>`).join('')
    + (j.truncated ? `<div class="empty">列表超过上限，仅显示前 ${j.items.length} 个；请用页②或缩小目录范围</div>` : ''));
  $('#maskBody').querySelectorAll('.mrow').forEach(el => {
    el.onclick = () => { const m = maskItems[+el.dataset.i]; if (m) m3uLoad(m.path); };
  });
}

async function m3uLoad(path){
  closeMask();
  if (pl.length && !confirm(`当前列表里有 ${pl.length} 首，载入这个 m3u 会替换掉，继续？`)) return;
  const j = await api('/api/m3u_load', {root: $('#drv').value, path});
  if (j.error) return toast(j.error);
  if (!j.count) return toast('这个文件里没有可识别的路径行');
  pl = j.entries.map(e => e.rel);
  plAlts = {}; plMiss = {}; plSel.clear(); plAltOpen = -1;
  j.entries.forEach(e => {
    if (!e.ok) plMiss[e.rel] = true;
    if (!e.ok && e.alts && e.alts.length) plAlts[e.rel] = e.alts;
  });
  loadedM3U = {path: j.path, name: j.name};
  $('#loadTag').style.display = '';
  $('#loadTag').textContent = `已载入 ${j.name}`;
  $('#ovBtn').style.display = '';
  $('#fname').value = j.name.replace(/\.m3u8?$/i, '');
  renderPl();
  toast(`已载入 ${j.count} 首` +
    (j.missing ? `，其中 ${j.missing} 首文件已不存在（标红「缺」）` : '') +
    (j.fixable ? `，${j.fixable} 首能找到同曲版本（点「换版本」或右上「替换失效」）` : '') +
    (j.unresolved.length ? `，${j.unresolved.length} 行无法识别已跳过` : ''), 8000);
}

function resetLoaded(){
  loadedM3U = null;
  const t = $('#loadTag'), b = $('#ovBtn');
  if (t) t.style.display = 'none';
  if (b) b.style.display = 'none';
}

/* ---------- 页2 ---------- */
async function findM3U(){
  const root = $('#drv2').value || $('#drv').value;
  if (!root) return toast('先选卡根目录');
  const j = await api('/api/find_m3u', {root});
  if (j.error) return toast(j.error);
  m3us = j.items; mChosen.clear();
  $('#mstat').textContent = `${j.count} 个 m3u` +
    (j.truncated ? `（达到上限，仅显示前 ${j.count} 个）` : '');
  const box = $('#mlist');
  box.innerHTML = m3us.length ? m3us.map(m => `
    <div class="row" data-p="${esc(m.path)}" onclick="this.querySelector('input').click()">
      <input type="checkbox" onclick="event.stopPropagation()" onchange="mToggle(this.dataset.p,this.checked)" data-p="${esc(m.path)}">
      <span class="nm">${esc(m.name)}</span>
      <span class="dr">${esc(m.rel)}</span>
      <span class="sz">${fmtSize(m.size)}</span>
    </div>`).join('') : '<div class="empty">这个目录下没有找到 .m3u / .m3u8</div>';
}
function mToggle(p,on){ on ? mChosen.add(p) : mChosen.delete(p); }
function checkM(on){ m3us.forEach(m => on ? mChosen.add(m.path) : mChosen.delete(m.path));
  $('#mlist').querySelectorAll('input[type=checkbox]').forEach(c => c.checked = on); }

function rcfg(){
  return { paths: [...mChosen], card_root: $('#drv2').value || $('#drv').value,
    mode: $('#rmode').value, prefix: $('#rprefix').value || 'A:',
    sep: $('#rsep').value, encoding: $('#renc').value, backup: $('#bak').checked };
}
async function rewrite(dry){
  if (!mChosen.size) return toast('先勾选要处理的 m3u');
  if (!dry && !confirm(`将改写 ${mChosen.size} 个文件${$('#bak').checked?'（保留 .bak 备份）':''}，继续？`)) return;
  const j = await api('/api/rewrite', Object.assign(rcfg(), {dry_run: dry}));
  if (j.error) return toast(j.error);
  const rs = j.results || [];
  const out = rs.map(r => r.error ? `✗ ${r.path}\n    ${r.error}`
    : `${dry?'【预览】':'【已写入】'} ${r.path}\n  改动 ${r.changed}/${r.total} 行\n  原: ${r.before[0]||''}\n  新: ${r.after[0]||''}`).join('\n\n');
  $('#rpv').textContent = out;
  toast(dry ? `预览完成：共 ${rs.length} 个文件` : `已处理 ${rs.filter(r=>r.written).length} 个文件`);
}

/* ---------- 页2 列表体检：死链统计 + 批量换版本 ---------- */
let chkData = null, chkSel = new Set(), chkOpen = -1, chkPick = {};
async function m3uCheck(){
  const root = $('#drv2').value || $('#drv').value;
  if (!root) return toast('先选卡根目录');
  $('#chkWrap').style.display = '';
  $('#chkSum').textContent = '体检中…';
  $('#chkList').innerHTML = '<div class="empty">逐个检查 m3u 的死链…</div>';
  const j = await api('/api/m3u_check', {root});
  if (j.error){ $('#chkSum').textContent = j.error; $('#chkList').innerHTML = ''; return toast(j.error); }
  chkData = j; chkOpen = -1; chkPick = {}; chkSel = new Set();
  j.items.forEach((it, i) => {
    if (it.error) return;
    chkPick[it.path] = {};
    (it.missing_items || []).forEach(x => {
      if (x.alts && x.alts.length) chkPick[it.path][x.rel] = x.alts[0].rel;   // 默认取第一个候选
    });
    if (it.fixable) chkSel.add(it.path);
  });
  chkRender();
}
function chkRender(){
  const j = chkData; if (!j) return;
  $('#chkSum').textContent = `${j.count} 个列表 · ${j.entries} 条 · 死链 ${j.missing} · 可修 ${j.fixable}`
    + (j.has_index ? '' : '（没有索引，找不到候选——先在页①扫描）')
    + (j.truncated ? `（达到上限，仅体检前 ${j.count} 个）` : '');
  const box = $('#chkList');
  if (!j.items.length){
    box.innerHTML = '<div class="empty">卡上没有 .m3u / .m3u8</div>';
  } else box.innerHTML = j.items.map((it, i) => {
    if (it.error)
      return `<div class="chkrow"><span class="nm">${esc(it.name)}</span><span class="ct" style="color:#ff9b9b">读取失败：${esc(it.error)}</span></div>`;
    const picks = chkPick[it.path] || {};
    const chosenN = Object.values(picks).filter(Boolean).length;
    let html = `<div class="chkrow">
      <input type="checkbox" ${it.fixable ? '' : 'disabled'} ${chkSel.has(it.path) ? 'checked' : ''}
        onchange="chkToggle(${i},this.checked)">
      <span class="nm" title="${escA(it.rel)}">${esc(it.name)}</span>
      <span class="ct">${it.count} 条${it.missing ? ` · <b class="bad">缺 ${it.missing}</b>` : ' · 全在'}${it.fixable ? ` · <b class="fix">可修 ${it.fixable}</b>` : ''}${it.unresolved ? ` · ${it.unresolved} 行无法识别` : ''}</span>
      <span class="dr">${esc(it.rel)}</span>
      ${it.missing ? `<button class="ghost" onclick="chkExpand(${i})">${chkOpen === i ? '收起' : '详情'}</button>` : ''}
      ${it.fixable ? `<button class="ghost" onclick="chkFixOne(${i})">修复这个 (${chosenN})</button>` : ''}
      <button class="ghost" onclick="chkLoad(${i})" title="载入到页①继续编辑">载入</button>
    </div>`;
    if (chkOpen === i){
      html += (it.missing_items || []).map((x, k) => {
        const cur = picks[x.rel] || '';
        if (!x.alts || !x.alts.length)
          return `<div class="chkdet"><span class="old" title="${escA(x.rel)}">${esc(x.rel.split('/').pop())}</span><span class="noalt">没有同曲候选（可「载入」到页①手动搜）</span></div>`;
        return `<div class="chkdet"><span class="old" title="${escA(x.rel)}">${esc(x.rel.split('/').pop())}</span>
          <select onchange="chkSetPick(${i},${k},this.value)">
            <option value="">不替换</option>
            ${x.alts.map(a => `<option value="${escA(a.rel)}" ${cur === a.rel ? 'selected' : ''}>${esc(a.title)}${a.artist ? ' — ' + esc(a.artist) : ''}［${esc(a.why)}${a.dur ? ' ' + mmss(a.dur) : ''}］</option>`).join('')}
          </select></div>`;
      }).join('')
      + (it.missing_more ? `<div class="chkdet"><span class="noalt">…另有 ${it.missing_more} 条死链未展开（先修这些，再重新体检）</span></div>` : '');
    }
    return html;
  }).join('');
  const go = $('#chkFix');
  go.disabled = !chkSel.size;
  go.textContent = `修复勾选的列表 (${chkSel.size})`;
}
function chkToggle(i, on){
  const it = chkData.items[i]; if (!it) return;
  on ? chkSel.add(it.path) : chkSel.delete(it.path);
  chkRender();
}
function chkPickAll(on){
  chkSel = new Set(on ? chkData.items.filter(x => x.fixable).map(x => x.path) : []);
  chkRender();
}
function chkExpand(i){ chkOpen = chkOpen === i ? -1 : i; chkRender(); }
function chkSetPick(i, k, val){
  const it = chkData.items[i]; if (!it) return;
  const x = (it.missing_items || [])[k]; if (!x) return;
  if (val) chkPick[it.path][x.rel] = val;
  else delete chkPick[it.path][x.rel];
  chkRender();
}
function chkFixOne(i){ const it = chkData.items[i]; if (it) chkFix([it.path]); }
function chkFixSel(){ chkFix([...chkSel]); }
async function chkFix(paths){
  const root = $('#drv2').value || $('#drv').value;
  const fixes = [];
  for (const p of paths){
    const picks = chkPick[p] || {};
    const changes = Object.entries(picks).filter(([f, t]) => t).map(([from, to]) => ({from, to}));
    if (changes.length) fixes.push({path: p, changes});
  }
  if (!fixes.length) return toast('没有选中任何替换（展开「详情」挑候选）');
  const n = fixes.reduce((s, f) => s + f.changes.length, 0);
  if (!confirm(`将替换 ${fixes.length} 个列表里的 ${n} 条死链${$('#bak').checked ? '（保留 .bak 备份）' : ''}，继续？`)) return;
  const j = await api('/api/m3u_fix', {root, fixes, backup: $('#bak').checked});
  if (j.error) return toast(j.error);
  const rs = j.results || [];
  const okN = rs.filter(r => r.written).length;
  const chN = rs.reduce((s, r) => s + (r.changed || 0), 0);
  const sk = rs.reduce((s, r) => s + ((r.skipped || []).length), 0);
  const er = rs.filter(r => r.error);
  toast(`已修复 ${okN} 个列表、替换 ${chN} 条` + (sk ? `，跳过 ${sk} 条` : '')
    + (er.length ? `，${er.length} 个失败：${er[0].error}` : ''), 8000);
  await m3uCheck();
}
function chkLoad(i){
  const it = chkData.items[i]; if (!it) return;
  if (normRoot($('#drv').value) !== normRoot($('#drv2').value || $('#drv').value))
    return toast('页①与页②的卡根目录不一致，先点「同步上面的选择」');
  document.querySelector('.tab[data-p="p1"]').click();
  m3uLoad(it.path);
}

/* ---------- 初始化 ---------- */
document.querySelectorAll('.tab').forEach(t => t.onclick = () => {
  document.querySelectorAll('.tab').forEach(x=>x.classList.remove('on'));
  document.querySelectorAll('.page').forEach(x=>x.classList.remove('on'));
  t.classList.add('on'); $('#'+t.dataset.p).classList.add('on');
  if (t.dataset.p === 'p3') dupReviewStat();
  if (t.dataset.p === 'p4') trashStat();
  if (t.dataset.p === 'p5') renderStat();
  if (t.dataset.p === 'p6') lyEnter();
});
/* ---------- 上次状态 ---------- */
const SKEY = 'm3u_state_v3';
let restoring = false;
function loadState(){
  try{ return JSON.parse(localStorage.getItem(SKEY) || 'null'); }catch(e){ return null; }
}
function volRel(){
  const root = $('#drv').value || '';
  const d = driveOf(root);
  if (!d) return { vol: '', rel: '', root };
  return { vol: d.serial || '', rel: relOf(root, d.root), root };
}
function saveState(){
  if (restoring) return;
  try{
    const v = volRel();
    localStorage.setItem(SKEY, JSON.stringify({
      root: $('#drv').value, vol: v.vol, rel: v.rel,
      pl, chosen: [...chosen], q: $('#q').value, fqual: $('#fqual').value,
      outmode: $('#outmode').value, outdir: $('#outdir').value, fname: $('#fname').value,
      mode: $('#mode').value, prefix: $('#prefix').value, sep: $('#sep').value,
      enc: $('#enc').value, header: $('#header').value, workers: $('#workers').value,
      lyDir: $('#lyDir').value, lyWhere: $('#lyWhere').value, lyRule: 2 }));
  }catch(e){}
}
function applyState(){
  const s = loadState();
  if (!s) return;
  restoring = true;
  ['outmode','outdir','fname','mode','prefix','sep','enc','header','q','fqual','workers','lyDir','lyWhere'].forEach(k => {
    const el = $('#' + k);
    let v = s[k];
    if (k === 'lyWhere' && v === 'root' && s.lyRule !== 2) v = 'same';  // 旧版默认项是 root，迁到新默认「同目录同名」
    if (el && v != null && v !== '') el.value = v;
  });
  toggleOutdir();
  // 卷序列号优先：盘符换了也要把卡找回来
  if (s.vol){
    const d = drives.find(x => x.serial === s.vol);
    if (d) setRoot(d.root + (s.rel || '').replace(/\//g, '\\'));
  } else if (s.root){
    const d = driveOf(s.root);
    if (!d || d.total_gb > 0) setRoot(s.root);   // 空读卡器槽位就不要沿用了
  }
  const cur = volRel();
  const same = s.vol ? (cur.vol === s.vol && (s.rel || '') === cur.rel) : (s.root === cur.root);
  if (same){
    pl = s.pl || []; chosen = new Set(s.chosen || []);
    if (pl.length) toast('已恢复上次的播放列表：' + pl.length + ' 首');
  }
  restoring = false;
}
document.addEventListener('change', saveState);
$('#q').addEventListener('input', saveState);
$('#q').addEventListener('keydown', e => { if (e.key==='Enter') addChecked(); });
(async () => {
  await refreshDrives();
  const q = new URLSearchParams(location.search).get('root');
  applyState();
  // 链接里显式指定的 root 优先于「上次记忆」，否则分享/书签的链接会被旧路径覆盖
  if (q) setRoot(q.replace(/\\+$/, ''));
  if ($('#drv').value) loadIndex();
})();

// ---------------- 页3：查重复 ----------------
let dupGroups = [], dupLimit = 60;

function dupOpts(){
  const o = {};
  document.querySelectorAll('#dopts input[data-opt]').forEach(el => { o[el.dataset.opt] = el.checked; });
  return o;
}
function tierName(t){ return t === 'confirm' ? '确认重复' : (t === 'version' ? '版本' : '疑似'); }


// ---------------- 复核区（可勾选恢复 / 彻底删除） ----------------
let revItems = [], revSel = new Set();

async function dupReviewStat(){
  const root = $('#drv').value;
  const b = $('#drestore');
  if (!root){ if (b){ b.disabled = true; b.textContent = '复核区（未选卡）'; } return {count: 0, size: 0}; }
  try{
    const j = await api('/api/dupes_review', {root});
    if (j.error) return {count: 0, size: 0};
    revItems = j.items || [];
    revSel = new Set([...revSel].filter(d => revItems.some(i => i.dest === d)));
    if (b){
      b.disabled = !j.count;
      b.textContent = j.count ? `复核区（${j.count} 首 / ${fmtSize(j.size)}）` : '复核区（空）';
      b.title = j.count ? '展开 / 收起复核区，可勾选恢复或彻底删除' : '';
    }
    revRender();
    return j;
  }catch(e){ return {count: 0, size: 0}; }
}

function revFold(){
  const el = $('#revbody');
  const open = el.style.display !== 'none';
  el.style.display = open ? 'none' : '';
  if (!open){
    dupReviewStat();
    setTimeout(() => el.scrollIntoView({block: 'nearest'}), 30);
  }
}

const revBaseName = p => String(p || '').split('/').pop();

function revRender(){
  const box = $('#rlist');
  if (!revItems.length){
    box.innerHTML = '<div class="empty">复核区是空的。在列表里勾选后点「移动勾选的」，文件会先搬到这里，确认不要了再删。</div>';
    revBar(); return;
  }
  box.innerHTML = revItems.map(it => {
    const t = it.tag || {}, on = revSel.has(it.dest);
    const name = t.title || revBaseName(it.dest);
    const dir = it.known === false
      ? '（手工拖入，原位置未知）'
      : (it.rel.split('/').slice(0, -1).join('/') || '—');
    return `<div class="ditem">
      <input type="checkbox" ${on ? 'checked' : ''} onchange="revPick(this)" data-dest="${esc(it.dest)}">
      <span class="nm" title="${esc(it.rel)}">${esc(name)}</span>
      <span class="ar" title="${esc(t.artist || '')}">${esc(t.artist || '—')}</span>
      <span class="al" title="${esc(t.album || '')}">${esc(t.album || '—')}</span>
      <span class="me">${t.dur ? mmss(t.dur) : '未知'}</span>
      <span class="sz">${fmtSize(it.size)}</span>
      <span class="ex">${esc(revBaseName(it.dest).split('.').pop() || '')}</span>
      <span class="dr" title="${esc(it.rel)}">${esc(dir)}</span>
    </div>`;
  }).join('');
  revBar();
}

function revPick(el){ el.checked ? revSel.add(el.dataset.dest) : revSel.delete(el.dataset.dest); revBar(); }
function revAll(on){ revSel = new Set(on ? revItems.map(i => i.dest) : []); revRender(); }

function revBar(){
  const n = revSel.size;
  const sum = arr => arr.reduce((a, b) => a + b.size, 0);
  $('#rstat').textContent = revItems.length
    ? `${revItems.length} 首 · ${fmtSize(sum(revItems))}` : '空';
  const sel = revItems.filter(i => revSel.has(i.dest));
  const r = $('#rrestore'), p = $('#rpurge');
  if (r){ r.disabled = !n; r.textContent = n ? `恢复勾选（${n}）` : '恢复勾选'; }
  if (p){ p.disabled = !n; p.textContent = n ? `彻底删除勾选（${fmtSize(sum(sel))}）` : '彻底删除勾选'; }
}

async function revLoad(){ await dupReviewStat(); }

async function revRestore(){
  const dests = [...revSel];
  if (!dests.length) return toast('没有勾选');
  const sz = revItems.filter(i => revSel.has(i.dest)).reduce((a, b) => a + b.size, 0);
  if (!confirm(`把勾选的 ${dests.length} 个文件（${fmtSize(sz)}）按原路径恢复？\n\n原位置已经有文件的不覆盖，会留在复核区并提示。`)) return;
  $('#rrestore').disabled = true;
  try{
    const j = await api('/api/dupes_restore', {root: $('#drv').value, dests});
    if (j.error) return toast(j.error);
    toast(`已恢复 ${j.restored.length} 首` +
      (j.conflicts.length ? `，${j.conflicts.length} 个因原位置已有文件被跳过` : '') +
      (j.left ? `，复核区还剩 ${j.left} 首` : '，复核区已清空'), 6000);
    revSel = new Set();
    await loadIndex();
    await dupFind();
    await dupReviewStat();
  } finally { revBar(); }
}

async function revPurge(){
  const dests = [...revSel];
  if (!dests.length) return toast('没有勾选');
  const sz = revItems.filter(i => revSel.has(i.dest)).reduce((a, b) => a + b.size, 0);
  if (!confirm(`彻底删除勾选的 ${dests.length} 个文件（${fmtSize(sz)}）？\n\n⚠️ 文件直接从卡上删除，不进回收站、无法撤销；\n同时会从索引里移除这些条目。\n\n建议先「恢复勾选」回原位试听确认，再回来删。`)) return;
  $('#rpurge').disabled = true;
  try{
    const j = await api('/api/dupes_purge', {root: $('#drv').value, dests});
    if (j.error) return toast(j.error);
    toast(`已删除 ${j.purged.length} 首，释放 ${fmtSize(j.bytes)}` +
      (j.errors.length ? `，${j.errors.length} 个失败` : '') +
      (j.left ? `，复核区还剩 ${j.left} 首` : '，复核区已清空'), 6000);
    revSel = new Set();
    await loadIndex();
    await dupReviewStat();
  } finally { revBar(); }
}

async function dupFind(){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  $('#dgo').disabled = true; $('#dstat').textContent = '查找中…';
  try{
    const j = await api('/api/dupes', {root, opts: dupOpts()});
    if (j.error) return toast(j.error);
    dupGroups = j.groups || [];
    dupGroups.forEach(g => {
      g.sel = new Set(g.tier === 'confirm' ? g.items.filter(i => i.rel !== g.keep).map(i => i.rel) : []);
    });
    dupLimit = 60;
    const st = j.stat;
    $('#dstat').textContent = `${st.groups} 组 · 确认 ${st.confirm} · 版本 ${st.version}${st.suspect ? ' · 疑似 ' + st.suspect : ''} · 可省 ${fmtSize(st.saved)}`;
    dupRender();
    dupReviewStat();
  } finally { $('#dgo').disabled = false; }
}

function dupFiltered(){
  const t = $('#dtier').value;
  return t === 'all' ? dupGroups : dupGroups.filter(g => g.tier === t);
}

function dupRender(){
  const arr = dupFiltered(), box = $('#dlist');
  if (!arr.length){ box.innerHTML = '<div class="empty">没有符合条件的组</div>'; dupBar(); return; }
  const show = arr.slice(0, dupLimit);
  box.innerHTML = show.map((g, i) => {
    const gid = dupGroups.indexOf(g);
    return `<div class="dgroup ${i < 2 ? 'open' : ''}">
      <div class="dghead" onclick="this.parentNode.classList.toggle('open')">
        <span class="chip ${g.tier}">${tierName(g.tier)}</span>
        <span class="dgtitle">${esc(g.title || g.items[0].title)}</span>
        <span class="dgnote">${esc(g.reason)} · ${g.items.length} 份 · ${g.tier === 'confirm' ? '可省 ' + fmtSize(g.saved) : '合计 ' + fmtSize(g.items.reduce((a, b) => a + b.size, 0))}</span>
      </div>
      <div class="dbody">
        ${g.items.map(it => {
          const isKeep = it.rel === g.keep, on = g.sel.has(it.rel);
          return `<div class="ditem ${isKeep ? 'keep' : ''}">
            <input type="checkbox" ${on ? 'checked' : ''} onchange="dupCheck(this,${gid})" data-rel="${esc(it.rel)}">
            <span class="nm" title="${esc(it.rel)}">${esc(it.name)}</span>
            <span class="ar" title="${esc(it.artist)}">${esc(it.artist || '—')}</span>
            <span class="al" title="${esc(it.album)}">${esc(it.album || '—')}</span>
            <span class="me">${it.dur ? mmss(it.dur) : '未知'}</span>
            <span class="sz">${fmtSize(it.size)}</span>
            <span class="ex">${esc(it.ext)}</span>
            <span class="dr" title="${esc(it.dir)}">${esc(it.dir || '—')}</span>
            ${isKeep && g.tier !== 'suspect' ? '<span class="keepbadge">保留</span>' : ''}
          </div>`;
        }).join('')}
      </div>
    </div>`;
  }).join('') + (arr.length > dupLimit
    ? `<div class="empty"><button onclick="dupLimit+=80;dupRender()">显示更多（还有 ${arr.length - dupLimit} 组）</button></div>` : '');
  dupBar();
}

function dupCheck(el, gid){
  const g = dupGroups[gid];
  if (!g) return;
  el.checked ? g.sel.add(el.dataset.rel) : g.sel.delete(el.dataset.rel);
  dupBar();
}

function dupAll(rel){
  let n = 0, sz = 0;
  dupGroups.forEach(g => g.sel.forEach(r => {
    n++;
    const it = g.items.find(x => x.rel === r);
    if (it) sz += it.size;
  }));
  return {n, sz};
}

function dupBar(){
  const {n, sz} = dupAll();
  const b = $('#dmove');
  b.disabled = !n;
  b.textContent = n ? `移动 ${n} 首（${fmtSize(sz)}）` : '移动勾选的';
}

function dupSelectAll(on){
  dupGroups.forEach(g => {
    g.sel = new Set();
    if (on) g.items.forEach(i => { if (i.rel !== g.keep) g.sel.add(i.rel); });
  });
  dupRender();
}

async function dupMove(){
  const rels = [];
  dupGroups.forEach(g => g.sel.forEach(r => rels.push(r)));
  if (!rels.length) return toast('没有勾选要移动的文件');
  if (!confirm(`把 ${rels.length} 个文件移动到卡上 _dupes_review\\（保留原目录结构，不会删除）？\n\n移动后这些文件会从列表里消失，播放器也不会再看到它们。`)) return;
  $('#dmove').disabled = true;
  try{
    const j = await api('/api/dupes_move', {root: $('#drv').value, rels});
    if (j.error) return toast(j.error);
    toast(`已移动 ${j.moved.length} 首 → ${j.dest}\\` + (j.errors.length ? `，${j.errors.length} 个失败` : ''));
    if (j.moved.length) $('#revbody').style.display = '';   // 移完直接摊开复核区
    await loadIndex();
    await dupFind();
    await dupReviewStat();
  } finally { dupBar(); }
}
// ---------------- 页4：清理空文件夹 ----------------
let cleanItems = [], cleanSel = new Set();
let trashList = [], trashSel = new Set();
let cleanScanned = false;

const clsName = c => c === 'empty' ? '空目录' : (c === 'media' ? '只剩封面/文档' : '含其它文件');

function cleanOpts(){
  const o = {};
  document.querySelectorAll('#copts input[data-opt]').forEach(el => { o[el.dataset.opt] = el.checked; });
  return o;
}

function cleanOptsChanged(){
  if (cleanScanned) cleanFind();     // 已经扫过就按新开关重来一遍
}

async function cleanFind(){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  $('#cgo').disabled = true; $('#cstat').textContent = '查找中…';
  try{
    const j = await api('/api/empty_dirs', {root, opts: cleanOpts()});
    if (j.error) return toast(j.error);
    cleanItems = j.items || [];
    cleanScanned = true;
    cleanSel = new Set([...cleanSel].filter(r => cleanItems.some(i => i.rel === r)));
    const st = j.stat;
    let txt = `${st.dirs} 个 · ${st.files} 个文件 / ${fmtSize(st.size)}`
      + `（空 ${st.empty} · 只剩封面文档 ${st.media} · 含其它 ${st.other}）`;
    const sk = [];
    if (st.skipped_lyrics) sk.push(`歌词 ${st.skipped_lyrics}`);
    if (st.skipped_playlists) sk.push(`播放列表 ${st.skipped_playlists}`);
    if (sk.length) txt += ` · 已排除 ${sk.join(' / ')}`;
    $('#cstat').textContent = txt;
    cleanRender();
    await trashStat();
  } finally { $('#cgo').disabled = false; }
}

function cleanFiltered(){
  const c = $('#ccls').value;
  return c === 'all' ? cleanItems : cleanItems.filter(i => i.cls === c);
}

function cleanRender(){
  const arr = cleanFiltered(), box = $('#clist');
  if (!arr.length){
    box.innerHTML = '<div class="empty">没有符合条件的目录</div>';
    cleanBar(); return;
  }
  box.innerHTML = arr.map(it => {
    const on = cleanSel.has(it.rel);
    const up = it.rel.split('/').slice(0, -1).join('/') || '（卡根）';
    return `<div class="ditem">
      <input type="checkbox" ${on ? 'checked' : ''} onchange="cleanPickOne(this)" data-rel="${esc(it.rel)}">
      <span class="nm" title="${esc(it.rel)}">${esc(it.name)}</span>
      <span class="ar" title="${esc(clsName(it.cls) + '：' + it.desc)}">${esc(it.desc)}</span>
      <span class="al" style="width:64px">${it.files} 个</span>
      <span class="sz">${fmtSize(it.size)}</span>
      <span class="dr" title="${esc(it.rel)}">${esc(up)}</span>
    </div>`;
  }).join('');
  cleanBar();
}

function cleanPickOne(el){
  el.checked ? cleanSel.add(el.dataset.rel) : cleanSel.delete(el.dataset.rel);
  cleanBar();
}

function cleanPick(mode){
  if (mode === false){
    cleanSel = new Set();
  } else {
    cleanSel = new Set(cleanFiltered()
      .filter(i => i.cls === 'empty' || i.cls === 'media').map(i => i.rel));
  }
  cleanRender();
}

function cleanBar(){
  const n = cleanSel.size;
  const sz = cleanItems.filter(i => cleanSel.has(i.rel)).reduce((a, b) => a + b.size, 0);
  const b = $('#cmove');
  b.disabled = !n;
  b.textContent = n ? `清理勾选的（${n} 个 / ${fmtSize(sz)}）` : '清理勾选的';
}

async function cleanMove(){
  const rels = [...cleanSel];
  if (!rels.length) return toast('没有勾选目录');
  const sz = cleanItems.filter(i => cleanSel.has(i.rel)).reduce((a, b) => a + b.size, 0);
  if (!confirm(`把勾选的 ${rels.length} 个目录（${fmtSize(sz)}）移到回收区 _empty_trash？\n\n`
    + `这些目录里已经没有音乐文件，剩下的封面/文档会一起搬走，不会直接删除；\n`
    + `移动后可在「回收区」里恢复或彻底删除。`)) return;
  $('#cmove').disabled = true;
  try{
    const j = await api('/api/empty_move', {root: $('#drv').value, rels});
    if (j.error) return toast(j.error);
    toast(`已清理 ${j.moved.length} 个目录` +
      (j.pruned.length ? `，顺手删掉 ${j.pruned.length} 个变空的上级目录` : '') +
      (j.errors.length ? `，${j.errors.length} 个失败` : ''), 6000);
    if (j.moved.length) $('#trbody').style.display = '';
    cleanSel = new Set();
    await loadIndex();
    await cleanFind();
  } finally { cleanBar(); }
}

async function trashStat(){
  const root = $('#drv').value;
  const b = $('#ctrash');
  if (!root){ if (b){ b.disabled = true; b.textContent = '回收区（未选卡）'; } return {count: 0, size: 0}; }
  try{
    const j = await api('/api/empty_trash', {root});
    if (j.error) return {count: 0, size: 0};
    trashList = j.items || [];
    trashSel = new Set([...trashSel].filter(d => trashList.some(i => i.dest === d)));
    if (b){
      b.disabled = !j.count;
      b.textContent = j.count ? `回收区（${j.count} 个 / ${fmtSize(j.size)}）` : '回收区（空）';
    }
    trashRender();
    return j;
  }catch(e){ return {count: 0, size: 0}; }
}

function trashFold(){
  const el = $('#trbody');
  const open = el.style.display !== 'none';
  el.style.display = open ? 'none' : '';
  if (!open){
    trashStat();
    setTimeout(() => el.scrollIntoView({block: 'nearest'}), 30);
  }
}

function trashRender(){
  const box = $('#tlist');
  if (!trashList.length){
    box.innerHTML = '<div class="empty">回收区是空的。清理掉的目录会先放这里，确认不要了再彻底删除。</div>';
    trashBar(); return;
  }
  box.innerHTML = trashList.map(it => {
    const on = trashSel.has(it.dest);
    const name = it.rel ? it.rel.split('/').pop() : it.dest.split('/').pop();
    const up = it.rel ? (it.rel.split('/').slice(0, -1).join('/') || '（卡根）') : '（手工拖入，无原路径）';
    return `<div class="ditem">
      <input type="checkbox" ${on ? 'checked' : ''} onchange="trashPick(this)" data-dest="${esc(it.dest)}">
      <span class="nm" title="${esc(it.rel || it.dest)}">${esc(name)}</span>
      <span class="ar" title="${esc(it.desc)}">${esc(it.desc)}</span>
      <span class="al" style="width:64px">${it.files} 个</span>
      <span class="sz">${fmtSize(it.size)}</span>
      <span class="dr" title="${esc(it.rel || it.dest)}">${esc(up)}</span>
    </div>`;
  }).join('');
  trashBar();
}

function trashPick(el){ el.checked ? trashSel.add(el.dataset.dest) : trashSel.delete(el.dataset.dest); trashBar(); }
function trashAll(on){ trashSel = new Set(on ? trashList.map(i => i.dest) : []); trashRender(); }

function trashBar(){
  const n = trashSel.size;
  const sum = arr => arr.reduce((a, b) => a + b.size, 0);
  $('#tstat').textContent = trashList.length
    ? `${trashList.length} 个 · ${fmtSize(sum(trashList))}` : '空';
  const sel = trashList.filter(i => trashSel.has(i.dest));
  const r = $('#trestore'), p = $('#tpurge');
  if (r){ r.disabled = !n; r.textContent = n ? `恢复勾选（${n}）` : '恢复勾选'; }
  if (p){ p.disabled = !n; p.textContent = n ? `彻底删除勾选（${fmtSize(sum(sel))}）` : '彻底删除勾选'; }
}

async function trashLoad(){ await trashStat(); }

async function trashRestore(){
  const dests = [...trashSel];
  if (!dests.length) return toast('没有勾选');
  if (!confirm(`把勾选的 ${dests.length} 个目录按原路径搬回去？\n\n原位置已有同名目录的不覆盖，会留在回收区。`)) return;
  $('#trestore').disabled = true;
  try{
    const j = await api('/api/empty_restore', {root: $('#drv').value, dests});
    if (j.error) return toast(j.error);
    toast(`已恢复 ${j.restored.length} 个目录` +
      (j.conflicts.length ? `，${j.conflicts.length} 个未恢复` : '') +
      (j.left ? `，回收区还剩 ${j.left} 个` : '，回收区已清空'), 6000);
    trashSel = new Set();
    await cleanFind();
    await trashStat();
  } finally { trashBar(); }
}

async function trashPurge(){
  const dests = [...trashSel];
  if (!dests.length) return toast('没有勾选');
  const sz = trashList.filter(i => trashSel.has(i.dest)).reduce((a, b) => a + b.size, 0);
  if (!confirm(`彻底删除勾选的 ${dests.length} 个目录（${fmtSize(sz)}）？\n\n⚠️ 整棵目录直接从卡上删除，不进回收站、无法撤销。\n里面的封面、文档、种子会一起没。`)) return;
  $('#tpurge').disabled = true;
  try{
    const j = await api('/api/empty_purge', {root: $('#drv').value, dests});
    if (j.error) return toast(j.error);
    toast(`已删除 ${j.purged.length} 个目录，释放 ${fmtSize(j.bytes)}` +
      (j.errors.length ? `，${j.errors.length} 个失败` : '') +
      (j.left ? `，回收区还剩 ${j.left} 个` : '，回收区已清空'), 6000);
    trashSel = new Set();
    await loadIndex();
    await trashStat();
  } finally { trashBar(); }
}
// ---------------- 页6：歌词管理 ----------------
const LY_KIND = {same: '同目录', lrc: 'LRC 子目录', root: '根目录'};
let lyCur = null;      // 搜词弹层上下文
let lyMv = null;       // 移动/改名弹层上下文
let lyOrphanSel = new Set();   // 闲置歌词里勾选的 rel
let lyMatchCtx = null; // 匹配闲置歌词弹层上下文

function lyDirVal(){
  return ($('#lyDir').value || '').trim().replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
}
function lyStem(name){ return name.replace(/\.[^.]+$/, ''); }
function lyTargetPath(rel, where, ldir){
  const i = rel.lastIndexOf('/');
  const dir = i >= 0 ? rel.slice(0, i) : '';
  const stem = lyStem(rel.slice(i + 1));
  const pre = dir ? dir + '/' : '';
  if (where === 'same') return pre + stem + '.lrc';
  if (where === 'lrc')  return pre + 'LRC/' + stem + '.lrc';
  const ld = ldir || lyDirVal() || '.downpic';
  return ld + '/' + stem + '.lrc';
}
async function lyEnter(){
  if (!files.length) return;                 // 索引还没载入，保留占位说明
  if (!lyData || lyRoot !== ($('#drv').value || '')) await lyScan(true);
  else lyRender();
}
async function lyScan(silent){
  const root = $('#drv').value;
  if (!root) return toast('先选卡根目录');
  if (!files.length){ if (!silent) toast('先在页① 扫描 / 载入索引'); return; }
  $('#lyStat').textContent = '检测中…';
  const j = await api('/api/lyrics_scan', {root, lyric_dir: lyDirVal()});
  if (j.error){ $('#lyStat').textContent = '未检测'; return toast(j.error, 5000); }
  lyData = j; lyRoot = root;
  lyOrphanSel.clear();
  if (j.lyric_dir && !lyDirVal()) $('#lyDir').value = j.lyric_dir;
  lyRender();
  if (!silent){
    const c = j.kinds || {};
    toast(`检测完成：${j.lyric_count} 个歌词文件，${(c.same||0)+(c.lrc||0)+(c.root||0)} 首歌有词`
      + (j.orphans.length ? `，${j.orphans.length} 个没对上歌曲` : ''), 5000);
  }
}
function lyFiltered(){
  const mode = $('#lyFilter').value;
  if (mode === 'orphan') return (lyData.orphans || []).map(o => ({orphan: o}));
  const qs = ($('#lyQ').value || '').trim().toLowerCase().split(/\s+/).filter(Boolean);
  const m = lyData.matched || {};
  return files.filter(f => {
    const st = m[f.rel];
    if (mode === 'miss' && st) return false;
    if (mode === 'have' && !st) return false;
    if (!qs.length) return true;
    const t = f.tag || {};
    const s = (f.name + ' ' + f.dir + ' ' + (t.title||'') + ' ' + (t.artist||'') + ' ' + (t.album||'')).toLowerCase();
    return qs.every(q => s.includes(q));
  });
}
function lyRender(){
  const box = $('#lyList'), st = $('#lyStat'), hint = $('#lyHint');
  if (!lyData){
    box.innerHTML = '<div class="empty">先在页① 扫描 / 载入索引，再点「检测歌词」</div>';
    st.textContent = '未检测'; hint.textContent = '';
    lyOrphanBar();
    return;
  }
  if (lyRoot !== ($('#drv').value || '')){
    box.innerHTML = '<div class="empty">卡根目录变了，请重新「检测歌词」</div>';
    lyOrphanBar();
    return;
  }
  const c = lyData.kinds || {};
  const have = (c.same||0)+(c.lrc||0)+(c.root||0);
  st.textContent = `有词 ${have}/${files.length} · 同目录 ${c.same||0} · LRC ${c.lrc||0} · 根目录 ${c.root||0}`
    + (lyData.lyric_dir ? `（${lyData.lyric_dir}）` : '');
  const mode = $('#lyFilter').value;
  const arr = lyFiltered();
  hint.textContent = `${arr.length} 条`;
  if (!arr.length){
    box.innerHTML = `<div class="empty">${mode==='miss' ? '没有缺歌词的歌' : '没有匹配的条目'}</div>`;
    lyOrphanBar();
    return;
  }
  if (mode === 'orphan'){
    box.innerHTML = arr.slice(0, 800).map(({orphan: o}) => `
      <div class="lyrow${lyOrphanSel.has(o.p) ? ' on' : ''}">
        <input type="checkbox" class="lyck" data-p="${escA(o.p)}" ${lyOrphanSel.has(o.p) ? 'checked' : ''}
               onchange="lyOrphanToggle(this)">
        <span class="lnm" title="${escA(o.p)}">${esc(o.p.split('/').pop())}</span>
        <span class="lar"></span>
        <span class="lb none">没对上</span>
        <span class="lp" title="${escA(o.p)}">${esc(o.p)}</span>
        <span class="lact"><span class="dim2">${fmtSize(o.size || 0)}</span></span>
      </div>`).join('')
      + (arr.length > 800 ? '<div class="empty">仅显示前 800 条</div>' : '');
    lyOrphanBar();
    return;
  }
  const cap = 500, m = lyData.matched || {};
  box.innerHTML = arr.slice(0, cap).map(f => {
    const t = f.tag || {};
    const title = t.title || lyStem(f.name);
    const hit = m[f.rel];
    const k = hit ? hit.k : '';
    return `<div class="lyrow" data-rel="${escA(f.rel)}">
      <span class="lnm" title="${escA(f.rel)}">${esc(title)}</span>
      <span class="lar">${esc(t.artist || '')}</span>
      <span class="lb ${k || 'none'}">${hit ? (LY_KIND[k] || k) : '无歌词'}</span>
      <span class="lf" title="${escA(hit ? hit.p : '')}">${esc(hit ? hit.p.split('/').pop() : '')}</span>
      <span class="lact">
        <button class="ghost" data-rel="${escA(f.rel)}" onclick="lySearch(this.dataset.rel)">${hit ? '换词' : '搜词'}</button>
        ${hit ? `<button class="ghost" data-rel="${escA(f.rel)}" onclick="lyView(this.dataset.rel)">查看</button>
        <button class="ghost" data-rel="${escA(f.rel)}" onclick="lyMoveDialog(this.dataset.rel)">移动/改名</button>` : ''}
      </span>
    </div>`;
  }).join('') + (arr.length > cap ? `<div class="empty">仅显示前 ${cap} 条，用搜索或筛选缩小范围</div>` : '');
  lyOrphanBar();
}

/* 闲置歌词：多选 / 匹配到缺词歌曲 / 改后缀隐藏 */
function lyOrphanBar(){
  const bar = $('#lyOrphanBar');
  if (!bar) return;
  const show = $('#lyFilter').value === 'orphan' && !!lyData && lyRoot === ($('#drv').value || '');
  bar.style.display = show ? 'flex' : 'none';
  if (!show) return;
  const vis = [...document.querySelectorAll('#lyList .lyck')];
  const selVis = vis.filter(el => lyOrphanSel.has(el.dataset.p)).length;
  $('#lyOrphanCnt').textContent = `已选 ${lyOrphanSel.size} 个` + (vis.length ? ` / 当前 ${vis.length} 条` : '');
  const all = $('#lyOrphanAll');
  all.checked = vis.length > 0 && selVis === vis.length;
  all.indeterminate = selVis > 0 && selVis < vis.length;
  $('#lyOrphanGo').disabled = !lyOrphanSel.size;
  $('#lyOrphanHide').disabled = !lyOrphanSel.size;
}
function lyOrphanToggle(el){
  const p = el.dataset.p;
  if (el.checked) lyOrphanSel.add(p); else lyOrphanSel.delete(p);
  const row = el.closest('.lyrow');
  if (row) row.classList.toggle('on', el.checked);
  lyOrphanBar();
}
function lyOrphanAllToggle(on){
  document.querySelectorAll('#lyList .lyck').forEach(el => {
    if (on) lyOrphanSel.add(el.dataset.p); else lyOrphanSel.delete(el.dataset.p);
    el.checked = on;
    const row = el.closest('.lyrow');
    if (row) row.classList.toggle('on', on);
  });
  lyOrphanBar();
}
function lyMatchOpen(){
  const rels = [...lyOrphanSel];
  if (!rels.length) return toast('先勾选要匹配的闲置歌词');
  const ldir = (lyData && lyData.lyric_dir) || lyDirVal() || '.downpic';
  lyMatchCtx = {orphans: rels, items: []};
  openMask('匹配闲置歌词到缺词歌曲', `
    <div style="padding:12px;display:flex;flex-direction:column;gap:8px;min-width:min(760px,90vw)">
      <div class="dim2">已选 ${rels.length} 个闲置歌词。只配给<b>还没有歌词</b>的歌曲，纯音乐 / 伴奏跳过，已有歌词的同名歌曲不抢。</div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <span class="dim2">匹配到</span>
        <select id="lyMatchWhere" onchange="lyMatchDryRun()">
          <option value="same">同目录（跟歌曲放一起）</option>
          <option value="root">根歌词目录（${esc(ldir)}）</option>
        </select>
        <label style="display:flex;align-items:center;gap:5px;font-size:12px;cursor:pointer">
          <input type="checkbox" id="lyMatchHide" checked onchange="lyMatchDryRun()" style="accent-color:#4c8dff">
          没匹配上的改名为 .lrc.bak（不再显示）</label>
      </div>
      <div id="lyMatchSum" class="dim2">分析中…</div>
      <div id="lyMatchList" style="max-height:46vh;overflow:auto;border:1px solid var(--line);border-radius:6px;background:#12151c"></div>
      <div style="display:flex;gap:6px;justify-content:flex-end">
        <button class="ghost" onclick="closeMask()">取消</button>
        <button class="pri" id="lyMatchGo" disabled onclick="lyMatchApply()">执行</button>
      </div>
    </div>`);
  lyMatchDryRun();
}
async function lyMatchDryRun(){
  if (!lyMatchCtx) return;
  const box = $('#lyMatchList'), sum = $('#lyMatchSum'), go = $('#lyMatchGo');
  if (!box) return;
  box.innerHTML = '<div class="empty">分析中…</div>';
  go.disabled = true;
  const hide = $('#lyMatchHide').checked;
  const j = await api('/api/lyric_orphan_match', {
    root: $('#drv').value, orphans: lyMatchCtx.orphans,
    where: $('#lyMatchWhere').value, lyric_dir: (lyData && lyData.lyric_dir) || lyDirVal(),
    dry_run: true });
  if (j.error){ sum.textContent = j.error; box.innerHTML = `<div class="empty">${esc(j.error)}</div>`; return; }
  const items = lyMatchCtx.items = j.items || [];
  const ok = items.filter(x => x.status === 'match' && !x.exists);
  const bad = items.filter(x => x.status === 'match' && x.exists);
  const oc = items.filter(x => x.status === 'occupied');
  const no = items.filter(x => x.status === 'none');
  const unm = oc.length + no.length;
  const hideN = hide ? unm : 0;
  const nameOf = p => p.split('/').pop();
  box.innerHTML = items.map(x => {
    const src = `<span class="lf" title="${escA(x.from)}">${esc(nameOf(x.from))}</span>`;
    if (x.status === 'match'){
      return `<div class="lymrow">${src}<span class="lm ${x.exists ? 'no' : 'ok'}">${x.exists ? '目标已存在' : '匹配'}</span>
        <span class="lt" title="${escA(x.audio)}">→ ${esc(x.title)}${x.artist ? ' — ' + esc(x.artist) : ''}</span>
        <span class="lf" style="flex:none" title="${escA(x.to)}">${esc(x.to.split('/').pop())}</span></div>`;
    }
    const why = x.status === 'occupied' ? '对应歌曲已有歌词，不覆盖' : '没找到对应歌曲';
    return `<div class="lymrow">${src}<span class="lm no">${x.status === 'occupied' ? '已配词' : '未找到'}</span>
      <span class="lt">${why}${hide ? '；将改名为 .lrc.bak' : '；保留原样'}</span></div>`;
  }).join('');
  sum.textContent = `可匹配 ${ok.length} 个（移到 ${$('#lyMatchWhere').value === 'root' ? '根歌词目录' : '同目录'}）`
    + (bad.length ? ` · 目标已存在 ${bad.length} 个（会跳过，不隐藏）` : '')
    + ` · 已有歌词未动 ${oc.length} 个 · 找不到 ${no.length} 个`
    + (hideN ? ` → ${hideN} 个将改名隐藏` : '');
  const act = ok.length ? ok.length : 0;
  go.disabled = !(act + hideN);
  go.textContent = `执行${act || hideN ? `（移动 ${act}${hideN ? '，隐藏 ' + hideN : ''}）` : ''}`;
}
async function lyMatchApply(){
  if (!lyMatchCtx) return;
  const hide = $('#lyMatchHide').checked;
  // 按当前选项重新确认一遍，避免预览后改了选项却按旧计划执行
  const j = await api('/api/lyric_orphan_match', {
    root: $('#drv').value, orphans: lyMatchCtx.orphans,
    where: $('#lyMatchWhere').value, lyric_dir: (lyData && lyData.lyric_dir) || lyDirVal(),
    dry_run: false, hide_unmatched: hide });
  if (j.error) return toast(j.error, 5000);
  toast(`已移动 ${j.moved || 0} 个歌词` + (j.hidden ? `，隐藏 ${j.hidden} 个` : '')
    + (j.errors && j.errors.length ? `，${j.errors.length} 个失败：${j.errors[0].error}` : ''), 8000);
  closeMask(); lyMatchCtx = null; lyOrphanSel.clear(); lyData = null;
  await lyScan(true);
}
async function lyHideSel(){
  const rels = [...lyOrphanSel];
  if (!rels.length) return toast('先勾选要隐藏的闲置歌词');
  if (!confirm(`把选中的 ${rels.length} 个闲置歌词改名为 .lrc.bak？\n\n文件不会被删除，只是不再被当成歌词显示。`)) return;
  const j = await api('/api/lyric_hide', {root: $('#drv').value, paths: rels});
  if (j.error) return toast(j.error, 5000);
  toast(`已隐藏 ${(j.hidden || []).length} 个` + (j.errors && j.errors.length ? `，${j.errors.length} 个失败` : ''), 6000);
  lyOrphanSel.clear(); lyData = null;
  await lyScan(true);
}

/* ---------- 批量补齐缺词 ---------- */
let lyBatchCtx = null;   // {id, phase, items, sel:Set, where, lyric_dir, openPrev, skippedInstr}
const LYB_LABEL = {ok: ['有把握', 'ok'], suspect: ['存疑', 'mid'], none: ['无结果', 'no'], error: ['失败', 'no']};
function lyBatchOpen(){
  if (!files.length) return toast('先在页① 扫描 / 载入索引');
  // 有正在跑的任务 / 已有结果：直接回到那个视图（关窗不会停任务）
  if (lyBatchCtx && (lyBatchCtx.items || lyBatchCtx.phase === 'search' || lyBatchCtx.phase === 'enum')){
    openMask('批量补齐缺词', '<div id="lyBatchBody" style="min-width:min(880px,92vw)"></div>');
    lyBatchRender();
    return;
  }
  if (!lyData || lyRoot !== ($('#drv').value || '')) return toast('先点「检测歌词」，确认哪些歌缺词');
  const missN = files.filter(f => !lyData.matched[f.rel]).length;
  if (!missN) return toast('没有缺歌词的歌');
  const ldir = lyData.lyric_dir || lyDirVal() || '.downpic';
  openMask('批量补齐缺词', '<div id="lyBatchBody" style="min-width:min(880px,92vw)"></div>');
  $('#lyBatchBody').innerHTML = `
    <div style="padding:12px;display:flex;flex-direction:column;gap:8px">
      <div class="dim2">共 ${missN} 首缺词。逐首搜 酷狗 + 网易云，按 歌名/歌手/时长 挑最优候选；纯音乐 / 伴奏自动跳过。<br>
      「有把握」= 歌名歌手都对上且时长接近；「存疑」= 部分匹配 / 歌手不一致 / 时长差大，请人工过目再保存。</div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <span class="dim2">存到</span>
        <select id="lyBatchWhere">
          <option value="same">同目录同名（推荐）</option>
          <option value="lrc">同目录 LRC 子目录</option>
          <option value="root">根歌词目录（${esc(ldir)}）</option>
        </select>
        <span class="dim2">速度</span>
        <select id="lyBatchDelay">
          <option value="0.2">快（0.2 秒/首）</option>
          <option value="0.5" selected>标准（0.5 秒/首）</option>
          <option value="1">温和（1 秒/首，不易被限速）</option>
        </select>
        <span id="lyBatchEst" class="dim2"></span>
      </div>
      <div style="display:flex;gap:6px;justify-content:flex-end">
        <button class="ghost" onclick="closeMask()">取消</button>
        <button class="pri" onclick="lyBatchStart()">开始搜索（${missN} 首）</button>
      </div>
    </div>`;
  $('#lyBatchWhere').value = $('#lyWhere').value || 'same';
  const est = () => { $('#lyBatchEst').textContent =
    `预计 ${fmtDurLong(missN * (+$('#lyBatchDelay').value + 0.6))}（含网络耗时）`; };
  $('#lyBatchDelay').onchange = est; est();
}
async function lyBatchStart(){
  const j = await api('/api/lyric_batch_start', {root: $('#drv').value,
    where: $('#lyBatchWhere').value, lyric_dir: lyDirVal(),
    delay: +$('#lyBatchDelay').value});
  if (j.error) return toast(j.error, 5000);
  lyBatchCtx = {id: j.job, phase: 'search', items: null, sel: new Set(),
                where: $('#lyBatchWhere').value, openPrev: -1,
                lyric_dir: (lyData && lyData.lyric_dir) || lyDirVal()};
  lyBatchRender();
  lyBatchPoll();
}
async function lyBatchPoll(){
  if (!lyBatchCtx) return;
  const j = await api('/api/lyric_batch_status', {id: lyBatchCtx.id});
  if (j.error){ lyBatchCtx.phase = 'error'; lyBatchCtx.err = j.error; lyBatchRender(); return; }
  lyBatchCtx.phase = j.phase; lyBatchCtx.prog = j;
  if (j.phase === 'done' || j.phase === 'cancelled' || j.phase === 'error'){
    const r = await api('/api/lyric_batch_result', {id: lyBatchCtx.id});
    if (!r.error){
      lyBatchCtx.items = r.items || [];
      lyBatchCtx.skippedInstr = r.skipped_instr || 0;
      lyBatchCtx.sel = new Set(lyBatchCtx.items.filter(x => x.status === 'ok').map(x => x.rel));
    }
    lyBatchRender();
    return;
  }
  lyBatchRender();
  setTimeout(lyBatchPoll, 600);
}
function lyBatchRender(){
  const body = $('#lyBatchBody'), ctx = lyBatchCtx;
  if (!body || !ctx) return;      // 弹层已关 / 被别的弹层占用：只跑任务，不画界面
  if (!ctx.items){
    const j = ctx.prog || {done: 0, total: 0, current: '', elapsed: 0};
    const pct = j.total ? Math.round(j.done * 100 / j.total) : 0;
    const running = ctx.phase === 'search' || ctx.phase === 'enum';
    body.innerHTML = `
      <div style="padding:12px;display:flex;flex-direction:column;gap:8px">
        <div class="dim2">${ctx.phase === 'error' ? '任务出错：' + esc(ctx.err || j.error || '')
          : `搜索中 ${j.done}/${j.total} · ${pct}% · 已用 ${fmtT(j.elapsed || 0)}`}</div>
        <div style="height:18px;background:#0f1218;border:1px solid var(--line);border-radius:4px;position:relative;overflow:hidden">
          <div style="position:absolute;left:0;top:0;bottom:0;width:${Math.max(3, pct)}%;background:linear-gradient(90deg,#274a78,#4c8dff)"></div>
          <span style="position:relative;font-size:11px;line-height:18px;padding:0 8px;color:#dfe8ff">${esc(j.current || '')}</span>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:6px">
          ${running ? '<button class="ghost" onclick="lyBatchCancel()">停止（保留已完成部分）</button>' : ''}
          <button class="ghost" onclick="closeMask()">关窗（任务继续）</button>
        </div>
      </div>`;
    return;
  }
  const items = ctx.items;
  const cnt = k => items.filter(x => x.status === k).length;
  const ldir = ctx.lyric_dir || lyDirVal() || '.downpic';
  const destOf = rel => lyTargetPath(rel, ctx.where, ldir);
  const cap = 800, show = items.slice(0, cap);
  const sumTxt = `有把握 ${cnt('ok')} · 存疑 ${cnt('suspect')} · 无结果 ${cnt('none')} · 失败 ${cnt('error')}`
    + (ctx.skippedInstr ? ` · 跳过伴奏 ${ctx.skippedInstr}` : '')
    + (ctx.phase === 'cancelled' ? '（已提前停止）' : '');
  body.innerHTML = `
    <div style="padding:10px 12px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;border-bottom:1px solid var(--line)">
      <span class="dim2">${sumTxt}</span>
      <span style="flex:1"></span>
      <span class="dim2">存到</span>
      <select id="lyBatchWhere2" onchange="lyBatchWhereChange()">
        <option value="same">同目录同名</option>
        <option value="lrc">LRC 子目录</option>
        <option value="root">根歌词目录</option>
      </select>
      <label class="dim2" style="display:flex;gap:4px;align-items:center;cursor:pointer">
        <input type="checkbox" id="lyBatchOv" style="accent-color:#ff6b6b">覆盖已存在</label>
    </div>
    <div style="padding:6px 12px;display:flex;gap:6px;align-items:center;border-bottom:1px solid var(--line)">
      <button class="ghost" onclick="lyBatchSel('ok')">全选有把握</button>
      <button class="ghost" onclick="lyBatchSel('suspect')">全选存疑</button>
      <button class="ghost" onclick="lyBatchSel(null)">全不选</button>
      <span id="lyBatchSelCnt" class="dim2"></span>
      <span style="flex:1"></span>
      <button class="ghost" onclick="lyBatchReset()">重新开始</button>
      <button class="pri" id="lyBatchGo" onclick="lyBatchApply()">保存选中到卡上</button>
    </div>
    <div id="lyBatchList" style="max-height:44vh;overflow:auto">
      ${show.map((x, i) => lyBatchRow(x, i, destOf)).join('')}
      ${items.length > cap ? `<div class="empty">仅显示前 ${cap} 条；「全选」仍作用于全部 ${items.length} 条</div>` : ''}
    </div>`;
  $('#lyBatchWhere2').value = ctx.where;
  lyBatchCnt();
}
function lyBatchRow(x, i, destOf){
  const [label, cls] = LYB_LABEL[x.status] || ['?', 'no'];
  const can = x.status === 'ok' || x.status === 'suspect';
  const c = x.cand;
  const candTxt = c
    ? `${c.src === 'kugou' ? '酷狗' : '网易'} · ${c.title}${c.artist ? ' — ' + c.artist : ''}`
      + (x.dur && c.dur ? `（时长差 ${Math.abs(c.dur - x.dur)}s）` : '')
    : (x.error || x.why || '');
  return `<div class="lybrow">
    <input type="checkbox" ${can ? '' : 'disabled'} ${lyBatchCtx.sel.has(x.rel) ? 'checked' : ''}
      onchange="lyBatchToggle(${i},this.checked)">
    <span class="lnm" title="${escA(x.rel)}">${esc(x.title)}</span>
    <span class="lar">${esc(x.artist)}</span>
    <span class="lm ${cls}" title="${escA(x.why || x.error || '')}">${label}</span>
    <span class="lc" title="${escA(candTxt + ' → ' + destOf(x.rel))}">${esc(candTxt)}</span>
    ${x.chars ? `<button class="ghost" onclick="lyBatchPrev(${i})">预览</button>` : ''}
    ${can ? '' : `<button class="ghost" onclick="lyBatchManual(${i})" title="打开单曲搜词弹层手动找">手动搜</button>`}
  </div>` + (lyBatchCtx.openPrev === i
    ? `<div class="lybprev" id="lybprev${i}"><pre>载入中…</pre></div>` : '');
}
function lyBatchToggle(i, on){
  const x = lyBatchCtx.items[i]; if (!x) return;
  on ? lyBatchCtx.sel.add(x.rel) : lyBatchCtx.sel.delete(x.rel);
  lyBatchCnt();
}
function lyBatchCnt(){
  const n = lyBatchCtx.sel.size;
  const el = $('#lyBatchSelCnt'); if (el) el.textContent = `已选 ${n} 条`;
  const go = $('#lyBatchGo'); if (go){ go.disabled = !n; go.textContent = `保存选中到卡上 (${n})`; }
}
function lyBatchSel(kind){
  lyBatchCtx.sel = new Set(lyBatchCtx.items.filter(x => kind && x.status === kind).map(x => x.rel));
  lyBatchRender();
}
function lyBatchWhereChange(){
  lyBatchCtx.where = $('#lyBatchWhere2').value;
  lyBatchRender();
}
async function lyBatchPrev(i){
  const ctx = lyBatchCtx; if (!ctx || !ctx.items) return;
  ctx.openPrev = ctx.openPrev === i ? -1 : i;
  lyBatchRender();
  if (ctx.openPrev !== i) return;
  const x = ctx.items[i];
  const j = await api('/api/lyric_batch_text', {id: ctx.id, rel: x.rel});
  const box = document.querySelector('#lybprev' + i + ' pre');
  if (box) box.textContent = j.error ? j.error
    : (j.text || '').slice(0, 5000) + ((j.text || '').length > 5000 ? '\n…' : '');
}
function lyBatchManual(i){
  const x = lyBatchCtx.items[i]; if (!x) return;
  closeMask();
  lySearch(x.rel);
}
async function lyBatchCancel(){
  await api('/api/scan_cancel', {id: lyBatchCtx.id});
  toast('正在停止…', 1500);
}
function lyBatchReset(){ lyBatchCtx = null; lyBatchOpen(); }
async function lyBatchApply(){
  const ctx = lyBatchCtx; if (!ctx || !ctx.sel.size) return;
  const rels = [...ctx.sel];
  const ov = $('#lyBatchOv') && $('#lyBatchOv').checked;
  const whereTxt = ctx.where === 'root' ? '根歌词目录' : ctx.where === 'lrc' ? 'LRC 子目录' : '同目录同名';
  if (!confirm(`把 ${rels.length} 首的歌词存到「${whereTxt}」${ov ? '（已存在的覆盖）' : '（已存在的跳过）'}？`)) return;
  const j = await api('/api/lyric_batch_apply', {id: ctx.id, rels, where: ctx.where,
    lyric_dir: ctx.lyric_dir, overwrite: ov});
  if (j.error) return toast(j.error, 5000);
  const sk = (j.skipped || []).length, er = (j.errors || []).length;
  toast(`已保存 ${(j.saved || []).length} 个歌词` + (sk ? `，跳过 ${sk} 个（目标已存在/无正文）` : '')
    + (er ? `，失败 ${er} 个：${j.errors[0].error}` : ''), 8000);
  closeMask(); lyBatchCtx = null; lyData = null;
  await lyScan(true);
}

/* 在线搜词弹层 */
function lySearch(rel){
  const f = files.find(x => x.rel === rel);
  if (!f) return;
  const t = f.tag || {};
  lyCur = {rel, title: t.title || lyStem(f.name), artist: t.artist || '', dur: t.dur || 0,
           text: '', info: null, cands: []};
  const kw = (lyCur.title + ' ' + (t.artist || '')).trim();
  openMask('搜歌词：' + lyCur.title + (lyCur.artist ? ' — ' + lyCur.artist : ''), `
    <div style="padding:10px 12px;display:flex;gap:6px;align-items:center;border-bottom:1px solid var(--line)">
      <input id="lyKw" type="text" value="${escA(kw)}" style="flex:1;min-width:0"
             placeholder="搜索词：歌名 歌手" onkeydown="if(event.key==='Enter')lyDoSearch()">
      <button class="pri" onclick="lyDoSearch()">搜索</button>
    </div>
    <div id="lyCands" style="max-height:32vh;overflow:auto"><div class="empty">搜索中…</div></div>
    <div id="lyPrevWrap" style="display:none;border-top:1px solid var(--line)">
      <div style="padding:7px 12px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <span id="lyPrevInfo" class="dim2"></span>
        <span style="flex:1"></span>
        <span class="dim2">存到</span>
        <select id="lyModalWhere" onchange="lyUpdTarget()">
          <option value="same">同目录同名</option>
          <option value="lrc">同目录 LRC 子目录</option>
          <option value="root">根歌词目录</option>
        </select>
        <span id="lyTarget" class="dim2" style="max-width:300px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"></span>
        <button class="pri" onclick="lySaveCur()">保存到卡上</button>
      </div>
      <pre id="lyPrev" style="height:190px"></pre>
    </div>`);
  $('#lyModalWhere').value = $('#lyWhere').value || 'same';
  lyDoSearch();
}
async function lyDoSearch(){
  if (!lyCur) return;
  const kw = ($('#lyKw').value || '').trim();
  if (!kw) return toast('搜索词是空的');
  const box = $('#lyCands');
  box.innerHTML = '<div class="empty">搜索中…</div>';
  $('#lyPrevWrap').style.display = 'none'; lyCur.text = ''; lyCur.info = null;
  const j = await api('/api/lyric_search', {keyword: kw});
  if (j.error){ box.innerHTML = `<div class="empty">${esc(j.error)}</div>`; return; }
  const dur = lyCur.dur || 0;
  // 排序：歌名对上 > 歌手对上 > 时长接近；翻唱/伴奏/纯音乐往后放
  const norm = s => String(s || '').toLowerCase()
    .replace(/[（(【\[].*?[）)】\]]/g, '')
    .replace(/[\s\-_·・.,!?~～:：'"’“”]/g, '');
  const wantT = norm(lyCur.title), wantA = norm(lyCur.artist);
  const isKtv = s => /翻自|翻唱|伴奏|纯音乐|钢琴版|吉他版|cover|off\s*vocal|instrumental|karaoke|kara|インスト|カラオケ/i.test(s || '');
  const score = it => {
    const t = norm(it.title), a = norm(it.artist);
    const exact = t === wantT;
    const close = exact || (wantT && (t.includes(wantT) || (t && wantT.includes(t))));
    const artistHit = wantA && a && (a.includes(wantA) || wantA.includes(a));
    const dd = (dur && it.dur) ? Math.abs(it.dur - dur) : 9999;
    return (exact ? 0 : (close ? 1 : 2)) * 100000
      + (artistHit ? 0 : 1) * 20000
      + (isKtv(it.title) ? 5000 : 0)
      + Math.min(dd, 9999);
  };
  const arr = (j.items || []).map((it, i) => ({it, i, sc: score(it)}))
    .sort((a, b) => (a.sc - b.sc) || (a.i - b.i)).map(x => x.it);
  lyCur.cands = arr;
  if (!arr.length){
    const errs = Object.entries(j.errors || {}).map(([k, v]) => `${k}: ${v}`).join('；');
    box.innerHTML = `<div class="empty">没搜到${errs ? '（' + esc(errs) + '）' : ''}，换个关键词试试</div>`;
    return;
  }
  box.innerHTML = arr.map((it, i) => `
    <div class="mrow" data-i="${i}" onclick="lyPick(${i})">
      <span class="kindtag">${it.src === 'kugou' ? '酷狗' : '网易'}</span>
      <span class="nm">${esc(it.title)}</span>
      <span class="dr">${esc([it.artist, it.album].filter(Boolean).join(' · '))}</span>
      <span class="sz">${it.dur ? mmss(it.dur) : ''}</span>
    </div>`).join('');
}
async function lyPick(i){
  const it = (lyCur && lyCur.cands || [])[i];
  if (!it) return;
  document.querySelectorAll('#lyCands .mrow').forEach(el => {
    el.style.background = (+el.dataset.i === i) ? '#233050' : '';
  });
  const j = await api('/api/lyric_fetch', {src: it.src, id: it.id, dur: it.dur, alts: it.hashes || []});
  if (j.error) return toast(j.error, 5000);
  if (!lyCur) return;
  lyCur.text = j.text || ''; lyCur.info = it;
  $('#lyPrevWrap').style.display = '';
  $('#lyPrevInfo').textContent = `${it.src === 'kugou' ? '酷狗' : '网易云'} · ${it.title}`
    + `${it.artist ? ' — ' + it.artist : ''} · ${lyCur.text.length} 字`;
  $('#lyPrev').textContent = lyCur.text.slice(0, 5000) + (lyCur.text.length > 5000 ? '\n…' : '');
  lyUpdTarget();
}
function lyUpdTarget(){
  if (!lyCur) return;
  const w = ($('#lyModalWhere') || {}).value || 'same';
  if ($('#lyTarget')) $('#lyTarget').textContent = lyTargetPath(lyCur.rel, w, lyDirVal());
}
async function lySaveCur(){
  if (!lyCur || !lyCur.text) return toast('先选一条候选');
  const where = ($('#lyModalWhere') || {}).value || 'same';
  const path = lyTargetPath(lyCur.rel, where, lyDirVal());
  const root = $('#drv').value;
  let j = await api('/api/lyric_save', {root, path, text: lyCur.text});
  if (j.conflict){
    if (!confirm(`目标已存在：\n${j.path}\n\n覆盖它？`)) return;
    j = await api('/api/lyric_save', {root, path, text: lyCur.text, overwrite: true});
  }
  if (j.error) return toast(j.error, 5000);
  toast(`已保存歌词 → ${j.path}（${j.bytes} 字节）`, 6000);
  closeMask(); lyCur = null; lyData = null;
  await lyScan(true);
}

/* 查看 / 移动改名 */
async function lyView(rel){
  const hit = lyData && lyData.matched[rel];
  if (!hit) return;
  const j = await api('/api/lyric_read', {root: $('#drv').value, path: hit.p});
  if (j.error) return toast(j.error);
  openMask('歌词：' + hit.p.split('/').pop(), `
    <div style="padding:8px 12px;display:flex;gap:8px;align-items:center">
      <span class="dim2" style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(hit.p)} · ${j.size} 字节</span>
      <button class="ghost" id="lyViewMove">移动/改名</button>
    </div>
    <pre style="height:300px;border-top:1px solid var(--line)">${esc(j.text.slice(0, 8000))}</pre>`);
  const b = $('#lyViewMove');
  if (b) b.onclick = () => lyMoveDialog(rel);
}
function lyMoveDialog(rel){
  const hit = lyData && lyData.matched[rel];
  if (!hit) return;
  const cur = hit.p, curName = cur.split('/').pop();
  const ldir = lyData.lyric_dir || lyDirVal() || '.downpic';
  openMask('移动 / 改名歌词', `
    <div style="padding:12px;display:flex;flex-direction:column;gap:8px;min-width:min(520px,86vw)">
      <div class="dim2" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">当前：${esc(cur)}</div>
      <div style="display:flex;gap:6px;align-items:center"><span class="dim2" style="width:64px;flex:none">目标位置</span>
        <select id="lyMvWhere" onchange="lyMvUpd()" style="flex:1">
          <option value="same">同目录（跟歌曲放一起）</option>
          <option value="lrc">同目录 LRC 子目录</option>
          <option value="root">根歌词目录（${esc(ldir)}）</option>
          <option value="custom">自定义目录…</option>
        </select></div>
      <div id="lyMvCustomWrap" style="display:none;gap:6px;align-items:center"><span class="dim2" style="width:64px;flex:none">自定义</span>
        <input id="lyMvCustom" type="text" placeholder="相对卡根的目录，例如 other/LRC" style="flex:1" oninput="lyMvUpd()"></div>
      <div style="display:flex;gap:6px;align-items:center"><span class="dim2" style="width:64px;flex:none">文件名</span>
        <input id="lyMvName" type="text" value="${escA(curName)}" style="flex:1" oninput="lyMvUpd()"></div>
      <div class="dim2" id="lyMvPreview" style="word-break:break-all"></div>
      <div style="display:flex;gap:6px;justify-content:flex-end;padding-top:4px">
        <button class="ghost" onclick="closeMask()">取消</button>
        <button class="pri" onclick="lyDoMove()">移动</button>
      </div>
    </div>`);
  lyMv = {rel, src: cur};
  $('#lyMvWhere').value = 'same';
  lyMvUpd();
}
function lyMvDst(){
  if (!lyMv) return '';
  const rel = lyMv.rel, w = $('#lyMvWhere').value;
  let name = ($('#lyMvName').value || '').trim();
  if (!name) return '';
  if (!/\.lrc$/i.test(name)) name += '.lrc';
  const i = rel.lastIndexOf('/');
  const dir = i >= 0 ? rel.slice(0, i) : '';
  let d;
  if (w === 'same') d = dir;
  else if (w === 'lrc') d = (dir ? dir + '/' : '') + 'LRC';
  else if (w === 'root') d = (lyData && lyData.lyric_dir) || lyDirVal() || '.downpic';
  else d = ($('#lyMvCustom').value || '').replace(/\\/g, '/').replace(/^\/+|\/+$/g, '') || dir;
  return (d ? d + '/' : '') + name;
}
function lyMvUpd(){
  if (!lyMv) return;
  const w = $('#lyMvWhere').value;
  $('#lyMvCustomWrap').style.display = w === 'custom' ? 'flex' : 'none';
  const dst = lyMvDst();
  $('#lyMvPreview').textContent = dst ? `将变为：${dst}` + (dst === lyMv.src ? '（没有变化）' : '') : '文件名不能为空';
}
async function lyDoMove(){
  if (!lyMv) return;
  const to = lyMvDst();
  if (!to) return toast('文件名不能为空');
  if (to === lyMv.src) return toast('位置和名字都没变');
  const root = $('#drv').value;
  let j = await api('/api/lyric_move', {root, from: lyMv.src, to});
  if (j.conflict){
    if (!confirm(`目标已存在：\n${j.path}\n\n覆盖它？`)) return;
    j = await api('/api/lyric_move', {root, from: lyMv.src, to, overwrite: true});
  }
  if (j.error) return toast(j.error, 5000);
  toast(`已移动到 ${j.to}`, 5000);
  closeMask(); lyMv = null; lyData = null;
  await lyScan(true);
}
</script></body></html>
"""

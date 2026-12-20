/* 口播工作台 前端（原生 JS，不需要编译） */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const view = $("#view");

/* 线条图标（Lucide 风格，ISC 开源协议）。要新图标就到 lucide.dev 复制 path 进来 */
const ICONS = {
  plus: '<path d="M5 12h14"/><path d="M12 5v14"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  copy: '<rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  send: '<path d="M14.536 21.686a.5.5 0 0 0 .937-.024l6.5-19a.496.496 0 0 0-.635-.635l-19 6.5a.5.5 0 0 0-.024.937l7.93 3.18a2 2 0 0 1 1.112 1.11z"/><path d="m21.854 2.147-10.94 10.939"/>',
  alert: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  upload: '<path d="M12 3v12"/><path d="m17 8-5-5-5 5"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>',
  film: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M7 3v18"/><path d="M3 7.5h4"/><path d="M3 12h18"/><path d="M3 16.5h4"/><path d="M17 3v18"/><path d="M17 7.5h4"/><path d="M17 16.5h4"/>',
  mic: '<path d="M12 19v3"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><rect x="9" y="2" width="6" height="13" rx="3"/>',
  user: '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
};
const ico = (name, cls = "ic") => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;

let STATE = null;
let filter = { q: "", view: "" };

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error) throw new Error(j.error || "出错了，请再试一次");
  return j;
}
let toastTimer = null;
function toast(msg, ms = 2600) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), ms);
}
const lsGet = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, v); } catch {} };

/* ---------------------------------------------------------------- 新版本提醒 */
const UPD_KEY = "koubostudio.updateDismissed";
function upgradeHint(up) {
  return up.install_kind === "installer"
    ? "下载新的安装包，双击覆盖安装就行，数据和设置不会丢。"
    : "下载新版 ZIP，解压后把里面的文件复制到现在的程序文件夹里覆盖（data 文件夹不用动）。";
}
function updateBanner() {
  const up = STATE.update || {};
  if (!up.newer || lsGet(UPD_KEY) === up.latest) return "";
  return `<div class="banner info" id="updBanner"><div><b>有新版本 v${esc(up.latest)}</b>（你在用 v${esc(up.current)}）。
    <div class="small" style="margin-top:4px">${esc(upgradeHint(up))}</div></div>
    <span class="spacer"></span><button class="btn sm ghost" id="updLater">这个版本先不提醒</button>
    <a class="btn sm primary" href="${esc(up.url)}" target="_blank" rel="noopener">去下载 →</a></div>`;
}
document.addEventListener("click", (e) => {
  if (e.target.closest("#updLater")) { lsSet(UPD_KEY, STATE.update?.latest || ""); $("#updBanner")?.remove(); }
});
function paintFoot() {
  const up = STATE.update || {};
  $("#sideStatus").innerHTML = `就绪 · v${esc(STATE.version)}` + (up.newer ? ` · <a href="#/settings">有新版本 v${esc(up.latest)}</a>` : "");
}

/* ---------------------------------------------------------------- 新手引导（开始使用）
   第一次打开直接进这一页。每一步写清「做什么、在哪做」，做完自动打勾；全部完成后可以关掉。
   换成你的应用时只改 GUIDE：done(STATE) 返回这一步算不算做完，body() 是没做完时显示的说明和按钮。
   步骤控制在 2 到 4 步，只放「不做就用不起来」的事（配置、添加第一条、看到第一个结果）。 */
const GUIDE = {
  intro: "3 步上手，大约 2 分钟。选题和视频都只存在你自己的电脑上。",
  finish: "以后直接从「选题仓库」开始。",
  steps: [
    { k: "media", title: "确认视频存在哪",
      body: () => { const m = STATE.media; return `<p class="muted">录好的素材和剪好的成片都会放在这个文件夹里，每个选题一个子文件夹。视频很占地方，建议放在空间大的盘。</p>
        <div class="instr">${esc(m.path)}${m.ok ? `　·　还剩 ${m.free_gb} GB` : ""}</div>
        ${m.ok ? "" : `<p class="bad-t">${esc(m.error)}</p>`}
        <div class="row"><button class="btn primary" id="mediaOk" ${m.ok ? "" : "disabled"}>就放这里</button><a class="btn" href="#/settings">换个位置</a></div>`; },
      doneBody: () => `<p class="muted">视频放在 ${esc(STATE.media.path)}。</p>`,
      done: (S) => S.settings.media_confirmed },
    { k: "add", title: "存进第一个选题",
      body: () => `<p class="muted">到「选题仓库」，在输入框里写一句你想讲的话题，按回车。不用想清楚，先存着。</p>
        <a class="btn primary" href="#/home">去存一个 →</a>`,
      doneBody: () => `<p class="muted">仓库里已经有 ${STATE.stats.total} 个选题了。</p>`,
      done: (S) => S.stats.total > 0 },
    { k: "send", title: "派第一张单给 Claude",
      body: () => `<p class="muted">点开一个选题，写一两句想法，点「让 Claude 先问我几个问题」。工作台会给你一句话，复制粘贴到 Claude 的对话框里。它会把问题交回工作台，你答完，它再写脚本。</p>
        <p class="muted small">之后每一关都是这样：工作台派单 → Claude 干活 → 你确认 → 下一关。</p>
        <a class="btn" href="#/home">去选题仓库 →</a>`,
      doneBody: () => `<p class="muted">已经派出过单了。</p>`,
      done: (S) => S.stats.started > 0 },
  ],
};
const guideSteps = () => GUIDE.steps.map((s) => ({ ...s, ok: !!s.done(STATE) }));
const guideActive = () => !STATE.settings.welcome_done;
let guideKey = "";
function paintGuideNav() {
  const ns = $("#navStart"); ns.hidden = !guideActive();
  if (ns.hidden) return;
  const left = guideSteps().filter((s) => !s.ok).length;
  $("#navStartN").hidden = !left; $("#navStartN").textContent = left;
}
function renderStart() {
  const steps = guideSteps(), n = steps.length, doneN = steps.filter((s) => s.ok).length;
  guideKey = steps.map((s) => +s.ok).join("");
  view.innerHTML = `
    ${updateBanner()}
    <div class="head"><div><h1>开始使用</h1><div class="muted">${esc(GUIDE.intro)}</div></div>
      <span class="spacer"></span><span class="chip count">已完成 ${doneN} / ${n}</span></div>
    ${doneN === n ? `<div class="card ob-finish"><div class="es-art">${ico("check", "es-ic")}</div><div style="flex:1"><h2>都弄好了</h2>
      <p class="muted">${esc(GUIDE.finish)}</p></div><button class="btn primary" id="obClose">关掉新手引导</button></div>` : ""}
    ${steps.map((s, i) => `
      <section class="card ob-step ${s.ok ? "done" : ""}">
        <div class="ob-num">${s.ok ? ico("check") : i + 1}</div>
        <div class="ob-body"><h2>${esc(s.title)}</h2>${s.ok && s.doneBody ? s.doneBody() : s.body()}</div>
      </section>`).join("")}
    ${doneN === n ? "" : `<p class="small muted" style="text-align:center;margin-top:18px">已经会用了？<button class="btn sm ghost" id="obClose">跳过新手引导</button></p>`}`;
  if ($("#mediaOk")) $("#mediaOk").onclick = async () => { await api("/api/settings", { media_confirmed: true }); await refresh(); };
  $("#obClose").onclick = async () => { await api("/api/settings", { welcome_done: true }); await refresh(); location.hash = "#/home"; route(); };
}

/* ---------------------------------------------------------------- 语音输入
   每个能打字的大输入框下面都有一个「语音输入」按钮。
   Windows 上：直接弹出系统自带的语音输入（后台替用户按 Win + H），字由系统打进光标所在的框里，停一会儿自动保存。
   Mac 上，或者面板没弹出来时：用浏览器自带的语音识别，点一下开始说，再点一下停。 */
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
const WIN_H = "也可以点一下输入框，按 Win + H，用 Windows 自带的语音输入。";
let voice = null;   // 正在听的那一次：{ rec, ta, btn, tip, base }
const dictating = () => !!voice;
function stopVoice() { if (voice) { try { voice.rec.stop(); } catch {} } }
function endVoice(msg) {
  if (!voice) return;
  const { ta, btn, tip } = voice; voice = null;
  btn.classList.remove("on"); btn.querySelector("span").textContent = "语音输入"; btn.setAttribute("aria-pressed", "false");
  tip.textContent = msg || "";
  ta.dispatchEvent(new Event("input", { bubbles: true }));
  if (typeof ta.onblur === "function") ta.onblur({ target: ta });   // 说完就保存，不用再点别处
}
/* 弹出 Windows 的语音输入。面板是对着光标打字的，所以要先把光标放进框里 */
async function winVoice(ta, btn, tip) {
  if (document.activeElement !== ta) { ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length); }
  if (!ta.dataset.autosave) {
    ta.dataset.autosave = "1";
    let timer = null;
    ta.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => { if (ta.isConnected && typeof ta.onblur === "function") ta.onblur({ target: ta }); }, 1500); });
  }
  try { await api("/api/voice-typing", {}); tip.textContent = "Windows 语音输入已弹出（在屏幕下方），直接说就行。再点一下按钮就停。"; }
  catch { startVoice(ta, btn, tip); }
}
function startVoice(ta, btn, tip) {
  if (voice) { const same = voice.ta === ta; stopVoice(); if (same) return; }
  if (!SR) { tip.textContent = "这个浏览器不支持语音输入，请用 Edge 或 Chrome 打开工作台。" + WIN_H; return; }
  const rec = new SR();
  rec.lang = "zh-CN"; rec.continuous = true; rec.interimResults = true;
  const head = ta.value && !/[\s，。！？、\n]$/.test(ta.value) ? ta.value + "，" : ta.value;
  voice = { rec, ta, btn, tip, base: head };
  let finalText = "";
  rec.onstart = () => { btn.classList.add("on"); btn.querySelector("span").textContent = "正在听，点一下停"; btn.setAttribute("aria-pressed", "true"); tip.textContent = "说吧，我在听…"; };
  rec.onresult = (e) => {
    let interim = "";
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal) finalText += r[0].transcript; else interim += r[0].transcript;
    }
    if (!voice) return;
    ta.value = voice.base + finalText + interim;
    ta.scrollTop = ta.scrollHeight;
  };
  rec.onerror = (e) => {
    const why = {
      "not-allowed": "浏览器没允许用麦克风。点地址栏左边的小图标，把「麦克风」改成允许，再点一次。",
      "service-not-allowed": "浏览器没允许用麦克风。点地址栏左边的小图标，把「麦克风」改成允许，再点一次。",
      "audio-capture": "没找到麦克风。看看麦克风有没有插好、有没有被别的软件占用。",
      "network": "连不上语音识别服务（Chrome 在国内经常这样）。换成 Edge 浏览器打开工作台试试。" + WIN_H,
      "no-speech": "没听到声音。离麦克风近一点，再点一次。",
    }[e.error];
    if (e.error !== "aborted") voice && (voice.err = why || "语音输入出了点问题，再点一次试试。" + WIN_H);
  };
  rec.onend = () => { if (voice && voice.rec === rec) { if (voice) ta.value = voice.base + finalText; endVoice(voice.err || (finalText ? "已写进去并保存。说错的地方直接改字就行。" : "")); } };
  try { ta.focus(); rec.start(); }
  catch { voice = null; tip.textContent = "没能打开语音输入，再点一次试试。" + WIN_H; }
}
/* 给页面里每个可以写字的大输入框配一个按钮（只读的不配，已经配过的不重复配） */
function addMics(root = view) {
  $$("textarea", root).forEach((ta) => {
    if (ta.readOnly || ta.dataset.mic) return;
    ta.dataset.mic = "1";
    const row = document.createElement("div"); row.className = "mic-row";
    row.innerHTML = `<button type="button" class="btn sm mic" aria-pressed="false">${ico("mic")}<span>语音输入</span></button><span class="small muted" aria-live="polite"></span>`;
    ta.insertAdjacentElement("afterend", row);
    const btn = row.firstChild, tip = row.lastChild;
    btn.onmousedown = (e) => e.preventDefault();   // 点按钮时光标留在输入框里，不然系统的语音输入会自己停掉
    btn.onclick = (e) => { e.preventDefault(); e.stopPropagation(); (STATE && STATE.win_voice && !voice ? winVoice : startVoice)(ta, btn, tip); };
  });
}
window.addEventListener("hashchange", stopVoice);

/* ---------------------------------------------------------------- 通用：关卡、状态、小工具 */
const STAGES = [["idea", "选题"], ["script", "脚本"], ["record", "录制"], ["edit", "剪辑"], ["publish", "分发"]];
const STAGE_FULL = { idea: "选题", script: "拍剪脚本", record: "录制", edit: "ChatCut 剪辑", publish: "分发", done: "已发布" };
const stageIdx = (s) => (s === "done" ? STAGES.length : STAGES.findIndex((x) => x[0] === s));
function statusOf(t) {
  if (t.stage === "done" && (t.recap || {}).problem) return { k: "bad", text: "复盘卡住了，需要你帮忙" };
  if (t.stage === "done" && t.recap_job) return { k: "info", text: "等 Claude 接单 · 复盘" };
  if (t.stage === "done") return { k: "ok", text: "已发布" };
  if (t.status === "problem") return { k: "bad", text: "卡住了，需要你帮忙" };
  if (t.status === "claude") return { k: "info", text: t.stage === "idea" ? "等 Claude 来提问" : "等 Claude 接单 · " + STAGE_FULL[t.stage] };
  if (t.stage === "idea" && t.status === "review") return { k: "warn", text: "Claude 问了你几个问题" };
  if (t.stage === "script" && phaseOf(t) === "proof" && t.status === "claude") return { k: "info", text: "等 Claude 通读定稿" };
  if (t.stage === "script" && phaseOf(t) === "final" && t.status === "review") return { k: "warn", text: "定稿好了，等你最后确认" };
  if (t.status === "review") return { k: "warn", text: { script: "脚本等你确认", record: "素材等你确认", edit: "成片等你确认", publish: "文案等你确认" }[t.stage] || "等你确认" };
  return { k: "todo", text: { idea: "写下想法，让 Claude 先问你", record: "等你录视频" }[t.stage] || "等你处理" };
}
const stepper = (t, big) => `<ol class="steps${big ? " big" : ""}" aria-label="进度：${esc(STAGE_FULL[t.stage])}">${STAGES.map(([k, n], i) => {
  const cur = stageIdx(t.stage);
  return `<li class="${i < cur ? "past" : i === cur ? "now " + statusOf(t).k : ""}"><i>${i < cur ? ico("check") : i + 1}</i><span>${n}</span></li>`;
}).join("")}</ol>`;
const fmtSize = (n) => (n >= 1024 ** 3 ? (n / 1024 ** 3).toFixed(1) + " GB" : Math.max(1, Math.round(n / 1024 ** 2)) + " MB");
const fmtTime = (ts) => new Date(ts * 1000).toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
function ago(ts) {
  const s = Date.now() / 1000 - ts;
  if (s < 90) return "刚刚"; if (s < 3600) return Math.round(s / 60) + " 分钟前";
  if (s < 86400) return Math.round(s / 3600) + " 小时前"; return Math.round(s / 86400) + " 天前";
}
async function copyText(text, okMsg = "已复制，去 Claude 里粘贴") {
  try { await navigator.clipboard.writeText(text); toast(okMsg); }
  catch { prompt("没能自动复制，请手动复制：", text); }
}
/* 极简 Markdown：标题、列表、加粗、引用。脚本是 Claude 写的 Markdown */
function md(src) {
  const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
  let out = "", list = "";
  const close = () => { if (list) { out += `</${list}>`; list = ""; } };
  for (const raw of String(src || "").split(/\r?\n/)) {
    const line = raw.trimEnd(); let m;
    if (!line.trim()) { close(); continue; }
    if ((m = line.match(/^(#{1,4})\s+(.*)/))) { close(); const n = Math.min(m[1].length + 2, 5); out += `<h${n}>${inline(m[2])}</h${n}>`; }
    else if ((m = line.match(/^\s*[-*]\s+(.*)/))) { if (list !== "ul") { close(); out += "<ul>"; list = "ul"; } out += `<li>${inline(m[1])}</li>`; }
    else if ((m = line.match(/^\s*\d+[.、)]\s*(.*)/))) { if (list !== "ol") { close(); out += "<ol>"; list = "ol"; } out += `<li>${inline(m[1])}</li>`; }
    else if ((m = line.match(/^>\s?(.*)/))) { close(); out += `<blockquote>${inline(m[1])}</blockquote>`; }
    else if (/^-{3,}$/.test(line.trim())) { close(); out += "<hr>"; }
    else { close(); out += `<p>${inline(line)}</p>`; }
  }
  close(); return out;
}

/* ---------------------------------------------------------------- 首页：选题仓库 */
function cardsHtml(items) {
  if (!items.length) return `<div class="card empty-state"><div class="es-art">${ico("inbox", "es-ic")}</div>
    <h3>${filter.q || filter.view ? "没有符合条件的选题" : "选题仓库还是空的"}</h3>
    <p class="muted">${filter.q || filter.view ? "换个关键词，或者切回「全部」看看。" : "想到什么想讲的，在上面写一句标题，按回车就存进来了。先存着，哪天想做再点进去。"}</p></div>`;
  return `<div class="tgrid">${items.map((t, i) => { const s = statusOf(t); return `
    <a class="card tcard" href="#/topic/${t.id}" style="--i:${i}">
      <div class="tcard-top"><span class="st ${s.k}">${esc(s.text)}</span><span class="small muted">${ago(t.updated_at)}</span></div>
      <h3>${esc(t.title)}</h3>
      <p class="muted small clamp">${esc(t.idea || "还没写想法")}</p>
      ${stepper(t)}
    </a>`; }).join("")}</div>`;
}
async function loadRows() {
  const p = new URLSearchParams();
  if (filter.q) p.set("q", filter.q);
  if (filter.view) p.set("view", filter.view);
  const box = $("#rows"); if (!box) return;
  const html = cardsHtml(await api("/api/topics?" + p));
  if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
}
const DUE_TEXT = { d2: "发出去满一天了，该看第一次数据", d7: "发出去满七天了，该看最终数据" };
function dueBanner() {
  return (STATE.recap_due || []).map((d) => `<a class="banner warn" href="#/topic/${d.id}"><div><b>${DUE_TEXT[d.due]}</b><div class="small" style="margin-top:2px">${esc(d.title)}</div></div><span class="spacer"></span><span class="small">去看看 →</span></a>`).join("");
}
function claudeBanner() {
  const n = STATE.stats.claude;
  if (!n) return dueBanner();
  return dueBanner() + `<div class="banner info"><div><b>有 ${n} 张单在等 Claude 接</b><div class="small" style="margin-top:2px">复制下面这句话，粘贴到 Claude 的对话框里，它会一张一张做完交回来。</div></div>
    <span class="spacer"></span><button class="btn sm primary" id="copyAll">${ico("copy")}复制给 Claude</button></div>`;
}
async function renderHome() {
  const st = STATE.stats;
  view.innerHTML = `
    ${updateBanner()}
    <div class="head"><div><h1>选题仓库</h1><div class="muted">想到就存，想做就点进去：脚本 → 录制 → 剪辑 → 分发，每一关你点了确认才往下走</div></div></div>
    <div id="cb">${claudeBanner()}</div>
    <div class="tiles">
      <div class="tile"><b id="nMe">${st.me + st.problem}</b><span>等你处理</span></div>
      <div class="tile"><b id="nClaude">${st.claude}</b><span>等 Claude 接单</span></div>
      <div class="tile"><b id="nDone">${st.done}</b><span>已发布</span></div>
      <div class="tile"><b id="nTotal">${st.total}</b><span>全部选题</span></div>
    </div>
    <form class="add-row" id="addForm">
      <input class="search" id="addTitle" placeholder="记一个新选题，比如：为什么你的口播没人看完…" aria-label="新选题" maxlength="120">
      <button class="btn primary">${ico("plus")}存进仓库</button>
    </form>
    <div class="toolbar">
      <input class="search" id="q" placeholder="搜索选题…" aria-label="搜索" value="${esc(filter.q)}">
      <div class="seg" id="seg">${[["", "全部"], ["me", "等我处理"], ["claude", "Claude 在做"], ["done", "已发布"]].map(([v, t]) => `<button data-v="${v}" class="${filter.view === v ? "on" : ""}">${t}</button>`).join("")}</div>
    </div>
    <div id="rows"></div>`;
  $("#addForm").onsubmit = async (e) => {
    e.preventDefault();
    try { const t = await api("/api/topics", { title: $("#addTitle").value }); $("#addTitle").value = ""; await refresh(); location.hash = "#/topic/" + t.id; }
    catch (err) { toast(err.message); }
  };
  let qTimer = null;
  $("#q").oninput = (e) => { clearTimeout(qTimer); qTimer = setTimeout(() => { filter.q = e.target.value.trim(); loadRows(); }, 200); };
  $("#seg").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; filter.view = b.dataset.v; $$("#seg button").forEach((x) => x.classList.toggle("on", x === b)); loadRows(); };
  view.onclick = (e) => { if (e.target.closest("#copyAll")) copyText(`请处理口播工作台里派给你的单。先读 ${STATE.base}/api/claude/next 看有哪些，照着里面的说明一张一张做，做完交回工作台。`); };
  loadRows();
}

/* ---------------------------------------------------------------- 选题详情：一关一关往下走 */
let TOPIC = null, topicKey = "", editingScript = false;
const topicSig = (t) => [t.stage, t.status, phaseOf(t), t.interview.length, t.script.length, Object.values(t.files).map((a) => a.map((f) => f.name + f.size).join(",")).join("/"), t.events.length, t.recap_job, t.recap_due, JSON.stringify(t.recap || {}).length, JSON.stringify(t.critique || {})].join("|");
const typing = () => { const a = document.activeElement; return a && /^(TEXTAREA|INPUT)$/.test(a.tagName) && a.type !== "checkbox" && a.value; };

function dispatchCard(t, what, sub) {
  return `<section class="card stage-card">
    <div class="sc-head"><div class="idle-ic info">${ico("send")}</div><div><h2>已经派单：${what}</h2>
      <p class="muted">${sub || "复制下面这句话，粘贴到 Claude 的对话框里。它做完会把结果交回这里，这一页会自己更新。"}</p></div></div>
    <div class="instr" id="instr">${esc(t.instruction)}</div>
    <div class="row"><button class="btn primary" data-do="copy">${ico("copy")}复制给 Claude</button>
      <span class="small muted">Claude 接单后，下面的「经过」里会出现一条「接单了」。</span></div>
  </section>`;
}
function problemCard(t) {
  return `<section class="card stage-card problem">
    <div class="sc-head"><div class="idle-ic bad">${ico("alert")}</div><div><h2>卡住了，需要你帮忙</h2>
      <p class="muted">Claude 在「${STAGE_FULL[t.stage]}」这一步遇到了问题：</p></div></div>
    <div class="quote">${md(t.problem)}</div>
    <div class="field"><label for="fb">处理好了？给 Claude 留句话（可以不写）</label>
      <textarea id="fb" rows="2" placeholder="比如：ChatCut 已经登录好了，继续吧"></textarea></div>
    <div class="row"><button class="btn primary" data-do="resolve">处理好了，让 Claude 继续</button></div>
  </section>`;
}
const fbBox = (label, ph) => `<details class="fb"><summary>${label}</summary>
  <textarea id="fb" rows="3" placeholder="${ph}"></textarea>
  <div class="row"><button class="btn" data-do="redo">把意见派给 Claude</button></div></details>`;

const CR_LEVEL = { must: ["建议必改", "bad"], should: ["值得改", "warn"], nice: ["可改可不改", ""] };
function criticBox(t) {
  const cr = t.critique || {}, items = cr.items || [];
  if (!cr.at) return `<div class="cr">
      <h3>发之前，请审核员看一遍</h3>
      <p class="muted">一个没参与剪辑的审核员会像观众一样把成片从头看到尾，告诉你哪一秒还能更好、具体怎么改。它只提意见，改不改由你定。</p>
      <div class="row"><button class="btn primary" data-do="send_critic">${ico("send")}请审核员提意见</button>
        <button class="btn" data-do="approve_edit">不审了，直接确认成片</button></div></div>`;
  const n = items.filter((x) => x.pick).length;
  return `<div class="cr">
      <h3>审核员的意见</h3>
      <div class="quote">${md(cr.verdict || "")}</div>
      ${(cr.good || []).length ? `<p class="small muted cr-good">做得好、别动的：${cr.good.map(esc).join("；")}</p>` : ""}
      ${items.length ? `<p class="small muted">想改哪条就勾哪条，只有勾上的会派给 Claude 改。</p>
        <div class="cr-list">${items.map((x) => `<label class="cr-item"><input type="checkbox" data-critic="${x.id}" ${x.pick ? "checked" : ""}>
          <div><div class="row cr-meta"><span class="st ${CR_LEVEL[x.level][1]}">${CR_LEVEL[x.level][0]}</span>${x.at ? `<span class="small muted">${esc(x.at)}</span>` : ""}</div>
            <div>${esc(x.problem)}</div><div class="cr-fix"><b>怎么改：</b>${esc(x.fix)}</div></div></label>`).join("")}</div>`
        : `<p class="muted">审核员没有挑出要改的地方。</p>`}
      <div class="row" style="margin-top:16px">${n
        ? `<button class="btn primary" data-do="critic_redo">${ico("send")}把勾选的 ${n} 条派给 Claude 改</button><button class="btn" data-do="approve_edit">不改了，确认成片</button>`
        : `<button class="btn primary" data-do="approve_edit">${ico("check")}确认成片，去写文案</button>`}
        <button class="btn sm ghost" data-do="send_critic">再审一遍</button></div></div>`;
}

function platChecks(t) {
  return `<div class="row plats">${Object.entries(STATE.platforms).map(([k, n]) => `<label class="check"><input type="checkbox" data-plat="${k}" ${t.platforms.includes(k) ? "checked" : ""}> ${n}</label>`).join("")}</div>`;
}
function finalRel(t) {
  const f = (t.edit_result || {}).final_file || "", base = t.folder || "";
  if (f && base && f.toLowerCase().startsWith(base.toLowerCase())) return f.slice(base.length).replace(/\\/g, "/").replace(/^\//, "");
  const last = t.files["成片"].slice(-1)[0];
  return last ? last.rel : "";
}
const player = (t, rel) => (rel ? `<video class="player" controls preload="metadata" src="/api/topics/${t.id}/media?f=${encodeURIComponent(rel)}"></video>` : `<div class="quote muted">成片不在这个选题的文件夹里，没法在这里播放。点「打开成片文件夹」看看。</div>`);

function filesHtml(t) {
  const fs = t.files["素材"];
  if (!fs.length) return "";
  return `<div class="flist">${fs.map((f) => `<div class="frow">${ico(f.kind === "video" ? "film" : "mic")}<b>${esc(f.name)}</b><span class="small muted">${fmtSize(f.size)}</span></div>`).join("")}</div>`;
}
/* 右上角的「视频文件」：素材 / 初剪 / 成片三个文件夹，点文件名就用电脑上的播放器打开 */
const FOLDERS = [["素材", "录下来的"], ["初剪", "剪到一半的"], ["成片", "最终成品"]];
let fileTab = "";
function filesBox(t) {
  const late = ["edit", "publish", "done"].includes(t.stage) && (t.files["成片"] || []).length;   // 剪完以后，先看成片
  const tab = FOLDERS.some(([k]) => k === fileTab) ? fileTab : late ? "成片" : (FOLDERS.find(([k]) => (t.files[k] || []).length) || FOLDERS[0])[0];
  const fs = t.files[tab] || [];
  const canPick = !!(t.edit_result || {}).final_file && ((t.stage === "edit" && t.status === "review") || t.stage === "publish"), cur = canPick ? finalRel(t) : "";
  return `<aside class="card fbox" aria-label="视频文件">
    <div class="fbox-head"><h2>视频文件</h2><button class="btn sm ghost" data-do="open" data-sub="${tab}">打开文件夹</button></div>
    <div class="seg" role="tablist">${FOLDERS.map(([k, tip]) => `<button role="tab" aria-selected="${k === tab}" class="${k === tab ? "on" : ""}" data-do="ftab" data-k="${k}" title="${tip}">${k}<span class="n">${(t.files[k] || []).length}</span></button>`).join("")}</div>
    ${fs.length ? `<div class="flist">${fs.map((f) => `<div class="frow-w"><button class="frow" data-do="openfile" data-rel="${esc(f.rel)}" title="点一下，用电脑打开 ${esc(f.name)}">${ico(f.kind === "video" ? "film" : "mic")}<b>${esc(f.name)}</b><span class="small muted">${fmtSize(f.size)}</span></button>${
        !canPick || tab !== "成片" || f.kind !== "video" ? "" : f.rel === cur ? `<span class="st ok" title="确认、审核、发布用的都是这一版">要发的</span>` : `<button class="btn sm ghost" data-do="set_final" data-rel="${esc(f.rel)}" title="改成发 ${esc(f.name)}">换成这版</button>`}</div>`).join("")}</div>
      ${canPick && tab === "成片" && fs.filter((f) => f.kind === "video").length > 1 ? `<p class="small muted fbox-empty">标着「要发的」那一版会拿去发布。想换，点另一版后面的「换成这版」。</p>` : ""}`
      : `<p class="small muted fbox-empty">${{ 素材: "还没有。录好的视频、录屏放进「素材」文件夹，这里就会出现。", 初剪: "还没有。剪到一半想留一版，就存到「初剪」文件夹。", 成片: "还没有。剪好导出的最终视频会放在这里。" }[tab]}</p>`}
  </aside>`;
}
function copyForm(t, readonly) {
  return t.platforms.map((p) => { const c = (t.publish || {})[p] || {}; const done = !!c.published_at; return `
    <div class="plat" data-p="${p}">
      <div class="row"><h3>${esc(STATE.platforms[p])}</h3>${done ? `<span class="st ok">已发布</span>${c.url ? `<a class="small" href="${esc(c.url)}" target="_blank" rel="noopener">看作品 →</a>` : ""}` : readonly ? `<span class="st info">等发布</span>` : ""}</div>
      ${p === "x" ? "" : `<div class="field"><label for="t-${p}">${p === "shipinhao" ? "短标题（6–16 个字）" : "标题"}</label><input id="t-${p}" data-k="title" value="${esc(c.title || "")}" ${readonly ? "readonly" : ""}></div>`}
      <div class="field"><label for="b-${p}">正文</label><textarea id="b-${p}" data-k="body" rows="${p === "xiaohongshu" ? 6 : 3}" ${readonly ? "readonly" : ""}>${esc(c.body || "")}</textarea></div>
      <div class="field"><label for="g-${p}">话题标签</label><input id="g-${p}" data-k="tags" value="${esc(c.tags || "")}" ${readonly ? "readonly" : ""}></div>
    </div>`; }).join("");
}
const platEdit = (t) => `<details class="fb"><summary>加一个平台，或者去掉一个</summary>
  <div class="field"><label>这条准备发到</label>${platChecks(t)}</div>
  <p class="small muted">新加的平台还没有文案：Claude 会先补写，你确认后再发。已经发过的平台不受影响。</p></details>`;
const readCopy = () => Object.fromEntries($$(".plat").map((el) => [el.dataset.p, Object.fromEntries($$("[data-k]", el).map((i) => [i.dataset.k, i.value]))]));

/* ---------------------------------------------------------------- 脚本：逐段选择题
   Claude 交来的脚本是「开头 + 若干段」，每段几个写法。一次只看一段：改字、选一个，自动跳到下一段；全选完通读一遍再确认。 */
const LETTERS = "ABCD";
let partIdx = null;   // 现在看的是第几段；等于段数时是「全文」
const partsOf = (t) => (t.script_parts && t.script_parts.parts) || [];
const phaseOf = (t) => (t.script_parts && t.script_parts.phase) || "";
const SKIP = -1;   // 这一段不要
const pickLabel = (p) => (p.pick === SKIP ? "不要" : LETTERS[p.pick]);
function chooserHtml(t) {
  const parts = partsOf(t), n = parts.length;
  if (partIdx === null || partIdx > n) { const f = parts.findIndex((p) => p.pick == null); partIdx = f < 0 ? n : f; }
  const pickedN = parts.filter((p) => p.pick != null).length;
  const dots = `<div class="pdots" role="tablist" aria-label="脚本的每一段">${parts.map((p, i) => `<button data-do="goto" data-i="${i}" role="tab" aria-selected="${i === partIdx}" title="${esc(p.title)}" class="${i === partIdx ? "on" : ""} ${p.pick === SKIP ? "skip" : p.pick != null ? "ok" : ""}">${p.pick === SKIP ? "–" : p.pick != null ? LETTERS[p.pick] : i + 1}</button>`).join("")}<button data-do="goto" data-i="${n}" role="tab" aria-selected="${partIdx === n}" class="sum ${partIdx === n ? "on" : ""}">全文</button></div>`;
  if (partIdx >= n) {
    const notes = (t.script_parts.notes || "").trim();
    return `<section class="card stage-card" id="chooser">
      <div class="row"><h2 style="margin:0">${pickedN === n ? "都定好了，通读一遍" : `还有 ${n - pickedN} 段没定`}</h2><span class="spacer"></span><span class="chip count">已定 ${pickedN} / ${n}</span></div>
      ${dots}
      <p class="muted">${pickedN === n ? "从头读一遍，大意对不对。哪段想换，点「改」回去重选。错别字、标点、衔接不用你操心：确认后 Claude 会通读一遍把关，再告诉你它打算怎么剪。" : "没定的段先按 A 显示。点「去选」把它们定下来（选一个，或者点「这段不要」），才能确认。"}</p>
      ${parts.map((p, i) => { if (p.pick === SKIP) return `<div class="sumrow skipped"><div class="row"><b>${esc(p.title)}</b><span class="st">这段不要</span><span class="spacer"></span><button class="btn sm ghost" data-do="goto" data-i="${i}">改</button></div></div>`;
        const o = p.options[p.pick ?? 0]; return `<div class="sumrow ${p.pick == null ? "todo" : ""}">
        <div class="row"><b>${esc(p.title)}</b>${p.pick != null ? `<span class="st ok">选了 ${LETTERS[p.pick]}</span>` : `<span class="st warn">还没选</span>`}<span class="spacer"></span><button class="btn sm ghost" data-do="goto" data-i="${i}">${p.pick != null ? "改" : "去选"}</button></div>
        <p class="pre">${esc(o.text)}</p>
        ${o.shoot || o.edit ? `<div class="small muted">${o.shoot ? `拍：${esc(o.shoot)}` : ""}${o.shoot && o.edit ? "　" : ""}${o.edit ? `剪：${esc(o.edit)}` : ""}</div>` : ""}</div>`; }).join("")}
      ${notes ? `<details class="fb"><summary>Claude 的自审，和需要你确认的地方</summary><div class="md" style="margin-top:10px">${md(notes)}</div></details>` : ""}
      <div class="row" style="margin-top:16px"><button class="btn primary" data-do="approve_script" ${pickedN === n ? "" : "disabled"}>${ico("send")}就这样，请 Claude 通读定稿</button></div>
      ${fbBox("哪些写法都不满意？让 Claude 重写", "比如：第 3 段几个写法都太长；整体再口语一点；收尾换个说法")}
    </section>`;
  }
  const p = parts[partIdx];
  return `<section class="card stage-card" id="chooser">
    <div class="row"><h2 style="margin:0">${esc(p.title)}</h2><span class="spacer"></span><span class="chip count">第 ${partIdx + 1} / ${n} 段</span></div>
    ${dots}
    <p class="muted">挑一个最像你会说的。每个写法都可以直接改字（也可以点语音输入），改完点下面的「选 A」「选 B」，自动跳到下一段。</p>
    ${p.options.map((o, k) => `<div class="opt ${p.pick === k ? "picked" : ""}">
      <div class="opt-head"><span class="letter">${LETTERS[k]}</span>${o.why ? `<span class="small muted">${esc(o.why)}</span>` : ""}<span class="spacer"></span>${p.pick === k ? `<span class="st ok">已选</span>` : ""}</div>
      <textarea data-opt="${k}" rows="3" aria-label="写法 ${LETTERS[k]}">${esc(o.text)}</textarea>
      ${o.shoot || o.edit ? `<div class="small muted hints">${o.shoot ? `<span><b>拍</b> ${esc(o.shoot)}</span>` : ""}${o.edit ? `<span><b>剪</b> ${esc(o.edit)}</span>` : ""}</div>` : ""}
      <div class="row"><button class="btn ${p.pick === k || (p.pick == null && k === 0) ? "primary" : ""}" data-do="pick" data-k="${k}">${ico("check")}选 ${LETTERS[k]}</button></div>
    </div>`).join("")}
    <div class="row" style="margin-top:14px">
      <button class="btn sm ghost" data-do="goto" data-i="${partIdx - 1}" ${partIdx ? "" : "disabled"}>← 上一段</button>
      ${/互动引导/.test(p.title) ? "" : `<button class="btn sm ${p.pick === SKIP ? "" : "ghost"}" data-do="pick" data-k="${SKIP}">${p.pick === SKIP ? "已定：这段不要" : "这段不要，跳过"}</button>`}
      <span class="spacer"></span><button class="btn sm ghost" data-do="goto" data-i="${partIdx + 1}">${partIdx + 1 < n ? "等会儿再选 →" : "看全文 →"}</button></div>
  </section>`;
}

function stageHtml(t) {
  const { stage: st, status: ss } = t;
  if (st !== "done" && ss === "problem") return problemCard(t);
  if (st === "idea" && ss === "claude") return dispatchCard(t, "请 Claude 先问你几个问题", "复制下面这句话，粘贴到 Claude 的对话框里。它会看你写的想法，然后把想问你的问题交回这里，你在这一页回答。");
  if (st === "idea" && ss === "review" && t.interview.length) { const left = t.interview.filter((x) => !(x.a || "").trim()).length; return `<section class="card stage-card">
      <h2>动笔之前，Claude 想先问你几个问题</h2>
      <p class="muted">像跟朋友聊天一样答就行，想到什么写什么，不用组织语言。答得越具体（当时的事、原话、数字），稿子越像你。不想答的可以空着。</p>
      ${t.interview.map((x, i) => `<div class="qa"><label for="ans${i}"><span class="qn">${i + 1}</span>${esc(x.q)}</label>
        ${x.why ? `<div class="hint">${esc(x.why)}</div>` : ""}
        <textarea id="ans${i}" data-ans="${i}" rows="3" placeholder="写在这里…">${esc(x.a || "")}</textarea></div>`).join("")}
      <div class="row" style="margin-top:6px"><button class="btn primary" data-do="send_script">${ico("send")}答完了，生成拍剪脚本</button>
        <button class="btn" data-do="send_interview">再多问我几个</button><span class="small muted" id="saved">${left ? `还有 ${left} 个没答` : "都答了"}</span></div>
      <details class="fb"><summary>补充几句想法，或者改一下发布平台</summary>
        <textarea id="idea" rows="4" placeholder="问题没问到、但你想讲的，写在这里">${esc(t.idea)}</textarea>
        <div class="field"><label>这条准备发到</label>${platChecks(t)}</div></details>
    </section>`; }
  if (st === "idea") return `<section class="card stage-card">
      <h2>先说说你的想法</h2>
      <p class="muted">写一两句就够：想讲什么。剩下的不用你自己想，Claude 会先来问你几个问题（为什么想做、解决谁的什么麻烦、有什么亲身经历），问清楚了再动笔。</p>
      <div class="field"><textarea id="idea" rows="5" placeholder="比如：我做了一个帮人找 AI 短剧的小工具，想介绍一下。">${esc(t.idea)}</textarea></div>
      <div class="field"><label>这条准备发到</label>${platChecks(t)}</div>
      <div class="row"><button class="btn primary" data-do="send_interview">${ico("send")}让 Claude 先问我几个问题</button>
        <button class="btn ghost" data-do="send_script">想法已经写得很全了，直接写脚本</button><span class="small muted" id="saved"></span></div>
    </section>`;
  if (st === "script" && ss === "claude" && phaseOf(t) === "proof") return dispatchCard(t, "请 Claude 通读定稿，告诉你它打算怎么剪", "复制下面这句话，粘贴到 Claude。它会把你选出来的全文从头读一遍，查错别字、标点和衔接，列出改了哪里，再写一份剪辑方案（画面、字幕、BGM、音效）。交回来你再确认一次。");
  if (st === "script" && ss === "claude") return dispatchCard(t, "写拍剪脚本");
  if (st === "script" && partsOf(t).length && phaseOf(t) !== "final") return chooserHtml(t);
  if (st === "script" && phaseOf(t) === "final") return `<section class="card stage-card">
      <div class="row"><h2 style="margin:0">定稿好了，最后看一遍</h2><span class="spacer"></span><button class="btn sm" data-do="toggle_edit">${editingScript ? "看排版好的" : "自己改几个字"}</button></div>
      <p class="muted">Claude 把你选的全文通读了一遍。先看「改了哪些地方」同不同意，再看「剪辑方案」是不是你想要的样子。都行就确认，去录制。</p>
      ${editingScript ? `<div class="field"><textarea id="scriptEdit" rows="26" class="mono">${esc(t.script)}</textarea></div>` : `<div class="md">${md(t.script)}</div>`}
      <div class="row" style="margin-top:16px"><button class="btn primary" data-do="approve_script">${ico("check")}确认定稿，去录制</button><button class="btn" data-do="reselect">回去重新选几段</button></div>
      ${fbBox("稿子或剪辑方案想调整？告诉 Claude", "比如：第 2 处不要改，用我原来的说法；BGM 想要更轻快的；音效太多了，只留转场")}
    </section>`;
  if (st === "script") return `<section class="card stage-card">
      <div class="row"><h2 style="margin:0">脚本写好了，你看看</h2><span class="spacer"></span><button class="btn sm" data-do="toggle_edit">${editingScript ? "看排版好的" : "自己改几个字"}</button></div>
      <p class="muted">满意就确认，进入录制。不满意就把意见告诉 Claude，让它再改。</p>
      ${editingScript ? `<div class="field"><textarea id="scriptEdit" rows="22" class="mono">${esc(t.script)}</textarea></div>` : `<div class="md">${md(t.script)}</div>`}
      <div class="row" style="margin-top:16px"><button class="btn primary" data-do="approve_script">${ico("check")}确认脚本，去录制</button></div>
      ${fbBox("不太满意？让 Claude 改一改", "比如：开头不够狠；第二段太书面了，说人话；整体压到 60 秒")}
    </section>`;
  if (st === "record" && ss === "claude") return dispatchCard(t, "用数字分身和你的声音生成视频", "复制下面这句话，粘贴到 Claude。生成要花 ChatCut 积分，Claude 会先告诉你大概多少、等你同意再开始。") +
      `<div class="row" style="margin-top:12px"><button class="btn sm ghost" data-do="cancel_avatar">算了，我自己录</button></div>`;
  if (st === "record") return `<section class="card stage-card">
      <h2>照着脚本录，录完拖进来</h2>
      <p class="muted">说错了不用从头来：停一下，把那一句重说一遍就行，剪辑时会自动留下最后一遍。</p>
      <div class="drop" id="drop" tabindex="0" role="button" aria-label="选择或拖入视频">
        ${ico("upload", "es-ic")}<b>把录好的视频拖到这里</b><span class="small muted">或者点一下选文件。会存到 ${esc(t.folder_path)}\\素材</span>
        <div class="bar" id="upBar" hidden><i style="width:0"></i></div><span class="small" id="upText"></span>
      </div>
      <input type="file" id="pick" accept="video/*,audio/*" multiple hidden>
      ${filesHtml(t)}
      <div class="row" style="margin-top:16px">
        <button class="btn primary" data-do="approve_record" ${t.files["素材"].length ? "" : "disabled"}>${ico("check")}素材齐了，派给 Claude 剪辑</button>
        <button class="btn" data-do="open" data-sub="素材">打开素材文件夹</button>
      </div>
      <div class="alt"><div><b>今天不想出镜？</b><div class="small muted">让你的数字分身用你自己的声音，照着脚本把这条讲出来。第一次用需要先准备一段你本人的口播视频和录音。</div></div>
        <button class="btn" data-do="send_avatar">${ico("user")}用数字分身生成</button></div>
      <details class="fb"><summary>对剪辑有特别要求？（可以不写）</summary><textarea id="fb" rows="3" placeholder="比如：节奏快一点；字幕用大字；第三段我说了两遍，用第二遍"></textarea></details>
    </section>`;
  if (st === "edit" && ss === "claude" && (t.critique || {}).job) return dispatchCard(t, "请审核员看成片", "复制下面这句话，粘贴到 Claude 的对话框里。它会请一个没参与剪辑的审核员把成片从头看一遍，意见会一条一条列在这里。审核员只提意见，不会动你的片子。") +
      `<div class="row" style="margin-top:8px"><button class="btn sm ghost" data-do="cancel_critic">不等审核了，回到成片</button></div>`;
  if (st === "edit" && ss === "claude") return dispatchCard(t, "用 ChatCut 剪辑", "复制下面这句话，粘贴到 Claude 的对话框里。剪辑要几分钟到十几分钟，剪好的成片会出现在这里等你看。");
  if (st === "edit") { const r = t.edit_result || {}; return `<section class="card stage-card">
      <h2>成片剪好了，你看看</h2>
      <div class="pv">${player(t, finalRel(t))}
        <div><div class="md">${md(r.summary || "Claude 没留说明。")}</div>
          <div class="row" style="margin-top:12px">${r.chatcut_url ? `<a class="btn sm" href="${esc(r.chatcut_url)}" target="_blank" rel="noopener">在 ChatCut 里打开 →</a>` : ""}
            <button class="btn sm" data-do="open" data-sub="成片">打开成片文件夹</button></div></div></div>
      ${criticBox(t)}
      ${fbBox("自己有想改的地方？让 Claude 再剪", "比如：0:12 那句删掉；结尾太突然，加一句收尾；字幕挡脸了，往下放")}
    </section>`; }
  if (st === "publish" && ss === "claude" && !t.publish_go) return dispatchCard(t, "写各平台文案");
  if (st === "publish" && ss === "claude") return dispatchCard(t, "发布到各平台", "复制下面这句话，粘贴到 Claude。它会用你登录好的浏览器去发，每个平台点「发布」之前都会先问你一声。") +
      `<section class="card" style="margin-top:16px"><h2>发布进度</h2>${copyForm(t, true)}
       <div class="row" style="margin-top:8px"><button class="btn sm ghost" data-do="mark_done">我已经自己发完了，直接标记为已发布</button></div>${platEdit(t)}</section>`;
  if (st === "publish") return `<section class="card stage-card">
      <h2>文案写好了，你看看</h2>
      <p class="muted">可以直接在这里改字。确认后，Claude 会去各平台发布，每个平台点「发布」前还会再问你一次。</p>
      ${finalRel(t) ? `<p class="small muted">要发的成片是 <b>${esc(finalRel(t).split("/").pop())}</b>。想换一版，在右上角「视频文件 → 成片」里点那一版后面的「换成这版」。</p>` : ""}
      ${copyForm(t)}
      <div class="row" style="margin-top:16px"><button class="btn primary" data-do="approve_publish">${ico("send")}确认文案，开始发布</button></div>
      ${fbBox("整体不满意？让 Claude 重写", "比如：小红书那条太像广告；标题再口语一点")}
      ${platEdit(t)}
    </section>`;
  return recapHtml(t) + `<details class="card fold"><summary><h2>成片和各平台文案</h2></summary>
      <div class="pv" style="margin-top:14px">${player(t, finalRel(t))}<div>${copyForm(t, true)}</div></div></details>`;
}
/* 发布之后的复盘：看数据、回评论。只看抖音和小红书 */
const RECAP_JOB = { stats: "去看数据", comments: "读评论、起草回复", send: "发评论回复" };
const sendable = (rc) => (rc.comments || []).filter((c) => c.send && (c.reply || "").trim() && !c.sent_at);
function statsHtml(t, rc) {
  const snaps = (rc.stats || []).slice(-3);
  if (!snaps.length) return `<p class="muted">还没看过数据。发出去一天后看一次、七天后再看一次就够了：Claude 去后台把数字读回来，告诉你哪里好、哪里差、下一条改什么。</p>`;
  const last = snaps[snaps.length - 1];
  return t.recap_plats.filter((p) => snaps.some((s) => s.platforms[p])).map((p) => `
    <h3 class="rc-h">${esc(STATE.platforms[p])}</h3>
    <div class="rc-scroll"><table class="rc-table"><thead><tr><th scope="col">指标</th>${snaps.map((s) => `<th scope="col">${fmtTime(s.at)}</th>`).join("")}</tr></thead>
      <tbody>${STATE.metrics[p].filter((k) => snaps.some((s) => (s.platforms[p] || {})[k] != null)).map((k) => `<tr><th scope="row">${k}</th>${snaps.map((s) => `<td>${esc((s.platforms[p] || {})[k] ?? "—")}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`).join("") +
    `<h3 class="rc-h">Claude 的复盘 <span class="small muted">${fmtTime(last.at)}</span></h3><div class="quote md">${md(last.summary)}</div>`;
}
function commentsHtml(t, rc) {
  const cs = rc.comments || [];
  if (!cs.length) return `<p class="muted">${rc.comments_at ? `上次看是 ${fmtTime(rc.comments_at)}，还没有评论。` : "还没读过评论。Claude 会把评论读回来，每条先替你起草一个回复，你改好、勾上，它才去发。"}</p>`;
  return cs.slice().reverse().map((c) => `<div class="rc-c" data-cid="${c.id}">
      <div class="row"><span class="st todo">${esc(STATE.platforms[c.platform])}</span><b>${esc(c.author || "观众")}</b>
        ${c.sent_at ? `<span class="st ok">已回复 · ${fmtTime(c.sent_at)}</span>` : ""}<span class="spacer"></span>
        ${c.topic ? `<a class="small" href="#/topic/${c.topic}">已存成选题 #${c.topic} →</a>` : `<button class="btn sm ghost" data-do="comment_topic" data-id="${c.id}">存成选题</button>`}</div>
      <p class="pre rc-text">${esc(c.text)}</p>
      ${c.sent_at ? `<p class="pre small muted">你回的：${esc(c.reply)}</p>` : `<label class="small muted" for="rp-${c.id}">回复（可以直接改）</label>
        <textarea id="rp-${c.id}" data-reply="${c.id}" rows="2" placeholder="不想回就空着">${esc(c.reply || "")}</textarea>
        <label class="check small"><input type="checkbox" data-send="${c.id}" ${c.send ? "checked" : ""}> 发这条回复</label>`}
    </div>`).join("");
}
function recapHtml(t) {
  const rc = t.recap || {}, n = sendable(rc).length;
  if (!t.recap_plats.length) return `<section class="card stage-card"><h2>这条已经发布了</h2><p class="muted">复盘现在只看抖音和小红书，这条没发到这两个平台。</p></section>`;
  if (rc.problem) return `<section class="card stage-card problem">
    <div class="sc-head"><div class="idle-ic bad">${ico("alert")}</div><div><h2>复盘卡住了，需要你帮忙</h2><p class="muted">Claude 在「${RECAP_JOB[rc.stuck] || "复盘"}」的时候遇到了问题：</p></div></div>
    <div class="quote">${md(rc.problem)}</div>
    <div class="field"><label for="fb">处理好了？给 Claude 留句话（可以不写）</label><textarea id="fb" rows="2" placeholder="比如：抖音已经重新登录好了，继续吧"></textarea></div>
    <div class="row"><button class="btn primary" data-do="recap_resume">处理好了，让 Claude 继续</button><button class="btn ghost" data-do="recap_cancel">先不做了</button></div></section>`;
  if (t.recap_job) return dispatchCard(t, "复盘 · " + RECAP_JOB[t.recap_job], t.recap_job === "send" ? "复制下面这句话，粘贴到 Claude。它只发你勾选的那几条，回复的字不会改。" : "复制下面这句话，粘贴到 Claude。它会用你登录好的浏览器去后台看，看完把结果交回这里。") +
    `<div class="row" style="margin:-4px 0 16px"><button class="btn sm ghost" data-do="recap_cancel">先不做了，取消这张单</button></div>`;
  const due = t.recap_due, noStats = !(rc.stats || []).length;
  const main = due || (!n && noStats) ? "stats" : n ? "send" : "";
  return `<section class="card stage-card">
      <h2>这条已经发布了，接下来看效果</h2>
      <p class="muted">${t.live_at * 1000 > Date.now() ? `定时在 ${fmtTime(t.live_at)} 发出去。` : `${ago(t.live_at)}发出去的。`}发出去头一两个小时回评论最管用；一天后、七天后各看一次数据。</p>
      ${due ? `<div class="banner warn" style="margin:14px 0 0"><div><b>${DUE_TEXT[due]}</b></div><span class="spacer"></span><button class="btn sm ghost" data-do="recap_skip">这次不看了</button></div>` : ""}
      <div class="rc-sec"><div class="row"><h2>数据</h2><span class="spacer"></span><button class="btn sm ${main === "stats" ? "primary" : ""}" data-do="recap_stats">${ico("send")}${noStats ? "让 Claude 去看数据" : "再看一次数据"}</button></div>${statsHtml(t, rc)}</div>
      <div class="rc-sec"><div class="row"><h2>评论</h2><span class="spacer"></span><button class="btn sm" data-do="recap_comments">${(rc.comments || []).length ? "再读一次新评论" : "让 Claude 去读评论"}</button></div>
        ${commentsHtml(t, rc)}
        ${(rc.comments || []).some((c) => !c.sent_at) ? `<div class="row" style="margin-top:14px"><button class="btn ${main === "send" ? "primary" : ""}" data-do="recap_send" id="sendBtn">${ico("send")}<span>${n ? `确认这 ${n} 条，让 Claude 去回复` : "勾上要回的评论，再让 Claude 去回复"}</span></button>
          <span class="small muted" id="rcSaved">回复是用你的名义发的：只发打了勾的，字照你改好的发。</span></div>` : ""}</div>
    </section>`;
}
function paintTopic() {
  const t = TOPIC; topicKey = topicSig(t);
  const showScript = t.script && !["idea", "script"].includes(t.stage) || (t.stage === "script" && t.status !== "review" && t.script);
  view.innerHTML = `
    <a class="back small" href="#/home">← 选题仓库</a>
    <div class="head thead" style="margin-top:8px"><div style="min-width:0;flex:1"><h1 id="tTitle" contenteditable="plaintext-only" spellcheck="false" aria-label="选题标题">${esc(t.title)}</h1>
      <div class="muted">#${t.id} · ${fmtTime(t.created_at)} 记下 · 视频放在 ${esc(t.folder_path)}</div></div>${filesBox(t)}</div>
    <div class="card steps-card">${stepper(t, true)}</div>
    ${stageHtml(t)}
    ${showScript ? `<details class="card fold" ${t.stage === "record" ? "open" : ""}><summary><h2>拍剪脚本</h2></summary><div class="md">${md(t.script)}</div></details>` : ""}
    ${t.stage !== "idea" && t.interview.length ? `<details class="card fold"><summary><h2>访谈：Claude 问，你答</h2></summary>${t.interview.map((x) => `<div class="qa ro"><b>${esc(x.q)}</b><p class="pre">${esc((x.a || "").trim() || "（没答）")}</p></div>`).join("")}</details>` : ""}
    ${t.stage !== "idea" && t.idea ? `<details class="card fold"><summary><h2>最初的想法</h2></summary><p class="pre">${esc(t.idea)}</p></details>` : ""}
    <details class="card fold" open><summary><h2>经过</h2></summary>
      <div class="tl">${t.events.map((e) => `<div class="tl-row ${e.who}"><span class="small muted">${fmtTime(e.at)}</span><b>${{ me: "你", claude: "Claude", app: "工作台" }[e.who] || e.who}</b><span>${esc(e.text)}</span></div>`).join("")}</div></details>
    <div class="row" style="margin-top:18px">
      ${t.stage !== "idea" ? `<button class="btn sm ghost" data-do="back">退回上一关</button>` : ""}
      <span class="spacer"></span><button class="btn sm ghost danger" data-do="delete">删除这个选题</button></div>`;
  bindTopic(); addMics();
}
async function topicAct(action, extra = {}) {
  try { await api(`/api/topics/${TOPIC.id}/action`, { action, ...extra }); await loadTopic(true); refresh(); }
  catch (err) { toast(err.message, 4500); }
}
function bindTopic() {
  const t = TOPIC, save = (body) => api(`/api/topics/${t.id}/save`, body);
  $("#tTitle").onblur = async (e) => { const v = e.target.textContent.trim(); if (v && v !== t.title) { await save({ title: v }); t.title = v; toast("标题改好了"); } else e.target.textContent = t.title; };
  $("#tTitle").onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); e.target.blur(); } };
  if ($("#idea")) $("#idea").onblur = async (e) => { if (e.target.value !== t.idea) { await save({ idea: e.target.value }); t.idea = e.target.value; $("#saved").textContent = "想法已保存"; } };
  const answers = () => $$("[data-ans]").map((x) => x.value);
  $$("[data-ans]").forEach((a) => (a.onblur = async () => {
    const i = +a.dataset.ans; if (a.value === (t.interview[i].a || "")) return;
    await save({ answers: answers() }); t.interview[i].a = a.value;
    const left = answers().filter((v) => !v.trim()).length; $("#saved").textContent = "已保存 · " + (left ? `还有 ${left} 个没答` : "都答了");
  }));
  $$("[data-plat]").forEach((c) => (c.onchange = async () => {
    const plats = $$("[data-plat]").filter((x) => x.checked).map((x) => x.dataset.plat);
    try { await save({ platforms: plats }); t.platforms = plats; if (t.stage === "publish") { await loadTopic(true); refresh(); } } catch (err) { toast(err.message); c.checked = true; }
  }));
  const replies = () => $$("[data-reply]").map((x) => ({ id: +x.dataset.reply, reply: x.value, send: $(`[data-send="${x.dataset.reply}"]`).checked }));
  const saveReplies = async () => {
    const rows = replies(); await save({ comments: rows });
    rows.forEach((r) => Object.assign((t.recap.comments || []).find((c) => c.id === r.id) || {}, r));
    const n = sendable(t.recap).length, lab = $("#sendBtn span");
    if (lab) lab.textContent = n ? `确认这 ${n} 条，让 Claude 去回复` : "勾上要回的评论，再让 Claude 去回复";
    if ($("#rcSaved")) $("#rcSaved").textContent = "已保存";
  };
  $$("[data-reply]").forEach((x) => (x.onblur = saveReplies));
  $$("[data-send]").forEach((x) => (x.onchange = saveReplies));
  view.onclick = async (e) => {
    const b = e.target.closest("[data-do]"); if (!b) return;
    if (voice) { const v = voice; stopVoice(); await new Promise((ok) => setTimeout(ok, 400)); if (voice === v) endVoice(); }
    const act = b.dataset.do, fb = $("#fb")?.value.trim() || "";
    if (act === "copy") return copyText(t.instruction);
    if (act === "reselect") { partIdx = partsOf(t).length; return topicAct("send_script", { reselect: true }); }
    if (act === "goto" || act === "pick") {
      const parts = partsOf(t), onPart = partIdx < parts.length, texts = $$("[data-opt]").map((x) => x.value);
      try {
        if (act === "pick") {
          await save({ part: partIdx, pick: +b.dataset.k, texts });
          parts[partIdx].pick = +b.dataset.k;
          if (+b.dataset.k !== SKIP && !texts[+b.dataset.k].trim()) return toast("这个写法是空的。不想要这一段的话，点下面的「这段不要，跳过」", 4500);
          const nxt = parts.findIndex((p, i) => i > partIdx && p.pick == null);      // 往后找下一段没选的；后面都选了就回头找；全选了就看全文
          const any = parts.findIndex((p) => p.pick == null);
          partIdx = nxt >= 0 ? nxt : any >= 0 ? any : parts.length;
        } else {
          if (onPart) await save({ part: partIdx, texts });      // 换段之前把改过的字存下来
          partIdx = Math.max(0, Math.min(parts.length, +b.dataset.i));
        }
      } catch (err) { return toast(err.message, 4500); }
      await loadTopic(true);
      $("#chooser")?.scrollIntoView({ block: "start" });
      return;
    }
    if (act === "ftab") { fileTab = b.dataset.k; return loadTopic(true); }
    if (act === "set_final") { await topicAct("set_final", { rel: b.dataset.rel }); return toast("换好了，之后发的就是这一版"); }
    if (act === "openfile") { try { await api(`/api/topics/${t.id}/open`, { rel: b.dataset.rel }); toast("已经用电脑打开了"); } catch (err) { toast(err.message, 5000); } return; }
    if (act === "open") { try { await api(`/api/topics/${t.id}/open`, { sub: b.dataset.sub }); } catch (err) { toast(err.message); } return; }
    if (act === "toggle_edit") { if (editingScript) await save({ script: $("#scriptEdit").value }); editingScript = !editingScript; return loadTopic(true); }
    if (act === "delete") {
      if (!confirm(`删除选题「${t.title}」？\n工作台里的记录删了找不回来。D 盘里的视频文件不会删。`)) return;
      await api(`/api/topics/${t.id}/action`, { action: "delete" }); await refresh(); location.hash = "#/home"; return;
    }
    if (act === "back") { if (!confirm("退回上一关？已经做好的内容都还在。")) return; return topicAct("back"); }
    if (act === "send_script" || act === "send_interview") {
      if (t.stage === "idea") { await save({ idea: $("#idea").value }); return topicAct(act, $$("[data-ans]").length ? { answers: answers() } : {}); }
      return topicAct(act);
    }
    if (act === "approve_script") { const body = editingScript ? { script: $("#scriptEdit").value } : {}; editingScript = false; return topicAct("approve_script", body); }
    if (act === "approve_publish") return topicAct("approve_publish", { publish: readCopy() });
    if (act === "critic_redo") return topicAct("redo_edit", { from_critic: true, feedback: fb });
    if (act === "redo") {
      if (!fb) return toast("先写一句想怎么改");
      return topicAct({ script: "send_script", edit: "redo_edit", publish: "redo_copy" }[t.stage], { feedback: fb });
    }
    if (act === "comment_topic") { try { const n = await save({ comments: replies(), comment_topic: +b.dataset.id }); toast(`存成选题 #${n.id} 了`); await loadTopic(true); refresh(); } catch (err) { toast(err.message, 4500); } return; }
    if (act === "recap_send") return topicAct(act, { comments: replies() });
    if (act === "recap_stats" || act === "recap_comments") return topicAct(act, $$("[data-reply]").length ? { comments: replies() } : {});
    if (act === "mark_done" && !confirm("确定各平台都发完了？")) return;
    topicAct(act, { feedback: fb });
  };
  $$("[data-critic]").forEach((c) => { c.onchange = () => topicAct("critic_pick", { id: +c.dataset.critic, on: c.checked }); });
  const drop = $("#drop");
  if (drop) {
    const pick = $("#pick");
    drop.onclick = () => pick.click();
    drop.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick.click(); } };
    pick.onchange = () => uploadFiles([...pick.files]);
    ["dragenter", "dragover"].forEach((n) => (drop[`on${n}`] = (e) => { e.preventDefault(); drop.classList.add("over"); }));
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); uploadFiles([...e.dataTransfer.files]); };
  }
}
let uploading = false;
async function uploadFiles(files) {
  if (!files.length || uploading) return;
  uploading = true;
  const bar = $("#upBar"), text = $("#upText"); bar.hidden = false;
  const total = files.reduce((n, f) => n + f.size, 0); let before = 0, failed = "";
  for (const f of files) {
    text.textContent = `正在存 ${f.name}…`;
    try {
      await new Promise((ok, bad) => {
        const x = new XMLHttpRequest();
        x.open("POST", `/api/topics/${TOPIC.id}/upload?name=${encodeURIComponent(f.name)}`);
        x.upload.onprogress = (e) => { const i = $("#upBar i"); if (i) i.style.width = Math.round(((before + e.loaded) / total) * 100) + "%"; };
        x.onload = () => { let j = {}; try { j = JSON.parse(x.responseText); } catch {} x.status < 300 && !j.error ? ok() : bad(new Error(j.error || "没存进去，再试一次")); };
        x.onerror = () => bad(new Error("传到一半断了，再拖一次试试"));
        x.send(f);
      });
    } catch (err) { failed = err.message; break; }
    before += f.size;
  }
  uploading = false;
  await loadTopic(true);
  toast(failed || `存好了 ${files.length} 个文件`, failed ? 5000 : 2600);
}
async function loadTopic(force) {
  const id = +location.hash.split("/")[2];
  let t;
  try { t = await api(`/api/topics/${id}`); }
  catch { view.innerHTML = `<div class="card empty-state"><h2>找不到这个选题</h2><p class="muted">可能已经被删掉了。</p><a class="btn primary" href="#/home">回选题仓库</a></div>`; return; }
  if (!force && TOPIC && TOPIC.id === t.id && (topicSig(t) === topicKey || typing() || uploading || dictating())) return;
  if (!TOPIC || TOPIC.id !== t.id) { editingScript = false; partIdx = null; }
  else if (!force) partIdx = null;   // Claude 交来了新一版：从第一段没选的开始
  TOPIC = t; paintTopic();
}
const renderTopic = () => loadTopic(true);

/* ---------------------------------------------------------------- 设置 */
function updateInfoHtml(up) {
  const when = up.checked_at ? new Date(up.checked_at * 1000).toLocaleString("zh-CN", { hour12: false }) : "";
  if (up.newer) return `<div class="banner info" style="margin:0 0 10px"><div><b>有新版本 v${esc(up.latest)}</b>（你在用 v${esc(up.current)}）
    ${up.notes ? `<div class="small" style="margin-top:4px;white-space:pre-line">${esc(up.notes)}</div>` : ""}
    <div class="small" style="margin-top:4px">${esc(upgradeHint(up))}</div></div><span class="spacer"></span>
    <a class="btn sm primary" href="${esc(up.url)}" target="_blank" rel="noopener">去下载 →</a></div>`;
  if (up.error) return `<p class="muted">你在用 v${esc(up.current)}。上次检查没连上 GitHub（${esc(when)}），不影响使用。</p>`;
  if (up.latest) return `<p class="muted">你在用 v${esc(up.current)}，已经是最新版本。${when ? `上次检查：${esc(when)}` : ""}</p>`;
  return `<p class="muted">你在用 v${esc(up.current)}。还没检查过新版本。</p>`;
}
function renderSettings() {
  const s = STATE.settings;
  view.innerHTML = `
    <div class="head"><div><h1>设置</h1><div class="muted">所有设置和数据都只保存在你自己的电脑上</div></div></div>
    <div class="card" id="updateCard">
      <h2>版本与更新</h2>
      <div id="updInfo">${updateInfoHtml(STATE.update)}</div>
      <div class="row">
        <label class="check"><input type="checkbox" id="checkUpd" ${s.check_update !== false ? "checked" : ""}> 自动检查新版本（只向 GitHub 问最新版本号，不上传任何内容）</label>
        <span class="spacer"></span><button class="btn sm" id="updNow">现在检查</button>
      </div>
    </div>
    <div class="card" id="mediaCard" style="margin-top:20px">
      <h2>视频存放位置</h2>
      <p class="muted">素材和成片都放在这里，每个选题一个子文件夹。${STATE.media.ok ? `这个盘还剩 ${STATE.media.free_gb} GB。` : `<span class="bad-t">${esc(STATE.media.error)}</span>`}</p>
      <div class="row"><input class="search" id="mediaRoot" aria-label="视频存放位置" value="${esc(STATE.media.path)}"><button class="btn" id="mediaSave">改到这里</button></div>
      <p class="small muted" style="margin:10px 0 0">改了以后，新选题放到新位置；已经在做的选题还留在原来的文件夹里，不会搬动。</p>
      <h3 style="margin-top:22px">X（推特）文案用什么语言</h3>
      <div class="seg" id="xLang" style="margin-top:8px">${[["zh", "中文"], ["en", "英文"], ["zh+en", "中文 + 一句英文"]].map(([v, t]) => `<button data-v="${v}" class="${s.x_lang === v ? "on" : ""}">${t}</button>`).join("")}</div>
    </div>
    <div class="card stage-card" id="memCard" style="margin-top:20px">
      <h2>我的风格、发布习惯和经验本</h2>
      <p class="muted">这几段话会附在派给 Claude 的单子上，所以它每次都记得，不用你重复说。</p>
      <div class="field"><label for="styleNotes">我的风格</label>
        <textarea id="styleNotes" rows="5" placeholder="比如：我是做 AI 工具分享的，讲给刚入门的上班族听。说话直接、不端着、爱举自己的例子。开头不自我介绍。字幕用大号白字黄色强调，不要花哨转场。每条 60–90 秒。">${esc(s.style_notes)}</textarea></div>
      <div class="field"><label for="pubPrefs">发布习惯</label>
        <textarea id="pubPrefs" rows="4" placeholder="比如：定时发，北京时间早上 8 点。带上位置，不放合集。勾原创声明。数字人的片子勾「AI 生成」。封面用平台推荐的 AI 封面，横竖都要挑。">${esc(s.publish_prefs)}</textarea>
        <div class="hint">写在这里的，Claude 发布时照做、不再一条条问你。点「发布」之前它还是会跟你确认一次。</div></div>
      <div class="field"><label for="lessons">经验本</label>
        <textarea id="lessons" rows="6" placeholder="Claude 每做完一条会把值得记住的教训写在这里，一行一条。你也可以自己加、自己删。">${esc(s.lessons)}</textarea>
        <div class="hint">最多保留最近 40 条。</div></div>
      <div class="row"><button class="btn" id="memSave">保存</button></div>
    </div>
    <div class="card" id="backupCard" style="margin-top:20px">
      <h2>备份与恢复</h2>
      <p class="muted">换电脑、重装系统前，下载一份备份（里面是选题、脚本、文案和设置；<b>视频文件不在备份里</b>，请自己拷贝视频文件夹）；到新电脑上装好程序，在这里恢复就行。平时也建议隔一段时间存一份到网盘。</p>
      <div class="row">
        <a class="btn" id="bkDown" href="/api/backup" download>下载备份</a>
        <button class="btn" id="bkPick">从备份恢复…</button>
        <input type="file" id="bkFile" accept=".zip" hidden>
        ${STATE.backup?.can_undo ? `<button class="btn ghost" id="bkUndo">撤销上一次恢复</button>` : ""}
      </div>
      ${(s.secret_fields || []).length ? `<label class="check small" style="margin-top:10px"><input type="checkbox" id="bkKeys"> 备份里带上密钥（带上的话，请像密码一样保管这个文件）</label>` : ""}
      <p class="small muted" style="margin:10px 0 0">恢复会用备份里的内容替换现在的数据。替换前程序会自动留一份现在的数据，恢复错了可以撤销。</p>
    </div>
    <div class="card" id="helpCard" style="margin-top:20px">
      <h2>遇到问题</h2>
      <p class="muted">点下面的按钮复制一段诊断信息，发给作者或贴到 GitHub 的问题反馈里。里面只有版本、系统、数据条数和最近的报错，<b>没有密钥，也没有你写的内容</b>。</p>
      <div class="row">
        <button class="btn" id="diagCopy">复制诊断信息</button>
        <a class="btn ghost" href="https://github.com/yuanshengbo8-sketch/koubo-studio/issues/new/choose" target="_blank" rel="noopener">去 GitHub 反馈问题 →</a>
      </div>
      <textarea id="diagText" class="diag" rows="8" readonly hidden aria-label="诊断信息"></textarea>
    </div>`;
  $("#mediaSave").onclick = async () => {
    try { await api("/api/settings", { media_root: $("#mediaRoot").value.trim(), media_confirmed: true }); await refresh(); renderSettings(); toast("改好了"); }
    catch (err) { toast(err.message, 5000); }
  };
  addMics();
  $("#memSave").onclick = async () => {
    try { await api("/api/settings", { style_notes: $("#styleNotes").value, publish_prefs: $("#pubPrefs").value, lessons: $("#lessons").value }); await refresh(); toast("保存好了，下一张单就会带上"); }
    catch (err) { toast(err.message); }
  };
  $("#xLang").onclick = async (e) => { const b = e.target.closest("button"); if (!b) return; await api("/api/settings", { x_lang: b.dataset.v }); await refresh(); renderSettings(); };
  if ($("#bkKeys")) $("#bkKeys").onchange = (e) => ($("#bkDown").href = "/api/backup" + (e.target.checked ? "?keys=1" : ""));
  $("#bkPick").onclick = () => $("#bkFile").click();
  $("#bkFile").onchange = async (e) => {
    const f = e.target.files[0]; e.target.value = ""; if (!f) return;
    try {
      const post = (path) => fetch(path, { method: "POST", body: f }).then(async (r) => { const j = await r.json(); if (!r.ok || j.error) throw new Error(j.error || "出错了"); return j; });
      const m = await post("/api/restore/check");
      const when = new Date(m.created_at * 1000).toLocaleString("zh-CN", { hour12: false });
      if (!confirm(`这份备份是 ${when} 做的（v${m.version}）。\n恢复后，现在的数据会被它替换。要继续吗？`)) return;
      await post("/api/restore");
      await refresh(); renderSettings(); toast("已恢复。不对的话可以点「撤销上一次恢复」", 5000);
    } catch (err) { toast(err.message, 5000); }
  };
  if ($("#bkUndo")) $("#bkUndo").onclick = async () => {
    if (!confirm("撤销上一次恢复，回到恢复之前的数据？")) return;
    try { await api("/api/restore/undo", {}); await refresh(); renderSettings(); toast("已撤销"); } catch (err) { toast(err.message); }
  };
  $("#diagCopy").onclick = async () => {
    try {
      const { text } = await api("/api/diagnostics");
      const box = $("#diagText"); box.value = text; box.hidden = false;
      try { await navigator.clipboard.writeText(text); toast("已复制，直接粘贴就行"); }
      catch { box.select(); toast("没能自动复制，请手动复制下面的文字"); }
    } catch (err) { toast(err.message); }
  };
  // 开关一动就保存：不让用户再去找「保存」按钮
  $("#checkUpd").onchange = async (e) => {
    try { await api("/api/settings", { check_update: e.target.checked }); await refresh(); toast(e.target.checked ? "已开启自动检查" : "已关闭自动检查"); }
    catch (err) { toast(err.message); }
  };
  $("#updNow").onclick = async (e) => {
    const b = e.currentTarget; b.disabled = true; b.textContent = "检查中…";
    try { STATE.update = await api("/api/update/check", {}); $("#updInfo").innerHTML = updateInfoHtml(STATE.update); paintFoot(); toast(STATE.update.newer ? "有新版本" : STATE.update.error ? "没连上 GitHub" : "已经是最新版本"); }
    catch (err) { toast(err.message); }
    b.disabled = false; b.textContent = "现在检查";
  };
}

/* ---------------------------------------------------------------- 路由 */
const ROUTES = { start: renderStart, home: renderHome, topic: renderTopic, settings: renderSettings };
function route() {
  // 第一次打开（地址里没写去哪）先进新手引导；引导关掉后「开始使用」这个入口就没有了
  let name = location.hash.replace(/^#\//, "").split("/")[0] || (guideActive() ? "start" : "home");
  if (name === "start" && !guideActive()) name = "home";
  $$(".nav a").forEach((a) => a.classList.toggle("on", a.dataset.nav === (name === "topic" ? "home" : name)));
  view.onclick = null; if (name !== "topic") TOPIC = null;
  window.scrollTo(0, 0);
  (ROUTES[name] || renderHome)();
}
async function refresh() {
  STATE = await api("/api/state");
  paintFoot(); paintGuideNav();
  // 停在新手引导页上时，哪一步刚做完就马上打勾
  if ($(".ob-step") && guideSteps().map((s) => +s.ok).join("") !== guideKey) renderStart();
  if ($("#nTotal")) {
    const st = STATE.stats; $("#nTotal").textContent = st.total; $("#nDone").textContent = st.done; $("#nMe").textContent = st.me + st.problem; $("#nClaude").textContent = st.claude;
    const cb = claudeBanner(); if ($("#cb").dataset.html !== cb) { $("#cb").innerHTML = cb; $("#cb").dataset.html = cb; }
    loadRows();
  }
  if (TOPIC && location.hash.startsWith("#/topic/")) loadTopic(false);
  const n = STATE.stats.me + STATE.stats.problem; $("#navHomeN").hidden = !n; $("#navHomeN").textContent = n;
}
window.addEventListener("hashchange", route);
(async () => {
  try { await refresh(); route(); }
  catch { view.innerHTML = `<div class="empty-state"><h2>连不上程序</h2><p class="muted">程序的黑色窗口可能被关掉了，重新打开一次就好。</p></div>`; }
  setInterval(() => refresh().catch(() => {}), 5000);  // 定时看一眼后台状态（长任务的进度也靠这个）
})();

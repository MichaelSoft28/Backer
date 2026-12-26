/* Helpers, charts, the router, transactions, bills, subscriptions, importing and the first Settings cards. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const main = $("#main");
const state = { categories: [], accounts: [], txFilters: { flow: "" }, billMonth: null, introDone: false };

const ICONS = {
  grid: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="3.5" cy="6" r="1"/><circle cx="3.5" cy="12" r="1"/><circle cx="3.5" cy="18" r="1"/>',
  trophy: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0V4z"/><path d="M17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3"/>',
  spark: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 16l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z"/>',
  trend: '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>',
  pie: '<path d="M12 3a9 9 0 1 0 9 9h-9z"/><path d="M15 3.5A9 9 0 0 1 20.5 9H15z"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/>',
  hourglass: '<path d="M6 3h12M6 21h12M7 3c0 5 10 5 10 9s-10 4-10 9M17 3c0 5-10 5-10 9s10 4 10 9"/>',
  card: '<rect x="2.5" y="5" width="19" height="14" rx="2.5"/><path d="M2.5 10h19M6 15h4"/>',
  calendar: '<rect x="3" y="4.5" width="18" height="16" rx="2"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/>',
  repeat: '<path d="M17 2l3 3-3 3"/><path d="M4 11V9a4 4 0 0 1 4-4h12M7 22l-3-3 3-3"/><path d="M20 13v2a4 4 0 0 1-4 4H4"/>',
  arrowup: '<path d="M7 17L17 7M8 7h9v9"/>',
  candles: '<path d="M7 3v4M7 15v6M17 3v8M17 17v4"/><rect x="5" y="7" width="4" height="8" rx="1"/><rect x="15" y="11" width="4" height="6" rx="1"/>',
  gift: '<rect x="3" y="8" width="18" height="4" rx="1"/><path d="M5 12v9h14v-9M12 8v13M12 8S10.5 3 8 3.5 7 8 12 8zM12 8s1.5-5 4-4.5S17 8 12 8z"/>',
  bank: '<path d="M3 10l9-6 9 6M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 21h18"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
};
document.querySelectorAll("[data-ic]").forEach(el => { el.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[el.dataset.ic] || ""}</svg>`; });
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/* Scoreboard digits: each digit is a 0–9 strip that rolls into place */
function scoreboard(el, text, animate) {
  el.innerHTML = [...text].map(c => /\d/.test(c)
    ? `<span class="dg"><span data-d="${c}">${"0123456789".split("").map(n => `<span>${n}</span>`).join("")}</span></span>`
    : `<span class="ch ${c === "," || c === "." ? "sep" : ""}">${esc(c)}</span>`).join("");
  const strips = $$(".dg > span", el);
  const settle = () => strips.forEach(st => { st.style.transform = `translateY(-${st.dataset.d}em)`; });
  if (!animate || reduceMotion) { settle(); return; }
  strips.forEach((st, i) => { st.style.transitionDelay = `${i * 70}ms`; });
  requestAnimationFrame(() => requestAnimationFrame(settle));
}

function confetti(n = 90) {
  if (reduceMotion) return;
  const box = document.createElement("div");
  box.className = "confetti";
  const colors = ["#FFB547", "#7AACFF", "#E7EEFB", "#3BE0A0"];
  for (let i = 0; i < n; i++) {
    const p = document.createElement("i");
    p.style.left = Math.random() * 100 + "vw";
    p.style.background = colors[i % colors.length];
    p.style.setProperty("--dx", (Math.random() * 160 - 80) + "px");
    p.style.setProperty("--rot", (Math.random() * 900 - 450) + "deg");
    p.style.animationDuration = 1.6 + Math.random() * 1.4 + "s";
    p.style.animationDelay = Math.random() * 0.25 + "s";
    box.appendChild(p);
  }
  document.body.appendChild(box);
  setTimeout(() => box.remove(), 3600);
}
window.confetti = confetti;

/* ---------- helpers ---------- */
function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function safeUrl(u) { // only web links and Backer's own pages; a "javascript:" link would run code
  u = String(u || "").trim();
  return /^(https?:\/\/|#\/)/i.test(u) ? u : "#/";
}
const firstName = () => String(state.name || "").trim().split(/\s+/)[0];
const comma = () => firstName() ? ", " + esc(firstName()) : "";
function money(n, opts = {}) {
  const v = Number(n || 0);
  const s = Math.abs(v).toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: opts.whole ? 0 : 2, maximumFractionDigits: opts.whole ? 0 : 2 });
  if (opts.sign) return (v > 0 ? "+" : v < 0 ? "−" : "") + s;
  return (v < 0 ? "−" : "") + s;
}
function fmtDate(iso, opts = { month: "short", day: "numeric" }) {
  if (!iso) return "";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString("en-US", opts);
}
function todayISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json", "X-Backer": "1" }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({ error: "Backer didn't answer. Is the Backer window still open?" }));
  if (!res.ok || data.error) throw new Error(data.error || "Something went wrong");
  return data;
}
let toastTimer;
function toast(msg, err) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast" + (err ? " err" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add("hidden"), err ? 6000 : 3200);
}
function openModal(html) {
  $("#modalCard").innerHTML = html;
  $("#modal").classList.remove("hidden");
  const first = $("#modalCard input, #modalCard select");
  if (first) first.focus();
}
function closeModal() { $("#modal").classList.add("hidden"); }
$("#modal").addEventListener("mousedown", e => { if (e.target.id === "modal") closeModal(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });

function catColor(name) {
  const c = state.categories.find(c => c.name === name);
  return c ? c.color : "#8a8f98";
}
function catPill(name, id) {
  return `<span class="pill" ${id ? `data-cat-tx="${esc(id)}"` : ""}><span class="dot" style="background:${catColor(name)}"></span>${esc(name)}</span>`;
}
function catOptions(selected, includeAll) {
  const groups = { income: "Income", expense: "Spending", transfer: "Moving money" };
  let html = includeAll ? `<option value="">All categories</option>` : "";
  for (const k of ["expense", "income", "transfer"]) {
    html += `<optgroup label="${groups[k]}">` + state.categories.filter(c => c.kind === k)
      .map(c => `<option ${c.name === selected ? "selected" : ""}>${esc(c.name)}</option>`).join("") + `</optgroup>`;
  }
  return html;
}
function acctOptions(selected, includeAll, filter) {
  return (includeAll ? `<option value="">All accounts</option>` : "") + state.accounts.filter(filter || (() => true))
    .map(a => `<option value="${esc(a.id)}" ${a.id === selected ? "selected" : ""}>${esc(a.name)}</option>`).join("");
}
async function loadLookups() {
  const [c, a] = await Promise.all([api("/api/categories"), api("/api/accounts")]);
  state.categories = c.categories;
  state.accounts = a.accounts;
  state.name = a.name;
}

/* ---------- charts (hand-made SVG) ---------- */
function donut(items, size = 170, label = "spent") {
  const total = items.reduce((s, i) => s + i.spent, 0);
  if (!total) return `<div class="empty">Nothing to show yet.</div>`;
  const r = size / 2 - 14, c = 2 * Math.PI * r;
  let off = 0;
  const arcs = items.map(i => {
    const len = (i.spent / total) * c;
    const seg = `<circle r="${r}" cx="${size / 2}" cy="${size / 2}" fill="none" stroke="${i.color}" stroke-width="22"
      stroke-dasharray="${Math.max(len - 2, 0.1)} ${c}" stroke-dashoffset="${-off}" transform="rotate(-90 ${size / 2} ${size / 2})"><title>${esc(i.category)}: ${money(i.spent)}</title></circle>`;
    off += len;
    return seg;
  }).join("");
  return `<svg class="donut" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">${arcs}
    <text x="50%" y="47%" text-anchor="middle" style="font-size:20px;font-weight:700;fill:var(--text)">${money(total, { whole: true })}</text>
    <text x="50%" y="60%" text-anchor="middle">${label}</text></svg>`;
}
function barChart(months, w = 640, h = 220) {
  const max = Math.max(1, ...months.map(m => Math.max(m.income, m.spent)));
  const pad = 28, bw = (w - pad) / months.length;
  let bars = "";
  months.forEach((m, i) => {
    const x = pad + i * bw;
    const hi = (m.income / max) * (h - 40), hs = (m.spent / max) * (h - 40);
    bars += `<rect x="${x + bw * 0.14}" y="${h - 22 - hi}" width="${bw * 0.34}" height="${hi}" rx="3" fill="var(--green)"><title>${m.month} income ${money(m.income)}</title></rect>
      <rect x="${x + bw * 0.52}" y="${h - 22 - hs}" width="${bw * 0.34}" height="${hs}" rx="3" fill="#2F4D72"><title>${m.month} spent ${money(m.spent)}</title></rect>
      <text x="${x + bw / 2}" y="${h - 6}" text-anchor="middle">${m.month.slice(0, 3)}</text>`;
  });
  const grid = [0.25, 0.5, 0.75, 1].map(f => `<line x1="${pad}" x2="${w}" y1="${h - 22 - f * (h - 40)}" y2="${h - 22 - f * (h - 40)}" stroke="var(--line)"/>
    <text x="0" y="${h - 18 - f * (h - 40)}">${money(max * f, { whole: true }).replace(".00", "")}</text>`).join("");
  return `<svg viewBox="0 0 ${w} ${h}" width="100%">${grid}${bars}</svg>`;
}
function lineChart(points, w = 600, h = 150) {
  if (points.length < 2) return `<div class="muted tiny">Not enough history yet.</div>`;
  const vals = points.map(p => p.value);
  let min = Math.min(...vals), max = Math.max(...vals);
  if (max === min) { max += 1; min -= 1; }
  const x = i => (i / (points.length - 1)) * (w - 8) + 4;
  const y = v => h - 10 - ((v - min) / (max - min)) * (h - 24);
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(" ");
  const up = vals[vals.length - 1] >= vals[0];
  const col = up ? "var(--green)" : "var(--red)";
  return `<svg viewBox="0 0 ${w} ${h}" width="100%" preserveAspectRatio="none" style="height:${h}px">
    <path d="${d} L${x(points.length - 1)},${h} L${x(0)},${h} Z" fill="${up ? "rgba(34,197,94,.12)" : "rgba(248,113,113,.12)"}"/>
    <path class="draw" pathLength="1" d="${d}" fill="none" stroke="${col}" stroke-width="2.5" vector-effect="non-scaling-stroke"/></svg>`;
}

/* ---------- router ---------- */
const pages = {};
window.addEventListener("hashchange", () => { $(".side").classList.remove("open"); closeModal(); route(); });

async function refreshSyncStatus() {
  try {
    const s = await api("/api/settings");
    $("#syncStatus").innerHTML = s.simplefin_connected
      ? `Bank sync on<br>Last: ${esc(s.last_sync || "never")}`
      : `Bank sync off · <a href="#/settings">set up</a>`;
  } catch (e) { /* ignore */ }
}

/* ---------- Dashboard ---------- */

function renderWelcome() {
  main.innerHTML = `
  <div class="head"><div><h1>Welcome to Backer</h1><div class="muted">See what you can really spend, what's due, and where your money goes. Everything stays on this computer.</div></div></div>
  <div id="foundData"></div>
  <div class="card welcome-demo"><div><h2>Just looking?</h2><div class="muted">Open a copy filled with a made-up person's money and click around. No bank, no account, nothing to undo.</div></div>
    <button class="btn" id="tryDemo">Try it with sample data</button></div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card">
      <h2>Import statements, free</h2>
      <ol class="steps">
        <li>Download a CSV or PDF statement from your bank's website.</li>
        <li>Drop it into Backer and pick which account it belongs to.</li>
        <li>That's it. If the file has no balance, Backer asks for it. Dropping the same file twice never double-counts.</li>
      </ol>
      <a class="btn" href="#/accounts">Import a statement</a>
    </div>
    <div class="card">
      <h2>Connect your bank, paid</h2>
      <ol class="steps">
        <li>SimpleFIN is a separate company that reads your balances and transactions. It charges a small fee (see <b>bridge.simplefin.org</b>).</li>
        <li>Connect your bank there, then make a <b>setup token</b>.</li>
        <li>Paste the token into Backer's Settings. Backer can only read. It can't move money.</li>
      </ol>
      <a class="btn ghost" href="#/settings">Open Settings</a>
    </div>
  </div>
  <div class="callout" style="margin-top:16px">Your data is one file on this computer, <span class="mono">data\\backer.db</span> inside the Backer folder. Backer has no server and no account.</div>`;
  $("#tryDemo").onclick = async e => {
    e.target.disabled = true; e.target.textContent = "Opening…";
    try { await api("/api/demo/open", {}); toast("The sample copy is opening in a new tab."); } catch (x) { toast(x.message, true); }
    setTimeout(() => { e.target.disabled = false; e.target.textContent = "Try it with sample data"; }, 4000);
  };
  showFoundData($("#foundData"));
}

async function showFoundData(box) {
  if (!box) return;
  let r;
  try { r = await api("/api/system/find-data"); } catch (e) { box.innerHTML = ""; return; }
  if (!r.found.length) { box.innerHTML = ""; return; }
  const f = r.found[0];
  box.innerHTML = `<div class="found"><h2 style="margin-bottom:4px">Found your Backer data from another folder</h2>
    <div class="muted">${f.transactions} transactions, ${f.accounts} accounts${f.simplefin ? ", bank sync connected" : ""}. Last change ${esc(f.modified)}.</div>
    <div class="mono muted" style="margin:6px 0 12px">${esc(f.folder)}</div>
    <div class="row wrap"><button class="btn" id="useFound">Bring it over</button>
    ${r.found.length > 1 ? `<span class="muted tiny">${r.found.length - 1} other copy found too. This is the biggest one.</span>` : ""}</div>
    <div class="muted tiny" style="margin-top:8px">Backer copies it in. Your bank sync comes with it, so you don't need a new SimpleFIN token.</div></div>`;
  $("#useFound").onclick = async () => {
    $("#useFound").disabled = true; $("#useFound").textContent = "Bringing it over…";
    try { await api("/api/system/use-data", { path: f.path }); toast("Your data is back. Welcome home."); state.introDone = false; location.hash = "#/dashboard"; route(); }
    catch (e) { toast(e.message, true); $("#useFound").disabled = false; $("#useFound").textContent = "Bring it over"; }
  };
}

async function syncNow() {
  const b = $("#syncNow");
  if (b) { b.disabled = true; b.textContent = "Syncing…"; }
  try {
    const r = await api("/api/simplefin/sync", {});
    toast(r.message);
    route();
  } catch (e) { toast(e.message, true); if (b) { b.disabled = false; b.textContent = "↻ Sync now"; } }
}

/* ---------- transactions table (shared) ---------- */
function bindTxTable(root, rows) {
  $$("tr[data-tx]", root).forEach(el => el.onclick = async () => {
    const id = el.dataset.tx;
    const r = await api(`/api/transactions?q=&limit=2000`);
    const tx = (rows || r.rows).find(t => t.id === id) || r.rows.find(t => t.id === id);
    if (tx) editTxModal(tx);
  });
}
function editTxModal(tx) {
  openModal(`<h2>${esc(tx.payee || tx.description)}</h2>
    <div class="muted tiny" style="margin-bottom:14px">${fmtDate(tx.date, { month: "long", day: "numeric", year: "numeric" })} · ${esc(tx.account_name || "")} · <b style="color:var(--text)">${money(tx.amount)}</b><br>${esc(tx.description)}</div>
    <div class="form">
      <label class="field">Category<select id="eCat">${catOptions(tx.category)}</select></label>
      <label class="check"><input type="checkbox" id="eRule" checked> Always use this category for</label>
      <input id="ePattern" value="${esc(merchantGuess(tx))}" title="Any transaction containing this text gets the category">
      <label class="field">Note<input id="eNote" value="${esc(tx.notes || "")}" placeholder="optional"></label>
    </div>
    <div class="actions">
      ${tx.source === "manual" ? `<button class="btn danger" id="eDel" style="margin-right:auto">Delete</button>` : ""}
      <button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="eSave">Save</button></div>`);
  $("#eSave").onclick = async () => {
    try {
      const r = await api("/api/transactions/update", { id: tx.id, category: $("#eCat").value, notes: $("#eNote").value, apply_rule: $("#eRule").checked, pattern: $("#ePattern").value });
      closeModal();
      toast(r.also_changed ? `Saved. Also updated ${r.also_changed} other matching transaction${r.also_changed > 1 ? "s" : ""}.` : "Saved.");
      route();
    } catch (e) { toast(e.message, true); }
  };
  if ($("#eDel")) $("#eDel").onclick = async () => { await api("/api/transactions/delete", { id: tx.id }); closeModal(); toast("Deleted."); route(); };
}
function merchantGuess(tx) {
  let t = (tx.payee || tx.description || "").toUpperCase();
  for (let i = 0; i < 4; i++) t = t.replace(/^(POS|DEBIT|CREDIT|PURCHASE|CARD|CHECKCARD|RECURRING|ACH|DEPOSIT|WITHDRAWAL|ONLINE|SQ ?\*|TST ?\*|PAYPAL ?\*|PP ?\*|SP ?\*|DD ?\*)\s*/, "");
  t = t.replace(/[#*]\S*/g, " ").replace(/\S*\d{3,}\S*/g, " ").replace(/[^A-Z&' -]+/g, " ");
  return t.split(/\s+/).filter(w => w.length > 2 && !["USA", "INC", "LLC", "THE", "STORE"].includes(w)).slice(0, 2).join(" ");
}

function addCashModal() {
  if (!state.accounts.length) { toast("Add an account first (Accounts & Import).", true); location.hash = "#/accounts"; return; }
  openModal(`<h2>Add spending or income</h2>
    <div class="form">
      <div class="seg" id="aType"><button class="on" data-v="out">Money out</button><button data-v="in">Money in</button></div>
      <div class="two"><label class="field">Amount<input id="aAmt" type="number" step="0.01" min="0" placeholder="0.00"></label>
      <label class="field">Date<input id="aDate" type="date" value="${todayISO()}"></label></div>
      <label class="field">What was it?<input id="aDesc" placeholder="Tacos at the stand"></label>
      <div class="two"><label class="field">Category<select id="aCat"><option value="">Auto</option>${catOptions("")}</select></label>
      <label class="field">Paid from<select id="aAcct">${acctOptions(state.accounts.find(a => /cash/i.test(a.name))?.id)}</select></label></div>
      <div class="muted tiny">Tip: make a "Cash" account (Accounts &amp; Import) for money that never touches the bank.</div>
    </div>
    <div class="actions"><button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="aSave">Add</button></div>`);
  let type = "out";
  $$("#aType button").forEach(b => b.onclick = () => { type = b.dataset.v; $$("#aType button").forEach(x => x.classList.toggle("on", x === b)); });
  $("#aSave").onclick = async () => {
    try {
      await api("/api/transactions/add", { amount: $("#aAmt").value, date: $("#aDate").value, description: $("#aDesc").value, category: $("#aCat").value, account_id: $("#aAcct").value, type });
      closeModal(); toast("Added."); route();
    } catch (e) { toast(e.message, true); }
  };
}
$("#quickAdd").onclick = async () => { await loadLookups(); addCashModal(); };

/* ---------- Transactions page ---------- */
pages.transactions = async () => {
  const params = new URLSearchParams(location.hash.split("?")[1] || "");
  if (params.get("cat")) state.txFilters = { category: params.get("cat"), flow: "" };
  const f = state.txFilters;
  main.innerHTML = `
  <div class="head"><div><h1>Transactions</h1><div class="muted" id="txSummary"></div></div><button class="btn" id="addTx">+ Add</button></div>
  <div class="filters">
    <input type="search" id="fQ" placeholder="Search…" value="${esc(f.q || "")}">
    <select id="fAcct">${acctOptions(f.account, true)}</select>
    <select id="fCat">${catOptions(f.category, true)}</select>
    <select id="fMonth"><option value="">All time</option>${monthOptions(f.month)}</select>
    <div class="seg" id="fFlow"><button data-v="" class="${!f.flow ? "on" : ""}">All</button><button data-v="out" class="${f.flow === "out" ? "on" : ""}">Out</button><button data-v="in" class="${f.flow === "in" ? "on" : ""}">In</button></div>
  </div>
  <div class="card" id="txCard"><div class="loading">Loading…</div></div>`;
  const load = async () => {
    const qs = new URLSearchParams({ q: f.q || "", account: f.account || "", category: f.category || "", flow: f.flow || "", limit: 500 });
    if (f.month) {
      const [y, m] = f.month.split("-").map(Number);
      qs.set("start", `${f.month}-01`);
      qs.set("end", `${f.month}-${String(new Date(y, m, 0).getDate()).padStart(2, "0")}`);
    }
    const r = await api("/api/transactions?" + qs);
    $("#txSummary").textContent = `${r.total} transactions · ${money(r.outflow)} out · ${money(r.inflow)} in`;
    $("#txCard").innerHTML = txTable(r.rows) + (r.total > r.rows.length ? `<div class="muted tiny" style="margin-top:10px">Showing the newest ${r.rows.length}. Use filters to narrow it down.</div>` : "");
    bindTxTable($("#txCard"), r.rows);
  };
  let timer;
  $("#fQ").oninput = e => { clearTimeout(timer); timer = setTimeout(() => { f.q = e.target.value; load(); }, 250); };
  $("#fAcct").onchange = e => { f.account = e.target.value; load(); };
  $("#fCat").onchange = e => { f.category = e.target.value; load(); };
  $("#fMonth").onchange = e => { f.month = e.target.value; load(); };
  $$("#fFlow button").forEach(b => b.onclick = () => { f.flow = b.dataset.v; $$("#fFlow button").forEach(x => x.classList.toggle("on", x === b)); load(); });
  $("#addTx").onclick = addCashModal;
  await load();
};
function monthOptions(selected) {
  const out = [];
  const d = new Date();
  for (let i = 0; i < 18; i++) {
    const dt = new Date(d.getFullYear(), d.getMonth() - i, 1);
    const v = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}`;
    out.push(`<option value="${v}" ${v === selected ? "selected" : ""}>${dt.toLocaleDateString("en-US", { month: "long", year: "numeric" })}</option>`);
  }
  return out.join("");
}

/* ---------- Bills ---------- */
pages.bills = async () => {
  const now = new Date();
  const bm = state.billMonth || new Date(now.getFullYear(), now.getMonth(), 1);
  const start = new Date(bm.getFullYear(), bm.getMonth(), 1), end = new Date(bm.getFullYear(), bm.getMonth() + 1, 0);
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const r = await api(`/api/bills?start=${iso(start)}&end=${iso(end)}`);
  const byDay = {};
  r.calendar.forEach(e => (byDay[e.due] = byDay[e.due] || []).push(e));
  let cells = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map(d => `<div class="dow">${d}</div>`).join("");
  for (let i = 0; i < start.getDay(); i++) cells += `<div class="day out"></div>`;
  for (let day = 1; day <= end.getDate(); day++) {
    const k = iso(new Date(bm.getFullYear(), bm.getMonth(), day));
    cells += `<div class="day ${k === todayISO() ? "today" : ""}"><div class="n">${day}</div>${(byDay[k] || []).map(e => `<div class="ev ${e.status}" title="${esc(e.name)} ${money(e.amount)} — ${e.status}">${esc(e.name)} ${money(e.amount, { whole: e.amount % 1 === 0 })}</div>`).join("")}</div>`;
  }
  const dueLeft = r.calendar.filter(e => e.status !== "paid").reduce((s, e) => s + e.amount, 0);
  main.innerHTML = `
  <div class="head"><div><h1>Bills</h1><div class="muted">${money(r.monthly_cost)} a month in bills &amp; subscriptions · ${money(r.monthly_cost * 12, { whole: true })} a year</div></div>
    <button class="btn" id="addBill">+ Add bill</button></div>
  <div class="grid g3">
    <div class="card span2">
      <div class="row between" style="margin-bottom:12px">
        <button class="btn ghost small" id="prevM">←</button>
        <h2 style="margin:0">${bm.toLocaleDateString("en-US", { month: "long", year: "numeric" })}</h2>
        <button class="btn ghost small" id="nextM">→</button></div>
      <div class="cal">${cells}</div>
      <div class="row wrap tiny muted" style="margin-top:12px;gap:14px"><span><span class="badge paid">paid</span> found the payment</span><span><span class="badge soon">soon</span> due in 3 days</span><span><span class="badge late">late</span> no payment found</span></div>
    </div>
    <div class="card">
      <h2>Your bills</h2>
      <div class="muted tiny" style="margin-bottom:8px">${money(dueLeft)} still due this month</div>
      ${r.bills.length ? r.bills.map(b => `<div class="list-item" style="cursor:pointer" data-bill="${b.id}">
        <div><div>${esc(b.name)} ${b.active ? "" : `<span class="badge upcoming">paused</span>`}</div>
        <div class="muted tiny">${b.cadence === "monthly" ? `Monthly · day ${b.due_day}` : b.cadence === "yearly" ? `Yearly · ${b.due_month}/${b.due_day}` : "Weekly"}${b.guessed ? " (from bank history)" : ""}</div></div>
        <b>${money(b.amount)}</b></div>`).join("") : `<div class="muted">No bills yet.</div>`}
    </div>
  </div>`;
  $("#prevM").onclick = () => { state.billMonth = new Date(bm.getFullYear(), bm.getMonth() - 1, 1); route(); };
  $("#nextM").onclick = () => { state.billMonth = new Date(bm.getFullYear(), bm.getMonth() + 1, 1); route(); };
  $("#addBill").onclick = () => billModal({});
  $$("[data-bill]").forEach(el => el.onclick = () => billModal(r.bills.find(b => b.id == el.dataset.bill)));
};
function billModal(b) {
  const isNew = !b.id;
  openModal(`<h2>${isNew ? "Add a bill" : "Edit " + esc(b.name)}</h2>
    <div class="form">
      <div class="two"><label class="field">Name<input id="bName" value="${esc(b.name || "")}" placeholder="Phone bill"></label>
      <label class="field">Amount<input id="bAmt" type="number" step="0.01" value="${b.amount || ""}"></label></div>
      <div class="two"><label class="field">How often<select id="bCad">${["monthly", "yearly", "weekly"].map(c => `<option ${c === (b.cadence || "monthly") ? "selected" : ""}>${c}</option>`).join("")}</select></label>
      <label class="field">Due day (1–31, blank = learn from bank)<input id="bDay" type="number" min="0" max="31" value="${b.due_day && !b.guessed ? b.due_day : ""}"></label></div>
      <label class="field" id="bMonthWrap">Month (yearly bills)<select id="bMonth">${Array.from({ length: 12 }, (_, i) => `<option value="${i + 1}" ${i + 1 === (b.due_month || 1) ? "selected" : ""}>${new Date(2000, i, 1).toLocaleDateString("en-US", { month: "long" })}</option>`).join("")}</select></label>
      <label class="field">Text on your bank statement (so Backer can tell when it's paid)<input id="bMatch" value="${esc(b.match || "")}" placeholder="SPOTIFY"></label>
      <div class="two"><label class="field">Category<select id="bCat">${catOptions(b.category || "Subscriptions")}</select></label>
      <label class="check" style="align-self:end;padding-bottom:10px"><input type="checkbox" id="bActive" ${b.active === 0 ? "" : "checked"}> Active</label></div>
    </div>
    <div class="actions">${isNew ? "" : `<button class="btn danger" id="bDel" style="margin-right:auto">Delete</button>`}
      <button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="bSave">Save</button></div>`);
  $("#bSave").onclick = async () => {
    try {
      await api("/api/bills/save", { id: b.id, name: $("#bName").value, amount: $("#bAmt").value, cadence: $("#bCad").value, due_day: $("#bDay").value || 0, due_month: $("#bMonth").value, match: $("#bMatch").value, category: $("#bCat").value, active: $("#bActive").checked });
      closeModal(); toast("Bill saved."); route();
    } catch (e) { toast(e.message, true); }
  };
  if ($("#bDel")) $("#bDel").onclick = async () => { if (confirm("Delete this bill?")) { await api("/api/bills/delete", { id: b.id }); closeModal(); route(); } };
}

/* ---------- Subscriptions ---------- */
pages.subscriptions = async () => {
  const r = await api("/api/subscriptions");
  const active = r.subscriptions.filter(s => !s.stopped);
  const yearly = active.reduce((t, s) => t + s.yearly_cost, 0);
  main.innerHTML = `
  <div class="head"><div><h1>Subscription hunter</h1><div class="muted">Backer looks for charges that repeat on a schedule — even ones you forgot about.</div></div></div>
  <div class="grid g3" style="margin-bottom:16px">
    <div class="card"><div class="stat-label">Repeating charges found</div><div class="stat">${active.length}</div></div>
    <div class="card"><div class="stat-label">They cost you per year</div><div class="stat">${money(yearly)}</div></div>
    <div class="card"><div class="stat-label">Price went up</div><div class="stat ${active.some(s => s.price_change > 0) ? "amber" : ""}">${active.filter(s => s.price_change > 0).length}</div></div>
  </div>
  <div class="card">${r.subscriptions.length ? `<table><thead><tr><th>Merchant</th><th>How often</th><th>Last charge</th><th class="amt">Amount</th><th class="amt">Per year</th><th></th></tr></thead><tbody>
    ${r.subscriptions.map((s, i) => `<tr>
      <td><b>${esc(s.merchant)}</b> ${s.price_change > 0 ? `<span class="badge soon">up ${money(s.price_change)}</span>` : s.price_change < 0 ? `<span class="badge paid">down ${money(-s.price_change)}</span>` : ""} ${s.stopped ? `<span class="badge upcoming">stopped?</span>` : ""}</td>
      <td class="muted">${s.cadence} · ${s.count} charges</td><td class="muted">${fmtDate(s.last_date)}</td>
      <td class="amt">${money(s.amount)}</td><td class="amt">${money(s.yearly_cost)}</td>
      <td class="amt">${s.tracked ? `<span class="badge paid">tracked</span>` : `<button class="btn small" data-track="${i}">Track as bill</button>`}</td></tr>`).join("")}
    </tbody></table>` : `<div class="empty"><b>Nothing found yet</b>Backer needs at least two months of transactions to spot repeating charges.</div>`}</div>
  <div class="muted tiny" style="margin-top:10px">"Stopped?" means it hasn't charged you in a while — maybe you cancelled it. Price changes compare the last two charges.</div>`;
  $$("[data-track]").forEach(b => b.onclick = () => {
    const s = r.subscriptions[+b.dataset.track];
    billModal({ name: s.merchant, amount: s.amount, cadence: s.cadence, due_day: +s.last_date.slice(8, 10), due_month: +s.last_date.slice(5, 7), match: s.match, category: "Subscriptions" });
  });
};

/* ---------- Income ---------- */

/* ---------- Accounts & Import ---------- */
pages.accounts = async () => {
  main.innerHTML = `
  <div class="head"><div><h1>Accounts</h1><div class="muted">Every account and what's in it. Synced accounts update themselves; drop statements in to update the rest.</div></div>
    <button class="btn" id="addAcct">+ Add account</button></div>
  <div class="grid g2">
    <div class="card"><h2>Your accounts</h2>
      ${state.accounts.length ? [["cash", "Cash"], ["credit", "Credit"], ["investment", "Investments"]].map(([k, label]) => {
        const list = state.accounts.filter(a => (a.kind || "cash") === k);
        if (!list.length) return "";
        const tot = list.filter(a => !a.hidden).reduce((t, a) => t + a.balance, 0);
        return `<div class="acct-group"><div class="row between acct-group-h"><span>${label}</span><span class="${tot < 0 ? "red" : ""}">${money(tot)}</span></div>` + list.map(a => `<div class="list-item" style="cursor:pointer;${a.hidden ? "opacity:.5" : ""}" data-acct="${esc(a.id)}">
        <div><div>${esc(a.name)} ${a.source === "simplefin" ? `<span class="badge info">synced</span>` : a.source === "manual" ? `<span class="badge upcoming">manual</span>` : `<span class="badge upcoming">imported</span>`}</div>
        <div class="muted tiny">${esc(a.org || label)}${a.tx_count ? `, ${a.tx_count} transactions` : ""}${a.last_tx ? `, newest ${fmtDate(a.last_tx)}` : ""}</div></div>
        <div style="text-align:right"><b class="${a.balance < 0 ? "red" : ""}">${money(a.balance)}</b><div class="muted tiny">${a.kind === "credit" ? "owed" : a.kind === "investment" ? "worth" : "balance"}${a.balance_date ? `, ${fmtDate(a.balance_date)}` : ""}</div></div></div>`).join("") + `</div>`;
      }).join("")
        : `<div class="empty"><b>No accounts yet</b>Connect SimpleFIN in Settings, or add accounts here and import CSVs.</div>`}
      <div class="muted tiny" style="margin-top:10px">Click an account to edit its name, type or balance. For CSV accounts, update the balance after you import so Safe to Spend stays right.</div>
    </div>
    <div class="card"><h2>Import a statement</h2>
      <div class="drop" id="iDrop"><b style="color:var(--text)">Drop statements here: PDFs or CSVs, as many as you want</b><br><span class="tiny">or click to pick them. Works with PayPal, PayPal Credit and most banks.</span></div>
      <input type="file" id="iFile" accept=".csv,.tsv,.txt,.pdf,text/csv,application/pdf" multiple style="display:none">
      <div id="iPreview" style="margin-top:14px"></div>
      <details style="margin-top:14px" class="muted tiny"><summary style="cursor:pointer">Where do I get the CSV?</summary>
        <p><b>Your bank or credit union:</b> online banking → your checking account → Download / Export → pick a date range → CSV.</p>
        <p><b>PayPal:</b> paypal.com/reports/accountStatements → Request each month → Download. Drop all the PDFs in at once.</p>
        <p><b>PayPal Credit:</b> PayPal home → PayPal Credit tile → Statements → pick a month → Get billing statement (PDF).</p>
      </details>
    </div>
  </div>`;
  $("#addAcct").onclick = () => acctModal({});
  $$("[data-acct]").forEach(el => el.onclick = () => acctModal(state.accounts.find(a => a.id === el.dataset.acct)));
  const drop = $("#iDrop"), input = $("#iFile");
  drop.onclick = () => input.click();
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); if (e.dataTransfer.files.length) importFiles(e.dataTransfer.files); };
  input.onchange = () => input.files.length && importFiles(input.files);
};

async function readText(file) {
  // PayPal and some banks save UTF-16 files; decode by byte-order mark
  const buf = new Uint8Array(await file.arrayBuffer());
  if (buf[0] === 0xFF && buf[1] === 0xFE) return new TextDecoder("utf-16le").decode(buf);
  if (buf[0] === 0xFE && buf[1] === 0xFF) return new TextDecoder("utf-16be").decode(buf);
  const utf8 = new TextDecoder("utf-8").decode(buf);
  return utf8.includes("\uFFFD") ? new TextDecoder("windows-1252").decode(buf) : utf8;
}

/* ---------- batch import: CSV + PDF statements ---------- */
let pdfjsLib = null;
async function loadPdfJs() {
  if (!pdfjsLib) {
    pdfjsLib = await import("/vendor/pdf.min.mjs");
    pdfjsLib.GlobalWorkerOptions.workerSrc = "/vendor/pdf.worker.min.mjs";
  }
  return pdfjsLib;
}
async function pdfLines(file) {
  const lib = await loadPdfJs();
  const doc = await lib.getDocument({ data: new Uint8Array(await file.arrayBuffer()) }).promise;
  const out = [];
  for (let p = 1; p <= doc.numPages; p++) {
    const page = await doc.getPage(p);
    const tc = await page.getTextContent();
    const rows = [];
    for (const it of tc.items) {
      if (!it.str || !it.str.trim()) continue;
      const x = it.transform[4], y = it.transform[5];
      let row = rows.find(r => Math.abs(r.y - y) < 3);
      if (!row) { row = { y, items: [] }; rows.push(row); }
      row.items.push({ x, w: it.width, s: it.str });
    }
    rows.sort((a, b) => b.y - a.y);
    for (const r of rows) {
      r.items.sort((a, b) => a.x - b.x);
      let line = "", end = null;
      for (const it of r.items) {
        if (end !== null) line += (it.x - end > 1.5 ? "  " : "");
        line += it.s;
        end = it.x + it.w;
      }
      out.push(line.trim());
    }
  }
  return out;
}

const importQueue = [];
async function importFiles(fileList) {
  const box = $("#iPreview");
  const files = [...fileList].filter(f => /\.(csv|tsv|txt|pdf)$/i.test(f.name));
  if (!files.length) return toast("Drop CSV or PDF statement files.", true);
  importQueue.length = 0;
  box.innerHTML = `<div class="callout">Reading ${files.length} file${files.length > 1 ? "s" : ""}…</div>`;
  for (const f of files) {
    const item = { file: f, name: f.name, kind: /\.pdf$/i.test(f.name) ? "pdf" : "csv" };
    try {
      if (item.kind === "pdf") { item.lines = await pdfLines(f); item.p = await api("/api/import/preview", { lines: item.lines }); }
      else { item.text = await readText(f); item.p = await api("/api/import/preview", { csv: item.text }); }
    } catch (e) { item.error = e.message; }
    importQueue.push(item);
    box.innerHTML = `<div class="callout">Reading ${importQueue.length} of ${files.length}…</div>`;
  }
  renderImportQueue();
}

function renderImportQueue() {
  const box = $("#iPreview");
  const csvAccts = state.accounts.filter(a => a.source !== "simplefin");
  const pickFor = it => {
    const sug = it.p && it.p.suggest_account;
    if (it.account) return it.account;
    const m = sug && csvAccts.find(a => a.kind === sug.kind && ((a.org || "") + " " + a.name).toUpperCase().includes(sug.org.toUpperCase()));
    if (it.p && it.p.same_account) return it.p.same_account;
    return m ? m.id : sug ? "__new:" + sug.name + "|" + sug.kind + "|" + sug.org : csvAccts.length ? "__pick" : "__new:Checking|cash|";
  };
  const newOpts = new Map();
  importQueue.forEach(it => { const v = pickFor(it); it.account = v; if (v.startsWith("__new:")) newOpts.set(v, v); });
  const total = importQueue.reduce((t, it) => t + (it.p && it.p.count || 0), 0);
  const undecided = importQueue.some(it => it.account === "__pick" && it.p && it.p.count);
  const opt = sel => (sel === "__pick" ? `<option value="__pick" selected>Which account?</option>` : "") + csvAccts.map(a => `<option value="${esc(a.id)}" ${a.id === sel ? "selected" : ""}>${esc(a.name)}</option>`).join("")
    + [...newOpts.keys()].map(k => `<option value="${esc(k)}" ${k === sel ? "selected" : ""}>New: ${esc(k.slice(6).split("|")[0] || "account")}</option>`).join("")
    + `<option value="__custom">New account…</option>`;
  box.innerHTML = `<div class="callout">
    <div class="row between"><b>${importQueue.length} file${importQueue.length > 1 ? "s" : ""}, ${total} transaction${total === 1 ? "" : "s"}</b><span class="muted tiny">Already-imported ones are skipped automatically</span></div>
    <div style="margin-top:6px">${importQueue.map((it, i) => {
      const p = it.p || {};
      const status = it.error ? `<span class="red">${esc(it.error)}</span>`
        : p.needs_mapping ? `<button class="btn ghost small" data-map="${i}">Pick columns</button>`
        : !p.count ? `<span class="amber">No transactions found</span>${it.kind === "pdf" ? ` <button class="btn ghost small" data-ai="${i}">Read with AI</button>` : ""}`
        : `${p.count} transaction${p.count === 1 ? "" : "s"}, ${fmtDate(p.first)} to ${fmtDate(p.last)}`;
      return `<div class="list-item" style="flex-wrap:wrap;gap:8px">
        <div style="min-width:0;flex:1 1 220px"><div class="desc" title="${esc(it.name)}">${it.kind === "pdf" ? "📄" : "📊"} ${esc(it.name)}</div><div class="muted tiny">${status}</div></div>
        ${p.count ? `<div class="row" style="gap:8px;flex:0 1 auto"><select data-acct="${i}" style="padding:6px 8px;font-size:14px;max-width:190px">${opt(it.account)}</select>
          <label class="check tiny" title="This file shows purchases as positive numbers"><input type="checkbox" data-flip="${i}" ${(it.flip ?? p.flip_guess) ? "checked" : ""}> flip</label>
          <button class="btn ghost small" data-peek="${i}">Peek</button></div>` : ""}
        <div class="peek" id="peek${i}" style="flex-basis:100%"></div></div>`;
    }).join("")}</div>
    ${importQueue.some(it => it.p && it.p.signs_guessed) ? `<div class="muted tiny" style="margin-top:8px">Some PDFs don't show plus/minus signs, so Backer guessed which lines are money in. Peek to check.</div>` : ""}
    <div class="muted tiny" style="margin-top:6px">"flip" = this file shows purchases as positive numbers (credit card statements do). Backer pre-checks it when it can tell.</div>
    <div class="actions"><button class="btn" id="iGoAll" ${total && !undecided ? "" : "disabled"}>${undecided ? "Pick an account first" : `Import ${total} transaction${total === 1 ? "" : "s"}`}</button></div></div>`;
  $$("[data-acct]").forEach(el => el.onchange = () => {
    const it = importQueue[+el.dataset.acct];
    if (el.value === "__custom") {
      const name = prompt("Name for the new account (for example, Checking or Rewards Card):");
      if (!name) { el.value = it.account; return; }
      const kind = confirm("Is this a credit card or loan account? OK = credit, Cancel = cash") ? "credit" : "cash";
      it.account = "__new:" + name + "|" + kind + "|";
    } else it.account = el.value;
    // same choice for the other files that had the same default
    renderImportQueue();
  });
  $$("[data-flip]").forEach(el => el.onchange = () => { importQueue[+el.dataset.flip].flip = el.checked; });
  $$("[data-peek]").forEach(el => el.onclick = () => {
    const it = importQueue[+el.dataset.peek], p = it.p, f = (it.flip ?? p.flip_guess) !== p.flip_guess ? -1 : 1;
    const box2 = $("#peek" + el.dataset.peek);
    if (box2.innerHTML) { box2.innerHTML = ""; return; }
    box2.innerHTML = `<table style="margin-top:4px;table-layout:fixed"><colgroup><col style="width:58px"><col><col style="width:130px"><col style="width:90px"></colgroup><tbody>${p.sample.map(s => `<tr><td class="muted tiny" style="white-space:nowrap">${fmtDate(s.date)}</td><td class="desc tiny" style="max-width:none">${esc(s.description)}</td><td>${catPill(s.category)}</td><td class="amt ${s.amount * f > 0 ? "pos" : ""}">${money(s.amount * f)}</td></tr>`).join("")}</tbody></table>`;
  });
  $$("[data-map]").forEach(el => el.onclick = () => mapColumns(importQueue[+el.dataset.map]));
  $$("[data-ai]").forEach(el => el.onclick = async () => {
    const it = importQueue[+el.dataset.ai];
    el.disabled = true; el.textContent = "Reading…";
    try {
      const r = await api("/api/ai/statement", { lines: it.lines });
      it.rows = r.rows;
      it.p = await api("/api/import/preview", { rows: r.rows, suggest: it.p.suggest_account });
      renderImportQueue();
    } catch (e) { toast(e.message.includes("API key") ? "Reading PDFs with AI needs a Claude API key (Settings → AI)." : e.message, true); el.disabled = false; el.textContent = "Read with AI"; }
  });
  $("#iGoAll").onclick = async () => {
    const btn = $("#iGoAll"); btn.disabled = true;
    let added = 0, dupes = 0, transfers = 0;
    const noBalance = new Set();
    const created = {};
    for (const it of importQueue) {
      if (!it.p || !it.p.count) continue;
      btn.textContent = `Importing ${it.name}…`;
      const body = { flip: !!(it.flip ?? it.p.flip_guess), mapping: it.mapping };
      if (it.rows) body.rows = it.rows; else if (it.lines) body.lines = it.lines; else body.csv = it.text;
      if (it.account.startsWith("__new:")) {
        if (created[it.account]) body.account_id = created[it.account];
        else { const [name, kind, org] = it.account.slice(6).split("|"); body.new_account = { name: name || "Imported account", kind: kind || "cash", org: org || "" }; }
      } else body.account_id = it.account;
      try {
        const r = await api("/api/import/commit", body);
        if (it.account.startsWith("__new:")) created[it.account] = r.account_id;
        if (r.balance == null) noBalance.add(r.account_id); else noBalance.delete(r.account_id);
        added += r.added; dupes += r.duplicates; transfers += r.transfers || 0;
      } catch (e) { toast(`${it.name}: ${e.message}`, true); }
    }
    toast(`Imported ${added} new${dupes ? `, skipped ${dupes} already in Backer` : ""}${transfers ? `, linked ${transfers} transfers` : ""}.`);
    await route();
    askBalances([...noBalance]);
  };
}

/* The statement didn't say what's in the account, so ask. Without it, Home would show $0. */
async function askBalances(ids) {
  const accts = (await api("/api/accounts")).accounts.filter(a => ids.includes(a.id) && a.source !== "simplefin" && !a.balance);
  if (!accts.length) return;
  openModal(`<h2>One last thing: what's in there now?</h2><div class="muted">Your statement didn't include a balance. Copy it from your bank's app so Home is right.</div>
    <div class="form" style="margin-top:14px">${accts.map(a => `<label class="field">${esc(a.name)}${a.kind === "credit" ? " (what you owe)" : ""}<input type="number" step="0.01" data-bal="${esc(a.id)}" placeholder="0.00"></label>`).join("")}</div>
    <div class="actions"><button class="btn ghost" data-modal-close>Later</button><button class="btn" id="balSave">Save</button></div>`);
  $("#balSave").onclick = async () => {
    try {
      for (const a of accts) {
        const v = parseFloat($(`[data-bal="${CSS.escape(a.id)}"]`).value);
        if (Number.isFinite(v)) await api("/api/accounts/save", { ...a, balance: a.kind === "credit" ? -Math.abs(v) : v });
      }
      closeModal(); toast("Balance saved."); route();
    } catch (e) { toast(e.message, true); }
  };
}

async function mapColumns(it) {
  const p = it.p;
  const opts = none => (none ? `<option value="">(none)</option>` : "") + p.header.map((h, i) => `<option value="${i}">${esc(h || "Column " + (i + 1))}</option>`).join("");
  openModal(`<h2>Which column is which?</h2><div class="muted tiny">${esc(it.name)}. First row: ${esc((p.rows[0] || []).join(" | "))}</div>
    <div class="mapper">
      <label class="field">Date<select id="mDate">${opts()}</select></label>
      <label class="field">Description<select id="mDesc">${opts(true)}</select></label>
      <label class="field">Amount (one column)<select id="mAmt">${opts(true)}</select></label>
      <label class="field">Or: money out<select id="mDebit">${opts(true)}</select></label>
      <label class="field">And: money in<select id="mCredit">${opts(true)}</select></label>
    </div><div class="actions"><button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="mGo">Use these columns</button></div>`);
  $("#mGo").onclick = async () => {
    it.mapping = { date: $("#mDate").value, desc: $("#mDesc").value, amount: $("#mAmt").value, debit: $("#mDebit").value, credit: $("#mCredit").value };
    try { it.p = await api("/api/import/preview", { csv: it.text, mapping: it.mapping }); closeModal(); renderImportQueue(); }
    catch (e) { toast(e.message, true); }
  };
}

function acctModal(a) {
  const isNew = !a.id;
  const synced = a.source === "simplefin";
  openModal(`<h2>${isNew ? "Add an account" : esc(a.name)}</h2>
    <div class="form">
      <label class="field">Name<input id="acName" value="${esc(a.name || "")}" placeholder="My Checking"></label>
      <div class="two"><label class="field">Bank / app<input id="acOrg" value="${esc(a.org || "")}" placeholder="Your bank or credit union"></label>
      <label class="field">Type<select id="acKind">${[["cash", "Spending (checking, PayPal balance, wallet)"], ["savings", "Savings (share savings, not counted as spendable)"], ["credit", "Credit (PayPal Credit, credit cards)"], ["investment", "Investment (brokerage, crypto exchange)"], ["retirement", "Retirement (Roth IRA, 401k)"]].map(([v, l]) => `<option value="${v}" ${(a.kind || "cash") === v ? "selected" : ""}>${l}</option>`).join("")}</select></label></div>
      <label class="field">${synced ? "Balance (updates on every sync)" : "Current balance — for credit, type what you owe"}<input id="acBal" type="number" step="0.01" value="${a.id ? Math.abs(a.balance) : ""}" ${synced ? "disabled" : ""}></label>
      ${isNew ? `<label class="field">How will you add transactions?<select id="acSrc"><option value="csv">Import CSV statements</option><option value="manual">Type them in myself (cash wallet) — balance updates automatically</option></select></label>` : `<label class="check"><input type="checkbox" id="acHide" ${a.hidden ? "checked" : ""}> Hide this account from totals</label>`}
    </div>
    <div class="actions">${isNew ? "" : `<button class="btn danger" id="acDel" style="margin-right:auto">Delete</button>`}
      <button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="acSave">Save</button></div>`);
  $("#acSave").onclick = async () => {
    try {
      const kind = $("#acKind").value;
      let bal = +$("#acBal").value || 0;
      if (synced) bal = a.balance; else if (kind === "cash" && a.id && a.balance < 0 && bal > 0) bal = -bal;
      await api("/api/accounts/save", { id: a.id, name: $("#acName").value, org: $("#acOrg").value, kind, balance: synced && kind === "credit" ? Math.abs(bal) : bal, source: isNew ? $("#acSrc").value : a.source, hidden: !isNew && $("#acHide").checked });
      closeModal(); toast("Account saved."); route();
    } catch (e) { toast(e.message, true); }
  };
  if ($("#acDel")) $("#acDel").onclick = async () => {
    if (confirm(`Delete "${a.name}" and its ${a.tx_count} transactions from Backer? (Your real bank account isn't touched.)`)) {
      await api("/api/accounts/delete", { id: a.id }); closeModal(); route();
    }
  };
}

/* ---------- Settings ---------- */
pages.settings = async () => {
  const [s, rules] = await Promise.all([api("/api/settings"), api("/api/rules")]);
  const userRules = rules.rules.filter(r => r.created_by === "user");
  const defaults = rules.rules.filter(r => r.created_by !== "user");
  main.innerHTML = `
  <div class="head"><div><h1>Settings</h1><div class="muted">Backer ${esc(s.version)}</div></div></div>
  <div class="grid g2">
    <div class="card">
      <h2>Automatic bank sync (SimpleFIN)</h2>
      ${s.simplefin_connected ? `
        <div class="callout"><b class="pos">● Connected</b><div class="muted tiny" style="margin-top:4px">Last sync: ${esc(s.last_sync || "never")}<br>${esc(s.last_sync_result || "")}</div></div>
        <div class="row" style="margin-top:12px"><button class="btn" id="syncNow">↻ Sync now</button><button class="btn ghost" id="sfFull">Re-pull 90 days</button><button class="btn danger" id="sfOff" style="margin-left:auto">Disconnect</button></div>
        <div class="muted tiny" style="margin-top:10px">Backer syncs by itself when you open it (once a day max — that's how often SimpleFIN refreshes). To add a bank, add it on bridge.simplefin.org and hit Sync now.</div>`
      : `<ol class="steps">
          <li>Make an account at <b>bridge.simplefin.org</b> ($1.50/mo or $15/yr).</li>
          <li>In SimpleFIN, connect <b>your bank or credit union</b>. If one isn't listed, import its CSV instead.</li>
          <li>Click <b>New app connection</b>, name it "Backer", copy the setup token.</li>
          <li>Paste it below. Backer swaps it for a private key, encrypts it, and saves it only on this PC.</li></ol>
        <div class="row"><input id="sfToken" placeholder="Paste setup token" style="flex:1" autocomplete="off"><button class="btn" id="sfGo">Connect</button></div>
        <div class="muted tiny" style="margin-top:8px">Never paste this token into a chat or share it — it's a key to read your transactions.</div>`}
    </div>
    <div class="card">
      <h2>Safe to Spend</h2>
      <div class="form">
        <label class="check"><input type="checkbox" id="stReserve" ${s.reserve_credit ? "checked" : ""}> Set aside what I owe on credit cards</label>
        <label class="field">Cushion — money you never want to touch<input id="stCushion" type="number" step="1" value="${s.cushion}"></label>
        <div class="actions" style="margin-top:0"><button class="btn" id="stSave">Save</button></div>
      </div>
      <h2 style="margin-top:20px">Your data</h2>
      <div class="muted tiny">Everything lives in one file:<br><span class="mono">${esc(s.data_path)}</span><br>Back it up by copying that file. Delete the whole Backer folder to remove everything.</div>
    </div>
    <div class="card">
      <div class="row between"><h2>Your category rules</h2><button class="btn small" id="addRule">+ Rule</button></div>
      <div class="muted tiny" style="margin-bottom:8px">Any transaction containing the text gets that category. Your rules beat the built-in ones.</div>
      ${userRules.length ? userRules.map(r => `<div class="list-item"><span class="mono">${esc(r.pattern)}</span><div class="row">${catPill(r.category)}<button class="btn ghost small" data-delrule="${r.id}">✕</button></div></div>`).join("")
        : `<div class="muted">None yet. When you change a transaction's category, Backer offers to make a rule.</div>`}
      <details style="margin-top:12px"><summary class="muted tiny" style="cursor:pointer">${defaults.length} built-in rules</summary>
        <div style="max-height:260px;overflow:auto;margin-top:8px">${defaults.map(r => `<div class="row between tiny" style="padding:3px 0"><span class="mono">${esc(r.pattern)}</span><span class="muted">${esc(r.category)}</span></div>`).join("")}</div></details>
      <button class="btn ghost small" id="recat" style="margin-top:12px">Re-run auto categories on everything</button>
    </div>
    <div class="card">
      <div class="row between"><h2>Categories</h2><button class="btn small" id="addCat">+ Category</button></div>
      ${state.categories.map(c => `<div class="list-item" style="padding:6px 0"><span class="row"><span style="width:10px;height:10px;border-radius:50%;background:${c.color}"></span>${esc(c.name)}</span><span class="muted tiny">${c.kind} · ${c.used} used</span></div>`).join("")}
    </div>
  </div>`;
  const on = (id, fn) => { if ($(id)) $(id).onclick = fn; };
  on("#sfGo", async () => {
    const b = $("#sfGo"); b.disabled = true; b.textContent = "Connecting…";
    try { const r = await api("/api/simplefin/connect", { token: $("#sfToken").value }); toast("Connected! " + r.message); location.hash = "#/dashboard"; }
    catch (e) { toast(e.message, true); b.disabled = false; b.textContent = "Connect"; }
  });
  on("#syncNow", syncNow);
  on("#sfFull", async () => { try { const r = await api("/api/simplefin/sync", { days: 90 }); toast(r.message); route(); } catch (e) { toast(e.message, true); } });
  on("#sfOff", async () => { if (confirm("Disconnect bank sync? Your existing transactions stay.\n\nThis only erases the link from Backer. To make the old link stop working everywhere, also disable Backer on bridge.simplefin.org.")) { await api("/api/simplefin/disconnect", {}); route(); } });
  on("#stSave", async () => { await api("/api/settings/save", { reserve_credit: $("#stReserve").checked, cushion: $("#stCushion").value }); toast("Saved."); });
  on("#recat", async () => { const r = await api("/api/recategorize", {}); toast(`Re-checked ${r.rechecked} transactions. Ones you set by hand were left alone.`); });
  on("#addRule", () => {
    openModal(`<h2>New rule</h2><div class="form"><label class="field">If the transaction contains<input id="rPat" placeholder="CHEVRON"></label>
      <label class="field">Set category to<select id="rCat">${catOptions("Gas")}</select></label></div>
      <div class="actions"><button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="rSave">Save</button></div>`);
    $("#rSave").onclick = async () => { try { await api("/api/rules/save", { pattern: $("#rPat").value, category: $("#rCat").value }); closeModal(); route(); } catch (e) { toast(e.message, true); } };
  });
  $$("[data-delrule]").forEach(b => b.onclick = async () => { await api("/api/rules/delete", { id: +b.dataset.delrule }); route(); });
  on("#addCat", () => {
    openModal(`<h2>New category</h2><div class="form"><label class="field">Name<input id="cName"></label>
      <div class="two"><label class="field">Type<select id="cKind"><option value="expense">Spending</option><option value="income">Income</option><option value="transfer">Moving money (ignored in totals)</option></select></label>
      <label class="field">Color<input id="cColor" type="color" value="#38bdf8" style="height:40px;padding:4px"></label></div></div>
      <div class="actions"><button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="cSave">Save</button></div>`);
    $("#cSave").onclick = async () => { try { await api("/api/categories/save", { name: $("#cName").value, kind: $("#cKind").value, color: $("#cColor").value }); closeModal(); route(); } catch (e) { toast(e.message, true); } };
  });
};

window.closeModal = closeModal;
document.addEventListener("click", e => { if (e.target.closest && e.target.closest("[data-modal-close]")) window.closeModal(); });

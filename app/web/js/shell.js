/* Hide numbers, page loading, Ctrl+K search and the To do list. */
"use strict";

Object.assign(ICONS, {
  radar: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="M12 12l6-6"/><circle cx="16.5" cy="9" r="1" fill="currentColor"/>',
  vault: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="12" cy="12" r="3.5"/><path d="M12 8.5V7M12 17v-1.5M15.5 12H17M7 12h1.5M7 20v1.5M17 20v1.5"/>',
  check: '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="M8 12.5l2.8 2.8L16.5 9.5"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  eyeoff: '<path d="M3 3l18 18M10.6 5.1A10.6 10.6 0 0 1 12 5c6.4 0 10 7 10 7a17 17 0 0 1-3.2 4M6.6 6.6A17 17 0 0 0 2 12s3.6 7 10 7a9.8 9.8 0 0 0 5.4-1.6M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/>',
  chip: '<rect x="4" y="6" width="16" height="12" rx="2.5"/><path d="M4 10.5h5M15 10.5h5M4 13.5h5M15 13.5h5M9 6v12M15 6v12"/>',
});
const ic = (name, cls = "") => `<i class="ic ${cls}"><svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ""}</svg></i>`;
document.querySelectorAll("[data-ic]").forEach(el => { el.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[el.dataset.ic] || ""}</svg>`; });

/* ---------- privacy mode: one key (H) hides every number ---------- */
function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }
state.privacy = store("backer-private") === "1";
const _money = money;
money = function (n, opts = {}) {
  if (state.privacy) return (opts.sign && Number(n) > 0 ? "+" : "") + "$•••";
  return _money(n, opts);
};
function togglePrivacy() {
  state.privacy = !state.privacy;
  store("backer-private", state.privacy ? "1" : "0");
  document.body.classList.toggle("private", state.privacy);
  const b = $("#privBtn");
  if (b) b.innerHTML = ic(state.privacy ? "eyeoff" : "eye") + (state.privacy ? "Show numbers" : "Hide numbers");
  toast(state.privacy ? "Numbers hidden. Press H to show them." : "Numbers showing.");
  route();
}
document.body.classList.toggle("private", state.privacy);

/* ---------- hours of work ---------- */
state.wage = 0;
async function loadWage(force) {
  if (state.wageLoaded && !force) return;
  try { const w = await api("/api/wage"); state.wage = w.rate || 0; state.wageHow = w.how; } catch (e) { state.wage = 0; }
  state.wageLoaded = true;
}
function hrs(amount) {
  if (!state.wage || state.privacy) return "";
  const h = Math.abs(amount) / state.wage;
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min of work`;
  return `${h < 10 ? h.toFixed(1) : Math.round(h)} hrs of work`;
}

/* transactions table with work-hours under each purchase */
function txTable (rows, opts = {}) {
  if (!rows.length) return `<div class="empty"><b>No transactions here</b>Try a different filter, or import some statements.</div>`;
  return `<table><thead><tr><th>Date</th><th>Description</th><th class="tx-cat">Category</th>${opts.account !== false ? `<th class="hide-sm">Account</th>` : ""}<th class="amt">Amount</th></tr></thead><tbody>
    ${rows.map(t => {
      const h = t.amount < 0 && t.category !== "Transfer" ? hrs(t.amount) : "";
      return `<tr data-tx="${esc(t.id)}">
      <td class="muted" style="white-space:nowrap">${fmtDate(t.date)}${t.pending ? ` <span class="badge info">pending</span>` : ""}</td>
      <td><div class="desc" title="${esc(t.description)}">${esc(t.payee || t.description)}</div>${t.notes ? `<div class="muted tiny">📝 ${esc(t.notes)}</div>` : ""}</td>
      <td class="tx-cat">${catPill(t.category, t.id)}</td>
      ${opts.account !== false ? `<td class="muted tiny hide-sm">${esc(t.account_name || "")}</td>` : ""}
      <td class="amt ${t.amount > 0 ? "pos" : "neg"}">${money(t.amount, { sign: t.amount > 0 })}${h ? `<div class="hrs">${h}</div>` : ""}</td></tr>`;
    }).join("")}
    </tbody></table>`;
};

/* ---------- router with skeleton loading ---------- */
function skeleton(page) {
  const blk = (h, w = "100%") => `<div class="skel" style="height:${h}px;width:${w}"></div>`;
  if (page === "dashboard") {
    return `<div class="skel-wrap">${blk(22, "220px")}${blk(16, "360px")}
      <div class="grid g4" style="margin-top:22px">${blk(96)}${blk(96)}${blk(96)}${blk(96)}</div>
      <div class="grid g2" style="margin-top:14px">${blk(330)}${blk(330)}</div></div>`;
  }
  return `<div class="skel-wrap">${blk(30, "260px")}${blk(14, "420px")}<div class="grid g3" style="margin-top:22px">${blk(110)}${blk(110)}${blk(110)}</div>${blk(260)}</div>`;
}
async function route () {
  const page = (location.hash.replace("#/", "") || "dashboard").split("?")[0];
  main.innerHTML = skeleton(page);
  try {
    await Promise.all([loadLookups(), loadWage()]);
    await (pages[page] || pages.dashboard)();
    if (window.afterRender) window.afterRender(page);
    main.classList.remove("enter"); void main.offsetWidth; main.classList.add("enter");
  } catch (e) {
    main.innerHTML = `<div class="card"><b>Couldn't load this page.</b><p class="muted">${esc(e.message)}</p></div>`;
  }
  refreshSyncStatus();
};
async function refreshBadges() {
  try {
    const a = await api("/api/actions");
    setBadge("actions", a.count);
    setBadge("radar", a.actions.filter(x => x.kind === "dispute").length);
  } catch (e) { /* ignore */ }
}
/* ---------- Ctrl+K: jump anywhere ---------- */
const PAL_PAGES = [["dashboard", "Home"], ["accounts", "Accounts"], ["transactions", "Transactions"], ["invest", "Investments"], ["roth", "Roth IRA"],
  ["income", "Income"], ["offers", "Compare job offers"], ["budgets", "Budgets"], ["goals", "Goals"], ["bills", "Bills"],
  ["subscriptions", "Subscriptions"], ["payoff", "Debt payoff"], ["futures", "Futures"], ["forecast", "Forecast, day by day"],
  ["radar", "Weird charges"], ["wishlist", "Wishlist"], ["flow", "Money flow"], ["timemachine", "Time machine"],
  ["recap", "Weekly recap"], ["actions", "To do"], ["ask", "Ask Backer"], ["settings", "Settings"]];
const PAL_CMDS = [
  ["Add cash spending", () => addCashModal()],
  ["Sync with the bank now", () => syncNow()],
  ["Hide or show numbers (H)", () => togglePrivacy()],
  ["Add a job offer to compare", () => { location.hash = "#/offers"; setTimeout(() => window.offerModal && offerModal({}), 400); }],
];
let palTimer, palItems = [], palSel = 0;
function openPalette() {
  if ($("#pal")) return;
  document.body.insertAdjacentHTML("beforeend", `<div id="pal" class="pal-wrap" role="dialog" aria-label="Jump to">
    <div class="pal"><div class="pal-in">${ic("search")}<input id="palQ" placeholder="Jump to a page, run a command, or search transactions" autocomplete="off"><kbd>Esc</kbd></div>
    <div id="palList" class="pal-list" role="listbox"></div></div></div>`);
  const q = $("#palQ");
  q.focus();
  $("#pal").addEventListener("mousedown", e => { if (e.target.id === "pal") closePalette(); });
  q.oninput = () => { renderPal(q.value); clearTimeout(palTimer); palTimer = setTimeout(() => palSearch(q.value), 220); };
  q.onkeydown = e => {
    if (e.key === "ArrowDown") { palSel = Math.min(palSel + 1, palItems.length - 1); paintSel(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { palSel = Math.max(palSel - 1, 0); paintSel(); e.preventDefault(); }
    else if (e.key === "Enter") { const it = palItems[palSel]; if (it) { closePalette(); it.run(); } }
    else if (e.key === "Escape") closePalette();
  };
  renderPal("");
}
function closePalette() { const p = $("#pal"); if (p) p.remove(); }
function renderPal(text, extra = []) {
  const t = text.trim().toLowerCase();
  const pages_ = PAL_PAGES.filter(([, l]) => !t || l.toLowerCase().includes(t)).map(([p, l]) => ({ label: l, hint: "Page", run: () => { location.hash = "#/" + p; } }));
  const cmds = PAL_CMDS.filter(([l]) => !t || l.toLowerCase().includes(t)).map(([l, fn]) => ({ label: l, hint: "Do it", run: fn }));
  palItems = [...cmds.slice(0, t ? 6 : 3), ...pages_.slice(0, t ? 8 : 6), ...extra];
  palSel = 0;
  $("#palList").innerHTML = palItems.length ? palItems.map((it, i) => `<div class="pal-item" data-i="${i}" role="option"><span>${esc(it.label)}</span><small>${esc(it.hint)}</small></div>`).join("")
    : `<div class="pal-empty">Nothing matches. Try a store name to search your transactions.</div>`;
  $$(".pal-item").forEach(el => {
    el.onmouseenter = () => { palSel = +el.dataset.i; paintSel(); };
    el.onclick = () => { const it = palItems[+el.dataset.i]; closePalette(); it.run(); };
  });
  paintSel();
}
function paintSel() { $$(".pal-item").forEach((el, i) => el.classList.toggle("on", i === palSel)); const on = $(".pal-item.on"); if (on) on.scrollIntoView({ block: "nearest" }); }
async function palSearch(text) {
  if (!$("#pal") || text.trim().length < 2) return;
  try {
    const r = await api(`/api/transactions?q=${encodeURIComponent(text.trim())}&limit=6`);
    const extra = r.rows.map(t => ({ label: `${t.payee || t.description}  ${money(t.amount, { sign: t.amount > 0 })}`, hint: fmtDate(t.date), run: () => editTxModal(t) }));
    if (r.total > 6) extra.push({ label: `See all ${r.total} matches for "${text.trim()}"`, hint: "Search", run: () => { state.txFilters.q = text.trim(); location.hash = "#/transactions"; } });
    if ($("#pal") && $("#palQ").value === text) renderPal(text, extra);
  } catch (e) { /* ignore */ }
}
document.addEventListener("keydown", e => {
  const typing = /INPUT|TEXTAREA|SELECT/.test((document.activeElement || {}).tagName || "");
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); $("#pal") ? closePalette() : openPalette(); return; }
  if (typing || e.ctrlKey || e.metaKey || e.altKey || !$("#modal").classList.contains("hidden")) return;
  if (e.key === "/") { e.preventDefault(); openPalette(); }
  else if (e.key.toLowerCase() === "h" && !$("#pal")) togglePrivacy();
});

/* ---------- sidebar extras ---------- */
(() => {
  const foot = $(".side-foot");
  foot.insertAdjacentHTML("afterbegin", `<button class="side-k" id="palBtn">${ic("search")}<span>Search</span><kbd>Ctrl K</kbd></button>
    <button class="side-k" id="privBtn">${ic(state.privacy ? "eyeoff" : "eye")}${state.privacy ? "Show numbers" : "Hide numbers"}<kbd>H</kbd></button>`);
  $("#palBtn").onclick = openPalette;
  $("#privBtn").onclick = togglePrivacy;
})();

/* ---------- Needs you / actions ---------- */
const ACT_TONE = { dispute: "red", bill: "amber", pay: "amber", return: "amber", refund: "blue", subscription: "blue", track: "blue",
  billoff: "blue", deal: "green", categorize: "muted" };
function actionCard(a, compact) {
  return `<div class="need tone-${ACT_TONE[a.kind] || "muted"}" data-key="${esc(a.key)}">
    <div class="need-body"><b>${esc(a.title)}</b><span>${esc(a.detail)}</span></div>
    <div class="need-go">${compact ? `<button class="btn small ghost" data-open="${esc(a.key)}">Open</button>` : ""}</div></div>`;
}
function bindActions(root, list, after) {
  $$("[data-open]", root).forEach(el => el.onclick = () => actionModal(list.find(a => a.key === el.dataset.open), after));
}
async function resolveAction(a, status) {
  await api("/api/actions/resolve", { key: a.key, status, do: a.do, payload: a.payload, radar_key: a.radar_key, vault_id: a.vault_id });
}
function actionModal(a, after) {
  if (!a) return;
  const doLabel = { bill_off: "Turn the bill off", track_sub: "Track it as a bill" }[a.do] || "Done";
  openModal(`<h2>${esc(a.title)}</h2><p class="muted" style="margin-top:-4px">${esc(a.detail)}</p>
    ${a.draft ? `<label class="field">Ready-to-send message (edit anything)<textarea id="aDraft" rows="11">${esc(a.draft)}</textarea></label>
      <div class="row" style="margin-top:8px"><button class="btn ghost small" id="aCopy">Copy message</button>
      ${a.link ? `<a class="btn ghost small" href="${esc(safeUrl(a.link))}" target="_blank" rel="noopener">${esc(a.link_label || "Open")}</a>` : ""}</div>
      <div class="muted tiny" style="margin-top:8px">For a bank or card charge you don't recognize, call the number on the back of your card or use the dispute option in the bank's app, and paste this in.</div>`
      : a.link ? `<a class="btn ghost" href="${esc(safeUrl(a.link))}" ${a.link.startsWith("#") ? "" : `target="_blank" rel="noopener"`} id="aLink">${esc(a.link_label || "Open")}</a>` : ""}
    <div class="actions">
      <button class="btn ghost" id="aDismiss" style="margin-right:auto">${a.kind === "dispute" ? "It was me" : "Dismiss"}</button>
      <button class="btn ghost" id="aSnooze">Remind me in 3 days</button>
      <button class="btn" id="aDone">${a.kind === "dispute" ? "I sent the dispute" : doLabel}</button></div>`);
  if ($("#aCopy")) $("#aCopy").onclick = async () => { try { await navigator.clipboard.writeText($("#aDraft").value); toast("Copied. Paste it into the bank's message or chat."); } catch (e) { $("#aDraft").select(); toast("Press Ctrl+C to copy.", true); } };
  if ($("#aLink") && a.link.startsWith("#")) $("#aLink").onclick = () => closeModal();
  const fin = async (status, msg) => { try { await resolveAction(a, status); closeModal(); toast(msg); after ? after() : route(); refreshBadges(); } catch (e) { toast(e.message, true); } };
  $("#aDone").onclick = () => fin("done", a.do === "bill_off" ? "Bill turned off." : a.do === "track_sub" ? "Tracking it now." : "Done. Nice.");
  $("#aDismiss").onclick = () => fin("dismissed", a.kind === "dispute" ? "Marked as yours." : "Dismissed.");
  $("#aSnooze").onclick = () => fin("snoozed", "Backer will bring it back in 3 days.");
}

/* ---------- small charts for v4 ---------- */
function cashStackSvg(c) {
  const left = Math.max(0, c.left);
  const bills = Math.min(36, Math.ceil(left / 20));
  const spentBills = Math.min(36, Math.ceil(Math.max(0, Math.min(c.spent, c.allowance)) / 20));
  const W = 230, H = 190, bw = 150, bh = 66;
  let g = "";
  for (let k = 0; k < bills; k++) {
    const r = ((k * 37) % 7 - 3) * 0.9, x = (W - bw) / 2 + ((k * 13) % 5 - 2) * 2, y = H - bh - 8 - k * 3.2;
    const top = k === bills - 1;
    g += `<g class="bill${top ? " top" : ""}" style="--d:${k * 18}ms" transform="translate(${x},${y}) rotate(${r} ${bw / 2} ${bh / 2})">
      <rect width="${bw}" height="${bh}" rx="5"/><rect x="6" y="6" width="${bw - 12}" height="${bh - 12}" rx="3" class="in"/>
      ${top ? `<circle cx="${bw / 2}" cy="${bh / 2}" r="17" class="seal"/><text x="${bw / 2}" y="${bh / 2 + 6}" text-anchor="middle" class="d">$20</text>
      <text x="14" y="22" class="c">20</text><text x="${bw - 14}" y="${bh - 12}" text-anchor="end" class="c">20</text>` : ""}</g>`;
  }
  if (!bills) g = `<text x="${W / 2}" y="${H / 2}" text-anchor="middle" class="empty-t">Empty for this week</text>`;
  return `<svg viewBox="0 0 ${W} ${H}" class="cash-svg" role="img" aria-label="${bills} twenty-dollar bills left, ${spentBills} spent">${g}</svg>`;
}

/* ---------- Home: the Wallet ---------- */
const FINISH = ["f-midnight", "f-graphite", "f-sodium", "f-teal"];
function ghostCaption(g, which) {
  const other = which === "best" ? g.best : g.ghost;
  if (!other.length) return `<span class="muted">Last month shows here once you have one.</span>`;
  const at = other[Math.min(g.day, other.length) - 1] || 0;
  const lead = at - g.you_now;
  const name = which === "best" ? `your best month (${esc(g.best_name)})` : `${esc(g.ghost_name)}`;
  return lead >= 0 ? `<span class="pos">${money(lead)} less than ${name} by this day.</span> <span class="muted">Spent ${money(g.you_now)} so far vs ${money(at)}.</span>`
    : `<span class="red">${money(-lead)} more than ${name} by this day.</span> <span class="muted">Spent ${money(g.you_now)} so far vs ${money(at)}.</span>`;
}

/* ---------- To do (actions) page ---------- */
pages.actions = async () => {
  const r = await api("/api/actions");
  main.innerHTML = `<div class="head"><div><h1>To do</h1><div class="muted">Backer gets each move ready: the dispute message, the cancel link, the bill to turn off. You decide. Nothing touches your bank without you.</div></div></div>
    ${r.actions.length ? `<div class="need-list">${r.actions.map(a => actionCard(a, true)).join("")}</div>`
      : `<div class="card empty"><b>All clear</b>Nothing needs you right now. Backer checks again every time you open it.</div>`}`;
  bindActions(main, r.actions, () => route());
  setBadge("actions", r.count);
};

/* settings, other pages in app5.js; first route + badges run there */

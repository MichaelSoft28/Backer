/* Menu, top bar and the Home page. */
"use strict";

/* ---------- navigation: 7 places ---------- */
Object.assign(ICONS, {
  wallet: '<rect x="3" y="6" width="18" height="13" rx="2.5"/><path d="M3 10h18M16 15h2"/>',
  insight: '<path d="M4 19V10M10 19V5M16 19v-7M22 19H2"/>',
  future: '<path d="M3 17c4 0 5-9 9-9s5 4 9-2"/><path d="M3 17c4 0 6-3 9-3s6 4 9 5" opacity=".55"/><circle cx="3" cy="17" r="1.4"/>',
  bell: '<path d="M18 8a6 6 0 1 0-12 0c0 7-3 8-3 8h18s-3-1-3-8"/><path d="M13.7 20a2 2 0 0 1-3.4 0"/>',
});
$("nav").innerHTML = [["dashboard", "grid", "Home"], ["accounts", "wallet", "Wallet"], ["income", "arrowup", "Income"], ["budgets", "pie", "Plan"], ["futures", "future", "Futures"],
  ["radar", "radar", "Radar"], ["flow", "insight", "Insights"], ["settings", "gear", "Settings"]]
  .map(([p, i, l]) => `<a href="#/${p}" data-page="${p}"><i class="ic"><svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[i] || ""}</svg></i>${l}</a>`).join("");
/* ---------- look & feel preferences ---------- */
function applyLook() {
  document.body.classList.toggle("large", store("backer-text") === "large");
  document.body.classList.toggle("calm", store("backer-motion") === "calm");
}
applyLook();
const calmMotion = () => reduceMotion || document.body.classList.contains("calm");

/* ---------- money shown with small cents, everywhere numbers are big ---------- */
const CENTS_SEL = ".stat, .h5-chip .v, .o-big, td.amt, .wc-bal, .dr-bal, .al-amt, .rq-amt, .f5-bal, .gl-big, .story-v, .tm-total";
function centsPass(root) {
  if (state.privacy) return;
  $$(CENTS_SEL, root).forEach(el => {
    if (el.dataset.c) return;
    el.dataset.c = "1";
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(n => {
      const m = /^(.*?\$[\d,]+)(\.\d\d)(.*)$/s.exec(n.nodeValue);
      if (!m || (n.parentElement && n.parentElement.classList.contains("cents"))) return;
      const frag = document.createDocumentFragment();
      frag.append(m[1]);
      const s = document.createElement("span"); s.className = "cents"; s.textContent = m[2];
      frag.append(s, m[3]);
      n.replaceWith(frag);
    });
  });
}

/* ---------- top bar: search, Ask, To do bell ---------- */
state.todoCount = 0;
function setBadge (page, n) {
  if (page === "actions") { state.todoCount = n || 0; const c = $("#tbCount"); if (c) { c.textContent = n > 9 ? "9+" : n; c.hidden = !n; } }
};
function topbar() {
  return `<div class="topbar">
    <button class="tb-btn" id="tbSearch" aria-label="Search">${ic("search")}<span class="hide-sm">Search</span><kbd>Ctrl K</kbd></button>
    <a class="tb-btn" href="#/ask">${ic("spark")}<span class="hide-sm">Ask Backer</span></a>
    <button class="tb-btn" id="tbBell" aria-label="To do" aria-expanded="false">${ic("bell")}<span class="tb-count" id="tbCount" ${state.todoCount ? "" : "hidden"}>${state.todoCount > 9 ? "9+" : state.todoCount}</span></button>
  </div>`;
}
async function toggleBell() {
  const old = $(".bell-panel");
  if (old) { old.remove(); $("#tbBell").setAttribute("aria-expanded", "false"); return; }
  const bar = $(".topbar");
  bar.insertAdjacentHTML("beforeend", `<div class="bell-panel" role="dialog" aria-label="To do"><div class="bell-head"><b>To do</b><a class="tiny" href="#/actions">See all</a></div><div id="bellList" class="muted tiny" style="padding:12px">Loading…</div></div>`);
  $("#tbBell").setAttribute("aria-expanded", "true");
  try {
    const r = await api("/api/actions");
    setBadge("actions", r.count);
    $("#bellList").outerHTML = r.actions.length ? `<div id="bellList">${r.actions.slice(0, 6).map(a => actionCard(a, true)).join("")}</div>`
      : `<div id="bellList" class="muted" style="padding:14px 12px">All clear. Nothing needs you right now.</div>`;
    bindActions($(".bell-panel"), r.actions, () => { route(); refreshBadges(); });
  } catch (e) { $("#bellList").textContent = e.message; }
}
document.addEventListener("click", e => {
  if (!$(".bell-panel")) return;
  if (!e.target.closest(".bell-panel") && !e.target.closest("#tbBell")) { $(".bell-panel").remove(); }
});
const _after5 = window.afterRender;
window.afterRender = page => {
  _after5(page);
  if (!$(".topbar", main)) {
    main.insertAdjacentHTML("afterbegin", topbar());
    $("#tbSearch").onclick = openPalette;
    $("#tbBell").onclick = toggleBell;
  }
  if (state.demo && !$("#demoBar")) {
    document.body.insertAdjacentHTML("afterbegin", `<div id="demoBar" role="note"><span><b>Sample data.</b> A made-up person's money, in a throwaway copy.</span><button class="linkish" id="demoQuit">Close the sample</button></div>`);
    document.body.classList.add("demo");
    $("#demoQuit").onclick = async () => { try { await api("/api/system/quit", {}); } catch (e) { /* it closed */ } document.body.innerHTML = `<div class="demo-bye"><h1>Sample closed</h1><p>You can close this tab.</p></div>`; };
  }
  centsPass(main);
  if (state.vtCard) {
    const el = $(`.wcard[data-card="${CSS.escape(state.vtCard)}"], .card5[data-card="${CSS.escape(state.vtCard)}"]`, main);
    if (el) el.style.viewTransitionName = "acct-card";
    setTimeout(() => { if (el) el.style.viewTransitionName = ""; }, 900);
    state.vtCard = null;
  }
};

/* ---------- page changes with view transitions ---------- */
const _route5 = route;
route = function () {
  if (!document.startViewTransition || calmMotion()) return _route5();
  try {
    const vt = document.startViewTransition(() => _route5());
    return vt.updateCallbackDone.catch(() => {});
  } catch (e) { return _route5(); }
};

/* ---------- odometer ---------- */
function odoHTML(text) {
  const [whole, cents] = text.split(".");
  const digit = ch => `<span class="odo-d"><span class="odo-s" data-d="${ch}">${"0123456789".split("").map(n => `<span>${n}</span>`).join("")}</span></span>`;
  const part = s => s.split("").map(ch => /\d/.test(ch) ? digit(ch) : `<span>${esc(ch)}</span>`).join("");
  return part(whole) + (cents != null ? `<span class="cents odo-c">.${part(cents)}</span>` : "");
}
function runOdo(el, text, from) {
  if (state.privacy) { el.textContent = text; return; }
  el.innerHTML = odoHTML(text);
  const strips = $$(".odo-s", el);
  const fromDigits = (from || "").replace(/[^\d]/g, "").padStart(strips.length, "0").slice(-strips.length);
  strips.forEach((s, i) => { s.style.transition = "none"; s.style.transform = `translateY(-${(from == null ? 0 : +fromDigits[i]) * 10}%)`; });
  void el.offsetWidth;
  strips.forEach((s, i) => {
    s.style.transition = "";
    s.style.transitionDelay = calmMotion() ? "0ms" : (i * 45) + "ms";
    s.style.transform = `translateY(-${+s.dataset.d * 10}%)`;
  });
}

/* ---------- weather icons (drawn, not emoji) ---------- */
const WX = {
  sunny: '<svg viewBox="0 0 24 24" stroke="#FFB547"><circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M5.6 18.4 7 17M17 7l1.4-1.4"/></svg>',
  partly: '<svg viewBox="0 0 24 24" stroke="#C9D3E6"><path d="M8 7.5A4 4 0 0 1 15 6" stroke="#FFB547"/><path d="M7 19h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 2A3 3 0 0 0 7 19z"/></svg>',
  cloudy: '<svg viewBox="0 0 24 24" stroke="#C9D3E6"><path d="M7 18h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 2A3 3 0 0 0 7 18z"/></svg>',
  rain: '<svg viewBox="0 0 24 24" stroke="#8AB4FF"><path d="M7 15h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 2A3 3 0 0 0 7 15z"/><path d="M9 18l-1 2M13 18l-1 2M17 18l-1 2"/></svg>',
  storm: '<svg viewBox="0 0 24 24" stroke="#FF6B7D"><path d="M7 15h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 2A3 3 0 0 0 7 15z"/><path d="M12 15l-2 4h3l-2 3"/></svg>',
};

/* ---------- the Home deck: stacked cards that flip ---------- */
function sparkPts(series, w = 130, h = 40) {
  if (!series || series.length < 2) return "";
  const mn = Math.min(...series), mx = Math.max(...series), span = mx - mn || 1;
  return series.map((v, i) => `${(i / (series.length - 1) * w).toFixed(1)},${(h - 4 - (v - mn) / span * (h - 8)).toFixed(1)}`).join(" ");
}
function card5(a, i, back) {
  const L = cardLook(a, i);
  const owed = a.kind === "credit";
  const bal = owed ? -a.balance : a.balance;
  const b = back || { spent: 0, series: [], recent: [] };
  const backLabel = a.kind === "credit" ? "Owed" : a.kind === "retirement" ? "Value" : a.kind === "investment" ? "Value" : "Spent this month";
  const backValue = a.kind === "credit" ? money(-a.balance) : (a.kind === "retirement" || a.kind === "investment") ? money(a.balance) : money(b.spent);
  return `<button class="card5" data-card="${esc(a.id)}" aria-label="${esc(a.name)}, ${esc(money(a.balance))}. Click to flip">
    <span class="wc-in">
      <span class="face front f-${L.finish}${L.dark ? " dark-t" : ""}" ${L.pattern ? `data-pat="${L.pattern}"` : ""} style="${L.style}">
        <span class="f5-top"><span class="f5-org">${esc(L.label || a.org || a.name)}</span><span class="f5-bal">${money(bal)}${owed ? "<small>owed</small>" : ""}</span></span>
        <span class="f5-mid">${L.chip ? `<svg class="wc-chip" viewBox="0 0 24 24">${ICONS.chip}</svg>` : ""}<svg class="wc-wave" viewBox="0 0 24 24"><path d="M8 7a7 7 0 0 1 0 10M12 5a10 10 0 0 1 0 14M16 3a13 13 0 0 1 0 18"/></svg></span>
        <span class="f5-bot"><span class="f5-name">${esc(a.name)}</span><span class="f5-sub">${esc(kindSub(a))}</span></span>
      </span>
      <span class="face back">
        <span class="f5-top"><span class="f5-name" style="font-size:20px">${esc(a.name)}</span><span class="muted tiny">${new Date().toLocaleDateString("en-US", { month: "long" })}</span></span>
        <span class="f5-bot" style="align-items:flex-end"><span><span class="muted tiny" style="display:block">${backLabel}</span><span class="f5-bal" style="font-size:30px">${backValue}</span></span>
          <svg width="130" height="40" viewBox="0 0 130 40" aria-hidden="true"><polyline points="${sparkPts(b.series)}" fill="none" stroke="#FFB547" stroke-width="2"/></svg></span>
        ${(b.recent || []).map(r => `<span class="f5-row"><span>${esc(r.payee || r.description)}</span><span>${money(r.amount, { sign: r.amount > 0 })}</span></span>`).join("") || `<span class="muted tiny">No activity yet.</span>`}
      </span>
    </span>
  </button>`;
}
function setupDeck5(accts, backs) {
  const box = $("#deck5");
  if (!box) return;
  const cards = $$(".card5", box);
  const acts = $("#deck5Act");
  let open = -1;
  const lay = () => {
    if (!cards.length) return;
    const ch = cards[0].offsetHeight || 260, step = 58, extra = ch - 52;
    cards.forEach((c, i) => {
      c.style.top = (i * step + (open >= 0 && i > open ? extra + 52 : 0)) + "px";
      c.style.zIndex = i === open ? 40 : i + 1;
      c.classList.toggle("flip", i === open);
      c.setAttribute("aria-pressed", i === open ? "true" : "false");
    });
    const base = (cards.length - 1) * step + ch;
    box.style.height = (base + (open >= 0 && open < cards.length - 1 ? extra + 52 : 0) + (open >= 0 ? 56 : 0)) + "px";
    if (acts) {
      acts.hidden = open < 0;
      if (open >= 0) acts.style.top = (open * step + ch + 12) + "px";
    }
  };
  cards.forEach((c, i) => {
    attachTilt(c);
    c.onclick = () => { open = open === i ? -1 : i; lay(); };
  });
  if (acts) {
    $("#d5Open").onclick = () => {
      const c = cards[open]; if (!c) return;
      c.style.viewTransitionName = "acct-card";
      state.vtCard = c.dataset.card;
      location.hash = "#/accounts";
    };
    $("#d5Custom").onclick = () => { const a = accts[open]; if (a) cardDesigner(a, open); };
    $("#d5Tx").onclick = () => { const a = accts[open]; if (a) { state.txFilters.account = a.id; location.hash = "#/transactions"; } };
  }
  lay();
  new ResizeObserver(lay).observe(box);
}

// same card colors everywhere: the index the Wallet page gives each account
function walletIdx(list) {
  const m = {}; let n = 0;
  ["cash", "savings", "credit", "investment", "retirement"].forEach(k => list.filter(a => (a.kind || "cash") === k).forEach(a => { m[a.id] = n++; }));
  return m;
}

/* ---------- this month vs last month ---------- */
function monthChart(g) {
  const n = g.days_in_month, W = 1000, H = 240, L = 60;
  const max = Math.max(100, ...g.ghost, ...g.you) * 1.1;
  const X = i => L + i * ((W - L - 20) / Math.max(n - 1, 1)), Y = v => H - 12 - v / max * (H - 30);
  const path = arr => arr.map((v, i) => (i ? "L" : "M") + X(i).toFixed(1) + "," + Y(v).toFixed(1)).join(" ");
  const ticks = [max / 3, max * 2 / 3].map(v => Math.round(v / 50) * 50);
  const ti = g.you.length - 1, gx = X(ti);
  const gAt = g.ghost.length ? g.ghost[Math.min(ti, g.ghost.length - 1)] : null;
  return `<svg viewBox="0 0 ${W} ${H}" class="chart5" role="img" aria-label="Spending this month compared with ${esc(g.ghost_name)}">
    ${ticks.map(v => `<line x1="${L}" x2="${W}" y1="${Y(v)}" y2="${Y(v)}" stroke="rgba(150,175,230,.08)"/><text x="0" y="${Y(v) + 5}" fill="#9AA8C2" font-size="15">${money(v, { whole: true })}</text>`).join("")}
    ${g.ghost.length ? `<path d="${path(g.ghost)}" fill="none" stroke="#6E7FA3" stroke-width="2.5" stroke-dasharray="7 7"/>` : ""}
    <path d="${path(g.you)}" class="draw-path" pathLength="1" fill="none" stroke="#FFB547" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
    <line x1="${gx}" x2="${gx}" y1="10" y2="${H - 6}" stroke="rgba(238,242,248,.16)" stroke-dasharray="3 4"/>
    <circle cx="${gx}" cy="${Y(g.you[ti] || 0)}" r="7" fill="#FFB547" stroke="#0D1424" stroke-width="3"/>
    ${gAt != null ? `<text x="${gx + 14}" y="${Y(gAt) - 10}" fill="#9AA8C2" font-size="15">${esc(g.ghost_name)}</text>` : ""}
    <text x="${gx + 14}" y="${Y(g.you[ti] || 0) + 26}" fill="#FFB547" font-size="15" font-weight="600">You</text>
  </svg>`;
}

/* ---------- Home ---------- */
pages.dashboard = async () => {
  const [d, h, backs] = await Promise.all([api("/api/dashboard"), api("/api/home").catch(() => ({})), api("/api/cards/backs").catch(() => ({}))]);
  state.dash = d;
  if (!d.accounts.length) return renderWelcome();
  if (h.wage) state.wage = h.wage.rate || 0;
  const order = { cash: 0, savings: 1, credit: 2, investment: 3, retirement: 4 };
  const accts = [...d.accounts].filter(a => !a.hidden).sort((a, b) => (order[a.kind] ?? 0) - (order[b.kind] ?? 0) || (a.kind === "credit" ? a.balance - b.balance : b.balance - a.balance));
  const widx = walletIdx(d.accounts);
  const s = d.safe, cash = accts.filter(a => a.kind === "cash"), cashTotal = s.cash;
  const savings = accts.filter(a => a.kind === "savings").reduce((t, a) => t + a.balance, 0);
  const w = h.weather, gh = h.ghost, inv = d.invest;
  const nw = d.networth.length ? d.networth[d.networth.length - 1].value : 0;
  const nwMonth = d.networth_month || 0;
  const hr = new Date().getHours();
  const hello = hr < 5 ? "Up late" : hr < 12 ? "Good morning" : hr < 18 ? "Good afternoon" : "Good evening";
  const acts = (h.actions || []).slice(0, 3);
  // what's new since you last looked
  let seen = [];
  try { seen = JSON.parse(sessionStorage.getItem("backer-seen") || "null"); } catch (e) { seen = null; }
  const fresh = seen ? d.recent.filter(t => !seen.includes(t.id)) : [];
  try { sessionStorage.setItem("backer-seen", JSON.stringify(d.recent.map(t => t.id))); } catch (e) { /* ignore */ }
  const weekCond = x => x.pay.length ? "c-pay" : x.cond === "storm" ? "c-storm" : "";
  main.innerHTML = `
  <div class="h5-top">
    <div><div class="muted">${new Date().toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" })}</div>
      <h1>${hello}${comma()}</h1></div>
    <div class="row">${d.sync.connected ? `<button class="btn ghost" id="syncNow">Sync now</button>` : ""}<button class="btn" id="addCash">+ Add spending</button></div>
  </div>

  <section class="h5-money" aria-labelledby="h5m">
    <div>
      <div class="h5-label" id="h5m">Cash you can spend</div>
      <div class="odo" id="odo" aria-label="${esc(money(cashTotal))}">${money(cashTotal)}</div>
      <div class="muted">${cash.map(a => esc(a.name)).join(" and ")}${savings ? `. <span style="color:#C9D3E6">${money(savings)} in savings</span> is kept out of this number.` : "."}
        ${d.sync.result && d.sync.result.startsWith("Sync failed") ? ` <a href="#/settings" class="red">Bank sync failed</a>` : ""}</div>
      <div class="h5-chips">
        <div class="h5-chip"><div class="muted tiny">Safe to spend</div><div class="v ${s.safe < 0 ? "red" : ""}">${money(s.safe)}</div><div class="muted tiny">${money(s.per_day, { whole: true })} a day ${s.payday ? `until payday, ${fmtDate(s.payday, { month: "short", day: "numeric" })}` : "for 30 days"}</div></div>
        <div class="h5-chip"><div class="muted tiny">Net worth</div><div class="v">${money(nw)}</div><div class="tiny ${nwMonth >= 0 ? "pos" : "red"}">${nwMonth >= 0 ? "▲" : "▼"} ${money(Math.abs(nwMonth), { whole: true })} this month</div></div>
        ${inv && inv.has ? `<a class="h5-chip" href="#/invest"><div class="muted tiny">${accts.some(a => a.kind === "retirement") ? "Investments + Roth" : "Investments"}</div><div class="v">${money(inv.total)}</div><div class="tiny ${inv.day_change >= 0 ? "pos" : "red"}">${inv.day_change >= 0 ? "▲" : "▼"} ${money(Math.abs(inv.day_change))} today</div></a>` : ""}
      </div>
    </div>
    <div style="position:relative">
      <div class="deck5" id="deck5">${accts.map(a => card5(a, widx[a.id] || 0, backs[a.id])).join("")}
        <div class="deck5-actions" id="deck5Act" hidden><button class="btn small" id="d5Open">Open in Wallet</button><button class="btn ghost small" id="d5Tx">Transactions</button><button class="btn ghost small" id="d5Custom">Customize card</button></div>
      </div>
      <div class="muted tiny" style="margin-top:6px">Click a card to flip it.</div>
    </div>
  </section>

  <section class="h5-sec reveal" aria-labelledby="h5t">
    <div class="row between"><h2 id="h5t">Today</h2>${h.actions_count > 3 ? `<a class="tiny" href="#/actions">All ${h.actions_count} in To do</a>` : ""}</div>
    <div class="h5-today">
      <div class="card h5-needs">${acts.length ? acts.map(a => actionCard(a, true)).join("") : `<div class="muted" style="padding:14px">Nothing needs you today. Nice.</div>`}</div>
      ${w ? `<div class="card"><div class="row" style="gap:12px;align-items:center;flex-wrap:nowrap"><span class="wx5" style="display:block;margin:0">${WX[w.cond] || WX.sunny}</span>
        <div><div style="font-weight:600;font-size:18px">${esc(state.privacy ? w.headline.replace(/\$[\d,.]+/g, "$•••") : w.headline)}</div>
        <div class="muted tiny">${esc(state.privacy ? "" : w.line.replace(w.headline, "").trim()) || `You usually spend ${money(w.usual, { whole: true })} a day.`}</div></div></div>
        <div class="wx5">${w.days.map((x, i) => `<div class="${weekCond(x)} ${i === 0 ? "today" : ""}" title="${esc([...x.bills.map(b => b.name + " " + money(b.amount)), ...x.pay.map(p => p.name + " payday")].join(", ") || "Nothing scheduled")}">
          <small>${esc(x.day)}</small>${WX[x.cond] || WX.sunny}<span class="n">${x.bills.length ? (x.bills.length > 1 ? x.bills.length + " bills" : esc(x.bills[0].name)) : x.pay.length ? "Payday" : ""}</span></div>`).join("")}</div></div>` : ""}
    </div>
  </section>

  ${gh ? `<section class="h5-sec reveal" aria-labelledby="h5mo">
    <div class="row between wrap"><h2 id="h5mo">This month</h2><div>${ghostCaption(gh, "ghost")}</div></div>
    <div class="card" style="padding:20px 20px 12px">${monthChart(gh)}</div>
  </section>` : ""}

  <section class="h5-sec reveal">
    <button class="toggle5 ${fresh.length ? "open" : ""}" id="actToggle" aria-expanded="${fresh.length ? "true" : "false"}">Recent activity${fresh.length ? `<span class="new-pill">${fresh.length} new</span>` : ""}<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></button>
    <div id="actBox" class="card reveal-open" style="margin-top:12px" ${fresh.length ? "" : "hidden"}>${txTable(d.recent)}<div style="margin-top:10px"><a class="tiny" href="#/transactions">See all transactions</a></div></div>
  </section>`;

  bindTxTable(main, d.recent);
  bindActions(main, h.actions || []);
  $("#addCash").onclick = addCashModal;
  if ($("#syncNow")) $("#syncNow").onclick = syncWithShuffle;
  $("#actToggle").onclick = () => {
    const box = $("#actBox"), open = box.hidden;
    box.hidden = !open; box.classList.remove("reveal-open"); void box.offsetWidth; box.classList.add("reveal-open");
    $("#actToggle").classList.toggle("open", open); $("#actToggle").setAttribute("aria-expanded", open ? "true" : "false");
  };
  if (fresh.length) {
    const ids = new Set(fresh.map(t => t.id));
    $$("#actBox tbody tr").forEach((tr, i) => { if (d.recent[i] && ids.has(d.recent[i].id)) tr.classList.add("newrow"); });
  }
  // the cash number rolls in; a change since you last looked flashes green or red
  const text = money(cashTotal);
  const last = sessionStorage.getItem("backer-cash");
  runOdo($("#odo"), text, last == null ? null : last);
  if (last != null && last !== text && !state.privacy) {
    const up = parseFloat(text.replace(/[^\d.-]/g, "")) > parseFloat(last.replace(/[^\d.-]/g, ""));
    $("#odo").classList.add(up ? "up" : "down");
  }
  try { sessionStorage.setItem("backer-cash", text); } catch (e) { /* ignore */ }
  setupDeck5(accts, backs);
  setBadge("actions", h.actions_count);
};

async function syncWithShuffle() {
  const b = $("#syncNow");
  if (b) { b.disabled = true; b.textContent = "Syncing…"; }
  if (!calmMotion()) $$(".card5").forEach((c, i) => { c.style.animationDelay = (i * 80) + "ms"; c.classList.remove("shuffle"); void c.offsetWidth; c.classList.add("shuffle"); });
  try {
    const [r] = await Promise.all([api("/api/simplefin/sync", {}), new Promise(res => setTimeout(res, calmMotion() ? 0 : 950))]);
    toast(r.message);
    route();
  } catch (e) { toast(e.message, true); if (b) { b.disabled = false; b.textContent = "Sync now"; } }
}

/* ---------- budgets page: this week's spending money (moved from Home) ---------- */
const _budgets5 = pages.budgets;
pages.budgets = async () => {
  await _budgets5();
  try {
    const cs = await api("/api/cash");
    const head = $(".head", main);
    if (head) head.insertAdjacentHTML("afterend", `<div class="card" style="margin-bottom:14px"><div class="row between"><h2>Spending money this week</h2><span class="muted tiny">${esc(cs.how)}</span></div>
      <div class="cash-wrap" style="grid-template-columns:150px 1fr;max-width:560px">${cashStackSvg(cs)}
      <div><div class="stat ${cs.left < 0 ? "red" : ""}">${money(cs.left)}</div><div class="muted tiny">left of ${money(cs.allowance)} · ${cs.days_left} day${cs.days_left === 1 ? "" : "s"} to go</div>
      ${cs.left < 0 ? `<div class="tiny red" style="margin-top:6px">Over by ${money(-cs.left)} this week.</div>` : ""}</div></div></div>`);
    centsPass(main);
  } catch (e) { /* optional */ }
};

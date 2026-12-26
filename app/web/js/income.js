/* Income, forecast and investments, plus the menu groups. */
"use strict";

/* ---------- navigation groups: 8 nav items, related pages become tabs ---------- */
const GROUPS = [
  { nav: "dashboard", tabs: [] },
  { nav: "accounts", tabs: [["accounts", "Accounts"], ["transactions", "Transactions"], ["invest", "Investments"], ["roth", "Roth IRA"]] },
  { nav: "income", tabs: [["income", "Income"], ["offers", "Job offers"]] },
  { nav: "futures", tabs: [["futures", "Futures"], ["forecast", "Day by day"]] },
  { nav: "budgets", tabs: [["budgets", "Budgets"], ["goals", "Goals"], ["bills", "Bills"], ["subscriptions", "Subscriptions"], ["payoff", "Debt payoff"]] },
  { nav: "radar", tabs: [["radar", "Weird charges"], ["wishlist", "Wishlist"]] },
  { nav: "flow", tabs: [["flow", "Money flow"], ["timemachine", "Time machine"], ["recap", "Weekly recap"]] },
  { nav: "settings", tabs: [] },
  { nav: "ask", tabs: [] },
  { nav: "actions", tabs: [] },
];
window.afterRender = page => {
  const g = GROUPS.find(x => x.nav === page || x.tabs.some(t => t[0] === page)) || GROUPS[0];
  $$("nav a").forEach(a => a.classList.toggle("active", a.dataset.page === g.nav));
  if (g.tabs.length > 1 && !$(".tabs", main)) {
    main.insertAdjacentHTML("afterbegin", `<div class="tabs" role="tablist">${g.tabs.map(([p, label]) =>
      `<a href="#/${p}" role="tab" class="${p === page ? "on" : ""}" aria-selected="${p === page}">${esc(label)}</a>`).join("")}</div>`);
  }
};

function pct(n) { return (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n || 0).toFixed(2) + "%"; }
function ago(stamp) {
  if (!stamp) return "never";
  const d = new Date(stamp.replace(" ", "T"));
  const m = Math.round((Date.now() - d) / 60000);
  if (m < 2) return "just now";
  if (m < 60) return m + " min ago";
  if (m < 60 * 24) return Math.round(m / 60) + " hr ago";
  return fmtDate(stamp.slice(0, 10));
}
const SCHED = { weekly: "Every week", biweekly: "Every other week", semimonthly: "Twice a month (15th + last day)", monthly: "Once a month", per_shift: "Per shift", irregular: "Whenever (irregular)" };

/* ---------- Home ---------- */

/* ---------- Income (any job) ---------- */
pages.income = async () => {
  const r = await api("/api/income");
  const st = r.stability, next = r.upcoming[0];
  main.innerHTML = `
  <div class="head"><div><h1>Income</h1><div class="muted">Every way money comes in: jobs, shifts, side hustles. Change jobs any time and the plan follows.</div></div>
    <button class="btn" id="addSrc">+ Add income</button></div>
  <div class="grid g4">
    <div class="card"><div class="stat-label">Average per month</div><div class="stat">${money(st.avg)}</div><div class="muted tiny">${st.count ? `over ${st.count} full month${st.count === 1 ? "" : "s"}` : "needs one full month"}</div></div>
    <div class="card"><div class="stat-label">How steady it is</div><div class="stat">${st.score == null ? "—" : st.score + "/100"}</div><div class="muted tiny">${esc(st.label)}${st.zero_months ? `, ${st.zero_months} month${st.zero_months > 1 ? "s" : ""} with no pay` : ""}</div></div>
    <div class="card"><div class="stat-label">Safe monthly "salary"</div><div class="stat pos">${money(st.salary, { whole: true })}</div><div class="muted tiny">Budget with this; let good months fill a buffer</div></div>
    <div class="card"><div class="stat-label">Next payday</div><div class="stat">${next ? money(next.amount) : "—"}</div><div class="muted tiny">${next ? `${esc(next.source)}, ${fmtDate(next.date, { weekday: "short", month: "short", day: "numeric" })}` : "Add a schedule to see it"}</div></div>
  </div>

  <h2 style="margin:22px 0 10px">Where it comes from</h2>
  <div class="grid g3">
    ${r.sources.map(s => `<div class="card src ${s.active ? "" : "off"}">
      <div class="row between"><div><b style="font-family:var(--cond);font-size:22px">${esc(s.name)}</b><div class="muted tiny">${esc(SCHED[s.schedule] || s.schedule)}${s.active ? "" : ", turned off"}</div></div>
        <button class="btn ghost small" data-src="${s.id}">Edit</button></div>
      <div class="kv" style="margin-top:12px">
        <span class="muted">Per paycheck</span><b>${s.per_check ? money(s.per_check) : "—"}</b>
        <span class="muted">Last paid</span><span>${s.last_paid ? `${money(s.last_paid.amount)}, ${fmtDate(s.last_paid.date)}` : "not yet"}</span>
        <span class="muted">Past 12 months</span><span>${money(s.total_12mo)}</span>
        ${s.schedule === "per_shift" ? `<span class="muted">Shifts planned</span><span>${s.planned_shifts || 0} of ${s.upcoming_shifts || 0} upcoming</span>` : ""}
      </div>
      ${s.next.length ? `<div class="muted tiny" style="margin-top:10px">Next: ${s.next.map(n => fmtDate(n.date)).join(", ")}</div>` : ""}
      ${s.schedule === "per_shift" ? `<a class="btn ghost small" href="#/forecast" style="margin-top:12px">Plan shifts</a>` : ""}
    </div>`).join("")}
    ${!r.sources.length ? `<div class="card span2"><div class="empty"><b>No income set up yet</b>Add your job (or jobs). Pick how often it pays and the text that shows on the deposit, and Backer will predict paydays and spot each paycheck.</div></div>` : ""}
  </div>

  ${r.suggestions.length ? `<div class="card" style="margin-top:14px"><h2>Backer noticed deposits that look like income</h2>
    ${r.suggestions.map((g, i) => `<div class="list-item"><div><b>${esc(g.name)}</b><div class="muted tiny">${g.count} deposits, about ${money(g.avg)} each, ${esc((SCHED[g.schedule] || g.schedule).toLowerCase())}</div></div>
      <button class="btn ghost small" data-sug="${i}">Add as income</button></div>`).join("")}</div>` : ""}

  <div class="grid g2" style="margin-top:14px">
    <div class="card">
      <div class="row between"><h2>In vs out, last 12 months</h2><div class="row tiny muted" style="gap:14px"><span class="row" style="gap:6px"><span style="width:10px;height:10px;border-radius:3px;background:var(--green)"></span>Paychecks</span><span class="row" style="gap:6px"><span style="width:10px;height:10px;border-radius:3px;background:#2F4D72"></span>Spent</span></div></div>
      ${barChart(r.months)}
    </div>
    <div class="card"><h2>Recent paychecks</h2>
      ${r.recent.length ? r.recent.slice(0, 7).map(p => `<div class="list-item"><div><div>${fmtDate(p.date, { weekday: "short", month: "short", day: "numeric" })}</div><div class="muted tiny desc">${esc(p.description)}</div></div><b class="pos">${money(p.amount)}</b></div>`).join("")
        : `<div class="muted">None yet. Deposits from your income sources show up here.</div>`}
    </div>
  </div>
  <div class="callout" style="margin-top:14px"><b>How the "salary" works:</b> pay can swing a lot month to month. Budget as if you earn ${money(st.salary, { whole: true })} a month (about 55% of your average, never above a bad month). Anything above that goes into a buffer for slow months, like the off-season or a job change.</div>`;
  $("#addSrc").onclick = () => sourceModal({});
  $$("[data-src]").forEach(b => b.onclick = () => sourceModal(r.sources.find(s => s.id == b.dataset.src)));
  $$("[data-sug]").forEach(b => b.onclick = () => { const g = r.suggestions[+b.dataset.sug]; sourceModal({ name: g.name, match: g.match, schedule: g.schedule, anchor_date: g.anchor_date, kind: "job" }); });
};

function sourceModal(s) {
  openModal(`<h2>${s.id ? "Edit " + esc(s.name) : "Add income"}</h2>
    <div class="form">
      <div class="two"><label class="field">Name<input id="sN" value="${esc(s.name || "")}" placeholder="Target, DoorDash…"></label>
      <label class="field">Type<select id="sK">${[["job", "Job"], ["shift", "Shift work / events"], ["side", "Side hustle"], ["other", "Other"]].map(([v, l]) => `<option value="${v}" ${v === (s.kind || "job") ? "selected" : ""}>${l}</option>`).join("")}</select></label></div>
      <label class="field">How often it pays<select id="sS">${Object.entries(SCHED).map(([v, l]) => `<option value="${v}" ${v === (s.schedule || "biweekly") ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      <div class="two"><label class="field">Usual paycheck (blank = learn from deposits)<input id="sA" type="number" step="0.01" value="${s.amount || ""}"></label>
      <label class="field" id="sAnchorW">A recent payday<input id="sD" type="date" value="${esc((s.anchor_date || "").length === 10 ? s.anchor_date : "")}"></label></div>
      <div class="two"><label class="field" id="sHW">Hours of work per <span id="sHU">paycheck</span><input id="sH" type="number" step="0.5" min="0" value="${s.hours || ""}" placeholder="so prices show in hours"></label>
      <label class="field" id="sLagW" style="display:none">Days from a shift to its paycheck<input id="sL" type="number" min="0" max="45" value="${s.pay_lag_days || 7}"></label></div>
      <label class="field">Text on the deposit (so Backer can spot it)<input id="sM" value="${esc(s.match || "")}" placeholder="TARGET PAYROLL"></label>
      ${s.id ? `<label class="check"><input type="checkbox" id="sOn" ${s.active ? "checked" : ""}> Still earning from this</label>` : ""}
      <div class="muted tiny">Quit or switched jobs? Uncheck "still earning" instead of deleting, so your history stays.</div>
    </div>
    <div class="actions">${s.id ? `<button class="btn danger" id="sDel" style="margin-right:auto">Delete</button>` : ""}<button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="sSave">Save</button></div>`);
  const sync = () => {
    const v = $("#sS").value;
    $("#sAnchorW").style.display = ["weekly", "biweekly", "monthly"].includes(v) ? "" : "none";
    $("#sLagW").style.display = v === "per_shift" ? "" : "none";
    $("#sHU").textContent = v === "per_shift" ? "shift" : "paycheck";
  };
  $("#sS").onchange = sync; sync();
  $("#sSave").onclick = async () => {
    try {
      await api("/api/income/source/save", { id: s.id, name: $("#sN").value, kind: $("#sK").value, schedule: $("#sS").value, amount: $("#sA").value,
        anchor_date: $("#sD").value, match: $("#sM").value, pay_lag_days: $("#sL").value, hours: $("#sH").value, active: s.id ? $("#sOn").checked : true });
      closeModal(); toast("Saved."); route();
    } catch (e) { toast(e.message, true); }
  };
  if ($("#sDel")) $("#sDel").onclick = async () => { if (confirm(`Delete ${s.name}? Past paychecks stay in your transactions.`)) { await api("/api/income/source/delete", { id: s.id, with_shifts: true }); closeModal(); route(); } };
}

/* ---------- Forecast (generic shifts) ---------- */
pages.forecast = async () => {
  const [f, inc] = await Promise.all([api("/api/forecast?days=45"), api("/api/income")]);
  const shiftSources = inc.sources.filter(s => s.schedule === "per_shift" && s.active);
  const up = inc.shifts.filter(x => !x.past && shiftSources.some(s => s.id === x.source_id));
  const planned = f.paychecks.reduce((t, p) => t + p.amount, 0);
  main.innerHTML = `
  <div class="head"><div><h1>Forecast</h1><div class="muted">Where your cash is headed: bills on their due dates, your expected paychecks, and your usual spending.</div></div>
    ${shiftSources.length ? `<button class="btn" id="addShift">+ Add shift</button>` : ""}</div>
  <div class="grid g4">
    <div class="card"><div class="stat-label">Cash now</div><div class="stat">${money(f.start)}</div></div>
    <div class="card"><div class="stat-label">In 45 days</div><div class="stat ${f.end < 0 ? "red" : ""}">${money(f.end)}</div></div>
    <div class="card"><div class="stat-label">Lowest point</div><div class="stat ${f.low < 0 ? "red" : f.low < f.cushion ? "amber" : ""}">${money(f.low)}</div><div class="muted tiny">${fmtDate(f.low_date, { weekday: "short", month: "short", day: "numeric" })}</div></div>
    <div class="card"><div class="stat-label">Paychecks expected</div><div class="stat pos">${money(planned)}</div><div class="muted tiny">${f.paychecks.length} in the next 45 days</div></div>
  </div>
  <div class="card" style="margin-top:14px">
    <div class="row between wrap"><h2>Balance, next 45 days</h2>
      <div class="row tiny muted" style="gap:14px"><span style="color:var(--green)">● paycheck</span><span style="color:var(--gold)">● bill</span><span style="color:#B48CFF">● card payment</span></div></div>
    ${forecastChart(f.points, f.cushion)}
    <div class="callout ${f.first_negative ? "warn" : ""}" style="margin-top:10px">${f.first_negative
      ? `At this pace you'd go below $0 around <b>${fmtDate(f.first_negative, { weekday: "long", month: "short", day: "numeric" })}</b>. Cutting about ${money(Math.max(-f.low / 45, 1))}/day or picking up extra pay fixes it.`
      : f.first_under_cushion ? `You stay positive, but dip under your ${money(f.cushion)} cushion around ${fmtDate(f.first_under_cushion)}.` : `You stay above your cushion the whole time.`}
      <div class="muted tiny" style="margin-top:6px">Assumes about ${money(f.burn)}/day of everyday spending (your last 60 days, not counting bills). Paychecks come from your income sources in Income.</div></div>
  </div>
  ${shiftSources.length ? `<div class="card" style="margin-top:14px"><h2>Upcoming shifts</h2>
    <div class="muted tiny" style="margin-bottom:6px">Toggle the shifts you'll work. Try "what if I skip this one?" and watch the forecast.</div>
    ${up.length ? up.map(x => { const dd = new Date(x.date + "T00:00"); return `<div class="game"><div class="row" style="gap:12px;min-width:0">
      <div class="date"><small>${dd.toLocaleDateString("en-US", { month: "short" })}</small><b>${x.tbd ? "?" : dd.getDate()}</b></div>
      <div style="min-width:0"><div style="cursor:pointer" data-shift="${x.id}">${esc(x.opponent)}</div><div class="muted tiny">${esc(x.source_name)}, ${x.tbd ? "date TBD" : dd.toLocaleDateString("en-US", { weekday: "long" })}, pay around ${fmtDate(x.expected_pay_date)}</div></div></div>
      <div class="row tiny muted" style="gap:8px">Work it <label class="switch"><input type="checkbox" data-plan="${x.id}" ${x.plan ? "checked" : ""}><span></span></label></div></div>`; }).join("")
      : `<div class="muted">No upcoming shifts. Add them with the button above.</div>`}</div>` : `<div class="muted tiny" style="margin-top:12px">Paid per shift? Add that job in Income with "Per shift" and you can plan shifts here.</div>`}`;
  $$("[data-plan]").forEach(el => el.onchange = async () => { await api("/api/games/save", { id: +el.dataset.plan, plan: el.checked }); route(); });
  const shiftModal = x => {
    openModal(`<h2>${x.id ? "Edit shift" : "Add a shift"}</h2><div class="form">
      <label class="field">For<select id="hS">${shiftSources.map(s => `<option value="${s.id}" ${s.id === x.source_id ? "selected" : ""}>${esc(s.name)}</option>`).join("")}</select></label>
      <div class="two"><label class="field">What<input id="hO" value="${esc(x.opponent || "")}" placeholder="Saturday shift, concert, game…"></label>
      <label class="field">Date<input id="hD" type="date" value="${esc(x.date || todayISO())}"></label></div>
      <label class="check"><input type="checkbox" id="hP" ${x.plan !== 0 ? "checked" : ""}> I'm planning to work it</label></div>
      <div class="actions">${x.id ? `<button class="btn danger" id="hDel" style="margin-right:auto">Delete</button>` : ""}<button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="hSave">Save</button></div>`);
    $("#hSave").onclick = async () => { try { await api("/api/games/save", { id: x.id, source_id: $("#hS").value, opponent: $("#hO").value, date: $("#hD").value, kind: x.kind || "other", plan: $("#hP").checked }); closeModal(); route(); } catch (e) { toast(e.message, true); } };
    if ($("#hDel")) $("#hDel").onclick = async () => { await api("/api/games/delete", { id: x.id }); closeModal(); route(); };
  };
  if ($("#addShift")) $("#addShift").onclick = () => shiftModal({ source_id: shiftSources[0].id });
  $$("[data-shift]").forEach(el => el.onclick = () => shiftModal(inc.shifts.find(x => x.id == el.dataset.shift)));
};

/* ---------- Investments ---------- */
const ASSET_LABEL = { stock: "Stocks", etf: "ETFs", crypto: "Crypto", fund: "Funds", cash: "Cash", other: "Other" };
const ASSET_COLOR = { stock: "#7AACFF", etf: "#3BE0A0", crypto: "#FFB547", fund: "#B48CFF", cash: "#8494B3", other: "#FF8E6B" };
pages.invest = async () => {
  let p = await api("/api/invest");
  const stale = !p.updated || (Date.now() - new Date(p.updated.replace(" ", "T"))) > 10 * 60000;
  const render = () => {
    const has = p.holdings.length || p.accounts.length;
    main.innerHTML = `
    <div class="head"><div><h1>Investments</h1><div class="muted">Stocks, ETFs and crypto in one place. Prices update every 15 minutes while Backer is open.</div></div>
      <div class="row"><button class="btn ghost" id="refresh">Refresh prices</button><button class="btn" id="addH">+ Add holding</button></div></div>
    ${has ? `<div class="grid g4">
      <div class="card hero span2"><div class="row between"><div class="stat-label">Worth right now</div><div class="stat-label">Prices ${esc(ago(p.updated))}</div></div>
        <div class="big" id="invBig">${money(p.total)}</div>
        <div class="row wrap" style="gap:18px"><span class="${p.day_change >= 0 ? "pos" : "red"}">${money(p.day_change, { sign: true })} (${pct(p.day_pct)}) today</span>
        ${p.gain != null ? `<span class="${p.gain >= 0 ? "pos" : "red"}">${money(p.gain, { sign: true })} (${pct(p.gain_pct)}) all time</span>` : `<span class="muted tiny">Add what you paid to see gains</span>`}</div></div>
      <div class="card span2"><h2>Mix</h2>${p.allocation.length ? `<div class="row" style="gap:18px;align-items:center">${donut(p.allocation.map(a => ({ category: ASSET_LABEL[a.asset] || a.asset, spent: a.value, color: ASSET_COLOR[a.asset] || "#8DA2BD" })), 140, "total")}
        <div style="flex:1">${p.allocation.map(a => `<div class="row between" style="margin:6px 0"><span class="row" style="gap:8px"><span style="width:10px;height:10px;border-radius:3px;background:${ASSET_COLOR[a.asset] || "#8DA2BD"}"></span>${esc(ASSET_LABEL[a.asset] || a.asset)}</span><span>${a.pct}%</span></div>`).join("")}</div></div>` : `<div class="muted">Add holdings to see your mix.</div>`}</div>
    </div>
    ${p.history.length > 2 ? `<div class="card" style="margin-top:14px"><div class="row between"><h2>Last month</h2><span class="muted tiny">What today's holdings were worth each day</span></div>${lineChart(p.history, 760, 160)}</div>` : ""}
    <div class="card" style="margin-top:14px"><h2>Holdings</h2>
      ${p.holdings.length ? `<table><thead><tr><th>Holding</th><th class="hide-sm">Account</th><th class="amt">Shares</th><th class="amt">Price</th><th class="amt">Value</th><th class="amt">Today</th><th class="amt hide-sm">Gain</th></tr></thead><tbody>
      ${p.holdings.map(h => `<tr data-h="${h.id}" style="cursor:pointer"><td><b>${esc(h.symbol)}</b> <span class="badge upcoming">${esc(ASSET_LABEL[h.asset] || h.asset)}</span>${h.source === "simplefin" ? ` <span class="badge info">synced</span>` : ""}<div class="muted tiny desc">${esc(h.name || "")}</div></td>
        <td class="muted tiny hide-sm">${esc(h.account_name)}</td><td class="amt">${h.asset === "cash" ? "" : (+h.quantity).toLocaleString("en-US", { maximumFractionDigits: 8 })}</td>
        <td class="amt">${h.price != null && h.asset !== "cash" ? money(h.price) : h.asset === "cash" ? "" : `<span class="amber tiny">no price</span>`}</td><td class="amt">${money(h.value)}</td>
        <td class="amt ${h.day_change >= 0 ? "pos" : "red"}">${h.asset === "cash" ? "" : pct(h.day_pct)}</td><td class="amt hide-sm ${h.gain >= 0 ? "pos" : "red"}">${h.gain != null ? money(h.gain, { sign: true }) : "—"}</td></tr>`).join("")}
      </tbody></table>` : `<div class="muted">No holdings yet.</div>`}</div>
    <div class="card" style="margin-top:14px"><div class="row between"><h2>Watchlist</h2><span class="muted tiny">Add a holding with 0 shares to just watch the price</span></div>
      ${p.watchlist.length ? p.watchlist.map(h => `<div class="list-item" data-h="${h.id}" style="cursor:pointer"><div><b>${esc(h.symbol)}</b> <span class="muted tiny">${esc(h.name || "")}</span></div><div class="row"><b>${h.price != null ? money(h.price) : "—"}</b><span class="tiny ${h.day_pct >= 0 ? "pos" : "red"}" style="width:70px;text-align:right">${h.price != null ? pct(h.day_pct) : ""}</span></div></div>`).join("")
        : `<div class="muted">Nothing on your watchlist.</div>`}</div>`
    : `<div class="card"><div class="empty"><b>Track your stocks and crypto</b>Two ways to add them:</div>
      <div class="grid g2"><div class="callout"><b>Connect your brokerage</b><div class="muted tiny" style="margin-top:4px">If you use SimpleFIN, add your brokerage or crypto exchange on bridge.simplefin.org. Some brokerages share holdings; Backer picks them up on the next sync.</div></div>
      <div class="callout"><b>Add holdings yourself</b><div class="muted tiny" style="margin-top:4px">Type the ticker (AAPL, VOO, BTC), how many shares you have and what you paid. Backer pulls live prices.</div><button class="btn small" id="addH2" style="margin-top:10px">+ Add holding</button></div></div></div>`}
    <div class="muted tiny" style="margin-top:12px">Prices come from Yahoo Finance (CoinGecko and Stooq as backups) and can be delayed. Backer only tracks; it never buys or sells anything.</div>`;
    if ($("#invBig")) scoreboard($("#invBig"), money(p.total), false);
    $("#addH").onclick = () => holdingModal({}, p);
    if ($("#addH2")) $("#addH2").onclick = () => holdingModal({}, p);
    $$("[data-h]").forEach(el => el.onclick = () => holdingModal([...p.holdings, ...p.watchlist].find(h => h.id == el.dataset.h), p));
    $("#refresh").onclick = async () => {
      const b = $("#refresh"); b.disabled = true; b.textContent = "Refreshing…";
      try { p = await api("/api/invest/refresh", {}); render(); toast(p.refresh.errors.length ? `Updated ${p.refresh.updated}. ${p.refresh.errors[0]}` : `Updated ${p.refresh.updated} prices.`, !!p.refresh.errors.length); }
      catch (e) { toast(e.message, true); b.disabled = false; b.textContent = "Refresh prices"; }
    };
  };
  render();
  if (stale && (p.holdings.length || p.watchlist.length)) {
    try { p = await api("/api/invest/refresh", { if_stale: true }); if (location.hash.startsWith("#/invest")) render(); } catch (e) { /* offline is fine */ }
  }
};

function holdingModal(h, p) {
  const accts = p.accounts.filter(a => a.source !== "simplefin");
  const synced = h.source === "simplefin";
  let asset = h.asset || "stock";
  openModal(`<h2>${h.id ? "Edit " + esc(h.symbol) : "Add a holding"}</h2>
    <div class="form">
      <div class="seg" id="hA">${["stock", "etf", "crypto", "cash"].map(a => `<button data-v="${a}" class="${a === asset ? "on" : ""}" ${synced ? "disabled" : ""}>${ASSET_LABEL[a]}</button>`).join("")}</div>
      <div class="row"><input id="hSym" value="${esc(h.symbol || "")}" placeholder="Ticker: AAPL, VOO, BTC" style="flex:1;text-transform:uppercase" ${synced ? "disabled" : ""}><button class="btn ghost" id="hLook" ${synced ? "disabled" : ""}>Look up</button></div>
      <div id="hFound" class="muted tiny"></div>
      <label class="field">Which account<select id="hAcct" ${synced ? "disabled" : ""}>${accts.map(a => `<option value="${esc(a.id)}" ${a.id === h.account_id ? "selected" : ""}>${esc(a.name)}</option>`).join("")}<option value="__new" ${accts.length ? "" : "selected"}>New account…</option></select></label>
      <label class="field" id="hNewW" style="${accts.length ? "display:none" : ""}">New account name<input id="hNew" placeholder="Robinhood, Coinbase, Fidelity…"></label>
      <div class="two"><label class="field" id="hQtyL">Shares / coins (0 = just watch)<input id="hQty" type="number" step="any" value="${h.quantity ?? ""}" ${synced ? "disabled" : ""}></label>
      <label class="field">What you paid in total (optional)<input id="hCost" type="number" step="0.01" value="${h.cost_basis || ""}" ${synced ? "disabled" : ""}></label></div>
      ${synced ? `<div class="muted tiny">This one syncs from your brokerage, so it updates itself.</div>` : ""}
    </div>
    <div class="actions">${h.id && !synced ? `<button class="btn danger" id="hDel" style="margin-right:auto">Remove</button>` : ""}<button class="btn ghost" data-modal-close>${synced ? "Close" : "Cancel"}</button>${synced ? "" : `<button class="btn" id="hSave">Save</button>`}</div>`);
  const setAsset = v => { asset = v; $$("#hA button").forEach(b => b.classList.toggle("on", b.dataset.v === v)); $("#hQtyL").firstChild.textContent = v === "cash" ? "Cash amount " : "Shares / coins (0 = just watch)"; $("#hSym").placeholder = v === "crypto" ? "Coin: BTC, ETH, SOL" : v === "cash" ? "Name (optional)" : "Ticker: AAPL, VOO, NVDA"; };
  $$("#hA button").forEach(b => b.onclick = () => setAsset(b.dataset.v));
  setAsset(asset);
  $("#hAcct").onchange = e => { $("#hNewW").style.display = e.target.value === "__new" ? "" : "none"; };
  if ($("#hLook")) $("#hLook").onclick = async () => {
    $("#hFound").textContent = "Looking it up…";
    try { const r = await api("/api/invest/lookup", { symbol: $("#hSym").value, asset }); $("#hSym").value = r.symbol; $("#hFound").innerHTML = `<b style="color:var(--text)">${esc(r.name)}</b>, ${money(r.price)} now`; if (r.kind && asset !== "crypto" && r.kind !== asset && ["etf", "stock", "crypto"].includes(r.kind)) setAsset(r.kind); }
    catch (e) { $("#hFound").innerHTML = `<span class="amber">${esc(e.message)}</span>`; }
  };
  if ($("#hSave")) $("#hSave").onclick = async () => {
    const acct = $("#hAcct").value;
    try {
      await api("/api/invest/holding/save", { id: h.id, symbol: $("#hSym").value, asset, quantity: $("#hQty").value || 0, cost_basis: $("#hCost").value,
        account_id: acct === "__new" ? "" : acct, new_account: acct === "__new" ? ($("#hNew").value || "Investments") : "" });
      closeModal(); toast("Saved. Getting the price…"); setTimeout(route, 1200);
    } catch (e) { toast(e.message, true); }
  };
  if ($("#hDel")) $("#hDel").onclick = async () => { await api("/api/invest/holding/delete", { id: h.id }); closeModal(); route(); };
}

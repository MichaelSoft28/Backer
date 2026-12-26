/* Weird charges, wishlist, job offers, weekly recap and more Settings cards. */
"use strict";

/* ---------- Weird-charge radar ---------- */
const RADAR_LABEL = { tiny: "Possible card test", dupe: "Double charge?", spike: "Way more than usual", raise: "Price went up", fee: "Fee you can fight", new: "New merchant" };
pages.radar = async () => {
  const showAll = state.radarAll;
  const r = await api("/api/radar" + (showAll ? "?all=1" : ""));
  const loud = r.alerts.filter(a => a.severity >= 2), quiet = r.alerts.filter(a => a.severity < 2);
  const row = a => `<div class="alert sev-${a.severity} ${a.status !== "new" ? "done" : ""}">
      <div class="al-main"><div class="row wrap" style="gap:8px"><span class="al-tag">${RADAR_LABEL[a.kind]}</span>${a.status === "dispute" ? `<span class="badge late">disputing</span>` : a.status === "ok" ? `<span class="badge paid">it was me</span>` : ""}</div>
        <b>${esc(a.merchant)}</b><span class="muted tiny">${fmtDate(a.tx.date, { weekday: "short", month: "short", day: "numeric" })} · ${esc(a.tx.account_name || "")}</span>
        <div class="muted tiny">${esc(a.reason)}${a.usual && a.kind !== "raise" ? ` You usually pay ${money(a.usual)} here.` : ""}${a.previous ? ` It was ${money(a.previous)}.` : ""}</div></div>
      <div class="al-amt">${money(a.amount)}</div>
      <div class="al-go">${a.status === "new" ? `<button class="btn ghost small" data-ok="${esc(a.key)}">It was me</button><button class="btn small" data-disp="${esc(a.key)}">${a.kind === "fee" ? "Ask to waive" : "Dispute"}</button>`
        : `<button class="btn ghost small" data-undo="${esc(a.key)}">Undo</button>`}</div></div>`;
  main.innerHTML = `<div class="head"><div><h1>Weird-charge radar</h1><div class="muted">Backer watches every charge for double charges, card-testing pennies, sudden price jumps and fees, and writes the dispute for you.</div></div>
    <label class="check tiny"><input type="checkbox" id="rAll" ${showAll ? "checked" : ""}> Show ones I already checked</label></div>
    <div class="grid g3" style="margin-bottom:14px">
      <div class="card"><div class="stat-label">Needs a look</div><div class="stat ${r.new ? "red" : "pos"}">${r.new}</div><div class="muted tiny">${r.new ? "Check these soon. Disputes are easier when they're fresh." : "Nothing suspicious right now."}</div></div>
      <div class="card"><div class="stat-label">Charges watched</div><div class="stat">${r.watching}</div><div class="muted tiny">last 13 months, so Backer knows what's normal for you</div></div>
      <div class="card"><div class="stat-label">Why tiny charges matter</div><div class="muted tiny" style="margin-top:6px">Thieves test a stolen card with a $1 charge before the big one. Catching the test stops the theft.</div></div>
    </div>
    <div class="card">${loud.length ? loud.map(row).join("") : `<div class="empty"><b>No red flags</b>Backer checks every new charge when it syncs.</div>`}</div>
    ${quiet.length ? `<div class="card" style="margin-top:14px"><h2>New places you've paid</h2><div class="muted tiny" style="margin-bottom:6px">Probably fine. Here in case one isn't you.</div>${quiet.map(row).join("")}</div>` : ""}`;
  $("#rAll").onchange = e => { state.radarAll = e.target.checked; route(); };
  const mark = async (key, status, msg) => { await api("/api/radar/mark", { key, status }); toast(msg); route(); refreshBadges(); };
  $$("[data-ok]").forEach(b => b.onclick = () => mark(b.dataset.ok, "ok", "Got it. Backer won't flag that one again."));
  $$("[data-undo]").forEach(b => b.onclick = () => mark(b.dataset.undo, "new", "Back on the radar."));
  $$("[data-disp]").forEach(b => b.onclick = () => {
    const a = r.alerts.find(x => x.key === b.dataset.disp);
    const pp = /paypal/i.test(`${a.tx.account_name} ${a.tx.account_org}`);
    actionModal({ key: "radar:" + a.key, kind: "dispute", title: `${a.kind === "fee" ? "Ask to waive" : "Dispute"} ${money(a.amount)} from ${a.merchant}`, detail: a.reason,
      draft: a.draft, radar_key: a.key, link: pp ? "https://www.paypal.com/disputes/" : "", link_label: "Open PayPal Resolution Center" });
  });
};

/* ---------- Wishlist & deals (deal-bot link) ---------- */
function sparkline(hist, w = 120, h = 30) {
  if (!hist || hist.length < 2) return "";
  const v = hist.map(x => x[1]), mn = Math.min(...v), mx = Math.max(...v), span = mx - mn || 1;
  const pts = v.map((y, i) => `${(i / (v.length - 1) * w).toFixed(1)},${(h - 3 - (y - mn) / span * (h - 6)).toFixed(1)}`).join(" ");
  return `<svg viewBox="0 0 ${w} ${h}" class="spark"><polyline points="${pts}"/></svg>`;
}
pages.wishlist = async () => {
  const [r, v] = await Promise.all([api("/api/wishlist"), api("/api/deals/stats")]);
  const waiting = r.items.filter(w => w.status === "waiting"), done = r.items.filter(w => w.status !== "waiting");
  const hist = w => { try { return JSON.parse(w.history || "[]"); } catch (e) { return []; } };
  main.innerHTML = `
  <div class="head"><div><h1>Wishlist</h1><div class="muted">Add what you want, wait ${r.cooloff_hours} hours. If it still feels right, buy it.</div></div></div>
  <div class="grid g3" style="margin-bottom:14px">
    <div class="card span2"><h2>Add something you want</h2>
      <div class="row wrap"><input id="wN" placeholder="Jordan 4s" style="flex:2;min-width:150px"><input id="wP" type="number" step="0.01" placeholder="Price now" style="width:110px">
      <input id="wT" type="number" step="0.01" placeholder="Buy at (optional)" style="width:150px"><input id="wL" placeholder="Link (optional)" style="flex:2;min-width:150px"><button class="btn" id="wAdd">Start the timer</button></div></div>
    <div class="card"><div class="stat-label">Saved by waiting</div><div class="stat pos">${money(v.total)}</div><div class="muted tiny">${money(v.skipped)} skipped · ${money(v.saved_by_waiting)} from price drops</div></div>
  </div>
  <div class="card"><h2>Cooling off</h2>
    ${waiting.length ? waiting.map(w => {
      const now = w.price_now || w.price, hit = w.target && w.price_now && w.price_now <= w.target;
      return `<div class="list-item"><div style="min-width:0"><div>${w.link ? `<a href="${esc(safeUrl(w.link))}" target="_blank" rel="noopener">${esc(w.name)}</a>` : esc(w.name)}
        <b style="margin-left:6px">${money(now)}</b>${w.price_now && w.price_now < w.price ? ` <span class="pos tiny">↓ ${money(w.price - w.price_now)}</span>` : ""}${hit ? ` <span class="badge paid">hit your price</span>` : ""}</div>
        <div class="muted tiny">${w.ready ? "Cool-off done" : `${w.hours_left}h to go`}${w.target ? ` · buy at ${money(w.target)}` : ""}${hrs(now) ? ` · ${hrs(now)}` : ""} · Safe to spend after: <span class="${w.safe_after < 0 ? "red" : ""}">${money(w.safe_after)}</span>${w.price_checked ? ` · price checked ${esc(w.price_checked.slice(5, 16))}` : ""}</div></div>
        <div class="row">${sparkline(hist(w))}<button class="btn ghost small" data-tgt="${w.id}">Set price</button>${w.ready || hit ? `<button class="btn small" data-buy="${w.id}">Bought it</button>` : ""}<button class="btn ghost small" data-dec="${w.id}" data-s="skipped">Skip it</button></div></div>`;
    }).join("") : `<div class="muted">Nothing cooling off. Next time you're about to impulse-buy, drop it here first.</div>`}
  </div>
  <div class="card" style="margin-top:14px"><h2>Connect your deal bot</h2>
    <div class="grid g2" style="margin-top:10px">
      <div><div class="tiny muted">Read the watchlist</div><pre class="code">GET http://127.0.0.1:5757/api/deals/watch</pre><div class="tiny muted">Also saved as <span class="mono">data\\watchlist.json</span> whenever it changes.</div></div>
      <div><div class="tiny muted">Report a price</div><pre class="code">POST http://127.0.0.1:5757/api/deals/price
Content-Type: application/json
X-Backer: 1

{"id": 3, "price": 149.99}</pre><div class="tiny muted">Use "link" or "name" instead of "id" if that's easier.</div></div></div></div>
  ${done.length ? `<div class="card" style="margin-top:14px"><h2>Decided</h2>${done.map(w => `<div class="list-item"><span>${esc(w.name)} <span class="muted tiny">${w.status === "bought" && w.paid ? `paid ${money(w.paid)}${w.paid < w.price ? `, saved ${money(w.price - w.paid)}` : ""}` : money(w.price)}</span></span>
    <div class="row"><span class="badge ${w.status === "skipped" ? "paid" : "upcoming"}">${w.status}</span><button class="btn ghost small" data-del="${w.id}">✕</button></div></div>`).join("")}</div>` : ""}`;
  $("#wAdd").onclick = async () => { try { await api("/api/wishlist/add", { name: $("#wN").value, price: $("#wP").value, link: $("#wL").value, target: $("#wT").value }); toast("Timer started."); route(); } catch (e) { toast(e.message, true); } };
  $$("[data-dec]").forEach(el => el.onclick = async () => { await api("/api/wishlist/decide", { id: +el.dataset.dec, status: el.dataset.s }); toast("Skipped. That money stays yours."); confetti(60); route(); });
  $$("[data-buy]").forEach(el => el.onclick = () => {
    const w = waiting.find(x => x.id == el.dataset.buy);
    openModal(`<h2>Bought ${esc(w.name)}</h2><label class="field">What you paid<input id="bP" type="number" step="0.01" value="${w.price_now || w.price}"></label>
      <div class="muted tiny" style="margin-top:6px">If you paid less than ${money(w.price)}, Backer counts the difference as saved by waiting.</div>
      <div class="actions"><button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="bOk">Save</button></div>`);
    $("#bOk").onclick = async () => { await api("/api/wishlist/decide", { id: w.id, status: "bought", paid: $("#bP").value }); closeModal(); toast("Enjoy it!"); route(); };
  });
  $$("[data-tgt]").forEach(el => el.onclick = () => {
    const w = waiting.find(x => x.id == el.dataset.tgt);
    openModal(`<h2>Price for ${esc(w.name)}</h2><div class="form">
      <label class="field">Buy when it drops to<input id="tT" type="number" step="0.01" value="${w.target || ""}"></label>
      <label class="field">Link for your deal bot<input id="tL" value="${esc(w.link || "")}"></label>
      <label class="field">Price right now (if you checked it yourself)<input id="tN" type="number" step="0.01" placeholder="${w.price_now || w.price}"></label></div>
      <div class="actions"><button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="tOk">Save</button></div>`);
    $("#tOk").onclick = async () => {
      await api("/api/wishlist/target", { id: w.id, target: $("#tT").value, link: $("#tL").value });
      if ($("#tN").value) await api("/api/deals/price", { id: w.id, price: $("#tN").value });
      closeModal(); route();
    };
  });
  $$("[data-del]").forEach(el => el.onclick = async () => { await api("/api/wishlist/delete", { id: +el.dataset.del }); route(); });
};

/* ---------- Job offer simulator ---------- */
window.offerModal = function (o, st = {}) {
  openModal(`<h2>${o.id ? "Edit " + esc(o.name) : "Add a job to compare"}</h2><div class="form">
    <div class="two"><label class="field">Job<input id="oN" value="${esc(o.name || "")}" placeholder="Warehouse, overnight"></label>
    <label class="field">Paid by<select id="oT">${[["hourly", "The hour"], ["salary", "Salary (per year)"], ["per_shift", "The shift"]].map(([v, l]) => `<option value="${v}" ${v === (o.pay_type || "hourly") ? "selected" : ""}>${l}</option>`).join("")}</select></label></div>
    <div class="two"><label class="field" id="oRL">Pay<input id="oR" type="number" step="0.01" value="${o.rate || ""}"></label><label class="field">Hours a week<input id="oH" type="number" step="0.5" value="${o.hours_week || ""}"></label></div>
    <div class="two"><label class="field">Days a week<input id="oD" type="number" step="1" value="${o.shifts_week || ""}" placeholder="for gas and drive time"></label>
    <label class="field">Drive, one way (miles)<input id="oM" type="number" step="0.1" value="${o.commute_miles || ""}"></label></div>
    <div class="two"><label class="field">Drive, one way (minutes)<input id="oMin" type="number" step="1" value="${o.commute_minutes || ""}"></label><label class="field">Note<input id="oNo" value="${esc(o.note || "")}"></label></div>
    <details><summary class="tiny muted">Taxes and gas (applies to every job)</summary><div class="two" style="margin-top:8px">
      <label class="field">You keep (% after taxes)<input id="oTk" type="number" value="${st.takehome_pct || 88}"></label><label class="field">Gas price ($/gal)<input id="oG" type="number" step="0.01" value="${st.gas_price || 4.79}"></label></div>
      <label class="field" style="margin-top:8px">Your car's mpg<input id="oMpg" type="number" value="${st.mpg || 28}"></label></details></div>
    <div class="actions">${o.id ? `<button class="btn danger" id="oDel" style="margin-right:auto">Delete</button>` : ""}<button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="oSave">Compare it</button></div>`);
  const sync = () => { $("#oRL").firstChild.textContent = { hourly: "Pay per hour", salary: "Pay per year", per_shift: "Pay per shift" }[$("#oT").value]; };
  $("#oT").onchange = sync; sync();
  $("#oSave").onclick = async () => { try { await api("/api/offers/save", { id: o.id, name: $("#oN").value, pay_type: $("#oT").value, rate: $("#oR").value, hours_week: $("#oH").value, shifts_week: $("#oD").value, commute_miles: $("#oM").value, commute_minutes: $("#oMin").value, note: $("#oNo").value, takehome_pct: $("#oTk").value, gas_price: $("#oG").value, mpg: $("#oMpg").value }); closeModal(); route(); } catch (e) { toast(e.message, true); } };
  if ($("#oDel")) $("#oDel").onclick = async () => { await api("/api/offers/delete", { id: o.id }); closeModal(); route(); };
};
pages.offers = async () => {
  const r = await api("/api/offers");
  const best = r.offers.length ? Math.max(...r.offers.map(o => o.real_hourly)) : 0;
  main.innerHTML = `<div class="head"><div><h1>Job offer simulator</h1><div class="muted">Put in any job and see what it really pays per hour after taxes, gas and drive time, and what it does to your month.</div></div><button class="btn" id="oNew">+ Add a job</button></div>
    <div class="offers">
      <div class="card offer now"><div class="muted tiny">Today</div><h2>${esc(r.now.name)}</h2>
        <div class="o-big">${money(r.now.monthly, { whole: true })}<small>/mo</small></div>
        <div class="kv tiny"><span class="muted">Real hourly</span><b>${r.now.real_hourly ? money(r.now.real_hourly) : "—"}</b><span class="muted">Safe salary</span><b>${money(r.now.safe_salary, { whole: true })}/mo</b><span class="muted">Steadiness</span><b>${esc(r.now.steady_label || "—")}</b></div>
        ${!r.now.real_hourly ? `<div class="muted tiny" style="margin-top:8px">Add hours to your job in Income to see your real hourly.</div>` : ""}</div>
      ${r.offers.map(o => `<div class="card offer ${o.real_hourly === best && r.offers.length > 1 ? "best" : ""}">
        <div class="row between"><div class="muted tiny">${{ hourly: money(o.rate) + "/hr", salary: money(o.rate, { whole: true }) + "/yr", per_shift: money(o.rate) + "/shift" }[o.pay_type]} · ${o.hours_week} hrs/wk</div>${o.real_hourly === best && r.offers.length > 1 ? `<span class="badge paid">best per hour</span>` : ""}</div>
        <h2>${esc(o.name)}</h2>
        <div class="o-big">${money(o.monthly, { whole: true })}<small>/mo</small></div>
        <div class="tiny ${o.vs_now >= 0 ? "pos" : "red"}">${money(o.vs_now, { sign: true, whole: true })} a month vs now</div>
        <div class="kv tiny" style="margin-top:10px"><span class="muted">Real hourly</span><b>${money(o.real_hourly)}</b>
          <span class="muted">After taxes, per week</span><b>${money(o.takehome_week)}</b>
          <span class="muted">Gas, per week</span><b class="${o.gas_week ? "red" : ""}">${o.gas_week ? "−" + money(o.gas_week) : "—"}</b>
          <span class="muted">Driving, per week</span><b>${o.drive_hours_week ? o.drive_hours_week + " hrs" : "—"}</b>
          <span class="muted">Safe salary</span><b>${money(o.safe_salary, { whole: true })}/mo</b></div>
        ${o.sample ? `<div class="callout" style="margin-top:10px">${esc(o.sample.name)} (${money(o.sample.price)}) = <b>${o.sample.hours} hrs</b> at this job</div>` : ""}
        ${o.goals.filter(g => g.months).map(g => `<div class="muted tiny" style="margin-top:6px">${esc(g.name)}: about ${g.months} months saving 20%</div>`).join("")}
        <div class="row" style="margin-top:12px"><button class="btn ghost small" data-o="${o.id}">Edit</button><button class="btn ghost small" data-take="${o.id}">I got this job</button></div></div>`).join("")}
      ${r.offers.length < 3 ? `<button class="card offer add" id="oNew2"><span>+</span>Add ${r.offers.length ? "another job" : "a job"} to compare</button>` : ""}
    </div>
    <div class="muted tiny" style="margin-top:12px">Real hourly = what lands in your account each week, minus gas, divided by hours worked plus hours driving. Taxes are estimated at ${100 - r.settings.takehome_pct}% (change it in any job's settings). Gas: ${money(r.settings.gas_price)}/gal at ${r.settings.mpg} mpg.</div>`;
  $("#oNew").onclick = () => offerModal({}, r.settings);
  if ($("#oNew2")) $("#oNew2").onclick = () => offerModal({}, r.settings);
  $$("[data-o]").forEach(b => b.onclick = () => offerModal(r.offers.find(o => o.id == b.dataset.o), r.settings));
  $$("[data-take]").forEach(b => b.onclick = async () => {
    if (!confirm("Add this job to Income? Backer will expect its paychecks and use it for your hourly.")) return;
    await api("/api/offers/take", { id: +b.dataset.take }); toast("Congrats! It's in Income now."); confetti(); location.hash = "#/income";
  });
};

/* ---------- Weekly recap ---------- */
pages.recap = async () => {
  const r = await api("/api/recap");
  const card = (x, title) => `<div class="card recap"><div class="muted tiny">${fmtDate(x.start, { month: "short", day: "numeric" })} to ${fmtDate(x.end, { month: "short", day: "numeric" })}</div><h2>${title}</h2>
    <div class="o-big">${money(x.spent)}<small> spent</small></div>
    ${x.prev ? `<div class="tiny ${x.spent > x.prev ? "red" : "pos"}">${x.spent > x.prev ? "▲" : "▼"} ${money(Math.abs(x.spent - x.prev))} vs the week before</div>` : ""}
    <ul class="recap-l">${x.lines.map(l => `<li>${esc(state.privacy ? l.replace(/\$[\d,.]+/g, "$•••") : l)}</li>`).join("")}</ul>
    ${x.categories.length ? x.categories.map(c => `<div style="margin-top:8px"><div class="row between tiny"><span>${esc(c.category)}</span><span>${money(c.spent, { whole: true })}</span></div><div class="bar"><span style="width:${c.spent / x.categories[0].spent * 100}%;background:${c.color}"></span></div></div>`).join("") : ""}
    ${x.hours ? `<div class="muted tiny" style="margin-top:10px">That's ${x.hours} hours of your work.</div>` : ""}</div>`;
  main.innerHTML = `<div class="head"><div><h1>Weekly recap</h1><div class="muted">Your week in one look. Backer also sends a money-weather notification each morning on your PC.</div></div></div>
    <div class="grid g2">${card(r.last, "Last week")}${card(r.this, "This week so far")}</div>`;
};

/* ---------- Settings: new sections ---------- */
const _set4 = pages.settings;
pages.settings = async () => {
  await _set4();
  const s = await api("/api/settings");
  const oldAi = $$("main .card").find(c => /AI \(Claude\)/.test(($("h2", c) || {}).textContent || ""));
  const aiCard = `<div class="card" id="ai4"><h2>AI</h2>
    <div class="seg" id="aiProv"><button data-p="claude" class="${s.ai_provider !== "local" ? "on" : ""}">Claude (cloud)</button><button data-p="local" class="${s.ai_provider === "local" ? "on" : ""}">Private, on this PC</button></div>
    <div id="aiClaude" style="margin-top:12px;${s.ai_provider === "local" ? "display:none" : ""}">
      ${s.ai_key_set ? `<div class="callout"><b class="pos">● Key saved</b><div class="muted tiny">Models: ${esc(s.ai_model)} (answers) · ${esc(s.ai_fast_model)} (categorizing, receipts)</div></div>` : `<div class="muted tiny">Smartest answers. Uses your Claude API key from console.anthropic.com and costs a little per question.</div>`}
      <div class="form" style="margin-top:10px"><label class="field">${s.ai_key_set ? "Replace API key" : "Claude API key"}<input id="aiKey4" type="password" placeholder="sk-ant-…" autocomplete="off"></label>
        <div class="two"><label class="field">Answer model<input id="aiM4" value="${esc(s.ai_model)}"></label><label class="field">Fast model<input id="aiF4" value="${esc(s.ai_fast_model)}"></label></div></div></div>
    <div id="aiLocal" style="margin-top:12px;${s.ai_provider === "local" ? "" : "display:none"}">
      <div class="muted tiny">Free, and your money data never leaves this computer. Runs on your own graphics card through Ollama.</div>
      <ol class="steps tiny" style="margin-top:10px"><li>Install Ollama from <a href="https://ollama.com/download" target="_blank" rel="noopener">ollama.com/download</a>.</li>
        <li>Open a terminal and run <span class="mono">ollama pull gemma4:12b</span> (about 8 GB; reads receipts too). For something smaller and faster, pick a smaller model from <a href="https://ollama.com/library" target="_blank" rel="noopener">ollama.com/library</a>.</li>
        <li>Click Check below and pick the model.</li></ol>
      <div class="form"><div class="two"><label class="field">Ollama address<input id="olUrl" value="${esc(s.ollama_url)}"></label>
        <label class="field">Model<select id="olModel"><option value="${esc(s.ollama_model)}">${esc(s.ollama_model || "Click Check")}</option></select></label></div>
        <div class="row"><button class="btn ghost small" id="olCheck">Check</button><span class="tiny" id="olMsg"></span></div></div></div>
    <div class="actions">${s.ai_key_set ? `<button class="btn danger" id="aiOff4" style="margin-right:auto">Remove Claude key</button>` : ""}<button class="btn" id="aiSave4">Save</button></div></div>`;
  if (oldAi) oldAi.outerHTML = aiCard; else $("main .grid").insertAdjacentHTML("beforeend", aiCard);
  $("main .grid").insertAdjacentHTML("afterbegin", `<div class="card" id="mine4"><h2>Money habits</h2><div class="form">
    <div class="two"><label class="field">Spending money per week (blank = automatic)<input id="mCash" type="number" step="5" value="${esc(s.cash_week)}" placeholder="auto from Safe to spend"></label></div>
    <div class="two"><label class="field">Your take-home per hour (blank = from Income)<input id="mHr" type="number" step="0.01" value="${esc(s.hourly_override)}" placeholder="${s.wage.rate ? s.wage.rate.toFixed(2) : "add hours in Income"}"></label>
    <label class="field">Your name (greeting and letters)<input id="mName" value="${esc(s.your_name)}"></label></div>
    <label class="check"><input type="checkbox" id="mWx" ${s.weather_notify ? "checked" : ""}> Morning summary notification on this PC</label>
    <div class="muted tiny">${esc(s.wage.how)}${s.wage.rate ? ` Right now: ${money(s.wage.rate)}/hr.` : ""}</div>
    <div class="actions" style="margin-top:0"><button class="btn" id="mSave">Save</button></div></div></div>`);
  let prov = s.ai_provider === "local" ? "local" : "claude";
  $$("#aiProv button").forEach(b => b.onclick = () => {
    prov = b.dataset.p;
    $$("#aiProv button").forEach(x => x.classList.toggle("on", x === b));
    $("#aiClaude").style.display = prov === "claude" ? "" : "none";
    $("#aiLocal").style.display = prov === "local" ? "" : "none";
  });
  $("#olCheck").onclick = async () => {
    await api("/api/settings/save", { ollama_url: $("#olUrl").value });
    const r = await api("/api/ai/ollama");
    if (!r.running) { $("#olMsg").innerHTML = `<span class="red">Ollama isn't running. Open the Ollama app and try again.</span>`; return; }
    if (!r.models.length) { $("#olMsg").innerHTML = `<span class="amber">Ollama is running but has no models. Run the pull command above.</span>`; return; }
    $("#olModel").innerHTML = r.models.map(m => `<option value="${esc(m.name)}" ${m.name === s.ollama_model ? "selected" : ""}>${esc(m.name)} (${m.size_gb} GB)</option>`).join("");
    $("#olMsg").innerHTML = `<span class="pos">Connected. ${r.models.length} model${r.models.length === 1 ? "" : "s"} found.</span>`;
  };
  $("#aiSave4").onclick = async () => {
    try {
      const body = { ai_provider: prov, ai_model: $("#aiM4").value, ai_fast_model: $("#aiF4").value, ollama_url: $("#olUrl").value, ollama_model: $("#olModel").value };
      if ($("#aiKey4").value) body.ai_key = $("#aiKey4").value;
      await api("/api/settings/save", body); toast(prov === "local" ? "Private AI on. Your data stays on this PC." : "AI saved."); route();
    } catch (e) { toast(e.message, true); }
  };
  if ($("#aiOff4")) $("#aiOff4").onclick = async () => { await api("/api/settings/save", { ai_key_clear: true }); route(); };
  $("#mSave").onclick = async () => {
    try {
      await api("/api/settings/save", { cash_week: $("#mCash").value, hourly_override: $("#mHr").value, your_name: $("#mName").value, weather_notify: $("#mWx").checked });
      await loadWage(true); toast("Saved."); route();
    } catch (e) { toast(e.message, true); }
  };
};

/* Budgets, goals, debt payoff, Ask Backer and transfers. */
"use strict";

$("#menuBtn").onclick = () => $(".side").classList.toggle("open");

function md(text) {
  const lines = esc(text || "").split("\n");
  let html = "", inList = false;
  const inline = s => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|[^*])\*([^*]+)\*/g, "$1<i>$2</i>").replace(/`([^`]+)`/g, "<code>$1</code>");
  for (const raw of lines) {
    const l = raw.trimEnd();
    if (/^\s*[-*•] /.test(l)) { if (!inList) { html += "<ul>"; inList = true; } html += `<li>${inline(l.replace(/^\s*[-*•] /, ""))}</li>`; continue; }
    if (inList) { html += "</ul>"; inList = false; }
    const h = l.match(/^(#{1,3}) (.*)/);
    if (h) html += `<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`;
    else if (l.trim()) html += `<p>${inline(l)}</p>`;
  }
  if (inList) html += "</ul>";
  return `<div class="md">${html}</div>`;
}
function sw(id, on) { return `<label class="switch"><input type="checkbox" id="${id}" ${on ? "checked" : ""}><span></span></label>`; }
function monthName(ym) { const [y, m] = ym.split("-").map(Number); return new Date(y, m - 1, 1).toLocaleDateString("en-US", { month: "long", year: "numeric" }); }

function forecastChart(points, cushion, h = 220) {
  if (!points || points.length < 2) return "";
  const w = 760, padL = 52, padB = 22;
  const vals = points.map(p => p.balance);
  let min = Math.min(0, ...vals, cushion || 0), max = Math.max(...vals, 10);
  const span = max - min || 1;
  min -= span * 0.05; max += span * 0.08;
  const x = i => padL + (i / (points.length - 1)) * (w - padL - 8);
  const y = v => 8 + (1 - (v - min) / (max - min)) * (h - padB - 8);
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.balance).toFixed(1)}`).join(" ");
  const ticks = [max, (max + min) / 2, min].map(v => `<text x="4" y="${y(v) + 4}">${money(v, { whole: true })}</text><line x1="${padL}" x2="${w}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/>`).join("");
  let marks = "";
  points.forEach((p, i) => (p.events || []).forEach(e => {
    const col = e.type === "pay" ? "var(--green)" : e.type === "credit" ? "#B48CFF" : "var(--gold)";
    marks += `<circle cx="${x(i)}" cy="${y(p.balance)}" r="4.5" fill="${col}"><title>${fmtDate(p.date)}: ${esc(e.name)} ${money(e.amount, { sign: true })}</title></circle>`;
  }));
  const labels = [[0, "start"], [Math.floor(points.length / 2), "middle"], [points.length - 1, "end"]].map(([i, a]) => `<text x="${x(i)}" y="${h - 4}" text-anchor="${a}">${fmtDate(points[i].date)}</text>`).join("");
  const zero = min < 0 ? `<line x1="${padL}" x2="${w}" y1="${y(0)}" y2="${y(0)}" stroke="var(--red)" stroke-dasharray="4 4"/><text x="${w - 4}" y="${y(0) - 4}" text-anchor="end" style="fill:var(--red)">$0</text>` : "";
  const cush = cushion ? `<line x1="${padL}" x2="${w}" y1="${y(cushion)}" y2="${y(cushion)}" stroke="var(--amber)" stroke-dasharray="2 5" opacity=".7"/>` : "";
  const neg = vals.some(v => v < 0);
  return `<svg viewBox="0 0 ${w} ${h}" width="100%">${ticks}${zero}${cush}
    <path d="${d} L${x(points.length - 1)},${y(min)} L${x(0)},${y(min)} Z" fill="${neg ? "rgba(255,107,107,.10)" : "rgba(91,184,240,.10)"}"/>
    <path class="draw" pathLength="1" d="${d}" fill="none" stroke="${neg ? "var(--red)" : "var(--powder)"}" stroke-width="2.5"/>${marks}${labels}</svg>`;
}

/* ---------- Budgets ---------- */
pages.budgets = async () => {
  const b = await api("/api/budgets");
  const t = new Date(), daysIn = new Date(t.getFullYear(), t.getMonth() + 1, 0).getDate();
  main.innerHTML = `
  <div class="head"><div><h1>Budgets</h1><div class="muted">Give every dollar a job. Whatever you don't spend rolls into next month; overspending comes out of next month.</div></div>
    <button class="btn" id="addBud">+ Add budget</button></div>
  ${b.budgets.length ? `<div class="grid g3" style="margin-bottom:16px">
    <div class="card"><div class="stat-label">Budgeted this month</div><div class="stat">${money(b.total_available)}</div></div>
    <div class="card"><div class="stat-label">Spent</div><div class="stat">${money(b.total_spent)}</div></div>
    <div class="card"><div class="stat-label">Left</div><div class="stat ${b.total_available - b.total_spent < 0 ? "red" : "pos"}">${money(b.total_available - b.total_spent)}</div><div class="muted tiny">${daysIn - t.getDate() + 1} days left</div></div>
  </div>` : ""}
  <div class="grid g2">
    ${b.budgets.map(x => `<div class="card" style="cursor:pointer" data-bud="${esc(x.category)}">
      <div class="row between"><span class="row"><span style="width:10px;height:10px;border-radius:50%;background:${x.color}"></span><b>${esc(x.category)}</b></span>
        <span class="status-${x.status} tiny">${x.status === "over" ? "Over budget" : x.status === "pace" ? "On pace to go over" : "On track"}</span></div>
      <div class="row between" style="margin:12px 0 8px"><span class="stat" style="margin:0;font-size:22px">${money(x.spent)}</span><span class="muted">of ${money(x.available)}</span></div>
      <div class="bar" style="height:10px;position:relative"><span style="width:${Math.min(x.pct, 100)}%;background:${x.status === "over" ? "var(--red)" : x.status === "pace" ? "var(--amber)" : x.color}"></span>
        <i style="position:absolute;left:${(t.getDate() / daysIn) * 100}%;top:-3px;bottom:-3px;width:2px;background:var(--text);opacity:.5" title="today"></i></div>
      <div class="row between tiny muted" style="margin-top:8px"><span>${x.left >= 0 ? `${money(x.left)} left · ${money(x.per_day_left)}/day` : `${money(-x.left)} over`}</span>
        <span>${money(x.amount)}/mo${x.carry ? ` ${x.carry > 0 ? "+" : "−"} ${money(Math.abs(x.carry))} rolled over` : ""}</span></div>
    </div>`).join("")}
  </div>
  ${!b.budgets.length ? `<div class="card"><div class="empty"><b>No budgets yet</b>Start with the suggestions below — they're based on what you actually spent the last 3 months.</div></div>` : ""}
  ${b.suggestions.length ? `<div class="card" style="margin-top:16px"><h2>Suggested budgets</h2>
    <div class="muted tiny" style="margin-bottom:8px">Based on your average over the last 3 full months.</div>
    ${b.suggestions.map(sg => `<div class="list-item"><div>${esc(sg.category)} <span class="muted tiny">avg ${money(sg.avg)}/mo</span></div>
      <button class="btn ghost small" data-sug="${esc(sg.category)}" data-amt="${sg.suggested}">Budget ${money(sg.suggested, { whole: true })}</button></div>`).join("")}</div>` : ""}`;
  $("#addBud").onclick = () => budgetModal({});
  $$("[data-bud]").forEach(el => el.onclick = () => budgetModal(b.budgets.find(x => x.category === el.dataset.bud)));
  $$("[data-sug]").forEach(el => el.onclick = async () => { await api("/api/budgets/save", { category: el.dataset.sug, amount: el.dataset.amt }); toast("Budget added."); route(); });
};
function budgetModal(x) {
  openModal(`<h2>${x.category ? esc(x.category) + " budget" : "New budget"}</h2>
    <div class="form">
      ${x.category ? "" : `<label class="field">Category<select id="bdC">${catOptions("Food & Drink")}</select></label>`}
      <label class="field">Per month<input id="bdA" type="number" step="1" value="${x.amount || ""}" placeholder="150"></label>
      ${x.history && x.history.length ? `<div class="muted tiny">History: ${x.history.map(h => `${monthName(h.month).split(" ")[0]} ${money(h.spent, { whole: true })}/${money(h.available, { whole: true })}`).join(" · ")}</div>` : ""}
    </div>
    <div class="actions">${x.category ? `<button class="btn danger" id="bdDel" style="margin-right:auto">Remove</button>` : ""}<button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="bdS">Save</button></div>`);
  $("#bdS").onclick = async () => { try { await api("/api/budgets/save", { category: x.category || $("#bdC").value, amount: $("#bdA").value }); closeModal(); route(); } catch (e) { toast(e.message, true); } };
  if ($("#bdDel")) $("#bdDel").onclick = async () => { await api("/api/budgets/save", { category: x.category, amount: 0 }); closeModal(); route(); };
}

/* ---------- Goals ---------- */
pages.goals = async () => {
  const r = await api("/api/goals");
  main.innerHTML = `
  <div class="head"><div><h1>Savings goals</h1><div class="muted">Money you put toward a goal is held out of Safe to Spend${r.reserved ? ` (${money(r.reserved)} right now)` : ""}.</div></div>
    <button class="btn" id="addGoal">+ New goal</button></div>
  <div class="grid g2">
  ${r.goals.map(g => `<div class="card">
    <div class="row between"><div class="row"><span style="font-size:30px">${esc(g.emoji)}</span><div><b style="font-size:16px">${esc(g.name)}</b>
      <div class="muted tiny">${g.done_at ? `Done ${fmtDate(g.done_at)} 🏆` : g.target_date ? `by ${fmtDate(g.target_date, { month: "short", day: "numeric", year: "numeric" })}${g.days_left != null ? ` · ${g.days_left < 0 ? "past due" : g.days_left + " days"}` : ""}` : "no deadline"}</div></div></div>
      <button class="btn ghost small" data-edit="${g.id}">✎</button></div>
    <div class="row between" style="margin:14px 0 8px"><span class="stat" style="margin:0;font-size:24px">${money(g.saved)}</span><span class="muted">of ${money(g.target)} · ${g.pct}%</span></div>
    <div class="progress"><span style="width:${g.pct}%"></span></div>
    ${!g.done_at && g.per_paycheck ? `<div class="callout" style="margin-top:12px">Put <b>${money(g.per_paycheck)}</b> from each paycheck <span class="muted tiny">(${g.paychecks_left} expected: ${esc(g.basis)})</span> — or ${money(g.per_week)}/week.</div>`
      : !g.done_at && g.target_date && g.remaining > 0 ? `<div class="callout" style="margin-top:12px">About ${money(g.per_week)}/week gets you there.</div>` : ""}
    ${g.done_at ? "" : `<div class="row" style="margin-top:12px"><input type="number" step="0.01" placeholder="Amount" id="ga${g.id}" style="width:120px"><button class="btn small" data-add="${g.id}">Add</button><button class="btn ghost small" data-take="${g.id}">Take out</button></div>`}
  </div>`).join("")}
  </div>
  ${!r.goals.length ? `<div class="card"><div class="empty"><b>No goals yet</b>Saving for a GPU, a trip, an emergency fund, next semester's books? Make it a goal.</div></div>` : ""}`;
  $("#addGoal").onclick = () => goalModal({});
  $$("[data-edit]").forEach(el => el.onclick = () => goalModal(r.goals.find(g => g.id == el.dataset.edit)));
  const move = async (id, sign) => {
    const v = +$("#ga" + id).value;
    if (!v) return toast("Type an amount first.", true);
    const res = await api("/api/goals/add", { id, amount: v * sign });
    toast(res.done ? "Goal complete. Let's go! 🏆" : sign > 0 ? `Added ${money(v)}.` : `Took out ${money(v)}.`);
    if (res.done) confetti(140);
    route();
  };
  $$("[data-add]").forEach(el => el.onclick = () => move(+el.dataset.add, 1));
  $$("[data-take]").forEach(el => el.onclick = () => move(+el.dataset.take, -1));
};
function goalModal(g) {
  const emojis = ["🎯", "🖥️", "🎮", "👟", "✈️", "🚗", "📚", "🛟", "🎓", "🏠", "🎁", "💍"];
  openModal(`<h2>${g.id ? "Edit goal" : "New goal"}</h2>
    <div class="form">
      <div class="row wrap" id="emo">${emojis.map(e => `<span class="chip ${e === (g.emoji || "🎯") ? "on" : ""}" data-e="${e}">${e}</span>`).join("")}</div>
      <label class="field">What for?<input id="goN" value="${esc(g.name || "")}" placeholder="Emergency fund"></label>
      <div class="two"><label class="field">Target amount<input id="goT" type="number" value="${g.target || ""}"></label>
      <label class="field">Already saved<input id="goS" type="number" step="0.01" value="${g.saved || ""}"></label></div>
      <div class="two"><label class="field">Target date (optional)<input id="goD" type="date" value="${esc(g.target_date || "")}"></label>
      <label class="field">Where is that money?<select id="goH"><option value="cash">In checking, so set it aside</option><option value="elsewhere" ${g.held === "elsewhere" ? "selected" : ""}>In savings or somewhere else</option></select></label></div>
    </div>
    <div class="actions">${g.id ? `<button class="btn danger" id="goDel" style="margin-right:auto">Delete</button>` : ""}<button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="goSave">Save</button></div>`);
  let emoji = g.emoji || "🎯";
  $$("#emo .chip").forEach(c => c.onclick = () => { emoji = c.dataset.e; $$("#emo .chip").forEach(x => x.classList.toggle("on", x === c)); });
  $("#goSave").onclick = async () => { try { await api("/api/goals/save", { id: g.id, name: $("#goN").value, target: $("#goT").value, saved: $("#goS").value, target_date: $("#goD").value, held: $("#goH").value, emoji }); closeModal(); route(); } catch (e) { toast(e.message, true); } };
  if ($("#goDel")) $("#goDel").onclick = async () => { if (confirm("Delete this goal?")) { await api("/api/goals/delete", { id: g.id }); closeModal(); route(); } };
}

/* ---------- Wishlist ---------- */

/* ---------- Debt payoff ---------- */
pages.payoff = async () => {
  const p = await api("/api/payoff");
  const s = p.settings || {};
  const plans = p.plans || {};
  const pl = (k, label) => plans[k] ? `<tr><td>${label}</td><td class="amt">${money(plans[k].payment || (k === "minimum" ? p.min_payment : p.monthly_payment))}/mo</td>
    <td class="amt">${plans[k].never ? "never 😬" : plans[k].months + " mo"}</td><td class="amt">${plans[k].never ? "—" : money(plans[k].interest)}${plans[k].back_interest ? `<div class="red tiny">${money(plans[k].back_interest)} of it lands at once when the promo ends</div>` : ""}</td><td class="amt hide-sm">${plans[k].payoff_date ? monthName(plans[k].payoff_date) : "—"}</td></tr>` : "";
  main.innerHTML = `
  <div class="head"><div><h1>Debt payoff</h1><div class="muted">What it takes to be done with a card, and what the interest costs if you drag it out.</div></div></div>
  <div class="grid g3">
    <div class="card"><div class="stat-label">You owe</div><div class="stat ${p.balance ? "red" : "pos"}">${money(p.balance)}</div><div class="muted tiny">${s.balance_override ? "typed in by you" : "from your credit accounts"}</div></div>
    <div class="card"><div class="stat-label">Interest saved with your plan</div><div class="stat pos">${p.interest_saved != null ? money(p.interest_saved) : "—"}</div><div class="muted tiny">vs paying the minimum</div></div>
    <div class="card"><div class="stat-label">Promo balance</div><div class="stat">${p.promo_balance ? money(p.promo_balance) : "—"}</div><div class="muted tiny">${p.promo_end ? `0% ends ${fmtDate(p.promo_end, { month: "short", day: "numeric", year: "numeric" })}` : "no promo set"}</div></div>
  </div>
  ${p.promo_warning ? `<div class="callout warn" style="margin-top:16px">⚠ Your payment won't clear the promo balance in time. "No interest if paid in full" promos usually charge <b>all the deferred interest back</b> if anything is left when the promo ends. Pay at least <b>${money(p.promo_needed_per_month)}/mo</b> toward it.</div>` : ""}
  <div class="grid g2" style="margin-top:16px">
    <div class="card"><h2>Your numbers</h2>
      <div class="form">
        <div class="two"><label class="field">APR % (on your statement)<input id="pA" type="number" step="0.01" value="${esc(s.apr || "29.99")}"></label>
        <label class="field">Your monthly payment<input id="pM" type="number" step="0.01" value="${esc(s.monthly_payment || "")}" placeholder="e.g. 60"></label></div>
        <div class="two"><label class="field">Minimum payment (blank = estimate)<input id="pMin" type="number" step="0.01" value="${esc(s.min_payment || "")}"></label>
        <label class="field">Payment day of month<input id="pD" type="number" min="1" max="28" value="${esc(s.payment_day || "")}" placeholder="adds it to the forecast"></label></div>
        <div class="two"><label class="field">Promo (0%) balance, if any<input id="pPB" type="number" step="0.01" value="${esc(s.promo_balance || "")}"></label>
        <label class="field">Promo ends<input id="pPE" type="date" value="${esc(s.promo_end || "")}"></label></div>
        <label class="field">When you made that purchase (for the interest it's hiding)<input id="pPS" type="date" value="${esc(s.promo_start || "")}"></label>
        <label class="field">Balance override (blank = use synced/imported balance)<input id="pBO" type="number" step="0.01" value="${esc(s.balance_override || "")}"></label>
        <div class="actions" style="margin-top:4px"><button class="btn" id="pSave">Save &amp; recalculate</button></div>
      </div></div>
    <div class="card"><h2>Ways to pay it off</h2>
      ${p.empty ? `<div class="empty"><b>Nothing owed 🎉</b>Or Backer doesn't know your balance yet — add a credit account or type the balance in.</div>` : `
      <table><thead><tr><th>Plan</th><th class="amt">Payment</th><th class="amt">Time</th><th class="amt">Interest</th><th class="amt hide-sm">Done by</th></tr></thead><tbody>
      ${pl("minimum", "Minimum only")}${pl("yours", "<b>Your plan</b>")}${pl("in_3", "Done in 3 months")}${pl("in_6", "Done in 6 months")}${pl("in_12", "Done in 12 months")}
      </tbody></table>
      ${plans.yours && plans.yours.schedule ? `<div style="margin-top:14px">${lineChart(plans.yours.schedule.map(x => ({ value: -x.balance })), 600, 110)}<div class="muted tiny">Your plan: balance going to $0</div></div>` : ""}`}
    </div>
  </div>`;
  $("#pSave").onclick = async () => {
    await api("/api/payoff/save", { apr: $("#pA").value, monthly_payment: $("#pM").value, min_payment: $("#pMin").value, payment_day: $("#pD").value, promo_balance: $("#pPB").value, promo_end: $("#pPE").value, promo_start: $("#pPS").value, balance_override: $("#pBO").value });
    toast("Saved."); route();
  };
};

/* ---------- Ask Backer (AI) ---------- */
pages.ask = async () => {
  const h = await api("/api/ai/history");
  if (!h.enabled) {
    main.innerHTML = `<div class="head"><div><h1>Ask Backer ✦</h1><div class="muted">Ask questions about your money in plain English.</div></div></div>
    <div class="card"><h2>Turn on AI features</h2><ol class="steps">
      <li>Go to <b>console.anthropic.com</b>, sign in, and add a few dollars of credit (questions cost about a cent or two each).</li>
      <li>Create an API key (Settings → API Keys).</li>
      <li>Paste it in Backer → <a href="#/settings">Settings → AI</a>.</li></ol>
      <div class="muted tiny">When you use an AI feature, Backer sends the needed numbers and transaction lines to Anthropic's API to get the answer. Nothing is sent otherwise.</div></div>`;
    return;
  }
  const t = new Date(), lastMonth = new Date(t.getFullYear(), t.getMonth() - 1, 1);
  const lm = `${lastMonth.getFullYear()}-${String(lastMonth.getMonth() + 1).padStart(2, "0")}`;
  main.innerHTML = `
  <div class="head"><div><h1>Ask Backer ✦</h1><div class="muted">Your money, in plain English.</div></div>
    <div class="row"><button class="btn ghost" id="aiCat">Auto-categorize leftovers</button><button class="btn ghost" id="aiClear">Clear chat</button></div></div>
  <div class="grid g3">
    <div class="card span2">
      <div class="chat" id="chat">${h.messages.length ? h.messages.map(m => `<div class="msg ${m.role}">${m.role === "assistant" ? md(m.content) : esc(m.content)}</div>`).join("")
        : `<div class="muted">Try one of these:</div>`}</div>
      <div class="row wrap" style="margin:12px 0;gap:8px">${["How much did I spend on food since September?", "Can I afford $200 shoes this month?", "What's my biggest money leak?", "What's due before my next paycheck?"].map(q => `<span class="chip" data-q="${esc(q)}">${esc(q)}</span>`).join("")}</div>
      <div class="row"><input id="q" placeholder="Ask anything about your money…" style="flex:1" autocomplete="off"><button class="btn" id="send">Ask</button></div>
    </div>
    <div class="stack">
      <div class="card"><h2>Monthly report card</h2><div class="muted tiny" style="margin-bottom:10px">An honest (slightly roasting) grade for a month.</div>
        <div class="row"><select id="rcM">${monthOptions(lm)}</select><button class="btn small" id="rcGo">Grade it</button></div>
        <div id="rcOut" style="margin-top:12px"></div></div>
      <div class="card"><h2>Receipt drop</h2>
        <div class="drop" id="drop">Drop a receipt or order screenshot here<br><span class="tiny">or click to pick one</span></div>
        <input type="file" id="rcFile" accept="image/*" style="display:none">
        <div class="muted tiny" style="margin-top:8px">Backer reads it and fills in a transaction for you to check.</div></div>
    </div>
  </div>`;
  const chat = $("#chat");
  chat.scrollTop = chat.scrollHeight;
  const send = async q => {
    q = (q || $("#q").value).trim();
    if (!q) return;
    $("#q").value = "";
    if (chat.querySelector(".muted")) chat.innerHTML = "";
    chat.insertAdjacentHTML("beforeend", `<div class="msg user">${esc(q)}</div><div class="msg assistant muted" id="thinking">Thinking…</div>`);
    chat.scrollTop = chat.scrollHeight;
    try {
      const r = await api("/api/ai/ask", { question: q });
      $("#thinking").outerHTML = `<div class="msg assistant">${md(r.answer)}</div>`;
    } catch (e) { $("#thinking").outerHTML = `<div class="msg assistant red">${esc(e.message)}</div>`; }
    chat.scrollTop = chat.scrollHeight;
  };
  $("#send").onclick = () => send();
  $("#q").onkeydown = e => { if (e.key === "Enter") send(); };
  $$("[data-q]").forEach(c => c.onclick = () => send(c.dataset.q));
  $("#aiClear").onclick = async () => { await api("/api/ai/clear", {}); route(); };
  $("#aiCat").onclick = async () => {
    const b = $("#aiCat"); b.disabled = true; b.textContent = "Categorizing…";
    try { const r = await api("/api/ai/categorize", {}); toast(r.message); } catch (e) { toast(e.message, true); }
    b.disabled = false; b.textContent = "Auto-categorize leftovers";
  };
  $("#rcGo").onclick = async () => {
    $("#rcOut").innerHTML = `<div class="muted">Grading…</div>`;
    try { const r = await api("/api/ai/report", { month: $("#rcM").value }); $("#rcOut").innerHTML = md(r.report); }
    catch (e) { $("#rcOut").innerHTML = `<div class="red">${esc(e.message)}</div>`; }
  };
  setupReceiptDrop($("#drop"), $("#rcFile"));
};
function setupReceiptDrop(drop, input) {
  const handle = async file => {
    if (!file) return;
    if (file.size > 4.5 * 1024 * 1024) return toast("That image is too big (max ~4MB). Try a screenshot.", true);
    drop.textContent = "Reading it…";
    const b64 = await new Promise(res => { const r = new FileReader(); r.onload = () => res(String(r.result).split(",")[1]); r.readAsDataURL(file); });
    try {
      const d = await api("/api/ai/receipt", { image: b64, media_type: file.type });
      drop.innerHTML = "Drop another receipt here";
      await loadLookups();
      addCashModal();
      $("#aAmt").value = d.total || "";
      if (d.date) $("#aDate").value = d.date;
      $("#aDesc").value = d.merchant || "";
      if (d.category) $("#aCat").value = d.category;
      if (d.is_refund) $$("#aType button")[1].click();
      toast("Check it and hit Add." + (d.items && d.items.length ? " Items: " + d.items.join(", ") : ""));
    } catch (e) { drop.innerHTML = "Drop a receipt or order screenshot here"; toast(e.message, true); }
  };
  drop.onclick = () => input.click();
  input.onchange = () => handle(input.files[0]);
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); handle(e.dataTransfer.files[0]); };
}

/* ---------- Accounts: transfers card ---------- */
const _acc1 = pages.accounts;
pages.accounts = async () => {
  await _acc1();
  const r = await api("/api/transfers");
  main.insertAdjacentHTML("beforeend", `<div class="card" style="margin-top:16px">
    <div class="row between"><h2>Transfers between your accounts</h2><button class="btn ghost small" id="trFind">Find transfers</button></div>
    <div class="muted tiny" style="margin-bottom:8px">When money leaves one of your accounts and lands in another (like paying a card from checking), Backer links the two so it doesn't count as spending or income.</div>
    ${r.pairs.length ? r.pairs.map(p => `<div class="list-item"><div><div>${esc(p.from)} → ${esc(p.to)}</div><div class="muted tiny">${fmtDate(p.date)} · ${esc(p.from_desc)}</div></div>
      <div class="row"><b>${money(p.amount)}</b><button class="btn ghost small" data-unl="${esc(p.transfer_id)}" title="Not a transfer">Unlink</button></div></div>`).join("")
      : `<div class="muted">No linked transfers yet.</div>`}</div>`);
  $("#trFind").onclick = async () => { const m = await api("/api/transfers/match", {}); toast(m.matched ? `Linked ${m.matched} transfer${m.matched > 1 ? "s" : ""}.` : "No new transfers found."); route(); };
  $$("[data-unl]").forEach(b => b.onclick = async () => { await api("/api/transfers/unlink", { transfer_id: b.dataset.unl }); toast("Unlinked. Fix the categories in Transactions if needed."); route(); });
};

/* ---------- Transactions: receipt button + export ---------- */
const _tx1 = pages.transactions;
pages.transactions = async () => {
  await _tx1();
  const head = $(".head > button#addTx");
  if (head) head.insertAdjacentHTML("beforebegin", `<a class="btn ghost" href="/api/export.xlsx" style="text-decoration:none">⬇ Excel</a>`);
  if (head) head.parentElement.style.gap = "10px";
  if (head) head.parentElement.classList.add("row");
};

/* ---------- Settings additions ---------- */
const _set1 = pages.settings;
pages.settings = async () => {
  await _set1();
  const [s, sc] = await Promise.all([api("/api/settings"), api("/api/system/shortcuts").catch(() => ({ windows: false }))]);
  const grid = $("main .grid");
  grid.children[1].insertAdjacentHTML("afterend", `
    <div class="card"><h2>Updates</h2>
      <div class="muted tiny" style="margin-bottom:10px">You're on Backer ${esc(s.version)}. To update, download the new version from GitHub, open it, and use the button below to bring your data over.</div>
      <button class="btn ghost small" id="findData" style="margin-top:6px">Find data from another Backer folder</button>
      <div id="foundData2" style="margin-top:10px"></div>
    </div>
    <div class="card"><h2>App</h2>
      ${sc.windows ? `<div class="list-item"><div>Desktop shortcut<div class="muted tiny">Opens Backer with no black window</div></div>${sw("scDesk", sc.desktop)}</div>
      <div class="list-item"><div>Start with Windows<div class="muted tiny">Runs quietly in the background when you log in</div></div>${sw("scStart", sc.startup)}</div>` : `<div class="muted tiny">Shortcuts are available on Windows.</div>`}
      <div class="row wrap" style="margin-top:12px"><button class="btn ghost small" id="bkNow">Back up now</button><a class="btn ghost small" href="/api/export.xlsx" style="text-decoration:none">⬇ Export to Excel</a><button class="btn danger small" id="quit" style="margin-left:auto">Quit Backer</button></div>
      <div class="muted tiny" style="margin-top:8px">Backer backs itself up once a day (keeps the last 20) in <span class="mono">data\\backups</span>.${s.backups.length ? ` Latest: ${esc(s.backups[0].name)}` : ""}</div>
    </div>
    <div class="card"><h2>Goals &amp; wishlist</h2><div class="form">
      <div class="muted tiny">Paydays and pay amounts now live on each job in Income.</div>
      <div class="two"><label class="field">Wishlist cool-off (hours)<input id="sCool" type="number" value="${s.cooloff_hours}"></label>
      <label class="check" style="align-self:end;padding-bottom:10px"><input type="checkbox" id="sRG" ${s.reserve_goals ? "checked" : ""}> Hold goal savings out of Safe to Spend</label></div>
      <div class="actions" style="margin-top:0"><button class="btn" id="sV2Save">Save</button></div></div></div>
    <div class="card"><h2>AI (Claude)</h2>
      ${s.ai_enabled ? `<div class="callout"><b class="pos">● Connected</b><div class="muted tiny">Models: ${esc(s.ai_model)} (answers) · ${esc(s.ai_fast_model)} (categorizing, receipts)</div></div>` : `<div class="muted tiny" style="margin-bottom:8px">Powers Ask Backer, auto-categorizing, receipt drop and report cards. Get a key at console.anthropic.com.</div>`}
      <div class="form" style="margin-top:10px">
        <label class="field">${s.ai_enabled ? "Replace API key" : "Claude API key"}<input id="aiKey" type="password" placeholder="sk-ant-…" autocomplete="off"></label>
        <div class="two"><label class="field">Answer model<input id="aiM" value="${esc(s.ai_model)}"></label><label class="field">Fast model<input id="aiF" value="${esc(s.ai_fast_model)}"></label></div>
        <div class="actions" style="margin-top:0">${s.ai_enabled ? `<button class="btn danger" id="aiOff" style="margin-right:auto">Remove key</button>` : ""}<button class="btn" id="aiSave">Save</button></div>
        <div class="muted tiny">Type the key here on your PC — never paste it into a chat.</div></div></div>
    <div class="card"><h2>Use Backer on your phone</h2>
      <div class="muted tiny" style="margin-bottom:10px">Off unless you turn it on. Home Wi-Fi only, never school, work or public Wi-Fi, because the connection isn't encrypted. A phone needs a one-time code from this PC and your PIN.</div>
      <div class="form">
        <div class="two"><label class="field">PIN (8 digits or more)<input id="phPin" type="password" inputmode="numeric" autocomplete="off" maxlength="16" placeholder="${s.phone_pin_set ? "•••••••• (set)" : "Pick a new one"}"></label>
        <label class="check" style="align-self:end;padding-bottom:10px">${sw("phOn", s.phone_access)} Allow phone access</label></div>
        <div class="actions" style="margin-top:0"><button class="btn" id="phSave">Save</button></div>
        ${s.phone_access ? s.phone_active ? `<div class="callout">On your phone, open <b class="mono" style="font-size:14px">${esc(s.phone_url)}</b><div id="phCode" class="muted tiny" style="margin-top:6px">Then get a code for it here. It works once, for 5 minutes.</div>
            <button class="btn small" id="phNew" style="margin-top:10px">Get a one-time code</button></div>`
          : `<div class="callout warn">Restart Backer to turn this on (Quit Backer, then open it again). If Windows asks, allow private networks only.</div>` : ""}
        ${s.phones ? `<div class="row between"><span class="muted tiny">${s.phones} phone${s.phones === 1 ? "" : "s"} signed in</span><button class="btn danger small" id="phOut">Sign out all phones</button></div>` : ""}
      </div></div>`);
  const on = (id, fn) => { if ($(id)) $(id).onclick = fn; };
  on("#findData", () => showFoundData($("#foundData2")).then(() => { if (!$("#foundData2").innerHTML) $("#foundData2").innerHTML = `<div class="muted tiny">No other Backer data found in Downloads, Documents or Desktop.</div>`; }));
  const shortcut = (id, which) => { if ($(id)) $(id).onchange = async e => { try { await api("/api/system/shortcut", { which, on: e.target.checked }); toast("Done."); } catch (err) { toast(err.message, true); e.target.checked = !e.target.checked; } }; };
  shortcut("#scDesk", "desktop"); shortcut("#scStart", "startup");
  on("#bkNow", async () => { const r = await api("/api/system/backup", {}); toast("Backed up: " + r.name); });
  on("#quit", async () => { if (confirm("Quit Backer? Open it again from the shortcut or Start Backer.")) { await api("/api/system/quit", {}); document.body.innerHTML = `<div class="empty" style="margin:auto"><b>Backer is closed.</b>Open it again from your desktop shortcut or Start Backer.bat.</div>`; } });
  on("#sV2Save", async () => { await api("/api/settings/save", { cooloff_hours: $("#sCool").value, reserve_goals: $("#sRG").checked }); toast("Saved."); });
  on("#aiSave", async () => { try { await api("/api/settings/save", { ai_key: $("#aiKey").value, ai_model: $("#aiM").value, ai_fast_model: $("#aiF").value }); toast("Saved."); route(); } catch (e) { toast(e.message, true); } });
  on("#aiOff", async () => { await api("/api/settings/save", { ai_key_clear: true }); route(); });
  on("#phNew", async () => {
    try { const r = await api("/api/phone/code", {}); $("#phCode").innerHTML = `Type this on your phone: <b class="mono" style="font-size:22px;color:var(--text)">${esc(r.code)}</b><br>It works once and runs out in ${r.minutes} minutes.`; }
    catch (e) { toast(e.message, true); }
  });
  on("#phOut", async () => { try { await api("/api/phone/signout", {}); toast("Every phone is signed out."); route(); } catch (e) { toast(e.message, true); } });
  on("#phSave", async () => {
    try {
      const body = { phone_access: $("#phOn").checked };
      if ($("#phPin").value) body.phone_pin = $("#phPin").value;
      if (body.phone_pin) await api("/api/settings/save", { phone_pin: body.phone_pin });
      await api("/api/settings/save", { phone_access: body.phone_access });
      toast("Saved."); route();
    } catch (e) { toast(e.message, true); }
  });
};

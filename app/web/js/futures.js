/* Futures: plays the next weeks thousands of times from your own spending, and shows what a purchase does to your odds. */
"use strict";

const rnd = seed => () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

/* ---------- Futures ---------- */
const Fut = {
  RUNS: 2000,
  play(inp, seed = 7) { // every future, before any purchases you drop in
    const n = inp.days, R = this.RUNS, r = rnd(seed), out = new Float32Array(R * (n + 1)), flat = new Float64Array(n + 1);
    inp.bills.forEach(b => { if (b.day <= n) flat[b.day] -= b.amount; });
    for (let k = 0; k < R; k++) {
      let bal = inp.cash; out[k * (n + 1)] = bal;
      const extra = {};
      inp.pay.forEach(p => { if (p.day <= n) extra[p.day] = (extra[p.day] || 0) + p.amount * p.swing[(r() * p.swing.length) | 0]; });
      for (let i = 1; i <= n; i++) {
        const pool = inp.pools[(inp.weekday0 + i) % 7];
        bal += flat[i] + (extra[i] || 0) - pool[(r() * pool.length) | 0];
        inp.loose.forEach(s => { if (r() < s.chance) bal += s.amounts[(r() * s.amounts.length) | 0]; });
        out[k * (n + 1) + i] = bal;
      }
    }
    return out;
  },
  shift(inp, buys, job) { // what your choices add or take away, by day
    const n = inp.days, s = new Float64Array(n + 1);
    buys.forEach(b => { for (let i = clamp(b.day, 0, n); i <= n; i++) s[i] -= b.amount * (b.grow === undefined ? 1 : b.grow); });
    if (job && job.amount > 0) for (let d = job.first; d <= n; d += job.every) for (let i = Math.max(0, d); i <= n; i++) s[i] += job.amount;
    return s;
  },
  odds(inp, paths, s) {
    const n = inp.days, R = this.RUNS, hits = new Uint32Array(n + 1), col = new Float32Array(R), q = { 5: [], 10: [], 25: [], 50: [], 75: [], 90: [], 95: [] };
    let zero = 0, cush = 0;
    for (let k = 0; k < R; k++) {
      let z = false, c = false;
      for (let i = 0; i <= n; i++) { const v = paths[k * (n + 1) + i] + s[i]; if (v < 0) z = true; if (!c && v < inp.cushion) { c = true; hits[i]++; } }
      zero += z; cush += c;
    }
    for (let i = 0; i <= n; i++) { for (let k = 0; k < R; k++) col[k] = paths[k * (n + 1) + i] + s[i]; col.sort(); for (const p in q) q[p].push(col[Math.floor(p / 100 * (R - 1))]); }
    let run = 0, lasts = null;
    for (let i = 0; i <= n; i++) { run += hits[i]; if (run * 2 >= R) { lasts = i; break; } }
    return { zero: zero / R, cushion: cush / R, lasts, q };
  },
};
const pctWords = p => p > 0 && p < .01 ? "under 1%" : p > .99 && p < 1 ? "over 99%" : Math.round(p * 100) + "%";
const dayDate = (inp, d) => { const x = new Date(inp.start + "T12:00:00"); x.setDate(x.getDate() + d); return x; };
const isoOf = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const shortDay = d => d.toLocaleDateString("en-US", { month: "short", day: "numeric" });

pages.futures = async () => {
  const inp = await api("/api/futures"), n = inp.days, paths = Fut.play(inp);
  const st = { buys: state.futBuys || [], job: state.futJob || null, hover: null };
  if (state.dropIn) { st.buys.push({ id: Date.now(), name: state.dropIn.name, amount: state.dropIn.amount, day: state.dropIn.day }); state.dropIn = null; }
  const base = Fut.odds(inp, paths, Fut.shift(inp, [], null));
  const hasPay = inp.pay.length || inp.loose.length;
  main.innerHTML = `<div class="head"><div><h1>Futures</h1><div class="muted">Your next ${n} days, played ${Fut.RUNS.toLocaleString()} times using your own spending from the last ${inp.history_days} days.</div></div></div>
  <div class="fut-say" id="futSay" aria-live="polite"></div>
  <div class="fut-grid">
    <div class="fut-stage" id="futStage"><svg id="futSvg" role="img" aria-label="Range of possible balances for the next ${n} days"></svg><div id="futGems"></div><div class="fut-tip" id="futTip" hidden></div></div>
    <aside class="fut-side">
      <section><h2>Drop test</h2><p class="muted tiny">Drag something onto the chart, or press it to drop it on today.</p>
        <div class="tray" id="tray"></div>
        <form class="row fut-add" id="futAdd"><input id="fName" placeholder="New shoes" aria-label="What is it?" autocomplete="off"><input id="fAmt" type="number" min="1" step="0.01" placeholder="$80" aria-label="Price"><button class="btn small">Add</button></form></section>
      <section><h2>What if I had a job?</h2>
        <div class="two"><label class="field">Take-home per check<input id="jAmt" type="number" min="0" step="1" placeholder="$400" value="${st.job ? st.job.amount : ""}"></label>
        <label class="field">Paid<select id="jEvery"><option value="14">Every 2 weeks</option><option value="7" ${st.job && st.job.every === 7 ? "selected" : ""}>Every week</option></select></label></div>
        <label class="field" style="margin-top:8px">First check<input id="jFirst" type="date" min="${inp.start}" value="${isoOf(dayDate(inp, st.job ? st.job.first : 21))}"></label></section>
    </aside>
  </div>
  <div id="futList"></div>
  <p class="muted tiny" style="max-width:74ch">How it works: for each future, Backer picks what you spent on a random past Monday for every Monday ahead, and so on, then adds your bills${hasPay ? " and the pay it expects" : ""}. ${hasPay ? "" : "No paychecks are counted, because Backer doesn't see any coming. "}It's odds from your own habits, not a promise.</p>`;

  const stage = $("#futStage"), svg = $("#futSvg"), gems = $("#futGems");
  let cur = base, s = Fut.shift(inp, [], null), view = null, shown = null;
  const PAD = { l: 62, r: 18, t: 22, b: 34 };
  const box = () => ({ w: stage.clientWidth, h: stage.clientHeight });
  const X = d => PAD.l + d / n * (box().w - PAD.l - PAD.r), Y = v => PAD.t + (view.hi - v) / (view.hi - view.lo) * (box().h - PAD.t - PAD.b);
  const dayAt = px => clamp(Math.round((px - PAD.l) / (box().w - PAD.l - PAD.r) * n), 0, n);

  const range = o => ({ hi: Math.max(...o.q[95], inp.cash) * 1.04 + 20, lo: Math.min(...o.q[5], 0) - 40 });
  function draw() {
    const { w, h } = box(); if (!w) return;
    svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    const line = a => a.map((v, i) => (i ? "L" : "M") + X(i).toFixed(1) + "," + Y(v).toFixed(1)).join(" ");
    const band = (hi, lo) => line(hi) + " " + lo.map((v, i) => [i, v]).reverse().map(([i, v]) => "L" + X(i).toFixed(1) + "," + Y(v).toFixed(1)).join(" ") + "Z";
    const step = [50, 100, 250, 500, 1000, 2500, 5000, 10000, 25000, 50000].find(x => (view.hi - view.lo) / x <= 6) || 100000;
    const ticks = []; for (let v = Math.ceil(view.lo / step) * step; v <= view.hi; v += step) ticks.push(v);
    const months = []; for (let d = 1; d <= n; d++) if (dayDate(inp, d).getDate() === 1) months.push(d);
    const q = cur.q;
    svg.innerHTML = `${ticks.map(v => `<line x1="${PAD.l}" x2="${w - PAD.r}" y1="${Y(v)}" y2="${Y(v)}" class="${v === 0 ? "f0" : "fg"}"/><text x="${PAD.l - 10}" y="${Y(v) + 5}" text-anchor="end" class="ft">${v < 0 ? "−" : ""}${money(Math.abs(v), { whole: true })}</text>`).join("")}
      ${months.map(d => `<text x="${X(d)}" y="${h - 10}" text-anchor="middle" class="ft">${dayDate(inp, d).toLocaleDateString("en-US", { month: "short" })} 1</text><line x1="${X(d)}" x2="${X(d)}" y1="${PAD.t}" y2="${h - PAD.b}" class="fg"/>`).join("")}
      <path d="${band(q[90], q[10])}" class="fb" opacity=".16"/><path d="${band(q[75], q[25])}" class="fb" opacity=".22"/>
      ${st.buys.length || st.job ? `<path d="${line(base.q[50])}" class="fwas"/>` : ""}
      <path d="${line(q[50])}" class="fmid"/>
      <text x="${X(0) + 8}" y="${Y(q[50][0]) - 10}" class="ftb">Today</text>
      ${inp.pay.map(p => `<circle cx="${X(p.day)}" cy="${h - PAD.b}" r="5" fill="#46DDA0"><title>${esc(p.name)} ${money(p.amount)} ${shortDay(dayDate(inp, p.day))}</title></circle>`).join("")}`;
    if (!$("#futSvg .fmid")) return;
    gems.innerHTML = st.buys.map(b => `<button class="gem" data-id="${b.id}" style="left:${X(b.day)}px;top:${clamp(Y(q[50][b.day]), 30, h - 50)}px" aria-label="${esc(b.name)}, ${esc(money(b.amount))}, ${shortDay(dayDate(inp, b.day))}. Arrow keys move it, Delete removes it."><i></i><span>${esc(b.name)} <b>${money(b.amount, { whole: true })}</b></span></button>`).join("");
    $$(".gem", gems).forEach(bindGem);
  }
  function speak() {
    const c = cur, b = base, any = st.buys.length || (st.job && st.job.amount > 0), floor = money(inp.cushion, { whole: true });
    const life = o => o.lasts == null ? `more than ${n} days` : `about ${o.lasts} day${o.lasts === 1 ? "" : "s"}`;
    const risky = b.cushion > .5 || c.cushion > .5;
    const lead = !any
      ? (b.lasts == null ? `You most likely stay above ${floor} for the next ${n} days.` : `Your cash lasts ${life(b)}.`)
      : risky ? `Your cash lasts ${life(c)}${c.lasts === b.lasts ? ", same as before" : ` instead of ${life(b)}`}.`
      : `Your odds of dipping under ${floor} go from ${pctWords(b.cushion)} to ${pctWords(c.cushion)}.`;
    const end = c.q[50][n];
    $("#futSay").innerHTML = `<p class="big">${esc(lead)}</p><dl><div><dt>Odds of dipping under ${floor}</dt><dd class="${c.cushion > .5 ? "red" : c.cushion < .1 ? "pos" : ""}">${pctWords(c.cushion)}</dd></div><div><dt>Odds of hitting $0</dt><dd class="${c.zero > .5 ? "red" : c.zero < .1 ? "pos" : ""}">${pctWords(c.zero)}</dd></div><div><dt>Most likely on ${shortDay(dayDate(inp, n))}</dt><dd class="${end < 0 ? "red" : ""}">${end < 0 ? "−" : ""}${money(Math.abs(end), { whole: true })}</dd></div></dl>`;
    $("#futList").innerHTML = st.buys.length ? `<div class="card fut-list"><h2>In this test</h2>${st.buys.map(b => { const g = goodDay(b); return `<div class="row between wrap fut-row"><div><b>${esc(b.name)}</b> ${money(b.amount)}<div class="muted tiny">${g}</div></div><div class="row"><input type="date" aria-label="Date for ${esc(b.name)}" data-d="${b.id}" value="${isoOf(dayDate(inp, b.day))}" min="${inp.start}" max="${isoOf(dayDate(inp, n))}"><button class="btn ghost small" data-w="${b.id}">Save to wishlist</button><button class="btn ghost small" data-x="${b.id}">Remove</button></div></div>`; }).join("")}</div>` : "";
    $$("[data-d]").forEach(i => i.onchange = () => { const b = st.buys.find(x => x.id == i.dataset.d), d = Math.round((new Date(i.value + "T12:00:00") - dayDate(inp, 0)) / 864e5); if (d >= 0) { b.day = clamp(d, 0, n); update(); } });
    $$("[data-x]").forEach(i => i.onclick = () => { st.buys = st.buys.filter(x => x.id != i.dataset.x); update(); });
    $$("[data-w]").forEach(i => i.onclick = async () => { const b = st.buys.find(x => x.id == i.dataset.w); try { await api("/api/wishlist/add", { name: b.name, price: b.amount }); toast("Saved to your wishlist."); } catch (e) { toast(e.message, true); } });
  }
  function goodDay(b) { // first day this purchase adds less than 5 points of risk
    const others = st.buys.filter(x => x !== b), without = Fut.odds(inp, paths, Fut.shift(inp, others, st.job)).cushion;
    if (without > .5) return "You're already likely to run low without it, so no day in this window makes it safe.";
    const risk = d => { const sh = Fut.shift(inp, [...others, { ...b, day: d }], st.job); let c = 0; for (let k = 0; k < Fut.RUNS; k++) for (let i = 0; i <= n; i++) if (paths[k * (n + 1) + i] + sh[i] < inp.cushion) { c++; break; } return c / Fut.RUNS; };
    if (risk(0) - without < .05) return "Fine to buy today: it adds less than 5 points of risk.";
    for (let d = 7; d < n; d += 7) if (risk(d) - without < .05) return `Safer from about ${shortDay(dayDate(inp, d))}, when it adds less than 5 points of risk.`;
    return "It adds real risk on every day in this window.";
  }
  let tween = 0;
  function update(quick) {
    state.futBuys = st.buys; state.futJob = st.job;
    const to = Fut.shift(inp, st.buys.concat(st.hover ? [st.hover] : []), st.job), from = s.slice(), next = Fut.odds(inp, paths, to), v0 = { ...view }, v1 = range(next);
    // keep the scale steady for small changes so what moves is the money, not the axis
    if (view && v1.hi < view.hi * 1.02 && v1.hi > view.hi * .8 && v1.lo > view.lo * 1.05 - 20 && v1.lo < view.lo * .6 + 40) Object.assign(v1, view);
    cancelAnimationFrame(tween);
    const T0 = performance.now(), D = calmMotion() || quick ? 0 : 520;
    const frame = now => {
      if (!stage.isConnected) return;
      const p = D ? clamp((now - T0) / D, 0, 1) : 1, e = 1 - Math.pow(1 - p, 3);
      for (let i = 0; i <= n; i++) s[i] = from[i] + (to[i] - from[i]) * e;
      view = { hi: v0.hi + (v1.hi - v0.hi) * e, lo: v0.lo + (v1.lo - v0.lo) * e };
      if (p < 1) { cur = { ...next, q: Object.fromEntries(Object.keys(next.q).map(k => [k, next.q[k].map((v, i) => v - to[i] + s[i])])) }; tween = requestAnimationFrame(frame); }
      else cur = next;
      draw();
      if (p === 1) speak();
    };
    frame(performance.now());
  }
  /* drag: from the tray, or a purchase already on the chart */
  function dragBuy(e, item, onDrop, el) {
    e.preventDefault();
    const x0 = e.clientX, y0 = e.clientY; let moved = false, ghost = null, over = false;
    const inside = ev => { const r = stage.getBoundingClientRect(); return ev.clientX > r.left && ev.clientX < r.right && ev.clientY > r.top - 30 && ev.clientY < r.bottom + 30; };
    const move = ev => {
      if (!moved && Math.hypot(ev.clientX - x0, ev.clientY - y0) < 6) return;
      if (!moved) { moved = true; document.body.classList.add("dragging"); ghost = document.createElement("div"); ghost.className = "gem ghost"; ghost.innerHTML = `<i></i><span>${esc(item.name)} <b>${money(item.amount, { whole: true })}</b></span>`; document.body.append(ghost); if (el) el.style.opacity = 0; }
      ghost.style.left = ev.clientX + "px"; ghost.style.top = ev.clientY + "px";
      over = inside(ev);
      const d = over ? dayAt(ev.clientX - stage.getBoundingClientRect().left) : null;
      $("#futTip").hidden = !over; stage.classList.toggle("over", over);
      if (over) { $("#futTip").style.left = X(d) + "px"; $("#futTip").textContent = shortDay(dayDate(inp, d)); }
      const was = st.hover && st.hover.day; st.hover = over ? { ...item, day: d } : null;
      if ((st.hover && st.hover.day) !== was) update(true);
    };
    const up = ev => {
      removeEventListener("pointermove", move); removeEventListener("pointerup", up); removeEventListener("pointercancel", up);
      document.body.classList.remove("dragging"); stage.classList.remove("over"); $("#futTip").hidden = true; if (ghost) ghost.remove();
      const day = st.hover ? st.hover.day : null; st.hover = null;
      onDrop(moved ? day : "press"); 
    };
    addEventListener("pointermove", move); addEventListener("pointerup", up); addEventListener("pointercancel", up);
  }
  function bindGem(g) {
    const b = st.buys.find(x => x.id == g.dataset.id);
    g.onpointerdown = e => { st.buys = st.buys.filter(x => x !== b); dragBuy(e, b, d => { if (d === "press") st.buys.push(b); else if (d != null) st.buys.push({ ...b, day: d }); update(); }, g); };
    g.onkeydown = e => {
      const k = { ArrowRight: 1, ArrowLeft: -1, PageDown: 7, PageUp: -7 }[e.key];
      if (k) { e.preventDefault(); b.day = clamp(b.day + k, 0, n); update(true); const f = $(`.gem[data-id="${b.id}"]`); if (f) f.focus(); }
      else if (e.key === "Delete" || e.key === "Backspace") { st.buys = st.buys.filter(x => x !== b); update(); }
    };
  }
  const trayItems = inp.wishes.map(w => ({ name: w.name, amount: w.price }));
  if (!trayItems.length) trayItems.push({ name: "Shoes", amount: 80 }, { name: "Concert", amount: 150 }, { name: "Monitor", amount: 300 });
  function tray() {
    $("#tray").innerHTML = trayItems.map((w, i) => `<button class="chip drag" data-i="${i}">${esc(w.name)} <b>${money(w.amount, { whole: true })}</b></button>`).join("");
    $$("#tray .chip").forEach(c => {
      const it = trayItems[c.dataset.i], drop = d => { const day = d === "press" ? 0 : d; if (day != null) { st.buys.push({ id: Date.now() + Math.random(), name: it.name, amount: it.amount, day }); } update(); };
      c.onpointerdown = e => dragBuy(e, it, drop);
      c.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); drop("press"); } };
    });
  }
  $("#futAdd").onsubmit = e => { e.preventDefault(); const a = parseFloat($("#fAmt").value); if (!(a > 0)) { toast("Type a price first.", true); return; } trayItems.unshift({ name: $("#fName").value.trim() || "Purchase", amount: a }); st.buys.push({ id: Date.now(), name: trayItems[0].name, amount: a, day: 0 }); $("#fName").value = $("#fAmt").value = ""; tray(); update(); };
  const job = () => { const a = parseFloat($("#jAmt").value) || 0, d = Math.round((new Date($("#jFirst").value + "T12:00:00") - dayDate(inp, 0)) / 864e5); st.job = a > 0 && d >= 0 ? { amount: a, every: +$("#jEvery").value, first: d } : null; update(); };
  ["jAmt", "jEvery", "jFirst"].forEach(id => { $("#" + id).oninput = job; });
  view = range(base); s = Fut.shift(inp, [], null); draw(); tray();
  if (st.buys.length || st.job) setTimeout(update, 700); 
  speak();
  new ResizeObserver(() => { if (stage.isConnected) draw(); }).observe(stage);
};

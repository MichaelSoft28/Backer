/* Money flow, time machine, look settings and the Claude connector card. */
"use strict";

/* ---------- money flow map ---------- */
pages.flow = async () => {
  const month = state.flowMonth || "";
  const f = await api("/api/flow" + (month ? "?month=" + month : ""));
  const L = f.sources, R = f.uses;
  const total = Math.max(f.income + L.filter(x => x.cushion).reduce((t, x) => t + x.amount, 0), f.spent + R.filter(x => x.saved).reduce((t, x) => t + x.amount, 0), 1);
  const W = 1000, gap = 12, nodeW = 14, x1 = 210, x2 = W - 230, usable = 440, slot = 40;
  const place = arr => { let y = 10; return arr.map(n => { const h = Math.max(3, n.amount / total * usable); const o = { ...n, y, h }; y += Math.max(h, slot) + gap; return o; }); };
  const ls = place(L), rs = place(R);
  const H = Math.max(...[...ls, ...rs].map(n => n.y + Math.max(n.h, slot))) + 10;
  // each source splits across every use in proportion, so the ribbons fan out the way the money really went
  const lOff = ls.map(n => n.y), rOff = rs.map(n => n.y);
  let links = "";
  const sumL = L.reduce((t, x) => t + x.amount, 0) || 1, sumR = R.reduce((t, x) => t + x.amount, 0) || 1;
  ls.forEach((s, i) => {
    rs.forEach((u, j) => {
      const hL = s.h * (u.amount / sumR), hR = u.h * (s.amount / sumL);
      if (hL < .4) return;
      const ya = lOff[i] + hL / 2, yb = rOff[j] + hR / 2, mx = (x1 + nodeW + x2) / 2;
      const d = `M${x1 + nodeW},${ya.toFixed(1)} C${mx},${ya.toFixed(1)} ${mx},${yb.toFixed(1)} ${x2},${yb.toFixed(1)}`;
      const w = Math.max(1, (hL + hR) / 2);
      links += `<path class="flow-link" d="${d}" stroke="${u.color}" stroke-width="${w.toFixed(1)}"><title>${esc(s.name)} to ${esc(u.name)}</title></path>`;
      if (w > 3 && !calmMotion()) links += `<path class="flow-run" d="${d}" stroke="${u.color}" stroke-width="${Math.min(3, w / 3).toFixed(1)}" style="animation-delay:${-(i * 0.4 + j * 0.23).toFixed(2)}s"/>`;
      lOff[i] += hL; rOff[j] += hR;
    });
  });
  const node = (n, x, left) => `<rect class="flow-node" x="${x}" y="${n.y}" width="${nodeW}" height="${n.h}" rx="4" fill="${n.color}"/>
    <text class="flow-label" x="${left ? x - 12 : x + nodeW + 12}" y="${n.y + Math.max(n.h, 26) / 2 - 2}" text-anchor="${left ? "end" : "start"}">${esc(n.name)}</text>
    <text class="flow-amt" x="${left ? x - 12 : x + nodeW + 12}" y="${n.y + Math.max(n.h, 26) / 2 + 16}" text-anchor="${left ? "end" : "start"}">${money(n.amount, { whole: true })}</text>`;
  const opts = f.months.map(m => `<option value="${m}" ${m === f.month ? "selected" : ""}>${new Date(m + "-15").toLocaleDateString("en-US", { month: "long", year: "numeric" })}</option>`).join("");
  const short = f.spent > f.income;
  main.innerHTML = `<div class="head"><div><h1>Money flow</h1><div class="muted">Where your money came from and where it went in ${esc(f.label)}.</div></div>
    <label class="field" style="min-width:200px">Month<select id="flowM">${opts}</select></label></div>
    <div class="grid g3" style="margin-bottom:16px">
      <div class="card"><div class="stat-label">Came in</div><div class="stat pos">${money(f.income)}</div></div>
      <div class="card"><div class="stat-label">Went out</div><div class="stat">${money(f.spent)}</div></div>
      <div class="card"><div class="stat-label">${short ? "Taken from what you had" : "Left over"}</div><div class="stat ${short ? "red" : "pos"}">${money(Math.abs(f.income - f.spent))}</div></div>
    </div>
    <div class="card" style="padding:24px">${L.length && R.length ? `<svg class="flow-svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Money flow for ${esc(f.label)}">${links}${ls.map(n => node(n, x1, true)).join("")}${rs.map(n => node(n, x2, false)).join("")}</svg>`
      : `<div class="empty"><b>No money moved this month yet.</b><div class="muted">Sync or import transactions and the map fills in.</div></div>`}
      <div class="muted tiny" style="margin-top:10px">Hover a ribbon to see what it connects. ${short ? `"From what you had" is money that came out of your balance because spending was more than income.` : ""}</div></div>`;
  $("#flowM").onchange = e => { state.flowMonth = e.target.value; route(); };
};

/* ---------- time machine ---------- */
pages.timemachine = async () => {
  const [t, d] = await Promise.all([api("/api/timemachine"), api("/api/dashboard")]);
  const n = t.dates.length;
  if (!n) { main.innerHTML = `<div class="head"><h1>Time machine</h1></div><div class="card empty">Not enough history yet.</div>`; return; }
  const byId = Object.fromEntries(d.accounts.map(a => [a.id, a]));
  const widx = walletIdx(d.accounts);
  const accts = t.accounts.map(a => ({ ...(byId[a.id] || {}), ...a, i: widx[a.id] || 0 }));
  const W = 1000, H = 200, max = Math.max(...t.net, ...t.cash, 1), min = Math.min(0, ...t.net, ...t.cash);
  const X = i => i / (n - 1) * W, Y = v => H - 10 - (v - min) / (max - min || 1) * (H - 24);
  const line = arr => arr.map((v, i) => (i ? "L" : "M") + X(i).toFixed(1) + "," + Y(v).toFixed(1)).join(" ");
  const evMax = Math.max(...t.events.map(e => Math.abs(e.amount)), 1);
  main.innerHTML = `<div class="head"><div><h1>Time machine</h1><div class="muted">Drag back through the last year and watch your cards change.</div></div></div>
    <div class="card" style="margin-bottom:16px">
      <div class="row between wrap"><div><div class="tm-date" id="tmDate"></div><div class="muted" id="tmEvent">&nbsp;</div></div>
        <div class="row" style="gap:28px"><div><div class="stat-label">Cash</div><div class="stat tm-total" id="tmCash"></div></div><div><div class="stat-label">Net worth</div><div class="stat tm-total" id="tmNet"></div></div></div></div>
      <svg viewBox="0 0 ${W} ${H}" class="chart5" style="margin-top:14px" aria-hidden="true">
        <path d="${line(t.net)}" fill="none" stroke="#8AB4FF" stroke-width="2.5"/><path d="${line(t.cash)}" fill="none" stroke="#FFB547" stroke-width="2.5"/>
        ${t.events.map(e => { const i = t.dates.indexOf(e.date); return i < 0 ? "" : `<circle cx="${X(i)}" cy="${H - 4}" r="${2 + Math.abs(e.amount) / evMax * 4}" fill="${e.amount > 0 ? "#46DDA0" : "#FF6B7D"}" opacity=".8"><title>${esc(e.name)} ${money(e.amount, { sign: true })}</title></circle>`; }).join("")}
        <line id="tmHead" x1="0" x2="0" y1="0" y2="${H}" stroke="#EEF2F8" stroke-width="1.5"/></svg>
      <div class="row tiny muted" style="gap:16px;margin:6px 0 10px"><span><b style="color:#FFB547">━</b> Cash</span><span><b style="color:#8AB4FF">━</b> Net worth</span><span><b class="pos">●</b> big money in</span><span><b class="red">●</b> big spend</span></div>
      <div class="row" style="gap:12px;flex-wrap:nowrap"><button class="btn small" id="tmPlay" aria-label="Play the year">Play</button>
        <input type="range" class="tm-scrub" id="tmScrub" min="0" max="${n - 1}" value="${n - 1}" aria-label="Pick a day"></div>
    </div>
    <div class="tm-deck" id="tmDeck">${accts.map(a => `<div class="card5" data-card="${esc(a.id)}" style="max-width:none"><span class="wc-in"><span class="face front f-${cardLook(a, a.i).finish}${cardLook(a, a.i).dark ? " dark-t" : ""}" style="${cardLook(a, a.i).style}">
      <span class="f5-top"><span class="f5-org">${esc(a.org || "")}</span></span>
      <span class="f5-bal tm-bal" data-id="${esc(a.id)}" style="font-size:34px"></span>
      <span class="f5-bot"><span class="f5-name">${esc(a.name)}</span><span class="f5-sub">${esc(KIND_LABEL[a.kind] || a.kind)}</span></span></span></span></div>`).join("")}</div>`;
  let lastShown = {};
  const show = i => {
    const date = t.dates[i];
    $("#tmDate").textContent = fmtDate(date, { weekday: "short", month: "long", day: "numeric", year: "numeric" });
    $("#tmCash").textContent = money(t.cash[i]); $("#tmNet").textContent = money(t.net[i]);
    const ev = t.events.filter(e => e.date === date);
    $("#tmEvent").textContent = ev.length ? ev.map(e => `${e.name.slice(0, 40)} ${money(e.amount, { sign: true })}`).join(" · ") : " ";
    $("#tmHead").setAttribute("x1", X(i)); $("#tmHead").setAttribute("x2", X(i));
    $$(".tm-bal").forEach(el => {
      const a = accts.find(x => x.id === el.dataset.id), v = t.series[a.id][i];
      const txt = money(a.kind === "credit" ? -v : v) + (a.kind === "credit" ? " owed" : "");
      if (lastShown[a.id] !== txt) { el.textContent = txt; lastShown[a.id] = txt; }
    });
    centsPass($("#tmDeck")); $$(".tm-total").forEach(x => { x.dataset.c = ""; }); centsPass(main);
  };
  const scrub = $("#tmScrub");
  scrub.oninput = () => { show(+scrub.value); };
  let timer = null;
  $("#tmPlay").onclick = () => {
    if (timer) { clearInterval(timer); timer = null; $("#tmPlay").textContent = "Play"; return; }
    if (+scrub.value >= n - 1) scrub.value = 0;
    $("#tmPlay").textContent = "Pause";
    timer = setInterval(() => {
      if (!document.body.contains(scrub)) { clearInterval(timer); return; }
      scrub.value = Math.min(n - 1, +scrub.value + 3); show(+scrub.value);
      if (+scrub.value >= n - 1) { clearInterval(timer); timer = null; $("#tmPlay").textContent = "Play"; }
    }, 40);
  };
  $$("#tmDeck .card5").forEach(attachTilt);
  show(n - 1);
};

/* ---------- Settings: look, motion, sounds, glance, Claude connector ---------- */
const _set8 = pages.settings;
pages.settings = async () => {
  await _set8();
  let mcp = null;
  try { mcp = await api("/api/mcp/info"); } catch (e) { mcp = null; }
  const seg = (id, val, opts) => `<div class="seg" id="${id}">${opts.map(([v, l]) => `<button data-v="${v}" class="${val === v ? "on" : ""}">${l}</button>`).join("")}</div>`;
  const look = `<div class="card" id="look5"><h2>Look & feel</h2>
    <div class="form">
      <div><div class="stat-label" style="margin-bottom:6px">Text size</div>${seg("lkText", store("backer-text") || "normal", [["normal", "Normal"], ["large", "Large"]])}</div>
      <div><div class="stat-label" style="margin-bottom:6px">Motion</div>${seg("lkMotion", store("backer-motion") || "full", [["full", "Full"], ["calm", "Calm"]])}<div class="muted tiny" style="margin-top:4px">Calm keeps things still. Backer also follows your Windows "Animation effects" setting.</div></div>
    </div></div>`;
  const claude = `<div class="card" id="mcp5"><h2>Let Claude read Backer</h2>
    <div class="muted">Ask Claude in the Claude desktop app about your money ("what did I spend on food last month?"). Backer stays on your PC; Claude asks it for numbers while you chat.</div>
    <div class="callout" style="margin-top:12px"><b>Good to know:</b> the numbers Claude looks up go into that Claude chat. For questions that never leave your PC, use Ask Backer with your local AI.</div>
    ${mcp && mcp.ready ? `<ol class="steps tiny" style="margin-top:12px"><li>Download the connector file below.</li><li>In the Claude desktop app open Settings → Extensions → Advanced settings → Install Extension, and pick <span class="mono">Backer.mcpb</span>.</li>
      <li>Start a new chat and ask about your money. Claude can only read, except for small changes (like a category or a wishlist item) that it asks you to approve each time. It can never move money.</li></ol>
      <div class="row" style="margin-top:10px"><a class="btn" href="/api/mcp/download" download="Backer.mcpb">Download Backer.mcpb</a>${mcp.tools ? `<span class="muted tiny">${mcp.tools} tools</span>` : ""}</div>`
      : `<div class="muted tiny" style="margin-top:10px">The connector isn't in this copy of Backer.</div>`}</div>`;
  const grid = $("main .grid");
  if (grid) { grid.insertAdjacentHTML("afterbegin", look); grid.insertAdjacentHTML("beforeend", claude); }
  const bindSeg = (id, fn) => $$(`#${id} button`).forEach(b => b.onclick = () => { $$(`#${id} button`).forEach(x => x.classList.toggle("on", x === b)); fn(b.dataset.v); });
  bindSeg("lkText", v => { store("backer-text", v); applyLook(); });
  bindSeg("lkMotion", v => { store("backer-motion", v); applyLook(); });
};

/* Card designs, the wallet, and the Roth IRA page. */
"use strict";

/* ---------- card finishes ---------- */
const FINISHES = [
  ["midnight", "Midnight metal"], ["graphite", "Graphite"], ["sodium", "Streetlight"], ["teal", "Teal"], ["emerald", "Emerald"],
  ["obsidian", "Obsidian"], ["holo", "Holographic"], ["carbon", "Carbon fiber"], ["chrome", "Chrome"], ["rosegold", "Rose gold"],
  ["aurora", "Aurora"], ["sunset", "LA sunset"], ["ocean", "Deep ocean"], ["blackgold", "Black & gold"], ["marble", "Marble"],
  ["synth", "Night grid"],
];
const DARK_TEXT = new Set(["sodium", "chrome", "rosegold", "marble"]);
const PATTERNS = [["", "None"], ["brushed", "Brushed"], ["carbon", "Weave"], ["waves", "Waves"], ["grid", "Grid"], ["topo", "Topo"], ["dots", "Dots"]];
const KIND_LABEL = { cash: "Spending", savings: "Savings", credit: "Credit", investment: "Investments", retirement: "Retirement" };

function parseCard(a) { try { return a && a.card ? (typeof a.card === "string" ? JSON.parse(a.card) : a.card) : {}; } catch (e) { return {}; } }
function cardLook(a, i, st) {
  st = st || parseCard(a);
  const def = a.kind === "credit" ? "obsidian" : a.kind === "investment" ? "holo" : a.kind === "retirement" ? "aurora"
    : a.kind === "savings" ? "emerald" : ["midnight", "graphite", "sodium", "teal"][i % 4];
  let finish = st.finish || def, style = "";
  if (finish === "custom") style = `background:linear-gradient(${+st.angle || 135}deg, ${st.c1 || "#24457A"}, ${st.c2 || "#0B1833"});`;
  else if (finish === "image" && st.image) {
    const d = (st.dim == null ? 30 : +st.dim) / 100;
    style = `background-image:linear-gradient(rgba(4,7,15,${d}),rgba(4,7,15,${d})),url('${String(st.image).replace(/'/g, "%27")}');background-size:cover;background-position:center;`;
  } else if (finish === "image") finish = def;
  const dark = st.text ? st.text === "dark" : (finish === "custom" ? lightColor(st.c1 || "#24457A") : DARK_TEXT.has(finish));
  const chip = st.chip != null ? !!st.chip : !["credit", "investment", "retirement"].includes(a.kind);
  return { finish, style, dark, pattern: st.pattern || (finish === "carbon" ? "carbon" : ""), chip, label: st.label || "" };
}
function lightColor(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
  if (!m) return false;
  const n = parseInt(m[1], 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
  return (r * 299 + g * 587 + b * 114) / 1000 > 165;
}
function kindSub(a) {
  if (a.kind === "savings") return "Savings · not in spendable cash";
  if (a.kind === "retirement") return /roth/i.test(a.name) ? "Roth IRA" : "Retirement";
  return a.balance_date ? "as of " + fmtDate(a.balance_date) : (KIND_LABEL[a.kind] || a.kind);
}
function cardFace (a, i, extra = {}, st) {
  const L = cardLook(a, i, st);
  const owed = a.kind === "credit";
  const bal = owed ? -a.balance : a.balance;
  return `<button class="wcard f-${L.finish}${L.dark ? " dark-t" : ""}" ${L.pattern ? `data-pat="${L.pattern}"` : ""} style="${L.style}" data-card="${esc(a.id)}" aria-label="${esc(a.name)} ${money(a.balance)}">
    <span class="wc-top"><span class="wc-org">${esc(L.label || a.org || a.name)}</span><span class="wc-bal ${!owed && a.balance < 0 ? "neg" : ""}">${money(bal)}${owed ? `<small>owed</small>` : ""}</span></span>
    <span class="wc-mid">${L.chip ? `<svg class="wc-chip" viewBox="0 0 24 24">${ICONS.chip}</svg>` : ""}
      <svg class="wc-wave" viewBox="0 0 24 24"><path d="M8 7a7 7 0 0 1 0 10M12 5a10 10 0 0 1 0 14M16 3a13 13 0 0 1 0 18"/></svg></span>
    <span class="wc-bot"><span class="wc-name">${esc(a.name)}</span><span class="wc-sub">${esc(extra.sub || kindSub(a))}</span></span>
  </button>`;
};
function attachTilt(c) {
  if (reduceMotion || !c) return;
  c.addEventListener("pointermove", e => {
    const r = c.getBoundingClientRect();
    const px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
    c.style.setProperty("--ry", ((px - 0.5) * 16).toFixed(2) + "deg");
    c.style.setProperty("--rx", ((0.5 - py) * 12).toFixed(2) + "deg");
    c.style.setProperty("--gx", (px * 100).toFixed(1) + "%");
    c.style.setProperty("--gy", (py * 100).toFixed(1) + "%");
    c.style.setProperty("--hx", (px * 240).toFixed(0) + "deg");
  });
  c.addEventListener("pointerleave", () => { c.style.setProperty("--rx", "0deg"); c.style.setProperty("--ry", "0deg"); });
}

/* ---------- card designer ---------- */
const _openModal41 = openModal;
openModal = function (html) { $("#modalCard").classList.remove("wide"); return _openModal41(html); };
function shrinkImage(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const W = 1012, H = 638, cv = document.createElement("canvas");
      cv.width = W; cv.height = H;
      const s = Math.max(W / img.width, H / img.height), w = img.width * s, h = img.height * s;
      cv.getContext("2d").drawImage(img, (W - w) / 2, (H - h) / 2, w, h);
      resolve(cv.toDataURL("image/jpeg", 0.86));
      URL.revokeObjectURL(img.src);
    };
    img.onerror = () => reject(new Error("Couldn't open that picture."));
    img.src = URL.createObjectURL(file);
  });
}
window.cardDesigner = function (a, i = 0) {
  const st = { ...parseCard(a) };
  let newImage = null;
  openModal(`<h2>Customize your ${esc(a.name)} card</h2>
    <div class="cd-wrap">
      <div class="cd-stage"><div class="cd-prev" id="cdPrev"></div><div class="muted tiny" style="text-align:center;margin-top:10px">Move your mouse over the card</div></div>
      <div class="cd-opts">
        <div class="cd-h">Finish</div>
        <div class="cd-sw">${FINISHES.map(([id, l]) => `<button class="sw f-${id}" data-f="${id}" title="${l}" aria-label="${l}"></button>`).join("")}
          <button class="sw sw-custom" data-f="custom" title="Your colors" aria-label="Your colors"></button></div>
        <div class="cd-row" id="cdCustom"><label>Colors <input type="color" id="cdC1" value="${esc(st.c1 || "#24457A")}"><input type="color" id="cdC2" value="${esc(st.c2 || "#0B1833")}"></label>
          <label class="grow">Angle <input type="range" id="cdAng" min="0" max="360" value="${+st.angle || 135}"></label></div>
        <div class="cd-h">Your own picture</div>
        <div class="cd-row"><button class="btn ghost small" id="cdUp">Upload a picture</button><input type="file" id="cdFile" accept="image/png,image/jpeg,image/webp" hidden>
          <button class="btn ghost small" id="cdNoImg" ${st.image ? "" : "hidden"}>Remove picture</button>
          <label class="grow" id="cdDimW" ${st.image ? "" : "hidden"}>Darken <input type="range" id="cdDim" min="0" max="75" value="${st.dim == null ? 30 : st.dim}"></label></div>
        <div class="muted tiny">A photo of your real card, a car, a skyline, anything. It's saved only in your Backer folder.</div>
        <div class="cd-h">Texture</div>
        <div class="seg" id="cdPat">${PATTERNS.map(([v, l]) => `<button data-p="${v}">${l}</button>`).join("")}</div>
        <div class="cd-h">Text</div>
        <div class="cd-row"><span class="seg" id="cdTxt"><button data-t="">Auto</button><button data-t="light">Light</button><button data-t="dark">Dark</button></span>
          <label class="check"><input type="checkbox" id="cdChip"> Chip</label></div>
        <label class="field" style="margin-top:8px">Top-left label<input id="cdLabel" value="${esc(st.label || "")}" placeholder="${esc(a.org || a.name)}"></label>
      </div>
    </div>
    <div class="actions"><button class="btn ghost" id="cdReset" style="margin-right:auto">Back to default</button><button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="cdSave">Save card</button></div>`);
  $("#modalCard").classList.add("wide");
  const paint = () => {
    const view = { ...st };
    if (newImage) view.image = newImage;
    $("#cdPrev").innerHTML = cardFace(a, i, {}, view);
    const c = $("#cdPrev .wcard"); attachTilt(c);
    const L = cardLook(a, i, view);
    $$(".cd-sw .sw").forEach(b => b.classList.toggle("on", b.dataset.f === L.finish));
    $$("#cdPat button").forEach(b => b.classList.toggle("on", b.dataset.p === (st.pattern || "")));
    $$("#cdTxt button").forEach(b => b.classList.toggle("on", b.dataset.t === (st.text || "")));
    $("#cdChip").checked = L.chip;
    $("#cdCustom").classList.toggle("dim", L.finish !== "custom");
    const hasImg = !!(newImage || st.image);
    $("#cdNoImg").hidden = !hasImg; $("#cdDimW").hidden = !hasImg;
  };
  $$(".cd-sw .sw").forEach(b => b.onclick = () => {
    if (b.dataset.f === "image" || (b.dataset.f !== "custom" && false)) return;
    st.finish = b.dataset.f; paint();
  });
  ["#cdC1", "#cdC2", "#cdAng"].forEach(id => $(id).oninput = () => { st.finish = "custom"; st.c1 = $("#cdC1").value; st.c2 = $("#cdC2").value; st.angle = +$("#cdAng").value; paint(); });
  $("#cdUp").onclick = () => $("#cdFile").click();
  $("#cdFile").onchange = async () => {
    const f = $("#cdFile").files[0]; if (!f) return;
    try { newImage = await shrinkImage(f); st.finish = "image"; if (st.dim == null) st.dim = 30; paint(); } catch (e) { toast(e.message, true); }
  };
  $("#cdNoImg").onclick = () => { newImage = null; st.image = ""; st.clear = true; if (st.finish === "image") st.finish = ""; paint(); };
  $("#cdDim").oninput = () => { st.dim = +$("#cdDim").value; paint(); };
  $$("#cdPat button").forEach(b => b.onclick = () => { st.pattern = b.dataset.p; paint(); });
  $$("#cdTxt button").forEach(b => b.onclick = () => { st.text = b.dataset.t; paint(); });
  $("#cdChip").onchange = () => { st.chip = $("#cdChip").checked; paint(); };
  $("#cdLabel").oninput = () => { st.label = $("#cdLabel").value; paint(); };
  $("#cdReset").onclick = async () => { await api("/api/accounts/card", { id: a.id, reset: true, clear_image: true }); closeModal(); toast("Back to the default card."); route(); };
  $("#cdSave").onclick = async () => {
    try {
      const style = { finish: st.finish || "", c1: st.c1, c2: st.c2, angle: st.angle, text: st.text || "", pattern: st.pattern || "", dim: st.dim, chip: st.chip, label: st.label || "" };
      await api("/api/accounts/card", { id: a.id, style, image: newImage || undefined, clear_image: st.clear && !newImage });
      closeModal(); toast("Card saved."); route();
    } catch (e) { toast(e.message, true); }
  };
  paint();
};

/* ---------- Home: customize from the drawer ---------- */

/* ---------- Accounts: your wallet rack ---------- */
const _acct41 = pages.accounts;
pages.accounts = async () => {
  await _acct41();
  const box = $$("main .card")[0];
  const order = ["cash", "savings", "credit", "investment", "retirement"];
  const groups = order.map(k => [k, state.accounts.filter(a => (a.kind || "cash") === k)]).filter(([, l]) => l.length);
  let n = 0;
  box.innerHTML = `<div class="row between"><h2>Your wallet</h2><span class="muted tiny">Click a card to customize it</span></div>
    ${groups.length ? groups.map(([k, list]) => {
      const tot = list.filter(a => !a.hidden).reduce((t, a) => t + a.balance, 0);
      return `<div class="rack-h"><span>${KIND_LABEL[k]}</span><span class="${tot < 0 ? "red" : ""}">${money(tot)}</span></div>
        ${k === "savings" ? `<div class="muted tiny" style="margin:-4px 0 8px">Savings counts toward net worth, not toward cash you can spend or Safe to spend.</div>` : ""}
        <div class="rack">${list.map(a => `<div class="rack-item ${a.hidden ? "hid" : ""}">${cardFace(a, n++)}
          <div class="rack-meta"><span class="muted tiny">${a.source === "simplefin" ? "synced" : a.source === "manual" ? "manual" : "imported"}${a.tx_count ? ` · ${a.tx_count} transactions` : ""}</span>
          <span><button class="linkish tiny" data-cust="${esc(a.id)}">Customize</button><button class="linkish tiny" data-ed="${esc(a.id)}">Edit</button></span></div></div>`).join("")}</div>`;
    }).join("") : `<div class="empty"><b>No accounts yet</b>Connect SimpleFIN in Settings, or add accounts here and import statements.</div>`}`;
  const all = $$(".wcard", box);
  all.forEach(c => attachTilt(c));
  const find = id => state.accounts.find(a => a.id === id);
  all.forEach((c, i) => c.onclick = () => cardDesigner(find(c.dataset.card), i));
  $$("[data-cust]", box).forEach((b) => b.onclick = () => cardDesigner(find(b.dataset.cust), all.findIndex(c => c.dataset.card === b.dataset.cust)));
  $$("[data-ed]", box).forEach(b => b.onclick = () => acctModal(find(b.dataset.ed)));
  box.parentElement.classList.add("acct-grid");
};

/* ---------- Investments tabs + Fidelity import ---------- */
const _inv41 = pages.invest;
pages.invest = async () => {
  await _inv41();
  const head = $("main .head");
  if (head && !$("#fidBtn")) {
    head.insertAdjacentHTML("beforeend", `<button class="btn ghost" id="fidBtn">Import from Fidelity</button>`);
    $("#fidBtn").onclick = fidelityModal;
  }
};
window.fidelityModal = function () {
  openModal(`<h2>Import from Fidelity</h2>
    <ol class="steps tiny"><li>On Fidelity.com, open <b>Positions</b> (all accounts or just your Roth IRA).</li><li>Click the <b>download</b> icon (top right of the table). You get a CSV file.</li><li>Drop it here. Run it again any time to refresh: it replaces the old snapshot.</li></ol>
    <div class="drop" id="fdDrop" style="margin-top:10px"><b style="color:var(--text)">Drop the Fidelity positions CSV here</b><br><span class="tiny">or click to pick it</span></div>
    <input type="file" id="fdFile" accept=".csv,text/csv" hidden><div id="fdOut" style="margin-top:12px"></div>
    <div class="actions"><button class="btn ghost" data-modal-close>Close</button><button class="btn" id="fdGo" disabled>Import</button></div>`);
  let text = "", prev = null;
  const read = async f => {
    text = await f.text();
    try {
      prev = await api("/api/invest/fidelity", { text });
      const targets = state.accounts.filter(a => a.kind === "investment" || a.kind === "retirement");
      $("#fdOut").innerHTML = prev.preview.map((g, i) => `<div class="list-item"><div><b>${esc(g.account)}</b><div class="muted tiny">${g.positions} positions · ${money(g.value)}${g.kind === "retirement" ? " · retirement" : ""}</div></div>
        <select data-map="${esc(g.account + "|" + g.number)}"><option value="new">New account</option>${targets.map(a => `<option value="${esc(a.id)}" ${a.name.toLowerCase().includes(g.account.toLowerCase()) || (g.kind === "retirement" && a.kind === "retirement") ? "selected" : ""}>Into ${esc(a.name)}</option>`).join("")}<option value="skip">Skip</option></select></div>`).join("");
      $("#fdGo").disabled = false;
    } catch (e) { $("#fdOut").innerHTML = `<div class="callout bad">${esc(e.message)}</div>`; }
  };
  const drop = $("#fdDrop");
  drop.onclick = () => $("#fdFile").click();
  drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); if (e.dataTransfer.files[0]) read(e.dataTransfer.files[0]); };
  $("#fdFile").onchange = () => $("#fdFile").files[0] && read($("#fdFile").files[0]);
  $("#fdGo").onclick = async () => {
    const mapping = {}; $$("[data-map]").forEach(s => mapping[s.dataset.map] = s.value);
    try { const r = await api("/api/invest/fidelity", { text, commit: true, mapping }); closeModal(); toast(`Imported ${r.imported.length} account${r.imported.length === 1 ? "" : "s"} from Fidelity.`); route(); }
    catch (e) { toast(e.message, true); }
  };
};

/* ---------- Roth IRA ---------- */
function contribModal(c = {}, accts = []) {
  const y = new Date().getFullYear();
  openModal(`<h2>${c.id ? "Edit contribution" : "Add a contribution"}</h2><div class="form">
    <div class="two"><label class="field">Amount<input id="kA" type="number" step="0.01" value="${c.amount || ""}"></label><label class="field">Date<input id="kD" type="date" value="${esc(c.date || todayISO())}"></label></div>
    <div class="two"><label class="field">Counts for tax year<select id="kY">${[y, y - 1].map(v => `<option ${+(c.tax_year || y) === v ? "selected" : ""}>${v}</option>`).join("")}</select></label>
    <label class="field">Account<select id="kAc"><option value="">Roth IRA</option>${accts.map(a => `<option value="${esc(a.id)}" ${c.account_id === a.id ? "selected" : ""}>${esc(a.name)}</option>`).join("")}</select></label></div>
    <label class="field">Note<input id="kN" value="${esc(c.note || "")}"></label>
    <div class="muted tiny">Money you put in between January 1 and April 15 can count for last year, if you told Fidelity it's a prior-year contribution.</div></div>
    <div class="actions"><button class="btn ghost" data-modal-close>Cancel</button><button class="btn" id="kSave">Save</button></div>`);
  $("#kSave").onclick = async () => { try { await api("/api/retire/add", { id: c.id, tx_id: c.tx_id, amount: $("#kA").value, date: $("#kD").value, tax_year: $("#kY").value, account_id: $("#kAc").value, note: $("#kN").value }); closeModal(); route(); } catch (e) { toast(e.message, true); } };
}
pages.roth = async () => {
  const r = await api("/api/retire");
  const ty = r.this_year, ly = r.last_year;
  const pctUsed = Math.min(100, ty.contributed / ty.limit * 100);
  const earnPct = Math.min(100, ty.earned / ty.limit * 100);
  const has = r.accounts.length > 0;
  main.innerHTML = `
  <div class="head"><div><h1>Roth IRA</h1><div class="muted">Money you put in grows tax-free, and you never pay tax on it again when you take it out in retirement. Backer tracks how much room you have this year and what it could grow into.</div></div>
    <div class="row"><button class="btn ghost" id="rFid">Import from Fidelity</button><button class="btn" id="rAdd">+ Add contribution</button></div></div>
  ${!has ? `<div class="card setup" style="margin-bottom:14px"><h2>Bring in your Fidelity Roth IRA</h2>
    <div class="grid g3" style="margin-top:6px">
      <div><b>1. Fidelity positions file (works every time)</b><div class="muted tiny">Fidelity.com → Positions → download icon → drop the CSV here with <i>Import from Fidelity</i>. Re-import whenever you want fresh numbers; prices update live in between.</div></div>
      <div><b>2. Automatic, through SimpleFIN</b><div class="muted tiny">Add Fidelity in your SimpleFIN Bridge account. Backer picks the Roth up on the next sync and files it under Retirement. Fidelity connections there can be spotty, so keep option 1 as the backup.</div></div>
      <div><b>3. Just the contributions</b><div class="muted tiny">Not ready to import? Add each deposit with <i>+ Add contribution</i>. Transfers from your bank to Fidelity show up below to confirm with one click.</div></div>
    </div></div>` : ""}
  <div class="grid g3">
    <div class="card roth-hero"><div class="stat-label">Room left for ${ty.year}</div><div class="big">${money(ty.room, { whole: true })}</div>
      <div class="roth-bar"><span class="in" style="width:${pctUsed}%"></span><span class="earn" style="left:${earnPct}%"></span></div>
      <div class="row between tiny muted"><span>${money(ty.contributed, { whole: true })} in</span><span>limit ${money(ty.limit, { whole: true })}</span></div>
      <div class="muted tiny" style="margin-top:8px">Deadline: April 15, ${ty.year + 1}. ${ty.earned < ty.limit ? `You can only put in as much as you earned from work this year. Backer sees <b style="color:var(--text)">${money(ty.earned, { whole: true })}</b> in paychecks so far (after taxes, so your real cap is a bit higher).` : `You've earned more than the limit from work, so the full ${money(ty.limit, { whole: true })} is open.`}</div>
      ${ty.over_earned > 0 ? `<div class="callout bad" style="margin-top:8px">You've put in ${money(ty.over_earned)} more than Backer sees you earning. If that's right, ask Fidelity to remove the extra before the deadline to avoid a 6% penalty each year it stays.</div>` : ""}</div>
    <div class="card"><div class="stat-label">Roth value</div><div class="stat">${money(r.value)}</div>
      <div class="kv tiny" style="margin-top:8px"><span class="muted">You put in (all time)</span><b>${money(r.contributions_total)}</b><span class="muted">Growth</span><b class="${r.growth >= 0 ? "pos" : "red"}">${money(r.growth, { sign: true })}</b></div>
      <div class="muted tiny" style="margin-top:10px">The ${money(r.contributions_total)} you put in can come back out any time without tax or penalty. The growth is what you leave alone until 59½.</div></div>
    <div class="card"><div class="stat-label">Future you</div>
      <div class="stat amber">$1 → ${state.privacy ? "$•••" : "$" + r.dollar_at_60}</div>
      <div class="muted tiny">What each dollar you put in now could be worth at 60, in ${r.years_to_60} years at ${r.rate}% a year (a long-run stock average, not a promise).</div>
      <div class="row tiny" style="margin-top:10px;gap:8px"><label>Born in <input id="rBy" type="number" style="width:80px" value="${esc(r.birth_year)}" placeholder="Year"></label><label>Growth % <input id="rRate" type="number" step="0.5" style="width:60px" value="${r.rate}"></label><button class="btn ghost small" id="rSet">Update</button></div></div>
  </div>
  ${ly && ly.open && has ? `<div class="callout good" style="margin-top:14px">It's before April 15, so you can still add up to <b>${money(ly.room, { whole: true })}</b> for ${ly.year}. Tell Fidelity it's a ${ly.year} contribution.</div>` : ""}
  <div class="grid g2" style="margin-top:14px">
    <div class="card"><h2>If you put in every month</h2>
      <table><thead><tr><th>Each month</th><th class="amt">You put in</th><th class="amt">Could be at 60</th></tr></thead><tbody>
      ${r.monthly_plans.map(p => `<tr><td>${money(p.monthly, { whole: true })}${p.monthly === 625 ? ` <span class="muted tiny">(the max)</span>` : ""}${state.wage ? `<div class="hrs">${hrs(p.monthly)} a month</div>` : ""}</td><td class="amt muted">${money(p.put_in, { whole: true })}</td><td class="amt pos">${money(p.at_60, { whole: true })}</td></tr>`).join("")}</tbody></table></div>
    <div class="card"><h2>Contributions</h2>
      ${r.suggestions.length ? `<div class="callout" style="margin-bottom:10px"><b>Money sent to Fidelity</b><div class="muted tiny">Were these Roth contributions?</div>
        ${r.suggestions.map(t => `<div class="list-item"><span>${fmtDate(t.date)} · ${esc(t.description)}</span><span class="row"><b>${money(-t.amount)}</b><button class="btn small" data-yes="${esc(t.id)}">Yes</button><button class="btn ghost small" data-no="${esc(t.id)}">No</button></span></div>`).join("")}</div>` : ""}
      ${r.contributions.filter(c => !c.ignored).length ? `<table><thead><tr><th>Date</th><th class="amt">Amount</th><th>Tax year</th><th></th></tr></thead><tbody>
        ${r.contributions.filter(c => !c.ignored).map(c => `<tr><td>${fmtDate(c.date)}<div class="muted tiny">${esc(c.account_name || c.note || "")}</div></td><td class="amt">${money(c.amount)}</td>
          <td><select data-ty="${c.id}">${[c.tax_year, +c.date.slice(0, 4), +c.date.slice(0, 4) - 1].filter((v, i, arr) => arr.indexOf(v) === i).map(v => `<option ${v === c.tax_year ? "selected" : ""}>${v}</option>`).join("")}</select></td>
          <td><button class="linkish tiny" data-del="${c.id}">Not a contribution</button></td></tr>`).join("")}</tbody></table>`
        : `<div class="muted">None yet. Deposits into your Roth account count automatically; you can also add them by hand.</div>`}</div>
  </div>
  ${r.holdings.length ? `<div class="card" style="margin-top:14px"><h2>What your Roth holds</h2>${r.holdings.map(h => `<div class="list-item"><div><b>${esc(h.symbol)}</b> <span class="muted tiny">${esc(h.name || "")}</span></div><div class="row"><span class="muted tiny">${h.asset === "cash" ? "cash" : (+h.quantity).toFixed(3).replace(/\.?0+$/, "") + " sh"}</span><b>${money(h.value)}</b></div></div>`).join("")}</div>` : ""}
  <div class="muted tiny" style="margin-top:12px">${money(ty.limit, { whole: true })} is the IRS limit for ${ty.year} for people under 50. Roth IRAs also have an income ceiling ($153,000 for single filers in 2026) that only matters at high incomes. Backer isn't a tax advisor; Fidelity's tax forms are the final word.</div>`;
  $("#rAdd").onclick = () => contribModal({}, r.accounts);
  $("#rFid").onclick = fidelityModal;
  $("#rSet").onclick = async () => { await api("/api/retire/settings", { birth_year: $("#rBy").value, growth_rate: $("#rRate").value }); route(); };
  $$("[data-ty]").forEach(s => s.onchange = async () => { await api("/api/retire/set", { id: +s.dataset.ty, tax_year: +s.value }); route(); });
  $$("[data-del]").forEach(b => b.onclick = async () => { await api("/api/retire/set", { id: +b.dataset.del, delete: true }); route(); });
  $$("[data-yes]").forEach(b => b.onclick = () => { const t = r.suggestions.find(x => x.id === b.dataset.yes); contribModal({ amount: -t.amount, date: t.date, tx_id: t.id, note: "sent from " + t.account_name }, r.accounts); });
  $$("[data-no]").forEach(b => b.onclick = async () => { await api("/api/retire/dismiss", { tx_id: b.dataset.no }); route(); });
};
PAL_PAGES.splice(4, 0, ["roth", "Roth IRA"]);

/* ---------- the wallet sheen, everywhere: light follows your mouse across every panel ---------- */
(() => {
  if (reduceMotion) return;
  let raf = 0, last = null;
  document.addEventListener("pointermove", e => {
    last = e;
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      const el = last.target.closest && last.target.closest(".card, .need, .rail, .modal-card");
      if (!el) return;
      const r = el.getBoundingClientRect();
      el.style.setProperty("--sx", ((last.clientX - r.left) / r.width * 100).toFixed(1) + "%");
      el.style.setProperty("--sy", ((last.clientY - r.top) / r.height * 100).toFixed(1) + "%");
    });
  }, { passive: true });
})();


"""Build step 8: the deal board as a second page inside the map. It reads the same deal records as the parcel cards and the Today
card (no separate data entry): stat tiles, the funnel by stage, the deals due this week, offers and touches per week, and every
deal in one table that opens the parcel on the map. Applied after kc_map_crm.py.   python kc_map_board.py <site/index.html>"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()


def sub(a, b):
    global s
    assert s.count(a) == 1, a[:90]
    s = s.replace(a, b)


# the chart hue: the dataviz reference blue, checked against this page's panels (light #f8f9f8, dark #1b211f)
CSS = r'''.favbox[hidden]{display:none}
.board{position:fixed;inset:0;z-index:3000;background:var(--bg);overflow:auto;--viz-1:#2a78d6}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]) .board{--viz-1:#3987e5}}
:root[data-theme="dark"] .board{--viz-1:#3987e5}
.board[hidden]{display:none}
.bwrap{max-width:1180px;margin:0 auto;padding:16px;display:grid;gap:14px}
.bhead{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.bhead h2{font:700 28px/1 var(--f-display);margin:0}
.bstats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.bstat{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:10px 12px;display:grid;gap:2px;min-width:0}
.bstat span{font-size:12px;color:var(--muted)}
.bstat b{font:600 28px/1.15 var(--f-body)}
.bgrid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px}
.bcard{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px;min-width:0}
.bcard h3{font:600 15px/1.25 var(--f-body);margin:0}
.bcard .bsub{font-size:12px;color:var(--muted);margin:2px 0 10px}
.bcol{display:grid;gap:14px;min-width:0}
.funnel{display:grid;gap:2px}
.funnel .fsep{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.07em;margin:8px 0 2px}
.funnel button{display:grid;grid-template-columns:96px minmax(0,1fr);gap:10px;align-items:center;background:none;border:0;border-radius:6px;padding:3px 4px;font:inherit;color:var(--ink);text-align:left;cursor:pointer;min-height:30px}
.funnel button:hover,.funnel button:focus-visible{background:var(--chip);outline:none}
.funnel button[aria-pressed="true"]{background:var(--chip);box-shadow:inset 3px 0 0 var(--accent)}
.funnel .fl{font-size:13px}
.funnel .fbar{display:flex;align-items:center;gap:6px;min-width:0}
.funnel .fbar i{display:block;height:18px;background:var(--viz-1);border-radius:0 4px 4px 0}
.funnel .fbar span{font-size:12.5px;font-variant-numeric:tabular-nums}
.bchart svg{display:block}
.bchart .grid{stroke:var(--line);stroke-width:1}
.bchart .tick{font:11px var(--f-body);fill:var(--muted)}
.bchart .val{font:600 12px var(--f-body);fill:var(--ink)}
.bchart .col{fill:var(--viz-1)}
.bchart .col.on{opacity:.72}
.bchart .tband{fill:var(--muted);opacity:.12}
.bchart .hit{fill:transparent;outline:none;cursor:default}
.bchart .hit:focus-visible{stroke:var(--ink);stroke-width:1}
.btable{width:100%;border-collapse:collapse;font-size:13px}
.btable th{text-align:left;font-weight:600;color:var(--muted);font-size:12px;border-bottom:1px solid var(--line);padding:6px 8px;white-space:nowrap}
.btable td{border-bottom:1px solid var(--line);padding:6px 8px;vertical-align:top}
.btable td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.btable .od{color:var(--g-c);font-weight:600}
.btable .linkbtn{font-size:13px;text-align:left}
.btable td.dc{min-width:150px}
.vtip{position:fixed;pointer-events:none;background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:6px;padding:6px 9px;font-size:12px;line-height:1.35;box-shadow:0 2px 10px rgba(0,0,0,.2);z-index:3100;max-width:240px}
.vtip b{display:block;font-size:15px}
.vtip span{color:var(--muted)}
@media (max-width:760px){.bstats{grid-template-columns:repeat(2,minmax(0,1fr))}.bgrid{grid-template-columns:minmax(0,1fr)}.bstat b{font-size:24px}}'''
sub(".favbox[hidden]{display:none}", CSS)

# ---- the page itself, over the map, and the button that opens it ----
sub('''<div class="app">''', '''<section class="board" id="board" hidden aria-label="Deal board"><div class="bwrap">
  <div class="bhead"><button type="button" class="dbtn" id="boardBack">← Map</button><h2>Deal board</h2><span class="note" id="boardNote"></span></div>
  <div class="bstats" id="bStats"></div>
  <div class="bgrid">
    <div class="bcard"><h3>Funnel by stage</h3><p class="bsub">Saved deals at each step now. Pick a stage to list its deals below.</p><div class="funnel" id="bFunnel"></div></div>
    <div class="bcol">
      <div class="bcard"><h3>Offers sent per week</h3><p class="bsub">The last 12 weeks, Monday to Sunday; the last column is this week.</p><div class="bchart" id="bOffers"></div></div>
      <div class="bcard"><h3>Touches per week</h3><p class="bsub">Mail, door knocks, calls and agent contacts logged.</p><div class="bchart" id="bTouches"></div>
        <details><summary class="note" style="cursor:pointer;margin-top:6px">The weeks as a table</summary><div class="tablewrap" id="bWeeks"></div></details></div>
    </div>
  </div>
  <div class="bcard"><h3>Due this week</h3><p class="bsub">Follow-ups overdue and in the next 7 days.</p><div class="tablewrap" id="bDue"></div></div>
  <div class="bcard"><h3>Deals</h3><div class="chips" id="bFilt" style="margin:6px 0 8px"></div><div class="tablewrap" id="bAll"></div></div>
</div></section>
<div class="app">''')
sub('''        <div class="stat"><b id="sActive">0</b><span>Building now</span></div>
      </div>''', '''        <div class="stat"><b id="sActive">0</b><span>Building now</span></div>
      </div>
      <div class="row" style="gap:10px"><button type="button" class="dbtn" id="boardOpen">Deal board</button><span class="note" id="boardHint"></span></div>''')

sub('''  renderMy(); refreshBars(); refreshCrm(); renderToday(); drawDeals(); drawTargets();''',
    '''  renderMy(); refreshBars(); refreshCrm(); renderToday(); renderBoard(); drawDeals(); drawTargets();''')

BLOCK = r'''
// ---------- the deal board (build step 8): a second page over the map that reads the same deal records as the parcel cards and the
// Today card, with no separate data entry. Stat tiles, the funnel by stage, the deals due this week, offers and touches per week, and
// every deal in one table; a deal opens its parcel on the map. "Not interested" counts only saved deals set aside, not parcels
// rejected from a search. ----------
const BOARD = {open: false, st: "", tip: null};
const BWEEKS = 12, BROWS = [...STAGES, ...SIDES, ["rej", "Not interested"]], BNAME = Object.fromEntries(BROWS);
const byFu = (a, b) => (a.k.fu || "9999") < (b.k.fu || "9999") ? -1 : (a.k.fu || "9999") > (b.k.fu || "9999") ? 1 : 0;
function boardData(){
  const t = todayStr(), ws = weekOf(t), wk = Array.from({length: BWEEKS}, (_, i) => ({from: ws - 7 * (BWEEKS - 1 - i), touches: 0, offers: 0, days: new Set()}));
  const inWk = s => { const n = dnum(s); return wk.find(w => n >= w.from && n < w.from + 7); };
  const deals = [], cnt = {}; let other = 0;
  MY.m.forEach((e, pin) => {
    if (e.k) { (e.k.lg || []).forEach(x => { const w = inWk(x[0]); if (w) { w.touches++; w.days.add(dnum(x[0])); } });
               (e.k.of || []).forEach(x => { const w = inWk(x[0]); if (w) w.offers++; }); }
    const st = e.s === "d" ? (crmOf(e).st || "lead") : e.s === "r" && e.t0 ? "rej" : null;
    if (!st) { if (e.s === "r") other++; return; }
    cnt[st] = (cnt[st] || 0) + 1; deals.push({pin, e, k: crmOf(e), st});
  });
  return {t, ws, wk, deals, cnt, other};
}
function renderBoard(){
  const hint = document.getElementById("boardHint"), t = todayStr(), tn = dnum(t);
  if (MY.mode !== "loading") { let a = 0, d = 0; MY.m.forEach(e => { if (e.s !== "d") return; const k = crmOf(e); if (!ACTIVE.has(k.st || "lead")) return; a++; if (k.fu && dnum(k.fu) <= tn + 6) d++; });
    hint.textContent = a ? `${plural(a, "active deal")} · ${d} due this week` : "Funnel, follow-ups and offers per week"; }
  if (!BOARD.open) return;
  const D = boardData(), w0 = D.wk[BWEEKS - 1], $ = id => document.getElementById(id);
  const active = D.deals.filter(d => ACTIVE.has(d.st)), due = active.filter(d => d.k.fu && dnum(d.k.fu) <= tn + 6).sort(byFu), late = due.filter(d => d.k.fu < t).length;
  $("boardNote").textContent = MY.mode === "loading" ? "Loading your deals…" : MY.mode === "db" ? "From your deal records on this map; private to you." : "From the deal records kept in this browser (the page is not running inside claude.ai).";
  const tile = (label, v, sub) => `<div class="bstat"><span>${label}</span><b>${v}</b><span>${sub}</span></div>`;
  $("bStats").innerHTML = tile("Active deals", active.length, `${D.cnt.owned || 0} owned`) +
    tile("Due this week", due.length, late ? `${late} overdue` : "none overdue") +
    tile("Offers sent this week", w0.offers, "target 2–3") +
    tile("Touches this week", w0.touches, `on ${w0.days.size} of ${tn - D.ws + 1} days`);
  // funnel: one bar per stage, side stages after a break
  const max = Math.max(1, ...BROWS.map(([k]) => D.cnt[k] || 0));
  $("bFunnel").innerHTML = (D.deals.length ? "" : `<p class="note">No saved deals yet. Open any property on the map and press <b>☆ Save as deal</b>.</p>`) +
    BROWS.map(([k, nm], i) => { const n = D.cnt[k] || 0;
      return `${i === STAGES.length ? `<div class="fsep">Side stages</div>` : ""}<button type="button" data-bst="${k}" aria-pressed="${BOARD.st === k}" aria-label="${esc(nm)}: ${plural(n, "deal")}. List them below.">
        <span class="fl">${esc(nm)}</span><span class="fbar"><i style="width:calc((100% - 34px) * ${n / max})"></i><span>${n}</span></span></button>`; }).join("");
  // weekly charts and their table
  colChart($("bOffers"), D.wk, w => w.offers, {name: ["offer", "offers"], target: [2, 3]});
  colChart($("bTouches"), D.wk, w => w.touches, {name: ["touch", "touches"]});
  $("bWeeks").innerHTML = `<table class="btable"><tr><th>Week of</th><th class="num">Touches</th><th class="num">Days with outreach</th><th class="num">Offers sent</th></tr>${
    D.wk.slice().reverse().map(w => `<tr><td>${sdate(new Date(w.from * 864e5).toISOString().slice(0, 10))}${w === w0 ? " (this week)" : ""}</td><td class="num">${w.touches}</td><td class="num">${w.days.size}</td><td class="num">${w.offers}</td></tr>`).join("")}</table>`;
  // tables
  const addr = d => `<button type="button" class="linkbtn" data-bpin="${esc(d.pin)}">${esc(d.e.a || "Parcel " + d.pin)}</button><br><span class="note">${esc(d.e.c || "")}</span>`;
  const grade = d => `<span class="gpill g${d.e.g || "N"}" title="${esc(DGRADES[d.e.g] || "Not graded")}">${d.e.g || "★"}</span>`;
  const touches = d => { const lg = d.k.lg || [], x = lg[lg.length - 1]; return lg.length ? `${lg.length}<br><span class="note">${esc(CHANNELS[x[1]] || x[1])} ${sdate(x[0])}</span>` : "0"; };
  const fu = d => !d.k.fu ? (ACTIVE.has(d.st) ? `<span class="note">none set</span>` : "") : d.k.fu < t ? `<span class="od">${tn - dnum(d.k.fu)}d late</span><br><span class="note">${sdate(d.k.fu)}</span>` : d.k.fu === t ? "Today" : sdate(d.k.fu);
  $("bDue").innerHTML = due.length ? `<table class="btable"><tr><th>Follow-up</th><th>Deal</th><th>Grade</th><th>Stage</th><th class="num">Touches</th></tr>${
    due.map(d => `<tr><td>${fu(d)}</td><td class="dc">${addr(d)}</td><td>${grade(d)}</td><td>${esc(BNAME[d.st])}</td><td class="num">${touches(d)}</td></tr>`).join("")}</table>` :
    `<p class="note">${active.length ? "Nothing due in the next 7 days." : "No active deals."}</p>`;
  const order = Object.fromEntries(BROWS.map(([k], i) => [k, i]));
  const list = D.deals.filter(d => BOARD.st ? d.st === BOARD.st : d.st !== "rej").sort((a, b) => order[a.st] - order[b.st] || byFu(a, b) || String(a.e.a).localeCompare(String(b.e.a)));
  const nSaved = D.deals.filter(d => d.st !== "rej").length;
  $("bFilt").innerHTML = `<button type="button" class="chip" data-bf="" aria-pressed="${!BOARD.st}">All saved <span class="n">${nSaved}</span></button>` +
    BROWS.filter(([k]) => D.cnt[k]).map(([k, nm]) => `<button type="button" class="chip" data-bf="${k}" aria-pressed="${BOARD.st === k}">${esc(nm)} <span class="n">${D.cnt[k]}</span></button>`).join("");
  const offer = d => { const of = d.k.of || [], x = of[of.length - 1]; return of.length ? `${of.length}<br><span class="note">${esc(x[1])}${x[2] ? " " + money(x[2]) : ""}, ${sdate(x[0])}</span>` : "0"; };
  const most = d => { const u = d.e.u; return u && u.c ? `${money(u.c)}${u.mv ? ` <span class="note">${Math.round(100 * u.c / u.mv)}%</span>` : ""}<br><span class="note">${esc(u.p || "")}, ${sdate(u.d)}</span>` : `<span class="note">not saved</span>`; };
  $("bAll").innerHTML = list.length ? `<table class="btable"><tr><th>Deal</th><th>Grade</th><th>Stage</th><th>Lead source</th><th class="num">Touches</th><th>Next follow-up</th><th class="num">Offers sent</th><th class="num">Most you can pay</th></tr>${
    list.slice(0, 500).map(d => `<tr><td class="dc">${addr(d)}</td><td>${grade(d)}</td><td>${esc(BNAME[d.st])}${d.k.sd && d.st !== "rej" ? `<br><span class="note">since ${sdate(d.k.sd)}</span>` : d.st === "rej" && d.e.w ? `<br><span class="note">${esc(REJWHY[d.e.w])}</span>` : ""}</td>
      <td>${d.k.src ? esc(SOURCES[d.k.src]) : `<span class="note">not set</span>`}</td><td class="num">${touches(d)}</td><td>${d.st === "rej" ? "" : fu(d)}</td><td class="num">${offer(d)}</td><td class="num">${most(d)}</td></tr>`).join("")}</table>
    ${list.length > 500 ? `<p class="note">Showing 500 of ${list.length}.</p>` : ""}` : `<p class="note">${BOARD.st ? "No deals at this stage." : "No saved deals yet."}</p>`;
  $("bAll").insertAdjacentHTML("beforeend", D.other ? `<p class="note">${plural(D.other, "other parcel")} marked not interested from searches ${D.other === 1 ? "is" : "are"} not counted as deals.</p>` : "");
}
// a weekly column chart: thin columns from one baseline, hairline grid, the current week's value on its cap, a tooltip per week
function colChart(host, wk, val, o){
  const W = Math.max(260, Math.floor(host.clientWidth)), H = 170, m = {l: 28, r: 8, t: 16, b: 22}, pw = W - m.l - m.r, ph = H - m.t - m.b;
  const vals = wk.map(val), top = Math.max(o.target ? o.target[1] : 1, ...vals), step = Math.max(1, Math.ceil(top / 4)), ymax = step * Math.ceil(top / step);
  const y = v => m.t + ph - ph * v / ymax, band = pw / wk.length, cw = Math.min(24, band * 0.62), y0 = m.t + ph, lab = band < 26 ? 4 : band < 46 ? 2 : 1;
  const day = w => new Date(w.from * 864e5).toISOString().slice(0, 10);
  let s = "";
  for (let v = 0; v <= ymax; v += step) s += `<line class="grid" x1="${m.l}" x2="${W - m.r}" y1="${y(v)}" y2="${y(v)}"/><text class="tick" x="${m.l - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
  if (o.target) s += `<rect class="tband" x="${m.l}" y="${y(o.target[1])}" width="${pw}" height="${y(o.target[0]) - y(o.target[1])}"/><text class="tick" x="${m.l + 4}" y="${y(o.target[1]) - 4}">target ${o.target[0]}–${o.target[1]}</text>`;
  wk.forEach((w, i) => {
    const v = vals[i], x = m.l + band * i + (band - cw) / 2, h = ph * v / ymax, r = Math.min(4, h, cw / 2);
    if (v) s += `<path class="col" data-i="${i}" d="M${x},${y0}V${y0 - h + r}Q${x},${y0 - h} ${x + r},${y0 - h}H${x + cw - r}Q${x + cw},${y0 - h} ${x + cw},${y0 - h + r}V${y0}Z"/>`;
    if (v && i === wk.length - 1) s += `<text class="val" x="${x + cw / 2}" y="${y(v) - 5}" text-anchor="middle">${v}</text>`;
    if ((wk.length - 1 - i) % lab === 0) s += `<text class="tick" x="${x + cw / 2}" y="${H - 6}" text-anchor="middle">${sdate(day(w))}</text>`;
  });
  wk.forEach((w, i) => { s += `<rect class="hit" data-i="${i}" x="${m.l + band * i}" y="${m.t}" width="${band}" height="${ph}" tabindex="0" aria-label="Week of ${sdate(day(w))}: ${plural(vals[i], o.name[0], o.name[1])}"/>`; });
  host.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="group" aria-label="${esc(o.name[1])} per week">${s}</svg>`;
  const show = (r, i, cx, cy) => {
    host.querySelectorAll(".col.on").forEach(c => c.classList.remove("on")); const c = host.querySelector(`.col[data-i="${i}"]`); if (c) c.classList.add("on");
    const tip = BOARD.tip || (BOARD.tip = document.body.appendChild(Object.assign(document.createElement("div"), {className: "vtip"})));
    tip.replaceChildren(Object.assign(document.createElement("b"), {textContent: plural(vals[i], o.name[0], o.name[1])}),
      Object.assign(document.createElement("span"), {textContent: `week of ${sdate(day(wk[i]))}${i === wk.length - 1 ? " (this week)" : ""}`}));
    tip.hidden = false; const tw = tip.offsetWidth, th = tip.offsetHeight;
    tip.style.left = Math.max(4, Math.min(innerWidth - tw - 4, cx - tw / 2)) + "px"; tip.style.top = Math.max(4, cy - th - 12) + "px";
  };
  const hide = () => { host.querySelectorAll(".col.on").forEach(c => c.classList.remove("on")); if (BOARD.tip) BOARD.tip.hidden = true; };
  host.querySelectorAll(".hit").forEach(r => {
    const i = +r.dataset.i;
    r.addEventListener("pointermove", ev => { const b = r.getBoundingClientRect(); show(r, i, b.left + b.width / 2, Math.min(ev.clientY, b.bottom)); });
    r.addEventListener("focus", () => { const b = r.getBoundingClientRect(), c = host.querySelector(`.col[data-i="${i}"]`); show(r, i, b.left + b.width / 2, c ? c.getBoundingClientRect().top : b.bottom - 4); });
    r.addEventListener("pointerleave", hide); r.addEventListener("blur", hide);
  });
}
function boardShow(on){
  BOARD.open = on; document.getElementById("board").hidden = !on;
  if (BOARD.tip) BOARD.tip.hidden = true;
  if (on) { renderBoard(); document.getElementById("boardBack").focus({preventScroll: true}); } else document.getElementById("boardOpen").focus({preventScroll: true});
}
document.getElementById("boardOpen").addEventListener("click", () => boardShow(true));
document.getElementById("boardBack").addEventListener("click", () => boardShow(false));
document.addEventListener("keydown", ev => { if (ev.key === "Escape" && BOARD.open && !document.getElementById("costPanel")) boardShow(false); });
document.getElementById("board").addEventListener("click", ev => {
  const st = ev.target.closest("[data-bst]"), f = ev.target.closest("[data-bf]"), b = ev.target.closest("[data-bpin]");
  if (st) { BOARD.st = BOARD.st === st.dataset.bst ? "" : st.dataset.bst; renderBoard(); return; }
  if (f) { BOARD.st = f.dataset.bf; renderBoard(); return; }
  if (b) { const pin = b.dataset.bpin, e = MY.m.get(pin) || {}; boardShow(false); if (e.y != null) goTo(e.y, e.x); openParcel(pin, e.y, e.x, e.a); }
});
let BRSZ = 0;
addEventListener("resize", () => { if (!BOARD.open) return; clearTimeout(BRSZ); BRSZ = setTimeout(renderBoard, 150); });
'''
sub('''
// map markers for saved deals''', BLOCK + '''
// map markers for saved deals''')
open(p, "w", encoding="utf-8").write(s)
print("patched", p)

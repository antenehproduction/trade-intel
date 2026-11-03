"""UI upgrade, phase 1: the property card. The decision comes first (stage, follow-up, the most you can pay from the full underwriting,
the market value, the best plan, offers A, B and C), the details sit in four tabs (Numbers, Property, Pipeline, History), and the
actions stay at the bottom of the screen. The target list's 70% screen becomes a footnote under the underwriting, and the older
comparable-sales table shows only for lots the new comps do not cover. The page now keeps its place in the web address, so the Back
button closes a property and Forward reopens it. A link at the bottom of the card switches to the classic card and back.
Applied after kc_map_refresh.py.   python kc_map_card.py <site/index.html>"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()


def sub(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:90])
    s = s.replace(a, b)


CSS = r'''
.pccard{display:grid;gap:12px;align-content:start;min-width:0}
.pccard>*{min-width:0}
.pcsum{display:grid;gap:8px;border:1px solid var(--line);border-radius:8px;background:var(--panel);padding:10px 12px}
.pcsum .st{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center;font-size:12.5px}
.pcsum .stg{font:600 11.5px/1 var(--f-body);padding:4px 9px;border-radius:999px;border:1px solid var(--line);background:var(--chip)}
.pcsum .figs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.pcsum .fig span{display:block;font-size:11.5px;color:var(--muted)}
.pcsum .fig b{display:block;font:600 24px/1.1 var(--f-display);letter-spacing:.01em;overflow-wrap:anywhere}
.pcsum .fig b.txt{font:600 14px/1.25 var(--f-body)}
.pcsum .fig b.mut{color:var(--muted)}
.pcsum .offs,.pcsum .facts{margin:0;font-size:12.5px;color:var(--muted)}
.pcsum .offs b{color:var(--ink)}
.pctabs{position:sticky;top:0;z-index:6;display:flex;gap:4px;padding:6px 0;background:var(--panel)}
.pctabs button{flex:1;min-height:40px;font:600 12.5px/1 var(--f-body);padding:0 4px;border:1px solid var(--line);background:var(--panel);color:var(--muted);border-radius:6px;cursor:pointer}
.pctabs button[aria-selected=true]{color:var(--ink);border-color:var(--accent);box-shadow:inset 0 -2px 0 var(--accent)}
.pcpanel{display:grid;gap:12px;align-content:start;min-width:0}
.pcpanel[hidden]{display:none}
.pcpanel>*{min-width:0}
.crmwrap:not(:empty)~.pnone{display:none}
.pcact{position:sticky;bottom:0;z-index:6;display:flex;gap:6px;padding:8px 0 calc(6px + env(safe-area-inset-bottom,0px));background:var(--panel);border-top:1px solid var(--line)}
.pcact .dbtn{flex:1;min-height:40px;display:flex;align-items:center;justify-content:center;text-align:center;text-decoration:none;padding:0 6px}
.detail:has(.pccard){padding-top:0;padding-bottom:0}
.detail:has(.pccard)>.back{margin-top:14px}
.pccard .dealbar{margin:0}
.pccard .dealbar:has(>.dbtn){display:none}
.rail:has(#detail:not([hidden])) header .stats,.rail:has(#detail:not([hidden])) header h1 small{display:none}
@media (max-width:520px){.pcsum .fig b{font-size:21px}}
@media (max-width:760px){   /* on a phone an open property fills the screen; Back or the button returns to the map */
  .rail:has(#detail:not([hidden])){position:fixed;inset:0;z-index:2500;border:0}
  .rail:has(#detail:not([hidden])) header{display:none}
}
'''
sub('''.asof{font-size:11.5px;line-height:1.35;color:var(--muted);margin:6px 0 0}''',
    '''.asof{font-size:11.5px;line-height:1.35;color:var(--muted);margin:6px 0 0}''' + CSS)

# the offer form on a deal's pipeline is open from lead on (logging an offer already moves the deal to the offer stage)
sub('''["outreach", "offer"].includes(st)''', '''OFFSTAGE.includes(st)''', 3)

# ---------- the card's pieces become named parts, so the new layout and the classic one are built from the same sections ----------
sub('''  el.innerHTML = `
    ${dealBar(pin, {a: addr, c: W_(r.j) || "", y: ctx.lat, x: ctx.lng, sug: dealSuggest(pin, lastSale)})}
    ${crmSlot(pin)}
    ${fitHTML(pin)}
    ${targetHTML(pin)}
    <div class="pc-hero">''', '''  const P = {};
  P.deal = `${dealBar(pin, {a: addr, c: W_(r.j) || "", y: ctx.lat, x: ctx.lng, sug: dealSuggest(pin, lastSale)})}`;
  P.crm = `${crmSlot(pin)}`;
  P.fit = `${fitHTML(pin)}`;
  P.target = `${targetHTML(pin)}`;
  P.hero = `<div class="pc-hero">''')
sub('''${chip("built", yb || "")}</div>
    </div>
    <div class="kv">''', '''${chip("built", yb || "")}</div>
    </div>`;
  P.kv = `<div class="kv">''')
sub('''<span>Buildings on parcel</span></div></div>
    ${zoneSlot(pin, r)}
    ${compsSlot(pin, r, ctx)}
    ${bestUseSlot(pin, r, ctx)}
    <details class="pc" open><summary>Facts &amp; features</summary>''', '''<span>Buildings on parcel</span></div></div>`;
  P.zone = `${zoneSlot(pin, r)}`;
  P.comps = `${compsSlot(pin, r, ctx)}`;
  P.best = `${bestUseSlot(pin, r, ctx)}`;
  P.facts = `<details class="pc" open><summary>Facts &amp; features</summary>''')
sub('''      </dl></details>
    <details class="pc" open><summary>Price &amp; sale history</summary>''', '''      </dl></details>`;
  P.sales = `<details class="pc" open><summary>Price &amp; sale history</summary>''')
sub('''<p class="note">No recorded sales.</p>`}</details>
    <details class="pc"><summary>Public tax &amp; assessed value</summary>''', '''<p class="note">No recorded sales.</p>`}</details>`;
  P.tax = `<details class="pc"><summary>Public tax &amp; assessed value</summary>''')
sub('''<p class="note">No assessed value on record.</p>`}</details>
    <details class="pc"><summary>Permit history (''', '''<p class="note">No assessed value on record.</p>`}</details>`;
  P.permits = `<details class="pc"><summary>Permit history (''')
sub('''<p class="note">No permits in the Assessor's file.</p>`}</details>
    <details class="pc" open><summary>Comparable sales (${esc(PTYPE[ptype])})</summary>''', '''<p class="note">No permits in the Assessor's file.</p>`}</details>`;
  P.old = `<details class="pc" open><summary>Comparable sales (${esc(PTYPE[ptype])})</summary>''')
sub('''"Comparable sales need a residential building on record."}</p>`}</details>
    <div class="sec"><h3>See it</h3><div class="links">''', '''"Comparable sales need a residential building on record."}</p>`}</details>`;
  P.see = `<div class="sec"><h3>See it</h3><div class="links">''')

ASSEMBLY = r'''
  el.dataset.pin = pin;
  const facts = [beds ? `${beds} bd` : "", baths ? `${+baths.toFixed(2)} ba` : "", sqft ? `${num_(sqft)} sf` : "", r.lot ? `${num_(r.lot)} sf lot` : "",
                 yb ? `built ${yb}` : "", r.z ? esc(W_(r.z)) : ""].filter(Boolean).join(" · ");
  SUM.set(pin, {head: headline, est: !!est, note: est ? `estimate from ${cp.near.length} matched sales` : av ? "King County assessed value" : "", facts, state: "load", lat: ctx.lat, lng: ctx.lng});
  if (CARD.classic) {
    el.innerHTML = [P.deal, P.crm, P.fit, P.target, P.hero, P.kv, P.zone, P.comps, P.best, P.facts, P.sales, P.tax, P.permits, P.old, P.see].join("")
      + `<p class="note"><button type="button" class="linkbtn" data-pact="new">Use the new card</button></p>`;
    return;
  }
  const h2 = document.querySelector("#detail h2"); if (h2) h2.textContent = addr + (r.j ? " · " + W_(r.j) : "");
  const tnote = P.target ? `<details class="pc"><summary>Target-list screen (70% rule)</summary>${P.target}
    <p class="note">A quicker screen than the underwriting above. It takes the finished value from the 40th percentile of nearby renovated sales and one work allowance; the underwriting uses the median sale, your cost settings and the 20% on cost bar. Use the underwriting's numbers. This box says why the lot is on the target list.</p></details>` : "";
  if (!CTABS.some(x => x[0] === CARD.tab)) CARD.tab = "n";
  const panels = {
    n: P.best + `<div id="pco-${esc(pin)}" hidden>${P.old}</div>` + P.comps + tnote,
    p: P.kv + P.fit + P.zone + P.facts + P.see + `<p class="note"><button type="button" class="linkbtn" data-pact="classic">Use the classic card</button></p>`,
    l: P.crm + `<p class="note pnone">Save this property as a deal to track touches, offers and follow-ups.</p>`,
    h: P.sales + P.tax + P.permits};
  el.innerHTML = `<div class="pccard">${P.deal}<div class="pcsum" data-spin="${esc(pin)}">${sumInner(pin)}</div>
    <div class="pctabs" role="tablist" aria-label="Property sections">${CTABS.map(([k, n]) => `<button type="button" role="tab" id="pct-${k}" data-tab="${k}" aria-controls="pcp-${k}" aria-selected="${k === CARD.tab}" tabindex="${k === CARD.tab ? 0 : -1}">${n}</button>`).join("")}</div>
    ${CTABS.map(([k]) => `<div class="pcpanel" role="tabpanel" id="pcp-${k}" data-tab="${k}" aria-labelledby="pct-${k}"${k === CARD.tab ? "" : " hidden"}>${panels[k]}</div>`).join("")}
    <div class="pcact" data-apin="${esc(pin)}">${actInner(pin)}</div></div>`;
  navTab();
}
'''
sub('''Listing photos and asking prices live on the linked sites.</p></div>`;
}
// open a property from a clicked parcel (Shoreline lot lines) or address search''', '''Listing photos and asking prices live on the linked sites.</p></div>`;''' + ASSEMBLY + '''// open a property from a clicked parcel (Shoreline lot lines) or address search''')

# ---------- the underwriting reports into the summary ----------
sub('''fail = t => { if (el.isConnected) el.innerHTML = head + `<div class="note">${t}</div>`; };''',
    '''fail = (t, st) => { sumSet(pin, {state: st || "fail"}); if (el.isConnected) el.innerHTML = head + `<div class="note">${t}</div>`; };''')
sub('''if (!got) return fail("Comps and underwriting cover the target ZIPs; this parcel is outside them.");''',
    '''if (!got) return fail("Comps and underwriting cover the target ZIPs; this parcel is outside them.", "out");''')
sub('''return fail("No assessed value on record, so there is no likely price to underwrite at.");''',
    '''return fail("No assessed value on record, so there is no likely price to underwrite at.", "noav");''')
sub('''  ctx._uw = {res, key, m, mv, inp};
''', '''  ctx._uw = {res, key, m, mv, inp};
  sumSet(pin, {state: m ? "ok" : "none", uw: ctx._uw});
''')
sub('''  renderMy(); refreshBars(); refreshCrm(); renderToday(); renderBoard(); drawDeals(); drawTargets();''',
    '''  renderMy(); refreshBars(); refreshCrm(); renderToday(); renderBoard(); drawDeals(); drawTargets(); refreshSummary();''')

# ---------- Back and Forward: opening a property is a step in the history ----------
sub('''  document.getElementById("back").onclick = closeDetail;
  propCard(document.getElementById("propCard"), [pin], {lat, lng, addr});''', '''  document.getElementById("back").onclick = closeParcelUI;
  navPush(pin, lat, lng);
  propCard(document.getElementById("propCard"), [pin], {lat, lng, addr});''')
sub('''document.addEventListener("keydown", e => { if (e.key==="Escape" && state.sel) closeDetail(); });''',
    '''document.addEventListener("keydown", e => { if (e.key==="Escape" && state.sel) (state.sel.parcel ? closeParcelUI : closeDetail)(); });''')

BLOCK = r'''// ---------- the property card, redone (UI upgrade, phase 1): the decision first, the details in four tabs, the actions always in reach.
// The classic card stays one tap away (kept in this browser). The page keeps its place in the address (#p=<parcel>&y=&x=&t=<tab>), so Back
// closes a property and Forward reopens it. ----------
const CARD = {tab: "n", classic: false};
try { CARD.classic = localStorage.getItem("kc-card-classic") === "1"; } catch(e) {}
const CTABS = [["n", "Numbers"], ["p", "Property"], ["l", "Pipeline"], ["h", "History"]];
const OFFSTAGE = ["lead", "screen", "outreach", "offer", "watch"];   // the stages that show the offer form (logging an offer moves the deal on)
const SUM = new Map();     // per parcel: what the summary shows ({head, note, facts, state, uw, lat, lng})
function sumInner(pin){
  const s = SUM.get(pin) || {}, e = MY.m.get(pin), t = todayStr(), k = e && e.s === "d" ? crmOf(e) : null, sold = soldAfter(pin, e);
  const stg = k ? `<span class="stg">${esc(STNAME[k.st] || "Lead")}</span>` + (sold ? `<span class="od">sale recorded ${esc(sdateY(sold.date))}</span>`
      : !ACTIVE.has(k.st || "lead") ? "" : k.fu ? `<span class="${k.fu < t ? "od" : ""}">${k.fu < t ? "follow-up overdue" : k.fu === t ? "follow up today" : "follow up " + esc(sdate(k.fu))}</span>` : `<span class="note">no follow-up set</span>`)
    : e && e.s === "r" ? `<span class="stg">Not interested</span>` : `<span class="note">Not saved as a deal</span>`;
  const f = (l, v, n, c) => `<div class="fig"><span>${l}</span><b${c ? ` class="${c}"` : ""}>${v}</b>${n ? `<span>${n}</span>` : ""}</div>`;
  const u = s.uw, mv = u && u.mv, lp = mv ? ["Market value", money(mv), "median of the estimates"] : u ? ["Likely price", money(u.res.price), "assessed value × ZIP ratio"] : null;
  let figs, offs = "";
  if (s.state === "ok" && u && u.m) {
    const m = u.m; figs = f("Most you can pay", money(m.ceiling), mv ? `${Math.round(100 * m.ceiling / mv)}% of market value` : "") + f(...lp) + f("Best plan", esc(m.strategy), m.exception ? "new-build exception: needs your sign-off" : "", "txt");
    offs = `<p class="offs">Offers <b>A</b> ${money(m.options.find(x => x.code === "A").max)} · <b>B</b> ${money(m.options.find(x => x.code === "B").max)} · <b>C</b> ${money(m.options.find(x => x.code === "C").max)}</p>`;
  } else if (s.state === "none" && u) figs = f("Most you can pay", "None", "no sale plan meets the purchase rule", "mut") + f(...lp) + f("Best plan", "—", "", "txt");
  else if (s.state === "out") figs = f("Most you can pay", "—", "the underwriting covers the target ZIPs", "mut") + f(s.est ? "Estimate" : "Assessed value", s.head ? money(s.head) : "—", s.note);
  else if (s.state === "noav") figs = f("Most you can pay", "—", "no assessed value on record", "mut");
  else if (s.state === "fail") figs = f("Most you can pay", "—", "the underwriting did not run", "mut") + f(s.est ? "Estimate" : "Assessed value", s.head ? money(s.head) : "—", s.note);
  else figs = f("Most you can pay", "…", "underwriting…", "mut") + f(s.est ? "Estimate" : "Likely price", s.head ? money(s.head) : "…", s.note);
  return `<div class="st">${stg}</div><div class="figs">${figs}</div>${offs}${s.facts ? `<p class="facts">${s.facts}</p>` : ""}`;
}
function actInner(pin){
  const e = MY.m.get(pin), s = SUM.get(pin) || {}, deal = e && e.s === "d", rej = e && e.s === "r";
  return (deal ? `<button type="button" class="dbtn" data-pact="touch">Log touch</button><button type="button" class="dbtn" data-pact="offer">Log offer</button>`
      : rej ? `<button type="button" class="dbtn" data-pact="undo">Undo</button>` : `<button type="button" class="dbtn" data-pact="save">☆ Save as deal</button>`)
    + `<a class="dbtn" href="https://www.google.com/maps/@?api=1&amp;map_action=pano&amp;viewpoint=${s.lat},${s.lng}" target="_blank" rel="noopener">Street View</a>`
    + (rej ? "" : `<button type="button" class="dbtn" data-pact="rej">Not interested</button>`);
}
function refreshSummary(){
  document.querySelectorAll(".pcsum[data-spin]").forEach(w => { w.innerHTML = sumInner(w.dataset.spin); });
  document.querySelectorAll(".pcact[data-apin]").forEach(w => { w.innerHTML = actInner(w.dataset.apin); });
}
function sumSet(pin, o){
  const s = SUM.get(pin); if (!s) return;
  Object.assign(s, o); refreshSummary();
  const old = document.getElementById("pco-" + pin); if (old) old.hidden = !["out", "noav", "fail"].includes(s.state);   // the older comps table, for lots the new comps do not cover
}
function cardTab(el, t){
  if (!CTABS.some(x => x[0] === t)) t = "n"; CARD.tab = t;
  el.querySelectorAll(".pctabs [role=tab]").forEach(b => { const on = b.dataset.tab === t; b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; });
  el.querySelectorAll(".pcpanel").forEach(x => { x.hidden = x.dataset.tab !== t; });
  const d = document.getElementById("detail"), sm = el.querySelector(".pcsum");   // keep the place just under the summary
  if (d && sm) { const top = sm.getBoundingClientRect().bottom - d.getBoundingClientRect().top + d.scrollTop; if (d.scrollTop > top) d.scrollTop = top; }
  navTab();
}
document.addEventListener("click", ev => {
  const tb = ev.target.closest(".pctabs [data-tab]");
  if (tb) { cardTab(tb.closest("#pcBody"), tb.dataset.tab); return; }
  const b = ev.target.closest("[data-pact]"); if (!b) return;
  const el = b.closest("#pcBody"), pin = el && el.dataset.pin, act = b.dataset.pact; if (!pin) return;
  if (act === "touch" || act === "offer") { cardTab(el, "l"); const f = el.querySelector(act === "touch" ? '[data-ck="tnote"]' : '[data-ck="ofp"]'); if (f) { f.focus({preventScroll: true}); f.scrollIntoView({block: "center"}); } return; }
  if (act === "save") { const o = el.querySelector('.dealwrap [data-dact="open"]'); if (o) o.click(); document.getElementById("detail").scrollTop = 0; return; }
  if (act === "rej") return myReject(pin, "");
  if (act === "undo") return myUnreject(pin);
  if (act === "classic" || act === "new") {
    CARD.classic = act === "classic"; try { localStorage.setItem("kc-card-classic", CARD.classic ? "1" : "0"); } catch(e) {}
    const s = state.sel; if (s && s.pin) openParcel(s.pin, s.lat, s.lng, "");
  }
});
document.addEventListener("keydown", ev => {
  const tb = ev.target.closest && ev.target.closest(".pctabs [data-tab]"); if (!tb || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(ev.key)) return;
  const ids = CTABS.map(x => x[0]), i = ids.indexOf(tb.dataset.tab), n = ev.key === "Home" ? 0 : ev.key === "End" ? ids.length - 1 : (i + (ev.key === "ArrowRight" ? 1 : ids.length - 1)) % ids.length;
  ev.preventDefault(); const el = tb.closest("#pcBody"); cardTab(el, ids[n]); el.querySelector(`.pctabs [data-tab="${ids[n]}"]`).focus();
});
const NAV = {pop: false};
const navHash = (pin, lat, lng) => `#p=${pin}&y=${(+lat).toFixed(6)}&x=${(+lng).toFixed(6)}&t=${CARD.tab}`;
const navState = () => { try { return history.state; } catch(e) { return null; } };
function navPush(pin, lat, lng){
  if (NAV.pop) return;
  const st = {pin, lat, lng, tab: CARD.tab}, cur = navState();
  try { if (cur && cur.pin === pin) history.replaceState({...cur, ...st}, "", navHash(pin, lat, lng)); else history.pushState(st, "", navHash(pin, lat, lng)); } catch(e) {}
}
function navTab(){   // the tab is not a place to go back to: it replaces the entry
  const s = navState(); if (!s || !s.pin) return;
  try { history.replaceState({...s, tab: CARD.tab}, "", navHash(s.pin, s.lat, s.lng)); } catch(e) {}
}
function closeParcelUI(){   // Back closes a property; a property opened from a link has nothing before it, so it is closed in place
  const s = navState();
  if (s && s.pin && !s.first) { try { history.back(); return; } catch(e) {} }
  if (s && s.pin) { try { history.replaceState(null, "", location.pathname + location.search); } catch(e) {} }
  closeDetail();
}
addEventListener("popstate", ev => {
  const s = ev.state; NAV.pop = true;
  try {
    if (s && s.pin) { if (s.tab) CARD.tab = s.tab; goTo(s.lat, s.lng); openParcel(s.pin, s.lat, s.lng, ""); }
    else if (state.sel && state.sel.parcel) closeDetail();
  } finally { NAV.pop = false; }
});
setTimeout(() => {   // a link with #p=<parcel>&y=&x= opens that property
  const q = new URLSearchParams(location.hash.slice(1)), pin = q.get("p"), y = parseFloat(q.get("y")), x = parseFloat(q.get("x"));
  if (!/^\d{10}$/.test(pin || "") || !isFinite(y) || !isFinite(x)) return;
  if (q.get("t")) CARD.tab = q.get("t");
  try { history.replaceState({pin, lat: y, lng: x, tab: CARD.tab, first: true}, "", location.hash); } catch(e) {}
  NAV.pop = true; try { goTo(y, x); openParcel(pin, y, x, ""); } finally { NAV.pop = false; }
}, 500);
'''
sub('''async function renderCard(el, pin, r, ctx){''', BLOCK + '''async function renderCard(el, pin, r, ctx){''')
open(p, "w", encoding="utf-8").write(s)
print("patched", p)

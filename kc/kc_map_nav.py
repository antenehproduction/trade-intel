"""UI upgrade, phase 2: navigation. One page is the Deal Map; the builder research moves to its own page (builders.html, made from the same
source by kc_map_builders.py). The Deal Map starts without the builder and project tables (about 2 MB less to download, half the page elements and
less than half the memory), the sidebar has two sections (Deals, Find leads) instead of six stacked cards plus a card picker, opening a lead source folds the
others, one search box takes an address or plain words, the layer boxes sit behind a Layers button, and a saved Zillow home that becomes a
deal gets Zillow as its lead source. Applied after kc_map_offers.py.   python kc_map_nav.py <site/index.html>"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()


def sub(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:90])
    s = s.replace(a, b)


# ---------- which page this is, and what it loads ----------
sub('''  const [P, B, KC] = await Promise.all(["d/p.gz.txt", "d/b.gz.txt", "d/kc.gz.txt"].map(gz));
  window.__MAPDATA = {P, B, KC};''', '''  const builders = document.documentElement.dataset.page === "builders";   // the builder research page loads the project and builder tables; the Deal Map does not
  const [P, B, KC] = builders ? await Promise.all(["d/p.gz.txt", "d/b.gz.txt", "d/kc.gz.txt"].map(gz)) : [[], await gz("d/b.gz.txt"), {}];
  window.__PAGE = builders ? "builders" : "map";
  window.__MAPDATA = {P, B, KC};''')
sub('''const KC = window.__MAPDATA.KC;   // d/kc.gz.txt, loaded before this script runs''',
    '''const KC = window.__MAPDATA.KC;   // d/kc.gz.txt, loaded before this script runs
const PAGE = window.__PAGE || "map";   // "map" (the Deal Map) or "builders" (builder research)''')

# ---------- header: title and two buttons on one row, then the data date, the one search box and the two sections ----------
sub('''      <h1>King County Build Map<small>Ground-up residential (under 10 units), 2017–2026 · all 40 jurisdictions · Shoreline in full permit detail</small></h1>''',
    '''      <div class="hrow"><h1><span id="pgTitle">King County Build Map</span><small id="pgSub">Ground-up residential (under 10 units), 2017–2026 · all 40 jurisdictions · Shoreline in full permit detail</small></h1>
        <div class="hbtns"><button type="button" class="dbtn" id="boardOpen">Deal board</button><a class="dbtn" id="pgLink" href="builders.html" title="Builder research, on its own page">Builders</a><span class="note" id="boardHint"></span></div></div>''')
sub('''      <div class="row" style="gap:10px"><button type="button" class="dbtn" id="boardOpen">Deal board</button><span class="note" id="boardHint"></span></div>
''', '')
sub('''      <p class="asof" id="dataAsOf">County records: October 2026.</p>
    </header>''', '''      <p class="asof" id="dataAsOf">County records: October 2026.</p>
      <div class="row"><input type="search" id="q" placeholder="Address, or describe what you want…" aria-label="Search an address or describe what you want"></div>
      <div class="addrhits" id="addrHits"></div>
      <div class="modebar" id="modeBar" role="tablist" aria-label="Sidebar sections"><button type="button" role="tab" data-mode="deals">Deals <span class="n" id="mDeals"></span></button><button type="button" role="tab" data-mode="leads">Find leads</button></div>
    </header>''')
sub('''        <div class="row"><input type="search" id="q" placeholder="Any King County address (e.g. 15308 5th Ave NE), builder, permit #…" aria-label="Search sites"></div>
        <div class="addrhits" id="addrHits"></div>
''', '')
sub('''        <div class="cardbar"><div class="row"><span class="label">Cards</span>''', '''        <div class="cardbar" hidden><div class="row"><span class="label">Cards</span>''')
sub('''    <div class="layers" id="layerBox">''', '''    <button type="button" class="dbtn layerbtn" id="layerBtn" aria-expanded="false" aria-controls="layerBox">Layers</button>
    <div class="layers" id="layerBox">''')

CSS = r'''
.hrow{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;justify-content:space-between}
.hrow h1{margin:0}
.hbtns{display:flex;gap:6px;align-items:center}
a.dbtn{text-decoration:none;display:inline-flex;align-items:center}
.modebar{display:flex;gap:4px}
.modebar button{flex:1;min-height:40px;font:600 13px/1 var(--f-body);border:1px solid var(--line);background:var(--panel);color:var(--muted);border-radius:6px;cursor:pointer;display:flex;gap:6px;align-items:center;justify-content:center}
.modebar button[aria-selected=true]{color:var(--ink);border-color:var(--accent);box-shadow:inset 0 -2px 0 var(--accent)}
.modebar .n{font:600 11px/1 var(--f-body);background:var(--accent);color:var(--bg);border-radius:999px;padding:2px 6px}
.modebar .n:empty{display:none}
.list:empty,.rail[data-mode="deals"] #list{display:none}
.layerbtn{position:absolute;right:12px;top:12px;z-index:501}
.layers:not(.open){display:none}
.layers{top:48px!important;bottom:auto!important;max-height:calc(100% - 60px);overflow:auto}
html:not([data-page="builders"]) .stats,html:not([data-page="builders"]) #siteBox,html:not([data-page="builders"]) #boardHint,html:not([data-page="builders"]) .hrow h1 small,html:not([data-page="builders"]) label:has(#lyTrees){display:none!important}
html[data-page="builders"] #modeBar,html[data-page="builders"] #boardOpen,html[data-page="builders"] #boardHint,html[data-page="builders"] #findBox,html[data-page="builders"] #todayBox,html[data-page="builders"] #tgBox,html[data-page="builders"] #myBox,html[data-page="builders"] #favBox,html[data-page="builders"] #d4dBox,html[data-page="builders"] label:has(#lyFav),html[data-page="builders"] label:has(#lyD4D),html[data-page="builders"] label:has(#lyDeals),html[data-page="builders"] label:has(#lyTargets),html[data-page="builders"] label:has(#lyFind){display:none!important}
html:not([data-page="builders"]) label:has(#favList),html:not([data-page="builders"]) label:has(#d4dList){display:none!important}
.hbtns .dbtn{min-height:36px}
header #q{min-height:40px}
@media (max-width:760px){.hrow{flex-wrap:nowrap}.hrow h1{font-size:20px;white-space:nowrap}.hbtns .dbtn{padding:0 9px;font-size:12.5px}}
'''
sub('''@media (min-width:560px) and (max-width:760px){.offers{grid-template-columns:repeat(3,minmax(0,1fr))}}''',
    '''@media (min-width:560px) and (max-width:760px){.offers{grid-template-columns:repeat(3,minmax(0,1fr))}}''' + CSS)

# ---------- the sidebar: sections instead of a card picker ----------
sub('''c.el.hidden = !!CST.hide[c.id]; });''', '''c.el.hidden = CMODE[c.id] !== MODE; });''')
sub('''  f.textContent = shown.some(c => !CST.open[c.id]) ? "Open all" : "Close all";
}''', '''  f.textContent = shown.some(c => !CST.open[c.id]) ? "Open all" : "Close all";
  modeSync();
}''')
sub('''function openCard(id){ if (!CST.hide[id] && CST.open[id]) return; CST.hide[id] = false; CST.open[id] = true; cardsApply(); cSave(); }''',
    '''function openCard(id){   // a card from the other section brings its section forward; a lead source folds the others
  if (PAGE !== "builders" && CMODE[id] && CMODE[id] !== MODE) { MODE = CMODE[id]; try { localStorage.setItem("kc-mode", MODE); } catch(e) {} }
  if (CMODE[id] === "leads") CARDS.forEach(c => { if (c.id !== id && CMODE[c.id] === "leads") CST.open[c.id] = false; });
  CST.hide[id] = false; CST.open[id] = true; cardsApply(); cSave(); }''')

BLOCK = r'''// ---------- navigation (UI upgrade, phase 2): two sections, one search box, the layers behind a button ----------
// Deals: Today and My deals. Find leads: Find properties, Target list, Saved homes (Zillow), Drive for dollars (one open at a time).
// The builder research is its own page (builders.html) and shows only its filters.
const CMODE = {todayBox: "deals", myBox: "deals", findBox: "leads", tgBox: "leads", favBox: "leads", d4dBox: "leads", siteBox: "builders"};
let MODE = "deals";
if (PAGE === "builders") MODE = "builders"; else { try { MODE = localStorage.getItem("kc-mode") === "leads" ? "leads" : "deals"; } catch(e) {} }
let MODERENDER = false;
function modeSync(){
  document.querySelector(".rail").dataset.mode = MODE;
  document.querySelectorAll("#modeBar [data-mode]").forEach(b => { const on = b.dataset.mode === MODE; b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; });
  if (PAGE === "builders" || !state.fav || !state.d4d) return;
  const leads = MODE === "leads", fl = leads && !!CST.open.favBox, dl = leads && !!CST.open.d4dBox && !fl;   // an open lead source shows its list under the cards
  if (state.fav.list !== fl || state.d4d.list !== dl) {
    state.fav.list = fl; state.d4d.list = dl; document.getElementById("favList").checked = fl; document.getElementById("d4dList").checked = dl;
    if (!MODERENDER) { MODERENDER = true; queueMicrotask(() => { MODERENDER = false; render(); }); }
  }
}
function setMode(m){
  if (PAGE === "builders") return;
  MODE = m; try { localStorage.setItem("kc-mode", m); } catch(e) {}
  if (m === "leads") leadsOne();
  cardsApply(); const f = document.querySelector(".filters"); if (f) f.scrollTop = 0;
}
function leadsOne(){   // at most one lead source open; the target list when none is
  const open = ["findBox", "tgBox", "favBox", "d4dBox"].filter(id => CST.open[id]);
  open.slice(1).forEach(id => { CST.open[id] = false; }); if (!open.length) CST.open.tgBox = true;
}
document.getElementById("modeBar").addEventListener("click", e => { const b = e.target.closest("[data-mode]"); if (b) setMode(b.dataset.mode); });
document.getElementById("modeBar").addEventListener("keydown", e => {
  if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return; e.preventDefault();
  const m = MODE === "deals" ? "leads" : "deals"; setMode(m); document.querySelector(`#modeBar [data-mode="${m}"]`).focus(); });
document.addEventListener("click", e => {   // opening a lead source folds the others (the card's own handler then opens it)
  const hd = e.target.closest(".cardhd"); if (!hd || PAGE === "builders") return;
  const c = CARDS.find(x => x.btn === hd); if (c && !CST.open[c.id] && CMODE[c.id] === "leads") CARDS.forEach(o => { if (o !== c && CMODE[o.id] === "leads") CST.open[o.id] = false; });
}, true);
{ const T = document.getElementById("pgTitle"), L = document.getElementById("pgLink"), q = document.getElementById("q");
  if (PAGE === "builders") { T.textContent = "Builder research"; L.textContent = "← Deal map"; L.href = "index.html"; L.title = "Back to the Deal Map"; document.title = "King County Builder Research";
    q.placeholder = "Any King County address (e.g. 15308 5th Ave NE), builder, permit #…"; }
  else { T.textContent = "King County Deal Map"; document.title = "King County Deal Map"; } }
{ const lb = document.getElementById("layerBtn"), lbox = document.getElementById("layerBox");   // the layer boxes stay closed until asked for
  lb.addEventListener("click", () => { const on = lbox.classList.toggle("open"); lb.setAttribute("aria-expanded", on); lb.textContent = on ? "Hide layers" : "Layers"; }); }
// one search box: an address opens the property, anything else is read as plain words by Find properties
function searchAsFind(text){ openCard("findBox"); document.getElementById("findQ").value = text; doFind(); }
// a saved Zillow home that becomes a deal carries Zillow as its lead source (the saved homes have no parcel number: match by location, about 40 m)
function favNear(pin){ const f = pinInfo(pin); return !!(f && f.y != null && FAV.some(v => v.lat != null && Math.abs(v.lat - f.y) < .0004 && Math.abs(v.lng - f.x) < .0006)); }
'''
sub('''// ---------- sidebar cards: each header folds its card open/closed; the "Cards" chips show or hide whole cards ----------''',
    BLOCK + '''// ---------- sidebar cards: each header folds its card open/closed ----------''')

# ---------- the pieces that change with the page ----------
sub('''  const t = todayStr(), src = TG.byPin.has(pin) ? "target" : D4D.some(x => x.pin === pin) ? "d4d" : "";''',
    '''  const t = todayStr(), src = TG.byPin.has(pin) ? "target" : D4D.some(x => x.pin === pin) ? "d4d" : favNear(pin) ? "zillow" : "";''')
sub('''document.getElementById("q").addEventListener("keydown", e => { if (e.key !== "Enter") return; const h = showHits(e.target.value); if (h.length) { e.preventDefault(); openMatch(h[0]); } });''',
    '''document.getElementById("q").addEventListener("keydown", e => { if (e.key !== "Enter") return; const v = e.target.value, h = showHits(v);
  if (h.length) { e.preventDefault(); openMatch(h[0]); }
  else if (PAGE !== "builders" && v.trim().length >= 3 && !/^\\s*\\d+\\s+\\S/.test(v)) { e.preventDefault(); searchAsFind(v.trim()); } });''')
sub('''  document.getElementById("todayCount").textContent = MY.mode === "loading" ? "" : due.length ? `${due.length} due` : "";''',
    '''  document.getElementById("todayCount").textContent = MY.mode === "loading" ? "" : due.length ? `${due.length} due` : "";
  { const md = document.getElementById("mDeals"); if (md) md.textContent = MY.mode === "loading" || !due.length ? "" : due.length; }''')
sub('''  document.getElementById("list").innerHTML = listed.length ? srt.slice(0, LIM).map(p => {''',
    '''  document.getElementById("list").innerHTML = PAGE !== "builders" ? "" : listed.length ? srt.slice(0, LIM).map(p => {''')
sub('''function buildLegend(){
''', '''function buildLegend(){
  if (PAGE !== "builders") { document.getElementById("legend").innerHTML = TGT.map(([t, c]) => `<div><i class="tgd" style="background:var(${c})"></i>${esc(t)}</div>`).join("")
    + `<div><i class="dmk gN" style="width:14px;height:14px;font-size:9px">★</i>Your saved deal</div><div><i class="fav FS" style="border-radius:2px"></i>Saved · for sale</div><div><i class="fav RS" style="border-radius:2px"></i>Saved · recently sold</div><div><i class="fav OM" style="border-radius:2px"></i>Saved · off-market</div>`; return; }
''')
sub('''if (CST.open.todayBox === undefined) CST.open.todayBox = true;   // the Today card starts open''',
    '''if (CST.open.todayBox === undefined) CST.open.todayBox = true;   // the Today card starts open
if (PAGE !== "builders") { if (CST.open.myBox === undefined) CST.open.myBox = true; if (MODE === "leads") leadsOne(); }   // Deals shows both of its cards; Find leads keeps one source open
if (PAGE === "builders") CST.open.siteBox = true;   // the builder filters are the only card there''')
sub('''drawBase(); buildLegend(); render(); zoomLayers();''', '''drawBase(); buildLegend(); render(); zoomLayers();
if (PAGE === "builders") ["lyFav", "lyD4D", "lyDeals", "lyTargets", "lyFind"].forEach(id => { const c = document.getElementById(id); if (c && c.checked) { c.checked = false; c.dispatchEvent(new Event("change", {bubbles: true})); } });   // the deal layers are not drawn on the builder page''')
open(p, "w", encoding="utf-8").write(s)
print("patched", p)

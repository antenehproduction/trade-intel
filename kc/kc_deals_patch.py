"""Writes kc/deals_patch.json: free-hand area, select without zooming, my deals and not-interested list (apply after county_patch.json).
  python kc/kc_deals_patch.py <page with fav + d4d + county patches applied>
  python kc/kc_apply_patch.py <page> kc/deals_patch.json
Adds:
- "Draw area" on the map: drag a shape; every "Find properties" search is limited to the drawn shapes (chip removes them).
- Picking a property (result, marker, saved home, address) no longer zooms; the map only pans when the pick is off screen.
  The jurisdiction menu no longer flies the map either. "Zoom to ..." buttons still zoom.
- Every property card: "Save as deal" (deal grade A-D, strategy tags such as BRRRR, seller financing, subject-to, no money
  down, lot split; a note) and "Not interested" (with a reason). Rejected parcels drop out of every search; a find row has a
  one-click reject. A "My deals & not interested" box lists both, filters by grade and tag, and downloads a CSV.
- Lists are private to each viewer, kept with the artifact (`db` + `user` capabilities, under data/users/<id>/, 16 bucket
  documents) and fall back to this browser's storage when the page runs outside claude.ai.
- The search understands "my saved deals", "grade A or B", "BRRRR / seller financing" tags on saved deals, "rejected",
  "including rejected"; creative-finance words without "saved" mean long-term owners (no sale in 20 years)."""
import json, sys

page = open(sys.argv[1], encoding="utf-8").read().split("\n")


def line(prefix):
    hits = [l for l in page if l.startswith(prefix)]
    assert len(hits) == 1, (prefix, len(hits))
    return hits[0]


def swap(prefix, old, new):
    """replace one exact line, changing `old` to `new` inside it"""
    l = line(prefix); assert old in l, (prefix, old)
    return {"replace": [l], "lines": [l.replace(old, new)]}


RM = 'map.flyTo('

CSS = r"""/* free-hand area, my deals & not interested */
:root{--g-a:#1a7f37;--g-b:#2f6fd0;--g-c:#a8650a;--g-d:#6b7280}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--g-a:#2f9e55;--g-b:#4d84e0;--g-c:#c27d14;--g-d:#7c8594}}
:root[data-theme="dark"]{--g-a:#2f9e55;--g-b:#4d84e0;--g-c:#c27d14;--g-d:#7c8594}
.drawctl{display:flex;flex-direction:column;background:var(--panel)}
.drawctl button{font:600 12px/1.2 var(--f-body);color:var(--ink);background:var(--panel);border:0;border-bottom:1px solid var(--line);padding:7px 10px;cursor:pointer;text-align:left;white-space:nowrap}
.drawctl button:last-child{border-bottom:0}
.drawctl button:hover{background:var(--chip)}
.drawctl button.on{background:var(--accent);color:#fff}
.drawov{position:absolute;inset:0;z-index:650;cursor:crosshair;touch-action:none}
.drawov svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.drawov polyline{fill:none;stroke:var(--accent);stroke-width:3;stroke-linejoin:round;stroke-linecap:round}
.drawtip{position:absolute;top:10px;left:50%;transform:translateX(-50%);background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:999px;padding:5px 12px;font:12px var(--f-body);pointer-events:none;white-space:nowrap}
.frow{display:flex;align-items:stretch;border-bottom:1px solid var(--line)}
.frow .item{flex:1;min-width:0;border-bottom:0}
.frej{background:none;border:0;border-left:1px solid var(--line);color:var(--muted);cursor:pointer;font:inherit;font-size:13px;padding:0 11px}
.frej:hover{color:var(--ink);background:var(--chip)}
.dealbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 10px;font-size:13px}
.dbtn{font:600 13px/1.2 var(--f-body);border:1px solid var(--line);background:var(--panel);color:var(--ink);border-radius:6px;padding:6px 11px;cursor:pointer}
.dbtn:hover{border-color:var(--muted)}
.dealbar.rejd{color:var(--muted)}
.dealbar select{font:inherit;font-size:12px;color:var(--ink);background:var(--panel);border:1px solid var(--line);border-radius:5px;padding:2px 4px}
.gpill{display:inline-grid;place-items:center;min-width:20px;height:20px;padding:0 3px;box-sizing:border-box;border-radius:5px;font:700 12px/1 var(--f-body);color:#fff;background:var(--g-d);vertical-align:1px}
.gA{background:var(--g-a)}.gB{background:var(--g-b)}.gC{background:var(--g-c)}.gD{background:var(--g-d)}.gN{background:var(--muted)}
.dealform{border:1px solid var(--line);border-radius:8px;padding:10px;margin:0 0 12px;display:grid;gap:8px}
.gradeset,.tagset{display:flex;gap:6px;flex-wrap:wrap}
.gradeset button,.tagset button{font:12px/1.2 var(--f-body);border:1px solid var(--line);background:var(--panel);color:var(--ink);border-radius:999px;padding:4px 10px;cursor:pointer}
.gradeset button[aria-pressed="true"],.tagset button[aria-pressed="true"]{background:var(--accent);border-color:var(--accent);color:#fff}
.tagset button.sug::after{content:" \2022";color:var(--accent)}
.tagset button.sug[aria-pressed="true"]::after{color:#fff}
.dealform textarea{font:inherit;color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:6px 8px;width:100%;box-sizing:border-box;resize:vertical}
.dmk{display:grid;place-items:center;width:18px;height:18px;border-radius:5px;color:#fff;font:700 11px/1 var(--f-body);border:2px solid #fff;box-sizing:border-box;box-shadow:0 1px 3px rgba(0,0,0,.45)}
.mylist{max-height:38vh}
.mylist .sub b{font-weight:600;color:var(--ink)}"""

HTML = r"""        <div class="favbox" id="myBox">
          <div class="row"><span class="label">My deals &amp; not interested <span class="n" id="myCount"></span></span><button type="button" class="linkbtn" id="myFind">Show as search</button></div>
          <div class="chips" id="myTabs"></div>
          <div class="chips" id="myFilt"></div>
          <p class="note" id="myNote">Loading your lists…</p>
          <div class="findlist mylist" id="myList" role="list"></div>
          <div class="findacts"><button type="button" class="linkbtn" id="myCsv" hidden>Download CSV</button></div>
        </div>"""

JS = r"""// ---------- free-hand area, my deals & not-interested list, selecting without zooming ----------
// Picking something never changes the zoom (zooming redraws thousands of lot lines); the map only pans when the pick is off screen.
function goTo(lat, lng){
  if (lat == null || lng == null) return;
  if (!map.getBounds().pad(-.12).contains([lat, lng])) map.panTo([lat, lng], {animate: false});
}

// --- free-hand area: drag on the map to draw a shape; every search is limited to the drawn shapes ---
const AREA = {rings: [], layer: L.layerGroup().addTo(map), ov: null};
function inPoly(lat, lng, ring){
  let c = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [yi, xi] = ring[i], [yj, xj] = ring[j];
    if ((yi > lat) !== (yj > lat) && lng < (xj - xi) * (lat - yi) / (yj - yi) + xi) c = !c;
  }
  return c;
}
function areaTest(rings){
  const bb = rings.map(r => r.reduce((b, [y, x]) => [Math.min(b[0], y), Math.min(b[1], x), Math.max(b[2], y), Math.max(b[3], x)], [90, 180, -90, -180]));
  return (lat, lng) => rings.some((r, k) => lat >= bb[k][0] && lat <= bb[k][2] && lng >= bb[k][1] && lng <= bb[k][3] && inPoly(lat, lng, r));
}
const DrawCtl = L.Control.extend({options: {position: "topleft"}, onAdd(){
  const d = L.DomUtil.create("div", "leaflet-bar drawctl");
  d.innerHTML = `<button type="button" id="drawGo" title="Drag on the map to outline the area you want">✎ Draw area</button><button type="button" id="drawClear" hidden>✕ Clear area</button>`;
  L.DomEvent.disableClickPropagation(d); L.DomEvent.disableScrollPropagation(d); return d; }});
new DrawCtl().addTo(map);
function drawAreas(){
  AREA.layer.clearLayers();
  AREA.rings.forEach(r => L.polygon(r, {color: css("--accent"), weight: 2, dashArray: "6 4", fillOpacity: .05, interactive: false}).addTo(AREA.layer));
  document.getElementById("drawClear").hidden = !AREA.rings.length;
  document.getElementById("drawClear").textContent = AREA.rings.length > 1 ? `✕ Clear ${AREA.rings.length} areas` : "✕ Clear area";
}
function endDraw(){
  if (AREA.ov) { AREA.ov.remove(); AREA.ov = null; }
  document.getElementById("drawGo").classList.remove("on"); document.getElementById("drawGo").textContent = "✎ Draw area";
}
function startDraw(){
  if (AREA.ov) return endDraw();
  const box = map.getContainer(), ov = document.createElement("div");
  ov.className = "drawov";
  ov.innerHTML = `<svg aria-hidden="true"><polyline points=""/></svg><div class="drawtip">${AREA.rings.length ? "Drag to add another area" : "Drag to outline the area"} · Esc cancels</div>`;
  box.appendChild(ov); AREA.ov = ov;
  const g = document.getElementById("drawGo"); g.classList.add("on"); g.textContent = "Cancel drawing";
  const pl = ov.querySelector("polyline"); let pts = null;
  const xy = e => { const r = box.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  ov.addEventListener("pointerdown", e => { e.preventDefault(); try { ov.setPointerCapture(e.pointerId); } catch(_) {} pts = [xy(e)]; });
  ov.addEventListener("pointermove", e => { if (!pts) return; const p = xy(e), q = pts[pts.length - 1];
    if (Math.hypot(p[0] - q[0], p[1] - q[1]) < 4) return; pts.push(p); pl.setAttribute("points", pts.map(v => v.join(",")).join(" ")); });
  ov.addEventListener("pointerup", () => {
    const p = pts; pts = null; if (!p) return; endDraw();
    if (p.length < 3) return;
    const step = Math.ceil(p.length / 300);  // keep shapes light
    const ring = p.filter((_, k) => k % step === 0).map(v => { const ll = map.containerPointToLatLng(v); return [+ll.lat.toFixed(6), +ll.lng.toFixed(6)]; });
    AREA.rings.push(ring); drawAreas(); applyArea();
  });
  ov.addEventListener("pointercancel", endDraw);
  ov.addEventListener("wheel", e => { e.preventDefault(); map.setZoomAround(map.mouseEventToContainerPoint(e), map.getZoom() + (e.deltaY < 0 ? 1 : -1)); }, {passive: false});
}
async function applyArea(){
  const F = FIND.F ? {...FIND.F} : {};
  try { await ensureIndex(); } catch(e) { fnote(`The parcel index could not be loaded (${esc(e.message || e)}). Reload the page to try again.`, true); return; }
  FIND.left = []; await showFind(F);
}
function clearAreas(){ AREA.rings = []; drawAreas(); }
document.getElementById("drawGo").addEventListener("click", startDraw);
document.getElementById("drawClear").addEventListener("click", () => {
  clearAreas(); if (!FIND.F) return; delete FIND.F.areas;
  if (Object.keys(FIND.F).length) showFind(FIND.F); else document.getElementById("findClear").click(); });
document.addEventListener("keydown", e => { if (e.key === "Escape" && AREA.ov) endDraw(); });

// --- my lists: saved deals (grade + strategy tags + note) and not interested (reason) ---
// Private to each viewer: artifact db under data/users/<id>/ in 16 bucket documents {p: {pin: entry}}; this browser's storage when
// the page runs outside claude.ai. Entry: {s: "d" deal | "r" not interested, g grade, tg tags, n note, w reason, a address, c city, y lat, x lng, t ms}
const DGRADES = {A: "Strong: underwrite now", B: "Good with work", C: "Marginal", D: "Long shot"};
const DTAGS = {brrrr: "BRRRR", flip: "Fix & flip", hold: "Buy & hold", hack: "House hack", build: "New build / spec", teardown: "Teardown rebuild",
  split: "Lot split / short plat", middle: "Middle housing", adu: "ADU / DADU", assemble: "Assemblage", seller: "Seller financing",
  subto: "Subject-to", nomoney: "No money down", lease: "Lease option", wholesale: "Wholesale"};
const TAGWORDS = {brrrr: /\bbrrrr\b/, flip: /\bfix[- ]?(?:and|&|n)[- ]?flip\w*|\bflips?\b/, hold: /\bbuy[- ]?(?:and|&|n)[- ]?hold\b|\brentals?\b/,
  hack: /\bhouse[- ]?hack\w*/, build: /\bnew[- ]builds?\b|\bspec(?:[- ]homes?|[- ]builds?)?\b|\bnew construction\b/, teardown: /\btear[- ]?downs?\b|\bscrapers?\b/,
  split: /\blot[- ]?splits?\b|\bshort[- ]?plat\w*|\bsubdivi\w*/, middle: /\bmiddle[- ]housing\b/, adu: /\bd?adus?\b/, assemble: /\bassembl\w*/,
  seller: /\b(?:seller|owner)[- ]financ\w*|\bseller[- ]carry\w*/, subto: /\bsub(?:ject)?[- ]?to\b/, nomoney: /\bno[- ]money[- ]down\b|\bzero[- ]down\b/,
  lease: /\blease[- ]options?\b|\brent[- ]to[- ]own\b/, wholesale: /\bwholesal\w*/};
const REJWHY = {"": "No reason", price: "Price / numbers", location: "Location", site: "Lot, slope or access", zoning: "Zoning", condition: "Condition", owner: "Owner won't sell", other: "Other"};
const MY = {m: new Map(), pend: new Map(), undone: new Set(), col: null, mode: "loading", tab: "deal", g: new Set(), t: new Set(), edit: null, draft: null, busy: {}, dirty: {}};
const DINFO = new Map();   // pin -> {a, c, y, x, sug} for cards on screen
const MYKEY = "kc-my-lists-v1";
const bucketOf = pin => { let h = 0; for (const ch of String(pin)) h = (h * 31 + ch.charCodeAt(0)) % 16; return "b" + String(h).padStart(2, "0"); };
const isRej = pin => { const e = MY.m.get(pin); return !!(e && e.s === "r"); };
function myLocal(){
  MY.mode = "local";
  try { const o = JSON.parse(localStorage.getItem(MYKEY) || "{}"); MY.m = new Map(Object.entries(o)); } catch(e) { MY.m = new Map(); }
  myChanged();
}
(async () => {
  const [db, user] = await Promise.all([claudeUse("db"), claudeUse("user")]);
  const uid = user ? await Promise.resolve(user.id()).catch(() => null) : null;
  if (!db || !uid) return myLocal();
  try { MY.col = db.collection("data/users/" + uid); } catch(e) { return myLocal(); }
  MY.col.onSnapshot(snap => {
    const m = new Map(); snap.docs.forEach(d => Object.entries((d.data() || {}).p || {}).forEach(([pin, e]) => m.set(pin, e)));
    MY.pend.forEach((e, pin) => e ? m.set(pin, e) : m.delete(pin));  // changes not yet written stay on top
    MY.m = m; MY.mode = "db"; myChanged();
  }, () => { MY.col = null; myLocal(); });
})();
async function myWrite(b){
  // one write at a time per bucket document; a change made meanwhile is written right after
  if (MY.busy[b]) { MY.dirty[b] = true; return; }
  MY.busy[b] = true;
  try {
    do {
      MY.dirty[b] = false;
      const sent = [...MY.pend].filter(([pin]) => bucketOf(pin) === b), p = {};
      MY.m.forEach((e, pin) => { if (bucketOf(pin) === b) p[pin] = e; });
      await MY.col.doc(b).set({p});
      sent.forEach(([pin, e]) => { if (MY.pend.get(pin) === e) MY.pend.delete(pin); });
    } while (MY.dirty[b]);
  } catch(e) {
    document.getElementById("myNote").innerHTML = e && e.code === "quota_exceeded" ? "Your lists are full. Remove some not-interested entries, then try again." :
      `That change could not be saved (${esc((e && (e.message || e.code)) || e)}). It will stay until you reload.`;
  } finally { MY.busy[b] = false; }
}
function myPut(pin, e){
  if (!(e && e.s === "r") && isRej(pin)) MY.undone.add(pin);  // a rejection undone: its result row comes back
  if (e) MY.m.set(pin, e); else MY.m.delete(pin);
  if (MY.mode === "db") { MY.pend.set(pin, e || null); myWrite(bucketOf(pin)); }
  else { try { localStorage.setItem(MYKEY, JSON.stringify(Object.fromEntries(MY.m))); } catch(_) {} }
  myChanged();
}
function pinInfo(pin){
  if (DINFO.has(pin)) return DINFO.get(pin);
  const ix = CIXOBJ, i = ix ? ix.byPin().get(pin) : undefined;
  return i == null ? {} : {a: ix.a[i] || "", c: ix.W[ix.ct[i]] || "", y: ix.y[i] / 1e5, x: ix.x[i] / 1e5};
}
function myReject(pin, why){ const f = pinInfo(pin), o = MY.m.get(pin);
  myPut(pin, {s: "r", w: why || "", a: f.a || (o && o.a) || "", c: f.c || (o && o.c) || "", y: f.y ?? (o && o.y), x: f.x ?? (o && o.x), t: Date.now()}); }
function dealSuggest(pin, lastSale){
  const s = new Set(), ix = CIXOBJ, i = ix ? ix.byPin().get(pin) : undefined, cats = i != null ? catsOf(ix, i) : [];
  if (cats.includes("VL")) s.add("build");
  if (cats.includes("TD")) { s.add("teardown"); s.add("build"); }
  if (cats.includes("LS")) { s.add("split"); s.add("middle"); s.add("adu"); }
  if (cats.includes("FX")) { s.add("brrrr"); s.add("flip"); }
  const yr = lastSale && String(lastSale.d || "").match(/(?:19|20)\d\d/);
  if (!lastSale || (yr && THISYR - +yr[0] >= 15)) { s.add("seller"); s.add("subto"); }  // long-held: often free and clear, open to terms
  return [...s];
}
// the bar at the top of every property card
function dealBar(pin, info){ DINFO.set(pin, info); return `<div class="dealwrap" data-dpin="${esc(pin)}">${dealInner(pin)}</div>`; }
function dealInner(pin){
  const e = MY.m.get(pin), info = DINFO.get(pin) || {};
  if (MY.edit === pin) {
    const d = MY.draft, sug = new Set(info.sug || []);
    return `<div class="dealform" role="group" aria-label="Save as deal">
      <div><span class="label">Deal grade</span><div class="gradeset">${Object.entries(DGRADES).map(([g, t]) => `<button type="button" data-dact="grade" data-v="${g}" aria-pressed="${d.g === g}" title="${esc(t)}"><b>${g}</b> ${esc(t)}</button>`).join("")}</div></div>
      <div><span class="label">Strategy</span>${sug.size ? ` <span class="note">• suggested from county data</span>` : ""}<div class="tagset">${Object.entries(DTAGS).map(([k, t]) => `<button type="button" data-dact="tag" data-v="${k}" aria-pressed="${d.tg.includes(k)}" class="${sug.has(k) ? "sug" : ""}">${esc(t)}</button>`).join("")}</div></div>
      <textarea rows="2" data-dact="note" placeholder="Notes: numbers, seller situation, next step" aria-label="Deal notes">${esc(d.n || "")}</textarea>
      <div class="findacts"><button type="button" class="findbtn" data-dact="save">Save deal</button><button type="button" class="linkbtn" data-dact="cancel">Cancel</button>${e && e.s === "d" ? `<button type="button" class="linkbtn" data-dact="remove">Remove from deals</button>` : ""}</div></div>`;
  }
  if (e && e.s === "r") return `<div class="dealbar rejd"><span>✕ Not interested · left out of searches</span>
    <select data-dact="why" aria-label="Reason">${Object.entries(REJWHY).map(([k, t]) => `<option value="${k}"${(e.w || "") === k ? " selected" : ""}>${esc(t)}</option>`).join("")}</select>
    <button type="button" class="linkbtn" data-dact="undo">Undo</button></div>`;
  if (e && e.s === "d") return `<div class="dealbar"><span class="gpill g${e.g || "N"}" title="${esc(DGRADES[e.g] || "Not graded")}">${e.g || "★"}</span>
    <span>Saved deal${(e.tg || []).length ? " · " + esc(e.tg.map(t => DTAGS[t] || t).join(", ")) : ""}</span><button type="button" class="linkbtn" data-dact="open">Edit</button></div>${e.n ? `<p class="note" style="margin:-4px 0 10px">${esc(e.n)}</p>` : ""}`;
  return `<div class="dealbar"><button type="button" class="dbtn" data-dact="open">☆ Save as deal</button><button type="button" class="dbtn" data-dact="rej">✕ Not interested</button></div>`;
}
function refreshBars(){ document.querySelectorAll(".dealwrap").forEach(w => { w.innerHTML = dealInner(w.dataset.dpin); }); }
document.addEventListener("click", ev => {
  const b = ev.target.closest(".dealwrap [data-dact]"); if (!b || b.tagName === "SELECT" || b.tagName === "TEXTAREA") return;
  const pin = b.closest(".dealwrap").dataset.dpin, e = MY.m.get(pin), act = b.dataset.dact;
  if (act === "open") { MY.edit = pin; MY.draft = e && e.s === "d" ? {g: e.g || "", tg: [...(e.tg || [])], n: e.n || ""} : {g: "", tg: [...((DINFO.get(pin) || {}).sug || [])], n: ""}; refreshBars(); return; }
  if (act === "grade") { MY.draft.g = MY.draft.g === b.dataset.v ? "" : b.dataset.v; refreshBars(); return; }
  if (act === "tag") { const k = b.dataset.v, t = MY.draft.tg; MY.draft.tg = t.includes(k) ? t.filter(x => x !== k) : [...t, k]; refreshBars(); return; }
  if (act === "cancel") { MY.edit = MY.draft = null; refreshBars(); return; }
  if (act === "save") { const f = pinInfo(pin), d = MY.draft; MY.edit = MY.draft = null;
    myPut(pin, {s: "d", g: d.g, tg: d.tg, n: (d.n || "").slice(0, 2000), a: f.a || "", c: f.c || "", y: f.y, x: f.x, t: Date.now()}); return; }
  if (act === "remove" || act === "undo") { MY.edit = MY.draft = null; myPut(pin, null); return; }
  if (act === "rej") { myReject(pin, ""); return; }
});
document.addEventListener("input", ev => { const t = ev.target; if (t.matches && t.matches(".dealwrap textarea[data-dact=note]") && MY.draft) MY.draft.n = t.value; });
document.addEventListener("change", ev => { const t = ev.target; if (!t.matches || !t.matches(".dealwrap select[data-dact=why]")) return;
  const pin = t.closest(".dealwrap").dataset.dpin, e = MY.m.get(pin); if (e) myPut(pin, {...e, w: t.value}); });

// map markers for saved deals
const dealLayer = L.layerGroup().addTo(map);
function drawDeals(){
  dealLayer.clearLayers(); if (!document.getElementById("lyDeals").checked) return;
  MY.m.forEach((e, pin) => { if (e.s !== "d" || e.y == null) return;
    const m = L.marker([e.y, e.x], {icon: L.divIcon({className: "cmark", html: `<i class="dmk g${e.g || "N"}">${e.g || "★"}</i>`, iconSize: [18, 18], iconAnchor: [9, 9]}),
      keyboard: false, title: `${e.a || pin}${e.g ? " · grade " + e.g : ""}`, zIndexOffset: 500});
    m.on("click", () => { goTo(e.y, e.x); openParcel(pin, e.y, e.x, e.a); }); dealLayer.addLayer(m); });
}
document.getElementById("lyDeals").addEventListener("change", drawDeals);

// the "My deals & not interested" box
function myRows(){
  const rows = [...MY.m.entries()].filter(([, e]) => MY.tab === "deal" ? e.s === "d" : e.s === "r");
  if (MY.tab === "deal") return rows.filter(([, e]) => (!MY.g.size || MY.g.has(e.g || "")) && (!MY.t.size || (e.tg || []).some(t => MY.t.has(t))))
    .sort((a, b) => ((a[1].g || "Z").localeCompare(b[1].g || "Z")) || (b[1].t - a[1].t));
  return rows.sort((a, b) => b[1].t - a[1].t);
}
function renderMy(){
  const all = [...MY.m.values()], nd = all.filter(e => e.s === "d").length, nr = all.length - nd;
  document.getElementById("myCount").textContent = MY.mode === "loading" ? "" : `${nd} saved · ${nr} not interested`;
  document.getElementById("myTabs").innerHTML = `<button class="chip" data-mytab="deal" aria-pressed="${MY.tab === "deal"}">★ Saved deals <span class="n">${nd}</span></button><button class="chip" data-mytab="rej" aria-pressed="${MY.tab === "rej"}">✕ Not interested <span class="n">${nr}</span></button>`;
  const gc = {}, tc = {}; all.filter(e => e.s === "d").forEach(e => { gc[e.g || ""] = (gc[e.g || ""] || 0) + 1; (e.tg || []).forEach(t => tc[t] = (tc[t] || 0) + 1); });
  document.getElementById("myFilt").innerHTML = MY.tab !== "deal" || !nd ? "" :
    [...["A", "B", "C", "D", ""].filter(g => gc[g]).map(g => `<button class="chip" data-myg="${g}" aria-pressed="${!MY.g.size || MY.g.has(g)}"><span class="gpill g${g || "N"}">${g || "★"}</span><span class="n">${gc[g]}</span></button>`),
     ...Object.keys(DTAGS).filter(t => tc[t]).map(t => `<button class="chip" data-myt="${t}" aria-pressed="${!MY.t.size || MY.t.has(t)}">${esc(DTAGS[t])} <span class="n">${tc[t]}</span></button>`)].join("");
  const rows = myRows();
  document.getElementById("myNote").innerHTML = MY.mode === "loading" ? "Loading your lists…" :
    (MY.tab === "deal" ? (nd ? "" : "Open any property and press <b>☆ Save as deal</b> to grade it and tag the strategy (BRRRR, seller financing, lot split…). ") :
      (nr ? "These are left out of every search. Say “including rejected” to see them, or restore one here. " : "Press <b>✕ Not interested</b> on a property card or a search result and it stays out of future searches. ")) +
    (MY.mode === "db" ? "Private to you; kept with this map across visits and devices." : "Kept in this browser only (the page is not running inside claude.ai).");
  document.getElementById("myCsv").hidden = !rows.length;
  document.getElementById("myFind").hidden = !nd;
  document.getElementById("myList").innerHTML = rows.slice(0, 400).map(([pin, e]) => `<div class="frow" role="listitem"><button type="button" class="item" data-mypin="${esc(pin)}">
      ${e.s === "d" ? `<span class="gpill g${e.g || "N"}">${e.g || "★"}</span>` : `<span class="dd RV"></span>`}
      <span><span class="addr">${esc(e.a || "Parcel " + pin)}</span> <span class="sub">${esc(e.c || "")}</span><br>
      <span class="sub">${e.s === "d" ? esc((e.tg || []).map(t => DTAGS[t] || t).join(" · ") || "No strategy tagged") + (e.n ? ` — ${esc(e.n.slice(0, 90))}${e.n.length > 90 ? "…" : ""}` : "") : esc(REJWHY[e.w || ""])}</span></span>
      <span class="yr">${new Date(e.t).toLocaleDateString("en-US", {month: "short", day: "numeric"})}</span></button>
      ${e.s === "r" ? `<button type="button" class="frej" data-myundo="${esc(pin)}" title="Restore" aria-label="Restore ${esc(e.a || pin)}">↺</button>` : ""}</div>`).join("");
}
function myChanged(){
  renderMy(); refreshBars(); drawDeals();
  // results on screen: newly rejected parcels are set aside, and come back in their place when the rejection is undone
  // (keep the list where it was scrolled)
  const R = FIND.res, undone = MY.undone; MY.undone = new Set();
  if (R && FIND.F && !FIND.F.rejected && !FIND.F.includeRejected && CIXOBJ) {
    const ix = CIXOBJ, rj = o => isRej(ix.pin[o.i]);
    if (!R.gone) { R.gone = []; R.rows.forEach((o, k) => o.r = k); }
    const out = R.rows.filter(rj), back = R.gone.filter(o => !rj(o));
    // a parcel rejected before this search was run is not in the results at all: run the search again to bring it back
    const missing = [...undone].some(pin => !isRej(pin) && !back.some(o => ix.pin[o.i] === pin) && !R.rows.some(o => ix.pin[o.i] === pin));
    if (missing && R.rejN) { showFind(FIND.F); return; }
    if (out.length || back.length) {
      const list = document.getElementById("findList"), st = list.scrollTop;
      R.rows = R.rows.filter(o => !rj(o)).concat(back).sort((a, b) => a.r - b.r);
      R.gone = R.gone.filter(rj).concat(out);
      R.total += back.length - out.length; R.rejN = Math.max(0, (R.rejN || 0) + out.length - back.length);
      renderFind(R); list.scrollTop = st;
      fnote(document.getElementById("findNote").innerHTML.replace(/^[\d,]+ parcels match/, `${R.total.toLocaleString("en-US")} parcels match`).replace(/ ?[\d,]+ on your not-interested list left out\.|$/, R.rejN ? ` ${R.rejN.toLocaleString("en-US")} on your not-interested list left out.` : ""));
    }
  }
}
document.getElementById("myTabs").addEventListener("click", e => { const b = e.target.closest("[data-mytab]"); if (b) { MY.tab = b.dataset.mytab; renderMy(); } });
document.getElementById("myFilt").addEventListener("click", e => {
  const g = e.target.closest("[data-myg]"), t = e.target.closest("[data-myt]");
  const tog = (set, k) => { set.has(k) ? set.delete(k) : set.add(k); };
  if (g) tog(MY.g, g.dataset.myg); else if (t) tog(MY.t, t.dataset.myt); else return; renderMy(); });
document.getElementById("myList").addEventListener("click", ev => {
  const u = ev.target.closest("[data-myundo]"); if (u) { myPut(u.dataset.myundo, null); return; }
  const b = ev.target.closest("[data-mypin]"); if (!b) return; const pin = b.dataset.mypin, e = MY.m.get(pin) || {};
  if (e.y != null) goTo(e.y, e.x); openParcel(pin, e.y, e.x, e.a); });
document.getElementById("myFind").addEventListener("click", async () => {
  const F = {saved: true}; if (MY.g.size) F.grades = [...MY.g].filter(Boolean); if (MY.t.size) F.tags = [...MY.t];
  if (F.grades && !F.grades.length) delete F.grades;
  try { await ensureIndex(); } catch(e) { return; }
  document.getElementById("findQ").value = "my saved deals"; FIND.text = "my saved deals"; FIND.left = []; await showFind(F); });
document.getElementById("myCsv").addEventListener("click", async () => {
  const q = v => /[",\n]/.test(String(v ?? "")) ? `"${String(v).replace(/"/g, '""')}"` : (v ?? ""), deal = MY.tab === "deal";
  const head = deal ? ["PIN", "Address", "City", "Deal grade", "Strategies", "Notes", "Saved", "Lat", "Lng", "Assessor"] : ["PIN", "Address", "City", "Reason", "Rejected", "Lat", "Lng", "Assessor"];
  const rows = myRows().map(([pin, e]) => (deal ? [pin, e.a, e.c, e.g, (e.tg || []).map(t => DTAGS[t] || t).join("; "), e.n, new Date(e.t).toISOString().slice(0, 10)]
    : [pin, e.a, e.c, REJWHY[e.w || ""], new Date(e.t).toISOString().slice(0, 10)]).concat([e.y, e.x, `https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr=${pin}`]).map(q).join(","));
  const csv = [head.join(","), ...rows].join("\n"), filename = `king-county-${deal ? "deals" : "not-interested"}-${new Date().toISOString().slice(0, 10)}.csv`;
  const dl = await claudeUse("downloads");
  if (dl) { try { await dl.save({filename, data: csv}); return; } catch(e) { if (e && e.code === "cancelled") return; } }
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], {type: "text/csv"})); a.download = filename; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
});
// one-click "not interested" (or restore) on a search result
document.getElementById("findList").addEventListener("click", ev => { const b = ev.target.closest("[data-frej]"); if (!b || !FIND.res) return;
  const o = FIND.res.rows[+b.dataset.frej], pin = CIXOBJ.pin[o.i];
  if (isRej(pin)) { myPut(pin, null); b.textContent = "✕"; } else myReject(pin, ""); });
renderMy();
"""

PARSE = r"""  // my lists: saved deals (grade, strategy tags) and the not-interested list
  take(/\b(?:including|incl\.?|plus|with)\s+(?:the\s+)?(?:ones\s+i\s+)?(?:rejected|not[- ]interested)(?:\s+ones)?\b/, () => { F.includeRejected = true; });
  take(/\b(?:my\s+)?(?:rejected|rejects|not[- ]interested)(?:\s+(?:list|ones|propert(?:y|ies)|parcels?|lots?|homes?))?\b/, () => { F.rejected = true; });
  take(/\b(?:my\s+)?(?:saved|shortlist(?:ed)?|bookmarked|starred)(?:\s+(?:deals?|propert(?:y|ies)|parcels?|lots?|homes?|list))?\b|\bmy\s+deals?\b/, () => { F.saved = true; });
  take(/\b(?:deal\s+)?grades?\s+([abcd])((?:\s*(?:,|or|and|\/|&)\s*[abcd]\b)*)(?!\w)|\b([abcd])[- ]grade[sd]?\b(?!\s*\d)/, (m, a, rest, b) => {
    F.grades = [...new Set([...(F.grades || []), ...((a ? a + " " + (rest || "") : b).match(/\b[abcd]\b/g) || []).map(x => x.toUpperCase())])]; F.saved = true; });
  if (F.saved) Object.entries(TAGWORDS).forEach(([k, re]) => take(re, () => { F.tags = [...new Set([...(F.tags || []), k])]; }));
  else take(/\b(?:seller|owner)[- ]financ\w*|\bsub(?:ject)?[- ]?to\b|\bno[- ]money[- ]down\b|\bzero[- ]down\b|\bcreative[- ]financ\w*|\bfree (?:and|&) clear\b/, () => {
    if (F.soldBefore == null) F.soldBefore = (new Date().getFullYear() - 20) * 100 + 1; });"""

CHIPS = r"""  if (F.saved) c.push(["saved", "My saved deals"]);
  if (F.grades) c.push(["grades", "Deal grade " + F.grades.join(" or ")]);
  if (F.tags) c.push(["tags", F.tags.map(t => DTAGS[t] || t).join(" or ")]);
  if (F.rejected) c.push(["rejected", "Not-interested list"]);
  if (F.includeRejected) c.push(["includeRejected", "Including not interested"]);
  if (F.areas) c.push(["areas", F.areas.length > 1 ? `Inside ${F.areas.length} drawn areas` : "Inside drawn area"]);"""

LIST_OLD_START = '  list.innerHTML = r.rows.slice(0, 300).map((o, k) => { const i = o.i, v = (ix.lv[i] || 0) + (ix.iv[i] || 0);'
i0 = page.index(LIST_OLD_START)
LIST_OLD = page[i0:i0 + 6]
assert LIST_OLD[-1].endswith('}).join("");'), LIST_OLD[-1]
LIST_NEW = [
    '  list.innerHTML = r.rows.slice(0, 300).map((o, k) => { const i = o.i, v = (ix.lv[i] || 0) + (ix.iv[i] || 0), mine = MY.m.get(ix.pin[i]);',
    '    return `<div class="frow" role="listitem"><button class="item" data-fi="${k}"><span class="dd ${o.cats[0] || "RV"}"></span>',
    '      <span><span class="addr">${mine && mine.s === "d" ? `<span class="gpill g${mine.g || "N"}">${mine.g || "★"}</span> ` : ""}${esc(ix.a[i] || "Parcel " + ix.pin[i])}</span> <span class="sub">${esc(ix.W[ix.ct[i]] || "Unincorporated")}${ix.W[ix.z[i]] ? " · " + esc(ix.W[ix.z[i]]) : ""}</span><br>',
    LIST_OLD[3], LIST_OLD[4],
    '      <span class="yr">${v ? fmtUSD(v) : ""}<br>${ix.sd[i] ? "sold " + ym(ix.sd[i]) : ""}</span></button>',
    '      <button type="button" class="frej" data-frej="${k}" title="${mine && mine.s === "r" ? "Restore" : "Not interested"}" aria-label="${mine && mine.s === "r" ? "Restore" : "Not interested"}: ${esc(ix.a[i] || ix.pin[i])}">${mine && mine.s === "r" ? "↺" : "✕"}</button></div>`; }).join("");',
]
assert LIST_OLD[1].startswith('    return `<button class="item" role="listitem" data-fi="${k}">'), LIST_OLD[1]
assert LIST_OLD[5].startswith('      <span class="yr">'), LIST_OLD[5]

PUB = line("    if (!F.includePublic && ((f & 128) || PUBLIC_USE.test(u))) continue;")

patch = [
    {"after": line(".cmark{background:none;border:0}"), "lines": CSS.split("\n")},
    {"before": line('        <div class="favbox">'), "lines": HTML.split("\n")},
    {"after": line('      <label><input type="checkbox" id="lyD4D" checked>'), "lines": ['      <label><input type="checkbox" id="lyDeals" checked> My saved deals</label>']},
    # no zooming when something is picked
    {"replace": [line("  if (p.kc) { if (fly) map.flyTo([p.lat,p.lng], Math.max(map.getZoom(),17)")], "lines": ["  if (p.kc) { if (fly) goTo(p.lat, p.lng); return selectKC(p); }"]},
    {"replace": [line("  if (fly) map.flyTo([p.lat,p.lng], Math.max(map.getZoom(),18)")], "lines": ["  if (fly) goTo(p.lat, p.lng);"]},
    {"replace": [line('  if (m.kind === "county") { map.flyTo([m.lat, m.lng], 19')], "lines": ['  if (m.kind === "county") { goTo(m.lat, m.lng); openParcel(m.pin, m.lat, m.lng, m.label); return; }']},
    {"replace": [line("  map.flyTo(c, 19, {duration:")], "lines": ["  goTo(c.lat, c.lng);"]},
    {"replace": [line("  if (f.m) { highlight(f); if (fly) map.flyTo([f.lat, f.lng]")], "lines": ["  if (f.m) { highlight(f); if (fly) goTo(f.lat, f.lng); }"]},
    {"replace": [line("  if (fly) map.flyTo([s.lat, s.lng], Math.max(map.getZoom(), 17)")], "lines": ["  if (fly) goTo(s.lat, s.lng);"]},
    {"replace": [line("  map.flyTo([lat, lng], Math.max(map.getZoom(), 18)")], "lines": ["  goTo(lat, lng);"]},
    {"replace": [line("  if (pts_.length) map.flyToBounds(L.latLngBounds(pts_).pad(0.05)")], "lines": ["  /* no auto-zoom when the jurisdiction changes: the map zooms only when you scroll or press a Zoom button */ };"]},
    # deal bar on every property card
    {"replace": ["  el.innerHTML = `", '    <div class="pc-hero">'], "lines": ["  el.innerHTML = `", '    ${dealBar(pin, {a: addr, c: W_(r.j) || "", y: ctx.lat, x: ctx.lng, sug: dealSuggest(pin, lastSale)})}', '    <div class="pc-hero">']},
    # "within N mi" with no address and nothing selected: say so instead of matching the whole county
    {"replace": [line("  } else if (F.near && F.near.mi && state.sel && state.sel.lat) near =")], "lines": [
        line("  } else if (F.near && F.near.mi && state.sel && state.sel.lat) near ="),
        "  if (F.near && !near) return {err: \"“Within ... miles” needs a place: add an address (e.g. within 0.5 mi of 15308 5th Ave NE) or open a property first.\"};"]},
    # search: my lists + drawn areas
    {"replace": [PUB], "lines": [
        "    const mine = MY.m.get(ix.pin[i]), rj = !!(mine && mine.s === \"r\");",
        "    if (F.rejected && !rj) continue;",
        "    if (rj && !F.rejected && !F.includeRejected) { rejN++; continue; }",
        "    if (F.saved && !(mine && mine.s === \"d\" && (!F.grades || F.grades.includes(mine.g)) && (!F.tags || F.tags.some(t => (mine.tg || []).includes(t))))) continue;",
        "    if (!F.includePublic && !F.saved && !F.rejected && ((f & 128) || PUBLIC_USE.test(u))) continue;"]},
    {"replace": [line("  const rng = (v, lo, hi) => (lo == null || (v != null && v >= lo))")], "lines": [
        line("  const rng = (v, lo, hi) => (lo == null || (v != null && v >= lo))"),
        "  const inArea = F.areas && F.areas.length ? areaTest(F.areas) : null; let rejN = 0;"]},
    {"replace": [line("    if (bnd && !bnd.contains([lat, lng])) continue;")], "lines": [
        "    if (bnd && !bnd.contains([lat, lng])) continue;", "    if (inArea && !inArea(lat, lng)) continue;"]},
    swap("  return {rows: F.limit ? out.slice(0, F.limit) : out, total: out.length, sort, near};", "sort, near}", "sort, near, rejN}"),
    {"replace": LIST_OLD, "lines": LIST_NEW},
    {"before": line('  if (F.inView) c.push(["inView", "In map view"]);'), "lines": CHIPS.split("\n")},
    {"replace": [line('  if (k.startsWith("flags.")) { delete F.flags[k.slice(6)]; return; }')], "lines": [
        '  if (k === "areas") clearAreas();', line('  if (k.startsWith("flags.")) { delete F.flags[k.slice(6)]; return; }')]},
    {"after": line("  take(/\\bwithin\\s+([\\d.]+)\\s*(?:mi|miles?)\\b/"), "lines": PARSE.split("\n")},
    {"replace": [line("  FIND.F = F;")], "lines": ["  if (AREA.rings.length) F.areas = AREA.rings; else delete F.areas;", "  FIND.F = F;"]},
    swap("  fnote(`${r.total.toLocaleString(\"en-US\")} parcels match", "Public and tax-exempt parcels are left out unless you ask for them. ${left}",
         "Public and tax-exempt parcels are left out unless you ask for them.${r.rejN ? ` ${r.rejN.toLocaleString(\"en-US\")} on your not-interested list left out.` : \"\"} ${left}"),
    swap(' "inView": bool (only what is on the map now), "includePublic": bool,', ' "includePublic": bool,',
         ' "includePublic": bool, "saved": bool (only the person\'s saved deals), "grades": ["A"|"B"|"C"|"D"] (deal grade of saved deals), "tags": [' +
         ", ".join('"%s"' % k for k in ["brrrr", "flip", "hold", "hack", "build", "teardown", "split", "middle", "adu", "assemble", "seller", "subto", "nomoney", "lease", "wholesale"]) +
         '] (strategy tags on saved deals), "rejected": bool (only the not-interested list), "includeRejected": bool,'),
    swap('      "valMin","valMax","landMin","landMax","impMin","impMax","landShareMin","priceMin","priceMax","soldAfter","soldBefore","flags","inView","includePublic","sort","limit"]);',
         '"includePublic",', '"includePublic","saved","grades","tags","rejected","includeRejected",'),
    {"after": line('Prices the person mentions are usually asking/market prices;'), "lines": [
        'Seller financing / subject-to / no money down / creative-finance words: if the request is about the person\'s saved deals, use "tags"; otherwise they mean long-term owners, so set soldBefore to 20 years ago.']},
    {"before": "function buildLegend(){", "lines": JS.split("\n") + [""]},
]
json.dump(patch, open("kc/deals_patch.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("wrote kc/deals_patch.json", len(patch), "entries,", len(JS.split(chr(10))), "JS lines")

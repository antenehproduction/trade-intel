"""Derive kc_map_template.html (King County) from the Shoreline map_template.html with checked string edits."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
s = open(os.path.join(HERE, "map_template.html"), encoding="utf-8").read()


def sub(a, b, count=1):
    global s
    n = s.count(a)
    assert n == count, (n, a[:80])
    s = s.replace(a, b)


# ---------- head / css ----------
sub("<title>Shoreline Build Map</title>", "<title>King County Build Map</title>")
sub(".ph-Completed{color:var(--ok)}", ".ph-Completed{color:var(--ok)} .ph-Selling{color:var(--c-twn)}")
sub("@media (max-width:760px){", """.gbadge{display:inline-block;min-width:18px;text-align:center;font:700 12px/1 var(--f-mono);padding:3px 5px;border-radius:4px;color:#fff}
.g-A{background:#2e7d32} .g-B{background:#558b2f} .g-C{background:#b26a00} .g-D{background:#c4511a} .g-F{background:#b3261e} .g-none{background:#7a8580}
.more{padding:10px 16px;font-size:12px;color:var(--muted)}
@media (max-width:760px){""")

# ---------- header + filters ----------
sub('<h1>Shoreline Build Map<small>Ground-up residential permits, 2017–2026 · City of Shoreline eTRAKiT</small></h1>',
    '<h1>King County Build Map<small>Ground-up residential (under 10 units), 2017–2026 · all 40 jurisdictions · Shoreline in full permit detail</small></h1>')
sub('<div class="stat"><b id="sBld">0</b><span>Bldg permits</span></div>', '<div class="stat"><b id="sBld">0</b><span>Homes / bldgs</span></div>')
sub('<div class="stat"><b id="sUnits">0</b><span>Units*</span></div>', '<div class="stat"><b id="sUnits">0</b><span>Units</span></div>')
sub('<div class="row"><input type="search" id="q" placeholder="Address, firm, permit #, trade…" aria-label="Search sites"></div>',
    '''<div class="row"><input type="search" id="q" placeholder="Address, builder, contractor, permit #…" aria-label="Search sites"></div>
        <div class="row"><span class="label">Jurisdiction</span><select id="jur" aria-label="Jurisdiction"></select>
          <label class="note" style="display:flex;gap:5px;align-items:center"><input type="checkbox" id="inView"> List only sites in view</label></div>
        <div class="label">Builder grade (same 0–100 scoring as Shoreline)</div>
        <div class="chips" id="gradeChips"></div>''')
sub('<span class="label">First applied</span>', '<span class="label">Year</span>')
sub('<label><input type="checkbox" id="lyZone" checked> Zoning</label>', '<label><input type="checkbox" id="lyZone" checked> Zoning (Shoreline polygons)</label>')
sub('<span class="note">Lots and buildings from zoom 16, trees from 17</span>', '<span class="note">Lots and buildings from zoom 16, trees from 17. Building outlines, easements, trees and hazards are Shoreline only.</span>')
sub('<div class="loading" id="loading">Loading zoning and lot layers…</div>', '<div class="loading" id="loading">Loading county sites and lot layers…</div>')

# ---------- data + hydration ----------
sub("const P = /*__PROJECTS__*/[];\nconst B = /*__BASE__*/{};",
    """const P = /*__PROJECTS__*/[];
const B = /*__BASE__*/{};
const KC = /*__KC__*/{};
const GRADES = ["A","B","C","D","F","none"];
const GRADEHINT = {A:"85–100",B:"70–84",C:"55–69",D:"40–54",F:"under 40",none:"fewer than 2 projects or no builder identified"};
// Shoreline projects get their countywide builder grade
P.forEach(p => { p.jur = "Shoreline"; p.homes = p.buildings; const k = KC.sb && KC.sb[p.pin]; if (k != null) { p.kb = KC.b[k]; } p.grade = p.kb ? (p.kb[1]||"none") : "none"; });
// countywide rows -> same project shape the Shoreline list/filters use
const KCP = (KC.r || []).map((r, i) => {
  const [lng5, lat5, j, c, ph, homes, units, yr, sqft, lot, sl10, ter, z, b, sold, kprice, psf, lastSale, permit, addr, issued, cyc, spd, ctr, trades, pins] = r;
  const bl = b >= 0 ? KC.b[b] : null;
  return {kc:true, i, pin:"kc"+i, pins:pins.split(" "), lng: lng5==null ? null : lng5/1e5, lat: lat5==null ? null : lat5/1e5, jur:KC.j[j], cat:KC.cats[c], cats:[KC.cats[c]], phase:KC.ph[ph],
    buildings:homes, homes, units, year:yr, first_applied:issued || String(yr), sqft, lot_sqft:lot, slope_pct: sl10 >= 0 ? sl10/10 : null,
    terrain: ter >= 0 ? KC.ter[ter] : null, zone: z >= 0 ? KC.z[z] : null, kb: bl, grade: bl ? (bl[1]||"none") : "none", sold, price: kprice*1000, psf,
    last_sale:lastSale, permit, address:addr, issued, cycles:cyc, speed:spd, contractor: ctr >= 0 ? KC.c[ctr] : "", tradesTxt:trades,
    owners:[], designers:[], gcs:[], permits:[], trades:{}};
});
P.push(...KCP);
const JURS = [...new Set(P.map(p => p.jur))].sort((a,b) => P.filter(p=>p.jur===b).length - P.filter(p=>p.jur===a).length);""")
sub('const PHASES = ["Under construction","In review","Waiting on applicant","Completed","Closed (record retired)","Expired / withdrawn"];',
    'const PHASES = ["Under construction","In review","Waiting on applicant","Selling","Completed","Completed & sold","Closed (record retired)","Expired / withdrawn"];')
sub('const ETRAKIT = "https://permits.shorelinewa.gov/etrakit/Search/permit.aspx?activityNo=";',
    'const ETRAKIT = "https://permits.shorelinewa.gov/etrakit/Search/permit.aspx?activityNo=";\nconst fmtK = v => v ? "$" + Math.round(v/1000).toLocaleString("en-US") + "k" : "—";')
sub('const zcol = z => ZONES[z] ? `rgb(${ZONES[z][1].join(",")})` : "rgb(160,160,160)";',
    """// other cities' zone codes: color by family so like zones read alike across cities
function zfam(z){ const u = String(z).toUpperCase();
  if (/^(NR|RS|SF|R-?[1-9]|R[0-9]|RA|RSE|RE|R1|SR|RR|UR|RC?S)/.test(u)) return [252,226,120];
  if (/^(LR|RM|MF|R-?(1[2-9]|[2-9][0-9])|R(12|18|24|48)|MR|HR|RMH|MUR)/.test(u)) return [244,164,96];
  if (/^(NC|CB|BN|BC|C-|C[0-9]|GC|CC|NB|MB|COM)/.test(u)) return [230,96,96];
  if (/^(MU|TC|DT|DNTN|UV|CBD|TOD|SA)/.test(u)) return [170,120,220];
  if (/^(I|M-|M[0-9]|LI|BP|MIC)/.test(u)) return [150,150,160];
  if (/^(P|OS|PR|F|A-|A[0-9])/.test(u)) return [140,200,140];
  return [175,175,175]; }
const zcol = z => ZONES[z] ? `rgb(${ZONES[z][1].join(",")})` : `rgb(${zfam(z).join(",")})`;""")
sub('const state = {cats:new Set(Object.keys(CATS)), phases:new Set(PHASES), zones:new Set([...Object.keys(ZONES),"none"]), terrain:new Set(TERRAIN), y0:2017, y1:2026, q:"", sort:"recent", sel:null};',
    'const state = {cats:new Set(Object.keys(CATS)), phases:new Set(PHASES), zoff:new Set(), terrain:new Set(TERRAIN), grades:new Set(GRADES), jur:"", inView:false, y0:2017, y1:2026, q:"", sort:"recent", sel:null};')
sub("""P.forEach(p => {
  p._s = [p.address, p.pin, p.cat, p.phase, p.zone||"", p.zone_desc||"", p.terrain||"", ...p.owners, ...p.designers.map(f=>f.name), ...p.gcs.map(f=>f.name),
          ...p.permits.map(x=>x.no+" "+x.desc), ...Object.entries(p.trades).flatMap(([k,v])=>[k,...v.map(s=>s.name)])].join(" ").toLowerCase();
});""", """P.forEach(p => {
  p._s = [p.address, p.kc ? p.pins.join(" ") : p.pin, p.jur, p.cat, p.phase, p.zone||"", p.zone_desc||"", p.terrain||"", p.kb ? p.kb[0] : "", p.permit||"", p.contractor||"", p.tradesTxt||"",
          ...p.owners, ...p.designers.map(f=>f.name), ...p.gcs.map(f=>f.name),
          ...p.permits.map(x=>x.no+" "+x.desc), ...Object.entries(p.trades).flatMap(([k,v])=>[k,...v.map(s=>s.name)])].join(" ").toLowerCase();
});""")

# ---------- map: county extent + basemap ----------
sub("""const map = L.map("map", {preferCanvas:true, zoomControl:true, minZoom:12, maxZoom:19, attributionControl:true})
  .fitBounds([[47.733,-122.394],[47.778,-122.293]]);""", """const map = L.map("map", {preferCanvas:true, zoomControl:true, minZoom:9, maxZoom:19, attributionControl:true})
  .fitBounds([[47.25,-122.45],[47.78,-121.85]]);""")
sub("""map.attributionControl.setPrefix(false).addAttribution('Streets © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · Zoning, lots, buildings, easements: City of Shoreline GIS · Parcels © King County · Permits: City of Shoreline');""",
    """map.attributionControl.setPrefix(false).addAttribution('Shoreline streets © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · County roads, lakes, parcels, Assessor records © King County · Permits: Seattle, Bellevue, Shoreline open data · Zoning polygons: City of Shoreline');""")
sub("""function drawBase(){
  Object.values(base).forEach(g => g.clearLayers());""", """const kcBase = {land:L.layerGroup().addTo(map), lakes:L.layerGroup().addTo(map), art:L.layerGroup().addTo(map), fwy:L.layerGroup().addTo(map), labels:L.layerGroup().addTo(map)};
let KB = null;
function drawCounty(){
  Object.values(kcBase).forEach(g => g.clearLayers()); if (!KB) return;
  KB.cities.forEach(c => L.polygon(c.r.map(decode), {renderer:RB.basefill, color:css("--bound"), weight:.8, opacity:.6, fillColor:css("--map"), fillOpacity:1, interactive:false}).addTo(kcBase.land));
  KB.lakes.forEach(r => L.polygon(decode(r), {renderer:RB.basefill, stroke:false, fillColor:css("--water"), fillOpacity:1, interactive:false}).addTo(kcBase.lakes));
  KB.art.forEach(r => L.polyline(decode(r), {renderer:RB.basefill, color:css("--road-edge"), weight:1.2, interactive:false}).addTo(kcBase.art));
  KB.fwy.forEach(r => L.polyline(decode(r), {renderer:RB.basefill, color:css("--road-major"), weight:2.4, interactive:false}).addTo(kcBase.fwy));
  KB.cities.forEach(c => { if (!c.n || !c.ctr) return; L.tooltip({permanent:true, direction:"center", className:"st", interactive:false}).setLatLng(c.ctr).setContent(esc(c.n)).addTo(kcBase.labels); });
}
function drawBase(){
  drawCounty();
  Object.values(base).forEach(g => g.clearLayers());""")
sub("#map{position:absolute;inset:0;background:var(--map)}", "#map{position:absolute;inset:0;background:var(--water)}")
sub(".leaflet-container{background:var(--map);font:12px var(--f-body)}", ".leaflet-container{background:var(--water);font:12px var(--f-body)}")

# point style: size by homes, ring for grade A? keep category color
sub("return {radius: Math.min(5 + Math.sqrt(p.buildings)*1.6, 12), fillColor:c, fillOpacity: faded?0.35:0.92,",
    "return {radius: p.kc ? Math.min(3.2 + Math.sqrt(p.homes)*1.4, 10) : Math.min(5 + Math.sqrt(p.buildings)*1.6, 12), fillColor:c, fillOpacity: faded?0.35:0.92,")
sub("""  p.m = L.circleMarker([p.lat,p.lng], {...styleFor(p), renderer:RB.pts}).bindTooltip(`<b>${esc(p.address)}</b><br>${esc(CATS[p.cat][0])} · ${esc(p.phase)}${p.zone?` · ${esc(p.zone)}`:""}`, {className:"tip", direction:"top", offset:[0,-6]});""",
    """  if (p.lat == null || p.lng == null) return;
  p.m = L.circleMarker([p.lat,p.lng], {...styleFor(p), renderer:RB.pts});
  p.m.on("mouseover", () => { if (!p.m.getTooltip()) p.m.bindTooltip(`<b>${esc(p.address)}</b> · ${esc(p.jur)}<br>${esc(CATS[p.cat][0])} · ${esc(p.phase)}${p.zone?` · ${esc(p.zone)}`:""}${p.kb?`<br>Builder ${esc(p.kb[0])} · grade ${esc(p.kb[1]||"—")}`:""}`, {className:"tip", direction:"top", offset:[0,-6]}).openTooltip(); });""")
sub("  P.forEach(p => { p.m.setStyle(styleFor(p)); if(p.g) p.g.setStyle({color:catColor(p.cat)}); });",
    "  P.forEach(p => { if (p.m) p.m.setStyle(styleFor(p)); if(p.g) p.g.setStyle({color:catColor(p.cat)}); });")
sub('  ["parcels","buildings","easements"].forEach(n => (LY[n]?.f||[]).forEach(f => f.layer && f.layer.setStyle(LSTYLE[n]())));',
    '  ["parcels","buildings","easements","kclots"].forEach(n => (LY[n]?.f||[]).forEach(f => f.layer && f.layer.setStyle(LSTYLE[n]())));')
sub("  z >= 16 ? map.addLayer(base.labels) : map.removeLayer(base.labels);",
    "  z >= 16 ? map.addLayer(base.labels) : map.removeLayer(base.labels);\n  (z >= 10 && z <= 14) ? map.addLayer(kcBase.labels) : map.removeLayer(kcBase.labels);")

# ---------- lazy layers: county project lots ----------
sub('const LG = {zoning:L.layerGroup(), parcels:L.layerGroup(), buildings:L.layerGroup(), easements:L.layerGroup()};',
    'const LG = {zoning:L.layerGroup(), parcels:L.layerGroup(), buildings:L.layerGroup(), easements:L.layerGroup(), kclots:L.layerGroup()};')
sub('const MINZ = {parcels:16, buildings:16, easements:15};', 'const MINZ = {parcels:16, buildings:16, easements:15, kclots:15};')
sub('const lyOn = {zoning:true, parcels:true, buildings:true, easements:false};', 'const lyOn = {zoning:true, parcels:true, buildings:true, easements:false, kclots:true};')
sub("""  easements:() => ({renderer:RB.ease, color:css("--ease"), weight:1.4, dashArray:"4 3", fillColor:css("--ease"), fillOpacity:.14}),""",
    """  easements:() => ({renderer:RB.ease, color:css("--ease"), weight:1.4, dashArray:"4 3", fillColor:css("--ease"), fillOpacity:.14}),
  kclots:   f => ({renderer:RB.proj, color: f && KCP[f.a[0]] ? catColor(KCP[f.a[0]].cat) : css("--lot"), weight:1.8, fill:true, fillOpacity:.06}),""")
sub('  ["parcels","buildings","easements"].forEach(n => {\n    const L0 = LY[n], g = LG[n]; g.clearLayers();',
    '  ["parcels","buildings","easements","kclots"].forEach(n => {\n    const L0 = LY[n], g = LG[n]; g.clearLayers();')
sub("""            f.layer = L.polygon(f.ll, LSTYLE[n]());
            if (n === "parcels") f.layer.on("click", e => parcelPopup(f, e.latlng));""",
    """            f.layer = L.polygon(f.ll, LSTYLE[n](f));
            if (n === "parcels") f.layer.on("click", e => parcelPopup(f, e.latlng));
            if (n === "kclots") f.layer.on("click", () => select(KCP[f.a[0]], false));""")
sub("""  const names = ["zoning","parcels","buildings","easements"]; let failed = [];""",
    """  const names = ["zoning","parcels","buildings","easements","kclots"]; let failed = [];
  try { KB = JSON.parse(document.getElementById("ly-kcbase").textContent);
        KB.cities.forEach(c => { const l = L.polygon(c.r.map(decode)); if (c.n && c.r.length) c.ctr = l.getBounds().getCenter(); }); drawCounty(); } catch(e){ failed.push("county basemap"); }""")
sub("""    if (!state.zones.has(f.a[0] in ZONES ? f.a[0] : "none")) return;""", """    if (state.zoff.has(f.a[0])) return;""")
sub('[["lyZone","zoning"],["lyParcel","parcels"],["lyBldg","buildings"],["lyEase","easements"]].forEach(([id,n]) =>\n  document.getElementById(id).addEventListener("change", e => { lyOn[n] = e.target.checked; n==="zoning" ? drawZoning() : refreshLazy(); }));',
    '[["lyZone","zoning"],["lyParcel","parcels"],["lyBldg","buildings"],["lyEase","easements"]].forEach(([id,n]) =>\n  document.getElementById(id).addEventListener("change", e => { lyOn[n] = e.target.checked; if (n==="parcels") lyOn.kclots = e.target.checked; n==="zoning" ? drawZoning() : refreshLazy(); }));')

# ---------- filters ----------
sub("""function visible(p){
  if (!state.cats.has(p.cat) || !state.phases.has(p.phase) || !state.zones.has(zkey(p)) || !state.terrain.has(tkey(p))) return false;""",
    """function visible(p){
  if (!p.m) return false;
  if (state.jur && p.jur !== state.jur) return false;
  if (!state.cats.has(p.cat) || !state.phases.has(p.phase) || state.zoff.has(zkey(p)) || !state.terrain.has(tkey(p)) || !state.grades.has(p.grade)) return false;""")
# chips: zone list now dynamic (top codes in the current jurisdiction)
s = s.replace("""  const base = P.filter(p => (p.year>=state.y0 && p.year<=state.y1) && state.terrain.has(tkey(p)) && (!state.q || state.q.split(/\\s+/).every(t=>p._s.includes(t))));
  const tbase = P.filter(p => (p.year>=state.y0 && p.year<=state.y1) && state.cats.has(p.cat) && state.phases.has(p.phase) && state.zones.has(zkey(p)) && (!state.q || state.q.split(/\\s+/).every(t=>p._s.includes(t))));""",
"""  const qok = p => p.m && (!state.jur || p.jur===state.jur) && (p.year>=state.y0 && p.year<=state.y1) && (!state.q || state.q.split(/\\s+/).every(t=>p._s.includes(t)));
  const base = P.filter(p => qok(p) && state.terrain.has(tkey(p)) && state.grades.has(p.grade));
  const tbase = P.filter(p => qok(p) && state.cats.has(p.cat) && state.phases.has(p.phase) && !state.zoff.has(zkey(p)) && state.grades.has(p.grade));
  const gbase = P.filter(p => qok(p) && state.cats.has(p.cat) && state.phases.has(p.phase) && !state.zoff.has(zkey(p)) && state.terrain.has(tkey(p)));
  const gc = {}; gbase.forEach(p => gc[p.grade] = (gc[p.grade]||0)+1);
  document.getElementById("gradeChips").innerHTML = GRADES.map(k =>
    `<button class="chip" data-grade="${k}" aria-pressed="${state.grades.has(k)}" title="${esc(GRADEHINT[k])}"><span class="gbadge g-${k}">${k==="none"?"–":k}</span>${k==="none"?"Not graded":""} <span class="n">${gc[k]||0}</span></button>`).join("");""")
assert "gradeChips\").innerHTML" in s
sub("""  const cc = counts("cat", base.filter(p=>state.phases.has(p.phase)&&state.zones.has(zkey(p)))), pc = counts("phase", base.filter(p=>state.cats.has(p.cat)&&state.zones.has(zkey(p))));
  const zc = {}; base.filter(p=>state.cats.has(p.cat)&&state.phases.has(p.phase)).forEach(p => zc[zkey(p)]=(zc[zkey(p)]||0)+1);
  const zorder = Object.keys(ZONES).sort((a,b)=>(zc[b]||0)-(zc[a]||0));
  document.getElementById("zoneChips").innerHTML = [...zorder, ...(zc.none?["none"]:[])].map(k =>
    `<button class="chip zchip" data-zone="${esc(k)}" aria-pressed="${state.zones.has(k)}" title="${esc(k==="none"?"Outside a mapped zone":ZONES[k][0])}"><span class="dot" style="background:${k==="none"?"transparent;border:1px dashed var(--muted)":zcol(k)}"></span>${esc(k==="none"?"No zone":k)} <span class="n">${zc[k]||0}</span></button>`).join("");""",
"""  const cc = counts("cat", base.filter(p=>state.phases.has(p.phase)&&!state.zoff.has(zkey(p)))), pc = counts("phase", base.filter(p=>state.cats.has(p.cat)&&!state.zoff.has(zkey(p))));
  const zc = {}; base.filter(p=>state.cats.has(p.cat)&&state.phases.has(p.phase)).forEach(p => zc[zkey(p)]=(zc[zkey(p)]||0)+1);
  const zorder = Object.keys(zc).sort((a,b)=>(zc[b]||0)-(zc[a]||0));
  const shown = zorder.slice(0, 36), hidden = zorder.length - shown.length;
  document.getElementById("zoneChips").innerHTML = shown.map(k =>
    `<button class="chip zchip" data-zone="${esc(k)}" aria-pressed="${!state.zoff.has(k)}" title="${esc(k==="none"?"No zone on record":(ZONES[k]?.[0]||k))}"><span class="dot" style="background:${k==="none"?"transparent;border:1px dashed var(--muted)":zcol(k)}"></span>${esc(k==="none"?"No zone":k)} <span class="n">${zc[k]||0}</span></button>`).join("")
    + (hidden > 0 ? `<span class="note">+${hidden} more codes — pick a jurisdiction or search a code</span>` : "");""")
sub("""  const k=b.dataset.zone; state.zones.has(k)?state.zones.delete(k):state.zones.add(k); render(); drawZoning(); });""",
    """  const k=b.dataset.zone; state.zoff.has(k)?state.zoff.delete(k):state.zoff.add(k); render(); drawZoning(); });
document.getElementById("gradeChips").addEventListener("click", e => { const b=e.target.closest("[data-grade]"); if(!b) return;
  const k=b.dataset.grade; state.grades.has(k)?state.grades.delete(k):state.grades.add(k); render(); });
const jsel = document.getElementById("jur");
jsel.add(new Option(`All King County (${P.filter(p=>p.m).length.toLocaleString("en-US")} sites)`, ""));
JURS.forEach(j => jsel.add(new Option(`${j} (${P.filter(p=>p.jur===j && p.m).length.toLocaleString("en-US")})`, j)));
jsel.onchange = () => { state.jur = jsel.value; state.zoff = new Set(); render(); drawZoning();
  const pts_ = P.filter(p => p.m && (!state.jur || p.jur===state.jur)).map(p => [p.lat,p.lng]);
  if (pts_.length) map.flyToBounds(L.latLngBounds(pts_).pad(0.05), {duration: matchMedia("(prefers-reduced-motion: reduce)").matches?0:.6}); };
document.getElementById("inView").onchange = e => { state.inView = e.target.checked; render(); };
map.on("moveend", () => { if (state.inView) render(); });""")
sub("""document.getElementById("zAll").onclick = () => { state.zones = new Set([...Object.keys(ZONES),"none"]); render(); drawZoning(); };
document.getElementById("zNone").onclick = () => { state.zones = new Set(); render(); drawZoning(); };""",
    """document.getElementById("zAll").onclick = () => { state.zoff = new Set(); render(); drawZoning(); };
document.getElementById("zNone").onclick = () => { state.zoff = new Set(P.filter(p => !state.jur || p.jur===state.jur).map(zkey)); Object.keys(ZONES).forEach(z => state.zoff.add(z)); render(); drawZoning(); };""")

# ---------- render: cap list ----------
sub("""  const vis = P.filter(visible);""", """  const vis = P.filter(visible);
  const bnd = map.getBounds(); const listed = state.inView ? vis.filter(p => bnd.contains([p.lat,p.lng])) : vis;""")
sub("""  document.getElementById("sBld").textContent = n(vis.reduce((a,p)=>a+p.buildings,0));""",
    """  document.getElementById("sBld").textContent = n(vis.reduce((a,p)=>a+(p.homes||p.buildings),0));""")
sub("""  document.getElementById("list").innerHTML = vis.length ? [...vis].sort(s).map(p => {
    const gc = p.gcs[0]?.name || p.designers[0]?.name || "—";
    return `<button class="item" role="listitem" data-pin="${p.pin}"><span class="dot" style="background:var(${CATS[p.cat][1]})"></span>
      <span><span class="addr">${esc(p.address)}</span><br><span class="sub">${esc(CATS[p.cat][0])}${p.buildings>1?` · ${p.buildings} bldgs`:""} · ${esc(gc)}</span><br><span class="pill ${phCls(p.phase)}">${esc(p.phase)}</span></span>
      <span class="yr">${p.year||""}</span></button>`; }).join("")
    : `<p class="note" style="padding:16px">No sites match these filters. Clear the search or turn a type or status back on.</p>`;""",
    """  const LIM = 400, srt = [...listed].sort(s);
  document.getElementById("list").innerHTML = listed.length ? srt.slice(0, LIM).map(p => {
    const gc = p.kb ? p.kb[0] : (p.gcs[0]?.name || p.designers[0]?.name || "—");
    const gb = p.kb && p.kb[1] ? `<span class="gbadge g-${p.kb[1]}" title="Builder grade">${p.kb[1]}</span> ` : "";
    return `<button class="item" role="listitem" data-pin="${p.pin}"><span class="dot" style="background:var(${CATS[p.cat][1]})"></span>
      <span><span class="addr">${esc(p.address)}</span> <span class="sub">${esc(p.jur)}</span><br><span class="sub">${esc(CATS[p.cat][0])}${p.buildings>1?` · ${p.buildings} ${p.kc?"homes":"bldgs"}`:""} · ${gb}${esc(gc)}</span><br><span class="pill ${phCls(p.phase)}">${esc(p.phase)}</span></span>
      <span class="yr">${p.year||""}</span></button>`; }).join("")
      + (listed.length > LIM ? `<p class="more">Showing ${LIM} of ${listed.length.toLocaleString("en-US")} sites. Pick a jurisdiction, search, or tick “List only sites in view” and zoom in.</p>` : "")
    : `<p class="note" style="padding:16px">No sites match these filters. Clear the search or turn a type, status or grade back on.</p>`;""")
sub("""document.getElementById("list").addEventListener("click", e => { const b=e.target.closest("[data-pin]"); if(b) select(P.find(p=>p.pin===b.dataset.pin), true); });""",
    """const byId = new Map(P.map(p => [p.pin, p]));
document.getElementById("list").addEventListener("click", e => { const b=e.target.closest("[data-pin]"); if(b) select(byId.get(b.dataset.pin), true); });""")

# ---------- detail: county projects ----------
sub("""function select(p, fly){
  state.sel = p; highlight(p);""", """function gradeHTML(bl){
  if (!bl) return '<span class="note">Builder not identified (no sale yet, or sold by an individual).</span>';
  const [name, g, score, projects, homes, jur, lic, licStatus, licExp, psf, metrics] = bl;
  return `<div class="firm"><span class="nm">${g?`<span class="gbadge g-${g}">${g}</span> `:""}${esc(name)}</span>
    <span class="score">${score!=null && score!==""?`Score ${Math.round(score)} / 100`:"Not graded (fewer than 2 projects)"}</span>
    <span class="ln">${projects} project${projects==1?"":"s"} · ${homes} homes countywide · ${esc(jur)}</span>
    <span class="ln">L&amp;I: ${lic?`${esc(licStatus)} · ${esc(lic)}${licExp?` · expires ${esc(licExp)}`:""}`:esc(licStatus||"no license match")}${psf?` · median $${Math.round(psf)}/sf`:""}</span>
    ${metrics?`<span class="note">Graded on: ${esc(metrics)}</span>`:""}</div>`;
}
function selectKC(p){
  const sv = `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${p.lat},${p.lng}`;
  const gm = `https://www.google.com/maps/search/?api=1&query=${p.lat},${p.lng}`;
  const d = document.getElementById("detail"), n = v => v != null && v !== "" ? Number(v).toLocaleString("en-US") : "—";
  const tr = (p.tradesTxt||"").split("; ").filter(Boolean);
  d.innerHTML = `
    <button class="back" id="back">← All sites</button>
    <div class="sec"><h2>${esc(p.address)}</h2>
      <div class="meta"><span class="pill ${phCls(p.phase)}">${esc(p.phase)}</span><span>${esc(p.jur)}</span>
        <span><span class="dot" style="display:inline-block;width:9px;height:9px;border-radius:50%;background:var(${CATS[p.cat][1]})"></span> ${esc(CATS[p.cat][0])}</span></div></div>
    <div class="kv">
      <div><b>${p.homes}</b><span>Homes / buildings</span></div><div><b>${n(p.units)}</b><span>Units</span></div><div><b>${p.year||"—"}</b><span>Year built</span></div>
      <div><b>${p.sold}</b><span>Sold</span></div><div><b>${fmtK(p.price)}</b><span>Median sale</span></div><div><b>${p.psf?"$"+p.psf:"—"}</b><span>Sale $/sf</span></div></div>
    <div class="sec"><h3>Site</h3><dl class="site">
      <dt>Zone</dt><dd>${p.zone?`<span class="zbadge" style="background:${zcol(p.zone)}">${esc(p.zone)}</span> <span class="note">King County Assessor zoning code</span>`:"—"}</dd>
      <dt>Lot size</dt><dd>${p.lot_sqft?`${n(p.lot_sqft)} sq ft · ${(p.lot_sqft/43560).toFixed(2)} ac`:"—"}${p.pins.length>1?` <span class="note">(${p.pins.length} unit lots)</span>`:""}</dd>
      <dt>Home size</dt><dd>${p.sqft?`${n(p.sqft)} sq ft median`:"—"}</dd>
      <dt>Terrain</dt><dd>${p.terrain?`<b>${esc(p.terrain)}</b> · ${p.slope_pct}% average slope`:"—"}</dd>
    </dl><p class="note">Slope: best-fit plane through 5 USGS 3DEP lidar points per lot (Shoreline lots use about 60). Zoom to 15+ to see the lot outline.</p></div>
    <div class="sec"><h3>Builder / developer</h3>${gradeHTML(p.kb)}<p class="note">Builder = the company that sold the new home (King County sales records). Grade uses Shoreline's weights; metrics a city doesn't publish are left out and their weight is spread over the rest.</p></div>
    ${(p.contractor || tr.length || p.cycles!=null || p.speed!=null) ? `<div class="sec"><h3>City permit detail</h3><dl class="site">
      ${p.contractor?`<dt>Contractor on permit</dt><dd>${esc(p.contractor)}</dd>`:""}
      ${p.speed!=null?`<dt>Applied → issued</dt><dd>${p.speed} days</dd>`:""}
      ${p.cycles!=null?`<dt>Review cycles</dt><dd>${p.cycles}</dd>`:""}</dl>
      ${tr.length?tr.map(t => { const [k, v] = t.split(": "); return `<div class="trade"><b>${esc(k.replace(/_/g," "))}:</b> ${esc(v||"")}</div>`; }).join(""):""}</div>` : ""}
    <div class="sec"><h3>Timeline</h3><div class="meta"><span>Permit <b style="color:var(--ink);font-family:var(--f-mono)">${esc(p.permit||"—")}</b></span><span>Issued <b style="color:var(--ink)">${esc(p.issued||"—")}</b></span><span>Last sale <b style="color:var(--ink)">${esc(p.last_sale||"—")}</b></span></div></div>
    <div class="sec"><h3>Open in</h3><div class="links">
      <a href="${gm}" target="_blank" rel="noopener">Google Maps</a><a href="${sv}" target="_blank" rel="noopener">Street View</a>
      ${p.pins.slice(0,3).map(pin => `<a href="https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr=${esc(pin)}" target="_blank" rel="noopener">Parcel ${esc(pin)}</a>`).join("")}</div>
      <p class="note">Sources: King County Assessor (permits, buildings, sales), ${p.jur==="Seattle"?"Seattle SDCI open data":p.jur==="Bellevue"?"City of Bellevue open data":"city permit portal not yet harvested"}, USGS 3DEP.</p></div>`;
  document.getElementById("listView").style.display = "none"; d.hidden = false; d.scrollTop = 0;
  document.getElementById("back").onclick = closeDetail;
}
function select(p, fly){
  if (!p) return;
  state.sel = p; highlight(p);
  if (p.kc) { if (fly) map.flyTo([p.lat,p.lng], Math.max(map.getZoom(),17), {duration: matchMedia("(prefers-reduced-motion: reduce)").matches?0:.6}); return selectKC(p); }""")
sub("""function highlight(p){
  if (hl) map.removeLayer(hl);""", """function highlight(p){
  if (hl) map.removeLayer(hl);
  if (p.kc) { hl = L.circleMarker([p.lat,p.lng], {renderer:RB.hl, radius:14, color:css("--accent"), weight:3, fill:false, interactive:false}).addTo(map); return; }""")
sub("""    <div class="sec"><h3>GC / builder</h3>${p.gcs.map(f=>firmHTML(f,"GC")).join("") || '<span class="note">Not listed (often owner-builder)</span>'}</div>""",
    """    <div class="sec"><h3>GC / builder</h3>${p.gcs.map(f=>firmHTML(f,"GC")).join("") || '<span class="note">Not listed (often owner-builder)</span>'}</div>
    ${p.kb ? `<div class="sec"><h3>Countywide builder grade</h3>${gradeHTML(p.kb)}</div>` : ""}""")
sub("""  return `<div class="firm"><span class="nm">${esc(f.name)}</span>${bits.join("")}<span class="ln">${ln.join(" · ")}${web}</span></div>`;""",
    """  return `<div class="firm"><span class="nm">${esc(f.name)}</span>${bits.join("")}<span class="ln">${ln.join(" · ")}${web}</span></div>`;""")
sub("""    + `<div><i class="ring"></i>Under construction</div>""", """    + `<div><i class="ring"></i>Under construction</div><div><span class="gbadge g-A">A</span>–<span class="gbadge g-F">F</span>&nbsp;builder grade (in list)</div>""")
# packed coordinates: rings may arrive as base64 varint (zigzag) strings; same delta values as before
sub("function decode(r){ let x=r[0], y=r[1];",
    "function unpack(str){ const bin = atob(str), out = []; let v = 0, m = 1;\n  for (let i = 0; i < bin.length; i++){ const b = bin.charCodeAt(i); v += (b & 127) * m; if (b & 128) { m *= 128; } else { out.push(v % 2 ? -(v + 1) / 2 : v / 2); v = 0; m = 1; } }\n  return out; }\nfunction decode(r){ if (typeof r === \"string\") r = unpack(r); let x=r[0], y=r[1];")
s = s.replace("catch(e){ failed.push(", "catch(e){ console.error(\"layer load\", e); failed.push(")
# layer data sits in <script type="application/json"> tags after this script: start loading once the document is parsed
sub("drawBase(); buildLegend(); render(); zoomLayers(); loadLayers();",
    "drawBase(); buildLegend(); render(); zoomLayers();\ndocument.readyState === \"loading\" ? document.addEventListener(\"DOMContentLoaded\", loadLayers) : loadLayers();")
sub("<title>King County Build Map</title>", "<meta charset=\"utf-8\">\n<title>King County Build Map</title>")
open(os.path.join(HERE, "kc_map_template.html"), "w", encoding="utf-8").write(s)
print("template ok", len(s))

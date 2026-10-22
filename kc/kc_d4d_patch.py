"""Writes kc/d4d_patch.json: the "Drive for dollars" layer for the build map (apply with kc_apply_patch.py after fav_patch.json).
Data is lazy-loaded from d/d4d.json and screenshots from d4d/NNN.jpg (both made by kc_d4d_publish.py)."""
import json, os

CSS = r"""/* drive for dollars (owner's drive-by screenshots) */
:root{--dd-vac:#2b8a3e;--dd-tear:#c92a2a;--dd-split:#7048e8;--dd-fix:#1971c2;--dd-rev:#868e96}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--dd-vac:#69db7c;--dd-tear:#ff8787;--dd-split:#b197fc;--dd-fix:#74c0fc;--dd-rev:#adb5bd}}
:root[data-theme="dark"]{--dd-vac:#69db7c;--dd-tear:#ff8787;--dd-split:#b197fc;--dd-fix:#74c0fc;--dd-rev:#adb5bd}
.ddwrap{background:none;border:0}
.dd{display:block;flex:none;width:12px;height:12px;border-radius:3px;border:2px solid var(--panel);box-shadow:0 0 0 1px rgb(0 0 0 / .5);margin:1px}
.dd.VL{background:var(--dd-vac)} .dd.TD{background:var(--dd-tear)} .dd.LS{background:var(--dd-split)} .dd.FX{background:var(--dd-fix)}
.dd.RV{background:transparent;border:2px dashed var(--dd-rev);border-radius:50%;box-shadow:none;width:14px;height:14px}
.dd.lk{outline:2px dotted var(--ink);outline-offset:1px}
.item .dd{width:10px;height:10px;margin-top:4px;border-width:1.5px}
.chip .dd{width:9px;height:9px;border-width:1.5px;margin:0}
.ddc-VL{color:var(--dd-vac)} .ddc-TD{color:var(--dd-tear)} .ddc-LS{color:var(--dd-split)} .ddc-FX{color:var(--dd-fix)} .ddc-RV{color:var(--muted)}
.ddshots{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:6px}
.ddshots a{display:grid;gap:2px;text-decoration:none;color:var(--muted);font:500 11px var(--f-mono)}
.ddshots img{width:100%;aspect-ratio:9/16;object-fit:cover;object-position:top;border:1px solid var(--line);border-radius:6px;background:var(--bg)}
.ddwhy{margin:0;padding-left:18px;display:grid;gap:3px;font-size:13px}"""

BOX = r"""        <div class="favbox" id="d4dBox">
          <div class="row"><span class="label">Drive for dollars · your screenshots <span class="n" id="d4dCount">loading…</span></span><button type="button" class="linkbtn" id="d4dFit">Zoom to these</button></div>
          <div class="chips" id="d4dChips"></div>
          <label class="note" style="display:flex;gap:5px;align-items:center"><input type="checkbox" id="d4dList"> List drive-for-dollars properties instead of build sites</label>
        </div>"""

LAYER = r"""      <label><input type="checkbox" id="lyD4D" checked> Drive for dollars</label>"""

JS = r"""// ---------- Drive for dollars: the owner's drive-by screenshots, resolved to King County parcels ----------
// d/d4d.json: sites (confirmed / likely parcel, categorized from Assessor data) + review pins (circled on a map, no address yet)
const D4DCAT = {"Vacant land":["VL","Vacant land"], "Teardown / rebuild":["TD","Teardown / rebuild"], "Lot split / middle housing":["LS","Lot split / middle housing"],
  "Fixer / value-add":["FX","Fixer / value-add"], "Needs review":["RV","Needs your confirmation"]};
const D4DST = {confirmed:"Address confirmed", likely:"Likely: read from your handwriting", review:"Marked on a map, no address yet"};
state.d4d = {cats:new Set(Object.keys(D4DCAT)), on:true, list:false};
const d4dLayer = L.layerGroup().addTo(map);
let D4D = [], D4D_ASOF = "";
const d4dByKey = new Map();
async function loadD4D(){
  let d; try { d = await getJSON("d/d4d.json"); } catch(e) { document.getElementById("d4dCount").textContent = "(data file missing)"; return; }
  D4D_ASOF = d.asof;
  D4D = d.sites.map(s => ({...s, kind:"site", key:"p" + s.pin}))
    .concat(d.review.map((r, i) => ({...r, kind:"review", st:"review", cat:"Needs review", key:"r" + i, a:r.what, c:r.near, why:[]})));
  D4D.forEach(s => {
    const code = D4DCAT[s.cat][0];
    s._s = [s.a, normAddr(s.a || ""), s.c, s.z, s.pin, s.cat, D4DCAT[s.cat][1], s.zon, (s.ids || []).map(i => "#" + i).join(" "), "drive dollars d4d"].join(" ").toLowerCase();
    s.m = L.marker([s.lat, s.lng], {icon:L.divIcon({className:"ddwrap", html:`<i class="dd ${code}${s.st === "likely" ? " lk" : ""}"></i>`, iconSize:[18,18], iconAnchor:[9,9]}), keyboard:false, riseOnHover:true, title:""})
      .bindTooltip(() => `<b>${esc(s.kind === "site" ? s.a : "Marked spot")}</b>${s.kind === "site" ? " · " + esc(s.c) : ""}<br>Drive for dollars · ${esc(D4DCAT[s.cat][1])}<br>Screenshot ${(s.ids || []).map(i => "#" + i).join(", ")}`, {className:"tip"})
      .on("click", () => selectD4D(s, false));
    d4dByKey.set(s.key, s);
  });
  render();
}
function d4dQ(s){ return !state.q || state.q.split(/\s+/).every(t => s._s.includes(t)); }
function d4dVisible(s){ return state.d4d.cats.has(s.cat) && d4dQ(s); }
function d4dItem(s){
  const code = D4DCAT[s.cat][0];
  const facts = s.kind === "site" ? [s.lot ? num_(s.lot) + " sf lot" : "", s.zon, s.yb ? "built " + s.yb : "", s.sqft ? num_(s.sqft) + " sf" : ""].filter(Boolean).join(" · ") : (s.note || "");
  return `<button class="item" role="listitem" data-d4d="${esc(s.key)}"><span class="dd ${code}${s.st === "likely" ? " lk" : ""}"></span>
    <span><span class="addr">${esc(s.kind === "site" ? s.a : s.a)}</span> <span class="sub">${esc(s.kind === "site" ? s.c : "")}</span><br><span class="sub">${esc(facts)}</span><br><span class="pill ddc-${code}">${esc(D4DCAT[s.cat][1])}</span>${s.st === "likely" ? ` <span class="sub">· check address</span>` : ""}</span>
    <span class="yr">${(s.ids || []).map(i => "#" + i).join(" ")}</span></button>`;
}
function renderD4D(){
  d4dLayer.clearLayers();
  const vis = D4D.filter(d4dVisible);
  if (state.d4d.on) vis.forEach(s => d4dLayer.addLayer(s.m));
  const cc = {}; D4D.filter(d4dQ).forEach(s => cc[s.cat] = (cc[s.cat] || 0) + 1);
  document.getElementById("d4dChips").innerHTML = Object.entries(D4DCAT).map(([k, [code, lab]]) =>
    `<button class="chip" data-dcat="${esc(k)}" aria-pressed="${state.d4d.cats.has(k)}"><span class="dd ${code}"></span>${esc(lab)} <span class="n">${cc[k] || 0}</span></button>`).join("");
  const nSites = D4D.filter(s => s.kind === "site").length;
  if (D4D.length) document.getElementById("d4dCount").textContent = `${vis.length} shown · ${nSites} parcels + ${D4D.length - nSites} to confirm`;
  if (!state.d4d.list) return;
  const bnd = map.getBounds(), ord = Object.keys(D4DCAT);
  const listed = (state.inView ? vis.filter(s => bnd.contains([s.lat, s.lng])) : vis)
    .sort((a, b) => ord.indexOf(a.cat) - ord.indexOf(b.cat) || (a.c || "").localeCompare(b.c || "") || (a.a || "").localeCompare(b.a || ""));
  document.getElementById("list").innerHTML = listed.length
    ? `<p class="more">Drive for dollars · ${listed.length} shown, grouped by category (vacant → teardown → lot split → fixer → needs your confirmation). A dotted outline means the address was read from your handwriting.</p>` + listed.map(d4dItem).join("")
    : `<p class="note" style="padding:16px">Nothing matches. Turn a category back on or clear the search.</p>`;
}
document.getElementById("d4dChips").addEventListener("click", e => { const b = e.target.closest("[data-dcat]"); if (!b) return;
  const k = b.dataset.dcat; state.d4d.cats.has(k) ? state.d4d.cats.delete(k) : state.d4d.cats.add(k); render(); });
document.getElementById("d4dList").addEventListener("change", e => {
  state.d4d.list = e.target.checked;
  if (e.target.checked && state.fav.list) { state.fav.list = false; document.getElementById("favList").checked = false; }
  render(); });
document.getElementById("favList").addEventListener("change", e => { if (e.target.checked && state.d4d.list) { state.d4d.list = false; document.getElementById("d4dList").checked = false; render(); } });
document.getElementById("d4dFit").addEventListener("click", () => {
  const vis = D4D.filter(d4dVisible).map(s => [s.lat, s.lng]);
  if (!state.d4d.on) { state.d4d.on = true; document.getElementById("lyD4D").checked = true; }
  if (vis.length) map.flyToBounds(L.latLngBounds(vis).pad(0.08), {duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : .6});
  render(); });
document.getElementById("lyD4D").addEventListener("change", e => { state.d4d.on = e.target.checked; renderD4D(); });
document.getElementById("list").addEventListener("click", e => { const b = e.target.closest("[data-d4d]"); if (b) selectD4D(d4dByKey.get(b.dataset.d4d), true); });
function selectD4D(s, fly){
  if (!s) return;
  state.sel = s;
  highlight({lat:s.lat, lng:s.lng, poly:s.ring || null});
  if (fly) map.flyTo([s.lat, s.lng], Math.max(map.getZoom(), 17), {duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : .6});
  const code = D4DCAT[s.cat][0], site = s.kind === "site";
  const q = site ? `${s.a}, ${s.c} WA ${s.z || ""}`.trim() : "";
  const gm = `https://www.google.com/maps/search/?api=1&query=${s.lat},${s.lng}`, sv = `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${s.lat},${s.lng}`;
  const shots = (s.ids || []).map(i => (s.img || []).includes(i)
    ? `<a href="d4d/${i}.jpg" target="_blank" rel="noopener" title="Open screenshot #${i}"><img src="d4d/${i}.jpg" alt="Screenshot #${i}" loading="lazy">#${i}</a>`
    : `<span class="note">#${i}: Assessor page, not shown here (it lists owner names)</span>`).join("");
  const land = s.land, imp = s.imp, tot = (land || 0) + (imp || 0);
  const chip = (k, v) => v ? `<div><b>${v}</b><span>${k}</span></div>` : "";
  const d = document.getElementById("detail");
  d.innerHTML = `
    <button class="back" id="back">← ${state.d4d.list ? "Drive for dollars" : state.fav.list ? "Saved homes" : "All sites"}</button>
    <div class="sec"><h2>${esc(site ? s.a : "Spot you marked")}</h2>
      <div class="meta"><span class="pill ddc-${code}">${esc(D4DCAT[s.cat][1])}</span>${site ? `<span>${esc(s.c)} ${esc(s.z || "")}</span><span class="mono">PIN ${esc(s.pin)}</span>` : ""}<span>${esc(D4DST[s.st])}</span></div></div>
    ${site ? `<div class="pc-hero">
      <div class="pc-price">${tot ? money(tot) : "—"}</div>
      <div class="note">Assessed value${s.taxyr ? " for tax year " + esc(s.taxyr) : ""}: land ${money(land)} · improvements ${money(imp)}${tot ? ` · land is ${Math.round(100 * (land || 0) / tot)}%` : ""}</div>
      <div class="pc-chips">${chip("sq ft lot", s.lot ? num_(s.lot) : "")}${chip("zoning", esc(s.zon || ""))}${chip("built", s.yb || "")}${chip("living sq ft", s.sqft ? num_(s.sqft) : "")}${chip("beds", s.beds || "")}${chip("units", s.units > 1 ? s.units : "")}${chip("grade", s.grade || "")}${chip("condition", esc(s.cond || ""))}</div>
    </div>
    <div class="sec"><h3>Why ${esc(D4DCAT[s.cat][1].toLowerCase())}</h3><ul class="ddwhy">${s.why.map(w => `<li>${esc(w)}</li>`).join("")}</ul>
      ${s.also && s.also.length ? `<p class="note">Also fits: ${esc(s.also.join(", "))}.</p>` : ""}
      ${s.st === "likely" ? `<p class="note"><b>Check the address.</b> It was read from your handwriting and matched to a real parcel, but the screenshot is not fully legible.</p>` : ""}</div>`
    : `<div class="sec"><h3>What you marked</h3><div>${esc(s.what)}</div>${s.note ? `<p class="note">${esc(s.note)}</p>` : ""}
      <p class="note">The screenshot shows a circled lot or a mark on a map, with no address. The pin is the nearest intersection: ${esc(s.near)}. Open the screenshot, find the lot, and send me its address (or click the lot for its card); it gets added with a category.</p></div>`}
    <div class="sec"><h3>Your screenshots</h3><div class="ddshots">${shots}</div>
      ${site ? `<p class="note">${(s.seen || []).map(esc).join("<br>")}</p>` : ""}</div>
    ${site ? `<div class="sec"><h3>Property details</h3><div id="propCard"></div></div>` : ""}
    <div class="sec"><h3>Open in</h3><div class="links">
      <a href="${gm}" target="_blank" rel="noopener">Google Maps</a><a href="${sv}" target="_blank" rel="noopener">Street View</a>
      ${site ? `<a href="https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr=${esc(s.pin)}" target="_blank" rel="noopener">King County parcel</a>
      <a href="https://www.zillow.com/homes/${encodeURIComponent(q)}_rb/" target="_blank" rel="noopener">Zillow</a>
      <a href="https://www.redfin.com/search?q=${encodeURIComponent(q)}" target="_blank" rel="noopener">Redfin</a>` : ""}</div>
      <p class="note">From your drive-for-dollars album, read ${esc(D4D_ASOF)}. Category comes from King County Assessor data (lot, zoning, age, grade, condition, assessed land vs. improvements); walk the site before acting on it.</p></div>`;
  document.getElementById("listView").style.display = "none"; d.hidden = false; d.scrollTop = 0;
  document.getElementById("back").onclick = closeDetail;
  if (site) propCard(document.getElementById("propCard"), [s.pin], {lat:s.lat, lng:s.lng, addr:s.a});
}
loadD4D();
"""

patch = [
    {"after": ".linkbtn{background:none;border:0;color:var(--accent);font:inherit;font-size:12px;cursor:pointer;padding:0}", "lines": CSS.split("\n")},
    {"before": '        <div class="row"><span class="label">Jurisdiction</span><select id="jur" aria-label="Jurisdiction"></select>', "lines": BOX.split("\n")},
    {"after": '      <label><input type="checkbox" id="lyFav" checked> Saved homes (Zillow)</label>', "lines": LAYER.split("\n")},
    {"after": "  renderFav();", "lines": ["  renderD4D();"]},
    {"before": "function buildLegend(){", "lines": JS.split("\n")},
]
here = os.path.dirname(os.path.abspath(__file__))
json.dump(patch, open(os.path.join(here, "d4d_patch.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("d4d_patch.json", len(patch), "entries")

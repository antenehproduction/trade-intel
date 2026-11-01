"""Build step 5: the parcel card's "Comps" section (the deal system's sales, land and rent comps), with comps drawn on the map.
  python map_comps_patch.py <site/index.html>"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()

BLOCK = r'''// ---------- comps (build step 5): the deal system's sales, land and rent comps. A studied lot shows its saved results
// (m/results.gz.txt); any other lot in the target ZIPs is valued here by ArchDraw's lib/comps.js (e/comps.js), the same method,
// from King County sales (m/sales.gz.txt) and the Assessor facts the deal system values from (m/subjects.gz.txt). ----------
let CRES = null, CDATA = null;
const compsLayer = L.layerGroup().addTo(map);
function loadScriptOnce(src){
  return new Promise((ok, no) => { if (document.querySelector(`script[data-src="${src}"]`)) return ok();
    const t = document.createElement("script"); t.src = src; t.dataset.src = src; t.onload = ok; t.onerror = () => no(new Error("could not load " + src)); document.head.appendChild(t); });
}
function compsResults(){ return CRES || (CRES = fetchGz("m/results.gz.txt").catch(e => { CRES = null; throw e; })); }
function compsData(){
  return CDATA || (CDATA = Promise.all([fetchGz("m/sales.gz.txt"), fetchGz("m/subjects.gz.txt"), getJSON("m/hud.json"), loadScriptOnce("e/comps.js")])
    .then(([sales, subj, hud]) => ({sales: window.ADIComps.prepare(sales), subj, at: new Map(subj.pin.map((pn, i) => [pn, i])), hud}))
    .catch(e => { CDATA = null; throw e; }));
}
function compsInput(d, pin){        // the lot as the deal system values it (hub/comps.py subject_facts), today's date
  const T = d.subj, i = d.at.get(pin); if (i === undefined) return null;
  const n = v => v == null ? 0 : v, t = new Date(), pad = v => String(v).padStart(2, "0");
  const city = String(T.city[i] || "").toLowerCase().replace(/\b\w/g, c => c.toUpperCase()), zone = T.zone[i] == null ? null : T.zones[T.zone[i]];
  return {pin, lat: T.lat[i], lng: T.lng[i], city, zip: T.zip[i], zone, today: `${t.getFullYear()}-${pad(t.getMonth() + 1)}-${pad(t.getDate())}`,
    facts: {sf: n(T.sf[i]), lot: n(T.lot[i]), beds: n(T.beds[i]), baths: n(T.baths[i]), yb: n(T.yb[i]), yr_reno: n(T.yr_reno[i]), cond: n(T.cond[i]) || 3,
            grade: n(T.grade[i]) || 7, garage: n(T.garage[i]), view: 0, noise: n(T.noise[i]), zone, area: T.area[i] == null ? "" : T.areas[T.area[i]]}};
}
function compsSlot(pin, r, ctx){
  const id = "pcc-" + pin;
  setTimeout(() => fillComps(document.getElementById(id), pin, r, ctx), 0);
  return `<details class="pc" open id="${id}"><summary>Comps: sales, land &amp; rent</summary><div class="note">Loading comps…</div></details>`;
}
async function fillComps(el, pin, r, ctx){
  if (!el) return;
  const head = `<summary>Comps: sales, land &amp; rent</summary>`;
  let res = null, how = "";
  try { const R = await compsResults(); if (R[pin]) { res = R[pin]; how = `From the deal system's study of ${esc(res.as_of)} (King County sales through ${esc(res.sales_through || "")}).`; } }
  catch(e) { /* no saved results: compute them below */ }
  if (!res) {
    el.querySelector(".note").textContent = "Computing comps from King County sales…";
    try {
      const d = await compsData(), inp = compsInput(d, pin);
      if (!el.isConnected) return;
      if (!inp) { el.innerHTML = head + `<div class="note">Comps are computed for the target ZIPs; this parcel is outside them.</div>`; return; }
      res = window.ADIComps.comps(inp, {sales: d.sales, hud: d.hud});
      how = `Computed just now by the deal system's method from King County sales through ${esc(d.sales.through)}. Not studied yet: no rental listings or for-sale comps.`;
    } catch(e) { el.innerHTML = head + `<div class="note">Comps could not be computed (${esc(e.message)}).</div>`; return; }
  }
  if (!el.isConnected) return;
  ctx._comps = res;
  const rows = res.products.map(g => {
    if (g.error) return `<tr><td>${esc(g.label)}</td><td colspan="4" class="note">${esc(g.error)}</td><td></td></tr>`;
    const extra = g.product === "land" ? `${money(g.per_sf)}/sf; ${money(g.per_home)} a home × ${esc((g.subject || {}).homes ?? "")} = ${money(g.by_home)}`
      : `${money(g.per_sf)}/sf` + (g.rents && (g.rents.base || g.rents.hud) ? ` · rent ${money(g.rents.base || g.rents.hud)}/mo${g.rents.base ? "" : " (HUD floor)"}` : "");
    return `<tr><td>${esc(g.label)}${g.thin ? ` <span class="note">thin</span>` : ""}</td><td>${money(g.low)}</td><td><b>${money(g.base)}</b></td><td>${money(g.high)}</td>
      <td class="note">${extra}</td><td><button type="button" class="chip" data-cprod="${esc(g.product)}">${g.n} on map</button></td></tr>`;
  }).join("");
  const lists = res.products.filter(g => !g.error && (g.comps || []).length).map(g => `<details><summary>${esc(g.label)}: ${g.n} comp${g.n === 1 ? "" : "s"}</summary>
      ${g.note ? `<p class="note">${esc(g.note)}</p>` : ""}${g.caution ? `<p class="note">${esc(g.caution)}</p>` : ""}<div class="tablewrap"><table>
      <tr><th>#</th><th>Sale</th><th>Sold</th><th>Price</th><th>Mi</th><th>${g.product === "land" ? "$/sf · $/home" : "Adjusted"}</th></tr>
      ${g.comps.map((c, i) => `<tr><td>${i + 1}</td><td><a href="https://blue.kingcounty.com/Assessor/eRealProperty/Dashboard.aspx?ParcelNbr=${encodeURIComponent(c.pin)}" target="_blank" rel="noopener">${esc(c.addr || c.pin)}</a>${c.flags && c.flags.length ? `<br><span class="note">${esc(c.flags.join("; "))}</span>` : ""}</td>
        <td>${esc(c.date)}</td><td>${money(c.price)}</td><td>${c.mi}</td><td>${g.product === "land" ? `${money(c.per_sf)} · ${money(c.per_home)}` : money(c.adjusted)}</td></tr>`).join("")}</table></div></details>`).join("");
  el.innerHTML = head + `<p class="note">${how} Base is the median adjusted sale; low and high the 25th and 75th percentiles.</p>
    <div class="tablewrap"><table><tr><th>Product</th><th>Low</th><th>Base</th><th>High</th><th></th><th></th></tr>${rows}</table></div>${lists}`;
  el.querySelectorAll("[data-cprod]").forEach(b => b.addEventListener("click", () => drawComps(res, b.dataset.cprod, ctx)));
}
function drawComps(res, prod, ctx){   // the subject and one product's comps on the map, numbered as in the list
  compsLayer.clearLayers();
  const g = res.products.find(x => x.product === prod); if (!g || !g.comps) return;
  const pts = [[ctx.lat, ctx.lng]], mk = (html, size) => L.divIcon({className: "", html, iconSize: [size, size], iconAnchor: [size / 2, size / 2]});
  L.marker([ctx.lat, ctx.lng], {icon: mk(`<span style="display:grid;place-items:center;width:32px;height:32px;border-radius:50%;background:#111;color:#ffd84d;font-size:18px;border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.6)">★</span>`, 32), zIndexOffset: 1000})
    .bindTooltip("This lot", {className: "tip"}).addTo(compsLayer);
  g.comps.forEach((c, i) => { if (c.lat == null) return; pts.push([c.lat, c.lng]);
    L.marker([c.lat, c.lng], {icon: mk(`<span style="display:grid;place-items:center;width:28px;height:28px;border-radius:50%;background:#b91c1c;color:#fff;font:700 13px var(--f-mono);border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.6)">${i + 1}</span>`, 28), zIndexOffset: 900})
      .bindTooltip(`<b>${esc(g.label)} #${i + 1}</b><br>${esc(c.addr || c.pin)} · ${esc(c.date)} · ${money(c.price)}<br>${c.mi} mi${c.adjusted ? " · adjusted " + money(c.adjusted) : ""}`, {className: "tip"}).addTo(compsLayer);
    L.polyline([[ctx.lat, ctx.lng], [c.lat, c.lng]], {color: "#b91c1c", weight: 2.5, opacity: .85, dashArray: "6 5", interactive: false}).addTo(compsLayer); });
  map.fitBounds(L.latLngBounds(pts).pad(0.15), {maxZoom: 16});
}
'''

A = "async function propCard(el, pins, ctx){"
assert s.count(A) == 1
s = s.replace(A, BLOCK + A)
T = "${zoneSlot(pin, r)}"
assert s.count(T) == 1
s = s.replace(T, T + "\n    ${compsSlot(pin, r, ctx)}")
C = '  state.sel = null; if (hl) { map.removeLayer(hl); hl = null; }'
assert s.count(C) == 1
s = s.replace(C, C + " compsLayer.clearLayers();")
open(p, "w", encoding="utf-8").write(s)
print("patched", p)

"""Build step 3, second half: the parcel card's "Zoning & units allowed" section, from ArchDraw's zoning data (z/*.js next to the page).
  python map_zoning_patch.py <site/index.html>"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()

BLOCK = r'''// ---------- zoning and units allowed (build step 3): ArchDraw's verified zoning data, published next to the page as z/*.js and
// loaded with the first parcel card. effectiveZoning() counts the homes from the zone, the lot area and the distance to Link (FIT.lrt, feet).
let ZLOAD = null;
function loadZoning(){
  return ZLOAD || (ZLOAD = Promise.all(["z/zoning-matrix.js", "z/middle-housing.js", "z/wa-statewide.js"].map(src => new Promise((ok, no) => {
    const t = document.createElement("script"); t.src = src; t.onload = ok; t.onerror = () => no(new Error("could not load " + src)); document.head.appendChild(t);
  }))).catch(e => { ZLOAD = null; throw e; }));
}
function unitsAllowed(city, zone, lotSF, linkFt){
  const j = String(city || "").toLowerCase().trim() + ",wa";
  const tb = ((window.MIDDLE_HOUSING_DB || {})[j] || {}).transitProximityBonus || {};
  const radius = tb.transitRadiusFt || 1320, near = linkFt != null && linkFt <= radius;
  return {ez: window.effectiveZoning(j, zone, {lotSF, nearMajorTransit: near}), near, radius, linkFt};
}
function zoneSlot(pin, r){
  const id = "pcz-" + pin;
  setTimeout(() => fillZoning(document.getElementById(id), pin, r), 0);
  return `<details class="pc" open id="${id}"><summary>Zoning &amp; units allowed</summary><div class="note">Loading the zoning rules…</div></details>`;
}
async function fillZoning(el, pin, r){
  if (!el) return;
  const city = W_(r.j) || "", zone = W_(r.z) || "", head = `<summary>Zoning &amp; units allowed</summary>`;
  try { await loadZoning(); if (FITMETA && !FIT) await ensureFit().catch(() => {}); }
  catch(e){ el.innerHTML = head + `<div class="note">The zoning rules could not be loaded (${esc(e.message)}).</div>`; return; }
  if (!el.isConnected) return;
  const k = FIT && FIT.at ? FIT.at.get(pin) : undefined, linkFt = k !== undefined ? FIT.lrt[k] : null;
  const u = unitsAllowed(city, zone, r.lot, linkFt), e = u.ez.effective, b = u.ez.baseZoning;
  if (!b) { el.innerHTML = head + `<div class="note">${esc(zone || "No zone on record")}${city ? " · " + esc(city) : ""}: this zone's rules are not in the zoning data yet. Check the city code.</div>`; return; }
  const den = b.density || {}, lot = r.lot || 0, mi = u.radius === 1320 ? "¼ mile" : u.radius === 2640 ? "½ mile" : num_(u.radius) + " ft";
  const per = m => `1 per ${num_(+m)} sq ft of lot`, src = e.sourceOfUnits || "", m1 = src.match(/^zone:1-per-(\d+)/);
  let units, how;
  if (e.maxUnits == null) {
    units = "No maximum";
    how = "Limited by height, setbacks and hardscape" + (den.minPerAcre ? `; at least ${Math.ceil(lot / 43560 * den.minPerAcre)} (minimum ${den.minPerAcre} per acre)`
          : den.minSfPerUnit ? `; at least ${Math.max(1, Math.ceil(lot / den.minSfPerUnit))} (${per(den.minSfPerUnit)})` : "") + ".";
  } else {
    units = `${e.maxUnits} home${e.maxUnits === 1 ? "" : "s"}`;
    how = "Set by " + (m1 ? per(m1[1]) : src === "zone:transit" ? "the near-transit count" : src === "zone:affordable" ? "the count with affordable homes"
          : src === "zone:per-lot" ? "the per-lot count" : "the state middle-housing floor (HB 1110)") + ".";
    if (den.perLot) how += ` The zone allows the greater of ${den.perLot} per lot and ${per(den.sfPerUnit)}` + (den.transitPerLot && den.transitPerLot !== den.perLot
          ? `; within ${mi} of Link ${den.transitPerLot} per lot${den.transitSfPerUnit ? ` and ${per(den.transitSfPerUnit)}` : ""}` : "")
          + (den.affordablePerLot ? `; ${den.affordablePerLot} per lot with 2 affordable homes` : "") + ".";
    if (e.maxUnitsStackedFlats) how += ` Up to ${e.maxUnitsStackedFlats} as stacked flats (${per(den.stackedFlatSfPerUnit)}).`;
  }
  const transit = linkFt != null ? `Link station ${num_(linkFt)} ft away: ${u.near ? `within ${mi}, so the near-transit count applies` : `beyond ${mi}`}.`
        : "Distance to Link is not loaded for this ZIP, so the near-transit count is not checked.";
  const row = (kk, v) => v || v === 0 ? `<dt>${esc(kk)}</dt><dd>${v}</dd>` : "";
  const sb = [e.frontSetback != null ? `front ${e.frontSetback} ft` : "", e.rearSetback != null ? `rear ${e.rearSetback} ft` : "", e.leftSetback != null ? `sides ${e.leftSetback} ft` : ""].filter(Boolean).join(" · ");
  el.innerHTML = head + `
    <div class="pc-chips">${`<div><b>${esc(units)}</b><span>allowed</span></div>`}${`<div><b>${esc(zone)}</b><span>${esc(city)}</span></div>`}</div>
    <p class="note">${esc(how)} ${esc(transit)}${city === "Seattle" ? " RapidRide stops also count as major transit in Seattle and are not measured here yet." : ""}</p>
    <dl class="site">
      ${row("Setbacks", esc(sb))}
      ${row("Height", e.maxHeightFt != null ? esc(`${e.maxHeightFt} ft${e.maxStories ? `, ${e.maxStories} stories` : ""}`) : "")}
      ${row(city === "Shoreline" ? "Hardscape" : "Lot coverage", e.maxLotCoverage != null ? `${e.maxLotCoverage}%` : "")}
      ${row("Floor area ratio", e.maxFAR != null ? String(e.maxFAR) : "none (density, height and hardscape govern)")}
      ${row("ADUs", e.aduAllowed !== false ? esc(`2 per lot (HB 1337)${e.aduMaxSqFt ? `, up to ${num_(e.aduMaxSqFt)} sq ft each` : ""}`) : "not allowed")}
      ${row("Parking", e.parkingPerUnit != null ? esc(`${e.parkingPerUnit} per home`) : "")}
    </dl>
    <div class="note">Source: <a href="${esc(b.codeURL || "")}" target="_blank" rel="noopener">${esc(b.fullName || zone)}</a>, verified ${esc(b.verifiedDate || "")}${
      (b._unverified || []).length ? ` · not yet verified: ${esc(b._unverified.join(", "))}` : ""}. Critical areas on the lot can cut the count; the screen card measures them.</div>`;
}
'''

A = "async function propCard(el, pins, ctx){"
assert s.count(A) == 1
s = s.replace(A, BLOCK + A)
T = "<div><b>${B.length || 0}</b><span>Buildings on parcel</span></div></div>"
assert s.count(T) == 1
s = s.replace(T, T + "\n    ${zoneSlot(pin, r)}")
assert "</script" not in s[s.index('<script type="text/plain" id="app">') + 10: s.index("</script>", s.index('<script type="text/plain" id="app">'))].lower()
open(p, "w", encoding="utf-8").write(s)
print("patched", p)

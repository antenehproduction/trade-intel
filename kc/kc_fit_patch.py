"""Writes kc/fit_patch.json: site-fit criteria in "Find properties" (apply after clicks_patch.json).
  python kc/kc_fit_patch.py <page with fav + d4d + county + deals + cards + clicks patches applied>
  python kc/kc_apply_patch.py <page> kc/fit_patch.json
Publish data/kc/county_out/s/ as s/ next to the page (fit.gz.txt, zips.json, meta.json from kc_site_fit.py).
New filters (each a removable chip, and understood in plain words):
  lot coverage at most N% (house), corner lot, alley access, at least N ft from school property, near transit (1/4 mi to a bus
  stop or 1/2 mi to Link), flat (no Assessor topography, steep-slope or landslide flag), house position with an open strip
  (ranked: to one side, else at the back, else at the front), if built: condition poor to good and not built in the last
  10 years, and lot-split potential (sorted: lots at least twice the zone's minimum first).
Searches with ZIP codes draw the ZIP outlines on the map. Property cards and the CSV show the site-fit facts."""
import json, sys

page = open(sys.argv[1], encoding="utf-8").read().split("\n")


def line(prefix):
    hits = [l for l in page if l.startswith(prefix)]
    assert len(hits) == 1, (prefix, len(hits))
    return hits[0]


def swap(prefix, old, new):
    l = line(prefix); assert old in l, (prefix, old)
    return {"replace": [l], "lines": [l.replace(old, new)]}


PARSE = r"""  // site fit (north Seattle / Shoreline ZIPs): coverage, house position, corner, alley, schools, transit, flat
  FITNOTE = "";
  take(/\bif\s+(?:there(?:'s|\s+is)\s+)?(?:an?\s+)?existing\s+(?:sfh|house|home|single[- ]family(?:\s+(?:home|house|residence))?)(?:\s+on\s+the\s+(?:lot|property))?\b/, () => {});
  take(/\b(?:below|here)\s+(?:is|are)\s+(?:the\s+)?(?:details?|criteria|specs?)\b\s*[-:]?/, () => {});
  take(/\blocation\b/, () => {}); take(/\bzip\s*codes?\b\s*:?/, () => {});
  take(/\bzon(?:e|es|ing)\s*:\s*([a-z]{1,4}[- ]?\d{0,3}[a-z]?(?:\s*(?:,|or|\/|and)\s*[a-z]{1,4}[- ]?\d{0,3}[a-z]?)*)/, (m, list) => {
    F.zones = [...(F.zones || []), ...list.split(/\s*(?:,|or|\/|and)\s*/).filter(Boolean).map(z => z.toUpperCase().replace(/\s/g, ""))]; });
  take(/\b(min(?:imum)?|max(?:imum)?)?\s*lot\s*size\s*:?\s*(?:of\s+)?(\d[\d,]*)\s*(?:sf|sq\.?\s*ft|square\s*feet|sqft)?(\s*(?:\+|or more|and up|or less|max))?/, (m, mm, n, post) => {
    F[/^max/.test(mm || "") || /less|max/.test(post || "") ? "lotMax" : "lotMin"] = +String(n).replace(/,/g, ""); });
  take(/\btrees?\s*:?\s*(?:preferably\s+)?(?:no|none|few|minimal)\b|\b(?:no|few|without|minimal)\s+(?:big\s+|large\s+)?trees?\b|\btrees?\b/, () => { FITNOTE = "Tree cover is not in the data yet, so trees were not checked."; });
  take(/\b(\d{2,4})\s*(?:ft|feet|foot|')\s*(?:away\s+)?(?:from|of)\s+(?:an?\s+|the\s+|any\s+)?schools?(?:\s+zones?)?(?:\s*:?\s*yes)?/, (m, n) => { F.schoolMin = +n; });
  take(/\baway\s+from\s+(?:an?\s+|the\s+|any\s+)?schools?(?:\s+zones?)?\b|\bnot\s+(?:near|next\s+to|by)\s+(?:a\s+)?schools?\b/, () => { if (F.schoolMin == null) F.schoolMin = 500; });
  take(/\b(?:easy|good|close|quick|walkable)?\s*(?:access\s+to|near(?:by)?|close\s+to|walk(?:ing)?\s+(?:distance\s+)?to)?\s*(?:public\s+(?:transit|transportation)|transit|bus(?:\s+(?:stops?|lines?|routes?))?|light\s+rail)\b(?:\s+access)?/, () => { F.transit = true; });
  take(/\b(?:should\s+)?(?:not\s+|no\s+)?cover(?:s|ing)?\s+(?:more\s+than|over|above|less\s+than|under|at\s+most|max(?:imum)?(?:\s+of)?)\s*(\d{1,2})\s*%(?:\s+of\s+(?:the\s+)?(?:total\s+)?lot(?:\s+size|\s+area)?)?/, (m, n) => { F.covMax = +n; });
  take(/\b(?:lot\s+)?coverage\s*(?:under|below|less\s+than|at\s+most|max(?:imum)?|of|<|≤|:)?\s*(\d{1,2})\s*%|\b(\d{1,2})\s*%\s*(?:lot\s+)?coverage\b/, (m, a, b) => { F.covMax = +(a || b); });
  take(/\bcorn(?:er)?\s+lots?\b|\bcorner\b/, () => { F.corner = true; });
  take(/\ball?e+y?\s*ways?\b|\balleys?\b|\balee\b|\brear\s+access\b/, () => { F.alley = true; });
  take(/\bflat(?:\s+(?:slope|lot|land|ground|terrain))?\b|\blevel\s+lot\b/, () => { F.flat = true; });
  take(/\b(?:condition|shape)\s+(?:can\s+be|could\s+be|of|is)\s+[^\n.]*?(?:rent\w*|okay|\bok\b|fine|any\b)[^\n.]*/, () => { F.houseCond = [1, 2, 3, 4]; F.notNew = true; });
  take(/\blocated\s+(?:on|at|to|toward|towards)\s+(?:the\s+)?(?:one\s+)?(?:back|rear|front|side)(?:\s+side)?(?:\s+of\s+the\s+(?:property|lot)(?:\s+line)?)?|\b(?:house|home)\s+(?:on|at|to)\s+(?:the\s+)?(?:one\s+)?(?:side|back|rear|front)\b|\bside[- ]to[- ]side\b/, () => { F.housePos = "open"; });
  take(/\b(?:potential|room|space|able)\s+(?:to|for)\s+(?:a\s+)?(?:lot[- ]?)?split\w*|\bsplit\s+potential\b/, () => { F.split = true; });"""

JS = r"""// ---------- site fit: coverage, house position, corner, alley, schools, transit (kc_site_fit.py, s/ next to the page) ----------
let FIT = null, FITMETA = null, ZIPOUT = null, FITNOTE = "";
getJSON("s/meta.json").then(m => { FITMETA = m; }).catch(() => {});
const FITKEYS = ["covMax", "corner", "alley", "schoolMin", "transit", "flat", "housePos", "split"];
const fitKeys = F => FITKEYS.some(k => F[k] != null && F[k] !== false);
async function ensureFit(){
  if (FIT) return FIT;
  const o = await fetchGz("s/fit.gz.txt");
  o.at = new Map(o.pin.map((p, k) => [p, k])); FIT = o; return FIT;
}
// minimum lot size by zone (Seattle Neighborhood Residential, Lake Forest Park RS): lot-split by right needs twice this
function minLot(z){ z = String(z || "").toUpperCase(); const m = z.match(/^NR([123])/); if (m) return {1: 9600, 2: 7200, 3: 5000}[m[1]];
  const n = z.match(/^RS\s*-?(\d{4,5})/); if (n) return +n[1]; const r = z.match(/^R-?(\d+)/); if (r) return Math.round(43560 / +r[1]); return 5000; }
const POSR = {S: 0, V: 0, B: 1, F: 2};
function fitRank(ix, i){ const k = FIT && FIT.at.get(ix.pin[i]); return k == null ? 9 : (POSR[FIT.pos[k]] ?? 3); }
function fitSplit(ix, i){ return (ix.lot[i] || 0) >= 2 * minLot(ix.W[ix.z[i]]) ? 0 : 1; }
const ftmi = ft => ft >= 2640 ? (ft / 5280).toFixed(1) + " mi" : num_(ft) + " ft";
function fitBits(pin, ix, i){
  const k = FIT && FIT.at.get(pin); if (k == null) return [];
  const p = FIT.pos[k], b = [];
  b.push(p === "V" ? "vacant" : p === "S" ? `house to one side · ${FIT.gs[k]} ft open strip` : p === "B" ? `house at back · ${FIT.gf[k]} ft open in front`
    : p === "F" ? `house at front · ${FIT.gr[k]} ft open behind` : p === "C" ? "house in the middle (no open strip)" : "house position unknown");
  if (p !== "V") b.push(`${FIT.cov[k]}% lot coverage${FIT.ce[k] ? " (est.)" : ""}`);
  if (FIT.cor[k]) b.push("corner lot"); if (FIT.aly[k]) b.push("alley");
  b.push(`school ${FIT.sch[k] >= 9999 ? "over 1.8 mi" : ftmi(FIT.sch[k])}`, `bus stop ${FIT.bus[k] >= 9999 ? "over 1.8 mi" : ftmi(FIT.bus[k])}`);
  if (FIT.lrt[k] <= 5280) b.push(`Link ${ftmi(FIT.lrt[k])}`);
  if (FIT.topo[k]) b.push([FIT.topo[k] & 1 ? "topography flag" : "", FIT.topo[k] & 2 ? "steep slope" : "", FIT.topo[k] & 4 ? "landslide" : ""].filter(Boolean).join(", "));
  else b.push("flat (no slope flag)");
  if (ix && i != null) { const ml = minLot(ix.W[ix.z[i]]); b.push((ix.lot[i] || 0) >= 2 * ml ? `split by right (≥ 2 × ${num_(ml)} sf)` : "split: unit-lot / middle housing only"); }
  return b;
}
function fitLine(pin, ix, i){ if (!FIT || !FIND.F || !fitKeys(FIND.F)) return ""; const b = fitBits(pin, ix, i); return b.length ? `<br><span class="sub">${esc(b.join(" · "))}</span>` : ""; }
function fitHTML(pin){
  if (!FIT || FIT.at.get(pin) == null) return "";
  const ix = CIXOBJ, i = ix ? ix.byPin().get(pin) : undefined;
  return `<div class="fitbox"><span class="label">Site fit</span><p>${esc(fitBits(pin, ix, i).join(" · "))}</p><p class="note">Coverage and house position from OpenStreetMap building outlines; corner and alley from the gaps between lot lines; distances to school property, bus stops and Link stations.</p></div>`;
}
function fitCols(pin, ix, i){
  const k = FIT && FIT.at.get(pin); if (k == null) return ["", "", "", "", "", "", "", "", "", ""];
  return [{S: "To one side", B: "At back", F: "At front", C: "Middle", V: "Vacant", "?": "Unknown"}[FIT.pos[k]], Math.max(FIT.gs[k], FIT.gf[k], FIT.gr[k], 0) || "",
    FIT.pos[k] === "V" ? 0 : FIT.cov[k], FIT.cor[k] ? "Yes" : "", FIT.aly[k] ? "Yes" : "", FIT.sch[k], FIT.bus[k], FIT.lrt[k], FIT.topo[k] ? "Yes" : "", fitSplit(ix, i) ? "Unit lot / middle housing" : "By right"];
}
const FITCOLS = ["House position", "Open strip ft", "Lot coverage %", "Corner", "Alley", "School ft", "Bus stop ft", "Link ft", "Slope flag", "Split"];
// ZIP outlines on the map whenever a search names ZIP codes (the drawn search area)
const zipLayer = L.layerGroup().addTo(map);
async function drawZips(zips){
  zipLayer.clearLayers(); if (!zips || !zips.length) return;
  try { ZIPOUT = ZIPOUT || await getJSON("s/zips.json"); } catch(e) { return; }
  zips.forEach(z => (ZIPOUT[z] || []).forEach(r => L.polygon(r, {color: css("--accent"), weight: 2, dashArray: "8 5", fillOpacity: .03, interactive: false})
    .bindTooltip(z, {permanent: false}).addTo(zipLayer)));
}
"""

CSS = r"""/* site fit */
.fitbox{border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin:0 0 10px;font-size:13px}
.fitbox p{margin:4px 0 0}"""

FITCHIPS = r"""  if (F.covMax != null) c.push(["covMax", `House covers ≤ ${F.covMax}% of lot`]);
  if (F.housePos) c.push(["housePos", "Open strip: house to one side, else at the back, else at the front"]);
  if (F.corner) c.push(["corner", "Corner lot"]);
  if (F.alley) c.push(["alley", "Alley access"]);
  if (F.flat) c.push(["flat", "Flat (no topography, steep-slope or landslide flag)"]);
  if (F.schoolMin != null) c.push(["schoolMin", `≥ ${num_(F.schoolMin)} ft from school property`]);
  if (F.transit) c.push(["transit", "≤ ¼ mi to a bus stop or ½ mi to Link"]);
  if (F.houseCond) c.push(["houseCond", "If built: poor to good condition"]);
  if (F.notNew) c.push(["notNew", "If built: not built in the last 10 years"]);
  if (F.split) c.push(["split", "Lot-split potential (by-right splits first)"]);"""

LOOP = r"""    if (fitOn) { const k = FIT.at.get(ix.pin[i]); if (k == null) { fitMiss++; continue; }
      const built = FIT.pos[k] !== "V";
      if (F.covMax != null && built && FIT.cov[k] > F.covMax) continue;
      if (F.corner && !FIT.cor[k]) continue;
      if (F.alley && !FIT.aly[k]) continue;
      if (F.schoolMin != null && FIT.sch[k] < F.schoolMin) continue;
      if (F.transit && !(FIT.bus[k] <= 1320 || FIT.lrt[k] <= 2640)) continue;
      if (F.flat && (FIT.topo[k] || (f & 4))) continue;
      if (F.housePos && built && !"SBF".includes(FIT.pos[k])) continue; }
    if (F.houseCond && ix.nb[i] && ix.cd[i] && !F.houseCond.includes(ix.cd[i])) continue;
    if (F.notNew && ix.nb[i] && (ix.yb[i] || 0) >= THISYR - 10) continue;"""

SHOWFIND = r"""  if (fitKeys(F)) { try { await ensureFit(); } catch(e) { fnote("The site-fit data could not be loaded. Reload the page to try again.", true); renderFind(null); return; } }
  const r = await runFind(F);"""

FNOTE = line('  fnote(`${r.total.toLocaleString("en-US")} parcels match')
patch = [
    {"after": line(".mylist .sub b{"), "lines": CSS.split("\n")},
    {"before": line("  // my lists: saved deals (grade, strategy tags) and the not-interested list"), "lines": PARSE.split("\n")},
    {"before": line('  if (F.inView) c.push(["inView", "In map view"]);'), "lines": FITCHIPS.split("\n")},
    {"replace": [line("    if (inArea && !inArea(lat, lng)) continue;")], "lines": [line("    if (inArea && !inArea(lat, lng)) continue;")] + LOOP.split("\n")},
    {"replace": [line("  const inArea = F.areas && F.areas.length ? areaTest(F.areas) : null; let rejN = 0;")], "lines": [
        "  const inArea = F.areas && F.areas.length ? areaTest(F.areas) : null; let rejN = 0;",
        "  const fitOn = fitKeys(F) && !!FIT; let fitMiss = 0;"]},
    {"replace": [line("    near: (a, b) => a.d - b.d};")], "lines": [line("    near: (a, b) => a.d - b.d};"),
        "  if (FIT) S.fit = (a, b) => (fitRank(ix, a.i) - fitRank(ix, b.i)) || (F.split ? fitSplit(ix, a.i) - fitSplit(ix, b.i) : 0)",
        "    || ((FIT.cov[FIT.at.get(ix.pin[a.i])] || 0) - (FIT.cov[FIT.at.get(ix.pin[b.i])] || 0)) || ((ix.lot[b.i] || 0) - (ix.lot[a.i] || 0));"]},
    swap("  const sort = F.sort && S[F.sort] ? F.sort : near ?", "F.sort : near ?", "F.sort : (F.housePos || F.split) && FIT ? \"fit\" : near ?"),
    swap("  return {rows: F.limit", "sort, near, rejN}", "sort, near, rejN, fitMiss}"),
    {"replace": [line("  const r = await runFind(F);")], "lines": SHOWFIND.split("\n")},
    {"after": FNOTE, "lines": [
        "  if (fitKeys(F) || FITNOTE) fnote(document.getElementById(\"findNote\").innerHTML + (fitKeys(F) ? ` Site-fit checks cover ${FITMETA ? FITMETA.zips.length : 13} ZIP codes (north Seattle and Shoreline)${r.fitMiss ? `; ${r.fitMiss.toLocaleString(\"en-US\")} parcels outside them were left out` : \"\"}. Lot coverage and house position come from OpenStreetMap outlines, so a missing or out-of-date outline can misplace a house.` : \"\") + (FITNOTE ? \" \" + FITNOTE : \"\"));"]},
    {"replace": [line("  findLayer.clearLayers();")], "lines": ["  findLayer.clearLayers(); drawZips(FIND.F && FIND.F.zips);"]},
    swap('      <span class="sub">${ix.lot[i] ? num_(ix.lot[i]) + " sf lot" : ""}', '</span></span>', '</span>${fitLine(ix.pin[i], ix, i)}</span>'),
    # property card: site-fit box under the deal bar (loads the fit file for parcels in its ZIPs)
    {"replace": [line("  if (!el || !el.isConnected) return;")], "lines": [
        "  if (!el || !el.isConnected) return;",
        "  if (FITMETA && !FIT && FITMETA.zips.some(z => String(b0.addr || r.a || ctx.addr || \"\").trim().endsWith(z))) { try { await ensureFit(); } catch(e) {} if (!el.isConnected) return; }"]},
    {"replace": [line("    ${dealBar(pin,")], "lines": [line("    ${dealBar(pin,"), "    ${fitHTML(pin)}"]},
    # CSV: site-fit columns
    swap('    "Grade", "Condition", "Assessed land"', '"Lat", "Lng", "Assessor"];', '"Lat", "Lng", "Assessor", ...(FIT ? FITCOLS : [])];'),
    swap("      ix.y[i] / 1e5, ix.x[i] / 1e5, `https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr=${ix.pin[i]}`].map(q).join(\",\"); });",
         "ParcelNbr=${ix.pin[i]}`].map(q)", "ParcelNbr=${ix.pin[i]}`, ...(FIT ? fitCols(ix.pin[i], ix, i) : [])].map(q)"),
    # Ask Claude: the same keys
    swap(' "inView": bool (only what is on the map now), "includePublic": bool,', '"includeRejected": bool,',
         '"includeRejected": bool, "covMax": % (house footprint / lot), "corner": bool, "alley": bool, "schoolMin": feet from school property, '
         '"transit": bool (1/4 mi to a bus stop or 1/2 mi to Link), "flat": bool, "housePos": "open" (house to one side, back or front leaving an open strip), '
         '"houseCond": [1..4] (applies only if a house exists), "notNew": bool (if a house exists, not built in the last 10 years), "split": bool (lot-split potential),'),
    swap('      "valMin","valMax"', '"rejected","includeRejected",', '"rejected","includeRejected","covMax","corner","alley","schoolMin","transit","flat","housePos","houseCond","notNew","split",'),
    swap("const FEX = [", 'const FEX = [', 'const FEX = ["NR zone, 7,000+ sf lots in 98117 98103 98125, house covers under 30% and sits to the side or back, flat, alley, 500 ft from schools, near transit", '),
    {"before": "function buildLegend(){", "lines": JS.split("\n") + [""]},
]
json.dump(patch, open("kc/fit_patch.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("wrote kc/fit_patch.json", len(patch), "entries")

"""Writes kc/county_patch.json: countywide parcels for the build map (apply with kc_apply_patch.py after d4d_patch.json).
  python kc/kc_county_patch.py <page with fav + d4d patches applied>
Adds: property cards for every King County parcel (c/<cell>.gz.txt from kc_county_details.py), clickable lot lines countywide
from zoom 16, exact-address search over all parcels (x/ index), and "Find properties": a plain-language search ("teardowns in
Burien under $600k on 7,000+ sf lots") parsed in the page, with an optional "Ask Claude" step (artifact `sample` capability)
for wording the parser does not understand, results on the map and as a list, and CSV download (`downloads` capability)."""
import json, sys

page = open(sys.argv[1], encoding="utf-8").read().split("\n")


def block(start):
    """exact lines of a top-level function from its first line to its closing brace"""
    i = page.index(start); j = next(k for k in range(i + 1, len(page)) if page[k] == "}")
    return page[i:j + 1]


def line(prefix):
    return next(l for l in page if l.startswith(prefix))


CSS = r"""/* countywide parcels + plain-language find */
.findbox textarea{font:inherit;color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:7px 9px;width:100%;resize:vertical;min-height:52px;box-sizing:border-box}
.findbox textarea:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.findbtn{font:inherit;font-weight:600;font-size:13px;color:var(--bg);background:var(--accent);border:0;border-radius:6px;padding:6px 14px;cursor:pointer}
.findbtn[disabled]{opacity:.55;cursor:progress}
.findacts{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.findex{display:flex;gap:6px;flex-wrap:wrap}
.findex button{font:inherit;font-size:12px;color:var(--muted);background:none;border:1px dashed var(--line);border-radius:999px;padding:2px 9px;cursor:pointer}
.findex button:hover{color:var(--ink);border-color:var(--muted)}
.fchip{display:inline-flex;align-items:center;gap:5px;font-size:12px;border:1px solid var(--line);background:var(--chip);border-radius:999px;padding:2px 4px 2px 9px}
.fchip button{background:none;border:0;color:var(--muted);cursor:pointer;font:inherit;padding:0 4px;line-height:1}
.fchip button:hover{color:var(--ink)}
.findlist{max-height:46vh;overflow:auto;border-top:1px solid var(--line);margin:0 -10px}
.findlist .item{padding:7px 10px;grid-template-columns:10px 1fr auto}
.findlist .yr{text-align:right;white-space:nowrap}
.findwarn{color:var(--warn)}
.cmark{background:none;border:0}"""

BOX = r"""        <div class="favbox findbox" id="findBox">
          <div class="row"><span class="label">Find properties · all King County <span class="n" id="findCount"></span></span><button type="button" class="linkbtn" id="findFit" hidden>Zoom to results</button></div>
          <textarea id="findQ" rows="2" placeholder="Describe what you want, e.g. teardowns in Burien under $600k on 7,000+ sf lots" aria-label="Describe the properties to find"></textarea>
          <div class="findacts"><button type="button" class="findbtn" id="findGo">Find</button><button type="button" class="linkbtn" id="findAI" hidden>Ask Claude to read it</button><button type="button" class="linkbtn" id="findCsv" hidden>Download CSV</button><button type="button" class="linkbtn" id="findClear" hidden>Clear</button></div>
          <div class="findex" id="findEx"></div>
          <div class="chips" id="findChips"></div>
          <p class="note" id="findNote" hidden></p>
          <div class="findlist" id="findList" role="list"></div>
        </div>"""

LAYER = r"""      <label><input type="checkbox" id="lyFind" checked> Find results</label>"""

FIND_PARCEL = r"""async function findParcel(pin, lat, lng){
  DICT = DICT || await getJSON("c/dict.json");
  const cx = Math.floor(lng / CCELL), cy = Math.floor(lat / CCELL);
  for (const [dx,dy] of [[0,0],[1,0],[-1,0],[0,1],[0,-1],[1,1],[1,-1],[-1,1],[-1,-1]]) {
    try { const d = await ccell(cx+dx, cy+dy); if (d[pin]) return d[pin]; } catch(e) { /* cell has no file */ }
  }
  // the point was far from the parcel: find its cell through the countywide index
  const ix = await cIndex().catch(() => null), i = ix ? ix.byPin().get(pin) : undefined;
  if (i === undefined) return null;
  const d = await ccell(Math.floor(ix.x[i] / 1e5 / CCELL), Math.floor(ix.y[i] / 1e5 / CCELL)).catch(() => ({}));
  return d[pin] || null;
}""".split("\n")

SHOW_HITS = r"""function showHits(v){
  const box = document.getElementById("addrHits"), isAddr = /^\s*\d+\s+\S/.test(v);
  let hits = isAddr ? addrMatches(v).slice(0, 6) : [];
  if (isAddr && hits.length < 6) {
    if (CIXREADY) { const have = new Set(hits.map(h => h.pin).filter(Boolean)); hits = hits.concat(countyAddrHits(v, 6 - hits.length, have)); }
    else cIndex().then(() => { if (document.getElementById("q").value === v) showHits(v); }).catch(() => {});
  }
  box.innerHTML = hits.map((m, i) => `<button type="button" data-hit="${i}">Go to ${esc(m.label)}<span>${esc(m.jur || "")}${m.kind === "proj" ? " · project site" : " · parcel"}</span></button>`).join("")
    + (isAddr && !CIXREADY && hits.length < 6 ? `<p class="note">Searching every King County address…</p>` : "");
  box.onclick = e => { const b = e.target.closest("[data-hit]"); if (b) openMatch(hits[+b.dataset.hit]); };
  return hits;
}""".split("\n")

JS = r"""// ---------- Countywide parcels: every King County parcel (cards, lot lines, address search, plain-language find) ----------
// c/<cx>_<cy>.gz.txt: packed records per 0.08 deg cell (+ a address, zp ZIP, ct city, g outline); x/meta.json + x/<n>.gz.txt: search index
const CCELL = 0.08;
async function fetchGz(u){
  const r = await fetch(u); if (!r.ok) throw new Error(r.status + " " + u);
  // files are gzip, published as base64 text (.gz.txt) because the artifact host serves only web file types
  let b = new Uint8Array(await r.arrayBuffer());
  if (b[0] === 0x48 && b[1] === 0x34 && b[2] === 0x73) { const s = atob(new TextDecoder().decode(b).trim()); b = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i); }  // "H4s" = base64 gzip
  if (b[0] === 0x1f && b[1] === 0x8b) return JSON.parse(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).text());
  return JSON.parse(new TextDecoder().decode(b));  // served already decompressed
}
const CELLS = new Map();  // keep the 24 most recent cells in memory
function ccell(cx, cy){
  const k = `${cx}_${cy}`;
  if (CELLS.has(k)) { const p = CELLS.get(k); CELLS.delete(k); CELLS.set(k, p); return p; }
  const p = fetchGz(`c/${k}.gz.txt`); CELLS.set(k, p); p.catch(() => CELLS.delete(k));
  if (CELLS.size > 24) CELLS.delete(CELLS.keys().next().value);
  return p;
}
const decRing = g => { const out = []; let x = g[0], y = g[1]; out.push([y / 1e6, x / 1e6]);
  for (let i = 2; i < g.length; i += 2) { x += g[i]; y += g[i + 1]; out.push([y / 1e6, x / 1e6]); } return out; };

// search index (loaded once, on the first address search or Find)
let CIX = null, CIXREADY = false;
function cIndex(){
  if (CIX) return CIX;
  CIX = (async () => {
    const meta = await getJSON("x/meta.json");
    const parts = await Promise.all(Array.from({length: meta.parts}, (_, i) => fetchGz(`x/${i}.gz.txt`)));
    const ix = {meta, W: meta.words, F: meta.flags};
    meta.cols.forEach(k => { ix[k] = parts.length === 1 ? parts[0][k] : [].concat(...parts.map(p => p[k])); });
    ix.n = ix.pin.length;
    let byPin = null, na = null, zn = null;
    ix.byPin = () => byPin || (byPin = new Map(ix.pin.map((p, i) => [p, i])));
    ix.na = () => na || (na = ix.a.map(normAddr));
    ix.zn = () => zn || (zn = ix.W.map(w => String(w).toUpperCase().replace(/[\s\-]/g, "")));
    CIXREADY = true; return ix;
  })();
  CIX.catch(() => { CIX = null; });
  return CIX;
}
function countyAddrHits(q, max, have){
  const ix = CIXREADY ? cIndexSync() : null; if (!ix) return [];
  const k = normAddr(q); if (!/^\d+\s+\S/.test(k)) return [];
  const na = ix.na(), out = [], pre = [];
  for (let i = 0; i < ix.n && out.length < max; i++) {
    const a = na[i]; if (!a || have.has(ix.pin[i])) continue;
    if (a === k) out.push(i); else if (pre.length < max && a.startsWith(k + " ")) pre.push(i);
  }
  return out.concat(pre).slice(0, max).map(i => ({kind:"county", pin:ix.pin[i], label:ix.a[i], jur:ix.W[ix.ct[i]] || "King County", lat:ix.y[i] / 1e5, lng:ix.x[i] / 1e5}));
}
let CIXOBJ = null; CIX_ready_hook: { /* resolved index kept for sync use */ }
const cIndexSync = () => CIXOBJ;
const _cIndex = cIndex; cIndex = undefined;

// ---------- lot lines countywide (zoom 16+), click any lot for its property card ----------
const cLots = L.layerGroup().addTo(map); let cLotGen = 0;
async function drawCountyLots(){
  const gen = ++cLotGen; cLots.clearLayers();
  if (!lyOn.parcels || map.getZoom() < 16) return;
  const b = map.getBounds(), bp = b.pad(.15);
  DICT = DICT || await getJSON("c/dict.json").catch(() => null);
  const shoreline = LY.parcels ? "Shoreline" : null;  // Shoreline's own lot-line layer already covers the city
  for (let cx = Math.floor(b.getWest() / CCELL); cx <= Math.floor(b.getEast() / CCELL); cx++)
    for (let cy = Math.floor(b.getSouth() / CCELL); cy <= Math.floor(b.getNorth() / CCELL); cy++) {
      let d; try { d = await ccell(cx, cy); } catch(e) { continue; }
      if (gen !== cLotGen) return;
      let n = 0;
      for (const pin in d) {
        const r = d[pin]; if (!r.g) continue;
        if (!bp.contains([r.g[1] / 1e6, r.g[0] / 1e6])) continue;
        if (shoreline && W_(r.ct) === shoreline) continue;
        const ll = decRing(r.g);
        const pg = L.polygon(ll, {renderer:RB.lots, color:css("--lot"), weight:1, fill:true, fillOpacity:.02});
        pg.on("click", ev => { L.DomEvent.stop(ev); const c = pg.getBounds().getCenter(); openParcel(pin, c.lat, c.lng, r.a || ""); });
        cLots.addLayer(pg); if (++n > 6000) break;
      }
    }
}
map.on("moveend", drawCountyLots);
document.getElementById("lyParcel").addEventListener("change", drawCountyLots);
setTimeout(drawCountyLots, 0);

// ---------- Find properties: plain-language search over every parcel ----------
const FCAT = {VL:["Vacant land","VL"], TD:["Teardown / rebuild","TD"], LS:["Lot split / middle housing","LS"], FX:["Fixer / value-add","FX"]};
const NONRES = /^(NC|C\d|CB|BN|BC|MUR|MB|NB|CBD|DMC|DMR|SM|MU|TC|IB|IG|IC|UV|CM|MR|NCC|RB|BP|GC|I\d|IG|M\d|MIC|O\b)/;
const MULTIZ = /^(LR|MR|HR|R-?(12|18|24|48)|RM|MF|R-?(8|9|10)\b|RMF|RMH)/;
const PUBLIC_USE = /Right of Way|Utility|Park|School|Church|Govern|Cemetery|Open Space|Golf|Common Area|Easement|Tideland|Water Body|Reserve|Mining|Forest|Agricultur|Transportation|Terminal|Hospital|Military|Shell Structure/i;
const THISYR = new Date().getFullYear();
function catsOf(ix, i){
  const z = ix.W[ix.z[i]] || "", use = ix.W[ix.u[i]] || "", nb = ix.nb[i] || 0, lv = ix.lv[i] || 0, iv = ix.iv[i] || 0, tot = lv + iv;
  const share = tot ? lv / tot : 0, lot = ix.lot[i] || 0, yb = ix.yb[i], gr = ix.gr[i], sq = ix.sq[i], un = ix.un[i] || 0, cd = ix.cd[i];
  const nonres = NONRES.test(z) || ix.t[i] === 2, out = [];
  if (ix.pin[i].endsWith("0000") && !nb && ix.t[i] === 3) return ["FX"];
  if (!nb && iv < 25000) out.push("VL");
  // homes built in the last 8 years are never teardowns (new buildings are often not yet in the assessed value)
  if (nb && (yb || 0) < THISYR - 8 && !(ix.fl[i] & 32) && (share >= .8 || iv < 100000 || (yb < 1950 && gr <= 6 && sq < 1300))) out.push("TD");
  if (!nonres && ((yb || 0) < 1990 || !nb) && (lot >= 9000 || (lot >= 6000 && MULTIZ.test(z)))) out.push("LS");
  if ((cd && cd <= 2) || (un >= 2 && un <= 4) || /Duplex|Triplex|4-Plex|Apartment/.test(use) || (nonres && nb) || (yb && yb < 1965 && gr <= 7 && !out.length)) out.push("FX");
  return out;
}
function whyOf(ix, i, cats){
  const lv = ix.lv[i] || 0, iv = ix.iv[i] || 0, tot = lv + iv, out = [];
  if (cats.includes("VL")) out.push(`no house · improvements ${money(iv)}`);
  if (cats.includes("TD")) out.push(tot && lv / tot >= .8 ? `land ${Math.round(100 * lv / tot)}% of value` : iv < 100000 ? `improvements ${money(iv)}` : `${ix.yb[i]} grade ${ix.gr[i]}`);
  if (cats.includes("LS")) out.push(`${num_(ix.lot[i])} sf lot · ${ix.W[ix.z[i]] || "zone n/a"}`);
  if (cats.includes("FX")) out.push(ix.cd[i] && ix.cd[i] <= 2 ? ["", "poor condition", "fair condition"][ix.cd[i]] : (ix.un[i] >= 2 ? `${ix.un[i]} units` : (ix.W[ix.u[i]] || "older, lower grade")));
  return out.join(" · ");
}

// --- the parser: plain words -> filter object (the same object "Ask Claude" returns) ---
const amt = (n, u) => { let v = parseFloat(String(n).replace(/[$,]/g, "")); u = (u || "").toLowerCase();
  if (u === "k" || u === "thousand") v *= 1e3; else if (u === "m" || u === "mm" || u === "million") v *= 1e6; return v; };
const LESS = /(under|below|less than|at most|max(?:imum)?|up to|no more than|<|≤|cheaper than)\s*$/, MORE = /(over|above|more than|at least|min(?:imum)?|bigger than|larger than|>|≥|\+)\s*$/;
function parseFind(text, ix){
  const F = {}, used = [];
  let s = " " + text.toLowerCase().replace(/(\d),(\d{3})/g, "$1$2").replace(/[“”]/g, '"') + " ";
  const take = (re, fn) => { s = s.replace(re, (...m) => { const r = fn(...m); if (r === false) return m[0]; used.push(m[0].trim()); return " "; }); };
  const cmp = (pre, post) => LESS.test(pre) || /^\s*(or less|or under|max|and under|or below)/.test(post || "") ? "max" : MORE.test(pre) || /^\s*(\+|or more|and up|plus|or bigger|or larger)/.test(post || "") ? "min" : null;
  // near an address / within N miles of an address
  take(/\b(?:within\s+([\d.]+)\s*(?:mi|miles?)\s+of|near(?:by)?|around|close to)\s+(\d+\s+[a-z0-9 ]+?(?:\b(?:st|street|ave|avenue|av|way|blvd|boulevard|rd|road|dr|drive|pl|place|ct|court|ln|lane|ter|terrace|hwy|highway|pkwy|loop|cir)\b)(?:\s+(?:n|s|e|w|ne|nw|se|sw)\b)?)/,
    (m, mi, a) => { F.near = {addr: a.trim(), mi: mi ? +mi : .5}; });
  take(/\bwithin\s+([\d.]+)\s*(?:mi|miles?)\b/, (m, mi) => { if (!F.near) F.near = {mi: +mi}; else F.near.mi = +mi; });
  // land share
  take(/\bland(?:\s+value)?\s+(?:is\s+)?(?:over|above|at least|more than|>|≥)?\s*(\d{2})\s*%(?:\s+of(?:\s+the)?\s+(?:assessed\s+)?(?:value|total))?/, (m, p) => { F.landShareMin = +p / 100; });
  // lot size in acres
  take(/(under|below|less than|at most|max|up to|over|above|more than|at least|min|bigger than|larger than)?\s*(?:a\s+)?(half|quarter|third)(?:\s+an?)?\s*[- ]?acres?\b(\s*(?:or more|or less|plus|\+))?/, (m, pre, f, post) => {
    const c = cmp(pre || "", post || "") || "min"; F[c === "max" ? "lotMax" : "lotMin"] = Math.round({half:.5, quarter:.25, third:1 / 3}[f] * 43560); });
  take(/(under|below|less than|at most|max|up to|over|above|more than|at least|min|bigger than|larger than|>|<)?\s*([\d.]+)\s*(\+|or more|or less)?\s*acres?\b/, (m, pre, n, post) => {
    const c = cmp(pre || "", post || "") || "min"; F[c === "max" ? "lotMax" : "lotMin"] = Math.round(+n * 43560); });
  // square feet: lot unless the words around it say house / living area
  take(/(under|below|less than|at most|max|up to|over|above|more than|at least|min|bigger than|larger than|>|<)?\s*(\d[\d.]*)\s*(k)?\s*(\+)?\s*(?:sf|sq\.?\s*ft|square\s*feet|sqft|ft2)\b(\s*(?:or more|or less|plus|and up))?((?:\s+(?:lots?|homes?|houses?|living(?:\s+area)?|buildings?))?)/, (m, pre, n, k, plus, post, after, off) => {
    const v = amt(n, k), ctx = s.slice(Math.max(0, off - 30), off) + " " + (after || "");
    const house = /\b(house|home|living|building|interior|finished)\b/.test(ctx) && !/\blot\b/.test(after || "");
    const c = cmp(pre || "", (plus || "") + (post || "")) || "min";
    F[(house ? "sq" : "lot") + (c === "max" ? "Max" : "Min")] = v;
  });
  // money: sold-price, land, improvements, or total assessed value
  take(/(under|below|less than|at most|max|up to|no more than|over|above|more than|at least|min|cheaper than|>|<)?\s*(\$\s*[\d.]+|[\d.]+\s*(?=k\b|m\b|mm\b|million\b|thousand\b))\s*(k|m|mm|million|thousand)?\b(\s*(?:or less|or more|and under|and up|plus))?/, (m, pre, n, u, post, off) => {
    const v = amt(n, u); if (!(v >= 1000)) return false;
    const ctx = s.slice(Math.max(0, off - 28), off), c = cmp(pre || "", post || "") || "max";
    const key = /sold|sale|bought|paid/.test(ctx) ? "price" : /\bland\b/.test(ctx) ? "land" : /improvement|building value|house value/.test(ctx) ? "imp" : "val";
    F[key + (c === "max" ? "Max" : "Min")] = v;
  });
  // year built / sold
  take(/\b(?:not sold|no sale|unsold|owned|same owner|held)\s+(?:since|for)\s+(\d{4}|\d+\s*(?:years?|yrs?))/, (m, y) => {
    F.soldBefore = /^\d{4}$/.test(y) ? +y * 100 + 1 : (new Date().getFullYear() - parseInt(y)) * 100 + 1; });
  take(/\blong[- ]?(?:term|time)\s+own(?:er|ers|ed|ership)\b/, () => { F.soldBefore = (new Date().getFullYear() - 20) * 100 + 1; });
  take(/\bsold\s+(?:in\s+the\s+last|within(?:\s+the\s+last)?)\s+(\d+)\s*(years?|yrs?|months?)/, (m, n, u) => {
    const d = new Date(); d.setMonth(d.getMonth() - (/^m/.test(u) ? +n : 12 * n)); F.soldAfter = d.getFullYear() * 100 + d.getMonth() + 1; });
  take(/\bsold\s+(?:in|since|after|from)\s+(\d{4})/, (m, y) => { F.soldAfter = +y * 100 + 1; });
  take(/\bsold\s+before\s+(\d{4})/, (m, y) => { F.soldBefore = +y * 100 + 1; });
  take(/\b(?:built\s+)?(?:before|pre-?|prior to|older than|earlier than)\s*(1[89]\d\d|20[0-2]\d)\b/, (m, y) => { F.ybMax = +y - 1; });
  take(/\b(?:built\s+)?(?:after|since|newer than|post-?)\s*(19\d\d|20[0-2]\d)\b/, (m, y) => { F.ybMin = +y + (/after|newer|post/.test(m) ? 1 : 0); });
  take(/\b(?:built\s+in\s+the\s+|from\s+the\s+)?(1[89]\d0|20[0-2]0)'?s\b/, (m, y) => { F.ybMin = +y; F.ybMax = +y + 9; });
  take(/\bbuilt\s+(?:in\s+)?(1[89]\d\d|20[0-2]\d)\b/, (m, y) => { F.ybMin = F.ybMax = +y; });
  // rooms, units, grade, condition
  take(/(\d+)\s*(\+|or more)?\s*(?:bed(?:room)?s?|br|bd)\b/, (m, n) => { F.bdMin = +n; });
  take(/(\d+(?:\.\d+)?)\s*(\+|or more)?\s*(?:bath(?:room)?s?|ba)\b/, (m, n) => { F.baMin = +n; });
  take(/(\d+)\s*(\+|or more)?\s*(?:units?|doors)\b/, (m, n, p) => { F.unMin = +n; if (!p) F.unMax = +n; });
  take(/\bgrade\s*(\d{1,2})\s*(or less|or below|or lower|and below|and under|or more|or better|and up|\+)?/, (m, g, w) => {
    if (/more|better|up|\+/.test(w || "")) F.grMin = +g; else if (w) F.grMax = +g; else F.grMin = F.grMax = +g; });
  take(/\blow[- ]grade\b/, () => { F.grMax = 6; });
  take(/\b((?:very good|poor|fair|average|good)(?:\s*(?:or|and|,|\/)\s*(?:very good|poor|fair|average|good))*)\s+(?:condition|shape)\b/, (m, c) => {
    F.cond = c.split(/\s*(?:\bor\b|\band\b|,|\/)\s*/).map(x => ({poor:1, fair:2, average:3, good:4, "very good":5}[x])).filter(Boolean); });
  take(/\b(bad|rough|run[- ]?down|distressed|neglected)\b(?:\s+condition)?/, () => { F.cond = [1, 2]; });
  // categories (the drive-for-dollars rules)
  const addCat = c => { F.cats = [...new Set([...(F.cats || []), c])]; };
  take(/\b(?:vacant|empty|raw|bare)\s*(?:land|lots?|parcels?)?\b|\bland only\b|\bno (?:house|home|building)\b/, () => addCat("VL"));
  take(/\btear[- ]?downs?\b|\bscrapers?\b|\bknock[- ]?downs?\b|\brebuilds?\b|\bredevelop(?:ment)?\b/, () => addCat("TD"));
  take(/\blot[- ]?splits?\b|\bsplit(?:table|able)?\b|\bsubdivi\w+|\bshort[- ]?plat\w*|\bmiddle[- ]housing\b|\bunit[- ]lot\w*|\b(?:add|build)\s+(?:an?\s+)?(?:adu|dadu)s?\b/, () => addCat("LS"));
  take(/\bfixers?(?:[- ]uppers?)?\b|\bvalue[- ]?add\b|\brehabs?\b|\bflips?\b|\bbrrrr\b|\bcosmetic\b/, () => addCat("FX"));
  // product types
  take(/\bsingle[- ]?family\b|\bsfr\b|\bdetached\b/, () => { F.ptype = "sfr"; });
  take(/\b(duplex|triplex|(?:four|4)[- ]?plex|fourplex|quadplex)(?:es)?\s+or\s+(?:bigger|more|larger|up)\b|\b(2|3|4)\+\s*(?:units?|plex)\b/, (m, w, n) => {
    F.unMin = n ? +n : /^du/.test(w) ? 2 : /^tri/.test(w) ? 3 : 4; F.ptype = "multi"; });
  take(/\bduplex(?:es)?\b/, () => { F.ptype = "duplex"; });
  take(/\btriplex(?:es)?\b/, () => { F.ptype = "triplex"; });
  take(/\b(?:four|4)[- ]?plex(?:es)?\b|\bquadplex\w*\b|\bfourplex\w*\b/, () => { F.ptype = "fourplex"; });
  take(/\b(?:small\s+)?multi[- ]?family\b|\bapartments?\b|\bplexes\b/, () => { F.ptype = "multi"; });
  take(/\bcondos?\b|\bcondominiums?\b/, () => { F.ptype = "condo"; });
  take(/\btown\s?(?:house|home)s?\b/, () => { F.ptype = "townhouse"; });
  take(/\bcommercial\b|\bretail\b|\boffice\b|\bindustrial\b|\bwarehouse\b|\bmixed[- ]use\b/, () => { F.ptype = "commercial"; });
  take(/\bmobile\s+homes?\b|\bmanufactured\b/, () => { F.ptype = "mobile"; });
  take(/\b(?:in|on)\s+(?:the\s+)?(?:map\s+)?view\b|\bon\s+(?:the|this)\s+map\b|\bin\s+this\s+area\b|\bvisible\b/, () => { F.inView = true; });
  // site features
  take(/\b(?:with\s+(?:a\s+)?)?views?\b(?:\s+of\s+(?:the\s+)?(?:water|lake|sound|mountains?|rainier|olympics|city|skyline))?/, () => { (F.flags = F.flags || {}).view = true; });
  take(/\bwater\s?front\b|\blake\s?front\b|\bon the (?:water|lake)\b|\bbeach\s?front\b/, () => { (F.flags = F.flags || {}).waterfront = true; });
  take(/\b(?:no|without|avoid(?:ing)?|exclude|excluding)\s+(?:steep\s+)?(?:slopes?|hazards?|landslide\w*|steep)\b|\bflat\b/, () => { (F.flags = F.flags || {}).slope = false; });
  take(/\b(?:no|without|avoid(?:ing)?|exclude|excluding)\s+(?:wetlands?|streams?|creeks?|critical areas?)\b/, () => { (F.flags = F.flags || {}).wetland = false; });
  take(/\b(?:no|without|avoid(?:ing)?)\s+power\s?lines?\b/, () => { (F.flags = F.flags || {}).power = false; });
  take(/\bsteep\b|\bhillside\b/, () => { (F.flags = F.flags || {}).slope = true; });
  take(/\b(?:include|including|with|incl\.?)\s+(?:public|exempt|tax[- ]exempt|government)\b/, () => { F.includePublic = true; });
  take(/\bnew\s+construction\b|\bnew(?:ly)?\s+built\b/, () => { F.ybMin = new Date().getFullYear() - 3; });
  // sort and count
  take(/\b(?:biggest|largest)\s+lots?\b|\bsort(?:ed)?\s+by\s+lot\b/, () => { F.sort = "lot"; });
  take(/\b(?:cheapest|lowest(?:\s+assessed)?\s+value|least expensive)\b/, () => { F.sort = "value"; });
  take(/\b(?:most|highest)\s+land\s+(?:share|value)\b/, () => { F.sort = "landshare"; });
  take(/\b(?:oldest)\b/, () => { F.sort = "oldest"; });
  take(/\b(?:newest|most recent(?:ly)? sold|recently sold)\b/, m => { F.sort = /sold/.test(m) ? "sold" : "newest"; if (/sold/.test(m) && !F.soldAfter) { const d = new Date(); F.soldAfter = (d.getFullYear() - 1) * 100 + d.getMonth() + 1; } });
  take(/\btop\s+(\d+)\b|\bfirst\s+(\d+)\b/, (m, a, b) => { F.limit = +(a || b); });
  // ZIP codes, cities, zoning codes, street
  take(/\b(98\d{3})\b/g, (m, z) => { F.zips = [...(F.zips || []), z]; });
  const cities = [...new Set(ix.ct.map(c => ix.W[c]).filter(Boolean))].sort((a, b) => b.length - a.length);
  for (const c of cities) { const re = new RegExp("\\b" + c.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "g");
    take(re, () => { F.cities = [...new Set([...(F.cities || []), c])]; }); }
  take(/\bunincorporated(?:\s+king\s+county)?\b/, () => { F.cities = [...(F.cities || []), ""]; });
  take(/\bzon(?:ed|ing)\s+(?!for\b|as\b|to\b|that\b)((?:[a-z]{1,4}[- ]?\d{0,3}[a-z]?(?:-\d+)?)(?:\s*(?:,|or|\/|and)\s*[a-z]{1,4}[- ]?\d{0,3}[a-z]?(?:-\d+)?)*)/, (m, list) => {
    F.zones = [...(F.zones || []), ...list.split(/\s*(?:,|or|\/|and)\s*/).filter(Boolean).map(z => z.toUpperCase().replace(/\s/g, ""))]; });
  const zset = new Set(ix.zn());
  s = s.replace(/\b([a-z]{1,4}-?\d{1,3}[a-z]?)\b/g, m => { const k = m.toUpperCase().replace(/-/g, ""); if (/^\d/.test(k) || !zset.has(k)) return m;
    F.zones = [...(F.zones || []), m.toUpperCase()]; used.push(m); return " "; });
  take(/\b(?:on|along)\s+((?:\d+(?:st|nd|rd|th)|[a-z]+)(?:\s+[a-z0-9]+){0,2}?\s+(?:st|street|ave|avenue|way|blvd|rd|road|dr|drive|pl|hwy|highway|pkwy)(?:\s+(?:n|s|e|w|ne|nw|se|sw))?)\b/, (m, st) => { F.street = st.trim(); });
  // what was not understood
  const STOP = new Set("find show me all any the a an of in on at to for with and or that are is which i want looking look need list give get lots lot properties property parcels parcel homes home houses house buildings building sites site deals deal opportunities investment investments good great cheap king county wa washington area near zoned zone sq ft sf feet square value assessed price priced built year years sold sale under over than less more between from has have having where who whose it its they them their my our some most best potential possible candidates candidate options option plus can could would should".split(" "));
  const left = s.replace(/[^a-z0-9$%\- ]/g, " ").split(/\s+/).filter(w => w && !STOP.has(w) && !/^\d+$/.test(w));
  return {F, used, left};
}

// --- apply a filter object to the index ---
const PT = {sfr: (u, un, nb, t) => nb >= 1 && (un || 1) <= 1 && t !== 3 && !/Duplex|Triplex|4-Plex|Apartment|Townhouse|Condo|Mobile/.test(u),
  duplex: (u, un) => un === 2 || /Duplex/.test(u), triplex: (u, un) => un === 3 || /Triplex/.test(u), fourplex: (u, un) => un === 4 || /4-Plex/.test(u),
  multi: (u, un) => un >= 2 || /Duplex|Triplex|4-Plex|Apartment/.test(u), condo: (u, un, nb, t) => t === 3 || /Condo/.test(u),
  townhouse: u => /Townhouse/.test(u), commercial: (u, un, nb, t, z) => t === 2 || NONRES.test(z), mobile: u => /Mobile|Manufactured/.test(u)};
async function runFind(F, label){
  const ix = CIXOBJ; const out = [];
  let near = null;
  if (F.near && F.near.addr) {
    const k = normAddr(F.near.addr), na = ix.na(); let j = na.indexOf(k);
    if (j < 0) j = na.findIndex(a => a && a.startsWith(k + " "));
    if (j < 0) return {err: `Couldn't find the address "${F.near.addr}" in King County records.`};
    near = {lat: ix.y[j] / 1e5, lng: ix.x[j] / 1e5, mi: F.near.mi || .5, label: ix.a[j]}; F.near.label = ix.a[j];
  } else if (F.near && F.near.mi && state.sel && state.sel.lat) near = {lat: state.sel.lat, lng: state.sel.lng, mi: F.near.mi, label: "the selected property"};
  const bnd = F.inView ? map.getBounds() : null;
  const cities = F.cities && F.cities.length ? new Set(F.cities.map(c => c.toLowerCase())) : null;
  const zips = F.zips && F.zips.length ? new Set(F.zips) : null;
  const zones = F.zones && F.zones.length ? F.zones.map(z => String(z).toUpperCase().replace(/[\s\-]/g, "")) : null;
  const zn = ix.zn(), wantCats = F.cats && F.cats.length ? F.cats : null, fl = F.flags || {};
  const street = F.street ? normAddr("1 " + F.street).slice(2) : null, na = street ? ix.na() : null;
  const kx = near ? 69.17 * Math.cos(near.lat * Math.PI / 180) : 0;
  const rng = (v, lo, hi) => (lo == null || (v != null && v >= lo)) && (hi == null || (v != null && v <= hi));
  for (let i = 0; i < ix.n; i++) {
    const u = ix.W[ix.u[i]] || "", lv = ix.lv[i] || 0, iv = ix.iv[i] || 0, f = ix.fl[i] || 0;
    if (!F.includePublic && ((f & 128) || PUBLIC_USE.test(u))) continue;
    if (cities && !cities.has(String(ix.W[ix.ct[i]] || "").toLowerCase())) continue;
    if (zips && !zips.has(ix.zp[i])) continue;
    if (zones) { const z = zn[ix.z[i]] || ""; if (!zones.some(q => z === q || (z.startsWith(q) && !/\d/.test(z[q.length] || "") && /\d$/.test(q)) || (z.startsWith(q) && !/\d$/.test(q)))) continue; }
    if (!rng(ix.lot[i], F.lotMin, F.lotMax) || !rng(ix.sq[i], F.sqMin, F.sqMax) || !rng(ix.yb[i], F.ybMin, F.ybMax)) continue;
    if (!rng(ix.bd[i], F.bdMin, null) || !rng(ix.ba4[i] != null ? ix.ba4[i] / 4 : null, F.baMin, null) || !rng(ix.gr[i], F.grMin, F.grMax)) continue;
    if ((F.unMin != null || F.unMax != null) && !rng(ix.un[i] || (ix.nb[i] ? 1 : 0), F.unMin, F.unMax)) continue;
    if (!rng(lv + iv, F.valMin, F.valMax) || !rng(lv, F.landMin, F.landMax) || !rng(iv, F.impMin, F.impMax)) continue;
    if (F.landShareMin != null && !(lv + iv > 0 && lv / (lv + iv) >= F.landShareMin)) continue;
    if ((F.priceMin != null || F.priceMax != null) && !rng(ix.sp[i], F.priceMin, F.priceMax)) continue;
    if (F.soldAfter != null && !(ix.sd[i] >= F.soldAfter)) continue;
    if (F.soldBefore != null && ix.sd[i] != null && ix.sd[i] >= F.soldBefore) continue;
    if (F.cond && F.cond.length && !F.cond.includes(ix.cd[i])) continue;
    if (fl.view != null && !!(f & 1) !== fl.view) continue;
    if (fl.waterfront != null && !!(f & 2) !== fl.waterfront) continue;
    if (fl.slope != null && !!(f & 4) !== fl.slope) continue;
    if (fl.wetland != null && !!(f & 8) !== fl.wetland) continue;
    if (fl.power != null && !!(f & 16) !== fl.power) continue;
    if (F.ptype && PT[F.ptype] && !PT[F.ptype](u, ix.un[i] || 0, ix.nb[i] || 0, ix.t[i], ix.W[ix.z[i]] || "")) continue;
    if (street && !(na[i] || "").includes(street)) continue;
    const lat = ix.y[i] / 1e5, lng = ix.x[i] / 1e5;
    if (bnd && !bnd.contains([lat, lng])) continue;
    let d = null; if (near) { d = Math.hypot((lng - near.lng) * kx, (lat - near.lat) * 69.05); if (d > near.mi) continue; }
    const cats = catsOf(ix, i);
    if (wantCats && !wantCats.some(c => cats.includes(c))) continue;
    out.push({i, cats, d});
  }
  const val = o => (ix.lv[o.i] || 0) + (ix.iv[o.i] || 0), share = o => val(o) ? (ix.lv[o.i] || 0) / val(o) : 0;
  const S = {lot: (a, b) => (ix.lot[b.i] || 0) - (ix.lot[a.i] || 0), value: (a, b) => val(a) - val(b), landshare: (a, b) => share(b) - share(a),
    oldest: (a, b) => (ix.yb[a.i] || 9999) - (ix.yb[b.i] || 9999), newest: (a, b) => (ix.yb[b.i] || 0) - (ix.yb[a.i] || 0), sold: (a, b) => (ix.sd[b.i] || 0) - (ix.sd[a.i] || 0),
    near: (a, b) => a.d - b.d};
  const sort = F.sort && S[F.sort] ? F.sort : near ? "near" : wantCats && (wantCats.includes("TD") || wantCats.includes("VL")) ? "landshare" : wantCats && wantCats.includes("LS") ? "lot" : "value";
  out.sort(S[sort]);
  return {rows: F.limit ? out.slice(0, F.limit) : out, total: out.length, sort, near};
}

// --- filter chips (what the search understood); each can be removed ---
const fmtUSD = v => v >= 1e6 ? "$" + +(v / 1e6).toFixed(2) + "M" : "$" + Math.round(v / 1e3) + "k";
const ym = v => `${String(v).slice(4, 6)}/${String(v).slice(0, 4)}`;
function chipsOf(F){
  const c = [], rg = (lo, hi, f, unit) => lo != null && hi != null ? (lo === hi ? f(lo) : `${f(lo)}–${f(hi)}`) + unit : lo != null ? `≥ ${f(lo)}${unit}` : hi != null ? `≤ ${f(hi)}${unit}` : null;
  const P = {sfr:"Single family", duplex:"Duplex", triplex:"Triplex", fourplex:"4-plex", multi:"2+ units / apartments", condo:"Condo", townhouse:"Townhouse", commercial:"Commercial / mixed use", mobile:"Mobile home"};
  if (F.cats) c.push(["cats", F.cats.map(k => FCAT[k] ? FCAT[k][0] : k).join(" or ")]);
  if (F.ptype) c.push(["ptype", P[F.ptype] || F.ptype]);
  if (F.cities) c.push(["cities", F.cities.map(x => x || "Unincorporated").join(", ")]);
  if (F.zips) c.push(["zips", "ZIP " + F.zips.join(", ")]);
  if (F.zones) c.push(["zones", "Zoned " + F.zones.join(", ")]);
  if (F.street) c.push(["street", "On " + F.street]);
  if (F.near) c.push(["near", `Within ${F.near.mi || .5} mi of ${F.near.label || F.near.addr || "the selected property"}`]);
  [["lot", "Lot ", v => num_(Math.round(v)), " sf"], ["sq", "House ", v => num_(Math.round(v)), " sf"], ["yb", "Built ", v => v, ""], ["val", "Assessed ", fmtUSD, ""],
   ["land", "Land value ", fmtUSD, ""], ["imp", "Improvements ", fmtUSD, ""], ["price", "Last sale ", fmtUSD, ""], ["gr", "Grade ", v => v, ""], ["un", "Units ", v => v, ""]]
    .forEach(([k, lab, f, u]) => { const r = rg(F[k + "Min"], F[k + "Max"], f, u); if (r) c.push([k, lab + r]); });
  if (F.bdMin != null) c.push(["bd", `${F.bdMin}+ beds`]);
  if (F.baMin != null) c.push(["ba", `${F.baMin}+ baths`]);
  if (F.landShareMin != null) c.push(["landShareMin", `Land ≥ ${Math.round(F.landShareMin * 100)}% of value`]);
  if (F.soldAfter != null) c.push(["soldAfter", `Sold since ${ym(F.soldAfter)}`]);
  if (F.soldBefore != null) c.push(["soldBefore", `No sale since ${ym(F.soldBefore)}`]);
  if (F.cond) c.push(["cond", "Condition " + F.cond.map(x => ["", "Poor", "Fair", "Average", "Good", "Very good"][x]).join(" or ")]);
  Object.entries(F.flags || {}).forEach(([k, v]) => c.push(["flags." + k, ({view: ["Has a view", "No view"], waterfront: ["Waterfront", "Not waterfront"],
    slope: ["Steep slope / landslide area", "No steep-slope or landslide flag"], wetland: ["Wetland / stream", "No wetland or stream flag"], power: ["Power lines", "No power lines"]}[k] || [k, "not " + k])[v ? 0 : 1]]));
  if (F.inView) c.push(["inView", "In map view"]);
  if (F.includePublic) c.push(["includePublic", "Including public / tax-exempt parcels"]);
  if (F.sort) c.push(["sort", "Sorted: " + ({lot:"biggest lot", value:"lowest assessed value", landshare:"highest land share", oldest:"oldest", newest:"newest", sold:"most recently sold"}[F.sort] || F.sort)]);
  if (F.limit) c.push(["limit", `Top ${F.limit}`]);
  return c;
}
function dropChip(F, k){
  if (k.startsWith("flags.")) { delete F.flags[k.slice(6)]; return; }
  delete F[k]; delete F[k + "Min"]; delete F[k + "Max"];
}

// --- UI ---
const findLayer = L.layerGroup().addTo(map);
const FIND = {F: null, res: null, text: ""};
const FEX = ["teardowns in Burien under $600k", "vacant lots over 7,000 sf in Shoreline", "lot split candidates zoned R-6 in Kent",
  "duplexes in poor or fair condition in Seattle", "long-term owners near 15308 5th Ave NE", "fixers built before 1960 in 98146 with 3+ beds"];
document.getElementById("findEx").innerHTML = FEX.map(t => `<button type="button" data-ex="${esc(t)}">${esc(t)}</button>`).join("");
document.getElementById("findEx").addEventListener("click", e => { const b = e.target.closest("[data-ex]"); if (!b) return;
  document.getElementById("findQ").value = b.dataset.ex; doFind(); });
const fnote = (html, warn) => { const n = document.getElementById("findNote"); n.hidden = !html; n.innerHTML = html || ""; n.classList.toggle("findwarn", !!warn); };
async function ensureIndex(){
  if (CIXOBJ) return CIXOBJ;
  fnote(`Loading every King County parcel (${(636777).toLocaleString("en-US")}, about 25 MB, once per visit)…`);
  CIXOBJ = await _cIndex(); return CIXOBJ;
}
async function doFind(){
  const text = document.getElementById("findQ").value.trim(); if (!text) return;
  const go = document.getElementById("findGo"); go.disabled = true;
  try {
    const ix = await ensureIndex();
    const {F, left} = parseFind(text, ix);
    FIND.text = text; FIND.left = left;
    await showFind(F);
  } catch(e) { fnote(`The parcel index could not be loaded (${esc(e.message || e)}). Reload the page to try again.`, true); }
  finally { go.disabled = false; }
}
async function showFind(F){
  FIND.F = F;
  if (!Object.keys(F).length) { fnote("I didn't recognise any filters in that. Try one of the examples, or ask Claude to read it.", true); renderFind(null); return; }
  const r = await runFind(F);
  if (r.err) { fnote(esc(r.err), true); renderFind(null); return; }
  FIND.res = r; renderFind(r);
  const left = FIND.left && FIND.left.length ? `Not used: <b>${esc(FIND.left.join(" "))}</b>.${SAMPLE ? " Ask Claude to read it if that matters." : ""}` : "";
  fnote(`${r.total.toLocaleString("en-US")} parcels match${r.total > 300 ? " (list shows 300; the map and CSV have all" + (r.total > 4000 ? ", the map up to 4,000" : "") + ")" : ""}. Category rules are the drive-for-dollars ones; values are King County assessed values, not prices. Public and tax-exempt parcels are left out unless you ask for them. ${left}`);
}
function renderFind(r){
  const chips = FIND.F ? chipsOf(FIND.F) : [];
  document.getElementById("findChips").innerHTML = chips.map(([k, t]) => `<span class="fchip">${esc(t)}<button type="button" data-fk="${esc(k)}" aria-label="Remove ${esc(t)}">×</button></span>`).join("");
  document.getElementById("findCount").textContent = r ? `${r.total.toLocaleString("en-US")} found` : "";
  ["findFit", "findCsv", "findClear"].forEach(id => document.getElementById(id).hidden = !r);
  findLayer.clearLayers();
  const list = document.getElementById("findList");
  if (!r) { list.innerHTML = ""; return; }
  const ix = CIXOBJ;
  if (document.getElementById("lyFind").checked) r.rows.slice(0, 4000).forEach(o => {
    const c = o.cats[0] || "RV";
    const m = L.marker([ix.y[o.i] / 1e5, ix.x[o.i] / 1e5], {icon: L.divIcon({className: "cmark", html: `<i class="dd ${c}"></i>`, iconSize: [16, 16], iconAnchor: [8, 8]}), keyboard: false, title: ix.a[o.i] || ix.pin[o.i]});
    m.on("click", () => openFind(o)); findLayer.addLayer(m); });
  list.innerHTML = r.rows.slice(0, 300).map((o, k) => { const i = o.i, v = (ix.lv[i] || 0) + (ix.iv[i] || 0);
    return `<button class="item" role="listitem" data-fi="${k}"><span class="dd ${o.cats[0] || "RV"}"></span>
      <span><span class="addr">${esc(ix.a[i] || "Parcel " + ix.pin[i])}</span> <span class="sub">${esc(ix.W[ix.ct[i]] || "Unincorporated")}${ix.W[ix.z[i]] ? " · " + esc(ix.W[ix.z[i]]) : ""}</span><br>
      <span class="sub">${o.cats.length ? esc(o.cats.map(c => FCAT[c][0]).join(" · ")) + " — " + esc(whyOf(ix, i, o.cats)) : esc(ix.W[ix.u[i]] || "")}</span><br>
      <span class="sub">${ix.lot[i] ? num_(ix.lot[i]) + " sf lot" : ""}${ix.sq[i] ? " · " + num_(ix.sq[i]) + " sf house" : ""}${ix.yb[i] ? " · built " + ix.yb[i] : ""}${ix.bd[i] ? " · " + ix.bd[i] + " bd" : ""}${o.d != null ? " · " + o.d.toFixed(2) + " mi" : ""}</span></span>
      <span class="yr">${v ? fmtUSD(v) : ""}<br>${ix.sd[i] ? "sold " + ym(ix.sd[i]) : ""}</span></button>`; }).join("");
}
function openFind(o){
  const ix = CIXOBJ, lat = ix.y[o.i] / 1e5, lng = ix.x[o.i] / 1e5;
  map.flyTo([lat, lng], Math.max(map.getZoom(), 18), {duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : .6});
  openParcel(ix.pin[o.i], lat, lng, ix.a[o.i]);
}
document.getElementById("findList").addEventListener("click", e => { const b = e.target.closest("[data-fi]"); if (b && FIND.res) openFind(FIND.res.rows[+b.dataset.fi]); });
document.getElementById("findChips").addEventListener("click", e => { const b = e.target.closest("[data-fk]"); if (!b || !FIND.F) return;
  dropChip(FIND.F, b.dataset.fk); FIND.left = []; showFind(FIND.F); });
document.getElementById("findGo").addEventListener("click", doFind);
document.getElementById("findQ").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); doFind(); } });
document.getElementById("findClear").addEventListener("click", () => { FIND.F = FIND.res = null; document.getElementById("findQ").value = ""; fnote(""); renderFind(null); });
document.getElementById("findFit").addEventListener("click", () => { if (!FIND.res || !FIND.res.rows.length) return; const ix = CIXOBJ;
  map.flyToBounds(L.latLngBounds(FIND.res.rows.slice(0, 4000).map(o => [ix.y[o.i] / 1e5, ix.x[o.i] / 1e5])).pad(.08), {duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : .6}); });
document.getElementById("lyFind").addEventListener("change", () => renderFind(FIND.res));

// CSV of every match (no owner names exist in this data)
document.getElementById("findCsv").addEventListener("click", async () => {
  if (!FIND.res) return; const ix = CIXOBJ, q = v => /[",\n]/.test(String(v ?? "")) ? `"${String(v).replace(/"/g, '""')}"` : (v ?? "");
  const head = ["PIN", "Address", "City", "ZIP", "Category", "Also fits", "Why", "Zoning", "Present use", "Lot sf", "House sf", "Year built", "Beds", "Baths", "Units",
    "Grade", "Condition", "Assessed land", "Assessed improvements", "Assessed total", "Land share", "Last sale", "Last sale price", "Lat", "Lng", "Assessor"];
  const rows = FIND.res.rows.map(o => { const i = o.i, lv = ix.lv[i] || 0, iv = ix.iv[i] || 0;
    return [ix.pin[i], ix.a[i], ix.W[ix.ct[i]] || "Unincorporated", ix.zp[i], o.cats[0] ? FCAT[o.cats[0]][0] : "", o.cats.slice(1).map(c => FCAT[c][0]).join("; "), whyOf(ix, i, o.cats),
      ix.W[ix.z[i]] || "", ix.W[ix.u[i]] || "", ix.lot[i], ix.sq[i], ix.yb[i], ix.bd[i], ix.ba4[i] != null ? ix.ba4[i] / 4 : "", ix.un[i], ix.gr[i],
      ["", "Poor", "Fair", "Average", "Good", "Very good"][ix.cd[i] || 0] || "", lv, iv, lv + iv, lv + iv ? (lv / (lv + iv)).toFixed(2) : "", ix.sd[i] ? ym(ix.sd[i]) : "", ix.sp[i] || "",
      ix.y[i] / 1e5, ix.x[i] / 1e5, `https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr=${ix.pin[i]}`].map(q).join(","); });
  const csv = [head.join(","), ...rows].join("\n"), filename = `king-county-find-${new Date().toISOString().slice(0, 10)}.csv`;
  const dl = await claudeUse("downloads");
  if (dl) { try { await dl.save({filename, data: csv}); return; } catch(e) { if (e && e.code === "cancelled") return; } }
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], {type: "text/csv"})); a.download = filename; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
});

// "Ask Claude to read it": Claude turns the wording into the same filter object (artifact `sample` capability, viewer's own Claude)
const claudeUse = name => (window.claude && window.claude.use) ? window.claude.use(name).catch(() => null) : Promise.resolve(null);
let SAMPLE = null;
claudeUse("sample").then(s => { SAMPLE = s; document.getElementById("findAI").hidden = !s; });
const FSCHEMA = `{"cats": ["VL"|"TD"|"LS"|"FX"]  (VL vacant land, TD teardown/rebuild, LS lot split/middle housing, FX fixer/value-add),
 "ptype": "sfr"|"duplex"|"triplex"|"fourplex"|"multi"|"condo"|"townhouse"|"commercial"|"mobile",
 "cities": [city names exactly from the list; "" = unincorporated], "zips": ["98xxx"], "zones": ["R-6", "LR1", ...  zoning codes; a code without a number matches its whole family, e.g. "MUR"],
 "street": "street name", "near": {"addr": "house number + street", "mi": miles},
 "lotMin","lotMax" (lot sq ft; 1 acre = 43560), "sqMin","sqMax" (house living sq ft), "ybMin","ybMax" (year built), "bdMin", "baMin", "unMin","unMax" (units), "grMin","grMax" (King County building grade 1-13, 7 average),
 "cond": [1..5] (1 poor, 2 fair, 3 average, 4 good, 5 very good), "valMin","valMax" (total assessed $), "landMin","landMax", "impMin","impMax" (assessed improvements $),
 "landShareMin": 0..1 (land / total assessed), "priceMin","priceMax" (last sale price $), "soldAfter","soldBefore" (YYYYMM integers),
 "flags": {"view": bool, "waterfront": bool, "slope": bool (steep slope or landslide hazard), "wetland": bool (wetland or stream), "power": bool (power lines)},
 "inView": bool (only what is on the map now), "includePublic": bool, "sort": "lot"|"value"|"landshare"|"oldest"|"newest"|"sold", "limit": n}`;
document.getElementById("findAI").addEventListener("click", async () => {
  const text = document.getElementById("findQ").value.trim(); if (!text || !SAMPLE) return;
  const b = document.getElementById("findAI"); b.disabled = true; const was = b.textContent; b.textContent = "Claude is reading it…";
  try {
    const ix = await ensureIndex();
    const cities = [...new Set(ix.ct.map(c => ix.W[c]).filter(Boolean))].sort();
    const now = new Date(), F = await SAMPLE.json(
      `You turn a real-estate investor's request into a search filter over King County, WA parcel records (King County Assessor data: zoning, present use, lot size, house size, year built, beds, baths, units, building grade, condition, assessed land and improvement values, last sale date and price, view / waterfront / hazard flags). Today is ${now.toISOString().slice(0, 10)}.
Reply with ONLY one JSON object using any of these keys (leave out what the request does not ask for; never invent values):
${FSCHEMA}
Prices the person mentions are usually asking/market prices; map them to valMax/valMin (assessed value) unless they say sold/sale price. "Investor" words: teardown/scraper/rebuild -> TD, vacant/raw land -> VL, lot split/subdivide/short plat/middle housing/ADU potential -> LS, fixer/flip/rehab/BRRRR/value-add -> FX.
Cities in the data: ${cities.join(", ")}.
Request: ${text}`, {modelTier: "quick"});
    if (!F || typeof F !== "object" || Array.isArray(F)) throw {code: "invalid_json"};
    const ok = new Set(["cats","ptype","cities","zips","zones","street","near","lotMin","lotMax","sqMin","sqMax","ybMin","ybMax","bdMin","baMin","unMin","unMax","grMin","grMax","cond",
      "valMin","valMax","landMin","landMax","impMin","impMax","landShareMin","priceMin","priceMax","soldAfter","soldBefore","flags","inView","includePublic","sort","limit"]);
    Object.keys(F).forEach(k => { if (!ok.has(k) || F[k] === null) delete F[k]; });
    if (F.cats) F.cats = [].concat(F.cats).filter(c => FCAT[c]);
    FIND.text = text; FIND.left = [];
    await showFind(F);
    fnote(document.getElementById("findNote").innerHTML + " Filters read by Claude; remove any chip that's wrong.");
  } catch(e) {
    const code = e && e.code;
    if (code === "not_granted" || code === "sampling_disabled" || code === "capability_disabled" || code === "not_declared") { b.hidden = true; fnote("Claude isn't available on this page for you, so only the built-in reader is used.", true); }
    else if (code === "rate_limited") fnote("Claude is busy for your account right now. Try again in a little while.", true);
    else if (code !== "cancelled") fnote("Claude couldn't turn that into filters. Try rewording it.", true);
  } finally { b.disabled = false; b.textContent = was; }
});"""

# the sync-index plumbing above is written for readability; resolve it to plain code
JS = JS.replace("""let CIXOBJ = null; CIX_ready_hook: { /* resolved index kept for sync use */ }
const cIndexSync = () => CIXOBJ;
const _cIndex = cIndex; cIndex = undefined;""", """let CIXOBJ = null;
const cIndexSync = () => CIXOBJ;
const _cIndex = () => cIndex().then(ix => (CIXOBJ = ix));""")
JS = JS.replace("""    CIXREADY = true; return ix;""", """    CIXOBJ = ix; CIXREADY = true; return ix;""")
JS = JS.replace("""function cIndex(){""", """function cIndex(){  // -> Promise of the index""")

patch = [
    {"after": ".ddwhy{margin:0;padding-left:18px;display:grid;gap:3px;font-size:13px}", "lines": CSS.split("\n")},
    {"after": '        <div class="addrhits" id="addrHits"></div>', "lines": BOX.split("\n")},
    {"after": '      <label><input type="checkbox" id="lyD4D" checked> Drive for dollars</label>', "lines": LAYER.split("\n")},
    {"replace": block("async function findParcel(pin, lat, lng){"), "lines": FIND_PARCEL},
    {"replace": block("function showHits(v){"), "lines": SHOW_HITS},
    {"replace": [line("  if (m.kind === \"proj\") { select(m.p, true); return; }")],
     "lines": [line("  if (m.kind === \"proj\") { select(m.p, true); return; }"),
               "  if (m.kind === \"county\") { map.flyTo([m.lat, m.lng], 19, {duration: matchMedia(\"(prefers-reduced-motion: reduce)\").matches ? 0 : .6}); openParcel(m.pin, m.lat, m.lng, m.label); return; }"]},
    {"replace": [line("  COMPS = COMPS || await getJSON(\"d/comps.json\");")], "lines": ["  COMPS = COMPS || await getJSON(\"c/comps.json\");"]},
    {"replace": [line("  const addr = b0.addr || ctx.addr || pin;")], "lines": ["  const addr = b0.addr || r.a || ctx.addr || pin;"]},
    {"replace": [line("// Detail files are published next to the page: d/<cx>_<cy>.json")],
     "lines": ["// Detail files are published next to the page: c/<cx>_<cy>.gz.txt (0.08 deg cells, every King County parcel), c/dict.json, c/comps.json"]},
    {"replace": [line('        <div class="row"><input type="search" id="q" placeholder=')],
     "lines": ['        <div class="row"><input type="search" id="q" placeholder="Any King County address (e.g. 15308 5th Ave NE), builder, permit #…" aria-label="Search sites"></div>']},
    # saved homes: look the address up in the county cells
    {"replace": page[page.index("  const key = normAddr(f.address), cx = Math.floor(f.lng / DCELL), cy = Math.floor(f.lat / DCELL);"):
                     page.index("  const key = normAddr(f.address), cx = Math.floor(f.lng / DCELL), cy = Math.floor(f.lat / DCELL);") + 5],
     "lines": ["  const key = normAddr(f.address), cx = Math.floor(f.lng / CCELL), cy = Math.floor(f.lat / CCELL);",
               "  for (const [dx, dy] of [[0,0],[1,0],[-1,0],[0,1],[0,-1]]) {",
               "    let d; try { d = await ccell(cx+dx, cy+dy); } catch(e) { continue; }",
               "    for (const [pin, r] of Object.entries(d)) if (normAddr(r.a) === key || (r.b || []).some(b => normAddr(b[1]) === key)) return pin;",
               "  }"]},
    {"replace": [line("  if (!pin) { el.innerHTML = `<p class=\"note\">No King County Assessor record is bundled")],
     "lines": ["  if (!pin) { el.innerHTML = `<p class=\"note\">No King County parcel has this street address (it may be a unit, or Zillow uses a different spelling). Click the lot on the map for its card, or use the county link below.</p>`; return; }"]},
    {"before": "function buildLegend(){", "lines": JS.split("\n") + [""]},
]
json.dump(patch, open("kc/county_patch.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("wrote kc/county_patch.json", len(patch), "entries,", len(JS.split(chr(10))), "JS lines")

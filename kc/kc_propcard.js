// ---------- property card (Zillow/Redfin-style) + exact address search ----------
// Detail files are published next to the page: d/<cx>_<cy>.json (0.04 deg cells), d/dict.json, d/comps.json
const DCELL = 0.04, dcache = new Map(); let DICT = null, COMPS = null;
const getJSON = async u => { if (dcache.has(u)) return dcache.get(u); const pr = fetch(u).then(r => { if (!r.ok) throw new Error(r.status + " " + u); return r.json(); }); dcache.set(u, pr); pr.catch(() => dcache.delete(u)); return pr; };
const W_ = i => (typeof i === "number" && DICT) ? DICT.words[i] : (i ?? "");
async function findParcel(pin, lat, lng){
  DICT = DICT || await getJSON("d/dict.json");
  const cx = Math.floor(lng / DCELL), cy = Math.floor(lat / DCELL);
  const order = [[0,0],[1,0],[-1,0],[0,1],[0,-1],[1,1],[1,-1],[-1,1],[-1,-1]];
  for (const [dx,dy] of order) {
    try { const d = await getJSON(`d/${cx+dx}_${cy+dy}.json`); if (d[pin]) return d[pin]; } catch(e) { /* cell has no file */ }
  }
  return null;
}
const money = v => v || v === 0 ? "$" + Math.round(v).toLocaleString("en-US") : "—";
const num_ = v => v || v === 0 ? Number(v).toLocaleString("en-US") : "—";
function miles(a, b, c, d){ const kx = 69.17 * Math.cos(a * Math.PI / 180); return Math.hypot((d - b) * kx, (c - a) * 69.05); }
function bobj(arr){ const o = {}; DICT.bcols.forEach((c, i) => o[c] = arr[i]); ["grade","cond","heat","fuel"].forEach(k => o[k] = W_(o[k])); return o; }
function pct(s, q){ const a = [...s].sort((x,y)=>x-y); if (!a.length) return null; const i = (a.length - 1) * q, lo = Math.floor(i); return a[lo] + (a[Math.ceil(i)] - a[lo]) * (i - lo); }
// 1-to-1 comparable sales: same product type first, then closest living area, lot, age, stories, grade, distance, recency.
// comps.json rows: [lng5, lat5, priceK, sqft, lot, yb, stories10, grade, beds, baths4, ptype, "YYYY-MM", address, newc]
const PTYPE = ["Detached house", "Townhome", "Duplex / multi-unit (2–4)", "House + ADU/DADU"];
const storyClass = st => st <= 15 ? 1 : st <= 25 ? 2 : 3;  // stories x10: 1–1.5, 2–2.5, 3+
const monthsAgo = ym => { const [y, m] = ym.split("-").map(Number), n = new Date(); return (n.getFullYear() - y) * 12 + (n.getMonth() + 1 - m); };
const TIERS = [  // tried in order until 3 comps qualify
  {mi:1, mo:24, sq:.20, lot:.35, yb:10, gr:1, st:true,  label:"within 1 mi, last 24 months, living area ±20%, lot ±35%, built within 10 years, same story count, grade ±1"},
  {mi:2, mo:36, sq:.30, lot:.50, yb:20, gr:2, st:false, label:"within 2 mi, last 36 months, living area ±30%, lot ±50%, built within 20 years, grade ±2"},
  {mi:3, mo:36, sq:.40, lot:1.0, yb:40, gr:3, st:false, label:"within 3 mi, last 36 months, living area ±40%, same product type"}];
async function matchComps(sub){
  COMPS = COMPS || await getJSON("d/comps.json");
  const lotRule = sub.ptype === 0 || sub.ptype === 3;  // lot size matters for houses, not for townhome unit lots
  const pool = COMPS.filter(c => c[10] === sub.ptype).map(c => ({c, d: miles(sub.lat, sub.lng, c[1]/1e5, c[0]/1e5), mo: monthsAgo(c[11])}))
    .filter(x => x.d <= 3 && x.d > 0.003 && x.mo <= 36);
  for (const t of TIERS) {
    const ok = pool.filter(({c, d, mo}) => {
      if (d > t.mi || mo > t.mo) return false;
      if (sub.sqft && Math.abs(c[3] - sub.sqft) / sub.sqft > t.sq) return false;
      if (lotRule && sub.lot && c[4] && Math.abs(c[4] - sub.lot) / sub.lot > t.lot) return false;
      if (sub.yb && Math.abs(c[5] - sub.yb) > t.yb) return false;
      if (sub.newc && t !== TIERS[2] && c[5] < 2015) return false;  // new construction compares to new construction
      if (sub.grade && c[7] && Math.abs(c[7] - sub.grade) > t.gr) return false;
      if (t.st && sub.stories && storyClass(c[6]) !== storyClass(sub.stories * 10)) return false;
      return true;
    }).map(x => {
      const {c, d, mo} = x;
      const score = 3 * Math.abs(c[3] - sub.sqft) / (sub.sqft || c[3]) + (lotRule && sub.lot && c[4] ? 1.5 * Math.abs(c[4] - sub.lot) / sub.lot : 0)
        + d + Math.abs(c[5] - (sub.yb || c[5])) / 20 + .5 * Math.abs(c[7] - (sub.grade || c[7])) + .5 * mo / 24
        + (storyClass(c[6]) !== storyClass((sub.stories || c[6] / 10) * 10) ? .5 : 0) + .2 * Math.abs(c[8] - (sub.beds || c[8]));
      // adjust each sale to the subject: price scales with living area^0.8 and (houses) lot^0.1
      const adj = c[2] * 1000 * Math.pow((sub.sqft || c[3]) / c[3], .8) * (lotRule && sub.lot && c[4] ? Math.pow(sub.lot / c[4], .1) : 1);
      return {...x, score, adj, match: Math.max(0, Math.min(100, Math.round(100 - score * 15)))};
    }).sort((a, b) => a.score - b.score).slice(0, 6);
    if (ok.length >= 3 || t === TIERS[2]) {
      const v = ok.map(x => x.adj);
      return {near: ok, tier: t, med: pct(v, .5), lo: pct(v, .25), hi: pct(v, .75)};
    }
  }
}
const CATIDX = {"NEW SFR":0, "TOWNHOUSE":1, "SMALL MULTIFAMILY":2, "DADU":3};
async function propCard(el, pins, ctx){
  el.innerHTML = `<div class="note">Loading property records…</div>`;
  let recs;
  try { recs = await Promise.all(pins.map(pin => findParcel(pin, ctx.lat, ctx.lng))); }
  catch(e){ el.innerHTML = `<div class="note">Property records could not be loaded (${esc(e.message)}). Reload the page to try again.</div>`; return; }
  let found = pins.map((pin, i) => [pin, recs[i]]).filter(([, r]) => r);
  if (!found.length && LY.parcels) {
    // parent parcel was split into unit lots after permitting: use today's parcels inside the old lot (or under the pin)
    const ring = ctx.poly ? ctx.poly.map(([x, y]) => [y, x]) : null;
    const cands = LY.parcels.f.filter(f => { const c = [(f.b[0] + f.b[2]) / 2, (f.b[1] + f.b[3]) / 2];
      return ring ? inRing(c, ring) : inFeature([ctx.lat, ctx.lng], f); }).slice(0, 30);
    const more = await Promise.all(cands.map(f => findParcel(f.a[0], ctx.lat, ctx.lng)));
    found = cands.map((f, i) => [f.a[0], more[i]]).filter(([, r]) => r);
  }
  if (!found.length) { el.innerHTML = `<div class="note">No King County Assessor record was found for this parcel.</div>`; return; }
  const pick = found.length > 1 ? `<label class="label" for="pcPick">Unit lot / parcel</label> <select id="pcPick">${found.map(([pin, r], i) => {
      const a = r.b && r.b[0] ? r.b[0][1] : pin; return `<option value="${i}">${esc(a)} · ${esc(pin)}</option>`; }).join("")}</select>` : "";
  el.innerHTML = `${pick}<div id="pcBody"></div>`;
  const show = i => renderCard(document.getElementById("pcBody"), found[i][0], found[i][1], ctx);
  if (found.length > 1) document.getElementById("pcPick").onchange = e => show(+e.target.value);
  show(0);
}
async function renderCard(el, pin, r, ctx){
  const B = (r.b || []).map(bobj), b0 = B[0] || {};
  const sqft = B.reduce((a, b) => a + (b.sqft || 0), 0), beds = B.reduce((a, b) => a + (b.beds || 0), 0);
  const baths = B.reduce((a, b) => a + (b.bf || 0) + .75 * (b.b34 || 0) + .5 * (b.bh || 0), 0);
  const yb = Math.max(0, ...B.map(b => b.yb || 0)) || null;
  const sales = (r.s || []).map(s => ({d:s[0], price:s[1], inst:W_(s[2]), reason:W_(s[3]), ptype:W_(s[4]), sco:s[5], bco:s[6]}));
  const lastSale = sales.find(s => s.price > 1000);
  const av = r.av ? {yr:r.av[0], land:r.av[1], imps:r.av[2], tland:r.av[3], timps:r.av[4], stat:r.av[5], newc:r.av[6]} : (r.val ? {yr:"", land:r.val[0], imps:r.val[1]} : null);
  const addr = b0.addr || ctx.addr || pin;
  const isNew = yb && yb >= 2017, use = W_(r.use) || "", main = [...B].sort((a, b) => (b.sqft || 0) - (a.sqft || 0))[0] || {};
  const ptype = use === "Townhouse Plat" ? 1 : (/Duplex|Triplex|4-Plex/.test(use) || B.some(b => (b.units || 0) >= 2)) ? 2 : B.length >= 2 ? 3 : (r.lot && r.lot < 2600 ? 1 : 0);
  const sub = {lat:ctx.lat, lng:ctx.lng, ptype, sqft, lot:r.lot, yb, newc:isNew, beds, grade: parseInt(main.grade) || null,
               stories: Math.max(0, ...B.map(b => b.stories || 0)) || null};
  const cp = B.length && sqft ? await matchComps(sub) : {near:[], med:null};
  const est = cp.near.length >= 3 && cp.med ? {v: cp.med, lo: cp.lo, hi: cp.hi, how: `${cp.near.length} matched ${PTYPE[ptype].toLowerCase()} sales, each adjusted to this home's size and lot`} : null;
  const headline = est ? est.v : (av ? (av.land || 0) + (av.imps || 0) : null);
  const zl = encodeURIComponent(addr.replace(/\s+\d{5}$/, "") + " " + (W_(r.j) || "") + " WA");
  const chip = (k, v) => v && v !== "—" ? `<div><b>${v}</b><span>${k}</span></div>` : "";
  const row = (k, v) => v || v === 0 ? `<dt>${esc(k)}</dt><dd>${v}</dd>` : "";
  el.innerHTML = `
    <div class="pc-hero">
      <div class="pc-price">${headline ? money(headline) : "—"}</div>
      <div class="note">${est ? `Estimate · range ${money(est.lo)}–${money(est.hi)} · ${esc(est.how)}` : av ? `King County assessed value${av.yr ? " for " + esc(av.yr) : ""} (land + improvements). Not a market estimate.` : "No value on record"}</div>
      <div class="pc-addr">${esc(addr)}${r.j ? ` · ${esc(W_(r.j))}` : ""}</div>
      <div class="pc-chips">${chip("beds", beds || "")}${chip("baths", baths ? String(+baths.toFixed(2)) : "")}${chip("sq ft", sqft ? num_(sqft) : "")}${chip("lot sq ft", r.lot ? num_(r.lot) : "")}${chip("built", yb || "")}</div>
    </div>
    <div class="kv">
      <div><b>${esc(W_(r.use)) || "—"}</b><span>Present use</span></div>
      <div><b>${lastSale ? money(lastSale.price) : "—"}</b><span>Last sold ${lastSale ? esc(lastSale.d) : ""}</span></div>
      <div><b>${lastSale && sqft && isNew ? "$" + Math.round(lastSale.price / sqft) : "—"}</b><span>Price / sq ft</span></div>
      <div><b>${av ? money((av.land||0) + (av.imps||0)) : "—"}</b><span>Assessed ${av && av.yr ? esc(av.yr) : ""}</span></div>
      <div><b>${r.z ? esc(W_(r.z)) : "—"}</b><span>Zoning</span></div>
      <div><b>${B.length || 0}</b><span>Buildings on parcel</span></div></div>
    <details class="pc" open><summary>Facts &amp; features</summary>
      ${B.length ? B.map((b, i) => `<div class="pc-sub">${B.length > 1 ? `Building ${b.no}${b.addr ? " · " + esc(b.addr) : ""}` : "Home"}</div><dl class="site">
        ${row("Bedrooms", b.beds)}${row("Bathrooms", [b.bf ? `${b.bf} full` : "", b.b34 ? `${b.b34} ¾` : "", b.bh ? `${b.bh} half` : ""].filter(Boolean).join(" · "))}
        ${row("Living area", b.sqft ? num_(b.sqft) + " sq ft" : "")}
        ${row("Floors", [b.f1 ? `1st ${num_(b.f1)}` : "", b.fh ? `half ${num_(b.fh)}` : "", b.f2 ? `2nd ${num_(b.f2)}` : "", b.fu ? `upper ${num_(b.fu)}` : ""].filter(Boolean).join(" · ") + (b.stories ? ` · ${b.stories} stories` : ""))}
        ${row("Basement", b.bsmt ? `${num_(b.bsmt)} sq ft${b.fbsmt ? `, ${num_(b.fbsmt)} finished` : ""}${b.daylight ? " · daylight" : ""}` : "")}
        ${row("Garage", (b.gar_att || b.gar_bsmt) ? [b.gar_att ? `attached ${num_(b.gar_att)} sq ft` : "", b.gar_bsmt ? `basement ${num_(b.gar_bsmt)} sq ft` : ""].filter(Boolean).join(" · ") : "None recorded")}
        ${row("Porch / deck", [b.porch_open ? `open porch ${num_(b.porch_open)}` : "", b.porch_encl ? `enclosed porch ${num_(b.porch_encl)}` : "", b.deck ? `deck ${num_(b.deck)}` : ""].filter(Boolean).join(" · "))}
        ${row("Heating", [b.heat, b.fuel].filter(Boolean).join(" · "))}${row("Fireplaces", b.fp || "")}
        ${row("Year built", b.yb ? b.yb + (b.yr ? ` · renovated ${b.yr}` : "") : "")}${row("Building grade", esc(b.grade))}${row("Condition", esc(b.cond))}
        ${row("Exterior brick / stone", b.brick ? b.brick + "%" : "")}${row("Construction", b.complete && b.complete < 100 ? `${b.complete}% complete at last assessment` : "")}
        ${row("Units", b.units > 1 ? b.units : "")}</dl>`).join("") : `<p class="note">No residential building on record (vacant land, commercial, or condo).</p>`}
      <div class="pc-sub">Lot &amp; site</div><dl class="site">
        ${row("Lot size", r.lot ? `${num_(r.lot)} sq ft · ${(r.lot / 43560).toFixed(2)} ac` : "")}${row("Zoning", r.z ? esc(W_(r.z)) : "")}${row("Property type", esc(W_(r.type)))}
        ${row("Legal", r.plat ? esc(r.plat) : "")}${row("Section-Township-Range", r.str ? esc(r.str) : "")}${row("Levy code", r.levy ? esc(r.levy) : "")}
        ${(r.si || []).map(([k, v]) => row(W_(k), esc(W_(v)))).join("")}
        ${row("Views", (r.v || []).map(([k, v]) => `${esc(W_(k))} (${esc(String(W_(v)).toLowerCase())})`).join(", "))}
        ${row("Highest & best use", r.hbu ? [W_(r.hbu[0]) ? "If vacant: " + esc(W_(r.hbu[0]).toLowerCase()) : "", W_(r.hbu[1]) ? "As improved: " + esc(W_(r.hbu[1]).toLowerCase()) : ""].filter(Boolean).join(" · ") : "")}
      </dl></details>
    <details class="pc" open><summary>Price &amp; sale history</summary>${sales.length ? `<div class="tablewrap"><table>
      <tr><th>Date</th><th>Event</th><th>Price</th><th>$/sf</th></tr>
      ${sales.map(s => `<tr><td>${esc(s.d)}</td><td>${esc(s.price > 1000 ? "Sold" : "Transfer")}${s.inst ? `<br><span class="note">${esc(s.inst)}${s.reason && s.reason !== "None" ? " · " + esc(s.reason) : ""}${s.sco ? " · seller: company" : ""}${s.bco ? " · buyer: company" : ""}</span>` : ""}</td><td>${s.price > 1000 ? money(s.price) : "—"}</td><td>${s.price > 1000 && sqft && s.d >= String(yb || 0) ? "$" + Math.round(s.price / sqft) : "—"}</td></tr>`).join("")}
      </table></div><p class="note">From King County excise-tax records. Buyer and seller names are not shown; "company" marks an LLC, corporation or builder.</p>` : `<p class="note">No recorded sales.</p>`}</details>
    <details class="pc"><summary>Public tax &amp; assessed value</summary>${av ? `<dl class="site">
      ${row("Assessment year", esc(av.yr || "current"))}${row("Land", money(av.land))}${row("Improvements", money(av.imps))}${row("Total", money((av.land||0) + (av.imps||0)))}
      ${av.tland != null ? row("Taxable value", money((av.tland||0) + (av.timps||0))) : ""}${av.stat ? row("Tax status", av.stat === "T" ? "Taxable" : av.stat === "X" ? "Exempt" : esc(av.stat)) : ""}
      ${av.newc ? row("New construction", "Flagged this year") : ""}</dl><p class="note">King County Assessor, appraised value for the current bill year.</p>` : `<p class="note">No assessed value on record.</p>`}</details>
    <details class="pc"><summary>Permit history (${(r.p || []).length})</summary>${r.p && r.p.length ? `<div class="tablewrap"><table>
      <tr><th>Permit</th><th>Type</th><th>Issued</th><th>Value</th><th>Status</th></tr>
      ${r.p.map(x => `<tr><td class="mono">${esc(x[0])}</td><td>${esc(W_(x[1]))}${x[5] ? `<br><span class="note">${esc(x[5])}</span>` : ""}</td><td>${esc(x[2])}</td><td>${x[3] ? money(x[3]) : "—"}</td><td>${esc(W_(x[4]))}</td></tr>`).join("")}
      </table></div>` : `<p class="note">No permits in the Assessor's file.</p>`}</details>
    <details class="pc" open><summary>Comparable sales (${esc(PTYPE[ptype])})</summary>${cp.near.length ? `<div class="tablewrap"><table>
      <tr><th>Address</th><th>Mi</th><th>Sold</th><th>Price</th><th>Sq ft</th><th>Lot</th><th>Built</th><th>Bd/Ba</th><th>Gr</th><th>$/sf</th><th>Adj. to this home</th><th>Match</th></tr>
      <tr class="pc-subj"><td><b>This home</b></td><td></td><td></td><td></td><td>${num_(sqft)}</td><td>${num_(r.lot)}</td><td>${yb||"—"}</td><td>${beds||"—"}/${baths ? +baths.toFixed(2) : "—"}</td><td>${sub.grade||"—"}</td><td></td><td></td><td></td></tr>
      ${cp.near.map(({c, d, adj, match}) => `<tr><td>${esc(c[12])}</td><td>${d.toFixed(2)}</td><td>${esc(c[11])}</td><td>${money(c[2] * 1000)}</td><td>${num_(c[3])}</td><td>${num_(c[4])}</td><td>${c[5]}</td><td>${c[8]}/${+(c[9] / 4).toFixed(2)}</td><td>${c[7]}</td><td>$${Math.round(c[2] * 1000 / c[3])}</td><td>${money(adj)}</td><td>${match}%</td></tr>`).join("")}
      </table></div><p class="note">Same product type only (${esc(PTYPE[ptype].toLowerCase())}). Matched ${esc(cp.tier.label)}${cp.tier === TIERS[0] ? "" : " (closer matches were too few, so the search was widened)"}${isNew && cp.tier !== TIERS[2] ? "; new construction compared only with homes built 2015+" : ""}. Arm's-length warranty-deed sales only. Adjusted value = sale price × (this home's sq ft ÷ comp sq ft)^0.8${ptype === 0 || ptype === 3 ? " × (lot ÷ comp lot)^0.1" : ""}. Median adjusted ${money(cp.med)} (middle half ${money(cp.lo)}–${money(cp.hi)}).</p>` : `<p class="note">${B.length ? `No ${esc(PTYPE[ptype].toLowerCase())} sales close enough in size, lot and age within 3 miles in the last 36 months.` : "Comparable sales need a residential building on record."}</p>`}</details>
    <div class="sec"><h3>See it</h3><div class="links">
      <a href="https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr=${esc(pin)}" target="_blank" rel="noopener">County record &amp; photos</a>
      <a href="https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${ctx.lat},${ctx.lng}" target="_blank" rel="noopener">Street View</a>
      <a href="https://www.zillow.com/homes/${zl}_rb/" target="_blank" rel="noopener">Zillow</a>
      <a href="https://www.redfin.com/search?q=${zl}" target="_blank" rel="noopener">Redfin</a>
      <a href="https://www.google.com/maps/search/?api=1&query=${ctx.lat},${ctx.lng}" target="_blank" rel="noopener">Google Maps</a></div>
      <p class="note">Parcel ${esc(pin)}. Facts, sales, permits and values: King County Assessor extracts (October 2026). Listing photos and asking prices live on the linked sites.</p></div>`;
}
// open a property from a clicked parcel (Shoreline lot lines) or address search
function openParcel(pin, lat, lng, addr){
  state.sel = {pin, lat, lng, parcel:true};
  if (hl) map.removeLayer(hl);
  hl = L.circleMarker([lat, lng], {renderer:RB.hl, radius:14, color:css("--accent"), weight:3, fill:false, interactive:false}).addTo(map);
  const d = document.getElementById("detail");
  d.innerHTML = `<button class="back" id="back">← All sites</button><div class="sec"><h2>${esc(addr || "Parcel " + pin)}</h2></div><div id="propCard"></div>`;
  document.getElementById("listView").style.display = "none"; d.hidden = false; d.scrollTop = 0;
  document.getElementById("back").onclick = closeDetail;
  propCard(document.getElementById("propCard"), [pin], {lat, lng, addr});
}
// ---------- exact address search ----------
const ABBR = {AVENUE:"AVE",AV:"AVE",STREET:"ST",ROAD:"RD",PLACE:"PL",COURT:"CT",DRIVE:"DR",LANE:"LN",BOULEVARD:"BLVD",TERRACE:"TER",PARKWAY:"PKWY",
  HIGHWAY:"HWY",CIRCLE:"CIR",LOOP:"LOOP",TRAIL:"TRL",NORTH:"N",SOUTH:"S",EAST:"E",WEST:"W",NORTHEAST:"NE",NORTHWEST:"NW",SOUTHEAST:"SE",SOUTHWEST:"SW",
  FIRST:"1ST",SECOND:"2ND",THIRD:"3RD",FOURTH:"4TH",FIFTH:"5TH",SIXTH:"6TH",SEVENTH:"7TH",EIGHTH:"8TH",NINTH:"9TH",TENTH:"10TH"};
function normAddr(s){
  s = String(s || "").toUpperCase().split(",")[0].replace(/[.#]/g, " ").replace(/\b(UNIT|APT|STE|SUITE)\b.*$/, "");
  let t = s.split(/\s+/).filter(Boolean).map(w => ABBR[w] || w);
  if (t.length && /^\d{5}(-\d{4})?$/.test(t[t.length-1])) t.pop();
  if (t.length > 2 && /^\d+$/.test(t[0]) && /^[A-Z]$/.test(t[1]) && !/^(N|S|E|W)$/.test(t[1])) t.splice(1, 1);  // unit-lot letter: 824 A S ORCAS ST
  return t.join(" ");
}
let ADDR = null;
function buildAddrIndex(){
  ADDR = new Map();
  const add = (key, item) => { if (!key || !/^\d/.test(key)) return; (ADDR.get(key) || ADDR.set(key, []).get(key)).push(item); };
  P.forEach(p => { if (p.m) add(normAddr(p.address), {kind:"proj", p, label:p.address, jur:p.jur}); });
  (LY.parcels?.f || []).forEach(f => { const [pin, a] = f.a; if (!a || !pin) return;
    add(normAddr(a), {kind:"parcel", pin, label:a, jur:"Shoreline", f}); });
}
function addrMatches(q){
  if (!ADDR) buildAddrIndex();
  const k = normAddr(q); if (!/^\d+\s+\S/.test(k)) return [];
  const exact = ADDR.get(k) || [];
  if (exact.length) return exact;
  const out = []; for (const [key, items] of ADDR) { if (key.startsWith(k + " ") || key === k) out.push(...items); if (out.length > 8) break; }
  return out;
}
function openMatch(m){
  if (m.kind === "proj") { select(m.p, true); return; }
  const c = L.latLngBounds(m.f.ll.flat()).getCenter();
  map.flyTo(c, 19, {duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : .6});
  openParcel(m.pin, c.lat, c.lng, m.label);
}

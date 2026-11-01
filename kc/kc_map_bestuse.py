"""Build step 6: the parcel card's "Best use & offers" (the deal system's underwriting on the map), the cost settings panel,
and the numbers saved onto the deal record.   python map_bestuse_patch.py <site/index.html>"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()


def sub(a, b):
    global s
    assert s.count(a) == 1, a[:90]
    s = s.replace(a, b)


# ---- comps load once per lot, shared by the Comps section and the underwriting ----
sub('''  let res = null, how = "";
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
  ctx._comps = res;''',
    '''  let got;
  try { got = await compsFor(pin, t => { const n = el.querySelector(".note"); if (n) n.textContent = t; }); }
  catch(e) { if (el.isConnected) el.innerHTML = head + `<div class="note">Comps could not be computed (${esc(e.message)}).</div>`; return; }
  if (!el.isConnected) return;
  if (!got) { el.innerHTML = head + `<div class="note">Comps are computed for the target ZIPs; this parcel is outside them.</div>`; return; }
  const res = got.res, how = got.how;
  ctx._comps = res;''')
sub('''function compsSlot(pin, r, ctx){''',
    '''const CFOR = new Map();           // pin -> promise of {res, how, studied} (or null outside the target ZIPs)
function compsFor(pin, onStage){
  if (CFOR.has(pin)) return CFOR.get(pin);
  const pr = (async () => {
    try { const R = await compsResults();
      if (R[pin]) return {res: R[pin], studied: true, how: `From the deal system's study of ${esc(R[pin].as_of)} (King County sales through ${esc(R[pin].sales_through || "")}).`}; }
    catch(e) { /* no saved results: compute them */ }
    if (onStage) onStage("Computing comps from King County sales…");
    const d = await compsData(), inp = compsInput(d, pin);
    if (!inp) return null;
    return {res: window.ADIComps.comps(inp, {sales: d.sales, hud: d.hud}), studied: false,
            how: `Computed just now by the deal system's method from King County sales through ${esc(d.sales.through)}. Not studied yet: no rental listings or for-sale comps.`};
  })();
  CFOR.set(pin, pr); pr.catch(() => CFOR.delete(pin));
  return pr;
}
function compsSlot(pin, r, ctx){''')

BLOCK = r'''// ---------- best use, offers and cost settings (build step 6): the deal system's underwriting (ArchDraw lib/underwrite.js as
// e/underwrite.js) on the lot's comps. A screened lot is underwritten from its screen card (m/screens.gz.txt), as the deal system does;
// any other lot from its Assessor facts, zoning and site fit at its likely price (assessed value x the ZIP's sale ratio, m/rates.json).
// Cost settings: the defaults in e/cost-settings.js, with your changes kept in your private store (this browser when signed out). ----------
const COSTS = {defaults: null, over: {}, ready: null};
const BU = new Map();              // pin -> {r, ctx} for the open best-use sections
let UWD = null;
const getPath = (o, p) => p.split(".").reduce((a, k) => a == null ? undefined : a[k], o);
function setPath(o, p, v){ const ks = p.split("."); let a = o; for (const k of ks.slice(0, -1)) { if (a[k] == null) return; a = a[k]; } a[ks[ks.length - 1]] = v; }
function applyCosts(){
  const s = JSON.parse(JSON.stringify(COSTS.defaults));
  Object.entries(COSTS.over).forEach(([p, v]) => { if (getPath(s, p) !== undefined) setPath(s, p, v); });
  window.COST_SETTINGS = s;
}
function costReady(){
  return COSTS.ready || (COSTS.ready = (async () => {
    for (const f of ["e/cost-index.js", "e/cost-settings.js", "e/underwrite.js"]) await loadScriptOnce(f);
    COSTS.defaults = JSON.parse(JSON.stringify(window.COST_SETTINGS));
    for (let i = 0; i < 40 && MY.mode === "loading"; i++) await new Promise(res => setTimeout(res, 250));   // your store connects just after load
    try {
      if (MY.mode === "db" && MY.col) { const d = await MY.col.doc("cost-settings").get(); COSTS.over = (d.exists && (d.data() || {}).o) || {}; }
      else COSTS.over = JSON.parse(localStorage.getItem("kc-cost-settings-v1") || "{}");
    } catch(e) { COSTS.over = {}; }
    applyCosts();
  })().catch(e => { COSTS.ready = null; throw e; }));
}
function uwData(){
  return UWD || (UWD = Promise.all([fetchGz("m/screens.gz.txt"), getJSON("m/rates.json")]).then(([screens, rates]) => ({screens, rates}))
    .catch(e => { UWD = null; throw e; }));
}
async function uwInput(pin, got, d){       // the lot as lib/underwrite.js reads it (lotFrom)
  const rates = {r30: d.rates.r30, prime: d.rates.prime}, sc = d.screens[pin];
  if (sc) return Object.assign({}, sc, {products: got.res.products, rates, screened: true});
  const cd = await compsData(), T = cd.subj, i = cd.at.get(pin);
  if (i === undefined) return null;
  const city = String(T.city[i] || "").toLowerCase().replace(/\b\w/g, c => c.toUpperCase()), zone = T.zone[i] == null ? "" : T.zones[T.zone[i]], lot = T.lot[i] || 0;
  if (FITMETA && !FIT) await ensureFit().catch(() => {});
  const k = FIT && FIT.at ? FIT.at.get(pin) : undefined, linkFt = k !== undefined ? FIT.lrt[k] : null;
  await loadZoning();
  const u = unitsAllowed(city, zone, lot, linkFt), e = u.ez.effective, ratio = d.rates.zip_ratio[T.zip[i]] || d.rates.ratio_default;
  return {pin, address: "", city, zone,
    facts: {lot_sf: lot, house_sf: T.sf[i] || 0, condition: T.cond[i] || 3, year_built: T.yb[i] || 1950, oil_heat: !!T.oil[i]},
    rules: {homes: e.maxUnits == null ? "no maximum" : e.maxUnits, split_lots: e.splitLots || 1, lot_sf: lot, notes: u.ez.baseZoning ? [] : ["Zone not modelled yet"]},
    quick: {likely_price: T.assessed[i] ? Math.round(T.assessed[i] * ratio / 1000) * 1000 : null},
    site: {corner: k !== undefined && !!FIT.cor[k], link_ft: linkFt}, checks: [], products: got.res.products, rates, screened: false};
}
function marketOf(inp, res){               // market value: the deal system's for a studied lot, else the middle of the likely price and the comps
  if (inp.market) return inp.market;
  const g = res.products.find(x => x.product === (inp.facts.house_sf ? "asis" : "land") && !x.error);
  const v = [inp.quick.likely_price, g && g.base].filter(Boolean).sort((a, b) => a - b);
  return v.length ? (v.length === 2 ? (v[0] + v[1]) / 2 : v[0]) : null;
}
function bestUseSlot(pin, r, ctx){
  const id = "pcb-" + pin; BU.set(pin, {r, ctx});
  setTimeout(() => fillBestUse(document.getElementById(id), pin, r, ctx), 0);
  return `<details class="pc" open id="${id}"><summary>Best use &amp; offers</summary><div class="note">Underwriting…</div></details>`;
}
async function fillBestUse(el, pin, r, ctx){
  if (!el) return;
  const head = `<summary>Best use &amp; offers</summary>`, fail = t => { if (el.isConnected) el.innerHTML = head + `<div class="note">${t}</div>`; };
  let got, d, inp, res, key, m;
  try {
    await costReady(); d = await uwData(); got = await compsFor(pin);
    if (!got) return fail("Comps and underwriting cover the target ZIPs; this parcel is outside them.");
    inp = await uwInput(pin, got, d);
  } catch(e) { return fail(`The underwriting could not run (${esc(e.message)}).`); }
  if (!el.isConnected) return;
  if (!inp || !inp.quick.likely_price) return fail("No assessed value on record, so there is no likely price to underwrite at.");
  try { const U = window.ADIUnderwrite; res = U.underwrite(inp); key = U.bestPlan(res); m = key ? U.menu(res.lot, key) : null; }
  catch(e) { return fail(`The underwriting could not run (${esc(e.message)}).`); }
  const mv = marketOf(inp, got.res);
  ctx._uw = {res, key, m, mv, inp};
  el.innerHTML = head + bestUseHTML(pin, inp, res, key, m, mv, d.rates);
  el.querySelector("[data-uw=settings]").onclick = openCostPanel;
  const sv = el.querySelector("[data-uw=save]"); if (sv) sv.onclick = () => { saveNumbers(pin, ctx); fillBestUse(el, pin, r, ctx); };
}
function bestUseHTML(pin, inp, res, key, m, mv, rates){
  const top = s => Math.max(s.max.base.ceiling || 0, (s.exception || {}).ceiling || 0), ofMv = v => mv && v ? ` <span class="note">${Math.round(100 * v / mv)}%</span>` : "";
  const sells = res.strategies.filter(s => s.cases.base.kind === "sell").sort((a, b) => top(b) - top(a) || b.cases.base.net - a.cases.base.net);
  const others = res.strategies.filter(s => s.cases.base.kind !== "sell");
  const nm = b => esc(b.name) + (b.units ? `<br><span class="note">${b.units} townhomes${b.house_value ? " + the house" : ""}, build ${money(b.build_cost)}</span>` : "");
  const sellRows = sells.map(s => { const b = s.cases.base, x = s.max.base, ex = s.exception && s.exception.ceiling;
    return `<tr${s.key === key ? ` style="font-weight:600"` : ""}><td>${nm(b)}</td><td>${x.ceiling ? money(x.ceiling) + ofMv(x.ceiling) : ex ? money(ex) + ofMv(ex) + `<br><span class="note">new-build exception</span>` : `<span class="note">fails at any price</span>`}</td>
      <td>${money(b.net)} <span class="note">${b.roc}%</span></td><td>${money(b.gross)}</td></tr>`; }).join("");
  const otherRows = others.map(s => { const b = s.cases.base;
    const v = b.kind === "hold" ? `${money(b.hold.cash_flow)}/mo <span class="note">DSCR ${b.hold.dscr ?? "—"}; ${money(b.hold.cash_left_in)} left in</span>` : `costs you ${money(b.cost_to_live)}/mo to live there`;
    return `<tr><td>${esc(b.name)}</td><td>${s.max.base.ceiling ? money(s.max.base.ceiling) + ofMv(s.max.base.ceiling) : `<span class="note">fails at any price</span>`}</td><td colspan="2">${v}</td></tr>`; }).join("");
  let offers = `<p class="note">No sale plan meets the purchase rule and ${Math.round(100 * window.COST_SETTINGS.dealSystem.criteria.profit_min_roc)}% on cost at any price.</p>`;
  if (m) {
    const o = Object.fromEntries(m.options.map(x => [x.code, x])), best = Math.max(...m.options.map(x => x.max));
    const g = !mv ? "" : o.A.max >= .85 * mv ? "A" : (o.B.max >= .85 * mv || o.C.max >= .85 * mv) ? "B" : best >= .70 * mv ? "C" : "D";
    offers = `<p style="margin:8px 0 4px"><b>Offers on ${esc(m.strategy)}</b>${g ? ` · <span class="gpill g${g}">${g}</span> <span class="note">by the rubric against market value ${money(mv)}</span>` : ""}</p>
      ${m.exception ? `<p class="note">Priced under the new-build exception to the 70% rule: needs your sign-off.</p>` : ""}
      <div class="tablewrap"><table><tr><th></th><th>Up to</th><th>Seller nets at closing</th><th>Seller gets in all</th><th>Your net</th></tr>
      ${m.options.map(x => `<tr title="${esc(x.terms)}"><td><b>${x.code}</b></td><td>${money(x.max)}${ofMv(x.max)}</td><td>${money(x.seller_at_close)}</td><td>${money(x.seller_total)}</td>
        <td>${money(x.own.net)} <span class="note">${x.own.roc}% · ${x.own.share}% of value</span></td></tr>`).join("")}</table></div>
      <p class="note">Open at ${money(m.opening)}. A: cash or hard money, fast close. B: ${Math.round(100 * window.COST_SETTINGS.dealSystem.offer.note_down)}% down, the seller carries the land.
        C: option, close when the plat records. Each is underwritten with its own financing.</p>`;
  }
  const e = MY.m.get(pin), saved = e && e.u ? `<p class="note">Saved to your deal ${esc(e.u.d)}: ${esc(e.u.p || "no plan")}${e.u.A ? `, A ${money(e.u.A)}, B ${money(e.u.B)}, C ${money(e.u.C)}` : ""}.</p>` : "";
  const nOver = Object.keys(COSTS.over).length, model = window.COST_SETTINGS.model === "perSF" ? "per-square-foot model" : "itemized cost library";
  return `<p class="note">${inp.screened ? "Screened lot: underwritten from its screen card, as the deal system does." :
      "Not screened yet: homes from the zoning data, price from assessed value × the ZIP's sale ratio; the never-buy checks (slope, wetland, flood, sewer) have not run."}
    At the likely price ${money(res.price)}; ${model}${nOver ? `, ${nOver} cost${nOver === 1 ? "" : "s"} changed from the defaults` : ""};
    30-year ${(100 * rates.r30).toFixed(2)}%, prime ${(100 * rates.prime).toFixed(2)}% (${esc(rates.r30_date)}).</p>
    ${res.notes.length ? `<p class="note">${res.notes.map(esc).join(" · ")}</p>` : ""}
    <div class="tablewrap"><table><tr><th>Plan, best first</th><th>Most you can pay</th><th>Net at the likely price</th><th>Finished value</th></tr>${sellRows}${otherRows}</table></div>
    ${offers}${saved}
    <div class="findacts">${m ? `<button type="button" class="findbtn" data-uw="save">${e && e.s === "d" ? "Save these numbers to your deal" : "Save as deal with these numbers"}</button>` : ""}
      <button type="button" class="linkbtn" data-uw="settings">Cost settings</button></div>`;
}
function saveNumbers(pin, ctx){            // a small snapshot on the deal record: plan, ceiling, offers, market value, the price and model used
  const u = ctx._uw; if (!u || !u.m) return;
  const o = Object.fromEntries(u.m.options.map(x => [x.code, x.max]));
  const snap = {d: new Date().toISOString().slice(0, 10), k: u.key, p: u.m.strategy, c: u.m.ceiling, A: o.A, B: o.B, C: o.C, mv: u.mv ? Math.round(u.mv) : null,
                lp: u.res.price, md: window.COST_SETTINGS.model, ex: !!u.m.exception};
  const f = pinInfo(pin), e = MY.m.get(pin);
  myPut(pin, e && e.s === "d" ? {...e, u: snap} : {s: "d", g: "", tg: [], n: "", a: f.a || "", c: f.c || "", y: f.y, x: f.x, t: Date.now(), u: snap});
}
// the cost settings panel: [path in COST_SETTINGS, label, unit]; % fields are fractions shown as percents
const COST_FIELDS = [
  ["Build cost", [["dealSystem.criteria.hard_cost_hired_sf", "New homes, hired builder", "$/sf"], ["dealSystem.criteria.hard_cost_owner_sf", "New homes, owner-builder", "$/sf"],
    ["dealSystem.costs.site", "Site work per project", "$"], ["dealSystem.costs.site_per_home", "Site work per home", "$"], ["dealSystem.costs.demolition", "Demolition", "$"],
    ["dealSystem.costs.hard_contingency", "Hard-cost contingency", "%"], ["dealSystem.costs.builders_risk", "Builder's risk insurance", "%"]]],
  ["Soft costs and fees", [["dealSystem.costs.design_per_home", "Design per home", "$"], ["dealSystem.costs.misc_per_home", "Other per home", "$"],
    ["dealSystem.costs.city.Seattle.permit", "Seattle permit per home", "$"], ["dealSystem.costs.city.Seattle.utility", "Seattle utility and impact fees per home", "$"],
    ["dealSystem.costs.city.Seattle.street.0", "Seattle street work, one frontage", "$"], ["dealSystem.costs.city.Seattle.street.1", "Seattle street work, corner", "$"],
    ["dealSystem.costs.city.Shoreline.permit", "Shoreline permit per home", "$"], ["dealSystem.costs.city.Shoreline.utility", "Shoreline utility and impact fees per home", "$"],
    ["dealSystem.costs.city.Shoreline.street.0", "Shoreline street work", "$"], ["dealSystem.costs.studies", "Survey, geotech, arborist", "$"], ["dealSystem.costs.legal", "Legal", "$"],
    ["dealSystem.costs.plat.short", "Short plat", "$"], ["dealSystem.costs.plat.unit_lot", "Unit-lot plat", "$"], ["dealSystem.costs.plat_per_lot", "Plat, per lot", "$"],
    ["dealSystem.costs.soft_contingency", "Soft-cost contingency", "%"]]],
  ["Renovation", [["dealSystem.costs.rehab_sf.1", "Poor condition", "$/sf"], ["dealSystem.costs.rehab_sf.2", "Fair condition", "$/sf"], ["dealSystem.costs.rehab_sf.3", "Average condition", "$/sf"],
    ["dealSystem.costs.rehab_sf.4", "Good condition", "$/sf"], ["dealSystem.costs.rehab_min", "Minimum renovation", "$"], ["dealSystem.costs.oil_tank", "Oil tank removal", "$"]]],
  ["Selling, holding and loans", [["dealSystem.costs.sale_commission", "Sale commission", "%"], ["dealSystem.costs.sale_closing", "Sale closing", "%"],
    ["dealSystem.costs.closing", "Purchase closing", "%"], ["dealSystem.costs.tax", "Property tax a year", "%"], ["dealSystem.costs.points", "Loan points", "%"],
    ["dealSystem.costs.spread.construction_over_prime", "Construction loan over prime", "%"], ["dealSystem.criteria.construction_ltc", "Loan to cost", "%"]]],
  ["Your rules", [["dealSystem.criteria.rule70_high", "Purchase rule: price and work at most", "%"], ["dealSystem.criteria.rule70_low", "Opening offer at", "%"],
    ["dealSystem.criteria.profit_min_roc", "Profit on cost required", "%"], ["dealSystem.criteria.profit_min_net", "Net profit target", "$"]]],
  ["Per-square-foot model (ArchDraw)", [["constructionCostPerSF.WA", "Construction cost, Washington", "$/sf"], ["seismicPremium", "Seismic premium", "×"], ["softCostFactor", "Soft-cost factor", "×"]]],
];
function openCostPanel(){
  if (document.getElementById("costPanel")) return;
  const S = window.COST_SETTINGS, D = COSTS.defaults, shown = (p, u) => { const v = getPath(S, p); return u === "%" ? +(100 * v).toFixed(4) : v; };
  const w = document.createElement("div"); w.id = "costPanel";
  w.style.cssText = "position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:5000;display:grid;place-items:center;padding:16px";
  w.innerHTML = `<div role="dialog" aria-modal="true" aria-labelledby="cpT" style="background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:10px;max-width:560px;width:100%;max-height:85vh;overflow:auto;padding:16px 18px">
    <h2 id="cpT" style="margin:0 0 6px;font:600 20px var(--f-display)">Cost settings</h2>
    <p class="note">The deal system's cost library and ArchDraw's per-square-foot model, until a set of contractor bids replaces them. Changes are saved to your private store
      and every parcel card uses them. ${Object.keys(COSTS.over).length ? `${Object.keys(COSTS.over).length} changed from the defaults.` : "All at the defaults."}</p>
    <label class="label" for="cpModel">Build-cost model</label>
    <select id="cpModel"><option value="itemized"${S.model !== "perSF" ? " selected" : ""}>Itemized (the deal system's cost library)</option><option value="perSF"${S.model === "perSF" ? " selected" : ""}>Per square foot (ArchDraw)</option></select>
    ${COST_FIELDS.map(([g, fs]) => `<h3 class="label" style="margin:14px 0 6px">${esc(g)}</h3><div style="display:grid;grid-template-columns:1fr 120px;gap:6px 10px;align-items:center">
      ${fs.map(([p, l, u]) => `<label for="cp-${p}" style="font-size:13px">${esc(l)} <span class="note">${u}${getPath(S, p) !== getPath(D, p) ? ` · default ${u === "%" ? +(100 * getPath(D, p)).toFixed(4) : getPath(D, p)}` : ""}</span></label>
        <input id="cp-${p}" data-p="${p}" data-u="${u}" type="number" step="any" value="${shown(p, u)}" style="width:100%;font:inherit;font-size:13px;padding:4px 6px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)">`).join("")}</div>`).join("")}
    <p class="note" id="cpMsg" role="status"></p>
    <div class="findacts"><button type="button" class="findbtn" id="cpSave">Save</button><button type="button" class="linkbtn" id="cpReset">Back to the defaults</button><button type="button" class="linkbtn" id="cpClose">Close</button></div></div>`;
  document.body.appendChild(w);
  const close = () => { w.remove(); document.removeEventListener("keydown", esck); }, esck = ev => { if (ev.key === "Escape") close(); };
  document.addEventListener("keydown", esck);
  w.addEventListener("click", ev => { if (ev.target === w) close(); });
  w.querySelector("#cpClose").onclick = close;
  const save = async over => {
    w.querySelector("#cpSave").disabled = true;
    try {
      if (MY.mode === "db" && MY.col) await MY.col.doc("cost-settings").set({o: over, t: Date.now()});
      else localStorage.setItem("kc-cost-settings-v1", JSON.stringify(over));
      COSTS.over = over; applyCosts(); close();
      BU.forEach(({r, ctx}, pin) => { const el = document.getElementById("pcb-" + pin); if (el) fillBestUse(el, pin, r, ctx); else BU.delete(pin); });
    } catch(e) { w.querySelector("#cpMsg").textContent = `Not saved (${(e && (e.message || e.code)) || e}).`; w.querySelector("#cpSave").disabled = false; }
  };
  w.querySelector("#cpSave").onclick = () => {
    const over = {}, mdl = w.querySelector("#cpModel").value;
    if (mdl !== D.model) over.model = mdl;
    w.querySelectorAll("input[data-p]").forEach(i => { const p = i.dataset.p, raw = parseFloat(i.value); if (!isFinite(raw)) return;
      const v = i.dataset.u === "%" ? raw / 100 : raw, d = getPath(D, p); if (Math.abs(v - d) > 1e-9) over[p] = v; });
    save(over);
  };
  w.querySelector("#cpReset").onclick = () => save({});
  w.querySelector("#cpModel").focus();
}
'''
sub("async function propCard(el, pins, ctx){", BLOCK + "async function propCard(el, pins, ctx){")
sub("${compsSlot(pin, r, ctx)}", "${compsSlot(pin, r, ctx)}\n    ${bestUseSlot(pin, r, ctx)}")
open(p, "w", encoding="utf-8").write(s)
print("patched", p)

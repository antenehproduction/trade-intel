"""Writes kc/target_patch.json: the "Target list" layer and card on the map (apply after fit_patch.json).
  python kc/kc_target_patch.py <page with fav + d4d + county + deals + cards + clicks + fit patches applied>
  python kc/kc_apply_patch.py <page> kc/target_patch.json
Publish data/kc/county_out/t/ as t/ next to the page (from kc_target_page.py).
Adds: diamond markers colored by tier (qualifies at market / at <=15% off / stretch / fails), a folding sidebar card with
tier and plan chips, the best lots first (click to open the property), "Zoom to these", a layer switch, a 70% box on the
property card, overlap-picker support, and lots on your Not-interested list drop out."""
import json, sys

page = open(sys.argv[1], encoding="utf-8").read().split("\n")


def line(prefix):
    hits = [l for l in page if l.startswith(prefix)]
    assert len(hits) == 1, (prefix, len(hits))
    return hits[0]


CSS = r"""/* target list (70% rule) */
:root{--tg-1:#1f8a4c;--tg-2:#2f6fd0;--tg-3:#c98a12;--tg-4:#8a8f98}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--tg-1:#4cc27f;--tg-2:#6c9cf0;--tg-3:#e0a83a;--tg-4:#7c8594}}
:root[data-theme="dark"]{--tg-1:#4cc27f;--tg-2:#6c9cf0;--tg-3:#e0a83a;--tg-4:#7c8594}
.tgm{display:block;width:10px;height:10px;margin:3px;transform:rotate(45deg);border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.45)}
.tgd{display:inline-block;width:9px;height:9px;transform:rotate(45deg);margin:4px 1px 0}
.tgpct{font:600 12px var(--f-mono);font-variant-numeric:tabular-nums}"""

JS = r"""// ---------- target list: NR 7,000+ sf, long-term owners, corner or alley, scored with the 70% rule (kc_target_*.py; t/ next to the page) ----------
const TGT = [["Qualifies at market", "--tg-1"], ["Qualifies at ≤15% off", "--tg-2"], ["Stretch (15–25% off)", "--tg-3"], ["Fails", "--tg-4"]];
const TGP = [["S", "Split & sell lot"], ["K", "Renovate + cottage"], ["R", "Renovate & rent"]];
const TG = {rows: null, byPin: new Map(), tiers: new Set([0, 1, 2]), plans: new Set(["S", "K", "R"]), shown: 150};
const targetLayer = L.layerGroup().addTo(map);
(() => {   // the sidebar card, registered with the folding cards
  const fav = document.getElementById("favBox"), box = document.createElement("div");
  box.className = "favbox"; box.id = "tgBox";
  box.innerHTML = `<div class="row"><span class="label">Target list · 70% rule <span class="n" id="tgCount">loading…</span></span><button type="button" class="linkbtn" id="tgFit">Zoom to these</button></div>
    <div class="chips" id="tgTiers"></div><div class="chips" id="tgPlans"></div>
    <p class="note" id="tgNote">NR lots 7,000+ sf, no market sale in 20+ years, corner or alley. Max offer = 70% of the finished value minus the work.</p>
    <div class="findlist" id="tgList" role="list"></div>`;
  fav.parentNode.insertBefore(box, fav);
  const row = box.firstElementChild, lab = row.querySelector(".label"), b = document.createElement("button");
  b.type = "button"; b.className = "cardhd"; b.innerHTML = `<span class="chev" aria-hidden="true">▸</span>`; row.insertBefore(b, lab); b.appendChild(lab);
  const c = {id: "tgBox", name: "Target list", el: box, btn: b};
  b.addEventListener("click", () => { CST.open[c.id] = !CST.open[c.id]; cardsApply(); cSave(); });
  CARDS.splice(2, 0, c);
  if (!("tgBox" in CST.open)) CST.open.tgBox = true;
  cardsApply();
})();
const tgUSD = v => "$" + (v >= 1e6 ? (v / 1e6).toFixed(2) + "M" : Math.round(v / 1e3) + "k");
const tgOn = r => TG.tiers.has(r.tier) && TG.plans.has(r.plan) && !isRej(r.pin);
function drawTargets(){
  if (!TG.rows) return;
  const vis = TG.rows.filter(tgOn).sort((a, b) => b.mao_pct - a.mao_pct);
  const cnt = (k, v) => TG.rows.filter(r => r[k] === v && !isRej(r.pin)).length;
  document.getElementById("tgCount").textContent = `${vis.length.toLocaleString("en-US")} shown`;
  document.getElementById("tgTiers").innerHTML = TGT.map(([t, c], i) => `<button type="button" class="chip" data-tgt="${i}" aria-pressed="${TG.tiers.has(i)}"><i class="tgd" style="background:var(${c})"></i>${esc(t)} <span class="n">${cnt("tier", i)}</span></button>`).join("");
  document.getElementById("tgPlans").innerHTML = TGP.map(([p, l]) => `<button type="button" class="chip" data-tgp="${p}" aria-pressed="${TG.plans.has(p)}">${esc(l)} <span class="n">${cnt("plan", p)}</span></button>`).join("");
  document.getElementById("tgList").innerHTML = vis.slice(0, TG.shown).map(r => `<button class="item" role="listitem" data-tgpin="${esc(r.pin)}"><i class="tgd" style="background:var(${TGT[r.tier][1]})"></i>
      <span><span class="addr">${esc(r.addr || "Parcel " + r.pin)}</span> <span class="sub">${esc(r.zip)}</span><br>
      <span class="sub">${esc(r.plan_label)}</span><br><span class="sub">max offer ${tgUSD(r.mao)} · likely ${tgUSD(r.price)} · ${num_(r.lot)} sf lot${r.corner ? " · corner" : ""}${r.alley ? " · alley" : ""}</span></span>
      <span class="yr"><span class="tgpct" style="color:var(${TGT[r.tier][1]})">${Math.round(r.mao_pct)}%</span><br>of price</span></button>`).join("")
    + (vis.length > TG.shown ? `<button type="button" class="linkbtn" id="tgMore" style="padding:8px 10px">Show ${Math.min(300, vis.length - TG.shown)} more</button>` : "");
  targetLayer.clearLayers();
  if (!document.getElementById("lyTargets").checked) return;
  vis.forEach(r => {
    const m = L.marker([r.lat, r.lng], {icon: L.divIcon({className: "cmark", html: `<i class="tgm" style="background:var(${TGT[r.tier][1]})"></i>`, iconSize: [16, 16], iconAnchor: [8, 8]}),
      keyboard: false, zIndexOffset: 300, title: `${r.addr || r.pin} · max offer ${Math.round(r.mao_pct)}% of price`});
    m.on("click", () => openParcel(r.pin, r.lat, r.lng, r.addr)); targetLayer.addLayer(m); });
}
function targetHTML(pin){
  const r = TG.byPin.get(pin); if (!r) return "";
  return `<div class="fitbox"><span class="label">Target list · 70% rule</span>
    <p><b style="color:var(${TGT[r.tier][1]})">${esc(TGT[r.tier][0])}</b> · max offer <b>${tgUSD(r.mao)}</b>, ${Math.round(r.mao_pct)}% of the likely price ${tgUSD(r.price)}</p>
    <p>Best plan: ${esc(r.plan_label)} · finished value ${tgUSD(r.arv)} · work ${tgUSD(r.work)}${r.last_sale ? " · last market sale " + esc(r.last_sale) : " · no market sale on record"}${r.flags ? " · " + esc(r.flags) : ""}</p>
    <p class="note">Screening estimate: 70% of the finished value (renovated nearby sales, 40th percentile) minus the work. Verify before an offer.</p></div>`;
}
fetchGz("t/targets.gz.txt").then(d => {
  TG.rows = d.rows.map(r => Object.fromEntries(d.cols.map((c, i) => [c, r[i]])));
  TG.rows.forEach(r => TG.byPin.set(r.pin, r));
  drawTargets();
}).catch(() => { document.getElementById("tgCount").textContent = ""; document.getElementById("tgNote").textContent = "The target list could not be loaded. Reload the page to try again."; });
document.getElementById("tgTiers").addEventListener("click", e => { const b = e.target.closest("[data-tgt]"); if (!b) return;
  const k = +b.dataset.tgt; TG.tiers.has(k) ? TG.tiers.delete(k) : TG.tiers.add(k); TG.shown = 150; drawTargets(); });
document.getElementById("tgPlans").addEventListener("click", e => { const b = e.target.closest("[data-tgp]"); if (!b) return;
  const k = b.dataset.tgp; TG.plans.has(k) ? TG.plans.delete(k) : TG.plans.add(k); TG.shown = 150; drawTargets(); });
document.getElementById("tgList").addEventListener("click", e => {
  if (e.target.closest("#tgMore")) { TG.shown += 300; drawTargets(); return; }
  const b = e.target.closest("[data-tgpin]"); if (!b) return; const r = TG.byPin.get(b.dataset.tgpin);
  goTo(r.lat, r.lng); openParcel(r.pin, r.lat, r.lng, r.addr); });
document.getElementById("tgFit").addEventListener("click", () => { if (!TG.rows) return; const v = TG.rows.filter(tgOn); if (!v.length) return;
  if (!document.getElementById("lyTargets").checked) { document.getElementById("lyTargets").checked = true; drawTargets(); }
  map.flyToBounds(L.latLngBounds(v.map(r => [r.lat, r.lng])).pad(.05), {duration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : .6}); });
document.getElementById("lyTargets").addEventListener("change", drawTargets);
"""

patch = [
    {"after": line(".fitbox p{margin:4px 0 0}"), "lines": CSS.split("\n")},
    {"after": line('      <label><input type="checkbox" id="lyDeals" checked> My saved deals</label>'), "lines": ['      <label><input type="checkbox" id="lyTargets" checked> Target list (70% rule)</label>']},
    {"replace": [line("    ${fitHTML(pin)}")], "lines": ["    ${fitHTML(pin)}", "    ${targetHTML(pin)}"]},
    # overlap picker lists target markers too
    {"after": line("  D4D.forEach(s => { if (s.m && map.hasLayer(s.m) && onIcon(s.m)) out.push("), "lines": [
        '  targetLayer.eachLayer(m => { if (onIcon(m)) out.push({layer: m, label: (m.options.title || "").split(" · ")[0], kind: "Target list", c: "var(--tg-1)"}); });']},
    # a lot marked Not interested drops out of the target list too
    {"replace": [line("  renderMy(); refreshBars(); drawDeals();")], "lines": ["  renderMy(); refreshBars(); drawDeals(); drawTargets();"]},
    {"before": "function buildLegend(){", "lines": JS.split("\n") + [""]},
]
json.dump(patch, open("kc/target_patch.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("wrote kc/target_patch.json", len(patch), "entries")

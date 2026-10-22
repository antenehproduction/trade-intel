"""Writes kc/cards_patch.json: sidebar cards fold open/closed, and a "Cards" chip row shows or hides each card (apply after deals_patch.json).
  python kc/kc_cards_patch.py <page with fav + d4d + county + deals patches applied>
  python kc/kc_apply_patch.py <page> kc/cards_patch.json
Cards: Find properties, My deals & not interested, Saved homes, Drive for dollars, Build-site filters (the jurisdiction,
grade, type, status, zone, terrain and year filters, moved into their own card). Each header is a button that opens or
closes the card; "Open all / Close all" folds every shown card; the chips hide or show each card and "All cards" all of
them. A search (typed, drawn area or "Show as search") opens Find properties. The choices are remembered in this browser."""
import json, sys

page = open(sys.argv[1], encoding="utf-8").read().split("\n")


def line(prefix):
    hits = [l for l in page if l.startswith(prefix)]
    assert len(hits) == 1, (prefix, len(hits))
    return hits[0]


CSS = r"""/* sidebar cards fold open/closed; the Cards chips show or hide them */
.favbox[hidden]{display:none}
.favbox.shut > :not(:first-child){display:none!important}
.cardbar{display:grid;gap:6px}
.cardhd{display:inline-flex;align-items:center;gap:7px;background:none;border:0;padding:2px 0;margin:0;cursor:pointer;color:inherit;font:inherit;text-align:left}
.cardhd:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}
.cardhd .chev{display:inline-block;width:10px;font-size:10px;color:var(--muted);transition:transform .15s}
.favbox:not(.shut) .cardhd .chev{transform:rotate(90deg)}
.cardhd:hover .label{color:var(--ink)}
@media (prefers-reduced-motion: reduce){.cardhd .chev{transition:none}}"""

HTML = ['        <div class="cardbar"><div class="row"><span class="label">Cards</span><button type="button" class="linkbtn" id="cardFold">Open all</button></div>',
        '          <div class="chips" id="cardChips" aria-label="Show or hide cards"></div></div>']

JS = r"""// ---------- sidebar cards: each header folds its card open/closed; the "Cards" chips show or hide whole cards ----------
const CARDS = (() => {
  const fav = document.getElementById("favCount").closest(".favbox"), d4d = document.getElementById("d4dBox");
  fav.id = "favBox";
  // everything after drive for dollars is the build-site filters: give it its own card
  const site = document.createElement("div"); site.className = "favbox"; site.id = "siteBox";
  site.innerHTML = `<div class="row"><span class="label">Build-site filters</span></div>`;
  while (d4d.nextSibling) site.appendChild(d4d.nextSibling);
  d4d.parentNode.appendChild(site);
  return [["findBox", "Find properties"], ["myBox", "My deals"], ["favBox", "Saved homes"], ["d4dBox", "Drive for dollars"], ["siteBox", "Build-site filters"]]
    .map(([id, name]) => ({id, name, el: document.getElementById(id)}));
})();
const CST = (() => { let o = null; try { o = JSON.parse(localStorage.getItem("kc-cards-v1")); } catch(e) {} o = o || {}; o.open = o.open || {}; o.hide = o.hide || {}; return o; })();
const cSave = () => { try { localStorage.setItem("kc-cards-v1", JSON.stringify(CST)); } catch(e) {} };
CARDS.forEach(c => {
  const row = c.el.firstElementChild, lab = row.querySelector(".label"), b = document.createElement("button");
  b.type = "button"; b.className = "cardhd"; b.innerHTML = `<span class="chev" aria-hidden="true">▸</span>`;
  row.insertBefore(b, lab); b.appendChild(lab); c.btn = b;
  b.addEventListener("click", () => { CST.open[c.id] = !CST.open[c.id]; cardsApply(); cSave(); });
});
function cardsApply(){
  CARDS.forEach(c => { const on = !!CST.open[c.id]; c.el.classList.toggle("shut", !on); c.btn.setAttribute("aria-expanded", on); c.el.hidden = !!CST.hide[c.id]; });
  const shown = CARDS.filter(c => !CST.hide[c.id]);
  document.getElementById("cardChips").innerHTML = `<button type="button" class="chip" data-card="*" aria-pressed="${shown.length === CARDS.length}">All cards</button>` +
    CARDS.map(c => `<button type="button" class="chip" data-card="${c.id}" aria-pressed="${!CST.hide[c.id]}">${esc(c.name)}</button>`).join("");
  const f = document.getElementById("cardFold"); f.hidden = !shown.length;
  f.textContent = shown.some(c => !CST.open[c.id]) ? "Open all" : "Close all";
}
function openCard(id){ if (!CST.hide[id] && CST.open[id]) return; CST.hide[id] = false; CST.open[id] = true; cardsApply(); cSave(); }
document.getElementById("cardChips").addEventListener("click", e => { const b = e.target.closest("[data-card]"); if (!b) return;
  const k = b.dataset.card;
  if (k === "*") { const all = CARDS.every(c => !CST.hide[c.id]); CARDS.forEach(c => CST.hide[c.id] = all); }
  else CST.hide[k] = !CST.hide[k];
  cardsApply(); cSave(); });
document.getElementById("cardFold").addEventListener("click", () => {
  const shown = CARDS.filter(c => !CST.hide[c.id]), open = shown.some(c => !CST.open[c.id]);
  shown.forEach(c => CST.open[c.id] = open); cardsApply(); cSave(); });
cardsApply();
"""

AREA_LINE = line("  if (AREA.rings.length) F.areas = AREA.rings; else delete F.areas;")
patch = [
    {"after": line(".mylist .sub b{"), "lines": CSS.split("\n")},
    {"before": line('        <div class="row"><input type="search" id="q"'), "lines": HTML},
    # a search shows its results: open the Find card
    {"replace": [AREA_LINE], "lines": [AREA_LINE, '  openCard("findBox");']},
    {"before": "function buildLegend(){", "lines": JS.split("\n") + [""]},
]
json.dump(patch, open("kc/cards_patch.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("wrote kc/cards_patch.json", len(patch), "entries")

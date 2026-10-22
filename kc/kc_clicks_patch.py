"""Writes kc/clicks_patch.json: every dot, lot and result on the map stays clickable (apply after cards_patch.json).
  python kc/kc_clicks_patch.py <page with fav + d4d + county + deals + cards patches applied>
  python kc/kc_apply_patch.py <page> kc/clicks_patch.json
The map draws its layers on stacked full-size canvases (lots, build sites, the orange selection ring). The top canvas used to
swallow every click, so after the first selection no build-site dot could be picked, and site dots hid the lot lines below.
Now a click that hits nothing on one canvas is passed to the canvas underneath; the selection-ring pane ignores the pointer;
find results sit above saved-home and drive-for-dollars markers; and a click where several properties overlap opens a
small list of them, so every result, site, saved home and drive-for-dollars spot can be picked at any zoom. A property card
that finishes loading after you opened another one no longer draws into the new card."""
import json, sys

page = open(sys.argv[1], encoding="utf-8").read().split("\n")


def line(prefix):
    hits = [l for l in page if l.startswith(prefix)]
    assert len(hits) == 1, (prefix, len(hits))
    return hits[0]


FWD = r"""// Stacked canvases: a click that hits nothing on one canvas goes to the canvas underneath (otherwise the top canvas swallows it).
// Must run before any canvas renderer is created: renderers bind _onClick when their canvas is made.
(() => {
  const own = L.Canvas.prototype._onClick;
  L.Canvas.prototype._onClick = function(e){
    if (e.type === "click" && !e._kcFwd) {
      const pt = this._map.mouseEventToLayerPoint(e);
      let hit = false;
      for (let o = this._drawFirst; o && !hit; o = o.next) hit = !!(o.layer.options.interactive && o.layer._containsPoint(pt));
      if (!hit) {
        const c = this._container, was = c.style.pointerEvents; c.style.pointerEvents = "none";
        const under = document.elementFromPoint(e.clientX, e.clientY); c.style.pointerEvents = was;
        if (under && under !== c && under.tagName === "CANVAS") {
          const f = new MouseEvent("click", {bubbles: true, cancelable: true, clientX: e.clientX, clientY: e.clientY, screenX: e.screenX, screenY: e.screenY,
            button: e.button, shiftKey: e.shiftKey, ctrlKey: e.ctrlKey, altKey: e.altKey, metaKey: e.metaKey});
          f._kcFwd = true; under.dispatchEvent(f); return;
        }
      }
    }
    return own.call(this, e);
  };
  // same for the pointer cursor, so hovering a lot under the site-dot canvas still shows a hand
  const move = L.Canvas.prototype._onMouseMove;
  L.Canvas.prototype._onMouseMove = function(e){
    move.call(this, e);
    if (this._hoveredLayer || e._kcFwd || !this._map || this._map.dragging.moving()) return;
    const c = this._container, was = c.style.pointerEvents; c.style.pointerEvents = "none";
    const under = document.elementFromPoint(e.clientX, e.clientY); c.style.pointerEvents = was;
    const low = under && under !== c && under.tagName === "CANVAS" ? under : null;
    if (low) { const f = new MouseEvent("mousemove", {bubbles: true, clientX: e.clientX, clientY: e.clientY}); f._kcFwd = true; low.dispatchEvent(f); }
    c.classList.toggle("leaflet-interactive", !!(low && low.classList.contains("leaflet-interactive")));
  };
})();"""

PICK = r"""// ---------- overlapping markers: a click where several properties overlap lists them, so every one can be picked ----------
const PICKCSS = document.createElement("style");
PICKCSS.textContent = `.pickpop .leaflet-popup-content{margin:8px 10px;min-width:220px}
.picklist{display:grid;gap:2px;max-height:240px;overflow:auto}
.picklist button{display:grid;grid-template-columns:12px 1fr;gap:8px;align-items:start;text-align:left;font:13px/1.3 var(--f-body);color:var(--ink);background:none;border:0;border-radius:6px;padding:6px;cursor:pointer}
.picklist button:hover,.picklist button:focus-visible{background:var(--chip);outline:none}
.picklist .k{display:block;font-size:11.5px;color:var(--muted)}
.picklist i{width:10px;height:10px;border-radius:50%;margin-top:4px;background:var(--muted)}`;
document.head.appendChild(PICKCSS);
function pickCandidates(pt){
  // everything physically under the pointer: a marker's whole icon, a dot's whole radius (+3 px of slack)
  const out = [], box = map.getContainer().getBoundingClientRect();
  const x = pt.x + box.left, y = pt.y + box.top;
  const onIcon = m => { const el = m.getElement && m.getElement(); if (!el) return false;
    // the drawn shape can spill past the icon box (rotated diamonds, borders, shadows): test the box and its children
    return [el, ...el.children].some(e => { const r = e.getBoundingClientRect(); return x >= r.left - 2 && x <= r.right + 2 && y >= r.top - 2 && y <= r.bottom + 2; }); };
  const onDot = m => map.latLngToContainerPoint(m.getLatLng()).distanceTo(pt) <= m.getRadius() + 3;
  if (FIND.res && document.getElementById("lyFind").checked)
    findLayer.eachLayer(m => { if (onIcon(m)) out.push({layer: m, label: m.options.title, kind: "Search result", c: "var(--accent)"}); });
  dealLayer.eachLayer(m => { if (onIcon(m)) out.push({layer: m, label: (m.options.title || "").split(" · ")[0], kind: "My saved deal", c: "var(--g-a)"}); });
  P.forEach(p => { if (p.m && pts.hasLayer(p.m) && onDot(p.m)) out.push({layer: p.m, label: p.address, kind: `Build site · ${p.phase}`, c: p.m.options.fillColor || p.m.options.color}); });
  FAV.forEach(f => { if (f.m && map.hasLayer(f.m) && onIcon(f.m)) out.push({layer: f.m, label: f.address, kind: "Saved home (Zillow)", c: `var(${FAVST[f.st][1]})`}); });
  D4D.forEach(s => { if (s.m && map.hasLayer(s.m) && onIcon(s.m)) out.push({layer: s.m, label: s.kind === "site" ? s.a : "Marked spot", kind: "Drive for dollars", c: "var(--dd-rev)"}); });
  return out;
}
let PICKDOWN = null;
map.getContainer().addEventListener("mousedown", e => { PICKDOWN = [e.clientX, e.clientY]; }, true);
map.getContainer().addEventListener("click", e => {
  if (e._kcFwd) return;
  const t = e.target; if (!t || !(t.tagName === "CANVAS" || t.closest(".leaflet-marker-pane"))) return;
  if (PICKDOWN && Math.hypot(e.clientX - PICKDOWN[0], e.clientY - PICKDOWN[1]) > 4) return;  // end of a drag, not a pick
  const r = map.getContainer().getBoundingClientRect(), c = pickCandidates(L.point(e.clientX - r.left, e.clientY - r.top));
  if (c.length < 2) return;   // zero or one thing here: the normal click handles it
  e.stopPropagation(); e.preventDefault();
  const pop = L.popup({className: "pickpop", autoPan: false, maxWidth: 320})
    .setLatLng(map.mouseEventToLatLng(e))
    .setContent(`<div class="label" style="margin-bottom:4px">${c.length} here · pick one</div><div class="picklist">${c.slice(0, 40).map((x, k) =>
      `<button type="button" data-pick="${k}"><i style="background:${esc(x.c || "var(--muted)")}"></i><span>${esc(x.label || "Property")}<span class="k">${esc(x.kind)}</span></span></button>`).join("")}</div>`)
    .openOn(map);
  const el = pop.getElement();
  el.querySelector(".picklist").addEventListener("click", ev => { const b = ev.target.closest("[data-pick]"); if (!b) return;
    map.closePopup(pop); c[+b.dataset.pick].layer.fire("click"); });
  const first = el.querySelector("[data-pick]"); if (first) first.focus({preventScroll: true});
}, true);
"""

PANES = line('[["basefill",360],["zoning",370],["lots",410]')
FINDMK = line('    const m = L.marker([ix.y[o.i] / 1e5, ix.x[o.i] / 1e5], {icon: L.divIcon({className: "cmark", html: `<i class="dd ${c}"></i>`')
assert "keyboard: false, title:" in FINDMK
patch = [
    {"before": PANES, "lines": FWD.split("\n")},
    # the selection ring is never clickable: keep its canvas out of the pointer's way
    {"replace": [PANES], "lines": [PANES, 'document.head.insertAdjacentHTML("beforeend", "<style>.leaflet-hl-pane,.leaflet-hl-pane canvas{pointer-events:none!important}</style>");']},
    # find results above saved homes / drive for dollars (deals stay on top at +500)
    {"replace": [FINDMK], "lines": [FINDMK.replace("keyboard: false, title:", "keyboard: false, zIndexOffset: 400, title:")]},
    {"before": "function buildLegend(){", "lines": PICK.split(chr(10)) + [""]},
    # a card that finishes loading after another property was opened must not draw into the new card
    {"replace": [line("  if (!found.length) { el.innerHTML = `<div class=\"note\">No King County Assessor record was found")], "lines": [
        "  if (!el.isConnected) return;  // another property was opened while this one loaded",
        line("  if (!found.length) { el.innerHTML = `<div class=\"note\">No King County Assessor record was found")]},
    {"replace": [line('  const show = i => renderCard(document.getElementById("pcBody"), found[i][0], found[i][1], ctx);')],
     "lines": ['  const show = i => renderCard(el.querySelector("#pcBody"), found[i][0], found[i][1], ctx);']},
    {"replace": [line("  const cp = B.length && sqft ? await matchComps(sub) : {near:[], med:null};")], "lines": [
        "  const cp = B.length && sqft ? await matchComps(sub) : {near:[], med:null};",
        "  if (!el || !el.isConnected) return;"]},
]
json.dump(patch, open("kc/clicks_patch.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("wrote kc/clicks_patch.json", len(patch), "entries")

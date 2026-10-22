"""Second pass on kc_map_template.html: property cards (Zillow/Redfin-style) for every site and Shoreline parcel,
and exact-address search. Run after kc_make_template.py."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
p = os.path.join(HERE, "kc_map_template.html")
s = open(p, encoding="utf-8").read()
js = open(os.path.join(HERE, "kc_propcard.js"), encoding="utf-8").read()


def sub(a, b, count=1, nth=None):
    global s
    n = s.count(a)
    assert n == count, (n, a[:90])
    if nth is None:
        s = s.replace(a, b)
    else:  # replace only the nth occurrence (0-based)
        i = -1
        for _ in range(nth + 1): i = s.index(a, i + 1)
        s = s[:i] + b + s[i + len(a):]


# css
sub("@media (max-width:760px){", """.pc-hero{display:grid;gap:4px;padding:12px;border:1px solid var(--line);border-radius:8px;background:var(--bg)}
.pc-price{font:700 30px/1 var(--f-display);font-variant-numeric:tabular-nums}
.pc-addr{font-weight:600}
.pc-chips{display:flex;flex-wrap:wrap;gap:4px 16px;margin-top:4px}
.pc-chips div{display:flex;gap:5px;align-items:baseline}
.pc-chips b{font:600 18px var(--f-display)} .pc-chips span{font-size:12px;color:var(--muted)}
details.pc{border-top:1px solid var(--line);padding-top:8px}
details.pc>summary{cursor:pointer;font:600 15px/1.2 var(--f-display);letter-spacing:.06em;text-transform:uppercase;color:var(--muted);padding:2px 0 8px}
.pc-sub{font-weight:600;font-size:13px;margin:6px 0 2px}
#propCard{display:grid;gap:12px}
#pcBody{display:grid;gap:12px}
.pc-subj td{background:var(--chip)}
.addrhits{display:grid;gap:4px}
.addrhits button{display:flex;justify-content:space-between;gap:8px;text-align:left;border:1px solid var(--accent);background:var(--bg);color:var(--ink);border-radius:6px;padding:7px 9px;cursor:pointer;font:inherit;font-size:13px}
.addrhits button span{color:var(--muted);font-size:12px}
@media (max-width:760px){""")
# search box: address hits under the search field
sub('<div class="row"><input type="search" id="q" placeholder="Address, builder, contractor, permit #…" aria-label="Search sites"></div>',
    '<div class="row"><input type="search" id="q" placeholder="Exact address (e.g. 15308 5th Ave NE), builder, permit #…" aria-label="Search sites"></div>\n        <div class="addrhits" id="addrHits"></div>')
sub('let qt; document.getElementById("q").addEventListener("input", e => { clearTimeout(qt); qt=setTimeout(()=>{ state.q=e.target.value.trim().toLowerCase(); render(); },150); });',
    """const qnorm = v => v.trim().toUpperCase().replace(/,/g, " ").split(/\\s+/).filter(Boolean).map(w => ABBR[w] || w).join(" ").toLowerCase();
function showHits(v){
  const box = document.getElementById("addrHits"), hits = /^\\s*\\d+\\s+\\S/.test(v) ? addrMatches(v).slice(0, 6) : [];
  box.innerHTML = hits.map((m, i) => `<button type="button" data-hit="${i}">Go to ${esc(m.label)}<span>${esc(m.jur || "")}${m.kind === "proj" ? " · project site" : " · parcel"}</span></button>`).join("");
  box.onclick = e => { const b = e.target.closest("[data-hit]"); if (b) openMatch(hits[+b.dataset.hit]); };
  return hits;
}
let qt; document.getElementById("q").addEventListener("input", e => { clearTimeout(qt); qt=setTimeout(()=>{ state.q=qnorm(e.target.value); showHits(e.target.value); render(); },150); });
document.getElementById("q").addEventListener("keydown", e => { if (e.key !== "Enter") return; const h = showHits(e.target.value); if (h.length) { e.preventDefault(); openMatch(h[0]); } });""")
# search index uses the same street-word normalization
sub('p._s = [p.address, p.kc ? p.pins.join(" ") : p.pin,', 'p._s = [p.address, normAddr(p.address), p.kc ? p.pins.join(" ") : p.pin,')
# parcel click -> property card in the rail
sub("""function parcelPopup(f, latlng){
  const [pin, addr, lot] = f.a, zc = zoneAt(latlng), proj = byPin.get(pin);""", """function parcelPopup(f, latlng){
  const [pin, addr, lot] = f.a, zc = zoneAt(latlng), proj = byPin.get(pin);
  if (proj) { select(proj, false); return; }
  if (pin) { const c = L.latLngBounds(f.ll.flat()).getCenter(); openParcel(pin, c.lat, c.lng, addr); return; }""")
# county project detail: property card under the headline numbers
sub("""    <div class="sec"><h3>Site</h3><dl class="site">""",
    """    <div class="sec"><h3>Property details</h3><div id="propCard"></div></div>
    <div class="sec"><h3>Site</h3><dl class="site">""", count=2, nth=0)
sub("""  document.getElementById("listView").style.display = "none"; d.hidden = false; d.scrollTop = 0;""",
    """  document.getElementById("listView").style.display = "none"; d.hidden = false; d.scrollTop = 0;
  propCard(document.getElementById("propCard"), p.pins, {lat:p.lat, lng:p.lng, addr:p.address, cat:p.cat});""", count=2, nth=0)
# Shoreline project detail (second occurrences shifted after the first edits)
sub("""    <div class="sec"><h3>Site</h3><dl class="site">""",
    """    <div class="sec"><h3>Property details</h3><div id="propCard"></div></div>
    <div class="sec"><h3>Site</h3><dl class="site">""", count=2, nth=1)
sub("""  document.getElementById("listView").style.display = "none"; d.hidden = false; d.scrollTop = 0;
  document.getElementById("back").onclick = closeDetail;
}
function closeDetail(){""", """  document.getElementById("listView").style.display = "none"; d.hidden = false; d.scrollTop = 0;
  document.getElementById("back").onclick = closeDetail;
  propCard(document.getElementById("propCard"), [p.pin, p.unit_lot_pin].filter(Boolean), {lat:p.lat, lng:p.lng, addr:p.address, cat:p.cat, poly:p.poly});
}
function closeDetail(){""")
# street-word normalizer must exist before the search index is built near the top of the script
a = js.index("const ABBR = "); b = js.index("let ADDR = null;")
early, js = js[a:b], js[:a] + js[b:]
sub("// search index", early + "// search index")
sub("function buildLegend(){", js + "\nfunction buildLegend(){")
# rebuild the address index once Shoreline parcels are loaded
sub("""  const el = document.getElementById("loading");""", """  ADDR = null;
  const el = document.getElementById("loading");""")
open(p, "w", encoding="utf-8").write(s)
print("propcard template ok", len(s))

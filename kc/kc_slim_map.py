"""Slim the King County Build Map page (build step 3): move its embedded data into gzip files next to the page.

  python slim_map.py <published index.html> <out dir>

- const P, B and KC (the sites, the Shoreline basemap and the county table) -> d/p.gz.txt, d/b.gz.txt, d/kc.gz.txt.
  The app script becomes <script type="text/plain" id="app">; a small loader fetches the three files, then runs it.
- The eight <script type="application/json" id="ly-*"> layers -> l/<name>.gz.txt, read by loadLayers() through fetchGz().
Files are gzip as base64 text (.gz.txt), the format the page already reads (the artifact host serves only web file types).
Every cut is checked: each piece parses as JSON and round-trips, and the app code outside the cuts is unchanged."""
import base64, gzip, json, os, re, sys

src, out = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()
os.makedirs(os.path.join(out, "d"), exist_ok=True); os.makedirs(os.path.join(out, "l"), exist_ok=True)


def write_gz(rel, text):
    obj = json.loads(text)                                          # must be JSON, and the same JSON after the trip
    raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    b64 = base64.b64encode(gzip.compress(raw, 9, mtime=0)).decode("ascii")
    assert json.loads(gzip.decompress(base64.b64decode(b64)).decode("utf-8")) == obj
    open(os.path.join(out, rel), "w").write(b64)
    return len(text), len(b64)


sizes = {}
# ---- the three data consts at the top of the app script ----
APP_OPEN = '<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>\n<script>\n'
assert s.count(APP_OPEN) == 1
a0 = s.index(APP_OPEN) + len(APP_OPEN)
a1 = s.index("\n</script>", a0)
app = s[a0:a1]
lines = app.split("\n")
for name, key in (("P", "p"), ("B", "b"), ("KC", "kc")):
    hits = [i for i, l in enumerate(lines) if l.startswith(f"const {name} = ")]
    assert len(hits) == 1, name
    i = hits[0]; body = lines[i][len(f"const {name} = "):].rstrip()
    assert body.endswith(";"), name
    sizes[f"d/{key}.gz.txt"] = write_gz(f"d/{key}.gz.txt", body[:-1])
    lines[i] = f"const {name} = window.__MAPDATA.{name};   // d/{key}.gz.txt, loaded before this script runs"
app2 = "\n".join(lines)
assert "</script" not in app2.lower()

# ---- the eight layer scripts ----
LAYERS = re.findall(r'<script type="application/json" id="ly-([a-z]+)">', s)
for n in LAYERS:
    m = re.search(rf'<script type="application/json" id="ly-{n}">(.*?)</script>\n?', s, re.S)
    sizes[f"l/{n}.gz.txt"] = write_gz(f"l/{n}.gz.txt", m.group(1))
    s = s[:m.start()] + s[m.end():]
OLD_READS = [
    ('KB = JSON.parse(document.getElementById("ly-kcbase").textContent);', 'KB = await fetchGz("l/kcbase.gz.txt");'),
    ('buildTrees(JSON.parse(document.getElementById("ly-trees").textContent));', 'buildTrees(await fetchGz("l/trees.gz.txt"));'),
    ('buildHazards(JSON.parse(document.getElementById("ly-slope").textContent));', 'buildHazards(await fetchGz("l/slope.gz.txt"));'),
    ('LY[n] = prep(JSON.parse(document.getElementById("ly-" + n).textContent));', 'LY[n] = prep(await fetchGz(`l/${n}.gz.txt`));'),
]
for a, b in OLD_READS:
    assert app2.count(a) == 1, a
    app2 = app2.replace(a, b)
assert "getElementById(\"ly-" not in app2

LOADER = r'''<script>
// The map's data lives next to the page as gzip files (d/*.gz.txt, l/*.gz.txt): load the sites, the basemap and the county
// table first, then start the app script below. The layers load afterwards, in loadLayers().
(async () => {
  async function gz(u) {
    const r = await fetch(u); if (!r.ok) throw new Error(r.status + " " + u);
    let b = new Uint8Array(await r.arrayBuffer());
    if (b[0] === 0x48 && b[1] === 0x34 && b[2] === 0x73) { const t = atob(new TextDecoder().decode(b).trim()); b = new Uint8Array(t.length); for (let i = 0; i < t.length; i++) b[i] = t.charCodeAt(i); }
    if (b[0] === 0x1f && b[1] === 0x8b) return JSON.parse(await new Response(new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip"))).text());
    return JSON.parse(new TextDecoder().decode(b));
  }
  const [P, B, KC] = await Promise.all(["d/p.gz.txt", "d/b.gz.txt", "d/kc.gz.txt"].map(gz));
  window.__MAPDATA = {P, B, KC};
  const run = document.createElement("script"); run.textContent = document.getElementById("app").textContent; document.body.appendChild(run);
})().catch(e => { console.error("map data", e); const el = document.getElementById("loading"); if (el) el.textContent = "Could not load the map data (" + e.message + "). Reload the page to try again."; });
</script>
<script type="text/plain" id="app">
'''
s2 = s[:a0 - len("<script>\n")] + LOADER + app2 + s[a1:]
open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(s2)
total = sum(v[1] for v in sizes.values())
for k, (a, b) in sizes.items(): print(f"{k:22} {a:>11,} chars -> {b:>10,}")
print(f"index.html {len(s):,} -> {len(s2):,} chars; data files {total:,} chars in all")

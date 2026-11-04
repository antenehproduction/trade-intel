"""Startup that cannot hang quietly. The map used to sit on "Loading county sites and lot layers…" with no way to tell whether a file was slow,
a file had failed, or the page's own script had stopped. Now:
- every file fetch gives up after 45 s and is tried up to three times (no AbortController: Promise.race, as the project rules require);
- the status pill names what it is loading, one step at a time, and says "Could not load: …" with a Reload button when a step fails;
- if the page's script throws while the pill is showing, the pill says so with the error and its line number;
- the three big lot-line layers (parcels, buildings, county lots: 3.5 MB) load when the map is zoomed in to street level, not at startup.
?tmo=<ms> in the address shortens the 45 s wait for testing.   Applied after kc_map_nav.py.   python kc_map_robust.py <site/index.html>"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()


def sub(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:90])
    s = s.replace(a, b)


# ---------- the first script: timeouts, retries, and the page's own errors shown in the pill ----------
sub('''(async () => {
  async function gz(u) {
    const r = await fetch(u); if (!r.ok) throw new Error(r.status + " " + u);
    let b = new Uint8Array(await r.arrayBuffer());''', '''(async () => {
  const TMO = +(new URLSearchParams(location.search).get("tmo")) || 45000; window.__TMO = TMO;   // how long a file may take before it is given up on and tried again
  const stuck = m => { const el = document.getElementById("loading"); if (el && !el.hidden) { window.__stuck = true; el.textContent = "Something stopped the map: " + m + " Tell Claude this message."; } };
  addEventListener("error", e => stuck((e.message || "script error") + (e.lineno ? ` (script line ${e.lineno})` : "") + "."));
  addEventListener("unhandledrejection", e => stuck(String((e.reason && e.reason.message) || e.reason) + "."));
  const tmo = (u) => new Promise((_, no) => setTimeout(() => no(new Error(`${u} did not answer in ${Math.round(TMO / 1000)} s`)), TMO));
  async function gz(u) {
    let r = null, last = null;
    for (let k = 0; k < 3 && !r; k++) {
      try { r = await Promise.race([fetch(u), tmo(u)]); if (!r.ok) { last = new Error(r.status + " " + u); r = null; if (/^404/.test(last.message)) break; } }
      catch(e) { last = e; r = null; }
      if (!r) await new Promise(res => setTimeout(res, 800 * (k + 1)));
    }
    if (!r) throw last;
    let b = new Uint8Array(await Promise.race([r.arrayBuffer(), tmo(u)]));''')
sub('''<div class="loading" id="loading">Loading county sites and lot layers…</div>''', '''<div class="loading" id="loading">Loading the map…</div>''')

# ---------- the app's own fetch helpers: the same timeout and retry ----------
sub('''const getJSON = async u => { if (dcache.has(u)) return dcache.get(u); const pr = fetch(u).then(''',
    '''async function fetchRace(u){   // a file that does not answer in time is tried again, up to three times; a 404 is not retried
  const ms = window.__TMO || 45000; let last = null;
  for (let k = 0; k < 3; k++) {
    try { const r = await Promise.race([fetch(u), new Promise((_, no) => setTimeout(() => no(new Error(`${u} did not answer in ${Math.round(ms / 1000)} s`)), ms))]);
      if (r.ok) return r; last = new Error(r.status + " " + u); if (r.status === 404) break; }
    catch(e) { last = e; }
    await new Promise(res => setTimeout(res, 800 * (k + 1)));
  }
  throw last;
}
const getJSON = async u => { if (dcache.has(u)) return dcache.get(u); const pr = fetchRace(u).then(''')
sub('''async function fetchGz(u){
  const r = await fetch(u); if (!r.ok) throw new Error(r.status + " " + u);
  // files are gzip, published as base64 text (.gz.txt) because the artifact host serves only web file types
  let b = new Uint8Array(await r.arrayBuffer());''', '''async function fetchGz(u){
  const r = await fetchRace(u);
  // files are gzip, published as base64 text (.gz.txt) because the artifact host serves only web file types
  let b = new Uint8Array(await Promise.race([r.arrayBuffer(), new Promise((_, no) => setTimeout(() => no(new Error(`${u} did not finish in ${Math.round((window.__TMO || 45000) / 1000)} s`)), window.__TMO || 45000))]));''')

# ---------- loadLayers: one step at a time with its name in the pill; the lot lines wait for a street-level zoom ----------
NEW = r'''const LNAME = {zoning: "zoning", easements: "easements", parcels: "lot lines", buildings: "building outlines", kclots: "county lot lines"};
function say(t){ const el = document.getElementById("loading"); if (el && !el.hidden && !window.__stuck) el.textContent = t; }
function finishLoad(failed){
  const el = document.getElementById("loading"); if (window.__stuck) return;
  if (failed.length) { el.hidden = false; el.innerHTML = `Could not load: ${esc(failed.join(", "))}. <button type="button" class="linkbtn" id="loadRetry">Reload</button>`; document.getElementById("loadRetry").onclick = () => location.reload(); }
  else el.hidden = true;
}
async function loadLayers(){
  const failed = [];
  say("Loading the county base map…");
  try { KB = await fetchGz("l/kcbase.gz.txt");
        KB.cities.forEach(c => { const l = L.polygon(c.r.map(decode)); if (c.n && c.r.length) c.ctr = l.getBounds().getCenter(); }); drawCounty(); } catch(e){ console.error("layer load", e); failed.push("county base map"); }
  say("Loading trees…");
  try { buildTrees(await fetchGz("l/trees.gz.txt")); } catch(e){ console.error("layer load", e); failed.push("trees"); }
  say("Loading slope hazards…");
  try { buildHazards(await fetchGz("l/slope.gz.txt")); } catch(e){ console.error("layer load", e); failed.push("slope hazards"); }
  for (const n of ["zoning", "easements"]) {
    say(`Loading ${LNAME[n]}…`);
    await new Promise(res => setTimeout(res, 30));  // let the map paint between layers
    try { LY[n] = prep(await fetchGz(`l/${n}.gz.txt`));
      if (n === "zoning") drawZoning(); else refreshLazy(); }
    catch(e){ console.error("layer load", e); failed.push(LNAME[n]); }
  }
  ADDR = null;
  finishLoad(failed);
  if (map.getZoom() >= 14) ensureLots();
}
// lot lines, building outlines and the county's lot lines (3.5 MB) are drawn only from zoom 15-16, so they are fetched when the map first
// comes close to that, once; a failed one is tried again the next time the map is zoomed in
let LOTS = null;
function ensureLots(){
  if (LOTS) return LOTS;
  LOTS = (async () => {
    const failed = [], el = document.getElementById("loading");
    for (const n of ["parcels", "buildings", "kclots"]) {
      if (el && !window.__stuck) { el.hidden = false; el.textContent = `Loading ${LNAME[n]}…`; }
      try { LY[n] = prep(await fetchGz(`l/${n}.gz.txt`)); refreshLazy(); } catch(e) { console.error("layer load", e); failed.push(LNAME[n]); }
      await new Promise(res => setTimeout(res, 30));
    }
    ADDR = null; drawCountyLots();
    finishLoad(failed); if (failed.length) LOTS = null;
  })();
  return LOTS;
}
map.on("zoomend", () => { if (map.getZoom() >= 14) ensureLots(); });
'''
sub("""  navPush(pin, lat, lng);
  propCard(""", """  navPush(pin, lat, lng); ensureLots();   // an open property needs the lot lines around it
  propCard(""")
a = s.index("async function loadLayers(){")
b = s.index("// lidar trees on project lots (King County 2021) and city steep-slope hazard areas")
assert s.count("async function loadLayers(){") == 1 and s.count("// lidar trees on project lots (King County 2021)") == 1 and a < b
s = s[:a] + NEW + s[b:]
open(p, "w", encoding="utf-8").write(s)
print("patched", p)

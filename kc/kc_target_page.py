"""Target list, step 3: from <target dir>/targets.json builds
  <target dir>/target-list.html   stand-alone list page (publish with the `downloads` capability for its CSV button)
  <target dir>/nr-target-list.csv every scored lot, for Google Sheets
  data/kc/county_out/t/targets.gz.txt   the map's "Target list" layer (publish as t/ next to the map page)
Run with cwd = kit dir:  python kc/kc_target_page.py [target dir] [style source page]"""
import base64, csv, gzip, json, os, re, sys

D = sys.argv[1] if len(sys.argv) > 1 else "data/kc/target/"
STYLE = sys.argv[2] if len(sys.argv) > 2 else "data/logs/23rd_ave_11701/23rd-ave-feasibility.html"
J = json.load(open(D + "targets.json"))
style = re.search(r"<style>(.*?)</style>", open(STYLE, encoding="utf-8").read(), re.S).group(1)
style = style.replace("/* Layout: same single-column land-use memo as the 15308 5th Ave NE and 18820 Midvale studies",
                      "/* Layout: working list in the same family as the feasibility studies")
KEYS = ["pin", "addr", "zip", "zone", "lot", "sf", "beds", "baths", "yb", "cond", "oil", "corner", "alley", "pos", "open_ft", "cov", "last_sale", "last_xfer",
        "price", "arv", "work", "mao", "mao_pct", "plan", "plan_label", "tier", "flags", "bus", "lat", "lng"]
rows = [[r[k] if not (isinstance(r[k], float) and r[k] != r[k]) else None for k in KEYS] for r in J["rows"]]
data = json.dumps({"k": KEYS, "r": rows}, separators=(",", ":"))
fun = "".join(f'<div><dt>{k}</dt><dd>{v:,}</dd></div>' for k, v in J["funnel"].items())
tiers = {}
for r in J["rows"]: tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1

html = f'''<meta charset="utf-8">
<title>NR Target List</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@500;700;800&family=IBM+Plex+Sans:ital,wght@0,400;0,500;0,600;1,400&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>{style}
.wrap{{max-width:1240px}}
.bar{{display:grid;gap:10px;background:var(--paper);border:1px solid var(--rule);padding:14px 16px}}
.bar .row{{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}}
.bar .lab{{font:500 11.5px/1.3 var(--f-mono);letter-spacing:.06em;text-transform:uppercase;color:var(--muted);min-width:64px}}
.chip{{font:500 13px/1 var(--f-body);border:1px solid var(--rule);background:var(--bg);color:var(--ink);border-radius:999px;padding:6px 11px;cursor:pointer;display:inline-flex;gap:6px;align-items:center}}
.chip[aria-pressed="false"]{{color:var(--muted);background:transparent;opacity:.8}}
.chip .n{{color:var(--muted);font-family:var(--f-mono);font-size:12px}}
.chip:focus-visible,.bar select:focus-visible,.bar input:focus-visible,th button:focus-visible,.dl:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
.bar select,.bar input{{font:400 14px var(--f-body);color:var(--ink);background:var(--bg);border:1px solid var(--rule);border-radius:4px;padding:6px 8px}}
.bar input{{min-width:0;flex:1 1 200px}}
.dl{{font:600 13px var(--f-body);color:#fff;background:var(--accent);border:0;border-radius:4px;padding:7px 12px;cursor:pointer}}
.count{{font:500 13px var(--f-mono);color:var(--muted)}}
#tbl table{{min-width:1100px;font-size:13.5px}}
#tbl td,#tbl th{{padding:7px 9px}}
th button{{all:unset;cursor:pointer;display:inline-flex;gap:4px;align-items:center}}
th button[data-dir="asc"]::after{{content:"▲";font-size:9px}} th button[data-dir="desc"]::after{{content:"▼";font-size:9px}}
.t-mkt{{background:var(--good-bg);color:var(--good)}} .t-15{{background:var(--accent-soft);color:var(--accent)}} .t-25{{background:var(--warn-bg);color:var(--warn)}} .t-fail{{background:var(--bad-bg);color:var(--bad)}}
.links a{{color:var(--blue);margin-right:8px;white-space:nowrap}}
.addr b{{font-weight:600}}
.more{{display:flex;justify-content:center}}
</style>
<main class="wrap">
<header>
  <div class="eyebrow">Off-market target list · 13 north Seattle &amp; Shoreline ZIPs · King County records, October 2026</div>
  <h1>NR lots 7,000+ sf, long-term owners, corner or alley, tested with the 70% rule</h1>
  <div class="meta"><span>{len(J["rows"]):,} lots scored</span><span>{tiers.get("Qualifies at market", 0)} qualify at today's likely price</span><span>{tiers.get("Qualifies at ≤15% off", 0)} at up to 15% off</span><span>{tiers.get("Stretch (15–25% off)", 0)} stretch (15–25% off)</span></div>
</header>

<section class="verdict">
  <h2>How to read it</h2>
  <p><b>Max offer</b> is Thach Nguyen's 70% rule: 70% of the finished value minus the cost of the work, for the best of three plans on each lot (renovate and rent; renovate and add a backyard cottage; or split and sell the vacant part). <b>Likely price</b> is the 2026 assessed value times what homes in that ZIP actually sell for (1.05–1.12× assessed). A lot <b>qualifies</b> when the max offer reaches the likely price; up to 15% below it is realistic off-market with an owner who has held 20+ years and may want terms.</p>
</section>

<section>
  <div class="bar" role="group" aria-label="Filters">
    <div class="row"><span class="lab">Tier</span><span id="f-tier"></span></div>
    <div class="row"><span class="lab">Plan</span><span id="f-plan"></span></div>
    <div class="row"><span class="lab">Access</span><span id="f-acc"></span></div>
    <div class="row"><span class="lab">Where</span>
      <label class="sub" for="f-zip">ZIP</label><select id="f-zip"><option value="">All 13 ZIPs</option></select>
      <label class="sub" for="f-q">Search</label><input id="f-q" type="search" placeholder="Street, PIN or note">
      <label class="sub" style="display:flex;gap:6px;align-items:center"><input id="f-topo" type="checkbox"> Hide lots with a slope or noise flag</label></div>
    <div class="row"><span class="count" id="count" aria-live="polite"></span><button type="button" class="dl" id="csv" hidden>Download CSV of these</button></div>
  </div>
  <div class="tbl" id="tbl"><table>
    <thead><tr>
      <th scope="col"><button data-k="addr">Address</button></th>
      <th scope="col" class="num"><button data-k="lot">Lot sf</button></th>
      <th scope="col"><button data-k="yb">House</button></th>
      <th scope="col"><button data-k="corner">Access</button></th>
      <th scope="col" class="num"><button data-k="last_sale">Last market sale</button></th>
      <th scope="col" class="num"><button data-k="price">Likely price</button></th>
      <th scope="col"><button data-k="plan">Best plan</button></th>
      <th scope="col" class="num"><button data-k="arv">Finished value</button></th>
      <th scope="col" class="num"><button data-k="work">Work</button></th>
      <th scope="col" class="num"><button data-k="mao">Max offer (70%)</button></th>
      <th scope="col" class="num"><button data-k="mao_pct" data-dir="desc">vs price</button></th>
      <th scope="col">Look</th>
    </tr></thead><tbody id="rows"></tbody></table></div>
  <div class="more"><button type="button" class="chip" id="more" hidden>Show more</button></div>
</section>

<section>
  <h2>How the list was built</h2>
  <dl class="facts">{fun}</dl>
  <ul>
    <li><b>Long-term owner:</b> no arm's-length sale since October 2006 (or none on record). Family and estate transfers do not count as sales, so heirs show up as long-term owners; the "last transfer" date in the CSV shows those.</li>
    <li><b>Corner or alley:</b> from the gaps between lot lines (a gap of 28 ft or less is an alley). Spot-checked on sample lots.</li>
    <li><b>Finished value:</b> the 40th percentile $/sf of up to 8 nearby renovated older houses of similar size sold since July 2024 ({J["comps"]:,} sales in the pool), adjusted for lot size. Lots without 4 such sales within 1.5 mi were left out ({J["thin"]}).</li>
    <li><b>Work:</b> rehab at $15–$120/sf by condition (+10% before 1940), $22k for oil-heat conversion, a 900 sf cottage at $260/sf + $60k, a short plat at $60k.</li>
    <li><b>Left out:</b> {J["multi"]:,} lots that already have 2+ buildings or units, houses built since 2016, likely prices over $1.5M (his no-luxury rule), lots over 1 acre.</li>
    <li>Screening estimates from public records, not appraisals. Before an offer: drive by, check permits and trees, pull comps, run a full study. No owner names are included.</li>
  </ul>
</section>
</main>
<script>
const D = {data};
(function(){{
  const K = D.k, IX = Object.fromEntries(K.map((k, i) => [k, i])), R = D.r.map(r => Object.fromEntries(K.map((k, i) => [k, r[i]])));
  const $ = id => document.getElementById(id), esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({{"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}})[c]);
  const usd = v => v == null ? "" : "$" + (v >= 1e6 ? (v / 1e6).toFixed(2) + "M" : Math.round(v / 1e3) + "k");
  const TIERS = [["Qualifies at market", "t-mkt"], ["Qualifies at ≤15% off", "t-15"], ["Stretch (15–25% off)", "t-25"], ["Fails", "t-fail"]];
  const PLANS = [["S", "Split & sell lot"], ["K", "Renovate + cottage"], ["R", "Renovate & rent"]];
  const ACC = [["corner", "Corner"], ["alley", "Alley"]];
  const st = {{tier: new Set(TIERS.slice(0, 3).map(t => t[0])), plan: new Set(PLANS.map(p => p[0])), acc: new Set(["corner", "alley"]), zip: "", q: "", topo: false, sort: "mao_pct", dir: -1, shown: 150}};
  const cnt = (k, v) => R.filter(r => r[k] === v).length;
  const chips = (el, items, set, key) => {{ el.innerHTML = items.map(([v, l]) => `<button type="button" class="chip" data-v="${{esc(v)}}" aria-pressed="${{set.has(v)}}">${{esc(l)}} <span class="n">${{key === "acc" ? R.filter(r => r[v]).length : cnt(key, v)}}</span></button>`).join(" ");
    el.onclick = e => {{ const b = e.target.closest("[data-v]"); if (!b) return; set.has(b.dataset.v) ? set.delete(b.dataset.v) : set.add(b.dataset.v); st.shown = 150; render(); }}; }};
  [...new Set(R.map(r => r.zip))].sort().forEach(z => $("f-zip").insertAdjacentHTML("beforeend", `<option value="${{z}}">${{z}} (${{cnt("zip", z)}})</option>`));
  $("f-zip").onchange = e => {{ st.zip = e.target.value; st.shown = 150; render(); }};
  $("f-q").oninput = e => {{ st.q = e.target.value.trim().toLowerCase(); st.shown = 150; render(); }};
  $("f-topo").onchange = e => {{ st.topo = e.target.checked; render(); }};
  document.querySelector("thead").onclick = e => {{ const b = e.target.closest("button[data-k]"); if (!b) return;
    st.dir = st.sort === b.dataset.k ? -st.dir : (["addr", "plan", "last_sale"].includes(b.dataset.k) ? 1 : -1); st.sort = b.dataset.k;
    document.querySelectorAll("th button").forEach(x => x.removeAttribute("data-dir")); b.dataset.dir = st.dir > 0 ? "asc" : "desc"; render(); }};
  $("more").onclick = () => {{ st.shown += 300; render(); }};
  const filtered = () => R.filter(r => st.tier.has(r.tier) && st.plan.has(r.plan) && ((st.acc.has("corner") && r.corner) || (st.acc.has("alley") && r.alley))
    && (!st.zip || r.zip === st.zip) && (!st.topo || !r.flags) && (!st.q || `${{r.addr}} ${{r.pin}} ${{r.zip}} ${{r.plan_label}} ${{r.flags}}`.toLowerCase().includes(st.q)))
    .sort((a, b) => {{ const x = a[st.sort] ?? "", y = b[st.sort] ?? ""; return (x > y ? 1 : x < y ? -1 : 0) * st.dir; }});
  const tcls = t => (TIERS.find(x => x[0] === t) || [, ""])[1];
  function render(){{
    chips($("f-tier"), TIERS.map(t => [t[0], t[0]]), st.tier, "tier"); chips($("f-plan"), PLANS, st.plan, "plan"); chips($("f-acc"), ACC, st.acc, "acc");
    const F = filtered(); $("count").textContent = `${{F.length.toLocaleString("en-US")}} lots match`;
    $("rows").innerHTML = F.slice(0, st.shown).map(r => `<tr>
      <th scope="row" class="addr"><b>${{esc(r.addr || "No address · " + r.pin)}}</b><br><span class="sub">${{esc(r.zip)}} · ${{esc(r.zone)}} · PIN ${{esc(r.pin)}}</span></th>
      <td class="num">${{(r.lot || 0).toLocaleString("en-US")}}</td>
      <td>${{(r.sf || 0).toLocaleString("en-US")}} sf · ${{r.beds}} bd / ${{r.baths}} ba<br><span class="sub">${{r.yb}} · ${{esc(r.cond)}}${{r.oil ? " · oil heat" : ""}}${{r.flags ? " · " + esc(r.flags) : ""}}</span></td>
      <td>${{[r.corner ? "Corner" : "", r.alley ? "Alley" : ""].filter(Boolean).join(" + ")}}<br><span class="sub">${{({{S: "house to one side", B: "house at back", F: "house at front", C: "house mid-lot"}})[r.pos] || ""}}${{r.open_ft > 0 ? " · " + r.open_ft + " ft open" : ""}}</span></td>
      <td class="num">${{r.last_sale || "none on record"}}</td>
      <td class="num">${{usd(r.price)}}</td>
      <td>${{esc(r.plan_label)}}</td>
      <td class="num">${{usd(r.arv)}}</td><td class="num">${{usd(r.work)}}</td><td class="num"><b>${{usd(r.mao)}}</b></td>
      <td class="num"><span class="pill ${{tcls(r.tier)}}" title="${{esc(r.tier)}}">${{Math.round(r.mao_pct)}}%</span></td>
      <td class="links"><a href="https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr=${{r.pin}}" target="_blank" rel="noopener">County</a><a href="https://www.google.com/maps/search/?api=1&query=${{r.lat}},${{r.lng}}" target="_blank" rel="noopener">Map</a><a href="https://www.zillow.com/homes/${{encodeURIComponent((r.addr || "") + " Seattle WA " + r.zip)}}_rb/" target="_blank" rel="noopener">Zillow</a></td></tr>`).join("")
      || `<tr><td colspan="12" class="sub" style="padding:18px">No lots match. Turn a tier, plan or access chip back on, or clear the search.</td></tr>`;
    $("more").hidden = F.length <= st.shown; $("more").textContent = `Show ${{Math.min(300, F.length - st.shown)}} more of ${{F.length - st.shown}}`;
  }}
  render();
  // CSV of the filtered rows (artifact downloads capability)
  let DL = null;
  if (window.claude && window.claude.use) window.claude.use("downloads").then(d => {{ DL = d; $("csv").hidden = !d; }}).catch(() => {{}});
  $("csv").onclick = async () => {{
    if (!DL) return;
    const cols = ["pin", "addr", "zip", "zone", "lot", "sf", "beds", "baths", "yb", "cond", "oil", "corner", "alley", "pos", "open_ft", "cov", "last_sale", "last_xfer", "price", "arv", "work", "mao", "mao_pct", "plan_label", "tier", "flags", "lat", "lng"];
    const q = v => /[",\\n]/.test(String(v ?? "")) ? `"${{String(v).replace(/"/g, '""')}}"` : (v ?? "");
    const csv = [cols.join(","), ...filtered().map(r => cols.map(c => q(r[c])).join(","))].join("\\n");
    try {{ await DL.save({{filename: "nr-target-list.csv", data: csv}}); }} catch (e) {{}}
  }};
}})();
</script>'''
open(D + "target-list.html", "w", encoding="utf-8").write(html)
# CSV for Google Sheets: qualifying + stretch first, all scored lots included
cols = ["tier", "mao_pct", "pin", "addr", "zip", "zone", "lot", "sf", "beds", "baths", "yb", "cond", "oil", "corner", "alley", "pos", "open_ft", "cov", "last_sale",
        "last_xfer", "price", "arv", "work", "mao", "plan_label", "flags", "lat", "lng"]
with open(D + "nr-target-list.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(cols)
    for r in J["rows"]: w.writerow([r[c] for c in cols])
# map layer data: compact columns, gzip as base64 text (the artifact host serves only web file types)
TIER = {"Qualifies at market": 0, "Qualifies at ≤15% off": 1, "Stretch (15–25% off)": 2, "Fails": 3}
MC = ["pin", "addr", "zip", "lat", "lng", "tier", "plan", "mao_pct", "price", "arv", "work", "mao", "lot", "sf", "yb", "cond", "corner", "alley", "last_sale", "plan_label", "flags"]
mrows = [[TIER[r["tier"]] if c == "tier" else (int(r[c]) if c in ("price", "arv", "work", "mao", "lot", "sf", "yb") else r[c]) for c in MC] for r in J["rows"]]
os.makedirs("data/kc/county_out/t", exist_ok=True)
raw = json.dumps({"cols": MC, "rows": mrows, "meta": {"funnel": J["funnel"], "built": "2026-10-22"}}, separators=(",", ":"), ensure_ascii=False).encode()
open("data/kc/county_out/t/targets.gz.txt", "w").write(base64.b64encode(gzip.compress(raw, 9)).decode())
print("ok", len(html), "rows", len(rows), "| map data", os.path.getsize("data/kc/county_out/t/targets.gz.txt") // 1024, "KB")

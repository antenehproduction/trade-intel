"""Build step 9: what the weekly refresh (kc_refresh.py) shows on the map. The header says how current the county data is; a saved
deal with a recorded sale after its lead came up is flagged on its card, in the Today card and on the deal board, with "Mark lost:
sold" and "Keep it active"; lots new to the target list (or moved up a tier) in the last 8 weeks carry a mark and their own filter.
Reads r/refresh.json and r/sold.gz.txt next to the page; without them the page works as before. Applied after kc_map_board.py.
  python kc_map_refresh.py <site/index.html>"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()


def sub(a, b):
    global s
    assert s.count(a) == 1, a[:90]
    s = s.replace(a, b)


sub('''.favbox[hidden]{display:none}''', '''.favbox[hidden]{display:none}
.asof{font-size:11.5px;line-height:1.35;color:var(--muted);margin:6px 0 0}
.tnew{font:600 10.5px/1 var(--f-body);padding:2px 6px;border-radius:999px;border:1px solid var(--accent);color:var(--ink);white-space:nowrap;vertical-align:1px}
.soldbox{border-left:3px solid var(--g-c);background:var(--chip);border-radius:0 6px 6px 0;padding:7px 9px;margin:0 0 10px}''')

# header: how current the data is
sub('''<span class="note" id="boardHint"></span></div>
    </header>''', '''<span class="note" id="boardHint"></span></div>
      <p class="asof" id="dataAsOf">County records: October 2026.</p>
    </header>''')

# the property card's source note
sub('''values: King County Assessor extracts (October 2026).''', '''values: King County Assessor extracts (${esc(REF.county)}).''')

# the Today card: deals with a recorded sale come first
sub('''          <div class="findlist mylist tday" id="todayList" role="list"></div>''',
    '''          <p class="note" id="todaySoldNote" hidden>A sale was recorded after these leads came up. Check them first.</p>
          <div class="findlist mylist tday" id="todaySold" role="list"></div>
          <div class="findlist mylist tday" id="todayList" role="list"></div>''')
sub('''  document.getElementById("todayNoneList").innerHTML = CRM.none ? none.slice(0, 60).map(x => row(x, "set one")).join("") : "";
}''', '''  document.getElementById("todayNoneList").innerHTML = CRM.none ? none.slice(0, 60).map(x => row(x, "set one")).join("") : "";
  const sold = []; MY.m.forEach((e, pin) => { const x = soldAfter(pin, e); if (x) sold.push([pin, e, crmOf(e), x]); });
  document.getElementById("todaySoldNote").hidden = !sold.length;
  document.getElementById("todaySold").innerHTML = sold.map(([pin, e, c, x]) => row([pin, e, c], `sold ${sdateY(x.date)}`, true)).join("");
}''')

# the deal's pipeline section on its card
sub('''  h += `<p class="note">${esc(STNAME[st] || st)}${k.sd ?''', '''  const sold = soldAfter(pin, e);
  if (sold) h += `<div class="soldbox"><p class="warn" style="font-size:12.5px;margin:0 0 6px">${esc(soldTxt(sold))}, after this lead came up (${esc(sdateY(sold.since))}). Check who owns it before the next touch.</p>
    <div class="crow" style="margin:0"><button type="button" class="dbtn" data-ck="soldlost">Mark lost: sold</button><button type="button" class="linkbtn" data-ck="soldkeep">Keep it active</button></div></div>`;
  h += `<p class="note">${esc(STNAME[st] || st)}${k.sd ?''')
sub('''<summary>Pipeline · ${esc(STNAME[st] || st)}${fuTxt ? " · " + fuTxt : ""}</summary>''',
    '''<summary>Pipeline · ${esc(STNAME[st] || st)}${sold ? " · sale recorded" : fuTxt ? " · " + fuTxt : ""}</summary>''')
sub('''  if (act === "rej") return myReject(pin, "");
  if (act === "call") {''', '''  if (act === "rej") return myReject(pin, "");
  if (act === "soldlost" || act === "soldkeep") { const x = soldAfter(pin, MY.m.get(pin)); if (!x) return;
    return crmSet(pin, k => { if (act === "soldkeep") k.sk = x.date; else { toStage(k, "lost"); if (!k.lr) k.lr = "Sold: " + soldTxt(x); } }); }
  if (act === "call") {''')

# the deal board: a line above the due table, and the stage cell
sub('''"Nothing due in the next 7 days." : "No active deals."}</p>`;
''', '''"Nothing due in the next 7 days." : "No active deals."}</p>`;
  const sold = D.deals.map(d => [d, soldAfter(d.pin, d.e)]).filter(x => x[1]);
  if (sold.length) $("bDue").insertAdjacentHTML("afterbegin", `<p class="note" style="margin:0 0 8px"><b class="od">${plural(sold.length, "deal")}</b> had a sale recorded after the lead came up: ${
    sold.map(([d, x]) => `<button type="button" class="linkbtn" data-bpin="${esc(d.pin)}">${esc(d.e.a || "Parcel " + d.pin)}</button> (${esc(sdateY(x.date))})`).join(", ")}.</p>`);
''')
sub('''<td>${esc(BNAME[d.st])}${d.k.sd && d.st !== "rej"''', '''<td>${esc(BNAME[d.st])}${(x => x ? `<br><span class="od">sold ${esc(sdateY(x.date))}</span>` : "")(soldAfter(d.pin, d.e))}${d.k.sd && d.st !== "rej"''')

# the target list: a mark on new and moved-up lots, and a filter for them
sub('''const tgOn = r => TG.tiers.has(r.tier) && TG.plans.has(r.plan) && !isRej(r.pin);''',
    '''const tgOn = r => TG.tiers.has(r.tier) && TG.plans.has(r.plan) && !isRej(r.pin) && (!TG.onlyNew || tgFresh(r.pin));''')
sub('''<span class="n">${cnt("tier", i)}</span></button>`).join("");''', '''<span class="n">${cnt("tier", i)}</span></button>`).join("") + tgNewChip();''')
sub('''<span class="addr">${esc(r.addr || "Parcel " + r.pin)}</span> <span class="sub">${esc(r.zip)}</span><br>
      <span class="sub">${esc(r.plan_label)}</span>''', '''<span class="addr">${esc(r.addr || "Parcel " + r.pin)}</span> <span class="sub">${esc(r.zip)}</span>${tgBadge(r.pin)}<br>
      <span class="sub">${esc(r.plan_label)}</span>''')
sub('''<div class="fitbox"><span class="label">Target list · 70% rule</span>''', '''<div class="fitbox"><span class="label">Target list · 70% rule</span>${tgBadge(pin)}''')
sub('''document.getElementById("tgTiers").addEventListener("click", e => { const b = e.target.closest("[data-tgt]"); if (!b) return;''',
    '''document.getElementById("tgTiers").addEventListener("click", e => {
  if (e.target.closest("[data-tgnew]")) { TG.onlyNew = !TG.onlyNew; TG.shown = 150; drawTargets(); return; }
  const b = e.target.closest("[data-tgt]"); if (!b) return;''')

BLOCK = r'''
// ---------- the weekly refresh (build step 9): kc/kc_refresh.py rewrites r/refresh.json (how current the data is, lots new to the
// target list or moved up a tier in the last 8 weeks) and r/sold.gz.txt (the latest recorded sale or transfer per parcel, last 18
// months: date, price, deed type; no names). A saved deal with a sale recorded after its lead came up is flagged, unless it is
// under contract or later (a sale is expected then), already lost, or kept active after that sale. ----------
const REF = {county: "October 2026", data: null, sold: null, tnew: {}, tup: {}};
const isoOf = n => new Date(n * 864e5).toISOString().slice(0, 10);
const sdateY = s => new Date(dnum(s) * 864e5).toLocaleDateString("en-US", {month: "short", day: "numeric", timeZone: "UTC", ...(s.slice(0, 4) === todayStr().slice(0, 4) ? {} : {year: "numeric"})});
const SOLDSKIP = new Set(["contract", "close", "owned", "lost"]);
function soldAfter(pin, e){
  if (!REF.sold || !e || e.s !== "d") return null;
  const k = crmOf(e); if (SOLDSKIP.has(k.st || "lead")) return null;
  const x = REF.sold.get(pin); if (!x) return null;
  const since = k.sdt || (e.t ? ymd(new Date(e.t)) : ""); if (!since || x[0] <= since || (k.sk && k.sk >= x[0])) return null;
  return {date: x[0], price: x[1], deed: x[2], since};
}
const soldTxt = x => `${x.deed || "A deed"} recorded ${sdateY(x.date)}${x.price ? ` for ${money(x.price)}` : " with no price (a transfer, not a market sale)"}`;
const tgFresh = pin => !!(REF.tnew[pin] || REF.tup[pin]);
const tgBadge = pin => REF.tnew[pin] ? ` <span class="tnew" title="New on the list on ${esc(sdateY(REF.tnew[pin]))}">New</span>`
  : REF.tup[pin] ? ` <span class="tnew" title="Moved up from ${esc(TGT[REF.tup[pin][0]][0])} on ${esc(sdateY(REF.tup[pin][1]))}">Moved up</span>` : "";
function tgNewChip(){
  const n = TG.rows.filter(r => tgFresh(r.pin) && TG.tiers.has(r.tier) && TG.plans.has(r.plan) && !isRej(r.pin)).length;
  return n || TG.onlyNew ? `<button type="button" class="chip" data-tgnew aria-pressed="${!!TG.onlyNew}">New or moved up, last 8 weeks <span class="n">${n}</span></button>` : "";
}
fetch("r/refresh.json").then(r => r.ok ? r.json() : null).then(j => {
  if (!j || !j.county) return;
  REF.data = j; REF.county = new Date(dnum(j.county) * 864e5).toLocaleDateString("en-US", {month: "long", day: "numeric", year: "numeric", timeZone: "UTC"});
  REF.tnew = j.tnew || {}; REF.tup = j.tup || {};
  document.getElementById("dataAsOf").textContent = `County records as of ${REF.county}` + (j.rates && j.rates.r30 ? ` · 30-year rate ${j.rates.r30}% (${sdateY(j.rates.date)})` : "") + ` · data refreshed ${sdateY(j.built)}.`;
  if (TG.rows) drawTargets();
}).catch(() => {});
fetchGz("r/sold.gz.txt").then(j => {
  const m = new Map(); for (let i = 0; i < j.d.length; i++) m.set(j.p.substr(i * 10, 10), [isoOf(j.d[i]), j.v[i], j.w[j.k[i]]]);
  REF.sold = m; refreshCrm(); renderToday(); renderBoard();
}).catch(() => {});
'''
sub('''
// map markers for saved deals''', BLOCK + '''
// map markers for saved deals''')
open(p, "w", encoding="utf-8").write(s)
print("patched", p)

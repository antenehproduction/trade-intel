"""Build step 7: the CRM on the map. Every saved deal gets a pipeline on its parcel card (lead, screen, outreach, offer,
contract and due diligence, closing, owned; side stages watch, lost and not interested) with a checklist at each step, a touch
log, the offers sent and the next follow-up date, all kept on the deal's entry in your private store (k). A "Today" card lists
the follow-ups due today and overdue and keeps the weekly scorecard. The mail batch waits for the attorney check.
    python kc_map_crm.py <site/index.html>"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()


def sub(a, b):
    global s
    assert s.count(a) == 1, a[:90]
    s = s.replace(a, b)


CSS = r'''.favbox[hidden]{display:none}
.detail > *,#propCard > *,#pcBody > *{min-width:0}
.crm .stages{display:flex;flex-wrap:wrap;gap:4px;margin:2px 0 8px}
.crm .stages button{font:500 12px/1 var(--f-body);border:1px solid var(--line);background:var(--chip);color:var(--ink);border-radius:999px;padding:5px 9px;cursor:pointer}
.crm .stages button.past{color:var(--muted)}
.crm .stages button.side{border-style:dashed}
.crm .stages button[aria-pressed="true"]{background:var(--accent);border-color:var(--accent);color:var(--bg)}
.crm .ck{display:grid;gap:5px;margin:4px 0 8px}
.crm .ck label{display:flex;gap:7px;align-items:flex-start;font-size:13px;line-height:1.3}
.crm .ck input{margin:1px 0 0}
.crm .crow{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:6px 0;font-size:13px}
.crm input:not([type=checkbox]),.crm select{font:inherit;font-size:12.5px;color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:5px;padding:3px 6px;max-width:100%;box-sizing:border-box}
.crm input[type=text]{flex:1;min-width:150px}
.crm input[type=number]{width:110px}
.crm .log{display:grid;margin:4px 0 6px;font-size:12.5px}
.crm .log > div{display:grid;grid-template-columns:52px 1fr auto;gap:8px;align-items:start;border-bottom:1px solid var(--line);padding:4px 0}
.crm .log .linkbtn{color:var(--muted)}
.crm .warn,.tday .od{color:var(--g-c);font-weight:600}
.score{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}
.score div{border:1px solid var(--line);border-radius:6px;padding:6px 4px;text-align:center;background:var(--panel)}
.score b{display:block;font:700 18px/1.1 var(--f-body);font-variant-numeric:tabular-nums}
.score span{font-size:11px;color:var(--muted)}
.score .met b{color:var(--g-a)}'''
sub(".favbox[hidden]{display:none}", CSS)

# ---- the Today card, above My deals ----
sub('''        <div class="favbox" id="myBox">''', '''        <div class="favbox" id="todayBox">
          <div class="row"><span class="label">Today <span class="n" id="todayCount"></span></span></div>
          <div class="score" id="todayScore"></div>
          <p class="note" id="todayWeeks"></p>
          <div class="findlist mylist tday" id="todayList" role="list"></div>
          <p class="note" id="todayNote">Loading your deals…</p>
          <div class="findlist mylist tday" id="todayNoneList" role="list"></div>
          <p class="note">Mail batch: waits for the attorney check on mail campaigns that use owner names (RCW 42.56.070).</p>
        </div>
        <div class="favbox" id="myBox">''')
sub('''[["findBox", "Find properties"], ["myBox", "My deals"],''', '''[["findBox", "Find properties"], ["todayBox", "Today"], ["myBox", "My deals"],''')
sub('''const cSave = () => { try { localStorage.setItem("kc-cards-v1", JSON.stringify(CST)); } catch(e) {} };''',
    '''const cSave = () => { try { localStorage.setItem("kc-cards-v1", JSON.stringify(CST)); } catch(e) {} };
if (CST.open.todayBox === undefined) CST.open.todayBox = true;   // the Today card starts open''')

# ---- a deal set aside as not interested keeps its pipeline; Undo brings the deal back ----
sub('''function myReject(pin, why){ const f = pinInfo(pin), o = MY.m.get(pin);
  myPut(pin, {s: "r", w: why || "", a: f.a || (o && o.a) || "", c: f.c || (o && o.c) || "", y: f.y ?? (o && o.y), x: f.x ?? (o && o.x), t: Date.now()}); }''',
    '''function myReject(pin, why){ const f = pinInfo(pin), o = MY.m.get(pin), keep = {};
  if (o && o.s === "d") { ["g", "tg", "n", "u", "k"].forEach(k => { if (o[k] !== undefined) keep[k] = o[k]; }); keep.t0 = o.t; }   // a saved deal keeps its record
  myPut(pin, {...keep, s: "r", w: why || "", a: f.a || (o && o.a) || "", c: f.c || (o && o.c) || "", y: f.y ?? (o && o.y), x: f.x ?? (o && o.x), t: Date.now()}); }
function myUnreject(pin){ const e = MY.m.get(pin);
  if (e && e.s === "r" && e.t0) { const {w, t0, ...d} = e; myPut(pin, {...d, s: "d", t: t0}); } else myPut(pin, null); }''')
sub('''  if (act === "save") { const f = pinInfo(pin), d = MY.draft; MY.edit = MY.draft = null;
    myPut(pin, {s: "d", g: d.g, tg: d.tg, n: (d.n || "").slice(0, 2000), a: f.a || "", c: f.c || "", y: f.y, x: f.x, t: Date.now()}); return; }
  if (act === "remove" || act === "undo") { MY.edit = MY.draft = null; myPut(pin, null); return; }''',
    '''  if (act === "save") { const f = pinInfo(pin), d = MY.draft; MY.edit = MY.draft = null;
    const keep = e && e.s === "d" ? e : {k: crmNew(pin)};   // editing keeps the saved numbers and the pipeline
    myPut(pin, {...keep, s: "d", g: d.g, tg: d.tg, n: (d.n || "").slice(0, 2000), a: f.a || "", c: f.c || "", y: f.y, x: f.x, t: Date.now()}); return; }
  if (act === "remove") { MY.edit = MY.draft = null; myPut(pin, null); return; }
  if (act === "undo") { MY.edit = MY.draft = null; myUnreject(pin); return; }''')
sub('''  const u = ev.target.closest("[data-myundo]"); if (u) { myPut(u.dataset.myundo, null); return; }''',
    '''  const u = ev.target.closest("[data-myundo]"); if (u) { myUnreject(u.dataset.myundo); return; }''')
sub('''  if (isRej(pin)) { myPut(pin, null); b.textContent = "✕"; } else myReject(pin, ""); });''',
    '''  if (isRej(pin)) { myUnreject(pin); b.textContent = "✕"; } else myReject(pin, ""); });''')
sub('''  myPut(pin, e && e.s === "d" ? {...e, u: snap} : {s: "d", g: "", tg: [], n: "", a: f.a || "", c: f.c || "", y: f.y, x: f.x, t: Date.now(), u: snap});''',
    '''  myPut(pin, e && e.s === "d" ? {...e, u: snap} : {s: "d", g: "", tg: [], n: "", a: f.a || "", c: f.c || "", y: f.y, x: f.x, t: Date.now(), u: snap, k: crmNew(pin)});''')

# ---- My deals: the stage and follow-up on each row, and in the CSV ----
sub('''      <span class="sub">${e.s === "d" ? esc((e.tg || []).map(t => DTAGS[t] || t).join(" · ") || "No strategy tagged")''',
    '''      <span class="sub">${e.s === "d" ? esc(crmBrief(e)) + "<br>" + esc((e.tg || []).map(t => DTAGS[t] || t).join(" · ") || "No strategy tagged")''')
sub('''  const head = deal ? ["PIN", "Address", "City", "Deal grade", "Strategies", "Notes", "Saved", "Lat", "Lng", "Assessor"]''',
    '''  const head = deal ? ["PIN", "Address", "City", "Deal grade", "Strategies", "Notes", "Saved", "Stage", "Lead source", "Touches", "Last touch", "Next follow-up", "Offers sent", "Lat", "Lng", "Assessor"]''')
sub('''  const rows = myRows().map(([pin, e]) => (deal ? [pin, e.a, e.c, e.g, (e.tg || []).map(t => DTAGS[t] || t).join("; "), e.n, new Date(e.t).toISOString().slice(0, 10)]''',
    '''  const rows = myRows().map(([pin, e]) => (deal ? [pin, e.a, e.c, e.g, (e.tg || []).map(t => DTAGS[t] || t).join("; "), e.n, ymd(new Date(e.t))].concat((k => {
      const lg = k.lg || [], of = k.of || [];
      return [STNAME[k.st] || k.st, SOURCES[k.src || ""] === SOURCES[""] ? "" : SOURCES[k.src], lg.length, lg.length ? lg[lg.length - 1][0] : "", k.fu || "",
        of.map(o => `${o[0]} ${o[1]}${o[2] ? " $" + o[2] : ""}`).join("; ")]; })(crmOf(e)))''')
sub('''    : [pin, e.a, e.c, REJWHY[e.w || ""], new Date(e.t).toISOString().slice(0, 10)])''', '''    : [pin, e.a, e.c, REJWHY[e.w || ""], ymd(new Date(e.t))])''')
sub('''  const snap = {d: new Date().toISOString().slice(0, 10), k: u.key,''', '''  const snap = {d: todayStr(), k: u.key,''')   # the local day, as the pipeline dates

sub('''function myChanged(){
  renderMy(); refreshBars(); drawDeals(); drawTargets();''', '''function myChanged(){
  renderMy(); refreshBars(); refreshCrm(); renderToday(); drawDeals(); drawTargets();''')

# ---- the pipeline section on the parcel card, under the deal bar ----
sub('''    ${dealBar(pin, {a: addr, c: W_(r.j) || "", y: ctx.lat, x: ctx.lng, sug: dealSuggest(pin, lastSale)})}''',
    '''    ${dealBar(pin, {a: addr, c: W_(r.j) || "", y: ctx.lat, x: ctx.lng, sug: dealSuggest(pin, lastSale)})}
    ${crmSlot(pin)}''')

BLOCK = r'''
// ---------- the CRM (build step 7): every saved deal follows the same steps, with a checklist at each, a touch log, the offers sent
// and the next follow-up date. Kept on the deal's entry in your private store as k = {st stage, sd in the stage since, src lead source,
// sdt lead date, why, call screen call, fu next follow-up, lg touches [[date, channel, outcome, note]], of offers sent [[date, A|B|C,
// price, how]], ck {item: date ticked}, lr why lost}. "Not interested" is the rejection the searches already use; a deal set aside
// keeps its record and Undo brings it back. Dates are local calendar days (YYYY-MM-DD). ----------
const STAGES = [["lead", "Lead"], ["screen", "Screen"], ["outreach", "Outreach"], ["offer", "Offer"], ["contract", "Contract"], ["close", "Closing"], ["owned", "Owned"]];
const SIDES = [["watch", "Watch"], ["lost", "Lost"]];
const STNAME = Object.fromEntries([...STAGES, ...SIDES]);
const ACTIVE = new Set(["lead", "screen", "outreach", "offer", "contract", "close", "watch"]);   // the stages that need a next follow-up
const SOURCES = {"": "Pick a source", target: "Target list", d4d: "Drive for dollars", zillow: "Zillow", referral: "Referral", agent: "Agent", other: "Other"};
const CHANNELS = {mail: "Mail", door: "Door knock", call: "Call", agent: "Agent", other: "Other"};
const OUTCOMES = {none: "No response", left: "Left a note or message", talked: "Talked: not now", warm: "Talked: interested", offer: "Asked for an offer",
  no: "Not interested", bad: "Bad address or returned", dnc: "Asked not to be contacted"};
const OFHOW = {mail: "Mailed", email: "Emailed", person: "In person", agent: "Through an agent"};
const CHECKS = {
  lead: ["Lead source", [["src", "Source and date recorded"], ["why", "Why it came up"], ["own", "Owner and mailing address found"]]],
  screen: ["Kill filter and screen", [["kill", "Never-buy check: slope, landslide, wetland, flood, septic, protected trees, arterial, HOA"],
    ["units", "Units allowed confirmed (Zoning section)"], ["nums", "Quick numbers and max offer saved (Best use section)"]]],
  outreach: ["Daily outreach", [["talk", "Talked with the owner"], ["need", "Seller's situation and timing noted"], ["ask", "Owner open to an offer"]]],
  offer: ["Offer", [["menu", "Offer menu priced and saved (Best use section)"], ["loi", "Letter of intent sent"], ["resp", "Seller's response recorded"]]],
  contract: ["Contract and due diligence", [["psa", "Purchase and sale agreement signed, with a feasibility contingency"], ["title", "Title"], ["survey", "Survey"],
    ["preapp", "City pre-application meeting"], ["arb", "Arborist"], ["sewer", "Sewer"], ["oil", "Oil tank"], ["permits", "Permits"], ["ins", "Insurance"], ["lender", "Lender"]]],
  close: ["Closing", [["escrow", "Escrow opened"], ["sign", "Signed"], ["rec", "Recorded"]]],
};
const anyOut = (k, outs) => (k.lg || []).some(t => outs.includes(t[2]));
const AUTOCK = {src: k => !!(k.src && k.sdt), why: k => !!k.why, nums: (k, e) => !!e.u, menu: (k, e) => !!e.u,   // ticks the record itself answers
  talk: k => anyOut(k, ["talked", "warm", "offer", "no"]), ask: k => anyOut(k, ["offer"]), loi: k => (k.of || []).length > 0};
const ymd = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const todayStr = () => ymd(new Date());
const dnum = s => { const [y, m, d] = String(s).split("-").map(Number); return Date.UTC(y, m - 1, d) / 864e5; };   // days since 1970
const addDays = (s, n) => { const [y, m, d] = s.split("-").map(Number); return ymd(new Date(y, m - 1, d + n)); };
const sdate = s => new Date(dnum(s) * 864e5).toLocaleDateString("en-US", {month: "short", day: "numeric", timeZone: "UTC"});
const weekOf = s => { const n = dnum(s); return n - (new Date(n * 864e5).getUTCDay() + 6) % 7; };   // the Monday that starts its week
const plural = (n, w, ws) => `${n} ${n === 1 ? w : (ws || w + "s")}`;
const CRM = {dr: {}, shut: new Set(), all: new Set()};   // half-typed text per parcel, folded sections, parcels showing every touch
const crmOf = e => e.k || {st: "lead"};
function crmNew(pin){
  const t = todayStr(), src = TG.byPin.has(pin) ? "target" : D4D.some(x => x.pin === pin) ? "d4d" : "";
  return src ? {st: "lead", sd: t, src, sdt: t} : {st: "lead", sd: t, sdt: t};
}
function crmBrief(e){
  const k = crmOf(e), n = (k.lg || []).length, t = todayStr();
  return [STNAME[k.st] || "Lead", n ? plural(n, "touch", "touches") : "", k.fu ? (k.fu < t ? `follow-up overdue (${sdate(k.fu)})` : `follow up ${k.fu === t ? "today" : sdate(k.fu)}`) : ""].filter(Boolean).join(" · ");
}
function crmSet(pin, fn){
  const e = MY.m.get(pin); if (!e || e.s !== "d") return;
  const k = JSON.parse(JSON.stringify(crmOf(e))); fn(k); myPut(pin, {...e, k});
}
const toStage = (k, st) => { if (k.st !== st) { k.st = st; k.sd = todayStr(); } };
function crmSlot(pin){ return `<div class="crmwrap" data-cpin="${esc(pin)}">${crmInner(pin)}</div>`; }
function crmInner(pin){
  const e = MY.m.get(pin);
  if (e && e.s === "r" && e.k) { const lg = e.k.lg || [];
    return `<p class="note" style="margin:-4px 0 10px">Its pipeline is kept: it was at ${esc(STNAME[e.k.st] || "Lead")}${lg.length ? `, ${plural(lg.length, "touch", "touches")}, the last on ${sdate(lg[lg.length - 1][0])}` : ""}. Undo brings the deal back.</p>`; }
  if (!e || e.s !== "d") return "";
  const k = crmOf(e), st = k.st || "lead", t = todayStr(), lg = k.lg || [], of = k.of || [], dr = CRM.dr[pin] || (CRM.dr[pin] = {});
  const at = STAGES.findIndex(x => x[0] === st), dnc = lg.find(x => x[2] === "dnc"), act = ACTIVE.has(st);
  const fuTxt = !act ? "" : k.fu ? (k.fu < t ? `follow-up overdue (${sdate(k.fu)})` : k.fu === t ? "follow up today" : `follow up ${sdate(k.fu)}`) : "no follow-up set";
  const opt = (o, v) => Object.entries(o).map(([a, b]) => `<option value="${a}"${a === v ? " selected" : ""}>${esc(b)}</option>`).join("");
  let h = `<div class="stages" role="group" aria-label="Stage">${STAGES.map(([a, b], i) => `<button type="button" data-ck="stage" data-v="${a}" aria-pressed="${a === st}"${at >= 0 && i < at ? ` class="past"` : ""}>${b}</button>`).join("")}${SIDES.map(([a, b]) => `<button type="button" class="side" data-ck="stage" data-v="${a}" aria-pressed="${a === st}">${b}</button>`).join("")}<button type="button" class="side" data-ck="rej">Not interested</button></div>`;
  h += `<p class="note">${esc(STNAME[st] || st)}${k.sd ? ` since ${sdate(k.sd)}` : ""}.${st === "lead" ? "" : ` Lead: ${k.src ? esc(SOURCES[k.src]) : "source not set"}${k.sdt ? `, ${sdate(k.sdt)}` : ""}${k.why ? ` — ${esc(k.why)}` : ""}.`}</p>`;
  if (st === "lead") h += `<div class="crow"><select data-ck="src" aria-label="Lead source">${opt(SOURCES, k.src || "")}</select><label>since <input type="date" data-ck="sdt" value="${esc(k.sdt || "")}"></label></div>
    <div class="crow"><input type="text" data-ck="why" maxlength="200" placeholder="Why it came up" aria-label="Why it came up" value="${esc(dr.why ?? k.why ?? "")}"></div>`;
  const ck = CHECKS[st];
  if (ck) { const done = ck[1].filter(([id]) => (AUTOCK[id] && AUTOCK[id](k, e)) || (k.ck && k.ck[id])).length;
    h += `<div class="pc-sub">${esc(ck[0])} <span class="note">${done} of ${ck[1].length} done</span></div><div class="ck">${ck[1].map(([id, nm]) => {
      const auto = AUTOCK[id] && AUTOCK[id](k, e), when = k.ck && k.ck[id];
      return `<label><input type="checkbox" data-ck="ck" data-v="${id}"${auto || when ? " checked" : ""}${auto ? " disabled" : ""}><span>${esc(nm)}${auto ? ` <span class="note">· from the record</span>` : when ? ` <span class="note">· ${sdate(when)}</span>` : ""}</span></label>`; }).join("")}</div>`; }
  if (st === "screen") h += `<div class="crow"><span class="label">Call</span><button type="button" class="dbtn" data-ck="call" data-v="pursue">Pursue</button><button type="button" class="dbtn" data-ck="call" data-v="watch">Watch</button><button type="button" class="dbtn" data-ck="call" data-v="reject">Reject</button></div>`;
  if (st === "close") h += `<div class="crow"><button type="button" class="dbtn" data-ck="stage" data-v="owned">Move to owned</button></div>`;
  if (st === "lost") h += `<div class="crow"><input type="text" data-ck="lr" maxlength="200" placeholder="Why it was lost" aria-label="Why it was lost" value="${esc(dr.lr ?? k.lr ?? "")}"></div>`;
  // offers: the saved numbers, the offers sent, and a form while outreach or offer is the stage
  if (["outreach", "offer"].includes(st) || of.length) {
    h += `<div class="pc-sub">Offers sent (${of.length})</div>`;
    if (["outreach", "offer"].includes(st)) h += `<p class="note">${e.u ? `Saved numbers ${esc(sdate(e.u.d))}: ${esc(e.u.p || "")}${e.u.A ? ` · A ${money(e.u.A)} · B ${money(e.u.B)} · C ${money(e.u.C)}` : ""}${e.u.mv ? ` · market value ${money(e.u.mv)}` : ""}. Seller nets are in Best use &amp; offers.` : "Save the numbers in Best use &amp; offers first, so each offer starts from its price."}</p>`;
    if (of.length) h += `<div class="log">${of.map((o, i) => `<div><span>${sdate(o[0])}</span><span><b>Offer ${esc(o[1])}</b>${o[2] ? " " + money(o[2]) : ""} · ${esc(OFHOW[o[3]] || o[3])}</span><button type="button" class="linkbtn" data-ck="ofdel" data-v="${i}" aria-label="Delete this offer">✕</button></div>`).reverse().join("")}</div>`;
    if (["outreach", "offer"].includes(st)) { const code = dr.ofc || "A", price = dr.ofp ?? (e.u && e.u[code] ? String(e.u[code]) : "");
      h += `<div class="crow"><select data-ck="ofc" aria-label="Offer">${opt({A: "Offer A", B: "Offer B", C: "Offer C"}, code)}</select><input type="number" data-ck="ofp" min="0" step="1000" placeholder="Price" aria-label="Price" value="${esc(price)}">
        <select data-ck="ofh" aria-label="How it was sent">${opt(OFHOW, dr.ofh || "mail")}</select><input type="date" data-ck="ofd" aria-label="Date sent" value="${esc(dr.ofd || t)}"><button type="button" class="findbtn" data-ck="ofadd">Log offer sent</button></div>`; }
  }
  if (act) h += `<div class="crow"><span class="label">Next follow-up</span><input type="date" data-ck="fu" aria-label="Next follow-up" value="${esc(k.fu || "")}">
    ${[[1, "+1 day"], [3, "+3 days"], [7, "+1 week"], [30, "+1 month"]].map(([n, l]) => `<button type="button" class="linkbtn" data-ck="fuq" data-v="${n}">${l}</button>`).join("")}${k.fu ? `<button type="button" class="linkbtn" data-ck="fuclr">Clear</button>` : ""}
    ${k.fu && k.fu < t ? `<span class="warn">overdue</span>` : ""}</div>`;
  // touches
  if (act || lg.length) {
    h += `<div class="pc-sub">Touches (${lg.length}) <span class="note">most deals come on touch 5–8</span></div>`;
    if (dnc) h += `<p class="warn" style="font-size:12.5px;margin:2px 0">The owner asked not to be contacted (${sdate(dnc[0])}). Follow-ups were turned off.</p>`;
    if (act) h += `<div class="crow"><input type="date" data-ck="td" aria-label="Date" value="${esc(dr.td || t)}"><select data-ck="tch" aria-label="Channel">${opt(CHANNELS, dr.tch || "mail")}</select><select data-ck="tout" aria-label="Outcome">${opt(OUTCOMES, dr.tout || "none")}</select></div>
      <div class="crow"><input type="text" data-ck="tnote" maxlength="300" placeholder="Note (optional)" aria-label="Touch note" value="${esc(dr.tnote || "")}"><button type="button" class="findbtn" data-ck="tadd">Log touch</button></div>`;
    const show = CRM.all.has(pin) ? lg.map((x, i) => [x, i]) : lg.map((x, i) => [x, i]).slice(-5);
    if (lg.length) h += `<div class="log">${show.reverse().map(([x, i]) => `<div><span>${sdate(x[0])}</span><span><b>${esc(CHANNELS[x[1]] || x[1])}</b> · ${esc(OUTCOMES[x[2]] || x[2])}${x[3] ? ` — ${esc(x[3])}` : ""}</span><button type="button" class="linkbtn" data-ck="tdel" data-v="${i}" aria-label="Delete this touch">✕</button></div>`).join("")}</div>
      ${lg.length > 5 ? `<button type="button" class="linkbtn" data-ck="tall">${CRM.all.has(pin) ? "Show the last 5" : `Show all ${lg.length}`}</button>` : ""}`;
  }
  return `<details class="pc crm"${CRM.shut.has(pin) ? "" : " open"}><summary>Pipeline · ${esc(STNAME[st] || st)}${fuTxt ? " · " + fuTxt : ""}</summary>${h}</details>`;
}
function refreshCrm(){
  // a section being typed in is redrawn when the field is left, so a save from elsewhere never eats what is being typed
  const a = document.activeElement;
  document.querySelectorAll(".crmwrap").forEach(w => {
    if (a && w.contains(a) && (a.tagName === "SELECT" || (a.tagName === "INPUT" && a.type !== "checkbox"))) { w.dataset.stale = "1"; return; }
    const key = a && w.contains(a) && a.dataset.ck ? `[data-ck="${a.dataset.ck}"]${a.dataset.v ? `[data-v="${a.dataset.v}"]` : ""}` : null;
    w.innerHTML = crmInner(w.dataset.cpin); delete w.dataset.stale;
    if (key) { const b = w.querySelector(key); if (b) b.focus({preventScroll: true}); }   // keyboard focus stays on the control just used
  });
}
document.addEventListener("focusout", ev => { const w = ev.target.closest && ev.target.closest(".crmwrap");
  if (w) setTimeout(() => { if (w.dataset.stale && !w.contains(document.activeElement)) { w.innerHTML = crmInner(w.dataset.cpin); delete w.dataset.stale; } }, 0); });
document.addEventListener("toggle", ev => { const d = ev.target; if (!d.matches || !d.matches(".crmwrap > details")) return;
  const pin = d.parentNode.dataset.cpin; if (d.open) CRM.shut.delete(pin); else CRM.shut.add(pin); }, true);
document.addEventListener("click", ev => {
  const b = ev.target.closest(".crmwrap button[data-ck]"); if (!b) return;
  const pin = b.closest(".crmwrap").dataset.cpin, act = b.dataset.ck, v = b.dataset.v, t = todayStr(), dr = CRM.dr[pin] || (CRM.dr[pin] = {});
  if (act === "stage") return crmSet(pin, k => toStage(k, v));
  if (act === "rej") return myReject(pin, "");
  if (act === "call") {
    if (v === "reject") { crmSet(pin, k => { k.call = "reject"; }); return myReject(pin, ""); }
    return crmSet(pin, k => { k.call = v; if (v === "pursue") toStage(k, "outreach"); else { toStage(k, "watch"); if (!k.fu) k.fu = addDays(t, 30); } });
  }
  if (act === "fuq") return crmSet(pin, k => { k.fu = addDays(t, +v); });
  if (act === "fuclr") return crmSet(pin, k => { delete k.fu; });
  if (act === "tall") { CRM.all.has(pin) ? CRM.all.delete(pin) : CRM.all.add(pin); return refreshCrm(); }
  if (act === "tadd") {
    const d = dr.td || t, out = dr.tout || "none", note = (dr.tnote || "").trim().slice(0, 300);
    crmSet(pin, k => {
      const lg = k.lg || (k.lg = []); lg.push(note ? [d, dr.tch || "mail", out, note] : [d, dr.tch || "mail", out]);
      lg.sort((x, y) => x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : 0);
      if (["lead", "screen"].includes(k.st)) toStage(k, "outreach");
      if (out === "dnc") delete k.fu; else if (!k.fu || k.fu <= d) k.fu = addDays(d > t ? d : t, 7);   // the next touch a week out
    });
    dr.tnote = ""; dr.td = ""; dr.tout = ""; return;
  }
  if (act === "tdel") return crmSet(pin, k => { (k.lg || []).splice(+v, 1); });
  if (act === "ofadd") {
    const e = MY.m.get(pin) || {}, code = dr.ofc || "A", raw = dr.ofp ?? (e.u && e.u[code] ? String(e.u[code]) : ""), price = Math.round(parseFloat(String(raw).replace(/[^\d.]/g, ""))), d = dr.ofd || t;
    crmSet(pin, k => {
      const of = k.of || (k.of = []); of.push([d, code, price > 0 ? price : null, dr.ofh || "mail"]);
      of.sort((x, y) => x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : 0);
      if (["lead", "screen", "outreach", "watch"].includes(k.st)) toStage(k, "offer");
      const f3 = addDays(d > t ? d : t, 3); if (!k.fu || k.fu <= d || k.fu > f3) k.fu = f3;   // an offer is followed up within 3 days
    });
    dr.ofp = undefined; dr.ofd = ""; return;
  }
  if (act === "ofdel") return crmSet(pin, k => { (k.of || []).splice(+v, 1); });
});
document.addEventListener("input", ev => { const i = ev.target; if (!i.matches || !i.matches(".crmwrap [data-ck]")) return;
  const dr = CRM.dr[i.closest(".crmwrap").dataset.cpin] || {}, f = i.dataset.ck;
  if (["why", "lr", "tnote", "ofp", "td", "ofd"].includes(f)) dr[f] = i.value; });
document.addEventListener("change", ev => {
  const i = ev.target; if (!i.matches || !i.matches(".crmwrap [data-ck]")) return;
  const pin = i.closest(".crmwrap").dataset.cpin, f = i.dataset.ck, dr = CRM.dr[pin] || (CRM.dr[pin] = {});
  if (f === "ck") return crmSet(pin, k => { k.ck = k.ck || {}; if (i.checked) k.ck[i.dataset.v] = todayStr(); else delete k.ck[i.dataset.v]; });
  if (f === "src") return crmSet(pin, k => { if (i.value) k.src = i.value; else delete k.src; });
  if (f === "sdt") return crmSet(pin, k => { if (i.value) k.sdt = i.value; });
  if (f === "fu") return crmSet(pin, k => { if (i.value) k.fu = i.value; else delete k.fu; });
  if (f === "why" || f === "lr") { const v = i.value.trim().slice(0, 200); delete dr[f]; return crmSet(pin, k => { if (v) k[f] = v; else delete k[f]; }); }
  if (f === "tch" || f === "tout" || f === "ofh" || f === "td" || f === "ofd") { dr[f] = i.value; return; }
  if (f === "ofc") { dr.ofc = i.value; dr.ofp = undefined; refreshCrm(); }   // the price follows the offer picked
});

// the Today card: follow-ups due today and overdue, active deals with no follow-up date, and the weekly scorecard
function renderToday(){
  const t = todayStr(), ws = weekOf(t), wk = [0, 1, 2, 3].map(i => ({from: ws - 7 * i, touches: 0, offers: 0, days: new Set()}));
  const due = [], none = [];
  MY.m.forEach((e, pin) => {
    const k = e.k;
    if (k) {
      (k.lg || []).forEach(x => { const n = dnum(x[0]), w = wk.find(w => n >= w.from && n < w.from + 7); if (w) { w.touches++; w.days.add(n); } });
      (k.of || []).forEach(x => { const n = dnum(x[0]), w = wk.find(w => n >= w.from && n < w.from + 7); if (w) w.offers++; });
    }
    if (e.s !== "d") return;
    const c = crmOf(e); if (!ACTIVE.has(c.st || "lead")) return;
    if (c.fu) { if (c.fu <= t) due.push([pin, e, c]); }
    else if (!anyOut(c, ["dnc"])) none.push([pin, e, c]);
  });
  due.sort((a, b) => a[2].fu < b[2].fu ? -1 : a[2].fu > b[2].fu ? 1 : 0);
  const w0 = wk[0], sofar = dnum(t) - ws + 1;
  document.getElementById("todayCount").textContent = MY.mode === "loading" ? "" : due.length ? `${due.length} due` : "";
  document.getElementById("todayScore").innerHTML = MY.mode === "loading" ? "" :
    `<div><b>${w0.touches}</b><span>touches this week</span></div><div><b>${w0.days.size} of ${sofar}</b><span>days with outreach</span></div>
     <div class="${w0.offers >= 2 ? "met" : ""}"><b>${w0.offers}</b><span>offers sent · target 2–3</span></div>`;
  document.getElementById("todayWeeks").textContent = MY.mode === "loading" ? "" : `Week from Monday ${sdate(new Date(ws * 864e5).toISOString().slice(0, 10))}. The three weeks before: ` +
    wk.slice(1).map(w => `${plural(w.touches, "touch", "touches")}, ${plural(w.offers, "offer")}`).join(" · ") + ".";
  const row = ([pin, e, c], when, late) => { const lg = c.lg || [], last = lg[lg.length - 1];
    return `<div class="frow" role="listitem"><button type="button" class="item" data-tpin="${esc(pin)}"><span class="gpill g${e.g || "N"}">${e.g || "★"}</span>
      <span><span class="addr">${esc(e.a || "Parcel " + pin)}</span> <span class="sub">${esc(e.c || "")}</span><br>
      <span class="sub">${esc(STNAME[c.st] || "Lead")} · ${lg.length ? `${plural(lg.length, "touch", "touches")}, last ${esc(CHANNELS[last[1]] || last[1])} ${sdate(last[0])}` : "no touches yet"}</span></span>
      <span class="yr${late ? " od" : ""}">${when}</span></button></div>`; };
  document.getElementById("todayList").innerHTML = due.slice(0, 60).map(x => x[2].fu < t ? row(x, `${dnum(t) - dnum(x[2].fu)}d late`, true) : row(x, "today")).join("");
  document.getElementById("todayNote").innerHTML = MY.mode === "loading" ? "Loading your deals…" :
    (due.length ? (due.length > 60 ? `Showing the 60 most overdue of ${due.length}. ` : "") : "Nothing due today. ") +
    (none.length ? `${plural(none.length, "active deal")} ${none.length === 1 ? "has" : "have"} no follow-up date: <button type="button" class="linkbtn" id="todayNone">${CRM.none ? "hide them" : "show them"}</button>` : "");
  document.getElementById("todayNoneList").innerHTML = CRM.none ? none.slice(0, 60).map(x => row(x, "set one")).join("") : "";
}
document.getElementById("todayBox").addEventListener("click", ev => {
  if (ev.target.closest("#todayNone")) { CRM.none = !CRM.none; renderToday(); return; }
  const b = ev.target.closest("[data-tpin]"); if (!b) return; const pin = b.dataset.tpin, e = MY.m.get(pin) || {};
  if (e.y != null) goTo(e.y, e.x); openParcel(pin, e.y, e.x, e.a); });
let TODAY_AT = todayStr();
setInterval(() => { if (todayStr() !== TODAY_AT) { TODAY_AT = todayStr(); renderToday(); refreshCrm(); } }, 60000);   // past midnight: follow-ups come due
'''
sub('''
// map markers for saved deals''', BLOCK + '''
// map markers for saved deals''')
sub('''document.getElementById("lyDeals").addEventListener("change", drawDeals);''', '''document.getElementById("lyDeals").addEventListener("change", drawDeals);
renderToday();''')
open(p, "w", encoding="utf-8").write(s)
print("patched", p)

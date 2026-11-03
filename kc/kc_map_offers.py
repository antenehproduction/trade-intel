"""UI upgrade, phase 1b: the offers, redrawn. Offers A, B and C are three cards (the price, what the offer is, what the seller nets and
what you net) instead of a five-column table, and the plans are a ranked list instead of a four-column table, so neither wraps word by word
in a narrow sidebar. Every number and note the section had is kept; the warning for a lot that is not screened yet stays at the top.
Applied after kc_map_card.py.   python kc_map_offers.py <site/index.html>"""
import sys
p = sys.argv[1]; s = open(p, encoding="utf-8").read()


def sub(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:90])
    s = s.replace(a, b)


CSS = r'''
.oh2{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:center;font-size:13px;margin:6px 0}
.offers{display:grid;gap:8px}
.offer{display:grid;gap:5px;border:1px solid var(--line);border-radius:8px;background:var(--panel);padding:10px 12px}
.offer .oh{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:8px;align-items:center}
.offer .oc{width:26px;height:26px;border-radius:50%;display:grid;place-items:center;font:600 13px/1 var(--f-body);background:var(--chip);border:1px solid var(--line)}
.offer .on{font-size:12.5px;color:var(--muted);min-width:0}
.offer .on small{display:block;font-size:11.5px;margin-top:1px}
.offer .op{font:600 24px/1 var(--f-display);letter-spacing:.01em;white-space:nowrap}
.offer dl{margin:0;display:grid;gap:3px;border-top:1px solid var(--line);padding-top:6px}
.offer dl>div{display:flex;justify-content:space-between;gap:10px;font-size:12.5px}
.offer dt{color:var(--muted)}
.offer dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
.plans{display:grid;border:1px solid var(--line);border-radius:8px;overflow:hidden}
.plan{display:grid;gap:2px;padding:8px 12px;border-top:1px solid var(--line)}
.plan:first-child{border-top:0}
.plan.best{background:var(--chip)}
.plan .ph{display:flex;justify-content:space-between;gap:10px;align-items:baseline}
.plan .pn{font-weight:600;font-size:13px;min-width:0}
.plan .pp{font:600 17px/1.1 var(--f-display);white-space:nowrap}
.plan .pp.mut{color:var(--muted)}
.plan .ps{font-size:12px;color:var(--muted)}
.uwwarn{border-left:3px solid var(--warn);background:var(--chip);border-radius:0 6px 6px 0;padding:7px 9px;margin:0 0 8px;font-size:12.5px}
@media (min-width:560px) and (max-width:760px){.offers{grid-template-columns:repeat(3,minmax(0,1fr))}}
'''
sub('''.pccard .dealbar{margin:0}''', '''.pccard .dealbar{margin:0}''' + CSS)

NEW = r'''function bestUseHTML(pin, inp, res, key, m, mv, rates){
  const top = s => Math.max(s.max.base.ceiling || 0, (s.exception || {}).ceiling || 0), pct = v => mv && v ? `${Math.round(100 * v / mv)}% of market value` : "";
  const sells = res.strategies.filter(s => s.cases.base.kind === "sell").sort((a, b) => top(b) - top(a) || b.cases.base.net - a.cases.base.net);
  const others = res.strategies.filter(s => s.cases.base.kind !== "sell");
  const sub = b => b.units ? `<span class="ps">${b.units} townhomes${b.house_value ? " + the house" : ""}, build ${money(b.build_cost)}</span>` : "";
  const sellRows = sells.map(s => { const b = s.cases.base, x = s.max.base, ex = s.exception && s.exception.ceiling, c = x.ceiling || ex;
    return `<div class="plan${s.key === key ? " best" : ""}"><div class="ph"><span class="pn">${esc(b.name)}${s.key === key ? ` <span class="tnew">Best</span>` : ""}</span><span class="pp${c ? "" : " mut"}">${c ? money(c) : "Fails"}</span></div>${sub(b)}
      <span class="ps">${c ? `${pct(c)}${!x.ceiling && ex ? " · new-build exception" : ""} · ` : "fails at any price · "}net ${money(b.net)} (${b.roc}% on cost) at the likely price · finished value ${money(b.gross)}</span></div>`; }).join("");
  const otherRows = others.map(s => { const b = s.cases.base, c = s.max.base.ceiling;
    const v = b.kind === "hold" ? `${money(b.hold.cash_flow)}/mo · DSCR ${b.hold.dscr ?? "—"} · ${money(b.hold.cash_left_in)} left in` : `costs you ${money(b.cost_to_live)}/mo to live there`;
    return `<div class="plan"><div class="ph"><span class="pn">${esc(b.name)}</span><span class="pp${c ? "" : " mut"}">${c ? money(c) : "Fails"}</span></div><span class="ps">${c ? pct(c) + " · " : "fails at any price · "}${v}</span></div>`; }).join("");
  let offers = `<p class="note">No sale plan meets the purchase rule and ${Math.round(100 * window.COST_SETTINGS.dealSystem.criteria.profit_min_roc)}% on cost at any price.</p>`;
  if (m) {
    const o = Object.fromEntries(m.options.map(x => [x.code, x])), best = Math.max(...m.options.map(x => x.max));
    const g = !mv ? "" : o.A.max >= .85 * mv ? "A" : (o.B.max >= .85 * mv || o.C.max >= .85 * mv) ? "B" : best >= .70 * mv ? "C" : "D";
    const WHAT = {A: "Cash or hard money, fast close", B: `${Math.round(100 * window.COST_SETTINGS.dealSystem.offer.note_down)}% down, the seller carries the land`, C: "Option, close when the plat records"};
    offers = `<div class="oh2"><b>Offers on ${esc(m.strategy)}</b>${g ? `<span class="gpill g${g}">${g}</span><span class="note">by the rubric against market value ${money(mv)}</span>` : ""}</div>
      ${m.exception ? `<p class="note">Priced under the new-build exception to the 70% rule: needs your sign-off.</p>` : ""}
      <div class="offers">${m.options.map(x => `<div class="offer" title="${esc(x.terms)}"><div class="oh"><b class="oc">${x.code}</b><span class="on">${esc(WHAT[x.code] || "")}${pct(x.max) ? `<small>${pct(x.max)}</small>` : ""}</span><span class="op">${money(x.max)}</span></div>
        <dl><div><dt>Seller nets at closing</dt><dd>${money(x.seller_at_close)}</dd></div><div><dt>Seller gets in all</dt><dd>${money(x.seller_total)}</dd></div>
        <div><dt>Your net</dt><dd>${money(x.own.net)} <span class="note">${x.own.roc}% on cost · ${x.own.share}% of value</span></dd></div></dl></div>`).join("")}</div>
      <p class="note">Open at ${money(m.opening)}. Each offer is underwritten with its own financing.</p>`;
  }
  const e = MY.m.get(pin), saved = e && e.u ? `<p class="note">Saved to your deal ${esc(e.u.d)}: ${esc(e.u.p || "no plan")}${e.u.A ? `, A ${money(e.u.A)}, B ${money(e.u.B)}, C ${money(e.u.C)}` : ""}.</p>` : "";
  const nOver = Object.keys(COSTS.over).length, model = window.COST_SETTINGS.model === "perSF" ? "per-square-foot model" : "itemized cost library";
  return `${inp.screened ? "" : `<div class="uwwarn">Not screened yet: homes from the zoning data, price from assessed value × the ZIP's sale ratio. The never-buy checks (slope, wetland, flood, sewer) have not run.</div>`}
    ${offers}
    <div class="findacts">${m ? `<button type="button" class="findbtn" data-uw="save">${e && e.s === "d" ? "Save these numbers to your deal" : "Save as deal with these numbers"}</button>` : ""}
      <button type="button" class="linkbtn" data-uw="settings">Cost settings</button></div>${saved}
    <div class="oh2"><b>All plans, best first</b></div><div class="plans">${sellRows}${otherRows}</div>
    <p class="note">${inp.screened ? "Screened lot: underwritten from its screen card, as the deal system does. " : ""}At the likely price ${money(res.price)}; ${model}${nOver ? `, ${nOver} cost${nOver === 1 ? "" : "s"} changed from the defaults` : ""};
    30-year ${(100 * rates.r30).toFixed(2)}%, prime ${(100 * rates.prime).toFixed(2)}% (${esc(rates.r30_date)}).${res.notes.length ? " " + res.notes.map(esc).join(" · ") : ""}</p>`;
}
'''
a = s.index("function bestUseHTML(pin, inp, res, key, m, mv, rates){")
b = s.index("function saveNumbers(pin, ctx){")
assert s.count("function bestUseHTML(") == 1 and s.count("function saveNumbers(") == 1 and a < b
s = s[:a] + NEW + s[b:]
open(p, "w", encoding="utf-8").write(s)
print("patched", p)

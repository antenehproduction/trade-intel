// Node side of hub/js_parity.py: run ArchDraw's lib/underwrite.js on each lot's inputs and write what it gets.
//   node js_parity_run.js <archdraw dir> <inputs.json> <out.json>
const fs = require('fs'), path = require('path'), vm = require('vm');
const [dir, inFile, outFile] = process.argv.slice(2);
const ctx = { console }; ctx.window = ctx; vm.createContext(ctx);
for (const f of ['data/cost-index.js', 'data/cost-settings.js', 'lib/underwrite.js'])
  vm.runInContext(fs.readFileSync(path.join(dir, f), 'utf8'), ctx, { filename: f });
const U = ctx.window.ADIUnderwrite;
const out = { settings: ctx.window.COST_SETTINGS.dealSystem, model: ctx.window.COST_SETTINGS.model, lots: {} };
for (const inp of JSON.parse(fs.readFileSync(inFile, 'utf8'))) {
  try {
    const res = U.underwrite(inp);
    const strategies = {};
    for (const s of res.strategies) {
      const b = s.cases.base;
      strategies[s.key] = { kind: b.kind, net: b.net, cost: b.cost, gross: b.gross, max: s.max.base, owner_ceiling: s.max.owner.ceiling,
        stress_net: s.cases.stress.net, exception: s.exception ? s.exception.ceiling : undefined };
    }
    const key = U.bestPlan(res), m = key ? U.menu(res.lot, key) : null;
    out.lots[inp.pin] = { strategies, key, menu: m && { ceiling: m.ceiling, options: m.options.map(o => ({ code: o.code, max: o.max, own: o.own, seller_at_close: o.seller_at_close })) } };
  } catch (e) { out.lots[inp.pin] = { error: String(e && e.stack || e).slice(0, 300) }; }
}
fs.writeFileSync(outFile, JSON.stringify(out));
console.log('ran', Object.keys(out.lots).length, 'lots');

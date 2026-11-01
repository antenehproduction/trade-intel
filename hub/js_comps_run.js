// Node side of hub/js_comps_parity.py: run ArchDraw's lib/comps.js on each lot and write the results.
//   node js_comps_run.js <archdraw dir> <work dir with sales.json, hud.json, inputs.json>
const fs = require('fs'), path = require('path'), vm = require('vm');
const [dir, work] = process.argv.slice(2);
const ctx = { console }; ctx.window = ctx; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(dir, 'lib/comps.js'), 'utf8'), ctx, { filename: 'lib/comps.js' });
const C = ctx.window.ADIComps;
const read = f => JSON.parse(fs.readFileSync(path.join(work, f), 'utf8'));
const t0 = Date.now(), data = { sales: C.prepare(read('sales.json')), hud: read('hud.json') }, out = {};
for (const inp of read('inputs.json')) {
  try { out[inp.pin] = C.comps(inp, data); } catch (e) { out[inp.pin] = { error: String(e && e.stack || e).slice(0, 400) }; }
}
fs.writeFileSync(path.join(work, 'out.json'), JSON.stringify(out));
console.log('ran', Object.keys(out).length, 'lots in', Math.round((Date.now() - t0) / 1000), 's');

"""Local deal board: the pipeline in your own browser, rebuilt from the deal records on every page load.

  python -m hub.board_server                 (then open http://127.0.0.1:8770)
  python -m hub.board_server --port 8800
It listens on this computer only (127.0.0.1) and reads data/hub; nothing is uploaded. Each deal opens its record and the hub's documents
for it (screen card, comps, underwriting, offer memo, loan memo, offer package, letter of intent). Unlike the claude.ai board it shows your
notes, since it never leaves this computer. Grade, bucket and tag a deal right in the list (saved to its record at once, the same as
`python -m hub.pipeline mark`); every other change goes through the hub.pipeline commands, then reload the page.
"""
import argparse, html, json, os, re, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # so it also runs as a plain script
from hub import pipeline as P
from hub.config import HUB

LOCK = threading.Lock()                            # one writer at a time: a page load rewrites every record, a save rewrites one
ROOT = os.path.realpath(os.path.dirname(HUB))      # data/: document paths are relative to it ("hub/screens/<pin>.md")

CSS = """
:root{--bg:#f4f6f4;--panel:#fff;--fg:#1b2420;--muted:#5b6862;--line:#dce2de;--accent:#2d6a57;--accent-soft:#e3eeea;
--ok:#1d7a45;--warn:#9a5b06;--bad:#b42318;--bar-side:#b9c3be;--code:#eef2ef;
--sans:"IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif;--serif:"IBM Plex Serif",Georgia,serif;--mono:"IBM Plex Mono",ui-monospace,Consolas,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#111614;--panel:#19201d;--fg:#e4ebe7;--muted:#98a59f;--line:#2b3531;
--accent:#6dbaa0;--accent-soft:#1f2e29;--ok:#55c486;--warn:#e0a03c;--bad:#f2766b;--bar-side:#4a5550;--code:#222b27;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#111614;--panel:#19201d;--fg:#e4ebe7;--muted:#98a59f;--line:#2b3531;--accent:#6dbaa0;--accent-soft:#1f2e29;
--ok:#55c486;--warn:#e0a03c;--bad:#f2766b;--bar-side:#4a5550;--code:#222b27;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 var(--sans)}
.wrap{max-width:1240px;margin:0 auto;padding-block:28px 48px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));display:grid;gap:20px}
a{color:var(--accent)}
h1{margin:0;font:400 30px/1.15 var(--serif);text-wrap:balance}
h2{margin:0;font-size:16px;font-weight:600}
.lede{margin:0;max-width:68ch}
.lede b{font-variant-numeric:tabular-nums}
.meta{margin:0;color:var(--muted);font-size:13px;display:flex;flex-wrap:wrap;gap:6px 16px;align-items:center}
.btn{font:inherit;font-size:13px;color:var(--fg);background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:4px 10px;cursor:pointer}
.btn:hover{border-color:var(--accent)}
.grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(100%,22rem),1fr))}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:18px;display:grid;gap:10px;align-content:start;min-width:0}
.note{margin:0;color:var(--muted);font-size:13px;max-width:80ch}
.frow{display:grid;grid-template-columns:minmax(6.5rem,9rem) 1fr 2.2rem;gap:10px;align-items:center;background:none;border:0;padding:3px 4px;margin:0 -4px;
  color:inherit;font:inherit;font-size:13px;text-align:left;cursor:pointer;border-radius:6px}
.frow:hover{background:var(--accent-soft)}
.frow[aria-pressed=true]{background:var(--accent-soft);font-weight:600}
.frow:focus-visible,.btn:focus-visible,th button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.track{height:12px;border-radius:3px;background:var(--line);overflow:hidden}
.bar{height:100%;border-radius:3px;background:var(--accent)}
.bar.side{background:var(--bar-side)}
.n{text-align:right;font-variant-numeric:tabular-nums}
.sep{border-top:1px dashed var(--line);margin:4px 0}
.tools{display:flex;flex-wrap:wrap;gap:8px}
.tools input,.tools select{font:inherit;font-size:13px;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:6px 10px;min-width:0}
.tools input{flex:1 1 16rem}
.scroll{overflow:auto;max-height:70vh;border-top:1px solid var(--line)}
table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}
th{position:sticky;top:0;z-index:1;background:var(--panel);text-align:left;font-weight:600;color:var(--muted);border-bottom:1px solid var(--line);padding:8px;white-space:nowrap}
th button{all:unset;cursor:pointer}
th[aria-sort] button{color:var(--fg)}
th[aria-sort=ascending] button::after{content:" \\2191"}
th[aria-sort=descending] button::after{content:" \\2193"}
td{border-bottom:1px solid var(--line);padding:8px;vertical-align:top}
td.num,th.num{text-align:right;white-space:nowrap}
td.step{min-width:16rem}
td.idx{color:var(--muted);font-variant-numeric:tabular-nums}
td.step code{display:inline-block;margin-top:4px;font:12px/1.4 var(--mono);background:var(--code);padding:2px 6px;border-radius:4px;word-break:break-all}
.pill{display:inline-block;padding:1px 8px;border-radius:999px;border:1px solid var(--line);white-space:nowrap;font-size:12px}
.pill.go{color:var(--ok);border-color:currentColor}
.pill.wait{color:var(--warn);border-color:currentColor}
.pill.out{color:var(--muted)}
.flag{color:var(--warn)}
.sub{display:block;color:var(--muted);font-size:12px}
.empty{margin:0;color:var(--muted)}
ul.due{margin:0;padding:0;list-style:none;display:grid;gap:8px}
ul.due li{display:grid;grid-template-columns:4.5rem 1fr;gap:8px;font-size:13px}
ul.due time{color:var(--muted);font-variant-numeric:tabular-nums}
.md{display:block;min-width:0;overflow-wrap:anywhere}
.md>p,.md>ul,.md>ol,.md>blockquote,.md>h1,.md>h2,.md>h3{max-width:96ch}
.md table{margin:8px 0;display:block;max-width:100%;overflow-x:auto;overflow-wrap:normal}
.md td,.md th{white-space:nowrap}
.md td:first-child{white-space:normal;min-width:14rem;max-width:24rem}
.md pre{white-space:pre-wrap;font:13px/1.5 var(--mono);background:var(--code);padding:12px;border-radius:6px;overflow-x:auto}
.md code{font-family:var(--mono);font-size:.92em;background:var(--code);padding:1px 4px;border-radius:3px}
.md blockquote{margin:8px 0;padding:6px 12px;border-left:3px solid var(--warn);color:var(--fg);background:var(--accent-soft)}
.docs{display:flex;flex-wrap:wrap;gap:8px}
.docs a{font-size:13px;border:1px solid var(--line);border-radius:999px;padding:3px 10px;text-decoration:none;background:var(--panel)}
select.mini{font:inherit;font-size:12px;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:2px 4px;max-width:100%}
select.mini.mine{border-color:var(--accent);font-weight:600}
td.grade{min-width:11rem}
.why{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;margin-top:3px}
.g{display:inline-block;min-width:1.5em;text-align:center;font-weight:600;border-radius:4px;padding:0 4px;margin-right:6px}
.g-A{background:var(--ok);color:var(--panel)}.g-B{background:var(--accent);color:var(--panel)}.g-C{background:var(--warn);color:var(--panel)}.g-D{background:var(--bad);color:var(--panel)}
.tags{display:flex;flex-wrap:wrap;gap:4px;align-items:center;margin-bottom:4px}
.chip{display:inline-flex;align-items:center;gap:2px;font-size:12px;border:1px solid var(--line);border-radius:999px;padding:0 2px 0 8px;background:var(--accent-soft)}
.chip button{all:unset;cursor:pointer;padding:0 5px;border-radius:999px;color:var(--muted)}
.chip button:hover{color:var(--bad)}
.chip button:focus-visible{outline:2px solid var(--accent)}
.status{margin:0;font-size:13px;color:var(--muted);min-height:1.5em}
.status.err{color:var(--bad)}
@media (max-width:720px){.hide{display:none}}
@media (prefers-reduced-motion:no-preference){.bar{transition:width .3s ease-out}}
"""

FONTS = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono&family=IBM+Plex+Sans:wght@400;600&family=IBM+Plex+Serif&display=swap">'
MARKED = '<script src="https://cdnjs.cloudflare.com/ajax/libs/marked/12.0.2/marked.min.js"></script>'


def page(title, body, script=""):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{html.escape(title)}</title>{FONTS}<style>{CSS}</style></head><body><div class="wrap">{body}</div>{script}</body></html>')


def embed(obj):     # JSON that is safe inside a <script> element
    return json.dumps(obj, default=str).replace("</", "<\\/")


def board_data():
    board, rows, due = P.build()
    extra = {d["pin"]: d for d in board["deals"]}
    for r in rows:      # this page stays on this computer, so it also shows your notes and the command for the next step
        d = extra[r["pin"]]
        r.update(note=d.get("note") or "", reason=d.get("reason") or "", cmd=d.get("cmd") or "", rubric=d.get("rubric") or "", tag_list=d["tags"])
    return dict(made=board["made"], rows=rows, due=due, stages=P.STAGES + P.SIDE,
                buckets=[[label, desc] for label, desc in P.BUCKETS.values()], tags=list(P.TAGS.values()))


def board_page():
    data = board_data()
    body = """
<header style="display:grid;gap:8px">
  <h1>Deal pipeline</h1>
  <p class="lede"><b id="s-active">—</b> deals in play, <b id="s-later">—</b> of them at the offer stage or past it, and <b id="s-due">—</b> items due in the next 7 days.</p>
  <p class="meta"><span>Rebuilt from the deal records in data/hub/pipeline on <span id="s-made">—</span>.</span>
    <button class="btn" type="button" onclick="location.reload()">Rebuild</button></p>
</header>
<div class="grid">
  <section class="card" id="stages">
    <h2>Where the deals are</h2>
    <p class="note">From lead to owned in the order a deal moves; watch, not interested and lost sit below the line. Pick a stage to list its deals.</p>
    <div id="funnel" style="display:grid;gap:2px"></div>
  </section>
  <section class="card" id="due">
    <h2>Due in the next 7 days</h2>
    <p class="note">Contract deadlines, due-diligence items, tasks and follow-ups, earliest first.</p>
    <p class="empty" id="due-empty" hidden>Nothing is due in the next 7 days.</p>
    <ul class="due" id="due-list"></ul>
  </section>
</div>
<section class="card" id="deals">
  <h2>Every deal</h2>
  <p class="note">Ceiling is the most you can pay in cash (offer A): the lower of the 70% rule and the profit bar. Market value is the middle
  of the screen's estimate, the comps and the Zestimate. Grade: <b>A</b> the cash offer reaches 85% of market value, <b>B</b> offer B or C does,
  <b>C</b> the best offer reaches 70%, <b>D</b> below that or a hard stop; one letter off when the values disagree. Auto is the rubric's grade;
  pick a letter to set your own. Buckets are your sorting: <b>Close</b> work it to a signed deal, <b>Review</b> needs your look, <b>On hold</b>
  parked. Changes save to the deal record at once.</p>
  <div class="tools">
    <input id="q" type="search" placeholder="Search address, plan, next step, tag or note" aria-label="Search deals">
    <select id="stage" aria-label="Stage"></select>
    <select id="bucket" aria-label="Bucket"></select>
    <select id="grade" aria-label="Grade"></select>
    <select id="tag" aria-label="Tag"></select>
  </div>
  <p class="status" id="status" role="status" aria-live="polite"></p>
  <div class="scroll">
    <table>
      <thead><tr>
        <th class="num">#</th>
        <th><button type="button" data-sort="address">Lot</button></th>
        <th aria-sort="ascending"><button type="button" data-sort="stage_order">Stage</button></th>
        <th><button type="button" data-sort="grade">Grade</button></th>
        <th><button type="button" data-sort="bucket">Bucket</button></th>
        <th class="hide"><button type="button" data-sort="call">Screen call</button></th>
        <th class="hide">Plan</th>
        <th class="num"><button type="button" data-sort="ceiling">Ceiling</button></th>
        <th class="num hide"><button type="button" data-sort="market">Market value</button></th>
        <th>Next step</th>
        <th class="num"><button type="button" data-sort="next_due">Due</button></th>
        <th class="hide">Tags, flags and note</th>
      </tr></thead>
      <tbody id="rows"></tbody>
    </table>
  </div>
  <p class="empty" id="none" hidden>No deals match the search and filters.</p>
</section>
<p class="note">Grade, bucket and tags save from this list. Change anything else with <code>python -m hub.pipeline</code> (decide, stage, task, done,
doc, import), then press Rebuild. Listening on this computer only; nothing on this page is uploaded.</p>
"""
    script = f"""<script>
const D = {embed(data)};
const S = {{stage: '', bucket: '', grade: '', tag: '', q: '', sort: 'stage_order', dir: 1}};
try {{ Object.assign(S, JSON.parse(localStorage.getItem('deal-board-view') || '{{}}')); }} catch (e) {{}}     // this browser's last filters
const keep = () => {{ try {{ localStorage.setItem('deal-board-view', JSON.stringify(S)); }} catch (e) {{}} }};
const money = (v) => v ? '$' + Math.round(v).toLocaleString('en-US') : '';
const day = (s) => s ? new Date(String(s).slice(0, 10) + 'T00:00:00Z').toLocaleDateString('en-US', {{month: 'short', day: 'numeric', timeZone: 'UTC'}}) : '';
const rank = (r) => r.stage_order <= 7 ? 7 - r.stage_order : r.stage_order;
const pill = (s) => ['offer', 'negotiating', 'under contract', 'closing', 'owned'].includes(s) ? 'go' : s === 'watch' ? 'wait' : ['not interested', 'lost'].includes(s) ? 'out' : '';
const el = (tag, cls, text) => {{ const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }};
const counts = D.stages.map((stage, i) => ({{stage, n: D.rows.filter((r) => r.stage === stage).length, side: i > 7}}));

document.getElementById('s-active').textContent = D.rows.filter((r) => !['owned', 'watch', 'not interested', 'lost'].includes(r.stage)).length;
document.getElementById('s-later').textContent = D.rows.filter((r) => ['offer', 'negotiating', 'under contract', 'closing'].includes(r.stage)).length;
document.getElementById('s-due').textContent = D.due.length;
document.getElementById('s-made').textContent = day(D.made);

function funnel() {{
  const box = document.getElementById('funnel'); const max = Math.max(1, ...counts.map((c) => c.n)); const kids = [];
  counts.forEach((c, i) => {{
    if (c.side && !counts[i - 1].side) kids.push(el('div', 'sep'));
    const b = el('button', 'frow'); b.type = 'button'; b.setAttribute('aria-pressed', String(S.stage === c.stage));
    const track = el('span', 'track'); const bar = el('span', 'bar' + (c.side ? ' side' : '')); bar.style.display = 'block'; bar.style.width = (100 * c.n / max) + '%';
    track.append(bar); b.append(el('span', '', c.stage), track, el('span', 'n', c.n));
    b.addEventListener('click', () => {{ S.stage = S.stage === c.stage ? '' : c.stage; draw(); }});
    kids.push(b);
  }});
  box.replaceChildren(...kids);
}}

function pick(id, all, opts, none) {{     // a filter: every option with its count; '-' is "no value"
  const sel = document.getElementById(id); const n = (f) => D.rows.filter(f).length;
  const list = [new Option(all + ' (' + D.rows.length + ')', '')];
  opts.forEach(([label, value, f]) => {{ const c = n(f); if (c || S[id] === value) list.push(new Option(label + ' (' + c + ')', value)); }});
  if (none) list.push(new Option(none[0] + ' (' + n(none[1]) + ')', '-'));
  sel.replaceChildren(...list); sel.value = S[id];
}}

function pickers() {{
  pick('stage', 'All stages', D.stages.map((s) => [s, s, (r) => r.stage === s]));
  pick('bucket', 'All buckets', D.buckets.map(([b]) => [b, b, (r) => r.bucket === b]), ['No bucket', (r) => !r.bucket]);
  pick('grade', 'All grades', ['A', 'B', 'C', 'D'].map((g) => ['Grade ' + g, g, (r) => r.grade === g]), ['Not graded', (r) => !r.grade]);
  pick('tag', 'All tags', D.tags.map((t) => [t, t, (r) => r.tag_list.includes(t)]), ['No tags', (r) => !r.tag_list.length]);
}}

const match = (want, have) => !want || (want === '-' ? !have : have === want);
const shown = (r) => match(S.stage, r.stage) && match(S.bucket, r.bucket) && match(S.grade, r.grade)
  && (!S.tag || (S.tag === '-' ? !r.tag_list.length : r.tag_list.includes(S.tag)));

function say(text, bad) {{ const s = document.getElementById('status'); s.textContent = text; s.classList.toggle('err', !!bad); }}

async function save(r, change) {{     // grade, bucket or tags: written to the deal record by the server, which sends the row back
  say('Saving ' + r.address + '…');
  try {{
    const res = await fetch('/api/mark', {{method: 'POST', headers: {{'Content-Type': 'application/json'}}, body: JSON.stringify(Object.assign({{pin: r.pin}}, change))}});
    const j = await res.json(); if (!res.ok) throw new Error(j.error || res.statusText);
    Object.assign(r, j.row); say('Saved ' + r.address + '.');
  }} catch (e) {{ say('Not saved: ' + e.message, true); }}
  draw();
}}

function gradeCell(r) {{
  const box = document.createDocumentFragment(); const s = el('select', 'mini' + (r.grade_by === 'you' ? ' mine' : ''));
  s.setAttribute('aria-label', 'Grade for ' + r.address);
  s.append(new Option('Auto' + (r.rubric ? ': ' + r.rubric : ''), 'auto'), ...['A', 'B', 'C', 'D'].map((g) => new Option(g + (r.grade_by === 'you' && r.rubric && r.rubric !== g ? ' (rubric ' + r.rubric + ')' : ''), g)));
  s.value = r.grade_by === 'you' ? r.grade : 'auto';
  s.addEventListener('change', () => save(r, {{grade: s.value}}));
  if (r.grade) box.append(el('span', 'g g-' + r.grade, r.grade));
  box.append(s);
  if (r.grade_why) {{ const w = el('span', 'sub why', r.grade_why); w.title = r.grade_why; box.append(w); }}
  return box;
}}

function bucketCell(r) {{
  const s = el('select', 'mini' + (r.bucket ? ' mine' : '')); s.setAttribute('aria-label', 'Bucket for ' + r.address);
  s.append(new Option('—', ''), ...D.buckets.map(([b, why]) => {{ const o = new Option(b, b); o.title = why; return o; }}));
  s.value = r.bucket || ''; s.addEventListener('change', () => save(r, {{bucket: s.value || 'none'}}));
  return s;
}}

function tagCell(r) {{
  const box = el('div', 'tags');
  r.tag_list.forEach((t) => {{
    const chip = el('span', 'chip', t); const x = el('button', '', '×'); x.type = 'button'; x.setAttribute('aria-label', 'Remove tag ' + t);
    x.addEventListener('click', () => save(r, {{drop: [t]}})); chip.append(x); box.append(chip);
  }});
  const add = el('select', 'mini'); add.setAttribute('aria-label', 'Add a tag to ' + r.address);
  add.append(new Option('+ tag', ''), ...D.tags.filter((t) => !r.tag_list.includes(t)).map((t) => new Option(t, t)));
  add.addEventListener('change', () => {{ if (add.value) save(r, {{add: [add.value]}}); }});
  box.append(add); return box;
}}

function dueList() {{
  document.getElementById('due-empty').hidden = D.due.length > 0;
  document.getElementById('due-list').replaceChildren(...D.due.map((t) => {{
    const li = el('li'); const tm = el('time', '', day(t.due)); const w = el('span');
    const a = el('a', '', t.address); a.href = '/deal/' + encodeURIComponent(t.pin); w.append(a, document.createTextNode(': ' + t.item));
    li.append(tm, w); return li;
  }}));
}}

function rows() {{
  const q = S.q.trim().toLowerCase(); const val = (r) => S.sort === 'stage_order' ? rank(r) : r[S.sort];
  const list = D.rows.filter((r) => shown(r)
      && (!q || [r.address, r.city, r.pin, r.plan, r.call, r.next_step, r.flags, r.note, r.tags, r.bucket].join(' ').toLowerCase().includes(q)))
    .sort((a, b) => {{ const x = val(a), y = val(b); if (x == null || x === '') return 1; if (y == null || y === '') return -1;
      return S.dir * (typeof x === 'number' ? x - y : String(x).localeCompare(String(y))); }});
  document.getElementById('none').hidden = list.length > 0;
  document.getElementById('rows').replaceChildren(...list.map((r, i) => {{
    const tr = el('tr'); const td = (cls, text) => {{ const c = el('td', cls, text); tr.append(c); return c; }};
    td('num idx', String(i + 1));
    const lot = td(); const a = el('a', '', r.address); a.href = '/deal/' + encodeURIComponent(r.pin);
    const ax = el('a', '', 'Assessor'); ax.href = 'https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr=' + encodeURIComponent(r.pin); ax.target = '_blank'; ax.rel = 'noopener';
    const sub = el('span', 'sub', r.pin + ' · '); sub.append(ax); lot.append(a, sub);
    td().append(el('span', 'pill ' + pill(r.stage), r.stage));
    td('grade').append(gradeCell(r)); td().append(bucketCell(r));
    td('hide', r.call); td('hide', r.plan);
    td('num', money(r.ceiling)); td('num hide', money(r.market));
    const st = td('step', r.next_step); if (r.cmd) st.append(el('br'), el('code', '', r.cmd));
    td('num', day(r.next_due));
    const f = td('hide'); f.append(tagCell(r));
    if (r.flags) f.append(el('span', 'flag', r.flags)); if (r.note) f.append(el('span', 'sub', r.note)); if (r.reason) f.append(el('span', 'sub', 'Reason: ' + r.reason));
    return tr;
  }}));
}}

function sortMark() {{
  document.querySelectorAll('th[aria-sort]').forEach((th) => th.removeAttribute('aria-sort'));
  const b = document.querySelector('th [data-sort="' + S.sort + '"]'); if (b) b.closest('th').setAttribute('aria-sort', S.dir > 0 ? 'ascending' : 'descending');
}}

function draw() {{ funnel(); pickers(); rows(); keep(); }}
document.getElementById('q').value = S.q;
document.getElementById('q').addEventListener('input', (e) => {{ S.q = e.target.value; rows(); keep(); }});
['stage', 'bucket', 'grade', 'tag'].forEach((id) => document.getElementById(id).addEventListener('change', (e) => {{ S[id] = e.target.value; draw(); }}));
document.querySelectorAll('th [data-sort]').forEach((b) => b.addEventListener('click', () => {{
  const k = b.dataset.sort; S.dir = S.sort === k ? -S.dir : 1; S.sort = k; sortMark(); rows(); keep();
}}));
sortMark(); dueList(); draw();
</script>"""
    return page("Deal Pipeline", body, script)


def md_page(title, back, md, links="", after=""):
    body = (f'<p class="meta"><a href="{back[0]}">{html.escape(back[1])}</a></p>{links}'
            f'<article class="card md" id="md"><pre>{html.escape(md)}</pre></article>')
    script = (MARKED + f"<script>const M = {embed(md)}; if (window.marked) document.getElementById('md').innerHTML = marked.parse(M);"
              " document.querySelectorAll('#md a[href^=\"http\"]').forEach((a) => { a.target = '_blank'; a.rel = 'noopener'; });" + after + "</script>")
    return page(title, body, script)


def deal_page(pin):
    r = P.get(pin)
    have = P.outputs(pin)
    links = ('<nav class="docs" aria-label="Documents">' + "".join(
        f'<a href="/doc/{html.escape(v["path"])}">{html.escape(k)} · {v["date"]}</a>' for k, v in have.items())
             + (f'<a href="/map/{pin}">comps map</a>' if "comps" in have else "") + "</nav>") if have else ""
    return md_page(f"{r['address'] or pin} · Deal Pipeline", ("/", "All deals"), P.show(r), links)


def doc_page(rel):
    f = os.path.realpath(os.path.join(ROOT, rel))
    if not (f.startswith(os.path.join(ROOT, "hub") + os.sep) and f.endswith(".md") and os.path.isfile(f)):     # hub documents only
        raise FileNotFoundError(rel)
    pin = os.path.basename(f)[:10]
    back = (f"/deal/{pin}", "Back to the deal") if pin.isdigit() else ("/", "All deals")
    nav, after = comps_links(pin) if os.path.dirname(f) == os.path.join(ROOT, "hub", "comps") else ("", "")
    return md_page(f"{os.path.basename(f)} · Deal Pipeline", back, open(f, encoding="utf-8").read(), nav, after)


# ---------- comps on a map ----------
LEAFLET = ('<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.css">'
           '<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.js"></script>')
MAP_CSS = """<style>
#map{height:min(70vh,640px);border-radius:8px;border:1px solid var(--line)}
.chips{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.chipbtn{font:inherit;font-size:13px;border:1px solid var(--line);background:var(--panel);color:var(--fg);border-radius:999px;padding:3px 10px;cursor:pointer;display:inline-flex;gap:6px;align-items:center}
.chipbtn[aria-pressed=true]{border-color:var(--accent);background:var(--accent-soft);font-weight:600}
.chips label{font-size:13px;display:inline-flex;gap:6px;align-items:center;margin-left:8px}
.sw{width:10px;height:10px;border-radius:50%;display:inline-block}
.pinicon{background:none;border:none}
.cm-n{display:grid;place-items:center;width:24px;height:24px;border-radius:50%;color:#fff;font:600 12px/1 var(--sans);border:2px solid #fff;box-shadow:0 1px 3px rgba(0,0,0,.45)}
.cm-n.sm{width:20px;height:20px;font-size:11px;border-width:1px;box-shadow:none}
.cm-x{display:grid;place-items:center;width:20px;height:20px;background:#fff;font:600 10px/1 var(--sans);border:2px solid;box-shadow:0 1px 2px rgba(0,0,0,.35)}
.cm-x.l{border-radius:3px}.cm-x.r{border-radius:50%}
.cm-s{display:grid;place-items:center;width:30px;height:30px;border-radius:50%;background:#111;color:#ffd84d;font-size:17px;border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.5)}
.ringlab{display:inline-block;padding:0 4px;border-radius:4px;background:rgba(255,255,255,.85);color:#334155;font:600 11px/16px var(--sans);white-space:nowrap}
.leaflet-popup-content-wrapper,.leaflet-popup-tip{background:var(--panel);color:var(--fg)}
.leaflet-popup-content{font:13px/1.45 var(--sans);margin:10px 12px}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .leaflet-tile-pane{filter:invert(1) hue-rotate(180deg) brightness(.9) contrast(.9)}}
:root[data-theme="dark"] .leaflet-tile-pane{filter:invert(1) hue-rotate(180deg) brightness(.9) contrast(.9)}
.spread{margin:0;padding-left:18px;font-size:13px;color:var(--muted)}
.tablewrap{overflow-x:auto}
table.cm{width:100%;border-collapse:collapse;font-size:13px}
table.cm th{text-align:left;color:var(--muted);font-weight:600;padding:6px 8px;border-bottom:1px solid var(--line);white-space:nowrap}
table.cm th.num{text-align:right}
table.cm tbody tr{cursor:pointer}table.cm tbody tr:hover{background:var(--accent-soft)}
</style>"""
MAP_JS = r"""
const COLORS = {asis: '#2563eb', renovated: '#15803d', new_house: '#7c3aed', townhome: '#c2410c', cottage: '#0e7490', land: '#a16207'};
const RINGS = [0.25, 0.5, 1, 1.5, 2, 3]; const SAME = 0.01, GROUP = 0.03;      // miles: the same site; close enough to share one marker (about 160 ft)
const mi = (a, b) => { const r = Math.PI / 180, h = Math.sin((b[0] - a[0]) * r / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin((b[1] - a[1]) * r / 2) ** 2; return 7917.6 * Math.asin(Math.sqrt(h)); };
const f2 = (v) => v.toFixed(2);
const money = (v) => v == null ? '' : '$' + Math.round(v).toLocaleString('en-US');
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const S = [D.lat, D.lng];
const map = L.map('map');
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
L.control.scale({metric: false}).addTo(map);
const icon = (html, size) => L.divIcon({className: 'pinicon', html, iconSize: [size, size], iconAnchor: [size / 2, size / 2], popupAnchor: [0, -size / 2]});
L.marker(S, {icon: icon('<span class="cm-s" title="Subject">&#9733;</span>', 30), zIndexOffset: 1000}).bindPopup('<b>Subject</b><br>' + esc(D.address)).addTo(map);
const rings = L.layerGroup().addTo(map); const groups = {}; const markers = {}; let line = null; let labs = [];
function ringLabels() {        // a label shows when its ring is 40 px out and 50 px past the last label shown
  const o = map.latLngToContainerPoint(S); let last = -99;
  labs.forEach(({m, d}) => { const r = o.distanceTo(map.latLngToContainerPoint([S[0] + d / 69.05, S[1]])); const ok = r >= 40 && r - last >= 50; m.setOpacity(ok ? 1 : 0); if (ok) last = r; });
}
map.on('zoomend', ringLabels);
const on = new Set(D.start ? [D.start] : D.cats.map((c) => c.key)); let extras = true;
const link = (r) => r.link ? `<a href="${esc(r.link)}" target="_blank" rel="noopener">${esc(r.addr)}</a>` : esc(r.addr);
D.cats.forEach((c) => {
  const col = COLORS[c.key] || '#475569'; const g = L.layerGroup(); const x = L.layerGroup();
  const spots = [];
  c.sales.forEach((r) => {
    const p = [r.lat, r.lng];
    r.near = c.sales.filter((o) => o !== r).map((o) => ({n: o.n, d: mi(p, [o.lat, o.lng])})).sort((a, b) => a.d - b.d)[0];
    const at = spots.find((t) => mi(t.p, p) < GROUP); if (at) at.rs.push(r); else spots.push({p, rs: [r]});
  });
  spots.forEach(({p, rs}) => {
    const nums = rs.map((r) => r.n).join(', '), w = 14 + 7 * nums.length;
    const one = (r) => `${link(r)}<br>Sold ${esc(r.date)} for ${money(r.price)}` + (r.sf ? ` · ${r.sf.toLocaleString('en-US')} sf` : '')
      + (r.lot && !r.sf ? ` · lot ${r.lot.toLocaleString('en-US')} sf` : '') + (r.adjusted ? `<br>Adjusted to the subject: ${money(r.adjusted)}` : '');
    const others = c.sales.filter((o) => !rs.includes(o)).map((o) => ({n: o.n, d: mi(p, [o.lat, o.lng])})).sort((a, b) => a.d - b.d)[0];
    const m = L.marker(p, {icon: L.divIcon({className: 'pinicon', html: `<span class="cm-n" style="background:${col};width:${w}px;border-radius:12px">${nums}</span>`,
      iconSize: [w, 24], iconAnchor: [w / 2, 12], popupAnchor: [0, -12]})}).bindPopup(
      (rs.length > 1 ? `<b>${esc(c.label)} #${nums}</b>: ${rs.length} sales within 160 ft of each other<br>` + rs.map((r) => `<b>#${r.n}</b> ${one(r)}`).join('<br>')
                     : `<b>${esc(c.label)} #${nums}</b><br>${one(rs[0])}`)
      + `<br>${f2(rs[0].mi)} mi from the subject` + (others ? ` · nearest other comp #${others.n}, ${f2(others.d)} mi` : ''));
    m.on('popupopen', () => { if (line) line.remove(); line = L.polyline([p, S], {color: col, weight: 2, dashArray: '6 6'}).addTo(map); });
    m.on('popupclose', () => { if (line) { line.remove(); line = null; } });
    g.addLayer(m); rs.forEach((r) => { markers[c.key + r.n] = m; });
  });
  c.listings.forEach((r) => x.addLayer(L.marker([r.lat, r.lng], {icon: icon(`<span class="cm-x l" style="border-color:${col};color:${col}">L</span>`, 20)}).bindPopup(
    `<b>${esc(c.label)}: for sale now</b><br>${link(r)}<br>Asking ${money(r.price)}` + (r.sf ? ` · ${r.sf.toLocaleString('en-US')} sf` : '') + `<br>${f2(mi(S, [r.lat, r.lng]))} mi from the subject`)));
  c.rentals.forEach((r) => x.addLayer(L.marker([r.lat, r.lng], {icon: icon(`<span class="cm-x r" style="border-color:${col};color:${col}">R</span>`, 20)}).bindPopup(
    `<b>${esc(c.label)}: for rent</b><br>${link(r)}<br>${money(r.rent)}/mo` + (r.sf ? ` · ${r.sf.toLocaleString('en-US')} sf` : '') + `<br>${f2(mi(S, [r.lat, r.lng]))} mi from the subject`)));
  groups[c.key] = {g, x, col};
});
const chips = document.getElementById('chips');
function chipRow() {
  const all = document.createElement('button'); all.type = 'button'; all.className = 'chipbtn'; all.textContent = 'All categories';
  all.setAttribute('aria-pressed', String(on.size === D.cats.length)); all.onclick = () => { D.cats.forEach((c) => on.add(c.key)); draw(); };
  const btns = D.cats.map((c) => { const b = document.createElement('button'); b.type = 'button'; b.className = 'chipbtn'; b.setAttribute('aria-pressed', String(on.has(c.key)));
    b.innerHTML = `<span class="sw" style="background:${groups[c.key].col}"></span>${esc(c.label)} (${c.sales.length})`;
    b.onclick = () => { if (on.has(c.key) && on.size > 1) on.delete(c.key); else on.add(c.key); draw(); }; return b; });
  const lab = document.createElement('label'); const cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = extras;
  cb.onchange = () => { extras = cb.checked; draw(); }; lab.append(cb, 'For sale now (L) and for rent (R)');
  chips.replaceChildren(all, ...btns, lab);
}
function draw() {
  const pts = [S]; let far = 0; const spread = [];
  D.cats.forEach((c) => {
    const G = groups[c.key], show = on.has(c.key);
    if (show) G.g.addTo(map); else G.g.remove();
    if (show && extras) G.x.addTo(map); else G.x.remove();
    if (!show) return;
    c.sales.forEach((r) => { pts.push([r.lat, r.lng]); far = Math.max(far, r.mi); });
    if (extras) [...c.listings, ...c.rentals].forEach((r) => pts.push([r.lat, r.lng]));
    if (c.sales.length) {
      let w = 0; c.sales.forEach((a) => c.sales.forEach((b) => { w = Math.max(w, mi([a.lat, a.lng], [b.lat, b.lng])); }));
      const ds = c.sales.map((r) => r.mi);
      spread.push(`<b style="color:${G.col}">${esc(c.label)}</b>: ${c.sales.length} sale${c.sales.length > 1 ? 's' : ''}, ${f2(Math.min(...ds))} to ${f2(Math.max(...ds))} mi from the subject; the two farthest apart are ${f2(w)} mi apart`
        + (c.listings.length || c.rentals.length ? `; ${c.listings.length} for sale, ${c.rentals.length} for rent` : ''));
    }
  });
  rings.clearLayers();
  const ringCol = getComputedStyle(document.documentElement).getPropertyValue('--muted').trim() || '#64748b';
  const shown = pts.slice(1), kx = 69.17 * Math.cos(S[0] * Math.PI / 180);
  const dy = shown.reduce((t, q) => t + (q[0] - S[0]) * 69.05, 0), dx = shown.reduce((t, q) => t + (q[1] - S[1]) * kx, 0), len = Math.hypot(dx, dy) || 1;
  const a = Math.atan2(dy, dx) + 0.6, uy = shown.length ? Math.sin(a) : 1, ux = shown.length ? Math.cos(a) : 0;     // beside the comps, not on them
  labs = [];
  RINGS.filter((d, i) => i === 0 || d <= far * 1.15).forEach((d) => {
    rings.addLayer(L.circle(S, {radius: d * 1609.34, color: ringCol, weight: 1.5, opacity: 0.9, dashArray: '6 6', fill: false, interactive: false}));
    const m = L.marker([S[0] + uy * d / 69.05, S[1] + ux * d / kx], {interactive: false,
      icon: L.divIcon({className: 'pinicon', html: `<span class="ringlab">${d} mi</span>`, iconSize: [44, 16], iconAnchor: [22, 8]})});
    rings.addLayer(m); labs.push({m, d});
  });
  map.fitBounds(L.latLngBounds(pts).pad(0.12), {maxZoom: 16}); ringLabels();
  document.getElementById('spread').innerHTML = spread.map((s) => `<li>${s}</li>`).join('');
  const tb = document.getElementById('rows'); tb.replaceChildren();
  D.cats.filter((c) => on.has(c.key)).forEach((c) => c.sales.forEach((r) => {
    const tr = document.createElement('tr');
    tr.innerHTML = `<td><span class="cm-n sm" style="background:${groups[c.key].col}">${r.n}</span></td><td>${esc(c.label)}</td><td>${link(r)}</td><td>${esc(r.date)}</td>`
      + `<td class="num">${money(r.price)}</td><td class="num">${f2(r.mi)}</td><td class="num">${r.near ? (r.near.d < SAME ? 'same site' : f2(r.near.d)) + ' (#' + r.near.n + ')' : ''}</td>`;
    tr.onclick = (e) => { if (e.target.closest('a')) return; const m = markers[c.key + r.n]; map.setView(m.getLatLng(), Math.max(map.getZoom(), 15)); m.openPopup(); };
    tb.append(tr);
  }));
  chipRow();
}
draw();
"""


def comps_file(pin):
    f = os.path.join(HUB, "comps", f"{pin}.json")
    if not (pin.isdigit() and os.path.isfile(f)): raise FileNotFoundError(f"comps for {pin}")
    return json.load(open(f, encoding="utf-8"))


def map_cats(c):
    """the comp categories that can go on a map: each product's sales, and its live listings and rentals"""
    xy = lambda r: r.get("lat") is not None and r.get("lng") is not None
    cats = []
    for g in c["products"]:
        if "error" in g or not g.get("comps"): continue
        cats.append(dict(key=g["product"], label=g["label"],
                         sales=[dict(n=i, addr=r["addr"] or r["pin"], link=r["link"], lat=r["lat"], lng=r["lng"], date=r["date"], price=r["price"], mi=r["mi"],
                                     sf=r.get("sf"), lot=r.get("lot"), adjusted=r.get("adjusted")) for i, r in enumerate(g["comps"], 1) if xy(r)],
                         listings=[dict(addr=r["addr"], link=r.get("link"), lat=r["lat"], lng=r["lng"], price=r.get("price"), sf=r.get("sf"))
                                   for r in (g.get("listings") or {}).get("rows") or [] if xy(r)],
                         rentals=[dict(addr=r["addr"], link=r.get("url"), lat=r["lat"], lng=r["lng"], rent=r.get("rent"), sf=r.get("sf"))
                                  for r in (g.get("rents") or {}).get("rows") or [] if xy(r)]))
    return cats


def map_page(pin, start=None):
    c = comps_file(pin); cats = map_cats(c)
    if c.get("lat") is None or not cats: raise FileNotFoundError(f"no comps with coordinates for {pin}")
    start = start if start in {k["key"] for k in cats} else None
    body = (LEAFLET + MAP_CSS + f'<p class="meta"><a href="/doc/hub/comps/{pin}.md">Back to the comps</a><a href="/deal/{pin}">Back to the deal</a></p>'
            f'<h1>Comps map · {html.escape(c["address"] or pin)}</h1>'
            "<p class=\"lede\">The star is the subject. Each number is the comp's row in its table on the comps page; the dashed rings are "
            "distances from the subject. Click a comp, on the map or in the list, to draw its line to the subject and see the nearest other comp.</p>"
            '<div class="chips" id="chips" role="group" aria-label="Comp categories"></div><ul class="spread" id="spread"></ul><div id="map"></div>'
            '<div class="tablewrap"><table class="cm"><thead><tr><th>#</th><th>Category</th><th>Sale</th><th>Sold</th><th class="num">Price</th>'
            '<th class="num">Mi from subject</th><th class="num">Nearest comp, mi</th></tr></thead><tbody id="rows"></tbody></table></div>')
    data = dict(address=c["address"] or pin, lat=c["lat"], lng=c["lng"], start=start, cats=cats)
    return page(f"Comps map · {c['address'] or pin} · Deal Pipeline", body, f"<script>const D = {embed(data)};{MAP_JS}</script>")


def comps_links(pin):
    """for the comps page: a map link per category, on top and under each category's heading"""
    try: cats = map_cats(comps_file(pin))
    except FileNotFoundError: return "", ""
    if not cats: return "", ""
    nav = ('<nav class="docs" aria-label="Comps on a map">On a map: ' + " · ".join(f'<a href="/map/{pin}?p={k["key"]}">{html.escape(k["label"])}</a>' for k in cats)
           + f' · <a href="/map/{pin}">All categories</a></nav>')
    after = ("const ML = " + embed({k["label"]: f"/map/{pin}?p={k['key']}" for k in cats}) + ";"
             " document.querySelectorAll('#md h2').forEach((h) => { const u = ML[h.textContent.trim()]; if (!u) return;"
             " const p = document.createElement('p'); const a = document.createElement('a'); a.href = u; a.textContent = 'See these comps on a map'; p.append(a); h.after(p); });")
    return nav, after


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        p = unquote(urlparse(self.path).path)
        try:
            if p in ("/", "/index.html"):
                with LOCK: self.reply(board_page())
            elif p.startswith("/deal/"): self.reply(deal_page(p[6:].strip("/")))
            elif p.startswith("/doc/"): self.reply(doc_page(p[5:]))
            elif p.startswith("/map/"): self.reply(map_page(p[5:].strip("/"), parse_qs(urlparse(self.path).query).get("p", [None])[0]))
            elif p == "/board.json":
                with LOCK: self.reply(json.dumps(P.build()[0], default=str), "application/json")
            else: raise FileNotFoundError(p)
        except (FileNotFoundError, SystemExit) as e:
            self.reply(page("Not found · Deal Pipeline", f'<p class="meta"><a href="/">All deals</a></p><p>Nothing here: {html.escape(str(e))}</p>'), code=404)

    def do_POST(self):
        """POST /api/mark {pin, grade?, bucket?, add?, drop?}: the same change as `hub.pipeline mark`, then the deal's new row"""
        fail = lambda code, msg: self.reply(json.dumps({"error": msg}), "application/json", code)
        host, port = self.headers.get("Host", ""), self.server.server_address[1]
        # this page's own requests only: the right host (no DNS rebinding), its own origin, and JSON (a cross-site form cannot send it)
        if (urlparse(self.path).path != "/api/mark" or host not in (f"127.0.0.1:{port}", f"localhost:{port}")
                or self.headers.get("Origin") != f"http://{host}" or self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json"):
            return fail(403, "refused")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= 4096: return fail(413, "too large")
            b = json.loads(self.rfile.read(n))
            pin, add, drop = str(b.get("pin", "")), b.get("add") or [], b.get("drop") or []
            if not re.fullmatch(r"\d{10}", pin): return fail(400, "bad PIN")
            if not all(isinstance(t, str) and t in P.TAGS.values() for t in add) or not all(isinstance(t, str) and len(t) < 80 for t in drop):
                return fail(400, "unknown tag")
            grade, bucket = b.get("grade"), b.get("bucket")
            if not all(v is None or isinstance(v, str) for v in (grade, bucket)): return fail(400, "bad value")
            with LOCK:
                P.mark(P.get(pin), grade, bucket, add, drop)
                row = next(r for r in board_data()["rows"] if r["pin"] == pin)
            self.reply(json.dumps({"row": row}, default=str), "application/json")
        except SystemExit as e: fail(400, str(e))
        except (ValueError, KeyError) as e: fail(400, f"bad request: {e}")

    def reply(self, body, ctype="text/html; charset=utf-8", code=200):
        b = body.encode("utf-8"); self.send_response(code)
        self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(b)

    def log_message(self, *a): pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8770)
    a = ap.parse_args()
    print(f"Deal board at http://127.0.0.1:{a.port}  (this computer only; Ctrl+C stops it)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()

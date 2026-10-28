"""Local deal board: the pipeline in your own browser, rebuilt from the deal records on every page load.

  python -m hub.board_server                 (then open http://127.0.0.1:8770)
  python -m hub.board_server --port 8800
It listens on this computer only (127.0.0.1) and reads data/hub; nothing is uploaded. Each deal opens its record and the hub's documents
for it (screen card, comps, underwriting, offer memo, loan memo, offer package, letter of intent). Unlike the claude.ai board it shows your
notes, since it never leaves this computer. Change deals with the hub.pipeline commands, then reload the page.
"""
import argparse, html, json, os, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # so it also runs as a plain script
from hub import pipeline as P
from hub.config import HUB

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
.md pre{white-space:pre-wrap;font:13px/1.5 var(--mono);background:var(--code);padding:12px;border-radius:6px;overflow-x:auto}
.md code{font-family:var(--mono);font-size:.92em;background:var(--code);padding:1px 4px;border-radius:3px}
.md blockquote{margin:8px 0;padding:6px 12px;border-left:3px solid var(--warn);color:var(--fg);background:var(--accent-soft)}
.docs{display:flex;flex-wrap:wrap;gap:8px}
.docs a{font-size:13px;border:1px solid var(--line);border-radius:999px;padding:3px 10px;text-decoration:none;background:var(--panel)}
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


def board_page():
    board, rows, due = P.build()
    extra = {d["pin"]: d for d in board["deals"]}
    for r in rows:      # this page stays on this computer, so it also shows your notes and the command for the next step
        d = extra[r["pin"]]
        r.update(note=d.get("note") or "", reason=d.get("reason") or "", cmd=d.get("cmd") or "")
    data = dict(made=board["made"], rows=rows, due=due, stages=P.STAGES + P.SIDE)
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
  <p class="note">Ceiling is the most you can pay: the lower of the 70% rule and the profit bar. Net is your profit at that price. Flags are the
  screen's warnings. Open a lot for its record and documents; sort by a column heading.</p>
  <div class="tools">
    <input id="q" type="search" placeholder="Search address, plan, next step or note" aria-label="Search deals">
    <select id="stage" aria-label="Stage"></select>
  </div>
  <div class="scroll">
    <table>
      <thead><tr>
        <th><button type="button" data-sort="address">Lot</button></th>
        <th aria-sort="ascending"><button type="button" data-sort="stage_order">Stage</button></th>
        <th class="hide"><button type="button" data-sort="call">Screen call</button></th>
        <th class="hide"><button type="button" data-sort="grade">Grade</button></th>
        <th class="hide">Plan</th>
        <th class="num"><button type="button" data-sort="ceiling">Ceiling</button></th>
        <th class="num hide"><button type="button" data-sort="net">Net</button></th>
        <th>Next step</th>
        <th class="num"><button type="button" data-sort="next_due">Due</button></th>
        <th class="hide">Flags and note</th>
      </tr></thead>
      <tbody id="rows"></tbody>
    </table>
  </div>
  <p class="empty" id="none" hidden>No deals match the search or stage.</p>
</section>
<p class="note">Change a deal with <code>python -m hub.pipeline</code> (decide, stage, task, done, doc, import), then press Rebuild.
Listening on this computer only; nothing on this page is uploaded.</p>
"""
    script = f"""<script>
const D = {embed(data)};
const S = {{stage: '', q: '', sort: 'stage_order', dir: 1}};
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

function stagePick() {{
  const sel = document.getElementById('stage');
  sel.replaceChildren(new Option('All stages (' + D.rows.length + ')', ''), ...counts.filter((c) => c.n).map((c) => new Option(c.stage + ' (' + c.n + ')', c.stage)));
  sel.value = S.stage;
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
  const list = D.rows.filter((r) => (!S.stage || r.stage === S.stage)
      && (!q || [r.address, r.city, r.pin, r.plan, r.call, r.next_step, r.flags, r.note, r.tags].join(' ').toLowerCase().includes(q)))
    .sort((a, b) => {{ const x = val(a), y = val(b); if (x == null || x === '') return 1; if (y == null || y === '') return -1;
      return S.dir * (typeof x === 'number' ? x - y : String(x).localeCompare(String(y))); }});
  document.getElementById('none').hidden = list.length > 0;
  document.getElementById('rows').replaceChildren(...list.map((r) => {{
    const tr = el('tr'); const td = (cls, text) => {{ const c = el('td', cls, text); tr.append(c); return c; }};
    const lot = td(); const a = el('a', '', r.address); a.href = '/deal/' + encodeURIComponent(r.pin);
    const ax = el('a', '', 'Assessor'); ax.href = 'https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr=' + encodeURIComponent(r.pin); ax.target = '_blank'; ax.rel = 'noopener';
    const sub = el('span', 'sub', r.pin + ' · '); sub.append(ax); lot.append(a, sub);
    td().append(el('span', 'pill ' + pill(r.stage), r.stage));
    td('hide', r.call); td('hide', r.grade); td('hide', r.plan);
    td('num', money(r.ceiling)); td('num hide', money(r.net));
    const st = td('step', r.next_step); if (r.cmd) st.append(el('br'), el('code', '', r.cmd));
    td('num', day(r.next_due));
    const f = td('hide'); if (r.flags) f.append(el('span', 'flag', r.flags)); if (r.note) f.append(el('span', 'sub', r.note)); if (r.reason) f.append(el('span', 'sub', 'Reason: ' + r.reason));
    return tr;
  }}));
}}

function draw() {{ funnel(); stagePick(); rows(); }}
document.getElementById('q').addEventListener('input', (e) => {{ S.q = e.target.value; rows(); }});
document.getElementById('stage').addEventListener('change', (e) => {{ S.stage = e.target.value; draw(); }});
document.querySelectorAll('th [data-sort]').forEach((b) => b.addEventListener('click', () => {{
  const k = b.dataset.sort; S.dir = S.sort === k ? -S.dir : 1; S.sort = k;
  document.querySelectorAll('th[aria-sort]').forEach((th) => th.removeAttribute('aria-sort'));
  b.closest('th').setAttribute('aria-sort', S.dir > 0 ? 'ascending' : 'descending'); rows();
}}));
dueList(); draw();
</script>"""
    return page("Deal Pipeline", body, script)


def md_page(title, back, md, links=""):
    body = (f'<p class="meta"><a href="{back[0]}">{html.escape(back[1])}</a></p>{links}'
            f'<article class="card md" id="md"><pre>{html.escape(md)}</pre></article>')
    script = (MARKED + f"<script>const M = {embed(md)}; if (window.marked) document.getElementById('md').innerHTML = marked.parse(M);"
              " document.querySelectorAll('#md a[href^=\"http\"]').forEach((a) => { a.target = '_blank'; a.rel = 'noopener'; });</script>")
    return page(title, body, script)


def deal_page(pin):
    r = P.get(pin)
    have = P.outputs(pin)
    links = '<nav class="docs" aria-label="Documents">' + "".join(
        f'<a href="/doc/{html.escape(v["path"])}">{html.escape(k)} · {v["date"]}</a>' for k, v in have.items()) + "</nav>" if have else ""
    return md_page(f"{r['address'] or pin} · Deal Pipeline", ("/", "All deals"), P.show(r), links)


def doc_page(rel):
    f = os.path.realpath(os.path.join(ROOT, rel))
    if not (f.startswith(os.path.join(ROOT, "hub") + os.sep) and f.endswith(".md") and os.path.isfile(f)):     # hub documents only
        raise FileNotFoundError(rel)
    pin = os.path.basename(f)[:10]
    back = (f"/deal/{pin}", "Back to the deal") if pin.isdigit() else ("/", "All deals")
    return md_page(f"{os.path.basename(f)} · Deal Pipeline", back, open(f, encoding="utf-8").read())


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        p = unquote(urlparse(self.path).path)
        try:
            if p in ("/", "/index.html"): self.reply(board_page())
            elif p.startswith("/deal/"): self.reply(deal_page(p[6:].strip("/")))
            elif p.startswith("/doc/"): self.reply(doc_page(p[5:]))
            elif p == "/board.json": self.reply(json.dumps(P.build()[0], default=str), "application/json")
            else: raise FileNotFoundError(p)
        except (FileNotFoundError, SystemExit) as e:
            self.reply(page("Not found · Deal Pipeline", f'<p class="meta"><a href="/">All deals</a></p><p>Nothing here: {html.escape(str(e))}</p>'), code=404)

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

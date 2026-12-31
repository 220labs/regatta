#!/usr/bin/env bash
# helm-ui S9 (docs/helm-board-ux-2026-10-26.md): the Course page's refresh to the helm council's course.html — the
# contents column (every section in order, each decision under its section, a toggle when narrow, none when framed),
# the decisions as buoys on the strip's course line, the intro as one line and a `?` sheet, Status and Verdict as
# their own rows, a local file link through serve's editor route or GitHub, the figure at the column's width.
# Static cases everywhere; in headless Chrome (a Mac, as decision.sh's): G7 — every decision reached from the first
# screen — at 1440, 720 and in a true 390 frame, both themes, with the text's contrast read off the page. Scratch paths only.
#   bash modules/keel/tests/course.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
T=${KEEP_T:-$(mktemp -d)}; [ -n "${KEEP_T:-}" ] || trap 'rm -rf "$T"' EXIT
. "$(dirname "$0")/config.sh"; keel_config "$T/config"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
export MEMO_STATE_DIR="$T/state" KEEL_CACHE_DIR="$T/keel-cache" KEEL_MERMAID_FETCH=0 MEMO_SHEEP_BIN="" MEMO_SHEEP_STATE="$T/sheep"
unset KEEL_UI_DIR
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

D="$T/repo/docs"; mkdir -p "$D/notes"; git -C "$T/repo" init -q -b main; printf -- '- physical: none\n' > "$T/repo/AGENTS.md"
mkdir -p "$D/doc"; D="$(cd "$D" && pwd -P)"   # the real path: a page names files by it (/private/var on a Mac's temp folder)
printf 'a\n' > "$D/notes/a.md"
printf '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100" width="200" height="100"><rect width="200" height="100" fill="#3a68cc"/></svg>\n' > "$D/doc/fig.svg"
printf '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 600" width="200" height="600"><rect width="200" height="600" fill="#3a68cc"/></svg>\n' > "$D/doc/tall.svg"
cat > "$D/doc.md" <<EOF
# A sample design (design, 2026-11-03)

Written by \`architect\` (Fable 5.1, \`high\`) on 2026-11-03 for the suite.

Status: proposed — 0 of 3 decisions answered · handed over 2026-11-03
Verdict: evolved — the receipt was right

## Summary — what this proposes

The drainer runs on any host. See [the note]($D/notes/a.md#L1), [its sibling](notes/a.md), [nothing](/no/such/file.md), [a site](www.example.com) and ![an image](notes/a.md).

![A wide figure](doc/fig.svg)

![A tall figure](doc/tall.svg)

## The drainer — who applies a row

- **D1 — Where the drainer runs**
  - A — on every host that runs the queue's sweep
  - B — on the host that holds the worktree

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

- **D2 — How long a row may wait**
  - A — ten minutes
  - B — an hour

  Reversible: no

  ➤ Recommended: B

  ➤ Answer:

## The old file

- **D3 — The old answers file**
  - A — keep it
  - B — delete it

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Risks

None.

## Open feedback
EOF
"$B/keel" build "$D/doc.md" -o "$T/built.html" > /dev/null 2>"$T/build.err"; check "$?" "0" "the page builds"
# page.html: memo serve's page (a `post` address), the one read in VS Code on this Mac; sheep.html: the internet page
python3 - "$B/keel" "$D/doc.md" "$T/sheep.html" "$T/page.html" "$T/opens.json" "$T/course.js" "$T/sheep-long.html" <<'PY'
import json, sys
from importlib.machinery import SourceFileLoader as L
from pathlib import Path
m = L("m", sys.argv[1]).load_module()
doc = Path(sys.argv[2])
meta = {"rel": "docs/doc.md", "sha": "abcdef0", "branch": "claude/x", "doc": sys.argv[2]}
page, _ = m.sheep_page(doc.read_text(), "doc.md", meta)
open(sys.argv[3], "w").write(page)
# a long one: the strip is stuck at the bottom from the first screen, where the corners are judged
long = doc.read_text().replace("## Risks", "".join("A paragraph of the risks, long enough to fill a line or two of the column. " * 4 + "\n\n"
                                                   for _ in range(30)) + "## Risks")
open(sys.argv[7], "w").write(m.sheep_page(long, "doc.md", meta)[0])
page, ctx = m.render_form(doc.read_text(), doc.name, post="/x/answers", figs=m.figs_on_disk(doc), doc=doc)
open(sys.argv[4], "w").write(page)
json.dump(ctx["local_opens"], open(sys.argv[5], "w"))
open(sys.argv[6], "w").write(m.COURSE_JS)
PY

echo "the save strip (keel-bottom-bar): the helm council's on every page keel draws, the old bottom bar gone"
check "$(cat "$T/built.html" "$T/page.html" "$T/sheep.html" | grep -cE '(^|[^[:alnum:]_#-])\.bar([^[:alnum:]_-]|$)|class="bar"|button\.(primary|secondary)')" "0" \
  "keel build's page, memo serve's and the spacesheep page draw no old bar and carry none of its rules"
lacks "$B/keel" "LOCAL_BAR_CSS" "…and keel holds no copy of the old bar's CSS"
check "$(python3 - "$T/built.html" "$T/page.html" "$T/sheep.html" <<'PY'
import sys
for f in sys.argv[1:]:
    h = open(f).read()
    bar = h[h.index('<div class="cwrap kbar" id="kbar">'):h.index("<script>window.MEMO")]
    ids = [i for i in "savebar takeall prev next count stwrap state state-word status copy save".split() if 'id="%s"' % i not in bar]
    print(h.count('class="savebar on" id="savebar"'), ids or "all ids", 'class="btn primary" id="save"' in bar, end="; ")
PY
)" "1 all ids True; 1 all ids True; 1 all ids True; " "…each the one strip, holding Save, Copy, ↑ ↓, the count, the state pill and its pop-up by the ids the script reads"
has "$T/page.html" 'class="btn" id="acceptall"' "…Accept all in it beside Copy"
has "$T/sheep.html" '@media (max-width:760px){:root:root{--kbar-l:var(--cw-l);--kbar-r:max(84px,var(--cw-r));--kbar-lift:80px}}' \
  "the spacesheep page lifts the strip above the corner buttons where the width cannot hold both"
lacks "$T/page.html" '--kbar-lift:80px' "…memo serve's page, with no viewer buttons, leaves it at the bottom"

echo "the contents, the strip, the head"
py() { python3 - "$@"; }
check "$(py "$T/page.html" <<'PY'
import re, sys
h = open(sys.argv[1]).read()
nav = h[h.index('<nav class="toc"'):h.index("</nav>")]
print(" ".join(re.findall(r'href="#([^"]+)"', nav)))
PY
)" "s-summary s-the-drainer card-D1 card-D2 s-the-old-file card-D3 s-risks card-feedback" \
  "every section in the doc's order, the Summary first, each decision under its section, Open feedback last"
check "$(py "$T/page.html" <<'PY'
import re, sys
h = open(sys.argv[1]).read()
print(h.count('class="sbuoy"'), " ".join(re.findall(r'class="sbuoy"[^>]*href="#(card-D\d)"', h)),
      " ".join(re.findall(r'data-sb="(D\d)" data-tier="(\w+)"', h)[k][1] for k in range(3)))
PY
)" "3 card-D1 card-D2 card-D3 safe irreversible held" "the strip: one buoy per decision, each a link to its card, its tier for the drawing (a deletion held)"
has "$T/page.html" '<h2 id="s-summary" data-at="7" data-q="## Summary — what this proposes">Summary<span class="h2s"> — what this proposes</span></h2>' \
  "a section's heading carries its id, its anchor and its subtitle in grey"
check "$(py "$T/page.html" <<'PY'
import re, sys
h = open(sys.argv[1]).read()
dl = re.search(r'<dl class="rows">(.*?)</dl>', h).group(1)
print(" ".join(re.findall(r"<dt>(\w+)</dt>", dl)), "Verdict:" in re.sub(r"<dl.*?</dl>", "", h[h.index("<main"):], flags=re.S))
PY
)" "Status Verdict False" "Status and Verdict: their own rows, never one run-on paragraph"
has "$T/page.html" '<dd><span class="t-wait">proposed</span> — 0 of 3 decisions answered' "…the Status word in its state's tone, as the prototype's rows"
has "$T/page.html" '<dd><span class="t-ok">evolved</span> — the receipt was right' "…and the Verdict word in its own"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module()
print(m.row_tone("Status", "Proposed — x"), m.row_tone("Status", "accepted — x"), m.row_tone("Gate", "built"), m.row_tone("Verdict", "firm"))' "$B/keel")" \
  '<span class="t-wait">Proposed</span> — x accepted — x built <span class="t-park">firm</span>' "…a word the row does not know, or another row's word, stays plain"
check "$(py "$T/page.html" <<'PY'
import sys
h = open(sys.argv[1]).read()
main = h[h.index("<main"):]
print(main.index('id="dsum"') < main.index("<h2"), main.index("</dl>") < main.index('id="dsum"'), 'class="meta"' in h,
      h.index("One Save covers it all.") > h.index('id="ksheet"'))
PY
)" "True True False True" "the intro is one line under the head, before the first section; what it said is in the ? sheet"
has "$T/built.html" '<b>3</b> decisions · <span id="dsum-open"><b>3</b> open · <a href="#card-D1" data-goq="D1">next open: D1 ↓</a></span>' \
  "…the line: the decisions, what is open, the next open one"
lacks "$T/page.html" "@layer foundation" "the page is built on the foundation's tokens"
if command -v node >/dev/null 2>&1; then
  python3 - "$T/sheep.html" "$T/page.html" > "$T/head-scripts.json" <<'PY'
import json, re, sys
print(json.dumps([re.findall(r"<script>(.*?)</script>", open(p).read().split('<header class="strip', 1)[0], re.S)[-1] for p in sys.argv[1:]]))
PY
  node - "$T/head-scripts.json" > "$T/head.out" <<'JS'
const vm = require('vm'), fs = require('fs');
JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).forEach(function(script){
  var classes = new Set(), root = {classList:{add:function(c){classes.add(c);}}};
  var ctx = {document:{documentElement:root},window:{},location:{search:''},URLSearchParams:URLSearchParams,
             matchMedia:function(){return {matches:false};},localStorage:{getItem:function(){return null;}}};
  vm.runInNewContext(script,ctx);
  console.log(classes.has('sheep'));
});
JS
  check "$(tr '\n' ' ' < "$T/head.out")" "true false " "viewer reserves before the content's first paint, even without a page bridge; none on the local page"
else echo "  skip the pre-paint scripts: no node"; fi
python3 - "$B/keel" > "$T/rows.out" <<'PY'
import re, sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
def page(text):
    lines, items, fb, parts, ctx = m.page_parts(text)
    return "".join(parts), ctx
h, ctx = page("# T\n\nStatus: built — fixed; landed\n2026-11-02 by a typed finish.\nVerdict: evolved\n\nAfter.\n")
print(re.sub(r"<[^>]+>", "", re.search(r'<dd>(.*?)</dd>', h).group(1)), "|", sorted(ctx["anchors"]))
print(m.render_md(["## The ~~old — new~~ road"]), m.render_md(["## Plain — sub"]))
print(m.inline("see ![shot](/no/such/a.png) here"))
print(m.render_form("# T\n\n> Status: superseded\n\n## One\n\nText.\n", "q.md")[0].split("<main", 1)[1].index('id="dsum"') <
      m.render_form("# T\n\n> Status: superseded\n\n## One\n\nText.\n", "q.md")[0].split("<main", 1)[1].index("<blockquote"))
code = 'href="vscode://file/no-such"'
h, ctx = m.render_form("# T\n\n`" + code + "`\n", "q.md", post="/x/answers")
print("<code>" + code + "</code>" in h, ctx["local_opens"] == {})
h = m.render_md(["Status: building — 4 of 12", "Routed: 2026-11-02 · page 03901dc8 · claude/a/2026-11-02-s9", "Approved to build: the owner, 2026-11-02",
                 "Verdict: evolved — holds", "", "After."])
print(" ".join(re.findall(r"<dt>([^<]*)</dt>", h)), "|", re.findall(r"<dd>(.*?)</dd>", h)[2], "|", h.count("<dl"))
h = m.render_md(["Routed: 2026-10-22T10:00:00Z · page x · claude/a/2026-10-22-b", "Revised after reviewer-high, 2026-10-22 (17 findings: one guest, two cuts).",
                 "Status: building — S1 done, S2 dispatched on", "Monday (see the plan): it waits on S1's review."])
print(" | ".join(re.findall(r"<dt>([^<]*)</dt>", h)), "|", re.sub(r"<[^>]+>", "", re.findall(r"<dd>(.*?)</dd>", h)[-1]))
h = m.render_md(["Status: building — S1 done.", "  Then S2 waits: on the review.", "Verdict: firm — x", "", "After."])
print(h.count("<dl"), re.sub(r"<[^>]+>", "", re.findall(r"<dd>(.*?)</dd>", h)[0]))
print(re.findall(r"<dt>(\w+)</dt>", m.render_md(["Status: building — S2 dispatched on", "Priority: high", "", "After."])))
PY
check "$(sed -n 1p "$T/rows.out")" "built — fixed; landed 2026-11-02 by a typed finish. | [0, 3, 4, 6]" \
  "a Status line wrapped in the source is one row, its note anchored after its last line, as the paragraph's was"
check "$(sed -n 6p "$T/rows.out")" "Status Routed Approved to build Verdict | the owner, 2026-11-02 | 1" \
  "a labelled head line (the S9 doc's Approved to build) is a row of its own, never the tail of Routed's"
check "$(sed -n 7p "$T/rows.out")" "Routed | Revised after reviewer-high, 2026-10-22 | Status | building — S1 done, S2 dispatched on Monday (see the plan): it waits on S1's review." \
  "…its label never cut inside a bracket (yard-node's head), and a row that ends mid-sentence goes on into a label-like line"
check "$(sed -n 9p "$T/rows.out")" "['Status', 'Priority']" "a Priority: line is a row of its own, never a mid-sentence Status row's tail (course-priority)"
check "$(sed -n 8p "$T/rows.out")" "1 building — S1 done. Then S2 waits: on the review." \
  "…and an indented line, label-like or not, goes on with the row it hangs under"
check "$(sed -n 2p "$T/rows.out")" '<h2>The <s>old — new</s> road</h2> <h2>Plain<span class="h2s"> — sub</span></h2>' \
  "a heading's subtitle splits only where its markup stands alone (a strike across the dash stays whole)"
check "$(sed -n 3p "$T/rows.out")" "see ![shot](/no/such/a.png) here" "an image by path is never a file link"
check "$(sed -n 4p "$T/rows.out")" "True" "a quoted Status line keeps the summary out of the quote: under the title"
check "$(sed -n 5p "$T/rows.out")" "True True" "an editor address quoted as code stays code, with no open route"

echo "links: the text, the path in a title, the href the surface takes"
open_route() { python3 -c 'import json, sys; print(next(k for k,v in json.load(open(sys.argv[1])).items() if v == "vscode://file" + sys.argv[2]))' "$T/opens.json" "$1"; }
has "$T/page.html" "<a href=\"$(open_route "$D/notes/a.md:1")\" data-local-open title=\"$D/notes/a.md\" rel=\"noopener\">the note</a>" \
  "memo serve's page: an absolute path opens through a local POST, at its line"
lacks "$T/page.html" "href=\"vscode://" "Simple Browser's sandbox needs no external-protocol navigation, including the strip's VS Code link"
lacks "$T/built.html" "href=\"vscode://" "keel build's page (/keel --form publishes it as an Artifact, read anywhere): no VS Code link"
has "$T/page.html" "[a site](www.example.com) and ![an image](notes/a.md)" "a bare domain and an image stay as written: only a file the doc's folder holds is a file link"
has "$T/page.html" "<a href=\"$(open_route "$D/notes/a.md")\" data-local-open title=\"$D/notes/a.md\" rel=\"noopener\">its sibling</a>" \
  "…a path relative to the doc too"
has "$T/sheep.html" "<span class=\"path\" title=\"$D/notes/a.md\">the note</span>" \
  "the internet page: no vscode:// (it opens nothing on a phone); a file no GitHub origin holds is its text"
has "$T/sheep.html" '<span class="path" title="/no/such/file.md">nothing</span>' "…and one to nothing at all"
python3 - "$T/sheep.html" > "$T/seen.txt" <<'PY'
import re, sys
h = open(sys.argv[1]).read()
h = re.sub(r"<(script|style)\b.*?</\1>", "", h, flags=re.S)
print(" ".join(re.findall(r'href="([^"]*)"', h)))
print(re.sub(r"<[^>]+>", "", h))
PY
lacks "$T/seen.txt" "](/" "no raw [text](/path) left on the page"
lacks "$T/seen.txt" "vscode://" "…nor a VS Code link of any kind on it"
check "$(python3 - "$B/keel" "$T/sp ace/docs" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
os.makedirs(sys.argv[2] + "/notes"); open(sys.argv[2] + "/notes/a.md", "w").write("a\n")
m.LINK_SURFACE.update(to="vscode", base=sys.argv[2])
print(m.inline("see [n](notes/a.md) and [o](<notes/a.md>)").count("vscode://file"), m.inline("[x](/no/projects/demo/q.md)"))
PY
)" '2 <span class="path" title="/no/projects/demo/q.md">x</span>' "a relative link under a folder with a space, bare or in angle brackets: a file link; a path on no Mac here: no dead vscode:// link"
G="$T/gh"; mkdir -p "$G/docs"; git -C "$G" init -q -b main; printf 'g\n' > "$G/docs/g.md"
git -C "$G" -c user.name=t -c user.email=t@example.invalid add -A; git -C "$G" -c user.name=t -c user.email=t@example.invalid commit -qm g
git -C "$G" remote add origin https://github.com/acme/demo.git; git -C "$G" update-ref refs/remotes/origin/main HEAD
printf '# G\n\nSee [g](%s/docs/g.md#L1).\n' "$G" > "$D/g.md"
check "$(python3 - "$B/keel" "$D/g.md" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
from pathlib import Path
m = L("m", sys.argv[1]).load_module()
page, _ = m.sheep_page(Path(sys.argv[2]).read_text(), "g.md", {"rel": "docs/g.md", "sha": "abcdef0", "branch": "claude/x"})
print('href="https://github.com/acme/demo/blob/main/docs/g.md#L1"' in page, m.LINK_SURFACE["to"])
PY
)" "True github" "the internet page: a file origin holds is its GitHub address; the surface goes back after"

if command -v node >/dev/null 2>&1; then
  node - "$T/course.js" "$T/opens.json" > "$T/link-click.out" 2>&1 <<'JS'
const vm = require('vm'), fs = require('fs'), assert = require('assert');
(async function(){
  const clicks = {}, calls = [], status = {setAttribute(){}}, route = Object.keys(JSON.parse(fs.readFileSync(process.argv[3])))[0];
  let ok = true;
  const ctx = {document:{documentElement:{classList:{add(){}}},querySelector:()=>null,querySelectorAll:()=>[],
    getElementById:()=>null,createElement:()=>status,addEventListener:(name,fn)=>{clicks[name]=fn;}},window:{},location:{search:''},
    URLSearchParams,addEventListener(){},fetch:(url,opts)=>{calls.push([url,opts.method]);return Promise.resolve({ok});}};
  vm.runInNewContext(fs.readFileSync(process.argv[2],'utf8'),ctx);
  const link = {getAttribute:()=>route,insertAdjacentElement:(where,el)=>assert.strictEqual(el,status)}, event = {target:{closest:sel=>sel==='a[data-local-open]'?link:null},
    preventDefault(){this.prevented=true;}};
  clicks.click(event); await new Promise(setImmediate);
  assert.ok(event.prevented); assert.deepStrictEqual(calls,[[route,'POST']]); assert.strictEqual(status.textContent,'');
  ok=false; clicks.click(event); await new Promise(setImmediate);
  assert.match(status.textContent,/Could not open/);
  clicks.click({target:{closest:()=>null},preventDefault(){throw Error('ordinary link intercepted');}});
  assert.strictEqual(calls.length,2);
  console.log('local clicks POST without navigating; a refusal is visible; other links keep their navigation');
})().catch(e=>{console.error(e);process.exitCode=1;});
JS
  check "$?" "0" "local file clicks work without navigating the sandboxed iframe, and report an editor failure"
  if [ -s "$T/link-click.out" ]; then cat "$T/link-click.out"; fi
else echo "  skip the link click handler: no node"; fi

# Drive the real HTTP handler over in-memory sockets: this also runs where a sandbox cannot bind loopback.
python3 - "$B/keel" "$D/doc.md" > "$T/link-server.out" 2>&1 <<'PY'
import contextlib, html, io, re, subprocess, sys
from importlib.machinery import SourceFileLoader as L
from unittest.mock import patch
m = L("m", sys.argv[1]).load_module()
calls, routes, replies = [], {}, []
class Socket:
    def __init__(self, request): self.request, self.out = request, b""
    def makefile(self, *args): return io.BytesIO(self.request)
    def sendall(self, data): self.out += data
    def settimeout(self, value): pass
class Server:
    def __init__(self, address, handler): self.server_address, self.handler, self.step = ("127.0.0.1", 9), handler, 0
    def server_close(self): pass
    def handle_request(self):
        k = self.step; self.step += 1
        route = routes.get("note", "/test/")
        method, url, origin, body = "POST", route, "http://127.0.0.1:9", ""
        if k == 0: method, url = "GET", "/test/"
        if k == 1: method = "GET"  # no side effects from navigation or prefetch
        if k == 2: origin = "http://elsewhere.invalid"
        if k == 3: url = "/test/open/unknown"
        if k == 7: url = routes["doc"]
        if k == 8: url, body = "/test/answers", '{"items":{}}'
        sock = Socket(("%s %s HTTP/1.0\r\nHost: 127.0.0.1:9\r\nOrigin: %s\r\nContent-Length: %d\r\n\r\n%s" %
                       (method, url, origin, len(body), body)).encode())
        self.handler(sock, ("127.0.0.1", 1234), self)
        head, page = sock.out.decode().split("\r\n\r\n", 1)
        replies.append(int(head.split()[1]))
        if k == 0:
            links = re.findall(r'href="([^"]+)" data-local-open[^>]*>([^<]+)</a>', page)
            routes.update({"note": next(html.unescape(u) for u,t in links if t == "the note"),
                           "doc": next(html.unescape(u) for u,t in links if t == "VS Code")})
            assert 'href="vscode://' not in page
        if k < 4: assert not calls
def launch(cmd, **kwargs):
    if cmd[0] != "open": return original_run(cmd, **kwargs)
    calls.append(cmd)
    if len(calls) == 2: return subprocess.CompletedProcess(cmd, 1)
    if len(calls) == 3: raise subprocess.TimeoutExpired(cmd, 5)
    return subprocess.CompletedProcess(cmd, 0)
original_run = subprocess.run
with patch("http.server.HTTPServer", Server), patch("secrets.token_urlsafe", return_value="test"), \
     patch.object(m, "register_serve", return_value=None), patch.object(m, "handover_lint"), \
     patch.object(m, "record_open"), patch.object(m.subprocess, "run", side_effect=launch), contextlib.redirect_stdout(io.StringIO()):
    assert m.serve(sys.argv[2]) == 0
assert replies == [200,404,403,404,200,502,502,200,200], replies
assert calls[0] == ["open", "vscode://file" + str(m.Path(sys.argv[2]).parent / "notes/a.md") + ":1"], calls
assert calls[-1] == ["open", "vscode://file" + sys.argv[2]], calls
print("only rendered targets open, preserving lines; GET, foreign origins and unknown targets refuse; editor errors answer; Save still ends once")
PY
check "$?" "0" "serve opens the rendered file at its line, protects the route, reports errors and keeps Save's lifetime"
if [ -s "$T/link-server.out" ]; then cat "$T/link-server.out"; fi

echo "the Action plan's steps as cards (keel-requirements S1)"
# one doc holding every status, both source shapes (a one-line step whose clauses are its parts, a step with
# sub-bullets), an answered and an open decision, another doc's name, a long record, an old `· check:` step, a
# plain item, and a step-shaped line outside the plan, which stays a list item
cat > "$D/plan.md" <<'EOF'
# Step cards (design, 2026-11-15)

Written by `architect` (Fable 5.1, `high`) on 2026-11-15 for the suite.

Status: proposed — 1 of 2 decisions answered · action plan: 2 of 10 steps done · handed over 2026-11-15

## Decisions

- **D1 — The answered one**
  - A — one way
  - B — another

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:
  A

- **D2 — The open one**
  - A — one way
  - B — another

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Review

- **S1 — a severity** a finding in a review, never a step

## Action plan — the steps

- **S1 — the parser** — keel reads the line; it keeps every field. The writer is untouched · session `sr-worker` | project `regatta` | — · after: — · gate: `modules/keel/bin/keel` · lines: 300 · status: done 2026-11-14 claude/acct-a/2026-11-14-x — landed as its PR
- **S2 — the cards** — keel draws a step as a card · session `worker` | project `regatta` | — · after: S1, D1 · lines: 200 · meets: R1 · status: wip
  - The title and the sentence.
  - The parts, one sub-bullet each.
- **S3 — the cable** — the owner plugs it in · human (a cable) · after: D2 · lines: 0 · status: not started
- **S4 — after the cards** — it waits on S2 · session `worker` | project `regatta` | — · after: S2 · status: not started
- **S5 — after another doc** — it waits on a name read elsewhere · session `worker` · after: shape D4 · status: not started
- **S6 — the blocked one** — it cannot go on · session `worker` · after: S1 · status: blocked — the vendor refuses
- **S7 — the superseded one** — gone · session `worker` · after: — · status: superseded — by S2
- **S8 — the long record** — it ran long · session `worker` · after: — · status: done 2026-11-13 — one two three four five six seven eight nine ten one two three four five six seven eight nine ten one two three four five six seven eight nine ten one two three four five six seven eight nine ten
- **S9 — the old shape** · scope: the spec as one run · after: S1 · check: `bash t.sh` · status: not started
- **S10 — the unread one** — its status says no word keel knows · session `worker` · after: — · status: soon
- A plain item that is no step.

## Open feedback
EOF
"$B/keel" build "$D/plan.md" -o "$T/plan.html" > /dev/null 2>"$T/plan.err"; check "$?" "0" "a doc with an Action plan builds"
cat > "$T/cards.py" <<'PY'
import re, sys
h = open(sys.argv[1]).read()
what = sys.argv[2]
cards = re.findall(r'<details class="kp-step kp-(\w+)"(?: id="step-(S\d+)")? data-at="(\d+)"[^>]*?( open)?><summary>', h)
def card(sid):
    a = h.index('id="step-%s"' % sid)
    b = h.find('<details class="kp-step', a + 1)
    return h[a:b if b > 0 else h.index("</div></details>", a) + 16]
if what == "states":
    print(" ".join("%s:%s%s" % (s, st, "" if o else "(folded)") for st, s, _, o in cards))
elif what == "pills":
    print(" | ".join(re.findall(r'<span class="kp-pill kp-\w+">([^<]*)</span>', h)))
elif what == "bar":
    print(len(re.findall(r'class="kp-seg kp-\w+"', h)), re.search(r'<div class="kp-sum">.*?<p>(.*?)</p>', h).group(1))
elif what == "outside":
    rev = h[h.index('id="s-review"'):h.index('id="s-action-plan"')]
    print("kp-step" in rev, '<li data-at="' in rev, h.count('<details class="kp-step'))
elif what == "plain":
    tail = h[h.index('id="step-S10"'):]
    print(bool(re.search(r'</div>\s*<ul>\s*<li data-at="\d+"[^>]*>A plain item that is no step.</li>', tail)))
else:
    print(card(what))
PY
c() { python3 "$T/cards.py" "$T/plan.html" "$@"; }
check "$(c states)" "S1:done(folded) S2:wip S3:waiting S4:waiting S5:waiting S6:blocked S7:superseded(folded) S8:done(folded) S9:ready S10:unread" \
  "each step a card in the plan's order, its state from its status; a not started one ready only when every name it waits on is met; done and superseded fold"
check "$(c pills)" "done 11-14 | building | waits on D2 | waits on S2 | waits on shape D4 | blocked | superseded | done 11-13 | ready to build | status unread" \
  "…its pill says the state, the done date, and what a waiting step still waits on, another doc's name included"
check "$(c bar)" "10 <b>2</b> done · <b>1</b> building · <b>1</b> ready · <b>3</b> waiting · <b>1</b> blocked · <b>1</b> superseded · <b>1</b> unread" \
  "the plan's head: a segment a step and a count by state"
check "$(c outside)" "False True 10" "a step-shaped line outside the Action plan stays a list item"
check "$(c plain)" "True" "a plain item in the plan is drawn as today, a list item with its note anchor"
c S1 > "$T/s1.html"
has "$T/s1.html" '<span class="kp-t">the parser</span>' "a one-line step: the bold is the title"
has "$T/s1.html" '<p class="kp-lead">keel reads the line</p>' "…the text before its first field, to its first clause, the sentence, as written (no sentence case)"
has "$T/s1.html" '<ul class="kp-parts"><li>it keeps every field.</li><li>The writer is untouched</li></ul>' "…its other clauses the parts, cut at a top-level ; and a sentence's end"
has "$T/s1.html" '<p class="kp-mach">project <code>regatta</code> · gate <code>modules/keel/bin/keel</code> · 300 lines · <code>claude/acct-a/2026-11-14-x</code></p>' \
  "…project, gate, size and branch on one muted line"
has "$T/s1.html" '<p class="kp-note">landed as its PR</p>' "…a short status note shown whole"
has "$T/s1.html" '<dt>Built by</dt><dd><code>sr-worker</code></dd>' "…and who builds it"
c S2 > "$T/s2.html"
has "$T/s2.html" '<p class="kp-lead">keel draws a step as a card</p>' "a step with sub-bullets: the sentence whole"
check "$(grep -o '<li data-at="[0-9]*"' "$T/s2.html" | tr '\n' ' ')" "$(grep -n '^  - The \(title\|parts\)' "$D/plan.md" | cut -d: -f1 | while read -r l; do printf '<li data-at="%s" ' $((l-1)); done)" \
  "…its sub-bullets its parts, each with its own line's note anchor"
has "$T/s2.html" '<a class="kp-dep ok" href="#step-S1">S1 ✓</a> <a class="kp-dep ok" href="#card-D1" title="answered">D1 ✓</a>' "…a done step and an answered decision it waits on, met"
has "$T/s2.html" '<summary><span class="kp-k">Meets</span><span class="kr-chip kr-bad">R1</span></summary>' "…what it meets is its Meets block, an id the doc lacks marked so (S4)"
lacks "$T/s2.html" '· meets: R1</p>' "…and no longer on the muted line"
c S3 > "$T/s3.html"
has "$T/s3.html" '<a class="kp-dep ask" href="#card-D2" title="waits on your answer">D2</a>' "an open decision it waits on: the owner's to answer"
has "$T/s3.html" '<dt>Built by</dt><dd><span class="kp-hands">your hands</span><span class="kp-why">a cable</span></dd>' "…a human step: built by your hands, and why"
has "$T/s3.html" '<p class="kp-mach">no code</p>' "…lines: 0 reads as no code"
c S5 > "$T/s5.html"
has "$T/s5.html" '<span class="kp-dep ext" title="not a step or a decision of this doc: its state is not read here">shape D4</span>' "another doc's name: never read as met"
c S8 > "$T/s8.html"
has "$T/s8.html" '<details class="kp-note"><summary>the record · 40 words</summary>' "a status note over 30 words folds"
c S9 > "$T/s9.html"
has "$T/s9.html" '<p class="kp-lead">scope: the spec as one run</p>' "an old · spec · step: the spec is the sentence"
has "$T/s9.html" 'check: <code>bash t.sh</code></p>' "…and its check: on the muted line, as written"
check "$(c S1 | grep -o 'data-at="[0-9]*"' | head -1)" "data-at=\"$(( $(grep -n '^- \*\*S1 — the parser' "$D/plan.md" | cut -d: -f1) - 1 ))\"" "the card carries its step line's note anchor"

echo "a note on a step and on a part, merged, then redrawn"
cat > "$T/merge.py" <<'PY'
import json, sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
text = open(sys.argv[2]).read()
lines = text.split("\n")
step = next(k for k, l in enumerate(lines) if l.startswith("- **S2 — "))
part = next(k for k, l in enumerate(lines) if l.startswith("  - The parts"))
out, _ = m.merge(text, {"items": {}, "feedback": "", "comments": [
    {"at": step, "row": "", "quote": lines[step].strip(), "text": "a note on the step"},
    {"at": part, "row": "", "quote": lines[part].strip(), "text": "a note on a part"}]}, today="2026-11-15")
open(sys.argv[3], "w").write(out)
strip = lambda ss: [{k: v for k, v in s.items() if k != "line"} for s in ss]
print(strip(m.keel_parse(text.split("\n"))["steps"]) == strip(m.keel_parse(out.split("\n"))["steps"]))
PY
check "$(python3 "$T/merge.py" "$B/keel" "$D/plan.md" "$D/merged.md")" "True" "merge writes both notes and every step still reads the same"
check "$(grep -A2 '^- \*\*S2 — ' "$D/merged.md" | sed -n 3p | grep -c '^  \*\*[^*]*, 2026-11-15:\*\* a note on the step$')" "1" "…the step's note under its line, inside its list item"
"$B/keel" build "$D/merged.md" -o "$T/plan.html" > /dev/null 2>>"$T/plan.err"; check "$?" "0" "…the merged doc builds"
c S2 > "$T/s2m.html"
check "$(grep -c '<li data-at="[0-9]*"[^>]*>The \(title\|parts\)' "$T/s2m.html") $(grep -c 'a note on the step' "$T/s2m.html") $(grep -c 'a note on a part' "$T/s2m.html")" "2 1 1" \
  "…redrawn, the card keeps both parts past the blank line the note brought, and shows both notes inside it"
check "$(c states | cut -d' ' -f1-4)" "S1:done(folded) S2:wip S3:waiting S4:waiting" "…and the cards after it are still cards"

echo "the readers: a step written in parts reads as the one-line step it was"
python3 - "$D/plan.md" "$D/parts.md" <<'PY'
import re, sys
out = []
for l in open(sys.argv[1]).read().split("\n"):
    m = re.match(r"^(- \*\*S1 — the parser\*\* — )keel reads the line; it keeps every field\. The writer is untouched( · .*)$", l)
    out += [m.group(1) + "keel reads the line" + m.group(2), "  - It keeps every field.", "", "  - The writer is untouched."] if m else [l]
open(sys.argv[2], "w").write("\n".join(out))
PY
cat > "$T/same.py" <<'PY'
import json, subprocess, sys
read = lambda p: [{k: v for k, v in s.items() if k != "line"} for s in json.loads(subprocess.run([sys.argv[1], "parse", p], capture_output=True, text=True).stdout)["steps"]]
a, b = read(sys.argv[2]), read(sys.argv[3])
print(len(a), a == b)
PY
check "$(python3 "$T/same.py" "$B/keel" "$D/plan.md" "$D/parts.md")" "10 True" "keel parse reads the same ten steps from the one-line doc and its twin in parts"
"$B/keel" build "$D/parts.md" -o "$T/parts.html" > /dev/null 2>>"$T/plan.err"
python3 "$T/cards.py" "$T/parts.html" S1 > "$T/s1p.html"
check "$(grep -c '<li data-at=' "$T/s1p.html") $(grep -c 'kp-parts' "$T/s1p.html")" "2 0" "…and its card draws the sub-bullets as its parts, no clause split"
has "$T/plan.html" "</style>" "the page carries its styles"
python3 - "$T/plan.html" "$B/../ui/plan.css" > "$T/css.out" <<'PY'
import re, sys
h, css = open(sys.argv[1]).read(), open(sys.argv[2]).read()
print(css.strip()[-40:] in h, sorted(set(re.findall(r"#[0-9a-fA-F]{3,8}\b", css))))
PY
check "$(cat "$T/css.out")" "True []" "plan.css is inlined into the page, naming no colour of its own (the foundation's tokens only)"
lacks "$T/plan.err" "without the step cards" "…and read without a complaint"

echo "a card's item: lazy lines, a fence at column 0, a wrapped field, a status of another shape"
cat > "$D/edges.md" <<'EOF'
# Edges (design, 2026-11-15)

Status: proposed — 0 of 0 decisions answered · action plan: 0 of 5 steps done · handed over 2026-11-15

## Action plan — the steps

- **S1 — lazy** — build it · session `worker` · after: — · status: not started
  - a part that wraps
lazily at column zero
  - second part
- **S2 — fenced** — then this · session `worker` · after: S1 · status: not started
  - a part

  ```yaml
key: value
  ```

- **S3 — wrapped** — its status on the next line · session `worker` · after: —
  · status: done 2026-11-01
- **S4 — after the wrapped one** — y · session `worker` · after: S3 · status: not started
- **S5 — shapes** — z · session `worker` · after: — · status: done 2026-11-14 claude/acct-a/2026-11-14-z (its PR) · then more

## Open feedback
EOF
"$B/keel" build "$D/edges.md" -o "$T/edges.html" > /dev/null 2>"$T/edges.err"; check "$?" "0" "the edges doc builds"
e() { python3 "$T/cards.py" "$T/edges.html" "$@"; }
check "$(e states)" "S1:ready S2:waiting S3:unread S4:waiting S5:done(folded)" \
  "every step stays a card; a status on a wrapped line reads as keel reads it, in the card as in the bar"
check "$(python3 "$T/same.py" "$B/keel" "$D/edges.md" "$D/edges.md" | cut -d' ' -f1)" "5" "…five steps, as keel parse reads them"
e S1 > "$T/e1.html"
has "$T/e1.html" 'a part that wraps lazily at column zero</li>' "a lazy line stays in its part, as the plain list keeps it"
e S2 > "$T/e2.html"
has "$T/e2.html" '<pre data-at="' "a fence whose lines sit at column 0 stays inside its card"
has "$T/e2.html" 'key: value' "…with its lines"
e S5 > "$T/e5.html"
has "$T/e5.html" '<span class="kp-pill kp-done">done 11-14</span>' "a status note in brackets keeps the done date on the pill"
has "$T/e5.html" '<p class="kp-note">(its PR) · then more</p>' "…the rest is the note, a · in it included"
has "$T/e5.html" '<code>claude/acct-a/2026-11-14-z</code></p>' "…the branch on the muted line, and nothing of the note repeated there"
has "$B/../ui/decision.js" "t.closest('button, a, summary, [role=\"button\"]')" "Return on a step card's summary folds the card and never reaches a decision's keys"

echo "a fence directly after the step line: source stays fenced, sibling cards and note anchors stay outside it"
cat > "$D/adjacent-fence.md" <<'EOF'
# Adjacent fence (design, 2026-11-16)

## Action plan — the steps

- **S1 — the source** — keep the example · session `worker` · after: — · status: done 2026-11-15
  ```md
- **S99 — an example** — source only · session `worker` · after: — · status: not started
  ```
- **S2 — the sibling** — build next · session `worker` · after: S1 · status: not started
EOF
"$B/keel" build "$D/adjacent-fence.md" -o "$T/adjacent-fence.html" > /dev/null 2>"$T/adjacent-fence.err"; check "$?" "0" "the adjacent-fence doc builds"
check "$(python3 "$T/cards.py" "$T/adjacent-fence.html" states)" "S1:done(folded) S2:ready" "the fenced S99 creates no card and S2 remains ready"
has "$T/adjacent-fence.html" 'id="step-S1" data-at="4"' "S1 keeps its own note anchor, never the fence opener's"
check "$(python3 - "$T/adjacent-fence.html" <<'PY'
from html.parser import HTMLParser
import sys
class Cards(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth, self.cards, self.blocks = 0, [], 0
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "details":
            if "kp-step" in a.get("class", "").split():
                self.cards.append((a.get("id"), self.depth))
            self.depth += 1
        if tag == "pre":
            self.blocks += 1
    def handle_endtag(self, tag):
        if tag == "details":
            self.depth -= 1
p = Cards()
p.feed(open(sys.argv[1]).read())
print(p.cards, p.blocks)
PY
)" "[('step-S1', 0), ('step-S2', 0)] 1" "the two cards are siblings, with exactly one code block"
check "$(python3 "$T/same.py" "$B/keel" "$D/adjacent-fence.md" "$D/adjacent-fence.md" | cut -d' ' -f1)" "2" "the parser still reads only S1 and S2"

echo "status-note prose cannot change the card's fields or builder"
cat > "$D/note-fields.md" <<'EOF'
# Note fields (design, 2026-11-16)

## Action plan — the steps

- **S1 — session build** — keep the metadata · session `worker` | project `regatta` · after: — · lines: 600 · meets: R1 · status: done — record · human (a cable) · lines: 4 · project `example` · meets: R9
- **S2 — by hand** — keep the reason · human (a key) · after: — · lines: 0 · status: not started — record · session `architect` · human (a cable)
EOF
"$B/keel" build "$D/note-fields.md" -o "$T/note-fields.html" > /dev/null 2>"$T/note-fields.err"; check "$?" "0" "the note-fields doc builds"
python3 "$T/cards.py" "$T/note-fields.html" S1 > "$T/nf1.html"
python3 "$T/cards.py" "$T/note-fields.html" S2 > "$T/nf2.html"
has "$T/nf1.html" '<dt>Built by</dt><dd><code>worker</code></dd>' "the note's human column cannot turn a session build into a human step"
has "$T/nf1.html" '<p class="kp-mach">project <code>regatta</code> · 600 lines</p>' "size and project come from before status:"
has "$T/nf1.html" '<summary><span class="kp-k">Meets</span><span class="kr-chip kr-bad">R1</span></summary>' "…and meets, R1 and never the note's R9"
has "$T/nf1.html" '<p class="kp-note">record · human (a cable) · lines: 4 · project <code>example</code> · meets: R9</p>' "the whole remainder stays in the status note"
has "$T/nf2.html" '<dt>Built by</dt><dd><span class="kp-hands">your hands</span><span class="kp-why">a key</span></dd>' "a human step keeps its reason and gains no builder from its note"
has "$T/nf2.html" '<p class="kp-note">record · session <code>architect</code> · human (a cable)</p>' "the note's session and human prose stays in the note"

echo "a step's paragraph under its line, no blank line between (ask-resume-road's shape)"
cat > "$D/para.md" <<'EOF'
# Para (design, 2026-11-15)

Status: proposed — 0 of 0 decisions answered · action plan: 1 of 2 steps done · handed over 2026-11-15

## Action plan — the steps

- **S1 — the store** · session `architect` | project `regatta` | — · after: — · status: done 2026-11-09 claude/acct-a/2026-11-09-s1
  A fresh architect rewrites the put and fire path around one store,
  read at fire on any host.
- **S2 — the reader** · session `worker` · after: S1 · status: not started
  The reader takes the store's answer at fire.

## Open feedback
EOF
"$B/keel" build "$D/para.md" -o "$T/para.html" > /dev/null 2>"$T/para.err"; check "$?" "0" "the paragraph doc builds"
pa() { python3 "$T/cards.py" "$T/para.html" "$@"; }
check "$(pa states)" "S1:done(folded) S2:ready" "a paragraph under the step line leaves its status and readiness as keel reads them"
pa S1 > "$T/pa1.html"
has "$T/pa1.html" '<p class="kp-lead">A fresh architect rewrites the put and fire path around one store, read at fire on any host.</p>' \
  "the paragraph is the card's sentence, never its status note"
lacks "$T/pa1.html" 'the record' "…and folds no record"
has "$T/pa1.html" '<code>claude/acct-a/2026-11-09-s1</code></p>' "…the branch still on the muted line"
pa S2 > "$T/pa2.html"
lacks "$T/pa2.html" 'kp-note' "a not-started step's paragraph is no note"
check "$(python3 "$T/same.py" "$B/keel" "$D/para.md" "$D/para.md" | cut -d' ' -f1)" "2" "…two steps, as keel parse reads them"

echo "who builds it, written in more words than the card draws (helm-board-ux's and navigator's shapes)"
cat > "$D/cols.md" <<'EOF'
# Cols (design, 2026-11-15)

Status: proposed — 0 of 0 decisions answered · action plan: 0 of 3 steps done · handed over 2026-11-15

## Action plan — the steps

- **S1 — keel lint** — the extra columns · session `sr-worker` on the always-on Mac | project `regatta` (lighthouse, core) | host any · after: — · status: not started
- **S2 — by hand** — the reason in words · session main (Opus) | project `atlas` | human, one sitting of about an hour (a consent screen; headphones) · after: — · status: not started
- **S3 — no extra column** — the dash is empty · session `worker` | project `regatta` | – · after: — · status: not started

## Open feedback
EOF
"$B/keel" build "$D/cols.md" -o "$T/cols.html" > /dev/null 2>"$T/cols.err"; check "$?" "0" "the columns doc builds"
co() { python3 "$T/cards.py" "$T/cols.html" "$@"; }
co S1 > "$T/co1.html"; co S2 > "$T/co2.html"; co S3 > "$T/co3.html"
has "$T/co1.html" '<span class="kp-t">keel lint</span>' "a title is drawn as written, a lower-case tool name included"
has "$T/co1.html" '<dt>Built by</dt><dd><code>sr-worker</code></dd>' "the tier is the builder"
has "$T/co1.html" 'session <code>sr-worker</code> on the always-on Mac' "…and what follows it stays, as written, on the muted line"
has "$T/co1.html" 'project <code>regatta</code> (lighthouse, core)' "…a project column with more than its name, too"
lacks "$T/co1.html" 'project <code>regatta</code> ·' "…without repeating the project's name on the muted line"
has "$T/co1.html" '(lighthouse, core) · host any</p>' "…and a column the card does not draw, on the muted line (never the raw line's data-q)"
has "$T/co2.html" '<span class="kp-why">one sitting of about an hour (a consent screen; headphones)</span>' \
  "a human column's reason in words is kept whole, not only one in brackets"
has "$T/co2.html" '<p class="kp-mach">project <code>atlas</code> · session main (Opus)</p>' "…and a session column's tail is on the muted line"
has "$T/co3.html" '<p class="kp-mach">project <code>regatta</code></p>' "a bare en dash column adds nothing to the muted line"
check "$(python3 "$T/same.py" "$B/keel" "$D/cols.md" "$D/cols.md" | cut -d' ' -f1)" "3" "…three steps, as keel parse reads them"

echo "who builds it, a repeated id, a sentence of only ;, a block after a paragraph"
cat > "$D/who.md" <<'EOF'
# Who (design, 2026-11-15)

Status: proposed — 0 of 0 decisions answered · action plan: 1 of 6 steps done · handed over 2026-11-15

## Action plan — the steps

- **S1 — main session** — x · session main | project `regatta` · after: — · status: done 2026-11-15
- **S2 — no session** — x · session — | project `regatta` | human (a cable) · after: — · status: not started
- **S3 — two segments** — x · session `sr-worker` | project `regatta` · after: — · human (the pairing link) · status: not started. `sh x`
- **S1 — the same id again** — x · session `worker` · after: — · status: not started
- **S4 — only a semicolon**; · session `worker` · after: S1 · status: not started
- **S5 — a quote after a paragraph** — x · session `worker` · after: — · status: not started

  a paragraph under it
> a quote at column 0

## Open feedback
EOF
"$B/keel" build "$D/who.md" -o "$T/who.html" > /dev/null 2>"$T/who.err"; check "$?" "0" "a step whose sentence is only ; builds"
w() { python3 "$T/cards.py" "$T/who.html" "$@"; }
check "$(w states)" "S1:done(folded) S2:ready S3:unread :ready S4:ready S5:ready" "a repeated id: each card its own (the page id on the first only); an after: names the first"
check "$(grep -o 'class="kp-seg kp-[a-z]*" href="#step-S1"' "$T/who.html" | tr '\n' ' ')" \
  'class="kp-seg kp-done" href="#step-S1" class="kp-seg kp-ready" href="#step-S1" ' "…the bar a segment for each, with its own state"
w S1 > "$T/w1.html"; w S2 > "$T/w2.html"; w S3 > "$T/w3.html"; w S5 > "$T/w5.html"
has "$T/w1.html" '<dt>Built by</dt><dd><code>main</code></dd>' "a session column's first word is the builder, never the project's code span"
has "$T/w2.html" '<dt>Built by</dt><dd><span class="kp-hands">your hands</span><span class="kp-why">a cable</span></dd>' "…session — is none; a human column is your hands, with why"
has "$T/w3.html" '<dt>Built by</dt><dd><span class="kp-hands">your hands</span><span class="kp-why">the pairing link</span><code>sr-worker</code></dd>' \
  "…a second · human segment is read too"
has "$T/w3.html" '<span class="kp-pill kp-unread">status unread</span>' "a status word keel does not read stays unread on the pill"
has "$T/w3.html" '<p class="kp-note">not started. <code>sh x</code></p>' "…and the note keeps the status whole"
lacks "$T/w5.html" "a quote at column 0" "a quote at column 0 after a paragraph is outside the card, as the plain list leaves it"
has "$B/keel" 'd.open = true;   // a note inside a folded step card shows' "a note opened inside a folded card opens the card"

echo "the Requirements section as rows, and a card's Meets block (keel-requirements S4)"
cat > "$D/req.md" <<'EOF'
# Req rows (design, 2026-11-20)

Written by `architect` (Fable 5.1, `high`) on 2026-11-20 for the suite.

Status: proposed — 0 of 0 decisions answered · action plan: 0 of 2 steps done · handed over 2026-11-20

## Goals — how we will know it worked

| Goal | Today | Target | How, when |
| --- | --- | --- | --- |
| G1 — words in a step | 75 | 30 | a census |

## Requirements — what is built

### On the page

- **R1 · must** — A step reads top to bottom;
  project and gate sit on one muted line.
- **R2 · should** — Both themes.
  Why: the owner reads at night.
  - ⚠ whether 390 is enough
- **R3 · could** — The page filters rows.
  - ✗ it cannot hold with R1
- **R4 · must** — A must nobody meets.

### Elsewhere

- **R5 · dropped** — An old one.

## Action plan — the steps

- **S1 — the rows** — keel draws them · session `sr-worker` | project `regatta` | — · after: — · meets: R1, R2–R3, G1 · status: not started
  - A part.
- **S2 — the chips** — keel draws chips · session `worker` · after: S1 · meets: R1, other R4, R9 · status: not started

## Open feedback
EOF
"$B/keel" build "$D/req.md" -o "$T/req.html" > /dev/null 2>"$T/req.err"; check "$?" "0" "a doc with a Requirements section builds"
lacks "$T/req.err" "Traceback" "…without an error"
cat > "$T/rows.py" <<'PY'
import re, sys
h = open(sys.argv[1]).read()
what = sys.argv[2]
def row(rid):
    a = h.index('id="req-%s"' % rid)
    return h[h.rindex("<li", 0, a):h.index("</li>", a) + 5]
if what == "rows":
    print(" ".join("%s:%s" % (i, c.split()[1][3:]) for c, i in re.findall(r'<li class="(kr-row[^"]*)"[^>]*><span class="kr-id">(R\d+)</span>', h)))
elif what == "head":
    a = h.index('<div class="kr-sum">')
    print(" | ".join(re.sub(r"<[^>]+>", "", b) + "=" + f for f, b in re.findall(r'data-kr-f="(\w+)">(.*?)</button>', h[a:h.index("</div>", a)])))
elif what == "order":   # the head right under the section's heading, then each group's heading and its rows
    sec = h[h.index('id="s-requirements"'):h.index('id="s-action-plan"')]
    print(" ".join(re.sub(r"<h3[^>]*>", "h3:", x).replace('<ol class="kr-l">', "ol")
                   for x in re.findall(r'kr-sum|kr-rule|<h3[^>]*>[^<]*|<ol class="kr-l">', sec)))
elif what == "card":
    a = h.index('id="step-%s"' % sys.argv[3])
    print(h[a:h.index("</div></details>", a)])   # the card's own close, never the plan's
else:
    print(row(what))
PY
r() { python3 "$T/rows.py" "$T/req.html" "$@"; }
check "$(r rows)" "R1:must R2:should R3:could R4:must R5:dropped" "each R-line a row, in the doc's order, with its priority"
check "$(r head)" "5 requirements=all | must2=must | should1=should | could1=could | dropped1=dropped | ⚠ 1 unclear=warn | ✗ 1 contradicted=cross" \
  "the head counts the rows by priority and by flag, each count a filter"
has "$T/req.html" '<p class="kr-rule"><b>must</b> the design fails without it' "…and says the rule in one line"
check "$(r order)" "kr-sum kr-rule h3:On the page ol h3:Elsewhere ol" "…under the section's heading, before its groups, each group's heading kept"
r R1 > "$T/r1.html"
has "$T/r1.html" '<p class="kr-text">A step reads top to bottom; project and gate sit on one muted line.</p>' "a row: the sentence, its wrapped line joined"
has "$T/r1.html" '<span class="kr-id">R1</span><span class="kr-pri kr-must">must</span>' "…its id and priority"
has "$T/r1.html" '<span class="kr-k">met by</span><a class="kp-dep" href="#step-S1">S1</a><a class="kp-dep" href="#step-S2">S2</a></div>' "…and the steps that meet it, each a jump to its card"
check "$(grep -o 'data-at="[0-9]*"[^>]*data-req="R1"' "$T/r1.html" | grep -o '^data-at="[0-9]*"')" "data-at=\"$(( $(grep -n '^  project and gate sit' "$D/req.md" | cut -d: -f1) - 1 ))\"" \
  "…its note anchor on its last line, keyed by its id (data-req)"
r R2 > "$T/r2.html"
has "$T/r2.html" '<p class="kr-why"><span class="kr-k">Why</span>the owner reads at night.</p>' "a row's Why"
has "$T/r2.html" '<p class="kr-flag kr-warn" data-at="' "…an unclear flag, with its own note anchor"
has "$T/r2.html" '<span class="kr-fm">⚠ unclear</span><span>whether 390 is enough</span>' "…saying why"
has "$T/r2.html" 'class="kr-row kr-should kr-haswarn"' "…and the row marked for the ⚠ filter"
r R3 > "$T/r3.html"
has "$T/r3.html" '<span class="kr-fm">✗ contradicted</span><span>it cannot hold with R1</span>' "a contradicted flag says why"
has "$T/r3.html" '<a class="kp-dep" href="#step-S1">S1</a>' "…a range in meets: (R2–R3) meets each id in it"
r R4 > "$T/r4.html"
has "$T/r4.html" '<span class="kr-none kr-unmet">no step</span>' "an unmet must says no step"
r R5 > "$T/r5.html"
has "$T/r5.html" '<span class="kr-none">dropped</span>' "a dropped one says so, owing no step"
r card S1 > "$T/rc1.html"
has "$T/rc1.html" '<summary><span class="kp-k">Meets</span><a class="kr-chip kr-must" href="#req-R1">R1</a><a class="kr-chip kr-should" href="#req-R2">R2</a><a class="kr-chip kr-could" href="#req-R3">R3</a><span class="kr-chip kr-goal">G1</span></summary>' \
  "a card's Meets block: a chip each, a requirement's jumping to its row, a range read as its ids, a goal"
has "$T/rc1.html" '<li><a class="kr-chip kr-must" href="#req-R1">R1</a><span class="kr-pri kr-must">must</span><span class="kp-mt">A step reads top to bottom; project and gate sit on one muted line.</span></li>' \
  "…that opens to their sentences"
has "$T/rc1.html" '<span class="kr-pri kr-goal">goal</span><span class="kp-mt">words in a step</span>' "…a goal to its metric"
lacks "$T/rc1.html" '<details class="kp-meets" open>' "…folded to its chips at first"
r card S2 > "$T/rc2.html"
has "$T/rc2.html" '<span class="kr-chip kr-ext">other R4</span><span class="kp-mt">another doc' "another doc's requirement: not read here"
has "$T/rc2.html" '<span class="kr-chip kr-bad">R9</span><span class="kp-mt">not in this doc</span>' "an id the doc lacks: said so"
lacks "$T/plan.html" '<div class="kr-sum">' "a doc with no Requirements section draws no head"

echo "a note on a requirement keyed by its id: it survives a rewording"
cat > "$T/reqnote.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
text = open(sys.argv[2]).read()
lines = text.split("\n")
_, _, _, parts, ctx = m.page_parts(text, page=True, draw=False)
r1 = ctx["ss"].get("R1") or {}
print('data-ss-id="R1"' in "".join(parts), r1.get("req"), sorted(k for k in ctx["ss"] if not k.startswith("b-")))
t = {"id": "c1", "anchor": "R1", "text": "hello R1", "at": "2026-11-20T10:00:00Z", "replies": [], "resolved": False, "bot": False, "own": False, "via": ""}
ans, taken, _ = m.sheep_answers([t], {"ss": ctx["ss"]}, text)
print([c.get("req") for c in ans["comments"]], taken[0][1])
new = text.replace("A step reads top to bottom;\n  project and gate sit on one muted line.", "A step reads, top to bottom, as one card;\n  project, gate and size sit on one muted line.")
flag = next(k for k, l in enumerate(lines) if "⚠ whether" in l)
out, rep = m.merge(new, {"items": {}, "feedback": "", "comments": [
    dict(at=r1["at"], quote=r1["quote"], row="", req="R1", text="a note on R1"),
    dict(at=flag, quote=lines[flag].strip(), row="", text="a note on the flag"),
    dict(at=r1["at"], quote=r1["quote"], row="", text="the same note, no id")]}, today="2026-11-20")
open(sys.argv[3], "w").write(out)
print(rep["notes"], rep["notes_to_feedback"])
strip = lambda rs: [{k: v for k, v in r.items() if k != "line"} for r in rs]
print(strip(m.req_parse(new.split("\n"))) == strip(m.req_parse(out.split("\n"))))
print(m.OWNER)
PY
python3 "$T/reqnote.py" "$B/keel" "$D/req.md" "$D/req-merged.md" > "$T/reqnote.out" 2>&1
check "$(sed -n 1p "$T/reqnote.out")" "True R1 ['R1', 'R2', 'R3', 'R4', 'R5']" "on the spacesheep page each row's comment anchor is its id, not a content hash"
check "$(sed -n 2p "$T/reqnote.out")" "['R1'] a note on R1" "…and a comment on R1 is taken as a note on R1, by its id"
check "$(sed -n 3p "$T/reqnote.out")" "2 1" "merge places the id's note and the flag's; the same note without its id, its line reworded, goes to feedback"
check "$(grep -A2 '^  project, gate and size sit' "$D/req-merged.md" | sed -n 3p)" "  **$(sed -n 5p "$T/reqnote.out"), 2026-11-20:** a note on R1" \
  "…the note on R1 under R1 as it reads now, inside its item"
check "$(grep -A2 '⚠ whether 390' "$D/req-merged.md" | sed -n 3p | grep -c '^    \*\*.*a note on the flag$')" "1" "…the flag's under the flag"
check "$(sed -n 4p "$T/reqnote.out")" "True" "…and every requirement still reads the same"
"$B/keel" build "$D/req-merged.md" -o "$T/req-merged.html" > /dev/null 2>>"$T/req.err"; check "$?" "0" "…the merged doc builds"
check "$(python3 "$T/rows.py" "$T/req-merged.html" rows)" "R1:must R2:should R3:could R4:must R5:dropped" "…its rows still rows"
python3 "$T/rows.py" "$T/req-merged.html" R1 > "$T/rm1.html"
python3 "$T/rows.py" "$T/req-merged.html" R2 > "$T/rm2.html"
check "$(grep -c 'a note on R1' "$T/rm1.html") $(grep -c 'a note on the flag' "$T/rm2.html") $(grep -c 'kr-flag' "$T/rm2.html")" "1 1 1" "…each note shown inside its row, the flag kept"
has "$B/keel" "if (c.req && /^R\\d+\$/.test(c.req)) el = main.querySelector('[data-req=\"' + c.req + '\"]');" "the page puts a saved note back on its requirement by id"
has "$B/keel" 'var key = req ? "req|" + req : noteKey(at, row);' "…and keys an open note by it"
has "$B/keel" 'var kf = t.closest("button[data-kr-f]");' "a count in the head filters the rows"
has "$B/../ui/plan.css" 'html[data-krf="must"] .kr-row:not(.kr-must)' "…by priority"
has "$B/../ui/plan.css" 'html[data-krf="warn"] .kr-row:not(.kr-haswarn)' "…and by flag"
has "$B/../ui/plan.css" '.kr-b,.kr-by{grid-column:1 / -1}' "at a phone's width a row's text and its steps take the whole width"

echo "a requirement met by many steps: its \"met by\" column caps at 30% of the row, so the chips wrap"
{ printf '# Many steps (design, 2026-11-22)\n\n## Requirements — what is built\n\n'
  printf -- '- **R1 · must** — A requirement whose own sentence must keep its width however many steps meet it.\n\n'
  printf '## Action plan — the steps\n\n'
  for i in $(seq 1 18); do printf -- '- **S%s — step %s** — keel · session `worker` · after: — · meets: R1 · status: not started\n' "$i" "$i"; done
} > "$D/req-many.md"
"$B/keel" build "$D/req-many.md" -o "$T/req-many.html" > /dev/null 2>>"$T/req.err"; check "$?" "0" "a doc whose R1 is met by 18 steps builds"
python3 "$T/rows.py" "$T/req-many.html" R1 > "$T/rmany.html"
check "$(grep -o 'class="kp-dep" href="#step-S[0-9]*"' "$T/rmany.html" | wc -l | tr -d ' ')" "18" "…its row names all 18 steps"
has "$B/../ui/plan.css" 'main .kr-row{display:grid;grid-template-columns:44px 60px minmax(0,1fr) fit-content(30%);' \
  "…in a last column that caps at 30% of the row (fit-content), never auto, which sizes to the chips unwrapped and squeezes the sentence"

echo "a requirement's row as req_parse reads it: a settled reply, a plain bullet before, an id twice, a fence"
cat > "$D/req-edges.md" <<'EOF'
# Req edges (design, 2026-11-20)

## Requirements — what is built

- Every requirement below is checked at landing.
- **R1 · must** — First,
  wrapped.

> **Settled.** the owner said why
  - ⚠ a flag on R1
- **R2 · should** — Second.
  ```
  code in it
  ```
  - ✗ against R1
- **R3 · must** — Third.
- **R3 · must** — Third again.

## Action plan — the steps

- **S1 — it** — keel · session `worker` · after: — · meets: R1, R3 · status: not started
EOF
"$B/keel" build "$D/req-edges.md" -o "$T/req-edges.html" > /dev/null 2>>"$T/req.err"; check "$?" "0" "the edges doc builds"
check "$(python3 "$T/rows.py" "$T/req-edges.html" rows)" "R1:must R2:should R3:must R3:must" "every R-line a row: after a plain bullet, past a settled reply at the margin, past a fence, an id written twice"
python3 - "$T/req-edges.html" > "$T/req-edges.out" <<'PY'
import re, sys
h = open(sys.argv[1]).read()
rows = re.findall(r'<li class="kr-row[^"]*"(?: id="req-R\d+")?.*?</li>', h, re.S)
print(" ".join(str(r.count('class="kr-flag')) for r in rows))
print("Settled." in rows[0], "code in it" in rows[1])
print(re.sub(r"<[^>]+>", "", rows[3].split('class="kr-by">')[1]).strip(), "kr-nostep" in rows[3].split(">")[0])
PY
check "$(sed -n 1p "$T/req-edges.out")" "1 1 0 0" "…each keeps its own flag, the one under a settled reply included"
check "$(sed -n 2p "$T/req-edges.out")" "True True" "…the reply and the fence drawn inside their rows"
check "$(sed -n 3p "$T/req-edges.out")" "met byid written twice False" "…an id's second row says it is written twice, never an unmet must"

echo "a component's own slug in meets: its own requirement, on the card as in the row"
mkdir -p "$D/set"
cat > "$D/set/topic-2026-11-20.md" <<'EOF'
# Topic (design, 2026-11-20)

The set: [comp](topic-comp-2026-11-20.md).

## Action plan — the steps

- **S1 — entry step** — keel · session `worker` · after: — · status: not started
EOF
cat > "$D/set/topic-comp-2026-11-20.md" <<'EOF'
# Topic comp (design, 2026-11-20)

Status: proposed — 0 of 0 decisions answered · handed over 2026-11-20

Part of [the topic](topic-2026-11-20.md).

## Requirements — what is built

- **R1 · must** — A thing.

## Action plan — the steps

- **S1 — comp step** — keel · session `worker` · after: — · meets: comp R1 · status: not started
EOF
cat > "$T/slug.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
p = sys.argv[2]
_, _, _, parts, ctx = m.page_parts(open(p).read(), draw=False, path=__import__("pathlib").Path(p))
h = "".join(parts)
print(ctx["reqs"]["slug"], ctx["reqs"]["met"]["R1"], '<a class="kr-chip kr-must" href="#req-R1">comp R1</a>' in h)
PY
check "$(python3 "$T/slug.py" "$B/keel" "$D/set/topic-comp-2026-11-20.md")" "comp ['S1'] True" "…the row met by S1, the card's chip its own R1, jumping to its row"

echo "the carry reads a requirement row's id back: an unchanged row never inherits a gone line's thread"
cat > "$T/carry.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
old = "# C (design, 2026-11-20)\n\n## Summary\n\nIn short: a note still lands under the line it was written on, after a rewording.\n\n## Requirements\n\n- **R4 · must** — A note still lands under the line it was written on.\n"
new = old.replace("In short: a note still lands under the line it was written on, after a rewording.\n\n", "")
page = lambda t: m.render_form(t, "c.md", sheep={"rel": "c.md", "sha": "x", "branch": "b", "read": None, "edit": None})
oldb = m.live_blocks(page(old)[0])
newb = [(sid, v["quote"], v["row"], v["at"]) for sid, v in page(new)[1]["ss"].items()]
gone = next(b[0] for b in oldb if b[1].startswith("In short"))
print("R4" in [b[0] for b in oldb], m.carry_match(oldb, newb, {gone}))
PY
check "$(python3 "$T/carry.py" "$B/keel" 2>&1 | tail -1)" "True {}" "live_blocks reads R4 back, and carry_match gives the gone line's thread no row as its heir"

echo "from a page before R ids (fmt 16): a row inherits only its own requirement's line, never a sibling's that reads alike"
cat > "$T/carry16.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
r1 = "- **R1 · must** — A note pinned to a requirement lands under that requirement after it is reworded."
r2 = "- **R2 · must** — A note pinned to a step lands under that step after it is reworded."
r1b = "- **R1 · must** — A note pinned to a requirement lands under that requirement once it is reworded."
new = [("R1", r1, "", 9)]
print(m.carry_match([("b-22222222", r2, "", 10)], new, {"b-22222222"}),
      m.carry_match([("b-11111111", r1b, "", 9)], new, {"b-11111111"}))
PY
check "$(python3 "$T/carry16.py" "$B/keel" 2>&1 | tail -1)" "{} {'R1': 'b-11111111'}" "a deleted R2's thread is no heir for R1 (0.85 alike); R1's own reworded line carries"

echo "a malformed meets: token is no id on the card, never another doc's; a ✗ after an indented heading is never ⚠ unclear"
cat > "$D/edge-2026-11-21.md" <<'EOF'
# Edge (design, 2026-11-21)

Status: proposed — 0 of 0 decisions answered · handed over 2026-11-21

## Requirements — what is built

- **R1 · must** — First.
  ### Sub
  - ✗ against R2, D1
- **R2 · must** — Second.

## Action plan — the steps

- **S1 — it** — keel · session `worker` · after: — · meets: R1 G1, R2 · status: not started
EOF
cat > "$T/edge.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
p = sys.argv[2]
_, _, _, parts, ctx = m.page_parts(open(p).read(), draw=False, path=__import__("pathlib").Path(p))
h = "".join(parts)
print('<span class="kr-chip kr-bad">R1 G1</span><span class="kp-mt">no R or G id</span>' in h, "kr-ext" in h,
      "⚠ unclear" in h)
PY
check "$(python3 "$T/edge.py" "$B/keel" "$D/edge-2026-11-21.md")" "True False False" "…\`R1 G1\` kr-bad with lint's words; no ⚠ drawn for the ✗ past the heading"

echo "a builder's not met, on the record: the row, the head's filter, the card (keel-requirements S6)"
cat > "$D/nm.md" <<'EOF'
# Not met (design, 2026-11-23)

## Requirements — what is built

- **R1 · must** — A must.
- **R2 · should** — A should.
- **R3 · could** — A could.
- **R4 · could** — Built.

## Action plan — the steps

- **S1 — the cut** — keel draws it · session `worker` · after: — · meets: R1, R2, R4 · status: done 2026-11-23 claude/x
  - A part.
  - not met: R2 — it broke R1's size window,
    so a later step owes it

  - not met: R3 — not asked for
- **S2 — another** — keel draws more · session `worker` · after: S1 · meets: R1 · status: not started

## Open feedback
EOF
"$B/keel" build "$D/nm.md" -o "$T/nm.html" > /dev/null 2>"$T/nm.err"; check "$?" "0" "a doc whose step names requirements not met builds"
lacks "$T/nm.err" "Traceback" "…without an error"
n() { python3 "$T/rows.py" "$T/nm.html" "$@"; }
check "$(n rows)" "R1:must R2:should R3:could R4:could" "every row kept, in the doc's order"
has "$T/nm.html" 'class="kr-row kr-should kr-hasnm"' "a row named not met is marked for its filter"
lacks "$T/nm.html" 'class="kr-row kr-must kr-hasnm"' "…a row met by every step that names it is not"
check "$(n head | sed 's/.*| //')" "2 not met=notmet" "the head counts the rows named not met, a filter as a flag is"
n R2 > "$T/nm2.html"
has "$T/nm2.html" "<p class=\"kr-nmrow\"><span class=\"kr-fm\">not met</span><a class=\"kp-dep\" href=\"#step-S1\">S1</a><span>it broke R1's size window, so a later step owes it</span></p>" \
  "the row says which step did not meet it, and why, its wrapped reason joined"
has "$T/nm2.html" '<a class="kp-dep kr-nmdep" href="#step-S1" title="not met">S1 ✗</a>' "…and its met-by chip says not met"
n R3 > "$T/nm3.html"
has "$T/nm3.html" '<span>not asked for</span>' "a requirement the step never claimed to meet, named not met, says so on its row too"
n R4 > "$T/nm4.html"
lacks "$T/nm4.html" 'kr-nm' "a requirement the step met carries no mark"
n card S1 > "$T/nmc.html"
has "$T/nmc.html" '<a class="kr-chip kr-nm kr-should" href="#req-R2">R2</a>' "the card's Meets chip of a requirement not met is marked"
has "$T/nmc.html" '<a class="kr-chip kr-nm kr-could" href="#req-R3">R3</a>' "…and one named only not met joins the block"
has "$T/nmc.html" "<span class=\"kr-nmw\">not met — it broke R1's size window, so a later step owes it</span>" "…open, it says why"
has "$T/nmc.html" '<li class="kp-nm" data-at="' "the sub-bullet itself is marked among the parts, its note anchor kept"
n card S2 > "$T/nmc2.html"
lacks "$T/nmc2.html" 'kr-nm' "a step that names nothing not met carries no mark"
has "$B/../ui/plan.css" 'html[data-krf="notmet"] .kr-row:not(.kr-hasnm)' "the filter hides every row not named not met"
printf '%s\n' '# Plain' '' '## Action plan' '' '- **S1 — x** · session `worker` · after: — · status: not started' '  - not met: R1 — no section' > "$D/nm-plain.md"
"$B/keel" build "$D/nm-plain.md" -o "$T/nm-plain.html" > /dev/null 2>&1; check "$?" "0" "a not met in a doc with no Requirements section builds"
has "$T/nm-plain.html" '<span class="kr-chip kr-nm kr-bad">R1</span><span class="kp-mt">not in this doc<span class="kr-nmw">not met — no section</span></span>' \
  "…its id is no requirement of the doc, said so on the card"
printf '%s\n' '# Shapes' '' '## Action plan' '' '- **S1 — x** · session `worker` · after: — · status: not started' '  1. not met: R1 — numbered' \
  '- A note under the plan, no step' '  - not met: R1 — under a note' > "$D/nm-shapes.md"
"$B/keel" build "$D/nm-shapes.md" -o "$T/nm-shapes.html" > /dev/null 2>&1; check "$?" "0" "a doc with not met shapes parse never reads builds"
lacks "$T/nm-shapes.html" 'class="kp-nm"' "…and the page marks none parse does not read: a numbered one, one under a plain bullet (S6's finish review)"
cp "$D/nm.md" "$D/nm-step.md"
"$B/keel" step "$D/nm-step.md" S2 done --branch claude/y > /dev/null
check "$(grep -c '^  - not met:' "$D/nm-step.md")" "2" "keel step rewrites the status, never a not met sub-bullet"
mkdir -p "$D/nmset"
printf '%s\n' '# Topic (entry doc, 2026-11-23)' '' 'Parts: [comp](topic-comp-2026-11-23.md)' '' '## Action plan' '' \
  '- **S1 — one** · session `worker` · after: — · meets: comp R1 · status: done 2026-11-23 claude/x' \
  '  - not met: comp R1 — the component must' > "$D/nmset/topic-2026-11-23.md"
printf '%s\n' '# Comp (component doc, 2026-11-23)' '' 'Status: building — 0 of 0 decisions answered · built by entry S1 (1 of 1 done) · handed over 2026-11-23' '' \
  '## Requirements' '' '- **R1 · must** — The component one.' > "$D/nmset/topic-comp-2026-11-23.md"   # a component carries its own Status line
"$B/keel" build "$D/nmset/topic-comp-2026-11-23.md" -o "$T/nmset.html" > /dev/null 2>&1
has "$T/nmset.html" '<span class="kp-dep ext kr-nmdep" title="the set'"'"'s entry: its step, not met">entry S1 ✗</span>' \
  "a component's row marks the entry step that meets it and names it not met"
printf '%s\n' '' '## Action plan' '' '- **S2 — own** · session `worker` · after: — · meets: R1 · status: not started' '  - not met: comp R1 — its own slug' >> "$D/nmset/topic-comp-2026-11-23.md"
"$B/keel" build "$D/nmset/topic-comp-2026-11-23.md" -o "$T/nmset2.html" > /dev/null 2>&1
python3 "$T/rows.py" "$T/nmset2.html" card S2 > "$T/nmset2c.html"
check "$(grep -o 'class="kr-chip[^"]*" href="#req-R1"' "$T/nmset2c.html" | sort -u)" 'class="kr-chip kr-nm kr-must" href="#req-R1"' \
  "a card's meets: R1 and not met: <own slug> R1 are one chip, marked (S6's finish review)"

CHROME="$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; print(L("m", sys.argv[1]).load_module().chrome_path() or "")' "$B/keel" 2>/dev/null)"
# A binary on disk need not be runnable in this session (for example Chrome aborts under a
# process sandbox). Probe a trivial page first, separately from every assertion on the Course.
# The optional browser cases skip only when this baseline cannot render; a Course probe that
# fails after a working baseline still fails the suite.
if [ "$(uname -s)" = Darwin ] && [ -n "$CHROME" ] && [ -x "$CHROME" ]; then
  python3 - "$CHROME" "$T" > "$T/chrome-start.out" 2> "$T/chrome-start.err" <<'PY'
import os, signal, subprocess, sys, time
from pathlib import Path
root = Path(sys.argv[2]).resolve()
page = root / "chrome-start.html"
page.write_text('<!doctype html><body><script>addEventListener("load",function(){setTimeout(function(){'
                'var p=document.createElement("pre");p.id="baseline";p.textContent="ready";'
                'document.body.appendChild(p);},300);});</script></body>')
cmd = [sys.argv[1], "--headless=new", "--disable-gpu", "--no-first-run", "--use-mock-keychain",
       "--user-data-dir=" + str(root / "chrome-start-profile"), "--virtual-time-budget=6000",
       "--dump-dom", page.as_uri()]
dom, errors = root / "chrome-start.dom", root / "chrome-start-browser.err"
with dom.open("wb") as stdout, errors.open("wb") as stderr:
    try:
        process = subprocess.Popen(cmd, stdout=stdout, stderr=stderr, start_new_session=True)
    except OSError as err:
        print("Chrome could not start: " + type(err).__name__)
        sys.exit(3)
    try:
        end = time.monotonic() + 90  # run()'s own bound
        while time.monotonic() < end:
            out = dom.read_bytes()
            if b'<pre id="baseline">ready</pre>' in out and b'</html>' in out:
                break  # some Mac Chrome builds render but never exit with a fresh profile
            if process.poll() is not None:
                break
            time.sleep(.1)
        out = dom.read_bytes()
        ready = b'<pre id="baseline">ready</pre>' in out and b'</html>' in out
        if not ready:
            print("Chrome baseline did not render within 90 seconds (exit %s)" % process.poll())
            sys.stderr.buffer.write(errors.read_bytes())
            sys.exit(3)
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass  # gone, or (macOS) a group left with only zombies answers EPERM
        process.wait()
PY
  chrome_rc=$?
  if [ "$chrome_rc" != 0 ]; then
    cat "$T/chrome-start.out"; cat "$T/chrome-start.err" >&2
    [ "$chrome_rc" = 3 ] || check "$chrome_rc" 0 "the Chrome startup probe runs"
    echo "SKIP course-browser — Chrome's baseline page did not render here, so every Course browser case is skipped"
    CHROME=""
  fi
fi
# run <name> <probe js> <url> <width> [<height>]: the page with a probe whose log lands in <pre id="probe">, read back
run() {
  local page="${3%%\?*}" q=""; [ "$page" != "$3" ] && q="?${3#*\?}"
  python3 - "$page" "$T/$1.html" "$2" <<'PY'
import sys
h = open(sys.argv[1]).read()
probe = ("<script>addEventListener('load',function(){setTimeout(function(){var log=[],$=function(i){return document.getElementById(i);};"
         "var done=function(){var t=log.join(' | ');if(window.parent!==window)parent.postMessage({probe:t},'*');"
         "var p=document.createElement('pre');p.id='probe';p.textContent=t;document.body.appendChild(p);};try{" + sys.argv[3] +
         "}catch(e){log.push('ERROR '+e.message);done();}},300);});</script>")
open(sys.argv[2], "w").write(h + probe)
PY
  local url="file://$T/$1.html$q" w="$4" h="${5:-900}"
  if [ "$w" -lt 500 ]; then   # a true phone width: headless Chrome lays a narrower window out at 500, so a frame of it
    printf '<!doctype html><body style="margin:0"><iframe src="%s" style="width:%spx;height:%spx;border:0"></iframe><script>addEventListener("message",function(e){var p=document.createElement("pre");p.id="probe";p.textContent=e.data.probe;document.body.appendChild(p);});</script></body>' \
      "$url" "$w" "$h" > "$T/$1-frame.html"
    url="file://$T/$1-frame.html"; w=500
  fi
  local ud="$T/ud-$1" end=$((SECONDS + 90)) cp
  "$CHROME" --headless=new --disable-gpu --no-first-run --use-mock-keychain --user-data-dir="$ud" --virtual-time-budget=6000 --hide-scrollbars \
    --window-size="$w,$h" --dump-dom "$url" 2> "$T/$1.chrome.err" > "$T/$1.dom" & cp=$!
  while [ "$SECONDS" -lt "$end" ]; do grep -q '<pre id="probe">' "$T/$1.dom" 2>/dev/null && grep -q '</html>' "$T/$1.dom" && break; kill -0 "$cp" 2>/dev/null || break; sleep 0.1; done
  kill "$cp" 2>/dev/null; sleep 0.3; kill -0 "$cp" 2>/dev/null && kill -KILL "$cp" 2>/dev/null; wait "$cp" 2>/dev/null
  local probe
  probe="$(sed -n 's/.*<pre id="probe">\([^<]*\)<.*/\1/p' "$T/$1.dom")"
  if [ -z "$probe" ]; then
    echo "course: Chrome produced no probe for $1 (DOM: $T/$1.dom; stderr: $T/$1.chrome.err)" >&2
    head -5 "$T/$1.chrome.err" >&2
    return 1
  fi
  printf '%s\n' "$probe"
}
if [ "$(uname -s)" != Darwin ] || [ -z "$CHROME" ] || [ ! -x "$CHROME" ]; then
  echo "  skip the page in Chrome: no usable headless Chrome on this Mac, or not a Mac"
else
  echo "the page in Chrome"
  # what the first screen shows (G7), whether each buoy is drawn, the contents and its toggle, and the text's contrast
  SEE='var vis=function(e){var r=e.getBoundingClientRect(),s=getComputedStyle(e);return s.display!=="none"&&s.visibility!=="hidden"&&r.width>0&&r.bottom<=innerHeight&&r.top>=0;};
    var bs=[].slice.call(document.querySelectorAll(".sbuoy"));
    log.push(bs.filter(vis).length+"/"+bs.length+" buoys on the first screen, "+bs.filter(function(b){return /<svg/.test(b.innerHTML);}).length+" drawn");
    log.push(vis($("dsum"))?"summary on the first screen":"summary below");
    log.push(getComputedStyle($("toc")).display==="none"?"no contents column":"contents column");
    var cb=document.querySelector(".contents-btn");log.push(getComputedStyle(cb).display==="none"?"no toggle":"toggle");
    var lum=function(c){var m=c.match(/[\d.]+/g).slice(0,3).map(function(v){v=v/255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4);});return .2126*m[0]+.7152*m[1]+.0722*m[2];};
    var bg=getComputedStyle(document.body).backgroundColor,worst=99,who="";
    ["main.cdoc > p",".toc-l > li > a",".toc-l .tq a",".dsum",".rows dt",".rows dd",".cdoc > h2 .h2s",".cdoc > h2"].forEach(function(sel){var e=document.querySelector(sel);if(!e)return;
      var a=lum(getComputedStyle(e).color),b=lum(bg),r=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);if(r<worst){worst=r;who=sel;}});
    log.push(getComputedStyle($("cstrip")).display==="none"?"no strip":"strip");
    log.push(worst>=4.5?"contrast ≥ 4.5":"contrast "+worst.toFixed(2)+" at "+who);
    var imgs=[].slice.call(document.querySelectorAll(".cdoc .fig img")),mw=document.querySelector("main.cdoc").clientWidth;
    log.push(imgs.length===2&&imgs.every(function(img){var r=img.getBoundingClientRect();return Math.abs(r.width-mw)<=1&&img.naturalWidth>0&&Math.abs(r.height-r.width*img.naturalHeight/img.naturalWidth)<=1;})?"figures at the column width":"figure width or aspect ratio lost");
    done();'
  for th in light dark; do
    IFS='|' read -ra got <<< "$(run "wide-$th" "$SEE" "$T/page.html?theme=$th" 1440)"; g() { echo "${got[$1]-}" | sed 's/^ *//; s/ *$//'; }
    check "$(g 0) · $(g 1)" "3/3 buoys on the first screen, 3 drawn · summary on the first screen" "G7 at 1440, $th: every decision's buoy and the summary's next open on the first screen"
    check "$(g 2) · $(g 3)" "contents column · no toggle" "…the contents column beside the doc, no toggle"
    check "$(g 5)" "contrast ≥ 4.5" "…the text at 4.5:1 or more on the ground"
    check "$(g 6)" "figures at the column width" "…both wide and tall figures fill the reading column, with their aspect ratios intact"
    IFS='|' read -ra got <<< "$(run "tablet-$th" "$SEE" "$T/page.html?theme=$th" 720)"
    check "$(g 0) · $(g 1) · $(g 2) · $(g 3)" "3/3 buoys on the first screen, 3 drawn · summary on the first screen · no contents column · toggle" \
      "G7 at 720, $th: every buoy and the summary on the first screen; the contents behind a toggle"
    check "$(g 5) · $(g 6)" "contrast ≥ 4.5 · figures at the column width" "…the text's contrast and both figures' width and proportions"
    IFS='|' read -ra got <<< "$(run "phone-$th" "$SEE" "$T/page.html?theme=$th" 390 844)"
    check "$(g 0) · $(g 2) · $(g 3)" "3/3 buoys on the first screen, 3 drawn · no contents column · toggle" "G7 in a true 390 frame, $th: every buoy on the first screen; the contents behind a toggle"
    check "$(g 5)" "contrast ≥ 4.5" "…the text at 4.5:1 or more"
    check "$(g 6)" "figures at the column width" "…both figures fill the phone column without a height cap shrinking their content"
  done
  IFS='|' read -ra got <<< "$(run embed "$SEE" "$T/page.html?embed=1" 1440)"
  check "$(g 2) · $(g 4)" "no contents column · no strip" "framed (?embed=1): no contents column and no strip of its own"
  ACT='var st=function(i){return document.querySelector("[data-sb="+i+"]").getAttribute("data-st");};
    log.push(st("D1")+" "+st("D2"));
    document.querySelector("#card-D1 button.opt[data-letter=A]").click();
    setTimeout(function(){log.push(st("D1")+" "+$("dsum-open").textContent);
      document.querySelector(".contents-btn").click();log.push(($("ctoc").classList.contains("on")?"contents open":"contents shut")+(getComputedStyle($("kbar")).visibility==="hidden"?"":" under the bar"));
      $("ctoc").querySelector("[data-goq=D3]").click();log.push(($("ctoc").classList.contains("on")?"still open ":"closed ")+(KDC.K.cur()?KDC.K.cur().dataset.id:"-"));
      document.body.dispatchEvent(new KeyboardEvent("keydown",{key:"?",bubbles:true,cancelable:true}));log.push($("ksheet").classList.contains("on")?"sheet open":"sheet shut");
      KDC.K.focus($("card-D2"),"B",false);var kd=function(k){document.body.dispatchEvent(new KeyboardEvent("keydown",{key:k,bubbles:true,cancelable:true}));};
      kd("Enter");kd("Enter");kd("j");log.push(JSON.stringify($("ans-D2").value)+" "+(KDC.K.cur()?KDC.K.cur().dataset.id:"-"));
      document.body.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true,cancelable:true}));log.push($("ksheet").classList.contains("on")?"sheet open":"sheet shut");
      var th=document.documentElement.dataset.theme;document.querySelector("[data-act=theme]").click();log.push(th+"→"+document.documentElement.dataset.theme);
      document.body.dispatchEvent(new KeyboardEvent("keydown",{key:"?",bubbles:true,cancelable:true}));document.activeElement.blur();
      var cc=new KeyboardEvent("keydown",{key:"c",metaKey:true,bubbles:true,cancelable:true});document.body.dispatchEvent(cc);
      var tb=new KeyboardEvent("keydown",{key:"Tab",bubbles:true,cancelable:true});document.body.dispatchEvent(tb);
      log.push((cc.defaultPrevented?"copy cancelled":"copy passes")+" "+document.activeElement.id);
      done();},120);'
  IFS='|' read -ra got <<< "$(run act "$ACT" "$T/page.html?theme=light" 390 844)"
  check "$(g 0)" "safe irreversible" "each buoy drawn as its tier"
  check "$(g 1)" "picked 2 open · next open: D2 ↓" "a pick settles its buoy and the summary moves on to the next open one"
  check "$(g 2) · $(g 3)" "contents open · closed D3" "the toggle opens the contents; a decision in it closes them and takes the keys there"
  check "$(g 4) · $(g 6)" "sheet open · sheet shut" "? opens the keys and how-to sheet, Esc shuts it"
  check "$(g 5)" '"" D2' "…and while it is open no key reaches the decision behind it (Return twice confirms nothing, J moves nothing)"
  check "$(g 7)" "light→dark" "the theme button switches the theme"
  check "$(g 8)" "copy passes ksheet" "…the sheet open, focus on the body (a click on its text): ⌘C passes, Tab goes into the sheet"
  # spacesheep's corners (beta ddc57ce, 2026-11-14): a round button at the bottom left, x 16-68 and 16-68 up, and the
  # right-hand stack, x W-68 to W-16 and 16-132 up; each zone is its 84 px column up to the top of its buttons
  CORNER='var W=innerWidth,H=innerHeight,b=$("savebar").getBoundingClientRect(),sv=$("save").getBoundingClientRect();
    var over=function(z){return b.left<z[2]&&b.right>z[0]&&b.top<z[3]&&b.bottom>z[1];};
    log.push(b.bottom<=H&&b.bottom>=H-90?"stuck at the bottom":"not at the bottom: "+Math.round(b.top)+"-"+Math.round(b.bottom)+" of "+H);
    log.push(over([0,H-68,84,H])?"over the left corner":"left corner clear");
    log.push(over([W-84,H-132,W,H])?"over the right corner":"right corner clear");
    log.push(sv.width>0&&sv.left>=b.left&&sv.right<=b.right&&b.left>=0&&b.right<=W?"Save whole":"Save clipped at "+Math.round(sv.right)+" of "+W);
    done();'
  for th in light dark; do
    for wh in 1440:900 900:900 390:844; do
      IFS='|' read -ra got <<< "$(run "corner-${wh%%:*}-$th" "$CORNER" "$T/sheep-long.html?theme=$th" "${wh%%:*}" "${wh##*:}")"
      check "$(g 0) · $(g 1) · $(g 2) · $(g 3)" "stuck at the bottom · left corner clear · right corner clear · Save whole" \
        "the spacesheep page at ${wh%%:*}, $th: the save strip at the bottom clears both corner buttons, Save whole"
    done
  done
  # a requirement met by 18 steps (keel-metby-column, 2026-11-22): at a desk's width the "met by" column stays within
  # 30% of the row and its chips wrap onto several lines, so the sentence keeps the rest of the row
  MANY='var row=document.querySelector("#req-R1"),by=row.querySelector(".kr-by"),tx=row.querySelector(".kr-text");
    var rw=row.getBoundingClientRect().width,bw=by.getBoundingClientRect().width,tw=tx.getBoundingClientRect().width;
    var tops={};[].forEach.call(by.querySelectorAll(".kp-dep"),function(a){tops[Math.round(a.getBoundingClientRect().top)]=1;});
    log.push(bw<=rw*0.3+1?"met by within 30%":"met by "+Math.round(100*bw/rw)+"% of the row");
    log.push(Object.keys(tops).length>1?"chips wrap":"chips on one line");
    log.push(tw>=bw?"sentence at least as wide":"sentence "+Math.round(tw)+" px beside "+Math.round(bw));
    done();'
  for th in light dark; do
    IFS='|' read -ra got <<< "$(run "many-$th" "$MANY" "$T/req-many.html?theme=$th" 1440)"
    check "$(g 0) · $(g 1) · $(g 2)" "met by within 30% · chips wrap · sentence at least as wide" \
      "a requirement met by 18 steps at 1440, $th: its met-by column within 30% of the row, the chips wrapped, the sentence the wider"
  done
fi
[ "$fails" -eq 0 ] && { echo "course: all passed"; exit 0; }
echo "course: $fails failed"; exit 1

#!/usr/bin/env bash
# Tests for the overlay's keel/never-mirrored list (private-scope-sheep, docs/sheep-teams-2026-11-03.md D3): a path
# it names gets no page, a Team-granted scope's included (page_team), the rest of that repo still does; a whole-repo
# reader counts the repo as fenced; a listed file in an open repo too; a list that does not read fences every page;
# `keel sheep` refuses a listed doc before any CLI call, and `keel line` owes its space link for that reason.
# A scratch config dir and projects folder, a stand-in CLI that only logs; nothing leaves the machine.
#   bash modules/keel/tests/never_mirrored.sh
set -u
T=$(mktemp -d) || exit 1
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
T=$(cd "$T" && pwd -P) || exit 1
. "$(dirname "$0")/config.sh"; keel_config "$T/config"; keel_git_config "$T/git-config"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
# keel line owes no form in an unattended run: the suite judges an attended plan (keel.sh says why)
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SESSION_ID CLAUDE_HOOK_NO_SHEEP
unset CLAUDE_REPOS_JSON CLAUDE_PROJECT_DIR SHEEP_POLICY_HOME BASH_ENV CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
export NO_PROXY="${NO_PROXY:+$NO_PROXY,}127.0.0.1,localhost" no_proxy="${no_proxy:+$no_proxy,}127.0.0.1,localhost"
MCP_PID=""
trap '[ -n "$MCP_PID" ] && kill "$MCP_PID" 2>/dev/null; rm -rf "$T"' EXIT
fails=0
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"

# a confidential scope `s` over `crew` with a Team, and an open repo `open`
export HOME="$T/hm"; P="$T/projects"; mkdir -p "$HOME" "$P"
printf '%s\n' "$P" > "$(cfg_own regatta/projects)"
mkdir -p "$(cfg_own wharf)" "$(cfg_own keel)"
cat > "$(cfg_own wharf/repos.json)" <<'JSON'
{"repos": {"crew": {}, "open": {}},
 "scopes": {"s": {"file": "s", "repos": ["crew"], "confidential": true, "sheep": {"publish": "pages", "team": "t-crew"}},
            "o": {"file": "o", "repos": ["open"]}}}
JSON
for r in crew open; do
  git init -q -b claude/t "$P/$r"; mkdir -p "$P/$r/docs/me"
  printf '# %s doc\n\n- **D1 — Ship it?** Body.\n  - A — yes\n  - B — no\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n\n---\n' "$r" > "$P/$r/docs/d.md"
  cp "$P/$r/docs/d.md" "$P/$r/docs/me/m.md"
  git -C "$P/$r" add -A; git -C "$P/$r" commit -qm doc
done
mkdir -p "$T/ss/bin"; printf '#!/bin/sh\necho "$*" >> "%s"\necho 1.36.2\n' "$T/cli.log" > "$T/ss/bin/spacesheep"; chmod +x "$T/ss/bin/spacesheep"
cat > "$T/ss/mcp.py" <<'PY'
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(401); self.end_headers(); self.wfile.write(b"{}")
    def do_POST(self):
        if self.path.startswith("/api/"):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.send_response(404); self.end_headers(); self.wfile.write(b"{}"); return
        m = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "id" not in m: self.send_response(202); self.end_headers(); return
        if m["method"] == "initialize":
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Mcp-Session-Id", "s-1"); self.end_headers()
            self.wfile.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": {}}).encode()); return
        n = m["params"]["name"]
        with open(sys.argv[2], "a") as f:
            f.write(n + "\n")
        txt = '{"events": [], "next_after": 0}' if n == "live_events" else '{"comments": []}' if n == "list_comments" else '{"ok": true}'
        res = {"jsonrpc": "2.0", "id": m["id"], "result": {"content": [{"type": "text", "text": txt}]}}
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        self.wfile.write(("event: message\ndata: %s\n\n" % json.dumps(res)).encode())
s = HTTPServer(("127.0.0.1", 0), H); open(sys.argv[1], "w").write(str(s.server_address[1])); s.serve_forever()
PY
: > "$T/mcp.log"
python3 "$T/ss/mcp.py" "$T/ss/port" "$T/mcp.log" & MCP_PID=$!; disown "$MCP_PID"
for _ in $(seq 50); do [ -s "$T/ss/port" ] && break; sleep 0.1; done
export MEMO_SHEEP_APP="http://127.0.0.1:$(cat "$T/ss/port")" MEMO_SHEEP_MCP="http://127.0.0.1:$(cat "$T/ss/port")/mcp"   # a redeploy reads the page's room and comments
export MEMO_SHEEP_BIN="$T/ss/bin/spacesheep" MEMO_SHEEP_STATE="$T/sheep-state" SPACESHEEP_KEY=ss_t SPACESHEEP_CONFIG_DIR="$T/ss-config"
export REGATTA_SHEEP_DIR="$T/budget" MEMO_STATE_DIR="$T/state" KEEL_CACHE_DIR="$T/keel-cache" KEEL_MERMAID_FETCH=0
kk() { python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); print(eval(sys.argv[2], {"m": m}))' "$B/keel" "$1"; }

echo "keel/never-mirrored — the overlay's own list"
check "$(kk "m.page_team('$P/crew/docs/me/m.md', 'crew', 'docs/me/m.md')")" "{'publish': 'pages', 'team': 't-crew'}" "no list: the scope's doc in a sub-folder gets its Team"
printf 'crew/docs/me/\n' > "$(cfg_own keel/never-mirrored)"
check "$(kk "m.page_team('$P/crew/docs/me/m.md', 'crew', 'docs/me/m.md')")" "None" "a listed folder gets no Team page, the scope's block notwithstanding"
check "$(kk "m.never_mirrored('crew', 'docs/me/m.md')")" "crew/docs/me/m.md is in keel/never-mirrored (crew/docs/me/) — it is never mirrored" "…and never_mirrored says why"
check "$(kk "m.page_team('$P/crew/docs/d.md', 'crew', 'docs/d.md')")" "{'publish': 'pages', 'team': 't-crew'}" "…the rest of the repo still goes to its Team"
: > "$T/cli.log"; m0=$(wc -l < "$T/mcp.log" | tr -d ' ')
"$B/keel" sheep "$P/crew/docs/me/m.md" > "$T/o1" 2>&1; rc=$?
check "$rc:$(wc -c < "$T/cli.log" | tr -d ' '):$(wc -l < "$T/mcp.log" | tr -d ' ')" "1:0:$m0" "keel sheep refuses a listed doc before any CLI or MCP call"
has "$T/o1" "is in keel/never-mirrored" "…naming the list"
check "$(kk "m.line_plan('$P/crew/docs/me/m.md')['owed']['space']" | grep -c 'keel/never-mirrored')" "1" "keel line owes its space link for the same reason"
cond() { kk "[(c[1], bool(c[0])) for c in (m.condition_fence('$P/open'), m._conditions().refusal(m, 'open'))]"; }
printf '/abs/x\n' > "$(cfg_own keel/never-mirrored)"
check "$(cond)" "[(False, True), (False, True)]" "a list that does not read refuses the conditions judge for this pass only"
printf 'open\n' > "$(cfg_own keel/never-mirrored)"
check "$(kk "m._conditions().refusal(m, 'open')[1]")" "True" "…a repo listed whole, for good"
printf 'open/docs/D.md   # a note beside it\n# a comment of words\n(and another one)\n' > "$(cfg_own keel/never-mirrored)"
check "$(kk "bool(m.never_mirrored('open', 'docs/d.md')), bool(m.never_mirrored('open', 'docs/e.md')), m.listed_trouble()")" "(True, False, None)" "a listed file, case-folded, its note cut; a comment line of words lists nothing"
check "$(kk "m.never_mirrored('open', '')")" "None" "…and a path inside an open repo never walls the repo's whole-repo readers"
printf 'nest\n' > "$(cfg_own keel/never-mirrored)"
check "$(kk "bool(m.never_mirrored('nest', '')), bool(m.never_mirrored('group/nest', '')), m.never_mirrored('/x/nest', ''), m.never_mirrored('nest/other', '')")" "(True, True, None, None)" "a nested repo listed by its folder's name is fenced by its registry key too (a promise's source), never by a path's last part"
printf 'open\n' > "$(cfg_own keel/never-mirrored)"
check "$(kk "bool(m.never_mirrored('open', '')), bool(m.never_mirrored('open', 'docs/e.md')), m.fence_stands(m.never_mirrored('open', ''))")" "(True, True, True)" "a line naming the repo itself fences it whole, for good"
for bad in "/abs/crew/docs/me/" "~acct-a/crew/docs/me/" "./crew/docs/me/" "crew/docs/me/*" "crew/../open/docs" "crew/docs/me two" "crew//docs/me/" "crew/./docs/me/" "crew/docs/me/." "crew/docs/me/#x" "#" "#open/docs/e.md" "(open/docs/f.md)" "crew/docs/{me,x}/" "crew/docs/!me" "crew/docs/plan (draft).md" "crew/docs/plan #2.md" \
    "crew/docs/Board (private)/" "crew/docs/Notes #2/" "crew/docs/plan.v2 (draft).md" \
    "crew/docs/Board (private)/ # keep home" "crew/docs/plan (draft).md (keep home)" "crew/docs/plan.final (draft).md" "crew/docs/plan #2 final.md # keep home" \
    "crew/docs/Board (private)/ - keep home" "crew/docs/acme.com (nda)/terms.md"; do
  printf '%s\n' "$bad" > "$(cfg_own keel/never-mirrored)"
  check "$(kk "m.page_team('$P/crew/docs/me/m.md', 'crew', 'docs/me/m.md'), m.never_mirrored('open', 'docs/e.md')" | grep -c "^(None, .keel/never-mirrored does not read (the line")" "1" "a line that is no <repo>/<path> ($bad) fences every page, naming it"
done
check "$(kk "m.fence_unread(None, '$P/open', 'open@claude/t:docs/d.md')" | grep -c 'does not read')" "1" "…and fence_unread reads it as a fence that does not read (run it again), not a standing one"
check "$(kk "m.fence_stands(m.never_mirrored('open', ''))")" "False" "…which fence_stands holds for this pass only"
printf 'open/docs/d.md  # see docs/x.md\nopen/docs/me/ (as docs/y.md)\nopen/docs/me2 # the vault\n' > "$(cfg_own keel/never-mirrored)"
printf 'open/docs/d.md  # kept by docs/legal/\nopen  # me/ and memory/\ncrew/docs/talk.mp4 # see notes.md\n' >> "$(cfg_own keel/never-mirrored)"
check "$(kk "len(m.never_entries()[0]), m.listed_trouble()")" "(6, None)" "an ordinary note is cut, one naming a file or ending in a folder included, after a file's, a folder's or a repo's entry"
for first in "#" "#keeps" "(vault"; do
  printf 'crew/docs/me/\n%s\ncrew-two\nnotes\n' "$first" > "$(cfg_own keel/never-mirrored)"
  check "$(kk "m.never_mirrored('open', 'docs/e.md'), m.never_mirrored('crew-two', '')" | grep -c "the line .$first. is no.*the line .$first. is no")" "1" "a row's note split one word a line ($first …, the bootstrap's shape) fences every page, never its words as repos"
done
rm -f "$(cfg_own keel/never-mirrored)"; ln -s "$T/gone/never-mirrored" "$(cfg_own keel/never-mirrored)"
check "$(kk "m.never_mirrored('open', 'docs/e.md'), m.listed_trouble()")" "('keel/never-mirrored does not read (a link whose target is missing) — nothing is mirrored until it does', 'keel/never-mirrored does not read (a link whose target is missing)')" "a link whose target is gone is unreadable, not absent: every page is fenced"
rm -f "$(cfg_own keel/never-mirrored)"; mv "$(cfg_own keel)" "$(cfg_own keel-away)"; ln -s "$T/gone/keel" "$(cfg_own keel)"
check "$(kk "m.never_mirrored('open', 'docs/e.md')")" "keel/never-mirrored does not read (a link whose target is missing) — nothing is mirrored until it does" "…a gone link above the key is unreadable too, never an empty list"
check "$(kk "m.page_team('$P/crew/docs/me/m.md', 'crew', 'docs/me/m.md')")" "None" "…and the listed folder's Team page stays refused"
rm -f "$(cfg_own keel)"; mv "$(cfg_own keel-away)" "$(cfg_own keel)"
rm -f "$(cfg_own keel/never-mirrored)"; mkdir "$(cfg_own keel/never-mirrored)"
check "$(kk "m.never_mirrored('open', 'docs/e.md')")" "keel/never-mirrored does not read (Is a directory) — nothing is mirrored until it does" "a list that does not read fences every page"
check "$(kk "m.page_team('$P/crew/docs/d.md', 'crew', 'docs/d.md')")" "None" "…a Team page included"
check "$(kk "m.fence_unread(None, '$P/open', 'open@claude/t:docs/d.md')" | grep -c 'does not read (Is a directory)')" "1" "…and fence_unread says so, so a pull says run it again rather than refusing an open page's Saves"
rmdir "$(cfg_own keel/never-mirrored)"
# a Team doc that holds one id twice: the link's plan answers with an entry listed as it does with none (sheep refuses the doc itself)
{ cat "$P/crew/docs/d.md"; tail -n +2 "$P/crew/docs/d.md"; } > "$P/crew/docs/twice.md"
git -C "$P/crew" add -A; git -C "$P/crew" commit -qm twice
cat > "$T/twice-id.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("m", sys.argv[1]).load_module()
plan = m.line_plan(sys.argv[2])
print({k: str(v) for k, v in plan["owed"].items()}, m.line_findings("", sys.argv[2], plan))
PY
none=$(python3 "$T/twice-id.py" "$B/keel" "$P/crew/docs/twice.md" 2>&1 | tail -1)
printf 'open/docs/zz/\n' > "$(cfg_own keel/never-mirrored)"
check "$(python3 "$T/twice-id.py" "$B/keel" "$P/crew/docs/twice.md" 2>&1 | tail -1)" "$none" "a Team doc with an id twice keeps its line's plan and findings once the key has an entry"
check "$(printf '%s' "$none" | grep -c "'space': 'None'")" "1" "…which owe its Team page"
rm -f "$(cfg_own keel/never-mirrored)"
# the landing review's cases: an accent spelled two ways, a path holding the fence's own words, a listed figure, a page already up
printf 'open/docs/\303\251.md\nopen/docs/odd/\n' > "$(cfg_own keel/never-mirrored)"
check "$(kk "bool(m.never_mirrored('open', 'docs/e\\u0301.md')), bool(m.never_mirrored('open', 'docs/\\u00e9.md')), bool(m.never_mirrored('open', 'docs/e.md'))")" "(True, True, False)" "a listed name with an accent is fenced composed or decomposed"
check "$(kk "bool(m.never_mirrored('open', 'docs/odd/do not read.md')), m.fence_unread(None, '$P/open', 'open@claude/t:docs/odd/do not read.md')")" "(True, None)" "a listed doc whose name holds the unread fence's words is a standing fence"
cat > "$T/figs.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("m", sys.argv[1]).load_module()
top = m.Path(sys.argv[2]) / "open"
svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><text>%s</text></svg>'
(top / "docs/me/in").mkdir(parents=True, exist_ok=True)
(top / "docs/me/in/listed.svg").write_text(svg % "sealedword")
(top / "docs/me/free.svg").write_text(svg % "openword")
os.symlink("in/listed.svg", str(top / "docs/me/link.svg"))
(top / "docs/me/in/deep").mkdir()
(top / "docs/me/in/deep/k.svg").write_text(svg % "deepword")
os.symlink("in/deep", str(top / "docs/me/x"))   # a linked folder: `x/..` is docs/me/in, never docs/me
text = (top / "docs/d.md").read_text() + "\n![one](me/in/listed.svg)\n\n![two](me/free.svg)\n\n![three](me/link.svg)\n"
(top / "docs/me.md").write_text(text)
m.git(top, "add", "-A"); m.git(top, "commit", "-qm", "figs")
seen = {}
def page(body, name, meta, figs=None, deadline=None):
    seen["figs"] = figs
    raise m.Stop("seen")
m.sheep_page = page
def deploy(**kw):
    seen.clear()
    try:
        m.sheep(kw.pop("memo", None), **kw)
    except m.Stop as e:
        if str(e) != "seen":
            print("stopped:", e)
    r = seen["figs"]
    return [r(x)[1] if r(x)[0] is None else "openword" in r(x)[0] for x in ("me/in/listed.svg", "me/free.svg")], r
got, read = deploy(memo=str(top / "docs/me.md"))
print("checkout", got, read("me/link.svg")[1])
print("climb", read("me/x/k.svg"), read("me/x/../listed.svg"))
print("climb-home", "sealedword" in (m.figs_on_disk(top / "docs/me.md")("me/x/../listed.svg")[0] or ""))
sha = m.git(top, "rev-parse", "HEAD").stdout.strip()
print("blob", deploy(src={"top": top, "branch": "claude/t", "rel": "docs/me.md", "slug": None, "key": "open@claude/t:docs/me.md",
                          "repo": "open", "text": text, "sha": sha, "figs": m.figs_in_git(top, "HEAD", "docs/me.md")})[0])
none = {"top": top, "branch": "claude/t", "rel": "docs/me.md", "slug": None, "key": "open@claude/t:docs/me.md",
        "repo": "open", "text": text, "sha": sha, "figs": {}}   # helm's backlog Course: no figure reader
seen.clear()
try:
    m.sheep(None, src=none)
except m.Stop:
    pass   # page()'s own
print("empty", seen["figs"], m.figure_check(seen["figs"], "me/free.svg")[1])
print("home", "sealedword" in (m.figs_on_disk(top / "docs/me.md")("me/in/listed.svg")[0] or ""))
PY
printf 'open/docs/me/in/\n' > "$(cfg_own keel/never-mirrored)"
python3 "$T/figs.py" "$B/keel" "$P" > "$T/figs.out" 2> "$T/figs.err" || cat "$T/figs.err"
check "$(grep '^checkout' "$T/figs.out")" "checkout ['in keel/never-mirrored', True] in keel/never-mirrored" "a listed figure stays out of an unlisted doc's page, through a link too; its neighbour is inlined"
check "$(grep '^blob' "$T/figs.out")" "blob ['in keel/never-mirrored', True]" "…on the road that deploys a branch's blob too"
check "$(grep '^climb ' "$T/figs.out")" "climb (None, 'in keel/never-mirrored') (None, 'in keel/never-mirrored')" "…and through a linked folder, a .. after it included: judged by the file read"
check "$(grep '^climb-home' "$T/figs.out")" "climb-home True" "…which is the listed figure"
check "$(grep '^empty' "$T/figs.out")" "empty {} no doc folder to read it from" "an empty reader (helm's backlog Course) stays empty: an image line shows its missing line, never a crash"
check "$(grep '^home' "$T/figs.out")" "home True" "…and the local forms still show it"
# round 1's review: the file read may lie in another checkout, or in none; and a page already up when its figure is listed
cat > "$T/far.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("m", sys.argv[1]).load_module()
P, wt, loose = m.Path(sys.argv[2]), m.Path(sys.argv[3]), m.Path(sys.argv[4])
top = P / "open"
svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><text>%s</text></svg>' % "sealedword"
(P / "crew/docs/me/s.svg").write_text(svg)
loose.mkdir()
(loose / "s.svg").write_text(svg)
m.git(top, "worktree", "add", "-q", "-b", "claude/w", str(wt))
def shown(root, stem, target, name):
    os.symlink(str(target), str(root / "docs" / stem))
    doc = root / "docs" / (stem + ".md")
    read = m.figs_unlisted(m.figs_on_disk(doc), "open", "docs/%s.md" % stem, root)
    return "sealedword" in (read("%s/%s" % (stem, name))[0] or "")
print("far", shown(top, "w", "../../crew/docs/me", "s.svg"), shown(wt, "pub", P / "open/docs/me/in", "listed.svg"),
      shown(top, "n", loose, "s.svg"), shown(top, "ok", "../../crew/docs/free", "s.svg"))
PY
mkdir -p "$P/crew/docs/free"; printf '<svg xmlns="http://www.w3.org/2000/svg"><text>sealedword</text></svg>' > "$P/crew/docs/free/s.svg"
printf 'open/docs/me/in/\ncrew/docs/me/\n' > "$(cfg_own keel/never-mirrored)"
check "$(python3 "$T/far.py" "$B/keel" "$P" "$T/wt" "$T/loose" 2>&1 | tail -1)" "far False False False True" "a figure folder linked into another repo, from a worktree into the main checkout or out of every checkout is judged where the file lies; a free one is inlined"
cat > "$T/stale.py" <<'PY'
import os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("m", sys.argv[1]).load_module()
doc, key = m.Path(sys.argv[2]) / "open/docs/me.md", "open@claude/t:docs/me.md"
top = m.Path(sys.argv[2]) / "open"
sha = m.git(top, "log", "-1", "--format=%H", "--", "docs/me.md", "docs/me").stdout.strip()
url = "https://spacesheep.dev/@x/me"
def page(*a, **k):
    raise m.Stop("deploys")
m.sheep_page = page
def sheep(out):
    m.update_pin(key, lambda p: dict({"space": "22222222-2222-4222-8222-222222222222", "url": url, "sha": sha, "fmt": m.PAGE_FMT,
                                      "link_shown": url, "repo_path": str(top)}, **({} if out is None else {"figs_out": out})))
    try:
        return "current" if m.sheep(str(doc))[2] is False else "deployed"
    except m.Stop as e:
        return str(e)
plan = {"repo": "open", "branch": "claude/t", "rel": "docs/me.md"}
def held(**kw):
    m.team_cli_problem, m.team_hold, m.team_hold_words = (lambda *a: None), (lambda *a: "held"), (lambda *a: "on hold")
    m.team_pin_foreign = lambda *a: False
    m.update_pin(key, lambda p: dict(p, team="t-crew", team_space=p["space"], figs_out=["gone.svg"]))
    return m.team_page_refused(dict(plan, **kw), top, doc.read_text(), {"team": "t-crew"})
sheep(None)
print("held", held(attached=False), held())
print("stale", sheep(None), sheep(["me/in/listed.svg", "me/link.svg"]))
PY
printf 'open/docs/me/in/\n' > "$(cfg_own keel/never-mirrored)"
check "$(python3 "$T/stale.py" "$B/keel" "$P" 2>&1 | tail -1)" "stale deploys current" "a page up when its figure is listed deploys again; one that left it out already is current"
check "$(python3 "$T/stale.py" "$B/keel" "$P" 2>&1 | grep '^held')" "held None on hold" "a detached copy keeps a held Team page's link whatever the list says now; the branch's own checkout owes a deploy"
rm -f "$(cfg_own keel/never-mirrored)"
check "$(python3 "$T/stale.py" "$B/keel" "$P" 2>&1 | tail -1)" "stale current deploys" "…and with the line gone the figure comes back, while a page with none left out stays current"
# a real deploy on a stand-in CLI that answers one: the pin records what was left out, and the next run is no deploy
cat > "$T/ss/bin/deploys" <<'SH'
#!/bin/sh
echo "$1" >> "$(dirname "$0")/deploys.log"
case "$1" in
  --version) echo 1.36.2;;
  deploy) printf '%s\n' '{"uuid": "33333333-3333-4333-8333-333333333333", "url": "https://spacesheep.dev/@x/new", "sha": "x1", "is_update": false, "visibility": "private"}';;
  *) echo '{}';;
esac
SH
chmod +x "$T/ss/bin/deploys"; git -C "$P/open" branch -m claude/t claude/real
printf 'open/docs/me/in/\n' > "$(cfg_own keel/never-mirrored)"
for run in 1 2; do MEMO_SHEEP_BIN="$T/ss/bin/deploys" "$B/keel" sheep "$P/open/docs/me.md" > "$T/real$run.out" 2>&1; done
check "$(kk "m.pins()['open@claude/real:docs/me.md']['figs_out']")" "['me/in/listed.svg', 'me/link.svg']" "a deploy records on the pin the figures it left out"
# the CLI call may be made twice on one deploy (no address yet: the page is redeployed once with it), never by the second run
first=$(grep -c '^deploy$' "$T/ss/bin/deploys.log")
MEMO_SHEEP_BIN="$T/ss/bin/deploys" "$B/keel" sheep "$P/open/docs/me.md" > /dev/null 2>&1
check "$(grep -c '^deploy$' "$T/ss/bin/deploys.log")" "$first" "…and a run with nothing changed deploys nothing"
cat > "$T/swap.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("m", sys.argv[1]).load_module()
doc, listed, during = m.Path(sys.argv[2]) / "open/docs/me.md", m.Path(sys.argv[3]), sys.argv[4]
key = "open@claude/real:docs/me.md"
m.update_pin(key, lambda p: dict(p, sha="0" * 40))   # the page is behind
real, kept = m.sheep_page, listed.read_text()
def page(*a, **k):
    listed.write_text(during)
    try:
        return real(*a, **k)
    finally:
        listed.write_text(kept)
m.sheep_page = page
try:
    print("deployed", m.sheep(str(doc))[2])
except m.Stop as e:
    print("stopped:", e)
PY
for during in "/abs/x" "open/docs/other/"; do
  check "$(MEMO_SHEEP_BIN="$T/ss/bin/deploys" python3 "$T/swap.py" "$B/keel" "$P" "$(cfg_own keel/never-mirrored)" "$during" 2>&1 | tail -1 | grep -c '^stopped: .*changed while the page was drawn')" "1" "a list that reads otherwise while the page is drawn ($during) stops the deploy, never a page its pin misdescribes"
done
check "$(grep -c '^deploy$' "$T/ss/bin/deploys.log")" "$first" "…before the CLI is called"
# a figure quoted straight under a nested list and its fence: what the renderer asks for is what the pin records, so it deploys
mkdir -p "$P/open/docs/slice/in"; printf '<svg xmlns="http://www.w3.org/2000/svg"><text>q</text></svg>' > "$P/open/docs/slice/in/l.svg"
printf '# S\n\n- item\n  - nested\n  ```\n  c\n  ```\n> ![one](slice/in/l.svg)\n' > "$P/open/docs/slice.md"
git -C "$P/open" add -A; git -C "$P/open" commit -qm slice
printf 'open/docs/slice/in/\n' > "$(cfg_own keel/never-mirrored)"
MEMO_SHEEP_BIN="$T/ss/bin/deploys" "$B/keel" sheep "$P/open/docs/slice.md" > "$T/slice.out" 2>&1
check "$(grep -c 'changed while the page was drawn' "$T/slice.out"):$(kk "'open@claude/real:docs/slice.md' in m.pins()")" "0:True" "a listed figure quoted under a nested list never reads as a list that changed: the page deploys"
# …nor does one on a decision's title line, whose text the card renders as a line of its own
mkdir -p "$P/open/docs/titled/in"; cp "$P/open/docs/slice/in/l.svg" "$P/open/docs/titled/in/l.svg"
printf '# T\n\n- **D1 — Ship it?** ![one](titled/in/l.svg)\n  - A — yes\n  - B — no\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n\n---\n' > "$P/open/docs/titled.md"
git -C "$P/open" add -A; git -C "$P/open" commit -qm titled
printf 'open/docs/titled/in/\n' > "$(cfg_own keel/never-mirrored)"
MEMO_SHEEP_BIN="$T/ss/bin/deploys" "$B/keel" sheep "$P/open/docs/titled.md" > "$T/titled.out" 2>&1
check "$(grep -c 'changed while the page was drawn' "$T/titled.out"):$(kk "m.pins()['open@claude/real:docs/titled.md']['figs_out']")" "0:['titled/in/l.svg']" "a listed figure on a decision's title line is left out and recorded: the page deploys"
cat > "$T/twice.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("m", sys.argv[1]).load_module()
asked, answers = {}, iter([None, "listed"])
m.fig_listed = lambda *a, **k: next(answers)
read = m.figs_unlisted(lambda rel: ("svg", None), "open", "docs/x.md", None, asked)
read("in/l.svg"); read("in/l.svg")
print(asked == {"in/l.svg": {True, False}})
PY
check "$(python3 "$T/twice.py" "$B/keel" 2>&1 | tail -1)" "True" "a figure drawn twice keeps both answers, so a list that changed between them stops the deploy"
# a listed path that is a link in the checkout names what it leads to: a page writer asks by the doc's real path
mkdir -p "$P/open/docs/store/fig"; ln -s store "$P/open/docs/priv"; ln -s store/real.md "$P/open/docs/alias.md"
for d in a real; do cp "$P/open/docs/d.md" "$P/open/docs/store/$d.md"; done
printf '<svg xmlns="http://www.w3.org/2000/svg"><text>sealedword</text></svg>' > "$P/open/docs/store/fig/s.svg"
ln -s store/fig "$P/open/docs/user"; printf '# U\n\n![one](user/s.svg)\n' > "$P/open/docs/user.md"
git -C "$P/open" add -A; git -C "$P/open" commit -qm links
: > "$T/cli.log"
for line in "open/docs/priv/" "open/docs/PRIV/a.md" "open/docs/alias.md"; do
  printf '%s\n' "$line" > "$(cfg_own keel/never-mirrored)"; doc=a; [ "$line" = open/docs/alias.md ] && doc=real
  "$B/keel" sheep "$P/open/docs/store/$doc.md" > "$T/link.out" 2>&1
  check "$?:$(grep -c "is in keel/never-mirrored ($line, a link to it)" "$T/link.out"):$(wc -c < "$T/cli.log" | tr -d ' ')" "1:1:0" "a listed link ($line) keeps home the doc it leads to, before any CLI call"
done
check "$(kk "m.mirror_target('open', 'docs/store/real.md', m.Path('$P/open/docs/store/real.md'))[0], bool(m.mirror_target('open', 'docs/d.md', m.Path('$P/open/docs/d.md'))[1])")" "(None, False)" "…and no other doc"
check "$(kk "m.mirror_target('open', 'docs/gone/x.md', m.Path('$P/open/docs/gone/x.md'), '$P/open')")" "(None, None)" "…a branch's doc whose folder the checkout lacks still asks, and mirrors"
printf 'open/docs/priv/\n' > "$(cfg_own keel/never-mirrored)"
check "$(kk "bool(m.fig_listed('open', 'docs/user.md', 'user/s.svg', '$P/open')), bool(m.fig_listed('open', 'docs/user.md', 'store/fig/s.svg', None, '$P/open')), bool(m.fig_listed('open', 'docs/user.md', 'titled/in/l.svg', '$P/open'))")" "(True, True, False)" "…and the figure it leads to, on a branch's blob too"
# an absolute link leads into the main checkout, from a worktree too: it names the same path there
ln -s "$P/open/docs/store" "$P/open/docs/abs"; git -C "$P/open" add -A; git -C "$P/open" commit -qm abs
git -C "$P/open" worktree add -q -b claude/abs "$T/wt-abs"
printf 'open/docs/abs/\n' > "$(cfg_own keel/never-mirrored)"
for at in "$P/open" "$T/wt-abs"; do
  check "$(kk "[bool(m.mirror_target('open', 'docs/' + d, m.Path('$at/docs/' + d))[1]) for d in ('store/a.md', 'd.md')]")" "[True, False]" "…an absolute one, asked in ${at##*/}, and no other doc"
done
cat > "$T/tiers.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("m", sys.argv[1]).load_module()
asked = []
def judged(ts, *a, **k):
    asked.extend(t["id"] for t in ts)
    return {t["id"]: ("question", "", 0) for t in ts}, 0
m.judged_cached = judged
t = {"id": "c1", "text": "sealedword", "owner": True, "at": "2026-12-20T10:00:00Z", "replies": [], "resolved": False}
got = m.lookout_tiers("open@claude/real:docs/store/a.md", m.Path(sys.argv[2]) / "open", "claude/real", "docs/store/a.md",
                      {"space": "sp"}, [t], {"c1": 1}, {}, True)
print("asked", asked, got[1])
PY
for line in "open/docs/store/" "open/docs/priv/"; do
  printf '%s\n' "$line" > "$(cfg_own keel/never-mirrored)"
  check "$(python3 "$T/tiers.py" "$B/keel" "$P" 2>&1 | tail -1)" "asked [] {'c1': 1}" "…and the comments on a page it already has, never handed to the lookout's judge ($line)"
done
printf 'open/docs/zz/\n' > "$(cfg_own keel/never-mirrored)"
check "$(python3 "$T/tiers.py" "$B/keel" "$P" 2>&1 | tail -1)" "asked ['c1'] {'c1': 1}" "…while an unlisted doc's are"
rm -f "$(cfg_own keel/never-mirrored)"
git -C "$P/open" branch -m claude/real claude/t
rm -f "$(cfg_own keel/never-mirrored)"
cat > "$T/pull.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("m", sys.argv[1]).load_module()
top = m.Path(sys.argv[2]) / "open"
key, space = "open@claude/t:docs/d.md", "11111111-1111-4111-8111-111111111111"
sha = m.git(top, "rev-parse", "HEAD").stdout.strip()
save = {"seq": 1, "at": "2026-12-20T10:00:00Z", "from": "Sam", "data": {"sha": sha, "items": {"D1": "A"}, "notes": {}, "feedback": ""}}
m.update_pin(key, lambda p: {"space": space, "url": "https://spacesheep.dev/@x/d", "sha": sha, "repo_path": str(top), "saves": [save]})
m.Mcp = lambda *a, **k: None
m.sheep_comments = lambda *a, **k: {"comments": []}
m.drain_saves = lambda *a, **k: None
if sys.argv[3:] == ["gate"]:     # the gate does not load
    def torn():
        raise OSError("torn")
    m.sheep_gate_module = torn
elif sys.argv[3:] == ["roots"]:  # its confidential scopes do not read
    gate = m.sheep_gate_module()
    gate.confidential_roots = lambda *a, **k: None
    m.sheep_gate_module = lambda: gate
try:
    m.sheep_pull(str(top / "docs/d.md"), write=True)
except m.Stop as e:
    print("stopped:", e)
pin = m.pins().get(key)
print("left", len(pin.get("saves") or []), "refused", len(pin.get("refused_saves") or []))
PY
printf 'open/docs/d.md\n' > "$(cfg_own keel/never-mirrored)"
for torn in gate roots; do
  python3 "$T/pull.py" "$B/keel" "$P" "$torn" > "$T/pull-$torn.out" 2>&1
  check "$(tail -1 "$T/pull-$torn.out"):$(grep -c 'run it again' "$T/pull-$torn.out")" "left 1 refused 0:1" "a listed doc's pending Save waits while the scope fence does not read ($torn), never refused for good"
done
python3 "$T/pull.py" "$B/keel" "$P" > "$T/pull.out" 2>&1
check "$(tail -1 "$T/pull.out"):$(grep -c '➤ Answer: *A\|^ *A$' "$P/open/docs/d.md")" "left 0 refused 0:1" "a listed doc's page already up is the owner's own: its pending Save still comes in"
check "$(kk "m.team_read({}, '$P/open', 'open@claude/t:docs/d.md'), m.team_read({}, '$P/crew', 'crew@claude/t:docs/d.md'), m.team_read({'team': 't'}, '$P/open', 'open@claude/t:docs/d.md')")" "(False, True, True)" "…while a confidential doc's page and a Team pin keep the Team rules"
printf '/abs/x\n' > "$(cfg_own keel/never-mirrored)"
check "$(kk "m.team_read({}, '$P/open', 'open@claude/t:docs/d.md')")" "True" "…as does every page while the list does not read"
rm -f "$(cfg_own keel/never-mirrored)"
check "$(kk "m.never_mirrored('open', 'docs/e.md')")" "None" "no list: an open doc mirrors, as before"

echo
[ "$fails" -eq 0 ] && echo "never_mirrored: all passed" || echo "never_mirrored: $fails failed"
[ "$fails" -eq 0 ]

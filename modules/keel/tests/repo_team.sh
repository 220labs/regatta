#!/usr/bin/env bash
# A repo's own Team inside one confidential scope (repo-sheep-team S3): once the scope's `sheep.repo_teams` names it, a
# deploy settles its own pin before it sends, lets go or adopts anything. A page its owner moved keeps its address, Saves
# and pin; one still elsewhere, or that does not read, is written to no more and gets no second page. One stand-in server
# behind the CLI and MCP: nothing leaves the machine.                   bash modules/keel/tests/repo_team.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
T=$(mktemp -d) || exit 1
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
T=$(cd "$T" && pwd -P) || exit 1
. "$(dirname "$0")/config.sh"; keel_config "$T/config"; keel_git_config "$T/git-config"
OWNMAIL=$(printf '%s@%s' sam crew.example)   # built here: the publish gate reads no address in the text
B="$(cd "$(dirname "$0")/../bin" && pwd)"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SESSION_ID CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
unset CLAUDE_PROJECT_DIR CLAUDE_REPOS_JSON CLAUDE_HOOK_NO_SHEEP SPACESHEEP_KEY BASH_ENV
export HOME="$T/user" MEMO_SHEEP_STATE="$T/sheep/one" MEMO_STATE_DIR="$T/state" KEEL_WATCH_LAUNCH_DIR="$T/no-agents" KEEL_CACHE_DIR="$T/keel-cache" KEEL_MERMAID_FETCH=0
export SPACESHEEP_CONFIG_DIR="$T/ss-config" ASK_CACHE_DIR="$T/askc"
export NO_PROXY="${NO_PROXY:+$NO_PROXY,}127.0.0.1,localhost" no_proxy="${no_proxy:+$no_proxy,}127.0.0.1,localhost"
fails=0

P="$T/projects"; mkdir -p "$P" "$(cfg_own wharf)" "$(cfg_own keel)"
printf '%s\n' "$P" > "$(cfg_own regatta/projects)"
printf 'Sam\n' > "$(cfg_own keel/owner-viewers)"; printf '%s\n' "$OWNMAIL" > "$(cfg_own keel/owner-email)"
REG="$(cfg_own wharf/repos.json)"
reg() {   # reg '<repo_teams as JSON>' [<file>]: the registry with that map, or none for ''; one file a host
  python3 -c 'import json, sys
s = {"publish": "pages", "team": "t-crew"}
if sys.argv[1]: s["repo_teams"] = json.loads(sys.argv[1])
json.dump({"repos": {"crew": {}, "deck": {}}, "scopes": {"sec": {"file": "s.code-workspace", "repos": ["crew", "deck"],
           "confidential": True, "sheep": s}}}, open(sys.argv[2], "w"))' "$1" "${2:-$REG}"
}
reg ''
for n in crew deck; do
  git init -q --bare "$T/gh/$n.git"
  git config --file "$T/git-config/config" "url.$T/gh/$n.git.insteadOf" "https://github.com/owner/$n.git"
  git init -q -b main "$P/$n"; git -C "$P/$n" remote add origin "https://github.com/owner/$n.git"
  git -C "$P/$n" commit -q --allow-empty -m root; git -C "$P/$n" push -q origin main 2>/dev/null
  git -C "$P/$n" checkout -q -b claude/x; mkdir -p "$P/$n/docs"
  for d in a b c d e f g h i j k l m n o p 50%-plan; do
    printf '# Ship page %s\n\nContext.\n\n- **D1 — Ship it?** Body.\n  A — now\n  B — later\n  ➤ Recommended: A\n  ➤ Answer:\n\n---\n\n## Open feedback\n' "$d" > "$P/$n/docs/$d.md"
  done
  git -C "$P/$n" add -A; git -C "$P/$n" commit -qm docs; git -C "$P/$n" push -q -u origin claude/x 2>/dev/null
done
# The server, one state for every host: team-<page> its Team (`null`: the field is there, empty; no file: no field, as a live
# personal page answers), `deleted`, events-<page>.json, `silent` (get_space fails), `noteams` (list_teams does), `other`
# (get_space answers of another page), `renamed` (t-crew's handle), `off` (Teams this key is not on), `race` (a program
# get_space, or the tool `race-at` names, runs once: another process's write). A Team's id is id-<slug>.
S="$T/sheep"; mkdir -p "$S/bin" "$S/one" "$S/two" "$HOME"
cat > "$S/ask.py" <<'EOF'
import json, os
T = os.environ["SHEEP_T"]
def has(n): return os.path.exists(os.path.join(T, n))
def words(n): return open(os.path.join(T, n)).read().split() if has(n) else []
def team(u):
    t = (words("team-" + u) or [None])[0]
    return {"id": "id-" + t, "name": "t-renamed" if t == "t-crew" and has("renamed") else t} if t not in (None, "null") else None
def ask(tool, a):
    """(answer, whether it is a refusal)"""
    u, down = a.get("uuid", ""), ({"code": "unavailable", "message": "try again"}, True)
    if tool == "list_teams":
        return down if has("noteams") else ({"teams": [{"id": "id-" + t, "name": "t-renamed" if t == "t-crew" and has("renamed") else t, "title": "The %s Team" % t}
                                                       for t in ("t-crew", "t-own", "t-far") if t not in words("off")]}, False)
    if has("race") and tool == (words("race-at") or ["get_space"])[0]:
        os.rename(T + "/race", T + "/raced"); exec(open(T + "/raced").read(), {"T": T})
    if tool == "get_space" and has("silent"): return down
    if tool in ("get_space", "live_events") and (u in words("deleted") or team(u) and words("team-" + u)[0] in words("off")):
        return {"code": "not_found", "message": "Space not found."}, True
    if tool == "get_space":
        got = {"id": "sp-else" if has("other") else u, "access": {"visibility": "private"}}
        return {"space": dict(got, **({"team": team(u)} if has("team-" + u) else {}))}, False
    if tool == "live_events":
        evs = [e for e in (json.load(open(T + "/events-%s.json" % u)) if has("events-%s.json" % u) else []) if e["seq"] > a.get("after", 0)]
        return {"events": evs, "next_after": max([a.get("after", 0)] + [e["seq"] for e in evs]), "tabs_open": 1}, False
    return ({"comments": []} if tool == "list_comments" else {"ok": True}), False
EOF
cat > "$S/bin/spacesheep" <<'EOF'
#!/usr/bin/env python3
import json, os, sys
sys.path.insert(0, os.environ["SHEEP_T"])
from ask import T, ask, has, team, words
a = sys.argv[1:]
if a[:1] == ["--version"]:
    print("1.46.0"); sys.exit(0)
open(T + "/cli.log", "a").write(" ".join(a) + "\n")
def flag(n): return a[a.index(n) + 1] if n in a else ""
if a[0] == "call":
    v, no = ask(a[1], dict(x.split("=", 1) for x in a[2:]))
    if no:
        sys.stderr.write("  \u2717 " + json.dumps(v) + "\n"); sys.exit(1)
    print(json.dumps(v))
elif a[0] == "deploy" and has("busy"):
    sys.exit("  \u2717 unavailable: try again")
elif a[0] == "versions":
    print('{"versions": []}')
elif a[0] == "deploy":
    u, n = flag("--space"), 0
    while not u:   # the first free name, whoever deploys beside it
        try: os.mkdir(T + "/page-%d" % n); u = "sp-%d" % n
        except FileExistsError: n += 1
    if u in words("deleted"):
        sys.stderr.write("  \u2717 deploy refused \u2014 not_found: Space not found.\n"); sys.exit(1)
    if not flag("--space") and flag("--team"):
        open(T + "/team-" + u, "w").write("t-far" if has("astray") else flag("--team"))
    r = {"uuid": u, "url": "https://spacesheep.dev/@sam/" + u, "is_update": bool(flag("--space")), "visibility": "private",
         "space": {"id": u, "owner": {"name": "sam"}}}
    t = team(u)
    if t:
        r.update(team=dict(t, slug=t["name"], name="a title"), lives_in="crew: its 2 members can view it.")
    if flag("--space") and flag("--team") and (not t or t["name"] != flag("--team")):
        r["team_unchanged"] = True
    print(json.dumps(r))
EOF
chmod +x "$S/bin/spacesheep"
cat > "$S/mcp.py" <<'EOF'
import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
sys.path.insert(0, os.environ["SHEEP_T"])
from ask import T, ask
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def say(self, code, v, sid=False):
        self.send_response(code); self.send_header("Content-Type", "application/json")
        if sid: self.send_header("Mcp-Session-Id", "s-1")
        self.end_headers(); self.wfile.write(json.dumps(v).encode())
    def do_GET(self): self.say(401, {"error": "unauthorized"})
    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path.startswith("/api/"): return self.say(404, {"error": "not found"})
        if "id" not in msg: return self.say(202, {})
        if msg["method"] == "initialize": return self.say(200, {"jsonrpc": "2.0", "id": msg["id"], "result": {}}, True)
        name = msg["params"]["name"]
        open(T + "/mcp.log", "a").write(name + "\n")
        v, no = ask(name, msg["params"].get("arguments") or {})
        self.say(200, {"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": json.dumps(v)}], "isError": no}})
s = HTTPServer(("127.0.0.1", 0), H)
open(T + "/port.new", "w").write(str(s.server_address[1])); os.replace(T + "/port.new", T + "/port")
s.serve_forever()
EOF
SHEEP_T="$S" python3 "$S/mcp.py" & MCP_PID=$!; disown $MCP_PID
trap 'kill $MCP_PID 2>/dev/null; rm -rf "$T"' EXIT
for _ in $(seq 100); do [ -s "$S/port" ] && break; sleep 0.1; done
HOSTED=one
senv() { (export SHEEP_T="$S" MEMO_SHEEP_BIN="$S/bin/spacesheep" MEMO_SHEEP_STATE="$S/$HOSTED" SPACESHEEP_KEY=ss_test \
          MEMO_SHEEP_MCP="http://127.0.0.1:$(cat "$S/port")/mcp" MEMO_SHEEP_APP="http://127.0.0.1:$(cat "$S/port")" \
          REGATTA_SHEEP_DIR="$S/budget"; [ -z "${SPACESHEEP_KEY_OFF:-}" ] || unset SPACESHEEP_KEY; [ "$HOSTED" = one ] || export CLAUDE_REPOS_JSON="$S/two.json"; "$@"); }
go() { senv "$B/keel" sheep "$P/$1.md" > "$T/$2.out" 2>&1; echo $?; }   # go <repo>/docs/<doc> <out>: a deploy, its exit
edit() { printf '\n%s.\n' "$2" >> "$P/$1.md"; git -C "$P/${1%%/*}" commit -qam "$2"; }
BR=claude/x
pin() {   # pin <repo>/docs/<doc> <field>…: those fields of the doc's pin on this host, of branch BR
  python3 -c 'import json, sys
r, d = sys.argv[3].split("/", 1); p = json.load(open(sys.argv[1])).get("%s@%s:%s.md" % (r, sys.argv[2], d)) or {}
print(*[p.get(f) for f in sys.argv[4:]])' "$S/$HOSTED/sheep.json" "$BR" "$@"
}
setpin() {   # setpin <repo>/docs/<doc> '<JSON>': fields laid on the doc's pin; null takes one out
  python3 -c 'import json, sys
f = sys.argv[1]; r, d = sys.argv[2].split("/", 1); k = "%s@%s:%s.md" % (r, sys.argv[4], d); all_ = json.load(open(f))
all_[k] = {a: b for a, b in dict(all_.get(k) or {}, **json.loads(sys.argv[3])).items() if b is not None}
json.dump(all_, open(f, "w"))' "$S/$HOSTED/sheep.json" "$@" "$BR"
}
deploys() { grep -c '^deploy' "$S/cli.log"; }
move() { printf '%s\n' "$2" > "$S/team-$1"; }   # the owner's own `spacesheep spaces update`
n0=0
mark() { n0=$(deploys); }
# tell <repo>/docs/<doc> <out> [<field>…]: a deploy: its exit, how many pages it sent (and to which), then the pin's fields
tell() {
  local d="$1" o="$2" rc n; shift 2; mark; rc=$(go "$d" "$o"); n=$(( $(deploys) - n0 ))
  [ "$n" = 0 ] || n="$n $(grep '^deploy' "$S/cli.log" | tail -1 | grep -o -e '--space [^ ]*' -e '--team [^ ]*' | sort | tr '\n' ' ')"
  echo "$rc $n| $(pin "$d" "$@")"
}
kept() { [ "$(pin "$1" space team team_id team_space team_entry let_go old_space)" = "$2 t-crew id-t-crew $2 None None None" ] && echo kept || pin "$1" space team team_id team_space team_entry let_go old_space; }
save() {   # save <page> <seq> <D1's answer, or ''> <feedback>: one more Save in the page's room
  python3 -c 'import json, os, sys
f, n, a, w = sys.argv[1:]; d = json.load(open(f)) if os.path.exists(f) else []
d.append({"seq": int(n), "at": "2026-12-27T01:0%s:00Z" % n, "name": "memo-save", "from": {"name": "Sam"}, "data": {"items": {"D1": a} if a else {}, "comments": [], "feedback": w}})
json.dump(d, open(f, "w"))' "$S/events-$1.json" "$2" "$3" "$4"
}
pull() { senv "$B/keel" sheep pull "$P/$1.md" --write > "$T/pull.out" 2>&1; echo $?; }

echo "repo team — no entry: main's road, and nobody asks where a page lives"
for s in "a b c d" "e f h i" "j k m o p"; do (for d in $s; do go crew/docs/$d "s-$d" > /dev/null; done) & done; wait
A=$(pin crew/docs/a space); edit crew/docs/a "Plain"
check "$(tell crew/docs/a p0 team team_id team_entry) $(grep -c get_space "$S/mcp.log" 2>/dev/null)" "0 1 --space $A --team t-crew | t-crew id-t-crew None 0" "no entry: the scope's Team, no marker on the pin and no get_space"
cp "$S/one/sheep.json" "$S/two/sheep.json"   # another host's pins of the same pages, its registry read apart
reg '{"crew": "t-crew"}'
check "$(tell crew/docs/a p1 space team team_entry)" "0 0| $A t-crew True" "an entry equal to the scope's Team: proved once and marked, the page current and not sent again"
reg ''; check "$(tell crew/docs/a p2 space team team_entry)" "0 0| $A t-crew None" "…and taken out again: proved against the scope's Team, the marker cleared"

echo "repo team — set over pages that are up"
reg '{"crew": "t-own"}'; reg '{"crew": "t-own"}' "$S/two.json"
check "$(tell crew/docs/a o0) $(kept crew/docs/a "$A")" "1 0|  kept" "the same commit, its page still in the old Team: stopped, never passed as current"
edit crew/docs/a "After the entry"; save "$A" 1 "B - later" ""
check "$(tell crew/docs/a o1) $(kept crew/docs/a "$A")" "1 0|  kept" "a new commit: nothing deployed to it, no second page, the pin as it was"
check "$(head -c 120 "$T/o1.out" | grep -cF "spacesheep spaces update $A --team-id id-t-own") $(grep -c "docs/a.md's page https://spacesheep.dev/@sam/$A" "$T/o1.out")" "1 1" "…the move's command whole inside 120 characters, the page named"
check "$(pull crew/docs/a) $(grep -c 'B - later' "$P/crew/docs/a.md")" "0 1" "a Save made before the move is taken in from the stale pin"
move "$A" t-own
check "$(tell crew/docs/a o2 space url team team_id team_space team_entry let_go)" "0 1 --space $A --team t-own | $A https://spacesheep.dev/@sam/$A t-own id-t-own $A True None" "moved: the same page, in its new Team, the pin's binding brought up to date"
save "$A" 2 "" "Seen in the new Team."
check "$(pull crew/docs/a) $(grep -c 'Seen in the new Team' "$P/crew/docs/a.md") $(grep -c 'B - later' "$P/crew/docs/a.md")" "0 1 1" "a Save made after it is taken in, and the first not twice"
check "$(senv "$B/keel" sheep threads "$P/crew/docs/a.md" > "$T/th.out" 2>&1; echo $?)" "0" "…and its comments still read"
Bp=$(pin crew/docs/b space); move "$Bp" t-own; edit crew/docs/b "Moved first"
check "$(tell crew/docs/b m1 space team)" "0 1 --space $Bp --team t-own | $Bp t-own" "a page moved before the entry was set: kept at its address"
HOSTED=two
check "$(kept crew/docs/b "$Bp") $(tell crew/docs/b t1 space team team_id team_entry)" "kept 0 1 --space $Bp --team t-own | $Bp t-own id-t-own True" "another host's stale pin settles by itself: the same page, no second one"
HOSTED=one
C=$(pin crew/docs/c space); move "$C" t-own; edit crew/docs/c "Between"
setpin crew/docs/c '{"team_space": null, "team_miss": {"space": "'"$C"'", "url": "u", "checkout": "'"$P"'/crew/.git"}}'
BR=claude/gone; setpin crew/docs/c '{"space": "'"$C"'", "team_miss": {"space": "'"$C"'", "url": "u", "checkout": "'"$P"'/crew/.git"}}'; BR=claude/x
BR=claude/off; setpin crew/docs/c '{"space": "sp-off", "team_miss": {"space": "'"$C"'", "url": "u", "checkout": "'"$P"'/crew/.git"}}'; BR=claude/x
check "$(tell crew/docs/c m2 space team team_miss let_go) $(BR=claude/gone; pin crew/docs/c space team_miss)" "0 1 --space $C --team t-own | $C t-own None None $C None" "a pin still holding the miss of a page moved since: the miss settled, on every pin of it, and the page kept"
check "$(BR=claude/off; pin crew/docs/c space team_miss | grep -c "sp-off.*$C")" "1" "…but a pin moved off that page keeps its mark: it alone leads a pull to the owner's words there"
check "$(tell crew/docs/g g1 team team_entry)" "0 1 --team t-own | t-own True" "a new page goes to the repo's Team"
check "$(tell deck/docs/a d1 team team_entry)" "0 1 --team t-crew | t-crew None" "the repo beside it keeps the scope's"

echo "repo team — nothing certain, nothing done"
D=$(pin crew/docs/d space); edit crew/docs/d "Unread"
hold() { check "$(tell crew/docs/d "$1") $(kept crew/docs/d "$D") $(grep -cF -- "$2" "$T/$1.out")" "1 0|  kept 1" "$3"; }   # hold <out> <words> <what>
check "$(SPACESHEEP_KEY_OFF=1 tell crew/docs/d u0) $(kept crew/docs/d "$D") $(grep -c '^.*no SPACESHEEP_KEY here' "$T/u0.out")" "1 0|  kept 1" "no key on this host: said so"
: > "$S/silent"; hold u1 "get_space did not read" "get_space fails: kept, nothing sent"; rm "$S/silent"
: > "$S/noteams"; hold u2 "docs/d.md's page https://spacesheep.dev/@sam/$D is kept" "list_teams fails: the same"; rm "$S/noteams"
: > "$S/other"; hold u3 "is kept, nothing deployed" "an answer about another page: the same"; rm "$S/other"
echo t-own > "$S/off"; hold u4 "check that team t-own exists" "a key not on the new Team: the same"
echo t-crew > "$S/off"; hold u5 'off the pin `crew@claude/x:docs/d.md`' "a key not on the old Team finds none of its pages: never read as gone, both ways out named"; rm "$S/off"
move "$D" t-far; hold u6 "--team-id id-t-own" "a page moved to a third Team: the same stop, its move named"
rm "$S/team-$D"; hold u7 "a personal page reads so" "an answer with no Team field is not taken for a personal page"
move "$D" t-crew; reg '{"crew": "t-typo"}'; hold u8 "check that team t-typo exists" "a slug no Team has"
for bad in '{"crew": "two words"}' '{"crew": null}' '[]'; do reg "$bad"; hold f1 "never mirrored" "an entry at fault sends no page, to the scope's Team neither: $bad"; done
reg '{"crew": "t-own"}'
check "$(senv python3 -c 'import sys, time; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module()
n = open(sys.argv[3]).read().count("get_space")
try: m.sheep(sys.argv[2], deadline=time.time() + 60)
except m.Stop as e: print("verify" if "Team change unverified: run `keel sheep` on this doc" in str(e)[:120] and "sheep %s`" % sys.argv[2] in str(e) else e, open(sys.argv[3]).read().count("get_space") - n)' "$B/keel" "$P/crew/docs/d.md" "$S/mcp.log" 2>/dev/null) $(kept crew/docs/d "$D")" "verify 0 kept" "a hook under its deadline asks nothing and names the deploy to run"

echo "repo team — a pin with no Team, and pages that are gone"
none='{"team": null, "team_id": null, "team_space": null}'
E=$(pin crew/docs/e space); move "$E" null; setpin crew/docs/e "$none"; edit crew/docs/e "Personal"
check "$(tell crew/docs/e e1 team old_space)" "0 1 --team t-own | t-own $E" "said to be personal: let go for a page in the Team, as the scope's rule has it"
F=$(pin crew/docs/f space); setpin crew/docs/f "$none"; edit crew/docs/f "No Team on the pin"
check "$(tell crew/docs/f e2 space team let_go) $(grep -cF "$F --team-id id-t-own" "$T/e2.out")" "1 0| $F None None 1" "in the old Team, whatever its pin lacks: the move named"
: > "$S/silent"; n=$(grep -c list_teams "$S/mcp.log"); check "$(tell crew/docs/f e3 space team let_go) $(( $(grep -c list_teams "$S/mcp.log") - n ))" "1 0| $F None None 0" "…unread: kept, and the server asked nothing more"; rm "$S/silent"
echo "$F" >> "$S/deleted"
check "$(tell crew/docs/f e4 team old_space)" "0 1 --team t-own | t-own $F" "…deleted, the Team taken off the pin by its owner: made again in the repo's Team"
I=$(pin crew/docs/i space); echo "$I" >> "$S/deleted"; edit crew/docs/i "Deleted"; : > "$S/renamed"
check "$(tell crew/docs/i e5 team old_space)" "0 1 --team t-own | t-own $I" "deleted, its old Team's handle renamed since: known by id, made again"; rm "$S/renamed"
N=$(pin crew/docs/i space); edit crew/docs/i "Again"; check "$(tell crew/docs/i e6 space)" "0 1 --space $N --team t-own | $N" "…and no second one at the next deploy"
save "$(pin crew/docs/h space)" 1 "B - later" ""; H=$(pin crew/docs/h space); senv "$B/keel" sheep pull "$P/crew/docs/h.md" > /dev/null 2>&1
setpin crew/docs/h '{"saves": [{"seq": 1, "at": "2026-12-27T01:01:00Z", "from": "Sam", "space": "'"$H"'", "items": {"D1": "B - later"}, "comments": [], "feedback": ""}]}'
echo "$H" >> "$S/deleted"; edit crew/docs/h "Deleted with a Save"
check "$(tell crew/docs/h e7 old_space | cut -d'|' -f1) $(tell crew/docs/h e8 old_space | cut -d'|' -f1) $(python3 -c 'import json, sys; print(len(json.load(open(sys.argv[1]))["crew@claude/x:docs/h.md"]["saves"]))' "$S/one/sheep.json")" "1 0 1 0 1" "deleted with a Save not taken in: the Save kept and no page made, at either try"

echo "repo team — what changes while the server is asked"
race() { printf 'import json\nf = T + "/one/sheep.json"; d = json.load(open(f)); q = d["crew@claude/x:docs/%s.md"]\n%s\njson.dump(d, open(f, "w"))\n' "$1" "$2" > "$S/race"; }
J=$(pin crew/docs/j space); move "$J" t-own; edit crew/docs/j "Raced"; race j 'q["space"] = "sp-new"'
check "$(tell crew/docs/j c1 space team team_space team_entry)" "1 0| sp-new t-crew $J None" "the pin's page swapped: the evidence dropped, the new pin untouched"; setpin crew/docs/j '{"space": "'"$J"'"}'
race j 'q["taken"] = ["kept"]; q["sent"] = {"x": 1}'
check "$(tell crew/docs/j c2 space team taken)" "0 1 --space $J --team t-own | $J t-own ['kept']" "what a Save wrote meanwhile stays on the settled pin"
K=$(pin crew/docs/k space); move "$K" t-own; edit crew/docs/k "Grant"
printf 'import json\nf = "%s"; d = json.load(open(f)); d["scopes"]["sec"]["sheep"]["repo_teams"]["crew"] = "t-far"; json.dump(d, open(f, "w"))\n' "$REG" > "$S/race"
check "$(tell crew/docs/k c3) $(kept crew/docs/k "$K")" "1 0|  kept" "the entry changed: nothing bound to the Team it named before"
check "$(tell crew/docs/k c4) $(kept crew/docs/k "$K") $(grep -c -- '--team-id id-t-far' "$T/c4.out")" "1 0|  kept 1" "…and the next deploy starts from the new one"; reg '{"crew": "t-own"}'
Q=$(pin crew/docs/p space); move "$Q" null; setpin crew/docs/p "$none"; edit crew/docs/p "Personal, raced"; race p 'q["space"] = "sp-new"'
check "$(tell crew/docs/p c5 space old_space let_go)" "1 0| sp-new None None" "a personal page's pin swapped meanwhile: the new page is not let go"; setpin crew/docs/p '{"space": "'"$Q"'"}'
race p 'q.update(team="t-own", team_id="id-t-own", team_space=q["space"], team_entry=True)'; echo live_events > "$S/race-at"
check "$(tell crew/docs/p c6 space team let_go)" "1 0| $Q t-own None" "…nor one another deploy settled during the drain"; rm "$S/race-at"; setpin crew/docs/p "$none"
setpin crew/docs/l '{"space": "'"$Q"'", "team": "t-own", "team_id": "id-t-own", "team_space": "'"$Q"'"}'
check "$(tell crew/docs/p c7 space team let_go) $(grep -c 'its Team change waits' "$T/c7.out")" "1 0| $Q None None 1" "personal, and bound in the Team by another pin: nothing sent to it"; setpin crew/docs/l '{"space": null, "team": null, "team_id": null, "team_space": null}'

echo "repo team — a settled page that is lost"
echo "$C" >> "$S/deleted"; edit crew/docs/c "Lost"
cat > "$T/guard.py" <<'EOF2'
import sys, time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
loader = SourceFileLoader("m", sys.argv[1]); m = module_from_spec(spec_from_loader("m", loader)); loader.exec_module(m)
p, n = Path(sys.argv[2]), open(sys.argv[3]).read().count("get_space")
m.DEPLOY_MIN = 999   # as if the reads before the proof had used the time up
m.team_gone_read = lambda *a: True
try: m.deploy_guard("crew@claude/x:docs/c.md", sys.argv[4], None, p, "docs/c.md", p.read_text(), "HEAD", team="t-own", deadline=time.time() + 60)
except m.DeployHeld as e: print(str(e).split(",")[0], open(sys.argv[3]).read().count("get_space") - n)
EOF2
check "$(senv python3 "$T/guard.py" "$B/keel" "$P/crew/docs/c.md" "$S/mcp.log" "$C" 2> "$T/guard.err")" "too little time left to prove the page's loss 0" "a hook with little time left holds, and asks no proof of a loss"
: > "$S/silent"
check "$(tell crew/docs/c w6 space team | cut -d'|' -f2)" " $C t-own" "a settled page the CLI calls gone, its loss not proved: kept"; rm "$S/silent"
check "$(tell crew/docs/c w7 team old_space | cut -d'|' -f2)" " t-own $C" "…proved: made again"

echo "repo team — another pin's page in play waits for S4, no pin changed"
before=$(cksum < "$S/one/sheep.json"); M=$(pin crew/docs/m space)
git -C "$P/crew" mv docs/m.md docs/z.md; git -C "$P/crew" commit -qm renamed
check "$(tell crew/docs/z x1 space | cut -d'|' -f1) $(grep -c 'its Team change waits' "$T/x1.out")" "1 0 1" "a renamed doc whose earlier pin is not settled"
routed() { python3 -c 'import sys, time; p = sys.argv[1]; t = open(p).read().split("\n"); t[1:1] = ["", "Routed: %s · page %s · claude/x" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 86400)), sys.argv[2])]; open(p, "w").write("\n".join(t))' "$P/$1.md" "$2"; edit "$1" "Routed"; }
for n in n 50%-plan; do routed "crew/docs/$n" "$M"
  check "$(tell "crew/docs/$n" x2 | cut -d'|' -f1) $(grep -c 'its Team change waits: its Routed: page' "$T/x2.out")" "1 0 1" "a Routed: line naming another page (docs/$n.md)"
done
check "$(cksum < "$S/one/sheep.json")" "$before" "…every pin as it was"
late='{"team_miss": {"space": "sp-x", "url": "u", "checkout": "'"$P"'/crew/.git"}}'; setpin crew/docs/g "$late"; G=$(pin crew/docs/g space)
git -C "$P/crew" mv docs/g.md docs/y.md; git -C "$P/crew" commit -qm renamed
check "$(tell crew/docs/y x6 space) $(pin crew/docs/g space) $(pin crew/docs/g team_miss | grep -c sp-x) $(grep -c 'its pin holds an earlier page, u,' "$T/x6.out")" "1 0| None $G 1 1" "a renamed doc whose earlier pin, settled, still holds another page's miss: that page named, not let go unasked"
setpin crew/docs/g '{"space": null, "team_space": null, "url": null, "old_space": "sp-g", "saves": [{"seq": 1, "at": "2026-12-27T01:01:00Z", "from": "Sam", "space": "sp-g", "items": {"D1": "B - later"}, "comments": [], "feedback": ""}]}'
check "$(tell crew/docs/y x8 space let_go) $(grep -c 'Saves from the lost page wait.* sheep pull' "$T/x8.out") $(pin crew/docs/y saves team_miss | grep -c 'sp-g.*sp-x')" "1 0| None None 1 1" "…its own page lost: its Saves come to the doc first, their pull named, and the miss is still held"
edit crew/docs/y "Later"
check "$(tell crew/docs/y x9 let_go) $(pin crew/docs/y team_miss | grep -c sp-x) $(grep -c 'Saves from the lost page wait.* sheep pull' "$T/x9.out") $(pin crew/docs/y held_sha)" "1 0| None 1 1 $(git -C "$P/crew" log -1 --format=%H -- docs/y.md)" "…the same at the next commit, which is the one held, as a landing looks for it"
setpin crew/docs/k "${late/sp-x/$K}"; routed crew/docs/k "$Bp"
check "$(tell crew/docs/k x7 space let_go) $(grep -c 'its Team change waits: an earlier page' "$T/x7.out")" "1 0| $K None 1" "a Routed: line to a settled page, the doc's own page reported outside the Team: the same"
setpin crew/docs/z '{"old_space": "sp-z", "saves": [{"seq": 1, "at": "2026-12-27T01:01:00Z", "from": "Sam", "space": "sp-z", "items": {"D1": "B - later"}, "comments": [], "feedback": ""}]}'
check "$(tell crew/docs/z x3 space | cut -d'|' -f1) $(grep -c 'Saves from the lost page wait.* sheep pull' "$T/x3.out")" "1 0 1" "…but a lost page's Saves come first, their pull named"
reg ''; go deck/docs/c x4 > /dev/null; V=$(pin deck/docs/c space); reg '{"crew": "t-own", "deck": "t-own"}'
git -C "$P/deck" checkout -q main; git -C "$P/deck" merge -q --ff-only claude/x; BR=main; echo sp-v >> "$S/deleted"
setpin deck/docs/c '{"space": "sp-v", "url": "u", "team": "t-crew", "team_id": "id-t-crew", "team_space": "sp-v", "checkout": "'"$P"'/deck/.git", "kept_over": ["deck@claude/x:docs/c.md"]}'
check "$(tell deck/docs/c x5 space old_space) $(BR=claude/x; pin deck/docs/c space team moved_to)" "1 0| None sp-v $V t-crew None" "main's page gone, the landed branch's not proved: not adopted, though main's pin had kept its own over it"; BR=claude/x

routed crew/docs/i "$I"; echo "$N" >> "$S/deleted"; reg '{"crew": "t-far", "deck": "t-own"}'
check "$(tell crew/docs/i x10 old_space let_go)" "0 1 --team t-far | $N ['$I']" "a Routed: page lost, then the page made for it, the entry changed: made again, both losses on the pin"
N2=$(pin crew/docs/i space); edit crew/docs/i "Later"; check "$(tell crew/docs/i x11 space)" "0 1 --space $N2 --team t-far | $N2" "…and kept at the next deploy"

echo "repo team — the entry taken out"
reg ''; edit crew/docs/a "Out"
check "$(tell crew/docs/a r1 space team team_entry) $(grep -cF "$A --team-id id-t-crew" "$T/r1.out")" "1 0| $A t-own True 1" "the page is not left for a new one either: the move back named"
move "$A" t-crew; check "$(tell crew/docs/a r2 space team team_id team_entry)" "0 1 --space $A --team t-crew | $A t-crew id-t-crew None" "moved back it goes on at its address, the marker cleared"
routed crew/docs/j "$A"; : > "$S/busy"
check "$(tell crew/docs/j r4 space team team_entry | cut -d'|' -f2)" " $A t-crew None" "a pin that takes another's proved binding takes its source too, though the deploy then fails"; rm "$S/busy"
O=$(pin crew/docs/o space); reg '' ; python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["scopes"]["sec"]["sheep"]["team"] = "t-far"; json.dump(d, open(f, "w"))' "$REG"
n=$(grep -c get_space "$S/mcp.log"); check "$(tell crew/docs/o r3 team let_go | cut -d'|' -f2) $(( $(grep -c get_space "$S/mcp.log") - n ))" " t-far ['$O'] 0" "the scope's own Team changed, no entry ever: main's let-go and new page, nothing asked"
reg '{"crew": "t-own"}'; : > "$S/astray"; git -C "$P/crew" checkout -q -b claude/y; BR=claude/y
go crew/docs/l w6 > /dev/null; rm "$S/astray"
check "$(pin crew/docs/l space) $(grep -c delete_space "$S/mcp.log")" "None 1" "a page this deploy made outside the repo's Team is taken down at once, as before"
check "$(sort -u "$S/mcp.log" | grep -vxE 'get_space|list_teams|list_comments|live_events|live_push|delete_space' | tr '\n' ' ')$(grep -cE '^(spaces|share|delete)' "$S/cli.log")" "0" "keel moved, shared and deleted no page but the one astray"

echo "repo team — a core older than the map"
senv python3 - "$B/../lib" > "$T/w.out" 2>&1 <<'EOF'
import sys
sys.path.insert(0, sys.argv[1])
import scope_publish as sp
class Gate:
    PRIVATE_UNREAD, PRIVATE_REPOS = False, ()
    _confidential_policy = staticmethod(lambda: ((), (), ()))
    confidential_roots = staticmethod(lambda: ())
class Old:
    calls, sheep, torn = [], {}, False
    def read_registry(self): return ({"scopes": {"sec": {"sheep": self.sheep}}}, self.torn)
    def scope_sheep(self, path, reg=None): self.calls.append("old"); return {"publish": "pages", "team": "t-crew"}
class New(Old):
    def scope_sheep(self, path, reg=None, *, mode=None): self.calls.append(mode); return self.got
def ask(core): core.calls = []; return sp.scope_publish(core, Gate, "/v/crew/docs/d.md", "crew", "docs/d.md"), core.calls
old, new = Old(), New()
print(ask(old)); old.sheep = {"repo_teams": {}}; print(ask(old)); old.sheep, old.torn = {}, True; print(ask(old))
new.got = None; print(ask(new)); new.got = {"publish": "pages", "team": "t-own", "repo_team": True}; print(ask(new))
new.got = {"publish": "pages", "team": "t-crew", "repo_team": False}; print(ask(new))
EOF
check "$(tr '\n' '|' < "$T/w.out")" "({'publish': 'pages', 'team': 't-crew'}, ['old'])|(None, [])|(None, [])|(None, ['document'])|({'publish': 'pages', 'team': 't-own', 'repo_team': True}, ['document'])|({'publish': 'pages', 'team': 't-crew'}, ['document'])|" "the older core is asked only where no scope has a map and the registry reads; a newer one once, its no final"

echo
if [ "$fails" = 0 ]; then echo "all green"; else echo "$fails failing"; exit 1; fi

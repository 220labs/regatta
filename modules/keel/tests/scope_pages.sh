#!/usr/bin/env bash
# A confidential scope's Course pages in its spacesheep Team (docs/sheep-teams-2026-11-03.md S4; lib/scope_publish.py):
# `keel sheep` deploys a doc of a scope whose registry block grants pages into that Team, checks the Team on the
# server's answer and deletes a new page that missed it at once (never a page made before that deploy: an update miss
# is let go and left up, a stray is the owner's to delete); a page open beyond its Team (the owner's setting) is kept and
# written; `keel line` owes and prints its links; a Save comes back through `keel sheep pull --write`; `keel sheep watch`
# reads every Team page's audience; every other fence stands. A stub CLI and a stub MCP server: nothing leaves the machine.
#                                                          bash modules/keel/tests/scope_pages.sh
set -u
if [ "${KEEL_SAVE_NOTES_ONLY:-}" = 1 ]; then
  exec bash "$(dirname "$0")/deploy_saves.sh" DeploySaves.test_repair_rechecks_team_and_preserves_answer_authorship DeploySaves.test_repair_refusals_and_unknown_old_outcome
fi
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
T=$(mktemp -d) || exit 1
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
T=$(cd "$T" && pwd -P) || exit 1
. "$(dirname "$0")/config.sh"; keel_config "$T/config"; keel_git_config "$T/git-config"
# a Team page is open to every member: only the owner's address (a comment) and a listed viewer (a Save) answer there.
# The address is built at run time, so no address stands in the text the publish gate reads
OWNMAIL=$(printf '%s@%s' sam crew.example)
B="$(cd "$(dirname "$0")/../bin" && pwd)"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SESSION_ID CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
unset CLAUDE_REPOS_JSON CLAUDE_HOOK_NO_SHEEP SPACESHEEP_KEY BASH_ENV
export MEMO_STATE_DIR="$T/state" KEEL_WATCH_LAUNCH_DIR="$T/no-agents" KEEL_CACHE_DIR="$T/keel-cache" KEEL_MERMAID_FETCH=0
export SPACESHEEP_CONFIG_DIR="$T/ss-config" ASK_CACHE_DIR="$T/askc"
export NO_PROXY="${NO_PROXY:+$NO_PROXY,}127.0.0.1,localhost" no_proxy="${no_proxy:+$no_proxy,}127.0.0.1,localhost"
fails=0
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

# The projects root (common.PROJECTS, read at load) and the registry: `crew` in a confidential scope whose block grants
# pages into team t-crew; `hush` confidential with no block; `quiet` with a session-only block; `archive` (a guarded
# name) and `transcripts` inside the granting scope; `layer` (the knowledge layer) in it too; `open` in an open scope.
P="$T/projects"; mkdir -p "$P" "$(cfg_own wharf)"
printf '%s\n' "$P" > "$(cfg_own regatta/projects)"
mkdir -p "$(cfg_own keel)"; printf 'Sam\n' > "$(cfg_own keel/owner-viewers)"; printf '%s\n' "$OWNMAIL" > "$(cfg_own keel/owner-email)"
REG="$(cfg_own wharf/repos.json)"
cat > "$REG" <<'EOF'
{"repos": {"crew": {}, "hush": {}, "quiet": {}, "archive": {}, "transcripts": {}, "layer": {}, "open": {}},
 "scopes": {
  "sec": {"file": "s.code-workspace", "repos": ["crew", "archive", "transcripts", "layer"], "confidential": true,
          "sheep": {"publish": "pages", "team": "t-crew"}},
  "mum": {"file": "m.code-workspace", "repos": ["hush"], "confidential": true},
  "low": {"file": "q.code-workspace", "repos": ["quiet"], "confidential": true, "sheep": {"publish": "status", "team": "t-crew"}},
  "lab": {"file": "l.code-workspace", "repos": ["open"]}}}
EOF
cp "$REG" "$T/reg.good"
# GitHub stands in as one bare repo per name, reached through insteadOf
mkrepo() {   # mkrepo <name> <doc rel>: a checkout on claude/x with one doc of two D-items, pushed
  local n="$1" rel="$2"
  git init -q --bare "$T/gh/$n.git"
  git config --file "$T/git-config/config" "url.$T/gh/$n.git.insteadOf" "https://github.com/owner/$n.git"
  git init -q -b main "$P/$n"; git -C "$P/$n" remote add origin "https://github.com/owner/$n.git"
  git -C "$P/$n" commit -q --allow-empty -m root; git -C "$P/$n" push -q origin main 2>/dev/null
  git -C "$P/$n" checkout -q -b claude/x; mkdir -p "$P/$n/$(dirname "$rel")"
  cat > "$P/$n/$rel" <<'DOC'
# Ship the crew page

Context.

- **D1 — Ship it?** Body.
  A — now
  B — later
  ➤ Recommended: A
  ➤ Answer:

- **D2 — Which way?** Two ways.
  A — one
  B — two
  ➤ Recommended: B
  ➤ Answer:

---

## Open feedback
DOC
  git -C "$P/$n" add -A; git -C "$P/$n" commit -qm doc; git -C "$P/$n" push -q -u origin claude/x 2>/dev/null
}
for n in crew hush quiet archive transcripts open; do mkrepo "$n" docs/d.md; done
mkrepo layer rules/r.md
mkdir -p "$P/layer/docs"; cp "$P/layer/rules/r.md" "$P/layer/docs/l.md"; git -C "$P/layer" add -A; git -C "$P/layer" commit -qm l
git -C "$P/layer" push -q origin claude/x 2>/dev/null
CD="$P/crew/docs/d.md"

# The stub CLI: `--version` from $S/version; deploy answers in the shape spacesheep 1.38.0 gave on 2026-11-24 (a page
# made with --team into a team of one member, read live and deleted), bent per $S/mode
S="$T/sheep"; mkdir -p "$S/bin" "$S/state"; printf '1.38.0\n' > "$S/version"; printf 'ok\n' > "$S/mode"
cat > "$S/bin/spacesheep" <<'EOF'
#!/usr/bin/env bash
echo "$* key=${SPACESHEEP_KEY:-none}" >> "$SHEEP_T/cli.log"
case "$1" in
  --version) cat "$SHEEP_T/version" ;;
  call)   # the tool door as 1.36.2 answers it live: JSON on stdout; a refusal `✗ ` and its JSON on stderr, exit 1. A team
          # in the schema's fields alone: list_teams' name is its handle and title its display (call-title: the other
          # reading), get_space's team {id, name}. call-<mode>: down, other (another account's key), forbidden, error
          python3 - "$2" "${3#uuid=}" "$SHEEP_T" <<'CALL'
import json, os, sys
tool, u, T = sys.argv[1:4]
on = lambda m: os.path.exists("%s/call-%s" % (T, m))
def no(v): sys.stderr.write("  ↑ spacesheep 9.9.9 is available\n\n  ✗ " + json.dumps(v, indent=2) + "\n"); sys.exit(1)
if on("tear"): open(open(T + "/call-tear").read().strip(), "w").write('{"repos": ')   # a registry torn mid-run
if on("down"): sys.stderr.write("spacesheep: fetch failed (ECONNREFUSED)\n"); sys.exit(1)
if tool == "list_teams":
    crew = {"id": "a81e-team", "name": "crew", "title": "t-crew"} if on("title") else {"id": "a81e-team", "name": "t-crew", "title": "crew"}
    print(json.dumps({"teams": [] if on("other") else [crew, {"id": "b92f-other", "name": "t-other", "title": "other"}]}, indent=2)); sys.exit(0)
if on("forbidden"): no({"code": "forbidden", "message": "not yours (not_found is what a stranger sees)", "violations": []})
if on("other") or os.path.exists(T + "/deleted") and u in open(T + "/deleted").read().split():
    no({"error": "not_found"} if on("error") else {"code": "not_found", "message": "Space not found.", "violations": []})
sp = {"id": u}
if os.path.exists("%s/team-%s" % (T, u)):
    h = open("%s/team-%s" % (T, u)).read().strip()
    sp["team"] = {"id": "a81e-team" if h == "t-crew" else "b92f-other", "name": h}
print(json.dumps({"space": sp}, indent=2))
CALL
          ;;
  deploy) n=$(grep -c '^deploy' "$SHEEP_T/cli.log"); cp "$2/index.html" "$SHEEP_T/page.html"
          [ -f "$SHEEP_T/events-during-deploy.json" ] && mv "$SHEEP_T/events-during-deploy.json" "$SHEEP_T/events.json"
          [ -f "$SHEEP_T/room-refuse-during-deploy" ] && mv "$SHEEP_T/room-refuse-during-deploy" "$SHEEP_T/room-refuse"
          m=$(printf '%s\n' "$@" | grep -A1 '^-m$' | tail -1); echo "$m" > "$SHEEP_T/version-name"
          team=$(printf '%s\n' "$@" | grep -A1 '^--team$' | tail -1)
          space=$(printf '%s\n' "$@" | grep -A1 '^--space$' | tail -1)
          # refuse: the words after the CLI's `✗ ` (deploy.js's refusalError; no sign-in exits 3); refuse-gone: only an
          # update of a page in `deleted` is refused so
          if [ -e "$SHEEP_T/refuse" ] && { [ ! -e "$SHEEP_T/refuse-gone" ] || { [ -n "$space" ] && grep -qx "$space" "$SHEEP_T/deleted"; }; }; then
            printf '\n  ✗ %s\n\n' "$(cat "$SHEEP_T/refuse")" >&2
            grep -q '^not signed in' "$SHEEP_T/refuse" && exit 3; exit 1
          fi
          python3 - "$(cat "$SHEEP_T/mode")" "$team" "$space" "$n" "$SHEEP_T" <<'PY'
import json, os, sys
mode, team, space, n, T = sys.argv[1:6]
upd = bool(space)
uuid = space or "sp-t%s" % n
stored = open("%s/team-%s" % (T, space)).read().strip() if upd and os.path.exists("%s/team-%s" % (T, space)) else ""
# who may open the page: an update answers the audience the page has now (vis-<uuid>, which the owner's share sets)
vis = open("%s/vis-%s" % (T, space)).read().strip() if upd and os.path.exists("%s/vis-%s" % (T, space)) else "private"
r = {"uuid": uuid, "url": "https://spacesheep.dev/@sam/%s" % uuid, "sha": "x%s" % n, "is_update": upd,
     "visibility": "private", "public": False, "open": False, "signedin": False, "listed": False,
     "access": {"visibility": "private", "public": False, "open": False, "signedin": False, "listed": False},
     "space": {"id": uuid, "owner": {"name": "sam"}}}
if upd:
    # the server never moves a live page: an update answers the team the page was made in (none: team_unchanged)
    if stored and mode != "moved":
        r["team"] = {"id": "a81e-team" if stored == "t-crew" else "b92f-other", "name": "crew", "slug": stored, "access": "view"}
        r["space"]["team"] = {"id": r["team"]["id"], "name": "crew"}
        r["lives_in"] = "crew: its 2 members can view it."
        if mode in ("domain", "domainpublic"):
            r["lives_in"] = "crew: its 2 members and anyone at crew.example can view it."
    elif team:
        r["team_unchanged"] = True
    if team:
        r["team_from"] = "--team"
elif team:
    t = {"id": "a81e-team", "name": "crew", "slug": team, "access": "view"}
    if mode == "wrong":
        t = {"id": "b92f-other", "name": "other", "slug": "t-other", "access": "view"}
    r["team"] = t
    r["space"]["team"] = {"id": t["id"], "name": t["name"]}
    r["lives_in"] = "crew: its 2 members can view it."
    if mode in ("domain", "domainpublic"):
        r["lives_in"] = "crew: its 2 members and anyone at crew.example can view it."
    if mode == "nolives":
        del r["lives_in"]; del r["team"]; r["space"].pop("team")
    if mode in ("public", "domainpublic"):
        vis = "public"
    r["team_from"] = "--team"
    if "team" in r:
        open("%s/team-%s" % (T, uuid), "w").write(r["team"]["slug"])
if vis != "private":
    r["visibility"] = r["access"]["visibility"] = vis
    flag = "signedin" if vis == "signed_in" else vis
    if flag in r:
        r[flag] = r["access"][flag] = True
open("%s/vis-%s" % (T, uuid), "w").write(vis)
print(json.dumps(r))
PY
          ;;
  versions) printf '{"versions":[{"id":"v1","label":"%s","created_at":"2026-11-24T10:00:00Z"}]}\n' "$(cat "$SHEEP_T/version-name")" ;;  # `versions --json`'s own shape: id and label
  read) cat "$SHEEP_T/page.html" ;;
esac
EOF
chmod +x "$S/bin/spacesheep"
cat > "$S/mcp.py" <<'EOF'
import json, os
from http.server import BaseHTTPRequestHandler, HTTPServer
T = os.environ["SHEEP_T"]
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(401); self.end_headers(); self.wfile.write(b'{"error": "unauthorized"}')
    def do_POST(self):
        if self.path.startswith("/api/"):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.send_response(404); self.end_headers(); self.wfile.write(b'{"error": "not found"}'); return
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with open(T + "/mcp.log", "a") as f:
            f.write(json.dumps(msg) + "\n")
        if "id" not in msg:
            self.send_response(202); self.end_headers(); return
        if msg["method"] == "initialize":
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Mcp-Session-Id", "s-1"); self.end_headers()
            self.wfile.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {}}).encode()); return
        name = msg["params"]["name"]
        text = '{"ok": true}'
        if name == "list_comments":
            text = open(T + "/comments.json").read() if os.path.exists(T + "/comments.json") else '{"comments": []}'
        err = False
        if name == "delete_space":
            u = msg["params"]["arguments"]["uuid"]
            if os.path.exists(T + "/delete-refuse"):
                text, err = '{"code": "forbidden", "message": "Only the owner can delete this space."}', True
            else:
                open(T + "/deleted", "a").write(u + "\n"); text = "Deleted space %s" % u
        if name == "share_space":
            a = msg["params"]["arguments"]
            if os.path.exists(T + "/share-refuse"):
                text, err = '{"code": "forbidden", "message": "Sharing is off for this space."}', True
            elif a.get("visibility"):
                open("%s/vis-%s" % (T, a["uuid"]), "w").write(a["visibility"])
        if name == "get_space":
            u = msg["params"]["arguments"]["uuid"]
            gone = (os.path.exists(T + "/deleted") and u in open(T + "/deleted").read().split()) or os.path.exists(T + "/get-gone")
            ans = {"id": u}
            if os.path.exists("%s/vis-%s" % (T, u)) and not os.path.exists(T + "/get-noaudience"):
                v = open("%s/vis-%s" % (T, u)).read().strip()
                ans.update(visibility=v, access={"visibility": v, "signedin": v == "signed_in", "public": v == "public"})
            text, err = ('{"code": "not_found", "message": "Space not found."}', True) if gone else (json.dumps(ans), False)
            if os.path.exists(T + "/get-refuse"):   # get_space refused with this code
                text, err = json.dumps({"code": open(T + "/get-refuse").read().strip(), "message": "no"}), True
        if name == "list_teams":   # teams.json where a case writes one; else another account's key: no team
            text = open(T + "/teams.json").read() if os.path.exists(T + "/teams.json") else '{"teams": [], "note": "You are not in any team."}'
        if name == "live_events":
            after = msg["params"]["arguments"].get("after", 0)
            evs = json.load(open(T + "/events.json")) if os.path.exists(T + "/events.json") else []
            out = [e for e in evs if e["seq"] > after]
            text = json.dumps({"events": out, "next_after": max([after] + [e["seq"] for e in out]), "tabs_open": 1})
        if name == "live_events":   # a room that will not read, or a page the server no longer has
            u = msg["params"]["arguments"].get("uuid")
            if os.path.exists(T + "/deleted") and u in open(T + "/deleted").read().split():
                text, err = '{"code": "not_found", "message": "Space not found."}', True
            elif os.path.exists(T + "/room-refuse"):
                text, err = '{"code": "unavailable", "message": "room down"}', True
        res = {"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": text}], "isError": err}}
        if name == "get_space" and "no-session" in text:   # an error of the transport, no answer about the page
            res = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32000, "message": "Session not found"}}
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        self.wfile.write(("event: message\ndata: %s\n\n" % json.dumps(res)).encode())
s = HTTPServer(("127.0.0.1", 0), H)
open(T + "/port", "w").write(str(s.server_address[1]))
s.serve_forever()
EOF
SHEEP_T="$S" python3 "$S/mcp.py" & MCP_PID=$!; disown $MCP_PID
trap 'kill $MCP_PID 2>/dev/null; rm -rf "$T"' EXIT
for _ in $(seq 50); do [ -s "$S/port" ] && break; sleep 0.1; done
senv() { (export SHEEP_T="$S" MEMO_SHEEP_BIN="$S/bin/spacesheep" MEMO_SHEEP_STATE="$S/state" SPACESHEEP_KEY=ss_test \
          MEMO_SHEEP_MCP="http://127.0.0.1:$(cat "$S/port")/mcp" MEMO_SHEEP_APP="http://127.0.0.1:$(cat "$S/port")" \
          REGATTA_SHEEP_DIR="$S/budget"; unset REGATTA_SHEEP_PLAN; "$@"); }
srun() { senv "$B/keel" "$@"; }
pin() {   # pin <repo> <field>: the field of that repo's docs/d.md pin, as JSON
  python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); p = [v for k, v in d.items() if k.startswith(sys.argv[2] + "@") and k.endswith(":docs/d.md")]; print(json.dumps(p[0].get(sys.argv[3]) if p else "no pin"))' "$S/state/sheep.json" "$1" "$2"
}
deploys() { cat "$S/cli.log" 2>/dev/null | grep -c '^deploy'; }
deletes() { cat "$S/mcp.log" 2>/dev/null | grep -c '"delete_space"'; }
shares() { cat "$S/mcp.log" 2>/dev/null | grep -c '"share_space"'; }
kpy() { senv python3 -c "$1" "$B/keel" "${@:2}"; }   # a keel function, in the stub's environment
# the owner's address, and a comment stamped now: a thread older than git's own change of its D-item is one the pull keeps open
ownmail() { python3 -c 'import sys, datetime as d; p = sys.argv[1]; now = d.datetime.now(d.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"); t = open(p).read(); open(p, "w").write(t.replace("OWNMAIL", sys.argv[2]).replace("NOWSTAMP", now))' "$1" "$OWNMAIL"; }

echo "scope pages — a confidential scope's Course pages in its Team"
srun sheep "$CD" > "$T/a1.out" 2>&1; rc=$?
check "$rc" "0" "a doc of a scope whose block grants pages deploys"
has "$S/cli.log" "--team t-crew" "…into the scope's Team, by --team"
check "$(grep '^--version' "$S/cli.log" | wc -l | tr -d ' ')" "1" "…after the CLI's version is read (the Team floor)"
check "$(pin crew space) $(pin crew team) $(pin crew team_id) $(pin crew account) $(pin crew team_space)" '"sp-t1" "t-crew" "a81e-team" "sam" "sp-t1"' "the pin carries the page, its Team (the registry's name and the server's id), the owner, and the page the Team was checked on"
check "$(deletes)" "0" "…and nothing is deleted"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); print(bool(m.never_mirrored("crew", "docs/d.md")))' "$B/keel")" "True" "never_mirrored itself still fences the scope's repo (its other callers keep holding it)"

# `keel line`: course with a mirror, github, space — the page owed like an unfenced repo's
mkdir -p "$SPACESHEEP_CONFIG_DIR"; printf '{"pid": %s, "port": 4999, "site": "https://spacesheep.dev"}\n' "$MCP_PID" > "$SPACESHEEP_CONFIG_DIR/mirror.json"
srun line "$CD" > "$T/l1.out" 2> "$T/l1.err"
check "$(sed -E 's# \(course local to [^()]*: picks typed in chat are taken too\)$##' "$T/l1.out")" "[course](http://localhost:4999/@sam/sp-t1) | [github](https://github.com/owner/crew/blob/claude/x/docs/d.md) | [space](https://spacesheep.dev/@sam/sp-t1) — [d.md]($(cd "$P/crew/docs" && pwd -P)/d.md#L1)" "line: course at the mirror, github, space on the internet"
check "$(grep -c ' (course local to [^()]*: picks typed in chat are taken too)$' "$T/l1.out")" "1" "…saying the mirror's course is local to this host (chat-picks-gate-redo S1)"
lacks "$T/l1.err" "never mirrored" "…and owes no fence"
rm -f "$SPACESHEEP_CONFIG_DIR/mirror.json"
check "$(kpy 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); o = m.line_plan(sys.argv[2])["owed"]; print(o["space"], o["course"])' "$CD")" "None None" "line's plan owes the page and the form, as for an unfenced repo"

# a second commit updates the pinned page: --space, the server keeps its Team, the pin stays
printf '\nMore.\n' >> "$CD"; git -C "$P/crew" commit -qam more
n0=$(deploys)
srun sheep "$CD" > "$T/a2.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 ))" "0 1" "an update of the Team's page deploys"
check "$(grep '^deploy' "$S/cli.log" | tail -1 | grep -c -- '--space sp-t1')" "1" "…over the pinned page"
check "$(pin crew team)" '"t-crew"' "…and the pin keeps its Team"

# A Save on the page comes back through `keel sheep pull --write`, as on an unfenced repo's page
cat > "$S/events.json" <<'EOF'
[{"seq": 1, "at": "2026-11-24T10:00:00Z", "name": "memo-save", "from": {"name": "Sam"}, "data": {"items": {"D2": "A - one"}, "comments": [], "feedback": ""}}]
EOF
srun sheep pull "$CD" --write > "$T/p1.out" 2>&1; rc=$?
check "$rc" "0" "sheep pull --write takes the Team page's Save"
check "$(grep -A6 'D2 — Which way' "$CD" | grep -A1 '➤ Answer:' | tail -1)" "  A - one" "…into the doc's answer"
git -C "$P/crew" commit -qam "answers from the page"
# the lookout's road: the same Save, plumbed into the branch with no session, pushed to GitHub
cat > "$S/events.json" <<'EOF'
[{"seq": 1, "at": "2026-11-24T10:00:00Z", "name": "memo-save", "from": {"name": "Sam"}, "data": {"items": {"D2": "A - one"}, "comments": [], "feedback": ""}},
 {"seq": 2, "at": "2026-11-24T10:05:00Z", "name": "memo-save", "from": {"name": "Sam"}, "data": {"items": {"D1": "B - later"}, "comments": [], "feedback": ""}}]
EOF
git -C "$P/crew" push -q origin claude/x 2>/dev/null
KEY=$(python3 -c 'import json, sys; print([k for k in json.load(open(sys.argv[1])) if k.startswith("crew@")][0])' "$S/state/sheep.json")
srun sheep pull "$KEY" --write --plumb > "$T/p2.out" 2>&1; rc=$?
check "$rc" "0" "sheep pull --write --plumb takes a later Save (the verb; the lookout does not pull a confidential key yet)"
check "$(git -C "$P/crew" show "refs/remotes/origin/claude/x:docs/d.md" | grep -A6 'D1 — Ship it' | grep -A1 '➤ Answer:' | tail -1)" "  B - later" "…committed to the branch and pushed"
rm -f "$S/events.json"
git -C "$P/crew" merge -q --ff-only origin/claude/x 2>/dev/null || git -C "$P/crew" reset -q --hard origin/claude/x

# The pin names the checkout its Team page was made in; another checkout of the same folder name shares the key when
# branch and doc path match too, and never deploys to, pulls from or lets go that page (the S4 fix round's review)
CK=$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$P/crew/.git")
check "$(pin crew checkout)" "\"$CK\"" "the pin carries the checkout its Team page was made in"
cp "$S/state/sheep.json" "$T/sheep.keep"
# a routing from another checkout of the same folder name never names this checkout's Team page
mkdir -p "$T/elsewhere/crew"; git -C "$T/elsewhere/crew" init -q; git -C "$T/elsewhere/crew" commit -q --allow-empty -m init
SPT=$(pin crew space | tr -d '"')
check "$(kpy 'import sys; from pathlib import Path; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); k = "crew@claude/q:docs/d.md"; r = m.routing_page("crew", "docs/d.md", k, "no line", top=Path(sys.argv[2]))[0]
try:
    m.routing_page("crew", "docs/d.md", k, "Routed: 2026-11-24T10:00:00Z · page " + sys.argv[4] + " · claude/q", top=Path(sys.argv[2])); s = "passed"
except m.Stop as e:
    s = "refused" if "another checkout" in str(e) else str(e)
print(r, s, m.routing_page("crew", "docs/d.md", k, "no line", top=Path(sys.argv[3]))[0])' "$T/elsewhere/crew" "$P/crew" "$SPT")" "None refused $SPT" "a routing from another checkout of the same folder name never takes this checkout's Team page by pin, refuses one its Routed line names (the gate never reads it as no page); this checkout's still does"
check "$(kpy 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); print(m.line_first("k", {"space": "sp-z", "old_space": "sp-z0", "let_go": ["sp-x", "sp-z0"]}, "sp-x", write=False)["space"], "checkout" in m.TEAM_DROP, "let_go" in m.ADOPT_ALWAYS)')" "sp-z False True" "a page once let go is never taken back by a Routed line, and a let-go keeps the checkout"
check "$(kpy 'import json, sys; from pathlib import Path; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); k = "crew@claude/lg:docs/d.md"; m.update_pin(k, lambda p: {"old_space": "sp-R", "let_go": ["sp-R"], "checkout": sys.argv[2]}); print(m.doc_page(k, "Routed: 2026-11-24T10:00:00Z · page sp-R · claude/lg", write=False, top=Path(sys.argv[3]), rel="docs/d.md").get("space")); m.update_pin(k, lambda p: {})' "$CK" "$P/crew")" "None" "a Routed: page the pin let go is never read or written as the doc's page again"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d[k].update(checkout="/elsewhere/crew/.git") for k in d if k.startswith("crew@") and k.endswith(":docs/d.md")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
echo "another checkout's turn" >> "$CD"; git -C "$P/crew" commit -qam "a change for a shared key"
n0=$(deploys)
srun sheep "$CD" > "$T/fc1.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 ))" "1 0" "a Team pin made in another checkout is never deployed to from here"
has "$T/fc1.out" "another checkout of the same folder name" "…saying why"
lacks "$T/fc1.out" "/elsewhere" "…without naming the other checkout"
srun sheep pull "$CD" --write > "$T/fc2.out" 2>&1; rc=$?
check "$rc $(grep -c 'another checkout' "$T/fc2.out")" "1 1" "…and nothing is pulled from it"
for v in threads check; do
  srun sheep $v "$CD" > "$T/fc-$v.out" 2>&1; rc=$?
  check "$rc $(grep -c 'another checkout' "$T/fc-$v.out")" "1 1" "…nor read by sheep $v"
done
n1=$(grep -c add_comment "$S/mcp.log" 2>/dev/null)
srun sheep reply "$CD" c-1 "from the other checkout" > "$T/fc-reply.out" 2>&1; rc=$?
check "$rc $(grep -c 'another checkout' "$T/fc-reply.out") $(( $(grep -c add_comment "$S/mcp.log" 2>/dev/null) - n1 ))" "1 1 0" "…nor replied on"
check "$(senv python3 -c 'import subprocess, sys; r = subprocess.run(sys.argv[1:], capture_output=True, text=True, timeout=60); print(r.returncode, "another checkout" in r.stdout + r.stderr)' "$B/keel" sheep wait "$CD")" "1 True" "…nor listened on by sheep wait"
# a let-go leaves the pin with the checkout and the drained Saves, no team: still that checkout's
cp "$S/state/sheep.json" "$T/sheep.keep2"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d[k].pop("team", None) for k in d if k.startswith("crew@") and k.endswith(":docs/d.md")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
srun sheep pull "$CD" --write > "$T/fc4.out" 2>&1; rc=$?
check "$rc $(grep -c 'another checkout' "$T/fc4.out")" "1 1" "…and a pin whose page was let go (no team, its checkout kept) is still another checkout's"
cp "$T/sheep.keep2" "$S/state/sheep.json"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d[k].pop("checkout", None) for k in d if k.startswith("crew@") and k.endswith(":docs/d.md")]; [d[k].update(repo_path="/elsewhere/crew") for k in d if k.startswith("crew@") and k.endswith(":docs/d.md")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
srun sheep "$CD" > "$T/fc3.out" 2>&1; rc=$?
check "$rc $(grep -c 'another checkout' "$T/fc3.out")" "1 1" "…and a Team pin with no checkout it can name counts as another's"
cp "$T/sheep.keep" "$S/state/sheep.json"
git -C "$P/crew" reset -q --hard HEAD^
# a Routed: line naming another checkout's Team page stops before line_first moves this checkout's pin (round 3)
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["crew@claude/other:docs/e.md"] = {"space": "sp-foreign", "url": "https://spacesheep.dev/@sam/sp-foreign", "team": "t-crew", "team_space": "sp-foreign", "checkout": "/elsewhere/crew/.git"}; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
python3 -c 'import sys; p = sys.argv[1]; t = open(p).read().split("\n"); t[1:1] = ["", "Routed: 2026-11-24T10:00:00Z · page sp-foreign · claude/x"]; open(p, "w").write("\n".join(t))' "$CD"
git -C "$P/crew" commit -qam "routed to another checkout's page"
n0=$(deploys)
srun sheep "$CD" > "$T/fc5.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 )) $(grep -c 'another checkout' "$T/fc5.out")" "1 0 1" "a Routed: line naming another checkout's Team page: refused, nothing deployed"
check "$(pin crew space) $(pin crew gave_up_space)" "\"$SPT\" null" "…and this checkout's pin keeps its own page, never pointed at the other's"
check "$(kpy 'import json, sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); b = "docs/d.md\n"; rc, out = m.routed_line_cmd(sys.argv[2], "HEAD", "claude/x", b, drop=True); print(rc, [("Routed:" in d["text"]) for d in out["docs"]])' "$P/crew")" "0 [False]" "…and --unroute still takes that Routed: line out"
cp "$T/sheep.keep" "$S/state/sheep.json"
git -C "$P/crew" reset -q --hard HEAD^

# prune keeps a pin that holds a page left outside its Team, or a pending update miss, whatever its branch and age
python3 - "$S/state/sheep.json" "$P/crew" <<'PY2'
import json, sys
f, top = sys.argv[1], sys.argv[2]
d = json.load(open(f))
old = {"branch": "claude/gone", "deployed": "2026-01-01T00:00:00", "repo_path": top, "space": "sp-old", "url": "u"}
d["crew@claude/gone:docs/old.md"] = dict(old, team_strays=[{"space": "sp-left", "url": "https://spacesheep.dev/@sam/sp-left"}])
d["crew@claude/gone:docs/oldm.md"] = dict(old, team_miss={"space": "sp-miss", "url": "https://spacesheep.dev/@sam/sp-miss"})
d["crew@claude/gone:docs/old2.md"] = old
json.dump(d, open(f, "w"))
PY2
srun sheep prune --dry-run > "$T/pr.out" 2>&1
has "$T/pr.out" "crew@claude/gone:docs/old2.md" "prune drops a gone branch's old pin"
lacks "$T/pr.out" "crew@claude/gone:docs/old.md:" "…but keeps one holding a stray outside its Team"
lacks "$T/pr.out" "crew@claude/gone:docs/oldm.md:" "…and keeps one holding a pending update miss"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d.pop(k) for k in list(d) if k.startswith("crew@claude/gone:")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"

# The Team checked on the server's answer: a new page that misses is deleted at once and nothing is pinned
miss() {   # miss <mode> <label> <stderr words>
  printf '%s\n' "$1" > "$S/mode"; rm -f "$S/state/team-holds.json"
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d.pop(k) for k in list(d) if k.startswith("crew@")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
  local n0 d0; n0=$(deploys); d0=$(deletes)
  srun sheep "$CD" > "$T/m-$1.out" 2>&1; local rc=$?
  check "$rc $(( $(deploys) - n0 )) $(( $(deletes) - d0 ))" "1 1 1" "$2: refused after one deploy, the new page deleted"
  has "$T/m-$1.out" "$3" "…saying why"
  has "$T/m-$1.out" "the page was deleted at once" "…and that the page is gone"
  check "$(pin crew space) $(pin crew team_strays)" "null null" "…no page is pinned, and no stray is left (the field goes with it)"
}
miss wrong "a page the server put in another team" "the page went to team t-other, not t-crew"
check "$(grep '"delete_space"' "$S/mcp.log" | tail -1 | python3 -c 'import json, sys; print(json.loads(sys.stdin.read())["params"]["arguments"]["uuid"])')" "sp-t$(deploys)" "…by the uuid the deploy just made"
miss nolives "a server that dropped --team (no lives_in)" "the server did not say the page lives in team t-crew"
# …and the miss holds the Team: the next deploy publishes nothing beyond it, and line owes no page meanwhile (round 4)
n0=$(deploys); d0=$(deletes)
srun sheep "$CD" > "$T/hold.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 )) $(( $(deletes) - d0 ))" "1 0 0" "a missed Team is held: the next deploy publishes nothing beyond it"
has "$T/hold.out" "team t-crew is held on this Mac" "…saying so, and how it lifts"
check "$(kpy 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); o = m.line_plan(sys.argv[2])["owed"]; print("is held" in (o["space"] or ""))' "$CD")" "True" "…and line owes no page while it holds"

# A new page that comes back open beyond its Team (confidential-doc-watch): set to the Team's audience where keel can,
# else named; pinned, never deleted, no hold
wide() {   # wide <mode> <label> <words> [share-refuse]
  printf '%s\n' "$1" > "$S/mode"; rm -f "$S/state/team-holds.json" "$S/share-refuse"; [ -n "${4:-}" ] && : > "$S/share-refuse"
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d.pop(k) for k in list(d) if k.startswith("crew@")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
  local n0 d0; n0=$(deploys); d0=$(deletes)
  srun sheep "$CD" > "$T/w-$1.out" 2>&1; local rc=$?
  check "$rc $(( $(deploys) - n0 )) $(( $(deletes) - d0 ))" "0 1 0" "$2: deployed once, nothing deleted"
  has "$T/w-$1.out" "$3" "…saying so"
  check "$(pin crew space) $(pin crew team_space)" "\"sp-t$(deploys)\" \"sp-t$(deploys)\"" "…the new page pinned in its Team"
  check "$([ -e "$S/state/team-holds.json" ] && echo held || echo none)" "none" "…and the Team is not held"
  rm -f "$S/share-refuse"
}
wide public "a new page open to the public" "was set to the Team's audience (private)"
check "$(grep '"share_space"' "$S/mcp.log" | tail -1 | python3 -c 'import json, sys; a = json.loads(sys.stdin.read())["params"]["arguments"]; print(a["uuid"], a["visibility"])') $(cat "$S/vis-sp-t$(deploys)")" "sp-t$(deploys) private private" "…by share_space on its own uuid, read back private"
wide public "a new public page whose share is refused" "keel could not set it to the Team's audience" refuse
check "$(cat "$S/vis-sp-t$(deploys)")" "public" "…left as the server made it"
check "$(pin crew narrow_failed)" '["public"]' "…and the pin keeps that keel's narrow did not take"
printf 'ok\n' > "$S/mode"; printf '\nAfter a refused narrow.\n' >> "$CD"; git -C "$P/crew" commit -qam narrow-owed; s0=$(shares)
srun sheep "$CD" > "$T/w-owed.out" 2>&1; rc=$?
check "$rc $(( $(shares) - s0 ))" "0 0" "an update to the page keel could not narrow: written, and shared no further"
has "$T/w-owed.out" "keel made it so and could not set it to the Team's audience" "…saying keel made it wide, never the owner's setting"
printf 'private\n' > "$S/vis-$(pin crew space | tr -d '"')"; printf '\nNarrowed by hand.\n' >> "$CD"; git -C "$P/crew" commit -qam narrowed
srun sheep "$CD" > /dev/null 2>&1
check "$(pin crew narrow_failed)" "null" "…and once it reads within its Team the mark is settled"
s0=$(shares)
wide domain "a new page in a Team whose audience reaches a domain" "the Team's own rule: kept, never deleted"
check "$(( $(shares) - s0 ))" "0" "…and no share tries to change the Team's own rule"
# a domain Team's new public page whose share is refused: the mark holds what a share could change, never the domain
wide domainpublic "a new public page in a domain Team whose share is refused" "keel could not set it to the Team's audience" refuse
check "$(pin crew narrow_failed)" '["public"]' "…the mark names public alone, never the Team's domain"
printf 'domain\n' > "$S/mode"; printf 'signed_in\n' > "$S/vis-$(pin crew space | tr -d '"')"
printf '\nThe owner moved it to signed in.\n' >> "$CD"; git -C "$P/crew" commit -qam owner-signedin
srun sheep "$CD" > "$T/w-dom-owner.out" 2>&1
has "$T/w-dom-owner.out" "the owner's setting: kept and written" "…an audience the owner changed since is the owner's setting"
lacks "$T/w-dom-owner.out" "keel made it so" "…never said to be keel's"
printf 'private\n' > "$S/vis-$(pin crew space | tr -d '"')"; printf '\nNarrowed by hand in a domain Team.\n' >> "$CD"
git -C "$P/crew" commit -qam domain-narrowed
srun sheep "$CD" > "$T/w-dom-narrow.out" 2>&1
check "$(pin crew narrow_failed)" "null" "…and narrowed by hand, the domain alone left, the mark is settled"
lacks "$T/w-dom-narrow.out" "keel made it so" "…and no later update says keel made the Team's domain"
has "$T/w-dom-narrow.out" "the Team's own rule, which no share of one page changes: kept and written" "…it names the domain the Team's own rule"
lacks "$T/w-dom-narrow.out" "the owner's setting" "…never the owner's setting"
printf 'ok\n' > "$S/mode"

# A new page outside the Team whose delete the server refuses: a stray, which keel never deletes later (a page made
# before the deploy at hand is the owner's to delete)
: > "$S/delete-refuse"; printf 'wrong\n' > "$S/mode"; rm -f "$S/state/team-holds.json"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d.pop(k) for k in list(d) if k.startswith("crew@")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
miss_n=$(deploys)
srun sheep "$CD" > "$T/st.out" 2>&1; rc=$?
check "$rc $(pin crew team_strays | python3 -c 'import json, sys; print(len(json.load(sys.stdin) or []))')" "1 1" "a delete the server refuses: refused, the page kept on the pin as a stray"
check "$(head -c 60 "$T/st.out" | grep -c "spacesheep: https://spacesheep.dev/@sam/sp-t$((miss_n + 1))")" "1" "…its address first, inside the checkpoint's 120 characters"
printf 'ok\n' > "$S/mode"
n0=$(deploys)
srun sheep "$CD" > "$T/st2.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 ))" "1 0" "…the next deploy makes no new page while the stray is still up"
rm -f "$S/delete-refuse" "$S/state/team-holds.json"
d0=$(deletes)
srun sheep "$CD" > "$T/st3.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 )) $(( $(deletes) - d0 ))" "1 0 0" "…and keel never retries the delete: the stray holds until the owner deletes it"
has "$T/st3.out" "still up" "…saying it is still up"
echo "sp-t$((miss_n + 1))" >> "$S/deleted"   # the owner deletes it by hand
srun sheep "$CD" > "$T/st4.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 )) $(pin crew team_strays) $(( $(deletes) - d0 ))" "0 1 null 0" "…once the owner deleted it, the doc deploys again, keel having deleted nothing"

# A Routed: line naming a page outside the Team: the pin's Team is bound to the page it was checked on
python3 - "$CD" <<'PY'
import sys
t = open(sys.argv[1]).read().split("\n"); t.insert(1, ""); t.insert(2, "Routed: 2026-11-24T10:00:00Z · page sp-outside · claude/x")
open(sys.argv[1], "w").write("\n".join(t))
PY
git -C "$P/crew" commit -qam routed
n0=$(deploys)
srun sheep "$CD" > "$T/rt0.out" 2>&1; rc=$?
check "$rc $(grep -c -- '--space sp-outside' "$S/cli.log") $(( $(deploys) - n0 ))" "1 0 0" "a Routed: line's page no pin here ever deployed (another host's): never deployed to, and no second page made"
has "$T/rt0.out" "only a deploy on that host updates it" "…said"
# a page a pin on this Mac deployed itself, outside the Team: let go, and the doc goes to a page of the Team
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["crew@claude/s:docs/d.md"] = {"space": "sp-outside", "url": "https://spacesheep.dev/@sam/sp-outside", "branch": "claude/s"}; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
srun sheep "$CD" > "$T/rt.out" 2>&1; rc=$?
check "$rc $(grep -c -- '--space sp-outside' "$S/cli.log")" "0 0" "a Routed: line's page outside the Team: never deployed to"
has "$T/rt.out" "sp-outside was not checked into team t-crew" "…said, and the doc goes to a page of the Team"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d.pop("crew@claude/s:docs/d.md", None); json.dump(d, open(f, "w"))' "$S/state/sheep.json"
python3 -c 'import sys; p = sys.argv[1]; t = [l for l in open(p).read().split("\n") if not l.startswith("Routed:")]; open(p, "w").write("\n".join(t))' "$CD"
git -C "$P/crew" commit -qam unrouted
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d[k].update(space="sp-other", url="https://spacesheep.dev/@sam/sp-other", team="t-crew") for k in d if k.startswith("crew@")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
srun sheep "$CD" > "$T/rt2.out" 2>&1; rc=$?
check "$rc $(grep -c -- '--space sp-other' "$S/cli.log")" "0 0" "a pin whose page was swapped under a kept Team (M19's carry, an adoption): never deployed to"

# A pinned page the server reports outside the Team: Saves typed while the deploy is in flight are drained first,
# then let go and left up as it is, never deleted (confidential-doc-watch: keel deletes no page made before the deploy at hand)
srun sheep "$CD" > /dev/null 2>&1
printf 'moved\n' > "$S/mode"; printf '\nMoved.\n' >> "$CD"; git -C "$P/crew" commit -qam moved
cat > "$S/events-during-deploy.json" <<'EOF2'
[{"seq": 9, "at": "2026-11-24T11:00:00Z", "name": "memo-save", "from": {"name": "Sam"}, "data": {"items": {"D1": "A - now"}, "comments": [], "feedback": ""}}]
EOF2
d0=$(deletes); s0=$(pin crew space); s0_raw=$(echo "$s0" | tr -d '"')
srun sheep "$CD" > "$T/mv.out" 2>&1; rc=$?
check "$rc $(( $(deletes) - d0 ))" "1 0" "an update the server says is outside the Team: refused, the pinned page never deleted"
has "$T/mv.out" "the pin lets the page go" "…saying the pin lets it go"
has "$T/mv.out" "leaves it up as it is" "…and leaves it up"
check "$(pin crew space) $(pin crew old_space) $(pin crew team_strays) $(pin crew team_miss)" "null $s0 null null" "…the pin drops the page, remembers old_space and leaves no stray or pending miss"
check "$(pin crew saves | python3 -c 'import json, sys; print([s["data"]["items"] for s in json.load(sys.stdin)])')" "[{'D1': 'A - now'}]" "…after draining the Save typed on it into the pin"
check "$(python3 -c 'import json, sys; print(sorted(json.load(open(sys.argv[1]))))' "$S/state/team-holds.json" 2>/dev/null)" "['t-crew']" "…and the Team is held, so its other pinned docs publish nothing more outside it"
rm -f "$S/events.json"
# the drained Save is pulled with the page gone and the Team held, not stuck until the hold ends (the landing review)
srun sheep pull "$CD" --write > "$T/mvp.out" 2>&1; rc=$?
check "$rc $(grep -A8 'D1 — Ship it' "$CD" | grep -A1 '➤ Answer:' | tail -1 | tr -d ' ') $(pin crew saves)" "0 A-now []" "…and sheep pull --write takes that Save in with the page let go and the Team held"
git -C "$P/crew" checkout -q -- docs/d.md
printf 'ok\n' > "$S/mode"; rm -f "$S/state/team-holds.json"
srun sheep "$CD" > "$T/mv2.out" 2>&1
check "$(grep '^deploy' "$S/cli.log" | tail -1 | grep -c -- '--space')" "0" "…and the next deploy makes a new page in the Team"

# The owner widened the pinned page (signed in, then public, then the Team's domain): the deploy keeps the page, writes
# to it, sets no hold, lets nothing go, deletes nothing and changes no audience, and names the audience in one line
# (confidential-doc-watch: the owner opened a confidential scope's page on purpose, 2026-12-07)
s0=$(pin crew space); s0_raw=$(echo "$s0" | tr -d '"'); lg0=$(pin crew let_go | tr -d ' '); os0=$(pin crew old_space)
for v in signed_in public domain; do
  if [ "$v" = domain ]; then printf 'domain\n' > "$S/mode"; else printf '%s\n' "$v" > "$S/vis-$s0_raw"; fi
  printf '\nWidened %s.\n' "$v" >> "$CD"; git -C "$P/crew" commit -qam "widened $v"
  n0=$(deploys); d0=$(deletes); h0=$(shares)
  srun sheep "$CD" > "$T/ow-$v.out" 2>&1; rc=$?
  check "$rc $(( $(deploys) - n0 )) $(grep '^deploy' "$S/cli.log" | tail -1 | grep -c -- "--space $s0_raw") $(( $(deletes) - d0 )) $(( $(shares) - h0 ))" "0 1 1 0 0" "the owner widened the pinned page ($v): written to it, nothing deleted, no audience changed"
  check "$(pin crew space) $(pin crew team_space) $(pin crew team_miss) $(pin crew let_go | tr -d ' ') $(pin crew old_space)" "$s0 $s0 null $lg0 $os0" "…the pin keeps the page bound to its Team, nothing let go"
  check "$([ -e "$S/state/team-holds.json" ] && echo held || echo none)" "none" "…and no hold"
  check "$(grep -c "^spacesheep: https://spacesheep.dev/@sam/$s0_raw is open beyond team t-crew (" "$T/ow-$v.out")" "1" "…one line names the audience"
done
has "$T/ow-signed_in.out" "(signedin)" "…signed in"
has "$T/ow-domain.out" "domain (lives in: crew: its 2 members and anyone at crew.example can view it.)" "…the Team's domain"
check "$(cat "$S/vis-$s0_raw")" "public" "…and the page keeps the audience the owner gave it"
printf 'ok\n' > "$S/mode"
# the hook's road: the line rides the row's note, which checkpoint shows
printf '\nHook.\n' >> "$CD"; git -C "$P/crew" commit -qam hook
srun sheep --hook --budget 60 "$CD" > "$T/ow-hook.out" 2>/dev/null
check "$(python3 -c 'import json, sys; r = json.loads(open(sys.argv[1]).read().splitlines()[0]); print(bool(r.get("deployed")), "open beyond team t-crew (public)" in (r.get("note") or ""))' "$T/ow-hook.out")" "True True" "…and on the checkpoint hook's road the line is the row's note"

# `keel sheep watch` (helm's doc watch reads it): every Team pin's page with its live audience, read-only
n0=$(deploys); d0=$(deletes); h0=$(shares)
srun sheep watch --json > "$T/wa.json" 2> "$T/wa.err"; rc=$?
check "$rc $(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); r = [x for x in d["rows"] if x["space"] == sys.argv[2]][0]; print(r["state"], r["audience"], r["team"], r["doc"], r["repo"])' "$T/wa.json" "$s0_raw")" "0 ok ['public'] t-crew docs/d.md crew" "sheep watch --json: the widened page, its live audience, Team and doc"
check "$(( $(deploys) - n0 )) $(( $(deletes) - d0 )) $(( $(shares) - h0 ))" "0 0 0" "…and it deploys, deletes and shares nothing"
srun sheep watch > "$T/wa.txt" 2>&1
has "$T/wa.txt" "WIDE https://spacesheep.dev/@sam/$s0_raw — crew:docs/d.md, team t-crew: public" "…its plain form names it WIDE"
: > "$S/get-noaudience"
srun sheep watch --json > "$T/wa2.json" 2>&1; rc=$?
check "$rc $(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print({x["state"] for x in d["rows"]})' "$T/wa2.json")" "1 {'unread'}" "…an answer naming no audience is unread, never the Team's own"
rm -f "$S/get-noaudience"
mv "$S/state/sheep.json" "$S/state/sheep.json.keep"; printf '{' > "$S/state/sheep.json"
srun sheep watch --json > "$T/wa3.json" 2>&1; rc=$?
check "$rc $(python3 -c 'import json, sys; print("error" in json.load(open(sys.argv[1])))' "$T/wa3.json")" "2 True" "…pins that do not read: exit 2 and an error, never an empty watch"
mv "$S/state/sheep.json.keep" "$S/state/sheep.json"
# a page get_space no longer finds reads gone only where list_teams under this key gives the pin's Team (claim 5:
# another account's key reads every page not_found, and a gone row costs helm's silences)
: > "$S/get-gone"
srun sheep watch --json > "$T/wa4.json" 2>&1; rc=$?
check "$rc $(python3 -c 'import json, sys; r = [x for x in json.load(open(sys.argv[1]))["rows"] if x["space"] == sys.argv[2]][0]; print(r["state"], "a key off the Team" in r["why"])' "$T/wa4.json" "$s0_raw")" "1 unread True" "…a page not found under a key list_teams gives no Team: unread, never gone"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); p = [v for k, v in d.items() if v.get("space") == sys.argv[2]][0]; json.dump({"teams": [{"id": p.get("team_id") or "tid-1", "name": "The Crew", "slug": p["team"]}]}, open(sys.argv[3], "w"))' "$S/state/sheep.json" "$s0_raw" "$S/teams.json"
srun sheep watch --json > "$T/wa5.json" 2>&1; rc=$?
check "$rc $(python3 -c 'import json, sys; print([x["state"] for x in json.load(open(sys.argv[1]))["rows"] if x["space"] == sys.argv[2]])' "$T/wa5.json" "$s0_raw")" "0 ['gone']" "…and gone where list_teams gives its Team (by its slug, the title another word)"
rm -f "$S/get-gone" "$S/teams.json"
mkdir -p "$T/nopins"
(export MEMO_SHEEP_STATE="$T/nopins" MEMO_SHEEP_MCP="http://127.0.0.1:9/mcp" SPACESHEEP_KEY=; unset SPACESHEEP_KEY
 "$B/keel" sheep watch --json > "$T/wa6.json" 2> "$T/wa6.err"); rc=$?
check "$rc $(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("rows"))' "$T/wa6.json" 2>&1)" "0 []" "…a host with no Team pin: no rows, no key and no server owed"
senv sh -c 'MEMO_SHEEP_MCP=http://127.0.0.1:9/mcp "$0" sheep watch --json' "$B/keel" > "$T/wa7.json" 2>/dev/null; rc=$?
check "$rc $(python3 -c 'import json, sys; print("unreachable" in json.load(open(sys.argv[1])).get("error", ""))' "$T/wa7.json" 2>&1)" "2 True" "…a server that will not answer: exit 2 and an error in JSON, never no answer"
printf 'private\n' > "$S/vis-$s0_raw"

# The update miss once more, with a room that goes down while the deploy is in flight: the page is unbound before
# the drain, kept until it drains, and then let go (left up) before a new Team page deploys
srun sheep "$CD" > /dev/null 2>&1
printf 'moved\n' > "$S/mode"; : > "$S/room-refuse-during-deploy"; s0=$(pin crew space); s0_raw=$(echo "$s0" | tr -d '"'); w0=$(grep -c -- "--space $s0_raw" "$S/cli.log"); d0=$(deletes)
printf '\nMoved twice.\n' >> "$CD"; git -C "$P/crew" commit -qam moved2
srun sheep "$CD" > "$T/mr.out" 2>&1; rc=$?
printf '\nAnd again.\n' >> "$CD"; git -C "$P/crew" commit -qam moved3
srun sheep "$CD" > "$T/mr2.out" 2>&1; rc2=$?
check "$rc $rc2 $(( $(grep -c -- "--space $s0_raw" "$S/cli.log") - w0 )) $(( $(deletes) - d0 ))" "1 1 1 0" "an update miss whose room will not read: written once, never deleted while unread"
has "$T/mr2.out" "its Saves did not read" "…the next deploy stops before any write, saying why"
rm -f "$S/room-refuse" "$S/state/team-holds.json"; printf 'ok\n' > "$S/mode"
srun sheep "$CD" > "$T/mr3.out" 2>&1
check "$? $(pin crew old_space) $(pin crew team_miss) $(pin crew team_strays) $(( $(deletes) - d0 ))" "0 $s0 null null 0" "…once the room reads, the page is let go, left up, and replaced by a new Team page"

# Update miss with an untaken owner comment answer: page kept until sheep pull --write takes it in, then let go
printf 'moved\n' > "$S/mode"; s0=$(pin crew space); s0_raw=$(echo "$s0" | tr -d '"'); d0=$(deletes)
cat > "$S/comments.json" <<'EOF4'
{"comments": [{"id": "c-miss1", "parent_id": null, "body": "B", "anchor_id": "D1", "created_at": "NOWSTAMP", "via": null, "author_email": "OWNMAIL"}]}
EOF4
ownmail "$S/comments.json"
printf '\nMoved comment.\n' >> "$CD"; git -C "$P/crew" commit -qam moved-comment
srun sheep "$CD" > "$T/mc1.out" 2>&1; rc=$?
check "$rc $(( $(deletes) - d0 )) $(pin crew space)" "1 0 $s0" "update miss with untaken comment answer: kept, not deleted"
has "$T/mc1.out" "not taken in yet" "…telling the caller to pull first"
rm -f "$S/state/team-holds.json"
check "$(kpy 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); o = m.line_plan(sys.argv[2])["owed"]; print("waits to be let go" in (o["space"] or ""), "delete it by hand" in (o["space"] or ""))' "$CD")" "True False" "…and line owes no page while the pending update miss holds, never telling the owner to delete it"
srun sheep pull "$CD" --write > "$T/mc-pull.out" 2>&1; rc=$?
check "$rc $(grep -A8 'D1 — Ship it' "$CD" | grep -A1 '➤ Answer:' | tail -1 | tr -d ' ')" "0 B" "…sheep pull --write takes the comment answer in from the kept page"
git -C "$P/crew" commit -qam "take comment from missed page"
printf 'ok\n' > "$S/mode"
srun sheep "$CD" > "$T/mc2.out" 2>&1; rc=$?
check "$rc $(pin crew old_space) $(pin crew team_miss) $(pin crew team_strays) $(( $(deletes) - d0 ))" "0 $s0 null null 0" "…next sheep lets the page go, leaves it up and makes a new Team page"
rm -f "$S/comments.json"
git -C "$P/crew" reset -q --hard HEAD^

# A page spacesheep no longer has (deleted by hand before the block): let go as M19 lets a lost page go, not a stop
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d[k].update(space="sp-pre", url="https://spacesheep.dev/@sam/sp-pre", team_space="x") for k in d if k.startswith("crew@")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
echo sp-pre >> "$S/deleted"; printf '\nGone.\n' >> "$CD"; git -C "$P/crew" commit -qam gone
n0=$(deploys)
srun sheep "$CD" > "$T/gn.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 )) $(grep '^deploy' "$S/cli.log" | tail -1 | grep -c -- '--space')" "0 1 0" "a deleted old page: let go, and the doc deploys to a new Team page"

# A routed run whose Routed: line names the session's own Team page: the same page, never a second one
SP=$(pin crew space | tr -d '"')
git -C "$P/crew" checkout -q -b claude/run
python3 - "$CD" "$SP" <<'PY'
import sys
t = open(sys.argv[1]).read().split("\n"); t.insert(1, ""); t.insert(2, "Routed: 2026-11-24T12:00:00Z · page %s · claude/run" % sys.argv[2])
open(sys.argv[1], "w").write("\n".join(t))
PY
git -C "$P/crew" commit -qam "routed to the run"
n0=$(deploys)
srun sheep "$CD" > "$T/rr.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 )) $(grep '^deploy' "$S/cli.log" | tail -1 | grep -c -- "--space $SP")" "0 1 1" "a routed run onto the session's own Team page: deployed there, no second page"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print([v.get("team_space") for k, v in d.items() if k.startswith("crew@claude/run:")])' "$S/state/sheep.json")" "['$SP']" "…and the run's pin carries the Team checked on that page"
# the same run on another host, whose state holds no pin of that page: no page owed there, and sheep refuses (round 3)
mkdir -p "$T/host2"
check "$(senv env MEMO_SHEEP_STATE="$T/host2" python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); o = m.line_plan(sys.argv[2])["owed"]; print("another host" in (o["space"] or ""))' "$B/keel" "$CD")" "True" "a routed run on a host that never checked its Routed: page into the Team: line owes no page there, saying why"
n0=$(deploys)
senv env MEMO_SHEEP_STATE="$T/host2" "$B/keel" sheep "$CD" > "$T/h2.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 ))" "1 0" "…and sheep there neither writes to it nor makes a page"
# …and when the server then reports that shared page outside the Team while its room goes down during the deploy, neither pin
# writes to it again: the miss unbinds every pin on the page, and lets it go once drained, never deleting it
printf 'moved\n' > "$S/mode"; : > "$S/room-refuse-during-deploy"; w0=$(grep -c -- "--space $SP" "$S/cli.log"); d0=$(deletes)
for n in 1 2; do printf '\nRun %s.\n' "$n" >> "$CD"; git -C "$P/crew" commit -qam "run $n"; srun sheep "$CD" > "$T/tw$n.out" 2>&1; done
git -C "$P/crew" checkout -q claude/x
printf '\nSession.\n' >> "$CD"; git -C "$P/crew" commit -qam session; srun sheep "$CD" > "$T/tw3.out" 2>&1
check "$(( $(grep -c -- "--space $SP" "$S/cli.log") - w0 )) $(( $(deletes) - d0 ))" "1 0" "a shared Team page reported outside the Team: written once, by neither pin again, not deleted while room refuses"
rm -f "$S/room-refuse" "$S/state/team-holds.json"; printf 'ok\n' > "$S/mode"
srun sheep "$CD" > /dev/null 2>&1
check "$? $(( $(deletes) - d0 ))" "0 0" "…and let go once drained, never deleted"

# A stray left on a doc's old key still holds the repo's Team pages after a rename (round 3)
cp "$CD" "$P/crew/docs/f.md"; git -C "$P/crew" add docs/f.md; git -C "$P/crew" commit -qm f
srun sheep "$P/crew/docs/f.md" > /dev/null 2>&1
# a stray-only pin, as team_undo leaves one: no page of its own, the checkout it was made in; and one made in another
# checkout of the same folder name, which never holds this one
CK=$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$P/crew/.git")
python3 - "$S/state/sheep.json" "$CK" <<'PY'
import json, sys
f, ck = sys.argv[1], sys.argv[2]
d = json.load(open(f))
for k in [k for k in d if k.startswith("crew@claude/x:docs/f.md")]:
    d[k] = {x: v for x, v in d[k].items() if x not in ("space", "url", "team_space", "sha")}
    d[k]["team_strays"] = [{"space": "sp-stray", "url": "https://spacesheep.dev/@sam/sp-stray", "checkout": ck}]
d["crew@claude/z:docs/z.md"] = {"team_strays": [{"space": "sp-elsewhere", "url": "https://spacesheep.dev/@sam/sp-elsewhere",
                                                 "checkout": "/elsewhere/crew/.git"}]}
json.dump(d, open(f, "w"))
PY
: > "$S/delete-refuse"
n0=$(deploys)
srun sheep "$CD" > "$T/rn0.out" 2>&1; rc=$?
check "$rc $(grep -c 'still up' "$T/rn0.out")" "0 0" "another doc's stray never holds a doc that already has its Team page"
lacks "$T/rn0.out" "sp-elsewhere" "…nor names a stray made in another checkout of the same folder name"
git -C "$P/crew" mv docs/f.md docs/g.md; git -C "$P/crew" commit -qm "f renamed"
n0=$(deploys)
srun sheep "$P/crew/docs/g.md" > "$T/rn.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 ))" "1 0" "a renamed doc whose old key holds a stray: no new page while it is up"
has "$T/rn.out" "sp-stray" "…naming the stray"
rm -f "$S/delete-refuse"; d0=$(deletes)
srun sheep "$P/crew/docs/g.md" > "$T/rn1.out" 2>&1
check "$? $(( $(deletes) - d0 ))" "1 0" "…keel never deletes the stray itself"
echo sp-stray >> "$S/deleted"   # the owner deletes it by hand
srun sheep "$P/crew/docs/g.md" > "$T/rn2.out" 2>&1
check "$? $(( $(deletes) - d0 ))" "0 0" "…and once the owner deleted it, the renamed doc deploys"
lacks "$T/rn.out" "sp-elsewhere" "…and the other checkout's stray was never read"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d.pop("crew@claude/z:docs/z.md", None); json.dump(d, open(f, "w"))' "$S/state/sheep.json"

# A Team title holding ": " and a dotted word is the title, not a domain in the audience
check "$(python3 - "$B/../lib" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import scope_publish as sp
base = {"uuid": "u", "visibility": "private", "team": {"id": "i", "slug": "t-crew", "name": "Client: acme.io"}}
a = dict(base, lives_in="Client: acme.io: its 2 members can view it.")
b = dict(base, lives_in="Client: acme.io: its 2 members and anyone at acme.io can view it.")
print(sp.team_problem("t-crew", a, False), sp.audience_wide(a), sp.team_problem("t-crew", b, False), sp.audience_wide(b))
print(sp.audience_wide({"visibility": "signed_in", "signedin": True, "access": {"signedin": True}}),
      sp.audience_wide({"space": {"visibility": "members"}}), sp.audience_read({"id": "u"}), sp.audience_read({"access": {"public": False}}))
PY
)" "$(printf "None [] None ['domain (lives in: Client: acme.io: its 2 members and anyone at acme.io can view it.)']\n['signedin'] ['members'] False True")" "a Team title with ': ' and a dot is read as the title, a domain after it is the audience, never a miss; signed_in and signedin are one word"

# A pin made before the scope had a Team (no `team` on it) is never written to under the block
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d[k].pop("team", None) for k in d if k.startswith("crew@claude/x:docs/d.md")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
printf '\nOlder.\n' >> "$CD"; git -C "$P/crew" commit -qam older
srun sheep "$CD" > "$T/old.out" 2>&1; rc=$?
check "$rc $(grep '^deploy' "$S/cli.log" | tail -1 | grep -c -- '--space')" "0 0" "a pin without a Team: the doc deploys to a new page"
has "$T/old.out" "was not checked into team t-crew" "…saying the old page is left as it is"

# A CLI below the floor: stopped before any deploy (an older CLI takes --team without a word), and before a let-go of a
# pin with no Team drains and drops its page (round 3)
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); [d[k].pop("team", None) for k in d if k.startswith("crew@claude/x:docs/d.md")]; json.dump(d, open(f, "w"))' "$S/state/sheep.json"
s0=$(pin crew space); o0=$(pin crew old_space)
printf '1.30.0\n' > "$S/version"; printf '\nFloor.\n' >> "$CD"; git -C "$P/crew" commit -qam floor
n0=$(deploys)
srun sheep "$CD" > "$T/fl.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 ))" "1 0" "a CLI below 1.35.0: refused, nothing deployed"
check "$(pin crew space) $(pin crew old_space)" "$s0 $o0" "…and the pinned page is not let go first"
has "$T/fl.out" "older than 1.35.0" "…naming the floor"
check "$(kpy 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); o = m.line_plan(sys.argv[2])["owed"]; print("older than 1.35.0" in (o["space"] or ""))' "$CD")" "True" "…and line owes no page an old CLI can never make, saying why"
printf 'nonsense\n' > "$S/version"
srun sheep "$CD" > "$T/fl2.out" 2>&1; rc=$?
check "$rc $(( $(deploys) - n0 ))" "1 0" "a version that does not read: refused, nothing deployed"
printf '1.38.0\n' > "$S/version"

# Every other fence stands
fenced() {   # fenced <doc> <label> [the fence's words]
  local n0; n0=$(deploys)
  srun sheep "$1" > "$T/f.out" 2>&1; local rc=$?
  check "$rc $(( $(deploys) - n0 ))" "1 0" "$2: not deployed"
  has "$T/f.out" "${3:-never mirrored}" "…by the fence"
  check "$(kpy 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); print(m.line_plan(sys.argv[2])["owed"]["space"] is not None)' "$1")" "True" "…and line owes no page"
}
fenced "$P/hush/docs/d.md" "a confidential scope with no block"
fenced "$P/quiet/docs/d.md" "a block that grants sessions' status only"
fenced "$P/archive/docs/d.md" "a guarded name inside the granting scope"
fenced "$P/transcripts/docs/d.md" "transcripts inside the granting scope"
fenced "$P/layer/rules/r.md" "the knowledge layer's rules/ inside the granting scope"
srun sheep "$P/layer/docs/l.md" > "$T/ld.out" 2>&1
check "$?" "0" "…while that layer's docs/ deploy to the Team"
printf '{"repos": {"crew": {}}, "scopes": {"sec": {"repos": "crew", "confidential": true' > "$REG"
fenced "$CD" "a torn registry" "do not read"
sed 's/"team": "t-crew"}},$/"team": ""}},/' "$T/reg.good" > "$REG"
fenced "$CD" "a block with an empty team"
cp "$T/reg.good" "$REG"

# The open scope deploys as before: no --team, no version read
n0=$(grep -c '^--version' "$S/cli.log")
srun sheep "$P/open/docs/d.md" > "$T/o.out" 2>&1; rc=$?
check "$rc $(grep '^deploy' "$S/cli.log" | tail -1 | grep -c -- '--team') $(( $(grep -c '^--version' "$S/cli.log") - n0 ))" "0 0 0" "an open repo deploys as before: no --team, no version read"
check "$(pin open team)" "null" "…and its pin names no Team"

# The judges and the note passes keep holding a published scope: nothing of it reaches a model provider
check "$(python3 - "$B/keel" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("m", sys.argv[1]).load_module()
t = {"id": "c1", "text": "could the intro say more about the crew's week", "at": "2026-11-24T10:00:00Z", "replies": [], "own": False,
     "owner": True, "bot": False, "resolved": False}
out = m.judge_threads([t], "crew")
print(sorted({by for _, by, _ in out.values()}), all("never mirrored" in w or "private" in w for _, _, w in out.values()))
print(m.lookout_tiers("crew@claude/x:docs/d.md", None, "claude/x", "docs/d.md", {"space": "sp"}, [t], {"c1": 1}, {}, True)[0])
print(bool(m.never_mirrored("crew", "")), m.fence_stands(m.never_mirrored("crew", "")))
PY
)" "$(printf "['held'] True\n[]\nTrue True")" "judge_threads holds, lookout_tiers judges nothing, the note passes' fence stands for the published scope"

# Round 5: the lookout's routed road keeps doc_page's guards; a held time that does not read holds; a let-go keeps an
# older lost page listed; a pin holding another checkout's stray is that checkout's. A state of their own.
git -C "$P/crew" checkout -q -b claude/lk
# dated a day back from now: the lookout reads a Routed page for ROUTED_DAYS (14) after its line, so a fixed date
# turned this case red on 2026-12-09, fourteen days after the 2026-11-25 it once held
python3 -c 'import sys, datetime as d; p = sys.argv[1]; at = (d.datetime.now(d.timezone.utc) - d.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"); t = [l for l in open(p).read().split("\n") if not l.startswith("Routed:")]; t[1:1] = ["", "Routed: " + at + " · page sp-letgo · claude/lk"]; open(p, "w").write("\n".join(t))' "$CD"
git -C "$P/crew" commit -qam "routed for the lookout"
mkdir -p "$T/lk"
cat > "$T/lk/case.py" <<'PY2'
import json, os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("keel", sys.argv[1]).load_module()
repo, ck = m.Path(sys.argv[2]), sys.argv[3]
key = "crew@claude/lk:docs/d.md"
m.repo_tops = lambda pinned: {"crew": repo}
m.sheep_key = lambda: "k"
class FakeMcp:
    def __init__(self, *a, **k): self.key = "k"
    def call(self, *a, **k): return {}
m.Mcp = FakeMcp
read = []
m.sheep_comments = lambda mcp, k, space, **kw: (read.append(space), {"comments": []})[1]
def look(pin):
    del read[:]
    m.update_pin(key, lambda p: dict(pin))
    m.lookout_events({}, {"open": {}, "comments": {}, "pending": [], "read": {}}, m.pins(), [], [None, 0], False, [], only={key})
    return list(read), m.pins()[key]
r0, _ = look({})
r1, _ = look({"old_space": "sp-letgo", "let_go": ["sp-letgo"], "checkout": ck})
theirs = {"space": "sp-theirs", "url": "https://x/@o/sp-theirs", "team": "t-crew", "team_space": "sp-theirs",
          "checkout": "/elsewhere/crew/.git", "branch": "claude/lk", "sha": "abc"}
r2, p2 = look(theirs)
print(r0, r1, r2, p2 == theirs)
os.makedirs(str(m.SHEEP_STATE), exist_ok=True)
open(str(m.SHEEP_STATE / m.TEAM_HOLDS), "w").write(json.dumps({"t-crew": {"at": "soon", "why": "w"}}))
print(m.team_hold("t-crew") is not None)
m.drain_saves = lambda *a, **k: None
m.update_pin("crew@claude/lg2:docs/d.md", lambda p: {"space": "sp-X", "old_space": "sp-Z", "checkout": ck})
print(m.team_let_go("crew@claude/lg2:docs/d.md", "sp-X", None, {})["let_go"])
print(m.team_pin_foreign({"team_strays": [{"space": "s", "checkout": "/elsewhere/crew/.git"}]}, repo),
      m.team_pin_foreign({"team_strays": [{"space": "s", "checkout": ck}]}, repo))
PY2
check "$(senv env MEMO_SHEEP_STATE="$T/lk/state" python3 "$T/lk/case.py" "$B/keel" "$P/crew" "$CK" 2>/dev/null)" "$(printf "['sp-letgo'] [] [] True\nTrue\n['sp-Z', 'sp-X']\nTrue False")" "the lookout reads a doc's Routed page, never a let-go one nor another checkout's Team pin, which it leaves as it was; a held time that does not read holds; a let-go keeps an older lost page listed; a pin with another checkout's stray is that checkout's"
git -C "$P/crew" checkout -q claude/x

# The landing review's round 1: a registry-guarded name or an unread policy fences scope_publish; `line` owes a
# current page while its Team is held, and no page while a stray of this checkout is up; a let-go keeps the page
# while the owner's comments there answer a D-item not taken in; an adoption keeps both pins' let-go pages
mkdir -p "$T/r1"
cat > "$T/r1/case.py" <<'PY3'
import json, os, sys
from importlib.machinery import SourceFileLoader as L
sys.path.insert(0, os.path.join(os.path.dirname(sys.argv[1]), "..", "lib"))
import scope_publish as sp
class Gate:
    PRIVATE_UNREAD, PRIVATE_REPOS = False, ("transcripts",)
    def __init__(self, policy): self.policy = policy
    def _confidential_policy(self): return self.policy
    def confidential_roots(self): return None if self.policy is None else self.policy[0]
class Core:
    def read_registry(self): return {}, False
    def scope_sheep(self, path, reg=None): return {"publish": "pages", "team": "t-crew"}
print(sp.scope_publish(Core(), Gate(((), (), ("secretco",))), "/v/secretco/docs/d.md", "secretco", "docs/d.md"),
      sp.scope_publish(Core(), Gate(None), "/v/crew/docs/d.md", "crew", "docs/d.md"),
      sp.scope_publish(Core(), Gate(((), (), ("secretco",))), "/v/crew/docs/d.md", "crew", "docs/d.md"))
m = L("m", sys.argv[1]).load_module()
doc, ck = sys.argv[2], sys.argv[3]
plan = m.line_plan(doc)
key = "%s@%s:%s" % (plan["repo"], plan["branch"], plan["rel"])
sha = m.git(plan["top"], "log", "-1", "--format=%H", "--", plan["rel"], "docs/d").stdout.strip()
m.update_pin(key, lambda p: dict(p, sha=sha, url="https://x/@o/sp-cur", space="sp-cur", fmt=m.PAGE_FMT, team="t-crew",
                                 team_space="sp-cur", checkout=ck, link_shown="https://x/@o/sp-cur"))
m.team_hold_set("t-crew", "a miss", "https://x/@o/sp-m")
blk = {"publish": "pages", "team": "t-crew"}
current = m.team_page_refused(plan, plan["top"], plan["text"], blk)
m.update_pin(key, lambda p: dict(p, sha="old"))
stale = m.team_page_refused(plan, plan["top"], plan["text"], blk) or ""
os.remove(str(m.SHEEP_STATE / m.TEAM_HOLDS))
m.update_pin(key, lambda p: dict({k: v for k, v in p.items() if k not in ("space", "url", "team_space")},
                                 team_strays=[{"space": "sp-st", "url": "https://x/@o/sp-st", "checkout": ck}]))
stray = m.team_page_refused(plan, plan["top"], plan["text"], blk) or ""
print(current, "is held" in stale, "still up" in stray)
class FakeMcp:
    def __init__(self, *a, **k): pass
m.Mcp = FakeMcp
m.drain_saves = lambda *a, **k: None
m.read_threads = lambda *a, **k: [{"id": "c1", "text": "B", "replies": [], "resolved": False, "anchor": "D1",
                                   "at": "2026-11-26T10:00:00Z", "bot": False}]
k2 = "crew@claude/lg3:docs/d.md"
m.update_pin(k2, lambda p: {"space": "sp-Y", "url": "https://x/@o/sp-Y", "checkout": ck})
try:
    m.team_let_go(k2, "sp-Y", m.Path(doc), m.pins()[k2])
    kept = False
except m.Stop as e:
    kept = "not taken in yet" in str(e) and m.pins()[k2].get("space") == "sp-Y"
m.read_threads = lambda *a, **k: []
gone = m.team_let_go(k2, "sp-Y", m.Path(doc), m.pins()[k2]).get("space") is None
print(kept, gone)
PY3
check "$(senv env MEMO_SHEEP_STATE="$T/r1/state" python3 "$T/r1/case.py" "$B/keel" "$CD" "$CK" 2>/dev/null)" "$(printf 'None None {%s}\nNone True True\nTrue True' "'publish': 'pages', 'team': 't-crew'")" "a registry-guarded name or an unread policy fences the Team; line owes a current page while its Team is held, and none while a stray is up; a let-go keeps the page until the owner's comment answer is taken in"
# an adoption keeps both pins' let-go pages (the landing review, round 1): a rename on its own branch
git -C "$P/crew" checkout -q -b claude/ad claude/x
git -C "$P/crew" mv docs/d.md docs/e.md; git -C "$P/crew" commit -qm rename
cat > "$T/r1/adopt.py" <<'PY4'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
top, ck = m.Path(sys.argv[2]), sys.argv[3]
old, new = "crew@claude/ad:docs/d.md", "crew@claude/ad:docs/e.md"
m.update_pin(old, lambda p: {"space": "sp-A", "url": "https://x/@o/sp-A", "sha": "s", "let_go": ["sp-old"],
                             "team_miss": {"space": "sp-A", "url": "https://x/@o/sp-A", "checkout": ck}, "checkout": ck})
m.update_pin(new, lambda p: {"let_go": ["sp-mine"]})
m.adopt_page(top, "claude/ad", "docs/e.md", new, "crew", ref="HEAD")
print(m.pins()[new].get("space"), m.pins()[new].get("let_go"),
      (m.pins()[new].get("team_miss") or {}).get("space"), m.pins()[old].get("team_miss"))
PY4
check "$(senv env MEMO_SHEEP_STATE="$T/r1/st2" python3 "$T/r1/adopt.py" "$B/keel" "$P/crew" "$CK" 2>/dev/null)" "sp-A ['sp-mine', 'sp-old'] sp-A None" "an adoption keeps the page, both pins' let-go pages, and moves team_miss to the new pin"
git -C "$P/crew" checkout -q claude/x

# The landing review's fixes (sheep-teams S4): a Team page's comments and Saves count only as the owner's; a let-go waits
# on the owner's notes and feedback too, judged by the pull's own rules; a Save drained from a deleted page still pulls
cat > "$T/r1/fix.py" <<'PY5'
import json, os, sys
from importlib.machinery import SourceFileLoader as L
sys.path.insert(0, os.path.join(os.path.dirname(sys.argv[1]), "..", "lib"))
import scope_publish as sp
m = L("m", sys.argv[1]).load_module()
own, doc, ck = sys.argv[2], sys.argv[3], sys.argv[4]
# an update answer naming the pinned page's team by id alone is that team; another id is still a miss
idonly = {"is_update": True, "visibility": "private", "team": {"id": "a81e-team", "name": "crew"}}
print(sp.team_problem("t-crew", idonly, True, pin_team_id="a81e-team"),
      bool(sp.team_problem("t-crew", idonly, True, pin_team_id="zz-other")), bool(sp.team_problem("t-crew", idonly, True)))
# a member's comment on a Team page is held; the owner's (by address) is taken; the text form has no address: held
raw = {"comments": [{"id": "o1", "body": "A", "anchor_id": "D1", "created_at": "2026-11-26T10:00:00Z", "author_email": own},
                    {"id": "x1", "body": "B", "anchor_id": "D2", "created_at": "2026-11-26T10:01:00Z",
                     "author_email": "pat" + own[own.index("@"):]}]}
th = m.comment_threads(raw, team=True)
print(sorted(m.sheep_answers(th, {}, doc="")[0]["items"]), [t["id"] for t in th if t.get("held")],
      sorted(m.sheep_answers(m.comment_threads(raw), {}, doc="")[0]["items"]))
txt = "[id: t1] D1 @owner (2026-11-26T10:00:00Z): A\n"
print([t.get("held") for t in m.comment_threads(txt, team=True)], [t.get("held") for t in m.comment_threads(txt)])
# a Team page's Save: only a listed viewer is the owner's, and none while the key is unset
print(m.team_owner_viewer("Sam"), m.team_owner_viewer("Pat"))
# read_threads passes the pin's `sent`: a session's own reply in the text form is never the owner's late reply
m.sheep_comments = lambda *a, **k: "[id: t1] D1 @owner (2026-11-26T10:00:00Z): A\n  [id: r9] @owner (2026-11-26T10:05:00Z): Thanks, noted.\n"
pin = {"taken": ["t1"], "seen_replies": {"t1": []}, "sent": ["r9"]}
print(sorted(m.sheep_answers(m.read_threads(None, "k", "sp", 5, False, sent=pin["sent"]), pin, doc="")[0]["items"]),
      sorted(m.sheep_answers(m.read_threads(None, "k", "sp", 5, False), pin, doc="")[0]["items"]))
# a malformed stray entry never crashes line's plan
plan = m.line_plan(doc)
key = "%s@%s:%s" % (plan["repo"], plan["branch"], plan["rel"])
m.update_pin(key, lambda p: dict(p, team_strays=["sp-x"]))
print(m.team_page_refused(plan, plan["top"], plan["text"], {"publish": "pages", "team": "t-crew"}) is None or "ok")
m.update_pin(key, lambda p: {k: v for k, v in p.items() if k != "team_strays"})
# team_let_go keeps the page for the owner's open feedback, and lets it go past a D-thread git's newer answer keeps open
class FakeMcp:
    def __init__(self, *a, **k): pass
m.Mcp = FakeMcp
m.drain_saves = lambda *a, **k: None
k3 = "crew@claude/lg4:docs/d.md"
m.update_pin(k3, lambda p: {"space": "sp-Z", "url": "https://x/@o/sp-Z", "checkout": ck})
m.read_threads = lambda *a, **k: [{"id": "f1", "text": "Please also cover the rollback plan.", "replies": [], "resolved": False,
                                   "anchor": None, "at": "2026-11-26T10:00:00Z", "bot": False}]
try:
    m.team_let_go(k3, "sp-Z", m.Path(doc), m.pins()[k3])
    fb = False
except m.Stop as e:
    fb = "open feedback" in str(e) and m.pins()[k3].get("space") == "sp-Z"
m.read_threads = lambda *a, **k: [{"id": "c9", "text": "B", "replies": [], "resolved": False, "anchor": "D1",
                                   "at": "2000-01-01T00:00:00Z", "bot": False}]
m.git_answer_since = lambda *a, **k: True
gone = m.team_let_go(k3, "sp-Z", m.Path(doc), m.pins()[k3], top=m.Path(plan["top"]), rel=plan["rel"],
                     text=plan["text"]).get("space") is None
print(fb, gone)
# round 2: a member's Claude Code reply names no owner and marks nothing taken; only the overlay's address does
mem = "pat" + own[own.index("@"):]
raw2 = {"comments": [{"id": "a1", "body": "memo: D2 taken into the doc", "anchor_id": "D2", "via": "claude",
                      "created_at": "2026-11-26T09:00:00Z", "author_email": mem, "parent_id": "o2"},
                     {"id": "x2", "body": "B", "anchor_id": "D1", "created_at": "2026-11-26T09:01:00Z", "author_email": mem},
                     {"id": "o2", "body": "A", "anchor_id": "D2", "created_at": "2026-11-26T09:02:00Z", "author_email": own}]}
th2 = m.comment_threads(raw2, team=True)
print(sorted(m.sheep_answers(th2, {}, doc="")[0]["items"]), sorted(m.taken_ids(th2, {})))
# a held comment prints as a Team member's, never the owner's
print([l.split(",")[0].strip() for l in m.thread_lines([t for t in th2 if t["id"] == "x2"][0], {}, "")[2:3]])
# the scope decides a Routed: page's rules: a crew doc with no pin reads as a Team page
print(m.team_read({}, m.Path(plan["top"]), "crew@claude/run:docs/d.md"), m.team_read({}, None, None))
# with no owner address set, a let-go keeps the page rather than read every comment as no one's
m.owner_email = lambda: None
try:
    m.team_let_go(k3, "sp-Z", m.Path(doc), m.pins()[k3])
    noaddr = False
except m.Stop as e:
    noaddr = "owner-email" in str(e)
print(noaddr)
# round 3: with no owner address, the routed gate refuses a Team page's unattributable comments rather than pass them
m.Mcp = FakeMcp
m.room_saves = lambda *a, **k: []
m.sheep_comments = lambda *a, **k: {"comments": [{"id": "o9", "body": "Why not B?", "anchor_id": "D1",
                                                  "created_at": "2026-11-26T10:00:00Z", "author_email": own}]}
rk = "crew@claude/x:docs/d.md"
why = m.routed_check(rk, plan["text"], "sp-R", {"space": "sp-R"}, top=m.Path(plan["top"]), log=False)[0] or ""
# team_read follows the doc's confidentiality, not a grant: an open repo's page reads open
projects = os.path.dirname(plan["top"])
print("owner-email" in why, m.team_read({}, m.Path(projects) / "hush", "hush@claude/x:docs/d.md"),
      m.team_read({}, m.Path(projects) / "open", "open@claude/x:docs/d.md"))
# a pin moved off a missed page it never drained (a Routed: page) keeps the miss pending, never deleted unread
k5 = "crew@claude/lg5:docs/d.md"
m.update_pin(k5, lambda p: {"space": "sp-Y", "url": "https://x/@o/sp-Y", "checkout": ck,
                            "team_miss": {"space": "sp-X", "url": "https://x/@o/sp-X", "checkout": ck}})
m.team_gone = lambda *a, **k: None
m.team_strays_left(k5, checkout=ck)
print(m.pins()[k5].get("team_strays"), (m.pins()[k5].get("team_miss") or {}).get("space"))
# line owes no page whose let-go would refuse for want of an owner address
m.update_pin(key, lambda p: dict({k: v for k, v in p.items() if k not in ("team", "team_space")}, space="sp-old",
                                 url="https://x/@o/sp-old", sha="zz"))
print("owner-email" in (m.team_page_refused(plan, plan["top"], plan["text"], {"publish": "pages", "team": "t-crew"}) or ""))
PY5
check "$(senv env MEMO_SHEEP_STATE="$T/r1/st3" python3 "$T/r1/fix.py" "$B/keel" "$OWNMAIL" "$CD" "$CK" 2>/dev/null)" "$(printf "None True True\n['D1'] ['x1'] ['D1', 'D2']\n[True] [None]\nTrue False\n[] ['D1']\nTrue\nTrue True\n['D2'] []\n['a Team member']\nTrue False\nTrue\nTrue True False\nNone sp-X\nTrue")" "a Team page takes only the owner's comments and listed Saves; an id-only update answer is its own team; read_threads passes sent; a bad stray is skipped; a let-go waits on feedback but not on a thread git kept open"

# a main page giving way to a landed branch page keeps main's own pending update miss (its only record)
git -C "$P/crew" checkout -q main 2>/dev/null || git -C "$P/crew" checkout -q -b main
cat > "$T/r1/adopt2.py" <<'PY6'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
top, ck = m.Path(sys.argv[2]), sys.argv[3]
mk, bk = "crew@main:docs/d.md", "crew@claude/x:docs/d.md"
miss = {"space": "sp-M", "url": "https://x/@o/sp-M", "checkout": ck}
m.update_pin(mk, lambda p: {"space": "sp-M", "url": "https://x/@o/sp-M", "sha": "s", "team_miss": miss, "checkout": ck})
m.update_pin(bk, lambda p: {"space": "sp-B", "url": "https://x/@o/sp-B", "sha": "t", "checkout": ck})
# the branch landed and main's page holds no thread or Save: the give-way road, its reads stood in for
class FakeMcp:
    m = None
    def __init__(self, *a, **k): pass
m.landed_pin = lambda *a, **k: bk
m.team_pin_foreign = lambda *a, **k: False
m.sheep_key = lambda: "k"
m.LazyMcp = FakeMcp
m.read_threads = lambda *a, **k: []
m.drain_saves = lambda *a, **k: None
m.adopt_page(top, "main", "docs/d.md", mk, "crew", ref="HEAD")
q = m.pins()[mk]
print(q.get("space"), (q.get("team_miss") or {}).get("space"), (q.get("team_miss") or {}).get("drained"))
PY6
out=$(senv env MEMO_SHEEP_STATE="$T/r1/st4" python3 "$T/r1/adopt2.py" "$B/keel" "$P/crew" "$CK" 2>/dev/null)
git -C "$P/crew" checkout -q claude/x
check "$out" "sp-B sp-M True" "main's page giving way to the branch's keeps main's pending update miss, drained by the read it just made (the S4 fix round)"

# The S4 fix round: the routed gate refuses a Team page's text-form comments with the owner's address set; a fence that
# does not read stops a pull and the gate rather than judge an open page by the Team rules; kept_miss marks main's
# drained miss and keeps an undrained one apart; a missed page a pin was moved off drains by its own cursor
cat > "$T/r1/fr.py" <<'PY7'
import json, os, sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
doc, ck, phase = sys.argv[2], sys.argv[3], sys.argv[4]
plan = m.line_plan(doc)
top = m.Path(plan["top"])
projects = top.parent
class FakeMcp:
    def __init__(self, *a, **k): pass
m.Mcp = FakeMcp
m.room_saves = lambda *a, **k: []
if phase == "torn":
    # a registry caught mid-write: an open repo's page is neither gated nor pulled by the Team rules, "run it again"
    ok = "open@claude/x:docs/d.md"
    print(m.fence_unread({}, projects / "open", ok), m.fence_unread({"team": "t-crew"}, projects / "open", ok))
    m.sheep_comments = lambda *a, **k: {"comments": []}
    print("run it again" in (m.routed_check(ok, "", "sp-O", {"space": "sp-O"}, top=projects / "open", log=False)[0] or ""))
    m.update_pin(ok, lambda p: {"space": "sp-O", "url": "https://x/@o/sp-O", "sha": "s"})
    try:
        m.sheep_pull(str(projects / "open" / "docs" / "d.md"))
        print("pulled")
    except m.Stop as e:
        print("run it again" in str(e))
    sys.exit(0)
if phase == "pull":
    # the pull stops, nothing taken, on Team comments it cannot attribute: no owner address set, or the text form
    # (the second landing review), as routed_check does, rather than report a pull that ignored them
    ck_ = "crew@claude/x:docs/d.md"
    m.update_pin(ck_, lambda p: {"space": "sp-P", "url": "https://x/@o/sp-P", "sha": "s", "team": "t-crew", "checkout": ck})
    def pull():
        try:
            m.sheep_pull(doc)
            return "pulled"
        except m.Stop as e:
            return "owner-email" if "keel/owner-email" in str(e) else "text form" if "text form" in str(e) else str(e)[:80]
    m.sheep_comments = lambda *a, **k: "[id: o1] D1 @sam (2026-11-26T10:00:00Z): Why not B?\n"
    print(pull())
    m.owner_email = lambda: None
    m.sheep_comments = lambda *a, **k: {"comments": [{"id": "o9", "body": "B", "anchor_id": "D1",
                                                      "created_at": "2026-11-26T10:00:00Z", "author_email": "%s@%s" % ("x", "y.example")}]}
    print(pull())
    sys.exit(0)
print(m.fence_unread({}, projects / "open", "open@claude/x:docs/d.md"))
# with the owner's address set, a held comment in the text form names no author: refused, never passed unanswered
m.sheep_comments = lambda *a, **k: "[id: o1] D1 @sam (2026-11-26T10:00:00Z): Why not B? I want B here.\n"
why = m.routed_check("crew@claude/x:docs/d.md", plan["text"], "sp-R", {"space": "sp-R"}, top=top, log=False)[0] or ""
print("text form" in why)
# a JSON comment that names no address is no member's either: refused the same way, never passed unanswered
m.sheep_comments = lambda *a, **k: {"comments": [{"id": "o2", "body": "Why not B? I want B here.", "anchor_id": "D1",
                                                  "created_at": "2026-11-26T10:00:00Z"}]}
why = m.routed_check("crew@claude/x:docs/d.md", plan["text"], "sp-R", {"space": "sp-R"}, top=top, log=False)[0] or ""
print("no address" in why)
# kept_miss: main's miss on the page adopt_page just drained is drained; an undrained one never goes to the strays
mm = {"space": "sp-M", "url": "u", "checkout": ck}
def brief(kept):
    return None if kept is None else sorted((f, (v.get("space"), bool(v.get("drained"))) if isinstance(v, dict)
                                             else [x.get("space") for x in v]) for f, v in kept.items())
print(brief(m.kept_miss({"team_miss": mm}, {}, "sp-M")), brief(m.kept_miss({"team_miss": mm}, {"team_miss": {"space": "sp-W"}})),
      brief(m.kept_miss({"team_miss": mm}, {"team_miss": {"space": "sp-W", "drained": True}})))
# line_first keeps the missed page's cursors on the miss; drain_saves(miss=True) reads and moves those, never the pin's
k = "crew@claude/fr:docs/d.md"
m.update_pin(k, lambda p: {"space": "sp-X", "url": "https://x/@o/sp-X", "events_after": 4, "events_at": "2026-11-26T09:00:00Z",
                           "checkout": ck, "team_miss": {"space": "sp-X", "url": "https://x/@o/sp-X", "checkout": ck}})
q = m.line_first(k, m.pins()[k], "sp-Y")
print(q["space"], q.get("events_after"), q["team_miss"].get("events_after"))
class Room:
    def call(self, name, args):
        evs = [{"seq": n, "at": "2026-11-26T10:0%d:00Z" % n, "name": m.SAVE_EVENT, "from": {"name": "Sam"},
                "data": {"items": {"D1": "A"}}} for n in (3, 5)]
        return {"events": [e for e in evs if e["seq"] > args["after"]], "next_after": max([args["after"]] + [e["seq"] for e in evs])}
m.drain_saves(Room(), k, "sp-X", row={"repo": "crew", "branch": "claude/fr", "doc": "docs/d.md"}, miss=True)
q = m.pins()[k]
print([sv["seq"] for sv in q.get("saves") or []], q.get("events_after"), q["team_miss"].get("events_after"))
# the miss-only let-go marks the miss drained and leaves the pin's page; team_strays_left then settles the miss, the
# missed page left up as it is (never deleted)
m.drain_saves = lambda *a, **k: None
m.read_threads = lambda *a, **k: []
q = m.team_let_go(k, "sp-X", m.Path(doc), dict(q, url="https://x/@o/sp-X"), miss_only=True)
print(q["space"], q["team_miss"].get("drained"), q.get("let_go"))
def no_delete(*a, **k):
    raise AssertionError("a delete")
m.team_gone = no_delete
print(m.team_strays_left(k, checkout=ck), m.pins()[k].get("team_miss"), m.pins()[k].get("team_strays"))
PY7
check "$(senv env MEMO_SHEEP_STATE="$T/r1/st5" python3 "$T/r1/fr.py" "$B/keel" "$CD" "$CK" ok 2>/dev/null)" "$(printf "None\nTrue\nTrue\n[('team_miss', ('sp-M', True))] None [('team_miss', ('sp-M', False))]\nsp-Y None 4\n[5] None 5\nsp-Y True ['sp-X']\n[] None None")" "the routed gate refuses Team comments naming no author (the text form, or no address); kept_miss drains main's own, keeps an undrained miss apart and settles a drained one; a missed page drains by its own cursor, then is let go, never deleted"
head -c 40 "$T/reg.good" > "$(cfg_own wharf/repos.json)"
out=$(senv env MEMO_SHEEP_STATE="$T/r1/st6" python3 "$T/r1/fr.py" "$B/keel" "$CD" "$CK" torn 2>/dev/null)
cp "$T/reg.good" "$(cfg_own wharf/repos.json)"
check "$out" "$(printf "the scope registry does not read None\nTrue\nTrue")" "a registry caught mid-write: an open page's gate and pull say run it again, never judge by the Team rules"
check "$(senv env MEMO_SHEEP_STATE="$T/r1/st7" python3 "$T/r1/fr.py" "$B/keel" "$CD" "$CK" pull 2>/dev/null)" "$(printf "text form\nowner-email")" "sheep pull stops, nothing taken, on Team comments it cannot attribute: the text form, or no owner address set"
# …and sheep's own road: a pin moved off its missed page drains that page by the miss's cursor and lets it go (left up); its
# own Team page is sent nothing while the Save it drained waits
FRS="$T/fr-state"; mkdir -p "$FRS"
frpin() { python3 -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1]))["crew@claude/x:docs/d.md"].get(sys.argv[2])))' "$FRS/sheep.json" "$1"; }
printf '\nA page of its own.\n' >> "$CD"; git -C "$P/crew" commit -qam fr-own
senv env MEMO_SHEEP_STATE="$FRS" "$B/keel" sheep "$CD" > "$T/fr0.out" 2>&1
SPX=$(frpin space | tr -d '"'); d0=$(deletes)
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["crew@claude/x:docs/d.md"]["team_miss"] = {"space": "sp-missed", "url": "https://spacesheep.dev/@sam/sp-missed", "checkout": sys.argv[2], "events_after": 0}; json.dump(d, open(f, "w"))' "$FRS/sheep.json" "$CK"
cat > "$S/events.json" <<'EOF8'
[{"seq": 30, "at": "2026-11-26T11:00:00Z", "name": "memo-save", "from": {"name": "Sam"}, "data": {"items": {"D2": "A - one"}, "comments": [], "feedback": ""}}]
EOF8
printf '\nMissed and moved.\n' >> "$CD"; git -C "$P/crew" commit -qam missed-moved
senv env MEMO_SHEEP_STATE="$FRS" "$B/keel" sheep "$CD" > "$T/fr.out" 2>&1; rc=$?
check "$rc $(( $(deletes) - d0 )) $(frpin team_miss) $(frpin space | tr -d '"') $(grep '^deploy' "$S/cli.log" | tail -1 | grep -c -- "--space $SPX") $(frpin let_go | grep -c sp-missed)" "1 0 null $SPX 0 1" "a pin moved off its undrained missed page: that page drained and let go, never deleted, and the doc's own Team page waits for the Save taken off it (deploy_guard)"
check "$(frpin saves | python3 -c 'import json, sys; print([s["data"]["items"] for s in json.load(sys.stdin) or []])')" "[{'D2': 'A - one'}]" "…the Save typed on the missed page drained into the pin first"
rm -f "$S/events.json"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["crew@claude/x:docs/d.md"]["saves"] = []; json.dump(d, open(f, "w"))' "$FRS/sheep.json"
# …the owner's untaken comment on such a page holds it, and the pull reads that page first, so the next deploy lets it go
# (the fix round's review)
frmiss() { python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d[sys.argv[3]]["team_miss"] = {"space": sys.argv[2], "url": "https://spacesheep.dev/@sam/" + sys.argv[2], "checkout": sys.argv[4], "events_after": 0}; json.dump(d, open(f, "w"))' "$FRS/sheep.json" "$1" "${2:-crew@claude/x:docs/d.md}" "$CK"; }
frmiss sp-missed2; d0=$(deletes)
cat > "$S/comments.json" <<'EOF9'
{"comments": [{"id": "c-fr1", "parent_id": null, "body": "A", "anchor_id": "D1", "created_at": "NOWSTAMP", "via": null, "author_email": "OWNMAIL"}]}
EOF9
ownmail "$S/comments.json"
printf '\nMissed with a word.\n' >> "$CD"; git -C "$P/crew" commit -qam missed-word
senv env MEMO_SHEEP_STATE="$FRS" "$B/keel" sheep "$CD" > "$T/fr2.out" 2>&1; rc=$?
check "$rc $(( $(deletes) - d0 )) $(frpin team_miss | python3 -c 'import json, sys; print(json.load(sys.stdin)["space"])')" "1 0 sp-missed2" "a missed page holding the owner's untaken comment: kept, the deploy stopped"
has "$T/fr2.out" "not taken in yet" "…saying the pull takes it first"
senv env MEMO_SHEEP_STATE="$FRS" "$B/keel" sheep pull "$CD" --write > "$T/fr2p.out" 2>&1; rc=$?
check "$rc $(grep -A8 'D1 — Ship it' "$CD" | grep -A1 '➤ Answer:' | tail -1 | tr -d ' ') $(tail -1 "$S/mcp.log" | grep -c '"uuid": "sp-missed2"')" "0 A 1" "…the pull reads the missed page first, takes the owner's answer and replies there"
has "$T/fr2p.out" "is read first" "…saying which page it read"
git -C "$P/crew" commit -qam "take the missed page's word"
senv env MEMO_SHEEP_STATE="$FRS" "$B/keel" sheep "$CD" > "$T/fr3.out" 2>&1; rc=$?
check "$rc $(( $(deletes) - d0 )) $(frpin team_miss)" "0 0 null" "…and the next deploy lets it go, never deleting it"
rm -f "$S/comments.json"
# a missed page is drained and let go even when a Routed: line naming another host's Team page then stops the deploy
frmiss sp-missed3; d0=$(deletes)
python3 -c 'import sys; p = sys.argv[1]; t = open(p).read().split("\n"); t[1:1] = ["", "Routed: 2026-11-27T10:00:00Z · page sp-H · claude/x"]; open(p, "w").write("\n".join(t))' "$CD"
git -C "$P/crew" commit -qam "routed to another host's page"
senv env MEMO_SHEEP_STATE="$FRS" "$B/keel" sheep "$CD" > "$T/fr4.out" 2>&1; rc=$?
check "$rc $(( $(deletes) - d0 )) $(frpin team_miss)" "1 0 null" "a missed page is drained and let go (never deleted) before a Routed: page another host holds stops the deploy"
has "$T/fr4.out" "another host" "…which still stops, saying why"
git -C "$P/crew" reset -q --hard HEAD^
# an update miss keeps a twin's own undrained miss of another page (that page's only record)
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); k = "crew@claude/x:docs/d.md"; d[k]["space"] = d[k]["team_space"] = sys.argv[2]; d[k]["gave_up_space"] = None; d[k]["let_go"] = [x for x in d[k].get("let_go") or [] if x != sys.argv[2]]; d[k]["old_space"] = None; d["crew@claude/x:docs/r.md"] = {"space": sys.argv[2], "team": "t-crew", "team_space": sys.argv[2], "checkout": sys.argv[3], "team_miss": {"space": "sp-twin", "url": "https://spacesheep.dev/@sam/sp-twin", "checkout": sys.argv[3]}}; d["crew@claude/x:docs/q.md"] = {"space": sys.argv[2], "team": "t-crew", "team_space": sys.argv[2], "checkout": sys.argv[3], "team_miss": {"space": "sp-twin2", "url": "https://spacesheep.dev/@sam/sp-twin2", "checkout": sys.argv[3], "drained": True}}; json.dump(d, open(f, "w"))' "$FRS/sheep.json" "$SPX" "$CK"
printf 'moved\n' > "$S/mode"; printf '\nTwin miss.\n' >> "$CD"; git -C "$P/crew" commit -qam twin-miss; d0=$(deletes)
senv env MEMO_SHEEP_STATE="$FRS" "$B/keel" sheep "$CD" > "$T/fr5.out" 2>&1
printf 'ok\n' > "$S/mode"; rm -f "$FRS/team-holds.json"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print((d["crew@claude/x:docs/r.md"].get("team_miss") or {}).get("space"), d["crew@claude/x:docs/r.md"].get("team_space"), [x["space"] for x in d["crew@claude/x:docs/q.md"].get("team_strays") or []], d["crew@claude/x:docs/q.md"].get("team_miss"))' "$FRS/sheep.json") $(( $(deletes) - d0 ))" "sp-twin None [] None 0" "an update miss unbinds a twin on the page but keeps its own undrained miss of another page as it is, settles a drained one, and deletes nothing"

# a page let go is settled on every pin that marked it, a twin's undrained mark included (the let-go drained the page's
# comments, which the twins share), so no twin's `line` waits on a page already let go; another page's mark stays
mkdir -p "$T/tw"
printf '%s' '{"crew@claude/a:docs/d.md": {"space": "sp-new", "team_miss": {"space": "sp-M", "drained": true}},
 "crew@claude/b:docs/d.md": {"space": "sp-new", "team_miss": {"space": "sp-M"}},
 "crew@claude/c:docs/d.md": {"space": "sp-c", "team_miss": {"space": "sp-other"}}}' > "$T/tw/sheep.json"
senv env MEMO_SHEEP_STATE="$T/tw" python3 -c 'import sys, json; from importlib.machinery import SourceFileLoader as L; m = L("m", sys.argv[1]).load_module(); m.team_miss_settle("sp-M"); d = json.load(open(sys.argv[2])); print(sorted(k[12] for k, v in d.items() if v.get("team_miss")))' "$B/keel" "$T/tw/sheep.json" > "$T/tw.out" 2>&1
check "$(cat "$T/tw.out")" "['c']" "a let-go page is settled on every pin that marked it, a twin's undrained mark too; another page's mark stays"

# The fix round's review, round 2: a talking thread whose newest words are the owner's holds a let-go; `line` owes the
# page a twin bound with no owner address set, as sheep deploys it; a stray entry of another shape is left, never dropped
cat > "$T/r1/fr2.py" <<'PY10'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
own, doc, ck = sys.argv[2], sys.argv[3], sys.argv[4]
class FakeMcp:
    def __init__(self, *a, **k): pass
m.Mcp = FakeMcp
m.drain_saves = lambda *a, **k: None
raw = {"comments": [{"id": "t1", "body": "Why B?", "anchor_id": "D1", "created_at": "2026-11-26T10:00:00Z", "author_email": own},
                    {"id": "r1", "parent_id": "t1", "body": "Because of the rollout.", "via": "claude",
                     "created_at": "2026-11-26T10:05:00Z", "author_email": own},
                    {"id": "r2", "parent_id": "t1", "body": "Yes, B, and drop the second page.",
                     "created_at": "2026-11-26T10:09:00Z", "author_email": own}]}
th = m.comment_threads(raw, team=True)
m.read_threads = lambda *a, **k: th
k = "crew@claude/tk:docs/d.md"
m.update_pin(k, lambda p: {"space": "sp-K", "url": "https://x/@o/sp-K", "checkout": ck})
try:
    m.team_let_go(k, "sp-K", m.Path(doc), m.pins()[k])
    held = False
except m.Stop as e:
    held = "the talk in t1" in str(e) and m.pins()[k].get("space") == "sp-K"
m.read_threads = lambda *a, **k: th[:1] and [dict(th[0], replies=th[0]["replies"][:1])]
print(held, m.team_let_go(k, "sp-K", m.Path(doc), m.pins()[k]).get("space"))
# a comment naming no address keeps the page, saying so, never read as a Saves failure (round 2 of the landing review)
kn = "crew@claude/tn:docs/d.md"
m.update_pin(kn, lambda p: {"space": "sp-N", "url": "https://x/@o/sp-N", "checkout": ck})
m.read_threads = lambda *a, **k: m.comment_threads({"comments": [{"id": "n1", "body": "B", "anchor_id": "D1",
                                                                  "created_at": "2026-11-26T10:00:00Z"}]}, team=True)
try:
    m.team_let_go(kn, "sp-N", m.Path(doc), m.pins()[kn])
    print("let go")
except m.Stop as e:
    print("naming no author" in str(e) and "did not read" not in str(e), m.pins()[kn].get("space"))
plan = m.line_plan(doc)
key = "%s@%s:%s" % (plan["repo"], plan["branch"], plan["rel"])
sha = m.git(plan["top"], "log", "-1", "--format=%H", "--", plan["rel"], "docs/d").stdout.strip()
m.update_pin(key, lambda p: {"space": "sp-T", "url": "https://x/@o/sp-T", "team": "t-crew", "team_space": "sp-old", "checkout": ck, "sha": "zz"})
m.owner_email = lambda: None
blk = {"publish": "pages", "team": "t-crew"}
alone = m.team_page_refused(plan, plan["top"], plan["text"], blk) or ""
m.update_pin("crew@claude/tw:docs/d.md", lambda p: {"space": "sp-T", "team": "t-crew", "team_space": "sp-T", "checkout": ck})
print("owner-email" in alone, m.team_page_refused(plan, plan["top"], plan["text"], blk))
m.update_pin("crew@claude/bad:docs/d.md", lambda p: {"team_strays": ["sp-x"], "checkout": ck})
m.team_gone = lambda *a, **k: None
print(m.team_strays_left("crew@claude/bad:docs/d.md", checkout=ck), m.pins()["crew@claude/bad:docs/d.md"].get("team_strays"))
PY10
check "$(senv env MEMO_SHEEP_STATE="$T/r1/st7" python3 "$T/r1/fr2.py" "$B/keel" "$OWNMAIL" "$CD" "$CK" 2>/dev/null)" "$(printf "True None\nTrue sp-N\nTrue None\n[] ['sp-x']")" "a talking thread whose newest words are the owner's holds a let-go until answered; a comment naming no address keeps the page; line owes a page a twin bound with no owner address; a stray of another shape is left"
# an adoption that carries the old pin's undrained miss of another page drains and lets it go before the deploy
git -C "$P/crew" checkout -q -b claude/rn claude/x
FR2="$T/fr-rn"; mkdir -p "$FR2"
senv env MEMO_SHEEP_STATE="$FR2" "$B/keel" sheep "$CD" > "$T/rn0.out" 2>&1
python3 -c 'import json, sys; f, ck = sys.argv[1], sys.argv[2]; d = json.load(open(f)); k = "crew@claude/rn:docs/d.md"; sp = d[k]["space"]; d[k].pop("team_space", None); d[k]["team_miss"] = {"space": "sp-M2", "url": "https://spacesheep.dev/@sam/sp-M2", "checkout": ck, "events_after": 0}; d["crew@claude/rz:docs/d.md"] = {"space": sp, "url": d[k]["url"], "team": "t-crew", "team_space": sp, "checkout": ck}; json.dump(d, open(f, "w"))' "$FR2/sheep.json" "$CK"
git -C "$P/crew" mv docs/d.md docs/e.md; git -C "$P/crew" commit -qm rename-carry
senv env MEMO_SHEEP_STATE="$FR2" "$B/keel" sheep "$P/crew/docs/e.md" > "$T/rn1.out" 2>&1; rc=$?
check "$rc $(grep -c '^sp-M2$' "$S/deleted" || true) $(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(len([k for k, v in d.items() if "sp-M2" in json.dumps([v.get("team_miss"), v.get("team_strays")])]), [k for k, v in d.items() if "sp-M2" in (v.get("let_go") or [])])' "$FR2/sheep.json")" "0 0 0 ['crew@claude/rn:docs/e.md']" "an adoption carrying an undrained miss of another page: drained and let go (never deleted) before the renamed doc deploys"
has "$T/rn1.out" "renamed from docs/d.md" "…on the rename road"
git -C "$P/crew" checkout -q claude/x

# The fix round's review, round 3: a guarded folder is fenced on the blob road too; a talk with no owner words holds no
# let-go; `sheep reply` answers a talk on the missed page; a pull that took a missed page's words lets it go itself
cat > "$T/r1/fr3.py" <<'PY11'
import sys
from importlib.machinery import SourceFileLoader as L
m = L("m", sys.argv[1]).load_module()
own, doc, ck = sys.argv[2], sys.argv[3], sys.argv[4]
plan = m.line_plan(doc)
top = m.Path(plan["top"])
print(m.page_team(top, "crew", "docs/archive/x.md"), (m.page_team(top, "crew", "docs/d.md") or {}).get("team"))
class FakeMcp:
    calls = []
    def __init__(self, *a, **k): pass
    def call(self, name, args):
        FakeMcp.calls.append((name, args.get("uuid")))
        return {"id": "r-new"}
m.Mcp = FakeMcp
m.drain_saves = lambda *a, **k: None
mem = "pat" + own[own.index("@"):]
raw = {"comments": [{"id": "c-m1", "body": "Why B?", "anchor_id": "D1", "created_at": "2026-11-26T10:00:00Z", "author_email": mem},
                    {"id": "r-s1", "parent_id": "c-m1", "body": "Because of the rollout.", "via": "claude",
                     "created_at": "2026-11-26T10:05:00Z", "author_email": own}]}
th = m.comment_threads(raw, team=True)
m.read_threads = lambda *a, **k: th
k = "crew@claude/tm:docs/d.md"
m.update_pin(k, lambda p: {"space": "sp-K", "url": "https://x/@o/sp-K", "checkout": ck, "talking": ["c-m1"], "sent": ["r-s1"]})
print(m.team_let_go(k, "sp-K", m.Path(doc), m.pins()[k]).get("space"))
key = "%s@%s:%s" % (plan["repo"], plan["branch"], plan["rel"])
m.update_pin(key, lambda p: {"space": "sp-own", "url": "https://x/@o/sp-own", "team": "t-crew", "team_space": "sp-own", "checkout": ck,
                             "team_miss": {"space": "sp-M4", "url": "https://x/@o/sp-M4", "checkout": ck}})
q = {"comments": [{"id": "c-q", "body": "What about the rollback?", "anchor_id": None, "created_at": "2026-11-26T10:00:00Z", "author_email": own}]}
m.sheep_comments = lambda mcp, k, space, **kw: q if space == "sp-M4" else {"comments": []}
m.reply_signature = lambda: ""
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    rc = m.sheep_reply(doc, "c-q", "It stays as it is.")
print(rc, [c for c in FakeMcp.calls if c[0] == "add_comment"])
PY11
check "$(senv env MEMO_SHEEP_STATE="$T/r1/st8" python3 "$T/r1/fr3.py" "$B/keel" "$OWNMAIL" "$CD" "$CK" 2>/dev/null)" "$(printf "None t-crew\nNone\n0 [('add_comment', 'sp-M4')]")" "a guarded folder fenced on the blob road; a talk with no owner words holds no let-go; sheep reply answers a talk on the missed page"
FR3="$T/fr-pull"; mkdir -p "$FR3"
fr3pin() { python3 -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1]))["crew@claude/x:docs/d.md"].get(sys.argv[2])))' "$FR3/sheep.json" "$1"; }
printf '\nA pull of its own.\n' >> "$CD"; git -C "$P/crew" commit -qam fr-pull
senv env MEMO_SHEEP_STATE="$FR3" "$B/keel" sheep "$CD" > "$T/fp0.out" 2>&1
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["crew@claude/x:docs/d.md"]["team_miss"] = {"space": "sp-M3", "url": "https://spacesheep.dev/@sam/sp-M3", "checkout": sys.argv[2], "events_after": 0}; json.dump(d, open(f, "w"))' "$FR3/sheep.json" "$CK"
cat > "$S/comments.json" <<'EOF12'
{"comments": [{"id": "c-l1", "parent_id": null, "body": "B", "anchor_id": "D2", "created_at": "NOWSTAMP", "via": null, "author_email": "OWNMAIL"}]}
EOF12
ownmail "$S/comments.json"
senv env MEMO_SHEEP_STATE="$FR3" "$B/keel" sheep pull "$CD" --write > "$T/fp1.out" 2>&1; rc=$?
git -C "$P/crew" commit -qam "take the missed page's word" 2>/dev/null
check "$rc $(grep -c '^sp-M3$' "$S/deleted" || true) $(fr3pin team_miss)" "0 0 null" "a pull that took a missed page's words lets it go itself, never deleting it"
has "$T/fp1.out" "let go, left up as it is" "…saying so"
senv env MEMO_SHEEP_STATE="$FR3" "$B/keel" sheep pull "$CD" > "$T/fp2.out" 2>&1
lacks "$T/fp2.out" "is read first" "…so the next pull reads the doc's own page"
rm -f "$S/comments.json"

echo "sheep-pages-carry S4: a Team page's links carry no path as a title, and GitHub's address only for the doc's own repo"
# a doc of the Team's scope linking a file of its own repo, one of another repo by path, and one of it by a relative path
CX="$T/carry"; mkdir -p "$CX/st"
LD="$P/crew/docs/links.md"
python3 - "$LD" "$P" <<'PYL'
import sys
dst, P = sys.argv[1:3]
open(dst, "w").write("""# Links for the crew

Context: [our plan](%s/crew/docs/d.md#L3), [their notes](%s/hush/docs/d.md) and [next door](../../hush/docs/d.md).

- **D1 — Ship it?** Body.
  A — now
  B — later
  ➤ Recommended: A
  ➤ Answer:

---

## Open feedback
""" % (P, P))
PYL
git -C "$P/crew" add docs/links.md; git -C "$P/crew" commit -qm links -- docs/links.md; git -C "$P/crew" push -q origin claude/x 2>/dev/null
printf 'ok\n' > "$S/mode"
senv env MEMO_SHEEP_STATE="$CX/st" "$B/keel" sheep "$LD" > "$CX/s1.out" 2>&1; rc=$?
check "$rc $(grep -c "title=\"$P/" "$S/page.html") $(grep -c 'href="https://github.com/owner/crew/blob/claude/x/docs/d.md#L3"' "$S/page.html")" \
  "0 0 1" "a Team doc with local links deploys: no link carries this host's path as its title, its own repo's file keeps its GitHub address"
lacks "$S/page.html" "github.com/owner/hush" "…another repo's file never as that repo's address, by path or relative"
has "$S/page.html" '<span class="path">their notes</span>' "…the other repo's link stays as its text"
cat > "$CX/s4.py" <<'PY'
import sys, importlib.util as u, importlib.machinery as mc
l = mc.SourceFileLoader("m", sys.argv[1]); m = u.module_from_spec(u.spec_from_loader("m", l)); l.exec_module(m)
doc, P, wt = sys.argv[2:5]
t = open(doc).read()
f = {"rel": "docs/links.md", "sha": "0" * 40, "branch": "claude/x", "read": "", "edit": "", "doc": doc}
was = dict(m.LINK_SURFACE)
a = m.render_form(t, doc, sheep=f)[0]
b = m.render_form(t, doc, sheep=dict(f, team="t-crew"))[0]
print("open", ('title="%s/hush' % P) in a, "github.com/owner/hush/" in a)
print("team", ('title="%s' % P) in b, "github.com/owner/crew/blob/" in b, "github.com/owner/hush" in b, m.LINK_SURFACE == was)
blob = dict(f, doc=None, team="t-crew")
c = m.render_form(t, "links.md", sheep=dict(blob, base_dir=P + "/crew/docs"))[0]
d = m.render_form(t, "links.md", sheep=blob)[0]
print("blob", "github.com/owner/crew/blob/" in c, ('title="%s' % P) in c, "github.com/owner/crew/blob/" in d)
m.LINK_SURFACE.update(base=wt + "/docs")
print("worktree", (m.team_href(P + "/crew/docs/d.md") or "None").startswith("https://github.com/owner/crew/"),
      m.team_href(P + "/hush/docs/d.md"))
# a checkout outside the projects root: a path in it through a missing `projects/` folder is its own repo's, yet
# local_href would find the other repo under the projects root
print("outside", m.team_href(wt + "/projects/hush/docs/d.md"))
m.LINK_SURFACE.update(base=None)
print("nobase", m.team_href(P + "/crew/docs/d.md"))
PY
git -C "$P/crew" worktree add -q -b claude/wt "$T/crew-wt" claude/x 2>/dev/null
check "$(senv python3 "$CX/s4.py" "$B/keel" "$LD" "$P" "$T/crew-wt" 2>&1)" \
  "open True True
team False True False True
blob True False False
worktree True None
outside None
nobase None" "an open render keeps each path as a title and every repo's address; a Team render drops the titles, keeps only its own repo's address and leaves the link surface as it found it; the blob road takes the checkout's folder (none known: text); a worktree's doc links its own repo by GitHub's address, and a checkout outside the projects root never another repo's"

echo "sheep-pages-carry S5: team_text, team_same and team_unwire, pure, called by no road yet"
# a fixture host path never on disk; the address stand-in quotes as local_href's urls() does
cat > "$CX/s5.py" <<'PY'
import sys, importlib.util as u, importlib.machinery as mc
from urllib.parse import quote
l = mc.SourceFileLoader("m", sys.argv[1]); m = u.module_from_spec(u.spec_from_loader("m", l)); l.exec_module(m)
H = "/zz-host/projects"
def own(p):
    path, _, frag = p.partition("#")
    return "https://github.com/owner/crew/blob/claude/x/%s%s" % (quote(path.split("/crew/", 1)[1], safe="/"), "#" + frag if frag else "") if "/crew/" in p else None
def where(p, refs=("claude/x", "main")):
    return ("owner/crew", p.split("/crew/", 1)[1], refs) if "/crew/" in p else None
raw = """# Links

Context: [our plan](H/crew/docs/d.md#L3) and [their notes](H/hush/docs/d.md).
Context: our plan and their notes.
- [D2 — the second choice](H/hush/n.md) explains it
[D3 — later](H/hush/n.md) is not decided here.
 [D3 — spaced](H/hush/n.md)
## [Open feedback](H/hush/f.md)
- <file://H/hush/D6-x.md>

- **D1 — Ship it?** Body.
  [A — now](H/hush/n.md) is the plan
  B — later
  <file://H/hush/C> — c
  ➤ Recommended: B
  ➤ Answer: per [our plan](H/crew/docs/d.md), see [ticket](https://x.example/1) and [docs](H/crew/docs/)

- **D2 — Where?** Body.
  A — here
  B — there
  ➤ Recommended: A
  ➤ Answer:
    A, see <file://H/crew/docs/d.md> and [r]
    [r]: H/hush/p.md
    Open [feedback](H/hush/n.md): later

- **D3 — Why?** Body.
  A — this
  B — that
  ➤ Recommended: A
  ➤ Answer: [B](H/hush/why.md), see [s]
  [s]: H/hush/p.md

---

## Open feedback
""".replace("H/", H + "/")
def shape(t):
    _, items, fb = m.parse(t)
    return [(i["id"], i["options"]) for i in items], fb, len(t.split("\n"))
forms = [("bare", "[a](H/p.md)"), ("angle", "[a](<H/p q.md>)"), ("titled", '[a](H/p.md "t")'), ("single", "[a](H/p.md 't')"),
         ("paren", "[a](H/p.md (t))"), ("escaped", '[a](H/p.md "a \\" b")'), ("file", "[a](file://H/p.md)"), ("upper", "[a](FILE://H/p.md)"),
         ("computer", "[a](computer://H/p.md)"), ("empty", "[](H/p.md)"), ("bracket", "[a \\] b](H/p.md)"), ("linkimg", "[![i](https://x/i.svg)](H/p.md)"),
         ("auto", "<file://H/p.md>"), ("refdef", "[r]: H/p.md"), ("quoted", "> [r]: H/p.md"), ("listed", "- [r]: H/p.md"),
         ("tail", "[r]: H/p.md see [x](H/q.md)"), ("crlf", "[r]: H/p.md\r"),
         ("image", "![a](H/p.png)"), ("code", "`[a](H/p.md)`"), ("fence", "```\n[a](H/p.md)\n```")]
print("forms", " ".join("%s:%s" % (n, H in m.team_text("x\n" + f.replace("H/", H + "/") + "\ny", lambda p: None)) for n, f in forms))
for name, href in (("text", lambda p: None), ("github", own)):
    shown = m.team_text(raw, href)
    note = lambda q: [{"text": "n", "quote": q, "at": 2}]
    page = {"items": m.answers_of(shown)[0], "comments": note(shown.split("\n")[2]), "feedback": ""}
    opened = {"items": m.answers_of(raw)[0], "comments": note(raw.split("\n")[2]), "feedback": ""}
    back = m.team_unwire(page, raw, where)
    print(name, H in shown, shape(shown) == shape(raw), back == opened, page != opened)
(box, box2), (r1, r2) = ([m.answers_of(t)[0][k] for k in ("D1", "D2")] for t in (m.team_text(raw, own), raw)); G = "https://github.com/"
edits = [("https", box.replace("x.example/1", "x.example/2")), ("word", box.replace("per", "as per")),
         ("bad", box.replace("docs/d.md", "docs/bad.md")), ("folder", box.replace("docs/d.md", "docs")),
         ("otherdir", box.replace("docs/d.md", "other/d.md")), ("prefix", box.replace("x/docs/d.md", "x/archive/docs/d.md")),
         ("offgh", box.replace(G + "owner/crew/blob/claude/x/docs/d.md", "https://x.example/d.md")),
         ("repo", box.replace("owner/crew", "else/where")), ("reflow", box.replace(", see", "\nsee")),
         ("unlink", box.replace("[our plan](%sowner/crew/blob/claude/x/docs/d.md)" % G, "our plan"))]
print("edits", " ".join("%s:%s" % (n, m.team_same(r1, b, where)) for n, b in edits), "indent:%s" % m.team_same(r2, box2.replace("\n[r]:", "\n  [r]:"), where), "lead:%s" % m.team_same(r2, "   " + box2, where))
old = "# O\n\n- **D1 — Go?** Body.\n  A — yes\n  B — no\n  ➤ Answer: per [x](%s/hush/d.md), see x\n" % H
touch = lambda t, k, v: m.team_unwire({"items": {k: v}}, t, where)["items"][k] == m.answers_of(t)[0][k]
print("touch", touch(old, "D1", "per [x],\nsee  x"), touch(raw, "D2", "\n".join("  " + x for x in box2.split("\n"))), touch(old, "D1", "per [x], see y"))
one = lambda p: where(p, ())
print("same", m.team_same(r1, box.replace("/claude/x/", "/main/"), where), m.team_same(r1, box, None),
      m.team_same(r1, box, one), m.team_same(r1, box.replace("/claude/x/", "/main/"), one),
      m.team_same(r1, box.replace("owner/crew", "else/where"), lambda p: (None,) + where(p)[1:] if where(p) else None))
lines = raw.split("\n")
pq = m.team_text(lines[2], lambda p: None)
cs = [{"quote": lines[3], "at": 3}, {"quote": lines[3]}, {"quote": pq, "at": 2}, {"quote": 5, "at": 2}, {"quote": lines[2]}, {"quote": pq}]
got = m.team_unwire({"comments": cs}, raw, where)["comments"]
print("notes", [c["quote"] == (lines[k] if k is not None else 5) for c, k in zip(got, (3, 3, 2, None, 2, 2))], cs[2]["quote"] == pq)
# a real twin: line 2 as the page shows it, a line of its own; its note by `at` stays, line 2's comes back, one with no `at` stays
tw = lines[:4] + [pq] + lines[4:]
got = m.team_unwire({"comments": [{"quote": pq, "at": 4}, {"quote": pq, "at": 2}, {"quote": pq}]}, "\n".join(tw), where)["comments"]
print("twin", [c["quote"] == tw[k] for c, k in zip(got, (4, 2, 4))])
# an answer begun on its marker's line with a fence: no fence opens in the doc, so the page's strip comes back (both shapes)
for rec in ("", "  ➤ Recommended: A\n"):
    fd = ("# F\n\n- **D1 — Go?** Body.\n  A — yes\n  B — no\n%s  ➤ Answer: ```see [x](H/hush/p.md) and\n    [y](H/hush/q.md)\n    done\n"
          % rec).replace("H/", H + "/")
    print("fence", m.team_unwire({"items": m.answers_of(m.team_text(fd, lambda p: None))[0]}, fd, where)["items"] == m.answers_of(fd)[0])
print("refspace", repr(m.team_text("[r]: <%s/crew/My Docs/x.md>" % H, lambda p: None)))
# an old answer's code span over two lines: the page paired it per line, so its link left; it comes back, a word changed stays
sp = "# S\n\n- **D1 — Go?** Body.\n  A — yes\n  ➤ Answer: `x` and `y\n  [a](%s/hush/p.md) z`\n" % H
sh = m.answers_of(m.team_text(sp, lambda p: None))[0]
print("span", sh != m.answers_of(sp)[0], touch(sp, "D1", sh["D1"]), touch(sp, "D1", sh["D1"].replace("z", "w")))
# per kind: the page's boxes hold no host path, and each comes back untouched: an item-line answer under a title with one
# backtick or a marker, a D10 span over a line's edge with a live link between, an own repo's angled path with two spaces
D = "# K\n\n- **D1 — %s\n  A — yes\n%s"
rt = lambda d, h: m.team_unwire({"items": m.answers_of(m.team_text(d, h))[0]}, d, where)["items"] == m.answers_of(d)[0]
for d, h in ((D % ("the ` key** ➤ Answer: see [x](H/hush/d.md) and `y`", ""), None), (D % ("the ➤ Answer: box?** ➤ Answer: per [x](H/hush/d.md)", ""), None),
             (D % ("Go?** Body.", "  ➤ Recommended: A\n  ➤ Answer:\n  use `a\n  b` then [x](H/hush/p.md) and `c\n  d`\n"), None),
             (D % ("Go?** Body.", "  ➤ Answer: per [x](<H/crew/My  Docs/d.md>)\n"), own)):
    d = d.replace("H/", H + "/")
    print("kind", H in str(m.answers_of(m.team_text(d, h or (lambda p: None)))[0]), rt(d, h or (lambda p: None)))
PY
check "$(senv python3 "$CX/s5.py" "$B/keel" 2>&1)" \
  "forms bare:False angle:False titled:False single:False paren:False escaped:False file:False upper:False computer:False empty:False bracket:False linkimg:False auto:False refdef:False quoted:False listed:False tail:False crlf:False image:True code:True fence:True
text False True True True
github False True True True
edits https:False word:False bad:False folder:False otherdir:False prefix:False offgh:False repo:False reflow:False unlink:False indent:False lead:False
touch True True False
same True False False True True
notes [True, True, True, True, True, True] True
twin [True, True, True]
fence True
fence True
refspace '[r]: x.md'
span True True False
kind False True
kind False True
kind False True
kind False True" "team_text takes every local link target out of the text but an image's, a code span's and a fenced line's, and keeps the doc's items, options, feedback marker and line count with a link or an autolink leading a list line, a paragraph, a heading, an option or an answer, after a no-break space or before a keyword; team_unwire of a Save the Team page sent equals the open page's Save (a copy), an autolink and a reference definition in a box among them, by text or by GitHub address on the branch or main; a whitespace touch same_answer reads as none is none; a retarget (another file, a folder, a same-named file elsewhere, a deeper path, another repo, off GitHub), an unlink, an https target, a word or an indent changed, a reflowed D10 answer stay edits; a slashed branch counts only where the refs are known, another repo's same file only where no owner is (R15's residual); a note keeps its own line, a plain twin keeps its note, a quote not a string is left alone; an answer whose marker line opens with a fence comes back; an angled reference definition keeps a spaced path whole; an old answer whose code span runs over two lines comes back, as do an item-line answer under a title holding a backtick or a marker, a D10 answer whose spans cross a line's edge around a live link (stripped) and an own repo's path with two spaces"

echo "sheep-pages-carry S6: the seam — a Team page's Saves come back in the doc's form, on every road that reads them"
# a doc linking its own repo's file and another repo's; the page's Saves are built from team_text as S7's page will send
# them (the own link as its GitHub address, the other as its text), carrying the mark S7 renders beside `sha`
L6="$P/crew/docs/seam.md"; ST6="$CX/st6"; mkdir -p "$ST6"
cat > "$CX/s6doc.py" <<'PY'
import sys
open(sys.argv[1], "w").write("""# Seam

Context: [our plan](P/crew/docs/d.md#L3) and [their notes](P/hush/docs/d.md).

- **D1 — Ship it?** Body.
  A — now
  B — later
  ➤ Recommended: A
  ➤ Answer: A, per [our plan](P/crew/docs/d.md) and [their notes](P/hush/docs/d.md)

- **D2 — Which way?** Two ways.
  A — one
  B — two
  ➤ Recommended: B
  ➤ Answer:

---

## Open feedback
""".replace("P/", sys.argv[2] + "/").replace("Answer:\n\n---", ("Answer: " + sys.argv[3]).rstrip() + "\n\n---"))
PY
python3 "$CX/s6doc.py" "$L6" "$P" ""
git -C "$P/crew" add docs/seam.md; git -C "$P/crew" commit -qm seam -- docs/seam.md; git -C "$P/crew" push -q origin claude/x 2>/dev/null
cat > "$CX/s6mk.py" <<'PY'
import json, sys, importlib.util as u, importlib.machinery as mc
l = mc.SourceFileLoader("m", sys.argv[1]); m = u.module_from_spec(u.spec_from_loader("m", l)); l.exec_module(m)
doc, sha, out = sys.argv[2:5]
G = "https://github.com/owner/crew/blob/claude/x/"
shown = m.team_text(open(doc).read(), lambda p: G + p.split("/crew/", 1)[1] if "/crew/" in p else None)
evs = []
for spec in sys.argv[5:]:   # seq:D2's answer:mark[:0, no note]
    seq, d2, mark, *note = spec.split(":")
    data = {"items": {"D1": m.answers_of(shown)[0]["D1"], "D2": d2}, "feedback": "", "sha": sha,
            "comments": [{"text": "a note on the context", "quote": shown.split("\n")[2], "at": 2}][:1 if note != ["0"] else 0]}
    data.update({"team_text": True} if mark == "1" else {})
    evs.append({"seq": int(seq), "at": "2026-12-06T10:0%s:00Z" % seq, "name": "memo-save", "from": {"name": "Sam"}, "data": data})
json.dump(evs, open(out, "w"))
PY
mk6() { senv python3 "$CX/s6mk.py" "$B/keel" "$L6" "$(git -C "$P/crew" rev-parse HEAD)" "$S/events.json" "$@"; }
answer() { grep -A7 "$1" "$L6" | grep -A1 '➤ Answer:' | tail -1; }   # answer <item head>: its answer's last line
s6() { senv env MEMO_SHEEP_STATE="$ST6" "$B/keel" "$@"; }
s6 sheep "$L6" > "$CX/s6a.out" 2>&1
mk6 "1:A — one:1"
s6 sheep pull "$L6" --write > "$CX/s6p.out" 2>&1; rc=$?
check "$rc|$(grep -A6 'D1 — Ship' "$L6" | grep '➤ Answer:')|$(answer 'D2 — Which')|$(sed -n 4,7p "$L6" | grep -c 'a note on the context')" \
  "0|  ➤ Answer: A, per [our plan]($P/crew/docs/d.md) and [their notes]($P/hush/docs/d.md)|  A — one|1" \
  "sheep pull --write takes a Team page's Save in the doc's form: the box the owner left keeps its local links, the other answer lands, a note on a linked line lands under it"
mk6 "1:A — one:1" "2:B — two:1"
s6 sheep pull "crew@claude/x:docs/seam.md" --write --plumb > "$CX/s6q.out" 2>&1; rc=$?
git -C "$P/crew" show refs/remotes/origin/claude/x:docs/seam.md > "$CX/s6q.md"
check "$rc|$(grep -c "per \[our plan\]($P/crew/docs/d.md)" "$CX/s6q.md")|$(grep -A7 'D2 — Which' "$CX/s6q.md" | grep -A1 '➤ Answer:' | tail -1)" \
  "0|1|  B — two" "sheep pull --write --plumb commits a later Save of the page in the doc's form: the left box keeps its links"
git -C "$P/crew" merge -q --ff-only origin/claude/x 2>/dev/null || git -C "$P/crew" reset -q --hard origin/claude/x
# the rest in one process, on the stand-in room: a pin holding the page alone (a Routed: page another host made), a
# team_miss page, `keel held`'s fold of handed Saves, routed_check, settle, a commit not here, an open page's Save
# the doc as the page showed it, whatever the pulls above wrote (each road below stands alone)
python3 "$CX/s6doc.py" "$L6" "$P" "B — two"; git -C "$P/crew" commit -qam "seam, as shown"
mk6 "3:B — two:1:0"
cat > "$CX/s6.py" <<'PY'
import collections, json, sys, importlib.util as u, importlib.machinery as mc
l = mc.SourceFileLoader("m", sys.argv[1]); m = u.module_from_spec(u.spec_from_loader("m", l)); l.exec_module(m)
doc, ev, P = sys.argv[2:5]
K, top, text, mcp = "crew@claude/x:docs/seam.md", m.Path(P) / "crew", open(doc).read(), m.Mcp(m.sheep_key())
raw = json.load(open(ev))[0]
a1 = lambda sv: sv["data"]["items"]["D1"] == m.answers_of(text)[0]["D1"]
setpin = lambda v: m.update_pin(K, lambda old: v)
setpin({"space": "sp-R", "deployed": m.dt.datetime.now(m.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
m.sheep_drain()
sv = m.pins()[K]["saves"][0]
print("drain", a1(sv), sv.get("unwired"), sv.get("room_data") == raw["data"],
      m.save_event_id("sp-R", sv) == m.save_event_id("sp-R", {"seq": raw["seq"], "at": raw["at"], "from": "Sam", "data": raw["data"], "space": "sp-R"}))
two = dict(sv, data=dict(sv["data"], items=dict(sv["data"]["items"], D2="A — one")))   # a later answer the doc lacks
print("held", m.fold_page_saves(top, "docs/seam.md", text, [two])[1].get("changed"))
setpin({"space": "sp-R"}); m.drain_saves(mcp, K, "sp-R", path=doc)   # sheep pull's drain of a page-only pin
print("pull", a1(m.pins()[K]["saves"][0]))
setpin({"space": "sp-N", "team_miss": {"space": "sp-M"}})
m.drain_saves(mcp, K, "sp-M", path=doc, miss=True)
print("miss", a1(m.pins()[K]["saves"][0]))
print("gate", m.routed_check(K, text, "sp-R", {"space": "sp-R"}, top=top, log=False)[0])
setpin({"space": "sp-R", "url": "https://x.example/sp-R", "repo_path": str(top), "team": "t-crew"})
try:
    m.settle_save(doc, "3", "why"); print("settle wrote")
except m.Stop as e:
    print("settle", str(e).split(" — ")[0])
far = m.Path(P).parent / "s6-far"   # a commit this checkout has not fetched yet
m.git(top, "clone", "-q", str(top), str(far)); m.git(far, "commit", "-q", "--allow-empty", "-m", "far")
lost = json.loads(json.dumps(raw).replace(raw["data"]["sha"], m.git(far, "rev-parse", "HEAD").stdout.strip()))
json.dump([lost], open(ev, "w"))
ks = (K, "crew@claude/z:docs/seam.md")   # the branch out here, then one that is not: no working text of its own
for k in ks:
    m.update_pin(k, lambda old: {"space": "sp-R", "repo_path": str(top), "team": "t-crew"})
    m.drain_saves(mcp, k, "sp-R", path=doc if k == K else None)
was = [m.pins()[k]["saves"][0] for k in ks]
m.git(top, "fetch", "-q", str(far), "HEAD")   # brings the commit and moves no ref
for k in ks:
    m.drain_saves(mcp, k, "sp-R", path=doc if k == K else None)
print("lost", a1(was[0]), [w.get("unwired") for w in was], [m.pins()[k]["saves"][0].get("unwired") for k in ks],
      m.save_event_id("sp-R", was[1]) == m.save_event_id("sp-R", {"seq": lost["seq"], "at": lost["at"], "from": "Sam", "data": lost["data"], "space": "sp-R"}),
      a1(m.pins()[ks[1]]["saves"][0]))
plain = dict(raw, data={k: v for k, v in raw["data"].items() if k != "team_text"})
setpin({"space": "sp-R", "repo_path": str(top), "team": "t-crew"})
json.dump([plain], open(ev, "w")); m.drain_saves(mcp, K, "sp-R", path=doc)
print("plain", "room_data" in m.pins()[K]["saves"][0], m.pins()[K]["saves"][0]["data"] == plain["data"])
far = json.loads(json.dumps(raw).replace("owner/crew", "else/where"))   # retargeted to another repo's same-named file
print("retarget", m.team_seam(K, {"repo_path": str(top)}, top)(far)["data"]["items"]["D1"] == far["data"]["items"]["D1"])
held = json.loads(json.dumps(raw)); held["data"]["sha"] = "0" * 40; held["data"]["items"]["D2"] = "A — one"   # held raw
ky = "crew@claude/y:docs/seam.md"; m.git(top, "branch", "claude/y"); json.dump([held], open(ev, "w"))   # no checkout on it
pin = {ky: {"space": "sp-R", "repo_path": str(top), "team": "t-crew"}}; m.update_pin(ky, lambda old: pin[ky])
evs = m.lookout_events({ky: ["D2"]}, collections.defaultdict(dict, pending=[]), pin, {}, [mcp, 0], True, [], only={ky})[0]
print("lookout", "room_data" in m.pins()[ky]["saves"][0], [e["items"] for e in evs if e["kind"] == "save"])
# a link into a worktree gone, its branch deleted everywhere too, then one there again on another branch
w9 = "%s/crew/.claude/worktrees/w9" % P; box = "A, per [w](%s/docs/d.md)" % w9
seam = m.team_seam(K, {"repo_path": str(top)}, top, text=text.replace(m.answers_of(text)[0]["D1"], box))
back = lambda to: seam({"data": {"items": {"D1": "A, per [w](https://github.com/owner/crew/blob/%s)" % to}, "team_text": True}})["data"]["items"]["D1"] == box
print("gone", *map(back, ("feat/w9-gone/docs/d.md", "main/docs/d.md", "feat/w9-gone/docs/x.md", "main/old/docs/d.md")))
m.git(top, "worktree", "add", "-q", "-b", "claude/w9-new", w9); print("moved", *map(back, ("claude/w9-old/docs/d.md", "main/old/docs/d.md")))
PY
check "$(senv env MEMO_SHEEP_STATE="$CX/st7" python3 "$CX/s6.py" "$B/keel" "$L6" "$S/events.json" "$P" 2>"$CX/s6.err" | grep -v "^keel sheep drain:")" \
  "drain True commit True True
held ['D2']
pull True
miss True
gate None
settle Save 3 owes docs/seam.md nothing
lost True ['working', 'unreadable'] ['commit', 'commit'] True True
plain False True
retarget True
lookout True [['D2']]
gone True True False False
moved True False" "sheep drain puts a page-only pin's Save back from the registry's clone, kept as the room sent it under the same event id; keel held's fold of a handed Save changes only the answer the owner gave; a team_miss drain, the gate and settle read the doc's form; a commit not here puts it back from the branch's working text, or holds it raw, marked unreadable, on a branch not out here under the same event id, and again from the commit once a fetch brings it; a Save with no mark (an older tab's) is left as it came (a control: main passes it); a box retargeted to another repo's file of the same name stays the owner's edit (R15); the lookout's event names only the answer the owner gave on a Save held raw, its put-back kept in the pin; a link into a gone worktree whose branch is gone too, or into one on another branch now, comes back, another file or a deeper path on a known ref an edit"
rm -f "$S/events.json"

# issue [seam-rework-cost]: a Save whose commit is not here is seamed once a text, the commit asked for by one cat-file a
# folder; team_unwire's parses are shared in team_seam's seen; adopt_page skips the seam on its deploy-hook deadline
cat > "$CX/s6_cost.py" <<'PY'
import collections, json, sys, time, importlib.util as u, importlib.machinery as mc
l = mc.SourceFileLoader("m", sys.argv[1]); m = u.module_from_spec(u.spec_from_loader("m", l)); l.exec_module(m)
doc, P = sys.argv[2:4]
K, KZ, top = "crew@claude/x:docs/seam.md", "crew@claude/z:docs/seam.md", m.Path(P) / "crew"
text = open(doc).read()
head = m.git(top, "rev-parse", "HEAD").stdout.strip()
root = m.git(top, "rev-list", "--max-parents=0", "HEAD").stdout.strip()
G = "https://github.com/owner/crew/blob/claude/x/"
shown = m.team_text(text, lambda p: G + p.split("/crew/", 1)[1] if "/crew/" in p else None)
a1 = lambda sv: sv["data"]["items"]["D1"] == m.answers_of(text)[0]["D1"]

def mk_ev(seq, sha, d2="B — two"):
    return {"seq": seq, "at": "2026-12-06T11:%02d:00Z" % seq, "name": m.SAVE_EVENT, "from": {"name": "Sam"},
            "data": {"items": {"D1": m.answers_of(shown)[0]["D1"], "D2": d2}, "feedback": "", "sha": sha, "team_text": True}}

class Room:
    def __init__(self, evs): self.evs = evs
    def call(self, name, args):
        if name != "live_events": return {}
        after = args.get("after", 0)
        out = [e for e in self.evs if e["seq"] > after]
        return {"events": out, "next_after": max([after] + [e["seq"] for e in out])}

orig_git, orig_seam, orig_seamed = m.git, m.team_seam, m.team_seamed
orig_bytes = m.git_bytes_text   # the lookout's own read of the doc (keel-approve-split S5)
orig_parse, orig_td, orig_odd, orig_ov = m.parse, m._team_doc, m._team_odd, m.origin_view
counts = {"batch": 0, "show": 0, "seam": 0, "seamed": 0, "parse": 0, "td": 0, "odd": 0, "ov": 0}
def reset():
    for k in counts: counts[k] = 0
def saw_show(args):
    counts["show"] += len(args) > 1 and args[0] == "show" and args[1].endswith(":docs/seam.md")
def w_bytes(cwd, *args): saw_show(args); return orig_bytes(cwd, *args)
def w_git(cwd, *args, **kw):
    saw_show(args)
    counts["batch"] += args[:2] == ("cat-file", "--batch-check")
    return orig_git(cwd, *args, **kw)
def w_seam(*a, **kw): counts["seam"] += 1; return orig_seam(*a, **kw)
def w_seamed(*a, **kw): counts["seamed"] += 1; return orig_seamed(*a, **kw)
def w_parse(*a, **kw): counts["parse"] += 1; return orig_parse(*a, **kw)
def w_td(*a, **kw): counts["td"] += 1; return orig_td(*a, **kw)
def w_odd(*a, **kw): counts["odd"] += 1; return orig_odd(*a, **kw)
def w_ov(*a, **kw): counts["ov"] += 1; return orig_ov(*a, **kw)
m.git, m.team_seam, m.team_seamed, m.git_bytes_text = w_git, w_seam, w_seamed, w_bytes
m.parse, m._team_doc, m._team_odd, m.origin_view = w_parse, w_td, w_odd, w_ov

# 1. Rewritten-away hex sha, renamed doc (root commit lacking docs/seam.md), and non-hex sha are each seamed on the
#    first drain: no seam and no git show on later drains, pulls or lookout reads with the same text.
for label, sha, want_show in (("rewritten", "a" * 40, 0), ("renamed", root, 0), ("nonhex", "not-a-sha", 0)):
    ev = mk_ev(1, sha)
    # Checked-out branch (path=doc): unwired from working text once, then not due again with the same text
    m.update_pin(K, lambda old: {"space": "sp-C", "repo_path": str(top), "team": "t-crew"})
    reset(); m.drain_saves(Room([ev]), K, "sp-C", path=doc)
    c1 = (counts["seam"], counts["show"])
    sv1 = m.pins()[K]["saves"][0]
    reset(); m.drain_saves(Room([]), K, "sp-C", path=doc)
    m.team_seamed(m.pins()[K]["saves"], K, m.pins()[K], top, path=doc, text=text)
    c2 = (counts["seam"], counts["show"])
    # Unchecked-out branch (path=None): marked unreadable once, skipped on repeat drain, no git show when text arrives
    m.update_pin(KZ, lambda old: {"space": "sp-C", "repo_path": str(top), "team": "t-crew"})
    reset(); m.drain_saves(Room([ev]), KZ, "sp-C")
    z1 = (counts["seam"], counts["show"])
    zv1 = m.pins()[KZ]["saves"][0]
    reset(); m.drain_saves(Room([]), KZ, "sp-C")
    z2 = (counts["seam"], counts["show"])
    reset(); z_mem = m.team_seamed(m.pins()[KZ]["saves"], KZ, m.pins()[KZ], top, text=text)[0]
    z3 = (counts["show"], a1(z_mem))
    reset(); m.drain_saves(Room([]), KZ, "sp-C", path=doc)   # later pull with path upgrades without git show
    z4 = (counts["show"], m.pins()[KZ]["saves"][0].get("unwired"), a1(m.pins()[KZ]["saves"][0]))
    reset(); m.drain_saves(Room([]), KZ, "sp-C", path=doc)   # not due again with the same text
    z5 = (counts["seam"], counts["show"])
    raw_sv = {"seq": ev["seq"], "at": ev["at"], "from": "Sam", "data": ev["data"], "space": "sp-C"}
    print(label, c1 == (1, want_show), sv1.get("unwired"), a1(sv1), c2 == (0, 0),
          z1 == (1, want_show), zv1.get("unwired"), "room_data" not in zv1,
          m.save_event_id("sp-C", zv1) == m.save_event_id("sp-C", raw_sv),
          z2 == (0, 0), z3 == (0, True), z4 == (0, "working", True), z5 == (0, 0))

# 2. Parse cache in team_seam's seen: 6 Saves across one commit sha (3) + two unreadable shas + one non-hex sha
#    sharing a second text parse only twice total (once per distinct text); routed_check over 5 Saves parses once.
alt = text + "\nExtra context line.\n"
batch = [
    {"seq": 1, "at": "2026-12-06T12:01:00Z", "data": mk_ev(1, head, "A — one")["data"]},
    {"seq": 2, "at": "2026-12-06T12:02:00Z", "data": mk_ev(2, head, "B — two")["data"]},
    {"seq": 3, "at": "2026-12-06T12:03:00Z", "data": mk_ev(3, head, "A — one")["data"]},
    {"seq": 4, "at": "2026-12-06T12:04:00Z", "data": mk_ev(4, "b" * 40, "B — two")["data"]},
    {"seq": 5, "at": "2026-12-06T12:05:00Z", "data": mk_ev(5, "c" * 40, "B — two")["data"]},
    {"seq": 6, "at": "2026-12-06T12:06:00Z", "data": mk_ev(6, "bad", "B — two")["data"]},
]
reset()
out = m.team_seamed(batch, K, {"repo_path": str(top), "team": "t-crew"}, top, text=alt)
print("cache", counts["parse"], counts["td"], counts["odd"], counts["show"], counts["ov"],
      all(a1(s) for s in out), [s.get("unwired") for s in out])
# Through routed_check (5 room_saves sharing head): _team_doc runs once; parse inside team_seam runs once
five = [mk_ev(i, head, "B — two") for i in range(1, 6)]
orig_mcp, orig_comments, orig_key = m.Mcp, m.sheep_comments, m.sheep_key
m.Mcp = lambda *a, **kw: Room(five)
m.sheep_comments = lambda *a, **kw: {"comments": []}
m.sheep_key = lambda: "k-stub"
reset()
gate_why = m.routed_check(K, text, "sp-C", {"space": "sp-C", "repo_path": str(top), "team": "t-crew"}, top=top, log=False)[0]
print("gate_cache", gate_why, counts["td"], counts["odd"], counts["show"])

# 3. adopt_page skips drain_saves' seam on the time-boxed deploy-hook road (deadline set), keeps the raw Save
#    so main's page stays and a later drain seams it; with deadline=None it seams inline as before.
mk = "crew@main:docs/seam.md"
kb = "crew@claude/landed:docs/seam.md"
ck = m.team_checkout(top)
orig_lazy, orig_rt = m.LazyMcp, m.read_threads
ev_main = mk_ev(1, head, "B — two")
m.LazyMcp = lambda *a, **kw: type("L", (), {"m": Room([ev_main]), "call": lambda self, n, arg: self.m.call(n, arg)})()
m.read_threads = lambda *a, **kw: []
m.update_pin(kb, lambda old: {"space": "sp-B", "sha": head, "fork": root, "repo_path": str(top), "team": "t-crew", "checkout": ck})
m.update_pin(mk, lambda old: {"space": "sp-M", "repo_path": str(top), "team": "t-crew", "checkout": ck})
reset()
ad1 = m.adopt_page(top, "main", "docs/seam.md", mk, "crew", ref=head, deadline=time.time() + 30)
pin1 = m.pins()[mk]
sv_raw = pin1["saves"][0]
ad1_out = (ad1 is None, kb in (pin1.get("kept_over") or []), counts["seamed"], "room_data" not in sv_raw, "unwired" not in sv_raw)
reset()
m.drain_saves(Room([]), mk, "sp-M", path=doc)
sv_after = m.pins()[mk]["saves"][0]
ad1_later = (counts["seamed"], sv_after.get("unwired"), a1(sv_after))
m.update_pin(mk, lambda old: {"space": "sp-M", "repo_path": str(top), "team": "t-crew", "checkout": ck})
reset()
ad2 = m.adopt_page(top, "main", "docs/seam.md", mk, "crew", ref=head, deadline=None)
sv_inline = m.pins()[mk]["saves"][0]
ad2_out = (ad2 is None, counts["seamed"], sv_inline.get("unwired"), a1(sv_inline))
print("deadline", ad1_out, ad1_later, ad2_out)
# 4. The gate takes the pin's own verdict on a room Save, so a second run seams nothing; the lookout's put-back is kept.
gone = mk_ev(1, "a" * 40)
m.Mcp = lambda *a, **kw: Room([gone])
m.update_pin(K, lambda old: {"space": "sp-G", "repo_path": str(top), "team": "t-crew"})
m.drain_saves(Room([gone]), K, "sp-G", path=doc)
reset(); g = [m.routed_check(K, text, "sp-G", m.pins()[K], top=top, log=False)[0] for _ in range(2)]
print("gate_twice", g, counts["seam"], counts["show"])
wt = top.with_name("crew-wt"); m.git(top, "worktree", "add", "-q", "--detach", str(wt))
m.update_pin(K, lambda old: {"space": "sp-G", "repo_path": str(top), "team": "t-crew"})
reset(); m.routed_check(K, text, "sp-G", m.pins()[K], top=wt, log=False)   # five taken in, so not in the pin
m.Mcp = lambda *a, **kw: Room([mk_ev(i, "%040x" % i) for i in range(1, 6)])
reset(); m.routed_check(K, text, "sp-G", m.pins()[K], top=wt, log=False); taken = counts["show"], counts["batch"]
m.Mcp = lambda *a, **kw: Room([gone]); m.drain_saves(Room([gone]), K, "sp-G", path=doc)
reset(); m.routed_check(K, text, "sp-G", m.pins()[K], top=wt, log=False)
print("gate_worktree", taken, counts["seam"], counts["show"])
m.git(top, "worktree", "remove", "--force", str(wt))
KY = "crew@claude/y:docs/seam.md"   # a branch not out here: its drain has no text, the lookout's read has
#    (one `show` a pass is the lookout's own read of the doc)
m.update_pin(KY, lambda old: {"space": "sp-L", "repo_path": str(top), "team": "t-crew"})
n = []
for _ in range(3):
    reset()
    m.lookout_events({KY: ["D2"]}, collections.defaultdict(dict, pending=[]), m.pins(), {}, [Room([gone]), 0], True, [], only={KY})
    n.append((counts["seam"], counts["show"]))
print("lookout_kept", n, m.pins()[KY]["saves"][0]["unwired"])

# 5. A commit not fetched yet is no verdict: once a fetch brings it, the Save is put back from it, so an answer the owner
#    left alone keeps its links. A folder away for one drain, and a drain running beside this one, change nothing for good.
far = m.Path(P).parent / "cost-far"
m.git(top, "clone", "-q", "-b", "claude/x", str(top), str(far))
old, new = m.answers_of(text)[0]["D1"], "B, after [our plan](%s/docs/d.md) and [their notes](%s/docs/e.md)" % (top, top)
text2 = text.replace(old, new); (far / "docs/seam.md").write_text(text2)
m.git(far, "commit", "-qam", "a new answer"); X = m.git(far, "rev-parse", "HEAD").stdout.strip()
shown2 = m.team_text(text2, lambda p: G + p.split("/crew/", 1)[1] if "/crew/" in p else None)
late = mk_ev(1, X, "A — one"); late["data"]["items"]["D1"] = m.answers_of(shown2)[0]["D1"]
def pin_new(k=K, **kw): m.update_pin(k, lambda o: dict({"space": "sp-F", "repo_path": str(top), "team": "t-crew"}, **kw))
state = lambda k=K: m.pins()[k]["saves"][0].get("unwired")
pin_new(); m.drain_saves(Room([late]), K, "sp-F", path=doc); before = state()
beside = m.pins()[K]["saves"]   # what a drain that ran before the fetch stores
m.git(top, "fetch", "-q", str(far), "HEAD")
m.drain_saves(Room([]), K, "sp-F", path=doc); sv = m.pins()[K]["saves"][0]
print("unfetched", before, sv.get("unwired"), sv["data"]["items"]["D1"] == new, "unwired_from" not in sv,
      m.fold_page_saves(top, "docs/seam.md", text2, [sv])[1].get("changed"))
# …nor does a rebase fetched here since: the page's commit stands in helm's poll mirror alone, and is found there
(far / "docs/seam.md").write_text(text2 + "\nmore\n"); m.git(far, "commit", "-qam", "polled")
XM = m.git(far, "rev-parse", "HEAD").stdout.strip(); br, mir = "claude/x", m.ask_mirror(top)
m.subprocess.run(["git", "init", "-q", "--bare", str(mir)], check=True); m.git(mir, "fetch", "-q", str(far), "+HEAD:refs/heads/" + br)
(mir / "regatta-origin-read").write_text("1\n")
moved = m.git(top, "commit-tree", head + "^{tree}", "-m", "rebased").stdout.strip()
m.git(top, "update-ref", "--create-reflog", "refs/remotes/origin/" + br, moved)
pin_new(); m.drain_saves(Room([dict(late, data=dict(late["data"], sha=XM))]), K, "sp-F", path=doc)
print("mirror_only", m.origin_view(top, br, fetch_first=False)[0] == top, state())
m.git(top, "update-ref", "-d", "refs/remotes/origin/" + br); __import__("shutil").rmtree(mir)
def racing(*a, **kw):   # the other drain writes between this one's seam and its write
    out = orig_seamed(*a, **kw); m.update_pin(K, lambda o: dict(o, saves=beside)); return out
pin_new(saves=beside); m.team_seamed = racing
m.drain_saves(Room([]), K, "sp-F", path=doc); m.team_seamed = w_seamed
print("beside", state())
away = top.with_name("crew-away")
pin_new(KZ, checkout=str(away)); top.rename(away.with_name("crew-gone")); m.drain_saves(Room([mk_ev(1, head)]), KZ, "sp-F")
one = state(KZ); away.with_name("crew-gone").rename(top); m.drain_saves(Room([]), KZ, "sp-F")
print("away", one, state(KZ))

# 6. Its commit never comes (rebased away), and the branch's doc here was older than the page at the first read: each later
#    reader puts the Save back from its own text, so the gate owes nothing, and the pull and lookout see D2 alone.
never = json.loads(json.dumps(late)); never["data"]["sha"] = "d" * 40
fold = lambda saves: m.fold_page_saves(top, "docs/seam.md", text2, saves)[1].get("changed")
pin_new(); m.drain_saves(Room([never]), K, "sp-F", path=doc); first = fold(m.pins()[K]["saves"])
done = text2.replace(m.answers_of(text2)[0]["D2"], "A — one"); m.Mcp = lambda *a, **kw: Room([never])
print("newer_text", first, fold(m.team_seamed(m.pins()[K]["saves"], K, m.pins()[K], top, text=text2)),
      m.routed_check(K, done, "sp-F", m.pins()[K], top=top, log=False)[0])
pin_new(KY, space="sp-Y"); m.drain_saves(Room([never]), KY, "sp-Y")
told = []
look = lambda: m.lookout_events({KY: ["D2"]}, collections.defaultdict(dict, pending=[]), m.pins(), {}, [Room([]), 0], True, told, only={KY})
look(); kept = state(KY); m.git(top, "branch", "-f", "claude/y", X); evs = look()[0]
print("newer_tip", kept, [e["items"] for e in evs if e["kind"] == "save"], fold(m.pins()[KY]["saves"]))
pin_new(KY, space="sp-Y", saves=[dict(m.pins()[KY]["saves"][0], unwired_from="old")]); full, m.team_keep = m.team_keep, None
def m_full(*a): raise OSError(28, "No space left on device")
m.team_keep = m_full; out = look(); m.team_keep = full
print("disk_full", [e["items"] for e in out[0] if e["kind"] == "save"], any("not kept" in str(x) for x in told))
m.Mcp, m.sheep_comments, m.sheep_key, m.LazyMcp, m.read_threads = orig_mcp, orig_comments, orig_key, orig_lazy, orig_rt
m.git, m.team_seam, m.team_seamed, m.git_bytes_text = orig_git, orig_seam, orig_seamed, orig_bytes
m.parse, m._team_doc, m._team_odd, m.origin_view = orig_parse, orig_td, orig_odd, orig_ov
PY
check "$(senv env MEMO_SHEEP_STATE="$CX/st8" python3 "$CX/s6_cost.py" "$B/keel" "$L6" "$P" 2>"$CX/s6_cost.err")" \
  "rewritten True working True True True unreadable True True True True True True
renamed True working True True True unreadable True True True True True True
nonhex True working True True True unreadable True True True True True True
cache 2 2 2 1 0 True ['commit', 'commit', 'commit', 'working', 'working', 'working']
gate_cache None 1 1 1
deadline (True, True, 0, True, True) (1, 'commit', True) (True, 1, 'commit', True)
gate_twice [None, None] 0 0
gate_worktree (0, 2) 0 0
lookout_kept [(2, 1), (0, 1), (0, 1)] working
unfetched working commit True True ['D2']
mirror_only True commit
beside commit
away unreadable commit
newer_text ['D1', 'D2'] ['D2'] None
newer_tip working [['D2']] ['D2']
disk_full [['D2']] True" \
  "issue [seam-rework-cost]: rewritten-away, renamed-doc and non-hex shas are seamed once a text by the drain, the gate (from a linked worktree too) and the lookout, one cat-file a folder asking for their commits; a commit a later fetch brings, one helm's mirror alone holds after a rebase, a folder away for one drain and a drain running beside this one still end on the commit, an answer left alone untouched; one whose commit never comes is put back again from a newer text; a full disk ends no lookout pass; team_seam caches parsed docs in seen across Saves and routed_check; adopt_page skips drain_saves' seam on its deploy-hook deadline and leaves the raw Save for the next drain"

echo "sheep-pages-carry S1: the audit's judge, by the lib alone (no CLI, no keel)"
mkdir -p "$T/au"
cat > "$T/au/judge.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import scope_publish as sp
asked = []
def block_of(top, repo, rel):
    asked.append(top)
    return None if top == "/nowhere/gone" else {"publish": "pages", "team": "t-crew"}
def team(i, n): return ("ok", {"space": {"id": "x", "team": {"id": i, "name": n}}})   # get_space's schema: id, name
PAGES = {"sp-1": team("a81e-team", "t-crew"), "sp-R": team("a81e-team", "t-crew"), "sp-W": team("b92f-other", "t-other"), "sp-U": ("unread", "the CLI did not answer")}
mine = lambda t: "a81e-team" if t == "t-crew" else None
def pin(space, **kw):
    p = dict({"space": space, "url": "https://spacesheep.dev/@sam/" + space, "team": "t-crew", "team_space": space,
              "team_id": "a81e-team", "repo_path": "/nowhere/crew"}, **kw)
    return {k: v for k, v in p.items() if v is not None}
def run(name, pins, ids=mine):
    lines, rc = sp.audit_lines(sp.audit_pages(pins, lambda r: r != "open", block_of, lambda s: PAGES.get(s, ("gone", None)), ids))
    print(name, rc, " | ".join(ln.replace("https://spacesheep.dev/@sam/", "") if ln[0] in "PUg" else ln.split(" — ")[0] for ln in lines))
run("ok", {"crew@claude/x:docs/d.md": pin("sp-1", let_go=["sp-L"]), "open@claude/x:docs/d.md": {"space": "sp-o", "url": "u"}})
del asked[:]
run("routed", {"crew@claude/r:docs/d.md": {"space": "sp-R"}})
print("asked", asked)
run("no-team-id", {"crew@claude/x:docs/d.md": pin("sp-1", team_id=None)})
run("no-team-id-unresolved", {"crew@claude/x:docs/d.md": pin("sp-1", team_id=None)}, lambda t: None)
run("other-team", {"crew@claude/x:docs/d.md": pin("sp-W")})
run("unread", {"crew@claude/x:docs/d.md": pin("sp-U")})
run("gone", {"crew@claude/x:docs/d.md": pin("sp-G")})
run("gone-off-key", {"crew@claude/x:docs/%s.md" % n: pin("sp-G" + n) for n in "abc"}, lambda t: None)
run("gone-other-id", {"crew@claude/x:docs/d.md": pin("sp-G")}, lambda t: "c03a-team")
run("no-team-id-other", {"crew@claude/x:docs/d.md": pin("sp-W", team_id=None)})
run("pin-id-only", {"crew@claude/x:docs/d.md": pin("sp-1")}, lambda t: None)
run("routed-gone", {"crew@claude/r:docs/d.md": {"space": "sp-RG"}})
run("routed-no-scope", {"crew@claude/r:docs/d.md": {"space": "sp-R", "repo_path": "/nowhere/gone"}})
run("open-no-scope", {"crew@claude/x:docs/d.md": {"space": "sp-O", "url": "u", "repo_path": "/nowhere/gone"}})
PAGES["sp-N"] = ("ok", {"space": {"id": "x", "team": {"name": "t-crew"}}})
run("team-no-id", {"crew@claude/x:docs/d.md": pin("sp-N")})
PAGES["sp-P"] = ("ok", {"space": {"id": "x", "team": None}})   # a personal page: get_space reads it in no Team
run("twin", {"crew@claude/a:docs/d.md": pin("sp-1"), "crew@claude/b:docs/d.md": pin("sp-1", url=None, team_space="sp-0", gave_up_space="sp-G9")})
run("gave-up", {"crew@claude/r:docs/d.md": {"space": "sp-R", "gave_up_space": "sp-P"}})
run("gave-up-in-team", {"crew@claude/r:docs/d.md": {"space": "sp-R", "gave_up_space": "sp-1"}})
run("gave-up-told", {"crew@claude/r:docs/a.md": {"gave_up_space": "sp-U", "let_go": ["sp-X"]}, "crew@claude/r:docs/b.md": {"space": "sp-R", "gave_up_space": "sp-W", "let_go": ["sp-W"]}})
run("gave-up-no-scope", {"crew@claude/x:docs/d.md": pin("sp-1", gave_up_space="sp-P", repo_path="/nowhere/gone")})
PY
AJ=$(python3 "$T/au/judge.py" "$B/../lib" 2>&1)
aj() { printf '%s\n' "$AJ" | grep "^$1 " | head -1; }
check "$(aj ok)" "ok 0 left: crew@claude/x:docs/d.md | pages: 1 private repo pin(s) read, 0 out of place, 0 gone, 0 unread" \
  "a pinned page get_space reads in its Team passes; a let-go page is named, not counted; an open repo's pin is not judged"
check "$(aj routed) $(aj asked)" "routed 0 routed: crew@claude/r:docs/d.md | pages: 1 private repo pin(s) read, 0 out of place, 0 gone, 0 unread asked [None]" \
  "a Routed: page whose pin holds the page alone passes, its scope asked with no checkout (claim 1)"
check "$(aj no-team-id)" "no-team-id 0 pages: 1 private repo pin(s) read, 0 out of place, 0 gone, 0 unread" \
  "a pin with no team_id is held to the id list_teams gives its Team (claim 3)"
check "$(aj no-team-id-unresolved)" "no-team-id-unresolved 1 UNREAD: crew@claude/x:docs/d.md — get_space reads page sp-1 in team a81e-team, and team t-crew's id did not read (no team_id on the pin, none from list_teams) | pages: 1 private repo pin(s) read, 0 out of place, 0 gone, 1 unread" \
  "…and where that id does not resolve, the page is unread, never out of its Team"
check "$(aj other-team)" "other-team 1 PAGE out of its Team: crew@claude/x:docs/d.md — get_space reads page sp-W in team b92f-other, not t-crew | pages: 1 private repo pin(s) read, 1 out of place, 0 gone, 0 unread" \
  "a page get_space reads in another Team is out of place"
check "$(aj unread)" "unread 1 UNREAD: crew@claude/x:docs/d.md — get_space sp-U: the CLI did not answer | pages: 1 private repo pin(s) read, 0 out of place, 0 gone, 1 unread" \
  "a get_space that does not answer is unread"
check "$(aj gone)" "gone 0 gone: crew@claude/x:docs/d.md (sp-G) — get_space finds no such page; keel's next deploy makes a new one | pages: 1 private repo pin(s) read, 0 out of place, 1 gone, 0 unread" \
  "a page get_space finds gone, under a key on its Team, is named, not counted"
check "$(aj gone-off-key | cut -d' ' -f2) $(aj gone-off-key | grep -o "a key off the Team reads every page so" | wc -l | tr -d ' ') $(aj gone-off-key | sed 's/.*| //')" "1 3 pages: 3 private repo pin(s) read, 0 out of place, 0 gone, 3 unread" \
  "three gone pages, their pins carrying team_id, under a key off the Team are unread, exit 1, never gone (claim 5)"
check "$(aj gone-other-id | cut -d' ' -f1-3)" "gone-other-id 1 UNREAD:" "…and so is a gone page where list_teams gives its Team another id than the pin's"
check "$(aj no-team-id-other | cut -d' ' -f1-7)" "no-team-id-other 1 PAGE out of its Team:" "a pin with no team_id, its page in another Team than list_teams' id: out of place"
check "$(aj pin-id-only | cut -d' ' -f1-2)" "pin-id-only 0" "the pin's team_id suffices for a page get_space reads in its Team, list_teams unread"
check "$(aj routed-gone | sed 's/ | .*//')" "routed-gone 0 gone: crew@claude/r:docs/d.md (sp-RG) — get_space finds no such page; the host that made it deploys a new one, this host none" \
  "a Routed: page get_space finds gone is named, not counted, and never promised to this host's next deploy"
check "$(aj routed-no-scope | cut -d' ' -f1-3)" "routed-no-scope 1 UNREAD:" "a Routed: pin whose scope or checkout does not read here is unread, never a page with no Team"
check "$(aj open-no-scope | cut -d' ' -f1-7)" "open-no-scope 1 PAGE out of its Team:" "…but a page this host deployed itself, its scope granting no Team, is out of place"
check "$(aj team-no-id | cut -d' ' -f1-3)" "team-no-id 1 UNREAD:" "a get_space team named with no id is unread, never out of place"
check "$(aj twin)" "twin 0 pages: 2 private repo pin(s) read, 0 out of place, 0 gone, 0 unread" \
  "a pin line_first moved onto a page another pin checked into the Team is judged by that pin's binding (team_twin)"
check "$(aj gave-up | cut -d' ' -f1-16)" "gave-up 1 routed: crew@claude/r:docs/d.md | PAGE out of its Team: crew@claude/r:docs/d.md — page sp-P, given up" \
  "the page line_first gave up and left is read back: a personal page there is out of place"
check "$(aj gave-up-in-team)" "gave-up-in-team 0 routed: crew@claude/r:docs/d.md | pages: 1 private repo pin(s) read, 0 out of place, 0 gone, 0 unread" \
  "…a given-up page get_space reads in the scope's Team passes"
check "$(aj gave-up-told | sed 's/.*| pages/pages/')" "pages: 1 private repo pin(s) read, 0 out of place, 0 gone, 1 unread" "…read with no page pinned, and never twice: a let-go page is named only"
check "$(aj gave-up-no-scope | grep -c 'page sp-P, given up for a Routed: page, is not judged')" "1" \
  "…and where the scope does not read here, the given-up page is unread"

echo "sheep-pages-carry S2: sheep audit --pages reads each pin back through the CLI's call door"
AU="$T/au2"; mkdir -p "$AU"
printf '\nAudited.\n' >> "$CD"; git -C "$P/crew" commit -qam audited
senv env MEMO_SHEEP_STATE="$AU" "$B/keel" sheep "$CD" > "$AU/s.out" 2>&1
APIN=$(python3 -c 'import json, sys; print([k for k in json.load(open(sys.argv[1])) if k.startswith("crew@") and k.endswith(":docs/d.md")][0])' "$AU/sheep.json")
ASP=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]]["space"])' "$AU/sheep.json" "$APIN")
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["open@claude/x:docs/d.md"] = {"space": "sp-o", "url": "u"}; json.dump(d, open(f, "w"))' "$AU/sheep.json"
cp "$AU/sheep.json" "$AU/keep.json"
aud() { senv env MEMO_SHEEP_STATE="${2:-$AU}" "$B/sheep" audit --pages > "$AU/$1.out" 2>&1; echo $?; }
gets() { grep -c '^call get_space' "$S/cli.log"; }
cdel() { grep -c -E '^(delete|call delete_space)' "$S/cli.log"; }
d0=$(deletes); c0=$(cdel); m0=$(gets)
check "$(aud a1)" "0" "audit --pages passes a page get_space reads in its Team"
has "$AU/a1.out" "pages: 1 private repo pin(s) read, 0 out of place, 0 gone, 0 unread" "…judging the private repo's pin alone"
check "$(( $(gets) - m0 )) $(grep '^call get_space' "$S/cli.log" | tail -1)" "1 call get_space uuid=$ASP key=ss_test" "…read back once through the CLI's call door, under the environment's key"
touch "$S/call-down"; check "$(aud a2)" "1" "a get_space the CLI cannot answer fails it"; rm -f "$S/call-down"
has "$AU/a2.out" "UNREAD: $APIN — get_space $ASP: spacesheep: fetch failed (ECONNREFUSED)" "…as unread, naming why"
printf 't-other\n' > "$S/team-$ASP"; check "$(aud a3)" "1" "a page get_space reads in another Team fails it"; printf 't-crew\n' > "$S/team-$ASP"
has "$AU/a3.out" "in team b92f-other, not t-crew" "…naming the other Team by id"
mv "$S/team-$ASP" "$S/team-keep"; check "$(aud a4)" "1" "a get_space answer with no team field fails it"; mv "$S/team-keep" "$S/team-$ASP"
has "$AU/a4.out" "get_space $ASP answered with no team field" "…as unread"
echo "$ASP" >> "$S/deleted"
check "$(aud a5) $(( $(deletes) - d0 )) $(( $(cdel) - c0 ))" "0 0 0" "a page get_space finds gone (its not_found code) is named, not counted, and nothing is deleted, by MCP or the CLI"
has "$AU/a5.out" "gone: $APIN ($ASP)" "…by its pin"
touch "$S/call-error"; check "$(aud a6)" "0" "…an error field equal to not_found reads gone too"; rm -f "$S/call-error"
sed -i.bak "/^$ASP\$/d" "$S/deleted" && rm -f "$S/deleted.bak"
touch "$S/call-forbidden"; check "$(aud a7)" "1" "a forbidden whose message quotes not_found fails it, never read as gone (probe 3)"; rm -f "$S/call-forbidden"
has "$AU/a7.out" "0 gone, 1 unread" "…unread"
touch "$S/call-other"; check "$(aud a8)" "1" "another account's key (every page not_found, no Team listed) fails it (probe 5)"; rm -f "$S/call-other"
has "$AU/a8.out" "a key off the Team reads every page so" "…unread, never gone"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d[sys.argv[2]].pop("team_id"); json.dump(d, open(f, "w"))' "$AU/sheep.json" "$APIN"
check "$(aud a9)" "0" "a pin with no team_id passes where list_teams names the Team by its handle"
l0=$(grep -c '^call list_teams' "$S/cli.log")
touch "$S/call-title"; check "$(aud a10)" "1" "…and where list_teams' name is the display name, its id does not resolve"; rm -f "$S/call-title"
has "$AU/a10.out" "team t-crew's id did not read" "…unread, never out of place, and never matched by its title"
check "$(( $(grep -c '^call list_teams' "$S/cli.log") - l0 ))" "1" "…list_teams read once a run"
cp "$AU/keep.json" "$AU/sheep.json"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); p = d[sys.argv[2]]; p["team_strays"] = [{"space": "sp-X"}]; json.dump(d, open(f, "w"))' "$AU/sheep.json" "$APIN"
check "$(aud a11)" "1" "a stray whose delete has not finished fails it"; has "$AU/a11.out" "page sp-X was put outside team t-crew" "…naming it"
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); p = d[sys.argv[2]]; p.pop("team_strays"); p["team_miss"] = {"space": p["space"]}; json.dump(d, open(f, "w"))' "$AU/sheep.json" "$APIN"
check "$(aud a12)" "1" "an undrained update miss fails it"; has "$AU/a12.out" "1 out of place" "…counted once"
cp "$AU/keep.json" "$AU/sheep.json"
cp "$REG" "$AU/reg.keep"; python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["scopes"]["sec"].pop("sheep"); json.dump(d, open(f, "w"))' "$REG"
check "$(aud a13)" "1" "a Team page whose scope names no Team now fails it"; cp "$AU/reg.keep" "$REG"
has "$AU/a13.out" "its scope names no Team now" "…saying so"
cp "$AU/keep.json" "$AU/sheep.json"
# a Routed: page another host checked into the Team, its pin as keel's own roads leave it: the page alone
RD="$P/crew/docs/r.md"; RS="$AU/routed"; mkdir -p "$RS"
python3 -c 'import sys; t = open(sys.argv[1]).read().split("\n"); t.insert(1, "\nRouted: 2026-12-04T10:00:00Z · page sp-R · claude/x"); open(sys.argv[2], "w").write("\n".join(t))' "$CD" "$RD"
git -C "$P/crew" add docs/r.md; git -C "$P/crew" commit -qm routed; printf 't-crew\n' > "$S/team-sp-R"
senv env MEMO_SHEEP_STATE="$RS" "$B/keel" sheep "$RD" > "$RS/s.out" 2>&1
# a control: main leaves the pin so too (probe 1); the two after it need this step
check "$(python3 -c 'import json, sys; print([sorted(v) for v in json.load(open(sys.argv[1])).values()])' "$RS/sheep.json")" "[['space']]" "keel sheep leaves a Routed: page's pin with the page alone"
check "$(aud r1 "$RS")" "0" "audit --pages passes that page, its checkout the registry's clone (claim 1)"
has "$AU/r1.out" "routed: crew@claude/x:docs/r.md — page sp-R" "…named as another host's Team page"
touch "$S/call-title"; check "$(aud r2 "$RS")" "1" "…and unread where its Team's id does not resolve"; rm -f "$S/call-title"
cp "$REG" "$T/reg.now"; printf '{"repos": ' > "$REG"
check "$(aud t1) $(grep -c '^pages:' "$AU/t1.out")" "1 0" "a registry that does not read refuses the audit, judging no pin"
cp "$T/reg.now" "$REG"

# two pins, the registry torn by the first page's read: both are judged on the one read made at the start
python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["crew@claude/zz:docs/d.md"] = d[sys.argv[2]]; json.dump(d, open(f, "w"))' "$AU/sheep.json" "$APIN"
printf '%s\n' "$REG" > "$S/call-tear"; check "$(aud t2)" "0" "a registry torn while the pages are read changes no verdict"
rm -f "$S/call-tear"; cp "$T/reg.now" "$REG"
has "$AU/t2.out" "pages: 2 private repo pin(s) read, 0 out of place, 0 gone, 0 unread" "…both pins judged on the read made at the start"
# a page pinned before its folder's scope entry: a glob's and a literal's, neither a key of `repos`
python3 -c 'import json, sys
f, r, P = sys.argv[1:]
d = json.load(open(r)); d["scopes"]["sec"]["repos"] = list(d["scopes"]["sec"]["repos"]) + ["zed-*", "solo", "*ink"]; json.dump(d, open(r, "w"))
json.dump({"zed-a@claude/x:docs/d.md": {"space": "sp-z", "url": "uz"}, "solo@claude/x:docs/d.md": {"space": "sp-s", "url": "us", "repo_path": P + "/solo"},
           "blink@claude/x:docs/d.md": {"space": "sp-b", "url": "ub", "repo_path": P + "/films/blink"}}, open(f, "w"))' "$AU/sheep.json" "$REG" "$P"
check "$(aud e1)" "1" "a page of a repo that only a confidential scope's entry names fails it"; cp "$T/reg.now" "$REG"; cp "$AU/keep.json" "$AU/sheep.json"
has "$AU/e1.out" "zed-a@claude/x:docs/d.md — a private repo's page with no Team (uz)" "…a glob's"
has "$AU/e1.out" "solo@claude/x:docs/d.md — a private repo's page with no Team (us)" "…a literal's"
has "$AU/e1.out" "pages: 2 private repo pin(s) read" "…and never an open folder a glob would take across a slash, as the deploy judges it"

echo "sheep-pages-carry S2's landing review: the reads' edges, by the lib alone"
mkdir -p "$T/au3/clone/crew/.git" "$T/au3/path" "$T/au3/hm/.local/bin" "$T/au3/pruned" "$T/au3/guarded/.git" "$T/au3/wt" "$T/au3/gone-wt"
printf 'gitdir: %s\n' "$T/au3/clone/crew/.git" > "$T/au3/wt/.git"; printf 'gitdir: %s\n' "$T/au3/nowhere/.git/worktrees/x" > "$T/au3/gone-wt/.git"
for c in "$T/au3/path/spacesheep" "$T/au3/hm/.local/bin/spacesheep"; do printf '#!/bin/sh\nexit 0\n' > "$c"; chmod +x "$c"; done
printf '#!/bin/sh\nprintf "\\377\\376 not text\\n"\n' > "$T/au3/bad"; chmod +x "$T/au3/bad"
cat > "$T/au3/deep" <<'PY'
#!/usr/bin/env python3
print("[" * 100000)
PY
cat > "$T/au3/deepno" <<'PY'
#!/usr/bin/env python3
import sys
sys.stderr.write("  \u2717 " + '{"a":' * 100000)
sys.exit(1)
PY
chmod +x "$T/au3/deep" "$T/au3/deepno"
cat > "$T/au3/edges.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import scope_publish as sp
T = sys.argv[2]
print("nested", sp.refusal_of("  \u2717 { code: 'forbidden', message: 'upstream: {\"code\":\"not_found\"}' }\n"))
print("prose", sp.refusal_of("\n  \u2717 forbidden: upstream said {\"code\":\"not_found\"}\n"))
print("plain", sp.refusal_of("  \u2191 spacesheep 9.9.9 is available\n\n  \u2717 {\"code\": \"not_found\"}\n"))
class Common:
    def cloned_repos(self): return [T + "/clone/crew"]
sp.scope_publish = lambda common, gate, top, repo, rel, layer: None if str(top).endswith(("/pruned", "/guarded")) else str(top)
b = sp.block_reader(Common(), None, {"crew@claude/x:docs/d.md": {"space": "s", "repo_path": "/nowhere/crew"}}, "")
print("moved", b("/nowhere/crew", "crew", "docs/d.md") == T + "/clone/crew", b(["x"], "crew", "docs/d.md") == T + "/clone/crew",
      b(None, "other", "docs/d.md"), b(T + "/pruned", "crew", "docs/d.md") == T + "/clone/crew")
print("fenced", b(T + "/guarded", "crew", "docs/d.md"), b(T + "/wt", "crew", "docs/d.md") == T + "/wt",
      b(T + "/gone-wt", "crew", "docs/d.md") == T + "/clone/crew")
env = {"PATH": T + "/path"}
print("cli", sp.pages_cli(env, T + "/hm") == T + "/path/spacesheep", sp.pages_cli({"PATH": ""}, T + "/hm") == T + "/hm/.local/bin/spacesheep",
      sp.pages_cli({"MEMO_SHEEP_BIN": ""}, T + "/hm"))
print("bare", sp.team_id_reader(lambda tool, args: ("ok", [{"id": "a81e-team", "name": "t-crew"}]))("t-crew"))
down = sp.team_id_reader(lambda tool, args: ("unread", "unavailable: 503"))
print("busy", sp._read_back("s", "u", "t-crew", "a81e-team", False, lambda s: ("gone", None), down))
print("bytes", sp.cli_call(T + "/bad", {"PATH": __import__("os").environ["PATH"]}, "get_space", [])[0])
print("deep", sp.cli_call(T + "/deep", {"PATH": __import__("os").environ["PATH"]}, "get_space", [])[0], sp.cli_call(T + "/deepno", {"PATH": __import__("os").environ["PATH"]}, "get_space", [])[0])
PY
AE=$(python3 "$T/au3/edges.py" "$B/../lib" "$T/au3" 2>&1)
ae() { printf '%s\n' "$AE" | grep "^$1 " | head -1; }
check "$(ae nested)" "nested None" "a refusal whose first object does not decode is no refusal, never a JSON fragment quoted inside it"
check "$(ae prose)" "prose None" "a refusal in prose that quotes a JSON fragment is no refusal, so never gone"
check "$(ae plain)" "plain {'code': 'not_found'}" "…while the CLI's own refusal after an update notice still reads"
check "$(ae moved)" "moved True True None True" "a pin whose checkout moved or was pruned (or whose repo_path is no path) is asked on the registry's clone; no folder at all is fenced"
check "$(ae fenced)" "fenced None True True" "a checkout that reads and is fenced is the verdict, never passed past to the clone; a worktree reads, a pruned one falls back"
check "$(ae cli)" "cli True True None" "the audit finds the CLI in keel's order: PATH, then the home folder's .local/bin; an empty MEMO_SHEEP_BIN is none"
check "$(ae bare)" "bare a81e-team" "a list_teams answer that is a bare list resolves its Team"
check "$(ae busy)" "busy ('unread', ('get_space finds no page u, and list_teams did not read (unavailable: 503): whether this key is on team t-crew is not known',))" \
  "a gone page under a list_teams that failed is unread, naming that failure, never the key"
check "$(ae bytes)" "bytes unread" "an answer that is not text reads unread, never stopping the audit"
check "$(ae deep)" "deep unread unread" "an answer or a refusal nested past the interpreter's limit reads unread, never stopping the audit"

echo "sheep-pages-carry S3: a Team deploy no retry fixes is recorded per Team; a page that is gone still makes a new one"
RS="$T/rs"; TEAMNO='deploy refused — not_found: no team named t-crew on this account'
s3() { senv env MEMO_SHEEP_STATE="$RS" "$B/keel" sheep "$@" > "$T/s3.out" 2>&1; }
edit3() { printf '\n%s.\n' "$1" >> "$CD"; git -C "$P/crew" commit -qam "s3 $1"; }
rec3() { python3 -c 'import json, os, sys; f = sys.argv[1] + "/team-refusals.json"; print(sorted(k for k, v in json.load(open(f)).items() if "why" in v) if os.path.exists(f) else [])' "$RS"; }
pin3() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1] + "/sheep.json")); print(*[(v.get("space"), v.get("old_space")) for k, v in d.items() if k.endswith(":docs/d.md")])' "$RS"; }
fresh3() { rm -rf "$RS" "$S/refuse" "$S/refuse-gone" "$S/get-refuse"; mkdir -p "$RS"; }
printf 'ok\n' > "$S/mode"; fresh3; edit3 first
printf '%s\n' "$TEAMNO" > "$S/refuse"; s3 "$CD"; rc=$?
check "$rc $(rec3)" "1 ['t-crew']" "a new page the server refuses for the Team fails and is recorded, per Team"
n0=$(deploys); s3 --hook "$CD"
check "$(( $(deploys) - n0 ))" "0" "the hook deploys nothing while the record stands"
has "$T/s3.out" "d.md: team t-crew refused, retry by hand only (0 min ago): not_found: no team" "…its row saying why"
check "$(senv env MEMO_SHEEP_STATE="$RS" python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; import importlib.util as u; l = L("m", sys.argv[1]); m = u.module_from_spec(u.spec_from_loader("m", l)); l.exec_module(m); p = m.line_plan(sys.argv[2]); print("retry by hand only" in str(p["owed"]["space"]), m.team_page_refused(dict(p, attached=False), p["top"], open(sys.argv[2]).read(), {"team": "t-crew"}), "another host" in m.team_page_refused(p, p["top"], "Routed: 2026-11-24T10:00:00Z · page sp-far · claude/x", {"team": "t-crew"}), setattr(m, "pins", lambda: {"%s@%s:%s" % (p["repo"], p["branch"], p["rel"]): {"moved_to": "k"}}) or m.team_page_refused(p, p["top"], "", {"team": "t-crew"}))' "$B/keel" "$CD" 2>&1)" "True None True None" "keel line owes no page meanwhile, but for a detached copy or a moved page, which hands one over undeployed; a reason no run by hand mends is told first"
stood=$(rec3); rm -f "$S/refuse"; s3 "$CD"; rc=$?
check "$stood $rc $(rec3)" "['t-crew'] 0 []" "keel sheep by hand tries again, and a deploy checked into the Team clears the record"
# the same refusal of a pinned page get_space still finds is the Team's; one get_space does not answer for is nobody's
edit3 pinned; printf '%s\n' "$TEAMNO" > "$S/refuse"; was=$(pin3)
echo no-session > "$S/get-refuse"; n0=$(deploys); s3 "$CD"
check "$(rec3) $(( $(deploys) - n0 )) $([ "$(pin3)" = "$was" ] && echo kept)" "[] 1 kept" "a pinned page get_space does not answer for (Session not found): kept, nothing recorded"
echo forbidden > "$S/get-refuse"; s3 "$CD"
check "$(rec3) $([ "$(pin3)" = "$was" ] && echo kept)" "['t-crew'] kept" "a pinned page get_space answers for (forbidden): kept, the Team's refusal recorded"
rm -f "$S/get-refuse" "$RS/team-refusals.json"; s3 --hook "$CD"
check "$(rec3) $([ "$(pin3)" = "$was" ] && echo kept)" "['t-crew'] kept" "…and one it finds, from the hook"
# the update refused by another code, the page not found: a key off the Team reads every page so, one on it a page that is gone
printf 'deploy refused — forbidden: you are not a member of that team\n' > "$S/refuse"; rm -f "$RS/team-refusals.json"; echo not_found > "$S/get-refuse"; s3 --hook "$CD"
check "$(rec3) $([ "$(pin3)" = "$was" ] && echo kept)" "['t-crew'] kept" "a page a key off the Team does not find, from the hook: kept, the Team's refusal recorded"
echo '{"teams": [{"id": "made-again", "name": "t-crew"}]}' > "$S/teams.json"; rm -f "$RS/team-refusals.json"; s3 "$CD"
check "$(rec3) $([ "$(pin3)" = "$was" ] && echo kept)" "[] kept" "…one the Team, listed under another id, does not have: kept, nothing recorded"
echo '{"teams": [{"id": "a81e-team", "name": "t-crew"}]}' > "$S/teams.json"; cp "$RS/sheep.json" "$T/s3.pins"; s3 "$CD"
check "$(rec3) $([ "$(pin3)" = "$was" ] || echo let go)" "['t-crew'] let go" "…one a key on the Team does not find: gone, and the new page's refusal recorded"
cp "$T/s3.pins" "$RS/sheep.json"; rm -f "$S/teams.json" "$S/get-refuse" "$RS/team-refusals.json"
printf 'deploy refused — forbidden: this page is in team t-other, and only its members can change it\n' > "$S/refuse"; s3 "$CD"
check "$(rec3) $([ "$(pin3)" = "$was" ] && echo kept)" "[] kept" "a refusal of the page that speaks of another team holds no Team"
printf 'not signed in — run spacesheep login\n' > "$S/refuse"; s3 "$CD"
check "$(rec3)" "['t-crew']" "a CLI not signed in (exit 3) is recorded"
rm -f "$RS/team-refusals.json"; printf 'deploy refused — rate_limited: too many deploys for team t-crew (retry in 30s)\n' > "$S/refuse"; s3 "$CD"
check "$(rec3)" "[]" "a refusal that names a retry is not (passes without S3 too, by design)"
# probe 2: a deleted pinned page under a key still on its Team, confirmed before M19 replacement
for w in "Space not found." "no space here in team t-crew" "Nothing by that name or id here: no such space, version, file, comment, post, list, team or member."; do
  fresh3; s3 "$CD"; rm -f "$RS/team-refusals.json"; sp=$(pin3 | sed "s/^('\([^']*\)'.*/\1/"); echo "$sp" >> "$S/deleted"; edit3 gone
  echo '{"teams": [{"id": "a81e-team", "name": "t-crew"}]}' > "$S/teams.json"
  printf 'deploy refused — not_found: %s\n' "$w" > "$S/refuse"; touch "$S/refuse-gone"
  s3 "$CD"; rc=$?
  check "$rc $(rec3) $(pin3 | grep -c "None\|^('$sp'") $(pin3 | grep -c ", '$sp')")" "0 [] 0 1" "a deleted pinned page makes a new one, nothing recorded: ${w%% here*}"
done
fresh3
cat > "$T/s3.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import scope_publish as sp
said = lambda rc, words, team="t-crew", up=False: sp.deploy_lasting(rc, "  \u2717 deploy refused \u2014 " + words + "\n  What to do: ask. Running this again", team, up)
print("lasting", [said(1, w) for w in ("team_ambiguous: use a separate name", "team_corporate_only: ask the owner", "not_found: no team named t-crew",
                                       "forbidden: you are not on team t-crew (403)", "invalid: two of your teams share that name")], sp.deploy_lasting(3, "", "t-crew"))
print("passing", [said(1, w) for w in ("too_big: page exceeds the team plan's 5 MB", "team_rate_limited: slow down", "team_busy: later", "forbidden: team t-crew is over its quota",
                                       "invalid: the page is too large for team t-crew", "invalid: team t-crew takes 5MB", "forbidden: team t-crew has reached its maximum", "forbidden: team t-crew allows 10 pages", "forbidden: team t-crew allows 10 deploys a day", "forbidden: slow down, team t-crew publishes too fast", "forbidden: team t-crew has no deploys left this month", "forbidden: team t-crew allows 100 deploys", "forbidden: team t-crew has used all its storage", "invalid: 6 megabytes is more than team t-crew takes",
                                       "forbidden: team t-crew is locked\n(retry in 30s)", "not_found: no team (retry in 30s)", "not_found: Space not found.",
                                       "forbidden: not on t-crew-two")], said(0, "not_found: no team"))
print("named", said(1, "not_found: no team named rate-crew", "rate-crew"), said(1, "forbidden: team it has hit its page limit", "it"))
print("shapes", [bool(sp.team_refusal_code("  \u2717 " + w, "t-crew")) for w in ("forbidden: you are not on team t-crew", "You are not on team t-crew.", "No team named t-crew here.", "Team not found.",
                 '{"code": "not_found", "message": "no team t-crew"}', "deploy failed: You can't change this space", "conflict: team t-crew has a newer version")])
print("up", [said(1, w, up=True) for w in ("forbidden: you are not on t-crew", "not_found: no such space, list, team or member", "forbidden: only a team admin may update it", "forbidden: this page belongs to team t-crew, and only its author can update it")], sp.deploy_lasting(1, "\u2717 You are not on team t-other.", "t-crew", True))
sp.refusal_set(sys.argv[2], "a", "x", 1000); sp.refusal_set(sys.argv[2], "b", "y", 1000); sp.refusal_set(sys.argv[2], "a", None, 1000)
sp.refusal_set(sys.argv[2], "a", "a slower deploy, begun before the clear", 999)
print("hour", [bool(sp.refusal_standing(sys.argv[2], t, n)) for t, n in (("a", 1001), ("b", 4599), ("b", 4600), ("b", 999))])
open(sys.argv[2] + "/" + sp.REFUSALS, "w").write('{"b": ')
print("torn", sp.refusal_standing(sys.argv[2], "b", 1001))
PY
check "$(python3 "$T/s3.py" "$B/../lib" "$RS" 2>&1)" "lasting [True, True, True, True, True] True
passing [False, False, False, False, False, False, False, False, False, False, False, False, False, False, False, False, False, False] False
named True False
shapes [True, True, True, True, True, False, False]
up [True, False, False, False] False
hour [False, True, False, False]
torn None" "deploy_lasting reads the refusal's code and whole words; a record stands an hour, per Team, and a torn file is none"

echo "repo-sheep-team S2: where the server says a page lives, one reading through the CLI and through MCP"
mkdir -p "$T/pe"
PE=$(senv env MEMO_SHEEP_STATE="$T/pe/sheep" MEMO_STATE_DIR="$T/pe/state" python3 "$(dirname "$0")/page_evidence.py" "$B/keel" "$T/pe" 2>&1)
check "${PE##*$'\n'}" "OK" "Teams by id alone; gone only where the loss is proved; a refusal by its own code; one list an account, one get a page"
case "$PE" in *OK) ;; *) printf '%s\n' "$PE" ;; esac

echo
if [ "$fails" = 0 ]; then echo "all green"; else echo "$fails failing"; exit 1; fi

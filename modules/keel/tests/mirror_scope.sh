#!/usr/bin/env bash
# keel's page fence by scope (the owner, 2026-11-21: "mirror all docs to spacesheep in all non-confidential
# scopes, as well as the confidential ones that have a private team assigned"), S1 of
# docs/sheep-mirror-default-2026-11-26.md: `keel sheep` and `keel line` on an open scope's doc (mirrored, the
# owner's own space), a confidential scope's doc without a Team (refused) and with one (main's Team road,
# sheep-teams S4, whose own cases are scope_pages.sh: here only that it is asked, and never under S1's
# closures), a confidential entry the registry's repos lacks (refused), a guarded repo, a guarded list that
# does not read, and a registry `guarded` list holding anything but names. A stand-in CLI and a local stub MCP server; no network.
#                                                          bash modules/keel/tests/mirror_scope.sh
set -u
B="$(cd "$(dirname "$0")/../bin" && pwd)"
# a failed mktemp would leave T empty, `cd ""` would resolve to the caller's cwd and the trap below would delete it
T=$(mktemp -d) && [ -n "$T" ] && [ -d "$T" ] || { echo "FAIL no temp root"; exit 2; }
T=$(cd "$T" && pwd -P) || exit 2
# `keel line` on a doc that owes its page starts `keel serve` detached, registered in $MEMO_STATE_DIR/serve:
# stop them all (keel.sh's reap), or each run leaves one per refused doc for 110 minutes
reap() { for f in "$T"/state/serve/*.json; do [ -f "$f" ] && kill "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["pid"])' "$f")" 2>/dev/null; done; }
export NO_PROXY="${NO_PROXY:+$NO_PROXY,}127.0.0.1,localhost" no_proxy="${no_proxy:+$no_proxy,}127.0.0.1,localhost"
MCP_PID=""
trap '[ -n "$MCP_PID" ] && kill "$MCP_PID" 2>/dev/null; reap; rm -rf "$T"' EXIT
. "$(dirname "$0")/config.sh"; keel_config "$T/config"   # before HOME moves: the core through its `home` file
keel_git_config "$T/git"
fails=0
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"

# every path spelt under $T: a home-relative fixture path trips the publish gate (AGENTS.md, Traps)
export HOME="$T/owner" XDG_CONFIG_HOME="$T/owner/.config" XDG_STATE_HOME="$T/owner/.local/state"
unset BASH_ENV CLAUDE_HOOK_NO_SHEEP REGATTA_SHEEP_PLAN SHEEP_POLICY_HOME CLAUDE_PROJECT_DIR
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SESSION_ID CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
unset $(compgen -v | grep '^DISPATCH_')
P="$T/owner/projects"; S="$T/sheep"
mkdir -p "$P" "$S/bin"
export CLAUDE_REPOS_JSON="$T/repos.json"
cat > "$CLAUDE_REPOS_JSON" <<'JSON'
{"repos": {"open": {}, "know": {}, "sec": {}, "vault": {}},
 "scopes": {"lab": {"file": "l", "repos": ["open", "vault"]},
            "k": {"file": "k", "repos": ["know"], "confidential": true, "sheep": {"publish": "pages", "team": "team-fixture"}},
            "s": {"file": "s", "repos": ["sec"], "confidential": true},
            "u": {"file": "u", "repos": ["unreg"], "confidential": true, "sheep": {"publish": "pages", "team": "team-fixture"}},
            "g": {"file": "g", "repos": ["acme-*"], "confidential": true},
            "w": {"file": "w", "repos": ["*ink"], "confidential": true}}}
JSON
cat > "$S/mcp.py" <<'PY'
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
: > "$S/mcp.log"
python3 "$S/mcp.py" "$S/port" "$S/mcp.log" & MCP_PID=$!; disown "$MCP_PID"
for _ in $(seq 50); do [ -s "$S/port" ] && break; sleep 0.1; done
export SHEEP_T="$S" MEMO_SHEEP_BIN="$S/bin/spacesheep" MEMO_SHEEP_STATE="$S/state" SPACESHEEP_KEY=k1 \
  MEMO_SHEEP_MCP="http://127.0.0.1:$(cat "$S/port")/mcp" MEMO_SHEEP_APP="http://127.0.0.1:$(cat "$S/port")" REGATTA_SHEEP_DIR="$S/budget" \
  MEMO_STATE_DIR="$T/state" KEEL_CACHE_DIR="$T/keel-cache" KEEL_MERMAID_FETCH=0 SPACESHEEP_CONFIG_DIR="$T/ss-config"
cat > "$S/bin/spacesheep" <<'CLI'
#!/usr/bin/env bash
echo "$*" >> "$SHEEP_T/cli.log"
case "$1" in
  deploy) sp=$(printf '%s\n' "$@" | grep -A1 '^--space$' | tail -1)   # a new space per call without --space
          [ -n "$sp" ] || sp="sp-$(grep -c '^deploy' "$SHEEP_T/cli.log")"
          printf '{"uuid":"%s","url":"https://spacesheep.dev/@sam/%s"}\n' "$sp" "$sp" ;;
  versions) printf '{"versions":[]}\n' ;;
esac
CLI
chmod +x "$S/bin/spacesheep"; : > "$S/cli.log"
for r in open know sec vault unreg acme-one; do   # a checkout on a claude/* branch, one committed doc asking one item
  git init -q -b claude/x "$P/$r"; mkdir -p "$P/$r/docs"
  printf '# Doc of %s\n\n- **D1 — Which?** Body.\n  - A — one\n  - B — two\n  ➤ Recommended: A\n  ➤ Answer:\n' "$r" > "$P/$r/docs/d.md"
  git -C "$P/$r" add -A; git -C "$P/$r" commit -qm doc
done
k() { python3 "$B/keel" "$@"; }
deploys() { grep -c '^deploy' "$S/cli.log"; }
refused() {  # refused <repo> <why> <label>: keel sheep stops naming why, the hook says nothing, keel line prints no page, nothing deploys or reads MCP
  local n m; n=$(deploys); m=$(wc -l < "$S/mcp.log" | tr -d ' ')
  k sheep "$P/$1/docs/d.md" > "$T/out" 2>&1; check "$?" "1" "$3: keel sheep refuses"
  has "$T/out" "$2" "…naming why"
  check "$(k sheep --hook "$P/$1/docs/d.md")" "" "…the Stop hook skips it without a word"
  k line "$P/$1/docs/d.md" > "$T/line" 2>/dev/null; check "$?" "0" "…keel line owes no space"
  check "$(grep -c 'spacesheep.dev' "$T/line") $(deploys) $(wc -l < "$S/mcp.log" | tr -d ' ')" "0 $n $m" "…keel line prints no page, and nothing reaches the CLI or MCP"
}

echo "an open scope's doc mirrors by default: the owner's own space"
k sheep "$P/open/docs/d.md" > "$T/o1" 2>&1; check "$? $(deploys)" "0 1" "keel sheep deploys it"
check "$(grep -c -- '--team' "$S/cli.log")" "0" "…with no --team"
k line "$P/open/docs/d.md" > "$T/o2" 2>/dev/null
has "$T/o2" "https://spacesheep.dev/@sam/sp-1" "keel line prints its page"

echo "a glob entry's * stays inside one path part: an open repo's folder or worktree that ends like it still mirrors"
mkdir -p "$P/open/docs/ink"; printf '# Ink\n\nNo items.\n' > "$P/open/docs/ink/d.md"
git -C "$P/open" add -A; git -C "$P/open" commit -qm ink
n=$(deploys); k sheep "$P/open/docs/ink/d.md" > "$T/g1" 2>&1; check "$? $(deploys)" "0 $((n+1))" "an open doc under docs/ink/ deploys (entry *ink)"
git -C "$P/open" worktree add -q -b claude/fix-ink "$P/open/wt/fix-ink" 2>/dev/null
printf '# Fix\n\nNo items.\n' > "$P/open/wt/fix-ink/docs/w.md"
git -C "$P/open/wt/fix-ink" add -A; git -C "$P/open/wt/fix-ink" commit -qm w
n=$(deploys); k sheep "$P/open/wt/fix-ink/docs/w.md" > "$T/g2" 2>&1; check "$? $(deploys)" "0 $((n+1))" "…and so does a doc in its worktree fix-ink"

echo "a confidential scope's doc: refused without a Team; with one, main's Team road is asked (sheep-teams S4)"
# the stand-in prints no version, so the Team road stops at the CLI's floor: asked, and nothing deployed
n=$(deploys); k sheep "$P/know/docs/d.md" > "$T/t1" 2>&1
check "$? $(grep -c 'a Team page needs 1.35.0 or newer' "$T/t1") $(deploys)" "1 1 $n" "a scope whose block names a Team: refused at the CLI's floor"
check "$(grep -c -- '--version' "$S/cli.log")" "1" "…which keel asked the CLI"
k line "$P/know/docs/d.md" > "$T/t2" 2>/dev/null
check "$? $(grep -c 'spacesheep.dev' "$T/t2") $(deploys)" "0 0 $n" "…keel line prints no page"
refused sec "sec is private — it is never mirrored" "a scope with no Team"
refused unreg "unreg is in a confidential scope — it is never mirrored" "a literal entry the registry's repos lacks"
refused acme-one "acme-one is in a confidential scope — it is never mirrored" "a glob over a folder no key names"

echo "a guarded repo, and a guarded list that does not read"
refused vault "vault is private — it is never mirrored" "a guarded repo in an open scope (D4)"
cp -R "$T/config" "$T/cfg-unread"; rm -f "$T/cfg-unread/regatta/guarded"; ln -s "$T/no-such" "$T/cfg-unread/regatta/guarded"
n=$(deploys); printf 'more\n' >> "$P/open/docs/d.md"; git -C "$P/open" commit -qam more
REGATTA_CONFIG="$T/cfg-unread" k sheep "$P/open/docs/d.md" > "$T/u1" 2>&1
check "$? $(grep -c 'guarded list does not read' "$T/u1") $(deploys)" "1 1 $n" "an open doc is refused while the guarded list does not read"
# a gate that cannot answer is no "never mirrored": the Stop hook gives its row, as for an unread registry
REGATTA_CONFIG="$T/cfg-unread" k sheep --hook "$P/open/docs/d.md" > "$T/u2" 2>&1
check "$(grep -c 'guarded list does not read' "$T/u2") $(deploys)" "1 $n" "…the Stop hook names it, and nothing deploys"
REGATTA_CONFIG="$T/cfg-unread" k line "$P/open/docs/d.md" > "$T/u3" 2>/dev/null
check "$(grep -c 'spacesheep.dev' "$T/u3") $(deploys)" "0 $n" "…keel line prints no page"
# S1 only closes: a Team scope's doc never reaches main's Team road while the guarded list does not read
v=$(grep -c -- '--version' "$S/cli.log")
REGATTA_CONFIG="$T/cfg-unread" k sheep "$P/know/docs/d.md" > "$T/u4" 2>&1
check "$? $(grep -c 'know is private' "$T/u4") $(grep -c -- '--version' "$S/cli.log") $(deploys)" "1 1 $v $n" "…and a Team scope's doc is refused before the Team road"

echo "the registry's own guarded list holding anything but names: nothing mirrors"
python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); r["guarded"]=["open", 7]; json.dump(r, open(sys.argv[2], "w"))' \
  "$CLAUDE_REPOS_JSON" "$T/repos-bad.json"
CLAUDE_REPOS_JSON="$T/repos-bad.json" k sheep "$P/open/docs/d.md" > "$T/b1" 2>&1
check "$? $(grep -c "registry's guarded list or its scopes do not read" "$T/b1") $(deploys)" "1 1 $n" "an open doc is refused, its repo named in the malformed list"
CLAUDE_REPOS_JSON="$T/repos-bad.json" k sheep "$P/know/docs/d.md" > "$T/b3" 2>&1
check "$? $(grep -c 'know is private' "$T/b3") $(grep -c -- '--version' "$S/cli.log") $(deploys)" "1 1 $v $n" "…and a Team scope's doc never reaches the Team road"
python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); r["guarded"]=["open"]; json.dump(r, open(sys.argv[2], "w"))' \
  "$CLAUDE_REPOS_JSON" "$T/repos-good.json"
CLAUDE_REPOS_JSON="$T/repos-good.json" k sheep "$P/open/docs/d.md" > "$T/b2" 2>&1
check "$? $(grep -c 'open is private' "$T/b2") $(deploys)" "1 1 $n" "…and the well-formed list refuses it as private"

echo "$fails failed"
[ "$fails" -eq 0 ]

#!/usr/bin/env bash
# Tests for bin/door.py, the fence's one door (fence-start-door, 2026-10-31): `pickup seed … --no-start
# --repo <a confidential scope's checkout>` and `dispatch BRANCH --next --repo <it>` from a caller outside the
# scope run as a child whose words stay in the node; the caller sees a summary. The guard's half (which shapes
# pass) is lighthouse's tests/hooks.sh, "the door". A scratch HOME, config dir and registry, every name made
# up: `node` is confidential (node-knowledge), `pub` open (demo). The stand-in tools print CANARY, a line
# that must never reach the caller. No network.
#   bash modules/wharf-runs/tests/test_door.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); T="$(cd "$T" && pwd -P)"; trap '[ -n "${KEEP:-}" ] || rm -rf "$T"' EXIT; [ -n "${KEEP:-}" ] && echo "scratch $T"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -30; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -30; fails=$((fails+1)); else echo "  ok   $3"; fi; }

export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"   # PyYAML for the blueprint, as test_pickup
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
pin_midday   # TODAY below names branches the tools date later: no midnight between (config_fixture.sh)
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p; s/^\(WEEKLY[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED REGATTA_DOOR PICKUP_NO_START PICKUP_NO_LAUNCH GH_TOKEN GITHUB_TOKEN VSCODE_PID TENANTS_FILE
export HOME="$T/u" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/gitconfig"
printf '[user]\n\tname = Test\n\temail = test\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
export PICKUP_HOST=laptop PICKUP_SSH=/usr/bin/false PICKUP_PRS="$T/prs.json" PICKUP_VSCODE_WINDOW=1 PICKUP_VSCODE_CLI="$T/no-code"
export CLAUDE_CODE_ENTRYPOINT=cli CLAUDE_CODE_SESSION_ID=abcdef12-0000-4000-8000-000000000002
export CLAUDE_REPOS_JSON="$T/repos.json" ACCOUNTS_FILE="$T/accounts.json"
echo '[]' > "$PICKUP_PRS"
P="$T/u/projects"; mkdir -p "$P" "$T/u/.claude/projects" "$T/u/.claude/sessions"
repo() {  # repo <name>: a git repo on main, on the worktree workflow, with a bare origin
  mkdir -p "$P/$1/.claude"; git -C "$P/$1" init -q
  echo '{"checkpoint": true, "main": "main"}' > "$P/$1/.claude/workflow.json"
  git -C "$P/$1" add -A; git -C "$P/$1" commit -qm init
  git init -q --bare "$T/$1.git"; git -C "$P/$1" remote add origin "$T/$1.git"; git -C "$P/$1" push -q origin main
}
repo node-knowledge; repo demo
echo "CANARY the client's plan" > "$P/node-knowledge/plan.md"; git -C "$P/node-knowledge" add -A; git -C "$P/node-knowledge" commit -qm plan
cat > "$CLAUDE_REPOS_JSON" <<'EOF'
{"repos": {"node-knowledge": {}, "demo": {}},
 "scopes": {"node": {"repos": ["node-knowledge"], "confidential": true, "login": "w"},
            "pub": {"repos": ["demo"]}}}
EOF
printf '{"accounts": [{"label": "main", "home": "%s/.claude", "primary": true}]}\n' "$HOME" > "$ACCOUNTS_FILE"
python3 -c 'import json,sys; r=json.load(open(sys.argv[1])); r["scopes"]["node"]["repos"].append("node-*"); json.dump(r, open(sys.argv[2], "w"))' "$CLAUDE_REPOS_JSON" "$T/glob.json"
printf '# alpha — handoff\nTask: add a retry to the uploader\nTier: Opus 5.5 high\nWhy: w\nStart here: s\nDone means: a test\nNot this: c\n' > "$T/brief.md"
TODAY=$(date +%F); IN="$P/node-knowledge"; OUT="$P/demo"; BR="claude/laptop/$TODAY-alpha"
DOORLOGS="$IN/.git/claude/door"
S() { (cd "${CWD:-$OUT}" && python3 "$B/pickup" "$@") > "$T/out" 2> "$T/err"; echo $?; }
judge() { (cd "$1" && python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import door; reg, torn = door.common.read_registry(); print("torn" if torn else door.judge(sys.argv[2], reg))' "$B" "$2"); }
STAND="$T/tool-stand-in"; printf '#!/bin/sh\necho "CANARY the stand-in ran"\nexit 0\n' > "$STAND"
door() { (cd "${CWD:-$OUT}" && python3 "$B/door.py" "$@") > "$T/out" 2> "$T/err"; echo $?; }   # door.py seed|dispatch TOOL ARGS…

echo "the judge: whose fence the call crosses (inside only when the caller's transcript proves it)"
SID3=abcdef12-0000-4000-8000-000000000003; mkdir -p "$T/u/.claude/projects/x"
started() { printf '{"type":"user","cwd":"%s"}\n' "$@" > "$T/u/.claude/projects/x/$SID3.jsonl"; }
check "$(judge "$OUT" "$IN") $(judge "$OUT" "$OUT") $(judge "$IN" "$OUT")" "node None None" \
  "a caller with no transcript into the scope: node; into an open repo, from anywhere: not the door's"
check "$(judge "$IN" "$IN") $(CLAUDE_PROJECT_DIR="$IN" judge "$IN" "$IN")" "node node" "  no transcript (a vendor shell, a terminal, a record not found): outside, whatever its cwd says"
started "$IN" "$OUT"; check "$(CLAUDE_CODE_SESSION_ID=$SID3 judge "$OUT" "$IN")" "None" "  a session started inside that cd'd out is inside: its transcript's first cwd, as the guard judges"
started "$IN/sub"; check "$(CLAUDE_CODE_SESSION_ID=$SID3 judge "$OUT" "$IN")" "None" "  started in a folder of the checkout: inside"
started "$OUT" "$IN"; check "$(CLAUDE_CODE_SESSION_ID=$SID3 judge "$IN" "$IN")" "node" "  one started outside that cd'd in is outside"
started "$T/scratch/-u-projects-node-knowledge/s1"; check "$(CLAUDE_CODE_SESSION_ID=$SID3 judge "$OUT" "$IN")" "node" \
  "  one started in a scratch folder named after the scope's slug: outside (never wider than the guard's inside)"
started "$P/node-scratch"; check "$(CLAUDE_CODE_SESSION_ID=$SID3 CLAUDE_REPOS_JSON="$T/glob.json" judge "$OUT" "$IN")" "node" \
  "  one started in a repo only the scope's glob takes, not the registry: outside"
printf '{"repos": {' > "$T/torn.json"

echo "pickup seed through the door"
check "$(S seed alpha --file "$T/brief.md" --no-start --repo "$IN")" 0 "an attended seed into the scope from outside: done"
check "$(git -C "$IN" show "refs/heads/$BR:docs/handoff/$TODAY-alpha.md" | python3 -c 'import json,sys; h=sys.stdin.readline(); assert h.startswith("Work: "); w=json.loads(h[6:]); print(w["version"], w["kind"], sys.stdin.readline().rstrip())')" \
  "1 task # alpha — handoff" "  the brief and its work identity went in, on the seed's branch"
check "$(git -C "$IN" rev-parse "refs/heads/$BR") " "$(git -C "$T/node-knowledge.git" rev-parse "refs/heads/$BR" 2>/dev/null) " "  and was pushed"
check "$(grep -cv '^seeded \|^  and its one-\(step\|block\) blueprint \|^  door: \|^  start it: ' "$T/out") $(wc -l < "$T/err" | tr -d ' ')" "0 0" "  the caller sees the summary's lines alone"
has "$T/out" "seeded $BR in node-knowledge — docs/handoff/$TODAY-alpha.md, 8 lines; pushed" "  pickup's own line, rebuilt from names: the branch, the repo's name, the brief's path, a count, pushed"
has "$T/out" "  door: through the fence into scope node, the brief in and nothing out; its words stay in the node: $DOORLOGS/" "  and where the tool's words are kept"
has "$T/out" "  start it: bash $B/dispatch $BR --next --repo $IN (Bash timeout 300000)" "  and the door's second command, with dispatch's wait"
check "$(python3 -c 'import re,sys; o=open(sys.argv[1]).read(); m=re.search(r"^seeded (\S+) in \S+ — .*; (.*)$", o, re.M); print(bool(m and m.group(2).startswith("pushed")), bool(re.search(r"and its one-(?:step|block) blueprint (\S+)", o)))' "$T/out")" \
  "True True" "  helm send reads it: its seeded line, pushed, and the blueprint line"
LOG=$(ls "$DOORLOGS"/*-seed-*.log | head -1)
has "$LOG" "seeded $BR in node-knowledge — docs/handoff/$TODAY-alpha.md" "  the tool's own words are kept inside the node"
has "$LOG" "# exit 0" "  with its exit"
check "$(S seed alpha --file "$T/brief.md" --no-start --repo "$IN")" 1 "a second seed of the topic stops"
has "$T/err" "the topic is open there already" "  saying why in the door's own words"
hasnt "$T/err" "is already open as" "  never the tool's"

echo "the door's edges: refused before anything is written"
n0=$(git -C "$IN" for-each-ref refs/heads | wc -l | tr -d ' ')
check "$(S seed beta --file "$IN/plan.md" --no-start --repo "$IN")" 2 "a brief inside the scope: refused"
has "$T/err" "the brief is node's" "  naming whose it is"
check "$(CLAUDE_REPOS_JSON="$T/torn.json" S seed beta --file "$T/brief.md" --no-start --repo "$IN")" 2 "a torn registry: the door's shape from outside refused"
has "$T/err" "door: the scope registry does not read" "  saying so"
has "$T/err" "the next step waits for a run to end" "  in the cap's waiting words (AGENTS.md's Traps)"
mkdir -p "$IN/sub"
check "$(S seed beta --file "$T/brief.md" --no-start --repo "$IN/sub")" 2 "a folder inside the checkout as the repo: refused"
check "$(git -C "$IN" for-each-ref refs/heads | wc -l | tr -d ' ')" "$n0" "  no branch written by any of them"

echo "not the door's: everything else goes on as before (75), the guard refusing a fenced session's"
check "$(door seed "$STAND" seed beta --file "$T/brief.md" --no-start --repo "$IN" --dry-run) $(door seed "$STAND" seed beta --file "$T/brief.md" --start --repo "$IN") $(door seed "$STAND" seed beta --file "$T/brief.md" --no-start --repo="$IN") $(door dispatch "$STAND" "$BR" --next --repo "$IN" --repo "$OUT")" \
  "75 75 75 75" "another flag, --start, --repo=REPO, a doubled --repo: the tool's own road"
check "$(door seed "$STAND" seed s1 --file "$T/brief.md" --repo "$IN" --no-blueprint --account w)" 75 "  wharf's ship-step seed (--no-blueprint, --account) from the tick's /"
check "$(door dispatch "$STAND" "$BR" --next --repo "$IN" --on host-b)" 75 "  the owner's terminal --on a host"
check "$(REGATTA_DOOR=pickup door dispatch "$STAND" "$BR" --next --repo "$IN")" 75 "  pickup's and keel's own dispatch call (REGATTA_DOOR set): their road, reading dispatch's words, as before"
check "$(REGATTA_UNATTENDED=vendor-build door dispatch "$STAND" "$BR" --next --repo "$IN") $(CLAUDE_UNATTENDED=1 door seed "$STAND" seed beta --file "$T/brief.md" --no-start --repo "$IN") $(AUTOFINISH_CALLER_UNATTENDED=1 door seed "$STAND" seed beta --file "$T/brief.md" --no-start --repo "$IN")" \
  "75 75 75" "  an unattended caller, by any marker (run-vendor's chained --next): its own road, as before"
check "$(CWD="$IN" CLAUDE_REPOS_JSON="$T/torn.json" door seed "$STAND" seed beta --file "$T/brief.md" --no-start --repo "$IN")" 75 "  a torn registry, asked from inside the repo itself"
mkdir -p "$T/badcfg"; cp -R "$REGATTA_CONFIG/." "$T/badcfg/"; printf 'projects\n' > "$T/badcfg/regatta/projects"
check "$(REGATTA_CONFIG="$T/badcfg" door dispatch "$STAND" "$BR" --next --repo "$IN") $(grep -c Traceback "$T/err")" "75 0" "  a core whose config fails its import: the tool's own no-core rule, no traceback"
started "$IN"; check "$(CLAUDE_CODE_SESSION_ID=$SID3 CWD="$IN" S seed gamma --file "$T/brief.md" --no-start --repo "$IN")" 0 "from a session started inside the scope: a plain seed"
has "$T/out" "seeded claude/laptop/$TODAY-gamma in node-knowledge — docs/handoff/$TODAY-gamma.md" "  with the tool's own words"
hasnt "$T/out" "door:" "  no door"
check "$(S seed delta --file "$T/brief.md" --no-start --repo "$OUT")" 0 "into an open repo from outside: a plain seed"
has "$T/out" "seeded claude/laptop/$TODAY-delta in demo — docs/handoff/" "  with the tool's own words"

echo "a backup's name as the topic (logbook #3040): one pattern, pickup's, in every reader"
nlog=$(ls "$DOORLOGS" | wc -l | tr -d ' ')
check "$(S seed foo-prerebase --file "$T/brief.md" --no-start --repo "$IN")" 1 \
  "pickup seed foo-prerebase into the scope from outside: the door takes the guard's shape, pickup refuses it inside the node"
has "$T/err" "the topic ends as a backup branch's name does" "  saying why in the door's own words"
hasnt "$T/err" "may not end as a backup branch's name does" "  never the tool's"
check "$(ls "$DOORLOGS" | wc -l | tr -d ' ') $(git -C "$IN" for-each-ref refs/heads | grep -c prerebase)" "$((nlog + 1)) 0" "  its words kept in a door log, no branch"
check "$(python3 - "$B" <<'PY'
import sys
from pathlib import Path
b = Path(sys.argv[1])
sys.path.insert(0, str(b))
import door, blueprintlib, topicname   # door puts lib/ on the path, blueprintlib finds it itself
# the door reads the shape alone, as wide as the guard, so pickup refuses a backup inside the node
out = [door.TOPIC_RE is topicname.SHAPE_RE, blueprintlib.SEED_TOPIC_RE is topicname.TOPIC_RE]
backups = ["foo-raw", "foo-prerebase", "foo-pre-reset", "foo-local-pre-reset-2", "foo-stale-abcdef0"]
out.append(not any(blueprintlib.SEED_TOPIC_RE.match(t) for t in backups) and all(door.TOPIC_RE.match(t) for t in backups))
out.append(all(r.match("foo-fix") for r in (door.TOPIC_RE, blueprintlib.SEED_TOPIC_RE)))
probs = []
blueprintlib._check_step({"id": "foo-prerebase", "provider": "claude-code"}, 0, probs)
out.append(any("backup's name" in x for x in probs))
# no reader keeps a copy of its own: pickup and tidy import lib/topicname.py too, and none of the four compiles the shape
# (helm's sendlib reads it through blueprintlib: helm's test_helm.sh holds that)
for f in ("bin/pickup", "bin/door.py", "bin/blueprintlib.py", "libexec/tidy"):
    src = (b.parent / f).read_text()
    out.append("{2,39}" not in src and "topicname" in src)
print(" ".join(str(x) for x in out))
PY
)" "True True True True True True True True True" \
  "door, blueprintlib (its step check too), pickup and tidy read lib/topicname.py: no copy left to drift"

echo "dispatch --next through the door"
D="$P/../dispatch-stand-in"
printf '#!/bin/sh\necho "args: $*"\necho "env: sid=${CLAUDE_CODE_SESSION_ID:-none} skipper=${DISPATCH_SKIPPER:-none} manager=${DISPATCH_MANAGER:-none} ship=${DISPATCH_SHIP:-none}"\necho "CANARY a log tail from inside the node"\necho "started: claude is running %s (opus high) in screen run-x; log /x"\nexit 0\n' "$BR" > "$D"
started "$OUT"; check "$(CLAUDE_CODE_SESSION_ID=$SID3 DISPATCH_SKIPPER=sk-1 DISPATCH_MANAGER=mg-1 DISPATCH_SHIP=ship-1 door dispatch "$D" "$BR" --next --repo "$IN")" 0 "a stand-in dispatch run through the door: its exit"
check "$(cat "$T/out")" "door: dispatch took the next step in node-knowledge (scope node) — started; it runs on the login \`account pick --repo\` names for the scope, picked at fire time; its words stay in the node: $(ls "$DOORLOGS"/*-dispatch-*.log | tail -1)" \
  "  the caller sees one line: started, and where the words are kept"
hasnt "$T/out" "CANARY" "  never the run's log tail"
LOG=$(ls "$DOORLOGS"/*-dispatch-*.log | tail -1)
has "$LOG" "args: $BR --next --repo $IN --account auto" "  the child runs on --account auto: account pick --repo names the scope's login"
has "$LOG" "CANARY a log tail" "  and its words are kept in the node"
has "$LOG" "env: sid=none skipper=none manager=none ship=none" "  with no caller's session or skipper: no outside session becomes the run's skipper"
printf '#!/bin/sh\necho "CANARY the run log: secret plan"\necho "dispatch: 8 runs are busy already (dispatch --status) — refused" >&2\nexit 2\n' > "$D"
check "$(door dispatch "$D" "$BR" --next --repo "$IN")" 2 "a refusing stand-in: its exit"
has "$T/err" "dispatch --next stopped (exit 2) in node-knowledge (scope node): the host's cap is full: the next step waits for a run to end" \
  "  the refusal in the door's words, keeping the cap's waiting words (AGENTS.md's Traps)"
hasnt "$T/err" "CANARY" "  never the tool's"
printf 'import sys\nprint("CANARY", open(sys.argv[0]).read()[:10])\nsys.exit(1)\n' > "$T/pickup-stand-in"
check "$( (cd "$OUT" && python3 "$B/door.py" seed "$T/pickup-stand-in" seed beta --file "$T/brief.md" --no-start --repo "$IN") 2>&1 | grep -c CANARY)" 0 \
  "a failing seed's output never reaches the caller"

echo "dispatch's head calls the door"
check "$( (cd "$OUT" && bash "$B/dispatch" "$BR" --next --repo "$IN/sub") > "$T/out" 2> "$T/err"; echo $?)" 2 "the door's shape with a subfolder as the repo: refused"
has "$T/err" "door: --repo $IN/sub is not a checkout" "  by the door, before any flag is read"
check "$(wc -c < "$T/out" | tr -d ' ')" 0 "  nothing on stdout"

printf '#!/bin/sh\nexit 75\n' > "$D"
check "$(door dispatch "$D" "$BR" --next --repo "$IN")" 1 "a child's own exit 75 is never \"not the door's\" (the parent would run it again)"

echo "the summary reads strictly"
check "$(printf '$ bash /x/dispatch claude/l/2026-10-31-a --next --repo /p/physical-notes --account auto\ndispatch: the queue does not read\n# exit 2\n' | python3 "$B/door.py" summary dispatch 2 | grep -c 'not said here')" 1 \
  "  a refusal is read from the tool's words, never the door's own command line"
check "$(printf 'seeded claude/x/2026-10-31-a in r — docs/handoff/x.md, 7 lines; pushed\nCANARY\n' | python3 "$B/door.py" summary seed 0 | grep -c CANARY) $(printf 'CANARY\n' | python3 "$B/door.py" summary seed 0 | grep -c 'exited 0 in repo (scope s), its line unread')" "0 1" \
  "a seed line it cannot read is never quoted, and a done seed reads as unread, never as stopped"

if [ "$fails" -eq 0 ]; then echo "all passed"; else echo "$fails failed"; exit 1; fi

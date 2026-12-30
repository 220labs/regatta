#!/usr/bin/env bash
# Ships-default S5: typed dispatches use the direct or queue road without a sender-side lay.
# Runs name their ship and scope; --skipper opts in to the typing session. Already laid ships
# keep their lease's skipper, and dispatch still hands the worktree lock to its run.
# Scratch HOME and origin; stand-ins for helm, launchctl, claude and the queue. Portable (no BSD date): it runs on
# Linux too (check.sh's LINUX_OK).
#   bash modules/wharf-runs/tests/test_typed_send.sh
set -u
unset WEEKLY_RUN CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS \
      CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR RUN_SEED_DEPTH RUN_SEED_BRIEF RUN_SEED_LABEL RUN_SEED_LOG RUN_SEED_YEAR ASK_ACCOUNT \
      HARNESS_HOST SKIPPER_SCOPE SKIPPER_GEN
# every DISPATCH_* a run carries, by pattern (AGENTS.md: a fixed list goes stale)
unset $(compgen -v | grep '^DISPATCH_')
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d /tmp/wr-ts.XXXXXX 2>/dev/null || mktemp -d) && [ -n "$T" ] || { echo "FAIL: no scratch dir"; exit 1; }
trap 'rm -rf "$T"' EXIT
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
fails=0
# local has(): tolerates absent files and dumps a failure excerpt (kept as a variant of suite.sh).
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1" 2>/dev/null; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" 2>/dev/null | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1" 2>/dev/null; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
H="$T/home"; export HOME="$H"; mkdir -p "$H/.local/state/wharf-runs/jobs" "$H/projects"   # $H: the scratch HOME, named so
export ACCOUNTS_FILE="$T/no-accounts.json" GIT_CONFIG_GLOBAL="$T/gitconfig"
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
# the registry: trepo's scope has a yard, nrepo's has none, lrepo is in no scope
export CLAUDE_REPOS_JSON="$T/repos.json"
cat > "$CLAUDE_REPOS_JSON" <<'EOF'
{"repos": {"trepo": {}, "nrepo": {}, "lrepo": {}},
 "scopes": {"dock": {"repos": ["trepo"], "yard": "yardhost"}, "nul": {"repos": ["nrepo"], "yard": null}}}
EOF
# a repo with three seeds on a bare origin; AGENTS.md's contract untracked on main, as test_dispatch has it
mkrepo() {   # NAME: $H/projects/NAME, its origin $T/NAME.git, seeds tsend, tlater, tlock
  local r="$H/projects/$1" t
  git init -q --bare "$T/$1.git"; git init -q -b main "$r"
  (cd "$r" && echo x > f && git add f && git commit -qm init && git remote add origin "$T/$1.git"
   for t in tsend tlater tlock tfail tdry tunat tq tqk; do
     git checkout -q -b "claude/laptop/2026-11-02-$t" main; mkdir -p docs/handoff
     echo "# $t brief" > "docs/handoff/2026-11-02-$t.md"; git add docs; git commit -qm "seed: $t"
   done
   # a seed whose brief's own front matter names a need, as pickup passes it on (--needs chrome)
   git checkout -q -b "claude/laptop/2026-11-02-tqn" main
   mkdir -p docs/handoff; printf -- '---\nneeds: chrome\n---\n# tqn brief\n' > "docs/handoff/2026-11-02-tqn.md"; git add docs; git commit -qm "seed: tqn"
   # a brief need holding a dot, which a regex read matches against other names (the build review's round 2)
   git checkout -q -b "claude/laptop/2026-11-02-tqd" main
   mkdir -p docs/handoff; printf -- '---\nneeds: node.22\n---\n# tqd brief\n' > "docs/handoff/2026-11-02-tqd.md"; git add docs; git commit -qm "seed: tqd"
   git checkout -q main
   # publish without a push verb in this file's text (test_dispatch's way)
   git send-pack "$T/$1.git" $(git for-each-ref --format='%(refname)' refs/heads) > /dev/null 2>&1
   printf -- '- physical: none\n' > AGENTS.md)
}
mkrepo trepo; mkrepo nrepo; mkrepo lrepo
TR="$H/projects/trepo"; NR="$H/projects/nrepo"; LR="$H/projects/lrepo"
br() { echo "claude/laptop/2026-11-02-$1"; }
sid() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipid; print(shipid.ship_id(sys.argv[2], sys.argv[3]))' "$B" "$1" "$2"; }   # REPO_KEY BRANCH
# Helm records any unexpected send. Its refusal must not prevent a build starting (R15).
mkdir -p "$T/peer/bin"
cat > "$T/peer/bin/helm" <<EOF
#!/usr/bin/env python3
import sys
a = sys.argv[1:]
open("$T/helm.calls", "a").write(" ".join(a) + "\n")
if a[:1] == ["page"]:
    print("sp-typed"); sys.exit(0)
sys.exit(97)
EOF
printf '#!/bin/sh\nexit 0\n' > "$T/peer/bin/ask"
cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
exit 0
EOF
printf '#!/bin/sh\necho ok\n' > "$T/claude"
cat > "$T/queue" <<EOF
import sys
a = sys.argv[1:]
open("$T/queue.calls", "a").write(" ".join(a) + "\n")
if a and a[0] == "home":
    print("$T/qhome"); sys.exit(0)
import os
if a and a[0] == "list":
    print('{"entries": []}'); sys.exit(0)
sys.exit(1)
EOF
chmod +x "$T/peer/bin/helm" "$T/peer/bin/ask" "$T/launchctl" "$T/claude"
export DISPATCH_HELM="$T/peer/bin/helm" DISPATCH_ASK="$T/peer/bin/ask" DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_CLAUDE="$T/claude" \
       DISPATCH_DEFAULT_ON= DISPATCH_HOST=laptop
plists() { ls "$H/.local/state/wharf-runs/jobs" 2>/dev/null | grep -c "$1" | tr -d ' '; }
plist_of() { cat "$H/.local/state/wharf-runs/jobs/"*"$1"*.plist 2>/dev/null; }
reset() { : > "$T/helm.calls"; : > "$T/queue.calls"; rm -f "$T/out" "$T/err"; }
typed() {   # REPO BRANCH [flags]: a typed session's dispatch, its stdout and stderr in $T/out, $T/err
  local r=$1 b=$2; shift 2
  CLAUDE_CODE_SESSION_ID=sess-T "$B/dispatch" "$b" --repo "$r" "$@" > "$T/out" 2> "$T/err"
}

echo "dispatch without the sender-side lay (ships-default S5)"
echo "  the direct road: schedule here, name the scope's ship"
reset; typed "$TR" "$(br tsend)"; check "$?" "0" "a typed seed in a scope with a yard: exit 0"
hasnt "$T/helm.calls" "send " "  no helm send, even while helm refuses sends"
check "$(plists tsend)" "1" "  scheduled through launchd"
has <(plist_of tsend) "<key>DISPATCH_SHIP</key><string>$(sid trepo "$(br tsend)")</string>" "  the branch's ship"
has <(plist_of tsend) "<key>DISPATCH_SCOPE</key><string>dock</string>" "  the scope whose skipper hears it"
hasnt <(plist_of tsend) "<key>DISPATCH_SKIPPER</key>" "  never the typing session"
hasnt "$T/helm.calls" "page " "  no page for the typing session"
check "$(cut -d' ' -f2,3 "$TR/.git/claude/dispatched/tsend" 2>/dev/null)" "laptop $(br tsend)" "  the dispatch mark names its scheduling host"
"$B/dispatch" "$(br tsend)" --repo "$TR" --cancel > /dev/null 2>&1
reset; typed "$TR" "$(br tlater)" --model opus --effort xhigh --model-why "probe: a measured miss"
has <(plist_of tlater) "probe: a measured miss" "a model pin: its reason carried"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1

echo "  the queue road: put the build without a lay"
mkdir -p "$T/qhome"; echo "$T/qhome" > "$(cfg_own wharf-runs/queue-repo)"
export DISPATCH_QUEUE_BIN="$T/queue"
reset; typed "$TR" "$(br tq)"
has "$T/queue.calls" "enqueue" "a typed seed with a queue home: enqueued"
hasnt "$T/helm.calls" "send " "  no sender-side lay"
has "$T/queue.calls" "--env DISPATCH_SHIP=$(sid trepo "$(br tq)")" "  the put names its ship"
has "$T/queue.calls" "--env DISPATCH_SCOPE=dock" "  and its scope"
hasnt "$T/queue.calls" "DISPATCH_SKIPPER=" "  never the typing session"
reset; typed "$TR" "$(br tqn)" --needs chrome,gpu
has "$T/queue.calls" "--needs chrome,gpu" "  typed and brief needs carried on the put"
hasnt "$T/helm.calls" "send " "  needs never trigger a send"
echo "  the queue entry names its ship even without a yard"
reset; typed "$NR" "$(br tqk)"
hasnt "$T/helm.calls" "send " "  a scope with no yard: no send"
hasnt "$T/queue.calls" "DISPATCH_SKIPPER=" "  the entry names no skipper: never the typing session (R12)"
hasnt "$T/queue.calls" "DISPATCH_SKIPPER_TYPED" "  … nor a typed mark"
has "$T/queue.calls" "--env DISPATCH_SHIP=$(sid nrepo "$(br tqk)") --env DISPATCH_PLAN=$(sid nrepo "$(br tqk)")" \
  "  its ship: shipid.py's id of (repo, branch), under both names"
hasnt "$T/queue.calls" "DISPATCH_SCOPE" "  a scope with no yard names no scope: its asks are the owner's"
has "$T/err" "the run's asks go to the owner — scope nul has no yard" "  and says so"
reset; typed "$TR" "$(br tqk)" --needs gpu
has "$T/queue.calls" "--env DISPATCH_SHIP=$(sid trepo "$(br tqk)")" "a scope with a yard: the entry names its ship …"
has "$T/queue.calls" "--env DISPATCH_SCOPE=dock" "  … and its scope, whose skipper on the yard hears it"
has "$T/err" "the run's asks go to skipper · dock on its yard yardhost, never this session — ship $(sid trepo "$(br tqk)")" \
  "  one line names the scope's skipper and the ship"
check "$(grep -c "the run's asks go to" "$T/err")" "1" "  said once"
reset; typed "$TR" "$(br tqk)" --skipper
has "$T/queue.calls" "--env DISPATCH_SKIPPER=sess-T" "  --skipper there: this session the skipper …"
hasnt "$T/queue.calls" "DISPATCH_SKIPPER_TYPED" "  … never marked typed: it asked to answer (Do 2)"
hasnt "$T/queue.calls" "DISPATCH_SCOPE" "  … and no scope road: its skipper is named"
rm -f "$(cfg_own wharf-runs/queue-repo)"; unset DISPATCH_QUEUE_BIN

echo "  --skipper (the opt-in): today's road, this session the run's skipper"
reset; typed "$TR" "$(br tlater)" --skipper; check "$?" "0" "--skipper: exit 0"
hasnt "$T/helm.calls" "send " "  no send"
check "$(plists tlater)" "1" "  a launchd job here"
has <(plist_of tlater) "<key>DISPATCH_SKIPPER</key><string>sess-T</string>" "  its skipper: this session"
hasnt <(plist_of tlater) "DISPATCH_SKIPPER_TYPED" "  not marked typed: the deaf rule never moves an ask from a session that asked to be the skipper"
hasnt "$T/err" "the send road was not taken" "  no fallback line: it was asked for"
hasnt "$T/err" "the run's asks go to" "  nor a line on who hears it: it does"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1

echo "  no yard or scope: builds still schedule"
reset; typed "$NR" "$(br tsend)"; check "$?" "0" "a scope with no yard: exit 0"
check "$(plists tsend)" "1" "  scheduled here"
has "$T/err" "the run's asks go to the owner — scope nul has no yard" "  its asks go to the owner"
hasnt <(plist_of tsend) "<key>DISPATCH_SKIPPER</key>" "  no typing session as skipper"
"$B/dispatch" "$(br tsend)" --repo "$NR" --cancel > /dev/null 2>&1
reset; typed "$LR" "$(br tsend)"
check "$(plists tsend)" "1" "a repo in no scope: scheduled here"
hasnt "$T/helm.calls" "send " "  no send"
"$B/dispatch" "$(br tsend)" --repo "$LR" --cancel > /dev/null 2>&1

echo "  a dry run and an unattended caller"
reset; typed "$TR" "$(br tdry)" --dry-run; check "$?" "0" "a typed dry run: exit 0"
hasnt "$T/helm.calls" "send " "  nothing sent"
hasnt "$T/out" "would lay it" "  no sender-side lay preview"
check "$(plists tdry)" "0" "  nothing scheduled"
reset; CLAUDE_UNATTENDED=dispatch CLAUDE_CODE_SESSION_ID=run-U "$B/dispatch" "$(br tunat)" --repo "$TR" > "$T/out" 2> "$T/err"
hasnt "$T/helm.calls" "send " "an unattended caller: no send"
check "$(plists tunat)" "1" "  scheduled here, as before"
hasnt "$T/err" "the send road was not taken" "  and no fallback line"
hasnt "$T/err" "the run's asks go to" "  nor a line on who hears it: an unattended caller had no skipper to lose"
hasnt <(plist_of tunat) "DISPATCH_SKIPPER_TYPED" "  no typed skipper"
has <(plist_of tunat) "<key>DISPATCH_SHIP</key><string>$(sid trepo "$(br tunat)")</string>" "  its ship named (every put, ships-default S3) …"
has <(plist_of tunat) "<key>DISPATCH_SCOPE</key><string>dock</string>" "  … and its scope"
"$B/dispatch" "$(br tunat)" --repo "$TR" --cancel > /dev/null 2>&1
reset; CLAUDE_CODE_SESSION_ID=run-S DISPATCH_SKIPPER=sk-scope DISPATCH_SHIP=ship-1 "$B/dispatch" "$(br tunat)" --repo "$TR" > "$T/out" 2> "$T/err"
hasnt "$T/helm.calls" "send " "a caller with a skipper of its own (a run's --next): no send"
has <(plist_of tunat) "<key>DISPATCH_SKIPPER</key><string>sk-scope</string>" "  the run keeps that skipper"
hasnt <(plist_of tunat) "DISPATCH_SKIPPER_TYPED" "  never marked typed"
"$B/dispatch" "$(br tunat)" --repo "$TR" --cancel > /dev/null 2>&1
reset; CLAUDE_CODE_SESSION_ID=run-S DISPATCH_SKIPPER=sess-T DISPATCH_SKIPPER_TYPED=1 DISPATCH_SHIP=sess-T "$B/dispatch" "$(br tunat)" --repo "$TR" > "$T/out" 2> "$T/err"
has <(plist_of tunat) "<key>DISPATCH_SKIPPER_TYPED</key><string>1</string>" "a chain's step passes its typed skipper's mark on"
"$B/dispatch" "$(br tunat)" --repo "$TR" --cancel > /dev/null 2>&1

reset; CLAUDE_CODE_SESSION_ID=sess-T DISPATCH_SHIP=ship-own "$B/dispatch" "$(br tunat)" --repo "$TR" > "$T/out" 2> "$T/err"
hasnt "$T/helm.calls" "send " "a typed session's own ship starting its block (wharf's start, DISPATCH_SHIP): no send — it is that ship's already"
hasnt <(plist_of tunat) "<key>DISPATCH_SKIPPER</key>" "  no live skipper on its lease: no skipper, never this session (ships-default S3)"
has <(plist_of tunat) "<key>DISPATCH_SHIP</key><string>ship-own</string>" "  its own ship kept (no net id: a wharf ship's) …"
has <(plist_of tunat) "<key>DISPATCH_SCOPE</key><string>dock</string>" "  … and its scope named, whose skipper hears it"
has "$T/err" "the run's asks go to skipper · dock on its yard yardhost, never this session — ship ship-own" "  one line says so"
"$B/dispatch" "$(br tunat)" --repo "$TR" --cancel > /dev/null 2>&1
echo "  a ship's block started here names the scope's skipper its lease holds (Do 1's record)"
mkdir -p "$T/askdir"
cat > "$T/askdir/asklib.py" <<'PY'
def ship_scope(plan):
    return "dock" if plan in ("ship-leased", "ship-free", "job-0123456789abcdef") else None
def standing_skipper(host=None, scope=None):
    if host == "nodehost" and scope == "dock" and __import__("os").environ.get("STUB_SK_LIVE"):
        return {"manager": "sk-dock", "manager_host": "nodehost", "manager_account": "", "space": "sp-dock", "scope": "dock"}
    return None
PY
printf 'def host():\n    return "nodehost"\n' > "$T/askdir/helmlib.py"
printf '#!/bin/sh
exit 0
' > "$T/askdir/ask"; chmod +x "$T/askdir/ask"
reset; STUB_SK_LIVE=1 DISPATCH_ASK="$T/askdir/ask" CLAUDE_UNATTENDED=skipper CLAUDE_CODE_SESSION_ID=sk-dock DISPATCH_SHIP=ship-leased "$B/dispatch" "$(br tunat)" --repo "$TR" > "$T/out" 2> "$T/err"
has <(plist_of tunat) "<key>DISPATCH_SKIPPER</key><string>sk-dock</string>" "  its skipper: the lease holder's session"
has <(plist_of tunat) "<key>DISPATCH_SKIPPER_HOST</key><string>nodehost</string><key>DISPATCH_MANAGER_HOST</key><string>nodehost</string>" "  its host, read by helmlib.host(), the name skipperlib writes the record under"
has <(plist_of tunat) "<key>DISPATCH_SKIPPER_SCOPE</key><string>dock</string>" "  its scope, so bin/ask never takes the file road to it"
has <(plist_of tunat) "<key>DISPATCH_PLAN_SPACE</key><string>sp-dock</string>" "  its page (an empty login kept its place)"
has <(plist_of tunat) "<key>DISPATCH_SHIP</key><string>ship-leased</string>" "  the ship its own"
"$B/dispatch" "$(br tunat)" --repo "$TR" --cancel > /dev/null 2>&1
reset; DISPATCH_ASK="$T/askdir/ask" CLAUDE_UNATTENDED=skipper DISPATCH_SHIP=ship-free "$B/dispatch" "$(br tunat)" --repo "$TR" > "$T/out" 2> "$T/err"
hasnt <(plist_of tunat) "DISPATCH_SKIPPER" "  a ship with no live scope skipper: none, as before"
"$B/dispatch" "$(br tunat)" --repo "$TR" --cancel > /dev/null 2>&1
# ships-default S3 (the build review's item 2): a run's session carries its own branch's net ship, leased on the yard with
# its scope's skipper live — a dispatch of another branch is never put into that ship by the lease's read
reset; STUB_SK_LIVE=1 DISPATCH_ASK="$T/askdir/ask" CLAUDE_UNATTENDED=dispatch DISPATCH_SHIP=job-0123456789abcdef "$B/dispatch" "$(br tunat)" --repo "$TR" > "$T/out" 2> "$T/err"
hasnt <(plist_of tunat) "<key>DISPATCH_SKIPPER</key>" "an inherited net ship leased with a live skipper: not this branch's lease, no skipper named from it"
has <(plist_of tunat) "<key>DISPATCH_SHIP</key><string>$(sid trepo "$(br tunat)")</string>" "  this branch's own ship named instead"
"$B/dispatch" "$(br tunat)" --repo "$TR" --cancel > /dev/null 2>&1

echo "  the lock (Do 4): a typed dispatch hands this session's lock on the branch's worktree to the run"
# the run's own worktree path ($TR/.claude/worktrees/<topic>), which --next's lock read requires
mkdir -p "$TR/.claude/worktrees"; W="$TR/.claude/worktrees/tlock"; git -C "$TR" worktree add -q "$W" "$(br tlock)"; W=$(cd "$W" && pwd -P)   # as git lists it: /private/var on a Mac
SD="$(git -C "$W" rev-parse --absolute-git-dir)/claude"; mkdir -p "$SD"
lock() { printf '{"session": "%s", "branch": "%s", "seen": %s}\n' "$1" "$(br tlock)" "$(date +%s)" > "$SD/owner.json"; }
handed() { python3 -c 'import json, sys; o = json.load(open(sys.argv[1])); print(o["session"], bool(o.get("handover")))' "$SD/owner.json"; }
lock sess-T
reset; (cd "$W" && typed "$TR" "$(br tlock)"); check "$?" "0" "a typed dispatch from inside the branch's worktree: scheduled"
check "$(handed)" "sess-T True" "  this session's lock marked handed over (checkpoint holds nobody out on it)"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("handover_by"))' "$SD/owner.json")" "dispatch" \
  "  tagged dispatch's: no prompt typed in this session takes it back (checkpoint)"
has "$T/err" "handed this session's lock on $W to the run" "  said, with the way out"
check "$(python3 - "$B/../../wharf/hooks" "$SD" <<'PY'
import sys, time
sys.path.insert(0, sys.argv[1])
import checkpoint, common
print(checkpoint.held_by_other(common.read_owner(sys.argv[2]), "run-session"))
PY
)" "False" "  the run's session is not held out by it (checkpoint's held_by_other)"
"$B/dispatch" "$(br tlock)" --repo "$TR" --cancel > /dev/null 2>&1
# This stand-in never fires a run: judge the handoff without waiting the real 180 s for its header.
next_rc=0
(cd "$W" && DISPATCH_NEXT_WAIT=0 CLAUDE_CODE_SESSION_ID=sess-T "$B/dispatch" "$(br tlock)" --repo "$TR" --next > "$T/out" 2> "$T/err2") || next_rc=$?
cat "$T/err2" >> "$T/out"
check "$next_rc" 1 "the no-fire fixture returns its unstarted verdict after handing off the lock"
has "$T/out" "NOT STARTED" "  no synthetic run header means no confirmation"
hasnt "$T/out" "one hand-over per step" "this session's own --next later: the dispatch hand-over is no tab's (rounds 2 and 3)"
has "$T/out" "freed this session's lock on $W" "  read as this session's own lock, and freed for the next step"
"$B/dispatch" "$(br tlock)" --repo "$TR" --cancel > /dev/null 2>&1
lock sess-other
reset; typed "$TR" "$(br tlock)" --skipper
check "$(handed)" "sess-other False" "another session's lock is left as it is"
"$B/dispatch" "$(br tlock)" --repo "$TR" --cancel > /dev/null 2>&1
lock sess-T
reset; typed "$TR" "$(br tlock)" --skipper
check "$(handed)" "sess-T True" "on today's road too (--skipper): handed over at the schedule"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("handover_by"))' "$SD/owner.json")" "dispatch" \
  "  tagged dispatch's there too, though the core's own_lock_hand marked it first (no prompt takes it back)"
"$B/dispatch" "$(br tlock)" --repo "$TR" --cancel > /dev/null 2>&1
lock sess-T
reset; typed "$TR" "$(br tlock)" --dry-run
check "$(handed)" "sess-T False" "a dry run: the lock kept"

echo "  the fired run's record keeps the mark (manager_typed, which helm's deaf rule reads)"
reset; DISPATCH_LABEL=org.example.claude.dispatch.trepo.tunat.209901010000 CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=sess-T DISPATCH_SKIPPER_TYPED=1 \
  DISPATCH_SHIP=sess-T "$B/dispatch" "$(br tunat)" --repo "$TR" --headless > "$T/out" 2>&1
rec=$(grep -l '"topic": "tunat"' "$HOME"/Library/Logs/claude-weekly/run-seed-runs/*.json 2>/dev/null | head -1)
check "$(python3 -c 'import json, sys; r = json.load(open(sys.argv[1])); print(r.get("manager"), r.get("manager_typed"))' "${rec:-/nonexistent}" 2>/dev/null)" "sess-T 1" \
  "  its record: the typed skipper and its mark"

echo "  ships-default S3: the put names its ship by shipid.py's rule, the one helm's net adopts it under"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipid
a = shipid.ship_id("trepo", "claude/x/2026-01-01-a", None); b = shipid.ship_id("trepo", "claude/x/2026-01-01-b", "docs/d.md")
print(a[:4], b[:4], shipid.is_net(a), shipid.is_net(b), shipid.is_net("sess-T"), shipid.is_net(a + "0"),
      b == shipid.ship_id("trepo", "claude/x/2026-01-01-c", "docs/d.md"), a == shipid.ship_id("nrepo", "claude/x/2026-01-01-a"))' "$B")" \
  "job- doc- True True False False True False" "shipid: a job per (repo, branch), a doc per (repo, doc), its ids told apart from any other plan's"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipid
print(shipid.parse_steps(shipid.step_names("Steps: S2, S3 of docs/d.md\nSteps: S1 in `/h/r/docs/e.md`\nSteps: S4 of ~acct-a/docs/f.md")))' "$B")" \
  "('docs/d.md', ['S2', 'S3'])" "  a brief's Steps: lines as the put reads them, the first doc and its steps"
# two steps of one Course doc: one ship (R2), its id the doc's
(cd "$TR" && for t in tdoc1 tdoc2; do git checkout -q -b "claude/laptop/2026-11-02-$t" main; mkdir -p docs/handoff
   printf '# %s brief\nSteps: S%s of docs/plan-2026-11-01.md\n' "$t" "${t#tdoc}" > "docs/handoff/2026-11-02-$t.md"; git add docs; git commit -qm "seed: $t"; done
 git checkout -q main
 git send-pack "$T/trepo.git" "refs/heads/$(br tdoc1)" "refs/heads/$(br tdoc2)" > /dev/null 2>&1)   # test_dispatch's way, no push verb
reset; CLAUDE_UNATTENDED=dispatch "$B/dispatch" "$(br tdoc1)" --repo "$TR" > "$T/out" 2> "$T/err"
reset; CLAUDE_UNATTENDED=dispatch "$B/dispatch" "$(br tdoc2)" --repo "$TR" > "$T/out" 2> "$T/err"
dsid=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipid; print(shipid.ship_id("trepo", None, "docs/plan-2026-11-01.md"))' "$B")
has <(plist_of tdoc1) "<key>DISPATCH_SHIP</key><string>$dsid</string>" "a doc's step: its ship is the doc's (R2) …"
has <(plist_of tdoc2) "<key>DISPATCH_SHIP</key><string>$dsid</string>" "  … the same for its other step"
"$B/dispatch" "$(br tdoc1)" --repo "$TR" --cancel > /dev/null 2>&1; "$B/dispatch" "$(br tdoc2)" --repo "$TR" --cancel > /dev/null 2>&1
# a run's --next inherits its parent's net ship: renamed for its own branch, never the parent's ship
reset; CLAUDE_UNATTENDED=dispatch DISPATCH_SHIP=job-0123456789abcdef DISPATCH_SCOPE=dock "$B/dispatch" "$(br tunat)" --repo "$TR" > "$T/out" 2> "$T/err"
has <(plist_of tunat) "<key>DISPATCH_SHIP</key><string>$(sid trepo "$(br tunat)")</string>" "an inherited net ship: this branch's own ship named instead"
"$B/dispatch" "$(br tunat)" --repo "$TR" --cancel > /dev/null 2>&1
# a torn registry names no scope (a fence reads the registry once, and a torn one adopts nothing)
cp "$CLAUDE_REPOS_JSON" "$T/repos.good"; printf '{"repos": ' > "$CLAUDE_REPOS_JSON"
reset; CLAUDE_UNATTENDED=dispatch "$B/dispatch" "$(br tunat)" --repo "$TR" > "$T/out" 2> "$T/err"
hasnt <(plist_of tunat) "DISPATCH_SCOPE" "a torn registry: no scope named, its asks the owner's"
cp "$T/repos.good" "$CLAUDE_REPOS_JSON"
"$B/dispatch" "$(br tunat)" --repo "$TR" --cancel > /dev/null 2>&1
echo "  the fired run's record keeps its scope (ship_scope, which helm's scoped road reads)"
reset; DISPATCH_LABEL=org.example.claude.dispatch.trepo.tlock.209901010000 CLAUDE_UNATTENDED=dispatch DISPATCH_SHIP=job-0123456789abcdef \
  DISPATCH_SCOPE=dock "$B/dispatch" "$(br tlock)" --repo "$TR" --headless > "$T/out" 2>&1
rec=$(grep -l '"topic": "tlock"' "$HOME"/Library/Logs/claude-weekly/run-seed-runs/*.json 2>/dev/null | head -1)
check "$(python3 -c 'import json, sys; r = json.load(open(sys.argv[1])); print(r.get("manager"), r.get("plan"), r.get("ship_scope"))' "${rec:-/nonexistent}" 2>/dev/null)" \
  "None job-0123456789abcdef dock" "  its record: no skipper, the put's ship and its scope"

echo "  the queue carries the typed mark"
check "$(python3 - "$B/dispatch-queue" "$B/../../regatta/hooks" <<'PY'
import sys
sys.path.insert(0, sys.argv[2])
import common
q = common.load_source("dq", sys.argv[1])
print(bool(q.ENV_OK.fullmatch("DISPATCH_SKIPPER_TYPED")), q.REC_ENV.get("manager_typed"),
      bool(q.ENV_OK.fullmatch("DISPATCH_SKIPPER_SCOPE")), q.REC_ENV.get("manager_scope"),
      bool(q.ENV_OK.fullmatch("DISPATCH_SCOPE")), q.REC_ENV.get("ship_scope"))
PY
)" "True DISPATCH_SKIPPER_TYPED True DISPATCH_SKIPPER_SCOPE True DISPATCH_SCOPE" "dispatch-queue: an entry may carry DISPATCH_SKIPPER_TYPED and DISPATCH_SCOPE, and a requeued record's marks go back into it"

echo
[ "$fails" = 0 ] && echo "all passed" || echo "$fails failed"
[ "$fails" = 0 ]

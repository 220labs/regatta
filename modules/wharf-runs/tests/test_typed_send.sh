#!/usr/bin/env bash
# Tests for dispatch's typed road (typed-send; docs/typed-send-brief-2026-10-31.md): a typed session's dispatch
# hands its ship to the scope's skipper through `helm send --handoff`, on both of dispatch's roads, direct and
# the queue's; --skipper keeps today's road; where the send road is not taken, one stderr line and a typed skipper
# the deaf rule reads (DISPATCH_SKIPPER_TYPED); a lock this session holds on the branch's worktree is handed over.
# ships-default S3 (R12): where the send road is not taken the run has no skipper; it names its ship (shipid.py's rule)
# and its scope (DISPATCH_SCOPE), whose skipper on the yard hears it, never the typing session unless --skipper.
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
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
fails=0
check() { if [ "$1" = "$2" ]; then echo "  ok   $3"; else echo "  FAIL $3: expected [$2] got [$1]"; fails=$((fails+1)); fi; }
has()   { if grep -qF -- "$2" "$1" 2>/dev/null; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" 2>/dev/null | head -20; fails=$((fails+1)); fi; }
hasnt() { if grep -qF -- "$2" "$1" 2>/dev/null; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
H="$T/home"; export HOME="$H"; mkdir -p "$H/.local/state/wharf-runs/jobs" "$H/projects"   # $H: the scratch HOME, named so
rm_own() { local p; for p; do case "$p" in */..|*/../*|*//*) ;; "${T:?}"/?*) rm -rf -- "$p"; continue ;; esac; echo "rm_own: refused $p, outside $T" >&2; return 1; done; }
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
# stand-ins: helm (send's exit and lines from STUB_SEND_RC / STUB_SEND_OUT; page for the fallback's skipper page),
# launchctl, claude, and a queue verb that logs its argv and refuses the put (exit 1: the one-shot, as before the queue)
mkdir -p "$T/peer/bin"
# the stub checks send's argv as helm's argparse and from_handoff do (AGENTS.md: a stub that takes any argument
# hides the tool's refusal): the branch, --repo, --handoff --detach, a numeric --lay-timeout, a model or effort word
cat > "$T/peer/bin/helm" <<EOF
#!/usr/bin/env python3
import os, re, sys
a = sys.argv[1:]
open("$T/helm.calls", "a").write(" ".join(a) + "\n")
if a[:1] == ["page"]:
    print("sp-typed"); sys.exit(0)
if a[:1] != ["send"]:
    sys.exit(0)
ok = (len(a) >= 8 and a[1].startswith("claude/") and a[2] == "--repo" and a[4:7] == ["--handoff", "--detach", "--lay-timeout"]
      and re.fullmatch(r"[0-9.]+", a[7]) and len(a[8:]) % 2 == 0
      and all(re.fullmatch(r"--(model|effort)", f) and re.fullmatch(r"[A-Za-z0-9.\[\]-]+", v) for f, v in zip(a[8::2], a[9::2])))
if not ok:
    print("helm send: error: the stub refuses argv " + " ".join(a), file=sys.stderr); sys.exit(2)
print(os.environ.get("STUB_SEND_OUT") or "LAID on yardhost, plan p-1, block tsend — pickup by the tick")
sys.exit(int(os.environ.get("STUB_SEND_RC") or 0))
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
    # queue_holds' read (list --all --json): an empty queue unless the case gives one
    print(os.environ.get("STUB_Q_LIST") or '{"entries": []}'); sys.exit(0)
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

echo "dispatch's typed road (typed-send)"
echo "  the direct road: the send road, nothing scheduled here"
reset; typed "$TR" "$(br tsend)"; check "$?" "0" "a typed dispatch into a scope with a yard: exit 0"
has "$T/helm.calls" "send $(br tsend) --repo $TR --handoff --detach" "  helm send --handoff --detach of the branch"
has "$T/out" "LAID on yardhost" "  send's lines passed through"
has "$T/out" "sent $(br tsend) to skipper · dock on yardhost: its run's skipper is that skipper, not this session" "  the closing line names the scope's skipper"
check "$(plists tsend)" "0" "  no launchd job here"
check "$(cut -d' ' -f2,3 "$TR/.git/claude/dispatched/tsend" 2>/dev/null)" "yardhost $(br tsend)" "  dispatch's mark names the yard (pickup reads the seed as sent)"
hasnt "$T/helm.calls" "page " "  no skipper page published for this session"
# a typed model is a pin with a reason (model-pin-why), and no sent block carries the reason: today's road
reset; typed "$TR" "$(br tlater)" --model opus --effort xhigh --model-why "probe: a measured miss"
hasnt "$T/helm.calls" "send " "a typed --model with its reason: no send, the reason rides on today's road (model-pin-why)"
has "$T/err" "--model-why: no sent block carries it" "  the fallback line names --model-why"
has <(plist_of tlater) "probe: a measured miss" "  …and the scheduled run carries the reason"
has <(plist_of tlater) "opus" "  …beside its --model"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1
touch "$T/opus1"; reset; (cd "$T" && typed "$TR" "$(br tlater)" --model 'opus[1m]' --model-why "probe: a measured miss")
has <(plist_of tlater) "opus[1m]" "  a model word passed whole, never globbed against the cwd"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1
reset; typed "$TR" "$(br tlater)" --model gpt-5 --model-why "probe: a measured miss"
hasnt "$T/helm.calls" "send " "  a vendor model typed with its reason: today's road too"
hasnt "$T/err" "--harness" "  …and no fallback line naming --harness (never one the session did not type)"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1
cat > "$T/repos-two.json" <<'JS'
{"repos": {"trepo": {}}, "scopes": {"all": {"repos": ["*"], "yard": "farhost"}, "dock": {"repos": ["trepo"], "yard": "yardhost"}}}
JS
reset; CLAUDE_REPOS_JSON="$T/repos-two.json" typed "$TR" "$(br tlater)"
hasnt "$T/helm.calls" "send " "a repo two scopes list (an umbrella first): no send — the first scope answers no fence"
has "$T/err" "the send road was not taken — scopes all, dock all list trepo" "  the fallback line says so"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1
printf '{"scopes": {"dock": {"repos": ["trepo"], "yard": "yardhost"}}}\n' > "$T/repos-norepos.json"
reset; CLAUDE_REPOS_JSON="$T/repos-norepos.json" typed "$TR" "$(br tlater)"
has "$T/helm.calls" "send " "a registry with no repos key: its scope read as the core reads it, so sent (build review round 2)"
hasnt "$T/err" "is in no scope" "  …never the fallback's 'in no scope'"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1
sed 's/"yard": "yardhost"/"yard": "laptop"/' "$CLAUDE_REPOS_JSON" > "$T/repos-here.json"
reset; CLAUDE_REPOS_JSON="$T/repos-here.json" typed "$TR" "$(br tlater)" --dry-run
hasnt "$T/out" "would lay it" "a dry run on the scope's own yard: never says it would send (helm send refuses there)"
has "$T/err" "the send road was not taken — this host is scope dock's yard" "  the fallback line, read before the send"
reset; CLAUDE_REPOS_JSON="$T/repos-here.json" typed "$TR" "$(br tlater)"
hasnt "$T/helm.calls" "send " "  and the real dispatch there: no send"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1

echo "  the queue's road: the send road, nothing enqueued"
mkdir -p "$T/qhome"; echo "$T/qhome" > "$(cfg_own wharf-runs/queue-repo)"
export DISPATCH_QUEUE_BIN="$T/queue"
reset; typed "$TR" "$(br tq)"; check "$?" "0" "a typed dispatch with a queue home: exit 0"
has "$T/helm.calls" "send $(br tq) --repo $TR --handoff --detach" "  helm send, as on the direct road"
hasnt "$T/queue.calls" "enqueue" "  the queue is never asked to put it"
reset; typed "$TR" "$(br tq)" --model gpt-5 --model-why "probe: a measured miss"
hasnt "$T/helm.calls" "send " "a vendor model typed with its reason and a queue home: no send (model-pin-why)"
has "$T/queue.calls" "probe: a measured miss" "  …the put carries the reason"
hasnt "$T/err" "--needs: no sent block" "  …and its harness need is no typed --needs"
"$B/dispatch" "$(br tq)" --repo "$TR" --cancel > /dev/null 2>&1
reset; typed "$TR" "$(br tqn)" --needs chrome
has "$T/helm.calls" "send $(br tqn) --repo $TR --handoff --detach" "the brief's own needs: passed on as --needs (pickup's road): sent, the yard reads them from the brief"
hasnt "$T/err" "no sent block carries it" "  …and no fallback line"
reset; typed "$TR" "$(br tqn)" --needs chrome,gpu
hasnt "$T/helm.calls" "send " "a need past the brief's own: no send"
has "$T/err" "the send road was not taken — --needs: no sent block carries it" "  the fallback line names --needs"
"$B/dispatch" "$(br tqn)" --repo "$TR" --cancel > /dev/null 2>&1
reset; typed "$TR" "$(br tqd)" --needs node.22,nodex22
hasnt "$T/helm.calls" "send " "a typed need a brief need's dot would match as a regex (nodex22 beside node.22): kept, so no send"
has "$T/err" "the send road was not taken — --needs: no sent block carries it" "  the fallback line names --needs"
"$B/dispatch" "$(br tqd)" --repo "$TR" --cancel > /dev/null 2>&1
reset; STUB_Q_LIST='{"entries": [{"qid": "fleet:q9", "branch": "'"$(br tq)"'", "repo": "'"$TR"'", "state": "queued"}]}' typed "$TR" "$(br tq)"
hasnt "$T/helm.calls" "send " "the queue holding the branch already: no send"
has "$T/err" "the send road was not taken — the queue may hold $(br tq) already (its next step waits in dispatch's queue (fleet:q9 queued))" "  today's road judges it, saying why"
"$B/dispatch" "$(br tq)" --repo "$TR" --cancel > /dev/null 2>&1
reset; STUB_Q_LIST='{"entries": [], "unreadable": true, "why": ["torn"]}' typed "$TR" "$(br tq)"
hasnt "$T/helm.calls" "send " "a queue that does not read: no send (it may hold the branch: queue_holds' rule)"
has "$T/err" "the queue may hold $(br tq) already (dispatch's queue does not read (torn)" "  saying so"
"$B/dispatch" "$(br tq)" --repo "$TR" --cancel > /dev/null 2>&1
reset; STUB_Q_LIST='{"entries": [{"qid": "fleet:q9", "branch": "'"$(br tq)"'", "repo": "'"$TR"'", "state": "ended"}]}' typed "$TR" "$(br tq)"
has "$T/helm.calls" "send $(br tq)" "  an ended entry of it holds nothing: sent"
echo "  … and the fallback there: the queue's entry names its ship, never this session (ships-default S3)"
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

echo "  the fallback: today's road and one stderr line"
reset; typed "$NR" "$(br tsend)"; check "$?" "0" "a scope with no yard: exit 0, scheduled here"
hasnt "$T/helm.calls" "send " "  no send"
check "$(grep -c "the send road was not taken" "$T/err")" "1" "  one stderr line …"
has "$T/err" "the send road was not taken — scope nul has no yard" "  … naming why"
has "$T/err" "the run's asks go to the owner — scope nul has no yard" "  and that its asks go to the owner, there being no yard"
hasnt <(plist_of tsend) "<key>DISPATCH_SKIPPER</key>" "  the run has no skipper: never the typing session (ships-default S3)"
hasnt <(plist_of tsend) "DISPATCH_SKIPPER_TYPED" "  nor a typed mark"
has <(plist_of tsend) "<key>DISPATCH_SHIP</key><string>$(sid nrepo "$(br tsend)")</string>" "  its ship named in the one-shot too"
"$B/dispatch" "$(br tsend)" --repo "$NR" --cancel > /dev/null 2>&1
reset; typed "$LR" "$(br tsend)"
has "$T/err" "the send road was not taken — lrepo is in no scope" "a repo in no scope: the fallback line"
"$B/dispatch" "$(br tsend)" --repo "$LR" --cancel > /dev/null 2>&1
reset; STUB_SEND_RC=2 STUB_SEND_OUT="helm send: refused: $(br tfail) holds work past its brief (x.txt): the yard starts a seed's branch only" typed "$TR" "$(br tfail)"
check "$?" "0" "helm send refusing before it lays (exit 2): today's road, exit 0"
has "$T/err" "the send road was not taken — helm send: helm send: refused: $(br tfail) holds work past its brief" "  the fallback line quotes send's refusal"
check "$(plists tfail)" "1" "  scheduled here"
"$B/dispatch" "$(br tfail)" --repo "$TR" --cancel > /dev/null 2>&1
reset; STUB_SEND_RC=5 STUB_SEND_OUT="NOT LAID on yardhost: wharf apply --yard exit 255" typed "$TR" "$(br tfail)"
has "$T/err" "the send road was not taken — helm send: NOT LAID on yardhost" "a yard that does not answer (exit 5): today's road"
"$B/dispatch" "$(br tfail)" --repo "$TR" --cancel > /dev/null 2>&1
reset; STUB_SEND_RC=1 STUB_SEND_OUT="Traceback (most recent call last):" typed "$TR" "$(br tfail)"
check "$?" "1" "helm send crashing: exit 1 …"
has "$T/err" "whether $(br tfail) was laid on yardhost cannot be told, so nothing is scheduled here" "  … saying so"
check "$(plists tfail)" "0" "  nothing scheduled beside a ship that may be laid"
reset; typed "$TR" "$(br tlater)" --at "@$(( $(date +%s) + 7200 ))"
hasnt "$T/helm.calls" "send " "--at a later time: no send"
has "$T/err" "the send road was not taken — a run --at a later time" "  the fallback line says why"
reset; typed "$TR" "$(br tlater)"
hasnt "$T/helm.calls" "send " "a one-shot of the branch pending here: no send (round 1's review: two runs of one branch)"
has "$T/err" "the send road was not taken — a one-shot of $(br tlater) is pending here" "  today's road judges the second run, saying why"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1
reset; typed "$TR" "$(br tlater)" --note "build it twice"
has "$T/err" "the send road was not taken — --note: no sent block carries it" "a flag no sent block carries: the fallback line names it"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1
reset; typed "$TR" "$(br tlater)" --on here
has "$T/err" "the send road was not taken — a typed --on or --pin" "a typed --on: the fallback line"
"$B/dispatch" "$(br tlater)" --repo "$TR" --cancel > /dev/null 2>&1

echo "  a run of the topic live here: today's road judges a second (round 2's review: the topic's own runs, never the cap's count)"
mkdir -p "$H/Library/Logs/claude-weekly/run-seed-runs"; sleep 300 & LP=$!
printf '{"pid": %s, "mode": "headless", "topic": "other", "repo": "%s"}' "$LP" "$H/projects/lrepo" > "$H/Library/Logs/claude-weekly/run-seed-runs/other.json"
reset; typed "$TR" "$(br tsend)"
has "$T/helm.calls" "send $(br tsend)" "another topic's run live here: still sent"
hasnt "$T/err" "is live here" "  and no false fallback line"
rm -f "$H/Library/Logs/claude-weekly/run-seed-runs/other.json"
printf '{"pid": %s, "mode": "headless", "topic": "tsend", "repo": "%s"}' "$LP" "$TR" > "$H/Library/Logs/claude-weekly/run-seed-runs/tsend.json"
reset; typed "$TR" "$(br tsend)"
hasnt "$T/helm.calls" "send " "a run of this topic live here: no send"
has "$T/err" "the send road was not taken — a run of tsend is live here" "  today's road, saying why"
"$B/dispatch" "$(br tsend)" --repo "$TR" --cancel > /dev/null 2>&1
rm -f "$H/Library/Logs/claude-weekly/run-seed-runs/tsend.json"; kill "$LP" 2>/dev/null; wait "$LP" 2>/dev/null

echo "  never a send: a dry run, an unattended caller, a run's own skipper"
reset; typed "$TR" "$(br tdry)" --dry-run; check "$?" "0" "a typed dry run: exit 0"
hasnt "$T/helm.calls" "send " "  nothing sent"
has "$T/out" "dry run — a typed dispatch tries the send road: helm send $(br tdry) --handoff would lay it on scope dock's yard yardhost" "  says the road it would take"
hasnt "$T/out" "DRY RUN: would fetch" "  and never also today's road's preview"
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
reset; STUB_SEND_RC=6 STUB_SEND_OUT="helm send: refused: $(br tfail) was sent already" typed "$TR" "$(br tfail)"
check "$?:$(plists tfail)" "1:0" "helm send's exit 6 (stopped once its commit may be on origin, or sent already): exit 1, nothing scheduled"
reset; typed "$TR" "$(br tsend)" --on auto
has "$T/helm.calls" "send $(br tsend)" "--on auto (a placement, no host): the send road"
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
reset; (cd "$W" && typed "$TR" "$(br tlock)"); check "$?" "0" "a typed dispatch from inside the branch's worktree: sent"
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
(cd "$W" && CLAUDE_CODE_SESSION_ID=sess-T "$B/dispatch" "$(br tlock)" --repo "$TR" --next > "$T/out" 2> "$T/err2")
cat "$T/err2" >> "$T/out"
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
reset; STUB_SEND_RC=1 typed "$TR" "$(br tlock)"
check "$(handed)" "sess-T False" "a dispatch that stopped (send crashed): the lock kept"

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

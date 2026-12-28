#!/usr/bin/env bash
# Tests for `dispatch --ship` (ship-queue, 2026-11-24): a Course doc's whole Action plan seeded and put on the fleet queue
# at once, each step waiting on the branches of the steps its after: names (bin/shipqueue.py); the carry notes a landed
# step leaves under a later step's entry, read into that step's prompt at its start; a ship step's --next scheduling
# nothing; a branch queued another way keeping its --next. The real pickup seed and the real dispatch put, on a scratch
# HOME, a bare origin and a bare queue home, a stand-in launchctl and claude; no launchd job, session or network is
# touched. Every name is synthetic.
#   bash modules/wharf-runs/tests/test_ship.sh
set -u
# Keep the cross-project scripts together. They build on one another's clones, while
# the two sections of the scheduling narrative share the same queue and shell state.
# test_shards checks the guards with parts_cover.py, as for test_queue.
PART_K=0; PART_N=1
case "${TEST_SHIP_PART:-}" in
  "") ;;
  1/1|[12]/2) PART_K=${TEST_SHIP_PART%/*}; PART_N=${TEST_SHIP_PART#*/} ;;
  *) echo "FAIL TEST_SHIP_PART must be k/n with n 1 or 2 and k no more than n, got [$TEST_SHIP_PART]"; exit 2 ;;
esac
part_on() { [ "$PART_K" = 0 ] || [ $(( ($1 - 1) % PART_N + 1 )) = "$PART_K" ]; }
unset WEEKLY_RUN REGATTA_UNATTENDED CLAUDE_UNATTENDED CLAUDECODE CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME AUTOFINISH_CALLER_UNATTENDED ASK_GH_API GH_TOKEN GITHUB_TOKEN
unset $(compgen -v | grep '^DISPATCH_')   # every DISPATCH_* a run carries (AGENTS.md: a fixed list goes stale)
unset $(compgen -v | grep '^PICKUP_')
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d /tmp/wr-ship.XXXXXX 2>/dev/null || mktemp -d) && [ -n "$T" ] && T="$(cd "$T" && pwd -P)" || { echo "FAIL: no scratch dir"; exit 1; }; trap '[ -n "${KEEP:-}" ] || rm -rf "$T"' EXIT; [ -n "${KEEP:-}" ] && echo "scratch $T"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
pin_midday   # TODAY below names branches the tools date later: no midnight between (config_fixture.sh)
fails=0
# local has(): dumps up to 30 lines of the file on failure (kept as a variant of suite.sh).
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -30; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if [ ! -f "$1" ]; then echo "  FAIL $3: no file $1 to read"; fails=$((fails+1)); elif grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -30; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/u"; HL="$T/u/Library"; mkdir -p "$HL/LaunchAgents" "$T/u/.claude/projects" "$T/u/.claude/sessions"
export ACCOUNTS_FILE="$T/no-accounts.json" CLAUDE_REPOS_JSON="$T/no-repos.json"
# a moved HOME drops the global git identity (AGENTS.md: a suite that moves HOME and commits)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
[ "\$1" = bootstrap ] && [ -n "\${LC_SLOW_BOOT:-}" ] && sleep 1
[ "\$1" = bootstrap ] && [ -n "\${LC_FAIL_BOOT:-}" ] && exit 1
[ "\$1" = bootstrap ] && [ "\$(grep -c '^bootstrap ' "$T/calls")" -le "\${LC_FAIL_FIRST:-0}" ] && exit 1
[ "\$1" = print ] && [ -n "\${LC_UNLOADED:-}" ] && exit 113
[ "\$1" = bootout ] && case "\${LC_FIRE_OUT:-}" in */"\${2##*/}".plist) rm -f "\$LC_FIRE_OUT";; esac
if [ "\$1" = bootout ] && [ -n "\${LC_SLOW_OUT:-}" ]; then (sleep 1; rm -f "$T/loaded.\${2##*/}") > /dev/null 2>&1 & exit 0; fi
[ "\$1" = bootstrap ] && [ -n "\${LC_SLOW_OUT:-}" ] && [ -f "$T/loaded.\$(basename "\$3" .plist)" ] && exit 5
[ "\$1" = bootstrap ] && : > "$T/loaded.\$(basename "\$3" .plist)"
if [ "\$1" = bootout ]; then [ -n "\${LC_FAIL_OUT:-}" ] && exit 1; rm -f "$T/loaded.\${2##*/}"; fi
[ "\$1" = print ] && case "\$2" in */*dispatch-ship.*) [ -f "$T/loaded.\${2##*/}" ] || exit 113;; esac
exit 0
EOF
cat > "$T/claude" <<EOF
#!/bin/sh
printf '%s\n' "\$*" >> "$T/claude.calls"; env | grep '^DISPATCH_SHIP_' >> "$T/claude.env"; echo ok
EOF
chmod +x "$T/launchctl" "$T/claude"
export DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_CLAUDE="$T/claude" DISPATCH_DEFAULT_ON= DISPATCH_HOST=laptop
export PICKUP_HOST=laptop PICKUP_SSH=/usr/bin/false PICKUP_PRS="$T/prs.json" PICKUP_VSCODE_WINDOW=1 PICKUP_VSCODE_CLI="$T/no-code"
export CLAUDE_CODE_ENTRYPOINT=cli LANDED_NO_GH=1
echo '[]' > "$PICKUP_PRS"
TODAY=$(date +%F)
R="$T/u/projects/shiprepo"; mkdir -p "$(dirname "$R")"
git init -q --bare "$T/origin.git"
git clone -q "$T/origin.git" "$R" 2>/dev/null
OTHER="$T/other"
doc() {   # the Course doc: S2 and S3 after S1, S4 after both, S5 done, S6 superseded; a second doc's held steps
  mkdir -p "$R/docs" "$R/.claude"
  echo '{"checkpoint": true, "main": "main"}' > "$R/.claude/workflow.json"
  printf -- '# Test repository\n' > "$R/AGENTS.md"
  cat > "$R/docs/fork-2026-11-20.md" <<'MD'
# Fork — a ship with a fork and a join (design, 2026-11-20)

Status: building — 0 of 0 decisions answered · action plan: 1 of 6 steps done

## Action plan — the steps, in order, with their status

- **S1 — the base** — the table · session `sr-worker` | project `shiprepo` | — · after: — · lines: 300 · status: not started
  - a part
- **S2 — the left** — reads the table · session `worker` | project `shiprepo` | — · after: S1 · lines: 300 · status: not started
- **S3 — the right** — writes the table · session `sr-worker` | project `shiprepo` | — · after: S1 · lines: 300 · status: not started
- **S4 — the join** — both · session `sr-worker` | project `shiprepo` | — · after: S2, S3 · lines: 300 · status: not started
- **S5 — the old one** — built · session `worker` | project `shiprepo` | — · after: — · lines: 100 · status: done 2026-11-20 claude/laptop/2026-11-20-fork-s5
- **S6 — the dropped one** — gone · session `worker` | project `shiprepo` | — · after: S5 · lines: 100 · status: superseded by S4
MD
  cat > "$R/docs/held-2026-11-21.md" <<'MD'
# Held — steps that stay off the queue (design, 2026-11-21)

Status: building — 0 of 1 decisions answered · action plan: 0 of 5 steps done

## Decisions

- **D1 — Which way** — (a question).
  - A — one
  - B — two

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Action plan — the steps, in order, with their status

- **S1 — hands** — a person's · human (the owner's hands) · after: — · lines: 0 · status: not started
- **S2 — after hands** — waits · session `worker` | project `shiprepo` | — · after: S1 · lines: 400 · status: not started
- **S3 — after the question** — waits · session `worker` | project `shiprepo` | — · after: D1 · lines: 400 · status: not started
- **S4 — elsewhere** — another repo's · session `worker` | project `otherrepo` | — · after: — · lines: 400 · status: not started
- **S5 — free** — runs · session `worker` | project `shiprepo` | — · after: fork S5 · lines: 400 · status: not started
- **S6 — hands beside** — a person's part · session `worker` | project `shiprepo` | human (the owner's hands) · after: — · lines: 0 · status: not started
- **S7 — no hands** — none · session `worker` | project `shiprepo` | human (no) · after: — · lines: 400 · status: not started
- **S8 — a project's** — elsewhere · project `otherrepo` · after: — · lines: 400 · status: not started
MD
  cat > "$R/docs/chain-2026-11-22.md" <<'MD'
# Chain — three in a row (design, 2026-11-22)

## Suggested order

- **S2 — the middle** — a mention before the plan, never its entry

## Action plan — the steps, in order, with their status

- **S1 — first** — a · session `worker` | project `shiprepo` | — · after: — · lines: 400 · status: not started
- **S2 — second** — b · session `worker` | project `shiprepo` | — · after: S1 · lines: 400 · status: not started
  - carry: from S1: the real entry's note
- **S3 — third** — c · session `worker` | project `shiprepo` | — · after: S2 · lines: 400 · status: not started

```
- **S2 — fenced** — a template
  - carry: from S9: never read
```
MD
  cat > "$R/docs/allheld-2026-11-23.md" <<'MD'
# All held — nothing a run may start (design, 2026-11-23)

## Decisions

- **D1 — Which** — (a question).
  - A — one
  - B — two

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Action plan — the steps, in order, with their status

- **S1 — hands** — a person's · human (the owner's hands) · after: — · lines: 0 · status: not started
- **S2 — after the question** — waits · session `worker` | project `shiprepo` | — · after: D1 · lines: 100 · status: not started
MD
  (cd "$R" && echo x > f && git add -A && git commit -qm init && git push -q origin main)
}
doc
git clone -q "$T/origin.git" "$OTHER" 2>/dev/null
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
QGIT=(git --git-dir="$T/queue.git")
cat > "$T/qget.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
print(" ".join(json.dumps(d.get(k)) if isinstance(d.get(k), (list, dict)) else str(d.get(k)) for k in sys.argv[1:]))
PY
qget() { local k=$1; shift; "${QGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
afters() { qget "shiprepo--$1" after | python3 -c 'import json,sys; t=sys.stdin.read().strip(); print(" ".join(sorted(a["branch"].rsplit("-",1)[-1] for a in json.loads(t))) if t and t != "None" else "-")'; }
nq() { "${QGIT[@]}" ls-tree --name-only refs/regatta/queue queue/ 2>/dev/null | grep -c '^queue/shiprepo--' ; }
S="$B/shipqueue.py"
BRP="claude/laptop/$TODAY"

if part_on 2; then
echo "the plan: --dry-run reads the doc on origin/main and writes nothing"
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2> "$T/err"; check "$?" "0" "dispatch --ship --dry-run exits 0"
has "$T/out" "ship docs/fork-2026-11-20.md in shiprepo, as origin/main reads it" "  the header names the doc, the repo and origin/main"
has "$T/out" "branch $BRP-fork-s1" "  S1 seeds as <slug>-s1"
has "$T/out" "waits on: $BRP-fork-s1 (S1)" "  S2 and S3 wait on S1's branch"
has "$T/out" "waits on: $BRP-fork-s2 (S2), $BRP-fork-s3 (S3)" "  S4 waits on both (the join)"
has "$T/out" "S5   done" "  a done step is skipped"
has "$T/out" "S6   done" "  a superseded one too"
has "$T/out" "would seed and queue 4, queue 0; 0 queued or live already, 2 done, 0 held" "  four to seed and queue"
check "$(git -C "$R" for-each-ref --format=x refs/heads/claude | wc -l | tr -d ' ')" "0" "  no branch made"
check "$(nq)" "0" "  nothing queued"
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --next > /dev/null 2> "$T/err"; check "$?" "2" "--ship with another flag: refused"
has "$T/err" "--ship takes a Course doc, --repo DIR and --dry-run alone" "  saying what it takes"
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --skipper --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "--ship with --skipper (typed-send's flag): refused"
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --person --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "--ship with --person: refused, never dropped silently (the build review's round 1)"
"$B/dispatch" --ship docs/none-2026-11-20.md --repo "$R" --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "a doc origin/main lacks: refused"
has "$T/err" "is not on origin/main" "  saying each step's run reads it there"
(cd "$R" && "$B/dispatch" --ship docs/fork-2026-11-20.md --dry-run > "$T/out2" 2>&1); check "$?" "0" "with no --repo, the doc's own repo"
has "$T/out2" "in shiprepo" "  named"

echo "the held: a human step, an unanswered D, another project, and what waits on them; another doc's done step"
"$B/dispatch" --ship docs/held-2026-11-21.md --repo "$R" --dry-run > "$T/out" 2>&1
has "$T/out" "(a human step)" "a human step is held"
has "$T/out" "(waits on S1, held)" "  and the step after it"
has "$T/out" "(waits on D1, not answered)" "a step after an unanswered D is held"
has "$T/out" "(project otherrepo has no clone in the projects folder)" "another project's step is held, its reason named"
has "$T/out" "(project otherrepo, not a session's build)" "a project step (no session builds it) is held"
has "$T/out" "would seed and queue 2, queue 0; 0 queued or live already, 0 done, 6 held" "  a step after another doc's done step queues (fork S5)"
"$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" > "$T/out" 2>&1; check "$?" "0" "every open step held: the ship exits 0"
check "$(tail -n 1 "$T/out" | grep -c 'THIS SESSION IS WAITING FOR YOU — nothing of docs/allheld-2026-11-23.md is queued, every open step is held: S1 (a human step); S2 (waits on D1, not answered)')" "1" \
  "  and ends on the owner's line, naming each held step, never \"queued\""
check "$(nq)" "0" "  nothing queued"
cat > "$T/dispatch-torn" <<'EOF'
#!/bin/sh
echo '{"entries": [], "unreadable": true, "why": ["store x: torn"], "bad_stores": [{"store": "x", "why": "torn"}]}'
EOF
chmod +x "$T/dispatch-torn"
python3 "$S" queue docs/fork-2026-11-20.md --repo "$R" --dry-run --dispatch "$T/dispatch-torn" > "$T/out" 2> "$T/err"; check "$?" "2" "a queue that did not read: refused, never read as empty"
has "$T/err" "the queue did not read" "  saying so"
python3 "$S" queue docs/fork-2026-11-20.md --repo "$R" --json --dispatch "$T/dispatch-torn" > "$T/out" 2> "$T/err"; check "$?" "2" "--json without --dry-run: refused (the fourth landing review)"
has "$T/err" "--json prints the plan only" "  saying so"
check "$(wc -c < "$T/out" | tr -d ' ')" "0" "  before it reads or prints anything"
"$B/dispatch" --ship docs/held-2026-11-21.md --repo "$R" --dry-run > "$T/out" 2>&1
python3 - "$T/out" > "$T/s6" <<'PY'
import sys
t = open(sys.argv[1]).read().split("\n  S")
print([x for x in t if x.startswith("6 ")][0])
print([x for x in t if x.startswith("7 ")][0])
PY
has "$T/s6" "6   held" "a step whose who carries | human (…) is held (keel's step_human_part)"
has "$T/s6" "7   seed+queue" "  and one whose part says human (no) is not"
check "$(python3 - "$B/shipqueue.py" "$B/../../keel/bin/keel" <<'PY'
import re, sys
a = re.search(r'HUMAN_PART = re.compile\((r".*?")\)', open(sys.argv[1]).read()).group(1)
b = re.search(r're.search\((r"\\\|\\s\*human.*?"), who\)', open(sys.argv[2]).read()).group(1)
print(a == b)
PY
)" "True" "  shipqueue's HUMAN_PART is keel's rule, word for word"

echo "a branch of the step's topic that names no step of this doc is not the step's"
git -C "$R" checkout -q -b claude/elsewhere/2026-11-01-fork-s2 main
mkdir -p "$R/docs/handoff"; printf '# x\nTask: a hand-named job\n' > "$R/docs/handoff/2026-11-01-fork-s2.md"; echo w > "$R/w"
git -C "$R" add -A; git -C "$R" commit -qm "work"; git -C "$R" checkout -q main
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2>&1
has "$T/out" "branch $BRP-fork-s2" "  S2 still plans its own seed"
hasnt "$T/out" "elsewhere" "  and never names the other branch"
git -C "$R" branch -q -D claude/elsewhere/2026-11-01-fork-s2

echo "ship-steps S1: hand-started step found by its commits, backup folding, ambiguity hold and fail-closed"
# a branch of another topic whose brief names no step, but whose commit subject says `(fork S2)`: S2's, never seeded again
git -C "$R" checkout -q -b claude/elsewhere/2026-11-01-hand main
mkdir -p "$R/docs/handoff"; printf '# x\nTask: started by hand\n' > "$R/docs/handoff/2026-11-01-hand.md"; echo h > "$R/h"
git -C "$R" add -A; git -C "$R" commit -qm "left: the table read (fork S2)"
check "$(git -C "$R" ls-tree --name-only HEAD docs/handoff/)" "docs/handoff/2026-11-01-hand.md" "  (its brief, naming no step, is committed)"
# a second hand-started branch whose commit body says `Build S3 of <doc>:` (the real hand-started shape)
git -C "$R" checkout -q -b claude/elsewhere/2026-11-01-buildmsg main
mkdir -p "$R/docs/handoff"; printf '# y\nTask: started by hand\n' > "$R/docs/handoff/2026-11-01-buildmsg.md"; echo b3 > "$R/b3"
git -C "$R" add -A; git -C "$R" commit -qm "$(printf 'right: custom topic\n\nBuild S3 of docs/fork-2026-11-20.md: a new module')"
git -C "$R" checkout -q main
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "hand-started steps' dry run exits 0"
has "$T/out" "branch claude/elsewhere/2026-11-01-hand" "  S2 is the branch whose commit subject names it"
has "$T/out" "branch claude/elsewhere/2026-11-01-buildmsg" "  S3 is the branch whose commit body says Build S3 of <doc>:"
hasnt "$T/out" "branch $BRP-fork-s2" "  plans no seed of S2"
hasnt "$T/out" "branch $BRP-fork-s3" "  nor of S3"
has "$T/out" "waits on: claude/elsewhere/2026-11-01-hand (S2), claude/elsewhere/2026-11-01-buildmsg (S3)" "  S4 waits on both"
has "$T/out" "would seed and queue 2, queue 0; 2 queued or live already" "  two to seed, S2 and S3 live"
git -C "$R" branch -q -D claude/elsewhere/2026-11-01-buildmsg
# backup copies (single and stacked: -stale-<sha>, -local-pre-reset-2, -raw, -raw-local-pre-reset) fold to the owning branch
git -C "$R" branch -q claude/elsewhere/2026-11-01-hand-stale-abc1234 claude/elsewhere/2026-11-01-hand
git -C "$R" branch -q claude/elsewhere/2026-11-01-hand-local-pre-reset-2 claude/elsewhere/2026-11-01-hand
git -C "$R" branch -q claude/elsewhere/2026-11-01-hand-raw claude/elsewhere/2026-11-01-hand
git -C "$R" branch -q claude/elsewhere/2026-11-01-hand-raw-local-pre-reset claude/elsewhere/2026-11-01-hand
git -C "$R" checkout -q claude/elsewhere/2026-11-01-hand; echo h2 > "$R/h2"; git -C "$R" add -A; git -C "$R" commit -qm "more work"
git -C "$R" checkout -q main
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "backup copies (including stacked) beside hand branch: exits 0"
has "$T/out" "branch claude/elsewhere/2026-11-01-hand" "  S2 is still the owning branch"
hasnt "$T/out" "hand-stale-abc1234" "  never the -stale backup's name"
hasnt "$T/out" "hand-local-pre-reset-2" "  nor -local-pre-reset-2's"
hasnt "$T/out" "hand-raw" "  nor -raw / stacked -raw-local-pre-reset"
hasnt "$T/out" "each name S2" "  never falsely held as ambiguous"
# a second branch forked directly off hand (sharing the exact naming commit SHA): --contains credits BOTH branches, so S2 is held
git -C "$R" checkout -q -b claude/elsewhere/2026-11-02-hand-fork claude/elsewhere/2026-11-01-hand-stale-abc1234
echo hf > "$R/hf"; git -C "$R" add -A; git -C "$R" commit -qm "forked follow-up"
git -C "$R" checkout -q main
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "shared naming commit on two branches: dry run exits 0"
has "$T/out" "branches claude/elsewhere/2026-11-01-hand, claude/elsewhere/2026-11-02-hand-fork each name S2" "  S2 held, naming both branches"
hasnt "$T/out" "branch $BRP-fork-s2" "  never seeded"
has "$T/out" "waits on S2, held" "  S4 held after ambiguous S2"
# an own-topic branch whose naming evidence lives only on a -stale-<sha> backup settles ambiguity too
git -C "$R" checkout -q -b claude/elsewhere/2026-11-03-fork-s2 main
mkdir -p "$R/docs/handoff"; printf '# ot\nSteps: S2 of docs/fork-2026-11-20.md\n' > "$R/docs/handoff/2026-11-03-fork-s2.md"
echo ot > "$R/ot"; git -C "$R" add -A; git -C "$R" commit -qm "own topic (fork S2)"
git -C "$R" branch -q claude/elsewhere/2026-11-03-fork-s2-stale-def5678 claude/elsewhere/2026-11-03-fork-s2
git -C "$R" rm -q docs/handoff/2026-11-03-fork-s2.md; git -C "$R" reset -q --soft main
git -C "$R" commit -qm "own topic curated work"
git -C "$R" checkout -q main
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "curated own-topic branch with -stale backup alongside two elsewhere branches: exits 0"
has "$T/out" "branch claude/elsewhere/2026-11-03-fork-s2" "  own-topic branch settles S2 via its -stale backup"
hasnt "$T/out" "each name S2" "  no false ambiguity hold"
git -C "$R" branch -q -D claude/elsewhere/2026-11-03-fork-s2 claude/elsewhere/2026-11-03-fork-s2-stale-def5678
# a doc status line naming a curated branch whose naming commit lives only on -stale-<sha> settles ambiguity too
git -C "$R" checkout -q claude/elsewhere/2026-11-01-hand
git -C "$R" reset -q --soft main; git -C "$R" commit -qm "left: curated implementation"
git -C "$R" checkout -q main
git -C "$R" branch -q -D claude/elsewhere/2026-11-01-hand-raw claude/elsewhere/2026-11-01-hand-raw-local-pre-reset
git -C "$OTHER" fetch -q origin; git -C "$OTHER" checkout -q -B main origin/main
python3 - "$OTHER/docs/fork-2026-11-20.md" <<'PY'
import sys
p = sys.argv[1]
out = [l.replace("status: not started", "status: wip claude/elsewhere/2026-11-01-hand") if l.startswith("- **S2 ") else l
       for l in open(p).read().splitlines(True)]
open(p, "w").writelines(out)
PY
git -C "$OTHER" commit -qam "stamp S2 wip"; git -C "$OTHER" push -q origin main
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "status-named curated branch (evidence on -stale backup) with two elsewhere branches: exits 0"
has "$T/out" "branch claude/elsewhere/2026-11-01-hand" "  status-named curated branch settles S2"
hasnt "$T/out" "each name S2" "  no false ambiguity hold when status names the live branch"
git -C "$OTHER" checkout -q HEAD~1 -- docs/fork-2026-11-20.md && git -C "$OTHER" commit -qm "restore S2" && git -C "$OTHER" push -q origin main
# non-matching mentions (revert subject, negated build, seed mention) and orphaned single/stacked backups do not hijack S2
git -C "$R" branch -q claude/elsewhere/2026-11-01-hand-raw claude/elsewhere/2026-11-01-hand-stale-abc1234
git -C "$R" branch -q claude/elsewhere/2026-11-01-hand-raw-local-pre-reset claude/elsewhere/2026-11-01-hand-stale-abc1234
git -C "$R" branch -q -D claude/elsewhere/2026-11-01-hand claude/elsewhere/2026-11-01-hand-local-pre-reset-2 claude/elsewhere/2026-11-02-hand-fork
git -C "$R" checkout -q -b claude/elsewhere/2026-11-01-noise main
echo n > "$R/n"; git -C "$R" add -A
git -C "$R" commit -qm "$(printf 'Revert "left: build S2 of docs/fork-2026-11-20.md: a new module"\n\ndo not build S2 of docs/fork-2026-11-20.md\nRouted-By: pickup seed (docs/fork-2026-11-20.md)')"
git -C "$R" checkout -q main
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "orphaned single/stacked backups and non-matching commits: exits 0"
has "$T/out" "branch $BRP-fork-s2" "  S2 plans its own seed (orphaned backups and noise ignored)"
hasnt "$T/out" "2026-11-01-hand" "  orphaned backups (including stacked -raw-local-pre-reset) never named"
hasnt "$T/out" "2026-11-01-noise" "  non-matching commit never hijacks S2"
git -C "$R" branch -q -D claude/elsewhere/2026-11-01-hand-stale-abc1234 claude/elsewhere/2026-11-01-hand-raw claude/elsewhere/2026-11-01-hand-raw-local-pre-reset claude/elsewhere/2026-11-01-noise
# unit checks: msg_steps reverts/fences/indents/multi-step/path/punctuation, _docs_in_text prose/fences, fail-closed, orphaned backup skip
check "$(python3 - "$B" "$R" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
rel = "docs/fork-2026-11-20.md"
a = sorted(q.msg_steps("mod: two steps (fork S2, S3)", rel))
b = sorted(q.msg_steps("mod: work\n\nBuilds s2, s3 of /work/docs/fork-2026-11-20.md:", rel))
q_ok = sorted(q.msg_steps("Seed: x\n\n> Build S3 of docs/fork-2026-11-20.md\n", rel))
st_p = sorted(q.msg_steps("work\n\nSteps: S3 of docs/fork-2026-11-20.md:\n", rel))
negs = [
    'Revert "mod: one (fork S2)"\n\nnever build S2 of docs/fork-2026-11-20.md',
    'Revert "right: build S3 of docs/fork-2026-11-20.md: a new module"',
    'Revert "run keel step docs/fork-2026-11-20.md S3 done"',
    "docs: example\n\n```\nBuild S3 of docs/fork-2026-11-20.md\n```\n",
    "docs: example\n\n    Build S3 of docs/fork-2026-11-20.md\n",
    "docs: example\n\n```\nSteps: S3 of docs/fork-2026-11-20.md\n```\n",
    "docs: example\n\n~~~\nSteps: S3 of docs/fork-2026-11-20.md\n~~~\n",
    "docs: example\n\n```\nkeel step docs/fork-2026-11-20.md S3 done\n```\n",
]
c = [sorted(q.msg_steps(m, rel)) for m in negs]
docs_neg = [sorted(q._docs_in_text(m)) for m in negs[-4:] + ["Build S2 of the fork plan", "Steps: S2 of the plan\n"]]
r = Path(sys.argv[2])
refs = q.branch_refs(r)
bad_ref = bad_base = bad_brief_strict = "ok"
try:
    q.messages_naming(r, dict(refs, **{"claude/no/such": (0, "here")}), rel, "main")
except q.Stop:
    bad_ref = "stop"
try:
    q.messages_naming(r, dict(refs, **{"claude/x/2026-11-01-a": (0, "here")}), rel, "no-such-main")
except q.Stop:
    bad_base = "stop"
try:
    q._branch_names_other_doc(r, "claude/no/2026-12-01-x", rel, None, ["refs/heads/no-such-ref-xyz"], strict=True)
except q.Stop:
    bad_brief_strict = "stop"
bad_brief_soft = q._branch_names_other_doc(r, "claude/no/2026-12-01-x", rel, None, ["refs/heads/no-such-ref-xyz"], strict=False)
orph_m = q.messages_naming(r, {"claude/no/2026-12-01-gone-raw": (100, "here")}, rel, "main")
orph_b = q.briefs_naming(r, {"claude/no/2026-12-01-gone-raw": (100, "here")}, rel)
print(a, b, q_ok, st_p, all(x == [] for x in c), all(x == [] for x in docs_neg), bad_ref, bad_base, bad_brief_strict, bad_brief_soft, orph_m == {}, orph_b == {})
PY
)" "['S2', 'S3'] ['S2', 'S3'] ['S3'] ['S3'] True True stop stop stop True True True" "  msg_steps/docs_in_text fences/prose/punctuation, fail-closed and orphaned backup skip"
# cross-doc isolation (same slug, older dated doc) and stale local ref filtering in messages_naming
CD="$T/s1-cross"; mkdir -p "$CD"
git init -q --bare "$CD/o.git" && git clone -q "$CD/o.git" "$CD/r" 2>/dev/null && mkdir -p "$CD/r/docs"
printf '%s\n' "# Old Fork" "" "## Action plan" "" \
  '- **S2 — old** — a · session `worker` | project `r` | — · after: — · lines: 400 · status: not started' \
  > "$CD/r/docs/fork-2026-10-01.md"
( cd "$CD/r" && git add -A && git commit -qm "init old fork" && git push -q origin HEAD:main \
  && git checkout -q -b claude/h/2026-10-02-old-left && mkdir -p docs/handoff \
  && printf '# old\nShip: docs/fork-2026-10-01.md S2\n' > docs/handoff/2026-10-02-old-left.md \
  && echo old > old.txt && git add -A && git commit -qm "old left: table (fork S2)" \
  && git push -q origin claude/h/2026-10-02-old-left && git checkout -q main \
  && echo old > old.txt \
  && printf '%s\n' "# New Fork" "" "## Action plan" "" \
       '- **S2 — new** — a · session `worker` | project `r` | — · after: — · lines: 400 · status: not started' \
       '- **S3 — next** — b · session `worker` | project `r` | — · after: S2 · lines: 400 · status: not started' \
       > docs/fork-2026-11-20.md \
  && git add -A && git commit -qm "land old + add new fork" && git push -q origin HEAD:main \
  && git checkout -q -b claude/h/2026-11-21-old-late main && mkdir -p docs/handoff \
  && printf '# late\nShip: docs/fork-2026-10-01.md S2\n' > docs/handoff/2026-11-21-old-late.md \
  && echo late > late.txt && git add -A && git commit -qm "old late: table (fork S2)" \
  && git checkout -q main )
printf '#!/bin/sh\necho "{\\"entries\\": []}"\n' > "$CD/dq"; chmod +x "$CD/dq"
python3 "$S" queue docs/fork-2026-11-20.md --repo "$CD/r" --dry-run --dispatch "$CD/dq" > "$T/out" 2>&1; check "$?" "0" "same-slug older doc isolation: dry run exits 0"
has "$T/out" "S2   seed+queue" "  new fork S2 plans its own seed (not done from rebase-merged older fork)"
hasnt "$T/out" "2026-10-02-old-left" "  older same-slug branch ignored"
hasnt "$T/out" "2026-11-21-old-late" "  same-slug branch whose brief names older doc ignored too"
has "$T/out" "S3   seed+queue" "  S3 still waits on new S2 seed"
# stale local ref after origin reset does not bleed into for-each-ref --contains attribution, and prose `Build S2 of the fork plan` does not trigger cross-doc rejection
( cd "$CD/r" \
  && git checkout -q -b claude/h/2026-12-01-stale main && echo s1 > s1.txt && git add -A \
  && GIT_AUTHOR_DATE="1700000100 +0000" GIT_COMMITTER_DATE="1700000100 +0000" git commit -qm "left: table (fork S2)" \
  && git checkout -q -b claude/h/2026-12-02-live claude/h/2026-12-01-stale && echo s2 > s2.txt && git add -A \
  && GIT_AUTHOR_DATE="1700000200 +0000" GIT_COMMITTER_DATE="1700000200 +0000" git commit -qm "$(printf 'live follow-up\n\nBuild S2 of the fork plan')" \
  && git push -q origin claude/h/2026-12-02-live \
  && git checkout -q -b tmp-reset main && echo u > u.txt && git add -A \
  && GIT_AUTHOR_DATE="1700000200 +0000" GIT_COMMITTER_DATE="1700000200 +0000" git commit -qm "unrelated reset" \
  && git push -q origin tmp-reset:claude/h/2026-12-01-stale && git fetch -q origin \
  && git checkout -q main && git branch -q -D tmp-reset )
python3 "$S" queue docs/fork-2026-11-20.md --repo "$CD/r" --dry-run --dispatch "$CD/dq" > "$T/out" 2>&1; check "$?" "0" "stale local ref after origin reset and prose Build S2 of the fork plan: dry run exits 0"
has "$T/out" "branch claude/h/2026-12-02-live" "  S2 resolves uniquely to live branch despite prose Build S2 of the fork plan"
hasnt "$T/out" "2026-12-01-stale" "  stale local ref does not bleed into attribution"
hasnt "$T/out" "each name S2" "  no false ambiguity hold from superseded local ref"

# the landing review's round 1: both copies of a branch read, another slug's doc no bar, a commit made before the doc
# reached its branch, and a next step's seed stacked on a hand branch's naming commit credited with its own steps only
FX="$T/s1-fix"; mkdir -p "$FX"
git init -q --bare "$FX/o.git" && git clone -q "$FX/o.git" "$FX/r" 2>/dev/null
( cd "$FX/r" && echo pre > pre.txt && git add -A && git commit -qm "pre: before the doc" && git branch -q pre-doc \
  && mkdir -p docs && cp "$CD/r/docs/fork-2026-11-20.md" docs/ && git add -A && git commit -qm "add the fork doc" \
  && git push -q origin HEAD:main \
  && git checkout -q -b claude/h/2026-12-01-fork-s2 main && mkdir -p docs/handoff \
  && printf '# s2\nShip: docs/fork-2026-11-20.md S2\n' > docs/handoff/2026-12-01-fork-s2.md && git add -A \
  && GIT_AUTHOR_DATE="1700000100 +0000" GIT_COMMITTER_DATE="1700000100 +0000" git commit -qm "Seed: fork-s2" \
  && git checkout -q -b tmp-cur main && echo cur > cur.txt && git add -A \
  && GIT_AUTHOR_DATE="1700000200 +0000" GIT_COMMITTER_DATE="1700000200 +0000" git commit -qm "wharf: the left reads the table" \
  && git push -q origin tmp-cur:claude/h/2026-12-01-fork-s2 \
  && git checkout -q -b claude/h/2026-12-01-fork-s3 main && echo o > o.txt && git add -A \
  && git commit -qm "$(printf 'helm: the probe\n\nBuild S1 of docs/other-2026-11-01.md: the probe')" \
  && echo r > r.txt && git add -A && git commit -qm "wharf: the right writes (fork S3)" \
  && git checkout -q -b claude/h/2026-12-01-fork-s4 pre-doc && echo j > j.txt && git add -A \
  && git commit -qm "wharf: the join (fork S4)" \
  && git checkout -q -b claude/h/2026-12-01-hand main && echo t > t.txt && git add -A \
  && git commit -qm "wharf: the table (fork S1)" \
  && git checkout -q -b claude/h/2026-12-02-beside-x && mkdir -p docs/handoff \
  && printf '# beside\nSteps: S3 of docs/fork-2026-11-20.md\n' > docs/handoff/2026-12-02-beside-x.md && git add -A \
  && git commit -qm "Seed: beside-x" \
  && git checkout -q main && git branch -q -D tmp-cur pre-doc && git fetch -q origin )
check "$(python3 - "$B" "$FX/r" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
r, rel = Path(sys.argv[2]), "docs/fork-2026-11-20.md"
refs = q.branch_refs(r)
both = q.names_step(r, "claude/h/2026-12-01-fork-s2", "fork-s2", rel, "S2", main="main", refs=refs)
slug = q.names_step(r, "claude/h/2026-12-01-fork-s3", "fork-s3", rel, "S3", main="main", refs=refs)
pre = q.names_step(r, "claude/h/2026-12-01-fork-s4", "fork-s4", rel, "S4", main="main", refs=refs)
found = q.messages_naming(r, refs, rel, "main")
print(refs["claude/h/2026-12-01-fork-s2"][1], both, slug, pre, sorted(n for _, n in found.get("S1", [])))
PY
)" "origin True True True ['claude/h/2026-12-01-hand']" "  the older local copy's brief, another slug's doc, a pre-doc commit, a stacked seed (round 1)"

echo "local main behind origin's doc: the seeds base on origin/main, never refused"
git -C "$OTHER" fetch -q origin; git -C "$OTHER" checkout -q -B main origin/main
printf '\n<!-- revised -->\n' >> "$OTHER/docs/fork-2026-11-20.md"; git -C "$OTHER" commit -qam "revise the doc"; git -C "$OTHER" push -q origin main
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2>&1
hasnt "$T/out" "not origin/main's" "  the dry run warns of no lag: nothing reads local main"

echo "a failed seed holds every step after it, two levels down too"
cat > "$T/pickup-fail" <<EOF
#!/bin/sh
case " \$* " in *" chain-s1 "*) echo "pickup: refused (a stand-in)" >&2; exit 1;; esac
exec "$B/pickup" "\$@"
EOF
chmod +x "$T/pickup-fail"
python3 "$S" queue docs/chain-2026-11-22.md --repo "$R" --pickup "$T/pickup-fail" --dispatch "$B/dispatch" > "$T/out" 2> "$T/err"; check "$?" "1" "the ship exits 1"
has "$T/err" "S1: pickup seed failed — pickup: refused (a stand-in)" "  naming the seed's refusal, its own words"
check "$(git -C "$R" for-each-ref --format=x 'refs/heads/claude/*/*-chain-s*' | wc -l | tr -d ' ')" "0" "  S2 and S3 never seeded"
check "$(nq)" "0" "  nothing queued"
printf '# chain two\nTask: the second\nSteps: S2 of docs/chain-2026-11-22.md\nShip: docs/chain-2026-11-22.md S2\n' > "$T/c2.md"
"$B/pickup" seed chain-s2 --file "$T/c2.md" --repo "$R" --no-start --no-blueprint > /dev/null 2>&1
check "$(git -C "$R" for-each-ref --format=x 'refs/heads/claude/*/*-chain-s2' | wc -l | tr -d ' ')" "1" "  (S2 seeded beforehand, no entry)"
python3 "$S" queue docs/chain-2026-11-22.md --repo "$R" --pickup "$T/pickup-fail" --dispatch "$B/dispatch" > "$T/out" 2> "$T/err"; check "$?" "1" "S1's seed fails again"
has "$T/err" "S2: not queued — waits on S1, held: its seed failed" "  S2's seed is held, never put waiting on a branch that never was"
check "$(nq)" "0" "  nothing queued"
cat > "$T/dispatch-refuse" <<EOF
#!/bin/sh
case " \$* " in *"-chain-s1 "*) echo "dispatch: refused (a stand-in)" >&2; exit 2;; esac
exec "$B/dispatch" "\$@"
EOF
chmod +x "$T/dispatch-refuse"
python3 "$S" queue docs/chain-2026-11-22.md --repo "$R" --dispatch "$T/dispatch-refuse" > "$T/out" 2> "$T/err"; check "$?" "1" "S1's put refused"
has "$T/err" "S2: not queued — waits on S1, held: its put was refused" "  S2 names its predecessor's own reason, never a failed seed (round 5)"
check "$(nq)" "0" "  nothing queued"
git -C "$R" branch -q -D "$BRP-chain-s1"
git -C "$R" push -q origin --delete "$BRP-chain-s1" 2>/dev/null || true
git -C "$R" branch -q -D "$BRP-chain-s2"

echo "a seed whose brief waits on a gone predecessor: its After: line made the plan's before it is put (round 5)"
printf '# chain two\nTask: the second\nSteps: S2 of docs/chain-2026-11-22.md\nShip: docs/chain-2026-11-22.md S2\nAfter: claude/laptop/2099-01-01-chain-s1\n' > "$T/c2a.md"
"$B/pickup" seed chain-s2 --file "$T/c2a.md" --repo "$R" --no-start --no-blueprint --no-route > /dev/null 2>&1
# a recording dispatch: the puts are read from its calls, so no entry is made, claimed or cancelled (a claim here
# reached the real launcher through dispatch-queue cancel's bootout: check's sentinel, round 5's check)
printf '#!/bin/sh\ncase " $* " in *" --queue "*) exec "%s" "$@";; esac\necho "$*" >> "%s/rec.calls"\n' "$B/dispatch" "$T" > "$T/dispatch-rec"
chmod +x "$T/dispatch-rec"; : > "$T/rec.calls"
python3 "$S" queue docs/chain-2026-11-22.md --repo "$R" --dispatch "$T/dispatch-rec" > "$T/out" 2> "$T/err"
has "$T/out" "S2 briefed $BRP-chain-s2: After: $BRP-chain-s1" "  S2's brief refreshed, said"
NB=$(git -C "$R" ls-tree -r --name-only "$BRP-chain-s2" -- docs/handoff | grep -- '-chain-s2\.md$' | sort | tail -1)
git -C "$R" show "$BRP-chain-s2:$NB" > "$T/c2a.now"
has "$T/c2a.now" "After: $BRP-chain-s1" "  its newest brief waits on S1's new branch"
hasnt "$T/c2a.now" "2099-01-01-chain-s1" "  never on the gone one"
has "$T/rec.calls" "$BRP-chain-s2 --repo $R --after $BRP-chain-s1" "  and is put waiting on it"
check "$(nq)" "0" "  (no entry made)"
for s in 1 2 3; do git -C "$R" branch -q -D "$BRP-chain-s$s" 2>/dev/null; git -C "$R" push -q origin --delete "$BRP-chain-s$s" 2>/dev/null; done
# origin holds the refreshed brief already: pickup's "already on … as written" is agreement, never a failed refresh
"$B/pickup" seed chain-s2 --file "$T/c2a.md" --repo "$R" --no-start --no-blueprint --no-route > /dev/null 2>&1
printf '#!/bin/sh\ncase "$1" in brief) echo "pickup: %s is already on it as written — nothing to brief" >&2; exit 1;; esac\nexec "%s" "$@"\n' \
  "$BRP-chain-s2" "$B/pickup" > "$T/pickup-same"; chmod +x "$T/pickup-same"; : > "$T/rec.calls"
python3 "$S" queue docs/chain-2026-11-22.md --repo "$R" --pickup "$T/pickup-same" --dispatch "$T/dispatch-rec" > "$T/out" 2> "$T/err"
check "$?" "0" "  a brief origin holds as written already: the ship goes on (round 5's second review)"
hasnt "$T/err" "could not be refreshed" "  never read as a failed refresh"
has "$T/rec.calls" "$BRP-chain-s2 --repo $R --after $BRP-chain-s1" "  and S2 is put"
for s in 1 2 3; do git -C "$R" branch -q -D "$BRP-chain-s$s" 2>/dev/null; git -C "$R" push -q origin --delete "$BRP-chain-s$s" 2>/dev/null; done
echo "one branch whose brief names two steps is the first step's: the second puts nothing (round 5's second review)"
printf '# both\nTask: S1 and S2 by hand\nSteps: S1, S2 of docs/chain-2026-11-22.md\n' > "$T/c12.md"
"$B/pickup" seed chain-both --file "$T/c12.md" --repo "$R" --no-start --no-blueprint --no-route > /dev/null 2>&1
: > "$T/rec.calls"
python3 "$S" queue docs/chain-2026-11-22.md --repo "$R" --dispatch "$T/dispatch-rec" > "$T/out" 2> "$T/err"; check "$?" "0" "  the ship exits 0"
has "$T/out" "(built on S1's branch)" "  S2 named as built on S1's branch"
check "$(grep -c -- "--after $BRP-chain-both" "$T/rec.calls")" "1" "  only S3 waits on it, never the branch on itself"
check "$(grep -c "^$BRP-chain-both " "$T/rec.calls")" "1" "  and the branch is put once"
for s in s3; do git -C "$R" branch -q -D "$BRP-chain-$s" 2>/dev/null; git -C "$R" push -q origin --delete "$BRP-chain-$s" 2>/dev/null; done
# that branch's put refused: S2, built on it, is held too, and S3 waits on nothing never queued (the build review's round 1)
printf '#!/bin/sh
case " $* " in *" --queue "*) exec "%s" "$@";; *"-chain-both "*) echo "dispatch: refused (a stand-in)" >&2; exit 2;; esac
echo "$*" >> "%s/rec.calls"
' "$B/dispatch" "$T" > "$T/dispatch-refboth"
chmod +x "$T/dispatch-refboth"; : > "$T/rec.calls"
python3 "$S" queue docs/chain-2026-11-22.md --repo "$R" --dispatch "$T/dispatch-refboth" > "$T/out" 2> "$T/err"; check "$?" "1" "  its put refused: the ship stops short"
check "$(grep -c -- "--after $BRP-chain-both" "$T/rec.calls")" "0" "  S3 is never put waiting on the refused branch"
hasnt "$T/out" "S3 seeded" "  nor seeded: it waits on S2, held with the branch it is built on"
check "$(git -C "$R" for-each-ref --format=x 'refs/heads/claude/*/*-chain-s3' | wc -l | tr -d ' ')" "0" "  (no S3 branch made)"
for s in both s3; do git -C "$R" branch -q -D "$BRP-chain-$s" 2>/dev/null; git -C "$R" push -q origin --delete "$BRP-chain-$s" 2>/dev/null; done

echo "the ship: four seeds, four entries, each with its after"
# typed, in a scope with a yard: its puts never take typed-send's road (sent to the yard, or this session every
# step's skipper), the landing review after typed-send's rebase
echo '{"repos": {"shiprepo": {}}, "scopes": {"shipscope": {"repos": ["shiprepo"], "yard": "yardhost"}}}' > "$T/yard-repos.json"
printf '#!/bin/sh\necho "helm $*" >> "%s/helm.calls"; echo "laid (stand-in)"; exit 0\n' "$T" > "$T/helm"; chmod +x "$T/helm"
CLAUDE_CODE_SESSION_ID=typed-ship CLAUDE_REPOS_JSON="$T/yard-repos.json" DISPATCH_HELM="$T/helm" \
  "$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" > "$T/out" 2> "$T/err"; check "$?" "0" "dispatch --ship exits 0"
check "$(cat "$T/helm.calls" 2>/dev/null | wc -l | tr -d ' ')" "0" "  typed, with a yard: nothing sent or paged through helm"
check "$(qget shiprepo--fork-s1 env | grep -c typed-ship)" "0" "  and the typed session is no step's skipper"
has "$T/out" "S1 seeded $BRP-fork-s1" "  S1 seeded (pickup seed's road)"
has "$T/out" "S4 queued $BRP-fork-s4" "  S4 queued"
check "$(tail -n 1 "$T/out" | grep -c 'THIS SESSION IS WAITING FOR SOMETHING — the ship docs/fork-2026-11-20.md is queued')" "1" "  its last line, a closing line of its kind"
check "$(git -C "$R" show "$BRP-fork-s1:docs/fork-2026-11-20.md" | grep -c 'revised')" "1" "  the seed holds origin's doc, local main behind it"
check "$(git -C "$R" diff --quiet "origin/main" "$BRP-fork-s1" -- docs/fork-2026-11-20.md; echo $?)" "0" "  and no seed writes the doc (no Routed: line)"
git -C "$R" merge -q --ff-only origin/main
check "$(nq)" "4" "  four entries on the queue"
check "$(afters fork-s1)" "-" "  S1 waits on nothing"
check "$(afters fork-s2)" "s1" "  S2 after S1"
check "$(afters fork-s3)" "s1" "  S3 after S1"
check "$(afters fork-s4)" "s2 s3" "  S4 after S2 and S3 (the join)"
git -C "$R" show "$BRP-fork-s4:docs/handoff/$TODAY-fork-s4.md" > "$T/brief"
has "$T/brief" "Steps: S4 of docs/fork-2026-11-20.md" "the brief's Steps: line, which /finish and keel landing read"
has "$T/brief" "Ship: docs/fork-2026-11-20.md S4" "  its Ship: line"
has "$T/brief" "After: $BRP-fork-s2, $BRP-fork-s3" "  its After: line"
has "$T/brief" "Tier: sr-worker" "  the step's tier"
hasnt "$T/brief" "writes the table" "  and none of the step's text: it points at the doc"
echo "a ship step's tier is its doc's as the step's worktree reads it at fire (the fourth landing review)"
mkdir -p "$T/fired/docs"
python3 -c 'import sys; t = open(sys.argv[1]).read(); print(t.replace("**S4 — the join** — both · session `sr-worker`", "**S4 — the join** — both · session `principal-worker`"), end="")' \
  "$R/docs/fork-2026-11-20.md" > "$T/fired/docs/fork-2026-11-20.md"
check "$(grep -c 'session `principal-worker`' "$T/fired/docs/fork-2026-11-20.md")" "1" "  (the fixture: S4 raised to principal-worker in the worktree's doc)"
python3 "$S" fired "$T/fired" "$T/brief" > "$T/fired.out"; check "$?" "0" "shipqueue fired exits 0"
has "$T/fired.out" "Tier: principal-worker" "  the tier the doc now gives"
hasnt "$T/fired.out" "Tier: sr-worker" "  never the one copied at ship time"
has "$T/fired.out" "Ship: docs/fork-2026-11-20.md S4" "  the rest of the brief as written"
python3 "$S" fired "$R" "$T/brief" > "$T/fired.out"; check "$?" "0" "  a doc unchanged since the ship"
has "$T/fired.out" "Tier: sr-worker" "  keeps the brief's tier"
python3 "$S" fired "$T/fired" "$T/no-such-brief.md" > /dev/null 2>&1; check "$?" "3" "  a brief that does not read: exit 3, the brief as written decides"
# the build review's round 1: a brief's own principal line is a floor, as review-gate reads it; the line rewritten is
# the one blueprintlib reads; an absolute Ship: doc is read in this worktree
sed 's/^Tier: sr-worker$/Tier: principal-worker/' "$T/brief" > "$T/brief-pw"
python3 "$S" fired "$R" "$T/brief-pw" > "$T/fired.out"; check "$?" "0" "  a brief at principal-worker, the doc at sr-worker"
has "$T/fired.out" "Tier: principal-worker" "  keeps principal-worker: the doc never lowers a principal line"
hasnt "$T/fired.out" "Tier: sr-worker" "  (no sr-worker line)"
python3 -c 'import sys; t = open(sys.argv[1]).read().replace("Tier: sr-worker\n", ""); print("**Tier:** sr-worker\n" + t, end="")' "$T/brief" > "$T/brief-bold"
python3 "$S" fired "$T/fired" "$T/brief-bold" > "$T/fired.out"
check "$(grep -ci '^\**tier' "$T/fired.out")" "1" "  a bold Tier: line is the one rewritten, never a second line beside it"
has "$T/fired.out" "Tier: principal-worker" "  to the doc's principal-worker"
sed "s|^Ship: docs/|Ship: /elsewhere/checkouts/old/docs/|" "$T/brief" > "$T/brief-abs"
has "$T/brief-abs" "Ship: /elsewhere/checkouts/old/docs/fork-2026-11-20.md S4" "  (the fixture: an absolute Ship: path)"
python3 "$S" fired "$T/fired" "$T/brief-abs" > "$T/fired.out"
has "$T/fired.out" "Tier: principal-worker" "  an absolute Ship: path reads the worktree's doc"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q; print(q.project_of("`sr-worker` touches the project config | project `regatta` | —"), q.project_of("`worker` | —") or "-")' "$B")" "regatta -" \
  "project_of reads keel's | project column, never the word in the tier's prose"
check "$(grep -c 'shipqueue.py" fired "$wt" "$brief"' "$B/dispatch")" "1" "dispatch's fire feeds tier_run the fired brief"
check "$(python3 "$S" step "$T/brief")" "docs/fork-2026-11-20.md S4" "shipqueue step reads the Ship: line"
check "$(git -C "$R" ls-remote origin "refs/heads/$BRP-fork-s3" | wc -l | tr -d ' ')" "1" "the seeds are on origin"
echo "a second host's seed of a queued step is refused at its put, never a one-shot (the fix round, logbook #1323)"
printf '# fork one, again\nTask: S1 seeded on a second host at once\nSteps: S1 of docs/fork-2026-11-20.md\nShip: docs/fork-2026-11-20.md S1\n' > "$T/race.md"
# (made by hand: pickup refuses a topic this clone sees open, while the other host's clone had not fetched it yet)
RACE="claude/otherhost/$TODAY-fork-s1"
git -C "$R" checkout -q -b "$RACE" origin/main; mkdir -p "$R/docs/handoff"; cp "$T/race.md" "$R/docs/handoff/$TODAY-fork-s1.md"
git -C "$R" add docs/handoff; git -C "$R" commit -qm "Seed: fork-s1"; git -C "$R" checkout -q main
git -C "$R" push -q origin "$RACE" 2>/dev/null
check "$(git -C "$R" for-each-ref --format=x "refs/heads/$RACE" | wc -l | tr -d ' ')" "1" "  (the fixture: a second seed of S1, another host's branch)"
c0=$(cat "$T/calls" 2>/dev/null | wc -l | tr -d ' ')
"$B/dispatch" "$RACE" --repo "$R" --queue-only > "$T/race.out" 2> "$T/race.err"; check "$?" "2" "  dispatch --queue-only: refused, exit 2"
has "$T/race.err" "clash with $BRP-fork-s1" "  the queue's clash named"
check "$(tail -n 1 "$T/race.err" | grep -c "refused, not queued — the entry fleet:shiprepo--fork-s1 is another branch.s (clash with $BRP-fork-s1) — and --queue-only schedules no one-shot")" "1" "  its last line says it, with the clash (shipqueue's FAILED reads it)"
hasnt "$T/race.err" "scheduling it as before, a one-shot" "  never the one-shot road"
check "$(cat "$T/calls" 2>/dev/null | wc -l | tr -d ' ')" "$c0" "  no launchd job written"
check "$(nq)" "4" "  still four entries, S1's its own branch's"
check "$(qget shiprepo--fork-s1 branch)" "$BRP-fork-s1" "  (S1's entry untouched)"
check "$(grep -c -- '"--queue-only"' "$S")" "1" "shipqueue's put passes --queue-only"
# a host with no queue home: --queue-only refuses too, never a one-shot
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.aside"
"$B/dispatch" "$RACE" --repo "$R" --queue-only > /dev/null 2> "$T/race.err"; check "$?" "2" "  no queue home here: --queue-only refused, exit 2"
check "$(tail -n 1 "$T/race.err" | grep -c 'this host has no queue home (wharf-runs/queue-repo), and --queue-only schedules no one-shot')" "1" "  saying so"
check "$(cat "$T/calls" 2>/dev/null | wc -l | tr -d ' ')" "$c0" "  no launchd job written"
mv "$T/queue-repo.aside" "$(cfg_own wharf-runs/queue-repo)"
# an entry that holds no step (a done job of the topic's first branch) is never the step's branch (the fix round's review)
check "$(python3 - "$B" "$R" "$BRP-fork-s1" "$RACE" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
r, first, race = Path(sys.argv[2]), sys.argv[3], sys.argv[4]
real = q.queue_entries
def branch_of(state, **more):
    q.queue_entries = lambda *a, **k: [dict({"topic": "fork-s1", "branch": first, "state": state, "repo": str(r)}, **more)]
    try:
        return q.by(q.plan(r, "docs/fork-2026-11-20.md", Path(sys.argv[1]) / "dispatch", fetch=False)[1], "S1")["branch"]
    finally:
        q.queue_entries = real
print(branch_of("queued") == first, branch_of("done", job_id="j-1") == race, branch_of("ended") == race,
      branch_of("ended", job_id="j-1", kind="finish") == race, branch_of("ended", job_id="j-1", outcome="cancelled") == race)
# the build review's round 2: a relayed or parked ledger job holds the key against another branch's put (busy parked)
print(branch_of("relayed", job_id="j-1") == first, branch_of("parked", job_id="j-1", park={"code": "land"}) == first)
PY
)" "True True True True True
True True" "  a done job or a tombstone of the first branch frees the key: the newer seed stands; a relayed or parked job holds it"
check "$(python3 - "$B" "$R" "$BRP" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
r, brp = Path(sys.argv[2]), sys.argv[3]
real = q.queue_entries
def s3(**e):
    q.queue_entries = lambda *a, **k: [dict({"topic": "fork-s3", "branch": brp + "-fork-s3", "job_id": "j-3", "repo": str(r)}, **e)]
    try:
        return q.by(q.plan(r, "docs/fork-2026-11-20.md", Path(sys.argv[1]) / "dispatch", fetch=False)[1], "S3")["state"]
    finally:
        q.queue_entries = real
print(s3(state="queued"), s3(state="done"), s3(state="ended", outcome="cancelled"))
PY
)" "queued put put" "  a cancelled job of a step's branch queues nothing: the step reads as its doc and branch say (round 2's review)"
check "$(python3 - "$B" <<'PY'
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import shipqueue as q
real = subprocess.run
def slow(*a, **k):
    raise subprocess.TimeoutExpired(a[0], 600)
subprocess.run = slow
r, failed = {"id": "S3", "branch": "claude/h/2026-12-05-x-s3", "waits": []}, []
try:
    q.put_row(q.Path("/nonexistent"), r, q.Path("/bin/true"), failed)
finally:
    subprocess.run = real
print(r["state"], "did not answer" in (failed[0] if failed else ""))
PY
)" "held True" "  a put that does not answer holds its row, said in FAILED, never a traceback (round 2's review)"
check "$(grep -c 'is a step of a queued ship' "$B/pickup")" "1" "  pickup reads next-guard's could-not-tell refusal as the queue's hold"
DISPATCH_DEFAULT_ON=peerhost "$B/dispatch" "$RACE" --repo "$R" --queue-only > /dev/null 2> "$T/race.err"; check "$?" "2" "  a default peer with a queue home: --queue-only stays on the queue road"
has "$T/race.err" "clash with $BRP-fork-s1" "  where the clash refuses it, never an ssh one-shot on the peer"
"$B/dispatch" "$RACE" --repo "$R" --queue-only --on peerhost > /dev/null 2> "$T/race.err"; check "$?" "2" "  --queue-only with a typed peer: refused"
has "$T/race.err" "--queue-only takes no --on or --pin of a peer" "  saying why"
# the default berth road (DISPATCH_DEFAULT_ON auto) stays under --queue-only: the put prefers the scope's first berth
# (--prefer-berth, berth-first-claims), never this host's claim at once (the fix round's build review, round 3)
cat > "$T/dq-spy.py" <<'PY'
import os, runpy, sys
with open(os.environ["QARGS"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
sys.argv[0] = os.environ["QREAL"]
runpy.run_path(os.environ["QREAL"], run_name="__main__")
PY
: > "$T/qargs"
DISPATCH_QUEUE_BIN="$T/dq-spy.py" QARGS="$T/qargs" QREAL="$B/dispatch-queue" DISPATCH_DEFAULT_ON=auto "$B/dispatch" "$RACE" --repo "$R" --queue-only > /dev/null 2> "$T/race.err"
check "$?" "2" "  --queue-only on the default auto road: the clash still refuses it"
check "$(grep '^enqueue ' "$T/qargs" | grep -c -- '--prefer-berth')" "1" "  its enqueue passes --prefer-berth"
: > "$T/qargs"
DISPATCH_QUEUE_BIN="$T/dq-spy.py" QARGS="$T/qargs" QREAL="$B/dispatch-queue" DISPATCH_DEFAULT_ON=peerhost "$B/dispatch" "$RACE" --repo "$R" --queue-only > /dev/null 2> "$T/race.err"
check "$(grep -c '^enqueue ' "$T/qargs")" "1" "  a named default peer: enqueued here, the peer's ssh road skipped"
check "$(grep '^enqueue ' "$T/qargs" | grep -c -- '--prefer-berth')" "0" "  (no berth preference: only auto's road picks one)"
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.aside"
DISPATCH_DEFAULT_ON=peerhost "$B/dispatch" "$RACE" --repo "$R" --queue-only > /dev/null 2> "$T/race.err"; check "$?" "2" "  no queue home and a default peer: --queue-only refused before the peer road"
check "$(tail -n 1 "$T/race.err" | grep -c 'this host has no queue home')" "1" "  saying so"
# --ship there: refused before any seed is pushed, never seeds left on origin with no entry (the fix round's build review)
o0=$(git -C "$R" ls-remote origin 'refs/heads/claude/*' | wc -l | tr -d ' ')
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" > /dev/null 2> "$T/race.err"; check "$?" "2" "  --ship with no queue home: refused, exit 2"
has "$T/race.err" "--ship is refused, nothing seeded — this host has no queue home" "  saying so"
check "$(git -C "$R" ls-remote origin 'refs/heads/claude/*' | wc -l | tr -d ' ')" "$o0" "  no branch pushed to origin"
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > /dev/null 2>&1; check "$?" "0" "  its dry run still prints the plan"
mv "$T/queue-repo.aside" "$(cfg_own wharf-runs/queue-repo)"
# the losing host's re-run reads the step as queued on the entry's branch, never its own newer seed put again
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/race.plan" 2>&1; check "$?" "0" "  a re-run of the losing host's --ship exits 0"
has "$T/race.plan" "would seed and queue 0, queue 0; 4 queued or live already" "  every step queued, nothing to put"
hasnt "$T/race.plan" "$RACE" "  its own seed of S1 never the step's branch"
git -C "$R" branch -q -D "$RACE"; git -C "$R" push -q origin --delete "$RACE" 2>/dev/null
git -C "$R" update-ref -d "refs/remotes/origin/$RACE" 2>/dev/null || true

echo "a ship step whose predecessor landed part done is refused at fire (the landing review of 2026-12-04, pick A)"
python3 "$S" waits "$R" "$T/brief" > "$T/waits.out"; check "$?" "0" "shipqueue waits: S4's after: steps landed, not stamped yet, read finished"
mkdir -p "$T/waits/docs"; git -C "$T/waits" init -q
sed 's/^\(- \*\*S2 — the left\*\*.*\)status: not started$/\1status: wip 2026-11-21 claude\/laptop\/2026-11-21-fork-s2 — half of it/' \
  "$R/docs/fork-2026-11-20.md" > "$T/waits/docs/fork-2026-11-20.md"
check "$(grep -c 'status: wip' "$T/waits/docs/fork-2026-11-20.md")" "1" "  (the fixture: S2 stamped wip in the worktree's doc)"
python3 "$S" waits "$T/waits" "$T/brief" > "$T/waits.out"; check "$?" "6" "  S2 stamped wip: exit 6, never a crash's 1"
has "$T/waits.out" "S2 (wip)" "  naming the unfinished step and its status"
hasnt "$T/waits.out" "S3" "  never the finished one"
# --ref: a vendor step whose start merge was left to run-vendor judges main's doc, not its worktree's older copy
cp "$R/docs/fork-2026-11-20.md" "$T/waits/fork.keep"; cp "$T/waits/docs/fork-2026-11-20.md" "$R/docs/fork-2026-11-20.md"
python3 "$S" waits "$R" "$T/brief" > /dev/null 2>&1; check "$?" "6" "  the worktree's copy stamped wip: refused"
python3 "$S" waits "$R" "$T/brief" --ref HEAD > "$T/waits.out" 2>&1; check "$?" "0" "  --ref HEAD: the committed doc judged, S2 not stamped"
python3 "$S" waits "$R" "$T/brief" --ref no-such-ref > /dev/null 2>&1; check "$?" "3" "  a ref that holds no doc: exit 3, not refused"
cp "$T/waits/fork.keep" "$R/docs/fork-2026-11-20.md"
python3 "$S" waits "$T/waits" "$T/no-such-brief.md" > /dev/null 2>&1; check "$?" "3" "  a brief that does not read: exit 3, not refused"
check "$(grep -c 'shipqueue.py" waits "$wt" "$brief"' "$B/dispatch")" "1" "dispatch's fire asks shipqueue waits"
printf 'print("[]")\n' > "$T/keelstub.py"
SHIP_KEEL="$T/keelstub.py" python3 "$S" waits "$T/waits" "$T/brief" > "$T/waits.out" 2>/dev/null; check "$?" "1" "  a crashed read exits 1 (round 2's probe: keel parse not a dict)"
check "$(grep -c '"$wrc" = 6' "$B/dispatch")" "1" "  dispatch refuses only on 6, so a crash runs, said in the log"
sed 's/^\(- \*\*S4 — the join\*\*.*\)after: S2, S3/\1after: entry S2, S3/' "$T/waits/docs/fork-2026-11-20.md" > "$T/waits/docs/f.tmp" && mv "$T/waits/docs/f.tmp" "$T/waits/docs/fork-2026-11-20.md"
check "$(grep -c 'after: entry S2, S3' "$T/waits/docs/fork-2026-11-20.md")" "1" "  (the fixture: S4 after: entry S2)"
python3 "$S" waits "$T/waits" "$T/brief" > "$T/waits.out"; check "$?" "0" "  an entry-qualified after: is a set entry's step, plan()'s to judge: not refused"
echo "a ship step stamped done or superseded on origin's main since --ship queued it is refused at fire (the fix round's build review)"
W2="$T/waits2"; mkdir -p "$W2/docs"; git -C "$W2" init -q
main_says() {   # main's copy of the doc with S4's status set to $1; the worktree's copy is $2's file
  sed "s/^\(- \*\*S4 — the join\*\*.*\)status: not started\$/\1status: $1/" "$R/docs/fork-2026-11-20.md" > "$W2/docs/fork-2026-11-20.md"
  git -C "$W2" add docs; git -C "$W2" commit -qm "main: S4 $1"; git -C "$W2" update-ref refs/remotes/origin/main HEAD
  cp "$2" "$W2/docs/fork-2026-11-20.md"
}
main_says "superseded — folded into S9" "$R/docs/fork-2026-11-20.md"
check "$(git -C "$W2" show origin/main:docs/fork-2026-11-20.md | grep -c 'status: superseded — folded into S9')" "1" "  (the fixture: S4 superseded in main's copy)"
python3 "$S" waits "$W2" "$T/brief" > "$T/waits.out"; check "$?" "7" "  superseded on origin's main, not in the worktree: exit 7"
check "$(cat "$T/waits.out")" "S4 (superseded)" "  naming the step and its stamp"
main_says "done 2026-12-05 claude\/h\/2026-12-05-other-s4 — built elsewhere" "$R/docs/fork-2026-11-20.md"
python3 "$S" waits "$W2" "$T/brief" > "$T/waits.out"; check "$?" "7" "  done on origin's main (built on another branch): exit 7"
sed 's/^\(- \*\*S4 — the join\*\*.*\)status: not started$/\1status: done 2026-12-05 claude\/h\/2026-12-05-fork-s4 — this branch/' "$R/docs/fork-2026-11-20.md" > "$T/s4-own-done.md"
main_says "not started" "$T/s4-own-done.md"
check "$(grep -c 'status: done 2026-12-05 claude/h/2026-12-05-fork-s4' "$W2/docs/fork-2026-11-20.md")" "1" "  (the fixture: S4 done only in the worktree's copy)"
python3 "$S" waits "$W2" "$T/brief" > "$T/waits.out"; check "$?" "0" "  stamped done only in the worktree (the branch's own stamp, a fix round): not refused"
check "$(grep -c '"$wrc" = 7' "$B/dispatch")" "1" "  dispatch's fire refuses on 7, for good"

echo "a step's branch origin lacks is pushed once before its put; a failed push holds it (the landing review of 2026-12-04, pick A)"
git -C "$R" branch -q claude/h/2026-11-23-pushme main
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q; f = []; print(q.ensure_pushed(q.Path(sys.argv[2]), {"id": "S9", "branch": "claude/h/2026-11-23-pushme"}, f), len(f))' "$B" "$R" 2>/dev/null | tail -1)" "True 0" \
  "ensure_pushed pushes a local-only branch"
check "$(git -C "$R" ls-remote origin refs/heads/claude/h/2026-11-23-pushme | wc -l | tr -d ' ')" "1" "  it is on origin"
git -C "$R" push -q origin --delete claude/h/2026-11-23-pushme 2>/dev/null || true
git -C "$R" branch -q -D claude/h/2026-11-23-pushme
git -C "$R" update-ref -d refs/remotes/origin/claude/h/2026-11-23-pushme 2>/dev/null || true
git clone -q "$T/origin.git" "$T/nopush" 2>/dev/null
git -C "$T/nopush" branch -q claude/h/2026-11-23-nopush
git -C "$T/nopush" remote set-url origin "$T/no-such-origin.git"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q; f = []; print(q.ensure_pushed(q.Path(sys.argv[2]), {"id": "S9", "branch": "claude/h/2026-11-23-nopush"}, f)); print(f[0] if f else "")' "$B" "$T/nopush" 2>/dev/null | head -1)" "False" \
  "  a push that fails: False"
has <(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q; f = []; q.ensure_pushed(q.Path(sys.argv[2]), {"id": "S9", "branch": "claude/h/2026-11-23-nopush"}, f); print(f[0] if f else "")' "$B" "$T/nopush" 2>/dev/null) \
  "S9: claude/h/2026-11-23-nopush is not on origin and could not be pushed" "  said in FAILED"

echo "a re-run queues nothing new"
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" > "$T/out" 2>&1; check "$?" "0" "a second dispatch --ship exits 0"
has "$T/out" "seed and queue 0, queue 0; 4 queued or live already, 2 done, 0 held" "  nothing to seed or queue"
check "$(nq)" "4" "  still four entries"
check "$(git -C "$R" for-each-ref --format=x refs/heads/claude | wc -l | tr -d ' ')" "4" "  still four branches"
# a seed whose entry is gone (a first run cut short) is put again, never seeded twice
python3 "$B/dispatch-queue" cancel --repo "$R" --branch "$BRP-fork-s3" > /dev/null 2>&1
check "$(nq)" "3" "  (S3's entry dropped)"
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2>&1
has "$T/out" "S3   queue" "  the dry run says S3's seed is queued again"
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" > "$T/out" 2>&1
check "$(nq)" "4" "  and puts it: four entries again"
check "$(afters fork-s3)" "s1" "  its after read from its brief again"
check "$(git -C "$R" for-each-ref --format=x refs/heads/claude | wc -l | tr -d ' ')" "4" "  no second branch"
# an unattended re-run (a step's run, its note's --ship) never puts it again: the owner's cancel looks the same
python3 "$B/dispatch-queue" cancel --repo "$R" --branch "$BRP-fork-s3" > /dev/null 2>&1
REGATTA_UNATTENDED=dispatch "$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" > "$T/out" 2>&1
has "$T/out" "no queue entry: run \`dispatch --ship docs/fork-2026-11-20.md\` attended to put it again" "  an unattended re-run holds a seed with no entry, said"
check "$(nq)" "3" "  and puts nothing back"
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" > /dev/null 2>&1; check "$(nq)" "4" "  an attended re-run puts it again"
# a run that pushed work from another host, its entry gone: the local seed ref here says nothing of it
python3 "$B/dispatch-queue" cancel --repo "$R" --branch "$BRP-fork-s3" > /dev/null 2>&1
git -C "$OTHER" fetch -q origin; git -C "$OTHER" checkout -q -B "$BRP-fork-s3" "origin/$BRP-fork-s3"
echo r > "$OTHER/right"; git -C "$OTHER" add -A; git -C "$OTHER" commit -qm "S3: the right"; git -C "$OTHER" push -q origin "$BRP-fork-s3"
git -C "$OTHER" checkout -q --detach
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --dry-run > "$T/out" 2>&1
has "$T/out" "S3   live" "a step whose run pushed work elsewhere reads live, never queued again"
has "$T/out" "seed and queue 0, queue 0" "  nothing to queue"

echo "the carry note: S1 lands with a note under S2's entry, and S2's run is told it at its start"
git -C "$OTHER" fetch -q origin; git -C "$OTHER" checkout -q -B "$BRP-fork-s1" "origin/$BRP-fork-s1"
python3 - "$OTHER/docs/fork-2026-11-20.md" <<'PY'
import sys
p = sys.argv[1]; t = open(p).read()
t = t.replace("- **S2 — the left** — reads the table · session `worker` | project `shiprepo` | — · after: S1 · lines: 300 · status: not started\n",
              "- **S2 — the left** — reads the table · session `worker` | project `shiprepo` | — · after: S1 · lines: 300 · status: not started\n"
              "  - carry: from S1: the table lives in lib/table.py,\n    not in bin/\n  - a part of S2's own\n")
t = t.replace("· status: not started\n  - a part\n", "· status: done 2026-11-21 claude/laptop/x\n  - a part\n", 1)
open(p, "w").write(t)
PY
mkdir -p "$OTHER/docs/fork-2026-11-20/carry"; printf 'the index is\nby name\n' > "$OTHER/docs/fork-2026-11-20/carry/S2-from-S1.md"
echo table > "$OTHER/table"; git -C "$OTHER" rm -q "docs/handoff/$TODAY-fork-s1.md"; git -C "$OTHER" add -A; git -C "$OTHER" commit -qm "S1: the table"
git -C "$OTHER" push -q origin "$BRP-fork-s1"
git -C "$OTHER" checkout -q -B main origin/main   # landed as GitHub's rebase-merge leaves it: new shas on main
GIT_COMMITTER_DATE="@$(( $(date +%s) + 60 )) +0000" git -C "$OTHER" cherry-pick "origin/main..$BRP-fork-s1" > /dev/null; git -C "$OTHER" push -q origin main
git -C "$R" fetch -q origin
check "$(python3 "$B/landed.py" judge "$R" "$BRP-fork-s1" >/dev/null; echo $?)" "0" "  S1 landed (landed.py)"
# a seed whose fire stopped after dispatch's --after merge of origin/main is still a seed: put again, never read live
MG=$(git -C "$R" commit-tree -p "$BRP-fork-s4" -p origin/main -m "Merge origin/main: S1 landed (dispatch --after)" "origin/main^{tree}")
git -C "$R" branch -q -f probe-s4 "$MG"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q; from pathlib import Path; print(q.seed_only(Path(sys.argv[2]), "probe-s4", "main"))' "$B" "$R")" "True" "  a seed past dispatch's --after merge is still only a seed"
git -C "$R" branch -q -D probe-s4
mkdir -p "$T/dm/docs/fork-2026-11-20/carry"; git -C "$OTHER" show origin/main:docs/fork-2026-11-20.md > "$T/dm/docs/fork-2026-11-20.md"
git -C "$OTHER" show origin/main:docs/fork-2026-11-20/carry/S2-from-S1.md > "$T/dm/docs/fork-2026-11-20/carry/S2-from-S1.md"
python3 "$S" carry "$T/dm/docs/fork-2026-11-20.md" S2 > "$T/carry"
check "$(sed -n 1p "$T/carry")" "from S1: the table lives in lib/table.py, not in bin/" "shipqueue carry reads S2's sub-bullet, its continuation folded in"
check "$(sed -n 2p "$T/carry")" "from S1: the index is by name" "  and the carry file S1 wrote for it"
check "$(python3 "$S" carry "$T/dm/docs/fork-2026-11-20.md" S3)" "" "  S3 has none"
git -C "$R" show main:docs/chain-2026-11-22.md > "$T/chain.md"
check "$(python3 "$S" carry "$T/chain.md" S2)" "from S1: the real entry's note" "  a mention before the Action plan and a fenced template are never the entry"
# S2's run fired here (a launchd label, no queue home for this call): after_merge brings origin/main in, then the prompt
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.off"
DISPATCH_LOG="$T/fire.log" DISPATCH_LABEL=org.example.claude.dispatch.shiprepo.fork-s2 "$B/dispatch" "$BRP-fork-s2" --repo "$R" --headless > "$T/fire" 2>&1
[ -s "$T/claude.calls" ] || { echo "  (the fired run said:)"; cat "$T/fire" "$T/fire.log" 2>/dev/null | tail -15 | sed "s/^/         | /"; }
has "$T/claude.calls" "This branch builds S2 of docs/fork-2026-11-20.md, a step of a ship queued whole" "the fired run's prompt names its step and its doc"
has "$T/claude.calls" "- from S1: the table lives in lib/table.py, not in bin/" "  and quotes the carry note S1 landed"
has "$T/claude.calls" "- from S1: the index is by name" "  and the carry file"
has "$T/claude.calls" "Quote each one in your record" "  asking it to quote it"
has "$T/claude.calls" "never run dispatch --next for one" "  and never to --next"
has "$T/claude.calls" "docs/fork-2026-11-20/carry/<that step>-from-S2.md" "  and where to leave its own: a file per later step"
has "$T/claude.calls" "run \`dispatch --ship docs/fork-2026-11-20.md\` once more" "  and to queue what was held then"
has "$T/claude.env" "DISPATCH_SHIP_DOC=docs/fork-2026-11-20.md S2 $BRP-fork-s2" "the session carries its ship marker, its branch named"
has "$T/claude.env" "DISPATCH_SHIP_NOTE=This branch builds S2" "  and the vendor road's note"
python3 "$S" note "$R" "$T/brief" --vendor > "$T/vnote"; check "$?" "0" "shipqueue note --vendor"
hasnt "$T/vnote" "once more" "  the vendor's note asks no re-run of --ship"
mkdir -p "$T/u8/docs/fork-2026-11-20/carry"; cp "$R/docs/fork-2026-11-20.md" "$T/u8/docs/"
printf 'caf\351 is a byte\n' > "$T/u8/docs/fork-2026-11-20/carry/S2-from-S1.md"
# --ref: a vendor step whose conflict with main is left to run-vendor reads main's carry files, not its older folder
NR="$T/noteref"; mkdir -p "$NR/docs/fork-2026-11-20/carry"; git -C "$NR" init -q; cp "$R/docs/fork-2026-11-20.md" "$NR/docs/"
nsid=$(python3 "$S" step "$T/brief" | sed -n 's/.* \(S[0-9][0-9]*\).*/\1/p' | head -1)
echo "main's word for it" > "$NR/docs/fork-2026-11-20/carry/$nsid-from-S2.md"
echo "only main has this" > "$NR/docs/fork-2026-11-20/carry/$nsid-from-S3.md"
git -C "$NR" add -A; git -C "$NR" commit -qm main; rm "$NR/docs/fork-2026-11-20/carry/$nsid-from-S3.md"
echo "the branch's older word" > "$NR/docs/fork-2026-11-20/carry/$nsid-from-S2.md"
python3 "$S" note "$NR" "$T/brief" --vendor --ref HEAD > "$T/refnote" 2>&1
has "$T/refnote" "from S3: only main has this" "note --ref: a carry file only that commit holds is read"
has "$T/refnote" "from S2: main's word for it" "  its copy wins over the worktree's"
has "$T/refnote" "origin's main is merged into it before your first turn" "  and the note says main is merged before the first turn"
hasnt "$T/refnote" "dispatch merged origin's main in before this start" "  never that dispatch merged it already"
python3 "$S" note "$NR" "$T/brief" --vendor > "$T/refnote" 2>&1
hasnt "$T/refnote" "only main has this" "  without --ref: the worktree's folder alone"
python3 "$S" note "$T/u8" "$T/brief" > "$T/u8note" 2>&1; check "$?" "0" "a carry file that is not UTF-8 still gives the note (round 3), never a crash dispatch reads as no ship"
printf '# plain\nTask: no ship\n' > "$T/plain.md"
python3 "$S" step "$T/plain.md" > /dev/null 2>&1; check "$?" "3" "a brief with no Ship: line: step exits 3, a crash's 1 reads as could-not-tell"
python3 "$S" note "$R" "$T/plain.md" > /dev/null 2>&1; check "$?" "3" "  note too"
check "$(grep -c 'ship_note = os.environ.get("DISPATCH_SHIP_NOTE"' "$B/run-vendor")" "1" "run-vendor's closing prompt reads the note"
mv "$T/queue-repo.off" "$(cfg_own wharf-runs/queue-repo)"

echo "--next: a ship step schedules nothing; a fix round and a branch queued another way keep it"
W="$T/wt-s3"
git -C "$R" worktree add -q "$W" "$BRP-fork-s3"
G() { python3 "$S" next-guard "$R" "refs/heads/$1" "$2" ${3:+--ship "$3"} ${4:+--started "$4"} > /dev/null 2>&1; echo $?; }
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3")" "3" "the step's own seed brief alone: a (re)start (/pickup --fresh), --next as before"
SB=$(git -C "$R" rev-parse "$BRP-fork-s3:docs/handoff/$TODAY-fork-s3.md")
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3" "$SB")" "0" "  the seed brief the run started from, read again with nothing new: a ship step, nothing scheduled (the fourth landing review)"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3" "0000000")" "3" "  the seed brief, another run's start: a restart as before"
check "$(python3 - "$B" "$R" "$BRP" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
r, brp = Path(sys.argv[2]), sys.argv[3]
refs, rel = q.branch_refs(r), "docs/fork-2026-11-20.md"
print(q.step_branch(r, {"id": "S3", "status_text": "blocked — after %s-fork-s1 lands" % brp}, "fork-s3", refs, rel),
      q.step_branch(r, {"id": "S3", "status_text": "wip %s-fork-s3" % brp}, "fork-s3", refs, rel))
PY
)" "$BRP-fork-s3 $BRP-fork-s3" "a status naming another step's branch is not this step's (its brief must name the step)"
mkdir -p "$W/docs/handoff"; printf '# next\nTask: the next step\n' > "$W/docs/handoff/2099-01-01-fork-s3.md"
git -C "$W" add -A; git -C "$W" commit -qm "a next brief"
"$B/dispatch" "$BRP-fork-s3" --repo "$R" --next > "$T/out" 2>&1; check "$?" "6" "a ship step's --next exits 6, never 0 (a caller reads 0 as scheduled)"
has "$T/out" "a ship queued whole (dispatch --ship): nothing scheduled" "  saying nothing was scheduled"
has "$T/out" "remove the next brief this run committed" "  and to drop the brief it wrote"
check "$(G "$BRP-fork-s3" fork-s3)" "0" "next-guard: a ship step (a Ship: line at its tip)"
# preparation removed the brief: the run's own marker, or the -raw backup, still tell
git -C "$W" rm -q "docs/handoff/$TODAY-fork-s3.md" "docs/handoff/2099-01-01-fork-s3.md"; git -C "$W" commit -qm "prepared"
check "$(G "$BRP-fork-s3" fork-s3)" "3" "  its briefs gone and no marker: not told"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3")" "0" "  the run's DISPATCH_SHIP_DOC tells"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s2")" "3" "  a marker naming another branch tells nothing (a follow-up the run seeds keeps its --next)"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3")" "3" "  nor one with no branch"
git -C "$R" branch -q "$BRP-fork-s3-raw" "$BRP-fork-s3~1"
check "$(G "$BRP-fork-s3" fork-s3)" "0" "  and so does the -raw backup preparation keeps"
DISPATCH_SHIP_DOC="docs/fork-2026-11-20.md S3 $BRP-fork-s3" "$B/dispatch" "$BRP-fork-s3" --repo "$R" --next > /dev/null 2>&1; check "$?" "6" "  dispatch --next reads the marker from its environment"
git -C "$R" branch -q -D "$BRP-fork-s3-raw"
mkdir -p "$W/docs/handoff"; printf '# S3 again\nShip: docs/fork-2026-11-20.md S3\n' > "$W/docs/handoff/$TODAY-fork-s3.md"
printf '# the rest\nTask: the rest of S3\nSteps: S3 of docs/fork-2026-11-20.md\n' > "$W/docs/handoff/2099-01-01-fork-s3.md"
git -C "$W" add -A; git -C "$W" commit -qm "a brief for the rest of S3"
check "$(G "$BRP-fork-s3" fork-s3)" "5" "  a newer brief whose Steps: names this step alone (its rest) but no Ship: line: refused (its run would start blind)"
"$B/dispatch" "$BRP-fork-s3" --repo "$R" --next > "$T/out" 2>&1; check "$?" "2" "  dispatch --next exits 2 on it"
has "$T/out" "carries no \`Ship: docs/fork-2026-11-20.md S3\` line" "  naming the line to add"
printf '# the rest\nTask: the rest of S3\nShip: docs/fork-2026-11-20.md S3\nSteps: S3 of docs/fork-2026-11-20.md\n' > "$W/docs/handoff/2099-01-01-fork-s3.md"
git -C "$W" commit -qam "the rest, its Ship: line carried"
check "$(G "$BRP-fork-s3" fork-s3)" "3" "  the rest with its Ship: line: --next as before"
printf '# S4\nTask: S4\nShip: docs/fork-2026-11-20.md S4\nSteps: S4 of docs/fork-2026-11-20.md\n' > "$W/docs/handoff/2099-01-01-fork-s3.md"
git -C "$W" commit -qam "a next brief carrying S4's Ship: line"
check "$(G "$BRP-fork-s3" fork-s3)" "0" "  a next brief carrying a later step's Ship: line, no marker: the seed's step, nothing scheduled (the fix round's build review)"
git -C "$W" show "HEAD:docs/handoff/$TODAY-fork-s3.md" > "$T/s3-seed.md"
printf '# S4\nTask: S4\nShip: docs/fork-2026-11-20.md S4\nSteps: S4 of docs/fork-2026-11-20.md\n' > "$W/docs/handoff/$TODAY-fork-s3.md"
git -C "$W" rm -q docs/handoff/2099-01-01-fork-s3.md; git -C "$W" add -A; git -C "$W" commit -qm "the next brief over the seed's own file"
check "$(G "$BRP-fork-s3" fork-s3)" "0" "  one written over the seed's own file the same day: the topic's step, nothing scheduled (round 2's review)"
cp "$T/s3-seed.md" "$W/docs/handoff/$TODAY-fork-s3.md"
printf '# S4\nTask: S4\nShip: docs/fork-2026-11-20.md S4\nSteps: S4 of docs/fork-2026-11-20.md\n' > "$W/docs/handoff/2099-01-01-fork-s3.md"
git -C "$W" add -A; git -C "$W" commit -qm "the seed's brief back"
printf '# later\nTask: S4\nSteps: S3, S4 of docs/fork-2026-11-20.md\n' > "$W/docs/handoff/2099-01-01-fork-s3.md"
git -C "$W" commit -qam "a brief reaching a later step"
check "$(G "$BRP-fork-s3" fork-s3)" "0" "  one naming a later step too: nothing scheduled"
git -C "$W" rm -q "docs/handoff/$TODAY-fork-s3.md"; git -C "$W" commit -qm "prepared: the seed brief gone"
printf '# the rest\nTask: the rest of S3\nSteps: S3 of docs/fork-2026-11-20.md\n' > "$W/docs/handoff/2099-01-01-fork-s3.md"
git -C "$W" commit -qam "the rest alone"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3")" "5" "  the continuation alone, the seed brief gone (the build loop's order), no Ship: line: refused"
CB=$(git -C "$R" rev-parse "$BRP-fork-s3:docs/handoff/2099-01-01-fork-s3.md")
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3" "$CB")" "0" "  the very brief the run started from (its DISPATCH_BRIEF): no continuation, nothing scheduled"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3" "0000000")" "5" "  one written since that start: a continuation, refused without its Ship: line"
printf '# the rest\r\nTask: the rest of S3\r\nSteps: S3 of docs/fork-2026-11-20.md\r\n' > "$W/docs/handoff/2099-01-01-fork-s3.md"
git -C "$W" -c core.autocrlf=false commit -qam "the rest alone, CRLF"
CB=$(git -C "$R" rev-parse "$BRP-fork-s3:docs/handoff/2099-01-01-fork-s3.md")
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3" "$CB")" "0" "  a CRLF brief the run started from matches its stored blob (the fourth landing review)"
printf '# the rest\nTask: the rest of S3\nShip: docs/fork-2026-11-20.md S3\nSteps: S3 of docs/fork-2026-11-20.md\n' > "$W/docs/handoff/2099-01-01-fork-s3.md"
git -C "$W" commit -qam "the rest alone, its Ship: line carried"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3" "0000000")" "3" "  and --next'ed with it"
check "$(python3 "$S" step "$W/docs/handoff/2099-01-01-fork-s3.md")" "docs/fork-2026-11-20.md S3" "  whose fire reads the ship again"
git -C "$W" rm -q "docs/handoff/2099-01-01-fork-s3.md"; git -C "$W" commit -qm "dropped"
mkdir -p "$W/docs/handoff"; printf '# fix\nShip: docs/fork-2026-11-20.md S3\n\n## Build fix round 1 dispatched after the cap\n\n- fix it\n' > "$W/docs/handoff/$TODAY-fork-s3.md"
git -C "$W" add -A; git -C "$W" commit -qm "fix round"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3")" "3" "  a Build fix round (build-review park's) is no ship's next: --next as before"
printf '# fix\nShip: docs/fork-2026-11-20.md S3\n\n## Fix round\n\n- x\n\n## D-list\n\n### Build fix round\n\n- y\n' > "$W/docs/handoff/$TODAY-fork-s3.md"
git -C "$W" commit -qam "park under a landing's fix round"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3")" "3" "  and park's ### under a landing's Fix round and its D-list"
printf '# s4\nShip: docs/fork-2026-11-20.md S3\nSteps: S4 of docs/fork-2026-11-20.md\n' > "$W/docs/handoff/$TODAY-fork-s3.md"
git -C "$W" commit -qam "a later step's brief that kept the seed's Ship: line"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3")" "0" "  a brief keeping the seed's Ship: line but naming a later step is no restart: nothing scheduled"
printf '# s4\nShip: docs/fork-2026-11-20.md S3\nTask: build S4\nRun `keel step docs/fork-2026-11-20.md S4 done` at its end.\n' > "$W/docs/handoff/$TODAY-fork-s3.md"
git -C "$W" commit -qam "a later step named only by keel step"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3")" "0" "  nor one naming the later step only by keel step (keel's reading; round 3)"
printf '# s4\nShip: docs/fork-2026-11-20.md S3\nSteps: S3 of docs/fork-2026-11-20.md\nSteps: S4 of docs/fork-2026-11-20.md\n' > "$W/docs/handoff/$TODAY-fork-s3.md"
git -C "$W" commit -qam "a later step on a second Steps: line"
check "$(G "$BRP-fork-s3" fork-s3 "docs/fork-2026-11-20.md S3 $BRP-fork-s3")" "0" "  nor one naming it on a second Steps: line"
check "$(G "$BRP-fork-s3" nosuch-topic)" "3" "  a topic with no brief and no marker: not a ship"
check "$(python3 "$S" next-guard "$R" refs/heads/claude/nosuch/branch x > /dev/null 2>&1; echo $?)" "4" "  a ref that does not read: could not tell (4), never \"not a ship\""
git -C "$R" checkout -q -b claude/laptop/2026-11-20-plain main 2>/dev/null
mkdir -p "$R/docs/handoff"; printf '# plain\nTask: a plain step\nSteps: S1 of docs/fork-2026-11-20.md\n' > "$R/docs/handoff/2026-11-20-plain.md"
git -C "$R" add docs/handoff; git -C "$R" commit -qm "Seed: plain"; git -C "$R" checkout -q main
check "$(G claude/laptop/2026-11-20-plain plain)" "3" "a branch not queued as a ship: --next unchanged"
# a plain branch --ship took over as S1: its next brief names S2, which --ship seeded and queued after it (the sixth
# landing review: its --next would build S2 twice)
git -C "$R" checkout -q -b claude/laptop/2026-11-20-byhand main 2>/dev/null
mkdir -p "$R/docs/handoff"; printf '# by hand\nTask: S1\nSteps: S1 of docs/adopt-2026-11-20.md\n' > "$R/docs/handoff/2026-11-20-byhand.md"
git -C "$R" add docs/handoff; git -C "$R" commit -qm "Seed: byhand"
printf '# next\nTask: S2\nSteps: S2 of docs/adopt-2026-11-20.md\n' > "$R/docs/handoff/2026-11-21-byhand.md"
git -C "$R" add docs/handoff; git -C "$R" commit -qm "the next brief"; git -C "$R" checkout -q main
check "$(G claude/laptop/2026-11-20-byhand byhand)" "3" "  a plain chain's next step with no ship seed for it: --next unchanged"
git -C "$R" checkout -q -b claude/laptop/2026-10-02-adopt-s2 main 2>/dev/null
mkdir -p "$R/docs/handoff"; printf '# adopt S2, an older doc\nShip: docs/adopt-2026-10-01.md S2\n' > "$R/docs/handoff/2026-10-02-adopt-s2.md"
git -C "$R" add docs/handoff; git -C "$R" commit -qm "Seed: adopt-s2 of another doc"; git -C "$R" checkout -q main
check "$(G claude/laptop/2026-11-20-byhand byhand)" "3" "  a ship seed of another doc of the same slug: --next unchanged (the fix round's build review)"
git -C "$R" branch -q -D claude/laptop/2026-10-02-adopt-s2
git -C "$R" checkout -q -b claude/laptop/2026-11-20-adopt-s2 main 2>/dev/null
mkdir -p "$R/docs/handoff"; printf '# adopt S2\nShip: docs/adopt-2026-11-20.md S2\nAfter: claude/laptop/2026-11-20-other\n' > "$R/docs/handoff/2026-11-20-adopt-s2.md"
git -C "$R" add docs/handoff; git -C "$R" commit -qm "Seed: adopt-s2"; git -C "$R" checkout -q main
# whatever the seed's After: line waits on, the ship builds that step: a --next beside it would build it twice under
# another topic (ship-queue's fix round, logbook #1324)
check "$(G claude/laptop/2026-11-20-byhand byhand)" "0" "  a ship seed of that step waiting on another branch: nothing scheduled (the fix round)"
python3 "$S" next-guard "$R" refs/heads/claude/laptop/2026-11-20-byhand byhand > "$T/out" 2>&1
has "$T/out" "queued S2 (claude/laptop/2026-11-20-adopt-s2, waiting on claude/laptop/2026-11-20-other)" "  naming the queued seed and its wait"
git -C "$R" checkout -q claude/laptop/2026-11-20-adopt-s2
printf '# adopt S2\nShip: docs/adopt-2026-11-20.md S2\n' > "$R/docs/handoff/2026-11-20-adopt-s2.md"
git -C "$R" commit -qam "waits on nothing"; git -C "$R" checkout -q main
check "$(G claude/laptop/2026-11-20-byhand byhand)" "0" "  a ship seed of that step with no After: line: nothing scheduled (the fix round)"
python3 "$S" next-guard "$R" refs/heads/claude/laptop/2026-11-20-byhand byhand > "$T/out" 2>&1
has "$T/out" "queued S2 (claude/laptop/2026-11-20-adopt-s2, waiting on nothing)" "  naming it waiting on nothing"
git -C "$R" checkout -q claude/laptop/2026-11-20-adopt-s2
printf '# adopt S2\nShip: docs/adopt-2026-11-20.md S2\nAfter: claude/laptop/2026-11-20-byhand\n' > "$R/docs/handoff/2026-11-20-adopt-s2.md"
git -C "$R" commit -qam "waits on byhand"; git -C "$R" checkout -q main
check "$(G claude/laptop/2026-11-20-byhand byhand)" "0" "  the ship seed of that step waits on this branch: nothing scheduled"
python3 "$S" next-guard "$R" refs/heads/claude/laptop/2026-11-20-byhand byhand > "$T/out" 2>&1
has "$T/out" "queued S2 (claude/laptop/2026-11-20-adopt-s2, waiting on claude/laptop/2026-11-20-byhand)" "  naming the queued seed"
# a ship seed of that step that landed builds nothing more: the plain chain's --next goes as before
# (main takes the seed's files in a commit of its own, as a rebase merge lands it: a fast-forward reads unknown)
git -C "$R" checkout -q claude/laptop/2026-11-20-adopt-s2; echo built > "$R/adopted"; git -C "$R" add adopted
git -C "$R" commit -qm "S2: built"; git -C "$R" checkout -q main
git -C "$R" fetch -q origin; git -C "$R" merge -q --ff-only origin/main
git -C "$R" checkout -q claude/laptop/2026-11-20-adopt-s2 -- adopted docs/handoff/2026-11-20-adopt-s2.md
git -C "$R" commit -qm "land adopt-s2"; git -C "$R" push -q origin HEAD:main 2>/dev/null; git -C "$R" fetch -q origin
check "$(G claude/laptop/2026-11-20-byhand byhand)" "3" "  a landed ship seed of that step: --next unchanged"
git -C "$R" branch -q -D claude/laptop/2026-11-20-byhand claude/laptop/2026-11-20-adopt-s2
# a step in flight under another topic (a hand seed, an old --next chain) is its branch, never seeded twice
check "$(python3 - "$B" "$R" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
r, rel = Path(sys.argv[2]), "docs/fork-2026-11-20.md"
refs = q.branch_refs(r)
found = q.briefs_naming(r, refs, rel)
print("claude/laptop/2026-11-20-plain" in [b for _, b in found.get("S1", [])],
      q.step_branch(r, {"id": "S9", "status_text": ""}, "fork-s9", refs, rel, {"S9": [(1, "claude/a/x"), (2, "claude/b/y")]}),
      q.step_branch(r, {"id": "S9", "status_text": ""}, "fork-s9", refs, rel, found))
PY
)" "True claude/b/y None" "a brief of any topic naming the step finds its branch (the newest), and none is none"
git -C "$R" checkout -q -b claude/laptop/2026-11-20-carrier main 2>/dev/null
mkdir -p "$R/docs/handoff"
printf '# carried\nTask: another step\nSteps: S2 of docs/fork-2026-11-20.md\n' > "$R/docs/handoff/2026-11-20-elsewhere.md"
printf '# own\nTask: the carrier itself\n' > "$R/docs/handoff/2026-11-20-carrier.md"
git -C "$R" add docs/handoff; git -C "$R" commit -qm "Seed: carrier"; git -C "$R" checkout -q main
check "$(python3 - "$B" "$R" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
r, rel = Path(sys.argv[2]), "docs/fork-2026-11-20.md"
refs = q.branch_refs(r)
print("claude/laptop/2026-11-20-carrier" in [b for _, b in q.briefs_naming(r, refs, rel).get("S2", [])])
try:
    q.briefs_naming(r, dict(refs, **{"claude/no/such": (0, "here")}), rel)
    print("read")
except q.Stop:
    print("stop")
PY
)" "False
stop" "a brief of another topic a branch carries is not that branch's step, and a grep that fails is no answer"
git -C "$R" worktree remove --force "$W" 2>/dev/null

echo "a prepared step branch on another host (landingready.prepare live & retired, /finish reset --soft, or brief-deletion commit) reads live, never seed"
git -C "$OTHER" push -q origin --delete "$BRP-chain-s2" 2>/dev/null || true
git -C "$R" update-ref -d "refs/remotes/origin/$BRP-chain-s2" 2>/dev/null || true
PS1="claude/hosta/$TODAY-chain-s1"
git -C "$OTHER" fetch -q origin; git -C "$OTHER" checkout -q -B "$PS1" origin/main
mkdir -p "$OTHER/docs/handoff"
printf '# s1\nTask: first\nShip: docs/chain-2026-11-22.md S1\n' > "$OTHER/docs/handoff/$TODAY-chain-s1.md"
git -C "$OTHER" add docs/handoff; git -C "$OTHER" commit -qm "Seed: chain-s1"
echo first > "$OTHER/first"; git -C "$OTHER" add first; git -C "$OTHER" commit -qm "S1: first"
python3 - "$B" "$OTHER" "$OTHER/docs/handoff/$TODAY-chain-s1.md" "$T/ps1-receipt.json" <<'PY'
import json, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
lr = SourceFileLoader("lr", str(Path(sys.argv[1]) / "landingready.py")).load_module()
res = lr.prepare(Path(sys.argv[2]), "origin/main", "S1: prepared work\n\nPrepared build.\n\nCo-Authored-By: t <t@t>\n",
                 brief=Path(sys.argv[3]), identity=("t", "t@t"))
Path(sys.argv[4]).write_text(json.dumps(res))
PY
check "$(git -C "$OTHER" rev-list --count "origin/main..$PS1")" "1" "  real landingready.prepare() squashes S1 to one commit"
check "$(git -C "$OTHER" log -1 --format=%H "origin/main..$PS1" -- "docs/handoff/*-chain-s1.md")" "" "  and leaves no brief commit in history"
PS2_OTHER="claude/hostb/$TODAY-chain-s2"
git -C "$OTHER" checkout -q -B "$PS2_OTHER" origin/main
mkdir -p "$OTHER/docs/handoff"
printf '# other\nTask: other doc\nSteps: S2 of docs/other-2026-11-20.md\n' > "$OTHER/docs/handoff/$TODAY-chain-s2.md"
git -C "$OTHER" add docs/handoff; git -C "$OTHER" commit -qm "Seed: other"
git -C "$OTHER" rm -q "docs/handoff/$TODAY-chain-s2.md"; git -C "$OTHER" commit -qm "Docs: remove the completed build brief"
git -C "$OTHER" reset -q --soft "$(git -C "$OTHER" merge-base origin/main HEAD)"
git -C "$OTHER" commit -qm "other: build S2 of docs/other-2026-11-20.md"
git -C "$OTHER" push -q origin "$PS2_OTHER"
PS3_STEPS="claude/hostc/$TODAY-chain-s3"
git -C "$OTHER" checkout -q -B "$PS3_STEPS" origin/main
mkdir -p "$OTHER/docs/handoff"
printf '# s3\nTask: third\nSteps: S3 of docs/chain-2026-11-22.md\n' > "$OTHER/docs/handoff/$TODAY-chain-s3.md"
git -C "$OTHER" add docs/handoff; git -C "$OTHER" commit -qm "Seed: chain-s3"
python3 "$B/../../keel/bin/keel" step "$OTHER/docs/chain-2026-11-22.md" S3 done --branch "$PS3_STEPS" --stamp > /dev/null
git -C "$OTHER" rm -q "docs/handoff/$TODAY-chain-s3.md"; git -C "$OTHER" add docs/chain-2026-11-22.md
git -C "$OTHER" commit -qm "S3: done"
git -C "$OTHER" branch -f "$PS3_STEPS-raw" HEAD
git -C "$OTHER" reset -q --soft "$(git -C "$OTHER" merge-base origin/main HEAD)"
git -C "$OTHER" commit -qm "wharf-runs: implement third step"
git -C "$OTHER" push -q origin "$PS3_STEPS"
PS_HAND="claude/hostd/$TODAY-custom-hand"
git -C "$OTHER" checkout -q -B "$PS_HAND" origin/main
mkdir -p "$OTHER/docs/handoff"
printf '# hand\nTask: hand step\nSteps: S1 of docs/chain-2026-11-22.md\n' > "$OTHER/docs/handoff/$TODAY-custom-hand.md"
git -C "$OTHER" add docs/handoff; git -C "$OTHER" commit -qm "Seed: custom-hand"
echo h > "$OTHER/hand"; git -C "$OTHER" add hand; git -C "$OTHER" commit -qm "hand work"
python3 - "$B" "$OTHER" "$OTHER/docs/handoff/$TODAY-custom-hand.md" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
lr = SourceFileLoader("lr", str(Path(sys.argv[1]) / "landingready.py")).load_module()
res = lr.prepare(Path(sys.argv[2]), "origin/main", "hand work\n\nPrepared hand.\n\nCo-Authored-By: t <t@t>\n",
                 brief=Path(sys.argv[3]), identity=("t", "t@t"))
lr.retire_intent(Path(sys.argv[2]), res["branch"], receipt=res)
PY
git -C "$OTHER" checkout -q --detach
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "  --ship --dry-run exits 0 (live intent.json)"
has "$T/out" "S1   live" "  S1 (landingready.prepare() with live intent.json, no local -raw) reads live"
has "$T/out" "branch $PS1" "  naming the prepared branch"
hasnt "$T/out" "branch $BRP-chain-s1" "  never planning a new seed for S1"
has "$T/out" "waits on: $PS1 (S1)" "  S2 waits on the prepared S1 branch"
has "$T/out" "branch $BRP-chain-s2" "  a curated branch of S2's topic for another doc is ignored"
hasnt "$T/out" "$PS2_OTHER" "  and never claimed as S2"
has "$T/out" "S3   live" "  a /finish step 8 (reset --soft) curated branch with status stamp reads live too"
has "$T/out" "would seed and queue 1, queue 0; 2 queued or live already, 0 done, 0 held" "  only S2 to seed and queue"
python3 - "$B" "$OTHER" "$PS1" "$T/ps1-receipt.json" <<'PY'
import json, sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
lr = SourceFileLoader("lr", str(Path(sys.argv[1]) / "landingready.py")).load_module()
wt = Path(sys.argv[2])
rec = json.loads(Path(sys.argv[4]).read_text())
err = lr.retire_intent(wt, sys.argv[3], receipt=rec)
assert err is None, err
PY
check "$(git --git-dir="$T/origin.git" ls-tree --name-only "refs/build-intent/$PS1")" "carried.json" "  origin's build-intent ref holds carried.json after retire_intent()"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "  --ship --dry-run exits 0 (retired carried.json)"
has "$T/out" "S1   live" "  S1 (retired build-intent carrying carried.json, no local -raw) still reads live"
check "$(python3 - "$B" "$R" "$PS1" <<'PY'
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
repo, name = Path(sys.argv[2]), sys.argv[3]
def g(*args, text=None):
    return subprocess.run(["git", "-C", str(repo), *args], input=text, capture_output=True, text=True, check=True).stdout.strip()
ref, topic = "refs/build-intent-origin/" + name, "chain-s1"
was, path = g("rev-parse", ref), "docs/handoff/2026-11-22-%s.md" % topic
got = []
for key, reads in ((q.siderefs.branch_key(name), ["x"]), (q.siderefs.branch_key("claude/studio/other"), [])):
    for f, body in (("intent.json", {"receipt": {"branch_key": key, "brief_path": path, "intent": "x"}}),
                    ("carried.json", {"branch_key": key, "carried": [[path, "x"]]})):
        tree = g("mktree", text="100644 blob %s\t%s\n" % (g("hash-object", "-w", "--stdin", text=json.dumps(body)), f))
        g("update-ref", ref, g("commit-tree", tree, "-m", "keyed"))
        got.append(q._intent_briefs(repo, name, topic) == reads)
g("update-ref", ref, was)
print(got)
PY
)" "[True, True, True, True]" "  a live and a retired intent that name the branch by key read alike, another branch's key never"
has "$T/out" "branch $PS1" "  still naming the prepared branch"
check "$(python3 - "$B" "$R" "$PS_HAND" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
r = Path(sys.argv[2])
found = q.briefs_naming(r, q.branch_refs(r), "docs/chain-2026-11-22.md")
print(sys.argv[3] in [b for _, b in found.get("S1", [])])
PY
)" "True" "  briefs_naming reads retired carried.json for a prepared hand-named branch"
git -C "$OTHER" push -q origin --delete "$PS_HAND" "refs/build-intent/$PS_HAND" 2>/dev/null || true
git -C "$R" update-ref -d "refs/remotes/origin/$PS_HAND" 2>/dev/null || true
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "  --ship --dry-run prunes deleted build-intent-origin ref on fetch"
check "$(git -C "$R" rev-parse --verify --quiet "refs/build-intent-origin/$PS_HAND" >/dev/null 2>&1; echo $?)" "1" "  refs/build-intent-origin/$PS_HAND pruned when deleted from origin"
check "$(git -C "$R" for-each-ref --format='%(refname)' refs/remotes/origin/build-intent/ | wc -l | tr -d ' ')" "0" "  no refs/remotes/origin/build-intent/ created (prune-safe INTENT_SEEN)"
git -C "$OTHER" push -q origin --delete "$PS2_OTHER" 2>/dev/null || true
git -C "$R" update-ref -d "refs/remotes/origin/$PS2_OTHER" 2>/dev/null || true
# Also verify commit-message matching on /finish reset --soft without status stamp, and git log history walk fallback (including alongside another topic brief)
PS3_MSG="claude/hoste/$TODAY-chain-s3"
git -C "$OTHER" checkout -q -B "$PS3_MSG" origin/main
echo m > "$OTHER/m"; git -C "$OTHER" add m; git -C "$OTHER" commit -qm "wharf-runs: build S3 of docs/chain-2026-11-22.md"
git -C "$OTHER" push -q origin "$PS3_MSG"
PS3_HIST="claude/hostf/$TODAY-chain-s3"
git -C "$OTHER" checkout -q -B "$PS3_HIST" origin/main
mkdir -p "$OTHER/docs/handoff"
printf '# h\nTask: third\nShip: docs/chain-2026-11-22.md S3\n' > "$OTHER/docs/handoff/$TODAY-chain-s3.md"
printf '# other\nTask: sibling\n' > "$OTHER/docs/handoff/2026-11-27-chain-s3.md"
git -C "$OTHER" add docs/handoff; git -C "$OTHER" commit -qm "Seed: hist"
echo h2 > "$OTHER/h2"; git -C "$OTHER" add h2; git -C "$OTHER" commit -qm "work"
git -C "$OTHER" rm -q "docs/handoff/$TODAY-chain-s3.md"; git -C "$OTHER" commit -qm "Docs: remove the completed build brief"
git -C "$OTHER" push -q origin "$PS3_HIST"
git -C "$R" fetch -q origin "+refs/heads/claude/*:refs/remotes/origin/claude/*"
check "$(python3 - "$B" "$R" "$PS3_MSG" "$PS3_HIST" "$TODAY" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
r = Path(sys.argv[2])
print(q.names_step(r, sys.argv[3], "chain-s3", "docs/chain-2026-11-22.md", "S3"),
      q.names_step(r, sys.argv[4], "chain-s3", "docs/chain-2026-11-22.md", "S3"))
PY
)" "True True" "  names_step matches curated commit message without status stamp and un-curated history fallback even beside another brief"
git -C "$OTHER" push -q origin --delete "$PS3_MSG" "$PS3_HIST" 2>/dev/null || true
git -C "$R" update-ref -d "refs/remotes/origin/$PS3_MSG" 2>/dev/null || true
git -C "$R" update-ref -d "refs/remotes/origin/$PS3_HIST" 2>/dev/null || true
# Orphaned local -raw backup (and build-intent ref alongside -raw only) whose claude/* branch is deleted locally and on origin reads seed, never live
PS_ORPHAN="claude/hostg/$TODAY-chain-s2"
git -C "$R" branch -f "$PS_ORPHAN-raw" main >/dev/null
ORPH_WT="$T/orph-wt"; git -C "$R" worktree add -q "$ORPH_WT" "$PS_ORPHAN-raw"
mkdir -p "$ORPH_WT/docs/handoff"
printf '# orph\nTask: orphan\nShip: docs/chain-2026-11-22.md S2\n' > "$ORPH_WT/docs/handoff/$TODAY-chain-s2.md"
git -C "$ORPH_WT" add docs/handoff; git -C "$ORPH_WT" commit -qm "Seed: orphan"
git -C "$R" worktree remove --force "$ORPH_WT"
printf '{"receipt": {"branch": "%s", "brief_path": "docs/handoff/%s-chain-s2.md", "intent": "Task: orphan\\nShip: docs/chain-2026-11-22.md S2\\n"}}\n' "$PS_ORPHAN" "$TODAY" > "$T/orph-intent.json"
ORPH_BLOB=$(git -C "$R" hash-object -w "$T/orph-intent.json")
ORPH_ITREE=$(printf '100644 blob %s\tintent.json\n' "$ORPH_BLOB" | git -C "$R" mktree)
git -C "$R" update-ref "refs/build-intent/$PS_ORPHAN" "$(git -C "$R" commit-tree -m 'orph intent' "$ORPH_ITREE")"
check "$(python3 - "$B" "$R" "$PS_ORPHAN" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
r = Path(sys.argv[2])
found = q.briefs_naming(r, q.branch_refs(r), "docs/chain-2026-11-22.md")
print(sys.argv[3] in [b for _, b in found.get("S2", [])])
PY
)" "False" "  orphaned -raw backup and build-intent ref without live branch are ignored by briefs_naming"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "  --ship --dry-run exits 0 with orphaned -raw present"
has "$T/out" "S2   seed" "  S2 reads seed rather than live from orphaned -raw"
hasnt "$T/out" "$PS_ORPHAN" "  never naming the deleted branch"
git -C "$R" branch -D "$PS_ORPHAN-raw" >/dev/null 2>&1 || true
git -C "$R" update-ref -d "refs/build-intent/$PS_ORPHAN" 2>/dev/null || true
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" > "$T/out" 2>&1; check "$?" "0" "  non-dry dispatch --ship exits 0 without re-seeding S1"
has "$T/out" "S2 seeded $BRP-chain-s2" "  S2 seeded"
has "$T/out" "S2 queued $BRP-chain-s2" "  and queued"
check "$(afters chain-s2)" "s1" "  waiting on the prepared S1 branch"
hasnt "$T/out" "S1 seeded" "  S1 never seeded again"

echo "a ship's seed writes no Routed: line (pickup seed --no-route), a plain seed does"
cat > "$T/keel-route" <<EOF
#!/bin/sh
if [ "\$1 \$2" = "routed line" ]; then echo "\$*" >> "$T/keel.calls"; cat > /dev/null; printf '%s\n' '{"docs": [{"rel": "docs/chain-2026-11-22.md", "text": "routed\\n"}], "last_step": "Last step: keel sheep pull stand-in", "notes": []}'; exit 0; fi
exec python3 "$B/../../keel/bin/keel" "\$@"
EOF
chmod +x "$T/keel-route"
printf '# r\nTask: a routed seed\nSteps: S3 of docs/chain-2026-11-22.md\n' > "$T/r.md"
PICKUP_KEEL="$T/keel-route" "$B/pickup" seed route-on --file "$T/r.md" --repo "$R" --no-start --no-blueprint > /dev/null 2>&1
check "$(git -C "$R" show "$BRP-route-on:docs/chain-2026-11-22.md" 2>/dev/null)" "routed" "  a plain seed writes the doc's routed text (the stand-in's)"
PICKUP_KEEL="$T/keel-route" "$B/pickup" seed route-off --file "$T/r.md" --repo "$R" --no-start --no-blueprint --no-route > /dev/null 2>&1
check "$(git -C "$R" diff --quiet main "$BRP-route-off" -- docs/chain-2026-11-22.md 2>/dev/null; echo $?)" "0" "  --no-route leaves the doc as main holds it"
check "$(git -C "$R" rev-parse --verify --quiet "$BRP-route-off" > /dev/null; echo $?)" "0" "  and still seeds"
check "$(git -C "$R" show "$BRP-route-on:docs/handoff/$TODAY-route-on.md" 2>/dev/null | grep -c 'keel sheep pull stand-in')" "1" "  a plain seed's brief carries keel's routed last step"
check "$(git -C "$R" show "$BRP-route-off:docs/handoff/$TODAY-route-off.md" 2>/dev/null | grep -c 'keel sheep pull stand-in')" "0" "  a --no-route seed's brief does not: no page is pinned to a step's branch"
check "$(sed -n 1p "$T/keel.calls" | grep -c -- '--dry-run')" "0" "  a plain seed's gate logs its routing"
check "$(sed -n 2p "$T/keel.calls" | grep -c -- '--check.*--dry-run')" "1" "  --no-route runs keel's gate dry: no routed row for a line never written"
check "$(grep -c '"--no-route", "--base-origin"' "$B/shipqueue.py")" "1" "  dispatch --ship's seeds pass --no-route and --base-origin"

echo "two steps built side by side: their stamps on adjacent step lines merge through keel's driver"
M="$T/merge"; mkdir -p "$M"; git -C "$R" show main:docs/fork-2026-11-20.md > "$M/base.md"
sed 's/^\(- \*\*S2 .*\)status: not started$/\1status: done 2026-11-26 claude\/laptop\/2026-11-26-fork-s2/' "$M/base.md" > "$M/ours.md"
sed 's/^\(- \*\*S3 .*\)status: not started$/\1status: done 2026-11-26 claude\/laptop\/2026-11-26-fork-s3/' "$M/base.md" > "$M/theirs.md"
(cd "$R" && "$B/../../wharf/bin/list-merge" keel "$M/base.md" "$M/ours.md" "$M/theirs.md" docs/fork-2026-11-20.md 7 > /dev/null 2>&1); check "$?" "0" "  merged, no conflict"
check "$(grep -c 'status: done 2026-11-26' "$M/ours.md")" "2" "  both stamps kept"
check "$(grep -c '^<<<<<<<' "$M/ours.md")" "0" "  no marker"
echo "a brief that names its step only by keel step, or a subject (<slug> S<n>), is that step's (the landing review)"
check "$(python3 - "$B" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q
rel = "docs/fork-2026-11-20.md"
print(sorted(q._brief_steps("Task: build it.\nThen run `keel step docs/fork-2026-11-20.md S3 done`.\n", rel)),
      sorted(q._brief_steps("Run `python3 /x/bin/keel step /srv/u/projects/shiprepo/docs/fork-2026-11-20.md S2 done`\n", rel)),
      sorted(q._brief_steps("do not run `keel step docs/fork-2026-11-20.md S4 done`\n", rel)),
      sorted(q._brief_steps("    keel step docs/fork-2026-11-20.md S1 done\n", rel)),
      sorted(q._brief_steps("keel step docs/other-2026-11-20.md S1 done\n", rel)))
PY
)" "['S3'] ['S2'] [] [] []" "  keel step names it, an absolute path too; a negated, quoted or other doc's does not"
HM=$(git -C "$R" rev-parse refs/remotes/origin/main)
git -C "$R" update-ref refs/heads/claude/laptop/2099-01-02-handmade "$(git -C "$R" commit-tree -p "$HM" -m "wharf-runs: the right, by hand (fork S3)" "$HM^{tree}")"
check "$(python3 - "$B" "$R" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q
ref, base, rel = "refs/heads/claude/laptop/2099-01-02-handmade", "refs/remotes/origin/main", "docs/fork-2026-11-20.md"
print(q._msg_names_step(sys.argv[2], base, ref, rel, "S3"), q._msg_names_step(sys.argv[2], base, ref, rel, "S2"))
PY
)" "True False" "  a subject ending (fork S3) names S3 alone"
git -C "$R" update-ref -d refs/heads/claude/laptop/2099-01-02-handmade
printf 'Ship: docs/fork-2026-11-20.md S1\nSteps: S1 of docs/fork-2026-11-20.md\n' > "$T/vbrief.md"
check "$(python3 - "$B" "$R" "$T/vbrief.md" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q
v, c = q.note(sys.argv[2], sys.argv[3], vendor=True), q.note(sys.argv[2], sys.argv[3])
print("name such a brief in your final answer" in v, "name such a brief in your final answer" in c,
      "S1 is this branch's last step" in v, "S1 is this branch's last step" in c)
PY
)" "True False True False" "  the vendor's note asks it to name a continuation brief (run-vendor keeps only a named one)"
echo "a brief holding a byte that is not UTF-8 never refuses a plain chain's --next"
printf 'Task: a plain chain \377 step.\n' > "$T/bytes.md"
BT=$(printf '040000 tree %s\thandoff\n' "$(printf '100644 blob %s\t2099-01-03-bytes.md\n' "$(git -C "$R" hash-object -w "$T/bytes.md")" | git -C "$R" mktree)" | git -C "$R" mktree)
BT=$(printf '040000 tree %s\tdocs\n' "$BT" | git -C "$R" mktree)
git -C "$R" update-ref refs/heads/claude/laptop/2099-01-03-bytes "$(git -C "$R" commit-tree -p "$HM" -m "seed bytes" "$BT")"
check "$(G claude/laptop/2099-01-03-bytes bytes)" "3" "  next-guard reads it, not a ship (3), never could-not-tell (4)"
git -C "$R" update-ref -d refs/heads/claude/laptop/2099-01-03-bytes
echo "an after: naming a set's component reads that component (keel's set rule); a goal is no hold (round 2)"
Q="$T/setrepo"; git init -q "$Q"; mkdir -p "$Q/docs"
cat > "$Q/docs/goals-2026-10-24.md" <<'MD'
# Goals (design, 2026-10-24)

Status: building — 0 of 0 decisions answered · action plan: 0 of 3 steps done

See [the regatta part](goals-regatta-2026-10-24.md).

## Action plan — the steps

- **S1 — after an answered part** — a · session `worker` | project `setrepo` | — · after: regatta D1 · lines: 400 · status: not started
- **S2 — after an open part** — b · session `worker` | project `setrepo` | — · after: regatta D2 · lines: 400 · status: not started
- **S3 — after a goal** — c · session `worker` | project `setrepo` | — · after: G1 · lines: 400 · status: not started
MD
cat > "$Q/docs/goals-regatta-2026-10-24.md" <<'MD'
# Goals — regatta (design, 2026-10-24)

Status: answered — 1 of 2 decisions answered

## Decisions

- **D1 — First** — (a question).
  - A — one
  - B — two

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer: A

- **D2 — Second** — (a question).
  - A — one
  - B — two

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:
MD
git -C "$Q" add docs && git -C "$Q" commit -q -m set && git -C "$Q" update-ref refs/remotes/origin/main HEAD
check "$(python3 - "$B" "$Q" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q
from pathlib import Path
repo, rel = Path(sys.argv[2]), "docs/goals-2026-10-24.md"
o = q.set_doc(repo, "main", rel, "regatta", {})
print(o[0] if o else None, q.set_doc(repo, "main", rel, "nosuch", {}))
parsed = q.keel_parse((repo / rel).read_text(), "goals-2026-10-24.md")
rows = [{"id": x["id"], "after": x.get("after") or [], "state": "seed", "waits": [], "why": "", "branch": "b" + x["id"]}
        for x in parsed["steps"]]
q.resolve_waits(repo, "main", "goals", rows, {r["id"]: r for r in rows}, {i["id"]: i for i in parsed.get("items") or []}, rel)
print(" ".join("%s:%s" % (r["id"], r["state"]) for r in rows), rows[1]["why"])
PY
)" "docs/goals-regatta-2026-10-24.md None
S1:seed S2:held S3:seed waits on regatta D2, not answered" "  regatta D1 answered queues, regatta D2 open holds, G1 is no hold"
printf '# Fleet\n\nunrelated\n' > "$Q/docs/fleet-2026-11-01.md"
printf '# Fleet ops\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 0 steps done\n\nSee [x](fleet-ops-x-2026-11-01.md).\n' > "$Q/docs/fleet-ops-2026-11-01.md"
printf '# Fleet ops x\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 0 steps done\n' > "$Q/docs/fleet-ops-x-2026-11-01.md"
git -C "$Q" add docs && git -C "$Q" commit -q -m fleet && git -C "$Q" update-ref refs/remotes/origin/main HEAD
check "$(python3 - "$B" "$Q" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q
from pathlib import Path
o = q.set_doc(Path(sys.argv[2]), "main", "docs/fleet-ops-x-2026-11-01.md", "entry", {})
print(o[0] if o else None)
PY
)" "docs/fleet-ops-2026-11-01.md" "  a set's entry is the shortest same-date prefix that links the component, never an unrelated shorter doc (round 5)"
check "$(python3 - "$B" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q
fence = "# a\n\n```\nShip: docs/foo-2026-11-20.md S3\nSteps: S3 of docs/foo-2026-11-20.md\n## Build fix round 2026-11-30\n```\n"
indent = "# a\n\n    Ship: docs/foo-2026-11-20.md S3\n"
own = "# a\n\nShip: docs/foo-2026-11-20.md S3\n"
print(q.brief_ship(fence), q.brief_ship(indent), q.brief_ship(own), sorted(q._brief_steps(fence, "docs/foo-2026-11-20.md")),
      q.fix_round(fence))
PY
)" "None None ('docs/foo-2026-11-20.md', 'S3') ['S3'] False" "  a Ship: or heading line quoted in a fence or an indented block names no step; a fenced Steps: does, as keel reads it (round 5)"
mkdir -p "$Q/docs/record"; printf '# Old\n\nStatus: built — 0 of 0 decisions answered · action plan: 1 of 1 steps done\n\n## Action plan\n\n- **S1 — x** — y · session `worker` | project `setrepo` | — · after: — · lines: 1 · status: done 2026-01-02 claude/h/2026-01-01-old-s1\n' > "$Q/docs/record/old-2026-01-01.md"
git -C "$Q" add docs && git -C "$Q" commit -q -m record && git -C "$Q" update-ref refs/remotes/origin/main HEAD
check "$(python3 - "$B" "$Q" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q
from pathlib import Path
o = q.other_doc(Path(sys.argv[2]), "main", "old", {})
print(o[0] if o else None)
PY
)" "docs/record/old-2026-01-01.md" "  an after: naming a doc moved to docs/record/ reads it there (round 5's second review)"
check "$(python3 - "$B" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q
t = "# x\n\n## Action plan\n\n- **S2 — b** — b · session `worker` | project `r` | — · after: — · lines: 1 · status: not started\n  - carry: note A\n  Notes: about the review\n    deeper line of Notes\n"
print(q.carry_notes(t, "S2"))
PY
)" "['note A']" "  a plain line at the carry's indent ends the note; nothing after it is glued on (round 5's second review)"
check "$(python3 - "$B" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q
def row(i, st, after, br=None):
    return {"id": i, "state": st, "after": after, "branch": br, "waits": [], "why": ""}
out = []
for form in (["S3"], ["plan-doc S3"]):
    rows = [row("S3", "seed", ["S5"], "claude/h/d-plan-doc-s3"), row("S4", "seed", form, "claude/h/d-plan-doc-s4"), row("S5", "held", [])]
    q.resolve_waits(None, "main", "plan-doc", rows, {r["id"]: r for r in rows}, {}, "")
    out.append(rows[1]["state"] + ":" + rows[1]["why"])
print(" | ".join(out))
PY
)" "held:waits on S3, held | held:waits on S3, held" "  a same-doc qualified after: (<slug> S3) defers its row as a bare S3 does: the plan holds it too (the fix round's build review)"
mkdir -p "$T/n9/wt" "$T/n9/other/docs/plan-2026-01-01/carry"
printf -- '- **S2 — b** — b · session `worker` | project `r` | — · after: S1 · lines: 1 · status: not started\n  - carry: the other checkout note\n' > "$T/n9/other/docs/plan-2026-01-01.md"
printf 'Ship: %s S2\n' "$T/n9/other/docs/plan-2026-01-01.md" > "$T/n9/brief.md"
python3 "$S" note "$T/n9/wt" "$T/n9/brief.md" > "$T/n9/out" 2>&1; check "$?" "3" "  note: a Ship: path to another checkout's doc, absent here: exit 3, as fired() and waits read it"
hasnt "$T/n9/out" "the other checkout note" "  never that checkout's carry note"
printf '#!/bin/sh\nsleep 60 &\necho $! > "%s/qh-child"\nsleep 60\n' "$T" > "$T/slow-dq"; chmod +x "$T/slow-dq"
check "$(python3 - "$B" "$T/slow-dq" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import queue_holds as qh
print(qh.Holds(sys.argv[2], timeout=1).why("/r", "claude/h/2026-01-01-x") is not None)
PY
)" "True" "  queue_holds: a list past its timeout holds (the readers' rule)"
qh_child=$(cat "$T/qh-child")
for _ in $(seq 20); do kill -0 "$qh_child" 2>/dev/null || break; sleep 0.05; done
kill -0 "$qh_child" 2>/dev/null; check "$?" "1" "  and its whole group is stopped, its child too (round 5's second review: a fetch left writing the clone)"
# a descendant in its own session holds the list's pipes past the group's kill: the read still ends (the fix round's review)
cat > "$T/setsid-dq.py" <<'PY'
import subprocess, sys, time
p = subprocess.Popen(["sleep", "30"], start_new_session=True)
open(sys.argv[0] + ".child", "w").write(str(p.pid))
time.sleep(60)
PY
check "$(python3 - "$B" "$T/setsid-dq.py" <<'PY'
import sys, time; sys.path.insert(0, sys.argv[1]); import queue_holds as qh
t = time.monotonic()
held = qh.Holds(sys.argv[2], timeout=1).why("/r", "claude/h/2026-01-01-x") is not None
print(held, time.monotonic() - t < 15)
PY
)" "True True" "  a setsid'd descendant holding the pipes: the read still ends within its bound, holding"
kill "$(cat "$T/setsid-dq.py.child" 2>/dev/null)" 2>/dev/null
check "$(python3 - "$B" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q
rows = [{"id": "S1", "state": "put", "why": ""}, {"id": "S4", "state": "held", "why": "waits on D2, not answered"}]
w = lambda: "you" if "WAITING FOR YOU" in q.closing([], "docs/x-2026-01-01.md", rows) else "something"
a = w(); rows[1]["why"] = "after: S9 is no step of the doc"
print(a, w())
PY
)" "you something" "  a step held on an unanswered D is the owner's move; a machine hold is not"
check "$(SHIP_KEEL=/nonexistent/keel python3 - "$B" <<'PY'
import sys, os; sys.path.insert(0, sys.argv[1]); import shipqueue as q
from pathlib import Path
q.KEEL = Path("/nonexistent/keel")
try:
    q.keel_parse("# x\n", "x-2026-01-01.md"); print("parsed")
except q.Stop as e:
    print("stop")
PY
)" "stop" "  a keel that will not run is a refusal, never a traceback"
echo "a store that did not read refuses the ship only where it could hold this repo's steps (queue_holds' rule; round 3)"
cat > "$T/qlist" <<EOF
#!/bin/sh
cat "$T/qlist.json"
EOF
chmod +x "$T/qlist"
cat > "$T/qlist.py" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipqueue as q
try:
    print(len(q.queue_entries(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:])))
except q.Stop:
    print("stop")
PY
echo '{"entries": [{"branch": "b"}], "unreadable": true, "bad_stores": [{"store": "local=other", "keys": ["otherrepo--x"]}]}' > "$T/qlist.json"
check "$(python3 "$T/qlist.py" "$B" "$T/qlist" "$R")" "1" "  another repo's local store unread: the entries read are used"
echo '{"entries": [{"branch": "b"}], "unreadable": true, "bad_stores": [{"store": "local=sealed", "keys": ["shiprepo--fork-s3"]}]}' > "$T/qlist.json"
check "$(python3 "$T/qlist.py" "$B" "$T/qlist" "$R" fork-s1 fork-s3)" "stop" "  a local store unread whose keys hold one of this ship's steps: refused (the fourth landing review)"
check "$(python3 "$T/qlist.py" "$B" "$T/qlist" "$R" fork-s1 fork-s2)" "1" "  one holding no step of this ship: the entries read are used"
echo '{"entries": [], "unreadable": true, "bad_stores": [{"store": "fleet"}]}' > "$T/qlist.json"
check "$(python3 "$T/qlist.py" "$B" "$T/qlist" "$R")" "stop" "  the fleet store unread: refused"
echo '{"entries": [], "unreadable": true}' > "$T/qlist.json"
check "$(python3 "$T/qlist.py" "$B" "$T/qlist" "$R")" "stop" "  unreadable, no store named: refused"
echo "landed: a path that is not UTF-8 reads unknown, never landed (_git reads leniently; round 3)"
L="$T/nonutf"; git init -q -b main "$L"
# the name goes into the index by plumbing: APFS refuses to create a file whose name is not UTF-8 ("Illegal byte
# sequence"), which left the fixture's branch uncommitted on every Mac (this fix round, 2026-12-02)
(cd "$L" && echo a > a.txt && git add a.txt && git commit -qm base && git branch -q fork \
  && git checkout -q -b br && echo b > b.txt && git add b.txt \
  && git update-index --add --cacheinfo "100644,$(printf 'x' | git hash-object -w --stdin),$(printf 'caf\351.txt')" \
  && git commit -qm br && git checkout -q -f main && echo b > b.txt && git add b.txt && git commit -qm "only b")
check "$(git -C "$L" ls-tree -r --name-only -z br | tr '\0' '\n' | grep -c '^caf')" "1" "  (the fixture: br holds the non-UTF-8 path)"
cat > "$T/nonutf.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import landed
try:
    landed.changed(sys.argv[2], "fork", "br")
    print("read")
except landed.Unknown:
    print("unknown")
PY
check "$(python3 "$T/nonutf.py" "$B" "$L")" "unknown" "  changed() says unknown, so on_main_once never proves it"
(cd "$L" && git checkout -q -b fffd fork \
  && git update-index --add --cacheinfo "100644,$(printf 'y' | git hash-object -w --stdin),$(printf 'notes-\357\277\275.md')" \
  && git commit -qm fffd && git checkout -q -f main)
cat > "$T/fffd.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import landed
print(" ".join(landed.changed(sys.argv[2], "fork", "fffd")) == "notes-�.md")
PY
check "$(python3 "$T/fffd.py" "$B" "$L")" "True" "  a valid UTF-8 name that holds U+FFFD itself still reads (round 6)"
echo "the wiring"
check "$(grep -c 'shipqueue.py" next-guard' "$B/dispatch")" "1" "dispatch --next asks next-guard"
check "$(grep -c '"DISPATCH_SHIP_DOC"}' "$B/run-vendor")" "1" "run-vendor keeps the ship marker for its --next"
check "$(grep -c -- '--started "${DISPATCH_BRIEF:-}"' "$B/dispatch")" "1" "dispatch --next hands next-guard the run's start brief"
check "$(grep -c 'r.returncode == 6 and next_ready' "$B/run-vendor")" "1" "run-vendor ends held when its vendor wrote a later step's brief anyway"
check "$(grep -c 'r.returncode == 6' "$B/run-vendor")" "2" "run-vendor reads --next's exit 6 as no next, the landing handed over (never declined)"
check "$(grep -c '^test_ship$' "$(dirname "$0")/suites")" "1" "test_ship is in the suites list"

echo "the seed reaper spares a step dispatch's queue holds (wharf's sync.py; ship-queue's fifth landing review)"
printf '#!/bin/sh\ncat "%s"\n' "$T/reap-q.json" > "$T/reap-dq"; chmod +x "$T/reap-dq"
cat > "$T/reap.py" <<'PY'
import sys, types, importlib.util
spec = importlib.util.spec_from_file_location("sync", sys.argv[1]); s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)
br = types.SimpleNamespace(reap_reason=lambda b: ("seed never started", "", 10, 0), REAP_AFTER=10)
mk = lambda n: types.SimpleNamespace(name=n, worktree=None, live=False, carried=False, checked=True, touched=1, empty=("x", ""))
pend = [mk("claude/h/2026-01-01-ship-s2"), mk("claude/h/2026-01-01-other")]
print(" ".join(b.name for b, *_ in s.reap_candidates(br, [], pend, 100, held=s.queue_holder("/r"))) or "none")
PY
SYNC="$B/../../wharf/hooks/sync.py"
echo '{"entries": [{"branch": "claude/h/2026-01-01-ship-s2", "repo": "/r", "state": "queued", "qid": "q1"}]}' > "$T/reap-q.json"
check "$(SYNC_DISPATCH_QUEUE="$T/reap-dq" python3 "$T/reap.py" "$SYNC")" "claude/h/2026-01-01-other" "  a queued seed past its clock is kept, the other reaped"
echo 'not json' > "$T/reap-q.json"
check "$(SYNC_DISPATCH_QUEUE="$T/reap-dq" python3 "$T/reap.py" "$SYNC")" "none" "  a queue that gives no answer holds every empty branch (the readers' rule)"
check "$(CLAUDE_HOOK_NO_GITHUB=1 python3 "$T/reap.py" "$SYNC")" "claude/h/2026-01-01-ship-s2 claude/h/2026-01-01-other" \
  "  with no GitHub no queue is asked (reap_guard keeps every pushed branch then): the overlay's suite reaps as before"

echo "a step not finished whose first branch landed is held, never read as done (the landing reviews' picks)"
# pdrepo NAME STATUS LAND: a two-step doc whose S1 names its branch in STATUS; LAND=1 lands it, else a seed commit only
pdrepo() {
  local PD="$T/pd-$1" st="$2"; PBR=claude/h/2026-11-20-pd-s1; mkdir -p "$PD"
  git init -q --bare "$PD/o.git" && git clone -q "$PD/o.git" "$PD/r" 2>/dev/null && mkdir -p "$PD/r/docs"
  printf '%s\n' "# PD (design, 2026-11-20)" "" "## Action plan — the steps" "" \
    "- **S1 — first** — a · session \`worker\` | project \`r\` | — · after: — · lines: 400 · status: ${st/@BR@/$PBR}" \
    "- **S2 — second** — b · session \`worker\` | project \`r\` | — · after: S1 · lines: 400 · status: not started" \
    > "$PD/r/docs/pd-2026-11-20.md"
  ( cd "$PD/r" && echo x > f && git add -A && git commit -qm init && git push -q origin HEAD:main \
    && git checkout -q -b "$PBR" && mkdir -p docs/handoff \
    && printf '# s1\nSteps: S1 of docs/pd-2026-11-20.md\nShip: docs/pd-2026-11-20.md S1\n' > docs/handoff/2026-11-20-pd-s1.md \
    && git add -A && git commit -qm "Seed: pd-s1" \
    && if [ "$3" = 1 ]; then echo half > half.py && git add half.py && git commit -qm "S1: the first half (pd S1)"; fi \
    && git push -q origin "$PBR" && git checkout -q main \
    && if [ "$3" = 1 ]; then git merge -q --ff-only "$PBR" && git rm -q docs/handoff/2026-11-20-pd-s1.md \
         && git commit -qm "drop the brief" && git push -q origin HEAD:main; fi )
  printf '#!/bin/sh\necho "{\\"entries\\": []}"\n' > "$PD/dq"; chmod +x "$PD/dq"
  python3 "$B/shipqueue.py" queue docs/pd-2026-11-20.md --repo "$PD/r" --dry-run --dispatch "$PD/dq" > "$T/out" 2>&1
}
for st in "part done 2026-11-21 @BR@ — the rest is open" "in progress — @BR@" "blocked 2026-11-21 @BR@ — waits on a vendor"; do
  pdrepo "$(printf '%s' "$st" | tr -dc a-z | head -c 12)" "$st" 1
  check "$(python3 "$B/landed.py" judge "$T/pd-$(printf '%s' "$st" | tr -dc a-z | head -c 12)/r" "$PBR" >/dev/null; echo $?)" "0" "  (${st%% —*}: S1's branch landed)"
  check "$(grep -cE '^ +S1 +done' "$T/out")" "0" "  ${st%% —*}: S1 is not read as done"
  has "$T/out" "and its branch landed: mark it done, or seed its rest and stamp the step with that branch" "  ${st%% —*}: S1 held, saying how to go on"
  check "$(grep -cE '^ +S2 +seed' "$T/out")" "0" "  ${st%% —*}: S2 is not seeded before S1's rest"
done
pdrepo blockedseed "blocked 2026-11-21 @BR@ — waits on a vendor" 0
check "$(grep -cE '^ +S1 +(queue|put)' "$T/out")" "0" "a blocked step whose seed has no entry is not put again, attended"
has "$T/out" "S1 is blocked: unblock it in the doc" "  held, saying so"
check "$(grep -cE '^ +S2 +seed' "$T/out")" "0" "  and S2 waits with it"
echo "dispatch --cancel of a ship step says what keeps it cancelled, read from the branch's own brief (the narrow round's pick A)"
CR="$T/pd-blockedseed/r"
( cd "$CR" && mkdir -p docs/handoff && printf '# other\nShip: `docs/other-2026-11-01.md` S9\n' > docs/handoff/2026-11-01-other-s9.md \
  && git add -A && git commit -qm "a stray brief on main" && git push -q origin HEAD:main \
  && git checkout -q -b claude/h/2026-11-22-unrelated && echo u > u.txt && git add u.txt && git commit -qm "unrelated" \
  && git push -q origin claude/h/2026-11-22-unrelated && git checkout -q main )
"$B/dispatch" "$PBR" --cancel --repo "$CR" > "$T/cancel.out" 2>&1
has "$T/cancel.out" "dispatch: $PBR is step S1 of the ship docs/pd-2026-11-20.md: mark it superseded or blocked" "  its own step, never a stray brief's on main"
"$B/dispatch" claude/h/2026-11-22-unrelated --cancel --repo "$CR" > "$T/cancel.out" 2>&1
check "$(grep -c 'of the ship' "$T/cancel.out")" "0" "  an unrelated branch carrying the stray brief: no notice"
check "$(grep -c 'S9' "$T/cancel.out")" "0" "  (the stray brief's step is named nowhere)"

echo "owner picks: flags, origin persistence, exact leases and recovery"
for flag in --step --skip --only --clear-picks; do
  "$B/dispatch" "$flag" S1 --repo "$R" --dry-run > "$T/out" 2>&1
  check "$?" "2" "$flag outside --ship is refused"
  has "$T/out" "require --ship" "  names the required mode"
done
"$B/dispatch" --ship docs/fork-2026-11-20.md --repo "$R" --only S999 --dry-run > "$T/out" 2>&1
check "$?" "2" "--ship forwards owner picks for validation"
has "$T/out" "unknown step ids" "  unknown id refused"
python3 - "$B" "$T" <<'PY'
import json, os, subprocess, sys
from io import StringIO
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import shipqueue as q

root = Path(sys.argv[2]) / "picks"
root.mkdir()
repo, origin = root / "shop", root / "origin.git"
def g(where, *args, text=None):
    r = subprocess.run(["git", "-C", str(where), *args], input=text, text=True, capture_output=True)
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()
g(root, "init", "-q", "--bare", str(origin))
g(root, "clone", "-q", str(origin), str(repo))
rel = "docs/picks-2026-12-01.md"
(repo / "docs").mkdir()
(repo / rel).write_text('''# Picks
## Action plan
- **S1 — first** — a · session `worker` | project `shop` | — · after: — · lines: 400 · status: not started
- **S2 — second** — b · session `worker` | project `shop` | — · after: S1 · lines: 400 · status: not started
- **S3 — done** — c · session `worker` | project `shop` | — · after: — · status: done
''')
g(repo, "add", ".")
g(repo, "commit", "-qm", "init")
g(repo, "push", "-q", "origin", "main")
dispatch = root / "dispatch"
dispatch.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"entries": []}\'\n')
dispatch.chmod(0o755)
ref = "refs/ship-picks/" + q.picks_name(rel)
tracked = ref.replace("ship-picks/", "ship-picks-origin/")
def plan(**kw):
    return q.plan(repo, rel, dispatch, **kw)
def cli(*flags):
    return q.main(["queue", rel, "--repo", str(repo), "--dispatch", str(dispatch), *flags])
def stop(fn, word):
    try:
        fn()
    except q.Stop as e:
        assert word in str(e), str(e)
    else:
        raise AssertionError("expected refusal: " + word)
def row(rows, sid):
    return q.by(rows, sid)

assert q.picks_name("docs/a/b.lock.md").startswith("docs-a-b-lock-md-")
assert q.picks_name("docs/a/b.md") != q.picks_name("docs/b.md")
# Legacy names collide; migration explicitly creates separate stores and never changes the legacy ref.
collisions = ("docs/a-b-2026-12-01.md", "docs/a/b-2026-12-01.md")
assert q.legacy_picks_name(collisions[0]) == q.legacy_picks_name(collisions[1])
assert q.picks_name(collisions[0]) != q.picks_name(collisions[1])
legacy = {"step": {}, "skip": ["S1"], "only": None}
legacy_ref = "refs/ship-picks/" + q.legacy_picks_name(collisions[0])
blob = g(repo, "hash-object", "-w", "--stdin", text=json.dumps(legacy))
tree = g(repo, "mktree", text="100644 blob %s\tpicks.json\n" % blob)
legacy_tip = g(repo, "commit-tree", tree, text="legacy picks")
g(repo, "push", "-q", "origin", "%s:%s" % (legacy_tip, legacy_ref))
def fetch_picks():
    g(repo, "fetch", "-q", "--prune", "--no-tags", "origin", "+refs/ship-picks/*:refs/ship-picks-origin/*")
fetch_picks()
for doc in collisions:
    stop(lambda: q.read_picks(repo, doc), "ambiguous legacy")
    previous, lease, remote = q.read_picks(repo, doc, clear=True)
    assert previous == legacy and lease == "" and remote
    q.write_picks(repo, doc, q.empty_picks(), lease, remote)
    assert g(origin, "rev-parse", legacy_ref) == legacy_tip
fetch_picks()
selections = ({"step": {}, "skip": ["S2"], "only": None}, {"step": {}, "skip": [], "only": ["S3"]})
for doc, selection in zip(collisions, selections):
    previous, lease, remote = q.read_picks(repo, doc)
    assert previous == q.empty_picks() and lease
    q.write_picks(repo, doc, selection, lease, remote)
fetch_picks()
assert [q.read_picks(repo, doc)[0] for doc in collisions] == list(selections)
other_ref = "refs/ship-picks/" + q.picks_name(collisions[1])
other_tip = g(origin, "rev-parse", other_ref)
previous, lease, remote = q.read_picks(repo, collisions[0], clear=True)
assert previous == selections[0]
q.write_picks(repo, collisions[0], q.empty_picks(), lease, remote)
assert json.loads(g(origin, "show", "refs/ship-picks/%s:picks.json" % q.picks_name(collisions[0]))) == q.empty_picks()
assert g(origin, "rev-parse", other_ref) == other_tip
assert g(origin, "rev-parse", legacy_ref) == legacy_tip
g(repo, "update-ref", "refs/heads/--sweep", "main")
unsupported = ("main", "claude/h/at@mark", "claude/" + "a" * 201)
for branch in unsupported[1:]:
    g(repo, "branch", branch)
for branch in unsupported:
    assert not q.pick_branch_exists(repo, branch)
    assert cli("--dry-run", "--step", "S1=" + branch) == 2
    with patch.object(q, "write_picks") as write, patch.object(q, "put_row") as put:
        assert cli("--step", "S1=" + branch) == 2
        write.assert_not_called()
        put.assert_not_called()
    with patch.object(q, "_git_in") as objects:
        stop(lambda: q.write_picks(repo, rel, {"step": {"S1": branch}, "skip": [], "only": None}, "", True), "grammar")
        objects.assert_not_called()
for flags in (("--only", ""), ("--skip", "S99"), ("--step", "bad"), ("--step", "S1=missing"), ("--step", "S1=--sweep")):
    assert cli("--dry-run", *flags) == 2
assert not g(repo, "for-each-ref", "--format=%(refname)", ref)
assert cli("--dry-run", "--skip", "S1,S2") == 0
assert not g(repo, "for-each-ref", "--format=%(refname)", ref)
# The real pre-push template must accept the store with the agent guard active.
hook = repo / ".git/hooks/pre-push"
hook.write_bytes((Path(sys.argv[1]).parents[1] / "wharf/templates/code/git-hooks/pre-push").read_bytes())
hook.chmod(0o755)
assert cli("--skip", "S1,S2") == 0
sha = g(origin, "rev-parse", ref)
assert g(origin, "rev-list", "--parents", "-1", sha) == sha
assert json.loads(g(origin, "show", ref + ":picks.json"))["skip"] == ["S1", "S2"]
head, rows = plan()
assert head["picks_sha"] == sha and row(rows, "S1")["state"] == "held"
# Host-free pins ({branch, key}): read back as the branch each key is of, from live refs, the archive or this clone's map.
def stored(step, clear=False):
    blob = g(repo, "hash-object", "-w", "--stdin", text=json.dumps({"step": step, "skip": [], "only": None}))
    tree = g(repo, "mktree", text="100644 blob %s\tpicks.json\n" % blob)
    g(repo, "update-ref", tracked, g(repo, "commit-tree", tree, text="picks"))
    return q.read_picks(repo, rel, clear=clear)[0]["step"]
def free(name, rest="x"):
    return {"branch": "claude/host/" + rest, "key": q.siderefs.branch_key(name)}
before = g(repo, "rev-parse", tracked)
made_refs = ["refs/heads/claude/studio/live", "refs/remotes/origin/claude/studio/far", "refs/archive/claude/studio/old",
             "refs/archive/origin/claude/studio/older", "refs/heads/claude/host/taken"]
for made in made_refs:
    g(repo, "update-ref", made, "main")
for name in ("live", "far", "old", "older"):
    assert stored({"S1": free("claude/studio/" + name), "S2": "claude/studio/plain"}) == {
        "S1": "claude/studio/" + name, "S2": "claude/studio/plain"}, name
mapped = repo / ".git/claude/ship-picks.json"
mapped.parent.mkdir(exist_ok=True)
gone = {n: free("claude/%s/gone" % n, "gone") for n in ("studio", "laptop")}
mapped.write_text(json.dumps({gone["studio"]["key"]: "claude/studio/gone"}))
assert stored({"S1": gone["studio"]}) == {"S1": "claude/studio/gone"}
mapped.write_text("torn")
# Two unknown pins of one topic stay two names, a real branch's name is never taken, and each is written back as stored.
lost = {"S1": gone["studio"], "S2": gone["laptop"], "S3": free("claude/studio/taken", "taken"),
        "S4": free("claude/studio/plain", "plain"), "S5": "claude/host/plain"}
names = stored(lost)
assert names == {"S1": "claude/host/gone", "S2": "claude/host/gone-" + gone["laptop"]["key"][:12],
                 "S3": "claude/host/taken-" + lost["S3"]["key"][:12],
                 "S4": "claude/host/plain-" + lost["S4"]["key"][:12], "S5": "claude/host/plain"}, names
# A clear still meets the running entry of a pin no ref here answers.
running = {"branch": "claude/laptop/gone", "repo": str(repo), "state": "running", "running_on": "laptop"}
assert q.pin_conflicts(repo, [running], "S2", None, "", rel, "main", {}, previous=names["S2"])
assert not q.pin_conflicts(repo, [running], "S1", None, "", rel, "main", {}, previous=names["S1"])
# A landed branch whose refs are gone is known by its proof; a ref listing that fails is no "gone".
with patch.object(q.landed, "proofs", return_value={"claude/studio/gone": {}, "checked": 1}):
    assert stored({"S1": gone["studio"]}) == {"S1": "claude/studio/gone"}
with patch.object(q.landed.branches_mod(), "launched_lines", return_value=["claude/studio/gone " + "a" * 40 + " via #1"]):
    assert stored({"S1": gone["studio"]}) == {"S1": "claude/studio/gone"}
# So is one another pin of the store spells out; of one nothing names, the reason says so and shows its key.
assert stored({"S1": "claude/studio/gone", "S2": gone["studio"]})["S2"] == "claude/studio/gone"
assert "no branch known here has its key (%s)" % gone["laptop"]["key"][:12] in q.gone_pin(repo, "S2", names["S2"], rel)
# The queue is asked about a suffixed pin's own topic, never the suffix's.
stored({"S3": lost["S3"]})
asked = []
with patch.object(q, "queue_entries", side_effect=lambda dispatch, r=None, topics=(): asked.extend(topics) or []):
    plan(fetch=False)
assert "taken" in asked and not any(t.startswith("taken-") for t in asked), asked
real_git = q.git
with patch.object(q, "git", side_effect=lambda r, *a, **k: q.subprocess.CompletedProcess(a, 124, "", "timeout")
                  if a[0] == "for-each-ref" and len(a) > 3 else real_git(r, *a, **k)):
    stop(lambda: q.read_picks(repo, rel), "could not list the claude/* refs")
broken = repo / ".git/refs/heads/claude/studio/torn"
broken.write_text("")
stop(lambda: stored({"S1": gone["studio"]}), "could not list the claude/* refs")
# A clear goes on past it, and past a damaged store's pin that is no text; a running entry is met by its key.
odd = stored({"S1": gone["studio"], "S2": "claude/x/\ud800"}, clear=True)["S1"]
assert q.pin_conflicts(repo, [dict(running, branch="claude/studio/gone")], "S1", None, "", rel, "main", {}, previous=odd)
# Where discovery finds that pin's branch again, on the row or among several, the clear leaves its running entry alone.
def cleared(branch, state="queued", among=()):
    row = {"id": "S1", "status": "todo", "state": state, "branch": branch, "topic": ""}
    return q.picks_conflicts(repo, [dict(running, branch="claude/studio/gone")], [row], {}, set(), {"step": {"S1": odd}}, True,
                             {"S1": [("", b) for b in among]}, rel, "main", {})
assert not cleared("claude/studio/gone") and not cleared(None, "held", ["claude/studio/gone", "claude/studio/live"])
assert cleared("claude/studio/live") and cleared(None, "held", ["claude/studio/live"])
# A pin whose branch did list, or another source names, keeps its name on both roads.
mapped.write_text(json.dumps({gone["studio"]["key"]: "claude/studio/gone"}))
for clear in (False, True):
    assert stored({"S1": free("claude/studio/live"), "S2": gone["studio"]}, clear=clear) == {
        "S1": "claude/studio/live", "S2": "claude/studio/gone"}, clear
mapped.write_text("torn")
broken.unlink()
# Damaged local records leave the other sources to answer.
torn = repo / ".git/claude/launched"
torn.write_bytes(b"\xff\n")
mapped.write_text("[" * 200000)
assert stored({"S1": free("claude/studio/live"), "S2": gone["studio"]}) == {"S1": "claude/studio/live", "S2": "claude/host/gone"}
torn.unlink()
proved = q.landed.proofs_file(repo)
kept = proved.read_bytes() if proved.exists() else None
proved.write_text("[" * 200000)
for clear in (False, True):
    assert stored({"S1": free("claude/studio/live")}, clear=clear) == {"S1": "claude/studio/live"}
proved.unlink() if kept is None else proved.write_bytes(kept)
with patch.object(q.landed, "proofs", side_effect=RecursionError):
    assert stored({"S1": free("claude/studio/live")}) == {"S1": "claude/studio/live"}
mapped.write_text("torn")
assert stored(lost) == names and not any(q.pick_branch_exists(repo, n) for n in names.values())
q.write_picks(repo, rel, {"step": names, "skip": [], "only": None}, sha, True)
assert json.loads(g(origin, "show", ref + ":picks.json"))["step"] == lost
g(origin, "update-ref", ref, sha)
# The switch on: every resolved pin goes out host-free, an unresolved one as stored, and this clone's map names each it knew.
switch = Path(os.environ["REGATTA_CONFIG"]) / q.siderefs.SWITCH
switch.write_text("on\n")
known = {"S1": "claude/studio/live", "S2": names["S1"], "S3": "claude/flat"}
stored(lost)
q.write_picks(repo, rel, {"step": known, "skip": ["S2"], "only": None}, sha, True)
sent = json.loads(g(origin, "show", ref + ":picks.json"))
assert sent == {"step": {"S1": free("claude/studio/live", "live"), "S2": lost["S1"], "S3": free("claude/flat", "flat")},
                "skip": ["S2"], "only": None}, sent
assert "studio" not in g(origin, "log", "-1", "--format=%an %ae %cn %ce %B", ref) + json.dumps(sent)
mine = {free("claude/studio/live")["key"]: "claude/studio/live", free("claude/flat")["key"]: "claude/flat"}
assert json.loads(mapped.read_text()) == mine
# A name at the grammar's length limit, longer once `host` stands for its host, is refused, never stored unreadable.
long = "claude/mbp/" + "a" * 196
assert q.dispatch_branch(long)
stop(lambda: q.write_picks(repo, rel, {"step": {"S1": long}, "skip": [], "only": None}, sha, True), "too long to store")
assert json.loads(g(origin, "show", ref + ":picks.json")) == sent
# A pinned branch whose refs are gone still reads by its name here, and a map that does not write stops nothing.
g(repo, "update-ref", "-d", "refs/heads/claude/studio/live")
assert stored(sent["step"])["S1"] == "claude/studio/live"
g(origin, "update-ref", ref, sha)
with patch.object(q.os, "replace", side_effect=OSError("full")):
    q.write_picks(repo, rel, {"step": {"S1": "claude/studio/far"}, "skip": [], "only": None}, sha, True)
assert json.loads(g(origin, "show", ref + ":picks.json"))["step"] == {"S1": free("claude/studio/far", "far")}
assert json.loads(mapped.read_text()) == mine and not list(mapped.parent.glob(".ship-picks*")), list(mapped.parent.iterdir())
switch.unlink()
g(origin, "update-ref", ref, sha)
for bad in ({"branch": "claude/studio/x", "key": "a" * 64}, {"branch": "claude/host/x", "key": "zz"}, {"branch": "claude/host/x"}):
    stop(lambda: stored({"S1": bad, "S2": gone["studio"]}), "unreadable or not a picks commit")
    assert stored({"S1": bad, "S2": gone["studio"]}, clear=True) == {"S2": "claude/host/gone"}
mapped.unlink()
g(repo, "update-ref", tracked, before)
for made in made_refs:
    g(repo, "update-ref", "-d", made)
# A remote read always wins over an unrelated local ref.
g(repo, "update-ref", ref, "main")
assert q.read_picks(repo, rel)[0]["skip"] == ["S1", "S2"]
assert cli("--dry-run", "--clear-picks", "--only", "S3") == 2
head, _ = plan(clear=True)
with patch.object(q, "plan", return_value=(head, [])):
    assert cli("--clear-picks") == 0
assert json.loads(g(origin, "show", ref + ":picks.json")) == q.empty_picks()
assert cli("--only", "S3") == 0
assert plan()[0]["picks"] == {"step": {}, "skip": [], "only": ["S3"]}
# Clearing itself writes the specified empty orphan, with no seed side effect in this unit call.
head, _ = plan(clear=True)
q.write_picks(repo, rel, q.empty_picks(), head["picks_sha"], True)
assert json.loads(g(origin, "show", ref + ":picks.json")) == q.empty_picks()
assert len(g(origin, "rev-list", "--parents", "-1", ref).split()) == 1
# Another writer moves origin after planning: the exact lease refuses, never clobbers.
head, _ = plan()
q.write_picks(repo, rel, {"step": {}, "skip": ["S2"], "only": None}, head["picks_sha"], True)
new_sha = g(origin, "rev-parse", ref)
stop(lambda: q.write_picks(repo, rel, q.empty_picks(), head["picks_sha"], True), "picks moved since this plan")
assert g(origin, "rev-parse", ref) == new_sha
# A host whose git identity is only in the environment (which _git_in drops) writes picks under the store's own.
ident = {k: "env-only" for k in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME")}
ident.update(GIT_AUTHOR_EMAIL="env@example.invalid", GIT_COMMITTER_EMAIL="env@example.invalid",
             GIT_CONFIG_GLOBAL=os.devnull, EMAIL="")
with patch.dict(os.environ, ident):
    q.write_picks(repo, rel, {"step": {}, "skip": ["S1"], "only": None}, new_sha, True)
assert g(origin, "log", "-1", "--format=%an <%ae>", ref) == "%s <%s>" % (q.PICKS_IDENTITY["GIT_AUTHOR_NAME"],
                                                                     q.PICKS_IDENTITY["GIT_AUTHOR_EMAIL"])
new_sha = g(origin, "rev-parse", ref)
# Invalid JSON, a non-commit object and a commit without picks.json all need explicit recovery.
bad_commits = []
for payload in ("{", json.dumps({"step": {"S1": ""}, "skip": [], "only": None}),
                json.dumps({"step": {"S1": "main"}, "skip": [], "only": None})):
    blob = g(repo, "hash-object", "-w", "--stdin", text=payload)
    tree = g(repo, "mktree", text="100644 blob %s\tpicks.json\n" % blob)
    bad_commits.append(g(repo, "commit-tree", tree, text="bad picks"))
for obj in (g(repo, "hash-object", "-w", "--stdin", text="bad"), g(repo, "rev-parse", "main"), *bad_commits):
    g(repo, "push", "-q", "origin", "+%s:%s" % (obj, ref))
    stop(plan, "--clear-picks")
    head, _ = plan(clear=True)
    assert head["picks_sha"] == obj
    q.write_picks(repo, rel, q.empty_picks(), obj, True)
    assert plan()[0]["picks"] == q.empty_picks()
# An installed older hook refuses: no bypass, no seed call, actionable hint.
hook.write_text('#!/bin/sh\nexit 1\n')
before = g(origin, "rev-parse", ref)
assert cli("--skip", "S1,S2") == 2
assert g(origin, "rev-parse", ref) == before
hook.unlink()
# A pin settles discovery; a kept pin that disappears holds instead of seeding.
pin = "claude/h/2026-12-01-picked"
g(repo, "checkout", "-qb", pin)
(repo / "work").write_text("work")
g(repo, "add", ".")
g(repo, "commit", "-qm", "work")
g(repo, "push", "-q", "origin", pin)
g(repo, "checkout", "-q", "main")
head, rows = plan(pins=["S1=" + pin], skip=["S2"])
assert row(rows, "S1")["branch"] == pin
q.write_picks(repo, rel, head["picks"], head["picks_sha"], True)
g(repo, "branch", "-D", pin)
g(origin, "update-ref", "-d", "refs/heads/" + pin)
head, rows = plan()
assert row(rows, "S1")["state"] == "held" and "branch is gone" in row(rows, "S1")["why"]
stop(lambda: plan(pins=["S1=" + pin]), "branch does not exist")
# Queue conflicts name the entry and dependents, and stop before the picks push.
g(repo, "branch", pin)
other, namesake = root / "other", root / "nested/shop"
g(root, "init", "-q", str(other))
namesake.parent.mkdir()
g(root, "init", "-q", str(namesake))
alias = root / "shop-link"
alias.symlink_to(repo, target_is_directory=True)
HEX = "%032x"   # an entry's id as dispatch-queue writes it: no cancel takes it, so no line may print it
entries = [{"repo": str(repo), "branch": "claude/h/other", "topic": "picks-s1", "id": HEX % 1, "state": "queued"},
           {"repo": str(repo), "branch": "claude/h/later", "topic": "picks-s2", "id": HEX % 2, "state": "queued",
            "after": [{"branch": "claude/h/other"}]},
           {"repo": str(repo), "branch": "claude/h/last", "topic": "another", "id": HEX % 3, "state": "queued",
            "after": [{"branch": "claude/h/later"}]},
           {"repo": "other", "branch": "claude/h/cross", "topic": "cross", "id": HEX % 4, "state": "queued",
            "after": [{"repo": "shop", "branch": "claude/h/other"}]},
           {"repo": str(other), "branch": "claude/h/alias", "topic": "alias", "id": HEX % 5, "state": "queued",
            "after": [{"repo": str(alias), "branch": "claude/h/other"}]},
           {"repo": str(repo), "branch": "claude/h/cross-end", "topic": "end", "id": HEX % 6, "state": "queued",
            "after": [{"repo": "other", "branch": "claude/h/cross"}]},
           {"repo": str(repo), "branch": "claude/h/unrelated", "topic": "unrelated", "id": HEX % 7, "state": "queued",
            "after": [{"repo": "other", "branch": "claude/h/other"}]},
           {"repo": str(other), "branch": "claude/h/other", "topic": "picks-s1", "id": HEX % 8, "state": "queued"},
           {"repo": str(namesake), "branch": "claude/h/same-name", "topic": "picks-s1", "id": HEX % 9, "state": "queued"}]
with patch.object(q, "queue_entries", return_value=entries), patch.object(q.landed, "_projects", return_value=root):
    with patch.object(sys, "stderr", StringIO()) as err:
        assert cli("--dry-run", "--step", "S1=" + pin) == 0
    warning = err.getvalue()
    before = g(origin, "rev-parse", ref)
    head, _ = plan(pins=["S1=" + pin])
    assert len(head["conflicts"]) == 1
    for text in (warning, head["conflicts"][0]):
        assert "entry of claude/h/other; cancel that entry and dependents " in text, text
        named = text.split("dependents ", 1)[1].split(" first ", 1)[0].split(", ")
        assert named == sorted([str(other) + ":claude/h/alias", "claude/h/cross-end", "claude/h/last", "claude/h/later",
                                "other:claude/h/cross"]), named
        assert "0" * 20 not in text, text
    assert cli("--step", "S1=" + pin) == 2
    assert g(origin, "rev-parse", ref) == before
# Queue repo words are paths, independent of the narrower --after grammar.
with patch.object(q.landed, "_projects", return_value=root):
    for word in ("my shop", "my@shop", "my-shop"):
        target = root / word
        g(root, "init", "-q", str(target))
        old = "claude/h/old"
        jobs = [{"repo": word, "branch": old, "topic": "manual", "id": "word-active", "state": "running"},
                {"repo": "other", "branch": "claude/h/consumer", "id": "word-consumer", "state": "queued",
                 "after": [{"repo": word, "branch": old}]},
                {"repo": word, "branch": "claude/h/unrelated", "id": "word-unrelated", "state": "queued",
                 "after": [{"repo": "other", "branch": old}]}]
        conflicts = q.pin_conflicts(target, jobs, "S1", pin, "picks-s1", rel, "main", {}, previous=old)
        assert len(conflicts) == 1 and "entry of %s;" % old in conflicts[0], conflicts
        assert "dependents other:claude/h/consumer first" in conflicts[0], conflicts
# A stored pin is the association even when its active branch has no naming brief or commit.
g(repo, "checkout", "-q", pin)
(repo / "docs/handoff").mkdir()
(repo / "docs/handoff/2026-12-01-picked.md").write_text("# picked\nSteps: S1 of %s\n" % rel)
g(repo, "add", ".")
g(repo, "commit", "-qm", "Seed: picked")
g(repo, "checkout", "-q", "main")
manual = "claude/h/2026-12-01-manual"
g(repo, "checkout", "-qb", manual, "main")
(repo / "manual.txt").write_text("work")
g(repo, "add", ".")
g(repo, "commit", "-qm", "manual work")
g(repo, "checkout", "-q", "main")
assert not q.names_step(repo, manual, "manual", rel, "S1")
head, _ = plan(pins=["S1=" + manual])
q.write_picks(repo, rel, head["picks"], head["picks_sha"], True)
entries = [{"repo": str(repo), "branch": manual, "topic": "manual", "id": "manual-active", "state": "running"}]
with patch.object(q, "queue_entries", return_value=entries):
    head, rows = plan()
    assert row(rows, "S1")["state"] == "queued" and row(rows, "S1")["branch"] == manual
    picked_tip = g(repo, "rev-parse", pin)
    g(repo, "branch", "-D", pin)
    head, rows = plan(clear=True)
    assert row(rows, "S1")["state"] == "seed" and "entry of %s;" % manual in head["conflicts"][0]
    assert head["picks"] == q.empty_picks()
    with patch.object(sys, "stderr", StringIO()) as err:
        assert cli("--dry-run", "--clear-picks") == 0
    assert "--clear-picks" in err.getvalue() and "entry of %s;" % manual in err.getvalue()
    before = g(origin, "rev-parse", ref)
    with patch.object(q, "write_picks") as write, patch.object(q, "put_row") as put:
        assert cli("--clear-picks") == 2
        write.assert_not_called()
        put.assert_not_called()
    assert g(origin, "rev-parse", ref) == before
    g(repo, "branch", pin, picked_tip)
    head, rows = plan(pins=["S1=" + pin])
    assert row(rows, "S1")["state"] == "put" and "entry of %s;" % manual in head["conflicts"][0]
    with patch.object(sys, "stderr", StringIO()) as err:
        assert cli("--dry-run", "--step", "S1=" + pin) == 0
    assert "entry of %s;" % manual in err.getvalue()
    before = g(origin, "rev-parse", ref)
    with patch.object(q, "write_picks") as write, patch.object(q, "put_row") as put:
        assert cli("--step", "S1=" + pin) == 2
        write.assert_not_called()
        put.assert_not_called()
    assert g(origin, "rev-parse", ref) == before
    entries[0]["state"] = "ended"
    assert plan(pins=["S1=" + pin])[0]["conflicts"] == []
    assert plan(clear=True)[0]["conflicts"] == []
    # A payload that fails validation still names the pins it holds: clear checks each before it seeds, whether the
    # store is this document's own or a legacy one, and an ended entry releases it.
    own_tip, legacy_own = g(origin, "rev-parse", ref), "refs/ship-picks/" + q.legacy_picks_name(rel)
    mixed = ({"step": {"S1": manual, "S2": "main"}, "skip": [], "only": None},
             {"step": {"S1": manual, "S2": None}, "skip": [], "only": None},
             {"step": {"S1": manual}, "skip": "S2", "only": []},
             {"step": {"S1": manual}})
    for where in (legacy_own, ref):
        if where == legacy_own:
            g(origin, "update-ref", "-d", ref)
        for payload in mixed:
            blob = g(repo, "hash-object", "-w", "--stdin", text=json.dumps(payload))
            tree = g(repo, "mktree", text="100644 blob %s\tpicks.json\n" % blob)
            g(repo, "push", "-q", "origin", "+%s:%s" % (g(repo, "commit-tree", tree, text="mixed picks"), where))
            stop(plan, "--clear-picks")
            entries[0]["state"] = "running"
            head, rows = plan(clear=True)
            assert row(rows, "S1")["state"] in ("seed", "put") and len(head["conflicts"]) == 1, (where, payload, head)
            assert "entry of %s;" % manual in head["conflicts"][0] and head["picks"] == q.empty_picks()
            with patch.object(q, "write_picks") as write, patch.object(q, "put_row") as put:
                assert cli("--clear-picks") == 2
                write.assert_not_called()
                put.assert_not_called()
            entries[0]["state"] = "ended"
            assert plan(clear=True)[0]["conflicts"] == []
        g(origin, "update-ref", "-d", where)
    g(repo, "push", "-q", "origin", "%s:%s" % (own_tip, ref))
    assert plan()[0]["picks"]["step"] == {"S1": manual}
# An S2 branch stacked on S1's naming commit owns only the steps its own brief names.
left, right = "claude/h/2026-12-01-left", "claude/h/2026-12-01-right"
g(repo, "checkout", "-qb", left, "main")
(repo / "docs/handoff").mkdir()
(repo / "docs/handoff/2026-12-01-left.md").write_text("# left\nSteps: S1 of %s\n" % rel)
g(repo, "add", ".")
g(repo, "commit", "-qm", "Build S1 of %s" % rel)
g(repo, "checkout", "-qb", right)
(repo / "docs/handoff/2026-12-01-right.md").write_text("# right\nSteps: S2 of %s\n" % rel)
g(repo, "add", ".")
g(repo, "commit", "-qm", "Seed: right")
g(repo, "checkout", "-q", "main")
assert q.names_step(repo, left, "left", rel, "S1")
assert not q.names_step(repo, right, "right", rel, "S1", own_only=True)
found = q.messages_naming(repo, q.branch_refs(repo), rel, "main")
assert {b for _, b in found["S1"]} == {left}
entries = [{"repo": str(repo), "branch": right, "topic": "right", "id": "right-queued", "state": "queued"}]
with patch.object(q, "queue_entries", return_value=entries):
    head, rows = plan(pins=["S1=" + left])
    assert head["conflicts"] == [] and row(rows, "S2")["state"] == "queued"
    with patch.object(sys, "stderr", StringIO()) as err:
        assert cli("--dry-run", "--step", "S1=" + left) == 0
    assert not err.getvalue()
    assert cli("--step", "S1=" + left) == 0
    head, _ = plan()
    assert head["picks"]["step"]["S1"] == left and head["conflicts"] == []
    with patch.object(q, "write_picks") as write:
        assert cli() == 0
        write.assert_not_called()
print("  ok   previous markerless pins, own-step commit attribution and repository-qualified dependents")
for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "AUTOFINISH_CALLER_UNATTENDED"):
    with patch.dict(os.environ, {marker: "1"}):
        assert cli("--clear-picks") == 2
        assert cli("--dry-run", "--clear-picks") == 0
# The build review's fixtures (fix round 1): each in a repo of its own, the doc on main and stores by the real push.
def shop(name, status):
    """(repo, origin) with a doc of S1..Sn, STATUS a list of status texts; each step from S2 waits on none."""
    far, r = root / (name + ".git"), root / name
    g(root, "init", "-q", "--bare", str(far))
    g(root, "clone", "-q", str(far), str(r))
    (r / "docs/handoff").mkdir(parents=True)
    stamp(r, status)
    return r, far
def stamp(r, status, ids=None):
    g(r, "checkout", "-q", "-B", "main")
    (r / rel).write_text("# Picks\n## Action plan\n" + "".join(
        "- **%s — step** — a · session `worker` | project `%s` | — · after: — · lines: 400 · status: %s\n" % (i, r.name, st)
        for i, st in zip(ids or ["S%d" % n for n in range(1, 9)], status)))
    g(r, "add", ".")
    g(r, "commit", "-qm", "doc")
    g(r, "push", "-q", "origin", "main")
def branch(r, topic, brief, *msgs, day="2026-12-01"):
    """A pushed branch from main: a Seed commit holding BRIEF (None: none), then one work commit per message."""
    name = "claude/h/%s-%s" % (day, topic)
    g(r, "checkout", "-q", "-b", name, "main")
    if brief:
        (r / "docs/handoff").mkdir(exist_ok=True)
        (r / ("docs/handoff/%s-%s.md" % (day, topic))).write_text("# %s\n%s\n" % (topic, brief))
        g(r, "add", ".")
        g(r, "commit", "-qm", "Seed: " + topic)
    for i, msg in enumerate(msgs):
        (r / ("%s-%d.txt" % (topic, i))).write_text(msg)
        g(r, "add", ".")
        g(r, "commit", "-qm", msg)
    g(r, "push", "-q", "origin", name)
    g(r, "checkout", "-q", "main")
    return name
def keep(r, **picks):
    _, tip, remote = q.read_picks(r, rel, clear=True)
    q.write_picks(r, rel, dict(q.empty_picks(), **picks), tip, remote)
def job(r, b, name="run-1", **more):
    return dict({"repo": str(r), "branch": b, "topic": b.split("-", 3)[3], "id": name, "state": "running"}, **more)
def look(r, jobs=(), **kw):
    with patch.object(q, "queue_entries", return_value=list(jobs)):
        head, rows = q.plan(r, rel, dispatch, **kw)
    return head["conflicts"], {x["id"]: (x["state"], x["branch"]) for x in rows}
steps_of = "Steps: %s of " + rel

# A branch that built a step before its brief moved on is still that step's, on the status and own-topic roads.
r, _ = shop("multi", ["not started", "not started"])
multi = branch(r, "multi", steps_of % "S1", "Build S1 of " + rel, "Build S2 of " + rel)
own = branch(r, "picks-s1", steps_of % "S2", "work (picks S1)")
stamp(r, ["not started", "wip " + multi])
_, rows = look(r)
assert rows["S1"] == ("live", own) and rows["S2"] == ("live", multi), rows
# A typed pin elsewhere meets that branch's running entry, though its brief has moved on: discovery's branch is the
# pin's conflict evidence (the build review's round 1).
other = branch(r, "other", None, "work")
found, rows = look(r, [job(r, multi)], pins=["S2=" + other])
assert rows["S2"][1] == other and len(found) == 1 and "--step S2=%s" % other in found[0], (found, rows)
assert "entry of %s;" % multi in found[0], found
assert look(r, [job(r, multi, state="ended")], pins=["S2=" + other])[0] == []
assert look(r, [job(r, multi)], pins=["S2=" + multi])[0] == []

# Another doc of the slug shares the topic, not the step; a branch that says nothing still conflicts.
r, _ = shop("slug", ["not started"])
manual = branch(r, "manual", None, "work")
foreign = branch(r, "picks-s1", "Steps: S1 of docs/picks-2026-11-01.md", "Build S1 of docs/picks-2026-11-01.md", day="2026-11-01")
silent = branch(r, "picks-s1", None, "work", day="2026-11-02")
assert look(r, [job(r, foreign)], pins=["S1=" + manual])[0] == []
assert len(look(r, [job(r, silent)], pins=["S1=" + manual])[0]) == 1

# A clear leaves a running step alone where discovery finds its branch again, or holds it naming that branch.
r, _ = shop("clear", ["not started", "not started", "not started"])
own = branch(r, "picks-s1", steps_of % "S1", "work")
one, two = (branch(r, t, steps_of % "S3", "work") for t in ("one", "two"))
keep(r, step={"S1": own, "S3": one}, skip=["S2"])
found, rows = look(r, [job(r, own), job(r, one, "run-3")], clear=True)
assert found == [] and rows["S1"] == ("queued", own) and rows["S2"][0] == "seed" and rows["S3"][0] == "held", (found, rows)

# A done step's kept pin stops no later run; a pin of a step the doc dropped is named, and checked by the clear.
r, _ = shop("ended", ["done", "not started"])
manual, fix = branch(r, "manual", None, "work"), branch(r, "followup", steps_of % "S1", "work")
keep(r, step={"S1": manual})
found, rows = look(r, [job(r, fix)])
assert found == [] and rows["S1"][0] == "done" and rows["S2"][0] == "seed", (found, rows)
stamp(r, ["not started", "not started"], ids=["S2", "S3"])
stop(lambda: look(r), "no longer has: use --clear-picks, which resets every pick and at once queues")
stop(lambda: look(r, skip=["S9"]), "unknown step ids or empty --only: S9")
found, rows = look(r, [job(r, manual)], clear=True)
assert len(found) == 1 and "entry of %s;" % manual in found[0] and rows["S3"][0] == "seed", (found, rows)

# A queue store that did not read stops the run where it may hold a pinned branch discovery never names.
torn = root / "torn"
torn.write_text("#!/bin/sh\nprintf '%%s\\n' '%s'\n" % json.dumps(
    {"entries": [], "bad_stores": [{"store": "local", "keys": ["ended--manual"]}]}))
torn.chmod(0o755)
stop(lambda: q.plan(r, rel, torn, clear=True), "the queue did not read")

# A kept pin held only by its predecessor starts nothing, so it stops no other step; typed, it is still refused.
r, _ = shop("waits", ["blocked", "not started", "not started"])
(r / rel).write_text((r / rel).read_text().replace("**S2 — step** — a · session `worker` | project `waits` | — · after: —",
                                                  "**S2 — step** — a · session `worker` | project `waits` | — · after: S1"))
g(r, "commit", "-qam", "S2 after S1")
g(r, "push", "-q", "origin", "main")
mine, rival = branch(r, "mine", steps_of % "S2"), branch(r, "rival", steps_of % "S2", "work")
keep(r, step={"S2": mine})
with patch.object(q, "unattended", return_value=False):
    found, rows = look(r, [job(r, rival)])
    assert found == [] and rows["S2"] == ("held", mine) and rows["S3"][0] == "seed", (found, rows)
    assert len(look(r, [job(r, rival)], pins=["S2=" + mine])[0]) == 1

# A pin decides its step until it is replaced: once its branch landed or is gone the step is held, never sent back to
# the branch an older status line names, and the line says how to go on.
r, far = shop("rest", ["not started", "not started"])
old = branch(r, "old", steps_of % "S1")
first = branch(r, "first", steps_of % "S1", "work")
stamp(r, ["wip " + old, "not started"])
keep(r, step={"S1": first})
def why(jobs=()):
    with patch.object(q, "queue_entries", return_value=list(jobs)), patch.object(q, "unattended", return_value=False):
        head, rows = q.plan(r, rel, dispatch)
    return head["conflicts"], row(rows, "S1")["state"], row(rows, "S1")["why"], row(rows, "S2")["state"]
assert look(r)[1]["S1"] == ("live", first)
g(r, "merge", "-q", "--squash", first)
g(r, "commit", "-qm", "land first")
g(r, "push", "-q", "origin", "main")
q.landed.reset()   # its heads are kept for a process, and each real run is one
rest = branch(r, "rest", steps_of % "S1", "more work")
found, state, said, after = why([job(r, rest)])
assert (found, state, after) == ([], "held", "seed") and "its branch landed: mark it done" in said, (found, state, said, after)
assert "--step S1=<new>" in said and "clear-picks" not in said
assert look(r, [job(r, rest)], pins=["S1=" + rest])[1]["S1"] == ("queued", rest)
g(r, "branch", "-D", first)
g(far, "update-ref", "-d", "refs/heads/" + first)
with patch.object(q, "landed_verdict", side_effect=lambda repo, b: "landed" if b == first else "unknown"):
    _, state, said, _ = why()
assert state == "held" and "landed and is gone: mark it done" in said and "clear-picks" not in said, said
with patch.object(q, "landed_verdict", return_value="unknown"):
    _, state, said, _ = why()
assert state == "held" and "branch is gone here and on origin" in said and "at once queues" in said, said
print("  ok   built steps found, conflicts only where a step would start twice, landed and gone pins")
# Prune a removed origin pick even when a local ref still exists.
g(origin, "update-ref", "-d", ref)
assert plan()[0]["picks"] == q.empty_picks()
assert not g(repo, "for-each-ref", "--format=%(refname)", tracked)
# No origin: local compare-and-swap uses the same empty-store format.
g(repo, "remote", "remove", "origin")
head, _, remote = q.read_picks(repo, rel, clear=True)
assert not remote
sha = g(repo, "rev-parse", ref)
q.write_picks(repo, rel, head, sha, False)
assert q.read_picks(repo, rel)[0] == q.empty_picks()
stop(lambda: q.write_picks(repo, rel, head, sha, False), "could not write")
print("  ok   owner picks persistence, recovery, leases, pins and conflicts")
PY
check "$?" "0" "owner picks regression cases"

echo "shared-branch plan grouping: --skip, --only, --step, ship_sizes and unstamped landed siblings (S5)"
python3 - "$B" "$T" <<'PY'
import json, subprocess, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import shipqueue as q

root = Path(sys.argv[2]) / "s5-groups"
root.mkdir()
dispatch = root / "dispatch"
dispatch.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"entries": []}\'\n')
dispatch.chmod(0o755)
rel = "docs/grp-2026-12-22.md"

def g(where, *args):
    r = subprocess.run(["git", "-C", str(where), *args], text=True, capture_output=True)
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()

def make_repo(name, steps_md):
    far, repo = root / (name + ".git"), root / name
    g(root, "init", "-q", "--bare", str(far))
    g(root, "clone", "-q", str(far), str(repo))
    (repo / "docs/handoff").mkdir(parents=True)
    (repo / rel).write_text("# Grp\n## Action plan\n" + steps_md)
    g(repo, "add", ".")
    g(repo, "commit", "-qm", "init")
    g(repo, "push", "-q", "origin", "main")
    return repo, far

def make_branch(repo, topic, brief=None, work=None, day="2026-12-22"):
    name = "claude/h/%s-%s" % (day, topic)
    g(repo, "checkout", "-q", "-b", name, "main")
    if brief is not None:
        (repo / "docs/handoff").mkdir(exist_ok=True)
        (repo / ("docs/handoff/%s-%s.md" % (day, topic))).write_text("# %s\n%s\n" % (topic, brief))
        g(repo, "add", ".")
        g(repo, "commit", "-qm", "Seed: " + topic)
    if work is not None:
        (repo / ("%s.txt" % topic)).write_text(work)
        g(repo, "add", ".")
        g(repo, "commit", "-qm", work)
    g(repo, "push", "-q", "origin", name)
    g(repo, "checkout", "-q", "main")
    return name

def run_plan(repo, entries=(), **kw):
    with patch.object(q, "queue_entries", return_value=list(entries)):
        return q.plan(repo, rel, dispatch, **kw)

# 1. branch_groups: groups open rows backed by an existing branch (excluding done and tentative seed rows).
g_rows = [
    {"id": "S1", "branch": "claude/h/a", "state": "done"},
    {"id": "S2", "branch": "claude/h/a", "state": "put"},
    {"id": "S3", "branch": None, "state": "held"},
    {"id": "S4", "branch": "claude/h/a", "state": "queued"},
    {"id": "S5", "branch": "claude/h/a", "state": "seed"},
    {"id": "S6", "branch": "claude/h/b", "state": "seed"},
]
groups = q.branch_groups(g_rows)
assert list(groups) == ["claude/h/a"], groups
assert [[r["id"] for r in groups[k]] for k in groups] == [["S2", "S4"]], groups

# 2. Shared two-step branch across put, queued and live states: skip-all, only-all, skip-split, only-split.
def doc_4(proj):
    return (
        "- **S1 — first** — a · session `worker` | project `%s` | — · after: — · lines: 400 · status: not started\n"
        "- **S2 — second** — b · session `worker` | project `%s` | — · after: S1 · lines: 400 · status: not started\n"
        "- **S3 — after** — c · session `worker` | project `%s` | — · after: S2 · lines: 400 · status: not started\n"
        "- **S4 — free** — d · session `worker` | project `%s` | — · after: — · lines: 400 · status: not started\n"
    ) % (proj, proj, proj, proj)
repo, _ = make_repo("matrix", doc_4("matrix"))
shared = make_branch(repo, "shared", "Steps: S1, S2 of " + rel)
by = lambda rows, sid: q.by(rows, sid)

# Put (unqueued shared seed): baseline, skip-all, only-all, skip-split (owner & sibling), only-split (owner & sibling).
_, rows = run_plan(repo)
assert (by(rows, "S1")["state"], by(rows, "S2")["state"], by(rows, "S3")["state"], by(rows, "S4")["state"]) == (
    "put", "queued", "seed", "seed")
assert by(rows, "S2")["why"] == "built on S1's branch"

_, rows = run_plan(repo, skip=["S1,S2"])
for sid in ("S1", "S2"):
    assert by(rows, sid)["state"] == "held" and by(rows, sid)["branch"] == shared and by(rows, sid)["why"] == "--skip " + sid
assert by(rows, "S3")["state"] == "held" and "waits on S2, held" in by(rows, "S3")["why"]
assert by(rows, "S4")["state"] == "seed"

_, rows = run_plan(repo, only=["S4"])
for sid in ("S1", "S2"):
    assert by(rows, sid)["state"] == "held" and by(rows, sid)["why"] == "--only excludes " + sid
assert by(rows, "S3")["state"] == "held" and by(rows, "S4")["state"] == "seed"

for kw, flag_word in (({"skip": ["S1"]}, "--skip S1"), ({"skip": ["S2"]}, "--skip S2"),
                      ({"only": ["S1", "S3"]}, "--only excludes S2"), ({"only": ["S2", "S3"]}, "--only excludes S1")):
    _, rows = run_plan(repo, **kw)
    for sid in ("S1", "S2"):
        r = by(rows, sid)
        assert r["state"] == "held" and r["branch"] == shared, (kw, r)
        assert "splits shared branch" in r["why"] and r["why"].startswith(flag_word), (kw, r)
    assert by(rows, "S3")["state"] == "held" and "waits on S2, held" in by(rows, "S3")["why"], (kw, by(rows, "S3"))

# Three-step shared put with combined --skip and --only split.
repo3, _ = make_repo("tri", (
    "- **S1 — a** — a · session `worker` | project `tri` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — b** — b · session `worker` | project `tri` | — · after: S1 · lines: 400 · status: not started\n"
    "- **S3 — c** — c · session `worker` | project `tri` | — · after: S2 · lines: 400 · status: not started\n"
))
make_branch(repo3, "tri", "Steps: S1, S2, S3 of " + rel)
_, rows3 = run_plan(repo3, skip=["S2"], only=["S1,S2"])
for sid in ("S1", "S2", "S3"):
    r = by(rows3, sid)
    assert r["state"] == "held" and "--skip S2" in r["why"] and "--only excludes S3" in r["why"] and "splits shared branch" in r["why"], r

# Queued and live shared branches: never held or cancelled, explanatory note on every split/exclusion.
q_entry = [{"repo": str(repo), "branch": shared, "topic": "shared", "id": "q-shared", "state": "queued"}]
for mode, entries in (("queued", q_entry), ("live", ())):
    if mode == "live":
        g(repo, "checkout", "-q", shared)
        (repo / "work.txt").write_text("live work\n")
        g(repo, "add", ".")
        g(repo, "commit", "-qm", "live commit")
        g(repo, "push", "-q", "origin", shared)
        g(repo, "checkout", "-q", "main")
    for kw, expect_split in (({"skip": ["S1,S2"]}, False), ({"only": ["S4"]}, False),
                             ({"skip": ["S2"]}, True), ({"only": ["S1"]}, True)):
        _, rows = run_plan(repo, entries=entries, **kw)
        for sid in ("S1", "S2"):
            r = by(rows, sid)
            assert r["state"] == mode, (mode, kw, r)
            assert "live work is never cancelled" in r["why"], (mode, kw, r)
            if expect_split:
                assert "splits shared branch" in r["why"], (mode, kw, r)
        assert "built on S1's branch" in by(rows, "S2")["why"], (mode, kw, by(rows, "S2"))
        if kw != {"only": ["S4"]} and kw != {"only": ["S1"]}:
            assert by(rows, "S3")["state"] == "seed" and by(rows, "S3")["waits"] == [("S2", shared)], (mode, kw, by(rows, "S3"))

# 3. Persisted selections and --clear-picks on a shared put branch.
repo_p, _ = make_repo("persist", doc_4("persist"))
pshared = make_branch(repo_p, "pshared", "Steps: S1, S2 of " + rel)
def cli_p(*flags):
    return q.main(["queue", rel, "--repo", str(repo_p), "--dispatch", str(dispatch), *flags])
with patch.object(q, "put_row") as put, patch.object(q, "_seed_row", return_value=False) as seed:
    assert cli_p("--skip", "S2") == 0
    put.assert_not_called()
    assert [c.args[2]["id"] for c in seed.call_args_list] == ["S4"]
_, rows = run_plan(repo_p)
assert by(rows, "S1")["state"] == "held" and by(rows, "S2")["state"] == "held" and "splits shared branch" in by(rows, "S1")["why"]
assert by(rows, "S3")["state"] == "held" and by(rows, "S4")["state"] == "seed"
with patch.object(q, "put_row") as put, patch.object(q, "_seed_row", return_value=False):
    assert cli_p("--only", "S1") == 0
    put.assert_not_called()
_, rows = run_plan(repo_p)
# --only does not lift a kept --skip; S3 and S4 are excluded by --only while S1/S2 stay held on the split.
assert by(rows, "S1")["state"] == "held" and by(rows, "S2")["state"] == "held" and "--skip S2" in by(rows, "S1")["why"]
assert by(rows, "S3")["state"] == "held" and by(rows, "S3")["why"] == "--only excludes S3"
with patch.object(q, "put_row") as put, patch.object(q, "_seed_row", return_value=False):
    assert cli_p("--clear-picks") == 0
    assert [c.args[1]["id"] for c in put.call_args_list] == ["S1"]
_, rows = run_plan(repo_p)
assert by(rows, "S1")["state"] == "put" and by(rows, "S2")["state"] == "queued" and by(rows, "S3")["state"] == "seed"
with patch.object(q, "put_row") as put, patch.object(q, "_seed_row", return_value=False):
    assert cli_p("--only", "S1") == 0
    put.assert_not_called()
_, rows = run_plan(repo_p)
assert by(rows, "S1")["state"] == "held" and by(rows, "S2")["state"] == "held" and "--only excludes S2" in by(rows, "S1")["why"]
with patch.object(q, "put_row") as put, patch.object(q, "_seed_row", return_value=False):
    assert cli_p("--clear-picks") == 0
    assert [c.args[1]["id"] for c in put.call_args_list] == ["S1"]
print("  ok   skip-all, skip-split, only-split on put/queued/live, persisted picks and --clear-picks")

# 4. Shared --step pins via holders: single put, no self-wait cycle, picks_conflicts, split on pinned branch.
repo_s, _ = make_repo("pinshared", doc_4("pinshared"))
pin_b = make_branch(repo_s, "manual", "Task: manual work for S1 and S2")
other_b = make_branch(repo_s, "other", "Steps: S2 of " + rel, work="other work")
head, rows = run_plan(repo_s, pins=["S1=" + pin_b, "S2=" + pin_b])
assert head["conflicts"] == []
assert by(rows, "S1")["state"] == "put" and by(rows, "S1")["branch"] == pin_b and by(rows, "S1")["waits"] == []
assert by(rows, "S2")["state"] == "queued" and by(rows, "S2")["branch"] == pin_b and by(rows, "S2")["why"] == "built on S1's branch"
assert by(rows, "S3")["waits"] == [("S2", pin_b)]
# Running cmd_queue puts pin_b once with no self-wait --after pin_b.
puts = []
def rec_put(top, r, disp, failed, size_why=None, doc=""):
    puts.append((r["id"], r["branch"], list(r["waits"])))
with patch.object(q, "put_row", side_effect=rec_put), patch.object(q, "_seed_row", return_value=False), \
     patch.object(q, "refresh_after", return_value=True):
    assert q.main(["queue", rel, "--repo", str(repo_s), "--dispatch", str(dispatch),
                   "--step", "S1=" + pin_b, "--step", "S2=" + pin_b]) == 0
assert puts == [("S1", pin_b, [])], puts
# Splitting the pinned shared branch holds both steps atomically and puts nothing.
head, rows = run_plan(repo_s, skip=["S2"])
assert by(rows, "S1")["state"] == "held" and by(rows, "S2")["state"] == "held" and "splits shared branch" in by(rows, "S1")["why"]
# picks_conflicts: no conflict when pin_b itself is running; conflict when another branch runs for S2; clear checks pin_b.
pin_run = [{"repo": str(repo_s), "branch": pin_b, "topic": "manual", "id": "pin-1", "state": "running"}]
other_run = [{"repo": str(repo_s), "branch": other_b, "topic": "other", "id": "oth-1", "state": "running"}]
assert run_plan(repo_s, entries=pin_run, pins=["S1=" + pin_b, "S2=" + pin_b])[0]["conflicts"] == []
assert len(run_plan(repo_s, entries=other_run, pins=["S1=" + pin_b, "S2=" + pin_b])[0]["conflicts"]) == 1
assert len(run_plan(repo_s, entries=pin_run, clear=True)[0]["conflicts"]) == 2
# One step pinned to a branch discovered for its sibling also shares via holders.
repo_m, _ = make_repo("pinmix", doc_4("pinmix"))
mix_b = make_branch(repo_m, "mix", "Steps: S2 of " + rel)
_, rows = run_plan(repo_m, pins=["S1=" + mix_b])
assert by(rows, "S1")["state"] == "put" and by(rows, "S2")["state"] == "queued" and by(rows, "S2")["branch"] == mix_b
mix_b2 = make_branch(repo_m, "mix2", "Steps: S1 of " + rel)
_, rows = run_plan(repo_m, pins=["S2=" + mix_b2])
assert by(rows, "S1")["state"] == "put" and by(rows, "S1")["branch"] == mix_b2
assert by(rows, "S2")["state"] == "queued" and by(rows, "S2")["branch"] == mix_b2
print("  ok   shared --step pins via holders, single put and picks_conflicts")

# 5. ship_sizes includes "queued" siblings of a put group, skips held and truly-queued/live groups.
repo_sz, _ = make_repo("sizes", (
    "- **S1 — ok** — a · session `worker` | project `sizes` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — big** — b · session `worker` | project `sizes` | — · after: S1 · lines: 1200 · status: not started\n"
    "- **S3 — small** — c · session `worker` | project `sizes` | — · after: S2 · lines: 100 · status: not started\n"
))
sz_b = make_branch(repo_sz, "szboth", "Steps: S1, S2 of " + rel)
head, rows = run_plan(repo_sz)
assert by(rows, "S1")["state"] == "put" and by(rows, "S2")["state"] == "queued"
assert "S2=1200" in head["size_keys"] and "S3=100" in head["size_keys"], head["size_keys"]
# With S3 skipped, S2 (a "queued" sibling of S1's put group) still triggers size_gate.
head, rows = run_plan(repo_sz, skip=["S3"])
assert head["size_keys"] == ["S2=1200"], head["size_keys"]
assert q.main(["queue", rel, "--repo", str(repo_sz), "--dispatch", str(dispatch), "--dry-run", "--skip", "S3"]) == 2
assert q.main(["queue", rel, "--repo", str(repo_sz), "--dispatch", str(dispatch), "--dry-run", "--skip", "S3",
               "--size-why", "shared branch tested"]) == 0
# Holding the put group by split or skip-all removes S2 from size_keys.
assert run_plan(repo_sz, skip=["S2", "S3"])[0]["size_keys"] == []
assert run_plan(repo_sz, skip=["S1,S2,S3"])[0]["size_keys"] == []
# When sz_b is genuinely queued on the fleet queue, S2 is no longer a put sibling.
sz_q = [{"repo": str(repo_sz), "branch": sz_b, "topic": "szboth", "id": "sz-1", "state": "queued"}]
assert run_plan(repo_sz, entries=sz_q, skip=["S3"])[0]["size_keys"] == []
print("  ok   ship_sizes judges put-group siblings and skips held or truly-queued groups")

# 6. Unstamped-landed done owner + wip sibling runs branch_state hold instead of inheriting done.
repo_l, _ = make_repo("landedwip", (
    "- **S1 — first** — a · session `worker` | project `landedwip` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — second** — b · session `worker` | project `landedwip` | — · after: S1 · lines: 400 · status: wip\n"
    "- **S3 — third** — c · session `worker` | project `landedwip` | — · after: S2 · lines: 400 · status: not started\n"
    "- **S4 — fourth** — d · session `worker` | project `landedwip` | — · after: — · lines: 400 · status: not started\n"
))
land_b = make_branch(repo_l, "landboth", "Steps: S1, S2, S4 of " + rel, work="built S1 and part of S2")
g(repo_l, "merge", "-q", "--squash", land_b)
g(repo_l, "commit", "-qm", "land landboth")
g(repo_l, "push", "-q", "origin", "main")
q.landed.reset()
_, rows = run_plan(repo_l)
assert by(rows, "S1")["state"] == "done" and "not stamped" in by(rows, "S1")["why"], by(rows, "S1")
assert by(rows, "S2")["state"] == "held" and "S2 is wip and its branch landed" in by(rows, "S2")["why"], by(rows, "S2")
assert by(rows, "S3")["state"] == "held" and "waits on S2, held" in by(rows, "S3")["why"], by(rows, "S3")
assert by(rows, "S4")["state"] == "done" and "not stamped" in by(rows, "S4")["why"], by(rows, "S4")
# Same with kept --step pins on both S1 and S2.
_, rows = run_plan(repo_l, pins=["S1=" + land_b, "S2=" + land_b])
assert by(rows, "S1")["state"] == "done"
assert by(rows, "S2")["state"] == "held" and "kept --step S2=" in by(rows, "S2")["why"], by(rows, "S2")

# 7. Single-step no-picks invariance (and single-step picks keep seed branch=None / put branch kept).
repo_1, _ = make_repo("single", (
    "- **S1 — seed** — a · session `worker` | project `single` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — put** — b · session `worker` | project `single` | — · after: S1 · lines: 400 · status: not started\n"
    "- **S3 — done** — c · session `worker` | project `single` | — · after: — · lines: 400 · status: done\n"
))
s2_b = make_branch(repo_1, "grp-s2", "Steps: S2 of " + rel)
_, rows = run_plan(repo_1)
assert by(rows, "S1")["state"] == "seed" and by(rows, "S1")["why"] == ""
assert by(rows, "S2")["state"] == "put" and by(rows, "S2")["branch"] == s2_b and by(rows, "S2")["why"] == ""
assert by(rows, "S3")["state"] == "done"
_, rows = run_plan(repo_1, skip=["S1,S2"])
assert by(rows, "S1")["state"] == "held" and by(rows, "S1")["branch"] is None and by(rows, "S1")["why"] == "--skip S1"
assert by(rows, "S2")["state"] == "held" and by(rows, "S2")["branch"] == s2_b and by(rows, "S2")["why"] == "--skip S2"
# 8. Tentative seed branch names colliding with existing live or [gone] put branches never group together.
import datetime
today_str = datetime.date.today().isoformat()
def make_hosted_branch(repo, host_w, topic, brief=None, work=None, push=True):
    name = "claude/%s/%s-%s" % (host_w, today_str, topic)
    g(repo, "checkout", "-q", "-b", name, "main")
    if brief is not None:
        (repo / "docs/handoff").mkdir(exist_ok=True)
        (repo / ("docs/handoff/%s-%s.md" % (today_str, topic))).write_text("# %s\n%s\n" % (topic, brief))
        g(repo, "add", ".")
        g(repo, "commit", "-qm", "Seed: " + topic)
    if work is not None:
        (repo / ("%s.txt" % topic)).write_text(work)
        g(repo, "add", ".")
        g(repo, "commit", "-qm", work)
    if push:
        g(repo, "push", "-q", "-u", "origin", name)
    g(repo, "checkout", "-q", "main")
    return name

# 8a. Live S1 on S2's tentative planned branch name + unstarted oversized S2 (seed) + S3.
repo_c1, _ = make_repo("col1", (
    "- **S1 — first** — a · session `worker` | project `col1` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — big** — b · session `worker` | project `col1` | — · after: S1 · lines: 1200 · status: not started\n"
    "- **S3 — third** — c · session `worker` | project `col1` | — · after: S2 · lines: 400 · status: not started\n"
))
c1_b = make_hosted_branch(repo_c1, q.host_word(repo_c1), "grp-s2", "Steps: S1 of " + rel, work="live S1 work")
_, base1 = run_plan(repo_c1)
assert by(base1, "S1")["state"] == "live" and by(base1, "S2")["state"] == "seed" and by(base1, "S1")["branch"] == by(base1, "S2")["branch"] == c1_b
head, rows = run_plan(repo_c1, skip=["S2"])
assert by(rows, "S1")["state"] == "live" and by(rows, "S1")["why"] == "", by(rows, "S1")
assert by(rows, "S2")["state"] == "held" and by(rows, "S2")["branch"] is None and by(rows, "S2")["why"] == "--skip S2", by(rows, "S2")
assert by(rows, "S3")["state"] == "held" and "waits on S2, held" in by(rows, "S3")["why"], by(rows, "S3")
assert head["size_keys"] == [], head["size_keys"]
head, rows = run_plan(repo_c1, only=["S1"])
assert by(rows, "S1")["state"] == "live" and by(rows, "S1")["why"] == "", by(rows, "S1")
assert by(rows, "S2")["state"] == "held" and by(rows, "S2")["branch"] is None and by(rows, "S2")["why"] == "--only excludes S2"
assert head["size_keys"] == [], head["size_keys"]
head, rows = run_plan(repo_c1, skip=["S1,S2"])
assert by(rows, "S1")["state"] == "live" and by(rows, "S1")["why"] == "--skip S1 (live work is never cancelled)", by(rows, "S1")
assert by(rows, "S2")["state"] == "held" and by(rows, "S2")["branch"] is None and by(rows, "S2")["why"] == "--skip S2"
assert by(rows, "S3")["state"] == "held" and head["size_keys"] == []

# 8b. Seed S1 ahead of live S2 sharing S1's tentative planned branch name.
repo_c2, _ = make_repo("col2", (
    "- **S1 — first** — a · session `worker` | project `col2` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — second** — b · session `worker` | project `col2` | — · after: — · lines: 400 · status: not started\n"
))
c2_b = make_hosted_branch(repo_c2, q.host_word(repo_c2), "grp-s1", "Steps: S2 of " + rel, work="live S2 work")
_, base2 = run_plan(repo_c2)
assert by(base2, "S1")["state"] == "seed" and by(base2, "S2")["state"] == "live" and by(base2, "S1")["branch"] == by(base2, "S2")["branch"] == c2_b
_, rows = run_plan(repo_c2, skip=["S2"])
assert by(rows, "S1")["state"] == "seed" and by(rows, "S1")["why"] == "", by(rows, "S1")
assert by(rows, "S2")["state"] == "live" and by(rows, "S2")["why"] == "--skip S2 (live work is never cancelled)", by(rows, "S2")
_, rows = run_plan(repo_c2, skip=["S1"])
assert by(rows, "S1")["state"] == "held" and by(rows, "S1")["branch"] is None
assert by(rows, "S2")["state"] == "live" and by(rows, "S2")["why"] == "", by(rows, "S2")

# 8c. Seed S1 colliding with [gone] local put branch of S2 (plus dependent S3).
repo_c3, far_c3 = make_repo("col3", (
    "- **S1 — first** — a · session `worker` | project `col3` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — second** — b · session `worker` | project `col3` | — · after: — · lines: 400 · status: not started\n"
    "- **S3 — third** — c · session `worker` | project `col3` | — · after: S2 · lines: 400 · status: not started\n"
))
c3_b = make_hosted_branch(repo_c3, q.host_word(repo_c3), "grp-s1", "Steps: S2 of " + rel)
g(far_c3, "update-ref", "-d", "refs/heads/" + c3_b)
_, base3 = run_plan(repo_c3)
assert by(base3, "S1")["state"] == "seed" and by(base3, "S2")["state"] == "put" and by(base3, "S1")["branch"] == by(base3, "S2")["branch"] == c3_b
_, rows = run_plan(repo_c3, skip=["S1"])
assert by(rows, "S1")["state"] == "held" and by(rows, "S1")["branch"] is None and by(rows, "S1")["why"] == "--skip S1"
assert by(rows, "S2")["state"] == "put" and by(rows, "S2")["branch"] == c3_b and by(rows, "S2")["why"] == "", by(rows, "S2")
assert by(rows, "S3")["state"] == "seed", by(rows, "S3")
_, rows = run_plan(repo_c3, skip=["S2"])
assert by(rows, "S1")["state"] == "seed" and by(rows, "S1")["why"] == "", by(rows, "S1")
assert by(rows, "S2")["state"] == "held" and by(rows, "S2")["branch"] == c3_b and by(rows, "S2")["why"] == "--skip S2"
assert by(rows, "S3")["state"] == "held" and "waits on S2, held" in by(rows, "S3")["why"]
_, rows = run_plan(repo_c3, only=["S2"])
assert by(rows, "S1")["state"] == "held" and by(rows, "S1")["branch"] is None and by(rows, "S1")["why"] == "--only excludes S1"
assert by(rows, "S2")["state"] == "put" and by(rows, "S2")["why"] == ""
print("  ok   unstamped-landed done+wip sibling, seed/branch collision isolation and single-step invariance")
PY
check "$?" "0" "shared-branch plan grouping matrix (S5)"

echo "shared-branch waits, topo order, owner failure propagation and refresh_after (S6)"
python3 "$(dirname "$0")/test_brief_afters.py"
check "$?" "0" "refreshed briefs through dispatch's real After: reader"
python3 "$(dirname "$0")/test_ship_build_waits.py"
check "$?" "0" "foreign build waits stay separate from shared returns"
python3 "$(dirname "$0")/test_ship_launch_guard.py"
check "$?" "0" "the launch guard judges the steps a branch builds as one (S7)"
python3 - "$B" "$T" <<'PY'
import subprocess, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import shipqueue as q

root = Path(sys.argv[2]) / "s6-waits"
root.mkdir()
dispatch = root / "dispatch"
dispatch.write_text('#!/bin/sh\nprintf \'%s\\n\' \'{"entries": []}\'\n')
dispatch.chmod(0o755)
rel = "docs/s6-2026-12-22.md"
by = q.by

def g(where, *args):
    r = subprocess.run(["git", "-C", str(where), *args], text=True, capture_output=True)
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()

def make_repo(name, body):
    far, repo = root / (name + ".git"), root / name
    g(root, "init", "-q", "--bare", str(far))
    g(root, "clone", "-q", str(far), str(repo))
    (repo / "docs/handoff").mkdir(parents=True)
    (repo / rel).write_text(body)
    g(repo, "add", ".")
    g(repo, "commit", "-qm", "init")
    g(repo, "push", "-q", "origin", "main")
    return repo, far

def make_branch(repo, topic, brief, day="2026-12-22", push=True):
    name = "claude/h/%s-%s" % (day, topic)
    g(repo, "checkout", "-q", "-b", name, "main")
    (repo / "docs/handoff").mkdir(parents=True, exist_ok=True)
    (repo / ("docs/handoff/%s-%s.md" % (day, topic))).write_text(brief)
    g(repo, "add", ".")
    g(repo, "commit", "-qm", "Seed: " + topic)
    if push:
        g(repo, "push", "-q", "origin", name)
    g(repo, "checkout", "-q", "main")
    return name

def rw(rows, items=None, slug="s6", fit=None):
    q.resolve_waits(None, "main", slug, rows, {r["id"]: r for r in rows}, items or {}, "", fit=fit)
    return rows

def mk(sid, state, after=(), branch=None, why="", **extra):
    return {"id": sid, "state": state, "after": list(after), "branch": branch, "waits": [], "why": why, **extra}

# 1. Internal waits (bare, qualified, reciprocal) dropped; external waits joined & deduplicated; direct self-wait held.
sh = "claude/h/2026-12-22-shared"
rows = rw([
    mk("S0", "seed", branch="claude/h/2026-12-22-s0"),
    mk("S4", "seed", branch="claude/h/2026-12-22-s4"),
    mk("S1", "put", ["S0"], sh),
    mk("S2", "queued", ["S1", "s6 S1", "S4", "S0"], sh, "built on S1's branch"),
    mk("S3", "seed", ["S1", "S2"], "claude/h/2026-12-22-s3"),
])
assert by(rows, "S1")["state"] == "put" and by(rows, "S2")["state"] == "queued"
assert by(rows, "S1")["waits"] == [("S0", "claude/h/2026-12-22-s0"), ("S4", "claude/h/2026-12-22-s4")]
assert by(rows, "S2")["waits"] == by(rows, "S1")["waits"]
assert by(rows, "S3")["waits"] == [("S1", sh)]   # shared-branch external wait deduplicated

# Reciprocal internal waits resolve cleanly without a false cycle.
rec = rw([mk("S1", "put", ["S2"], sh), mk("S2", "queued", ["S1"], sh, "built on S1's branch")])
assert (by(rec, "S1")["state"], by(rec, "S2")["state"], by(rec, "S1")["waits"]) == ("put", "queued", [])

# Direct self-wait on owner or sibling (bare and qualified) still holds the whole unqueued group.
for after1, after2, want_id in ((["S1"], [], "S1"), ([], ["S2"], "S2"), ([], ["s6 S2"], "S2")):
    sw = rw([mk("S1", "put", after1, sh), mk("S2", "queued", after2, sh, "built on S1's branch"),
             mk("S3", "seed", ["S2"], "claude/h/2026-12-22-s3")])
    assert by(sw, "S1")["state"] == "held" and by(sw, "S2")["state"] == "held"
    assert ("after: %s is no step of the doc" % want_id) in by(sw, "S1")["why"]
    assert by(sw, "S1")["branch"] == sh and by(sw, "S2")["branch"] == sh
    assert by(sw, "S3")["state"] == "held" and "waits on S2, held" in by(sw, "S3")["why"]

# External hold on sibling (unanswered D1) holds unqueued group & dependents, never cancels queued/live group.
d_open = {"D1": {"id": "D1", "answered": False, "reopened": False}}
hu = rw([mk("S1", "put", [], sh), mk("S2", "queued", ["D1"], sh, "built on S1's branch"),
         mk("S3", "seed", ["S1"], "claude/h/2026-12-22-s3")], items=d_open)
assert (by(hu, "S1")["state"], by(hu, "S2")["state"], by(hu, "S3")["state"]) == ("held", "held", "held")
assert "waits on D1, not answered" in by(hu, "S1")["why"] and by(hu, "S2")["why"] == by(hu, "S1")["why"]
for live_st in ("queued", "live"):
    hl = rw([mk("S1", live_st, [], sh), mk("S2", live_st, ["D1"], sh, "built on S1's branch"),
             mk("S3", "seed", ["S2"], "claude/h/2026-12-22-s3")], items=d_open)
    assert (by(hl, "S1")["state"], by(hl, "S2")["state"], by(hl, "S3")["state"]) == (live_st, live_st, "seed")
    assert "waits on D1, not answered" in by(hl, "S1")["why"]

# 2. External cycle through a shared branch holds every member and the external vertex.
cyc = rw([mk("S1", "put", [], sh), mk("S2", "queued", ["S3"], sh, "built on S1's branch"),
          mk("S3", "seed", ["S1"], "claude/h/2026-12-22-s3")])
assert [by(cyc, s)["state"] for s in ("S1", "S2", "S3")] == ["held", "held", "held"]
assert all(by(cyc, s)["why"] == "a cycle in after:" for s in ("S1", "S2", "S3"))
assert by(cyc, "S1")["branch"] == sh and by(cyc, "S2")["branch"] == sh and by(cyc, "S3")["branch"] is None

# 3. Leader/owner holds (#1380): pre-held leader, fit() hold on owner, and back_queued preservation.
ph = rw([mk("S1", "held", [], sh, "owner blocked"), mk("S2", "queued", [], sh, "built on S1's branch"),
         mk("S3", "seed", ["S2"], "claude/h/2026-12-22-s3")])
assert [by(ph, s)["state"] for s in ("S1", "S2", "S3")] == ["held", "held", "held"]
assert by(ph, "S2")["why"] == "owner blocked"

fh = rw([mk("S1", "put", [], sh), mk("S2", "queued", [], sh, "built on S1's branch"),
         mk("S3", "seed", ["S2"], "claude/h/2026-12-22-s3")],
        fit=lambda r: q.hold(r, "fit rejected") if r["id"] == "S1" else None)
assert [by(fh, s)["state"] for s in ("S1", "S2", "S3")] == ["held", "held", "held"]
assert by(fh, "S2")["why"] == "fit rejected"

bq = rw([mk("S1", "held", [], sh, "--skip S1", back_queued=True),
         mk("S2", "queued", [], sh, "built on S1's branch")])
assert (by(bq, "S1")["state"], by(bq, "S2")["state"]) == ("held", "queued")

# Pre-held non-back_queued leader in an after: cycle propagates its hold to synthetic queued siblings,
# while a pre-held back_queued leader in an after: cycle leaves its already-queued sibling queued.
ph_cyc = rw([mk("S1", "held", [], sh, "owner blocked"),
             mk("S2", "queued", ["S3"], sh, "built on S1's branch"),
             mk("S3", "seed", ["S1"], "claude/h/2026-12-22-s3")])
assert [by(ph_cyc, s)["state"] for s in ("S1", "S2", "S3")] == ["held", "held", "held"]
assert by(ph_cyc, "S1")["why"] == "owner blocked" and by(ph_cyc, "S2")["why"] == "owner blocked"
assert by(ph_cyc, "S3")["why"] == "a cycle in after:"
assert by(ph_cyc, "S1")["branch"] == sh and by(ph_cyc, "S2")["branch"] == sh and by(ph_cyc, "S3")["branch"] is None

bq_cyc = rw([mk("S1", "held", [], sh, "--skip S1", back_queued=True),
             mk("S2", "queued", ["S3"], sh, "built on S1's branch"),
             mk("S3", "seed", ["S1"], "claude/h/2026-12-22-s3")])
assert [by(bq_cyc, s)["state"] for s in ("S1", "S2", "S3")] == ["held", "queued", "held"]
assert by(bq_cyc, "S1")["why"] == "--skip S1" and by(bq_cyc, "S2")["why"] == "built on S1's branch"
assert by(bq_cyc, "S3")["why"] == "a cycle in after:"
assert by(bq_cyc, "S1")["branch"] == sh and by(bq_cyc, "S2")["branch"] == sh and by(bq_cyc, "S3")["branch"] is None
print("  ok   resolve_waits: internal drop, self-wait, external join/cycles, leader/fit holds and back_queued")

# 4. Nonadjacent topo order: owner before synthetic sibling and before any dependent of a sibling.
tr = [
    mk("S1", "put", [], sh),
    mk("S2", "seed", [], "claude/h/2026-12-22-s2"),
    mk("S3", "seed", [], "claude/h/2026-12-22-s3"),
    mk("S4", "queued", [], sh, "built on S1's branch"),
]
tr[0]["waits"] = [("S3", "claude/h/2026-12-22-s3")]
tr[1]["waits"] = [("S4", sh)]
tr[3]["waits"] = [("S3", "claude/h/2026-12-22-s3")]
assert [r["id"] for r in q.topo(tr)] == ["S3", "S1", "S4", "S2"], [r["id"] for r in q.topo(tr)]
# Direct topo call with an un-dropped internal wait on owner still puts owner first without cycling.
t_int = [mk("S1", "put", [], sh), mk("S2", "queued", [], sh, "built on S1's branch")]
t_int[0]["waits"] = [("S2", sh)]
assert [r["id"] for r in q.topo(t_int)] == ["S1", "S2"]
print("  ok   topo: nonadjacent shared-branch owners ordered before siblings and dependents")

# 5. cmd_queue owner failures (push, refresh, put, predecessor/seed fail) hold synthetic queued siblings (#1380, A7).
nonadj_doc = (
    "# S6\n## Action plan\n"
    "- **S1 — owner** — a · session `worker` | project `failrepo` | — · after: S3 · lines: 400 · status: not started\n"
    "- **S2 — dep** — b · session `worker` | project `failrepo` | — · after: S4 · lines: 400 · status: not started\n"
    "- **S3 — base** — c · session `worker` | project `failrepo` | — · after: — · lines: 400 · status: not started\n"
    "- **S4 — sib** — d · session `worker` | project `failrepo` | — · after: S1 · lines: 400 · status: not started\n"
)
repo_f, _ = make_repo("failrepo", nonadj_doc)
fb = make_branch(repo_f, "fboth", "# fboth\nSteps: S1, S4 of %s\nShip: %s S1\n" % (rel, rel))

def run_fail_case(kind):
    seen_rows, calls = [], []
    orig_closing = q.closing
    def cap_closing(failed, doc, rows=()):
        seen_rows[:] = rows
        return orig_closing(failed, doc, rows)
    def fake_seed(top, head, r, disp, pick, failed, text=""):
        calls.append(("seed", r["id"]))
        if kind == "seed_pred" and r["id"] == "S3":
            q.hold(r, "its seed failed")
            failed.append("S3: seed failed")
            return False
        r["branch"], r["state"], r["fresh"] = "claude/h/2026-12-22-" + r["topic"], "put", True
        return True
    def fake_push(top, r, failed):
        calls.append(("push", r["id"]))
        if kind == "push" and r["id"] == "S1":
            r["state"], r["why"] = "held", "its branch is not on origin"
            failed.append("S1: push failed")
            return False
        return True
    def fake_refresh(top, r, pick, failed, group_ids=None, rel=None):
        calls.append(("refresh", r["id"]))
        if kind == "refresh" and r["id"] == "S1":
            failed.append("S1: refresh failed")
            return False
        return True
    def fake_put(top, r, disp, failed, size_why=None, doc=""):
        calls.append(("put", r["id"], [b for _, b in r["waits"]]))
        if kind == "put" and r["id"] == "S1":
            r["state"], r["why"] = "held", "its put was refused"
            failed.append("S1: put refused")
    with patch.object(q, "_seed_row", side_effect=fake_seed), patch.object(q, "ensure_pushed", side_effect=fake_push), \
         patch.object(q, "refresh_after", side_effect=fake_refresh), patch.object(q, "put_row", side_effect=fake_put), \
         patch.object(q, "closing", side_effect=cap_closing):
        rc = q.main(["queue", rel, "--repo", str(repo_f), "--dispatch", str(dispatch)])
    return rc, seen_rows, calls

for kind in ("push", "refresh", "put", "seed_pred"):
    rc, srows, calls = run_fail_case(kind)
    assert rc == 1, (kind, rc)
    assert by(srows, "S1")["state"] == "held" and by(srows, "S4")["state"] == "held", (kind, srows)
    assert by(srows, "S2")["state"] == "held", (kind, by(srows, "S2"))
    assert not any(c[1] == "S2" for c in calls), (kind, calls)

# Direct _seed_row failure on an owner row with a synthetic queued sibling holds that sibling too.
s_owner = mk("S1", "seed", branch="claude/h/2026-12-22-s1")
s_sib = mk("S2", "queued", branch="claude/h/2026-12-22-s1", why="built on S1's branch")
sibs = q.siblings_of([s_owner, s_sib], s_owner, q.branch_groups([s_owner, s_sib]))
q.hold(s_owner, "its seed failed")
q.hold_siblings(s_owner, sibs)
assert s_sib["state"] == "held" and s_sib["why"] == "its seed failed"

# Happy nonadjacent run: S3 seeded/put first, then S1 put, then S2 seeded/put waiting on fb.
rc, srows, calls = run_fail_case("ok")
assert rc == 0
put_ids = [c[1] for c in calls if c[0] == "put"]
assert put_ids == ["S3", "S1", "S2"], calls

# 5b. dry_refused propagates far_refused owner holds onto synthetic queued siblings and their dependents (matching cmd_queue),
# without falsely holding unrelated back_queued, tentative-seed-collision, or local-queued+foreign-held branches.
for a1, a2 in (([], ["S0"]), (["S0"], ["S1"])):
    col_b, fq_b = "claude/h/2026-12-22-col", "claude/h/2026-12-22-fq"
    drows = rw([
        mk("S0", "seed", [], "claude/h/2026-12-22-s0", build_state="none", project="other"),
        mk("S1", "put", a1, sh),
        mk("S2", "queued", a2, sh, "built on S1's branch"),
        mk("S3", "seed", ["S2"], "claude/h/2026-12-22-s3"),
        mk("S5", "held", [], "claude/h/2026-12-22-bq", "--skip S5", back_queued=True),
        mk("S6", "queued", [], "claude/h/2026-12-22-bq", "built on S5's branch"),
        mk("S7", "seed", ["S6"], "claude/h/2026-12-22-s7"),
        mk("S8", "seed", [], col_b),
        mk("S9", "held", [], col_b, "--skip S9"),
        mk("S10", "seed", ["S8"], "claude/h/2026-12-22-s10"),
        mk("S11", "queued", [], fq_b),
        mk("S12", "held", [], fq_b, "its build is gone", far=True, build_state="gone"),
        mk("S13", "seed", ["S11"], "claude/h/2026-12-22-s13"),
    ])
    with patch.object(q, "far_refused", side_effect=lambda *a: ("seed refused by gate", None, True)):
        q.dry_refused(repo_f, {"doc": rel, "main": "main"}, drows, dispatch, Path("pickup"))
    assert [by(drows, s)["state"] for s in ("S0", "S1", "S2", "S3")] == ["held", "held", "held", "held"], (a1, a2, drows)
    assert by(drows, "S1")["why"] == "waits on S0, held" and by(drows, "S2")["why"] == "waits on S0, held"
    assert by(drows, "S3")["why"] == "waits on S2, held" and by(drows, "S3")["branch"] is None
    assert (by(drows, "S5")["state"], by(drows, "S6")["state"], by(drows, "S7")["state"]) == ("held", "queued", "seed")
    assert (by(drows, "S8")["state"], by(drows, "S9")["state"], by(drows, "S10")["state"]) == ("seed", "held", "seed")
    assert (by(drows, "S11")["state"], by(drows, "S12")["state"], by(drows, "S13")["state"]) == ("queued", "held", "seed")

# 5c. cmd_queue does not hold dependents of already-queued siblings when a back_queued owner fails queue_far or is held,
# or when a local queued owner shares a branch with a held foreign sibling.
def run_cmdq_rows(rows_in, fail_far=False):
    head_in = {"repo": str(repo_f), "doc": rel, "main": "main", "base": "0", "slug": "s6",
               "picks": q.empty_picks(), "picks_sha": "", "picks_remote": False, "conflicts": [],
               "size_problems": [], "size_keys": [], "size_why": ""}
    puts = []
    def fake_far(top, head, r, disp, pick, failed, size_why):
        if fail_far:
            r["state"], r["why"] = "held", "its build in far1: its put was refused"
            failed.append("S1: far put refused")
    def fake_seed(top, head, r, disp, pick, failed, text=""):
        r["branch"], r["state"], r["fresh"] = "claude/h/2026-12-22-" + r["id"].lower(), "put", True
        return True
    def fake_put(top, r, disp, failed, size_why=None, doc=""):
        puts.append(r["id"])
    with patch.object(q, "plan", return_value=(head_in, rows_in)), patch.object(q, "queue_far", side_effect=fake_far), \
         patch.object(q, "_seed_row", side_effect=fake_seed), patch.object(q, "ensure_pushed", return_value=True), \
         patch.object(q, "refresh_after", return_value=True), patch.object(q, "put_row", side_effect=fake_put):
        rc = q.main(["queue", rel, "--repo", str(repo_f), "--dispatch", str(dispatch), "--no-fetch"])
    return rc, puts

bq_b, fq_b = "claude/h/2026-12-22-bq", "claude/h/2026-12-22-fq"
# back_queued owner fails queue_far under S6's topo order: S2 stays queued and S3 (waiting on S2 alone) is still
# seeded/put, while S5 (waiting on both S2 and back_queued S1, in either order) is held because S1 failed.
r_bq_fail = rw([
    mk("S1", "put", ["S4"], bq_b, project="far1", build=bq_b, build_state="seed", back_queued=True, what="f", topic="s6-s1"),
    mk("S2", "queued", [], bq_b, "built on S1's branch", what="l", topic="s6-s2"),
    mk("S3", "seed", ["S2"], "claude/h/2026-12-22-s3", what="d", topic="s6-s3"),
    mk("S4", "seed", [], "claude/h/2026-12-22-s4", what="b", topic="s6-s4"),
    mk("S5", "seed", ["S2", "S1"], "claude/h/2026-12-22-s5", what="both", topic="s6-s5", tier="worker"),
])
assert [i for i, _ in by(r_bq_fail, "S5")["waits"]] == ["S2", "S1"], by(r_bq_fail, "S5")["waits"]
bb_dedup = q.shipforeign.build_brief({"repo": str(repo_f), "doc": rel, "main": "main", "slug": "s6"}, by(r_bq_fail, "S5"))
assert bb_dedup.count(bq_b) == 1, bb_dedup
rc, puts = run_cmdq_rows(r_bq_fail, fail_far=True)
assert rc == 1 and by(r_bq_fail, "S1")["state"] == "held" and by(r_bq_fail, "S2")["state"] == "queued"
assert by(r_bq_fail, "S3")["state"] == "put" and by(r_bq_fail, "S5")["state"] == "held"
assert puts == ["S4", "S3"], (rc, puts, r_bq_fail)

# back_queued owner held via sibling's unanswered D1 in resolve_waits + local queued owner with held foreign sibling:
# neither blocks dependents of the queued sibling/owner in cmd_queue.
r_bq_d1 = rw([
    mk("S1", "put", [], bq_b, project="far1", build=bq_b, build_state="seed", back_queued=True, what="f", topic="s6-s1"),
    mk("S2", "queued", ["D1"], bq_b, "built on S1's branch", what="l", topic="s6-s2"),
    mk("S3", "put", ["S2"], "claude/h/2026-12-22-s3", what="d", topic="s6-s3"),
    mk("S4", "queued", [], fq_b, what="q", topic="s6-s4"),
    mk("S5", "held", [], fq_b, "its build is gone", far=True, build_state="gone", what="g", topic="s6-s5"),
    mk("S6", "put", ["S4"], "claude/h/2026-12-22-s6", what="d2", topic="s6-s6"),
], items=d_open)
assert by(r_bq_d1, "S1")["state"] == "held" and by(r_bq_d1, "S2")["state"] == "queued"
rc, puts = run_cmdq_rows(r_bq_d1)
assert rc == 0 and puts == ["S3", "S6"], (rc, puts, r_bq_d1)
print("  ok   cmd_queue and dry_refused: owner failures hold synthetic queued siblings and block dependents")

# 6. put_row and brief_text deduplicate --after / After: branches preserving order.
rec_disp = root / "rec-disp"
rec_log = root / "rec-disp.log"
rec_disp.write_text('#!/bin/sh\nprintf \'%s\\n\' "$*" >> "' + str(rec_log) + '"\n')
rec_disp.chmod(0o755)
b1, b2 = "claude/h/2026-12-22-one", "claude/h/2026-12-22-two"
r_dup = {"id": "S3", "what": "join", "tier": "worker", "branch": "claude/h/2026-12-22-s3",
         "waits": [("S1", b1), ("S2", b1), ("S4", b2), ("S5", b1)]}
failed_dup = []
q.put_row(repo_f, r_dup, rec_disp, failed_dup, doc=rel)
assert not failed_dup
line = rec_log.read_text().strip()
assert line.count("--after " + b1) == 1 and line.count("--after " + b2) == 1, line
assert line.index("--after " + b1) < line.index("--after " + b2), line
bt = q.brief_text({"doc": rel, "main": "main", "slug": "s6"}, r_dup)
assert ("After: %s, %s\n" % (b1, b2)) in bt, bt
print("  ok   put_row and brief_text deduplicate --after / After: branches")

# 7. refresh_after: non-owner Ship:, done Ship:, _doc_is, After: dedup, and fenced Ship:/After: (A6, A7).
pick_log = root / "pick.body"
pick_cnt = root / "pick.calls"
rec_pick = root / "rec-pickup"
rec_pick.write_text('#!/bin/sh\nprintf \'%s\\n\' "$*" >> "' + str(pick_cnt) + '"\ncat > "' + str(pick_log) + '"\n')
rec_pick.chmod(0o755)

def run_refresh_capture(repo, doc_rel, extra_flags=()):
    pick_cnt.write_text("")
    pick_log.write_text("")
    with patch.object(q, "ensure_pushed", return_value=True), patch.object(q, "put_row"), \
         patch.object(q, "queue_entries", return_value=[]):
        rc = q.main(["queue", doc_rel, "--repo", str(repo), "--dispatch", str(dispatch),
                     "--pickup", str(rec_pick), "--no-fetch", *extra_flags])
    calls = [l for l in pick_cnt.read_text().splitlines() if l.strip()]
    return rc, calls, pick_log.read_text()

# 7a. Non-owner Ship: S2 with fenced Ship: and fenced After: above real Ship:, plus duplicate stale After: and trailing fence.
repo_r, _ = make_repo("refrepo", (
    "# S6\n## Action plan\n"
    "- **S0 — base** — z · session `worker` | project `refrepo` | — · after: — · lines: 400 · status: not started\n"
    "- **S1 — first** — a · session `worker` | project `refrepo` | — · after: S0 · lines: 400 · status: not started\n"
    "- **S2 — second** — b · session `worker` | project `refrepo` | — · after: S1 · lines: 400 · status: not started\n"
))
s0_b = make_branch(repo_r, "s6-s0", "# s0\nSteps: S0 of %s\nShip: %s S0\n" % (rel, rel))
fenced_brief = (
    "# shared\n"
    "```markdown\n"
    "Ship: %s S9\n"
    "After: claude/h/2026-12-22-fenced\n"
    "```\n"
    "Steps: S1, S2 of %s\n"
    "Ship: %s S2\n"
    "After: claude/h/2026-12-22-stale, claude/h/2026-12-22-stale\n"
    "Body line\n"
    "```\n"
    "trailing fence\n"
    "```\n"
) % (rel, rel, rel)
rb = make_branch(repo_r, "rshared", fenced_brief)
rc, calls, new_body = run_refresh_capture(repo_r, rel)
assert rc == 0 and len(calls) == 1 and rb in calls[0], (rc, calls)
assert "Ship: %s S9\nAfter: claude/h/2026-12-22-fenced\n```" % rel in new_body, new_body   # fenced block untouched
assert ("Ship: %s S2\nAfter: %s\nBody line" % (rel, s0_b)) in new_body, new_body   # inserted after real Ship:
assert "claude/h/2026-12-22-stale" not in new_body, new_body

# 7b. done Ship: sibling (S1 done, S2 open owner, Steps: names S2): refreshes After:; without Steps: S2: untouched.
repo_d, _ = make_repo("donerepo", (
    "# S6\n## Action plan\n"
    "- **S0 — base** — z · session `worker` | project `donerepo` | — · after: — · lines: 400 · status: not started\n"
    "- **S1 — old** — a · session `worker` | project `donerepo` | — · after: — · lines: 400 · status: done 2026-12-21 claude/h/2026-12-21-old\n"
    "- **S2 — next** — b · session `worker` | project `donerepo` | — · after: S0 · lines: 400 · status: not started\n"
))
d0_b = make_branch(repo_d, "s6-s0", "# s0\nSteps: S0 of %s\nShip: %s S0\n" % (rel, rel))
db = make_branch(repo_d, "dshared", "# d\nSteps: S1, S2 of %s\nShip: %s S1\nAfter: claude/h/2026-12-22-old\n" % (rel, rel))
rc, calls, new_body = run_refresh_capture(repo_d, rel)
assert rc == 0 and len(calls) == 1 and db in calls[0] and ("After: %s\n" % d0_b) in new_body, (rc, calls, new_body)

# When Steps: does NOT name S2 (pinned S2 onto S1's old brief), refresh_after must not rewrite S1's brief.
db_un = make_branch(repo_d, "donly1", "# d1\nSteps: S1 of %s\nShip: %s S1\nAfter: claude/h/2026-12-22-old\n" % (rel, rel))
with patch.object(q, "write_picks"):
    rc, calls, _ = run_refresh_capture(repo_d, rel, extra_flags=("--step", "S2=" + db_un))
assert rc == 0 and calls == [], (rc, calls)

# 7c. _doc_is validation: other doc and fenced-only Ship: untouched; absolute path to rel refreshed with After: deduplicated.
other_b = make_branch(repo_d, "otherdoc", "# o\nShip: docs/other-2026-12-22.md S2\nAfter: claude/h/2026-12-22-old\n")
fence_only_b = make_branch(repo_d, "fenceonly", "# f\n```\nShip: %s S2\n```\nAfter: claude/h/2026-12-22-old\n" % rel)
abs_b = make_branch(repo_d, "absdoc", "# a\nShip: /some/clone/%s S2\nAfter: claude/h/2026-12-22-old\n" % rel)
failed_r = []
pick_cnt.write_text("")
for skip_b in (other_b, fence_only_b):
    assert q.refresh_after(repo_d, {"id": "S2", "branch": skip_b, "waits": [("S0", d0_b)]}, rec_pick, failed_r,
                           group_ids={"S2"}, rel=rel)
assert pick_cnt.read_text().strip() == ""
assert q.refresh_after(repo_d, {"id": "S2", "branch": abs_b, "waits": [("S0", d0_b), ("S9", d0_b)]}, rec_pick,
                       failed_r, group_ids={"S2"}, rel=rel)
assert len([l for l in pick_cnt.read_text().splitlines() if l.strip()]) == 1
assert pick_log.read_text().count(d0_b) == 1 and ("After: %s\n" % d0_b) in pick_log.read_text(), pick_log.read_text()

# 7d. Duplicate After: entries whose unique branch set already matches want (inline and multi-line) still rewrite cleanly,
# and rewrite_after_text deduplicates want unconditionally even with doc_repo=None.
for tag, after_lines in (("dupin", "After: %s, %s\n" % (d0_b, d0_b)),
                         ("dup2l", "After: %s\nAfter: %s\n" % (d0_b, d0_b))):
    dup_b = make_branch(repo_d, tag, "# %s\nShip: %s S2\n%s" % (tag, rel, after_lines))
    pick_cnt.write_text("")
    assert q.refresh_after(repo_d, {"id": "S2", "branch": dup_b, "waits": [("S0", d0_b)]}, rec_pick,
                           failed_r, group_ids={"S2"}, rel=rel)
    assert len([l for l in pick_cnt.read_text().splitlines() if l.strip()]) == 1, (tag, pick_cnt.read_text())
    assert pick_log.read_text().count(d0_b) == 1 and ("After: %s\n" % d0_b) in pick_log.read_text(), (tag, pick_log.read_text())
rew = q.shipforeign.rewrite_after_text("# a\nShip: %s S2\nAfter: claude/h/2026-12-22-old\n" % rel,
                                       [d0_b, d0_b], None, repo_d, q.AFTER_LINE, q.SHIP_RE)
assert rew is not None and rew[1] == [d0_b] and rew[0].count(d0_b) == 1, rew
assert q.shipforeign.rewrite_after_text("# a\nShip: %s S2\nAfter: %s\n" % (rel, d0_b),
                                        [d0_b, d0_b], None, repo_d, q.AFTER_LINE, q.SHIP_RE) is None
print("  ok   refresh_after: non-owner, done Ship:, _doc_is, After: dedup and fenced Ship:/After:")

# 7e. Nested-set component own-doc references (after: <comp> S<n>): internal wait dropped, direct self-wait held
# even when an unrelated docs/<comp>-<date>.md marks S<n> done.
ns_rel = "docs/goals-comp-2026-10-24.md"
ns_far, ns_repo = root / "nsrepo.git", root / "nsrepo"
g(root, "init", "-q", "--bare", str(ns_far))
g(root, "clone", "-q", str(ns_far), str(ns_repo))
(ns_repo / "docs").mkdir(parents=True)
(ns_repo / "docs/goals-2026-10-24.md").write_text("# Goals\nSee [comp](goals-comp-2026-10-24.md).\n")
(ns_repo / ns_rel).write_text(
    "# Comp\n## Action plan\n"
    "- **S1 — one** — a · session `worker` | project `nsrepo` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — two** — b · session `worker` | project `nsrepo` | — · after: comp S1 · lines: 400 · status: not started\n"
)
g(ns_repo, "add", ".")
g(ns_repo, "commit", "-qm", "init nested set")
g(ns_repo, "push", "-q", "origin", "main")
ns_rows = [mk("S1", "put", [], sh), mk("S2", "queued", ["comp S1"], sh, "built on S1's branch")]
q.resolve_waits(ns_repo, "main", "goals-comp", ns_rows, {r["id"]: r for r in ns_rows}, {}, ns_rel)
assert (by(ns_rows, "S1")["state"], by(ns_rows, "S2")["state"], by(ns_rows, "S1")["waits"]) == ("put", "queued", []), ns_rows
# Unrelated docs/comp-2026-10-01.md marking S2 done must not mask a direct self-wait `after: comp S2`.
(ns_repo / "docs/comp-2026-10-01.md").write_text(
    "# Unrelated\n## Action plan\n"
    "- **S2 — done** — b · session `worker` | project `nsrepo` | — · after: — · lines: 400 · status: done 2026-10-01 claude/h/2026-10-01-x\n"
)
g(ns_repo, "add", ".")
g(ns_repo, "commit", "-qm", "add unrelated comp doc")
g(ns_repo, "push", "-q", "origin", "main")
ns_self = [mk("S1", "put", [], sh), mk("S2", "queued", ["comp S2"], sh, "built on S1's branch")]
q.resolve_waits(ns_repo, "main", "goals-comp", ns_self, {r["id"]: r for r in ns_self}, {}, ns_rel)
assert (by(ns_self, "S1")["state"], by(ns_self, "S2")["state"]) == ("held", "held"), ns_self
assert "after: S2 is no step of the doc" in by(ns_self, "S1")["why"], ns_self
print("  ok   resolve_waits: nested-set component own-doc internal drop and self-wait hold")

# 7f. Mixed local/foreign shared return branches:
# (a) Local owner sharing a foreign sibling's return branch must not strip Built in:/After: via refresh_after.
# (b) Foreign owner (build moving) sharing its return branch with a local sibling preserves joined external waits
#     in queue_far (put_row and refresh_after), while a solo foreign return still waits on its build alone.
mix_root = root / "mix"
mix_root.mkdir()
mix_doc_far, mix_doc = mix_root / "docrepo.git", mix_root / "docrepo"
mix_bld_far, mix_bld = mix_root / "buildrepo.git", mix_root / "buildrepo"
for far_p, loc_p in ((mix_doc_far, mix_doc), (mix_bld_far, mix_bld)):
    g(mix_root, "init", "-q", "--bare", str(far_p))
    g(mix_root, "clone", "-q", str(far_p), str(loc_p))
    (loc_p / ".claude").mkdir(exist_ok=True)
    (loc_p / ".claude/workflow.json").write_text('{"checkpoint": true, "main": "main"}\n')
(mix_doc / "docs/handoff").mkdir(parents=True)
mix_rel = "docs/mix-2026-12-22.md"
(mix_doc / mix_rel).write_text(
    "# Mix\n## Action plan\n"
    "- **S1 — loc** — a · session `worker` | project `docrepo` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — far** — b · session `worker` | project `buildrepo` | — · after: — · lines: 400 · status: not started\n"
)
g(mix_doc, "add", ".")
g(mix_doc, "commit", "-qm", "init docrepo")
g(mix_doc, "push", "-q", "origin", "main")
(mix_bld / "README.md").write_text("# buildrepo\n")
g(mix_bld, "add", ".")
g(mix_bld, "commit", "-qm", "init buildrepo")
g(mix_bld, "push", "-q", "origin", "main")
mb_s2 = make_branch(mix_bld, "mix-s2", "# b\nShip: docrepo:%s S2\n" % mix_rel)
# Add work commit on mb_s2 so find_build classifies it as moving.
g(mix_bld, "checkout", "-q", mb_s2)
(mix_bld / "work.txt").write_text("built\n")
g(mix_bld, "add", "work.txt")
g(mix_bld, "commit", "-qm", "work on s2")
g(mix_bld, "push", "-q", "origin", mb_s2)
g(mix_bld, "checkout", "-q", "main")
mix_sh = make_branch(
    mix_doc, "mix-shared",
    "# shared\nSteps: S1, S2 of %s\nShip: %s S2\nBuilt in: buildrepo:%s\nAfter: buildrepo:%s\n"
    % (mix_rel, mix_rel, mb_s2, mb_s2))
pick_cnt.write_text("")
pick_log.write_text("")
put_seen = []
with patch.object(q.shipforeign, "clone_of", return_value=mix_bld), \
     patch.object(q, "ensure_pushed", return_value=True), \
     patch.object(q, "put_row", side_effect=lambda top, r, *a, **kw: put_seen.append((r["id"], list(r["waits"])))), \
     patch.object(q, "queue_entries", return_value=[]):
    rc = q.main(["queue", mix_rel, "--repo", str(mix_doc), "--dispatch", str(dispatch),
                 "--pickup", str(rec_pick), "--no-fetch"])
assert rc == 0 and pick_cnt.read_text().strip() == "", (rc, pick_cnt.read_text())
# Direct refresh_after call for local row on a return brief whose Ship: names S1 also leaves Built in:/After: intact.
mix_sh1 = make_branch(
    mix_doc, "mix-sh1",
    "# shared1\nSteps: S1, S2 of %s\nShip: %s S1\nBuilt in: buildrepo:%s\nAfter: buildrepo:%s\n"
    % (mix_rel, mix_rel, mb_s2, mb_s2))
assert q.refresh_after(mix_doc, {"id": "S1", "branch": mix_sh1, "waits": []}, rec_pick, [], group_ids={"S1"}, rel=mix_rel)
assert pick_cnt.read_text().strip() == "", pick_cnt.read_text()

# (b) Foreign owner (build moving) + local sibling waiting on S0: queue_far preserves S0 on back's put_row and refresh_after.
mix3_rel = "docs/mix3-2026-12-22.md"
(mix_doc / mix3_rel).write_text(
    "# Mix3\n## Action plan\n"
    "- **S0 — base** — z · session `worker` | project `docrepo` | — · after: — · lines: 400 · status: not started\n"
    "- **S1 — far** — a · session `worker` | project `buildrepo` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — loc** — b · session `worker` | project `docrepo` | — · after: S0 · lines: 400 · status: not started\n"
)
g(mix_doc, "add", mix3_rel)
g(mix_doc, "commit", "-qm", "add mix3 doc")
g(mix_doc, "push", "-q", "origin", "main")
m3_s0 = make_branch(mix_doc, "mix3-s0", "# s0\nSteps: S0 of %s\nShip: %s S0\n" % (mix3_rel, mix3_rel))
m3_bld = make_branch(mix_bld, "mix3-s1", "# b\nShip: docrepo:%s S1\n" % mix3_rel)
g(mix_bld, "checkout", "-q", m3_bld)
(mix_bld / "work3.txt").write_text("built\n")
g(mix_bld, "add", "work3.txt")
g(mix_bld, "commit", "-qm", "work on mix3 s1")
g(mix_bld, "push", "-q", "origin", m3_bld)
g(mix_bld, "checkout", "-q", "main")
m3_sh = make_branch(
    mix_doc, "mix3-shared",
    "# sh\nSteps: S1, S2 of %s\nShip: %s S1\nBuilt in: buildrepo:%s\nAfter: buildrepo:%s\n"
    % (mix3_rel, mix3_rel, m3_bld, m3_bld))
pick_cnt.write_text("")
pick_log.write_text("")
put_seen = []
with patch.object(q.shipforeign, "clone_of", return_value=mix_bld), \
     patch.object(q, "ensure_pushed", return_value=True), \
     patch.object(q, "put_row", side_effect=lambda top, r, *a, **kw: put_seen.append((r["id"], list(r["waits"])))), \
     patch.object(q, "queue_entries", return_value=[]):
    rc = q.main(["queue", mix3_rel, "--repo", str(mix_doc), "--dispatch", str(dispatch),
                 "--pickup", str(rec_pick), "--no-fetch"])
assert rc == 0, rc
assert [sid for sid, _ in put_seen] == ["S0", "S1"], put_seen
s1_waits = [b for _, b in put_seen[1][1]]
assert s1_waits == ["buildrepo:" + m3_bld, m3_s0], put_seen
assert ("After: buildrepo:%s, %s\n" % (m3_bld, m3_s0)) in pick_log.read_text(), pick_log.read_text()
# Solo foreign return (no local sibling) still waits on its build alone even when it has after: S0.
solo_rel = "docs/mix4-2026-12-22.md"
(mix_doc / solo_rel).write_text(
    "# Mix4\n## Action plan\n"
    "- **S0 — base** — z · session `worker` | project `docrepo` | — · after: — · lines: 400 · status: not started\n"
    "- **S1 — far** — a · session `worker` | project `buildrepo` | — · after: S0 · lines: 400 · status: not started\n"
)
g(mix_doc, "add", solo_rel)
g(mix_doc, "commit", "-qm", "add solo far doc")
g(mix_doc, "push", "-q", "origin", "main")
m4_s0 = make_branch(mix_doc, "mix4-s0", "# s0\nSteps: S0 of %s\nShip: %s S0\n" % (solo_rel, solo_rel))
m4_bld = make_branch(mix_bld, "mix4-s1", "# b\nShip: docrepo:%s S1\n" % solo_rel)
g(mix_bld, "checkout", "-q", m4_bld)
(mix_bld / "work4.txt").write_text("built\n")
g(mix_bld, "add", "work4.txt")
g(mix_bld, "commit", "-qm", "work on mix4 s1")
g(mix_bld, "push", "-q", "origin", m4_bld)
g(mix_bld, "checkout", "-q", "main")
m4_ret = make_branch(
    mix_doc, "mix4-s1",
    "# ret\nSteps: S1 of %s\nShip: %s S1\nBuilt in: buildrepo:%s\nAfter: buildrepo:%s\n"
    % (solo_rel, solo_rel, m4_bld, m4_bld))
pick_cnt.write_text("")
put_seen = []
with patch.object(q.shipforeign, "clone_of", return_value=mix_bld), \
     patch.object(q, "ensure_pushed", return_value=True), \
     patch.object(q, "put_row", side_effect=lambda top, r, *a, **kw: put_seen.append((r["id"], list(r["waits"])))), \
     patch.object(q, "queue_entries", return_value=[]):
    rc = q.main(["queue", solo_rel, "--repo", str(mix_doc), "--dispatch", str(dispatch),
                 "--pickup", str(rec_pick), "--no-fetch"])
assert rc == 0 and [b for _, b in put_seen[1][1]] == ["buildrepo:" + m4_bld] and pick_cnt.read_text().strip() == "", (rc, put_seen, pick_cnt.read_text())

# (c) Unqueued foreign return branch whose newest brief has a non-owner local Ship: (with and without extra_waits)
# or a done sibling's Ship: refreshes its stale After: via queue_far(..., group_ids=...).
for tag, doc_body, b_topic, b_brief, want_after in (
    (
        "mix5",
        "# Mix5\n## Action plan\n"
        "- **S0 — base** — z · session `worker` | project `docrepo` | — · after: — · lines: 400 · status: not started\n"
        "- **S1 — far** — a · session `worker` | project `buildrepo` | — · after: — · lines: 400 · status: not started\n"
        "- **S2 — loc** — b · session `worker` | project `docrepo` | — · after: S0 · lines: 400 · status: not started\n",
        "mix5-shared",
        "# sh\nSteps: S1, S2 of %s\nShip: %s S2\nBuilt in: buildrepo:%s\nAfter: buildrepo:%s, claude/h/2026-12-22-stale\n",
        True,
    ),
    (
        "mix6",
        "# Mix6\n## Action plan\n"
        "- **S1 — far** — a · session `worker` | project `buildrepo` | — · after: — · lines: 400 · status: not started\n"
        "- **S2 — loc** — b · session `worker` | project `docrepo` | — · after: — · lines: 400 · status: not started\n",
        "mix6-shared",
        "# sh\nSteps: S1, S2 of %s\nShip: %s S2\nBuilt in: buildrepo:%s\nAfter: buildrepo:%s, claude/h/2026-12-22-stale\n",
        False,
    ),
    (
        "mix7",
        "# Mix7\n## Action plan\n"
        "- **S0 — done** — z · session `worker` | project `docrepo` | — · after: — · lines: 400 · status: done 2026-12-20 claude/h/2026-12-20-old\n"
        "- **S1 — far** — a · session `worker` | project `buildrepo` | — · after: — · lines: 400 · status: not started\n",
        "mix7-s1",
        "# sh\nSteps: S0, S1 of %s\nShip: %s S0\nBuilt in: buildrepo:%s\nAfter: buildrepo:%s, claude/h/2026-12-22-stale\n",
        False,
    ),
):
    m_rel = "docs/%s-2026-12-22.md" % tag
    (mix_doc / m_rel).write_text(doc_body)
    g(mix_doc, "add", m_rel)
    g(mix_doc, "commit", "-qm", "add " + tag)
    g(mix_doc, "push", "-q", "origin", "main")
    m_s0 = make_branch(mix_doc, tag + "-s0", "# s0\nSteps: S0 of %s\nShip: %s S0\n" % (m_rel, m_rel)) if want_after else ""
    m_bld = make_branch(mix_bld, tag + "-s1", "# b\nShip: docrepo:%s S1\n" % m_rel)
    g(mix_bld, "checkout", "-q", m_bld)
    (mix_bld / ("work_%s.txt" % tag)).write_text("built\n")
    g(mix_bld, "add", "work_%s.txt" % tag)
    g(mix_bld, "commit", "-qm", "work on " + tag)
    g(mix_bld, "push", "-q", "origin", m_bld)
    g(mix_bld, "checkout", "-q", "main")
    m_ret = make_branch(
        mix_doc, b_topic,
        "# init\nSteps: S1 of %s\nShip: %s S1\nBuilt in: buildrepo:%s\nAfter: buildrepo:%s\n"
        % (m_rel, m_rel, m_bld, m_bld))
    g(mix_doc, "checkout", "-q", m_ret)
    (mix_doc / ("docs/handoff/2026-12-22-%s.md" % b_topic)).write_text(b_brief % (m_rel, m_rel, m_bld, m_bld))
    g(mix_doc, "add", ".")
    g(mix_doc, "commit", "-qm", "Brief: " + b_topic)
    g(mix_doc, "push", "-q", "origin", m_ret)
    g(mix_doc, "checkout", "-q", "main")
    pick_cnt.write_text("")
    pick_log.write_text("")
    put_seen = []
    with patch.object(q.shipforeign, "clone_of", return_value=mix_bld), \
         patch.object(q, "ensure_pushed", return_value=True), \
         patch.object(q, "put_row", side_effect=lambda top, r, *a, **kw: put_seen.append((r["id"], list(r["waits"])))), \
         patch.object(q, "queue_entries", return_value=[]):
        rc = q.main(["queue", m_rel, "--repo", str(mix_doc), "--dispatch", str(dispatch),
                     "--pickup", str(rec_pick), "--no-fetch"])
    assert rc == 0, (tag, rc)
    assert len(pick_cnt.read_text().strip().splitlines()) == 1, (tag, pick_cnt.read_text())
    exp_after = ("After: buildrepo:%s, %s\n" % (m_bld, m_s0)) if want_after else ("After: buildrepo:%s\n" % m_bld)
    assert exp_after in pick_log.read_text() and "claude/h/2026-12-22-stale" not in pick_log.read_text(), (tag, pick_log.read_text())
print("  ok   mixed local/foreign shared return: refresh_after keeps Built in: and queue_far keeps local sibling waits and group_ids")

# 8. No-picks single-step invariance.
repo_i, _ = make_repo("invrepo", (
    "# S6\n## Action plan\n"
    "- **S1 — one** — a · session `worker` | project `invrepo` | — · after: — · lines: 400 · status: not started\n"
    "- **S2 — two** — b · session `worker` | project `invrepo` | — · after: S1 · lines: 400 · status: not started\n"
    "- **S3 — three** — c · session `worker` | project `invrepo` | — · after: S2 · lines: 400 · status: not started\n"
))
i1 = make_branch(repo_i, "s6-s1", "# s1\nSteps: S1 of %s\nShip: %s S1\n" % (rel, rel))
with patch.object(q, "queue_entries", return_value=[]):
    _, irows = q.plan(repo_i, rel, dispatch, fetch=False)
assert [by(irows, s)["state"] for s in ("S1", "S2", "S3")] == ["put", "seed", "seed"]
assert by(irows, "S2")["waits"] == [("S1", i1)] and by(irows, "S3")["waits"] == [("S2", by(irows, "S2")["branch"])]
assert [r["id"] for r in q.topo(irows)] == ["S1", "S2", "S3"]
print("  ok   no-picks single-step invariance")
PY
check "$?" "0" "shared-branch waits, topo, owner failure propagation and refresh_after (S6)"

echo "owed-edges: existing seed branch on origin (queued or unqueued) and independent-step seed failure isolation"
SR="$T/seededge"; mkdir -p "$SR"
git init -q --bare "$SR/o.git" && git clone -q "$SR/o.git" "$SR/r" 2>/dev/null && mkdir -p "$SR/r/docs" "$SR/r/.claude"
echo '{"checkpoint": true, "main": "main"}' > "$SR/r/.claude/workflow.json"
printf -- '# Test repo\n' > "$SR/r/AGENTS.md"
cat > "$SR/r/docs/edge-2026-12-18.md" <<'MD'
# Edge — existing seeds and independent steps (design, 2026-12-18)

Status: building — 0 of 0 decisions answered · action plan: 0 of 3 steps done

## Action plan — the steps, in order, with their status

- **S1 — first** — a · session `worker` | project `r` | — · after: — · lines: 300 · status: not started
- **S2 — waits on first** — b · session `worker` | project `r` | — · after: S1 · lines: 300 · status: not started
- **S3 — independent** — c · session `worker` | project `r` | — · after: — · lines: 300 · status: not started
MD
(cd "$SR/r" && echo x > f && git add -A && git commit -qm init && git push -q origin HEAD:main)
S1B="claude/laptop/$TODAY-edge-s1"
# S1 seeded on origin by an interrupted ship: only a Seed: commit, its brief naming the step
(cd "$SR/r" && git checkout -q -b "$S1B" origin/main && mkdir -p docs/handoff \
  && printf '# s1\nTask: seeded by an earlier ship\nSteps: S1 of docs/edge-2026-12-18.md\nShip: docs/edge-2026-12-18.md S1\n' > "docs/handoff/$TODAY-edge-s1.md" \
  && git add docs/handoff && git commit -qm "Seed: edge-s1" && git push -q origin "$S1B" \
  && git checkout -q main && git branch -q -D "$S1B")
# (a) When the queue holds S1's key, S1 counts as queued ("1 queued or live already") and S2, S3 seed & queue
cat > "$SR/dq-held" <<EOF
#!/bin/sh
case " \$* " in
  *" --queue "*) echo '{"entries": [{"qid": "fleet:r--edge-s1", "key": "r--edge-s1", "repo": "r", "branch": "'"$S1B"'", "topic": "edge-s1", "state": "queued"}]}'; exit 0;;
esac
echo "\$*" >> "$SR/puts.log"
exit 0
EOF
chmod +x "$SR/dq-held"; : > "$SR/puts.log"
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR/r" --dispatch "$SR/dq-held" --pickup "$B/pickup" > "$T/out" 2> "$T/err"
check "$?" "0" "existing seed branch on origin + held key in queue: ship exits 0"
has "$T/out" "S1   queued" "  S1 reports queued"
has "$T/out" "1 queued or live already" "  summary counts 1 queued or live already"
has "$T/out" "S2 seeded" "  S2 (waits on S1) still seeded"
has "$T/out" "S3 seeded" "  S3 (independent) still seeded"
has "$SR/puts.log" "--after $S1B" "  S2 queued waiting on S1's existing seed branch"
hasnt "$SR/puts.log" "$S1B --repo" "  S1 itself not re-queued"
for s in s2 s3; do git -C "$SR/r" branch -q -D "claude/laptop/$TODAY-edge-$s" 2>/dev/null || true; git -C "$SR/r" push -q origin --delete "claude/laptop/$TODAY-edge-$s" 2>/dev/null || true; done
# (b) When the queue holds the key without a branch name, S1 still counts as queued
cat > "$SR/dq-keyonly" <<'EOF'
#!/bin/sh
case " $* " in
  *" --queue "*) echo '{"entries": [{"qid": "fleet:r--edge-s1", "key": "r--edge-s1", "state": "queued"}]}'; exit 0;;
esac
echo "$*" >> "$0.puts"
exit 0
EOF
chmod +x "$SR/dq-keyonly"
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR/r" --dry-run --dispatch "$SR/dq-keyonly" > "$T/out" 2> "$T/err"
check "$?" "0" "queue entry holding step key without branch field: dry-run exits 0"
has "$T/out" "S1   queued" "  S1 still reports queued"
has "$T/out" "1 queued or live already" "  summary counts 1 queued or live already"
# (c) When no entry holds S1's key, S1's seed-only branch on origin counts as seeded and is queued (not re-seeded)
cat > "$SR/dq-empty" <<EOF
#!/bin/sh
case " \$* " in *" --queue "*) echo '{"entries": []}'; exit 0;; esac
echo "\$*" >> "$SR/puts2.log"
exit 0
EOF
chmod +x "$SR/dq-empty"; : > "$SR/puts2.log"
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR/r" --dispatch "$SR/dq-empty" --pickup "$B/pickup" > "$T/out" 2> "$T/err"
check "$?" "0" "existing seed branch on origin with no queue entry: ship exits 0"
has "$T/out" "S1   queue" "  S1 planned as queue (not seed+queue)"
has "$T/out" "S1 queued $S1B" "  S1 queued directly"
has "$T/out" "S2 seeded" "  S2 seeded"
has "$T/out" "S3 seeded" "  S3 seeded"
has "$SR/puts2.log" "$S1B --repo $SR/r --queue-only" "  S1's put ran"
for s in s2 s3; do git -C "$SR/r" branch -q -D "claude/laptop/$TODAY-edge-$s" 2>/dev/null || true; git -C "$SR/r" push -q origin --delete "claude/laptop/$TODAY-edge-$s" 2>/dev/null || true; done
# (d) seed call recovery when branch already open on origin (concurrent push or --no-fetch):
#     1) pushed & queued after plan() ran -> S1 recovers as queued, not re-put
git -C "$SR/r" update-ref -d "refs/remotes/origin/$S1B" 2>/dev/null || true
rm -f "$SR/race.seen"
cat > "$SR/dq-race" <<EOF
#!/bin/sh
case " \$* " in
  *" --queue "*)
    if [ ! -f "$SR/race.seen" ]; then
      : > "$SR/race.seen"
      echo '{"entries": []}'
    else
      echo '{"entries": [{"qid": "fleet:r--edge-s1", "key": "r--edge-s1", "repo": "r", "branch": "'"$S1B"'", "topic": "edge-s1", "state": "queued"}]}'
    fi
    exit 0;;
esac
echo "\$*" >> "$SR/puts.log"
exit 0
EOF
chmod +x "$SR/dq-race"; : > "$SR/puts.log"
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR/r" --no-fetch --dispatch "$SR/dq-race" --pickup "$B/pickup" > "$T/out" 2> "$T/err"
check "$?" "0" "seed call recovery when queued branch already open on origin: exits 0"
has "$T/out" "S1 queued $S1B (already)" "  S1 recovered as queued"
has "$T/out" "S2 seeded" "  S2 still seeded waiting on S1"
has "$T/out" "S3 seeded" "  S3 still seeded"
hasnt "$SR/puts.log" "$S1B --repo" "  S1 itself not re-queued"
for s in s2 s3; do git -C "$SR/r" branch -q -D "claude/laptop/$TODAY-edge-$s" 2>/dev/null || true; git -C "$SR/r" push -q origin --delete "claude/laptop/$TODAY-edge-$s" 2>/dev/null || true; done
#     2) unqueued seed branch on origin under --no-fetch -> attended recovers as seeded and puts; unattended holds it
git -C "$SR/r" update-ref -d "refs/remotes/origin/$S1B" 2>/dev/null || true
: > "$SR/puts2.log"
REGATTA_UNATTENDED=dispatch python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR/r" --no-fetch --dispatch "$SR/dq-empty" --pickup "$B/pickup" > "$T/out" 2> "$T/err"
check "$?" "0" "seed call recovery on --no-fetch when unqueued seed branch already open on origin (unattended): exits 0"
has "$T/out" "S1 held $S1B" "  S1 held, not put unattended"
has "$T/out" "no queue entry: run \`dispatch --ship docs/edge-2026-12-18.md\` attended to put it again" "  prints branch_state's attended hint"
hasnt "$SR/puts2.log" "$S1B --repo" "  S1 itself not re-queued unattended"
hasnt "$T/out" "S2 seeded" "  dependent S2 held, not seeded"
has "$T/out" "S3 seeded" "  independent S3 still seeded"
has "$SR/puts2.log" "edge-s3 --repo $SR/r --queue-only" "  independent S3 still queued"
for s in s2 s3; do git -C "$SR/r" branch -q -D "claude/laptop/$TODAY-edge-$s" 2>/dev/null || true; git -C "$SR/r" push -q origin --delete "claude/laptop/$TODAY-edge-$s" 2>/dev/null || true; done
git -C "$SR/r" update-ref -d "refs/remotes/origin/$S1B" 2>/dev/null || true
: > "$SR/puts2.log"
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR/r" --no-fetch --dispatch "$SR/dq-empty" --pickup "$B/pickup" > "$T/out" 2> "$T/err"
check "$?" "0" "seed call recovery on --no-fetch when unqueued seed branch already open on origin: exits 0"
has "$T/out" "S1 seeded $S1B (already)" "  S1 recovered as seeded and put"
has "$SR/puts2.log" "$S1B --repo $SR/r --queue-only" "  S1 queued"
has "$T/out" "S2 seeded" "  S2 seeded"
has "$T/out" "S3 seeded" "  S3 seeded"
for s in s1 s2 s3; do git -C "$SR/r" branch -q -D "claude/laptop/$TODAY-edge-$s" 2>/dev/null || true; git -C "$SR/r" push -q origin --delete "claude/laptop/$TODAY-edge-$s" 2>/dev/null || true; done
# (e) A real seed failure on S1 holds S2 (dependent) but never stops S3 (independent)
cat > "$SR/pickup-fail-s1" <<EOF
#!/bin/sh
case " \$* " in *" edge-s1 "*) echo "pickup: refused S1 (stand-in)" >&2; exit 1;; esac
exec "$B/pickup" "\$@"
EOF
chmod +x "$SR/pickup-fail-s1"; : > "$SR/puts2.log"
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR/r" --dispatch "$SR/dq-empty" --pickup "$SR/pickup-fail-s1" > "$T/out" 2> "$T/err"
check "$?" "1" "real seed failure on S1: exits 1"
has "$T/err" "S1: pickup seed failed" "  S1 failure reported"
hasnt "$T/out" "S2 seeded" "  dependent S2 held, not seeded"
has "$T/out" "S3 seeded" "  independent S3 still seeded"
has "$SR/puts2.log" "edge-s3 --repo $SR/r --queue-only" "  independent S3 still queued"
# (f) A Seed:-only branch of topic edge-s1 whose brief explicitly targets S2 must not be adopted for S1
SR2="$T/seedstep"; mkdir -p "$SR2"
git init -q --bare "$SR2/o.git" && git clone -q "$SR2/o.git" "$SR2/r" 2>/dev/null && mkdir -p "$SR2/r/docs" "$SR2/r/.claude"
echo '{"checkpoint": true, "main": "main"}' > "$SR2/r/.claude/workflow.json"
printf -- '# Test repo\n' > "$SR2/r/AGENTS.md"
cp "$SR/r/docs/edge-2026-12-18.md" "$SR2/r/docs/edge-2026-12-18.md"
(cd "$SR2/r" && echo x > f && git add -A && git commit -qm init && git push -q origin HEAD:main)
S1B2="claude/laptop/$TODAY-edge-s1"
MANB="claude/laptop/$TODAY-manual-s1"
# b1 is named edge-s1, holds only a Seed: commit, and its brief explicitly names S2 of docs/edge-2026-12-18.md
(cd "$SR2/r" && git checkout -q -b "$S1B2" origin/main && mkdir -p docs/handoff \
  && printf '# s2 on s1 topic\nSteps: S2 of docs/edge-2026-12-18.md\nShip: docs/edge-2026-12-18.md S2\n' > "docs/handoff/$TODAY-edge-s1.md" \
  && git add docs/handoff && git commit -qm "Seed: edge-s1" && git push -q origin "$S1B2" \
  && git checkout -q main && git branch -q -D "$S1B2")
# 1) Unqueued: plan() does not give b1 to S1; S1 is held (pickup would refuse its seed), and S2, on b1, waits on it
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR2/r" --dry-run --dispatch "$SR/dq-empty" > "$T/out" 2> "$T/err"
check "$?" "0" "seed-only branch of edge-s1 targeting S2: dry-run exits 0"
has "$T/out" "S1   held" "  S1 held, not misattributed to b1"
has "$T/out" "use --step S1=$S1B2" "  naming the branch that holds its topic"
has "$T/out" "S2   held" "  S2 keeps b1 and waits on the held S1"
has "$T/out" "(waits on S1, held)" "  said"
hasnt "$T/out" "built on S1's branch" "  S2 is not collapsed onto S1"
# 2) With manual branch for S1 and queued b1 (qb fallback): S1 keeps its manual branch (not hijacked by b1)
(cd "$SR2/r" && git checkout -q -b "$MANB" origin/main && mkdir -p docs/handoff \
  && printf '# s1 manual\nSteps: S1 of docs/edge-2026-12-18.md\n' > "docs/handoff/$TODAY-manual-s1.md" \
  && git add docs/handoff && git commit -qm "Seed: manual-s1" && git push -q origin "$MANB" \
  && git checkout -q main && git branch -q -D "$MANB")
cat > "$SR2/dq-b1" <<EOF
#!/bin/sh
case " \$* " in
  *" --queue "*) echo '{"entries": [{"qid": "fleet:r--edge-s1", "key": "r--edge-s1", "repo": "r", "branch": "'"$S1B2"'", "topic": "edge-s1", "state": "queued"}]}'; exit 0;;
esac
exit 0
EOF
chmod +x "$SR2/dq-b1"
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR2/r" --dry-run --dispatch "$SR2/dq-b1" > "$T/out" 2> "$T/err"
check "$?" "0" "seed-only branch targeting S2 with manual S1 branch and queued qb: dry-run exits 0"
has "$T/out" "branch $MANB" "  S1 keeps manual branch (qb fallback ignores b1 targeting S2)"
# 3) _recover_open_seed directly rejects b1 targeting S2 when recovering S1
check "$(python3 - "$B" "$SR2/r" "$S1B2" "$SR/dq-empty" <<'PY'
import pathlib, sys
sys.path.insert(0, sys.argv[1])
import shipqueue as q
repo, branch, dq = pathlib.Path(sys.argv[2]), sys.argv[3], pathlib.Path(sys.argv[4])
head = {"doc": "docs/edge-2026-12-18.md", "main": "main"}
row = {"id": "S1", "topic": "edge-s1"}
print(q._recover_open_seed(repo, head, row, dq, "pickup: edge-s1 is already open as " + branch))
PY
)" "None" "  _recover_open_seed rejects seed-only branch targeting S2 for S1"
# (g) an open seed of the topic whose brief names no step: held with the --step hint, its branch never written
SR3="$T/seedstray"; mkdir -p "$SR3"
git init -q --bare "$SR3/o.git" && git clone -q "$SR3/o.git" "$SR3/r" 2>/dev/null && mkdir -p "$SR3/r/docs" "$SR3/r/.claude"
cp "$SR/r/.claude/workflow.json" "$SR3/r/.claude/"; cp "$SR/r/AGENTS.md" "$SR3/r/"; cp "$SR/r/docs/edge-2026-12-18.md" "$SR3/r/docs/"
(cd "$SR3/r" && echo x > f && git add -A && git commit -qm init && git push -q origin HEAD:main)
hand_seed() { (cd "$SR3/r" && git checkout -q -b "$1" origin/main && mkdir -p docs/handoff \
  && printf '# tidy\nTask: tidy the edge cache, step 1 of a hand list\nAfter: claude/laptop/2026-12-01-other\n' > "docs/handoff/$2-edge-s1.md" \
  && git add docs/handoff && git commit -qm "Seed: edge-s1" && git push -q -u origin "$1" && git checkout -q main); }
s3_drop() { git -C "$SR3/r" branch -q -D "claude/laptop/$TODAY-edge-s3" 2>/dev/null; git -C "$SR3/r" push -q origin --delete "claude/laptop/$TODAY-edge-s3" 2>/dev/null; }
OLD="claude/peer/2026-11-01-edge-s1"
for hs in "$S1B $TODAY" "$OLD 2026-11-01"; do
  hb="${hs% *}"; hand_seed "$hb" "${hs#* }"; was="$(git -C "$SR3/r" ls-remote origin "refs/heads/$hb" | cut -f1)"; : > "$SR/puts2.log"
  python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR3/r" --dispatch "$SR/dq-empty" --pickup "$B/pickup" > "$T/out" 2> "$T/err"
  check "$?" "0" "a seed of S1's topic that does not name it (${hb#claude/}): the ship goes on"
  has "$T/out" "use --step S1=$hb" "  S1 held, naming the branch and the way to take it"
  hasnt "$SR/puts2.log" "edge-s1" "  nothing is put on it, and S2, which waits on S1, stays off"
  has "$T/out" "S3 seeded" "  independent S3 seeded"
  check "$(git -C "$SR3/r" ls-remote origin "refs/heads/$hb" | cut -f1)" "$was" "  its branch is left as its author wrote it"
  python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR3/r" --dry-run --step "S1=$hb" --dispatch "$SR/dq-empty" > "$T/out" 2> "$T/err"
  has "$T/out" "S1   queue " "  --step takes it"
  s3_drop; [ "$hb" = "$OLD" ] || { git -C "$SR3/r" branch -q -D "$hb"; git -C "$SR3/r" push -q origin --delete "$hb"; }
done
check "$(python3 - "$B" "$SR3/r" "$OLD" "$SR/dq-empty" <<'PY'
import pathlib, sys
sys.path.insert(0, sys.argv[1])
import shipqueue as q
print(q._recover_open_seed(pathlib.Path(sys.argv[2]), {"doc": "docs/edge-2026-12-18.md", "main": "main"},
                           {"id": "S1", "topic": "edge-s1"}, pathlib.Path(sys.argv[4]),
                           "pickup: edge-s1 is already open as " + sys.argv[3]))
PY
)" "None" "  nor is it taken when pickup names it"
# the same seed never hides that the step waits on the owner's answer
(cd "$SR3/r" && python3 - <<'PY'
import pathlib
p = pathlib.Path("docs/edge-2026-12-18.md"); t = p.read_text()
t = t.replace("0 of 0 decisions", "0 of 1 decisions").replace("## Action plan", "## D-list\n\n- **D1 — a pick** — A or B. ➤ Recommended: A\n  ➤ Answer:\n\n## Action plan")
p.write_text(t.replace("**S1 — first** — a · session `worker` | project `r` | — · after: —", "**S1 — first** — a · session `worker` | project `r` | — · after: D1"))
PY
git commit -qam "S1 after D1" && git push -q origin HEAD:main)
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR3/r" --dry-run --dispatch "$SR/dq-empty" > "$T/out" 2> "$T/err"
has "$T/out" "use --step S1=$OLD" "  a held seed on a step after an unanswered D: the seed is named"
has "$T/out" "D1, not answered" "  and so is the D"
(cd "$SR3/r" && git revert --no-edit HEAD >/dev/null && git push -q origin HEAD:main)
# (h) the step's own live branch stands against that seed's queue entry
HAND="claude/laptop/2026-12-19-edge-hand"
(cd "$SR3/r" && git checkout -q -b "$HAND" origin/main && mkdir -p docs/handoff \
  && printf '# hand\nSteps: S1 of docs/edge-2026-12-18.md\n' > "docs/handoff/2026-12-19-edge-hand.md" \
  && git add docs/handoff && git commit -qm "Seed: edge-hand" && echo w > w && git add w && git commit -qm "work" \
  && git push -q origin "$HAND" && git checkout -q main)
sed "s|$S1B|$OLD|" "$SR/dq-held" > "$SR3/dq-stray"; chmod +x "$SR3/dq-stray"
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR3/r" --dry-run --dispatch "$SR3/dq-stray" > "$T/out" 2> "$T/err"
has "$T/out" "S1   live" "  S1 stays live on its own branch"
has "$T/out" "waits on: $HAND (S1)" "  and S2 waits on that branch"
hasnt "$T/out" "$OLD" "  never on the queued seed"
# (i) this machine's copy of a seed gone from origin holds nothing: pickup seeds past it too
(cd "$SR3/r" && git branch -q -D "$HAND" && git push -q origin --delete "$HAND" && git push -q origin --delete "$OLD" && git fetch -q --prune origin)
python3 "$S" queue docs/edge-2026-12-18.md --repo "$SR3/r" --dry-run --dispatch "$SR/dq-empty" > "$T/out" 2> "$T/err"
has "$T/out" "S1   seed+queue" "a local copy of a seed gone from origin holds no step"

echo "step sizes on dispatch --ship: refused outside 300-999 or unsized, let through by --size-why"
cat > "$R/docs/sized-2026-12-16.md" <<'MD'
# Sized — ship gate (design, 2026-12-16)

## Action plan

- **S1 — unsized** — no lines · session `worker` | project `shiprepo` | — · after: — · status: not started
- **S2 — small** — too small · session `worker` | project `shiprepo` | — · after: S1 · lines: 150 · status: not started
- **S3 — big** — too large · session `sr-worker` | project `shiprepo` | — · after: S2 · lines: 1,250 · status: not started
- **S4 — good** — inside window · session `worker` | project `shiprepo` | — · after: S3 · lines: 450 · status: not started
- **S5 — owner** — manual · human (owner flips switch) · after: S4 · lines: 0 · status: not started
- **S6 — docs** — no code · session `worker` | project `shiprepo` | — · after: S5 · lines: 0 · status: not started
- **S7 — done** — finished · session `worker` | project `shiprepo` | — · after: — · status: done 2026-12-15 claude/laptop/2026-12-15-sized-s7
MD
cat > "$R/docs/solesmall-2026-12-16.md" <<'MD'
# Sole small — single code step (design, 2026-12-16)

## Action plan

- **S1 — small fix** — one small step · session `worker` | project `shiprepo` | — · after: — · lines: 120 · status: not started
- **S2 — owner** — manual · human (owner verifies) · after: S1 · lines: 0 · status: not started
MD
(cd "$R" && git checkout -q main && git add docs/sized-2026-12-16.md docs/solesmall-2026-12-16.md && git commit -qm "add sized docs" && git push -q origin main)
before_q=$(nq)
before_br=$(git -C "$R" for-each-ref --format=x refs/heads/claude | wc -l | tr -d ' ')
"$B/dispatch" --ship docs/sized-2026-12-16.md --repo "$R" --dry-run > "$T/out" 2> "$T/err"
check "$?" "2" "dispatch --ship --dry-run refuses unsized/out-of-window open code steps"
has "$T/err" "step S1: no expected code lines" "  lists unsized S1"
has "$T/err" "step S2: 150 expected code lines, under the step rule's 300 — merge it with a neighbour" "  lists under-300 S2"
has "$T/err" "step S3: 1,250 expected code lines, past the step rule's 999 — split it" "  lists over-1,000 S3"
hasnt "$T/err" "step S4:" "  does not list in-window S4"
hasnt "$T/err" "step S5:" "  does not list human lines: 0 S5"
hasnt "$T/err" "step S6:" "  does not list no-code lines: 0 S6"
hasnt "$T/err" "step S7:" "  does not list done S7"
has "$T/err" "--size-why" "  names --size-why override"
"$B/dispatch" --ship docs/sized-2026-12-16.md --repo "$R" > "$T/out" 2> "$T/err"
check "$?" "2" "dispatch --ship live refuses unsized/out-of-window open code steps"
check "$(nq)" "$before_q" "  nothing queued when refused"
check "$(git -C "$R" for-each-ref --format=x refs/heads/claude | wc -l | tr -d ' ')" "$before_br" "  no branch seeded when refused"
"$B/dispatch" --ship docs/sized-2026-12-16.md --repo "$R" --size-why "   " --dry-run > "$T/out" 2> "$T/err"
check "$?" "2" "dispatch --ship refuses blank --size-why"
"$B/dispatch" --ship docs/solesmall-2026-12-16.md --repo "$R" --dry-run > "$T/out" 2> "$T/err"
check "$?" "0" "dispatch --ship allows a single small open code step (exempt from under-300)"
# 1,000 itself is past the 300–999 window the refusal names (review fix)
cat > "$R/docs/edge1000-2026-12-18.md" <<'MD'
# Edge — a step at exactly 1,000 (design, 2026-12-18)

## Action plan

- **S1 — edge** — at the top · session `worker` | project `shiprepo` | — · after: — · lines: 1,000 · status: not started
- **S2 — top** — inside · session `worker` | project `shiprepo` | — · after: S1 · lines: 999 · status: not started
MD
(cd "$R" && git add docs/edge1000-2026-12-18.md && git commit -qm "add edge doc" && git push -q origin main)
"$B/dispatch" --ship docs/edge1000-2026-12-18.md --repo "$R" --dry-run > "$T/out" 2> "$T/err"
check "$?" "2" "dispatch --ship refuses a step at exactly 1,000 lines"
has "$T/err" "step S1: 1,000 expected code lines, past the step rule's 999 — split it" "  lists the 1,000-line S1"
hasnt "$T/err" "step S2:" "  999 is inside the window"
# the gate judges what this run puts alone: a step --skip leaves out holds, and its dependents with it (review fix)
"$B/dispatch" --ship docs/sized-2026-12-16.md --repo "$R" --skip S1,S2,S3 --dry-run > "$T/out" 2> "$T/err"
check "$?" "0" "dispatch --ship --skip of every out-of-window step: not refused over steps it never puts"
hasnt "$T/err" "step S3:" "  the skipped 1,250-line S3 is not judged"
SW_REASON="vendor plan reviewed; steps match module boundaries"
SW_STAMP="$SW_REASON [sized 7e1f8f42: S1=none S2=150 S3=1250]"
"$B/dispatch" --ship docs/sized-2026-12-16.md --repo "$R" --size-why "$SW_REASON" > "$T/out" 2> "$T/err"
check "$?" "0" "dispatch --ship --size-why lets the ship through"
for step_t in sized-s1 sized-s2 sized-s3 sized-s4; do
  check "$(qget "shiprepo--$step_t" size_why)" "$SW_STAMP" "  $step_t entry carries size_why, naming the steps it let through"
  check "$(qget "shiprepo--$step_t" args)" "[\"--size-why\", \"$SW_STAMP\"]" "  $step_t entry args carry --size-why"
done
"$B/dispatch" --queue > "$T/qlist" 2>&1
has "$T/qlist" "size why: $SW_REASON" "  dispatch --queue displays size why"
# a plain re-ship (a step's run ends with one) puts a step freed since under the reason the ship recorded
after_q=$(nq)
(cd "$R" && printf '%s\n' '- **S8 — later** — freed since · session `worker` | project `shiprepo` | — · after: — · lines: 1,250 · status: not started' >> docs/sized-2026-12-16.md \
  && git commit -qam "a step freed later" && git push -q origin main)
"$B/dispatch" --ship docs/sized-2026-12-16.md --repo "$R" > "$T/out" 2> "$T/err"
check "$?" "2" "a plain re-ship refuses a step added since: the recorded --size-why never let it through"
has "$T/err" "did not let through" "  saying the recorded reason does not cover it"
has "$T/err" "step S8: 1,250 expected code lines" "  naming the new step"
hasnt "$T/err" "step S3:" "  and not the step the reason let through"
check "$(nq)" "$after_q" "  queueing nothing"
"$B/dispatch" --ship docs/sized-2026-12-16.md --repo "$R" --size-why "S8 is one generated table" > "$T/out" 2> "$T/err"
check "$?" "0" "a re-ship with its own --size-why puts it"
check "$(nq)" "$((after_q + 1))" "  queueing the freed step alone, nothing twice"
check "$(qget shiprepo--sized-s8 size_why)" "S8 is one generated table [sized 7e1f8f42: S1=none S2=150 S3=1250 S8=1250]" \
  "  its reason names the steps let through before and now"
# a doc of the same slug under a new date shares the topics, never the reason (the narrow round's finding)
cat > "$R/docs/sized-2026-12-20.md" <<'MD'
# Sized — the redesign (design, 2026-12-20)

## Action plan

- **S1 — again** — the old doc's topic · session `worker` | project `shiprepo` | — · after: — · lines: 400 · status: not started
- **S9 — big** — too large · session `worker` | project `shiprepo` | — · after: — · lines: 1,250 · status: not started
MD
(cd "$R" && git add docs/sized-2026-12-20.md && git commit -qm "a redesign of the same slug" && git push -q origin main)
"$B/dispatch" --ship docs/sized-2026-12-20.md --repo "$R" --dry-run > "$T/out" 2> "$T/err"
check "$?" "2" "a doc of the same slug is refused: the other doc's recorded --size-why is not its own"
has "$T/err" "step S9: 1,250 expected code lines" "  naming its own out-of-window step"
hasnt "$T/err" "let through by this ship's recorded" "  and borrowing no reason"
# a pinned oversized step on another topic lends its recorded --size-why to a freed oversized step on plain re-ship
PIN_BR="claude/laptop/2026-12-01-hand-fix"
PIN_WHY="pinned oversized step approved for ship"
cat > "$R/docs/pinsize-2026-12-17.md" <<'MD'
# Pinsize — pinned step lends recorded reason (design, 2026-12-17)

## Decisions

- **D1 — Gate S2** — (holds S2 until answered).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Action plan

- **S1 — pinned big** — oversized pinned step · session `worker` | project `shiprepo` | — · after: — · lines: 1,250 · status: not started
- **S2 — freed big** — oversized step freed later · session `worker` | project `shiprepo` | — · after: D1 · lines: 1,250 · status: not started
MD
(cd "$R" && git checkout -q main && git add docs/pinsize-2026-12-17.md && git commit -qm "add pinsize doc" && git push -q origin main \
  && git checkout -q -b "$PIN_BR" && mkdir -p docs/handoff \
  && printf '# hand-fix\n\nTier: worker\nTask: pinned oversized step\n' > docs/handoff/2026-12-01-hand-fix.md \
  && git add docs/handoff/2026-12-01-hand-fix.md && git commit -qm "Seed: hand-fix" \
  && git push -q origin "$PIN_BR" && git checkout -q main)
"$B/dispatch" --ship docs/pinsize-2026-12-17.md --repo "$R" --step "S1=$PIN_BR" --size-why "$PIN_WHY" > "$T/out" 2> "$T/err"
check "$?" "0" "pinned oversized step is put with --size-why"
check "$(qget shiprepo--hand-fix size_why)" "$PIN_WHY [sized 4fbbc44c: S1=1250]" "  pinned entry on topic hand-fix carries size_why"
pin_q=$(nq)
cat > "$R/docs/pinsize-2026-12-17.md" <<'MD'
# Pinsize — pinned step lends recorded reason (design, 2026-12-17)

## Decisions

- **D1 — Gate S2** — (holds S2 until answered).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer: A

## Action plan

- **S1 — pinned big** — oversized pinned step · session `worker` | project `shiprepo` | — · after: — · lines: 1,250 · status: not started
- **S2 — freed big** — oversized step freed later · session `worker` | project `shiprepo` | — · after: D1 · lines: 1,250 · status: not started
MD
(cd "$R" && git commit -qam "answer D1 to free S2" && git push -q origin main)
"$B/dispatch" --ship docs/pinsize-2026-12-17.md --repo "$R" > "$T/out" 2> "$T/err"
check "$?" "2" "a plain re-ship refuses an oversized step held when the pinned step's reason was given"
has "$T/err" "step S2: 1,250 expected code lines" "  naming the freed S2"
check "$(nq)" "$pin_q" "  queueing nothing"
"$B/dispatch" --ship docs/pinsize-2026-12-17.md --repo "$R" --size-why "S2 approved too" > "$T/out" 2> "$T/err"
check "$?" "0" "the re-ship with its own --size-why puts S2"
check "$(qget shiprepo--pinsize-s2 size_why)" "S2 approved too [sized 4fbbc44c: S1=1250 S2=1250]" \
  "  its reason keeps the pinned step's record beside its own"
# a plain re-ship queueing a newly freed in-window step still carries the ship's --size-why for later oversized steps
STAG_WHY="staggered ship approved for size"
cat > "$R/docs/stagger-2026-12-18.md" <<'MD'
# Stagger — multi-gate reason carryover (design, 2026-12-18)

## Decisions

- **D1 — Gate S2** — (holds S2 until answered).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

- **D2 — Gate S3** — (holds S3 until answered).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Action plan

- **S1 — first big** — oversized start · session `worker` | project `shiprepo` | — · after: — · lines: 1,250 · status: not started
- **S2 — middle ok** — in-window step · session `worker` | project `shiprepo` | — · after: D1 · lines: 400 · status: not started
- **S3 — last big** — oversized later · session `worker` | project `shiprepo` | — · after: D2 · lines: 1,250 · status: not started
MD
(cd "$R" && git checkout -q main && git add docs/stagger-2026-12-18.md && git commit -qm "add stagger doc" && git push -q origin main)
"$B/dispatch" --ship docs/stagger-2026-12-18.md --repo "$R" --size-why "$STAG_WHY" > "$T/out" 2> "$T/err"
check "$?" "0" "staggered ship puts oversized S1 with --size-why"
check "$(qget shiprepo--stagger-s1 size_why)" "$STAG_WHY [sized 71bce0f5: S1=1250]" "  S1 entry carries size_why"
cat > "$R/docs/stagger-2026-12-18.md" <<'MD'
# Stagger — multi-gate reason carryover (design, 2026-12-18)

## Decisions

- **D1 — Gate S2** — (holds S2 until answered).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer: A

- **D2 — Gate S3** — (holds S3 until answered).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Action plan

- **S1 — first big** — oversized start · session `worker` | project `shiprepo` | — · after: — · lines: 1,250 · status: not started
- **S2 — middle ok** — in-window step · session `worker` | project `shiprepo` | — · after: D1 · lines: 400 · status: not started
- **S3 — last big** — oversized later · session `worker` | project `shiprepo` | — · after: D2 · lines: 1,250 · status: not started
MD
(cd "$R" && git commit -qam "answer D1 to free in-window S2" && git push -q origin main)
"$B/dispatch" --ship docs/stagger-2026-12-18.md --repo "$R" > "$T/out" 2> "$T/err"
check "$?" "0" "plain re-ship queues newly freed in-window S2"
hasnt "$T/err" "let through by this ship's recorded --size-why" "  printing no size-override notice for an in-window step"
check "$(qget shiprepo--stagger-s2 size_why)" "$STAG_WHY [sized 71bce0f5: S1=1250]" "  in-window S2 still carries the ship's recorded size_why"
cat > "$R/docs/stagger-2026-12-18.md" <<'MD'
# Stagger — multi-gate reason carryover (design, 2026-12-18)

## Decisions

- **D1 — Gate S2** — (holds S2 until answered).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer: A

- **D2 — Gate S3** — (holds S3 until answered).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer: A

## Action plan

- **S1 — first big** — oversized start · session `worker` | project `shiprepo` | — · after: — · lines: 1,250 · status: done 2026-12-18 claude/laptop/2026-12-18-stagger-s1
- **S2 — middle ok** — in-window step · session `worker` | project `shiprepo` | — · after: D1 · lines: 400 · status: not started
- **S3 — last big** — oversized later · session `worker` | project `shiprepo` | — · after: D2 · lines: 1,250 · status: not started
MD
(cd "$R" && git commit -qam "S1 done and answer D2 to free oversized S3" && git push -q origin main)
"$B/dispatch" --ship docs/stagger-2026-12-18.md --repo "$R" > "$T/out" 2> "$T/err"
check "$?" "2" "after S1 finishes, a plain re-ship refuses oversized S3: the reason in-window S2 carries never saw it"
has "$T/err" "step S3: 1,250 expected code lines" "  naming S3"
check "$(qget shiprepo--stagger-s3 size_why)" "" "  S3 not queued"
# a stamp names its doc: a pinned branch's entry stamped by another doc's ship lends nothing, though its bare key
# matches (the narrow round's finding); the tags are sha256 of each doc's path, as the cases above spell them
python3 - "$B" > "$T/tag.out" 2>&1 <<'PY'
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
sq = SourceFileLoader("sq_tag", str(Path(sys.argv[1]) / "shipqueue.py")).load_module()
doc = "# t\n\n## Action plan\n\n- **S1 — big** — x · session `worker` | project `shiprepo` | — · after: — · lines: 1,250 · status: not started\n"
rows = [{"id": "S1", "state": "seed", "branch": "claude/h/2026-12-19-t-s1"},
        {"id": "S9", "state": "queued", "branch": "claude/h/2026-12-01-hand-fix"}]
other = sq.sized_stamp("approved elsewhere", {"S1=1250"}, "docs/other-2026-12-01.md")
mine = sq.sized_stamp("approved here", {"S1=1250"}, "docs/t-2026-12-19.md")
for why, want in ((other, set()), (mine, {"S1=1250"}), ("approved [sized: S1=1250]", set())):
    ents = [{"branch": "claude/h/2026-12-01-hand-fix", "repo": "/x/shiprepo", "size_why": why}]
    keyed, rec = sq.ship_sizes(doc, rows, ents, "shiprepo", "docs/t-2026-12-19.md")
    got = sq.sized_keys(rec, "docs/t-2026-12-19.md")
    print("ok" if got == want else "BAD %r -> %r" % (why, got))
print(other)
PY
check "$(grep -c '^ok$' "$T/tag.out")" "3" "a stamp lends its keys to its own doc alone: another doc's or an untagged stamp lends none"
has "$T/tag.out" "approved elsewhere [sized $(printf '%s' docs/other-2026-12-01.md | python3 -c 'import hashlib,sys; print(hashlib.sha256(sys.stdin.read().encode()).hexdigest()[:8])'): S1=1250]" "  the tag is sha256 of the doc's path"
# the sole-step exemption counts every open code step in the plan, never only what this call puts
cat > "$R/docs/twosmall-2026-12-18.md" <<'MD'
# Two small — sole-step denominator (design, 2026-12-18)

## Decisions

- **D1 — Gate S2** — (holds S2).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Action plan

- **S1 — first small** — under 300 · session `worker` | project `shiprepo` | — · after: — · lines: 120 · status: not started
- **S2 — second small** — held under 300 · session `worker` | project `shiprepo` | — · after: D1 · lines: 120 · status: not started
MD
cat > "$R/docs/qsmall-2026-12-18.md" <<'MD'
# Queued peer — sole-step denominator (design, 2026-12-18)

## Decisions

- **D1 — Gate S2** — (holds S2 until answered).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Action plan

- **S1 — ok first** — in window · session `worker` | project `shiprepo` | — · after: — · lines: 500 · status: not started
- **S2 — small second** — under 300 · session `worker` | project `shiprepo` | — · after: D1 · lines: 120 · status: not started
MD
(cd "$R" && git checkout -q main && git add docs/twosmall-2026-12-18.md docs/qsmall-2026-12-18.md && git commit -qm "add sole-step denominator docs" && git push -q origin main)
"$B/dispatch" --ship docs/twosmall-2026-12-18.md --repo "$R" --dry-run > "$T/out" 2> "$T/err"
check "$?" "2" "a small step beside a D-held small peer is refused (not exempt as sole code step)"
has "$T/err" "step S1: 120 expected code lines, under the step rule's 300" "  naming S1"
hasnt "$T/err" "step S2:" "  without judging held S2"
"$B/dispatch" --ship docs/twosmall-2026-12-18.md --repo "$R" --only S1 --dry-run > "$T/out" 2> "$T/err"
check "$?" "2" "a small step with its peer excluded by --only is still refused"
has "$T/err" "step S1: 120 expected code lines, under the step rule's 300" "  naming S1"
"$B/dispatch" --ship docs/qsmall-2026-12-18.md --repo "$R" > "$T/out" 2> "$T/err"
check "$?" "0" "qsmall: queueing in-window S1 while small S2 is held succeeds"
cat > "$R/docs/qsmall-2026-12-18.md" <<'MD'
# Queued peer — sole-step denominator (design, 2026-12-18)

## Decisions

- **D1 — Gate S2** — (holds S2 until answered).
  - A — go
  - B — stop

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer: A

## Action plan

- **S1 — ok first** — in window · session `worker` | project `shiprepo` | — · after: — · lines: 500 · status: not started
- **S2 — small second** — under 300 · session `worker` | project `shiprepo` | — · after: D1 · lines: 120 · status: not started
MD
(cd "$R" && git commit -qam "answer D1 to free small S2" && git push -q origin main)
"$B/dispatch" --ship docs/qsmall-2026-12-18.md --repo "$R" --dry-run > "$T/out" 2> "$T/err"
check "$?" "2" "qsmall: freed small S2 beside queued S1 is refused (not exempt as sole code step)"
has "$T/err" "step S2: 120 expected code lines, under the step rule's 300" "  naming S2"
"$B/dispatch" --ship docs/sized-2026-12-16.md --repo "$R" --size-why "-approved" --dry-run > "$T/out" 2> "$T/err"
check "$?" "0" "dispatch --ship accepts a dash-prefixed single-token --size-why"
"$B/dispatch" --ship docs/sized-2026-12-16.md --repo "$R" --size-why "--only-s1" --dry-run > "$T/out" 2> "$T/err"
check "$?" "0" "  and a double-dash single-token --size-why"
WEEKLY_RUN=1 "$B/dispatch" "$BRP-sized-s1" --repo "$R" --at reset --if-room --size-why bypass --dry-run > "$T/out" 2> "$T/err"
check "$?" "2" "WEEKLY_RUN refuses --size-why"
has "$T/err" "under WEEKLY_RUN=1 only" "  naming the WEEKLY_RUN guard"
"$B/dispatch" --start prompt "$R" name --size-why bypass > "$T/out" 2> "$T/err"
check "$?" "2" "--start refuses --size-why"
has "$T/err" "--size-why" "  naming --size-why"
cat > "$T/dq_size_why.py" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
p = Path(sys.argv[1])
loader = importlib.machinery.SourceFileLoader("dq", str(p))
spec = importlib.util.spec_from_loader("dq", loader)
q = importlib.util.module_from_spec(spec); loader.exec_module(q)

st = {"repo": sys.argv[2], "branch": "claude/laptop/2026-12-16-sized-s1", "mode": "headless",
      "size_why": "vendor plan reviewed"}
e = q.entry_of_record(st, "laptop", 1000)
blank = q.entry_of_record(dict(st, size_why="   "), "laptop", 1000)
assert e.get("size_why") == "vendor plan reviewed"
assert "--size-why" in e["args"] and e["args"][e["args"].index("--size-why") + 1] == "vendor plan reviewed"
assert "size_why" not in blank and "--size-why" not in blank["args"]

k = "shiprepo--sized-s1"
base = {"id": "p0", "key": k, "repo": sys.argv[2], "branch": "claude/laptop/2026-12-16-sized-s1", "topic": "sized-s1",
        "from": "laptop", "queued_at": 1000, "put_at": 1000, "state": "queued", "args": ["--size-why", "approved"],
        "size_why": "approved", "env": {}, "needs": ["keep"], "job_id": "j1", "step": 1, "step_since": 0,
        "lease_n": 1, "history": [{"i": 1, "code": "vendor-ci-pending"}]}

# 1) Queued ledger vendor-ci-pending replaced by --priority high / prefer: keeps vendor_pending_* and size_why
ents = {k: dict(base, vendor_pending_built=True, vendor_pending_retries=1, vendor_pending_at=1500, not_before=3300)}
ok, res = q.apply_op(ents, {"op": "put", "key": k, "entry": dict(base, id="p1", args=["--priority", "high"], size_why="",
                                                                 prefer="here", priority="high", put_at=1600)})
assert ok and res == "replaced", (ok, res)
r = ents[k]
assert r.get("vendor_pending_built") is True and r.get("vendor_pending_retries") == 1
assert r.get("vendor_pending_at") == 1500 and r.get("not_before") == 3300
assert r.get("size_why") == "approved" and q._arg_of(r["args"], "--size-why") == "approved"
assert q.bad_args(r) is None, q.bad_args(r)

# 2) Parked ledger pending entry unparked by --person: keeps vendor_pending_built and size_why
ents = {k: dict(base, state="parked", park={"reason": "pending", "pending": True, "at": 1500},
                vendor_pending_built=True)}
ok, res = q.apply_op(ents, {"op": "put", "key": k, "person": True,
                            "entry": dict(base, id="p2", args=[], size_why="", put_at=1700)})
assert ok and res == "replaced", (ok, res)
r = ents[k]
assert r.get("vendor_pending_built") is True
assert r.get("size_why") == "approved" and q._arg_of(r["args"], "--size-why") == "approved"
assert q.bad_args(r) is None, q.bad_args(r)

# 3) Queued vendor_limit_built re-dispatched plainly: keeps vendor_limit_built and size_why
ents = {k: dict(base, vendor_limit_built=True)}
ok, res = q.apply_op(ents, {"op": "put", "key": k,
                            "entry": dict(base, id="p3", args=[], size_why="", put_at=1800)})
assert ok and res == "replaced", (ok, res)
r = ents[k]
assert r.get("vendor_limit_built") is True
assert r.get("size_why") == "approved" and q._arg_of(r["args"], "--size-why") == "approved"
assert q.bad_args(r) is None, q.bad_args(r)

# 3b) Queued entry re-dispatched with --note: keeps --note and inherits size_why
ents = {k: dict(base)}
ok, res = q.apply_op(ents, {"op": "put", "key": k,
                            "entry": dict(base, id="p3b", args=["--note", "retry note"], size_why="", put_at=1850)})
assert ok and res == "replaced", (ok, res)
r = ents[k]
assert r.get("size_why") == "approved" and q._arg_of(r["args"], "--size-why") == "approved"
assert q._arg_of(r["args"], "--note") == "retry note" and q.bad_args(r) is None, q.bad_args(r)

# 4) Non-ledger ended/pending entry re-dispatched with args=[]: keeps vendor_pending_built
nl = {f: v for f, v in base.items() if f not in ("job_id", "step", "step_since", "lease_n", "history")}
nl["needs"] = []
ents = {k: dict(nl, state="ended", outcome="pending", vendor_pending_built=True)}
ok, res = q.apply_op(ents, {"op": "put", "key": k, "entry": dict(nl, id="p4", args=[], size_why="", put_at=1900)})
assert ok and res == "queued", (ok, res)
assert ents[k].get("vendor_pending_built") is True
assert ents[k].get("size_why") == "approved" and q._arg_of(ents[k]["args"], "--size-why") == "approved", ents[k]
assert q.bad_args(ents[k]) is None, q.bad_args(ents[k])
# 4a) the same put as a step's own --next is the next step: it takes no reason
ents = {k: dict(nl, state="ended", outcome="pending", vendor_pending_built=True)}
ok, res = q.apply_op(ents, {"op": "put", "key": k, "next_start": True,
                            "entry": dict(nl, id="p4a", args=[], size_why="", put_at=1920)})
assert ok and res == "queued", (ok, res)
assert not ents[k].get("size_why") and q._arg_of(ents[k]["args"], "--size-why") is None, ents[k]

# 4b) Non-ledger relayed build re-put plainly (args=[]): inherits size_why and --size-why (review fix)
ents = {k: dict(nl, state="relayed")}
ok, res = q.apply_op(ents, {"op": "put", "key": k, "entry": dict(nl, id="p4b", args=[], size_why="", put_at=1950)})
assert ok and res == "queued", (ok, res)
r = ents[k]
assert r.get("size_why") == "approved" and q._arg_of(r["args"], "--size-why") == "approved", r
assert q.bad_args(r) is None, q.bad_args(r)

# 5) Non-ledger live --replace: inherits size_why and --size-why
ents = {k: dict(nl, state="running", running_on="laptop")}
ok, res = q.apply_op(ents, {"op": "put", "key": k, "replace": True,
                            "entry": dict(nl, id="p5", args=[], size_why="", put_at=2000)})
assert ok and res == "replaced", (ok, res)
r = ents[k]
assert r.get("size_why") == "approved" and q._arg_of(r["args"], "--size-why") == "approved"
assert q.bad_args(r) is None, q.bad_args(r)

# 6) Ledger live --replace -> ledger_replace: inherits size_why and --size-why
ents = {k: dict(base, state="running", running_on="laptop")}
ok, res = q.apply_op(ents, {"op": "put", "key": k, "replace": True,
                            "entry": dict(base, id="p6", args=[], size_why="", put_at=2100)})
assert ok and res == "replace recorded", (ok, res)
ok, res = q.ledger_replace(ents, k, ents[k], t=2200, ran_on="laptop")
assert ok and res == "replaced", (ok, res)
r = ents[k]
assert r.get("size_why") == "approved" and q._arg_of(r["args"], "--size-why") == "approved"
assert q.bad_args(r) is None, q.bad_args(r)

# 7) Boundaries: confined->unconfined does not leak; FINISH does not inherit; explicit --size-why wins; args-only inherits when valid
ents = {k: dict(base, confined="sealed")}
ok, _ = q.apply_op(ents, {"op": "put", "key": k, "entry": dict(base, id="p7", args=[], size_why="", put_at=2300)})
assert ok and not ents[k].get("size_why") and q._arg_of(ents[k]["args"], "--size-why") is None

ents = {k: dict(base)}
ok, _ = q.apply_op(ents, {"op": "put", "key": k,
                          "entry": dict(base, id="p8", args=["--size-why", "newer"], size_why="newer", put_at=2400)})
assert ok and ents[k]["size_why"] == "newer" and ents[k]["args"].count("--size-why") == 1 and q.bad_args(ents[k]) is None

ents = {k: dict(base, size_why="", args=["--size-why", "from-args"])}
ok, _ = q.apply_op(ents, {"op": "put", "key": k, "entry": dict(base, id="p9", args=[], size_why="", put_at=2500)})
assert ok and ents[k]["size_why"] == "from-args" and q._arg_of(ents[k]["args"], "--size-why") == "from-args"

ents = {k: dict(base, size_why="", args=["--size-why", "a", "--size-why", "b"])}
ok, _ = q.apply_op(ents, {"op": "put", "key": k, "entry": dict(base, id="p10", args=[], size_why="", put_at=2600)})
assert ok and not ents[k].get("size_why") and q._arg_of(ents[k]["args"], "--size-why") is None

fin_new = dict(base, kind=q.FINISH, args=[], size_why="")
q._inherit_size_why(fin_new, base)
assert not fin_new.get("size_why") and fin_new["args"] == []
print("ok")
PY
check "$(python3 "$T/dq_size_why.py" "$B/dispatch-queue" "$R")" "ok" "dispatch-queue preserves size_why and vendor_same_step across unpark, re-dispatch and --replace"

echo "ship-at: --ship DOC --at WHEN schedules the whole call as one one-shot here, nothing seeded until it fires"
SJ="$HOME"/.local/state/wharf-runs/jobs
sjobs() { ls "$SJ"/*dispatch-ship.shiprepo.$1.*.plist 2>/dev/null | wc -l | tr -d ' '; }
AT1=$(( $(date +%s) + 3 * 86400 )); AT1C=$(date -r "$AT1" '+%Y-%m-%d %H:%M' 2>/dev/null || date -d "@$AT1" '+%Y-%m-%d %H:%M')
STAMP1=$(date -r "$AT1" '+%Y%m%d%H%M' 2>/dev/null || date -d "@$AT1" '+%Y%m%d%H%M')
q0=$(nq); b0=$(git -C "$R" for-each-ref --format=x refs/heads/claude | wc -l | tr -d ' ')
: > "$T/calls"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "@$AT1" --only S3 --dry-run > "$T/sa.out" 2> "$T/sa.err"; check "$?" "0" "--ship --at --dry-run exits 0"
has "$T/sa.out" "would schedule" "  says what it would schedule"
check "$(grep -cE "dispatch-ship\.shiprepo\.chain-2026-11-22\.h[0-9a-f]{8}\.$STAMP1" "$T/sa.out")" "3" "  under the ship's own label, keyed by its doc's full path, its fire minute in it"
has "$T/sa.out" "<string>--ship</string><string>docs/chain-2026-11-22.md</string><string>--repo</string><string>$R</string><string>--only</string><string>S3</string>" "  the fire's call: the doc in its main checkout and the picks"
has "$T/sa.out" "<key>DISPATCH_SHIP_AT</key><string>1</string>" "  marked as a ship's fire"
has "$T/sa.out" "ship docs/chain-2026-11-22.md" "  and the plan as of now"
check "$(sjobs chain-2026-11-22)" "0" "  the dry run writes no job"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "@$AT1" --only S3 > "$T/sa.out" 2> "$T/sa.err"; check "$?" "0" "--ship --at exits 0"
has "$T/sa.out" "scheduled $(basename "$(ls "$SJ"/*dispatch-ship.shiprepo.chain-2026-11-22.*.plist 2>/dev/null | head -1)" .plist) for $AT1C (host-local)" "  saying when"
check "$(sjobs chain-2026-11-22)" "1" "  one job in the run jobs' folder"
check "$(grep -c '^bootstrap ' "$T/calls")" "1" "  bootstrapped once"
check "$(nq)" "$q0" "  nothing queued now"
check "$(git -C "$R" for-each-ref --format=x refs/heads/claude | wc -l | tr -d ' ')" "$b0" "  no branch seeded now"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "a plain --dry-run still exits 0"
has "$T/sa.out" "scheduled here: " "  and lists the scheduled ship"
has "$T/sa.out" "fires $AT1C (host-local) — dispatch --ship docs/chain-2026-11-22.md --repo $R --cancel takes it off" "  listing it with its time and its cancel"
AT2=$(( AT1 + 86400 )); AT2C=$(date -r "$AT2" '+%Y-%m-%d %H:%M' 2>/dev/null || date -d "@$AT2" '+%Y-%m-%d %H:%M')
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT2C" --only S3 > "$T/sa.out" 2>&1; check "$?" "0" "a second --at, as a clock time"
has "$T/sa.out" "replaced the scheduled ship" "  replaces the first"
check "$(sjobs chain-2026-11-22)" "1" "  one job per doc"
P2=$(ls "$SJ"/*dispatch-ship.shiprepo.chain-2026-11-22.*.plist | head -1)
AT3=$(( AT2 + 86400 )); AT3C=$(date -r "$AT3" '+%Y-%m-%d %H:%M' 2>/dev/null || date -d "@$AT3" '+%Y-%m-%d %H:%M')
LC_FAIL_BOOT=1 "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT3C" --only S3 > "$T/sa.out" 2>&1; check "$?" "1" "a third --at whose bootstrap fails exits 1"
has "$T/sa.out" "any earlier schedule of docs/chain-2026-11-22.md stands" "  saying the earlier one stands"
hasnt "$T/sa.out" "replaced the scheduled ship" "  replacing nothing"
check "$(ls "$SJ"/*dispatch-ship.shiprepo.chain-2026-11-22.*.plist)" "$P2" "  the earlier job kept"
LC_FAIL_BOOT=1 "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT2C" --only S3 > "$T/sa.out" 2>&1; check "$?" "1" "the same minute again, its bootstrap failing, exits 1"
has "$T/sa.out" "it is on disk but not loaded, and may load at the next login" "  saying the earlier one is not loaded, where its restore failed too"
check "$(ls "$SJ"/*dispatch-ship.shiprepo.chain-2026-11-22.* | wc -l | tr -d ' ')" "1" "  the minute's job put back, no copy left beside it"
: > "$T/calls"
LC_FAIL_FIRST=2 "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT2C" --only S3 > "$T/sa.out" 2>&1; check "$?" "1" "the same minute, its bootstrap failing and the restore standing, exits 1"
has "$T/sa.out" "the earlier schedule for this minute is put back" "  saying so"
cp "$P2" "$T/same.plist"; ln -s "$T/no-such/copy" "$P2.prev"; : > "$T/calls"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT2C" --only S3 > "$T/sa.out" 2>&1; check "$?" "1" "the same minute, the earlier job's copy failing, exits 1"
has "$T/sa.out" "nothing new scheduled, the earlier one stands" "  saying so"
check "$(cmp "$P2" "$T/same.plist" && echo same)$(grep -c '^bootout ' "$T/calls")" "same0" "  and the earlier job untouched, never unloaded"
check "$([ -L "$P2.prev" ] && echo left || echo gone)" "gone" "  no copy left beside it"
P4="${P2%.*.plist}.$(date -r "$AT3" '+%Y%m%d%H%M' 2>/dev/null || date -d "@$AT3" '+%Y%m%d%H%M').plist"; ln -s "$T/no-such/plist" "$P4"; : > "$T/calls"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT3C" --only S3 > "$T/sa.out" 2>&1; check "$?" "1" "a job whose plist cannot be written exits 1"
has "$T/sa.out" "the job's plist could not be written" "  saying so"
check "$(grep -c '^bootstrap ' "$T/calls")$([ -L "$P4" ] && echo left)$(sjobs chain-2026-11-22)" "01" "  loading nothing, the earlier job kept"
LC_SLOW_OUT=1 "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT2C" --only S3 > "$T/sa.out" 2>&1; check "$?" "0" "the same minute, on a launcher slow to let go of the old job, is scheduled"
cp "$P2" "$T/same.plist"
LC_FAIL_OUT=1 "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT2C" --only S3 --size-why "other" > "$T/sa.out" 2>&1; check "$?" "1" "  and refused on one that never does"
has "$T/sa.out" "still holds an earlier schedule for this minute" "  saying so"
has "$T/sa.out" "the next step waits for a run to end" "  in the waiting words"
LC_FIRE_OUT="$P2" "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?" "1" "a --cancel whose job fires between its listing and its bootout exits 1"
has "$T/sa.out" "$(basename "$P2" .plist) fired meanwhile" "  saying so"; hasnt "$T/sa.out" "cancelled the scheduled ship" "  never that it was cancelled"
cp "$T/same.plist" "$P2"
LC_FIRE_OUT="$P2" "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT3C" --only S3 > "$T/sa.out" 2>&1; check "$?" "0" "a new --at whose old job fires at its bootout"
has "$T/sa.out" "$(basename "$P2" .plist) fired meanwhile" "  says so"; hasnt "$T/sa.out" "replaced the scheduled ship" "  never that it was replaced"
P3="${P2%.*.plist}.202001010900.plist"; cp "$T/same.plist" "$P3"; mkdir -p "$T/firemid"
printf '#!/bin/sh\ncase "$*" in *shipqueue.py*) rm -f "%s";; esac\nexec "%s" "$@"\n' "$P3" "$(command -v python3)" > "$T/firemid/python3"; chmod +x "$T/firemid/python3"
PATH="$T/firemid:$PATH" "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT2C" --only S3 > "$T/sa.out" 2>&1; check "$?" "0" "a new --at whose old job fires while the plan is read"
check "$(grep -c "$(basename "$P3" .plist) fired meanwhile" "$T/sa.out")" "1" "  says so, once"
check "$(grep -c 'fired meanwhile' "$T/sa.out")$(sjobs chain-2026-11-22)" "11" "  of that one alone, and one job stands"
check "$(cmp "$P2" "$T/same.plist" && echo same)" "same" "  the earlier job's plist as it was"
LC_UNLOADED=1 "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --dry-run > "$T/sa.out" 2>&1
has "$T/sa.out" "is set for $AT2C, but the launcher does not show it loaded, or did not answer" "a job the launcher does not hold is listed so"
PASTJ="${P2%.*.plist}.202001010900.plist"; cp "$P2" "$PASTJ"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --dry-run > "$T/sa.out" 2>&1; rm -f "$PASTJ"
has "$T/sa.out" "was to fire 2020-01-01 09:00 and did not" "a job whose time went by is listed as missed"
L2=$(basename "$P2"); PREVJ="$SJ/org.prev.dispatch-ship.${L2#*.dispatch-ship.}"
echo org.prev > "$(cfg_own wharf-runs/label-prefix-previous)"; cp "$P2" "$PREVJ"; : > "$T/loaded.$(basename "$PREVJ" .plist)"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --dry-run > "$T/sa.out" 2>&1
has "$T/sa.out" "scheduled here: $(basename "$PREVJ" .plist) fires" "  a job under the previous label prefix is listed"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT2C" --only S3 > "$T/sa.out" 2>&1; check "$?" "0" "  and a new --at"
check "$([ -f "$PREVJ" ] && echo kept || echo gone)" "gone" "  replaces it"
rm -f "$(cfg_own wharf-runs/label-prefix-previous)"
for bad in "reset" "2001-01-01 09:00" "@$(( $(date +%s) + 400 * 86400 ))" "tomorrow"; do
  "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$bad" > /dev/null 2> "$T/sa.err"; check "$?" "2" "  --at $bad: refused"
done
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT2C" --next > /dev/null 2>&1; check "$?" "2" "  --at with --next: refused"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --cancel --at "$AT2C" > /dev/null 2>&1; check "$?" "2" "  --cancel with --at: refused"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --cancel --only S3 > /dev/null 2>&1; check "$?" "2" "  --cancel with picks: refused"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --cancel --size-why "because" > /dev/null 2>&1; check "$?" "2" "  --cancel with --size-why: refused"
"$B/dispatch" --ship docs/edge1000-2026-12-18.md --repo "$R" --at "@$AT1" --dry-run > "$T/sa.out" 2> "$T/sa.err"; check "$?" "2" "  --at on an oversized doc without --size-why: refused"
"$B/dispatch" --ship docs/edge1000-2026-12-18.md --repo "$R" --at "@$AT1" --size-why "edge approved" --dry-run > "$T/sa.out" 2> "$T/sa.err"; check "$?" "0" "  --at with --size-why reaches sq --dry-run and builds the plist"
has "$T/sa.out" "<string>--ship</string><string>docs/edge1000-2026-12-18.md</string><string>--repo</string><string>$R</string><string>--size-why</string><string>edge approved</string>" "  --size-why rides into the plist"
has "$T/sa.out" "ship docs/edge1000-2026-12-18.md" "  and prints its plan as of now"
"$B/dispatch" --ship docs/edge1000-2026-12-18.md --repo "$R" --at "@$AT1" --size-why "--dash-approved" --dry-run > "$T/sa.out" 2> "$T/sa.err"; check "$?" "0" "  dash-prefixed --size-why reaches sq --dry-run"
has "$T/sa.out" "<string>--size-why</string><string>--dash-approved</string>" "  and rides into the plist intact"
CLAUDE_UNATTENDED=1 "$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --at "$AT2C" --only S3 > /dev/null 2> "$T/sa.err"; check "$?" "2" "  typed picks from an unattended caller: refused"
has "$T/sa.err" "typed picks require an attended caller" "  saying so"
"$B/dispatch" --ship docs/none-2026-11-20.md --repo "$R" --at "$AT2C" > /dev/null 2>&1; check "$?" "2" "  a doc origin/main lacks: refused, nothing scheduled"
check "$(sjobs none-2026-11-20)" "0" "  no job for it"
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.aside"
"$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --at "$AT2C" > /dev/null 2> "$T/sa.err"; check "$?" "2" "  no queue home here: refused"
has "$T/sa.err" "--ship --at is refused, nothing scheduled — this host has no queue home" "  saying so"
mv "$T/queue-repo.aside" "$(cfg_own wharf-runs/queue-repo)"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --cancel --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "--cancel --dry-run exits 0"
has "$T/sa.out" "would cancel the scheduled ship" "  says what it would cancel"
check "$(sjobs chain-2026-11-22)" "1" "  and keeps it"
: > "$T/calls"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?" "0" "--cancel exits 0"
has "$T/sa.out" "cancelled the scheduled ship" "  says so"
check "$(sjobs chain-2026-11-22)" "0" "  the job is gone"
check "$(grep -c '^bootout ' "$T/calls")" "1" "  booted out"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?" "0" "a second --cancel exits 0"
has "$T/sa.out" "nothing scheduled for docs/chain-2026-11-22.md here" "  with nothing to take off"

echo "ship-at: the fire removes its job, runs the ship as typed, and boots itself out last"
"$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --at "$AT2C" > /dev/null 2>&1; check "$?" "0" "a ship of the all-held doc scheduled"
L=$(basename "$(ls "$SJ"/*dispatch-ship.shiprepo.allheld-2026-11-23.*.plist | head -1)" .plist)
mkdir -p "$HOME"/.local/bin
cat > "$HOME"/.local/bin/python3 <<EOF
#!/bin/sh
case "\$*" in *shipqueue.py*) rm -f "\$0"
  "$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --cancel > "$T/mid.out" 2>&1; echo "exit \$?" >> "$T/mid.out"
  "$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --dry-run > "$T/mid2.out" 2>&1;;
esac
exec "$(command -v python3)" "\$@"
EOF
chmod +x "$HOME"/.local/bin/python3; cp "$HOME"/.local/bin/python3 "$T/midshim"
: > "$T/calls"
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 DISPATCH_YEAR=$(date +%Y) "$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" > "$T/sa.out" 2>&1; check "$?" "0" "the fire exits as the ship does (0: all held)"
has "$T/sa.out" "the scheduled ship $L fires: dispatch --ship docs/allheld-2026-11-23.md" "  says it fires"
has "$T/sa.out" "nothing of docs/allheld-2026-11-23.md is queued, every open step is held" "  runs the ship"
has "$T/sa.out" "the scheduled ship's fire ended, exit 0" "  and says how it ended"
check "$(sjobs allheld-2026-11-23)" "0" "  its plist removed"
check "$(tail -n 1 "$T/calls")" "bootout gui/$(id -u)/$L" "  its bootout the last launchctl call"
has "$T/mid.out" "$L is firing now: NOT cancelled" "a --cancel typed while it fires says so"
has "$T/mid.out" "exit 1" "  and exits 1"; hasnt "$T/mid.out" "nothing scheduled" "  never saying nothing is scheduled"
has "$T/mid2.out" "firing now: $L" "  and the listing shows the fire"
check "$(ls -A "$SJ" | grep -c 'firing$')" "0" "  the fire's mark goes with it"
: > "$SJ/.$L.firing"
"$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?" "0" "a mark that a killed fire left is no fire"
has "$T/sa.out" "nothing scheduled for" "  so --cancel finds nothing"
look() {   # <file> <seconds>: holds the shared lock a listing's look takes; back once it is held
  rm -f "$T/look.on"
  python3 -c 'import fcntl, sys, time
f = open(sys.argv[1], "a"); fcntl.flock(f, fcntl.LOCK_SH); open(sys.argv[3], "w").close(); time.sleep(float(sys.argv[2]))' "$1" "$2" "$T/look.on" & lookpid=$!
  for _ in $(seq 200); do [ -f "$T/look.on" ] && break; sleep 0.05; done
}
look "$SJ/.$L.firing" 60
"$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?" "0" "  nor is one another listing looks at"
kill "$lookpid" 2>/dev/null; wait "$lookpid" 2>/dev/null; rm -f "$SJ/.$L.firing"
"$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --at "$AT2C" > /dev/null 2>&1
mkdir -p "$T/marklook" "$T/marktake"; rm -f "$T/look.off"
# the fire's own lock try finds a look holding the mark, which lets go half a second later
cat > "$T/marklook/python3" <<EOF
#!/bin/sh
case "\$*" in *"flock(8,"*)
  "$(command -v python3)" -c 'import fcntl, sys, time
f = open(sys.argv[1], "a"); fcntl.flock(f, fcntl.LOCK_SH); open(sys.argv[2], "w").close(); time.sleep(0.5)' "$SJ/.$L.firing" "$T/look.off" 8>&- > /dev/null 2>&1 &
  while [ ! -f "$T/look.off" ]; do sleep 0.02; done;;
esac
exec "$(command -v python3)" "\$@"
EOF
printf '#!/bin/sh\ncase "$*" in *"flock(8,"*) rm -f "%s";; esac\nexec "%s" "$@"\n' "$SJ/$L.plist" "$(command -v python3)" > "$T/marktake/python3"
chmod +x "$T/marklook/python3" "$T/marktake/python3"; cp "$T/midshim" "$HOME"/.local/bin/python3; : > "$T/mid.out"
PATH="$T/marklook:$PATH" DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 DISPATCH_YEAR=$(date +%Y) "$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" > "$T/sa.out" 2>&1; check "$?" "0" "a fire whose mark a listing looks at as it starts"
check "$([ -f "$T/look.off" ] && echo met)" "met" "  (its lock try met the look)"
has "$T/mid.out" "$L is firing now: NOT cancelled" "  is marked all the same: a --cancel sees it"
"$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --at "$AT2C" > /dev/null 2>&1; check "$(sjobs allheld-2026-11-23)" "1" "the ship scheduled again"
PATH="$T/marktake:$PATH" DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 DISPATCH_YEAR=$(date +%Y) "$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" > "$T/sa.out" 2>&1; check "$?" "0" "  and taken off as its fire marks itself: the fire exits 0"
has "$T/sa.out" "was taken off before its fire; not running" "  ships nothing"; hasnt "$T/sa.out" "fires: dispatch --ship" "  never firing"
check "$(ls -A "$SJ" | grep -c 'firing$')" "0" "  its mark gone too"
"$B/dispatch" --ship docs/edge1000-2026-12-18.md --repo "$R" --at "$AT2C" --size-why "edge fire ok" > /dev/null 2>&1; check "$?" "0" "an oversized ship with --size-why scheduled"
L=$(basename "$(ls "$SJ"/*dispatch-ship.shiprepo.edge1000-2026-12-18.*.plist | head -1)" .plist)
: > "$T/calls"
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 DISPATCH_YEAR=$(date +%Y) "$B/dispatch" --ship docs/edge1000-2026-12-18.md --repo "$R" --size-why "edge fire ok" > "$T/sa.out" 2>&1; check "$?" "0" "its fire passes --size-why through and exits 0"
check "$(sjobs edge1000-2026-12-18)" "0" "  its plist removed"
has "$T/sa.out" "queued" "  steps queued"
check "$(qget shiprepo--edge1000-s1 size_why | grep -c '^edge fire ok \[sized ')" "1" "  the queued entry carries --size-why"
check "$(tail -n 1 "$T/calls")" "bootout gui/$(id -u)/$L" "  and booted out"
"$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --at "$AT2C" > /dev/null 2>&1
L=$(basename "$(ls "$SJ"/*dispatch-ship.shiprepo.allheld-2026-11-23.*.plist | head -1)" .plist)
mv "$SJ/$L.plist" "$SJ/${L%.*}.199901010900.plist"; L="${L%.*}.199901010900"
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 DISPATCH_YEAR=1999 "$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" > "$T/sa.out" 2>&1; check "$?" "0" "a fire in another year exits 0"
has "$T/sa.out" "over 30 days ago; not running" "  and runs nothing"
hasnt "$T/sa.out" "fires: dispatch --ship" "  no ship run"
check "$(sjobs allheld-2026-11-23)" "0" "  its plist removed all the same"
"$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --at "$AT2C" > /dev/null 2>&1
L=$(basename "$(ls "$SJ"/*dispatch-ship.shiprepo.allheld-2026-11-23.*.plist | head -1)" .plist)
: > "$T/calls"
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 DISPATCH_YEAR=$(date +%Y) "$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$T/moved-away" > "$T/sa.out" 2>&1; check "$?" "2" "a fire whose repo is gone exits 2"
check "$(sjobs allheld-2026-11-23)" "0" "  its plist removed before the lookup, so it never fires again"
check "$(tail -n 1 "$T/calls")" "bootout gui/$(id -u)/$L" "  and booted out"
"$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" --at "$AT2C" > /dev/null 2>&1
L=$(basename "$(ls "$SJ"/*dispatch-ship.shiprepo.allheld-2026-11-23.*.plist | head -1)" .plist)
mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.aside"; : > "$T/calls"
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 DISPATCH_YEAR=$(date +%Y) "$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" > "$T/sa.out" 2>&1; check "$?" "2" "a fire on a host that has lost its queue home exits 2"
mv "$T/queue-repo.aside" "$(cfg_own wharf-runs/queue-repo)"
has "$T/sa.out" "is refused at its fire — this host has no queue home" "  saying so in its log"
check "$(sjobs allheld-2026-11-23)" "0" "  its plist removed"
check "$(tail -n 1 "$T/calls")" "bootout gui/$(id -u)/$L" "  and booted out"

echo "ship-at: what a typed --ship refuses, its schedule refuses or carries: the caller's scope, the chain's bound, the minute"
cat > "$R/docs/deep-2026-12-22.md" <<'MD'
# Deep — one step (design, 2026-12-22)

## Action plan — the steps, in order, with their status

- **S1 — only** — a · session `worker` | project `shiprepo` | — · after: — · lines: 400 · status: not started
MD
(cd "$R" && git add docs/deep-2026-12-22.md && git commit -qm "add deep doc" && git push -q origin main)
SR="$T/u/projects/sealrepo"; git init -q "$SR"
echo '{"repos": {"sealrepo": {}, "shiprepo": {}}, "scopes": {"qzsealed": {"repos": ["sealrepo"], "confidential": true}}}' > "$T/seal-repos.json"
(cd "$SR" && CLAUDE_REPOS_JSON="$T/seal-repos.json" "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT2C" > "$T/sa.out" 2> "$T/sa.err"); check "$?" "2" "--at from inside a confidential scope the repo is not in: refused"
has "$T/sa.err" "nothing scheduled — this session runs in a confidential scope" "  in the words a typed --ship's seed meets"; cp "$T/sa.err" "$T/sa1.err"
echo '{torn' > "$T/torn-repos.json"
CLAUDE_REPOS_JSON="$T/torn-repos.json" "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT2C" > /dev/null 2> "$T/sa.err"; check "$?" "2" "  a registry that does not read: refused"
has "$T/sa.err" "the next step waits for a run to end" "  in the words a wait's refusal says"
hasnt "$T/sa1.err" "the next step waits" "  which the confined caller's, that no wait fixes, does not"
check "$(sjobs deep-2026-12-22)" "0" "  no job written by either"
CLAUDE_REPOS_JSON="$T/seal-repos.json" "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?" "0" "  the same call from outside the scope is scheduled"
P=$(ls "$SJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)
hasnt "$P" "DISPATCH_DEPTH" "a person's schedule carries no depth"
hasnt "$P" "_UNATTENDED" "  nor an unattended mark"
has "$P" "<key>DISPATCH_ORIGIN</key><string>" "  and names the caller's folder"
cp "$P" "$T/person.plist"
CLAUDE_UNATTENDED=1 "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT3C" > /dev/null 2> "$T/sa.err"; check "$?" "2" "an unattended --at over a person's schedule: refused"
has "$T/sa.err" "an unattended run never replaces or cancels it" "  saying so"
has "$T/sa.err" "the next step waits for a run to end and for a person to run" "  in the waiting words the Stop check reads"
AUTOFINISH_CALLER_UNATTENDED=1 "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --cancel > /dev/null 2>&1; check "$?" "2" "  and so is its --cancel"
check "$(cmp "$P" "$T/person.plist" && ls "$SJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)" "$P" "  the person's job as it was"
LC_FAIL_OUT=1 "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --cancel > "$T/sa.out" 2> "$T/sa.err"; check "$?" "1" "a --cancel whose bootout fails exits 1"
has "$T/sa.err" "NOT cancelled" "  saying so"; check "$(sjobs deep-2026-12-22)" "1" "  the plist kept, so a second one finds it"
"$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --cancel > /dev/null 2>&1; check "$?$(sjobs deep-2026-12-22)" "00" "  which takes it off"
DISPATCH_LABEL="$(basename "$P" .plist)" DISPATCH_SHIP_AT=1 DISPATCH_YEAR=$(date +%Y) "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" > "$T/sa.out" 2>&1; check "$?" "0" "a fire whose plist was taken off exits 0"
has "$T/sa.out" "was taken off before its fire; not running" "  and ships nothing"
CLAUDE_UNATTENDED=1 DISPATCH_DEPTH=5 "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?" "2" "a run at the chain's bound: refused"
has "$T/sa.out" "of a chain of unattended runs" "  in the bound's words"; has "$T/sa.out" "the next step waits for Sam to start it" "  and the Stop check's"; check "$(sjobs deep-2026-12-22)" "0" "  no job written"
CLAUDE_UNATTENDED=1 DISPATCH_DEPTH=4 "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?" "0" "a run below it schedules"
has "$P" "<key>DISPATCH_DEPTH</key><string>4</string>" "  its depth in the plist"
has "$P" "<key>REGATTA_UNATTENDED</key><string>dispatch</string><key>CLAUDE_UNATTENDED</key><string>dispatch</string>" "  and its unattended mark"
CLAUDE_UNATTENDED=1 "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?" "0" "  which another unattended run may replace"
q0=$(nq)
DISPATCH_LABEL="$(basename "$P" .plist)" DISPATCH_SHIP_AT=1 DISPATCH_DEPTH=5 DISPATCH_YEAR=$(date +%Y) "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" > "$T/sa.out" 2>&1
has "$T/sa.out" "of a chain of unattended runs" "  and its fire's put meets the bound a typed one meets"
check "$(nq)" "$q0" "  nothing queued"
ln -s "$T/no-such-folder/lock" "$T/lock.link"; mv "$SJ/.dispatch-ship.lock" "$T/lock.aside"; mv "$T/lock.link" "$SJ/.dispatch-ship.lock"
"$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT2C" > /dev/null 2> "$T/sa.err"; check "$?" "1" "a lock file that cannot be opened: refused"
has "$T/sa.err" "cannot be opened, nothing scheduled" "  naming it, not another caller"
rm -f "$SJ/.dispatch-ship.lock"; mv "$T/lock.aside" "$SJ/.dispatch-ship.lock"
DISPATCH_SHIP_AT=1 "$B/dispatch" --ship docs/allheld-2026-11-23.md --repo "$R" > "$T/sa.out" 2>&1; check "$?" "0" "the fire's mark with no job label is a plain --ship"
has "$T/sa.out" "nothing of docs/allheld-2026-11-23.md is queued, every open step is held" "  run for real, never a dry run"
mkdir -p "$T/late"; RPY=$(command -v python3); RDATE=$(command -v date)
printf '#!/bin/sh\ncase "$*" in *shipqueue.py*) : > "%s/late/on";; esac\nexec "%s" "$@"\n' "$T" "$RPY" > "$T/late/python3"
printf '#!/bin/sh\n[ "$*" = +%%s ] && [ -f "%s/late/on" ] && { echo 9999999999; exit 0; }\nexec "%s" "$@"\n' "$T" "$RDATE" > "$T/late/date"
chmod +x "$T/late/python3" "$T/late/date"
PATH="$T/late:$PATH" "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT2C" > "$T/sa.out" 2> "$T/sa.err"; check "$?" "2" "a minute that goes by while the plan is read: refused"
has "$T/sa.err" "is not in the future by a minute or more, nothing scheduled" "  saying so"
check "$(sjobs deep-2026-12-22)" "0" "  no job written"
LC_SLOW_BOOT=1 "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT2C" > "$T/sa1.out" 2>&1 & W1=$!
LC_SLOW_BOOT=1 "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT3C" > "$T/sa2.out" 2>&1 & W2=$!
wait "$W1"; r1=$?; wait "$W2"; check "$r1$?" "00" "two schedules of one doc at once both exit 0"
check "$(sjobs deep-2026-12-22)" "1" "  and one job stands, the later writer's"
check "$(cat "$T/sa1.out" "$T/sa2.out" | grep -c 'replaced the scheduled ship')" "1" "  the other replaced once"

echo "ship-at: a repo two confidential scopes hold, a borrowed size reason, a name that is not ASCII"
mkdir -p "$T/u/projects/arepo" "$T/u/projects/brepo"; git init -q "$T/u/projects/arepo"; git init -q "$T/u/projects/brepo"
echo '{"repos": {"arepo": {}, "brepo": {}, "shiprepo": {}}, "scopes": {"qzone": {"repos": ["arepo", "shiprepo"], "confidential": true}, "qztwo": {"repos": ["brepo", "shiprepo"], "confidential": true}}}' > "$T/two-repos.json"
sed -e 's/Deep/Shared/' "$R/docs/deep-2026-12-22.md" > "$R/docs/shared-2026-12-22.md"
sed -e 's/Deep/Accent/' "$R/docs/deep-2026-12-22.md" > "$R/docs/résumé-2026-12-22.md"
(cd "$R" && git add docs && git commit -qm "add shared and accent docs" && git push -q origin main)
git -C "$T/u/projects/brepo" commit -q --allow-empty -m init; git -C "$T/u/projects/brepo" worktree add -q "$T/brepo-wt" 2>/dev/null
(cd "$T/brepo-wt" && CLAUDE_REPOS_JSON="$T/two-repos.json" "$B/dispatch" --ship docs/shared-2026-12-22.md --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1); check "$?" "0" "scheduled from the second scope's worktree"
P=$(ls "$SJ"/*dispatch-ship.shiprepo.shared-2026-12-22.*.plist)
BR=$(cd "$T/u/projects/brepo" && pwd -P)
has "$P" "<key>DISPATCH_ORIGIN</key><string>$BR</string>" "  its plist names that repo's main checkout"
(cd / && CLAUDE_REPOS_JSON="$T/two-repos.json" DISPATCH_LABEL="$(basename "$P" .plist)" DISPATCH_SHIP_AT=1 DISPATCH_ORIGIN="$BR" DISPATCH_YEAR=$(date +%Y) "$B/dispatch" --ship docs/shared-2026-12-22.md --repo "$R" > "$T/sa.out" 2>&1); check "$?" "0" "  its fire, from /, ships"
check "$(find "$T/u" -path '*queue-local/qztwo/*' -type f | grep -c shared)$(find "$T/u" -path '*queue-local/qzone/*' -type f | grep -c shared)" "10" "  into that scope's queue, not the first's"
LC_ALL=C.UTF-8 "$B/dispatch" --ship "docs/résumé-2026-12-22.md" --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?" "0" "a doc whose name is not ASCII is scheduled"
LC_ALL=C "$B/dispatch" --ship "docs/résumé-2026-12-22.md" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?" "0" "  and cancelled under another locale"
has "$T/sa.out" "cancelled the scheduled ship" "  which finds its job"
cat > "$R/docs/later-2026-12-22.md" <<'MD'
# Later — an oversized step behind a question (design, 2026-12-22)

## Decisions

- **D1 — Which way?** — a question
  ➤ Recommended: A
  ➤ Answer:

## Action plan — the steps, in order, with their status

- **S1 — fits** — a · session `worker` | project `shiprepo` | — · after: — · lines: 400 · status: not started
- **S2 — too big** — b · session `worker` | project `shiprepo` | — · after: D1 · lines: 1,250 · status: not started
MD
sed -e 's/Later/Free/' -e 's/after: D1/after: —/' "$R/docs/later-2026-12-22.md" > "$R/docs/free-2026-12-22.md"
(cd "$R" && git add docs && git commit -qm "add later doc" && git push -q origin main)
"$B/dispatch" --ship docs/later-2026-12-22.md --repo "$R" --at "$AT2C" --dry-run > "$T/sa.out" 2> "$T/sa.err"; check "$?" "0" "a ship whose held step is outside the size rule is still scheduled"
check "$(grep -c 'warning: .*S2.*the whole ship is refused' "$T/sa.err")" "1" "  with a warning that names the step"
"$B/dispatch" --ship docs/later-2026-12-22.md --repo "$R" --at "$AT2C" --size-why "big on purpose" --dry-run > /dev/null 2> "$T/sa.err"; hasnt "$T/sa.err" "the whole ship is refused" "  and none with --size-why"
"$B/dispatch" --ship docs/later-2026-12-22.md --repo "$R" --at "$AT2C" --only S1 --dry-run > /dev/null 2> "$T/sa.err"; hasnt "$T/sa.err" "warning: " "  nor where the picks leave it out"
"$B/dispatch" --ship docs/later-2026-12-22.md --repo "$R" --at "$AT2C" --skip S2 --dry-run > /dev/null 2> "$T/sa.err"; hasnt "$T/sa.err" "warning: " "  held for another reason and skipped too"
"$B/dispatch" --ship docs/free-2026-12-22.md --repo "$R" --at "$AT2C" --skip S2 --dry-run > /dev/null 2> "$T/sa.err"; check "$?" "0" "  a free one skipped is scheduled"; hasnt "$T/sa.err" "warning: " "  with no warning"
GIT_DIR="$T/u/projects/brepo/.git" "$B/dispatch" --ship docs/later-2026-12-22.md --repo "$R" --at "$AT2C" --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "a hook's GIT_DIR of another repo"
has "$T/sa.out" "<string>--repo</string><string>$R</string>" "  leaves the named repo's doc and plan"
mkdir -p "$T/borrow"
printf '#!/bin/sh\n"%s" "$@"; r=$?\ncase "$*" in *shipqueue.py*--dry-run*) echo "step sizes: let through by this ship'"'"'s recorded --size-why (x)" >&2;; esac\nexit $r\n' "$RPY" > "$T/borrow/python3"; chmod +x "$T/borrow/python3"
PATH="$T/borrow:$PATH" "$B/dispatch" --ship docs/deep-2026-12-22.md --repo "$R" --at "$AT2C" > /dev/null 2> "$T/sa.err"; check "$?" "2" "sizes that pass by the queue's own reason alone: refused"
has "$T/sa.err" "give --size-why TEXT" "  asking for one"
check "$(grep -c "let through by this ship's recorded --size-why" "$B/shipqueue.py")" "1" "  by the words shipqueue prints"

fi   # part 2
if part_on 1; then
echo "steps in another project: which clones qualify, the crossing, the Ship: word and the holds (ship-other-project-redo S1)"
python3 "$(dirname "$0")/ship_foreign.py" "$B" "$T" "$R" 2>&1 | tee "$T/foreign"
check "$(tail -n 1 "$T/foreign")" "foreign: all passed" "every case of ship_foreign.py"
echo "a build of another repo's step, fired: given that doc, judged against it, or refused in its words (ship-other-project-redo S2)"
python3 "$(dirname "$0")/ship_foreign_fire.py" "$B" "$T" "$R" 2>&1 | tee "$T/foreign-fire"
check "$(tail -n 1 "$T/foreign-fire")" "foreign fire: all passed" "every case of ship_foreign_fire.py"
echo "a step in another project, shipped: its build and its return seeded, queued, and met again (ship-other-project-redo S4)"
python3 "$(dirname "$0")/ship_foreign_repair.py" "$B" "$T" "$R" > "$T/foreign-repair" 2>&1 &   # clones and files of its own: beside the plan's
repair=$!
python3 "$(dirname "$0")/ship_foreign_plan.py" "$B" "$T" "$R" 2>&1 | tee "$T/foreign-plan"
check "$(tail -n 1 "$T/foreign-plan")" "foreign plan: all passed" "every case of ship_foreign_plan.py"
echo "  a pair left half made, or its build lost or parked: put right by the next run, or said (ship-other-project-redo S5)"
wait "$repair"; cat "$T/foreign-repair"
check "$(tail -n 1 "$T/foreign-repair")" "foreign repair: all passed" "every case of ship_foreign_repair.py"
echo "the single-repo ship, byte for byte as main printed it before any step went elsewhere (ship-other-project-redo G4)"
check "$(python3 "$(dirname "$0")/ship_golden.py" "$B" "$T")" "same" "ship_golden.txt: the plan, the ship, its briefs and its puts"

fi   # part 1
if part_on 2; then
echo "ship-at S2: the schedule lives on the dispatch host, and --cancel and --dry-run look there too"
# the far host is a second home on this disk: its own jobs, a clone of its own, the same config; the caller's environment
# is dropped as ssh drops it, and the command runs as a login shell there would run it
FH="$T/far"; FR="$FH/projects/shiprepo"; FJ="$FH/.local/state/wharf-runs/jobs"
mkdir -p "$FH/projects" "$FH/Library/LaunchAgents" "$FH/.claude/projects" "$FH/.claude/sessions"
git clone -q "$T/origin.git" "$FR"; git init -q "$FH/projects/brepo"
cat > "$T/far-ssh" <<EOF
#!/bin/sh
printf '%s\n' "\$*" >> "$T/far.calls"
[ -z "\${FAR_RC:-}" ] || { echo "far: refused" >&2; exit "\$FAR_RC"; }
for c in "\$@"; do :; done
cd "$FH" && exec env -u REGATTA_UNATTENDED -u CLAUDE_UNATTENDED -u AUTOFINISH_CALLER_UNATTENDED -u DISPATCH_DEPTH -u DISPATCH_ORIGIN \\
  HOME="$FH" DISPATCH_HOST=buildbox DISPATCH_DEFAULT_ON=auto sh -c "\$c"
EOF
chmod +x "$T/far-ssh"
DD=docs/deep-2026-12-22.md
export DISPATCH_SSH=false   # a call with no stand-in of its own reaches no host (S3's cancel on the host a row names)
# S2's cases are of a schedule with no record (made before S3, or one whose write failed): its row taken off
norow() { "$B/dispatch-queue" ship-schedule drop --of buildbox --label "$(basename "$(ls "$FJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)" .plist)" > /dev/null; }
far()   { DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/far-ssh" "$B/dispatch" --ship "$DD" --repo "$R" "$@"; }
fjobs() { ls "$FJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist 2>/dev/null | wc -l | tr -d ' '; }
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; check "$(sjobs deep-2026-12-22)" "1" "a schedule S1 left on this host"
P=$(ls "$SJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)
FAR_RC=255 far --at "$AT2C" > "$T/sa.out" 2> "$T/sa.err"; check "$?" "2" "a dispatch host that does not answer: refused"
has "$T/sa.err" "give --on here" "  naming the way to keep it here"; has "$T/sa.err" "the next step waits for a run to end" "  in the waiting words"
check "$(ls "$SJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist) $(fjobs)" "$P 0" "  this host's own schedule kept"
FAR_RC=7 far --at "$AT2C" > /dev/null 2> "$T/sa.err"; check "$?" "7" "a refusal there passes its exit through"
check "$(sjobs deep-2026-12-22)" "1" "  and changes nothing here"
far --at "$AT2C" --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "--at --dry-run asks the dispatch host"
has "$T/sa.out" "<string>--repo</string><string>$FR</string>" "  whose job names its own checkout"
check "$(fjobs)$(sjobs deep-2026-12-22)" "01" "  and nothing is written there or taken off here"
: > "$T/far.calls"
far --at "$AT2C" --size-why "it's one; \$HOME step" --only S1 > "$T/sa.out" 2> "$T/sa.err"; check "$?" "0" "--at schedules on the dispatch host"
check "$(wc -l < "$T/far.calls" | tr -d ' ')" "1" "  in one ssh call"
has "$T/far.calls" "buildbox-ssh " "  to its alias"; has "$T/far.calls" "--at @" "  the time as an epoch"
check "$(sed -e 's/.* --on here$/ends/' "$T/far.calls")" "ends" "  carrying --on here"
check "$(fjobs)$(sjobs deep-2026-12-22)" "10" "  one job there, and this host's own taken off"
has "$T/sa.out" "replaced the scheduled ship $(basename "$P" .plist) on this host" "  saying so"
hasnt "$T/sa.err" "looked at no other host" "  and that host's own run says nothing of a dispatch host"
FP=$(ls "$FJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)
has "$FP" "<string>--repo</string><string>$FR</string><string>--size-why</string><string>it's one; \$HOME step</string><string>--only</string><string>S1</string>" "  its call whole: that host's checkout, the size reason and the picks"
hasnt "$FP" "REGATTA_UNATTENDED" "  and no unattended mark for a person's"
far --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "a --dry-run from here"
has "$T/sa.out" "scheduled on buildbox: $(basename "$FP" .plist) " "  lists the schedule there"
has "$T/sa.out" " — dispatch --ship $DD --repo $R --cancel takes it off" "  with the cancel this host runs"
check "$(grep -c "^ship $DD" "$T/sa.out")" "1" "  and one plan"
FAR_RC=255 far --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "  with that host away, the plan still prints"
has "$T/sa.out" "what is scheduled there is not known" "  and it says what it could not see"
CLAUDE_UNATTENDED=1 far --cancel > "$T/sa.out" 2>&1; check "$?$(fjobs)" "21" "an unattended --cancel of a person's schedule there: refused, the job kept"
CLAUDE_UNATTENDED=1 far --at "$AT3C" > "$T/sa.out" 2>&1; check "$? $(ls "$FJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)" "2 $FP" "  and so is its --at"
FAR_RC=255 far --cancel > "$T/sa.out" 2>&1; check "$?" "1" "a --cancel that host does not answer exits 1"
has "$T/sa.out" "a schedule there may stand" "  saying what may stand"; hasnt "$T/sa.out" "not all of it is off" "  and claiming no more"
far --cancel --dry-run > "$T/sa.out" 2>&1; check "$?$(fjobs)" "01" "--cancel --dry-run takes nothing off there"
has "$T/sa.out" "would cancel the scheduled ship" "  and names what it would"
far --cancel > "$T/sa.out" 2>&1; check "$?$(fjobs)" "00" "--cancel from here takes it off there"
(cd "$T/brepo-wt" && CLAUDE_UNATTENDED=1 DISPATCH_DEPTH=3 far --at "$AT2C") > "$T/sa.out" 2>&1; check "$?" "0" "a dispatched run schedules there, from another repo's worktree"
FP=$(ls "$FJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)
has "$FP" "<key>DISPATCH_DEPTH</key><string>3</string>" "  its depth crosses"; has "$FP" "<key>REGATTA_UNATTENDED</key>" "  its unattended mark too"
has "$FP" "<key>DISPATCH_ORIGIN</key><string>$FH/projects/brepo</string>" "  and its folder, as that host names it"
norow; : > "$T/far.calls"
(cd "$SR" && CLAUDE_REPOS_JSON="$T/seal-repos.json" far --at "$AT3C") > /dev/null 2> "$T/sa.err"; check "$?$(wc -l < "$T/far.calls" | tr -d ' ')" "20" "a caller inside a confidential scope is refused before any ssh"
echo '{"repos": {"shiprepo": {}}, "scopes": {"open": {"repos": ["shiprepo"], "berths": ["laptop"]}}}' > "$T/berth-repos.json"
CLAUDE_REPOS_JSON="$T/berth-repos.json" far --at "$AT3C" > /dev/null 2> "$T/sa.err"; check "$?$(wc -l < "$T/far.calls" | tr -d ' ')" "20" "a repo whose berths leave the dispatch host out: refused, no ssh"
has "$T/sa.err" "leave the dispatch host buildbox out; --on here keeps" "  saying why, and the way round"
has "$T/sa.err" "if one stands, fires too" "  and what may fire beside it"; hasnt "$T/sa.err" "the next step waits" "  with no waiting words, as no wait fixes it"
CLAUDE_REPOS_JSON="$T/berth-repos.json" far --cancel > "$T/sa.out" 2>&1; check "$?$(fjobs)" "11" "  its --cancel exits 1 with the job there still standing"
has "$T/sa.out" "a schedule on the dispatch host may stand" "  and says so"
echo '{torn' > "$T/torn-far.json"; CLAUDE_REPOS_JSON="$T/torn-far.json" far --cancel > "$T/sa.out" 2>&1; check "$?" "1" "  so does one under a registry that does not read"
has "$T/sa.out" "the next step waits for a run to end" "  in the waiting words"
: > "$T/far.calls"
(cd "$SR" && CLAUDE_REPOS_JSON="$T/seal-repos.json" far --dry-run; CLAUDE_REPOS_JSON="$T/seal-repos.json" far --cancel --dry-run) > /dev/null 2>&1
check "$(wc -l < "$T/far.calls" | tr -d ' ')$(grep -c sealrepo "$T/far.calls")" "20" "a --dry-run and a --cancel from inside a confidential scope name no folder of it to that host"
: > "$T/far.calls"
DISPATCH_DEFAULT_ON=nohost "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2> "$T/sa.err"; check "$?$(sjobs deep-2026-12-22)" "20" "a dispatch host with no ssh alias: refused, never placed here"
far --at "$AT3C" --on here > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(wc -l < "$T/far.calls" | tr -d ' ')" "010" "--on here keeps the schedule on this host, with no ssh"
hasnt "$(ls "$SJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)" "--on" "  and its fire's call carries no --on"
has "$T/sa.out" "--on here looked at no other host: an earlier schedule on the dispatch host, if one stands, fires too" "  and says what may fire beside it"
CLAUDE_UNATTENDED=1 far --at "$AT2C" > /dev/null 2>&1; check "$?$(sjobs deep-2026-12-22)$(wc -l < "$T/far.calls" | tr -d ' ')" "210" "  an unattended --at over a person's schedule here: refused before any ssh"
LC_FAIL_OUT=1 far --cancel > /dev/null 2> "$T/sa.err"; check "$?$(sjobs deep-2026-12-22)" "11" "  a --cancel that leaves this host's job loaded exits 1"
far --cancel --on here > /dev/null 2>&1; check "$?$(sjobs deep-2026-12-22)$(fjobs)" "001" "  --cancel --on here takes off this host's alone"
CLAUDE_UNATTENDED=1 far --cancel > /dev/null 2>&1; check "$?$(fjobs)" "00" "  and an unattended run may cancel an unattended run's there"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" --on buildbox > /dev/null 2>&1; check "$?" "2" "--ship --at takes no other host"
"$B/dispatch" --ship "$DD" --repo "$R" --on here > /dev/null 2>&1; check "$?" "2" "  and a plain --ship no --on at all"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel --on "" > /dev/null 2>&1; check "$?" "2" "  an empty --on is none of these"
PL=$(date '+%Y%m%d%H%M')
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; P=$(ls "$SJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist); D="${P%.*.plist}.$PL.plist"; mv "$P" "$D"
printf '#!/bin/sh\nrm -f "%s"\nexec "%s" "$@"\n' "$D" "$T/far-ssh" > "$T/fire-ssh"; chmod +x "$T/fire-ssh"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/fire-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?" "0" "a schedule here that fires while the ssh is out"
has "$T/sa.out" "$(basename "$D" .plist) fired meanwhile" "  is said to have fired"
far --cancel > /dev/null 2>&1; "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; P=$(ls "$SJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)
mkdir -p "$T/ckbin"; printf '#!/bin/sh\n[ ! -e "%s" ] || rm -f "%s"\nexec "%s"\n' "$T/ssh-done" "$P" "$(command -v cksum)" > "$T/ckbin/cksum"
printf '#!/bin/sh\n: > "%s"\nexec "%s" "$@"\n' "$T/ssh-done" "$T/far-ssh" > "$T/done-ssh"; chmod +x "$T/ckbin/cksum" "$T/done-ssh"; : > "$T/calls"
PATH="$T/ckbin:$PATH" DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/done-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?" "0" "one that fires as its plist is read"
has "$T/sa.out" "$(basename "$P" .plist) fired meanwhile" "  is said to have fired"; hasnt "$T/calls" "bootout gui/$(id -u)/$(basename "$P" .plist)" "  and its fire is never booted out"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1
LC_FAIL_OUT=1 far --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)" "11" "one the launcher will not let go of here: exit 1, its job kept"
has "$T/sa.out" "so both would fire" "  saying both would fire"
far --cancel > /dev/null 2>&1
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; P=$(ls "$SJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)
printf '#!/bin/sh\necho "<!-- newer -->" >> "%s"\nexec "%s" "$@"\n' "$P" "$T/far-ssh" > "$T/newer-ssh"; chmod +x "$T/newer-ssh"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/newer-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(fjobs)" "111" "a schedule here written again for its minute while the ssh is out: kept, exit 1"
has "$T/sa.out" "was written again meanwhile: NOT taken off" "  saying so"; has "$T/sa.out" "--cancel --on here takes this one off" "  and what takes it off"
far --cancel > /dev/null 2>&1; check "$?$(sjobs deep-2026-12-22)$(fjobs)" "000" "  a plain --cancel takes both off"
mv "$FR" "$FR.away"
far --at "$AT3C" > /dev/null 2> "$T/sa.err"; check "$?" "2" "a dispatch host with no clone of the repo: --at refused"
has "$T/sa.err" "has no clone of shiprepo" "  saying so"; has "$T/sa.err" "give --on here" "  and naming the way to keep it here"
far --at "$AT3C" --on here > "$T/sa.out" 2>&1; check "$?" "0" "  --on here schedules it"
has "$T/sa.out" "--cancel --on here takes it off" "  naming the cancel for this host's job"
far --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "  a --dry-run lists it"
has "$T/sa.out" "--cancel --on here takes it off" "  with that same cancel"; has "$T/sa.out" "nothing of it is scheduled there" "  and says the other host holds none"
far --cancel > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)" "00" "  and a plain --cancel is whole, exit 0"
mv "$FR.away" "$FR"
ln -s "$R" "$T/u/projects/linkrepo"
: > "$T/far.calls"
link() { DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/far-ssh" "$B/dispatch" --ship "$DD" --repo "$T/u/projects/linkrepo" "$@"; }
far --at "$AT3C" > /dev/null 2>&1
link --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(fjobs)" "01" "a link to a checkout inside the projects folder: named by the checkout, so one schedule"
check "$(grep -c linkrepo "$T/far.calls")" "0" "  and never by the link"
echo '{"repos": {"shiprepo": {}}, "scopes": {"qzone": {"repos": ["shiprepo"], "confidential": true, "berths": ["laptop"]}}}' > "$T/qz-repos.json"
: > "$T/far.calls"
CLAUDE_REPOS_JSON="$T/qz-repos.json" link --dry-run > /dev/null 2>&1; check "$(wc -l < "$T/far.calls" | tr -d ' ')" "0" "  whose berths, not the link's, keep it off the dispatch host"
link --cancel > /dev/null 2>&1; check "$?$(fjobs)" "00" "  a --cancel by the link takes it off"
rm -f "$T/u/projects/linkrepo"; LK="$T/linked-out"; git clone -q "$T/origin.git" "$LK"; LKP=$(cd "$LK" && pwd -P)
ln -s "$LK" "$T/u/projects/linkrepo"; git clone -q "$T/origin.git" "$FH/projects/linkrepo"
: > "$T/far.calls"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/far-ssh" "$B/dispatch" --ship "$DD" --repo "$T/u/projects/linkrepo" --at "$AT3C" --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "a checkout linked into the projects folder"
has "$T/far.calls" "projects/linkrepo" "  is named to the dispatch host by its link"
ljobs() { ls "$FJ"/*dispatch-ship.linkrepo.deep-2026-12-22.*.plist 2>/dev/null | wc -l | tr -d ' '; }
link --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(ljobs)" "01" "  and scheduled there"
has "$T/sa.out" "--repo $T/u/projects/linkrepo --cancel takes it off from here" "  the printed cancel names the link too"
mv "$FH/projects/linkrepo" "$FH/projects/linkrepo.away"
link --cancel > "$T/sa.out" 2>&1; check "$?$(ljobs)" "11" "  its clone there gone since: a --cancel exits 1, the job still there"
has "$T/sa.out" "a schedule of the doc stands there" "  saying so"
link --dry-run > "$T/sa.out" 2>&1; has "$T/sa.out" "a schedule of the doc stands there" "  as a --dry-run does"
mv "$FH/projects/linkrepo.away" "$FH/projects/linkrepo"
link --cancel > "$T/sa.out" 2>&1; check "$?$(ljobs)" "00" "  that cancel takes it off once the clone is back"
printf '{"repos": {"%s": {}}, "scopes": {"qzone": {"repos": ["%s"], "confidential": true, "berths": ["laptop"]}}}' "$LKP" "$LKP" > "$T/lk-repos.json"
: > "$T/far.calls"
CLAUDE_REPOS_JSON="$T/lk-repos.json" link --at "$AT3C" > /dev/null 2> "$T/sa.err"; check "$?$(wc -l < "$T/far.calls" | tr -d ' ')" "20" "  a scope that lists the checkout by its path keeps the link off that host too, no ssh"
has "$T/sa.err" "leave the dispatch host buildbox out" "  saying why"
(cd "$LK" && DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/far-ssh" "$B/dispatch" --ship "$DD" --at "$AT3C") > /dev/null 2> "$T/sa.err"; check "$?" "2" "  typed from inside it, no --repo: refused"
has "$T/sa.err" "give --repo its link in that folder" "  naming the link as the way"
printf '{"repos": {"%s": {}}, "scopes": {"qzone": {"repos": ["%s"], "confidential": true, "berths": ["buildbox", "laptop"]}}}' "$LKP" "$LKP" > "$T/lk-in.json"
(cd "$LK" && CLAUDE_REPOS_JSON="$T/lk-in.json" link --at "$AT3C") > "$T/sa.out" 2>&1; check "$?$(ljobs)" "01" "  a confidential one its berths let there, typed from inside it: scheduled there"
has "$FJ"/*dispatch-ship.linkrepo.deep-2026-12-22.*.plist "<key>DISPATCH_ORIGIN</key><string>$FH/projects/linkrepo</string>" "  the caller's folder named by the link too"
link --cancel > /dev/null 2>&1; check "$?$(ljobs)" "00" "  and cancelled"
rm -f "$T/u/projects/linkrepo"; rm -rf "$FH/projects/linkrepo"
echo '{"repos": {"arepo": {"hosts": ["laptop"]}, "shiprepo": {}}, "scopes": {"qzone": {"repos": ["arepo", "shiprepo"], "confidential": true, "berths": ["buildbox", "laptop"]}}}' > "$T/narrow-repos.json"
: > "$T/far.calls"
(cd "$T/u/projects/arepo" && CLAUDE_REPOS_JSON="$T/narrow-repos.json" far --at "$AT3C") > /dev/null 2> "$T/sa.err"; check "$?$(wc -l < "$T/far.calls" | tr -d ' ')" "20" "a confidential caller whose own repo may not go to that host: refused, never named to it"
has "$T/sa.err" "its own berths or clone hosts leave that host out" "  saying why"
mv "$FR" "$FH/projects/ship-target"; ln -s ship-target "$FR"
far --at "$AT3C" > /dev/null 2>&1; rm -f "$FR"
far --cancel > "$T/sa.out" 2>&1; check "$? $(ls "$FJ" | grep -c 'dispatch-ship.ship-target.deep-2026-12-22')" "1 1" "a job there named by a link's target, the link gone since: --cancel exits 1"
has "$T/sa.out" "on buildbox, dispatch --ship $DD --cancel --on here takes it off, with --repo the checkout the job was made for" "  and says how it comes off"
hasnt "$T/sa.out" "--repo $R --cancel takes it off" "  never by this host's own --cancel, which a clone under the link's name would not help"
HOME="$FH" DISPATCH_HOST=buildbox "$B/dispatch" --ship "$DD" --repo "$FH/projects/ship-target" --cancel --on here > "$T/sa.out" 2>&1; check "$? $(ls "$FJ" | grep -c 'dispatch-ship.ship-target.deep-2026-12-22')" "0 0" "  as that command does"
mv "$FH/projects/ship-target" "$FR"
: > "$T/far.calls"
DISPATCH_ORIGIN="$SR" CLAUDE_REPOS_JSON="$T/seal-repos.json" far --at "$AT3C" > /dev/null 2> "$T/sa.err"; check "$?$(wc -l < "$T/far.calls" | tr -d ' ')" "20" "a DISPATCH_ORIGIN inside a confidential scope: refused as its caller would be, no ssh"
far --at "$AT3C" > /dev/null 2>&1; mv "$FR" "$FR.away"
far --at "$AT2C" > /dev/null 2> "$T/sa.err"; check "$?$(fjobs)" "21" "--at where that host's clone went and its job stands: refused"
has "$T/sa.err" "a schedule of the doc stands there" "  saying so"; has "$T/sa.err" "if one stands, fires too" "  and what fires beside an --on here"
mv "$FR.away" "$FR"
TZ=UTC far --dry-run > "$T/sa.out" 2>&1; has "$T/sa.out" "(buildbox's time)" "the listing says whose clock its time is"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1
CLAUDE_UNATTENDED=1 far --at "$AT2C" --on here > /dev/null 2> "$T/sa.err"; has "$T/sa.err" "--cancel --on here" "an unattended refusal over this host's job names the cancel for this host alone"
far --cancel > /dev/null 2>&1; check "$?$(sjobs deep-2026-12-22)$(fjobs)" "000" "  a plain --cancel then clears both"
# a dispatch there from before this road
mkdir -p "$T/old-cfg" "$T/old-home/modules/wharf-runs/bin"; printf '%s\n' "$T/old-home" > "$T/old-cfg/home"
printf '#!/bin/sh\n# from before a schedule could be sent to it\necho usage >&2\nexit 2\n' > "$T/old-home/modules/wharf-runs/bin/dispatch"; chmod +x "$T/old-home/modules/wharf-runs/bin/dispatch"
printf '#!/bin/sh\nexec env REGATTA_CONFIG="%s" "%s" "$@"\n' "$T/old-cfg" "$T/far-ssh" > "$T/old-ssh"; chmod +x "$T/old-ssh"
old() { DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/old-ssh" "$B/dispatch" --ship "$DD" --repo "$R" "$@"; }
old --at "$AT3C" > /dev/null 2> "$T/sa.err"; check "$?$(sjobs deep-2026-12-22)" "20" "a dispatch host whose copy predates this: refused"
has "$T/sa.err" "pull its regatta main, or give --on here" "  naming the pull and the way to keep it here"
old --cancel > /dev/null 2> "$T/sa.err"; check "$?" "1" "  its --cancel exits 1"; has "$T/sa.err" "what is scheduled there is not known" "  saying why"
old --dry-run > "$T/sa.out" 2>&1; check "$?$(grep -c "^ship $DD" "$T/sa.out")" "01" "  and its --dry-run still prints the plan"
printf '#!/bin/sh\n# DISPATCH_SHIP_LIST: takes a schedule, keeps no record\ncase "$*" in *--cancel*) echo "cancelled the scheduled ship LX";; *--dry-run*) echo "scheduled here: LX fires T — dispatch --ship x";; *) exit 2;; esac\n' > "$T/old-home/modules/wharf-runs/bin/dispatch"
old --at "$AT3C" > /dev/null 2> "$T/sa.err"; check "$?$(sjobs deep-2026-12-22)" "20" "one that takes a schedule and keeps no record: --at refused"; has "$T/sa.err" "pull its regatta main" "  naming the pull"
old --cancel > "$T/sa.out" 2>&1; check "$?" "0" "  a --cancel still takes one off there"; has "$T/sa.out" "cancelled the scheduled ship LX" "  in its words"
old --dry-run > "$T/sa.out" 2>&1; has "$T/sa.out" "LX fires T" "  and a --dry-run lists it"
# the next 01:30 that comes twice, both its passes: the launcher can fire at one alone
twice=$(python3 -c '
import datetime, time, zoneinfo
z = zoneinfo.ZoneInfo("America/New_York"); t = int(time.time()) // 1800 * 1800 + 172800
while True:
    d = datetime.datetime.fromtimestamp(t, z)
    if d.fold and d.minute == 30:
        break
    t += 1800
print(t - 3600, t)')
n=0; for e in $twice; do TZ=America/New_York "$B/dispatch" --ship "$DD" --repo "$R" --at "@$e" --dry-run > "$T/sa.out" 2>&1; grep -qF "comes twice on this host" "$T/sa.out" && n=$((n + 1)); done
check "$n" "1" "an @EPOCH in the pass of a repeated hour the launcher would miss is refused, the other not"
# an alias that reaches this same machine, its own name being another than wharf-runs/dispatch-host's
printf '#!/bin/sh\nfor c in "$@"; do :; done\nexec env DISPATCH_HOST=buildbox sh -c "$c"\n' > "$T/self-ssh"; chmod +x "$T/self-ssh"
self() { DISPATCH_DEFAULT_ON=auto DISPATCH_HOST=buildbox-2 DISPATCH_SSH="$T/self-ssh" "$B/dispatch" --ship "$DD" --repo "$R" "$@"; }
self --at "$AT3C" > /dev/null 2>&1; check "$?$(sjobs deep-2026-12-22)" "01" "a dispatch host reached under another name of this machine"
self --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)" "01" "  the same --at again keeps the job it wrote"
hasnt "$T/sa.out" "on this host (it was" "  and claims no other taken off"
check "$(ls -A "$SJ" | grep -c 'dispatch-ship.mark')" "0" "  no mark file left behind"
self --cancel > /dev/null 2>&1
OUT="$T/outside-repo"; git init -q "$OUT"; OUTP=$(cd "$OUT" && pwd -P)
printf '{"repos": {"arepo": {}, "shiprepo": {}}, "scopes": {"qzone": {"repos": ["arepo", "shiprepo"], "confidential": true, "berths": ["buildbox", "laptop"]}, "qztwo": {"repos": ["%s", "shiprepo"], "confidential": true, "berths": ["buildbox", "laptop"]}}}' "$OUTP" > "$T/out-repos.json"
: > "$T/far.calls"
(cd "$OUT" && CLAUDE_REPOS_JSON="$T/out-repos.json" far --at "$AT3C") > /dev/null 2> "$T/sa.err"; check "$?$(wc -l < "$T/far.calls" | tr -d ' ')" "20" "a confidential caller whose folder that host cannot be told: refused, no ssh"
has "$T/sa.err" "whose queue the ship enters" "  saying why"
(cd "$OUT" && far --at "$AT3C" --dry-run) > "$T/sa.out" 2>&1; check "$?" "0" "  one in no scope goes on"
far --at "$AT3C" --size-why "small on purpose" > /dev/null 2>&1
: > "$T/far.calls"; far --dry-run > "$T/sa.out" 2>&1
has "$T/far.calls" "DISPATCH_SHIP_LIST=1" "a --dry-run asks that host for its schedules alone"
check "$(DISPATCH_SHIP_LIST=1 "$B/dispatch" --ship "$DD" --repo "$R" --dry-run --on here 2>&1 | grep -c "^ship $DD")" "0" "  which prints no plan of its own"
far --cancel > /dev/null 2>&1

echo "ship-at S3: the host that holds a schedule keeps its row on the hosts ref, for display and one cancel"
row() { "${QGIT[@]}" show refs/regatta/hosts:scheduled-ships.json 2>/dev/null | python3 -c '
import json, sys
t = sys.stdin.read()
r = (json.loads(t) if t else {}).get("shiprepo:" + sys.argv[1])
print("%s %s %s" % (r["host"], r["label"], " ".join(r["picks"])) if r else "none")' "${1:-$DD}"; }
how() { "${QGIT[@]}" show refs/regatta/hosts:scheduled-ships.json 2>/dev/null | python3 -c '
import json, sys
t = sys.stdin.read()
r = (json.loads(t) if t else {}).get("shiprepo:" + sys.argv[1])
print("none" if not r else "%s %d/%d %s" % (r["state"], r["tries"], r["max_tries"], r["last_error"]) if "state" in r else "scheduled")' "$DD"; }   # what the doc's row says of its last fire
fplist() { basename "$(ls "$FJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)" .plist; }
hplist() { basename "$(ls "$SJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist)" .plist; }
setrow() {   # HOST LABEL: the doc's row as HOST wrote it
  DISPATCH_HOST="$1" "$B/dispatch-queue" ship-schedule put --repo "$R" --doc "$DD" --label "$2" --when "$AT3" > /dev/null; }
check "$(row)" "none" "no row is left once every schedule is off"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" --dry-run > /dev/null 2>&1; check "$(row)" "none" "a --dry-run writes none"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" --only S1 > "$T/sa.out" 2>&1; check "$?" "0" "a schedule on this host"
check "$(row)" "laptop $(hplist) --only S1" "  has its row: the host, the job's label and the picks"
DISPATCH_HOST=buildbox "$B/dispatch" --queue --all > "$T/sa.out" 2>&1
has "$T/sa.out" "shiprepo $DD · fires $AT3C · on laptop · --only S1" "  which dispatch --queue --all lists from another host"
"$B/dispatch" --ship "$DD" --repo "$R" --dry-run > "$T/sa.out" 2>&1
has "$T/sa.out" "the fleet's record: $(hplist) on laptop, for $AT3C" "  and the doc's --dry-run too"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$(row)" "laptop $(hplist) " "a second --at: the row is the new job's"
hasnt "$T/sa.out" "the fleet's record named" "  and no other host is asked for one of this host's own"
L=$(hplist); LC_FAIL_BOOT=1 "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; check "$(row)" "laptop $L " "  one whose bootstrap fails leaves the row"
LC_FAIL_OUT=1 "$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1; check "$(row)" "laptop $L " "  so does a --cancel whose job the launcher keeps"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel --dry-run > /dev/null 2>&1; check "$(row)" "laptop $L " "  and a --cancel --dry-run"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1; check "$?$(row)" "0none" "a --cancel takes the row off with the job"
setrow laptop "$L"; "$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?$(row)" "0none" "  and one its job left behind"
far --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(row)" "0buildbox $(fplist) " "a schedule sent to the dispatch host: that host's row"
far --cancel > /dev/null 2>&1; check "$(row)" "none" "  gone with a --cancel from here"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; : > "$T/far.calls"
far --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)" "0buildbox $(fplist) 0" "this host's own schedule moves there, its row with it"
check "$(wc -l < "$T/far.calls" | tr -d ' ')" "1" "  in one ssh call: that host asks this one for nothing"
hasnt "$T/sa.out" "the fleet's record named" "  nor says it did"
far --cancel > /dev/null 2>&1   # a second schedule typed on this host while the first one's ssh is out
printf '#!/bin/sh\nDISPATCH_SSH=false "%s" --ship "%s" --repo "%s" --at "%s" --on here > /dev/null 2>&1\nexec "%s" "$@"\n' "$B/dispatch" "$DD" "$R" "$AT3C" "$T/far-ssh" > "$T/mid-ssh"; chmod +x "$T/mid-ssh"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/mid-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(fjobs)" "111" "one made here while another's ssh is out: both stand, exit 1"
has "$T/sa.out" "was made on this host meanwhile, $(hplist), so both may fire" "  and it is said"; far --cancel > /dev/null 2>&1
printf '#!/bin/sh\n"%s" "$@"; rc=$?\n[ -e "%s/once" ] || { : > "%s/once"; DISPATCH_SSH="%s/far-ssh" "%s" --ship "%s" --repo "%s" --at "%s" --on here > /dev/null 2>&1; }\nexit $rc\n' "$T/far-ssh" "$T" "$T" "$T" "$B/dispatch" "$DD" "$R" "$AT3C" > "$T/mid-ssh"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/mid-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)$(fjobs)" "1laptop $(hplist) 10" "  one made once the dispatch host's stood took its place"
has "$T/sa.out" "a newer schedule of the doc was made on this host meanwhile, $(hplist)" "  and it is said"; hasnt "$T/sa.out" "takes this one off" "  with no cancel of the one that is left"; hasnt "$T/sa.out" "scheduled on buildbox for" "  nor the other called scheduled"; far --cancel > /dev/null 2>&1; far --at "$AT3C" > /dev/null 2>&1
: > "$T/far.calls"
far --at "$AT2C" --on here > "$T/sa.out" 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)$(fjobs)" "0laptop $(hplist) 10" "--on here over a schedule the record names elsewhere: that one is cancelled there"
check "$(grep -c -- '--cancel --on here$' "$T/far.calls")$(wc -l < "$T/far.calls" | tr -d ' ')" "11" "  by one --cancel --on here"
hasnt "$T/sa.out" "looked at no other host" "  and nothing is said to fire beside it"
far --cancel > /dev/null 2>&1; far --at "$AT3C" > /dev/null 2>&1
FAR_RC=255 far --at "$AT2C" --on here > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "0laptop $(hplist) 1" "  that host away: this schedule stands, its row too"
has "$T/sa.out" "buildbox's schedule of the doc may stand beside this one" "  and says what may fire beside it"
hasnt "$T/sa.out" "run --cancel again" "  never naming a cancel that would take this one off"
far --cancel > /dev/null 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)$(fjobs)" "0none00" "  a plain --cancel takes both off"
# the dispatch host changed: the schedule stands on the former one, which only the record names
far --at "$AT3C" > /dev/null 2>&1
was() { DISPATCH_DEFAULT_ON=laptop DISPATCH_SSH="$T/far-ssh" "$B/dispatch" --ship "$DD" --repo "$R" "$@"; }
was --cancel --dry-run > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "0buildbox $(fplist) 1" "the dispatch host changed since: --cancel --dry-run"
has "$T/sa.out" "would cancel the scheduled ship $(fplist)" "  looks on the host the row names, and changes nothing"
FAR_RC=255 was --cancel > "$T/sa.out" 2>&1; check "$?$(fjobs)" "11" "  that host away: --cancel exits 1"
has "$T/sa.out" "ship-schedule drop --of buildbox --label $(fplist)" "  naming what clears its row should it be gone for good"
CLAUDE_UNATTENDED=1 was --cancel > "$T/sa.out" 2>&1; check "$?$(fjobs)" "11" "  an unattended --cancel is refused there, a person's schedule"
hasnt "$T/sa.out" "is gone for good" "  with no word of a host that answered being gone"
was --cancel --on here > /dev/null 2>&1; check "$?$(fjobs)" "01" "  --cancel --on here looks at this host alone"
CLAUDE_UNATTENDED=1 was --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(fjobs)" "011" "  an unattended --at never takes a person's off there"
has "$T/sa.out" "both would fire" "  and says both stand"; hasnt "$T/sa.out" "from this host the command is" "  naming no cancel from here, which would take the new one off"
hasnt "$T/sa.out" "end with the WAITING line" "  nor one for a person to run, as this schedule stands"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel --on here > /dev/null 2>&1; setrow buildbox "$(fplist)"
was --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)$(fjobs)" "0laptop $(hplist) 10" "  a new --at cancels the former host's"
was --cancel > /dev/null 2>&1; far --at "$AT3C" > /dev/null 2>&1; was --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "0none0" "  and so does a --cancel"
far --at "$AT3C" > /dev/null 2>&1; echo "laptop:writes" > "$(cfg_own wharf-runs/queue-mode)"; was --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "0none0" "  from a host that only writes to the queue home too"; rm -f "$(cfg_own wharf-runs/queue-mode)"
was --at "$AT3C" > /dev/null 2>&1; was --cancel > /dev/null 2>&1   # this host's last copy holds no row
far --at "$AT3C" > /dev/null 2>&1; "$B/dispatch-queue" ship-schedule get > /dev/null; mv "$T/queue.git" "$T/queue.away"
was --cancel --dry-run > "$T/sa.out" 2>&1; has "$T/sa.out" "the fleet's record is as this host last read it" "the home away: a --cancel says it reads its last copy"
has "$T/sa.out" "would cancel the scheduled ship $(fplist)" "  and looks on the host that names"
was --cancel --on here > /dev/null 2>&1; check "$?" "0" "  --cancel --on here, which asks for this host alone, exits 0"
was --cancel > "$T/sa.out" 2>&1; check "$?$(fjobs)" "10" "  a plain one takes that host's off and exits 1: a newer schedule elsewhere may stand"
mv "$T/queue.away" "$T/queue.git"; far --at "$AT3C" > /dev/null 2>&1
# the cancel a new schedule sends names the job it replaced: one written there since is a newer word
L=$(fplist); far --at "$AT2C" > /dev/null 2>&1; setrow buildbox "$L"
was --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(fjobs)" "011" "a job written on the former host since its row was read stays"
hasnt "$T/sa.out" "cancelled the scheduled ship" "  untouched"; has "$T/sa.out" "buildbox's schedule of the doc may stand beside this one" "  and is said to"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel --on here > /dev/null 2>&1
L=$(fplist); P=${L%.*}.202001010900; cp "$FJ/$L.plist" "$FJ/$P.plist"; setrow buildbox "$L"
was --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(fjobs)" "011" "  one whose minute is long past too"
has "$T/sa.out" "named: $P was to fire 2020-01-01 09:00 and did not" "  as a fire that never came"; rm -f "$FJ/$P.plist"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel --on here > /dev/null 2>&1; far --at "$AT2C" > /dev/null 2>&1; L=$(fplist)
# the home away for the former host alone: its words name no cancel, which typed here would take the new schedule off
printf '#!/bin/sh\nmv "%s/queue.git" "%s/queue.away"\n"%s/far-ssh" "$@"; rc=$?\nmv "%s/queue.away" "%s/queue.git"\nexit $rc\n' "$T" "$T" "$T" "$T" "$T" > "$T/away-ssh"; chmod +x "$T/away-ssh"
DISPATCH_DEFAULT_ON=laptop DISPATCH_SSH="$T/away-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(fjobs)" "010" "the former host cannot reach the home: its schedule is off"
has "$T/sa.out" "is not known" "  and it says what it could not read"; hasnt "$T/sa.out" "run --cancel again" "  naming no cancel, which would take the new one off"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel --on here > /dev/null 2>&1; far --at "$AT2C" > /dev/null 2>&1; L=$(fplist)
# a row whose host holds the repo no more
mv "$FR" "$FR.away"; P=$(ls "$FJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist); mv "$P" "$T/plist.away"; setrow buildbox "$L"
far --cancel > "$T/sa.out" 2>&1; check "$?$(row)" "0none" "the dispatch host has no clone and no job: a --cancel takes its row off"
mv "$FR.away" "$FR"
setrow gonehost org.t.dispatch-ship.x.y.h0.1; was --cancel > "$T/sa.out" 2>&1; check "$?" "1" "a row of a host with no ssh alias: --cancel exits 1"
has "$T/sa.out" "the fleet's record names gonehost, which has no line in wharf-runs/ssh" "  saying so"
git init -q "$T/outrepo"; DISPATCH_HOST=buildbox "$B/dispatch-queue" ship-schedule put --repo "$T/outrepo" --doc docs/o.md --label org.t.dispatch-ship.o.o.h0.1 --when "$AT3" > /dev/null
DISPATCH_DEFAULT_ON=laptop "$B/dispatch" --ship docs/o.md --repo "$T/outrepo" --cancel > "$T/sa.out" 2>&1; check "$?" "1" "a row of a checkout outside the projects folder: no host can be told which it is"
has "$T/sa.out" "drop --of buildbox --label org.t.dispatch-ship.o.o.h0.1" "  and what clears its row is named"; "$B/dispatch-queue" ship-schedule drop --of buildbox --label org.t.dispatch-ship.o.o.h0.1 > /dev/null
setrow buildbox org.t.dispatch-ship.x.y.h0.1; was --cancel > "$T/sa.out" 2>&1; check "$?$(row)" "0none" "a row whose host holds no such job goes once that host says so"
# a host back on a copy from before the record, which a row names: it takes its job off, and the row goes from here
setrow buildbox org.t.dispatch-ship.x.y.h0.1; old --cancel > "$T/sa.out" 2>&1; check "$?$(row)" "1buildbox org.t.dispatch-ship.x.y.h0.1 " "a row of a host back on a copy that keeps no record: --cancel exits 1, the row kept"
has "$T/sa.out" "pull its regatta main" "  naming the pull"
OLDL=org.t.dispatch-ship.x.y.h0.1
printf '#!/bin/sh\n# DISPATCH_SHIP_LIST: takes a schedule, keeps no record\ncase "$*" in *--dry-run*) echo "would cancel the scheduled ship %s (it fires T)";; *) echo "cancelled the scheduled ship %s (it was to fire T)";; esac\n' "$OLDL" "$OLDL" > "$T/old-home/modules/wharf-runs/bin/dispatch"
oldwas() { DISPATCH_DEFAULT_ON=laptop DISPATCH_SSH="$T/old-ssh" "$B/dispatch" --ship "$DD" --repo "$R" "$@"; }
for x in old oldwas; do
  setrow buildbox "$OLDL"; $x --cancel --dry-run > "$T/sa.out" 2>&1; check "$?$(row)" "0buildbox $OLDL " "  ($x) one that holds the job: a --cancel --dry-run exits 0, the row kept"
  has "$T/sa.out" "would cancel the scheduled ship $OLDL" "  listing the job"
  $x --cancel > "$T/sa.out" 2>&1; check "$?$(row)" "0none" "  its --cancel exits 0 and the row goes"
  has "$T/sa.out" "cancelled the scheduled ship $OLDL" "  the job taken off there"
done
# nothing scheduled here and no file can be made here: the call goes to the dispatch host all the same
if [ "$(id -u)" != 0 ]; then
  chmod 555 "$SJ"; far --at "$AT3C" > "$T/sa.out" 2>&1; x="$?$(fjobs)"; chmod 755 "$SJ"; check "$x" "01" "a jobs folder here that takes no file, no job in it: scheduled on the dispatch host"; far --cancel > /dev/null 2>&1
fi
# a dispatch host that writes its rows under another name than wharf-runs/ssh gives it
sed 's/DISPATCH_HOST=buildbox /DISPATCH_HOST=buildbox-new /' "$T/far-ssh" > "$T/named-ssh"; chmod +x "$T/named-ssh"
named() { DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/named-ssh" "$B/dispatch" --ship "$DD" --repo "$R" "$@"; }
named --at "$AT3C" > /dev/null 2>&1; check "$(row)" "buildbox-new $(fplist) " "the dispatch host names itself otherwise"
named --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "0none0" "  a --cancel that took its schedule off exits 0"; hasnt "$T/sa.out" "has no line in wharf-runs/ssh" "  and looks for no third host"
named --at "$AT3C" > /dev/null 2>&1; named --cancel --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "  its --dry-run too"; has "$T/sa.out" "would cancel the scheduled ship $(fplist)" "  listing the job"
CLAUDE_UNATTENDED=1 named --cancel > "$T/sa.out" 2>&1; check "$?$(fjobs)" "11" "  an unattended --cancel is refused there, a person's schedule"
has "$T/sa.out" "unless that is the name buildbox gives itself" "  the row's name said to be that host's, maybe"; hasnt "$T/sa.out" "is gone for good" "  and no command that would clear a standing schedule's row"
echo "buildbox-new:buildbox-ssh" >> "$(cfg_own wharf-runs/ssh)"; named --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "0buildbox-new $(fplist) 1" "  the same minute again, an ssh line for that name too: the new job stands"
has "$T/sa.out" "unless that is the name buildbox gives itself" "  and no cancel is sent for it"; sedi '$d' "$(cfg_own wharf-runs/ssh)"
named --cancel --dry-run > "$T/sa.out" 2>&1
hasnt "$T/sa.out" "has no line in wharf-runs/ssh" "  and no third host"; named --cancel > /dev/null 2>&1
# this host renamed since it scheduled, no ssh line for its earlier name
as2() { DISPATCH_HOST=laptop-2 "$B/dispatch" --ship "$DD" --repo "$R" "$@"; }
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; as2 --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)" "0none0" "a host renamed since: --cancel takes job and row off"
hasnt "$T/sa.out" "names laptop" "  and looks for no host of its earlier name"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; as2 --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)" "0laptop-2 $(hplist) 1" "  a new --at takes its place"
hasnt "$T/sa.out" "both would fire" "  with no word of a twin"; as2 --cancel > /dev/null 2>&1
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1
DISPATCH_HOST=laptop-2 far --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)$(fjobs)" "0buildbox $(fplist) 01" "  and so does one on the dispatch host"
hasnt "$T/sa.out" "both would fire" "  which looks for no host of that name either"; far --cancel > /dev/null 2>&1
printf '#!/bin/sh\nread -r _ new _\ncase "$(git log -1 --format=%%B "$new")" in *"put by buildbox"*) exit 1;; esac\n' > "$T/queue.git/hooks/pre-receive"; chmod +x "$T/queue.git/hooks/pre-receive"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1
DISPATCH_HOST=laptop-2 far --at "$AT2C" > "$T/sa.out" 2>&1; rm -f "$T/queue.git/hooks/pre-receive"; check "$?$(row)$(sjobs deep-2026-12-22)$(fjobs)" "0none01" "  one that writes no row there leaves none under the earlier name"; has "$T/sa.out" "the fleet's record of it was not written" "  its write refused"; far --cancel > /dev/null 2>&1
# a --cancel that meets the job as it fires, its row under the earlier name: its own, no other host's
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; L=$(hplist); mv "$SJ/$L.plist" "$T/plist.away"
DISPATCH_HOST=laptop-2 python3 -c 'import fcntl, subprocess, sys
f = open(sys.argv[1], "w"); fcntl.flock(f, fcntl.LOCK_EX); sys.exit(subprocess.call(sys.argv[2:]))' "$SJ/.$L.firing" "$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?$(row)" "1laptop $L " "a host renamed since whose job is firing: --cancel exits 1, its row kept"
has "$T/sa.out" "$L is firing now: NOT cancelled" "  saying so"; hasnt "$T/sa.out" "names laptop" "  and takes its earlier name for no other host"
rm -f "$SJ/.$L.firing"; mv "$T/plist.away" "$SJ/$L.plist"; as2 --cancel > /dev/null 2>&1; check "$(row)$(sjobs deep-2026-12-22)" "none0" "  cancelled once it fires no more"
# a job that stands for another checkout of the repo (a link that led elsewhere, a clone made again): said, its row kept
apart() { local l="${1%.h*}.h00000000.${1##*.}"; mv "$2/$1.plist" "$2/$l.plist"; echo "$l"; }
far --at "$AT3C" > /dev/null 2>&1; P=$(apart "$(fplist)" "$FJ"); setrow buildbox "$P"
far --cancel --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "a job of the row's under another checkout there: --cancel --dry-run"; has "$T/sa.out" "for another checkout of its repo: $P" "  names it"
far --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "1buildbox $P 1" "  a --cancel exits 1, its row kept"
has "$T/sa.out" "typed on buildbox, DISPATCH_SHIP_ONLY=$P dispatch --ship $DD --repo $FR --cancel --on here takes it off" "  naming what takes it off"
cp -R "$REGATTA_CONFIG" "$T/config-lost"; echo "$T/no-such-home.git" > "$T/config-lost/wharf-runs/queue-repo"
printf '#!/bin/sh\nREGATTA_CONFIG="%s" exec "%s/far-ssh" "$@"\n' "$T/config-lost" "$T" > "$T/lost-ssh"; chmod +x "$T/lost-ssh"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/lost-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "1buildbox $P 1" "  so too where that host reads no record: the caller names it the job"
was --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(fjobs)" "011" "  a new --at elsewhere"; has "$T/sa.out" "buildbox's schedule of the doc may stand beside this one" "  says both stand"
rm -f "$FJ/$P.plist"; P=$(apart "$(hplist)" "$SJ"); setrow laptop "$P"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)" "1laptop $P 1" "  the same on this host: --cancel exits 1, row and job kept"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)" "02" "  a new --at beside it"; has "$T/sa.out" "both would fire" "  says so"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel --on here > /dev/null 2>&1; setrow laptop "$P"
sed "s#<string>--repo</string><string>[^<]*#<string>--repo</string><string>$T/no-checkout#" "$SJ/$P.plist" > "$T/p.plist"; mv "$T/p.plist" "$SJ/$P.plist"
far --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)$(fjobs)" "1buildbox $(fplist) 11" "  one sent to the dispatch host exits 1, both standing"; has "$T/sa.out" "both would fire" "  and says so"
has "$T/sa.out" "--repo $T/no-checkout --cancel --on here takes it off, once that folder is a checkout of the repo again" "  naming a checkout that is gone as gone"
rm -f "$SJ/$P.plist"; far --cancel > /dev/null 2>&1
# the printed command takes off that one job: the new schedule stands
mkdir -p "$T/old"; git clone -q "$T/origin.git" "$T/old/swap"; ln -s "$T/old/swap" "${R%/*}/swap"
swap() { "$B/dispatch" --ship "$DD" --repo "$1" "${@:2}"; }; swjobs() { ls "$SJ"/*dispatch-ship.swap.*.plist 2>/dev/null; }
swap "${R%/*}/swap" --at "$AT3C" > /dev/null 2>&1; P=$(basename "$(swjobs)" .plist); rm "${R%/*}/swap"; git clone -q "$T/origin.git" "${R%/*}/swap"
swap "${R%/*}/swap" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(swjobs | wc -l | tr -d ' ')" "02" "a link that became a clone: the old checkout's job and the new one's"
has "$T/sa.out" "DISPATCH_SHIP_ONLY=$P dispatch --ship $DD --repo $T/old/swap --cancel --on here takes it off" "  the command named"
DISPATCH_SHIP_ONLY="$P" swap "$T/old/swap" --cancel --on here > "$T/sa.out" 2>&1; check "$?$(swjobs | wc -l | tr -d ' ')$(ls "$SJ/$P.plist" 2>/dev/null)" "01" "  takes the old one off alone, exit 0"
hasnt "$T/sa.out" "takes it off" "  naming no second command"; "$B/dispatch" --queue --all > "$T/sa.out" 2>&1; has "$T/sa.out" "swap $DD · fires $AT2C" "  the new one's row kept"
swap "${R%/*}/swap" --cancel > /dev/null 2>&1; rm -rf "$T/old" "$T/u/projects/swap"
# a caller with no queue home, whose dispatch host reads the record for it
cp -R "$REGATTA_CONFIG" "$T/config-nohome"; rm -f "$T/config-nohome/wharf-runs/queue-repo"
printf '#!/bin/sh\nREGATTA_CONFIG="%s" exec "%s/far-ssh" "$@"\n' "$REGATTA_CONFIG" "$T" > "$T/home-ssh"; chmod +x "$T/home-ssh"
nohome() { REGATTA_CONFIG="$T/config-nohome" DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/home-ssh" "$B/dispatch" --ship "$DD" --repo "$R" "$@"; }
setrow thirdhost org.t.dispatch-ship.x.y.h0.1
nohome --cancel > "$T/sa.out" 2>&1; check "$?$(row)" "1thirdhost org.t.dispatch-ship.x.y.h0.1 " "no queue home here, the row names a third host: --cancel exits 1"
has "$T/sa.out" "the fleet's record names thirdhost" "  naming that host"
nohome --cancel --dry-run > /dev/null 2>&1; check "$?" "0" "  its --dry-run exits 0"
echo off > "$T/config-nohome/wharf-runs/queue-repo"; nohome --cancel > "$T/sa.out" 2>&1; check "$?$(grep -c "the fleet's record names thirdhost" "$T/sa.out")" "11" "  a home that is off is none: the same"
nohome --dry-run > "$T/sa.out" 2>&1; has "$T/sa.out" "the fleet's record was not read" "  and its plan says so"; rm -f "$T/config-nohome/wharf-runs/queue-repo"
far --cancel --on here > /dev/null 2>&1; check "$?" "0" "  and a --cancel --on here typed with a home still asks for this host alone"
"$B/dispatch-queue" ship-schedule drop --of thirdhost --label org.t.dispatch-ship.x.y.h0.1 > /dev/null
nohome --cancel > /dev/null 2>&1; check "$?" "0" "  with no row it exits 0"
mv "$FR" "$FR.away"; nohome --cancel > "$T/sa.out" 2>&1; check "$?" "1" "  a dispatch host with no clone, which reads no record: exit 1"; has "$T/sa.out" "nor did it read the fleet's record" "  saying so"
check "$(grep -nE 'has no clone of|nor did it read' "$T/sa.out" | sed -E 's/.*(no clone of|nor did).*/\1/' | tr '\n' ,)" "no clone of,nor did," "  after the line it speaks of"
nohome --cancel --dry-run > /dev/null 2>&1; check "$?" "0" "  its --dry-run exits 0"; mv "$FR.away" "$FR"
printf '#!/bin/sh\nREGATTA_CONFIG="%s" exec "%s/far-ssh" "$@"\n' "$T/config-nohome" "$T" > "$T/noone-ssh"; chmod +x "$T/noone-ssh"
REGATTA_CONFIG="$T/config-nohome" DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/noone-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?" "1" "  one with a clone and no queue home of its own: exit 1"; has "$T/sa.out" "neither host has a queue home" "  saying so"
# a dispatch host on a copy from before the record: it takes its job off for a caller with no queue home too
oldnohome() { REGATTA_CONFIG="$T/config-nohome" DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/old-ssh" "$B/dispatch" --ship "$DD" --repo "$R" "$@"; }
oldnohome --cancel --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "no queue home here, a dispatch host from before the record: --cancel --dry-run exits 0"; has "$T/sa.out" "would cancel the scheduled ship $OLDL" "  listing the job"
oldnohome --cancel > "$T/sa.out" 2>&1; check "$?" "1" "  its --cancel exits 1"; has "$T/sa.out" "cancelled the scheduled ship $OLDL" "  the job taken off there"
has "$T/sa.out" "buildbox did not read the fleet's record" "  saying what is not known"; hasnt "$T/sa.out" "pull its regatta main" "  and refusing nothing there"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; nohome --cancel --dry-run > "$T/sa.out" 2>&1; hasnt "$T/sa.out" "the fleet's record names laptop" "  a job of this host's own, its home gone since: --cancel --dry-run names no third host"
nohome --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(sjobs deep-2026-12-22)" "0none0" "  --cancel takes it off, and the dispatch host its row"
nohome --dry-run > "$T/sa.out" 2>&1; has "$T/sa.out" "the fleet's record was not read" "  a --dry-run says the record was not read"
# the dispatch host itself with no queue home: no other host is asked for the record, so it says so (the landing review)
atnohome() { REGATTA_CONFIG="$T/config-nohome" DISPATCH_DEFAULT_ON='' DISPATCH_SSH="$T/home-ssh" "$B/dispatch" --ship "$DD" --repo "$R" "$@"; }
atnohome --cancel > "$T/sa.out" 2>&1; check "$?" "1" "the dispatch host has no queue home: its own --cancel exits 1"; has "$T/sa.out" "so the fleet's record was not read" "  saying so"
atnohome --cancel --on here > /dev/null 2>&1; check "$?" "0" "  one with --on here asks for this host alone: exit 0"
atnohome --dry-run > "$T/sa.out" 2>&1; has "$T/sa.out" "so the fleet's record was not read" "  its --dry-run says so too"
rm "$T/config-nohome/wharf-runs/ssh"; atnohome --cancel > "$T/sa.out" 2>&1; check "$?" "0" "  a machine that names no other host: exit 0"; hasnt "$T/sa.out" "was not read" "  and no word of the record"
# two links to one checkout outside the projects folder: the replaced job's row goes whatever name it was written under
git clone -q "$T/origin.git" "$T/outclone"; ln -s "$T/outclone" "${R%/*}/alink"; ln -s "$T/outclone" "${R%/*}/zlink"
# the doc's own rows alone: an earlier case's fire with no queue home leaves its doc's
rows() { "${QGIT[@]}" show refs/regatta/hosts:scheduled-ships.json 2>/dev/null | python3 -c 'import json, sys; t = sys.stdin.read(); print(" ".join(sorted(k for k in (json.loads(t) if t else {}) if k.endswith(sys.argv[1]))))' ":$DD"; }
"$B/dispatch" --ship "$DD" --repo "${R%/*}/zlink" --at "$AT3C" > /dev/null 2>&1; check "$?$(rows)" "0zlink:$DD" "a checkout with two links, scheduled by the second: the one typed keys its row"
"$B/dispatch" --ship "$DD" --repo "${R%/*}/zlink/docs" --at "$AT2C" > /dev/null 2>&1; check "$?$(rows)" "0zlink:$DD" "  a folder under it too"
"$B/dispatch" --ship "${R%/*}/zlink/$DD" --at "$AT3C" > /dev/null 2>&1; check "$?$(rows)" "0zlink:$DD" "  and the doc's own path through it, with no --repo"
# another host holds the repo under that name alone; a call typed there, and a third host whose jobs are its own
TH="$T/third"; mkdir -p "$TH/projects" "$TH/Library/LaunchAgents" "$TH/.claude/projects" "$TH/.claude/sessions"
git clone -q "$T/origin.git" "$FH/projects/zlink"; git clone -q "$T/origin.git" "$FH/projects/alink"; git clone -q "$T/origin.git" "$TH/projects/zlink"
sed -e "s#$FH#$TH#g" -e 's/DISPATCH_HOST=buildbox /DISPATCH_HOST=thirdhost /' "$T/far-ssh" > "$T/third-ssh"; chmod +x "$T/third-ssh"
printf '#!/bin/sh\ncase " $* " in *" third-alias "*) exec "%s" "$@";; esac\nexec "%s" "$@"\n' "$T/third-ssh" "$T/far-ssh" > "$T/two-ssh"; chmod +x "$T/two-ssh"
there() { "$T/$1-ssh" "$1-alias" "'$B/dispatch' --ship $DD --repo \"\$HOME\"/projects/$2 $3"; }
tjobs() { ls "$TH/.local/state/wharf-runs/jobs"/*.dispatch-ship.*.plist 2>/dev/null | wc -l | tr -d ' '; }
there far zlink --cancel > "$T/sa.out" 2>&1; check "$?$(rows)" "1zlink:$DD" "  so a --cancel on a host that knows the repo by that name alone finds it"; has "$T/sa.out" "the fleet's record names laptop" "  naming this host"
"$B/dispatch" --ship "$DD" --repo "$T/outclone" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(rows)" "0alink:$DD" "  then by its path: one row, the new job's"; has "$T/sa.out" "replaced the scheduled ship" "  the first replaced"
"$B/dispatch" --ship "$DD" --repo "$T/outclone" --cancel > /dev/null 2>&1; check "$?$(rows)" "0" "  and none once it is cancelled"
# two other hosts, each with a schedule of its own under one of those names
cp "$REGATTA_CONFIG/wharf-runs/ssh" "$T/ssh.keep"; echo "thirdhost:third-alias" >> "$(cfg_own wharf-runs/ssh)"
two() { DISPATCH_SSH="$T/two-ssh" "$B/dispatch" --ship "$DD" --repo "${R%/*}/alink" "$@"; }
there far alink "--on here --at '$AT3C'" > /dev/null 2>&1; there third zlink "--on here --at '$AT3C'" > /dev/null 2>&1; check "$(rows)$(tjobs)" "alink:$DD zlink:${DD}1" "two hosts, each with a schedule under its own name of the repo"
two --dry-run > "$T/sa.out" 2>&1; check "$(grep -c "the fleet's record: .* on \(buildbox\|thirdhost\), for" "$T/sa.out")" "2" "  a plan here lists both"; has "$T/sa.out" "--repo ${R%/*}/alink --cancel looks there too" "  naming the repo by its link, which those hosts can be told"
two --cancel --dry-run > "$T/sa.out" 2>&1; has "$T/sa.out" "on buildbox:" "  a --cancel --dry-run asks the one"; has "$T/sa.out" "on thirdhost:" "  and the other"
two --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(rows)$(ls "$FJ"/*dispatch-ship.alink.*.plist 2>/dev/null)" "0alink:$DD" "  a new --at here cancels the one of the name typed"
check "$(tjobs)$(grep -c "thirdhost's schedule of the doc may stand beside this one" "$T/sa.out")" "11" "  and says the other stands, which that name does not reach"
two --cancel > /dev/null 2>&1; there third zlink --cancel > /dev/null 2>&1; check "$(tjobs)$(rows)" "0" "  each cancelled where it stands"
there far alink "--on here --at '$AT3C'" > /dev/null 2>&1; there third zlink "--on here --at '$AT3C'" > /dev/null 2>&1; two --cancel > "$T/sa.out" 2>&1
check "$?$(rows)$(tjobs)" "1zlink:${DD}1" "  a --cancel here takes the one off and exits 1 for the other, its row kept"; there third zlink --cancel > /dev/null 2>&1
there third zlink "--on here --at '$AT3C'" > /dev/null 2>&1; DISPATCH_DEFAULT_ON=auto two --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(rows)$(tjobs)" "0alink:$DD zlink:${DD}1" "one sent to the dispatch host, which knows no other name"
has "$T/sa.out" "thirdhost's schedule of the doc may stand beside this one" "  says a third host's stands"; DISPATCH_DEFAULT_ON=auto two --cancel > /dev/null 2>&1; there third zlink --cancel > /dev/null 2>&1
there third zlink "--on here --at '$AT3C'" > /dev/null 2>&1; rm -f "$TH/.local/state/wharf-runs/jobs"/*.plist; DISPATCH_DEFAULT_ON=auto two --at "$AT2C" > /dev/null 2>&1; check "$?$(rows)" "0alink:$DD" "  a third host's row with no job left there goes"
for h in laptop buildbox thirdhost; do   # a failed one has no job on any host, so nothing else would find it
  python3 "$B/dispatch-queue" ship-schedule put --host "$h" --repo "${R%/*}/zlink" --doc "$DD" --label org.t.dispatch-ship.x.y.h0.1 --when "$(( AT1 - 4 * 86400 ))" --state failed --tries 3 > /dev/null
  x=$(rows); DISPATCH_DEFAULT_ON=auto two --at "$AT2C" > "$T/sa.out" 2>&1; check "$x|$?$(rows)" "zlink:$DD|0alink:$DD" "  a failed row of $h under the other name goes too"
done
there far zlink "--on here --at '$AT3C'" > /dev/null 2>&1; DISPATCH_DEFAULT_ON=auto two --at "$AT2C" > "$T/sa.out" 2>&1; has "$T/sa.out" "holds several schedules of the doc on buildbox" "  a second one on the dispatch host itself, under its other name, is said"
has "$T/sa.out" "--repo ${R%/*}/NAME --cancel takes off the one listed under NAME" "  naming a --cancel for each"
DISPATCH_DEFAULT_ON=auto two --cancel > /dev/null 2>&1; check "$?$(rows)" "1zlink:$DD" "  a --cancel by the one name leaves the other's, exit 1"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/two-ssh" "$B/dispatch" --ship "$DD" --repo "${R%/*}/zlink" --cancel > /dev/null 2>&1; check "$?$(rows)" "0" "  by the other name takes the last one off"
# this host's first read of the record fails: said, and the third host's schedule is found by the read after the ssh
"$B/dispatch-queue" ship-schedule get > /dev/null; there third zlink "--on here --at '$AT3C'" > /dev/null 2>&1; mv "$T/queue.git" "$T/queue.away"
printf '#!/bin/sh\n[ ! -d "%s/queue.away" ] || mv "%s/queue.away" "%s/queue.git"\nexec "%s/two-ssh" "$@"\n' "$T" "$T" "$T" "$T" > "$T/back-ssh"; chmod +x "$T/back-ssh"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/back-ssh" "$B/dispatch" --ship "$DD" --repo "${R%/*}/alink" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(rows)" "0alink:$DD zlink:$DD" "the home away as a schedule is sent, back for the dispatch host"
has "$T/sa.out" "may be missed, and fires too" "  what could not be looked for is said"; has "$T/sa.out" "thirdhost's schedule of the doc may stand beside this one" "  and a third host's still found"
hasnt "$T/sa.out" "on thirdhost:" "  with no cancel sent, as it may be the newer one"; there third zlink --cancel > /dev/null 2>&1
# the same where the last copy here holds the doc's own earlier row
"$B/dispatch-queue" ship-schedule get > /dev/null; there third zlink "--on here --at '$AT3C'" > /dev/null 2>&1; mv "$T/queue.git" "$T/queue.away"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/back-ssh" "$B/dispatch" --ship "$DD" --repo "${R%/*}/alink" --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(rows)$(tjobs)" "0alink:$DD zlink:${DD}1" "  the last copy here with a row of the doc"
has "$T/sa.out" "names thirdhost" "  the third host's named too"
DISPATCH_DEFAULT_ON=auto two --cancel > /dev/null 2>&1; there third zlink --cancel > /dev/null 2>&1; check "$(rows)$(tjobs)" "0" "  each cancelled there"
# a third host with two rows, one of this very minute: the other counts until its schedule is off there
ln -s "$T/outclone" "${R%/*}/mlink"; git clone -q "$T/origin.git" "$TH/projects/alink"; git clone -q "$T/origin.git" "$TH/projects/mlink"
there third mlink "--on here --at '$AT3C'" > /dev/null 2>&1; there third zlink "--on here --at '$AT2C'" > /dev/null 2>&1; check "$(rows)$(tjobs)" "mlink:$DD zlink:${DD}2" "a third host with a schedule under each of two names"
DISPATCH_DEFAULT_ON=auto two --at "$AT2C" > "$T/sa.out" 2>&1; has "$T/sa.out" "holds several schedules of the doc on thirdhost" "  one whose cancel there failed is counted"
rm -f "$TH/.local/state/wharf-runs/jobs"/*.dispatch-ship.mlink.*.plist
DISPATCH_DEFAULT_ON=auto two --at "$AT2C" > "$T/sa.out" 2>&1; check "$(rows)$(tjobs)" "alink:$DD zlink:${DD}1" "  one with no job left there: its row goes"; hasnt "$T/sa.out" "holds several schedules" "  and is not counted"
DISPATCH_DEFAULT_ON=auto two --cancel > /dev/null 2>&1; there third zlink --cancel > /dev/null 2>&1; check "$(rows)$(tjobs)" "0" "  each cancelled there"
rm -rf "${R%/*}/mlink" "$TH/projects/alink" "$TH/projects/mlink"
sed 's/DISPATCH_HOST=buildbox /DISPATCH_HOST=buildbox-new /' "$T/far-ssh" > "$T/named-ssh"; chmod +x "$T/named-ssh"
there named zlink "--on here --at '$AT3C'" > /dev/null 2>&1; DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/named-ssh" "$B/dispatch" --ship "$DD" --repo "${R%/*}/alink" --at "$AT2C" > "$T/sa.out" 2>&1; has "$T/sa.out" "holds several schedules of the doc on buildbox-new" "  also where that host writes its rows under another name"
there named zlink --cancel > /dev/null 2>&1; there named alink --cancel > /dev/null 2>&1; check "$(rows)" "" "  each cancelled there"
rawrows() { "${QGIT[@]}" update-ref refs/regatta/hosts "$("${QGIT[@]}" commit-tree -m raw "$({ "${QGIT[@]}" ls-tree refs/regatta/hosts | grep -v scheduled-ships.json; printf '100644 blob %s\tscheduled-ships.json\n' "$(printf '%s' "$1" | "${QGIT[@]}" hash-object -w --stdin)"; } | "${QGIT[@]}" mktree)")"; }
there far zlink "--on here --at '$AT3C'" > /dev/null 2>&1
rawrows "$("${QGIT[@]}" show refs/regatta/hosts:scheduled-ships.json | sed 's/"when": *[0-9]*/"when": 1700000000/')"; DISPATCH_DEFAULT_ON=auto two --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(rows)" "0alink:$DD zlink:$DD" "a second row there whose time is long past"
hasnt "$T/sa.out" "holds several schedules" "  is no schedule that may fire"; there far zlink --cancel > /dev/null 2>&1; DISPATCH_DEFAULT_ON=auto two --cancel > /dev/null 2>&1; check "$(rows)" "" "  each cancelled again"
there far alink "--on here --at '$AT3C'" > /dev/null 2>&1; L=$(basename "$(ls "$FJ"/*dispatch-ship.alink.*.plist)" .plist)
rawrows "{\"alink:$DD\": {\"host\": \"buildbox\", \"label\": \"$L\", \"when\": $AT3, \"picks\": []}, \"zlink:$DD\": {\"host\": \"thirdhost\", \"when\": \"soon\"}}"
two --cancel > "$T/sa.out" 2>&1; check "$?$(ls "$FJ"/*dispatch-ship.alink.*.plist 2>/dev/null)" "1" "a row that does not read beside a good one: --cancel takes the good one's job off and exits 1"; has "$T/sa.out" "another row of the doc does not read" "  saying why"
two --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(rows)" "0alink:$DD" "  a new --at takes its place"; has "$T/sa.out" "an earlier row of the doc did not read" "  and says a schedule may stand elsewhere"; two --cancel > /dev/null 2>&1
rm -f "${R%/*}/alink" "${R%/*}/zlink"
# a third host whose job has the dispatch host's label (homes spelled alike): a dry run asks it too, as the cancel would
far --at "$AT3C" > /dev/null 2>&1; L=$(fplist); setrow thirdhost "$L"; : > "$T/far.calls"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/far-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --cancel --dry-run > "$T/sa.out" 2>&1; check "$?$(grep -c ' third-alias ' "$T/far.calls")" "01" "a row of another host under the dispatch host's label: --cancel --dry-run asks that host too"
far --cancel > /dev/null 2>&1; "$B/dispatch-queue" ship-schedule drop --of thirdhost --label "$L" > /dev/null; cp "$T/ssh.keep" "$(cfg_own wharf-runs/ssh)"; rm -rf "$TH" "$FH/projects/alink" "$FH/projects/zlink"
# a host renamed since with a row under each name, the second's link led to the first's checkout since: that job is said
git clone -q "$T/origin.git" "$T/outclone2"; ln -s "$T/outclone" "${R%/*}/la"; ln -s "$T/outclone2" "${R%/*}/lb"; git clone -q "$T/origin.git" "$FH/projects/la"
DISPATCH_HOST=laptop-old "$B/dispatch" --ship "$DD" --repo "${R%/*}/la" --at "$AT3C" > /dev/null 2>&1; "$B/dispatch" --ship "$DD" --repo "${R%/*}/lb" --at "$AT3C" > /dev/null 2>&1; P=$(basename "$(ls "$SJ"/*dispatch-ship.outclone2.*.plist)" .plist)
"$B/dispatch" --queue --all > "$T/sa.out" 2>&1; has "$T/sa.out" "(dispatch --ship $DD --cancel --repo ${R%/*}/lb)" "a repo known by its link: the list's cancel names it by that link"
rm "${R%/*}/lb"; ln -s "$T/outclone" "${R%/*}/lb"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/far-ssh" "$B/dispatch" --ship "$DD" --repo "${R%/*}/la" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(ls "$SJ/$P.plist")" "1$SJ/$P.plist" "rows under both names of a renamed host, one's job for another checkout: exit 1, that job left"
has "$T/sa.out" "for another checkout of its repo: $P" "  named"; has "$T/sa.out" "both would fire" "  and said to fire too"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/far-ssh" "$B/dispatch" --ship "$DD" --repo "${R%/*}/la" --cancel > /dev/null 2>&1
rm "${R%/*}/lb"; ln -s "$T/outclone2" "${R%/*}/lb"; "$B/dispatch" --ship "$DD" --repo "${R%/*}/lb" --cancel > /dev/null 2>&1; check "$(rows)$(ls "$SJ" | grep -c 'dispatch-ship.outclone')" "0" "  each cancelled again"
# that link led elsewhere again, its first checkout's job firing: said, its row kept
"$B/dispatch" --ship "$DD" --repo "${R%/*}/lb" --at "$AT3C" > /dev/null 2>&1; P=$(basename "$(ls "$SJ"/*dispatch-ship.outclone2.*.plist)" .plist); mv "$SJ/$P.plist" "$T/plist.away"
rm "${R%/*}/lb"; ln -s "$T/outclone" "${R%/*}/lb"
locked() { python3 -c 'import fcntl, subprocess, sys
f = open(sys.argv[1], "w"); fcntl.flock(f, fcntl.LOCK_EX); sys.exit(subprocess.call(sys.argv[2:]))' "$SJ/.$P.firing" "$B/dispatch" --ship "$DD" --repo "${R%/*}/lb" "$@"; }
locked --cancel --dry-run > "$T/sa.out" 2>&1; check "$?" "0" "a row's job firing for another checkout: --cancel --dry-run"; has "$T/sa.out" "$P, made for another checkout of the repo, is firing now" "  names it"
locked --cancel > "$T/sa.out" 2>&1; check "$?$(rows)" "1lb:$DD" "  --cancel exits 1, its row kept"; has "$T/sa.out" "$P, made for another checkout of the repo, is firing now: NOT taken off" "  saying so"
hasnt "$T/sa.out" "nothing scheduled for" "  and never that nothing is"
locked --at "$AT2C" > "$T/sa.out" 2>&1; has "$T/sa.out" "$P, made for another checkout of the repo, is firing now" "  a new --at says so too"
rm -f "$SJ/.$P.firing"; "$B/dispatch" --ship "$DD" --repo "${R%/*}/lb" --cancel > /dev/null 2>&1; check "$(rows)$(ls "$SJ" | grep -c 'dispatch-ship.outclone')" "0" "  each cancelled again"
# the projects folder's links not read: a row under the repo's other name is not known, and a --cancel says so
if [ "$(id -u)" != 0 ]; then
  "$B/dispatch" --ship "$DD" --repo "${R%/*}/la" --at "$AT3C" > /dev/null 2>&1; chmod 300 "${R%/*}"
  "$B/dispatch" --ship "$DD" --repo "${R%/*}/la" --cancel > "$T/sa.out" 2>&1; x=$?; chmod 755 "${R%/*}"; check "$x$(rows)" "1" "links that do not read beside a row that does: --cancel takes its job off and exits 1"; has "$T/sa.out" "under another name of the repo" "  saying what is not known"
fi
# a dispatch host renamed since, whose link the row was written under is gone: its row goes by the name its plist holds
rm -rf "$FH/projects/la"; git clone -q "$T/origin.git" "$FH/outc"; ln -s "$FH/outc" "$FH/projects/la"; ln -s "$FH/outc" "$FH/projects/lb"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/far-ssh" "$B/dispatch" --ship "$DD" --repo "${R%/*}/lb" --at "$AT3C" > /dev/null 2>&1; check "$(rows)" "lb:$DD" "a schedule on the dispatch host under one link of two"
rm "$FH/projects/lb"; sed 's/DISPATCH_HOST=buildbox /DISPATCH_HOST=buildbox-2 /' "$T/far-ssh" > "$T/ren-ssh"; chmod +x "$T/ren-ssh"
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/ren-ssh" "$B/dispatch" --ship "$DD" --repo "${R%/*}/la" --cancel > "$T/sa.out" 2>&1; check "$?$(rows)$(ls "$FJ" | grep -c 'dispatch-ship.outc\.')" "00" "  that host renamed, that link gone there: a --cancel by the other takes job and row off"
rm -rf "${R%/*}/la" "${R%/*}/lb" "$T/outclone2" "$FH/projects/la" "$FH/outc"
# this machine under its earlier name: the row's alias reaches this same home
setrow buildbox org.t.dispatch-ship.x.y.h0.1
DISPATCH_DEFAULT_ON= DISPATCH_HOST=buildbox-2 DISPATCH_SSH="$T/self-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)" "01" "a row under this machine's earlier name: the new job is never cancelled by its own call"
hasnt "$T/sa.out" "both would fire" "  nor said to have a twin"; check "$(ls -A "$SJ" | grep -c 'dispatch-ship.mark')" "0" "  no mark file left behind"
DISPATCH_HOST=buildbox-2 "$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1; check "$(row)" "none" "  and its --cancel clears the row"
# the row's job is here still, for another checkout of the repo: named, as under this host's present name
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > /dev/null 2>&1; P=$(apart "$(row | cut -d' ' -f2)" "$SJ"); "$B/dispatch-queue" ship-schedule drop --label "$(row | cut -d' ' -f2)" > /dev/null; setrow buildbox "$P"
DISPATCH_DEFAULT_ON= DISPATCH_HOST=buildbox-2 DISPATCH_SSH="$T/self-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; check "$?$(row | cut -d' ' -f1)" "0buildbox-2" "a row under the earlier name whose job stands here for another checkout: the new one is made"
has "$T/sa.out" "for another checkout of its repo: $P" "  the old one named"; has "$T/sa.out" "both would fire" "  and said to fire too"
rm -f "$SJ/$P.plist"; DISPATCH_HOST=buildbox-2 "$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1; check "$(row)" "none" "  its --cancel clears the row"
# a schedule made again on the dispatch host, for the same minute, right after its own cancel answered: its row stays
printf '#!/bin/sh\n"%s" "$@"; rc=$?\ncase "$*" in *--cancel*) DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="%s" "%s/dispatch" --ship "%s" --repo "%s" --at "%s" > /dev/null 2>&1;; esac\nexit "$rc"\n' "$T/far-ssh" "$T/far-ssh" "$B" "$DD" "$R" "$AT3C" > "$T/again-ssh"; chmod +x "$T/again-ssh"
far --at "$AT3C" > /dev/null 2>&1; L=$(fplist)
DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/again-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "0buildbox $L 1" "a schedule made again there before the caller is done: its row stays"
has "$T/sa.out" "cancelled the scheduled ship $L" "  the far host's words shown"; far --cancel > /dev/null 2>&1; check "$(row)$(fjobs)" "none0" "  cancelled for good"
far --at "$AT3C" > /dev/null 2>&1; L=$(fplist); DISPATCH_DEFAULT_ON=laptop DISPATCH_SSH="$T/again-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1; check "$?$(row)$(fjobs)" "0buildbox $L 1" "  the same on a host that was the dispatch host before"; far --cancel > /dev/null 2>&1; check "$(row)$(fjobs)" "none0" "  cancelled for good too"
# a dispatch host that takes its job off and cannot take off the row: the caller does
far --at "$AT3C" > /dev/null 2>&1; DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/lost-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "0none0" "its queue home does not answer: the job goes there, the row from here"
has "$T/sa.out" "the fleet's record may still hold" "  as that host's words ask"
far --at "$AT3C" > /dev/null 2>&1; DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/noone-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1; check "$?$(row)$(fjobs)" "0none0" "  the same with no queue home there"
# the same where that host was renamed since it scheduled, its ssh line still the old name, and the home refuses its write
printf '#!/bin/sh\nmkdir -p "%s/queue.git/hooks"; printf "#!/bin/sh\\nexit 1\\n" > "%s/queue.git/hooks/pre-receive"; chmod +x "%s/queue.git/hooks/pre-receive"\n"%s/named-ssh" "$@"; rc=$?\nrm -f "%s/queue.git/hooks/pre-receive"\nexit $rc\n' "$T" "$T" "$T" "$T" "$T" > "$T/refuse-ssh"; chmod +x "$T/refuse-ssh"
far --at "$AT3C" > /dev/null 2>&1; L=$(fplist); DISPATCH_DEFAULT_ON=auto DISPATCH_SSH="$T/refuse-ssh" "$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?$(row)$(fjobs)" "0none0" "  the same for a host renamed since, whose row has its earlier name"
has "$T/sa.out" "the fleet's record may still hold $L" "  its words name the job"
far --at "$AT3C" > /dev/null 2>&1; far --cancel >&- 2> /dev/null; check "$(row)$(fjobs)" "none0" "a --cancel with its output closed still reaches that host"
# the fire
AH=docs/allheld-2026-11-23.md
"$B/dispatch" --ship "$AH" --repo "$R" --at "$AT2C" > /dev/null 2>&1; L=$(basename "$(ls "$SJ"/*dispatch-ship.shiprepo.allheld-2026-11-23.*.plist)" .plist)
check "$(row "$AH")" "laptop $L " "a ship scheduled"; "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT2C" > /dev/null 2>&1; : > "$T/calls"
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 "$B/dispatch" --ship "$AH" --repo "$R" > "$T/sa.out" 2>&1; check "$?$(row "$AH")" "0none" "  its fire takes its row off"
check "$(row)" "laptop $(hplist) " "  and no other doc's"; check "$(tail -n 1 "$T/calls")" "bootout gui/$(id -u)/$L" "  its bootout still the last launchctl call"
"$B/dispatch" --ship "$AH" --repo "$R" --at "$AT2C" > /dev/null 2>&1; has "$SJ/$L.plist" "<key>DISPATCH_SHIP_HOST</key><string>laptop</string>" "  its plist names the host as it scheduled"
DISPATCH_HOST=laptop-2 DISPATCH_SHIP_HOST=laptop DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 "$B/dispatch" --ship "$AH" --repo "$R" > /dev/null 2>&1; check "$?$(row "$AH")" "0none" "  so a fire under a name changed since takes the row off"
"$B/dispatch" --ship "$AH" --repo "$R" --at "$AT2C" > /dev/null 2>&1
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 "$B/dispatch" --ship "$AH" --repo "$T/moved-away" > /dev/null 2>&1; check "$?$(row "$AH")" "2none" "  a fire whose repo is gone does too"
"$B/dispatch" --ship "$AH" --repo "$R" --at "$AT2C" > /dev/null 2>&1; "$B/dispatch-queue" ship-schedule drop --host laptop --label "$L" > /dev/null
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 "$B/dispatch" --ship "$AH" --repo "$R" > "$T/sa.out" 2>&1; check "$?" "0" "a job from before the record (no row) fires as ever"
has "$T/sa.out" "the scheduled ship's fire ended, exit 0" "  to its end"; hasnt "$T/sa.out" "the fleet's record" "  with no word of a row"
# a put that lands after the job's minute: its fire has been, and found no row
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1
printf '#!/bin/sh\ncat > /dev/null\nrm -f "%s"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist\n' "$SJ" > "$T/queue.git/hooks/post-receive"; chmod +x "$T/queue.git/hooks/post-receive"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(row)" "00none" "a job that fired while its row was written leaves none"
has "$T/sa.out" "fired meanwhile" "  and is said to have fired"; hasnt "$T/sa.out" "(host-local): it runs" "  not to be scheduled"
rm -f "$T/queue.git/hooks/post-receive"
# a confidential repo, and a home that takes no write
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1
echo '{"repos": {"shiprepo": {}}, "scopes": {"qzone": {"repos": ["shiprepo"], "confidential": true}}}' > "$T/qz-row.json"
(cd "$R" && CLAUDE_REPOS_JSON="$T/qz-row.json" "$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C") > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(row)" "01none" "a confidential repo's schedule has no row"
hasnt "$T/sa.out" "was not written" "  and no warning of it"; mv "$T/queue.git" "$T/queue.away"
CLAUDE_REPOS_JSON="$T/qz-row.json" "$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)" "00" "  its --cancel needs no home, as it can have no row"; has "$T/sa.out" "may list it still" "  and says no more than that a row may stand"; mv "$T/queue.away" "$T/queue.git"
# a record that does not parse: what may stand elsewhere is not known, and no retry mends it
H=$("${QGIT[@]}" rev-parse refs/regatta/hosts); rawrows '{torn'
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sa.out" 2>&1; check "$?" "1" "a torn record: --cancel exits 1"
has "$T/sa.out" "no retry mends the record" "  saying a person mends it"; hasnt "$T/sa.out" "run --cancel again" "  and never to run it again"
"${QGIT[@]}" update-ref refs/regatta/hosts "$H"
printf '#!/bin/sh\ncat > /dev/null\nexit 1\n' > "$T/queue.git/hooks/pre-receive"; chmod +x "$T/queue.git/hooks/pre-receive"
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > "$T/sa.out" 2>&1; check "$?$(sjobs deep-2026-12-22)$(row)" "01none" "a home that refuses the row: the schedule stands, exit 0"
check "$(grep -c "the fleet's record of it was not written" "$T/sa.out")" "1" "  warned of once"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1; check "$?$(sjobs deep-2026-12-22)" "00" "  and cancelled as ever"
mv "$T/queue.git/hooks/pre-receive" "$T/pre-receive"
"$B/dispatch" --ship "$AH" --repo "$R" --at "$AT3C" > /dev/null 2>&1; mv "$T/pre-receive" "$T/queue.git/hooks/pre-receive"
"$B/dispatch" --ship "$AH" --repo "$R" --at "$AT2C" > "$T/sa.out" 2>&1; has "$T/sa.out" "or lists an earlier one still" "one refused over an earlier row: said"
rm -f "$T/queue.git/hooks/pre-receive"; L=$(basename "$(ls "$SJ"/*dispatch-ship.shiprepo.allheld-2026-11-23.*.plist)" .plist)
check "$([ "$(row "$AH")" = "laptop $L " ] && echo same || echo other)" "other" "  the row names the job that went"
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 "$B/dispatch" --ship "$AH" --repo "$R" > /dev/null 2>&1; check "$?$(row "$AH")" "0none" "  and the new job's fire takes it off"

echo "ship-at S5: a failed fire tries again some 5 minutes on, 3 times in all, and never after a refusal no wait mends"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1; "$B/dispatch" --ship "$AH" --repo "$R" --cancel > /dev/null 2>&1
FPY="$HOME"/.local/bin/python3   # a fire looks there first, whatever PATH it was given
failing() {   # EXIT LINE [COMMAND]: the ship ends so, its LINE on stderr, once COMMAND has run; $T/now.json, where it is, the plan of now
  printf '#!/bin/sh\ncase "$*" in *shipqueue.py*--no-fetch*) [ ! -f "%s/now.json" ] || { cat "%s/now.json"; exit 0; };; esac\ncase "$*" in *shipqueue.py*) env | grep "^DISPATCH_SHIP_" > "%s/ship.env"; %s\nprintf "%%s\\n" "%s" >&2; exit %s;; esac\nexec "%s" "$@"\n' \
    "$T" "$T" "$T" "${3:-:}" "$2" "$1" "$(command -v python3)" > "$T/failing"; mkdir -p "$(dirname "$FPY")"; chmod +x "$T/failing"; mv "$T/failing" "$FPY"; }
printf '#!/bin/sh\ncat > /dev/null\nexit 1\n' > "$T/refuse-writes"; chmod +x "$T/refuse-writes"
OUTAGE="⚠ S1: claude/x/2026-12-22-deep-s1 is not on origin and could not be pushed — timed out"
unplan() { rm_own "$SJ"/*dispatch-ship.shiprepo.deep-2026-12-22.*.plist; "$B/dispatch-queue" ship-schedule drop --label "$L0" > /dev/null; }
planned() { unplan; L="$L0"; cp "$T/person.plist" "$SJ/$L.plist"; setrow laptop "$L"; }   # L: the label of a schedule planted with its row
fire() { DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 "$B/dispatch" --ship "$DD" --repo "$R" "$@" > "$T/sa.out" 2>&1; }
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" --only S1 > /dev/null 2>&1; L=$(hplist); L0="$L"
failing 1 "$OUTAGE"; : > "$T/calls"; now=$(date +%s)
CLAUDE_UNATTENDED=1 DISPATCH_DEPTH=2 fire --only S1; check "$?" "1" "a fire whose ship fails, its plist from before the retries, exits as the ship did"
has "$T/sa.out" "$OUTAGE" "  what the ship said in its log"
L=$(hplist); P="$SJ/$L.plist"; check "$(sjobs deep-2026-12-22)$([ "$L" = "$L0" ] && echo same || echo other)" "1other" "  one job stands, the retry's own"
has "$P" "<key>DISPATCH_SHIP_TRY</key><string>2</string>" "  numbered 2"
has "$P" "<string>--only</string><string>S1</string>" "  with the picks"
has "$P" "<key>DISPATCH_DEPTH</key><string>2</string><key>REGATTA_UNATTENDED</key>" "  the depth and the unattended mark"
w=$(python3 -c 'import sys, time; print(int(time.mktime(time.strptime(sys.argv[1], "%Y%m%d%H%M"))) - int(sys.argv[2]))' "${L##*.}" "$now")
check "$([ "$w" -ge 230 ] && [ "$w" -le 420 ] && echo yes || echo "$w")" "yes" "  and due some 5 minutes on"
check "$(row)" "laptop $L --only S1" "  the doc's row is the retry's"
check "$(how)" "retrying 1/3 the ship failed, exit 1" "  and says which try failed, in fixed words and the exit alone"
check "$(tail -n 1 "$T/calls") $(ls -A "$SJ" | grep -c 'firing$')" "bootout gui/$(id -u)/$L0 0" "  try 1 booted out last, its mark gone"
DISPATCH_HOST=buildbox "$B/dispatch" --queue --all > "$T/sb.out" 2>&1; has "$T/sb.out" "shiprepo $DD · retrying after try 1 of 3: the ship failed, exit 1 · fires " "  as another host's list says"
"$B/dispatch" --ship "$DD" --repo "$R" --dry-run > "$T/sb.out" 2>&1; has "$T/sb.out" "(this host's time), retrying after try 1 of 3: the ship failed, exit 1 — " "  and the doc's --dry-run"
rm -f "$FPY"; mv "$T/origin.git" "$T/origin.away"
DISPATCH_SHIP_TRY=2 fire --only S1; check "$?$(sjobs deep-2026-12-22)" "21" "try 2, origin not answering, leaves one job"; mv "$T/origin.away" "$T/origin.git"
L=$(hplist); has "$SJ/$L.plist" "<key>DISPATCH_SHIP_TRY</key><string>3</string>" "  numbered 3"
failing 1 "Traceback (most recent call last):"
DISPATCH_SHIP_TRY=3 fire; check "$?$(sjobs deep-2026-12-22)$(row)" "10laptop $L " "try 3 failing leaves no job, its row kept"
check "$(how)" "failed 3/3 the ship failed, exit 1" "  as failed"
has "$T/sa.out" "try 3 of 3: no further one follows" "  saying so"
check "$(cat "$T/ship.env")" "" "  the ship itself reads no word of the fire's"
DISPATCH_HOST=buildbox "$B/dispatch" --queue --all > "$T/sb.out" 2>&1; has "$T/sb.out" "shiprepo $DD · failed at try 3 of 3: the ship failed, exit 1 · was due " "  another host's list says so"
"$B/dispatch" --ship "$DD" --repo "$R" --dry-run > "$T/sb.out" 2>&1; has "$T/sb.out" "failed at try 3 of 3: the ship failed, exit 1; no job stands for it — " "  and the doc's --dry-run"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sb.out" 2>&1; check "$?$(row)" "0none" "  and a --cancel clears it"; has "$T/sb.out" "cleared the failed scheduled ship $L of laptop" "  saying so"
badrow() { python3 "$B/dispatch-queue" ship-schedule put --host "$1" --repo "$R" --doc "$DD" --label "$L" --when "$AT3" --state failed --tries 3 > /dev/null; }   # HOST
badrow buildbox; "$B/dispatch" --ship "$DD" --repo "$R" --cancel --dry-run > "$T/sb.out" 2>&1; check "$?$(row)" "0buildbox $L " "a host's failed row, --cancel --dry-run: kept"; has "$T/sb.out" "would clear the failed scheduled ship $L of buildbox" "  and said to go"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel --on here > /dev/null 2>&1; check "$?$(row)" "0buildbox $L " "  --cancel --on here leaves another host's"
printf '#!/bin/sh\nexit 1\n' > "$T/queue.git/hooks/pre-receive"; chmod +x "$T/queue.git/hooks/pre-receive"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sb.out" 2>&1; rm -f "$T/queue.git/hooks/pre-receive"; check "$(row)" "buildbox $L " "  a home that refuses the write keeps it"; has "$T/sb.out" "may list it still" "  which is said"; hasnt "$T/sb.out" "overdue" "  never as overdue"
DISPATCH_SSH=/usr/bin/false "$B/dispatch" --ship "$DD" --repo "$R" --cancel > "$T/sb.out" 2>&1; check "$?$(row)" "0none" "  a --cancel clears it, that host not answering"; hasnt "$T/sb.out" "may stand" "  as no job stands there"
badrow buildbox
"$B/dispatch" --ship "$DD" --repo "$R" --at "$AT3C" > "$T/sb.out" 2>&1; check "$?$(row)$(how)" "0laptop $(hplist) scheduled" "  a new --at takes the place of another host's failed row"; hasnt "$T/sb.out" "buildbox" "  asking that host for no job"
planned; DISPATCH_SHIP_TRY=9x fire; has "$SJ/$(hplist).plist" "<key>DISPATCH_SHIP_TRY</key><string>2</string>" "a try that does not read is the first"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1; check "$?$(sjobs deep-2026-12-22)$(row)" "00none" "  and --cancel takes a retry off, its row too"
# a newer schedule made while the ship ran: its plist says so, whatever the record holds
planned; NEW="${L%.*}.209901010900"; failing 1 "$OUTAGE" "cp '$T/person.plist' '$SJ/$NEW.plist'"
fire; check "$?$(sjobs deep-2026-12-22)$(hplist)$(row)" "11${NEW}none" "a fire that fails beside a newer schedule writes no retry, and its row goes"
has "$T/sa.out" "no retry is written beside it" "  saying so"
planned; failing 1 "$OUTAGE" "cp '$T/person.plist' '$SJ/$NEW.plist'; DISPATCH_HOST=laptop '$B/dispatch-queue' ship-schedule put --repo '$R' --doc '$DD' --label '$NEW' --when $AT3 > /dev/null"
DISPATCH_SHIP_TRY=3 fire; check "$?$(row)$(how)" "1laptop $NEW scheduled" "  and on try 3 the newer one's row stays, none says failed"; has "$T/sa.out" "keeps no word of this failure" "  which is said"
planned; failing 0 ok "DISPATCH_HOST=laptop '$B/dispatch-queue' ship-schedule put --repo '$R' --doc '$DD' --label '$NEW' --when $AT3 --state failed --tries 1 > /dev/null"
fire; check "$?$(row)$(how | cut -d' ' -f1)" "0laptop $NEW failed" "  a newer one that fired and failed while an older ship ran: its row outlives that one's end"
"$B/dispatch" --ship "$DD" --repo "$R" --cancel > /dev/null 2>&1; planned; L="${L%.*}.209912310900"; cp "$T/person.plist" "$SJ/$L.plist"; setrow laptop "$L"
failing 0 ok "DISPATCH_HOST=laptop '$B/dispatch-queue' ship-schedule put --repo '$R' --doc '$DD' --label '$L0' --when $AT3 --state failed --tries 1 > /dev/null; rm -f '$SJ/$L0.plist'"
fire; check "$?$(row)" "0none" "  while an older one's goes with the newer ship that ends well"
failing 1 "$OUTAGE"; planned
held() { python3 -c 'import fcntl, subprocess, sys
f = open(sys.argv[1], "w"); fcntl.flock(f, fcntl.LOCK_EX); sys.exit(subprocess.call(sys.argv[2:]))' "$SJ/.$1.firing" env DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 "$B/dispatch" --ship "$DD" --repo "$R" > "$T/sa.out" 2>&1; }   # LABEL: a fire beside that one
held "$NEW"; check "$?$(sjobs deep-2026-12-22)" "10" "  nor beside a newer one that fires already"; has "$T/sa.out" "no retry is written beside it" "  saying so"
planned; held "${L%.*}.202001010900"; check "$?$(sjobs deep-2026-12-22)" "11" "  while one of an earlier minute stops none"; rm -f "$SJ/.${L%.*}.202001010900.firing" "$SJ/.$NEW.firing"
# 02:57:30 of the night the clocks go back, some 5 minutes before the second 02:02, which the launcher would hold for past
printf '#!/bin/sh\n[ "$*" = +%%s ] && { echo 1792889850; exit 0; }\nexec "%s" "$@"\n' "$(command -v date)" > "${FPY%/*}/date"; chmod +x "${FPY%/*}/date"
planned; TZ=Europe/Berlin fire; rm -f "${FPY%/*}/date"; L=$(hplist); check "${L##*.}" "202610250302" "a retry due in the hour that repeats fires after it"
planned
LC_FAIL_BOOT=1 fire; check "$?$(sjobs deep-2026-12-22)$(how)" "10failed 1/3 the ship failed, exit 1; no retry could be made" "a retry the launcher does not take: no job, the row failed"; has "$T/sa.out" "no retry of the scheduled ship stands: launchctl bootstrap failed" "  saying so"
planned; mv "$SJ/.dispatch-ship.lock" "$T/lock.aside"; ln -s "$T/no-such-folder/lock" "$SJ/.dispatch-ship.lock"
fire; check "$?$(sjobs deep-2026-12-22)$(row)" "10none" "no lock to be had: no job, no row, and the fire ends as ever"; has "$T/sa.out" "so no retry of the scheduled ship is written" "  saying so"
rm -f "$SJ/.dispatch-ship.lock"; mv "$T/lock.aside" "$SJ/.dispatch-ship.lock"
# rows the retry's takes the place of
planned; cp "$T/refuse-writes" "$T/queue.git/hooks/pre-receive"
fire; rm -f "$T/queue.git/hooks/pre-receive"; check "$(sjobs deep-2026-12-22)$(row)" "1laptop $L0 " "a home that takes no row: the retry stands, the row still names try 1"
has "$T/sa.out" "the retry stands, but the fleet's record of it was not written" "  which is said"
L=$(hplist); DISPATCH_SHIP_TRY=2 fire; check "$(row)$(how | cut -d' ' -f1,2)" "laptop $(hplist) retrying 2/3" "  and the next try's row replaces that dead one"; hasnt "$T/sa.out" "fires too" "  with no word of another schedule"
L=$(hplist); setrow buildbox "$NEW"; fire; check "$(row)" "laptop $(hplist) " "another host's row gives way to the retry's"
has "$T/sa.out" "named buildbox as holding a schedule of the doc, $NEW" "  and its schedule is named"
L=$(hplist); DISPATCH_HOST=laptop-2 DISPATCH_SHIP_HOST=laptop fire; check "$(row)" "laptop-2 $(hplist) " "a host renamed since: the row has today's name"; hasnt "$T/sa.out" "named laptop as holding" "  and the old name's is no other schedule"
planned; DISPATCH_HOST=laptop-2 DISPATCH_SHIP_HOST=laptop DISPATCH_SHIP_TRY=3 fire; check "$(row)$(how | cut -d' ' -f1)" "laptop-2 $L failed" "  nor for one that fails for good"; hasnt "$T/sa.out" "named laptop as holding" "  its own earlier row no other schedule"
DISPATCH_HOST=laptop-2 "$B/dispatch-queue" ship-schedule drop --label "$L" > /dev/null
planned; cp "$T/refuse-writes" "$T/queue.git/hooks/pre-receive"; DISPATCH_SHIP_TRY=3 fire; x=$?; rm -f "$T/queue.git/hooks/pre-receive"; check "$x$(how)" "1scheduled" "a home that takes no failed row: the fire ends as the ship did"
has "$T/sa.out" "the fleet's record does not say this one failed" "  saying so"; has "$T/sa.out" "could not be taken off" "  and that its old row stands"
NOPUT="⚠ S1: dispatch claude/x/a refused (exit 2) — dispatch: claude/x/a is refused, never queued — end with the WAITING line — the next step waits for a run to end and for a host to meet it (above)"
planned; failing 1 "$NOPUT
$OUTAGE"; fire; check "$?$(sjobs deep-2026-12-22)" "11" "a refused step beside an outage: a retry"
# refusals, bar the first each in the real words of the tool that says them; the last ones want the step queued
refused() {   # EXIT WORDS WHAT [ITS EXIT]: how that fire ended
  check "$1$(sjobs deep-2026-12-22)$(how | cut -d' ' -f1)" "${4:-2}0${5:-failed}" "$3: no retry, its row ${5:-failed}"; has "$T/sa.out" "$2" "  in the words known"; has "$T/sa.out" "no retry follows" "  and it says so"; }
planned; failing 1 "$NOPUT
⚠ S2: not queued — waits on S1, held: its put was refused"; fire; refused $? "not queued — waits on S1" "a refused step and one that waits on it" 1
rm -f "$FPY"
planned; DISPATCH_DEPTH=5 fire; refused $? "of a chain of unattended runs" "a fire at the chain's bound"
check "$(how)" "failed 1/3 refused, past the bound of a chain of unattended runs, exit 2" "  the row's words"
planned; mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.aside"; fire; x=$?; mv "$T/queue-repo.aside" "$(cfg_own wharf-runs/queue-repo)"
check "$x$(sjobs deep-2026-12-22)" "20" "no queue home at the fire: no retry"; has "$T/sa.out" "no retry follows" "  and it says so"
planned; cd "$SR"; CLAUDE_REPOS_JSON="$T/seal-repos.json" fire; x=$?; cd "$OLDPWD"; refused $x "this session runs in a confidential scope" "a fire a confidential scope confines" 1
git clone -q -b main "$T/origin.git" "$T/redoc"; cp "$T/redoc/$DD" "$T/deep.md"
redoc() { (cd "$T/redoc" && python3 -c "$1" && git add -A docs && git commit -qm "$2" && git push -q origin main) || echo "  the doc did not change on origin"; }   # changed there under its schedule
planned; redoc "p='$DD'; s=open(p).read(); open(p,'w').write(s.replace('lines: 400', 'lines: 1400'))" big; fire; refused $? "open code steps outside the step rule" "a step past the size rule"
planned; redoc "open('$DD','w').write('# Deep\n')" empty; fire; refused $? "has no step under an Action plan heading" "a doc with no step"
planned; redoc "import os; os.remove('$DD')" gone; fire; refused $? "land the doc first" "a doc origin's main lacks"
cp "$T/deep.md" "$T/redoc/$DD"; redoc "" back
# the same words said of a doc that is there, by a read that failed: an outage
planned; printf '#!/bin/sh\ncase "$*" in *" show refs/remotes/origin/main:%s") exit 124;; esac\nexec "%s" "$@"\n' "$DD" "$(command -v git)" > "${FPY%/*}/git"; chmod +x "${FPY%/*}/git"
fire; check "$?$(sjobs deep-2026-12-22)" "21" "a doc on origin's main whose read failed: a retry"; has "$T/sa.out" "land the doc first" "  in the words of a doc that is not there"; rm -f "${FPY%/*}/git"
# an unattended ship whose put fails: its retry may not put the step that try seeded, and says so
planned; cp "$T/refuse-writes" "$T/queue.git/hooks/pre-receive"; CLAUDE_UNATTENDED=1 fire; x=$?; rm -f "$T/queue.git/hooks/pre-receive"
check "$x$(sjobs deep-2026-12-22)" "11" "an unattended ship whose put fails: a retry"; L=$(hplist)
CLAUDE_UNATTENDED=1 DISPATCH_SHIP_TRY=2 fire; refused $? "a step of it is seeded and in no queue" "  which finds its step seeded and in no queue, and ends as failed" 1
# with that step left out by a stored pick, it did all it was asked to; then the pick goes, the step seeded as before
"$B/dispatch" --ship "$DD" --repo "$R" --skip S1 > "$T/sa.out" 2>&1; planned
CLAUDE_UNATTENDED=1 DISPATCH_SHIP_TRY=2 fire; check "$?$(sjobs deep-2026-12-22)$(row)" "00none" "  and as done where a stored --skip leaves that step out"; has "$T/sa.out" "(no queue entry: run" "  whose row says the same"
cp "$T/refuse-writes" "$T/queue.git/hooks/pre-receive"; "$B/dispatch" --ship "$DD" --repo "$R" --clear-picks > /dev/null 2>&1; rm -f "$T/queue.git/hooks/pre-receive"
# a step whose own project does not read is held, and the ship exits 0: far_side's words of an origin that is away, in the plan's print
git init -q "$T/farlost"; git -C "$T/farlost" remote add origin "$T/nowhere.git"
lost() { python3 -B -c 'import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import shipforeign as f, shipqueue as q
f.clone_of = lambda *a: Path(sys.argv[2])
why = q.far_side(Path("x"), ["farlost"], Path("none"), [], True, {})[2]
row = {"id": "S1", "what": "far", "waits": [], "branch": None, "state": sys.argv[3], "why": sys.argv[4] + why}
print(f.show({"doc": "d", "repo": "r", "main": "main", "base": "x"}, [row] + [dict(row, id="S2", why=w, state="held") for w in sys.argv[5:]], False))' "$B" "$T/farlost" "$@"; }   # STATE WORDS [S2's WHY]
planned; failing 0 "$(lost held "")"; fire; check "$?$(sjobs deep-2026-12-22)" "11" "a step held as its own project's origin is away, the ship exiting 0: a retry"; has "$T/sa.out" "counted as a failure" "  saying so"; has "$T/sa.out" "project farlost: could not fetch" "  in the words known"
planned; failing 0 "$(lost held "" "no queue entry: run --ship attended to put it again")"; CLAUDE_UNATTENDED=1 DISPATCH_SHIP_TRY=2 fire; check "$?" "1" "  beside a step seeded and in no queue"; has "$SJ/$(hplist).plist" "<key>DISPATCH_SHIP_TRY</key><string>3</string>" "  too, for the one a wait may mend"
planned; failing 0 "$(lost queued "" "$(python3 -B -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipforeign; print(shipforeign.paired("seed", "seed", "far:claude/x/a", "", True)[1])' "$B")")"
CLAUDE_UNATTENDED=1 DISPATCH_SHIP_TRY=2 fire; refused $? "a step of it is seeded and in no queue" "a step whose build in another project is seeded and in no queue" 1
planned; failing 1 "$NOPUT
$(lost held "")"; fire; check "$?$(sjobs deep-2026-12-22)" "11" "a refused step beside one held as its own project did not read: a retry"
now() { printf '{"head": {"picks": %s}, "steps": [{"id": "S1", "state": "%s", "why": "%s"}]}\n' "$1" "$2" "${3:-}" > "$T/now.json"; }   # PICKS STATE [WHY] of S1, as the plan reads them now
planned; failing 0 "$(lost held "")"; now '{"skip": [], "only": ["S2"]}' held "--only excludes S1"; fire; check "$?$(sjobs deep-2026-12-22)$(row)" "00none" "no failure, where the picks leave that step out"
planned; now '{"skip": [], "only": null}' held "waits on D1, not answered"; fire; check "$?$(sjobs deep-2026-12-22)$(row)" "00none" "  nor where it waits on an open question whatever that project says"
planned; now '{"skip": [], "only": null}' seed; fire; check "$?$(sjobs deep-2026-12-22)" "11" "  while one free to go is a failure still"; rm -f "$T/now.json"
planned; failing 0 "$(lost queued "its build was not looked at: ")"; fire; check "$?$(sjobs deep-2026-12-22)" "00" "  and none where that step is queued already"
planned; failing 0 "  S1   held       far
         (project farlost has no clone in the projects folder)"; fire; check "$?$(sjobs deep-2026-12-22)" "00" "  nor where a wait mends nothing"; rm -f "$FPY"
check "$(ls -A "$SJ" | grep -c 'said$')" "0" "  and no fire leaves the copy of what its ship said"
echo '{"repos": {"shiprepo": {"hosts": ["buildbox"]}}, "scopes": {"open": {"repos": ["shiprepo"], "berths": ["laptop"]}}}' > "$T/nohost-repos.json"
planned; CLAUDE_REPOS_JSON="$T/nohost-repos.json" fire; refused $? "is refused, never queued" "a repo no host may take" 1
planned; q0=$(nq)
DISPATCH_SHIP_TRY=2 fire; check "$?$(sjobs deep-2026-12-22)$(row)$(($(nq) - q0))" "00none1" "a retry whose ship goes through queues the step and leaves no job and no row"
QB=$("${QGIT[@]}" ls-tree --name-only refs/regatta/queue queue/ | grep deep-s1 | head -1)
QB=$("${QGIT[@]}" show "refs/regatta/queue:$QB" | python3 -c 'import json, sys; print(json.load(sys.stdin)["branch"])')
git -C "$R" branch claude/laptop/2026-12-22-pinned "$QB"
planned; fire --step S1=claude/laptop/2026-12-22-pinned; refused $? "conflicts with the queue entry of $QB" "a pick a queue entry conflicts with"
planned; CLAUDE_UNATTENDED=1 fire --only S1; refused $? "typed picks require an attended caller" "picks fired unattended"
unplan

echo "ship-at S6: redacted logbook card when a failing fire stops without retrying"
GH_STUB="$(cd "$(dirname "$0")" && pwd)/gh_issues_stub.py"
GH_STATE="$T/s6-gh.json"; GH_CALLS="$T/s6-gh.calls"
gh_n() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])).get("issues", {}); print("%d:%d" % (len(d), sum(len(v.get("comments") or []) for v in d.values())))' "$GH_STATE"; }
fire_gh() { local r="$1"; shift; ASK_GH_API="$GH_STUB" GH_STUB_STATE="$GH_STATE" GH_STUB_CALLS="$GH_CALLS" GH_STUB_REPO="$r" fire "$@"; }
echo '{}' > "$GH_STATE"; : > "$GH_CALLS"
failing 1 "$OUTAGE"
planned; DISPATCH_SHIP_TRY=3 fire_gh owner/logbook; check "$?$(gh_n)" "10:0" "no logbook configured: try 3 failure files no card"
hasnt "$T/sa.out" "logbook card" "  with no card line"

mkdir -p "$(cfg_own helm)"; echo owner/logbook > "$(cfg_own helm/logbook-repo)"
planned; fire_gh owner/logbook; check "$?$(sjobs deep-2026-12-22)$(gh_n)" "110:0" "try 1 outage scheduling retry files no card"
planned; NEW="${L%.*}.209901010900"; failing 1 "$OUTAGE" "cp '$T/person.plist' '$SJ/$NEW.plist'"
fire_gh owner/logbook; check "$?$(gh_n)" "10:0" "yielding to a newer schedule files no card"
rm -f "$SJ/$NEW.plist"

failing 1 "$OUTAGE"
planned; : > "$T/calls"
DISPATCH_SHIP_TRY=3 fire_gh owner/logbook; check "$?$(sjobs deep-2026-12-22)$(how)$(gh_n)" "10failed 3/3 the ship failed, exit 11:0" "try 3 exhaustion files one logbook card"
has "$T/sa.out" "filed logbook card #1 for failed scheduled ship $L" "  naming the filed card"
check "$(tail -n 1 "$T/calls") $(ls -A "$SJ" | grep -c 'firing$')" "bootout gui/$(id -u)/$L 0" "  bootout last, firing mark gone"
python3 -c 'import json, sys
it = json.load(open(sys.argv[1]))["issues"]["1"]
b = it["body"]
assert it["title"] == "Queue: a scheduled ship failed on laptop (ship-at-failed)", it["title"]
assert it["labels"] == ["stall"], it["labels"]
assert "laptop" in b and "try 3 of 3" in b and "Library/Logs/claude-weekly/" in b and "close it once read" in b and "dispatch --queue --all" in b, b
for s in sys.argv[2:]: assert s not in it["title"] and s not in b, (s, it)
' "$GH_STATE" shiprepo deep-2026-12-22 "$DD" "$L" "timed out" "~"
check "$?" "0" "  card is redacted: host, tries, the fleet's list and fire logs alone, no repo, doc, label or error"

rm -f "$FPY"
planned; DISPATCH_DEPTH=5 fire_gh owner/logbook; check "$?$(sjobs deep-2026-12-22)$(how | cut -d' ' -f1,2)$(gh_n)" "20failed 1/31:1" "permanent refusal on try 1 files a card (comments on open #1)"
has "$T/sa.out" "filed logbook card #1" "  naming #1"
python3 -c 'import json, sys
c = json.load(open(sys.argv[1]))["issues"]["1"]["comments"][-1]["body"]
assert "try 1 of 3" in c and "laptop" in c and "Library/Logs/claude-weekly/" in c and "dispatch --queue --all" in c, c
for s in sys.argv[2:]: assert s not in c, (s, c)
' "$GH_STATE" shiprepo deep-2026-12-22 "$DD" "$L"
check "$?" "0" "  comment carries try 1 of 3 and stays redacted"

planned; mv "$(cfg_own wharf-runs/queue-repo)" "$T/queue-repo.aside"
fire_gh owner/logbook; x=$?; mv "$T/queue-repo.aside" "$(cfg_own wharf-runs/queue-repo)"
check "$x$(sjobs deep-2026-12-22)$(gh_n)" "201:2" "no queue home at fire: refused and still files a card"

failing 1 "$OUTAGE"
planned; LC_FAIL_BOOT=1 fire_gh owner/logbook; check "$?$(sjobs deep-2026-12-22)$(how | cut -d' ' -f1)$(gh_n)" "10failed1:3" "retry bootstrap failure files a card"
planned; mv "$SJ/.dispatch-ship.lock" "$T/lock.aside"; ln -s "$T/no-such-folder/lock" "$SJ/.dispatch-ship.lock"
fire_gh owner/logbook; x=$?; rm -f "$SJ/.dispatch-ship.lock"; mv "$T/lock.aside" "$SJ/.dispatch-ship.lock"
check "$x$(sjobs deep-2026-12-22)$(row)$(gh_n)" "10none1:4" "lock failure at retry files a card"

planned; : > "$T/calls"
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 ASK_GH_API="$GH_STUB" GH_STUB_STATE="$GH_STATE" GH_STUB_CALLS="$GH_CALLS" GH_STUB_REPO=owner/logbook \
  "$B/dispatch" --ship "$DD" --repo "$T/moved-away" > "$T/sa.out" 2>&1
check "$?$(row)$(gh_n)" "2none1:5" "fire whose repo is gone (sloc exit) drops row and files a card"
has "$T/sa.out" "filed logbook card #1" "  naming #1"
check "$(tail -n 1 "$T/calls") $(ls -A "$SJ" | grep -c 'firing$')" "bootout gui/$(id -u)/$L 0" "  bootout last, firing mark gone"
planned
DISPATCH_LABEL="$L" DISPATCH_SHIP_AT=1 DISPATCH_SHIP_TRY=2 ASK_GH_API="$GH_STUB" GH_STUB_STATE="$GH_STATE" GH_STUB_CALLS="$GH_CALLS" GH_STUB_REPO=owner/logbook \
  "$B/dispatch" --ship "$DD" --repo "$T/moved-away" > "$T/sa.out" 2>&1
check "$?$(gh_n)" "21:6" "  and on try 2 passes try 2 of 3"
python3 -c 'import json, sys; c = json.load(open(sys.argv[1]))["issues"]["1"]["comments"][-1]["body"]; assert "try 2 of 3" in c, c' "$GH_STATE"
check "$?" "0" "  recorded as try 2 of 3"
ASK_GH_API="$GH_STUB" GH_STUB_STATE="$GH_STATE" GH_STUB_CALLS="$GH_CALLS" GH_STUB_REPO=owner/logbook \
  "$B/dispatch" --ship "$DD" --repo "$T/moved-away" --at "$AT3C" > /dev/null 2>&1
check "$?$(gh_n)" "21:6" "typed --ship --at whose repo is gone files no card"

planned; : > "$T/calls"
DISPATCH_SHIP_TRY=3 fire_gh other/repo; check "$?$(sjobs deep-2026-12-22)$(how | cut -d' ' -f1)$(gh_n)" "10failed1:6" "logbook error during fire preserves ship exit and cleans up"
has "$T/sa.out" "the logbook card for failed scheduled ship $L could not be filed" "  warning logged"
check "$(tail -n 1 "$T/calls") $(ls -A "$SJ" | grep -c 'firing$')" "bootout gui/$(id -u)/$L 0" "  bootout still last, firing mark gone"

rm -f "$FPY"
"$B/dispatch" --ship "$AH" --repo "$R" --at "$AT2C" > /dev/null 2>&1; LAH=$(basename "$(ls "$SJ"/*dispatch-ship.shiprepo.allheld-2026-11-23.*.plist)" .plist)
DISPATCH_LABEL="$LAH" DISPATCH_SHIP_AT=1 ASK_GH_API="$GH_STUB" GH_STUB_STATE="$GH_STATE" GH_STUB_CALLS="$GH_CALLS" GH_STUB_REPO=owner/logbook \
  "$B/dispatch" --ship "$AH" --repo "$R" > "$T/sa.out" 2>&1
check "$?$(gh_n)" "01:6" "successful fire files no card"
rm -f "$(cfg_own helm/logbook-repo)"
unplan
fi   # part 2

if [ "$fails" -eq 0 ]; then echo "all passed"; else echo "$fails failed"; fi
[ "$fails" -eq 0 ]

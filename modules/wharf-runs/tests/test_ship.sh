#!/usr/bin/env bash
# Tests for `dispatch --ship` (ship-queue, 2026-11-24): a Course doc's whole Action plan seeded and put on the fleet queue
# at once, each step waiting on the branches of the steps its after: names (bin/shipqueue.py); the carry notes a landed
# step leaves under a later step's entry, read into that step's prompt at its start; a ship step's --next scheduling
# nothing; a branch queued another way keeping its --next. The real pickup seed and the real dispatch put, on a scratch
# HOME, a bare origin and a bare queue home, a stand-in launchctl and claude; no launchd job, session or network is
# touched. Every name is synthetic.
#   bash modules/wharf-runs/tests/test_ship.sh
set -u
unset WEEKLY_RUN REGATTA_UNATTENDED CLAUDE_UNATTENDED CLAUDECODE CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME AUTOFINISH_CALLER_UNATTENDED
unset $(compgen -v | grep '^DISPATCH_')   # every DISPATCH_* a run carries (AGENTS.md: a fixed list goes stale)
unset $(compgen -v | grep '^PICKUP_')
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); T="$(cd "$T" && pwd -P)"; trap '[ -n "${KEEP:-}" ] || rm -rf "$T"' EXIT; [ -n "${KEEP:-}" ] && echo "scratch $T"
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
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
has "$T/out" "(project otherrepo, not shiprepo)" "another project's step is held"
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
mkdir -p "$T/waits/docs"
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
check "$(grep -c 'DISPATCH_SHIP_NOTE' "$B/run-vendor")" "1" "run-vendor's closing prompt reads the note"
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
lr.retire_intent(Path(sys.argv[2]), res["branch"], identity=("t", "t@t"), receipt=res)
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
err = lr.retire_intent(wt, sys.argv[3], identity=("t", "t@t"), receipt=rec)
assert err is None, err
PY
check "$(git --git-dir="$T/origin.git" ls-tree --name-only "refs/build-intent/$PS1")" "carried.json" "  origin's build-intent ref holds carried.json after retire_intent()"
"$B/dispatch" --ship docs/chain-2026-11-22.md --repo "$R" --dry-run > "$T/out" 2>&1; check "$?" "0" "  --ship --dry-run exits 0 (retired carried.json)"
has "$T/out" "S1   live" "  S1 (retired build-intent carrying carried.json, no local -raw) still reads live"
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
sleep 1; kill -0 "$(cat "$T/qh-child")" 2>/dev/null; check "$?" "1" "  and its whole group is stopped, its child too (round 5's second review: a fetch left writing the clone)"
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

if [ "$fails" -eq 0 ]; then echo "all passed"; else echo "$fails failed"; fi
[ "$fails" -eq 0 ]

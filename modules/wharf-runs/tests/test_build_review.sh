#!/usr/bin/env bash
# Tests for bin/build-review — the record of a build's own review loop (build-review, 2026-10-30): its place
# beside autofinish.json, its shape, the round cap, a fresh record after an ended one, and the durable log line.
# Scratch HOME, repo and log; nothing outside them is written.
#   bash modules/wharf-runs/tests/test_build_review.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export HOME="$T/home"; mkdir -p "$HOME"
# a moved HOME drops CI's global identity: the suite's own (AGENTS.md Traps)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig"
export BUILD_REVIEW_LOG="$T/log/build-review.jsonl"
export MEMO_SHEEP_BIN="$T/no-space" MEMO_SHEEP_STATE="$T/sheep" MEMO_STATE_DIR="$T/memo"
export BUILDERCOIN_PUBLISH=off   # a coin row's detached put onto the hosts ref (buildercoin's publish): none in a suite
# the round cap is a config key (TODO.md [second-review]'s D2-B): the cases below the cap section were written at 5, so they keep it
export REGATTA_CONFIG="$T/cfg"; mkdir -p "$(cfg_own wharf-runs)"
printf '5\n' > "$(cfg_own wharf-runs/build-review-rounds)"
# the divergence cases before S8 were written on D1-A's road (every armed trip the owner's Redesign?) and at the ratio 1.5,
# so they keep both, as the cap's cases keep 5; S8's own section reads the defaults (rabbit-holes S8, D11-B)
pin_road() { printf 'ask\n' > "$(cfg_own wharf-runs/diverge-road)"; printf '1.5\n' > "$(cfg_own wharf-runs/diverge-ratio)"; }
pin_road
export CLAUDE_CODE_SESSION_ID=s0   # the suite's own session, a case names another; never the running one (AGENTS.md Traps)
# a dispatched run's markers never reach a case (AGENTS.md Traps): the unattended names, and every DISPATCH_* by pattern;
# an attended caller by default, so `continue` needs no --answer
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS REGATTA_BUILD_AGENT
for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
# These historical cap, divergence and final-tip cases pin the full lane; the real
# diff-to-lane and cap integration cases run in wharf's test_review_lane.py.
cat > "$T/full-lane" <<'PYTEST'
#!/usr/bin/env python3
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("full_lane_br", sys.argv[1]).load_module()
m.review_lane = lambda wt, head=None, full=False: {"name": "full", "build_loop": True, "round_cap": None}
sys.exit(m.main(sys.argv[2:]))
PYTEST
BR_FULL="$T/full-lane"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if printf '%s' "$1" | grep -qF -- "$2"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2] in [$1]"; fails=$((fails+1)); fi; }
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if printf '%s' "$1" | grep -qF -- "$2"; then echo "  FAIL $3: found [$2] in [$1]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }
br() { python3 "$BR_FULL" "$B/build-review" "$@" 2>&1; }
js() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(eval(sys.argv[2]))' "$@"; }
# a verifier's report with N confirmed blocks (verified-rounds): the only road to a count above 0
vf() { f="$T/vf-$1-$RANDOM"; i=0; : > "$f"
  while [ "$i" -lt "$1" ]; do printf 'a.py:%d — [S2] a defect\nverdict: WRONG\nevidence: traced, x=1 gives 2\n\n' "$i" >> "$f"; i=$((i+1)); done
  [ "$1" -gt 0 ] || printf 'a.py:1 — [S2] a theory\nverdict: UNVERIFIABLE\nevidence: none shown\n' > "$f"
  printf '%s' "$f"; }

git init -q -b main "$T/repo"; git -C "$T/repo" commit -q --allow-empty -m init
# the runner covers' tests-only rule asks for: a suite it runs (its glob) is vouched past, one nobody runs is not
mkdir -p "$T/repo/tests"; printf 'for f in "$(dirname "$0")"/*.sh; do bash "$f"; done\n' > "$T/repo/tests/check.sh"
git -C "$T/repo" add tests; git -C "$T/repo" commit -q -m runner
W="$T/wt-demo"
git -C "$T/repo" worktree add -q -b claude/laptop/2026-10-30-demo "$W" main
git -C "$W" commit -q --allow-empty -m work
RREF="refs/build-review/claude/laptop/2026-10-30-demo"   # the branch's round ref (rabbit-holes S1)
R="$(git -C "$W" rev-parse --absolute-git-dir)/claude/build-review.json"

echo "== the record: per worktree, beside autofinish.json"
check "$(br show "$W")" "none" "no record yet: show says none"
out=$(br round "$W" --verdicts "$(vf 3)" --fixed 3 --check green --reviewers reviewer-high,code-reviewer); check "$?" "0" "a round is recorded"
has "$out" "round 1 of 5 recorded" "  saying which of the cap"
check "$([ -f "$R" ] && echo yes)" "yes" "  in <git dir>/claude/build-review.json of the worktree"
check "$(js "$R" 'd["branch"], d["repo"] == sys.argv[3], d["project"], d["worktree"] == sys.argv[4], len(d["rounds"])' "$(cd "$T/repo" && pwd -P)" "$(cd "$W" && pwd -P)")" "('claude/laptop/2026-10-30-demo', True, 'repo', True, 1)" "  naming the branch, the main checkout, review-gate's project and repo keys"
check "$(js "$R" 'sorted(d["rounds"][0])')" "['added', 'added_tip', 'at', 'at_bar', 'audit', 'band', 'bar', 'cap', 'check', 'classes', 'dials', 'findings', 'fixed', 'found', 'judge', 'judge_path', 'left', 'note', 'open_s1', 'raised', 'reviewed', 'reviewers', 'round', 'source', 'tip', 'trailer', 'wrong']" "  a round's shape, with its verifier's findings, the bar's reading and the stamps (overhead-roi S1)"
check "$(js "$R" 'd["rounds"][0]["tip"] == sys.argv[3], d["rounds"][0]["reviewers"]' "$(git -C "$W" rev-parse HEAD)")" "(True, ['reviewer-high', 'code-reviewer'])" "  the tip read from git at the call; the reviewers a list"
check "$(js "$R" 'd["rounds"][0]["dials"]["wharf-runs/build-review-rounds"], d["rounds"][0]["cap"], d["rounds"][0]["audit"]')" "(5, 5, False)" \
  "  the stamps: the rounds dial as read, the cap judged by, no audit"
check "$(git -C "$W" log -1 --format=%s)" "work" "  the work branch gains no commit (rabbit-holes S1: the count is on a ref of its own)"
check "$(js "$R" 'd["rounds"][0]["trailer"] == sys.argv[3]' "$(git -C "$W" rev-parse "$RREF")")" "True" "  the round's commit is the round ref's tip"
check "$(git -C "$W" log -1 --format=%s "$RREF")" "Review round 1 — found 3, fixed 3, left 0, check green" "  its subject: the round's numbers"
check "$(git -C "$W" log -1 --format=%B "$RREF" | grep '^Build-review:' | cut -d' ' -f1-8)" "Build-review: round 1 found=3 fixed=3 left=0 check=green added=0" "  its trailer, for any host's count"
check "$(git -C "$W" rev-parse "$RREF^{tree}")" "$(git -C "$W" mktree < /dev/null)" "  an empty tree: the ref holds no file"
case "$out" in *"end it"*) echo "  FAIL a round that found 3 was told to end"; fails=$((fails+1));; *) echo "  ok   a round that found something is not told to end (its fixes need a review too)";; esac
git -C "$W" commit -q --allow-empty -m fix
out=$(br round "$W" --found 0 --fixed 0 --check green); has "$out" "nothing found and the check green: end it (--outcome clean)" "a round that found nothing with the check green is told to end clean"
check "$(js "$R" 'd["rounds"][1]["tip"] == sys.argv[3]' "$(git -C "$W" rev-parse HEAD)")" "True" "  its tip is the new commit"
check "$(git -C "$W" rev-list --count "$RREF")" "2" "  and the round ref holds both rounds, one commit each"

echo "== end: the outcome, and one line in the durable log"
out=$(br end "$W" --outcome clean); check "$?" "0" "end clean"
has "$out" "ended clean after 2 round(s)" "  saying how many rounds"
check "$(js "$R" 'd["outcome"], bool(d["ended"]), d["why"]')" "('clean', True, '')" "  the record holds outcome and end"
check "$(wc -l < "$BUILD_REVIEW_LOG" | tr -d ' ')" "1" "  the log has one line"
check "$(python3 -c 'import json, sys; d = json.loads(open(sys.argv[1]).readline()); print(d["branch"], d["outcome"], len(d["rounds"]))' "$BUILD_REVIEW_LOG")" "claude/laptop/2026-10-30-demo clean 2" "  holding the whole record, keyed by repo and branch as review-gate.jsonl is"
out=$(br end "$W" --outcome nope); check "$?" "2" "an outcome it does not know: a usage error"
out=$(br end "$W" --outcome held --why "second thought"); check "$?" "2" "a second end by the same session is refused"
has "$out" "ended the record already (clean): one loop, one end, per session" "  saying so"
out=$(br round "$W" --found 0 --fixed 0 --check green); check "$?" "2" "  so is a new round by that session: a capped run never restarts its own cap"
check "$(wc -l < "$BUILD_REVIEW_LOG" | tr -d ' ')" "1" "  and the log still has one line: no build logged twice"
CLAUDE_CODE_SESSION_ID=later br end "$W" --outcome held --why "held at once" >/dev/null
check "$(python3 -c 'import json, sys; print([(json.loads(l)["outcome"], len(json.loads(l)["rounds"])) for l in open(sys.argv[1])])' "$BUILD_REVIEW_LOG")" "[('clean', 2), ('held', 0)]" \
  "another session's end with no round of its own: a fresh record, the old rounds never logged again"

echo "== ended: keel landing --mark's read of the durable log (stuck-ships S6)"
out=$(br ended "$W"); check "$?" "0" "ended: the branch has a line"
check "$(printf '%s' "$out" | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["session"], d["outcome"], d["branch"])')" \
  "later held claude/laptop/2026-10-30-demo" "  the newest build loop's line, whole, as JSON"
cp "$BUILD_REVIEW_LOG" "$T/log.keep"
python3 - "$BUILD_REVIEW_LOG" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
with open(sys.argv[1], "a") as f:
    f.write(json.dumps(dict(rows[0], phase="finish", session="fin", ended=rows[-1]["ended"] + 99, outcome="cap")) + "\n")
    f.write(json.dumps(dict(rows[0], branch="claude/laptop/2026-10-30-other", ended=rows[-1]["ended"] + 99)) + "\n")
    f.write(json.dumps(dict(rows[0], project="elsewhere", ended=rows[-1]["ended"] + 99)) + "\n")
    f.write("{torn\n")
PY
check "$(br ended "$W" | python3 -c 'import json, sys; print(json.load(sys.stdin)["session"])')" "later" \
  "  a finish loop's line, another branch's, another project's and a torn line are no build's of this branch"
mv "$T/log.keep" "$BUILD_REVIEW_LOG"
out=$(BUILD_REVIEW_LOG="$T/none/build-review.jsonl" "$B/build-review" ended "$W" 2>&1); check "$?" "1" "no line for the branch: exit 1"
has "$out" "none: no ended build loop" "  saying none"
out=$(br ended "$T"); check "$?" "2" "a folder that is no checkout: exit 2"

echo "== a later run starts afresh; the cap is 5"
br round "$W" --verdicts "$(vf 1)" --fixed 1 --check red >/dev/null
check "$(js "$R" 'len(d["rounds"]), "ended" in d')" "(1, False)" "a round after an ended record starts a new one"
for i in 2 3 4; do CLAUDE_CODE_SESSION_ID=dead br round "$W" --verdicts "$(vf 1)" --fixed 1 --check red >/dev/null; done
check "$(js "$R" 'd["session"], len(d["rounds"])')" "('dead', 3)" "a run that died before end: the next session's round starts its own record"
n0=$(wc -l < "$BUILD_REVIEW_LOG" | tr -d ' ')
out=$(br round "$W" --verdicts "$(vf 1)" --fixed 1 --check red); check "$(js "$R" 'd["session"], len(d["rounds"])')" "('s0', 1)" "  and the dead run's unended rounds never count against this one's cap"
check "$(tail -1 "$BUILD_REVIEW_LOG" | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["session"], d["outcome"], len(d["rounds"]))') $(( $(wc -l < "$BUILD_REVIEW_LOG") - n0 ))" "dead died 3 1" \
  "  the dead run's rounds are logged once, as died, never lost"
check "$(js "$R" 'd["rounds"][0]["left"]')" "0" "  --left unset: found - fixed (1 - 1)"
for i in 2 3 4; do br round "$W" --verdicts "$(vf 1)" --fixed 1 --check red >/dev/null; done
out=$(br round "$W" --verdicts "$(vf 1)" --fixed 1 --check red); has "$out" "round 5 of 5 recorded — the cap: end it (--outcome cap)" "the fifth round says it is the cap, and the end it owes"
out=$(br round "$W" --verdicts "$(vf 1)" --fixed 0 --check red); check "$?" "3" "a sixth round is refused (exit 3)"
has "$out" "5 rounds already, the cap" "  in the cap's words"
has "$out" "--outcome cap" "  naming the end it owes"
check "$(js "$R" 'len(d["rounds"])')" "5" "  and writes nothing"
out=$(br end "$W" --outcome held --why "a live write"); check "$(js "$R" 'd["outcome"], d["why"]')" "('held', 'a live write')" "end held keeps its why"
out=$(br round "$W" --found 0 --fixed 0 --check green); check "$?" "3" "a held loop at the cap, reopened by a round: the cap still refuses it"
out=$(br end "$W" --outcome cap); check "$?" "0" "  and it can still end cap (the finish review)"
check "$(js "$R" 'd["outcome"], len(d["rounds"])')" "('cap', 5)" "  the record says cap, its five rounds kept"

echo "== a clean end must be borne out; a held one reopens"
out=$(CLAUDE_CODE_SESSION_ID=c1 br end "$W" --outcome clean); check "$?" "2" "a clean end with no round: refused"
has "$out" "no round yet" "  saying why"
CLAUDE_CODE_SESSION_ID=c1 br round "$W" --verdicts "$(vf 2)" --fixed 2 --check green >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=c1 br end "$W" --outcome clean); check "$?" "2" "a clean end after a round that found 2: refused"
has "$out" "found 2, check green" "  naming the last round"
CLAUDE_CODE_SESSION_ID=c1 br end "$W" --outcome held --why "D1 open" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=c1 br round "$W" --found 0 --fixed 0 --check green); check "$?" "0" "the same session's round after a held end reopens the record"
check "$(js "$R" 'len(d["rounds"]), "ended" in d, d["reopened"]')" "(2, False, 1)" "  its rounds kept against the cap, marked reopened"
CLAUDE_CODE_SESSION_ID=c1 br end "$W" --outcome clean >/dev/null; check "$?" "0" "  and it can end clean now"
check "$(tail -2 "$BUILD_REVIEW_LOG" | python3 -c 'import json, sys; print([(json.loads(l)["outcome"], json.loads(l)["started"]) for l in sys.stdin])' | python3 -c 'import ast, sys; v = ast.literal_eval(sys.stdin.read()); print(v[0][0], v[1][0], v[0][1] == v[1][1])')" "held clean True" \
  "  two lines for one (session, started): held, then clean"
CLAUDE_CODE_SESSION_ID=a1 br round "$W" --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=a1 br end "$W" --outcome asked --why "D2 asked of the skipper" 2>&1); check "$?" "2" "an asked end on a round whose picks hold no ask: refused (S13's round 1)"
has "$out" "not asked: the last round's picks hold no ask" "  naming why"
printf 'e.py:5 — [S2] stale rows pile up\nverdict: WRONG\nevidence: traced\nfix: A) delete the stale rows; B) skip them\n➤ Recommended: A\nReversible: yes\n' > "$T/vf-asked"
cp "$T/vf-asked" "$T/vf-asked-stop"
printf '\nf.py:6 — [S2] x\nverdict: WRONG\nevidence: traced\nfix: A) a lock; B) a queue\n➤ Recommended: A\nReversible: no\n' >> "$T/vf-asked-stop"
CLAUDE_CODE_SESSION_ID=a1 br round "$W" --verdicts "$T/vf-asked-stop" --fixed 0 --left 2 --check green >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=a1 br end "$W" --outcome asked --why "D2 asked of the skipper" 2>&1); check "$?" "2" "  an ask beside a stop: refused, the stop's road holds"
has "$out" "the last round's picks hold a stop" "  naming the stop"
CLAUDE_CODE_SESSION_ID=a1 br round "$W" --verdicts "$T/vf-asked" --fixed 0 --left 1 --check red >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=a1 br end "$W" --outcome asked --why "D2 asked of the skipper" 2>&1); check "$?" "2" "  an ask on a red check: refused, as no fix round follows an asked end (S13's landing review)"
has "$out" "not asked: the last round's check is not green" "  naming why"
CLAUDE_CODE_SESSION_ID=a1 br round "$W" --verdicts "$T/vf-asked" --fixed 0 --left 1 --check green >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=a1 br end "$W" --outcome asked --why "D2 asked of the skipper"); check "$?" "0" "a pick relayed to the skipper ends the loop asked (framework overhead S13)"
check "$(js "$R" 'd["outcome"], d["why"]')" "('asked', 'D2 asked of the skipper')" "  its own outcome, which helm's stalls and the lander's findings_left read as an ask, no fix round"
out=$(CLAUDE_CODE_SESSION_ID=a1 br round "$W" --found 0 --fixed 0 --check green); check "$?" "0" "  the same session's next round reopens it, as a held end"
CLAUDE_CODE_SESSION_ID=a1 br end "$W" --outcome clean >/dev/null

echo "== a dead run's record is logged died once, even when the next call is refused"
CLAUDE_CODE_SESSION_ID=gone br round "$W" --verdicts "$(vf 1)" --fixed 1 --check red >/dev/null
n0=$(wc -l < "$BUILD_REVIEW_LOG" | tr -d ' ')
CLAUDE_CODE_SESSION_ID=next br end "$W" --outcome clean >/dev/null 2>&1; check "$?" "2" "a new session's clean end with no round: refused"
CLAUDE_CODE_SESSION_ID=next br round "$W" --found 0 --fixed 0 --check green >/dev/null
check "$(python3 -c 'import json, sys; print(sum(1 for l in list(open(sys.argv[1]))[int(sys.argv[2]):] if json.loads(l)["outcome"] == "died"))' "$BUILD_REVIEW_LOG" "$n0")" "1" \
  "  the dead run's record is logged died once, not again by the call after the refusal"

echo "== gate: yolo_launch's read of this run's loop"
CLAUDE_CODE_SESSION_ID=next br end "$W" --outcome clean >/dev/null
br gate "$W" --session next >/dev/null; check "$?" "0" "a loop ended clean: the gate passes"
br gate "$W" --session other >/dev/null; check "$?" "0" "another session's record: passes (an opted-out run keeps none)"
CLAUDE_CODE_SESSION_ID=g1 br round "$W" --verdicts "$(vf 2)" --fixed 1 --check red >/dev/null
out=$(br gate "$W" --session g1); check "$?" "1" "rounds recorded and never ended: refused"
has "$out" "recorded 1 round(s) and never ended" "  saying so"
CLAUDE_CODE_SESSION_ID=g1 br end "$W" --outcome cap >/dev/null
out=$(br gate "$W" --session g1); check "$?" "1" "a loop ended cap: refused"
has "$out" "ended cap" "  naming the outcome"
CLAUDE_CODE_SESSION_ID=g2 br round "$W" --verdicts "$(vf 1)" --fixed 0 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=g2 br end "$W" --outcome held --why "D2 open" >/dev/null
out=$(br gate "$W" --session g2); check "$?" "1" "a loop ended held: refused"
has "$out" "ended held: D2 open" "  with its why"

echo "== an end whose log line cannot be written leaves the record open"
CLAUDE_CODE_SESSION_ID=lg br round "$W" --found 0 --fixed 0 --check green >/dev/null
mkdir -p "$T/ro"; chmod 500 "$T/ro"
out=$(CLAUDE_CODE_SESSION_ID=lg BUILD_REVIEW_LOG="$T/ro/x/build-review.jsonl" "$B/build-review" end "$W" --outcome clean 2>&1); check "$?" "2" "the log unwritable: the end is refused"
check "$(js "$R" '"ended" in d')" "False" "  and the record stays open"
CLAUDE_CODE_SESSION_ID=lg br end "$W" --outcome clean >/dev/null; check "$?" "0" "  so it can be ended once the log is writable"
chmod 700 "$T/ro"

echo "== the log's default: review-gate.jsonl's folder"
git -C "$W" commit -q --allow-empty -m more
CLAUDE_CODE_SESSION_ID=gate env -u BUILD_REVIEW_LOG REVIEW_GATE_LOG="$T/gate/review-gate.jsonl" "$B/build-review" end "$W" --outcome held >/dev/null 2>&1
check "$([ -s "$T/gate/build-review.jsonl" ] && echo yes)" "yes" "with REVIEW_GATE_LOG set, the line goes beside review-gate's"
CLAUDE_CODE_SESSION_ID=rv br round "$W" --verdicts "$(vf 3)" --fixed 1 --check red --reviewers " reviewer-high , code-reviewer" >/dev/null
check "$(js "$R" 'd["rounds"][0]["reviewers"]')" "['reviewer-high', 'code-reviewer']" "reviewers are comma-separated, spaces stripped"
check "$(js "$R" 'd["rounds"][0]["left"]')" "2" "--left unset: found - fixed (3 - 1)"

echo "== compare: the build's rounds beside the finish's review and the spend (TODO.md [second-review])"
C="$T/cmp"; mkdir -p "$C/h1/calls"
cat > "$T/cmp.py" <<'PY'
import csv, json, sys, time
C = sys.argv[1]
ts = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime(t))
iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))
rnd = lambda f, x: {"found": f, "fixed": x}
with open(C + "/build-review.jsonl", "w") as f:
    for d in ({"project": "p", "branch": "b1", "ended": 1000, "outcome": "died", "rounds": [rnd(2, 2)]},
              {"project": "p", "branch": "b1", "ended": 2000, "outcome": "clean", "rounds": [rnd(3, 3), rnd(0, 0)]},
              {"project": "p", "branch": "b2", "ended": 5000, "outcome": "cap", "rounds": [rnd(1, 1)]},
              {"project": "p", "branch": "b3", "outcome": "clean", "rounds": []}):   # never ended: no row
        f.write(json.dumps(d) + "\n")
g = lambda t, b, s1=0, s2=0, wrong=None, **k: dict({"ts": ts(t), "project": "p", "branch": b,
    "findings": {"S1": s1, "S2": s2, "S3": 0}, "wrong": wrong or {}}, **k)
with open(C + "/review-gate.jsonl", "w") as f:
    for d in (g(1500, "b1", s1=5),                            # before the last end, no phase: a build round's
              g(2500, "b1", s1=1),                            # after it, no phase: the finish's (an old line)
              g(2600, "b1", s2=2, wrong={"S2": 1}, phase="finish"),
              g(3000, "b1", s1=9, phase="build"),             # after the end, yet marked a build round's
              g(900, "b1", s2=4, phase="finish"),             # marked the finish's: the mark wins over the time
              g(4000, "b2", s1=7)):
        f.write(json.dumps(d) + "\n")
with open(C + "/h1/calls/2026-11-01.csv", "w", newline="") as f:
    w = csv.DictWriter(f, ["project", "branch", "agent", "first", "cost"])
    w.writeheader()
    for r in (("p", "b1", "reviewer-high", 1800, "3"), ("p", "b1", "code-reviewer", 2700, "1.5"),
              ("p", "b1", "worker", 2700, "9"), ("q", "b1", "reviewer", 2700, "7"), ("p", "b2", "reviewer", 4500, "2")):
        w.writerow(dict(zip(["project", "branch", "agent", "first", "cost"], [*r[:3], iso(r[3]), r[4]])))
PY
python3 "$T/cmp.py" "$C"
cmp() { BUILD_REVIEW_LOG="$C/build-review.jsonl" "$B/build-review" compare "$@" 2>&1; }
cmp --json > "$T/cmp.json"; check "$?" "0" "compare --json reads the logs"
cj() { python3 -c 'import json, sys; d = {r["branch"]: r for r in json.load(open(sys.argv[1]))}; print(eval(sys.argv[2]))' "$T/cmp.json" "$1"; }
check "$(cj 'sorted(d)')" "['b1', 'b2']" "one row per branch with an ended record; an unended one has none"
check "$(cj 'd["b1"]["rounds"], d["b1"]["found"], d["b1"]["fixed"], d["b1"]["outcomes"]')" "(3, 5, 5, ['died', 'clean'])" "  a branch's records summed, each outcome kept"
check "$(cj '[(f["S1"], f["S2"], f["wrong"]) for f in d["b1"]["finish"]]')" "[(0, 4, 0), (1, 0, 0), (0, 2, 1)]" \
  "  the finish's lines: marked finish whatever the time, unmarked after the last end; a build round's never"
check "$(cj 'd["b2"]["finish"]')" "[]" "  an unmarked line before the end is the build's"
check "$(cj 'd["b1"]["spend"], d["b2"]["spend"]')" "({'build': 3.0, 'finish': 1.5}, {'build': 2.0, 'finish': 0.0})" \
  "  review agents' spend split at the end; a worker's and another project's left out"
out=$(cmp); has "$out" "2 build(s), 1 with a finish review" "the text form ends on a summary"
has "$out" "review spend \$5.00 in the builds, \$1.50 in the finishes" "  with the spend on each side"
printf '{"ts": "1970-01-01T02:00:00+0000", "project": "p", "branch": "b2", "phase": "finish", "skipped": "build-reviewed clean"}\n' \
  >> "$C/review-gate.jsonl"
out=$(cmp); has "$out" "2 build(s), 2 with a finish review (1 skipped)" "a landing whose review was skipped (review-gate skipped) counts, named skipped"
has "$out" " skipped " "  its row says skipped, not 0/0/0"
check "$(BUILD_REVIEW_LOG="$T/none/build-review.jsonl" "$B/build-review" compare 2>&1 | head -1 | cut -c1-28)" "no ended build-review record" "no log: says so, exit 0"

echo "== the round cap, read live from the config key"
K="$(cfg_own wharf-runs/build-review-rounds)"
check "$(br cap)" "5" "cap: the key's value"
rm -f "$K"; check "$(br cap)" "2" "  no key: the default's largest band, 2 (the owner's live cap; overhead-roi S5)"
printf '4  # the owner, a note\n' > "$K"; check "$(br cap)" "4" "  a note after # is no text"
printf '1\n2\n' > "$K"; out=$(br cap); check "$out" "$(printf 'build-review: wharf-runs/build-review-rounds is neither a whole number nor a word per band (docs, lt100, lt300, lt1000, ge1000) — the default, docs=0,lt100=1,lt300=2,lt1000=2,ge1000=2\n2')" \
  "  a value that is no one number: the default, said on stderr"
for v in 0 00 21 -1 x; do printf '%s\n' "$v" > "$K"; check "$("$B/build-review" cap 2>/dev/null)" "2" "  $v is refused: the default"; done
printf '2\n' > "$K"
W2="$T/wt-cap"; git -C "$T/repo" worktree add -q -b claude/laptop/2026-11-02-cap "$W2" main
for i in 1 2; do br round "$W2" --verdicts "$(vf 1)" --fixed 1 --check red >/dev/null; done
out=$(br round "$W2" --verdicts "$(vf 1)" --fixed 1 --check red); check "$?" "3" "  a key lowered to 2: the third round is refused at once"
has "$out" "2 rounds already, the cap" "    in the cap's words"
printf '5\n' > "$K"

echo "== covers: may /finish skip its review? (TODO.md [second-review]'s D1-B, and its landing review)"
export REVIEW_GATE_LOG="$T/log/review-gate.jsonl"
GS="$T/gate-stub"; printf '#!/bin/sh\necho '\''{"principal": null, "lane": {"name": "small", "band": "lt100", "warning": null, "inserted": 2}}'\''\n' > "$GS"; chmod +x "$GS"; export BUILD_REVIEW_GATE="$GS"
git init -q -b main "$T/cv"; printf 'a = 1\n' > "$T/cv/a.py"; mkdir -p "$T/cv/tests"
printf 'for f in "$(dirname "$0")"/*.sh; do bash "$f"; done\n' > "$T/cv/tests/check.sh"   # a runner: its suites are vouchable
git -C "$T/cv" add a.py tests; git -C "$T/cv" commit -q -m init
V="$T/wt-cv"; CVB=claude/laptop/2026-11-02-cv; git -C "$T/cv" worktree add -q -b "$CVB" "$V" main
printf 'if x:\n    b = 2\nc = 1\n' > "$V/b.py"; git -C "$V" add b.py; git -C "$V" commit -q -m b
gate_line() {   # a build round's review-gate line: what review-gate merge --phase build writes, head included
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "cv", "branch": sys.argv[1], "phase": sys.argv[3], "head": sys.argv[2]}))' \
    "$CVB" "$(git -C "$V" rev-parse HEAD)" "${1:-build}" >> "$REVIEW_GATE_LOG"; }
fin() { CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$V" --base "${1:-main}" 2>&1; }
out=$(fin); check "$?" "1" "no record: not covered"
has "$out" "not covered: no build-review record" "  saying so"
gate_line finish
CLAUDE_CODE_SESSION_ID=cv1 br round "$V" --found 0 --fixed 0 --check green >/dev/null; CLAUDE_CODE_SESSION_ID=cv1 br end "$V" --outcome clean >/dev/null
out=$(fin); check "$?" "1" "a clean end with no build-phase review line (round --found 0 alone): not covered"
has "$out" "no build-phase review-gate line" "  saying nothing shows a review ran"
gate_line
out=$(fin); check "$?" "0" "the loop's last review read this very code, the loop ended clean: covered"
has "$out" "covered: the build's loop ended clean after 1 round(s), its last review read" "  saying which commit"
out=$(CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$V" --base main --road yard 2>&1); check "$?" "0" "  the yard's read too (S8): the very code its last whole review read"
out=$(CLAUDE_CODE_SESSION_ID=cv1 "$B/build-review" covers "$V" --base main 2>&1); check "$?" "1" "the session that kept the record asks: not covered"
has "$out" "a finish never vouches for itself" "  saying so"
out=$(fin nosuchref); check "$?" "1" "  a base git cannot read: not covered"
has "$out" "git could not diff against nosuchref" "    saying so"
mkdir -p "$V/docs"; printf 'x\n' > "$V/docs/x.md"; printf 'y\n' > "$V/TODO.md"; git -C "$V" add docs TODO.md; git -C "$V" commit -q -m docs
out=$(fin); check "$?" "0" "  docs/ and TODO.md after the review (a step's done stamp): still covered"
mkdir -p "$V/skills" "$V/.helloworld"; printf 's\n' > "$V/skills/SKILL.md"; git -C "$V" add skills; git -C "$V" commit -q -m skill
out=$(fin); check "$?" "1" "a skill's SKILL.md after the review: behaviour, not covered"
git -C "$V" reset -q --hard HEAD~1
printf 'w\n' > "$V/.helloworld/exemptions.txt"; git -C "$V" add .helloworld; git -C "$V" commit -q -m ex
out=$(fin); check "$?" "1" "the publish gate's exemptions after the review: not covered"
git -C "$V" reset -q --hard HEAD~1
printf 'c = 3\n' > "$T/cv/c.py"; git -C "$T/cv" add c.py; git -C "$T/cv" commit -q -m c
git -C "$V" rebase -q main
out=$(fin); check "$?" "0" "  main moved and the branch rebased cleanly: the same code change, still covered"
printf 'z\n' >> "$V/b.py"
out=$(fin); check "$?" "1" "an uncommitted change (a fix the finish has not committed): not covered"
has "$out" "uncommitted changes" "  saying so"
git -C "$V" checkout -q -- b.py
printf 'if x:\n    b = 2\n    c = 1\n' > "$V/b.py"; git -C "$V" commit -qam indent
out=$(fin); check "$?" "1" "a re-indent after the review (the meaning changes, patch-id --stable would call it the same): not covered"
has "$out" "the code changed since the build's last review read it" "  saying so"
git -C "$V" reset -q --hard HEAD~1
printf 'if x:\n    b = 2\nc = 1\n# a check fix\n' > "$V/b.py"; git -C "$V" commit -qam checkfix
RV="$(git -C "$V" rev-parse --absolute-git-dir)/claude/build-review.json"
python3 - "$RV" "$(git -C "$V" rev-parse HEAD)" <<'PY2'
import json, sys
d = json.load(open(sys.argv[1])); d["tip"] = sys.argv[2]; json.dump(d, open(sys.argv[1], "w"))
PY2
out=$(fin); check "$?" "1" "a check fix committed after the last review, the loop's end tip on it: not covered (the review's head counts)"
git -C "$V" reset -q --hard HEAD~1
printf 'q\n' > "$V/é.py"; git -C "$V" add "é.py"; git -C "$V" commit -q -m nonascii
out=$(fin); check "$?" "1" "a non-ASCII code file after the review: counted, not covered"
git -C "$V" reset -q --hard HEAD~1
out=$(fin); check "$?" "0" "  back on the reviewed code: covered again"
mkdir -p "$V/tests"; printf 'echo ok\n' > "$V/tests/test_b.sh"; git -C "$V" add tests; git -C "$V" commit -q -m "a check fix"
out=$(fin); check "$?" "0" "a landing's check fix, only tests/ moved since the review: still covered (landing-fixes-in-run)"
has "$out" "the same bar tests/ (a check fix since)" "  saying the tests moved"
out=$(CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$V" --base main --road yard 2>&1); check "$?" "1" "  the yard's read refuses a tests-only move (S8): it lands only the exact code a review read"
has "$out" "the yard lands only that exact code" "    saying so"
printf 'z = 1\n' >> "$V/b.py"; git -C "$V" commit -qam "code beside the tests"
out=$(fin); check "$?" "1" "  a code change beside the test fix: not covered"
git -C "$V" reset -q --hard HEAD~1
printf 'exit 0\n' > "$V/tests/check.sh"; git -C "$V" add tests; git -C "$V" commit -q -m "the runner"
out=$(fin); check "$?" "1" "  a suite runner (tests/check.sh) after the review: not covered, it decides which suites run"
git -C "$V" reset -q --hard HEAD~2
out=$(fin); check "$?" "0" "  back on the reviewed code: covered"

echo "== the audit share (overhead-roi S8): a part of covered clean loops still takes the finish's whole review"
AK="$(cfg_own wharf-runs/landing-audit)"
yd() { CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$V" --base main --road yard "$@" 2>&1; }
check "$("$B/build-review" limit landing-audit)" "0" "no key: 0, the default, audits none (today's reading)"
check "$(fin >/dev/null; echo $?) $(yd --json | js /dev/stdin 'd["covered"], d["audit"]["share"], d["audit"]["draw"] is not None, d["band"]')" "0 (True, 0, True, 'lt100')" \
  "  covered; --json carries the draw, the share and the landing's size band (the yard's landing-road reads it)"
printf '100\n' > "$AK"
out=$(fin); check "$?" "1" "a share of 100: every covered loop is audited, /finish's read too"
has "$out" "not covered: the audit share: this loop is among the 100% of covered clean loops" "  in the audit's words (review-gate's finish stamp keys on them)"
out=$(yd); check "$?" "1" "  and the yard's: an audited loop lands by /finish, which reviews it"
check "$(yd --json | js /dev/stdin 'd["audit"]["audited"], d["audit"]["share"]')" "(True, 100)" "  --json: audited, at 100"
printf 'twenty\n' > "$AK"
out=$(fin); check "$?" "1" "a share that does not read: every loop audited (a narrowing that does not read narrows)"
has "$out" "read as 100, every covered loop audited" "  said on stderr"
printf '0\n' > "$AK"
out=$(fin); check "$?" "0" "  a share of 0: none audited, covered"
rm -f "$AK"
check "$(python3 - "$B/build-review" <<'PYAD'
import hashlib, importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("br_ad", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("br_ad", l)); l.exec_module(m)
d = {"session": "s-1", "started": 1700000000, "branch": "claude/x/2026-11-28-a", "project": "p"}
want = int(hashlib.sha256(b"audit|s-1|1700000000").hexdigest()[:8], 16) % 100
a = m.audit_draw(d, 50)
b = m.audit_draw(dict(d, branch="claude/x/2026-11-28-other", project="q", tip="f" * 40), 50)
c = [m.audit_draw(dict(d, session="s-%d" % i), 50)[0] for i in range(200)]
print(a == (want < 50, want, 50), a == b, 60 < sum(c) < 140, m.audit_draw({"started": 1}, 20)[:2], m.audit_draw({"started": 1}, 0)[0])
PYAD
)" "True True True (True, None) False" \
  "  the draw: a hash of the record's session and start alone (a branch's name, project or tip never move it), about the share; no session audits wherever the share is above 0"

echo "== covers --road yard: a gated path is /finish's on the yard road, whoever built it (overhead-roi S8)"
mkdir -p "$T/cv/.claude"; printf '{"autofinish_exclude": ["b.py"]}\n' > "$T/cv/.claude/workflow.json"   # the main checkout's, as sync.py writes it
out=$(yd); check "$?" "1" "a Claude loop that changes an autofinish_exclude path: not covered on the yard"
has "$out" "a change on a gated path (b.py" "  naming the path"
out=$(fin); check "$?" "0" "  /finish's read is unchanged: covered, and its own gates judge the path"
printf '{"autofinish_exclude": "b.py"}\n' > "$T/cv/.claude/workflow.json"
out=$(yd); check "$?" "1" "  a non-list autofinish_exclude: the yard lands nothing it cannot judge"
has "$out" "does not read: the yard lands nothing it cannot judge" "    saying why (reaches gated_paths past in_place)"
rm -rf "$T/cv/.claude"
out=$(yd); check "$?" "0" "  no list: the yard's again"
echo "== covers --road yard: quoted names, case folding, primary review_xhigh, workflow/ci paths, lane warnings, builder-oversight (overhead-roi-s8-left 1-4)"
git init -q -b main "$T/yg"; printf 'a = 1\n' > "$T/yg/a.py"
git -C "$T/yg" add a.py; git -C "$T/yg" commit -q -m init
YG="$T/wt-yg"; YGB=claude/laptop/2026-12-07-yg; git -C "$T/yg" worktree add -q -b "$YGB" "$YG" main
yg_n=0
yg_clean() {
  yg_n=$((yg_n+1))
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "yg", "branch": sys.argv[1], "phase": "build", "head": sys.argv[2]}))' \
    "$YGB" "$(git -C "$YG" rev-parse HEAD)" >> "$REVIEW_GATE_LOG"
  CLAUDE_CODE_SESSION_ID="yg$yg_n" "$B/build-review" round "$YG" --found 0 --fixed 0 --check green >/dev/null
  CLAUDE_CODE_SESSION_ID="yg$yg_n" "$B/build-review" end "$YG" --outcome clean >/dev/null; }
yg_yd() { (unset BUILD_REVIEW_GATE; CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$YG" --base main --road yard "$@" 2>&1); }
mkdir -p "$YG/gate"; printf 'q = 1\n' > "$YG/gate/a\"b.py"
git -C "$YG" add gate; git -C "$YG" commit -q -m "quoted path"
yg_clean
mkdir -p "$T/yg/.claude"; printf '{"autofinish_exclude": ["gate/"]}\n' > "$T/yg/.claude/workflow.json"
out=$(yg_yd); check "$?" "1" "  a C-quoted path under autofinish_exclude: not covered on the yard (listed with -z)"
has "$out" 'a"b.py' "    naming the quoted path"
git -C "$YG" reset -q --hard main
mkdir -p "$YG/Gate"; printf 'c = 1\n' > "$YG/Gate/x.py"
git -C "$YG" add Gate; git -C "$YG" commit -q -m "case path"
yg_clean
out=$(yg_yd); check "$?" "1" "  a mixed-case path under primary autofinish_exclude: not covered on the yard (case folded)"
has "$out" "Gate/x.py" "    naming the mixed-case path"
git -C "$YG" reset -q --hard main
printf 'b = 1\nb = 2\n' > "$YG/b.py"; git -C "$YG" add b.py; git -C "$YG" commit -q -m "plain code"
yg_clean
printf '{"review_xhigh": ["b.py"]}\n' > "$T/yg/.claude/workflow.json"
out=$(yg_yd); check "$?" "1" "  review_xhigh in the primary checkout's workflow.json: not covered on the yard"
has "$out" "a change on a gated path (b.py" "    naming the path"
rm -rf "$T/yg/.claude"
for gp in .claude/workflow.json .github/workflows/ci.yml .github/ci/share.sh; do
  git -C "$YG" reset -q --hard main
  mkdir -p "$YG/$(dirname "$gp")"; printf 'x\n' > "$YG/$gp"
  git -C "$YG" add "$gp"; git -C "$YG" commit -q -m "touch $gp"
  yg_clean
  out=$(yg_yd); check "$?" "1" "  $gp with no repo autofinish_exclude: not covered on the yard (brief_held paths)"
  has "$out" "a change on a gated path ($gp" "    naming $gp"
done
git -C "$YG" reset -q --hard main
mkdir -p "$YG/.github"; ln -s target "$YG/.github/workflows"
git -C "$YG" add .github/workflows; git -C "$YG" commit -q -m "symlink workflows"
yg_clean
out=$(yg_yd); check "$?" "1" "  a symlink replacing .github/workflows (no trailing slash): not covered on the yard"
has "$out" "a change on a gated path (.github/workflows" "    naming .github/workflows"
git -C "$YG" reset -q --hard main
seq 1 110 | sed 's/^/x = /' > "$YG/big.py"; git -C "$YG" add big.py; git -C "$YG" commit -q -m "over 100 lines"
yg_clean
mkdir -p "$T/yg/.claude"; printf '{"review_xhigh": ["big.py"]}\n' > "$T/yg/.claude/workflow.json"
out=$(yg_yd); check "$?" "1" "  primary review_xhigh on a >100-line diff (lane returns early): still not covered on the yard"
has "$out" "a change on a gated path (big.py" "    naming big.py"
printf '{"autofinish_leaks": ["big.py"]}\n' > "$T/yg/.claude/workflow.json"
out=$(yg_yd); check "$?" "1" "  primary autofinish_leaks on a >100-line diff: not covered on the yard"
has "$out" "a change on a gated path (big.py" "    naming big.py"
printf '{"autofinish_leaks": "bad"}\n' > "$T/yg/.claude/workflow.json"
out=$(yg_yd); check "$?" "1" "  malformed primary autofinish_leaks on a >100-line diff: not covered on the yard"
has "$out" "not covered:" "    clean refusal"
rm -rf "$T/yg/.claude"
git -C "$YG" reset -q --hard main
mkdir -p "$YG/priv"; seq 1 110 | sed 's/^/x = /' > "$YG/priv/x.py"
git -C "$YG" add priv/x.py; git -C "$YG" commit -q -m "primary in_place over 100 lines"
yg_clean
mkdir -p "$T/yg/.claude"; printf '{"in_place": ["priv/"]}\n' > "$T/yg/.claude/workflow.json"
out=$(yg_yd); check "$?" "1" "  primary git-ignored in_place on a >100-line diff: not covered on the yard"
has "$out" "a change on a gated path (priv/x.py" "    naming priv/x.py"
rm -rf "$T/yg/.claude"
git init -q -b main "$T/ygi"; printf '/dreams/\n' > "$T/ygi/.gitignore"; mkdir -p "$T/ygi/.claude"
printf '{"in_place": ["dreams/"]}\n' > "$T/ygi/.claude/workflow.json"; printf 'a = 1\n' > "$T/ygi/a.py"
git -C "$T/ygi" add .gitignore .claude/workflow.json a.py; git -C "$T/ygi" commit -q -m "git-ignored in_place base"
YGI="$T/wt-ygi"; YGIB=claude/laptop/2026-12-07-ygi; git -C "$T/ygi" worktree add -q -b "$YGIB" "$YGI" main
ln -s target "$YGI/dreams"; git -C "$YGI" add -f dreams; git -C "$YGI" commit -q -m "symlink dreams"
python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "ygi", "branch": sys.argv[1], "phase": "build", "head": sys.argv[2]}))' \
  "$YGIB" "$(git -C "$YGI" rev-parse HEAD)" >> "$REVIEW_GATE_LOG"
CLAUDE_CODE_SESSION_ID=ygi1 "$B/build-review" round "$YGI" --found 0 --fixed 0 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=ygi1 "$B/build-review" end "$YGI" --outcome clean >/dev/null
out=$(unset BUILD_REVIEW_GATE; CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$YGI" --base main --road yard 2>&1)
check "$?" "1" "  symlink replacing git-ignored base in_place directory: not covered on the yard"
has "$out" "a change on a gated path (dreams" "    naming dreams"
git -C "$T/ygi" checkout -q main; printf '\xff\xfe' > "$T/ygi/.claude/workflow.json"
git -C "$T/ygi" add .claude/workflow.json; git -C "$T/ygi" commit -q -m "non-utf8 base workflow"
out=$(unset BUILD_REVIEW_GATE; CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$YGI" --base main --road yard 2>&1)
check "$?" "1" "  non-UTF-8 base workflow.json: clean refusal, no traceback"
has "$out" "not covered:" "    printing not covered:"
jout=$(unset BUILD_REVIEW_GATE; CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$YGI" --base main --road yard --json 2>/dev/null)
check "$(printf '%s' "$jout" | python3 -c 'import json, sys; print(json.load(sys.stdin)["covered"])')" "False" "    and valid JSON under --json"
git -C "$YG" reset -q --hard main
printf 'b = 1\nb = 2\n' > "$YG/b.py"; git -C "$YG" add b.py; git -C "$YG" commit -q -m "plain code again"
yg_clean
mkdir -p "$T/yg/.claude"; printf '{"review_xhigh": "b.py"}\n' > "$T/yg/.claude/workflow.json"
out=$(yg_yd); check "$?" "1" "  a non-list review_xhigh on a Claude loop: not covered on the yard"
has "$out" "not covered:" "    clean refusal"
printf '\xff\xfe' > "$T/yg/.claude/workflow.json"
out=$(yg_yd); check "$?" "1" "  non-UTF-8 primary workflow.json on a Claude loop: fails closed on the yard"
has "$out" "not covered:" "    clean refusal (no traceback in in_place)"
jout=$(unset BUILD_REVIEW_GATE; CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$YG" --base main --road yard --json 2>/dev/null)
check "$(printf '%s' "$jout" | python3 -c 'import json, sys; print(json.load(sys.stdin)["covered"])')" "False" "    valid JSON under --json"
ln -sf "$T/no-such-workflow.json" "$T/yg/.claude/workflow.json"
out=$(yg_yd); check "$?" "1" "  a dangling primary workflow link on a Claude loop: not covered on the yard"
has "$out" "not covered:" "    clean refusal"
rm -rf "$T/yg/.claude"; ln -s "$T/no-such-claude-dir" "$T/yg/.claude"
out=$(yg_yd); check "$?" "1" "  a dangling primary .claude dir link on a Claude loop: not covered on the yard"
has "$out" "not covered:" "    clean refusal"
rm -rf "$T/yg/.claude"
cat > "$T/f_gp.py" <<'PYGP'
import importlib.machinery, importlib.util, json, pathlib, sys
l = importlib.machinery.SourceFileLoader("br_gp", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("br_gp", l)); l.exec_module(m)
wt, repo = sys.argv[2], sys.argv[3]
wf = pathlib.Path(repo) / ".claude" / "workflow.json"
wf.parent.mkdir(parents=True, exist_ok=True)
wf.write_bytes(b"\xff\xfe")
non_utf8 = m.gated_paths(wt, "main", repo)
wf.write_text(json.dumps({"autofinish_exclude": ["/./hooks/"]}))
gp_norm = m.gated_paths(wt, "main", repo)
hit_norm = m.is_gated("hooks/x.py", gp_norm or ())
wf.write_text(json.dumps({"autofinish_exclude": ["/./"]}))
gp_root = m.gated_paths(wt, "main", repo)
wf.unlink(); wf.parent.rmdir()
print(non_utf8 is None, gp_norm, hit_norm, gp_root is None)
PYGP
check "$(python3 "$T/f_gp.py" "$B/build-review" "$YG" "$T/yg")" "True ('hooks/',) True True" \
  "  gated_paths(): non-UTF-8 fails closed; /./hooks/ normalizes to hooks/ and matches; /./ returns None"
GSW="$T/gate-warn"; printf '#!/bin/sh\necho '\''{"principal": null, "gated": null, "lane": {"name": "full", "warning": "lane not read (judge missing: x): full review"}}'\''\n' > "$GSW"; chmod +x "$GSW"
out=$(CLAUDE_CODE_SESSION_ID=fin BUILD_REVIEW_GATE="$GSW" "$B/build-review" covers "$YG" --base main --road yard 2>&1)
check "$?" "1" "  any plan lane warning on a Claude loop: not covered on the yard"
has "$out" "lane did not read" "    saying why"
OV="$(cfg_own wharf-runs/builder-oversight)"
printf '*:claude=0\n' > "$OV"
out=$(yg_yd); check "$?" "1" "  builder-oversight claude=0 binds the yard too: not covered"
has "$out" "claude word is 0" "    saying why"
printf '*:claude=1\n' > "$OV"
out=$(yg_yd); check "$?" "1" "  builder-oversight claude=1 on a 2-line change: not covered on the yard"
has "$out" "not under wharf-runs/builder-oversight's 1" "    saying why"
printf '*:claude=wat\n' > "$OV"
out=$(yg_yd); check "$?" "1" "  unreadable builder-oversight: not covered on the yard"
rm -f "$OV"
out=$(yg_yd); check "$?" "0" "  plain code, clean lane, default builder-oversight: covered on the yard"
cat > "$T/f10.py" <<'PY10'
import importlib.machinery, importlib.util, io, contextlib, sys
l = importlib.machinery.SourceFileLoader("br_f10", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("br_f10", l)); l.exec_module(m)
as_n, rl_n = [0], [0]
orig_as, orig_rl = m.audit_share, m.review_lane
m.audit_share = lambda: (as_n.__setitem__(0, as_n[0] + 1) or 0)
m.review_lane = lambda *a, **k: (rl_n.__setitem__(0, rl_n[0] + 1) or orig_rl(*a, **k))
cov = m.coverage(sys.argv[2], "main", road="yard")
m.audit_share, m.review_lane = orig_as, orig_rl
orig_core = m.core
m.core = lambda: None
buf = io.StringIO()
with contextlib.redirect_stderr(buf):
    fail_share = m.audit_share()
m.core = orig_core
print(cov["covered"], cov["band"], as_n[0], rl_n[0], fail_share, "core did not load" in buf.getvalue())
PY10
check "$(unset BUILD_REVIEW_GATE; CLAUDE_CODE_SESSION_ID=fin python3 "$T/f10.py" "$B/build-review" "$YG")" "True lt100 1 0 100 True" \
  "  findings 10 & 17: coverage() draws audit_share once and reads band from covers' plan (0 review_lane calls); audit_share() returns 100 on stderr when core fails to load"
cat > "$T/f10r.py" <<'PY10R'
import importlib.machinery, importlib.util, sys
l = importlib.machinery.SourceFileLoader("br_f10r", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("br_f10r", l)); l.exec_module(m)
orig = m.covering_record
reads = [0]
def later(wt):
    reads[0] += 1
    d, src = orig(wt)
    return (dict(d, session="newer") if reads[0] > 1 and d else d), src
m.covering_record = later
m.audit_draw = lambda d: (d.get("session") == "newer", 1, 50)
cov = m.coverage(sys.argv[2], "main", road="yard")
print(cov["covered"], cov["audit"]["audited"], reads[0] > 1)
PY10R
check "$(unset BUILD_REVIEW_GATE; CLAUDE_CODE_SESSION_ID=fin python3 "$T/f10r.py" "$B/build-review" "$YG")" "False True True" \
  "  S8-left review: covers draws from the record it judges, so a record changed after coverage's read is audited by its own draw"
mkdir -p "$T/cv/.claude"; printf '{"autofinish_exclude": ["tests/gate.sh"]}\n' > "$T/cv/.claude/workflow.json"
git -C "$T/cv" add .claude/workflow.json; git -C "$T/cv" commit -q -m "the gated list"; git -C "$V" rebase -q main
mkdir -p "$V/tests"; printf 'exit 0\n' > "$V/tests/gate.sh"; git -C "$V" add tests; git -C "$V" commit -q -m "a gate script"
out=$(fin); check "$?" "1" "  a tests/ file on the base's autofinish_exclude (classes.sh's kind) after the review: not covered"
git -C "$V" reset -q --hard HEAD~1
out=$(fin); check "$?" "0" "  back on the reviewed code: covered"
python3 - "$RV" 1 <<'PY2'
import json, sys
d = json.load(open(sys.argv[1])); d["rounds"][-1]["open_s1"] = int(sys.argv[2]); json.dump(d, open(sys.argv[1], "w"))
PY2
out=$(fin); check "$?" "1" "the last round left an S1 its verifier called UNVERIFIABLE: not covered, /finish reviews (verified-rounds landing review)"
has "$out" "left 1 S1 its verifier called UNVERIFIABLE" "  saying so"
python3 - "$RV" 0 <<'PY2'
import json, sys
d = json.load(open(sys.argv[1])); d["rounds"][-1]["open_s1"] = int(sys.argv[2]); json.dump(d, open(sys.argv[1], "w"))
PY2
mv "$RV" "$T/rv.json"
out=$(fin); check "$?" "0" "no record in the worktree (lost on this host): the log's newest ended line serves"
mv "$T/rv.json" "$RV"
printf '#!/bin/sh\necho "{\\"principal\\": \\"brief\\"}"\n' > "$GS"
out=$(fin); check "$?" "1" "a principal build: not covered, its top-tier review runs"
printf '#!/bin/sh\nexit 2\n' > "$GS"
out=$(fin); check "$?" "1" "  a plan that does not read: not covered"
printf '#!/bin/sh\necho '\''{"principal": null, "lane": {"name": "small", "band": "lt100", "warning": null, "inserted": 2}}'\''\n' > "$GS"
for oc in cap held died diverging; do
  python3 - "$RV" "$oc" <<'PY2'
import json, sys
d = json.load(open(sys.argv[1])); d["outcome"] = sys.argv[2]; json.dump(d, open(sys.argv[1], "w"))
PY2
  out=$(fin); check "$?" "1" "a loop that ended $oc: not covered, the finish reviews"
done
python3 - "$RV" <<'PY2'
import json, sys
d = json.load(open(sys.argv[1])); d.pop("ended"); json.dump(d, open(sys.argv[1], "w"))
PY2
out=$(fin); check "$?" "1" "a loop that never ended: not covered, and the log is not asked over it"
has "$out" "never ended" "  saying so"
mkdir -p "$V/.claude"; printf '{"checkpoint": true}\n' > "$V/.claude/workflow.json"
# a.py: an in_place path the base tracks, so `pr route` reads the vault
mkdir -p "$T/cv/.claude"; printf '{"checkpoint": true, "in_place": ["memory/", "a.py"]}\n' > "$T/cv/.claude/workflow.json"
out=$(fin); check "$?" "1" "in_place in the main checkout's workflow.json, the branch's copy without it: never covered"
has "$out" "a repo with in_place" "  saying so, before the record is read"
# a scope's knowledge home: in_place git-ignored or tracked nowhere, a plain PR repo by `pr route`, reviewed as one
# (evolve-in-place-followups, 2026-11-29: every docs-only landing there had paid the vault's full review)
cat > "$T/inplace.py" <<'PY2'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("br_in_place", sys.argv[1])
br = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(br)
print(br.in_place(sys.argv[2], sys.argv[3], "main"))
PY2
printf '{"checkpoint": true, "in_place": ["dreams/", "evolve/"]}\n' > "$T/cv/.claude/workflow.json"
check "$(python3 "$T/inplace.py" "$B/build-review" "$V" "$T/cv" 2>&1)" "False" "a knowledge home's in_place, tracked nowhere on the base: not the vault (pr route: pr)"
printf '{"checkpoint": true, "in_place": ["dreams/", "a.py"]}\n' > "$T/cv/.claude/workflow.json"
check "$(python3 "$T/inplace.py" "$B/build-review" "$V" "$T/cv" 2>&1)" "True" "  an entry the base tracks: the vault"
printf '{"checkpoint": true, "in_place": ["memory/", "a.py"]}\n' > "$T/cv/.claude/workflow.json"; rm -f "$T/inplace.py"
unset REVIEW_GATE_LOG BUILD_REVIEW_GATE

echo "== compare: a held loop reopened logs twice, counted once; S? kept"
C2="$T/cmp2"; mkdir -p "$C2"
python3 - "$C2" <<'PY2'
import json, sys
C = sys.argv[1]
with open(C + "/build-review.jsonl", "w") as f:
    for d in ({"project": "p", "branch": "h", "session": "s", "started": 1, "ended": 100, "outcome": "held",
               "rounds": [{"found": 2, "fixed": 1}]},
              {"project": "p", "branch": "h", "session": "s", "started": 1, "ended": 200, "outcome": "clean",
               "rounds": [{"found": 2, "fixed": 1}, {"found": 0, "fixed": 0}]}):
        f.write(json.dumps(d) + "\n")
with open(C + "/review-gate.jsonl", "w") as f:
    f.write(json.dumps({"ts": "1970-01-01T01:00:00+0000", "project": "p", "branch": "h", "phase": "finish",
                        "findings": {"S?": 9}}) + "\n")
PY2
BUILD_REVIEW_LOG="$C2/build-review.jsonl" "$B/build-review" compare --json > "$T/cmp2.json" 2>&1
check "$(python3 -c 'import json, sys; r = json.load(open(sys.argv[1]))[0]; print(r["rounds"], r["found"], r["fixed"], r["outcomes"], r["finish"][0]["S?"])' "$T/cmp2.json")" \
  "2 2 1 ['clean'] 9" "the last line of a (session, started) counts; a finish's unsorted S? is kept"

echo "== real is the verifier's word: a round is granted only on a confirmed finding or a red check (verified-rounds)"
export CLAUDE_CODE_SESSION_ID=vr1
W3="$T/wt-vr"; git -C "$T/repo" worktree add -q -b claude/laptop/2026-11-02-vr "$W3" main
R3="$(git -C "$W3" rev-parse --absolute-git-dir)/claude/build-review.json"
out=$(br round "$W3" --found 2 --fixed 2 --check green); check "$?" "2" "a count above 0 from the builder: refused"
has "$out" "a real finding is the verifier's word, never the builder's" "  saying whose word it is"
check "$([ -f "$R3" ] && echo yes || echo no)" "no" "  and nothing written"
out=$(br round "$W3" --found 0 --verdicts "$(vf 1)" --fixed 0); check "$?" "2" "--found and --verdicts together: refused"
out=$(br round "$W3" --fixed 0 --check green); check "$?" "2" "neither: refused, naming both roads"
has "$out" "--verdicts <the verifier's report>, or --found 0" "  saying so"
printf 'all fine, nothing to report\n' > "$T/vf-empty"
out=$(br round "$W3" --verdicts "$T/vf-empty" --fixed 0 --check green); check "$?" "2" "a verdict file with no verdict line: refused"
has "$out" "no \`verdict:\` line" "  saying so"
out=$(br round "$W3" --verdicts "$T/nofile" --fixed 0 --check green); check "$?" "2" "a verdict file that does not read: refused"
check "$([ -f "$R3" ] && echo yes || echo no)" "no" "  and still nothing written"
cat > "$T/vf-mixed" <<'VF'
a.py:10 — [S1] the lock is never released on the error path
verdict: WRONG
evidence: raise at a.py:12 skips the release; probe left the lock file behind

`b.py:3` — [S2] off by one at the cap
verdict: WRONG
evidence: n == cap passes the check; traced with cap=3, n=3
fix: >=

c.py:4 — [S2] might race under load
verdict: WRONG
fix: a lock

d.py:9 — [S3] a clearer name
verdict: WRONG
evidence: the name reads wrong

e.py:1 — [S2] the default differs from main's
verdict: OK-BUT
evidence: the brief names the new default

f.py:2 — [S1] could leak a temp file
verdict: UNVERIFIABLE
evidence: no input found that reaches it
VF
out=$(br round "$W3" --verdicts "$T/vf-mixed" --fixed 2 --check green); check "$?" "0" "a verifier's report is a round's count"
check "$(js "$R3" 'd["rounds"][0]["raised"], d["rounds"][0]["found"], d["rounds"][0]["left"]')" "(6, 2, 0)" \
  "  six raised, two real: WRONG without evidence, an [S3] head, OK-BUT and UNVERIFIABLE are not"
check "$(js "$R3" 'd["rounds"][0]["open_s1"]')" "1" "  the [S1] its verifier called UNVERIFIABLE is kept, for covers"
case "$out" in *"end it"*) echo "  FAIL a round that confirmed 2 was told to end"; fails=$((fails+1));; *) echo "  ok   a round that confirmed 2 is not told to end";; esac
git -C "$W3" commit -q --allow-empty -m fixes
out=$(br round "$W3" --verdicts "$(vf 0)" --fixed 0 --check red); check "$?" "0" "round 2, granted by round 1's real findings: all refuted, the check red"
check "$(js "$R3" 'd["rounds"][1]["raised"], d["rounds"][1]["found"]')" "(1, 0)" "  one raised, none real"
out=$(br round "$W3" --found 0 --fixed 0 --check green); check "$?" "0" "round 3, granted by round 2's red check"
out=$(br round "$W3" --found 0 --fixed 0 --check green); check "$?" "4" "a round after one that confirmed nothing with the check green: not granted (exit 4)"
has "$out" "round 3 confirmed no real finding and its check was green: no further round is granted" "  in the grant's words"
has "$out" "--outcome clean" "  naming the end it owes"
check "$(js "$R3" 'len(d["rounds"])')" "3" "  and writes nothing"
out=$(br end "$W3" --outcome clean); check "$?" "0" "  so the loop ends clean"
W4="$T/wt-vr2"; git -C "$T/repo" worktree add -q -b claude/laptop/2026-11-02-vr2 "$W4" main
br round "$W4" --verdicts "$(vf 0)" --fixed 0 --check green >/dev/null
out=$(br end "$W4" --outcome clean); check "$?" "0" "every S1 and S2 refuted in round 1, the check green: a clean end after one round"
cat > "$T/vf-shapes" <<'VF'
a.py:1 — [S2] evidence wrapped onto the next line
verdict: WRONG
evidence:
  ran f(3), got 4

b.py:2 — [S2] unlike the [S3] note, real
verdict: WRONG
evidence: x=1 gives 2

c.py:3 — [S2] a theory
verdict: WRONG
evidence: none, a theory not probed

d.py:4 — [S3] a long claim whose head
  wraps onto a second line
verdict: WRONG
evidence: x

e.py:5 — [S2] no evidence of its own
verdict: WRONG

f.py:6 — [S2] its evidence comes first
evidence: belongs to f, not e
verdict: OK-BUT
VF
W5="$T/wt-vr3"; git -C "$T/repo" worktree add -q -b claude/laptop/2026-11-02-vr3 "$W5" main
R5="$(git -C "$W5" rev-parse --absolute-git-dir)/claude/build-review.json"
br round "$W5" --verdicts "$T/vf-shapes" --fixed 2 --check green >/dev/null
check "$(js "$R5" 'd["rounds"][0]["raised"], d["rounds"][0]["found"]')" "(6, 2)" \
  "the parser: wrapped evidence and a claim naming [S3] count; 'none', a wrapped [S3] head and a borrowed evidence do not"
W6="$T/wt-vr4"; git -C "$T/repo" worktree add -q -b claude/laptop/2026-11-02-vr4 "$W6" main
CLAUDE_CODE_SESSION_ID=vr4 br round "$W6" --verdicts "$(vf 0)" --fixed 0 --left 1 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=vr4 br end "$W6" --outcome held --why "D1 open" >/dev/null
git -C "$W6" commit -q --allow-empty -m answer
out=$(CLAUDE_CODE_SESSION_ID=vr4 br round "$W6" --found 0 --fixed 0 --check green); check "$?" "0" "a held loop reopened by the answer's session: granted, though its round confirmed nothing (the D-item road)"
W7="$T/wt-vr5"; git -C "$T/repo" worktree add -q -b claude/laptop/2026-11-02-vr5 "$W7" main
CLAUDE_CODE_SESSION_ID=vr5 br round "$W7" --found 0 --fixed 0 >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=vr5 br round "$W7" --found 0 --fixed 0); check "$?" "4" "a round after one with no --check and nothing confirmed: not granted"
has "$out" "its check was not recorded" "  saying so"
printf '1\n' > "$K"
W8="$T/wt-vr6"; git -C "$T/repo" worktree add -q -b claude/laptop/2026-11-02-vr6 "$W8" main
CLAUDE_CODE_SESSION_ID=vr6 br round "$W8" --found 0 --fixed 0 --check green >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=vr6 br round "$W8" --found 0 --fixed 0 --check green); check "$?" "4" "at the cap after a clean round: told to end clean (exit 4), not cap"
printf '5\n' > "$K"
export CLAUDE_CODE_SESSION_ID=s0

echo "== rabbit holes: the branch's count and the two divergence rules (docs/rabbit-holes-2026-11-02.md S1)"
DM="$(cfg_own wharf-runs/diverge-mode)"
rm -f "$DM"
nwt() { git -C "$T/repo" worktree add -q -b "claude/laptop/${NWT_DATE:-2026-11-03}-$1" "$T/wt-$1" main
  [ "${2:-}" = bare ] || git -C "$T/wt-$1" commit -q --allow-empty -m work; printf '%s' "$T/wt-$1"; }
rec() { printf '%s' "$(git -C "$1" rev-parse --absolute-git-dir)/claude/build-review.json"; }
# the worktree's round ref, and its tip's subject and trailer
rref() { printf 'refs/build-review/%s' "$(git -C "$1" rev-parse --abbrev-ref HEAD)"; }
rsub() { git -C "$1" log -1 --format=%s "$(rref "$1")"; }
rtrl() { git -C "$1" log -1 --format=%B "$(rref "$1")" | grep '^Build-review:'; }
logn() { python3 -c 'import json, sys; print(sum(1 for l in open(sys.argv[1]) if json.loads(l).get("kind") == "diverge"))' "$BUILD_REVIEW_LOG"; }
# a round whose verifier confirmed N, in session S, at worktree W (each round's fixes count, so the next is granted)
rnd() { CLAUDE_CODE_SESSION_ID="$1" python3 "$BR_FULL" "$B/build-review" round "$2" --verdicts "$(vf "$3")" --fixed "$3" --check green "${@:4}" 2>&1; }
# the last hit's evidence in the record, in the evidence block's words (a shadow hit prints nothing: S2, log only)
dvl() { python3 - "$(dirname "$(rec "$1")")/build-review${2:+-$2}.json" <<'PYDV'
import json, sys
d = json.load(open(sys.argv[1]))
dv = [r["diverge"] for r in d["rounds"] if r.get("diverge")][-1]
for r, w in zip(dv.get("rules") or [], dv.get("why") or []):
    print("rule %s — %s" % (r, w))
print("counted from %s, %d round(s); sessions %s" % (dv["since"], dv["count_round"], ", ".join(x[:8] for x in dv["sessions"])))
print("real found per round: %s" % ", ".join(str(x) for x in dv["found"]))
PYDV
}

echo "-- the limits, as the rules read them"
check "$(br limit diverge-mode)" "shadow" "diverge-mode: shadow by default (D2-B)"
check "$(br limit wharf-runs/diverge-floor) $(br limit diverge-ratio) $(br limit diverge-lines)" "5 1.5 200" "  the floor 5, the ratio 1.5 (the suite's pin), the lines 200"
check "$(REGATTA_CONFIG="$T/no-cfg" br limit diverge-ratio) $(REGATTA_CONFIG="$T/no-cfg" br limit diverge-road) $(REGATTA_CONFIG="$T/no-cfg" br limit diverge-second) $(REGATTA_CONFIG="$T/no-cfg" br limit diverge-flat)" \
  "2.0 split any on" "  the defaults since S8: the ratio 2.0, the split road, a second trip on A or B, the flat road on (D11-B)"
for k in road:maybe second:C flat:sometimes; do printf '%s\n' "${k#*:}" > "$(cfg_own "wharf-runs/diverge-${k%%:*}")"
  out=$(br limit "diverge-${k%%:*}"); has "$out" "is none of" "  diverge-${k%%:*} ${k#*:}: refused, the default said on stderr"; done
pin_road; rm -f "$(cfg_own wharf-runs/diverge-second)" "$(cfg_own wharf-runs/diverge-flat)"
printf 'arm\n' > "$DM"; check "$(br limit diverge-mode)" "arm" "  arm, from the config key"
printf 'maybe\n' > "$DM"; out=$(br limit diverge-mode); check "$out" "$(printf 'build-review: wharf-runs/diverge-mode is neither shadow nor arm — the default, shadow\nshadow')" "  a mode it does not know: shadow, said on stderr"
rm -f "$DM"
mkdir -p "$(cfg_own live/wharf-runs)"; printf 'shadow\n' > "$DM"; printf 'arm\n' > "$(cfg_own live/wharf-runs/diverge-mode)"
check "$(br limit diverge-mode)" "arm" "  the live layer (regatta limit set) stands over the config: armed with no build"
rm -f "$DM" "$(cfg_own live/wharf-runs/diverge-mode)"
for v in -1 1.5 x; do printf '%s\n' "$v" > "$(cfg_own wharf-runs/diverge-floor)"; check "$("$B/build-review" limit diverge-floor 2>/dev/null)" "5" "  floor $v is refused: the default"; done
printf 'nan\n' > "$(cfg_own wharf-runs/diverge-ratio)"; check "$("$B/build-review" limit diverge-ratio 2>/dev/null)" "2.0" "  ratio nan is refused: the default"
rm -f "$(cfg_own wharf-runs/diverge-floor)" "$(cfg_own wharf-runs/diverge-ratio)"; pin_road
out=$(br limit nope); check "$?" "2" "  a key it does not know: exit 2"

echo "-- the round ref never touches the work branch (the landing review's altitude finding)"
WS=$(nwt staged)
printf 'x = 1\n' > "$WS/s.py"; git -C "$WS" add s.py
h0=$(git -C "$WS" rev-parse HEAD)
rnd st "$WS" 1 >/dev/null
check "$(git -C "$WS" diff --cached --name-only) $(git -C "$WS" rev-parse HEAD)" "s.py $h0" "a round: HEAD as it was, a staged file still staged"
check "$(rsub "$WS")" "Review round 1 — found 1, fixed 1, left 0, check green" "  the round's commit is on refs/build-review/<branch>"
has "$(rtrl "$WS")" "tip=$(printf '%s' "$h0" | cut -c1-12)" "  its trailer names the code the round recorded"
git -C "$WS" reset -q; rm -f "$WS/s.py"
git -C "$WS" commit -q --allow-empty -m fix; git -C "$WS" commit -q --amend --allow-empty --no-edit
check "$(git -C "$WS" log -1 --format=%s)" "fix" "  so a builder's amend acts on its own commit, never a round's"

echo "-- A, node-lands-shaped: shadow logs and runs on; armed it stops at round 3"
WA=$(nwt nodelands); RA=$(rec "$WA")
rnd nl "$WA" 9 >/dev/null; rnd nl "$WA" 8 >/dev/null
check "$(js "$RA" '[r.get("diverge") for r in d["rounds"]]')" "[None, None]" "rounds 1 and 2 (9, 8): A never judges before round 3"
n0=$(logn)
out=$(rnd nl "$WA" 7); check "$?" "0" "round 3 (7 real, the floor 5, over half of 9) in shadow: exit 0, the loop runs on"
check "$out" "build-review: round 3 of 5 recorded" "  the round's usual line, and nothing more: a shadow hit is logged only, never read by the builder (S2)"
has "$(dvl "$WA")" "rule A — round 3 of the count found 7 real, at least the floor 5 and over half of round 1's 9" "  A's evidence on the round"
has "$(dvl "$WA")" "real found per round: 9, 8, 7" "  the count it read"
check "$(js "$RA" 'd["rounds"][2]["diverge"]["mode"], d["rounds"][2]["diverge"]["rules"], d["rounds"][2]["diverge"]["found"]')" "('shadow', ['A'], [9, 8, 7])" "  recorded on the round"
check "$(( $(logn) - n0 ))" "1" "  and one kind: diverge line in the log"
check "$(tail -1 "$BUILD_REVIEW_LOG" | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["mode"], d["round"], d["rules"], "ended" in d)')" "shadow 3 ['A'] False" \
  "  holding mode, round and rules, and no ended (compare and covers never read it as a loop)"
case "$(rtrl "$WA")" in *armed=*) echo "  FAIL a shadow hit wrote armed= in its trailer"; fails=$((fails+1));; *) echo "  ok   a shadow hit writes no armed= in its trailer";; esac
out=$(rnd nl "$WA" 6); check "$?" "0" "  and in shadow the next round runs on"
WB=$(nwt nodelands-arm); RB=$(rec "$WB")
printf 'arm\n' > "$DM"
rnd na "$WB" 9 >/dev/null; rnd na "$WB" 8 >/dev/null
out=$(rnd na "$WB" 7); check "$?" "5" "the same sequence armed: round 3 exits 5"
check "$(printf '%s\n' "$out" | head -1)" "build-review: round 3 recorded (round 3 of the count, counted from the branch's first review); diverging" "  saying the round is recorded and diverging"
has "$out" "evidence (wharf-runs/diverge-mode arm):" "  the evidence block follows"
has "$out" "--outcome diverging --why 'D<n> redesign'" "  naming the end it owes"
check "$(js "$RB" 'len(d["rounds"]), d["rounds"][2]["diverge"]["mode"], "ended" in d')" "(3, 'arm', False)" "  the round recorded first, the record still open"
has "$(rtrl "$WB")" "armed=A" "  its trailer says armed=A, for every later session's read"
out=$(CLAUDE_CODE_SESSION_ID=na br round "$WB" --found 0 --fixed 0 --check green); check "$?" "5" "  one more round after the armed hit: refused, exit 5 (the landing review's P2)"
has "$out" "hit an armed rule and no answer followed" "    saying why"
check "$(js "$RB" 'len(d["rounds"])')" "3" "    and nothing recorded"
out=$(CLAUDE_CODE_SESSION_ID=na br end "$WB" --outcome clean); check "$?" "2" "  a clean end after it: refused"
has "$out" "end it diverging (build-review redesign" "    naming the item and the end it owes, never a continue it cannot take yet"
out=$(br gate "$WB" --session na); check "$?" "1" "  gate: an open record after a hit refuses a launch"
CLAUDE_CODE_SESSION_ID=na br end "$WB" --outcome diverging --why "D1 redesign" >/dev/null; check "$?" "0" "end --outcome diverging"
out=$(br gate "$WB" --session na); check "$?" "1" "  gate reads it as held: refused"
has "$out" "ended diverging: D1 redesign" "    with its why"
check "$(tail -1 "$BUILD_REVIEW_LOG" | python3 -c 'import json, sys; print(json.load(sys.stdin)["outcome"])')" "diverging" "  the log line says diverging"
out=$(CLAUDE_CODE_SESSION_ID=na br round "$WB" --found 0 --fixed 0 --check green); check "$?" "5" "  its session's next round does not reopen it past the hit: exit 5 until a continue"
check "$(js "$RB" 'd["outcome"], len(d["rounds"])')" "('diverging', 3)" "    the record as it was"

echo "-- continue: the answer that keeps building"
out=$(CLAUDE_CODE_SESSION_ID=nl br continue "$WA"); check "$?" "2" "continue on a loop that never ended diverging: refused"
has "$out" "continue answers a loop ended diverging" "  saying so"
out=$(CLAUDE_CODE_SESSION_ID=na br continue "$WB"); check "$?" "0" "continue on the diverging loop"
check "$(rtrl "$WB" | cut -d' ' -f1-2)" "Build-review: continue" "  a Build-review: continue commit on the round ref"
check "$(js "$RB" 'd["grants"], d["outcome"], d["since_round"]')" "(1, 'diverging', 3)" "  one more cap granted; the record stays ended until the next round"
out=$(CLAUDE_CODE_SESSION_ID=na br continue "$WB"); check "$?" "2" "  a second continue of the same end: refused"
out=$(rnd na "$WB" 7); check "$?" "0" "the next round reopens the record: the rules' round 1, no hit though it found 7"
has "$out" "round 4 of 8 recorded" "  with one more cap after round 3: 8 rounds in all"
check "$(js "$RB" '"ended" in d, d["reopened"], d["rounds"][3].get("diverge")')" "(False, 1, None)" "  reopened as held is"
rnd na "$WB" 6 >/dev/null
out=$(rnd na "$WB" 6); check "$?" "5" "  and A fires again at the continue's round 3 (7, 6, 6)"
has "$out" "counted from the continue at" "    counted from the continue"
has "$out" "round 6 recorded (round 3 of the count, counted from the continue at" "    naming one hit by both its numbers (this loop's round-1 review)"
WK=$(nwt contother); RK=$(rec "$WK")
for f in 9 8 7; do rnd b1 "$WK" "$f" >/dev/null; done
CLAUDE_CODE_SESSION_ID=b1 br end "$WK" --outcome diverging --why "D1 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=sk br continue "$WK"); check "$?" "0" "a continue by another session (the skipper, a fresh run)"
has "$out" "one more cap for the record's session b1" "  grants the record's session its cap (the landing review)"
out=$(rnd b1 "$WK" 6); check "$?" "0" "  so the builder the answer woke runs its next round"
has "$out" "round 4 of 8 recorded" "    with the cap raised from the continuation's round boundary"
rm -f "$DM"

echo "-- an armed hit holds every session until a continue (the landing review's P2)"
WX=$(nwt armcross)
rnd x1 "$WX" 11 >/dev/null; rnd x1 "$WX" 9 >/dev/null
printf 'arm\n' > "$DM"
out=$(rnd x2 "$WX" 7); check "$?" "5" "a second session's first round is the branch's round 3: exit 5"
has "$out" "build-review: round 3 recorded (round 3 of the count, counted from" "  saying the branch's round 3, as its commit does, and the count's"
check "$(tail -1 "$BUILD_REVIEW_LOG" | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["round"], d["branch_round"])')" "1 3" "  the diverge line carries both numbers"
out=$(CLAUDE_CODE_SESSION_ID=x2 br round "$WX" --found 0 --fixed 0 --check green); check "$?" "5" "  x2's next round, though the one before found 7: refused"
out=$(CLAUDE_CODE_SESSION_ID=x2 br end "$WX" --outcome clean); check "$?" "2" "  x2's clean end: refused"
out=$(br gate "$WX" --session x2); check "$?" "1" "  gate x2: refused"
out=$(CLAUDE_CODE_SESSION_ID=x3 br round "$WX" --found 0 --fixed 0 --check green); check "$?" "5" "  a third session's round: refused too, the hit is the branch's"
out=$(br gate "$WX" --session x3); check "$?" "1" "  gate x3, whose refused round recorded nothing: refused too (the landing review)"
has "$out" "round 3 of the branch's count since its last clean, continue or land hit an armed rule, and no answer followed" "    saying why"
out=$(CLAUDE_CODE_SESSION_ID=x3 br end "$WX" --outcome diverging --why "D1 redesign"); check "$?" "0" "  and that session may end it diverging"
rm -f "$DM"

echo "-- a diverging end wants an armed hit (the landing review: the cap lifted with no hit)"
WN=$(nwt nohit)
for i in 1 2 3 4 5; do rnd nh "$WN" 1 >/dev/null; done
out=$(rnd nh "$WN" 1); check "$?" "3" "the cap"
out=$(CLAUDE_CODE_SESSION_ID=nh br end "$WN" --outcome diverging --why x); check "$?" "2" "  end diverging with no hit: refused"
has "$out" "a loop ends diverging only after one" "  saying so"
out=$(CLAUDE_CODE_SESSION_ID=nh br continue "$WN"); check "$?" "2" "  so continue has nothing to answer: no second cap"
CLAUDE_CODE_SESSION_ID=nh br end "$WN" --outcome cap >/dev/null; check "$?" "0" "  end cap, as on main"

echo "-- the count is the branch's, across sessions (charterer-s3: three sessions before a cap)"
WC=$(nwt sessions); RC=$(rec "$WC")
rnd c1 "$WC" 11 >/dev/null; rnd c1 "$WC" 9 >/dev/null   # c1 dies before its end
out=$(rnd c2 "$WC" 7); check "$(js "$RC" 'd["session"], len(d["rounds"]), d["rounds"][0]["diverge"]["found"]')" "('c2', 1, [11, 9, 7])" \
  "a new session's first round is the branch's third: A reads 11, 9, 7"
has "$(dvl "$WC")" "sessions c1, c2" "  the evidence names both sessions"
check "$(rsub "$WC")" "Review round 3 — found 7, fixed 7, left 0, check green" "  its commit numbers the branch's round"

echo "-- a rebase keeps the count (the ref is not the branch)"
WRB=$(nwt rebase)
printf 'a = 1\n' > "$WRB/a.py"; git -C "$WRB" add a.py; git -C "$WRB" commit -q -m a
rnd rb "$WRB" 9 >/dev/null; rnd rb "$WRB" 8 >/dev/null
git -C "$T/repo" commit -q --allow-empty -m "main moves"
git -C "$WRB" rebase -q main
out=$(rnd rb "$WRB" 7); has "$(dvl "$WRB")" "real found per round: 9, 8, 7" "after a rebase onto a moved main, A still reads 9, 8, 7"
case "$out" in *unavailable*) echo "  FAIL the rebase made the count unavailable"; fails=$((fails+1));; *) echo "  ok   and the count stays available";; esac

echo "-- a two-step branch: a clean end starts the next step's count"
W2S=$(nwt twostep)
rnd t1 "$W2S" 2 >/dev/null; CLAUDE_CODE_SESSION_ID=t1 br round "$W2S" --found 0 --fixed 0 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=t1 br end "$W2S" --outcome clean >/dev/null
check "$(rtrl "$W2S" | cut -d' ' -f1-2)" "Build-review: clean" "a clean end writes Build-review: clean on the round ref"
rnd t2 "$W2S" 9 >/dev/null
out=$(rnd t2 "$W2S" 8); case "$out" in *diverging*) echo "  FAIL step 2's second round read step 1's (2, 0, 9, 8)"; fails=$((fails+1));; *) echo "  ok   step 2's second round is its count's round 2: no hit (step 1's 2, 0 not counted)";; esac
check "$(rsub "$W2S")" "Review round 2 — found 8, fixed 8, left 0, check green" "  numbered from the clean end"
out=$(rnd t2 "$W2S" 6); has "$(dvl "$W2S")" "real found per round: 9, 8, 6" "  and A fires at its round 3, on step 2's rounds alone"

echo "-- a landing's own rounds (--phase finish) count with the build's (the brief's amendment, the owner 2026-11-07)"
WF=$(nwt finish); RF=$(rec "$WF")
rnd f1 "$WF" 10 >/dev/null; rnd f1 "$WF" 9 >/dev/null
CLAUDE_CODE_SESSION_ID=f1 br end "$WF" --outcome cap >/dev/null
out=$(rnd l1 "$WF" 8 --phase finish); has "$(dvl "$WF" finish)" "real found per round: 10, 9, 8" "a finish round after the build's 10, 9 is the count's round 3: A fires on it"
check "$(js "$(dirname "$RF")/build-review-finish.json" 'd["phase"], d["rounds"][0]["source"], d["rounds"][0]["diverge"]["rules"]')" "('finish', 'finish', ['A'])" \
  "  on the landing's own record, its hit with it"
check "$(rtrl "$WF" | grep -o 'round [0-9]*\|source=[a-z]*' | tr '\n' ' ')" "round 3 source=finish " "  its commit on the round ref: the branch's round 3, source=finish"
WF2=$(nwt finish2)
rnd f2 "$WF2" 10 >/dev/null; CLAUDE_CODE_SESSION_ID=f2 br end "$WF2" --outcome held --why "D1 open" >/dev/null
rnd l2 "$WF2" 8 --phase finish >/dev/null
out=$(rnd l2 "$WF2" 9 --phase finish); has "$(dvl "$WF2" finish)" "real found per round: 10, 8, 9" "  a held build, then two landing rounds: 10, 8, 9 judged as one count"

echo "-- a round whose commit cannot be written is refused, nothing recorded: the round ref is the stop's only store (D8-D)"
WFA=$(nwt finarm)
rnd fa1 "$WFA" 9 >/dev/null; rnd fa1 "$WFA" 8 >/dev/null; CLAUDE_CODE_SESSION_ID=fa1 br end "$WFA" --outcome cap >/dev/null
printf 'arm\n' > "$DM"
LK="$(git -C "$WFA" rev-parse --path-format=absolute --git-common-dir)/refs/build-review/claude/laptop/2026-11-03-finarm.lock"
mkdir -p "$(dirname "$LK")"; : > "$LK"
out=$(rnd la "$WFA" 7 --phase finish); check "$?" "2" "a landing's round 3 of the count, armed, while the ref takes no write: refused (exit 2)"
has "$out" "the round is not recorded" "  saying so"
check "$(js "$(dirname "$(rec "$WFA")")/build-review-finish.json" 'len(d["rounds"])')" "0" "  the finish record holds no round"
out=$(br gate "$WFA" --session other); check "$?" "0" "  and no hit stands anywhere: gate lets a launch by"
rm -f "$LK"
out=$(rnd la "$WFA" 7 --phase finish); check "$?" "5" "the same round once the ref takes a write: recorded, A fires armed"
out=$(br gate "$WFA" --session other); check "$?" "1" "  gate refuses the launch, from the ref"
out=$(rnd fb "$WFA" 1); check "$?" "5" "  a fix-round build's round is refused (exit 5), as after any armed hit"
out=$(CLAUDE_CODE_SESSION_ID=fb br end "$WFA" --outcome held --why "D1 open"); check "$?" "2" "  a held end after the hit: refused, it ends diverging (S1's landing)"
CLAUDE_CODE_SESSION_ID=fb br end "$WFA" --outcome diverging --why "D1 redesign" >/dev/null
LK="$(git -C "$WFA" rev-parse --path-format=absolute --git-common-dir)/refs/build-review/claude/laptop/2026-11-03-finarm.lock"; : > "$LK"
out=$(CLAUDE_CODE_SESSION_ID=fb br continue "$WFA"); check "$?" "2" "  a continue while the ref takes no write: refused"
check "$(js "$(rec "$WFA")" 'd.get("grants", 0)')" "0" "    nothing granted"
rm -f "$LK"
out=$(CLAUDE_CODE_SESSION_ID=fb br continue "$WFA"); check "$?" "0" "  given again once it does: the answer goes above the hit"
out=$(rnd fb "$WFA" 1); check "$?" "0" "  its next round runs"
out=$(br gate "$WFA" --session other); check "$?" "0" "  gate lets a launch by"
check "$(git -C "$WFA" log --format=%B "$(rref "$WFA")" | grep -c 'armed=')" "1" "  the ref holds the one armed round, under the continue"
rm -f "$DM"

echo "-- after a continue, end's at-cap reads the raised cap (S1's merge, round 1's verifier)"
printf '3\n' > "$(cfg_own wharf-runs/build-review-rounds)"; RGL_OLD=${REVIEW_GATE_LOG-}; export REVIEW_GATE_LOG="$T/log/rg-atcap.jsonl"
WAC=$(nwt atcap); BAC=claude/laptop/2026-11-03-atcap
glac() { python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "repo", "branch": sys.argv[1], "phase": "build", "head": sys.argv[2]}))' "$BAC" "$(git -C "$WAC" rev-parse HEAD)" >> "$REVIEW_GATE_LOG"; }
printf 'arm\n' > "$DM"
for f in 9 8 7; do printf 'v = %d\n' "$f" > "$WAC/a.py"; git -C "$WAC" add a.py; git -C "$WAC" commit -q -m "r$f"; glac; rnd ac "$WAC" "$f" >/dev/null; done
CLAUDE_CODE_SESSION_ID=ac br end "$WAC" --outcome diverging --why "D1 redesign" >/dev/null; CLAUDE_CODE_SESSION_ID=ac br continue "$WAC" >/dev/null
glac; CLAUDE_CODE_SESSION_ID=ac br round "$WAC" --found 0 --fixed 0 --check green >/dev/null
printf 'v = 99\n' > "$WAC/a.py"; git -C "$WAC" commit -q -am "a fix after round 4's review"
out=$(CLAUDE_CODE_SESSION_ID=ac br end "$WAC" --outcome clean); check "$?" "2" "round 4 of a continue's 6, the code moved since its review: no clean end (the raised cap leaves rounds)"
has "$out" "run one more round" "  told a round is granted"
rm -f "$DM"; printf '5\n' > "$(cfg_own wharf-runs/build-review-rounds)"
if [ -n "$RGL_OLD" ]; then export REVIEW_GATE_LOG="$RGL_OLD"; else unset REVIEW_GATE_LOG; fi

echo "-- B: a fix round that grows the diff"
WG=$(nwt grows); RG=$(rec "$WG")
lines() { python3 -c 'import sys; print("\n".join("x%d = %d" % (i, i) for i in range(int(sys.argv[1]))))' "$1" > "$WG/$2"; git -C "$WG" add "$2"; git -C "$WG" commit -q -m "$2"; }
lines 100 a.py; mkdir -p "$WG/docs"; python3 -c 'print("d\n" * 5000)' > "$WG/docs/big.md"; git -C "$WG" add docs; git -C "$WG" commit -q -m docs
rnd g1 "$WG" 1 >/dev/null
check "$(js "$RG" 'd["rounds"][0]["added"], d["rounds"][0]["added_tip"]')" "(100, 'HEAD')" "a round records the branch's code lines added (docs/ left out), at HEAD with no gate line"
lines 150 b.py
out=$(rnd g1 "$WG" 1); check "$(js "$RG" 'd["rounds"][1].get("diverge")')" "None" "  100 to 250: 2.5x but +150, under the 200 lines: no hit"
lines 300 c.py
out=$(rnd g1 "$WG" 1); check "$(js "$RG" 'd["rounds"][2]["diverge"]["rules"]')" "['B']" "  100 to 550: 5.5x and +450: B fires (A cannot: 1 real)"
has "$(dvl "$WG")" "rule B — the branch's code lines added grew from 100 at round 1 to 550 at round 3" "  with B's evidence"
printf '0\n' > "$(cfg_own wharf-runs/diverge-lines)"
lines 400 d.py
out=$(rnd g1 "$WG" 1); check "$(js "$RG" 'd["rounds"][3].get("diverge")')" "None" "  diverge-lines 0: B off"
rm -f "$(cfg_own wharf-runs/diverge-lines)"
printf '0\n' > "$(cfg_own wharf-runs/diverge-floor)"
WZ=$(nwt flooroff); RZ=$(rec "$WZ")
for f in 9 8 7; do rnd z "$WZ" "$f" >/dev/null; done
check "$(js "$RZ" 'd["rounds"][2].get("diverge")')" "None" "  diverge-floor 0: A off"
rm -f "$(cfg_own wharf-runs/diverge-floor)"
WRV=$(nwt reviewed); RRV=$(rec "$WRV")
python3 -c 'print("\n".join("x%d = %d" % (i, i) for i in range(100)))' > "$WRV/a.py"; git -C "$WRV" add a.py; git -C "$WRV" commit -q -m a
hrv=$(git -C "$WRV" rev-parse HEAD)
python3 -c 'print("\n".join("y%d = %d" % (i, i) for i in range(300)))' > "$WRV/b.py"; git -C "$WRV" add b.py; git -C "$WRV" commit -q -m "round 1's fixes"
mkdir -p "$T/log"
python3 - "$T/log/review-gate.jsonl" "$hrv" <<'PY2'
import json, sys, time
with open(sys.argv[1], "a") as f:
    f.write(json.dumps({"phase": "build", "project": "repo", "branch": "claude/laptop/2026-11-03-reviewed", "head": sys.argv[2],
                        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - 60))}) + "\n")
PY2
rnd rv "$WRV" 1 >/dev/null
check "$(js "$RRV" 'd["rounds"][0]["added"], d["rounds"][0]["added_tip"] == sys.argv[3]' "$hrv")" "(100, True)" \
  "B reads the code the round's review read (its gate line's head), before the round's fixes (the landing review)"

echo "-- the round ref's count unavailable: the session's own"
WL=$(nwt lost); RL=$(rec "$WL")
rnd l1 "$WL" 9 >/dev/null; rnd l1 "$WL" 8 >/dev/null
git -C "$WL" update-ref -d "$(rref "$WL")"
out=$(rnd l1 "$WL" 7); has "$out" "branch count unavailable (2 of this record's round commit(s) are not on refs/build-review/" "a round ref reset under the record: said"
has "$(dvl "$WL")" "real found per round: 9, 8, 7" "  and the rules judge this session's rounds, as the cap does"
WD=$(nwt detached); git -C "$WD" checkout -q --detach
out=$(CLAUDE_CODE_SESSION_ID=dh br round "$WD" --found 0 --fixed 0 --check green)
has "$out" "branch count unavailable (a detached HEAD has no branch to count on)" "a detached HEAD: no ref to count on, said"
check "$(js "$(rec "$WD")" 'repr(d["rounds"][0]["trailer"])')" "''" "  and its trailer empty (no ref), never a failed write"

echo "-- every branch keeps a count, and none gains a commit"
WSD=$(nwt seedonly bare)
git -C "$WSD" commit -q --allow-empty -m "Seed: seedonly" -m "Seeded-By: repo/abcd1234 on h"
h0=$(git -C "$WSD" rev-parse HEAD)
CLAUDE_CODE_SESSION_ID=so br round "$WSD" --found 0 --fixed 0 --check green --note prose-only >/dev/null
CLAUDE_CODE_SESSION_ID=so br end "$WSD" --outcome clean >/dev/null; check "$?" "0" "a seed-only branch: a prose-only round and a clean end"
check "$(git -C "$WSD" rev-parse HEAD) $(rtrl "$WSD" | cut -d' ' -f1-2)" "$h0 Build-review: clean" "  its HEAD as it was (still a seed to every reader), the count on the ref"
git -C "$T/repo" checkout -q main; hm=$(git -C "$T/repo" rev-parse main)
out=$(CLAUDE_CODE_SESSION_ID=mn br round "$T/repo" --found 0 --fixed 0 --check green); check "$?" "0" "a round in the main checkout is recorded"
check "$(git -C "$T/repo" rev-parse main)" "$hm" "  and main never moves"
git -C "$T/repo" worktree add -q -b feature "$T/wt-feature" main; git -C "$T/wt-feature" commit -q --allow-empty -m work
WFT="$T/wt-feature"; hf=$(git -C "$WFT" rev-parse HEAD)
printf 'arm\n' > "$DM"
for f in 9 8; do rnd ft "$WFT" "$f" >/dev/null; done
out=$(rnd ft "$WFT" 7); check "$? $(git -C "$WFT" rev-parse HEAD)" "5 $hf" "a branch that is no claude/* one: the count on its ref, A fires armed, HEAD as it was"
CLAUDE_CODE_SESSION_ID=ft br end "$WFT" --outcome diverging --why "D1 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=ft br continue "$WFT"); check "$?" "0" "  and continue answers it there (the landing review: it could never succeed)"
rm -f "$DM"
WT1=$(nwt endtip); ht1=$(git -C "$WT1" rev-parse HEAD)
CLAUDE_CODE_SESSION_ID=et br round "$WT1" --found 0 --fixed 0 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=et br end "$WT1" --outcome clean >/dev/null
check "$(js "$(rec "$WT1")" 'd["tip"]') $(git -C "$WT1" rev-parse HEAD)" "$ht1 $ht1" "end's tip is HEAD, the reviewed code"
WAB=$(nwt armb); printf 'arm\n' > "$DM"
python3 -c 'print("\n".join("x%d = %d" % (i, i) for i in range(100)))' > "$WAB/a.py"; git -C "$WAB" add a.py; git -C "$WAB" commit -q -m a
rnd ab "$WAB" 1 >/dev/null
python3 -c 'print("\n".join("y%d = %d" % (i, i) for i in range(500)))' > "$WAB/b.py"; git -C "$WAB" add b.py; git -C "$WAB" commit -q -m b
out=$(CLAUDE_CODE_SESSION_ID=ab br round "$WAB" --found 0 --fixed 0 --check green); check "$?" "5" "armed, B fires on a round that found nothing: exit 5"
out=$(CLAUDE_CODE_SESSION_ID=ab br end "$WAB" --outcome clean); check "$?" "2" "  a clean end after the armed hit: refused"
check "$(js "$(rec "$WAB")" '"ended" in d')" "False" "    the record stays open"
rm -f "$DM"
NB="$T/nobase"; git init -q "$NB"; git -C "$NB" commit -q --allow-empty -m init
git -C "$NB" checkout -q -b claude/laptop/2026-11-03-nobase
git -C "$NB" commit -q --allow-empty -m work; hnb=$(git -C "$NB" rev-parse HEAD)
if git -C "$NB" rev-parse -q --verify refs/heads/main >/dev/null; then git -C "$NB" branch -q -D main; fi
out=$(CLAUDE_CODE_SESSION_ID=nb br round "$NB" --found 0 --fixed 0 --check green)
check "$(git -C "$NB" rev-parse HEAD) $(js "$(rec "$NB")" 'd["rounds"][0]["added"]')" "$hnb None" "no base (no origin, no main): no B reading, HEAD as it was"
check "$(rsub "$NB")" "Review round 1 — found 0, fixed 0, left 0, check green" "  and the count still on the ref"

echo "-- origin: the ref pushed beside the branch, read back by a re-clone and another host"
O="$T/origin.git"; git init -q --bare "$O"
U="$T/up"; git clone -q "$O" "$U" 2>/dev/null; git -C "$U" commit -q --allow-empty -m init; git -C "$U" push -q origin HEAD:main
git -C "$U" checkout -q -b claude/laptop/2026-11-04-far; git -C "$U" commit -q --allow-empty -m work; git -C "$U" push -q origin claude/laptop/2026-11-04-far
rnd o1 "$U" 9 >/dev/null; out=$(rnd o1 "$U" 8)
check "$(git -C "$O" rev-parse refs/build-review/claude/laptop/2026-11-04-far)" "$(git -C "$U" rev-parse refs/build-review/claude/laptop/2026-11-04-far)" "each round's ref is pushed to origin"
U2="$T/reclone"; git clone -q "$O" "$U2" 2>/dev/null; git -C "$U2" checkout -q claude/laptop/2026-11-04-far 2>/dev/null
out=$(rnd o2 "$U2" 7); has "$(dvl "$U2")" "real found per round: 9, 8, 7" "a re-clone reads the rounds back from origin: A at round 3"
has "$(dvl "$U2")" "sessions o1, o2" "  across both sessions"
check "$(git -C "$O" rev-list --count refs/build-review/claude/laptop/2026-11-04-far)" "3" "  and pushes its own on top"
git -C "$U" remote set-url origin "$T/gone.git"
out=$(rnd o3 "$U" 1); has "$out" "origin's round ref did not read" "origin out of reach: said, this host's count"
has "$out" "the round ref was not pushed to origin" "  and its push said, never a failure"
git -C "$U" remote set-url origin "$O"
out=$(rnd o3 "$U" 1)
case "$out" in *unavailable*) echo "  FAIL two hosts that wrote apart: the count stayed unavailable"; fails=$((fails+1));; *) echo "  ok   two hosts that wrote apart: this host's round is replayed onto origin's, the count available (the landing review)";; esac
check "$(git -C "$O" rev-list --count refs/build-review/claude/laptop/2026-11-04-far) $(git -C "$U" rev-parse refs/build-review/claude/laptop/2026-11-04-far)" \
  "5 $(git -C "$O" rev-parse refs/build-review/claude/laptop/2026-11-04-far)" "  origin holds both hosts' rounds, 9, 8, 7, 1, 1, and this host's ref is origin's"
check "$(git -C "$U" log --format=%B -n 2 refs/build-review/claude/laptop/2026-11-04-far | grep -c '^Replayed-From: ')" "1" "  the replayed round names the commit it copies"
out=$(rnd o3 "$U" 1); case "$out" in *unavailable*) echo "  FAIL the record's own round read as lost after the replay"; fails=$((fails+1));; *) echo "  ok   the record's rounds still match after the replay (Replayed-From)";; esac
check "$(git -C "$U2" ls-remote "$O" 'refs/heads/*' | grep -c build-review)" "0" "  and origin holds no build-review branch: the ref is no branch"
echo "-- three landings on two hosts share one count: the ref outlives /finish's curation and a re-landing elsewhere"
LB=claude/laptop/2026-11-07-land
git -C "$U" checkout -q -b "$LB" origin/main; printf 'x = 1\n' > "$U/a.py"; git -C "$U" add a.py; git -C "$U" commit -q -m work
git -C "$U" push -q origin "$LB"
curate() { git -C "$1" reset -q --soft origin/main && git -C "$1" commit -q -m "curated: $2" && git -C "$1" push -q -f origin "$LB"; }
rnd la1 "$U" 2 --phase finish >/dev/null; rnd la1 "$U" 2 --phase finish >/dev/null
CLAUDE_CODE_SESSION_ID=la1 br end "$U" --phase finish --outcome cap >/dev/null
curate "$U" 1
HB="$T/hostb"; git clone -q "$O" "$HB" 2>/dev/null; git -C "$HB" checkout -q "$LB" 2>/dev/null
out=$(rnd lb2 "$HB" 2 --phase finish); check "$(rsub "$HB")" "Review round 3 — found 2, fixed 2, left 0, check green" \
  "landing 2, on host B after landing 1's curation on host A: the branch's round 3"
CLAUDE_CODE_SESSION_ID=lb2 br end "$HB" --phase finish --outcome cap >/dev/null
git -C "$HB" commit -q --amend -m "curated: 2"; git -C "$HB" push -q -f origin "$LB"
git -C "$U" fetch -q origin "+$LB:refs/remotes/origin/$LB"; git -C "$U" reset -q --hard "origin/$LB"
out=$(rnd la3 "$U" 6 --phase finish); has "$(dvl "$U" finish)" "real found per round: 2, 2, 2, 6" "landing 3, back on host A after host B's rewrite: round 4 of one count, and A fires"
has "$(dvl "$U" finish)" "sessions la1, la3, lb2" "  across the three landings' sessions"
check "$(git -C "$O" rev-parse "refs/build-review/$LB") $(git -C "$O" rev-list --count "refs/build-review/$LB")" "$(git -C "$U" rev-parse "refs/build-review/$LB") 6" \
  "  origin's round ref holds all four rounds and both cap ends, pushed by both hosts"
git -C "$U" checkout -q claude/laptop/2026-11-04-far
echo "-- a continue on a host that was behind goes on origin's tip (the landing review)"
printf 'arm\n' > "$DM"
git -C "$U" checkout -q -b claude/laptop/2026-11-04-cont main; git -C "$U" commit -q --allow-empty -m work; git -C "$U" push -q origin claude/laptop/2026-11-04-cont
for f in 9 8; do rnd ca "$U" "$f" >/dev/null; done
out=$(rnd ca "$U" 7); check "$?" "5" "host A hits A armed"
CLAUDE_CODE_SESSION_ID=ca br end "$U" --outcome diverging --why "D1 redesign" >/dev/null
git -C "$U2" fetch -q origin; git -C "$U2" checkout -q -b claude/laptop/2026-11-04-cont origin/claude/laptop/2026-11-04-cont
CLAUDE_CODE_SESSION_ID=cb br end "$U2" --outcome diverging --why "D1 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=cb br continue "$U2"); check "$?" "0" "host B ends diverging and continues: pushed"
out=$(CLAUDE_CODE_SESSION_ID=ca br continue "$U" 2>&1); check "$?" "0" "host A's own continue"
case "$out" in *"not pushed"*) echo "  FAIL A's continue was built on its stale tip and refused"; fails=$((fails+1));; *) echo "  ok   is built on origin's tip and pushed";; esac
check "$(git -C "$U" rev-parse refs/build-review/claude/laptop/2026-11-04-cont)" "$(git -C "$O" rev-parse refs/build-review/claude/laptop/2026-11-04-cont)" "  the two refs agree"
out=$(rnd ca "$U" 1); case "$out" in *unavailable*) echo "  FAIL A's next round read the count unavailable"; fails=$((fails+1));; *) echo "  ok   and A's next round reads the branch's count";; esac
rm -f "$DM"

echo "-- the armed stop holds across hosts whatever a host left unpushed (build-review round 2)"
printf 'arm\n' > "$DM"
git -C "$U" checkout -q -b claude/laptop/2026-11-05-stale main; git -C "$U" commit -q --allow-empty -m work; git -C "$U" push -q origin claude/laptop/2026-11-05-stale
git -C "$U2" fetch -q origin; git -C "$U2" checkout -q -b claude/laptop/2026-11-05-stale origin/claude/laptop/2026-11-05-stale
git -C "$U" remote set-url origin "$T/gone.git"
CLAUDE_CODE_SESSION_ID=s1 br round "$U" --found 0 --fixed 0 --check green >/dev/null; CLAUDE_CODE_SESSION_ID=s1 br end "$U" --outcome clean >/dev/null
for f in 9 8; do rnd s2 "$U2" "$f" >/dev/null; done
out=$(rnd s2 "$U2" 7); check "$?" "5" "host B hits A armed while host A holds an unpushed clean end"
git -C "$U" remote set-url origin "$O"
out=$(CLAUDE_CODE_SESSION_ID=s3 br round "$U" --found 0 --fixed 0 --check green); check "$?" "5" "  host A's next round: refused, its stale clean restarts nothing past B's hit"
has "$out" "copied after origin's newer rounds as no restart" "    saying so"
out=$(CLAUDE_CODE_SESSION_ID=s4 br round "$U2" --found 0 --fixed 0 --check green); check "$?" "5" "  and host B's next round still refused after A's replay reached origin"
out=$(br gate "$U2" --session s9); check "$?" "1" "  gate on B: refused"
git -C "$U" checkout -q -b claude/laptop/2026-11-05-ahead main; git -C "$U" commit -q --allow-empty -m work; git -C "$U" push -q origin claude/laptop/2026-11-05-ahead
git -C "$U2" fetch -q origin; git -C "$U2" checkout -q -b claude/laptop/2026-11-05-ahead origin/claude/laptop/2026-11-05-ahead
for f in 9 8; do rnd h1 "$U" "$f" >/dev/null; done
git -C "$U" remote set-url origin "$T/gone.git"
out=$(rnd h1 "$U" 7); check "$?" "5" "a host hits A armed while its push fails"
git -C "$U" remote set-url origin "$O"
CLAUDE_CODE_SESSION_ID=h1 br end "$U" --outcome diverging --why "D1 redesign" >/dev/null
check "$(git -C "$O" rev-parse refs/build-review/claude/laptop/2026-11-05-ahead)" "$(git -C "$U" rev-parse refs/build-review/claude/laptop/2026-11-05-ahead)" \
  "  its end's sync pushes the armed round, a stopped loop writing nothing more"
out=$(rnd h2 "$U2" 1); check "$?" "5" "  so another host's round is refused"
git -C "$U" checkout -q -b claude/laptop/2026-11-05-unavail main; git -C "$U" commit -q --allow-empty -m work; git -C "$U" push -q origin claude/laptop/2026-11-05-unavail
git -C "$U2" fetch -q origin; git -C "$U2" checkout -q -b claude/laptop/2026-11-05-unavail origin/claude/laptop/2026-11-05-unavail
LK="$(git -C "$U2" rev-parse --path-format=absolute --git-common-dir)/refs/build-review/claude/laptop/2026-11-05-unavail.lock"; mkdir -p "$(dirname "$LK")"; : > "$LK"
out=$(rnd ua "$U2" 1); check "$?" "2" "a round whose commit fails (a lock on the ref): refused"; rm -f "$LK"
check "$(js "$(rec "$U2")" 'len(d["rounds"])')" "0" "  nothing recorded (D8-D)"
for f in 11 9; do rnd ub "$U" "$f" >/dev/null; done
out=$(rnd ub "$U" 7); check "$?" "5" "  another host hits A armed"
out=$(CLAUDE_CODE_SESSION_ID=ua br round "$U2" --found 0 --fixed 0 --check green); check "$?" "5" "  the first session's round, refused before: the ref's stop holds it"
out=$(CLAUDE_CODE_SESSION_ID=ua br end "$U2" --outcome clean); check "$?" "2" "  and so is its clean end"
out=$(br covers "$WX"); check "$?" "1" "covers never vouches past the branch's armed stop"
has "$out" "round 3 of the branch's count since its last clean, continue or land hit an armed rule, and no answer followed" "  saying so, from the round ref"
rm -f "$DM"

echo "-- a host's unpushed reset is held back only behind an armed hit (build-review round 3)"
printf 'arm\n' > "$DM"
nb2() { git -C "$U" checkout -q -b "claude/laptop/2026-11-05-$1" main; git -C "$U" commit -q --allow-empty -m work; git -C "$U" push -q origin "claude/laptop/2026-11-05-$1"
  git -C "$U2" fetch -q origin; git -C "$U2" checkout -q -b "claude/laptop/2026-11-05-$1" "origin/claude/laptop/2026-11-05-$1"; }
nb2 twostepx
git -C "$U" config remote.origin.pushurl "$T/gone.git"
for f in 9 8; do rnd q1 "$U" "$f" >/dev/null; done
CLAUDE_CODE_SESSION_ID=q1 br round "$U" --found 0 --fixed 0 --check green >/dev/null; CLAUDE_CODE_SESSION_ID=q1 br end "$U" --outcome clean >/dev/null
rnd q2 "$U2" 6 >/dev/null; CLAUDE_CODE_SESSION_ID=q2 br round "$U2" --found 0 --fixed 0 --check green >/dev/null; CLAUDE_CODE_SESSION_ID=q2 br end "$U2" --outcome clean >/dev/null
out=$(rnd q3 "$U" 6); check "$?" "0" "a host's unpushed clean end, with no armed hit on origin: copied as it is, the next step's first round no hit"
case "$out" in *"no restart"*) echo "  FAIL the clean was held back with no armed hit to hold"; fails=$((fails+1));; *) echo "  ok   and nothing held back";; esac
git -C "$U" config --unset remote.origin.pushurl
nb2 contx
git -C "$U" config remote.origin.pushurl "$T/gone.git"
for f in 9 8; do rnd w1 "$U" "$f" >/dev/null; done
out=$(rnd w1 "$U" 7); check "$?" "5" "a host hits A armed, unpushed"
CLAUDE_CODE_SESSION_ID=w1 br end "$U" --outcome diverging --why "D1 redesign" >/dev/null; CLAUDE_CODE_SESSION_ID=w1 br continue "$U" >/dev/null 2>&1
for f in 3 2; do rnd w2 "$U2" "$f" >/dev/null; done
git -C "$U" config --unset remote.origin.pushurl
out=$(rnd w1 "$U" 1); check "$?" "0" "  its own continue, replayed after another host's unarmed rounds, still answers its hit"
echo "-- a second delivery of a continue never lifts another host's newer hit (this loop's round-1 review)"
nb2 contagain
for f in 9 8 7; do rnd ga "$U" "$f" >/dev/null; done
CLAUDE_CODE_SESSION_ID=ga br end "$U" --outcome diverging --why "D1 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=sk br continue "$U"); check "$?" "0" "host A's diverging end continued"
for f in 9 8; do rnd gb "$U2" "$f" >/dev/null; done
out=$(rnd gb "$U2" 7); check "$?" "5" "  host B, counting from that continue, hits A armed again"
CLAUDE_CODE_SESSION_ID=gb br end "$U2" --outcome diverging --why "D2 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=sk br continue "$U"); check "$?" "2" "  the same continue delivered again on A: refused, the ref holds it"
has "$out" "answered already" "    saying so"
out=$(CLAUDE_CODE_SESSION_ID=gc br round "$U2" --found 0 --fixed 0 --check green); check "$?" "5" "  so B's hit, D2 unanswered, still stops a fresh round"
out=$(br gate "$U2" --session other); check "$?" "1" "  and gate"
echo "-- a continue of one hit by a second record never lifts a newer hit (this loop's round-2 review)"
nb2 twohit
for f in 9 8 7; do rnd ta "$U" "$f" >/dev/null; done
CLAUDE_CODE_SESSION_ID=ta br end "$U" --outcome diverging --why "D1 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=tb br round "$U2" --found 0 --fixed 0 --check green); check "$?" "5" "host B's round meets host A's hit"
CLAUDE_CODE_SESSION_ID=tb br end "$U2" --outcome diverging --why "D2 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=sk br continue "$U2"); check "$?" "0" "  B's record continued (the answer to D2)"
for f in 9 8; do rnd tb "$U2" "$f" >/dev/null; done
out=$(rnd tb "$U2" 7); check "$?" "5" "  B's builder hits a new armed hit"
CLAUDE_CODE_SESSION_ID=tb br end "$U2" --outcome diverging --why "D3 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=sk br continue "$U"); check "$?" "0" "  A's record continued (the answer to D1): granted"
has "$out" "answered already at" "    with no second continue written"
out=$(br gate "$U2" --session fresh); check "$?" "1" "  so B's new hit, D3 unanswered, still holds gate"
out=$(CLAUDE_CODE_SESSION_ID=fresh br round "$U2" --found 0 --fixed 0 --check green); check "$?" "5" "  and a fresh round"
echo "-- a second delivery where the ref does not read is refused (this loop's round-2 review)"
nb2 lockagain
for f in 9 8 7; do rnd la "$U" "$f" >/dev/null; done
CLAUDE_CODE_SESSION_ID=la br end "$U" --outcome diverging --why "D1 redesign" >/dev/null
CLAUDE_CODE_SESSION_ID=sk br continue "$U" >/dev/null 2>&1
rnd lb "$U2" 1 >/dev/null
LK="$(git -C "$U" rev-parse --path-format=absolute --git-common-dir)/refs/build-review/claude/laptop/2026-11-05-lockagain.lock"; : > "$LK"
out=$(CLAUDE_CODE_SESSION_ID=sk br continue "$U"); check "$?" "2" "a continue delivered again while this host's ref will not move: refused"
has "$out" "answered already" "  one answer per end, whatever the ref"
rm -f "$LK"
check "$(js "$(git -C "$U" rev-parse --absolute-git-dir)/claude/build-review.json" 'bool(d["continue_trailer"])')" "True" "  the record's continue kept"
echo "-- a continue or an armed round whose commit fails is refused, nothing recorded, and taken once the ref writes (D8-D)"
WCF=$(nwt contfail)
for f in 9 8 7; do rnd cf "$WCF" "$f" >/dev/null; done
CLAUDE_CODE_SESSION_ID=cf br end "$WCF" --outcome diverging --why "D1 redesign" >/dev/null
LK="$(git -C "$WCF" rev-parse --path-format=absolute --git-common-dir)/refs/build-review/claude/laptop/2026-11-03-contfail.lock"; : > "$LK"
out=$(CLAUDE_CODE_SESSION_ID=cf br continue "$WCF"); check "$?" "2" "a continue while the ref is locked: refused"
has "$out" "nothing recorded" "  saying so"
out=$(rnd fr "$WCF" 1); check "$?" "5" "  a fresh run's round: still held by the hit"
rm -f "$LK"
out=$(CLAUDE_CODE_SESSION_ID=cf br continue "$WCF"); check "$?" "0" "  the continue given again once the ref writes"
out=$(rnd fr "$WCF" 1); check "$?" "0" "  the fresh run's round is counted from it"
check "$(git -C "$WCF" log --format=%B "$(rref "$WCF")" | grep -c '^Build-review: continue')" "1" "  the ref holds the owner's answer, once"
out=$(br gate "$WCF" --session other); check "$?" "0" "  and gate reads the hit answered"
WAU=$(nwt armunwritten)
rnd au "$WAU" 9 >/dev/null; rnd au "$WAU" 8 >/dev/null
LK="$(git -C "$WAU" rev-parse --path-format=absolute --git-common-dir)/refs/build-review/claude/laptop/2026-11-03-armunwritten.lock"; : > "$LK"
out=$(rnd au "$WAU" 7); check "$?" "2" "an armed round whose commit fails: refused, never a hit held in the record alone"
check "$(js "$(rec "$WAU")" 'len(d["rounds"])')" "2" "  the record as it was"
out=$(CLAUDE_CODE_SESSION_ID=au br end "$WAU" --outcome clean); check "$?" "2" "  a clean end in the meantime: refused (its last round found 8)"
rm -f "$LK"
out=$(rnd au "$WAU" 7); check "$?" "5" "  the round again once the ref writes: the hit, on the ref"
out=$(br gate "$WAU" --session x); check "$?" "1" "  so gate holds every session"
WGU=$(nwt gateunread)
rnd gu "$WGU" 1 >/dev/null
git -C "$WGU" update-ref "$(rref "$WGU")" "$(git -C "$WGU" mktree </dev/null)" 2>/dev/null || printf '%s\n' "$(git -C "$WGU" mktree </dev/null)" > "$(git -C "$WGU" rev-parse --path-format=absolute --git-common-dir)/$(rref "$WGU")"
out=$(br gate "$WGU" --session other); check "$?" "1" "a round ref that does not read (a tree, no commit): gate refuses (S1's landing: read as no hit)"
has "$out" "does not read" "  saying why"
out=$(br covers "$WGU"); check "$?" "1" "  and covers will not vouch"
git -C "$WGU" update-ref -d "$(rref "$WGU")"
rm -f "$DM"

echo "-- the question's road: redesign writes the Redesign? item, the three answers act on it (rabbit-holes S2)"
printf 'arm\n' > "$DM"
# a worktree whose brief names its step's doc, the doc with one item already (D1), the hit armed at round 3
qwt() { W=$(nwt "$1"); mkdir -p "$W/docs/handoff"
  printf '# plan\n\n- **D1 — an old one**\n  - A — x\n  - B — y\n\n  Reversible: yes\n\n  ➤ Recommended: A\n\n  ➤ Answer:\n  A\n\n## Open feedback\n' > "$W/docs/plan.md"
  printf '# brief\nSteps: S2 of docs/plan.md\n' > "$W/docs/handoff/2026-11-03-$1.md"
  git -C "$W" add docs; git -C "$W" commit -q -m docs
  for f in 9 8; do rnd "q$1" "$W" "$f" >/dev/null; done; rnd "q$1" "$W" 7 >/dev/null; printf '%s' "$W"; }
# the owner's answer to D2, committed as an owner's commit (no agent trailer)
ans() { python3 - "$1/docs/plan.md" "$2" <<'PYA'
import sys
p, a = sys.argv[1], sys.argv[2]
t = open(p).read()
i = t.index("- **D2")
j = t.index("➤ Answer:", i) + len("➤ Answer:")
open(p, "w").write(t[:j] + "\n  " + a + t[j:])
PYA
git -C "$1" commit -q -am "answer"; }
# keel-letter-condition: intake's judged line under item $2 of doc $1, whose answer is the owner's `B - <words>`, written by
# keel's own mark_nopicks on a judge's yes and committed as a session's checkpoint commits it (an agent's trailer)
judged() { python3 - "$B/../../keel/bin/keel" "$1" "$2" <<'PYJ'
import sys
from importlib.machinery import SourceFileLoader
k = SourceFileLoader("k", sys.argv[1]).load_module()
p, d = sys.argv[2], sys.argv[3]
t = open(p).read()
st = k.condition_state(next(x for x in k.parse(t)[1] if x["id"] == d))
open(p, "w").write(k.mark_nopicks(t, {d}, judged={"verdicts": {st[2]: True}})[0])   # a judge's yes, as an intake hands it
PYJ
git -C "$(dirname "$1")" commit -q -am "Checkpoint: the answer taken in" -m "Co-Authored-By: Claude Opus 5.5"; }
WQ=$(qwt qsplit)
out=$(CLAUDE_CODE_SESSION_ID=qqsplit "$B/build-review" redesign "$WQ" 2>/dev/null); check "$? $out" "0 D2 docs/plan.md" "redesign after an armed hit: the next free id in the doc the brief's Steps: line names"
check "$(git -C "$WQ" status --porcelain) $(git -C "$WQ" log -1 --format=%s)" " Docs: Redesign? D2 — 2026-11-03-qsplit's review loop is diverging" "  committed, that file alone"
has "$(git -C "$WQ" log -1 --format=%B)" "Stood-By: build-review redesign, claude session qqsplit" "  under an agent trailer, so keel never reads it as the owner's"
check "$(git -C "$WQ" log -1 --format=%B | python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; k = L("k", sys.argv[1]).load_module(); print(k.owners_commit(sys.stdin.read()))' "$B/../../keel/bin/keel" 2>/dev/null)" "False" "    which keel's owners_commit reads as no owner's"
txt=$(cat "$WQ/docs/plan.md")
has "$txt" "- **D2 — Redesign? 2026-11-03-qsplit at $(git -C "$WQ" rev-parse --short=9 "$(rref "$WQ")"): the build's review loop is not converging**" "  the item's head, naming the branch's topic and its hit"
has "$txt" "rule A — round 3 of the count found 7 real" "  the evidence block's rule"
has "$txt" "Real findings per round: 9, 8, 7" "  the count it read, from the round ref"
for o in "A — split and redo" "B — continue one more cap" "C — land as is" "Reversible: no"; do has "$txt" "$o" "  $o"; done
check "$(printf '%s' "${txt#*'### Redesign?'}" | grep -c 'Recommended')" "0" "  and no Recommended line (D1-A: the owner's, held under dnd and yolo)"
check "$(printf '%s' "$txt" | tail -1)" "## Open feedback" "  written before the doc's Open feedback"
check "$(python3 "$B/../../keel/bin/keel" status "$WQ/docs/plan.md" --json 2>/dev/null | python3 -c 'import json,sys; print("ok")' 2>&1)" "ok" "  a doc keel still reads"
out=$(CLAUDE_CODE_SESSION_ID=qqsplit "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D2 docs/plan.md" "redesign again before an answer: the same item, no second one"
CLAUDE_CODE_SESSION_ID=qqsplit br end "$WQ" --outcome diverging --why "D2 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=w br answer "$WQ" docs/plan.md D2); check "$?" "2" "answer before the owner answered: refused"
has "$out" "unanswered" "  saying so"
ans "$WQ" "A"
out=$(CLAUDE_CODE_SESSION_ID=w br answer "$WQ" docs/plan.md D2); check "$?" "0" "split and redo"
has "$out" "pickup seed" "  hands the redesign to pickup seed"
out=$(br gate "$WQ" --session w); check "$?" "1" "  and the branch stays held: no launch"
out=$(CLAUDE_CODE_SESSION_ID=w br round "$WQ" --found 0 --fixed 0 --check green); check "$?" "5" "  nor a round"
WQ=$(qwt qcont)
CLAUDE_CODE_SESSION_ID=qqcont "$B/build-review" redesign "$WQ" >/dev/null 2>&1; CLAUDE_CODE_SESSION_ID=qqcont br end "$WQ" --outcome diverging --why "D2 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br continue "$WQ"); check "$?" "2" "continue by an unattended caller with no proof: refused (S1's landing)"
has "$out" "--answer <doc> D<n>" "  naming the proof it wants"
ans "$WQ" "C"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br continue "$WQ" --answer docs/plan.md D2); check "$?" "2" "  with an answer that picks land as is: refused"
printf '\n' >> "$WQ/docs/plan.md"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "  an answer read from an uncommitted doc: refused"
git -C "$WQ" checkout -q -- docs/plan.md
python3 - "$WQ/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); i = t.index("- **D2"); j = t.index("➤ Answer:", i) + len("➤ Answer:")
open(p, "w").write(t[:j] + "\n  B" + t[j:].split("\n", 2)[2])
PYA
git -C "$WQ" commit -q -am "answer B"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "0" "the owner's B, by the woken run (unattended): continue"
has "$out" "continue recorded" "  the continue written"
check "$(rtrl "$WQ" | cut -d' ' -f1-2)" "Build-review: continue" "  on the round ref"
out=$(rnd qqcont "$WQ" 7); check "$?" "0" "  the record reopened: its next round runs, the rules' round 1"
out=$(CLAUDE_CODE_SESSION_ID=w br answer "$WQ" docs/plan.md D2); check "$?" "3" "  the same answer again: no question stands (exit 3)"
WQ=$(qwt qland)
CLAUDE_CODE_SESSION_ID=qqland "$B/build-review" redesign "$WQ" >/dev/null 2>&1; CLAUDE_CODE_SESSION_ID=qqland br end "$WQ" --outcome diverging --why "D2 redesign" >/dev/null
ans "$WQ" "C — land as is"
out=$(CLAUDE_CODE_SESSION_ID=qqland REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "0" "land as is"
has "$out" "mark the brief's steps done and end on the hand-over line" "  saying what the run does next"
check "$(rtrl "$WQ" | cut -d' ' -f1-2)" "Build-review: land" "  a land on the round ref"
out=$(br gate "$WQ" --session qqland); check "$?" "0" "  so gate lets the hand-over's launch by, the record's own session too"
out=$(br covers "$WQ"); check "$?" "1" "  while covers never vouches: /finish reviews it"
out=$(CLAUDE_CODE_SESSION_ID=nx br round "$WQ" --found 0 --fixed 0 --check green 2>&1); check "$(rsub "$WQ")" "Review round 1 — found 0, fixed 0, left 0, check green" "  and a next step's round counts from the land"
WQ=$(qwt qnone)
CLAUDE_CODE_SESSION_ID=qqnone "$B/build-review" redesign "$WQ" >/dev/null 2>&1; CLAUDE_CODE_SESSION_ID=qqnone br end "$WQ" --outcome diverging --why "D2 redesign" >/dev/null
ans "$WQ" "not sure, maybe B or C"
out=$(CLAUDE_CODE_SESSION_ID=w br answer "$WQ" docs/plan.md D2); check "$?" "2" "an answer that picks no option: refused"
has "$out" "picks no listed option" "  the owner answers again"
WQ=$(qwt qcond)
CLAUDE_CODE_SESSION_ID=qqcond "$B/build-review" redesign "$WQ" >/dev/null 2>&1; CLAUDE_CODE_SESSION_ID=qqcond br end "$WQ" --outcome diverging --why "D2 redesign" >/dev/null
ans "$WQ" "B - once the notes are out"
out=$(CLAUDE_CODE_SESSION_ID=w br answer "$WQ" docs/plan.md D2); check "$?" "2" "the owner's letter and a condition, unjudged: no listed option yet"
judged "$WQ/docs/plan.md" D2
out=$(CLAUDE_CODE_SESSION_ID=w br answer "$WQ" docs/plan.md D2); check "$?" "0" "  under intake's judged line it reads B (keel-letter-condition): continue"
has "$out" "continue recorded" "  the continue written"
WQ=$(nwt qnohit)
out=$(CLAUDE_CODE_SESSION_ID=x br redesign "$WQ" --doc docs/x.md); check "$?" "2" "redesign with no armed hit: refused"
rm -f "$DM"

echo "-- the answer is read from the round ref and the doc, on any host and after either phase (S2's review round 1)"
printf 'arm\n' > "$DM"
WQ=$(qwt qold)
CLAUDE_CODE_SESSION_ID=qqold "$B/build-review" redesign "$WQ" >/dev/null 2>&1; CLAUDE_CODE_SESSION_ID=qqold br end "$WQ" --outcome diverging --why "D2 redesign" >/dev/null
ans "$WQ" "B"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ"); check "$?" "0" "answer with no DOC or Dn: the open hit's item, found in the brief's doc"
for f in 9 8; do rnd qqold "$WQ" "$f" >/dev/null; done; out=$(rnd qqold "$WQ" 7); check "$?" "5" "  a new hit after the continue"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br continue "$WQ" --answer docs/plan.md D2); check "$?" "2" "  the old, answered item is no proof for the new hit"
has "$out" "is not the Redesign? item of the open hit" "    saying so"
out=$(CLAUDE_CODE_SESSION_ID=qqold "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D3 docs/plan.md" "  redesign writes the new hit's own item"
out=$(CLAUDE_CODE_SESSION_ID=qqold "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D3 docs/plan.md" "  and names it again, unanswered, never a second"
check "$(br hit "$WQ" >/dev/null 2>&1; echo $?) $(br hit "$T/repo" >/dev/null 2>&1; echo $?)" "0 3" "hit: exit 0 while a hit stands, 3 where none does (never 1, an error's)"
out=$(br stands "$T/repo" claude/laptop/2026-11-03-qold); check "$?" "0" "stands: a Redesign? hit read from the main checkout, no worktree of the branch (ask's resume: no coin)"
has "$out" "a Redesign? question stands on claude/laptop/2026-11-03-qold" "  naming it"
# a landing's own loop asked it; the answer's run is a build in a fresh session
WQ=$(nwt qfin); mkdir -p "$WQ/docs/handoff"
printf '# plan\n\n## Open feedback\n' > "$WQ/docs/plan.md"; printf 'Steps: S2 of docs/plan.md\n' > "$WQ/docs/handoff/2026-11-03-qfin.md"
git -C "$WQ" add docs; git -C "$WQ" commit -q -m docs
rnd qf "$WQ" 10 >/dev/null; rnd qf "$WQ" 9 >/dev/null; CLAUDE_CODE_SESSION_ID=qf br end "$WQ" --outcome cap >/dev/null
out=$(rnd ql "$WQ" 8 --phase finish); check "$?" "5" "a landing's round hits A armed"
out=$(CLAUDE_CODE_SESSION_ID=ql "$B/build-review" redesign "$WQ" --phase finish 2>/dev/null); check "$out" "D1 docs/plan.md" "  its item"
CLAUDE_CODE_SESSION_ID=ql br end "$WQ" --phase finish --outcome diverging --why "D1 redesign" >/dev/null
python3 - "$WQ/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); j = t.index("➤ Answer:") + len("➤ Answer:")
open(p, "w").write(t[:j] + "\n  C" + t[j:])
PYA
git -C "$WQ" commit -q -am "answer C"
out=$(CLAUDE_CODE_SESSION_ID=nb REGATTA_UNATTENDED=dispatch br answer "$WQ"); check "$?" "0" "  a build session acts on the answer to the landing's question: land as is"
check "$(js "$(dirname "$(rec "$WQ")")/build-review-finish.json" 'd["answered"]')" "land" "  the landing's record stamped"
out=$(br gate "$WQ" --session ql); check "$?" "0" "  and gate lets the hand-over's launch by"
# another host: a fresh clone, no record at all
nb2 qhost
mkdir -p "$U/docs/handoff"; printf '# plan\n\n## Open feedback\n' > "$U/docs/plan.md"; printf 'Steps: S2 of docs/plan.md\n' > "$U/docs/handoff/2026-11-05-qhost.md"
git -C "$U" add docs; git -C "$U" commit -q -m docs
for f in 9 8; do rnd qa "$U" "$f" >/dev/null; done; out=$(rnd qa "$U" 7); check "$?" "5" "host A hits A armed"
CLAUDE_CODE_SESSION_ID=qa "$B/build-review" redesign "$U" >/dev/null 2>&1; CLAUDE_CODE_SESSION_ID=qa br end "$U" --outcome diverging --why "D1 redesign" >/dev/null
python3 - "$U/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); j = t.index("➤ Answer:") + len("➤ Answer:")
open(p, "w").write(t[:j] + "\n  B" + t[j:])
PYA
git -C "$U" commit -q -am "answer B"; git -C "$U" push -q origin claude/laptop/2026-11-05-qhost
git -C "$U2" fetch -q origin; git -C "$U2" reset -q --hard origin/claude/laptop/2026-11-05-qhost
check "$(js "$(rec "$U2")" 'd["branch"]')" "claude/laptop/2026-11-05-lockagain" "  host B, a fresh run, holds no record of this branch"
out=$(CLAUDE_CODE_SESSION_ID=qb REGATTA_UNATTENDED=dispatch br answer "$U2"); check "$?" "0" "  and acts on the owner's continue from the ref and the doc"
out=$(rnd qb "$U2" 7); check "$?" "0" "  its next round runs, counted from the continue"
rm -f "$DM"

echo "-- who may answer a Redesign? item: the owner's commit or a skipper's relay of it, never a builder's (rabbit-holes S7)"
printf 'arm\n' > "$DM"
# a worktree asked D2 (its item written, its record ended diverging)
s7wt() { W=$(qwt "$1"); CLAUDE_CODE_SESSION_ID="q$1" "$B/build-review" redesign "$W" >/dev/null 2>&1
  CLAUDE_CODE_SESSION_ID="q$1" "$B/build-review" end "$W" --outcome diverging --why "D2 redesign" >/dev/null 2>&1; printf '%s' "$W"; }
# D2's box (PK_ITEM's) set to $2 (a box already set is replaced), committed with the message $3 (printf %b): its
# trailers say who wrote it; $4 the doc's path, docs/plan.md by default
pk() { python3 - "$1/${4:-docs/plan.md}" "$2" "${PK_ITEM:-D2}" <<'PYA'
import sys
p, a = sys.argv[1], sys.argv[2]
t = open(p).read(); i = t.index("- **" + sys.argv[3] + " "); j = t.index("➤ Answer:", i) + len("➤ Answer:")
rest = t[j:]
if rest.startswith("\n  ") and rest[3:4].strip():
    rest = rest[rest.index("\n", 1):]
open(p, "w").write(t[:j] + "\n  " + a + rest)
PYA
printf '%b\n' "$3" > "$T/pkmsg"; git -C "$1" commit -q -a -F "$T/pkmsg"; }
AGENT='\n\nCo-Authored-By: Claude Opus 5.5'
SAVE='Keel: docs/plan.md — Save, taken in by the lookout\n\nSaved-By: %s\nSaved-Items: D2\nTaken-By: keel sheep pull --plumb'
WQ=$(s7wt s7b)
pk "$WQ" "B" "Build: the loop goes on$AGENT"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "a builder's own commit of a pick: refused, as no answer"
has "$out" "neither the owner's commit nor a skipper's relay of it" "  saying why"
has "$out" "under an agent's trailer" "  naming what the commit is"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br continue "$WQ" --answer docs/plan.md D2); check "$?" "2" "  and no proof for continue --answer"
out=$(br gate "$WQ" --session w); check "$?" "1" "  so the builder never releases its own stop: gate still refuses"
case "$(rtrl "$WQ")" in "Build-review: continue"*|"Build-review: land"*) echo "  FAIL the round ref took an answer"; fails=$((fails+1));; *) echo "  ok   the round ref took no answer";; esac
pk "$WQ" "B — continue one more cap" "answer"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "0" "  the owner's commit over it: taken (the newest writer decides)"
has "$out" "continue recorded" "    a continue"
WQ=$(s7wt s7e)
pk "$WQ" "B" "answer"
pk "$WQ" "B — continue one more cap" "Docs: the box tidied$AGENT"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "a builder's edit of the owner's pick: refused (its words are the builder's now)"
has "$out" "under an agent's trailer" "  the builder's commit named the writer"
WQ=$(s7wt s7r)
pk "$WQ" "Relayed from sk (skipper, 2026-11-10): B" "Answer: docs/plan.md D2 relayed from sk\n\nAsk-Answered: docs/plan.md#D2"
printf 'a later note\n' >> "$WQ/docs/plan.md"; printf '%b\n' "Docs: a note$AGENT" > "$T/pkmsg"; git -C "$WQ" commit -q -a -F "$T/pkmsg"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "0" "a skipper's relay of D2 (bin/ask apply's trailer): taken, past a builder's later commit that left the box"
has "$out" "continue recorded" "  a continue"
WQ=$(s7wt s7o)
pk "$WQ" "Relayed from sk (skipper, 2026-11-10): B" "Answer: docs/plan.md D1 relayed from sk\n\nAsk-Answered: docs/plan.md#D1"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "a relay whose trailer names another item: refused"
has "$out" "names docs/plan.md#D1, not docs/plan.md#D2" "  saying which it names"
pk "$WQ" "Relayed from sk (skipper, 2026-11-11): B" "Answer: docs/plan.md D2 relayed from sk\n\nAsk-Answered: docs/other.md#D2"
check "$(git -C "$WQ" log -1 --format=%s)" "Answer: docs/plan.md D2 relayed from sk" "  (a new relay commit, the box changed)"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "  or another doc's item of the same id"
has "$out" "names docs/other.md#D2, not docs/plan.md#D2" "    saying which it names"
mkdir -p "$(cfg_own keel)"; printf 'owner\n' > "$(cfg_own keel/owner-viewers)"
WQ=$(s7wt s7s)
pk "$WQ" "C" "$(printf "$SAVE" owner)"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "0" "the owner's page Save (a plumbed commit, its viewers the owner's): taken"
has "$out" "land as is recorded" "  a land"
WQ=$(s7wt s7g)
pk "$WQ" "C" "$(printf "$SAVE" guest)"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "  a Save by a viewer who is not the owner: refused"
has "$out" "a page Save by a viewer who is not the owner" "    saying so"
WQ=$(s7wt s7m)
git -C "$WQ" branch -q s7m-side
printf 'x\n' > "$WQ/other.txt"; git -C "$WQ" add other.txt; printf '%b\n' "Build: other$AGENT" > "$T/pkmsg"; git -C "$WQ" commit -q -F "$T/pkmsg"
git -C "$WQ" checkout -q s7m-side; pk "$WQ" "B" "answer"; git -C "$WQ" checkout -q claude/laptop/2026-11-03-s7m
git -C "$WQ" merge -q --no-ff --no-edit s7m-side
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "0" "the owner's commit pulled in by a merge: followed into the side that wrote it, taken"
WQ=$(s7wt s7x)
git -C "$WQ" branch -q s7x-side; git -C "$WQ" checkout -q s7x-side
printf 'y\n' > "$WQ/side.txt"; git -C "$WQ" add side.txt; git -C "$WQ" commit -q -m side; git -C "$WQ" checkout -q claude/laptop/2026-11-03-s7x
git -C "$WQ" merge -q --no-ff --no-commit s7x-side >/dev/null 2>&1
python3 - "$WQ/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); i = t.index("- **D2"); j = t.index("➤ Answer:", i) + len("➤ Answer:")
open(p, "w").write(t[:j] + "\n  B" + t[j:])
PYA
git -C "$WQ" commit -q -a --no-edit
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "a pick a merge wrote itself (no parent holds it): refused"
has "$out" ", a merge:" "  saying so"
WQ=$(s7wt s7a)
pk "$WQ" "B" "Answer: docs/plan.md D2 relayed from sk\n\nAsk-Answered: docs/plan.md#D2$AGENT"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "a relay trailer beside an agent's trailer: refused (no relay carries one)"
has "$out" "a relay trailer under an agent's trailer" "  saying so"
# relay-lost-on-curate and relay-line-bound (2026-12-18): the owner's chat or GitHub pick in `ask answer`'s relay shape,
# which /finish's curation recommits under an agent's trailer with no Ask-Answered:, is taken where the relay commit that
# wrote it into this item stands in a history the rewrite left behind (this host's reflog or <branch>-raw, else the tips
# GitHub's force pushes replaced); its text alone is no proof, typed by a builder or copied from another item. The owner's
# name from config
mkdir -p "$(cfg_own regatta)"; printf 'Rhea\n' > "$(cfg_own regatta/owner)"
# /finish step 8's rebuild: everything since main recommitted as one agent's commit (the doc's content unchanged)
curate() { git -C "$1" reset -q --soft "$(git -C "$1" merge-base main HEAD)"; printf '%b\n' "Docs: curated$AGENT" > "$T/pkmsg"
  git -C "$1" commit -q -F "$T/pkmsg"; }
RELAY='Answer: docs/plan.md %s relayed from Rhea\n\nAsk-Answered: docs/plan.md#%s'
WQ=$(s7wt s7cc)
pk "$WQ" "Relayed from Rhea (Rhea, chat, 2026-12-16): B" "$(printf "$RELAY" D2 D2)"
curate "$WQ"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "0" "the owner's chat pick ask answer committed, curated under an agent's trailer: taken from the branch's reflog"
has "$out" "continue recorded" "  a continue"
WQ=$(s7wt s7cs); BQ=$(git -C "$WQ" rev-parse --abbrev-ref HEAD)
pk "$WQ" "Relayed from Rhea (Rhea's GitHub, 2026-12-16): C" "$(printf "$RELAY" D2 D2)"
git -C "$WQ" branch -q "$BQ-raw" HEAD; curate "$WQ"; git -C "$WQ" reflog expire --expire=now "refs/heads/$BQ"
check "$(git -C "$WQ" reflog show "refs/heads/$BQ" | wc -l | tr -d ' ')" "0" "  (the branch's reflog gone)"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "0" "  its \`<owner>'s GitHub\` spelling, taken from the finish's -raw backup"
has "$out" "land as is recorded" "    a land"
# relay-line-bound, hole 1: a builder types the owner's line itself, before and after a curation
WQ=$(s7wt s7cb)
pk "$WQ" "Relayed from Rhea (Rhea, chat, 2026-12-16): B" "Build: the owner said B in the brief$AGENT"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "the owner's relay line a builder typed into its own branch: refused"
has "$out" "under an agent's trailer" "  judged by its commit"
has "$out" "its owner's relay line is unbound" "  the line named unbound"
curate "$WQ"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "  still refused once curated: the left-behind tip shows the builder wrote it"
out=$(br gate "$WQ" --session w); check "$?" "1" "  so the builder never releases its own stop"
# relay-line-bound, hole 2 (issue [relay-line-unbound]): the owner's relay to D1 copied into D2
WQ=$(s7wt s7cd)
PK_ITEM=D1 pk "$WQ" "Relayed from Rhea (Rhea, chat, 2026-12-16): B" "$(printf "$RELAY" D1 D1)"
pk "$WQ" "Relayed from Rhea (Rhea, chat, 2026-12-16): B" "Docs: D2 answered as D1 was$AGENT"
curate "$WQ"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "the owner's D1 relay copied into D2, then curated: refused"
has "$out" "its owner's relay line is unbound" "  its line unbound to D2"
WQ=$(s7wt s7ce)
pk "$WQ" "Relayed from Rhea (Rhea, chat, 2026-12-16): B" "$(printf "$RELAY" D2 D1)"
curate "$WQ"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "  a relay commit naming D1 that wrote the line into D2, curated: refused"
WQ=$(s7wt s7cv)
pk "$WQ" "Relayed from Rhea (Rhea, chat, 2026-12-16): B" "$(printf "$SAVE" guest)"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "the same line in a page Save by a viewer who is not the owner: refused"
has "$out" "a page Save by a viewer who is not the owner" "  saying so"
WQ=$(s7wt s7cf)
pk "$WQ" "Relayed from sk (Rhea, chat, 2026-12-16): B" "Docs: curated$AGENT"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "a relay naming someone else as its who, under an agent's trailer: refused, judged by its commit"
has "$out" "under an agent's trailer" "  saying so"
lacks "$out" "relay line is unbound" "  no relay line looked for"
pk "$WQ" "Relayed from Rhea (Rhea, form, 2026-12-16): B" "Docs: curated$AGENT"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "  the owner's form, not chat or GitHub: refused under an agent's trailer"
lacks "$out" "relay line is unbound" "    no relay line looked for"
# another host: the finish curated and force-pushed elsewhere, so this clone holds no reflog or -raw of the owner's relay;
# GitHub's record of the force push names the tip it replaced (a stand-in gh), fetched from origin by its id
GO="$T/gh-origin.git"; git init -q --bare "$GO"; git -C "$GO" config uploadpack.allowAnySHA1InWant true
WQ=$(s7wt s7cx); BQ=$(git -C "$WQ" rev-parse --abbrev-ref HEAD)
pk "$WQ" "Relayed from Rhea (Rhea, chat, 2026-12-16): B" "$(printf "$RELAY" D2 D2)"
OLD=$(git -C "$WQ" rev-parse HEAD)
git -C "$WQ" push -q "$GO" "HEAD:refs/heads/$BQ" "refs/build-review/$BQ:refs/build-review/$BQ"
curate "$WQ"; git -C "$WQ" push -q -f "$GO" "HEAD:refs/heads/$BQ"
HQ="$T/s7cx-hostb"; git clone -q --no-local -b "$BQ" "$GO" "$HQ" 2>/dev/null
git -C "$HQ" config remote.origin.url https://github.com/t/r.git; git -C "$HQ" config "url.$GO.insteadOf" https://github.com/t/r.git
check "$(git -C "$HQ" cat-file -t "$OLD" 2>/dev/null)" "" "  (the replaced tip is not on host B)"
mkdir -p "$T/ghbin"
printf '#!/bin/sh\n[ -n "${GH_FAIL:-}" ] && { echo "gh: offline" >&2; exit 1; }\necho "$*" >> "%s/gh-args"\nprintf %s\n' "$T" \
  "'{\"data\":{\"repository\":{\"pullRequests\":{\"nodes\":[{\"timelineItems\":{\"nodes\":[{\"beforeCommit\":{\"oid\":\"$OLD\"}}]}}]}}}}'" > "$T/ghbin/gh"
chmod +x "$T/ghbin/gh"
out=$(GH_FAIL=1 PATH="$T/ghbin:$PATH" CLAUDE_CODE_SESSION_ID=w2 REGATTA_UNATTENDED=dispatch br answer "$HQ" docs/plan.md D2); check "$?" "2" "  GitHub out of reach on host B: refused, as no answer"
has "$out" "did not read (gh: offline)" "    naming why"
out=$(PATH="$T/ghbin:$PATH" CLAUDE_CODE_SESSION_ID=w2 REGATTA_UNATTENDED=dispatch br answer "$HQ" docs/plan.md D2); check "$?" "0" "  host B takes the owner's relay from the tip GitHub says the force push replaced"
has "$out" "continue recorded" "    a continue"
has "$(cat "$T/gh-args")" "head=$BQ" "    asked for this branch's pull requests"
has "$(cat "$T/gh-args")" "owner=t" "    of origin's GitHub repository"
rm -f "$(cfg_own regatta/owner)"
# S7's review round 1: a version that does not parse, older than the answer's own window, is never read
WQ=$(s7wt s7u)
printf -- '- **D1 — a second D1**\n\n  ➤ Answer:\n' >> "$WQ/docs/plan.md"; printf '%b\n' "Docs: a slip$AGENT" > "$T/pkmsg"; git -C "$WQ" commit -q -a -F "$T/pkmsg"
check "$(python3 "$B/../../keel/bin/keel" parse "$WQ/docs/plan.md" >/dev/null 2>&1; echo $?)" "1" "  (that version does not parse)"
python3 - "$WQ/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); open(p, "w").write(t[:t.index("- **D1 — a second D1**")])
PYA
printf '%b\n' "Docs: the slip undone$AGENT" > "$T/pkmsg"; git -C "$WQ" commit -q -a -F "$T/pkmsg"
pk "$WQ" "B" "answer"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "0" "an old version that does not parse, before the owner's answer: the answer is still taken"
# a move of the doc after the owner's answer: followed to the old path
WQ=$(s7wt s7v)
pk "$WQ" "B" "answer"
git -C "$WQ" mv docs/plan.md docs/plan2.md; printf '%b\n' "Docs: moved$AGENT" > "$T/pkmsg"; git -C "$WQ" commit -q -F "$T/pkmsg"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan2.md D2); check "$?" "0" "the doc moved by a builder after the owner's answer: followed to the old path, taken"
# a merge whose side holds the answer in a version that does not parse: refused, the side named
WQ=$(s7wt s7w)
git -C "$WQ" branch -q s7w-side; git -C "$WQ" checkout -q s7w-side
python3 - "$WQ/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); i = t.index("- **D2"); j = t.index("➤ Answer:", i) + len("➤ Answer:")
open(p, "w").write(t[:j] + "\n  B" + t[j:] + "- **D1 — a second D1**\n\n  ➤ Answer:\n")
PYA
git -C "$WQ" commit -q -am answer; git -C "$WQ" checkout -q claude/laptop/2026-11-03-s7w
printf 'z\n' > "$WQ/z.txt"; git -C "$WQ" add z.txt; git -C "$WQ" commit -q -m z
git -C "$WQ" merge -q --no-ff --no-commit s7w-side >/dev/null 2>&1
python3 - "$WQ/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); open(p, "w").write(t[:t.index("- **D1 — a second D1**")])
PYA
git -C "$WQ" commit -q -a --no-edit
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "a merge whose side does not parse: refused"
has "$out" "on the merged side" "  naming the side, never the merge, as the cause"
# S7's review round 2: a relay trailer whose doc path holds a space is still a relay, judged by the item it names
WQ=$(s7wt s7p)
git -C "$WQ" mv docs/plan.md "docs/my plan.md"; printf '%b\n' "Docs: moved$AGENT" > "$T/pkmsg"; git -C "$WQ" commit -q -F "$T/pkmsg"
pk "$WQ" "C" "Answer: docs/my plan.md D1 relayed from sk\n\nAsk-Answered: docs/my plan.md#D1" "docs/my plan.md"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" "docs/my plan.md" D2); check "$?" "2" "a relay of another item, its doc path holding a space: refused"
has "$out" "names docs/my plan.md#D1, not docs/my plan.md#D2" "  read as a relay, never as the owner's commit"
pk "$WQ" "Relayed from sk (skipper, 2026-11-11): C" "Answer: docs/my plan.md D2 relayed from sk\n\nAsk-Answered: docs/my plan.md#D2" "docs/my plan.md"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" "docs/my plan.md" D2); check "$?" "0" "  and its relay of this item: taken"
# an option a builder edited after the owner's pick never changes what the letter meant
WQ=$(s7wt s7q)
pk "$WQ" "A" "answer"
python3 - "$WQ/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read()
t = t.replace("  - A — split and redo", "  - A — @@", 1).replace("  - C — land as is", "  - C — split and redo", 1).replace("  - A — @@", "  - A — land as is", 1)
open(p, "w").write(t)
PYA
printf '%b\n' "Docs: options$AGENT" > "$T/pkmsg"; git -C "$WQ" commit -q -a -F "$T/pkmsg"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" docs/plan.md D2); check "$?" "2" "the owner's A, then a builder's swap of A's and C's texts: refused, never read as land"
has "$out" "the options were edited" "  saying so"
# the depth cap counts follows made: 8 moves are followed, a ninth is refused; the owner's commit also moves the doc, so
# the writer is the oldest version on its path, the one a cap checked too early refused (S7's review round 2)
WQ=$(s7wt s7d)
pk "$WQ" "B" "answer"; git -C "$WQ" mv docs/plan.md docs/planx.md; git -C "$WQ" commit -q --amend --no-edit
mv_n() { n=0; while [ "$n" -lt "$2" ]; do f=$(ls "$1/docs" | grep '^plan'); git -C "$1" mv "docs/$f" "docs/plan$3$n.md"
  printf '%b\n' "Docs: move$AGENT" > "$T/pkmsg"; git -C "$1" commit -q -F "$T/pkmsg"; n=$((n+1)); done; ls "$1/docs" | grep '^plan'; }
d=$(mv_n "$WQ" 8 a)
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" "docs/$d" D2 2>&1 | head -3); check "$(printf '%s' "$out" | grep -c 'more than 8')" "0" "8 moves after the owner's answer: each followed, the cap not reached"
has "$out" "continue recorded" "  taken"
WQ=$(s7wt s7d9)
pk "$WQ" "B" "answer"; git -C "$WQ" mv docs/plan.md docs/planx.md; git -C "$WQ" commit -q --amend --no-edit
d=$(mv_n "$WQ" 9 b)
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" "docs/$d" D2); check "$?" "2" "  a ninth: refused at the cap"
has "$out" "more than 8 merges or moves" "    saying so"
rm -f "$(cfg_own keel/owner-viewers)" "$DM"

echo "-- a hit keeps its identity across a replay: its item, its end and its answer stay bound (S2's review round 2)"
printf 'arm\n' > "$DM"
nb2 qrep
mkdir -p "$U/docs/handoff"; printf '# plan\n\n## Open feedback\n' > "$U/docs/plan.md"; printf 'Steps: S2 of docs/plan.md\n' > "$U/docs/handoff/2026-11-05-qrep.md"
git -C "$U" add docs; git -C "$U" commit -q -m docs
git -C "$U" config remote.origin.pushurl "$T/gone.git"
for f in 9 8; do rnd ra "$U" "$f" >/dev/null; done; out=$(rnd ra "$U" 7); check "$?" "5" "host A hits A armed while its pushes fail"
hit0=$(git -C "$U" rev-parse --short=9 "refs/build-review/claude/laptop/2026-11-05-qrep")
out=$(CLAUDE_CODE_SESSION_ID=ra "$B/build-review" redesign "$U" 2>/dev/null); check "$out" "D1 docs/plan.md" "  its item, named for the hit as written"
CLAUDE_CODE_SESSION_ID=ra br end "$U" --outcome diverging --why "D1 redesign" >/dev/null
rnd rb "$U2" 1 >/dev/null
git -C "$U" config --unset remote.origin.pushurl
out=$(CLAUDE_CODE_SESSION_ID=ra "$B/build-review" redesign "$U" 2>/dev/null); check "$out" "D1 docs/plan.md" "  host B wrote a round meanwhile, so the hit is replayed onto origin's tip: still D1, never a second item"
check "$(git -C "$U" log -1 --format=%B "refs/build-review/claude/laptop/2026-11-05-qrep" | grep -c "^Replayed-From: $hit0")" "1" "    (the ref's armed round is a replayed copy of the hit)"
python3 - "$U/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); j = t.index("➤ Answer:") + len("➤ Answer:")
open(p, "w").write(t[:j] + "\n  B" + t[j:])
PYA
git -C "$U" commit -q -am "answer B"
out=$(CLAUDE_CODE_SESSION_ID=ra REGATTA_UNATTENDED=dispatch br continue "$U" --answer docs/plan.md D1); check "$?" "0" "  the owner's continue to D1 answers the replayed hit"
check "$(js "$(rec "$U")" 'd["answered"], d["grants"]')" "('continue', 1)" "  and stamps the record that ended diverging on it"
out=$(br gate "$U" --session other); check "$?" "0" "  gate lets a launch by"
rm -f "$DM"

echo "-- a re-landing whose brief /finish removed still finds its doc (S2's review round 3)"
printf 'arm\n' > "$DM"
WQ=$(qwt qgone)
git -C "$WQ" rm -q docs/handoff/2026-11-03-qgone.md; git -C "$WQ" commit -q -m "wrap-up: the brief served its run"
out=$(CLAUDE_CODE_SESSION_ID=qqgone "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D2 docs/plan.md" "redesign reads the removed brief's Steps: line from history: the Course doc"
CLAUDE_CODE_SESSION_ID=qqgone br end "$WQ" --outcome diverging --why "D2 redesign" >/dev/null
ans "$WQ" "B"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ"); check "$?" "0" "  and answer finds the item there with no DOC given"
rm -f "$DM"

echo "-- the item goes in the Course doc a brief names in any form keel reads, and a curated brief is read from -raw (S2's review round 4)"
printf 'arm\n' > "$DM"
WQ=$(qwt qtask)
printf '# brief\nTask: Build S2 of docs/plan.md: the thing.\nSteps: S2\n' > "$WQ/docs/handoff/2026-11-03-qtask.md"; git -C "$WQ" commit -q -am "a bare Steps line"
out=$(CLAUDE_CODE_SESSION_ID=qqtask "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D2 docs/plan.md" "a bare Steps: line: the Task: line's Course doc, never the brief"
WQ=$(qwt qkstep)
printf '# brief\nSteps: S2\nOnce green, run `keel step docs/plan.md S2 done --stamp`.\n' > "$WQ/docs/handoff/2026-11-03-qkstep.md"; git -C "$WQ" commit -q -am "a keel step call"
out=$(CLAUDE_CODE_SESSION_ID=qqkstep "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D2 docs/plan.md" "  a brief naming its doc by a keel step call: keel's own reading finds it"
WQ=$(qwt qcur); QCB=$(git -C "$WQ" branch --show-current)
git -C "$WQ" rm -q docs/handoff/2026-11-03-qcur.md; git -C "$WQ" commit -q -m "wrap-up: the brief served its run"
git -C "$WQ" branch -f "$QCB-raw" HEAD
git -C "$WQ" reset -q --soft "$(git -C "$WQ" merge-base main HEAD)"; git -C "$WQ" commit -q -m "curated: one commit"
check "$(git -C "$WQ" log --diff-filter=D --format=%h HEAD -- docs/handoff/ | wc -l | tr -d ' ')" "0" "  a branch /finish curated holds no delete of its brief"
out=$(CLAUDE_CODE_SESSION_ID=qqcur "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D2 docs/plan.md" "  redesign reads the brief from step 8's -raw backup: the Course doc"
WQ=$(qwt qstat)
python3 - "$WQ/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read()
open(p, "w").write(t.replace("# plan\n", "# plan\n\nStatus: answered — 1 of 1 decision answered · action plan: 0 of 0 steps done\n", 1))
PYA
git -C "$WQ" commit -q -am "a Keel Status line"
out=$(CLAUDE_CODE_SESSION_ID=qqstat "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D2 docs/plan.md" "a doc with a Keel Status line gets its item"
check "$(grep '^Status:' "$WQ/docs/plan.md" | grep -o '[0-9] of [0-9] decisions answered')" "1 of 2 decisions answered" "  and its Status line counts it, in the item's own commit"
check "$(git -C "$WQ" status --porcelain)" "" "    nothing left uncommitted"
rm -f "$DM"

echo "-- a hit with no item written is answer's exit 4; a set file's own edits stay out of the item's commit (S2's review round 5)"
printf 'arm\n' > "$DM"
WQ=$(qwt qnoitem)
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ" 2>&1); check "$?" "4" "an armed hit whose run died before redesign: exit 4, never the open question's 2"
has "$out" "build-review redesign writes it" "  naming the road: redesign, as on a round's exit 5"
out=$(CLAUDE_CODE_SESSION_ID=qqnoitem "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D2 docs/plan.md" "  which then writes the item"
out=$(CLAUDE_CODE_SESSION_ID=w REGATTA_UNATTENDED=dispatch br answer "$WQ"); check "$?" "2" "  and answer reads it as the open question"
WQ=$(qwt qset)
cat > "$WQ/docs/st-2026-11-01.md" <<'EOF'
# st — entry

Status: proposed — 0 of 9 decisions answered · action plan: 0 of 0 steps done

The set: [the component](st-comp-2026-11-01.md).

- **D1 — entry one**
  - A — a

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Open feedback
EOF
cat > "$WQ/docs/st-comp-2026-11-01.md" <<'EOF'
# st — comp

Status: proposed — 0 of 1 decision answered · action plan: 0 of 0 steps done

- **D1 — comp one**
  - A — a

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

## Open feedback
EOF
git -C "$WQ" add docs; git -C "$WQ" commit -q -m "a keel set"
printf '\nAn edit of the entry, not committed.\n' >> "$WQ/docs/st-2026-11-01.md"
out=$(CLAUDE_CODE_SESSION_ID=qqset "$B/build-review" redesign "$WQ" --doc docs/st-comp-2026-11-01.md 2>/dev/null); check "$out" "D2 docs/st-comp-2026-11-01.md" "a set's component gets its item"
check "$(git -C "$WQ" show --name-only --format= HEAD)" "docs/st-comp-2026-11-01.md" "  its commit holds the component alone, never the entry's uncommitted edit"
check "$(grep -c 'not committed' "$WQ/docs/st-2026-11-01.md") $(grep -c '0 of 9 decisions' "$WQ/docs/st-2026-11-01.md")" "1 1" "  the entry keeps its edit and its line, unstamped"
WQ=$(qwt qset2)
git -C "$T/wt-qset" show HEAD~1:docs/st-2026-11-01.md > "$WQ/docs/st-2026-11-01.md"
git -C "$T/wt-qset" show HEAD~1:docs/st-comp-2026-11-01.md > "$WQ/docs/st-comp-2026-11-01.md"
printf '\nAnd [a broken component](st-zbad-2026-11-01.md).\n' >> "$WQ/docs/st-2026-11-01.md"
printf '# st — zbad\n\nStatus: proposed — 0 of 2 decisions answered · action plan: 0 of 0 steps done\n\n- **D1 — one**\n\n  ➤ Answer:\n\n- **D1 — again**\n\n  ➤ Answer:\n' > "$WQ/docs/st-zbad-2026-11-01.md"
git -C "$WQ" add docs; git -C "$WQ" commit -q -m "a keel set with a component keel cannot read"
out=$(CLAUDE_CODE_SESSION_ID=qqset2 "$B/build-review" redesign "$WQ" --doc docs/st-comp-2026-11-01.md 2>/dev/null); check "$out" "D2 docs/st-comp-2026-11-01.md" "a set whose stamp keel gives up on partway: the component still gets its item"
check "$(git -C "$WQ" status --porcelain)" "" "  and the entry keel stamped before it gave up is put back: nothing left modified (the D9 run's round 3)"
check "$(git -C "$WQ" show --name-only --format= HEAD)" "docs/st-comp-2026-11-01.md" "    nor committed: the item's commit holds the component alone (its broken part has a Status line, so keel reads it in the set and gives up on it; the narrow round)"
rm -f "$DM"

echo "-- redesign numbers past every head keel reads, and never writes into a doc keel cannot read (S2's review round 1)"
printf 'arm\n' > "$DM"
WQ=$(qwt qhead)
python3 - "$WQ/docs/plan.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read()
open(p, "w").write(t.replace("## Open feedback", "**D7 — land this branch.**\n\n  Reversible: yes\n\n  ➤ Recommended: yes\n\n  ➤ Answer:\n  yes\n\n## Open feedback"))
PYA
git -C "$WQ" commit -q -am "an unbulleted head"
out=$(CLAUDE_CODE_SESSION_ID=qqhead "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D8 docs/plan.md" "an unbulleted **D7 head: the item is D8"
WQ=$(qwt qbad)
printf '\n- **D1 — a second D1**\n' >> "$WQ/docs/plan.md"; git -C "$WQ" commit -q -am "a doc keel refuses"
h=$(git -C "$WQ" rev-parse HEAD)
out=$(CLAUDE_CODE_SESSION_ID=qqbad br redesign "$WQ"); check "$? $(git -C "$WQ" rev-parse HEAD)" "2 $h" "a doc keel cannot read: refused, nothing written"
WQ=$(qwt qpre-s1); WQ2=$(qwt qpre-s1-fix)
CLAUDE_CODE_SESSION_ID=x "$B/build-review" redesign "$WQ2" >/dev/null 2>&1
cp "$WQ2/docs/plan.md" "$WQ/docs/plan.md"; git -C "$WQ" commit -q -am "the sibling's item"
out=$(CLAUDE_CODE_SESSION_ID=x "$B/build-review" redesign "$WQ" 2>/dev/null); check "$out" "D3 docs/plan.md" "a branch whose topic is a prefix of another's never takes the other's item"
WQ=$(qwt qsplit2)
CLAUDE_CODE_SESSION_ID=qqs "$B/build-review" redesign "$WQ" >/dev/null 2>&1; CLAUDE_CODE_SESSION_ID=qqs br end "$WQ" --outcome diverging --why "D2 redesign" >/dev/null
ans "$WQ" "A"
CLAUDE_CODE_SESSION_ID=qqs br answer "$WQ" >/dev/null 2>&1
out=$(CLAUDE_CODE_SESSION_ID=qqs br end "$WQ" --outcome diverging --why "D2 redesign"); check "$?" "2" "after a split, a second diverging end of the same hit: refused (one log line per hit)"
rm -f "$DM"

echo "-- compare counts diverging loops and the rounds a rule fired at"
C3="$T/cmp3"; mkdir -p "$C3"
python3 - "$C3" <<'PY2'
import json, sys
C = sys.argv[1]
with open(C + "/build-review.jsonl", "w") as f:
    for d in ({"project": "p", "branch": "dv", "session": "s", "started": 1, "ended": 100, "outcome": "diverging",
               "rounds": [{"found": 9}, {"found": 8}, {"found": 7, "diverge": {"mode": "arm", "rules": ["A"]}}]},
              {"kind": "diverge", "mode": "arm", "project": "p", "branch": "dv", "session": "s", "started": 1, "round": 3},
              {"project": "p", "branch": "dv", "session": "s", "started": 1, "ended": 150, "outcome": "clean",
               "rounds": [{"found": 9}, {"found": 8}, {"found": 7, "diverge": {"mode": "arm", "rules": ["A"]}}, {"found": 0}]},
              {"project": "p", "branch": "sh", "session": "t", "started": 2, "ended": 200, "outcome": "clean",
               "rounds": [{"found": 9}, {"found": 8}, {"found": 7, "diverge": {"mode": "shadow", "rules": ["A"]}}, {"found": 0}]},
              {"kind": "diverge", "mode": "shadow", "project": "p", "branch": "sh", "session": "t", "started": 2, "round": 3},
              {"kind": "diverge", "mode": "shadow", "project": "p", "branch": "open", "session": "u", "started": 3, "round": 3},
              {"kind": "diverge", "mode": "shadow", "project": "p", "branch": "sh", "session": "t2", "started": 9, "round": 3}):
        f.write(json.dumps(d) + "\n")
PY2
BUILD_REVIEW_LOG="$C3/build-review.jsonl" "$B/build-review" compare --json > "$T/cmp3.json" 2>&1
check "$(python3 -c 'import json, sys; r = {x["branch"]: x for x in json.load(open(sys.argv[1]))}; print(sorted(r), r["dv"]["diverging"], r["dv"]["outcomes"], r["dv"]["hits"], r["sh"]["hits"], r["sh"]["rounds"])' "$T/cmp3.json")" \
  "['dv', 'sh'] 1 ['clean'] {'shadow': 0, 'arm': 1} {'shadow': 2, 'arm': 0} 4" "a diverging end a continue's clean end followed still counts; each hit once by its mode; a kind: diverge line is no loop"
has "$(BUILD_REVIEW_LOG="$C3/build-review.jsonl" "$B/build-review" compare 2>&1)" "1 loop(s) ended diverging; rules fired at 3 round(s) in shadow, 1 armed (2 on loops that never ended)" \
  "  the text form counts each hit on a loop that never ended, one beside an ended loop of its branch too (the landing review)"

echo "-- loops.py, S4's measure: a kind: diverge line is a hit, never a loop (the landing review)"
# docs/ is private (off the allowlist): the public twin has no loops.py, so the case runs where the script is
LOOPS="$B/../../../docs/rabbit-holes-2026-11-02/scripts/loops.py"
if [ ! -f "$LOOPS" ]; then echo "  skip loops.py is not in this checkout (docs/ stays private)"; else
LD="$T/loopsdata"; mkdir -p "$LD/records"
python3 - "$LD" <<'PY2'
import json, sys
D = sys.argv[1]
open(D + "/review-gate.build.h1.jsonl", "w").close()
with open(D + "/build-review.h1.jsonl", "w") as f:
    f.write(json.dumps({"kind": "diverge", "mode": "shadow", "project": "p", "branch": "claude/x/open1", "session": "s1", "round": 3}) + "\n")
json.dump({"project": "p", "branch": "claude/x/open1", "session": "s1", "started": 1, "rounds": [{"found": 4}, {"found": 5}, {"found": 5}]},
          open(D + "/records/p--open1.json", "w"))
PY2
python3 -I "$LOOPS" "$LD" --out "$T/loopsout" >/dev/null 2>&1
check "$(python3 -c 'import json, sys; r = json.load(open(sys.argv[1]))["records"]; print([(x["loop"], x["outcome"], x["found"], x["A"]) for x in r])' "$T/loopsout/loops.json" 2>&1)" \
  "[('p:open1', 'open', [4, 5, 5], 3)]" "the open record keeps its row and its A verdict"
fi

echo "-- the reopen guard: diverging as held"
WR=$(nwt reopen); printf 'arm\n' > "$DM"
for f in 9 8 7; do rnd r1 "$WR" "$f" >/dev/null; done
CLAUDE_CODE_SESSION_ID=r1 br end "$WR" --outcome diverging --why "D1 redesign" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=r1 br end "$WR" --outcome diverging); check "$?" "2" "a second diverging end with no continue between: refused, one log line per hit (S1's merge, round 3's verifier)"
out=$(CLAUDE_CODE_SESSION_ID=r1 br end "$WR" --outcome cap); check "$?" "2" "a cap end after a diverging end: refused while the hit stands (S1's landing: the question was never asked)"
has "$out" "end it diverging" "  naming the end it owes"
CLAUDE_CODE_SESSION_ID=r1 br continue "$WR" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=r1 br end "$WR" --outcome cap); check "$?" "0" "after the owner's continue, an end by the same session reopens it (as held)"
out=$(CLAUDE_CODE_SESSION_ID=r1 br end "$WR" --outcome cap); check "$?" "2" "  a cap end is final again"
rm -f "$DM"
echo "== the final-tip rule: the loop's last review reads the tip it hands over (landing-fixes-in-run)"
export REVIEW_GATE_LOG="$T/log/rg-tip.jsonl"
rg() {   # a review-gate line of a phase for branch $1 in worktree $2, head its tip: what review-gate merge writes
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "repo", "branch": sys.argv[1], "phase": sys.argv[3], "head": sys.argv[2]}))' \
    "$1" "$(git -C "$2" rev-parse HEAD)" "${3:-build}" >> "$REVIEW_GATE_LOG"; }
W9="$T/wt-tip"; TB=claude/laptop/2026-11-04-tip; git -C "$T/repo" worktree add -q -b "$TB" "$W9" main
R9="$(git -C "$W9" rev-parse --absolute-git-dir)/claude/build-review.json"
export CLAUDE_CODE_SESSION_ID=tip1
printf 'a = 1\n' > "$W9/a.py"; git -C "$W9" add a.py; git -C "$W9" commit -q -m code; H1=$(git -C "$W9" rev-parse HEAD)
rg "$TB" "$W9"
printf 'a = 2\n' > "$W9/a.py"; git -C "$W9" commit -qam "round 1's fix"
br round "$W9" --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
check "$(js "$R9" 'd["rounds"][0]["reviewed"] == sys.argv[3]' "$H1")" "True" "a round keeps the head its review read (the newest build-phase line), not its tip"
rg "$TB" "$W9"; H2=$(git -C "$W9" rev-parse HEAD)
printf 'a = 2  # clearer\n' > "$W9/a.py"; git -C "$W9" commit -qam "an S3 fixed in passing, after round 2's review"
out=$(br round "$W9" --found 0 --fixed 0 --check green); check "$?" "0" "round 2 confirmed nothing, but a fix came after its review"
has "$out" "nothing found, but the code moved since its review read ${H2:0:9}: one more round reviews the tip" "  told so, never to end clean"
out=$(br end "$W9" --outcome clean); check "$?" "2" "  a clean end now: refused (claim-after-failed-start's 'clean in 2 rounds' on an unreviewed tip)"
has "$out" "not clean: the last round's build review read ${H2:0:9}, and the code at HEAD differs from it" "    saying which head the review read"
rg "$TB" "$W9"
out=$(br round "$W9" --found 0 --fixed 0 --check green); check "$?" "0" "round 3 is granted: the code moved past round 2's review"
has "$out" "nothing found and the check green: end it (--outcome clean)" "  its review read the tip: told to end clean"
mkdir -p "$W9/docs"; printf 'done\n' > "$W9/docs/x.md"; printf -- '- a line\n' > "$W9/CHANGELOG.md"; git -C "$W9" add docs CHANGELOG.md; git -C "$W9" commit -q -m "the step's stamp"
out=$(br round "$W9" --found 0 --fixed 0 --check green); check "$?" "4" "  docs and a CHANGELOG after the last review grant no round"
out=$(br end "$W9" --outcome clean); check "$?" "0" "  and the loop ends clean on them"
# a clean merge of main (check --ci keeps a build's PR mergeable) leaves the branch's own change as its review read it
W10="$T/wt-merge"; TB3=claude/laptop/2026-11-05-merge; git -C "$T/repo" worktree add -q -b "$TB3" "$W10" main
printf 'b = 1\n' > "$W10/b.py"; git -C "$W10" add b.py; git -C "$W10" commit -q -m code; rg "$TB3" "$W10"
MB=$(git -C "$T/repo" rev-parse main); MW="$T/wt-main-moves"; git -C "$T/repo" worktree add -q --detach "$MW" main
printf 'c = 1\n' > "$MW/c.py"; git -C "$MW" add c.py; git -C "$MW" commit -q -m "main moves"; git -C "$T/repo" update-ref refs/heads/main "$(git -C "$MW" rev-parse HEAD)" "$MB"
git -C "$W10" merge -q --no-edit main
out=$(br round "$W10" --found 0 --fixed 0 --check green); check "$?" "0" "a clean round after a clean merge of main"
has "$out" "nothing found and the check green: end it (--outcome clean)" "  the merge is no new code: told to end clean"
out=$(br end "$W10" --outcome clean); check "$?" "0" "  and the loop ends clean"
W9b="$T/wt-tip2"; TB2=claude/laptop/2026-11-04-tip2; git -C "$T/repo" worktree add -q -b "$TB2" "$W9b" main
printf 'b = 1\n' > "$W9b/b.py"; git -C "$W9b" add b.py; git -C "$W9b" commit -q -m code
CLAUDE_CODE_SESSION_ID=tip2 br round "$W9b" --found 0 --fixed 0 --check green >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=tip2 br end "$W9b" --outcome clean); check "$?" "0" "a round with no review-gate line behind it (prose-only): ends clean as before"

echo "== --phase finish: the landing's own loop, beside the build's record (landing-fixes-in-run)"
WF="$T/wt-fin"; FB=claude/laptop/2026-11-04-fin; git -C "$T/repo" worktree add -q -b "$FB" "$WF" main
RB="$(git -C "$WF" rev-parse --absolute-git-dir)/claude/build-review.json"; RF="${RB%/*}/build-review-finish.json"
printf 'c = 1\n' > "$WF/c.py"; git -C "$WF" add c.py; git -C "$WF" commit -q -m code
rg "$FB" "$WF"
CLAUDE_CODE_SESSION_ID=fb1 br round "$WF" --found 0 --fixed 0 --check green >/dev/null; CLAUDE_CODE_SESSION_ID=fb1 br end "$WF" --outcome clean >/dev/null
export CLAUDE_CODE_SESSION_ID=ff1
rg "$FB" "$WF" finish
out=$(br round "$WF" --phase finish --verdicts "$(vf 1)" --fixed 1 --check green); check "$?" "0" "a finish round is recorded"
check "$(js "$RF" 'd["phase"], d["session"], len(d["rounds"]), d["rounds"][0]["reviewed"] == sys.argv[3]' "$(git -C "$WF" rev-parse HEAD)")" "('finish', 'ff1', 1, True)" \
  "  in build-review-finish.json, marked finish, its head read from a phase-finish review line"
check "$(js "$RB" 'd["session"], d["outcome"]')" "('fb1', 'clean')" "  the build's record left as it was: covers and gate read it"
check "$(br show "$WF" --phase finish | js /dev/stdin 'd["phase"]')" "finish" "  show --phase finish prints it"
br gate "$WF" --session ff1 >/dev/null; check "$?" "0" "  gate reads the build's record alone"
rg "$FB" "$WF" finish
out=$(br round "$WF" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "  round 2, granted by round 1's confirmed finding"
out=$(br round "$WF" --phase finish --found 0 --fixed 0 --check green); check "$?" "4" "  the grant's rule holds for the finish's loop too"
for twice in "--phase finish --phase build" "--phase finish --ph build" "--phase=finish --phase=build"; do
  out=$(br end "$WF" $twice --outcome clean); check "$?" "2" "  --phase given twice ($twice): refused, the landing's allow rule names it once"
  has "$out" "--phase given twice: once only" "    in those words, before any record is read"
done
out=$(br end "$WF" --phase finish --outcome clean); check "$?" "0" "  and it ends clean"
check "$(tail -1 "$BUILD_REVIEW_LOG" | js /dev/stdin 'd["phase"], d["outcome"], len(d["rounds"])')" "('finish', 'clean', 2)" "  its log line marked finish"
mv "$RB" "$T/rb.json"
GS="$T/gate-stub"; printf '#!/bin/sh\necho "{\\"principal\\": null}"\n' > "$GS"; chmod +x "$GS"
out=$(CLAUDE_CODE_SESSION_ID=other BUILD_REVIEW_GATE="$GS" "$B/build-review" covers "$WF" --base main 2>&1); check "$?" "0" "covers' fallback to the log takes the build's line, never the finish's"
has "$out" "after 1 round(s)" "  the build's one round, not the finish's two"
mv "$T/rb.json" "$RB"
BUILD_REVIEW_LOG="$BUILD_REVIEW_LOG" "$B/build-review" compare --json > "$T/cmp-fin.json" 2>&1
check "$(python3 -c 'import json, sys; r = [x for x in json.load(open(sys.argv[1])) if x["branch"] == sys.argv[2]][0]; print(r["outcomes"], r["rounds"], r["finish_rounds"], r["finish_found"], r["finish_fixed"])' "$T/cmp-fin.json" "$FB")" \
  "['clean'] 1 2 1 1" "compare: a finish loop is no build row; its rounds counted on the build's"

echo "== the final-tip rule at the cap: no round is left to review a move (the round-1 verifier's finding)"
printf '2\n' > "$K"
WC="$T/wt-capt"; CB=claude/laptop/2026-11-04-capt; git -C "$T/repo" worktree add -q -b "$CB" "$WC" main
printf 'x = 1\n' > "$WC/x.py"; git -C "$WC" add x.py; git -C "$WC" commit -q -m code
export CLAUDE_CODE_SESSION_ID=capt1
rg "$CB" "$WC"; br round "$WC" --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
rg "$CB" "$WC"; mkdir -p "$WC/tests"; printf 'ok\n' > "$WC/tests/t.sh"; git -C "$WC" add tests; git -C "$WC" commit -q -m "a check fix after round 2's review"
out=$(br round "$WC" --found 0 --fixed 0 --check green); has "$out" "round 2 of 2 recorded — nothing found and the check green: end it (--outcome clean)" "a build at the cap, the code moved since its review: told to end clean"
out=$(br end "$WC" --outcome clean); check "$?" "0" "  and it ends clean, as on main"
has "$out" "at the cap: ended clean, and /finish reviews the move (covers says no)" "  saying /finish reviews the move"
export CLAUDE_CODE_SESSION_ID=capt2
rg "$CB" "$WC" finish; br round "$WC" --phase finish --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
rg "$CB" "$WC" finish; printf 'x = 2\n' > "$WC/x.py"; git -C "$WC" commit -qam "a code fix after the finish's round 2 review"
out=$(br round "$WC" --phase finish --found 0 --fixed 0 --check green); has "$out" "at the cap: end it clean only on a tests-only move, else cap" "a finish at the cap, code moved since its review: told so"
out=$(br end "$WC" --phase finish --outcome clean); check "$?" "2" "  a clean end is refused: no later review would read the move"
has "$out" "end cap: no round is left under the cap to review it" "    saying the way out, never that a round is granted"
out=$(br round "$WC" --phase finish --found 0 --fixed 0 --check green); check "$?" "3" "  a round past the cap that only the move would grant: refused"
has "$out" "no round is left to review the move since" "    saying the end's own verdict"
has "$out" "cap (--phase finish --outcome cap): no later review reads it" "    a code move in a finish: cap"
git -C "$WC" reset -q --hard HEAD~1; printf 'ok2\n' > "$WC/tests/t.sh"; git -C "$WC" commit -qam "a test fix instead"
out=$(br end "$WC" --phase finish --outcome clean); check "$?" "0" "  a tests-only move at the cap (a check fix): the finish ends clean"
# a runner whose suites a `suites` file declares by stem, as wharf-runs' check.sh does (vouchable-stem D1-A):
# a tests-only fix to one of them at the cap ends clean too (regatta#531 ended cap on test_queue.sh, 2026-11-10)
WSM="$T/wt-capstem"; SMB=claude/laptop/2026-11-10-capstem; git -C "$T/repo" worktree add -q -b "$SMB" "$WSM" main
mkdir -p "$WSM/s/tests"; printf 's = 1\n' > "$WSM/s.py"
printf '%s\n' 'D="$(cd "$(dirname "$0")" && pwd)"' '[ -f "$D/suites" ] || exit 2' "SUITES=\"\$(sed -e 's/#.*//' \"\$D/suites\")\"" 'for s in $SUITES; do bash "$D/$s.sh"; done' > "$WSM/s/tests/check.sh"
printf '%s\n' '# the declared suites' 'test_q' 'test_q_holds   # a longer word' > "$WSM/s/tests/suites"
for f in test_q test_q_holds test_qq; do printf 'echo %s\n' "$f" > "$WSM/s/tests/$f.sh"; done
git -C "$WSM" add -A; git -C "$WSM" commit -q -m "code and a runner by stem"
export CLAUDE_CODE_SESSION_ID=capstem1
rg "$SMB" "$WSM" finish; br round "$WSM" --phase finish --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
rg "$SMB" "$WSM" finish; printf 'echo fixed\n' > "$WSM/s/tests/test_q.sh"; git -C "$WSM" commit -qam "a check fix to test_q after round 2's review"
out=$(br round "$WSM" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "  a finish at the cap, a suite its runner names by stem moved since: recorded"
git -C "$WSM" tag capstem-fix; git -C "$WSM" reset -q --hard HEAD~1
printf 'echo moved\n' > "$WSM/s/tests/test_qq.sh"; git -C "$WSM" commit -qam "a fix to test_qq, which no runner names"
out=$(br end "$WSM" --phase finish --outcome clean); check "$?" "2" "  a suite the folder's list never declares (test_qq beside test_q): a clean end is refused"
has "$out" "end cap: no round is left under the cap to review it" "    saying the way out, as for a code move"
git -C "$WSM" reset -q --hard capstem-fix
out=$(br end "$WSM" --phase finish --outcome clean); check "$?" "0" "  a tests-only fix to a suite declared by stem (test_q in tests/suites): the finish ends clean"
has "$out" "ended clean on a tests-only move" "    on its own tests-only move"
unset CLAUDE_CODE_SESSION_ID
# a rebase onto a main that moved under modules/: the branch's own change is what the cap judges (finish-cap-rebase)
# lib.py on main holds three functions of one shape, so a guard moved from one to another keeps its hunk's text
MB2=$(git -C "$T/repo" rev-parse main); MW2="$T/wt-main-moves2"; git -C "$T/repo" worktree add -q --detach "$MW2" main
for f in a b c; do printf 'def %s(x):\n    if x:\n        return 1\n    y = 2\n    return y\n\n\n' "$f"; done > "$MW2/lib.py"
git -C "$MW2" add lib.py; git -C "$MW2" commit -q -m "main: lib"; git -C "$T/repo" update-ref refs/heads/main "$(git -C "$MW2" rev-parse HEAD)" "$MB2"
WR="$T/wt-caprb"; RBB=claude/laptop/2026-11-09-caprb; git -C "$T/repo" worktree add -q -b "$RBB" "$WR" main
printf 'r = 1\n' > "$WR/r.py"; mkdir -p "$WR/modules/m/bin"; printf 'echo safe\n\000\n' > "$WR/modules/m/bin/tool"
python3 - "$WR/lib.py" b <<'PY2'
import sys; p, f = sys.argv[1], sys.argv[2]; s = open(p).read(); h = "def %s(x):\n    if x:\n        return 1\n    y = 2\n" % f
open(p, "w").write(s.replace(h, h + "    require_owner()\n"))
PY2
git -C "$WR" add r.py lib.py modules; git -C "$WR" commit -q -m code
export CLAUDE_CODE_SESSION_ID=caprb1
rg "$RBB" "$WR"; br round "$WR" --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
rg "$RBB" "$WR"; br round "$WR" --found 0 --fixed 0 --check green >/dev/null; br end "$WR" --outcome clean >/dev/null
export CLAUDE_CODE_SESSION_ID=caprb2
rg "$RBB" "$WR" finish; br round "$WR" --phase finish --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
rg "$RBB" "$WR" finish; mkdir -p "$WR/tests"; printf 'ok\n' > "$WR/tests/r.sh"; git -C "$WR" add tests; git -C "$WR" commit -q -m "a check fix after the finish's round 2 review"
MB2=$(git -C "$T/repo" rev-parse main)
# main also moves lib.py, which the branch changed: its own change there is judged by what a rebase replays (round 2's verifier)
mkdir -p "$MW2/modules/m/bin"; printf 'm = 1\n' > "$MW2/modules/m/bin/m.py"; printf 'def z(x):\n    return 0\n' >> "$MW2/lib.py"
git -C "$MW2" add modules lib.py; git -C "$MW2" commit -q -m "main moves under modules/ and in lib.py"
git -C "$T/repo" update-ref refs/heads/main "$(git -C "$MW2" rev-parse HEAD)" "$MB2"
git -C "$WR" rebase -q main; check "$?" "0" "  the branch rebases onto a main that moved under modules/"
out=$(br round "$WR" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "  the finish's round 2 at the cap, after the rebase"
printf 'r = 2\n' > "$WR/r.py"; git -C "$WR" commit -qam "the branch's own code moves past the review"
out=$(br end "$WR" --phase finish --outcome clean); check "$?" "2" "  its own code moved past the reviewed head: a clean end is still refused"
has "$out" "end cap: no round is left under the cap to review it" "    saying the way out"
git -C "$WR" reset -q --hard HEAD~1
python3 - "$WR/lib.py" <<'PY2'
import sys; p = sys.argv[1]; s = open(p).read(); g = "    require_owner()\n"; h = "def a(x):\n    if x:\n        return 1\n    y = 2\n"
s = s.replace(g, "", 1); open(p, "w").write(s.replace(h, h + g))
PY2
git -C "$WR" commit -qam "the guard moves to a() past the review, its hunk's text the same"
out=$(br end "$WR" --phase finish --outcome clean); check "$?" "2" "  a guard moved between two like functions past the review, in a file main moved too: still refused (rounds 1 and 2)"
git -C "$WR" reset -q --hard HEAD~1
printf 'echo changed\n\000\n' > "$WR/modules/m/bin/tool"; git -C "$WR" commit -qam "a binary tool changes past the review"
out=$(br end "$WR" --phase finish --outcome clean); check "$?" "2" "  a binary file changed past the review (git prints only 'Binary files differ'): still refused"
git -C "$WR" reset -q --hard HEAD~1
out=$(br end "$WR" --phase finish --outcome clean); check "$?" "0" "  main's commits under modules/ are no move of the branch's: the finish ends clean"
has "$out" "ended clean on a tests-only move" "    on its own tests-only move"
# a stacked branch whose sibling landed rewritten: the sibling's add, delete and neighbouring edit are main's, not the
# branch's own move, though one three-way merge of the final blobs conflicts on the edit (round 3's verifier)
MB3=$(git -C "$T/repo" rev-parse main)
seq 1 12 > "$MW2/mod.py"; printf 'gone\n' > "$MW2/gone.py"; git -C "$MW2" add mod.py gone.py; git -C "$MW2" commit -q -m "main: mod, gone"
git -C "$T/repo" update-ref refs/heads/main "$(git -C "$MW2" rev-parse HEAD)" "$MB3"
WK="$T/wt-stack"; SKB=claude/laptop/2026-11-10-stack; git -C "$T/repo" worktree add -q -b "$SKB" "$WK" main
sed -i.bak 's/^5$/five/' "$WK/mod.py" && rm -f "$WK/mod.py.bak"; printf 'added\n' > "$WK/added.py"; git -C "$WK" rm -q gone.py
git -C "$WK" add mod.py added.py; git -C "$WK" commit -q -m "the sibling"; SIB=$(git -C "$WK" rev-parse HEAD)
sed -i.bak 's/^6$/six/' "$WK/mod.py" && rm -f "$WK/mod.py.bak"; git -C "$WK" commit -qam "the branch's own change"
export CLAUDE_CODE_SESSION_ID=stack1
rg "$SKB" "$WK"; br round "$WK" --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
rg "$SKB" "$WK"; br round "$WK" --found 0 --fixed 0 --check green >/dev/null; br end "$WK" --outcome clean >/dev/null
export CLAUDE_CODE_SESSION_ID=stack2
rg "$SKB" "$WK" finish; br round "$WK" --phase finish --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
rg "$SKB" "$WK" finish
MB4=$(git -C "$T/repo" rev-parse main); git -C "$MW2" cherry-pick "$SIB" >/dev/null; git -C "$MW2" commit -q --amend -m "the sibling, landed rewritten"
git -C "$T/repo" update-ref refs/heads/main "$(git -C "$MW2" rev-parse HEAD)" "$MB4"
git -C "$WK" rebase -q main; check "$?" "0" "  a stacked branch rebases onto main once its sibling landed rewritten"
check "$(git -C "$WK" rev-list --count main..HEAD)" "1" "    the rebase dropped the sibling's commit"
mkdir -p "$WK/tests"; printf 'ok\n' > "$WK/tests/s.sh"; git -C "$WK" add tests; git -C "$WK" commit -q -m "a check fix after the finish's round 2 review"
out=$(br round "$WK" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "  the finish's round 2 at the cap"
git -C "$WK" rm -q lib.py; git -C "$WK" commit -q -m "a hand-resolved rebase drops a file of main's the branch never changed"
out=$(br end "$WK" --phase finish --outcome clean); check "$?" "2" "  a tip without main's version of a path the branch never changed: refused"
git -C "$WK" reset -q --hard HEAD~1
out=$(br end "$WK" --phase finish --outcome clean); check "$?" "0" "  the landed sibling's add, delete and neighbouring edit are no move of the branch's: the finish ends clean"
# the replay road, judged alone (own_moved_paths; the finish review): a merge's hand resolution, and a fix main holds a
# patch-equivalent of, never pass as a rebase's; a clean delete after a dropped patch-equivalent commit is no move
omp() { python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; b = L("br", sys.argv[1]).load_module(); print(b.own_moved_paths(*sys.argv[2:6]))' "$B/build-review" "$@" 2>&1; }
lines() { python3 -c 'import sys; p, op, a = sys.argv[1], sys.argv[2], sys.argv[3]; L = open(p).read().split("\n")
if op == "set": L[int(a) - 1] = sys.argv[4]
elif op == "ins": L.insert(int(a), sys.argv[4])
else: L.remove(a)
open(p, "w").write("\n".join(L))' "$@"; }
rp() { R="$T/rp-$1"; mkdir -p "$R" && git -C "$R" init -q -b main . && seq 1 30 > "$R/lib.py" && git -C "$R" add lib.py && git -C "$R" commit -qm base && git -C "$R" checkout -qb br; }
rp guard; lines "$R/lib.py" set 20 feature; git -C "$R" commit -qam C1
git -C "$R" checkout -q main; lines "$R/lib.py" set 3 three; git -C "$R" commit -qam M1
git -C "$R" checkout -q br; git -C "$R" merge -q --no-commit main >/dev/null 2>&1; lines "$R/lib.py" ins 10 "guard()"
git -C "$R" add lib.py; git -C "$R" commit -qm "merge main, a guard added in the resolution"; FRM=$(git -C "$R" rev-parse HEAD)
git -C "$R" checkout -q main; lines "$R/lib.py" set 28 twentyeight; git -C "$R" commit -qam M2
git -C "$R" checkout -q br; git -C "$R" rebase -q main >/dev/null 2>&1; check "$(grep -c guard "$R/lib.py")" "0" "  a clean rebase drops the guard a merge's resolution added"
check "$(omp "$R" main "$FRM" HEAD)" "['lib.py']" "    which the cap reads as the branch's move"
rp bypass; lines "$R/lib.py" set 20 feature; lines "$R/lib.py" ins 12 "bypass()"; git -C "$R" commit -qam C1
git -C "$R" checkout -q main; lines "$R/lib.py" set 3 three; git -C "$R" commit -qam M1
git -C "$R" checkout -q br; git -C "$R" merge -q --no-commit main >/dev/null 2>&1; lines "$R/lib.py" del "bypass()"
git -C "$R" add lib.py; git -C "$R" commit -qm "merge main, the bypass dropped in the resolution"; FRM=$(git -C "$R" rev-parse HEAD)
git -C "$R" checkout -q main; lines "$R/lib.py" set 28 twentyeight; git -C "$R" commit -qam M2
git -C "$R" checkout -q br; git -C "$R" rebase -q main >/dev/null 2>&1; check "$(grep -c bypass "$R/lib.py")" "1" "  a clean rebase brings back a bypass a merge's resolution dropped"
check "$(omp "$R" main "$FRM" HEAD)" "['lib.py']" "    which the cap reads as the branch's move"
rp fixeq; lines "$R/lib.py" set 25 feature; git -C "$R" commit -qam C0; lines "$R/lib.py" ins 15 "bypass()"; git -C "$R" commit -qam "C1 a bypass"
lines "$R/lib.py" del "bypass()"; git -C "$R" commit -qam "C2 its fix"; FRM=$(git -C "$R" rev-parse HEAD)
git -C "$R" checkout -q main; lines "$R/lib.py" set 1 one; lines "$R/lib.py" ins 15 "bypass()"; git -C "$R" commit -qam "M1 one and a bypass"
lines "$R/lib.py" del "bypass()"; git -C "$R" commit -qam "M2 the same fix"
git -C "$R" checkout -q br; git -C "$R" rebase main >/dev/null 2>&1; check "$(grep -c bypass "$R/lib.py")" "1" "  a rebase skips a fix main holds a patch-equivalent of and replays the bypass it fixed"
check "$(omp "$R" main "$FRM" HEAD)" "['lib.py']" "    which the cap reads as the branch's move"
rp sibfix; lines "$R/lib.py" set 5 five; git -C "$R" commit -qam "S the sibling"; SIB=$(git -C "$R" rev-parse HEAD)
lines "$R/lib.py" set 6 six; git -C "$R" commit -qam C0; lines "$R/lib.py" ins 15 "bypass()"; git -C "$R" commit -qam "C1 a bypass"
lines "$R/lib.py" del "bypass()"; git -C "$R" commit -qam "C2 its fix"; FRM=$(git -C "$R" rev-parse HEAD)
git -C "$R" checkout -q main; git -C "$R" cherry-pick "$SIB" >/dev/null; git -C "$R" commit -q --amend -m "the sibling, landed rewritten"
lines "$R/lib.py" set 1 one; lines "$R/lib.py" ins 15 "bypass()"; git -C "$R" commit -qam "M1 one and a bypass"
lines "$R/lib.py" del "bypass()"; git -C "$R" commit -qam "M2 the same fix"
git -C "$R" checkout -q br; git -C "$R" rebase main >/dev/null 2>&1; check "$(grep -c bypass "$R/lib.py")" "1" "  the same behind a stacked sibling that landed rewritten (the one-shot merge conflicts)"
check "$(omp "$R" main "$FRM" HEAD)" "['lib.py']" "    the replay is not trusted: the cap reads the branch's move"
R="$T/rp-del"; mkdir -p "$R" && git -C "$R" init -q -b main . && seq 1 20 > "$R/lib.py" && git -C "$R" add lib.py && git -C "$R" commit -qm base && git -C "$R" checkout -qb br
lines "$R/lib.py" set 15 A; git -C "$R" commit -qam C1; lines "$R/lib.py" set 3 three; git -C "$R" commit -qam C2
git -C "$R" rm -q lib.py; git -C "$R" commit -qm "C3 delete"; FRM=$(git -C "$R" rev-parse HEAD)
git -C "$R" checkout -q main; lines "$R/lib.py" set 3 three; git -C "$R" commit -qam "M three"
git -C "$R" checkout -q br; git -C "$R" rebase main >/dev/null 2>&1; check "$?" "0" "  a rebase drops a patch-equivalent commit and deletes the file after it cleanly"
check "$(omp "$R" main "$FRM" HEAD)" "[]" "    no move of the branch's: the replay's merged state reads as the delete's pre-image"
WS="$T/wt-s1"; SB=claude/laptop/2026-11-04-s1; git -C "$T/repo" worktree add -q -b "$SB" "$WS" main
printf 's = 1\n' > "$WS/s.py"; git -C "$WS" add s.py; git -C "$WS" commit -q -m code
printf 'a.py:1 — [S1] the lock may leak\nverdict: UNVERIFIABLE\nevidence: no input found that reaches it\n' > "$T/vf-s1"
export CLAUDE_CODE_SESSION_ID=s1fin
rg "$SB" "$WS" finish; br round "$WS" --phase finish --verdicts "$T/vf-s1" --fixed 0 --check green >/dev/null
out=$(br end "$WS" --phase finish --outcome clean); check "$?" "2" "a finish whose last round left an UNVERIFIABLE S1: no clean end, no later review reads it (round 2's verifier)"
has "$out" "end held (--phase finish --outcome held --why '<the S1>')" "  told to hold, naming it"
out=$(br end "$WS" --phase finish --outcome held --why "the S1 at a.py:1"); check "$?" "0" "  and it ends held"
printf '5\n' > "$K"
unset REVIEW_GATE_LOG
export CLAUDE_CODE_SESSION_ID=s0

echo "== picks: which choices a landing takes itself, which stop it (landing-fixes-in-run)"
cat > "$T/vf-picks" <<'VF'
a.py:1 — [S2] the cap is off by one
verdict: WRONG
evidence: traced with cap=3, n=3: passes
fix: >= in place of >

b.py:2 — [S1] two claims run one chain at once
verdict: WRONG
evidence: probe: two claims on one tip both start
fix: A) one claim per chain; B) a lock per branch
➤ Recommended: A — one claim per chain. Reversible: yes

c.py:3 — [S2] the record's shape changes for every reader
verdict: WRONG
evidence: helm's reader drops the new key, traced
fix: A) a new key; B) a new file
➤ Recommended: B
Reversible: no

d.py:4 — [S2] the default differs
verdict: WRONG
evidence: x=1 gives 2
fix: A) keep main's; B) the new one
➤ Recommended: A

e.py:5 — [S2] stale rows pile up
verdict: WRONG
evidence: 40 rows after a week, read
fix: A) delete the old rows; B) skip them on read
➤ Recommended: A, delete them
Reversible: yes

f.py:6 — [S2] the race needs a probe
verdict: WRONG
evidence: two runs read the file at once, traced
fix: A) a lock; B) nothing
➤ Recommended: if the probe shows a race, A, else B
Reversible: yes

g.py:7 — [S2] a wish, with a pick
verdict: OK-BUT
evidence: the brief asks for it
➤ Recommended: A
Reversible: yes

h.py:8 — [S2] a deletion the defect makes, fixed by a pick that deletes nothing
verdict: WRONG
evidence: the sweep deletes the live lock, traced
fix: A) skip a live lock; B) ask the owner
➤ Recommended: A — skip a live lock
Reversible: yes
VF
printf -- '- check: `true`\n' > "$T/repo/AGENTS.md"
out=$(br picks "$T/vf-picks" "$W"); check "$?" "5" "a report with a choice it may not take: exit 5"
check "$(printf '%s\n' "$out" | cut -d' ' -f1-2 | tr '\n' ' ')" "fix a.py:1 take b.py:2 stop c.py:3 stop d.py:4 ask e.py:5 stop f.py:6 take h.py:8 " \
  "  one line per real finding, an OK-BUT none: fix, take, stop or ask (S13: a reversible pick held by its class or condition)"
has "$out" "take b.py:2 — [S1] two claims run one chain at once — A — one claim per chain" "  a reversible recommended pick is taken, the pick named (claim-after-failed-start's S1)"
has "$out" "stop c.py:3 — [S2] the record's shape changes for every reader — Reversible: no" "  Reversible: no stops"
has "$out" "stop d.py:4 — [S2] the default differs — not marked Reversible: yes|no" "  an unmarked pick stops"
has "$out" "ask e.py:5 — [S2] stale rows pile up — A, delete them — a deletion (delete)" "  a held class in a reversible pick asks the skipper, the pick named (S13)"
has "$out" "stop f.py:6 — [S2] the race needs a probe — a conditional pick (if the probe shows a race, A, else B)" "  a conditional pick that names no listed option stops, reversible or not (S13's review)"
python3 - "$T/vf-picks" "$T/vf-take" <<'PY2'
import re, sys
blocks = open(sys.argv[1]).read().split("\n\n")
open(sys.argv[2], "w").write("\n\n".join(b for b in blocks if not re.match(r"[cdef]\.py", b)))
PY2
out=$(br picks "$T/vf-take" "$W"); check "$?" "0" "only mechanical fixes and picks it may take: exit 0, the landing goes on"
rm -f "$T/repo/AGENTS.md"
out=$(br picks "$T/vf-take" "$W"); check "$?" "0" "  no contract file: picks still use their own marks and held classes"
cat > "$T/vf-shapes2" <<'VF'
a.py:1 — [S2] an option's mark is not the pick's
verdict: WRONG
evidence: traced
fix: A) a lock (Reversible: yes); B) a new file layout (Reversible: no)
➤ Recommended: B
Reversible: no

b.py:2 — [S2] a hedged yes
verdict: WRONG
evidence: traced
fix: A) a cache; B) none
➤ Recommended: A
Reversible: yes, as long as no reader has cached the old value

c.py:3 — [S2] a mark only the evidence quotes
verdict: WRONG
evidence: the flag's doc says Reversible: yes for the flag
fix: A) one; B) two
➤ Recommended: B

d.py:4 — [S2] options and no pick
verdict: WRONG
evidence: traced
fix: A) a lock per branch; B) one claim per chain

e.py:5 — [S2] a Recommended line holding only the mark
verdict: WRONG
evidence: traced
fix: A) x; B) y
➤ Recommended: Reversible: yes

f.py:6 — [S2] options a blank line parts from the fix
verdict: WRONG
evidence: traced
fix: two options:

A) a lock per branch
B) one claim per chain, deleting the old claim files
➤ Recommended: B
Reversible: yes

g.py:7 — [S2] a pick whose block costs a model run
verdict: WRONG
evidence: traced
fix: A) a reviewer at $2.10 ($0.40 effective); B) none
➤ Recommended: A — one more review. Reversible: yes
VF
printf -- '- check: `true`\n' > "$T/repo/AGENTS.md"
out=$(br picks "$T/vf-shapes2" "$W")
check "$(printf '%s\n' "$out" | cut -d' ' -f1-2 | tr '\n' ' ')" "stop a.py:1 stop b.py:2 stop c.py:3 stop d.py:4 stop e.py:5 ask f.py:6 take g.py:7 " \
  "the round-1 verifier's shapes: an option's mark, a hedged yes, an evidence mark, no pick, a mark for a pick stop; a parted option is read (an ask); a model cost is no money"
has "$out" "stop a.py:1 — [S2] an option's mark is not the pick's — Reversible: no" "  the mark after the Recommended line is the pick's"
has "$out" "stop d.py:4 — [S2] options and no pick — a choice with no ➤ Recommended: pick" "  options with no pick named stop"
has "$out" "stop e.py:5 — [S2] a Recommended line holding only the mark — no pick named" "  a mark is no pick"
has "$out" "ask f.py:6 — [S2] options a blank line parts from the fix — B — a deletion (deleting)" "  an option past a blank line is scanned for the held classes (the old claim files: a store)"
python3 - "$T/vf-shapes3" <<'PY2'
import sys
def blk(name, fix, rest=""):
    return "%s — [S2] x\nverdict: WRONG\nevidence: traced\n%s%s\n\n" % (name, fix, "\n" + rest if rest else "")
open(sys.argv[1], "w").write("".join([
    blk("a.py:1", "fix: A) foo; B) bar", "➤ **Recommended:**\nReversible: yes"),
    blk("b.py:2", "fix: A) foo; B) bar", "➤ **Recommended:** depends on the owner\nReversible: yes"),
    blk("c.py:3", "fix: A) foo; B) bar", "**➤ Recommended:** none\nReversible: yes"),
    blk("d.py:4", "fix: A) foo; B) bar", "➤ **Recommended:** if the queue is empty, A\nReversible: yes"),
    blk("e.py:5", "fix: A) foo; B) bar", "➤ Recommended: none\nReversible: yes"),
    blk("f.py:6", "fix: Option A — foo; Option B — bar"),
    blk("g.py:7", "fix: A. foo; B. bar"),
    blk("h.py:8", "fix: either (a) foo or (b) bar"),
    blk("i.py:9", "fix: two ways:\n- A — foo\n- B — bar"),
    blk("j.py:10", "fix: 1) add x; 2) add y"),
    blk("k.py:11", "fix: A) skip it in the reader; B) filter in the writer — ➤ Recommended: A. Reversible: yes"),
    blk("l.py:12", "fix: A) foo; B) bar", "➤ **Recommended:** A — foo\n**Reversible:** yes"),
]))
PY2
printf -- '- check: `true`\n' > "$T/repo/AGENTS.md"
out=$(br picks "$T/vf-shapes3" "$W")
check "$(printf '%s\n' "$out" | cut -d' ' -f1-2 | tr '\n' ' ')" "stop a.py:1 stop b.py:2 stop c.py:3 stop d.py:4 stop e.py:5 stop f.py:6 stop g.py:7 stop h.py:8 stop i.py:9 fix j.py:10 take k.py:11 take l.py:12 " \
  "round 2's shapes: a bold label with no pick, a bold conditional naming no letter, none, and options as Option A, A., (a) or keel's - A — stop; numbered steps are a fix; an inline or bold pick is taken"
printf 'a.py:1 — [S2] x\nverdict: WRONG\nevidence: traced\nfix: A) a; B) b\n➤ Recommended: A\nReversible: yes\nb.py:2 — [S3] y\nverdict: WRONG\nevidence: traced\n' > "$T/vf-noblank"
WNB="$T/wt-nb"; git -C "$T/repo" worktree add -q -b claude/laptop/2026-11-04-nb "$WNB" main
CLAUDE_CODE_SESSION_ID=nb br round "$WNB" --verdicts "$T/vf-noblank" --fixed 1 --check green >/dev/null
check "$(js "$(git -C "$WNB" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["rounds"][0]["raised"], d["rounds"][0]["found"]')" "(2, 1)" \
  "  no blank line between blocks: a Recommended line ends its block, the [S3] after it is no finding"
rm -f "$T/repo/AGENTS.md"
out=$(br picks "$T/vf-empty" "$W"); check "$?" "2" "a file with no verdict block: refused"
printf 'a.py:1 — [S2] refuted\nverdict: OK-BUT\nevidence: intended\n' > "$T/vf-none"
out=$(br picks "$T/vf-none" "$W"); check "$?:$out" "0:none: no real finding" "every item refuted: nothing to fix"
K_BIN="$(cd "$B/../../keel/bin" 2>/dev/null && pwd)/keel"
if [ -f "$K_BIN" ]; then
  check "$(python3 - "$K_BIN" "$B/build-review" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
k = SourceFileLoader("keel", sys.argv[1]).load_module()
b = SourceFileLoader("br", sys.argv[2]).load_module()
print([(w, r.pattern, r.flags) for w, r in k.DND_HOLDS] == [(w, r.pattern, r.flags) for w, r in b.HELD])
PY2
)" "True" "HELD is keel's DND_HOLDS, verbatim (one rule for every unattended pick)"
else
  echo "  FAIL keel is missing beside wharf-runs: HELD cannot be compared with DND_HOLDS"; fails=$((fails+1))
fi

echo "== S13: the picks guard reads what a pick does (framework overhead, 2026-11-13's two held landings)"
cat > "$T/vf-s13" <<'VF'
a.py:1 — [S2] the cost line drifts by a fraction of a cent
verdict: WRONG
evidence: trim reads $0.4300 where the log holds $0.4299, traced
fix: A) compare with a tolerance of $0.0005; B) round both sides to the cent
➤ Recommended: A
Reversible: yes

b.py:2 — [S2] the stub answers both roads
verdict: WRONG
evidence: the case passes on a refused call, traced
fix: A) delete the stub line in tests/stubs.sh that answers both; B) keep it and skip the case
➤ Recommended: A — delete that one line
Reversible: yes

c.py:3 — [S2] the shard outruns its step
verdict: WRONG
evidence: 41 minutes against a 40 minute step, read
fix: A) buy a larger runner at $40 a month; B) split the shard
➤ Recommended: A
Reversible: yes

d.py:4 — [S2] stale records pile up
verdict: WRONG
evidence: 40 records after a week, read
fix: A) delete the stale run records; B) skip them on read
➤ Recommended: A
Reversible: yes

e.py:5 — [S2] another option spends, the pick does not
verdict: WRONG
evidence: traced
fix: A) skip the probe; B) buy a $5 seat for the probe
➤ Recommended: A
Reversible: yes

f.py:6 — [S2] options that do not read as one list are read whole
verdict: WRONG
evidence: traced
fix: B) buy a $5 seat; A) skip the probe
➤ Recommended: A
Reversible: yes

g.py:7 — [S2] a spend the owner must answer
verdict: WRONG
evidence: traced
fix: A) upgrade the plan for $20; B) wait for the reset
➤ Recommended: A
Reversible: no

h.py:8 — [S2] a delete whose sentence names a store
verdict: WRONG
evidence: traced
fix: A) delete the line from the vault's notes; B) leave it
➤ Recommended: A
Reversible: yes

i.py:9 — [S2] a subscription is spending by itself
verdict: WRONG
evidence: traced
fix: A) a subscription to the hosted runner; B) the self-hosted one
➤ Recommended: A
Reversible: yes

j.py:10 — [S2] a held class with no Reversible mark still stops
verdict: WRONG
evidence: traced
fix: A) delete the stale run records; B) skip them on read
➤ Recommended: A
VF
printf -- '- check: `true`\n' > "$T/repo/AGENTS.md"
out=$(br picks "$T/vf-s13" "$W"); rc=$?
check "$(printf '%s\n' "$out" | cut -d' ' -f1-2 | tr '\n' ' ')" "ask a.py:1 ask b.py:2 ask c.py:3 ask d.py:4 ask e.py:5 ask f.py:6 stop g.py:7 ask h.py:8 ask i.py:9 stop j.py:10 " \
  "every reversible held class asks, including a measured cent and a test-line delete; Reversible: no and unmarked stop (handoff D1-C)"
check "$rc" "5" "  a stop beside the asks: exit 5"
has "$out" "ask a.py:1 — [S2] the cost line drifts by a fraction of a cent — A — money in an option (\$0)" "  S1's fraction-of-a-cent tolerance asks the skipper (handoff D1-C)"
has "$out" "ask b.py:2 — [S2] the stub answers both roads — A — delete that one line — a deletion (delete)" "  a test-line delete asks the skipper, with its recommendation and held class"
has "$out" "ask e.py:5 — [S2] another option spends, the pick does not — A — another option's money in an option (\$5)" "  a held class in another option asks, named as that option's (S13's round 1: no word list)"
has "$out" "ask c.py:3 — [S2] the shard outruns its step — A — money in an option (\$4" "  a buying word beside the figure: the skipper's ask, the class named"
has "$out" "ask d.py:4 — [S2] stale records pile up — A — a deletion (delete)" "  a delete of records is a store's: the skipper's ask"
has "$out" "stop g.py:7 — [S2] a spend the owner must answer — Reversible: no" "  Reversible: no stays the owner's"
has "$out" "ask i.py:9 — [S2] a subscription is spending by itself — A — money in an option (subscription)" "  a subscription needs no figure"
has "$out" "stop j.py:10 — [S2] a held class with no Reversible mark still stops — not marked Reversible: yes|no" "  unmarked stays a stop"
python3 - "$T/vf-s13" "$T/vf-s13-ask" <<'PY2'
import re, sys
blocks = open(sys.argv[1]).read().split("\n\n")
open(sys.argv[2], "w").write("\n\n".join(b for b in blocks if not re.match(r"[gj]\.py", b)))
PY2
out=$(br picks "$T/vf-s13-ask" "$W"); check "$?" "6" "asks and no stop: exit 6, the skipper's to answer"
python3 - "$B/build-review" <<'PY2' > "$T/s13-unit" 2>&1
import sys
from importlib.machinery import SourceFileLoader
b = SourceFileLoader("br", sys.argv[1]).load_module()
print(b.option_spans("fix: A) one; B) two"))
print(b.option_spans("fix: B) one; A) two"), b.option_spans("fix: A) one; A) two"), b.option_spans("fix: only A) one"))
print(b.pick_held("delete the stub line (:12); nothing else"), "|", b.pick_held("delete the line from the log file"), "|",
      b.pick_held("delete it"), "|", b.pick_held("wipe the stub line"), "|", b.pick_held("delete the stub line; nothing else"))
print(b.pick_held("a tolerance of $0.001"), "|", b.pick_held("spend $3 on a probe"), "|", b.pick_held("costs $3 per run"))
PY2
check "$(cat "$T/s13-unit")" "[('A', 5, 11), ('B', 13, 19)]
None None None
a deletion (delete) | a deletion (delete) | a deletion (delete) | a deletion (wipe) | a deletion (delete)
money in an option (\$0) | money in an option (\$3) | money in an option (\$3)" \
  "  the spans read one list from A; every delete and money hit holds, including a test line at a cite and a measured figure (handoff D1-C)"
cat > "$T/vf-s13b" <<'VF'
a.py:1 — [S2] x
verdict: WRONG
evidence: traced
fix: A) charge the card $5; B) wait
➤ Recommended: A
Reversible: yes

b.py:2 — [S2] x
verdict: WRONG
evidence: traced
fix: A) compare with a tolerance of $0.0005 per run; B) add $20 of credits to the org
➤ Recommended: A
Reversible: yes

c.py:3 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stale line in the crontab; B) leave it
➤ Recommended: A
Reversible: yes

d.py:4 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the two stale lines from ~acct-a/.claude/settings.json; B) leave them
➤ Recommended: A
Reversible: yes

e.py:5 — [S2] x
verdict: WRONG
evidence: traced
fix: A) skip the probe; B) split the shard
Either way, delete the stale run records in the vault.
➤ Recommended: A
Reversible: yes

f.py:6 — [S2] x
verdict: WRONG
evidence: traced
fix: A) skip the probe; B) split the shard. Either way, buy a $40 a month runner.
➤ Recommended: A
Reversible: yes

g.py:7 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stale lines from the
run records; B) skip them on read
➤ Recommended: A
Reversible: yes

h.py:8 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stub line, i.e. the queue record; B) keep it
➤ Recommended: A
Reversible: yes

i.py:9 — [S2] x
verdict: WRONG
evidence: traced
fix: A) skip the probe; B) delete the stale vault notes
➤ Recommended: A and B
Reversible: yes

j.py:10 — [S2] x
verdict: WRONG
evidence: traced
fix: A) skip the probe; B) publish the twin now
➤ Recommended: A then B
Reversible: yes

k.py:11 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: C if the queue is shared
Reversible: yes
VF
out=$(br picks "$T/vf-s13b" "$W")
check "$(printf '%s\n' "$out" | cut -d' ' -f1-2 | tr '\n' ' ')" "ask a.py:1 ask b.py:2 ask c.py:3 ask d.py:4 ask e.py:5 ask f.py:6 ask g.py:7 ask h.py:8 ask i.py:9 ask j.py:10 stop k.py:11 " \
  "S13's review: money, deletes, shared notes, wrapped or later stores, and a second named option all ask; a conditional naming no listed option stops"
has "$out" "ask b.py:2 — [S2] x — A — money in an option (\$0)" "  a per-run tolerance asks, like every money hit"
has "$out" "ask i.py:9 — [S2] x — A and B — a deletion (delete)" "  a pick naming two options reads both"
has "$out" "stop k.py:11 — [S2] x — a conditional pick (C if the queue is shared)" "  an unlisted letter stays the owner's stop"
cat > "$T/vf-s13c" <<'VF'
a.py:1 — [S2] x
verdict: WRONG
evidence: traced
fix: A) provision a $5 droplet that reads the queue every minute; B) wait
➤ Recommended: A
Reversible: yes

b.py:2 — [S2] x
verdict: WRONG
evidence: traced
fix: A) send $200 to the contractor within the week; B) wait
➤ Recommended: A
Reversible: yes

c.py:3 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the test customers the suite left in Stripe; B) leave them
➤ Recommended: A
Reversible: yes

d.py:4 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the test Postgres instance; B) keep it
➤ Recommended: A
Reversible: yes

e.py:5 — [S2] x
verdict: WRONG
evidence: traced
fix: A) round the figure to the cent; B) publish the corrected table to the public twin; C) both A and B
➤ Recommended: C
Reversible: yes

f.py:6 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stale run records in the vault; B) A, plus a guard
➤ Recommended: B
Reversible: yes

g.py:7 — [S2] x
verdict: WRONG
evidence: traced
fix: A) skip the probe; B) split the shard, and in both cases delete the stale vault notes
➤ Recommended: A
Reversible: yes

h.py:8 — [S2] x
verdict: WRONG
evidence: traced
fix: A) keep the small runner; B) pin the larger runner, as on host C. That one costs $40 a month.
➤ Recommended: B
Reversible: yes

i.py:9 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stale vault notes; B) skip
➤ Recommended: A if the probe passes
Reversible: yes

j.py:10 — [S2] x
verdict: WRONG
evidence: traced
fix: A) compare the cost with a tolerance of $0.0001; B) round both to the cent
➤ Recommended: A
Reversible: yes

k.py:11 — [S2] x
verdict: WRONG
evidence: traced
fix: A) assert the two prices agree within $0.001; B) round both
➤ Recommended: A
Reversible: yes
VF
out=$(br picks "$T/vf-s13c" "$W")
check "$(printf '%s\n' "$out" | cut -d' ' -f1-2 | tr '\n' ' ')" "ask a.py:1 ask b.py:2 ask c.py:3 ask d.py:4 ask e.py:5 ask f.py:6 ask g.py:7 ask h.py:8 ask i.py:9 ask j.py:10 ask k.py:11 " \
  "S13's second round: figures, test resources, references to other options, shared clauses and wrapped markers ask; both cost and price tolerances ask (handoff D1-C)"
has "$out" "ask i.py:9 — [S2] x — A if the probe passes — a conditional pick (A if the probe passes); a deletion (delete)" "  an ask names the held class beside the condition"
cat > "$T/vf-s13d" <<'VF'
modules/plumb/tests/usage-report.sh:1468 — [S2] the tear case fails at HEAD: "expected [False True] got [True True]"
verdict: WRONG
class: C
evidence: `bash modules/plumb/tests/usage-report.sh` at HEAD gives rc=1. Log line 399: `FAIL a registry torn after the export's first read … expected [False True] got [True True]`, then `1 failing` (log: v5/ur.log). Why: export_judge now reads the registry once and builds the fence from that one parse (`gather_fence(reg=)`), and push_copy and fence_rows get the same parse (`reads`/`parsed`). So the stubbed `read_registry` is never called a second time. The case also stubs `ur.push_refused`, which removes cmd_export's closing re-check, and that re-check (`common.registry_unreadable()` → `read_registry`) is the only read the tear can still reach. I ran a copy of the suite with only that stub line deleted (v5/ur-nostub.sh): rc=0, and line 399 reads `ok   a registry torn after the export's first read …`.
fix: A) delete `ur.push_refused = lambda: None` (:1468). The case then tests cmd_export's closing push_refused re-check, which nothing else covers, and "False True" holds. B) retitle the case and expect "True True" (one parse means a later tear cannot matter).
➤ Recommended: A
Reversible: yes
VF
out=$(br picks "$T/vf-s13d" "$W"); check "$?:$(printf '%s' "$out" | cut -d' ' -f1)" "6:ask" "trim-node-usage's D1, verbatim (2026-11-13): deleting one test stub line asks the skipper (handoff D1-C)"
cat > "$T/vf-s13e" <<'VF'
a.py:1 — [S2] x
verdict: WRONG
evidence: traced
fix: A) raise the cost cap to equal $1000; B) keep it
➤ Recommended: A
Reversible: yes

b.py:2 — [S2] x
verdict: WRONG
evidence: traced
fix: A) scale the cluster up, within $120 of today's cost; B) keep it
➤ Recommended: A
Reversible: yes

c.py:3 — [S2] x
verdict: WRONG
evidence: traced
fix: A) lift the OpenAI limit to match $2000; B) keep it
➤ Recommended: A
Reversible: yes

d.py:4 — [S2] x
verdict: WRONG
evidence: traced
fix: A) allow overruns up to a tolerance of $50; B) keep it
➤ Recommended: A
Reversible: yes

e.py:5 — [S2] x
verdict: WRONG
evidence: traced
fix: A) allow drift up to $5000 per week on the API; B) keep it
➤ Recommended: A
Reversible: yes

f.py:6 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stub lines from the server's nginx.conf; B) keep them
➤ Recommended: A
Reversible: yes

g.py:7 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stub line in tests/x.sh and the same line on the server; B) keep it
➤ Recommended: A
Reversible: yes

h.py:8 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stub lines from prod; B) keep them
➤ Recommended: A
Reversible: yes

i.py:9 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stub lines on origin; B) keep them
➤ Recommended: A
Reversible: yes

j.py:10 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stale run records in the vault; B) A's change, plus a guard
➤ Recommended: B
Reversible: yes

k.py:11 — [S2] x
verdict: WRONG
evidence: traced
fix: (a) delete the stale run records in the vault; (b) as (a), plus a guard
➤ Recommended: (b)
Reversible: yes

l.py:12 — [S2] x
verdict: WRONG
evidence: traced
fix: A) round the figure to the cent; B) publish the corrected table to the public twin; C) add the guard; then B as well
➤ Recommended: C
Reversible: yes

m.py:13 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stale run records in the vault; B) the first option's fix, plus a guard
➤ Recommended: B
Reversible: yes

n.py:14 — [S2] x
verdict: WRONG
evidence: traced
fix: A) skip the probe; B) split the shard, and whatever we pick, delete the stale vault notes
➤ Recommended: A
Reversible: yes

o.py:15 — [S2] x
verdict: WRONG
evidence: traced
fix: A) keep the small runner; B) pin the larger runner, as on host
C. That one costs $40 a month.
➤ Recommended: B
Reversible: yes

p.py:16 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stub line at modules/x/tests/y.sh:12; B) keep it
➤ Recommended: A
Reversible: yes

q.py:17 — [S2] x
verdict: WRONG
evidence: traced
fix:
A) delete the stub line (:12)
B) keep it
➤ Recommended: A
Reversible: yes

r.py:18 — [S2] x
verdict: WRONG
evidence: traced
fix:
A) skip the probe
B) delete the stale vault notes
➤ Recommended: A
Reversible: yes

VF
out=$(br picks "$T/vf-s13e" "$W")
check "$(printf '%s\n' "$out" | cut -d' ' -f1 | tr '\n' ' ')" "ask ask ask ask ask ask ask ask ask ask ask ask ask ask ask ask ask ask " \
  "S13's fix round: every figure and delete asks, including a path's line cite and a multi-line list; references and shared text still read past the pick (handoff D1-C)"
cat > "$T/vf-s13f" <<'VF'
a.py:1 — [S2] x
verdict: WRONG
evidence: traced
fix: A) switch the reviewer to Opus, within $0.40 of Sonnet's cost per call; B) keep
➤ Recommended: A — the review lane is slow
Reversible: yes

b.py:2 — [S2] x
verdict: WRONG
evidence: traced
fix: A) raise the hard limit, keeping drift within $0.10; B) keep
➤ Recommended: A
Reversible: yes

c.py:3 — [S2] x
verdict: WRONG
evidence: traced
fix: A) keep the drift within $0.50 on every API call; B) leave it
➤ Recommended: A
Reversible: yes

d.py:4 — [S2] x
verdict: WRONG
evidence: traced
fix: A) allow a tolerance of $0.99 x 100000 refunds; B) keep
➤ Recommended: A
Reversible: yes

e.py:5 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stub line in tests/x.sh:12; B) keep it
➤ Recommended: A — prod serves the same stub, so drop it there too
Reversible: yes

f.py:6 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stub line in tests/x.sh:12
then ssh prod and do the same; B) keep it
➤ Recommended: A
Reversible: yes

g.py:7 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the `proxy_pass` line in nginx/site.conf:12. The server's copy too. B) keep it
➤ Recommended: A
Reversible: yes

h.py:8 — [S2] x
verdict: WRONG
evidence: traced
fix: A) delete the stub line at api.example.com:443; B) keep it
➤ Recommended: A
Reversible: yes

i.py:9 — [S2] x
verdict: WRONG
evidence: traced
fix: A) compare the two totals with a tolerance of $0.0005; B) round both
➤ Recommended: A
Reversible: yes
VF
out=$(br picks "$T/vf-s13f" "$W")
check "$(printf '%s\n' "$out" | cut -d' ' -f1 | tr '\n' ' ')" "ask ask ask ask ask ask ask ask ask " \
  "S13's round 2: an act beside a measured cent, a rate, a scaled figure, a place in the reason, a wrapped or later sentence, a host's port and a bare measurement all ask (handoff D1-C)"
python3 - <<'PY2' > "$T/vf-s13-cap"
# The capped round's leaks: sibling clauses, backticks, script paths, later sentences and host:port cites.
# D1-C removes both clearances; even the benign measurement and test-line delete ask on the same road.
cases = [
    ("A) move CI to the 8-core lane; the costs match within $0.50; B) keep", "A"),
    ("A) scale the cluster up. The cost is within $0.50. B) keep", "A"),
    ("A) switch the reviewer to Opus; costs within $0.40; B) keep", "A"),
    ("A) `kubectl scale deploy/api --replicas=8`, the costs within $0.50; B) keep", "A"),
    ("A) scripts/scale_up.sh within $0.50 of the cost; B) keep", "A"),
    ("scale the cluster up. A) the costs match within $0.50; B) keep", "A"),
    ("A) compare with a tolerance of $0.0005; B) round both", "A — `switch every review to opus xhigh` to fix it"),
    ("A) delete the `proxy_pass` line in nginx/site.conf:12. The edge boxes too. B) keep it", "A"),
    ("A) delete the `proxy_pass` line in nginx/site.conf:12. Then the same for web1 and web2. B) keep it", "A"),
    ("A) delete the stub line in tests/x.sh:12. Repeat it for the CDN. B) keep it", "A"),
    ("A) delete the stub line in tests/x.sh:12. Do the same via the CDN. B) keep it", "A"),
    ("A) delete the stub line at relay.example.sh:22; B) keep it", "A"),
    ("A) delete the stub line at bun.sh:443; B) keep it", "A"),
    ("A) delete the stub line in tests/x.sh:12; B) keep it", "A"),
    ("A) compare with a tolerance of $0.0005; B) round both", "A"),
]
for n, (fix, pick) in enumerate(cases, 1):
    print("cap.py:%d — [S2] capped clearance regression\nverdict: WRONG\nevidence: traced\nfix: %s\n➤ Recommended: %s\nReversible: yes\n" % (n, fix, pick))
PY2
out=$(br picks "$T/vf-s13-cap" "$W"); rc=$?
check "$rc" "6" "the capped round's three findings and both former clearances use the skipper's ask exit (D1-C)"
check "$(printf '%s\n' "$out" | cut -d' ' -f1 | tr '\n' ' ')" "ask ask ask ask ask ask ask ask ask ask ask ask ask ask ask " \
  "  sibling clauses, backticks, paths, later sentences, country-domain ports, a test-line delete and a measurement all ask"
has "$out" "ask cap.py:15 — [S2] capped clearance regression — A — money in an option (\$0)" "  the small measured figure still names its held class"
rm -f "$T/repo/AGENTS.md"

echo "== the landing review's findings: hedged picks, missed option shapes, a dirty tip, the finish's own session"
cat > "$T/vf-hedge" <<'VF'
a.py:1 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: A if the queue is shared
Reversible: yes

b.py:2 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: A unless the owner objects
Reversible: yes

c.py:3 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: A, once the owner confirms
Reversible: yes

d.py:4 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: (none)
Reversible: yes

e.py:5 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: neither — ask the owner
Reversible: yes

f.py:6 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: the owner's call
Reversible: yes

g.py:7 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: C
Reversible: yes

h.py:8 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: A. Reversible: yes
Reversible: no — A rewrites the record every reader keeps

i.py:9 — [S2] x
verdict: WRONG
evidence: traced; options: A) delete the live lock; B) skip it
➤ Recommended: B
Reversible: yes

j.py:10 — [S2] x
verdict: WRONG
evidence: traced
fix: Option 1 — refuse the lock; Option 2 — warn

k.py:11 — [S2] x
verdict: WRONG
evidence: traced
fix: a) refuse; b) warn

l.py:12 — [S2] x
verdict: WRONG
evidence: traced
fix: A: refuse; B: warn

m.py:13 — [S2] x
verdict: WRONG
evidence: traced
fix: either refuse the stale lock or warn about it

n.py:14 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: A — even if the queue grows, a lock
Reversible: yes

o.py:15 — [S2] x
verdict: WRONG
evidence: traced
fix: Option 1 — a lock; Option 2 — a queue
➤ Recommended: Option 2
Reversible: yes
VF
printf -- '- check: `true`\n' > "$T/repo/AGENTS.md"
out=$(br picks "$T/vf-hedge" "$W")
check "$(printf '%s\n' "$out" | cut -d' ' -f1-2 | tr '\n' ' ')" "ask a.py:1 ask b.py:2 ask c.py:3 stop d.py:4 stop e.py:5 stop f.py:6 stop g.py:7 stop h.py:8 ask i.py:9 stop j.py:10 stop k.py:11 stop l.py:12 stop m.py:13 take n.py:14 take o.py:15 " \
  "a hedge after the letter and a held class in the evidence's options ask the skipper (S13); no letter, an unlisted letter, contradictory marks and four more option shapes stop; even if and Option 2 are taken"
has "$out" "ask a.py:1 — [S2] x — A if the queue is shared — a conditional pick (A if the queue is shared)" "  a hedge after the pick's letter is a conditional pick"
has "$out" "stop f.py:6 — [S2] x — the pick names no listed option (the owner's call)" "  free text names no option"
has "$out" "stop h.py:8 — [S2] x — contradictory Reversible: marks" "  an inline yes and a no line after it"
has "$out" "ask i.py:9 — [S2] x — B — a deletion (delete)" "  options in the evidence are read for the held classes"
rm -f "$T/repo/AGENTS.md"

export REVIEW_GATE_LOG="$T/log/rg-land.jsonl"
WD="$T/wt-dirty"; DB=claude/laptop/2026-11-05-dirty; git -C "$T/repo" worktree add -q -b "$DB" "$WD" main
printf 'd = 1\n' > "$WD/d.py"; git -C "$WD" add d.py; git -C "$WD" commit -q -m code
export CLAUDE_CODE_SESSION_ID=dirty1
rg "$DB" "$WD" finish
out=$(br round "$WD" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "a finish round on a reviewed tip"
printf 'd = 2\n' > "$WD/d.py"
out=$(br end "$WD" --phase finish --outcome clean); check "$?" "2" "  an uncommitted code edit: no clean end"
has "$out" "the worktree holds uncommitted changes no review read (d.py)" "    naming the path"
git -C "$WD" checkout -q -- d.py; printf 'n\n' > "$WD/new.py"
out=$(br end "$WD" --phase finish --outcome clean); check "$?" "2" "  an untracked file too"
rm -f "$WD/new.py"; mkdir -p "$WD/docs"; printf 'n\n' > "$WD/docs/n.md"
out=$(br end "$WD" --phase finish --outcome clean); check "$?" "0" "  an uncommitted doc is no code: it ends clean"
rm -rf "$WD/docs"

WR="$T/wt-later"; LB=claude/laptop/2026-11-05-later; git -C "$T/repo" worktree add -q -b "$LB" "$WR" main
printf 'l = 1\n' > "$WR/l.py"; git -C "$WR" add l.py; git -C "$WR" commit -q -m code
export CLAUDE_CODE_SESSION_ID=later1
rg "$LB" "$WR" finish
out=$(br round "$WR" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "a finish round, then a fix commit"
printf 'l = 2\n' > "$WR/l.py"; git -C "$WR" commit -q -am fix
rg "$LB" "$WR" finish
out=$(br end "$WR" --phase finish --outcome clean); check "$?" "2" "  a review logged after the last round, never recorded: no clean end"
has "$out" "the last round's finish review read" "    the last round's head is the one judged"

WS="$T/wt-s1b"; SB=claude/laptop/2026-11-05-s1b; git -C "$T/repo" worktree add -q -b "$SB" "$WS" main
printf 's = 1\n' > "$WS/s.py"; git -C "$WS" add s.py; git -C "$WS" commit -q -m code
export CLAUDE_CODE_SESSION_ID=s1two
printf 'a.py:1 — [S2] x\nverdict: WRONG\nevidence: traced\n\nb.py:2 — [S1] y\nverdict: UNVERIFIABLE\nevidence: none shown\n' > "$T/vf-s1two"
rg "$SB" "$WS" finish
out=$(br round "$WS" --phase finish --verdicts "$T/vf-s1two" --fixed 1 --check green); check "$?" "0" "round 1 leaves an UNVERIFIABLE S1"
printf 's = 2\n' > "$WS/s.py"; git -C "$WS" commit -q -am fix; rg "$SB" "$WS" finish
out=$(br round "$WS" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "  round 2 finds nothing"
out=$(br end "$WS" --phase finish --outcome clean); check "$?" "2" "  an earlier round's open S1 still holds the finish"

WA="$T/wt-af"; AB=claude/laptop/2026-11-05-af; git -C "$T/repo" worktree add -q -b "$AB" "$WA" main
export CLAUDE_CODE_SESSION_ID=afrun
mkdir -p "$(git -C "$WA" rev-parse --absolute-git-dir)/claude"
printf '{"session": "afrun", "ended": null}\n' > "$(git -C "$WA" rev-parse --absolute-git-dir)/claude/autofinish.json"
out=$(br round "$WA" --found 0 --fixed 0 --check green --note '--phase finish'); check "$?" "2" "the landing's own session never writes the build's record"
has "$out" "its loop is --phase finish" "  saying so"
check "$([ -f "$(git -C "$WA" rev-parse --absolute-git-dir)/claude/build-review.json" ] && echo written || echo none)" "none" "  and nothing is written"
out=$(br round "$WA" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "  its --phase finish round is recorded"

WV="$T/wt-vouch"; VB=claude/laptop/2026-11-05-vouch; git -C "$T/repo" worktree add -q -b "$VB" "$WV" main
mkdir -p "$WV/m/tests/fixtures"
printf 'echo fixture\n' > "$WV/m/tests/config_fixture.sh"
printf '. "$(dirname "$0")/config_fixture.sh"\necho a\n' > "$WV/m/tests/a.sh"
printf 'print(1)\n' > "$WV/m/tests/home_rm.py"
printf 'print(1)\n' > "$WV/m/tests/test_b.py"
printf 'x\n' > "$WV/m/tests/fixtures/f.txt"
printf 'for f in "$D"/*.sh; do bash "$f"; done\npython3 "$D/test_b.py"\npython3 "$D/home_rm.py" x\n' > "$WV/m/tests/check.sh"
mkdir -p "$WV/n/tests"; printf 'bash "$D/x.sh"\n' > "$WV/n/tests/check.sh"
mkdir -p "$WV/s/tests"   # a runner by stem: tests/suites declares them, as wharf-runs' check.sh reads its own
printf '%s\n' 'D="$(cd "$(dirname "$0")" && pwd)"' '[ -f "$D/suites" ] || exit 2' "SUITES=\"\$(sed -e 's/#.*//' \"\$D/suites\")\"" \
  '# test_c is named in this comment only' 'for s in $SUITES; do bash "$D/$s.sh"; done   # test_old: retired' > "$WV/s/tests/check.sh"
printf '%s\n' '# the declared suites' 'test_q_holds' 'orca-x   # a trailing comment' '  test_gone' 'test_src' '#test_c' 'kept' 'test_[q]' 'test_*' > "$WV/s/tests/suites"
for f in test_q test_q_holds orca-x test_c test_src test_old helper slow kept; do printf 'echo %s\n' "$f" > "$WV/s/tests/$f.sh"; done
printf 'print(1)\n' > "$WV/s/tests/test_q_holds.py"; printf '. "$(dirname "$0")/test_src.sh"\n' > "$WV/s/tests/test_q_holds.sh"
# a `suites` that is no regular file or holds a byte sed and Python read differently grants nothing
mkdir -p "$WV/m2/tests/suites" "$WV/k2/tests" "$WV/w2/tests"
for d in m2 k2 w2; do printf '%s\n' 'D="$(cd "$(dirname "$0")" && pwd)"' '[ -f "$D/suites" ] || exit 2' "SUITES=\"\$(sed -e 's/#.*//' \"\$D/suites\")\"" 'for s in $SUITES; do bash "$D/$s.sh"; done' > "$WV/$d/tests/check.sh"; for f in test_y tree test_z test_x test_ok; do printf 'echo %s\n' "$f" > "$WV/$d/tests/$f.sh"; done; done
printf 'echo y\n' > "$WV/m2/tests/suites/test_y"; ln -s test_z "$WV/k2/tests/suites"
printf '# retired\rtest_x\ntest_ok\n' > "$WV/w2/tests/suites"
mkdir -p "$WV/u/tests"; printf '%s\n' 'D="$(cd "$(dirname "$0")" && pwd)"' 'SUITES="$(sed -e "s/#.*//" "$D/suites")"' 'for s in $SUITES; do bash "$D/$s.sh"; done' > "$WV/u/tests/check.sh"
printf 'test_u\n' > "$WV/u/tests/suites"; printf 'echo u\n' > "$WV/u/tests/test_u.sh"   # a list its runner reads another way: no grant
mkdir -p "$WV/r/tests"; printf '%s\n' 'D="$(cd "$(dirname "$0")" && pwd)"' 'for s in test_r; do bash "$D/$s.sh"; done' > "$WV/r/tests/check.sh"; printf 'echo r\n' > "$WV/r/tests/test_r.sh"
printf 'echo x\n' > "$WV/n/tests/x.sh"; printf 'echo by hand\n' > "$WV/n/tests/y.sh"
printf '# a comment: from y import nothing; . y.sh\necho z\n' > "$WV/n/tests/z.sh"
git -C "$WV" add -A; git -C "$WV" commit -q -m tests
check "$(python3 - "$B/build-review" "$WV" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
b = SourceFileLoader("br", sys.argv[1]).load_module()
w = sys.argv[2]
print([b.vouchable(w, n, ()) for n in ("m/tests/a.sh", "m/tests/test_b.py", "m/tests/config_fixture.sh",
                                        "m/tests/home_rm.py", "m/tests/fixtures/f.txt", "m/tests/check.sh")],
      b.vouchable(w, "m/tests/a.sh", None), b.gated_paths(w, "no-such-ref"),
      [b.vouchable(w, n, ()) for n in ("n/tests/x.sh", "n/tests/y.sh", "m/tests/gone.sh")])
PY2
)" "[True, True, False, False, False, False] False None [True, False, False]" \
  "covers vouches past a suite its runner runs alone: never a sourced fixture, a helper, a fixtures/ file, a runner, a script run by hand, a deleted suite, nor anything when the gated list does not read"
check "$(python3 - "$B/build-review" "$WV" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
b = SourceFileLoader("br", sys.argv[1]).load_module()
w = sys.argv[2]
print([b.vouchable(w, "s/tests/%s" % n, ()) for n in ("test_q_holds.sh", "orca-x.sh", "test_q.sh", "test_c.sh",
                                                       "test_gone.sh", "test_src.sh", "test_q_holds.py", "check.sh", "suites")],
      b.vouchable(w, "s/tests/orca-x.sh", ("s/tests/",)), b.vouchable(w, "r/tests/test_r.sh", ()),
      [b.vouchable(w, "s/tests/%s.sh" % n, ()) for n in ("kept", "test_old", "helper", "slow")],
      sorted(b.declared_stems(w, "s/tests", "HEAD")), b.declared_stems(w, "n/tests", "HEAD"), b.declared_stems(w, "none/tests", "HEAD"),
      [b.vouchable(w, "m2/tests/%s.sh" % n, ()) for n in ("test_y", "tree")], b.vouchable(w, "k2/tests/test_z.sh", ()),
      [b.vouchable(w, "w2/tests/%s.sh" % n, ()) for n in ("test_x", "test_ok")], b.vouchable(w, "u/tests/test_u.sh", ()))
PY2
)" "[True, True, False, False, False, False, False, False, False] False False [True, False, False, False] ['kept', 'orca-x', 'test_gone', 'test_q_holds', 'test_src'] frozenset() frozenset() [False, False] False [False, False] False" \
  "a folder's tests/suites declares its stems: a stem it lists vouches (comments and spacing cut), never test_q beside test_q_holds, a stem only a comment names, a deleted or sourced suite, the .py of a stem, the runner, the list itself, a gated path, nor a runner's own text (test_old in a comment, a loop over a literal); no file, no stems; nor a \`suites\` that is a directory or a link, nor a file holding a CR (the whole list grants nothing, though sed would still read test_ok); a word a glob would expand (test_[q], test_*) is dropped; and a list grants nothing where its runner does not hold check.sh's two reading lines"
# each probe of the build review's four rounds stays a case, now through the list (vouchable-stem D1-A): the runner's bash
# is never read for a stem, so no spelling of it grants one; written to a file first, as a quoted heredoc with apostrophes
# inside "$(…)" breaks bash 3.2
cat > "$T/stem_cases.py" <<'PY2'
import re, subprocess, sys
from importlib.machinery import SourceFileLoader
b = SourceFileLoader("br", sys.argv[1]).load_module()
repo = sys.argv[2]
D = 'D="$(cd "$(dirname "$0")" && pwd)"\n'
STEMS = ["a", "slow", "helper"]   # a declared one, one a probe skips and one only a probe names
cases = [  # (label, runner, the stems the old regex reader granted): the build review's probes, each a shape that granted
 ("plain", 'for s in a b; do bash "$D/$s.sh"; done\n', {"a", "b"}),
 ("quoted case", 'for s in a slow; do case $s in "slow") continue;; esac; bash "$D/$s.sh"; done\n', set()),
 ("test skip", 'for s in a slow; do [ "$s" = slow ] && continue; bash "$D/$s.sh"; done\n', set()),
 ("break", 'for s in a stop z; do [ "$s" = stop ] && break; bash "$D/$s.sh"; done\n', set()),
 ("or-skip", 'for s in a slow; do [ "$s" = "slow" ] || bash "$D/$s.sh"; done\n', set()),
 ("sourced loop", 'for s in common; do . "$D/$s.sh"; done\nfor s in t; do bash "$D/$s.sh"; done\n', set()),
 ("echo $s.sh", 'for s in by_hand; do echo "would run $s.sh"; done\nfor s in t; do bash "$D/$s.sh"; done\n', {"t"}),
 ("other folder", 'for s in x; do bash "$D/../f/$s.sh"; done\n', set()),
 ("prefix", 'for s in q; do bash "$D/test_$s.sh"; done\n', set()),
 ("bare", 'for s in x; do bash $s.sh; done\n', set()),
 ("without()", 'SUITES="a slow"\nfor s in $(without "$SUITES" slow); do bash "$D/$s.sh"; done\n', set()),
 ("reassign", 'SUITES="a slow"\nSUITES="a"\nfor s in $SUITES; do bash "$D/$s.sh"; done\n', set()),
 ("reassign later stmt", 'SUITES="a slow"\ntrue; SUITES="a"\nfor s in $SUITES; do bash "$D/$s.sh"; done\n', set()),
 ("append", 'SUITES="a"\nSUITES+=" slow"\nfor s in $SUITES; do bash "$D/$s.sh"; done\n', set()),
 ("list var", 'SUITES="a b"\nfor s in $SUITES; do bash "$D/$s.sh"; done\n', {"a", "b"}),
 ("echo loop same var", 'SKIP="slow"\nfor s in a; do bash "$D/$s.sh"; done\nfor s in $SKIP; do echo "$s.sh"; done\n', {"a"}),
 ("after exit", 'for s in a; do bash "$D/$s.sh"; done\nexit 0\nfor s in helper; do bash "$D/$s.sh"; done\n', {"a"}),
 ("heredoc", 'for s in a; do bash "$D/$s.sh"; done\ncat <<\'EOF\'\nfor s in helper; do bash "$D/$s.sh"; done\nEOF\n', {"a"}),
 ("uncalled fn", 'f() { for s in helper; do bash "$D/$s.sh"; done; }\nbash "$D/a.sh"\n', set()),
 ("usage string", 'echo "usage: SUITES=helper $0"\nSUITES="a"\nfor s in $SUITES; do bash "$D/$s.sh"; done\n', {"a"}),
 ("for in string", 'echo "for s in helper; do bash \\"$D/$s.sh\\"; done"\nfor s in a; do bash "$D/$s.sh"; done\n', {"a"}),
 ("quoted #", 'S="a #x"\nfor s in $S; do bash "$D/$s.sh"; done\n', set()),
 ("trailing comment", 'for s in a; do bash "$D/$s.sh"; done   # old retired\n', {"a"}),
 ("multi-line quote", 'X=\'\nfor s in helper; do bash "$D/$s.sh"; done\n\'\nfor s in a; do bash "$D/$s.sh"; done\n', {"a"}),
 ("fn road", 'SUITES="a slow b"\nrun() {\n  local s=$1\n  case "$s" in slow) return 0;; esac\n  bash "$D/$s.sh"\n}\nfor s in "$@"; do run "$s"; done\n', set()),
 ("fn road uname", 'SUITES="a slow b"\nrun() {\n  local s=$1\n  if [ "$(uname)" != Darwin ]; then\n    case "$s" in\n      slow) echo skip; return 0 ;;\n    esac\n  fi\n  bash "$D/$s.sh"\n}\nfor s in "$@"; do run "$s"; done\n', {"a", "b"}),
 ("fn road list skip", 'SUITES="a slow b"\nSKIP="slow"\nrun() {\n  local s=$1\n  if [ "${SKIP#* $s }" != "$SKIP" ]; then return 0; fi\n  bash "$D/$s.sh"\n}\nfor s in "$@"; do run "$s"; done\n', set()),
 ("fn uncalled", 'SUITES="a"\nrun() {\n  local s=$1\n  bash "$D/$s.sh"\n}\n', set()),
 ("fn absent file", 'SUITES="a"\nrun() {\n  local s=$1\n  if [ ! -f "$D/$s.sh" ]; then return 0; fi\n  bash "$D/$s.sh"\n}\nrun a\n', {"a"}),
 ("D twice", 'D=/tmp\nfor s in a; do bash "$D/$s.sh"; done\n', set()),
 ("py stem in sh loop", 'for s in t; do bash "$D/$s.sh"; done\n', set()),  # read with ext py below
 ("absent-file continue", 'for s in a b; do\n  if [ ! -f "$D/$s.sh" ]; then echo skip; continue; fi\n  bash "$D/$s.sh" || rc=1\ndone\n', {"a", "b"}),
 # round 3: an allow-list, so each shape that is no plain run or a skip that never fires walks nothing
 ("switch or-continue", 'for s in a slow; do [ -n "${RUN_SLOW:-}" ] || continue; bash "$D/$s.sh"; done\n', set()),
 ("-z switch and list", 'OPTIN=" slow "\nfor s in a slow; do if [ -z "${RUN_ALL:-}" ] && [ "${OPTIN#* $s }" != "$OPTIN" ]; then continue; fi; bash "$D/$s.sh"; done\n', set()),
 ("uname or list", 'SKIP=" slow "\nfor s in a slow; do if [ "$(uname)" = Darwin ] || [ "${SKIP#* $s }" != "$SKIP" ]; then continue; fi; bash "$D/$s.sh"; done\n', set()),
 ("present-file skip", 'for s in a b; do [ ! -f "$D/$s.sh" ] || continue; bash "$D/$s.sh"; done\n', set()),
 ("switch or list", 'SKIP=" slow "\nfor s in a slow; do if [ -n "${NEVER:-}" ] || [ "${SKIP#* $s }" != "$SKIP" ]; then continue; fi; bash "$D/$s.sh"; done\n', set()),
 ("positive guard", 'for s in a b c; do [ "$s" = a ] && bash "$D/$s.sh"; done\n', set()),
 ("run under a switch", 'for s in a heavy; do if [ -n "${RUN_ALL:-}" ]; then bash "$D/$s.sh" || rc=1; fi; done\n', set()),
 ("run under if false", 'for s in helper; do if false; then bash "$D/$s.sh"; fi; done\n', set()),
 ("typeset", 'SUITES="a slow"\ntypeset SUITES=a\nfor s in $SUITES; do bash "$D/$s.sh"; done\n', set()),
 ("printf -v", 'SUITES="a slow"\nprintf -v SUITES "%s" a\nfor s in $SUITES; do bash "$D/$s.sh"; done\n', set()),
 ("for over the list", 'SUITES="a slow"\nfor SUITES in a; do :; done\nfor s in $SUITES; do bash "$D/$s.sh"; done\n', set()),
 ("unconditional narrowing", 'SUITES="a slow"\n  SUITES="$(without "$SUITES" slow)"\nfor s in $SUITES; do bash "$D/$s.sh"; done\n', set()),
 ("nested loop then break", 'for s in a b c; do bash "$D/$s.sh" || rc=1; for x in 1; do :; done; [ "$s" = a ] && break; done\n', set()),
 ("echo done then break", 'for s in a slow; do bash "$D/$s.sh"; echo done; break; done\n', set()),
 ("variable rewritten", 'for s in test_a; do s=${s#test_}; bash "$D/$s.sh"; done\n', set()),
 ("exec", 'for s in a b; do exec bash "$D/$s.sh"; done\n', set()),
 ("ansi-c quote", "for s in a b c; do echo $'it\\'s'; [ \"$s\" = a ] && break; echo it\\'s; bash \"$D/$s.sh\"; done\n", set()),
 ("quoted << then heredoc", 'for s in a; do bash "$D/$s.sh"; done\necho "<<X"; cat <<\'END\'\nfor s in helper; do bash "$D/$s.sh"; done\nEND\n', {"a"}),
 ("quoted run", 'for s in helper; do echo \'would: bash "$D/$s.sh"\'; done\n', set()),
 (";# comment", 'for s in helper; do :;# bash "$D/$s.sh"\ndone\n', set()),
 ("&& exit", 'true && exit 0\nfor s in helper; do bash "$D/$s.sh"; done\n', set()),
 ("; exit", 'true; exit 0\nfor s in helper; do bash "$D/$s.sh"; done\n', set()),
 ("loop in an if", 'if false; then\nfor s in helper; do bash "$D/$s.sh"; done\nfi\n', set()),
 ("export D", 'export D=/elsewhere\nfor s in a; do bash "$D/$s.sh"; done\n', set()),
 ("D +=", 'D+="/sub"\nfor s in a; do bash "$D/$s.sh"; done\n', set()),
 ("switch set by &&", 'true && FAST=1\nfor s in a slow; do if [ -n "${FAST:-}" ]; then continue; fi; bash "$D/$s.sh"; done\n', set()),
 ("CI as a switch", 'SLOW=" slow "\nfor s in a slow; do if [ -n "${CI:-}" ] && [ "${SLOW#* $s }" != "$SLOW" ]; then continue; fi; bash "$D/$s.sh"; done\n', set()),
 ("unreadable list", 'SKIP="$(printf " %s " slow)"\nfor s in a slow; do [ "${SKIP#* $s }" != "$SKIP" ] || bash "$D/$s.sh"; done\n', set()),
 ("hand-run switch", 'L=" slow "\nfor s in a slow; do if [ -n "${HANDRUN:-}" ] && [ "${L#* $s }" != "$L" ]; then continue; fi; bash "$D/$s.sh"; done\n', {"a", "slow"}),
 ("absent-file and a name", 'for s in a t_x; do\n  if [ "$s" = t_x ] && [ ! -f "$D/$s.sh" ] && [ ! -f "$M/x" ]; then\n    echo skip; continue\n  fi\n  bash "$D/$s.sh" || rc=1\ndone\n', {"a"}),
 ("parallel", 'for s in a b; do bash "$D/$s.sh" > "$O/$s" 2>&1 & pids+=($!); done\n', {"a", "b"}),
]
subprocess.run(["mkdir", "-p", repo], check=True)
git = lambda *a: subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t"] + list(a), check=True, capture_output=True)
git("init", "-q")
for i, (label, r, _) in enumerate(cases):
    for kind in ("cd" if i < 6 else "c"):   # c: the runner alone; d: the same runner and a list declaring `a` (the first six)
        folder = "%s%d/tests" % (kind, i)
        subprocess.run(["mkdir", "-p", "%s/%s" % (repo, folder)], check=True)
        open("%s/%s/check.sh" % (repo, folder), "w").write(D + r)
        for s in STEMS:
            open("%s/%s/%s.sh" % (repo, folder, s), "w").write("echo %s\n" % s)
        if kind == "d":
            open("%s/%s/suites" % (repo, folder), "w").write("# the list\na\n")
git("add", "-A"); git("commit", "-q", "-m", "probes")
bad = 0
for i, (label, r, _) in enumerate(cases):
    for kind in ("cd" if i < 6 else "c"):
        for s in STEMS:
            base = s + ".sh"
            old = bool(re.search(r"(?<![\w.-])%s\b" % re.escape(base), D + r) or re.search(r"\*\.sh\b", D + r))   # main's two roads
            want = old   # a d-runner never holds check.sh's reading lines, so its list grants nothing
            got = b.vouchable(repo, "%s%d/tests/%s" % (kind, i, base), ())
            if got != want:
                bad += 1
                print("FAIL", label, kind, s, "got", got, "want", want)
print("failures:", bad)
PY2
out=$(python3 "$T/stem_cases.py" "$B/build-review" "$T/stem-probes" 2>&1 | tail -20)
check "$(printf '%s\n' "$out" | tail -1)" "failures: 0" "no spelling of a runner's bash grants a stem (a case, a test, a list, a switch, a guard, a nested loop, exec, a quoted or commented run, a heredoc, another folder, a prefix): only main's base-name and glob roads and the folder's tests/suites list do"
printf '%s\n' "$out" | grep FAIL || true
cat > "$T/own_list.py" <<'PY2'
import subprocess, sys
from importlib.machinery import SourceFileLoader
b = SourceFileLoader("br", sys.argv[1]).load_module()
repo = sys.argv[3]
subprocess.run(["mkdir", "-p", repo + "/w/tests"], check=True)
subprocess.run(["cp", sys.argv[2], repo + "/w/tests/suites"], check=True)
subprocess.run(["git", "-C", repo, "init", "-q"], check=True)
subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "list"], check=True)
r = b.declared_stems(repo, "w/tests", "HEAD")
print("test_queue" in r, "test_build_review" in r, "config_fixture" in r, "check" in r, "suites" in r,
      b.reads_suites(open(sys.argv[4]).read()), len(r))
PY2
check "$(python3 "$T/own_list.py" "$B/build-review" "$B/../tests/suites" "$T/own-list" "$B/../tests/check.sh" 2>&1 | sed 's/ [0-9]*$//')" "True True False False False True" \
  "wharf-runs' own tests/suites: test_queue and this suite vouch by stem; a fixture, the runner and the list itself never; its check.sh holds the two reading lines"
check "$(python3 -c 'import sys
from importlib.machinery import SourceFileLoader
b = SourceFileLoader("br", sys.argv[1]).load_module()
print([b.bar_code_path(n) for n in ("modules/wharf-runs/tests/suites", "modules/wharf-runs/tests/check.sh", "modules/wharf-runs/tests/test_queue.sh")])' "$B/build-review" 2>&1)" "[True, True, False]" \
  "a folder's tests/suites is code at the bar, as its check.sh is: a confirmed finding on the list grants a round"
unset CLAUDE_CODE_SESSION_ID


echo "== the fix review's findings: a finish round with no head, an earlier S1 in covers, hedges and shapes"
WN="$T/wt-nohead"; NB=claude/laptop/2026-11-05-nohead; git -C "$T/repo" worktree add -q -b "$NB" "$WN" main
printf 'n = 1\n' > "$WN/n.py"; git -C "$WN" add n.py; git -C "$WN" commit -q -m code
export CLAUDE_CODE_SESSION_ID=nohead1
out=$(br round "$WN" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "a finish round with no logged review head"
out=$(br end "$WN" --phase finish --outcome clean); check "$?" "2" "  no clean end: no review is known to have read it"
out=$(br round "$WN" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "  and the round it names is granted: the loop moves"
cat > "$T/vf-shapes4" <<'VF'
a.py:1 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: A — S1 is built and green; nothing else waits
Reversible: yes

b.py:2 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: A — a lock, which holds when two runs race
Reversible: yes

c.py:3 — [S2] x
verdict: WRONG
evidence: traced
fix: a) refuse; b) warn
➤ Recommended: a) refuse
Reversible: yes

d.py:4 — [S2] x
verdict: WRONG
evidence: traced
fix: two ways:
- **A** — a lock
- **B** — a queue
➤ Recommended: **A** — a lock
Reversible: yes

e.py:5 — [S2] x
verdict: WRONG
evidence: traced
fix: Option 1 — a lock; Option 2 — a queue
➤ Recommended: 1
Reversible: yes

f.py:6 — [S2] x
verdict: WRONG
evidence: traced
fix: A) a lock; B) a queue
➤ Recommended: B only if the queue is shared
Reversible: yes

g.py:7 — [S2] x
verdict: WRONG
evidence: traced
fix: quote the path
➤ Recommended: A: quote the path. Reversible: yes

h.py:8 — [S2] x
verdict: WRONG
evidence: traced
fix: change `for (k, e) in rows` to `for (a, b) in rows`

i.py:9 — [S2] x
verdict: WRONG
evidence: traced
fix: return None when either git call fails or the file does not parse
VF
printf -- '- check: `true`\n' > "$T/repo/AGENTS.md"
out=$(br picks "$T/vf-shapes4" "$W")
check "$(printf '%s\n' "$out" | cut -d' ' -f1-2 | tr '\n' ' ')" "take a.py:1 take b.py:2 take c.py:3 take d.py:4 take e.py:5 ask f.py:6 stop g.py:7 fix h.py:8 fix i.py:9 " \
  "a hedge word deep in the reason, a bare a), a bold A and Option 1's digit are taken; only if asks (S13); the Recommended line lists no option; (k, e) and a condition's either are fixes"
rm -f "$T/repo/AGENTS.md"

echo "== the narrow round: one round past the cap over the capped round's fix (review-narrow-round, the owner 2026-11-08)"
printf '2\n' > "$K"; export REVIEW_GATE_LOG="$T/log/rg-narrow.jsonl"
NK="$(cfg_own wharf-runs/build-review-narrow)"
nwt2() { local w="$T/wt-n-$1"; git -C "$T/repo" worktree add -q -b "claude/laptop/2026-11-08-n-$1" "$w" main
  printf 'n = 1\n' > "$w/n.py"; git -C "$w" add n.py; git -C "$w" commit -q -m code; printf '%s' "$w"; }
nbr() { git -C "$1" rev-parse --abbrev-ref HEAD; }
# two rounds to the cap of 2, each a finding fixed after its review; $2: round 2's --fixed, $3: its --check, $4: phase
tocap() { local w="$1" pf=""; [ "${4:-build}" = finish ] && pf="--phase finish"
  rg "$(nbr "$w")" "$w" "${4:-build}"; printf 'n = 2\n' > "$w/n.py"; git -C "$w" commit -qam "round 1's fix"
  br round "$w" $pf --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
  rg "$(nbr "$w")" "$w" "${4:-build}"; RV=$(git -C "$w" rev-parse HEAD)
  printf 'n = 3\n' > "$w/n.py"; git -C "$w" commit -qam "round 2's fix"; FIX=$(git -C "$w" rev-parse HEAD)
  br round "$w" $pf --verdicts "$(vf 1)" --fixed "$2" --check "$3"; }

echo "-- granted, and clean: the loop ends clean, reached by the narrow round"
export CLAUDE_CODE_SESSION_ID=nar1; WA=$(nwt2 a); RA="$(git -C "$WA" rev-parse --absolute-git-dir)/claude/build-review.json"
tocap "$WA" 1 green > "$T/tocap.out" 2>&1; check "$?" "0" "the capped round: its one finding fixed, the check green"; out=$(cat "$T/tocap.out")
has "$out" "round 2 of 2 recorded — the cap: its findings are fixed and the check green, so one narrow round over the fix is granted (build-review narrow $WA says what it reviews)" \
  "  told a narrow round is granted, naming the read that says what it reviews"
out=$(br narrow "$WA"); check "$?" "0" "narrow: granted (exit 0)"
has "$out" "narrow round granted: round 3 reviews only the fix since the capped round's review read ${RV:0:9}, up to ${FIX:0:9}" "  the range: the capped round's reviewed head to the fix tip"
has "$out" "the slice: git diff $RV $FIX" "  the slice a reviewer reads, whole: main did not move"
has "$out" "judge that diff and the code it touches, nothing older" "  its reviewers judge that diff alone"
has "$out" "--fixed 0 --check green" "  and how it is recorded"
has "$out" "the capped round's confirmed findings, which the fix was to fix:" "  with the findings the fix was to fix (round 2's verifier)"
has "$out" "    a.py:0 — [S2] a defect" "    verbatim, its WRONG block"
has "$out" "one the slice leaves unfixed is a real finding of this round" "    and that one left unfixed is real"
check "$(br narrow "$WA" --json | js /dev/stdin 'd["granted"], d["round"], d["from"] == sys.argv[3], d["to"] == sys.argv[4], d["main_moved"], d["paths"], d["ancestor"]' "$RV" "$FIX")" \
  "(True, 3, True, True, False, None, True)" "  --json: the same, as one object"
check "$(br narrow "$WA" --json | js /dev/stdin 'd["findings"].splitlines()[:2]')" "['a.py:0 — [S2] a defect', 'verdict: WRONG']" "    the findings in it too"
out=$(br round "$WA" --found 0 --fixed 0 --check green); check "$?" "2" "the narrow round recorded before its own review: refused (exit 2)"
has "$out" "the narrow round's own review comes first" "  saying so"
out=$(br round "$WA" --found 0 --fixed 1 --check green); check "$?" "2" "  so is one recorded with a fix: a narrow round fixes nothing"
has "$out" "record it with --fixed 0 --check green" "    saying how"
check "$(js "$RA" 'len(d["rounds"])')" "2" "  and nothing is written"
python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "repo", "branch": sys.argv[1], "phase": "build", "head": sys.argv[2]}))' \
  "$(nbr "$WA")" "$(git -C "$WA" rev-parse HEAD~2)" >> "$REVIEW_GATE_LOG"
out=$(br round "$WA" --found 0 --fixed 0 --check green); check "$?" "2" "  a narrow review that read other code than the fix tip's: refused"
has "$out" "not the fix tip's code at ${FIX:0:9}" "    saying so"
rg "$(nbr "$WA")" "$WA"   # the narrow review: review-gate's line, its head the fix tip
out=$(br round "$WA" --found 0 --fixed 0 --check green); check "$?" "0" "the narrow round, past the cap: recorded"
has "$out" "narrow round 3, past the cap of 2, over ${RV:0:9}..${FIX:0:9}, recorded — nothing found and the check green: end it (--outcome clean)" "  told to end clean"
check "$(js "$RA" '[(r["from"] == sys.argv[3], r["to"] == sys.argv[4], r["fix_tip"] == sys.argv[4], r["main_moved"]) for r in [d["rounds"][2]["narrow"]]][0]' "$RV" "$FIX")" \
  "(True, True, True, False)" "  the record keeps its range"
NREF="refs/build-review/$(nbr "$WA")"
check "$(git -C "$WA" log -1 --format=%s "$NREF")" "Review round 3 (narrow) — found 0, fixed 0, left 0, check green" "  its commit on the round ref says narrow"
has "$(git -C "$WA" log -1 --format=%B "$NREF")" "narrow=${RV:0:12}..${FIX:0:12}" "  its trailer carries the range"
out=$(br narrow "$WA"); check "$?" "3" "a second narrow round: none (exit 3)"
has "$out" "ran its narrow round already: one per loop" "  saying so"
out=$(br round "$WA" --found 0 --fixed 0 --check green); check "$?" "4" "  and a round after a clean narrow round is no round (the grant's rule)"
out=$(br end "$WA" --outcome clean); check "$?" "0" "it ends clean"
has "$out" "ended clean after 3 round(s), the last a narrow round over the fix" "  saying the narrow round reached it"
check "$(tail -1 "$BUILD_REVIEW_LOG" | js /dev/stdin 'd["outcome"], d["reached_by"], len(d["rounds"])')" "('clean', 'narrow', 3)" "  the log line records it reached by the narrow round"
check "$(git -C "$WA" log -1 --format=%s "$NREF")" "Review loop ended clean after 3 round(s), the last a narrow round" "  and the clean commit"
out=$(CLAUDE_CODE_SESSION_ID=other BUILD_REVIEW_GATE="$GS" "$B/build-review" covers "$WA" --base main 2>&1); check "$?" "0" "covers vouches for the narrow round's head, as for any last review"
has "$out" "the last a narrow round over its fix" "  naming it"
out=$(CLAUDE_CODE_SESSION_ID=other BUILD_REVIEW_GATE="$GS" "$B/build-review" covers "$WA" --base main --road yard 2>&1); check "$?" "1" "  the yard's read refuses a narrow end (S8): it lands only after a whole review"
has "$out" "the yard lands only after a whole review" "    saying so"
br gate "$WA" --session nar1 >/dev/null; check "$?" "0" "  and gate lets it launch"

echo "-- granted, and a finding: the cap stands, no second narrow round"
export CLAUDE_CODE_SESSION_ID=nar2; WB=$(nwt2 b)
tocap "$WB" 1 green >/dev/null; rg "$(nbr "$WB")" "$WB"
out=$(br round "$WB" --verdicts "$(vf 1)" --fixed 0 --check green); check "$?" "0" "the narrow round that confirmed a finding: recorded"
has "$out" "— it found 1 real: the cap stands, end it (--outcome cap) and name what is left" "  told the cap stands"
out=$(br narrow "$WB"); check "$?" "3" "  no second narrow round"
out=$(br round "$WB" --verdicts "$(vf 1)" --fixed 1 --check green); check "$?" "3" "  a round after it: the cap (exit 3)"
has "$out" "2 rounds already, the cap and its narrow round" "    in the cap's words"
out=$(br end "$WB" --outcome clean); check "$?" "2" "  a clean end: refused, its last round found one"
out=$(br end "$WB" --outcome cap); check "$?" "0" "  it ends cap, as today"
br gate "$WB" --session nar2 >/dev/null; check "$?" "1" "  and gate refuses its launch"

echo "-- not granted: a finding left open, a red check, a move after the fix tip, dirt, no reviewed head, the key off"
export CLAUDE_CODE_SESSION_ID=nar3; WC2=$(nwt2 c)
out=$(tocap "$WC2" 0 green 2>&1); has "$out" "round 2 of 2 recorded — the cap: end it (--outcome cap)" "a capped round that left its finding: the cap, no offer"
out=$(br narrow "$WC2"); check "$?" "3" "  narrow: none (exit 3, the cap's code)"
has "$out" "no narrow round: the capped round left 1 real finding(s) unfixed; the cap stands" "  saying why"
rg "$(nbr "$WC2")" "$WC2"
out=$(br round "$WC2" --found 0 --fixed 0 --check green); check "$?" "3" "  a round past the cap: refused as today"
has "$out" "(no narrow round: the capped round left 1 real finding(s) unfixed)" "    naming why no narrow round"
export CLAUDE_CODE_SESSION_ID=nar4; WD=$(nwt2 d)
tocap "$WD" 1 red >/dev/null
out=$(br narrow "$WD"); check "$?" "3" "a red check on the fix: none"
has "$out" "check was red, not green on the fix" "  saying why"
export CLAUDE_CODE_SESSION_ID=nar5; WE=$(nwt2 e)
tocap "$WE" 1 green >/dev/null
printf 'n = 4\n' > "$WE/n.py"; out=$(br narrow "$WE"); check "$?" "3" "an uncommitted change after the fix: none"
has "$out" "uncommitted changes (n.py)" "  saying why"
git -C "$WE" commit -qam "a change after the green check"
out=$(br narrow "$WE"); check "$?" "3" "a commit after the fix tip's green check: none"
has "$out" "differs from the fix tip ${FIX:0:9} whose check was green" "  saying why"
export CLAUDE_CODE_SESSION_ID=nar6; WG=$(nwt2 g)
for i in 1 2; do br round "$WG" --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null; done
out=$(br narrow "$WG"); check "$?" "3" "no review-gate line behind the capped round: none, the fix has no range"
has "$out" "no review-gate line shows which commit the capped round's review read" "  saying why"
out=$(br narrow "$WG" --json); check "$?" "3" "  --json: exit 3 too"
check "$(printf '%s' "$out" | js /dev/stdin 'd["granted"], d["why"][:20]')" "(False, 'no review-gate line ')" "    and the reason as one object"
export CLAUDE_CODE_SESSION_ID=nar7; WH=$(nwt2 h)
tocap "$WH" 1 green >/dev/null
printf 'off\n' > "$NK"
out=$(br narrow "$WH"); check "$?" "3" "the key off: none"
has "$out" "wharf-runs/build-review-narrow is off" "  saying so"
rg "$(nbr "$WH")" "$WH"
out=$(br round "$WH" --found 0 --fixed 0 --check green); check "$?" "3" "  and the round past the cap is the cap, as before this step"
check "$(br limit build-review-narrow)" "off" "limit: off, from the key"
printf 'maybe\n' > "$NK"; out=$(br limit build-review-narrow); check "$out" "$(printf 'build-review: wharf-runs/build-review-narrow is neither on nor off — the default, on\non')" "  a value it does not know: on, said on stderr"
rm -f "$NK"; check "$(br limit wharf-runs/build-review-narrow)" "on" "  no key: on by default"
out=$(br narrow "$WH"); check "$?" "0" "  the key gone: granted again, read at each call"
out=$(CLAUDE_CODE_SESSION_ID=someone br narrow "$WH"); check "$?" "3" "another session's loop: none for it"
has "$out" "this session keeps no open build loop" "  saying so"
check "$(js "$(git -C "$WH" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["session"]')" "nar7" "  and the read writes no record"

export CLAUDE_CODE_SESSION_ID=nar10; WZ=$(nwt2 z)
rg "$(nbr "$WZ")" "$WZ"; printf 'n = 2\n' > "$WZ/n.py"; git -C "$WZ" commit -qam fix1
br round "$WZ" --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
rg "$(nbr "$WZ")" "$WZ"; git -C "$WZ" commit -q --allow-empty -m "a fix that changes nothing"
out=$(br round "$WZ" --verdicts "$(vf 1)" --fixed 1 --check green); has "$out" "round 2 of 2 recorded — the cap: end it (--outcome cap)" \
  "a capped round whose fix changed nothing since its review: no offer (the round-1 verifier's finding)"
out=$(br narrow "$WZ"); check "$?" "3" "  narrow: none, the finding was never fixed"
has "$out" "the capped round's fix changed nothing since its review read" "  saying why"
rg "$(nbr "$WZ")" "$WZ"
out=$(br round "$WZ" --found 0 --fixed 0 --check green); check "$?" "3" "  and a clean round over that empty slice is the cap, never a clean end's road"

echo "-- main moved between the review and the fix: the slice keeps the branch's own paths"
export CLAUDE_CODE_SESSION_ID=nar8; WM=$(nwt2 m)
rg "$(nbr "$WM")" "$WM"; printf 'n = 2\n' > "$WM/n.py"; git -C "$WM" commit -qam fix1
br round "$WM" --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
rg "$(nbr "$WM")" "$WM"; RVM=$(git -C "$WM" rev-parse HEAD)
MB2=$(git -C "$T/repo" rev-parse main); MW2="$T/wt-main-n"; git -C "$T/repo" worktree add -q --detach "$MW2" main
printf 'z = 1\n' > "$MW2/z.py"; git -C "$MW2" add z.py; git -C "$MW2" commit -q -m "main moves again"
git -C "$T/repo" update-ref refs/heads/main "$(git -C "$MW2" rev-parse HEAD)" "$MB2"
printf 'n = 3\n' > "$WM/n.py"; git -C "$WM" commit -qam fix2; git -C "$WM" merge -q --no-edit main
br round "$WM" --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
check "$(br narrow "$WM" --json | js /dev/stdin 'd["granted"], d["main_moved"], d["paths"], d["from"] == sys.argv[3]' "$RVM")" "(True, True, ['n.py'], True)" \
  "granted, main moved: the slice names the branch's own paths, never main's z.py"
has "$(br narrow "$WM")" "the slice: git --literal-pathspecs diff $RVM $(git -C "$WM" rev-parse HEAD) -- n.py" "  the slice, limited"

echo "-- the finish phase: the landing's own loop gets the same narrow round"
export CLAUDE_CODE_SESSION_ID=narf; WF2=$(nwt2 f); RF2="$(git -C "$WF2" rev-parse --absolute-git-dir)/claude/build-review-finish.json"
out=$(tocap "$WF2" 1 green finish 2>&1); has "$out" "so one narrow round over the fix is granted (build-review narrow $WF2 --phase finish says what it reviews)" "a finish's capped round: offered, by its phase"
out=$(br narrow "$WF2"); check "$?" "3" "  the build's phase keeps no loop here: none"
out=$(br narrow "$WF2" --phase finish); check "$?" "0" "  --phase finish: granted"
has "$out" "review-gate plan and merge --phase finish" "    its review logged as the finish's"
rg "$(nbr "$WF2")" "$WF2" build
out=$(br round "$WF2" --phase finish --found 0 --fixed 0 --check green); check "$?" "2" "  a build-phase line is no finish review: refused"
rg "$(nbr "$WF2")" "$WF2" finish
out=$(br round "$WF2" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "  the narrow round after its finish review: recorded"
out=$(br end "$WF2" --phase finish --outcome clean); check "$?" "0" "  and the landing's loop ends clean"
check "$(js "$RF2" 'd["phase"], d["outcome"], d["reached_by"], len(d["rounds"])')" "('finish', 'clean', 'narrow', 3)" "    reached by the narrow round, in the finish's record"

echo "-- the divergence rules judge the narrow round as any round"
export CLAUDE_CODE_SESSION_ID=nar9; WR=$(nwt2 r)
tocap "$WR" 1 green >/dev/null; rg "$(nbr "$WR")" "$WR"
printf 'arm\n' > "$DM"; printf '1\n' > "$(cfg_own wharf-runs/diverge-floor)"
out=$(br round "$WR" --verdicts "$(vf 1)" --fixed 0 --check green); check "$?" "5" "an armed rule A at the narrow round (the count's round 3): exit 5, as at any round"
has "$out" "rule A — round 3 of the count found 1 real" "  rule A's evidence"
out=$(br narrow "$WR"); check "$?" "3" "  narrow after an armed hit: none (the stop holds every round)"
has "$out" "hit an armed rule and no answer followed: end it diverging" "    saying the end it owes, never the cap"
check "$(js "$(git -C "$WR" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["rounds"][2]["diverge"]["rules"], "narrow" in d["rounds"][2]')" "(['A'], True)" "  the narrow round carries the hit"
out=$(br end "$WR" --outcome diverging --why "D1 redesign"); check "$?" "0" "  and the loop ends diverging"
rm -f "$DM" "$(cfg_own wharf-runs/diverge-floor)"
printf '5\n' > "$K"; unset REVIEW_GATE_LOG
export CLAUDE_CODE_SESSION_ID=s0

echo "== the bar: a further round only for a confirmed S1/S2 on a code path (docs/review-economy-2026-11-10.md S1, D1-B)"
BK="$(cfg_own wharf-runs/build-review-bar)"; rm -f "$BK"
export REVIEW_GATE_LOG="$T/log/rg-bar.jsonl"
BR="$T/bar"; git init -q -b main "$BR"; mkdir -p "$BR/.claude" "$BR/tests"
printf '{"autofinish_exclude": ["gated/", "tests/test_g.sh"]}\n' > "$BR/.claude/workflow.json"
printf 'a = 1\n' > "$BR/a.py"; printf 'true\n' > "$BR/tests/test_a.sh"
git -C "$BR" add .claude a.py tests; git -C "$BR" commit -q -m init
bwt() { local w="$T/wt-bar-$1"; git -C "$BR" worktree add -q -b "claude/laptop/2026-11-11-bar-$1" "$w" main; printf '%s' "$w"; }
brec() { printf '%s' "$(git -C "$1" rev-parse --absolute-git-dir)/claude/build-review.json"; }
rgb() {   # a review-gate line of phase $2 (build) for worktree $1, head its tip: the commit that round's review read
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "bar", "branch": sys.argv[1], "phase": sys.argv[3], "head": sys.argv[2]}))' \
    "$(git -C "$1" rev-parse --abbrev-ref HEAD)" "$(git -C "$1" rev-parse HEAD)" "${2:-build}" >> "$REVIEW_GATE_LOG"; }
# a verifier's report from `head|verdict[|class]` arguments, one block each, evidence on every block
vfb() { f="$T/vfb-$RANDOM$RANDOM"; : > "$f"
  for b in "$@"; do h=${b%%|*}; r=${b#*|}; v=${r%%|*}; c=""; [ "$r" != "$v" ] && c=${r#*|}
    printf '%s\nverdict: %s\n' "$h" "$v" >> "$f"; [ -n "$c" ] && printf 'class: %s\n' "$c" >> "$f"
    printf 'evidence: traced, x=1 gives 2\n\n' >> "$f"; done
  printf '%s' "$f"; }
# the bar's reading of a report in worktree $2 of repo $3: at_bar wrong classes
bj() { python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; b = L("br", sys.argv[1]).load_module()
r = b.bar_judge(open(sys.argv[2]).read(), sys.argv[3], sys.argv[4]); print(r["at_bar"], r["wrong"], sorted(r["classes"].items()))' "$B/build-review" "$1" "$2" "$3" 2>&1; }
WB=$(bwt read)
echo "-- which paths and severities meet the default bar, code"
check "$(br limit build-review-bar)" "code" "no key: the bar is code, the default"
check "$(bj "$(vfb 'tests/test_a.sh:3 — [S2] a weak case|WRONG')" "$WB" "$BR")" "0 1 [('?', 1)]" "an S2 in a suite under tests/: confirmed, below the bar"
check "$(bj "$(vfb 'tests/check.sh:1 — [S2] skips a suite|WRONG')" "$WB" "$BR")" "1 1 [('?', 1)]" "  a suite runner is code: at the bar"
check "$(bj "$(vfb 'docs/x.md:1 — [S1] a wrong rule|WRONG' 'TODO.md:2 — [S2] x|WRONG' 'modules/m/CHANGELOG.md:3 — [S2] x|WRONG')" "$WB" "$BR" | cut -d' ' -f1-2)" "0 3" "  docs/, TODO.md and a CHANGELOG are prose: below, an S1 there too"
check "$(bj "$(vfb 'README.md:4 — [S2] a wrong rule|WRONG' 'modules/m/skills/s/SKILL.md:9 — [S2] a wrong step|WRONG')" "$WB" "$BR" | cut -d' ' -f1-2)" "2 2" "  a README and a skill are code: at the bar"
check "$(bj "$(vfb 'a.py:1 — [S3] a message detail|WRONG|B' 'a.py:2 — [S2] not this build|OK-BUT')" "$WB" "$BR")" "0 1 [('B', 1)]" "  an S3 on code is below; an OK-BUT is no confirmed finding"
check "$(bj "$(vfb '`a.py:3` — [S2] x|WRONG|A' '**tests/test_a.sh:3** — [S2] x|WRONG|B' "$WB/tests/test_a.sh:4 — [S2] x|WRONG|B")" "$WB" "$BR")" "1 3 [('A', 1), ('B', 2)]" "  a head in backticks or bold, or by the worktree's absolute path, reads its path"
check "$(bj "$(vfb 'the loop — [S2] an unnamed place|WRONG')" "$WB" "$BR" | cut -d' ' -f1)" "1" "  a head with no path reads as at the bar"
check "$(bj "$(vfb 'tests/test_g.sh:1 — [S2] a gated suite|WRONG' 'gated/x.sh:1 — [S2] x|WRONG')" "$WB" "$BR" | cut -d' ' -f1)" "2" "  a path on autofinish_exclude grants, a tests/ one included"
printf 'a.py:1 — [S2] x\nverdict: WRONG\nevidence: none\n' > "$T/vfb-none"
check "$(bj "$T/vfb-none" "$WB" "$BR" | cut -d' ' -f1-2)" "0 0" "  a WRONG with no evidence is no confirmed finding, as verdicts reads it"
echo "-- the other bars"
printf 's1\n' > "$BK"
check "$(bj "$(vfb 'a.py:1 — [S2] x|WRONG' 'a.py:2 — [S1] y|WRONG' 'a.py:3 — z|WRONG' 'tests/test_g.sh:1 — [S2] g|WRONG' 'tests/test_a.sh:1 — [S1] t|WRONG')" "$WB" "$BR" | cut -d' ' -f1-2)" "3 5" \
  "s1: an S1 on code, a head with no severity, and an S2 on a gated path; an S2 on code and an S1 in tests/ are below"
printf 'class-a\n' > "$BK"
check "$(bj "$(vfb 'a.py:1 — [S3] x|WRONG|A' 'a.py:2 — [S2] y|WRONG|B' 'a.py:3 — [S2] z|WRONG' 'docs/x.md:1 — [S1] d|WRONG|A' 'tests/test_g.sh:1 — [S2] g|WRONG|C')" "$WB" "$BR" | cut -d' ' -f1-2)" "3 5" \
  "class-a: class A on code at any severity, a block with no class line, and a gated S2; class B on code and class A in docs/ are below"
printf 'any\n' > "$BK"
check "$(bj "$(vfb 'docs/x.md:1 — [S2] x|WRONG' 'tests/test_a.sh:1 — [S2] y|WRONG' 'a.py:1 — [S3] z|WRONG')" "$WB" "$BR" | cut -d' ' -f1-2)" "2 3" "any: every confirmed S1 and S2, as before the bar; S3 never"
printf 'strict\n' > "$BK"
out=$(br limit build-review-bar); check "$out" "$(printf 'build-review: wharf-runs/build-review-bar is none of any, code, s1, class-a — the default, code\ncode')" "a value it does not know: code, said on stderr"
printf 'Class-A\n' > "$BK"; check "$(br limit wharf-runs/build-review-bar)" "class-a" "  a value in another case reads"
rm -f "$BK"
VB="$T/vault"; git init -q -b main "$VB"; mkdir -p "$VB/.claude" "$VB/memory"; printf '{"in_place": ["memory/"]}\n' > "$VB/.claude/workflow.json"
printf 'a record\n' > "$VB/memory/a.md"   # tracked: the vault's shape, by pr route
git -C "$VB" add .claude memory; git -C "$VB" commit -q -m init; git -C "$VB" worktree add -q -b claude/laptop/2026-11-11-v "$T/wt-vault" main
check "$(bj "$(vfb 'docs/x.md:1 — [S2] x|WRONG')" "$T/wt-vault" "$VB" | cut -d' ' -f1)" "1" "in the vault (in_place) prose is code: at the bar"
printf '{torn\n' > "$BR/.claude/workflow.json"
check "$(bj "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG')" "$WB" "$BR" | cut -d' ' -f1)" "1" "an exclude list that does not read: every confirmed S1 and S2 is at the bar"
git -C "$BR" checkout -q -- .claude/workflow.json

echo "-- the round: below the bar grants no further round, and ends clean though its fixes moved the code"
export CLAUDE_CODE_SESSION_ID=bar1; W1=$(bwt one); R1=$(brec "$W1")
printf 'true # weak\n' > "$W1/tests/test_a.sh"; git -C "$W1" commit -qam work; rgb "$W1"
printf 'true # fixed\n' > "$W1/tests/test_a.sh"; printf 'a = 1  # clearer\n' > "$W1/a.py"; git -C "$W1" commit -qam "round 1's fixes in passing"
out=$(br round "$W1" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] a weak case|WRONG|B' 'a.py:1 — [S3] a comment|WRONG|D')" --fixed 1 --check green); check "$?" "0" "a round whose confirmed findings sit below the bar: recorded"
has "$out" "2 confirmed, none at the bar (wharf-runs/build-review-bar code): fix them in passing or file them, no further round reads them; end it (--outcome clean)" "  told to end clean"
check "$(js "$R1" '[(r["found"], r["bar"], r["at_bar"], r["wrong"], sorted(r["classes"].items())) for r in d["rounds"][:1]][0]')" "(1, 'code', 0, 2, [('B', 1), ('D', 1)])" \
  "  the record: found counts the S2 as before, at_bar none, wrong both, their classes"
out=$(br round "$W1" --found 0 --fixed 0 --check green); check "$?" "4" "  the next round is refused (exit 4), though the fixes moved the code since its review"
has "$out" "round 1 confirmed 2 finding(s), none at the bar (wharf-runs/build-review-bar code)" "    saying why"
check "$(js "$R1" 'len(d["rounds"])')" "1" "    and writes nothing"
out=$(br end "$W1" --outcome clean); check "$?" "0" "  the clean end is taken past the move"
has "$out" "after a round whose confirmed findings were all below the bar (wharf-runs/build-review-bar code): ended clean, and /finish reviews the move (covers says no)" "    saying /finish reviews it"
out=$(CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$W1" --base main 2>&1); check "$?" "1" "    and covers does not vouch: the landing's review reads the move (D3-A)"
check "$(BUILD_REVIEW_LOG="$BUILD_REVIEW_LOG" "$B/build-review" compare --json 2>/dev/null | python3 -c 'import json, sys; r = [x for x in json.load(sys.stdin) if x["project"] == "bar" and x["branch"].endswith("bar-one")][0]; print(r["classes"])')" \
  "{'build': {'B': 1, 'D': 1}, 'finish': {}}" "compare: the branch's classes, per side"
has "$(BUILD_REVIEW_LOG="$BUILD_REVIEW_LOG" "$B/build-review" compare 2>/dev/null)" "build A/B/C/D" "  and the text form's class columns"
has "$(BUILD_REVIEW_LOG="$BUILD_REVIEW_LOG" "$B/build-review" compare 2>/dev/null | grep 'bar:2026-11-11-bar-one')" "0/1/0/1" "    its row's counts"

echo "-- what still grants after a round below the bar, and what the other bars grant"
export CLAUDE_CODE_SESSION_ID=bar2; W2=$(bwt two)
printf 'true # weak\n' > "$W2/tests/test_a.sh"; git -C "$W2" commit -qam work
br round "$W2" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 --check red >/dev/null
out=$(br round "$W2" --found 0 --fixed 0 --check green); check "$?" "0" "a red check after a round below the bar: the next round is granted"
export CLAUDE_CODE_SESSION_ID=bar3; W3=$(bwt three)
br round "$W3" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 0 --left 1 --check green >/dev/null
out=$(br round "$W3" --found 0 --fixed 0 --check green); check "$?" "4" "  an item below the bar left (filed): no round for it"
export CLAUDE_CODE_SESSION_ID=bar4; W4=$(bwt four)
br round "$W4" --verdicts "$(vfb 'a.py:1 — [S2] x|WRONG|A')" --fixed 1 --check green >/dev/null
out=$(br round "$W4" --found 0 --fixed 0 --check green); check "$?" "0" "a confirmed S2 on code: the next round is granted, as before"
out=$(br end "$W4" --outcome clean); check "$?" "0" "  and a round that confirmed nothing ends it clean"
export CLAUDE_CODE_SESSION_ID=bar5; W5=$(bwt five); printf 'any\n' > "$BK"
br round "$W5" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 --check green >/dev/null
out=$(br round "$W5" --found 0 --fixed 0 --check green); check "$?" "0" "under any, a confirmed S2 in tests/ grants the next round, as before the bar"
rm -f "$BK"
export CLAUDE_CODE_SESSION_ID=bar6; W6=$(bwt six)
br round "$W6" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 --check green >/dev/null
python3 - "$(brec "$W6")" <<'PYOLD'
import json, sys
d = json.load(open(sys.argv[1]))
for k in ("bar", "at_bar", "wrong", "classes"):
    d["rounds"][0].pop(k)
json.dump(d, open(sys.argv[1], "w"))
PYOLD
out=$(br round "$W6" --found 0 --fixed 0 --check green); check "$?" "0" "a round recorded before the bar reads its found as at the bar: granted"
export CLAUDE_CODE_SESSION_ID=bar7; W7=$(bwt seven); printf '1\n' > "$K"
br round "$W7" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 --check green >/dev/null
out=$(br narrow "$W7"); check "$?" "3" "at the cap, a capped round below the bar: no narrow round"
has "$out" "below the bar (wharf-runs/build-review-bar), so no round reads their fix: end it clean" "  saying the clean end it owes"
case "$out" in *"the cap stands"*) echo "  FAIL   the narrow refusal also told it the cap stands"; fails=$((fails+1));; *) echo "  ok     and never also that the cap stands";; esac
out=$(br end "$W7" --outcome clean); check "$?" "0" "  and the clean end is taken"
export CLAUDE_CODE_SESSION_ID=barunc; WUC=$(bwt uncommitted)   # logbook #2008, #1117: narrow and end judge one move
# below_road is the one test narrow (grant_count) and end both read; judged here on the recorded round itself, so the
# lane a tiny fixture diff falls in (docs_only_end) cannot answer for it. cm comes later in the file
printf 'true\n' >> "$WUC/tests/test_a.sh"; printf 'e = 1\n' >> "$WUC/a.py"; git -C "$WUC" commit -qam base; rgb "$WUC"
br round "$WUC" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 --check green >/dev/null
broad() { python3 -c 'import json, sys; from importlib.machinery import SourceFileLoader as L; b = L("br", sys.argv[1]).load_module()
print(b.below_road(sys.argv[3], json.load(open(sys.argv[2]))["rounds"][-1], sys.argv[4], "build"))' "$B/build-review" "$(brec "$WUC")" "$WUC" "$BR" 2>&1; }
check "$(broad)" "True" "a below-bar round, nothing moved since its review: the bar's road is open"
mkdir -p "$WUC/gated"; printf 'run\n' > "$WUC/gated/x.sh"
check "$(broad)" "False" "  its fix still uncommitted on a gated path: closed, as end will find it once committed"
git -C "$WUC" add gated; git -C "$WUC" commit -qm gated
check "$(broad)" "False" "  committed: still closed, one verdict for narrow and end"
printf '5\n' > "$K"

echo "-- the build review's round 1: where the below-bar road is closed, the loop grants and ends as before the bar"
cm() { printf '%s\n' "$3" >> "$1/$2"; git -C "$1" add "$2"; git -C "$1" commit -qm "$2"; }   # a commit to one path
export CLAUDE_CODE_SESSION_ID=bar9; W9=$(bwt nine)
br round "$W9" --phase finish --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 --check green >/dev/null
out=$(br round "$W9" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "a finish round below the bar with no finish review logged: the next is granted, as end could not end it clean"
export CLAUDE_CODE_SESSION_ID=bar10; W10=$(bwt ten)
br round "$W10" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 >/dev/null
out=$(br round "$W10" --found 0 --fixed 0 --check green); check "$?" "0" "  a round below the bar recorded with no --check: granted on its found, so a green round can still end it"
out=$(br end "$W10" --outcome clean); check "$?" "0" "    and that green round ends it clean"
export CLAUDE_CODE_SESSION_ID=bar11; W11=$(bwt eleven); printf 'any\n' > "$BK"
cm "$W11" a.py 'b = 1'; rgb "$W11"; cm "$W11" a.py 'b = 2'
br round "$W11" --verdicts "$(vfb 'a.py:2 — [S3] a name|WRONG|D')" --fixed 0 --check green >/dev/null
out=$(br round "$W11" --found 0 --fixed 0 --check green); check "$?" "0" "  under any, an S3-only round whose fix moved the code: the moved-code grant, as before the bar"
rm -f "$BK"
export CLAUDE_CODE_SESSION_ID=bar12; W12=$(bwt twelve)
cm "$W12" tests/test_a.sh 'true'; rgb "$W12"; mkdir -p "$W12/gated"; cm "$W12" gated/x.sh 'run'
out=$(br round "$W12" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 --check green)
case "$out" in *"none at the bar"*) echo "  FAIL   a fix on a gated path was told to end clean"; fails=$((fails+1));; *) echo "  ok     a fix that touches an autofinish_exclude path is never told to end clean";; esac
out=$(br end "$W12" --outcome clean); check "$?" "2" "    its clean end is refused past the gated move"
out=$(br round "$W12" --found 0 --fixed 0 --check green); check "$?" "0" "    and the next round is granted to read it"
export CLAUDE_CODE_SESSION_ID=bar13; W13=$(bwt thirteen)
cm "$W13" tests/test_a.sh 'true'; rgb "$W13" finish; cm "$W13" tests/test_a.sh 'true # fixed'
br round "$W13" --phase finish --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 --check green >/dev/null
out=$(br round "$W13" --phase finish --found 0 --fixed 0 --check green); check "$?" "4" "a finish round below the bar whose fix touched only the finding's path: no further round"
out=$(br end "$W13" --phase finish --outcome clean); check "$?" "0" "  and its clean end is taken"
has "$out" "the fixes in passing unreviewed" "    saying the fix lands unreviewed"
export CLAUDE_CODE_SESSION_ID=bar14; W14=$(bwt fourteen)
cm "$W14" tests/test_a.sh 'true'; rgb "$W14" finish; cm "$W14" tests/test_a.sh 'true # fixed'; cm "$W14" a.py 'c = 1'
br round "$W14" --phase finish --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 --check green >/dev/null
out=$(br round "$W14" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "  a finish move outside the paths the findings name: the next round is granted"
printf 'for f in "$(dirname "$0")"/*.sh; do bash "$f"; done\n' > "$BR/tests/check.sh"; git -C "$BR" add tests; git -C "$BR" commit -qm runner   # covers' tests-only rule asks for a runner
export CLAUDE_CODE_SESSION_ID=bar15; W15=$(bwt fifteen)
cm "$W15" tests/test_a.sh 'true'; rgb "$W15"; cm "$W15" tests/test_a.sh 'true # fixed'
br round "$W15" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] x|WRONG|B')" --fixed 1 --check green >/dev/null
out=$(br end "$W15" --outcome clean); check "$?" "0" "a build's tests-only fix in passing ends clean"
has "$out" "a tests-only move covers vouches past: no later review reads it" "  saying no later review reads it, as covers vouches"
export CLAUDE_CODE_SESSION_ID=bar16; W16=$(bwt sixteen); printf '1\n' > "$K"
cm "$W16" a.py 'd = 1'; rgb "$W16"; cm "$W16" a.py 'd = 2'
br round "$W16" --verdicts "$(vfb 'a.py:2 — [S2] x|WRONG|A')" --fixed 1 --check green >/dev/null
out=$(br narrow "$W16"); check "$?" "0" "a capped round at the bar, fixed: its narrow round is granted"
rgb "$W16"
out=$(br round "$W16" --verdicts "$(vfb 'tests/test_a.sh:1 — [S2] y|WRONG|B')" --fixed 0 --check green); check "$?" "0" "  a narrow round that confirms a finding below the bar: recorded"
has "$out" "it found 1 real: the cap stands" "    the cap stands, whatever the bar: a narrow round fixes nothing"
out=$(br end "$W16" --outcome clean); check "$?" "2" "    its clean end is refused"
out=$(br end "$W16" --outcome cap); check "$?" "0" "    and it ends cap"
printf '5\n' > "$K"
echo "-- the class line and the heads"
check "$(bj "$(vfb "$BR/tests/test_g.sh:1 — [S2] x|WRONG" 'tests/test_g.sh#L3 — [S2] y|WRONG' 'tests/check.sh#L1 — [S2] z|WRONG' 'tests/test_a.sh:3, a.py:9 — [S2] w|WRONG')" "$WB" "$BR" | cut -d' ' -f1)" "4" \
  "a head by the main checkout's path, with a #L suffix, a runner with one, and a head naming a tests/ path and a code one: all at the bar"
hp() { python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; b = L("br", sys.argv[1]).load_module(); print(b.head_paths(sys.argv[2], (sys.argv[3],)))' "$B/build-review" "$@"; }
check "$(hp '- **`_tools/hooks/x.py:12`** — [S2] x' "$WB")" "['_tools/hooks/x.py']" "  a leading _ is the path's own; a list mark, bold and backticks are not"
cat > "$T/vf-cls" <<'VF'
a.py:1 — [S2] one
verdict: WRONG
evidence: traced, x=1 gives 2
fix: f
class: A
b.py:2 — [S1] two
verdict: UNVERIFIABLE
evidence: none shown
class: B
c.py:3 — [S3] three
verdict: WRONG
evidence: traced, y gives z
class: C
d.py:4 — [S2] four
verdict: WRONG
evidence:
class: A
VF
cvp() { python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; b = L("br", sys.argv[1]).load_module(); t = open(sys.argv[2]).read(); print(b.verdicts(t), [(x["sev"], x["cls"]) for x in b.confirmed_blocks(t)])' "$B/build-review" "$1"; }
check "$(cvp "$T/vf-cls")" "(4, 1, 1) [('S2', 'A'), ('S3', 'C')]" \
  "a class line ending a block, no blank line before the next head: each head keeps its severity, the open S1 stays open, an empty evidence stays none"
cat > "$T/vf-pick" <<'VF'
a.py:1 — [S2] a fixture trips the gate
verdict: WRONG
class: C — a trip of the publish gate the check refuses
evidence: traced, the gate refuses the line
fix: A) rename the fixture; B) exempt it
➤ Recommended: A
Reversible: yes
VF
check "$(br picks "$T/vf-pick" "$WB")" "take a.py:1 — [S2] a fixture trips the gate — A" "picks: a class line's own words are no part of what the pick does"
printf '5\n' > "$K"; unset REVIEW_GATE_LOG
export CLAUDE_CODE_SESSION_ID=s0

echo "== the cap's end: after a landing's narrow round with real findings, fix and land (docs/review-economy-2026-11-10.md S2, D4-B)"
printf '2\n' > "$K"; export REVIEW_GATE_LOG="$T/log/rg-capend.jsonl"
CK="$(cfg_own wharf-runs/build-review-cap-action)"; rm -f "$CK"
CR="$T/capend"; git init -q -b main "$CR"; mkdir -p "$CR/.claude" "$CR/gated" "$CR/tests"
printf '{"autofinish_exclude": ["gated/"]}\n' > "$CR/.claude/workflow.json"
printf 'n = 1\n' > "$CR/n.py"; printf 'm = 1\n' > "$CR/m.py"; printf 'g = 1\n' > "$CR/gated/g.py"; printf 'o = 1\n' > "$CR/o.py"; printf 'true\n' > "$CR/tests/test_n.sh"
printf 'for f in "$(dirname "$0")"/test_*.sh; do bash "$f"; done\n' > "$CR/tests/check.sh"   # the runner vouchable asks for
git -C "$CR" add .claude n.py m.py gated o.py tests; git -C "$CR" commit -q -m init
cwt() { local w="$T/wt-ce-$1"; git -C "$CR" worktree add -q -b "claude/laptop/2026-11-11-ce-$1" "$w" main; printf '%s' "$w"; }
crg() {   # a review-gate line of phase $2 (finish) for worktree $1, head its tip
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "capend", "branch": sys.argv[1], "phase": sys.argv[3], "head": sys.argv[2]}))' \
    "$(git -C "$1" rev-parse --abbrev-ref HEAD)" "$(git -C "$1" rev-parse HEAD)" "${2:-finish}" >> "$REVIEW_GATE_LOG"; }
# one confirmed block: its head $1, then any lines $2 after its evidence (a fix's options, a pick)
cvf() { f="$T/cvf-$RANDOM$RANDOM"; printf '%s\nverdict: WRONG\nclass: A\nevidence: traced, x=1 gives 2\n%s\n' "$1" "${2:-}" > "$f"; printf '%s' "$f"; }
# two rounds to the cap of 2, each finding fixed, then the narrow round confirming $2 ($3 its extra lines); $4 the phase
tonarrow() { local w="$1" ph="${4:-finish}"
  crg "$w" "$ph"; printf 'n = 2\n' > "$w/n.py"; git -C "$w" commit -qam r1
  br round "$w" --phase "$ph" --verdicts "$(cvf 'n.py:1 — [S2] r1')" --fixed 1 --check green >/dev/null
  crg "$w" "$ph"; printf 'n = 3\n' > "$w/n.py"; git -C "$w" commit -qam r2
  br round "$w" --phase "$ph" --verdicts "$(cvf 'n.py:1 — [S2] r2')" --fixed 1 --check green >/dev/null
  crg "$w" "$ph"
  br round "$w" --phase "$ph" --verdicts "$(cvf "$2" "${3:-}")" --fixed 0 --check green; }
frec() { printf '%s' "$(git -C "$1" rev-parse --absolute-git-dir)/claude/build-review-finish.json"; }

echo "-- an ordinary asked end leaves only asks, never an unfixed mechanical finding"
export CLAUDE_CODE_SESSION_ID=ceordinary; COA=$(cwt ordinary-asks)
OVF=$(cvf "n.py:3 — [S2] a choice" "$(printf 'fix: A) delete the stale run records; B) skip them\n➤ Recommended: A\nReversible: yes\n\nn.py:4 — [S2] still off by one\nverdict: WRONG\nclass: A\nevidence: traced, x=1 gives 2')")
crg "$COA"
br round "$COA" --phase finish --verdicts "$OVF" --fixed 0 --left 2 --check green >/dev/null
check "$(js "$(frec "$COA")" '"narrow" in d["rounds"][-1], "cap_action" in d')" "(False, False)" "an ordinary round, no saved cap verdict"
out=$(br end "$COA" --phase finish --outcome asked --why "D2 asked of the skipper" 2>&1); check "$?" "2" "  asked with an unfixed mechanical finding: refused"
has "$out" "non-ask findings unfixed" "  naming the fix still owed"
check "$(js "$(frec "$COA")" '"ended" in d')" "False" "  the refusal keeps its recovery record open"
out=$(br end "$COA" --phase finish --outcome held); check "$?" "0" "  held keeps the fix-round recovery road"
check "$(python3 - "$B/autofinish-run" "$(dirname "$(frec "$COA")")" <<'PY2'
import os, sys
from importlib.machinery import SourceFileLoader
from types import SimpleNamespace
af = SourceFileLoader("asked_recovery", sys.argv[1]).load_module()
print(af.findings_left(SimpleNamespace(state_dir=sys.argv[2]), {"session": os.environ["CLAUDE_CODE_SESSION_ID"]}))
PY2
)" "True" "  the lander's real findings_left still sees the held findings"
crg "$COA"; printf 'n = 4\n' > "$COA/n.py"; git -C "$COA" commit -qam "the mechanical fix before the ask"
br round "$COA" --phase finish --verdicts "$OVF" --fixed 1 --left 1 --check green >/dev/null
out=$(br end "$COA" --phase finish --outcome asked --why "D2 asked of the skipper" 2>&1); check "$?" "0" "  the mechanical finding fixed, only the ask left: asked is allowed"

echo "-- fix-and-land: the fix in, checked green, the loop ends fixed-at-cap and the PR body names it"
export CLAUDE_CODE_SESSION_ID=ce1; CA=$(cwt a)
out=$(tonarrow "$CA" "n.py:3 — [S2] still off by one"); check "$?" "0" "a landing's narrow round that confirmed a finding: recorded"
has "$out" "it found 1 real: build-review cap-action $CA --phase finish says whether this landing fixes them and lands, or the cap stands" \
  "  told to ask the cap action, never the cap at once"
out=$(br cap-action "$CA"); check "$?" "3" "cap-action by the build's phase: no open build loop here (exit 3)"
NT=$(git -C "$CA" rev-list --count "refs/build-review/$(git -C "$CA" rev-parse --abbrev-ref HEAD)")
out=$(br cap-action "$CA" --phase finish); check "$?" "0" "cap-action: fix-and-land (exit 0), the default"
has "$out" "fix-and-land: the narrow round's 1 real finding(s) are this landing's to fix, then it lands (wharf-runs/build-review-cap-action fix-and-land)" "  saying so, with the key"
has "$out" "  fix n.py:3 — [S2] still off by one" "  each pick's line, as picks prints it"
has "$out" "--outcome fixed-at-cap --check green" "  and the end it owes"
check "$(js "$(frec "$CA")" 'd["cap_action"]["action"], d["cap_action"]["round"], d["cap_action"]["holds"], d["cap_action"]["tip"] == sys.argv[3]' "$(git -C "$CA" rev-parse HEAD)")" \
  "('fix-and-land', 3, [], True)" "  the verdict kept on the record, at the fix's starting tip"
out=$(br end "$CA" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "fixed-at-cap before any fix: refused"
has "$out" "no finding was fixed" "  saying nothing moved"
printf 'n = 4\n' > "$CA/n.py"
out=$(br end "$CA" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "  an uncommitted fix: refused"
has "$out" "uncommitted changes (n.py)" "    saying so"
git -C "$CA" commit -qam "the narrow round's fix"
out=$(br end "$CA" --phase finish --outcome fixed-at-cap); check "$?" "2" "  no --check: refused, the fix's check is owed"
out=$(br end "$CA" --phase finish --outcome fixed-at-cap --check red); check "$?" "2" "  a red check: refused"
has "$out" "a red fix is no landing; end it cap" "    saying so"
out=$(br end "$CA" --phase finish --outcome cap --check green); check "$?" "2" "  --check on another outcome: a usage error"
out=$(br end "$CA" --phase finish --outcome fixed-at-cap --check green); check "$?" "0" "the fix committed, its check green: ended fixed-at-cap"
has "$out" "ended fixed-at-cap after 3 round(s), its narrow round's findings fixed unreviewed" "  saying the landing lands"
has "$out" "**Fixed unreviewed at the cap** (wharf-runs/build-review-cap-action fix-and-land; docs/review-economy-2026-11-10.md D4-B): the narrow round's (round 3) 1 real finding(s), fixed in n.py and checked green" "  printing the PR body's block, its paths and round, never a branch sha (curation rewrites it)"
has "$out" "- fix n.py:3 — [S2] still off by one" "    with each item"
check "$(js "$(frec "$CA")" 'd["outcome"], d["fixed_unreviewed"]["paths"], d["fixed_unreviewed"]["to"] == sys.argv[3], d["fixed_unreviewed"]["from"] == d["rounds"][2]["narrow"]["to"], d["pr_block"].splitlines()[1]' "$(git -C "$CA" rev-parse HEAD)")" \
  "('fixed-at-cap', ['n.py'], True, True, '- fix n.py:3 — [S2] still off by one')" "  the record keeps the fix's range from the narrow round's reviewed head, its paths and the block"
check "$(tail -1 "$BUILD_REVIEW_LOG" | js /dev/stdin 'd["outcome"], d["phase"]')" "('fixed-at-cap', 'finish')" "  one log line, the landing's"
check "$(git -C "$CA" rev-list --count "refs/build-review/$(git -C "$CA" rev-parse --abbrev-ref HEAD)")" "$NT" "  no round-ref commit: the end restarts no count, as a cap does not"
out=$(br end "$CA" --phase finish --outcome cap); check "$?" "2" "  a second end: refused, one loop one end"

echo "-- a take pick and a test case: landed; a fix in a file no finding names: refused"
export CLAUDE_CODE_SESSION_ID=ce2; CB=$(cwt b)
tonarrow "$CB" "n.py:3 — [S2] a choice" "$(printf 'fix: A) clamp it; B) raise on it\n➤ Recommended: A\nReversible: yes')" >/dev/null
out=$(br cap-action "$CB" --phase finish); check "$?" "0" "a Reversible: yes pick: fix-and-land"
has "$out" "  take n.py:3 — [S2] a choice — A" "  the take, with its pick"
printf 'n = 4\n' > "$CB/n.py"; printf 'true # clamp\n' > "$CB/tests/test_n.sh"; printf 'o = 2\n' > "$CB/o.py"; git -C "$CB" commit -qam "fix, a case, a stray"
out=$(br end "$CB" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "a fix that moved o.py, which no head names: refused"
has "$out" "the fix moved o.py, which no finding's head names" "  naming the path"
git -C "$CB" checkout -q HEAD~1 -- o.py; git -C "$CB" commit -qam "the stray out"
out=$(br end "$CB" --phase finish --outcome fixed-at-cap --check green); check "$?" "0" "  the stray taken out: the finding's file and a tests/ case land"
check "$(js "$(frec "$CB")" 'sorted(d["fixed_unreviewed"]["paths"]), d["pr_block"].splitlines()[1]')" "(['n.py', 'tests/test_n.sh'], '- take n.py:3 — [S2] a choice — A')" "  the block names the take and its pick"

echo "-- holds: a stop pick, an S1, the key at stop; gated heads get one review of their fix"
export CLAUDE_CODE_SESSION_ID=ce3; CC=$(cwt c)
tonarrow "$CC" "n.py:3 — [S2] a choice" "$(printf 'fix: A) clamp it; B) raise on it\n➤ Recommended: A\nReversible: no')" >/dev/null
out=$(br cap-action "$CC" --phase finish); check "$?" "5" "a Reversible: no pick: stop (exit 5)"
has "$out" "stop: the narrow round's 1 real finding(s) hold the landing" "  saying so"
has "$out" "a stop pick: n.py:3 — [S2] a choice — Reversible: no" "  naming the hold"
has "$out" "--outcome cap) and hand on the fix round" "  and the end it owes"
export CLAUDE_CODE_SESSION_ID=ce3w; CW=$(cwt w)
tonarrow "$CW" "n.py:3 — [S2] a choice" "$(printf 'fix: A) delete the stale run records; B) skip them\n➤ Recommended: A\nReversible: yes')" >/dev/null
out=$(br cap-action "$CW" --phase finish); check "$?" "6" "a reversible held pick at the cap, nothing else holding: ask (exit 6), never landed unasked (S13)"
has "$out" "an ask pick, its skipper's to answer: n.py:3 — [S2] a choice — A — a deletion (delete)" "  naming it as the skipper's ask"
has "$out" "--outcome asked --why 'D<n> asked of the skipper'" "  and the asked end it owes, never cap's fix round (S13's round 1)"
printf 'stop\n' > "$CK"
out=$(br end "$CW" --phase finish --outcome asked --why "D2 asked of the skipper" 2>&1); check "$?" "2" "  a later cap-mode hold is recomputed despite the saved ask-only verdict"
rm -f "$CK"
out=$(br end "$CW" --phase finish --outcome asked --why "D2 asked of the skipper" 2>&1); check "$?" "0" "  the cap-mode hold lifted: the current ask-only judgment permits asked"
export CLAUDE_CODE_SESSION_ID=ce3x; CX=$(cwt x)
tonarrow "$CX" "n.py:3 — [S2] a choice" "$(printf 'fix: A) delete the stale run records; B) skip them\n➤ Recommended: A\nReversible: yes\n\nn.py:4 — [S2] still off by one\nverdict: WRONG\nclass: A\nevidence: traced, x=1 gives 2')" >/dev/null
check "$(js "$(frec "$CX")" '"cap_action" in d, d["rounds"][-1]["left"]')" "(False, 2)" "an ask and an unfixed mechanical finding, with no saved cap action"
out=$(br end "$CX" --phase finish --outcome asked --why "D2 asked of the skipper" 2>&1); check "$?" "2" "  asked recomputes the narrow round's cap judgment without a saved verdict: refused"
has "$out" "the cap action held on more than its asks" "  naming the cap's hold without a saved verdict"
check "$(js "$(frec "$CX")" '"ended" in d, "cap_action" in d')" "(False, False)" "  the refusal leaves the open record unchanged"
out=$(br cap-action "$CX" --phase finish); check "$?" "5" "an ask beside a fix row at the cap: stop (exit 5), the fix row's round owed (S13's round 2)"
out=$(br end "$CX" --phase finish --outcome asked --why "D2 asked of the skipper" 2>&1); check "$?" "2" "  an asked end there: refused"
has "$out" "the cap action held on more than its asks" "  naming the cap's own hold"
out=$(br end "$CX" --phase finish --outcome cap); check "$?" "0" "  and the cap end stands"
export CLAUDE_CODE_SESSION_ID=ce3y; CY=$(cwt y)
tonarrow "$CY" "n.py:3 — [S2] a choice" "$(printf 'fix: A) delete the stale run records; B) skip them\n➤ Recommended: A\nReversible: yes')" >/dev/null
out=$(br end "$CY" --phase finish --outcome asked --why "D2 asked of the skipper" 2>&1); check "$?" "0" "a narrow round with only an ask can end asked without a saved cap action"
check "$(js "$(frec "$CY")" 'd["outcome"], "cap_action" in d')" "('asked', False)" "  the current judgment permits it without saving a cap verdict"
export CLAUDE_CODE_SESSION_ID=ce3
printf 'n = 4\n' > "$CC/n.py"; git -C "$CC" commit -qam fix
out=$(br end "$CC" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "  fixed-at-cap after a stop: refused"
has "$out" "no fix-and-land verdict on the loop's last round" "    saying so"
out=$(br end "$CC" --phase finish --outcome cap); check "$?" "0" "  it ends cap, as before S2"
export CLAUDE_CODE_SESSION_ID=ce4; CD=$(cwt d)
tonarrow "$CD" "n.py:3 — [S1] loses data" >/dev/null
out=$(br cap-action "$CD" --phase finish); check "$?" "5" "an S1: stop"
has "$out" "an S1 (or a severity that does not read): n.py:3 — [S1] loses data" "  naming it"
# a verifier's lowered head reads as its first token, never as a severity that does not read (finish-claim-lost-end)
export CLAUDE_CODE_SESSION_ID=ce4l; CDL=$(cwt dl)
tonarrow "$CDL" "n.py:3 — [S2, was S1] still off by one" >/dev/null
out=$(br cap-action "$CDL" --phase finish); check "$?" "0" "a lowered head ([S2, was S1]): fix-and-land, the S2 it gives"
check "$(printf '%s\n' "$out" | grep -c 'severity that does not read')" "0" "  no hold for a severity that does not read"
export CLAUDE_CODE_SESSION_ID=ce4m; CDM=$(cwt dm)
tonarrow "$CDM" "n.py:3 — [S3, was S2] a message detail" >/dev/null
check "$(js "$(frec "$CDM")" 'd["rounds"][-1]["found"]')" "0" "a head lowered to S3 ([S3, was S2]): below the bar, no real finding"
out=$(br cap-action "$CDM" --phase finish); check "$?" "3" "  no cap action: the narrow round confirmed nothing real"
export CLAUDE_CODE_SESSION_ID=ce5; CE=$(cwt e)
tonarrow "$CE" "gated/g.py:1 — [S2] a live hook" >/dev/null
out=$(br cap-action "$CE" --phase finish); check "$?" "0" "a head on an autofinish_exclude path: fix-and-review"
has "$out" "fix-and-review:" "  a gated fix needs review in this run"
has "$out" "fix gated/g.py:1 — [S2] a live hook" "  naming its fix"
export CLAUDE_CODE_SESSION_ID=ce6; CF=$(cwt f)
tonarrow "$CF" "[S2] somewhere in the loop" >/dev/null
out=$(br cap-action "$CF" --phase finish); check "$?" "5" "a head that names no path: stop"
has "$out" "a head that names no path" "  naming it"
export CLAUDE_CODE_SESSION_ID=ce7; CG=$(cwt g)
tonarrow "$CG" "n.py:3 — [S2] still off by one" >/dev/null
printf 'stop\n' > "$CK"
out=$(br cap-action "$CG" --phase finish); check "$?" "5" "the key at stop: stop, whatever the picks"
has "$out" "wharf-runs/build-review-cap-action is stop" "  naming the key"
rm -f "$CK"; br cap-action "$CG" --phase finish >/dev/null; check "$?" "0" "  the key gone: fix-and-land again, read at each call"
printf 'n = 4\n' > "$CG/n.py"; git -C "$CG" commit -qam fix
printf 'stop\n' > "$CK"
out=$(br end "$CG" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "  the key moved to stop after the verdict: the end refuses"
has "$out" "the cap action reads stop now" "    saying so"
rm -f "$CK"
export CLAUDE_CODE_SESSION_ID=ce8; CH=$(cwt h)
tonarrow "$CH" "n.py:3 — [S2] still off by one" >/dev/null
br cap-action "$CH" --phase finish >/dev/null
printf 'n = 4\n' > "$CH/n.py"; printf 'g = 2\n' > "$CH/gated/g.py"; git -C "$CH" commit -qam "fix, and a gated file"
out=$(br end "$CH" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "a fix that moved a gated path: refused"
has "$out" "the fix moved a gated path (gated/g.py)" "  naming it"

echo "-- the round-1 verifier's holes: a move before the verdict, a runner, a tests-only move, one of two findings fixed"
export CLAUDE_CODE_SESSION_ID=ce11; CK1=$(cwt k)
tonarrow "$CK1" "n.py:3 — [S2] still off by one" >/dev/null
printf 'o = 2\n' > "$CK1/o.py"; git -C "$CK1" commit -qam "a stray before the verdict"
br cap-action "$CK1" --phase finish >/dev/null
printf 'n = 4\n' > "$CK1/n.py"; git -C "$CK1" commit -qam fix
out=$(br end "$CK1" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "a commit between the narrow round and the verdict: judged, refused"
has "$out" "the fix moved o.py" "  naming it: the range starts at the narrow round's reviewed head"
export CLAUDE_CODE_SESSION_ID=ce12; CL=$(cwt l)
tonarrow "$CL" "n.py:3 — [S2] still off by one" >/dev/null
br cap-action "$CL" --phase finish >/dev/null
printf 'n = 4\n' > "$CL/n.py"; printf 'exit 0\n' > "$CL/tests/check.sh"; git -C "$CL" commit -qam "fix, and a runner that runs nothing"
out=$(br end "$CL" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "a fix that rewrote the suite runner: refused"
has "$out" "the fix moved tests/check.sh, which no finding's head names and no suite rule vouches past" "  saying so"
export CLAUDE_CODE_SESSION_ID=ce13; CM=$(cwt m)
tonarrow "$CM" "n.py:3 — [S2] still off by one" >/dev/null
br cap-action "$CM" --phase finish >/dev/null
printf 'true # n\n' > "$CM/tests/test_n.sh"; git -C "$CM" commit -qam "a case, no fix"
out=$(br end "$CM" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "a tests-only move under a finding on n.py: refused"
has "$out" "n.py:3 — [S2] still off by one: none of its paths moved since the narrow round's review" "  naming the finding left unfixed"
export CLAUDE_CODE_SESSION_ID=ce14; CN=$(cwt n)
tonarrow "$CN" "n.py:3 — [S2] one" "$(printf '\nm.py:1 — [S2] two\nverdict: WRONG\nclass: A\nevidence: traced, y=1 gives 3')" >/dev/null
out=$(br cap-action "$CN" --phase finish); check "$?" "0" "two findings in the narrow round: fix-and-land"
has "$out" "fix-and-land: the narrow round's 2 real finding(s)" "  both listed"
printf 'n = 4\n' > "$CN/n.py"; git -C "$CN" commit -qam "one of two"
out=$(br end "$CN" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "  one of the two fixed: refused"
has "$out" "m.py:1 — [S2] two: none of its paths moved" "    naming the one left"
printf 'm = 2\n' > "$CN/m.py"; git -C "$CN" commit -qam "the other"
out=$(br end "$CN" --phase finish --outcome fixed-at-cap --check green); check "$?" "0" "  both fixed: taken"

echo "-- round 2's verifier: a finding on prose alone, a quoted gated head, a head path that is no file, a broken core"
export CLAUDE_CODE_SESSION_ID=ce15; CO=$(cwt o)
mkdir -p "$CO/docs"; printf 'x\n' > "$CO/docs/x.md"; git -C "$CO" add docs; git -C "$CO" commit -qm doc
tonarrow "$CO" "docs/x.md:1 — [S2] names the wrong key" >/dev/null
out=$(br cap-action "$CO" --phase finish); check "$?" "0" "a finding on prose alone: fix-and-land"
printf 'y\n' > "$CO/docs/x.md"; git -C "$CO" commit -qam "the doc fixed"
out=$(br end "$CO" --phase finish --outcome fixed-at-cap --check green); check "$?" "0" "  its prose fixed: taken, never 'nothing but prose moved'"
export CLAUDE_CODE_SESSION_ID=ce16; CP2=$(cwt p)
mkdir -p "$CP2/docs"; printf 'x\n' > "$CP2/docs/x.md"; git -C "$CP2" add docs; git -C "$CP2" commit -qm doc
tonarrow "$CP2" "n.py:3, docs/x.md:1 — [S2] code and its doc" >/dev/null
br cap-action "$CP2" --phase finish >/dev/null
printf 'y\n' > "$CP2/docs/x.md"; git -C "$CP2" commit -qam "the doc alone"
out=$(br end "$CP2" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "a finding on code and a doc, the doc alone moved: refused"
has "$out" "none of its paths moved" "  its code was never fixed"
export CLAUDE_CODE_SESSION_ID=ce17; CQ=$(cwt q)
tonarrow "$CQ" '`gated/g.py`:1 — [S2] a quoted live file' >/dev/null
out=$(br cap-action "$CQ" --phase finish); check "$?" "0" "a quoted head on a gated path: fix-and-review"
has "$out" "fix-and-review:" "  the backticks read off the path"
export CLAUDE_CODE_SESSION_ID=ce18; CS=$(cwt s)
tonarrow "$CS" "bin/n.py:3 — [S2] a loosely named file" >/dev/null
out=$(br cap-action "$CS" --phase finish); check "$?" "5" "a head path that is no file in the code the narrow round read: stop"
has "$out" "a head path that is no file in the code the narrow round read (bin/n.py)" "  naming it"
export CLAUDE_CODE_SESSION_ID=ce19; CT=$(cwt t)
mkdir -p "$CT/pkg"; printf 'a\n' > "$CT/pkg/a.py"; git -C "$CT" add pkg; git -C "$CT" commit -qm pkg
tonarrow "$CT" "pkg/ — [S2] something in pkg" >/dev/null
out=$(br cap-action "$CT" --phase finish); check "$?" "5" "a head naming a folder: stop, a folder is no file (round 3's verifier)"
export CLAUDE_CODE_SESSION_ID=ce20; CU=$(cwt u)
tonarrow "$CU" "m.py:1 — [S2] a dead module" "fix: remove it" >/dev/null
br cap-action "$CU" --phase finish >/dev/null; check "$?" "0" "a finding whose fix removes its file: fix-and-land"
git -C "$CU" rm -q m.py; git -C "$CU" commit -qm "the dead module removed"
out=$(br end "$CU" --phase finish --outcome fixed-at-cap --check green); check "$?" "0" "  the file removed: the end keeps the verdict, judged at the code the narrow round read"
export CLAUDE_CODE_SESSION_ID=ce21; CV=$(cwt v)
tonarrow "$CV" "n.py:3 — [S2] one" "$(printf '\nm.py:1 — [S3] a nit\nverdict: WRONG\nclass: D\nevidence: traced, a typo')" >/dev/null
out=$(br cap-action "$CV" --phase finish); check "$?" "0" "an S2 beside a confirmed S3: fix-and-land, the S2 alone printed"
case "$out" in *"m.py:1"*) echo "  FAIL   the S3 is printed as an item"; fails=$((fails+1));; *) echo "  ok     the S3 is no item";; esac
printf 'n = 4\n' > "$CV/n.py"; printf 'm = 2\n' > "$CV/m.py"; git -C "$CV" commit -qam "the fix and the nit"
out=$(br end "$CV" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "  the S3 fixed in passing too: refused"
has "$out" "fix only the lines cap-action printed (an S3 is left, never fixed in passing here); restore it as it was at" "  saying what to do"
out=$(br round "$CV" --phase finish --verdicts "$(cvf 'n.py:3 — [S2] one')" --fixed 1 --check green); check "$?" "3" "  a round after the verdict: refused"
has "$out" "whose cap action is fix-and-land: no round follows the fix; end it (build-review end $CV --phase finish --outcome fixed-at-cap --check green)" "    naming the open end, never the cap"
out=$(br narrow "$CV" --phase finish); check "$?" "3" "  narrow after the verdict: none"
has "$out" "its cap action is fix-and-land: end it (build-review end $CV --phase finish --outcome fixed-at-cap" "    naming the open end too"
git -C "$CV" checkout -q HEAD~1 -- m.py; git -C "$CV" commit -qm "the nit restored"
out=$(br end "$CV" --phase finish --outcome fixed-at-cap --check green); check "$?" "0" "  the S3 file restored: taken"
mkdir -p "$(cfg_own regatta)"; printf 'stop\n' > "$CK"
printf 'relative/x\n' > "$(cfg_own regatta/projects)"
out=$(br limit build-review-cap-action); check "$(printf '%s' "$out" | tail -1)" "stop" "a core that does not load: stop, never the default"
has "$out" "the core does not load — read as stop" "  said on stderr"
rm -f "$(cfg_own regatta/projects)" "$CK"

echo "-- no cap action: a build loop, no narrow round"
export CLAUDE_CODE_SESSION_ID=ce9; CI2=$(cwt i)
tonarrow "$CI2" "n.py:3 — [S2] still off by one" "" build >/dev/null
out=$(br cap-action "$CI2" --phase build); check "$?" "3" "a build loop's narrow round: no cap action (exit 3)"
has "$out" "a build loop's cap stands" "  saying so"
out=$(br end "$CI2" --outcome fixed-at-cap --check green); check "$?" "2" "  nor a fixed-at-cap end"
export CLAUDE_CODE_SESSION_ID=ce10; CJ=$(cwt j)
crg "$CJ"; printf 'n = 2\n' > "$CJ/n.py"; git -C "$CJ" commit -qam r1
br round "$CJ" --phase finish --verdicts "$(cvf 'n.py:1 — [S2] r1')" --fixed 1 --check green >/dev/null
out=$(br cap-action "$CJ" --phase finish); check "$?" "3" "a round under the cap: no cap action"
has "$out" "the loop's last round is no narrow round" "  saying so"
check "$(js "$(frec "$CJ")" '"cap_action" in d')" "False" "  and nothing written"

echo "== the gated cap fix: one checked fix and one narrow review in the same run (framework overhead S5, D4-C)"
export CLAUDE_CODE_SESSION_ID=ce5
out=$(br end "$CE" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "a gated verdict cannot end fixed-at-cap"
has "$out" "a gated fix never ends fixed-at-cap: build-review narrow" "  naming the narrow review, not cap-action again (the S6 landing's S3 record)"
out=$(br cap-action "$CE" --phase finish --check green); check "$?" "2" "no gated fix yet: no checked tip"
out=$(br narrow "$CE" --phase finish); check "$?" "3" "no green fix recorded: no narrow grant"
has "$out" "no green check recorded" "  the missing check named"
has "$out" "record the gated fix's green check" "  with the remedy that lifts it (the S6 landing's S3 record)"
lacks "$out" "the cap stands" "  never the tail that contradicts it"
printf '8\n' > "$K"
out=$(br round "$CE" --phase finish --found 0 --fixed 0 --check green); check "$?" "3" "raising the live cap cannot turn an unchecked gated fix into a full round"
has "$out" "no green check recorded" "  the failed gated grant still refuses below the new cap"
check "$(js "$(frec "$CE")" 'len(d["rounds"]), "fix" in d["cap_action"]')" "(3, False)" "  the missing-check refusal records nothing"
printf '2\n' > "$K"
out=$(br end "$CE" --phase finish --outcome clean); check "$?" "2" "the gated finding still owed: no clean end"
printf 'g = 2\n' > "$CE/gated/g.py"
out=$(br cap-action "$CE" --phase finish --check green); check "$?" "2" "an uncommitted gated fix: refused"
git -C "$CE" commit -qam "fix the gated finding"
out=$(br cap-action "$CE" --phase finish --check red); check "$?" "2" "a red gated fix: refused"
out=$(br cap-action "$CE" --phase finish --check green); check "$?" "0" "a committed gated fix checked green: ready for review"
check "$(js "$(frec "$CE")" 'd["cap_action"]["action"], d["cap_action"]["fix"]["paths"], len(d["rounds"])')" \
  "('fix-and-review', ['gated/g.py'], 3)" "  the fix and checked tip kept, no new loop or round"
out=$(br narrow "$CE" --phase finish --json); check "$?" "0" "the gated fix gets its one narrow round"
check "$(printf '%s' "$out" | js /dev/stdin 'd["round"], d["cap_fix"], d["from"] == sys.argv[3], d["to"] == sys.argv[4], "a live hook" in d["findings"]' \
  "$(git -C "$CE" rev-parse HEAD~1)" "$(git -C "$CE" rev-parse HEAD)")" "(4, True, True, True, True)" "  its slice starts at the first narrow review, with its verified finding"
out=$(br round "$CE" --phase finish --found 0 --fixed 0 --check green); check "$?" "2" "no review of the gated fix logged: cannot record a clean round"
printf 'g = 3\n' > "$CE/gated/g.py"; git -C "$CE" commit -qam "adjust the fix"
out=$(br narrow "$CE" --phase finish); check "$?" "3" "the tip moved after the green check: no grant"
has "$out" "HEAD moved since the gated fix's green check" "  the check must cover the new tip"
br cap-action "$CE" --phase finish --check green >/dev/null; check "$?" "0" "the new fix checked: recorded"
crg "$CE"
out=$(br round "$CE" --phase finish --found 0 --fixed 1 --check green); check "$?" "2" "the final narrow review fixes nothing"
out=$(br round "$CE" --phase finish --found 0 --fixed 0 --check red); check "$?" "2" "the final narrow review keeps the fix's green check"
out=$(br round "$CE" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "the gated fix reviewed clean in round 4 of the same loop"
check "$(js "$(frec "$CE")" 'len(d["rounds"]), d["rounds"][-1]["narrow"]["cap_fix"], d["rounds"][-1]["reviewed"] == sys.argv[3]' "$(git -C "$CE" rev-parse HEAD)")" \
  "(4, True, True)" "  the final review records the checked fix tip"
out=$(br narrow "$CE" --phase finish); check "$?" "3" "no second gated fix review"
out=$(br cap-action "$CE" --phase finish); check "$?" "3" "no cap action after the final review"
out=$(br end "$CE" --phase finish --outcome clean); check "$?" "0" "a clean final review: this finish lands"
check "$(js "$(frec "$CE")" 'd["outcome"], d["reached_by"], "fixed_unreviewed" in d')" "('clean', 'narrow', False)" "  clean, reviewed, with no unreviewed fix block"

# A fresh fixture for each hold, exercising the real round/verdict/ref paths rather than editing the record.
cgated() { tonarrow "$1" 'gated/g.py:1 — [S2] a live hook' "${2:-}" >/dev/null
  br cap-action "$1" --phase finish >/dev/null; }
export CLAUDE_CODE_SESSION_ID=cg-left; CGL=$(cwt gated-left)
cgated "$CGL"; printf 'g = 2\n' > "$CGL/gated/g.py"; git -C "$CGL" commit -qam fix
br cap-action "$CGL" --phase finish --check green >/dev/null; crg "$CGL"
out=$(br round "$CGL" --phase finish --verdicts "$(cvf 'gated/g.py:1 — [S2] still broken')" --fixed 0 --check green); check "$?" "0" "the final gated review may confirm a finding"
has "$out" "end cap or held, no further fix or round" "  it holds immediately"
out=$(br cap-action "$CGL" --phase finish); check "$?" "3" "a finding in the final gated review cannot start another fix"
out=$(br round "$CGL" --phase finish --found 0 --fixed 0 --check green); check "$?" "3" "no fifth round, despite its finding"
printf '8\n' > "$K"
out=$(br round "$CGL" --phase finish --found 0 --fixed 0 --check green); check "$?" "3" "a higher live cap cannot extend the final gated review"
out=$(br end "$CGL" --phase finish --outcome held --why 'the final finding needs a decision'); check "$?" "0" "the final gated review can end held"
out=$(br round "$CGL" --phase finish --found 0 --fixed 0 --check green); check "$?" "3" "a held reopening without a continuation cannot extend the final gated review at the higher cap"
check "$(js "$(frec "$CGL")" 'len(d["rounds"]), d.get("grants", 0), d["outcome"]')" "(4, 0, 'held')" "  the refused reopening keeps the held record and its four rounds"
printf '2\n' > "$K"
out=$(br end "$CGL" --phase finish --outcome clean); check "$?" "2" "an unfixed finding in the final review: no clean end"
out=$(br end "$CGL" --phase finish --outcome cap); check "$?" "0" "the final review's finding ends cap"

# Only the established, authorized continuation road can reopen a final gated review. Its grant must follow
# that final round: a grant from earlier in the loop is no exemption for a later final review.
export CLAUDE_CODE_SESSION_ID=cg-continue; CGC=$(cwt gated-continue); cgated "$CGC"
printf 'g = 2\n' > "$CGC/gated/g.py"; git -C "$CGC" commit -qam fix
br cap-action "$CGC" --phase finish --check green >/dev/null; crg "$CGC"
CGCFG="$T/gated-continue-cfg"; mkdir -p "$CGCFG/wharf-runs"
printf '2\n' > "$CGCFG/wharf-runs/build-review-rounds"
printf 'arm\n' > "$CGCFG/wharf-runs/diverge-mode"; printf '1\n' > "$CGCFG/wharf-runs/diverge-floor"
printf 'ask\n' > "$CGCFG/wharf-runs/diverge-road"   # D1-A's road, as the suite pins it
out=$(REGATTA_CONFIG="$CGCFG" br round "$CGC" --phase finish --verdicts "$(cvf 'gated/g.py:1 — [S2] still broken')" --fixed 0 --check green); check "$?" "5" "the final gated review can hit an armed divergence rule"
out=$(REGATTA_CONFIG="$CGCFG" br end "$CGC" --phase finish --outcome diverging --why 'D1 redesign'); check "$?" "0" "the final gated review's armed hit ends diverging"
out=$(REGATTA_CONFIG="$CGCFG" br continue "$CGC" --phase finish); check "$?" "0" "an attended continuation explicitly authorizes more rounds after the final gated review"
has "$out" "(6 rounds in all)" "  at cap 2, the continuation reports two rounds after round four"
check "$(js "$(frec "$CGC")" 'd["grants"], d["since_round"], bool(d["continue_trailer"])')" "(1, 4, True)" "  the authorized continuation records its grant after round four"
crg "$CGC"
out=$(REGATTA_CONFIG="$CGCFG" br round "$CGC" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "the explicitly continued final review can record its next round"
has "$out" "round 5 of 6 recorded" "  round five uses the continuation's allowance at cap 2"
check "$(js "$(frec "$CGC")" 'len(d["rounds"]), "narrow" in d["rounds"][-1]')" "(5, False)" "  the continuation's round uses its new ordinary allowance"
printf 'g = 3\n' > "$CGC/gated/g.py"; git -C "$CGC" commit -qam "a move after round five's review"
out=$(REGATTA_CONFIG="$CGCFG" br end "$CGC" --phase finish --outcome clean); check "$?" "2" "a move after round five still needs the remaining continuation round"
has "$out" "run one more round" "  the clean end reads the same six-round allowance"
crg "$CGC"
out=$(REGATTA_CONFIG="$CGCFG" br round "$CGC" --phase finish --verdicts "$(cvf 'gated/g.py:1 — [S2] still broken')" --fixed 0 --check green); check "$?" "0" "the continuation permits its second round at cap 2"
has "$out" "round 6 of 6 recorded" "  the continuation ends its ordinary allowance after two rounds"
out=$(REGATTA_CONFIG="$CGCFG" br round "$CGC" --phase finish --found 0 --fixed 0 --check green); check "$?" "3" "the continuation grants no seventh round"

# the default split road (D11-B): the rule's own continue never reopens it; a trip there is the owner's (the landing review)
export CLAUDE_CODE_SESSION_ID=cg-rule; CGR=$(cwt gated-rule); cgated "$CGR"
printf 'g = 2\n' > "$CGR/gated/g.py"; git -C "$CGR" commit -qam fix
br cap-action "$CGR" --phase finish --check green >/dev/null; crg "$CGR"
CGRCFG="$T/gated-rule-cfg"; mkdir -p "$CGRCFG/wharf-runs"
printf '2\n' > "$CGRCFG/wharf-runs/build-review-rounds"
printf 'arm\n' > "$CGRCFG/wharf-runs/diverge-mode"; printf '1\n' > "$CGRCFG/wharf-runs/diverge-floor"
out=$(REGATTA_CONFIG="$CGRCFG" br round "$CGR" --phase finish --verdicts "$(cvf 'gated/g.py:1 — [S2] still broken')" --fixed 0 --check green); check "$?" "5" "on the split road, a trip on the final gated review is the owner's: exit 5"
has "$out" "a gated fix's final narrow review" "  saying why"
check "$(js "$(frec "$CGR")" 'd.get("grants", 0), d.get("continued_by")')" "(0, None)" "  no rule continue, no grant"

export CLAUDE_CODE_SESSION_ID=cg-scope; CGS=$(cwt gated-scope); cgated "$CGS"
printf 'o = 2\n' > "$CGS/o.py"; git -C "$CGS" commit -qam stray
out=$(br cap-action "$CGS" --phase finish --check green); check "$?" "2" "unrelated code alone: not the gated fix"
git -C "$CGS" restore --source=HEAD~1 -- o.py
printf 'g = 2\n' > "$CGS/gated/g.py"; git -C "$CGS" commit -qam "only the gated fix"
printf 'false\n' > "$CGS/tests/check.sh"; git -C "$CGS" commit -qam "stray suite runner"
out=$(br cap-action "$CGS" --phase finish --check green); check "$?" "2" "a stray suite runner beside the gated fix: refused"
git -C "$CGS" restore --source=HEAD~1 -- tests/check.sh
printf 'true\n# a case\n' > "$CGS/tests/test_n.sh"; git -C "$CGS" commit -qam "fix with its case"
out=$(br cap-action "$CGS" --phase finish --check green); check "$?" "0" "the named gated fix with a vouched suite: accepted"
br cap-action "$CGS" --phase finish >/dev/null; check "$?" "0" "a plain cap-action after the green check (the S6 landing's S3 record)"
check "$(js "$(frec "$CGS")" '"fix" in d["cap_action"]')" "True" "  keeps the green check recorded on this very tip"
printf 'stop\n' > "$CK"
out=$(br narrow "$CGS" --phase finish); check "$?" "3" "the cap key moved to stop: the grant closes"
has "$out" "the cap action reads stop now" "  live key read again"
out=$(br cap-action "$CGS" --phase finish --check green); check "$?" "5" "--check green once the key reads stop: the stop recorded, exit 5"
check "$(js "$(frec "$CGS")" 'd["cap_action"]["action"]')" "stop" "  the record says stop, as a plain call's would"
rm -f "$CK"
printf 'off\n' > "$(cfg_own wharf-runs/build-review-narrow)"
out=$(br narrow "$CGS" --phase finish); check "$?" "3" "narrow off: no gated review"
out=$(br cap-action "$CGS" --phase finish); check "$?" "5" "narrow off also holds before asking for a gated fix"
printf 'off.\n' > "$(cfg_own wharf-runs/build-review-narrow)"
out=$(br cap-action "$CGS" --phase finish 2>&1); check "$?" "5" "a narrow key that does not read holds the gated fix (main held it)"
has "$out" "read as off for the gated cap fix" "  said on stderr"
has "$out" "is off: the gated fix needs one narrow round" "  the hold names the key"
rm -f "$(cfg_own wharf-runs/build-review-narrow)"

export CLAUDE_CODE_SESSION_ID=cg-stop; CGP=$(cwt gated-stop)
cgated "$CGP" "$(printf 'fix: A) clamp it; B) raise on it\n➤ Recommended: A\nReversible: no')"
out=$(br cap-action "$CGP" --phase finish); check "$?" "5" "a gated path with a stop pick still holds"
export CLAUDE_CODE_SESSION_ID=cg-s1; CG1=$(cwt gated-s1)
tonarrow "$CG1" 'gated/g.py:1 — [S1] loses data' >/dev/null
out=$(br cap-action "$CG1" --phase finish); check "$?" "5" "a gated S1 still holds"
export CLAUDE_CODE_SESSION_ID=cg-open; CGO=$(cwt gated-open)
cgated "$CGO" "$(printf '\ngated/g.py:1 — [S1] a theory\nverdict: UNVERIFIABLE\nevidence: none shown')"
out=$(br cap-action "$CGO" --phase finish); check "$?" "5" "an UNVERIFIABLE S1 beside the gated S2 still holds"
out=$(CLAUDE_CODE_SESSION_ID=other br narrow "$CGS" --phase finish); check "$?" "3" "another session cannot use the gated fix grant"

echo "-- the key: a plain limit, read at each call"
check "$(br limit build-review-cap-action)" "fix-and-land" "limit: fix-and-land by default"
printf 'stop\n' > "$CK"; check "$(br limit wharf-runs/build-review-cap-action)" "stop" "  stop from the key"
printf 'stop.\n' > "$CK"; check "$(br limit build-review-cap-action)" "$(printf 'build-review: wharf-runs/build-review-cap-action is none of stop, fix-and-land — read as stop\nstop')" "  a value there that does not read: stop, the narrowing side, said on stderr (the round-1 verifier)"
rm -f "$CK"; printf '5\n' > "$K"; unset REVIEW_GATE_LOG
export CLAUDE_CODE_SESSION_ID=s0

echo "== compare --utility: measure.py and slice.py's tables folded into compare (docs/review-economy-2026-11-10.md S3)"
UL="$T/util-logs"; mkdir -p "$UL/host-a/calls"
UR="$T/util-repo"; git init -q -b main "$UR"
mkdir -p "$UR/src" "$UR/tests" "$UR/docs"
printf 'x = 1\ny = 2\nz = 3\n' > "$UR/src/a.py"
printf 'p = 10\nq = 20\n' > "$UR/src/b.py"
printf 'true\n' > "$UR/tests/test_a.sh"
printf '# doc\n' > "$UR/docs/plan.md"
git -C "$UR" add src tests docs; git -C "$UR" commit -qm "c1: base"
UH1=$(git -C "$UR" rev-parse HEAD)
# commit c2: modifies line 1 of src/a.py only (src/b.py untouched -> outside slice)
printf 'x = 11\ny = 2\nz = 3\n' > "$UR/src/a.py"
git -C "$UR" commit -qam "c2: fix a.py line 1"
UH2=$(git -C "$UR" rev-parse HEAD)
# commit c3: modifies line 2 of src/b.py for finish r1
printf 'p = 10\nq = 22\n' > "$UR/src/b.py"
git -C "$UR" commit -qam "c3: touch b.py line 2"
UH3=$(git -C "$UR" rev-parse HEAD)
python3 - "$UL/host-a" "$UR" "$UH1" "$UH2" "$UH3" <<'PYU'
import datetime as dt, json, pathlib, sys
d, repo, h1, h2, h3 = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
t0 = int(dt.datetime.fromisoformat("2026-11-08T10:00:00+00:00").timestamp())
f1 = (
    "src/a.py:1 — [S1] crashes when x is zero\n"
    "verdict: WRONG\n"
    "class: A\n"
    "evidence: traced x=0 raises ZeroDivisionError\n\n"
    "tests/test_a.sh:1 — [S2] missing edge test\n"
    "verdict: WRONG\n"
    "class: C\n"
    "evidence: test_a.sh has no case\n\n"
    "src/a.py:2 — [S2] already handled\n"
    "verdict: OK-BUT\n"
    "evidence: guarded upstream\n"
)
f2 = (
    "src/a.py:1 — [S2] off by one in new line 1\n"
    "verdict: WRONG\n"
    "class: A\n"
    "evidence: line 1 sets 11 instead of 10\n\n"
    "src/b.py:1 — [S2] latent bug on untouched b.py line 1\n"
    "verdict: WRONG\n"
    "class: B\n"
    "evidence: b.py line 1 was never changed in c2\n\n"
    "src/a.py — [S1] line-less finding crashes caller\n"
    "verdict: WRONG\n"
    "class: A\n"
    "evidence: reproduced\n\n"
    "docs/plan.md:1 — [S3] wording in plan\n"
    "verdict: WRONG\n"
    "class: D\n"
    "evidence: heading typo\n"
)
f_fin = (
    "src/b.py:2 — [S2] changed line 2 in c3\n"
    "verdict: WRONG\n"
    "class: A\n"
    "evidence: q=22 breaks caller\n\n"
    "src/a.py:3 — [S2] unchanged line 3 in a.py\n"
    "verdict: WRONG\n"
    "class: B\n"
    "evidence: z=3 is stale\n"
)
recs = [
    {
        "project": "util", "branch": "claude/host-a/2026-11-08-feat", "session": "ub1",
        "repo": repo, "worktree": repo, "started": t0, "ended": t0 + 3600,
        "outcome": "clean",
        "rounds": [
            {"round": 1, "reviewed": h1, "raised": 3, "found": 2, "fixed": 2, "left": 0, "check": "green",
             "findings": f1, "classes": {"A": 1, "C": 1}},
            {"round": 2, "reviewed": h2, "raised": 4, "found": 3, "fixed": 3, "left": 0, "check": "green",
             "findings": f2, "classes": {"A": 2, "B": 1, "D": 1}},
            {"round": 3, "reviewed": h2, "raised": 2, "found": 0, "fixed": 0, "left": 0, "check": "green",
             "findings": "src/a.py:1 — [S2] ok\nverdict: OK-BUT\nevidence: fine\n", "classes": {}},
        ],
    },
    {
        "project": "util", "branch": "claude/host-a/2026-11-08-feat", "session": "uf1",
        "phase": "finish", "repo": repo, "worktree": repo, "started": t0 + 4000, "ended": t0 + 5000,
        "outcome": "cap",
        "rounds": [
            {"round": 1, "reviewed": h3, "raised": 2, "found": 2, "fixed": 1, "left": 1, "check": "green",
             "findings": f_fin, "classes": {"A": 1, "B": 1}},
        ],
    },
    {
        "project": "util", "branch": "claude/host-a/2026-11-08-finonly", "session": "uf2",
        "phase": "finish", "repo": repo, "worktree": repo, "started": t0 + 6000, "ended": t0 + 7000,
        "outcome": "clean",
        "rounds": [
            {"round": 1, "reviewed": h3, "raised": 1, "found": 0, "fixed": 0, "left": 0, "check": "green",
             "findings": "src/a.py:1 — [S2] ok\nverdict: OK-BUT\nevidence: fine\n", "classes": {}},
        ],
    },
]
(d / "build-review.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
gates = [
    {"ts": "2026-11-08T10:00:00+00:00", "project": "util", "branch": "claude/host-a/2026-11-08-feat",
     "phase": "build", "findings": {"S1": 1, "S2": 4, "S3": 2}, "wrong": {"S1": 1, "S2": 2},
     "diff": {"added": 120}, "opus_usd": 0.05},
    {"ts": "2026-11-08T12:00:00+00:00", "project": "util", "branch": "claude/host-a/2026-11-08-feat",
     "phase": "finish", "findings": {"S1": 0, "S2": 2, "S3": 1}, "wrong": {"S1": 0, "S2": 2},
     "diff": {"added": 130}, "opus_usd": 0.07},
]
(d / "review-gate.jsonl").write_text("\n".join(json.dumps(g) for g in gates) + "\n")
(d / "calls" / "2026-11-08.csv").write_text(
    "first,project,branch,agent,skill,cost\n"
    "2026-11-08T10:10:00+00:00,util,claude/host-a/2026-11-08-feat,reviewer,,4.50\n"
    "2026-11-08T11:39:00+00:00,util,claude/host-a/2026-11-08-finonly,reviewer,,1.00\n"
    "2026-11-08T11:41:00+00:00,util,claude/host-a/2026-11-08-finonly,general-purpose,code-review,1.25\n"
    "2026-11-08T12:10:00+00:00,util,claude/host-a/2026-11-08-feat,reviewer-high,,2.25\n"
    "2026-11-08T12:20:00+00:00,util,claude/host-a/2026-11-08-feat,main,,13.25\n"
)
PYU
uout=$(br compare --utility --logs "$UL" --since 2026-11-03 --repo "$UR")
check "$?" "0" "compare --utility: renders measure.py and slice.py's tables"
for h in "## Loops" "## Found per round, verified era" "## Per branch" "## Reviewer reports (review-gate.jsonl)" \
         "## The verifier's blocks, verified era" "### Confirmed (WRONG) items by verifier class (A-D), phase and round" \
         "### WRONG per verifier item (the rounds with kept text), by phase and round" "## Review spend" \
         "## Slice (confirmed code S1/S2 catches at rounds after the first"; do
  has "$uout" "$h" "  table: $h"
done
has "$uout" "| build r2 | 1 | 1 | 1 | 50% |" "  slice table: build r2 counts 1 inside (src/a.py:1), 1 outside (src/b.py:1), and 1 unread (no line)"
has "$uout" "| finish r1 | 1 | 1 | 0 | 50% |" "  slice table: finish r1 counts 1 inside (src/b.py:2) and 1 outside (src/a.py:3)"
has "$uout" "D2's population (build and landing rounds 2-3; narrow rounds and landing round 1 left out): 2 read, outside 1 (50%)" "  slice D2 population"
has "$uout" "Unread, why: no line 1" "  slice unread_why reports no line"
has "$uout" "Landing round 1 (the previous head is the last head reviewed before it, a build's or an earlier landing's), the build's last loop ended clean: inside 1, outside 1" "  slice landing round 1 by build outcome"
ujson=$(br compare --utility --logs "$UL" --since 2026-11-03 --repo "$UR" --json)
check "$(printf '%s' "$ujson" | js /dev/stdin 'd["build_loops"], d["finish_loops"], d["verifier"]["wrong"], d["verifier"]["by_verifier_class"]["A"]["all"], d["verifier"]["by_heuristic_class"]["code-defect"]["all"], d["spend"]["build_usd"], d["spend"]["finish_usd"], d["slice"]["all"]["inside"], d["slice"]["all"]["outside"], d["slice"]["all"]["unread"], d["slice"]["unread_why"].get("no line")')" \
  "(1, 2, 8, 4, 6, 4.5, 4.5, 2, 2, 1, 1)" "  compare --utility --json: loops, verifier classes, finish-only + code-review spend, and slice inside/outside/unread counts"
mkdir -p "$T/empty-util"
check "$(br compare --utility --logs "$T/empty-util")" "no ended build-review record in $T/empty-util" "  compare --utility on an empty log folder says so"
has "$uout" "effective" "  compare --utility prints each cost as list and effective (the core's cost_text), never list alone"
br compare --utility --logs "$UL" --since 2026/11/03 >/dev/null 2>&1
check "$?" "2" "  compare --since that is not YYYY-MM-DD exits 2, never a silent default that skips every call file"
br compare --logs "$UL" --verified-since 2026-13-40 >/dev/null 2>&1
check "$?" "2" "  compare --verified-since naming no real day exits 2"
mkdir -p "$T/other-gate" && printf '%s\n' '{"ts": "2026-11-08T13:00:00+00:00", "phase": "finish", "project": "util", "branch": "claude/host-a/2026-11-08-feat", "findings": {"S1": 9}}' > "$T/other-gate/review-gate.jsonl"
check "$(REVIEW_GATE_LOG="$T/other-gate/review-gate.jsonl" br compare --logs "$UL" --json)" "$(br compare --logs "$UL" --json)" \
  "  compare --logs DIR reads DIR's review-gate log, not \$REVIEW_GATE_LOG's (as --utility --logs does)"
check "$(python3 - "$B/build-review" "$T" <<'PYLX'
import json, pathlib, sys
from importlib.machinery import SourceFileLoader
br_mod = SourceFileLoader("br_mod", sys.argv[1]).load_module()
d = pathlib.Path(sys.argv[2]) / "util-linux" / "node"
(d / "calls").mkdir(parents=True, exist_ok=True)
(d / "build-review.jsonl").write_text(json.dumps({"project": "util", "branch": "claude/node/2026-11-08-lx", "session": "l1",
    "started": 1794124800, "ended": 1794128400, "outcome": "clean", "rounds": [{"round": 1, "raised": 0, "found": 0}]}) + "\n")
(d / "calls" / "2026-11-08.csv").write_text("first,project,branch,agent,skill,cost\n"
    "2026-11-08T04:30:00+00:00,~acct-a/projects/util,claude/node/2026-11-08-lx,reviewer,,3.00\n")
u = br_mod.compare_utility(d.parent, since_str="2026-11-03", vsince_str="2026-11-03")
rows, _ = br_mod.compare(d.parent)
print(u["spend"]["build_usd"], rows[0]["spend"]["build"])
PYLX
)" "3.0 3.0" "  a Linux node's HOME-relative call rows price its branches, as the record names the checkout's basename"
check "$(br compare --logs "$T/empty-util")" "no ended build-review record in $T/empty-util" "  compare --logs on an empty log folder names that folder"
cout_multi=$(br compare --logs "$UL" --json)
check "$(printf '%s' "$cout_multi" | js /dev/stdin 'len(d), d[0]["project"], d[0]["finish_rounds"], len(d[0]["finish"])')" \
  "(1, 'util', 1, 1)" "  compare --logs reads <host>/build-review.jsonl and <host>/review-gate.jsonl too"
check "$(python3 - "$B/build-review" "$UR" "$T" "$UH1" "$UH3" <<'PYU2'
import datetime as dt, json, pathlib, sys
from importlib.machinery import SourceFileLoader
br_mod = SourceFileLoader("br_mod", sys.argv[1]).load_module()
repo, t, h1, h3 = sys.argv[2], pathlib.Path(sys.argv[3]), sys.argv[4], sys.argv[5]
bks = br_mod._split_util_blocks(
    "src/a.py:1 — [S1] no evidence line\nverdict: WRONG\nclass: A\nfix: x\n\n"
    "src/a.py:2 — [S2] empty evidence line\nverdict: WRONG\nclass: A\nevidence:\nfix: y\n"
)
d = t / "util-r2" / "host-a"
d.mkdir(parents=True, exist_ok=True)
t0 = int(dt.datetime.fromisoformat("2026-11-08T10:00:00+00:00").timestamp())
recs = [
    {"project": "util", "branch": "claude/h/2026-11-08-pair", "session": "s1", "repo": repo, "worktree": repo,
     "started": t0, "ended": t0 + 100, "outcome": "clean",
     "rounds": [{"round": 1, "reviewed": h1, "raised": 1, "found": 0, "fixed": 0, "left": 0, "check": "green"}]},
    {"project": "other", "branch": "claude/h/2026-11-08-pair", "session": "s2", "repo": repo, "worktree": repo,
     "started": t0, "ended": t0 + 200, "outcome": "cap",
     "rounds": [{"round": 1, "reviewed": h3, "raised": 1, "found": 1, "fixed": 0, "left": 1, "check": "green"}]},
    {"project": "util", "branch": "claude/h/2026-11-08-pair", "session": "s3", "phase": "finish", "repo": repo, "worktree": repo,
     "ended": t0 + 300, "outcome": "clean",
     "rounds": [{"round": 1, "reviewed": h3, "raised": 1, "found": 1, "fixed": 1, "left": 0, "check": "green",
                 "findings": "src/b.py:2 — [S2] changed in h3\nverdict: WRONG\nclass: A\nevidence: reproduced\n"}]},
]
(d / "build-review.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
u = br_mod.compare_utility(t / "util-r2", since_str="2026-11-03", vsince_str="2026-11-03", repo_arg=repo)
print([x["verdict"] for x in bks], u["slice"]["all"]["inside"], u["slice"]["unread_why"], u["slice"]["landing_r1"]["clean_build"], u["slice"]["landing_r1"]["non_clean_build"])
PYU2
)" "['OK-BUT', 'OK-BUT'] 1 {} {'inside': 1} {}" \
  "  _split_util_blocks demotes missing/empty evidence, and slice keys prev/build_outcome by (project, branch) excluding self"

echo "== covers --road yard: a vendor's clean loop counts on the yard only small and off the judges' paths (framework-overhead S8, D3-C)"
mkdir -p "$T/log"; export REVIEW_GATE_LOG="$T/log/rg-yard.jsonl"
git init -q -b main "$T/yv"; seq 1 60 | sed 's/^/a = /' > "$T/yv/a.py"; git -C "$T/yv" add a.py; git -C "$T/yv" commit -q -m init
YVB=claude/laptop/2026-11-21-yv; YV="$T/wt-yv"; git -C "$T/yv" worktree add -q -b "$YVB" "$YV" main
yvloop() {   # $1: the loop's session; a build line for HEAD, then a Codex loop that ends clean on it
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "yv", "branch": sys.argv[1], "phase": "build", "head": sys.argv[2]}))' \
    "$YVB" "$(git -C "$YV" rev-parse HEAD)" >> "$REVIEW_GATE_LOG"
  REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID="$1" br round "$YV" --found 0 --fixed 0 --check green >/dev/null
  REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID="$1" br end "$YV" --outcome clean >/dev/null; }
seq 1 30 | sed 's/^/b = /' > "$YV/b.py"; git -C "$YV" add b.py; git -C "$YV" commit -q -m "a vendor's small change"
yvloop yv1
check "$(js "$(git -C "$YV" rev-parse --absolute-git-dir)/claude/build-review.json" 'd.get("agent")')" "codex" "a Codex build's clean loop (the fixture)"
GSY="$T/gate-yard"; cat > "$GSY" <<'GSYEOF'
#!/bin/sh
printf '{"principal": null, "gated": %s, "lane": {"name": "%s", "judge": %s, "warning": null, "inserted": 30}}\n' "${YARD_GATED:-null}" "${YARD_LANE:-small}" "${YARD_JUDGE:-null}"
GSYEOF
chmod +x "$GSY"
yv() { CLAUDE_CODE_SESSION_ID=fin BUILD_REVIEW_GATE="$GSY" "$B/build-review" covers "$YV" --base main "$@" 2>&1; }
out=$(yv); check "$?" "1" "/finish's read: vendor credit is off (wharf-runs/trust-vendor-review), as before"
out=$(yv --road yard); check "$?" "0" "the yard's read: 30 changed lines in the small lane, off the judges' paths: covered (D3-C)"
out=$(YARD_LANE=full yv --road yard); check "$?" "1" "  a vendor build off the small lane (150+ code / 400+ test inserted, or a judge's path): not covered"
has "$out" "the yard credits a vendor's loop only under 150 code / 400 test lines" "    saying so"
out=$(YARD_JUDGE='"modules/x/hooks/h.py"' yv --road yard); check "$?" "1" "  a lane that names a judge's path: not covered"
out=$(YARD_GATED='"modules/x/bin/y"' yv --road yard); check "$?" "1" "  a path on autofinish_exclude or review_xhigh: not covered"
has "$out" "a change on a gated path (modules/x/bin/y, autofinish_exclude or review_xhigh)" "    saying so (the gated read every builder meets on the yard, overhead-roi S8)"
check "$(yv --road yard --json | js /dev/stdin 'd["covered"], d["tip"] == sys.argv[3], bool(d["code_hash"])' "$(git -C "$YV" rev-parse HEAD)")" "(True, True, True)" \
  "  --json: the tip it judged and the code hash the yard compares after a restack"
sed -i.bak '1,50d' "$YV/a.py" && rm -f "$YV/a.py.bak"
seq 31 80 | sed 's/^/b = /' >> "$YV/b.py"; git -C "$YV" commit -qam "50 more inserted, 50 of main's deleted"
yvloop yv2
out=$(yv --road yard); check "$?" "0" "  80 inserted and 50 deleted (130 changed code lines): under 150 code, covered"
seq 1 390 | sed 's/^/t = /' > "$YV/test_y.py"
seq 81 90 | sed 's/^/b = /' >> "$YV/b.py"
git -C "$YV" add -A && git -C "$YV" commit -qm "140 code + 390 test changed lines"
yvloop yv3
out=$(yv --road yard); check "$?" "0" "  140 code + 390 test changed lines in small lane: covered (D3-C)"
mkdir -p "$YV/docs" && seq 1 11 | sed 's/^/g = /' > "$YV/docs/tests-guide.md"
git -C "$YV" add -A && git -C "$YV" commit -qm "docs/tests-guide.md pushes code to 151"
yvloop yv4
out=$(yv --road yard); check "$?" "1" "  140 + 11 in docs/tests-guide.md = 151 changed code lines: not covered"
has "$out" "a vendor build of 151 changed code lines, 150 or more" "    saying so (docs/tests-guide.md counts as code)"
git -C "$YV" rm -qf "$YV/docs/tests-guide.md"
seq 391 401 | sed 's/^/t = /' >> "$YV/test_y.py"
git -C "$YV" commit -qam "401 changed test lines"
yvloop yv5
out=$(yv --road yard); check "$?" "1" "  140 code + 401 test changed lines: not covered"
has "$out" "a vendor build of 401 changed test lines, 400 or more" "    saying so"
unset REVIEW_GATE_LOG

echo "== the cap's park: a capped build gets a next move, never an idle session the reaper ends (build-cap-park)"
# a stand-in dispatch and ask: each records its argv and cwd, and answers as the real one does (a queued --next's
# closing line; a relay with no live skipper); PARK_RC and PARK_OUT bend the dispatch for the refusal cases
PK="$T/park"; mkdir -p "$PK"
printf '#!/bin/sh\nprintf "%%s|%%s\\n" "$PWD" "$*" >> "%s/dispatch.calls"\nprintf "%%s\\n" "${DISPATCH_ARM:-}" >> "%s/dispatch.arm"\n[ -n "${PARK_OUT:-}" ] && { printf "%%s\\n" "$PARK_OUT"; exit "${PARK_RC:-0}"; }\nprintf "queued as q1\\nend your turn on this line: \\342\\217\\263 THIS SESSION IS WAITING FOR SOMETHING \\342\\200\\224 queued %%s (normal); the next step waits for a run to end; the skipper finishes it\\n" "$1"\nexit "${PARK_RC:-0}"\n' "$PK" "$PK" > "$PK/dispatch"
printf '#!/bin/sh\nprintf "%%s|%%s\\n" "$PWD" "$*" >> "%s/ask.calls"\n[ -n "${ASK_RC:-}" ] && { echo "ask relay: refused" >&2; exit "$ASK_RC"; }\nprintf "message: x\\nbackend: file \\302\\267 verdict: none \\302\\267 -\\nno live skipper: the ask waits for the owner. Park what rests on %%s, build the rest, then end on:\\n  \\360\\237\\233\\221 THIS SESSION IS WAITING FOR YOU \\342\\200\\224 %%s in the brief (Cap park)\\n" "$3" "$3"\n' "$PK" > "$PK/ask"
chmod +x "$PK/dispatch" "$PK/ask"
export BUILD_REVIEW_DISPATCH="$PK/dispatch" BUILD_REVIEW_ASK="$PK/ask"
kind() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.closing_kind(sys.argv[2]))' "$B/../../regatta/hooks" "$1"; }
pkrepo() {   # NAME: a worktree on claude/laptop/2026-11-20-NAME, its brief committed, as a dispatched build's
  git -C "$T/repo" worktree add -q -b "claude/laptop/2026-11-20-$1" "$T/wt-$1" main
  mkdir -p "$T/wt-$1/docs/handoff"
  printf '# %s\nSteps: S1 of docs/plan.md\nTask: build S1\n' "$1" > "$T/wt-$1/docs/handoff/2026-11-20-$1.md"
  git -C "$T/wt-$1" add docs; git -C "$T/wt-$1" commit -q -m "Seed: $1"
  printf 'x = 1\n' > "$T/wt-$1/a.py"; git -C "$T/wt-$1" add a.py; git -C "$T/wt-$1" commit -q -m work; }
capped() {   # WORKTREE SESSION: one round that left a real finding, then the cap's end
  CLAUDE_CODE_SESSION_ID="$2" br round "$1" --verdicts "$(vf 2)" --fixed 1 --left 1 --check green >/dev/null
  CLAUDE_CODE_SESSION_ID="$2" br end "$1" --outcome cap >/dev/null; }
pkrepo capdemo; PW="$T/wt-capdemo"; PB="claude/laptop/2026-11-20-capdemo"; PBRIEF="$PW/docs/handoff/2026-11-20-capdemo.md"
out=$(CLAUDE_CODE_SESSION_ID=pk1 br park "$PW"); check "$?" "2" "park with no loop of this session's: refused"
CLAUDE_CODE_SESSION_ID=pk1 br round "$PW" --verdicts "$(vf 1)" --fixed 0 --left 1 --check green >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=pk1 br park "$PW"); check "$?" "2" "park before the loop ended cap: refused"
has "$out" "ended cap" "  naming the end it follows"
CLAUDE_CODE_SESSION_ID=pk1 br end "$PW" --outcome held --why "D1 open" >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=pk1 br park "$PW"); check "$?" "2" "park after a held end: refused (a D-item already asks)"
capped "$PW" pk2
printf 'scratch\n' > "$PW/b.py"
out=$(CLAUDE_CODE_SESSION_ID=pk2 br park "$PW"); check "$?" "2" "park with uncommitted work: refused, so the brief is the branch's last commit"
rm -f "$PW/b.py"
head0=$(git -C "$PW" rev-parse HEAD)
out=$(CLAUDE_CODE_SESSION_ID=pk2 br park "$PW" --dry); check "$?" "0" "--dry: exit 0"
has "$out" "would dispatch a fix round" "  saying the road"
check "$(git -C "$PW" rev-parse HEAD)$([ -f "$PK/dispatch.calls" ] && echo ' called')" "$head0" "  and writes nothing, dispatches nothing"
out=$(CLAUDE_CODE_SESSION_ID=pk2 br park "$PW"); check "$?" "0" "a capped loop's first park: exit 0"
has "$(cat "$PBRIEF")" "## Build fix round " "  the brief gains a build fix round section"
has "$(cat "$PBRIEF")" "a.py:0 — [S2] a defect" "  holding the last round's confirmed findings, verbatim"
has "$(cat "$PBRIEF")" "fix round 1 of 3" "  and the round it is, of the ceiling"
has "$(cat "$PBRIEF")" "(1 fixed in that round, 1 left" "  saying how many the round fixed, since the record keeps no list of which"
check "$(git -C "$PW" diff --name-only HEAD~1 HEAD)" "docs/handoff/2026-11-20-capdemo.md" "  committed alone, the branch's last commit (dispatch --next's brief-last rule)"
has "$(git -C "$PW" log -1 --format=%B)" "Stood-By: build-review park" "  under an agent trailer, never read as the owner's"
check "$(git -C "$PW" log -1 --format=%B "refs/build-review/$PB" | grep '^Build-review:' | cut -d' ' -f1-3)" "Build-review: park 1" "  the park counted on the round ref, every host's count"
check "$(cat "$PK/dispatch.calls")" "$(cd "$PW" && pwd -P)|$PB --next --repo $(cd "$T/repo" && pwd -P)" "  dispatch --next from the worktree, so dispatch hands this run off"
check "$(cat "$PK/dispatch.arm")" "-" "  with DISPATCH_ARM=-: the cap's fix round takes the Claude road without a builder coin"
check "$(printf '%s\n' "$out" | tail -1)" "⏳ THIS SESSION IS WAITING FOR SOMETHING — queued $PB (normal); the next step waits for a run to end; the skipper finishes it" "  the run ends on the line dispatch gave it"
check "$(js "$(git -C "$PW" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["parked"]["road"]')" "fix-round" "  the record keeps the park's road"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import handover; print(handover.fix_round(open(sys.argv[2]).read()))' "$B" "$PBRIEF")" "False" \
  "  no landing's \`## Fix round\`: the landing switch still decides this build's landing"
out=$(CLAUDE_CODE_SESSION_ID=pk2 br park "$PW"); check "$?" "0" "a second park of the same loop: exit 0"
check "$(wc -l < "$PK/dispatch.calls" | tr -d ' ')" "1" "  dispatching nothing again"
has "$out" "queued $PB" "  and printing the same line to end on"
# the fix round's run caps again with equal findings: no progress, so the park asks
git -C "$PW" commit -q --allow-empty -m "the fix round's work"
capped "$PW" pk3
out=$(CLAUDE_CODE_SESSION_ID=pk3 br park "$PW"); check "$?" "0" "the fix round capped too: exit 0"
check "$(wc -l < "$PK/dispatch.calls" | tr -d ' ')" "1" "  no second fix round dispatched without progress"
has "$(cat "$PBRIEF")" "- **D1 — Cap park: capdemo's build review stopped at its cap" "  the park written as a D-item in the brief"
has "$(cat "$PBRIEF")" "no progress: the capped loops' real findings did not fall (previous=2, last=2)" "  saying why no round was dispatched, with both counts"
case "$(cat "$PBRIEF")" in *"➤ Recommended"*) echo "  FAIL the park's item carries a Recommended line a yolo would take"; fails=$((fails+1));; *) echo "  ok   no Recommended line: a fix round past the cap is a person's word";; esac
check "$(grep -c '^## Build fix round' "$PBRIEF") $(grep -c '^## D-list' "$PBRIEF")" "2 1" "  beside this loop's own findings section, under one D-list"
has "$(git -C "$PW" log -1 --format=%B)" "Ask: docs/handoff/2026-11-20-capdemo.md#D1" "  its commit's Ask: trailer, which ask poll turns into the board's card"
check "$(cat "$PK/ask.calls")" "$(cd "$PW" && pwd -P)|relay $(cd "$PW" && pwd -P)/docs/handoff/2026-11-20-capdemo.md D1" "  relayed through bin/ask relay, by the brief's real path (a runner's TMPDIR is a link)"
last=$(printf '%s\n' "$out" | tail -1)
has "$last" "🛑 THIS SESSION IS WAITING FOR YOU — D1 in the brief (Cap park) — " "  the relay's closing line carries the doc handover"
has "$last" "stop doc: no course" "  a missing Course page is named, never silently GitHub alone"
has "$(cat "$PBRIEF")" "Stop-Source: D1 docs/plan.md#S1" "  the temporary stop names its source step"
check "$(grep -c '^Stop-Doc: yes$' "$PBRIEF")" "0" "  never marked a stop doc: the answer's fix round prepares this brief, which a mark would refuse"
check "$(kind "$last")" "waiting" "  a closing kind dispatch-rc's said_its_end ends the run on, in a minute"
check "$(js "$(git -C "$PW" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["parked"]["road"]')" "ask" "  the record keeps the ask road"
# the relay refused: the park's own WAITING line, naming the item
git -C "$PW" commit -q --allow-empty -m "more work"
capped "$PW" pk4
out=$(ASK_RC=1 CLAUDE_CODE_SESSION_ID=pk4 br park "$PW"); check "$?" "0" "a relay that refused: exit 0 all the same"
last=$(printf '%s\n' "$out" | tail -1)
has "$last" "D2 in docs/handoff/2026-11-20-capdemo.md: the build review's cap park" "  its own WAITING line names the item and the doc"
check "$(kind "$last")" "waiting" "  a closing line dispatch-rc ends the run on"
# A vendor cap keeps its harness without drawing a builder coin (antigravity, run-vendor's cli name, as dispatch's agy);
# principal briefs still need Claude.
# Every row owns its branch and session so its park cannot reuse another row's receipt.
for park_case in codex agy empty claude unknown antigravity padded principal-worker principal-architect principal-unclear; do
  park_agent="$park_case"; park_tier=worker; park_harness=
  case "$park_case" in
    codex|agy) park_harness=" --harness $park_case" ;;
    antigravity) park_harness=" --harness agy" ;;   # run-vendor's REGATTA_BUILD_AGENT is the cli name; dispatch says agy
    empty) park_agent= ;;
    unknown) park_agent=other ;;
    padded) park_agent='codex ' ;;
    principal-worker) park_agent=codex; park_tier=principal-worker ;;
    principal-architect) park_agent=antigravity; park_tier=Principal-architect ;;   # the live word meets the principal gate
    principal-unclear) park_agent=codex; park_tier=principal ;;
  esac
  pkrepo "capharness-$park_case"
  PHW="$T/wt-capharness-$park_case"; PHB="claude/laptop/2026-11-20-capharness-$park_case"
  printf 'Tier: %s\n' "$park_tier" >> "$PHW/docs/handoff/2026-11-20-capharness-$park_case.md"
  git -C "$PHW" commit -qam "the fix round tier"
  REGATTA_BUILD_AGENT="$park_agent" capped "$PHW" "ph-$park_case"
  out=$(REGATTA_BUILD_AGENT="$park_agent" DISPATCH_ARM=codex CLAUDE_CODE_SESSION_ID="ph-$park_case" br park "$PHW")
  check "$?" "0" "$park_case cap: park succeeds"
  check "$(tail -1 "$PK/dispatch.calls")" "$(cd "$PHW" && pwd -P)|$PHB --next --repo $(cd "$T/repo" && pwd -P)$park_harness" \
    "  $park_case: dispatch receives the expected harness arguments"
  check "$(tail -1 "$PK/dispatch.arm")" "-" "  $park_case: DISPATCH_ARM=- suppresses a fresh coin"
  check "$(js "$(git -C "$PHW" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["parked"]["road"]')" "fix-round" \
    "  $park_case: a fix round was dispatched"
done
# The land road (park-land-on-green, the owner 2026-12-19): a capped loop whose last round left no real finding with its
# check green goes to its landing, with no fix round and no question (PR 1196 sat parked with 0 left and a green check)
# Its loops read their review from a gate line and fix in a commit after it (park_lands' fix_slice), under a cap of 1,
# so each one-round loop reaches its cap (park_lands' cap test; a case below caps early); the narrow round is off here,
# and its own case below lands with it on
export REVIEW_GATE_LOG="$T/log/rg-parkland.jsonl"; PNK="$(cfg_own wharf-runs/build-review-narrow)"; printf 'off\n' > "$PNK"
printf '1\n' > "$K"
pkrg() {   # WORKTREE: a build review-gate line whose head is the worktree's HEAD, the commit the round's review read
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "repo", "branch": sys.argv[1], "phase": "build", "head": sys.argv[2]}))' \
    "$(git -C "$1" rev-parse --abbrev-ref HEAD)" "$(git -C "$1" rev-parse HEAD)" >> "$REVIEW_GATE_LOG"; }
pkfix() { printf 'x = 3\n' > "$1/a.py"; git -C "$1" commit -qam "the round's fix"; }   # WORKTREE: the fix after the review
pkland() {   # NAME SESSION FIXED CHECK: a worktree whose one round's review read its work, found 2 real, fixed FIXED in a commit, then the cap's end
  pkrepo "$1"; pkrg "$T/wt-$1"; pkfix "$T/wt-$1"
  CLAUDE_CODE_SESSION_ID="$2" br round "$T/wt-$1" --verdicts "$(vf 2)" --fixed "$3" --check "$4" >/dev/null
  CLAUDE_CODE_SESSION_ID="$2" br end "$T/wt-$1" --outcome cap >/dev/null; }
pkcalls() { printf '%s %s' "$(cat "$PK/dispatch.calls" 2>/dev/null | wc -l | tr -d ' ')" "$(cat "$PK/ask.calls" 2>/dev/null | wc -l | tr -d ' ')"; }
pkland parkland pl1 2 green; WL="$T/wt-parkland"; BL=claude/laptop/2026-11-20-parkland; RL="$(git -C "$WL" rev-parse --absolute-git-dir)/claude/build-review.json"
check "$(js "$RL" 'd["rounds"][-1]["reviewed"] == d["rounds"][-1]["tip"], bool(d["rounds"][-1]["reviewed"])')" "(False, True)" \
  "a land case's round: its review read a commit, its fix the one after"
c0=$(pkcalls); h0=$(git -C "$WL" rev-parse HEAD); b0=$(cat "$WL/docs/handoff/2026-11-20-parkland.md")
out=$(CLAUDE_CODE_SESSION_ID=pl1 br gate "$WL" --session pl1); check "$?" "1" "a capped loop with nothing left, before its park: gate still refuses the cap"
out=$(CLAUDE_CODE_SESSION_ID=pl1 br park "$WL" --dry); check "$?" "0" "nothing left, check green: --dry exits 0"
has "$out" "would land: the capped loop's last round (1) left no real finding and its check was green" "  naming the land road"
out=$(CLAUDE_CODE_SESSION_ID=pl1 br park "$WL"); check "$?" "0" "nothing left, check green: the park exits 0"
check "$(pkcalls)" "$c0" "  no fix round dispatched and no D-item relayed"
check "$(git -C "$WL" rev-parse HEAD)" "$h0" "  no commit on the branch"
check "$(cat "$WL/docs/handoff/2026-11-20-parkland.md")" "$b0" "  the brief unchanged: no Build fix round section, no Cap park item"
check "$(git -C "$WL" log -1 --format=%B "refs/build-review/$BL" | grep '^Build-review:')" "Build-review: land session=pl1 by=park steps=S1 doc=docs/handoff/2026-11-20-parkland.md" "  a land on the round ref: the park budget restarts and the step's count ends (its plan absent, the brief stands as its doc, as clean_steps writes it)"
check "$(js "$RL" 'd["parked"]["road"], d["landed"] == d["ended"]')" "('land', True)" "  the record keeps the land road and its landed end"
has "$out" "build-review: parked (land) at " "  saying the road"
last=$(printf '%s\n' "$out" | tail -1)
has "$last" "mark the brief's steps done; then, as after a clean end, write the next step's brief and run dispatch --next where there is a next step, else end on the hand-over line" \
  "  its last line: land as is's move, the chain's next step as after a clean end, else the hand-over line"
check "$(kind "$last")" "None" "  no closing line of its own: the run ends on the hand-over line"
out=$(CLAUDE_CODE_SESSION_ID=pl1 br gate "$WL" --session pl1); check "$?" "0" "  gate passes the landed cap, so the run's hand-over reads as a clean loop's"
out=$(CLAUDE_CODE_SESSION_ID=pl1 br park "$WL"); check "$?" "0" "  a second park of the landed loop: exit 0"
has "$out" "mark the brief's steps done; then, as after a clean end" "    printing the same line"
check "$(git -C "$WL" log --format=%B "refs/build-review/$BL" | grep -c '^Build-review: land ')" "1" "    and no second land"
# a red check, a real finding left, an unread count, a vendor's cap or an armed hit: today's roads, unchanged
pkland caplandred plr 2 red; c0=$(pkcalls)
out=$(CLAUDE_CODE_SESSION_ID=plr br park "$T/wt-caplandred"); check "$?" "0" "nothing left, check red: exit 0"
check "$(pkcalls)" "$(( ${c0% *} + 1 )) ${c0#* }" "  a fix round dispatched, as before"
check "$(js "$(git -C "$T/wt-caplandred" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["parked"]["road"], "landed" in d')" "('fix-round', False)" "  never the land road"
pkland caplandleft pll 1 green; c0=$(pkcalls)
out=$(CLAUDE_CODE_SESSION_ID=pll br park "$T/wt-caplandleft"); check "$?" "0" "one real finding left, check green: exit 0"
check "$(js "$(git -C "$T/wt-caplandleft" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["parked"]["road"]')" "fix-round" "  a fix round, as before"
pkland caplandnone pln 2 green; c0=$(pkcalls); RN="$(git -C "$T/wt-caplandnone" rev-parse --absolute-git-dir)/claude/build-review.json"
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["rounds"][-1].pop("left"); json.dump(d, open(sys.argv[1], "w"))' "$RN"
out=$(CLAUDE_CODE_SESSION_ID=pln br park "$T/wt-caplandnone" --dry); has "$out" "would dispatch a fix round" "a last round whose left does not read: --dry names the fix round"
out=$(CLAUDE_CODE_SESSION_ID=pln br park "$T/wt-caplandnone"); check "$?" "0" "  and the park exits 0"
check "$(pkcalls) $(js "$RN" 'd["parked"]["road"]')" "$(( ${c0% *} + 1 )) ${c0#* } fix-round" "  dispatching a fix round, never landing"
pkrepo caplandvendor; WLV="$T/wt-caplandvendor"; pkrg "$WLV"; pkfix "$WLV"   # every guard before the vendor's met
REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=plv br round "$WLV" --verdicts "$(vf 2)" --fixed 2 --check green >/dev/null
REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=plv br end "$WLV" --outcome cap >/dev/null
out=$(REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=plv br park "$WLV"); check "$?" "0" "a vendor's cap with nothing left: exit 0"
check "$(js "$(git -C "$WLV" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["parked"]["road"]')" "fix-round" "  its fix round, as before: run-vendor has no hand-over after park"
pkland caplandarmed pla 2 green; WLA="$T/wt-caplandarmed"; BLA=claude/laptop/2026-11-20-caplandarmed
# an armed hit no answer followed, as another host's round would leave it: a land would answer it as the owner's
tip=$(git -C "$WLA" rev-parse "refs/build-review/$BLA")
hit=$(printf 'Review round 2\n\nBuild-review: round 2 session=other source=build found=1 armed=A\n' | git -C "$WLA" commit-tree "$(git -C "$WLA" hash-object -w -t tree /dev/null)" -p "$tip")
git -C "$WLA" update-ref "refs/build-review/$BLA" "$hit"
has "$(git -C "$WLA" log -1 --format=%B "refs/build-review/$BLA")" "armed=A" "an armed hit written on the round ref"
out=$(CLAUDE_CODE_SESSION_ID=pla br park "$WLA" --dry); check "$?" "0" "an armed hit on the round ref: --dry exits 0"
lacks "$out" "would land" "  and never lands past the owner's open question"
has "$out" "would dispatch a fix round" "  taking the fix round as before"
# the land road's other guards (park-land-on-green's landing review), each a case a dropped line would let through
ET=$(git -C "$T/repo" hash-object -w -t tree /dev/null)
# a park this session counted and never recorded: that fix round may be queued against this branch, so it asks
pkland caplandcounted plc 2 green; WLC="$T/wt-caplandcounted"; BLC=claude/laptop/2026-11-20-caplandcounted
pc=$(printf 'Build fix round 1 dispatched after the cap\n\nBuild-review: park 1 session=plc tip=%s\n' "$(git -C "$WLC" rev-parse HEAD)" \
  | git -C "$WLC" commit-tree "$ET" -p "$(git -C "$WLC" rev-parse "refs/build-review/$BLC")")
git -C "$WLC" update-ref "refs/build-review/$BLC" "$pc"
out=$(CLAUDE_CODE_SESSION_ID=plc br park "$WLC" --dry); check "$?" "0" "nothing left, check green, a park this session counted unrecorded: --dry exits 0"
has "$out" "would ask: an earlier park of this session counted fix round 1" "  it asks, never lands past a round that may be queued"
# an earlier round's UNVERIFIABLE S1: no later review re-verifies it, so a clean last round does not land (a cap of 2,
# both rounds run; the last one's review is a gate line and its fix a commit, so the S1 test alone refuses it)
printf '2\n' > "$K"
pkrepo caplands1; WLS="$T/wt-caplands1"; s1f="$T/vf-s1-$RANDOM"
{ cat "$(vf 2)"; printf 'b.py:1 — [S1] a theory\nverdict: UNVERIFIABLE\nevidence: none shown\n'; } > "$s1f"
CLAUDE_CODE_SESSION_ID=pls br round "$WLS" --verdicts "$s1f" --fixed 2 --check green >/dev/null
pkrg "$WLS"; pkfix "$WLS"
CLAUDE_CODE_SESSION_ID=pls br round "$WLS" --verdicts "$(vf 1)" --fixed 1 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=pls br end "$WLS" --outcome cap >/dev/null
check "$(js "$(git -C "$WLS" rev-parse --absolute-git-dir)/claude/build-review.json" '[r.get("open_s1") for r in d["rounds"]], d["rounds"][-1]["left"]')" "([1, 0], 0)" \
  "an S1 left UNVERIFIABLE in round 1, round 2 left nothing"
out=$(CLAUDE_CODE_SESSION_ID=pls br park "$WLS" --dry); lacks "$out" "would land" "  never the land road: any round's S1 holds it"
has "$out" "would dispatch a fix round" "  the fix round, as before"
printf '1\n' > "$K"
# code committed after the green round: its green is stale, so no land; prose after it (a doc) still lands
pkland caplandmoved plm 2 green; WLM="$T/wt-caplandmoved"
printf 'x = 2\n' > "$WLM/a.py"; git -C "$WLM" commit -qam "code past the green round"
out=$(CLAUDE_CODE_SESSION_ID=plm br park "$WLM" --dry); lacks "$out" "would land" "code committed after the green round: never the land road"
has "$out" "would dispatch a fix round" "  the fix round reviews it"
pkland caplandprose plp 2 green; WLP="$T/wt-caplandprose"
printf 'a note\n' > "$WLP/docs/note.md"; git -C "$WLP" add docs; git -C "$WLP" commit -qm "prose past the green round"
out=$(CLAUDE_CODE_SESSION_ID=plp br park "$WLP" --dry); has "$out" "would land" "  prose alone after it: the land road stands (branch_moved, as prose_since)"
# fixes never recorded: --left 0 with --fixed 0, and a narrow round that confirmed a finding, never land
pkrepo caplandunfixed; WLU="$T/wt-caplandunfixed"
CLAUDE_CODE_SESSION_ID=plu br round "$WLU" --verdicts "$(vf 2)" --fixed 0 --left 0 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=plu br end "$WLU" --outcome cap >/dev/null
check "$(js "$(git -C "$WLU" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["rounds"][-1]["found"], d["rounds"][-1]["fixed"], d["rounds"][-1]["left"]')" "(2, 0, 0)" \
  "a round that found 2, fixed none and says it left none"
out=$(CLAUDE_CODE_SESSION_ID=plu br park "$WLU" --dry); lacks "$out" "would land" "  never the land road: the fixes are not on record"
has "$out" "would dispatch a fix round" "  the fix round, as before"
pkland caplandnarrow plw 2 green; RW="$(git -C "$T/wt-caplandnarrow" rev-parse --absolute-git-dir)/claude/build-review.json"
# fixed left as recorded (2), so the narrow test alone refuses it
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["rounds"][-1]["narrow"] = {"from": "a", "to": "b"}; json.dump(d, open(sys.argv[1], "w"))' "$RW"
out=$(CLAUDE_CODE_SESSION_ID=plw br park "$T/wt-caplandnarrow" --dry); lacks "$out" "would land" "a narrow last round that confirmed 2: never the land road"
# --fixed is the builder's word (round 17's review): a fix the code does not show, or a review no gate line names, never lands
pkrepo caplandnofix; WLN="$T/wt-caplandnofix"; pkrg "$WLN"; git -C "$WLN" commit -q --allow-empty -m "a fix that changes nothing"
CLAUDE_CODE_SESSION_ID=plx br round "$WLN" --verdicts "$(vf 2)" --fixed 2 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=plx br end "$WLN" --outcome cap >/dev/null
check "$(js "$(git -C "$WLN" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["rounds"][-1]["fixed"], d["rounds"][-1]["left"], d["rounds"][-1]["reviewed"] == d["rounds"][-1]["tip"]')" "(2, 0, False)" \
  "a round that says it fixed 2 and left none, its only commit since its review an empty one"
out=$(CLAUDE_CODE_SESSION_ID=plx br park "$WLN" --dry); lacks "$out" "would land" "  never the land road: the fix changed nothing since its review read"
has "$out" "would dispatch a fix round" "  the fix round, as before, whose brief holds the findings"
pkrepo caplandnogate; WLG="$T/wt-caplandnogate"; pkfix "$WLG"
CLAUDE_CODE_SESSION_ID=plg br round "$WLG" --verdicts "$(vf 2)" --fixed 2 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=plg br end "$WLG" --outcome cap >/dev/null
check "$(js "$(git -C "$WLG" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["rounds"][-1]["reviewed"]')" "None" "a round no review-gate line names"
out=$(CLAUDE_CODE_SESSION_ID=plg br park "$WLG" --dry); lacks "$out" "would land" "  never the land road: no commit shows what its review read, so no fix shows"
# the narrow round on (its default): a cap of 1 reached, its fix in code and green, lands. The narrow round the run did
# not take cannot run once the loop ended cap (round 18's review), so /finish's review reads the fixes, as with it off
rm -f "$PNK"; pkland caplandnarrowon plo 2 green; WLO="$T/wt-caplandnarrowon"; RO="$(git -C "$WLO" rev-parse --absolute-git-dir)/claude/build-review.json"
out=$(CLAUDE_CODE_SESSION_ID=plo br park "$WLO" --dry); has "$out" "would land" "the narrow round on, the cap reached: the land road"
printf '2\n' > "$K"
out=$(CLAUDE_CODE_SESSION_ID=plo br park "$WLO" --dry); lacks "$out" "would land" "  the same loop under a cap of 2, one round run: never the land road"
has "$out" "would dispatch a fix round" "    the fix round, whose loop reads the fixes"
printf '1\n' > "$K"; c0=$(pkcalls)
out=$(CLAUDE_CODE_SESSION_ID=plo br park "$WLO"); check "$?" "0" "  back under a cap of 1: the park exits 0"
check "$(pkcalls) $(js "$RO" 'd["parked"]["road"], d["landed"] == d["ended"]')" "$c0 ('land', True)" "    and lands, no fix round dispatched"
printf 'off\n' > "$PNK"
# an end cap below the cap (round 18's code review): the rounds it still had would have read its fixes, so it never lands
printf '2\n' > "$K"; pkland caplandearly ple 2 green; WLE="$T/wt-caplandearly"; BLE=claude/laptop/2026-11-20-caplandearly; c0=$(pkcalls)
check "$(js "$(git -C "$WLE" rev-parse --absolute-git-dir)/claude/build-review.json" 'len(d["rounds"]), d["outcome"], d["rounds"][-1]["left"]')" "(1, 'cap', 0)" \
  "a loop ended cap after 1 round of a cap of 2, nothing left, check green"
out=$(CLAUDE_CODE_SESSION_ID=ple br park "$WLE"); check "$?" "0" "  its park exits 0"
check "$(pkcalls) $(js "$(git -C "$WLE" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["parked"]["road"], "landed" in d')" \
  "$(( ${c0% *} + 1 )) ${c0#* } ('fix-round', False)" "  a fix round dispatched, never the land road"
check "$(git -C "$WLE" log --format=%B "refs/build-review/$BLE" | grep -c '^Build-review: land ')" "0" "  and no land on the round ref"
printf '1\n' > "$K"
# a split this step's fix round lands under keeps standing: the land carries the step and its doc, as a build clean does
pkrepo caplandsplit; WLT="$T/wt-caplandsplit"; BLT=claude/laptop/2026-11-20-caplandsplit
printf '# plan\n## S1\n' > "$WLT/docs/plan.md"; git -C "$WLT" add docs; git -C "$WLT" commit -qm "the plan the brief names"
sp=$(printf 'Review loop: land and split\n\nBuild-review: split session=old from=S1 doc=docs/plan.md\n' | git -C "$WLT" commit-tree "$ET")
git -C "$WLT" update-ref "refs/build-review/$BLT" "$sp"
pkrg "$WLT"; pkfix "$WLT"
CLAUDE_CODE_SESSION_ID=plt br round "$WLT" --verdicts "$(vf 2)" --fixed 2 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=plt br end "$WLT" --outcome cap >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=plt br park "$WLT"); check "$?" "0" "a capped fix round of a split's own step: the park exits 0"
has "$(git -C "$WLT" log -1 --format=%B "refs/build-review/$BLT")" "Build-review: land session=plt by=park steps=S1 doc=docs/plan.md" "  landing, its trailer naming the step and its doc"
cat > "$T/splitstands.py" <<'PYU'
import sys, importlib.util
from importlib.machinery import SourceFileLoader
path, wt, branch = sys.argv[1:4]
sys.argv = [path]
loader = SourceFileLoader("br_split", path)
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("br_split", loader))
loader.exec_module(m)
print(bool(m.standing_split(m.local_trailers(wt, branch))))
PYU
check "$(python3 "$T/splitstands.py" "$B/build-review" "$WLT" "$BLT")" "True" "  and the split still stands, so the re-landing reads its carried findings"
# park_land's fallbacks: a land the round ref will not take (the other roads), a record that will not save (exit 2)
pkland caplandnoref plf 2 green; WLF="$T/wt-caplandnoref"; BLF=claude/laptop/2026-11-20-caplandnoref
: > "$T/repo/.git/refs/build-review/$BLF.lock"
out=$(CLAUDE_CODE_SESSION_ID=plf br park "$WLF"); check "$?" "0" "a round ref that refuses the land: exit 0"
has "$out" "the land was not recorded on the round ref" "  naming it"
check "$(js "$(git -C "$WLF" rev-parse --absolute-git-dir)/claude/build-review.json" 'd["parked"]["road"], "landed" in d')" "('ask', False)" "  taking the other roads, never a landed end"
rm -f "$T/repo/.git/refs/build-review/$BLF.lock"
pkland caplandnosave plk 2 green; WLK="$T/wt-caplandnosave"; BLK=claude/laptop/2026-11-20-caplandnosave
# an origin, so what reaches it is read too: nothing before the record saves (round 17's review)
PKO="$T/caplandnosave-origin.git"; git init -q --bare "$PKO"; git -C "$T/repo" remote add origin "$PKO"
RK="$(git -C "$WLK" rev-parse --absolute-git-dir)/claude/build-review.json"; mkdir "$RK.tmp"; k0=$(git -C "$WLK" rev-parse "refs/build-review/$BLK")
out=$(CLAUDE_CODE_SESSION_ID=plk br park "$WLK"); check "$?" "2" "a record that will not save after the land: exit 2"
has "$out" "the record did not save" "  saying so"
has "$out" "the land is withdrawn" "  and the land taken back off the round ref"
check "$(git -C "$WLK" rev-parse "refs/build-review/$BLK") $(js "$RK" '"parked" in d, "landed" in d')" "$k0 (False, False)" \
  "  the round ref back at its tip before the land, the record unchanged: nothing written"
check "$(git -C "$PKO" log --format=%B "refs/build-review/$BLK" 2>/dev/null | grep -c '^Build-review: land ')" "0" "  and no land on origin"
rmdir "$RK.tmp"
out=$(CLAUDE_CODE_SESSION_ID=plk br park "$WLK"); check "$?" "0" "  a second park: exit 0"
check "$(js "$RK" 'd["parked"]["road"], d["landed"] == d["ended"]')" "('land', True)" "  and it lands"
check "$(git -C "$WLK" log --format=%B "refs/build-review/$BLK" | grep -c '^Build-review: land ') $(git -C "$PKO" log --format=%B "refs/build-review/$BLK" | grep -c '^Build-review: land ')" "1 1" \
  "  its one land on the round ref, pushed to origin once the record saved"
git -C "$T/repo" remote remove origin
rm -f "$PNK"; unset REVIEW_GATE_LOG; printf '5\n' > "$K"
# Progress is measured between final reviews of capped loops, not within one loop, from left, or as a sum.
pkrepo capprogress; WP="$T/wt-capprogress"; BP=claude/laptop/2026-11-20-capprogress
capped_count() {   # WORKTREE SESSION FOUND FIXED
  CLAUDE_CODE_SESSION_ID="$2" br round "$1" --verdicts "$(vf "$3")" --fixed "$4" --check green >/dev/null
  CLAUDE_CODE_SESSION_ID="$2" br end "$1" --outcome cap >/dev/null; }
CLAUDE_CODE_SESSION_ID=pp1 br round "$WP" --verdicts "$(vf 8)" --fixed 0 --check green >/dev/null
capped_count "$WP" pp1 6 5; CLAUDE_CODE_SESSION_ID=pp1 br park "$WP" >/dev/null
n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
CLAUDE_CODE_SESSION_ID=pp2 br round "$WP" --verdicts "$(vf 7)" --fixed 0 --check green >/dev/null
capped_count "$WP" pp2 4 3
out=$(CLAUDE_CODE_SESSION_ID=pp2 br park "$WP"); check "$?" "0" "a second capped loop with fewer real findings: exit 0"
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "1 0" \
  "  6 to 4 confirmed findings dispatches, although both loops left 1"
has "$(cat "$WP/docs/handoff/2026-11-20-capprogress.md")" "fix round 2 of 3" "  the new brief names the round and ceiling"
capped_count "$WP" pp3 2 1; CLAUDE_CODE_SESSION_ID=pp3 br park "$WP" >/dev/null
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 ))" "2" "  4 to 2 dispatches the third fix round"
capped_count "$WP" pp4 1 0
out=$(CLAUDE_CODE_SESSION_ID=pp4 br park "$WP"); check "$?" "0" "at the ceiling, even with progress: exit 0"
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "2 1" \
  "  the fourth round asks instead of dispatching"
has "$(cat "$WP/docs/handoff/2026-11-20-capprogress.md")" "reached the ceiling (3 of 3)" "  the Cap park item names the ceiling"
check "$(git -C "$WP" log --format=%B "refs/build-review/$BP" | grep -c '^Build-review: park ')" "3" "  exactly three parks recorded on the ref"
pkrepo capmore; WM="$T/wt-capmore"
capped_count "$WM" pm1 2 0; CLAUDE_CODE_SESSION_ID=pm1 br park "$WM" >/dev/null
n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
capped_count "$WM" pm2 3 2; CLAUDE_CODE_SESSION_ID=pm2 br park "$WM" >/dev/null
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "0 1" \
  "more confirmed findings asks, even when fewer are left"
has "$(cat "$WM/docs/handoff/2026-11-20-capmore.md")" "no progress: the capped loops' real findings did not fall (previous=2, last=3)" "  the increased counts are in the item"
# A delayed host's cap stays at its original fork position, including through another replay.
cat > "$T/park-replay.py" <<'PARKREPLAY'
import importlib.util
import contextlib
import io
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import sys

loader = SourceFileLoader("park_replay_br", sys.argv[1])
br = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(br)

class History:
    """Two hosts' round-ref histories; real replay, trailer parsing and park judgement, no network or disk writes."""
    def __init__(self):
        self.commits = {}

    def commit(self, parent, message):
        sha = "%040x" % (len(self.commits) + 1)
        self.commits[sha] = (parent, message)
        return sha

    def walk(self, tip):
        result = []
        while tip:
            result.append(tip)
            tip = self.commits[tip][0]
        return result

    def run(self, args, **kwargs):
        op = args[3:]
        if op[0] == "rev-list":
            excluded, tip = op[-1].split("..")
            shas = [s for s in self.walk(tip) if s not in self.walk(excluded)]
            out = "\n".join(reversed(shas) if "--reverse" in op else shas)
        elif op[0] == "mktree":
            out = "f" * 40
        elif op[0] == "commit-tree":
            out = self.commit(op[op.index("-p") + 1], kwargs["input"])
        elif op[0] == "log" and "-1" in op:
            parent, message = self.commits[op[-1]]
            assert "--format=%P%x00%B" in op or "--format=%B" in op, op
            out = (parent or "") + "\0" + message if "--format=%P%x00%B" in op else message
        elif op[0] == "log":
            out = "".join(s + "\0" + self.commits[s][1] + "\x01" for s in reversed(self.walk(op[-1])))
        else:
            raise AssertionError(args)
        return SimpleNamespace(returncode=0, stdout=out, stderr="")

    def cap(self, parent, session, found, source="build"):
        return self.commit(parent, "cap\n\nBuild-review: cap session=%s source=%s found=%s" % (session, source, found))

    def judge(self, tip, session="current", source="build"):
        with patch.object(br, "sync_ref", return_value=(tip, None)):
            return br.parks_since("memory", "claude/laptop/cap-replay", session, source)

for old, current in ((10, 8), (10, 6), (10, 4), (2, 5)):
    h = History()
    common = h.commit(None, "common\n\nBuild-review: round 1 session=seed source=build found=10")
    host_a = h.cap(common, "old", old)
    host_b = h.cap(common, "previous", 6)
    host_b = h.commit(host_b, "park\n\nBuild-review: park 1 session=previous")
    with patch.object(br.subprocess, "run", side_effect=h.run):
        # Repeat the replay as a third host can: original placement and aliases must survive both copies.
        tip = br.replay("memory", host_b, host_a)
        again = br.replay("memory", host_b, tip)
        for replayed in (tip, again):
            head = h.cap(replayed, "current", current)
            n, why = h.judge(head)
            assert n == 1, (n, why)
            if current >= 6:
                assert "previous=6, last=%d" % current in (why or ""), (old, current, why)
            else:
                assert why is None, (old, current, why)
            ts = br.trailers("memory", head)
            assert [t["found"] for t in br.ordered_caps(ts, 0)] == [old, 6, current]
    print("  ok   two hosts: delayed cap %d, baseline 6, current %d, including a second replay" % (old, current))

for fork in ("root", "round", "newer"):
    h = History()
    common = h.commit(None, "common\n\nBuild-review: round 1 session=seed source=build found=10")
    previous = h.cap(common, "previous", 6)
    host_b = h.commit(previous, "park\n\nBuild-review: park 1 session=previous")
    parent = {"root": None, "round": common, "newer": previous}[fork]
    if fork == "round":
        parent = h.commit(parent, "round\n\nBuild-review: round 2 session=old source=build found=10")
    host_a = h.cap(parent, "old", 10)
    with patch.object(br.subprocess, "run", side_effect=h.run):
        head = h.cap(br.replay("memory", host_b, host_a), "current", 8)
        n, why = h.judge(head)
        assert n == 1, (n, why)
        if fork == "newer":
            # It followed the six-finding loop, but that loop's park handed the round on: a cap of a loop that
            # never parked cannot stand in for the parking loop's count (the landing review), so it asks.
            assert "preceding loop's capped count is not on the round ref" in (why or ""), why
        else:
            assert "previous=6, last=8" in (why or ""), why
print("  ok   original roots, replayed parent chains and genuinely newer caps retain their order")

for current in (8, 6, 4):
    h = History()
    common = h.commit(None, "common\n\nBuild-review: round 1 session=seed source=build found=10")
    host_a = h.cap(common, "old", 2)
    previous = h.cap(common, "previous", 6)
    parked = h.commit(previous, "park\n\nBuild-review: park 1 session=previous")
    ended = h.cap(parked, "current", current)
    with patch.object(br.subprocess, "run", side_effect=h.run):
        head = br.replay("memory", ended, host_a)   # sync between this session's end and park
        ts = br.trailers("memory", head)
        assert [t["found"] for t in ts if t["kind"] == "cap"] == [6, current, 2]
        assert [t["found"] for t in br.ordered_caps(ts, 0)] == [2, 6, current]
        n, why = h.judge(head)
        if current >= 6:
            assert n == 1 and "previous=6, last=%d" % current in (why or ""), (current, n, why)
        else:
            assert (n, why) == (1, None), (n, why)
        top = Path(sys.argv[1]).resolve().parent
        branch = "claude/laptop/cap-replay"
        record = dict(branch=branch, session="current", ended=1, outcome="cap", rounds=[dict(found=current)])
        output = io.StringIO()
        with patch.object(br, "sync_ref", return_value=(head, None)), \
             patch.object(br, "dirty_paths", return_value=[]), \
             patch.object(br, "session_parked", return_value=False), \
             patch.object(br, "park_brief", return_value=(top / "docs/handoff/memory.md", "")), \
             patch.object(br, "git", return_value=str(top)), contextlib.redirect_stdout(output):
            rc = br.park("memory", record, branch, str(top), "current", dry=True)
        assert rc == 0, output.getvalue()
        expected = "would ask:" if current >= 6 else "would dispatch a fix round:"
        assert output.getvalue().startswith(expected), output.getvalue()
        # Another source in this same session, or a later distinct loop, cannot replace this cap or its predecessor.
        for extra in (h.cap(head, "current", 2, "finish"), h.cap(head, "later", 20)):
            assert h.judge(extra) == (n, why), h.judge(extra)
        for session, source in (("missing", "build"), ("current", "finish")):
            _, missing = h.judge(head, session, source)
            assert "identity does not read" in (missing or ""), missing
    print("  ok   replay between end and park: current %d keeps baseline 6, including the park dry run" % current)

for marker in ("", "Replayed-After: " + "e" * 40 + "\n"):
    h = History()
    base = h.cap(None, "previous", 6)
    park = h.commit(base, "park\n\nBuild-review: park 1 session=previous")
    old = h.commit(park, "old\n\nBuild-review: cap session=old source=build found=10\n" + marker +
                   "Replayed-From: " + "d" * 40)
    head = h.cap(old, "current", 8)
    with patch.object(br.subprocess, "run", side_effect=h.run):
        n, why = h.judge(head)
        assert n == 1 and "original order does not read" in (why or ""), (n, why)
print("  ok   missing replay ordering evidence asks instead of granting progress")

# The first fix round compares nothing: no cap trailer, an unreadable count or unordered history never blocks it.
for last in ("", "cap\n\nBuild-review: cap session=current source=build found=?",
             "old\n\nBuild-review: cap session=old source=build found=1\nReplayed-From: " + "d" * 40):
    h = History()
    head = h.commit(None, "round\n\nBuild-review: round 1 session=current source=build found=3")
    if last:
        head = h.commit(head, last)
    with patch.object(br.subprocess, "run", side_effect=h.run):
        assert h.judge(head) == (0, None), (last, h.judge(head))
print("  ok   a first park dispatches without cap evidence")

# The baseline is the loop that handed this one its round. A predecessor whose cap never reached the ref (a failed
# write, a push another host never saw), or whose cap replay placed at an older fork, asks rather than let an older
# loop's count stand in; with the predecessor's cap present after an ask, the answer's loop compares with it.
for case in ("missing", "stale-fork", "present"):
    h = History()
    head = h.cap(None, "l1", 6)
    head = h.commit(head, "park\n\nBuild-review: park 1 session=l1")
    if case == "missing":
        head = h.commit(head, "round\n\nBuild-review: round 1 session=l2 source=build found=3")
    elif case == "stale-fork":
        head = h.commit(head, "cap\n\nBuild-review: cap session=l2 source=build found=4\nReplayed-After: root\n"
                              "Replayed-From: " + "d" * 40)
    else:
        head = h.cap(head, "l2", 4)
    head = h.commit(head, "taken\n\nBuild-review: park-taken item=D1 pick=A doc=docs/x.md session=current from=l2")
    head = h.cap(head, "current", 5)
    with patch.object(br.subprocess, "run", side_effect=h.run):
        n, why = h.judge(head)
    if case == "present":
        assert n == 1 and "no progress" in (why or "") and "previous=4" in why, (case, n, why)
    else:
        assert n == 1 and "preceding loop's capped count is not on the round ref" in (why or ""), (case, n, why)
print("  ok   a predecessor's cap missing or replayed at an older fork asks; present, it is the baseline")

# An older replay that is only a shared parent anchors the order: a cap forked from it still compares.
for current, expected in ((4, None), (6, "previous=6, last=6")):
    h = History()
    previous = h.cap(None, "previous", 6)
    park = h.commit(previous, "park\n\nBuild-review: park 1 session=previous")
    old = h.commit(park, "old\n\nBuild-review: round 1 session=seed source=build found=9\nReplayed-From: " + "d" * 40)
    ended = h.cap(old, "current", current)
    origin = h.commit(old, "origin\n\nBuild-review: round 1 session=other source=build found=2")
    with patch.object(br.subprocess, "run", side_effect=h.run):
        head = br.replay("memory", ended, origin)
        n, why = h.judge(head)
        assert n == 1 and (why == expected if expected is None else expected in (why or "")), (current, n, why)
print("  ok   an older replay as a shared parent leaves the comparison readable")

# One hand-over binds the baseline too: a park names the loop that parked, so a missing cap of that loop, or a cap of
# another source between, asks rather than compare an older or foreign count.
NOT_ON = "preceding loop's capped count is not on the round ref"
h = History()
head = h.commit(None, "round\n\nBuild-review: round 1 session=l0 source=build found=7")
head = h.cap(head, "l0", 6)
head = h.commit(head, "round\n\nBuild-review: round 1 session=l1 source=build found=5")
head = h.commit(head, "park\n\nBuild-review: park 1 session=l1")
head = h.cap(head, "current", 5)
with patch.object(br.subprocess, "run", side_effect=h.run):
    n, why = h.judge(head)
assert n == 1 and NOT_ON in (why or ""), (n, why)
h = History()
head = h.cap(None, "l0", 6)
head = h.commit(head, "park\n\nBuild-review: park 1 session=l0")
head = h.cap(head, "f1", 7, "finish")
head = h.commit(head, "round\n\nBuild-review: round 1 session=current source=build found=5")
head = h.cap(head, "current", 5)
with patch.object(br.subprocess, "run", side_effect=h.run):
    n, why = h.judge(head)
assert n == 1 and NOT_ON in (why or ""), (n, why)
print("  ok   one hand-over: the parking loop's cap missing, or another source's between, asks")

# A park that asked and the owner's A that took it are one hand-over: the parking loop's cap stays the baseline.
for current, expected in ((4, None), (6, "previous=6, last=6")):
    h = History()
    head = h.commit(None, "round\n\nBuild-review: round 1 session=l0 source=build found=8")
    head = h.cap(head, "l0", 6)
    head = h.commit(head, "park\n\nBuild-review: park 1 session=l0")
    head = h.commit(head, "taken\n\nBuild-review: park-taken item=D1 pick=A doc=docs/x.md session=current from=l0")
    head = h.commit(head, "round\n\nBuild-review: round 1 session=current source=build found=%d" % current)
    head = h.cap(head, "current", current)
    with patch.object(br.subprocess, "run", side_effect=h.run):
        n, why = h.judge(head)
    assert n == 1 and (why == expected if expected is None else expected in (why or "")), (current, n, why)
print("  ok   a park that asked, then its answer: one hand-over, the parking loop's count compares")

# The answer names the loop that asked. Where that loop's whole record missed this ref (its host could not push), the
# answer must not join the park before it, nor bind to the parking loop; an answer naming no loop asks too.
for taken in (" from=l1", ""):
    for current in (7, 5):
        h = History()
        head = h.cap(None, "l0", 9)
        head = h.commit(head, "park\n\nBuild-review: park 1 session=l0")
        head = h.commit(head, "taken\n\nBuild-review: park-taken item=D1 pick=A doc=docs/x.md session=current" + taken)
        head = h.commit(head, "round\n\nBuild-review: round 1 session=current source=build found=%d" % current)
        head = h.cap(head, "current", current)
        with patch.object(br.subprocess, "run", side_effect=h.run):
            n, why = h.judge(head)
        assert n == 1 and NOT_ON in (why or ""), (taken, current, n, why)
print("  ok   an answer from a loop whose record is missing, or naming none, asks")

# park_asker reads the asking session from the commit that added the item: its Ask trailer and park's Stood-By line.
log = ("Docs: build fix round findings\n\nAsk: docs/handoff/x.md#D2\nStood-By: build-review park, claude session l1\n\x01"
       "Docs: an older item\n\nAsk: docs/handoff/x.md#D1\nStood-By: build-review park, claude session l0\n\x01")
with patch.object(br, "git", return_value=log):
    assert br.park_asker("memory", "docs/handoff/x.md", "D2") == "l1"
    assert br.park_asker("memory", "docs/handoff/x.md", "D1") == "l0"
    assert br.park_asker("memory", "docs/handoff/x.md", "D3") == ""
with patch.object(br, "git", return_value="Docs: x\n\nAsk: docs/handoff/x.md#D2\nStood-By: build-review park, claude session ?\n"):
    assert br.park_asker("memory", "docs/handoff/x.md", "D2") == ""
print("  ok   park_asker reads the asking session from the item's Ask commit")

# A cap replayed late, after the hand-over that started this loop, is judged by its fork, not its append position:
# its loop is not the one that handed this loop its round, so the count does not stand in.
h = History()
head = h.commit(None, "round\n\nBuild-review: round 1 session=l0 source=build found=9")
head = h.cap(head, "l0", 9)
p1 = h.commit(head, "park\n\nBuild-review: park 1 session=l0")
away = h.cap(h.commit(p1, "round\n\nBuild-review: round 1 session=l1 source=build found=8"), "l1", 8)
head = h.commit(p1, "taken\n\nBuild-review: park-taken item=D1 pick=A doc=docs/x.md session=l2 from=l1")
head = h.commit(head, "round\n\nBuild-review: round 1 session=l2 source=build found=3")
head = h.commit(head, "taken\n\nBuild-review: park-taken item=D2 pick=A doc=docs/x.md session=current from=l2")
head = h.commit(head, "round\n\nBuild-review: round 1 session=current source=build found=4")
head = h.cap(head, "current", 4)
with patch.object(br.subprocess, "run", side_effect=h.run):
    for tip in (head, br.replay("memory", head, away)):
        n, why = h.judge(tip)
        assert n == 1 and NOT_ON in (why or ""), (n, why)
print("  ok   a cap replayed after this loop's hand-over asks, by its fork")

# A replay whose parent is itself a replay copy anchors at that copy: its writer had seen what precedes the copy.
h = History()
head = h.commit(None, "round\n\nBuild-review: round 1 session=l0 source=build found=12")
head = h.cap(head, "l0", 12)
b2 = h.commit(head, "park\n\nBuild-review: park 1 session=l0")
away = h.cap(b2, "lS", 10)
origin = h.cap(b2, "lO", 6)
with patch.object(br.subprocess, "run", side_effect=h.run):
    copy = br.replay("memory", origin, away)
    later = h.commit(copy, "round\n\nBuild-review: round 1 session=lZ source=build found=9")
    head = br.replay("memory", later, h.cap(copy, "current", 8))
    ts = br.trailers("memory", head)
    order = [t["session"] for t in br.ordered_caps(ts, br.park_start(ts))]
    assert order == ["l0", "lS", "lO", "current"], order
    n, why = h.judge(head)
assert n == 1 and why, (n, why)   # 8 against 6 is no progress; the older 10 never stands in
print("  ok   a replay forked from a replay copy keeps its writer's order")
PARKREPLAY
python3 "$T/park-replay.py" "$B/build-review" || fails=$((fails+1))
# An unreadable ref never grants a round, and an unreadable count never defaults to zero.
pkrepo capunread; WU="$T/wt-capunread"; BU=claude/laptop/2026-11-20-capunread
capped "$WU" pu1
git -C "$WU" update-ref "refs/build-review/$BU" "$(git -C "$WU" mktree < /dev/null)"
n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
out=$(CLAUDE_CODE_SESSION_ID=pu1 br park "$WU"); check "$?" "0" "a round ref holding no commit: park asks, exit 0"
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "0 1" "  no dispatch from an unreadable ref"
has "$(cat "$WU/docs/handoff/2026-11-20-capunread.md")" "the round ref does not read" "  the item names the unreadable ref"
pkrepo capcount; WU="$T/wt-capcount"; BU=claude/laptop/2026-11-20-capcount
capped "$WU" pc1; CLAUDE_CODE_SESSION_ID=pc1 br park "$WU" >/dev/null
capped "$WU" pc2
bad=$(printf 'unreadable count\n\nBuild-review: cap found=? source=build session=pc2\n' | \
  git -C "$WU" commit-tree "$(git -C "$WU" mktree < /dev/null)" -p "refs/build-review/$BU")
git -C "$WU" update-ref "refs/build-review/$BU" "$bad"
n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
CLAUDE_CODE_SESSION_ID=pc2 br park "$WU" >/dev/null
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "0 1" "  a last count that does not read asks"
has "$(cat "$WU/docs/handoff/2026-11-20-capcount.md")" "real finding counts do not read (previous=2, last=?)" "  the item names the unreadable count"
# Only explicit capped ends supply progress counts: an interrupted session's rounds stay on the shared ref.
for trial in up down; do
  pkrepo "capinterrupt-$trial"; WX="$T/wt-capinterrupt-$trial"; BX="claude/laptop/2026-11-20-capinterrupt-$trial"
  capped_count "$WX" "pi-$trial-1" 6 0; CLAUDE_CODE_SESSION_ID="pi-$trial-1" br park "$WX" >/dev/null
  if [ "$trial" = up ]; then stray=10; final=8; expected="0 1"; else stray=1; final=4; expected="1 0"; fi
  CLAUDE_CODE_SESSION_ID="pi-$trial-cut" br round "$WX" --verdicts "$(vf "$stray")" --fixed 0 --check green >/dev/null
  n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
  capped_count "$WX" "pi-$trial-2" "$final" 0
  CLAUDE_CODE_SESSION_ID="pi-$trial-2" br park "$WX" >/dev/null
  check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "$expected" \
    "  capped 6, interrupted $stray, capped $final: compare the capped ends only"
  check "$(git -C "$WX" log --format=%B "refs/build-review/$BX" | grep -c '^Build-review: cap ')" "2" \
    "  both capped ends recorded, even an ask-only park; the interrupted loop supplies none"
done
# dispatch refused the fix round, or a ship's step dispatched none: the park asks at once
pkrepo capdeny; out=$(capped "$T/wt-capdeny" pk5; PARK_RC=2 PARK_OUT="dispatch: 3 runs are busy already" CLAUDE_CODE_SESSION_ID=pk5 br park "$T/wt-capdeny")
check "$?" "0" "dispatch refused the fix round: exit 0"
has "$(cat "$T/wt-capdeny/docs/handoff/2026-11-20-capdeny.md")" "dispatch refused the fix round (exit 2: dispatch: 3 runs are busy already)" "  the D-item says why"
check "$(kind "$(printf '%s\n' "$out" | tail -1)")" "waiting" "  and the run ends on the relay's line"
has "$(cat "$T/wt-capdeny/docs/handoff/2026-11-20-capdeny.md")" "No fix round was dispatched after all: dispatch refused" "  the committed section is corrected under it, above the item"
check "$(git -C "$T/wt-capdeny" log -1 --format=%B "refs/build-review/claude/laptop/2026-11-20-capdeny" | grep -c '^Build-review: park 1')" "1" \
  "  the park stays counted: a failed dispatch still consumes one round"
pkrepo capship; out=$(capped "$T/wt-capship" pk6; PARK_OUT="dispatch: x is step S2 of ship y (plan p): next is S3 — \`wharf apply\` (the tick or the skipper) starts it, nothing is seeded here" CLAUDE_CODE_SESSION_ID=pk6 br park "$T/wt-capship")
has "$(cat "$T/wt-capship/docs/handoff/2026-11-20-capship.md")" "a ship's step, whose --next starts its successor, not a fix round" "a ship's step: --next seeds no fix round, so the park asks"
# put but not confirmed (confirm's NOT STARTED): the round may still start, so no ask, a WAITING line that ends the run
pkrepo capslow; n0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
out=$(capped "$T/wt-capslow" pk14; PARK_RC=1 PARK_OUT="dispatch: NOT STARTED — no run header in the log after 180 s" CLAUDE_CODE_SESSION_ID=pk14 br park "$T/wt-capslow")
check "$?" "0" "dispatch put the round but could not confirm it: exit 0"
check "$(grep -c 'Cap park' "$T/wt-capslow/docs/handoff/2026-11-20-capslow.md") $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - n0 ))" "0 0" "  no ask about a round that may still run"
last=$(printf '%s\n' "$out" | tail -1); has "$last" "could not confirm it started: the next step waits for a run to end" "  its line in the cap's waiting words"
check "$(kind "$last")" "waiting" "  a closing line dispatch-rc ends the run on"
pkrepo capgone; n0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
out=$(capped "$T/wt-capgone" pk16; PARK_RC=1 PARK_OUT="dispatch: NOT STARTED — no run header in L after 180 s, and its queue entry h:k is gone (dispatch --queue; queue.jsonl names why)" CLAUDE_CODE_SESSION_ID=pk16 br park "$T/wt-capgone")
check "$(grep -c 'Cap park' "$T/wt-capgone/docs/handoff/2026-11-20-capgone.md") $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - n0 ))" "1 1" \
  "  a queue entry that is gone will not run: the park asks"
# a clean end restarts the count: a later step's cap gets its own fix round
pkrepo capclean; W5="$T/wt-capclean"
capped "$W5" pk7; CLAUDE_CODE_SESSION_ID=pk7 br park "$W5" >/dev/null
CLAUDE_CODE_SESSION_ID=pk8 br round "$W5" --found 0 --fixed 0 --check green >/dev/null; CLAUDE_CODE_SESSION_ID=pk8 br end "$W5" --outcome clean >/dev/null
printf 'y = 2\n' > "$W5/c.py"; git -C "$W5" add c.py; git -C "$W5" commit -q -m "the next step"
capped "$W5" pk9; n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' ')
out=$(CLAUDE_CODE_SESSION_ID=pk9 br park "$W5"); check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 ))" "1" "after a clean end, the next step's cap gets its own fix round"
has "$out" "queued claude/laptop/2026-11-20-capclean" "  ending on dispatch's line"
# a landing's fix round that caps: its brief ends `## Fix round`, which hands that round's landing over (S11), so the
# park's section goes one level down and the round it dispatches keeps the hand-over
pkrepo capland; W6="$T/wt-capland"
printf '\n## Fix round 2026-11-20\n\nthe landing review left two\n' >> "$W6/docs/handoff/2026-11-20-capland.md"
git -C "$W6" commit -q -am "Fix round brief"
capped "$W6" pk10; CLAUDE_CODE_SESSION_ID=pk10 br park "$W6" >/dev/null
fr() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import handover; print(handover.fix_round(open(sys.argv[2]).read()))' "$B" "$1"; }
has "$(cat "$W6/docs/handoff/2026-11-20-capland.md")" "### Build fix round " "a landing's fix round: the park's section is a ### one"
check "$(fr "$W6/docs/handoff/2026-11-20-capland.md")" "True" "  so the brief still reads as a fix round, whose landing is handed over"
git -C "$W6" commit -q --allow-empty -m more; capped "$W6" pk11; CLAUDE_CODE_SESSION_ID=pk11 br park "$W6" >/dev/null
check "$(fr "$W6/docs/handoff/2026-11-20-capland.md") $(grep -c '^- \*\*D1 — Cap park' "$W6/docs/handoff/2026-11-20-capland.md")" "True 1" "  and so with the ask's item under its D-list"
# logbook #2614: a brief that ends with the owner's Open feedback heading, the fix round written above it (keel's
# stop_docs.insert), is still a fix round to both readers; a fix round's own text under a later real section is not
fbr="$T/fb-brief.md"
printf '# a step\n\n## Fix round 2026-12-14\n\nthe landing review left one\n\n## Open feedback\n\nKeep a copy.\n' > "$fbr"
check "$(fr "$fbr")" "True" "a landing's fix round above a trailing ## Open feedback: still a fix round (handover)"
printf '# a step\n\n## Build fix round 2026-12-14\n\nthe cap park\n\n## Open feedback\n\nKeep a copy.\n' > "$T/fb-park.md"
printf '# a step\n\n## Build fix round 2026-12-14\n\nthe cap park\n\n## Next step\n\nmore\n\n## Open feedback\n' > "$T/fb-next.md"
fbq=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import shipqueue as q; print(q.fix_round(open(sys.argv[2]).read()), q.fix_round(open(sys.argv[3]).read()), q.fix_round(open(sys.argv[4]).read()))' "$B" "$T/fb-park.md" "$fbr" "$T/fb-next.md" 2>&1)
check "$fbq" "True True False" "  the park's section above a trailing Open feedback is a fix round to shipqueue too; a later real section still ends it"
# a brief keel cannot read: never numbered blind (redesign's rule); the findings written, a WAITING line
pkrepo capblind; W7="$T/wt-capblind"
printf '\n- **D1 — one**\n\n  ➤ Answer:\n\n- **D1 — two**\n\n  ➤ Answer:\n' >> "$W7/docs/handoff/2026-11-20-capblind.md"
git -C "$W7" commit -q -am "a brief with D1 twice"
capped "$W7" pk12; CLAUDE_CODE_SESSION_ID=pk12 br park "$W7" >/dev/null   # the fix round, spent
git -C "$W7" commit -q --allow-empty -m more; capped "$W7" pk13; n0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
out=$(CLAUDE_CODE_SESSION_ID=pk13 br park "$W7"); check "$?" "0" "a brief keel cannot read: exit 0"
check "$(grep -c 'Cap park' "$W7/docs/handoff/2026-11-20-capblind.md") $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - n0 ))" "0 0" "  no D-item numbered blind, nothing relayed"
check "$(grep -c '^## Build fix round' "$W7/docs/handoff/2026-11-20-capblind.md")" "2" "  this loop's findings written all the same"
last=$(printf '%s\n' "$out" | tail -1); has "$last" "no item: the next step waits for" "  ending on a WAITING line in the exempt words"
check "$(kind "$last")" "waiting" "  a closing line dispatch-rc ends the run on"
has "$out" "no D-item written: docs/handoff/2026-11-20-capblind.md does not read through keel" "  why no item, said above the line"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.unrelayed_ask(sys.argv[2]))' "$B/../../regatta/hooks" "$last")" "None" \
  "  and no ask a skippered run's Stop check would block on: nothing was written to relay (round 2's verifier)"
out=$(br parked "$W7"); check "$?" "3" "parked on a brief keel cannot read with no Cap park item: exit 3, a build not stopped"
pkrepo capblind2; W8="$T/wt-capblind2"
printf '\n- **D1 — one**\n\n  ➤ Answer:\n\n- **D1 — two**\n\n  ➤ Answer:\n' >> "$W8/docs/handoff/2026-11-20-capblind2.md"
git -C "$W8" commit -q -am "a brief with D1 twice"
capped "$W8" pk15; PARK_RC=2 PARK_OUT="dispatch: 3 runs are busy already" CLAUDE_CODE_SESSION_ID=pk15 br park "$W8" >/dev/null
check "$(grep -c 'No fix round was dispatched after all' "$W8/docs/handoff/2026-11-20-capblind2.md") $(git -C "$W8" status --porcelain | wc -l | tr -d ' ')" "1 0" \
  "  a refused round under a brief keel cannot read: the note still corrects the section, committed"
has "$(cat "$T/wt-capdeny/docs/handoff/2026-11-20-capdeny.md")" "fixes the findings above only on answer A" \
  "  and says the section's order holds only on answer A (the third run's verifier)"
# a spawn's brief (council-hardstop-fix): its `.review` vouches for the seed text alone, and the spawn gate judges a
# scope queue's claim on the tip's newest brief, so the park re-judges its new text through pickup's review_brief (a
# stand-in here) and rewrites the `.review` in the same commit; a judge that will not pass sends the park to its ask
PV="$T/park-vouch"; mkdir -p "$PV"
printf '{"scopes": {"qz-sealed": {"confidential": true, "repos": ["qz-node"]}}, "repos": {}}\n' > "$PV/repos.json"
cat > "$PV/pickup" <<'PY'
import hashlib, json, os


class Stop(Exception):
    pass


def outbound_tail(name, by):
    return "\nBranch: %s\nSeeded-By: %s\n" % (name, by)


def review_brief(scope, text, extra, override=False):
    with open(os.environ["PV_CALLS"], "a") as f:
        f.write("%s|%s\n" % (scope, extra.strip().replace("\n", "|")))
    if os.environ.get("PV_LEAK"):
        raise Stop("the brief judged a leak out of %s" % scope)
    mark = "confidential:" + hashlib.sha256(scope.encode()).hexdigest()[:8]
    return json.dumps({"review": "confidential-reach S5", "origin": mark,
                       "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "scan": "clean",
                       "judge": "clean", "reason": "a stand-in", "judged_sha256": "0" * 64}, indent=1) + "\n"
PY
spawnrepo() {   # NAME: pkrepo's worktree, its brief with a seed `.review` of confidential scope qz-sealed
  pkrepo "$1"; local b="$T/wt-$1/docs/handoff/2026-11-20-$1"
  python3 - "$b.md" > "$b.review" <<'PY'
import hashlib, json, sys
print(json.dumps({"review": "confidential-reach S5", "origin": "confidential:" + hashlib.sha256(b"qz-sealed").hexdigest()[:8],
                  "sha256": hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest(), "scan": "clean", "judge": "clean",
                  "reason": "seed", "judged_sha256": "0" * 64}, indent=1))
PY
  git -C "$T/wt-$1" add docs; git -C "$T/wt-$1" commit -q -m "its review"; }
gate() {   # WORKTREE NAME: the core's verdict on the tip's newest brief, as the inside road reads it
  CLAUDE_REPOS_JSON="$PV/repos.json" python3 - "$B/../../regatta/hooks" "$1" "docs/handoff/2026-11-20-$2.review" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import common
reg, _ = common.read_registry()
sha = common._git_out(sys.argv[2], "rev-parse", "HEAD")
ok, why = common._review_verdict(sys.argv[2], sha, [sys.argv[3]], None, reg)[:2]
print("ok" if ok else why)
PY
}
spawnrepo capspawn; WS="$T/wt-capspawn"; RS="$WS/docs/handoff/2026-11-20-capspawn.review"
capped "$WS" pk20; n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' ')
out=$(CLAUDE_REPOS_JSON="$PV/repos.json" BUILD_REVIEW_PICKUP="$PV/pickup" PV_CALLS="$PV/calls" CLAUDE_CODE_SESSION_ID=pk20 br park "$WS")
check "$?" "0" "a spawn's capped loop: exit 0"
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 ))" "1" "  its fix round dispatched"
check "$(cat "$PV/calls")" "qz-sealed|Branch: claude/laptop/2026-11-20-capspawn|Seeded-By: build-review park" \
  "  the new text judged out of the scope its .review's origin names, with what leaves beside it"
check "$(gate "$WS" capspawn)" "ok" "  the tip's newest brief is the text its .review vouches for (the spawn gate's inside road)"
check "$(git -C "$WS" show --name-only --format= HEAD | sort | tr '\n' ' ')" \
  "docs/handoff/2026-11-20-capspawn.md docs/handoff/2026-11-20-capspawn.review " "  the brief and its .review in the park's one commit"
git -C "$WS" checkout -q HEAD~1 -- docs/handoff/2026-11-20-capspawn.review
git -C "$WS" commit -q -m "the seed's review back" -- docs/handoff/2026-11-20-capspawn.review
check "$(gate "$WS" capspawn | grep -c 'is not the text')" "1" "  (without the re-judge, the gate's refusal for good)"
git -C "$WS" reset -q --hard HEAD~1
spawnrepo capleak; WL="$T/wt-capleak"; RL="$WL/docs/handoff/2026-11-20-capleak.review"; rl0=$(cat "$RL")
capped "$WL" pk21; n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
out=$(PV_LEAK=1 CLAUDE_REPOS_JSON="$PV/repos.json" BUILD_REVIEW_PICKUP="$PV/pickup" PV_CALLS="$PV/calls" CLAUDE_CODE_SESSION_ID=pk21 br park "$WL")
check "$?" "0" "a spawn whose new text the judge will not pass: exit 0"
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "0 1" \
  "  no fix round the gate would refuse: the park asks instead"
has "$(cat "$WL/docs/handoff/2026-11-20-capleak.md")" "was not judged clean out of its confidential origin (Stop)" "  the item saying why"
check "$(grep -c 'qz-sealed' "$WL/docs/handoff/2026-11-20-capleak.md") $(git -C "$WL" log -1 --format=%B "refs/build-review/claude/laptop/2026-11-20-capleak" | grep -c '^Build-review: park')" "0 0" \
  "  never naming the scope; no round counted"
check "$(cat "$RL")" "$rl0" "  the seed's .review untouched"
check "$(grep -c '^qz-sealed|' "$PV/calls")" "2" "  judged once only on the ask road's text: never again after a refusal"
out=$(CLAUDE_REPOS_JSON="$PV/no-repos.json" BUILD_REVIEW_PICKUP="$PV/pickup" PV_CALLS="$PV/calls" python3 - "$B" "$WS" <<'PY'
import importlib.machinery, importlib.util, sys
from pathlib import Path
ld = importlib.machinery.SourceFileLoader("br", sys.argv[1] + "/build-review")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("br", ld)); ld.exec_module(m)
print(m.park_vouch(Path(sys.argv[2]), Path(sys.argv[2]) / "docs/handoff/2026-11-20-capspawn.md", "b")[1])
PY
)
has "$out" "a confidential origin this host's registry does not name" "a host whose registry lacks the origin's scope: a why, never a guess"
# the D-item's commit fails after the fix round's: the note is still written, alone, and the run ends on a WAITING line
pkrepo capnocommit; W9="$T/wt-capnocommit"; HK="$(git -C "$T/repo" rev-parse --absolute-git-dir)/hooks"; mkdir -p "$HK"
printf '#!/bin/sh\ngrep -q "Cap park" "$1" && exit 1\nexit 0\n' > "$HK/commit-msg"; chmod +x "$HK/commit-msg"
out=$(capped "$W9" pk17; PARK_RC=2 PARK_OUT="dispatch: 3 runs are busy already" CLAUDE_CODE_SESSION_ID=pk17 br park "$W9")
check "$?" "0" "the item's commit refused after the fix round's: exit 0"
rm -f "$HK/commit-msg"
check "$(grep -c 'No fix round was dispatched after all' "$W9/docs/handoff/2026-11-20-capnocommit.md") $(grep -c 'Cap park' "$W9/docs/handoff/2026-11-20-capnocommit.md") $(git -C "$W9" status --porcelain | wc -l | tr -d ' ')" "1 0 0" \
  "  the note committed alone, no item, nothing left uncommitted"
last=$(printf '%s\n' "$out" | tail -1); has "$out" "no D-item written: the D-item was not committed" "  saying why"
has "$last" "no item: the next step waits for" "  ending on a WAITING line in the exempt words"
check "$(kind "$last")" "waiting" "  a closing line dispatch-rc ends the run on"
# a brief /finish removed: its text read back through keel, never numbered blind (the third run's verifier)
pkrepo capgonebr; W10="$T/wt-capgonebr"
printf '\n- **D1 — one**\n\n  ➤ Answer:\n\n- **D1 — two**\n\n  ➤ Answer:\n' >> "$W10/docs/handoff/2026-11-20-capgonebr.md"
git -C "$W10" commit -q -am "a brief with D1 twice"
capped "$W10" pk18; CLAUDE_CODE_SESSION_ID=pk18 br park "$W10" >/dev/null   # the first fix round
git -C "$W10" rm -q docs/handoff/2026-11-20-capgonebr.md; git -C "$W10" commit -q -m "curated: the brief dropped"
capped "$W10" pk19; out=$(CLAUDE_CODE_SESSION_ID=pk19 br park "$W10"); check "$?" "0" "a gone brief keel cannot read: exit 0"
check "$(cat "$W10"/docs/handoff/*-capgonebr.md | grep -c 'Cap park')" "0" "  no D-item numbered blind into the brief it writes again"
has "$out" "no D-item written" "  saying why no item"
# parked: what the owner's answer to the newest Cap park item tells the run it resumes
out=$(br parked "$W5"); check "$?" "3" "parked with no Cap park item: exit 3, build as the brief says"
out=$(br parked "$PW"); check "$?" "2" "parked with the newest item open: exit 2"
case "$out" in *"a Cap park item stands"*) check "stands line" "none" "  a session's parked prints no --read stands line";; *) check none none "  a session's parked prints no --read stands line";; esac
has "$out" "D2 is unanswered" "  naming the newest item, not D1"
pans() { python3 - "$1" "$2" "$3" <<'PYA'
import sys
p, d, a = sys.argv[1], sys.argv[2], sys.argv[3]
t = open(p).read()
i = t.index("- **%s — Cap park" % d)
j = t.index("➤ Answer:", i) + len("➤ Answer:")
open(p, "w").write(t[:j] + "\n  " + a + t[j:])
PYA
git -C "$(dirname "$1")" commit -q -am "answer"; }
pans "$PBRIEF" D2 C; out=$(br parked "$PW"); check "$?" "0" "answered C: exit 0"
last=$(printf '%s\n' "$out" | tail -1); has "$last" "nothing to do: the owner stopped this branch" "  the line to end on, at once, naming no branch"
check "$(kind "$last")" "waiting" "  a closing line dispatch-rc ends the run on"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.unrelayed_ask(sys.argv[2]))' "$B/../../regatta/hooks" "$last")" "None" \
  "  and no ask the Stop check would block on"
out=$(CLAUDE_CODE_SESSION_ID=capvendorC br parked --read --vendor "$PW"); check "$?" "2" "answered C on a vendor: refused"
has "$out" "build-review: parked: a Cap park item stands" "  the Claude-only preflight marker"
pkrepo capsplit; W11="$T/wt-capsplit"; capped "$W11" pk20; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk20 br park "$W11" >/dev/null
pans "$W11/docs/handoff/2026-11-20-capsplit.md" D1 B; out=$(br parked "$W11"); check "$?" "0" "answered B: exit 0"
has "$out" "pickup seed capsplit-redo --file <brief> --beside claude/laptop/2026-11-20-capsplit" "  the split road: a seed, no code"
out=$(CLAUDE_CODE_SESSION_ID=capvendorB br parked --vendor "$W11"); check "$?" "2" "answered B on a vendor: refused"
check "$(git -C "$W11" log --format=%B refs/build-review/claude/laptop/2026-11-20-capsplit | grep -c 'park-taken.*session=capvendorB')" "0" "  no taken receipt for the refused B"
pkrepo capfix; W12="$T/wt-capfix"; capped "$W12" pk21; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk21 br park "$W12" >/dev/null
pans "$W12/docs/handoff/2026-11-20-capfix.md" D1 A; out=$(br parked --read "$W12"); check "$?" "0" "answered A: exit 0"
has "$out" "one more fix round" "  the fix round's order"
out=$(br parked --read --vendor "$W12"); check "$?" "0" "answered A on a vendor preflight: accepted"
has "$out" "Build fix round section above it" "  the section to fix"
out=$(CLAUDE_CODE_SESSION_ID=capvendorA br parked --vendor "$W12"); check "$?" "0" "answered A on a vendor build: accepted"
check "$(git -C "$W12" log --format=%B refs/build-review/claude/laptop/2026-11-20-capfix | grep -c 'park-taken.*pick=fix.*session=capvendorA')" "1" "  recorded as taken by the vendor session"
pkrepo capcond; W60="$T/wt-capcond"; capped "$W60" pk60; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk60 br park "$W60" >/dev/null
pans "$W60/docs/handoff/2026-11-20-capcond.md" D1 "A - once the notes are out"; out=$(br parked "$W60"); check "$?" "2" "answered A with a condition, unjudged: the cap park stands"
judged "$W60/docs/handoff/2026-11-20-capcond.md" D1; out=$(br parked "$W60"); check "$?" "0" "  under intake's judged line it reads A (keel-letter-condition)"
has "$out" "one more fix round" "  the fix round's order"
# An ask wrote no park trailer. After answer A, compare with that asked loop, not the older dispatched loop.
pans "$T/wt-capmore/docs/handoff/2026-11-20-capmore.md" D1 A
out=$(CLAUDE_CODE_SESSION_ID=pm3 br parked "$T/wt-capmore"); check "$?" "0" "answer A after increased findings still starts its fix round"
n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
capped_count "$T/wt-capmore" pm3 2 0; CLAUDE_CODE_SESSION_ID=pm3 br park "$T/wt-capmore" >/dev/null
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "1 0" \
  "  3 to 2 progresses against the latest capped loop, although the first loop also found 2"
has "$out" "Build fix round section above it" "  before that round, answer A points at the asked loop's section"
out=$(br parked "$T/wt-capmore"); check "$?" "0" "  after the progress round, answer A still reads"
has "$out" "newest Build fix round section, below it" "  and points the next run at the progress round's section"
# who wrote the pick (round 2's verifier): an uncommitted pick, and a builder's own commit of one, are no answer
pkrepo capself; W14="$T/wt-capself"; capped "$W14" pk23; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk23 br park "$W14" >/dev/null
python3 - "$W14/docs/handoff/2026-11-20-capself.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); j = t.index("➤ Answer:", t.index("- **D1 — Cap park")) + len("➤ Answer:")
open(p, "w").write(t[:j] + "\n  A" + t[j:])
PYA
out=$(br parked "$W14"); check "$?" "2" "parked on an uncommitted pick: exit 2"
has "$out" "uncommitted changes" "  an answer counts once it is committed"
git -C "$W14" commit -q -am "Docs: one more round" -m "Stood-By: build-review park, claude session b1"
out=$(br parked "$W14"); check "$?" "2" "parked on a builder's own commit of a pick: exit 2, never past the cap on its own word"
has "$out" "neither the owner's commit nor a skipper's relay" "  saying whose it was"
out=$(env -u CLAUDE_CODE_SESSION_ID python3 "$BR_FULL" "$B/build-review" parked "$W12" 2>&1); check "$?" "0" "parked with no session id: a read, as hit is (run-vendor's pre-flight)"
# a taken answer outlives a prepare and a restore commit of the brief (the landing review): a session's parked records
# it on the round ref the first time it reads it as the owner's; a --read (run-vendor's pre-flight) records nothing
pkrepo captaken; W17="$T/wt-captaken"; B17="claude/laptop/2026-11-20-captaken"; capped "$W17" pk30
PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk30 br park "$W17" >/dev/null
pans "$W17/docs/handoff/2026-11-20-captaken.md" D1 A
taken() { git -C "$W17" log --format=%B "refs/build-review/$B17" | grep -c '^Build-review: park-taken item=D1 pick=fix'; }
out=$(br parked --read "$W17"); check "$?" "0" "parked --read on the owner's answer: exit 0"
check "$(taken)" "0" "  a read records nothing"
# park-wake-review: the read names the line the attended session holding the answer runs, so the owner types none
BP="$(cd "$B" && pwd -P)"   # build-review prints its own resolved path
has "$out" "wake: $BP/dispatch claude/laptop/2026-11-20-captaken --repo " "  the wake line: dispatch of the branch, its repo named"
check "$(printf '%s\n' "$out" | grep '^wake: ' | sed 's/.* //')" "--person" "  ending in --person, the session's own word: the line runs as printed"
has "$out" "  run it from the session that holds the owner's answer" "  the note on a line of its own"
lacks "$out" "restamp" "  no restamp: no seed's review vouches for its brief"
printf '{}\n' > "$W17/docs/handoff/2026-11-20-captaken.review"; git -C "$W17" add docs; git -C "$W17" commit -qm "Seed: a review beside the brief"
out=$(br parked --read "$W17"); check "$?" "0" "  a branch a seed's review vouches for: still exit 0"
has "$out" "wake: python3 $BP/pickup restamp claude/laptop/2026-11-20-captaken --repo " "  its wake line restamps the appended text first"
has "$out" " && $BP/dispatch claude/laptop/2026-11-20-captaken --repo " "  then dispatches"
git -C "$W17" reset -q --hard HEAD~1
out=$(CLAUDE_CODE_SESSION_ID=pk31 br parked "$W17"); check "$?" "0" "a session's parked on the owner's answer: exit 0"
lacks "$out" "wake:" "  the run the answer resumed reads no wake line: it is that run"
check "$(taken)" "1" "  recording the taken answer on the round ref"
out=$(br parked --read "$W17"); check "$?" "0" "  a read after it: exit 0"
lacks "$out" "wake:" "  and no wake line: the answer woke its run already (round 2's verifier)"
has "$out" "was taken already, so its run has started" "  saying so"
# park-wake-fix: another host's run took the answer and pushed its record to origin only; this host's read finds it
# there, through a ref of its own it removes, and moves no ref of this host's
tk17=$(git -C "$W17" rev-parse "refs/build-review/$B17")
git init -q --bare "$T/captaken-origin.git"; git -C "$T/repo" remote add origin "$T/captaken-origin.git"
git -C "$T/repo" push -q origin "refs/build-review/$B17:refs/build-review/$B17"
git -C "$W17" update-ref -d "refs/build-review/$B17"
refs0=$(git -C "$W17" for-each-ref --format='%(refname) %(objectname)' | sort)
out=$(br parked --read "$W17"); check "$?" "0" "  a read where the taken record is on origin only: exit 0"
lacks "$out" "wake:" "  no wake line: another host's run took the answer"
has "$out" "was taken already, so its run has started" "  saying so"
check "$(git -C "$W17" for-each-ref --format='%(refname) %(objectname)' | sort)" "$refs0" "  and no ref moved, none left behind"
git -C "$T/captaken-origin.git" update-ref -d "refs/build-review/$B17"
out=$(br parked --read "$W17"); check "$?" "0" "  with no record on origin or here: exit 0"
has "$out" "wake: " "  the wake line again: nobody took it"
git -C "$T/repo" remote set-url origin "$T/captaken-gone.git"
out=$(br parked --read "$W17" 2>&1); check "$?" "0" "  origin out of reach: still exit 0, this host's read"
has "$out" "origin's round ref did not read" "  saying origin did not read"
git -C "$T/repo" remote remove origin; git -C "$W17" update-ref "refs/build-review/$B17" "$tk17"
cp "$W17/docs/handoff/2026-11-20-captaken.md" "$T/captaken.md"
git -C "$W17" reset -q --hard main; mkdir -p "$W17/docs/handoff"; cp "$T/captaken.md" "$W17/docs/handoff/2026-11-20-captaken.md"
git -C "$W17" add docs; git -C "$W17" commit -q -m "Docs: restore the dispatch brief for a stopped build" -m "Stood-By: build-review end"
out=$(br parked --read "$W17"); check "$?" "0" "after a prepare and a restore commit of the brief: the owner's A still reads, exit 0"
out=$(CLAUDE_CODE_SESSION_ID=pk32 br parked "$W17"); check "$?" "0" "  and a session's parked too"
has "$out" "one more fix round" "  the fix round's order"
check "$(taken)" "1" "  recorded once"
git -C "$W17" update-ref -d "refs/build-review/$B17"
out=$(br parked --read "$W17"); check "$?" "2" "  with no taken record the restore commit reads as an agent's pick: exit 2"
has "$out" "build-review: parked: a Cap park item stands" "  with the stands line run-vendor reads an exit 2 by (PARKED_STANDS)"
# the owner answers a Cap park item on keel serve's page (cap-answer-on-page, 2026-11-24): its options are buttons, and a
# Save from the page is committed by serve with no agent's trailer, so parked takes it with no session in the loop;
# a session's own pick, or one riding along in a Save, still reads as none
cat > "$T/serve_drive.py" <<'PYS'
import contextlib, importlib.util, io, json, re, subprocess, sys
from importlib.machinery import SourceFileLoader as L
from unittest.mock import patch
ld = L("keel", sys.argv[1]); k = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel", ld)); ld.exec_module(k)
posts, replies = json.loads(sys.argv[3]), []
class Done(Exception): pass
class Socket:
    def __init__(self, request): self.request, self.out = request, b""
    def makefile(self, *a): return io.BytesIO(self.request)
    def sendall(self, data): self.out += data
    def settimeout(self, v): pass
class Server:
    def __init__(self, address, handler): self.server_address, self.handler, self.step = ("127.0.0.1", 9), handler, 0
    def server_close(self): pass
    def handle_request(self):
        n = self.step; self.step += 1
        if n > len(posts):
            raise Done
        if n and posts[n - 1][0] == "!":   # a step between two requests, as a session or the owner would take it
            subprocess.run(posts[n - 1][1], shell=True, check=True); replies.append("ran"); return
        method, origin, body = ("GET", None, "") if n == 0 else ("POST",) + tuple(posts[n - 1])
        head = "%s /t/%s HTTP/1.0\r\nHost: 127.0.0.1:9\r\n%sContent-Length: %d\r\n\r\n" % (
            method, "" if method == "GET" else "answers", "Origin: %s\r\n" % origin if origin else "", len(body.encode()))
        sock = Socket((head + body).encode()); self.handler(sock, ("127.0.0.1", 1), self)
        h, page = sock.out.decode().split("\r\n\r\n", 1)
        if n == 0:
            card = page[page.index('id="card-D1"'):]; card = card[:card.index("</section>")]
            replies.append(" ".join(re.findall(r'<button type="button" class="opt[^"]*" data-letter="([A-Z])"', card)))
        else:
            replies.append(json.loads(page).get("message", ""))
# a session's commit at a set moment, once (the narrow round's verifier; round 4's): SDRIVE_IN_ROAD runs right after
# the road's first read of HEAD, SDRIVE_AFTER_ROAD between the road's verdict and the write, SDRIVE_IN_COMMIT right
# after serve_commit's own read of HEAD, before it commits
import os
hooks = {k_: os.environ.get("SDRIVE_" + k_) for k_ in ("IN_ROAD", "AFTER_ROAD", "IN_COMMIT")}
real_git, real_road, real_commit, inside = k.git, k.serve_commit_road, k.serve_commit, [None]
def fire(key):
    cmd = hooks.get(key); hooks[key] = None
    if cmd:
        subprocess.run(cmd, shell=True, check=True)
def git(top, *args, **kw):
    r = real_git(top, *args, **kw)
    if inside[0] and (args[0] == "show" or args[:2] == ("rev-parse", "HEAD")):
        fire(inside[0])
    return r
def within(key, fn):
    def run(*a, **kw):
        inside[0] = key
        try:
            return fn(*a, **kw)
        finally:
            inside[0] = None
    return run
def road(*a, **kw):
    r = within("IN_ROAD", real_road)(*a, **kw)
    fire("AFTER_ROAD")
    return r
with patch("http.server.HTTPServer", Server), patch("secrets.token_urlsafe", return_value="t"), \
     patch.object(k, "register_serve", return_value=None), patch.object(k, "handover_lint"), \
     patch.object(k, "git", git), patch.object(k, "serve_commit_road", road), \
     patch.object(k, "serve_commit", within("IN_COMMIT", real_commit)), \
     patch.object(k, "record_open"), patch.object(k, "record_touch"), contextlib.redirect_stdout(io.StringIO()):
    try:
        k.serve(sys.argv[2], once=False)   # every scripted request answered, then Done ends it
    except Done:
        pass
print("\n".join(replies))
PYS
sdrive() { python3 "$T/serve_drive.py" "$B/../../keel/bin/keel" "$@" 2>&1; }   # DOC POSTS: a GET, then each [origin, body] or ["!", shell]
pkrepo capserve; WS="$T/wt-capserve"; capped "$WS" pk40; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk40 br park "$WS" >/dev/null
SB="$WS/docs/handoff/2026-11-20-capserve.md"; ORI="http://127.0.0.1:9"
out=$(sdrive "$SB" "[[\"$ORI\", \"{\\\"items\\\":{\\\"D1\\\":\\\"B\\\"}}\"]]")
check "$(printf '%s\n' "$out" | head -1)" "A B C" "keel serve draws a Cap park item's options as buttons (no Recommended line, an empty box)"
has "$out" "; committed " "  a Save of B from the page is committed by serve"
check "$(git -C "$WS" status --porcelain)" "" "  nothing left for a session to commit"
body=$(git -C "$WS" log -1 --format=%B); has "$body" "Taken-By: keel serve" "  its commit names the tool"
check "$(printf '%s\n' "$body" | python3 -c 'import importlib.util, sys; from importlib.machinery import SourceFileLoader as L; ld = L("k", sys.argv[1]); k = importlib.util.module_from_spec(importlib.util.spec_from_loader("k", ld)); ld.exec_module(k); print(k.owners_commit(sys.stdin.read()))' "$B/../../keel/bin/keel")" "True" "  and carries no agent's trailer: keel's owners_commit reads it as the owner's"
out=$(br parked --read "$WS"); check "$?" "0" "parked --read takes the page's B, no session in the loop"
has "$out" "split and redo" "  as the split road"
# an agent's own pick in the box, uncommitted: the owner's Save of a note beside it commits nothing, and the session's
# commit of it, under its trailer, reads as no pick
pkrepo capserve2; WS2="$T/wt-capserve2"; capped "$WS2" pk41; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk41 br park "$WS2" >/dev/null
SB2="$WS2/docs/handoff/2026-11-20-capserve2.md"
python3 - "$SB2" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); j = t.index("➤ Answer:", t.index("- **D1 — Cap park")) + len("➤ Answer:")
open(p, "w").write(t[:j] + " A" + t[j:])
PYA
out=$(sdrive "$SB2" "[[\"$ORI\", \"{\\\"items\\\":{},\\\"feedback\\\":\\\"looks fine\\\"}\"]]")
has "$out" "not committed: the doc had uncommitted changes" "a Save beside an agent's uncommitted pick: written, never committed as the owner's"
git -C "$WS2" commit -q -am "Docs: the take-in" -m "Co-Authored-By: Claude Opus 5.5"
out=$(br parked --read "$WS2"); check "$?" "2" "  the session's commit of it: parked reads no pick"
has "$out" "neither the owner's commit nor a skipper's relay" "  saying whose it was"
# a POST with no Origin is no page's (a script's): written as before, never committed
pkrepo capserve3; WS3="$T/wt-capserve3"; capped "$WS3" pk42; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk42 br park "$WS3" >/dev/null
out=$(sdrive "$WS3/docs/handoff/2026-11-20-capserve3.md" "[[null, \"{\\\"items\\\":{\\\"D1\\\":\\\"A\\\"}}\"]]")
has "$out" "not committed: the Save came from no page" "a Save with no Origin: not committed"
check "$(git -C "$WS3" status --porcelain | wc -l | tr -d ' ')" "1" "  but written, as before"
git -C "$WS3" checkout -q -- docs
out=$(CLAUDE_UNATTENDED=1 sdrive "$WS3/docs/handoff/2026-11-20-capserve3.md" "[[\"$ORI\", \"{\\\"items\\\":{\\\"D1\\\":\\\"A\\\"}}\"]]")
has "$out" "not committed: an unattended run's serve commits no Save" "an unattended run's serve: written, never committed as the owner's"
# with an origin (round 1's verifier): pushed only as the one commit past origin's branch; never over commits origin
# lacks, never where origin holds commits this checkout lacks
git -C "$WS3" checkout -q -- docs; SV="$T/sv"; git init -q "$SV"; cp "$WS3/docs/handoff/2026-11-20-capserve3.md" "$SV/doc.md"
git -C "$SV" add doc.md; git -C "$SV" commit -q -m seed; git -C "$SV" checkout -q -b claude/x/2026-11-24-sv
git clone -q --bare "$SV" "$T/sv.git"; git -C "$SV" remote add origin "$T/sv.git"; git -C "$SV" fetch -q origin
SVD="{\\\"items\\\":{\\\"D1\\\":\\\"A\\\"}}"
out=$(sdrive "$SV/doc.md" "[[\"$ORI\", \"$SVD\"]]"); has "$out" "(pushed)" "a Save one commit past origin's branch: pushed"
check "$(git -C "$T/sv.git" rev-parse claude/x/2026-11-24-sv)" "$(git -C "$SV" rev-parse HEAD)" "  origin holds the owner's commit"
git -C "$SV" commit -q --allow-empty -m "a session's unpushed checkpoint"
python3 - "$SV/doc.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); open(p, "w").write(t.replace("➤ Answer: A", "➤ Answer:"))
PYA
git -C "$SV" commit -q -am "the box emptied"
out=$(sdrive "$SV/doc.md" "[[\"$ORI\", \"$SVD\"]]"); has "$out" "not pushed: the branch holds commits origin lacks" "  over a session's unpushed commits: committed, not pushed"
check "$(git -C "$T/sv.git" rev-parse claude/x/2026-11-24-sv)" "$(git -C "$SV" rev-parse HEAD~3)" "    origin's branch untouched"
git clone -q "$T/sv.git" "$T/sv2"; git -C "$T/sv2" checkout -q claude/x/2026-11-24-sv; git -C "$T/sv2" commit -q --allow-empty -m "another host's round"
git -C "$T/sv2" push -q origin claude/x/2026-11-24-sv
git -C "$SV" reset -q --hard HEAD~1
out=$(sdrive "$SV/doc.md" "[[\"$ORI\", \"$SVD\"]]"); has "$out" "not committed: origin's claude/x/2026-11-24-sv holds commits this checkout lacks" "  origin ahead: written, never committed where it would strand"
# round 2's review: an origin that does not answer names git's reason; --keep's next Save carries the one left
# uncommitted, the owner's own; a branch off claude/* is refused, as --plumb refuses it
git -C "$SV" fetch -q origin; git -C "$SV" reset -q --hard origin/claude/x/2026-11-24-sv
git -C "$SV" remote set-url origin "$T/sv-gone.git"
SVF1="{\\\"items\\\":{},\\\"feedback\\\":\\\"first\\\"}"; SVF2="{\\\"items\\\":{},\\\"feedback\\\":\\\"looks fine\\\"}"
out=$(sdrive "$SV/doc.md" "[[\"$ORI\", \"$SVF1\"], [\"!\", \"git -C $SV remote set-url origin $T/sv.git\"], [\"$ORI\", \"$SVF2\"]]")
has "$out" "not committed: origin did not answer (fatal:" "an origin that does not answer: not committed, git's own reason named"
has "$out" "(pushed)" "  and --keep's next Save, once origin answers, commits and pushes it"
check "$(git -C "$SV" status --porcelain)" "" "  both Saves in that one commit"
check "$(git -C "$T/sv.git" rev-parse claude/x/2026-11-24-sv)" "$(git -C "$SV" rev-parse HEAD)" "    which origin holds"
git -C "$SV" checkout -q -b topic
out=$(sdrive "$SV/doc.md" "[[\"$ORI\", \"{\\\"items\\\":{\\\"D1\\\":\\\"C\\\"}}\"]]")
has "$out" "not committed: topic is no claude/* branch" "a branch off claude/*: written, never committed"
# the narrow round's verifier: a session's commit of the doc while the road reads, or between its verdict and the
# write, is never reverted by a Save under the owner's name, nor by --keep's next one; round 4's: nor one landing after
# serve_commit's own read of HEAD, which its compare-and-swap refuses rather than committing over it
SESS="-m session -m 'Co-Authored-By: Claude Opus 5.5'"
for when in IN_ROAD AFTER_ROAD IN_COMMIT; do
  pkrepo "capr-$when"; WR="$T/wt-capr-$when"; DR="$WR/docs/handoff/2026-11-20-capr-$when.md"
  capped "$WR" "pk-$when"; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID="pk-$when" br park "$WR" >/dev/null
  out=$(export "SDRIVE_$when=printf 'A session line.\n' >> $DR && git -C $WR commit -qa $SESS"
        sdrive "$DR" "[[\"$ORI\", \"{\\\"items\\\":{\\\"D1\\\":\\\"B\\\"}}\"]]")
  has "$out" "; not committed: " "a session's commit $when: the Save is written, not committed"
  check "$(git -C "$WR" log -1 --format=%s)" "session" "  HEAD is still the session's commit"
  if [ "$when" = AFTER_ROAD ]; then
    git -C "$WR" checkout -q -- docs
    out=$(export "SDRIVE_AFTER_ROAD=printf 'A second line.\n' >> $DR && git -C $WR commit -qa $SESS"
          sdrive "$DR" "[[\"$ORI\", \"{\\\"items\\\":{\\\"D1\\\":\\\"B\\\"}}\"], [\"$ORI\", \"{\\\"items\\\":{},\\\"feedback\\\":\\\"first\\\"}\"]]")
    has "$out" "not committed: the doc had uncommitted changes" "  --keep's next Save after a moved refusal: not committed either"
    check "$(git -C "$WR" log -1 --format=%s)" "session" "    HEAD is still the session's commit"
    has "$(git -C "$WR" show HEAD:docs/handoff/2026-11-20-capr-$when.md)" "A second line." "    which keeps its line"
  fi
  if [ "$when" = IN_COMMIT ]; then
    # round 5's reviewer: a session's commit that leaves the doc alone passes serve's file check and meets only the
    # compare-and-swap, which refuses rather than committing over it
    git -C "$WR" checkout -q -- docs
    out=$(export "SDRIVE_IN_COMMIT=printf 'y = 2\n' >> $WR/a.py && git -C $WR commit -q $SESS -- a.py"
          sdrive "$DR" "[[\"$ORI\", \"{\\\"items\\\":{\\\"D1\\\":\\\"B\\\"}}\"]]")
    has "$out" "not committed: the branch moved while the Save was committed" "  a session's commit of another file meanwhile: the compare-and-swap refuses"
    check "$(git -C "$WR" log -1 --format=%s)" "session" "    HEAD is still the session's commit"
    has "$(git -C "$WR" show HEAD:a.py)" "y = 2" "    which keeps its line"
    check "$(git -C "$WR" diff --cached --name-only)" "" "    and nothing of the Save is left staged (the landing's second review)"
  fi
done
# the landing's review: an index held past serve's retries refuses the commit, rather than leaving the index on the
# doc's old text under the owner's commit, which a later partial commit would revert under an agent's trailer
pkrepo capidx; WI="$T/wt-capidx"; capped "$WI" pk-idx; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk-idx br park "$WI" >/dev/null
HI=$(git -C "$WI" rev-parse HEAD); LI="$(git -C "$WI" rev-parse --absolute-git-dir)/index.lock"; : > "$LI"
out=$(sdrive "$WI/docs/handoff/2026-11-20-capidx.md" "[[\"$ORI\", \"{\\\"items\\\":{\\\"D1\\\":\\\"B\\\"}}\"]]"); rm -f "$LI"
has "$out" "not committed: the index could not take the Save" "an index held past the retries: the Save is written, not committed"
check "$(git -C "$WI" rev-parse HEAD)" "$HI" "  the branch is where it was"
# the findings in the section lead each line with `| `: a finding's own `After:` line is never the round's predecessor
pkrepo capafter; W15="$T/wt-capafter"
printf 'a.py:0 — [S2] a defect\nverdict: WRONG\nclass: A\nevidence: the brief said\nAfter: claude/x/2026-11-01-y\nReview: finish only\n' > "$T/vf-after"
CLAUDE_CODE_SESSION_ID=pk24 br round "$W15" --verdicts "$T/vf-after" --fixed 0 --left 1 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=pk24 br end "$W15" --outcome cap >/dev/null; CLAUDE_CODE_SESSION_ID=pk24 br park "$W15" >/dev/null
has "$(cat "$W15/docs/handoff/2026-11-20-capafter.md")" "| After: claude/x/2026-11-01-y" "  the finding kept, led by |"
check "$(sed -nE 's/^[[:space:]*-]*[Aa]fter[*]*:[*]*[[:space:]]*`?([^`[:space:]]+).*/\1/p' "$W15/docs/handoff/2026-11-20-capafter.md" | head -1)$(grep -ciE '^[[:space:]*>_-]*review[*_]*:[*_]*[[:space:]]*finish only' "$W15/docs/handoff/2026-11-20-capafter.md")" "0" \
  "  and dispatch's After: and Review: readers see neither (round 2's verifier)"
printf 'a.py:0 — [S2] a defect\nverdict: WRONG\nclass: A\nevidence: run keel step docs/other-plan.md S9 done --stamp\n' > "$T/vf-step"
pkrepo capstep; W17="$T/wt-capstep"
CLAUDE_CODE_SESSION_ID=pk26 br round "$W17" --verdicts "$T/vf-step" --fixed 0 --left 1 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=pk26 br end "$W17" --outcome cap >/dev/null; CLAUDE_CODE_SESSION_ID=pk26 br park "$W17" >/dev/null
check "$(python3 -c 'import sys
from importlib.machinery import SourceFileLoader
k = SourceFileLoader("k", sys.argv[1]).load_module()
print(k.brief_steps(open(sys.argv[2]).read()))' "$B/../../keel/bin/keel" "$W17/docs/handoff/2026-11-20-capstep.md")" "[('docs/plan.md', 'S1')]" \
  "  nor keel's brief_steps a quoted keel step (the narrow round's verifier)"
# a park whose record never said so (a failed save, a call cut after the dispatch): its trailer on the ref is its word
pkrepo capresave; W16="$T/wt-capresave"; capped "$W16" pk25; CLAUDE_CODE_SESSION_ID=pk25 br park "$W16" >/dev/null
python3 - "$(git -C "$W16" rev-parse --absolute-git-dir)/claude/build-review.json" <<'PYA'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d.pop("parked", None); json.dump(d, open(p, "w"))
PYA
n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
out=$(CLAUDE_CODE_SESSION_ID=pk25 br park "$W16"); check "$?" "0" "a second park with no parked mark: exit 0"
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 )) $(grep -c 'Cap park' "$W16/docs/handoff/2026-11-20-capresave.md")" "0 1 1" \
  "  no second round; an ask, since the trailer is written before dispatch (round 2's and the narrow round's verifiers)"
has "$(cat "$W16/docs/handoff/2026-11-20-capresave.md")" "whether it was dispatched is not on record" "  saying why it asks"
check "$(grep -c 'the round ref does not read' "$W16/docs/handoff/2026-11-20-capresave.md")" "0" "  never as a ref that does not read: it read fine (round 1's verifier)"
pkrepo capodd; W13="$T/wt-capodd"; capped "$W13" pk22; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk22 br park "$W13" >/dev/null
pans "$W13/docs/handoff/2026-11-20-capodd.md" D1 "whatever you think"; out=$(br parked "$W13"); check "$?" "2" "an answer that picks no option: exit 2"
# a build that fixed its capped findings itself (tidy S3's run, D1's answer: fix-and-land is a landing's) still parks:
# the fix is unreviewed, so its fix round reviews it, and the run ends on dispatch's line, never left for a person
pkrepo capfixed; W18="$T/wt-capfixed"; capped "$W18" pk27
printf 'x = 2\n' > "$W18/a.py"; git -C "$W18" commit -q -am "fix the capped round's finding"
n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' ')
out=$(CLAUDE_CODE_SESSION_ID=pk27 br park "$W18"); check "$?" "0" "a capped build that fixed its findings after the cap: park exit 0"
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 ))" "1" "  its fix round dispatched, which reviews the fix"
check "$(printf '%s\n' "$out" | tail -1)" "⏳ THIS SESSION IS WAITING FOR SOMETHING — queued claude/laptop/2026-11-20-capfixed (normal); the next step waits for a run to end; the skipper finishes it" \
  "  the run ends on the line dispatch gave it (its hand-off), never idle"
# stands: a Cap park item read from the branch's refs where no worktree of it is (helm's ask resume, D1-A)
out=$(br stands "$T/repo" "$PB"); check "$?" "0" "stands: a Cap park item in the branch's newest brief, from the main checkout"
has "$out" "a Cap park item stands in docs/handoff/2026-11-20-capdemo.md on $PB" "  naming the brief"
out=$(br stands "$T/repo" claude/laptop/2026-11-20-capfix); check "$?" "0" "  an answered one stands too (parked's exit 0 is no 3)"
# --vendor (dispatch's arm question): an answer A parked --vendor accepts is none, so its fix round keeps a vendor draw;
# B and C stand, a judged conditional A is none (vendor-preflight-loop's landing review: the pre-flight's A road kept)
out=$(br stands --vendor "$T/repo" claude/laptop/2026-11-20-capfix); check "$?" "3" "stands --vendor: a validated A is no question (3)"
out=$(br stands --vendor "$T/repo" claude/laptop/2026-11-20-capsplit); check "$?" "0" "  answered B still stands for a vendor"
out=$(br stands --vendor "$T/repo" claude/laptop/2026-11-20-capcond); check "$?" "3" "  a conditional A under intake's judged line reads A, as parked's: none"
out=$(br stands --vendor "$T/repo" "$PB"); check "$?" "0" "  the brief's newest item, answered C, still stands"
out=$(br stands "$T/repo" claude/laptop/2026-11-20-capclean); check "$?" "3" "stands: a parked fix round with no item, no hit: exit 3, the draw as before"
out=$(br stands "$T/repo" claude/laptop/2026-11-20-capblind); check "$?" "3" "  a brief keel cannot read, no Cap park title in it: 3"
out=$(br stands "$T/repo" claude/laptop/2026-11-20-nosuch); check "$?" "3" "  a branch this repo lacks: 3"
out=$(br stands "$T/nowhere" "$PB"); check "$?" "2" "stands outside a checkout: 2"
# origin out of reach: this host's copy may predate the park, so none found is no answer (2, no coin), never 3
git -C "$T/repo" remote add origin "$T/gone-origin.git"
out=$(br stands "$T/repo" claude/laptop/2026-11-20-capclean); check "$?" "2" "stands with origin out of reach and no item here: 2, never none (round 1's verifier)"
has "$out" "this host's copy may be older" "  saying why"
out=$(br stands "$T/repo" "$PB"); check "$?" "0" "  an item this host's copy holds still stands: 0"
# the park's count must reach origin before its round goes to the fleet: a refused push asks instead (round 1's verifier)
pkrepo capnopush; W19="$T/wt-capnopush"; capped "$W19" pk28; n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' ')
out=$(CLAUDE_CODE_SESSION_ID=pk28 br park "$W19"); check "$?" "0" "a park whose count did not reach origin: exit 0"
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 ))" "0" "  no fix round dispatched: another host would count none and dispatch again"
has "$(cat "$W19/docs/handoff/2026-11-20-capnopush.md")" "not pushed to origin" "  the D-item says why"
git -C "$T/repo" remote remove origin
# origin answers with an older tip (a park whose end push failed): this host's own branch is read too (the landing review)
git init -q --bare "$T/older-origin.git"
git -C "$T/repo" push -q "$T/older-origin.git" "refs/heads/claude/laptop/2026-11-20-capclean:refs/heads/$PB"
git -C "$T/repo" remote add origin "$T/older-origin.git"
out=$(br stands "$T/repo" "$PB"); check "$?" "0" "stands with origin behind this host's parked branch: 0, never none (the landing review)"
check "$(git -C "$T/repo" for-each-ref --format=x "refs/remotes/origin/$PB" refs/build-review-stands | wc -l | tr -d ' ')" "0" \
  "  and it leaves no origin/<branch> nor scratch ref behind (--refmap=)"
git -C "$T/repo" remote remove origin
out=$(br stands "$T/repo" "bad..name"); check "$?" "2" "  and a name no branch can have: 2"
unset BUILD_REVIEW_DISPATCH BUILD_REVIEW_ASK
echo "== who takes a trip: D11-B's land and split (docs/rabbit-holes-2026-11-02.md S8)"
# the defaults: the split road, a second trip on A or B, the flat road on; the ratio 2.0 (no code moves here, so B never
# fires but where a case makes it)
rm -f "$(cfg_own wharf-runs/diverge-road)" "$(cfg_own wharf-runs/diverge-ratio)"
export CLAUDE_CODE_SESSION_ID=s8
DM="$(cfg_own wharf-runs/diverge-mode)"; printf 'arm\n' > "$DM"
# a worktree whose brief builds S1 of a Course doc (the doc a split goes in), both committed
# every name here is s8-<name>: earlier sections make wt-s1, wt-<name> of their own (the round-1 check's collision)
s8wt() { local w; w=$(nwt "s8-$1"); mkdir -p "$w/docs/handoff"
  printf '# %s (design, 2026-11-26)\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 1 steps done\n\n## Action plan\n\n- **S1 — build it** — the thing · session `sr-worker` | project `repo` · status: not started\n\n## Open feedback\n' "$1" > "$w/docs/plan.md"
  printf 'Task: Build S1 of docs/plan.md\nSteps: S1 of docs/plan.md\n%s' "${2:-}" > "$w/docs/handoff/2026-11-03-s8-$1.md"
  git -C "$w" add docs; git -C "$w" commit -q -m "plan and brief"; printf '%s' "$w"; }
# a verifier's report: N confirmed S2 blocks, then the extra block given
vfx() { f=$(vf "$1"); printf '%s' "$2" >> "$f"; printf '%s' "$f"; }

echo "-- a first trip continues one more cap by itself"
W8=$(s8wt land); R8=$(rec "$W8")
rnd s8 "$W8" 9 >/dev/null; rnd s8 "$W8" 8 >/dev/null
out=$(rnd s8 "$W8" 7); check "$?" "0" "the step's first trip (rule A at round 3) with no open S1: exit 0, the loop goes on"
has "$out" "the step's first trip: continued by D11-B's rule" "  saying the rule continued it"
has "$out" "round 3 of 8 recorded" "  with one more cap after round 3: 8 rounds in all"
check "$(git -C "$W8" log -2 --format=%B "$(rref "$W8")" | grep '^Build-review:' | cut -d' ' -f2 | tr '\n' ' ')" "continue round " \
  "  the armed round, then the rule's continue on the round ref"
has "$(git -C "$W8" log -2 --format=%B "$(rref "$W8")" | grep '^Build-review: round')" "armed=A road=continue" "  the round's trailer names its road"
has "$(rtrl "$W8")" "by=rule hit=" "  the continue is the rule's, bound to its hit"
has "$(rtrl "$W8")" "cap=5 window=24/3" "  carrying the cap it grants and the trip loop's found (9+8+7 over 3)"
check "$(js "$R8" 'd["grants"], d["since_round"], d["continued_by"], d["rounds"][2]["diverge"]["road"], d["rounds"][2]["diverge"]["trips"]')" \
  "(1, 3, 'rule', 'continue', 1)" "  the record: one more cap, from round 3, by the rule; the round's road and trip count"
out=$(br answer "$W8"); check "$?" "3" "  no Redesign? question stands"
out=$(br hit "$W8"); check "$?" "3" "  nor any open hit"
out=$(br gate "$W8" --session s8); check "$?" "1" "  gate: the loop is open, so no launch yet (as before)"

echo "-- a second trip lands and splits"
rnd s8 "$W8" 7 >/dev/null; rnd s8 "$W8" 6 >/dev/null
out=$(rnd s8 "$W8" 6); check "$?" "6" "rule A again at the continue's round 3: the step's second trip, exit 6"
check "$(printf '%s\n' "$out" | head -1)" "build-review: round 6 recorded (round 3 of the count, counted from the continue at $(js "$R8" 'd["continue_trailer"][:9]')); land and split" \
  "  saying land and split, counted from the rule's continue"
has "$out" "trips since the step's last clean end: 2; the road: split" "  the evidence names the trips and the road"
has "$out" "build-review split $W8" "  and what to run next"
out=$(rnd s8 "$W8" 1); check "$?" "6" "  one more round: refused while the hit stands, exit 6 (its split owed, never exit 5's Redesign?)"
out=$(br answer "$W8" 2>&1); check "$?" "6" "  answer on the split-road hit: exit 6, no question, the split owed (never exit 4's redesign)"
has "$out" "is on the split road" "    saying so"
out=$(br gate "$W8" --session s8); check "$?" "1" "  gate refuses"
out=$(CLAUDE_CODE_SESSION_ID=s8 br end "$W8" --outcome land-split); check "$?" "2" "  a land-split end before the split is written: refused"
has "$out" "build-review split $W8 writes it first" "    naming the split it owes"
out=$(CLAUDE_CODE_SESSION_ID=s8 br end "$W8" --outcome clean); check "$?" "2" "  a clean end: refused"
h0=$(git -C "$W8" rev-parse HEAD)
out=$(CLAUDE_CODE_SESSION_ID=s8 "$B/build-review" split "$W8" 2>"$T/s8.err"); check "$?:$out" "0:S2 docs/plan.md" "split: S2 written in the brief's Course doc"
check "$(git -C "$W8" rev-parse HEAD^) $(git -C "$W8" log -1 --format=%s)" "$h0 Docs: split S1's open findings into S2 (D11-B)" "  one commit on the work branch"
has "$(git -C "$W8" log -1 --format=%B)" "Stood-By: build-review split, claude session s8" "  under an agent trailer, never the owner's"
check "$(git -C "$W8" show --name-only --format= HEAD)" "docs/plan.md" "  the doc alone"
has "$(cat "$W8/docs/plan.md")" "- **S2 — the rest of S1, split at its review loop's trip** —" "  the new step after the Action plan's last"
has "$(cat "$W8/docs/plan.md")" "· session \`sr-worker\` | project \`repo\` · after: S1 · status: not started" "  built as S1 is, after it"
has "$(cat "$W8/docs/plan.md")" "## Split from S1 into S2 (" "  and its section"
has "$(cat "$W8/docs/plan.md")" "a.py:0 — [S2] a defect" "  holding the round's real findings"
check "$(python3 - "$W8/docs/plan.md" <<'PYK'
import sys, re
t = open(sys.argv[1]).read()
print(t.index("## Split from") < t.index("## Open feedback"), re.search(r"action plan: \d+ of 2 steps", t) is not None)
PYK
)" "True True" "  before Open feedback, the Status line stamped (2 steps)"
out=$(CLAUDE_CODE_SESSION_ID=s8 "$B/build-review" split "$W8" 2>/dev/null); check "$?:$out:$(git -C "$W8" log -1 --format=%s)" \
  "0:S2 docs/plan.md:Docs: split S1's open findings into S2 (D11-B)" "  a second split of the hit: the same step printed, no new commit"
out=$(CLAUDE_CODE_SESSION_ID=s8 br end "$W8" --outcome land-split); check "$?" "0" "end --outcome land-split"
has "$out" "ended land-split" "  saying so"
has "$(rtrl "$W8")" "Build-review: split session=s8 hit=" "  a split trailer on the round ref"
has "$(rtrl "$W8")" "step=S2 doc=docs/plan.md" "  naming the step and the doc"
check "$(js "$R8" 'd["outcome"], d["split"]["step"], d["split"]["from"], d["coverage"]["covered"]')" "('land-split', 'S2', ['S1'], False)" \
  "  the record: ended land-split, its split, not covered"
out=$(br gate "$W8" --session s8); check "$?" "0" "  gate: the hand-over's launch passes (the stop lifted by the split)"
out=$(CLAUDE_CODE_SESSION_ID=fin br covers "$W8"); check "$?" "1" "  covers: no, /finish reviews the landing"
has "$out" "ended land-split" "    saying why"
out=$(br carried "$W8"); check "$?" "0" "carried: the split ends the branch's step"
has "$out" "split: S2 of docs/plan.md" "  naming the step and the doc"
has "$out" "a.py:0 — [S2] a defect" "  and printing the carried findings"
out=$(rnd fin "$W8" 1 --phase finish); has "$out" "round 1 of 5 recorded" "a landing round after the split: the count starts afresh"
check "$(js "$(dirname "$R8")/build-review-finish.json" 'd["phase"], len(d["rounds"]), d["rounds"][0].get("diverge")')" "('finish', 1, None)" "  in the finish's own record, no hit"

echo "-- a landing's own loop that lands and splits names the trip round's fixes in its PR body (the landing review)"
WF8=$(s8wt finsplit)
rnd f8 "$WF8" 9 --phase finish >/dev/null; rnd f8 "$WF8" 8 --phase finish >/dev/null
out=$(rnd f8 "$WF8" 7 --phase finish); check "$?" "0" "the landing's first trip: continued by the rule"
rnd f8 "$WF8" 7 --phase finish >/dev/null; rnd f8 "$WF8" 6 --phase finish >/dev/null
out=$(rnd f8 "$WF8" 6 --phase finish); check "$?" "6" "  its second trip: land and split, exit 6"
out=$(CLAUDE_CODE_SESSION_ID=f8 "$B/build-review" split "$WF8" --phase finish 2>/dev/null); check "$?:$out" "0:S2 docs/plan.md" "  split --phase finish writes S2"
has "$(cat "$WF8/docs/plan.md")" "fixed 6, left 0, in the part that lands; this landing lands those fixes unreviewed, named in its pull request's body" \
  "  its section says the fixes land unreviewed, never that a later review reads them"
out=$(CLAUDE_CODE_SESSION_ID=f8 br end "$WF8" --phase finish --outcome land-split); check "$?" "0" "  end --phase finish --outcome land-split"
has "$out" "**Fixed unreviewed at the split**" "  printing the PR body's block"
has "$out" "the trip round fixed 6 real finding(s), read by no later review; S2 of docs/plan.md" "  naming the count and the step"
has "$out" "- a.py:0 — [S2] a defect" "  and each finding's head"
check "$(js "$(frec "$WF8")" '"Fixed unreviewed at the split" in d["pr_block"]')" "True" "  kept on the finish record"

echo "-- a build's unwritten split is the owner's, never a landing takeover (S8's fix round, 2026-12-01, B)"
WK8=$(s8wt takeover)
for n in 9 8 7 7 6; do rnd k8 "$WK8" "$n" >/dev/null; done
out=$(rnd k8 "$WK8" 6); check "$?" "6" "a build's second trip: exit 6, and its run dies before split"
trip8=$(git -C "$WK8" rev-parse "$(rref "$WK8")")
out=$(rnd fk "$WK8" 2 --phase finish); check "$?" "5" "  the landing's round 1: exit 5, the owner's Redesign?"
has "$out" "no takeover of the build's unwritten split" "    saying why it asks"
has "$out" "build-review redesign $WK8 --phase finish" "    naming the owner's road with its phase"
lacks "$out" "--outcome land-split" "    no instruction to end land-split"
check "$([ -f "$(frec "$WK8")" ] && echo yes)" "" "    the refused round creates no finish record"
# The finish skill fixes and commits before recording the round: B must still ask after that move.
printf 'fixed = 1\n' > "$WK8/a.py"; git -C "$WK8" add a.py; git -C "$WK8" commit -qm "the landing's fix before its round"
out=$(rnd fk "$WK8" 2 --phase finish); check "$?" "5" "  after a landing fix: still exit 5, never the unreachable split road"
h0=$(git -C "$WK8" rev-parse HEAD)
out=$(CLAUDE_CODE_SESSION_ID=fk br split "$WK8" --phase finish); check "$?" "2" "  split --phase finish with no own round: refused"
has "$out" "no recorded round in this session's finish loop" "    saying why"
out=$(CLAUDE_CODE_SESSION_ID=fk br end "$WK8" --phase finish --outcome land-split); check "$?" "2" "  end land-split with no own round: refused"
has "$out" "Redesign?" "    naming the owner's road"
lacks "$out" "loop stays open" "    no takeover end keeps an empty landing loop open"
check "$(git -C "$WK8" rev-parse HEAD) $(git -C "$WK8" rev-parse "$(rref "$WK8")")" "$h0 $trip8" \
  "    no split commit on the branch or round ref"
check "$(grep -c 'Split from' "$WK8/docs/plan.md")" "0" "    no split step left in the Course doc"
out=$(CLAUDE_CODE_SESSION_ID=fk br redesign "$WK8" --phase finish); check "$?" "0" "  the landing writes the owner's Redesign? item"
out=$(CLAUDE_CODE_SESSION_ID=fk br end "$WK8" --phase finish --outcome diverging --why 'D1 redesign'); check "$?" "0" \
  "    and ends diverging through the ordinary owner road"
check "$(js "$(frec "$WK8")" 'd["outcome"], len(d["rounds"])')" "('diverging', 0)" "    the finish record has ended, no round dropped"
out=$(br gate "$WK8" --session fk); check "$?" "1" "    gate holds for the owner's answer"

echo "-- a land-split end refused for its log is ended by a retry (the landing review's round 2, 2026-11-30)"
WL8=$(s8wt logfail)
for n in 9 8 7 7 6; do rnd l8 "$WL8" "$n" >/dev/null; done
out=$(rnd l8 "$WL8" 6); check "$?" "6" "a build's second trip: exit 6"
CLAUDE_CODE_SESSION_ID=l8 "$B/build-review" split "$WL8" >/dev/null 2>&1
mkdir -p "$T/ro8"; chmod 555 "$T/ro8"
out=$(BUILD_REVIEW_LOG="$T/ro8/sub/build-review.jsonl" CLAUDE_CODE_SESSION_ID=l8 br end "$WL8" --outcome land-split); check "$?" "2" "  the log will not write: not ended"
chmod 755 "$T/ro8"
n_split=$(git -C "$WL8" log --format=%B "$(rref "$WL8")" | grep -c '^Build-review: split')
out=$(CLAUDE_CODE_SESSION_ID=l8 br end "$WL8" --outcome land-split); check "$?" "0" "  the retry ends it land-split"
check "$(git -C "$WL8" log --format=%B "$(rref "$WL8")" | grep -c '^Build-review: split')" "$n_split" "    on the split trailer already written, never a second"
check "$(js "$(rec "$WL8")" 'd["outcome"], d["split"]["step"]')" "('land-split', 'S2')" "    the record ended land-split"
out=$(CLAUDE_CODE_SESSION_ID=q8other br end "$WL8" --outcome land-split); check "$?" "2" "  another session's land-split with no hit: refused"

echo "-- a split that refuses falls to the owner's Redesign?, and the owner's answer is read (S8's landing review)"
# a brief naming no Course doc: split refuses, redesign moves the hit to the owner's road on the round ref
WN8=$(nwt s8-noc); mkdir -p "$WN8/docs/handoff"
printf 'Task: Land the thing\n' > "$WN8/docs/handoff/2026-11-03-s8-noc.md"
git -C "$WN8" add docs; git -C "$WN8" commit -q -m "brief"
rnd n8 "$WN8" 9 >/dev/null; rnd n8 "$WN8" 8 >/dev/null; rnd n8 "$WN8" 7 >/dev/null
rnd n8 "$WN8" 7 >/dev/null; rnd n8 "$WN8" 6 >/dev/null
out=$(rnd n8 "$WN8" 6); check "$?" "6" "a second trip on a brief with no Course doc: exit 6"
out=$(CLAUDE_CODE_SESSION_ID=n8 "$B/build-review" split "$WN8" 2>&1); check "$?" "2" "  split refuses"
has "$out" "the brief names no Course doc" "    naming why"
out=$(CLAUDE_CODE_SESSION_ID=n8 "$B/build-review" redesign "$WN8" 2>/dev/null); check "$?:$out" "0:D1 docs/handoff/2026-11-03-s8-noc.md" "  redesign writes D1 in the brief"
has "$(git -C "$WN8" log -2 --format=%B "$(rref "$WN8")" | grep '^Build-review:')" "road hit=" "  after a road trailer on the round ref"
has "$(git -C "$WN8" log -2 --format=%B "$(rref "$WN8")" | grep '^Build-review: road')" "road=ask" "    moving the hit to the owner's road"
out=$(CLAUDE_CODE_SESSION_ID=n8 br end "$WN8" --outcome diverging --why "D1 redesign"); check "$?" "0" "  end diverging"
out=$(br answer "$WN8" 2>&1); check "$?" "2" "  answer before the owner's word: refused (the question stands), never exit 6"
out=$(rnd n8 "$WN8" 1); check "$?" "5" "  a round meanwhile: exit 5, the owner's Redesign?, never exit 6"
python3 - "$WN8/docs/handoff/2026-11-03-s8-noc.md" <<'PYA'
import sys
p = sys.argv[1]; t = open(p).read(); i = t.index("- **D1"); j = t.index("➤ Answer:", i) + len("➤ Answer:")
open(p, "w").write(t[:j] + "\n  B" + t[j:])
PYA
git -C "$WN8" commit -q -am "answer B"
out=$(REGATTA_UNATTENDED=dispatch br answer "$WN8" docs/handoff/2026-11-03-s8-noc.md D1); check "$?" "0" "  the owner's B: answer acts, a continue"
has "$out" "continue recorded" "    the continue written"

echo "-- split reads the Task line's steps as doc_of reads its doc (S8's landing review)"
WT8=$(s8wt task); printf 'Task: Run S1 of docs/plan.md\n' > "$WT8/docs/handoff/2026-11-03-s8-task.md"; git -C "$WT8" commit -q -am "a Task line alone"
for n in 9 8 7 7 6; do rnd t8 "$WT8" "$n" >/dev/null; done
out=$(rnd t8 "$WT8" 6); check "$?" "6" "a second trip on a brief whose only step is its Task: Run S1 of: exit 6"
out=$(CLAUDE_CODE_SESSION_ID=t8 "$B/build-review" split "$WT8" 2>/dev/null); check "$?:$out" "0:S2 docs/plan.md" "  split writes S2 from it"

echo "-- a split another host committed ends land-split here (S8's landing review)"
python3 - "$(rec "$WT8")" <<'PYA'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d.pop("split", None); json.dump(d, open(p, "w"))
PYA
out=$(CLAUDE_CODE_SESSION_ID=t8 br end "$WT8" --outcome land-split); check "$?" "0" "no split on this host's record, its section committed at HEAD: end land-split"
has "$(rtrl "$WT8")" "step=S2 doc=docs/plan.md" "  the split trailer read from the section's heading"

echo "-- compare counts a landing's own land-split (S8's landing review)"
C8="$T/cmp8"; mkdir -p "$C8"
python3 - "$C8" <<'PY2'
import json, sys
with open(sys.argv[1] + "/build-review.jsonl", "w") as f:
    for d in ({"project": "p", "branch": "ls", "session": "s", "started": 1, "ended": 100, "outcome": "clean", "rounds": [{"found": 0}]},
              {"project": "p", "branch": "ls", "session": "f", "started": 2, "ended": 200, "outcome": "land-split",
               "phase": "finish", "rounds": [{"found": 3}]}):
        f.write(json.dumps(d) + "\n")
PY2
has "$(BUILD_REVIEW_LOG="$C8/build-review.jsonl" "$B/build-review" compare 2>&1)" "0 loop(s) ended diverging, 1 land-split" "the text form counts the finish loop's land-split"

echo "-- a split another host committed in a landing's loop keeps its PR block (S8's landing review, round 2)"
WF9=$(s8wt finsplit2)
for n in 9 8 7 7 6; do rnd f9 "$WF9" "$n" --phase finish >/dev/null; done
out=$(rnd f9 "$WF9" 6 --phase finish); check "$?" "6" "a landing's second trip: exit 6"
CLAUDE_CODE_SESSION_ID=f9 "$B/build-review" split "$WF9" --phase finish >/dev/null 2>&1
python3 - "$(frec "$WF9")" <<'PYA'
import json, sys
p = sys.argv[1]; d = json.load(open(p)); d.pop("split", None); json.dump(d, open(p, "w"))
PYA
out=$(CLAUDE_CODE_SESSION_ID=f9 br end "$WF9" --phase finish --outcome land-split); check "$?" "0" "  no record of the split here: ended land-split from its section"
has "$out" "**Fixed unreviewed at the split**" "  still printing the PR body's block"
has "$out" "the trip round fixed 6 real finding(s)" "  with the section's own count"
has "$out" "- a.py:0 — [S2] a defect" "  and its findings' heads"

echo "-- a landing's land-split refuses a move made after its trip round (S8's landing review, round 2's review)"
WM8=$(s8wt finmove)
for n in 9 8 7 7 6; do rnd m8 "$WM8" "$n" --phase finish >/dev/null; done
out=$(rnd m8 "$WM8" 6 --phase finish); check "$?" "6" "a landing's second trip: exit 6"
out=$(CLAUDE_CODE_SESSION_ID=m8 "$B/build-review" split "$WM8" --phase finish 2>/dev/null); check "$?:$out" "0:S2 docs/plan.md" "  split writes S2"
printf 'late = 1\n' > "$WM8/late.py"; git -C "$WM8" add late.py; git -C "$WM8" commit -qm "a fix after the trip round"
out=$(CLAUDE_CODE_SESSION_ID=m8 br end "$WM8" --phase finish --outcome land-split 2>&1); check "$?" "2" "  a commit after the trip round: end land-split refused"
has "$out" "the branch moved late.py since the trip round at" "    naming the move no review read"
git -C "$WM8" reset -q --hard HEAD~1; printf 'late = 2\n' > "$WM8/late.py"
out=$(CLAUDE_CODE_SESSION_ID=m8 br end "$WM8" --phase finish --outcome land-split 2>&1); check "$?" "2" "  an uncommitted file after it: refused too"
rm -f "$WM8/late.py"
out=$(CLAUDE_CODE_SESSION_ID=m8 br end "$WM8" --phase finish --outcome land-split); check "$?" "0" "  only the split's doc moved: ended land-split"

echo "-- a landing's split refuses before it writes when end would refuse (the landing review's round 1, 2026-11-30)"
WP8=$(s8wt finpre)
for n in 9 8 7 7 6; do rnd p8 "$WP8" "$n" --phase finish >/dev/null; done
out=$(rnd p8 "$WP8" 6 --phase finish); check "$?" "6" "a landing's second trip: exit 6"
printf 'late = 1\n' > "$WP8/late.py"; git -C "$WP8" add late.py; git -C "$WP8" commit -qm "a fix after the trip round"
h0=$(git -C "$WP8" rev-parse HEAD)
out=$(CLAUDE_CODE_SESSION_ID=p8 "$B/build-review" split "$WP8" --phase finish 2>&1); check "$?" "2" "  split --phase finish after a later move: refused"
has "$out" "the branch moved late.py since the trip round at" "    naming the move end would refuse"
check "$(git -C "$WP8" rev-parse HEAD)" "$h0" "  nothing committed: no S2 left behind for the owner's road"
check "$(grep -c 'Split from' "$WP8/docs/plan.md")" "0" "  and the doc holds no split section"

echo "-- a split-road trip on a red check is the owner's (the landing review's round 1)"
WR8=$(s8wt red)
for n in 9 8 7 7 6; do rnd r8 "$WR8" "$n" >/dev/null; done
out=$(rnd r8 "$WR8" 6 --check red); check "$?" "5" "the step's second trip with its check red: exit 5, never a split"
has "$out" "the trip round's check is red, and a split lands only what passes" "  saying why"

echo "-- a refused round's own S1 is the owner's, never dropped by the build's split (the landing review's round 1)"
WS8=$(s8wt owns1)
for n in 9 8 7 7 6; do rnd s1b "$WS8" "$n" >/dev/null; done
out=$(rnd s1b "$WS8" 6); check "$?" "6" "a build's second trip: exit 6, its split not written"
out=$(CLAUDE_CODE_SESSION_ID=s1b br end "$WS8" --outcome cap); check "$?" "2" "  a cap end meanwhile: refused"
has "$out" "its split is owed: build-review split $WS8" "    naming the split it owes, never the owner's road"
VS1="$T/cv-s1-$RANDOM"; printf 'a.py:3 — [S1] the landing found a real hole\nverdict: WRONG\nevidence: traced, x=1 gives a crash\n' > "$VS1"
out=$(CLAUDE_CODE_SESSION_ID=fs1 br round "$WS8" --phase finish --verdicts "$VS1" --fixed 0 --check green); check "$?" "5" "  a landing round whose own report holds an S1: exit 5, no split"
has "$out" "this round's own report holds an open severity-1 finding" "    saying so"
has "$out" "build-review redesign $WS8 --phase finish" "    and naming the owner's road"
out=$(CLAUDE_CODE_SESSION_ID=fs1 br round "$WS8" --phase finish --verdicts "$(vf 1)" --fixed 1 --check green); check "$?" "5" "  an S2 report also takes the owner's road: no takeover"

echo "-- standing_split binds a clean's steps to its doc; rule F's empty split names F (the landing review's round 1)"
cat > "$T/s8unit.py" <<'PYU'
import sys, importlib.util
from importlib.machinery import SourceFileLoader
path = sys.argv[1]
sys.argv = [path]
loader = SourceFileLoader("br_unit", path)
spec = importlib.util.spec_from_loader("br_unit", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)
sp = {"kind": "split", "from": "S1", "doc": "docs/a.md"}
def stands(clean):
    return m.standing_split([sp, dict(clean, kind="clean", source="build")]) is not None
print(stands({"steps": "S1", "doc": "docs/a.md"}), stands({"steps": "S1", "doc": "docs/b.md"}), stands({"steps": "S1"}))
land = lambda t: m.standing_split([sp, dict(t, kind="land")]) is not None
print(land({"by": "park", "steps": "S1", "doc": "docs/a.md"}), land({"by": "park", "steps": "S2", "doc": "docs/a.md"}), land({"by": "park"}),
      land({"session": "x"}))
print(m.empty_split_line({"rules": ["F"], "found": [2, 0]}))
print(m.empty_split_line({"rules": ["B"]}))
PYU
out=$(python3 "$T/s8unit.py" "$B/build-review")
check "$(printf '%s\n' "$out" | sed -n 1p)" "True False False" "a clean of the split's own doc keeps it; another doc's S1, or no doc, ends it"
check "$(printf '%s\n' "$out" | sed -n 2p)" "True False False False" "  a cap park's land is judged as a build clean (its step and doc); an owner's land as is ends it"
has "$(printf '%s\n' "$out" | sed -n 3p)" "rule F fired, the loop after the first trip did not fall (real findings per round of the count: 2, 0)" "  an F split with no findings in its trip round names F"
check "$(printf '%s\n' "$out" | sed -n 4p)" "None confirmed: the trip is rule B's, the diff's growth alone." "  a B split keeps its line"


echo "-- a landing's split that would land a gated fix unreviewed is the owner's (S8's landing review, round 2)"
WG8=$(s8wt fingate); mkdir -p "$WG8/gated"; printf 'g = 1\n' > "$WG8/gated/g.py"; git -C "$WG8" add gated; git -C "$WG8" commit -qm "a gated file"
mkdir -p "$T/repo/.claude"; [ -e "$T/repo/.claude/workflow.json" ] && cp "$T/repo/.claude/workflow.json" "$T/wf-saved.json"
printf '{"autofinish_exclude": ["gated/"]}\n' > "$T/repo/.claude/workflow.json"
for n in 9 8 7 7 6; do rnd g8 "$WG8" "$n" --phase finish >/dev/null; done
out=$(rnd g8 "$WG8" 6 --phase finish); check "$?" "5" "a landing's second trip with a gated path moved: exit 5, never a split"
has "$out" "a gated fix this landing would land unreviewed (gated/g.py)" "  saying why"
if [ -e "$T/wf-saved.json" ]; then mv "$T/wf-saved.json" "$T/repo/.claude/workflow.json"; else rm -f "$T/repo/.claude/workflow.json"; fi

echo "-- a fix round of the split's own step keeps the carried findings standing (S8's landing review, round 2)"
WC8=$(s8wt keep)
for n in 9 8 7 7 6; do rnd k8 "$WC8" "$n" >/dev/null; done
rnd k8 "$WC8" 6 >/dev/null; CLAUDE_CODE_SESSION_ID=k8 "$B/build-review" split "$WC8" >/dev/null 2>&1
CLAUDE_CODE_SESSION_ID=k8 br end "$WC8" --outcome land-split >/dev/null
has "$(rtrl "$WC8")" "from=S1" "the split trailer names the step it came from"
rnd k9 "$WC8" 0 >/dev/null; out=$(CLAUDE_CODE_SESSION_ID=k9 br end "$WC8" --outcome clean); check "$?" "0" "  a fix round's build loop of S1 ends clean"
has "$(rtrl "$WC8")" "steps=S1" "  its clean trailer names its brief's steps"
out=$(br carried "$WC8"); check "$?" "0" "  carried: the split still stands for the re-landing"
printf 'Task: Build S3 of docs/plan.md\nSteps: S3 of docs/plan.md\n' > "$WC8/docs/handoff/2026-11-03-s8-keep.md"; git -C "$WC8" commit -qam "the next step"
rnd k10 "$WC8" 0 >/dev/null; CLAUDE_CODE_SESSION_ID=k10 br end "$WC8" --outcome clean >/dev/null
out=$(br carried "$WC8"); check "$?" "3" "  a clean end of another step's build ends it"

echo "-- the split's heads are each block's head, a blank line in a block included (S8's landing review, round 2)"
check "$(python3 - "$B/build-review" <<'PYA'
import sys
from importlib.machinery import SourceFileLoader
sys.argv = [sys.argv[1]]
m = SourceFileLoader("br_heads", sys.argv[0]).load_module()
print(m.fixed_heads("x.py:1 — [S2] the claim\nverdict: WRONG\nevidence: ran it, failed\n\nfix: do z\n\ny.py:2 — [S2] two\nverdict: WRONG\nevidence: seen\n"))
PYA
)" "['x.py:1 — [S2] the claim', 'y.py:2 — [S2] two']" "fixed_heads: no fix: line read as a head"

echo "-- the landing's verifier reads the carried findings as the split step's: CARRIED, never an S1"
cv() { f="$T/cv-$RANDOM"; printf '%s' "$1" > "$f"; printf '%s' "$f"; }
CV=$(cv 'a.py:0 — [S2] a defect
verdict: CARRIED
evidence: the split carried it to S2

b.py:1 — [S1] a crash
verdict: CARRIED
evidence: traced, x=1 crashes

c.py:2 — [S2] a new defect
verdict: WRONG
evidence: traced, y=2 gives 3
')
out=$(CLAUDE_CODE_SESSION_ID=fin br round "$W8" --phase finish --verdicts "$CV" --fixed 2 --check green)
check "$(js "$(dirname "$R8")/build-review-finish.json" 'd["rounds"][-1]["found"], d["rounds"][-1]["carried"], d["rounds"][-1]["raised"]')" "(2, 1, 3)" \
  "  while a split stands: the S2 carried, the S1 and the new one counted"
check "$(js "$(dirname "$R8")/build-review-finish.json" '"b.py:1 — [S1] a crash\nverdict: WRONG" in d["rounds"][-1]["findings"], "a.py:0 — [S2] a defect\nverdict: CARRIED" in d["rounds"][-1]["findings"]')" \
  "(True, True)" "  the S1 kept as WRONG for every later reader, the carried S2 as written"
CVN=$(cv 'b.py:1 — [S1] a crash
verdict: CARRIED
evidence: n/a (carried to S2)
')
out=$(CLAUDE_CODE_SESSION_ID=fin br round "$W8" --phase finish --verdicts "$CVN" --fixed 0 --check green 2>&1)
check "$(js "$(dirname "$R8")/build-review-finish.json" 'd["rounds"][-1].get("open_s1"), "verdict: UNVERIFIABLE" in d["rounds"][-1]["findings"]')" "(1, True)" \
  "  a CARRIED S1 with no evidence reads UNVERIFIABLE: an open S1, never dropped from every count (the landing review)"
check "$(br picks "$CV" "$W8" | sort | tr '\n' '|')" "fix b.py:1 — [S1] a crash|fix c.py:2 — [S2] a new defect|" "  picks reads it so: the carried S2 is no fix"
W8N=$(nwt s8-nosplit)
out=$(rnd ns "$W8N" 1); out=$(CLAUDE_CODE_SESSION_ID=ns br round "$W8N" --verdicts "$CV" --fixed 3 --check green)
check "$(js "$(rec "$W8N")" 'd["rounds"][-1]["found"], d["rounds"][-1].get("carried")')" "(3, None)" "  with no split standing every CARRIED reads WRONG"
out=$(br carried "$W8N"); check "$?" "3" "  and carried says none"

echo "-- D11's exceptions are the owner's: a Redesign? item, exit 5"
WS1=$(s8wt s1)
rnd e1 "$WS1" 9 >/dev/null; rnd e1 "$WS1" 8 >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=e1 br round "$WS1" --verdicts "$(vfx 6 'x.py:9 — [S1] a crash
verdict: WRONG
evidence: traced, x=0 divides by zero
')" --fixed 7 --check green); check "$?" "5" "a first trip with an open S1: exit 5, never a continue"
has "$out" "the owner's: an open severity-1 finding (D11's exception)" "  saying why"
has "$out" "build-review redesign $WS1" "  naming the Redesign? road"
out=$(CLAUDE_CODE_SESSION_ID=e1 "$B/build-review" split "$WS1" 2>&1); check "$?" "2" "  split refuses a hit the owner's"
has "$out" "the open hit's road is ask" "    saying so"
WRV=$(s8wt rev)
rnd e2 "$WRV" 9 >/dev/null; rnd e2 "$WRV" 8 >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=e2 br round "$WRV" --verdicts "$(vfx 6 'y.py:3 — [S2] two roads
verdict: WRONG
evidence: traced, both callers disagree
fix: A) keep the old file; B) delete it
➤ Recommended: A
Reversible: no
')" --fixed 7 --check green); check "$?" "5" "a first trip with a Reversible: no choice: exit 5"
has "$out" "a Reversible: no choice" "  saying why"
WRQ=$(s8wt revquote)
rnd e2q "$WRQ" 9 >/dev/null; rnd e2q "$WRQ" 8 >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=e2q br round "$WRQ" --verdicts "$(vfx 6 'y.py:3 — [S2] the template is read back wrong
verdict: WRONG
evidence: traced, redesign writes "Reversible: no" before the Answer box and the reader drops it
fix: read the box after the mark
')" --fixed 7 --check green); check "$?" "0" "a Reversible: no the evidence only quotes is no choice: the rule continues (the landing review)"
has "$out" "continued by D11-B's rule" "  saying so"
WLV=$(s8wt live 'Live: these files run from the main checkout of every session
')
rnd e3 "$WLV" 9 >/dev/null; rnd e3 "$WLV" 8 >/dev/null
out=$(rnd e3 "$WLV" 7); check "$?" "5" "a first trip on a brief with a Live: line: exit 5"
has "$out" "a live system (the brief's Live: line)" "  saying why"
printf 'ask\n' > "$(cfg_own wharf-runs/diverge-road)"
WAK=$(s8wt ask)
rnd e4 "$WAK" 9 >/dev/null; rnd e4 "$WAK" 8 >/dev/null
out=$(rnd e4 "$WAK" 7); check "$?" "5" "diverge-road ask: every trip is the owner's (D1-A), a first one too"
has "$out" "wharf-runs/diverge-road ask" "  saying so"
rm -f "$(cfg_own wharf-runs/diverge-road)"

echo "-- the flat road: the loop after the first trip did not fall"
printf '2\n' > "$(cfg_own wharf-runs/build-review-rounds)"
WF8=$(s8wt flat)
rnd f1 "$WF8" 9 >/dev/null; rnd f1 "$WF8" 8 >/dev/null
out=$(rnd f2 "$WF8" 7); check "$?" "0" "a second session's first round is the count's round 3: the first trip, continued"
has "$(rtrl "$WF8")" "cap=2 window=15/2" "  the trip loop: the last cap's rounds of the count (8, 7)"
out=$(rnd f2 "$WF8" 8); check "$?" "0" "  the loop after, round 1: no rule yet"
out=$(rnd f2 "$WF8" 7); check "$?" "6" "  its round 2, the cap the continue granted: 7.5 a round against 7.5 — flat, exit 6"
has "$out" "rule F — the loop after the first trip's continue found 8, 7 real over its 2 round(s), 7.5 a round, no fewer than the trip's loop's 7.5 (15/2)" \
  "  rule F's evidence"
has "$(rtrl "$WF8")" "armed=F road=split" "  armed on the round ref, the split's road"
WF9=$(s8wt fell)
rnd g1 "$WF9" 9 >/dev/null; rnd g1 "$WF9" 8 >/dev/null; rnd g2 "$WF9" 7 >/dev/null
rnd g2 "$WF9" 6 >/dev/null
out=$(rnd g2 "$WF9" 5); check "$?" "0" "a loop after that fell (6, 5 against 8, 7): no split"
has "$out" "the cap" "  the cap is the loop's end, as before"
printf 'off\n' > "$(cfg_own wharf-runs/diverge-flat)"
WF10=$(s8wt flatoff)
rnd h1 "$WF10" 9 >/dev/null; rnd h1 "$WF10" 8 >/dev/null; rnd h2 "$WF10" 7 >/dev/null; rnd h2 "$WF10" 8 >/dev/null
out=$(rnd h2 "$WF10" 7); check "$?" "0" "diverge-flat off: the same flat loop runs to its cap"
rm -f "$(cfg_own wharf-runs/diverge-flat)"
# a trip loop that found nothing cannot fall (S4's landing review: its sweep's one false stop of 0 after 0)
WZ=$(s8wt zero)
python3 -c 'print("\n".join("x%d = %d" % (i, i) for i in range(10)))' > "$WZ/x.py"; git -C "$WZ" add x.py; git -C "$WZ" commit -q -m code
CLAUDE_CODE_SESSION_ID=z1 br round "$WZ" --found 0 --fixed 0 --check red >/dev/null
python3 -c 'print("\n".join("y%d = %d" % (i, i) for i in range(300)))' > "$WZ/y.py"; git -C "$WZ" add y.py; git -C "$WZ" commit -q -m more
out=$(CLAUDE_CODE_SESSION_ID=z1 br round "$WZ" --found 0 --fixed 0 --check red); check "$?" "0" "rule B on a red round whose loop found nothing: the first trip, continued"
has "$(rtrl "$WZ")" "cap=2 window=0/2" "  its trip loop found 0 in 2 rounds"
rnd z1 "$WZ" 1 >/dev/null
out=$(rnd z1 "$WZ" 1); check "$?" "0" "  the loop after found 1, 1, not clean: no split, as nothing could fall"
case "$(rtrl "$WZ")" in *armed=*) echo "  FAIL a flat road on a zero trip loop armed"; fails=$((fails+1));; *) echo "  ok     no armed= in its trailer";; esac
printf '5\n' > "$(cfg_own wharf-runs/build-review-rounds)"

echo "-- diverge-second: the rules a later trip counts on"
printf 'B\n' > "$(cfg_own wharf-runs/diverge-second)"
WSB=$(s8wt second)
for f in 9 8 7 7 6; do rnd sb "$WSB" "$f" >/dev/null; done
out=$(rnd sb "$WSB" 6); check "$?" "0" "diverge-second B: a later trip by rule A is logged only, exit 0"
case "$(rtrl "$WSB")" in *armed=*) echo "  FAIL an uncounted hit wrote armed="; fails=$((fails+1));; *) echo "  ok     and writes no armed= in its trailer";; esac
check "$(js "$(rec "$WSB")" 'd["rounds"][-1]["diverge"]["mode"]')" "shadow" "  recorded as a shadow hit is"
rm -f "$(cfg_own wharf-runs/diverge-second)"

echo "-- a clean round with a hit passes: rule B on a round that found nothing"
WCB=$(s8wt cleanb)
python3 -c 'print("\n".join("x%d = %d" % (i, i) for i in range(10)))' > "$WCB/x.py"; git -C "$WCB" add x.py; git -C "$WCB" commit -q -m code
rnd cb "$WCB" 1 >/dev/null
python3 -c 'print("\n".join("y%d = %d" % (i, i) for i in range(300)))' > "$WCB/y.py"; git -C "$WCB" add y.py; git -C "$WCB" commit -q -m more
out=$(CLAUDE_CODE_SESSION_ID=cb br round "$WCB" --found 0 --fixed 0 --check green); check "$?" "0" "rule B (10 to 310 lines) on a clean round: exit 0"
has "$out" "nothing found and the check green: end it (--outcome clean)" "  told to end clean"
check "$(js "$(rec "$WCB")" 'd["rounds"][-1]["diverge"]["rules"], d["rounds"][-1]["diverge"]["mode"]')" "(['B'], 'shadow')" "  the hit logged only"
out=$(CLAUDE_CODE_SESSION_ID=cb br end "$WCB" --outcome clean); check "$?" "0" "  and the clean end is taken"
out=$(CLAUDE_CODE_SESSION_ID=cb br end "$W8N" --outcome land-split); check "$?" "2" "end land-split with no hit: refused"
echo "-- S8's round-1 review: each confirmed finding a case"
out=$(br cap "$W8"); check "$out" "8" "cap after the rule's continue: the loop's own cap, the grant included (run-vendor and the prompt bound by it)"
WRN=$(s8wt revnorec)
rnd e5 "$WRN" 9 >/dev/null; rnd e5 "$WRN" 8 >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=e5 br round "$WRN" --verdicts "$(vfx 6 'y.py:3 — [S2] two roads
verdict: WRONG
evidence: traced, both callers disagree
fix: A) keep the old file; B) delete it
Reversible: no
')" --fixed 7 --check green); check "$?" "5" "a Reversible: no choice with no Recommended line: the owner's, exit 5"
has "$out" "a Reversible: no choice" "  saying why"
WNT=$(s8wt notag)
rnd e6 "$WNT" 9 >/dev/null; rnd e6 "$WNT" 8 >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=e6 br round "$WNT" --verdicts "$(vfx 6 'x.py:9 — a crash
verdict: WRONG
evidence: traced, x=0 divides by zero
')" --fixed 7 --check green); check "$?" "5" "a confirmed finding with no severity tag: an open S1 for D11, exit 5"
WTR=$(nwt s8-tornreceipt)
RTR="$(git -C "$WTR" rev-parse --absolute-git-dir)/claude"; mkdir -p "$RTR"; printf '{torn' > "$RTR/landing-ready.json"
rnd e7 "$WTR" 9 >/dev/null; rnd e7 "$WTR" 8 >/dev/null
out=$(rnd e7 "$WTR" 7); check "$?" "5" "no brief and a torn preparation receipt: the owner's, exit 5, never a traceback's 1"
has "$out" "the brief does not read (the preparation receipt does not read)" "  saying why: the receipt's own refusal, caught"
cat > "$T/s8fix.py" <<'PY'
import os, subprocess, sys, tempfile
from importlib.machinery import SourceFileLoader
br = SourceFileLoader("br_s8fix", sys.argv[1]).load_module()
T = tempfile.mkdtemp(dir=sys.argv[2])
subprocess.run(["git", "-C", T, "init", "-q"], check=True, timeout=30)
tree = subprocess.run(["git", "-C", T, "mktree"], input="", capture_output=True, text=True, check=True, timeout=30).stdout.strip()
def c(parent, msg):
    return subprocess.run(["git", "-C", T, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", msg],
                          capture_output=True, text=True, check=True, timeout=30).stdout.strip()
r1 = c(None, "r1\n\nBuild-review: round 1 found=5 fixed=5 left=0 check=green added=10 source=build session=a armed=A road=continue")
k1 = c(r1, "k\n\nBuild-review: continue session=a by=rule hit=%s cap=3 window=5/1" % r1)
x2 = c(k1, "r2\n\nBuild-review: round 2 found=6 fixed=0 left=6 check=green added=10 source=build session=a armed=A road=split")
xs = c(x2, "split\n\nBuild-review: split session=a hit=%s step=S9 doc=docs/x.md" % x2)
y2 = c(k1, "r2y\n\nBuild-review: round 2 found=7 fixed=0 left=7 check=green added=10 source=build session=b armed=A road=ask")
ts = br.trailers(T, br.replay(T, y2, xs))
print("replay:", [t["kind"] for t in ts][-1], bool(br.armed_round_sha(ts)), bool(br.standing_split(ts)))
pk = [{"kind": "round", "sha": "1"}, {"kind": "park", "sha": "2"}, {"kind": "round", "sha": "3", "armed": "A"},
      {"kind": "continue", "sha": "4", "by": "rule"}, {"kind": "round", "sha": "5"}]
own = pk[:4] + [{"kind": "continue", "sha": "4"}, {"kind": "round", "sha": "5"}]
print("park:", sum(1 for t in pk[br.park_start(pk):] if t["kind"] == "park"), sum(1 for t in own[br.park_start(own):] if t["kind"] == "park"))
doc = """# d (design, 2026-11-26)

## Action plan

- **S7 — build it** — the thing · session `worker` | project `repo` · status: not started
- **S8 — later** — by hand · human (a sitting) · status: done 2026-11-26 x

  - not met: R2 — the second half is open

## Open feedback
"""
k = br.keel()
steps = k.keel_parse(doc.split("\n"))["steps"]
new = br.split_text(doc, steps, ["S7"], "S9", "claude/x/2026-11-26-t", "a" * 40, {"diverge": {}, "findings": ""}, "docs/d.md")
got = {s["id"]: (s["kind"], [x["id"] for x in s["not_met"]]) for s in k.keel_parse(new.split("\n"))["steps"]}
print("split:", got["S8"][1], got["S9"])
PY
check "$(python3 "$T/s8fix.py" "$B/build-review" "$T" 2>/dev/null | tr '\n' '|')" \
  "replay: replayed True False|park: 1 0|split: ['R2'] ('session', [])|" \
  "an unpushed split replays as no restart (origin's hit stands); the rule's continue keeps the park budget, an answer's resets it; the split's step after the last step's body, built as the split step"
echo "-- S8's round-2 review: finish clean keeps carried split, open_s1 blocks pre_clean, split/replay/trip edge cases"
WCS=$(s8wt r2carry)
rnd cs "$WCS" 9 >/dev/null; rnd cs "$WCS" 8 >/dev/null; rnd cs "$WCS" 7 >/dev/null
rnd cs "$WCS" 7 >/dev/null; rnd cs "$WCS" 6 >/dev/null; rnd cs "$WCS" 6 >/dev/null
CLAUDE_CODE_SESSION_ID=cs "$B/build-review" split "$WCS" >/dev/null 2>&1
out=$(CLAUDE_CODE_SESSION_ID=cs br end "$WCS" --outcome land-split); check "$?" "0" "land-split build ready for /finish"
mkdir -p "$T/log"
python3 - "$T/log/review-gate.jsonl" "$(git -C "$WCS" rev-parse HEAD)" <<'PY2'
import json, sys, time
with open(sys.argv[1], "a") as f:
    f.write(json.dumps({"phase": "finish", "project": "repo", "branch": "claude/laptop/2026-11-03-s8-r2carry", "head": sys.argv[2],
                        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - 60))}) + "\n")
PY2
out=$(CLAUDE_CODE_SESSION_ID=cs2 br round "$WCS" --phase finish --found 0 --fixed 0 --check green); check "$?" "0" "  /finish round clean"
out=$(CLAUDE_CODE_SESSION_ID=cs2 br end "$WCS" --phase finish --outcome clean); check "$?" "0" "  /finish ends clean"
has "$(rtrl "$WCS")" "Build-review: clean session=cs2 source=finish" "  /finish clean trailer marks source=finish"
out=$(br carried "$WCS"); check "$?" "0" "  carried split still stands for /finish step 4 and re-landings after finish clean"
has "$out" "S2 of docs/plan.md" "    naming the carried split step and doc"
# a later step's brief (a clean of S1's own fix round keeps the split standing: S8's landing review, round 2)
printf 'Task: Build S3 of docs/plan.md\nSteps: S3 of docs/plan.md\n' > "$WCS/docs/handoff/2026-11-03-s8-r2carry.md"; git -C "$WCS" commit -qam "the next step"
out=$(CLAUDE_CODE_SESSION_ID=cs3 br round "$WCS" --phase build --found 0 --fixed 0 --check green); check "$?" "0" "  later build step round clean"
out=$(CLAUDE_CODE_SESSION_ID=cs3 br end "$WCS" --phase build --outcome clean); check "$?" "0" "  later build step ends clean"
has "$(rtrl "$WCS")" "Build-review: clean session=cs3 source=build" "  build clean trailer marks source=build"
out=$(br carried "$WCS"); check "$?" "3" "  later build clean clears the prior split's carried findings"

printf 'a.py:1 — [S1] leak\nverdict: UNVERIFIABLE\nevidence: none shown\n' > "$T/v-s1only"
WS1B=$(s8wt r2s1b)
python3 -c 'print("\n".join("x%d = %d" % (i, i) for i in range(10)))' > "$WS1B/x.py"; git -C "$WS1B" add x.py; git -C "$WS1B" commit -q -m code
rnd s1b "$WS1B" 1 >/dev/null
python3 -c 'print("\n".join("y%d = %d" % (i, i) for i in range(300)))' > "$WS1B/y.py"; git -C "$WS1B" add y.py; git -C "$WS1B" commit -q -m more
out=$(CLAUDE_CODE_SESSION_ID=s1b br round "$WS1B" --verdicts "$T/v-s1only" --fixed 0 --check green); check "$?" "5" "open S1 in build round is no pre_clean: trips owner's road on rule B (exit 5)"
has "$out" "an open severity-1 finding" "  naming the open S1"

printf 'a.py:1 — [S2] fix\nverdict: WRONG\nevidence: x\n\nb.py:2 — [S1] theory\nverdict: UNVERIFIABLE\nevidence: none shown\n' > "$T/v-s1mix"
WS1F=$(s8wt r2s1f)
python3 -c 'print("\n".join("x%d = %d" % (i, i) for i in range(10)))' > "$WS1F/x.py"; git -C "$WS1F" add x.py; git -C "$WS1F" commit -q -m code
out=$(CLAUDE_CODE_SESSION_ID=s1f br round "$WS1F" --phase finish --verdicts "$T/v-s1mix" --fixed 1 --check green); check "$?" "0" "finish round 1 leaves an open S1"
python3 -c 'print("\n".join("y%d = %d" % (i, i) for i in range(300)))' > "$WS1F/y.py"; git -C "$WS1F" add y.py; git -C "$WS1F" commit -q -m more
out=$(CLAUDE_CODE_SESSION_ID=s1f br round "$WS1F" --phase finish --found 0 --fixed 0 --check green); check "$?" "5" "earlier open S1 in finish blocks pre_clean on round 2: exit 5"
has "$out" "an open severity-1 finding" "  naming the open S1"

cat > "$T/s8r2.py" <<'PY'
import importlib.machinery, os, subprocess, sys
from pathlib import Path
from unittest.mock import patch
br = importlib.machinery.SourceFileLoader("br", sys.argv[1]).load_module()
tmp = Path(sys.argv[2])
wt = tmp / "s8-r2doc"

# 1. split handles unparseable Course doc without uncaught keel.Stop and drops unknown step IDs
r0 = subprocess.run(["git", "-C", str(tmp / "s8-r2src"), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
subprocess.run(["git", "-C", str(tmp / "s8-r2src"), "worktree", "add", "-q", "-b", "claude/laptop/2026-11-27-r2doc", str(wt), r0], check=True)
(wt / "docs/handoff").mkdir(parents=True, exist_ok=True)
(wt / "docs/bad.md").write_bytes(b"\xff\xfe# unparseable bytes\n")
(wt / "docs/good.md").write_text(
    "# good (design, 2026-11-26)\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 1 steps done\n\n## Action plan\n\n"
    "- **S1 — a** — x · session `sr-worker` | project `repo` · status: not started\n\n## Open feedback\n")
(wt / "docs/handoff/2026-11-27-r2doc.md").write_text("Task: Build S1 of docs/bad.md\nSteps: S1 of docs/bad.md\n")
subprocess.run(["git", "-C", str(wt), "add", "docs"], check=True)
subprocess.run(["git", "-C", str(wt), "commit", "-qm", "bad doc"], check=True)
t = br.empty_tree(wt)
def wc(parent, body):
    args = ["git", "-C", str(wt), "commit-tree", t] + (["-p", parent] if parent else []) + ["-m", body]
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout.strip()
branch = "claude/laptop/2026-11-27-r2doc"
ref = "refs/build-review/" + branch
h = wc(None, "r1\n\nBuild-review: round 1 found=5 fixed=0 left=5 check=green added=10 source=build session=s8 armed=A road=split")
subprocess.run(["git", "-C", str(wt), "update-ref", ref, h], check=True)
subprocess.run(["git", "-C", str(wt), "push", "-q", "origin", f"{ref}:{ref}"], check=True)
# populate record for hit_round
p, _, _ = br.where(wt, "build")
br.save(p, {"branch": branch, "rounds": [{"round": 1, "found": 5, "fixed": 0, "left": 5, "check": "green", "trailer": h, "findings": "a.py:1 — [S2] defect\nverdict: WRONG\nevidence: real"}]})
bad_rc = br.split(wt, branch)
k_mod = br.keel()
with patch.object(k_mod, "keel_parse", side_effect=k_mod.Stop("bad syntax")):
    (wt / "docs/handoff/2026-11-27-r2doc.md").write_text("Task: Build S1 of docs/good.md\nSteps: S1, S99 of docs/good.md\n")
    subprocess.run(["git", "-C", str(wt), "add", "docs"], check=True)
    subprocess.run(["git", "-C", str(wt), "commit", "-qm", "good doc"], check=True)
    stop_rc = br.split(wt, branch)
good_rc = br.split(wt, branch)
good_txt = (wt / "docs/good.md").read_text()
print("doc:", bad_rc, stop_rc, good_rc, "· after: S1 ·" in good_txt, "S99" in good_txt)

# 2. replayed split after an unanswered ask hit keeps the owner's ask road
ask = wc(None, "ask\n\nBuild-review: round 1 found=5 fixed=0 left=5 check=green added=10 source=build session=a armed=A road=ask")
spl = wc(ask, "spl\n\nBuild-review: round 2 found=6 fixed=0 left=6 check=green added=10 source=build session=b armed=A road=split")
subprocess.run(["git", "-C", str(wt), "update-ref", ref, spl], check=True)
subprocess.run(["git", "-C", str(wt), "push", "-qf", "origin", f"{ref}:{ref}"], check=True)
ts = br.trailers(wt, spl)
rnd_r = subprocess.run([sys.executable, sys.argv[1], "round", str(wt), "--found", "0", "--fixed", "0", "--check", "green"],
                       capture_output=True, text=True)
print("mixed:", br.split_armed_round(ts) is None, br.split(wt, branch), bool(br.split_refusal(wt, branch)[0]),
      rnd_r.returncode, "Redesign?" in rnd_r.stderr and "land-split" not in rnd_r.stderr)

# 3. owners_trip ignores unevidenced WRONG, handles TimeoutExpired, and flat_loop uses exact integer comparison
no_ev = {"findings": "a.py:1 — [S2] theory\nverdict: WRONG\nevidence: none shown\nReversible: no\n"}
o_ev = br.owners_trip(wt, branch, no_ev, {"rounds": []})
with patch.object(br, "brief_text", side_effect=subprocess.TimeoutExpired("git", 5)):
    o_to = br.owners_trip(wt, branch, {"findings": ""}, {"rounds": []})
rc_f = {"kind": "continue", "sha": "c1", "by": "rule", "cap": "3", "window": "1/3"}
step_eq = [rc_f, {"kind": "round", "found": 0}, {"kind": "round", "found": 1}]
step_lo = [rc_f, {"kind": "round", "found": 0}, {"kind": "round", "found": 0}]
f_eq = br.flat_loop(step_eq, rc_f, 0, False)
f_lo = br.flat_loop(step_lo, rc_f, 0, False)
print("exact:", o_ev is None, isinstance(o_to, str) and "does not read" in o_to, bool(f_eq) and f_eq[0] == "F", f_lo is None)
PY
git init -q --bare "$T/s8-r2origin.git"
git clone -q "$T/s8-r2origin.git" "$T/s8-r2src" 2>/dev/null || git init -q -b main "$T/s8-r2src"
(cd "$T/s8-r2src"; git remote set-url origin "$T/s8-r2origin.git" 2>/dev/null || git remote add origin "$T/s8-r2origin.git"; echo x > f; git add f; git commit -qm init; git push -q origin HEAD:refs/heads/main)
check "$(python3 "$T/s8r2.py" "$B/build-review" "$T" 2>/dev/null | tr '\n' '|')" \
  "S2 docs/good.md|doc: 2 2 0 True False|mixed: True 2 True 5 True|exact: True True True True|" \
  "split handles unparseable Course docs and drops unknown step IDs; mixed ask+split stays owner's; owners_trip and flat_loop exactness"
echo "-- a briefless branch's trip is judged by its Deployed: record (todo-routes-trips)"
WNB=$(NWT_DATE=2099-12-31 nwt s8-nobrief)
rnd nb1 "$WNB" 9 >/dev/null; rnd nb1 "$WNB" 8 >/dev/null
out=$(rnd nb1 "$WNB" 7); check "$?" "0" "briefless branch with no Deployed: line: first trip continues (exit 0)"
has "$out" "continued by D11-B's rule" "  saying the rule continued it"
rnd nb1 "$WNB" 7 >/dev/null; rnd nb1 "$WNB" 6 >/dev/null
out=$(rnd nb1 "$WNB" 6); check "$?" "6" "  second trip on briefless branch with no Deployed: line: land-split (exit 6)"
has "$out" "land and split" "  saying land and split"
lacks "$out" "live system" "  and road_why names no live system"
check "$(js "$(rec "$WNB")" 'd["rounds"][-1]["diverge"]["road"], "live system" in d["rounds"][-1]["diverge"]["road_why"]')" "('split', False)" \
  "  record holds split road and no live-system reason"

WND=$(NWT_DATE=2099-12-31 nwt s8-dep)
git -C "$WND" commit -q --allow-empty -m "$(printf 'deploy it\n\nDeployed: staging (acct-a)')"
git -C "$WND" commit -q --allow-empty -m "follow-up fix"
rnd nd1 "$WND" 9 >/dev/null; rnd nd1 "$WND" 8 >/dev/null
out=$(rnd nd1 "$WND" 7); check "$?" "5" "briefless branch with Deployed: on non-tip commit: owner's (exit 5)"
has "$out" "a live system (the branch's Deployed: staging (acct-a))" "  reason names the Deployed value"

WNO=$(NWT_DATE=2099-12-31 nwt s8-depno)
git -C "$WNO" commit -q --allow-empty -m "$(printf 'not live\n\nDeployed: no')"
rnd no1 "$WNO" 9 >/dev/null; rnd no1 "$WNO" 8 >/dev/null
out=$(rnd no1 "$WNO" 7); check "$?" "0" "briefless branch with Deployed: no: first trip continues (exit 0)"
rnd no1 "$WNO" 7 >/dev/null; rnd no1 "$WNO" 6 >/dev/null
out=$(rnd no1 "$WNO" 6); check "$?" "6" "  second trip takes the split road (exit 6)"
check "$(js "$(rec "$WNO")" 'd["rounds"][-1]["diverge"]["road"]')" "split" "  record says split"

if [ "$(id -u)" != 0 ]; then   # root reads through mode 000
WUB=$(s8wt unread)
chmod 000 "$WUB/docs/handoff/2026-11-03-s8-unread.md"
rnd ub1 "$WUB" 9 >/dev/null; rnd ub1 "$WUB" 8 >/dev/null
out=$(rnd ub1 "$WUB" 7); check "$?" "5" "unreadable brief file on disk: still owner's (exit 5)"
chmod 644 "$WUB/docs/handoff/2026-11-03-s8-unread.md"
has "$out" "the owner's: the brief does not read: whether the build reaches a live system is unknown (D11's exception)" \
  "  keeps today's words for an unreadable brief"
else echo "skip: the unreadable-brief case under root"; fi

WGL=$(NWT_DATE=2099-12-31 nwt s8-gitlog)
rnd gl1 "$WGL" 9 >/dev/null; rnd gl1 "$WGL" 8 >/dev/null
REAL_GIT=$(command -v git)
mkdir -p "$T/badgit"
cat > "$T/badgit/git" <<GITSTUB
#!/bin/sh
for a in "\$@"; do
  case "\$a" in
    *..*) printf '%s\n' "fatal: stub git log failed" >&2; exit 1 ;;
  esac
done
exec "$REAL_GIT" "\$@"
GITSTUB
chmod +x "$T/badgit/git"
out=$(PATH="$T/badgit:$PATH" rnd gl1 "$WGL" 7); check "$?" "5" "git log failing on briefless branch: owner's (exit 5)"
has "$out" "the branch's deploy record does not read: fatal: stub git log failed" "  says the deploy record does not read"
mkdir -p "$T/allbadgit"
cat > "$T/allbadgit/git" <<GITSTUB2
#!/bin/sh
for a in "\$@"; do
  if [ "\$a" = "log" ]; then
    printf '%s\n' "fatal: stub all log failed" >&2; exit 1
  fi
done
exec "$REAL_GIT" "\$@"
GITSTUB2
chmod +x "$T/allbadgit/git"
cat > "$T/s8deploy_err.py" <<'PYD'
import contextlib, importlib.machinery, importlib.util, io, os, subprocess, sys
from unittest.mock import patch
_spec = importlib.util.spec_from_file_location("br_dep", sys.argv[1], loader=importlib.machinery.SourceFileLoader("br_dep", sys.argv[1]))
br = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(br)
wt, branch, badpath = sys.argv[2], sys.argv[3], sys.argv[4]
old_path = os.environ.get("PATH", "")
os.environ["PATH"] = badpath + ":" + old_path
try:
    out_log = br.owners_trip(wt, branch, {"findings": ""}, {"rounds": []})
finally:
    os.environ["PATH"] = old_path
real_run = subprocess.run
def timeout_log(cmd, *a, **kw):
    if "log" in cmd:
        raise subprocess.TimeoutExpired(cmd, 30)
    return real_run(cmd, *a, **kw)
with patch.object(subprocess, "run", side_effect=timeout_log):
    out_to = br.deploy_record(wt, "HEAD", {})
with patch.object(br, "core", return_value=None):
    out_core = br.deploy_record(wt, "HEAD", {})
print(
    isinstance(out_log, str) and "does not read" in out_log,   # the removal history's or the deploy record's
    isinstance(out_to, str) and "deploy record does not read" in out_to and "timed out" in out_to,
    isinstance(out_core, str) and "deploy record does not read" in out_core,
)
PYD
check "$(python3 "$T/s8deploy_err.py" "$B/build-review" "$WGL" "claude/laptop/2099-12-31-s8-gitlog" "$T/allbadgit" 2>/dev/null)" \
  "True True True" "owners_trip / deploy_record fail closed on unconditional git log failure, timeout, and missing core"
# a briefless branch dated before TRACE_SINCE may be a build the old dispatch fired, with no trace: the owner's
WOD=$(nwt s8-olddated)
cat > "$T/s8olddated.py" <<'PYT'
import importlib.machinery, importlib.util, sys
spec = importlib.util.spec_from_file_location("br_old", sys.argv[1], loader=importlib.machinery.SourceFileLoader("br_old", sys.argv[1]))
br = importlib.util.module_from_spec(spec)
spec.loader.exec_module(br)
old = br.build_trace(sys.argv[2], "claude/laptop/2026-11-03-s8-olddated") or ""
new = br.build_trace(sys.argv[2], "claude/laptop/2099-12-31-s8-olddated")
print("before dispatch traces were written" in old, new is None)
PYT
check "$(python3 "$T/s8olddated.py" "$B/build-review" "$WOD" 2>&1)" "True True" \
  "a briefless branch dated before TRACE_SINCE is a trace by its date; one dated after is judged by its traces"
WTR=$(NWT_DATE=2099-12-31 nwt s8-trace)
mkdir -p "$T/delgit"
cat > "$T/delgit/git" <<GITSTUB3
#!/bin/sh
for a in "\$@"; do
  if [ "\$a" = "--diff-filter=D" ]; then
    printf '%s\n' "fatal: stub removal log failed" >&2; exit 1
  fi
done
exec "$REAL_GIT" "\$@"
GITSTUB3
chmod +x "$T/delgit/git"
cat > "$T/s8trace.py" <<'PYT'
import importlib.machinery, importlib.util, os, sys
spec = importlib.util.spec_from_file_location("br_trace", sys.argv[1], loader=importlib.machinery.SourceFileLoader("br_trace", sys.argv[1]))
br = importlib.util.module_from_spec(spec)
spec.loader.exec_module(br)
wt, branch, delpath = sys.argv[2], sys.argv[3], sys.argv[4]
fin = {"findings": "", "source": "finish"}
build_t = [{"kind": "round", "source": "build"}]
fin_t = [{"kind": "round", "source": "finish"}]
o_build = br.owners_trip(wt, branch, fin, {}, build_t)
o_fin = br.owners_trip(wt, branch, fin, {}, fin_t)
o_buildphase = br.owners_trip(wt, branch, {"findings": "", "source": "build"}, {}, build_t)
old_path = os.environ.get("PATH", "")
os.environ["PATH"] = delpath + ":" + old_path
try:
    o_del = br.owners_trip(wt, branch, {"findings": "", "source": "build"}, {}, [])
finally:
    os.environ["PATH"] = old_path
br._SYNCED[(str(wt), branch)] = "failed"
o_sync = br.owners_trip(wt, branch, fin, {}, fin_t)
br._SYNCED.clear()
print(isinstance(o_build, str) and "build-phase round" in o_build and "the brief does not read" in o_build,
      o_fin is None, o_buildphase is None,
      isinstance(o_sync, str) and "origin's round ref did not read" in o_sync,
      isinstance(o_del, str) and "removed-brief history does not read" in o_del and "stub removal log failed" in o_del)
PYT
check "$(python3 "$T/s8trace.py" "$B/build-review" "$WTR" "claude/laptop/2099-12-31-s8-trace" "$T/delgit" 2>/dev/null)" \
  "True True True True True" "a briefless landing round with a build-phase trace, an unread origin round ref, or a removal log that does not read, stays the owner's"
cat > "$T/s8trace_d1a.py" <<'PYD1A'
import contextlib, importlib.machinery, importlib.util, io, os, subprocess, sys

spec = importlib.util.spec_from_file_location(
    "br_d1a", sys.argv[1], loader=importlib.machinery.SourceFileLoader("br_d1a", sys.argv[1])
)
br = importlib.util.module_from_spec(spec)
spec.loader.exec_module(br)
tdir, real_git = sys.argv[2], sys.argv[3]

def g(cwd, *args):
    r = subprocess.run([real_git, "-C", str(cwd), *args], capture_output=True, text=True)
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()

origin = os.path.join(tdir, "d1_origin.git")
repo = os.path.join(tdir, "d1_repo")
subprocess.run([real_git, "init", "-q", "--bare", "-b", "main", origin], check=True)
subprocess.run([real_git, "clone", "-q", origin, repo], check=True)
os.makedirs(os.path.join(repo, "docs", "handoff"), exist_ok=True)
with open(os.path.join(repo, "docs", "handoff", "2026-10-01-s8-d1.md"), "w") as f:
    f.write("Live: the production queue\n")
g(repo, "add", "docs/handoff/2026-10-01-s8-d1.md")
g(repo, "commit", "-q", "-m", "old brief on main")
g(repo, "rm", "-q", "docs/handoff/2026-10-01-s8-d1.md")
g(repo, "commit", "-q", "-m", "old brief removed on main")
g(repo, "push", "-q", "origin", "main")

branch = "claude/laptop/2099-12-31-s8-d1"
bld = {"findings": "", "source": "build"}
fin = {"findings": "", "source": "finish"}
fin_t = [{"kind": "round", "source": "finish"}]

wt = os.path.join(tdir, "d1_wt")
g(repo, "worktree", "add", "-q", "-b", branch, wt, "origin/main")
g(wt, "commit", "-q", "--allow-empty", "-m", "typed work")

def write_file(rel, text):
    p = os.path.join(wt, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)

def is_owner_unread_(x, sub):
    return isinstance(x, str) and "the brief does not read" in x and sub in x

# 1. Older removal on origin/main and non-date filename removal do NOT trace
o_main_rm_b = br.owners_trip(wt, branch, bld, {}, [])
o_main_rm_f = br.owners_trip(wt, branch, fin, {}, fin_t)
write_file(os.path.join("docs", "handoff", "notes-s8-d1.md"), "Live: the production queue\n")
g(wt, "add", "docs/handoff/notes-s8-d1.md")
g(wt, "commit", "-q", "-m", "non-brief note")
g(wt, "rm", "-q", "docs/handoff/notes-s8-d1.md")
g(wt, "commit", "-q", "-m", "remove non-brief note")
o_nonbrief = br.owners_trip(wt, branch, bld, {}, [])

# Stub git factories for failing show, ls-tree, ls-files
def make_stub(name, arg_match):
    p = os.path.join(tdir, name)
    os.makedirs(p, exist_ok=True)
    exe = os.path.join(p, "git")
    with open(exe, "w") as f:
        f.write("#!/bin/sh\nfor a in \"$@\"; do\n  if [ \"$a\" = \"%s\" ]; then\n"
                "    printf '%%s\\n' \"fatal: stub %s failed\" >&2; exit 1\n  fi\ndone\n"
                "exec \"%s\" \"$@\"\n" % (arg_match, arg_match, real_git))
    os.chmod(exe, 0o755)
    return p

show_bad = make_stub("stub_show", "show")
tree_bad = make_stub("stub_lstree", "ls-tree")
idx_bad = make_stub("stub_lsfiles", "ls-files")

def with_path(stub_dir, fn):
    old = os.environ.get("PATH", "")
    os.environ["PATH"] = stub_dir + ":" + old
    try:
        return fn()
    finally:
        os.environ["PATH"] = old

# 2. Shape (A) on HEAD: committed + removed brief whose git show fails
brief_rel = os.path.join("docs", "handoff", "2026-12-03-s8-d1.md")
brief_abs = os.path.join(wt, brief_rel)
write_file(brief_rel, "Live: the production queue\n")
g(wt, "add", brief_rel)
g(wt, "commit", "-q", "-m", "add brief")
g(wt, "rm", "-q", brief_rel)
g(wt, "commit", "-q", "-m", "remove brief")
o_a_head_b = with_path(show_bad, lambda: br.owners_trip(wt, branch, bld, {}, []))
o_a_head_f = with_path(show_bad, lambda: br.owners_trip(wt, branch, fin, {}, fin_t))

# 3. Shape (A) on <branch>-raw: curated HEAD has no removal, <branch>-raw has the removal whose show fails
g(wt, "branch", branch + "-raw", "HEAD")
g(wt, "reset", "-q", "--hard", "origin/main")
g(wt, "commit", "-q", "--allow-empty", "-m", "curated tip")
o_a_raw_ok = br.owners_trip(wt, branch, bld, {}, [])
o_a_raw_bad = with_path(show_bad, lambda: br.owners_trip(wt, branch, bld, {}, []))
g(wt, "branch", "-q", "-D", branch + "-raw")

# 3b. prepare's shape: <branch>-raw holds the brief in its tree, no removal commit anywhere, then origin's build intent
g(wt, "reset", "-q", "--hard", "origin/main")
write_file(brief_rel, "Live: the production queue\n")
g(wt, "add", brief_rel)
g(wt, "commit", "-q", "-m", "seed brief")
g(wt, "branch", branch + "-raw", "HEAD")
g(wt, "reset", "-q", "--hard", "origin/main")
g(wt, "commit", "-q", "--allow-empty", "-m", "curated tip, the removal squashed away")
o_prep_raw_b = br.owners_trip(wt, branch, bld, {}, [])
o_prep_raw_f = br.owners_trip(wt, branch, fin, {}, fin_t)
g(wt, "branch", "-q", "-D", branch + "-raw")
o_prep_none = br.owners_trip(wt, branch, fin, {}, fin_t)
g(wt, "push", "-q", "origin", "HEAD:refs/build-intent/" + branch)
o_prep_intent = br.owners_trip(wt, branch, fin, {}, fin_t)
g(wt, "push", "-q", "origin", ":refs/build-intent/" + branch)
prep_ok = (is_owner_unread_(o_prep_raw_b, "-raw holds a brief") and is_owner_unread_(o_prep_raw_f, "-raw holds a brief")
           and o_prep_none is None and is_owner_unread_(o_prep_intent, "origin holds its build intent"))

# 4. Shape (C): seed_kept removal with no receipt
g(wt, "reset", "-q", "--hard", "origin/main")
rev_rel = os.path.join("docs", "handoff", "2026-12-03-s8-d1.review")
write_file(brief_rel, "Live: the production queue\n")
write_file(rev_rel, "review\n")
g(wt, "add", brief_rel, rev_rel)
g(wt, "commit", "-q", "-m", "seed brief and review")
g(wt, "rm", "-q", brief_rel)
g(wt, "commit", "-q", "-m", "prepared removal keeping review")
o_c_b = br.owners_trip(wt, branch, bld, {}, [])
o_c_f = br.owners_trip(wt, branch, fin, {}, fin_t)

# 5. Shape (D): brief committed on HEAD and deleted from disk uncommitted; git rm uncommitted; staged then unlinked
g(wt, "reset", "-q", "--hard", "origin/main")
write_file(brief_rel, "Live: the production queue\n")
g(wt, "add", brief_rel)
g(wt, "commit", "-q", "-m", "commit brief on HEAD")
os.unlink(brief_abs)
o_d_disk_b = br.owners_trip(wt, branch, bld, {}, [])
o_d_disk_f = br.owners_trip(wt, branch, fin, {}, fin_t)
g(wt, "rm", "-q", brief_rel)
o_d_gitrm = br.owners_trip(wt, branch, bld, {}, [])

g(wt, "reset", "-q", "--hard", "origin/main")
write_file(brief_rel, "Live: the production queue\n")
g(wt, "add", brief_rel)
os.unlink(brief_abs)
o_d_idx_b = br.owners_trip(wt, branch, bld, {}, [])
o_d_idx_f = br.owners_trip(wt, branch, fin, {}, fin_t)

# 6. Error paths for ls-tree and ls-files on clean briefless branch
g(wt, "reset", "-q", "--hard", "origin/main")
o_err_tree = with_path(tree_bad, lambda: br.owners_trip(wt, branch, bld, {}, []))
o_err_idx = with_path(idx_bad, lambda: br.owners_trip(wt, branch, bld, {}, []))

# 7. Non-ASCII brief path: git C-quoting must not hide HEAD/index/removed briefs
br_utf = "claude/laptop/2099-12-31-caf\u00e9"
wt_utf = os.path.join(tdir, "d1_wt_utf")
g(repo, "worktree", "add", "-q", "-b", br_utf, wt_utf, "origin/main")
utf_rel = os.path.join("docs", "handoff", "2026-12-03-caf\u00e9.md")
utf_abs = os.path.join(wt_utf, utf_rel)
os.makedirs(os.path.dirname(utf_abs), exist_ok=True)
with open(utf_abs, "w", encoding="utf-8") as f:
    f.write("Live: prod\n")
g(wt_utf, "add", utf_rel)
os.unlink(utf_abs)
o_utf_idx = br.owners_trip(wt_utf, br_utf, bld, {}, [])
with open(utf_abs, "w", encoding="utf-8") as f:
    f.write("Live: prod\n")
g(wt_utf, "commit", "-q", "-m", "utf brief")
os.unlink(utf_abs)
o_utf_disk = br.owners_trip(wt_utf, br_utf, bld, {}, [])
g(wt_utf, "rm", "-q", utf_rel)
g(wt_utf, "commit", "-q", "-m", "remove utf brief")
o_utf_rm = br.owners_trip(wt_utf, br_utf, bld, {}, [])
o_utf_rm_bad = with_path(show_bad, lambda: br.owners_trip(wt_utf, br_utf, bld, {}, []))

def is_owner_unread(x, sub):
    return isinstance(x, str) and "the brief does not read" in x and sub in x

print(
    o_main_rm_b is None, o_main_rm_f is None, o_nonbrief is None,
    is_owner_unread(o_a_head_b, "this branch removed a brief"),
    is_owner_unread(o_a_head_f, "this branch removed a brief"),
    o_a_raw_ok == "a live system (the brief's Live: line)",
    is_owner_unread(o_a_raw_bad, "this branch removed a brief"),
    is_owner_unread(o_c_b, "this branch removed a brief"),
    is_owner_unread(o_c_f, "this branch removed a brief"),
    is_owner_unread(o_d_disk_b, "HEAD's tree holds a brief"),
    is_owner_unread(o_d_disk_f, "HEAD's tree holds a brief"),
    is_owner_unread(o_d_gitrm, "HEAD's tree holds a brief"),
    is_owner_unread(o_d_idx_b, "the index holds a brief"),
    is_owner_unread(o_d_idx_f, "the index holds a brief"),
    is_owner_unread(o_err_tree, "HEAD's tree does not read"),
    is_owner_unread(o_err_idx, "the index does not read"),
    is_owner_unread(o_utf_idx, "the index holds a brief"),
    is_owner_unread(o_utf_disk, "HEAD's tree holds a brief"),
    o_utf_rm == "a live system (the brief's Live: line)",
    is_owner_unread(o_utf_rm_bad, "this branch removed a brief"),
    prep_ok,
)
PYD1A
check "$(python3 "$T/s8trace_d1a.py" "$B/build-review" "$T" "$REAL_GIT" 2>/dev/null)" \
  "True True True True True True True True True True True True True True True True True True True True True" \
  "build_trace catches unreadable removals (HEAD/<branch>-raw), seed_kept with no receipt, HEAD/index briefs missing from disk, and non-ASCII paths, while ignoring origin/main and non-briefs"

echo "-- D2-A: dispatched trace travels with the branch across finish-only, multi-landing, clone, and forge-none roads"
cat > "$T/s8d2a.py" <<'PYD2A'
import contextlib, importlib.machinery, importlib.util, io, os, subprocess, sys
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "br_d2a", sys.argv[1], loader=importlib.machinery.SourceFileLoader("br_d2a", sys.argv[1])
)
br = importlib.util.module_from_spec(spec)
spec.loader.exec_module(br)
tdir, real_git = Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, sys.argv[4])
import own_config
own_config.own(sys.argv[2], "test_build_review.sh")

def g(cwd, *args):
    r = subprocess.run([real_git, "-C", str(cwd), *args], capture_output=True, text=True)
    assert r.returncode == 0, (args, r.stderr)
    return r.stdout.strip()

origin = tdir / "d2a_origin.git"
hostx = tdir / "d2a_hostx"
hosty = tdir / "d2a_hosty"
subprocess.run([real_git, "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
subprocess.run([real_git, "clone", "-q", str(origin), str(hostx)], check=True)
(hostx / "f.py").write_text("x = 1\n")
g(hostx, "add", "f.py")
g(hostx, "commit", "-q", "-m", "init")
g(hostx, "push", "-q", "origin", "main")

# 1. Finish-only dispatched build: hostX dispatches (writes & pushes Build-review: dispatched),
# /finish curates brief away and later landings overwrite -raw; hostY clones fresh with no -raw/record/intent.
br_fin = "claude/laptop/2099-12-31-finonly"
wx = tdir / "d2a_wx"
g(hostx, "worktree", "add", "-q", "-b", br_fin, str(wx), "origin/main")
(wx / "docs/handoff").mkdir(parents=True, exist_ok=True)
(wx / "docs/handoff/2026-12-05-finonly.md").write_text("Review: finish only\nLive: prod queue\n")
g(wx, "add", "docs")
g(wx, "commit", "-q", "-m", "seed finonly")
g(wx, "push", "-q", "origin", br_fin)

# Run dispatched without CLAUDE_CODE_SESSION_ID (as dispatch does)
old_sid = os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
with contextlib.redirect_stdout(io.StringIO()):
    try:
        rc_disp = br.main(["dispatched", str(wx)])
        rc_disp2 = br.main(["dispatched", str(wx)])
    finally:
        if old_sid is not None:
            os.environ["CLAUDE_CODE_SESSION_ID"] = old_sid
disp_count = g(wx, "rev-list", "--count", "refs/build-review/" + br_fin)
orig_disp = g(origin, "log", "-1", "--format=%B", "refs/build-review/" + br_fin)

# Simulate /finish curating the brief away on hostX (3rd landing overwrote -raw with curated tip)
g(wx, "reset", "-q", "--hard", "origin/main")
(wx / "code.py").write_text("".join("y_%d = %d\n" % (i, i) for i in range(250)))
g(wx, "add", "code.py")
g(wx, "commit", "-q", "-m", "curated work")
g(wx, "branch", "-f", br_fin + "-raw", "HEAD")
g(wx, "push", "-qf", "origin", br_fin)

fin = {"findings": "", "source": "finish"}
bld = {"findings": "", "source": "build"}
fin_t = [{"kind": "round", "source": "finish"}]

br._SYNCED.clear()
ox_fin = br.owners_trip(wx, br_fin, fin, {}, fin_t)
br._SYNCED.clear()
ox_bld = br.owners_trip(wx, br_fin, bld, {}, [])

# Fresh clone on hostY: no -raw, no build-review.json, no build-intent, and even no local refs/build-review yet
subprocess.run([real_git, "clone", "-q", str(origin), str(hosty)], check=True)
wy = tdir / "d2a_wy"
g(hosty, "worktree", "add", "-q", "-b", br_fin, str(wy), "origin/" + br_fin)
br._SYNCED.clear()
oy_direct = br.owners_trip(wy, br_fin, fin, {}, fin_t)
br._SYNCED.clear()
oy_nosync_ts = br.owners_trip(wy, br_fin, fin, {})

# Simulate round 1 and round 2 of finish on hostY via full CLI round flow (arm mode)
cfg = Path(os.environ["REGATTA_CONFIG"]) / "wharf-runs"
(cfg / "build-review-rounds").write_text("5\n")
(cfg / "diverge-mode").write_text("arm\n")
(cfg / "diverge-floor").write_text("5\n")
(cfg / "diverge-road").write_text("split\n")
def run_br(*args):
    env = dict(os.environ, CLAUDE_CODE_SESSION_ID="s0")
    return subprocess.run([sys.executable, sys.argv[1], *args], capture_output=True, text=True, env=env)
vf5 = tdir / "d2a_vf5"
vf5.write_text("".join("code.py:%d — [S2] d\nverdict: WRONG\nevidence: x=1\n\n" % i for i in range(6)))
r1 = run_br("round", str(wy), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")
r2 = run_br("round", str(wy), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")
r3 = run_br("round", str(wy), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")

# 2. Replay preserves dispatched trailer
tree = br.empty_tree(wx)
d_sha = g(wx, "commit-tree", tree, "-m", "Dispatched: x\n\nBuild-review: dispatched")
o_sha = g(wx, "commit-tree", tree, "-m", "r1\n\nBuild-review: round 1 found=5 fixed=5 left=0 check=green added=1 source=finish session=s1")
c_sha = g(wx, "commit-tree", tree, "-p", o_sha, "-m", "clean\n\nBuild-review: clean session=s1 source=finish")
rep_tip = br.replay(wx, c_sha, d_sha)
rep_kinds = [t["kind"] for t in br.trailers(wx, rep_tip)]

# 3. Typed branch on hostY (no dispatched trace, only finish round on origin): still goes to deploy_record
br_typ = "claude/laptop/2099-12-31-typed"
wtx = tdir / "d2a_wtx"
g(hostx, "worktree", "add", "-q", "-b", br_typ, str(wtx), "origin/main")
(wtx / "t.py").write_text("z = 3\n")
g(wtx, "add", "t.py")
g(wtx, "commit", "-q", "-m", "typed change")
g(wtx, "push", "-q", "origin", br_typ)
f_sha = g(wtx, "commit-tree", tree, "-m", "r1\n\nBuild-review: round 1 found=5 fixed=5 left=0 check=green added=1 source=finish session=tx")
g(wtx, "update-ref", "refs/build-review/" + br_typ, f_sha)
g(wtx, "push", "-q", "origin", "refs/build-review/%s:refs/build-review/%s" % (br_typ, br_typ))

g(hosty, "fetch", "-q", "origin")
wty = tdir / "d2a_wty"
g(hosty, "worktree", "add", "-q", "-b", br_typ, str(wty), "origin/" + br_typ)
br._SYNCED.clear()
o_typed = br.owners_trip(wty, br_typ, fin, {})
wty_gd = Path(g(wty, "rev-parse", "--absolute-git-dir"))
wty_rec = wty_gd / "claude" / "build-review.json"
wty_rec.parent.mkdir(parents=True, exist_ok=True)
wty_rec.write_text('{"branch": "claude/laptop/2026-11-01-other-branch", "phase": "build"}\n')
o_typed_other_rec = br.owners_trip(wty, br_typ, fin, {})
wty_rec.write_text('{"branch": "%s", "phase": "build"}\n' % br_typ)
o_typed_own_rec = br.owners_trip(wty, br_typ, fin, {})
wty_rec.write_text('{\n')
o_typed_torn_rec = br.owners_trip(wty, br_typ, fin, {})
wty_rec.unlink()

# 4. Unreadable origin round ref fails closed even with _SYNCED empty or finish=False
stub_br = tdir / "stub_br"
stub_br.mkdir(exist_ok=True)
(stub_br / "git").write_text(
    "#!/bin/sh\nfor a in \"$@\"; do\n  case \"$a\" in *refs/build-review/*) printf 'fatal: stub round ref err\\n' >&2; exit 1;; esac\ndone\nexec \"%s\" \"$@\"\n" % real_git
)
(stub_br / "git").chmod(0o755)
old_path = os.environ.get("PATH", "")
os.environ["PATH"] = str(stub_br) + ":" + old_path
try:
    br._SYNCED.clear()
    o_unreadable_origin = br.owners_trip(wty, br_typ, fin, {})
    br._SYNCED[(str(wty), br_typ)] = "failed"
    o_sync_fail_bld = br.owners_trip(wty, br_typ, bld, {}, [])
    br._SYNCED.clear()
finally:
    os.environ["PATH"] = old_path

# 5. forge none (--no-origin): writes locally, does not push to origin, and build_trace detects it
br_local = "claude/laptop/2099-12-31-localonly"
wl = tdir / "d2a_wl"
g(hostx, "worktree", "add", "-q", "-b", br_local, str(wl), "origin/main")
with contextlib.redirect_stdout(io.StringIO()):
    rc_no_orig = br.main(["dispatched", str(wl), "--no-origin"])
has_orig_ref = bool(g(origin, "ls-remote", str(origin), "refs/build-review/" + br_local))
br._SYNCED.clear()
o_no_orig = br.owners_trip(wl, br_local, fin, {})

# 6. Pushing dispatched fails when origin is unreachable -> exit 2
g(wl, "remote", "set-url", "origin", str(tdir / "missing_origin.git"))
with contextlib.redirect_stdout(io.StringIO()):
    rc_bad_orig = br.main(["dispatched", str(wl)])
g(wl, "remote", "set-url", "origin", str(origin))

# 7. Corrupt (non-commit) local round ref fails closed
g(wty, "update-ref", "refs/build-review/" + br_typ, tree)
br._SYNCED.clear()
o_corrupt = br.owners_trip(wty, br_typ, fin, {})

# 8. Corrupt (non-commit) origin round ref after sync_ref and on CLI round 3 fails closed
br_co = "claude/laptop/2099-12-31-corruptorig"
wco = tdir / "d2a_wco"
g(hostx, "worktree", "add", "-q", "-b", br_co, str(wco), "origin/main")
(wco / "co.py").write_text("\n".join("y_%d = %d" % (i, i) for i in range(250)) + "\n")
g(wco, "add", "co.py")
g(wco, "commit", "-q", "-m", "corrupt origin test")
g(wco, "push", "-q", "origin", br_co)
g(origin, "update-ref", "refs/build-review/" + br_co, tree)
g(hosty, "fetch", "-q", "origin")
wco_y = tdir / "d2a_wco_y"
g(hosty, "worktree", "add", "-q", "-b", br_co, str(wco_y), "origin/" + br_co)
br._SYNCED.clear()
br.sync_ref(wco_y, br_co)
sync_co_failed = br._SYNCED.get((str(wco_y), br_co)) == "failed"
o_corrupt_orig_sync = br.owners_trip(wco_y, br_co, fin, {})
# Also confirm _origin_round_trailers fails if _SYNCED holds True while oref is a non-commit
br._SYNCED[(str(wco_y), br_co)] = True
_, oref_direct_err = br._origin_round_trailers(wco_y, wco_y, br_co, "refs/build-review/" + br_co, [])
br._SYNCED.clear()
r1_co = run_br("round", str(wco_y), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")
r2_co = run_br("round", str(wco_y), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")
r3_co = run_br("round", str(wco_y), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")

# 9. Unreadable docs/handoff/ directory fails closed cleanly without PermissionError (tracked, staged, untracked)
br_perm = "claude/laptop/2099-12-31-permcli"
wp = tdir / "d2a_wp"
g(hostx, "worktree", "add", "-q", "-b", br_perm, str(wp), "origin/main")
(wp / "p.py").write_text("\n".join("p_%d = %d" % (i, i) for i in range(250)) + "\n")
(wp / "docs" / "handoff").mkdir(parents=True, exist_ok=True)
(wp / "docs" / "handoff" / "2026-12-05-permcli.md").write_text("# perm\n\nLive: prod\n")
g(wp, "add", "p.py", "docs/handoff/2026-12-05-permcli.md")
g(wp, "commit", "-q", "-m", "seed perm brief")

br_perm_stg = "claude/laptop/2099-12-31-permstg"
wps = tdir / "d2a_wps"
g(hostx, "worktree", "add", "-q", "-b", br_perm_stg, str(wps), "origin/main")
(wps / "docs" / "handoff").mkdir(parents=True, exist_ok=True)
(wps / "docs" / "handoff" / "2026-12-05-permstg.md").write_text("# staged perm\n\nLive: prod\n")
g(wps, "add", "docs/handoff/2026-12-05-permstg.md")

br_perm_unt = "claude/laptop/2099-12-31-permunt"
wpu = tdir / "d2a_wpu"
g(hostx, "worktree", "add", "-q", "-b", br_perm_unt, str(wpu), "origin/main")
(wpu / "p.py").write_text("\n".join("u_%d = %d" % (i, i) for i in range(250)) + "\n")
g(wpu, "add", "p.py")
g(wpu, "commit", "-q", "-m", "untracked code")
(wpu / "docs" / "handoff").mkdir(parents=True, exist_ok=True)
(wpu / "docs" / "handoff" / "2026-12-05-permunt.md").write_text("# untracked perm\n\nLive: prod\n")

if os.geteuid() == 0:   # root reads through mode 000: the shell case's root skip, these read as passing
    o_perm_tracked = o_perm_staged = o_perm_untracked = "the brief does not read (skipped under root)"
    t_perm_tracked = t_perm_staged = "does not read (skipped under root)"
    rp1 = rp2 = rpu1 = rpu2 = subprocess.CompletedProcess([], 0)
    rp3 = rpu3 = subprocess.CompletedProcess([], 5)
else:
    for d_perm in (wp, wps, wpu):
        os.chmod(d_perm / "docs" / "handoff", 0o000)
    try:
        br._SYNCED.clear()
        o_perm_tracked = br.owners_trip(wp, br_perm, fin, {})
        t_perm_tracked = br.build_trace(wp, br_perm)
        o_perm_staged = br.owners_trip(wps, br_perm_stg, fin, {})
        t_perm_staged = br.build_trace(wps, br_perm_stg)
        o_perm_untracked = br.owners_trip(wpu, br_perm_unt, fin, {})
        rp1 = run_br("round", str(wp), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")
        rp2 = run_br("round", str(wp), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")
        rp3 = run_br("round", str(wp), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")
        rpu1 = run_br("round", str(wpu), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")
        rpu2 = run_br("round", str(wpu), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")
        rpu3 = run_br("round", str(wpu), "--phase", "finish", "--verdicts", str(vf5), "--fixed", "6", "--check", "green")
    finally:
        for d_perm in (wp, wps, wpu):
            os.chmod(d_perm / "docs" / "handoff", 0o755)

print(
    rc_disp == 0,
    rc_disp2 == 0,
    disp_count == "1",
    "Build-review: dispatched" in orig_disp,
    isinstance(ox_fin, str) and "dispatched build" in ox_fin,
    isinstance(ox_bld, str) and "dispatched build" in ox_bld,
    isinstance(oy_direct, str) and "dispatched build" in oy_direct,
    isinstance(oy_nosync_ts, str) and "dispatched build" in oy_nosync_ts,
    r1.returncode == 0 and r2.returncode == 0 and r3.returncode == 5 and "dispatched build" in r3.stderr + r3.stdout,
    "dispatched" in rep_kinds,
    o_typed is None,
    o_typed_other_rec is None,
    isinstance(o_typed_own_rec, str) and "build-phase review record" in o_typed_own_rec,
    isinstance(o_typed_torn_rec, str) and "build-phase review record" in o_typed_torn_rec,
    isinstance(o_unreadable_origin, str) and "origin's round ref did not read" in o_unreadable_origin,
    isinstance(o_sync_fail_bld, str) and "origin's round ref did not read" in o_sync_fail_bld,
    rc_no_orig == 0 and not has_orig_ref,
    isinstance(o_no_orig, str) and "dispatched build" in o_no_orig,
    rc_bad_orig == 2,
    isinstance(o_corrupt, str) and "round ref does not read" in o_corrupt,
    sync_co_failed and isinstance(o_corrupt_orig_sync, str) and "origin's round ref did not read" in o_corrupt_orig_sync,
    isinstance(oref_direct_err, str) and "origin's round ref did not read" in oref_direct_err,
    r1_co.returncode == 0 and r2_co.returncode == 0 and r3_co.returncode == 5,
    isinstance(o_perm_tracked, str) and "the brief does not read" in o_perm_tracked,
    isinstance(t_perm_tracked, str) and "does not read" in t_perm_tracked,
    isinstance(o_perm_staged, str) and "the brief does not read" in o_perm_staged,
    isinstance(t_perm_staged, str) and "does not read" in t_perm_staged,
    isinstance(o_perm_untracked, str) and "the brief does not read" in o_perm_untracked,
    rp1.returncode == 0 and rp2.returncode == 0 and rp3.returncode == 5,
    rpu1.returncode == 0 and rpu2.returncode == 0 and rpu3.returncode == 5,
)
PYD2A
D2CFG="$T/d2a-cfg"; mkdir -p "$D2CFG/wharf-runs"
cp -R "$(cfg_own wharf-runs)/." "$D2CFG/wharf-runs/"
check "$(REGATTA_CONFIG="$D2CFG" python3 "$T/s8d2a.py" "$B/build-review" "$T" "$REAL_GIT" "$B/../../regatta/tests" 2>/dev/null)" \
  "True True True True True True True True True True True True True True True True True True True True True True True True True True True True True True" \
  "build-review dispatched travels with the branch across finish-only, multi-landing, fresh clone, replay, and forge-none, while failing closed on unreadable refs and keeping typed branches on deploy_record"
rm -f "$DM"; pin_road
export CLAUDE_CODE_SESSION_ID=s0
echo "== landing preparation and coverage snapshots"
python3 "$(dirname "$0")/test_landing_ready.py" || fails=$((fails+1))

echo "== reviewed: a loop whose check is owed, and checked (finish-two-phase S1)"
RGL_OLD=${REVIEW_GATE_LOG-}; export REVIEW_GATE_LOG="$T/log/rg-reviewed.jsonl"; printf '5\n' > "$(cfg_own wharf-runs/build-review-rounds)"
git init -q -b main "$T/rv"; printf 'a = 1\n' > "$T/rv/a.py"; git -C "$T/rv" add a.py; git -C "$T/rv" commit -q -m init
WV="$T/wt-rv"; RVB=claude/laptop/2026-12-04-rv; git -C "$T/rv" worktree add -q -b "$RVB" "$WV" main
RV="$(git -C "$WV" rev-parse --absolute-git-dir)/claude/build-review.json"
RVREF="refs/build-review/$RVB"
rvg() {   # a review-gate line of phase $1 for the rv branch, head its tip
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "rv", "branch": sys.argv[1], "phase": sys.argv[3], "head": sys.argv[2]}))' \
    "$RVB" "$(git -C "$WV" rev-parse HEAD)" "${1:-build}" >> "$REVIEW_GATE_LOG"; }
export CLAUDE_CODE_SESSION_ID=rv1
printf 'b = 2\n' > "$WV/b.py"; git -C "$WV" add b.py; git -C "$WV" commit -q -m b
rvg
out=$(br round "$WV" --found 0 --fixed 0); check "$?" "0" "a round recorded with no --check: its check has not answered"
has "$out" "nothing found, its check not answered: end it (--outcome reviewed)" "  told to end reviewed"
check "$(js "$RV" 'd["rounds"][-1]["check"]')" "None" "  the round keeps no colour"
out=$(br end "$WV" --outcome clean); check "$?" "2" "a clean end wants the check's green"
has "$out" "or end reviewed: its check is not answered" "  saying the reviewed end is the road"
out=$(br end "$WV" --outcome reviewed); check "$?" "0" "end reviewed"
has "$out" "ended reviewed after 1 round(s), its check owed: build-review checked" "  saying checked completes it"
has "$out" "coverage not covered: this worktree's record ended reviewed" "  vouching for nothing: its coverage is not covered"
check "$(js "$RV" 'd["outcome"], d["coverage"]["covered"]')" "('reviewed', False)" "  the record holds the outcome"
check "$(python3 -c 'import json, sys; print([json.loads(l)["outcome"] for l in open(sys.argv[1]) if json.loads(l).get("branch") == sys.argv[2]])' "$BUILD_REVIEW_LOG" "$RVB")" "['reviewed']" "  one log line"
check "$(git -C "$WV" log -1 --format=%s "$RVREF")" "Review round 1 — found 0, fixed 0, left 0, check not recorded" "  no clean commit on the round ref yet: the count goes on"
out=$(CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$WV" --base main 2>&1); check "$?" "1" "covers: a reviewed loop vouches for nothing"
has "$out" "ended reviewed" "  saying so"
out=$(br gate "$WV" --session rv1); check "$?" "0" "gate: a reviewed loop left nothing unfixed, so a launch may start"
out=$(br cap "$WV"); check "$out" "5" "cap reads the reviewed loop's cap, as a held one's"
# checked: refusals first, nothing written
grun() {   # a check run's --out folder $1: its summary's last line $2 (and $4 more lines before it), its meta's head $3
  rm -rf "$1"; mkdir -p "$1"; { [ -z "${4:-}" ] || printf '%s\n' "$4"; printf '%s\n' "$2"; } > "$1/summary"
  python3 -c 'import json, sys; print(json.dumps({"version": 1, "head": sys.argv[1], "partial": sys.argv[2] or None, "dirty": False, "untracked": False}))' \
    "$3" "${5:-}" > "$1/.check-run.json"; }
GR="$T/rv-green"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV"); check "$?" "2" "checked with no check run named: a usage error"
grun "$GR" "PENDING CI — no CI verdict within the window: x" "$(git -C "$WV" rev-parse HEAD)"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a run that ended PENDING: refused, it is no green"
has "$out" "no green" "  saying so"
grun "$GR" "DONE 1/2" "$(git -C "$WV" rev-parse HEAD)"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a run with a red: refused"
grun "$GR" "DONE 1/1" "$(git -C "$WV" rev-parse HEAD)" "UNRUN bash x.sh"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a run with an UNRUN command: refused"
has "$out" "UNRUN" "  saying so"
grun "$GR" "DONE 1/1" "$(git -C "$WV" rev-parse HEAD)" "" "--only bash x.sh"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a run of part of the line: refused"
has "$out" "no whole line's" "  saying so"
grun "$GR" "DONE 1/1" "$(git -C "$WV" rev-parse HEAD)"
python3 -c 'import json, sys; m = json.load(open(sys.argv[1])); m["dirty"] = None; json.dump(m, open(sys.argv[1], "w"))' "$GR/.check-run.json"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a run whose tree state was not read (dirty null): refused"
grun "$GR" "DONE 1/1" "$(git -C "$WV" rev-parse HEAD)"
python3 -c 'import json, sys; m = json.load(open(sys.argv[1])); m["untracked"] = True; json.dump(m, open(sys.argv[1], "w"))' "$GR/.check-run.json"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a run that read untracked files: refused, its green may lean on files the commit lacks"
has "$out" "untracked True" "  saying so"
python3 -c 'import json, sys; m = json.load(open(sys.argv[1])); del m["untracked"]; json.dump(m, open(sys.argv[1], "w"))' "$GR/.check-run.json"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a run whose meta predates the untracked field: refused"
rm -f "$GR/.check-run.json"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a folder with no run's meta: refused"
git -C "$T/rv" commit -q --allow-empty -m "off the branch"
grun "$GR" "DONE 1/1" "$(git -C "$T/rv" rev-parse main)"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a green of a commit not on this branch: refused"
has "$out" "is not on this branch" "  saying so"
git -C "$T/rv" reset -q --hard HEAD~1
grun "$GR" "DONE 1/1" "$(git -C "$WV" rev-parse HEAD~1)"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a commit of other code: refused"
has "$out" "holds other code than the reviewed end's" "  saying no review read it"
grun "$GR" "DONE 1/1" "0123456789abcdef0123456789abcdef01234567"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WV" --summary "$GR"); check "$?" "2" "checked on no commit: refused"
check "$(js "$RV" 'd["outcome"]')" "reviewed" "  the record stays reviewed"
# a rebase onto a moved main: the same code against the base, so the green there completes it
git -C "$T/rv" commit -q --allow-empty -m "main moves"
git -C "$WV" rebase -q main
grun "$GR" "DONE 1/1" "$(git -C "$WV" rev-parse HEAD)" "02:40 rc=0 PASSED 2026-12-04 CI bash local.sh"
# a round another session puts on the ref after checked judged its stop: the clean commit is never written over it
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; m = L("br_expect", sys.argv[1]).load_module(); sha, why = m.append(sys.argv[2], sys.argv[3], "s", "x", expect="0" * 40); print(sha, "moved since its stop was judged" in (why or ""))' "$B/build-review" "$WV" "$RVB" 2>/dev/null)" "None True" \
  "the round ref's write expects the tip whose stop was judged: one moved since is no write"
out=$(env -u CLAUDE_CODE_SESSION_ID python3 "$BR_FULL" "$B/build-review" checked "$WV" --summary "$GR" 2>&1); check "$?" "0" "checked on the rebased tip, by a caller with no session (the tick): the same code, completed"
has "$out" "is clean, its check green at $(git -C "$WV" rev-parse --short=9 HEAD)" "  saying so"
check "$(js "$RV" 'd["outcome"], d["checked"]["tip"] == sys.argv[3] == d["tip"], d["reviewed_tip"] != d["tip"], d["checked"]["by"], d["reviewed_at"] <= d["ended"], bool(d["checked"]["summary"])' "$(git -C "$WV" rev-parse HEAD)")" "('clean', True, True, '', True, True)" \
  "  the record: clean, its tip the checked one (the reviewed end's kept), by no session, its run named"
check "$(git -C "$WV" log -1 --format=%B "$RVREF" | grep -c '^Build-review: clean session=rv1 source=build')" "1" "  the clean commit on the round ref, in the loop's session's name"
check "$(python3 -c 'import json, sys; print([json.loads(l)["outcome"] for l in open(sys.argv[1]) if json.loads(l).get("branch") == sys.argv[2]])' "$BUILD_REVIEW_LOG" "$RVB")" "['reviewed', 'clean']" "  a second log line, which readers keep as the last"
out=$(br checked "$WV" --summary "$GR"); check "$?" "0" "checked again at that tip: said, nothing written"
has "$out" "checked already" "  saying so"
out=$(CLAUDE_CODE_SESSION_ID=fin "$B/build-review" covers "$WV" --base main 2>&1)
lacks "$out" "ended reviewed" "covers after checked judges it as any clean loop, never as reviewed"
git -C "$WV" commit -q --allow-empty -m later
grun "$GR" "DONE 1/1" "$(git -C "$WV" rev-parse HEAD)"
out=$(br checked "$WV" --summary "$GR"); check "$?" "2" "checked on a loop that ended clean (not reviewed) at another tip: refused"
has "$out" "checked completes a loop that ended reviewed; this one ended clean" "  saying so"
# the reviewed end's own refusals: a red check, a dirty tree, code moved since the review, no round
W2V="$T/wt-rv2"; RV2B=claude/laptop/2026-12-04-rv2; git -C "$T/rv" worktree add -q -b "$RV2B" "$W2V" main
export CLAUDE_CODE_SESSION_ID=rv2
out=$(br end "$W2V" --outcome reviewed); check "$?" "2" "a reviewed end with no round: refused"
has "$out" "no round yet" "  saying so"
printf 'c = 3\n' > "$W2V/c.py"; git -C "$W2V" add c.py; git -C "$W2V" commit -q -m c
br round "$W2V" --found 0 --fixed 0 --check red >/dev/null
out=$(br end "$W2V" --outcome reviewed); check "$?" "2" "a reviewed end after a red check: refused"
has "$out" "a red check owes its fix one more round" "  saying so"
br round "$W2V" --found 0 --fixed 0 --check green >/dev/null
out=$(br end "$W2V" --outcome reviewed); check "$?" "2" "a reviewed end after a green check: refused"
has "$out" "end it clean" "  saying the clean end is the road"
W3V="$T/wt-rv3"; RV3B=claude/laptop/2026-12-04-rv3; git -C "$T/rv" worktree add -q -b "$RV3B" "$W3V" main
export CLAUDE_CODE_SESSION_ID=rv3
printf 'd = 4\n' > "$W3V/d.py"; git -C "$W3V" add d.py; git -C "$W3V" commit -q -m d
python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "rv", "branch": sys.argv[1], "phase": "build", "head": sys.argv[2]}))' \
  "$RV3B" "$(git -C "$W3V" rev-parse HEAD)" >> "$REVIEW_GATE_LOG"
br round "$W3V" --found 0 --fixed 0 >/dev/null
printf 'd = 5\n' > "$W3V/d.py"
out=$(br end "$W3V" --outcome reviewed); check "$?" "2" "a reviewed end over an uncommitted change: refused"
has "$out" "not reviewed: the worktree holds uncommitted changes" "  saying so"
git -C "$W3V" commit -q -am "d moved"
out=$(br end "$W3V" --outcome reviewed); check "$?" "2" "a reviewed end after the code moved past its review: refused"
has "$out" "not reviewed: the last round's build review read" "  the final-tip rule, as a clean end's"
# the session that ended it reviewed reopens it with its next round (a red check's fix), counted against the cap
W4V="$T/wt-rv4"; RV4B=claude/laptop/2026-12-04-rv4; git -C "$T/rv" worktree add -q -b "$RV4B" "$W4V" main
R4V="$(git -C "$W4V" rev-parse --absolute-git-dir)/claude/build-review.json"
export CLAUDE_CODE_SESSION_ID=rv4
printf 'e = 5\n' > "$W4V/e.py"; git -C "$W4V" add e.py; git -C "$W4V" commit -q -m e
br round "$W4V" --found 0 --fixed 0 >/dev/null; br end "$W4V" --outcome reviewed >/dev/null
out=$(br round "$W4V" --found 0 --fixed 0 --check red); check "$?" "0" "the same session's next round reopens a reviewed loop"
check "$(js "$R4V" 'len(d["rounds"]), "ended" in d, d.get("reopened")')" "(2, False, 1)" "  its rounds kept, the end lifted"
br round "$W4V" --found 0 --fixed 0 --check green >/dev/null
out=$(br end "$W4V" --outcome clean); check "$?" "0" "  and it ends clean on a green round"
out=$(CLAUDE_CODE_SESSION_ID=rv4b br end "$W4V" --outcome reviewed); check "$?" "2" "another session's reviewed end, with no round of its own: refused"
# a finish loop ends reviewed too, its record of its own, and checked takes --phase finish
WFV="$T/wt-rvf"; RVFB=claude/laptop/2026-12-04-rvf; git -C "$T/rv" worktree add -q -b "$RVFB" "$WFV" main
RFV="$(git -C "$WFV" rev-parse --absolute-git-dir)/claude/build-review-finish.json"
export CLAUDE_CODE_SESSION_ID=rvf
printf 'f = 6\n' > "$WFV/f.py"; git -C "$WFV" add f.py; git -C "$WFV" commit -q -m f
python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "rv", "branch": sys.argv[1], "phase": "finish", "head": sys.argv[2]}))' \
  "$RVFB" "$(git -C "$WFV" rev-parse HEAD)" >> "$REVIEW_GATE_LOG"
br round "$WFV" --phase finish --found 0 --fixed 0 >/dev/null
out=$(br end "$WFV" --phase finish --outcome reviewed); check "$?" "0" "a finish loop ends reviewed"
check "$(js "$RFV" 'd["outcome"], d["phase"]')" "('reviewed', 'finish')" "  in its own record"
grun "$GR" "DONE 1/1" "$(git -C "$WFV" rev-parse HEAD)"
out=$(br checked "$WFV" --summary "$GR"); check "$?" "2" "checked of the build's loop, which this worktree has not: refused"
out=$(CLAUDE_CODE_SESSION_ID=tick br checked "$WFV" --phase finish --summary "$GR"); check "$?" "0" "checked --phase finish completes it"
check "$(js "$RFV" 'd["outcome"], "coverage" in d')" "('clean', False)" "  clean, no build coverage written into a finish record"
if [ -n "$RGL_OLD" ]; then export REVIEW_GATE_LOG="$RGL_OLD"; else unset REVIEW_GATE_LOG; fi
export CLAUDE_CODE_SESSION_ID=s0

echo "== refusals"
out=$(br show "$T/nowhere"); check "$?" "2" "a path that is no checkout: exit 2"
has "$out" "is no git checkout" "  saying so"
out=$(br round "$W" --found -1 --fixed 0); check "$?" "2" "a negative count: a usage error"
out=$(env -u CLAUDE_CODE_SESSION_ID "$B/build-review" round "$W" --found 0 --fixed 0 --check green 2>&1); check "$?" "2" "no session id: refused, never read as one shared session"
has "$out" "no CLAUDE_CODE_SESSION_ID" "  saying so"

echo
[ "$fails" -eq 0 ] && echo "all passed" || echo "$fails failed"
[ "$fails" -eq 0 ]

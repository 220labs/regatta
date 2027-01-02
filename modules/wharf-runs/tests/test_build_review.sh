#!/usr/bin/env bash
# Tests for bin/build-review — the record of a build's own review loop (build-review, 2026-10-30): its place
# beside autofinish.json, its shape, the round cap, a fresh record after an ended one, and the durable log line.
# Scratch HOME, repo and log; nothing outside them is written.
#   bash modules/wharf-runs/tests/test_build_review.sh
set -u
. "$(cd "$(dirname "$0")" && pwd)/cached_start.sh"   # the Python tools below start from the bytecode cache
# Parts: whole, this suite was 1,593 s of the `tools` job on GitHub's hosted runner, which cut that job at its 40-min step
# (2026-12-30). TEST_BUILD_REVIEW_PART=k/n (n 1 or 2; unset: the whole suite) runs part k; check.sh's shards review-1 and
# review-2 run the two as jobs of their own. Every case sits in one section, `if part_on N; then` to `fi   # part N`,
# balanced on that run's seconds: part 1 up to the trips' road (727 s), part 2 the test_*.py files and every section after
# them (866 s). What both need, the helpers and the first repo and worktree, stands above section 1, which takes back the
# config keys and exports section 2 would read. test_shards holds the file to this form, so a case outside a section, or
# a section no part runs, fails there.
PART_K=0; PART_N=1
case "${TEST_BUILD_REVIEW_PART:-}" in
  "") ;;
  1/1|[12]/2) PART_K=${TEST_BUILD_REVIEW_PART%/*}; PART_N=${TEST_BUILD_REVIEW_PART#*/} ;;
  *) echo "FAIL TEST_BUILD_REVIEW_PART must be k/n with n 1 or 2 and k no more than n, got [$TEST_BUILD_REVIEW_PART]"; exit 2 ;;
esac
part_on() { [ "$PART_K" = 0 ] || [ $(( ($1 - 1) % PART_N + 1 )) = "$PART_K" ]; }   # section N runs in this part
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
export HOME="$T/home"; mkdir -p "$HOME"
# a moved HOME drops CI's global identity: the suite's own (AGENTS.md Traps)
# git's own upkeep is off: from 2.54 a commit starts it detached, and about every 100th commit it writes under the store
# after the commit returned, which `snap` below read as a file the preview had moved (a red night on 2026-12-30)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig"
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
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS REGATTA_BUILD_AGENT BUILD_REVIEW_KIND
for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
# These historical cap, divergence and final-tip cases pin the full lane; the real
# diff-to-lane and cap integration cases run in wharf's test_review_lane.py.
cat > "$T/full-lane" <<'PYTEST'
#!/usr/bin/env python3
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("full_lane_br", sys.argv[1]).load_module()
m.review_lane = lambda wt, head=None, full=False, base=None: {"name": "full", "build_loop": True, "round_cap": None}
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

# the helpers and the fixtures both parts use
nwt() { git -C "$T/repo" worktree add -q -b "claude/laptop/${NWT_DATE:-2026-11-03}-$1" "$T/wt-$1" main
  [ "${2:-}" = bare ] || git -C "$T/wt-$1" commit -q --allow-empty -m work; printf '%s' "$T/wt-$1"; }
rec() { printf '%s' "$(git -C "$1" rev-parse --absolute-git-dir)/claude/build-review.json"; }
# the worktree's round ref
rref() { printf 'refs/build-review/%s' "$(git -C "$1" rev-parse --abbrev-ref HEAD)"; }
# a round whose verifier confirmed N, in session S, at worktree W (each round's fixes count, so the next is granted)
rnd() { CLAUDE_CODE_SESSION_ID="$1" python3 "$BR_FULL" "$B/build-review" round "$2" --verdicts "$(vf "$3")" --fixed "$3" --check green "${@:4}" 2>&1; }
rg() {   # a review-gate line of a phase for branch $1 in worktree $2, head its tip: what review-gate merge writes
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "repo", "branch": sys.argv[1], "phase": sys.argv[3], "head": sys.argv[2]}))' \
    "$1" "$(git -C "$2" rev-parse HEAD)" "${3:-build}" >> "$REVIEW_GATE_LOG"; }
nwt2() { local w="$T/wt-n-$1"; git -C "$T/repo" worktree add -q -b "claude/laptop/2026-11-08-n-$1" "$w" main
  printf 'n = 1\n' > "$w/n.py"; git -C "$w" add n.py; git -C "$w" commit -q -m code; printf '%s' "$w"; }
nbr() { git -C "$1" rev-parse --abbrev-ref HEAD; }
K="$(cfg_own wharf-runs/build-review-rounds)"
# a report whose findings are CARRIED but the last, a new one
CVF="$T/cv-carried"; printf '%s' 'a.py:0 — [S2] a defect
verdict: CARRIED
evidence: the split carried it to S2

b.py:1 — [S1] a crash
verdict: CARRIED
evidence: traced, x=1 crashes

c.py:2 — [S2] a new defect
verdict: WRONG
evidence: traced, y=2 gives 3
' > "$CVF"

git init -q -b main "$T/repo"; git -C "$T/repo" commit -q --allow-empty -m init
# the runner covers' tests-only rule asks for: a suite it runs (its glob) is vouched past, one nobody runs is not
mkdir -p "$T/repo/tests"; printf 'for f in "$(dirname "$0")"/*.sh; do bash "$f"; done\n' > "$T/repo/tests/check.sh"
git -C "$T/repo" add tests; git -C "$T/repo" commit -q -m runner
W="$T/wt-demo"
git -C "$T/repo" worktree add -q -b claude/laptop/2026-10-30-demo "$W" main
git -C "$W" commit -q --allow-empty -m work
RREF="refs/build-review/claude/laptop/2026-10-30-demo"   # the branch's round ref (rabbit-holes S1)
R="$(git -C "$W" rev-parse --absolute-git-dir)/claude/build-review.json"

if part_on 1; then
echo "== the record: per worktree, beside autofinish.json"
check "$(br show "$W")" "none" "no record yet: show says none"
out=$(br round "$W" --verdicts "$(vf 3)" --fixed 3 --check green --reviewers reviewer-high,code-reviewer); check "$?" "0" "a round is recorded"
has "$out" "round 1 of 5 recorded" "  saying which of the cap"
check "$([ -f "$R" ] && echo yes)" "yes" "  in <git dir>/claude/build-review.json of the worktree"
check "$(js "$R" 'd["branch"], d["repo"] == sys.argv[3], d["project"], d["worktree"] == sys.argv[4], len(d["rounds"])' "$(cd "$T/repo" && pwd -P)" "$(cd "$W" && pwd -P)")" "('claude/laptop/2026-10-30-demo', True, 'repo', True, 1)" "  naming the branch, the main checkout, review-gate's project and repo keys"
check "$(js "$R" 'sorted(d["rounds"][0])')" "['added', 'added_code', 'added_tests', 'added_tip', 'at', 'at_bar', 'audit', 'band', 'band_version', 'bar', 'cap', 'check', 'classes', 'dials', 'findings', 'fixed', 'found', 'judge', 'judge_path', 'left', 'merge_base', 'note', 'open_s1', 'raised', 'reviewed', 'reviewers', 'round', 'size_pair', 'source', 'split_band', 'split_cap', 'tip', 'trailer', 'wrong']" "  a round's shape, with its verifier's findings, the bar's reading and the stamps (overhead-roi S1, work-sizing S4)"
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
# the round ref's tip: its subject and its trailer
rsub() { git -C "$1" log -1 --format=%s "$(rref "$1")"; }
rtrl() { git -C "$1" log -1 --format=%B "$(rref "$1")" | grep '^Build-review:'; }
logn() { python3 -c 'import json, sys; print(sum(1 for l in open(sys.argv[1]) if json.loads(l).get("kind") == "diverge"))' "$BUILD_REVIEW_LOG"; }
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
has "$out" "-redo --file <brief>\` (no --beside: it starts from main" "  hands the redesign to pickup seed, from main"
has "$out" "its brief has the line \`Replaces: claude/" "  …and keeps the branch's place in the queue (ship-order S2)"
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
rp traps-rebase; git -C "$R" checkout -q main
TP=.claude/rules/traps-example.md; mkdir -p "$R/.claude/rules"
printf '.claude/rules/traps-*.md merge=traps\n' > "$R/.gitattributes"
printf '# Rules\n\n- Original\n' > "$R/$TP"; git -C "$R" add .gitattributes "$TP"; git -C "$R" commit -qm rules
git -C "$R" checkout -qb bullets; printf '%s\n' '- Branch' >> "$R/$TP"; git -C "$R" commit -qam branch
FRM=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q main
printf '%s\n' '- Main' >> "$R/$TP"; git -C "$R" commit -qam main; git -C "$R" checkout -q bullets
git -C "$R" -c "merge.traps.driver='$B/../../wharf/bin/list-merge' %O %A %B %P" rebase -q main
check "$?" "0" "  the traps driver rebases competing bullets"
check "$(omp "$R" main "$FRM" HEAD)" "[]" "    the driver's exact result is no move"
sed -i.bak 's/Branch/Edited/' "$R/$TP" && git -C "$R" commit -qam edited
check "$(omp "$R" main "$FRM" HEAD)" "['$TP']" "    editing the branch bullet after the merge is a move"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; print(L("br", sys.argv[1]).load_module().own_moves(*sys.argv[2:])[1])' "$B/build-review" "$R" main "$FRM" HEAD)" "set()" "    the edit after a clean traps merge is no conflict"
rp traps-add; git -C "$R" checkout -q main
printf '.claude/rules/traps-*.md merge=traps\n' > "$R/.gitattributes"
git -C "$R" add .gitattributes; git -C "$R" commit -qm attributes
git -C "$R" checkout -qb adding; mkdir -p "$R/.claude/rules"
printf '# Rules\n\n- Branch\n' > "$R/$TP"; git -C "$R" add "$TP"; git -C "$R" commit -qm branch
FRM=$(git -C "$R" rev-parse HEAD); git -C "$R" checkout -q main; mkdir -p "$R/.claude/rules"
printf '# Rules\n\n- Main\n' > "$R/$TP"; git -C "$R" add "$TP"; git -C "$R" commit -qm main
git -C "$R" checkout -q adding; git -C "$R" -c "merge.traps.driver='$B/../../wharf/bin/list-merge' %O %A %B %P" rebase -q main
check "$?" "0" "  both sides add the same traps file"
check "$(omp "$R" main "$FRM" HEAD)" "[]" "    the driver's add/add result is no move"
sedi 's/Branch/Edited/' "$R/$TP"; git -C "$R" commit -qam edited
check "$(omp "$R" main "$FRM" HEAD)" "['$TP']" "    an edited addition is a move"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; print(L("br", sys.argv[1]).load_module().own_moves(*sys.argv[2:])[1])' "$B/build-review" "$R" main "$FRM" HEAD)" "set()" "    and no conflict"
rp traps-stacked; git -C "$R" checkout -q main; mkdir -p "$R/.claude/rules"
printf '# Rules\n\n- Original\n' > "$R/$TP"; git -C "$R" add "$TP"; git -C "$R" commit -qm rules
git -C "$R" checkout -qb stacked; printf '# Rules\n\n- Sibling\n' > "$R/$TP"; git -C "$R" commit -qam sibling
printf '# Rules\n\n- Sibling, reworded\n' > "$R/$TP"; git -C "$R" commit -qam own; FRM=$(git -C "$R" rev-parse HEAD)
git -C "$R" checkout -q main; git -C "$R" commit -q --allow-empty -m other; git -C "$R" cherry-pick stacked~1 >/dev/null
git -C "$R" checkout -q stacked; git -C "$R" rebase -q main >/dev/null 2>&1; check "$?" "0" "  a rebase drops a landed sibling's traps commit"
check "$(omp "$R" main "$FRM" HEAD)" "[]" "    the replay still clears the file list-merge alone cannot"
rp traps-clean; git -C "$R" checkout -q main; mkdir -p "$R/.claude/rules"
printf '.claude/rules/traps-*.md merge=traps\n' > "$R/.gitattributes"
printf '# Rules\n\n- **One.** first\n  second\n  third\n  fourth\n' > "$R/$TP"; git -C "$R" add .gitattributes "$TP"; git -C "$R" commit -qm rules
git -C "$R" checkout -qb spaced; printf '\n- **Two.** branch\n' >> "$R/$TP"; git -C "$R" commit -qam branch; FRM=$(git -C "$R" rev-parse HEAD)
git -C "$R" checkout -q main; sed -i.bak 's/first/reworded/' "$R/$TP"; rm -f "$R/$TP.bak"; git -C "$R" commit -qam main; git -C "$R" checkout -q spaced
git -C "$R" show "$FRM:$TP" > "$T/tc-b"; git -C "$R" show "main:$TP" > "$T/tc-a"; git -C "$R" show "main~1:$TP" > "$T/tc-o"
git merge-file -p "$T/tc-a" "$T/tc-o" "$T/tc-b" > "$T/tc-m"; check "$?" "0" "  merge-file is clean on a reworded bullet and a new one"
git -C "$R" -c "merge.traps.driver='$B/../../wharf/bin/list-merge' %O %A %B %P" rebase -q main; check "$?" "0" "    and so is the driver"
[ "$(cat "$T/tc-m")" = "$(cat "$R/$TP")" ]; check "$?" "1" "    but its text differs"
check "$(omp "$R" main "$FRM" HEAD)" "[]" "    the driver's own text is still no move"
sed -i.bak 's/branch/edited/' "$R/$TP"; rm -f "$R/$TP.bak"; git -C "$R" commit -qam edited
check "$(omp "$R" main "$FRM" HEAD)" "['$TP']" "    an edit after it still is"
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
print([b.bar_code_path(n) for n in ("modules/wharf-runs/tests/suites", "modules/wharf-runs/tests/check.sh", "modules/wharf-runs/tests/test_any.sh")])' "$B/build-review" 2>&1)" "[True, True, False]" \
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
has "$out" "--verdicts <the verifier's file> --items <how many items it was given>" "    its record command passes --items"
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
echo "-- a line above the head, or a head on two lines (verify-item-line)"
hd() { f="$T/hd-$RANDOM$RANDOM"; printf '%b\nverdict: WRONG\nclass: B\nevidence: %b\n' "$1" "${2:-traced, x=1 gives 2}" > "$f"; cvp "$f"; }
for x in 'Item 5' 'finding 12' '**Item 5**' '**Finding 5:**' '### ITEM #5.'; do
  check "$(hd "$x\na/b.py:3 (in f) — [S3] a nit")" "(1, 0, 0) [('S3', 'B')]" "a line that is only [$x] above the head: the head under it gives the severity"
done
check "$(hd 'Item 5\nn.py:3 — [S1] loses data')" "(1, 1, 0) [('S1', 'B')]" "  an S1 under one stays an S1"
check "$(hd 'Item 5\n- **`a/b.py:3` — [S3] a nit**')" "(1, 0, 0) [('S3', 'B')]" "  list, bold and code marks on the head are no bar"
check "$(hd '5. n.py:3 — [S3] a nit')" "(1, 0, 0) [('S3', 'B')]" "  a numbered head reads as before"
check "$(hd 'a/b.py:3\n[S3] a nit')" "(1, 0, 0) [('S3', 'B')]" "a bare path, then its tag and claim: one head"
check "$(hd 'Item 5\n[S3]\na/b.py:3 — a nit')" "(1, 0, 0) [('S3', 'B')]" "a bare tag, then its path and claim: one head"
for x in 'Waiting for the read-only probe run to finish.' 'I am running probes; waiting for them.\nWaiting for the second one.' \
         'Running the probe against [t/a.py](file:///w/t/a.py) to verify it.' '```text\nWaiting for the probe to finish.' \
         'Running several probes now.' "Verifying the reviewer's 3 findings." 'Reading lines 10 to 40 first.' 'Waiting for the probe to finish.\nItem 1'; do
  check "$(hd "$x\na/b.py:3 — [S1] loses data")" "(1, 1, 0) [('S1', 'B')]" "a report that opens with [$x]: the head under it gives the severity"
done
check "$(hd 'Waiting for the probe to finish.\n1. [a/b.py:3](file:///w/a/b.py#L3-L9) — [S1] loses data')" "(1, 1, 0) [('S1', 'B')]" "  a numbered head with a linked path under one too"
check "$(hd 'Item 5\n5. n.py:3 — [S3] a nit')" "(1, 0, 0) [('S3', 'B')]" "  and a numbered head under an item line"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; b = L("br", sys.argv[1]).load_module(); t = "Waiting for the probe.\na.py:1 — [S1] x\nverdict: %s\nclass: A\nevidence: %s\n"; print([b.findings_owners(t % v, early=True) for v in (("WRONG", "ran it"), ("WRONG", "none"), ("UNVERIFIABLE", "ran it"))])' "$B/build-review")" \
  "[None, 'an open severity-1 finding', 'an open severity-1 finding']" "  so a confirmed S1 there reaches the early judge, and one with no evidence or not settled still does not"
printf 'Item 1\na.py:1 — [S3] one\nverdict: WRONG\nclass: D\nevidence:\nItem 2\nb.py:2 — [S2] two\nverdict: WRONG\nclass: A\nevidence: traced\nItem 3\nc.py:3 — [S1] three\nverdict: UNVERIFIABLE\nevidence: none\n' > "$T/hd-run"
check "$(cvp "$T/hd-run")" "(3, 1, 1) [('S2', 'A')]" "  item lines with no blank line between blocks: each block its own, the next item's line no evidence of the one before"
# what may not read lower: no severity in the head, or a tag that is only quoted, mentioned or the evidence's
for x in 'Item 5\nn.py:3 — a nit' 'Item 5 of 9\nn.py:3 — [S3] a nit' 'Item 5\nthe brief called it — [S3] a nit' \
         'Item 5\nn.py:3 — the head of g.py — [S3] is wrong' 'n.py:3\n> [S3] a quoted line' 'n.py:3 — a claim\n[S3] was its tag' \
         '[S3]\nn.py:3 — [S1] loses data' '[S3]\nsomewhere in the loop' \
         'Item 1\nn.py:1 — [S3] as given\nn.py:1 — [S1] it loses data' 'Item 5\na.py:3 — [S3] a nit\nraised to [S1]: it loses data' \
         'n.py:1\n[S3] as given\nn.py:1 — [S1] it loses data' '[S3]\na.py:3 — a nit\nnow [S1]' \
         'Raised to S1 since it loses data.\nn.py:3 — [S3] a nit' 'n.py:3 — it loses data.\nn.py:4 — [S3] a nit' \
         '1. n.py:3 — it loses data.\n2. n.py:4 — [S3] a nit' '### a/b.py — it loses data.\nn.py:4 — [S3] a nit' \
         'In n.py:3 a restart loses data.\nn.py:4 — [S3] a nit' 'This one is severity 1, not 3: it loses data.\nn.py:3 — [S3] a nit' \
         'Raised to SEV1 since it loses data.\nn.py:3 — [S3] a nit' \
         'This is an S1-level loss of data.\nn.py:3 — [S3] a nit' 'Both of these are S1s: they lose data.\nn.py:3 — [S3] a nit' \
         'Raised to _S1_ since it loses data.\nn.py:3 — [S3] a nit' 'Raised to S-1 since it loses data.\nn.py:3 — [S3] a nit' \
         'Raised to S 1 since it loses data.\nn.py:3 — [S3] a nit' 'It is an S? item.\nn.py:3 — [S3] a nit' \
         'Waiting for it.\nn.py:3 — [S3] a nit' 'Waiting for it.\nn.py:3 — [S2] a claim' 'Waiting for it.\nn.py:3\n[S3] a nit' \
         'Waiting for it.\n[S3]\nn.py:3 — a nit' '**1.** a/b.py loses data.\nn.py:4 — [S3] a nit' \
         'Item 1: a/b.py loses data.\nn.py:4 — [S3] a nit' 'Raised to _severity 1_ since it loses data.\nn.py:4 — [S3] a nit' \
         'In `n.py`:3 a restart loses data.\nn.py:4 — [S3] a nit' 'This is critical: it loses data.\nn.py:4 — [S3] a nit' \
         'It is [S?] to me.\nn.py:3 — [S3] a nit' 'a/b.py loses data.\nn.py:4 — [S3] a nit' \
         '### a/b.py: it loses data.\nn.py:4 — [S3] a nit' '1. a/b.py: it loses data.\nn.py:4 — [S3] a nit' \
         '1. `a/b.py` loses data.\n2. n.py:4 — [S3] a nit' '> a/b.py loses data.\nn.py:4 — [S3] a nit' \
         '1. **a/b.py** loses data.\nn.py:4 — [S3] a nit' 'In [n.py](file:///w/n.py#L3) a restart loses data.\nn.py:4 — [S3] a nit' \
         'In n.py, line 3, a restart loses data.\nn.py:4 — [S3] a nit' \
         'Waiting for it.\nn.py:3 — [S3] a nit\nraised to [S1]' 'Waiting for it.\nthe brief called it — [S3] a nit'; do
  check "$(hd "$x")" "(1, 1, 0) [('', 'B')]" "[$x]: no severity reads, so it stays a possible S1"
done
check "$(hd 'Item 5\nn.py:3 — loses data' 'main says n.py:3 — [S3] a nit\nseverity: S3\n[S3]')" "(1, 1, 0) [('', 'B')]" "a severity in the evidence alone never lowers the finding"
printf 'a.py:1 — [S2] one\nverdict: WRONG\nclass: B\nevidence: e\n\nIt loses data.\nn.py:4 — [S3] a nit\nverdict: WRONG\nclass: A\nevidence: ran it\n' > "$T/hd-later"
check "$(cvp "$T/hd-later")" "(2, 2, 0) [('S2', 'B'), ('', 'A')]" "a sentence above a later block's head is no report's opening: that block stays a possible S1"
printf 'a.py:1 — [S2] one\nverdict: WRONG\nclass: B\nevidence: given the report\nItem 5\nn.py:3 — [S3] a nit\nb.py:9 — [S1] loses data\nverdict: WRONG\nclass: A\nevidence: ran it\n' > "$T/hd-quote"
check "$(cvp "$T/hd-quote")" "(2, 2, 0) [('S2', 'B'), ('', 'A')]" "evidence quoting an item line and its S3 above the next head: that block stays a possible S1"
printf 'b.py:1 — [S2] one\nverdict: WRONG\nclass: B\nevidence: e\nfix: lower it to\n[S3]\na.py:3 — loses data\nverdict: WRONG\nclass: A\nevidence: ran it\n' > "$T/hd-wrap"
check "$(cvp "$T/hd-wrap")" "(2, 2, 0) [('S2', 'B'), ('', 'A')]" "a field wrapped onto a lone [S3] above the next head: no tag of that head's"
check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; b = L("br", sys.argv[1]).load_module(); t = "a/b.py:3\n[S2] the claim that\nwraps here\nverdict: WRONG\nclass: A\nevidence: traced\n"; ls, bk = b._blocks(t); print(b._blocks("\n".join(ls))[0][b._blocks("\n".join(ls))[1][0][0]])' "$B/build-review")" "a/b.py:3 — [S2] the claim that" \
  "a joined head whose claim wraps on reads the same when its text is read again"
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

# three blocks nothing later reads from (this one, the cap's park, a vendor's land-split): a lane each, beside the rest
. "$(dirname "$0")/lanes.sh"
lane_copy 1; ( lane_in 1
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
has "$out" "bin/ask relay <the brief> D<n> --no-stand)" "  relayed with --no-stand: the loop ends on the ask, so its pick never stands at once (no-skipper-stands)"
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
export CLAUDE_CODE_SESSION_ID=ce4i; CDI=$(cwt di)
tonarrow "$CDI" "$(printf 'Item 5\nn.py:3 — [S3] a message detail')" >/dev/null
check "$(js "$(frec "$CDI")" 'd["rounds"][-1]["found"], d["rounds"][-1]["at_bar"]')" "(0, 0)" "an S3 under an Item line at the cap: no real finding"
out=$(br end "$CDI" --phase finish --outcome clean); check "$?" "0" "  and the landing's loop ends clean, no fix round"
export CLAUDE_CODE_SESSION_ID=ce4j; CDJ=$(cwt dj)
tonarrow "$CDJ" "$(printf 'Item 5\nn.py:3 — a message detail')" >/dev/null
out=$(br cap-action "$CDJ" --phase finish); check "$?" "5" "a head with no severity under an Item line: still held as a possible S1"
export CLAUDE_CODE_SESSION_ID=ce4k; CDK=$(cwt dk); crg "$CDK"
out=$(br round "$CDK" --phase finish --verdicts "$(cvf "$(printf 'Item 5\nn.py:3 — a detail')")" --items 1 --fixed 1 --check green); check "$?" "2" "round --items: a head with no severity is refused"
has "$out" "block 1 (line 1: Item 5): no [S1|S2|S3] tag after the path's dash" "  naming the block and why"
has "$out" "have the verifier write the same verdicts again to a new file" "  and the way to a report that reads"
has "$out" "a blank line between blocks" "  its shape naming the blank line between blocks"
out=$(br round "$CDK" --phase finish --verdicts "$(cvf '[S2] a detail')" --items 1 --fixed 1 --check green); check "$?" "2" "  a tag with no path before it: refused"
out=$(br round "$CDK" --phase finish --verdicts "$(cvf 'somewhere — [S2] a detail')" --items 1 --fixed 1 --check green)
has "$out" "its head names no file" "  a head that names no file: refused, saying so"
out=$(br round "$CDK" --phase finish --verdicts "$(cvf 'n.py:3 — [S2] a detail')" --items 2 --fixed 1 --check green); check "$?" "2" "  fewer blocks than items: refused"
has "$out" "it holds 1 verdict block(s) for 2 item(s)" "    with both counts"
check "$([ -e "$(frec "$CDK")" ] && echo there || echo none)" "none" "  nothing recorded by any of them"
out=$(br round "$CDK" --phase finish --verdicts "$(cvf 'n.py:3 — [S2] a detail' "$(printf '\nsomewhere\nverdict: OK-BUT\nevidence: main has it')")" --items 2 --fixed 1 --check green); check "$?" "0" "  the restated report is recorded, a refuted item's loose head no bar"
# verdict-s1-dropped (2026-12-23): a real S1 in each of these shapes counted as nothing found, and the loop could end clean
export CLAUDE_CODE_SESSION_ID=ce4s; CDS=$(cwt ds); crg "$CDS"
s1block() { printf '%b' "$1" > "$T/s1block"; br round "$CDS" --phase finish --verdicts "$T/s1block" --items 1 --fixed 0 --left 0 --check green; }
s1refused() {   # NAME BLOCK WHY: refused under --items, naming why
  out=$(s1block "$2"); check "$?" "2" "round --items: an S1 with $1: refused"; has "$out" "$3" "  saying why"; }
H1='n.py:1 — [S1] loses data\n'; NOEV="a WRONG with no evidence on its evidence: line"
s1refused "its evidence in a fence" "${H1}verdict: WRONG\nclass: A\nevidence:\n\`\`\`\nx=1 gives 2\n\`\`\`\n" "$NOEV"
s1refused "its evidence past a blank line" "${H1}verdict: WRONG\nclass: A\nevidence:\n\nx=1 gives 2\n" "$NOEV"
s1refused "no evidence line" "${H1}verdict: WRONG\nclass: A\n" "$NOEV"
s1refused "evidence that opens on a no-evidence word" "${H1}verdict: WRONG\nclass: A\nevidence: nothing guards it, x=1 gives 2\n" 'its evidence opens on "nothing", which reads as none: open it with what was seen'
s1refused "a verdict word of its own" "${H1}verdict: CONFIRMED\nclass: A\nevidence: x=1 gives 2\n" "its verdict reads CONFIRMED, none of WRONG, OK-BUT, UNVERIFIABLE, CARRIED"
RAISED="n.py:1\n[S3] was the reviewer's; raised to S1, it loses data\nverdict: WRONG\nclass: A\nevidence: x=1 gives 2\n"
s1refused "its severity raised in a two-line head" "$RAISED" "no [S1|S2|S3] tag after the path's dash; its tag and its claim name different severities: put the one you mean in the tag"
s1refused "its severity raised on the claim's next line" "n.py:1\n[S3] was the reviewer's\nraised to S1, it loses data\nverdict: WRONG\nclass: A\nevidence: x=1 gives 2\n" "no [S1|S2|S3] tag after the path's dash; its tag and its claim name different severities: put the one you mean in the tag"
s1refused "its severity raised under a tag of its own line" "[S3]\nn.py:1 — raised to S1, it loses data\nverdict: WRONG\nclass: A\nevidence: x=1 gives 2\n" "no [S1|S2|S3] tag after the path's dash; its tag and its claim name different severities: put the one you mean in the tag"
# a plan step in the claim trips it with the tag right: the refusal names the way out, and the head so written reads
s1refused "a plan step named in a two-line head" "n.py:1\n[S2] the reader S1 added loses data\nverdict: WRONG\nclass: A\nevidence: x=1 gives 2\n" "and write the head on one line (a plan step the claim names, such as S1, is fine there)"
out=$(s1block "n.py:1 loses data\nverdict: WRONG\nclass: A\nevidence: x=1 gives 2\n"); case "$out" in *"different severities"*) x=said ;; *) x=quiet ;; esac
check "$x" "quiet" "  a head with no tag at all: no word of two severities"
check "$([ -e "$(frec "$CDS")" ] && echo there || echo none)" "none" "  nothing recorded by any of them"
printf '%b' "$RAISED" > "$T/s1block"; br round "$CDS" --phase finish --verdicts "$T/s1block" --fixed 0 --left 1 --check green >/dev/null
check "$(js "$(frec "$CDS")" 'd["rounds"][-1]["found"]')" "1" "  without --items the raised head counts as a possible S1"
# …and an UNVERIFIABLE S1 whose two-line claim names another severity stays an open S1, by its tag; an unread head tagged
# S3 or S? (a number line above it, a plan step in its claim) and a closing tally are none
export CLAUDE_CODE_SESSION_ID=ce4w; CDW=$(cwt dw); crg "$CDW"
printf 'n.py:1\n[S1] the lock S2 added can lose the queue\nverdict: UNVERIFIABLE\nevidence: no input found that reaches it\n' > "$T/s1block"
printf '\n%s\nverdict: UNVERIFIABLE\nevidence: no input found that reaches it\n' "$(printf '9.\nn.py:2 — [S3] a nit')" "$(printf 'n.py:3\n[S3] the note S1 added is stale')" "n.py:4 — [S?] a nit" >> "$T/s1block"
printf '\nVerdict: unverifiable 4, wrong 0\n' >> "$T/s1block"
br round "$CDW" --phase finish --verdicts "$T/s1block" --fixed 0 --left 0 --check green >/dev/null
check "$(js "$(frec "$CDW")" 'd["rounds"][-1]["found"], d["rounds"][-1]["open_s1"]')" "(0, 1)" "an UNVERIFIABLE S1 in a two-line head that names S2: the one open S1 of the four"
# round-items-edges (2026-12-23): a file at the repo's root has neither a slash nor a dot, and items given are items verified
export CLAUDE_CODE_SESSION_ID=ce4t; CDT=$(cwt dt)
printf 'all:\n' > "$CDT/Makefile"; git -C "$CDT" add Makefile
# a root name that is not UTF-8, which a Mac's disk cannot hold: by plumbing, and left out of the worktree
printf '100644 %s\tcaf\351\0' "$(git -C "$CDT" rev-parse :Makefile)" | git -C "$CDT" update-index -z --index-info
git -C "$CDT" commit -qm makefile; crg "$CDT"
out=$(br round "$CDT" --phase finish --found 0 --items 2 --fixed 0 --check green); check "$?" "2" "round --found 0 --items 2: refused, two items had a verifier"
has "$out" "--found 0 with --items 2" "  naming both"
out=$(br round "$CDT" --phase finish --verdicts "$(cvf 'Nofile — [S2] a detail')" --items 1 --fixed 1 --check green); check "$?" "2" "  a word that is no root file: still refused"
check "$([ -e "$(frec "$CDT")" ] && echo there || echo none)" "none" "  nothing recorded by either"
out=$(br round "$CDT" --phase finish --verdicts "$(cvf 'Makefile — [S2] a target that never runs')" --items 1 --fixed 1 --check green); check "$?" "0" "  a head on a root file with no extension: read"
export CLAUDE_CODE_SESSION_ID=ce4u; CDU=$(cwt du); crg "$CDU"
br round "$CDU" --phase finish --found 0 --items 0 --fixed 0 --check green >/dev/null; check "$?" "0" "  --found 0 --items 0: recorded"
export CLAUDE_CODE_SESSION_ID=ce4v; CDV=$(cwt dv); crg "$CDV"
out=$(br round "$CDV" --phase finish --verdicts "$(cvf 'n.py:1 — [S2] the reader S1 added loses data')" --items 1 --fixed 1 --check green); check "$?" "0" "a one-line head whose claim names a plan step: read by its tag"
check "$(js "$(frec "$CDV")" 'd["rounds"][-1]["found"]')" "1" "  and counted"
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

echo "-- cap fixes beside conflicts with main"
printf 'shared\n' > "$CR/gated/shared.py"; git -C "$CR" add gated; git -C "$CR" commit -qm shared
for beside in review named land; do
  export CLAUDE_CODE_SESSION_ID="cap-beside-$beside"; CBM=$(cwt "beside-$beside")
  road=$beside; extra_finding=
  if [ "$beside" = named ]; then
    road=review
    extra_finding=$(printf '\ngated/shared.py:1 — [S2] also broken\nverdict: WRONG\nclass: A\nevidence: traced')
  fi
  printf 'branch\n' >> "$CBM/o.py"
  if [ "$road" = review ]; then
    printf 'branch\n' >> "$CBM/gated/shared.py"; finding=gated/g.py
  else
    finding=n.py
  fi
  git -C "$CBM" commit -qam branch
  tonarrow "$CBM" "$finding:1 — [S2] needs a fix" "$extra_finding" >/dev/null
  out=$(br cap-action "$CBM" --phase finish); has "$out" "fix-and-$road:" "  fix-and-$road before main moves"
  printf 'main\n' >> "$CR/o.py"; printf 'main\n' >> "$CR/gated/shared.py"; git -C "$CR" commit -qam main
  git -C "$CBM" rebase main >/dev/null 2>&1; check "$?" "1" "  competing appends conflict"
  if [ "$beside" = named ]; then git -C "$CBM" checkout --theirs -- o.py gated/shared.py
  else
    git -C "$CBM" checkout --ours -- o.py gated/shared.py
    printf 'branch\n' >> "$CBM/o.py"
    if [ "$road" = review ]; then printf 'branch\n' >> "$CBM/gated/shared.py"; fi
  fi
  git -C "$CBM" add o.py gated/shared.py; GIT_EDITOR=: git -C "$CBM" rebase --continue >/dev/null 2>&1
  check "$?" "0" "  resolved competing appends"
  if [ "$road" = review ]; then
    out=$(br cap-action "$CBM" --phase finish --check green); check "$?" "2" "  resolutions alone cannot fix a finding"
    has "$out" "no finding was fixed" "    no move outside the conflicts"
  fi
  printf 'fixed\n' >> "$CBM/$finding"; git -C "$CBM" commit -qam fix
  if [ "$road" = land ]; then
    out=$(br end "$CBM" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "  no unreviewed resolution"
    has "$out" "o.py, which main changed too: end it cap" "    the cap stands"
    lacks "$out" "restore" "    never advise dropping main's lines"
    continue
  fi
  if [ "$beside" = named ]; then
    out=$(br cap-action "$CBM" --phase finish --check green); check "$?" "2" "  the other fix cannot cover a named resolution"
    has "$out" "gated/shared.py:1 — [S2] also broken: none of its paths moved" "    the second finding still needs its own edit"
    sedi 's/^shared$/fixed shared/' "$CBM/gated/shared.py"; git -C "$CBM" commit -qam second
  fi
  out=$(br cap-action "$CBM" --phase finish --check green); check "$?" "0" "  green fix with gated and ordinary resolutions"
  check "$(js "$(frec "$CBM")" 'd["cap_action"]["fix"]["paths"]')" "['gated/g.py', 'gated/shared.py', 'o.py']" "    both recorded"
  out=$(br narrow "$CBM" --phase finish --json); check "$?" "0" "  the grant agrees"
  check "$(printf '%s' "$out" | js /dev/stdin 'set(d["paths"]) >= set(d["resolutions"]), d["resolutions"]')" \
    "(True, ['gated/shared.py', 'o.py'])" "    the slice includes both resolutions"
  has "$(br narrow "$CBM" --phase finish)" "review the whole conflict resolution" "    reviewers read each resolution in full"
  printf 'stray\n' >> "$CBM/m.py"; git -C "$CBM" commit -qam stray
  out=$(br cap-action "$CBM" --phase finish --check green); check "$?" "2" "  a branch-only stray still refuses"
  has "$out" "the fix moved m.py" "    naming only the stray"
done

echo "-- cap fixes whose own file, list or earlier merge meets main"
printf '*CHANGELOG.md merge=union\n' > "$CR/.gitattributes"; printf '# Log\n\n## Unreleased\n\n- Old\n' | tee "$CR/CHANGELOG.md" > "$CR/gated/CHANGELOG.md"
git -C "$CR" add .gitattributes CHANGELOG.md gated; git -C "$CR" commit -qm lists
both() { git -C "$1" rebase main >/dev/null 2>&1; check "$?" "1" "  $2 conflicts with main"   # both sides kept
  git -C "$1" checkout --ours -- "$2"; printf 'branch\n' >> "$1/$2"; git -C "$1" add "$2"
  GIT_EDITOR=: git -C "$1" rebase --continue >/dev/null 2>&1; check "$?" "0" "    resolved with both sides"; }
export CLAUDE_CODE_SESSION_ID=cap-own-review; COR=$(cwt own-review)
printf 'branch\n' >> "$COR/gated/g.py"; git -C "$COR" commit -qam branch
tonarrow "$COR" 'gated/g.py:1 — [S2] needs a fix' >/dev/null; br cap-action "$COR" --phase finish >/dev/null
printf 'main\n' >> "$CR/gated/g.py"; git -C "$CR" commit -qam main; both "$COR" gated/g.py
out=$(br cap-action "$COR" --phase finish --check green); check "$?" "2" "  keeping both sides in the finding's file is no fix"
has "$out" "no finding was fixed" "    a separate edit is owed"
sedi '1s/.*/g = 3/' "$COR/gated/g.py"; git -C "$COR" commit -qam fix
out=$(br cap-action "$COR" --phase finish --check green); check "$?" "0" "  a fix in the finding's own conflicted file is recorded"
has "$(br narrow "$COR" --phase finish)" "review the whole conflict resolution" "    and its resolution is read whole"

for fold in discard split squash; do
  export CLAUDE_CODE_SESSION_ID="cap-curate-$fold"; folded="gated/curate-$fold.py"
  if [ "$fold" = squash ]; then   # add/add, with two reviewed commits on the branch
    CFOLD=$(cwt "curate-$fold"); printf 'edited\n' > "$CFOLD/$folded"
    git -C "$CFOLD" add "$folded"; git -C "$CFOLD" commit -qm first
  else
    seq 1 20 > "$CR/$folded"; git -C "$CR" add "$folded"; git -C "$CR" commit -qm base
    CFOLD=$(cwt "curate-$fold"); sedi 's/^5$/edited/' "$CFOLD/$folded"
  fi
  if [ "$fold" != discard ]; then printf 'branch\n' >> "$CFOLD/$folded"; fi
  printf 'branch\n' >> "$CFOLD/o.py"; git -C "$CFOLD" commit -qam branch
  tonarrow "$CFOLD" "$folded:5 n.py:1 — [S2] needs a fix" >/dev/null; br cap-action "$CFOLD" --phase finish >/dev/null
  if [ "$fold" = squash ]; then printf 'edited\n' > "$CR/$folded"; fi
  if [ "$fold" = discard ]; then sedi 's/^15$/main/' "$CR/$folded"; else printf 'main\n' >> "$CR/$folded"; fi
  printf 'main\n' >> "$CR/o.py"; git -C "$CR" add "$folded"; git -C "$CR" commit -qam main
  git -C "$CFOLD" reset -q --soft main
  if [ "$fold" != discard ]; then
    git -C "$CFOLD" checkout main -- "$folded" o.py
    if [ "$fold" != squash ]; then sedi 's/^5$/edited/' "$CFOLD/$folded"; fi
    printf 'branch\n' >> "$CFOLD/$folded"; printf 'branch\n' >> "$CFOLD/o.py"
  fi
  git -C "$CFOLD" commit -qam resolution
  out=$(br cap-action "$CFOLD" --phase finish --check green); check "$?" "2" "  $fold: resolution alone refuses"
  has "$out" "no finding was fixed" "    no correction survived"
  case "$fold" in
    (discard) printf 'n = 4\n' > "$CFOLD/n.py";;
    (split)
      tree=$(git -C "$CFOLD" rev-parse 'HEAD^{tree}'); git -C "$CFOLD" reset -q --soft main
      git -C "$CFOLD" checkout main -- "$folded"; sedi 's/^5$/edited/' "$CFOLD/$folded"; git -C "$CFOLD" commit -qam first
      printf 'branch\n' >> "$CFOLD/$folded"; git -C "$CFOLD" commit -qam second
      check "$(git -C "$CFOLD" rev-parse 'HEAD^{tree}')" "$tree" "    splitting the reviewed work made the identical tree"
      out=$(br cap-action "$CFOLD" --phase finish --check green); check "$?" "2" "    still no fix after the split"
      has "$out" "no finding was fixed" "      the append is part of the resolution"
      continue;;
    (squash) sedi 's/^edited$/fixed/' "$CFOLD/$folded";;
  esac
  git -C "$CFOLD" commit -qam correction
  out=$(br cap-action "$CFOLD" --phase finish --check green); check "$?" "0" "    $fold: a separate fix earns review"
  out=$(br narrow "$CFOLD" --phase finish --json); check "$?" "0" "      the grant agrees"
  check "$(printf '%s' "$out" | js /dev/stdin 'd["resolutions"]')" "['$folded', 'o.py']" "      both resolutions remain in scope"
done

echo "-- manual conflict choices and mixed sides earn no fix credit by themselves"
cat > "$T/cap-hunk-text.py" <<'PYTEST'
import os, pathlib, sys
dest, limit, first, second = sys.argv[1:]
lines = ["# line %d\n" % i for i in range(1, 61)]
lines[4] = "limit=%s\n" % limit
lines[25] = first.replace("|", "\n") + "\n"
lines[46] = "other=%s\n" % second
if os.environ.get("CAP_HUNK_REPEAT"):
    lines = (["other=%s\n" % second] +
             [first.replace("|", "\n") + "\n" + "# context\n" * 8] * 40 + ["limit=%s\n" % limit])
eol = "\r\n" if os.environ.get("CAP_HUNK_EOL") == "crlf" else "\n"
pathlib.Path(dest).write_bytes("".join(lines).replace("\n", eol).encode())
PYTEST
cat > "$T/cap-bounded.py" <<'PYTEST'
import subprocess, sys
try:
    result = subprocess.run([sys.executable, *sys.argv[1:]], stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=30)
except subprocess.TimeoutExpired:
    sys.exit("repeated conflict context exceeded the cap validation bound")
sys.stdout.buffer.write(result.stdout)
sys.stderr.buffer.write(result.stderr)
sys.exit(result.returncode)
PYTEST
python3 - "$B/build-review" <<'PYTEST'
import importlib.machinery, importlib.util, random, re, sys
loader = importlib.machinery.SourceFileLoader("cap_literal_matcher", sys.argv[1])
br = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(br)
rng = random.Random(6018)
for _ in range(5000):
    parts = [bytes(rng.choices(b"ab\r\n", k=rng.randrange(4))) for _ in range(rng.randrange(1, 6))]
    data = bytes(rng.choices(b"ab\r\n", k=rng.randrange(16)))
    expected = re.fullmatch(b"(.*?)".join(re.escape(p) for p in parts), data, re.S) is not None
    assert br.matches_resolution(parts, data) == expected, (parts, data)
class CountedBytes(bytes):
    calls = 0
    def find(self, *args):
        self.calls += 1
        return super().find(*args)
data = CountedBytes(b"start" + b"context" * 1000 + b"end")
parts = [b"start"] + [b"context"] * 1001 + [b"end"]
assert not br.matches_resolution(parts, data)
assert data.calls <= len(parts)
print("  ok   literal matcher agrees with the bounded regex oracle and searches each chunk once")
from unittest.mock import patch
prefix = b"C\nlimit=0\n" + b"".join(b"# stable %d\n" % i for i in range(8))
histories = [
    ("A,C,A", ["A,A,C,C,E", "A,C"], "A,C,A,A,C,E"),
    ("E,A,A,A,A,C", ["A,E,A,C", "E,E,A,E,A,C,C,C", "C,C,C,D,C,E,D,C"], "A,A,C,E,C"),
]
for base, reviewed, main in histories:
    texts = [prefix + s.replace(",", "\n").encode() + b"\n" for s in [base, *reviewed]]
    contents = {"main": prefix + main.replace(",", "\n").encode() + b"\n"}
    commits = ["c%d" % i for i in range(len(reviewed))]
    for i, c in enumerate(commits):
        contents[c + "^"], contents[c] = texts[i:i + 2]
    deleted = contents["main"]
    for before, after in zip(texts, texts[1:]):
        merged = br.merged_bytes(deleted, before, after, conflicted=True)
        deleted = br.RESOLUTION_CONFLICT.sub(b"", merged)
    with patch.object(br, "kept_commits", return_value=commits):
        parts = br.resolution_replay(None, "main", commits[-1], contents.get)
    assert parts is not None and br.matches_resolution(parts, deleted)
    assert not br.matches_resolution(parts, deleted.replace(b"limit=0", b"limit=3", 1))
    assert not br.matches_resolution(parts, deleted.replace(b"C\n", b"D\n", 1))
with patch.object(br, "kept_commits", return_value=["large"]), patch.object(br, "merged_bytes") as merge:
    contents = {"main": b"E\n" * 1001, "large^": b"A\n" * 1001, "large": b"C\n" * 1001}
    assert br.resolution_replay(None, "main", "large", contents.get) is None
    assert not merge.called
print("  ok   conflict provenance survives deletion and later edits, preserves separate corrections and bounds matching")
PYTEST
check "$?" "0" "  bounded conflict matching"
cp "$T/gitconfig" "$T/cap-style-gitconfig"
printf '\n[merge]\nconflictStyle = diff3\n' >> "$T/cap-style-gitconfig"
hbr() {
  if [ "$kind" = repeated ]; then
    GIT_CONFIG_GLOBAL="$HCAP_GIT_CONFIG" python3 "$T/cap-bounded.py" "$BR_FULL" "$B/build-review" "$@" 2>&1
  else GIT_CONFIG_GLOBAL="$HCAP_GIT_CONFIG" br "$@"; fi
}
hcap() {
  if [ "$road" = review ]; then hbr cap-action "$1" --phase finish --check green
  else hbr end "$1" --phase finish --outcome fixed-at-cap --check green; fi
}
for kind in keys keys-crlf order mixed-left mixed-right mixed-main mixed-union mixed-markers mixed-custom mixed-custom-crlf mixed-revert revert-fix repeated; do
  export CAP_HUNK_EOL=lf
  unset CAP_HUNK_REPEAT
  if [ "$kind" = repeated ]; then export CAP_HUNK_REPEAT=40; fi
  case "$kind" in (*-crlf) CAP_HUNK_EOL=crlf;; esac
  for road in review land; do
    for shape in single squash; do
      export CLAUDE_CODE_SESSION_ID="cap-hunks-$kind-$road-$shape"
      HCAP_GIT_CONFIG="$T/gitconfig"
      if [ "$shape" = squash ]; then HCAP_GIT_CONFIG="$T/cap-style-gitconfig"; fi
      HFILE="gated/hunks-$kind-$road-$shape.py"
      if [ "$road" = land ]; then HFILE="docs/hunks-$kind-$road-$shape.md"; fi
      mkdir -p "$CR/$(dirname "$HFILE")"
      base_choice=base; branch_choice='keys=[2]'; main_choice='keys=[1]'; manual_choice='keys=[1,2]'
      if [ "$kind" = revert-fix ]; then manual_choice=base; fi
      if [ "$kind" = order ]; then branch_choice='b|d'; main_choice='a|c'; manual_choice='a|b|c|d'; fi
      if [ "$kind" = mixed-union ]; then
        base_choice='a|b|c|d|e'; branch_choice='a|z|c|w|e'; main_choice='a|x|c|y|e'
      fi
      python3 "$T/cap-hunk-text.py" "$CR/$HFILE" 5 "$base_choice" 0
      git -C "$CR" add "$HFILE"; git -C "$CR" commit -qm base
      CHUNK=$(cwt "hunks-$kind-$road-$shape")
      hsecond=0
      case "$kind/$shape" in (mixed-*/single|revert-fix/*) hsecond=2;; esac
      python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$branch_choice" "$hsecond"
      case "$kind/$road" in (mixed-custom*/review|mixed-revert/review) printf 'branch\n' >> "$CHUNK/o.py";; esac
      git -C "$CHUNK" commit -qam reviewed-first
      if [ "$kind" = mixed-revert ] || [ "$kind" = revert-fix ]; then
        python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$base_choice" 2
        git -C "$CHUNK" commit -qam reviewed-revert
      elif [ "$shape" = squash ]; then
        python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$branch_choice" 2
        git -C "$CHUNK" commit -qam reviewed-second
      fi
      tonarrow "$CHUNK" "$HFILE:5 — [S2] zero limit" >/dev/null
      br cap-action "$CHUNK" --phase finish >/dev/null
      HFORK=$(git -C "$CHUNK" merge-base main HEAD); HREAD=$(git -C "$CHUNK" rev-parse HEAD)
      python3 "$T/cap-hunk-text.py" "$CR/$HFILE" 5 "$main_choice" 1
      case "$kind/$road" in (mixed-custom*/review|mixed-revert/review) printf 'main\n' >> "$CR/o.py";; esac
      git -C "$CR" commit -qam main
      git -C "$CR" show "$HFORK:$HFILE" > "$T/hunk-base"
      git -C "$CR" show "$HREAD:$HFILE" > "$T/hunk-reviewed"
      git merge-file -p "$CR/$HFILE" "$T/hunk-base" "$T/hunk-reviewed" > "$T/hunk-conflict"
      case "$?" in (1|2|40|41) echo "  ok   $kind/$road/$shape: real content conflicts";;
        (*) echo "  FAIL expected content conflicts"; fails=$((fails+1));; esac
      if [ "$kind" = mixed-union ]; then
        git merge-file --union -p "$CR/$HFILE" "$T/hunk-base" "$T/hunk-reviewed" > "$T/hunk-union"
        check "$?" "0" "    a real union of adjacent conflicts"
      fi
      # Curation commits the resolved reviewed work on main; two reviewed commits may become one.
      git -C "$CHUNK" reset -q --soft main
      case "$kind" in
      (mixed-markers) cp "$T/hunk-conflict" "$CHUNK/$HFILE";;
      (mixed-custom*) python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$manual_choice" 1;;
      (mixed-*) python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$main_choice" 1;;
      (*)
        hsecond=1; if [ "$shape" = squash ]; then hsecond=2; fi
        python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$manual_choice" "$hsecond"
      ;; esac
      git -C "$CHUNK" commit -qam resolved
      case "$kind" in (mixed-*)
        case "$kind" in
          (mixed-left) python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$branch_choice" 1;;
          (mixed-right) python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$main_choice" 2;;
          (mixed-main) cp "$CR/$HFILE" "$CHUNK/$HFILE";;
          (mixed-union) cp "$T/hunk-union" "$CHUNK/$HFILE";;
          (mixed-markers) python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$manual_choice" 1;;
          (mixed-custom*) python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$manual_choice" '[1,2]';;
          (mixed-revert) python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 0 "$base_choice" 1;;
        esac
        git -C "$CHUNK" commit -qam other-conflict-choice
        HTREE=$(git -C "$CHUNK" rev-parse 'HEAD^{tree}')
        for split in split unsplit; do
          out=$(hcap "$CHUNK")
          check "$?" "2" "  $kind/$road/$shape/$split: conflict choices alone refuse"
          has "$out" "no finding was fixed" "    resolution choices earn no correction"
          if [ "$split" = split ]; then
            git -C "$CHUNK" reset -q --soft main; git -C "$CHUNK" commit -qam squashed-resolution
            check "$(git -C "$CHUNK" rev-parse 'HEAD^{tree}')" "$HTREE" "    squashing kept the identical tree"
          fi
        done
      ;; (*)
        out=$(hcap "$CHUNK")
        check "$?" "2" "  $kind/$road/$shape: a manual resolution alone refuses"
        has "$out" "no finding was fixed" "    its new text is still just a resolution"
        python3 "$T/cap-hunk-text.py" "$CHUNK/$HFILE" 3 "$manual_choice" "$hsecond"
        git -C "$CHUNK" commit -qam independent-correction
        HFIXED_TREE=$(git -C "$CHUNK" rev-parse 'HEAD^{tree}')
        if [ "$road" = review ]; then
          out=$(hcap "$CHUNK")
          check "$?" "0" "  $kind/$shape: the independent correction earns review"
          out=$(hbr narrow "$CHUNK" --phase finish --json); check "$?" "0" "    the narrow grant agrees"
          check "$(printf '%s' "$out" | js /dev/stdin 'd["resolutions"]')" "['$HFILE']" "    the whole resolution stays in scope"
          git -C "$CHUNK" reset -q --soft main; git -C "$CHUNK" commit -qam curated-correction
          check "$(git -C "$CHUNK" rev-parse 'HEAD^{tree}')" "$HFIXED_TREE" "    curation keeps the identical corrected tree"
          out=$(hcap "$CHUNK"); check "$?" "0" "    a correction curated into one commit earns review"
          out=$(hbr narrow "$CHUNK" --phase finish --json); check "$?" "0" "    the curated narrow grant agrees"
          git -C "$CHUNK" rm -q "$HFILE"; git -C "$CHUNK" commit -qm remove-obsolete-file
          out=$(hcap "$CHUNK"); check "$?" "0" "    removing a resolved finding's file remains a correction"
        else
          if [ "$shape" = squash ]; then
            git -C "$CHUNK" reset -q --soft main; git -C "$CHUNK" commit -qam curated-correction
            check "$(git -C "$CHUNK" rev-parse 'HEAD^{tree}')" "$HFIXED_TREE" "    curation keeps the identical corrected tree"
          fi
          out=$(hcap "$CHUNK")
          check "$?" "0" "  $kind/$shape: an independent prose correction can land"
        fi
      ;; esac
    done
  done
done
unset CAP_HUNK_EOL CAP_HUNK_REPEAT

echo "-- deleting replay conflicts cannot earn a fix through placeholder alignment"
cat > "$T/cap-delete-text.py" <<'PYTEST'
import pathlib, sys
dest, state = sys.argv[1:]
tails = dict(base="A,C,A", first="A,A,C,C,E", second="A,C", main="A,C,A,A,C,E")
limit = 5 if state in ("base", "main") else 0
prefix = "limit=%d\n" % limit + "".join("# stable %d\n" % i for i in range(8))
pathlib.Path(dest).write_text(prefix + tails[state].replace(",", "\n") + "\n")
PYTEST
cat > "$T/cap-delete-merge.py" <<'PYTEST'
import importlib.machinery, importlib.util, pathlib, sys
loader = importlib.machinery.SourceFileLoader("cap_delete_merge", sys.argv[1])
br = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(br)
cur, old, new = (pathlib.Path(p).read_bytes() for p in sys.argv[2:])
merged = br.merged_bytes(cur, old, new, conflicted=True)
assert br.RESOLUTION_CONFLICT.search(merged), "fixture must replay a real conflict"
sys.stdout.buffer.write(br.RESOLUTION_CONFLICT.sub(b"", merged))
PYTEST
for road in review land; do
  export CLAUDE_CODE_SESSION_ID="cap-delete-$road"
  DFILE="gated/delete-replay.py"
  if [ "$road" = land ]; then DFILE="docs/delete-replay.md"; fi
  mkdir -p "$CR/$(dirname "$DFILE")"
  python3 "$T/cap-delete-text.py" "$CR/$DFILE" base
  git -C "$CR" add "$DFILE"; git -C "$CR" commit -qm deletion-base
  CDEL=$(cwt "delete-$road")
  python3 "$T/cap-delete-text.py" "$CDEL/$DFILE" first
  cp "$CDEL/$DFILE" "$T/delete-first"
  if [ "$road" = review ]; then printf 'branch\n' >> "$CDEL/o.py"; fi
  git -C "$CDEL" commit -qam reviewed-first
  python3 "$T/cap-delete-text.py" "$CDEL/$DFILE" second
  cp "$CDEL/$DFILE" "$T/delete-second"; git -C "$CDEL" commit -qam reviewed-second
  tonarrow "$CDEL" "$DFILE:1 — [S2] zero limit" >/dev/null
  br cap-action "$CDEL" --phase finish >/dev/null
  python3 "$T/cap-delete-text.py" "$CR/$DFILE" main
  if [ "$road" = review ]; then printf 'main\n' >> "$CR/o.py"; fi
  git -C "$CR" commit -qam deletion-main
  python3 "$T/cap-delete-text.py" "$T/delete-base" base
  python3 "$T/cap-delete-merge.py" "$B/build-review" "$CR/$DFILE" "$T/delete-base" "$T/delete-first" > "$T/deleted-first"
  check "$?" "0" "  $road: the first replay deletes its real conflict"
  python3 "$T/cap-delete-merge.py" "$B/build-review" "$T/deleted-first" "$T/delete-first" "$T/delete-second" > "$T/deleted-second"
  check "$?" "0" "  $road: the second replay deletes its real conflict"
  check "$(tail -1 "$T/deleted-second")" "A" "    deletion leaves no C suffix"
  git -C "$CDEL" reset -q --soft main
  cp "$T/deleted-first" "$CDEL/$DFILE"
  if [ "$road" = review ]; then printf 'branch\n' >> "$CDEL/o.py"; fi
  git -C "$CDEL" commit -qam deletion-resolution-first
  cp "$T/deleted-second" "$CDEL/$DFILE"; git -C "$CDEL" commit -qam deletion-resolution-second
  DTREE=$(git -C "$CDEL" rev-parse 'HEAD^{tree}')
  for shape in split squash; do
    if [ "$road" = review ]; then out=$(br cap-action "$CDEL" --phase finish --check green)
    else out=$(br end "$CDEL" --phase finish --outcome fixed-at-cap --check green); fi
    check "$?" "2" "  $road/$shape: deleting conflicts alone is no fix"
    has "$out" "no finding was fixed" "    the zero limit still stands"
    if [ "$road" = review ]; then
      # Revalidate a receipt an older judge could have granted, rather than stopping for no receipt.
      python3 - "$(frec "$CDEL")" "$(git -C "$CDEL" rev-parse HEAD)" <<'PYTEST'
import json, pathlib, sys
p = pathlib.Path(sys.argv[1]); d = json.loads(p.read_text())
d["cap_action"]["fix"] = {"from": d["rounds"][-1]["narrow"]["to"], "to": sys.argv[2]}
p.write_text(json.dumps(d))
PYTEST
      out=$(br narrow "$CDEL" --phase finish --json); check "$?" "3" "    the narrow grant rechecks the deletion resolution"
      has "$out" "no finding was fixed" "      an older green receipt grants no round"
    fi
    if [ "$shape" = split ]; then
      git -C "$CDEL" reset -q --soft main; git -C "$CDEL" commit -qam deletion-resolution-squashed
      check "$(git -C "$CDEL" rev-parse 'HEAD^{tree}')" "$DTREE" "    squashing keeps the identical resolution"
    fi
  done
  sedi 's/^limit=0$/limit=3/' "$CDEL/$DFILE"; git -C "$CDEL" commit -qam independent-limit-correction
  if [ "$road" = review ]; then
    out=$(br cap-action "$CDEL" --phase finish --check green); check "$?" "0" "  an independent correction still earns review"
    out=$(br narrow "$CDEL" --phase finish --json); check "$?" "0" "    the narrow grant agrees on the real correction"
    check "$(printf '%s' "$out" | js /dev/stdin 'd["resolutions"]')" "['$DFILE', 'o.py']" "    both whole resolutions remain in scope"
  else
    out=$(br end "$CDEL" --phase finish --outcome fixed-at-cap --check green); check "$?" "0" "  an independent prose correction still lands"
  fi
done

export CLAUDE_CODE_SESSION_ID=cap-own-land; COL=$(cwt own-land)
printf 'branch\n' >> "$COL/m.py"; git -C "$COL" commit -qam branch
tonarrow "$COL" 'm.py:1 — [S2] needs a fix' >/dev/null; br cap-action "$COL" --phase finish >/dev/null
printf 'main\n' >> "$CR/m.py"; git -C "$CR" commit -qam main; both "$COL" m.py
printf 'fixed\n' >> "$COL/m.py"; git -C "$COL" commit -qam fix
out=$(br end "$COL" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "  unreviewed, the same fix refuses"
has "$out" "m.py, which main changed too: end it cap" "    for the conflict, not for a missing fix"
for log in CHANGELOG.md gated/CHANGELOG.md; do
  export CLAUDE_CODE_SESSION_ID="cap-log-${log%%/*}"; CLG=$(cwt "log-${log%%/*}")
  printf -- '- Branch\n' >> "$CLG/$log"; git -C "$CLG" commit -qam branch
  tonarrow "$CLG" 'n.py:1 — [S2] needs a fix' >/dev/null; br cap-action "$CLG" --phase finish >/dev/null
  printf -- '- Main\n' >> "$CR/$log"; git -C "$CR" commit -qam main
  git -C "$CLG" rebase main >/dev/null 2>&1; check "$?" "0" "  $log takes both lines by union"
  printf 'fixed\n' >> "$CLG/n.py"; git -C "$CLG" commit -qam fix
  out=$(br end "$CLG" --phase finish --outcome fixed-at-cap --check green); rc=$?
  if [ "$log" = CHANGELOG.md ]; then check "$rc" "0" "    a list both sides added to never holds a landing"
  else check "$rc" "2" "    a gated one still does"; has "$out" "gated/CHANGELOG.md, which main changed too" "      naming it"; fi
done
for suite in test_n.sh check.sh; do
  export CLAUDE_CODE_SESSION_ID="cap-suite-$suite"; CSU=$(cwt "suite-$suite")
  printf '# branch\n' >> "$CSU/tests/$suite"; git -C "$CSU" commit -qam branch
  tonarrow "$CSU" 'n.py:1 — [S2] needs a fix' >/dev/null; br cap-action "$CSU" --phase finish >/dev/null
  printf '# main\n' >> "$CR/tests/$suite"; git -C "$CR" commit -qam main; both "$CSU" "tests/$suite"
  printf 'fixed\n' >> "$CSU/n.py"; git -C "$CSU" commit -qam fix
  out=$(br end "$CSU" --phase finish --outcome fixed-at-cap --check green); rc=$?
  if [ "$suite" = test_n.sh ]; then check "$rc" "0" "    a suite its runner runs rides along in conflict too"
  else check "$rc" "2" "    the runner itself never does"; has "$out" "tests/check.sh, which main changed too" "      naming it"; fi
done
export CLAUDE_CODE_SESSION_ID=cap-hand-merge; CHM=$(cwt hand-merge)
printf 'branch\n' >> "$CHM/o.py"; printf 'g = 5\n' > "$CHM/gated/g.py"; git -C "$CHM" commit -qam branch
printf 'main 1\n' >> "$CR/o.py"; git -C "$CR" commit -qam main1
git -C "$CHM" merge main >/dev/null 2>&1; git -C "$CHM" checkout --theirs -- o.py; printf 'by hand\n' >> "$CHM/o.py"
git -C "$CHM" add o.py; git -C "$CHM" commit -qm "merge main by hand"
tonarrow "$CHM" 'gated/g.py:1 — [S2] needs a fix' >/dev/null; br cap-action "$CHM" --phase finish >/dev/null
printf 'main 2\n' >> "$CR/o.py"; git -C "$CR" commit -qam main2; both "$CHM" o.py
printf 'fixed\n' >> "$CHM/gated/g.py"; git -C "$CHM" commit -qam fix
out=$(br cap-action "$CHM" --phase finish --check green); check "$?" "0" "  a file merged by hand before the review rides when it conflicts again"
check "$(js "$(frec "$CHM")" 'd["cap_action"]["fix"]["resolutions"]')" "['o.py']" "    into the review, as a resolution"
export CLAUDE_CODE_SESSION_ID=cap-hand-own; CHO=$(cwt hand-own)
printf 'branch\n' >> "$CHO/gated/g.py"; git -C "$CHO" commit -qam branch
printf 'main 1\n' >> "$CR/gated/g.py"; git -C "$CR" commit -qam main1
git -C "$CHO" merge main >/dev/null 2>&1; check "$?" "1" "  the finding's file conflicts before review"
git -C "$CHO" checkout --theirs -- gated/g.py; printf 'by hand\n' >> "$CHO/gated/g.py"; git -C "$CHO" commit -qam "merge main by hand"
cgated "$CHO"
printf 'main 2\n' >> "$CR/gated/g.py"; git -C "$CR" commit -qam main2; both "$CHO" gated/g.py
sedi '1s/.*/g = 3/' "$CHO/gated/g.py"; git -C "$CHO" commit -qam fix
out=$(br cap-action "$CHO" --phase finish --check green); check "$?" "0" "  the finding's own file can be fixed after a hand merge"
check "$(js "$(frec "$CHO")" 'd["cap_action"]["fix"]["resolutions"]')" "['gated/g.py']" "    its second resolution is recorded"
has "$(br narrow "$CHO" --phase finish)" "review the whole conflict resolution" "    the narrow review reads it whole"
export CLAUDE_CODE_SESSION_ID=cap-hand-land; CHL=$(cwt hand-land)
printf 'branch\n' >> "$CHL/m.py"; git -C "$CHL" commit -qam branch
printf 'main 1\n' >> "$CR/m.py"; git -C "$CR" commit -qam main1
git -C "$CHL" merge main >/dev/null 2>&1; git -C "$CHL" checkout --theirs -- m.py; printf 'by hand\n' >> "$CHL/m.py"; git -C "$CHL" commit -qam "merge main by hand"
tonarrow "$CHL" 'm.py:1 — [S2] needs a fix' >/dev/null; br cap-action "$CHL" --phase finish >/dev/null
printf 'main 2\n' >> "$CR/m.py"; git -C "$CR" commit -qam main2; both "$CHL" m.py
printf 'fixed\n' >> "$CHL/m.py"; git -C "$CHL" commit -qam fix
out=$(br end "$CHL" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "  unreviewed, the same second conflict refuses"
has "$out" "m.py, which main changed too: end it cap" "    naming it"
for at in 8 9 10 12 main 15; do   # main moves line 15. Fix 9 is curated, 12 follows an earlier fix.
  export CLAUDE_CODE_SESSION_ID="cap-fix-$at"; WIDE=wide$at.py
  seq 1 20 > "$CR/$WIDE"; git -C "$CR" add "$WIDE"; git -C "$CR" commit -qm wide; CFM=$(cwt "fix-$at")
  sedi "s/^2\$/branch-$at/" "$CFM/$WIDE"; git -C "$CFM" commit -qam branch
  tonarrow "$CFM" "$WIDE:2 — [S2] needs a fix" >/dev/null; br cap-action "$CFM" --phase finish >/dev/null
  if [ "$at" = 9 ]; then git -C "$CFM" reset -q --soft main; fi   # one commit holds the branch and fix together
  if [ "$at" = 12 ]; then sedi 's/^8$/first/' "$CFM/$WIDE"; git -C "$CFM" commit -qam first; fi
  sedi 's/^15$/main/' "$CR/$WIDE"; git -C "$CR" commit -qam main
  case "$at" in (10|12|main) git -C "$CFM" rebase main >/dev/null 2>&1; check "$?" "0" "  the reviewed code rebases clean";; esac
  sedi "s/^$at\$/fixed/" "$CFM/$WIDE"; git -C "$CFM" commit -qam fix; check "$?" "0" "  the fix of $at"
  case "$at" in (8|9|15) git -C "$CFM" rebase main >/dev/null 2>&1; rc=$?;; esac
  if [ "$at" = 8 ] || [ "$at" = 9 ]; then check "$rc" "0" "    beside main's line it rebases clean"; fi
  if [ "$at" = 9 ]; then check "$(git -C "$CFM" rev-list --count main..HEAD)" "1" "    one curated commit"; fi
  if [ "$at" = 15 ]; then check "$rc" "1" "    on main's own line it conflicts, where the reviewed code did not"
    git -C "$CFM" checkout --theirs -- "$WIDE"; git -C "$CFM" add "$WIDE"; GIT_EDITOR=: git -C "$CFM" rebase --continue >/dev/null 2>&1; fi
  out=$(br end "$CFM" --phase finish --outcome fixed-at-cap --check green); rc=$?
  case "$at" in
    (8|9|10|12) check "$rc" "0" "    main's line stands: it lands";;
    (*) check "$rc" "2" "    main's line gone: no unreviewed landing"; has "$out" "$WIDE, which main changed too: end it cap" "      naming it";;
  esac
done

for stack in add line drop stray; do
  export CLAUDE_CODE_SESSION_ID="cap-sibling-$stack"; SFILE=sibling-$stack.py
  if [ "$stack" = line ] || [ "$stack" = stray ]; then seq 1 30 > "$CR/$SFILE"; git -C "$CR" add "$SFILE"; git -C "$CR" commit -qm base; fi
  CSIB=$(cwt "sibling-$stack")
  if [ -f "$CSIB/$SFILE" ]; then sedi 's/^5$/sibling/' "$CSIB/$SFILE"; else seq 1 30 > "$CSIB/$SFILE"; fi
  git -C "$CSIB" add "$SFILE"; git -C "$CSIB" commit -qm sibling; SIB=$(git -C "$CSIB" rev-parse HEAD)
  if [ "$stack" = line ]; then SFIX=sibling
  else SFIX=20; sedi "5s/.*/branch-$stack/" "$CSIB/$SFILE"; git -C "$CSIB" commit -qam branch; fi
  case "$stack" in (add|stray) sedi 's/^10$/second/' "$CSIB/$SFILE"; git -C "$CSIB" commit -qam second;; esac
  if [ "$stack" = stray ]; then cgated "$CSIB"; printf 'fixed\n' >> "$CSIB/gated/g.py"
  else tonarrow "$CSIB" "$SFILE:5 — [S2] needs a fix" >/dev/null; br cap-action "$CSIB" --phase finish >/dev/null; fi
  # Curate before rebasing so git never stores the merge of line 5 with main's line 25 that replay needs for line 10.
  case "$stack" in (add|stray) git -C "$CSIB" reset -q --soft "$SIB";; esac
  sedi "s/^$SFIX\$/fixed/" "$CSIB/$SFILE"; git -C "$CSIB" commit -qam fix
  git -C "$CR" cherry-pick -n "$SIB"; git -C "$CR" commit -qm "sibling landed rewritten"
  case "$stack" in (add|stray) sedi 's/^25$/main/' "$CR/$SFILE"; git -C "$CR" commit -qam main;; esac
  if [ "$stack" = drop ]; then sedi 's/^15$/main/' "$CR/$SFILE"; git -C "$CR" commit -qam main; fi
  git -C "$CSIB" rebase main >/dev/null 2>&1; check "$?" "0" "  sibling $stack rebases clean"
  if [ "$stack" = stray ]; then
    out=$(br cap-action "$CSIB" --phase finish --check green); check "$?" "2" "    a clean replay cannot hide an unrelated edit"
    has "$out" "$SFILE, which main changed too" "      naming the stray"
    python3 - "$B/build-review" "$CSIB" "$(frec "$CSIB")" "$CR" <<'PY'
import importlib.machinery, importlib.util, json, sys
from unittest.mock import patch
path, wt, record, repo = sys.argv[1:]
loader = importlib.machinery.SourceFileLoader("br_replay", path)
br = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(br)
with open(record) as f:
    d = json.load(f)
for failure in (patch.object(br.tempfile, "TemporaryDirectory", side_effect=OSError("no space")),
                patch.object(br, "hashed", return_value=None), patch.object(br, "blob_bytes", return_value=None)):
    with failure as call:
        fix, why = br.fixed_at_cap(wt, d, d["rounds"][-1], repo, "finish", "green", "fix-and-review")
        assert call.called and fix is None and "does not read" in why, (call, fix, why)
PY
    check "$?" "0" "      failed merge setup, hashing or input reads cannot turn the stray into a resolution"
    continue
  fi
  if [ "$stack" = drop ]; then sedi 's/^main$/15/' "$CSIB/$SFILE"; git -C "$CSIB" commit -qam drop; fi
  out=$(br end "$CSIB" --phase finish --outcome fixed-at-cap --check green); rc=$?
  case "$stack" in
    (add) check "$rc" "0" "    the sibling added the finding's file";;
    (line) check "$rc" "0" "    the fix edits the sibling's own line";;
    (drop) check "$rc" "2" "    dropping main's later edit still refuses"; has "$out" "$SFILE, which main changed too" "      naming it";;
  esac
done

export CLAUDE_CODE_SESSION_ID=cap-traps-fix; TPFIX=.claude/rules/traps-cap.md
mkdir -p "$CR/.claude/rules"; printf '.claude/rules/traps-*.md merge=traps\n' >> "$CR/.gitattributes"
printf '# Rules\n\n- First\n- Second\n- Third\n' > "$CR/$TPFIX"
git -C "$CR" add .gitattributes "$TPFIX"; git -C "$CR" commit -qm rules
CTF=$(cwt traps-fix); printf '%s\n' '- Branch' >> "$CTF/$TPFIX"; git -C "$CTF" commit -qam branch
tonarrow "$CTF" "$TPFIX:3 — [S2] first rule needs a fix" >/dev/null
out=$(br cap-action "$CTF" --phase finish); has "$out" "fix-and-land:" "  a finding on an ungated traps file"
git -C "$CTF" reset -q --soft main
sedi 's/First/First corrected/' "$CTF/$TPFIX"; git -C "$CTF" commit -qam curated
printf '%s\n' '- Main' >> "$CR/$TPFIX"; git -C "$CR" commit -qam main
git -C "$CTF" -c "merge.traps.driver='$B/../../wharf/bin/list-merge' %O %A %B %P" rebase -q main
check "$?" "0" "  the traps driver merges competing appends beside a curated fix"
sedi '/^- Main$/d' "$CTF/$TPFIX"; git -C "$CTF" commit -qam drop
out=$(br end "$CTF" --phase finish --outcome fixed-at-cap --check green); check "$?" "2" "    dropping main's bullet refuses"
has "$out" "$TPFIX, which main changed too" "      naming the traps file"
git -C "$CTF" checkout HEAD^ -- "$TPFIX"; git -C "$CTF" commit -qm restore
out=$(br end "$CTF" --phase finish --outcome fixed-at-cap --check green); check "$?" "0" "    a fix keeping both bullets lands"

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
rows, _, _ = br_mod.compare(d.parent)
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

lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
# what the cases below are written for, as this block left it: the cap at 5, no gate log named
printf '5\n' > "$(cfg_own wharf-runs/build-review-rounds)"; export CLAUDE_CODE_SESSION_ID=s0; unset REVIEW_GATE_LOG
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

lane_copy 2; ( lane_in 2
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
# a fix of findings on code that touches only prose (round 19's code review): a CHANGELOG line fixes no a.py finding
pkrepo caplandprosefix; WLQ="$T/wt-caplandprosefix"; pkrg "$WLQ"
printf -- '- a note\n' > "$WLQ/CHANGELOG.md"; git -C "$WLQ" add CHANGELOG.md; git -C "$WLQ" commit -qm "a CHANGELOG line, no code"
CLAUDE_CODE_SESSION_ID=plq br round "$WLQ" --verdicts "$(vf 2)" --fixed 2 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=plq br end "$WLQ" --outcome cap >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=plq br park "$WLQ" --dry); lacks "$out" "would land" "findings on a.py, a fix that touches prose alone: never the land road"
has "$out" "would dispatch a fix round" "  the fix round, as before"
pqcap=$(git -C "$WLQ" log --format=%B "refs/build-review/$(git -C "$WLQ" branch --show-current)" | grep '^Build-review: cap ')
has "$pqcap" "found=2" "  the cap trailer counts what the round confirmed"; lacks "$pqcap" "left=" "  and claims no open count: a prose fix of code is a bare claim"
# findings on prose alone: a prose fix is their fix, so it lands
pkrepo caplanddocfind; WLJ="$T/wt-caplanddocfind"; pkrg "$WLJ"; vdoc="$T/vf-doc-$RANDOM"
printf 'docs/note.md:1 — [S2] a wrong line\nverdict: WRONG\nevidence: traced, the line says x=1, the code x=2\n' > "$vdoc"
printf 'right\n' > "$WLJ/docs/note.md"; git -C "$WLJ" add docs; git -C "$WLJ" commit -qm "the doc's fix"
CLAUDE_CODE_SESSION_ID=plj br round "$WLJ" --verdicts "$vdoc" --fixed 1 --check green >/dev/null
CLAUDE_CODE_SESSION_ID=plj br end "$WLJ" --outcome cap >/dev/null
out=$(CLAUDE_CODE_SESSION_ID=plj br park "$WLJ" --dry); has "$out" "would land" "  a finding on a doc, fixed in that doc: the land road stands"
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
# Progress is measured between capped loops' open findings (each last round's left), not within one loop or as a sum.
pkrepo capprogress; WP="$T/wt-capprogress"; BP=claude/laptop/2026-11-20-capprogress
capgate() {   # WORKTREE: a build review-gate line at HEAD, stamped a second on so a round in this second is before it
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() + 1)), "project": "repo", "branch": sys.argv[1], "phase": "build", "head": sys.argv[2]}))' \
    "$(git -C "$1" rev-parse --abbrev-ref HEAD)" "$(git -C "$1" rev-parse HEAD)" >> "$T/log/review-gate.jsonl"; }
capped_count() {   # WORKTREE SESSION FOUND FIXED: a fix shows as a commit after the head its review read
  capgate "$1"; [ "$4" -eq 0 ] || { printf 'y = 1\n' >> "$1/a.py"; git -C "$1" commit -qam "$2's fix"; }
  CLAUDE_CODE_SESSION_ID="$2" br round "$1" --verdicts "$(vf "$3")" --fixed "$4" --check green >/dev/null
  CLAUDE_CODE_SESSION_ID="$2" br end "$1" --outcome cap >/dev/null; }
CLAUDE_CODE_SESSION_ID=pp1 br round "$WP" --verdicts "$(vf 8)" --fixed 0 --check green >/dev/null
capped_count "$WP" pp1 6 3; CLAUDE_CODE_SESSION_ID=pp1 br park "$WP" >/dev/null
n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
CLAUDE_CODE_SESSION_ID=pp2 br round "$WP" --verdicts "$(vf 7)" --fixed 0 --check green >/dev/null
capped_count "$WP" pp2 4 2
out=$(CLAUDE_CODE_SESSION_ID=pp2 br park "$WP"); check "$?" "0" "a second capped loop with fewer open findings: exit 0"
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "1 0" \
  "  3 to 2 open findings dispatches"
has "$(cat "$WP/docs/handoff/2026-11-20-capprogress.md")" "fix round 2 of 3" "  the new brief names the round and ceiling"
capped_count "$WP" pp3 2 1; CLAUDE_CODE_SESSION_ID=pp3 br park "$WP" >/dev/null
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 ))" "2" "  2 to 1 open dispatches the third fix round"
capped_count "$WP" pp4 1 0
out=$(CLAUDE_CODE_SESSION_ID=pp4 br park "$WP"); check "$?" "0" "at the ceiling, even with progress: exit 0"
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "2 1" \
  "  the fourth round asks instead of dispatching"
has "$(cat "$WP/docs/handoff/2026-11-20-capprogress.md")" "reached the ceiling (3 of 3)" "  the Cap park item names the ceiling"
check "$(git -C "$WP" log --format=%B "refs/build-review/$BP" | grep -c '^Build-review: park ')" "3" "  exactly three parks recorded on the ref"
pkrepo capmore; WM="$T/wt-capmore"
capped_count "$WM" pm1 2 1; CLAUDE_CODE_SESSION_ID=pm1 br park "$WM" >/dev/null
n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
capped_count "$WM" pm2 3 1; CLAUDE_CODE_SESSION_ID=pm2 br park "$WM" >/dev/null
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "0 1" \
  "more findings left open (1 to 2) asks"
has "$(cat "$WM/docs/handoff/2026-11-20-capmore.md")" "no progress: the capped loops' open findings did not fall (previous=1, last=2)" "  the increased open counts are in the item"
# Fewer left open dispatches although more were confirmed; equal open counts stall; a --left the round took unchecked
# is written no lower than found less fixed (park-open-findings, 2026-12-20).
pkrepo capopen; WO="$T/wt-capopen"
capped_count "$WO" po1 2 0; CLAUDE_CODE_SESSION_ID=po1 br park "$WO" >/dev/null
n0=$(wc -l < "$PK/dispatch.calls" | tr -d ' '); a0=$(wc -l < "$PK/ask.calls" | tr -d ' ')
capped_count "$WO" po2 3 2; CLAUDE_CODE_SESSION_ID=po2 br park "$WO" >/dev/null
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "1 0" \
  "more confirmed findings but fewer left open (2 to 1) dispatches"
check "$(git -C "$WO" log --format=%B "refs/build-review/claude/laptop/2026-11-20-capopen" | grep -m1 '^Build-review: cap ' | sed 's/.* found=/found=/')" "found=3 left=1" \
  "  each cap trailer carries the loop's confirmed and open counts"
capped_count "$WO" po3 3 2; CLAUDE_CODE_SESSION_ID=po3 br park "$WO" >/dev/null
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "1 1" \
  "  the same open count again (1 to 1) asks: a real stall"
has "$(cat "$WO/docs/handoff/2026-11-20-capopen.md")" "no progress: the capped loops' open findings did not fall (previous=1, last=1)" "  the equal open counts are in the item"
CLAUDE_CODE_SESSION_ID=po4 br round "$WO" --verdicts "$(vf 2)" --fixed 0 --left 0 --check red >/dev/null
CLAUDE_CODE_SESSION_ID=po4 br end "$WO" --outcome cap >/dev/null
check "$(git -C "$WO" log -1 --format=%B "refs/build-review/claude/laptop/2026-11-20-capopen" | grep '^Build-review: cap ' | sed 's/.* found=/found=/')" "found=2 left=2" \
  "  a --left below found less fixed is written as found less fixed: round takes --left unchecked"
# Fixes recorded with no change since the review are a bare claim, and a narrow round's higher --left counts more than
# its confirmed findings (the landing review, 2026-12-22).
capgate "$WO"
CLAUDE_CODE_SESSION_ID=po5 br round "$WO" --verdicts "$(vf 4)" --fixed 4 --left 0 --check red >/dev/null
CLAUDE_CODE_SESSION_ID=po5 br end "$WO" --outcome cap >/dev/null
check "$(git -C "$WO" log -1 --format=%B "refs/build-review/claude/laptop/2026-11-20-capopen" | grep '^Build-review: cap ' | sed 's/.* found=/found=/')" "found=4" \
  "  fixes the code does not show write no left: the pair compares found"
CLAUDE_CODE_SESSION_ID=po6 br round "$WO" --verdicts "$(vf 2)" --fixed 0 --left 6 --check red >/dev/null
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["rounds"][-1]["narrow"] = {"from": "a", "to": "b"}; json.dump(d, open(sys.argv[1], "w"))' "$(git -C "$WO" rev-parse --absolute-git-dir)/claude/build-review.json"
CLAUDE_CODE_SESSION_ID=po6 br end "$WO" --outcome cap >/dev/null
check "$(git -C "$WO" log -1 --format=%B "refs/build-review/claude/laptop/2026-11-20-capopen" | grep '^Build-review: cap ' | sed 's/.* found=/found=/')" "found=2 left=2" \
  "  a narrow round recorded --left 6 writes its found"
pkrepo capvendor; WV="$T/wt-capvendor"
REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=pv1 br round "$WV" --verdicts "$(vf 2)" --fixed 2 --check red >/dev/null
REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=pv1 br end "$WV" --outcome cap >/dev/null
check "$(git -C "$WV" log -1 --format=%B "refs/build-review/claude/laptop/2026-11-20-capvendor" | grep '^Build-review: cap ' | sed 's/.* found=/found=/')" "found=2" \
  "  a vendor's ordinary cap writes no left: its 0 is unmeasured, so a pair holding it compares found"
REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=pv2 br round "$WV" --verdicts "$(vf 2)" --fixed 0 --check red >/dev/null
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["rounds"][-1]["narrow"] = {"from": "a", "to": "b"}; json.dump(d, open(sys.argv[1], "w"))' "$(git -C "$WV" rev-parse --absolute-git-dir)/claude/build-review.json"
REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=pv2 br end "$WV" --outcome cap >/dev/null
check "$(git -C "$WV" log -1 --format=%B "refs/build-review/claude/laptop/2026-11-20-capvendor" | grep '^Build-review: cap ' | sed 's/.* found=/found=/')" "found=2 left=2" \
  "  its narrow cap writes the open count: a narrow round fixes nothing, so left is found"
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
        self.commits, self.at = {}, {}

    def commit(self, parent, message, at=None):
        sha = "%040x" % (len(self.commits) + 1)
        self.commits[sha] = (parent, message)
        self.at[sha] = at or (str(1000 + len(self.commits)), str(2000 + len(self.commits)))   # authored, committed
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
            at = tuple(kwargs["env"]["GIT_%s_DATE" % who] for who in ("AUTHOR", "COMMITTER"))
            assert all(a.startswith("@") and a.endswith(" +0000") for a in at), at
            out = self.commit(op[op.index("-p") + 1], kwargs["input"], tuple(a[1:-6] for a in at))
        elif op[0] == "log" and "-1" in op:
            parent, message = self.commits[op[-1]]
            full = "--format=%P%x00%at%x00%ct%x00%B" in op
            assert full or "--format=%B" in op, op
            out = "\0".join((parent or "", *self.at[op[-1]], message)) if full else message
        elif op[0] == "log":
            out = "".join(s + "\0" + self.commits[s][1] + "\x01" for s in reversed(self.walk(op[-1])))
        else:
            raise AssertionError(args)
        return SimpleNamespace(returncode=0, stdout=out, stderr="")

    def cap(self, parent, session, found, source="build", left=None):
        return self.commit(parent, "cap\n\nBuild-review: cap session=%s source=%s found=%s%s" % (
            session, source, found, "" if left is None else " left=%s" % left))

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
        assert h.at[tip] == h.at[again] == h.at[host_a], "a replayed commit keeps its dates"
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

# Progress is what each loop left open (park-open-findings, 2026-12-20): a Claude loop that
# confirmed 4 and fixed all 4 after one that left 2 open moved on, though 4 >= 2; equal or rising open counts stall.
# Where neither loop left any open only the confirmed counts tell, so they compare; a cap without `left` (a vendor's
# ordinary one, an older one) compares found as before: ((2, 2), (4, None)) is evolve-keel-void's codex pair, an ask.
STALL_OPEN, STALL_FOUND = "open findings did not fall", "real findings did not fall"
for prev, cur, expected in (((2, 2), (4, 0), None), ((5, 1), (9, 0), None),
                            ((3, 2), (3, 2), STALL_OPEN + " (previous=2, last=2)"),
                            ((5, 1), (2, 2), STALL_OPEN + " (previous=1, last=2)"),
                            ((2, 0), (4, 0), STALL_FOUND + " (previous=2, last=4)"),
                            ((4, 0), (2, 0), None),
                            ((2, None), (4, 0), STALL_FOUND + " (previous=2, last=4)"),
                            ((2, 0), (4, None), STALL_FOUND + " (previous=2, last=4)"),
                            ((4, None), (2, None), None),
                            ((2, 2), (4, None), STALL_FOUND + " (previous=2, last=4)"),
                            ((2, 2), (5, None), STALL_FOUND + " (previous=2, last=5)"),
                            ((3, None), (2, 2), None),
                            ((4, 0), (2, 1), STALL_OPEN + " (previous=0, last=1)")):
    h = History()
    head = h.cap(None, "previous", prev[0], left=prev[1])
    head = h.commit(head, "park\n\nBuild-review: park 1 session=previous")
    head = h.cap(head, "current", cur[0], left=cur[1])
    with patch.object(br.subprocess, "run", side_effect=h.run):
        n, why = h.judge(head)
    assert n == 1 and (why is None if expected is None else expected in (why or "")), (prev, cur, n, why)
print("  ok   open counts judge progress: fewer open dispatches, equal open asks; none open on both, or no left, reads found")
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
# a removed brief whose Cap park A was taken: the park brings its text back in a restore's own commit, so the round it
# dispatches still reads the owner's answer (answer-road-redo S4's landing review). The take names the brief's own dated path.
pkrepo capback; WBACK="$T/wt-capback"; RBACK="docs/handoff/2026-11-20-capback.md"
printf '\n- **D1 — Cap park: capback'"'"'s build stopped**\n  - A — one more fix round\n  - B — split and redo\n  - C — stop here\n\n  Reversible: no\n\n  ➤ Answer: A\n' >> "$WBACK/$RBACK"
git -C "$WBACK" add -A; git -C "$WBACK" commit -q -m "Owner answers"
CLAUDE_CODE_SESSION_ID=pk22 br parked "$WBACK" >/dev/null 2>&1; check "$?" "0" "the owner's A taken"
git -C "$WBACK" rm -q "$RBACK"; git -C "$WBACK" commit -q -m "curated: the brief dropped"
capped "$WBACK" pk23; out=$(CLAUDE_CODE_SESSION_ID=pk23 br park "$WBACK"); check "$?" "0" "  its brief removed, a later cap parks: exit 0"
check "$(git -C "$WBACK" log -2 --format=%s | tail -1)" "Docs: restore the dispatch brief for a stopped build" "  the removed text back in a restore's own commit"
check "$(cd "$WBACK" && ls docs/handoff/*-capback.md)" "$RBACK" "  at the path it was removed from, the one the take names"
br parked --vendor --read "$WBACK" >/dev/null 2>&1; check "$?" "0" "  and the round it dispatched reads the owner's A, not an agent's pick"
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
out=$(CLAUDE_CODE_SESSION_ID=capvendorC br parked --read --vendor "$PW"); check "$?" "0" "answered C on a vendor preflight: accepted, its run ends held (answer-road-redo S4)"
case "$out" in "build-review: stop here ("*) check stop stop "  opening on the words run-vendor ends the run by (CAP_STOP)";; *) check "$out" stop "  opening on the words run-vendor ends the run by (CAP_STOP)";; esac
pkrepo capsplit; W11="$T/wt-capsplit"; capped "$W11" pk20; PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pk20 br park "$W11" >/dev/null
pans "$W11/docs/handoff/2026-11-20-capsplit.md" D1 B; out=$(br parked "$W11"); check "$?" "0" "answered B: exit 0"
has "$out" "pickup seed capsplit-redo --file <brief>\` (no --beside: it starts from main" "  the split road: a seed from main, no code"
has "$out" "its brief has the line \`Replaces: claude/" "  …and keeps the branch's place in the queue (ship-order S2)"
has "$out" "the line \`Base: claude/laptop/2026-11-20-capsplit\` to the brief" "  and the line for a redo that builds on this branch's code"
has "$out" "\`git show claude/laptop/2026-11-20-capsplit:<path>\`" "  what to read named without origin, which this repo has not"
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
capped_count "$T/wt-capmore" pm3 2 1; CLAUDE_CODE_SESSION_ID=pm3 br park "$T/wt-capmore" >/dev/null
check "$(( $(wc -l < "$PK/dispatch.calls" | tr -d ' ') - n0 )) $(( $(wc -l < "$PK/ask.calls" | tr -d ' ') - a0 ))" "1 0" \
  "  2 to 1 open progresses against the latest capped loop, although the first loop also left 1"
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
# park-take-unrecorded: if append returns no sha for an A's park-taken, parked retries once (re-reading the ref) and
# exits 4 (never 2, which the prompt reads as an open item) with no fix-round order if it still fails, rather than
# waking a loop with no hand-over on the round ref; a C starts no loop, so it warns and still ends on its line
pkrepo captakefail; W18="$T/wt-captakefail"; B18="claude/laptop/2026-11-20-captakefail"; capped "$W18" pkfail0
PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pkfail0 br park "$W18" >/dev/null
pans "$W18/docs/handoff/2026-11-20-captakefail.md" D1 A
cat > "$T/park-taken-fail.py" <<'PY'
import contextlib, importlib.util, io, subprocess, sys
from importlib.machinery import SourceFileLoader as L
from unittest.mock import patch

ld = L("br_takefail", sys.argv[1])
br = importlib.util.module_from_spec(importlib.util.spec_from_loader("br_takefail", ld))
ld.exec_module(br)
wt, branch = sys.argv[2], sys.argv[3]
ref = "refs/build-review/" + branch

def reset_ref(tip):
    subprocess.run(["git", "-C", wt, "update-ref", ref, tip], check=True)
    br._SYNCED.clear()

def taken_count():
    out = subprocess.run(["git", "-C", wt, "log", "--format=%B", ref], capture_output=True, text=True, check=True).stdout
    return sum(1 for line in out.splitlines() if line.startswith("Build-review: park-taken item=D1 pick=fix"))

base_tip = subprocess.run(["git", "-C", wt, "rev-parse", ref], capture_output=True, text=True, check=True).stdout.strip()

# 1. Persistent append failure: retried once (2 attempts), exits 4 with why, prints no fix-round order, writes no take.
calls = []
def fail_append(*a, **kw):
    calls.append(a)
    return None, "git update-ref failed: simulated race"

out, err = io.StringIO(), io.StringIO()
with patch.object(br, "append", side_effect=fail_append), \
     contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
    rc = br.parked(wt, branch, session="pkfail1")
assert rc == 4, (rc, out.getvalue(), err.getvalue())
assert len(calls) == 2, f"expected 1 retry (2 calls), got {len(calls)}"
assert "one more fix round" not in out.getvalue(), out.getvalue()
assert "the taken answer was not recorded on the round ref" in err.getvalue(), err.getvalue()
assert "so a later park could not bind its baseline: run again" in err.getvalue(), err.getvalue()
assert "simulated race" in err.getvalue(), err.getvalue()
assert taken_count() == 0
print("  ok   parked retries a failed park-taken append once, then exits 4 with no fix-round order")

# 2. Transient CAS race (another non-take commit lands before update-ref): retry re-reads the ref and succeeds.
reset_ref(base_tip)
real_run = br.subprocess.run
raced = [False]
def race_other(cmd, *a, **kw):
    if not raced[0] and len(cmd) >= 4 and cmd[0] == "git" and "update-ref" in cmd and ref in cmd:
        raced[0] = True
        tree = real_run(["git", "-C", wt, "mktree"], input="", capture_output=True, text=True, check=True).stdout.strip()
        c = real_run(["git", "-C", wt, "commit-tree", tree, "-p", base_tip, "-m",
                      "other\n\nBuild-review: round 1 found=2 fixed=0 left=2 check=green source=build session=pkother"],
                     capture_output=True, text=True, check=True).stdout.strip()
        real_run(["git", "-C", wt, "update-ref", ref, c, base_tip], check=True)
    return real_run(cmd, *a, **kw)

out, err = io.StringIO(), io.StringIO()
with patch.object(br.subprocess, "run", side_effect=race_other), \
     contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
    rc = br.parked(wt, branch, session="pkfail2")
assert rc == 0 and raced[0], (rc, raced[0], out.getvalue(), err.getvalue())
assert "one more fix round" in out.getvalue(), out.getvalue()
assert taken_count() == 1, taken_count()
body = subprocess.run(["git", "-C", wt, "log", "-1", "--format=%B", ref], capture_output=True, text=True, check=True).stdout
assert "Build-review: park-taken item=D1 pick=fix" in body and "session=pkfail2 from=pkfail0" in body, body
print("  ok   a compare-and-swap race on update-ref heals on the one retry")

# 3. CAS race where a concurrent caller already wrote the same park-taken: re-reading sees it and writes no duplicate.
reset_ref(base_tip)
raced[0] = False
def race_taken(cmd, *a, **kw):
    if not raced[0] and len(cmd) >= 4 and cmd[0] == "git" and "update-ref" in cmd and ref in cmd:
        raced[0] = True
        tree = real_run(["git", "-C", wt, "mktree"], input="", capture_output=True, text=True, check=True).stdout.strip()
        c = real_run(["git", "-C", wt, "commit-tree", tree, "-p", base_tip, "-m",
                      "taken\n\nBuild-review: park-taken item=D1 pick=fix doc=docs/handoff/2026-11-20-captakefail.md "
                      "session=pkother from=pkfail0"],
                     capture_output=True, text=True, check=True).stdout.strip()
        real_run(["git", "-C", wt, "update-ref", ref, c, base_tip], check=True)
    return real_run(cmd, *a, **kw)

out, err = io.StringIO(), io.StringIO()
with patch.object(br.subprocess, "run", side_effect=race_taken), \
     contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
    rc = br.parked(wt, branch, session="pkfail3")
assert rc == 0 and raced[0], (rc, raced[0], out.getvalue(), err.getvalue())
assert "one more fix round" in out.getvalue(), out.getvalue()
assert taken_count() == 1, taken_count()
print("  ok   a concurrent caller writing park-taken first leaves one take and exits 0")

reset_ref(base_tip)
PY
python3 "$T/park-taken-fail.py" "$B/build-review" "$W18" "$B18" || fails=$((fails+1))
# End-to-end CLI with a locked round ref (unwritable): exit 4, why on stderr, no fix-round order printed.
tk18_lock="$(git -C "$W18" rev-parse --path-format=absolute --git-common-dir)/refs/build-review/$B18.lock"
mkdir -p "$(dirname "$tk18_lock")"; printf 'locked\n' > "$tk18_lock"
out=$(CLAUDE_CODE_SESSION_ID=pkfail4 br parked "$W18"); check "$?" "4" "parked with a locked round ref: exit 4, never the open item's 2"
rm -f "$tk18_lock"
has "$out" "the taken answer was not recorded on the round ref" "  saying why the take failed"
lacks "$out" "one more fix round" "  and printing no fix-round order"
last=$(printf '%s\n' "$out" | tail -1); has "$last" "the next step waits for a run to end" "  ending on its own WAITING line in the waiting words"
lacks "$last" "D1" "  naming no D-item: D1 is answered"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.unrelayed_ask(sys.argv[2]))' "$B/../../regatta/hooks" "$last")" "None" \
  "  and no ask a skippered run's Stop check would block on: a host fault, nothing to relay"
pkrepo captakefailc; W19="$T/wt-captakefailc"; capped "$W19" pkfailc0
PARK_RC=2 PARK_OUT="dispatch: no" CLAUDE_CODE_SESSION_ID=pkfailc0 br park "$W19" >/dev/null
pans "$W19/docs/handoff/2026-11-20-captakefailc.md" D1 C
B19="$(git -C "$W19" branch --show-current)"
tk19_lock="$(git -C "$W19" rev-parse --path-format=absolute --git-common-dir)/refs/build-review/$B19.lock"
mkdir -p "$(dirname "$tk19_lock")"; printf 'locked\n' > "$tk19_lock"
out=$(CLAUDE_CODE_SESSION_ID=pkfailc1 br parked "$W19"); check "$?" "0" "answered C with a locked round ref: exit 0, as main"
rm -f "$tk19_lock"
has "$out" "the taken answer was not recorded (" "  warning that the take was not recorded"
has "$(printf '%s\n' "$out" | tail -1)" "nothing to do: the owner stopped this branch" "  and still ending on the stop line"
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
# so is a C, which ends there held; B stands, a judged conditional A is none (vendor-preflight-loop's landing review: the pre-flight's A road kept)
out=$(br stands --vendor "$T/repo" claude/laptop/2026-11-20-capfix); check "$?" "3" "stands --vendor: a validated A is no question (3)"
out=$(br stands --vendor "$T/repo" claude/laptop/2026-11-20-capsplit); check "$?" "0" "  answered B still stands for a vendor"
out=$(br stands --vendor "$T/repo" claude/laptop/2026-11-20-capcond); check "$?" "3" "  a conditional A under intake's judged line reads A, as parked's: none"
out=$(br stands --vendor "$T/repo" "$PB"); check "$?" "3" "  the brief's newest item, answered C: none, its vendor run ends held"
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
# answer-road-redo S4: the newest copy by commit ancestry decides for a vendor, whichever ref holds it, and a take never
# outlives its answer's writer: `stands --vendor` from the main checkout, `parked --vendor` in the worktree, one table
cat > "$T/park-copies.py" <<'PY'
import contextlib, io, os, subprocess, sys
from importlib.machinery import SourceFileLoader

br = SourceFileLoader("br_copies", sys.argv[1]).load_module()
root, bad = sys.argv[2], 0
AGENT, RESTORE = "\n\nCo-Authored-By: Codex", "Docs: restore the dispatch brief for a stopped build\n\nStood-By: build-review end"
TEXT = ("# Brief\n\n%s  - A — one more fix round\n  - B — split and redo\n  - C — stop here\n\n  Reversible: no\n\n  ➤ Answer: %s\n")


class Copies:
    """One branch in one repo with a bare origin: at() writes a commit, put() points a copy at one."""
    def __init__(self, name):
        self.branch, self.rel = "claude/laptop/2026-12-22-" + name, "docs/handoff/2026-12-22-%s.md" % name
        self.wt, self.name = os.path.join(root, name), name
        subprocess.run(["git", "init", "-q", "--bare", self.wt + ".git"], check=True)
        subprocess.run(["git", "init", "-q", "-b", self.branch, self.wt], check=True)
        self.git("remote", "add", "origin", self.wt + ".git")
        self.git("commit", "-q", "--allow-empty", "-m", "seed")
        self.seed = self.git("rev-parse", "HEAD")

    def git(self, *a):
        return subprocess.run(["git", "-C", self.wt, *a], check=True, capture_output=True, text=True).stdout.strip()

    def text(self, answer, n=1):
        return TEXT % ("- **D%d — Cap park: %s's build stopped**\n" % (n, self.name), answer)

    def at(self, body, message="Owner answers", base=None):
        if base:
            self.git("reset", "-q", "--hard", base)
        path = os.path.join(self.wt, self.rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if body is None:
            os.unlink(path)
        else:
            with open(path, "w") as f:
                f.write(body)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def put(self, head, origin=None, tracking=None):
        self.git("reset", "-q", "--hard", head)
        if origin:
            self.git("push", "-q", "-f", self.wt + ".git", origin + ":refs/heads/" + self.branch)
        if tracking:
            self.git("update-ref", "refs/remotes/origin/" + self.branch, tracking)

    def take(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return br.parked(self.wt, self.branch, "taker", vendor=True)

    def expect(self, stands, parked, what, item=None, says=""):
        global bad
        out, err, items = io.StringIO(), io.StringIO(), []
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = br.stands(self.wt, self.branch, vendor=True), br.parked(self.wt, self.branch, vendor=True, item_out=items)
        left = self.git("for-each-ref", "refs/build-review-stands", "refs/build-review-read")
        ok = got == (stands, parked) and items == ([] if item is None else [item]) and says in out.getvalue() and not left
        print("  %s   %s" % ("ok  " if ok else "FAIL", what) + ("" if ok else ": %s %s %s %s" % (got, items, out.getvalue(), err.getvalue())))
        bad += not ok


c = Copies("copies")
asked = c.at(c.text(""), "park")
a = c.at(c.text("A"))
stop = c.at(c.text("C"))
later = c.at(c.text("A") + "\n" + c.text("", 2), "park again", base=a)
stop2 = c.at(c.text("C"), base=asked)
a2 = c.at(c.text("A"), "Owner answers there too", base=asked)
FIX, STOP = "one more fix round (", br.CAP_STOP
c.put(stop, a, a); c.expect(3, 0, "a newer C here beats the old A on origin: the run stops", says=STOP)
c.put(a, stop, a); c.expect(3, 0, "  and a newer C on origin beats the old A here, its tracking copy stale", says=STOP)
c.put(a, asked, asked); c.expect(3, 0, "a newer A here beats the old unanswered copies", says=FIX)
c.put(asked, a, asked); c.expect(3, 4, "a newer A on origin waits for this worktree's fast-forward: exit 4, no ask", says="the next step waits for a run to end")
c.put(a, later, a); c.expect(0, 2, "a later park on origin stands over the answered one", item="open for the owner: %s D2" % c.rel)
c.put(a, stop2, asked); c.expect(0, 2, "diverged copies that conflict (A here, C there): stands, naming no ask")
c.put(a, a2, asked); c.expect(3, 0, "diverged copies with the one same A: the fix round", says=FIX)
c.put(stop, stop2, asked); assert c.take() == 0
taken = [t.get("pick") for t in br.trailers(c.wt, br.ref_tip(c.wt, br.round_ref(c.branch))) if t["kind"] == "park-taken"]
print("  %s   diverged copies with the one same C: the stop is recorded as taken" % ("ok  " if taken == ["stop"] else "FAIL"))
bad += taken != ["stop"]
c.put(c.at("# Brief\n", "no item here", base=c.seed), a, a); c.expect(3, 2, "an A only on a copy this one diverged from: no wait for a fast-forward")
c.put(a, c.at(c.text(""), "park, rewritten", base=c.seed), a); c.expect(0, 2, "a diverged copy still unanswered clears no stop")
c.put(c.at(None, "the brief curated off", base=a), a, a); c.expect(3, 3, "a brief this branch dropped after its answer: no item here, as main")
c.put(a, a, a); c.git("update-ref", "refs/remotes/origin/" + c.branch, c.git("rev-parse", a + "^{tree}"))
c.expect(2, 2, "a copy that does not read clears nothing, and judges none", item=br.PARK_UNREAD)
c.git("update-ref", "-d", "refs/remotes/origin/" + c.branch); c.git("remote", "set-url", "origin", c.wt + ".gone")
c.expect(2, 2, "  nor does an origin out of reach", item=br.PARK_UNREAD)
with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
    rc = br.main(["parked", "--read", "--vendor", c.wt])
print("  %s   the command's exit 2 for it prints no stands line" % ("ok  " if (rc, out.getvalue()) == (2, "") else "FAIL"))
bad += (rc, out.getvalue()) != (2, "")

w = Copies("writer")
asked = w.at(w.text(""), "park")
a = w.at(w.text("A"))
w.put(a, a)
assert w.take() == 0
w.expect(3, 0, "a taken A still reads", says=FIX)
w.put(w.at(w.text("C"))); w.at(w.text("A"), "Builder rewrites the answer" + AGENT)
w.expect(0, 2, "a builder's A over the owner's C is no answer, whatever a run once took")
w.put(w.at(w.text(""), "the answer withdrawn", base=a)); w.at(w.text("A"), RESTORE)
w.expect(0, 2, "  nor is one typed under a restore's words where the item was still there")
w.put(w.at(w.text("C"), base=a)); w.at(w.text("A").replace("build stopped", "build has stopped"), RESTORE)
w.expect(0, 2, "  its title reworded alike")
w.put(w.at(w.text("A"), "Docs: my notes" + AGENT, base=w.seed), w.seed)
w.expect(0, 2, "  nor the item brought back by a commit that is no restore")
w.put(w.at(w.text("A"), RESTORE, base=w.seed), w.seed)
w.expect(3, 0, "a generated restore of the missing item reuses the accepted take", says=FIX)
w.put(w.at(w.text("A").replace("one more fix round", "one more fix round, and the redesign"), RESTORE, base=w.seed), w.seed)
w.expect(0, 2, "  never with an option's terms changed")
w.put(w.at(w.text("C"), base=a)); assert w.take() == 0
w.put(w.at(w.text("A"), RESTORE, base=w.seed), w.seed)
w.expect(0, 2, "  nor once a later C was taken")
w.put(w.at(w.text("C"), RESTORE, base=w.seed), w.seed)
w.expect(3, 0, "  whose own restore stops the run", says=STOP)

u = Copies("unpushed")
a = u.at(u.text("A")); stop = u.at(u.text("C"), base=a); u.put(a, a); ref = br.round_ref(u.branch)
for tip in (a, stop):
    u.put(tip, tip); assert u.take() == 0
older = br.ref_tip(u.wt, ref)
br.append(u.wt, u.branch, "the A again", "park-taken item=D1 pick=fix doc=%s session=third" % u.rel)
u.git("push", "-q", "-f", "origin", older + ":" + ref)   # the last take's push failed: origin's copy ends on the C
u.put(u.at(u.text("A"), RESTORE, base=u.seed), u.seed); out = io.StringIO()
with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
    rc = br.parked(u.wt, u.branch, vendor=True)
print("  %s   a take origin lacks yet is the newest, whatever origin's shorter copy ends on" % ("ok  " if rc == 0 else "FAIL %s" % out.getvalue()))
bad += rc != 0

o = Copies("legacy")
o.put(o.at(o.text("A"), RESTORE), o.seed)
o.expect(0, 2, "a restore with no take on the round ref is an agent's pick")
br.append(o.wt, o.branch, "an older take", "park-taken item=D1 pick=fix doc=%s session=old" % o.rel)
o.expect(3, 0, "  and with an older take, which names the letter alone, the taken A", says=FIX)
o.put(o.at(o.text("A"), "Builder's pick" + AGENT, base=o.seed), o.seed)
o.expect(0, 2, "  which covers no other commit of it")

j, k = Copies("judged"), br.keel()
plain = j.text("A - once the notes are out")
j.put(j.at(plain), j.seed)
j.expect(0, 2, "a conditional A no intake judged stands", item="open for the owner: %s D1" % j.rel)
judged = k.mark_nopicks(plain, {"D1"}, judged={"verdicts": {k.condition_state(k.parse(plain)[1][0])[2]: True}})[0]
j.at(judged, "Intake judges the condition" + AGENT); assert j.take() == 0
j.put(j.at(judged, RESTORE, base=j.seed), j.seed)
j.expect(3, 0, "  judged and taken, its restore with the grant reads A", says=FIX)
j.put(j.at(plain, RESTORE, base=j.seed), j.seed)
j.expect(0, 2, "  and its restore without the grant does not", item="open for the owner: %s D1" % j.rel)
# answer-road-redo S5: what a vendor run acts on where a Redesign? hit stands, by the same rule: `hit --vendor` and
# `answer --vendor` in the worktree, `stands --vendor` from the refs
PLAN, FILES = "docs/plan.md", "Steps: S2 of docs/plan.md\n"


class Hits(Copies):
    """A branch whose round ref holds an armed hit on ROAD; text() is its plan with the hit's item."""
    def __init__(self, name, road=" road=ask"):
        super().__init__(name)
        self.brief, self.rel, self.ref = self.rel, PLAN, br.round_ref(self.branch)
        self.at("# plan\n", "the brief")
        self.armed(road)

    def armed(self, road):
        self.hit = br.append(self.wt, self.branch, "Review round 3", "round 3 found=7 fixed=7 left=0 check=green added=0 "
                             "source=build session=x tip=- work=%s armed=A%s" % (br.work_of(FILES), road))[0]

    def text(self, answer, n=2):
        return ("# plan\n\n- **D%d — %s: the build's review loop is not converging** (rule A)\n  - A — split and redo: this branch stops\n"
                "  - B — continue one more cap: counted afresh\n  - C — land as is: handed over\n\n  Reversible: no\n\n"
                "  ➤ Answer: %s\n" % (n, br.hit_title(self.branch, self.hit), answer))

    def at(self, body, message="Owner answers", base=None):
        path = os.path.join(self.wt, self.brief)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(FILES)
        return super().at(body, message, base)

    def run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        br._SYNCED.clear()   # each verb is a process of its own
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = br.main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def expect(self, hit, line, stands, what):
        global bad
        rc, out, err = self.run("hit", "--item", "--vendor", self.wt)
        said, st = (out.splitlines()[1:] or [""])[0], self.run("stands", "--vendor", self.wt, self.branch)
        ok = (rc, said, st[0]) == (hit, line, stands) and (rc == 2) == bool(err) and not self.git("for-each-ref", "refs/build-review-stands")
        print("  %s   %s" % ("ok  " if ok else "FAIL", what) + ("" if ok else ": %s" % [rc, out, err, st]))
        bad += not ok

    def take(self, rc, what, says=""):
        """`answer --vendor`: only a taken one (0) moves the round ref, on origin and here alike."""
        global bad
        here, there = self.git("rev-parse", self.ref), self.git("ls-remote", "origin", self.ref).split("\t")[0]
        got = self.run("answer", "--vendor", self.wt)
        now = self.git("rev-parse", self.ref), self.git("ls-remote", "origin", self.ref).split("\t")[0]
        ok = got[0] == rc and says in got[1] + got[2] and (now[0] == now[1] != here if rc == 0 else now[0] == here)
        print("  %s   %s" % ("ok  " if ok else "FAIL", what) + ("" if ok else ": %s %s" % (got, [here, there, now])))
        bad += not ok


GO, LAND, NOT = "vendor: continue docs/plan.md D2", "vendor: land docs/plan.md D2", "no validated B"
h = Hits("hits")
none = h.at("# plan\n", "no item yet")
ask = h.at(h.text(""), "asked")
b, a, land = h.at(h.text("B")), h.at(h.text("A"), base=ask), h.at(h.text("C"), base=ask)
agents = h.at(h.text("B"), "Builder answers" + AGENT, base=ask)
edited = h.at(h.text("B").replace("continue one more cap", "land as is"), base=ask)
cond = h.at(h.text("B - once the notes are out"), base=ask)
twice = h.at(h.text("B") + h.text("A", 3).split("\n", 2)[2], base=ask)
other = h.at(h.text("B").replace(h.hit[:9], "123456789"), base=none)
open_line, done = "open for the owner: docs/plan.md D2", "answered by the owner: docs/plan.md D2"
h.put(none, none); h.expect(0, "vendor: unwritten", 3, "an owner's hit nobody wrote an item of: a vendor run writes it")
out = h.run("stands", "--vendor", h.wt, h.branch)[1]
print("  %s   its exit 3 names it, for the queue" % ("ok  " if "is not written yet" in out else "FAIL %s" % out)); bad += "is not written yet" not in out
h.take(2, "  which is no answer to take", NOT)
h.put(ask, none); h.expect(0, "vendor: unwritten", 3, "an open item origin never held was asked of nobody: the run relays it"); h.take(2, "  and nothing is taken", NOT)
h.put(ask, ask); h.expect(0, open_line, 0, "an open item origin holds is the owner's"); h.take(2, "  and nothing is taken", NOT)
h.put(b, ask); h.expect(0, GO, 3, "the owner's B: a vendor run goes on")
h.put(land, land); h.expect(0, LAND, 3, "the owner's C: a vendor run lands as is (S6)")
for tip, line, what in ((a, done, "A is a Claude run's"), (agents, "", "a builder's own B is no answer"),
                        (edited, "", "nor a B whose option was rewritten"), (cond, open_line, "nor a condition nobody judged"),
                        (twice, done, "nor one of two items of the hit")):
    h.put(tip, tip); h.expect(0, line, 0, "  " + what); h.take(2, "    and is not taken", NOT)
h.put(other, other); h.expect(0, "vendor: unwritten", 3, "  another hit's B answers nothing here")
h.put(ask, b); h.expect(2, "", 3, "a B on origin alone waits for this worktree's fast-forward"); h.take(2, "  not taken from here")
h.put(b, h.at(h.text("A"), base=b)); h.expect(2, "", 0, "a B here that origin's newer copy takes back to A is no B"); h.take(2, "  nor taken")
h.put(b, h.at(h.text("C"), base=b)); h.expect(2, "", 3, "a B here behind origin's newer C waits for fast-forward"); h.take(2, "  nor taken")
h.put(b, a); h.expect(0, done, 0, "diverged copies that answer apart settle nothing")
h.put(b, agents); h.expect(0, done, 0, "  nor where one of them is a builder's")
h.put(b, b); h.git("update-ref", "refs/remotes/origin/" + h.branch, h.git("rev-parse", b + "^{tree}"))
h.expect(2, "", 2, "a copy that does not read clears nothing"); h.take(2, "  and takes nothing", "does not read")
h.git("update-ref", "-d", "refs/remotes/origin/" + h.branch); h.git("remote", "set-url", "origin", h.wt + ".gone")
h.expect(2, "", 2, "nor does an origin out of reach")
h.git("remote", "set-url", "origin", h.wt + ".git")
hook = os.path.join(h.wt + ".git", "hooks", "pre-receive")
with open(hook, "w") as f:
    f.write("#!/bin/sh\nexit 1\n")
os.chmod(hook, 0o755)
h.take(2, "a continue origin refuses is taken nowhere", "not read to hold")
os.unlink(hook)
real = br.trailer_commit


def raced(*a):   # another host's round lands on origin between the judgement and the push
    br.trailer_commit = real
    late = real(h.wt, h.git("rev-parse", h.ref), "Review round 4", "round 4 found=1 fixed=1 left=0 session=y")[0]
    h.git("push", "-q", "origin", late + ":" + h.ref)
    return real(*a)


br.trailer_commit = raced
h.take(2, "nor one over a round ref that moved", "not read to hold")
h.git("push", "-q", "-f", "origin", h.git("rev-parse", h.ref) + ":" + h.ref)
os.environ["CLAUDE_CODE_SESSION_ID"] = "vend"
rc, _, err = h.run("answer", h.wt, PLAN, "D5", "--vendor")
print("  %s   it takes no doc or item from its caller" % ("ok  " if rc == 2 and "name no doc" in err else "FAIL %s" % err)); bad += rc != 2
h.take(0, "the B is taken: origin holds the continue before this host's ref moves", "continue recorded")
last = br.trailers(h.wt, h.git("rev-parse", h.ref))[-1]
want = dict(kind="continue", session="vend", hit=h.hit, doc=PLAN, item="D2", pick="B", answer=b, tip=b)
print("  %s   bound to the full hit, the doc, the item, the answer's commit and the tip judged" % ("ok  " if {k: last.get(k) for k in want} == want else "FAIL %s" % last))
bad += {k: last.get(k) for k in want} != want
h.take(3, "  and once: no question stands after it")
h.expect(3, "", 3, "  nor does the hit")
says = lambda: h.run("hit", "--vendor", h.wt)[1].strip()
TAKEN, own = "vendor: taken docs/plan.md D2", os.path.join(h.wt, h.brief)
for what, name, text, want in (   # the answer is the work's it was given on, whatever tools append to that work's brief
        ("a hand-back and an answered item in the brief", own, FILES + "\n- **D4 — x?** (y)\n  ➤ Answer: A\n\n## Continue from here (requeued from h, 1 May)\n\nCut.\n", TAKEN),
        ("a section a person headed so", own, FILES + "\n## Continue from here (the skipper)\n\nBuild more.\n", ""),
        ("an item in keel's other bold forms", own, FILES + "\n1. **D4 — x?** (y)\n  ➤ Answer: A\n\n**D5 — z?**\n➤ Answer: B\n", TAKEN),
        ("a fix round under an answered item", own, FILES + "\n- **D4 — x?** (y)\n  ➤ Answer: A\n\n## Fix round 1\n\nFix it.\n", ""),
        ("a section of new work under an answered item", own, FILES + "\n- **D4 — x?** (y)\n  ➤ Answer: A\n\n## Owner's change\n\nMore.\n", ""),
        ("a smaller heading of new work there", own, FILES + "\n- **D4 — x?** (y)\n  ➤ Answer: A\n\n### And this\n\nMore.\n", ""),
        ("work changed under a task that cites a decision", own, FILES + "\n- **D9-A** keep it\n- and more\n", ""),
        ("other fenced code", own, FILES + "\n```\nexport as csv\n```\n", ""),
        ("a command in an answer", own, FILES + "\n- **D4 — x?** (y)\n  ➤ Answer: A, run `keel step docs/plan.md S3 done`\n", TAKEN),
        ("a build's fix round", own, FILES + "\n## Build fix round 1\n\nFix it.\n", ""),
        ("a next step's text in the same file", own, "Steps: S3 of docs/plan.md\n", ""),
        ("a next step's brief written under it", own, FILES + "\n## Build fix round 1\n\nFix it.\n\n# S3\n\nSteps: S3 of docs/plan.md\n", ""),
        ("a later brief of the next step", own.replace("2026-", "2027-"), "Steps: S3 of docs/plan.md\n", ""),
        ("the same work in a later brief", own.replace("2026-", "2027-"), FILES, TAKEN)):
    with open(name, "w") as f:
        f.write(text)
    h.git("add", "-A"); h.git("commit", "-qm", "a brief")   # what HEAD holds counts, no uncommitted brief
    got = says()
    print("  %s   taken, then %s: %s" % ("ok  " if got == want else "FAIL %s" % got, what, "the same work" if want else "not that work's"))
    bad += got != want
    h.git("reset", "-q", "--hard", "HEAD^")
first = says(); br.append(h.wt, h.branch, "Review round 1", "round 1 found=0 fixed=0 left=0 check=green source=build session=z")
print("  %s   it reads as taken until a round follows it" % ("ok  " if (first, says()) == ("vendor: taken docs/plan.md D2", "") else "FAIL %s" % first))
bad += (first, says()) != ("vendor: taken docs/plan.md D2", "")
h.git("remote", "set-url", "origin", h.wt + ".gone"); h.expect(2, "", 2, "no hit here says nothing while origin does not read")
rc = h.run("hit", h.wt)[0]
print("  %s   the plain read keeps this host's count" % ("ok  " if rc == 3 else "FAIL %s" % rc)); bad += rc != 3

l = Hits("hit-latin")
l.put(l.at(l.text("")), l.seed)
with open(os.path.join(l.wt, PLAN), "ab") as f:
    f.write(b"\xef\n")
l.git("commit", "-qam", "a byte that is no UTF-8"); tip = l.git("rev-parse", "HEAD"); l.put(tip, tip)
rcs = [l.run("hit", "--item", "--vendor", l.wt)[0], l.run("stands", "--vendor", l.wt, l.branch)[0]]
print("  %s   a doc with a byte that is no UTF-8 leaves the question standing, no crash" % ("ok  " if rcs == [0, 0] else "FAIL %s" % rcs))
bad += rcs != [0, 0]
s = Hits("hit-split", " road=split")
s.put(s.at("# plan\n")); s.expect(0, "road: split", 3, "a hit on the split road is read as before")
s.put(s.at(s.text("B"))); s.expect(0, "", 3, "  its answered item too: no vendor run acts on it"); s.take(2, "  nor takes it", NOT)
br.append(s.wt, s.branch, *br.road_trailer(s.hit)); s.expect(0, GO, 3, "  until the round ref moves it to the owner's road")
g = Hits("hit-legacy", "")
g.put(g.at(g.text("B"))); g.expect(0, done, 0, "a hit whose round names no road is a Claude run's")
first = g.hit   # a replay onto origin's tip keeps the hit's first identity, which its item names
g.git("update-ref", "-d", g.ref); g.git("push", "-q", "origin", ":" + g.ref)
g.armed(" road=ask\nReplayed-From: " + first); g.hit = first
g.expect(0, GO, 3, "a replayed hit is bound by its first id"); g.take(0, "  and answered by it")
print("  %s   the continue names that id" % ("ok  " if br.trailers(g.wt, g.git("rev-parse", g.ref))[-1]["hit"] == first else "FAIL"))
bad += br.trailers(g.wt, g.git("rev-parse", g.ref))[-1]["hit"] != first

# answer-road-redo S6 (Case 2 + standing_land): vendor Redesign? C stamping in a disposable clean checkout,
# single Build-review: land trailer with dual exact-lease atomic push, zero-change forward commit, and standing_land
# across the newer of local & origin round refs
class LandHits(Hits):
    """A branch with a real Course doc (S2 open or done) and an armed Redesign? hit answered C."""
    def __init__(self, name, step_status="not started", brief_text=None):
        self._step_status = step_status
        self._brief_text = FILES if brief_text is None else brief_text
        super().__init__(name)

    def armed(self, road):
        self.hit = br.append(self.wt, self.branch, "Review round 3", "round 3 found=7 fixed=7 left=0 check=green added=0 "
                             "source=build session=x tip=- work=%s armed=A%s" % (br.work_of(self._brief_text), road))[0]

    def at(self, body, message="Owner answers", base=None):
        path = os.path.join(self.wt, self.brief)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(self._brief_text)
        return Copies.at(self, body, message, base)

    def plan(self, answer=""):
        return ("# plan\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 1 steps done\n\n"
                "## Action plan\n\n- **S2 — build it** — the work · session `sr-worker` | project `repo` · "
                "status: %s\n\n## Open feedback\n\n"
                "- **D2 — %s: the build's review loop is not converging** (rule A)\n"
                "  - A — split and redo: this branch stops\n"
                "  - B — continue one more cap: counted afresh\n"
                "  - C — land as is: handed over\n\n  Reversible: no\n\n  ➤ Answer: %s\n"
                % (self._step_status, br.hit_title(self.branch, self.hit), answer))

    def refs_now(self):
        return (self.git("rev-parse", "HEAD"),
                self.git("rev-parse", self.ref),
                self.git("ls-remote", "origin", "refs/heads/" + self.branch).split("\t")[0],
                self.git("ls-remote", "origin", self.ref).split("\t")[0])


def check_s6(cond, label, detail=""):
    global bad
    print("  %s   %s%s" % ("ok  " if cond else "FAIL", label, "" if cond else ": %r" % (detail,)))
    bad += not cond


import json
os.environ["CLAUDE_CODE_SESSION_ID"] = "vend-c"
lc = LandHits("land-c")
ask_c = lc.at(lc.plan(""), "asked")
ans_c = lc.at(lc.plan("C"), "Owner answers C", base=ask_c)
lc.put(ans_c, ans_c)
lc.expect(0, LAND, 3, "S6: C reads vendor: land and clears stands --vendor")
# 1. Invalid session id or dirty worktree refuses and publishes nothing
snap = lc.refs_now()
os.environ["CLAUDE_CODE_SESSION_ID"] = "-"
rc, out, err = lc.run("answer", "--vendor", "--expect", "land", "--cli", "codex", "--json", lc.wt)
os.environ["CLAUDE_CODE_SESSION_ID"] = "vend-c"
check_s6(rc == 2 and "land held:" in err and lc.refs_now() == snap, "S6: invalid session id refuses and publishes nothing", (rc, err))
dirty_f = os.path.join(lc.wt, "dirty.txt")
with open(dirty_f, "w") as f:
    f.write("dirt\n")
rc, out, err = lc.run("answer", "--vendor", "--expect", "land", "--cli", "codex", "--json", lc.wt)
check_s6(rc == 2 and "land held:" in err and lc.refs_now() == snap, "S6: dirty worktree publishes nothing", (rc, err, lc.refs_now(), snap))
os.unlink(dirty_f)
# 2. Failed stamp (step not in tree) refuses and publishes nothing
lm = LandHits("land-miss", brief_text="Steps: S99 of docs/plan.md\n")
lm_c = lm.at(lm.plan("C"), "Owner answers C")
lm.put(lm_c, lm_c)
snap_m = lm.refs_now()
rc, out, err = lm.run("answer", "--vendor", "--expect", "land", "--cli", "codex", "--json", lm.wt)
check_s6(rc == 2 and "land held:" in err and lm.refs_now() == snap_m, "S6: missing step refuses and publishes nothing", (rc, err))
# 3. Stale branch lease (rival branch commit lands on origin right before push) rejects BOTH refs atomically
snap = lc.refs_now()
real_tc = br.trailer_commit


def race_branch(*a):
    br.trailer_commit = real_tc
    rival = lc.at(lc.plan("C") + "\n<!-- rival -->\n", "rival", base=ans_c)
    lc.git("push", "-q", "origin", rival + ":refs/heads/" + lc.branch)
    lc.git("reset", "-q", "--hard", ans_c)
    return real_tc(*a)


br.trailer_commit = race_branch
rc, out, err = lc.run("answer", "--vendor", "--expect", "land", "--cli", "codex", "--json", lc.wt)
now = lc.refs_now()
check_s6(rc == 2 and now[0] == snap[0] and now[1] == snap[1] and now[3] == snap[3] and now[2] != snap[2],
         "S6: stale branch lease rejects both refs atomically and mutates nothing locally", (rc, err, now, snap))
lc.put(ans_c, ans_c); lc.git("update-ref", "refs/remotes/origin/" + lc.branch, ans_c)
# 4. Stale round-ref lease rejects BOTH refs atomically
snap = lc.refs_now()


def race_round(*a):
    br.trailer_commit = real_tc
    late = real_tc(lc.wt, lc.git("rev-parse", lc.ref), "Review round 4", "round 4 found=1 fixed=1 left=0 session=y")[0]
    lc.git("push", "-q", "origin", late + ":" + lc.ref)
    return real_tc(*a)


br.trailer_commit = race_round
rc, out, err = lc.run("answer", "--vendor", "--expect", "land", "--cli", "codex", "--json", lc.wt)
now = lc.refs_now()
check_s6(rc == 2 and now[0] == snap[0] and now[1] == snap[1] and now[2] == snap[2] and now[3] != snap[3],
         "S6: stale round-ref lease rejects both refs atomically and mutates nothing locally", (rc, err, now, snap))
lc.git("push", "-q", "-f", "origin", lc.git("rev-parse", lc.ref) + ":" + lc.ref)
# 5. Remote without --atomic support publishes nothing
lc.git("--git-dir=" + lc.wt + ".git", "config", "receive.advertiseAtomic", "false")
snap = lc.refs_now()
rc, out, err = lc.run("answer", "--vendor", "--expect", "land", "--cli", "codex", "--json", lc.wt)
check_s6(rc == 2 and "land held:" in err and lc.refs_now() == snap, "S6: remote without --atomic publishes nothing", (rc, err))
lc.git("--git-dir=" + lc.wt + ".git", "config", "--unset", "receive.advertiseAtomic")
# 6. Answer changed between stamping and publication is caught before push
import vendorlib as _vl
snap = lc.refs_now()
real_ss = _vl.stamp_steps


def race_choice(*a, **kw):
    _vl.stamp_steps = real_ss
    res = real_ss(*a, **kw)
    revoked = lc.at(lc.plan("A"), "Owner changed to A", base=ans_c)
    lc.git("push", "-q", "origin", revoked + ":refs/heads/" + lc.branch)
    lc.git("reset", "-q", "--hard", ans_c)
    return res


_vl.stamp_steps = race_choice
rc, out, err = lc.run("answer", "--vendor", "--expect", "land", "--cli", "codex", "--json", lc.wt)
now = lc.refs_now()
check_s6(rc == 2 and now[0] == snap[0] and now[1] == snap[1] and now[3] == snap[3],
         "S6: changed choice between stamping and publication publishes nothing", (rc, err, now, snap))
lc.put(ans_c, ans_c); lc.git("update-ref", "refs/remotes/origin/" + lc.branch, ans_c)
# 7. Happy path: stamps S2 in disposable clean checkout, publishes single Build-review: land + stamped tip atomically
pre_brief_blob = lc.git("rev-parse", ans_c + ":" + lc.brief)
pre_round = lc.git("rev-parse", lc.ref)
rc, out, err = lc.run("answer", "--vendor", "--expect", "land", "--cli", "codex", "--json", lc.wt)
info = json.loads(out) if rc == 0 else {}
now = lc.refs_now()
last_t = br.trailers(lc.wt, now[1])[-1]
want_t = dict(kind="land", session="vend-c", hit=lc.hit, doc=PLAN, item="D2", pick="C", answer=ans_c,
              brief="%s@%s" % (lc.brief, pre_brief_blob), tip=now[0])
check_s6(rc == 0 and now[0] == now[2] and now[1] == now[3] and now[0] != ans_c and lc.git("rev-parse", now[0] + "^") == ans_c,
         "S6: atomic dual-lease push advances branch and round ref together", (rc, err, now))
check_s6(lc.git("rev-parse", now[1] + "^") == pre_round and {k: last_t.get(k) for k in want_t} == want_t and "completion" not in last_t,
         "S6: single Build-review: land trailer carries full hit, answer, session, brief path@blob, result tip, no completion=", last_t)
check_s6("status: done " in lc.git("show", now[0] + ":" + PLAN) and info.get("stamped") == [[PLAN, "S2"]],
         "S6: S2 stamped done on committed tip", info)
check_s6(lc.run("answer", "--vendor", lc.wt)[0] == 3, "S6: second answer --vendor sees no open hit (exit 3)")
# 8. Zero-change forward commit when step is already done (and when brief names no steps)
lz = LandHits("land-zero", step_status="done 2026-12-28 " + "claude/laptop/2026-10-02-land-zero")
lz_c = lz.at(lz.plan("C"), "Owner answers C")
lz.put(lz_c, lz_c)
rc, out, err = lz.run("answer", "--vendor", "--expect", "land", "--cli", "codex", "--json", lz.wt)
lz_now = lz.refs_now()
check_s6(rc == 0 and lz_now[0] == lz_now[2] != lz_c and lz.git("rev-parse", lz_now[0] + "^") == lz_c
         and lz.git("rev-parse", lz_now[0] + "^{tree}") == lz.git("rev-parse", lz_c + "^{tree}"),
         "S6: zero-change forward commit created when steps already done", (rc, err, lz_now))
# 9. standing_land across the newer of local & origin round refs, supersession, uncommitted brief edit, park/legacy lands
rc_sl, out_sl, err_sl = lc.run("standing-land", lc.wt)
sl = json.loads(out_sl) if rc_sl == 0 else {}
check_s6(rc_sl == 0 and sl.get("session") == "vend-c" and sl.get("tip") == now[0] and sl.get("hit") == lc.hit,
         "S6: standing-land reads published vendor land", (rc_sl, out_sl, err_sl))
rc_h, out_h, _ = lc.run("hit", "--item", "--vendor", lc.wt)
check_s6(rc_h == 3 and out_h.strip() == "vendor: landed vend-c %s %s %s D2" % (now[0], lc.hit, PLAN),
         "S6: hit --vendor reports vendor: landed beside exit 3", (rc_h, out_h))
# uncommitted brief edit counts for nothing
with open(os.path.join(lc.wt, lc.brief), "a") as f:
    f.write("\n## Uncommitted task\n")
check_s6(lc.run("standing-land", lc.wt)[0] == 0, "S6: uncommitted brief edit does not change standing_land")
lc.git("checkout", "-q", "--", lc.brief)
# local round ref behind origin's land: origin (newer) wins
lc.git("update-ref", lc.ref, pre_round)
check_s6(lc.run("standing-land", lc.wt)[0] == 0, "S6: standing-land picks newer origin round ref over older local")
lc.git("update-ref", lc.ref, now[1])
# origin round ref behind local's land: local (newer) wins
lc.git("push", "-q", "-f", "origin", pre_round + ":" + lc.ref)
check_s6(lc.run("standing-land", lc.wt)[0] == 0, "S6: standing-land picks newer local round ref over older origin")
# diverged local and origin round refs fail closed (exit 2)
div_r = real_tc(lc.wt, pre_round, "Review round 4", "round 4 found=1 fixed=1 left=0 session=y")[0]
lc.git("push", "-q", "-f", "origin", div_r + ":" + lc.ref)
rc_div, _, err_div = lc.run("standing-land", lc.wt)
check_s6(rc_div == 2 and br.HIT_UNJUDGED in err_div, "S6: diverged local and origin round refs fail closed (exit 2)", (rc_div, err_div))
div_before = lc.refs_now()
rc_div_hit, _, err_div_hit = lc.run("hit", "--item", "--vendor", lc.wt)
check_s6(rc_div_hit == 2 and br.HIT_UNJUDGED in err_div_hit and lc.refs_now() == div_before,
         "S6: vendor hit preflight refuses divergence without replaying or publishing the land", (rc_div_hit, err_div_hit))
lc.git("push", "-q", "-f", "origin", now[1] + ":" + lc.ref)
# dispatched trace note does not supersede standing_land
br.append(lc.wt, lc.branch, "Dispatched: land-c", "dispatched")
check_s6(lc.run("standing-land", lc.wt)[0] == 0, "S6: Build-review: dispatched note does not supersede standing_land")
# worktree behind landed tip fails closed (exit 2)
lc.git("reset", "-q", "--hard", ans_c)
rc_bh, _, err_bh = lc.run("standing-land", lc.wt)
check_s6(rc_bh == 2 and br.HIT_UNJUDGED in err_bh, "S6: worktree behind landed tip waits (exit 2)", (rc_bh, err_bh))
# worktree diverged from landed tip fails closed (exit 2)
div_tip = lc.at(lc.plan("C") + "\n<!-- diverged -->\n", "diverged tip", base=ans_c)
lc.git("reset", "-q", "--hard", div_tip)
rc_dt, _, err_dt = lc.run("standing-land", lc.wt)
check_s6(rc_dt == 2 and br.HIT_UNJUDGED in err_dt, "S6: worktree diverged from landed tip waits (exit 2)", (rc_dt, err_dt))
lc.git("reset", "-q", "--hard", now[0])
# partial publish / missing landed tip commit fails closed (exit 2)
ghost = "f" * 40
ghost_sha = real_tc(lc.wt, pre_round, "Review loop: land with unpushed tip",
                    "land session=vend-c hit=%s doc=%s item=D2 pick=C answer=%s brief=%s@%s tip=%s work=%s"
                    % (lc.hit, PLAN, ans_c, lc.brief, pre_brief_blob, ghost, br.work_of(FILES)))[0]
lc.git("update-ref", lc.ref, ghost_sha)
lc.git("push", "-q", "-f", "origin", ghost_sha + ":" + lc.ref)
rc_gh, _, err_gh = lc.run("standing-land", lc.wt)
check_s6(rc_gh == 2 and br.HIT_UNJUDGED in err_gh, "S6: missing/unfetched landed tip fails closed (exit 2)", (rc_gh, err_gh))
lc.git("update-ref", lc.ref, now[1])
lc.git("push", "-q", "-f", "origin", now[1] + ":" + lc.ref)
# committed new brief / commit past landed tip supersedes standing_land (later task proceeds normally)
with open(os.path.join(lc.wt, lc.brief), "w") as f:
    f.write("Steps: S3 of docs/plan.md\n")
lc.git("commit", "-qam", "later task")
check_s6(lc.run("standing-land", lc.wt)[0] == 3, "S6: later task commit past landed tip clears standing_land (exit 3)")
lc.git("reset", "-q", "--hard", now[0])
# newer round supersedes standing_land
br.append(lc.wt, lc.branch, "Review round 1", "round 1 found=0 fixed=0 left=0 check=green source=build session=z")
check_s6(lc.run("standing-land", lc.wt)[0] == 3, "S6: newer round supersedes standing_land (exit 3)")
# park land and legacy plain land never count as standing_land
for label, trl in (("park land", "land session=p by=park"), ("legacy land", "land session=p"),
                   ("pilot completion=", "land session=p hit=%s doc=%s item=D2 pick=C answer=%s brief=%s@%s tip=%s completion=done"
                    % (lc.hit, PLAN, ans_c, lc.brief, pre_brief_blob, now[0]))):
    p_sha = real_tc(lc.wt, pre_round, "Review loop: " + label, trl)[0]
    lc.git("update-ref", lc.ref, p_sha)
    lc.git("push", "-q", "-f", "origin", p_sha + ":" + lc.ref)
    check_s6(lc.run("standing-land", lc.wt)[0] == 3, "S6: %s grants no standing_land (exit 3)" % label)
sys.exit(bool(bad))
PY
mkdir -p "$T/park-copies"; python3 "$T/park-copies.py" "$B/build-review" "$T/park-copies" || fails=$((fails+1))
unset BUILD_REVIEW_DISPATCH BUILD_REVIEW_ASK
lane_out ) > "$T/lane2.out" 2>&1 & lane_on 2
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
check "$(js "$R8" 'd["split_ref"], d["build_tip"] == d["tip"]')" "('docs/plan.md#S2', True)" "  the child step by name, and the commit it ended on"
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

lane_copy 3; ( lane_in 3
echo "-- a vendor's land-split is proved on origin before it ends, and a retry sends the same trailer (early-redesign S10)"
# a clone of its own beside a bare origin (never the shared repo's remote): S1's build tripped twice, its split written
vsplit() { VO="$T/$1.git"; VW="$T/$1"; VB="claude/laptop/2026-12-22-$1"; VR="refs/build-review/$VB"
  git init -q --bare "$VO"; git clone -q "$VO" "$VW" 2>/dev/null; git -C "$VW" checkout -q -b main
  git -C "$VW" commit -q --allow-empty -m init; git -C "$VW" push -q origin main; git -C "$VW" checkout -q -b "$VB"
  mkdir -p "$VW/docs/handoff"
  printf '# %s (design, 2026-12-22)\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 1 steps done\n\n## Action plan\n\n- **S1 — build it** — the thing · session `sr-worker` | project `repo` · status: not started\n\n## Open feedback\n' "$1" > "$VW/docs/plan.md"
  printf 'Task: Build S1 of docs/plan.md\nSteps: S1 of docs/plan.md\n' > "$VW/docs/handoff/2026-12-22-$1.md"
  git -C "$VW" add docs; git -C "$VW" commit -q -m "plan and brief"
  for n in 9 8 7 7 6; do REGATTA_BUILD_AGENT=codex rnd "$1" "$VW" "$n" >/dev/null; done
  out=$(REGATTA_BUILD_AGENT=codex rnd "$1" "$VW" 6); check "$?" "6" "$1: a vendor's second trip, exit 6"
  has "$out" "then push the branch's tip, then \`build-review end" "  its evidence naming the push before the end"
  has "$(REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID="$1" br answer "$VW")" "then push the branch's tip, then end it" "  answer naming it too"
  out=$(REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID="$1" br split "$VW"); check "$?" "0" "  its split written"
  has "$out" "next: push the branch's tip, then build-review end" "  and the push named before the end"
  VT=$(git -C "$VW" rev-parse "$VR"); check "$(git -C "$VO" rev-parse "$VR")" "$VT" "  its hit on origin"; }
vend() { REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID="$1" br end "$2" --outcome land-split; }
vsplits() { git -C "$1" log --format=%B "$2" | grep -c '^Build-review: split'; }
vhook() { printf '#!/bin/sh\n%s\n' "$3" > "$1/hooks/$2"; chmod +x "$1/hooks/$2"; }

vsplit vs10a
out=$(vend vs10a "$VW"); check "$?" "2" "the branch's tip not on origin: not ended"
has "$out" "push the branch's tip first" "  saying what comes first"
check "$(git -C "$VW" rev-parse "$VR")" "$VT" "  no trailer written"
git -C "$VW" push -q origin "$VB"
vhook "$VO" pre-receive 'exit 1'
vlog=$(wc -l < "$BUILD_REVIEW_LOG" | tr -d ' ')
out=$(vend vs10a "$VW"); check "$?" "2" "origin refuses the split's push: not ended"
has "$out" "origin refused it" "  naming the refusal"
check "$(git -C "$VW" rev-parse "$VR") $(git -C "$VO" rev-parse "$VR")" "$VT $VT" "  the new trailer is off the local ref, and origin holds the open hit"
check "$(git -C "$VO" rev-parse "$VB")" "$(git -C "$VW" rev-parse HEAD)" "  the published branch stays"
check "$(js "$(rec "$VW")" 'bool(d.get("ended"))') $(wc -l < "$BUILD_REVIEW_LOG" | tr -d ' ')" "False $vlog" "  the loop open, nothing logged"
git -C "$VO" update-ref -d "$VR"
out=$(vend vs10a "$VW"); check "$?" "2" "origin lacks the hit itself and takes no push: not ended"
has "$out" "not on origin yet: end it again" "  saying a retry sends it, never to hold"
check "$(git -C "$VW" rev-parse "$VR")" "$VT" "  nothing written over a hit origin has not seen"
git -C "$VO" update-ref "$VR" "$VT"; rm "$VO/hooks/pre-receive"
mkdir -p "$T/ro10"; chmod 555 "$T/ro10"
out=$(BUILD_REVIEW_LOG="$T/ro10/sub/build-review.jsonl" vend vs10a "$VW"); check "$?" "2" "the push goes through and the log will not write: not ended"
chmod 755 "$T/ro10"
VS=$(git -C "$VW" rev-parse "$VR"); check "$(git -C "$VO" rev-parse "$VR") $(vsplits "$VW" "$VR")" "$VS 1" "  the split on origin, once"
git -C "$VO" update-ref "$VR" "$VT"; vhook "$VO" pre-receive 'exit 1'
out=$(vend vs10a "$VW"); check "$?" "2" "origin lost it and refuses the resumed push: not ended"
check "$(git -C "$VW" rev-parse "$VR")" "$VS" "  an earlier try's trailer is never taken back"
rm "$VO/hooks/pre-receive"
out=$(vend vs10a "$VW"); check "$?" "0" "the next try sends the same trailer and ends"
check "$(git -C "$VW" rev-parse "$VR") $(git -C "$VO" rev-parse "$VR") $(vsplits "$VW" "$VR")" "$VS $VS 1" "  never a second"
check "$(js "$(rec "$VW")" 'd["outcome"], d["split"]["step"], d["split"]["from"], d["split"]["trailer"] == sys.argv[3]' "$VS")" \
  "('land-split', 'S2', ['S1'], True)" "  the record ended on the trailer origin holds"
has "$(rtrl "$VW")" "session=vs10a hit=" "  naming its session"
has "$(rtrl "$VW")" "step=S2 doc=docs/plan.md from=S1 agent=codex" "  the remainder, the doc, the source step and the vendor"
out=$(vend vs10other "$VW"); check "$?" "2" "another session, the loop here ended already: refused"
REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=vs10other br end "$VW" --outcome clean >/dev/null
out=$(vend vs10other "$VW"); check "$?" "2" "  and still once its own empty record took that one's place"

vsplit vs10b
git -C "$VW" push -q origin "$VB"
# shellcheck disable=SC2016  # the hook's own shell expands it
vhook "$VO" post-receive 'kill -9 $PPID'
out=$(vend vs10b "$VW"); check "$?" "0" "the push lands and its reply is lost: read back from origin, ended"
check "$(git -C "$VO" rev-parse "$VR") $(vsplits "$VW" "$VR")" "$(git -C "$VW" rev-parse "$VR") 1" "  on one trailer"

vsplit vs10c
git -C "$VW" push -q origin "$VB"
git -C "$VW" config remote.origin.uploadpack false
out=$(vend vs10c "$VW"); check "$?" "2" "origin does not read: not ended"
has "$out" "does not read: end it again once it does" "  saying to try again, never to push"
check "$(git -C "$VW" rev-parse "$VR")" "$VT" "  and nothing written"
git -C "$VW" config --unset remote.origin.uploadpack
git -C "$VW" config remote.origin.receivepack false
out=$(vend vs10c "$VW"); check "$?" "2" "a push with no answer: not ended"
has "$out" "nobody can say whether origin took it" "  saying so"
check "$(vsplits "$VW" "$VR")" "1" "  its trailer stays for the next try"
git -C "$VW" config --unset remote.origin.receivepack
vnew=$(printf 'Another host\n\nBuild-review: continue session=z by=owner\n' | git -C "$VO" commit-tree "$(git -C "$VO" mktree < /dev/null)" -p "$VT")
git -C "$VO" update-ref "$VR" "$vnew"
out=$(vend vs10c "$VW"); check "$?" "2" "another host answered the hit meanwhile: held"
check "$(git -C "$VO" log -1 --format=%B "$VR" | grep '^Build-review:' | cut -d' ' -f1-2)" "Build-review: replayed-split" \
  "  the unsent split is copied over that answer as none"
check "$(js "$(rec "$VW")" 'bool(d.get("ended"))')" "False" "  the loop stays open"
# vover NAME WORDS TRAILER: origin takes TRAILER while NAME's split stands unsent here
vover() { git -C "$VW" push -q origin "$VB"; git -C "$VW" config remote.origin.receivepack false
  vend "$1" "$VW" >/dev/null; check "$(vsplits "$VW" "$VR")" "1" "$1: a split that never reached origin"
  git -C "$VW" config --unset remote.origin.receivepack
  vnew=$(printf 'Another host\n\nBuild-review: %s\n' "$3" | git -C "$VO" commit-tree "$(git -C "$VO" mktree < /dev/null)" -p "$VT")
  git -C "$VO" update-ref "$VR" "$vnew"
  out=$(vend "$1" "$VW"); check "$?" "2" "  another host $2 meanwhile: held"
  check "$(git -C "$VO" log -1 --format=%B "$VR" | grep '^Build-review:' | cut -d' ' -f1-2) $(vsplits "$VO" "$VR")" \
    "Build-review: replayed-split 0" "  the unsent split is copied over it as none"; }
vsplit vs10y; vover vs10y "recorded a round" "round 7 found=1 session=z"
vsplit vs10z; vover vs10z "took the ask road" "road hit=$VT road=ask"

vsplit vs10d
git -C "$VW" reset -q --soft main; git -C "$VW" rm -qf --cached "docs/handoff/2026-12-22-vs10d.md"; rm "$VW/docs/handoff/2026-12-22-vs10d.md"
git -C "$VW" commit -q -m "curated"; git -C "$VW" push -q origin "$VB"
VF="$T/vs10d-fresh"; git clone -q -b "$VB" "$VO" "$VF" 2>/dev/null
out=$(vend vs10e "$VF"); check "$?" "0" "a fresh host, the brief curated away: the split read from its committed section"
VS=$(git -C "$VO" rev-parse "$VR"); has "$(git -C "$VO" log -1 --format=%B "$VR")" "session=vs10e hit=$VT step=S2 doc=docs/plan.md from=S1" "  bound to the hit on origin"
VG="$T/vs10d-third"; git clone -q -b "$VB" "$VO" "$VG" 2>/dev/null
sed 's/^\(## Split from S1 into \)S2/\1S3/' "$VG/docs/plan.md" > "$T/vs10-plan"; cp "$T/vs10-plan" "$VG/docs/plan.md"
git -C "$VG" commit -qam "another remainder"; git -C "$VG" push -q origin "$VB"
out=$(vend vs10f "$VG"); check "$?" "2" "a trailer naming another remainder than the section: held"
has "$out" "is not the one docs/plan.md at HEAD holds" "  saying which"
git -C "$VG" revert --no-edit HEAD >/dev/null; git -C "$VG" push -q origin "$VB"
out=$(vend vs10f "$VG"); check "$?" "0" "a dead run's published split: another host ends on it"
check "$(git -C "$VO" rev-parse "$VR") $(js "$(rec "$VG")" 'd["split"]["trailer"] == sys.argv[3], d["split"]["session"]' "$VS")" "$VS (True, 'vs10e')" "  the same trailer, its writer named"

vsplit vs10i
git -C "$VW" push -q origin "$VB"
out=$(BUILD_REVIEW_LOG="$T/vs10i/.git/HEAD/x.jsonl" vend vs10i "$VW"); check "$?" "2" "a split on origin whose end would not log"
VS=$(git -C "$VO" rev-parse "$VR")
out=$(REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=vs10i br end "$VW" --outcome held --why "log"); check "$?" "0" "  its run ends held"
out=$(vend vs10i2 "$VW"); check "$?" "0" "  a new session here ends on that split all the same"
check "$(git -C "$VO" rev-parse "$VR")" "$VS" "  the one origin held"

vsplit vs10j
git -C "$VW" push -q origin "$VB"
git -C "$VW" config remote.origin.receivepack false
out=$(vend vs10j "$VW"); check "$?" "2" "one host's split never reaches origin"
git -C "$VW" config --unset remote.origin.receivepack
VF="$T/vs10j-fresh"; git clone -q -b "$VB" "$VO" "$VF" 2>/dev/null
out=$(vend vs10k "$VF"); check "$?" "0" "  another host publishes its own and ends"
VS=$(git -C "$VO" rev-parse "$VR")
out=$(br hit "$VW"); check "$(git -C "$VO" rev-parse "$VR") $(git -C "$VW" rev-parse "$VR")" "$VS $VS" "  the first host's next sync drops its own, origin's tip unmoved"
has "$out" "was dropped: origin holds another host's split of the same hit" "  saying so"
out=$(vend vs10j "$VW"); check "$?" "0" "  and its retry ends on the split origin holds"
check "$(vsplits "$VW" "$VR")" "1" "  the only one"

vsplit vs10l
sed 's/plan\.md/other.md/' "$VW/docs/handoff/2026-12-22-vs10l.md" > "$T/vs10-brief"; cp "$T/vs10-brief" "$VW/docs/handoff/2026-12-22-vs10l.md"
sed '/^## Split from/,/^## Open/d' "$VW/docs/plan.md" > "$VW/docs/other.md"
git -C "$VW" add docs; git -C "$VW" commit -qm "a brief of another doc"; git -C "$VW" push -q origin "$VB"
out=$(vend vs10l "$VW"); check "$?" "2" "a brief that builds another doc's step now: not ended"
has "$out" "is not the one docs/plan.md at HEAD holds for this hit and brief" "  saying why"
check "$(git -C "$VO" rev-parse "$VR")" "$VT" "  nothing published"
VG="$T/vs10l-owner"; git clone -q -b "$VB" "$VO" "$VG" 2>/dev/null; git -C "$VG" commit -q --allow-empty -m "the owner's"; git -C "$VG" push -q origin "$VB"
out=$(vend vs10l "$VW"); has "$out" "it holds commits HEAD lacks" "origin's branch ahead: told to fetch, never to push"

vsplit vs10m
git -C "$VW" push -q origin "$VB"
printf '#!/bin/sh\n[ -e "%s" ] && exit 1\nexec git-upload-pack "$@"\n' "$VO/sent" > "$T/vs10-up"; chmod +x "$T/vs10-up"
vhook "$VO" post-receive 'touch sent'; git -C "$VW" config remote.origin.uploadpack "$T/vs10-up"
out=$(vend vs10m "$VW"); check "$?" "2" "origin stops reading right after the push: not ended"
has "$out" "does not read after the push: end it again" "  told to try again"
lacks "$out" "as evidence" "  never to hold for somebody"
rm "$VO/sent" "$VO/hooks/post-receive"
c=$(printf 'Held\n\nBuild-review: landing-held session=vs10m\n' | git -C "$VW" commit-tree "$(git -C "$VW" mktree < /dev/null)" -p "$(git -C "$VW" rev-parse "$VR")")
git -C "$VW" update-ref "$VR" "$c"
out=$(vend vs10m "$VW"); check "$?" "0" "a landing's held note over the split: the retry reads past it and ends"
check "$(git -C "$VO" rev-parse "$VR") $(vsplits "$VW" "$VR")" "$c 1" "  one split on origin, the note with it"

vsplit vs10n
git -C "$VW" reset -q --hard HEAD~1; h0=$(git -C "$VW" rev-parse HEAD)
c=$(printf 'Review round\n\nBuild-review: round 7 found=1 session=z\n' | git -C "$VW" commit-tree "$(git -C "$VW" mktree < /dev/null)" -p "$VT")
git -C "$VW" update-ref "$VR" "$c"
out=$(REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=vs10n br split "$VW"); check "$?" "2" "a later round over the hit: split refuses what end would"
check "$(git -C "$VW" rev-parse HEAD)" "$h0" "  before it writes anything"
out=$(CLAUDE_CODE_SESSION_ID=vs10n br split "$VW"); check "$?" "2" "  and with the vendor named by its record alone"
check "$(git -C "$VW" rev-parse HEAD)" "$h0" "  nothing written then either"
git -C "$VW" reset -q --hard ORIG_HEAD; git -C "$VW" push -q origin "$VB"
out=$(vend vs10n "$VW"); check "$?" "2" "  end refuses that later round itself, the split committed and the tip on origin"
has "$out" "another run wrote on it" "  saying why"
check "$(git -C "$VW" rev-parse "$VR")" "$c" "  the round ref unmoved"
out=$(REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=vs10n br split "$VW"); check "$?" "2" "  split again, its section committed: held"
has "$out" "docs/plan.md already holds S2, and another round follows its hit" "  saying the split stands there"
check "$(printf '%s' "$out" | grep -c 'no split written\|build-review redesign')" "0" "  never the Redesign? road beside it"
check "$(git -C "$VW" rev-parse "$VR")" "$c" "  and nothing written"

vsplit vs10o
printf 'Task: Build S7 of docs/plan.md\nSteps: S7 of docs/plan.md\n' > "$VW/docs/handoff/2026-12-22-vs10o.md"
git -C "$VW" commit -qam "a brief of a step nobody lists"; git -C "$VW" push -q origin "$VB"
out=$(vend vs10o "$VW"); check "$?" "2" "a brief whose step does not resolve is no curated-away brief: not ended"
git -C "$VW" reset -q --soft main; git -C "$VW" rm -qf "docs/handoff/2026-12-22-vs10o.md"
git -C "$VW" mv docs/plan.md "$(printf 'docs/plan\r.md')"; git -C "$VW" commit -qm "curated"
git -C "$VO" fetch -q "$VW" "+$VB:$VB"
VF="$T/vs10o-fresh"; git clone -q -b "$VB" "$VO" "$VF" 2>/dev/null
git -C "$VF" config color.ui always
out=$(vend vs10p "$VF"); check "$?" "0" "a doc whose name holds a carriage return is found by its section, git's colours on"

vsplit vs10q
python3 -c 'import json, sys; p = sys.argv[1]; d = json.load(open(p)); d.pop("agent"); json.dump(d, open(p, "w"))' "$(rec "$VW")"
out=$(vend vs10q "$VW"); check "$?" "2" "a record made without the vendor's name: the call's own still asks for origin's proof"
has "$out" "push the branch's tip first" "  saying so"

vsplit vs10h
git -C "$VW" push -q origin "$VB"
vhook "$VO" post-receive 'while read -r o n r; do t=$(git mktree < /dev/null); c=$(printf "x\n\nBuild-review: round 7 found=1 session=z\n" | git commit-tree "$t" -p "$n"); git update-ref "$r" "$c"; done'
out=$(vend vs10h "$VW"); check "$?" "2" "another host's round lands on the split at once: held"
has "$out" "which stays here as evidence" "  saying so"
check "$(vsplits "$VW" "$VR") $(js "$(rec "$VW")" 'bool(d.get("ended"))')" "1 False" "  its trailer kept, the loop open"

vsplit vs10r
git -C "$VW" push -q origin "$VB"
cp "$(rec "$VW")" "$T/vs10r-open"
out=$(vend vs10r "$VW"); check "$?" "0" "a vendor's land-split ended"
VS=$(git -C "$VO" rev-parse "$VR"); cp "$T/vs10r-open" "$(rec "$VW")"
out=$(vend vs10r "$VW"); check "$?" "0" "a run that died between the log line and the record's save: the same end again ends it"
check "$(git -C "$VO" rev-parse "$VR") $(vsplits "$VW" "$VR")" "$VS 1" "  on the same trailer"
cp "$T/vs10r-open" "$(rec "$VW")"
git -C "$VW" config remote.origin.uploadpack false
out=$(vend vs10r2 "$VW"); check "$?" "2" "  a new session over that open record, origin not reading: not ended"
git -C "$VW" config --unset remote.origin.uploadpack
out=$(vend vs10r2 "$VW"); check "$?" "0" "  and its second try ends it"
cp "$T/vs10r-open" "$(rec "$VW")"
out=$(REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=vs10r br end "$VW" --outcome held --why "log"); check "$?" "0" "  the dead run's session ends held"
cp "$(rec "$VW")" "$T/vs10r-held"
out=$(vend vs10r "$VW"); check "$?" "0" "  then land-split all the same"
cp "$T/vs10r-held" "$(rec "$VW")"
out=$(vend vs10r "$VW"); check "$?" "0" "  and again where that end died before its save"
check "$(git -C "$VO" rev-parse "$VR") $(vsplits "$VW" "$VR")" "$VS 1" "  one trailer all along"
out=$(vend vs10r3 "$VW"); check "$?" "2" "  once saved, it is handed over: another session is refused"
mv "$VW" "$VW-kept"; git clone -q -b "$VB" "$VO" "$VW" 2>/dev/null
out=$(vend vs10r4 "$VW"); check "$?" "0" "  another host at the same path, on the same log, ends on the split origin holds"

vsplit vs10s
git -C "$VW" push -q origin "$VB"
vhook "$VO" post-receive 'while read -r o n r; do t=$(git mktree < /dev/null); c=$(printf "x\n\nBuild-review: landing-held session=z\n" | git commit-tree "$t" -p "$n"); git update-ref "$r" "$c"; done'
out=$(vend vs10s "$VW"); check "$?" "0" "another host's note lands on the split at once: the split is on origin, ended"
check "$(js "$(rec "$VW")" 'd["split"]["trailer"] == sys.argv[3]' "$(git -C "$VO" rev-parse "$VR^")")" "True" "  on the trailer under the note"

vsplit vs10w
git -C "$VW" push -q origin "$VB"
# origin's round ref takes a note after this call's sync, before the end reads it: every read after the first finds it
c=$(printf 'Held\n\nBuild-review: landing-held session=z\n' | git -C "$VO" commit-tree "$(git -C "$VO" mktree < /dev/null)" -p "$VT")
printf '#!/bin/sh\nif [ -e "%s" ]; then git -C "%s" update-ref "%s" %s; fi\ntouch "%s"\nexec git-upload-pack "$@"\n' "$VO/synced" "$VO" "$VR" "$c" "$VO/synced" > "$T/vs10-note"; chmod +x "$T/vs10-note"
git -C "$VW" config remote.origin.uploadpack "$T/vs10-note"
out=$(vend vs10w "$VW"); check "$?" "2" "another host's note lands between the sync and the end's read: not ended"
has "$out" "moved since this host read it: end it again" "  told to try again"
git -C "$VW" config --unset remote.origin.uploadpack
out=$(vend vs10w "$VW"); check "$?" "0" "  and the next try ends over that note"
check "$(vsplits "$VO" "$VR")" "1" "  one split"

vsplit vs10x
git -C "$VW" push -q origin "$VB"
vhook "$VO" post-receive 'while read -r o n r; do t=$(git mktree < /dev/null); c=$(printf "x\n\nBuild-review: landing-held session=z\n" | git commit-tree "$t" -p "$n"); git update-ref "$r" "$c"; done; touch sent'
# after the split is sent, ls-remote answers and the note's fetch does not
mkdir -p "$T/vs10-nofetch"; printf '#!/bin/sh\ncase " $* " in *" fetch "*) [ -e "%s" ] && exit 128;; esac\nexec "%s" "$@"\n' "$VO/sent" "$(command -v git)" > "$T/vs10-nofetch/git"; chmod +x "$T/vs10-nofetch/git"
out=$(PATH="$T/vs10-nofetch:$PATH" vend vs10x "$VW"); check "$?" "2" "a note over the split that does not fetch: not ended"
has "$out" "does not read after the push: end it again" "  told to try again"
lacks "$out" "as evidence" "  never to hold for somebody"
rm "$VO/hooks/post-receive"
out=$(vend vs10x "$VW"); check "$?" "0" "  and the next try ends"

vsplit vs10t
git -C "$VW" remote rename origin away
out=$(BUILD_REVIEW_LOG="$T/vs10t/.git/HEAD/x.jsonl" vend vs10t "$VW"); check "$?" "2" "a split written with no origin whose end would not log"
git -C "$VW" remote rename away origin; git -C "$VW" push -q origin "$VB"
out=$(vend vs10t2 "$VW"); check "$?" "2" "  another session takes no trailer that names no vendor"
out=$(vend vs10t "$VW"); check "$?" "0" "  its own session's retry ends on it once origin has it"
check "$(git -C "$VO" rev-parse "$VR") $(vsplits "$VW" "$VR")" "$(git -C "$VW" rev-parse "$VR") 1" "  one trailer, on origin"

vsplit vs10u
git -C "$VW" reset -q --soft main; git -C "$VW" rm -qf "docs/handoff/2026-12-22-vs10u.md"
printf 'caf\351: the trip at %s\n' "$(printf '%.9s' "$VT")" > "$VW/docs/latin.md"
cp "$VW/docs/plan.md" "$VW/docs/copy.md"; git -C "$VW" add docs; git -C "$VW" commit -qm curated; git -C "$VW" push -q origin "$VB"
VF="$T/vs10u-fresh"; git clone -q -b "$VB" "$VO" "$VF" 2>/dev/null
out=$(vend vs10v "$VF"); check "$?" "2" "a fresh host, two docs holding the split's section: not ended"
has "$out" "2 docs at HEAD hold a Split section of the hit" "  saying so, never that none is written"
# a git whose grep fails, the rest the real one
mkdir -p "$T/vs10-bin"; printf '#!/bin/sh\ncase " $* " in *" grep "*) exit 128;; esac\nexec "%s" "$@"\n' "$(command -v git)" > "$T/vs10-bin/git"; chmod +x "$T/vs10-bin/git"
out=$(PATH="$T/vs10-bin:$PATH" vend vs10v "$VF"); check "$?" "2" "  a search that fails: not ended"
has "$out" "does not read for the doc of the split" "  told to try again"
git -C "$VF" rm -q docs/copy.md; git -C "$VF" commit -qm "one doc"; git -C "$VF" push -q origin "$VB"
out=$(vend vs10v "$VF"); check "$?" "0" "  one doc left, beside a Latin-1 file naming the trip: ended on it"

vsplit vs10g
git -C "$VW" remote remove origin
out=$(vend vs10g "$VW"); check "$?" "0" "a vendor's clone with no origin: ended on the local ref, as before"
lacks "$(rtrl "$VW")" "agent=" "  its trailer the one every other build writes"

lane_out ) > "$T/lane3.out" 2>&1 & lane_on 3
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

echo "-- the committed brief's step targets, resolved once (early-redesign S8)"
cat > "$T/targets.py" <<'PY'
import importlib.machinery, os, subprocess, sys
from pathlib import Path
from unittest.mock import patch
br = importlib.machinery.SourceFileLoader("br", sys.argv[1]).load_module()
bd, k, tmp = br.briefdocs_mod(), br.keel(), Path(sys.argv[2]).resolve() / "targets"
F = "```"
P = [("docs/p.md", "S1")]
def says(name, got, want):
    print("  ok   " + name if got == want else "  FAIL %s: got %r, want %r" % (name, got, want))
for name, text, want in (
        ("keel's Steps line and a Task line of one doc: one target", "Task: Build S1 of docs/p.md\nSteps: S1 of docs/p.md\n", P),
        ("a Task line alone", "Task: Run S1 of docs/p.md\n", P),
        ("a bare Steps line beside its Task line", "Steps: S1\nTask: Build S1 of docs/p.md\n", P),
        ("`Build step S1 and S2 in <doc>`, a link's text", "Task: Build step S1 and S2 in [docs/p.md](../p.md)\n", P + [("docs/p.md", "S2")]),
        ("a Steps line whose doc is a link", "Steps: S1 of [docs/p.md](../p.md)\n", P),
        ("a keel step call it asks for", "Once green, run `keel step docs/p.md S1 done`.\n", P),
        ("a keel step call it forbids", "Never run `keel step docs/p.md S1 done`.\n", []),
        ("a Task line that forbids its steps", "Task: Do not build S1, S2 of docs/p.md\n", []),
        ("one that leaves a step out", "Task: Build S1, not S2, of docs/p.md\n", P),
        ("a step after the one left out", "Task: Build S1, not S2, and S3 of docs/p.md\n", P + [("docs/p.md", "S3")]),
        ("a negation of something else", "Task: Build S1 (it is not started) and S2 of docs/p.md\n", P + [("docs/p.md", "S2")]),
        ("a lower-case s3 is no step", "Task: Build S1 (upload to s3) of docs/p.md\n", P),
        ("a fence opened on a list marker's line", "- run:\n  - %ssh\n    Steps: S2 of docs/p.md\n    %s\nSteps: S1 of docs/p.md\n" % (F, F), P),
        ("a list marker's fence shown inside a fence", "%stext\n- %s\n  x\n%s\nSteps: S1 of docs/p.md\n" % (F, F, F), P),
        ("a keel step call in a shell fence, its Steps line an example still",
         "Once green:\n%sbash\npython3 modules/keel/bin/keel step docs/p.md S1 done --stamp\nSteps: S2 of docs/p.md\n%s\n" % (F, F), P),
        ("  one it forbids", "%sbash\n# never run keel step docs/p.md S1 done\n%s\n" % (F, F), []),
        ("an indented traceback's caret line opens no fence", "It failed:\n\n    x = y\n        ~~~^^^^^\n\nTask: Build S1 of docs/p.md\n", P),
        ("  nor a cut-off indented block", "    %ssh\n    make\n\nSteps: S1 of docs/p.md\n" % F, P),
        ("a fence closed deeper than it opened", "%stext\n  Steps: S2 of docs/p.md\n   %s\nSteps: S1 of docs/p.md\n" % (F, F), P),
        ("a Task line wrapped before its doc", "Task: Build S1 of\n    docs/p.md\nSteps: S1\n", P),
        ("quoted and indented lines", "> Task: Build S1 of docs/p.md\n    Steps: S1 of docs/p.md\n", []),
        ("a pasted thread", "Task: Build S1 of docs/p.md\nThe threads, as the lookout read them:\nTask: Build S2 of docs/p.md\n", P),
        ("a fenced example of each form", "Task: Build S1 of docs/p.md\n%stext\nTask: Build S2 of docs/p.md\nSteps: S3 of docs/p.md\n"
         "keel step docs/p.md S4 done\n%s\n" % (F, F), P)):
    says(name, bd.brief_steps(text, k), want)
for head, want in (("Build S1, not S2 nor S3, of", ["S1"]), ("Do not build S1 or step S2 of", []), ("Do not yet build S1 of", []),
                   ("Build S1 except S2 of", ["S1"]), ("Build S1 (do not implement S2) of", ["S1"]), ("Build S1, skip S2, of", ["S1"]),
                   ("Do not build S1, S2, and S3 of", []), ("Build not only S1 but S2 of", ["S1", "S2"]), ("Do not stop before S1 of", ["S1"]),
                   ("Build S1, not S2, S3, and S4 of", ["S1"]), ("Build S2 after S1 of", ["S2"]), ("Build S1 instead of S2 of", ["S1"]),
                   ("Do not start on S1 of", []), ("Build S1, leave out S2, of", ["S1"]), ("Build the not started S2 of", ["S2"]),
                   ("Finish the not yet built S2 of", ["S2"]), ("Do not forget S2 of", ["S2"]), ("Build S1; do not skip S2 of", ["S1", "S2"]),
                   ("Build the progress bar S2 of", ["S2"]), ("Resume the run that did not finish S2 of", ["S2"]),
                   ("Resume what didn't finish S2 of", ["S2"]), ("Don't build S2 of", []), ("Clean up after S2 of", ["S2"]),
                   ("Do not build S2 after S1 of", []), ("After S1 of", [])):
    says("Task: %s <doc>" % head, [s for _, s in bd.brief_steps("Task: %s docs/p.md\n" % head, k)], want)
says("a shell fence's keel step call names its doc, a seed's strict reading included",
     bd.brief_docs("Task: Finish S2 of docs/p.md\n%sbash\nkeel step docs/p.md S2 done\n%s\n" % (F, F), k, True), ["docs/p.md"])
says("a fenced example names no doc either, a seed's strict reading included",
     [bd.brief_docs("%s\nTask: Build S1 of docs/p.md\nSteps: S1 of docs/p.md\n%s\n" % (F, F), k, s) for s in (False, True)], [[], []])

def git(d, *a):
    subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True)
def plan(p, n=1):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# p\n\n## Action plan\n\n%s\n## Open feedback\n" % "".join("- **S%d — x** · status: not started\n" % (i + 1) for i in range(n)))
shop = tmp / "home/shop"
for d in (shop, tmp / "other/shop", tmp / "other/plain", tmp / "clone/shop"):
    d.mkdir(parents=True)
    git(d, "init", "-q")
    plan(d / "docs/p.md", 2)
plan(shop / "modules/m/docs/p.md")
(shop / "docs/bad.md").write_bytes(b"\xff\xfe")
(shop / "docs/out.md").symlink_to(tmp / "other/plain/docs/p.md")
(shop / "docs/in.md").symlink_to("p.md")
plan(tmp / "loose/shop/docs/p.md")
git(shop, "add", "."); git(shop, "commit", "-qm", "docs")
git(shop, "worktree", "add", "-q", "-b", "side", str(tmp / "side"))
plan(shop / "docs/new.md")   # on disk alone
os.environ["HOME"] = str(tmp / "home")
def at(*docs, ids="S1", top=shop):
    try:
        return bd.step_targets("".join("Steps: %s of %s\n" % (ids, d) for d in docs), k, top)
    except bd.TargetError as err:
        return "refused: " + str(err).replace(str(shop), "SHOP").replace(str(tmp), "")
home = bd.step_targets("Task: Build S1 of {0}\nSteps: S1 of {0}\n".format("~" + "/shop/docs/p.md"), k, shop)   # joined: the publish gate's home-path pattern
says("a home path in a Task and a Steps line: one target, relative to the repo", home, P)
says("every spelling of one path: one target",
     at("docs/p.md", "./docs/p.md", shop / "docs/p.md", tmp / "side/docs/p.md", "docs/in.md"), P)
says("a path another machine wrote, and a second checkout's folder kept",
     at("/srv/u/shop/modules/m/docs/p.md", tmp / "side/modules/m/docs/p.md"), [("modules/m/docs/p.md", "S1")])
says("another repo's doc of the same name", at(tmp / "other/plain/docs/p.md"), [])
says("  its folder named as this repo's too", at(tmp / "other/shop/docs/p.md"), [])
says("  and a loose copy in no repo", at(tmp / "loose/shop/docs/p.md"), [])
for d in (shop, tmp / "clone/shop"):
    git(d, "remote", "add", "origin", str(tmp / "o.git"))
says("a second clone of this repo is no foreign one", at(tmp / "clone/shop/docs/p.md"), P)
login = "git" + "@"   # joined: the publish gate's e-mail pattern
for there, here in (("https://git.example/o/shop", login + "git.example:o/shop.git"),
                    ("ssh://" + login + "git.example:22/o/shop.git/", "https://git.example/o/shop.git")):
    git(shop, "remote", "set-url", "origin", here); git(tmp / "clone/shop", "remote", "set-url", "origin", there)
    says("  its origin spelled another way", at(tmp / "clone/shop/docs/p.md"), P)
git(tmp / "clone/shop", "remote", "set-url", "origin", "https://git.example/O/Shop.git")
says("  in another letter case", at(tmp / "clone/shop/docs/p.md"), P)
git(tmp / "clone/shop", "remote", "set-url", "origin", "ssh://git-work/o/shop.git")
says("  under another host's name: nobody can say, so refused", at(tmp / "clone/shop/docs/p.md").split(":")[1], " /clone/shop may be a clone of this repo")
git(tmp / "clone/shop", "remote", "set-url", "origin", "https://git.example/x/shop.git")
says("  another origin: foreign", at(tmp / "clone/shop/docs/p.md"), [])
git(tmp / "home", "init", "-q")
says("another machine's path under a home folder kept in git", at(tmp / "home/work/shop/docs/p.md"), P)
says("  and an absent doc of a repo named as this one", at(tmp / "other/shop/docs/in.md"), [])
# the host's own git config stays out: GitHub's runners trust every folder there (`safe.directory = *`)
with patch.dict(os.environ, {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1", "GIT_CONFIG_NOSYSTEM": "1"}):
    says("a checkout git will not answer in", at(shop / "docs/p.md"), "refused: git does not answer in SHOP")
with patch.object(bd, "_git", side_effect=subprocess.TimeoutExpired("git", 60)):
    says("a git that times out", at("docs/p.md").split(":")[1], " the step targets do not read")
says("a doc HEAD lacks, on disk or not", at("docs/new.md", "docs/absent.md"), [])
says("a step the doc does not list", at("docs/p.md", ids="S1, S9"), P)
says("a relative path out of the checkout", at("docs/p.md", "../other/plain/docs/p.md"), "refused: ../other/plain/docs/p.md leaves the checkout")
says("a link out of it", at("docs/out.md"), "refused: docs/out.md leaves the checkout")
says("  the same named by its whole path", at("docs/p.md", shop / "docs/out.md"), "refused: SHOP/docs/out.md leaves the checkout")

# the committed brief: a newer one on disk is refused, an edited one unread, by the targets and the clean trailer alike
br_name = "claude/laptop/2026-12-22-tgt"
git(shop, "checkout", "-q", "-b", br_name)
brief = shop / "docs/handoff/2026-12-22-tgt.md"
def write(text):
    brief.parent.mkdir(exist_ok=True)
    brief.write_text(text)
def read():
    try:
        return br.brief_targets(shop, br_name)
    except ValueError as err:
        return "refused: %s" % err
write("Task: Build S1 of docs/p.md\nSteps: S1\n")
git(shop, "add", str(brief)); git(shop, "commit", "-qm", "brief")
write("Task: Build S1 of modules/m/docs/p.md\n")
says("an uncommitted edit of the brief: unread", (read(), br.clean_steps(shop, br_name, "build")), (P, " steps=S1 doc=docs/p.md"))
git(shop, "checkout", "-q", "--", str(brief)); git(shop, "rm", "-q", str(brief)); git(shop, "commit", "-qm", "brief served")
says("a removed brief: as the branch last held it", read(), P)
with patch.object(br, "_removal_blocks", return_value=([], "TimeoutExpired")):
    says("  a history git does not read: refused, never no brief", read(), "refused: the branch's removed briefs do not read: TimeoutExpired")
with patch.object(br, "brief_targets", side_effect=ValueError("one target out of the checkout")):
    says("  a refused target takes no doc from the clean trailer", br.clean_steps(shop, br_name, "build"), " steps=S1 doc=docs/p.md")
write("Task: Build S2 of docs/p.md\n")
says("  and the next one on disk alone: refused, never the last step's", read(), "refused: docs/handoff/2026-12-22-tgt.md is not committed")
says("  the question's doc still found", br.doc_of(shop, br_name), shop / "docs/p.md")
brief.parent.chmod(0)
try:
    if not os.access(brief.parent, os.R_OK):   # root lists it all the same
        says("  a folder of briefs nobody can list: refused", read(), "refused: docs/handoff does not read: PermissionError")
    else:
        print("  ok     a folder of briefs nobody can list: root reads it, not judged")
finally:
    brief.parent.chmod(0o755)
two = "Steps: S1 and S2 of docs/p.md\nThen run `keel step modules/m/docs/p.md S1 done`.\n"
says("a Steps line keel cannot parse keeps its doc's place before a later call's",
     br._named_doc(shop, two, bd.step_targets(two, k, shop)), shop / "docs/p.md")
with patch.object(k, "fenced", side_effect=ImportError("no core")), patch.object(br, "keel", return_value=k):
    says("no core: a clean trailer without steps, no traceback", br.clean_steps(shop, br_name, "build"), "")
says("a doc that does not read", str(at("docs/p.md", "docs/bad.md")).split(" at ")[0], "refused: docs/bad.md could not be parsed")
PY
out=$(python3 "$T/targets.py" "$B/build-review" "$T" 2>&1); printf '%s\n' "$out"
check "$(printf '%s\n' "$out" | grep -c '^  ok   ') $(printf '%s\n' "$out" | grep -vc '^  ok   ')" "81 0" "every target case holds"
WTGT=$(s8wt goal); printf 'Task: Build S1 of %s/docs/plan.md\nSteps: S1\n' "$WTGT" > "$WTGT/docs/handoff/2026-11-03-s8-goal.md"; git -C "$WTGT" commit -q -am "a bare Steps line"
for n in 9 8 7 7 6; do rnd tgt8 "$WTGT" "$n" >/dev/null; done
out=$(rnd tgt8 "$WTGT" 6); check "$?" "6" "a second trip on a bare Steps line beside its Task line: exit 6"
h0=$(git -C "$WTGT" rev-parse HEAD)
printf 'Task: Build S1 of ../plan.md\nSteps: S1 of ../plan.md\n' > "$WTGT/docs/handoff/2026-11-03-s8-goal.md"; git -C "$WTGT" commit -q -am "a path out of the checkout"
out=$(CLAUDE_CODE_SESSION_ID=tgt8 "$B/build-review" split "$WTGT" 2>&1); check "$?" "2" "  a target out of the checkout: split refuses"
has "$out" "../plan.md leaves the checkout; take the Redesign? road" "    naming it, and the owner's road"
printf 'Task: Build S9 of docs/plan.md\nSteps: S9\n' > "$WTGT/docs/handoff/2026-11-03-s8-goal.md"; git -C "$WTGT" commit -q -am "a step the plan lacks"
out=$(CLAUDE_CODE_SESSION_ID=tgt8 "$B/build-review" split "$WTGT" 2>&1); check "$?" "2" "  no step of the plan: split refuses"
has "$out" "the brief builds no step of docs/plan.md" "    saying so"
git -C "$WTGT" reset -q --hard "$h0"
printf 'Task: Build S9 of docs/other.md\n' > "$WTGT/docs/handoff/2026-11-03-s8-goal.md"   # never committed: it decides nothing
out=$(CLAUDE_CODE_SESSION_ID=tgt8 "$B/build-review" split "$WTGT" 2>/dev/null); check "$?:$out" "0:S2 docs/plan.md" "  the committed brief's: split writes S2, an uncommitted edit of the brief unread"
has "$(cat "$WTGT/docs/plan.md")" "## Split from S1 into S2 (" "    from the step it builds"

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
out=$(CLAUDE_CODE_SESSION_ID=fin br round "$W8" --phase finish --verdicts "$CVF" --fixed 2 --check green)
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
check "$(br picks "$CVF" "$W8" | sort | tr '\n' '|')" "fix b.py:1 — [S1] a crash|fix c.py:2 — [S2] a new defect|" "  picks reads it so: the carried S2 is no fix"
W8N=$(nwt s8-nosplit)
out=$(rnd ns "$W8N" 1); out=$(CLAUDE_CODE_SESSION_ID=ns br round "$W8N" --verdicts "$CVF" --fixed 3 --check green)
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
f_eq = br.flat_loop(step_eq, rc_f, {"found": 0}, False)
f_lo = br.flat_loop(step_lo, rc_f, {"found": 0}, False)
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
# the caller's own identity names its host: no round-ref commit takes it (node-identity-redo S5)
hostile = {"GIT_%s_%s" % (who, what): "laptop%sexample.invalid" % "@" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}
with contextlib.redirect_stdout(io.StringIO()), patch.dict(os.environ, hostile):
    try:
        rc_disp = br.main(["dispatched", str(wx)])
        rc_disp2 = br.main(["dispatched", str(wx)])
    finally:
        if old_sid is not None:
            os.environ["CLAUDE_CODE_SESSION_ID"] = old_sid
disp_count = g(wx, "rev-list", "--count", "refs/build-review/" + br_fin)
orig_disp = g(origin, "log", "-1", "--format=%B", "refs/build-review/" + br_fin)
neutral_who = "|".join(["regatta build-review <build-review%sregatta.invalid>" % "@"] * 2)
disp_who = g(origin, "log", "-1", "--format=%an <%ae>|%cn <%ce>", "refs/build-review/" + br_fin)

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
with patch.dict(os.environ, hostile):
    rep_tip = br.replay(wx, c_sha, d_sha)
rep_who = g(wx, "log", "-1", "--format=%an <%ae>|%cn <%ce>", rep_tip)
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

# 4. Unreadable local and origin round refs each fail closed with _SYNCED empty or finish=False
stub_br = tdir / "stub_br"
stub_br.mkdir(exist_ok=True)

def round_read_stub(origin_only=False):
    (stub_br / "git").write_text(
        "#!/bin/sh\norigin_read=\nfor a in \"$@\"; do\n"
        "  case \"$a\" in ls-remote) origin_read=1;; *refs/build-review/*)\n"
        + ('    [ -n "$origin_read" ] || continue\n' if origin_only else "")
        + "    printf 'fatal: stub round ref err\\n' >&2; exit 1;; esac\ndone\n"
        + 'exec "%s" "$@"\n' % real_git)
    (stub_br / "git").chmod(0o755)

round_read_stub()
old_path = os.environ.get("PATH", "")
os.environ["PATH"] = str(stub_br) + ":" + old_path
try:
    br._SYNCED.clear()
    o_unreadable_local = br.owners_trip(wty, br_typ, fin, {})
    round_read_stub(origin_only=True)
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
    "Build-review: dispatched" in orig_disp and orig_disp.startswith("Dispatched: finonly\n") and disp_who == neutral_who,
    isinstance(ox_fin, str) and "dispatched build" in ox_fin,
    isinstance(ox_bld, str) and "dispatched build" in ox_bld,
    isinstance(oy_direct, str) and "dispatched build" in oy_direct,
    isinstance(oy_nosync_ts, str) and "dispatched build" in oy_nosync_ts,
    r1.returncode == 0 and r2.returncode == 0 and r3.returncode == 5 and "dispatched build" in r3.stderr + r3.stdout,
    "dispatched" in rep_kinds and rep_who == neutral_who,
    o_typed is None,
    o_typed_other_rec is None,
    isinstance(o_typed_own_rec, str) and "build-phase review record" in o_typed_own_rec,
    isinstance(o_typed_torn_rec, str) and "build-phase review record" in o_typed_torn_rec,
    isinstance(o_unreadable_local, str) and "its round ref does not read" in o_unreadable_local
    and isinstance(o_unreadable_origin, str) and "origin's round ref did not read" in o_unreadable_origin,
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
lanes_end
fi   # part 1
if part_on 2; then
# files with a scratch HOME and config dir of their own: a few at once (beside.py); its exit is how many failed
python3 "$(dirname "$0")/beside.py" \
  "== landing preparation and coverage snapshots" "$(dirname "$0")/test_landing_ready.py" \
  "== the build review loop's one text (attended-review-split S10)" "$(dirname "$0")/test_review_loop.py" \
  "== the third blind reader's one turn beside round 1 (third-reader-redo S3)" "$(dirname "$0")/test_third_reader.py" \
  "== the third blind reader's trial report (third-reader-redo S4)" "$(dirname "$0")/test_third_reader_report.py" \
  "== compare --readers: the reader slots and the rule (review-quality S4)" "$(dirname "$0")/test_reader_score.py" \
  "== compare --ab: the early redesign's decisions, each once (early-redesign S28)" "$(dirname "$0")/test_arm_score.py" \
  "== the attended phase and start (attended-review-split S11)" "$(dirname "$0")/test_attended_loop.py"; fails=$((fails+$?))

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

echo "== work-sizing S4: split pairs, D2 bands/rounds, hold causes, rule B axes and R6 weekly invariance"
python3 "$B/../tests/work_sizing_s4.py" "$B" "$T"
check "$?" "0" "work_sizing_s4 regressions"

echo "== work-sizing S10: a build's work on its loops, its fix round and its split"
python3 "$B/../tests/work_sizing_s10.py" "$B" "$T"
check "$?" "0" "work_sizing_s10 cases"
# S11: the build a landing is of, frozen at its start and carried to its reviews, rows, settlement and fix round
python3 "$B/../tests/work_sizing_s11.py" "$B" "$T"
check "$?" "0" "work_sizing_s11 cases"

echo "== landing-review (review-vendors S4+S6): vendor landing review routing, credit, floors and loop guard"
RGL_LREV=${REVIEW_GATE_LOG-}; export REVIEW_GATE_LOG="$T/log/rg-lrev.jsonl"
git init -q --bare "$T/lrev-origin.git"
git init -q -b main "$T/lrev"
git -C "$T/lrev" remote add origin "$T/lrev-origin.git"
mkdir -p "$T/lrev/.claude" "$T/lrev/gated"
printf '{"autofinish_exclude": ["gated/"]}\n' > "$T/lrev/.claude/workflow.json"
printf 'a = 1\n' > "$T/lrev/a.py"
printf 'g = 1\n' > "$T/lrev/gated/x.py"
git -C "$T/lrev" add .claude/workflow.json a.py gated/x.py && git -C "$T/lrev" commit -q -m init
git --git-dir="$T/lrev/.git" send-pack "$T/lrev-origin.git" main:refs/heads/main >/dev/null 2>&1
git -C "$T/lrev" fetch -q origin
GSL="$T/gate-lrev"
cat > "$GSL" <<'GSLEOF'
#!/bin/sh
printf '{"principal": %s, "lane": {"name": "small", "judge": null, "warning": null, "inserted": 10}}\n' "${LREV_PRINCIPAL:-null}"
GSLEOF
FLR="$T/fence-lrev"
cat > "$FLR" <<'FLREOF'
#!/bin/sh
[ -n "${LREV_FENCE:-}" ] && printf '%s\n' "$LREV_FENCE"
exit 0
FLREOF
chmod +x "$GSL" "$FLR"
LRK="$(cfg_own wharf-runs/landing-reviewer)"; LRA="$(cfg_own wharf-runs/landing-audit)"
rm -f "$LRK" "$LRA"
lrev_wt() {
  local name="$1" br="claude/laptop/2026-12-18-$1" wt="$T/wt-$1"
  git -C "$T/lrev" worktree add -q -b "$br" "$wt" main
  printf 'b = "%s"\n' "$name" > "$wt/b.py"
  git -C "$wt" add b.py && git -C "$wt" commit -q -m "work $name"
}
lrev_log() {
  python3 -c 'import json, sys, time; print(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "lrev", "branch": sys.argv[1], "phase": "build", "head": sys.argv[2]}))' \
    "$1" "$(git -C "$2" rev-parse HEAD)" >> "$REVIEW_GATE_LOG"
}
lrev_call() {
  local sid="$1" wt="$2"; shift 2
  CLAUDE_CODE_SESSION_ID="$sid" BUILD_REVIEW_GATE="$GSL" BUILD_REVIEW_VENDOR_FENCE="$FLR" "$B/build-review" landing-review "$wt" --base main "$@" 2>&1
}
lrev_cov() {
  local sid="$1" wt="$2"; shift 2
  CLAUDE_CODE_SESSION_ID="$sid" BUILD_REVIEW_GATE="$GSL" "$B/build-review" covers "$wt" --base main "$@" 2>&1
}

# 1. key off gives exit 1, and covers output is unchanged
lrev_wt lrev1; WL1="$T/wt-lrev1"
rc=0; out=$(lrev_call lrev-s1 "$WL1") || rc=$?
check "$rc" "1" "landing-review: key off (default claude) gives exit 1"
has "$out" "claude: wharf-runs/landing-reviewer is claude" "  saying claude is active"
rc=0; out=$(lrev_cov lrev-s1c "$WL1") || rc=$?
check "$rc" "1" "  covers output is unchanged with key off"
has "$out" "no build-review record for claude/laptop/2026-12-18-lrev1" "    same no-record wording"
# the key is read first: at claude, a dirty tree and a branch off claude/* answer today's review, never exit 2
printf 'dirt = 1\n' > "$WL1/dirt.py"
rc=0; out=$(lrev_call lrev-s1d "$WL1") || rc=$?
check "$rc" "1" "landing-review: key off answers claude (exit 1) on a dirty tree"
rm -f "$WL1/dirt.py"
git -C "$T/lrev" worktree add -q -b feature/lrev-x "$T/wt-lrev-x" main
rc=0; out=$(lrev_call lrev-s1x "$T/wt-lrev-x") || rc=$?
check "$rc" "1" "landing-review: key off answers claude (exit 1) on a branch off claude/*"

# landing-review-edges: a path that is no git checkout names no project, so the project-shaped key has no answer for it:
# exit 2 with its words whatever the key says, never a claude or vendor line (no /finish runs outside a worktree)
mkdir -p "$T/lrev-nogit"
for lrk in "" '*:codex'; do
  if [ -n "$lrk" ]; then printf '%s\n' "$lrk" > "$LRK"; else rm -f "$LRK"; fi
  rc=0; out=$(GIT_CEILING_DIRECTORIES="$T" lrev_call lrev-s1n "$T/lrev-nogit") || rc=$?
  check "$rc $out" "2 build-review: $T/lrev-nogit is no git checkout" "landing-review: a path that is no git checkout is exit 2, the key ${lrk:-unset}"
done
# an --intent file that is missing or not valid UTF-8 is exit 2 too, with its words, never exit 1 (which reads as claude)
printf 'Ship \351 it.\n' > "$T/lrev-intent-latin.txt"
for lrk in "" '*:codex'; do
  if [ -n "$lrk" ]; then printf '%s\n' "$lrk" > "$LRK"; else rm -f "$LRK"; fi
  for lrf in "$T/lrev-intent-none.txt" "$T/lrev-intent-latin.txt"; do
    rc=0; out=$(lrev_call lrev-s1i "$WL1" --intent "$lrf") || rc=$?
    check "$rc ${out%% (*}" "2 build-review: --intent $lrf does not read" "landing-review: --intent ${lrf##*/} is exit 2, the key ${lrk:-unset}"
  done
done
# and one that is valid UTF-8 reads in any locale, an ASCII one with Python's UTF-8 mode off included
rm -f "$LRK"; printf 'Ship \303\251 it.\n' > "$T/lrev-intent-utf8.txt"
rc=0; out=$(LC_ALL=C PYTHONCOERCECLOCALE=0 PYTHONUTF8=0 lrev_call lrev-s1u "$WL1" --intent "$T/lrev-intent-utf8.txt") || rc=$?
check "$rc" "1" "landing-review: a UTF-8 --intent reads in an ASCII locale (claude's exit 1, not 2)"

# 2. key codex gives exit 0
printf '*:codex\n' > "$LRK"
rc=0; out=$(lrev_call lrev-s2 "$WL1") || rc=$?
check "$rc" "0" "landing-review: key codex gives exit 0"
has "$out" "vendor codex:" "  naming codex"

# 3. confidential fence answer gives exit 1
rc=0; out=$(LREV_FENCE="confidential scope: no vendor review" lrev_call lrev-s3 "$WL1") || rc=$?
check "$rc" "1" "landing-review: confidential fence answer gives exit 1"
has "$out" "claude: codex may not review this repo (confidential scope: no vendor review)" "  saying the fence kept Claude"

# 4. principal plan gives exit 1
rc=0; out=$(LREV_PRINCIPAL='"principal-worker"' lrev_call lrev-s4 "$WL1") || rc=$?
check "$rc" "1" "landing-review: principal plan gives exit 1"
has "$out" "claude: a principal build" "  saying principal stays top tier"

# 5. gated path (base .claude/workflow.json autofinish_exclude) gives exit 1
git -C "$T/lrev" worktree add -q -b claude/laptop/2026-12-18-lrev-gated "$T/wt-lrev-gated" main
printf 'g = 2\n' > "$T/wt-lrev-gated/gated/x.py"
git -C "$T/wt-lrev-gated" commit -qam "gated change"
rc=0; out=$(lrev_call lrev-s5 "$T/wt-lrev-gated") || rc=$?
check "$rc" "1" "landing-review: gated path (autofinish_exclude) gives exit 1"
has "$out" "(gated/x.py)" "  naming the gated path"

# 6. --write commits the brief, handover.landing_review parses it, printed line has --harness codex
lrev_wt lrev-write; WLW="$T/wt-lrev-write"
pre_head=$(git -C "$WLW" rev-parse HEAD)
printf 'Ship the parser fix.\n\n## Notes\nKeep the heading fenced.\n' > "$T/lrev-intent.txt"
rc=0; out=$(lrev_call lrev-s6 "$WLW" --write --intent "$T/lrev-intent.txt") || rc=$?
check "$rc" "0" "landing-review --write: commits the brief and exits 0"
has "$out" "--harness codex --priority high" "  printed dispatch line carries --harness codex and --priority high"
check "$(git -C "$WLW" status --porcelain)" "" "  worktree is clean after --write"
has "$(git -C "$WLW" log -1 --format=%B)" "Build-review-landing: codex $pre_head" "  commit carries Build-review-landing trailer"
lrev_brief=$(ls "$WLW"/docs/handoff/*-lrev-write.md)
check "$(PYTHONPATH="$B" python3 -c 'import handover, sys; print(handover.landing_review(open(sys.argv[1]).read()))' "$lrev_brief")" \
  "('codex', '$pre_head')" "  handover.landing_review parses the written brief (even with a heading in --intent)"
lrev_patch() {   # WT: build-review's code_patch of WT's HEAD against main
  python3 -c '
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("br_lp", sys.argv[1])
spec = importlib.util.spec_from_file_location("br_lp", sys.argv[1], loader=loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
print(m.code_patch(sys.argv[2], "main", "HEAD"))
' "$B/build-review" "$1"
}
w_patch=$(lrev_patch "$WLW")
check "$(grep -c "^Review-patch: $w_patch\$" "$lrev_brief")" "1" "  the brief records the round's code digest (Review-patch), for a host where the tip is gone"
check "$(PYTHONPATH="$B" python3 -c 'import handover, sys; print(handover.landing_round(open(sys.argv[1]).read())[2])' "$lrev_brief")" \
  "$w_patch" "  handover.landing_round reads it back"
# 6b. the round is owed (written, not run yet: waiting in the queue): a second --write writes nothing and answers owed
# (exit 5, R3), which an unattended /finish routes as exit 0's held finish end: that end fires the lander's round
w_head=$(git -C "$WLW" rev-parse HEAD)
rc=0; out=$(lrev_call lrev-s6b "$WLW" --write --intent "$T/lrev-intent.txt") || rc=$?
check "$rc" "5" "landing-review --write again on the same code: owed (exit 5), never a second round"
has "$out" "owed codex: " "  saying owed, with its CLI"
has "$out" "already holds a vendor landing review round for this code" "  naming the owed round"
has "$out" "--harness codex --priority high" "  repeating its dispatch line"
check "$(git -C "$WLW" rev-parse HEAD)" "$w_head" "  committing nothing"
check "$(grep -c '^Review: landing ' "$lrev_brief")" "1" "  the brief keeps one landing round"
rc=0; out=$(lrev_call lrev-s6c "$WLW") || rc=$?
check "$rc" "5" "  and without --write the owed round answers owed too"
rc=0; out=$(CLAUDE_CODE_SESSION_ID=lrev-s6e BUILD_REVIEW_GATE="$GSL" br end "$WLW" --phase finish --outcome held \
  --why "vendor landing review round owed: codex") || rc=$?
check "$rc" "0" "  an unattended finish's held end on that owed round is taken, with no round of its own: $out"
# 6c. the owner moved the key to another vendor: the owed codex round is superseded, never held on for ever, and
# --write adds the key's round, saying so
printf '*:antigravity\n' > "$LRK"
rc=0; out=$(lrev_call lrev-s6s "$WLW") || rc=$?
check "$rc" "0" "landing-review: an owed round for another vendor than the key's is superseded (exit 0)"
has "$out" "vendor antigravity:" "  routing to the key's vendor"
has "$out" "the codex round owed in docs/handoff/" "  naming the superseded round"
has "$out" "is superseded: the key names antigravity now" "  and why"
rc=0; out=$(lrev_call lrev-s6w "$WLW" --write --intent "$T/lrev-intent.txt") || rc=$?
check "$rc" "0" "  --write adds a round for the key's vendor"
has "$out" "--harness agy --priority high" "  its dispatch line names agy"
has "$out" "is superseded" "  and says the earlier round was superseded"
check "$(PYTHONPATH="$B" python3 -c 'import handover, sys; print(handover.landing_review(open(sys.argv[1]).read())[0])' "$lrev_brief")" \
  "antigravity" "  the brief's last landing round is the key's"
rc=0; out=$(lrev_call lrev-s6x "$WLW") || rc=$?
check "$rc" "5" "  which is owed in its turn (exit 5)"
printf '*:codex\n' > "$LRK"
# 6d. the owed round's tip is gone from this clone (prepare curated and rebased the branch, here or on another host):
# its Review-patch digest stands for it; with no digest either, nothing is read as owed rather than held for ever
lrev_wt lrev-gone; WLG="$T/wt-lrev-gone"
g_patch=$(lrev_patch "$WLG")
mkdir -p "$WLG/docs/handoff"
printf '# lrev-gone\n\n## Fix round 2026-12-18\n\nReview: landing codex 0123456789abcdef0123456789abcdef01234567\nReview-patch: %s\n\nReview the whole diff.\n' \
  "$g_patch" > "$WLG/docs/handoff/2026-12-18-lrev-gone.md"
git -C "$WLG" add docs && git -C "$WLG" commit -q -m "Review: landing gone tip"
rc=0; out=$(lrev_call lrev-gone-s1 "$WLG") || rc=$?
check "$rc" "5" "landing-review: an owed round whose tip is gone matches by its Review-patch digest (exit 5)"
printf 'b = "lrev-gone-moved"\n' > "$WLG/b.py"
git -C "$WLG" commit -qam "move the code past the owed round"
rc=0; out=$(lrev_call lrev-gone-s2 "$WLG") || rc=$?
check "$rc" "0" "  moving the code clears it (exit 0), with the tip still gone"
printf '# lrev-gone\n\n## Fix round 2026-12-18\n\nReview: landing codex 0123456789abcdef0123456789abcdef01234567\n\nReview the whole diff.\n' \
  > "$WLG/docs/handoff/2026-12-18-lrev-gone.md"
git -C "$WLG" commit -qam "Review: landing gone tip, no digest"
rc=0; out=$(lrev_call lrev-gone-s3 "$WLG") || rc=$?
check "$rc" "0" "  neither the tip nor a digest: not read as owed (exit 0), never a hold no commit clears"

# 7. landing loop (REGATTA_BUILD_AGENT=codex BUILD_REVIEW_KIND=landing): covers exits 0, exits 1 with key back at claude
lrev_wt lrev-cov; WLC="$T/wt-lrev-cov"; LCB="claude/laptop/2026-12-18-lrev-cov"
lrev_log "$LCB" "$WLC"
rc=0; out=$(REGATTA_BUILD_AGENT=codex BUILD_REVIEW_KIND=landing CLAUDE_CODE_SESSION_ID=lrev-cov-b br round "$WLC" --found 0 --fixed 0 --check green) || rc=$?
check "$rc" "0" "landing loop round records cleanly: $out"
rc=0; out=$(REGATTA_BUILD_AGENT=codex BUILD_REVIEW_KIND=landing CLAUDE_CODE_SESSION_ID=lrev-cov-b BUILD_REVIEW_GATE="$GSL" br end "$WLC" --outcome clean) || rc=$?
check "$rc" "0" "landing loop ends clean: $out"
check "$(js "$(git -C "$WLC" rev-parse --absolute-git-dir)/claude/build-review.json" 'd.get("agent"), d.get("review")')" \
  "('codex', 'landing')" "landing loop records agent=codex and review=landing"
rc=0; out=$(lrev_cov lrev-cov-f "$WLC") || rc=$?
check "$rc" "0" "  covers exits 0 for a clean vendor landing loop while landing-reviewer names a vendor"
rc=0; out=$(lrev_call lrev-cov-lr "$WLC") || rc=$?
check "$rc" "4" "  landing-review exits 4 (covered) for that loop"
has "$out" "covered:" "    saying covered"
rc=0; out=$(lrev_cov lrev-cov-y "$WLC" --road yard) || rc=$?
check "$rc" "0" "  the yard's read covers it too while landing-reviewer names a vendor: $out"
printf '*:claude\n' > "$LRK"
rc=0; out=$(lrev_cov lrev-cov-f2 "$WLC") || rc=$?
check "$rc" "1" "  covers exits 1 with landing-reviewer back at claude"
has "$out" "wharf-runs/landing-reviewer is claude" "    naming the key"
rc=0; out=$(lrev_cov lrev-cov-y2 "$WLC" --road yard) || rc=$?
check "$rc" "1" "  and so does the yard's read: the two roads keep one rule"
has "$out" "wharf-runs/landing-reviewer is claude" "    naming the key"
printf '*:codex\n' > "$LRK"

# 8. codex loop without the landing mark is still refused by builder-oversight
lrev_wt lrev-noland; WLN="$T/wt-lrev-noland"; LNB="claude/laptop/2026-12-18-lrev-noland"
lrev_log "$LNB" "$WLN"
rc=0; out=$(REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=lrev-noland-b br round "$WLN" --found 0 --fixed 0 --check green) || rc=$?
check "$rc" "0" "codex build loop round records cleanly: $out"
rc=0; out=$(REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=lrev-noland-b BUILD_REVIEW_GATE="$GSL" br end "$WLN" --outcome clean) || rc=$?
check "$rc" "0" "codex build loop ends clean: $out"
rc=0; out=$(lrev_cov lrev-noland-f "$WLN") || rc=$?
check "$rc" "1" "codex loop without BUILD_REVIEW_KIND=landing is still refused by builder-oversight"
has "$out" "builder-oversight" "  naming builder-oversight"

# 9. landing loop that ended held on the same code gives exit 3
lrev_wt lrev-held; WLH="$T/wt-lrev-held"; LHB="claude/laptop/2026-12-18-lrev-held"
lrev_log "$LHB" "$WLH"
rc=0; out=$(REGATTA_BUILD_AGENT=codex BUILD_REVIEW_KIND=landing CLAUDE_CODE_SESSION_ID=lrev-held-b br round "$WLH" --verdicts "$(vf 1)" --fixed 0 --left 1 --check green) || rc=$?
check "$rc" "0" "held landing loop round records cleanly: $out"
rc=0; out=$(REGATTA_BUILD_AGENT=codex BUILD_REVIEW_KIND=landing CLAUDE_CODE_SESSION_ID=lrev-held-b BUILD_REVIEW_GATE="$GSL" br end "$WLH" --outcome held --why "unfixed") || rc=$?
check "$rc" "0" "held landing loop ends held: $out"
rc=0; out=$(lrev_call lrev-held-f "$WLH") || rc=$?
check "$rc" "3" "landing-review: landing loop ended held on the same code gives exit 3"
has "$out" "held: a vendor landing review round already read this code" "  refusing a second round or Claude fallback"

# 10. moving the code after that loop gives exit 0 again
printf 'b = "lrev-held-moved"\n' > "$WLH/b.py"
git -C "$WLH" commit -qam "move code past held round"
rc=0; out=$(lrev_call lrev-held-f2 "$WLH") || rc=$?
check "$rc" "0" "landing-review: moving the code after a held landing loop gives exit 0 again"
has "$out" "vendor codex:" "  routing the moved code to a fresh vendor round"

# 11. audit share at 100 gives exit 1
printf '100\n' > "$LRA"
rc=0; out=$(lrev_call lrev-aud-f "$WLC") || rc=$?
check "$rc" "1" "landing-review: audit share at 100 gives exit 1 (Claude audit)"
has "$out" "claude: the audit share" "  naming the audit share"
rm -f "$LRA"

# 12. --base differing from origin/main forwards base into review_lane (judge path in --base...HEAD)
git init -q --bare "$T/lrev-base-origin.git"
git init -q -b main "$T/lrev-base"
git -C "$T/lrev-base" remote add origin "$T/lrev-base-origin.git"
mkdir -p "$T/lrev-base/.claude"
printf '{"review_xhigh": ["secret_gate.py"]}\n' > "$T/lrev-base/.claude/workflow.json"
printf 'a = 1\n' > "$T/lrev-base/app.py"
git -C "$T/lrev-base" add .claude/workflow.json app.py && git -C "$T/lrev-base" commit -q -m m1
m1_sha=$(git -C "$T/lrev-base" rev-parse HEAD)
printf 'g = 1\n' > "$T/lrev-base/secret_gate.py"
git -C "$T/lrev-base" add secret_gate.py && git -C "$T/lrev-base" commit -q -m m2
git --git-dir="$T/lrev-base/.git" send-pack "$T/lrev-base-origin.git" main:refs/heads/main >/dev/null 2>&1
git -C "$T/lrev-base" fetch -q origin
git -C "$T/lrev-base" worktree add -q -b claude/laptop/2026-12-18-lrev-base "$T/wt-lrev-base" main
printf 'a = 2\n' > "$T/wt-lrev-base/app.py"
git -C "$T/wt-lrev-base" commit -qam "app change"
rc=0; out=$(CLAUDE_CODE_SESSION_ID=lrev-base-s1 BUILD_REVIEW_GATE="$GSL" BUILD_REVIEW_VENDOR_FENCE="$FLR" \
  "$B/build-review" landing-review "$T/wt-lrev-base" --base "$m1_sha" 2>&1) || rc=$?
check "$rc" "1" "landing-review: --base differing from origin/main forwards base to review_lane"
has "$out" "a judge's path" "  detecting the judge path between --base and HEAD"

# 13. vendor_fence_why loads vendorlib even when build-review is imported without HERE on sys.path
vf_out=$(python3 -c '
import importlib.machinery, importlib.util, sys
p = sys.argv[1]
loader = importlib.machinery.SourceFileLoader("br_probe", p)
spec = importlib.util.spec_from_file_location("br_probe", p, loader=loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
print(m.vendor_fence_why(sys.argv[2], "codex") or "")
' "$B/build-review" "$WL1" 2>&1)
lacks "$vf_out" "No module named" "vendor_fence_why: loads vendorlib when imported outside modules/wharf-runs/bin"

# 14. forge none (no origin remote) routes to Claude (exit 1)
git init -q -b main "$T/lrev-none"
printf 'a = 1\n' > "$T/lrev-none/a.py"
git -C "$T/lrev-none" add a.py && git -C "$T/lrev-none" commit -q -m init
git -C "$T/lrev-none" worktree add -q -b claude/laptop/2026-12-18-lrev-none "$T/wt-lrev-none" main
printf 'b = 1\n' > "$T/wt-lrev-none/b.py"
git -C "$T/wt-lrev-none" add b.py && git -C "$T/wt-lrev-none" commit -q -m work
rc=0; out=$(lrev_call lrev-none-s "$T/wt-lrev-none") || rc=$?
check "$rc" "1" "landing-review: repo with no origin (forge none) routes to Claude (exit 1)"
has "$out" "forge none" "  naming forge none"

# 15. confidential scope name in branch (holdcode.branch_scope) routes to Claude (exit 1)
mkdir -p "$(cfg_own wharf)"
printf '{"scopes": {"vaultx": {"confidential": true, "repos": []}}, "repos": {}}\n' > "$(cfg_own wharf/repos.json)"
git -C "$T/lrev" worktree add -q -b claude/laptop/2026-12-18-vaultx-fix "$T/wt-lrev-scope" main
printf 's = 1\n' > "$T/wt-lrev-scope/s.py"
git -C "$T/wt-lrev-scope" add s.py && git -C "$T/wt-lrev-scope" commit -q -m work
rc=0; out=$(lrev_call lrev-scope-s "$T/wt-lrev-scope") || rc=$?
check "$rc" "1" "landing-review: confidential scope name in branch routes to Claude (exit 1)"
has "$out" "claude:" "  staying on Claude"
rm -f "$(cfg_own wharf/repos.json)"

# 16. standing armed divergence hit gives exit 3 (held) instead of exit 0
lrev_wt lrev-armed; WLA="$T/wt-lrev-armed"; LAB="claude/laptop/2026-12-18-lrev-armed"
atree=$(git -C "$WLA" mktree </dev/null)
ahit=$(printf 'Review round 3 — found 2, fixed 0, left 2, check green\n\nBuild-review: round 3 found=2 fixed=0 left=2 check=green added=10 source=build session=s1 tip=%s armed=A road=ask\n' "$(git -C "$WLA" rev-parse --short=12 HEAD)" | git -C "$WLA" commit-tree "$atree")
git -C "$WLA" update-ref "refs/build-review/$LAB" "$ahit"
git --git-dir="$T/lrev/.git" send-pack "$T/lrev-origin.git" "refs/build-review/$LAB:refs/build-review/$LAB" >/dev/null 2>&1
rc=0; out=$(lrev_call lrev-armed-s "$WLA") || rc=$?
check "$rc" "3" "landing-review: standing armed divergence hit gives exit 3 (held)"
has "$out" "held: round 1" "  naming the armed hit"

# 17. standing unanswered Cap park gives exit 3 (held)
lrev_wt lrev-park; WLP="$T/wt-lrev-park"
mkdir -p "$WLP/docs/handoff"
cat > "$WLP/docs/handoff/2026-12-18-lrev-park.md" <<'EOF'
# lrev-park

## D-list

- **D1 — Cap park: lrev-park's review stopped at its cap.**
  - A — One more fix round.
  - B — Split and redo.
  - C — Stop here.
  - ➤ Answer:
EOF
git -C "$WLP" add docs && git -C "$WLP" commit -q -m "Docs: Cap park D1"
rc=0; out=$(lrev_call lrev-park-s "$WLP") || rc=$?
check "$rc" "3" "landing-review: standing Cap park gives exit 3 (held)"
has "$out" "held: a Cap park item stands" "  naming the Cap park item"
sedi 's/➤ Answer:$/➤ Answer: C/' "$WLP/docs/handoff/2026-12-18-lrev-park.md"; git -C "$WLP" commit -q -am "Owner answers C"
br stands --vendor "$WLP" "$(git -C "$WLP" branch --show-current)" >/dev/null; check "$?" "3" "  answered C: a vendor build may start (it ends held)"
rc=0; out=$(lrev_call lrev-park-s "$WLP") || rc=$?
check "$rc" "3" "  but no landing round, which that end would leave unrun: held"
has "$out" "held: a Cap park item stands" "  naming the item"

# 18. unreadable round ref and absent review=landing tip commit fail closed (exit 3)
lrev_wt lrev-corrupt; WLR="$T/wt-lrev-corrupt"; LRB="claude/laptop/2026-12-18-lrev-corrupt"
bblob=$(printf 'not a commit\n' | git -C "$WLR" hash-object -w --stdin)
git -C "$WLR" update-ref "refs/build-review/$LRB" "$bblob"
rc=0; out=$(lrev_call lrev-corrupt-s "$WLR") || rc=$?
check "$rc" "3" "landing-review: corrupt non-commit round ref fails closed with exit 3"
has "$out" "held:" "  reporting held"
lrev_wt lrev-missing; WLM="$T/wt-lrev-missing"; LMB="claude/laptop/2026-12-18-lrev-missing"
mtree=$(git -C "$WLM" mktree </dev/null)
mhit=$(printf 'Review round 1 — found 1, fixed 0, left 1, check green\n\nBuild-review: round 1 found=1 fixed=0 left=1 check=green added=1 source=build session=s1 tip=aaaaaaaaaaaaaaaa review=landing\n' | git -C "$WLM" commit-tree "$mtree")
git -C "$WLM" update-ref "refs/build-review/$LMB" "$mhit"
git --git-dir="$T/lrev/.git" send-pack "$T/lrev-origin.git" "refs/build-review/$LMB:refs/build-review/$LMB" >/dev/null 2>&1
rc=0; out=$(lrev_call lrev-missing-s "$WLM") || rc=$?
check "$rc" "3" "landing-review: review=landing round with absent tip commit and no patch= fails closed (exit 3)"
has "$out" "held: the round ref did not read" "  naming the missing tip commit"
mpatch=$(python3 -c '
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("br_p", sys.argv[1])
spec = importlib.util.spec_from_file_location("br_p", sys.argv[1], loader=loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
print(m.code_patch(sys.argv[2], "main", "HEAD"))
' "$B/build-review" "$WLM")
mhit2=$(printf 'Review round 2 — found 1, fixed 0, left 1, check green\n\nBuild-review: round 2 found=1 fixed=0 left=1 check=green added=1 source=build session=s1 tip=bbbbbbbbbbbbbbbb review=landing patch=%s\n' "$mpatch" | git -C "$WLM" commit-tree "$mtree")
git -C "$WLM" update-ref "refs/build-review/$LMB" "$mhit2"
git --git-dir="$T/lrev/.git" send-pack "$T/lrev-origin.git" "refs/build-review/$LMB:refs/build-review/$LMB" >/dev/null 2>&1
rc=0; out=$(lrev_call lrev-missing-s2 "$WLM") || rc=$?
check "$rc" "3" "landing-review: review=landing round with absent tip commit matches via patch= (exit 3)"
has "$out" "held: a vendor landing review round already read this code" "  matching the recorded patch digest"

# 19. build-review park maps REGATTA_BUILD_AGENT=antigravity to --harness agy
lrev_wt lrev-agy-park; WLAP="$T/wt-lrev-agy-park"; LAPB="claude/laptop/2026-12-18-lrev-agy-park"
mkdir -p "$WLAP/docs/handoff"
printf 'Tier: worker\n\n# lrev-agy-park\n' > "$WLAP/docs/handoff/2026-12-18-lrev-agy-park.md"
git -C "$WLAP" add docs && git -C "$WLAP" commit -q -m "seed brief"
lrev_log "$LAPB" "$WLAP"
REGATTA_BUILD_AGENT=antigravity CLAUDE_CODE_SESSION_ID=lrev-agy-s1 br round "$WLAP" --verdicts "$(vf 1)" --fixed 0 --left 1 --check green >/dev/null
REGATTA_BUILD_AGENT=antigravity CLAUDE_CODE_SESSION_ID=lrev-agy-s1 BUILD_REVIEW_GATE="$GSL" br end "$WLAP" --outcome cap >/dev/null
cat > "$T/lrev-disp-stub" <<'DISPEOF'
#!/bin/sh
printf '%s\n' "$*" > "$LREV_DISP_ARGS"
exit 0
DISPEOF
chmod +x "$T/lrev-disp-stub"
rc=0; out=$(LREV_DISP_ARGS="$T/lrev-disp.args" BUILD_REVIEW_DISPATCH="$T/lrev-disp-stub" \
  REGATTA_BUILD_AGENT=antigravity CLAUDE_CODE_SESSION_ID=lrev-agy-s1 "$B/build-review" park "$WLAP" 2>&1) || rc=$?
check "$rc" "0" "build-review park: succeeds under REGATTA_BUILD_AGENT=antigravity: $out"
has "$(cat "$T/lrev-disp.args")" "--harness agy" "  mapping antigravity to --harness agy"

# 20. origin round ref holding a non-commit fails closed (exit 3) even when refs/heads/<branch> reads cleanly
lrev_wt lrev-badorig; WLO="$T/wt-lrev-badorig"; LOB="claude/laptop/2026-12-18-lrev-badorig"
git --git-dir="$T/lrev/.git" send-pack "$T/lrev-origin.git" "$LOB:refs/heads/$LOB" >/dev/null 2>&1
obblob=$(printf 'not a commit\n' | git --git-dir="$T/lrev-origin.git" hash-object -w --stdin)
git --git-dir="$T/lrev-origin.git" update-ref "refs/build-review/$LOB" "$obblob"
rc=0; out=$(lrev_call lrev-badorig-s "$WLO") || rc=$?
check "$rc" "3" "landing-review: unreadable origin round ref fails closed with exit 3"
has "$out" "origin's round ref did not read" "  naming origin's unreadable round ref"

# 21. repo with non-origin remote (upstream) and no origin still routes to Claude (forge none)
git init -q -b main "$T/lrev-up"
git -C "$T/lrev-up" remote add upstream "$T/lrev-origin.git"
printf 'u = 1\n' > "$T/lrev-up/u.py"
git -C "$T/lrev-up" add u.py && git -C "$T/lrev-up" commit -q -m init
git -C "$T/lrev-up" worktree add -q -b claude/laptop/2026-12-18-lrev-up "$T/wt-lrev-up" main
printf 'u = 2\n' > "$T/wt-lrev-up/u.py"
git -C "$T/wt-lrev-up" add u.py && git -C "$T/wt-lrev-up" commit -q -m work
rc=0; out=$(lrev_call lrev-up-s "$T/wt-lrev-up") || rc=$?
check "$rc" "1" "landing-review: repo with non-origin remote and no origin routes to Claude (exit 1)"
has "$out" "forge none" "  naming forge none"

# 22. 0-round held landing end writes landing-held trailer (R3), excluding transient limit/pending waits
lrev_wt lrev-held0; WLH0="$T/wt-lrev-held0"; LH0B="claude/laptop/2026-12-18-lrev-held0"
BUILD_REVIEW_KIND=landing REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=lrev-h0-lim \
  BUILD_REVIEW_GATE="$GSL" br end "$WLH0" --outcome held --why "usage limit: own login exhausted" >/dev/null
rc=0; out=$(lrev_call lrev-h0-c1 "$WLH0") || rc=$?
check "$rc" "0" "landing-review: transient usage-limit 0-round held end leaves exit 0 for retry"
BUILD_REVIEW_KIND=landing REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=lrev-h0-pend \
  BUILD_REVIEW_GATE="$GSL" br end "$WLH0" --outcome held --why "pending CI: still running" >/dev/null
rc=0; out=$(lrev_call lrev-h0-c2 "$WLH0") || rc=$?
check "$rc" "0" "landing-review: transient pending-CI 0-round held end leaves exit 0 for retry"
# a stop before any review turn (run-vendor passes no --landing-read): preparation, merging main, a signal; no vendor
# read this code, so a later /finish sends it to its round again
BUILD_REVIEW_KIND=landing REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=lrev-h0-prep \
  BUILD_REVIEW_GATE="$GSL" br end "$WLH0" --outcome held --why "held: the preparation could not merge main" >/dev/null
rc=0; out=$(lrev_call lrev-h0-p1 "$WLH0") || rc=$?
check "$rc" "0" "landing-review: a held end before any review turn (prepare) writes no landing-held: exit 0"
BUILD_REVIEW_KIND=landing REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=lrev-h0-sig \
  BUILD_REVIEW_GATE="$GSL" br end "$WLH0" --outcome held --why "failed: launcher stopped by signal 15" >/dev/null
rc=0; out=$(lrev_call lrev-h0-p2 "$WLH0") || rc=$?
check "$rc" "0" "landing-review: a signal's held end with no review turn writes no landing-held: exit 0"
lacks "$(git -C "$WLH0" log --format=%B "refs/build-review/$LH0B" 2>/dev/null)" "landing-held" "  no landing-held on the round ref"
BUILD_REVIEW_KIND=landing REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=lrev-h0-fail \
  BUILD_REVIEW_GATE="$GSL" br end "$WLH0" --outcome held --why "failed: review output malformed" --landing-read >/dev/null
rc=0; out=$(lrev_call lrev-h0-c3 "$WLH0") || rc=$?
check "$rc" "3" "landing-review: 0-round non-transient held landing end writes landing-held and gives exit 3"
has "$out" "held: a vendor landing review round already read this code" "  blocking a second vendor round on the same code"
printf 'b = "moved-after-held0"\n' > "$WLH0/b.py"
git -C "$WLH0" add b.py && git -C "$WLH0" commit -q -m "move code after held0"
rc=0; out=$(lrev_call lrev-h0-c4 "$WLH0") || rc=$?
check "$rc" "0" "landing-review: moving code after 0-round landing-held gives exit 0 again"

# 23. landing-review --write on a prepared branch preserves needs: frontmatter, Live: and Task: from prepared_intent()
lrev_wt lrev-prep; WLP2="$T/wt-lrev-prep"; LP2B="claude/laptop/2026-12-18-lrev-prep"
mkdir -p "$WLP2/docs/handoff"
cat > "$WLP2/docs/handoff/2026-12-18-lrev-prep.md" <<'PREPEOF'
---
needs: macos
---
# lrev-prep

Task: Keep original task body on prepared branch.
Live: touches live fleet config.
PREPEOF
git -C "$WLP2" add docs && git -C "$WLP2" commit -q -m "seed brief for prepare"
CLAUDE_CODE_SESSION_ID=lrev-prep-p "$B/build-review" prepare "$WLP2" >/dev/null 2>&1
rc=0; out=$(lrev_call lrev-prep-w "$WLP2" --write) || rc=$?
check "$rc" "0" "landing-review --write: succeeds on a prepared branch without on-disk brief"
prep_brief=$(git -C "$WLP2" ls-tree -r --name-only HEAD -- docs/handoff/ | grep -- 'lrev-prep\.md$' | tail -1)
prep_body=$(git -C "$WLP2" show "HEAD:$prep_brief")
has "$prep_body" "needs: macos" "  preserving needs: frontmatter from prepared_intent"
has "$prep_body" "Live: touches live fleet config." "  preserving Live: line from prepared_intent"
has "$prep_body" "Task: Keep original task body on prepared branch." "  preserving Task: line from prepared_intent"
has "$prep_body" "Review: landing codex" "  appending the landing review section"

# 24. landing round with post-review fix commit records reviewed=<C1>, not post-fix tip <C2> (no covers/landing-review deadlock)
lrev_wt lrev-postfix; WLPF="$T/wt-lrev-postfix"; LPFB="claude/laptop/2026-12-18-lrev-postfix"
c1_sha=$(git -C "$WLPF" rev-parse HEAD)
lrev_log "$LPFB" "$WLPF"
printf 'b = "post-review-fix"\n' > "$WLPF/b.py"
git -C "$WLPF" add b.py && git -C "$WLPF" commit -q -m "fix after review read C1"
c2_sha=$(git -C "$WLPF" rev-parse HEAD)
BUILD_REVIEW_KIND=landing REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=lrev-pf-s1 \
  BUILD_REVIEW_GATE="$GSL" br round "$WLPF" --found 0 --fixed 0 --left 0 --check green >/dev/null
BUILD_REVIEW_KIND=landing REGATTA_BUILD_AGENT=codex CLAUDE_CODE_SESSION_ID=lrev-pf-s1 \
  BUILD_REVIEW_GATE="$GSL" br end "$WLPF" --outcome clean >/dev/null
rc=0; out=$(lrev_cov lrev-pf-c1 "$WLPF") || rc=$?
check "$rc" "1" "landing-review post-review fix: covers sees code moved since C1 (exit 1)"
rc=0; out=$(lrev_call lrev-pf-c2 "$WLPF") || rc=$?
check "$rc" "0" "landing-review post-review fix: landing-review exits 0 for unreviewed C2 instead of deadlocking at 3"
pf_msg=$(git -C "$WLPF" log -2 --format=%B "refs/build-review/$LPFB")
has "$pf_msg" "reviewed=${c1_sha:0:12}" "  recording reviewed=<C1> on the review=landing trailer"

# 26. park_brief's prepared_intent fallback is landing-review's alone: a park with no brief on disk and none gone keeps
# the bare heading, as before review-vendors (prepared_intent stood in: which branches it reads is prepare's own case)
pb=$(python3 -c '
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("br_pb", sys.argv[1])
spec = importlib.util.spec_from_file_location("br_pb", sys.argv[1], loader=loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
m.gone_brief = lambda *a, **k: None
m.prepared_intent = lambda wt: ("raw", "# lrev1\n\nTask: the prepared intent.\n")
br = "claude/laptop/2026-12-18-lrev1"
print(repr(m.park_brief(sys.argv[2], br)[1]), "Task: the prepared intent." in m.park_brief(sys.argv[2], br, intent_fallback=True)[1])
' "$B/build-review" "$WL1" 2>&1)
check "$pb" "'# lrev1\n' True" "park_brief: a park keeps the bare heading; landing-review's intent_fallback reads prepared_intent"

# 25. an uncaught error inside the verb exits 3 (held), never 1, which /finish reads as claude
rc=0; out=$(CLAUDE_CODE_SESSION_ID=lrev-crash-s BUILD_REVIEW_GATE="$GSL" BUILD_REVIEW_VENDOR_FENCE="$FLR" python3 -c '
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("br_crash", sys.argv[1])
spec = importlib.util.spec_from_file_location("br_crash", sys.argv[1], loader=loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
def boom(*a, **k):
    raise RuntimeError("forced: the round ref read raised")
m.landing_read = boom
sys.exit(m.main(["landing-review", sys.argv[2], "--base", "main"]))
' "$B/build-review" "$WL1" 2>&1) || rc=$?
check "$rc" "3" "landing-review: an uncaught error exits 3 (held), never 1"
has "$out" "held: landing-review could not judge (RuntimeError: forced: the round ref read raised)" "  with its words"
has "$out" "build-review is broken here: fix it, then /finish again" "  and the crash's unblock"
# 25b. at the default key a crash is today's review (exit 1 with its claude: line), as before this verb (the second fix
# review, item 8); where()'s own refusal stays exit 2
printf '*:claude\n' > "$LRK"
rc=0; out=$(CLAUDE_CODE_SESSION_ID=lrev-crash-c python3 -c '
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("br_crash_c", sys.argv[1])
spec = importlib.util.spec_from_file_location("br_crash_c", sys.argv[1], loader=loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
def boom(*a, **k):
    raise RuntimeError("forced: where raised")
m.where = boom
sys.exit(m.main(["landing-review", sys.argv[2], "--base", "main"]))
' "$B/build-review" "$WL1" 2>&1) || rc=$?
check "$rc" "1" "landing-review: an uncaught error with the key at claude exits 1 (today's review)"
has "$out" "claude: landing-review failed (RuntimeError: forced: where raised), and wharf-runs/landing-reviewer is claude" "  with its claude: line"
mkdir -p "$T/lrev-nogit"
rc=0; out=$(CLAUDE_CODE_SESSION_ID=lrev-crash-n GIT_CEILING_DIRECTORIES="$T" "$B/build-review" landing-review "$T/lrev-nogit" --base main 2>&1) || rc=$?
check "$rc" "2" "  a folder that is no git checkout: where()'s refusal, exit 2, never a hold"
lacks "$out" "could not judge" "    not read as a crash"

rm -f "$LRK" "$LRA"
if [ -n "$RGL_LREV" ]; then export REVIEW_GATE_LOG="$RGL_LREV"; else unset REVIEW_GATE_LOG; fi
export CLAUDE_CODE_SESSION_ID=s0

echo "== early-redesign S5: the early signals, recorded in shadow"
EM="$(cfg_own wharf-runs/diverge-early-mode)"; rm -f "$EM"
check "$(for k in early-mode r1-floor r2-pair-a r2-pair-b r2-sum r2-delta r2-delta-floor; do br limit "diverge-$k"; done | tr '\n' ' ')" \
  "shadow 7 5 4 10 100 3 " "the limits' defaults"
for m in triage ab arm; do printf '%s\n' "$m" > "$EM"; check "$(br limit diverge-early-mode)" "$m" "  diverge-early-mode $m reads (S21)"; done
printf 'maybe\n' > "$EM"; has "$(br limit diverge-early-mode)" "is none of off, shadow, triage, ab, arm — the default, shadow" "  another word: the default, said on stderr"
check "$(br limit diverge-early-gated)" "off" "  diverge-early-gated: off by default"
printf 'off\n' > "$EM"; check "$(br limit diverge-early-mode)" "off" "  off reads"
rm -f "$EM"
cat > "$T/early.py" <<'PYEARLY'
import importlib.machinery, importlib.util, sys
def load(p):
    ld = importlib.machinery.SourceFileLoader("br_early", p)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("br_early", p, loader=ld))
    ld.exec_module(mod)
    return mod
m = load(sys.argv[1])
DEF = {k: v[0] for k, v in m.DIVERGE.items()}
bad, read = [], []
def sig(found, added=None, **over):
    lim = dict(DEF, **{"wharf-runs/diverge-" + k.replace("_", "-"): v for k, v in over.items()})
    m.diverge_limit = lambda k: read.append(k) or lim[k]
    added = added or [0] * len(found)
    return m.judge_early([{"found": f, "added": a} for f, a in zip(found, added)], "here",
                         lim["wharf-runs/diverge-ratio"], lim["wharf-runs/diverge-lines"])
def case(name, want, *a, **k):
    got = sig(*a, **k)
    if (len(got["why"]) if got else 0) != want:
        bad.append("%s: wanted %d reason(s), got %s" % (name, want, got))
# each clause alone, at its limits and just below each
case("E1 at the floor", 1, [7])
case("E1 below", 0, [6])
case("the pair at both", 1, [5, 4])
case("the pair, round 1 below", 0, [4, 4])
case("the pair, round 2 below", 0, [5, 3])
case("the sum at both", 1, [7, 3])
case("the sum below", 0, [6, 3])
case("the sum, round 2 below its floor", 0, [9, 2])
case("growth at both", 1, [3, 3], [50, 150])
case("growth below", 0, [3, 3], [50, 149])
case("growth, round 2 below its floor", 0, [3, 2], [50, 150])
case("rule B at both", 1, [3, 1], [200, 400])
case("rule B, the lines below", 0, [3, 1], [199, 398])
case("rule B, the ratio below", 0, [3, 1], [201, 401])
# what a round's data may lack
case("growth from zero", 1, [3, 3], [0, 100])
case("rule B from zero", 0, [3, 1], [0, 900])
case("round 1's lines unread", 0, [3, 3], [None, 100])
case("round 2's lines unread", 0, [3, 3], [0, None])
case("the counts judge without the lines", 2, [7, 4], [None, None])
# a loop that converges fast, whatever it added
case("fast clean, round 1", 0, [2], [30])
case("fast clean, round 2", 0, [2, 0], [30, 40])
case("nothing found after a crowded round 1", 0, [12, 0], [100, 900])
# each key at 0 turns off its clause, never lets it through
case("r1-floor 0", 0, [50], r1_floor=0)
case("pair-a 0", 0, [5, 4], r2_pair_a=0)
case("pair-b 0", 0, [5, 4], r2_pair_b=0)
case("sum 0", 0, [7, 3], r2_sum=0)
case("delta 0", 0, [3, 3], [50, 150], r2_delta=0)
case("delta-floor 0, the sum", 0, [9, 2], r2_delta_floor=0)
case("delta-floor 0, growth", 0, [1, 1], [50, 150], r2_delta_floor=0)
case("ratio 0", 0, [3, 1], [200, 400], ratio=0)
case("lines 0", 0, [3, 1], [200, 400], lines=0)
# rounds it does not judge, and the mode
case("no round", 0, [])
case("round 3", 0, [9, 9, 9], [0, 500, 900])
case("off", 0, [9, 9], [0, 500], early_mode="off")
got = sig([8, 4], [100, 300])
want = {"mode": "shadow", "action": "none", "rules": ["E"], "count_round": 2, "since": "here", "found": [8, 4],
        "added": [100, 300], "growth": 200}
if {k: v for k, v in got.items() if k != "why"} != want or len(got["why"]) != 4:
    bad.append("the signal's own words: %s" % got)
if sig([7])["rules"] != ["E1"] or sig([7])["growth"] is not None:
    bad.append("round 1's signal: %s" % sig([7]))
if {"wharf-runs/diverge-ratio", "wharf-runs/diverge-lines"} & set(read):
    bad.append("rule B's limits read again: the round read them, and a bad value would be said twice")
print("\n".join(bad) or "ok")
PYEARLY
check "$(python3 "$T/early.py" "$B/build-review")" "ok" "each clause at its limit, just below, off at 0, and on missing lines"

logne() { python3 -c 'import json, sys; print(sum(1 for l in open(sys.argv[1]) if json.loads(l).get("kind") == "diverge-early"))' "$BUILD_REVIEW_LOG"; }
# the same two rounds on two branches, one in shadow and one off: found 8 then 4, 100 code lines then 200
early_two() { local w="$1" s="$2" n
  for n in "8 100" "4 200"; do
    python3 -c 'import sys; open(sys.argv[1], "w").write("".join("x = %d\n" % i for i in range(int(sys.argv[2]))))' "$w/code.py" "${n#* }"
    git -C "$w" add code.py; git -C "$w" commit -q -m "to ${n#* }"
    rnd "$s" "$w" "${n% *}"; echo "exit $?"
  done; }
ref_words() { git -C "$1" log --format=%B "$(rref "$1")" | sed -E 's/(session|tip)=[^ ]*//g'; }
WES=$(nwt early-shadow); RES=$(rec "$WES"); WEO=$(nwt early-off); REO=$(rec "$WEO")
n0=$(logne); outs=$(early_two "$WES" ears); n1=$(logne)
printf 'off\n' > "$EM"; outo=$(early_two "$WEO" earo); n2=$(logne); rm -f "$EM"
check "$((n1 - n0)) $((n2 - n1))" "2 0" "shadow logs a line a round, off none"
check "$outs" "$outo" "  the rounds' words and exits are the same either way"
check "$(printf '%s\n' "$outs" | grep -c '^exit 0$')" "2" "  and both exits are 0"
check "$(ref_words "$WES")" "$(ref_words "$WEO")" "  so are the round ref's commits"
check "$(js "$RES" '[(r["early_diverge"]["rules"], r["early_diverge"]["action"], r["early_diverge"]["growth"]) for r in d["rounds"]]')" \
  "[(['E1'], 'none', None), (['E'], 'none', 100)]" "  each signal is on its round"
check "$(js "$REO" '["early_diverge" in r for r in d["rounds"]], d.get("grants")')" "([False, False], None)" "  off leaves the round without one"
check "$(js "$RES" '[r.get("diverge") for r in d["rounds"]], d.get("grants")')" "([None, None], None)" "  and no rule's hit nor a cap granted comes of it"
check "$(python3 - "$BUILD_REVIEW_LOG" <<'PYELOG'
import json, sys
rows = [d for d in map(json.loads, open(sys.argv[1])) if d.get("kind") == "diverge-early" and d.get("session") == "ears"]
print([(d["project"], d["branch"], d["mode"], d["action"], d["phase"], d["round"], d["branch_round"], d["found"], d["added"],
        d["growth"], len(d["why"])) for d in rows][-1], any("rounds" in d or "ended" in d for d in rows))
PYELOG
)" "('repo', 'claude/laptop/2026-11-03-early-shadow', 'shadow', 'none', 'build', 2, 2, [8, 4], [100, 200], 100, 3) False" \
  "  the line names its branch and round, and carries counts, growth and reasons, never a loop's fields"
# a host that cannot read origin's round ref judges its own short count, and the signal says so
check "$(js "$RES" '[r["early_diverge"].get("count_unread") for r in d["rounds"]]')" "[None, None]" "  a count that read carries no mark"
WEU=$(nwt early-unread); git -C "$T/repo" remote add origin "$T/no-such-origin.git"
out=$(rnd earu "$WEU" 7); check "$?" "0" "origin's round ref out of reach: the round is recorded"
git -C "$T/repo" remote remove origin
check "$(js "$(rec "$WEU")" 'd["rounds"][0]["early_diverge"]["count_unread"]') $(python3 -c 'import json, sys; print([d.get("count_unread") for d in map(json.loads, open(sys.argv[1])) if d.get("kind") == "diverge-early" and d.get("session") == "earu"])' "$BUILD_REVIEW_LOG")" \
  "True [True]" "  its signal and its log line say the count may be short"
# what the line says of a round that is no whole build review; it never names a builder (usage-report's push would open it)
elast() { python3 -c 'import json, sys; print([[d.get(k) for k in ("phase", "review", "agent", "narrow", "count_round")] for d in map(json.loads, open(sys.argv[1])) if d.get("kind") == "diverge-early" and d.get("session") == sys.argv[2]][-1])' "$BUILD_REVIEW_LOG" "$1"; }
check "$(elast ears)" "['build', None, None, None, 2]" "  a whole build review by Claude: no mark"
WEL=$(nwt early-landing)
out=$(REGATTA_BUILD_AGENT=codex BUILD_REVIEW_KIND=landing rnd earl "$WEL" 7); check "$?" "0" "a vendor's landing review finds 7: recorded"
check "$(elast earl)" "['build', 'landing', None, None, 1]" "  its line says landing, though its phase is build, and names no agent"
EK=$(cat "$K" 2>/dev/null); EGL=${REVIEW_GATE_LOG-}; printf '1\n' > "$K"; export REVIEW_GATE_LOG="$T/log/rg-early.jsonl"
WEN=$(nwt2 early); rg "$(nbr "$WEN")" "$WEN"; printf 'n = 2\n' > "$WEN/n.py"; git -C "$WEN" commit -qam "round 1's fix"
rnd earn "$WEN" 5 >/dev/null; rg "$(nbr "$WEN")" "$WEN"
out=$(CLAUDE_CODE_SESSION_ID=earn br round "$WEN" --verdicts "$(vf 4)" --fixed 0 --check green); check "$?" "0" "a narrow round, the count's second, finds 4 after 5: recorded"
check "$(elast earn)" "['build', None, None, True, 2]" "  its line says narrow"
if [ -n "$EK" ]; then printf '%s\n' "$EK" > "$K"; else rm -f "$K"; fi
if [ -n "$EGL" ]; then export REVIEW_GATE_LOG="$EGL"; else unset REVIEW_GATE_LOG; fi
# compare over that log with the signals and without: the same rows, the same hits
mkdir -p "$T/early-with" "$T/early-without"
CLAUDE_CODE_SESSION_ID=ears br end "$WES" --outcome cap >/dev/null
cp "$BUILD_REVIEW_LOG" "$T/early-with/build-review.jsonl"
grep -v '"kind": "diverge-early"' "$BUILD_REVIEW_LOG" > "$T/early-without/build-review.jsonl"
check "$(grep -c '"kind": "diverge-early"' "$T/early-with/build-review.jsonl" | sed 's/^[1-9][0-9]*$/some/') $(grep -c '"kind": "diverge-early"' "$T/early-without/build-review.jsonl")" "some 0" "compare: one log holds the signals, the other none"
cat > "$T/early_compare.py" <<'PYECMP'
import importlib.machinery, importlib.util, sys
def load(p):
    ld = importlib.machinery.SourceFileLoader("br_early", p)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("br_early", p, loader=ld))
    ld.exec_module(mod)
    return mod
m = load(sys.argv[1])
def read(d):
    u = m.compare_utility(d)
    return repr(m.compare(d)).replace(d, ""), repr(u).replace(d, "")
a, b = read(sys.argv[2]), read(sys.argv[3])
print(a == b, "early-shadow" in a[0])
PYECMP
check "$(python3 "$T/early_compare.py" "$B/build-review" "$T/early-with" "$T/early-without" 2>&1 | tail -1)" "True True" "  its rows, hits and utility read the same with them and without"

echo "== early-redesign S6: suspect previews a verified round and writes nothing"
# every file's place, size and time under the repo's git dir (refs, reflogs, objects, records), a worktree, the logs
# and an origin: what a preview may not move. The last two looks are kept, so a failing case names what moved between them
snap() { [ ! -f "$T/snap.new" ] || mv "$T/snap.new" "$T/snap.old"; python3 - "$T/snap.new" "$T/repo/.git" "$T/log" "$@" <<'PYSNAP'
import hashlib, os, sys
rows = []
for top in sys.argv[2:]:
    for d, _, fs in sorted(os.walk(top)):
        rows += ["%s/%s\t%d %d\n" % (d, f, st.st_size, st.st_mtime_ns) for st, f in ((os.lstat(os.path.join(d, f)), f) for f in sorted(fs))]
data = "".join(rows).encode()
open(sys.argv[1], "wb").write(data)
print(hashlib.sha256(data).hexdigest())
PYSNAP
}
moved() { python3 - "$T" <<'PYMOVED'
import sys
a, b = (dict(l.split("\t") for l in open("%s/snap.%s" % (sys.argv[1], w)).read().splitlines()) for w in ("old", "new"))
hit = sorted(n for n in a.keys() | b.keys() if a.get(n) != b.get(n))
print("moved, %d file(s): %s" % (len(hit), ", ".join(("new " if n not in a else "gone " if n not in b else "") + n[len(sys.argv[1]) + 1:] for n in hit[:6])))
PYMOVED
}
sus() { CLAUDE_CODE_SESSION_ID="$1" python3 "$B/build-review" suspect "$2" "${@:3}" --json 2>"$T/sus.err"; }
# pvw SESSION WORKTREE VERDICTS WANT WHAT [ORIGIN]: the preview, unmoved files, then the same round recorded; WANT is
# the rule @ the count's round, or none. The two signals are compared whole
pvw() { local a b out rc want="$4" r; r="$(rec "$2")"; [ -z "${PV_PHASE:-}" ] || r="${r%.json}-$PV_PHASE.json"
  a=$(snap "$2" ${6:+"$6"}); out=$(sus "$1" "$2" --verdicts "$3" ${PV_PHASE:+--phase "$PV_PHASE"}); rc=$?; b=$(snap "$2" ${6:+"$6"})
  check "$rc $([ "$a" = "$b" ] && echo unmoved || moved)" "3 unmoved" "$5: exit 3, no ref, record, log or file moved"
  CLAUDE_CODE_SESSION_ID="$1" python3 "$BR_FULL" "$B/build-review" round "$2" --verdicts "$3" --fixed "$(printf '%s' "$out" | python3 -c 'import json, sys; print(json.load(sys.stdin)["found"][-1])')" \
    --check green ${PV_PHASE:+--phase "$PV_PHASE"} >/dev/null 2>&1; rc=$?
  check "$rc $(python3 - "$out" "$r" <<'PYPV'
import json, sys
p, r = json.loads(sys.argv[1]), json.load(open(sys.argv[2]))["rounds"][-1]
e = p["early_diverge"]
same = (e == r.get("early_diverge") and p["bloat"] == r.get("bloat") and p["raised"] == r["raised"] and p["open_s1"] == r["open_s1"]
        and p["carried"] == r.get("carried", 0) and p["found"][-1] == r["found"] and p["added"][-1] == r["added"])
print("same" if same else "%s is not %s" % (p, r), "%s@%d" % (e["rules"][0], p["count_round"]) if e else "none")
PYPV
)" "0 same $want" "  and the round recorded next says the same: $want"; }
grow() { python3 -c 'import sys; open(sys.argv[1], "w").write("".join("x = %d\n" % i for i in range(int(sys.argv[2]))))' "$1/code.py" "$2"
  git -C "$1" add code.py; git -C "$1" commit -q -m "to $2"; }
SGL=${REVIEW_GATE_LOG-}; export REVIEW_GATE_LOG="$T/log/rg-suspect.jsonl"
W6=$(nwt sus-two); grow "$W6" 100
pvw su1 "$W6" "$(vf 8)" E1@1 "round 1 finds 8"
grow "$W6" 200; pvw su2 "$W6" "$(vf 3)" E@2 "round 2, another session's, 100 lines more with 3 found"
pvw su2 "$W6" "$(vf 9)" none "round 3 is past the early rounds"
W6=$(nwt sus-quiet); grow "$W6" 10
pvw suq "$W6" "$(vf 6)" none "round 1 finds 6, below the floor"
W6=$(nwt sus-zero); pvw suz "$W6" "$(vf 7)" E1@1 "round 1 of no code"
grow "$W6" 100; pvw suz "$W6" "$(vf 3)" E@2 "from none to 100 lines with 3 found"
W6=$(nwt sus-head); grow "$W6" 10; rg "$(nbr "$W6")" "$W6"; pvw suh "$W6" "$(vf 4)" none "round 1, its review logged"
sleep 1; grow "$W6" 30; rg "$(nbr "$W6")" "$W6"; grow "$W6" 400
pvw suh "$W6" "$(vf 3)" none "a fix after the review: the lines are those the review read"
# whose record is read shows in the lines: the session's own round 1 bounds its gate lines, another's does not
W6=$(nwt sus-whose); grow "$W6" 10; rg "$(nbr "$W6")" "$W6"; rnd suw "$W6" 4 >/dev/null; sleep 1; grow "$W6" 210; WV=$(vf 3)
check "$(for x in suw suw2; do sus $x "$W6" --verdicts "$WV" | python3 -c 'import json, sys; print(json.load(sys.stdin)["added"])'; done | tr '\n' ' ')" "[10, 210] [10, 10] " "a preview is the calling session's: its own round bounds the review it reads"
pvw suw2 "$W6" "$WV" none "  and another session's round reads as its preview did"
W6=$(nwt sus-clean); br_as() { CLAUDE_CODE_SESSION_ID="$1" python3 "$BR_FULL" "$B/build-review" "${@:2}" 2>&1; }
rnd suc "$W6" 5 >/dev/null; br_as suc round "$W6" --found 0 --fixed 0 --check green >/dev/null; br_as suc end "$W6" --outcome clean >/dev/null
pvw suc2 "$W6" "$(vf 7)" E1@1 "after a clean end the count starts again"
W6=$(nwt sus-off); printf 'off\n' > "$EM"; has "$(CLAUDE_CODE_SESSION_ID=suo br suspect "$W6" --verdicts "$(vf 9)")" "no early signal (wharf-runs/diverge-early-mode is off)" "the mode off is said"
pvw suo "$W6" "$(vf 9)" none "the mode off"
printf 'maybe\n' > "$EM"; sus suo "$W6" --found 0 >/dev/null; check "$(grep -c 'is none of off, shadow' "$T/sus.err")" "1" "a mode that is no value is said once"; rm -f "$EM"
W6=$(nwt sus-fin); grow "$W6" 10; rg "$(nbr "$W6")" "$W6" finish; grow "$W6" 50
check "$(sus suf "$W6" --found 0 --phase finish | python3 -c 'import json, sys; print(json.load(sys.stdin)["added"])')" "[10]" "--phase finish reads the landing's own review"
PV_PHASE=finish pvw suf "$W6" "$(vf 7)" E1@1 "a landing's own round"
W6="$T/wt-sus-detached"; git -C "$T/repo" worktree add -q --detach "$W6" main
pvw sud "$W6" "$(vf 7)" E1@1 "a detached HEAD counts its own record"
has "$(cat "$T/sus.err")" "the count may be short: a detached HEAD" "  saying the count may be short"
# carried findings: uncounted while a split ends the step, WRONG with none
W6=$(nwt sus-carried); pvw suv "$W6" "$CVF" none "with no split a CARRIED block counts"
check "$(sus suv "$W6" --verdicts "$CVF" | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["found"][-1], d["carried"])')" "3 0" "  as WRONG, 3 of 3"
printf 'Review loop: a split\n\nBuild-review: split hit=0 doc=d.md step=S2 from=S1 session=x\n' > "$T/sus-split"
git -C "$W6" update-ref "$(rref "$W6")" "$(git -C "$W6" commit-tree "$(git -C "$W6" mktree </dev/null)" -p "$(rref "$W6")" -F "$T/sus-split")"
check "$(sus suv "$W6" --verdicts "$CVF" | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["found"], d["carried"], d["raised"])')" "[2] 1 3" "  with one standing the S2 is carried and the count starts again"
pvw suv2 "$W6" "$CVF" none "  a round after a split"
# zero found, and a verifier's file that confirms nothing
W6=$(nwt sus-none); out=$(sus sun "$W6" --found 0); check "$? $(printf '%s' "$out" | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["early_diverge"], d["found"], d["count_round"])')" "3 None [0] 1" "--found 0: exit 3, no signal"
pvw sun "$W6" "$(vf 0)" none "a report that confirms nothing"
out=$(CLAUDE_CODE_SESSION_ID=sun br suspect "$W6" --verdicts "$(vf 10)"); check "$?" "3" "without --json, a shadow hit: exit 3"
has "$out" "signals E (shadow, action none): rounds 1 and 2 found 10 real" "  naming the rule, the mode and the action"
out=$(CLAUDE_CODE_SESSION_ID=sun br suspect "$W6" --found 0); has "$out" "no early signal: round 2 of the count" "  and none where none fires"
# bad input, each exit 2 with nothing moved
printf 'a.py:1 - it looks fine\n' > "$T/sus-novd"; W6=$(nwt sus-bad)
bad() { local a rc; a=$(snap "$W6"); out=$(sus sub "$W6" "${@:3}"); rc=$?; check "$rc [$out] $([ "$a" = "$(snap "$W6")" ] && echo unmoved || moved)" "2 [] unmoved" "$1: exit 2"
  has "$(cat "$T/sus.err")" "$2" "  saying so"; }
bad "both inputs" "never both" --found 0 --verdicts "$(vf 1)"
bad "neither input" "needs --verdicts"
bad "a count above 0" "the verifier's word" --found 3
bad "a negative count" "0 or more" --found -1
bad "a report with no verdict" "no \`verdict:\` line" --verdicts "$T/sus-novd"
bad "a missing report" "does not read" --verdicts "$T/no-such-file"
a=$(snap "$W6"); out=$(env -u CLAUDE_CODE_SESSION_ID python3 "$B/build-review" suspect "$W6" --found 0 2>&1); check "$? $([ "$a" = "$(snap "$W6")" ] && echo unmoved)" "2 unmoved" "no session id: exit 2, as round"
has "$out" "no CLAUDE_CODE_SESSION_ID" "  saying so"
SLR="$T/repo/.git/$(rref "$W6")"; mkdir -p "$(dirname "$SLR")"; printf 'torn\n' > "$SLR"
bad "a round ref file git cannot read" "the round ref does not read" --found 0
# the landing's own read of the stop, which fetches nothing: ref_stop as the handover and covers call it
stop_read() { python3 - "$B/build-review" "$W6" "${1:-}" <<'PYSTOP'
import importlib.machinery, sys
m = importlib.machinery.SourceFileLoader("br_stop", sys.argv[1]).load_module()
if sys.argv[3]:   # git answers no path for the ref
    real = m.git
    m.git = lambda wt, *a: None if "--git-path" in a else real(wt, *a)
armed, why = m.ref_stop(sys.argv[2], m.git(sys.argv[2], "rev-parse", "--abbrev-ref", "HEAD"), sync=False)
print(armed, (why or "").split(":")[0])
PYSTOP
}
check "$(stop_read)" "None the round ref does not read" "  nor the landing, for the stop it holds"
if [ "$(id -u)" != 0 ]; then chmod 000 "$SLR"; bad "a round ref file this user may not open" "the round ref does not read" --found 0
  check "$(stop_read)" "None the round ref does not read" "  nor the landing"; fi
rm -f "$SLR"; check "$(stop_read)" "0 " "no round ref: the landing reads no stop"
check "$(stop_read nopath)" "None the round ref does not read" "  and refuses where git names no file for it"
WSY=$W6; W6="$T/wt-sus-word"; git -C "$T/repo" worktree add -q -b claude/t/synchronize-x "$W6" main
SLW="$T/repo/.git/$(rref "$W6")"; mkdir -p "$(dirname "$SLW")"; printf 'torn\n' > "$SLW"
bad "a torn round ref on a branch named synchronize" "the round ref does not read" --found 0
check "$(grep -c 'joins them' "$T/sus.err")" "0" "  and hit, which would not mend it, is not named"
rm -f "$SLW"; W6=$WSY
git -C "$W6" update-ref "$(rref "$W6")" "$(git -C "$W6" mktree </dev/null)"
bad "a round ref that holds no commit" "holds no commit" --found 0
# origin's ref is read, never fetched
SUO="$T/sus-origin.git"; git init -q --bare "$SUO"; git -C "$T/repo" remote add origin "$SUO"
W6=$(nwt sus-orig); pvw sur "$W6" "$(vf 5)" none "origin holds no round yet" "$SUO"
SR=$(rref "$W6"); check "$(git -C "$SUO" rev-parse "$SR")" "$(git -C "$W6" rev-parse "$SR")" "  the round reached origin"
s1=$(git -C "$W6" rev-parse "$SR"); git -C "$W6" update-ref -d "$SR"
pvw sur2 "$W6" "$(vf 4)" E@2 "origin's round, its commit here but not the ref, is counted" "$SUO"
git -C "$W6" update-ref "$SR" "$(printf 'Review round 2\n\nBuild-review: round 2 found=1 fixed=1 left=0 check=green added=0 source=build session=y tip=-\n' | git -C "$W6" commit-tree "$(git -C "$W6" mktree </dev/null)" -p "$s1")"
bad "this host's rounds and origin's diverged" "diverged" --found 0
git -C "$W6" update-ref "$SR" "$s1"
# a round another clone pushed: the commit is not in this clone
git clone -q "$SUO" "$T/sus-clone" 2>/dev/null; git -C "$T/sus-clone" fetch -q origin "$SR"
sha=$(printf 'Review round 3\n\nBuild-review: round 3 found=1 fixed=1 left=0 check=green added=0 source=build session=z tip=-\n' | git -C "$T/sus-clone" commit-tree "$(git -C "$T/sus-clone" mktree </dev/null)" -p FETCH_HEAD)
git -C "$T/sus-clone" push -q origin "$sha:$SR"
bad "a round of origin's this host lacks" "not readable here" --found 0
has "$(cat "$T/sus.err")" "(build-review hit $W6 joins them)" "  and what brings it here"
git -C "$T/repo" remote set-url origin "$T/no-such-origin.git"
W6=$(nwt sus-away); check "$(sus sua "$W6" --found 0 | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["early_diverge"], d["count_unread"], d["mode"])')" "None True shadow" "origin out of reach and no signal: --json still says the count is unread"
pvw sua "$W6" "$(vf 7)" E1@1 "origin out of reach: this host's count, marked as the round marks it"
has "$(cat "$T/sus.err")" "the count may be short" "  saying so"
git -C "$T/repo" remote remove origin
if [ -n "$SGL" ]; then export REVIEW_GATE_LOG="$SGL"; else unset REVIEW_GATE_LOG; fi

echo "== early-redesign S7: an accepted redesign is counted once, and the code after it is sized"
check "$(for k in max bloat-ratio bloat-lines; do br limit "early-redesign-$k"; done | tr '\n' ' ')" "2 1.25 100 " "the limits' defaults"
ERM="$(cfg_own wharf-runs/early-redesign-max)"; printf '3\n' > "$ERM"
has "$(br limit early-redesign-max)" "is no whole number from 0 to 2 — the default, 2" "  a budget above two is the default, said on stderr"; rm -f "$ERM"
cat > "$T/redo.py" <<'PYREDO'
import contextlib, importlib.machinery, importlib.util, io, json, os, subprocess, sys
def load(p):
    ld = importlib.machinery.SourceFileLoader("br_redo", p)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_file_location("br_redo", p, loader=ld))
    ld.exec_module(mod)
    return mod
m = load(sys.argv[1]); T, MAXKEY = sys.argv[2], sys.argv[3]
bad = []
def ck(name, got, want):
    if got != want:
        bad.append("%s: got %r, wanted %r" % (name, got, want))
def g(d, *a, inp=None):
    r = subprocess.run(["git", "-C", d, *a], capture_output=True, text=True, input=inp)
    if r.returncode:
        sys.exit("git %s: %s" % (" ".join(a), r.stderr))
    return r.stdout.strip()

# --- the bloat reader and the counts, on trailers alone
def tr(kind, **kv): return dict({"kind": kind, "sha": "%040x" % len(kv), "found": 1}, **kv)
def redo(n=100): return tr("redesign-auto", pre_added=n)
REAL = m.diverge_limit
def bloat(ts, added, found=1, mode="shadow", ratio=1.25, lines=100):
    m.diverge_limit = lambda k: {"wharf-runs/early-redesign-bloat-ratio": ratio, "wharf-runs/early-redesign-bloat-lines": lines}[k]
    got = m.judge_bloat(ts, [{"found": 9, "added": 1}, {"found": found, "added": added}], "here", mode)
    m.diverge_limit = REAL
    return got["ceiling"] if got else None
for name, want, a, k in (
        ("the lines rule, at the ceiling", None, ([redo()], 200), {}), ("the lines rule, one over", 200, ([redo()], 201), {}),
        ("the ratio rule, at the ceiling", None, ([redo(1000)], 1250), {}), ("the ratio rule, one over", 1250, ([redo(1000)], 1251), {}),
        ("a pilot of 0 lines, at", None, ([redo(0)], 100), {}), ("a pilot of 0 lines, over", 100, ([redo(0)], 101), {}),
        ("a pilot of no size", None, ([redo("-")], 9999), {}), ("no pilot size, a round before it", None, ([tr("round", added=5), redo("-")], 9999), {}),
        ("no lines read", None, ([redo()], None), {}), ("nothing found", None, ([redo()], 9999, 0), {}),
        ("the mode off", None, ([redo()], 9999), {"mode": "off"}), ("no redesign", None, ([tr("round")], 9999), {}),
        ("an unread count", None, (None, 9999), {}), ("ratio 0", 200, ([redo()], 201), {"ratio": 0}),
        ("lines 0", 125, ([redo()], 126), {"lines": 0}), ("both 0", None, ([redo()], 9999), {"ratio": 0, "lines": 0}),
        ("a float ceiling, at", None, ([redo()], 115), {"ratio": 1.15, "lines": 0}),
        ("across a continue", 200, ([redo(), tr("continue")], 201), {}), ("the step ended", None, ([redo(), tr("clean")], 9999), {}),
        ("a copy kept as evidence", None, ([tr("replayed", pre_added=1)], 9999), {}),
        ("the newest of two", None, ([redo(0), redo(5000)], 5100), {})):
    ck("bloat: " + name, bloat(*a, **k), want)
for end in ("clean", "land", "split"):
    ck("the budget is the step's: " + end, len(m.redesigns([redo(), tr(end), redo()])), 1)
ck("the budget runs on past a continue", len(m.redesigns([redo(), tr("continue"), redo()])), 2)
ts = [tr("round"), tr("park"), redo(), tr("round")]
ck("park's budget counts on", m.park_start(ts), 0)
ck("the redesign answers no hit", m.answered_at([dict(tr("round", armed="A"), sha="h"), redo()], "h"), None)
m.owners_trip = lambda *a: None
m.diverge_limit = lambda k: m.DIVERGE[k][0]   # the shipped road, whatever this suite's config holds
ts = [tr("round", armed="A"), tr("continue", by="rule", cap="2", window="9/2"), tr("round"), redo()]
ck("a trip after it is the step's second", m.trip_road(".", "b", ts, [("A", "w")], {"found": 5, "check": "green"}, {}, False)[:3:2], ("split", 2))
m.diverge_limit = REAL

# --- the publisher: a repo, a bare origin and a second clone
O, R, C = (os.path.join(T, "redo-" + x) for x in ("origin.git", "repo", "clone"))
subprocess.run(["git", "init", "-q", "--bare", "-b", "main", O], check=True)
subprocess.run(["git", "init", "-q", "-b", "main", R], check=True)
g(R, "commit", "-q", "--allow-empty", "-m", "init"); g(R, "remote", "add", "origin", O)
g(R, "push", "-q", "origin", "main"); subprocess.run(["git", "clone", "-q", O, C], check=True)
TREE = g(C, "mktree", inp="")
def commit(d, parent, line, *more):   # one round-ref commit, moved onto no ref
    return g(d, "commit-tree", TREE, *(["-p", parent] if parent else []), "-F", "-", inp="\n".join(["s", "", "Build-review: " + line, *more]) + "\n")
ROUND = "round 1 found=%d fixed=0 left=0 check=green added=10 source=build session=x tip=-"
class Case:
    def __init__(self, topic, rounds=2, code=30):
        self.b = "claude/laptop/2026-11-03-redo-" + topic; self.ref = "refs/build-review/" + self.b
        self.wt = os.path.join(T, "wt-redo-" + topic); g(R, "worktree", "add", "-q", "-b", self.b, self.wt, "main")
        with open(os.path.join(self.wt, "code.py"), "w") as fh:
            fh.write("x = 1\n" * code)
        g(self.wt, "add", "code.py"); g(self.wt, "commit", "-q", "-m", "pilot"); self.pre = g(self.wt, "rev-parse", "HEAD")
        g(R, "mktree", inp=""); tip = ""
        for _ in range(rounds):
            tip = commit(R, tip, ROUND % 5)
        if tip:
            g(R, "update-ref", self.ref, tip); g(R, "push", "-q", "origin", self.ref)
        self.path = m.where(self.wt)[0]; self.tip = tip
        m.save(self.path, {"branch": self.b, "session": "s", "phase": "build", "rounds": [{"found": 5}] * rounds})
    def pub(self, expect=None, pre=None, session="s"):
        err = io.StringIO()   # _SYNCED stays: a call made again in one process reads origin afresh by itself
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(err):
            rc = m.publish_redesign(self.wt, self.b, session, self.pre if pre is None else pre, self.tip if expect is None else expect)
        self.err = err.getvalue(); return rc
    def rec(self, **kw):
        d = m.load(self.path); d.update(kw); m.save(self.path, d); return d
    here = property(lambda s: m.ref_tip(s.wt, s.ref))
    there = property(lambda s: g(O, "for-each-ref", "--format=%(objectname)", s.ref))
    grants = property(lambda s: m.load(s.path).get("grants", 0))
    def untouched(self, name, rc, want, words):
        ck(name, (rc, self.here, self.there, self.grants), (want, self.tip, self.tip, 0))
        if words not in self.err:
            bad.append("%s: %r not in %r" % (name, words, self.err))
    def far(self, line):   # another host's commit, on origin alone
        g(C, "fetch", "-q", "origin", self.ref) if self.there else None
        sha = commit(C, self.there, line); g(C, "push", "-q", "origin", "%s:%s" % (sha, self.ref)); return sha
    def sync(self):
        m._SYNCED.clear()
        with contextlib.redirect_stderr(io.StringIO()) as err:
            ck("sync", m.sync_ref(self.wt, self.b)[1], None)
        self.err = err.getvalue(); return m.trailers(self.wt, self.here)
@contextlib.contextmanager
def patched(**kw):
    old = {k: getattr(m, k) for k in kw}
    for k, v in kw.items():
        setattr(m, k, v)
    try:
        yield old
    finally:
        for k, v in old.items():
            setattr(m, k, v)
@contextlib.contextmanager
def budget(n):
    with open(MAXKEY, "w") as fh:
        fh.write("%s\n" % n)
    try:
        yield
    finally:
        os.unlink(MAXKEY)

c = Case("good"); ck("published", c.pub(), 0); t = m.trailers(c.wt, c.here)[-1]; d = m.load(c.path)
ck("  here and on origin, on the judged tip", (c.here == c.there, g(R, "rev-parse", c.here + "^")), (True, c.tip))
ck("  its trailer", (t["kind"], t["session"], t["pre"], t["pre_added"]), ("redesign-auto", "s", c.pre, 30))
ck("  one cap more, from here on", (d["grants"], d["since_round"], d["redesigns"]), (1, 2, [c.here]))
rounds, since, why, step_n, _ = m.count_rounds(c.wt, {}, c.b, c.here, None)
ck("  the count restarts, the step's numbers run on", (rounds, since[:20], why, step_n), ([], "the early redesign a", None, 3))
ck("the same call again: no second grant", (c.pub(), c.grants, len(m.redesigns(c.sync()))), (0, 1, 1))
was = c.here; ck("a second one: the budget is spent", (c.pub(expect=was), c.here, c.there, c.grants), (2, was, was, 1))
ck("  saying so", "spent (1 of 1" in c.err, True)
g(R, "update-ref", c.ref, commit(R, was, "continue session=s")); c.sync(); was = c.here
ck("  and past a continue", (c.pub(expect=was), c.grants), (2, 1))
with budget(2):
    ck("a budget of two is a second look, never a second redesign", (c.pub(expect=was), c.grants, len(m.redesigns(c.sync()))), (2, 1, 1))
    ck("  the first call again grants nothing more", (c.pub(), c.grants), (0, 1))
g(R, "update-ref", c.ref, commit(R, c.here, "clean session=s")); c.sync()
ck("after a clean end the next step has its own", (c.pub(expect=c.here), c.grants), (0, 2))
c = Case("granted"); rc = c.pub(); c.far("clean session=y")
ck("a granted call again once another host ended the step: done already", (rc, c.pub(), "recorded already" in c.err, c.grants), (0, 0, True, 1))
c = Case("detached"); g(c.wt, "checkout", "-q", "--detach", "main"); ck("HEAD off the branch, which holds the pilot: published", (c.pub(), c.grants), (0, 1))
c = Case("none", rounds=0, code=0); ck("on no round yet, a pilot of no line", (c.pub(), m.trailers(c.wt, c.here)[0]["pre_added"]), (0, 0))
c = Case("nosize")
with patched(code_added=lambda *a: None):
    ck("a pilot whose size does not read", (c.pub(), m.trailers(c.wt, c.here)[-1]["pre_added"]), (0, "-"))
c = Case("budget0")
with budget(0):
    c.untouched("a budget of none", c.pub(), 2, "spent (0 of 0")

# --- refused, nothing moved
c = Case("refuse")
c.untouched("another session's loop", c.pub(session="t"), 2, "no open build loop"); c.untouched("no session", c.pub(session=""), 2, "no open build loop")
c.rec(ended=1); c.untouched("an ended loop", c.pub(), 2, "no open build loop"); c.rec(ended=None, review="landing")
c.untouched("a landing's review", c.pub(), 2, "a landing's review"); c.rec(review=None, branch="claude/x")
c.untouched("another branch's loop", c.pub(), 2, "no open build loop"); c.rec(branch=c.b)
c.untouched("a head main holds", c.pub(pre=g(R, "rev-parse", "main")), 2, "no commit of this branch's own")
c.untouched("a head that is no commit", c.pub(pre="nope"), 2, "nope is no commit"); c.untouched("no head", c.pub(pre=""), 2, "no head is no commit")
c.untouched("another branch's head", c.pub(pre=commit(R, "", "x")), 2, "no commit of this branch")
c.untouched("a tip that is not the judged one", c.pub(expect=g(R, "rev-parse", c.tip + "^")), 2, "moved since it was judged (%s, now %s)" % (g(R, "rev-parse", c.tip + "^")[:9], c.tip[:9]))
g(R, "remote", "set-url", "origin", O + ".gone"); rc = c.pub(); g(R, "remote", "set-url", "origin", O)
c.untouched("origin out of reach: held, it may hold an earlier call's", rc, 4, "does not read")
g(R, "remote", "rename", "origin", "elsewhere"); rc = c.pub(); g(R, "remote", "rename", "elsewhere", "origin")
c.untouched("no origin", rc, 2, "no origin to be published on")
c.rec(branch="topic"); mine, c.b = c.b, "topic"; rc = c.pub(); c.b = mine; c.rec(branch=mine)
c.untouched("a branch outside claude/", rc, 2, "no origin to be published on")
sha = c.far(ROUND % 3); ck("a round another host pushed", (c.pub(), c.here, c.grants, "moved since" in c.err), (2, sha, 0, True))
c = Case("hit"); c.far(ROUND % 6 + " armed=A road=ask"); c.sync(); c.tip = c.here
c.untouched("an open armed hit", c.pub(), 2, "an armed hit stands")
c = Case("local"); real = m.trailer_commit
def late(*a, **k):
    m.trailer_commit = real; m.append(c.wt, c.b, "s", ROUND % 6 + " armed=A road=ask", push=False); return real(*a, **k)
with patched(trailer_commit=late):
    ck("a hit written here once the tip was judged: held till origin has it", (c.pub(), c.grants, m.trailers(c.wt, c.here)[-1].get("armed"), c.there), (4, 0, "A", c.tip))
ck("  then refused", (c.pub(), c.grants, c.here == c.there), (2, 0, True))

# --- races and lost answers around the push. pushing(FN): FN(send) stands in for the push of the redesign alone
NET = m.net
def pushing(fn):
    return patched(net=lambda wt, *a: fn(lambda: NET(wt, *a)) if a[0] == "push" and not a[-1].startswith("refs/") else NET(wt, *a))
HIT = ROUND % 6 + " armed=A road=ask"
for name, line, live in (("another host's redesign", "redesign-auto session=y pre=- pre_added=7", 1), ("another host's armed round", HIT, 0)):
    c = Case("race%d" % live); won = []
    with pushing(lambda send: (won.append(c.far(line)), send())[1]):
        rc = c.pub()
    ck("%s first: refused, no grant" % name, (rc, c.here, c.there, c.grants), (2, c.tip, won[0], 0))
    ts = c.sync(); ck("  and origin's stands", (len(m.redesigns(ts)), bool(m.armed_round(ts))), (live, not live))
c = Case("over")
with pushing(lambda send: (send(), c.far(HIT))[0]):
    rc = c.pub()
ts = m.trailers(c.wt, c.here); ck("a hit another host wrote over it: granted, and the hit stands here", (rc, c.grants, c.here == c.there, bool(m.armed_round(ts))), (0, 1, True, True))
c = Case("beside")
with pushing(lambda send: (m.append(c.wt, c.b, "s", HIT, push=False), send())[1]):
    rc = c.pub()
ts = m.trailers(c.wt, c.here); ck("a hit written here during the push is joined after it", (rc, c.grants, c.here == c.there, [t["kind"] for t in ts][-2:], bool(m.armed_round(ts))),
                                  (0, 1, True, ["redesign-auto", "round"], True))
c = Case("outdone")
with pushing(lambda send: (send(), c.far("clean session=y"))[0]):
    rc = c.pub()
ck("a step another host ended over it: refused, naming the commit that stands", (rc, c.grants, "origin took it at" in c.err, "step ended over it" in c.err), (2, 0, True, True))
c = Case("outdone-late"); PC = m.push_commit
def late_end(*a):
    got = PC(*a); c.far("clean session=y"); return got
with pushing(lambda send: (send(), c.far("dispatched session=y"))[0]), patched(push_commit=late_end):
    rc = c.pub()
ts = m.trailers(c.wt, c.here); ck("  and one ended after origin was read back", (rc, c.grants, [t["kind"] for t in ts][-3:], "step ended over it" in c.err),
                                  (2, 0, ["redesign-auto", "dispatched", "clean"], True))
c = Case("cut"); CUT = "To x\n ! [remote failure] a -> b (remote failed to report status)\nerror: failed to push some refs to 'x'"
with pushing(lambda send: (1, CUT)):
    c.untouched("a push cut before origin's report: held, it may still land", c.pub(), 4, "not read to hold it")
c = Case("blink"); TR = m.trailers; seen = []
def blink(wt, tip):   # the first read of origin's newer tip fails
    if seen and tip == seen[0]:
        seen[0] = ""; return None
    return TR(wt, tip)
with pushing(lambda send: (send(), seen.append(c.far("dispatched session=y")))[0]), patched(trailers=blink):
    rc = c.pub()
ck("origin's tip over it does not read once: held", (rc, c.here, c.grants, "does not read" in c.err), (4, c.tip, 0, True))
ck("  and the same call settles it", (c.pub(), c.grants), (0, 1))
c = Case("lost")
with patched(origin_holds=lambda *a: None):
    ck("origin took it and does not answer: held, no restart here", (c.pub(), c.here, c.grants), (4, c.tip, 0))
sent = c.there; g(R, "remote", "set-url", "origin", O + ".gone"); rc = c.pub(); g(R, "remote", "set-url", "origin", O)
ck("  again with origin out of reach: held still", (sent != c.tip, rc, c.here, c.grants), (True, 4, c.tip, 0))
other = commit(R, g(R, "rev-parse", "main"), "x"); g(c.wt, "merge", "-q", "-s", "ours", "--no-edit", "--allow-unrelated-histories", other)
ck("  another head is another call", (c.pub(pre=other), c.grants), (2, 0)); ck("  the same call settles it on that one commit", (c.pub(), c.here, c.there, c.grants), (0, sent, sent, 1))
for kind, line, since in (("note", "dispatched session=y", 3), ("round", ROUND % 1, 2)):
    c = Case("lost-" + kind)
    with patched(origin_holds=lambda *a: None):
        c.pub()
    own = c.there; sha = c.far(line); c.rec(rounds=[{"found": 5}] * 2 + [{"found": 1, "trailer": sha if kind == "round" else "none"}])
    ck("a held one with a %s written over it is granted" % kind, (c.pub(), c.here, c.grants, m.load(c.path)["since_round"], m.load(c.path)["redesigns"]), (0, sha, 1, since, [own]))
c = Case("lost-old")
with patched(origin_holds=lambda *a: None):
    c.pub()
sha = m.append(c.wt, c.b, "s", ROUND % 1, push=False)[0]; c.rec(rounds=[{"found": 5}] * 2 + [{"found": 1, "trailer": sha}])
ck("a round of the code given up, written while held, takes nothing from the cap", (c.pub(), c.grants, m.load(c.path)["since_round"], [t["kind"] for t in m.trailers(c.wt, c.here)][-2:]), (0, 1, 3, ["redesign-auto", "replayed"]))
c = Case("reset"); main = g(R, "rev-parse", "main")
with patched(origin_holds=lambda *a: None):
    c.pub()
g(c.wt, "reset", "-q", "--hard", main)
ck("a held one is settled though the branch dropped the pilot", (c.pub(), c.here == c.there, c.grants), (0, True, 1))
ck("  and a new one from that pilot is refused", (c.pub(expect=c.here), "no commit of this branch's own" in c.err, c.grants), (2, True, 1))
c = Case("nofetch"); pushed = []
def overs(wt, *a):
    if a[0] == "fetch" and pushed:
        return 1, "timed out after 30s"
    out = NET(wt, *a)
    if a[0] == "push" and not a[-1].startswith("refs/"):
        pushed.append(c.far(ROUND % 2))
    return out
with patched(net=overs):
    ck("a round over it whose fetch fails: held", (c.pub(), c.here, c.grants), (4, c.tip, 0))
ck("  the same call settles it", (c.pub(), c.here == c.there, c.grants), (0, True, 1))
c = Case("unread"); sha = c.far(ROUND % 3)
with patched(origin_holds=lambda *a: None):
    ck("the ref moved and origin does not say where: held", (c.pub(), c.grants), (4, 0))
c = Case("was")
with patched(save=lambda *a: (_ for _ in ()).throw(OSError("full"))):
    c.pub()
sha = m.append(c.wt, c.b, "s", ROUND % 1, push=False)[0]; c.rec(rounds=[{"found": 5}] * 2 + [{"found": 1, "trailer": sha}]); c.far("dispatched session=y")
ck("a round of the new count is found by its copy", (c.pub(), c.grants, m.load(c.path)["since_round"]), (0, 1, 2))
c = Case("ahead"); m.append(c.wt, c.b, "s", ROUND % 4, push=False); tip = c.here
with pushing(lambda send: (1, "timed out after 30s")), patched(push_ref=lambda *a, **k: "timed out"):
    ck("no answer, this host ahead of origin: held too", (c.pub(expect=tip), c.here, c.grants), (4, tip, 0))
c = Case("arrives"); late = []
def keep(wt, *a):
    if a[0] == "push" and not a[-1].startswith("refs/"):
        late.append(a[-1]); return 1, "timed out after 30s"
    return NET(wt, *a)
with patched(net=keep):
    c.pub()
with pushing(lambda send: (NET(c.wt, "push", "-q", "origin", late[0]), send())[1]):
    os.environ["GIT_COMMITTER_DATE"] = "2030-01-01T00:00:00Z"   # else the two are one commit within a second
    rc = c.pub(); del os.environ["GIT_COMMITTER_DATE"]
    ck("an earlier call's commit that arrives during this one is this call's", (rc, c.here, c.grants), (0, late[0].split(":")[0], 1))
for arrives in (True, False):
    c = Case("under%d" % arrives); late.clear()
    with patched(net=keep):
        c.pub()
    m.append(c.wt, c.b, "s", ROUND % 1, push=False); tip = c.here
    with patched(push_ref=lambda *a, **k: "timed out"):
        ck("a round here over a call nobody answered: held while origin may still take it", (c.pub(), c.here, c.there, c.grants), (4, tip, c.tip, 0))
    if arrives:
        NET(c.wt, "push", "-q", "origin", late[0])
    ck("  then settled as origin has it", (c.pub(), c.here == c.there, c.grants, len(m.redesigns(m.trailers(c.wt, c.here)))), (0, True, 1, 1) if arrives else (2, True, 0, 0))
c = Case("emptyref", rounds=0); late.clear()
with patched(net=keep):
    c.pub()
m.append(c.wt, c.b, "s", ROUND % 1, push=False)
with patched(push_ref=lambda *a, **k: "timed out"):
    ck("the same with no round ref on origin yet", (c.pub(), c.there, c.grants), (4, "", 0))
NET(c.wt, "push", "-q", "origin", late[0]); ck("  then settled", (c.pub(), c.grants), (0, 1))
c = Case("continued")
with patched(origin_holds=lambda *a: None):
    c.pub()
a, b = c.far(ROUND % 5), c.far(ROUND % 5); c.rec(grants=1, since_round=4, rounds=[{"found": 5}] * 2 + [{"found": 5, "trailer": a}, {"found": 5, "trailer": b}])
ck("a continue recorded meanwhile keeps its rounds", (c.pub(), c.grants, m.load(c.path)["since_round"]), (0, 2, 4))
c = Case("half")
with patched(origin_holds=lambda *a: None):
    c.pub()
nofetch = patched(net=lambda wt, *a: (1, "timed out after 30s") if a[0] == "fetch" else NET(wt, *a))
with nofetch:
    ck("origin holds it, this host's ref cannot take it: held", (c.pub(), c.here, c.grants), (4, c.tip, 0))
ck("  the same call settles it", (c.pub(), c.here == c.there, c.grants), (0, True, 1))
c = Case("unfetched"); tip = c.far(ROUND % 3); m.inspect_ref_tip(c.wt, c.b); g(c.wt, "fetch", "-q", "origin", m.round_ref(c.b))
with patched(net=lambda wt, *a: (1, "timed out after 30s") if a[0] == "fetch" else NET(wt, *a)):
    ck("a tip judged but not fetched here is no round of another's", (c.pub(expect=tip), c.there, c.grants), (4, tip, 0))
c = Case("stepend")
with patched(origin_holds=lambda *a: None):
    c.pub()
c.far("clean session=y"); ck("a step another host ended over a held one owes no cap", (c.pub(), c.pub(), c.grants), (2, 2, 0))
c = Case("theirs"); c.far("redesign-auto session=t pre=%s pre_added=30" % c.pre)
ck("another session's of the same head on the same tip is not this call's", (c.pub(), c.grants), (2, 0))
c = Case("killed")
class Kill(BaseException): pass
def kill(send):
    raise Kill()
try:
    with pushing(kill):
        c.pub()
except Kill:
    c.untouched("a run killed before the push leaves nothing for a sync to publish", (c.sync(), 0)[1], 0, "")
ck("  the same call publishes it", (c.pub(), c.here == c.there, c.grants), (0, True, 1))
c = Case("away")
with pushing(lambda send: (1, "timed out after 30s")):
    c.untouched("a push that never arrived: held", c.pub(), 4, "not read to hold it (timed out after 30s)")
with pushing(lambda send: (0, "")):
    c.untouched("a push that says it went through is read back", c.pub(), 4, "not read to hold")
with pushing(lambda send: (1, " ! [remote rejected] x (hook declined)")):
    c.untouched("a push origin refused", c.pub(), 2, "did not take it")
c = Case("ended")
with pushing(lambda send: (c.rec(ended=1, outcome="held"), send())[1]):
    ck("a loop ended meanwhile stays ended", (c.pub(), c.grants, m.load(c.path)["outcome"]), (4, 0, "held"))
rc = c.pub(); ck("  and the call again is refused, naming what stands", (rc, "though its redesign stands at " + c.here[:9] in c.err, c.grants), (2, True, 0))
c = Case("grew")
with pushing(lambda send: (c.rec(rounds=[{"found": 5}] * 3, loop_full=True), send())[1]):
    ck("what the record gained meanwhile is kept", (c.pub(), c.grants, len(m.load(c.path)["rounds"]), m.load(c.path)["loop_full"]), (0, 1, 3, True))
c = Case("nosave")
def nosave(*a):
    raise OSError("disk full")
with patched(save=nosave):
    ck("a record that does not save: held", (c.pub(), c.grants, c.here == c.there, "did not save (disk full)" in c.err), (4, 0, True, True))
ck("  the same call grants it", (c.pub(), c.grants, len(m.redesigns(c.sync()))), (0, 1, 1))

# --- a diverged host's own redesign, replayed onto origin's tip
AUTO = "redesign-auto session=%s pre=- pre_added=%d"
def diverge(topic, theirs, *ours):
    c = Case(topic); tip = c.tip
    for line in ours:
        tip = commit(R, tip, line)
    g(R, "update-ref", c.ref, tip); c.far(theirs); ts = c.sync()
    ck(topic + ": origin holds the copies", c.here, c.there)
    return [t["kind"] for t in ts][3:], [t["pre_added"] for t in m.redesigns(ts)], c.err, ts
NOTE = "dispatched session=y"
ck("over a note of origin's it restarts the count", diverge("note", NOTE, AUTO % ("s", 8))[:2], (["redesign-auto"], [8]))
for i, line in enumerate((ROUND % 1, "cap session=y source=build found=1", "park session=y", "park-taken item=D1 session=y", AUTO % ("y", 7))):
    kinds, sizes, err, _ = diverge("moved%d" % i, line, AUTO % ("s", 8), ROUND % 2)
    ck("over anything else it is evidence alone, its rounds count: " + line, (kinds, sizes, "count moved on since" in err), (["replayed", "round" if i < 4 else "replayed"], [7] if i == 4 else [], True))
kinds, sizes, err, _ = diverge("excess", NOTE, AUTO % ("s", 8), AUTO % ("s", 9))
ck("so is one past the budget", (kinds, sizes, "spent (1 of 1)" in err), (["redesign-auto", "replayed"], [8], True))
with budget(2):
    ck("  a budget of two takes no second either", diverge("third", NOTE, AUTO % ("s", 8), AUTO % ("s", 9))[:2], (["redesign-auto", "replayed"], [8]))
ck("a step ended here has its own budget", diverge("ended2", NOTE, AUTO % ("s", 8), "clean session=s", AUTO % ("s", 9))[:2], (["redesign-auto", "clean", "redesign-auto"], [9]))
ck("a round here behind origin's redesign reviewed the code given up", diverge("given", AUTO % ("y", 7), ROUND % 9, HIT)[0], ["replayed", "round"])
for end in ("clean session=s", "land session=s"):
    ck("  but a round after the step ended here is the next step's: " + end, diverge("given-" + end[:4], AUTO % ("y", 7), ROUND % 9, end, ROUND % 3)[0], ["replayed", end.split()[0], "round"])
c = Case("landread"); g(R, "update-ref", c.ref, commit(R, c.tip, "round 1 found=0 fixed=0 left=0 check=green source=finish session=s tip=%s review=landing reviewed=%s" % (c.pre, c.pre)))
c.far(AUTO % ("y", 7)); kinds = [t["kind"] for t in c.sync()][3:]; got = m.landing_read(c.wt, c.b, "main")
ck("a landing's read replayed behind origin's redesign still stands", (kinds, (got[0] or {}).get("kind"), got[1]), (["replayed"], "replayed", None))
c = Case("vsplit"); hit = commit(R, c.tip, HIT)
g(R, "update-ref", c.ref, commit(R, hit, "split hit=%s doc=d.md step=S2 from=S1 session=s agent=codex" % hit)); c.far(AUTO % ("y", 7)); ts = c.sync()
ck("a vendor's split judged before origin's redesign is no split", ([t["kind"] for t in ts][3:], len(m.redesigns(ts)), bool(m.armed_round(ts)), "or an early redesign since" in c.err), (["round", "replayed"], 1, True, True))
kinds, sizes, _, ts = diverge("armed", ROUND % 6 + " armed=A road=ask", AUTO % ("s", 8))
ck("behind a hit this host never saw it restarts nothing", (kinds, sizes, bool(m.armed_round(ts))), (["replayed"], [], True))
kinds, sizes, _, ts = diverge("ourhit", AUTO % ("y", 7), ROUND % 6 + " armed=A road=ask")
ck("this host's own hit stands after origin's redesign", (kinds, sizes, bool(m.armed_round(ts))), (["round"], [7], True))
print("\n".join(bad) or "ok")
PYREDO
check "$(python3 "$T/redo.py" "$B/build-review" "$T" "$ERM" 2>&1)" "ok" "the sizes, the budget, the publisher's refusals, races and lost answers, and the replay"
echo "== early-redesign S16: one decision reserved before a judge, its arm and its log line (approach_cases.py)"
check "$(br limit diverge-early-ab-share)" "0.5" "half the steps are treated"
ABS="$(cfg_own wharf-runs/diverge-early-ab-share)"; printf '1.5\n' > "$ABS"
has "$(br limit diverge-early-ab-share)" "is no number from 0 to 1 — the default, 0.5" "  a share above one is the default, said on stderr"
printf '0.25\n' > "$ABS"; check "$(br limit diverge-early-ab-share)" "0.25" "  and one below it is read"; rm -f "$ABS"
cat > "$T/steps.py" <<'PYSTEPS'
"""How a brief's steps read (early-redesign S25): one no reader holds is refused, never lost in silence."""
import importlib.machinery, importlib.util, os, subprocess, sys
sys.dont_write_bytecode = True
BR, wt = sys.argv[1], os.path.join(sys.argv[2], "steps-repo")
loader = importlib.machinery.SourceFileLoader("br_steps", BR)
m = importlib.util.module_from_spec(importlib.util.spec_from_file_location("br_steps", BR, loader=loader)); loader.exec_module(m)
D, bad = "docs/plan.md", []
os.makedirs(os.path.join(wt, "docs"))
with open(os.path.join(wt, D), "w") as f:
    f.write("# Plan\n\n## Action plan\n\n" + "".join("- **S%d — step %d** · status: not started\n" % (n, n) for n in range(1, 7)))
for args in (("init", "-q", "-b", "claude/x/2026-01-01-steps"), ("add", "."), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")):
    subprocess.run(["git", "-C", wt, *args], check=True)
STEPS = "Steps: S2 of docs/plan.md\n"
CALL = "\nFirst `keel step docs/plan.md S4 done --stamp`.\n"
for brief, want in (   # None: refused as unread
        *(("Task: Build %s of docs/plan.md\n" % x, None) for x in (
            "step 1-step 3", "step 1/step 2", "s1-step 3", "S1/step 2", "S1-step 3")),
        ("Task: After S1, S2 of docs/plan.md\n", None), ("Task: After S1, S2 (docs/plan.md)\n", None),
        # a clear Steps line decides, whatever a Task line or a section waits on
        ("Task: After S1, build S2 of docs/plan.md\n" + STEPS, "S2"),
        ("Task: After S1, S3 and S4 land, build S2 of docs/plan.md\n" + STEPS, "S2"),
        ("Task: After S1, S3 land: build S2 of docs/plan.md\n" + STEPS, "S2"),
        ("Task: After S1 of docs/plan.md lands, build S2 of docs/plan.md\n" + STEPS, "S2"),
        *(("## Task\nAfter: %s\n" % x + STEPS, "S2") for x in (
            "S1 and S3 of docs/plan.md land", "S1 of docs/plan.md, whose build landed", "S1 of docs/plan.md\nNot this: S3 of docs/plan.md", "S1 of docs/plan.md\n  and S3 of docs/b.md")),
        # but a step keel's reading takes from the Task line and the Steps line lacks is refused
        *(("Task: %s\n" % x + STEPS, None) for x in ("Once S1 of docs/plan.md lands, build S2 of docs/plan.md", "Fix what S1 of docs/plan.md left open", "Build the sort before S3 of docs/plan.md starts", "fix the S1 findings for S2 of\n  docs/plan.md")),
        *(("Task: Once S1 of docs/plan.md lands, build S2 of docs/plan.md\nSteps: S2 of docs/plan.md%s\n" % x, None) for x in (" (after S1)", ", after S1", ", not S1", "; S1 landed")),
        ("Task: Once S2 of docs/b.md lands, build S2 of docs/plan.md\n" + STEPS, None), ("Task: fix the S1 findings for S2 of\n\ndocs/plan.md\n" + STEPS, None),
        ("Task: Build S2 of docs/plan.md; not S3 of docs/plan.md\n" + STEPS, "S2"), ("Task: Build S2 of ./docs/plan.md\n" + STEPS, "S2"),
        ("- **Task:** Build S2 of docs/plan.md\n- **After:** S1 of docs/plan.md\n" + STEPS, "S2"),
        # with none, any step more than the ones read is refused, a wait and an aside too
        *(("Task: %s, build S2 of docs/plan.md\n" % x, None) for x in ("After S1, S3 and S4 land", "After S1 of docs/plan.md lands")),
        *(("Steps: %sS1 %s\n" % x, None) for x in (("after ", "of docs/plan.md"), ("after ", "and S2 of docs/plan.md"), ("After ", "(docs/plan.md)"))),
        *(("Task: Build S5 of docs/plan.md\nSteps: %s\n" % x + CALL, None) for x in (
            "S5 (S4's stamp is owed)", "S5 (stamp S4 first)", "S5 - S4 still owes its stamp", "S5. S4 still owes its stamp.", "S5 only; S4 landed", "after S4")),
        *(("%s\n%s\n" % (x, y), None) for x in ("## Task", "## Steps", "Task: Build S2 of docs/plan.md\n## Steps") for y in (
            "After: S1 of docs/plan.md, build S3 of docs/plan.md", "After: S1 lands, S3 of docs/plan.md", "Not this: S1 of docs/plan.md")),
        *(("Task: %s\n" % x, None) for x in ("Build S2:docs/plan.md", "finish S2-docs/plan.md", "Build S1 of docs/plan.md and S2,S3:docs/b.md")),
        # a step only a call holds, beside a line keel read another from
        *(("Task: Implement S5 of docs/plan.md%s\n" % x + CALL + "Then `keel step docs/plan.md S5 done --stamp`.\n", None) for x in (" and S4 of docs/plan.md", "\nStep: S4 of docs/plan.md")),
        # a bare Steps line keeps its own, and its doc comes from the Task line or from the call of its own step
        ("Task: Build S5 of docs/plan.md\nSteps: S5, S4\n" + CALL, "S4,S5"), ("Task: Build S5 of docs/plan.md\nSteps: S5\n" + CALL, "S5"),
        ("Task: the desk\nSteps: S4\n" + CALL + "Then `keel step docs/plan.md S5 done --stamp`.\n", "S4")):
    try:
        got = m.step_identity(wt, brief)[0].partition("#")[2]
    except ValueError as ex:
        got = None if "do not read" in str(ex) else str(ex)
    if got != want:
        bad.append("%r: got %r, wanted %r" % (brief, got, want))
print("\n".join(bad) or "ok")
PYSTEPS
check "$(python3 "$T/steps.py" "$B/build-review" "$T" 2>&1)" "ok" "early-redesign S25: a clear Steps line decides, and with none a step in any form not read is refused"
check "$(python3 "$(dirname "$0")/approach_cases.py" "$B/build-review" "$T" 2>&1)" "ok" "who may ask, one winner, a lost answer, both orders with S7's redesign, the arm and the row"
check "$(python3 "$(dirname "$0")/decide_cases.py" "$B/build-review" "$T" 2>&1)" "ok" "S21's approach: every mode, what refuses before the reservation, one judge, one row on every way out, the split's armed round (decide_cases.py)"
# the signal on real rounds: suspect previews it, the round keeps and logs it, nothing else moves
redo_at() { git -C "$1" update-ref "$(rref "$1")" "$(printf 'Review loop: early redesign\n\nBuild-review: redesign-auto session=x pre=- pre_added=%s\n' "$2" | git -C "$1" commit-tree "$(git -C "$1" mktree </dev/null)" -p "$(rref "$1")")"; }
SGL=${REVIEW_GATE_LOG-}; export REVIEW_GATE_LOG="$T/log/rg-redo.jsonl"
W7=$(nwt redo-bloat); grow "$W7" 40; rnd rdo "$W7" 3 >/dev/null; redo_at "$W7" 40
bl() { js "$(rec "$W7")" '[(r["bloat"]["ceiling"], r["bloat"]["growth"], r["bloat"]["action"]) if r.get("bloat") else None for r in d["rounds"]]'; }
grow "$W7" 140; pvw rdo "$W7" "$(vf 5)" none "100 lines over a pilot of 40, 5 found"; check "$(bl)" "[None, None]" "  at the ceiling: no signal"
grow "$W7" 141; pvw rdo "$W7" "$(vf 4)" E@2 "101 lines over"; check "$(bl)" "[None, None, (140, 101, 'none')]" "  one over: the round keeps it"
pvw rdo "$W7" "$(vf 1)" none "past the early rounds"; check "$(bl | grep -o 140 | wc -l | tr -d ' ')" "2" "  it is read at every round"
has "$(CLAUDE_CODE_SESSION_ID=rdo br suspect "$W7" --verdicts "$(vf 1)")" "signals BLOAT (shadow, action none): the code after the early redesign is 141 added line(s), above 140 for a pilot of 40" "  and suspect says it"
check "$(python3 -c 'import json, sys; print([(d["rules"], d["count_round"], d.get("pilot")) for d in map(json.loads, open(sys.argv[1])) if d.get("kind") == "diverge-early" and d.get("session") == "rdo"])' "$BUILD_REVIEW_LOG")" \
  "[(['E'], 2, None), (['BLOAT'], 2, 40), (['BLOAT'], 3, 40)]" "  each signal logs its own line"
printf 'off\n' > "$EM"; pvw rdo "$W7" "$(vf 1)" none "the mode off"; rm -f "$EM"; check "$(bl | grep -o 140 | wc -l | tr -d ' ')" "2" "  is silent"
if [ -n "$SGL" ]; then export REVIEW_GATE_LOG="$SGL"; else unset REVIEW_GATE_LOG; fi

echo "== review-quality S1: finding ledger pairing, parallel merges, --turns, and pre-S1 lines without items"
cat > "$T/rqs1-br.py" <<'PY'
import hashlib, json, os, subprocess, sys, time
from pathlib import Path

br_full, br_bin, rg_bin, repo, tmp = sys.argv[1:6]
tmp = Path(tmp)
logs = tmp / "rqs1-logs"
logs.mkdir(exist_ok=True)
rg_log = logs / "review-gate.jsonl"
br_log = logs / "build-review.jsonl"
base_env = dict(os.environ, REVIEW_GATE_LOG=str(rg_log), BUILD_REVIEW_LOG=str(br_log))

def run_git(cwd, *args):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()

def run_br(sid, *args, ok=True):
    r = subprocess.run([sys.executable, br_full, br_bin, *args],
                       env=dict(base_env, CLAUDE_CODE_SESSION_ID=sid), capture_output=True, text=True)
    if ok:
        assert r.returncode == 0, r.stdout + r.stderr
    return r

def rec_of(wt):
    gd = run_git(wt, "rev-parse", "--absolute-git-dir")
    return json.loads((Path(gd) / "claude/build-review.json").read_text())

# Create worktree with files including dotfile and same-basename files in different folders
wt = tmp / "wt-rq-s1"
branch = "claude/laptop/2026-12-20-rqs1"
run_git(repo, "worktree", "add", "-q", "-b", branch, str(wt), "main")
for rel, body in ((".claude/workflow.json", '{"a": 1}\n' * 20), ("a/util.py", "x = 1\n" * 30),
                  ("b/util.py", "y = 2\n" * 30), ("core.py", "z = 3\n" * 30)):
    p = wt / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body)
run_git(wt, "add", "-A")
run_git(wt, "commit", "-q", "-m", "seed rqs1")
h1 = run_git(wt, "rev-parse", "HEAD")

# 1. Seed a review-gate line with merged pair, reviewer-only, CR-only, unsent S3, dotfile, same-basename files,
#    plus one sent item that will match no verifier block.
merge1_items = [
    {"id": "id-pair000001", "severity": "S2", "sources": ["reviewer", "code-review"], "wrong": True, "sent": True,
     "file": "core.py", "line": 10, "claim_hash": "1111111111111111", "claim": "missing lock around state write",
     "members": [{"file": "core.py", "line": 18, "claim": "concurrent append drops queue entry"}]},
    {"id": "id-dot0000002", "severity": "S1", "sources": ["reviewer"], "wrong": True, "sent": True,
     "file": ".claude/workflow.json", "line": 5, "claim_hash": "2222222222222222", "claim": "autofinish exclude omits hook"},
    {"id": "id-basea00003", "severity": "S2", "sources": ["code-review"], "wrong": False, "sent": True,
     "file": "a/util.py", "line": 15, "claim_hash": "3333333333333333", "claim": "alpha parser drops trailing slash"},
    {"id": "id-baseb00004", "severity": "S2", "sources": ["reviewer"], "wrong": True, "sent": True,
     "file": "b/util.py", "line": 15, "claim_hash": "4444444444444444", "claim": "beta timeout hangs forever"},
    {"id": "id-miss000005", "severity": "S2", "sources": ["code-review"], "wrong": False, "sent": True,
     "file": "core.py", "line": 28, "claim_hash": "5555555555555555", "claim": "unmatched sent claim never echoed"},
    {"id": "id-s300000006", "severity": "S3", "sources": ["reviewer"], "wrong": False, "sent": False,
     "file": "core.py", "line": 2, "claim_hash": "6666666666666666", "claim": "minor docstring typo"},
]
now_iso = time.strftime("%Y-%m-%dT%H:%M:%S%z")
with rg_log.open("a") as fh:
    fh.write(json.dumps({"ts": now_iso, "project": "repo", "branch": branch, "phase": "build", "head": h1,
                         "merge_id": "m1-rqs1-00000001", "items": merge1_items}) + "\n")

# Simulate parallel round 2 merge on H2 written BEFORE round 1 records its verdicts!
(wt / "core.py").write_text("z = 4\n" * 30)
run_git(wt, "commit", "-qam", "fix r1")
h2 = run_git(wt, "rev-parse", "HEAD")
merge2_items = [
    {"id": "id-r200000001", "severity": "S2", "sources": ["code-review"], "wrong": False, "sent": True,
     "file": "core.py", "line": 20, "claim_hash": "7777777777777777", "claim": "round two regression in cleanup"},
]
with rg_log.open("a") as fh:
    fh.write(json.dumps({"ts": now_iso, "project": "repo", "branch": branch, "phase": "build", "head": h2,
                         "merge_id": "m2-rqs1-00000002", "items": merge2_items}) + "\n")

# Verifier for round 1: matches merged pair via C's member wording & line 18, dotfile, a/util.py,
# demotes b/util.py WRONG without evidence to OK-BUT, plus an ambiguous bare util.py block (must NOT match).
v1 = tmp / "rqs1-v1.md"
v1.write_text(
    "core.py:18 — [S2] concurrent append drops queue entry\n"
    "verdict: WRONG\nclass: A\nevidence: traced two writers on core.py:18\nfix: take lock\n\n"
    "./.claude/workflow.json:5 — [S1] autofinish exclude omits hook\n"
    "verdict: WRONG\nclass: A\nevidence: hook path absent from workflow.json\nfix: add path\n\n"
    "a/util.py:17 — [S2] alpha parser drops trailing slash\n"
    "verdict: OK-BUT\nclass: B\nevidence: callers normalize before parse\nfix: none\n\n"
    "b/util.py:15 — [S2] beta timeout hangs forever\n"
    "verdict: WRONG\nclass: B\nevidence: none shown\nfix: none\n\n"
    "util.py:15 — [S2] ambiguous bare filename claim\n"
    "verdict: OK-BUT\nclass: D\nevidence: unrelated\nfix: none\n"
)
run_br("rqs1-s1", "round", str(wt), "--verdicts", str(v1), "--fixed", "2", "--check", "green",
       "--reviewers", "reviewer-high,code-reviewer")
d = rec_of(wt)
r1 = d["rounds"][0]
assert r1["merge_id"] == "m1-rqs1-00000001", "parallel merge2 must not steal round 1: %r" % (r1.get("merge_id"),)
assert r1["readers"] == [
    {"role": "reviewer", "cli": "claude", "model": "opus", "effort": "high"},
    {"role": "code-review", "cli": "claude", "model": "opus", "effort": None},
], r1.get("readers")
by_id = {row["id"]: row for row in r1["ledger"]}
assert all("claim" not in row and "members" not in row for row in r1["ledger"]), r1["ledger"]
# Merged pair matched via C's member wording/line: carries both sources
assert by_id["id-pair000001"]["matched"] is True and by_id["id-pair000001"]["verdict"] == "WRONG"
assert by_id["id-pair000001"]["class"] == "A" and by_id["id-pair000001"]["line"] == 18
assert [s["role"] for s in by_id["id-pair000001"]["sources"]] == ["reviewer", "code-review"]
assert by_id["id-pair000001"]["sources"][0]["effort"] == "high"
# Dotfile keeps its leading dot
assert by_id["id-dot0000002"]["file"] == ".claude/workflow.json" and by_id["id-dot0000002"]["severity"] == "S1"
assert by_id["id-dot0000002"]["matched"] is True and by_id["id-dot0000002"]["verdict"] == "WRONG"
# a/util.py matched within 6 lines; b/util.py evidence-less WRONG demoted to OK-BUT
assert by_id["id-basea00003"]["matched"] is True and by_id["id-basea00003"]["verdict"] == "OK-BUT"
assert by_id["id-basea00003"]["sources"] == [{"role": "code-review", "cli": "claude", "model": "opus", "effort": None}]
assert by_id["id-baseb00004"]["matched"] is True and by_id["id-baseb00004"]["verdict"] == "OK-BUT"
# Unmatched sent item and unsent S3 preserved distinctly
assert by_id["id-miss000005"]["sent"] is True and by_id["id-miss000005"]["matched"] is False and by_id["id-miss000005"]["verdict"] is None
assert by_id["id-s300000006"]["sent"] is False and by_id["id-s300000006"]["matched"] is False and by_id["id-s300000006"]["verdict"] is None
# Unmatched ambiguous bare util.py block recorded with empty sources and deterministic id
extra = [row for row in r1["ledger"] if row["raised_severity"] is None]
assert len(extra) == 1 and extra[0]["sources"] == [] and extra[0]["matched"] is False and extra[0]["verdict"] == "OK-BUT", extra

# Round 2 records with --turns (vendor lowered effort xhigh -> high): consumes merge2, never merge1!
turns_f = tmp / "rqs1-turns.json"
turns_data = [
    {"role": "reviewer", "cli": "antigravity", "model": "gemini-4-argon-high",
     "efforts": {"planned": "xhigh", "run": "high"}, "seconds": 12.3, "tokens": {"input_tokens": 900, "output_tokens": 120}},
    {"role": "code-review", "cli": "antigravity", "model": "gemini-4-argon-high",
     "efforts": {"planned": "xhigh", "run": "high"}, "seconds": 9.7, "tokens": {"input_tokens": 800, "output_tokens": 110}},
    {"role": "verifier", "cli": "antigravity", "model": "gemini-4-argon-high",
     "efforts": {"planned": "high", "run": "high"}, "seconds": 4.2, "tokens": {"input_tokens": 400, "output_tokens": 80}},
]
turns_f.write_text(json.dumps(turns_data))
v2 = tmp / "rqs1-v2.md"
v2.write_text("core.py:20 — [S2] round two regression in cleanup\nverdict: OK-BUT\nclass: B\nevidence: safe\nfix: none\n")
run_br("rqs1-s1", "round", str(wt), "--verdicts", str(v2), "--fixed", "0", "--check", "green",
       "--reviewers", "antigravity", "--turns", str(turns_f))
r2 = rec_of(wt)["rounds"][1]
assert r2["merge_id"] == "m2-rqs1-00000002", r2.get("merge_id")
assert r2["turns"] == turns_data, r2.get("turns")
assert len(r2["ledger"]) == 1 and r2["ledger"][0]["id"] == "id-r200000001"
assert r2["ledger"][0]["sources"] == [{"role": "code-review", "cli": "antigravity", "model": "gemini-4-argon-high", "effort": "high"}]
assert r2["readers"] == [
    {"role": "reviewer", "cli": "antigravity", "model": "gemini-4-argon-high", "effort": "high"},
    {"role": "code-review", "cli": "antigravity", "model": "gemini-4-argon-high", "effort": "high"},
]

# Bad --turns exits 2 before touching the record
bad_t = tmp / "rqs1-bad-turns.json"
bad_t.write_text('{"not": "a list"}')
r_bad = run_br("rqs1-s1", "round", str(wt), "--found", "0", "--fixed", "0", "--check", "green",
               "--turns", str(bad_t), ok=False)
assert r_bad.returncode == 2 and "not a JSON list" in r_bad.stderr, r_bad.stderr

# 2. Ambiguous tied items on same file stay unmatched (never guessed by order), and an unmatched
#    verifier block with the exact same (head, file, line, claim_hash) gets a distinct id from real merge ids.
wt2 = tmp / "wt-rq-s1-tie"
b2 = "claude/laptop/2026-12-20-rqs1-tie"
run_git(repo, "worktree", "add", "-q", "-b", b2, str(wt2), "main")
(wt2 / "t.py").write_text("x = 1\n" * 20)
run_git(wt2, "add", "-A")
run_git(wt2, "commit", "-q", "-m", "tie")
ht = run_git(wt2, "rev-parse", "HEAD")
dup_hash = hashlib.sha256(b"duplicate wording").hexdigest()[:16]
tie_id1 = hashlib.sha256(("%s\0t.py\010\0%s" % (ht, dup_hash)).encode()).hexdigest()[:12]
tie_id2 = hashlib.sha256(("%s\0t.py\010\0%s\02" % (ht, dup_hash)).encode()).hexdigest()[:12]
with rg_log.open("a") as fh:
    fh.write(json.dumps({"ts": now_iso, "project": "repo", "branch": b2, "phase": "build", "head": ht,
                         "merge_id": "m-tie-0000000001", "items": [
                             {"id": tie_id1, "severity": "S2", "sources": ["reviewer"], "wrong": True, "sent": True,
                              "file": "t.py", "line": 10, "claim_hash": dup_hash, "claim": "duplicate wording"},
                             {"id": tie_id2, "severity": "S2", "sources": ["code-review"], "wrong": False, "sent": True,
                              "file": "t.py", "line": 10, "claim_hash": dup_hash, "claim": "duplicate wording"},
                         ]}) + "\n")
vt = tmp / "rqs1-vtie.md"
vt.write_text("t.py:10 — [S2] duplicate wording\nverdict: WRONG\nclass: A\nevidence: fails\nfix: fix\n")
run_br("rqs1-s2", "round", str(wt2), "--verdicts", str(vt), "--fixed", "1", "--check", "green",
       "--reviewers", "reviewer,code-reviewer")
rt = rec_of(wt2)["rounds"][0]
assert len(rt["ledger"]) == 3 and all(row["matched"] is False for row in rt["ledger"]), rt["ledger"]
assert len({row["id"] for row in rt["ledger"]}) == 3, "unmatched block must not collide with merge item id: %r" % (rt["ledger"],)

# 3. Clean round (--found 0) after empty merge (items: []) records ledger: []
(wt2 / "t.py").write_text("x = 2\n" * 20)
run_git(wt2, "commit", "-qam", "fix tie")
ht2 = run_git(wt2, "rev-parse", "HEAD")
with rg_log.open("a") as fh:
    fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "repo", "branch": b2,
                         "phase": "build", "head": ht2, "merge_id": "m-clean-00000001", "items": []}) + "\n")
run_br("rqs1-s2", "round", str(wt2), "--found", "0", "--fixed", "0", "--check", "green",
       "--reviewers", "reviewer")
rc2 = rec_of(wt2)["rounds"][1]
assert rc2["ledger"] == [] and rc2["merge_id"] == "m-clean-00000001", rc2

# 3b. Abandoned earlier merge m0 before round 1's m1 is never stolen by round 2, while a parallel empty m2
#     logged BEFORE round 1 records IS picked by round 2 (--found 0); non-finite --turns numbers are stripped.
wt4 = tmp / "wt-rq-s1-par0"
b4 = "claude/laptop/2026-12-20-rqs1-par0"
run_git(repo, "worktree", "add", "-q", "-b", b4, str(wt4), "main")
(wt4 / "p.py").write_text("a = 1\n" * 15)
run_git(wt4, "add", "-A")
run_git(wt4, "commit", "-q", "-m", "p0")
hp0 = run_git(wt4, "rev-parse", "HEAD")
(wt4 / "p.py").write_text("a = 2\n" * 15)
run_git(wt4, "commit", "-qam", "p1")
hp1 = run_git(wt4, "rev-parse", "HEAD")
(wt4 / "p.py").write_text("a = 3\n" * 15)
run_git(wt4, "commit", "-qam", "p2")
hp2 = run_git(wt4, "rev-parse", "HEAD")
past_iso = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - 30))
with rg_log.open("a") as fh:
    # m0: abandoned earlier merge before round 1
    fh.write(json.dumps({"ts": past_iso, "project": "repo", "branch": b4, "phase": "build", "head": hp0,
                         "merge_id": "m-par0-stale0000", "items": [
                             {"id": "stale-000001", "severity": "S2", "sources": ["reviewer"], "wrong": True, "sent": True,
                              "file": "p.py", "line": 3, "claim_hash": "bbbb1111bbbb1111", "claim": "stale abandoned finding"},
                         ]}) + "\n")
    # m1: round 1's actual merge on hp1
    fh.write(json.dumps({"ts": past_iso, "project": "repo", "branch": b4, "phase": "build", "head": hp1,
                         "merge_id": "m-par0-r10000001", "items": [
                             {"id": "par0-r100001", "severity": "S2", "sources": ["reviewer"], "wrong": True, "sent": True,
                              "file": "p.py", "line": 8, "claim_hash": "cccc1111cccc1111", "claim": "real round one bug"},
                         ]}) + "\n")
    # m2: parallel empty round 2 merge on hp2 logged BEFORE round 1 records
    fh.write(json.dumps({"ts": past_iso, "project": "repo", "branch": b4, "phase": "build", "head": hp2,
                         "merge_id": "m-par0-r2empty02", "items": []}) + "\n")
vp1 = tmp / "rqs1-vpar1.md"
vp1.write_text("p.py:8 — [S2] real round one bug\nverdict: WRONG\nclass: A\nevidence: broken\nfix: fix\n")
nan_turns = tmp / "rqs1-nan-turns.json"
nan_turns.write_text('[{"role": "reviewer", "cli": "codex", "model": "gpt-5.4", "seconds": NaN, "tokens": {"input_tokens": 5, "bad": Infinity}}]')
run_br("rqs1-s4", "round", str(wt4), "--verdicts", str(vp1), "--fixed", "1", "--check", "green",
       "--reviewers", "codex", "--turns", str(nan_turns))
rp1 = rec_of(wt4)["rounds"][0]
assert rp1["merge_id"] == "m-par0-r10000001", rp1
assert rp1["turns"][0]["seconds"] is None and rp1["turns"][0]["tokens"] == {"input_tokens": 5}, rp1["turns"]
run_br("rqs1-s4", "round", str(wt4), "--found", "0", "--fixed", "0", "--check", "green",
       "--reviewers", "codex")
rp2 = rec_of(wt4)["rounds"][1]
assert rp2["merge_id"] == "m-par0-r2empty02" and rp2["ledger"] == [], rp2
# And when round 2 has NO merge after m1, stale m0 before m1 is NEVER stolen
wt5 = tmp / "wt-rq-s1-stale"
b5 = "claude/laptop/2026-12-20-rqs1-stale"
run_git(repo, "worktree", "add", "-q", "-b", b5, str(wt5), "main")
(wt5 / "s.py").write_text("k = 1\n" * 15)
run_git(wt5, "add", "-A")
run_git(wt5, "commit", "-q", "-m", "s0")
hs0 = run_git(wt5, "rev-parse", "HEAD")
(wt5 / "s.py").write_text("k = 2\n" * 15)
run_git(wt5, "commit", "-qam", "s1")
hs1 = run_git(wt5, "rev-parse", "HEAD")
with rg_log.open("a") as fh:
    fh.write(json.dumps({"ts": past_iso, "project": "repo", "branch": b5, "phase": "build", "head": hs0,
                         "merge_id": "m-stale-00000000", "items": [
                             {"id": "stale-s00001", "severity": "S2", "sources": ["reviewer"], "wrong": True, "sent": True,
                              "file": "s.py", "line": 4, "claim_hash": "dddd1111dddd1111", "claim": "stale item from abandoned run"},
                         ]}) + "\n")
    fh.write(json.dumps({"ts": now_iso, "project": "repo", "branch": b5, "phase": "build", "head": hs1,
                         "merge_id": "m-stale-r1000001", "items": [
                             {"id": "stale-r10001", "severity": "S2", "sources": ["reviewer"], "wrong": True, "sent": True,
                              "file": "s.py", "line": 9, "claim_hash": "eeee1111eeee1111", "claim": "current round one defect"},
                         ]}) + "\n")
vs1 = tmp / "rqs1-vs1.md"
vs1.write_text("s.py:9 — [S2] current round one defect\nverdict: WRONG\nclass: A\nevidence: broken\nfix: fix\n")
run_br("rqs1-s5", "round", str(wt5), "--verdicts", str(vs1), "--fixed", "1", "--check", "green",
       "--reviewers", "reviewer")
assert rec_of(wt5)["rounds"][0]["merge_id"] == "m-stale-r1000001"
vs2 = tmp / "rqs1-vs2.md"
vs2.write_text("s.py:4 — [S2] stale item from abandoned run\nverdict: OK-BUT\nclass: B\nevidence: ok\nfix: none\n")
run_br("rqs1-s5", "round", str(wt5), "--verdicts", str(vs2), "--fixed", "0", "--check", "green",
       "--reviewers", "reviewer")
assert "merge_id" not in rec_of(wt5)["rounds"][1] and "ledger" not in rec_of(wt5)["rounds"][1], rec_of(wt5)["rounds"][1]

# 4. Pre-S1 review-gate line without `items` reads cleanly as before (no ledger key fabricated)
wt3 = tmp / "wt-rq-s1-legacy"
b3 = "claude/laptop/2026-12-20-rqs1-legacy"
run_git(repo, "worktree", "add", "-q", "-b", b3, str(wt3), "main")
(wt3 / "l.py").write_text("x = 1\n" * 10)
run_git(wt3, "add", "-A")
run_git(wt3, "commit", "-q", "-m", "legacy")
hl = run_git(wt3, "rev-parse", "HEAD")
with rg_log.open("a") as fh:
    fh.write(json.dumps({"ts": now_iso, "project": "repo", "branch": b3, "phase": "build", "head": hl,
                         "findings": {"S1": 0, "S2": 1, "S3": 0, "S?": 0}, "wrong": {"S1": 0, "S2": 1, "S3": 0, "S?": 0}}) + "\n")
vl = tmp / "rqs1-vleg.md"
vl.write_text("l.py:1 — [S2] old style finding\nverdict: WRONG\nclass: A\nevidence: broken\nfix: fix\n")
run_br("rqs1-s3", "round", str(wt3), "--verdicts", str(vl), "--fixed", "1", "--check", "green",
       "--reviewers", "reviewer-high,code-reviewer")
rl = rec_of(wt3)["rounds"][0]
assert "ledger" not in rl and "merge_id" not in rl and rl["found"] == 1 and rl["reviewed"] == hl, rl
run_br("rqs1-s3", "end", str(wt3), "--outcome", "held", "--why", "legacy check")
# compare and compare --utility read both S1 and pre-S1 lines cleanly
cmp_r = run_br("rqs1-s3", "compare", "--logs", str(logs), "--json")
assert any(row["branch"] == b3 for row in json.loads(cmp_r.stdout))
util_r = run_br("rqs1-s3", "compare", "--utility", "--logs", str(logs), "--json")
assert json.loads(util_r.stdout)["records"] >= 1

# 5. Review-round fixes: [S2] claim_hash parity across review-gate and build-review, underscore filenames,
#    compound/verifier --reviewers, long Round 1 (> 2h), parallel Round 2 ties/empty/0-match, and cross-session consumed.
wt6 = tmp / "wt-rq-s1-fixes"
b6 = "claude/laptop/2026-12-20-rqs1-fixes"
run_git(repo, "worktree", "add", "-q", "-b", b6, str(wt6), "main")
for rel, body in (("__init__.py", "a = 1\n" * 30), ("_scripts/run.py", "b = 2\n" * 30),
                  ("_util.py", "c = 3\n" * 30), ("core.py", "d = 4\n" * 35)):
    p = wt6 / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body)
run_git(wt6, "add", "-A")
run_git(wt6, "commit", "-q", "-m", "fixes seed")
hf1 = run_git(wt6, "rev-parse", "HEAD")

# 5a. End-to-end review-gate merge with [S2]-prefixed short-word claim + underscore files + absolute main-checkout path
rev_sev = tmp / "rqs1-fix-rev.txt"
rev_sev.write_text(
    "core.py:10 — [S2] id is ok\nverdict: WRONG\n\n"
    "__init__.py:5 — [S2] package init drops default\nverdict: WRONG\n\n"
    "%s/_scripts/run.py:8 — [S2] underscore script misses exit\nverdict: WRONG\n\n"
    "_util.py:4 — [S2] helper skips guard\nverdict: WRONG\n" % repo
)
cr_empty = tmp / "rqs1-fix-cr.txt"
cr_empty.write_text("[]\n")
rg_r = subprocess.run([sys.executable, rg_bin, "merge", "--repo", str(wt6), "--phase", "build",
                       "--no-model", "--no-shadow", "--reviewer", str(rev_sev), "--code-review", str(cr_empty)],
                      env=dict(base_env, CLAUDE_CODE_SESSION_ID="rqs1-f1"), capture_output=True, text=True)
assert rg_r.returncode == 0, rg_r.stdout + rg_r.stderr
# Shift core.py line from 10 to 25 (past +/-6) so ONLY exact claim_hash parity matches "id is ok"
vf6 = tmp / "rqs1-fix-v6.md"
vf6.write_text(
    "core.py:25 — [S2] id is ok\nverdict: WRONG\nclass: A\nevidence: verified\nfix: fix\n\n"
    "__init__.py:5 — [S2] package init drops default\nverdict: WRONG\nclass: A\nevidence: verified\nfix: fix\n\n"
    "%s/_scripts/run.py:8 — [S2] underscore script misses exit\nverdict: WRONG\nclass: A\nevidence: verified\nfix: fix\n\n"
    "_util.py:4 — [S2] helper skips guard\nverdict: WRONG\nclass: A\nevidence: verified\nfix: fix\n" % repo
)
# Also pass verifier reviewer-high beside reviewer + code-reviewer: reviewer must stay xhigh!
run_br("rqs1-f1", "round", str(wt6), "--verdicts", str(vf6), "--fixed", "4", "--check", "green",
       "--reviewers", "reviewer,code-reviewer,reviewer-high")
rf1 = rec_of(wt6)["rounds"][0]
assert rf1["readers"] == [
    {"role": "reviewer", "cli": "claude", "model": "opus", "effort": "xhigh"},
    {"role": "code-review", "cli": "claude", "model": "opus", "effort": None},
], rf1.get("readers")
assert len(rf1["ledger"]) == 4 and all(row["matched"] is True for row in rf1["ledger"]), rf1["ledger"]
assert sorted(row["file"] for row in rf1["ledger"]) == ["__init__.py", "_scripts/run.py", "_util.py", "core.py"], rf1["ledger"]
assert all(row["sources"] == [{"role": "reviewer", "cli": "claude", "model": "opus", "effort": "xhigh"}]
           for row in rf1["ledger"]), rf1["ledger"]

# 5b. Compound --reviewers spellings + explicit verifier tokens
import importlib.machinery, importlib.util
_br_ld = importlib.machinery.SourceFileLoader("rqs1_br_mod", br_bin)
_br_sp = importlib.util.spec_from_file_location("rqs1_br_mod", br_bin, loader=_br_ld)
br_mod = importlib.util.module_from_spec(_br_sp)
_br_ld.exec_module(br_mod)
assert br_mod._reviewers_meta(["reviewer-high + code-reviewer"])[0] == {
    "reviewer": {"role": "reviewer", "cli": "claude", "model": "opus", "effort": "high"},
    "code-review": {"role": "code-review", "cli": "claude", "model": "opus", "effort": None},
}
assert br_mod._reviewers_meta(["reviewer-high code-reviewer"])[0] == {
    "reviewer": {"role": "reviewer", "cli": "claude", "model": "opus", "effort": "high"},
    "code-review": {"role": "code-review", "cli": "claude", "model": "opus", "effort": None},
}
assert br_mod._reviewers_meta(["reviewer", "code-reviewer", "verifier(reviewer-high)"])[0]["reviewer"]["effort"] == "xhigh"
assert br_mod._reviewers_meta(["reviewer (xhigh)", "code-reviewer (xhigh)", "reviewer-high (verifier)"])[0] == {
    "reviewer": {"role": "reviewer", "cli": "claude", "model": "opus", "effort": "xhigh"},
    "code-review": {"role": "code-review", "cli": "claude", "model": "opus", "effort": "xhigh"},
}
assert br_mod._reviewers_meta(["codex (reviewer + code-reviewer)"]) == ({}, "codex")
assert br_mod._ledger_norm_path("foo_") == "foo_"

# 5c. Long Round 1 (> 2 hours) + parallel Round 2 tie + same-head retry
wt7 = tmp / "wt-rq-s1-long"
b7 = "claude/laptop/2026-12-20-rqs1-long"
run_git(repo, "worktree", "add", "-q", "-b", b7, str(wt7), "main")
(wt7 / "a.py").write_text("x = 1\n" * 20)
run_git(wt7, "add", "-A")
run_git(wt7, "commit", "-q", "-m", "long1")
hl1 = run_git(wt7, "rev-parse", "HEAD")
(wt7 / "a.py").write_text("x = 2\n" * 20)
run_git(wt7, "commit", "-qam", "long2")
hl2 = run_git(wt7, "rev-parse", "HEAD")
t_3h = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - 10800))
t_3h_retry = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - 10750))
t_10m = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - 600))
same_item = [{"id": "id-rec0000001", "severity": "S2", "sources": ["reviewer"], "wrong": True, "sent": True,
              "file": "a.py", "line": 5, "claim_hash": hashlib.sha256(b"recurring defect").hexdigest()[:16],
              "claim": "recurring defect"}]
with rg_log.open("a") as fh:
    # m1a and m1b (retry on hl1) both > 2h old, plus parallel m2 on hl2 with identical recurring finding
    fh.write(json.dumps({"ts": t_3h, "project": "repo", "branch": b7, "phase": "build", "head": hl1,
                         "merge_id": "m-long-r1a000001", "items": same_item}) + "\n")
    fh.write(json.dumps({"ts": t_3h_retry, "project": "repo", "branch": b7, "phase": "build", "head": hl1,
                         "merge_id": "m-long-r1b000002", "items": same_item}) + "\n")
    fh.write(json.dumps({"ts": t_10m, "project": "repo", "branch": b7, "phase": "build", "head": hl2,
                         "merge_id": "m-long-r20000003", "items": same_item}) + "\n")
v_rec = tmp / "rqs1-vrec.md"
v_rec.write_text("a.py:5 — [S2] recurring defect\nverdict: WRONG\nclass: A\nevidence: fails\nfix: fix\n")
run_br("rqs1-f2", "round", str(wt7), "--verdicts", str(v_rec), "--fixed", "1", "--check", "green", "--reviewers", "reviewer")
run_br("rqs1-f2", "round", str(wt7), "--verdicts", str(v_rec), "--fixed", "1", "--check", "green", "--reviewers", "reviewer")
d7 = rec_of(wt7)["rounds"]
assert d7[0]["merge_id"] == "m-long-r1b000002", "long R1 must pick newest retry on earliest head hl1: %r" % (d7[0].get("merge_id"),)
assert d7[1]["merge_id"] == "m-long-r20000003", "R2 must pick parallel hl2 merge: %r" % (d7[1].get("merge_id"),)

# 5d. Parallel Round 2 under --found 0 (both when m2 has sent items and when m2 is empty), active-loop R2+R3,
#     and under 0-match fallback
wt8 = tmp / "wt-rq-s1-par-empty"
b8 = "claude/laptop/2026-12-20-rqs1-par-empty"
run_git(repo, "worktree", "add", "-q", "-b", b8, str(wt8), "main")
(wt8 / "e.py").write_text("e = 1\n" * 20)
run_git(wt8, "add", "-A")
run_git(wt8, "commit", "-q", "-m", "e1")
he1 = run_git(wt8, "rev-parse", "HEAD")
(wt8 / "e.py").write_text("e = 2\n" * 20)
run_git(wt8, "commit", "-qam", "e2")
he2 = run_git(wt8, "rev-parse", "HEAD")
(wt8 / "e.py").write_text("e = 3\n" * 20)
run_git(wt8, "commit", "-qam", "e3")
he3 = run_git(wt8, "rev-parse", "HEAD")
(wt8 / "e.py").write_text("e = 4\n" * 20)
run_git(wt8, "commit", "-qam", "e4")
he4 = run_git(wt8, "rev-parse", "HEAD")
cur_iso = time.strftime("%Y-%m-%dT%H:%M:%S%z")
with rg_log.open("a") as fh:
    # R1 empty (red check), parallel R2 empty (red check), parallel R3 tied duplicates (0-match fallback), parallel R4 clean empty
    fh.write(json.dumps({"ts": past_iso, "project": "repo", "branch": b8, "phase": "build", "head": he1,
                         "merge_id": "m-pe-r1empty0001", "items": []}) + "\n")
    fh.write(json.dumps({"ts": past_iso, "project": "repo", "branch": b8, "phase": "build", "head": he2,
                         "merge_id": "m-pe-r2empty0002", "items": []}) + "\n")
    fh.write(json.dumps({"ts": cur_iso, "project": "repo", "branch": b8, "phase": "build", "head": he3,
                         "merge_id": "m-pe-r3ties00003", "items": [
                             {"id": "pe-t1", "severity": "S2", "sources": ["reviewer"], "wrong": True, "sent": True,
                              "file": "e.py", "line": 4, "claim_hash": dup_hash, "claim": "duplicate wording"},
                             {"id": "pe-t2", "severity": "S2", "sources": ["code-review"], "wrong": False, "sent": True,
                              "file": "e.py", "line": 4, "claim_hash": dup_hash, "claim": "duplicate wording"},
                         ]}) + "\n")
    fh.write(json.dumps({"ts": cur_iso, "project": "repo", "branch": b8, "phase": "build", "head": he4,
                         "merge_id": "m-pe-r4empty0004", "items": []}) + "\n")
run_br("rqs1-f3", "round", str(wt8), "--found", "0", "--fixed", "0", "--check", "red", "--reviewers", "reviewer")
run_br("rqs1-f3", "round", str(wt8), "--found", "0", "--fixed", "0", "--check", "red", "--reviewers", "reviewer")
v_pe3 = tmp / "rqs1-vpe3.md"
v_pe3.write_text("e.py:4 — [S2] duplicate wording\nverdict: WRONG\nclass: A\nevidence: fails\nfix: fix\n")
run_br("rqs1-f3", "round", str(wt8), "--verdicts", str(v_pe3), "--fixed", "1", "--check", "green", "--reviewers", "reviewer,code-reviewer")
run_br("rqs1-f3", "round", str(wt8), "--found", "0", "--fixed", "0", "--check", "green", "--reviewers", "reviewer")
d8 = rec_of(wt8)["rounds"]
assert [r.get("merge_id") for r in d8] == ["m-pe-r1empty0001", "m-pe-r2empty0002", "m-pe-r3ties00003", "m-pe-r4empty0004"], d8

# 5f. A dead run's merge (logged, no round recorded, so on no loop's record) is never taken for this session's own:
#     both empty, and both holding the same finding. A line with no `run` (an older one) is judged as before
def mark(sid):
    return hashlib.sha256(sid.encode()).hexdigest()[:12]
for kind, items, args in (("empty", [], ("--found", "0")), ("same", same_item, None)):
    wtd = tmp / ("wt-rq-s1-dead-" + kind)
    bd = "claude/laptop/2026-12-23-rqs1-dead-" + kind
    run_git(repo, "worktree", "add", "-q", "-b", bd, str(wtd), "main")
    (wtd / "a.py").write_text("x = 1\n" * 20)
    run_git(wtd, "add", "-A")
    run_git(wtd, "commit", "-q", "-m", "dead1")
    hd1 = run_git(wtd, "rev-parse", "HEAD")
    (wtd / "a.py").write_text("x = 2\n" * 20)
    run_git(wtd, "commit", "-qam", "dead2")
    hd2 = run_git(wtd, "rev-parse", "HEAD")
    own = [dict(it, sources=["reviewer", "code-review"]) for it in items]
    with rg_log.open("a") as fh:
        for ts, hd, mid, sid, its in ((t_3h, hd1, "m-dead-left-" + kind, "s-dead-gone", items),
                                      (t_10m, hd2, "m-dead-own-" + kind, "s-dead-" + kind, own)):
            fh.write(json.dumps({"ts": ts, "project": "repo", "branch": bd, "phase": "build", "head": hd,
                                 "merge_id": mid, "run": mark(sid), "items": its,
                                 "review_road": {"reviewer": "high", "code_review": "xhigh"}}) + "\n")
    if args is None:
        vd = tmp / "rqs1-dead.txt"
        vd.write_text("a.py:5 — [S2] recurring defect\nverdict: WRONG\nclass: A\nevidence: x\n")
        args = ("--verdicts", str(vd))
    run_br("s-dead-" + kind, "round", str(wtd), *args, "--fixed", str(len(items)), "--check", "green",
           "--reviewers", "reviewer-high,code-reviewer")
    rd = rec_of(wtd)["rounds"][0]
    assert rd["merge_id"] == "m-dead-own-" + kind, (kind, rd["merge_id"])
    # the agents' names carry no level for /code-review: the ledger takes the plan's from the merge line
    assert [(r["role"], r["effort"]) for r in rd["readers"]] == [("reviewer", "high"), ("code-review", "xhigh")], rd["readers"]
    if items:
        assert [s["role"] for s in rd["ledger"][0]["sources"]] == ["reviewer", "code-review"], rd["ledger"]
# 5g. Two findings far apart in one file that share only common words stay unmatched; the same words still pair
import importlib.machinery, importlib.util
ld = importlib.machinery.SourceFileLoader("rqs1_br", br_bin)
brm = importlib.util.module_from_spec(importlib.util.spec_from_loader("rqs1_br", ld))
ld.exec_module(brm)
far = [{"file": "core.py", "line": 10, "claim": "the lock is never released when the writer raises"}]
def pairs_of(head):
    return brm._pair_ledger(far, brm._ledger_blocks(head + "\nverdict: WRONG\nclass: B\nevidence: x\n"))
assert pairs_of("core.py:900 — [S2] the help text names the wrong flag when printed") == {}
assert pairs_of("core.py:900 — [S2] the lock is never released when the writer raises") == {0: 0}
assert pairs_of("core.py:12 — [S2] a raise in the writer leaves the lock held") == {0: 0}
# 5h. The landing review's pairing cases: what each reader is credited with, wherever the wording moved
def blocks_of(*heads, verdicts=None):
    return brm._ledger_blocks("\n\n".join("%s\nverdict: %s\nclass: A\nevidence: x" % (h, v)
                                          for h, v in zip(heads, verdicts or ["WRONG"] * len(heads))) + "\n")
def its(*rows):
    return [{"file": f, "line": n, "claim": c, "claim_hash": brm._ledger_claim_hash(c)} for f, n, c in rows]
# a tagged head's own dash stays in its claim, S? included; an untagged head's claim still starts past its location
dash = "drops the lock on retry — two writers interleave"
assert [b["claim"] for b in blocks_of("a/x.py:3 — [S?] " + dash, "a/x.py:3 — [S2] " + dash)] == [dash, dash]
assert blocks_of("a/x.py:3 — the lock is dropped")[0]["claim"] == "the lock is dropped"
# a root-level file pairs with its own verdict beside two nested files of its name
three = [("README.md", 5, "root words here"), ("modules/a/README.md", 9, "alpha words here"), ("modules/b/README.md", 3, "beta words here")]
assert brm._pair_ledger(its(*three), blocks_of(*["%s:%d — [S2] %s" % r for r in three])) == {0: 0, 1: 1, 2: 2}
# and never takes a nested file's verdict; a bare name no root file bears still shortens a longer path
rootd = tmp / "rqs1-rootd"
rootd.mkdir()
(rootd / "README.md").write_text("x\n")
nested = blocks_of("modules/a/README.md:12 — [S2] unrelated beta words")
assert brm._pair_ledger(its(("README.md", 10, "install line names dropped flag")), nested, (str(rootd),)) == {}
assert brm._pair_ledger(its(("core.py", 10, "install line")), blocks_of("modules/a/core.py:12 — [S2] other words"), (str(rootd),)) == {0: 0}
# two reworded findings a few lines apart: the exact lines tell them apart
near2 = its(("a/x.py", 10, "lock never released when writer raises"), ("a/x.py", 14, "retry loop spins without a bound"))
assert brm._pair_ledger(near2, blocks_of("a/x.py:14 — [S2] unbounded retries", "a/x.py:10 — [S2] mutex stays held after exception")) == {0: 1, 1: 0}
# both readers on one defect: each is credited, with one claim shortened or both reworded alike; two verdicts that
# differ stay a tie, and so do two items and one block
both = its(("a/x.py", 10, "the lock is not released when the writer raises"),
           ("a/x.py", 10, "Lock leaks when the writer raises — every later writer blocks forever"))
short = "a/x.py:10 — [S2] Lock leaks when the writer raises"
assert brm._pair_ledger(both, blocks_of("a/x.py:10 — [S2] the lock is not released when the writer raises", short)) == {0: 0, 1: 1}
assert sorted(brm._pair_ledger(both, blocks_of(short, short)).items()) == [(0, 0), (1, 1)]
assert brm._pair_ledger(both, blocks_of(short, short, verdicts=["WRONG", "OK-BUT"])) == {}
same2 = its(("a/x.py", 10, "same words twice"), ("a/x.py", 10, "same words twice"))
assert brm._pair_ledger(same2, blocks_of("a/x.py:10 — [S2] same words twice")) == {}

# 5i. Which merge a round takes: never another session's where it has none of its own, a line naming no session as
#     before; and where nothing pairs, the merge of the head the round's review read
pick_log = tmp / "rqs1-pick.jsonl"
def pick(rows, blocks=(), reviewed="", session="s-live"):
    pick_log.write_text("".join(json.dumps(dict({"project": "repo", "branch": "claude/pick", "phase": "build",
                                                 "ts": t_10m}, **r)) + "\n" for r in rows))
    old = os.environ.get("REVIEW_GATE_LOG")
    os.environ["REVIEW_GATE_LOG"] = str(pick_log)
    try:
        return brm._pick_gate_merge("repo", "claude/pick", "build", int(time.time()), None, set(), reviewed,
                                    list(blocks), (), set(), None, session)[0]
    finally:
        os.environ.pop("REVIEW_GATE_LOG")
        if old is not None:
            os.environ["REVIEW_GATE_LOG"] = old
assert pick([{"merge_id": "dead", "head": "h1", "items": [], "run": mark("s-dead")}]) is None
assert pick([{"merge_id": "old", "head": "h1", "items": []}]) == "old"
assert pick([{"merge_id": "own", "head": "h1", "items": [], "run": mark("s-live")}]) == "own"
two = [{"merge_id": "first", "head": "hA", "run": mark("s-live"), "items": [dict(its(("z.py", 3, "left behind"))[0], sent=True)]},
       {"merge_id": "second", "head": "hB", "run": mark("s-live"), "items": [dict(i, sent=True) for i in same2]}]
one = blocks_of("a/x.py:10 — [S2] same words twice")
assert pick(two, one, "hB") == "second" and pick(two, one, "gone") == "first"

# 5e. Cross-session consumed & prior_ended: s2 never steals s1's consumed merge or an unconsumed merge at/before
#     s1's end (both verdicts and prose-only --found 0), and a died prior session does NOT drop s2's merge made before replacement.
wt9 = tmp / "wt-rq-s1-xsess"
b9 = "claude/laptop/2026-12-20-rqs1-xsess"
run_git(repo, "worktree", "add", "-q", "-b", b9, str(wt9), "main")
(wt9 / "x.py").write_text("v = 1\n" * 20)
run_git(wt9, "add", "-A")
run_git(wt9, "commit", "-q", "-m", "x1")
hx1 = run_git(wt9, "rev-parse", "HEAD")
(wt9 / "x.py").write_text("v = 2\n" * 20)
run_git(wt9, "commit", "-qam", "x2")
hx2 = run_git(wt9, "rev-parse", "HEAD")
bug_a = {"id": "xs-buga00001", "severity": "S2", "sources": ["reviewer"], "wrong": True, "sent": True,
         "file": "x.py", "line": 6, "claim_hash": hashlib.sha256(b"bug alpha leak").hexdigest()[:16], "claim": "bug alpha leak"}
bug_b = {"id": "xs-bugb00002", "severity": "S2", "sources": ["code-review"], "wrong": False, "sent": True,
         "file": "x.py", "line": 12, "claim_hash": hashlib.sha256(b"bug beta race").hexdigest()[:16], "claim": "bug beta race"}
with rg_log.open("a") as fh:
    # Unconsumed abandoned merge m0 before s1 ends, plus s1's own m1
    fh.write(json.dumps({"ts": past_iso, "project": "repo", "branch": b9, "phase": "build", "head": hx1,
                         "merge_id": "m-xs-s0abandoned", "items": []}) + "\n")
    fh.write(json.dumps({"ts": past_iso, "project": "repo", "branch": b9, "phase": "build", "head": hx1,
                         "merge_id": "m-xs-s1000000001",
                         "readers": [{"role": "reviewer", "cli": "codex", "model": "gpt-5.4", "effort": "high"}],
                         "items": [bug_a]}) + "\n")
vx1 = tmp / "rqs1-vx1.md"
vx1.write_text("x.py:6 — [S2] bug alpha leak\nverdict: WRONG\nclass: A\nevidence: fails\nfix: fix\n")
run_br("rqs1-xs1", "round", str(wt9), "--verdicts", str(vx1), "--fixed", "1", "--check", "green", "--reviewers", "codex")
run_br("rqs1-xs1", "end", str(wt9), "--outcome", "held", "--why", "hand over")
# Session 2 merges [bug_a, bug_b] on hx2 after s1 ended; verifier matches bug_a only -> must pick m2, NEVER s1's m1!
s2_iso = time.strftime("%Y-%m-%dT%H:%M:%S%z")
with rg_log.open("a") as fh:
    fh.write(json.dumps({"ts": s2_iso, "project": "repo", "branch": b9, "phase": "build", "head": hx2,
                         "merge_id": "m-xs-s2000000002", "items": [bug_a, bug_b]}) + "\n")
run_br("rqs1-xs2", "round", str(wt9), "--verdicts", str(vx1), "--fixed", "1", "--check", "green",
       "--reviewers", "reviewer,code-reviewer")
rx2 = rec_of(wt9)["rounds"][0]
assert rx2["merge_id"] == "m-xs-s2000000002", "s2 must not steal s1 consumed merge: %r" % (rx2.get("merge_id"),)
assert rx2["readers"][0]["cli"] == "claude", rx2["readers"]
# Now s2 ends after an empty round, and s3 runs prose-only --found 0 with NO merge -> must NOT steal s2's empty merge or s0!
s2e_iso = time.strftime("%Y-%m-%dT%H:%M:%S%z")
with rg_log.open("a") as fh:
    fh.write(json.dumps({"ts": s2e_iso, "project": "repo", "branch": b9, "phase": "build", "head": hx2,
                         "merge_id": "m-xs-s2empty0003",
                         "readers": [{"role": "reviewer", "cli": "codex", "model": "gpt-5.4", "effort": "high"}],
                         "items": []}) + "\n")
run_br("rqs1-xs2", "round", str(wt9), "--found", "0", "--fixed", "0", "--check", "green", "--reviewers", "codex")
run_br("rqs1-xs2", "end", str(wt9), "--outcome", "clean")
run_br("rqs1-xs3", "round", str(wt9), "--found", "0", "--fixed", "0", "--check", "green", "--note", "prose-only")
rx3 = rec_of(wt9)["rounds"][0]
assert "merge_id" not in rx3 and "ledger" not in rx3 and "readers" not in rx3, rx3
# Died session replacement: s4 dies unended after consuming m4; s5 writes m5 BEFORE replacing s4 -> s5 keeps m5!
wt10 = tmp / "wt-rq-s1-died"
b10 = "claude/laptop/2026-12-20-rqs1-died"
run_git(repo, "worktree", "add", "-q", "-b", b10, str(wt10), "main")
(wt10 / "d.py").write_text("k = 1\n" * 15)
run_git(wt10, "add", "-A")
run_git(wt10, "commit", "-q", "-m", "d1")
hd1 = run_git(wt10, "rev-parse", "HEAD")
t_2m = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - 120))
t_1m = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - 60))
with rg_log.open("a") as fh:
    fh.write(json.dumps({"ts": t_2m, "project": "repo", "branch": b10, "phase": "build", "head": hd1,
                         "merge_id": "m-died-s40000001", "items": []}) + "\n")
run_br("rqs1-xs4", "round", str(wt10), "--found", "0", "--fixed", "0", "--check", "red", "--reviewers", "reviewer")
# Backdate s4's round `at` to 90s ago so s5's merge at 60s ago is strictly after s4's activity, while s4's `died` `ended` is `now`
gd10 = Path(run_git(wt10, "rev-parse", "--absolute-git-dir")) / "claude/build-review.json"
d10 = json.loads(gd10.read_text())
d10["rounds"][0]["at"] = int(time.time()) - 90
gd10.write_text(json.dumps(d10))
with rg_log.open("a") as fh:
    fh.write(json.dumps({"ts": t_1m, "project": "repo", "branch": b10, "phase": "build", "head": hd1,
                         "merge_id": "m-died-s50000002", "items": []}) + "\n")
run_br("rqs1-xs5", "round", str(wt10), "--found", "0", "--fixed", "0", "--check", "green", "--reviewers", "reviewer")
assert rec_of(wt10)["rounds"][0]["merge_id"] == "m-died-s50000002", rec_of(wt10)["rounds"][0]
print("rqs1_br_ok")
PY
check "$(python3 "$T/rqs1-br.py" "$BR_FULL" "$B/build-review" "$B/../../wharf/bin/review-gate" "$T/repo" "$T")" "rqs1_br_ok" \
  "round --verdicts pairs blocks to merge items into ledger (parallel merges, --turns, ties, dotfiles, pre-S1 lines)"

echo "== third-reader-redo S1, S2: canonical rnd[third_reader], ledger slot, covers() and oversight_refusal() guard, the fleet's count"
TR_S1_OV="$(cfg_own wharf-runs/builder-oversight)"
cat > "$T/tr-s1-br.py" <<'PY'
import hashlib, importlib.machinery, importlib.util, json, os, subprocess, sys, time
from pathlib import Path

br_full, br_bin, tr_path, repo, tmp, ov_path = sys.argv[1:7]
tmp, ov_path = Path(tmp), Path(ov_path)
logs = tmp / "tr-s1-logs"
logs.mkdir(exist_ok=True)
rg_log = logs / "review-gate.jsonl"
br_log = logs / "build-review.jsonl"
base_env = dict(os.environ, REVIEW_GATE_LOG=str(rg_log), BUILD_REVIEW_LOG=str(br_log))

def _load(name, path):
    ld = importlib.machinery.SourceFileLoader(name, path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, ld))
    ld.exec_module(mod)
    return mod

br_mod = _load("br_tr_s1", br_bin)
tr_mod = _load("tr_lib_s1", tr_path)

# 1. third_reader.py helpers: constants, parse_receipt, sanitize_meta (OverflowError, ran: 1), round_ran
assert tr_mod.LIMIT_KEY == "wharf-runs/third-reader" and tr_mod.DEFAULT_TIMEOUT == 1500
assert tr_mod.parse_receipt(str(tmp / "no-such-rcpt.json")) is None
bad_r = tmp / "tr-s1-nonrcpt.json"
bad_r.write_text('{"foo": 1}')
assert tr_mod.parse_receipt(str(bad_r)) is None
meta_huge = tr_mod.sanitize_meta({"ran": 1, "seconds": 10**400, "tokens": {"big": 10**400, "in": 9}, "why": "a\nb"})
assert meta_huge["ran"] is False and meta_huge["seconds"] is None and meta_huge["tokens"] == {"in": 9} and meta_huge["why"] == "a b", meta_huge
json.dumps(tr_mod.sanitize_meta({"ran": True, **{k: "x\ud800" for k in ("state", "why", "model", "cli", "effort", "prompt_role")},
                                 "tokens": {"k\ud800": 1}}), ensure_ascii=False).encode("utf-8")
assert tr_mod.round_ran({"third_reader": {"ran": True}}) is True
assert tr_mod.round_ran({"third_reader": {"ran": 1}}) is False
assert tr_mod.round_ran({"third_reader": {"ran": False}}) is False
assert tr_mod.round_ran({}) is False

# 2. _norm_role, THIRD_READER_ROLE_RE, _reviewers_meta (the third reader taken out first)
for tok in ("third-reader", "third_reader", "third-reader[neon]", "third-reader(antigravity)", "third-reader:xhigh"):
    assert br_mod._norm_role(tok) == "third-reader", tok
rm1, vc1 = br_mod._reviewers_meta(["third-reader + reviewer"])
assert set(rm1) == {"reviewer"} and vc1 is None, (rm1, vc1)
rm2, vc2 = br_mod._reviewers_meta(["third-reader[neon] + reviewer + code-reviewer"])
assert set(rm2) == {"reviewer", "code-review"} and vc2 is None, (rm2, vc2)
for build, cli in ((True, None), (False, "antigravity")):   # the third reader in a Claude build, the vendor elsewhere
    rm3, _, vc3 = br_mod._resolve_readers(None, None, ["reviewer", "code-reviewer", "antigravity"], claude_build=build)
    assert set(rm3) == {"reviewer", "code-review"} and vc3 == cli, (build, rm3, vc3)
assert br_mod._reviewers_meta(["codex (reviewer + code-reviewer)"]) == ({}, "codex")
assert br_mod._reviewers_meta(["codex: reviewer + code-reviewer"]) == ({}, "codex")
rm4, vc4 = br_mod._reviewers_meta(["reviewer", "code-reviewer (third-reader)"])
assert set(rm4) == {"reviewer"} and vc4 is None, (rm4, vc4)
rm5, vc5 = br_mod._reviewers_meta(["reviewer", "code-reviewer: third-reader"])
assert set(rm5) == {"reviewer"} and vc5 is None, (rm5, vc5)
rm6, vc6 = br_mod._reviewers_meta(["reviewer (third-reader)", "code-reviewer"])
assert set(rm6) == {"code-review"} and vc6 is None, (rm6, vc6)
# Leading qualified antigravity/agy tokens in compound + strings still keep both Claude readers
for qtok in ("antigravity(neon) + reviewer + code-reviewer", "antigravity (neon) + reviewer + code-reviewer",
             "antigravity:xhigh + reviewer + code-reviewer", "agy(neon) + reviewer + code-reviewer"):
    rmq, _, vcq = br_mod._resolve_readers(None, None, [qtok], claude_build=True)
    assert set(rmq) == {"reviewer", "code-review"} and vcq is None, (qtok, rmq, vcq)
# Colon-scoped vendor / third-reader strings (including hyphen/underscore aliases) stay whole and never credit Claude roles
assert br_mod._reviewers_meta(["antigravity: reviewer + code-reviewer"]) == ({}, "antigravity")
assert br_mod._reviewers_meta(["agy: reviewer + code-reviewer"]) == ({}, "antigravity")
assert br_mod._reviewers_meta(["third-reader: reviewer + code-reviewer"]) == ({}, None)
assert br_mod._reviewers_meta(["third-reader-neon: neon + reviewer + code-reviewer"]) == ({}, None)
assert br_mod._reviewers_meta(["third_reader_neon: neon + reviewer + code-reviewer"]) == ({}, None)
assert br_mod._reviewers_meta(["antigravity-neon: neon + reviewer + code-reviewer"]) == ({}, "antigravity")
assert br_mod._reviewers_meta(["agy-neon: neon + reviewer + code-reviewer"]) == ({}, "antigravity")
assert br_mod._reviewers_meta(["antigravity_neon: neon + reviewer + code-reviewer"]) == ({}, "antigravity")
rm_hyph, vc_hyph = br_mod._reviewers_meta(["third-reader-neon + reviewer + code-reviewer"])
assert set(rm_hyph) == {"reviewer", "code-review"} and vc_hyph is None, (rm_hyph, vc_hyph)
# a colon scopes the entry with or without a space after it, and with a spaced name; an effort after it does not
for scoped, cli in (("antigravity:reviewer + code-reviewer", "antigravity"), ("third-reader:reviewer + code-reviewer", None),
                    ("antigravity neon: reviewer + code-reviewer", "antigravity"), ("agy:claude + code-reviewer", "antigravity")):
    assert br_mod._reviewers_meta([scoped]) == ({}, cli), scoped
# a label that names no third reader reads as it did before there was one, its notes and its verifiers included
for labels, roles, cli in (
    (["reviewer + code-reviewer (verified by reviewer-high)"], {"reviewer"}, None),
    (["reviewer", "code-reviewer (high; verified by codex)"], {"reviewer", "code-review"}, None),
    (["code-reviewer", "reviewer-high (verification)"], {"code-review"}, None),
    (["code-reviewer", "reviewer-high (fresh verifier)"], {"code-review"}, None),
    (["reviewer", "code-reviewer (antigravity off)"], {"reviewer", "code-review"}, None),
    (["reviewer-high (no third-reader", "small lane)"], {"reviewer"}, None),
    (["reviewer", "third-reader (antigravity", "code-review role)"], {"reviewer"}, None),
    (["reviewer", "code-reviewer (opus", "third-reader)"], {"reviewer"}, None),
    (["reviewer", "code-reviewer (missed what antigravity found)"], {"reviewer", "code-review"}, None),
    (["reviewer (agrees with third-reader)", "code-reviewer"], {"reviewer", "code-review"}, None),
    (["reviewer", "code-reviewer (run on antigravity)"], {"reviewer"}, "antigravity"),
    (["reviewer", "code-reviewer (council antigravity)"], {"reviewer"}, "antigravity"),
    (["agents (reviewer + code-reviewer + third-reader)"], {"reviewer", "code-review"}, None),
    (["reviewer", "third-reader (code-reviewer + reviewer-high)"], {"reviewer"}, None),
    (["reviewer", "code-reviewer (third-reader, verified by reviewer-high)"], {"reviewer"}, None),
    (["reviewer (xhigh + verifier) + code-reviewer"], {"reviewer", "code-review"}, None),
    (["reviewer: no findings", "code-reviewer"], {"reviewer", "code-review"}, None), (["reviewer", "code review"], {"reviewer"}, None),
    (["reviewer-high (no code review", "small lane)"], {"reviewer"}, None), (["reviewer", "code review (skipped)"], {"reviewer"}, None),
    (["code-reviewer", "reviewer-high (verifier)"], {"code-review"}, None),
    (["agents (reviewer + code-reviewer + verifier reviewer-high)"], {"reviewer", "code-review"}, None),
    (["reviewer-high (small lane", "no code review)"], {"reviewer"}, None), (["reviewer", "code review skipped"], {"reviewer"}, None),
    (["reviewer-high (no code review)"], {"reviewer"}, None), (["reviewer (not high)", "code-reviewer"], {"reviewer", "code-review"}, None),
    (["codex (reviewer + code-reviewer + verifier)"], set(), "codex"), (["codex", "reviewer"], {"reviewer"}, "codex"),
):
    got, vc = br_mod._reviewers_meta(labels)
    assert set(got) == roles and vc == cli, (labels, got, vc)
# a long hyphenated label is read in linear time (a nested repeat doubled per piece: 30 pieces ran for minutes)
t0 = time.monotonic()
tr_mod.split_labels(["third-reader-" + "a-" * 4000 + " + reviewer", "(" * 4000 + "third-reader"])
assert time.monotonic() - t0 < 5, time.monotonic() - t0

def run_git(cwd, *args):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()

def run_br(sid, *args, env_extra=None, ok=True):
    env = dict(base_env, CLAUDE_CODE_SESSION_ID=sid)
    if env_extra:
        env.update(env_extra)
    r = subprocess.run([sys.executable, br_full, br_bin, *args], env=env, capture_output=True, text=True)
    if ok:
        assert r.returncode == 0, r.stdout + r.stderr
    return r

def rec_of(wt, phase="build"):
    gd = Path(run_git(wt, "rev-parse", "--absolute-git-dir"))
    name = "build-review.json" if phase == "build" else "build-review-%s.json" % phase
    return json.loads((gd / "claude" / name).read_text())

def mk_wt(name, branch):
    wt = tmp / name
    run_git(repo, "worktree", "add", "-q", "-b", branch, str(wt), "main")
    (wt / "tr.py").write_text("x = 1\n" * 20)
    run_git(wt, "add", "-A")
    run_git(wt, "commit", "-q", "-m", name)
    return wt, run_git(wt, "rev-parse", "HEAD")

# 3. Eligible round 1 with gate_row.third_reader ran=True + ledger slot + round 2 isolation
wt1, h1 = mk_wt("wt-tr-s1-r1", "claude/laptop/2026-12-26-trs1-r1")
now_iso = time.strftime("%Y-%m-%dT%H:%M:%S%z")
with rg_log.open("a") as fh:
    fh.write(json.dumps({
        "ts": now_iso, "project": "repo", "branch": "claude/laptop/2026-12-26-trs1-r1", "phase": "build", "head": h1,
        "merge_id": "m-trs1-r1-000001",
        "readers": [{"role": "third-reader", "cli": "antigravity", "model": "gemini-4-neon-xhigh", "effort": "xhigh"}],
        "third_reader": {"ran": True, "state": "ok", "why": None, "role": "third-reader", "prompt_role": "code-review",
                         "cli": "antigravity", "model": "gemini-4-neon-xhigh", "effort": "xhigh", "findings": 1, "seconds": 10.0, "tokens": {}},
        "items": [{"id": "tr-item-0001", "severity": "S2", "sources": ["third-reader"], "wrong": False, "sent": True,
                   "file": "tr.py", "line": 3, "claim_hash": hashlib.sha256(b"third reader catch").hexdigest()[:16],
                   "claim": "third reader catch"}],
    }) + "\n")
v1 = tmp / "tr-s1-v1.md"
v1.write_text("tr.py:3 — [S2] third reader catch\nverdict: WRONG\nclass: A\nevidence: fails on zero\nfix: guard zero\n")
run_br("tr-s1-s1", "round", str(wt1), "--verdicts", str(v1), "--fixed", "1", "--check", "green",
       "--reviewers", "reviewer,code-reviewer,antigravity")
r1 = rec_of(wt1)["rounds"][0]
assert tr_mod.round_ran(r1) is True, r1.get("third_reader")
assert [rd["role"] for rd in r1["readers"]] == ["reviewer", "code-review", "third-reader"], r1["readers"]
assert r1["readers"][0]["cli"] == "claude" and r1["readers"][1]["cli"] == "claude", r1["readers"]
assert r1["ledger"][0]["sources"] == [{"role": "third-reader", "cli": "antigravity", "model": "gemini-4-neon-xhigh", "effort": "xhigh"}], r1["ledger"]
# Round 2 must NOT inherit gate_row.third_reader or third-reader in readers
(wt1 / "tr.py").write_text("x = 2\n" * 20)
run_git(wt1, "commit", "-qam", "fix r1")
h2 = run_git(wt1, "rev-parse", "HEAD")
with rg_log.open("a") as fh:
    fh.write(json.dumps({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "repo", "branch": "claude/laptop/2026-12-26-trs1-r1",
        "phase": "build", "head": h2, "merge_id": "m-trs1-r2-000002",
        "readers": [{"role": "third-reader", "cli": "antigravity", "model": "gemini-4-neon-xhigh", "effort": "xhigh"}],
        "third_reader": {"ran": True, "state": "ok", "cli": "antigravity", "model": "gemini-4-neon-xhigh", "effort": "xhigh"},
        "items": [],
    }) + "\n")
run_br("tr-s1-s1", "round", str(wt1), "--found", "0", "--fixed", "0", "--check", "green", "--reviewers", "reviewer,code-reviewer")
r2 = rec_of(wt1)["rounds"][1]
assert "third_reader" not in r2 and all(rd["role"] != "third-reader" for rd in r2.get("readers", [])), r2

# 4. --third-reader fallback on round 1: missing -> unreadable, unmerged -> unmerged, stale -> stale, ran:1 -> off-format
for tag, setup_fn, exp_state in (
    ("miss", lambda h: str(tmp / "tr-s1-absent.json"), "unreadable"),
    ("unm", lambda h: (tmp / "tr-s1-unm.json").write_text(json.dumps({"ran": True, "state": "ok", "commit": h})) and str(tmp / "tr-s1-unm.json"), "unmerged"),
    ("stl", lambda h: (tmp / "tr-s1-stl.json").write_text(json.dumps({"ran": True, "state": "ok", "commit": "f" * 40})) and str(tmp / "tr-s1-stl.json"), "stale"),
    ("int", lambda h: (tmp / "tr-s1-int.json").write_text(json.dumps({"ran": 1, "state": "ok", "commit": h})) and str(tmp / "tr-s1-int.json"), "off-format"),
):
    wtx, hx = mk_wt("wt-tr-s1-%s" % tag, "claude/laptop/2026-12-26-trs1-%s" % tag)
    rp = setup_fn(hx)
    run_br("tr-s1-%s" % tag, "round", str(wtx), "--found", "0", "--fixed", "0", "--check", "green",
           "--reviewers", "reviewer,code-reviewer", "--third-reader", rp)
    rx = rec_of(wtx)["rounds"][0]
    assert rx.get("third_reader", {}).get("ran") is False and rx.get("third_reader", {}).get("state") == exp_state, (tag, rx)
    assert tr_mod.round_ran(rx) is False

# 5. Disallowed rounds (vendor build, REGATTA_UNATTENDED=vendor-build, finish phase, narrow round) never record third_reader
wt_v, hv = mk_wt("wt-tr-s1-vend", "claude/laptop/2026-12-26-trs1-vend")
with rg_log.open("a") as fh:
    fh.write(json.dumps({
        "ts": now_iso, "project": "repo", "branch": "claude/laptop/2026-12-26-trs1-vend", "phase": "build", "head": hv,
        "merge_id": "m-trs1-vend-001", "third_reader": {"ran": True, "state": "ok"}, "items": [],
    }) + "\n")
vend = run_br("tr-s1-vend", "round", str(wt_v), "--found", "0", "--fixed", "0", "--check", "green",
       "--reviewers", "codex", env_extra={"REGATTA_BUILD_AGENT": "codex"})
assert "--third-reader ignored" in vend.stderr, vend.stderr
assert "third_reader" not in rec_of(wt_v)["rounds"][0], rec_of(wt_v)["rounds"][0]
wt_vu, hvu = mk_wt("wt-tr-s1-vun", "claude/laptop/2026-12-26-trs1-vun")
with rg_log.open("a") as fh:
    fh.write(json.dumps({
        "ts": now_iso, "project": "repo", "branch": "claude/laptop/2026-12-26-trs1-vun", "phase": "build", "head": hvu,
        "merge_id": "m-trs1-vun-001", "third_reader": {"ran": True, "state": "ok"}, "items": [],
    }) + "\n")
run_br("tr-s1-vun", "round", str(wt_vu), "--found", "0", "--fixed", "0", "--check", "green",
       "--reviewers", "reviewer,code-reviewer", env_extra={"REGATTA_UNATTENDED": "vendor-build"})
assert "third_reader" not in rec_of(wt_vu)["rounds"][0], rec_of(wt_vu)["rounds"][0]
wt_vuc, hvuc = mk_wt("wt-tr-s1-vunc", "claude/laptop/2026-12-26-trs1-vunc")
with rg_log.open("a") as fh:
    fh.write(json.dumps({
        "ts": now_iso, "project": "repo", "branch": "claude/laptop/2026-12-26-trs1-vunc", "phase": "build", "head": hvuc,
        "merge_id": "m-trs1-vunc-001", "third_reader": {"ran": True, "state": "ok"}, "items": [],
    }) + "\n")
run_br("tr-s1-vunc", "round", str(wt_vuc), "--found", "0", "--fixed", "0", "--check", "green",
       "--reviewers", "reviewer,code-reviewer", env_extra={"CLAUDE_UNATTENDED": "vendor-build"})
assert "third_reader" not in rec_of(wt_vuc)["rounds"][0], rec_of(wt_vuc)["rounds"][0]
fin = run_br("tr-s1-fin", "round", str(wt_v), "--phase", "finish", "--found", "0", "--fixed", "0", "--check", "green",
       "--reviewers", "reviewer,code-reviewer", "--third-reader", str(tmp / "tr-s1-unm.json"))
assert "third_reader" not in rec_of(wt_v, "finish")["rounds"][0], rec_of(wt_v, "finish")["rounds"][0]
assert "--third-reader ignored" in fin.stderr, fin.stderr
# Narrow round: _round_third_reader(allow_third=False, ...) and _resolve_readers(..., allow_third_reader=False) isolate it
assert br_mod._round_third_reader(False, {"third_reader": {"ran": True, "state": "ok"}}, str(tmp / "tr-s1-unm.json"), hv) is None
_, nr_rds, _ = br_mod._resolve_readers(
    None, {"readers": [{"role": "reviewer", "cli": "claude"}, {"role": "third-reader", "cli": "antigravity"}],
           "third_reader": {"ran": True, "state": "ok"}}, ["reviewer"], allow_third_reader=False)
assert [rd["role"] for rd in nr_rds] == ["reviewer"], nr_rds
# gate_row with truthy non-bool ran: 1 must record ran: False (off-format) and keep third-reader out of readers
wt_g1, hg1 = mk_wt("wt-tr-s1-g1", "claude/laptop/2026-12-26-trs1-g1")
with rg_log.open("a") as fh:
    fh.write(json.dumps({
        "ts": now_iso, "project": "repo", "branch": "claude/laptop/2026-12-26-trs1-g1", "phase": "build", "head": hg1,
        "merge_id": "m-trs1-g1-001",
        "readers": [{"role": "third-reader", "cli": "antigravity"}],
        "third_reader": {"ran": 1, "state": "ok"}, "items": [],
    }) + "\n")
run_br("tr-s1-g1", "round", str(wt_g1), "--found", "0", "--fixed", "0", "--check", "green", "--reviewers", "reviewer,code-reviewer")
rg1 = rec_of(wt_g1)["rounds"][0]
assert rg1["third_reader"]["ran"] is False and rg1["third_reader"]["state"] == "off-format", rg1
assert [rd["role"] for rd in rg1["readers"]] == ["reviewer", "code-review"], rg1["readers"]

# 5b. third-reader-redo S2: the round tells the fleet's trial, once it is recorded, and a word that fails holds nothing
calls, queue = tmp / "tr-s2-calls", tmp / "tr-s2-queue"
queue.write_text("import os, sys, time\nopen(%r, 'a').write(' '.join(sys.argv[1:]) + chr(10))\n"
                 "print('queue words', file=sys.stderr)\nsys.exit(int(os.environ['TR_S2_EXIT']))\n" % str(calls))
def told(tag, third, rc="0", receipt=None, queue_env=None, **env):
    """(the trial words round 1 with gate metadata THIRD sent, its stderr, its record)."""
    branch = "claude/laptop/2026-12-28-trs2-" + tag
    wt, head = mk_wt("wt-tr-s2-" + tag, branch)
    if third is not None:
        with rg_log.open("a") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "project": "repo", "branch": branch, "phase": "build",
                                 "head": head, "merge_id": "m-" + tag, "readers": [], "third_reader": third, "items": []}) + "\n")
    calls.unlink(missing_ok=True)
    got = run_br("tr-s2-" + tag, "round", str(wt), "--found", "0", "--fixed", "0", "--check", "green", "--reviewers",
                 "reviewer,code-reviewer", *(["--third-reader", receipt] if receipt else []),
                 env_extra=dict(queue_env or {"BUILD_REVIEW_QUEUE": str(queue), "TR_S2_EXIT": rc}, **env))
    return calls.read_text().splitlines() if calls.exists() else [], got.stderr, rec_of(wt)["rounds"]
sent, err, _ = told("ran", {"ran": True, "state": "ok"})
assert sent == ["trial record --key m-ran"] and "trial did not take" not in err, (sent, err)
for state in ("timeout", "failed", "off-format"):
    sent, _, _ = told(state, {"ran": False, "state": state})
    assert sent == ["trial attempt --key m-%s --repo %s" % (state, os.path.realpath(repo))], (state, sent)
for state in ("off", "skipped", "cap", "no-room", "failing", "unsent", "refused"):
    assert told(state, {"ran": False, "state": state})[0] == [], state
assert told("none", None)[0] == []
assert told("vend", {"ran": True, "state": "ok"}, REGATTA_UNATTENDED="vendor-build")[0] == []
sent, _, rounds = told("lost", None, receipt=str(tmp / "tr-s2-absent.json"))   # no merge id: the session, tip and time
assert len(sent) == 1 and sent[0].startswith("trial attempt --key tr-s2-lost:%s:" % rounds[0]["tip"]), sent
for rc in ("6", "4", "7", "2"):
    sent, err, rounds = told("exit" + rc, {"ran": True, "state": "ok"}, rc=rc)
    assert len(sent) == 1 and len(rounds) == 1 and "(dispatch-queue trial record, exit %s: queue words)" % rc in err, err
_, err, rounds = told("gone", {"ran": True, "state": "ok"}, queue_env={"BUILD_REVIEW_QUEUE": str(tmp / "tr-s2-no-such")})
assert len(rounds) == 1 and "the round stands" in err, err
# the round's own answer is out before the count is asked for, so a call cut in that wait has said it
wt_o, _ = mk_wt("wt-tr-s2-order", "claude/laptop/2026-12-28-trs2-order")
seen, looks = tmp / "tr-s2-out", tmp / "tr-s2-looks"
looks.write_text("import sys\nopen(%r, 'w').write(open(%r).read())\n" % (str(calls), str(seen)))
calls.unlink(missing_ok=True)
with seen.open("w") as out:
    subprocess.run([sys.executable, br_full, br_bin, "round", str(wt_o), "--found", "0", "--fixed", "0", "--check", "green",
                    "--reviewers", "reviewer,code-reviewer", "--third-reader", str(tmp / "tr-s2-absent.json")], stdout=out,
                   env=dict(base_env, CLAUDE_CODE_SESSION_ID="tr-s2-order", BUILD_REVIEW_QUEUE=str(looks)), check=True)
assert "round 1 of" in calls.read_text(), calls.read_text()
# and one whose reader has gone still sends its word
wt_g, _ = mk_wt("wt-tr-s2-pipe", "claude/laptop/2026-12-28-trs2-pipe")
calls.unlink()
r_end, w_end = os.pipe()
os.close(r_end)
subprocess.run([sys.executable, br_full, br_bin, "round", str(wt_g), "--found", "0", "--fixed", "0", "--check", "green",
                "--reviewers", "reviewer,code-reviewer", "--third-reader", str(tmp / "tr-s2-absent.json")], stdout=w_end,
               stderr=subprocess.DEVNULL, env=dict(base_env, CLAUDE_CODE_SESSION_ID="tr-s2-pipe", BUILD_REVIEW_QUEUE=str(looks)))
os.close(w_end)
assert calls.exists(), "a closed pipe lost the word"
# the real tool, on a home of its own: the words it takes are the words the round says
home2, cfg2 = tmp / "tr-s2-home.git", tmp / "tr-s2-cfg"
subprocess.run(["git", "init", "-q", "--bare", str(home2)], check=True)
(cfg2 / "wharf-runs").mkdir(parents=True)
(cfg2 / "home").write_text("%s\n" % Path(br_bin).resolve().parents[3])
(cfg2 / "wharf-runs/queue-repo").write_text("%s\n" % home2)
real = {"REGATTA_CONFIG": str(cfg2), "DISPATCH_QUEUE_NOW": "1000"}   # one second for both words
for tag, third in (("real", {"ran": True, "state": "ok"}), ("tired", None)):   # the second by its session, tip and time
    err = told(tag, third, queue_env=real, receipt=None if third else str(tmp / "tr-s2-absent.json"))[1]
    assert "trial did not take" not in err, err
kept = json.loads(run_git(home2, "show", "refs/regatta/hosts:trial-third-reader.json"))
assert list(kept["rounds"]) == ["m-real"] and [k[:12] for k in kept["failed"]] == ["tr-s2-tired:"], kept

# 6. covers() and oversight_refusal() guard
wt_c, hc = mk_wt("wt-tr-s1-cov", "claude/laptop/2026-12-26-trs1-cov")
stub_two = tmp / "tr-s1-gate-two"
stub_two.write_text('#!/bin/sh\necho \'{"principal": null, "reviewer": {"agent": "reviewer"}, "code_review": {"agent": "code-reviewer"}, "lane": {"name": "full", "band": "lt300", "warning": null, "inserted": 200}}\'\n')
stub_two.chmod(0o755)
stub_one = tmp / "tr-s1-gate-one"
stub_one.write_text('#!/bin/sh\necho \'{"principal": null, "reviewer": {"agent": "reviewer-high"}, "code_review": {"agent": null}, "lane": {"name": "small", "band": "lt100", "warning": null, "inserted": 20}}\'\n')
stub_one.chmod(0o755)

def mk_rec(rounds, agent="claude", phase="build"):
    return {"branch": "claude/laptop/2026-12-26-trs1-cov", "project": "repo", "session": "tr-s1-other",
            "agent": agent, "phase": phase, "started": 1000, "ended": 1010, "outcome": "clean",
            "rounds": rounds}

def ask_cov(rec, gate_stub, road=None):
    old_g = os.environ.get("BUILD_REVIEW_GATE")
    os.environ["BUILD_REVIEW_GATE"] = str(gate_stub)
    try:
        return br_mod.covers(str(wt_c), "main", record=rec, road=road, audit=False, sync=False)
    finally:
        if old_g is None:
            os.environ.pop("BUILD_REVIEW_GATE", None)
        else:
            os.environ["BUILD_REVIEW_GATE"] = old_g

base_r = {"round": 1, "tip": hc, "reviewed": hc, "found": 0, "fixed": 0, "left": 0, "check": "green"}
# Refusals: substitution, third-reader[neon], compound +, cli=antigravity, two-reader plan missing code-review
for label, rd_extra in (
    ("sub-third", {"reviewers": ["reviewer", "third-reader"]}),
    ("alias-bracket", {"reviewers": ["third-reader[neon]"]}),
    ("compound-plus", {"reviewers": ["reviewer + third-reader[neon]"]}),
    ("compound-lead", {"reviewers": ["third-reader + reviewer"]}),
    ("agy-in-claude", {"reviewers": ["reviewer", "antigravity"]}),
    ("paren-agy", {"reviewers": ["reviewer", "code-reviewer (antigravity)"]}),
    ("colon-agy", {"reviewers": ["reviewer", "antigravity: reviewer + code-reviewer"]}),
    ("colon-agy-short", {"reviewers": ["reviewer", "agy: reviewer + code-reviewer"]}),
    ("colon-third", {"reviewers": ["reviewer", "third-reader: reviewer + code-reviewer"]}),
    ("colon-agy-only", {"reviewers": ["antigravity: neon + reviewer + code-reviewer"]}),
    ("colon-third-hyph", {"reviewers": ["third-reader-neon: neon + reviewer + code-reviewer"]}),
    ("colon-third-under", {"reviewers": ["third_reader_neon: neon + reviewer + code-reviewer"]}),
    ("colon-agy-hyph", {"reviewers": ["antigravity-neon: neon + reviewer + code-reviewer"]}),
    ("colon-agy-short-hyph", {"reviewers": ["agy-neon: neon + reviewer + code-reviewer"]}),
    ("colon-agy-under", {"reviewers": ["antigravity_neon: neon + reviewer + code-reviewer"]}),
    ("colon-codex-third", {"reviewers": ["codex: neon + reviewer + code-reviewer", "third-reader"]}),
    ("cli-agy", {"reviewers": ["reviewer", "code-reviewer"],
                 "readers": [{"role": "reviewer", "cli": "claude"}, {"role": "code-review", "cli": "antigravity"}]}),
    ("colon-tight", {"reviewers": ["reviewer", "antigravity:reviewer + code-reviewer"]}),
    ("colon-tight-third", {"reviewers": ["reviewer", "third-reader:reviewer + code-reviewer"]}),
    ("colon-spaced-name", {"reviewers": ["reviewer", "antigravity neon: reviewer + code-reviewer"]}),
    ("two-plan-one-high", {"reviewers": ["reviewer-high (xhigh)", "verifier (reviewer-high)"], "readers": [{"role": "reviewer", "cli": "claude"}]}),
    ("two-plan-one-rd", {"reviewers": ["reviewer"], "readers": [{"role": "reviewer", "cli": "claude"}]}),
    ("two-plan-one-colon", {"reviewers": ["reviewer: xhigh"], "readers": [{"role": "reviewer", "cli": "claude"}]}),
    ("two-plan-one-skipped", {"reviewers": ["reviewer", "third-reader (skipped)"], "readers": [{"role": "reviewer", "cli": "claude"}]}),
    ("comma-in-bracket", {"reviewers": ["reviewer", "third-reader (antigravity", "code-review role)"], "third_reader": {"ran": True}}),
    ("two-plan-one-fresh", {"reviewers": ["reviewer", "fresh verifier"], "readers": [{"role": "reviewer", "cli": "claude"}]}),
    ("none-found", {"reviewers": ["reviewer", "third-reader: none found"], "readers": [{"role": "reviewer", "cli": "claude"}]}),
    ("none-found-note", {"reviewers": ["reviewer", "third-reader (none found)"], "readers": [{"role": "reviewer", "cli": "claude"}]}),
    ("two-plan-one-off-format", {"reviewers": ["reviewer", "third-reader (off-format)"], "readers": [{"role": "reviewer", "cli": "claude"}]}),
    ("verifier-note", {"reviewers": ["code-reviewer", "reviewer-high (fresh verifier)", "third-reader"]}),
    ("verification-note", {"reviewers": ["code-reviewer", "reviewer-high (verification)", "third-reader"]}),
):
    ok, why = ask_cov(mk_rec([dict(base_r, **rd_extra)]), stub_two)
    assert not ok, "%s should be refused, got (%s, %s)" % (label, ok, why)
    assert ("plan names two readers" if label.startswith("two-plan-one") else "third-reader never") in why, (label, why)
# Valid 3-reader Claude build with leading qualified antigravity/agy/alias token still credits
for qtok in ("antigravity(neon) + reviewer + code-reviewer", "antigravity:xhigh + reviewer + code-reviewer",
             "third-reader-neon + reviewer + code-reviewer"):
    ok, why = ask_cov(mk_rec([dict(base_r, reviewers=[qtok], third_reader={"ran": True, "state": "ok"})]), stub_two)
    assert ok, (qtok, ok, why)
# Two-reader plan with whole round 1 missing code-review followed by a narrow round 2 must still be refused
ok, why = ask_cov(mk_rec([
    dict(base_r, reviewers=["reviewer"], readers=[{"role": "reviewer", "cli": "claude"}]),
    dict(base_r, round=2, reviewers=["reviewer"], readers=[{"role": "reviewer", "cli": "claude"}],
         narrow={"from": hc, "to": hc}),
]), stub_two)
assert not ok, ("two-plan whole+narrow should be refused", ok, why)
# Cross-host parity: normal valid Claude builds stay on EMIT_ROUND_KEYS for pre-S1 hosts;
# default landing_record() preserves readers/third_reader/narrow on all 4 refused shapes so cross-host covers() refuses them
lr_mod = _load("lr_tr_s1", str(Path(br_bin).parent / "landingready.py"))
for v_label, v_rec in (
    ("valid-two-reader", mk_rec([dict(base_r, reviewers=["reviewer", "code-reviewer"],
                                      readers=[{"role": "reviewer", "cli": "claude"},
                                               {"role": "code-review", "cli": "claude"}])])),
    ("valid-small-audited", dict(mk_rec([dict(base_r, reviewers=["reviewer", "verifier (antigravity)"],
                                              readers=[{"role": "reviewer", "cli": "claude"}])]),
                                 coverage={"covered": False, "why": br_mod.AUDIT_WHY + ": this loop is among the 5%"})),
    ("valid-small-covered", dict(mk_rec([dict(base_r, reviewers=["reviewer"],
                                              readers=[{"role": "reviewer", "cli": "claude"}])]),
                                 coverage={"covered": True, "why": "ok"})),
):
    v_cut = lr_mod.landing_record(v_rec)
    assert all(set(r) <= set(lr_mod.EMIT_ROUND_KEYS) for r in v_cut["rounds"]), (v_label, v_cut)
    assert lr_mod._record_reads(v_cut, "repo"), (v_label, v_cut)
for x_label, x_rounds in (
    ("xh-tr-ran", [dict(base_r, reviewers=["reviewer"],
                        readers=[{"role": "reviewer", "cli": "claude"},
                                 {"role": "third-reader", "cli": "antigravity"}],
                        third_reader={"ran": True, "state": "ok", "why": "secret /tmp/x"})]),
    ("xh-cli-agy", [dict(base_r, reviewers=["reviewer", "code-reviewer"],
                         readers=[{"role": "reviewer", "cli": "claude", "model": "opus"},
                                  {"role": "code-review", "cli": "antigravity", "model": "neon"}])]),
    ("xh-one-rd", [dict(base_r, reviewers=["reviewer"], readers=[{"role": "reviewer", "cli": "claude"}])]),
    ("xh-whole-narrow", [
        dict(base_r, reviewers=["reviewer"], readers=[{"role": "reviewer", "cli": "claude"}]),
        dict(base_r, round=2, reviewers=["reviewer"], readers=[{"role": "reviewer", "cli": "claude"}],
             narrow={"from": hc, "to": hc, "paths": ["/host/secret.py"]}),
    ]),
):
    x_rec = mk_rec(x_rounds)
    x_cut = lr_mod.landing_record(x_rec)
    assert lr_mod._record_reads(x_cut, "repo"), (x_label, x_cut)
    assert "/tmp/x" not in json.dumps(x_cut) and "/host/secret.py" not in json.dumps(x_cut), x_cut
    ok, why = ask_cov(x_cut, stub_two)
    assert not ok, (x_label, ok, why)

# oversight_refusal bypass: claude=0 antigravity=all MUST refuse Claude build naming antigravity
had_ov = ov_path.exists()
old_ov = ov_path.read_text() if had_ov else None
try:
    ov_path.write_text("*:claude=0,antigravity=all\n")
    ok, why = ask_cov(mk_rec([dict(base_r, reviewers=["reviewer", "code-reviewer", "antigravity"])]), stub_two)
    assert not ok and "claude word is 0" in why, (ok, why)
    ov_path.write_text("*:claude=all,antigravity=0\n")
    ok, why = ask_cov(mk_rec([dict(base_r, reviewers=["reviewer", "code-reviewer", "antigravity"],
                                   third_reader={"ran": True, "state": "ok"})]), stub_two)
    assert ok, (ok, why)
finally:
    if had_ov:
        ov_path.write_text(old_ov)
    elif ov_path.exists():
        ov_path.unlink()

# Still credited: one-reviewer small lane, narrow round, vendor loop (yard D3-C), record with no readers
ok, why = ask_cov(mk_rec([dict(base_r, reviewers=["reviewer"], readers=[{"role": "reviewer", "cli": "claude"}])]), stub_one)
assert ok, ("small lane", ok, why)
ok, why = ask_cov(mk_rec([dict(base_r, reviewers=["reviewer"], readers=[{"role": "reviewer", "cli": "claude"}],
                               narrow={"from": hc, "to": hc})]), stub_two)
assert ok, ("narrow round", ok, why)
ok, why = ask_cov(mk_rec([dict(base_r, reviewers=["antigravity"], readers=[{"role": "reviewer", "cli": "antigravity"}])],
                         agent="antigravity"), stub_one, road="yard")
assert ok, ("vendor loop", ok, why)
ok, why = ask_cov(mk_rec([dict(base_r, reviewers=["reviewer", "code-reviewer"])]), stub_two)
assert ok, ("no readers", ok, why)
two_rds = [{"role": "reviewer", "cli": "claude"}, {"role": "code-review", "cli": "claude"}]
for labels in (["reviewer + code-reviewer (verified by reviewer-high)"], ["reviewer", "code review"], ["reviewer", "opus code review"],
               ["reviewer: no findings", "code-reviewer"], ["reviewer (no S1", "one S2)", "code-reviewer"],
               ["verifier reviewer-high"], ["reviewer", "code-reviewer (antigravity off)"], ["reviewer", "code-reviewer", "third-reader (skipped)"]):
    ok, why = ask_cov(mk_rec([dict(base_r, reviewers=labels, readers=two_rds)]), stub_two)
    assert ok, (labels, ok, why)
ok, why = ask_cov(mk_rec([dict(base_r, reviewers=["reviewer", "code review", "third-reader"], readers=two_rds)]), stub_two)
assert not ok, ("beside a third reader a label in words proves no Claude reader", ok, why)
ok, why = ask_cov(mk_rec([dict(base_r, reviewers=["reviewer-high", "verifier (antigravity)"])]), stub_one)
assert ok, ("a vendor verifier is no third reader", ok, why)
for labels in (["reviewer-high (no third-reader)"], *(["reviewer-high", "third-reader" + note] for note in (
        " (skipped)", " (cap)", " (no-room)", " (failed)", " (unavailable)", " (antigravity skipped)", ": skipped", ": not run", " (skipped: small lane)"))):
    ok, why = ask_cov(mk_rec([dict(base_r, reviewers=labels, third_reader={"ran": False, "state": "skipped"})]), stub_one)
    assert ok, ("a third reader that did not run costs a small lane nothing", labels, ok, why)
# handoff() asks the same guard, with no plan: a real clean loop whose round has one reader replaced, or both there
for name, labels, refused in (("ho1", "reviewer,third-reader", True), ("ho2", "reviewer,code-reviewer,third-reader", False)):
    wt_h, hh = mk_wt("wt-tr-s1-" + name, "claude/laptop/2026-12-26-trs1-" + name)
    with rg_log.open("a") as fh:
        fh.write(json.dumps({"ts": now_iso, "project": "repo", "branch": "claude/laptop/2026-12-26-trs1-" + name,
                             "phase": "build", "head": hh, "merge_id": "m-trs1-" + name, "items": []}) + "\n")
    run_br("tr-s1-" + name, "round", str(wt_h), "--found", "0", "--fixed", "0", "--check", "green", "--reviewers", labels)
    run_br("tr-s1-" + name, "end", str(wt_h), "--outcome", "clean")
    ho = run_br("tr-s1-other", "covers", str(wt_h), "--handoff", ok=False)
    assert ("third-reader never" in ho.stdout + ho.stderr) is refused and (ho.returncode == 0) is not refused, (labels, ho)
att = [dict(base_r, reviewers=["reviewer", "council antigravity"])]
assert br_mod._third_reader_credit_refusal(mk_rec(att, phase="attended"), att) is None, "an attended loop keeps its answer"
assert br_mod._third_reader_credit_refusal(mk_rec(att), att), "a build's does not"
# antigravity as an attended loop's reviewer is a vendor's review, credited by its own word alone; a build's is the third reader
for labels in (["antigravity"], ["reviewer", "antigravity"]):
    rec = mk_rec([dict(base_r, reviewers=labels)], agent=None, phase="attended")
    assert br_mod._is_vendor_loop(rec) and not br_mod._is_vendor_loop(dict(rec, phase="build")), labels
    assert "antigravity word is 0" in (br_mod.oversight_refusal(str(wt_c), rec, True) or ""), labels
    ok, why = ask_cov(rec, stub_two)
    assert not ok, (labels, ok, why)
# wharf/review-readers may drop a reader per stage: a build round answers to its own slot's plan, never the landing's
def slot_stub(name, build, finish, lane="full", unread=False):
    dial = ",".join("%s.claude=%s" % x for x in (("build", build), ("landing", finish)) if x[1] != "pair") or "pair"
    ag = {"reviewer": {"agent": "reviewer"}, "code-review": {"agent": "code-reviewer"}}
    def plan(mode):
        return json.dumps({"principal": None, "reviewer": {"agent": None} if mode == "code-review" else ag["reviewer"],
                           "code_review": {"agent": None} if mode == "reviewer" else ag["code-review"],
                           "review_road": {"readers": mode, "lane": lane}, "dials": {"wharf/review-readers": dial}, "lane": {"name": "full", "band": "lt300", "warning": None, "inserted": 200}})
    f = tmp / ("tr-s1-slot-" + name)
    f.write_text("#!/bin/sh\ncase \"$*\" in *'--phase build --cli claude'*) echo b >> '%s'; echo '%s';; *) echo '%s';; esac\n" % (
        f.with_suffix(".calls"), "" if unread else plan(build), plan(finish)))
    f.chmod(0o755)
    return f
rds = {"reviewer": ["reviewer"], "code-review": ["code-reviewer"], "both": ["reviewer", "code-reviewer"]}
def slot_rec(ran, third=False):
    rows = [{"role": role, "cli": "claude"} for role in ("reviewer", "code-review") if ran in (role, "both")]
    r = dict(base_r, reviewers=rds[ran] + (["third-reader"] if third else []), readers=rows)
    if third:
        r.update(readers=rows + [{"role": "third-reader", "cli": "antigravity"}], third_reader={"ran": True, "state": "ok"})
    return mk_rec([r])
for build, finish, ran, third, want in (
        ("code-review", "pair", "code-review", False, True), ("reviewer", "pair", "reviewer", False, True),
        ("reviewer", "pair", "reviewer", True, True), ("reviewer", "pair", "both", False, True),
        ("reviewer", "pair", "code-review", False, "keeps reviewer alone"), ("reviewer", "pair", "code-review", True, "third-reader never"),
        ("pair", "code-review", "code-review", False, "plan names two readers"), ("pair", "code-review", "both", False, True),
        ("pair", "reviewer", "reviewer", True, "third-reader never")):
    ok, why = ask_cov(slot_rec(ran, third), slot_stub("s", build, finish))
    assert ok is (want is True) and (want is True or want in why), (build, finish, ran, third, ok, why)
# a build plan that does not read credits nothing, a small lane keeps main's rule, and `pair` reads no second plan
ok, why = ask_cov(slot_rec("reviewer"), slot_stub("u", "pair", "reviewer", unread=True))
assert not ok and "did not read" in why, (ok, why)
ok, why = ask_cov(slot_rec("reviewer", True), slot_stub("sm", "reviewer", "reviewer", lane="small"))
assert not ok and "third-reader never" in why, (ok, why)
both = slot_stub("p", "pair", "pair")
assert ask_cov(slot_rec("both"), both)[0] and not both.with_suffix(".calls").exists()
# a one-reader build credited here travels with its readers, so a host whose limit says `pair` refuses it
one_rec = slot_rec("reviewer")
os.environ["BUILD_REVIEW_GATE"] = str(slot_stub("t", "reviewer", "pair"))
one_rec["coverage"] = br_mod.coverage(str(wt_c), "main", record=one_rec)
os.environ.pop("BUILD_REVIEW_GATE")
assert one_rec["coverage"].get("kept_reader") == "reviewer", one_rec["coverage"]
ok, why = ask_cov(lr_mod.landing_record(one_rec), both)
assert not ok and "plan names two readers" in why, (ok, why)
# --handoff: the kept reader beside a third reader stands, the dropped one beside it does not
for name, labels, refused in (("ho3", "reviewer,third-reader", False), ("ho4", "code-reviewer,third-reader", True)):
    wt_h, hh = mk_wt("wt-tr-s1-" + name, "claude/laptop/2026-12-26-trs1-" + name)
    with rg_log.open("a") as fh:
        fh.write(json.dumps({"ts": now_iso, "project": "repo", "branch": "claude/laptop/2026-12-26-trs1-" + name,
                             "phase": "build", "head": hh, "merge_id": "m-trs1-" + name, "items": []}) + "\n")
    gate = {"BUILD_REVIEW_GATE": str(slot_stub("h", "reviewer", "pair"))}
    run_br("tr-s1-" + name, "round", str(wt_h), "--found", "0", "--fixed", "0", "--check", "green", "--reviewers", labels, env_extra=gate)
    run_br("tr-s1-" + name, "end", str(wt_h), "--outcome", "clean", env_extra=gate)
    ho = run_br("tr-s1-other", "covers", str(wt_h), "--handoff", ok=False, env_extra=gate)
    assert ("third-reader never" in ho.stdout + ho.stderr) is refused and (ho.returncode == 0) is not refused, (labels, ho)
print("tr_s1_br_ok")
PY
check "$(python3 "$T/tr-s1-br.py" "$BR_FULL" "$B/build-review" "$B/../lib/third_reader.py" "$T/repo" "$T" "$TR_S1_OV")" "tr_s1_br_ok" \
  "third-reader S1: canonical rnd[third_reader], ledger slot, covers() and oversight_refusal() guard"

echo "== refusals"
out=$(br show "$T/nowhere"); check "$?" "2" "a path that is no checkout: exit 2"
has "$out" "is no git checkout" "  saying so"
out=$(br round "$W" --found -1 --fixed 0); check "$?" "2" "a negative count: a usage error"
out=$(env -u CLAUDE_CODE_SESSION_ID "$B/build-review" round "$W" --found 0 --fixed 0 --check green 2>&1); check "$?" "2" "no session id: refused, never read as one shared session"
has "$out" "no CLAUDE_CODE_SESSION_ID" "  saying so"
fi   # part 2

echo
[ "$fails" -eq 0 ] && echo "all passed" || echo "$fails failed"
[ "$fails" -eq 0 ]

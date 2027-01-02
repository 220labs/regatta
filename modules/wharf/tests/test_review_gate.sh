#!/usr/bin/env bash
# Tests for wharf's review-gate — a fake `claude` on PATH, a localhost fake of Jev, scratch repos
# and a scratch week; no network, no model call, no real key. (The reviewer agents' pair cases
# stay with the agents until they join this module.)
#   bash modules/wharf/tests/test_review_gate.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
M="$(cd "$(dirname "$0")/.." && pwd)"   # the wharf module
B="$M/bin"
GATE="$M/../regatta/bin/gate"            # the core's
T=$(mktemp -d); T=$(cd "$T" && pwd -P)
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
for v in $(env | sed -n 's/^\(GATE_[A-Z0-9_]*\)=.*/\1/p'); do unset "$v"; done   # the caller's overrides
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID   # attended cases by default; unattended cases set them explicitly
# The config dir: the caller's when it names one (an overlay's private values and its legacy
# checkout, where usage-report and tier_check are found until plumb moves), else a scratch one
# naming a guarded repo of its own. The core is the one beside this module.
if [ -z "${REGATTA_CONFIG:-}" ]; then
  export REGATTA_CONFIG="$T/regatta-config"; mkdir -p "$(cfg_own regatta)"; echo notes-vault > "$(cfg_own regatta/guarded)"
fi
export REGATTA_CONFIG; unset REGATTA_HOME REGATTA_LEGACY
export CLAUDE_CONFIG_DIR="$T/claude-config"   # no plugin registry but the suite's own
core() { python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import common; $1" "$M/../regatta/hooks"; }
GUARD=$(core 'print((common.guarded_repos() + ("",))[0])')
[ -n "$GUARD" ] || { GUARD=$(core 'from pathlib import Path; print(Path(common.config_line("regatta/guarded") or "").name)'); }
# a caller's config that names no guarded repo (a CI job's empty one, REGATTA_CONFIG=$(mktemp -d)):
# a copy of it naming one of its own, as without a config — else the guarded cases ran on "" and
# failed on a CI runner (suites-host, 2026-10-20). An overlay's always names one (OVERLAY_KEYS).
# The copy follows a linked root and keeps the links inside it: drop the copy's `guarded` first, so the write never lands in a link's
# target. It leaves out wharf/transcripts/, the transcript mirror's pull of the other Macs on the dream host
# (TODO.md [transcript-mirror-live] item 0).
if [ -z "$GUARD" ]; then
  mkdir -p "$T/regatta-config"; python3 -c 'import os, shutil, sys
s, d = sys.argv[1:3]
w = os.path.join(os.path.realpath(s), "wharf")
shutil.copytree(s, d, symlinks=True, dirs_exist_ok=True, ignore=lambda p, n: ["transcripts"] if os.path.realpath(p) == w and "transcripts" in n else [])' "$REGATTA_CONFIG" "$T/regatta-config" 2>/dev/null
  mkdir -p "$T/regatta-config/regatta"; rm -f "$T/regatta-config/regatta/guarded"
  echo notes-vault > "$T/regatta-config/regatta/guarded"
  export REGATTA_CONFIG="$T/regatta-config"; GUARD=notes-vault
fi
TC=$(core 'print(common.tool("tier_check.py") or "")')   # plumb's (G7): the week cases need it
UR=$(core 'print(common.tool("usage-report") or "")')    # …and the data-folder case
# The table: the four review-gate rows, as an overlay's table carries them (the core ships none).
cat > "$T/table.json" <<'EOF'
{"defaults": {"claude": {"model": "opus"}, "jev": {"model": "jev-latest", "threshold": 0.5}},
 "sites": {"review-gate.merge": {"kind": "generate", "provider": "claude", "effort": "medium", "when_off": "skip", "model": "claude-opus-5-5"},
           "review-gate.same-shadow": {"kind": "classify", "provider": "jev", "batch": 1, "when_off": "skip"},
           "review-gate.reviewer": {"kind": "review", "provider": "claude"},
           "review-gate.code-review": {"kind": "review", "provider": "claude"}}}
EOF
export GATE_TABLE="$T/table.json"   # bin/gate reads this, except where a case names a scratch copy
fails=0
# BSD and GNU sed disagree on `-i ''` (GNU takes '' as the script and the real script as a file name); `-i.bak` and a rm work on both.
lacks() { broke lacks "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }

# ---------- plan ----------
python3 "$M/tests/test_review_lane.py" || fails=$((fails+1))
# the floors (overhead-roi S5): every overhead dial at its loosest on a scratch config, each gate still refusing
python3 "$M/tests/test_floors.py" || fails=$((fails+1))
mkrepo() {  # mkrepo DIR LINES — main holds old.py (300 lines); HEAD deletes it and adds LINES lines
  git init -q -b main "$1"
  python3 -c "import sys; open(sys.argv[1]+'/old.py','w').write('y = 2\n' * 300)" "$1"
  git -C "$1" add -A && git -C "$1" -c user.email=t@t -c user.name=t commit -q -m init
  git -C "$1" checkout -q -b claude/x
  git -C "$1" rm -q old.py
  python3 -c "import sys; open(sys.argv[1]+'/f.py','w').write('x = 1\n' * int(sys.argv[2]))" "$1" "$2"
  git -C "$1" add -A && git -C "$1" -c user.email=t@t -c user.name=t commit -q -m add
}
week() {  # week PERCENT [RESET_IN_DAYS=1 [SAMPLED_DAYS_AGO=0]] — reset in 1 day: pace 85.7% (hour 144)
  python3 - "$1" "${2:-1}" "${3:-0}" > "$T/claude.json" <<'EOF'
import json, sys, datetime as dt
r = dt.datetime.fromtimestamp(1_800_000_000 + 86400 * float(sys.argv[2]), dt.timezone.utc).isoformat()
print(json.dumps({"cachedUsageUtilization": {"fetchedAtMs": int((1_800_000_000 - 86400 * float(sys.argv[3])) * 1000), "utilization": {"limits": [
    {"kind": "weekly_all", "percent": float(sys.argv[1]), "resets_at": r}]}}}))
EOF
}
export CLAUDE_TIER_CLAUDE_JSON="$T/claude.json" CLAUDE_TIER_APP_HISTORY="$T/none.json" CLAUDE_TIER_NOW=1800000000
# no fleet reading (tier_check's room_elsewhere): the week cases judge this login alone, as with every login out;
# the room case below names a file of rows
export CLAUDE_TIER_ACCOUNTS_JSON="$T/no-fleet.json"
plan() { python3 "$B/review-gate" plan --repo "$1" --json | python3 -c "import json,sys; p=json.load(sys.stdin); print(p['tier'], p['budget'], p['reviewer']['agent'], p['code_review']['args'])"; }
for n in 50 149 150 1499 1500; do mkrepo "$T/r$n" $n; done
mkrepo "$T/rmix" 140 >/dev/null; mkdir -p "$T/rmix/tests"; python3 -c 'import sys,pathlib; pathlib.Path(sys.argv[1]).write_text("x = 1\n"*390)' "$T/rmix/tests/test_t.py"
git -C "$T/rmix" add tests && git -C "$T/rmix" commit -qm "tests"
mkrepo "$T/rtmed" 140 >/dev/null; mkdir -p "$T/rtmed/tests"; python3 -c 'import sys,pathlib; pathlib.Path(sys.argv[1]).write_text("x = 1\n"*400)' "$T/rtmed/tests/test_t.py"
git -C "$T/rtmed" add tests && git -C "$T/rtmed" commit -qm "400 test"
mkrepo "$T/rmaxmed" 1499 >/dev/null; mkdir -p "$T/rmaxmed/tests"; python3 -c 'import sys,pathlib; pathlib.Path(sys.argv[1]).write_text("x = 1\n"*3999)' "$T/rmaxmed/tests/test_t.py"
git -C "$T/rmaxmed" add tests && git -C "$T/rmaxmed" commit -qm "3999 test"
mkrepo "$T/rtxhigh" 10 >/dev/null; mkdir -p "$T/rtxhigh/tests"; python3 -c 'import sys,pathlib; pathlib.Path(sys.argv[1]).write_text("x = 1\n"*4000)' "$T/rtxhigh/tests/test_t.py"
git -C "$T/rtxhigh" add tests && git -C "$T/rtxhigh" commit -qm "4000 test"
mkrepo "$T/rdoccode" 140 >/dev/null; mkdir -p "$T/rdoccode/docs"; python3 -c 'import sys,pathlib; pathlib.Path(sys.argv[1]).write_text("x\n"*11)' "$T/rdoccode/docs/tests-guide.md"
git -C "$T/rdoccode" add docs && git -C "$T/rdoccode" commit -qm "tests-guide.md"
if [ -z "$TC" ]; then
echo "the week cases: skipped, tier_check not installed (G7) — the absent case is below"
else
week 50
check "$(plan "$T/r50")"      "small normal reviewer-high high main...HEAD"    "50 lines: high + CR high"
check "$(plan "$T/r149")"     "small normal reviewer-high high main...HEAD"    "149 code lines: still small"
check "$(plan "$T/rmix")"     "small normal reviewer-high high main...HEAD"    "140 code + 390 test lines: small"
check "$(plan "$T/r150")"     "medium normal reviewer-high xhigh main...HEAD"  "150 code lines: high + CR xhigh"
check "$(plan "$T/rtmed")"    "medium normal reviewer-high xhigh main...HEAD"  "400 test lines: medium"
check "$(plan "$T/rdoccode")" "medium normal reviewer-high xhigh main...HEAD"  "docs/tests-guide.md counts as code (140 + 11 = 151): medium"
check "$(plan "$T/r1499")"    "medium normal reviewer-high xhigh main...HEAD"  "1,499 code lines: still medium"
check "$(plan "$T/rmaxmed")"  "medium normal reviewer-high xhigh main...HEAD"  "1,499 code + 3,999 test lines: not xhigh"
check "$(plan "$T/r1500")"    "large normal reviewer xhigh main...HEAD"        "1,500 code lines: xhigh + CR xhigh"
check "$(plan "$T/rtxhigh")"  "large normal reviewer xhigh main...HEAD"        "4,000 test lines: xhigh"
week 85
check "$(plan "$T/r1500")"    "large tight reviewer xhigh main...HEAD"         "tight week: top tier never lowered (work-sizing S3, R6)"
check "$(plan "$T/r150")"     "medium tight reviewer-high xhigh main...HEAD"   "tight week: middle tier unchanged"
week 92
check "$(plan "$T/r1500")"    "large lowest reviewer xhigh main...HEAD"        "lowest week: top tier never lowered (R6)"
check "$(plan "$T/r150")"     "medium lowest reviewer-high xhigh main...HEAD"  "lowest week: middle tier never lowered (R6)"
printf '[{"label":"acct-room","provider":"claude","home":"%s/acct-room","here":true,"eligible":true}]' "$T" > "$T/fleet-room.json"
check "$(CLAUDE_TIER_ACCOUNTS_JSON="$T/fleet-room.json" plan "$T/r1500")" "large normal reviewer xhigh main...HEAD" \
  "a lowest week on this login while another login has room: budget reads normal (the owner, 2026-11-18)"
week 85
check "$(CLAUDE_TIER_ACCOUNTS_JSON="$T/fleet-room.json" plan "$T/r1500")" "large normal reviewer xhigh main...HEAD" "  a tight one too"
check "$(CLAUDE_TIER_ACCOUNTS_JSON="$T/fleet-room.json" python3 "$B/review-gate" plan --repo "$T/r1500" | grep -c 'normal — this login only; acct-room has room')" 1 \
  "  and the plan says which login has room"
week 92
python3 -c "import json; print(json.dumps({'cachedUsageUtilization': {'fetchedAtMs': 1800000000000, 'utilization': {'limits': [{'kind': 'weekly_all', 'percent': 85.0}]}}}))" > "$T/claude.json"
check "$(plan "$T/r1500")"    "large tight reviewer xhigh main...HEAD"         "no reset time: 80% reading still marks budget tight without lowering effort (R6)"
rm -f "$T/claude.json"
check "$(plan "$T/r1500")"    "large normal reviewer xhigh main...HEAD"        "no week reading: normal tiers"
check "$(git -C "$T/r50" diff --shortstat main...HEAD | grep -c '300 deletions')" "1" "fixture: 300 lines deleted on the branch"
check "$(plan "$T/r50")" "small normal reviewer-high high main...HEAD"       "deletions do not count (D7): +50 −300 is small"
week 45 5
check "$(plan "$T/r1500")" "large tight reviewer xhigh main...HEAD"         "10 points over pace (45% at 28.6%): marks tight, effort unchanged (R6)"
week 92 5 3
check "$(plan "$T/r1500")" "large normal reviewer xhigh main...HEAD"        "a reading from before this week's reset is ignored"
week 50
python3 "$B/review-gate" plan --repo "$T/r50" > "$T/plan.txt" 2>&1
has "$T/plan.txt" "sampled 0.0 h ago" "plan prints the reading's age"
fi
python3 "$B/review-gate" plan --repo "$T/r50" > "$T/plan.txt" 2>&1
has "$T/plan.txt" "tiers: 150/400 and 1,500/4,000" "plan prints the translated review-tiers boundaries (work-sizing S3)"
has "$T/plan.txt" "band v1 lt100, split lt100 (split cuts: lt100 < 150/400, lt300 < 450/1,200, lt1000 < 1,500/4,000, ge1000 >= 1,500/4,000)" "  and the translated operational band boundaries"
check "$(python3 "$B/review-gate" limit wharf/review-tiers)" "one=100,xhigh=1000" "limit trial read prints the raw stored value"
check "$(python3 "$B/review-gate" limit wharf/review-tiers --translated)" "one=150/400,xhigh=1,500/4,000" "  and --translated prints 150/400 and 1,500/4,000"
python3 "$B/review-gate" plan --repo "$T/r50" --base nosuchbase > "$T/plan2.txt" 2>&1
has "$T/plan2.txt" "⚠ git diff nosuchbase...HEAD failed" "a failed diff is said, not read as 0 lines"
has "$T/plan2.txt" "size: unknown (counts unread) → unknown tier" "  and prints unknown size/tier rather than 0 lines"
check "$(python3 "$B/review-gate" plan --repo "$T/r50" --base nosuchbase --json | python3 -c "import json,sys; p=json.load(sys.stdin); print(p['inserted'], p['tier'], p['reviewer']['agent'], p['code_review']['agent'], p['review_road']['why'])")" \
  "None unknown reviewer code-reviewer unread" "  and plans full top-tier review on missing counts"
mkrepo "$T/own" 150 >/dev/null; mkdir -p "$T/own/.claude/agents" && : > "$T/own/.claude/agents/reviewer.md"
[ -n "$TC" ] && week 50
check "$(plan "$T/own")" "medium normal reviewer xhigh main...HEAD"         "project's own reviewer, no -high twin: its own"

# the path rule (autofinish-exclude S5): a path on the BASE's list is the top tier at any size
gated() {  # gated DIR KEY — main lists hooks/ under KEY; the branch adds one line to hooks/h.py and 10 to f.py
  git init -q -b main "$1"; mkdir -p "$1/.claude" "$1/hooks"
  printf '{"%s": ["hooks/"]}\n' "$2" > "$1/.claude/workflow.json"; echo 'a = 1' > "$1/hooks/h.py"
  git -C "$1" add -A && git -C "$1" -c user.email=t@t -c user.name=t commit -q -m init
  git -C "$1" checkout -q -b claude/x; echo 'b = 2' >> "$1/hooks/h.py"
  python3 -c "import sys; open(sys.argv[1]+'/f.py','w').write('x = 1\n' * 10)" "$1"
  git -C "$1" add -A && git -C "$1" -c user.email=t@t -c user.name=t commit -q -m add
}
gated "$T/g1" autofinish_exclude; gated "$T/g2" review_xhigh
[ -n "$TC" ] && week 50
check "$(plan "$T/g1")" "small normal reviewer xhigh main...HEAD"           "a one-line change to a listed path: xhigh + CR xhigh"
check "$(plan "$T/g2")" "small normal reviewer xhigh main...HEAD"           "  review_xhigh counts as the list does (class 3 after S6)"
python3 "$B/review-gate" plan --repo "$T/g1" > "$T/plan5.txt" 2>&1
has "$T/plan5.txt" "path: hooks/h.py is on the base's gated lists" "  plan names the path"
check "$(plan "$T/r50")" "small normal reviewer-high high main...HEAD"      "  no workflow.json on the base: the size rule alone"
gated "$T/g4" in_place   # no-typed-finish: in_place lands unattended now, so its review is the top tier
check "$(plan "$T/g4")" "small normal reviewer xhigh main...HEAD"           "  in_place counts as the list does (no road holds it since 2026-12-05)"
lanecr() { python3 "$B/review-gate" plan --repo "$1" --json | python3 -c "import json,sys; p=json.load(sys.stdin); print(p['lane']['name'], p['code_review']['agent'])"; }
check "$(lanecr "$T/g1")" "full code-reviewer"                                "  a listed path keeps the full lane and the code reviewer"
check "$(lanecr "$T/g4")" "full code-reviewer"                                "  in_place too: the full lane, never the small lane's one reviewer"
git init -q -b main "$T/g5"; mkdir -p "$T/g5/.claude" "$T/g5/hooks"   # a list entry spelled ./hooks/ names hooks/
printf '{"autofinish_exclude": ["./hooks/"]}\n' > "$T/g5/.claude/workflow.json"; echo 'a = 1' > "$T/g5/hooks/h.py"
git -C "$T/g5" add -A && git -C "$T/g5" -c user.email=t@t -c user.name=t commit -q -m init
git -C "$T/g5" checkout -q -b claude/x; echo 'b = 2' >> "$T/g5/hooks/h.py"
git -C "$T/g5" -c user.email=t@t -c user.name=t commit -qam add
check "$(plan "$T/g5")" "small normal reviewer xhigh main...HEAD"           "  a ./ entry names the same path"
git init -q -b main "$T/g6"; mkdir -p "$T/g6/.claude" "$T/g6/hooks"
printf '{"autofinish_exclude": ["hooks/"]}\n' > "$T/g6/.claude/workflow.json"; echo 'a = 1' > "$T/g6/hooks/h.py"
git -C "$T/g6" add -A && git -C "$T/g6" -c user.email=t@t -c user.name=t commit -q -m init
git -C "$T/g6" checkout -q -b claude/x; echo 'b = 2' > "$T/g6/hooks/a\"b.py"
git -C "$T/g6" add -A && git -C "$T/g6" -c user.email=t@t -c user.name=t commit -q -m quoted
check "$(plan "$T/g6")" "small normal reviewer xhigh main...HEAD"           "  a C-quoted path under a listed folder: still the top tier (-z)"
gated "$T/glaunch" nothing_listed   # the launcher's own repo: bin/autofinish's gates, which its list does not repeat
check "$(AUTOFINISH_LAUNCHER=glaunch plan "$T/glaunch")" "small normal reviewer xhigh main...HEAD" "  the launcher's own gates (hooks/) are the top tier in the launcher's repo"
check "$(AUTOFINISH_LAUNCHER=elsewhere plan "$T/glaunch")" "small normal reviewer-high high main...HEAD" "  and only there"
# coding-scope S2: launcher_repo reads the compiled path in wharf-runs' claude-host.c, never launcher-bin or overlay_root
mkdir -p "$T/s2-cfg/regatta" "$T/s2-cfg/wharf-runs" "$T/s2-src"
printf 'owner\n' > "$T/s2-cfg/regatta/owner"; printf 'g\n' > "$T/s2-cfg/regatta/guarded"
: > "$T/s2-cfg/regatta/orca-deny"; printf '%s/logs\n' "$T" > "$T/s2-cfg/regatta/log-dir"; printf '%s/proj\n' "$T" > "$T/s2-cfg/regatta/projects"
printf '%s/regatta-overlay\n' "$T" > "$T/s2-cfg/regatta/overlay"
printf '%s/wrong-repo/bin\n' "$T" > "$T/s2-cfg/wharf-runs/launcher-bin"
printf 'static const char *p = "%%s/projects/layer-box/bin/%%s";\n' > "$T/s2-src/claude-host.c"
for rname in layer-box regatta-overlay wrong-repo; do
  git init -q -b main "$T/$rname"; mkdir -p "$T/$rname/bin"
  printf '#!/bin/sh\necho old\n' > "$T/$rname/bin/autofinish"
  git -C "$T/$rname" add -A && git -C "$T/$rname" -c user.email=t@t -c user.name=t commit -q -m init
  git -C "$T/$rname" checkout -q -b claude/x
  printf '#!/bin/sh\necho new\n' > "$T/$rname/bin/autofinish"
  git -C "$T/$rname" -c user.email=t@t -c user.name=t commit -qam edit
done
check "$(unset AUTOFINISH_LAUNCHER AUTOFINISH_LANDER; REGATTA_CONFIG="$T/s2-cfg" AUTOFINISH_LAUNCHER_SOURCE="$T/s2-src/claude-host.c" plan "$T/layer-box")" \
  "small normal reviewer xhigh main...HEAD" "  after a flip, a layer branch editing bin/autofinish still gets top tier from claude-host.c (coding-scope S2)"
check "$(unset AUTOFINISH_LAUNCHER AUTOFINISH_LANDER; REGATTA_CONFIG="$T/s2-cfg" AUTOFINISH_LAUNCHER_SOURCE="$T/s2-src/claude-host.c" plan "$T/regatta-overlay")" \
  "small normal reviewer-high high main...HEAD" "  the flipped overlay marker never moves LAUNCHER_GATES onto regatta-overlay"
check "$(unset AUTOFINISH_LAUNCHER AUTOFINISH_LANDER; REGATTA_CONFIG="$T/s2-cfg" AUTOFINISH_LAUNCHER_SOURCE="$T/s2-src/claude-host.c" plan "$T/wrong-repo")" \
  "small normal reviewer-high high main...HEAD" "  nor does a wharf-runs/launcher-bin edit move LAUNCHER_GATES"
# D2-C (S8): regatta-overlay's bootstrap.sh, .claude/workflow.json and .github/workflows/ get top tier via autofinish_exclude
git init -q -b main "$T/ov-d2c"; mkdir -p "$T/ov-d2c/.claude" "$T/ov-d2c/.github/workflows"
printf '{"autofinish_exclude": ["board-keys", "bootstrap.sh", ".claude/workflow.json", ".github/workflows/", "values", "links", "repos.json", "settings/"]}\n' > "$T/ov-d2c/.claude/workflow.json"
printf '#!/bin/bash\nexec regatta overlay "$@"\n' > "$T/ov-d2c/bootstrap.sh"
printf 'name: ci\n' > "$T/ov-d2c/.github/workflows/check.yml"
git -C "$T/ov-d2c" add -A && git -C "$T/ov-d2c" -c user.email=t@t -c user.name=t commit -q -m init
for f in bootstrap.sh .claude/workflow.json .github/workflows/check.yml; do
  git -C "$T/ov-d2c" checkout -q -B "claude/ov-$(basename "$f")" main
  printf '# edit\n' >> "$T/ov-d2c/$f"
  git -C "$T/ov-d2c" -c user.email=t@t -c user.name=t commit -qam "edit $f"
  check "$(unset AUTOFINISH_LAUNCHER AUTOFINISH_LANDER; REGATTA_CONFIG="$T/s2-cfg" AUTOFINISH_LAUNCHER_SOURCE="$T/s2-src/claude-host.c" plan "$T/ov-d2c")" \
    "small normal reviewer xhigh main...HEAD" "  D2-C: overlay $f gets top tier through autofinish_exclude"
done
gated "$T/g3" nothing_listed   # main lists nothing; a linked branch worktree's own workflow.json never gates hooks/
git -C "$T/g3" worktree add -q -b claude/x-wt "$T/g3-wt" HEAD
printf '{"autofinish_exclude": ["hooks/"]}\n' > "$T/g3-wt/.claude/workflow.json"
check "$(plan "$T/g3-wt")" "small normal reviewer-high high main...HEAD"   "  the base's list, never a branch worktree's: listed there alone is the size rule"
printf '{"autofinish_exclude": ["hooks/"]}\n' > "$T/g3/.claude/workflow.json"
git -C "$T/g3" -c user.email=t@t -c user.name=t commit -qam list
check "$(python3 "$B/review-gate" plan --repo "$T/g3" --json | python3 -c "import json,sys; p=json.load(sys.stdin); print(p['gated'], p['lane']['floor'], p['review_road']['why'])")" \
  "None .claude/workflow.json floor" "  committing workflow.json leaves hooks/ off base's gated list while workflow.json hits the floor"
check "$(plan "$T/g3")" "small normal reviewer xhigh main...HEAD"          "  and .claude/workflow.json's floor plans xhigh effort"
# ev26-allowlist-floor: a new file and its own line on the publish list take the size tier; every other change to
# the lists keeps the floor. In the core's layout (every judge there), and in a repo without it at the end
alrepo() {  # alrepo DIR CORE — main lists two files and keeps private.py off the list
  git init -q -b main "$1"; mkdir -p "$1/.claude" "$1/.helloworld" "$1/hooks"
  printf '{"autofinish_exclude": [".helloworld/", "hooks/"], "autofinish_leaks": [".helloworld/"]}\n' > "$1/.claude/workflow.json"
  printf '# what goes public\nREADME.md\nold.py\n' > "$1/.helloworld/allowlist.txt"
  printf 'README.md:a word\n' > "$1/.helloworld/exemptions.txt"; echo 'a = 1' > "$1/hooks/h.py"
  echo 'a word' > "$1/README.md"; echo 'old = 1' > "$1/old.py"
  python3 -c "import sys; open(sys.argv[1], 'w').write(''.join('private_%d = %d\n' % (i, i * 7) for i in range(40)))" "$1/private.py"
  if [ "$2" = core ]; then
    python3 - "$1" "$M/../regatta/hooks" <<'PY'
import pathlib, sys
sys.path.insert(0, sys.argv[2])
from path_classes import JUDGES
for name in list(JUDGES) + ["modules/regatta/hooks/common.py"]:
    p = pathlib.Path(sys.argv[1], name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("")
PY
  fi
  git -C "$1" add -A && git -C "$1" -c user.email=t@t -c user.name=t commit -q -m init
}
alnew() { git -C "$AL" checkout -qB claude/x main; }   # a fresh branch off main
alset() { printf '%b' "$1" > "$AL/.helloworld/allowlist.txt"; }
alfile() { echo "new = '$1'" > "$AL/$1"; }
alwhy() {  # commit what stands, then: why, both readers' efforts, floor, gated, judge
  git -C "$AL" add -A && git -C "$AL" -c user.email=t@t -c user.name=t commit -q -m change
  python3 "$B/review-gate" plan --repo "$AL" --json | python3 -c "import json,sys; p=json.load(sys.stdin); r=p['review_road']; print(r['why'], p['reviewer']['effort'], p['code_review']['level'], r['floor'], r['gated'], p['lane']['judge'])"
}
ALF=".helloworld/allowlist.txt"; ALBASE='# what goes public\nREADME.md\nold.py\n'
ALON="floor xhigh xhigh $ALF $ALF $ALF"
AL="$T/al-core"; alrepo "$AL" core
alnew; alfile new.py; alset "${ALBASE}new.py\n"
check "$(alwhy)" "gated high high None $ALF $ALF"             "a new file and its own line on the publish list: its size tier, still gated"
check "$(lanecr "$AL")" "full code-reviewer"                   "  both readers stay, never the small lane"
alnew; alfile new.py; alfile two.py; alset "# what goes public\nREADME.md\n\n# the new ones\nnew.py\nold.py\ntwo.py\n"
check "$(alwhy)" "gated high high None $ALF $ALF"             "  two new files, a blank line and a comment: the same"
alnew; alfile new.py; python3 -c "import sys; open(sys.argv[1]+'/new.py','w').write(''.join('n%d = 1\n' % i for i in range(200)))" "$AL"; alset "${ALBASE}new.py\n"
check "$(alwhy)" "gated high xhigh None $ALF $ALF"            "  200 lines of it: the medium tier"
alnew; alset "${ALBASE}private.py\n"
check "$(alwhy)" "$ALON"                                       "  listing a file main has: the floor"
alnew; alfile new.py; alset "${ALBASE}new.py\nprivate.py\n"
check "$(alwhy)" "$ALON"                                       "  a new file listed beside a file main has: the floor"
alnew; echo 'private_40 = 1' >> "$AL/private.py"; alset "${ALBASE}private.py\n"
check "$(alwhy)" "$ALON"                                       "  listing a file the branch edits: the floor"
alnew; git -C "$AL" mv private.py new.py; echo 'more = 1' >> "$AL/new.py"; alset "${ALBASE}new.py\n"
check "$(alwhy)" "$ALON"                                       "  listing a renamed private file: the floor"
alnew; cp "$AL/private.py" "$AL/new.py"; echo 'more = 1' >> "$AL/new.py"; alset "${ALBASE}new.py\n"
check "$(alwhy)" "$ALON"                                       "  listing a copy of a private file the branch leaves alone: the floor"
git -C "$AL" config diff.renames false; git -C "$AL" config diff.renameLimit 1
alnew; cp "$AL/private.py" "$AL/new.py"; echo 'more = 1' >> "$AL/new.py"; alfile two.py; alset "${ALBASE}new.py\n"
check "$(alwhy)" "$ALON"                                       "    whatever the login's git config says of renames and their limit"
git -C "$AL" config --unset diff.renames; git -C "$AL" config --unset diff.renameLimit
alnew; alfile late.py; alset "${ALBASE}late.py\n"; git -C "$AL" add -A; git -C "$AL" -c user.email=t@t -c user.name=t commit -q -m late
git -C "$AL" checkout -q main; echo 'late = 1' > "$AL/late.py"; git -C "$AL" add -A; git -C "$AL" -c user.email=t@t -c user.name=t commit -q -m "main has it now"
git -C "$AL" checkout -q claude/x; echo 'more = 1' >> "$AL/late.py"
check "$(alwhy)" "$ALON"                                       "  a file main took under the same name since the fork: the floor"
alnew; git -C "$AL" checkout -q main; python3 -c "import sys; open(sys.argv[1], 'w').write(''.join('since_%d = %d\n' % (i, i * 3) for i in range(40)))" "$AL/since.py"
git -C "$AL" add -A; git -C "$AL" -c user.email=t@t -c user.name=t commit -q -m "main gains a file"
git -C "$AL" checkout -q claude/x; git -C "$AL" show main:since.py > "$AL/new.py"; alset "${ALBASE}new.py\n"
check "$(alwhy)" "$ALON"                                       "  a copy of a file main gained since the fork: the floor"
alnew; git -C "$AL" checkout -q main; git -C "$AL" rm -q since.py; git -C "$AL" -c user.email=t@t -c user.name=t commit -q -m "main drops it"
git -C "$AL" checkout -q claude/x; cp "$AL/since.py" "$AL/new.py"; alset "${ALBASE}new.py\n"
check "$(alwhy)" "$ALON"                                       "  a copy of a file main dropped since the fork: the floor"
alnew; alset "${ALBASE}# a note\n\n"
check "$(alwhy)" "$ALON"                                       "  a comment and a blank line that list nothing: the floor"
alnew; alset '# what goes public\nREADME.md\n'
check "$(alwhy)" "$ALON"                                       "  removing a line: the floor"
alnew; alfile new.py; alset '# what goes public\nREADME.md\nnew.py\n'
check "$(alwhy)" "$ALON"                                       "  a new file listed in another's place: the floor"
alnew; alfile new.py; alset "${ALBASE}new.py\n# note\fprivate.py\n"
check "$(alwhy)" "$ALON"                                       "  a file main has behind a form feed in a comment, a line of its own to helloworld: the floor"
alnew; alfile new.py; alset "${ALBASE}new.py\ngone.py\n"
check "$(alwhy)" "$ALON"                                       "  a listed name the diff does not add: the floor"
alnew; alfile new.py; alset "${ALBASE}new.py\n"; chmod +x "$AL/$ALF"
check "$(alwhy)" "$ALON"                                       "  the list's own mode changed too: the floor"
alnew; echo 'README.md:another word' >> "$AL/.helloworld/exemptions.txt"
check "$(alwhy)" "floor xhigh xhigh .helloworld/exemptions.txt .helloworld/exemptions.txt .helloworld/exemptions.txt" "  editing exemptions.txt: the floor"
alnew; alfile new.py; alset "${ALBASE}new.py\n"; echo 'README.md:another word' >> "$AL/.helloworld/exemptions.txt"
check "$(alwhy)" "floor xhigh xhigh .helloworld/exemptions.txt $ALF $ALF" "  a new file and its line beside it: the floor, by exemptions.txt"
alnew; alfile new.py; alset "${ALBASE}new.py\n"; echo 'x = 1' >> "$AL/modules/wharf/bin/review-gate"
check "$(alwhy)" "floor xhigh xhigh modules/wharf/bin/review-gate $ALF $ALF" "  beside a judge: the floor, by the judge"
AL="$T/al-plain"; alrepo "$AL" plain
alnew; alfile new.py; alset "${ALBASE}new.py\n"
check "$(alwhy)" "gated high high None $ALF $ALF"             "  a repo without the core's judges: a new file's line takes its size tier too"
alnew; alfile new.py; alset "${ALBASE}new.py\n"; echo 'b = 2' >> "$AL/hooks/h.py"
check "$(alwhy)" "floor xhigh xhigh hooks/h.py $ALF $ALF"      "    and beside a protected path the floor holds"
git -C "$AL" checkout -q main; mkdir -p "$AL/.claude"; echo '{"review_xhigh": [".helloworld/"]}' > "$AL/.claude/workflow.json"
git -C "$AL" -c user.email=t@t -c user.name=t commit -qam "review_xhigh"
alnew; alfile new.py; alset "${ALBASE}new.py\n"
check "$(alwhy)" "$ALON"                                       "    and review_xhigh keeps the top tier on the list"
git -C "$AL" checkout -q main; echo '{}' > "$AL/.claude/workflow.json"; git -C "$AL" -c user.email=t@t -c user.name=t commit -qam "nothing listed"
alnew; alfile new.py; alset "${ALBASE}new.py\n"
check "$(alwhy)" "size high high None None None"              "    and a list nothing protects is still not gated"
git -C "$AL" checkout -q main; git -C "$AL" worktree add -qb claude/wt "$T/al-wt" main
echo '{"review_xhigh": [".helloworld/"]}' > "$AL/.claude/workflow.json"   # the primary checkout's own restriction, uncommitted
AL="$T/al-wt"; alfile new.py; alset "${ALBASE}new.py\n"
check "$(alwhy)" "$ALON"                                       "    and one the primary checkout alone lists stays on the floor"
if [ -n "$TC" ]; then
week 85
check "$(plan "$T/g2")" "small tight reviewer xhigh main...HEAD"           "  a tight week never lowers a gated path's review effort either (R6)"
week 92
check "$(plan "$T/g2")" "small lowest reviewer xhigh main...HEAD"          "  nor does a lowest week (R6)"
week 50
fi

# the principal rule (principal tier S5): the top tier at any size, held through a tight week, never lowered
# lighthouse's `account` stands in through REVIEW_GATE_ACCOUNT: $T/acct-rc and $T/acct-json are its answer
# to `pick --repo <repo>` (none: exit 4, no registry); its arguments land in $T/acct-args. Under `--room fable`
# it answers as account does when the only login with room lacks Fable room (its plan has none, or its Fable
# week is full): a refusal, exit 3, so a hold that asked Fable room again would route nowhere (principal-s6-close).
# The reasons are account's own strings (judge, off_reason, pick's last resorts)
cat > "$T/account-stub" <<'EOF'
#!/usr/bin/env python3
import os, sys
t = os.environ["T_ACCT"]
open(t + "/acct-args", "w").write(" ".join(sys.argv[1:]))
# the receipt as account's consume_finish_pick reads it: the pipe, not the word
try:
    receipt = os.read(int(os.environ.get("REGATTA_FINISH_PICK_FD", "")), 64).decode()
except (OSError, ValueError):
    receipt = ""
open(t + "/acct-receipt", "w").write(receipt)
a = sys.argv[1:]
if a[:1] != ["pick"] or "--repo" not in a or "--json" not in a or a.index("--repo") + 1 >= len(a):
    print("account: usage", file=sys.stderr); sys.exit(2)
try:
    rc = int(open(t + "/acct-rc").read())
except OSError:
    print("account: no registry", file=sys.stderr); sys.exit(4)
if "--room" in a:
    print('{"account": null, "skipped": [["acct-pro", "no Fable on its plan (pro): --room fable"]]}'); sys.exit(3)
print(open(t + "/acct-json").read())
sys.exit(rc)
EOF
chmod +x "$T/account-stub"; export REVIEW_GATE_ACCOUNT="$T/account-stub" T_ACCT="$T"
planp() { python3 "$B/review-gate" plan --repo "$1" --json ${2:+"$2"} | python3 -c "import json,sys; p=json.load(sys.stdin); print(p['tier'], p['budget'], p['reviewer']['agent'], p['code_review']['args'], (p['principal'] or {}).get('held'), (p['principal'] or {}).get('by'))"; }
if [ -n "$TC" ]; then
week 50
check "$(planp "$T/r50" --principal)"   "small normal reviewer xhigh main...HEAD None --principal"    "--principal: the top tier at 50 lines"
week 85
check "$(planp "$T/r50" --principal)"   "small tight reviewer xhigh main...HEAD tight --principal"    "  a tight week: the top tier held, CR xhigh kept"
check "$(planp "$T/r1500" --principal)" "large tight reviewer xhigh main...HEAD tight --principal"    "  …at 1,500 code lines too, held for principal routing"
check "$(plan "$T/r1500")"              "large tight reviewer xhigh main...HEAD"                      "  the same branch without it: keeps xhigh too (R6), without principal hold"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "principal: --principal → the top tier at any size" "  plan names the rule"
has "$T/plan6.txt" "principal: the week is tight, and the top tier holds — never lowered: run this review from a login with room (\`account pick --repo <repo>\`" "  …and, with no account answer, says to route or wait, never downgrades"
# S6: the hold routes through `account pick --repo`, on pick's own room: both reviews run on Opus (principal-s6-close)
route() { python3 "$B/review-gate" plan --repo "$T/r50" --principal --json | python3 -c "import json,sys; r=json.load(sys.stdin)['principal']['route']; print(r and (r['account'], r['here'], r['waits'], r['reread']))"; }
check "$(route)" "None" "  no account answer (no registry): no route, the plain advice"
check "$(cat "$T/acct-args")" "pick --for finish --repo $T/r50 --json --overdraw" "  …asked with the repo, as a finish, and --overdraw (a landing may be past its bar), never --room fable"
check "$(cat "$T/acct-receipt")" "regatta-finish:account" "  …with the receipt, or account reads a build at the build ceiling and routes off the landing's login"
python3 "$B/review-gate" plan --repo "$T/r50" --principal --phase build --json > /dev/null
check "$(cat "$T/acct-args") [$(cat "$T/acct-receipt")]" "pick --repo $T/r50 --json --overdraw []" "  …a build round's plan asks a plain pick: the band is a landing's"
python3 "$B/review-gate" plan --repo "$T/r50" --principal --phase attended --json > /dev/null
check "$(cat "$T/acct-args") [$(cat "$T/acct-receipt")]" "pick --repo $T/r50 --json --overdraw []" "  …and an attended loop's as a build's"
echo 0 > "$T/acct-rc"; printf '{"account": "acct-spare", "env": {"CLAUDE_CONFIG_DIR": "%s/spare"}, "reason": "week 10%% < 70%% (week ceiling), 5h 10%% ≤ 50%%", "skipped": []}' "$T" > "$T/acct-json"
check "$(route)" "('acct-spare', False, False, False)" "  a login with room that is not this session's: routed there"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "never lowered: routed to acct-spare, a login that has room (week 10% < 70%" "  …the route line names it and why"
has "$T/plan6.txt" "start the finish there: \`env -u CLAUDE_CONFIG_DIR -u CLAUDE_CODE_OAUTH_TOKEN autofinish-run <worktree> --session" "  …and the session starts it there itself, never a profile switch"
lacks "$T/plan6.txt" "account run acct-spare" "    …no hand step for the owner"
printf '{"account": "acct-pro", "env": {"CLAUDE_CONFIG_DIR": "%s/pro"}, "reason": "week 20%% < 70%% (week ceiling), 5h 5%% ≤ 50%%", "skipped": [["acct-main", "week 96%% ≥ 95%% (week ceiling); resets Mon 10:00"]]}' "$T" > "$T/acct-json"
check "$(route)" "('acct-pro', False, False, False)" "  a login without Fable room but with room (no Fable on its plan): routed there, as for any review"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "never lowered: routed to acct-pro, a login that has room (week 20% < 70%" "  …said with its reason"
lacks "$T/plan6.txt" "Fable" "  …and no Fable room asked or named"
printf '{"account": "acct-main", "env": {}, "reason": "limits unknown — the primary runs it rather than nothing", "skipped": [["acct-spare", "limits unknown (no probe answered, none cached)"]]}' > "$T/acct-json"
check "$(route)" "('acct-main', False, False, False)" "  an unread primary, pick's last resort: routed there, as account picks"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "routed to acct-main, a login that runs it unread (limits unknown — the primary runs it rather than nothing)" "  …said as unread, never as a login with room"
lacks "$T/plan6.txt" "has room" "    …no room claimed"
check "$(python3 "$B/review-gate" plan --repo "$T/r50" --principal --json | python3 -c "import json,sys; print(json.load(sys.stdin)['principal']['route']['unread'])")" "True" "    …and the JSON says unread"
printf '{"account": "here", "env": {"CLAUDE_CONFIG_DIR": "%s"}, "reason": "limits unknown — the tenant'"'"'s own login runs it rather than nothing", "skipped": []}' "$CLAUDE_CONFIG_DIR" > "$T/acct-json"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "this session's login here runs it unread (limits unknown — the tenant's own login runs it rather than nothing) — spawn the reviews here" "  this session's own tenant login, unread: spawn here, said as unread"
printf '{"account": "here", "env": {"CLAUDE_CONFIG_DIR": "%s"}, "reason": "room", "skipped": []}' "$CLAUDE_CONFIG_DIR" > "$T/acct-json"
check "$(route)" "('here', True, False, False)" "  the pick is this session's own login: here"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "this session's login here has room (room) — spawn the reviews here" "  …spawn here, said"
printf '{"account": "here", "env": {"CLAUDE_CONFIG_DIR": "%s"}, "reason": "limits unknown — the tenant'"'"'s own login runs it rather than nothing", "skipped": []}' "$CLAUDE_CONFIG_DIR" > "$T/acct-json"
week 92
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "this session's login here runs it unread (limits unknown — the tenant's own login runs it rather than nothing) — spawn the reviews here" "  …a lowest week too: pick's last resort runs, as account picks (the brief), said as unread"
week 85
printf '{"account": "acct-spare", "env": {"CLAUDE_CONFIG_DIR": "%s/spare"}, "skipped": []}' "$T" > "$T/acct-json"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "routed to acct-spare, a login that has room (no reason given)" "  a pick with no reason: said so, never (None)"
check "$(python3 "$B/review-gate" plan --repo "$T/r50" --principal --json | python3 -c "import json,sys; print(json.load(sys.stdin)['principal']['route']['reason'])")" "None" "    …and the JSON keeps it null"
has "$T/plan6.txt" "unattended, stop, naming it: the owner's /finish there lands it, as nothing retries this tip" "  the routed line names the unattended road too"
echo 3 > "$T/acct-rc"; printf '{"account": null, "skipped": [["acct-spare", "5h 80%% > 50%%; resets Mon 14:00"], ["acct-main", "week 96%% ≥ 95%% (week ceiling); resets Thu 10:00"]]}' > "$T/acct-json"
check "$(route)" "(None, False, True, False)" "  no login with room (exit 3): no account, it waits"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "no login has room (acct-spare: 5h 80% > 50%; resets Mon 14:00; acct-main: week 96% ≥ 95% (week ceiling); resets Thu 10:00) — the review waits for the reset each reason names (\`account limits\` names one a reason does not); spawn nothing" "  …the wait line names each login's reason, never only the week's reset"
printf '{"account": null, "skipped": [["registry", "scope x: no run picks a seat until it does"]]}' > "$T/acct-json"
check "$(route)" "(None, False, False, False)" "  a scope with no login (account's own refusal, before any row): no wait"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "no login can take it (registry: scope x: no run picks a seat until it does), and no reset lifts that — fix what it names; spawn nothing" "  …said as that, never a wait"
lacks "$T/plan6.txt" "waits for the reset" "    …no wait promised"
printf '{"account": null, "skipped": [["acct-main", "r50 is on its deny list"], ["acct-spare", "extra usage on: work here may bill past the plan (account pick --allow-overage, attended only)"]]}' > "$T/acct-json"
check "$(route)" "(None, False, False, False)" "  a deny list and extra usage on: no reset lifts either"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "and no reset lifts that" "  …said as that, never a wait"
printf '{"account": null, "skipped": [["acct-main", "extra usage on: work here may bill past the plan (account pick --allow-overage, attended only)"], ["acct-spare", "limits unknown (no probe answered, none cached)"]]}' > "$T/acct-json"
check "$(route)" "(None, False, False, True)" "  an unread login beside one no reset lifts: read once more, not a wait"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "no login could be read with room (acct-main: extra usage on: work here may bill past the plan (account pick --allow-overage, attended only); acct-spare: limits unknown (no probe answered, none cached)) — run \`review-gate plan\` once more, a minute on; if that run prints this line again, stop: a login still unread needs \`account check\`; spawn nothing" "  …said as one more read, then account check: never a loop"
lacks "$T/plan6.txt" "waits for the" "    …and no wait promised"
printf '{"account": null, "skipped": [["acct-main", "extra usage on: work here may bill past the plan (account pick --allow-overage, attended only)"], ["acct-spare", "limits unknown (no window figures)"]]}' > "$T/acct-json"
check "$(route)" "(None, False, False, True)" "  a reading with no window figures: read once more, as account groups it with no reading"
printf '{"account": null, "skipped": [["acct-main", "cooling down until Thu 10:00 (a window locked)"]]}' > "$T/acct-json"
check "$(route)" "(None, False, True, False)" "  a cooldown lifts at its end: a wait, not a refusal for good"
printf '{"account": null, "skipped": [["acct-main", "week 96%% ≥ 95%% (week ceiling); resets Thu 10:00"], ["acct-pro", "limits unknown (no probe answered, none cached)"]]}' > "$T/acct-json"
check "$(route)" "(None, False, True, True)" "  a reset row beside an unread one: both said"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "run \`review-gate plan\` once more, a minute on" "  …the unread login is read once more first: it may have room"
has "$T/plan6.txt" "and the rest wait for their reset" "  …and the reset row waits"
printf '{"account": null, "skipped": [["acct-main", "r50: tenancy does not read and has no last good copy (closed until it reads)"]]}' > "$T/acct-json"
check "$(route)" "(None, False, False, True)" "  a tenancy file that does not read yet: read once more, not a refusal"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "stop: the tenancy file needs \`account refresh --force\` once its drive is mounted, or \`account setup\`" "  …and its fix is account's own, never account check"
printf '{"account": null, "skipped": [["registry", "the registry does not read: no run picks a seat until it does"]]}' > "$T/acct-json"
check "$(route)" "(None, False, False, True)" "  a registry that does not read (mid-write): read once more, not a refusal for good"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "stop: the registry still does not read: settle its write or merge; spawn nothing" "  …its own fix, never account check"
lacks "$T/plan6.txt" "no reset lifts that" "    …never said as a refusal for good"
printf '{"account": null, "skipped": [["tenancy", "node-up tenancy is pending, so every repo is closed to every login until its handover completes"]]}' > "$T/acct-json"
check "$(route)" "(None, False, False, True)" "  a node's pending tenancy handover: read once more, not a refusal for good"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "stop: the node's tenancy handover is pending: retry its \`yard-node up\`; spawn nothing" "  …its own fix"
printf '{"account": null, "skipped": [["acct-main", 5]]}' > "$T/acct-json"
check "$(route)" "(None, False, False, False)" "  a reason that is no string: read as text, the plan never crashes"
printf '{"account": null, "skipped": [["acct-main", 0]]}' > "$T/acct-json"
python3 "$B/review-gate" plan --repo "$T/r50" --principal > "$T/plan6.txt" 2>&1
has "$T/plan6.txt" "(acct-main: 0)" "  a falsy reason is kept as text, never blanked"
printf '{"account": null, "skipped": 7}' > "$T/acct-json"
check "$(route)" "(None, False, False, False)" "  a skipped that is no list: read as none, the plan never crashes"
echo 0 > "$T/acct-rc"; printf '{"account": "acct-spare", "env": "oops", "skipped": []}' > "$T/acct-json"
check "$(route)" "('acct-spare', False, False, False)" "  an env that is no dict: read as none, the plan never crashes"
printf '{"account": "acct-spare", "env": {"CLAUDE_CONFIG_DIR": 5}, "reason": 7, "skipped": []}' > "$T/acct-json"
check "$(route)" "('acct-spare', False, False, False)" "  a config dir or reason that is no string: read as absent"
echo 2 > "$T/acct-rc"; echo '{}' > "$T/acct-json"
check "$(route)" "None" "  an account that refuses some other way: no route, the plain advice"
week 50; rm -f "$T/acct-args"
check "$(planp "$T/r50" --principal | cut -d" " -f6)" "None" "  a normal week holds nothing…"
check "$(test -f "$T/acct-args" && echo asked || echo not)" "not" "  …and asks account nothing"
week 85; rm -f "$T/acct-rc" "$T/acct-json"
week 92
check "$(planp "$T/r1500" --principal)" "large lowest reviewer xhigh main...HEAD lowest --principal"  "  a lowest week: held too"
week 50
fi
check "$(planp "$T/r50" --principal | cut -d' ' -f3,4)" "reviewer xhigh"                           "--principal with no week reading: the top tier"
mkrepo "$T/pb" 20 >/dev/null
mkdir -p "$T/pb/docs/handoff"; printf 'Task: build\nTier: principal-worker\n' > "$T/pb/docs/handoff/2026-10-26-x.md"
git -C "$T/pb" add -A && git -C "$T/pb" -c user.email=t@t -c user.name=t commit -q -m brief
BL=$(core 'print(common.tool("blueprintlib.py") or "")')   # wharf-runs' (a peer): the brief's tier is read through it
if [ -n "$BL" ]; then
  check "$(planp "$T/pb" | cut -d' ' -f3,4,7)" "reviewer xhigh docs/handoff/2026-10-26-x.md"        "the branch's brief names principal-worker: the top tier, no flag"
  printf 'Task: build\nTier: sr-worker\n' > "$T/pb/docs/handoff/2026-10-26-x.md"; git -C "$T/pb" -c user.email=t@t -c user.name=t commit -qam sr
  check "$(planp "$T/pb" | cut -d' ' -f3,4,7)" "reviewer-high high None"                               "  a brief naming sr-worker: the size rule"
  printf 'Task: build\nTier: principal worker, Opus xhigh\n' > "$T/pb/docs/handoff/2026-10-26-x.md"; git -C "$T/pb" -c user.email=t@t -c user.name=t commit -qam unclear
  check "$(planp "$T/pb" | cut -d' ' -f3,4,7)" "reviewer xhigh docs/handoff/2026-10-26-x.md"        "  a Tier: line that says principal unclearly: the top tier, never the size rule"
  printf 'Task: build\nTier: Principal-worker\n' > "$T/pb/docs/handoff/2026-10-26-x.md"; git -C "$T/pb" -c user.email=t@t -c user.name=t commit -qam back
  git -C "$T/pb" rm -q docs/handoff/2026-10-26-x.md && git -C "$T/pb" -c user.email=t@t -c user.name=t commit -qm "step 5"
  check "$(planp "$T/pb" | cut -d' ' -f3,4,7)" "reviewer xhigh docs/handoff/2026-10-26-x.md"        "  /finish step 5 removed the brief: read as it stood before, still the top tier"
  # step 8: the backup, then the curation leaves no commit on HEAD touching the brief (the local road reviews here)
  git -C "$T/pb" branch -f claude/x-raw HEAD
  git -C "$T/pb" reset -q --soft "$(git -C "$T/pb" merge-base main HEAD)" && git -C "$T/pb" -c user.email=t@t -c user.name=t commit -qm curated
  check "$(planp "$T/pb" | cut -d' ' -f3,4,7)" "reviewer xhigh docs/handoff/2026-10-26-x.md"        "  …and step 8 curated it away: read from <branch>-raw, still the top tier"
  git -C "$T/pb" branch -D -q claude/x-raw
  check "$(planp "$T/pb" | cut -d' ' -f3,4,7)" "reviewer-high high None"                               "  …with no -raw backup and no receipt: the size rule"
  # two briefs of the topic removed in one step-5 commit: the newest decides, as on HEAD
  mkdir -p "$T/pb/docs/handoff"
  printf 'Task: build\nTier: sr-worker\n' > "$T/pb/docs/handoff/2026-10-25-x.md"
  printf 'Task: build\nTier: principal-worker\n' > "$T/pb/docs/handoff/2026-10-27-x.md"
  git -C "$T/pb" add -A && git -C "$T/pb" -c user.email=t@t -c user.name=t commit -qm "two briefs"
  git -C "$T/pb" rm -q docs/handoff/2026-10-25-x.md docs/handoff/2026-10-27-x.md && git -C "$T/pb" -c user.email=t@t -c user.name=t commit -qm "step 5 again"
  git -C "$T/pb" branch -f claude/x-raw HEAD
  git -C "$T/pb" reset -q --soft "$(git -C "$T/pb" merge-base main HEAD)" && git -C "$T/pb" -c user.email=t@t -c user.name=t commit -qm curated2
  check "$(planp "$T/pb" | cut -d' ' -f3,4,7)" "reviewer xhigh docs/handoff/2026-10-27-x.md"        "  …two briefs removed at once: the newest dated one, still the top tier"
  git -C "$T/pb" branch -D -q claude/x-raw
  # a ship step's brief (dispatch --ship): the tier its run gets at fire is its step's who: in the doc, which an
  # earlier step may have raised after the brief was written (shipqueue's fired); the review follows it, the
  # brief's own Tier: line a floor (the fifth landing review's finding left, B)
  if [ -n "$(core 'print(common.tool("shipqueue.py") or "")')" ]; then
    mkrepo "$T/ps" 20 >/dev/null
    mkdir -p "$T/ps/docs/handoff"
    shipdoc() {  # shipdoc TIER — the doc's S2 at session TIER, committed
      printf '# P (design, 2026-11-20)\n\nStatus: building\n\n## Action plan\n\n- **S1 — the base** — a · session `worker` | project `p` | — · after: — · lines: 100 · status: done 2026-11-20 claude/x-s1\n- **S2 — the top** — b · session `%s` | project `p` | — · after: S1 · lines: 100 · status: not started\n' "$1" > "$T/ps/docs/p-2026-11-20.md"
      git -C "$T/ps" add -A && git -C "$T/ps" -c user.email=t@t -c user.name=t commit -q -m "doc $1"
    }
    printf 'Task: build\nTier: sr-worker\nSteps: S2 of docs/p-2026-11-20.md\nShip: docs/p-2026-11-20.md S2\n' > "$T/ps/docs/handoff/2026-10-26-x.md"
    shipdoc principal-worker
    check "$(planp "$T/ps" | cut -d' ' -f3,4,7)" "reviewer xhigh docs/handoff/2026-10-26-x.md"   "a ship step raised to principal-worker in the doc at HEAD: the top tier, though its brief says sr-worker"
    shipdoc sr-worker
    check "$(planp "$T/ps" | cut -d' ' -f3,4,7)" "reviewer-high high None"                          "  the doc's step at sr-worker, as the brief: the size rule"
    printf 'Task: build\nTier: principal-worker\nSteps: S2 of docs/p-2026-11-20.md\nShip: docs/p-2026-11-20.md S2\n' > "$T/ps/docs/handoff/2026-10-26-x.md"
    git -C "$T/ps" -c user.email=t@t -c user.name=t commit -qam floor
    check "$(planp "$T/ps" | cut -d' ' -f3,4,7)" "reviewer xhigh docs/handoff/2026-10-26-x.md"   "  the brief's own principal-worker is a floor: a doc that says sr-worker lowers nothing"
    printf 'Task: build\nTier: sr-worker\nSteps: S2 of docs/p-2026-11-20.md\nShip: docs/p-2026-11-20.md S2\n' > "$T/ps/docs/handoff/2026-10-26-x.md"
    shipdoc principal-worker; printf 'Owner: Ren\351\n' >> "$T/ps/docs/p-2026-11-20.md"; git -C "$T/ps" -c user.email=t@t -c user.name=t commit -qam latin1
    check "$(planp "$T/ps" | cut -d' ' -f3,4,7)" "reviewer xhigh docs/handoff/2026-10-26-x.md"   "  a doc holding a non-UTF-8 byte reads leniently, as fired reads it: still the top tier"
    printf 'Task: build\nTier: sr-worker\nShip: docs/no-such-2026-11-20.md S2\n' > "$T/ps/docs/handoff/2026-10-26-x.md"
    git -C "$T/ps" -c user.email=t@t -c user.name=t commit -qam gone
    check "$(planp "$T/ps" | cut -d' ' -f3,4,7)" "reviewer-high high None"                          "  a Ship: doc that is not at HEAD: the brief's own line decides"
    printf 'Task: build\nTier: sr-worker\n\n```\nShip: docs/p-2026-11-20.md S2\n```\n' > "$T/ps/docs/handoff/2026-10-26-x.md"
    shipdoc principal-worker
    check "$(planp "$T/ps" | cut -d' ' -f3,4,7)" "reviewer-high high None"                          "  a Ship: line quoted in a fence names no step: the size rule"
  else echo "  --   wharf-runs' shipqueue not found: the ship-tier cases skipped"; fi
else echo "  --   wharf-runs' blueprintlib not found: the brief cases skipped"; fi

# ---------- merge ----------
cat > "$T/fake.py" <<'EOF'
import json, os, sys, http.server
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        # bin/gate's classify: state {items: {pair id: {a, b}}}, one question per item (batch: 1)
        it = body["state"]["items"]  # the same defect: the dereference and its null check, nothing else
        ans = {k: {"type": "noul", "noul": 0.95 if "null" in it[k]["b"]["claim"] and "dereferences" in it[k]["a"]["claim"] else 0.02}
               for k in body["questions"]}
        model = open(sys.argv[2]).read().strip() if len(sys.argv) > 2 and os.path.exists(sys.argv[2]) else "jev-1.13.0"
        out = json.dumps({"model": model, "answers": ans,
                          "usage": {"input_tokens": 300, "output_tokens": 1}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(out)
s = http.server.HTTPServer(("127.0.0.1", 0), H)
open(sys.argv[1], "w").write(str(s.server_address[1]))
s.serve_forever()
EOF
python3 "$T/fake.py" "$T/port" "$T/fake-model" & FAKE=$!
trap 'kill $FAKE 2>/dev/null; rm -rf "$T"' EXIT
for i in 1 2 3 4 5 6 7 8 9 10; do [ -s "$T/port" ] && break; sleep 0.2; done
export TYPESAFE_BASE_URL="http://127.0.0.1:$(cat "$T/port")" TYPESAFE_API_KEY=sk-test JEV_LOG="$T/jev.jsonl" \
       NO_PROXY="${NO_PROXY:+$NO_PROXY,}127.0.0.1,localhost" no_proxy="${no_proxy:+$no_proxy,}127.0.0.1,localhost" \
       REVIEW_GATE_LOG="$T/gate.jsonl" GATE_LOG="$T/gate-calls.jsonl"
export USAGE_CC="$T/cc" USAGE_ARCHIVE="$T/archive"   # the log line's transcripts: fixtures, never the owner's

mkdir -p "$T/bin"
cat > "$T/bin/claude" <<'EOF'
#!/usr/bin/env python3
import json, os, re, sys
prompt = sys.stdin.read()
open(os.environ["FAKE_CLAUDE_SEEN"], "w").write(" ".join(sys.argv[1:]) + "\n" + prompt)
if os.environ.get("FAKE_CLAUDE_FAIL"):
    print(json.dumps({"is_error": True, "result": "API Error: overloaded"})); sys.exit(1)
ids = re.findall(r'"id": "([RC]\d+)"', prompt)
sev = {i: (2 if i == "C2" else 1) for i in ids}
same = {p: (0.9 if p == "R1~C1" and not os.environ.get("FAKE_CLAUDE_LOW") else 0.1) for p in re.findall(r"^(R\d+~C\d+):", prompt, re.M)}
print(json.dumps({"result": "```json\n%s\n```" % json.dumps({"severity": sev, "same": same}), "total_cost_usd": 0.21,
                  "modelUsage": {"claude-opus-5-6": {}}}))
EOF
chmod +x "$T/bin/claude"
export PATH="$T/bin:$PATH" FAKE_CLAUDE_SEEN="$T/seen.txt"
# The stand-in by path as well as by PATH: where an exec of it fails, a real `claude` further down
# PATH (a CI VM's npm global) would answer instead, "Not logged in", and every merge case after
# fails with that and no hint why. The check below says the stand-in is the one that runs.
export CLAUDE_BIN="$T/bin/claude"
if echo '{}' | "$CLAUDE_BIN" >/dev/null 2>&1 && [ -s "$T/seen.txt" ] && [ "$(command -v claude)" = "$T/bin/claude" ]; then
  echo "  ok   the stand-in claude runs and is first on PATH"
else
  echo "  FAIL the stand-in claude does not run from $T/bin, or is not first on PATH ($(command -v claude))"; fails=$((fails+1))
fi
rm -f "$T/seen.txt"

mkrepo "$T/r1000" 1000 >/dev/null
R="$T/r1000"
cat > "$T/rev.txt" <<'EOF'
Read AGENTS.md first.

f.py:12 — the loop dereferences `cfg` before the null check
verdict: WRONG
evidence: sed -n 10,14p f.py shows cfg.x on line 12, the check on 13
  and a second evidence line
fix: move the check above line 12

`f.py:4000` — docstring claims a retry that does not exist
verdict: STALE-REASON
evidence: grep -n retry f.py: nothing
fix: none, note only

Cleared: g.py, h.py. 3 files read, 2 probes.
EOF
cat > "$T/cr.txt" <<'EOF'
xhigh main...HEAD
```json
[{"file": "f.py", "line": 13, "summary": "null check comes after the dereference", "failure_scenario": "cfg is None → AttributeError", "category": "correctness"},
 {"file": "./f.py", "line": 30, "summary": "deletes the live table", "failure_scenario": "run twice → rows gone", "category": "correctness"},
 {"file": "gone.py", "line": 1, "summary": "imports a removed module", "failure_scenario": "ImportError"}]
```
EOF
python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$R" > "$T/out.txt" 2>"$T/err.txt"
check "$(head -1 "$T/out.txt")" "Merged review — 4 finding(s): 2 from the reviewer, 3 from /code-review, 1 merged · Opus medium \$0.210 · Jev decided 4 of 4 pair(s)" "header counts, with the pairs Jev decided (D4, adopted 2026-10-19)"
check "$(sed -n 2p "$T/out.txt")" "" "no ⚠ when nothing failed (the shadow stays off the output)"
has "$T/out.txt" "fix: move the check above line 12" "a field after a continuation still parsed"
has "$T/out.txt" "on 13 and a second evidence line" "a field's continuation line kept"
check "$(sed -n 3p "$T/out.txt")" "1. S1 · f.py:30 · code-review" "S1 first, ./ stripped"
has "$T/out.txt" "S2 · f.py:12 · reviewer + code-review" "R1 and C1 merged into one item"
has "$T/out.txt" "reviewer [WRONG]: the loop dereferences" "reviewer verdict carried"
has "$T/out.txt" "code-review (f.py:13): null check comes after the dereference — cfg is None" "merged member keeps its own line"
has "$T/out.txt" "evidence: sed -n 10,14p f.py" "evidence carried"
has "$T/out.txt" "cited line 4000 is past the end (1000 lines)" "file:line check: past the end"
has "$T/out.txt" "cited file not in the worktree" "file:line check: missing file"
has "$T/out.txt" "no evidence line: check it against the code" "CR-only items flagged for checking"
has "$T/seen.txt" "--model claude-opus-5-5 --effort medium" "merge model is Opus medium"
has "$T/seen.txt" "--tools  --setting-sources" "merge model has no tools, no settings"
check "$(python3 -c "import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(len(r['pairs']), sorted((p['id'], p['opus'], p['jev'], p['jev_model']) for p in r['pairs'])[0])" "$T/gate.jsonl")" \
      "4 ('R1~C1', 0.9, 0.95, 'jev-1.13.0')" "shadow: every same-file pair logged with both answers"
check "$(python3 -c "import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r['opus_served'])" "$T/gate.jsonl")" "['claude-opus-5-6']" \
      "the log names the id that served the merge call (the row may ask by alias)"
has "$T/jev.jsonl" '"caller": "review-gate"' "Jev went through bin/jev, logged there"
lacks "$T/out.txt" "jev" "Jev's raw answers never reach the output"
check "$(python3 -c "import json,sys; r=[json.loads(l) for l in open(sys.argv[1])][-1]; print(r['jev_took'], sorted({p['took'] for p in r['pairs']}))" "$T/gate.jsonl")" \
      "4 ['jev']" "the log says who decided each pair"
FAKE_CLAUDE_LOW=1 python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$R" > "$T/out-low.txt" 2>&1
has "$T/out-low.txt" "1 merged · Opus medium" "Opus says no where Jev is confident yes: Jev decides, R1 and C1 still merged"
cat > "$T/took.py" <<'EOF'
import sys
from importlib.machinery import SourceFileLoader
g = SourceFileLoader("rg", sys.argv[1]).load_module()
print(sorted(g.took({"a": {"p": 0.95, "model": "jev-1.13.0"}, "b": {"p": 0.5, "model": "jev-1.13.0"},
                     "c": {"p": 0.02, "model": "jev-1.14.0"}, "d": {"error": "deadline"},
                     "e": {"p": 0.1, "model": "jev-1.13.0"}, "f": {"p": 0.95, "model": "jev-1.15.0"}}).items()))
EOF
check "$(python3 "$T/took.py" "$B/review-gate")" "[('a', 0.95), ('c', 0.02)]" \
      "took(): measured versions (1.13.0, 1.14.0) outside the band decide; 0.1, errors and unknown versions stay shadow"
cat > "$T/drifted.py" <<'EOF'
import sys
from importlib.machinery import SourceFileLoader
g = SourceFileLoader("rg", sys.argv[1]).load_module()
rows = [("jev", "jev-1.15.0"), ("jev", "jev-1.15.0"), ("jev", "jev-1.14.0"), ("claude", "opus"), ("jev", None),
        ("jev", {"id": "x"}), ("jev", ["x"]), ("jev", 1.14)]
print(g.drifted(dict({str(i): {"p": 0.9, "provider": p, "model": m} for i, (p, m) in enumerate(rows)}, e={"error": "off"})))
# the row flipped to Claude after shadow() read it: each answer keeps the provider that gave it
g.gate.resolve = lambda site: {"provider": "jev"}
g.gate.classify = lambda site, items, *a, **k: {"items": {i: {"p": 0.9, "label": "same"} for i in items},
                                                "provider": "claude", "model": "opus", "cost_usd": 0}
f = {"file": "f.py", "line": 1, "text": "c"}
res, note = g.shadow({"R1": f, "C1": f}, [{"id": "R1~C1", "a": "R1", "b": "C1"}], "x")
print(res["R1~C1"].get("provider"), g.drifted(res), note)
EOF
check "$(python3 "$T/drifted.py" "$B/review-gate" 2>&1)" "['jev-1.15.0']
claude [] None" "drifted(): Jev's own unmeasured versions, once each; another provider's answer or a model that is no string never counts"
printf 'jev-1.14.0\n' > "$T/fake-model"
FAKE_CLAUDE_LOW=1 python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$R" > "$T/out-114.txt" 2>"$T/err-114.txt"
has "$T/out-114.txt" "1 merged · Opus medium \$0.210 · Jev decided 4 of 4 pair(s)" "jev-1.14.0 decides confident pairs (D1 A)"
check "$(grep -c 'outside TAKES' "$T/err-114.txt")" "0" "  measured version: no drift stderr line"
printf 'jev-1.15.0\n' > "$T/fake-model"
FAKE_CLAUDE_LOW=1 python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$R" > "$T/out-115.txt" 2>"$T/err-115.txt"
has "$T/out-115.txt" "0 merged · Opus medium" "unknown Jev version (1.15.0): stays shadow, Opus decides"
lacks "$T/out-115.txt" "Jev decided" "  header says no pairs decided by Jev"
check "$(grep -c 'outside TAKES' "$T/err-115.txt")" "1" "  writes exactly one stderr drift line across all 4 pairs"
has "$T/err-115.txt" "jev-1.15.0" "  drift line names the answering model"
rm -f "$T/fake-model"

echo "the log line per branch: size, confirmed findings, who built it (model routing section 7, S-E)"
mkrepo "$T/rse" 40 >/dev/null
mkdir -p "$T/rse/docs" && printf 'a\nb\nc\nd\ne\nf\ng\n' > "$T/rse/docs/x.md" && printf 'n\n' > "$T/rse/NOTES.md"
git -C "$T/rse" add -A && git -C "$T/rse" -c user.email=t@t -c user.name=t commit -q -m docs
python3 - "$T" <<'PY'
import json, os, sys
T = sys.argv[1]
def a(ts, req, sid, branch, model, cwd=None, **kw):
    d = {"type": "assistant", "timestamp": ts, "requestId": req, "sessionId": sid, "gitBranch": branch, "uuid": req + "u",
         "cwd": cwd or f"{T}/rse", "message": {"model": model, "usage": {"output_tokens": 1}}}
    d.update(kw); return json.dumps(d)
def put(path, lines, meta=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write("\n".join(lines) + "\n")
    if meta: json.dump(meta, open(path[:-len(".jsonl")] + ".meta.json", "w"))
s1 = [a("2026-10-05T09:00:00Z", "m0", "s1", "main", "claude-fable-5-1"),          # before the branch: not counted
      a("2026-10-05T10:00:00Z", "m1", "s1", "claude/x", "claude-opus-5-5"),
      a("2026-10-05T10:00:00Z", "m1", "s1", "claude/x", "claude-opus-5-5"),       # a streamed call's second block
      a("2026-10-05T10:30:00Z", "m9", "s1", "claude/y", "claude-opus-5-5"),       # a detour to another branch
      a("2026-10-05T10:50:00Z", "m3", "s1", "claude/x", "claude-opus-5-5", cwd=f"{T}/rse/.claude/worktrees/x"),  # its worktree
      a("2026-10-05T12:00:00Z", "m2", "s1", "claude/x", "claude-opus-5-5")]
put(f"{T}/cc/-p/s1.jsonl", s1)
put(f"{T}/archive/p/2026-10-05-s1.jsonl", s1)                                         # the archive's copy counts once
put(f"{T}/cc/-p/s1/subagents/agent-w1.jsonl",                                         # a worker in its own worktree
    [a("2026-10-05T11:00:00Z", "w1", "s1", "worktree-agent-w1", "claude-sonnet-5-5", cwd=f"{T}/rse/.claude/worktrees/agent-w1", agentId="w1", isSidechain=True),
     a("2026-10-05T11:05:00Z", "w2", "s1", "worktree-agent-w1", "claude-sonnet-5-5", cwd=f"{T}/rse/.claude/worktrees/agent-w1", agentId="w1", isSidechain=True)],
    {"agentType": "worker", "model": "sonnet"})
put(f"{T}/cc/-p/s1/subagents/agent-x1.jsonl",                                         # spawned before s1 was on the branch
    [a("2026-10-05T08:00:00Z", "x1", "s1", "main", "claude-fable-5-1", agentId="x1", isSidechain=True)],
    {"agentType": "architect"})
put(f"{T}/cc/-p/s1/subagents/agent-d1.jsonl",                                         # spawned during the detour
    [a("2026-10-05T10:40:00Z", "d1", "s1", "claude/y", "claude-sonnet-5-5", agentId="d1", isSidechain=True)],
    {"agentType": "worker"})
put(f"{T}/cc/-p/s1/subagents/agent-f1.jsonl",                                         # /finish's own reviewer
    [a("2026-10-05T12:10:00Z", "f1", "s1", "claude/x", "claude-opus-5-5", agentId="f1", isSidechain=True, attributionSkill="finish")],
    {"agentType": "reviewer-high"})
put(f"{T}/cc/-o/s3.jsonl",                                                             # another repo, same branch name
    [a("2026-10-05T10:00:00Z", "o1", "s3", "claude/x", "claude-fable-5-1", cwd=f"{T}/other")])
put(f"{T}/cc/-o/s3/subagents/agent-o2.jsonl",
    [a("2026-10-05T10:10:00Z", "o2", "s3", "claude/x", "claude-sonnet-5-5", cwd=f"{T}/other", agentId="o2", isSidechain=True)],
    {"agentType": "worker"})
put(f"{T}/cc/-q/s2/subagents/agent-r1.jsonl",                                         # another session's agent on the branch
    [a("2026-10-05T13:00:00Z", "r1", "s2", "claude/x", "claude-opus-5-5", agentId="r1", isSidechain=True)],
    {"agentType": "reviewer-high", "model": "opus"})
PY
python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-shadow > "$T/out11.txt" 2>&1
last() { python3 -c "import json,sys; r=[json.loads(l) for l in open('$T/gate.jsonl')][-1]; $1"; }
check "$(last 'print(r["branch"], r["project"])')" "claude/x rse" "branch and project"
check "$(last 'print(r["diff"])')" "{'added': 40, 'removed': 300, 'base': 'main'}" "diff: non-doc lines added and removed (docs/ and .md left out)"
check "$(last 'print(r["findings"])')" "{'S1': 1, 'S2': 3, 'S3': 0, 'S?': 0}" "the merged list by severity"
check "$(last 'print(r["wrong"])')" "{'S1': 0, 'S2': 1, 'S3': 0, 'S?': 0}" "confirmed: the item holding the reviewer's WRONG"
check "$(last 'print(r["models"]["main"])')" "{'claude-opus-5-5': 3}" "main: on-branch calls only, de-duplicated, its worktree too, never another repo's"
check "$(last 'print([(x["type"], x["model"], x["calls"]) for x in r["models"]["agents"]])')" \
      "[('reviewer-high', 'claude-opus-5-5', 1), ('worker', 'claude-sonnet-5-5', 2)]" "agents: type from meta, model from records; left out: the earlier one, one from a detour, /finish's reviewer, another repo's"
check "$(last 'print("phase" in r)')" "False" "no --phase: the line has no phase key (a reader falls back to times)"
python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow --phase build >/dev/null 2>&1
check "$(last 'print(r.get("phase"))')" "build" "--phase build: a build round's line says so (TODO.md [second-review])"
python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(last 'print(r.get("phase"))')" "finish" "--phase finish: the landing's line says so"
python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow --phase attended >/dev/null 2>&1
check "$(last 'print(r.get("phase"), r.get("audit"))')" "attended False" "--phase attended: a person's own loop, never the audit's"
python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow --phase land >/dev/null 2>&1
check "$?" "2" "a phase it does not know: a usage error"
check "$(last "print(r.get('head') == '$(git -C "$T/rse" rev-parse HEAD)')")" "True" "a merge's line names the commit it reviewed (build-review covers compares with it)"
check "$(last 'print(r.get("dials", {}).get("wharf/review-tiers"), r.get("audit"), r.get("band") in (None, "docs", "lt100", "lt300", "lt1000", "ge1000"), r.get("split_band") in (None, "docs", "lt100", "lt300", "lt1000", "ge1000"), r.get("band_version"), r.get("actual_pair", {}).get("code"), r.get("actual_pair", {}).get("tests"), r.get("review_road", {}).get("why"), r.get("judge_path") in (None, True, False), "judge" in r)')" \
  "one=100,xhigh=1000 False True True 1 48 0 size True True" \
  "  and its stamps (overhead-roi S1, work-sizing S3): dials, both bands and band_version, pairs, review_road, judge_path, audit"
printf '#!/bin/sh\nprintf "%%s\\n" "$4" > "%s"\necho "not covered: the audit share: stub"\nexit 1\n' "$T/covers-base" > "$T/covers-audit"; chmod +x "$T/covers-audit"
git -C "$T/rse" update-ref refs/remotes/origin/main HEAD
REVIEW_GATE_COVERS="$T/covers-audit" python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(last 'print(r.get("audit"))') $(cat "$T/covers-base")" "True origin/main" \
  "  a finish's audit stamp asks covers against origin/main where it exists, never a lagging local main (S8's landing review)"
git -C "$T/rse" update-ref -d refs/remotes/origin/main
printf '#!/bin/sh\necho "not covered: no build-review record"\nexit 1\n' > "$T/covers-no"; chmod +x "$T/covers-no"
printf '#!/bin/sh\necho "covered: stub"\n' > "$T/covers-yes"; chmod +x "$T/covers-yes"
n0=$(wc -l < "$T/gate.jsonl")
out=$(REVIEW_GATE_COVERS="$T/covers-no" python3 "$B/review-gate" skipped --why "build-reviewed clean" --repo "$T/rse" 2>&1)
check "$?" "1" "skipped when build-review covers says no: refused"
check "$(printf '%s' "$out" | grep -c 'covers says no: not covered: no build-review record')" "1" "  saying why"
check "$(wc -l < "$T/gate.jsonl")" "$n0" "  and nothing logged"
REVIEW_GATE_COVERS="$T/covers-yes" python3 "$B/review-gate" skipped --why "build-reviewed clean" --repo "$T/rse" >/dev/null 2>&1
check "$?" "0" "skipped: logged once covers says yes"
check "$(last 'print(r["phase"], r["skipped"], r["reviewer"], r["code_review"], r["branch"], r["project"])')" \
      "finish build-reviewed clean 0 0 claude/x rse" "skipped: the landing's line, no agents (TODO.md [second-review] D1-B)"
check "$(last 'print(r["attended"])')" "False" "  and that covers named no attended loop"
printf '#!/bin/sh\necho "covered: the attended loop ended clean after 1 round(s)"\n' > "$T/covers-attended"; chmod +x "$T/covers-attended"
REVIEW_GATE_COVERS="$T/covers-attended" python3 "$B/review-gate" skipped --why "build-reviewed clean" --repo "$T/rse" >/dev/null 2>&1
check "$(last 'print(r["attended"])')" "True" "skipped: the line says when covers credited an attended loop (attended-review-split S3)"
check "$(last 'print(r.get("band_version"), r.get("split_band"), r.get("actual_pair", {}).get("code"), r.get("review_road", {}).get("why"))')" \
      "1 None None skipped" "skipped: absent origin/main fails closed on size stamps rather than reading local main"
REVIEW_GATE_COVERS="$T/covers-yes" python3 "$B/review-gate" skipped --why "build-reviewed clean" --repo "$T/rse" --base main >/dev/null 2>&1
check "$(last 'print(r.get("band_version"), r.get("split_band"), r.get("actual_pair", {}).get("code"), r.get("review_road", {}).get("why"), r.get("review_road", {}).get("reviewer"), r.get("review_road", {}).get("code_review"))')" \
      "1 lt100 48 skipped None None" "skipped: stamps band_version, split_band, pairs and review_road=skipped (work-sizing S3)"
check "$(last 'print("head" in r, "diff" in r, "models" in r)')" "False False False" "skipped: no head, diff or models, so gate_heads and usage-report numbers leave it out"
python3 "$B/review-gate" skipped --repo "$T/rse" >/dev/null 2>&1
check "$?" "2" "skipped without --why: a usage error"
echo "overhead-roi-s8-left 5-9, 13, 18: finish_audit stickiness, uncommitted match, base resolution, timeout, unattended override, finish dials"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; m = common.load_source("rg_to", sys.argv[2]); print(m.AUDIT_COVERS_TIMEOUT)' "$M/../regatta/hooks" "$B/review-gate")" \
  "60" "finding 9: covers call in _log/skipped is bounded at 60 s (AUDIT_COVERS_TIMEOUT)"
git init -q -b main "$T/rf8"; printf 'a = 1\n' > "$T/rf8/a.py"
git -C "$T/rf8" add a.py && git -C "$T/rf8" -c user.email=t@t -c user.name=t commit -qm init
git -C "$T/rf8" checkout -q -b claude/x/2026-12-07-rf8
seq 1 120 | sed 's/^/u = /' > "$T/rf8/up.py"
git -C "$T/rf8" add up.py && git -C "$T/rf8" -c user.email=t@t -c user.name=t commit -qm upstream
git -C "$T/rf8" update-ref refs/remotes/origin/main HEAD
git -C "$T/rf8" update-ref refs/remotes/origin/HEAD HEAD
seq 1 5 | sed 's/^/b = /' > "$T/rf8/br.py"
git -C "$T/rf8" add br.py && git -C "$T/rf8" -c user.email=t@t -c user.name=t commit -qm branch
printf '#!/bin/sh\nprintf "%%s" "$4" > "%s"\necho "not covered: no build-review record for claude/x/2026-12-07-uncommitted-fix"\nexit 1\n' "$T/rf8-base" > "$T/covers-branch-unc"; chmod +x "$T/covers-branch-unc"
printf '#!/bin/sh\nprintf "%%s" "$4" > "%s"\necho "not covered: the worktree has uncommitted changes: commit them, then ask again"\nexit 1\n' "$T/rf8-base" > "$T/covers-real-unc"; chmod +x "$T/covers-real-unc"
printf '#!/bin/sh\nprintf "%%s" "$4" > "%s"\necho "not covered: the code changed since the last review"\nexit 1\n' "$T/rf8-base" > "$T/covers-changed"; chmod +x "$T/covers-changed"
# Finding 6 + 7 + 8:
REVIEW_GATE_COVERS="$T/covers-branch-unc" CLAUDE_CODE_SESSION_ID=f6a python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rf8" --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(last 'print(r["audit"], r["diff"], r["band"])') $(cat "$T/rf8-base")" \
  "False {'added': 5, 'removed': 0, 'base': 'origin/main'} lt100 origin/main" \
  "findings 6 & 8: uncommitted in branch name is False (not None); _log resolves bare main to origin/main once for diff, band and covers"
REVIEW_GATE_COVERS="$T/covers-branch-unc" CLAUDE_CODE_SESSION_ID=f7a python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rf8" --base HEAD~1 --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(cat "$T/rf8-base")" "HEAD~1" "finding 7: --base HEAD~1 is not prefixed with origin/ even when origin/HEAD exists"
REVIEW_GATE_COVERS="$T/covers-branch-unc" CLAUDE_CODE_SESSION_ID=f7b python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rf8" --base HEAD --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(cat "$T/rf8-base")" "HEAD" "finding 7: --base HEAD is not prefixed with origin/"
# Finding 5: None (uncommitted) is not cached; True stays True across fix commits; new session re-asks fresh; sessionless True carries across ancestor fix commit
REVIEW_GATE_COVERS="$T/covers-real-unc" CLAUDE_CODE_SESSION_ID=f5a python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rf8" --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(last 'print(r["audit"])')" "None" "findings 5 & 6: real uncommitted-changes message stamps None"
REVIEW_GATE_COVERS="$T/covers-audit" CLAUDE_CODE_SESSION_ID=f5a python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rf8" --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(last 'print(r["audit"])')" "True" "finding 5: None was not locked in, so committed round 1 stamps True"
printf 'b = 99\n' >> "$T/rf8/br.py" && git -C "$T/rf8" -c user.email=t@t -c user.name=t commit -qam "fix commit"
REVIEW_GATE_COVERS="$T/covers-changed" CLAUDE_CODE_SESSION_ID=f5a python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rf8" --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(last 'print(r["audit"])')" "True" "finding 5: round 2 after a fix commit in the same finish session keeps True"
REVIEW_GATE_COVERS="$T/covers-changed" CLAUDE_CODE_SESSION_ID=f5b python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rf8" --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(last 'print(r["audit"])')" "False" "finding 5: a new finish session re-asks covers fresh"
REVIEW_GATE_COVERS="$T/covers-audit" python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rf8" --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(last 'print(r["audit"])')" "True" "finding 5: sessionless round 1 stamps True"
printf 'b = 100\n' >> "$T/rf8/br.py" && git -C "$T/rf8" -c user.email=t@t -c user.name=t commit -qam "fix commit 2"
REVIEW_GATE_COVERS="$T/covers-changed" python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rf8" --no-model --no-shadow --phase finish >/dev/null 2>&1
check "$(last 'print(r["audit"])')" "True" "finding 5: sessionless round 2 on descendant fix commit keeps True"
# Finding 13: REVIEW_GATE_COVERS refused for unattended callers (both skipped and finish_audit)
n0=$(wc -l < "$T/gate.jsonl")
out=$(REGATTA_UNATTENDED=1 REVIEW_GATE_COVERS="$T/covers-yes" python3 "$B/review-gate" skipped --why "spoof" --repo "$T/rse" 2>&1)
check "$?" "1" "finding 13: unattended skipped refuses REVIEW_GATE_COVERS"
check "$(printf '%s' "$out" | grep -c 'REVIEW_GATE_COVERS refused for unattended caller')" "1" "  saying why"
check "$(wc -l < "$T/gate.jsonl")" "$n0" "  and nothing logged"
out=$(CLAUDE_UNATTENDED=dispatch REVIEW_GATE_COVERS="$T/covers-audit" CLAUDE_CODE_SESSION_ID=f13 python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow --phase finish 2>&1)
check "$(printf '%s' "$out" | grep -c 'REVIEW_GATE_COVERS refused for unattended caller')" "1" "finding 13: unattended finish_audit refuses REVIEW_GATE_COVERS"
check "$(last 'print(r["audit"])')" "False" "  and gets the real verdict (no forged True)"
cat > "$T/f9_to.py" <<'PY9'
import os, subprocess, sys
sys.path.insert(0, sys.argv[1]); import common
m = common.load_source("rg_f9", sys.argv[2])
repo = sys.argv[3]
marker = os.path.join(repo, ".git", "claude", m.FINISH_AUDIT_FILE)
if os.path.exists(marker):
    os.unlink(marker)
orig = m.subprocess.run
def fake_run(cmd, *a, **kw):
    if "covers" in cmd:
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout", 0))
    return orig(cmd, *a, **kw)
m.subprocess.run = fake_run
os.environ["CLAUDE_CODE_SESSION_ID"] = "f9to"
v = m.finish_audit(repo, "origin/main")
m.subprocess.run = orig
print(v, os.path.exists(marker))
PY9
check "$(python3 "$T/f9_to.py" "$M/../regatta/hooks" "$B/review-gate" "$T/rf8")" "None False" \
  "finding 9: covers timeout returns None and caches no marker"
# S8-left landing review: a change that will not list is UNLISTED (truthy), never None, so every gate fails closed
git init -q -b main "$T/rgl"; mkdir -p "$T/rgl/.claude" "$T/rgl/hooks"
printf '{"autofinish_exclude": ["hooks/"]}\n' > "$T/rgl/.claude/workflow.json"; printf 'a = 1\n' > "$T/rgl/a.py"
git -C "$T/rgl" add -A && git -C "$T/rgl" -c user.email=t@t -c user.name=t commit -qm init
git -C "$T/rgl" checkout -q -b claude/x/2026-12-08-rgl; printf 'h = 1\n' > "$T/rgl/hooks/h.py"
git -C "$T/rgl" add -A && git -C "$T/rgl" -c user.email=t@t -c user.name=t commit -qm hook
cat > "$T/rgl.py" <<'PYL'
import subprocess, sys
sys.path.insert(0, sys.argv[1]); import common
m = common.load_source("rg_rgl", sys.argv[2])
repo = sys.argv[3]
seen = [m.gated_path(repo, "main")]
orig = m.subprocess.run
def stall(cmd, *a, **kw):
    if "diff" in cmd:
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout", 0))
    return orig(cmd, *a, **kw)
def fail(cmd, *a, **kw):
    if "diff" in cmd:
        return subprocess.CompletedProcess(cmd, 128, b"", b"fatal")
    return orig(cmd, *a, **kw)
for fake in (stall, fail):
    m.subprocess.run = fake
    seen.append(m.gated_path(repo, "main") == m.UNLISTED)
m.subprocess.run = orig
print(*seen)
PYL
check "$(python3 "$T/rgl.py" "$M/../regatta/hooks" "$B/review-gate" "$T/rgl")" "hooks/h.py True True" \
  "S8-left review: gated_path answers the path, and UNLISTED (not None) on a diff that times out or fails"
# S8-left landing review: the sessionless audit cache keys on the record covers judges, so a new build loop clears it
cat > "$T/rga.py" <<'PYA'
import os, subprocess, sys
sys.path.insert(0, sys.argv[1]); import common
m = common.load_source("rg_rga", sys.argv[2])
repo = sys.argv[3]
os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
class Br:
    def __init__(self, rec): self.rec = rec
    def covering_record(self, wt): return self.rec, "the log's newest line"
a = {"agent": "codex", "session": "s1", "started": 1, "ended": 2}
b = {"agent": "codex", "session": "s2", "started": 3, "ended": 4}
m.peer = lambda name, alias: Br(a)
m._save_audit(m._audit_context(repo, "origin/main"), True)
g = lambda *c: subprocess.run(["git", "-C", repo, "-c", "user.email=t@t", "-c", "user.name=t"] + list(c), check=True, capture_output=True)
with open(os.path.join(repo, "br.py"), "a") as fh: fh.write("b = 101\n")
g("commit", "-qam", "fix 3")
same = m._cached_audit(repo, m._audit_context(repo, "origin/main"))
m.peer = lambda name, alias: Br(b)
print(same, m._cached_audit(repo, m._audit_context(repo, "origin/main")))
PYA
check "$(python3 "$T/rga.py" "$M/../regatta/hooks" "$B/review-gate" "$T/rf8")" "True None" \
  "S8-left review: a sessionless kept True carries for the same loop and is re-asked once covers judges a new one"
# Finding 18: finish merge and skipped stamp wharf-runs/landing-audit and wharf-runs/landing-road in dials (build keeps only review-tiers)
if [ -f "$M/../wharf-runs/bin/build-review" ] && [ -f "$M/../wharf-runs/bin/autofinish-run" ]; then
  mkdir -p "$T/f18-cfg/wharf-runs"
  printf '*:20\n' > "$T/f18-cfg/wharf-runs/landing-audit"
  printf 'f18host:lt100=yard,ge1000=finish\n' > "$T/f18-cfg/wharf-runs/landing-road"
  REGATTA_CONFIG="$T/f18-cfg" AUTOFINISH_HOST=f18host python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow --phase build >/dev/null 2>&1
  check "$(last 'print(sorted(r["dials"].items()))')" "[('wharf/review-readers', 'pair'), ('wharf/review-tiers', 'one=100,xhigh=1000')]" \
    "finding 18: --phase build keeps only wharf's own dials (review-readers and review-tiers)"
  REGATTA_CONFIG="$T/f18-cfg" AUTOFINISH_HOST=f18host CLAUDE_CODE_SESSION_ID=f18m python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow --phase finish >/dev/null 2>&1
  check "$(last 'print(sorted(r["dials"].items()))')" \
    "[('wharf-runs/landing-audit', '20'), ('wharf-runs/landing-reviewer', 'claude'), ('wharf-runs/landing-road', 'docs=yard,lt100=yard,lt300=finish,lt1000=finish,ge1000=finish'), ('wharf/review-readers', 'pair'), ('wharf/review-tiers', 'one=100,xhigh=1000')]" \
    "finding 18: --phase finish stamps landing-audit, landing-reviewer and landing-road in dials"
  REGATTA_CONFIG="$T/f18-cfg" AUTOFINISH_HOST=f18host REVIEW_GATE_COVERS="$T/covers-yes" python3 "$B/review-gate" skipped --why "covered" --repo "$T/rse" >/dev/null 2>&1
  check "$(last 'print(sorted((r.get("dials") or {}).items()))')" \
    "[('wharf-runs/landing-audit', '20'), ('wharf-runs/landing-reviewer', 'claude'), ('wharf-runs/landing-road', 'docs=yard,lt100=yard,lt300=finish,lt1000=finish,ge1000=finish')]" \
    "finding 18: skipped stamps landing-audit, landing-reviewer and landing-road in dials"
fi
rm -rf "$T/ud"
if [ -n "$UR" ]; then
(unset REVIEW_GATE_LOG; USAGE_DATA="$T/ud" python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow >/dev/null 2>&1)
check "$(wc -l < "$T/ud/review-gate.jsonl" 2>/dev/null | tr -d ' ')" "1" "no REVIEW_GATE_LOG: the line goes to usage-report's data folder"
else echo "  skip: usage-report not installed (G7) — the absent case is below"; fi

echo "fallbacks"
FAKE_CLAUDE_FAIL=1 python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$R" > "$T/out2.txt" 2>&1
check "$?" "0" "a failed merge model still exits 0"
has "$T/out2.txt" "merge model failed" "and says so"
has "$T/out2.txt" "4 finding(s)" "and lists the findings, merged only where Jev was confident"
has "$T/out2.txt" "Jev's confident pairs merged all the same (4 of 4)" "…said so"
has "$T/out2.txt" "lists unmerged but for Jev's confident pairs, severity unknown" "…and the fallback line does not claim nothing merged"
echo "no json here" > "$T/cr-bad.txt"
python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr-bad.txt" --repo "$R" --no-model --no-shadow > "$T/out3.txt" 2>&1
has "$T/out3.txt" "has no JSON list; read it in full" "unparseable /code-review report is named"
echo "reviewer prose only" > "$T/rev-bad.txt"
python3 "$B/review-gate" merge --reviewer "$T/rev-bad.txt" --code-review "$T/cr.txt" --repo "$R" --no-model --no-shadow > "$T/out4.txt" 2>&1
has "$T/out4.txt" "no reviewer finding parsed" "unparseable reviewer report is named"
mkrepo "$T/$GUARD" 5 >/dev/null
: > "$T/jev.jsonl"
python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/$GUARD" > "$T/out5.txt" 2>&1
has "$T/out5.txt" "review-gate: Jev shadow skipped: $GUARD is not sent to TypeSafe" "guarded repo: shadow skipped, on stderr"
check "$(wc -l < "$T/jev.jsonl" | tr -d ' ')" "0" "guarded repo: no Jev call made"
# S18: review-gate passes raw --as/--repo with copy common-dir prior, label-only skip notes and one-key Claude routing
S18CFG="$T/s18-cfg"; S18H="$T/s18-u"; S18P="$S18H/projects"; S18WT=".claude""/worktrees"
mkdir -p "$S18CFG/regatta" "$S18CFG/wharf" "$S18P/org" "$S18P/client" "$T/s18-else" "$T/s18-guard" "$T/s18-nogit"
printf '%s\n' "$S18P" > "$S18CFG/regatta/projects"
printf '%s\n' "$GUARD" > "$S18CFG/regatta/guarded"
cat > "$S18CFG/wharf/repos.json" <<'EOF'
{"repos": {"open": {}, "org/app": {}, "client/secret": {}},
 "scopes": {"priv": {"confidential": true, "login": "acct-priv", "repos": ["client/*"]}}}
EOF
mkrepo "$S18P/open" 5 >/dev/null; mkdir -p "$S18P/open/sub"
mkrepo "$S18P/open/nested" 5 >/dev/null
git -C "$S18P/open" worktree add -q "$S18P/open/$S18WT/t" -b wt-t
mkrepo "$S18P/open/$S18WT/t/nested" 5 >/dev/null
mkrepo "$S18P/org/app" 5 >/dev/null
mkrepo "$S18P/client/secret" 5 >/dev/null
mkrepo "$S18P/$GUARD" 5 >/dev/null
mkrepo "$T/s18-else/target" 5 >/dev/null
mkrepo "$T/s18-open-copy" 5 >/dev/null
mkrepo "$T/s18-guard/$GUARD" 5 >/dev/null
mkrepo "$T/s18-unreg" 5 >/dev/null
ln -s "$T/s18-else/target" "$S18P/client/secret-link"
ln -s "$S18P/open/sub" "$S18P/client/to-sub"
s18_merge() {
  : > "$T/s18-jev.jsonl"; : > "$T/s18-gate.jsonl"
  REGATTA_CONFIG="$S18CFG" CLAUDE_REPOS_JSON="$S18CFG/wharf/repos.json" JEV_LOG="$T/s18-jev.jsonl" GATE_LOG="$T/s18-gate.jsonl" \
    python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --no-model "$@" > "$T/s18-out.txt" 2>"$T/s18-err.txt"
}
s18_logs() { python3 -c 'import json,sys; print([sorted({json.loads(l)["source"] for l in open(p)}) for p in sys.argv[1:]])' "$T/s18-jev.jsonl" "$T/s18-gate.jsonl"; }
s18_merge --repo "$S18P/open/nested"
check "$(s18_logs)" "[['open/nested'], ['open/nested']]" "S18 row 06: nested clone logged as open/nested in both logs (sent until S7)"
s18_merge --repo "$S18P/open/$S18WT/t/nested"
check "$(s18_logs)" "[['open/$S18WT/t/nested'], ['open/$S18WT/t/nested']]" "S18 row 08: worktree-nested clone logged as nested path in both logs"
s18_merge --repo "$S18P/org/app"
check "$(s18_logs)" "[['org/app'], ['org/app']]" "S18 nested key: registered org/app logged in both logs"
s18_merge --repo "$S18P/client/secret-link"
has "$T/s18-err.txt" "review-gate: Jev shadow skipped: target is not sent to TypeSafe" "S18 symlink alias: skips Jev with judged label"
lacks "$T/s18-err.txt" "$S18P" "  skip note omits raw path"
check "$(s18_logs)" "[[], []]" "  no Jev or gate call sent for confidential symlink alias"
s18_merge --repo "$S18P/client/to-sub/.."
has "$T/s18-err.txt" "review-gate: Jev shadow skipped: open is not sent to TypeSafe" "S18 confidential link + ..: skips Jev with judged label"
lacks "$T/s18-err.txt" "$S18P" "  link + .. skip note omits raw path"
check "$(s18_logs)" "[[], []]" "  no Jev or gate call sent past confidential link + .."
s18_merge --repo "$T/s18-guard/$GUARD" --as "$S18P/open"
has "$T/s18-err.txt" "review-gate: Jev shadow skipped: open is not sent to TypeSafe" "S18 guarded copy vs open owner: prior veto skips Jev with owner label"
lacks "$T/s18-err.txt" "$S18P" "  guarded copy skip note omits raw path"
check "$(s18_logs)" "[[], []]" "  guarded copy vs open owner sends nothing"
s18_merge --repo "$T/s18-open-copy" --as "$S18P/$GUARD"
has "$T/s18-err.txt" "review-gate: Jev shadow skipped: $GUARD is not sent to TypeSafe" "S18 open copy vs guarded owner: skips Jev with guarded owner label"
check "$(s18_logs)" "[[], []]" "  open copy vs guarded owner sends nothing"
s18_merge --repo "$T/s18-nogit"
has "$T/s18-err.txt" "review-gate: shadow skipped: no git identity" "S18 no git identity: skips shadow before gate call"
check "$(s18_logs)" "[[], []]" "  no git identity sends nothing"
(cd "$S18P/org/app" && s18_merge --repo "")
check "$(s18_logs)" "[['org/app'], ['org/app']]" "S18 empty --repo: still the cwd's repo"
check "$(REGATTA_CONFIG="$S18CFG" CLAUDE_REPOS_JSON="$S18CFG/wharf/repos.json" python3 - "$B/review-gate" "$S18P" <<'PY'
import importlib.machinery, importlib.util, os, sys
ld = importlib.machinery.SourceFileLoader("rg_s18", sys.argv[1])
rg = importlib.util.module_from_spec(importlib.util.spec_from_loader("rg_s18", ld)); ld.exec_module(rg)
f = {"file": "f.py", "line": 1, "text": "c"}
res, note = rg.shadow({"R1": f, "C1": f}, [{"id": "R1~C1", "a": "R1", "b": "C1"}], sys.argv[2], ("common-dir", sys.argv[2] + "/open/.git"))
assert res == {} and note == "Jev shadow skipped: ? is not sent to TypeSafe" and sys.argv[2] not in note, (res, note)
# Non-home tilde relative paths join cwd instead of staying bare; non-GateError from _vet degrades cleanly on Claude
os.chdir(os.path.join(sys.argv[2], "client"))
assert rg._source_path("~unlisted") == os.path.join(os.getcwd(), "~unlisted")
rg.gate.resolve = lambda site: {"site": site, "provider": "claude"}
rg.gate._vet = lambda row, source: (None, None)
r2, n2 = rg.shadow({"R1": f, "C1": f}, [{"id": "R1~C1", "a": "R1", "b": "C1"}], sys.argv[2], ("common-dir", sys.argv[2] + "/open/.git"))
assert r2 == {} and n2.startswith("shadow not run:"), (r2, n2)
delattr(rg.gate, "_vet")
r3, n3 = rg.shadow({"R1": f, "C1": f}, [{"id": "R1~C1", "a": "R1", "b": "C1"}], sys.argv[2], ("common-dir", sys.argv[2] + "/open/.git"))
assert r3 == {} and n3.startswith("shadow not run:"), (r3, n3)
print("ok")
PY
)" "ok" "S18 skip note uses ?, non-home tilde paths join cwd, and non-GateError _vet failures degrade cleanly"
# S18 Claude shadow: local owner path with one key routes through account pick; unregistered owner keeps bare route (no pick); guarded copy refused
cat > "$T/s18-acct" <<'EOF'
#!/usr/bin/env python3
import json, os, sys
open(os.environ["S18_PICK_LOG"], "a").write(json.dumps(sys.argv[1:]) + "\n")
print(json.dumps({"account": "acct-priv", "env": {"CLAUDE_CONFIG_DIR": os.environ["S18_PRIV_DIR"]}}))
EOF
cat > "$T/s18-claude" <<'EOF'
#!/usr/bin/env python3
import json, os, re, sys
p = sys.stdin.read()
open(os.environ["S18_CLAUDE_ENV"], "a").write(json.dumps(os.environ.get("CLAUDE_CONFIG_DIR")) + "\n")
ids = re.findall(r"^(R\d+~C\d+):", p, re.M)
print(json.dumps({"structured_output": {i: "no" for i in ids}, "total_cost_usd": 0.01}))
EOF
cat > "$T/s18-row.json" <<'EOF'
{"sites": {"review-gate.same-shadow": {"kind": "classify", "provider": "claude", "model": "haiku"}}}
EOF
chmod +x "$T/s18-acct" "$T/s18-claude"
mkdir -p "$T/s18-priv-dir"
: > "$T/s18-picks"; : > "$T/s18-cenv"; : > "$T/s18-cgate.jsonl"
S18TIL="~""/projects/client/secret"
for spec in "$S18P/client/secret|." "$S18P/client|./secret" "$S18P/org|../client/secret" "$T|$S18TIL"; do
  cdir="${spec%%|*}"; rarg="${spec#*|}"
  (cd "$cdir" && unset CLAUDE_CONFIG_DIR CLAUDE_CODE_OAUTH_TOKEN ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN && \
    HOME="$S18H" REGATTA_CONFIG="$S18CFG" CLAUDE_REPOS_JSON="$S18CFG/wharf/repos.json" \
    GATE_TABLE="$T/s18-row.json" GATE_ACCOUNT="$T/s18-acct" CLAUDE_BIN="$T/s18-claude" GATE_LOG="$T/s18-cgate.jsonl" \
    S18_PICK_LOG="$T/s18-picks" S18_PRIV_DIR="$T/s18-priv-dir" S18_CLAUDE_ENV="$T/s18-cenv" \
    python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$rarg" --no-model >/dev/null 2>&1)
done
(cd "$T" && unset CLAUDE_CONFIG_DIR CLAUDE_CODE_OAUTH_TOKEN ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN && \
  HOME="$S18H" REGATTA_CONFIG="$S18CFG" CLAUDE_REPOS_JSON="$S18CFG/wharf/repos.json" \
  GATE_TABLE="$T/s18-row.json" GATE_ACCOUNT="$T/s18-acct" CLAUDE_BIN="$T/s18-claude" GATE_LOG="$T/s18-cgate.jsonl" \
  S18_PICK_LOG="$T/s18-picks" S18_PRIV_DIR="$T/s18-priv-dir" S18_CLAUDE_ENV="$T/s18-cenv" \
  python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/s18-open-copy" --as "$S18TIL" --no-model >/dev/null 2>&1)
check "$(python3 - "$T/s18-picks" "$T/s18-cenv" "$T/s18-priv-dir" "$T/s18-cgate.jsonl" <<'PY'
import json, os, sys
picks = [json.loads(l) for l in open(sys.argv[1])]
envs = [json.loads(l) for l in open(sys.argv[2])]
srcs = sorted({json.loads(l)["source"] for l in open(sys.argv[4])})
repos = [p[p.index("--repo") + 1] for p in picks]
print(len(picks) >= 5, all(os.path.isabs(r) for r in repos), bool(envs) and all(e == sys.argv[3] for e in envs), srcs)
PY
)" "True True True ['client/secret']" "S18 Claude shadow: relative/tilde --repo and --as expand and route registered owner through account pick"
: > "$T/s18-picks"; : > "$T/s18-cenv"; : > "$T/s18-cgate.jsonl"
(cd "$T" && unset CLAUDE_CONFIG_DIR CLAUDE_CODE_OAUTH_TOKEN ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN && \
  HOME="$S18H" REGATTA_CONFIG="$S18CFG" CLAUDE_REPOS_JSON="$S18CFG/wharf/repos.json" \
  GATE_TABLE="$T/s18-row.json" GATE_ACCOUNT="$T/s18-acct" CLAUDE_BIN="$T/s18-claude" GATE_LOG="$T/s18-cgate.jsonl" \
  S18_PICK_LOG="$T/s18-picks" S18_PRIV_DIR="$T/s18-priv-dir" S18_CLAUDE_ENV="$T/s18-cenv" \
  python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/s18-unreg" --no-model >/dev/null 2>&1)
check "$(python3 - "$T/s18-picks" "$T/s18-cenv" <<'PY'
import json, sys
picks = [json.loads(l) for l in open(sys.argv[1])]
envs = [json.loads(l) for l in open(sys.argv[2])]
print(len(picks), bool(envs) and all(e is None for e in envs))
PY
)" "0 True" "S18 Claude shadow: unregistered owner keeps bare route and makes no login pick"
: > "$T/s18-picks"; : > "$T/s18-cenv"
(cd "$T" && unset CLAUDE_CONFIG_DIR CLAUDE_CODE_OAUTH_TOKEN ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN && \
  HOME="$S18H" REGATTA_CONFIG="$S18CFG" CLAUDE_REPOS_JSON="$S18CFG/wharf/repos.json" \
  GATE_TABLE="$T/s18-row.json" GATE_ACCOUNT="$T/s18-acct" CLAUDE_BIN="$T/s18-claude" \
  S18_PICK_LOG="$T/s18-picks" S18_PRIV_DIR="$T/s18-priv-dir" S18_CLAUDE_ENV="$T/s18-cenv" \
  python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/s18-guard/$GUARD" --as "$S18P/open" --no-model >/dev/null 2>"$T/s18-cerr.txt")
has "$T/s18-cerr.txt" "review-gate: Claude shadow skipped: open is not sent to Anthropic" "S18 Claude shadow: guarded copy vs open owner skips before any pick or call"
check "$(wc -l < "$T/s18-picks" | tr -d ' ') $(wc -l < "$T/s18-cenv" | tr -d ' ')" "0 0" "  no account pick or Claude call made"

echo "the table (settings/models.json through bin/gate)"
python3 "$B/review-gate" plan --repo "$T/r150" > "$T/plan.txt" 2>&1
has "$T/plan.txt" "subagent_type reviewer-high (effort: high), provider claude" "plan prints the reviewer row's provider"
has "$T/plan.txt" "code-review: subagent_type code-reviewer, provider claude" "…and the code-review row's"
cp "$T/table.json" "$T/models.json"
G() { GATE_TABLE="$T/models.json" "$GATE" "$@" >/dev/null; }
G set review-gate.same-shadow provider=off
: > "$T/jev.jsonl"
GATE_TABLE="$T/models.json" python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$R" > "$T/out8.txt" 2>"$T/err8.txt"
has "$T/err8.txt" "review-gate: shadow off (settings/models.json review-gate.same-shadow)" "shadow row off: the note on stderr"
check "$(wc -l < "$T/jev.jsonl" | tr -d ' ')" "0" "…and no call"
has "$T/out8.txt" "1 merged · Opus medium" "…the merge itself unchanged"
G set review-gate.merge provider=off
rm -f "$T/seen.txt"
GATE_TABLE="$T/models.json" python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$R" > "$T/out9.txt" 2>&1
has "$T/out9.txt" "⚠ merge model off in settings/models.json: lists unmerged" "merge row off: lists unmerged, said so"
check "$([ -f "$T/seen.txt" ] && echo called || echo none)" "none" "…and no claude call"
G set review-gate.merge provider=claude model=sonnet effort=low
GATE_TABLE="$T/models.json" python3 "$B/review-gate" merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$R" > "$T/out10.txt" 2>&1
has "$T/seen.txt" "--model sonnet --effort low" "a flipped merge row is the model called"
has "$T/out10.txt" "· Sonnet low \$0.210" "…and the header names it"
G set review-gate.reviewer provider=codex
GATE_TABLE="$T/models.json" python3 "$B/review-gate" plan --repo "$T/r50" > "$T/plan3.txt" 2>&1
check "$?" "1" "plan refuses a review row it has no agent for"
has "$T/plan3.txt" "review-gate.reviewer: provider codex has no review agent here" "…saying which"
G set review-gate.reviewer provider=claude
G set review-gate.code-review provider=off when_off=skip
GATE_TABLE="$T/models.json" python3 "$B/review-gate" plan --repo "$T/r50" > "$T/plan4.txt" 2>&1
has "$T/plan4.txt" "code-review: off in settings/models.json — not spawned" "a review row off + skip: plan names no agent"

echo "real reviewer head shapes (a 2026-10-02 sweep of 9 reports lost 21 of 74 blocks)"
cat > "$T/rev2.txt" <<'EOF'
scripts/templates.py:241-257, 294 — a range then a second place
verdict: WRONG
evidence: probe

scripts/deploy.py:280 + home-assistant/tests.yaml:19 — two files
**Verdict:** WRONG

scripts/ha.py (this branch) — a parenthetical after the path
verdict: **STALE-REASON**

home-assistant/automations/living_dimmers/*.yaml — a glob
Verdict: OK-BUT

The whole approach is unverified, no path at all
verdict: UNVERIFIABLE

.claude/workflow.json:3 — a dotfile
verdict: OK-BUT

ABSPATH/f.py:7 — an absolute path
verdict: WRONG
EOF
sedi "s#ABSPATH#$T/r1000#" "$T/rev2.txt"
echo '[{"file": ".claude/workflow.json", "line": 3, "summary": "dot", "failure_scenario": "x"}]' > "$T/cr2.txt"
mkdir -p "$T/r1000/.claude" && printf 'a\nb\nc\n' > "$T/r1000/.claude/workflow.json"
python3 "$B/review-gate" merge --reviewer "$T/rev2.txt" --code-review "$T/cr2.txt" --repo "$T/r1000" --no-model --no-shadow > "$T/out6.txt" 2>&1
has "$T/out6.txt" "7 from the reviewer" "every verdict block kept, whatever its head"
has "$T/out6.txt" "scripts/templates.py:241 · reviewer" "range: file and first line"
has "$T/out6.txt" "(cites scripts/templates.py:241-257, 294)" "range: the head kept as written"
has "$T/out6.txt" "(cites scripts/deploy.py:280 + home-assistant/tests.yaml:19)" "two files: both kept"
has "$T/out6.txt" "reviewer [STALE-REASON] (cites scripts/ha.py (this branch))" "bold verdict and a parenthetical"
has "$T/out6.txt" "home-assistant/automations/living_dimmers/*.yaml · reviewer" "glob path"
has "$T/out6.txt" "S? · ? · reviewer" "no path: kept, file ?"
has "$T/out6.txt" "S? · .claude/workflow.json:3 · reviewer" "dotfile keeps its dot"
has "$T/out6.txt" "S? · f.py:7 · reviewer" "absolute path made relative"
check "$(grep -c 'cited file not in the worktree' "$T/out6.txt")" "4" "only the four fixture paths absent from the repo are flagged"
python3 "$B/review-gate" merge --reviewer "$T/nonexistent" --code-review "$T/cr2.txt" > "$T/out7.txt" 2>&1
check "$?" "0" "an unreadable report still exits 0"
has "$T/out7.txt" "⚠ cannot read" "and says so"

echo "plumb absent (G7): usage-report and tier_check not found — the default tier, the log in the core's log dir"
# A tree with the core and wharf only, and a config naming no legacy checkout.
mkdir -p "$T/tree/.claude-plugin" "$T/tree/modules" "$T/g7-cfg/regatta"; : > "$T/tree/.claude-plugin/marketplace.json"
cp -R "$M/../regatta" "$T/tree/modules/regatta"; cp -R "$M" "$T/tree/modules/wharf"
echo "$T/g7-logs" > "$T/g7-cfg/regatta/log-dir"
[ -n "$TC" ] && week 85   # a tight week tier_check would read: absent, the tiers stay normal
g7() { REGATTA_CONFIG="$T/g7-cfg" python3 "$T/tree/modules/wharf/bin/review-gate" "$@"; }
check "$(g7 plan --repo "$T/r1500" --json 2>/dev/null | python3 -c "import json,sys; p=json.load(sys.stdin); print(p['tier'], p['budget'], p['reviewer']['agent'])")" \
      "large normal reviewer" "plan with no tier_check: the default tier"
g7 plan --repo "$T/r50" > "$T/g7-plan.txt" 2>&1
has "$T/g7-plan.txt" "week not read (tier_check.py not installed)" "  and says why the week is unread"
rm -rf "$T/g7-logs"
(unset REVIEW_GATE_LOG; g7 merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow > "$T/g7-merge.txt" 2>&1)
check "$(wc -l < "$T/g7-logs/review-gate.jsonl" 2>/dev/null | tr -d ' ')" "1" "merge with no usage-report: the log line in the core's log dir"
has "$T/g7-merge.txt" "usage data folder not read (usage-report not installed)" "  said once"
(unset REVIEW_GATE_LOG; g7 merge --reviewer "$T/rev.txt" --code-review "$T/cr.txt" --repo "$T/rse" --no-model --no-shadow --phase finish >/dev/null 2>&1)
check "$(python3 -c "import json; r=[json.loads(l) for l in open('$T/g7-logs/review-gate.jsonl')][-1]; print(r['phase'], sorted(r['dials'].items()))")" \
  "finish [('wharf/review-readers', 'pair'), ('wharf/review-tiers', 'one=100,xhigh=1000')]" "  --phase finish with no wharf-runs: omits landing dials cleanly (G7)"

echo "review-quality S1: merge writes per-finding items, merge_id and optional readers on review-gate.jsonl"
cat > "$T/rqs1-check.py" <<'PY'
import hashlib, json, os, subprocess, sys
rg_bin, repo, rev_f, cr_f, log_f, tmp = sys.argv[1:7]

def run(*extra, env_extra=None):
    env = dict(os.environ, REVIEW_GATE_LOG=log_f)
    if env_extra:
        env.update(env_extra)
    r = subprocess.run([sys.executable, rg_bin, "merge", "--repo", repo, "--phase", "build", "--no-shadow", *extra],
                       env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r

if os.path.exists(log_f):
    os.unlink(log_f)
# 1. With merge model (fake claude merges R1+C1, ranks C2 S1 and R1/R2/C1/C3 S2) and --readers
readers = [{"role": "reviewer", "cli": "codex", "model": "gpt-5.4", "effort": "high"},
           {"role": "code_review", "cli": "codex", "model": "gpt-5.4", "effort": "xhigh"}]
run("--reviewer", rev_f, "--code-review", cr_f, "--readers", json.dumps(readers))
# 2. Same findings with --no-model: all severities S?, all sent=True, unmerged, no --readers
run("--reviewer", rev_f, "--code-review", cr_f, "--no-model")
# 3. Empty reports: items is [] (present, distinct from pre-S1 lines without items)
empty_r, empty_c = os.path.join(tmp, "rqs1-empty-r.txt"), os.path.join(tmp, "rqs1-empty-c.txt")
open(empty_r, "w").write("NO_FINDINGS\n")
open(empty_c, "w").write("[]\n")
run("--reviewer", empty_r, "--code-review", empty_c, "--no-model")
# 4. Duplicate findings at same file:line with same claim get distinct deterministic ids; invalid --readers warns only
dup_r = os.path.join(tmp, "rqs1-dup-r.txt")
open(dup_r, "w").write("f.py:12 — exact same defect\nverdict: WRONG\n\nf.py:12 — exact same defect\nverdict: WRONG\n")
r_bad = run("--reviewer", dup_r, "--code-review", empty_c, "--no-model", "--readers", "{bad")
assert "--readers ignored" in r_bad.stderr, r_bad.stderr
# 5. Stability: adding an S1 finding that shifts sort order preserves an existing item's id
rev_only = os.path.join(tmp, "rqs1-one-r.txt")
open(rev_only, "w").write("f.py:12 — the loop dereferences `cfg` before the null check\nverdict: WRONG\n")
run("--reviewer", rev_only, "--code-review", empty_c, "--no-model")
# 6. Dedicated fake claude ranking R1=S3 (WRONG -> sent=True) and R2=S3 (STALE-REASON -> sent=False)
fake_s3 = os.path.join(tmp, "rqs1-fake-s3")
with open(fake_s3, "w") as fh:
    fh.write(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "sys.stdin.read()\n"
        "ans = {'severity': {'R1': 0, 'R2': 0, 'C1': 0, 'C2': 2, 'C3': 1}, 'same': {'R1~C1': 0.9}}\n"
        "print(json.dumps({'result': '```json\\n' + json.dumps(ans) + '\\n```', 'total_cost_usd': 0.1}))\n"
    )
os.chmod(fake_s3, 0o755)
run("--reviewer", rev_f, "--code-review", cr_f, env_extra={"CLAUDE_BIN": fake_s3})

# 7. Leading [S1|S2|S3|S?] tag in vendor reviewer claim is stripped from claim_hash (matches untagged claim)
sev_r = os.path.join(tmp, "rqs1-sev-r.txt")
open(sev_r, "w").write("f.py:12 — [S2] id is ok\nverdict: WRONG\n\nf.py:20 — [state] guard skips lock\nverdict: WRONG\n")
run("--reviewer", sev_r, "--code-review", empty_c, "--no-model")
# 8. A lone finding whose words hold a line separator: the line stays one line to a reader that uses splitlines(),
#    and it names the session that merged by a hash alone
sep_c = os.path.join(tmp, "rqs1-sep-c.txt")
open(sep_c, "w").write(json.dumps([{"file": "f.py", "line": 30, "summary": "splits on \u2028 and \x85 here",
                                    "failure_scenario": "x"}]))
run("--reviewer", empty_r, "--code-review", sep_c, "--no-model", env_extra={"CLAUDE_CODE_SESSION_ID": "s-rqs1"})

text = open(log_f, encoding="utf-8").read()
rows = [json.loads(l) for l in text.splitlines()]
assert len(rows) == 8, len(rows)
m1, m2, m3, m4, m5, m6, m7, m8 = rows
assert "\u2028" in m8["items"][0]["claim"], m8["items"]
assert m8["run"] == hashlib.sha256(b"s-rqs1").hexdigest()[:12] and "s-rqs1" not in text, m8.get("run")
# merge_id unique across all lines
mids = [r["merge_id"] for r in rows]
assert all(isinstance(x, str) and len(x) == 16 for x in mids) and len(set(mids)) == 8, mids
# readers normalized (code_review -> code-review) when passed, omitted when absent or invalid
assert m1["readers"] == [{"role": "reviewer", "cli": "codex", "model": "gpt-5.4", "effort": "high"},
                         {"role": "code-review", "cli": "codex", "model": "gpt-5.4", "effort": "xhigh"}], m1.get("readers")
assert "readers" not in m2 and "readers" not in m4, (m2.get("readers"), m4.get("readers"))
# items on merged run (m1): 4 items in printed order: S1(C2), S2(R1+C1, WRONG), S2(R2, f.py), S2(C3, gone.py)
items = m1["items"]
assert len(items) == 4, items
assert [(it["severity"], it["sources"], it["wrong"], it["sent"], it["file"], it["line"]) for it in items] == [
    ("S1", ["code-review"], False, True, "f.py", 30),
    ("S2", ["reviewer", "code-review"], True, True, "f.py", 12),
    ("S2", ["reviewer"], False, True, "f.py", 4000),
    ("S2", ["code-review"], False, True, "gone.py", 1),
], items
# S3 items on m6: S3 with WRONG is sent=True, S3 without WRONG is sent=False
assert [(it["severity"], it["sources"], it["wrong"], it["sent"], it["file"], it["line"]) for it in m6["items"]] == [
    ("S1", ["code-review"], False, True, "f.py", 30),
    ("S2", ["code-review"], False, True, "gone.py", 1),
    ("S3", ["reviewer", "code-review"], True, True, "f.py", 12),
    ("S3", ["reviewer"], False, False, "f.py", 4000),
], m6["items"]
# claim_hash matches sha256(normalized claim)[:16] and merged item keeps secondary member locally
merged_it = items[1]
want_hash = hashlib.sha256(" ".join(merged_it["claim"].lower().split()).encode()).hexdigest()[:16]
assert merged_it["claim_hash"] == want_hash, (merged_it["claim_hash"], want_hash)
assert len(merged_it["members"]) == 1 and merged_it["members"][0]["line"] == 13, merged_it
assert "members" not in items[0], items[0]
# --no-model (m2): 5 unmerged items, all S? and sent=True
assert len(m2["items"]) == 5 and all(it["severity"] == "S?" and it["sent"] is True for it in m2["items"]), m2["items"]
# empty merge (m3): items == []
assert m3["items"] == [], m3["items"]
# duplicate disambiguation (m4): two items with same claim_hash get distinct ids
assert len(m4["items"]) == 2 and m4["items"][0]["claim_hash"] == m4["items"][1]["claim_hash"]
assert m4["items"][0]["id"] != m4["items"][1]["id"], m4["items"]
# stable id across sort order changes: R1 in m1 (position 2, merged) has same id as R1 alone in m5 (position 1)
assert m1["items"][1]["id"] == m5["items"][0]["id"], (m1["items"][1], m5["items"][0])
# leading [S2] stripped before claim_hash, while non-severity [state] stays intact
assert m7["items"][0]["claim_hash"] == hashlib.sha256(b"id is ok").hexdigest()[:16], m7["items"][0]
assert m7["items"][1]["claim_hash"] == hashlib.sha256(b"[state] guard skips lock").hexdigest()[:16], m7["items"][1]
print("rqs1_ok")
PY
check "$(python3 "$T/rqs1-check.py" "$B/review-gate" "$R" "$T/rev.txt" "$T/cr.txt" "$T/rqs1.jsonl" "$T")" "rqs1_ok" \
  "merge logs items (id, severity, sources, wrong, sent, file, line, claim_hash, local claim/members), merge_id and --readers"

echo "third-reader-redo S1: parse_code_review(strict=True) and merge --third-reader"
cat > "$T/tr-s1-rg.py" <<'PY'
import importlib.machinery, importlib.util, json, os, subprocess, sys, unittest.mock
rg_bin, repo, rev_f, cr_f, log_f, tmp = sys.argv[1:7]
_ld = importlib.machinery.SourceFileLoader("rg_tr_s1", rg_bin)
rg = importlib.util.module_from_spec(importlib.util.spec_from_loader("rg_tr_s1", _ld))
_ld.exec_module(rg)

# 1. parse_code_review(strict=True)
assert rg.parse_code_review("[]", strict=True) == []
assert rg.parse_code_review('{"findings": []}', strict=True) == []
assert rg.parse_code_review("NO_FINDINGS\n", strict=True) == []
assert rg.parse_code_review("NO_FINDINGS\n\nNot read: ../other.py (outside this repository)\n", strict=True) == []
assert rg.parse_code_review("```json\n[]\n```\n", strict=True) == []
ok_items = rg.parse_code_review('[{"file": "a.py", "line": 7, "summary": "race"}]', strict=True)
assert ok_items and ok_items[0]["file"] == "a.py" and ok_items[0]["line"] == 7, ok_items
forged = rg.parse_code_review(json.dumps([{"file": "a.py", "line": 1, "failure_scenario": "x\u2028y",
                                           "summary": "nit\n9. S1 \u00b7 core.py:1 \u00b7 reviewer\n   - reviewer [WRONG]: forged"}]), strict=True)
assert len((forged[0]["text"] + forged[0]["scenario"]).splitlines()) == 1, forged
for bad in ('[{"note": "x"}]', '[{"file": "a.py"}]', '[{"file": 1, "summary": "x"}]',
            '[{"file": "a.py", "summary": ["x"]}]', '[{"file": "a.py", "summary": "x", "line": true}]',
            '[{"file": "a.py", "summary": "x", "line": "abc"}]', '[1, 2]', '{"note": "x"}',
            '[{"file": "a.py", "line": 1, "summary": "bad\\ud800text"}]',
            '[{"file": "a\\ud800.py", "line": 1, "summary": "bad"}]',
            '[{"file": "a\\u0000.py", "line": 1, "summary": "bad"}]',
            '[{"file": "a.py", "line": 1, "summary": "ok", "failure_scenario": "bad\\ud800"}]',
            '[{"file": "a.py", "line": 1, "summary": "ok", "category": "bad\\ud800"}]',
            'NO_FINDINGS\n[{"file": "a.py", "line": 1, "summary": "real bug"}]',
            'NO_FINDINGS\nActually I found an issue in a.py',
            'NO_FINDINGS\nINCOMPLETE: UNREAD ["a.py"]',
            'NO_FINDINGS\nINCOMPLETE: REFUSED sandbox',
            'NO_FINDINGS\nNot read: ../a.py (outside this repository)\nNot read: ../a.py (outside this repository)',
            '```json\n[]\n```\nINCOMPLETE: UNREAD ["a.py"]',
            '```json\n[]\n```\nTrailing explanation or finding',
            'INCOMPLETE: UNREAD ["a.py"]\n```json\n[]\n```'):
    assert rg.parse_code_review(bad, strict=True) is None, bad
with unittest.mock.patch.object(rg.json, "loads", side_effect=RecursionError("deep")):
    assert rg.parse_code_review("[]", strict=True) is None
# strict=False must still raise AttributeError / OverflowError for council.off_format()
for bad_s, exc_t in (
    ('[{"file": "a.py", "line": 1, "summary": ["x"]}]', AttributeError),
    ('[{"file": "a.py", "line": Infinity, "summary": "x"}]', OverflowError),
):
    raised = None
    try:
        rg.parse_code_review(bad_s)
    except exc_t as e:
        raised = e
    assert raised is not None, (bad_s, exc_t)
# _load_third_reader catches NUL byte ValueError in path
_, nul_meta, nul_note = rg._load_third_reader(os.path.join(tmp, "bad\x00path.json"), repo, "build")
assert nul_meta["ran"] is False and nul_meta["state"] == "unreadable" and nul_note, (nul_meta, nul_note)

head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
if os.path.exists(log_f):
    os.unlink(log_f)

def run_m(phase, *extra):
    r = subprocess.run([sys.executable, rg_bin, "merge", "--repo", repo, "--phase", phase, "--no-model", "--no-shadow",
                        "--reviewer", rev_f, "--code-review", cr_f, *extra],
                       env=dict(os.environ, REVIEW_GATE_LOG=log_f), capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r

rep_ok = os.path.join(tmp, "tr-rep-ok.json")
open(rep_ok, "w").write(json.dumps([{"file": "z.py", "line": 4, "summary": "third finding"}]))
rcpt_ok = os.path.join(tmp, "tr-rcpt-ok.json")
open(rcpt_ok, "w").write(json.dumps({"ran": True, "state": "ok", "commit": head, "report": rep_ok,
                                     "model": "gemini-4-neon-xhigh", "seconds": 12.34, "tokens": {"in": 100}}))
rcpt_nf = os.path.join(tmp, "tr-rcpt-nf.json")
open(rcpt_nf, "w").write(json.dumps({"ran": True, "state": "ok", "commit": head, "text": "NO_FINDINGS\n"}))
rcpt_stale = os.path.join(tmp, "tr-rcpt-stale.json")
open(rcpt_stale, "w").write(json.dumps({"ran": True, "state": "ok", "commit": "f" * 40, "text": "[]"}))
rcpt_bogus = os.path.join(tmp, "tr-rcpt-bogus.json")
open(rcpt_bogus, "w").write(json.dumps({"ran": True, "state": "ok", "commit": head, "text": '[{"note": "x"}]',
                                        "seconds": 10**400, "tokens": {"huge": 10**400, "ok": 5}}))
rcpt_int = os.path.join(tmp, "tr-rcpt-int.json")
open(rcpt_int, "w").write(json.dumps({"ran": 1, "state": "ok", "commit": head, "text": "[]"}))
rcpt_skip = os.path.join(tmp, "tr-rcpt-skip.json")
open(rcpt_skip, "w").write(json.dumps({"ran": False, "state": "cap", "why": "cap\nreached"}))
rcpt_noran = os.path.join(tmp, "tr-rcpt-noran.json")
open(rcpt_noran, "w").write(json.dumps({"commit": "f" * 40, "findings": []}))
rcpt_failed_noran = os.path.join(tmp, "tr-rcpt-failed-noran.json")
open(rcpt_failed_noran, "w").write(json.dumps({"state": "failed", "why": "timeout", "findings": []}))
rcpt_bare_list = os.path.join(tmp, "tr-rcpt-bare-list.json")
open(rcpt_bare_list, "w").write("[]")
rcpt_bare_nf = os.path.join(tmp, "tr-rcpt-bare-nf.txt")
open(rcpt_bare_nf, "w").write("NO_FINDINGS\n")
rcpt_nul_rep = os.path.join(tmp, "tr-rcpt-nul-rep.json")
open(rcpt_nul_rep, "w").write(json.dumps({"ran": True, "state": "ok", "commit": head, "report": "/tmp/bad\x00rep.json"}))
rcpt_empty_txt = os.path.join(tmp, "tr-rcpt-emptytxt.json")
open(rcpt_empty_txt, "w").write(json.dumps({"ran": True, "state": "ok", "commit": head, "text": "", "report": rep_ok}))
rcpt_surr = os.path.join(tmp, "tr-rcpt-surr.json")
open(rcpt_surr, "w").write(json.dumps({"ran": True, "state": "ok", "commit": head,
                                       "text": '[{"file": "a.py", "line": 1, "summary": "bad\\ud800text"}]'}))
rcpt_incomp = os.path.join(tmp, "tr-rcpt-incomp.json")
open(rcpt_incomp, "w").write(json.dumps({"ran": True, "state": "ok", "commit": head,
                                         "text": 'NO_FINDINGS\nINCOMPLETE: UNREAD ["a.py"]'}))

# 2. --phase finish ignores --third-reader completely
r_fin = run_m("finish", "--third-reader", rcpt_ok)
assert "--third-reader ignored" in r_fin.stderr and "third-reader" not in r_fin.stdout, (r_fin.stdout, r_fin.stderr)
# 3. --phase build merges third-reader into output, items, readers, third_reader
r_ok = run_m("build", "--third-reader", rcpt_ok)
assert "1 from third-reader" in r_ok.stdout and "z.py:4 · third-reader" in r_ok.stdout, r_ok.stdout
# 4. --phase build with NO_FINDINGS still sets ran: True and adds third-reader to readers
r_nf = run_m("build", "--third-reader", rcpt_nf)
assert "0 from third-reader" in r_nf.stdout, r_nf.stdout
# 5. stale, bogus+OverflowError, truthy-int ran:1, unreadable, ran:False, missing-ran, bare files, NUL report, lone surrogate, trailing INCOMPLETE all preserve R+C merge
for path in (rcpt_stale, rcpt_bogus, rcpt_int, os.path.join(tmp, "tr-missing.json"), rcpt_skip,
             rcpt_noran, rcpt_failed_noran, rcpt_bare_list, rcpt_bare_nf, rcpt_nul_rep, rcpt_surr, rcpt_incomp):
    r_f = run_m("build", "--third-reader", path)
    assert "from the reviewer" in r_f.stdout and "from third-reader" not in r_f.stdout, (path, r_f.stdout)
r_et = run_m("build", "--third-reader", rcpt_empty_txt)
assert "1 from third-reader" in r_et.stdout, r_et.stdout

rows = [json.loads(l) for l in open(log_f)]
m_fin, m_ok, m_nf, m_stale, m_bogus, m_int, m_miss, m_skip, m_noran, m_fnoran, m_blist, m_bnf, m_nul, m_surr, m_incomp, m_et = rows
assert "third_reader" not in m_fin and "readers" not in m_fin, m_fin
assert m_ok["third_reader"]["ran"] is True and m_ok["third_reader"]["findings"] == 1, m_ok["third_reader"]
assert any("third-reader" in it["sources"] for it in m_ok["items"]), m_ok["items"]
assert any(rd["role"] == "third-reader" and rd["cli"] == "antigravity" for rd in m_ok.get("readers", [])), m_ok.get("readers")
# the third reader is no slot's: a Claude build it read beside is never stamped as its vendor's (review-quality S5)
assert "cli" not in m_ok and "cli" not in m_nf, (m_ok.get("cli"), m_nf.get("cli"))
assert m_nf["third_reader"]["ran"] is True and m_nf["third_reader"]["findings"] == 0, m_nf["third_reader"]
assert any(rd["role"] == "third-reader" for rd in m_nf.get("readers", [])), m_nf.get("readers")
assert m_stale["third_reader"]["ran"] is False and m_stale["third_reader"]["state"] == "stale", m_stale["third_reader"]
assert m_bogus["third_reader"]["ran"] is False and m_bogus["third_reader"]["state"] == "off-format", m_bogus["third_reader"]
assert m_bogus["third_reader"]["seconds"] is None and m_bogus["third_reader"]["tokens"] == {"ok": 5}, m_bogus["third_reader"]
assert m_int["third_reader"]["ran"] is False and m_int["third_reader"]["state"] == "off-format", m_int["third_reader"]
assert m_miss["third_reader"]["ran"] is False and m_miss["third_reader"]["state"] == "unreadable", m_miss["third_reader"]
assert m_skip["third_reader"]["ran"] is False and m_skip["third_reader"]["state"] == "cap" and m_skip["third_reader"]["why"] == "cap reached", m_skip["third_reader"]
for m in (m_noran, m_fnoran, m_blist, m_bnf, m_surr, m_incomp):
    assert m["third_reader"]["ran"] is False and m["third_reader"]["state"] == "off-format", m["third_reader"]
assert m_nul["third_reader"]["ran"] is False and m_nul["third_reader"]["state"] == "unreadable", m_nul["third_reader"]
assert m_et["third_reader"]["ran"] is True and m_et["third_reader"]["findings"] == 1, m_et["third_reader"]
for m in (m_stale, m_bogus, m_int, m_miss, m_skip, m_noran, m_fnoran, m_blist, m_bnf, m_nul, m_surr, m_incomp):
    assert "readers" not in m, m.get("readers")
# metadata a UTF-8 log push could not encode is mended, key and value
json.dumps(rg._third_meta(True, "ok\ud800", "w\ud800", {"model": "m\ud800", "cli": "c\ud800", "effort": "e\ud800", "tokens": {"k\ud800": 1}}),
           ensure_ascii=False).encode("utf-8")
# a third finding the model calls the same as both joins its best match alone: R1 and C1, told apart, stay two items
three = os.path.join(tmp, "tr-three.json")
open(three, "w").write(json.dumps({"ran": True, "commit": head, "text": json.dumps([{"file": "q.py", "line": 5, "summary": "t"}])}))
for r1c1, r1t1, want in ((0.02, 0.9, [["code-review"], ["reviewer", "third-reader"]]), (0.02, 0.7, [["code-review", "third-reader"], ["reviewer"]]),
                         (0.9, 0.9, [["code-review", "reviewer", "third-reader"]])):
    answer = ({}, {"R1~C1": r1c1, "R1~T1": r1t1, "C1~T1": 0.8}, 0.0)
    with unittest.mock.patch.object(rg, "ask_merge", return_value=answer), \
            unittest.mock.patch.object(rg.gate, "resolve", return_value={"model": "stub"}), \
            unittest.mock.patch.object(rg, "model_label", return_value="stub"), \
            unittest.mock.patch.object(rg, "_log") as logged:
        rg.merge("q.py:5 \u2014 [S2] r\nverdict: WRONG\nevidence: e\nfix: f\n", '[{"file": "q.py", "line": 5, "summary": "c"}]', repo,
                 use_shadow=False, phase="build", third_reader_path=three)
    groups = logged.call_args[0][10]
    assert sorted(sorted(f["src"] for f in g) for _s, g in groups) == want, (r1c1, groups)
# a cited file that exists and does not read is a note, never a lost merge (root reads a mode-000 file: open is stubbed)
item = {"file": sys.argv[1], "line": 4}
with unittest.mock.patch("builtins.open", side_effect=PermissionError(13, "Permission denied")):
    assert rg.exists_note(repo, item) == "cited file does not read"
print("tr_s1_rg_ok")
PY
check "$(python3 "$T/tr-s1-rg.py" "$B/review-gate" "$R" "$T/rev.txt" "$T/cr.txt" "$T/tr-s1.jsonl" "$T")" "tr_s1_rg_ok" \
  "parse_code_review(strict=True) and merge --third-reader (build-only, NO_FINDINGS, faults/OverflowError preserve R+C)"

echo "the finish skill's unattended loop: what it tells a landing to run, its allow rules let it run (landing-fixes-in-run)"
# the skill is SKILL.md and the files it sends a run to (finish-diet): the loop is review-loop.md's
SK="$T/finish-skill.md"; AFR="$M/../wharf-runs/bin/autofinish-run"
{ cat "$M/skills/finish/SKILL.md"; for f in "$M"/skills/finish/*.md; do [ "${f##*/}" = SKILL.md ] || cat "$f"; done; } > "$SK"
python3 - "$M/skills/finish/review-loop.md" > "$T/ask-order.txt" <<'PY2'
import sys
text = open(sys.argv[1]).read()
fix = text.index("  2. **Fix**")
check = text.index("3. **Check**", fix)
record = text.index("4. **Record**", check)
again = text.index("5. **Again**", record)
commit = text.index("Ask: <the brief>#D<n>", fix)
relay = text.index("`bin/ask relay <the brief> D<n> --no-stand`", fix)
end = text.index("--outcome asked", fix)
assert fix < check < commit < relay < record < end < again, "ask brief must follow curation/check and precede relay, record and asked end"
print("curate/check, commit ask brief, relay, record, end asked")
PY2
check "$?" "0" "a mixed round curates and checks before committing its ask brief, then relays, records and ends asked"
check "$(grep -c 'Stood-Item:' "$M/skills/finish/curate.md")" "2" \
  "a rebuild keeps each Stood-Item: line and step 9 proves it: lost, an item that stood reads open (no-skipper-stands)"
# keel-table-options S3: keel refuses an item whose options are only a table's rows, so the loop asks for bullets
tr -s '\n ' '  ' < "$M/skills/finish/review-loop.md" > "$T/loop-line.txt"
has "$T/loop-line.txt" "its options as \`- A — …\` bullets, the trade-offs table under them, a row per option led by its letter alone" "the loop asks for a choice's options as bullets, the trade-offs table under them"
lacks "$T/loop-line.txt" "its options' trade-offs table" "  and nowhere for the options as a table"
if [ -f "$AFR" ]; then
  python3 - "$SK" "$AFR" > "$T/fl.txt" <<'PY2'
import fnmatch, re, sys
from importlib.machinery import SourceFileLoader
text = re.sub(r"\s*\n\s*", " ", open(sys.argv[1]).read())   # a span the skill wraps reads as one line
rules = [t.split("/", 2)[2] for t in SourceFileLoader("afr", sys.argv[2]).load_module().FINISH_TOOLS if "build-review" in t]
spans = sorted(set(m.group(1) for m in re.finditer(r"`(build-review [^`]+)`", text)))
for sp in spans:   # a rule is `Bash(<root>/modules/<module>/bin/<tool>*)`; the span is what follows `bin/`
    ok = any(fnmatch.fnmatchcase(sp, r + "*") for r in rules)
    print(("allowed " if ok else "DENIED ") + sp)
PY2
  check "$(grep -c '^DENIED ' "$T/fl.txt")" "0" "every build-review command the skill names is one the landing's FINISH_TOOLS allow (AGENTS.md Traps: a path a prompt hands a session)"
  grep '^DENIED ' "$T/fl.txt" | sed 's/^/         | /'
  check "$(grep -E '^allowed build-review (round|end) <this worktree> --phase finish' "$T/fl.txt" | cut -d' ' -f3 | sort -u | tr '\n' ' ')" "end round " "  its round and end by the finish phase, right after the worktree, as the rule names them"
  check "$(grep -c '^allowed build-review picks ' "$T/fl.txt")" "1" "  and the picks it takes or stops on"
  check "$(python3 -c 'import sys; from importlib.machinery import SourceFileLoader as L; print("helm/bin/ask apply" in L("afr_ask", sys.argv[1]).load_module().FINISH_TOOLS)' "$AFR")" \
    "True" "  and helm's ask apply, which G4 runs for pending board feedback in the landing's worktree"
else
  echo "  --   skipped: no wharf-runs beside wharf (its allow rules live there)"
fi
fl() { tr '\n' ' ' < "$SK" | tr -s ' '; }
case "$(fl)" in *'`Taken unattended (the landing by <the launch'"'"'s by>, <date>): <pick>'*) echo "  ok   a pick taken is named in the report as Taken unattended (the landing by …), the PR body";;
  *) echo "  FAIL the skill no longer names the taken pick's line"; fails=$((fails+1));; esac
case "$(fl)" in *'<dispatch'"'"'s path> <branch> --repo <the primary checkout> --priority <it>'*) echo "  ok   a review stop's Do this now is the fix round's dispatch at the landing's priority";;
  *) echo "  FAIL the skill no longer names the fix round's dispatch line"; fails=$((fails+1));; esac
case "$(fl)" in *'never a plain `normal` dispatch'*) echo "  ok     never a plain normal one";;
  *) echo "  FAIL the skill no longer says never a plain normal dispatch"; fails=$((fails+1));; esac

echo "review-quality S5: wharf/review-readers live limit, plan scoping and floors (R5)"
cat > "$T/rqs5-plan.py" <<'PYR5'
import json, os, subprocess, sys
from pathlib import Path

rg, r50, r200, g1, tmp = sys.argv[1:6]
tmp = Path(tmp)

def cfg_with(val=None, tag=None):
    key = tag or (val or "empty").replace("=", "_").replace(",", "_").replace(".", "_").replace(" ", "_").replace("\n", "_").replace("#", "h").replace(":", "_")
    d = tmp / ("cfg-" + key)
    d.mkdir(parents=True, exist_ok=True)
    if val is not None:
        f = d / "live/wharf/review-readers"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(val + "\n")
    return dict(os.environ, REGATTA_CONFIG=str(d))

# 1. Trial read (`review-gate limit wharf/review-readers`)
for val, want_rc, want_out in [
    (None, 0, "pair"),
    ("pair", 0, "pair"),
    ("build.claude=code-review", 0, "build.claude=code-review"),
    ("# set by owner\nbuild.claude=code-review", 0, "build.claude=code-review"),
    ("build.claude=code-review # dropped", 0, "build.claude=code-review"),
    ("build.codex=reviewer,landing.antigravity=code-review", 0, "build.codex=reviewer,landing.antigravity=code-review"),
    ("build.claude=pair", 0, "build.claude=pair"),
    ("reviewer", 2, ""),
    ("host-a:code-review", 2, ""),
    ("build.claude=none", 2, ""),
    ("finish.claude=reviewer", 2, ""),
    ("build.other=reviewer", 2, ""),
    ("build.claude=reviewer,build.claude=pair", 2, ""),
]:
    r = subprocess.run([sys.executable, rg, "limit", "wharf/review-readers"], env=cfg_with(val), capture_output=True, text=True)
    assert r.returncode == want_rc, (val, r.returncode, r.stdout, r.stderr)
    if want_rc == 0:
        assert r.stdout.strip() == want_out, (val, r.stdout)

# 2. Plan scoping by stage and CLI on ordinary medium diff (r200)
env = cfg_with("build.claude=code-review,landing.claude=reviewer,build.codex=reviewer")
def plan_of(repo, *extra, env_use=env):
    r = subprocess.run([sys.executable, rg, "plan", "--repo", repo, "--json", *extra], env=env_use, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)

pb = plan_of(r200, "--phase", "build", "--cli", "claude")
assert pb["reviewer"]["agent"] is None and pb["code_review"]["agent"] == "code-reviewer", pb
assert pb["review_road"]["readers"] == "code-review"
assert pb["dials"]["wharf/review-readers"] == "build.claude=code-review,build.codex=reviewer,landing.claude=reviewer"

pf = plan_of(r200, "--phase", "finish", "--cli", "claude")
assert pf["reviewer"]["agent"] == "reviewer-high" and pf["code_review"]["agent"] is None, pf
assert pf["review_road"]["readers"] == "reviewer"

pc = plan_of(r200, "--phase", "build", "--cli", "codex")
assert pc["reviewer"]["agent"] == "reviewer-high" and pc["code_review"]["agent"] is None, pc

pa = plan_of(r200, "--phase", "build", "--cli", "antigravity")
assert pa["reviewer"]["agent"] == "reviewer-high" and pa["code_review"]["agent"] == "code-reviewer", pa

# Text form explains the drop cleanly (and docs lane at finish does not blame docs build-loop)
txt = subprocess.run([sys.executable, rg, "plan", "--repo", r200, "--phase", "build", "--cli", "claude"],
                     env=env, capture_output=True, text=True)
assert "not spawned (wharf/review-readers: code-review)" in txt.stdout, txt.stdout
rdoc = tmp / "rdoc"
rdoc.mkdir(parents=True, exist_ok=True)
for cmd_g in (["init", "-q", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
    subprocess.run(["git", "-C", str(rdoc)] + cmd_g, check=True)
(rdoc / "docs").mkdir(exist_ok=True)
(rdoc / "docs/a.md").write_text("base\n")
subprocess.run(["git", "-C", str(rdoc), "add", "-A"], check=True)
subprocess.run(["git", "-C", str(rdoc), "commit", "-qm", "init"], check=True)
subprocess.run(["git", "-C", str(rdoc), "checkout", "-qb", "claude/h/doc"], check=True)
(rdoc / "docs/a.md").write_text("base\nmore\n")
subprocess.run(["git", "-C", str(rdoc), "commit", "-qam", "doc"], check=True)
for st_d, ph_d in (("landing", "finish"), ("attended", "attended")):   # the prose keeps its reviewer on any value
    txt_doc = subprocess.run([sys.executable, rg, "plan", "--repo", str(rdoc), "--phase", ph_d, "--cli", "claude"],
                             env=cfg_with(st_d + ".claude=code-review", tag="doc" + st_d), capture_output=True, text=True)
    assert "reviewer:    subagent_type reviewer" in txt_doc.stdout, txt_doc.stdout
    assert "code-review: not spawned in this lane" in txt_doc.stdout, txt_doc.stdout
(rdoc / "docs/a.md").write_text("base\n" + "more\n" * 250)
subprocess.run(["git", "-C", str(rdoc), "commit", "-qam", "past one"], check=True)
for st_d, ph_d in (("landing", "finish"), ("attended", "attended")):   # past `one` the code reviewer joins, unless dropped
    for word, want_code in (("reviewer", None), ("code-review", "code-reviewer"), ("pair", "code-reviewer")):
        doc = plan_of(str(rdoc), "--phase", ph_d, "--cli", "claude", env_use=cfg_with("%s.claude=%s" % (st_d, word), tag="long" + st_d + word))
        assert doc["lane"]["name"] == "docs" and doc["reviewer"]["agent"] == "reviewer-high", doc
        assert doc["code_review"]["agent"] == want_code, doc

# 3. Small diff (< one) with code-review keeps code-reviewer (never 0 readers!)
ps = plan_of(r50, "--phase", "build", "--cli", "claude")
assert ps["reviewer"]["agent"] is None and ps["code_review"]["agent"] == "code-reviewer", ps

# 4. Floors (R5): gated path, principal, and unreadable diff ALWAYS keep the pair
pg = plan_of(g1, "--phase", "build", "--cli", "claude")
assert pg["reviewer"]["agent"] is not None and pg["code_review"]["agent"] == "code-reviewer", pg
assert pg["review_road"]["readers"] == "pair"

pp = plan_of(r200, "--phase", "build", "--cli", "claude", "--principal")
assert pp["reviewer"]["agent"] == "reviewer" and pp["code_review"]["agent"] == "code-reviewer", pp
assert pp["review_road"]["readers"] == "pair"

pu = plan_of(r200, "--phase", "build", "--cli", "claude", "--base", "nosuchbase")
assert pu["reviewer"]["agent"] == "reviewer" and pu["code_review"]["agent"] == "code-reviewer", pu
assert pu["review_road"]["readers"] == "pair"

# 5. Unreadable config fails closed to pair
bad_env = cfg_with("build.claude=garbage")
pbad = plan_of(r200, "--phase", "build", "--cli", "claude", env_use=bad_env)
assert pbad["reviewer"]["agent"] == "reviewer-high" and pbad["code_review"]["agent"] == "code-reviewer", pbad
assert pbad["dials"]["wharf/review-readers"] == "pair"

# 6. review-gate merge: clean NO_FINDINGS emits no warning; vendor CLI and --stage stamp review_road accurately
rev_clean = tmp / "rev-clean.md"
cr_clean = tmp / "cr-clean.md"
rev_clean.write_text("NO_FINDINGS\n")
cr_clean.write_text("[]\n")
log_f = tmp / "rqs5-merge.jsonl"
m_env = dict(cfg_with("build.codex=code-review,landing.codex=reviewer"), REVIEW_GATE_LOG=str(log_f))
rm = subprocess.run([sys.executable, rg, "merge", "--repo", r200, "--phase", "build", "--no-model", "--no-shadow",
                     "--readers", json.dumps([{"role": "code-review", "cli": "codex", "model": "gpt-5.4", "effort": "xhigh"}]),
                     "--reviewer", str(rev_clean), "--code-review", str(cr_clean)],
                    env=m_env, capture_output=True, text=True)
assert rm.returncode == 0, rm.stderr
assert "no reviewer finding parsed" not in rm.stdout, rm.stdout
rec1 = json.loads(log_f.read_text().splitlines()[-1])
assert rec1["review_road"]["readers"] == "code-review" and rec1["review_road"]["reviewer"] is None, rec1["review_road"]

rm2 = subprocess.run([sys.executable, rg, "merge", "--repo", r200, "--phase", "build", "--cli", "codex", "--stage", "landing",
                      "--no-model", "--no-shadow",
                      "--readers", json.dumps([{"role": "reviewer", "cli": "codex", "model": "gpt-5.4", "effort": "high"}]),
                      "--reviewer", str(rev_clean), "--code-review", str(cr_clean)],
                     env=m_env, capture_output=True, text=True)
assert rm2.returncode == 0, rm2.stderr
rec2 = json.loads(log_f.read_text().splitlines()[-1])
assert rec2["phase"] == "build" and rec2["stage"] == "landing", rec2
assert rec2["review_road"]["readers"] == "reviewer" and rec2["review_road"]["code_review"] is None, rec2["review_road"]
assert (rec1["cli"], rec2["cli"]) == ("codex", "codex"), (rec1, rec2)

# NO_FINDINGS first and a finding after it: the note that says to read the report in full stays
rev_odd = tmp / "rev-odd.md"
for tail, noted in (("One concern: foo.py:42 drops the lock", True), ("[S2] the lock is dropped", True),
                    ("but modules/plumb/bin/trim:612 crashes", True), ("[S?] the limit is read twice", True), ("About 12 files read.", False)):
    rev_odd.write_text("NO_FINDINGS\n\n%s\n" % tail)
    ro = subprocess.run([sys.executable, rg, "merge", "--repo", r200, "--phase", "build", "--no-model", "--no-shadow",
                         "--reviewer", str(rev_odd), "--code-review", str(cr_clean)], env=m_env, capture_output=True, text=True)
    assert ro.returncode == 0 and ("no reviewer finding parsed" in ro.stdout) is noted, (tail, ro.stdout, ro.stderr)

# an attended loop a vendor's session runs names no readers: the line still says whose slot it was
for flag, want in ((["--cli", "codex"], "codex"), ([], None)):
    rm3 = subprocess.run([sys.executable, rg, "merge", "--repo", r200, "--phase", "attended", *flag, "--no-model", "--no-shadow",
                          "--reviewer", str(rev_clean), "--code-review", str(cr_clean)], env=m_env, capture_output=True, text=True)
    assert rm3.returncode == 0, rm3.stderr
    rec3 = json.loads(log_f.read_text().splitlines()[-1])
    assert rec3["phase"] == "attended" and rec3.get("cli") == want and "readers" not in rec3, rec3
print("rqs5_plan_ok")
PYR5
check "$(python3 "$T/rqs5-plan.py" "$B/review-gate" "$T/r50" "$T/r150" "$T/g1" "$T/rqs5" 2>&1 | tail -1)" "rqs5_plan_ok" \
  "review-quality S5: wharf/review-readers trial read, stage/CLI plan scoping, small-lane safety, R5 floors and fail-closed"

echo
[ $fails = 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }

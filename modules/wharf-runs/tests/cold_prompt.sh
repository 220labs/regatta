#!/usr/bin/env bash
# cold_prompt: every typed /finish in a claude/* worktree goes to a fresh run (autofinish E7; costs S7,
# docs/host-power-costs-2026-10-24.md). Cold or Fable: the hook starts the runner and blocks; warm: the
# prompt passes with a context line asking for the commit summary, then the runner. Moved from the
# overlay's hooks/test_hooks.sh with S7 (2026-10-24). Scratch paths only; the runner is a stand-in.
#   bash modules/wharf-runs/tests/cold_prompt.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
# The run's own inputs, unset by pattern (AGENTS.md's attended-behaviour trap: a fixed list goes stale):
# a dispatched run carries CLAUDE_UNATTENDED, the background switch and DISPATCH_*, and the hook passes
# every prompt of an unattended session untouched.
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_HOOK_NO_AUTOFINISH
for v in $(env | sed -nE 's/^((DISPATCH|RUN_SEED|SKIPPER|HELM|AUTOFINISH|COLD_PROMPT)_[A-Za-z0-9_]*)=.*/\1/p'); do unset "$v"; done
# The host never decides the hand-off's --merge (never-block S2: every host merges), whichever Mac runs the suite.
export REGATTA_LAPTOP=laptop
M="$(cd "$(dirname "$0")/.." && pwd)"
H="$M/hooks"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
. "$M/tests/config_fixture.sh"; fixture_gitconfig "$T/gitconfig"
has()   { broke has "$@" && { fails=$((fails+1)); return; }; case "$1" in *"$2"*) echo "  ok   $3";; *) echo "  FAIL $3: [$2] not in [${1:0:400}]"; fails=$((fails+1));; esac; }

echo "cold_prompt: a typed /finish goes to the launcher"
CP="$T/cold"; mkdir -p "$CP/state"
git init -q -b main "$CP/repo" && git -C "$CP/repo" commit -q --allow-empty -m init
git -C "$CP/repo" checkout -q -b claude/acct-host/2026-10-05-cold
TOP="$(cd "$CP/repo" && pwd -P)"
CPNOW=1791200000
# a transcript whose last main-chain call is <age> s old on <model> with <ctx> tokens of context
# (a subagent's later call is not it); the file is written by a plain heredoc, never inside "$(…)"
cat > "$T/tr.py" <<'EOF'
import datetime, json, sys
p, now, ago, model, ctx = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], int(sys.argv[5])
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat().replace("+00:00", "Z")
u = {"input_tokens": 2000, "cache_read_input_tokens": ctx - 12000, "cache_creation_input_tokens": 10000}
with open(p, "w") as f:
    f.write(json.dumps({"type": "user", "timestamp": iso(now - ago - 60), "message": {"content": "hi"}}) + "\n")
    f.write(json.dumps({"type": "assistant", "timestamp": iso(now - ago), "message": {"model": model, "usage": u}}) + "\n")
    f.write(json.dumps({"type": "assistant", "isSidechain": True, "timestamp": iso(now - 5), "message": {"model": "claude-haiku", "usage": u}}) + "\n")
print(p)
EOF
cptr() { python3 "$T/tr.py" "$CP/t-$1-$2-$3.jsonl" "$CPNOW" "$1" "$2" "$3"; }
printf '#!/bin/sh\necho "$@" >> "%s"\necho "started: /finish b --unattended — window \\"finish · cold · host\\", session x; state s; log l"\n' "$CP/calls" > "$CP/runner"
printf '#!/bin/sh\necho "autofinish-run: not starting — no retry on the same tip" >&2\nexit 3\n' > "$CP/refuser"
printf '#!/bin/sh\necho "$@" >> "%s"\nexec sleep 5\n' "$CP/calls" > "$CP/hanger"
chmod +x "$CP/runner" "$CP/refuser" "$CP/hanger"
CPSID=0badc0de-0000-4000-8000-000000000000
cpr() { # prompt transcript [runner] — the hook's stdout
  python3 -c 'import json,sys; print(json.dumps({"prompt": sys.argv[1], "cwd": sys.argv[2], "transcript_path": sys.argv[3], "session_id": sys.argv[4]}))' "$1" "$CP/repo" "$2" "$CPSID" \
    | env -u CLAUDE_HOOK_NO_AUTOFINISH -u CLAUDE_UNATTENDED -u CLAUDE_CODE_DISABLE_BACKGROUND_TASKS COLD_PROMPT_NOW=$CPNOW \
      AUTOFINISH_STATE_DIR="$CP/state" CLAUDE_AUTOFINISH_RUN="${3:-$CP/runner}" python3 "$H/cold_prompt.py"; }
field() { python3 -c 'import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1]))' "$1" 2>&1; }
COLD=$(cptr 7200 claude-opus-5-5 312000); FAB=$(cptr 600 claude-fable-5-1 312000)
SMALL=$(cptr 600 claude-opus-5-5 40000); LARGE=$(cptr 600 claude-opus-5-5 612000); SON=$(cptr 600 claude-sonnet-5-5 90000)

check "$(cpr /finish "$COLD")" "" "disarmed: a cold /finish passes, nothing started"
echo '{"by":"t","ts":0}' > "$CP/state/armed"

echo "warm: the prompt passes with the summary-first context, and no runner from the hook"
out=$(cpr /finish "$SMALL")
check "$(echo "$out" | field 'd.get("decision")')" "None" "warm small (40k, Opus): not blocked"
ctx=$(echo "$out" | field 'd["hookSpecificOutput"]["additionalContext"]')
check "$(echo "$out" | field 'd["hookSpecificOutput"]["hookEventName"]')" "UserPromptSubmit" "  a UserPromptSubmit context line"
has "$ctx" "re-read this 40k context on Opus" "  names the context and the model"
has "$ctx" "Do not follow the finish skill's phases in this turn" "  holds the skill back"
has "$ctx" "1. Write the branch's commit summary to commit-summary.md" "  the summary first"
has "$ctx" "git -C $TOP add -A && git -C $TOP commit -q --allow-empty -F <that file>" "  committed in this worktree, empty allowed"
has "$ctx" "2. Hand the branch over: \`$CP/runner $TOP --rule C --by typed --merge --session $CPSID\`" "  then the runner, by typed, with this session's id"
has "$ctx" "If step 2 is denied or exits non-zero" "  a refusal or a denial leaves the /finish here"
has "$ctx" "/finish --here" "  and --here named"
check "$([ -e "$CP/calls" ] && echo called || echo none)" "none" "  the hook started no runner: the session runs it after its summary"
out=$(cpr /finish "$LARGE")
check "$(echo "$out" | field 'd.get("decision")')" "None" "warm large (612k, Opus): not blocked either"
has "$(echo "$out" | field 'd["hookSpecificOutput"]["additionalContext"]')" "re-read this 612k context on Opus" "  the same road, its size named"
has "$(cpr /finish "$SON" | field 'd["hookSpecificOutput"]["additionalContext"]')" "re-read this 90k context on Sonnet" "warm Sonnet: the same road"
out=$(cpr '/finish claude/acct-host/2026-10-05-cold' "$SMALL")
has "$out" '"additionalContext"' "warm, /finish <this branch>: the same road"
check "$([ -e "$CP/calls" ] && echo called || echo none)" "none" "  still no runner from the hook"
out=$(python3 -c 'import json,sys; print(json.dumps({"prompt": "/finish", "cwd": sys.argv[1], "transcript_path": sys.argv[2]}))' "$CP/repo" "$SMALL" \
  | env -u CLAUDE_HOOK_NO_AUTOFINISH -u CLAUDE_UNATTENDED COLD_PROMPT_NOW=$CPNOW AUTOFINISH_STATE_DIR="$CP/state" \
    CLAUDE_AUTOFINISH_RUN="$CP/runner" python3 "$H/cold_prompt.py")
ctx=$(echo "$out" | field 'd["hookSpecificOutput"]["additionalContext"]')
has "$ctx" "--rule C --by typed --merge\`" "no session id in the input: the command carries no --session"

echo "cold or Fable: the hook starts the runner and blocks"
out=$(cpr "/finish" "$COLD")
check "$(echo "$out" | field 'd["decision"]')" "block" "armed, cold 2 h: blocked"
why=$(echo "$out" | field 'd["reason"]')
has "$why" 'cold 312k (2 h) — /finish runs by itself in the window "finish · cold · host"' "  the reason names the context, the age and the window"
has "$why" '/finish --here runs it in this tab at the full re-write (~$2.50 (' "  and the way to run it here, priced (312k at Opus's 1-hour write)"
check "$(cat "$CP/calls")" "$TOP --rule C --by typed --merge --session $CPSID" \
  "  the runner started on the worktree, by typed, with this session's id (its own lock is no refusal)"
: > "$CP/calls"
out=$(cpr /finish "$FAB")
check "$(echo "$out" | field 'd["decision"]')" "block" "warm Fable: blocked, the runner started at once"
has "$(echo "$out" | field 'd["reason"]')" "on Fable, 312k" "  the reason says Fable"
has "$(echo "$out" | field 'd["reason"]')" 'at the full re-write (~$6.24 (' "  priced at Fable 5.1's own 1-hour write, \$20"
check "$(wc -l < "$CP/calls" | tr -d ' ')" "1" "  one runner call"
: > "$CP/calls"
FAB2=$(cptr 600 claude-fable-5-2 312000)
out=$(cpr /finish "$FAB2")
has "$(echo "$out" | field 'd["reason"]')" "on Fable, 312k" "warm Fable 5.2: blocked as Fable"
has "$(echo "$out" | field 'd["reason"]')" 'at the full re-write (~$4.99 (' "  priced at the family's row, 5.2's \$16"
: > "$CP/calls"
FAB0=$(cptr 600 claude-fable-5 312000)
out=$(cpr /finish "$FAB0")
has "$(echo "$out" | field 'd["reason"]')" 'at the full re-write (~$6.24 (' "warm Fable 5: its own row, \$20, not the family's \$16"
: > "$CP/calls"
out=$(cpr /finish "$(cptr 7200 claude-sonnet-5-5 312000)")
check "$(echo "$out" | field 'd["decision"]')" "block" "cold Sonnet 5.5: blocked"
has "$(echo "$out" | field 'd["reason"]')" 'at the full re-write (~$1.25 (' "  priced at Sonnet 5.5's 1-hour write, \$4"
: > "$CP/calls"
out=$(cpr /finish "$(cptr 7200 claude-opus-5 312000)")
has "$(echo "$out" | field 'd["reason"]')" 'at the full re-write (~$3.12 (' "cold Opus 5: its own row, \$10, not the family's \$8"
: > "$CP/calls"
check "$(cpr '/finish claude/acct-host/2026-10-05-cold' "$COLD" | grep -c '"block"')" "1" "cold, /finish <this branch>: the runner's own words, blocked too"
: > "$CP/calls"
# Claude Code's own <synthetic> entry after the last call (an API error): no call, read past it (AGENTS.md trap)
SYN="$CP/t-syn.jsonl"; cp "$FAB" "$SYN"
printf '{"type":"assistant","timestamp":"%s","message":{"model":"<synthetic>","usage":{"input_tokens":0,"output_tokens":0}}}\n' \
  "$(python3 -c "import datetime;print(datetime.datetime.fromtimestamp($CPNOW-30,datetime.timezone.utc).isoformat().replace('+00:00','Z'))")" >> "$SYN"
out=$(cpr /finish "$SYN")
check "$(echo "$out" | field 'd["decision"]')" "block" "Fable with a <synthetic> entry after its call: still Fable, blocked"
has "$(echo "$out" | field 'd["reason"]')" "on Fable, 312k" "  its context the real call's, not 0k"
: > "$CP/calls"

echo "on every host the typed /finish is the yes, so the hand-off carries --merge (never-block S2)"
out=$(cpr /finish "$COLD")
check "$(echo "$out" | field 'd["decision"]')" "block" "cold: blocked, the runner started"
check "$(cat "$CP/calls")" "$TOP --rule C --by typed --merge --session $CPSID" "  by typed, with --merge"
: > "$CP/calls"
ctx=$(cpr /finish "$SMALL" | field 'd["hookSpecificOutput"]["additionalContext"]')
has "$ctx" "2. Hand the branch over: \`$CP/runner $TOP --rule C --by typed --merge --session $CPSID\`" "warm on another host: the session's runner line carries --merge too"
cpr /finish "$COLD" > /dev/null
check "$(cat "$CP/calls")" "$TOP --rule C --by typed --merge --session $CPSID" "the other Mac: --merge as well (11.4 asks no host a question)"
: > "$CP/calls"
check "$(python3 -c 'import json,sys; print(json.dumps({"prompt": "/finish", "cwd": sys.argv[1], "transcript_path": sys.argv[2]}))' "$CP/repo" "$COLD" \
  | env CLAUDE_UNATTENDED=dispatch COLD_PROMPT_NOW=$CPNOW AUTOFINISH_STATE_DIR="$CP/state" \
    CLAUDE_AUTOFINISH_RUN="$CP/runner" python3 "$H/cold_prompt.py")" "" "an unattended session: passes, so nothing carries --merge for it"
check "$(wc -c < "$CP/calls" | tr -d ' ')" "0" "  and no runner"
for v in SKIPPER_SCOPE REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED; do
  out=$(python3 -c 'import json,sys; print(json.dumps({"prompt": "/finish", "cwd": sys.argv[1], "transcript_path": sys.argv[2], "session_id": sys.argv[3]}))' "$CP/repo" "$COLD" "$CPSID" \
    | env -u CLAUDE_HOOK_NO_AUTOFINISH -u CLAUDE_UNATTENDED "$v=x" COLD_PROMPT_NOW=$CPNOW AUTOFINISH_STATE_DIR="$CP/state" \
      CLAUDE_AUTOFINISH_RUN="$CP/runner" python3 "$H/cold_prompt.py")
  check "$(echo "$out" | field 'd["decision"]')" "block" "$v set (a caller autofinish-run refuses --merge): still handed off"
  check "$(cat "$CP/calls")" "$TOP --rule C --by typed --session $CPSID" "  by typed, without --merge"
  : > "$CP/calls"
done

echo "what passes untouched"
check "$(cpr '/finish --here' "$COLD")" "" "/finish --here passes, cold"
check "$(cpr '/finish --here' "$SMALL")" "" "/finish --here passes, warm"
check "$(cpr '/finish --here' "$FAB")" "" "/finish --here passes, Fable"
HANDED="/finish --handoff claude/acct-host/2026-10-05-cold 0123456789abcdef0123456789abcdef01234567"
check "$(cpr "$HANDED" "$COLD")$(cpr "$HANDED" "$SMALL")$(cpr "$HANDED" "$FAB")" "" "/finish --handoff passes, in that very branch's worktree too: the runner checks no tip (agy-kit S12)"
check "$(cpr '/finish --local' "$COLD")" "" "/finish --local passes: the runner would drop it (review, 2026-10-05)"
check "$(cpr '/finish --local' "$SMALL")" "" "  warm too"
check "$(cpr '/finish claude/acct-host/2026-10-05-other' "$COLD")" "" "/finish <another branch> passes"
check "$(cpr '/finish claude/x --unattended' "$SMALL")" "" "the runner's own /finish --unattended passes"
check "$(cpr 'please /finish later' "$SMALL")" "" "a prompt that is not /finish passes"
check "$(wc -c < "$CP/calls" | tr -d ' ')" "0" "  none of them started a runner"
check "$(cpr /finish "$COLD" "$CP/refuser")" "" "the runner refuses (that tip tried, a lock in use): the typed /finish runs here"
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin'"'"'s b is at abc1234, apart from this worktree'"'"'s tip def5678: neither holds the other" >&2\nexit 6\n' > "$CP/gated"; chmod +x "$CP/gated"
out=$(cpr /finish "$COLD" "$CP/gated")
check "$(echo "$out" | field 'd["decision"]')" "block" "the runner's origin gate refuses (exit 6): blocked, no /finish on that tip"
has "$(echo "$out" | field 'd["reason"]')" "apart from this worktree's tip def5678" "  the reason is the gate's own"
has "$(echo "$out" | field 'd["reason"]')" "reset to origin's tip once its commits hold this tip's" "  and names the way past it: no rebase, which replays a rewrite's old commits"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'finish --here')" "0" "    never /finish --here for a split"
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin'"'"'s b is at abc1234, apart from but holding every change of this worktree'"'"'s tip def5678, and 1 uncommitted file(s) keep it from being reset to it. Commit or clear them, then start again" >&2\nexit 6\n' > "$CP/stale"; chmod +x "$CP/stale"
out=$(cpr /finish "$COLD" "$CP/stale")
check "$(echo "$out" | field 'd["decision"]')" "block" "the gate's reset road refuses a dirty stale copy (finish-stale-tip (a)): blocked"
has "$(echo "$out" | field 'd["reason"]')" "once nothing above blocks it, /finish again resets this copy to it" "  naming the reset road"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'finish --here runs')" "0" "    never /finish --here, whose rebase replays the pre-rewrite commits"
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin'"'"'s b is at abc1234, apart from this worktree'"'"'s tip def5678 but holding every change of it, not reset yet: its dispatch run could not be ended first: busy" >&2\nexit 6\n' > "$CP/stalewarm"; chmod +x "$CP/stalewarm"
out=$(cpr /finish "$COLD" "$CP/stalewarm")
has "$(echo "$out" | field 'd["reason"]')" "/finish again resets this copy to it" "a stale copy whose warm run would not end: the reset road named"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'once the tree is clean')" "0" "  never a hint that the tree is dirty, when a run is what blocks it"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'finish --here runs')" "0" "  never /finish --here, whose rebase replays the pre-rewrite commits"
printf '#!/bin/sh\necho "autofinish-run: not starting b — the applied answers leave build work (x), and its build step was not queued (its worktree here could not be judged): the next start puts it again" >&2\nexit 6\n' > "$CP/owed"; chmod +x "$CP/owed"
out=$(cpr /finish "$COLD" "$CP/owed")
check "$(echo "$out" | field 'd["decision"]')" "block" "a build step owed by the applied answers (answer-road-redo S10): blocked"
has "$(echo "$out" | field 'd["reason"]')" "/finish again puts that build step first" "  naming the next start"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'finish --here runs')" "0" "  never offering /finish --here"
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin has no such branch: b" >&2\nexit 6\n' > "$CP/gone"; chmod +x "$CP/gone"
out=$(cpr /finish "$COLD" "$CP/gone")
has "$(echo "$out" | field 'd["reason"]')" "origin's branch is gone" "a branch origin deleted (finish-gone-branch): named gone"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'finish --here runs')" "0" "  never /finish --here, whose rebase would land this copy"
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin'"'"'s b is at abc1234, apart from this worktree'"'"'s tip def5678, and whether it holds every change of it could not be judged (out of time): neither holds the other yet; start again" >&2\nexit 6\n' > "$CP/unjudged"; chmod +x "$CP/unjudged"
out=$(cpr /finish "$COLD" "$CP/unjudged")
has "$(echo "$out" | field 'd["reason"]')" "start /finish again: it judges this copy anew" "a copy the gate could not judge: start again named"
check "$(echo "$out" | field 'd["reason"]' | grep -c "reset to origin's tip once")" "0" "  never a reset by hand"
# the settle's own refusals on the reset road (round 2's review): no verdict says start again, a refusal at the tree
# names the reset road, and only origin lacking work here says reset by hand
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin'"'"'s b is at abc1234, apart from this worktree'"'"'s tip def5678, and whether it holds every change of it could not be judged again before the reset (b moved from def5678 to 0a1b2c3 while it was judged: not reset under it): start again" >&2\nexit 6\n' > "$CP/settle5"; chmod +x "$CP/settle5"
out=$(cpr /finish "$COLD" "$CP/settle5")
has "$(echo "$out" | field 'd["reason"]')" "start /finish again: it judges this copy anew" "a settle with no verdict (HEAD moved under it): start again named"
check "$(echo "$out" | field 'd["reason"]' | grep -c "reset to origin's tip once")" "0" "  never a reset by hand, which would drop the new commit"
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin'"'"'s b is at abc1234, apart from this worktree'"'"'s tip def5678 but holding every change of it, not reset yet: 1 uncommitted file(s) in /w keep it from being reset to origin" >&2\nexit 6\n' > "$CP/settle4"; chmod +x "$CP/settle4"
out=$(cpr /finish "$COLD" "$CP/settle4")
has "$(echo "$out" | field 'd["reason"]')" "once nothing above blocks it, /finish again resets this copy to it" "a settle refused at the tree (dirt since the gate): the reset road named"
check "$(echo "$out" | field 'd["reason"]' | grep -c "reset to origin's tip once")" "0" "  never a reset by hand"
printf '#!/bin/sh\necho "autofinish-run: not starting b — b not reset to origin'"'"'s abc1234: git status failed in /w: no answer in 3 s" >&2\nexit 6\n' > "$CP/stalestatus"; chmod +x "$CP/stalestatus"
out=$(cpr /finish "$COLD" "$CP/stalestatus")
has "$(echo "$out" | field 'd["reason"]')" "/finish again resets this copy to it" "a stale copy whose porcelain_dirty failed: the reset road named"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'finish --here runs')" "0" "  never /finish --here, whose rebase replays the pre-rewrite commits"
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin'"'"'s b is at abc1234, ahead of this worktree'"'"'s tip def5678, and 1 uncommitted file(s) keep it from fast-forwarding" >&2\nexit 6\n' > "$CP/behind"; chmod +x "$CP/behind"
out=$(cpr /finish "$COLD" "$CP/behind")
has "$(echo "$out" | field 'd["reason"]')" "/finish --here" "the gate refuses a dirty tree behind origin: blocked, /finish --here named"
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin'"'"'s b is at abc1234, ahead of this worktree'"'"'s tip def5678, not fast-forwarded yet: its dispatch run could not be ended first: busy" >&2\nexit 6\n' > "$CP/behindwarm"; chmod +x "$CP/behindwarm"
out=$(cpr /finish "$COLD" "$CP/behindwarm")
check "$(echo "$out" | field 'd["decision"]')" "block" "behind origin, a busy warm run blocking the fast-forward (finish-stale-tip (b)): still exit 6, blocked"
has "$(echo "$out" | field 'd["reason"]')" "once nothing above blocks it, /finish again fast-forwards this copy to it" "  naming the fast-forward retry"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'finish --here')" "0" "  never /finish --here beside a busy dispatch run"
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin'"'"'s b is at abc1234 (not fetched here), past this worktree'"'"'s tip def5678, not moved yet: its dispatch run could not be ended first: busy" >&2\nexit 6\n' > "$CP/unfetchedwarm"; chmod +x "$CP/unfetchedwarm"
out=$(cpr /finish "$COLD" "$CP/unfetchedwarm")
has "$(echo "$out" | field 'd["reason"]')" "once nothing above blocks it, /finish again moves this copy to it" "unfetched origin, busy warm run: moves named, no --here"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'finish --here')" "0" "  never /finish --here there either"
printf '#!/bin/sh\necho "autofinish-run: not starting b — fast-forwarding b to origin'"'"'s abc1234 failed: git is still moving the tree after 60 s and finishes on its own (never killed mid-move)" >&2\nexit 6\n' > "$CP/moving"; chmod +x "$CP/moving"
out=$(cpr /finish "$COLD" "$CP/moving")
has "$(echo "$out" | field 'd["reason"]')" "git is still moving this copy to origin's tip: once it has, /finish again" "a tree move past its wait (never killed): wait for git, then again"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'finish --here')" "0" "  never /finish --here into a tree git is writing"
# a warm session on a tip origin moved past: the summary commit would set it apart, so the runner takes it now
git init -q --bare "$CP/origin.git"; git -C "$CP/repo" remote add origin "$CP/origin.git"
CPB=$(git -C "$CP/repo" symbolic-ref --short HEAD); CPT=$(git -C "$CP/repo" rev-parse HEAD)
git -C "$CP/repo" send-pack "$CP/origin.git" "$CPB:refs/heads/$CPB" >/dev/null 2>&1
out=$(cpr /finish "$SMALL")
has "$out" "commit-summary" "warm, equal to origin: the summary-first context, as before"
git -C "$CP/repo" commit -q --allow-empty -m "the build, on origin"
git -C "$CP/repo" send-pack "$CP/origin.git" "$CPB:refs/heads/$CPB" >/dev/null 2>&1
git -C "$CP/repo" reset -q --hard "$CPT"; : > "$CP/calls"
out=$(cpr /finish "$SMALL")
check "$(echo "$out" | field 'd["decision"]')" "block" "warm, origin past the tip: the runner takes it at once"
has "$(echo "$out" | field 'd["reason"]')" "origin's branch moved on" "  saying why, not cold and not Fable"
check "$(wc -l < "$CP/calls" | tr -d ' ')" "1" "  one runner call, no summary asked of a stale tip"
check "$(echo "$out" | field 'd["reason"]' | grep -c 're-write')" "0" "  and no re-write priced: this cache is warm"
check "$(cpr /finish "$SMALL" "$CP/refuser")" "" "warm, origin past the tip, a refusal that repeats (no retry on this tip, exit 3): /finish runs here, as before"
printf '#!/bin/sh\necho "autofinish-run: not starting b — out of time for the start'"'"'s checks (8 s budget)" >&2\nexit 3\n' > "$CP/starved"; chmod +x "$CP/starved"
out=$(cpr /finish "$SMALL" "$CP/starved")
check "$(echo "$out" | field 'd["decision"]')" "block" "warm, origin past the tip, the runner's budget spent before its gate (exit 3): blocked, never /finish here"
has "$(echo "$out" | field 'd["reason"]')" "the launcher ran out of time first: out of time for the start's checks" "  naming origin's move and the runner's own words"
printf '#!/bin/sh\necho "autofinish-run: not starting b — origin'"'"'s b moved again while its warm run ended: origin'"'"'s b is at 1234567, which this worktree lacks, and fetching it failed: x" >&2\nexit 6\n' > "$CP/movedagain"; chmod +x "$CP/movedagain"
out=$(cpr /finish "$COLD" "$CP/movedagain")
has "$(echo "$out" | field 'd["reason"]')" "start /finish again: it judges this copy anew" "origin moved twice in one start: start again, neither a fast-forward nor --here named"
check "$(echo "$out" | field 'd["reason"]' | grep -c 'finish --here\|fast-forwards this copy')" "0" "  naming neither"
mkdir -p "$CP/repo/.git/claude"; printf '{"tip": "%s"}' "$CPT" > "$CP/repo/.git/claude/autofinish.json"; : > "$CP/calls"
out=$(cpr /finish "$SMALL")
check "$(echo "$out" | field 'd["decision"]')/$(wc -l < "$CP/calls" | tr -d ' ')" "block/1" "  the same when the last run stopped on this tip: origin moved past it"
rm -f "$CP/repo/.git/claude/autofinish.json"
git -C "$CP/repo" remote remove origin; : > "$CP/calls"
out=$(COLD_PROMPT_TIMEOUT=1 cpr /finish "$COLD" "$CP/hanger")
check "$(echo "$out" | field 'd["decision"]')" "block" \
  "a runner that does not answer in time: blocked, never a second /finish beside one that may be starting"
has "$(echo "$out" | field 'd["reason"]')" "may be starting" "  the reason says it may be starting"
check "$(cpr /finish "$CP/no-such.jsonl")" "" "no transcript: passes"
: > "$CP/calls"
check "$(python3 -c 'import json,sys; print(json.dumps({"prompt": "/finish", "cwd": sys.argv[1], "transcript_path": sys.argv[2]}))' "$CP/repo" "$SMALL" \
  | env -u CLAUDE_HOOK_NO_AUTOFINISH CLAUDE_UNATTENDED=dispatch COLD_PROMPT_NOW=$CPNOW AUTOFINISH_STATE_DIR="$CP/state" \
    CLAUDE_AUTOFINISH_RUN="$CP/runner" python3 "$H/cold_prompt.py")" "" "an unattended session, armed and warm: passes (the CLAUDE_UNATTENDED guard alone)"
check "$(python3 -c 'import json,sys; print(json.dumps({"prompt": "/finish", "cwd": sys.argv[1], "transcript_path": sys.argv[2]}))' "$CP/repo" "$COLD" \
  | env -u CLAUDE_UNATTENDED CLAUDE_HOOK_NO_AUTOFINISH=1 COLD_PROMPT_NOW=$CPNOW AUTOFINISH_STATE_DIR="$CP/state" \
    CLAUDE_AUTOFINISH_RUN="$CP/runner" python3 "$H/cold_prompt.py")" "" "CLAUDE_HOOK_NO_AUTOFINISH: passes"
check "$(wc -c < "$CP/calls" | tr -d ' ')" "0" "  and no runner"
# a fresh run already stopped on this tip: the warm road would move the tip with its summary commit
GD="$(git -C "$CP/repo" rev-parse --absolute-git-dir)"; mkdir -p "$GD/claude"
printf '{"tip": "%s"}' "$(git -C "$CP/repo" rev-parse HEAD)" > "$GD/claude/autofinish.json"
check "$(cpr /finish "$SMALL")" "" "warm, the last run stopped on this tip: passes untouched, /finish runs here"
printf '{"tip": "0000000000000000000000000000000000000000"}' > "$GD/claude/autofinish.json"
has "$(cpr /finish "$SMALL")" '"additionalContext"' "  a run on an older tip: the warm road as before"
rm -f "$GD/claude/autofinish.json"
check "$(cpr /finish "$(cptr 600 claude-haiku-4-5 40000)" | field 'd["hookSpecificOutput"]["additionalContext"]' | grep -c 'context on claude-haiku-4-5')" "1" \
  "a model the price table does not know is named as written, never as Opus"
git -C "$CP/repo" checkout -q main
check "$(cpr /finish "$SMALL")" "" "not a claude/* branch: passes, warm"
check "$(cpr /finish "$COLD")" "" "  and cold"
check "$(echo 'not json' | python3 "$H/cold_prompt.py"; echo "rc=$?")" "rc=0" "bad input: silent, exit 0"
# autofinish-run's not-confirmed line on the peer road (exit 0) still names the peer that holds the window
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import cold_prompt as c; print(c.sent_to(sys.argv[2]), c.sent_to(sys.argv[3]))' "$H" \
  'not confirmed after 33 s on buildbox: dispatch has not said whether the run began, and it may still — window and Remote Control "finish · x"; read its dispatch log on buildbox (dispatch --status there)' \
  'not confirmed after 2 s: dispatch has not said whether the run began')" "buildbox None" \
  "sent_to: a not-confirmed line on the peer road names the peer; one here names none"

echo "finish-stale-tip (c) and (g): ORIGIN_RC in common, origin_moved's one deadline, and decide()'s deducted 45 s budget"
cat > "$T/cp_budget.py" <<'PY'
import os, subprocess, sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import cold_prompt as c
assert c.ORIGIN_RC == c.common.ORIGIN_RC == 6
seen_t = []
def slow_git(cmd, **kw):
    seen_t.append((cmd[3], round(kw.get("timeout", 0), 2)))
    return subprocess.CompletedProcess(cmd, 0, "a" * 40 + "\trefs/heads/b\n", "")
clock = [100.0]
def step_clock():
    v = clock[0]
    clock[0] += 0.15
    return v
with patch.object(c.time, "monotonic", side_effect=step_clock), patch.object(c.subprocess, "run", side_effect=slow_git):
    # end = 100.20; ls-remote runs at 100.15 (timeout 0.5 floor), then at 100.30 left_s <= 0 skips merge-base
    assert c.origin_moved("/w", "claude/x/2026-11-09-b", budget=0.2) is False
assert len(seen_t) == 1 and seen_t[0][0] == "ls-remote", seen_t
# decide() deducts what origin_moved spent from both subprocess.run's timeout and AUTOFINISH_SEND_BUDGET
dclock = [200.0]
def decide_clock():
    return dclock[0]
captured = {}
def fake_run(cmd, **kw):
    if cmd[0] == "git":
        return subprocess.CompletedProcess(cmd, 0, "claude/acct-host/2026-10-05-cold\n" if "--abbrev-ref" in cmd else "/w\n", "")
    captured["timeout"] = round(kw["timeout"], 2)
    captured["budget"] = (kw.get("env") or {}).get("AUTOFINISH_SEND_BUDGET")
    return subprocess.CompletedProcess(cmd, 0, 'started: /finish b --unattended — window and Remote Control "finish · x"\n', "")
def slow_origin_moved(cwd, branch):
    dclock[0] += 9.0
    return True
with patch.object(c.common, "autofinish_armed", return_value=True), \
        patch.object(c, "last_call", return_value=(c.now() - 60, "claude-opus-5-5", 40000)), \
        patch.object(c, "origin_moved", side_effect=slow_origin_moved), \
        patch.object(c.time, "monotonic", side_effect=decide_clock), \
        patch.object(c.subprocess, "run", side_effect=fake_run), \
        patch.dict(os.environ, {}, clear=False):
    os.environ.pop("COLD_PROMPT_TIMEOUT", None)
    os.environ.pop("AUTOFINISH_SEND_BUDGET", None)
    dec = c.decide({"prompt": "/finish", "cwd": "/w", "transcript_path": "/t", "session_id": "s1"})
assert dec and dec[0] == "block", dec
assert captured["timeout"] == 36.0 and captured["budget"] == "31", captured
assert int(captured["budget"]) + 3 < captured["timeout"] and 9.0 + captured["timeout"] <= c.RUN_TIMEOUT_S
print("ok")
PY
check "$(python3 "$T/cp_budget.py" "$H" 2>&1)" "ok" "ORIGIN_RC from common, origin_moved's single deadline, and decide()'s deducted budget stay inside 45 s"

# finish-over-park: autofinish-run's rc 3 stated queue refusal (busy parked) returns None so typed /finish runs here
cat > "$T/cp_refused.py" <<'PY'
import subprocess, sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import cold_prompt as c
def fake_run(cmd, **kw):
    if cmd[0] == "git":
        return subprocess.CompletedProcess(cmd, 0, "claude/acct-host/2026-10-05-cold\n" if "--abbrev-ref" in cmd else "/w\n", "")
    return subprocess.CompletedProcess(cmd, 3, "", "autofinish-run: not starting b — the queue refused the finish: busy parked: its vendor build ended cap — run /finish --here\n")
with patch.object(c.common, "autofinish_armed", return_value=True), \
        patch.object(c, "last_call", return_value=(c.now() - 3600, "claude-opus-5-5", 100000)), \
        patch.object(c, "origin_moved", return_value=False), \
        patch.object(c.subprocess, "run", side_effect=fake_run):
    dec = c.decide({"prompt": "/finish", "cwd": "/w", "transcript_path": "/t", "session_id": "s1"})
assert dec is None, dec
print("ok")
PY
check "$(python3 "$T/cp_refused.py" "$H" 2>&1)" "ok" "autofinish-run rc 3 queue refusal returns None so typed /finish runs here"

cat > "$T/cp_landed.py" <<'PY'
import subprocess, sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import cold_prompt as c
def run_with(out):
    def fake_run(cmd, **kw):
        if cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0, "claude/acct-host/2026-10-05-cold\n" if "--abbrev-ref" in cmd else "/w\n", "")
        return subprocess.CompletedProcess(cmd, 0, out, "")
    with patch.object(c.common, "autofinish_armed", return_value=True), \
            patch.object(c, "last_call", return_value=(c.now() - 3600, "claude-opus-5-5", 100000)), \
            patch.object(c, "origin_moved", return_value=False), \
            patch.object(c.subprocess, "run", side_effect=fake_run):
        return c.decide({"prompt": "/finish", "cwd": "/w", "transcript_path": "/t", "session_id": "s1"})
d1 = run_with("landed: ran aaaaaaa: landed — already landed or launched (dispatch --queue)\n")
assert d1 and d1[0] == "block" and "already landed" in d1[1] and "/finish --here" not in d1[1], d1
d2 = run_with('queued: busy landing (pull request #42), in hand — window and Remote Control "finish · cold" where it runs (dispatch --queue)\n')
assert d2 and d2[0] == "block" and "busy landing (pull request #42) waits to merge" in d2[1] and "--cancel" not in d2[1], d2
d3 = run_with("held: busy running on buildbox: a build step of the branch — not started here; wait for it (dispatch --queue)\n")
assert d3 and d3[0] == "block" and "busy running on buildbox" in d3[1] and "/finish --here" not in d3[1], d3
print("ok")
PY
check "$(python3 "$T/cp_landed.py" "$H" 2>&1)" "ok" "autofinish-run landed:, held: and busy landing (pull request) block in cold_prompt without running here"

echo; [ $fails -eq 0 ] && echo "all passed" || { echo "$fails FAILED"; exit 1; }

#!/usr/bin/env bash
# Tests for finish-as-task (the owner's D3 of node-lands: "The finish should be handled like any other task"): a
# /finish is one fleet entry of kind finish, under its branch's own key, claimed through the build's claim by any
# host with room, pinned only where it must be, ranked ahead of a build of the same priority; one run per tip from
# the queue alone (a live finish is busy, an ended one leaves a tombstone); a cancel that sticks; the claimed job's
# start, which reads its rights from the entry and holds the claim; and the migration of the Mac-local landing
# queue. Two hosts, `laptop` and `buildbox` (config_fixture.sh's pair), share one scratch HOME and queue home: a
# claim names its host with --host, as dispatch passes it. Scratch HOME, bare repos as origin and the queue's home,
# stand-ins for launchctl and dispatch --start; no launchd job, session or network is touched. Every name is synthetic.
#   bash modules/wharf-runs/tests/test_finish_queue.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
unset WEEKLY_RUN CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDECODE CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_CONFIG_DIR XPC_SERVICE_NAME AUTOFINISH_CALLER_UNATTENDED
for v in $(env | sed -nE 's/^((DISPATCH|RUN_SEED|SKIPPER|HELM|AUTOFINISH)_[A-Za-z0-9_]*)=.*/\1/p'); do unset "$v"; done   # a fixed list goes stale
unset CLAUDE_CODE_OAUTH_TOKEN CLAUDE_REPOS_JSON REGATTA_BUILD_AGENT CODEX_THREAD_ID CODEX_SESSION_ID AGY_SESSION_ID ANTIGRAVITY_CONVERSATION_ID GEMINI_SESSION_ID
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d)
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
PIDS=()
trap 'for p in "${PIDS[@]+"${PIDS[@]}"}"; do kill "$p" 2>/dev/null; done; rm -rf "$T"' EXIT
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1" 2>/dev/null; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" 2>/dev/null | head -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1" 2>/dev/null; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -20; fails=$((fails+1)); else echo "  ok   $3"; fi; }
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/h"; HL="$T/h/Library"; mkdir -p "$HL/LaunchAgents"
fixture_finish_ready "$T/h/.acct-queue"   # a finish claim judges as on a Mac, whatever host runs the suite
# a recursive delete under HOME goes through rm_own: only under this suite's own $T (the core's check, home_rm)
export ACCOUNTS_FILE="$T/no-accounts.json"
# a moved HOME drops the global git identity (AGENTS.md: a suite that moves HOME and commits)
printf '[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n' > "$T/gitconfig"; export GIT_CONFIG_GLOBAL="$T/gitconfig"
cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
exit 0
EOF
chmod +x "$T/launchctl"
export DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_DEFAULT_ON= DISPATCH_HOST=laptop AUTOFINISH_HOST=laptop
git init -q --bare "$T/origin.git"
git clone -q "$T/origin.git" "$T/repo" 2>/dev/null
# automerge.yml reads the lander's label where it reads `hold`: a lander road (stuck-ships S5) needs it on main
mkdir -p "$T/repo/.github/workflows"
printf '%s\n' "HOLD: \${{ contains(github.event.pull_request.labels.*.name, 'hold') || contains(github.event.pull_request.labels.*.name, 'lander-hold') }}" \
  "            | grep -qxE 'hold|lander-hold'; then" > "$T/repo/.github/workflows/automerge.yml"
(cd "$T/repo" && printf -- '- check: `true`\n' > AGENTS.md && echo x > f && git add . && git commit -qm init && git push -q origin main)
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
BR=claude/laptop/2026-11-02
QB="$B/dispatch-queue"; LA="$HL/LaunchAgents"; JD="$HOME"/.local/state/wharf-runs/jobs; QL="$HL/Logs/claude-weekly/queue.jsonl"
QL2=(--host laptop --cap 2 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
QB2=(--host buildbox --cap 2 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
QGIT=(git --git-dir="$T/queue.git")
cat > "$T/qget.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
print(" ".join(json.dumps(d.get(k), sort_keys=True) if isinstance(d.get(k), (list, dict)) else str(d.get(k)) for k in sys.argv[1:]))
PY
cat > "$T/jget.py" <<'PY'
import json, sys
d = json.loads(sys.stdin.read().strip().splitlines()[-1])
print(" ".join(str(d.get(k)) for k in sys.argv[1:]))
PY
qget() { local k=$1; shift; "${QGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
qreset() {
  { for p in "${PIDS[@]+"${PIDS[@]}"}"; do kill "$p"; wait "$p"; done; } 2>/dev/null; PIDS=()
  "${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
  rm_own "$HL/Caches/run-seed/queue" "$HL/Caches/run-seed/queue-local" "$HL/Logs/claude-weekly/run-seed-runs"
  rm_own "$LA"/*.plist "$JD"/*.plist; rm -f "$T/calls" "$QL"
}
mkbranch() {   # NAME: a claude/* branch with a commit of its own, pushed; its tip on stdout
  git -C "$T/repo" checkout -q -B "$BR-$1" main; echo "$1" > "$T/repo/f-$1"; git -C "$T/repo" add "f-$1"
  git -C "$T/repo" commit -qm "build $1"
  # qreset reuses names from main: the second tip may diverge from the first, especially across a second boundary.
  git -C "$T/repo" push -q --force-with-lease origin "$BR-$1" 2>/dev/null || return
  git -C "$T/repo" checkout -q main
  git -C "$T/repo" rev-parse "$BR-$1"
}
RIGHTS='{"by": "sweep", "rule": "A", "from": "laptop"}'
RIGHTS_B='{"by": "sweep", "rule": "A", "from": "buildbox"}'   # a put on buildbox names buildbox: `from` is the putting host
fin() {   # NAME TIP [RIGHTS] [enqueue flags…]: a finish put, as autofinish-run's dispatch --queue-finish puts one
  local n=$1 tip=$2 r=${3:-$RIGHTS}; shift 3 2>/dev/null || shift $#
  python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR-$n" --tip "$tip" --finish "$r" "$@"
}
claimed_by() { qget "repo--$1" state claimed_by; }
run_ended() {   # STATE FILE: "ended" once a started run's detached waiter recorded its end there, nothing after 300 tries
  local e=; for _ in $(seq 1 300); do
    e=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("ended") or "")' "$1" 2>/dev/null)
    [ -n "$e" ] && { echo ended; return; }; sleep 0.2
  done
}

echo "a finish is one entry of kind finish: its rights read, never a prompt or a list"
qreset
TA=$(mkbranch a)
fin a "$TA" "$RIGHTS" "${QL2[@]}" > "$T/out"; check "$?" "0" "put: exit 0"
check "$(python3 "$T/jget.py" result qid < "$T/out")" "queued fleet:repo--a" "  under the branch's own key, in the fleet store"
check "$(qget repo--a kind tip args env)" "finish $TA [] {}" "  kind finish, its tip, no dispatch flag or environment"
check "$(qget repo--a finish)" '{"by": "sweep", "from": "laptop", "rule": "A"}' "  its rights as given"
# work-sizing S11: the build's frozen work rides on its finish; one that does not read is no build, and never a refusal
WID=$(printf 'a%.0s' $(seq 24))
DISPATCH_WORK="{\"version\":1,\"original_id\":\"$WID\",\"bundle_id\":\"$WID\",\"kind\":\"task\",\"members\":[\"task:x\"]}" fin wk "$TA" "$RIGHTS" "${QL2[@]}" > /dev/null 2>&1
check "$? $(qget repo--wk work | grep -c "\"original_id\": \"$WID\"")" "0 1" "  the build it lands, as handed (DISPATCH_WORK)"
DISPATCH_WORK="{" fin wk2 "$TA" "$RIGHTS" "${QL2[@]}" > /dev/null 2>&1; check "$? $(qget repo--wk2 kind work)" "0 finish None" "  a torn one: queued all the same, no build named"
for bad in '{"by": "sweep", "rule": "A", "merge": true}' '{"by": "someone", "rule": "A"}' '{"by": "typed", "rule": "Z"}' \
           '{"by": "typed", "rule": "A", "prompt": "/finish x --merge"}' '{"by": "typed", "rule": "A", "from": "Not A Host"}' \
           '{"by": "typed", "rule": "A", "merge": true, "hold": true}' 'not json' \
           '{"by": "sweep", "rule": "A", "origin_has_tip": false}' '{"by": "sweep", "rule": "A", "origin_has_tip": 1}' \
           '{"by": "sweep", "rule": "A", "skip": ["acct-c"]}' '{"by": "chain", "rule": "A", "skip": []}' \
           '{"by": "chain", "rule": "A", "skip": "acct-c"}' '{"by": "chain", "rule": "A", "skip": ["a b"]}' \
           '{"by": "chain", "rule": "A", "skip_until": 1900000000}' '{"by": "chain", "rule": "A", "skip": ["-x"]}' \
           '{"by": "chain", "rule": "A", "skip": ["acct-c"], "skip_until": true}' '{"by": "chain", "rule": "A", "skip": ["acct-c"], "skip_until": "soon"}' \
           '{"by": "sweep", "rule": "A", "chain_by": "handed"}' '{"by": "chain", "rule": "A", "chain_by": "yolo"}' \
           '{"by": "chain", "rule": "A", "merge": true, "chain_by": "handed"}'; do
  fin bad "$TA" "$bad" "${QL2[@]}" > /dev/null 2> "$T/err"; check "$?" "2" "refused, never queued: $bad"
done
check "$(qget repo--bad state)" "" "  nothing of them queued (a skip rides only a chain relaunch, as a list of logins: overhead S12)"
# the fix round (item H): a forced build's landing (finish.login) is judged by the enqueue verdicts with its login, as the
# claim will judge it: where no host meets it (pinned here, the login not set up here), refused at the put, never queued
# for good; where it is set up, queued with that account
cat > "$T/account-forced" <<'PY'
#!/usr/bin/env python3
import json, sys
label = sys.argv[2] if len(sys.argv) > 2 else ""
if sys.argv[1:2] != ["limits"] or label != "acct-here":
    sys.exit("account: no account %r in fixture" % label)   # as account refuses a login it does not know: these words, exit 1
print(json.dumps([{"label": "acct-here", "provider": "claude", "enabled": True, "here": True, "login_off": None,
                   "logged_out": False}]))
PY
chmod +x "$T/account-forced"
DISPATCH_ACCOUNT="$T/account-forced" fin fgone "$TA" '{"by": "handed", "rule": "C", "from": "laptop", "login": "acct-gone"}' \
  --pin laptop --why "a test" "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "3" "a forced landing whose login no host meets: refused at the put (exit 3)"
has "$T/err" "no host meets this run" "  saying no host meets it"
has "$T/err" "login acct-gone is unavailable here" "  …for its login"
check "$(qget repo--fgone state)" "" "  never queued"
DISPATCH_ACCOUNT="$T/account-forced" fin fhere "$TA" '{"by": "handed", "rule": "C", "from": "laptop", "login": "acct-here"}' \
  --pin laptop --why "a test" "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "0" "a forced landing whose login is set up here: queued"
check "$(qget repo--fhere state account)" "queued acct-here" "  with that login as its account"
check "$(qget repo--fhere force_attended)" "True" "  vouched: an attended put's force (relaunch-forced-pin), which its claim trusts whoever relaunches it"
# forced-landing-unclaimed (2026-12-15): unpinned, a peer passed the verdicts on its login unread, so a forced landing no
# host had the login for stayed queued, carded queue-unclaimed; this host's logins are all a put can read, and the put
# comes from the host the forced run was on, so a login not set up here is refused at the put, with its road
DISPATCH_ACCOUNT="$T/account-forced" fin fpeer "$TA" '{"by": "handed", "rule": "C", "from": "laptop", "login": "acct-gone"}' \
  "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "3" "a forced landing only a peer could take (unpinned, its login not set up here): refused at the put (exit 3)"
has "$T/err" "login acct-gone is unavailable here" "  saying which login"
has "$T/err" "is refused, never queued" "  …and that the put is the place to refuse"
has "$T/err" "--account acct-gone --force" "  …and the road: a person's landing where it is set up"
check "$(qget repo--fpeer state)" "" "  never queued"
# relaunch-forced-pin (2026-12-15, D1-A): an unattended relaunch's put (a chain's, the lander's) carries the landing's force
# only where the branch's entry holds that force from an attended word (force_vouched); a bare login is refused
TV=$(mkbranch fv)
DISPATCH_ACCOUNT="$T/account-forced" fin fv "$TV" '{"by": "handed", "rule": "C", "from": "laptop", "login": "acct-here"}' \
  "${QL2[@]}" > /dev/null 2>&1
check "$(qget repo--fv force_attended)" "True" "  (an attended forced landing of another branch, queued and vouched)"
# its relaunch is of a later tip: a commit on top, so the put is no same-tip one ("queued already")
git -C "$T/repo" checkout -q "$BR-fv" && echo two >> "$T/repo/f-fv" && git -C "$T/repo" commit -qam "build fv again" \
  && git -C "$T/repo" push -q origin "$BR-fv" 2>/dev/null; git -C "$T/repo" checkout -q main
TV2=$(git -C "$T/repo" rev-parse "$BR-fv")
CLAUDE_UNATTENDED=1 DISPATCH_ACCOUNT="$T/account-forced" fin fv "$TV2" \
  '{"by": "chain", "rule": "C", "from": "laptop", "login": "acct-here"}' "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "0" "an unattended chain relaunch carrying the force its branch's attended landing holds: queued"
check "$(qget repo--fv tip unattended account force_attended)" "$TV2 True acct-here True" "  marked unattended, its force vouched"
TW=$(mkbranch fw)
CLAUDE_UNATTENDED=1 DISPATCH_ACCOUNT="$T/account-forced" fin fw "$TW" \
  '{"by": "chain", "rule": "C", "from": "laptop", "login": "acct-here"}' "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "0" "an unattended caller's finish naming a login no attended force of its branch holds: queued (the fix round's item 12)…"
has "$T/err" "no attended force of this branch in the queue holds: queued unforced, the force dropped" "  saying why"
check "$(qget repo--fw state account force_attended finish)" 'queued  None {"by": "chain", "from": "laptop", "rule": "C"}' \
  "  …on its own pick, the force dropped, never refused at every relaunch for a record that keeps naming it"
# the landing review: a key is the repo's basename and the topic, so a same-topic sibling branch (another host, another
# date) shares repo--fv; its vouched force is never this branch's (traps-dispatch: a yes read by branch name alone)
SIB=claude/elsewhere/2026-12-01-fv
git -C "$T/repo" checkout -q -B "$SIB" main && echo sib > "$T/repo/f-sib" && git -C "$T/repo" add f-sib \
  && git -C "$T/repo" commit -qm "sibling fv" && git -C "$T/repo" push -q origin "$SIB" 2>/dev/null; git -C "$T/repo" checkout -q main
TSIB=$(git -C "$T/repo" rev-parse "$SIB")
CLAUDE_UNATTENDED=1 DISPATCH_ACCOUNT="$T/account-forced" python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$SIB" \
  --tip "$TSIB" --finish '{"by": "chain", "rule": "C", "from": "laptop", "login": "acct-here"}' "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "1" "an unattended put whose key a same-topic sibling's vouched force holds: never vouched by it (the put clashes)"
check "$(qget repo--fv branch force_attended)" "$BR-fv True" "  the sibling's entry stands as it was"
# a suspended force (finish.forced_off: a relaunch off the forced login) rides on the same word: an unattended put keeps it
# only where this branch's entry vouches for it, else drops it and queues as an unforced finish; never beside a login
git -C "$T/repo" checkout -q "$BR-fv" && echo three >> "$T/repo/f-fv" && git -C "$T/repo" commit -qam "build fv a third time" \
  && git -C "$T/repo" push -q origin "$BR-fv" 2>/dev/null; git -C "$T/repo" checkout -q main
TV3=$(git -C "$T/repo" rev-parse "$BR-fv")
CLAUDE_UNATTENDED=1 fin fv "$TV3" '{"by": "chain", "rule": "C", "from": "laptop", "forced_off": "acct-here"}' "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "0" "an unattended relaunch off its branch's vouched force: queued"
check "$(qget repo--fv force_attended finish)" 'True {"by": "chain", "forced_off": "acct-here", "from": "laptop", "rule": "C"}' "  on no login, its suspended force vouched and kept"
CLAUDE_UNATTENDED=1 fin fw "$TW" '{"by": "chain", "rule": "C", "from": "laptop", "forced_off": "acct-here"}' "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "0" "an unattended relaunch naming a suspended force no attended word of its branch holds: queued…"
check "$(qget repo--fw force_attended finish)" 'None {"by": "chain", "from": "laptop", "rule": "C"}' "  …with that force dropped"
DISPATCH_ACCOUNT="$T/account-forced" fin bad "$TA" '{"by": "chain", "rule": "C", "from": "laptop", "forced_off": "acct-here", "login": "acct-here"}' "${QL2[@]}" > /dev/null 2>&1
check "$?" "2" "a suspended force beside the login it runs on: refused"
# the fix round of 2026-12-15 (D2-A): a suspended force whose lapse has passed asks the put to resume it
# (finish.forced_resume); the put runs it forced where the branch's entry vouches and the login is set up here, else
# queues it unforced and keeps it suspended, so a claimer that lacks the login is never refused at every later put
git -C "$T/repo" checkout -q "$BR-fv" && echo four >> "$T/repo/f-fv" && git -C "$T/repo" commit -qam "build fv a fourth time" \
  && git -C "$T/repo" push -q origin "$BR-fv" 2>/dev/null; git -C "$T/repo" checkout -q main
TV4=$(git -C "$T/repo" rev-parse "$BR-fv")
CLAUDE_UNATTENDED=1 DISPATCH_ACCOUNT="$T/account-forced" fin fv "$TV4" \
  '{"by": "chain", "rule": "C", "from": "laptop", "forced_off": "acct-here", "forced_resume": true}' "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "0" "an unattended relaunch resuming its branch's vouched suspended force, its login set up here: queued"
check "$(qget repo--fv account force_attended finish)" 'acct-here True {"by": "chain", "from": "laptop", "login": "acct-here", "rule": "C"}' \
  "  forced on that login again, vouched, the mark gone"
git -C "$T/repo" checkout -q "$BR-fw" && echo two >> "$T/repo/f-fw" && git -C "$T/repo" commit -qam "build fw again" \
  && git -C "$T/repo" push -q origin "$BR-fw" 2>/dev/null; git -C "$T/repo" checkout -q main
TW2=$(git -C "$T/repo" rev-parse "$BR-fw")
DISPATCH_ACCOUNT="$T/account-forced" fin fw "$TW2" \
  '{"by": "lander", "road": "refinish", "rule": "C", "from": "laptop", "forced_off": "acct-gone", "forced_resume": true}' "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "0" "a resume whose login is not set up on the putting host: queued, never refused"
check "$(qget repo--fw account force_attended finish)" ' True {"by": "lander", "forced_off": "acct-gone", "from": "laptop", "road": "refinish", "rule": "C"}' \
  "  unforced, the suspension kept for a later relaunch"
has "$T/err" "does not resume from this host" "  saying so"
fin sk "$TA" '{"by": "chain", "rule": "A", "from": "laptop", "skip": ["acct-c"], "skip_until": 1900000000}' "${QL2[@]}" > "$T/out"; check "$?" "0" "a chain relaunch's put carries the login its claim's pick leaves out"
check "$(qget repo--sk finish)" '{"by": "chain", "from": "laptop", "rule": "A", "skip": ["acct-c"], "skip_until": 1900000000}' "  stored as given"
fin chh "$TA" '{"by": "chain", "chain_by": "handed", "owed": ["docs/x.md S1"], "rule": "C", "from": "laptop", "skip": ["acct-c"]}' "${QL2[@]}" > "$T/out"; check "$?" "0" "a handed landing's chain relaunch carries chain_by=handed and owed"
check "$(qget repo--chh finish)" '{"by": "chain", "chain_by": "handed", "from": "laptop", "owed": ["docs/x.md S1"], "rule": "C", "skip": ["acct-c"]}' "  stored as given"
CLAUDE_UNATTENDED=1 fin bad "$TA" '{"by": "typed", "rule": "C", "merge": true, "from": "laptop"}' "${QL2[@]}" > /dev/null 2> "$T/err"
check "$?" "2" "an unattended caller's finish carrying merge: refused (a person's yes)"
has "$T/err" "an unattended caller never puts one" "  saying why"
REGATTA_UNATTENDED=1 fin bad "$TA" '{"by": "override", "rule": "C", "merge": true, "from": "laptop"}' "${QL2[@]}" > /dev/null 2>&1
check "$?" "2" "  under the marker's new name too"
fin bad "$TA" '{"by": "sweep", "rule": "A", "from": "buildbox"}' "${QL2[@]}" > /dev/null 2> "$T/err"; check "$?" "2" "a \`from\` other than the putting host: refused"
CLAUDE_UNATTENDED=1 fin una "$TA" "$RIGHTS" "${QL2[@]}" > /dev/null; check "$?" "0" "an unattended caller's plain finish: queued (no depth env rides on a finish)"
check "$(qget repo--una env unattended)" "{} True" "  marked unattended, carrying no env"
fin bad short "$RIGHTS" "${QL2[@]}" > /dev/null 2>&1; check "$?" "2" "a tip that is no full sha: refused"
fin bad "$TA" "$RIGHTS" "${QL2[@]}" --arg --model --arg opus > /dev/null 2>&1; check "$?" "2" "a dispatch flag on a finish: refused"
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-bad" --tip "$TA" "${QL2[@]}" > /dev/null 2>&1; check "$?" "2" "--tip without --kind finish: refused"

echo "an unpinned finish is claimed by another host with room"
qreset
TA=$(mkbranch a)
fin a "$TA" "$RIGHTS" --prefer laptop --typed --claim --cap 0 --host laptop --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > "$T/out"
check "$(python3 "$T/jget.py" claimed < "$T/out")" "[]" "the putting host full (cap 0): not claimed there"
check "$(qget repo--a state prefer prefer_off | cut -d' ' -f1-2)" "queued laptop" "  preferring it, and released (prefer_off) at once for want of room"
check "$([ -n "$(qget repo--a prefer_off)" ] && [ "$(qget repo--a prefer_off)" != None ] && echo set)" "set" "  …so no peer waits out the grace"
python3 "$QB" claim "${QB2[@]}" > "$T/out" 2>&1
check "$(claimed_by a)" "claimed buildbox" "buildbox's claim takes it: the build's claim, for a finish"
P=$(ls "$JD"/org.example.claude.dispatch.repo.a.q*.plist 2>/dev/null | head -1)
check "$(python3 -c 'import plistlib, sys; print(" ".join(plistlib.load(open(sys.argv[1], "rb"))["ProgramArguments"][1:]))' "$P" 2>&1)" \
  "$BR-a --repo $(cd "$T/repo" && pwd -P) --finish --from-queue fleet:repo--a" "  its job: dispatch --finish under this claim (the rights stay in the entry)"
check "$(python3 "$QB" mine fleet:repo--a --label "$(qget repo--a job)" --json --host buildbox | python3 "$T/jget.py" kind tip)" "finish $TA" \
  "  mine --json: the job reads its entry under its own claim"
python3 "$QB" mine fleet:repo--a --label "$(qget repo--a job)" --json --host laptop > /dev/null; check "$?" "3" "  and no other host's job does"

echo "a pinned finish is claimed only on its host"
qreset
TP=$(mkbranch p)
fin p "$TP" "$RIGHTS" --pin laptop "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null
check "$(qget repo--p state host)" "queued laptop" "buildbox's claim passes it over: pinned to laptop"
python3 "$QB" claim "${QL2[@]}" > /dev/null
check "$(claimed_by p)" "claimed laptop" "  laptop's claim takes it"
# a put preferring this host whose worktree here holds what origin lacks: pinned there at the put (held_here)
git -C "$T/repo" worktree add -q "$T/wt-h" -b "$BR-h" main; echo h > "$T/wt-h/f-h"; git -C "$T/wt-h" add -A; git -C "$T/wt-h" commit -qm "unpushed"
fin h "$(git -C "$T/wt-h" rev-parse HEAD)" "$RIGHTS" --prefer laptop "${QL2[@]}" > /dev/null
check "$(qget repo--h host)" "laptop" "a finish whose commits only its worktree here holds: pinned here"
has <(qget repo--h pinned_why) "commits origin lacks" "  saying why"
# shared-queue S3 (R14): its commits pushed, the laptop's sweep lets the held pin go — to the dispatch host, never the laptop
git -C "$T/wt-h" push -q origin "$BR-h"
python3 "$QB" sweep "${QL2[@]}" > /dev/null 2>&1
check "$(qget repo--h state host prefer)" "queued  buildbox" "  its work pushed, the laptop's sweep lets the held pin go: preferring the dispatch host, not the laptop (shared-queue S3)"

echo "shared-queue S3 (R14, R15): the laptop's default preference for itself goes to the dispatch host, else to none; a typed one stays"
qreset
TV=$(mkbranch v1)
fin v1 "$TV" "$RIGHTS" --prefer laptop "${QL2[@]}" > /dev/null
check "$(qget repo--v1 host prefer)" " buildbox" "an untyped preference for the laptop, put on the laptop: the dispatch host's, unpinned"
has "$QL" '"to": "buildbox"' "  said in queue.jsonl (prefer-rerouted)"
printf 'buildbox:-finish-queue\n' > "$(cfg_own wharf-runs/features)"
TV2=$(mkbranch v2)
fin v2 "$TV2" "$RIGHTS" --prefer laptop "${QL2[@]}" > /dev/null
check "$(qget repo--v2 host prefer)" " " "  none where the dispatch host may not take it (its features refuse a finish)"
rm -f "$(cfg_own wharf-runs/features)"
TV3=$(mkbranch v3)
fin v3 "$TV3" "$RIGHTS" --prefer laptop --typed "${QL2[@]}" > /dev/null
check "$(qget repo--v3 prefer)" "laptop" "  a typed one (--typed: dispatch's --on here) stays the laptop's"
TV4=$(mkbranch v4)
fin v4 "$TV4" '{"by": "sweep", "rule": "A", "from": "buildbox"}' --prefer buildbox "${QB2[@]}" > /dev/null
check "$(qget repo--v4 prefer)" "buildbox" "  off the laptop an untyped preference for the putting host is untouched"
# a laptop run's own --next with no dispatch host set: its put prefers none, and the live entry it replaces keeps none
# (apply_op's fallback to the run's host is judged the same way)
qreset   # the finishes above would take this host's two slots
rm -f "$(cfg_own wharf-runs/dispatch-host)"
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-nx" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QL2[@]}" > /dev/null
python3 "$QB" started fleet:repo--nx --session s-nx "${QL2[@]}" > /dev/null
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-nx" --prefer laptop --by s-nx "${QL2[@]}" > "$T/out"
check "$(python3 "$T/jget.py" result < "$T/out") $(qget repo--nx state host prefer running_on)" 'replaced queued   laptop' \
  "a laptop run's own --next with no dispatch host: replaces its live entry, held there while the run lives, preferring no host"
echo buildbox > "$(cfg_own wharf-runs/dispatch-host)"
qreset

echo "a finish ranks ahead of a build of the same priority, and is otherwise ranked the same"
qreset
TR=$(mkbranch r)
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-build" "${QL2[@]}" > /dev/null
sleep 1
fin r "$TR" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-hi" --priority high "${QL2[@]}" > /dev/null
python3 "$QB" list --json "${QL2[@]}" | python3 -c 'import json,sys; print(" ".join(e["topic"] for e in json.load(sys.stdin)["entries"] if e["state"] == "queued"))' > "$T/out"
check "$(cat "$T/out")" "hi r build" "a high build, then the normal finish ahead of the older normal build"
python3 "$QB" claim --host laptop --cap 1 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(qget repo--hi state) $(qget repo--r state) $(qget repo--build state)" "claimed queued queued" "one slot: the high build takes it"
# one HOME stands for both hosts here, so buildbox counts laptop's claim too: its cap 2 is one slot
python3 "$QB" claim --host buildbox --cap 2 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(qget repo--r state) $(qget repo--build state)" "claimed queued" "  the next slot: the finish, ahead of the build of its priority"

# cap-split (docs/cap-split-2026-11-02.md): a waiting landing once kept the cap its start read and recounted every
# claim against it after the host's cap was raised. A waiting finish holds no cap: each claim judges it by the cap
# that claim was handed (dispatch's, read fresh each pass), raised or lowered since the put.
echo "cap-split: a waiting finish meets each claim's cap, never the cap at its put"
qreset
for n in c1 c2 c3; do python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-$n" "${QL2[@]}" > /dev/null; done
python3 "$QB" claim --host laptop --cap 3 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(qget repo--c1 state) $(qget repo--c2 state) $(qget repo--c3 state)" "claimed claimed claimed" "three runs fill a cap of 3"
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-wb" "${QL2[@]}" > /dev/null
sleep 1
# --typed: an untyped laptop preference is rerouted to the dispatch host (shared-queue S3's R14), and this case is
# about the cap, not the reroute, so its finishes prefer the laptop as dispatch's --on here would
TW=$(mkbranch w)
fin w "$TW" "$RIGHTS" --prefer laptop --typed --claim --cap 3 --host laptop --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(qget repo--w state) $(qget repo--wb state)" "queued queued" "  a finish put at cap 3 with 3 busy waits, beside a build"
# each step below is one a claim judging by the put's cap would answer the other way
python3 "$QB" claim --host laptop --cap 4 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(claimed_by w) $(qget repo--wb state)" "claimed laptop queued" "  the cap raised to 4: the next claim starts the finish (at the put's 3 it would wait); the build keeps waiting (the landing slot)"
TW2=$(mkbranch w2)
fin w2 "$TW2" "$RIGHTS" --prefer laptop --typed --claim --cap 4 --host laptop --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(qget repo--w2 state)" "queued" "  a second finish put at cap 4 with 4 busy waits"
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-c1" "${QL2[@]}" > /dev/null; check "$?" "0" "  one run ends: 3 busy"
python3 "$QB" claim --host laptop --cap 3 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(qget repo--w2 state) $(qget repo--wb state)" "queued queued" "  the cap lowered to 3 while it waits: not started over the new cap (at the put's 4 it would start)"

echo "landing-floor: no host claims a finish below normal (the owner, 2026-11-06)"
qreset
TL=$(mkbranch lo); TN=$(mkbranch nm)
fin lo "$TL" "$RIGHTS" --priority low --prefer laptop --typed "${QL2[@]}" > /dev/null; check "$?" "0" "a low finish: put (the floor is the claim's, not the put's)"
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-lowbuild" --priority low "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QL2[@]}" > "$T/out" 2>&1
check "$(qget repo--lo state)" "queued" "a low finish is not claimed, with room to spare"
check "$(qget repo--lowbuild state)" "claimed" "  a low build in the same pass still is: builds have no floor"
python3 "$QB" list "${QL2[@]}" > "$T/out" 2>&1
has "$T/out" "a finish below normal is held (priority low): no host claims a landing below normal; raise it with \`autofinish-run <worktree> --priority high\`" "  the listing says why and how to lift it"
hasnt "$T/out" "waits for a run to end" "  in words that are not the cap's (helm's CAP_RE, the core's ASK_EXEMPT_RE)"
python3 "$QB" list --json "${QL2[@]}" > "$T/out.json" 2>/dev/null
check "$(python3 -c 'import json,sys; e={x["key"]: x for x in json.load(open(sys.argv[1]))["entries"]}["repo--lo"]; print(e.get("finish_hold", "")[:44], e.get("start_hold"))' "$T/out.json")" \
  "a finish below normal is held (priority low) None" "  the JSON listing carries it as finish_hold, apart from the start floor's start_hold (helm's board)"
TL2=$(mkbranch lo2)
fin lo2 "$TL2" "$RIGHTS" --priority low "${QL2[@]}" > /dev/null   # no preference: nothing but the floor holds it from a peer
python3 "$QB" claim --host buildbox --cap 9 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null   # room to spare: one HOME stands for both hosts
check "$(qget repo--lo2 state)" "queued" "  no other host takes one either (unpreferred, so the floor alone holds it)"
check "$(qget repo--lo prefer prefer_off)" "laptop None" "  and, preferring this host as a real put does, the refusal releases nothing to a peer (no prefer_off)"
fin nm "$TN" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim --host laptop --cap 4 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(qget repo--nm state) $(qget repo--lo state)" "claimed queued" "a finish with no flag (normal) is claimed in the pass that leaves the low one"
cat > "$T/floor.py" <<'PY'
import sys
sys.dont_write_bytecode = True
from importlib.machinery import SourceFileLoader
q = SourceFileLoader("dq", sys.argv[1]).load_module()
base = {"state": "queued", "branch": "claude/x/2026-11-06-t", "repo": sys.argv[2], "kind": "finish"}
for kind in ("finish", None):
    for p in ("low", "normal", "high", "force", None, "", "bogus", [], {}, ["low"]):
        e = dict(base, kind=kind) if kind else {k: v for k, v in base.items() if k != "kind"}
        if p is not None:
            e["priority"] = p
        print("%s %s: %s" % (kind or "build", p, "held" if q.floor_refusal(e) else "free"))
PY
python3 "$T/floor.py" "$QB" "$T/repo" > "$T/out" 2>&1
has "$T/out" "finish low: held" "a low finish is under the floor"
has "$T/out" "finish normal: free" "  a normal one is not"
has "$T/out" "finish high: free" "  a high one is not"
has "$T/out" "finish force: free" "  a force one is not"
has "$T/out" "finish None: free" "  one with no priority reads as normal"
has "$T/out" "finish bogus: free" "  a value no rank knows reads as normal, as rank() reads it"
has "$T/out" "finish []: free" "  an empty list reads as normal, and raises nothing"
has "$T/out" "build low: free" "a low build has no floor"

echo "one run per tip, from the queue alone"
qreset
TO=$(mkbranch o)
fin o "$TO" "$RIGHTS_B" "${QB2[@]}" > /dev/null; python3 "$QB" claim "${QB2[@]}" > /dev/null
fin o "$TO" '{"by": "typed", "rule": "C", "from": "laptop"}' "${QL2[@]}" > "$T/out"; check "$?" "3" "a second start of a claimed finish, from any host: busy (exit 3)"
check "$(python3 "$T/jget.py" result < "$T/out")" "busy claimed on buildbox (a finish)" "  saying where it runs"
python3 "$QB" started fleet:repo--o --label "$(qget repo--o job)" --session s-o "${QB2[@]}" > /dev/null
fin o "$TO" "$RIGHTS_B" "${QB2[@]}" > "$T/out"; check "$?" "3" "  running: busy, from its own host too"
check "$(python3 "$T/jget.py" result < "$T/out")" "busy running on buildbox (a finish)" "  never a second finish queued behind it"
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-o" "${QL2[@]}" > "$T/out"; check "$?" "3" "  a build put on a running finish from another host: busy, as on any live entry"
python3 "$QB" ended --repo "$T/repo" --branch "$BR-o" --session s-o "${QB2[@]}" > /dev/null
check "$(qget repo--o state ran_on tip)" "ended buildbox $TO" "its run's end leaves a tombstone: ended, where, which tip"
python3 "$QB" list "${QL2[@]}" > "$T/out"; hasnt "$T/out" "repo--o" "  which the plain list leaves out"
python3 "$QB" list --all "${QL2[@]}" > "$T/out"; has "$T/out" "ran ${TO:0:7} on buildbox: its end not recorded yet" "  and --all shows"
python3 "$QB" finished fleet:repo--o --session s-o --outcome stopped --gate G4 "${QB2[@]}" > /dev/null
check "$(qget repo--o outcome gate)" "stopped G4" "autofinish-run's record() writes the outcome into it"
python3 "$QB" finished fleet:repo--o --session s-other --outcome launched "${QB2[@]}" > "$T/out"
check "$(qget repo--o outcome)" "stopped" "  another session's word moves nothing"
fin o "$TO" "$RIGHTS" "${QL2[@]}" > "$T/out"; check "$?" "3" "the same tip again, by the sweep of another host: refused"
check "$(python3 "$T/jget.py" result < "$T/out")" "ran ${TO:0:7} on buildbox: stopped G4" "  naming the run that holds it"
python3 "$QB" has --repo "$T/repo" --branch "$BR-o" "${QL2[@]}" > /dev/null; check "$?" "0" "  a tombstone is no entry to \`has\` (yolo_launch, the one-shot's check)"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import queue_holds as q; h = q.Holds(sys.argv[2]); print(h.why(sys.argv[3], sys.argv[4]), (h.ended(sys.argv[3], sys.argv[4]) or {}).get("tip"))' "$B" "$QB" "$T/repo" "$BR-o")" \
  "None $TO" "queue_holds: no next step, and the tombstone for the sweep to read"
git -C "$T/repo" checkout -q "$BR-o"; git -C "$T/repo" commit -q --allow-empty -m more; git -C "$T/repo" push -q origin "$BR-o" 2>/dev/null; git -C "$T/repo" checkout -q main
TO2=$(git -C "$T/repo" rev-parse "$BR-o")
fin o "$TO2" "$RIGHTS" "${QL2[@]}" > "$T/out"; check "$?" "0" "a new tip takes the tombstone's place"
check "$(qget repo--o state tip)" "queued $TO2" "  queued at that tip"
python3 "$QB" claim "${QL2[@]}" > /dev/null; python3 "$QB" started fleet:repo--o --label "$(qget repo--o job)" --session s-o2 "${QL2[@]}" > /dev/null
python3 "$QB" finished fleet:repo--o --session s-o2 --outcome never-started --gate never-started "${QL2[@]}" > /dev/null
check "$(qget repo--o state outcome)" "ended never-started" "a session that started and never replied holds its tip (as autofinish-run's same-tip rule does)"
fin o "$TO2" "$RIGHTS" "${QL2[@]}" > /dev/null; check "$?" "3" "  the sweep's put of it: refused"
fin o "$TO2" '{"by": "typed", "rule": "C", "from": "laptop"}' "${QL2[@]}" > /dev/null; check "$?" "3" "  a person's too: a new commit starts it, as on the old road"
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-o" "${QL2[@]}" > /dev/null
git -C "$T/repo" checkout -q "$BR-o"; git -C "$T/repo" commit -q --allow-empty -m again; git -C "$T/repo" push -q origin "$BR-o" 2>/dev/null; git -C "$T/repo" checkout -q main
TO3=$(git -C "$T/repo" rev-parse "$BR-o")
fin o "$TO3" "$RIGHTS" "${QL2[@]}" > /dev/null; python3 "$QB" claim "${QL2[@]}" > /dev/null
python3 "$QB" started fleet:repo--o --label "$(qget repo--o job)" --session s-o3 "${QL2[@]}" > /dev/null
python3 "$QB" finished fleet:repo--o --session s-o3 --outcome never-started --gate refused "${QL2[@]}" > /dev/null
check "$(qget repo--o state)" "" "a start dispatch refused before any session takes its tombstone away: the tip may start again"
qreset
TD=$(mkbranch d)
fin d "$TD" "$RIGHTS_B" "${QB2[@]}" > /dev/null; python3 "$QB" claim "${QB2[@]}" > /dev/null
python3 "$QB" started fleet:repo--d --label "$(qget repo--d job)" --session s-d "${QB2[@]}" > /dev/null
python3 "$QB" finished fleet:repo--d --session s-d --outcome died "${QB2[@]}" > /dev/null
check "$(qget repo--d outcome died_n)" "died 1" "a death counted in the tombstone (the putting host keeps no record of a run elsewhere)"
fin d "$TD" "$RIGHTS" "${QL2[@]}" > /dev/null; check "$?" "0" "a run that died: its tip may start again (the sweep's one retry)"
check "$(qget repo--d died_n)" "1" "  the retry carries the count"
python3 "$QB" claim "${QL2[@]}" > /dev/null; python3 "$QB" started fleet:repo--d --label "$(qget repo--d job)" --session s-d2 "${QL2[@]}" > /dev/null
python3 "$QB" finished fleet:repo--d --session s-d2 --outcome died "${QL2[@]}" > /dev/null
fin d "$TD" "$RIGHTS" "${QL2[@]}" > "$T/out"; check "$?" "3" "died twice: the sweep's put is refused"
check "$(python3 "$T/jget.py" result < "$T/out")" "ran ${TD:0:7} on laptop: died 2 times" "  saying so"
fin d "$TD" '{"by": "typed", "rule": "C", "from": "laptop"}' "${QL2[@]}" > /dev/null; check "$?" "0" "  a person's /finish of it still goes"
# a start that never ran (a fetch that failed, origin without the tip) ends `failed`: it holds the sweep, never a person
TF=$(mkbranch fl)
fin fl "$TF" "$RIGHTS_B" "${QB2[@]}" > /dev/null; python3 "$QB" claim "${QB2[@]}" > /dev/null
python3 "$QB" failed fleet:repo--fl --label "$(qget repo--fl job)" --why "fetching origin's branch failed here" "${QB2[@]}" > /dev/null
check "$(qget repo--fl state outcome)" "ended failed" "a claimed finish that failed before its start: its tombstone says failed"
fin fl "$TF" "$RIGHTS" "${QL2[@]}" > /dev/null; check "$?" "3" "  the sweep's put of that tip: refused"
fin fl "$TF" '{"by": "override", "rule": "C", "from": "laptop"}' "${QL2[@]}" > /dev/null; check "$?" "0" \
  "  a person's /finish of it: queued (nothing ran, so the tip is theirs to try again)"

echo "a cancelled finish stays cancelled: nothing queues it again unasked"
qreset
TC=$(mkbranch c)
fin c "$TC" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-c" "${QL2[@]}" > "$T/out"; check "$?" "0" "dispatch BRANCH --cancel's verb on a queued finish: 0"
has "$T/out" "cancelled the queue entry fleet:repo--c" "  saying so"
check "$(qget repo--c state outcome)" "ended cancelled" "  its tombstone says cancelled"
fin c "$TC" "$RIGHTS" "${QL2[@]}" > "$T/out"; check "$?" "3" "the sweep's put of that tip: refused"
check "$(python3 "$T/jget.py" result < "$T/out")" "ran ${TC:0:7} on ?: cancelled" "  naming the cancel"
fin c "$TC" '{"by": "chain", "rule": "C", "from": "laptop"}' "${QL2[@]}" > /dev/null; check "$?" "3" "  a chain relaunch: refused too"
CLAUDE_UNATTENDED=1 fin c "$TC" '{"by": "override", "rule": "C", "from": "laptop"}' "${QL2[@]}" > /dev/null; check "$?" "3" \
  "an unattended caller's --by override: no person, the cancel stands"
SKIPPER_SCOPE=s fin c "$TC" '{"by": "override", "rule": "C", "from": "laptop"}' "${QL2[@]}" > /dev/null; check "$?" "3" \
  "a skipper's --by override: no person either, the cancel stands"
fin c "$TC" '{"by": "typed", "rule": "C", "from": "laptop"}' "${QL2[@]}" > /dev/null; check "$?" "0" "a person's /finish of it: queued"
fin c2 "$(mkbranch c2)" "$RIGHTS_B" "${QB2[@]}" > /dev/null; python3 "$QB" claim "${QB2[@]}" > /dev/null
J=$(qget repo--c2 job)
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-c2" "${QB2[@]}" > "$T/out"
check "$(qget repo--c2 state outcome)" "ended cancelled" "a claimed finish cancelled before its run: its tombstone, its job booted out"
has "$T/calls" "bootout gui/$(id -u)/$J" "  the job's bootout"
python3 "$QB" mine fleet:repo--c2 --label "$J" --host buildbox > /dev/null; check "$?" "3" "  and a job that fired anyway finds it no longer its claim"
# a claim's start asks `mine` again under the start lock (node-lands' finding 2): dispatch --start --queued of a cancelled claim
"$B/dispatch" --start "/finish $BR-c2 --unattended" "$T/repo" "finish · c2" --queued fleet:repo--c2 --dry-run > "$T/out" 2>&1; check "$?" "2" \
  "--queued without --job: refused"
"$B/dispatch" "$BR-c2" --repo "$T/repo" --finish > "$T/out" 2>&1; check "$?" "2" "--finish without its claim: refused"

echo "the claimed job's start: its worktree, its rights from the entry, the claim held"
qreset
TE=$(mkbranch e)
git -C "$T/repo" worktree add -q "$T/wt-e" "$BR-e" 2>/dev/null
cat > "$T/dispatch-start" <<EOF
#!/bin/bash
printf '%s\n' "\$@" > "$T/start.args"
python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.consume_finish_pick(target="dispatch"))' "$B/../../regatta/hooks" > "$T/start.receipt"
printf '%s\n' "\$DISPATCH_ATTEMPT" > "$T/start.attempt"
sid=; prev=; for a in "\$@"; do [ "\$prev" = --session-id ] && sid=\$a; prev=\$a; done
echo "== claude 4242, session \$sid, screen s, name \"finish-e\""
EOF
chmod +x "$T/dispatch-start"
cat > "$T/api_stub.py" <<'PY'
def api(method, path, body=None, tok=None, timeout=15):
    return 404, None
PY
mkdir -p "$T/h/.acct-queue" "$(cfg_own lighthouse)"
python3 - "$T/finish-accounts.json" "$T/h/.acct-queue" <<'PY'
import json, sys, time
json.dump({"accounts": [{"label": "acct-queue", "home": sys.argv[2], "primary": True,
                         "rules": {"week_max": 90}}]}, open(sys.argv[1], "w"))
json.dump({"at": time.time(), "limits": {"five_hour": 10, "seven_day": 92}},
          open(sys.argv[2] + "/usage-probe.json", "w"))
# signed in (lighthouse's login guard: account never picks a home with no login); the logins file describes no row
json.dump({"oauthAccount": {"accountUuid": "u-acct-queue"}}, open(sys.argv[2] + "/.claude.json", "w"))
json.dump({"claudeAiOauth": {"accessToken": "t"}}, open(sys.argv[2] + "/.credentials.json", "w"))
PY
echo '{"logins": {}}' > "$T/finish-logins.json"
printf 'acct-queue:97\n' > "$(cfg_own lighthouse/week-max-finish)"
export ACCOUNTS_FILE="$T/finish-accounts.json" ACCOUNT_CLAUDE=false ACCOUNT_LOGINS="$T/finish-logins.json"
fin e "$TE" '{"by": "typed", "rule": "C", "merge": true, "from": "laptop"}' --by owner-launch --actor tick "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null
JE=$(qget repo--e job)
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JE" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/dispatch" "$BR-e" --repo "$T/repo" --finish --from-queue fleet:repo--e > "$T/out" 2>&1; check "$?" "0" "dispatch --finish: the claim's job runs autofinish-run's queued half"
has "$T/out" "the claimed finish fleet:repo--e: $BR-e at ${TE:0:7}" "  naming the entry and its tip"
has "$T/start.args" "/finish $BR-e --unattended --merge --from=laptop" "  its prompt carries the entry's rights: the merge, and the host whose yes it is"
check "$(grep -A1 -- '--why-session' "$T/start.args" | tail -1)" owner-launch "  a peer claim retains the original launching session for reporting"
check "$(cat "$T/start.receipt")" True "the queued finish passes a dispatch receipt too"
check "$(cat "$HL/Logs/claude-weekly"/autofinish-*.log | grep "run repo $BR-e started " | grep -c ' by=typed .* actor=tick — ')" "1" \
  "  and its start names the entry's initiator, never one judged again on the claiming host (queue-root-cause S15)"
check "$(grep -A1 -- '--queued' "$T/start.args" | tr '\n' ' ')" "--queued fleet:repo--e " "  its dispatch --start holds the claim (--queued)…"
check "$(grep -A1 -- '--job' "$T/start.args" | tail -1)" "$JE" "  …under the job's label (--job)"
GE=$(git -C "$T/wt-e" rev-parse --absolute-git-dir)
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["account"])' "$GE/claude/autofinish.json")" acct-queue \
  "the claim picked a login at 92%, past its build ceiling of 90, under its finish ceiling of 97"
export ACCOUNTS_FILE="$T/no-accounts.json"
rm -f "$(cfg_own lighthouse/week-max-finish)"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("queue"), d.get("from"), d.get("tip"))' "$GE/claude/autofinish.json")" \
  "fleet:repo--e laptop $TE" "  its state there names the queue entry, the putting host and the tip"
check "$(python3 - "$HL/Logs/claude-weekly/attempts.jsonl" "$T/start.attempt" "$TE" <<'PY'
import json, sys
rows, given = [json.loads(x) for x in open(sys.argv[1])], json.load(open(sys.argv[2]))
rows = [r for r in rows if r["attempt"] == given["attempt"]]
print(rows[0]["event"], *(rows[0].get(k) for k in ("kind", "store", "actor", "by")), "tip" in rows[0], given["tip"] == sys.argv[3])
PY
)" "attempt finish fleet tick tick False True" "  its try opened at the claim, and dispatch was handed it (queue-root-cause S33)"
check "$(ls "$JD" | grep -c "$JE")" "0" "  its one-shot plist gone: a login never fires it again"
# a stale job (its entry gone) starts nothing
python3 "$QB" cancel --repo "$T/repo" --branch "$BR-e" "${QB2[@]}" > /dev/null
rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JE" AUTOFINISH_DISPATCH="$T/dispatch-start" \
  "$B/dispatch" "$BR-e" --repo "$T/repo" --finish --from-queue fleet:repo--e > "$T/out" 2>&1
has "$T/out" "a stale queue job" "a job whose claim is gone: not running"
check "$([ -f "$T/start.args" ] && echo started || echo none)" "none" "  no start"
# queue-claim-finish-mine (2026-11-26) and queue-fire-race (2026-12-15): `mine` that could not tell (4) hands the claim
# back held, never reads it stale and leaves it `claimed` with no run; one that lost the lease at every ask is
# contention, its attempt given back (--contended). A stand-in queue records the words it was sent
# The stand-in is Python: autofinish-run's queue_word runs `[sys.executable, QUEUE]`, so a shell stand-in never runs
cat > "$T/mine4-queue" <<'PYQ'
import os, sys
with open(os.environ["MINE4_LOG"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
if sys.argv[1] == "mine":
    print(os.environ["MINE4_SAYS"])
    sys.exit(int(os.environ.get("MINE4_RC", "4")))
if sys.argv[1] == "refused":
    print("queue %s: queued" % sys.argv[2])
PYQ
long_lock="! refs/regatta/queue:refs/regatta/queue [remote rejected] (cannot lock ref 'refs/regatta/queue': is at 9e5d9bf0c1d2e3f4a5b6c7d8e9f0a1b2c3d4e5f6 but expected e63b4f3a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7)"
for shape in contended contended-long unread crash; do
  mrc=4
  case "$shape" in
    contended) says="contended: the queue ref's lease was lost to other hosts' writes at every ask: ! x [rejected] (stale info) (asked 6 times in 41 s)";;
    contended-long) says="contended: the queue ref's lease was lost to other hosts' writes at every ask: $long_lock (asked 6 times in 58 s)";;
    crash) says="dispatch-queue: the bound of 120 s passed"; mrc=5;;
    *) says="unreadable: error: RPC failed; HTTP 502 (asked twice)";;
  esac
  : > "$T/mine4.log"
  MINE4_RC=$mrc MINE4_LOG="$T/mine4.log" MINE4_SAYS="$says" AUTOFINISH_QUEUE="$T/mine4-queue" DISPATCH_LABEL=org.example.claude.finish.z \
    AUTOFINISH_HOST=buildbox "$B/autofinish-run" queued fleet:repo--z --repo "$T/repo" --branch "$BR-z" > "$T/out" 2>&1
  check "$?" "0" "queued finish, mine $shape (exit $mrc): its word said, exit 0"
  has "$T/out" "queued again: the queue did not authorize fleet:repo--z" "  handed back, said as queued again, never a stale job"
  hasnt "$T/out" "a stale queue job" "  never read as stale"
  has "$T/mine4.log" "refused fleet:repo--z --label org.example.claude.finish.z" "  its own conditional hand-back, by its job's label"
  has "$T/mine4.log" "--start-held" "  held for the next claim, no host skipping it"
  has "$T/mine4.log" "the next step waits for a run to end" "  its --why keeps the cap's waiting words"
  case "$shape" in
    (contended*)
      has "$T/mine4.log" "--code queue-contended --contended" "  contention: its attempt given back"
      has "$T/mine4.log" "--why the queue did not authorize fleet:repo--z (contended: the queue ref's lease was lost to other hosts' writes" \
        "  its --why keeps the contended head helm's stalls read as a wait";;
    (*)
      has "$T/mine4.log" "--code queue-unread" "  an unread home: a wait"
      hasnt "$T/mine4.log" "--contended" "  but no contention, so its attempt stays spent";;
  esac
  hasnt "$T/mine4.log" "unreserve" "  no unreserve as a stale job's"
done
# a claim whose tip origin has moved past: failed for good, its tombstone holding that tip
TM=$(mkbranch m)
fin m "$TM" "$RIGHTS" "${QL2[@]}" > /dev/null; python3 "$QB" claim "${QB2[@]}" > /dev/null; JM=$(qget repo--m job)
git -C "$T/repo" checkout -q "$BR-m"; git -C "$T/repo" commit -q --allow-empty -m "more since"; git -C "$T/repo" push -q origin "$BR-m" 2>/dev/null; git -C "$T/repo" checkout -q main
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JM" AUTOFINISH_DISPATCH="$T/dispatch-start" \
  "$B/dispatch" "$BR-m" --repo "$T/repo" --finish --from-queue fleet:repo--m > "$T/out" 2>&1
has "$T/out" "not the queued tip ${TM:0:7}" "origin moved past the queued tip: said"
check "$(qget repo--m state outcome)" "ended failed" "  failed: its tombstone holds the old tip (the sweep judges the new one)"

echo "a typed /finish of a tip whose finish stopped, an answer in the store: put, claimed, applied, started (answer-road-redo S9)"
qreset
export ACCOUNTS_FILE="$T/finish-accounts.json" ACCOUNT_CLAUDE=false ACCOUNT_LOGINS="$T/finish-logins.json"
printf 'acct-queue:97\n' > "$(cfg_own lighthouse/week-max-finish)"
mkbranch sa > /dev/null
git -C "$T/repo" worktree add -q "$T/wt-sa" "$BR-sa" 2>/dev/null
mkdir -p "$T/wt-sa/docs"
printf '%s\n' '# A doc' '' 'Status: proposed — 0 of 1 decisions answered' '' '## D-list' '' '- **D1 — Which road**' '  - A — the short one' \
  '  - B — the long one' '' '  Reversible: yes' '' '  ➤ Recommended: A' '' '  ➤ Answer:' '' > "$T/wt-sa/docs/x.md"
git -C "$T/wt-sa" add docs/x.md; git -C "$T/wt-sa" commit -qm "a doc that asks"; git -C "$T/wt-sa" push -q origin "$BR-sa" 2>/dev/null
TSA=$(git -C "$T/wt-sa" rev-parse HEAD)
fin sa "$TSA" "$RIGHTS_B" "${QB2[@]}" > /dev/null; python3 "$QB" claim "${QB2[@]}" > /dev/null
python3 "$QB" started fleet:repo--sa --label "$(qget repo--sa job)" --session s-sa "${QB2[@]}" > /dev/null
python3 "$QB" ended --repo "$T/repo" --branch "$BR-sa" --session s-sa "${QB2[@]}" > /dev/null
python3 "$QB" finished fleet:repo--sa --session s-sa --outcome stopped --gate G4 "${QB2[@]}" > /dev/null
GSA=$(git -C "$T/wt-sa" rev-parse --absolute-git-dir); mkdir -p "$GSA/claude"
python3 - "$GSA/claude/autofinish.json" "$TSA" <<'PY'
import json, sys
json.dump({"started": "2026-12-24T10:00:00-08:00", "session": "s-sa", "tip": sys.argv[2], "by": "sweep",
           "rule": "A", "ended": "2026-12-24T10:15:00-08:00", "outcome": "stopped", "gate": "G4"}, open(sys.argv[1], "w"))
PY
typed_sa() {   # a typed /finish on buildbox, whose put starts nothing by itself (no slot)
  DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true AUTOFINISH_API_STUB="$T/api_stub.py" \
    "$B/autofinish-run" "$T/wt-sa" --by typed --session s-caller
}
typed_sa > "$T/out" 2>&1; check "$?" "3" "nothing in the store: the stopped tip holds"
has "$T/out" "no retry on the same tip" "  in today's words, before any put"
python3 "$QB" answers add --repo "$T/repo" --branch "$BR-sa" --answer \
  '[{"rel": "docs/x.md", "item": "D1", "line": "Relayed from sk-1 (skipper, 2026-12-24): B", "from": "sk-1"}]' > /dev/null
fin sa "$TSA" "$RIGHTS_B" --answers-wait "${QB2[@]}" > "$T/out"; check "$?" "3" "a sweep's put that says answers wait: refused, the tip held"
typed_sa > "$T/out" 2>&1; check "$?" "0" "an answer waits: the typed /finish is put"
has "$T/out" "queued: fleet:repo--sa (a finish of ${TSA:0:7})" "  at the stopped tip"
check "$(git -C "$T/wt-sa" rev-parse HEAD) $(qget repo--sa state tip answers_wait)" "$TSA queued $TSA True" \
  "  the hook's own start applied nothing, and the entry says what it waits for, on whichever host claims it"
python3 "$QB" claim "${QB2[@]}" > /dev/null; JSA=$(qget repo--sa job); rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JSA" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/dispatch" "$BR-sa" --repo "$T/repo" --finish --from-queue fleet:repo--sa > "$T/out" 2>&1; check "$?" "0" "its claim: the job starts"
TSA2=$(git -C "$T/wt-sa" rev-parse HEAD)
has "$T/out" "the stored answers are on the branch at ${TSA2:0:7}" "  the answer applied first"
check "$(git -C "$T/wt-sa" rev-parse HEAD^) $(git -C "$T/repo" ls-remote origin "refs/heads/$BR-sa" | cut -f1)" "$TSA $TSA2" "  one commit on the stopped tip, on origin"
check "$(git -C "$T/wt-sa" show HEAD:docs/x.md | grep -c 'skipper, 2026-12-24): B')" "1" "  the doc holds it"
has "$T/start.args" "The launcher applied D1 of docs/x.md before this run started" "  and the finish is told"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["tip"], d.get("queue_entry_tip"))' "$GSA/claude/autofinish.json")" "$TSA2 $TSA" \
  "  its record: the tip it runs at, and its entry's"
check "$(python3 "$B/../../helm/bin/ask" stored --repo "$T/repo" --branch "$BR-sa" --worktree "$T/wt-sa" 2>/dev/null | head -1)" "0" \
  "  and nothing waits any more"
export ACCOUNTS_FILE="$T/no-accounts.json"
rm -f "$(cfg_own lighthouse/week-max-finish)"
qreset   # its run stays going here: a slot the later cases' claims need

echo "finish-gone-branch: origin's missing ref ends the first claim; other fetch failures stay queued"
mkdir -p "$T/gone-git"
cat > "$T/gone-git/git" <<'SH'
#!/bin/sh
for arg; do
  if [ "$arg" = "+refs/heads/$GONE_FETCH_BRANCH:refs/remotes/origin/$GONE_FETCH_BRANCH" ]; then
    printf '%s\n' "$GONE_FETCH_ERROR" >&2
    exit 128
  fi
done
exec "$GONE_REAL_GIT" "$@"
SH
chmod +x "$T/gone-git/git"
export GONE_REAL_GIT="$(command -v git)" LANDED_NO_GH=1
for kind in unlanded landed empty reset network auth timeout; do
  name="gone-$kind"; branch="$BR-$name"
  TG=$(mkbranch "$name")
  if [ "$kind" = empty ]; then
    git -C "$T/repo" checkout -q "$branch"
    git -C "$T/repo" rm -q "f-$name"; git -C "$T/repo" commit -qm "revert the branch's work"
    git -C "$T/repo" push -q origin "$branch"; git -C "$T/repo" checkout -q main
    TG=$(git -C "$T/repo" rev-parse "$branch")
  elif [ "$kind" = reset ]; then
    git -C "$T/repo" branch -f "$branch" main >/dev/null
    TG=$(git -C "$T/repo" rev-parse "$branch")
  fi
  fin "$name" "$TG" '{"by": "sweep", "rule": "A", "from": "laptop", "origin_has_tip": true}' "${QL2[@]}" > /dev/null
  python3 "$QB" claim "${QB2[@]}" > /dev/null; JG=$(qget "repo--$name" job)
  check "$(qget "repo--$name" state attempts)" "claimed 1" "$kind: the first claim"
  gone_path="$PATH"; fetch_error=""
  case "$kind" in
    landed)
      TLG="$TG"
      # Rebase-merge: the queued tip has a different sha from the commit on main.
      GIT_COMMITTER_DATE='2026-12-01T00:00:00Z' git -C "$T/repo" cherry-pick "$TG" >/dev/null
      git -C "$T/repo" push -q origin main
      # No local branch or tracking ref: only the entry's queued tip remains as a content candidate.
      git -C "$T/repo" branch -D "$branch" >/dev/null
      git -C "$T/repo" update-ref -d "refs/remotes/origin/$branch" ;;
    network) fetch_error='fatal: Could not resolve host: example.invalid' ;;
    auth) fetch_error='fatal: Authentication failed' ;;
    timeout) fetch_error='fatal: connection timed out' ;;
  esac
  case "$kind" in
    network|auth|timeout) gone_path="$T/gone-git:$PATH" ;;
    *) git --git-dir="$T/origin.git" update-ref -d "refs/heads/$branch" ;;
  esac
  rm -f "$T/start.args"
  PATH="$gone_path" GONE_FETCH_BRANCH="$branch" GONE_FETCH_ERROR="$fetch_error" \
    DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JG" \
    AUTOFINISH_DISPATCH="$T/dispatch-start" "$B/dispatch" "$branch" --repo "$T/repo" --finish \
    --from-queue "fleet:repo--$name" > "$T/out" 2>&1
  check "$?" 0 "$kind: the queue job exits cleanly"
  check "$([ -f "$T/start.args" ] && echo started || echo none)" none "$kind: no finish session starts"
  case "$kind" in
    network|auth|timeout)
      check "$(qget "repo--$name" state outcome)" "queued None" "$kind: handed back"
      has "$T/out" 'handed back to the queue' "$kind: the transient refusal is said" ;;
    *)
      outcome=failed; [ "$kind" != landed ] || outcome=launched
      check "$(qget "repo--$name" state outcome attempts)" "ended $outcome 1" "$kind: final on its first claim"
      has "$T/out" "origin has no such branch: $branch" "$kind: names the missing branch"
      python3 "$QB" claim "${QL2[@]}" > /dev/null
      check "$(qget "repo--$name" state attempts)" "ended 1" "$kind: another host never reclaims it"
      # Replaying the old job also cannot card or end it twice.
      DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JG" "$B/autofinish-run" queued \
        "fleet:repo--$name" --repo "$T/repo" --branch "$branch" > "$T/out" 2>&1 ;;
  esac
  cat > "$T/gone-cards.py" <<'PY'
import json, sys
rows = [json.loads(line) for line in open(sys.argv[1])]
cards = [r for r in rows if r.get("event") == "card" and r.get("card") == "queue-failed" and r.get("key") == sys.argv[2]]
assert all(r.get("branch") == sys.argv[3] and "origin has no such branch" in r["why"] for r in cards)
print(len(cards))
PY
  check "$(python3 "$T/gone-cards.py" "$QL" "fleet:repo--$name" "$branch")" \
    "$([ "$kind" = unlanded ] || [ "$kind" = empty ] || [ "$kind" = reset ] && echo 1 || echo 0)" \
    "$kind: exactly one failure card for unproved missing work, none otherwise"
  case "$kind" in network|auth|timeout) python3 "$QB" cancel --repo "$T/repo" --branch "$branch" "${QB2[@]}" > /dev/null ;; esac
done
unset GONE_REAL_GIT LANDED_NO_GH

cat > "$T/gone-races.py" <<'PY'
import importlib.machinery, json, os, subprocess, sys, types
from unittest.mock import patch
sys.dont_write_bytecode = True
af = importlib.machinery.SourceFileLoader("af_gone", sys.argv[1]).load_module()
repo, branch, tip = sys.argv[2:5]
args = types.SimpleNamespace(by="sweep", dry=False)
for stage in ("object", "tracking ref"):
    for missing in (True, False):
        t = types.SimpleNamespace(path=repo, branch=branch, tip=tip)
        def git(where, *a):
            return "remote" if stage == "tracking ref" and a[-1] == "remote^{commit}" else ""
        error = (128, "", "fatal: couldn't find remote ref refs/heads/" + branch) if missing else (124, "", "no answer in 30 s")
        with patch.object(af, "read_origin", return_value="remote"), patch.object(af, "git", side_effect=git), \
                patch.object(af, "tip_relation", return_value="apart"), patch.object(af, "fetch_main", return_value="origin/main"), \
                patch.object(af, "quiet_git", return_value=error):
            why = af.tip_gate(t, args)
        assert (why == af.gone_branch(branch)) == missing, (stage, why)
        entry = dict(branch=branch, tip=tip, finish=dict(by="sweep", rule="A", origin_has_tip=True, **{"from": "laptop"}))
        calls = []
        def word(verb, *a):
            calls.append(verb)
            return (0, json.dumps(entry), "") if verb == "mine" else (0, "", "")
        def refused(a):
            a.refused_why, a.fetch_failed = why, args.fetch_failed
            return af.ORIGIN_RC
        # The branch disappeared, or origin stopped answering, after queued_worktree succeeded.
        with patch.dict(os.environ, DISPATCH_LABEL="gone-job", LANDED_NO_GH="1"), \
                patch.object(af, "queue_word", side_effect=word), patch.object(af, "self_host", return_value="buildbox"), \
                patch.object(af, "queued_worktree", return_value=(repo, 0, None)), patch.object(af, "read_state", return_value=None), \
                patch.object(af, "run_main", side_effect=refused):
            assert af.queued_main(["fleet:gone", "--repo", repo, "--branch", branch]) == 0
        assert calls == ["mine", "landed" if missing else "refused"], calls
        print("  ok   %s fetch during a finish start: %s" % (stage, calls[-1]))

def g(*a):
    return subprocess.check_output(["git", "-C", repo, *a], text=True).strip()
# A stale local tip that landed must never stand for a newer queued tip, or an absent object.
g("update-ref", "refs/heads/" + branch, tip)
new = subprocess.check_output(["git", "-C", repo, "commit-tree", g("rev-parse", "refs/heads/" + branch.replace("landed", "unlanded") + "^{tree}"),
                               "-p", tip, "-m", "work after the landed tip"], text=True).strip()
for queued_tip in (new, "f" * 40):
    entry["tip"] = queued_tip
    calls.clear()
    with patch.dict(os.environ, DISPATCH_LABEL="gone-job", LANDED_NO_GH="1"), \
            patch.object(af, "queue_word", side_effect=word), patch.object(af, "self_host", return_value="buildbox"):
        assert af.queued_main(["fleet:gone", "--repo", repo, "--branch", branch]) == 0
    assert calls == ["mine", "failed"], calls
    print("  ok   a stale landed tip cannot prove queued tip " + queued_tip[:7])
with patch.dict(os.environ, DISPATCH_LABEL="gone-job"), patch.object(af, "queue_word", side_effect=word), \
        patch.object(af, "self_host", return_value="buildbox"), patch.object(af, "load_bin", side_effect=RuntimeError("proof unread")):
    calls.clear()
    assert af.queued_main(["fleet:gone", "--repo", repo, "--branch", branch]) == 0
assert calls == ["mine", "failed"], calls
print("  ok   an unread landed proof never retries a missing origin branch")

# origin's no ends the entry (5) only where the put saw origin hold its tip; a put whose push failed, pinned, own,
# another host's or unpinned (held_here raised), and an entry put before the field, is handed back (4) as on main.
gone = (128, "", "fatal: couldn't find remote ref refs/heads/" + branch)
for kw, code in ((dict(pinned=True), 4), (dict(own=True), 4), (dict(sent=True), 4), ({}, 4),
                 (dict(sent=True, origin_held=True), 5), (dict(pinned=True, origin_held=True), 5),
                 (dict(origin_held=True), 5)):
    with patch.object(af, "worktree_of", return_value=None), patch.object(af, "quiet_git", return_value=gone):
        got = af.queued_worktree(repo, branch, tip, **kw)
    assert got[1] == code, (kw, got)
    print("  ok   a missing origin ref with %s: code %d" % (kw or "no pin", code))
PY
python3 "$T/gone-races.py" "$B/autofinish-run" "$T/repo" "$BR-gone-landed" "$TLG" > "$T/out" 2>&1
check "$?" 0 "both later finish fetches settle a gone branch; vacuous or unread proofs never mark it landed"
cat "$T/out"

echo "the claimed job's stale copy: a clean unheld worktree moves to origin's tip with a backup branch; dirty or held refuses"
MAIN_HEAD=$(git -C "$T/repo" rev-parse HEAD)
TST1=$(mkbranch st)
git -C "$T/repo" worktree add -q "$T/wt-st" "$BR-st" 2>/dev/null
git clone -q "$T/origin.git" "$T/peer-st" 2>/dev/null
(cd "$T/peer-st" && git checkout -q -B "$BR-st" origin/main && echo rebased > f-st && git add f-st && git commit -qm "rebased st" && git push -qf origin "$BR-st" 2>/dev/null)
TST2=$(git -C "$T/peer-st" rev-parse HEAD)
fin st "$TST2" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null; JST=$(qget repo--st job)
rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JST" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/dispatch" "$BR-st" --repo "$T/repo" --finish --from-queue fleet:repo--st > "$T/out" 2>&1; check "$?" "0" "stale clean worktree: dispatch --finish exits 0"
check "$([ -f "$T/start.args" ] && echo started || echo none)" "started" "  the finish run started"
check "$(git -C "$T/wt-st" rev-parse HEAD)" "$TST2" "  the worktree moved to the queued tip"
BAK_ST="$BR-st-stale-${TST1:0:7}"
check "$(git -C "$T/wt-st" rev-parse --verify --quiet "refs/heads/$BAK_ST")" "$TST1" "  the old HEAD is kept on local backup branch <branch>-stale-<head7>"
check "$(git --git-dir="$T/origin.git" rev-parse --verify --quiet "refs/heads/$BAK_ST")" "" "  the backup branch is never pushed to origin"
check "$(git -C "$T/repo" symbolic-ref --short HEAD) $(git -C "$T/repo" rev-parse HEAD)" "main $MAIN_HEAD" "  the primary checkout is untouched"
has "$T/out" "backup branch $BAK_ST" "  the job's output names the backup branch"
has "$HL/Logs/claude-weekly/$(date +%Y-%m-%d)-dispatch-finish-st.log" "backup branch $BAK_ST" "  and the run's log names the backup branch"
# dirty stale worktree: refused with today's words, handed back
TSD1=$(mkbranch sd)
git -C "$T/repo" worktree add -q "$T/wt-sd" "$BR-sd" 2>/dev/null
(cd "$T/peer-st" && git checkout -q -B "$BR-sd" origin/main && echo rebased > f-sd && git add f-sd && git commit -qm "rebased sd" && git push -qf origin "$BR-sd" 2>/dev/null)
TSD2=$(git -C "$T/peer-st" rev-parse HEAD)
echo uncommitted > "$T/wt-sd/dirty.txt"
fin sd "$TSD2" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null; JSD=$(qget repo--sd job)
rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JSD" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  "$B/dispatch" "$BR-sd" --repo "$T/repo" --finish --from-queue fleet:repo--sd > "$T/out" 2>&1
has "$T/out" "has uncommitted changes; handed back to the queue" "dirty stale worktree: refused with today's words and handed back"
check "$([ -f "$T/start.args" ] && echo started || echo none) $(qget repo--sd state)" "none queued" "  not started, handed back queued"
check "$(git -C "$T/wt-sd" rev-parse HEAD) $(git -C "$T/wt-sd" rev-parse --verify --quiet "refs/heads/$BR-sd-stale-${TSD1:0:7}")" "$TSD1 " "  its HEAD untouched and no backup branch written"
# stale worktree held by a live busy session lock: refused with today's words, handed back
TSL1=$(mkbranch sl)
git -C "$T/repo" worktree add -q "$T/wt-sl" "$BR-sl" 2>/dev/null
(cd "$T/peer-st" && git checkout -q -B "$BR-sl" origin/main && echo rebased > f-sl && git add f-sl && git commit -qm "rebased sl" && git push -qf origin "$BR-sl" 2>/dev/null)
TSL2=$(git -C "$T/peer-st" rev-parse HEAD)
GSL=$(git -C "$T/wt-sl" rev-parse --absolute-git-dir)
mkdir -p "$T/cc/sessions" "$GSL/claude"
python3 - "$$" "$T/wt-sl" "$T/cc/sessions/$$.json" "$GSL/claude/owner.json" "$BR-sl" <<'PY'
import json, sys, time
pid, cwd, reg, own, br = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
json.dump({"pid": pid, "sessionId": "s-held01", "cwd": cwd, "status": "running"}, open(reg, "w"))
json.dump({"session": "s-held01", "branch": br, "seen": int(time.time())}, open(own, "w"))
PY
fin sl "$TSL2" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null; JSL=$(qget repo--sl job)
rm -f "$T/start.args"
CLAUDE_CONFIG_DIR="$T/cc" DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JSL" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  "$B/dispatch" "$BR-sl" --repo "$T/repo" --finish --from-queue fleet:repo--sl > "$T/out" 2>&1
has "$T/out" "the worktree's lock is held by session s-held01, live and running" "held stale worktree (live lock): refused with today's words"
check "$([ -f "$T/start.args" ] && echo started || echo none) $(qget repo--sl state)" "none queued" "  not started, handed back queued"
check "$(git -C "$T/wt-sl" rev-parse HEAD) $(git -C "$T/wt-sl" rev-parse --verify --quiet "refs/heads/$BR-sl-stale-${TSL1:0:7}")" "$TSL1 " "  its HEAD untouched and no backup branch written"
# stale worktree held by an unended autofinish.json record: refused with today's words, handed back
TSR1=$(mkbranch sr)
git -C "$T/repo" worktree add -q "$T/wt-sr" "$BR-sr" 2>/dev/null
(cd "$T/peer-st" && git checkout -q -B "$BR-sr" origin/main && echo rebased > f-sr && git add f-sr && git commit -qm "rebased sr" && git push -qf origin "$BR-sr" 2>/dev/null)
TSR2=$(git -C "$T/peer-st" rev-parse HEAD)
GSR=$(git -C "$T/wt-sr" rev-parse --absolute-git-dir)
mkdir -p "$GSR/claude"
python3 - "$GSR/claude/autofinish.json" "$TSR1" <<'PY'
import datetime, json, sys
now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
json.dump({"started": now, "session": "s-unended", "tip": sys.argv[2], "by": "sweep", "rule": "A", "ended": None}, open(sys.argv[1], "w"))
PY
fin sr "$TSR2" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null; JSR=$(qget repo--sr job)
rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JSR" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  "$B/dispatch" "$BR-sr" --repo "$T/repo" --finish --from-queue fleet:repo--sr > "$T/out" 2>&1
has "$T/out" "a run here on ${TSR1:0:7} has not ended: its tree is not moved under it" "held stale worktree (unended record): refused with today's words"
check "$([ -f "$T/start.args" ] && echo started || echo none) $(qget repo--sr state)" "none queued" "  not started, handed back queued"
check "$(git -C "$T/wt-sr" rev-parse HEAD) $(git -C "$T/wt-sr" rev-parse --verify --quiet "refs/heads/$BR-sr-stale-${TSR1:0:7}")" "$TSR1 " "  its HEAD untouched and no backup branch written"
# primary checkout checked out on the branch: never touched
TSP1=$(mkbranch sp)
git -C "$T/repo" checkout -q "$BR-sp"
(cd "$T/peer-st" && git checkout -q -B "$BR-sp" origin/main && echo rebased > f-sp && git add f-sp && git commit -qm "rebased sp" && git push -qf origin "$BR-sp" 2>/dev/null)
TSP2=$(git -C "$T/peer-st" rev-parse HEAD)
fin sp "$TSP2" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null; JSP=$(qget repo--sp job)
rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JSP" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  "$B/dispatch" "$BR-sp" --repo "$T/repo" --finish --from-queue fleet:repo--sp > "$T/out" 2>&1
has "$T/out" "is checked out in the primary checkout here" "primary checkout on the branch: refused, never touched"
check "$(git -C "$T/repo" rev-parse HEAD) $(qget repo--sp state)" "$TSP1 queued" "  primary checkout HEAD untouched, entry handed back"
git -C "$T/repo" checkout -q main
# a worktree ahead of the queued tip (a commit origin lacks, not pushed yet): refused, never rewound (main's refusal)
TAHEAD1=$(mkbranch ahead)
git -C "$T/repo" worktree add -q "$T/wt-ahead" "$BR-ahead" 2>/dev/null
(cd "$T/wt-ahead" && echo later > f-ahead-later && git add f-ahead-later && git commit -qm "unpushed ahead")
TAHEAD2=$(git -C "$T/wt-ahead" rev-parse HEAD)
fin ahead "$TAHEAD1" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null; JAHEAD=$(qget repo--ahead job)
rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JAHEAD" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  "$B/dispatch" "$BR-ahead" --repo "$T/repo" --finish --from-queue fleet:repo--ahead > "$T/out" 2>&1
has "$T/out" "its worktree here is at ${TAHEAD2:0:7}, ahead of origin's ${TAHEAD1:0:7}" "worktree ahead of the queued tip: refused, its commits never rewound"
check "$([ -f "$T/start.args" ] && echo started || echo none) $(qget repo--ahead state)" "none queued" "  not started, handed back queued"
check "$(git -C "$T/wt-ahead" rev-parse HEAD) $(git -C "$T/wt-ahead" rev-parse --verify --quiet "refs/heads/$BR-ahead-stale-${TAHEAD2:0:7}")" "$TAHEAD2 " "  its HEAD untouched and no backup branch written"
# a stale copy whose start then refuses (a typed finish another host put, the worktree's lock seen 5 min ago): the
# move waits for start()'s own refusals, so the refused start leaves the tree where it was (stale_move)
TSV1=$(mkbranch sv)
git -C "$T/repo" worktree add -q "$T/wt-sv" "$BR-sv" 2>/dev/null
(cd "$T/peer-st" && git checkout -q -B "$BR-sv" origin/main && echo rebased > f-sv && git add f-sv && git commit -qm "rebased sv" && git push -qf origin "$BR-sv" 2>/dev/null)
TSV2=$(git -C "$T/peer-st" rev-parse HEAD)
GSV=$(git -C "$T/wt-sv" rev-parse --absolute-git-dir); mkdir -p "$GSV/claude"
printf '{"session": "s-owner-0000-1111", "branch": "%s", "seen": %s}' "$BR-sv" "$(( $(date +%s) - 300 ))" > "$GSV/claude/owner.json"
fin sv "$TSV2" '{"by": "typed", "rule": "C", "from": "laptop"}' "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null; JSV=$(qget repo--sv job)
rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JSV" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  "$B/dispatch" "$BR-sv" --repo "$T/repo" --finish --from-queue fleet:repo--sv > "$T/out" 2>&1
has "$T/out" "not the one that typed /finish" "stale copy, the start refused by its own lock check: refused"
check "$([ -f "$T/start.args" ] && echo started || echo none) $(qget repo--sv state)" "none queued" "  not started, handed back queued"
check "$(git -C "$T/wt-sv" rev-parse HEAD) $(git -C "$T/wt-sv" rev-parse --verify --quiet "refs/heads/$BR-sv-stale-${TSV1:0:7}")" "$TSV1 " "  its HEAD never moved and no backup branch written"
# this host's own put, its worktree amended after the put (diverged, not pushed): work made here, never a stale copy
TSO1=$(mkbranch so)
git -C "$T/repo" worktree add -q "$T/wt-so" "$BR-so" 2>/dev/null
fin so "$TSO1" "$RIGHTS_B" "${QB2[@]}" > /dev/null
(cd "$T/wt-so" && echo amended > f-so && git add f-so && git commit -q --amend -m "build so, amended after the put")
TSO2=$(git -C "$T/wt-so" rev-parse HEAD)
python3 "$QB" claim "${QB2[@]}" > /dev/null; JSO=$(qget repo--so job)
rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JSO" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  "$B/dispatch" "$BR-so" --repo "$T/repo" --finish --from-queue fleet:repo--so > "$T/out" 2>&1
has "$T/out" "its worktree here is at ${TSO2:0:7}, apart from origin's ${TSO1:0:7}" "this host's own put, amended after it: refused, the newer work never set aside"
check "$([ -f "$T/start.args" ] && echo started || echo none) $(git -C "$T/wt-so" rev-parse HEAD) $(git -C "$T/wt-so" rev-parse --verify --quiet "refs/heads/$BR-so-stale-${TSO2:0:7}")" "none $TSO2 " \
  "  not started, its HEAD untouched and no backup branch written"
# a worktree ahead of the queued tip whose history walk hits a missing object (merge-base exits 1/128 on stderr):
# never classed as diverged, refused with "could not judge <head7> against <tip7>" (round 3 verifier, probe3)
TSX0=$(mkbranch sx)
git -C "$T/repo" worktree add -q "$T/wt-sx" "$BR-sx" 2>/dev/null
(cd "$T/wt-sx" && echo mid > f-sx1 && git add f-sx1 && git -c gc.auto=0 commit -qm "mid sx")
TSX1=$(git -C "$T/wt-sx" rev-parse HEAD)
(cd "$T/wt-sx" && echo head > f-sx2 && git add f-sx2 && git -c gc.auto=0 commit -qm "head sx")
TSX2=$(git -C "$T/wt-sx" rev-parse HEAD)
GOBJ="$(git -C "$T/wt-sx" rev-parse --path-format=absolute --git-common-dir)/objects/${TSX1:0:2}/${TSX1:2}"
chmod u+w "$GOBJ" && mv "$GOBJ" "$T/saved-sx1"
fin sx "$TSX0" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null; JSX=$(qget repo--sx job)
rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JSX" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  "$B/dispatch" "$BR-sx" --repo "$T/repo" --finish --from-queue fleet:repo--sx > "$T/out" 2>&1
has "$T/out" "could not judge ${TSX2:0:7} against ${TSX0:0:7}; handed back to the queue" \
  "ahead worktree with an unreadable intermediate object: refused as unjudged, never moved"
check "$([ -f "$T/start.args" ] && echo started || echo none) $(qget repo--sx state)" "none queued" "  not started, handed back queued"
check "$(git -C "$T/wt-sx" rev-parse HEAD) $(git -C "$T/wt-sx" rev-parse --verify --quiet "refs/heads/$BR-sx-stale-${TSX2:0:7}")" "$TSX2 " \
  "  its HEAD untouched and no backup branch written"
check "$(python3 - "$B/autofinish-run" "$T/wt-sx" "$TSX0" "$BR-sx" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
sys.dont_write_bytecode = True
m = SourceFileLoader("afr_sx", sys.argv[1]).load_module()
print(m.stale_move(m.Tree(sys.argv[2]), sys.argv[3], sys.argv[4]))
PY
)" "could not judge ${TSX2:0:7} against ${TSX0:0:7}" "  stale_move's own re-check refuses an unreadable history walk too"
mv "$T/saved-sx1" "$GOBJ"
# exit 0 proves ancestry whatever git warns: a ref named after a sha ("refname … is ambiguous" on stderr) must not
# turn a behind worktree into "could not judge" (main fast-forwarded it; the landing's round 5). A clone of its own
git clone -q "$T/wt-sx" "$T/amb-sx" && git -C "$T/amb-sx" tag "$TSX0" "$TSX0"
check "$(python3 - "$B/autofinish-run" "$T/amb-sx" "$TSX0" "$TSX2" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
sys.dont_write_bytecode = True
m = SourceFileLoader("afr_amb", sys.argv[1]).load_module()
print(m.ancestor_clean(sys.argv[2], sys.argv[3], sys.argv[4]))
PY
)" "True" "ancestor_clean: a clean exit 0 that warns of an ambiguous refname still reads as an ancestor"
# stale_move runs past refusal(): a stale copy whose queued tip already stopped here is refused without moving the tree
TSF1=$(mkbranch sf)
git -C "$T/repo" worktree add -q "$T/wt-sf" "$BR-sf" 2>/dev/null
(cd "$T/peer-st" && git checkout -q -B "$BR-sf" origin/main && echo rebased > f-sf && git add f-sf && git commit -qm "rebased sf" && git push -qf origin "$BR-sf" 2>/dev/null)
TSF2=$(git -C "$T/peer-st" rev-parse HEAD)
GSF=$(git -C "$T/wt-sf" rev-parse --absolute-git-dir); mkdir -p "$GSF/claude"
python3 - "$GSF/claude/autofinish.json" "$TSF2" <<'PY'
import json, sys
json.dump({"started": "2026-11-06T10:00:00-08:00", "session": "s-sf-stop", "tip": sys.argv[2], "by": "sweep",
           "rule": "A", "ended": "2026-11-06T10:15:00-08:00", "outcome": "stopped", "gate": "G4"}, open(sys.argv[1], "w"))
PY
fin sf "$TSF2" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QB2[@]}" > /dev/null; JSF=$(qget repo--sf job)
rm -f "$T/start.args"
DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_LABEL="$JSF" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  "$B/dispatch" "$BR-sf" --repo "$T/repo" --finish --from-queue fleet:repo--sf > "$T/out" 2>&1
has "$T/out" "no retry on the same tip" "stale copy, queued tip already stopped here: refusal() runs before stale_move"
check "$([ -f "$T/start.args" ] && echo started || echo none) $(qget repo--sf state outcome)" "none ended failed" \
  "  not started, tombstoned failed"
check "$(git -C "$T/wt-sf" rev-parse HEAD) $(git -C "$T/wt-sf" rev-parse --verify --quiet "refs/heads/$BR-sf-stale-${TSF1:0:7}")" "$TSF1 " \
  "  its HEAD never moved and no backup branch written"

echo "autofinish-run's put: no state, lock or waiter on the putting host"
qreset
TU=$(mkbranch u)
git -C "$T/repo" worktree add -q "$T/wt-u" "$BR-u" 2>/dev/null
GU=$(git -C "$T/wt-u" rev-parse --absolute-git-dir)
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-u" --by typed --merge --session s-caller > "$T/out" 2>&1; check "$?" "0" "a typed /finish with a queue home: exit 0"
has "$T/out" "queued: fleet:repo--u (a finish of ${TU:0:7})" "  said as queued, the window named"
check "$(qget repo--u kind state prefer tip)" "finish queued buildbox $TU" "  one fleet entry at this tip, preferring the dispatch host: the laptop's own default put prefers it no more (shared-queue S3, R14)"
has "$QL" '"event": "prefer-rerouted"' "  the reroute said in queue.jsonl"
check "$(qget repo--u finish)" '{"by": "typed", "from": "laptop", "hold": false, "launched_by": "claude-code:s-caller", "merge": true, "origin_has_tip": true, "rule": "C"}' "  carrying the typed yes to merge, its launcher, and that origin held its tip"
check "$(qget repo--u actor) $(cat "$HL/Logs/claude-weekly"/autofinish-*.log | grep "run repo $BR-u queued " | grep -c ' by=typed merge=yes actor=person — ')" "person 1" \
  "  a person's landing on the entry and in the day's log (queue-root-cause S15)"
# finish-gone-branch: a put whose push failed never says origin held its tip, so a claim hands origin's no back
TPF=$(mkbranch pf)
git --git-dir="$T/origin.git" update-ref -d "refs/heads/$BR-pf"
git -C "$T/repo" worktree add -q "$T/wt-pf" "$BR-pf" 2>/dev/null
mkdir -p "$T/nopush-git"
# only the branch's own push fails: the queue store's write to its own ref still goes through
printf '#!/bin/sh\nfor a; do case "$a" in *:refs/heads/%s) echo "fatal: unable to access origin" >&2; exit 128 ;; esac; done\nexec "%s" "$@"\n' \
  "$BR-pf" "$(command -v git)" > "$T/nopush-git/git"; chmod +x "$T/nopush-git/git"
PATH="$T/nopush-git:$PATH" DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-pf" --by typed --session s-caller > "$T/out" 2>&1
has "$T/out" "the push failed" "a put whose push failed: said"
check "$(qget repo--pf finish | python3 -c 'import json,sys; print("origin_has_tip" in json.load(sys.stdin))')" "False" \
  "  its rights never say origin held the tip"
check "$(ls "$GU/claude/" 2>/dev/null | grep -cE '^(autofinish\.json|owner\.json|autofinish-waiter\.json)$')" "0" "  and nothing of a run written here: no state, no lock, no waiter"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-u" --by sweep --rule A > "$T/out" 2>&1; check "$?" "0" "a second start of that tip while it waits: the finish in hand (exit 0), never a second"
has "$T/out" "queued already (by typed)" "  its rights kept: a sweep's put never lowers a person's yes"
check "$(qget repo--u finish | python3 -c 'import json,sys; print(json.load(sys.stdin)["merge"])')" "True" "  the entry still carries the merge"

echo "finish specs with an explicit priority return JSON without raising an existing finish"
cat > "$T/spec-dispatch" <<'SH'
#!/bin/sh
printf '%s\n' "$*" >> "$FINISH_SPEC_CALLS"
exit 99
SH
chmod +x "$T/spec-dispatch"
SPEC_FORCE="$HL/Caches/run-seed/force"; mkdir -p "$SPEC_FORCE"
for spec_priority in high force; do
  : > "$SPEC_FORCE/s-spec"
  spec_before=$("${QGIT[@]}" rev-parse refs/regatta/queue)
  DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-spec \
    AUTOFINISH_DISPATCH="$T/spec-dispatch" FINISH_SPEC_CALLS="$T/spec.calls" \
    "$B/autofinish-run" "$T/wt-u" --by typed --priority "$spec_priority" --finish-spec > "$T/spec.json" 2> "$T/spec.err"
  check "$?" "0" "--finish-spec --priority $spec_priority: exit 0"
  check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["tip"], d["finish"]["by"], d["origin_has_tip"], d["meta"]["priority"])' "$T/spec.json")" \
    "$TU typed True $spec_priority" "  $spec_priority: stdout is the finish spec JSON, retaining its priority"
  check "$("${QGIT[@]}" rev-parse refs/regatta/queue)" "$spec_before" "  $spec_priority: the queued finish is unchanged"
  check "$([ -f "$T/spec.calls" ] && echo called || echo none)" "none" "  $spec_priority: dispatch never runs, including --claim"
  check "$([ -f "$SPEC_FORCE/s-spec" ] && echo kept || echo spent)" "kept" "  $spec_priority: the caller's force mark is kept"
done
rm -f "$SPEC_FORCE/s-spec"
# built-park-landing (2026-12-10): a hand-over of a build forced onto a login (dispatch's AUTOFINISH_FORCED_LOGIN) names it
# in the spec's rights (`login`) and meta (`account`), so the landing's claim runs there; with none, neither
for forced in claude-a ""; do
  DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-spec AUTOFINISH_FORCED_LOGIN="$forced" \
    AUTOFINISH_DISPATCH="$T/spec-dispatch" FINISH_SPEC_CALLS="$T/spec.calls" \
    "$B/autofinish-run" "$T/wt-u" --by typed --finish-spec > "$T/spec.json" 2> "$T/spec.err"
  check "$?" "0" "--finish-spec with forced login [${forced:-none}]: exit 0"
  check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["finish"].get("login", "-"), d["meta"].get("account", "-"))' "$T/spec.json")" \
    "${forced:--} ${forced:--}" "  the spec's finish.login and meta.account: ${forced:-none}"
done

TS=$(mkbranch s)
fin s "$TS" "$RIGHTS" "${QL2[@]}" > /dev/null
fin s "$TS" '{"by": "typed", "rule": "C", "merge": true, "from": "laptop"}' "${QL2[@]}" > "$T/out"; check "$?" "0" "a person's /finish --merge on a tip the sweep queued: taken"
check "$(python3 "$T/jget.py" result < "$T/out") $(qget repo--s finish | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["by"], d["merge"])')" \
  "replaced typed True" "  the entry carries the person's yes now, never dropped"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-u" --by typed --on here --dry > "$T/out" 2>&1; check "$?" "0" "--on here --dry: says what it would put"
has "$T/out" "pinned here: --on here" "  pinned to this host"
echo "  a ladder pin on a host that cannot claim a finish goes to the fleet (principal tier S4's handed landing, 2026-11-04)"
# Native Darwin here; test_finish_capable exercises Linux readiness with scheduler stand-ins.
# a disarmed Mac (no landing switch: logbook #3427) prefers no host for its handed landing, and says so
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller AUTOFINISH_STATE_DIR="$T/fq-disarmed" \
  "$B/autofinish-run" "$T/wt-u" --by handed --dry > "$T/out" 2>&1; check "$?" "0" "  a handed landing on a disarmed Mac: --dry exit 0"
has "$T/out" "any host with room whose landing switch is on claims it" "  put for an armed host, none preferred"
hasnt "$T/out" "this one first" "  never said as this one first"
mkdir -p "$T/fq-armed"; printf '{"by": "t", "ts": 1}\n' > "$T/fq-armed/landings"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller AUTOFINISH_STATE_DIR="$T/fq-armed" \
  "$B/autofinish-run" "$T/wt-u" --by handed --dry > "$T/out" 2>&1; check "$?" "0" "  a handed landing on a Mac: --dry exit 0"
# landing-pin-waits (logbook #1153, 2026-12-15): a hand-over's verdict rides in its entry, so it goes to the fleet,
# this host first, even where this host claims finishes (14 landings waited pinned to one Mac, the oldest 17 h)
has "$T/out" "not pinned here (a --by handed launch is judged by this host's plans (mode ask holds it)): its verdict rides in the entry" "  not pinned to the Mac that put it"
has "$T/out" "any host with room claims it, this one first" "  put for any host, this one preferred"
hasnt "$T/out" "--pin laptop" "  no --pin in the put"
FRB=0123456789abcdef0123456789abcdef01234567
HANDOVER_FIX_ROUND=$FRB DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-u" --by handed --dry > "$T/out" 2>&1
has "$T/out" "\"fix_round\": \"$FRB\"" "  a fix round's hand-over carries its brief's blob (HANDOVER_FIX_ROUND) in the rights (framework-overhead S11)"
HANDOVER_FIX_ROUND=1 DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-u" --by handed --dry > "$T/out" 2>&1
hasnt "$T/out" "fix_round" "  …a word that is no blob: none"
HANDOVER_FIX_ROUND=$FRB DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-u" --by typed --dry > "$T/out" 2>&1
hasnt "$T/out" "fix_round" "  …a typed launch never does, whatever the env says"
echo "laptop:-finish-queue" > "$(cfg_own wharf-runs/features)"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-u" --by handed --dry > "$T/out" 2>&1; check "$?" "0" "  the same on a disabled Mac: --dry exit 0"
has "$T/out" "not pinned here (a --by handed launch is judged by this host's plans (mode ask holds it)): this host cannot claim a finish" "  said why it is not pinned"
has "$T/out" "any host with room claims it, this one first" "  put for any host, this one preferred"
hasnt "$T/out" "--pin laptop" "  no --pin in the put"
echo "laptop: finish-queue" > "$(cfg_own wharf-runs/features)"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-u" --by handed --dry > "$T/out" 2>&1
has "$T/out" "not pinned here (a --by handed launch" "  with a finish-queue feature line: to the fleet all the same"
hasnt "$T/out" "--pin laptop" "  …no --pin in the put"
echo "laptop:finish-queue,-finish-queue" > "$(cfg_own wharf-runs/features)"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-u" --by handed --on here --dry > "$T/out" 2>&1
has "$T/out" "pinned here: --on here" "  a typed --on here stays pinned even on a disabled host"
rm -f "$(cfg_own wharf-runs/features)"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-u" --by handed --on here --dry > "$T/out" 2>&1
has "$T/out" "pinned here: --on here" "  …and with no feature line too (the caller's word: it waits unclaimed, as before)"
echo "  a ladder hold on a host that cannot claim a finish rides in the rights: held, never a merge"
echo "laptop:-finish-queue" > "$(cfg_own wharf-runs/features)"
mkbranch lh > /dev/null
git -C "$T/repo" checkout -q "$BR-lh"; printf 'a\000b' > "$T/repo/blob.bin"; git -C "$T/repo" add blob.bin
git -C "$T/repo" commit -qm "a binary"; git -C "$T/repo" push -q origin "$BR-lh" 2>/dev/null; git -C "$T/repo" checkout -q main
git -C "$T/repo" worktree add -q "$T/wt-lh" "$BR-lh" 2>/dev/null
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-lh" --by handed --dry > "$T/out" 2>&1; check "$?" "0" "  a held handed landing on a disabled Mac: --dry exit 0"
has "$T/out" "this host cannot claim a finish (no finish-queue), so any host with room takes it, held at a ready PR" "  said as held, not pinned"
has "$T/out" '"hold": true' "  the put's rights hold it"
has "$T/out" '"merge": false' "  the put's rights carry no merge"
has "$T/out" '"launched_by": "claude-code:s-caller"' "  the put's rights retain the launching session"
hasnt "$T/out" "--pin laptop" "  no --pin in the put"
echo "  a home that refuses the write on a -finish-queue host: the queue's own tries (S14), then exit 3 with the put line, never a start here"
echo laptop > "$(cfg_own wharf-runs/host)"
echo "laptop:chrome,-finish-queue" > "$(cfg_own wharf-runs/features)"
cat > "$T/dispatch-qf-or-start" <<EOF
#!/bin/bash
if [ "\$1" = --queue-finish ]; then
  echo put >> "$T/puts"
  exec "$B/dispatch" "\$@"
fi
exec "$T/dispatch-start" "\$@"
EOF
chmod +x "$T/dispatch-qf-or-start"
cat > "$T/queue.git/hooks/pre-receive" <<EOF
#!/bin/sh
echo push >> "$T/pushes"
exit 1
EOF
chmod +x "$T/queue.git/hooks/pre-receive"
: > "$T/pushes"; : > "$T/puts"; rm -f "$T/start.args"
GLH=$(git -C "$T/wt-lh" rev-parse --absolute-git-dir)
TLH=$(git -C "$T/wt-lh" rev-parse HEAD)
RLH_REPO=$(cd "$T/repo" && pwd -P); RLH_WT=$(cd "$T/wt-lh" && pwd -P)
DISPATCH_QUEUE_PUT_PAUSE=0 DISPATCH_MAX_RUNS=5 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller AUTOFINISH_DISPATCH="$T/dispatch-qf-or-start" \
  "$B/autofinish-run" "$T/wt-lh" --priority high > "$T/out" 2>&1; check "$?" "3" "  a home that refuses the write on a -finish-queue host: exit 3"
check "$(wc -l < "$T/puts" | tr -d ' '):$(wc -l < "$T/pushes" | tr -d ' ')" "1:3" "  one put, the queue's own three tries; no second put past its exit 6"
check "$([ -f "$T/start.args" ] && echo started || echo none):$(ls "$GLH/claude/" 2>/dev/null | grep -cE '^(autofinish\.json|owner\.json|autofinish-waiter\.json)$'):$(qget repo--lh state)" \
  "none:0:" "  starts nothing here and writes no state, lock, waiter or queue entry"
has "$T/out" "not queued" "  names the queue's refusal"
has "$T/out" "this host cannot claim a finish (no finish-queue), and the queue did not take it" "  says why, the host fact first"
has "$T/out" "run again: $B/dispatch --queue-finish --repo $RLH_REPO --branch $BR-lh --tip $TLH --finish '{\"by\": \"override\", \"from\": \"laptop\", \"hold\": false, \"launched_by\": \"claude-code:s-caller\", \"merge\": false, \"origin_has_tip\": true, \"rule\": \"C\"}' --priority high --cwd $RLH_WT --prefer laptop" \
  "  and prints the retry put line"
hasnt "$T/out" "starting it here, as before the queue" "  never falls back to start_here"
echo "  a put the queue alone could not take (exit 1) on a -finish-queue host: no second put, exit 3, never a start here"
: > "$T/puts"; rm -f "$T/start.args"
cat > "$T/dispatch-qf-no-home" <<EOF
#!/bin/bash
if [ "\$1" = --queue-finish ]; then echo put >> "$T/puts"; echo "dispatch: --queue-finish: no queue home here"; exit 1; fi
exec "$T/dispatch-start" "\$@"
EOF
chmod +x "$T/dispatch-qf-no-home"
DISPATCH_MAX_RUNS=5 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller AUTOFINISH_DISPATCH="$T/dispatch-qf-no-home" \
  "$B/autofinish-run" "$T/wt-lh" --priority high > "$T/out" 2>&1; check "$?" "3" "  exit 3"
check "$(wc -l < "$T/puts" | tr -d ' '):$([ -f "$T/start.args" ] && echo started || echo none)" "1:none" "  one put, nothing started"
has "$T/out" "no queue home here" "  the queue's word kept"
has "$T/out" "run again: $B/dispatch --queue-finish" "  and the put line"
echo "  a host that does run finishes keeps the fallback"
cat > "$T/queue.git/hooks/pre-receive" <<EOF
#!/bin/sh
echo push >> "$T/pushes"
exit 1
EOF
chmod +x "$T/queue.git/hooks/pre-receive"
: > "$T/pushes"; : > "$T/puts"; rm -f "$T/start.args" "$(cfg_own wharf-runs/features)"
DISPATCH_QUEUE_PUT_PAUSE=0 DISPATCH_MAX_RUNS=5 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller AUTOFINISH_DISPATCH="$T/dispatch-qf-or-start" \
  AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/autofinish-run" "$T/wt-lh" --priority high > "$T/out" 2>&1; check "$?" "0" "  a host that does run finishes keeps today's fallback: exit 0"
check "$(wc -l < "$T/puts" | tr -d ' '):$(wc -l < "$T/pushes" | tr -d ' ')" "1:3" "  one put (the queue's own tries), then fell back"
has "$T/out" "starting it here, as before the queue" "  said as starting here"
check "$([ -f "$T/start.args" ] && echo started || echo none)" "started" "  and started here"
# its detached waiter writes the run's end into $GLH/claude, making the folder again when it is gone: on a loaded runner
# that landed after the delete below, and the next cases read its autofinish.json as their own (2026-12-24, three branches)
check "$(run_ended "$GLH/claude/autofinish.json")" "ended" "  its waiter recorded the end, so nothing of it is written into the folder after the delete"
rm -f "$T/pushes" "$T/puts" "$T/start.args"; rm -rf "$GLH/claude"
cat > "$T/dispatch-qf-moves-origin" <<EOF
#!/bin/bash
if [ "\$1" = --queue-finish ]; then
  p=\$(git -C "$T/origin.git" rev-parse "refs/heads/$BR-lh")
  c=\$(git -C "$T/origin.git" -c user.name=t -c user.email=t@t commit-tree "\$p^{tree}" -p "\$p" -m "moved while put ran")
  git -C "$T/origin.git" update-ref "refs/heads/$BR-lh" "\$c"
  echo "queue home refused write"; exit 6
fi
exec "$T/dispatch-start" "\$@"
EOF
chmod +x "$T/dispatch-qf-moves-origin"
DISPATCH_QUEUE_PUT_PAUSE=0 DISPATCH_MAX_RUNS=5 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller AUTOFINISH_DISPATCH="$T/dispatch-qf-moves-origin" \
  AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/autofinish-run" "$T/wt-lh" --priority high > "$T/out" 2>&1; check "$?" "6" "  fallback after failed put, origin moved meanwhile (finish-stale-tip (e)): exit 6, nothing started"
has "$T/out" "moved on to" "    saying origin moved on"
check "$([ -f "$T/start.args" ] && echo started || echo none):$(ls "$GLH/claude/" 2>/dev/null | grep -c '^autofinish\.json$')" "none:0" "    no start here and no state written"
git -C "$T/origin.git" update-ref "refs/heads/$BR-lh" "$TLH"
cat > "$T/dispatch-qf-moves-origin-slow" <<EOF
#!/bin/bash
if [ "\$1" = --queue-finish ]; then
  p=\$(git -C "$T/origin.git" rev-parse "refs/heads/$BR-lh")
  c=\$(git -C "$T/origin.git" -c user.name=t -c user.email=t@t commit-tree "\$p^{tree}" -p "\$p" -m "moved while slow put ran")
  git -C "$T/origin.git" update-ref "refs/heads/$BR-lh" "\$c"
  sleep 7
  echo "queue home refused write"; exit 6
fi
exec "$T/dispatch-start" "\$@"
EOF
chmod +x "$T/dispatch-qf-moves-origin-slow"
AUTOFINISH_SEND_BUDGET=16 DISPATCH_QUEUE_PUT_PAUSE=0 DISPATCH_MAX_RUNS=5 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  AUTOFINISH_DISPATCH="$T/dispatch-qf-moves-origin-slow" AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/autofinish-run" "$T/wt-lh" --by typed --rule C > "$T/out" 2>&1; check "$?" "6" "  slow failing put leaving < 3 s of check budget still reads origin strictly on fallback: exit 6"
has "$T/out" "origin's $BR-lh" "    origin read ran past STAY_RESERVE and caught the move"
has "$T/out" "$(git -C "$T/origin.git" rev-parse --short=7 "refs/heads/$BR-lh")" "    the refusal names the moved origin tip"
check "$([ -f "$T/start.args" ] && echo started || echo none):$(ls "$GLH/claude/" 2>/dev/null | grep -c '^autofinish\.json$')" "none:0" "    never started on the stale tip"
git -C "$T/origin.git" update-ref "refs/heads/$BR-lh" "$TLH"
rm -f "$T/queue.git/hooks/pre-receive" "$(cfg_own wharf-runs/features)" "$(cfg_own wharf-runs/host)" "$T/pushes" "$T/puts" "$T/start.args"
rm -rf "$GLH/claude"

echo "  claimed on its own host past the handover (OWN_FRESH_S), the panel that typed it holding the lock: its session is no refusal"
python3 - "$GU/claude" <<'PY'
import json, os, sys, time
os.makedirs(sys.argv[1], exist_ok=True)
json.dump({"session": "s-caller", "branch": "x", "seen": int(time.time())}, open(os.path.join(sys.argv[1], "owner.json"), "w"))
PY
python3 "$QB" claim --host buildbox --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null   # the dispatch host it prefers is full: it lets go
python3 "$QB" claim "${QL2[@]}" > /dev/null; JU=$(qget repo--u job)
check "$(qget repo--u state by)" "claimed s-caller" "  claimed here, the entry naming the caller's session"
rm -f "$T/start.args"
AUTOFINISH_OWN_FRESH_S=0 DISPATCH_LABEL="$JU" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/dispatch" "$BR-u" --repo "$T/repo" --finish --from-queue fleet:repo--u > "$T/out" 2>&1; check "$?" "0" "  its job runs"
check "$([ -f "$T/start.args" ] && echo started || echo refused)" "started" "  and starts: the lock is the putting caller's own"
hasnt "$T/out" "lock is held" "  no lock refusal"
check "$(grep -A1 -- '--why-session' "$T/start.args" | tail -1)" s-caller "  a local claim retains its launching session too"
check "$(run_ended "$GU/claude/autofinish.json")" "ended" "  its waiter recorded the end: a run still going would refuse the next start on this tip"

echo "the landing review (2026-11-03): an unreadable put, another tip's finish held by another session"
cat > "$T/dispatch-crash" <<'SH'
#!/bin/sh
printf '%s\n' '{"result": "queued", "qid": "fleet:repo--u"}'
exit 5
SH
chmod +x "$T/dispatch-crash"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller AUTOFINISH_DISPATCH="$T/dispatch-crash" \
  "$B/autofinish-run" "$T/wt-u" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "a put the queue cannot confirm (exit 5): exit 0, never a refusal cold_prompt reads as not started"
has "$T/out" "not confirmed: the queue could not say whether the finish was put (exit 5)" "  saying so, and where to read it"
qreset
# finish-stale-tip (f): a pinned finish claimed on its own host after origin moved past its tip is refused at tip_gate
AUTOFINISH_HOST=laptop DISPATCH_HOST=laptop DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-caller \
  "$B/autofinish-run" "$T/wt-lh" --on here > "$T/out" 2>&1; check "$?" "0" "pinned finish queued at cap 0 (finish-stale-tip (f))"
PLH_MOVED=$(git -C "$T/origin.git" -c user.name=t -c user.email=t@t commit-tree "$TLH^{tree}" -p "$TLH" -m "moved while queued")
git -C "$T/origin.git" update-ref "refs/heads/$BR-lh" "$PLH_MOVED"
python3 "$QB" claim "${QL2[@]}" > /dev/null; JLH=$(qget repo--lh job)
rm -f "$T/start.args"
AUTOFINISH_HOST=laptop DISPATCH_HOST=laptop AUTOFINISH_OWN_FRESH_S=0 DISPATCH_LABEL="$JLH" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/dispatch" "$BR-lh" --repo "$T/repo" --finish --from-queue fleet:repo--lh > "$T/out" 2>&1; check "$?" "0" "  pinned claim job runs"
has "$T/out" "moved on to ${PLH_MOVED:0:7}, past the tip ${TLH:0:7}" "  tip_gate catches origin's move on the pinned local worktree"
check "$([ -f "$T/start.args" ] && echo started || echo none) $(qget repo--lh state outcome)" "none ended failed" "  failed, nothing started"
git -C "$T/origin.git" update-ref "refs/heads/$BR-lh" "$TLH"
qreset; rm -rf "$GLH/claude"
TX=$(mkbranch x); git -C "$T/repo" checkout -q "$BR-x"; echo more > "$T/repo/f-x2"; git -C "$T/repo" add f-x2
git -C "$T/repo" commit -qm "more x"; TX2=$(git -C "$T/repo" rev-parse HEAD); git -C "$T/repo" checkout -q main
fin x "$TX" "$RIGHTS_B" --by s-held --host buildbox --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
fin x "$TX2" "$RIGHTS" --by s-other --host laptop --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > "$T/out"
check "$? $(python3 "$T/jget.py" result < "$T/out")" "3 busy queued by session s-held" \
  "a finish of another tip over one another live session queued: a plain busy, never '(a finish)' (in hand), so the caller is refused"
check "$(qget repo--x tip)" "$TX" "  the held entry kept"

echo "round 2: the words, the end line, a death on an ended entry, a live build, the unattended mark"
check "$(python3 - "$B" <<'PY'
import importlib.util, sys
from importlib.machinery import SourceFileLoader
def load(n, f):
    ld = SourceFileLoader(n, f); m = importlib.util.module_from_spec(importlib.util.spec_from_loader(n, ld)); ld.exec_module(m); return m
a = load("afr", sys.argv[1] + "/autofinish-run"); q = load("dq", sys.argv[1] + "/dispatch-queue")
print(tuple(a.BY_WORDS) == tuple(q.FINISH_BY), set(a.PERSON_BY) == set(q.FINISH_PERSON), tuple(a.ROADS) == tuple(q.FINISH_ROADS),
      a.BY_ACTOR == q.FINISH_ACTOR and set(a.BY_ACTOR) == set(a.BY_WORDS) and a.ACTORS == q.ACTORS and a.ACTOR_ENV == q.ACTOR_ENV)
PY
)" "True True True True" "dispatch-queue's FINISH_BY, FINISH_PERSON, FINISH_ROADS and FINISH_ACTOR are autofinish-run's own words"
qreset
TW=$(mkbranch w)
fin w "$TW" "$RIGHTS" "${QL2[@]}" > /dev/null; python3 "$QB" claim "${QB2[@]}" > /dev/null
python3 "$QB" started fleet:repo--w --label "$(qget repo--w job)" --session s-w "${QB2[@]}" > /dev/null
python3 "$QB" ended --repo "$T/repo" --branch "$BR-w" --session s-w "${QB2[@]}" > /dev/null
python3 "$QB" finished fleet:repo--w --session s-w --outcome died --line "2026-11-02T18:00:00-08:00 died $BR-w ${TW:0:7} the run's last line" "${QB2[@]}" > /dev/null
check "$(qget repo--w state outcome died_n)" "ended died 1" "a death written on an entry its end word ended first: counted too"
AF="$(cd "$T/repo" && git rev-parse --absolute-git-dir)/claude/autofinished"
python3 "$QB" sweep "${QL2[@]}" > /dev/null 2>&1; python3 "$QB" sweep "${QL2[@]}" > /dev/null 2>&1
check "$(grep -c "died $BR-w ${TW:0:7}" "$AF" 2>/dev/null)" "1" "the putting host's sweep writes the end of its finish run elsewhere into its autofinished, once"
python3 "$QB" sweep "${QB2[@]}" > /dev/null 2>&1
check "$(grep -c "died $BR-w" "$AF" 2>/dev/null)" "1" "  the host that ran it writes nothing more (its own record() wrote its file)"
TL2=$(mkbranch lb)
python3 "$QB" enqueue --repo "$T/repo" --branch "$BR-lb" "${QL2[@]}" > /dev/null; python3 "$QB" claim "${QL2[@]}" > /dev/null
fin lb "$TL2" "$RIGHTS" "${QL2[@]}" > "$T/out"; check "$?" "3" "a finish put while a build step of the branch is claimed: busy"
check "$(python3 "$T/jget.py" result < "$T/out")" "busy claimed on laptop: a build step of the branch" "  saying why (never 'claimed here' over nothing queued)"
AUTOFINISH_CALLER_UNATTENDED=1 python3 "$QB" raise --repo "$T/repo" --branch "$BR-w" --priority high "${QL2[@]}" > /dev/null 2>&1; check "$?" "3" \
  "raise: no finish of a tombstoned branch queued (3)"
cat > "$T/unatt.py" <<'PY'
import importlib.util, json, os, sys
from importlib.machinery import SourceFileLoader
ld = SourceFileLoader("afr2", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("afr2", ld)); ld.exec_module(m)
os.environ["DISPATCH_LABEL"] = "lbl"; os.environ.pop("AUTOFINISH_CALLER_UNATTENDED", None)
entry = {"branch": "claude/laptop/2026-11-02-x", "tip": "a" * 40, "unattended": True, "by": "", "put_at": 0,
         "finish": {"by": "override", "rule": "C", "from": m.self_host()}}
m.queue_word = lambda *a: (0, json.dumps(entry), "") if a[0] == "mine" else (0, "", "")
m.queued_worktree = lambda *a, **k: ("/tmp", 0, None)
m.Tree = lambda p: (_ for _ in ()).throw(RuntimeError("no tree"))
seen = {}
def run_main(args):
    seen["env"] = os.environ.get("AUTOFINISH_CALLER_UNATTENDED"); seen["by"] = args.by; return 0
m.run_main = run_main
m.load_bin = lambda name: type("br", (), {"nameless_landing": staticmethod(lambda *a: (None, None, False, None))})   # no such tip here
m.queued_main(["fleet:x", "--repo", "/tmp", "--branch", "claude/laptop/2026-11-02-x"])
print(seen.get("env"), seen.get("by"), m.unattended_caller())
PY
check "$(python3 "$T/unatt.py" "$B/autofinish-run" 2>/dev/null | tail -1)" "1 override True" \
  "an unattended put's claim is an unattended caller too: landing() never reads its --by override as a person"

# the finish review (2026-11-02): an entry pinned to this host, claimed past the put's handover (a full host), takes
# its worktree as it is when clean at the tip: the pin is often for commits origin lacks, which a fetch would fail for good
TP=$(mkbranch pn)
git -C "$T/repo" worktree add -q "$T/wt-pn" "$BR-pn" 2>/dev/null
git -C "$T/wt-pn" commit -q --allow-empty -m "not pushed"; TP2=$(git -C "$T/wt-pn" rev-parse HEAD)
cat > "$T/pinned.py" <<'PY'
import importlib.util, json, os, sys
from importlib.machinery import SourceFileLoader
sys.dont_write_bytecode = True
ld = SourceFileLoader("afr3", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("afr3", ld)); ld.exec_module(m)
repo, br, tip, wt = sys.argv[2:6]
os.environ["DISPATCH_LABEL"] = "lbl"
entry = {"branch": br, "tip": tip, "by": "", "put_at": 0, "host": m.self_host(), "finish": {"by": "sweep", "rule": "A", "from": m.self_host()}}
m.queue_word = lambda *a: (0, json.dumps(entry), "") if a[0] == "mine" else (0, "", "")
real, seen = m.queued_worktree, {}
def qw(*a, **k):
    seen.update(k); return None, 4, "stub"
m.queued_worktree = qw
m.queued_main(["fleet:x", "--repo", repo, "--branch", br])
out = [seen.get("own"), seen.get("pinned")]
out.append(real(repo, br, tip, pinned=True)[1])          # clean at the tip: taken (0), origin never asked
out.append(real(repo, br, tip)[1])                       # not pinned, not own: origin lacks the tip (5)
open(os.path.join(wt, "dirt"), "w").write("x")
out.append(real(repo, br, tip, pinned=True)[1])          # pinned but dirty: never as it is, handed back (3), never origin's 5 (the landing review)
print(" ".join(str(x) for x in out))
PY
check "$(python3 "$T/pinned.py" "$B/autofinish-run" "$T/repo" "$BR-pn" "$TP2" "$T/wt-pn" 2>/dev/null | tail -1)" "False True 0 5 3" \
  "a pinned finish claimed late on its own host: its clean worktree at the tip, never origin's refusal; a dirty one is handed back (3), never failed for good"
rm -f "$T/wt-pn/dirt"

echo "round 3: an old host never claims a finish; the putting worktree learns the end"
qreset
TK=$(mkbranch mk)
git -C "$T/repo" worktree add -q "$T/wt-mk" "$BR-mk" 2>/dev/null
GK=$(git -C "$T/wt-mk" rev-parse --absolute-git-dir); mkdir -p "$GK/claude"; echo '{"by": "sam", "now": true}' > "$GK/claude/autofinish"
fin mk "$TK" "$RIGHTS" "${QL2[@]}" > /dev/null
check "$(qget repo--mk needs)" '["finish-queue"]' "a finish needs finish-queue: every host on this code meets it, one on older code never claims it as a build"
python3 "$QB" claim "${QB2[@]}" > /dev/null
check "$(claimed_by mk)" "claimed buildbox" "  this code's hosts claim it, no feature line asked"
python3 "$QB" started fleet:repo--mk --label "$(qget repo--mk job)" --session s-mk "${QB2[@]}" > /dev/null
python3 "$QB" ended --repo "$T/repo" --branch "$BR-mk" --session s-mk "${QB2[@]}" > /dev/null
python3 "$QB" finished fleet:repo--mk --session s-mk --outcome stopped --gate no-landing \
  --line "2026-11-02T20:00:00-08:00 stopped $BR-mk no-landing API Error: Connection error." "${QB2[@]}" > /dev/null
python3 "$QB" sweep "${QL2[@]}" > /dev/null 2>&1
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["tip"] == sys.argv[2], d["outcome"], d["gate"], d["host"], d["ended"])' "$GK/claude/autofinish.json" "$TK")" \
  "True stopped no-landing buildbox 2026-11-02T20:00:00-08:00" "the putting worktree's state ends on that tip, where it ran (a chain relaunch's prev, the sweep's same-tip stop)"
check "$([ -f "$GK/claude/autofinish" ] && echo kept || echo spent)" "spent" "  and the /autofinish marker is spent: a yes for one run, never the next tip's"

# An unprepared non-Mac host is still refused (test_finish_capable covers readiness), judging only
# itself; and two hosts' stamps are compared as instants, never as strings
cat > "$T/builtin.py" <<'PY2'
import importlib.machinery, sys
sys.dont_write_bytecode = True   # no __pycache__ beside the tool (AGENTS.md: a tree scan meets CI's bytecode)
m = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
# The readiness probe has its own suite with scheduler stand-ins; this case tests
# the OS/peer rule without ever asking the machine's scheduler or word list.
m.capability = lambda common: {"reason": "fixture host is not prepared"}
m.sys.platform = "darwin"   # the Mac half on any host: the suite runs on Linux too (mac-share-speed)
r = [m.builtin_met("finish-queue", "laptop"), m.builtin_met("finish-queue", "buildbox")]
m.sys.platform = "linux"
r += [m.builtin_met("finish-queue", "laptop"), m.builtin_met("finish-queue", "buildbox"), m.builtin_met("other", "buildbox")]
r += [m.iso_before("2026-11-02T20:00:00-08:00", "2026-11-03T03:00:00+00:00"), m.iso_before("2026-11-03T03:30:00+00:00", "2026-11-02T20:00:00-08:00")]
print(" ".join(str(x) for x in r))
PY2
check "$(python3 "$T/builtin.py" "$QB" 2>&1 | tail -1)" "True True False True False False True" \
  "finish-queue: met on a Mac, not on an unprepared Linux host (peers judge themselves); stamps read as instants"

echo "the lander (stuck-ships S1): a --by lander finish names its road, is pinned to its host, its caps that host's lander.json"
qreset
export AUTOFINISH_STATE_DIR="$T/af-state"   # this host's lander.json (the lander's one store)
LR='{"by": "lander", "rule": "C", "road": "login", "from": "laptop"}'
TN=$(mkbranch n)
for bad in '{"by": "lander", "rule": "C", "from": "laptop"}' '{"by": "lander", "rule": "C", "road": "bogus", "from": "laptop"}' \
           '{"by": "sweep", "rule": "C", "road": "login", "from": "laptop"}' '{"by": "sweep", "rule": "C", "land_by": "dnd", "from": "laptop"}' \
           '{"by": "lander", "rule": "C", "road": "login", "land_by": "typed", "from": "laptop"}'; do
  fin n "$TN" "$bad" "${QL2[@]}" > /dev/null 2>&1; check "$?" "2" "refused, never queued: $bad"
done
# the stop: a finish of this tip run here, ended at a login failure — its tombstone holds the tip for every other word
fin n "$TN" "$RIGHTS" "${QL2[@]}" > /dev/null; python3 "$QB" claim "${QL2[@]}" > /dev/null
python3 "$QB" started fleet:repo--n --label "$(qget repo--n job)" --session s-n "${QL2[@]}" > /dev/null
python3 "$QB" ended --repo "$T/repo" --branch "$BR-n" --session s-n "${QL2[@]}" > /dev/null
python3 "$QB" finished fleet:repo--n --session s-n --outcome stopped --gate no-landing "${QL2[@]}" > /dev/null
fin n "$TN" "$RIGHTS" "${QL2[@]}" > /dev/null; check "$?" "3" "a stop's tombstone: the sweep's put of that tip refused"
git -C "$T/repo" worktree add -q "$T/wt-n" "$BR-n" 2>/dev/null
GN=$(git -C "$T/wt-n" rev-parse --absolute-git-dir); GC=$(git -C "$T/wt-n" rev-parse --path-format=absolute --git-common-dir)
mkdir -p "$GN/claude" "$GC/claude"
cat > "$T/stop.py" <<'PY'
import json, sys
st, af, tip, br = sys.argv[1:5]
ended = "2026-11-03T21:00:00-08:00"
json.dump({"started": "2026-11-03T20:40:00-08:00", "session": "s-n", "tip": tip, "by": "sweep", "rule": "C",
           "window": "finish · n", "account": "acct-pro", "ended": ended, "outcome": "stopped", "pr": None,
           "gate": "no-landing", "queue": "fleet:repo--n"}, open(st, "w"))
open(af, "a").write("%s stopped %s no-landing Not logged in · Please run /login\n" % (ended, br))
PY
python3 "$T/stop.py" "$GN/claude/autofinish.json" "$GC/claude/autofinished" "$TN" "$BR-n"
cat > "$T/spend.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr_spend", sys.argv[1]).load_module()
t = m.Tree(sys.argv[2])
key = m.lander_key(t.primary, t.branch)
if sys.argv[3] == "show":
    e = m.lander_read().get(key) or {}
    print(*[x for x in (e.get("relaunches", {}).get("login", 0), e.get("stop_for")) if x is not None], m.lander_path())
else:
    m.lander_update(key, lambda e: m.road_add(e, "login", int(sys.argv[3])))
PY
python3 "$T/spend.py" "$B/autofinish-run" "$T/wt-n" 1
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true \
  "$B/autofinish-run" "$T/wt-n" --by lander --road login > "$T/out" 2>&1; check "$?" "9" "the login road spent in this host's lander.json: STUCK_RC, before any put"
has "$T/out" "the login road is spent" "  saying so"
check "$(qget repo--n state outcome)" "ended stopped" "  nothing queued: the tombstone stands"
python3 "$T/spend.py" "$B/autofinish-run" "$T/wt-n" -1
AUTOFINISH_PLATFORM=linux AUTOFINISH_END_WARM=true \
  "$B/autofinish-run" "$T/wt-n" --by lander --road login --dry > "$T/out" 2>&1
check "$?" "0" "a lander put from a host with no finish-queue feature: its road still judged here"
has "$T/out" "pinned here: a --by lander start is this host's road, its caps in this host's lander.json" \
  "  its local cap store keeps it pinned even when this host cannot claim a finish"
has "$T/out" "--pin laptop" "  the put never sends a lander's caps to another host"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true \
  "$B/autofinish-run" "$T/wt-n" --by lander --road login > "$T/out" 2>&1; check "$?" "0" "the road open in this host's store: the lander's put, exit 0"
has "$T/out" "queued: fleet:repo--n (a finish of ${TN:0:7})" "  queued past the stop's tombstone of its own tip"
has "$T/out" "pinned here (a --by lander start is this host's road, its caps in this host's lander.json)" "  pinned here, as a hand-over is"
check "$(qget repo--n kind state host tip)" "finish queued laptop $TN" "  one fleet entry, pinned to the putting host"
check "$(qget repo--n finish)" '{"by": "lander", "from": "laptop", "hold": false, "merge": false, "origin_has_tip": true, "road": "login", "rule": "C"}' \
  "  its rights: by lander, the road, no merge"
check "$(python3 "$T/spend.py" "$B/autofinish-run" "$T/wt-n" show | cut -d' ' -f1)" "0" "  the put spends nothing: the claim's start does"
python3 "$QB" claim "${QB2[@]}" > /dev/null
check "$(claimed_by n)" "queued None" "another host with room never claims it"
python3 "$QB" claim "${QL2[@]}" > /dev/null
check "$(claimed_by n)" "claimed laptop" "its own host claims it"
JN=$(qget repo--n job); rm -f "$T/start.args"
DISPATCH_LABEL="$JN" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/dispatch" "$BR-n" --repo "$T/repo" --finish --from-queue fleet:repo--n > "$T/out" 2>&1; check "$?" "0" "the claim's job starts it"
has "$T/start.args" "/finish $BR-n --unattended" "  a plain unattended /finish"
hasnt "$T/start.args" "--merge" "  never a merge"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("by"), d.get("road"), d.get("queue"))' "$GN/claude/autofinish.json")" \
  "lander login fleet:repo--n" "  recorded by lander, its road and its entry"
# the stand-in start never replies, so its waiter records it never-started and gives the road back (S1's refund): the
# spend and the refund are this host's store's, which names the claimed session as the one its kept stop is for
SN=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["session"])' "$GN/claude/autofinish.json")
# (the refund comes after the recorded end, so the spend itself is what is waited for)
for _ in $(seq 1 300); do
  SPN=$(python3 "$T/spend.py" "$B/autofinish-run" "$T/wt-n" show); case "$SPN" in "0 "*) break;; esac; sleep 0.2
done
check "$SPN" "0 $SN $AUTOFINISH_STATE_DIR/lander.json" \
  "  the road spent at the claimed start in this host's lander.json (its stop kept for that session), given back there"
has "$HL/Logs/claude-weekly/autofinish-$(date +%Y-%m-%d).log" "by=lander via=sweep road=login stopped_on=acct-pro" "  its start line names the road and the stop's login"
# a lander put on a stop that ran on another host, or on a cancel: refused by the queue (one host roads a stop)
TN2=$(mkbranch n2)
fin n2 "$TN2" "$RIGHTS_B" "${QB2[@]}" > /dev/null; python3 "$QB" claim "${QB2[@]}" > /dev/null
python3 "$QB" started fleet:repo--n2 --label "$(qget repo--n2 job)" --session s-n2 "${QB2[@]}" > /dev/null
python3 "$QB" ended --repo "$T/repo" --branch "$BR-n2" --session s-n2 "${QB2[@]}" > /dev/null
python3 "$QB" finished fleet:repo--n2 --session s-n2 --outcome stopped --gate no-landing "${QB2[@]}" > /dev/null
fin n2 "$TN2" "$LR" "${QL2[@]}" > "$T/out"; check "$?" "3" "a lander put on a stop that ran on another host: refused"
check "$(python3 "$T/jget.py" result < "$T/out")" "ran ${TN2:0:7} on buildbox: stopped no-landing" "  naming where it ran"
TN3=$(mkbranch n3)
fin n3 "$TN3" "$RIGHTS" "${QL2[@]}" > /dev/null; python3 "$QB" cancel --repo "$T/repo" --branch "$BR-n3" "${QL2[@]}" > /dev/null
fin n3 "$TN3" "$LR" "${QL2[@]}" > /dev/null; check "$?" "3" "  and on a cancel: a cancel holds the tip for a person"
unset AUTOFINISH_STATE_DIR

echo "the migration: the Mac-local landing queue moved into the fleet"
qreset
TL=$(mkbranch l)
git -C "$T/repo" worktree add -q "$T/wt-l" "$BR-l" 2>/dev/null
GL=$(git -C "$T/wt-l" rev-parse --absolute-git-dir)
mkdir -p "$GL/claude" "$HL/Caches/run-seed/queue-local/_land"
python3 - "$GL/claude" "$TL" "$HL/Caches/run-seed/queue-local/_land" "$BR" "$(cd "$T/repo" && pwd -P)" <<'PY'
import json, os, sys
d, tip, land, br, repo = sys.argv[1:6]
json.dump({"started": "2026-11-02T10:00:00-08:00", "session": "s-old", "tip": tip, "by": "typed", "rule": "C", "merge": True,
           "ended": "2026-11-02T10:05:00-08:00", "outcome": "never-started", "gate": "refused"}, open(os.path.join(d, "autofinish" + ".json"), "w"))
gone = {"id": "x1", "key": "repo--l", "repo": repo, "branch": br + "-l", "kind": "landing", "priority": "high", "state": "queued",
        "host": "laptop", "queued_at": 1, "waiter_pid": 999999, "waiter_start": "Sat Oct 31 12:00:00 2026"}
live = dict(gone, id="x2", key="repo--k", branch=br + "-k", waiter_pid=os.getppid(), waiter_start=None)
json.dump(gone, open(os.path.join(land, "repo--l.json"), "w"))
json.dump(live, open(os.path.join(land, "repo--k.json"), "w"))
PY
python3 "$QB" sweep "${QL2[@]}" > "$T/out" 2>&1
has "$T/out" "moved repo--l from this host's landing queue: queued" "the sweep moves each old landing into the fleet"
check "$(qget repo--l kind host priority tip)" "finish laptop high $TL" "  a fleet finish, pinned here (its worktree is), its rank and tip kept"
check "$(qget repo--l finish)" '{"by": "typed", "from": "", "hold": false, "merge": true, "rule": "C"}' "  its rights from its state here: the typed yes to merge"
check "$(ls "$HL/Caches/run-seed/queue-local/_land" 2>/dev/null)" "" "  one whose dispatch still waits is moved too: its file gone, its next land-wait poll fails it"
python3 "$QB" list --json "${QL2[@]}" > "$T/out"
hasnt "$T/out" "local=_land" "  and the old folder is no store any reader lists"
TM2=$(mkbranch lm)
git -C "$T/repo" worktree add -q "$T/wt-lm" "$BR-lm" 2>/dev/null
GM=$(git -C "$T/wt-lm" rev-parse --absolute-git-dir)
mkdir -p "$GM/claude" "$HL/Caches/run-seed/queue-local/_land"
cat > "$T/land_lander.py" <<'PY'
import json, os, sys
d, tip, land, br, repo = sys.argv[1:6]
json.dump({"started": "2026-11-02T11:00:00-08:00", "session": "s-lm", "tip": tip, "by": "lander", "rule": "C",
           "road": "refinish", "land_by": "dnd", "ended": None, "outcome": None, "gate": None},
          open(os.path.join(d, "autofinish" + ".json"), "w"))
json.dump({"id": "x3", "key": "repo--lm", "repo": repo, "branch": br + "-lm", "kind": "landing", "priority": "normal",
           "state": "queued", "host": "laptop", "queued_at": 1, "waiter_pid": 999999, "waiter_start": "Sat Oct 31 12:00:00 2026"},
          open(os.path.join(land, "repo--lm.json"), "w"))
PY
python3 "$T/land_lander.py" "$GM/claude" "$TM2" "$HL/Caches/run-seed/queue-local/_land" "$BR" "$(cd "$T/repo" && pwd -P)"
python3 "$QB" sweep "${QL2[@]}" > "$T/out" 2>&1
has "$T/out" "moved repo--lm from this host's landing queue: queued" "a queued lander start in the old landing queue: moved too"
check "$(qget repo--lm finish)" '{"by": "lander", "from": "", "hold": false, "land_by": "dnd", "merge": false, "road": "refinish", "rule": "C"}' \
  "  carrying its road and its mode flag (stuck-ships S1), pinned here as every moved landing"
# relaunch-forced-pin (2026-12-15): the drain's rebuilt finish of a landing that ran on its owner's force (its state's
# `forced`) runs there too, vouched; one whose login is no longer set up here (its pinned host) is not moved, said
for lg in acct-here acct-gone; do
  TF=$(mkbranch "ld-$lg")
  git -C "$T/repo" worktree add -q "$T/wt-ld-$lg" "$BR-ld-$lg" 2>/dev/null
  GF=$(git -C "$T/wt-ld-$lg" rev-parse --absolute-git-dir)
  mkdir -p "$GF/claude" "$HL/Caches/run-seed/queue-local/_land"
  python3 - "$GF/claude" "$TF" "$HL/Caches/run-seed/queue-local/_land" "$BR-ld-$lg" "$(cd "$T/repo" && pwd -P)" "$lg" <<'PY'
import json, os, sys
d, tip, land, br, repo, lg = sys.argv[1:7]
json.dump({"started": "2026-11-02T12:00:00-08:00", "session": "s-ld", "tip": tip, "by": "chain", "rule": "C", "forced": lg,
           "ended": None, "outcome": None, "gate": None}, open(os.path.join(d, "autofinish" + ".json"), "w"))
json.dump({"id": "x-" + lg, "key": "repo--ld-" + lg, "repo": repo, "branch": br, "kind": "landing", "priority": "normal",
           "state": "queued", "host": "laptop", "queued_at": 1, "waiter_pid": 999999, "waiter_start": "Sat Oct 31 12:00:00 2026"},
          open(os.path.join(land, "repo--ld-" + lg + ".json"), "w"))
PY
done
DISPATCH_ACCOUNT="$T/account-forced" python3 "$QB" sweep "${QL2[@]}" > "$T/out" 2>&1
has "$T/out" "moved repo--ld-acct-here from this host's landing queue: queued" "a drained landing its owner forced onto a login: moved"
check "$(qget repo--ld-acct-here account force_attended)" "acct-here True" "  its rebuilt finish on that login, vouched"
check "$(qget repo--ld-acct-here finish | python3 -c 'import json,sys; print(json.load(sys.stdin).get("login"))')" "acct-here" \
  "  its rights carrying the login (finish.login), as the landing's claim reads it"
has "$T/out" "login acct-gone is unavailable here" "a drained forced landing whose login is not set up here: not moved, said"
check "$(qget repo--ld-acct-gone state)" "" "  never queued"

echo "finish ceiling: direct picks, cached retries and dispatch auto/bound starts"
qreset
echo off > "$(cfg_own wharf-runs/queue-repo)"
export ACCOUNTS_FILE="$T/finish-accounts.json" ACCOUNT_CLAUDE=false ACCOUNT_LOGINS="$T/finish-logins.json"
printf 'acct-queue:97\n' > "$(cfg_own lighthouse/week-max-finish)"
cat > "$T/finish-picks.py" <<'PY'
import subprocess, sys, types
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("finish_ceiling", sys.argv[1]).load_module()
t = types.SimpleNamespace(primary=sys.argv[2], branch="claude/laptop/2026-11-02-pick")
print(m.account_pick(t, cached=True)[2])
run, calls = m.common.run_group, []
def timed_out_once(cmd, timeout, **kwargs):
    result = run(cmd, timeout, **kwargs)
    calls.append("finish ceiling" in result.stdout)
    if len(calls) == 1:
        raise subprocess.TimeoutExpired(cmd, timeout)
    return result
m.common.run_group = timed_out_once
print(m.account_pick(t)[2])
print(calls)
PY
python3 "$T/finish-picks.py" "$B/autofinish-run" "$T/repo" > "$T/out" 2>&1
check "$?" 0 "the direct account pick accepts a finish past its build ceiling"
has "$T/out" "week 92% < 97% (finish ceiling)" "the direct pick names the finish ceiling"
has "$T/out" "[True, True]" "the timed-out attempt and cached retry each receive a fresh receipt"
cat > "$T/finish-dispatch.py" <<'PY'
import subprocess, sys
sys.path.insert(0, sys.argv[1])
import common
with common.finish_pick_env(target="dispatch") as (env, fds):
    result = subprocess.run(sys.argv[2:], env=env, pass_fds=fds)
sys.exit(result.returncode)
PY
cat > "$T/claude-headless" <<EOF
#!/bin/sh
env > "$T/finish-env"
echo ok
EOF
chmod +x "$T/claude-headless"
export DISPATCH_CLAUDE="$T/claude-headless"
for purpose_pick in auto bound; do
  DISPATCH_HOST=buildbox DISPATCH_LOG="$T/finish-$purpose_pick.log" \
    python3 "$T/finish-dispatch.py" "$B/../../regatta/hooks" "$B/dispatch" --start go "$T/repo" finish-test --headless --account "$purpose_pick" > "$T/out" 2>&1
  check "$?" 0 "a receipt-bearing $purpose_pick finish start runs past the build ceiling"
  has "$T/finish-$purpose_pick.log" "week 92% < 97% (finish ceiling)" "the $purpose_pick pick receives the finish marker"
  hasnt "$T/finish-env" "REGATTA_FINISH_PICK_FD=" "the session inherits no receipt from its $purpose_pick start"
done
REGATTA_FINISH_PICK_FD=finish DISPATCH_HOST=buildbox DISPATCH_LOG="$T/finish-fake.log" \
  "$B/dispatch" --start go "$T/repo" finish-test --headless --account auto > "$T/out" 2>&1
check "$?" 1 "a build start naming the marker by hand is refused at its build ceiling"
has "$T/finish-fake.log" "week 92% ≥ 90% (week ceiling)" "its refusal names the normal ceiling"

echo "finish ceiling: the sweep and completed-build preflights"
cat > "$T/finish-preflight.py" <<'PY'
import contextlib, io, json, os, sys
from pathlib import Path
from importlib.machinery import SourceFileLoader

sys.dont_write_bytecode = True
bin, repo, scratch = map(Path, sys.argv[1:4])
sys.path.insert(0, str(bin))  # dispatch's snippet inserts this sibling-module path itself
registry = json.loads(Path(os.environ["ACCOUNTS_FILE"]).read_text())
registry["accounts"][0]["primary"] = False  # the primary's separate pace gate is not this login's rule
registry["accounts"][0]["rules"]["overdraw"] = False  # a lifted build reads tight, and this asks of the ceiling alone
accounts = scratch / "preflight-accounts.json"
accounts.write_text(json.dumps(registry))
os.environ["ACCOUNTS_FILE"] = str(accounts)
m = SourceFileLoader("preflight", str(bin / "autofinish")).load_module()
for fresh in (False, True):
    # Cached build and finish verdicts must stay distinct in both orders.
    for finish in ((False, True) if not fresh else (True, False)):
        kind, detail = m.week_tight(repo, fresh=fresh, finish=finish)
        print("fresh=%s finish=%s: %s" % (fresh, finish, kind or "allowed"))
        if finish:
            print(detail)

# Run the actual dispatch handover preflight with an ended build's reply, without launching anything.
common = m.common
common.autofinish_landings = lambda: True
common.autofinish_armed = lambda: True
state = scratch / "preflight-state.json"
state.write_text(json.dumps({"session": "preflight", "mode": "headless"}))
transcripts = Path.home() / ".claude/projects/preflight"
transcripts.mkdir(parents=True, exist_ok=True)
(transcripts / "preflight.jsonl").write_text(json.dumps({"type": "assistant", "message": {
    "model": "opus", "content": [{"type": "text", "text": common.HANDOVER_LINE}]}}, separators=(",", ":")) + "\n")
source = (bin / "dispatch").read_text()
gate = source.split('python3 -I -B - "$state" "$here" "$branch" "$repo" "$core" "$m"', 1)[1]
gate = gate.split("\n", 1)[1].split("\nPY\n", 1)[0]
for by in ("handed", "yolo"):
    # dispatch passes the worktree and keel's path after --by: the handed judge reads the build's facts there
    sys.argv = ["preflight", str(state), str(bin.parent), "branch", str(repo), str(Path(common.__file__).parent), by,
                str(repo), ""]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            exec(compile(gate, "dispatch-preflight", "exec"), {})
        except SystemExit:
            pass
    print("%s: %s" % (by, out.getvalue().strip() or "allowed"))

# modules/helm/bin/stalls_tick.py preflights landing retries through the same week reader.
tick = SourceFileLoader("preflight_tick", str(bin.parent.parent / "helm/bin/stalls_tick.py")).load_module()
tick._AF = m
tick.run_cap = lambda s: None
for action in ("relaunch", "retry"):
    stall = {"action": action, "key": ["preflight", action], "worktree": str(repo), "depth": 1,
             "host": tick.helmlib.host(), "dispatch": {"repo": str(repo)}}
    memory = tick.Memory([dict(stall, action="seen", t=1)])
    print("tick %s: %s" % (action, tick.decide(stall, memory, 10000, "armed")["action"]))
PY
python3 "$T/finish-preflight.py" "$B" "$T/repo" "$T" > "$T/out" 2>&1
check "$?" 0 "the actual preflights read a login at 92%, build ceiling 90%, finish ceiling 97%"
for fresh in False True; do
  has "$T/out" "fresh=$fresh finish=False: none" "the build preflight (fresh=$fresh) keeps the normal ceiling"
  has "$T/out" "fresh=$fresh finish=True: allowed" "the landing preflight (fresh=$fresh) uses its own verdict"
done
has "$T/out" "week 92% < 97% (finish ceiling)" "the preflight verdict names the finish ceiling"
has "$T/out" "handed: allowed" "a completed handover reaches the finish launcher"
has "$T/out" "yolo: allowed" "a completed yolo build reaches the finish launcher too"
has "$T/out" "tick relaunch: go" "Helm's landing retry reaches the finish launcher"
has "$T/out" "tick retry: refused" "Helm's build retry keeps the normal ceiling"

echo "queue-entry-vanish: every departure is audited by the store, including the sweep and outbox replay"
qreset
# The finish ceiling case above turned the queue home off; this case needs it on.
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
export ACCOUNTS_FILE="$T/no-accounts.json"; unset ACCOUNT_CLAUDE DISPATCH_CLAUDE
cat > "$T/departures.py" <<'PY'
import argparse, importlib.machinery, json, sys, types
sys.dont_write_bytecode = True
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
url, repo = sys.argv[2:4]
ctx = argparse.Namespace(host=None, cap=0, launchctl=sys.argv[4], prefix="org.example.claude", jobbin="unused", rch="", event_at=None)
q.kick_hold = lambda *a: None
q.drain_land = lambda *a: []
q.kl = lambda: types.SimpleNamespace(watchdog=lambda *a: None)
q.claim = lambda *a: []
q.poll_tend = q.words_tend = lambda *a, **k: None
q.eligibility = lambda *a, **k: None
q.tomb_line = lambda *a: None
q.tomb_spent = lambda *a: True
q.rec_alive = lambda *a: False
log = q.logdir() / "queue.jsonl"

def events():
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

def entry(key, **fields):
    return dict(dict(id=key, key=key, branch="claude/laptop/2026-11-05-" + key.split("--")[-1],
                     repo=q.repo_word(repo), topic=key.split("--")[-1], state="queued", queued_at=q.now(),
                     priority="high", session="", host="buildbox", pin_kind="typed", needs=["chrome"],
                     args=["--needs", "chrome"], env={}), **fields)

def put(store, e):
    return store.do([dict(op="put", key=e["key"], entry=e)], "test put", defer=False)[0]

def audited(store, key, action, why):
    rows = [e for e in events() if e.get("key") == store.name + ":" + key and e.get("event") == action]
    assert rows and why in rows[-1]["why"], (action, key, rows)
    assert any(e.get("event") == "removal-prepared" and e.get("key") == rows[-1]["key"]
               and e.get("id") == rows[-1]["id"] and e.get("commit") == rows[-1]["commit"] for e in events())

for store in (q.Fleet(url), q.Local("departures")):
    q.stores = lambda *a, **k: [store]
    key = "repo--vanish"
    qid = store.name + ":" + key
    old = entry(key, id="old-finish", kind="finish", state="ended", session="s-finish", tip="1" * 40,
                ended_at=q.now() - q.ENDED_TTL - 1, outcome="stopped", gate="G4", ran_on="buildbox")
    put(store, old)
    expired = dict(op="remove", key=key, cond=dict(id=old["id"], state="ended"), why="expired tombstone")
    build = entry(key, id="new-build")
    assert put(store, build) == "queued"
    audited(store, key, "replaced", "test put")
    assert store.do([expired], "stale sweep", defer=False) == ["moved"]
    q.cmd_finished(argparse.Namespace(qid=qid, session="s-finish", outcome="never-started", gate="refused", pr=None, line=None), ctx)
    q.cmd_branch_word(argparse.Namespace(repo=repo, branch=build["branch"], verb="ended", session="s-old-build"), ctx)
    q.records = lambda strict=False, since=None: [dict(queue=qid, session="s-old-build", repo=repo, branch=build["branch"], started=1, ended=2)]
    q.cmd_sweep(ctx, ctx)
    kept = store.entries()[key]
    kept.pop("ship_at", None)   # the round's stamp (ship-order S1)
    assert kept == dict(build, actor="session")   # its putter (queue-root-cause S14)
    print("  ok   %s: a pinned build replaces a G4 finish tombstone and survives old outcomes, end words and sweeps" % store.name)

    # A cleanup op built from the prior entry and replayed after a replacement must not delete it.
    # Before the fix end_op carried only the host and second, so this op removed the newer entry.
    prior = entry("repo--race", id="prior", state="claimed", claimed_by="laptop", running_on="laptop", claimed_at=q.now())
    cleanup = q.end_op(prior["key"], prior, dict(running_on="laptop", claimed_at=prior["claimed_at"]), why="old claim ended")
    newer = dict(prior, id="newer")
    put(store, newer)
    assert store.do([cleanup], "delayed cleanup", defer=False) == ["moved"]
    assert store.entries()[prior["key"]]["id"] == "newer"
    print("  ok   %s: delayed claim cleanup cannot remove a replacement" % store.name)

    # The silent road: _sweep used to remove an ended build without any event or card.
    for state, ended in (("claimed", True), ("running", False)):
        k = "repo--sweep-" + state
        live = entry(k, state=state, session="s-" + state, running_on="laptop", claimed_by="laptop", claimed_at=q.now())
        put(store, live)
        rec = dict(queue=store.name + ":" + k, session=live["session"], repo=repo, branch=live["branch"], started=q.now())
        if ended:
            rec["ended"] = q.now()
        q.records = lambda strict=False, since=None: [rec]
        q.cmd_sweep(ctx, ctx)
        if not ended:
            waiting = store.entries()[k]
            assert waiting["state"] == "running"
            clock = q.now
            try:
                q.now = lambda: waiting["gone_since"] + q.SETTLE_GRACE
                q.cmd_sweep(ctx, ctx)
            finally:
                q.now = clock
        assert k not in store.entries()
        audited(store, k, "removed", "its run ended" if ended else "no end recorded")
    print("  ok   %s: ended and crashed builds leave through logged sweep roads" % store.name)

    k = "repo--expire"
    put(store, dict(old, key=k, id=k))
    q.records = lambda strict=False, since=None: []
    q.cmd_sweep(ctx, ctx)
    assert k not in store.entries()
    audited(store, k, "removed", "tombstone expired")

    # Cancel, failed start and a finish that never launched use the same audit boundary.
    q.cmd_cancel(argparse.Namespace(qid=None, repo=repo, branch=build["branch"], no_fleet=False, fleet_only=False, for_session=None), ctx)
    audited(store, key, "removed", "cancelled")
    k = "repo--failed"
    live = entry(k, state="claimed", claimed_by="laptop", running_on="laptop", job="job-failed")
    put(store, live)
    q.cmd_fire(argparse.Namespace(qid=store.name + ":" + k, label="job-failed", verb="failed", why="test start failure"), ctx)
    audited(store, k, "removed", "test start failure")
    k = "repo--finish"
    live = entry(k, state="running", kind="finish", session="s-never", running_on="laptop")
    put(store, live)
    # The end word can land after finished reads its entry but before it writes the outcome.
    # The id/session guard must allow this state transition, or the outcome is lost for good.
    original_split, original_do = q.split_qid, store.do
    q.split_qid = lambda qid: (store, k)
    def finish_end_race(ops, why, defer=True):
        if why.startswith("finished "):
            original_do([q.end_op(k, live, dict(session="s-never"))], "run ended", defer=False)
        return original_do(ops, why, defer)
    store.do = finish_end_race
    try:
        q.cmd_finished(argparse.Namespace(qid=store.name + ":" + k, session="s-never", outcome="stopped", gate="G4", pr=None, line=None), ctx)
    finally:
        q.split_qid, store.do = original_split, original_do
    assert store.entries()[k]["outcome"] == "stopped"
    audited(store, k, "tombstoned", "its run ended")
    q.cmd_finished(argparse.Namespace(qid=store.name + ":" + k, session="s-never", outcome="never-started", gate="refused", pr=None, line=None), ctx)
    audited(store, k, "removed", "never started")
    print("  ok   %s: tombstone expiry, cancel, failed start and finish outcomes name their removal reason" % store.name)

    # An unavailable queue.jsonl never holds a departure (main's best-effort log): the write lands, the batch's
    # other ops with it, and stderr names the queue id and entry id the log could not.
    import contextlib, io
    k = "repo--unlogged"
    put(store, entry(k))
    other = entry("repo--other")
    put(store, other)
    remove = dict(op="remove", key=k, cond=dict(id=k))   # no why of its own: the write's reason stands
    seen = dict(op="set", key=other["key"], fields=dict(by_seen=7), cond=dict(id=other["id"], state="queued"))
    n = len(events())
    q.apply_all(store.entries(), [remove])
    assert len(events()) == n  # a speculative view never logs a departure
    real_logdir = q.logdir
    blocked = q.qdir() / "not-a-directory"
    blocked.write_text("blocked")
    q.logdir = lambda: blocked
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            assert store.do([remove, seen], "explicit removal", defer=False) == ["removed", "set"]
    finally:
        q.logdir = real_logdir
    assert k not in store.entries() and store.entries()[other["key"]]["by_seen"] == 7
    said = err.getvalue()
    assert "preparing removed %s:%s (entry %s, queued, commit " % (store.name, k, k) in said, said
    assert "explicit removal" in said and "done: removed" in said, said
    # and a stderr that will not write either never holds it
    put(store, entry(k))
    class Full:
        def write(self, *a):
            raise OSError(28, "No space left on device")
    q.logdir = lambda: blocked
    real_stderr, sys.stderr = sys.stderr, Full()
    try:
        assert store.do([remove], "explicit removal", defer=False) == ["removed"]
    finally:
        sys.stderr, q.logdir = real_stderr, real_logdir
    assert k not in store.entries()
    assert len(events()) == n
    k2 = "repo--replayed"
    put(store, entry(k2))
    if isinstance(store, q.Fleet):
        q.outbox_add(dict(op="remove", key=k2, cond=dict(id=k2)))  # an old op without any new audit fields
        q.flush(store)
    else:
        store.do([dict(op="remove", key=k2, cond=dict(id=k2))], "outbox of laptop", defer=False)
    assert k2 not in store.entries()
    audited(store, k2, "removed", "outbox of")
    print("  ok   %s: an unwritable log never holds a departure, stderr names it; a replay logs it, views log nothing" % store.name)

# A lost lease is a prepared attempt only. No completion is logged until the write actually lands.
store = q.Fleet(url)
k = "repo--lost"
put(store, entry(k))
real_push, real_sleep = store.push, q.time.sleep
store.push = lambda *a: ("lost", "stale info")
q.time.sleep = lambda *a: None
try:
    store.do([dict(op="remove", key=k, cond=dict(id=k), why="lost lease")], "lost lease", defer=False)
except q.Unreachable:
    pass
else:
    raise AssertionError("a lost lease reported success")
finally:
    store.push, q.time.sleep = real_push, real_sleep
assert k in store.entries()
rows = [e for e in events() if e.get("key") == "fleet:" + k]
assert sum(e["event"] == "removal-prepared" for e in rows) == q.TRIES
assert not any(e["event"] == "removed" for e in rows)
print("  ok   fleet: a lost lease never logs a completed removal")
PY
python3 "$T/departures.py" "$QB" "$T/queue.git" "$T/repo" "$T/launchctl" > "$T/out" 2>&1
check "$?" "0" "departure audit and stale cleanup regressions"
cat "$T/out"

echo "finish-evidence-redo S3: an entry that names its evidence's commit starts only where that commit's is held or installed"
qreset
git -C "$T/repo" worktree add -q -b "$BR-ev" "$T/wt-ev" main 2>/dev/null
cat > "$T/evidence.py" <<'PY'
import json, sys
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import landingready as r
wt, branch = Path(sys.argv[2]), sys.argv[3]
brief = wt / "docs/handoff/2026-11-02-ev.md"
brief.parent.mkdir(parents=True, exist_ok=True)
brief.write_text("Steps: S1 of docs/plan.md\n" + "".join(sys.argv[4:]))   # argv[4]: a section of its own
(wt / "f-ev").write_text("built\n" * len(sys.argv))
r.git(wt, "add", "-A"); r.git(wt, "commit", "-qm", "build ev")
receipt = r.prepare(wt, "origin/main", "Tool: finish ev\n\nBuilt.\n\nCo-Authored-By: Bot <t@t>\n", brief)
loop = dict(branch=branch, project="repo", session="builder", started=1, ended=2, outcome="clean", tip=receipt["tip"],
            rounds=[dict(round=1, found=0, left=0, check="green", reviewed=receipt["tip"])])
(Path(r.git(wt, "rev-parse", "--absolute-git-dir")) / "claude/build-review.json").write_text(json.dumps(loop))
assert r.retire_intent(wt, branch, receipt=receipt, landing=r.landing_evidence(wt, receipt, loop)) is None
print(receipt["tip"], r.git(wt, "rev-parse", r.intent_ref(branch)),
      r.git(wt, "rev-parse", receipt["brief_tip"] + ":docs/handoff/2026-11-02-ev.md"))
PY
read -r TEV CEV BEV <<< "$(python3 "$T/evidence.py" "$B" "$T/wt-ev" "$BR-ev" | tail -1)"
IEV="refs/build-intent/$BR-ev"
mkdir -p "$T/ev-host" "$T/ev-git"; git clone -q "$T/origin.git" "$T/ev-host/repo"; REV="$T/ev-host/repo"   # every host but the build's
printf '#!/bin/sh\ncase "$*" in *" ls-remote "*%s*|*" fetch "*%s*) echo "origin did not answer" >&2; exit 128;; esac\nexec "%s" "$@"\n' \
  refs/build-intent/claude/ refs/build-intent/claude/ "$(command -v git)" > "$T/ev-git/git"; chmod +x "$T/ev-git/git"   # origin silent for the evidence alone
for h in laptop buildbox h1 h2 h3 h4 h5 h6; do   # every host on the ledger's protocol, which counts a hand-back per host
  printf '{"host": "%s", "protocol": 3, "at": %s, "load": {}, "mem": {}, "limits": {}, "headroom": {"room": true}, "slots": {"busy": 0, "cap": 3}, "runs": []}' \
    "$h" "$(date +%s)" > "$T/ev-row.json"
  DISPATCH_HOST=$h python3 "$QB" hosts put --file "$T/ev-row.json" --refresh > "$T/out" 2>&1; check "$?" "0" "$h's row"
done
evfin() {   # FROM EVIDENCE [enqueue flags…]: a fresh put of the landing, naming EVIDENCE ("-": none)
  local from=$1 c=$2 names=; shift 2; qreset; [ "$c" = - ] || names=", \"evidence\": \"$c\""
  DISPATCH_HOST=$from fin ev "$TEV" "{\"by\": \"sweep\", \"rule\": \"A\", \"from\": \"$from\", \"origin_has_tip\": true$names}" \
    "$@" "${QL2[@]}" --host "$from" > "$T/out" 2>&1
}
evrun() {   # HOST REPO [PATH's first folder]: HOST claims it, and its job starts it from its own clone
  python3 "$QB" claim --host "$1" --cap 2 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > "$T/claim" 2>&1
  [ "$(claimed_by ev)" = "claimed $1" ] || { echo "$1 did not claim: $(claimed_by ev)"; return; }
  rm -f "$T/start.args"
  PATH="${3:+$3:}$PATH" DISPATCH_QUEUE_JOB="fleet:repo--ev $(qget repo--ev job_id lease_n)" \
    DISPATCH_HOST=$1 AUTOFINISH_HOST=$1 DISPATCH_LABEL=$(qget repo--ev job) AUTOFINISH_DISPATCH="$T/dispatch-start" \
    AUTOFINISH_END_WARM=true AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
    "$B/dispatch" "$BR-ev" --repo "$2" --finish --from-queue fleet:repo--ev > "$T/out" 2>&1
  echo "$([ -f "$T/start.args" ] && echo started || echo none) $(qget repo--ev state)"
}
evwaits() {   # HOST: HOST's own wait and the fleet's, in minutes ("hour": a plain skip), the hand-backs counted, parked or not
  "${QGIT[@]}" show "refs/regatta/queue:queue/repo--ev.json" | python3 -c '
import json, sys, time
e, h, t = json.load(sys.stdin), sys.argv[1], time.time()
ru, rb, nb = (e.get("refused_until") or {}).get(h), (e.get("refused_by") or {}).get(h), e.get("not_before") or 0
print(round((ru - t) / 60) if ru else "hour" if rb else "-", round((nb - t) / 60) if nb > t else "-",
      ",".join("%s:%d" % (c, len(v)) for c, v in sorted((e.get("handbacks") or {}).items())) or "-", "parked" if e.get("park") else "queued")' "$1"
}
evfin laptop "not-a-sha"; has "$T/out" "finish.evidence is the intent commit" "a finish whose evidence is no commit is no entry"
check "$(qget repo--ev state)" "" "  nothing queued"
OEV=$(git -C "$T/repo" commit-tree -m other "$(git -C "$T/repo" rev-parse "$CEV^{tree}")")   # the same evidence, another commit
git -C "$T/repo" push -q -f origin "$OEV:$IEV" 2>/dev/null
evfin laptop "$CEV"
for h in h1 h2 h3 h4 h5; do check "$(evrun $h "$REV")" "none queued" "$h, origin holding another commit: handed back, nothing started"; done
has "$T/out" "origin holds ${OEV:0:7}, not the ${CEV:0:7} its entry names" "  its words name both commits"
git -C "$T/repo" push -q origin ":$IEV" 2>/dev/null
check "$(evrun h6 "$REV")" "none queued" "h6, origin holding none: handed back"
has "$T/out" "evidence is not here: origin holds none" "  its words say so"
check "$(evwaits h6)" "10 - tip-held:6 queued" "  six hosts out, each its own ten minutes: the fleet does not wait, and nothing is parked"
check "$(evrun laptop "$T/repo")" "started claimed" "the seventh, the build host, holds that very commit: it starts, whatever origin holds now"
has "$T/out" "evidence ${CEV:0:7}: held here" "  and says it holds it"

git -C "$T/repo" push -q -f origin "$CEV:$IEV" 2>/dev/null
WEV=$(git -C "$REV" worktree list --porcelain | sed -n 's/^worktree //p' | tail -1); GEV=$(git -C "$WEV" rev-parse --absolute-git-dir)/claude
evout() { for f in landing-ready.json landing-brief.md; do [ ! -e "$GEV/$f" ] || printf '%s ' "$f"; done; }   # what of it is on the claimer
evfin laptop "$CEV"
check "$(evrun h1 "$REV" "$T/ev-git") $(evwaits h1)" "none queued hour - - queued" "origin silent: a plain wait, this host's hour alone"
has "$T/out" "evidence is not here" "  its words say so"
for how in --prefer --pin; do
  if [ "$how" = --pin ]; then evfin laptop "$CEV" --pin h1 --why test; else evfin laptop "$CEV" --prefer h1; fi
  check "$(evrun h1 "$REV" "$T/ev-git") $(evwaits h1)" "none queued - 10 - queued" "  with $how h1: ten minutes, or its every sweep would claim it again"
done
mkdir -p "$GEV"
for from in laptop h1; do   # another host's put, and the claimer's own
  printf '{"branch": "%s", "started": 3, "ended": 4, "outcome": "cap", "rounds": []}' "$BR-ev" > "$GEV/build-review.json"
  evfin $from "$CEV"
  check "$(evrun h1 "$REV") $(evwaits h1)" "none queued 10 - tip-held:1 queued" "put by $from, a newer loop on the claimer: the start hands it back as a held tip"
  has "$T/out" "a newer review loop stands here" "  its words say so"
  check "$(evout)" "" "  nothing of it installed"
  rm -f "$GEV/build-review.json"; mkdir -p "$(dirname "$REV/.git/$IEV")"; : > "$REV/.git/$IEV.lock"
  evfin $from "$CEV"
  check "$(evrun h1 "$REV") $(evwaits h1)" "none queued 10 - tip-held:1 queued" "put by $from, an install that fails: handed back the same way"
  has "$T/out" "could not be installed" "  its words say so"
  check "$(evout)" "" "  nothing of it left behind"
  rm -f "$REV/.git/$IEV.lock"
done
evfin laptop "$CEV"; check "$(evrun h1 "$REV")" "started claimed" "origin holding the named commit: installed, and started"
check "$(evout)" "landing-ready.json landing-brief.md " "  the receipt and the brief are on the claimer"
check "$(python3 -c 'import json,sys; print(*(json.load(open(sys.argv[1] + "/" + n))["installed"] for n in ("landing-ready.json", "build-review.json")))' "$GEV")" \
  "$CEV $CEV" "  it and the loop record name the commit they came from"
rm -f "$GEV/autofinish.json"
evfin laptop "$CEV"; check "$(evrun h1 "$REV" "$T/ev-git")" "started claimed" "put again with origin silent: the copy here is that commit's, and origin is not asked"

echo "finish-evidence-redo S4: an entry that names no evidence starts on what origin holds for its tip, or as main where it holds none"
evclean() { rm -f "$GEV"/*.json "$GEV"/*.md "$GEV"/*.aside "$GEV/autofinish"; }   # the claimer's worktree with nothing of the build
evmarks() {   # the commit each file on the claimer is marked with: "own" for none, "-" for no file
  python3 - "$GEV" <<'PY'
import json, sys
def mark(name):
    try:
        return json.load(open(sys.argv[1] + "/" + name)).get("installed") or "own"
    except FileNotFoundError:
        return "-"
print(mark("landing-ready.json"), mark("build-review.json"))
PY
}
evreceipt() {   # [MARK]: an earlier step's receipt and ended loop on the claimer, its own, or an install's copy of MARK
  python3 - "$GEV" "$BR-ev" "$(git -C "$REV" rev-parse origin/main)" "${1-}" <<'PY'
import json, sys
gd, branch, tip, mark = sys.argv[1:]
extra = {"installed": mark} if mark else {}
json.dump(dict(branch=branch, tip=tip, raw=tip, brief_path=None, intent=None, phase="published", **extra), open(gd + "/landing-ready.json", "w"))
json.dump(dict(branch=branch, started=1, ended=1, outcome="clean", rounds=[], **extra), open(gd + "/build-review.json", "w"))
PY
}
OLD=$(printf '%040d' 7)   # a commit origin held once
evclean; evfin laptop -
check "$(evrun h1 "$REV") $(evmarks)" "started claimed $CEV $CEV" "another host's put, a claimer with nothing: origin's evidence installed, and started"
rm -f "$GEV/autofinish.json"; evfin laptop -
check "$(evrun h1 "$REV") $(evmarks)" "started claimed $CEV $CEV" "  put again: the copy here is origin's, and stands"
hasnt "$T/out" "from origin" "  and is not installed twice"
rm -f "$GEV/autofinish.json"; evfin laptop -
check "$(evrun h1 "$REV" "$T/ev-git") $(evwaits h1)" "none queued hour - - queued" "origin silent: a plain wait, though a copy is here"
for mark in "" "$OLD"; do
  evclean; evreceipt "$mark"; evfin laptop -
  check "$(evrun h1 "$REV") $(evmarks)" "started claimed $CEV $CEV" "a claimer with ${mark:+an installed copy of }an earlier step's receipt: origin's goes over it"
done
evclean; printf '{"branch": "%s", "started": 3, "ended": 4, "outcome": "cap", "rounds": []}' "$BR-ev" > "$GEV/build-review.json"; evfin laptop -
check "$(evrun h1 "$REV") $(evmarks)" "started claimed - own" "a newer loop on the claimer is kept, and it starts as on main"
has "$T/out" "evidence ${CEV:0:7} not installed: a newer review loop" "  its words say so"
evclean; git -C "$REV" update-ref -d "$IEV"; mkdir -p "$(dirname "$REV/.git/$IEV")"; : > "$REV/.git/$IEV.lock"; evfin laptop -
check "$(evrun h1 "$REV") $(evwaits h1)" "none queued hour - - queued" "an install that fails is no start for an entry that names none too: this host's wait, no held tip"
evfin h1 - --pin h1 --why test
check "$(evrun h1 "$REV") $(evwaits h1)" "none queued - 10 - queued" "  pinned there: ten minutes, and never parked on the tip"
rm -f "$REV/.git/$IEV.lock"
evtyped() { DISPATCH_HOST=h2 fin ev "$TEV" '{"by": "typed", "rule": "C", "from": "h2", "origin_has_tip": true}' "${QL2[@]}" --host h2 > "$T/out" 2>&1; }
evclean; evfin laptop "$CEV"; evtyped
check "$(qget repo--ev state finish)" 'queued {"by": "typed", "from": "h2", "origin_has_tip": true, "rule": "C"}' "a person's put from a host with nothing takes a named entry's place, and names none"
check "$(evrun h1 "$REV") $(evmarks)" "started claimed $CEV $CEV" "  its claimer asks origin: installed, and started"
evclean; evfin laptop "$CEV"; evrun h1 "$REV" > /dev/null
EVJ=(--host h1 --job-id "$(qget repo--ev job_id)" --lease-n "$(qget repo--ev lease_n)")
python3 "$QB" started fleet:repo--ev --label "$(qget repo--ev job)" --session s-ev "${EVJ[@]}" > /dev/null
python3 "$QB" finished fleet:repo--ev --session s-ev --outcome stopped --gate no-landing "${EVJ[@]}" > "$T/out"
evpark() { "${QGIT[@]}" show refs/regatta/queue:queue/repo--ev.json | python3 -c 'import json, sys; print((json.load(sys.stdin).get("park") or {}).get("wake"))'; }
check "$(qget repo--ev state) $(evpark)" "parked lander" "a stopped landing's park"
PEV=$TEV; TEV=$(git -C "$T/repo" commit-tree -p "$TEV" -m "a fix" "$TEV^{tree}")   # a stopped tip never runs again
git -C "$T/repo" push -q origin "$TEV:refs/heads/$BR-ev" 2>/dev/null
evclean; evtyped
check "$(evrun h3 "$REV") $(evmarks)" "started claimed $CEV $CEV" "  a put over it, of a new tip and naming none: installed on the next claimer, and started"
git -C "$T/repo" push -q -f origin "$PEV:refs/heads/$BR-ev" 2>/dev/null; TEV=$PEV; git -C "$WEV" reset -q --hard "$TEV"

evclean; evreceipt; evfin h1 -
check "$(evrun h1 "$REV" "$T/ev-git") $(evmarks)" "started claimed own own" "a host's own put, from its own receipt: started with origin silent, and nothing asked"
rm -f "$(git -C "$T/wt-ev" rev-parse --absolute-git-dir)/claude/autofinish.json"
evfin laptop - --pin laptop --why test
check "$(evrun laptop "$T/repo" "$T/ev-git")" "started claimed" "the build host claims its own pinned put, and asks nothing"
evclean; evfin h1 -
check "$(evrun h1 "$REV" "$T/ev-git") $(evwaits h1)" "none queued hour - - queued" "its own put of a build never prepared, origin silent: a plain wait"
evfin h1 - --pin h1 --why test
check "$(evrun h1 "$REV" "$T/ev-git") $(evwaits h1)" "none queued - 10 - queued" "  pinned there: ten minutes, or its every sweep would claim it again"

# installed on the claimer, curated there and stopped: origin's evidence no longer verifies for the tip, and is the copy's still
evclean; PEV=$TEV; evreceipt "$CEV"
TEV=$(git -C "$T/repo" commit-tree -p "$(git -C "$T/repo" rev-parse origin/main)" -m curated "$TEV^{tree}")
git -C "$T/repo" push -q -f origin "$TEV:refs/heads/$BR-ev" 2>/dev/null
git -C "$WEV" fetch -q origin "$BR-ev"; git -C "$WEV" reset -q --hard "$TEV"; evfin h1 -
check "$(evrun h1 "$REV") $(evmarks)" "started claimed $CEV $CEV" "curated on the claimer, stopped and put again there: its copy stands"
rm -f "$GEV/autofinish.json"; evreceipt "$OLD"; evfin h1 -
check "$(evrun h1 "$REV") $(evmarks)" "started claimed - -" "  a copy of a commit origin no longer holds goes aside"
check "$(cd "$GEV" && echo *.aside)" "build-review.json.aside landing-ready.json.aside" "  and is kept there"
git -C "$T/repo" push -q origin ":$IEV" 2>/dev/null
evclean; evreceipt "$CEV"; evfin laptop -
check "$(evrun h1 "$REV") $(evmarks)" "started claimed - -" "origin holding none: the copy goes aside, and it starts as on main"
evclean; evreceipt; evfin laptop -
check "$(evrun h1 "$REV") $(evmarks)" "started claimed own own" "  a receipt of its own stays"
evclean; evfin h1 -
check "$(evrun h1 "$REV") $(evmarks)" "started claimed - -" "  a build never prepared, put by its own host: started"
python3 - "$T/ev-vendor.json" "$BR-ev" "$TEV" "$T/repo" <<'PY'
import json, sys
path, branch, tip, repo = sys.argv[1:]
same = {"agent": "codex", "session": "ev-vendor", "ended": 2, "outcome": "clean", "branch": branch, "tip": tip}
json.dump({"run": dict(same, mode="vendor", started=1, repo=repo),
           "review": dict(same, project="repo", rounds=[{"found": 0, "check": "green", "reviewers": ["codex"]}]),
           "gates": [{"branch": branch, "project": "repo", "phase": "build", "head": tip, "ts": "2026-11-05T00:00:00+00:00"}]}, open(path, "w"))
PY
evclean; evreceipt "$OLD"; evfin laptop - --build-record "$T/ev-vendor.json"
check "$(evrun h1 "$REV" "$T/ev-git") $(evmarks)" "started claimed - -" "a vendor's hand-over: an installed copy here is not its evidence and goes aside, origin not asked"
evclean; evreceipt; evfin laptop - --build-record "$T/ev-vendor.json"
check "$(evrun h1 "$REV" "$T/ev-git") $(evmarks)" "started claimed own own" "  a receipt of the host's own stays"
evmain=$(git -C "$REV" rev-parse main); mkdir -p "$REV/.claude"; printf '{"forge": "none"}\n' > "$REV/.claude/workflow.json"
git -C "$REV" add -f .claude/workflow.json; git -C "$REV" commit -qm "forge none"
evclean; evfin h1 - --pin h1 --why test
check "$(evrun h1 "$REV" "$T/ev-git") $(evmarks)" "started claimed - -" "forge none with a remote left over: its own put starts, and that remote is not asked"
git -C "$REV" reset -q --hard "$evmain"
TEV=$PEV

echo "finish-evidence-redo S5: a prepared build's own put names its evidence, is pinned nowhere, and lands on another host"
git -C "$T/repo" push -q -f origin "$CEV:$IEV" "$TEV:refs/heads/$BR-ev" 2>/dev/null
git -C "$WEV" fetch -q origin "$BR-ev"; git -C "$WEV" reset -q --hard "$TEV"
DEV=$(git -C "$T/wt-ev" rev-parse --absolute-git-dir)/claude; export AUTOFINISH_STATE_DIR="$T/fq-armed"
evput() {   # PATH's first folder ("": none) FLAGS…: the build host's real put; the entry's host, pin kind and evidence
  local p=$1; shift; qreset; evclean; rm -f "$DEV/autofinish.json"
  PATH="${p:+$p:}$PATH" DISPATCH_HOST=buildbox AUTOFINISH_HOST=buildbox DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true \
    CLAUDE_CODE_SESSION_ID=s-ev "$B/autofinish-run" "$T/wt-ev" "$@" > "$T/out" 2>&1
  evpinned
}
evpinned() { qget repo--ev host pin_kind finish | python3 -c 'import json, re, sys
pin, f = re.match(r"(.*?)(\{.*)", sys.stdin.read(), re.S).groups()
print(" ".join(pin.split()) or "-", json.loads(f).get("evidence") or "-")'; }
evsweep() { DISPATCH_HOST=buildbox python3 "$QB" sweep "${QB2[@]}" --cap 0 > "$T/sweep" 2>&1; evpinned; }
check "$(evput "" --by handed)" "- $CEV" "proved: named, and pinned nowhere"
check "$(qget repo--ev prefer)" "buildbox" "  its own host first"
has "$T/out" "not pinned here" "  its words say so"
python3 "$QB" claim "${QB2[@]}" --host buildbox > /dev/null 2>&1; check "$(claimed_by ev)" "claimed buildbox" "  which may claim it as any build"
check "$(evput "" --by typed)" "- $CEV" "  a person's put alike"
check "$(AUTOFINISH_STATE_DIR="$T/fq-disarmed" evput "" --by handed) $(qget repo--ev prefer)" "- $CEV " "put on a host whose landing switch is off: named, and any armed host's"
check "$(evrun h1 "$REV") $(evmarks)" "started claimed $CEV $CEV" "  another host claims it: origin's evidence installed there, and its landing started"
check "$(evput "$T/ev-git" --by handed)" "buildbox typed -" "origin silent at the put: main's entry, pinned to its host, and names none"
has <(qget repo--ev pin_why) "the prepared brief's evidence is on this host (origin did not say" "  the pin says why"
evsweep > /dev/null; check "$(evpinned)" "buildbox typed -" "  and no sweep lifts it"
printf '{"branch": "%s", "doc": "docs/d.md", "item": "D1", "answer": "A"}\n' "$BR-ev" > "$DEV/pending-answers.jsonl"
check "$(evput "" --by typed)" "buildbox $CEV" "answers waiting in its worktree: named, and held there"
check "$(evsweep)" "buildbox $CEV" "  a sweep keeps it while they wait"
rm -f "$DEV/pending-answers.jsonl"
check "$(evsweep)" "- $CEV" "  and lets it go with them, its name kept"
printf '{"branch": "%s", "doc": "docs/d.md", "item": "D1", "answer": "A"}\n' "$BR-ev" > "$DEV/pending-answers.jsonl"
printf 'buildbox:-finish-queue\n' > "$(cfg_own wharf-runs/features)"
for by in typed handed; do
  evput "" --by $by > /dev/null 2>&1
  check "$(qget repo--ev state)" "" "  held on a host that claims no finish (--by $by): nothing is queued, for no host could take that pin"
  has "$T/out" "its work is held here (answers wait" "  and the refusal says what holds it"
done
rm -f "$(cfg_own wharf-runs/features)"
rm -f "$DEV/pending-answers.jsonl"

echo "finish-evidence-redo S6: a prepared fix round is proved by its evidence, put and claimed on hosts whose landing switch is off"
read -r TEV CEV FEV <<< "$(python3 "$T/evidence.py" "$B" "$T/wt-ev" "$BR-ev" "
## Fix round 2026-11-16

1. a finding left
" 2>"$T/out" | tail -1)"
[ -n "$FEV" ] || cat "$T/out"
git -C "$T/repo" push -q -f origin "$TEV:refs/heads/$BR-ev" 2>/dev/null
git -C "$WEV" fetch -q origin "$BR-ev"; git -C "$WEV" reset -q --hard "$TEV"
export AUTOFINISH_STATE_DIR="$T/fq-disarmed"
evround() { local w=$1; shift; HANDOVER_FIX_ROUND=$w evput "$@" --by handed; }   # WORD, then evput's
check "$(evround "$FEV" "") $(qget repo--ev prefer)" "- $CEV buildbox" "put on a disarmed host: named, pinned nowhere, and this host may claim it first"
check "$(evrun h1 "$REV") $(evmarks)" "started claimed $CEV $CEV" "  another disarmed host claims it: the evidence it fetched proves the round, and its landing starts"
rm -f "$GEV/autofinish.json"; evround "$FEV" "" > /dev/null
check "$(evrun buildbox "$T/repo")" "started claimed" "  so does the build host, by its own preparation"
check "$(evround "$FEV" "$T/ev-git")" "buildbox typed -" "origin silent at the put: main's entry, on the host that holds the evidence"
check "$(evrun buildbox "$T/repo" "$T/ev-git")" "started claimed" "  which claims it, its switch off, and starts it"
check "$(evround "$BEV" "") $(qget repo--ev prefer)" "- $CEV " "a word the preparation never held (an earlier brief's): any armed host's"
check "$(evrun h1 "$REV") $(evwaits h1)" "none queued hour - - queued" "  a disarmed host that claims it hands it back, its own hour alone: the fleet does not wait"
has "$T/out" "landing switch is off on this Mac" "  its words name the switch"
check "$(AUTOFINISH_STATE_DIR="$T/fq-armed" evrun h2 "$REV")" "started claimed" "  and an armed one starts it at once"
unset AUTOFINISH_STATE_DIR
"${QGIT[@]}" update-ref -d refs/regatta/hosts

echo "Argon's finish travels to an owner's row with its evidence"
qreset
TV=$(mkbranch vendor)
git -C "$T/repo" worktree add -q "$T/wt-vendor" "$BR-vendor" 2>/dev/null
python3 - "$T/vendor.json" "$BR-vendor" "$TV" "$T/repo" <<'PY'
import json,sys
path,branch,tip,repo=sys.argv[1:]
run={"mode":"vendor","agent":"antigravity","session":"argon-build","started":1,"ended":2,
     "outcome":"clean","branch":branch,"tip":tip,"repo":repo}
review={"agent":"antigravity","session":"argon-build","ended":2,"outcome":"clean","branch":branch,"tip":tip,
        "project":"repo","rounds":[{"found":0,"check":"green","reviewers":["antigravity"],"findings":"a.py:1 — [S2] build finding"}]}
json.dump({"run":run,"review":review,"gates":[{"branch":branch,"project":"repo","phase":"build","head":tip,"ts":"2026-11-05T00:00:00+00:00"}]},open(path,"w"))
PY
fin vendor "$TV" '{"by":"handed","rule":"C","from":"buildbox"}' "${QB2[@]}" --build-record "$T/vendor.json" > "$T/out"
check "$?" "0" "an Argon hand-over puts its finish with evidence"
check "$(qget repo--vendor host prefer)" " " "the entry has no ladder pin or builder preference"
printf 'agy\n' > "$(cfg_own wharf-runs/only)"
python3 "$QB" claim "${QB2[@]}" > "$T/out" 2>&1
check "$(qget repo--vendor state)" "queued" "a builder host cannot claim the finish on Darwin either"
rm -f "$(cfg_own wharf-runs/only)"
export AUTOFINISH_STATE_DIR="$T/af-state"
mkdir -p "$T/af-state"
rm -f "$T/af-state/landings"
python3 "$QB" claim "${QL2[@]}" > "$T/out" 2>&1
check "$(qget repo--vendor state)" "queued" "an owner Mac with landings disarmed does not claim a handed finish"
"${QGIT[@]}" show "refs/regatta/queue:queue/repo--vendor.json" > "$T/vendor-entry.json"
elig() { DISPATCH_HOST=laptop python3 - "$QB" "$T/vendor-entry.json" "$1" "${2:-laptop}" <<'PY'
import importlib.machinery, json, sys
q = importlib.machinery.SourceFileLoader("fq_elig", sys.argv[1]).load_module()
e = json.load(open(sys.argv[2]))
if sys.argv[3]:
    e["finish"] = dict(e.get("finish") or {}, by=sys.argv[3])
print(q.eligibility(e, sys.argv[4]) or "eligible")
PY
}
elig '' > "$T/elig-handed"; elig yolo > "$T/elig-yolo"; elig '' buildbox > "$T/elig-other"
has "$T/elig-handed" "landing switch is off here" "  eligibility() names the switch, so the sweep's unclaimed card can (S5's landing review)"
has "$T/elig-yolo" "autofinish disarmed here" "  a yolo finish on a disarmed host: eligibility() names it too"
printf '{"by":"test","ts":"2026-11-05T00:00:00Z"}\n' > "$T/af-state/landings"
elig '' buildbox > "$T/elig-other-armed"
check "$( [ -s "$T/elig-other" ] && cmp -s "$T/elig-other" "$T/elig-other-armed" && echo same)" "same" \
  "  another host's verdict never reads this host's switch: the same, non-empty, with it off and on (round 3)"
python3 "$QB" claim "${QL2[@]}" > "$T/out" 2>&1
check "$(claimed_by vendor)" "claimed laptop" "the owner's row claims the Argon finish once landings are armed"
JV=$(qget repo--vendor job)
export BUILD_REVIEW_LOG="$T/owner-log/build-review.jsonl" REVIEW_GATE_LOG="$T/owner-log/review-gate.jsonl"
PATH="$T/ev-git:$PATH" DISPATCH_LABEL="$JV" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/dispatch" "$BR-vendor" --repo "$T/repo" --finish --from-queue fleet:repo--vendor > "$T/out" 2>&1
check "$?" "0" "the owner's claim starts its Claude finish, asking origin for no evidence: the entry's record is it"
has "$T/start.args" "/finish $BR-vendor --unattended --from=buildbox" "the finish keeps the builder's source and judges the owner's ladder"
check "$(python3 -c 'import json,sys; print(json.loads(open(sys.argv[1]).readline())["agent"])' "$BUILD_REVIEW_LOG")" "antigravity" "the owner has the vendor review record"
has "$REVIEW_GATE_LOG" '"phase": "build"' "and the build's gate rows"
out=$("$B/build-review" covers "$T/wt-vendor" --base origin/main 2>&1)
check "$?" "1" "vendor evidence gets no review credit by default"
case "$out" in *"full Claude review"*) echo "  ok   the owner's finish owes its full Claude review";; *) echo "  FAIL missing vendor review policy: $out"; fails=$((fails+1));; esac
python3 "$QB" started fleet:repo--vendor --label "$JV" --session owner-finish "${QL2[@]}" > /dev/null
python3 "$QB" finished fleet:repo--vendor --session owner-finish --outcome launched "${QL2[@]}" > /dev/null
check "$(qget repo--vendor state outcome ran_on)" "ended launched laptop" "the simulated landing ends on the owner's row"
unset BUILD_REVIEW_LOG REVIEW_GATE_LOG AUTOFINISH_STATE_DIR
python3 - "$B" "$T/wt-vendor" "$BR-vendor" "$TV" "$T/repo" <<'PY' > "$T/out"
import importlib.machinery, json, os, sys
from unittest.mock import patch
b, wt, branch, tip, repo = sys.argv[1:]
sys.path.insert(0, b)
af = importlib.machinery.SourceFileLoader("af_vendor_q", os.path.join(b, "autofinish-run")).load_module()
calls = []
argv = ["fleet:repo--v2", "--branch", branch, "--repo", repo]
def fake_mine(by_val):
    row = {"branch": branch, "tip": tip, "repo": repo, "put_at": 0,
           "finish": {"by": by_val, "rule": "M" if by_val == "yolo" else "C", "from": "buildbox"},
           "build_record": {"run": {}}}
    def qw(*args):
        calls.append(args)
        return (0, json.dumps(row), "") if args[0] == "mine" else (0, "", "")
    return qw
with patch.object(af, "queue_word", side_effect=fake_mine("handed")), \
        patch.object(af.common, "autofinish_landings", return_value=None), \
        patch.dict(os.environ, DISPATCH_LABEL="job-v2"):
    af.queued_main(argv)
assert calls[-1][0] == "refused", calls
calls.clear()
with patch.object(af, "queue_word", side_effect=fake_mine("yolo")):
    with patch.object(af.common, "autofinish_armed", return_value=None), patch.dict(os.environ, DISPATCH_LABEL="job-v2"):
        af.queued_main(argv)
    assert calls[-1][0] == "refused", calls
    calls.clear()
    with patch.object(af.common, "autofinish_armed", return_value={"by": "test", "ts": "now"}), \
            patch.object(af, "queued_worktree", return_value=(wt, 0, "")), \
            patch.dict(os.environ, DISPATCH_LABEL="job-v2"):
        af.queued_main(argv)
    assert calls[-1][0] == "failed", calls
    calls.clear()
    import vendorhandover
    with patch.object(af.common, "autofinish_armed", return_value={"by": "test", "ts": "now"}), \
            patch.object(af, "queued_worktree", return_value=(wt, 0, "")), \
            patch.object(vendorhandover, "receive", side_effect=OSError("disk full")), \
            patch.dict(os.environ, DISPATCH_LABEL="job-v2"):
        af.queued_main(argv)
    assert calls[-1][0] == "refused", calls
    # another host's put on a stale copy here: nothing was judged at the tip, so handed back; at the tip, it is a verdict
    git_ = af.git
    for head, word in (("9" * 40, "refused"), (tip, "failed")):
        calls.clear()
        with patch.object(af.common, "autofinish_armed", return_value={"by": "test", "ts": "now"}), \
                patch.object(af, "queued_worktree", return_value=(wt, 0, "")), \
                patch.object(af, "git", side_effect=lambda p, *a: head if a == ("rev-parse", "HEAD") else git_(p, *a)), \
                patch.object(vendorhandover, "receive", side_effect=ValueError("does not match its tip")), \
                patch.dict(os.environ, DISPATCH_LABEL="job-v2"):
            af.queued_main(argv)
        assert calls[-1][0] == word and ("vendor-import" in calls[-1]) == (word == "refused"), (head, calls)
print("ok")
PY
check "$(cat "$T/out" | tail -1)" "ok" "queued_main refuses disarmed handed/yolo, fails malformed vendor evidence, and hands back OSError"
python3 - "$B" "$T/wt-vendor" "$BR-vendor" "$TV" "$T/repo" "$T/vendor-entry.json" <<'PY' > "$T/out"
import contextlib, importlib.machinery, io, json, os, sys
from unittest.mock import patch
b, wt, branch, tip, repo, ve_path = sys.argv[1:]
sys.path.insert(0, b)
af = importlib.machinery.SourceFileLoader("af_skip_q", os.path.join(b, "autofinish-run")).load_module()
seen = []
def go(finish):
    row = {"branch": branch, "tip": tip, "repo": repo, "put_at": 0, "finish": dict(finish, **{"from": "laptop"})}
    qw = lambda *a: (0, json.dumps(row), "") if a[0] == "mine" else (0, "", "")
    def capture(a):
        a._owed = os.environ.get("HANDOVER_OWED")
        seen.append(a)
        return 0
    with patch.object(af, "queue_word", side_effect=qw), patch.object(af, "queued_worktree", return_value=(wt, 0, "")), \
            patch.object(af, "run_main", side_effect=capture), \
            patch.dict(os.environ, DISPATCH_LABEL="job-skip"):
        af.queued_main(["fleet:repo--skip", "--branch", branch, "--repo", repo])
go({"by": "chain", "rule": "A", "skip": ["acct-c"], "skip_until": 1900000000})
go({"by": "sweep", "rule": "A", "skip": ["acct-c"], "skip_until": 1900000000})
go({"by": "chain", "rule": "A"})
assert [a.skip_login for a in seen] == [["acct-c"], [], []], [a.skip_login for a in seen]
assert [a.skip_until for a in seen] == [1900000000, None, None], [a.skip_until for a in seen]
go({"by": "chain", "rule": "A", "skip": ["acct-c", "acct-b"], "skip_until": 1900000000, "skip_always": ["acct-b"]})
assert seen[-1].skip_always == ["acct-b"]
with patch.object(af.time, "time", return_value=1900000001):
    assert af.live_skip(seen[-1]) == ["acct-b"]
# chain_by="handed": gated on autofinish_landings(), restores by="handed" + handover + HANDOVER_OWED on another host's claim
dq = importlib.machinery.SourceFileLoader("dq_skip_q", os.path.join(b, "dispatch-queue")).load_module()
mixed_rights = {"by": "chain", "rule": "A", "skip": ["acct-c", "acct-b"], "skip_until": 1900000000, "skip_always": ["acct-b"]}
assert dq.finish_bad({"tip": tip, "finish": mixed_rights}) is None
for bad in ([], "acct-b", ["acct-other"], [None], ["acct-b"] * 9):
    assert "skip_always" in dq.finish_bad({"tip": tip, "finish": dict(mixed_rights, skip_always=bad)})
assert "skip_always" in dq.finish_bad({"tip": tip, "finish": {k: v for k, v in mixed_rights.items() if k != "skip_until"}})
entry_ch = dict(json.load(open(ve_path)), state="queued",
                finish={"by": "chain", "chain_by": "handed", "owed": ["docs/x.md S1"], "rule": "C", "from": "buildbox", "skip": ["acct-c"]})
with patch.dict(os.environ, DISPATCH_HOST="laptop"), patch.object(dq.common, "autofinish_landings", return_value=None):
    assert "landing switch is off" in (dq.eligibility(entry_ch, "laptop") or ""), dq.eligibility(entry_ch, "laptop")
    with patch.object(dq, "eligibility", return_value=None), patch.object(dq, "repo_path", return_value=dq.Path(repo)):
        assert "landing switch is off" in (dq.claimable(entry_ch, "laptop", fleet=False) or ""), dq.claimable(entry_ch, "laptop", fleet=False)
refused = []
with patch.object(af.common, "autofinish_landings", return_value=None), \
        patch.object(af, "queue_word", side_effect=lambda *a: refused.append(a) or ((0, json.dumps(dict(entry_ch, put_at=0)), "") if a[0] == "mine" else (0, "", ""))), \
        patch.dict(os.environ, DISPATCH_LABEL="job-ch"):
    af.queued_main(["fleet:repo--ch", "--branch", branch, "--repo", repo])
assert any(a[:2] == ("refused", "fleet:repo--ch") for a in refused), refused
seen.clear()
with patch.object(af.common, "autofinish_landings", return_value={"by": "t"}):
    go({"by": "chain", "chain_by": "handed", "owed": ["docs/x.md S1"], "rule": "C", "skip": ["acct-c"]})
assert seen[0].entry_chain_by == "handed" and seen[0]._owed == "docs/x.md S1", (seen[0], getattr(seen[0], "_owed", None))
with patch.dict(os.environ, HANDOVER_OWED="docs/x.md S1"):
    assert af.handover_of("handed", "chain", None, chain_handed=True) == (True, ["docs/x.md S1"])
# A sent handed chain uses only its entry's waivers, even if an older local stop waived other stamps.
local_stop = {"tip": "a" * 40, "by": "handed", "handover": True, "owed": ["docs/old.md S2"],
              "ended": "2026-11-13T10:00:00+00:00", "outcome": "stopped", "gate": "no-landing"}
def start_handover(sent, local_tip, entry_by, owed, local_by="handed"):
    args = af.argparse.Namespace(**vars(seen[0]))
    args.sent, args.stale_to, args.entry_chain_by = sent, None, entry_by
    tree = af.Tree(wt)
    resolved = []
    def started(t, args, prev, by, via):
        resolved.append(by)
        return t.handover
    with patch.object(af, "read_state", return_value=dict(local_stop, tip=local_tip, by=local_by)), \
            patch.object(af, "tree_refusal", return_value=None), patch.object(af, "lock_refusal", return_value=None), \
            patch.object(af, "store_refusal", return_value=None), patch.object(af, "tip_gate", return_value=None), \
            patch.object(af, "refusal", return_value=None), patch.object(af, "landing", return_value=(None, None, None)), \
            patch.object(af, "start_here", side_effect=started), \
            patch.dict(os.environ, HANDOVER_OWED=owed):
        result = af.start(tree, args)
    if entry_by == "handed":
        assert resolved == ["handed"], resolved
    return result
assert start_handover(True, "a" * 40, "handed", "") == (True, [])
assert start_handover(True, "a" * 40, "handed", "docs/new.md S3") == (True, ["docs/new.md S3"])
assert start_handover(True, tip, "handed", "") == (True, [])
assert start_handover(False, tip, None, "") == (True, ["docs/old.md S2"])
assert start_handover(True, "a" * 40, None, "") == (False, [])
for local_by in ("handed", "lander"):
    with patch.object(af, "last_stop", return_value="no-landing You've hit your 5-hour limit"), \
            patch.object(af, "chain_spent", return_value=[]):
        assert af.chain_refusal(af.Tree(wt), dict(local_stop, tip=tip, by=local_by), claimed=True) is None
    assert start_handover(True, tip, "handed", "", local_by=local_by) == (True, [])
    assert start_handover(True, tip, "handed", "docs/new.md S3", local_by=local_by) == (True, ["docs/new.md S3"])
# Finding 3: queued_main passes --skip-hour on account/limit-wait refusals so pinned entries do not spin into queue-stuck
ref_calls = []
def run_refused(why_str):
    ref_calls.clear()
    row = {"branch": branch, "tip": tip, "repo": repo, "put_at": 0, "host": "laptop",
           "finish": {"by": "lander", "road": "limit", "rule": "C", "from": "laptop"}}
    def qw(*a):
        ref_calls.append(a)
        return (0, json.dumps(row), "") if a[0] == "mine" else (0, "", "")
    def fail_run(args_ns):
        args_ns.refused_why = why_str
        return 3
    with patch.object(af, "queue_word", side_effect=qw), patch.object(af, "queued_worktree", return_value=(wt, 0, "")), \
            patch.object(af, "run_main", side_effect=fail_run), patch.dict(os.environ, DISPATCH_LABEL="job-lim"):
        af.queued_main(["fleet:repo--lim", "--branch", branch, "--repo", repo])
    return ref_calls[-1]
assert "--skip-hour" in run_refused("no account may run this now — all busy"), ref_calls
assert "--skip-hour" in run_refused("no login has room now (busy): the limit road waits"), ref_calls
assert "--skip-hour" not in run_refused("the worktree's lock is held by session 12345678"), ref_calls
# P2 (docs/queue-stability-2026-12-15.md): a login's wait is labelled dispatch's `account-limits`, never `start-refused`,
# and this host's own state keeps `start-refused`; both stay class `wait`
def code_of(call):
    return call[call.index("--cls") + 1], call[call.index("--code") + 1]
assert code_of(run_refused("no account may run this now — all busy")) == ("wait", "account-limits"), ref_calls
assert code_of(run_refused(af.Refusal("no login has room now (busy): the limit road waits"))) == ("wait", "account-limits"), ref_calls
assert code_of(run_refused("the worktree's lock is held by session 12345678")) == ("wait", "start-refused"), ref_calls
# stuck-key-requeue (2026-12-05): a claimed --by chain finish a stuck lander key refuses is handed back with a wait of
# STUCK_BACKOFF_S (the settle's not_before), never plain, which every sweep claimed again (1,361 times in 60 h)
def run_stuck(by, mark=None):
    ref_calls.clear()
    row = {"branch": branch, "tip": tip, "repo": repo, "put_at": 0, "host": "laptop",
           "finish": {"by": by, "rule": "C", "from": "laptop"}}
    def qw(*a):
        ref_calls.append(a)
        return (0, json.dumps(row), "") if a[0] == "mine" else (0, "", "")
    def stuck_run(args_ns):
        args_ns.refused_why = af.Refusal("%s is stuck past the lander's caps: no start but a person's until it is reset"
                                         % branch, af.STUCK_RC, handback=mark)
        return af.STUCK_RC
    with patch.object(af, "queue_word", side_effect=qw), patch.object(af, "queued_worktree", return_value=(wt, 0, "")), \
            patch.object(af, "run_main", side_effect=stuck_run), patch.dict(os.environ, DISPATCH_LABEL="job-stuck"):
        af.queued_main(["fleet:repo--stuck", "--branch", branch, "--repo", repo])
    return ref_calls[-1]
w = run_stuck("chain")
assert w[0] == "refused" and "--wait-s" in w and w[w.index("--wait-s") + 1] == str(af.STUCK_BACKOFF_S) \
    and "lander-stuck" in w, w
# park-prevention S4: the stuck key's own refusal (checked_lander_entry marks it `stuck-key`) hands back as that code,
# with no fleet-wide wait: the queue skips this host, doubles and parks it with the lander-reset wake
w = run_stuck("chain", mark="stuck-key")
assert w[0] == "refused" and "--code" in w and w[w.index("--code") + 1] == "stuck-key" and "--wait-s" not in w \
    and "lander-stuck" not in w, w
# Finding 4: tomb_state preserves owed, handover, hold (as str), hold_from, and keel_hold after a remote stop
gd_v = dq.git_in(wt, "rev-parse", "--absolute-git-dir")[1]
sf_v = dq.Path(gd_v) / "claude" / ("autofinish" + ".json")
sf_v.parent.mkdir(parents=True, exist_ok=True)
sf_v.write_text(json.dumps({"started": "2026-11-13T10:00:00+00:00", "session": "s-orig", "tip": tip, "by": "handed",
                            "rule": "C", "ended": "2026-11-13T10:05:00+00:00", "outcome": "stopped", "gate": "no-landing",
                            "hold": "mode is ask", "hold_from": "s-orig", "keel_hold": True,
                            "handover": True, "owed": ["docs/x.md S1"]}))
with patch.object(dq, "repo_path", return_value=dq.Path(repo)), patch.object(dq, "worktree_of", return_value=wt):
    dq.tomb_state({"repo": "repo", "branch": branch, "tip": tip, "session": "s-peer", "outcome": "stopped",
                   "pr": None, "gate": "no-landing", "ran_on": "buildbox",
                   "finish": {"by": "chain", "chain_by": "handed", "rule": "C", "hold": True, "owed": ["docs/x.md S1"]}},
                  "2026-11-13T10:20:00+00:00 stopped " + branch + " no-landing hit limit", "laptop")
ts_v = json.loads(sf_v.read_text())
assert (ts_v["by"], ts_v["hold"], ts_v["hold_from"], ts_v["keel_hold"], ts_v["handover"], ts_v["owed"], ts_v["host"]) == (
    "handed", "mode is ask", "s-orig", True, True, ["docs/x.md S1"], "buildbox"), ts_v
# A peer's stopped handed claim keeps its own waivers: an omitted or empty list waives nothing, even on the
# same tip as an older local hand-over. Explicit lists also override the legacy continuation's local fallback.
for finish, want in (({"by": "chain", "chain_by": "handed"}, []),
                     ({"by": "chain", "chain_by": "handed", "owed": []}, []),
                     ({"by": "chain", "chain_by": "handed", "owed": ["docs/new.md S3"]}, ["docs/new.md S3"]),
                     ({"by": "handed"}, []),
                     ({"by": "chain", "owed": []}, []),
                     ({"by": "chain"}, ["docs/x.md S1"])):
    sf_v.write_text(json.dumps(dict(ts_v, ended="2026-11-13T10:05:00+00:00")))
    with patch.object(dq, "repo_path", return_value=dq.Path(repo)), patch.object(dq, "worktree_of", return_value=wt):
        dq.tomb_state({"repo": "repo", "branch": branch, "tip": tip, "session": "s-peer-empty", "outcome": "stopped",
                       "gate": "no-landing", "ran_on": "buildbox", "finish": dict(finish, rule="C")},
                      "2026-11-13T10:30:00+00:00 stopped " + branch + " no-landing hit limit", "laptop")
    assert json.loads(sf_v.read_text()).get("owed", []) == want, (finish, sf_v.read_text())
# relaunch-forced-pin's landing review: a vouched forced run's tombstone names its login as `account` too (the force
# pinned it), so helm's stalls skip a limit-spent login; a run off the force keeps it as `forced_off`; an unvouched none
for extra, fin_v, want in (({"force_attended": True, "account": "acct-a"}, {"login": "acct-a"}, ("acct-a", "acct-a", None)),
                           ({"account": "acct-a"}, {"login": "acct-a"}, (None, None, None)),
                           ({"force_attended": True}, {"forced_off": "acct-a"}, (None, None, "acct-a")),
                           ({}, {"forced_off": "acct-a"}, (None, None, None))):
    sf_v.write_text(json.dumps(dict(ts_v, ended="2026-11-13T10:05:00+00:00")))
    with patch.object(dq, "repo_path", return_value=dq.Path(repo)), patch.object(dq, "worktree_of", return_value=wt):
        dq.tomb_state(dict({"repo": "repo", "branch": branch, "tip": tip, "session": "s-peer-f", "outcome": "stopped",
                            "gate": "no-landing", "ran_on": "buildbox", "finish": dict(fin_v, by="chain", rule="C")}, **extra),
                      "2026-11-13T10:40:00+00:00 stopped " + branch + " no-landing hit limit", "laptop")
    got = json.loads(sf_v.read_text())
    assert (got.get("forced"), got.get("account"), got.get("forced_off")) == want, (extra, fin_v, got)
# the fix round of 2026-12-15 (D1-A): the suspension's lapse rides with it, on the tombstone, through the claim
# (queued_main, a vouched entry only) and in the finish rights the queue accepts (an epoch, only beside forced_off)
for fin_v, want in (({"forced_off": "acct-a", "forced_off_until": 1900000000}, 1900000000),
                    ({"forced_off": "acct-a", "forced_off_until": True}, None), ({"forced_off": "acct-a"}, None)):
    sf_v.write_text(json.dumps(dict(ts_v, ended="2026-11-13T10:05:00+00:00")))
    with patch.object(dq, "repo_path", return_value=dq.Path(repo)), patch.object(dq, "worktree_of", return_value=wt):
        dq.tomb_state({"repo": "repo", "branch": branch, "tip": tip, "session": "s-peer-u", "outcome": "stopped",
                       "gate": "no-landing", "ran_on": "buildbox", "force_attended": True,
                       "finish": dict(fin_v, by="chain", rule="C")},
                      "2026-11-13T10:50:00+00:00 stopped " + branch + " no-landing hit limit", "laptop")
    got = json.loads(sf_v.read_text())
    assert (got.get("forced_off"), got.get("forced_off_until")) == ("acct-a", want), (fin_v, got)
base_f = {"by": "chain", "rule": "C", "from": "laptop"}
assert dq.finish_bad({"tip": tip, "finish": dict(base_f, forced_off="acct-a", forced_off_until=1900000000)}) is None
for bad in ({"forced_off_until": 1900000000}, {"forced_off": "acct-a", "forced_off_until": True},
            {"forced_off": "acct-a", "forced_off_until": "soon"}, {"forced_off": "acct-a", "forced_off_until": 0},
            {"forced_off": "acct-a", "forced_resume": True}):
    assert dq.finish_bad({"tip": tip, "finish": dict(base_f, **bad)}) is not None, bad
seen_f = []
def go_forced(finish, attended=True):
    row = {"branch": branch, "tip": tip, "repo": repo, "put_at": 0, "force_attended": attended,
           "finish": dict(finish, **{"from": "laptop"})}
    if finish.get("login"):
        row["account"] = finish["login"]
    qw = lambda *a: (0, json.dumps(row), "") if a[0] == "mine" else (0, "", "")
    def capture(a):
        seen_f.append((af.FORCE_CARRIED[0], af.FORCE_SUSPENDED[0], af.FORCE_SUSPENDED_UNTIL[0], af.FORCE_RESUME[0]))
        return 0
    with patch.object(af, "queue_word", side_effect=qw), patch.object(af, "queued_worktree", return_value=(wt, 0, "")), \
            patch.object(af, "run_main", side_effect=capture), patch.dict(os.environ, DISPATCH_LABEL="job-forced"):
        af.queued_main(["fleet:repo--skip", "--branch", branch, "--repo", repo])
af.FORCE_RESUME[0] = True   # an ask left by an earlier start in this process: a claim never carries one
go_forced({"by": "chain", "rule": "C", "forced_off": "acct-a", "forced_off_until": 1900000000})
go_forced({"by": "chain", "rule": "C", "forced_off": "acct-a"})
go_forced({"by": "chain", "rule": "C", "forced_off": "acct-a", "forced_off_until": 1900000000}, attended=False)
go_forced({"by": "chain", "rule": "C", "login": "acct-a"})
os.environ.pop("AUTOFINISH_FORCED_LOGIN", None)
af.FORCE_CARRIED[0], af.FORCE_SUSPENDED[0], af.FORCE_SUSPENDED_UNTIL[0], af.FORCE_RESUME[0] = None, None, None, False
assert seen_f == [(None, "acct-a", 1900000000, False), (None, "acct-a", None, False), (None, None, None, False),
                  ("acct-a", None, None, False)], seen_f
# D2-A: the put judges a lapsed suspended force (resume_force); D1 item 4: a home that does not answer refuses it (exit 3)
class Home:
    def __init__(self, held):
        self.held = held
    def entries(self):
        if self.held is None:
            raise dq.Unreachable("down")
        return self.held
mine = {"repo": "repo", "branch": branch, "force_attended": True, "finish": {"by": "chain", "forced_off": "acct-a"}}
sib = dict(mine, branch=branch + "-sibling")
def judge(held, unattended, fault=None):
    f = {"by": "chain", "rule": "C", "forced_off": "acct-a", "forced_off_until": 1800000000, "forced_resume": True}
    try:
        with patch.object(dq, "login_here", return_value=fault), contextlib.redirect_stderr(io.StringIO()):
            v = dq.resume_force(f, Home(held), "repo--k", branch, "repo", unattended)
    except dq.Refused as x:
        return "refused %d" % x.code
    return "%s %s" % (v, json.dumps({k: f[k] for k in sorted(f) if k not in ("by", "rule")}))
assert judge({"repo--k": mine}, True) == 'resumed {"login": "acct-a"}', judge({"repo--k": mine}, True)
assert judge({"repo--k": mine}, True, "login acct-a is unavailable here") == 'kept {"forced_off": "acct-a"}'
assert judge({"repo--k": mine}, True, "login acct-a does not read here " + dq.LOGIN_UNREAD) == 'kept {"forced_off": "acct-a"}'
assert judge({}, True) == "dropped {}", judge({}, True)
assert judge({"repo--k": sib}, True) == "dropped {}", "a same-topic sibling vouches for nothing"
assert judge(None, True) == "refused 3", judge(None, True)
assert judge(None, False) == 'resumed {"login": "acct-a"}', "an attended put is its own word: no store read"
try:
    dq.branch_entry(Home(None), "repo--k", branch, "repo", "the suspended force on login acct-a")
except dq.Refused as x:
    assert x.code == 3 and "did not answer" in str(x), x
print("ok")
PY
check "$(tail -1 "$T/out")" "ok" "a claimed chain finish's pick skips the entry's logins; another by's entry carries none (overhead S12)"

echo "a fix round's handed finish passes the landing switch where its tip's history bears its brief out (framework-overhead S11)"
qreset
TFR=$(mkbranch fixr)
git -C "$T/repo" checkout -q "$BR-fixr"; mkdir -p "$T/repo/docs/handoff"
printf '# fixr — handoff\n\nbuild it\n\n## Fix round 2026-11-14\n\n### 1. a finding left\n' > "$T/repo/docs/handoff/2026-11-02-fixr.md"
git -C "$T/repo" add docs/handoff; git -C "$T/repo" commit -qm "Handoff: the fix round"; TFR=$(git -C "$T/repo" rev-parse HEAD)
FRBLOB=$(git -C "$T/repo" rev-parse "HEAD:docs/handoff/2026-11-02-fixr.md")
printf '\n## Build result\n\ndone\n' >> "$T/repo/docs/handoff/2026-11-02-fixr.md"
git -C "$T/repo" commit -qam "the round notes its result in its brief"; TFR2=$(git -C "$T/repo" rev-parse HEAD)
git -C "$T/repo" checkout -q main
fin fixr "$TFR" "{\"by\": \"handed\", \"rule\": \"C\", \"from\": \"laptop\", \"fix_round\": \"$FRBLOB\"}" "${QL2[@]}" > "$T/out"
check "$?" "0" "a handed finish with fix_round its brief's blob: its rights read"
fin bad1 "$TFR" "{\"by\": \"sweep\", \"rule\": \"A\", \"from\": \"laptop\", \"fix_round\": \"$FRBLOB\"}" "${QL2[@]}" > "$T/out" 2>&1
check "$?:$(grep -c 'fix_round goes with a handed finish' "$T/out")" "2:1" "  fix_round on another launch: refused, said why"
fin bad2 "$TFR" '{"by": "handed", "rule": "C", "from": "laptop", "fix_round": true}' "${QL2[@]}" > "$T/out" 2>&1
check "$?" "2" "  fix_round that is no blob: refused"
cat > "$T/fixr.py" <<'PY'
import importlib.machinery, json, os, sys
from unittest.mock import patch
sys.dont_write_bytecode = True   # AGENTS.md's tree-scan trap: no __pycache__ beside the tools
qb, b, repo, br, tfr, tfr2, blob, plain = sys.argv[1:]
os.environ["DISPATCH_HOST"] = "laptop"
q = importlib.machinery.SourceFileLoader("fq_fixr", qb).load_module()
sys.path.insert(0, b)
af = importlib.machinery.SourceFileLoader("af_fixr", os.path.join(b, "autofinish-run")).load_module()
import handover, vendorhandover
shapes = (("## Build\n## Fix round 2026-11-14\n### 1\n", True), ("## Fix round\n## Next step\n", False),
          ("## Fix round 2026-11-12\nx\n## D-list\n- **D1 — pick**\n", True), ("# fix round\n## 1. a finding\n", False),
          ("## Fix round\n## D1 — pick a road\n", False), ("## Fix round\nfix\n# t — handoff, next\nTask: S4\n", False),
          ("## Fix round\n### D1 — pick\n➤ Answer:\n", False), ("## Fix round\n## D-list\n### D1 — pick\n", False),
          ("## Fix round\n### 1. a finding\n", True),
          ("## Build\n~~~\n## Fix round\n~~~\n", False), ("## Fix round\n````\n```\n````\n## Next step\n", False),
          ("## Build\n````\n```\n## Fix round\n```\n````\n", False), ("## Fix round\n```sh\nx\n```\n", True))
for text, want in shapes:
    assert handover.fix_round(text) is want, (text, want)
print("  ok   handover.fix_round: the last section bar its D-items, CommonMark fences (~~~, longer runs) skipped")
lr_shapes = (
    ("## Fix round 2026-12-18\n\nReview: landing codex 1234567\n", ("codex", "1234567")),
    ("## Fix round 2026-12-18\n\nReview: landing antigravity abcdef123456\n", ("antigravity", "abcdef123456")),
    ("## Fix round 2026-12-18\n\n```text\nReview: landing codex 1234567\n```\n", None),
    ("## Fix round 2026-12-18\n\n~~~\nReview: landing codex 1234567\n~~~\n", None),
    ("## Fix round 2026-12-18\n\nReview: landing codex 1234567\n\n## Next step\nBuild more.\n", None),
    ("## Fix round 2026-12-17\n\nReview: landing codex 1234567\n\n## Fix round 2026-12-18\n\nOrdinary fix.\n", None),
    ("## Fix round 2026-12-17\n\nReview: landing codex 1234567\n\n## Fix round 2026-12-18\n\nReview: landing antigravity 7654321\n",
     ("antigravity", "7654321")),
    ("## Fix round 2026-12-18\n\nReview: landing codex 1234567\n\n## D-list\n- **D1 — x**\n", ("codex", "1234567")),
    ("## Fix round 2026-12-18\n\nOrdinary fix.\n\n## Open feedback\nReview: landing codex 1234567\n", None),
    ("## Fix round 2026-12-18\n\nReview: landing codex 1234567\n\n### Build fix round 2026-12-18\n\nFindings.\n\n## D-list\n- **D1 — Cap park**\n", None),
    ("## Fix round 2026-12-18\n\nReview: landing claude 1234567\n", None),
    ("# Brief\n\nReview: landing codex 1234567\n", None),
)
for text, want in lr_shapes:
    assert handover.landing_review(text) == want, (text, want, handover.landing_review(text))
parked_landing = "## Fix round 2026-12-18\n\nReview: landing codex 1234567\n\n### Build fix round 2026-12-18\n\nFindings.\n\n## D-list\n- **D1 — Cap park**\n"
assert handover.fix_round(parked_landing) is True
assert handover.landing_review(parked_landing) is None
print("  ok   handover.landing_review: codex/antigravity parsed; fenced blocks, Build fix round, later sections, older fix rounds and non-vendors ignored")
digest = "a" * 64
lp_shapes = (
    ("## Fix round 2026-12-18\n\nReview: landing codex 1234567\nReview-patch: %s\n" % digest, ("codex", "1234567", digest)),
    ("## Fix round 2026-12-18\n\nReview: landing codex 1234567\n", ("codex", "1234567", None)),
    ("## Fix round 2026-12-17\n\nReview: landing codex 1234567\nReview-patch: %s\n\n## Fix round 2026-12-18\n\n"
     "Review: landing antigravity 7654321\n" % digest, ("antigravity", "7654321", None)),
    ("## Fix round 2026-12-18\n\nReview: landing codex 1234567\n```\nReview-patch: %s\n```\n" % digest, ("codex", "1234567", None)),
    ("## Fix round 2026-12-18\n\nReview-patch: %s\n" % digest, None),
)
for text, want in lp_shapes:
    assert handover.landing_round(text) == want, (text, want, handover.landing_round(text))
    assert handover.landing_review(text) == (want[:2] if want else None)
print("  ok   handover.landing_round: the last landing round's Review-patch digest, never an older round's or a fenced one")


def entry(tip, fr=blob, branch=br + "-fixr", record=False):
    f = {"by": "handed", "rule": "C", "from": "laptop"}
    if fr:
        f["fix_round"] = fr
    e = {"kind": "finish", "repo": repo, "branch": branch, "tip": tip, "finish": f}
    if record:
        e["build_record"] = {"run": {}}   # the claim's stop past the switch: vendorhandover.receive, stubbed below
    return e


with patch.object(q.common, "autofinish_landings", return_value=None):
    for e, what in ((entry(tfr), "its brief's blob at the tip"),
                    (entry(tfr2), "a round that appended to its brief since: the blob is in the tip's history"),
                    (entry("f" * 40), "a tip this clone has not fetched: left to the claim, which fetches it"),
                    (entry(plain), "a tip with no brief, as a preparation leaves it: left to the claim, which reads the evidence"),
                    (entry(tfr, branch=br + "-other"), "a tip with another topic's brief alone: the same")):
        assert q.eligibility(e, "laptop") is None, (what, q.eligibility(e, "laptop"))
    print("  ok   eligibility, the switch off: eligible on the blob at the tip, after appends to the brief, or a tip not here yet or with no brief of its topic")
    for e, what in ((entry(tfr, fr=None), "no fix_round word"),
                    (entry(tfr, fr="0" * 40), "a blob no commit up to the tip wrote")):
        why = q.eligibility(e, "laptop") or ""
        assert "landing switch is off" in why, (what, why)
    print("  ok     the brief without the word, or a blob its brief at the tip never was: the switch decides")
calls = []


def fake_mine(e):
    row = dict(e, put_at=0)

    def qw(*args):
        calls.append(args)
        return (0, json.dumps(row), "") if args[0] == "mine" else (0, "", "")
    return qw


argv = ["fleet:repo--fixr", "--branch", br + "-fixr", "--repo", repo]
for e, want, what in ((entry(tfr, record=True), "failed", "past the switch, on to the vendor evidence the stand-in stops at"),
                      (entry(tfr2, record=True), "failed", "  …after the round appended to its brief too"),
                      (entry(plain, record=True), "refused", "a word its tip does not bear out: refused on the switch"),
                      (entry(tfr, fr=None, record=True), "refused", "no fix_round word: refused on the switch")):
    calls.clear()
    with patch.object(af, "queue_word", side_effect=fake_mine(e)), \
            patch.object(af.common, "autofinish_landings", return_value=None), \
            patch.object(af, "queued_worktree", return_value=(repo, 0, "")), \
            patch.object(vendorhandover, "receive", side_effect=ValueError("the stand-in stops here")), \
            patch.dict(os.environ, DISPATCH_LABEL="job-fixr"):
        af.queued_main(argv)
    assert calls[-1][0] == want, (what, calls)
    if want == "refused":
        assert any("landing switch is off" in str(c) for c in calls[-1]), calls[-1]
        # a word judged at the claim alone is this host's wait, never the fleet's
        assert ("--skip-hour" in calls[-1]) == bool(e["finish"].get("fix_round")), calls[-1]
    print("  ok     queued_main, the switch off, judged in its worktree: " + what)
PY
python3 "$T/fixr.py" "$QB" "$B" "$T/repo" "$BR" "$TFR" "$TFR2" "$FRBLOB" "$TU" > "$T/out" 2>&1
check "$?" "0" "the fix round's claim (handover.fix_round, eligibility and queued_main)"
cat "$T/out"

echo "claim-start-room: a claimed finish's start that gives up on the start lock goes back to the queue"
# A build Mac, 2026-11-17: `dispatch --start … --queued` met another start's lock for 150 s and exited with its claim still
# held, so the entry sat claimed until the claimer's sweep handed it back as stalled. It goes back now, held only
# until this host's next claim (--start-held: no hour's skip), with the cap's waiting words
qreset
TL=$(mkbranch lk)
git -C "$T/repo" worktree add -q "$T/wt-lk" "$BR-lk" 2>/dev/null
fin lk "$TL" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QL2[@]}" > /dev/null; JL=$(qget repo--lk job)
check "$(qget repo--lk state claimed_by)" "claimed laptop" "a finish claimed here"
sleep 60 & LKH=$!; PIDS+=("$LKH")
SLK="$HL/Caches/run-seed/start.lock"; mkdir -p "$SLK"; echo "$LKH" > "$SLK/pid"
DISPATCH_LOCK_TRIES=2 DISPATCH_LABEL= DISPATCH_LOG="$T/lk.log" "$B/dispatch" --start "/finish $BR-lk --unattended" "$T/wt-lk" "finish · lk" \
  --queued fleet:repo--lk --job "$JL" > "$T/out" 2>&1; check "$?" "1" "  its start meets another start's lock: not started"
cat "$T/out" >> "$T/lk.log"
has "$T/lk.log" "is held for 1 s (another run starting?); the next step waits for a run to end" "  said with the cap's waiting words"
has "$T/lk.log" "the queued finish fleet:repo--lk is queued again" "  and that the claim went back"
check "$(qget repo--lk state claimed_by refused_by)" "queued None {}" "  queued again, claimed by none, no hour's skip here (--start-held)"
check "$(qget repo--lk last_refusal | grep -c 'start.lock is held')" "1" "  its last refusal names the lock"
kill "$LKH" 2>/dev/null; wait "$LKH" 2>/dev/null; rm_own "$SLK"
qreset

echo "the put (overhead-roi S1): a claimed finish's run record carries its entry's put"
# the finish job's DISPATCH_LABEL never reaches this start (autofinish-run's start_env drops it); the claim (--queued) does
TP=$(mkbranch pt)
git -C "$T/repo" worktree add -q "$T/wt-pt" "$BR-pt" 2>/dev/null
fin pt "$TP" "$RIGHTS" "${QL2[@]}" > /dev/null
python3 "$QB" claim "${QL2[@]}" > /dev/null; JP=$(qget repo--pt job); PP=$(qget repo--pt put_at)
check "$(qget repo--pt state)" "claimed" "a finish claimed here"
printf '#!/bin/sh\necho ok\n' > "$T/claude-pt"; chmod +x "$T/claude-pt"   # headless, a stand-in: no screen, no real CLI
DISPATCH_CLAUDE="$T/claude-pt" DISPATCH_LABEL= DISPATCH_PUT_AT="$PP" DISPATCH_LOG="$T/pt.log" "$B/dispatch" --start "/finish $BR-pt --unattended" \
  "$T/wt-pt" "finish · pt" --headless --queued fleet:repo--pt --job "$JP" > "$T/out" 2>&1 || { echo "  dispatch --start said:"; sed 's/^/    /' "$T/out"; }
check "$(python3 -c 'import glob, json, sys
for f in glob.glob(sys.argv[1] + "/*.json"):
    d = json.load(open(f))
    if d.get("queue") == "fleet:repo--pt":
        print(d.get("put_at") == int(float(sys.argv[2])), type(d.get("put_at")).__name__)' "$HL/Logs/claude-weekly/run-seed-runs" "$PP")" "True int" \
  "  its record keeps the entry's put_at, with no DISPATCH_LABEL (the claim stands for it)"
qreset

echo "a remote-less clone's finish tombstone (github-optional S4): spent once its local branch moves on or goes"
git init -q -b main "$T/tomb-none"; git -C "$T/tomb-none" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$T/tomb-none" branch claude/laptop/2026-11-25-solo
cat > "$T/tomb.py" <<'TOMB'
import importlib.machinery, subprocess, sys
sys.dont_write_bytecode = True
q = importlib.machinery.SourceFileLoader("dq_tomb", sys.argv[1]).load_module()
r, b = sys.argv[2], "claude/laptop/2026-11-25-solo"
tip = subprocess.run(["git", "-C", r, "rev-parse", b], capture_output=True, text=True).stdout.strip()
e = {"repo": r, "branch": b, "tip": tip}
kept = q.tomb_spent(e)
other = q.tomb_spent(dict(e, ran_on="otherhost", tip="0" * 40))
subprocess.run(["git", "-C", r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "on"], check=True)
subprocess.run(["git", "-C", r, "branch", "-f", b, "main"], check=True)
moved = q.tomb_spent(e)
subprocess.run(["git", "-C", r, "branch", "-D", "-q", b], check=True)
gone = q.tomb_spent(e)
real = q.git_in
q.git_in = lambda wt, *a, **k: (124, "") if a[:1] == ("rev-parse",) else real(wt, *a, **k)
faulted = q.tomb_spent(e)
q.git_in = real
# the requeue on the same clone: no origin to ask, so its owed op waits for nothing and the hand road asks nothing
subprocess.run(["git", "-C", r, "branch", b, "main"], check=True)
w = q.hold_waits({"key": "k", "hold": {"wt": r, "branch": b, "tip": tip, "pid": None}})
print(kept, moved, gone, other, faulted, q.no_origin(r), w)
TOMB
check "$(python3 "$T/tomb.py" "$B/dispatch-queue" "$T/tomb-none")" "False True True False False True None" \
  "  kept while the local branch is at its tip; spent once it moved on, and once it is gone (no origin to ask); another host's kept; a read that timed out keeps it; a requeue's hold there waits on no origin"
# the forge as dispatch reads it (the finish review, 2026-11-26): `"forge": "none"` on main beside an origin is none to
# the requeue and the tombstone too, and a clone whose remotes hold no origin is GitHub's road, as dispatch flips it
git init -q -b main "$T/tomb-nor"; mkdir -p "$T/tomb-nor/.claude"; echo '{"forge": "none"}' > "$T/tomb-nor/.claude/workflow.json"
git -C "$T/tomb-nor" add .claude; git -C "$T/tomb-nor" -c user.email=t@t -c user.name=t commit -q -m init
git -C "$T/tomb-nor" branch claude/laptop/2026-11-25-solo
git init -q --bare "$T/tomb-nor-origin.git"; git -C "$T/tomb-nor" remote add origin "$T/tomb-nor-origin.git"
git init -q -b main "$T/tomb-up"; git -C "$T/tomb-up" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$T/tomb-up" remote add upstream "$T/tomb-nor-origin.git"
cat > "$T/tomb2.py" <<'TOMB'
import importlib.machinery, subprocess, sys
sys.dont_write_bytecode = True
q = importlib.machinery.SourceFileLoader("dq_tomb2", sys.argv[1]).load_module()
nor, up, b = sys.argv[2], sys.argv[3], "claude/laptop/2026-11-25-solo"
tip = subprocess.run(["git", "-C", nor, "rev-parse", b], capture_output=True, text=True).stdout.strip()
pin = q.none_pin({"host": "", "pin_kind": "", "prefer": ""}, nor, "laptop")
free = q.none_pin({"host": "", "pin_kind": "", "prefer": ""}, up, "laptop")
print(q.no_origin(nor), q.tomb_spent({"repo": nor, "branch": b, "tip": tip}), q.no_origin(up),
      pin["host"], pin["pin_kind"], "forge none" in pin.get("pin_why", ""), repr(free["host"]))
TOMB
check "$(python3 "$T/tomb2.py" "$B/dispatch-queue" "$T/tomb-nor" "$T/tomb-up")" "True False False laptop typed True ''" \
  "  forge none set on main beside an origin: none to the requeue (its record's put pinned here) and the tombstone kept while the local branch holds its tip; an upstream-only clone is origin's road, unpinned"
# the other readers of "is the branch still there" (the finish review's round 2): a relayed entry, a dead one's re-put and a
# resume's fallback on forge none read the local branch, never origin's empty answer; autofinish reads an upstream-only
# clone as dispatch does (GitHub's rule), so no finish is put there as none
cat > "$T/tomb3.py" <<'TOMB'
import importlib.machinery, os, subprocess, sys
sys.dont_write_bytecode = True
q = importlib.machinery.SourceFileLoader("dq_tomb3", sys.argv[1]).load_module()
nor, up, b = sys.argv[2], sys.argv[3], "claude/laptop/2026-11-25-solo"
g = lambda *a: subprocess.run(["git", "-C", nor, "-c", "user.email=t@t", "-c", "user.name=t", *a], check=True, capture_output=True)
rel = {"repo": nor, "branch": b, "relayed_at": q.now(), "ran_on": ""}
kept = q.relayed_spent(rel, q.host_name(), q.now())
open_ = q.local_judge(nor, b)[0]
g("checkout", "-q", b); g("commit", "-q", "--allow-empty", "-m", "work"); g("checkout", "-q", "main")
ahead = q.local_judge(nor, b)[0]
g("merge", "-q", "--ff-only", b)
landed = q.local_judge(nor, b)[0]
q.records = lambda: []
fb, _ = q.resume_fallback(nor, b, "laptop", q.now(), [], "id1", "", False)
g("branch", "-q", "-D", b)
gone_rel = q.relayed_spent(rel, q.host_name(), q.now())
gone = q.local_judge(nor, b)[0]
af = importlib.machinery.SourceFileLoader("af_tomb3", os.path.join(os.path.dirname(sys.argv[1]), "autofinish")).load_module()
os.environ.pop("AUTOFINISH_GITHUB", None)
print(kept, open_, ahead, landed, fb["host"], fb["pin_kind"], gone_rel, gone, af.forge_of(up), af.forge_of(nor))
TOMB
check "$(python3 "$T/tomb3.py" "$B/dispatch-queue" "$T/tomb-nor" "$T/tomb-up")" \
  "None landed open landed laptop typed its local branch is gone (forge none) gone github none" \
  "  forge none: a relayed entry kept while its local branch lives, spent once it is gone; a dead entry judged on local refs (held by main: landed, ahead: open, no branch: gone); a resume's fallback pinned here; an upstream-only clone is GitHub's rule to autofinish"

echo "a claimed finish refused for a reason no wait fixes ends at its first claim; a wait's refusal still goes back (finish-refusal-loop)"
# the shape a fleet entry looped on 2,053 times: a chain finish put here, its tip's last run here ended never-started at
# never-started (a session that never replied), so chain_refusal says "no chain relaunch" at every claim
qreset
TV=$(mkbranch vp)
git -C "$T/repo" worktree add -q "$T/wt-vp" "$BR-vp" 2>/dev/null
GV=$(git -C "$T/wt-vp" rev-parse --absolute-git-dir); mkdir -p "$GV/claude"
cat > "$T/never.py" <<'PY'
import json, sys
st, tip = sys.argv[1:3]
json.dump({"started": "2026-11-19T10:00:00-08:00", "session": "s-vp", "tip": tip, "by": "chain", "rule": "C",
           "window": "finish · vp", "account": "acct-pro", "ended": "2026-11-19T10:05:00-08:00",
           "outcome": "never-started", "pr": None, "gate": "never-started", "queue": "fleet:repo--vp"}, open(st, "w"))
PY
python3 "$T/never.py" "$GV/claude/autofinish.json" "$TV"
fin vp "$TV" '{"by": "chain", "rule": "C", "from": "laptop"}' "${QL2[@]}" > /dev/null; check "$?" "0" "a chain finish of the never-started tip: put"
python3 "$QB" claim "${QL2[@]}" > /dev/null; check "$(claimed_by vp)" "claimed laptop" "  claimed by the host that put it"
JV=$(qget repo--vp job); rm -f "$T/start.args"
DISPATCH_LABEL="$JV" AUTOFINISH_DISPATCH="$T/dispatch-start" AUTOFINISH_END_WARM=true \
  AUTOFINISH_API_STUB="$T/api_stub.py" PICKUP_PRS="$T/none.json" AUTOFINISH_VERDICT_S=10 \
  "$B/dispatch" "$BR-vp" --repo "$T/repo" --finish --from-queue fleet:repo--vp > "$T/out" 2>&1
has "$T/out" "ended never-started at never-started, not stopped by the network — no chain relaunch" "  refused by chain_refusal"
has "$T/out" "refused for good on tip ${TV:0:7} (a new commit on the branch is put afresh" "  naming the tip and the move, first"
check "$([ -f "$T/start.args" ] && echo started || echo none)" "none" "  nothing started"
check "$(qget repo--vp state outcome)" "ended failed" "  its entry ended at the first claim, never handed back queued"
has "$QL" '"card": "queue-failed"' "  with its card"
python3 "$QB" claim "${QL2[@]}" > /dev/null; python3 "$QB" claim "${QB2[@]}" > /dev/null
check "$(qget repo--vp state)" "ended" "  no host claims it again on that tip"
fin vp "$TV" '{"by": "chain", "rule": "C", "from": "laptop"}' "${QL2[@]}" > /dev/null; check "$?" "3" "  the tick's next chain put of that tip: refused by its tombstone"
git -C "$T/wt-vp" commit -q --allow-empty -m "a new commit"; git -C "$T/wt-vp" push -q origin "$BR-vp" 2>/dev/null
TV2=$(git -C "$T/wt-vp" rev-parse HEAD)
check "$(git --git-dir="$T/origin.git" rev-parse "$BR-vp") $([ "$TV2" != "$TV" ] && echo new)" "$TV2 new" "  a new tip pushed to the branch"
fin vp "$TV2" "$RIGHTS" "${QL2[@]}" > /dev/null; check "$?" "0" "a new tip on the branch: put"
python3 "$QB" claim "${QB2[@]}" > /dev/null; check "$(claimed_by vp)" "claimed buildbox" "  and claimed again"
check "$(qget repo--vp tip)" "$TV2" "  at the new tip"
# the rule itself: every chain_refusal word but "has not ended" holds for the tip; a wait's refusal hands it back
python3 - "$B" "$T/wt-vp" "$BR-vp" "$TV" "$T/repo" <<'PY' > "$T/out"
import importlib.machinery, json, os, sys
from unittest.mock import patch
b, wt, branch, tip, repo = sys.argv[1:]
sys.path.insert(0, b)
af = importlib.machinery.SourceFileLoader("af_for_tip", os.path.join(b, "autofinish-run")).load_module()
t = af.Tree(wt)
t.tip = tip
never = {"tip": tip, "session": "s-vp", "ended": "x", "outcome": "never-started", "gate": "never-started"}
why = af.chain_refusal(t, never)
assert "no chain relaunch" in why and why.for_tip and why.rc == 3, (why, getattr(why, "for_tip", None))
assert af.chain_refusal(t, dict(never, tip="b" * 40)).for_tip
live = af.chain_refusal(t, dict(never, ended=None))
assert "has not ended" in live and not getattr(live, "for_tip", False), live
# a run still going on an earlier tip may yet end on this one: a wait, never the tip-bound "last run was on"
live_other = af.chain_refusal(t, dict(never, tip="b" * 40, ended=None))
assert "has not ended" in live_other and not getattr(live_other, "for_tip", False), live_other
stop = {"tip": tip, "session": "s-st", "ended": "x", "outcome": "stopped", "gate": "no-landing"}
with patch.object(af, "last_stop", return_value="no-landing a review finding"):
    assert af.chain_refusal(t, stop).for_tip
with patch.object(af, "last_stop", return_value="no-landing API Error: Connection error."), \
        patch.object(af, "chain_spent", return_value=["s1", "s2"]):
    assert "raised, not retried" in af.chain_refusal(t, stop) and af.chain_refusal(t, stop).for_tip
# refuse() keeps the mark through its one-line copy, which queued_main reads as args.refused_why
args = af.argparse.Namespace(by="chain", road=None, dry=True, rule="C", sent=False)
af.refuse(t, args, why)
assert getattr(args.refused_why, "for_tip", False), args.refused_why
# final where this host put it; a claim of another host's put judged its own record, not the put's: handed back
assert af.claim_final(3, False, "chain", args.refused_why) and not af.claim_final(3, True, "chain", args.refused_why)
calls = []
def go(rc, refused):
    calls.clear()
    row = {"branch": branch, "tip": tip, "repo": repo, "put_at": 0, "finish": {"by": "chain", "rule": "C", "from": "laptop"}}
    qw = lambda *a: (calls.append(a) or (0, json.dumps(row), "")) if a[0] == "mine" else (calls.append(a) or (0, "", ""))
    def run(a):
        a.refused_why = refused
        return rc
    with patch.object(af, "queue_word", side_effect=qw), patch.object(af, "queued_worktree", return_value=(wt, 0, "")), \
            patch.object(af, "run_main", side_effect=run), patch.dict(os.environ, DISPATCH_LABEL="job-vp"):
        af.queued_main(["fleet:repo--vp", "--branch", branch, "--repo", repo])
    return calls[-1]
assert go(3, args.refused_why)[0] == "failed", calls
assert calls[-1][calls[-1].index("--why") + 1].startswith("refused for good on tip %s (" % tip[:7]), calls
def go_sent(refused):
    calls.clear()
    row = {"branch": branch, "tip": tip, "repo": repo, "put_at": 0, "finish": {"by": "chain", "rule": "C", "from": "buildbox"}}
    qw = lambda *a: (calls.append(a) or (0, json.dumps(row), "")) if a[0] == "mine" else (calls.append(a) or (0, "", ""))
    def run(a):
        a.refused_why = refused
        return 3
    with patch.object(af, "queue_word", side_effect=qw), patch.object(af, "queued_worktree", return_value=(wt, 0, "")), \
            patch.object(af, "run_main", side_effect=run), patch.dict(os.environ, DISPATCH_LABEL="job-vp", AUTOFINISH_HOST="laptop"):
        af.queued_main(["fleet:repo--vp", "--branch", branch, "--repo", repo])
    return calls[-1]
assert go_sent(args.refused_why)[0] == "refused", calls
assert go(3, af.Refusal("a run on this tip started now (session s1) has not ended"))[0] == "refused", calls
assert go(5, "dispatch refused: the run cap (3 runs) — the next step waits for a run to end")[0] == "refused", calls
assert go(3, "a lock in use: another start under way")[0] == "refused", calls
print("ok")
PY
check "$(tail -1 "$T/out")" "ok" "chain_refusal's tip-bound words end the claim, its wait and the run cap hand it back"

echo "finish-over-park: a typed attended /finish takes a cap-parked build; unattended/other --by stays busy parked; rc 3 busy is refused, not unconfirmed; cancel removes parked entries"
qreset
TFOP=$(mkbranch fop)
git -C "$T/repo" worktree add -q "$T/wt-fop" "$BR-fop" 2>/dev/null
seed_cap_park() {   # TOPIC [STATE] [held]: put a cap-parked ledger vendor build entry into the fleet queue (held: its
  # worktree on buildbox holds what origin lacks, park_budget's held pin)
  python3 -B - "$QB" "$T/repo" "$BR-$1" "${2:-parked}" "${3:-}" <<'PY'
import importlib.machinery, importlib.util, sys, time
ld = importlib.machinery.SourceFileLoader("dq_fop", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
repo, branch, st_name, held = sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
k = q.key_of(repo, branch)
t = int(time.time())
e = {
    "id": "e-fop-%d" % t, "job_id": "job-fop", "key": k, "repo": q.repo_word(repo),
    "branch": branch, "topic": q.topic_of(branch), "priority": "normal", "needs": ["keep"],
    "host": "", "pin_kind": "", "prefer": "", "confined": False, "state": st_name,
    "queued_at": t - 200, "event_at": t - 200, "put_at": t - 200, "by": "s-build", "from": "laptop",
    "waiter": "", "attempts": 2, "lease_n": 1, "step": 1, "step_since": 0,
    "history": [{"i": 0, "cls": "host", "host": "buildbox", "outcome": "failed", "step": 1}],
    "session": "", "args": [], "env": {}, "mode": "default", "account": "",
    "outcome": "cap", "ended_at": t - 10,
}
if st_name == "parked":
    e["park"] = {"reason": "its vendor build ended cap: 2 rounds left", "cls": "person", "code": "vendor cap", "at": t - 10, "by": "buildbox", "wake": None}
if held:
    e.update(host="buildbox", pinned_why="its worktree there holds 2 commits origin lacks")
st = q.store_of("fleet")
st.do([{"op": "remove", "key": k}], "test reset", defer=False)
q._FRESH.clear()
r = st.do([{"op": "put", "key": k, "entry": e}], "test seed cap park", defer=False)
assert r == ["queued"], r
PY
  check "$?" "0" "  (the cap park seeded)"
}
# 1. attended --by typed dry run carries --person; --by override and unattended do not
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C --dry > "$T/out" 2>&1; check "$?" "0" "attended --by typed --dry: exit 0"
has "$T/out" " --person" "  carries --person in the queue-finish put"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-ov \
  "$B/autofinish-run" "$T/wt-fop" --by override --rule C --dry > "$T/out" 2>&1; check "$?" "0" "attended --by override --dry: exit 0"
hasnt "$T/out" " --person" "  other --by never carries --person"
CLAUDE_UNATTENDED=dispatch DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C --dry > "$T/out" 2>&1; check "$?" "0" "unattended --by typed --dry: exit 0"
hasnt "$T/out" " --person" "  unattended --by typed never carries --person"
SKIPPER_SCOPE=dock DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C --dry > "$T/out" 2>&1; check "$?" "0" "skipper --by typed --dry: exit 0"
hasnt "$T/out" " --person" "  SKIPPER_SCOPE --by typed never carries --person"

# 2. unattended --by typed and attended --by override over a cap park stay busy parked, exit 3 (not unconfirmed exit 0), printing the queue's reason + next step
seed_cap_park fop
CLAUDE_UNATTENDED=dispatch DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "3" "unattended --by typed over cap park: refused exit 3 (not unconfirmed exit 0)"
has "$T/out" "busy parked: its vendor build ended cap: 2 rounds left" "  prints the queue's busy parked reason word for word"
has "$T/out" "--cancel" "  prints the exact cancel next step"
hasnt "$T/out" "not confirmed" "  never says not confirmed"
check "$(qget repo--fop state)" "parked" "  parked entry stays untouched"

DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-ov \
  "$B/autofinish-run" "$T/wt-fop" --by override --rule C > "$T/out" 2>&1; check "$?" "3" "attended --by override over cap park: refused exit 3"
has "$T/out" "busy parked: its vendor build ended cap: 2 rounds left" "  prints the queue's busy parked reason word for word"
hasnt "$T/out" "not confirmed" "  never says not confirmed"
check "$(qget repo--fop state)" "parked" "  parked entry stays untouched"

# 3. attended --by typed over the same cap park replaces it cleanly
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "attended --by typed over cap park: replaced, exit 0"
check "$(qget repo--fop state kind park)" "queued finish None" "  entry is now a queued finish with its park cleared"

# 3b. a park whose work is held on another host (a held pin) stays: the typed /finish is held, exit 0, never run here
qreset
seed_cap_park fop parked held
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "attended --by typed over a park holding work on buildbox: held, exit 0"
has "$T/out" "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "  says where the work is held"
has "$T/out" "/finish on buildbox" "  names the host to finish on"
check "$(qget repo--fop state host)" "parked buildbox" "  the park and its held pin stay"

# 3c. lander-put-unread (logbook #2842): put_once waits put_bound(t) (inside timed callers' kill deadlines, never
# less than VERDICT_FLOOR, never OutOfTime when the start's budget is already spent), claims PUT_STATE and spawns a
# detached put-watch supervisor before waiting, so real exit codes and separate stdout/stderr are kept and settled
# under flock even if a caller kills autofinish-run
GFOP=$(git -C "$T/wt-fop" rev-parse --absolute-git-dir)
AF_PUT_LOG="$HL/Logs/claude-weekly/autofinish-2026-12-19.log"
rm -f "$GFOP/claude/autofinish-put.json" "$GFOP/claude"/autofinish-put-*.out "$GFOP/claude"/autofinish-put-*.err "$GFOP/claude"/autofinish-put-*.rc "$AF_PUT_LOG"
# in-process: an already-spent start budget (deadline in the past) still waits its floor onto the real held park, and
# the refusal reaches the caller or, past the floor, the put record and the log
AUTOFINISH_DAY=2026-12-19 python3 -B - "$B/autofinish-run" "$T/wt-fop" "$GFOP/claude/autofinish-put.json" <<'PY' > "$T/out" 2>&1
import importlib.machinery, importlib.util, json, os, sys, time, types
ld = importlib.machinery.SourceFileLoader("afr_put", sys.argv[1])
af = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(af)
t = af.Tree(sys.argv[2])
# put_bound stays inside timed callers' kill deadlines when budget remains, and never jumps past them when nearly
# spent (monotonic down to VERDICT_FLOOR, as verdict_bound)
t.budget, t.deadline = 40.0, time.time() + 20.0
b_typed = af.put_bound(t)
assert 21.0 <= b_typed <= 24.0, b_typed
t.budget, t.deadline = 110.0, time.time() + 100.0
b_sweep = af.put_bound(t)
assert 106.0 <= b_sweep <= 109.0, b_sweep
t.budget, t.reserve, t.deadline = 40.0, 6, time.time() - 60   # already spent before put_once
assert af.put_bound(t) == min(af.PUT_S, af.VERDICT_FLOOR), af.put_bound(t)
t.deadline = time.time() - 3 + 1.4   # 1.4 s left of the typed margin: that, never a larger floor
assert 1.0 <= af.put_bound(t) <= 1.4, af.put_bound(t)
t.deadline = time.time() - 3 + 0.5   # 0.5 s left: the floor, 1 s, as verdict_bound
assert af.put_bound(t) == af.VERDICT_FLOOR == af.verdict_bound(t), (af.put_bound(t), af.verdict_bound(t))
t.deadline = time.time() - 60
t.warm_ended = True
t.ladder = (None, None, False, None)
t.asked = ("typed", True, None)
args = types.SimpleNamespace(on=None, by="typed", rule="C", merge=True, hold=False, digest=None,
                             priority="high", session="s-typed", dry=False)
rc = af.enqueue(t, args, "typed", "")
assert rc == 0, rc
deadline = time.monotonic() + 60   # past the floor the supervisor settles the record on its own
while True:
    rec = json.load(open(sys.argv[3]))
    if rec.get("status") != "pending" or time.monotonic() > deadline:
        break
    time.sleep(0.05)
assert rec.get("caller_pid") == os.getpid() and rec.get("pid"), rec
want = "busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)"
assert rec["status"] == "refused", rec
assert rec["answer"] == "refused: " + want, rec
assert rec["why"] == want, rec
assert rec["rc"] == 3, rec
assert os.path.isfile(rec["output"]) and want in open(rec["output"]).read(), rec
# read_put_state leaves pid=None pending untouched (never settles pre-spawn record as unconfirmed)
af.write_put_state(t.state_dir, dict(id="pre-spawn", at="2026-12-19T00:00:00Z", repo=t.repo, branch=t.branch,
                                     tip=t.tip, by="typed", session="s-typed", pid=None, output=rec["output"],
                                     status="pending", answer="pending"))
assert af.read_put_state(t)["status"] == "pending"
# read_put_state settles a dead real PID from its kept output + rc_file; older expect_id cannot clobber a newer put
af.write_put_state(t.state_dir, dict(id="settled-by-reader", at="2026-12-19T00:00:00Z", repo=t.repo, branch=t.branch,
                                     tip=t.tip, by="typed", session="s-typed", pid=999999999, output=rec["output"],
                                     rc_file=rec.get("rc_file"), status="pending", answer="pending"))
assert af.write_put_state(t.state_dir, dict(id="stale-old", status="queued", answer="queued"),
                          expect_id="stale-old") is False
settled = af.read_put_state(t)
assert settled["status"] == "refused" and settled["answer"] == "refused: " + want and settled["rc"] == 3, settled
# put_verdict & parse_put_json: unconfirmed exits (4, 5, signal, unknown rc non-JSON) never become refused/queued,
# and trailing stderr lines after JSON never break a succeeded put
assert af.put_verdict(4, "", err="dispatch-queue: Torn write")[0] == "unconfirmed"
assert af.put_verdict(None, "dispatch-queue: Torn write")[0] == "unconfirmed"
assert af.put_verdict(4, "dispatch-queue: local_fallback_put unconfirmed")[0] == "unconfirmed"
assert af.put_verdict(5, "Traceback\nRuntimeError: boom")[0] == "unconfirmed"
assert af.put_verdict(None, "Traceback\nRuntimeError: boom")[0] == "unconfirmed"
assert af.put_verdict(-9, "", err="DeprecationWarning: x")[0] == "unconfirmed"
assert af.put_verdict(None, "", err="DeprecationWarning: x")[0] == "unconfirmed"
assert af.put_verdict(5, '{"qid":"fleet:x","result":"queued"}\n')[0] == "unconfirmed"
assert af.put_verdict(0, '{"qid":"fleet:x","result":"queued"}\nException ignored in: <_io.TextIOWrapper>\n')[:2] == ("queued", "queued")
assert af.put_verdict(None, '{"qid":"fleet:x","result":"queued"}')[:2] == ("queued", "queued")
assert af.put_verdict(None, '{"qid":"fleet:x","result":"queued"}', err="RuntimeError: crash")[0] == "unconfirmed"
assert af.put_verdict(None, '{"qid":"fleet:x","result":"ran aaaaaaa: landed"}')[0] == "landed"
assert af.put_verdict(None, '{"qid":"fleet:x","result":"busy parked: x","offline":"down"}')[0] == "unconfirmed"
print("spent-budget-ok")
PY
check "$?" "0" "lander-put-unread: spent start budget putting onto a held park waits its own bound (exit 0, sees refusal)"
said=no
if grep -qF "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "$T/out" \
   || grep -qF "its answer goes to $GFOP/claude/autofinish-put.json" "$T/out"; then said=yes; fi
check "$said" "yes" "  says the held-park refusal, or past its floor where the answer goes"
has "$T/out" "spent-budget-ok" "  keeps output, verifies put_bound, lock, read_put_state and put_verdict classifications"
has "$AF_PUT_LOG" " — refused: busy parked: its vendor build ended cap: 2 rounds left" "  and logs the held-park refusal, by the caller or the supervisor"

# the fix round's edges (2026-12-20): ps that fails with a message falls back to the kernel; a sibling put never takes
# a settled put's files from its caller (they age out); a superseded supervisor still logs; put-watch keeps a spawn
# error and its own rc, which the record reads as no put made
PUTU="$T/put-unit"; mkdir -p "$PUTU"
AUTOFINISH_DAY=2026-12-19 python3 -B - "$B/autofinish-run" "$PUTU" "$AF_PUT_LOG" <<'PY' > "$T/out" 2>&1
import importlib.machinery, importlib.util, json, os, subprocess, sys, time
ld = importlib.machinery.SourceFileLoader("afr_put_unit", sys.argv[1])
af = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(af)
sd, log_path = sys.argv[2], sys.argv[3]
# a dead pid is dead even when ps fails with a message (a sandbox's /proc): the kernel is asked
dead = subprocess.Popen([sys.executable, "-c", "pass"]); dead.wait()
real_run = af.subprocess.run
af.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(["ps"], 1, "", "ps: cannot access /proc\n")
try:
    assert af._put_pid_alive(dead.pid) is False
    assert af._put_pid_alive(os.getpid()) is True
finally:
    af.subprocess.run = real_run
# a blank ps read with exit 0 (a loaded Mac's) is no evidence: the kernel answers, alive or dead
af.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(["ps"], 0, "", "")
try:
    assert af._put_pid_alive(os.getpid()) is True
    assert af._put_pid_alive(dead.pid) is False
finally:
    af.subprocess.run = real_run
# a timed caller's last lock waits its bound, never a settle's whole length
import fcntl
lk = os.open(os.path.join(sd, af.PUT_LOCK), os.O_CREAT | os.O_RDWR, 0o644)
fcntl.flock(lk, fcntl.LOCK_EX)
t0 = time.monotonic()
with af._put_lock(sd, wait=0.3) as held:
    assert held is False
assert time.monotonic() - t0 < 5
fcntl.flock(lk, fcntl.LOCK_UN); os.close(lk)
with af._put_lock(sd, wait=0.3) as held:
    assert held is True
# put_sweep keeps what PUT_STATE names and a fresh sibling's files; removes old unreferenced ones
names = {n: os.path.join(sd, "autofinish-put-%s" % n) for n in ("cur.out", "sib.out", "sib.rc", "old.out", "old.rc.77")}
for path in names.values():
    open(path, "w").write("x\n")
old = time.time() - af.PUT_KEEP_S - 60
for n in ("cur.out", "old.out", "old.rc.77"):
    os.utime(names[n], (old, old))
af.write_put_state(sd, {"id": "cur", "status": "pending", "output": names["cur.out"]})
with af._put_lock(sd):
    af.put_sweep(sd)
left = sorted(n for n in names if os.path.exists(names[n]))
assert left == ["cur.out", "sib.out", "sib.rc"], left
# a supervisor whose put a sibling superseded keeps its answer in the log, and leaves the sibling's record
base = {"id": "older", "repo": "r", "branch": "b-super", "tip": "abcdef0", "by": "typed"}
assert af.settle_put_record(sd, base, rc=3, said='{"result": "busy parked: x"}\n', err="",
                            caller_pid=os.getpid()) is None
assert json.load(open(os.path.join(sd, af.PUT_STATE)))["id"] == "cur"
assert "b-super put tip=abcdef0 by=typed — refused: busy parked: x" in open(log_path).read()
# dispatch that cannot start: put-watch writes the error and PUT_SPAWN_RC; the record says no put was made
assert af.put_verdict(af.PUT_SPAWN_RC, "", err="[Errno 2] gone")[:2] == ("refused", "refused: could not start the put: [Errno 2] gone")
pb = {"id": "spawn", "repo": "r", "branch": "b-spawn", "tip": "abcdef0", "by": "typed",
      "output": os.path.join(sd, "autofinish-put-spawn.out"), "stderr": os.path.join(sd, "autofinish-put-spawn.err"),
      "rc_file": os.path.join(sd, "autofinish-put-spawn.rc")}
af.write_put_state(sd, dict(pb, pid=None, status="pending", answer="pending"))
spec = {"state_dir": sd, "base": pb, "cmd": [os.path.join(sd, "no-such-dispatch")], "cwd": sd,
        "caller_pid": os.getpid(), "caller_start": af._put_proc_start(os.getpid())}
env = dict(os.environ, AUTOFINISH_PUT_WATCH=json.dumps(spec))
assert subprocess.run([sys.executable, sys.argv[1], "put-watch"], env=env, stdin=subprocess.DEVNULL,
                      timeout=60).returncode == 0
assert open(pb["rc_file"]).read().strip() == str(af.PUT_SPAWN_RC)
assert "No such file" in open(pb["stderr"]).read()
rec = json.load(open(os.path.join(sd, af.PUT_STATE)))
assert rec["status"] == "refused" and rec["answer"].startswith("refused: could not start the put: "), rec
# the record follows enqueue's rule: JSON beside exit 6, or a qid beside a non-zero exit but a stated rc 3, may stand
assert af.put_verdict(6, '{"result":"busy parked: x"}')[0] == "unconfirmed"
assert af.put_verdict(6, '{"result":"queued"}')[0] == "unconfirmed"
assert af.put_verdict(1, '{"qid":"fleet:a","result":"busy queued"}')[0] == "unconfirmed"
assert af.put_verdict(1, '{"qid":"fleet:a","result":"busy landing (x)"}')[0] == "unconfirmed"
assert af.put_verdict(3, '{"qid":"fleet:a","result":"busy parked: x"}')[:2] == ("refused", "refused: busy parked: x")
assert af.put_verdict(6, "", err="dispatch-queue: not queued")[0] == "refused"
# a dispatch-rc that does not read (a fast-forward mid-rewrite) is a blank start, never a crash
real_load = af.load_bin
def torn(name):
    raise SyntaxError("torn")
af.load_bin = torn
try:
    assert af._put_proc_start(os.getpid()) == ""
finally:
    af.load_bin = real_load
# a put-watch that never started (a torn autofinish-run) made no put: put_detached says so, for the direct road
import types as _types
real_file = af.__file__
af.__file__ = os.path.join(sd, "no-such-autofinish-run")
try:
    dt = _types.SimpleNamespace(state_dir=sd, repo="r", branch="b-torn", tip="abcdef0", path=sd, session="s-torn")
    r, d = af.put_detached(dt, _types.SimpleNamespace(by="typed"), ["true"], dict(os.environ))
finally:
    af.__file__ = real_file
assert r is None and d.get("_direct") is True, (r, d)
rec = json.load(open(os.path.join(sd, af.PUT_STATE)))
assert rec["status"] == "refused" and "did not start" in rec["answer"], rec
print("put-edges-ok")
PY
check "$?" "0" "lander-put-unread: ps fallback, aged sweep, superseded log and spawn error each keep the put's answer"
has "$T/out" "put-edges-ok" "  every edge case ran"

# background put past PUT_S: exits 0 (not confirmed), then supervisor captures real rc=3, logs before publishing PUT_STATE
rm -f "$T/bg-started" "$T/bg-go" "$GFOP/claude/autofinish-put.json" "$AF_PUT_LOG"
cat > "$T/dispatch-bg-held" <<SH
#!/bin/sh
: > "$T/bg-started"
i=0
while [ "\$i" -lt 1200 ] && [ ! -f "$T/bg-go" ]; do sleep 0.05; i=\$((i + 1)); done
printf '%s\\n' '{"qid": "fleet:repo--fop", "result": "busy parked: its build completion could not be proved (its work is held on buildbox, which origin lacks)"}'
exit 3
SH
chmod +x "$T/dispatch-bg-held"
AUTOFINISH_DAY=2026-12-19 AUTOFINISH_PUT_S=0.5 DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true \
  CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-bg-held" \
  "$B/autofinish-run" "$T/wt-fop" --merge --by typed --priority high --rule C > "$T/out" 2>&1
check "$?" "0" "lander-put-unread: background put past PUT_S exits 0 (no new non-zero exit)"
has "$T/out" "not confirmed: the queue took longer than 0.5 s to answer, and the put goes on" "  says it timed out past its own bound"
has "$T/out" "autofinish-put.json" "  points caller at the state put record"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["status"], d["answer"])' "$GFOP/claude/autofinish-put.json")" \
  "pending pending" "  records pending while the detached supervisor still runs"
: > "$T/bg-go"
python3 -B - "$GFOP/claude/autofinish-put.json" "$AF_PUT_LOG" <<'PY' > "$T/out" 2>&1
import json, os, sys, time
path, log_path = sys.argv[1], sys.argv[2]
deadline = time.monotonic() + 60
rec = {}
while time.monotonic() < deadline:
    try:
        rec = json.load(open(path))
        if rec.get("status") != "pending":
            break
    except (OSError, ValueError):
        pass
    time.sleep(0.05)
want = "busy parked: its build completion could not be proved (its work is held on buildbox, which origin lacks)"
assert rec.get("status") == "refused", rec
assert rec.get("answer") == "refused: " + want, rec
assert rec.get("why") == want, rec
assert rec.get("rc") == 3, rec
assert rec.get("qid") == "fleet:repo--fop", rec
assert os.path.isfile(rec.get("output", "")) and want in open(rec["output"]).read(), rec
# log was written under lock BEFORE PUT_STATE published, so it is already present on disk
assert os.path.isfile(log_path) and ("refused: " + want) in open(log_path).read(), open(log_path).read() if os.path.isfile(log_path) else "missing"
print("bg-refused-ok")
PY
check "$?" "0" "  once the background child finishes, autofinish-put.json settles to refused: <why> (rc=3) with log written first"

# background put exiting 5 after JSON (post-JSON crash) and exiting 4 (Torn stderr) settle as unconfirmed, never queued/refused
rm -f "$T/bg-started" "$T/bg-go" "$GFOP/claude/autofinish-put.json" "$AF_PUT_LOG"
cat > "$T/dispatch-bg-crash5" <<SH
#!/bin/sh
: > "$T/bg-started"
i=0
while [ "\$i" -lt 1200 ] && [ ! -f "$T/bg-go" ]; do sleep 0.05; i=\$((i + 1)); done
printf '%s\\n' '{"qid": "fleet:repo--fop", "result": "queued"}'
printf 'RuntimeError: post-json crash\\n' >&2
exit 5
SH
chmod +x "$T/dispatch-bg-crash5"
AUTOFINISH_DAY=2026-12-19 AUTOFINISH_PUT_S=0.5 DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true \
  CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-bg-crash5" \
  "$B/autofinish-run" "$T/wt-fop" --merge --by typed --priority high --rule C > "$T/out" 2>&1
check "$?" "0" "lander-put-unread: background post-JSON exit 5 exits 0"
: > "$T/bg-go"
python3 -B - "$GFOP/claude/autofinish-put.json" "$AF_PUT_LOG" <<'PY' > "$T/out" 2>&1
import json, os, sys, time
path, log_path = sys.argv[1], sys.argv[2]
deadline = time.monotonic() + 60
rec = {}
while time.monotonic() < deadline:
    try:
        rec = json.load(open(path))
        if rec.get("status") != "pending":
            break
    except (OSError, ValueError):
        pass
    time.sleep(0.05)
assert rec.get("status") == "unconfirmed" and rec.get("rc") == 5, rec
assert rec.get("answer", "").startswith("not confirmed: exit 5"), rec
assert os.path.isfile(log_path) and "not confirmed: exit 5" in open(log_path).read(), rec
print("bg-crash5-ok")
PY
check "$?" "0" "  post-JSON exit 5 settles to unconfirmed with real rc=5 (never queued)"

rm -f "$T/bg-started" "$T/bg-go" "$GFOP/claude/autofinish-put.json" "$AF_PUT_LOG"
cat > "$T/dispatch-bg-torn4" <<SH
#!/bin/sh
: > "$T/bg-started"
i=0
while [ "\$i" -lt 1200 ] && [ ! -f "$T/bg-go" ]; do sleep 0.05; i=\$((i + 1)); done
printf 'dispatch-queue: Torn write\\n' >&2
exit 4
SH
chmod +x "$T/dispatch-bg-torn4"
AUTOFINISH_DAY=2026-12-19 AUTOFINISH_PUT_S=0.5 DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true \
  CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-bg-torn4" \
  "$B/autofinish-run" "$T/wt-fop" --merge --by typed --priority high --rule C > "$T/out" 2>&1
check "$?" "0" "lander-put-unread: background exit 4 Torn exits 0"
: > "$T/bg-go"
python3 -B - "$GFOP/claude/autofinish-put.json" "$AF_PUT_LOG" <<'PY' > "$T/out" 2>&1
import json, os, sys, time
path, log_path = sys.argv[1], sys.argv[2]
deadline = time.monotonic() + 60
rec = {}
while time.monotonic() < deadline:
    try:
        rec = json.load(open(path))
        if rec.get("status") != "pending":
            break
    except (OSError, ValueError):
        pass
    time.sleep(0.05)
assert rec.get("status") == "unconfirmed" and rec.get("rc") == 4, rec
assert rec.get("answer", "").startswith("not confirmed: exit 4"), rec
assert os.path.isfile(log_path) and "not confirmed: exit 4" in open(log_path).read(), rec
print("bg-torn4-ok")
PY
check "$?" "0" "  exit 4 Torn settles to unconfirmed with real rc=4 (never refused)"

# caller SIGKILL mid-wait (cold_prompt / bin/autofinish timeout): detached supervisor still finishes and settles PUT_STATE + log
rm -f "$T/bg-started" "$T/bg-go" "$GFOP/claude/autofinish-put.json" "$AF_PUT_LOG"
python3 -B - "$B/autofinish-run" "$T/wt-fop" "$T/dispatch-bg-held" "$T/bg-started" "$T/bg-go" "$GFOP/claude/autofinish-put.json" "$AF_PUT_LOG" <<'PY' > "$T/out" 2>&1
import json, os, signal, subprocess, sys, time
afr, wt, disp, started, go, state, log_path = sys.argv[1:8]
env = dict(os.environ, AUTOFINISH_DAY="2026-12-19", AUTOFINISH_PUT_S="60", DISPATCH_MAX_RUNS="0",
           AUTOFINISH_END_WARM="true", CLAUDE_CODE_SESSION_ID="s-typed", AUTOFINISH_DISPATCH=disp)
p = subprocess.Popen([afr, wt, "--merge", "--by", "typed", "--priority", "high", "--rule", "C"],
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
deadline = time.monotonic() + 60
while time.monotonic() < deadline and not (os.path.exists(started) and os.path.exists(state)):
    time.sleep(0.05)
assert os.path.exists(started) and os.path.exists(state), "supervisor did not start"
os.kill(p.pid, signal.SIGKILL)
p.wait(timeout=5)
open(go, "w").close()
deadline = time.monotonic() + 60
rec = {}
while time.monotonic() < deadline:
    try:
        rec = json.load(open(state))
        if rec.get("status") != "pending":
            break
    except (OSError, ValueError):
        pass
    time.sleep(0.05)
want = "busy parked: its build completion could not be proved (its work is held on buildbox, which origin lacks)"
assert rec.get("status") == "refused" and rec.get("rc") == 3 and rec.get("answer") == "refused: " + want, rec
assert os.path.isfile(log_path) and ("refused: " + want) in open(log_path).read(), rec
print("sigkill-settled-ok")
PY
check "$?" "0" "lander-put-unread: caller SIGKILL mid-wait still settles autofinish-put.json to refused: <why> (rc=3) and logs it"

# background put that succeeds (queued) with trailing stderr noise settles to queued (rc=0)
rm -f "$T/bg-started" "$T/bg-go" "$GFOP/claude/autofinish-put.json" "$AF_PUT_LOG"
cat > "$T/dispatch-bg-ok" <<SH
#!/bin/sh
: > "$T/bg-started"
i=0
while [ "\$i" -lt 1200 ] && [ ! -f "$T/bg-go" ]; do sleep 0.05; i=\$((i + 1)); done
printf '%s\\n' '{"qid": "fleet:repo--fop", "result": "queued", "rank": 1, "claimed": []}'
printf 'Exception ignored in: <_io.TextIOWrapper>\\n' >&2
exit 0
SH
chmod +x "$T/dispatch-bg-ok"
AUTOFINISH_DAY=2026-12-19 AUTOFINISH_PUT_S=0.5 DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true \
  CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-bg-ok" \
  "$B/autofinish-run" "$T/wt-fop" --merge --by typed --priority high --rule C > "$T/out" 2>&1
check "$?" "0" "lander-put-unread: background put that queues exits 0"
: > "$T/bg-go"
python3 -B - "$GFOP/claude/autofinish-put.json" "$AF_PUT_LOG" <<'PY' > "$T/out" 2>&1
import json, os, sys, time
path, log_path = sys.argv[1], sys.argv[2]
deadline = time.monotonic() + 60
rec = {}
while time.monotonic() < deadline:
    try:
        rec = json.load(open(path))
        if rec.get("status") != "pending":
            break
    except (OSError, ValueError):
        pass
    time.sleep(0.05)
assert rec.get("status") == "queued" and rec.get("answer") == "queued" and rec.get("rc") == 0 and rec.get("qid") == "fleet:repo--fop", rec
assert os.path.isfile(log_path) and " — queued" in open(log_path).read(), rec
print("bg-queued-ok")
PY
check "$?" "0" "  and settles autofinish-put.json to queued (rc=0) even with trailing stderr noise, with log written first"
rm -f "$T/bg-started" "$T/bg-go" "$T/dispatch-bg-held" "$T/dispatch-bg-crash5" "$T/dispatch-bg-torn4" "$T/dispatch-bg-ok" "$AF_PUT_LOG"

# 3d. held-park-stale: a held park whose snapshot (refs/wip/<branch> on origin, or the host's tip) adds nothing
# outside docs/handoff/ when replayed onto origin's tip does not refuse a person's finish; true holds stay parked
echo "held-park-stale: stale held parks vs true holds"
seed_held_custom() {   # TOPIC PY_EXTRA_FIELDS [REPO]
  python3 -B - "$QB" "${3:-$T/repo}" "$BR-$1" "$2" <<'PY'
import importlib.machinery, importlib.util, json, sys, time
ld = importlib.machinery.SourceFileLoader("dq_hs", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
repo, branch, extra = sys.argv[2], sys.argv[3], json.loads(sys.argv[4])
k = q.key_of(repo, branch)
t = int(time.time())
e = {
    "id": "e-hs-%d" % t, "job_id": "job-hs", "key": k, "repo": q.repo_word(repo),
    "branch": branch, "topic": q.topic_of(branch), "priority": "normal", "needs": ["keep"],
    "host": "", "pin_kind": "", "prefer": "", "confined": False, "state": "parked",
    "queued_at": t - 200, "event_at": t - 200, "put_at": t - 200, "by": "s-build", "from": "laptop",
    "waiter": "", "attempts": 2, "lease_n": 1, "step": 1, "step_since": 0,
    "history": [{"i": 0, "cls": "host", "host": "buildbox", "outcome": "failed", "step": 1}],
    "session": "", "args": [], "env": {}, "mode": "default", "account": "",
    "outcome": "cap", "ended_at": t - 10,
    "park": {"reason": "its vendor build ended cap: 2 rounds left", "cls": "person", "code": "vendor cap",
             "at": t - 10, "by": "buildbox", "wake": None},
}
e.update(extra)
st = q.store_of("fleet")
st.do([{"op": "remove", "key": k}], "test reset", defer=False)
q._FRESH.clear()
r = st.do([{"op": "put", "key": k, "entry": e}], "test seed held park", defer=False)
assert r == ["queued"], r
PY
  check "$?" "0" "  (held park seeded for $1)"
}

# 3d-1. exact match: refs/wip/<branch> equals origin's tip (with matching commit SHA in pinned_why) -> takes finish
qreset
TFOP=$(git -C "$T/repo" rev-parse "$BR-fop")
TFOP10=$(git -C "$T/repo" rev-parse --short=10 "$BR-fop")
git -C "$T/repo" push -q origin "$BR-fop:refs/wip/$BR-fop"
seed_held_custom fop "{\"host\":\"buildbox\",\"pinned_why\":\"commits origin lacks in its worktree here ($TFOP10)\"}"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs1 \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale exact-tip snapshot: exit 0"
hasnt "$T/out" "held: busy parked" "  not refused as held"
check "$(qget repo--fop state kind park)" "queued finish None" "  park cleared and finish queued"
git -C "$T/repo" push -q origin ":refs/wip/$BR-fop"

# 3d-2. curated-rewrite shape: snapshot on older main with code + CHANGELOG + two docs/handoff briefs; main advances
# touching CHANGELOG; branch is curated (squashed, rebased onto new main, briefs dropped) and force-pushed to origin
qreset
git -C "$T/repo" checkout -q main
printf '## Unreleased\n- existing\n' > "$T/repo/CHANGELOG.md"
printf 'x = 1\n' > "$T/repo/mod.py"
git -C "$T/repo" add CHANGELOG.md mod.py
git -C "$T/repo" commit -q -m "base for curated-rewrite"
git -C "$T/repo" push -q origin main
M0=$(git -C "$T/repo" rev-parse main)
# snapshot commit from M0: code change, CHANGELOG line, and two docs/handoff briefs
git -C "$T/repo" checkout -q -b "$BR-cur" "$M0"
mkdir -p "$T/repo/docs/handoff"
printf 'x = 2\n' > "$T/repo/mod.py"
printf '## Unreleased\n- branch change\n- existing\n' > "$T/repo/CHANGELOG.md"
printf 'brief 1\n' > "$T/repo/docs/handoff/2026-12-16-cur.md"
printf 'brief 2\n' > "$T/repo/docs/handoff/2026-12-16-cur-fix.md"
git -C "$T/repo" add mod.py CHANGELOG.md docs/handoff/
git -C "$T/repo" commit -q -m "wip: pre-curation build with briefs"
SNAP_CUR=$(git -C "$T/repo" rev-parse HEAD)
git -C "$T/repo" push -q origin "$SNAP_CUR:refs/wip/$BR-cur"
# main moves on (M1), also adding a CHANGELOG line
git -C "$T/repo" checkout -q main
printf '## Unreleased\n- main change\n- existing\n' > "$T/repo/CHANGELOG.md"
git -C "$T/repo" add CHANGELOG.md
git -C "$T/repo" commit -q -m "main advances CHANGELOG"
git -C "$T/repo" push -q origin main
M1=$(git -C "$T/repo" rev-parse main)
# branch is curated onto M1: squashed, CHANGELOG rebased, docs/handoff briefs dropped
git -C "$T/repo" checkout -q -B "$BR-cur" "$M1"
printf 'x = 2\n' > "$T/repo/mod.py"
printf '## Unreleased\n- branch change\n- main change\n- existing\n' > "$T/repo/CHANGELOG.md"
git -C "$T/repo" add mod.py CHANGELOG.md
git -C "$T/repo" commit -q -m "curated rewrite on newer main"
git -C "$T/repo" push -q -f origin "$BR-cur"
git -C "$T/repo" checkout -q main
git -C "$T/repo" worktree add -q "$T/wt-cur" "$BR-cur" 2>/dev/null
# seeded with BOTH pinned_why naming the pre-curation commit and an unpushed vendor_snapshot pointing at SNAP_CUR
EXTRA=$(python3 -c 'import json, sys; print(json.dumps(dict(host="buildbox", pinned_why="commits origin lacks in its worktree here (" + sys.argv[1][:10] + ")", vendor_snapshot=dict(ref="refs/wip/" + sys.argv[2], sha=sys.argv[1], pushed=False, behind=False), ran_on="buildbox")))' "$SNAP_CUR" "$BR-cur")
seed_held_custom cur "$EXTRA"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs2 \
  "$B/autofinish-run" "$T/wt-cur" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale curated-rewrite shape (rebased CHANGELOG + dropped briefs): exit 0"
hasnt "$T/out" "held: busy parked" "  curated-rewrite snapshot does not refuse person's finish"
check "$(qget repo--cur state kind park vendor_snapshot)" "queued finish None None" "  park and snapshot cleared, finish queued"

# 3d-2b. curated-rewrite with modify/delete conflict on a docs/handoff brief that existed on M0
qreset
git -C "$T/repo" checkout -q main
mkdir -p "$T/repo/docs/handoff"
printf 'seed v1\n' > "$T/repo/docs/handoff/2026-12-16-mdel.md"
git -C "$T/repo" add docs/handoff/2026-12-16-mdel.md
git -C "$T/repo" commit -q -m "seed brief on main"
git -C "$T/repo" push -q origin main
M_MD=$(git -C "$T/repo" rev-parse main)
git -C "$T/repo" checkout -q -b "$BR-mdel" "$M_MD"
printf 'x = 3\n' > "$T/repo/mod.py"
printf 'seed v2 edited\n' > "$T/repo/docs/handoff/2026-12-16-mdel.md"
git -C "$T/repo" add mod.py docs/handoff/2026-12-16-mdel.md
git -C "$T/repo" commit -q -m "wip: edited brief + code"
SNAP_MD=$(git -C "$T/repo" rev-parse HEAD)
git -C "$T/repo" push -q origin "$SNAP_MD:refs/wip/$BR-mdel"
git -C "$T/repo" checkout -q -B "$BR-mdel" "$M_MD"
printf 'x = 3\n' > "$T/repo/mod.py"
git -C "$T/repo" rm -q docs/handoff/2026-12-16-mdel.md
git -C "$T/repo" add mod.py
git -C "$T/repo" commit -q -m "curated: brief dropped"
git -C "$T/repo" push -q -f origin "$BR-mdel"
git -C "$T/repo" checkout -q main
git -C "$T/repo" worktree add -q "$T/wt-mdel" "$BR-mdel" 2>/dev/null
EXTRA=$(python3 -c 'import json, sys; print(json.dumps(dict(vendor_snapshot=dict(ref="refs/wip/" + sys.argv[2], sha=sys.argv[1], pushed=False, behind=False), ran_on="buildbox")))' "$SNAP_MD" "$BR-mdel")
seed_held_custom mdel "$EXTRA"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs2b \
  "$B/autofinish-run" "$T/wt-mdel" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale modify/delete brief conflict: exit 0"
hasnt "$T/out" "held: busy parked" "  brief modify/delete conflict does not refuse person's finish"
check "$(qget repo--mdel state kind park)" "queued finish None" "  park cleared and finish queued"

# 3d-3. true hold contrast: refs/wip/<branch> adds code outside docs/handoff/ -> stays parked
qreset
git -C "$T/repo" checkout -q -b "$BR-true" main
printf 'origin_code = 1\n' > "$T/repo/origin_only.py"
git -C "$T/repo" add origin_only.py
git -C "$T/repo" commit -q -m "pushed commit"
git -C "$T/repo" push -q origin "$BR-true"
printf 'unpushed_code = 999\n' > "$T/repo/unpushed_extra.py"
git -C "$T/repo" add unpushed_extra.py
git -C "$T/repo" commit -q -m "wip: unpushed code"
SNAP_TRUE=$(git -C "$T/repo" rev-parse HEAD)
git -C "$T/repo" push -q origin "$SNAP_TRUE:refs/wip/$BR-true"
git -C "$T/repo" reset -q --hard HEAD~1
git -C "$T/repo" checkout -q main
git -C "$T/repo" worktree add -q "$T/wt-true" "$BR-true" 2>/dev/null
EXTRA=$(python3 -c 'import json, sys; print(json.dumps(dict(host="buildbox", pinned_why="commits origin lacks in its worktree here (" + sys.argv[1][:10] + ")", vendor_snapshot=dict(ref="refs/wip/" + sys.argv[2], sha=sys.argv[1], pushed=False, behind=False), ran_on="buildbox")))' "$SNAP_TRUE" "$BR-true")
seed_held_custom true "$EXTRA"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs3 \
  "$B/autofinish-run" "$T/wt-true" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale true hold with extra code: held, exit 0"
has "$T/out" "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "  true hold stays refused"
check "$(qget repo--true state host)" "parked buildbox" "  true hold park stays intact"

# 3d-4. host worktree tip via direct SSH (no refs/wip on origin): clean at origin's tip -> clears; dirty -> stays parked
# Use a repo under the fixture projects dir so repo_word is relative ("hsrepo"), matching real multi-host clones
qreset
mkdir -p "$T/h/projects" "$T/remote-projects" "$T/remote-user" "$T/remote-cfg/regatta"
git clone -q "$T/origin.git" "$T/h/projects/hsrepo" 2>/dev/null
git -C "$T/h/projects/hsrepo" checkout -q -b "$BR-hs" "origin/$BR-fop" 2>/dev/null
git -C "$T/h/projects/hsrepo" push -q origin "$BR-hs"
git -C "$T/h/projects/hsrepo" checkout -q main
git -C "$T/h/projects/hsrepo" worktree add -q "$T/wt-hs" "$BR-hs" 2>/dev/null
git clone -q "$T/origin.git" "$T/remote-projects/hsrepo" 2>/dev/null
git -C "$T/remote-projects/hsrepo" checkout -q -b "$BR-hs" "origin/$BR-hs" 2>/dev/null
printf 'buildbox:bbox\n' > "$(cfg_own wharf-runs/ssh)"
cat > "$T/ssh-probe-stub" <<SH
#!/bin/sh
# real ssh skips flags and host, then runs the command through sh -c (AGENTS.md ssh-stub trap)
while [ "\$#" -gt 0 ]; do
  case "\$1" in
    -o) shift 2 ;;
    -*) shift ;;
    *) shift; break ;;
  esac
done
HOME="$T/remote-user" REGATTA_CONFIG="$T/remote-cfg" sh -c "\$*"
SH
chmod +x "$T/ssh-probe-stub"
printf '%s\n' "$T/remote-projects" > "$T/remote-cfg/regatta/projects"
# clean remote worktree at origin's tip (0/0): clears the held park even without refs/wip
seed_held_custom hs '{"host":"buildbox","pinned_why":"commits origin lacks in its worktree here"}' "$T/h/projects/hsrepo"
DISPATCH_SSH="$T/ssh-probe-stub" DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs4 \
  "$B/autofinish-run" "$T/wt-hs" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale clean remote host worktree at origin tip: exit 0"
hasnt "$T/out" "held: busy parked" "  clean host worktree at origin tip clears held park"
check "$(qget hsrepo--hs state kind park)" "queued finish None" "  park cleared via host tip"
# dirty remote worktree: stays parked
qreset
printf 'dirty edit\n' >> "$T/remote-projects/hsrepo/f-fop"
seed_held_custom hs '{"host":"buildbox","pinned_why":"uncommitted work in its worktree here"}' "$T/h/projects/hsrepo"
DISPATCH_SSH="$T/ssh-probe-stub" DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs5 \
  "$B/autofinish-run" "$T/wt-hs" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale dirty remote host worktree: held, exit 0"
has "$T/out" "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "  dirty host worktree stays parked"
check "$(qget hsrepo--hs state host)" "parked buildbox" "  park kept for dirty host"
git -C "$T/remote-projects/hsrepo" checkout -q -- f-fop
# remote worktree holding pending-answers for this branch: stays parked even at origin's tip
qreset
mkdir -p "$T/remote-projects/hsrepo/.git/claude"
printf '{"branch":"%s","id":"D1"}\n' "$BR-hs" > "$T/remote-projects/hsrepo/.git/claude/pending-answers.jsonl"
seed_held_custom hs '{"host":"buildbox","pinned_why":"answers wait in its worktree here (pending-answers)"}' "$T/h/projects/hsrepo"
DISPATCH_SSH="$T/ssh-probe-stub" DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs5b \
  "$B/autofinish-run" "$T/wt-hs" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale remote host with pending-answers: held, exit 0"
has "$T/out" "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "  remote host pending-answers stays parked"
rm -f "$T/remote-projects/hsrepo/.git/claude/pending-answers.jsonl"
# remote sibling linked worktree (on another branch) holding rotated pending-answers for this branch: stays parked
qreset
git -C "$T/remote-projects/hsrepo" worktree add -q "$T/remote-wt-other" main 2>/dev/null
SIB_GD=$(git -C "$T/remote-wt-other" rev-parse --absolute-git-dir)
mkdir -p "$SIB_GD/claude"
printf '{"branch":"%s","id":"D2"}\n' "$BR-hs" > "$SIB_GD/claude/pending-answers.batch-1"
seed_held_custom hs '{"host":"buildbox","pinned_why":"answers wait in its worktree here (pending-answers)"}' "$T/h/projects/hsrepo"
DISPATCH_SSH="$T/ssh-probe-stub" DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs5c \
  "$B/autofinish-run" "$T/wt-hs" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale sibling worktree rotated pending-answers: held, exit 0"
has "$T/out" "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "  sibling worktree pending-answers stays parked"
rm -f "$SIB_GD/claude/pending-answers.batch-1"
git -C "$T/remote-projects/hsrepo" worktree remove --force "$T/remote-wt-other" 2>/dev/null
# diverged work: clears once the held host is probed clean at origin's tip
qreset
THS=$(git -C "$T/h/projects/hsrepo" rev-parse "$BR-hs")
seed_held_custom hs "{\"host\":\"buildbox\",\"pinned_why\":\"diverged work: local $THS, origin $THS; 1 local-only commit\"}" "$T/h/projects/hsrepo"
DISPATCH_SSH="$T/ssh-probe-stub" DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs5d \
  "$B/autofinish-run" "$T/wt-hs" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale diverged work probed clean on host: exit 0"
hasnt "$T/out" "held: busy parked" "  clean host probe clears diverged work hold"
git -C "$T/h/projects/hsrepo" worktree remove --force "$T/wt-hs" 2>/dev/null
rm -rf "$T/h/projects" "$T/remote-projects" "$T/remote-user" "$T/remote-cfg" "$T/ssh-probe-stub"
# pending-answers in pinned_why: refs/wip alone cannot clear it when host is unreachable
qreset
rm -f "$(cfg_own wharf-runs/ssh)"
git -C "$T/repo" push -q origin "$BR-fop:refs/wip/$BR-fop"
seed_held_custom fop '{"host":"buildbox","pinned_why":"answers wait in its worktree here (pending-answers)"}'
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs6 \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale pending-answers without reachable host: held, exit 0"
has "$T/out" "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "  refs/wip never clears pending-answers"
# UNCOMMITTED_HERE: even a refs/wip commit carrying Regatta-Vendor-Snapshot: 1 cannot clear it without probing host
qreset
VS_SHA=$(git -C "$T/repo" commit-tree "$TFOP^{tree}" -p "$TFOP" -m "$(printf 'wip\n\nRegatta-Vendor-Snapshot: 1\n')")
git -C "$T/repo" push -q -f origin "$VS_SHA:refs/wip/$BR-fop"
seed_held_custom fop '{"host":"buildbox","pinned_why":"uncommitted work in its worktree here"}'
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs7 \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale uncommitted with historical vendor snapshot on refs/wip: held, exit 0"
has "$T/out" "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "  historical Regatta-Vendor-Snapshot on refs/wip never clears uncommitted work"
git -C "$T/repo" push -q -f origin "$TFOP:refs/wip/$BR-fop"
# diverged work: even when refs/wip and local object store match local sha, requires host probe (may mask dirt/answers)
qreset
seed_held_custom fop "{\"host\":\"buildbox\",\"pinned_why\":\"diverged work: local $TFOP, origin $TFOP; 1 local-only commit\"}"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs8 \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale diverged work without host probe: held, exit 0"
has "$T/out" "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "  refs/wip or local sha never clears diverged work without host probe"
# SHA-less unread pins (origin did not answer / could not be judged): refs/wip alone never clears them
qreset
seed_held_custom fop '{"host":"buildbox","pinned_why":"origin did not answer, so this host\u0027s commits are not proved there"}'
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs9 \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale SHA-less unread pin without host probe: held, exit 0"
has "$T/out" "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "  refs/wip never clears SHA-less unread pin"
# unpushed vendor_snapshot without a valid 40-hex sha: fails closed
qreset
seed_held_custom fop "{\"vendor_snapshot\":{\"ref\":\"refs/wip/$BR-fop\",\"pushed\":false},\"ran_on\":\"buildbox\"}"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-hs10 \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "held-park-stale unpushed snapshot missing sha: held, exit 0"
has "$T/out" "held: busy parked: its vendor build ended cap: 2 rounds left (its work is held on buildbox, which origin lacks)" "  unpushed snapshot without sha fails closed"
git -C "$T/repo" push -q origin ":refs/wip/$BR-fop"
for w in wt-cur wt-mdel wt-true; do git -C "$T/repo" worktree remove --force "$T/$w" 2>/dev/null; done

# 4. autofinish-run rc 3 handling: non-finish busy parked exits 3 with exact reason; busy (a finish) stays exit 0 in hand
cat > "$T/dispatch-busy-parked" <<'SH'
#!/bin/sh
printf '%s\n' '{"qid": "fleet:repo--fop", "result": "busy parked: another branch\u0027s job (claude/laptop/2026-11-02-other)"}'
exit 3
SH
chmod +x "$T/dispatch-busy-parked"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-busy-parked" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "3" "typed /finish meeting rc 3 busy parked with qid: refused exit 3 (lets cold_prompt run here)"
has "$T/out" "busy parked: another branch's job (claude/laptop/2026-11-02-other)" "  prints the queue's result word for word"
has "$T/out" "another branch (claude/laptop/2026-11-02-other) holds this topic's queue key" "  names the branch holding the key"
hasnt "$T/out" "--cancel" "  never advises cancelling another branch's job"
has "$T/out" "/finish --here" "  names the exact next step"
hasnt "$T/out" "not confirmed" "  never says not confirmed"

cat > "$T/dispatch-busy-running" <<'SH'
#!/bin/sh
printf '%s\n' '{"qid": "fleet:repo--fop", "result": "busy running on buildbox: a build step of the branch"}'
exit 3
SH
chmod +x "$T/dispatch-busy-running"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-busy-running" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "typed /finish meeting rc 3 busy running build: held, exit 0 (never a /finish beside the build)"
has "$T/out" "held: busy running on buildbox: a build step of the branch" "  prints the queue's running-build reason word for word"
has "$T/out" "dispatch --end fop" "  directs to dispatch --end for a running build"
hasnt "$T/out" "--cancel" "  never prints a no-op --cancel for a running build"
hasnt "$T/out" "not confirmed" "  never says not confirmed"

# logbook #1309 (#988, #3): this start ended the branch's warm run, and the queue still holds that run's build entry
# live for the seconds its dispatch shell takes to write the end: the put is made again, never left unput
cat > "$T/end-warm-ended" <<'SH'
#!/bin/sh
printf 'ending the warm run of %s (session s-warm, window %s) before its launch\n' "$1" "'w'"
SH
cat > "$T/dispatch-warm-race" <<SH
#!/bin/sh
n=\$(cat "$T/warm-race.n" 2>/dev/null || echo 0); n=\$((n + 1)); echo "\$n" > "$T/warm-race.n"
if [ "\$n" -lt 3 ]; then
  printf '%s\\n' '{"qid": "fleet:repo--fop", "result": "busy running on buildbox: a build step of the branch"}'
  exit 3
fi
printf '%s\\n' '{"qid": "fleet:repo--fop", "result": "queued"}'
SH
chmod +x "$T/end-warm-ended" "$T/dispatch-warm-race"
rm -f "$T/warm-race.n"
AUTOFINISH_SEND_BUDGET=90 AUTOFINISH_WARM_PUT_PAUSE=1 DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM="$T/end-warm-ended" \
  CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-warm-race" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "a put racing the warm run it ended: exit 0"
check "$(cat "$T/warm-race.n")" "3" "  put again while the ended run's build entry is live, then queued"
has "$T/out" "the queue still holds the ended warm run's build entry" "  saying why it puts again"
has "$T/out" "queued: fleet:repo--fop" "  the finish is put"
hasnt "$T/out" "held: busy running" "  never held over its own ended run"
hasnt "$T/out" "not confirmed" "  never says not confirmed"
# the same answer with no warm run ended here is a live build's: held at once, one put
rm -f "$T/warm-race.n"
AUTOFINISH_WARM_PUT_PAUSE=1 DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed \
  AUTOFINISH_DISPATCH="$T/dispatch-warm-race" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "  a live build it did not end: held, exit 0"
check "$(cat "$T/warm-race.n")" "1" "  one put, no retry"
has "$T/out" "held: busy running on buildbox: a build step of the branch" "  held, word for word"

printf '#!/bin/sh\ncat "%s"\nexit 3\n' "$T/ans.json" > "$T/dispatch-ans"; chmod +x "$T/dispatch-ans"
ans_json() { python3 -c 'import json,sys; print(json.dumps({"qid": "fleet:repo--fop", "result": sys.argv[1]}))' "$1" > "$T/ans.json"; }
for ans in "busy queued: a build step of the branch waits" "ran aaaaaaa on buildbox: its end not recorded yet" \
           "busy queued by session s-other1" "busy transferring to its scope's queue" \
           "busy parked: its finish outcome has not arrived (its end not recorded yet)" \
           "busy parked: its finish outcome has not arrived"; do
  ans_json "$ans"
  DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-ans" \
    "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "typed /finish meeting rc 3 [$ans]: held, exit 0"
  has "$T/out" "held: $ans — not started here" "  says it is held, word for word"
  # the next step by the answer's kind: a finish's run is finish-<topic>, a queued build is cancelled first
  case "$ans" in
    *"not recorded yet"*|*"finish outcome"*) has "$T/out" "dispatch --end finish-fop" "  names the finish's run, finish-<topic>" ;;
    "busy queued: a build step"*) has "$T/out" "--cancel first, then /finish again" "  names the cancel a queued build needs" ;;
    *) hasnt "$T/out" "finish-fop" "  never names a finish's run for another answer" ;;
  esac
done
ans_json "ran aaaaaaa on buildbox: launched, its landing stopped (pr-dirty)"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-ans" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "3" "typed /finish over a launch that parked again: its recorded end, exit 3"
hasnt "$T/out" "landed:" "  never read as landed"
ans_json "ran aaaaaaa on buildbox: launched"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-ans" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "typed /finish meeting rc 3 ran …: launched: exit 0 (never a second landing beside it)"
has "$T/out" "landed: ran aaaaaaa on buildbox: launched" "  says its landing launched"
python3 -c 'import json; print(json.dumps({"qid": "fleet:repo--fop", "result": "ran aaaaaaa on buildbox: stopped no-landing", "offline": "the home did not answer"}))' > "$T/ans.json"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-ans" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "typed /finish meeting an offline rc 3 answer (a cached view): not confirmed, exit 0"
has "$T/out" "not confirmed" "  never read as the live queue's word"
ans_json "ran aaaaaaa on buildbox: stopped no-landing"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-ans" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "3" "typed /finish meeting rc 3 ran with a recorded end: refused exit 3 (runs here)"
has "$T/out" "ran aaaaaaa on buildbox: stopped no-landing" "  prints the queue's answer word for word"

cat > "$T/dispatch-busy-fin" <<'SH'
#!/bin/sh
printf '%s\n' '{"qid": "fleet:repo--fop", "result": "busy running on buildbox (a finish)"}'
exit 3
SH
chmod +x "$T/dispatch-busy-fin"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-busy-fin" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "typed /finish meeting rc 3 busy (a finish) with qid: exit 0 (in hand)"
has "$T/out" "queued: busy running on buildbox (a finish), in hand" "  says in hand, never not confirmed"
hasnt "$T/out" "not confirmed" "  never says not confirmed"

cat > "$T/dispatch-busy-landing" <<'SH'
#!/bin/sh
printf '%s\n' '{"qid": "fleet:repo--fop", "result": "busy landing (pull request #42)"}'
exit 3
SH
chmod +x "$T/dispatch-busy-landing"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-busy-landing" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "typed /finish meeting rc 3 busy landing (pull request): exit 0 (in hand)"
has "$T/out" "queued: busy landing (pull request #42), in hand" "  treats this branch's landing PR as in hand"
hasnt "$T/out" "--cancel" "  never suggests cancelling its own landing PR"
hasnt "$T/out" "not confirmed" "  never says not confirmed"

cat > "$T/dispatch-ran-landed" <<'SH'
#!/bin/sh
printf '%s\n' '{"qid": "fleet:repo--fop", "result": "ran aaaaaaa: landed"}'
exit 3
SH
chmod +x "$T/dispatch-ran-landed"
DISPATCH_MAX_RUNS=0 AUTOFINISH_END_WARM=true CLAUDE_CODE_SESSION_ID=s-typed AUTOFINISH_DISPATCH="$T/dispatch-ran-landed" \
  "$B/autofinish-run" "$T/wt-fop" --by typed --rule C > "$T/out" 2>&1; check "$?" "0" "typed /finish meeting rc 3 ran <sha>: landed: exit 0 (blocks cold_prompt)"
has "$T/out" "landed: ran aaaaaaa: landed — already landed or launched" "  reports the tip is already landed"
hasnt "$T/out" "/finish --here" "  never suggests /finish --here on an already-landed tip"
hasnt "$T/out" "not confirmed" "  never says not confirmed"

# 5. attended dispatch --cancel removes a parked fleet entry (both --repo <primary> and --repo <worktree>, plus ended-parked ledger entry)
qreset
seed_cap_park fop parked
"$B/dispatch" "$BR-fop" --repo "$T/repo" --cancel > "$T/out" 2>&1; check "$?" "0" "attended dispatch --repo <primary> --cancel on parked entry: exit 0"
has "$T/out" "cancelled the queue entry fleet:repo--fop" "  says it cancelled the parked fleet entry"
check "$(qget repo--fop state)" "done" "  parked entry transitions to done (cancelled)"

qreset
seed_cap_park fop parked
"$B/dispatch" "$BR-fop" --repo "$T/wt-fop" --cancel > "$T/out" 2>&1; check "$?" "0" "attended dispatch --repo <worktree> --cancel on parked entry: exit 0"
has "$T/out" "cancelled the queue entry fleet:repo--fop" "  resolves linked worktree to primary and cancels the parked entry"
check "$(qget repo--fop state)" "done" "  parked entry transitions to done"

qreset
seed_cap_park fop ended
"$B/dispatch" "$BR-fop" --repo "$T/repo" --cancel > "$T/out" 2>&1; check "$?" "0" "attended dispatch --cancel on ended non-finish ledger entry (ledger_state PARKED): exit 0"
has "$T/out" "cancelled the queue entry fleet:repo--fop" "  cancels it instead of saying nothing to cancel"
check "$(qget repo--fop state)" "done" "  transitions to done"

# 6. built-park-landing (2026-12-10): a person's build put over a built park (its landing declined) is refused with the
# landing's road and the rebuild's, never queued as a build again; the park stays
qreset
seed_cap_park fop parked
python3 -B - "$QB" "$T/repo" "$BR-fop" <<'PY'
import importlib.machinery, importlib.util, sys, time
ld = importlib.machinery.SourceFileLoader("dq_bpl", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
k = q.key_of(sys.argv[2], sys.argv[3])
t = int(time.time())
st = q.store_of("fleet")
park = {"reason": "no account may run it (claude-a: week 87%)", "cls": "person", "code": "launch-declined",
        "at": t - 10, "by": "buildbox", "wake": "landed"}
# its build forced onto a login (the entry's args, as queue_args writes them), its last attempt built (origin's proof)
hist = list(st.view()[0][k].get("history") or [])
hist.append({"i": len(hist), "n": 1, "host": "buildbox", "at": t - 60, "end": t - 10, "outcome": "built", "cls": None,
             "code": "launch-declined", "step": 1, "session": "s-built"})
r = st.do([{"op": "set", "key": k, "fields": {"park": park, "tip": "a" * 40, "outcome": None, "history": hist,
            "args": ["--account", "claude-a", "--login-pin", "--account-why", "the owner forced it", "--force"]}}],
          "test built park", defer=False)
assert r == ["set"], r
PY
check "$?" "0" "  (the cap park made a built one)"
"$B/dispatch" "$BR-fop" --repo "$T/repo" --person --account claude-a --force --account-why "the owner forced it" > "$T/out" 2>&1; check "$?" "2" "a person's build put over a built park: refused, exit 2"
has "$T/out" "was built and waits for its landing" "  says it was built"
# git worktree list names the worktree by its resolved path (macOS: /private/var for /var)
has "$T/out" "/bin/autofinish-run $(cd "$T/wt-fop" && pwd -P) --by typed --account claude-a --force (a person's finish put" \
  "  names the landing: autofinish-run by its path on its worktree, a person's (--by typed), on the login its build was forced onto"
has "$T/out" "end with the WAITING line — the job waits for the owner's word" "  and keeps the parked job's waiting words (Stop hold, skipper relay)"
hasnt "$T/out" "(a built park:" "  and the queue's road text is not said twice"
has "$T/out" "dispatch $BR-fop --replace, or dispatch $BR-fop --cancel, then dispatch it again" "  and the deliberate rebuild's roads"
hasnt "$T/out" "dispatch $BR-fop --person, typed by a person" "  never --person, which would build it again"
check "$(qget repo--fop state)" "parked" "  the built park stays"

# 7. park-prevention S4: a build put over a landing parked on its hand-backs names the cause's wake and the landing's own
# put, never `--person` as a way to wake it: that would replace the landing with the build step (the build review's round 11)
python3 -B - "$QB" "$T/repo" "$BR-fop" <<'PY'
import importlib.machinery, importlib.util, sys, time
ld = importlib.machinery.SourceFileLoader("dq_hbp", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld)); ld.exec_module(q)
k = q.key_of(sys.argv[2], sys.argv[3])
st = q.store_of("fleet")
park = {"reason": "handed back 5 times on aaaaaaa: %s; it wakes once %s" % (q.HANDBACK_SAID["pr-held"], q.HANDBACK_WAKE_SAID["hold-gone"]),
        "cls": q.HANDBACK_CLS, "code": "pr-held", "at": int(time.time()) - 10, "by": "buildbox", "wake": "hold-gone", "tip": "a" * 40}
r = st.do([{"op": "set", "key": k, "fields": {"park": park, "kind": "finish", "tip": "a" * 40, "args": []}}], "test hand-back park", defer=False)
assert r == ["set"], r
PY
check "$?" "0" "  (a landing parked on its fifth hand-back)"
"$B/dispatch" "$BR-fop" --repo "$T/repo" > "$T/out" 2>&1; check "$?" "2" "a build put over a hand-back park: refused, exit 2"
has "$T/out" "the queue's sweep wakes it once that cause is gone" "  names the wake"
has "$T/out" "/bin/autofinish-run $(cd "$T/wt-fop" && pwd -P) --by typed" "  and the landing's own put, on its worktree"
has "$T/out" "dispatch $BR-fop --person would build the branch again instead" "  and says what --person would do"
has "$T/out" "end with the WAITING line — the job waits for its wake" "  in a parked job's waiting words"
check "$(qget repo--fop state)" "parked" "  the park stays"

# a bare-repo worktree (common dir ends in <name>.git, not /.git) must not rewrite repo to the bare repo's parent
mkdir -p "$T/barewrap"
git init -q --bare "$T/barewrap/bare.git"
git --git-dir="$T/barewrap/bare.git" worktree add -q -b "$BR-bare" "$T/barewrap/bwt" --orphan 2>/dev/null \
  || { git -C "$T/repo" push -q "$T/barewrap/bare.git" main:main 2>/dev/null && git --git-dir="$T/barewrap/bare.git" worktree add -q -b "$BR-bare" "$T/barewrap/bwt" main 2>/dev/null; }
cat > "$T/qecho-repo.py" <<'PY'
import sys
i = sys.argv.index("--repo")
print("QREPO=" + sys.argv[i + 1])
sys.exit(1)
PY
DISPATCH_QUEUE_BIN="$T/qecho-repo.py" "$B/dispatch" "$BR-bare" --repo "$T/barewrap/bwt" --cancel > "$T/out" 2>&1; check "$?" "0" "bare-repo worktree --cancel: exit 0"
has "$T/out" "QREPO=$(cd "$T/barewrap/bwt" && pwd)" "  does not misresolve bare-repo worktree to bare repo's parent"

# a linked worktree under a symlinked projects dir resolves cleanly for peer-leg --repo (never a double-slash physical path)
mkdir -p "$T/real/projects"
git clone -q "$T/origin.git" "$T/real/projects/other" 2>/dev/null
git -C "$T/real/projects/other" worktree add -q -b "$BR-sym" "$T/real/projects/other/wt-sym" main 2>/dev/null
ln -s "$T/real/projects" "$T/h/projects"
printf 'buildbox:bbox\n' > "$(cfg_own wharf-runs/ssh)"
cat > "$T/ssh-peer-echo" <<EOF
#!/bin/sh
for a; do last=\$a; done
printf '%s\n' "\$last" >> "$T/ssh-sym.calls"
exit 0
EOF
chmod +x "$T/ssh-peer-echo"
PH='$HOME'
: > "$T/ssh-sym.calls"
DISPATCH_SSH="$T/ssh-peer-echo" "$B/dispatch" "$BR-sym" --repo "$T/h/projects/other/wt-sym" --on buildbox --cancel > "$T/out" 2>&1; check "$?" "0" "linked worktree under symlinked projects dir --on buildbox --cancel: exit 0"
has "$T/ssh-sym.calls" "--cancel --repo $PH/projects/other" "  strips physical projects dir and sends --repo for projects/other"
hasnt "$T/ssh-sym.calls" "$PH/projects//" "  never sends a double-slash physical path"
: > "$T/ssh-sym.calls"
DISPATCH_DEFAULT_ON=buildbox DISPATCH_SSH="$T/ssh-peer-echo" "$B/dispatch" "$BR-sym" --repo "$T/h/projects/other/wt-sym" --cancel > "$T/out" 2>&1; check "$?" "0" "linked worktree under symlinked projects dir peerleg --cancel: exit 0"
has "$T/ssh-sym.calls" "--cancel --repo $PH/projects/other" "  peerleg also sends --repo for projects/other"
hasnt "$T/ssh-sym.calls" "$PH/projects//" "  peerleg never sends a double-slash physical path"
rm -f "$T/h/projects" "$(cfg_own wharf-runs/ssh)"

# a crashed dispatch-queue cancel (exit 5) exits 6 (distinct from exit 5's marked peer-leg refusal sentinel)
cat > "$T/qcrash-fop.py" <<'PY'
import sys
sys.exit(5)
PY
DISPATCH_QUEUE_BIN="$T/qcrash-fop.py" "$B/dispatch" "$BR-fop" --repo "$T/repo" --cancel > "$T/out" 2>&1; check "$?" "6" "crashed dispatch-queue cancel: exits 6 (never silent 0, never colliding with peer refusal 5)"
has "$T/out" "queue cancel failed (exit 5)" "  prints why it failed"

# a peer leg whose queue cancel crashed exits 6: reported as a peer queue cancel failure (exit 6), never misread as refusal (2) or silent 0
printf 'buildbox:bbox\n' > "$(cfg_own wharf-runs/ssh)"
cat > "$T/ssh-peer-crash" <<'SH'
#!/bin/sh
echo "dispatch: queue cancel failed (exit 5) — check dispatch --queue" >&2
exit 6
SH
chmod +x "$T/ssh-peer-crash"
DISPATCH_DEFAULT_ON=buildbox DISPATCH_SSH="$T/ssh-peer-crash" "$B/dispatch" "$BR-fop" --repo "$T/repo" --cancel > "$T/out" 2>&1; check "$?" "6" "peer leg queue cancel crash (exit 6): sender exits 6, not 2 or 0"
has "$T/out" "buildbox's queue cancel failed" "  names the peer queue cancel failure"
hasnt "$T/out" "refused an entry" "  never misreported as a permissions refusal"
rm -f "$(cfg_own wharf-runs/ssh)"
git -C "$T/repo" worktree remove --force "$T/wt-fop" 2>/dev/null

echo
[ "$fails" = 0 ] && echo "test_finish_queue: all passed" || { echo "test_finish_queue: $fails failed"; exit 1; }

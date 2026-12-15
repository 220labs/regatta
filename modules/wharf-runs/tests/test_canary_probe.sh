#!/usr/bin/env bash
# Tests for bin/canary-probe (orca-launcher S6): the daily per-login probe, against stand-ins for `account`
# (the rows) and `dispatch` (the probe: it beats probe@L the way the watcher does, or does not). Logins are
# made up. No claude, no launchd, no network.
#   bash modules/wharf-runs/tests/test_canary_probe.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" | head -30; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  FAIL $3: unexpected [$2]"; sed 's/^/         | /' "$1" | head -30; fails=$((fails+1)); else echo "  ok   $3"; fi; }

. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"
export HOME="$T/home"; mkdir -p "$HOME"
# a dispatched run's environment must not reach the cases
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p; s/^\(DISPATCH[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_UNATTENDED   # the new marker beside CLAUDE_UNATTENDED, which the pattern above misses (Traps)
export CLOCK_CANARY_DIR="$T/canary" T_DIR="$T"
mkdir -p "$T/canary"

# account: `limits --all --cached --json` answers $T/rows.json
cat > "$T/account" <<'EOF'
#!/bin/sh
echo "$@" >> "$T_DIR/account.calls"
[ -f "$T_DIR/account.broken" ] && { echo "account: no registry" >&2; exit 4; }
# a login signed back in by hand: the auth-only road clears its marker, and its row then reads signed in
case "$1" in
  logged-out) [ -f "$T_DIR/signedin.$3" ]; exit $?;;
  # a login renewed since its end was read: expiring reads it again, and its row then refuses no more
  expiring) [ -f "$T_DIR/broken.expiring" ] && exit 1; echo '[]'; exit 0;;
  limits) if [ "$2" != --all ] && { [ -f "$T_DIR/signedin.$2" ] || [ -f "$T_DIR/renewed.$2" ]; }; then
            printf '[{"label": "%s", "provider": "claude", "enabled": true, "here": true, "logged_out": false}]\n' "$2"; exit 0
          fi;;
esac
cat "$T_DIR/rows.json"
EOF
# dispatch: logs its words, answers as the scheduling call does (a launchd one-shot, a log path), and beats
# probe@L (as the one-shot's watcher would, later) when $T/beats.L holds how many calls must pass first
# (1: the first call beats, 2: the second does, absent: never); $T/refuse.L makes it refuse, as dispatch does
cat > "$T/dispatch" <<'EOF'
#!/bin/sh
echo "$@" >> "$T_DIR/dispatch.calls"
login=""; while [ $# -gt 0 ]; do [ "$1" = --account ] && login="$2"; shift; done
[ -f "$T_DIR/refuse.$login" ] && { echo "dispatch: main is not on origin" >&2; exit 1; }
echo "probe: $login's session never started" > "$T_DIR/probe-$login.log"
n=$(grep -c -- "--account $login " "$T_DIR/dispatch.calls")
want=$(cat "$T_DIR/beats.$login" 2>/dev/null || echo 0)
if [ "$want" -gt 0 ] && [ "$n" -ge "$want" ]; then
  python3 -c "import json,sys,time; json.dump({'at': int(time.time()*1000), 'path': 'probe', 'login': sys.argv[1], 'via': 'session'}, open('$T_DIR/canary/probe@' + sys.argv[1] + '.beat', 'w'))" "$login"
fi
echo "dispatch: through launchd, in about 2 min" >&2   # the notice the real one prints on stderr
echo "scheduled org.example.claude.demo.probe.202610261030 for 2026-10-26 10:30 (host-local); log $T_DIR/probe-$login.log"
exit 0
EOF
# clock: logs the job's own beat
cat > "$T/clock" <<'EOF'
#!/bin/sh
echo "$@" >> "$T_DIR/clock.calls"
EOF
chmod +x "$T/account" "$T/dispatch" "$T/clock"
export CANARY_PROBE_ACCOUNT="$T/account" CANARY_PROBE_DISPATCH="$T/dispatch" CANARY_PROBE_CLOCK="$T/clock"
cat > "$T/rows.json" <<'EOF'
[{"label": "spare", "provider": "claude", "enabled": true, "here": true, "same_as": null, "denied": null},
 {"label": "main", "provider": "claude", "enabled": true, "here": true, "same_as": null, "denied": null, "primary": true},
 {"label": "parked", "provider": "claude", "enabled": false, "here": true, "same_as": null, "denied": null},
 {"label": "codex-x", "provider": "codex", "enabled": true, "here": true, "same_as": null, "denied": null},
 {"label": "far", "provider": "claude", "enabled": true, "here": false, "same_as": null, "denied": null},
 {"label": "twin", "provider": "claude", "enabled": true, "here": true, "same_as": "main", "denied": null},
 {"label": "fenced", "provider": "claude", "enabled": true, "here": true, "same_as": null, "denied": "scope", "why": "scope node runs on x"},
 {"label": "paid", "provider": "claude", "enabled": true, "here": true, "same_as": null, "denied": null, "overage": true, "eligible": false},
 {"label": "acct-out", "provider": "claude", "enabled": true, "here": true, "same_as": null, "denied": null, "logged_out": true},
 {"label": "acct-seat", "provider": "claude", "enabled": true, "here": true, "same_as": null, "denied": null, "login_off": "signed in as another account: x@y"},
 {"label": "acct-ends", "provider": "claude", "enabled": true, "here": true, "same_as": null, "denied": null, "login_end_off": "login ends in 3 h (Wed 15:00), under login_min_left 6 h: a run would outlive it"}]
EOF
P() { python3 "$B/canary-probe" --wait 1 --poll 0.2 "$@" > "$T/out" 2>&1; echo $?; }
reset() { : > "$T/dispatch.calls"; : > "$T/account.calls"; : > "$T/clock.calls"; rm -f "$T"/beats.* "$T"/canary/*; }

echo "which logins"
reset
check "$(P --dry-run)" 0 "--dry-run"
has "$T/out" "would run $T/dispatch main --probe --model haiku --account spare --force --on here" "an enabled claude login set up here"
has "$T/out" "would run $T/dispatch main --probe --model haiku --account main --force --on here" "…and the primary"
has "$T/out" "--account-why 'canary-probe: test this login'\"'\"'s first turn'" "  …the dry run's line the call itself, its login reason word for word"
for l in parked codex-x far twin; do hasnt "$T/out" "--account $l " "…not $l (disabled, another provider, not here, another row's login)"; done
has "$T/out" "canary-probe: fenced: skipped — scope node runs on x" "a login on a deny list: skipped, said, never run (dispatch refuses it outright)"
has "$T/out" "canary-probe: paid: skipped — extra usage on" "a login past the plan with extra usage on: skipped (--force would stand for a person's yes)"
hasnt "$T/out" "--account paid " "  and never run"
has "$T/out" "canary-probe: acct-out: skipped — logged out" "a logged-out login: skipped, said (dispatch refuses it only at fire time, after about 34 min)"
has "$T/out" "canary-probe: acct-seat: skipped — signed in as another account: x@y" "a login the login guard refuses: skipped with its reason"
has "$T/out" "canary-probe: acct-ends: skipped — login ends in 3 h" "a login near its end (login_min_left): skipped with its reason (dispatch refuses it at fire time)"
for l in acct-out acct-seat acct-ends; do hasnt "$T/out" "--account $l " "  …and $l never run"; done
check "$(wc -l < "$T/dispatch.calls" | tr -d ' ')" 0 "--dry-run starts nothing"
check "$(wc -l < "$T/clock.calls" | tr -d ' ')" 0 "…and beats nothing"
has "$T/account.calls" "limits --all --cached --json" "the rows are read cached: no usage probe of its own"

echo "the probe and its verdict"
reset; echo 1 > "$T/beats.spare"; echo 1 > "$T/beats.main"
check "$(P --retry-wait 0)" 0 "every login beats: exit 0"
has "$T/out" "canary-probe: spare: ok — first turn reached" "spare said ok"
has "$T/out" "canary-probe: main: ok — first turn reached" "main said ok"
check "$(cat "$T/clock.calls")" "canary beat probe --every 1440" "the job beats \`probe\` once, its own liveness (a login it stops probing must not fail the clock)"
check "$(cat "$T/dispatch.calls")" "main --probe --model haiku --account spare --force --on here --model-why canary-probe: cheapest interactive login probe --account-why canary-probe: test this login's first turn
main --probe --model haiku --account main --force --on here --model-why canary-probe: cheapest interactive login probe --account-why canary-probe: test this login's first turn" "each once, in the registry's order, on a branch dispatch finds on origin, haiku, --force (the question is the start, not the room), on this host, with both pin reasons"
reset; echo 2 > "$T/beats.spare"; echo 1 > "$T/beats.main"
check "$(P --retry-wait 0)" 0 "a login that beats on its second try: retried once, exit 0"
has "$T/out" "canary-probe: spare: no first-turn beat" "the first miss said"
has "$T/out" "once more in 0 s" "…and the retry"
check "$(grep -c -- '--account spare ' "$T/dispatch.calls")" 2 "…two probes of it"
has "$T/out" "canary-probe: spare: ok" "…then ok"
reset; echo 1 > "$T/beats.main"
check "$(P --retry-wait 0)" 3 "a login that never beats: FAILED, exit 3 (1 is a crash's)"
has "$T/out" "canary-probe: spare: FAILED — no first-turn beat in 1 s (dispatch: scheduled org.example.claude.demo.probe.202610261030" "…named, with what dispatch said"
has "$T/out" "its log $T/probe-spare.log: probe: spare's session never started" "…and the one-shot's own log, last lines, where the reason is"
check "$(grep -c -- '--account spare ' "$T/dispatch.calls")" 2 "…after one retry, never a loop"
has "$T/out" "canary-probe: main: ok" "…and the next login is still probed"
check "$(cat "$T/clock.calls")" "canary beat probe --every 1440" "…and the job still beats: it ran"
reset; echo 1 > "$T/beats.main"
python3 -c "import json,time; json.dump({'at': int(time.time()*1000) - 3600000, 'path': 'probe'}, open('$T/canary/probe@' + 'spare.beat', 'w'))"
check "$(P --retry-wait 0)" 3 "an old beat (an hour before the probe) proves nothing"
PB="$T/canary/probe@"; echo '{ not json' > "${PB}spare.beat"
check "$(P --retry-wait 0)" 3 "a torn beat file is no beat"

reset; touch "$T/refuse.spare"; echo 1 > "$T/beats.main"
check "$(P --retry-wait 30)" 3 "dispatch refusing to schedule (a branch not on origin): FAILED at once, no wait"
check "$(grep -c -- '--account spare ' "$T/dispatch.calls")" 1 "…and never retried: the refusal stands (a retry would wait --retry-wait)"
has "$T/out" "canary-probe: spare: FAILED — dispatch refused to schedule it (exit 1): dispatch: main is not on origin" "…with its words"
check "$(P --branch trunk --login main --retry-wait 0)" 0 "--branch names the branch dispatch is asked about"
has "$T/dispatch.calls" "trunk --probe --model haiku --account main" "…and passes it"
rm -f "$T/refuse.spare"

echo "--login, and what cannot be read"
reset; echo 1 > "$T/beats.main"
check "$(P --login main --retry-wait 0)" 0 "--login main"
check "$(cat "$T/dispatch.calls")" "main --probe --model haiku --account main --force --on here --model-why canary-probe: cheapest interactive login probe --account-why canary-probe: test this login's first turn" "…probes that one only"
: > "$T/account.calls"; : > "$T/dispatch.calls"
check "$(P --login acct-out --retry-wait 0)" 0 "--login of a logged-out login: skipped, not a failure"
has "$T/account.calls" "logged-out --label acct-out --probe --json" "…after the auth-only road asked whether its marker is stale"
check "$(wc -l < "$T/dispatch.calls" | tr -d ' ')" 0 "…and a marker that holds: never run"
reset; touch "$T/signedin.acct-out"; echo 1 > "$T/beats.acct-out"
check "$(P --login acct-out --retry-wait 0)" 0 "a stale marker (signed back in by hand): probed after all"
has "$T/out" "canary-probe: acct-out: ok — first turn reached" "…and its first turn clears the login's old verdict"
rm -f "$T/signedin.acct-out"
reset; echo 1 > "$T/beats.acct-ends"
check "$(P --login acct-ends --retry-wait 0)" 0 "--login of a login near its end: skipped, not a failure"
has "$T/account.calls" "expiring --label acct-ends --json" "…after its end was read again (the listing is cached)"
has "$T/out" "canary-probe: acct-ends: skipped — login ends in 3 h" "…and still refusing: skipped with its reason"
hasnt "$T/dispatch.calls" "--account acct-ends " "  …never run"
reset; touch "$T/renewed.acct-ends"; echo 1 > "$T/beats.acct-ends"
check "$(P --login acct-ends --retry-wait 0)" 0 "a login renewed since its end was read: probed after all"
has "$T/out" "canary-probe: acct-ends: ok — first turn reached" "…its first turn reached"
reset; touch "$T/renewed.acct-ends" "$T/broken.expiring"
check "$(P --login acct-ends --retry-wait 0)" 0 "an end that cannot be read again: the cached refusal stands"
hasnt "$T/dispatch.calls" "--account acct-ends " "  …never run"
rm -f "$T/renewed.acct-ends" "$T/broken.expiring"
check "$(P --login nobody)" 2 "--login of a login that is no enabled row here: refused"
has "$T/out" "nobody: no enabled claude login set up here" "…said"
check "$(P --login parked)" 2 "--login of a parked one: refused too"
touch "$T/account.broken"
check "$(P)" 2 "an account that reads no rows: exit 2, nothing probed"
has "$T/out" "no login rows read" "…said"
rm -f "$T/account.broken"
echo '[]' > "$T/rows.json"
check "$(P)" 0 "no enabled login here: nothing to probe, not a failure"
has "$T/out" "nothing to probe" "…said"
echo 'not json' > "$T/rows.json"
check "$(P)" 2 "rows that are not JSON: exit 2"
check "$(P --nope)" 2 "an unknown flag: refused"

echo
[ "$fails" -eq 0 ] && echo "all canary-probe tests pass" || { echo "$fails canary-probe test(s) FAILED"; exit 1; }

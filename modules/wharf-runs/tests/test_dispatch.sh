#!/usr/bin/env bash
# Tests for bin/dispatch and bin/dispatch-rc — scratch HOME and a scratch origin; stand-ins for
# launchctl, claude, ssh, screen, open and yabai. No launchd job, screen, window or real
# session is touched.
#   bash modules/wharf-runs/tests/test_dispatch.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
# A dispatch session runs this suite inside its own run: its depth, brief and marker would change
# what is tested (re-review 2026-10-05: "a person's run is depth 1" failed under DISPATCH_DEPTH=1).
unset WEEKLY_RUN CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED AUTOFINISH_STATE_DIR CLAUDE_CODE_DISABLE_BACKGROUND_TASKS DISPATCH_DEPTH DISPATCH_BRIEF DISPATCH_LABEL DISPATCH_LOG DISPATCH_YEAR \
      DISPATCH_MAX_DEPTH DISPATCH_MAX_RUNS DISPATCH_MAX_H DISPATCH_FINISH_MAX_H DISPATCH_CHECK_STOP_S DISPATCH_SCRATCH_ROOT \
      RUN_SEED_DEPTH RUN_SEED_BRIEF RUN_SEED_LABEL RUN_SEED_LOG RUN_SEED_YEAR \
      DISPATCH_MANAGER DISPATCH_MANAGER_ACCOUNT DISPATCH_MANAGER_HOST DISPATCH_PLAN DISPATCH_PLAN_SPACE DISPATCH_TASK ASK_ACCOUNT DISPATCH_REPO DISPATCH_PIN DISPATCH_HOST_PIN DISPATCH_HOST_PIN_WHY DISPATCH_HOST_PREFER CLAUDE_CODE_SESSION_ID \
      DISPATCH_SKIPPER DISPATCH_SKIPPER_ACCOUNT DISPATCH_SKIPPER_HOST DISPATCH_SHIP DISPATCH_MODE \
      DISPATCH_ORIGIN DISPATCH_LOADED_AT DISPATCH_QUEUE_NOW DISPATCH_HOST DISPATCH_EVENT_AT
# (the last two lines: a run's own skipper — session-asks R1 — would name itself the skipper of every test run)
# and every other DISPATCH_* a run carries, by pattern: a fixed list goes stale (AGENTS.md's trap; a stray
# DISPATCH_QUEUE_NOW shifted every rank and lease case: the queue's second review, item 19)
unset $(compgen -v | grep '^DISPATCH_')
unset REGATTA_QUEUE_ACTOR CLAUDECODE CODEX_SESSION_ID CODEX_THREAD_ID AGY_SESSION_ID AGY_CLI GEMINI_SESSION_ID GEMINI_CLI   # who the caller is
export BUILDERCOIN_PUBLISH=off   # a coin row's detached put onto the hosts ref (buildercoin's publish): none in a suite
# The caller's login dir too: from a acct-c session (~/.acct-c) dispatch read the real dir's
# trust, took the headless path, and 26 screen cases failed (2026-10-06). Cases that want one set it.
unset CLAUDE_CONFIG_DIR CLAUDE_CODE_OAUTH_TOKEN   # an inherited token would make every run a token login
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/ (B7: the suites moved to tests/)
T=$(mktemp -d /tmp/wr-disp.XXXXXX 2>/dev/null || mktemp -d) && [ -n "$T" ] || { echo "FAIL: no scratch dir"; exit 1; }
trap 'rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
# the fixture before the lookup below: what the cases expect is read from the same config dir the
# tools read, so a Mac's own overlay (its marker) is never the expectation (suites-host, 2026-10-20)
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"   # the suite's own config dir, never the login's (config_fixture.sh)
printf 'laptop:physical attached USB device\nlaptop:daemon local daemon\nbuildbox:physical attached USB device\nbuildbox:harness reviewed harness placement\nstudio2:lan private LAN endpoint\n' > "$(cfg_own wharf-runs/pin-reasons)"
require_process_probe test_dispatch || exit $?
# peers, found as dispatch finds them (the core's tool()): keel (M4), helm's stalls_tick.py (the
# overlay's until B12), wharf's /finish (module_path); the overlay's checkout (overlay_root), else ""
eval "$(python3 - "$B/../lib" <<'CORE'
import shlex, sys
sys.path.insert(0, sys.argv[1])
import core_path
core_path.require()
import common
w, old = common.module_path("wharf"), common.overlay_root()
for k, v in (("KEEL", common.tool("keel")), ("STALLS_TICK", common.tool("stalls_tick.py")), ("HELMLIB", common.tool("helmlib.py")),
             ("FINISH_SKILL", w / "skills" / "finish" / "SKILL.md" if w else None),
             ("LEGACY", old if old and (old / "bin").is_dir() else None)):
    print("%s=%s" % (k, shlex.quote(str(v) if v else "")))
CORE
)"
fails=0; failed=()
QUIET=   # the parts' replay switch (below): never the caller's, or every assertion would pass unread
# helm's ask and helm as the run prompt names them: stand-ins, so the prompt cases do not depend on
# which overlay this Mac has (G22's case sets DISPATCH_HELM empty: helm not installed)
export DISPATCH_ASK="$T/peer/bin/ask" DISPATCH_HELM="$T/peer/bin/helm"
# scheduled times relative to today, inside the year launchd's yearless calendar can hold: a fixed
# date went past and failed 5 cases (2026-10-04); one a year ahead is now refused
FUT=$(days_from_now 30); FY=${FUT%%-*}; FM=$((10#${FUT:5:2})); FD=$((10#${FUT:8:2}))
E2=$(days_from_now 60); EM=$((10#${E2:5:2})); ED=$((10#${E2:8:2}))
fail() { [ -z "${QUIET:-}" ] || return 0; echo "  FAIL $1"; failed+=("$1"); fails=$((fails+1)); }
# local check(): honours $QUIET and routes failures through fail() (kept as variant of suite.sh)
check() { [ -z "${QUIET:-}" ] || return 0; broke check "$@" && { failed+=("broken call: $*"); fails=$((fails+1)); return; }; if [ "$1" = "$2" ]; then echo "  ok   $3"; else fail "$3: expected [$2] got [$1]"; fi; }
# a miss prints the log's head and its end: a crash's last lines name the exception (nightly-red-1220 read one without them)
shown() { sed 's/^/         | /' "$1" | awk 'NR <= 20 { print; next } { t[NR % 20] = $0 }
  END { if (NR > 40) print "         | ..."; for (i = (NR > 40 ? NR - 19 : 21); i <= NR; i++) print t[i % 20] }'; }
has()   { [ -z "${QUIET:-}" ] || return 0; broke has "$@" && { failed+=("broken call: $*"); fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1"; then echo "  ok   $3"; else fail "$3: missing [$2]"; shown "$1"; fi; }
hasnt() { [ -z "${QUIET:-}" ] || return 0; broke hasnt "$@" && { failed+=("broken call: $*"); fails=$((fails+1)); return; }; if [ ! -f "$1" ]; then fail "$3: no file $1 to read"; elif grep -qF -- "$2" "$1"; then fail "$3: unexpected [$2]"; shown "$1"; else echo "  ok   $3"; fi; }
# rcpt LOG N: the last N receipts beside LOG (attempts.py, queue-root-cause S18), a word each, then how many tries they are
rcpt() { python3 -c '
import json, os, sys
rows = [json.loads(x) for x in open(os.path.join(os.path.dirname(sys.argv[1]), "attempts.jsonl"))][-int(sys.argv[2]):]
print(" ".join(":".join([r["event"]] + [r[k] for k in ("outcome", "gate") if r.get(k)]) for r in rows), len({r["attempt"] for r in rows}))' "$1" "$2" 2>&1; }
rcptf() { python3 -c '
import json, os, sys
r = json.loads(open(os.path.join(os.path.dirname(sys.argv[1]), "attempts.jsonl")).read().splitlines()[-1])
print(" ".join(str(r.get(k)) for k in sys.argv[2:]))' "$@" 2>&1; }   # LOG FIELD…: fields of the last receipt
# Parts (ci-parallel, dispatch-split, 2026-11-22): this suite is one sequential narrative of about 2,000 assertions, and
# it ran 1,098 s of the PR check's Linux share on one runner. TEST_DISPATCH_PART=k/n (n from 1 to 4; unset: the whole
# suite, exactly as before) runs part k of n, and check.sh's shards dispatch-1 to dispatch-4 run the four parts as jobs
# of their own. The narrative is cut into numbered sections (the `# ---- part N` comments), each between an `if part_on N`
# and its `fi`, balanced on a Linux run's seconds; with n below 4, part k takes the sections numbered k modulo n.
# What a later section reads of an earlier one stays outside the `if`s, so every part builds the same fixture: a helper,
# a stand-in script, a config key, a branch (`fi   # replayed in every part`), or a whole short section run with its
# assertions silenced (QUIET, below), when what it leaves behind is more than a few lines. Silenced or lifted code holds no
# assertion that counts: the parts' `ok` lines add up to the whole's (proved by comparing both lists, 2026-11-22).
# A new case goes inside a section. A section that reads what another leaves behind needs that in a gap, which a part that
# fails on a missing helper, variable or file says at its first case.
PART_K=0; PART_N=1
case "${TEST_DISPATCH_PART:-}" in
  "") ;;
  [1-4]/[1-4]) PART_K=${TEST_DISPATCH_PART%/*}; PART_N=${TEST_DISPATCH_PART#*/}
    [ "$PART_K" -le "$PART_N" ] || { echo "FAIL TEST_DISPATCH_PART must be k/n with k no more than n, got [$TEST_DISPATCH_PART]"; exit 2; } ;;
  *) echo "FAIL TEST_DISPATCH_PART must be k/n with n from 1 to 4, got [$TEST_DISPATCH_PART]"; exit 2 ;;
esac
part_on() { [ "$PART_K" = 0 ] || [ $(( ($1 - 1) % PART_N + 1 )) = "$PART_K" ]; }   # section N runs in this part
# a part that skips the sections which set these starts with the values they would hold
PL=org.example.claude.dispatch.repo.demo.${FUT//-/}0410
BLOB=$(printf '# demo brief\n' | git hash-object --stdin)
# a blueprint's front matter is read by PyYAML, installed per user on these Macs: keep its site when HOME
# moves below (bin/blueprintlib.py; dispatch --next and pickup seed read blueprints, wharf-on-orca S5)
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/home"; mkdir -p "$HOME/Library/LaunchAgents"
FOLD="$HOME/.sheepfold"   # Sheepfold's folder, where dispatch writes its child links (header, The child link)
SCHEDULE_PROJECTS="$HOME/projects";  # the queue cases move HOME later; peer placement still uses this root
# a recursive delete under HOME goes through rm_own: only under this suite's own $T, so a block of the
# suite run outside it (its HOME the real one; F2, 2026-10-25) deletes nothing (the core's check, home_rm)
export ACCOUNTS_FILE="$T/no-accounts.json"   # no registry unless a case names one: the default is the config dir's lighthouse/accounts.json, the real one (B9)
# a repo with a seeded branch on a bare origin
git init -q --bare "$T/origin.git"
git init -q -b main "$T/repo"; cd "$T/repo" || exit 1
git config user.email t@t; git config user.name t
git remote add origin "$T/origin.git"
echo x > f; git add f; git commit -qm init
# opted in to the workflow, untracked and excluded in the main checkout (which load_workflow reads for every
# worktree): wharf's `checkpoint.py push`, which the lifetime-end cases run for real, pushes only a repo that asked
mkdir -p .claude && echo '{"checkpoint": true}' > .claude/workflow.json && echo ".claude/workflow.json" >> .git/info/exclude
BR=claude/laptop/2026-10-02-demo
git checkout -q -b $BR
mkdir -p docs/handoff; echo "# demo brief" > docs/handoff/2026-10-02-demo.md
git add .; git commit -qm seed
git checkout -q main
git branch -q $BR.copy $BR
git update-ref refs/heads/claude/laptop/2026-10-02-nobrief main
# a spawn out of confidential scope `node` (confidential-reach S5, S6): a seed whose .review vouches for its
# brief, its origin the scope's marker — kept local too, as `pickup seed --from` leaves it
NM="confidential:$(printf node | shasum -a 256 | cut -c1-8)"; PM="confidential:$(printf pub | shasum -a 256 | cut -c1-8)"
RB=claude/laptop/2026-10-02-spawn
review() {   # BRIEF ORIGIN [JUDGE]: a .review's JSON for BRIEF, as pickup's review_brief writes it
  printf '{"review": "confidential-reach S5", "origin": "%s", "sha256": "%s", "scan": "clean", "judge": "%s"}\n' \
    "$2" "$(shasum -a 256 "$1" | cut -d' ' -f1)" "${3:-clean}"
}
git checkout -q -b $RB main
mkdir -p docs/handoff; echo "# spawn brief" > docs/handoff/2026-10-02-spawn.md
review docs/handoff/2026-10-02-spawn.md "$NM" > docs/handoff/2026-10-02-spawn.review
git add docs/handoff/2026-10-02-spawn.md docs/handoff/2026-10-02-spawn.review; git commit -qm "seed: spawn"
git checkout -q main
# publish the branches to the scratch origin without a push verb in this file's text
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$BR:refs/heads/$BR" "$RB:refs/heads/$RB" "main:refs/heads/claude/laptop/2026-10-02-nobrief" >/dev/null 2>&1 \
  || cp -R "$T/repo/.git/." "$T/origin.git/"
git branch -q -D $BR $BR.copy
# No contract file is needed for scheduling or firing a seeded run.
cat > "$T/launchctl" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
case "\$1" in print) [ -f "$T/running.\${2##*/}" ] && printf '\tstate = running\n';; esac
exit 0
EOF
cat > "$T/claude" <<EOF
#!/bin/sh
env >> "$T/env.calls"; echo "claude \$*" >> "$T/claude.calls"; pwd >> "$T/claude.calls"; echo ok
EOF
cat > "$T/ssh" <<EOF
#!/bin/sh
echo "ssh \$*" >> "$T/ssh.calls"
case "\$*" in *ConnectTimeout*) exit \${STUB_PROBE_RC:-0};; esac
[ -z "\${STUB_SSH_OUT:-}" ] || echo "\$STUB_SSH_OUT"
exit \${STUB_SSH_RC:-0}
EOF
chmod +x "$T/launchctl" "$T/claude" "$T/ssh"
export DISPATCH_LAUNCHCTL="$T/launchctl" DISPATCH_CLAUDE="$T/claude" DISPATCH_SSH="$T/ssh"
# the runs below stay on this Mac unless a test names a host: the default (the dispatch host) is tested on its own
export DISPATCH_DEFAULT_ON=
export DISPATCH_QUEUE_START_PAUSE=0   # a start word's retry after a lost swap waits no pause here (queue-claim-dead)
# the runs below run here, as launchd would fire them (it sets DISPATCH_LABEL); without a label a run
# goes through launchd a minute out ("a direct run" below)
export DISPATCH_LABEL=org.example.claude.dispatch.repo.test-direct
# dateat comes from config_fixture.sh (BSD's -r or GNU's -d @).
pst() { TZ=UTC LC_ALL=C ps -o lstart= -p "$1" | xargs; }   # what dispatch records as proc_start
# what a peer is told to run: its own core, the checkout its config dir's `home` names, read there
RBIN='"$(head -1 "${REGATTA_CONFIG:-$HOME/.config/regatta}/home" 2>/dev/null)/modules/wharf-runs/bin/dispatch"'

# ---- part 1: schedule
if part_on 1; then
echo "schedule"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --note "build only" >/dev/null
# one job per scheduled run: org.example.claude.dispatch.<repo>.<topic>.<fire minute>
fi
pl() { ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.demo.[0-9]*.plist 2>/dev/null; }
if part_on 1; then
P=$(pl)
check "$(basename "$P")" "org.example.claude.dispatch.repo.demo.${FUT//-/}0410.plist" "the label carries the fire minute"
has "$P" "<key>Month</key><integer>$FM</integer><key>Day</key><integer>$FD</integer><key>Hour</key><integer>4</integer><key>Minute</key><integer>10</integer>" "calendar keys"
has "$P" "<string>build only</string>" "note travels"
has "$P" "DISPATCH_LABEL" "label for self-removal"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --if-room >/dev/null
has "$(pl)" "<string>--if-room</string>" "--if-room travels to the fired run (the sounding queue's budget gate)"
env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
has "$(pl)" "<key>DISPATCH_DEPTH</key><string>1</string>" "a person's run is depth 1 of a chain"
env -u DISPATCH_LABEL DISPATCH_DEPTH=2 "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
has "$(pl)" "<key>DISPATCH_DEPTH</key><string>3</string>" "  a run's session schedules one deeper"
env -u DISPATCH_LABEL DISPATCH_DEPTH=5 "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" > "$T/out" 2>&1; check "$?" "2" "  past depth 5: refused"
has "$T/out" "a person starts the next" "  saying who starts it"
env -u DISPATCH_LABEL RUN_SEED_DEPTH=5 "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null 2>&1; check "$?" "2" "  RUN_SEED_DEPTH (a session started before the rename) counts too"
has "$T/calls" "bootstrap gui/" "job loaded"
python3 -c 'import plistlib,sys; plistlib.load(open(sys.argv[1], "rb"))' "$P" && echo "  ok   plist lints" || fail "plist lint"
check "$(ls "$HOME"/Library/LaunchAgents | grep -c '\.dispatch\.')" "0" "  the run's job never in LaunchAgents: a file new there is a \"may run in the background\" notice (quiet-dispatch)"
RJD="$HOME"/.local/state/wharf-runs/jobs
has "$T/calls" "bootstrap gui/$(id -u) $RJD/org.example.claude.dispatch.repo.demo.${FUT//-/}0410.plist" "  …loaded from the run jobs' folder"
check "$(ls "$HOME"/Library/LaunchAgents | grep -c 'jobs-load')" "0" "  a stub launchctl: no login loader written (launchd's own launchctl only)"
# the loader's job: dispatch --load-jobs runs jobguard.py's load with this host's launchctl and domain
: > "$T/calls"; touch -t 202601010000 "$HOME"/.local/state/wharf-runs/jobs/*.plist   # older than its age: a login's
"$B/dispatch" --load-jobs > "$T/out" 2>&1; check "$?" "0" "--load-jobs: the login loader's pass, exit 0"
has "$T/calls" "print gui/$(id -u)/org.example.claude.dispatch.repo.demo.${FUT//-/}0410" "  …asking launchd whether it holds each run job"

echo "epoch time"
fi
EP=$(python3 -c 'import datetime,sys; print(int(datetime.datetime.strptime(sys.argv[1], "%Y-%m-%d %H:%M").timestamp()))' "$E2 07:09")
# a stand-in for bin/account: STUB_ACCT says what pick answers, STUB_LIMITS what limits LABEL says;
# STUB_NOISE is a line printed to stderr first, ahead of any JSON (a future warning)
TOKF="$T/acct-tok/.oauth-token"   # the token row's file, named through a variable (the publish gate's credential scan)
cat > "$T/acct" <<EOF
#!/bin/sh
echo "account \$*" >> "$T/acct.calls"
[ -n "\${STUB_NOISE:-}" ] && echo "\$STUB_NOISE" >&2
case "\$1" in
  which) [ -n "\${STUB_WHICH:-}" ] && echo "\$STUB_WHICH"; exit 0;;
  # as the real verb: an object naming its account on stdin, else exit 1 (account's cmd_overdraw_log)
  overdraw-log) in=\$(cat); echo "overdraw-log stdin \$in" >> "$T/acct.calls"
        case "\$in" in *'"account":"'?*) echo "overdraw on acct-c: logbook issue #7 opened"; exit 0;; esac
        echo "account overdraw-log: stdin holds no overdraw" >&2; exit 1;;
  pick) case "\$*" in *"--room fable"*)   # the principal tier's S6: STUB_ROOM answers a Fable pick
          case "\${STUB_ROOM:-room}" in
            room) echo '{"account": "acct-c", "primary": false, "env": {"CLAUDE_CONFIG_DIR": "$HOME/.acct-c"}, "reason": "week 10% < 90%; Fable'"'"'s week 37%", "skipped": [["acct-p", "no Fable on its plan (pro): --room fable"]]}';;
            full) echo '{"account": null, "skipped": [["acct-p", "no Fable on its plan (pro): --room fable"], ["acct-a", "Fable'"'"'s week 100% ≥ 95% (week ceiling); resets Fri 08:00"]]}'; exit 3;;
            week) echo '{"account": null, "skipped": [["acct-a", "Fable'"'"'s week 100% ≥ 95% (week ceiling); resets Fri 08:00"]]}'; exit 3;;
            pro) echo '{"account": null, "skipped": [["acct-a", "no Fable on its plan (pro): --room fable"]]}'; exit 3;;
            mixed) echo '{"account": null, "skipped": [["acct-c", "extra usage on: work here may bill past the plan; Fable room unknown (no reading)"]]}'; exit 3;;
            none) echo "account: no registry" >&2; exit 4;;
          esac; exit 0;; esac
        case "\${STUB_ACCT:-none}" in
          f) echo '{"account": "acct-c", "primary": false, "env": {"CLAUDE_CONFIG_DIR": "$HOME/.acct-c"}, "reason": "week 10% < 90%", "skipped": []}';;
          tok) case "\$*" in *"--chrome"*) echo '{"account": "acct-c", "primary": false, "env": {"CLAUDE_CONFIG_DIR": "$T/acct-c"}, "reason": "week 10% < 90%", "skipped": [["acct-tok", "setup-token login (inference-only): cannot serve Claude in Chrome"]]}' ;;
               *) echo '{"account": "acct-tok", "primary": false, "env": {"CLAUDE_CONFIG_DIR": "$T/acct-tok"}, "token_login": true, "token_file": "$TOKF", "reason": "week 10% < 30%", "skipped": []}' ;; esac;;
          acct-a) echo '{"account": "acct-a", "primary": true, "env": {}, "reason": "week 20% < 95%", "skipped": [["acct-c", "repo is own'"'"'s: it runs on acct-a only (tenants)"]]}';;
          short) echo '{"account": null, "skipped": [["acct-c", "week 95% ≥ 90%"], ["acct-a", "week 99% ≥ 95%"]]}'; exit 3;;
          cool) echo "\$STUB_COOL"; exit 3;;   # a pick's answer the case writes whole (a refusal past 200 characters)
          # an overdraw (account's header, "Overdraw"): only a pick that asked for one gets it, as the real one
          over) case "\$*" in *"--overdraw --job "?*) ;; *) echo '{"account": null, "skipped": [["acct-c", "week 95% ≥ 90%"]]}'; exit 3;; esac
                echo '{"account": "acct-c", "primary": false, "env": {"CLAUDE_CONFIG_DIR": "$HOME/.acct-c"}, "reason": "week 95% < 100% (overdraw: no login was under its bar), 5h 10% ≤ 50%; past its own bar: week 95% ≥ 90% (week ceiling)", "skipped": [["acct-a", "week 99% ≥ 70% (week ceiling)"]], "overdraw": {"account": "acct-c", "bar": "week 95% ≥ 90% (week ceiling)", "week": 95, "resets": null, "job": "x"}}';;
          never) echo '{"account": null, "skipped": [["acct-c", "extra usage on: work here may bill past the plan"], ["acct-a", "same login as acct-c (a@b)"]]}'; exit 3;;
          guard) echo '{"account": null, "skipped": [["acct-c", "not signed in: its home holds no login"], ["acct-a", "its login cannot be checked: no logins file here"]]}'; exit 3;;
          ends) echo '{"account": null, "skipped": [["acct-c", "login ends in 3 h (Wed 15:00), under login_min_left 6 h: a run would outlive it"]]}'; exit 3;;
          probed) echo '{"account": null, "skipped": [["acct-c", "its last probe start (Sat 04:30) reached no first turn (the last beat: none); a probe that reaches one clears it (canary-probe --login acct-c)"], ["acct-a", "its last probe start (Sat 04:31) reached no first turn (the last beat: none); a probe that reaches one clears it (canary-probe --login acct-a)"]]}'; exit 3;;
          loggedout) echo '{"account": null, "skipped": [["acct-c", "logged out (claude auth status) — run claude auth login"]]}'; exit 3;;
          none) echo "account: no registry" >&2; exit 4;;
          junk) echo "account: probe timed out" >&2; echo "not json"; exit 1;;
          crashed) exit 1;;
          tenancy-timeout) echo '{"account": null, "skipped": [["acct-c", "Drive config read timed out: repo: tenancy does not read and has no last good copy (closed until it reads)"]]}'; exit 3;;
          tenancy-broken) echo '{"account": null, "skipped": [["acct-c", "repo: tenancy does not read and has no last good copy (closed until it reads)"]]}'; exit 3;;
          empty) exit 0;;
          invalid) echo '{}'; exit 0;;
        esac;;
  # limits --all: STUB_ALL says whether the primary row may run the repo
  limits) [ "\$2" = --all ] && case "\${STUB_ALL:-none}" in
          free) echo '[{"label": "acct-a", "primary": true, "denied": null}, {"label": "acct-c", "primary": false, "denied": null}]'; exit 0;;
          denied) echo '[{"label": "acct-a", "primary": true, "denied": "repo"}, {"label": "acct-c", "primary": false, "denied": null}]'; exit 0;;
          noprimary) echo '[{"label": "acct-c", "primary": false, "denied": null}]'; exit 0;;
          empty) echo '[]'; exit 0;;   # no registry file: the real limits prints an empty list
          *) echo "account: the overlay does not read" >&2; exit 1;;
        esac
        case "\${STUB_LIMITS:-ok}" in
          pending) echo '{"account": null, "skipped": [["tenancy", "node-up tenancy is pending, so every repo is closed"]]}'; exit 3;;
          ok) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": {\"seven_day_resets\": $EP}, \"eligible\": true, \"why\": \"week 10%\"}]";;
          denied) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": null, \"eligible\": false, \"why\": \"repo is own's: it runs on acct-a only (tenants)\", \"denied\": \"repo\"}]";;
          overage) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": {\"seven_day_resets\": $EP}, \"eligible\": false, \"why\": \"extra usage on\", \"overage\": true}]";;
          short) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": {\"seven_day_resets\": $EP}, \"eligible\": false, \"why\": \"week 95% over its 90% ceiling\"}]";;
          same) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": {\"seven_day_resets\": $EP}, \"eligible\": false, \"why\": \"same login as acct-a (a@b), so its limits are acct-a\", \"same_as\": \"acct-a\"}]";;
          unknown) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": null, \"eligible\": false, \"why\": \"limits unknown (no probe answered, none cached)\"}]";;
          fable) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": {\"plan\": \"max\", \"fable\": true, \"fable_week\": 37, \"seven_day_resets\": $EP}, \"eligible\": true, \"why\": \"week 10%\"}]";;
          nofable) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": {\"plan\": \"pro\", \"fable\": false, \"seven_day_resets\": $EP}, \"eligible\": true, \"why\": \"week 10%\"}]";;
          lends) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": {\"seven_day_resets\": $EP}, \"eligible\": true, \"why\": \"week 10%\", \"lends\": true}]";;
          ending) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": {\"seven_day_resets\": $EP}, \"eligible\": false, \"why\": \"login ends in 3 h\", \"login_end_off\": \"login ends in 3 h\"}]";;
          guard) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$HOME/.\$2\"}, \"limits\": null, \"eligible\": false, \"why\": \"not signed in: its home holds no login\", \"login_off\": \"not signed in: its home holds no login\"}]";;
          tok) echo "[{\"label\": \"\$2\", \"provider\": \"claude\", \"primary\": false, \"here\": true, \"token_login\": true, \"env\": {\"CLAUDE_CONFIG_DIR\": \"$T/\$2\"}, \"token_file\": \"$T/\$2/.oauth-token\", \"limits\": {\"seven_day_resets\": $EP}, \"eligible\": true, \"why\": \"week 10%\"}]";;
          fail) echo "account: no such label \$2" >&2; exit 1;;
        esac;;
esac
EOF
chmod +x "$T/acct"
if part_on 1; then
"$B/dispatch" $BR --repo "$T/repo" --at "@$EP" >/dev/null
check "$(pl | wc -l | tr -d ' ')" "1" "rescheduling replaces the pending job"
P=$(pl)
has "$P" "<key>Month</key><integer>$EM</integer><key>Day</key><integer>$ED</integer><key>Hour</key><integer>7</integer><key>Minute</key><integer>9</integer>" "@epoch becomes local clock keys (leading zeros too)"

echo "on another host"
fi
mkdir -p "$HOME/projects"; ln -s "$T/repo" "$HOME/projects/other"
if part_on 1; then
env -u DISPATCH_LABEL DISPATCH_DEPTH=2 "$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "@$EP" --note "it's a note" >/dev/null
has "$T/ssh.calls" "ssh buildbox-ssh" "goes over ssh"
has "$T/ssh.calls" "DISPATCH_DEPTH=2 $RBIN" "  the chain's depth travels (the peer adds one), to the peer's own core"
has "$T/ssh.calls" "--at @$EP" "epoch, not a clock time, crosses the wire"
has "$T/ssh.calls" "note" "note quoted through"
fi
printf '{"repos": {"k": {}, "o": {}}, "scopes": {"node": {"repos": ["k"], "confidential": true}, "pub": {"repos": ["o"]}}}\n' > "$T/origin-repos.json"
if part_on 1; then
env -u DISPATCH_LABEL DISPATCH_DEPTH=2 CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$HOME/projects/other" --on buildbox --at "@$EP" --origin node >/dev/null
has "$T/ssh.calls" "--origin $NM" "--origin travels to the dispatch host (S5), as the marker its review names (S6: never the name)"
# scheduled there: the asking session is recorded as handed off, so tidy closes its window once idle
fi
HO="$HOME/Library/Caches/run-seed/handoffs"; rm_own "$HO"
# the asking session sits on the branch it hands off, in the repo it names: its own repo, on $BR
git clone -q -b "$BR" "$T/origin.git" "$T/caller" && ln -s "$T/caller" "$HOME/projects/caller"
git init -q "$T/elsewhere" && git -C "$T/elsewhere" checkout -q -b "$BR"
hand() { local dir=$1 sid=$2; shift 2; (cd "$dir" && CLAUDE_CODE_SESSION_ID=$sid env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$HOME/projects/caller" --on buildbox --at "@$EP" "$@" >/dev/null 2>"$T/hand.$sid.err"); }
rec() { [ -f "$HO/$1.json" ] && echo recorded || echo none; }
TP="$HOME/Library/LaunchAgents/org.example.claude.dispatch-tidy.plist"
# the peer only raised a landing waiting there (force-any): no build was sent, so no dispatched record and no hand-off
if part_on 1; then
STUB_SSH_OUT="dispatch: $BR's finish waits in the queue: raised in place, no build queued (dispatch --queue)" hand "$T/caller" sess-raised --priority high
check "$(rec sess-raised) $(ls "$(git -C "$T/caller" rev-parse --absolute-git-dir)/claude/dispatched" 2>/dev/null | wc -l | tr -d ' ')" "none 0" \
  "a peer's raise in place: no hand-off and no dispatched record here"
hand "$T/caller" sess-none
check "$(grep -c dispatch-tidy-soon "$T/calls")" "0" "  a Mac with no tidier installed gets no tidy-soon (opt-in per Mac)"
touch "$TP"   # the tidier installed (schedule-tidy); taken away again below, before any run reads it
hand "$T/caller" sess-on
check "$(python3 -c 'import json,sys; h=json.load(open(sys.argv[1])); print(h["to"], h["what"])' "$HO/sess-on.json" 2>&1)" "buildbox dispatch" "  the asking session is recorded as handed off to buildbox"
has "$T/calls" "org.example.claude.dispatch-tidy-soon.plist" "  and a tidy within minutes is loaded, not the 10-minute pass (tidy-soon)"
rm -f "$TP"
hand "$T/caller" sess-probe --probe; check "$(rec sess-probe)" "none" "  a probe hands nothing off: its window stays"
hand "$T/repo" sess-other; check "$(rec sess-other)" "none" "  another branch than the caller's own (/later): nothing recorded"
hand "$T/elsewhere" sess-else; check "$(rec sess-else)" "none" "  the same branch name in another repo: nothing recorded"
printf '#!/bin/sh\nexit 1\n' > "$T/ssh-fail"; chmod +x "$T/ssh-fail"
DISPATCH_SSH="$T/ssh-fail" hand "$T/caller" sess-fail
check "$? $(rec sess-fail)" "1 none" "  a failed one: its exit code kept, nothing recorded — the window stays"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "$FUT 04:10" 2>/dev/null; check "$?" "2" "a bare clock time with --on is refused"

: > "$T/ssh.calls"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox 2>/dev/null; check "$?" "0" "--on without --at: now on the peer, not here"
has "$T/ssh.calls" "--at @" "  an epoch a minute and a half out"
echo "the default host: the dispatch host, the laptop as fallback (the owner, 2026-10-13)"
fi
dflt() { env -u DISPATCH_LABEL DISPATCH_DEFAULT_ON=buildbox DISPATCH_HOST="${DH:-laptop}" "$B/dispatch" $BR --repo "$HOME/projects/other" "$@"; }
plo() { ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.other.demo.[0-9]*.plist 2>/dev/null; }
n_here() { plo | wc -l | tr -d ' '; }
if part_on 1; then
rm -f $(plo); : > "$T/ssh.calls"
dflt >/dev/null 2>&1; check "$?" "0" "a run with no host named goes to the dispatch host"
has "$T/ssh.calls" "ConnectTimeout=10" "  probed first (--fallback here)"
has "$T/ssh.calls" "$RBIN" "  then scheduled there"
check "$(n_here)" "0" "  nothing scheduled here"
: > "$T/ssh.calls"
STUB_PROBE_RC=255 dflt >/dev/null 2>"$T/err"; check "$?" "0" "the dispatch host unreachable…"
has "$T/err" "scheduling it on this Mac instead" "  …the laptop takes it, and says so"
check "$(n_here)" "1" "  scheduled here"
rm -f $(plo); : > "$T/ssh.calls"
dflt --on here >/dev/null 2>&1; check "$(wc -l < "$T/ssh.calls" | tr -d ' ') $(n_here)" "0 1" "--on here: this Mac, no ssh"
rm -f $(plo); : > "$T/ssh.calls"
DH=buildbox dflt >/dev/null 2>&1; check "$(wc -l < "$T/ssh.calls" | tr -d ' ') $(n_here)" "0 1" "on the dispatch host itself: there, no ssh"
rm -f $(plo); : > "$T/ssh.calls"
dflt --at "$FUT 04:10" >/dev/null 2>&1; check "$(wc -l < "$T/ssh.calls" | tr -d ' ') $(n_here)" "0 1" "a bare clock time stays here (ambiguous across hosts)"
: > "$T/ssh.calls"
rm -f $(plo)
STUB_PROBE_RC=3 dflt >/dev/null 2>"$T/err"; check "$? $(n_here)" "0 1" "a repo the dispatch host has no clone of: the laptop takes it"
rm -f $(plo); : > "$T/ssh.calls"
dflt --yolo >/dev/null 2>&1; check "$(wc -l < "$T/ssh.calls" | tr -d ' ') $(n_here)" "0 1" "a --yolo build stays here (the build Mac is disarmed: its launch would never start)"
D=$(git -C "$T/repo" rev-parse --path-format=absolute --git-common-dir)/claude/dispatched/demo
has "$D" "$BR" "a scheduled run is recorded for pickup (claude/dispatched/<topic>)"
rm -f $(plo); : > "$T/ssh.calls"
dflt --cancel >/dev/null 2>&1; check "$? $(n_here)" "0 0" "--cancel clears here…"
has "$T/ssh.calls" "--cancel" "  …and asks the dispatch host too"
hasnt "$T/ssh.calls" "DISPATCH_CANCEL_BY" "  an attended caller's leg is unmarked: the far side judges the fleet as before"
has "$T/ssh.calls" "DISPATCH_CANCEL_EXACT=1 " "  a typed --repo marks it exact: the far side reads no other repo's entry back (chrome-run-gaps' landing review)"
rm -f $(plo); : > "$T/ssh.calls"
CLAUDE_UNATTENDED=dispatch dflt --cancel >/dev/null 2>&1; check "$?" "0" "D4: an unattended --cancel…"
has "$T/ssh.calls" "DISPATCH_CANCEL_BY=- $RBIN" "  …marks the dispatch host's leg with the caller's run (none here: -): judged there as this caller (no unattended marker crosses ssh)"
rm -f $(plo); : > "$T/ssh.calls"
AUTOFINISH_CALLER_UNATTENDED=1 dflt --cancel >/dev/null 2>&1
has "$T/ssh.calls" "DISPATCH_CANCEL_BY=- $RBIN" "  so does a caller autofinish-run marked"
rm -f $(plo); : > "$T/ssh.calls"
DISPATCH_CANCEL_BY=s-run dflt --cancel >/dev/null 2>&1
has "$T/ssh.calls" "DISPATCH_CANCEL_BY=s-run $RBIN" "  a marked leg passes the caller's run on to its own hop"
rm -f $(plo); : > "$T/ssh.calls"
CLAUDE_UNATTENDED=dispatch DISPATCH_CANCEL_BY=s-run dflt --cancel >/dev/null 2>&1
has "$T/ssh.calls" "DISPATCH_CANCEL_BY=- $RBIN" "  an unattended caller's inherited marker is ignored: its own record names its run (the re-landing's finish review)"
rm -f $(plo); : > "$T/ssh.calls"
DISPATCH_CANCEL_NO_FLEET=1 dflt --cancel >/dev/null 2>&1
has "$T/ssh.calls" "DISPATCH_CANCEL_NO_FLEET=1 $RBIN" "  an older sender's marker is passed on as it came"
echo "  the dispatch host's leg's exit (engine-room-s4's fix round): a marked leg's refusal is 5, apart from any dispatch's 2"
rm -f $(plo); STUB_PROBE_RC=5 dflt --cancel > "$T/out" 2>&1; check "$?" "2" "  the leg's 5 (an entry refused there): this side exits 2"
has "$T/out" "refused an entry of this branch there" "    said"
rm -f $(plo); STUB_PROBE_RC=2 dflt --cancel > "$T/out" 2>&1; check "$?" "0" "  the leg's 2 (that dispatch's usage, or no such repo there): no refusal"
has "$T/out" "could not look (no such repo there?)" "    said as before"
rm -f $(plo); STUB_PROBE_RC=4 dflt --cancel > "$T/out" 2>&1; check "$?" "0" "  the leg's 4 (its queue torn, or its cancel in the outbox): said, exit 0 as on main (keel's lookout reads non-zero as refused)"
has "$T/out" "not done yet" "    said"
rm -f $(plo); DISPATCH_CANCEL_BY=s-run STUB_PROBE_RC=5 dflt --cancel > /dev/null 2>&1; check "$?" "5" "  a marked leg passes its hop's refusal on as 5"
rm -f $(plo); : > "$T/ssh.calls"
rm -f $(plo)
: > "$T/ssh.calls"
env -u DISPATCH_LABEL DISPATCH_DEFAULT_ON=auto DISPATCH_HOST=buildbox "$B/dispatch" $BR --repo "$HOME/projects/other" --cancel >/dev/null 2>&1
check "$? $(wc -l < "$T/ssh.calls" | tr -d ' ')" "0 0" "--cancel on the build Mac under auto: no ssh to itself (landing review 23)"

echo "the hosts are config: wharf-runs/ssh, wharf-runs/dispatch-host, wharf-runs/label-prefix"
KEYS="$(cfg_own wharf-runs)"
printf 'buildbox:buildbox-ssh\nStudio2:studio2-ssh\n' > "$KEYS/ssh"; : > "$T/ssh.calls"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on STUDIO2 --at "@$EP" >/dev/null 2>"$T/err"; check "$?" "0" "a second host the ssh key names is taken, case-blind"
has "$T/ssh.calls" "ssh studio2-ssh DISPATCH_HOST_PREFER=1 DISPATCH_HOST_PREFER_TYPED=1 DISPATCH_ARM=- DISPATCH_DEPTH=0 $RBIN" "  over its own alias, to its own core (a typed --on: its one-shot prefers that host, S12, and says it was typed: shared-queue S3)"
: > "$T/ssh.calls"
"$B/dispatch" $BR --repo "$HOME/projects/other" --pin studio2 --at "@$EP" > /dev/null 2> "$T/err12"; check "$?" "2" "pin-why: --pin HOST without --why is refused"
has "$T/err12" "only that host can do" "  …saying pins are for a run only that host can do"
has "$T/err12" "--why" "  …and naming --why"
check "$(wc -l < "$T/err12" | tr -d ' ')" "1" "  …in one line"
"$B/dispatch" $BR --repo "$HOME/projects/other" --pin here --why "   " --at "@$EP" > /dev/null 2> "$T/err12"; check "$?" "2" "  --why of whitespace only: refused"
"$B/dispatch" $BR --repo "$HOME/projects/other" --why "no pin" --at "@$EP" > /dev/null 2> "$T/err12"; check "$?" "2" "  --why without --pin or --requeue: refused"
"$B/dispatch" $BR --repo "$HOME/projects/other" --pin studio2 --why "first" --why "second" --at "@$EP" > /dev/null 2> "$T/err12"; check "$?" "2" "  --why given twice: refused"
"$B/dispatch" $BR --repo "$HOME/projects/other" --pin studio2 --why "lan: live system there" --at "@$EP" >/dev/null 2>&1; check "$?" "0" "S12: --pin HOST --why schedules there as --on does"
has "$T/ssh.calls" "ssh studio2-ssh DISPATCH_HOST_PIN=1 DISPATCH_HOP=peer DISPATCH_HOST_PIN_WHY=lan:\\ live\\ system\\ there DISPATCH_ARM=- DISPATCH_DEPTH=0 $RBIN" "  …its one-shot pinned there with its declared reason, the marker named as this hop's"
: > "$T/ssh.calls"
# pin-needs-reason review-1, pick b: a caller's own DISPATCH_HOST_PIN is no hop word; it reads as the typed --pin it
# stands for, judged as one, and an undeclared reason's text never rides the ssh line
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-mark DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="private words: a session's own" \
  "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --at "@$EP" > /dev/null 2> "$T/err12"
check "$?" "0" "pin-needs-reason: a session's DISPATCH_HOST_PIN with an undeclared reason is put, demoted"
has "$T/err12" "DISPATCH_HOST_PIN from a caller reads as a typed --pin studio2" "  …read as the typed pin it stands for"
has "$T/err12" "--pin studio2 demoted to --on studio2" "  …and demoted as one"
# the session's id rides ahead of the hop words (its launcher, DISPATCH_PARENT, DISPATCH_SID), so the ssh
# head and the preference are matched apart
has "$T/ssh.calls" "ssh studio2-ssh DISPATCH_LAUNCHED_BY=claude-code:sess-mark DISPATCH_PARENT=sess-mark " "  …over the peer's own alias"
has "$T/ssh.calls" " DISPATCH_HOST_PREFER=1 DISPATCH_HOST_PREFER_TYPED=1 DISPATCH_PIN_DEMOTED=1 " "  …the peer receives a preference, typed (the --on this call typed: shared-queue S3), the demotion with it"
hasnt "$T/ssh.calls" "private words" "  …and never the caller's reason text"
hasnt "$T/ssh.calls" "DISPATCH_HOP=" "  …nor the hop word"
: > "$T/ssh.calls"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-mark DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="lan: a declared need from a session" \
  "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --at "@$EP" > /dev/null 2> "$T/err12"
check "$?" "0" "  a session's marker with a reason studio2 declares: pinned, as the typed --pin would be"
has "$T/ssh.calls" "DISPATCH_HOST_PIN=1 DISPATCH_HOP=peer DISPATCH_HOST_PIN_WHY=lan:\\ a\\ declared\\ need\\ from\\ a\\ session" "  …its judged reason on the line"
hasnt "$T/err12" "demoted to --on" "  …no demotion"
: > "$T/ssh.calls"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-mark DISPATCH_HOST_PIN=1 "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --at "@$EP" > /dev/null 2> "$T/err12"
check "$?" "2" "  a session's marker with no reason: refused, as a typed --pin with no --why is"
has "$T/err12" "pass --why TEXT" "  …in --pin's words"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-mark DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="unknown: x" "$B/dispatch" $BR --repo "$HOME/projects/other" --on auto --at "@$EP" > /dev/null 2> "$T/err12"
check "$?" "2" "  a session's marker with --on auto: refused, as --pin auto is"
env -u DISPATCH_LABEL DISPATCH_HOP=peer DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="unknown: the sender judged it" \
  "$B/dispatch" $BR --repo "$HOME/projects/other" --at "@$EP" --dry-run > "$T/hop.xml" 2> "$T/err12"
has "$T/hop.xml" "<key>DISPATCH_HOST_PIN</key><string>1</string>" "  the peer's end of the ssh hand-off (DISPATCH_HOP=peer): its one-shot keeps the pin"
has "$T/hop.xml" "unknown: the sender judged it" "  …with the reason its sender judged"
hasnt "$T/err12" "demoted to --on" "  …never judged again here"
: > "$T/ssh.calls"
"$B/dispatch" $BR --repo "$HOME/projects/other" --pin STUDIO2 --why "physical: a device elsewhere" --at "@$EP" >/dev/null 2> "$T/err12"
check "$?" "0" "pin-needs-reason: a reason declared on another host demotes, keeping the peer's one-shot"
has "$T/ssh.calls" "ssh studio2-ssh DISPATCH_HOST_PREFER=1" "  …the peer receives a preference"
has "$T/ssh.calls" "DISPATCH_PIN_DEMOTED=1" "  …and the demotion survives forwarding, so enqueue cannot restore an old typed pin"
has "$T/err12" "--pin studio2 demoted to --on studio2" "  …the demotion is said"
has "$T/err12" "accepted reason ids: lan; owner: declare studio2:ID DESCRIPTION in wharf-runs/pin-reasons" "  …with this host's ids and the owner's force road"
check "$(grep -c '^dispatch: --pin .* demoted to --on ' "$T/err12")" "1" "  …one demotion line beside the normal scheduling line"
"$B/dispatch" $BR --repo "$HOME/projects/other" --pin here --why "unknown: old pin" --at "@$EP" --dry-run > "$T/demoted.xml" 2> "$T/err12"
has "$T/demoted.xml" "<key>DISPATCH_PIN_DEMOTED</key><string>1</string>" "  a delayed local job carries the demotion to its fire-time enqueue"
"$B/dispatch" $BR --repo "$HOME/projects/other" --pin studio2 --on here --at "@$EP" > /dev/null 2> "$T/err12"; check "$?" "2" "S12: --on with --pin is refused"
has "$T/err12" "give one of --on and --pin" "  …saying so"
"$B/dispatch" $BR --repo "$HOME/projects/other" --pin auto --at "@$EP" > /dev/null 2> "$T/err12"; check "$?" "2" "  --pin auto is no pin: refused"
"$B/dispatch" $BR --repo "$HOME/projects/other" --pin studio2 --pin here --at "@$EP" > /dev/null 2> "$T/err12"; check "$?" "2" "  --pin given twice: refused (a gated flag twice, as --at)…"
has "$T/err12" "--pin given twice" "  …saying so"
has "$T/err" "scheduling on Studio2" "  named as the key spells it"
: > "$T/ssh.calls"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on nowhere --at "@$EP" >/dev/null 2>"$T/err"; check "$?" "2" "a host the key does not name is refused"
has "$T/err" "unknown host nowhere — wharf-runs/ssh names buildbox, Studio2; or here" "  naming the hosts it holds"
check "$(wc -l < "$T/ssh.calls" | tr -d ' ')" "0" "  and nothing goes over ssh"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on nowhere --cancel >/dev/null 2>&1; check "$?" "2" "  --cancel --on an unknown host: refused too"
: > "$T/ssh.calls"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --cancel >/dev/null 2>&1 < /dev/null
has "$T/ssh.calls" "ssh studio2-ssh DISPATCH_CANCEL_EXACT=1 $RBIN" "--cancel --on HOST, attended: that host's leg unmarked by caller (exact: --repo was typed)"
: > "$T/ssh.calls"
CLAUDE_UNATTENDED=dispatch "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --cancel >/dev/null 2>&1
has "$T/ssh.calls" "ssh studio2-ssh DISPATCH_CANCEL_EXACT=1 DISPATCH_CANCEL_BY=- $RBIN" "D4: an unattended --cancel --on HOST marks that host's leg too (the fleet judged here first)"
: > "$T/ssh.calls"
CLAUDE_CODE_SESSION_ID=sess-by-hand "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --cancel >/dev/null 2>&1
has "$T/ssh.calls" "ssh studio2-ssh DISPATCH_CANCEL_EXACT=1 REGATTA_QUEUE_ACTOR=person $RBIN" "queue-root-cause S14: an attended session's cancel tells that host it is a person's"
: > "$T/ssh.calls"
CLAUDE_UNATTENDED=1 REGATTA_QUEUE_ACTOR=tick "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --cancel >/dev/null 2>&1
has "$T/ssh.calls" "REGATTA_QUEUE_ACTOR=tick DISPATCH_CANCEL_BY=- $RBIN" "  a tick's stays the tick's, still marked by its caller"
: > "$T/ssh.calls"
SKIPPER_SCOPE=acme REGATTA_QUEUE_ACTOR=person "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --cancel >/dev/null 2>&1 < /dev/null
hasnt "$T/ssh.calls" "REGATTA_QUEUE_ACTOR" "  a job's person is not passed on"
: > "$T/ssh.calls"
CLAUDE_UNATTENDED=tick REGATTA_QUEUE_ACTOR=tick "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --at "@$EP" >/dev/null 2>&1 < /dev/null
has "$T/ssh.calls" "REGATTA_QUEUE_ACTOR=tick" "  a tick's dispatch to a peer (a stall's re-dispatch) says so there"
CLAUDE_UNATTENDED=tick REGATTA_QUEUE_ACTOR=tick "$B/dispatch" $BR --repo "$HOME/projects/other" --pin here --why "lan: a case" --at "@$EP" --dry-run > "$T/actor.xml" 2>/dev/null < /dev/null
has "$T/actor.xml" "<key>REGATTA_QUEUE_ACTOR</key><string>tick</string>" "  …and its one-shot here carries it to its fire"
: > "$T/ssh.calls"
CLAUDE_CODE_SESSION_ID=sess-by-hand "$B/dispatch" $BR --repo "$HOME/projects/other" --priority high --on studio2 --at "@$EP" >/dev/null 2>&1 < /dev/null
has "$T/ssh.calls" "REGATTA_QUEUE_ACTOR=person" "  an attended session's raise on a peer says there it is a person's"
STUB_SSH_RC=5 "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --cancel > /dev/null 2>&1; check "$?" "2" "--cancel --on HOST: that leg's refusal (5) is exit 2 here"
STUB_SSH_RC=2 "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --cancel > /dev/null 2>&1; check "$?" "2" "  its own 2 (usage, no such repo) stays 2, as the exec passed it"
STUB_SSH_RC=255 "$B/dispatch" $BR --repo "$HOME/projects/other" --on studio2 --cancel > /dev/null 2>&1; check "$?" "255" "  any other exit passes through, as the exec did"
: > "$T/ssh.calls"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on HERE --at "$FUT 04:10" >/dev/null 2>&1; check "$? $(wc -l < "$T/ssh.calls" | tr -d ' ')" "0 0" "--on HERE is here, case-blind"
rm -f $(plo)
mv "$KEYS/dispatch-host" "$KEYS/dispatch-host.off"; : > "$T/ssh.calls"
# the default is berth's pick (--on auto); with no berths in the scope it takes the hosts in the ssh
# key's order, then this Mac — here, in the log-only week, the first that answers (a stub peer)
printf '#!/bin/sh\nprintf "1.00 10\\n0 10\\n"\n' > "$T/berth-ssh"; chmod +x "$T/berth-ssh"
env -u DISPATCH_LABEL -u DISPATCH_DEFAULT_ON BERTH_SSH="$T/berth-ssh" DISPATCH_HOST=laptop "$B/dispatch" $BR --repo "$HOME/projects/other" >/dev/null 2>"$T/err"; check "$?" "0" "no dispatch-host key: a run with no host named…"
has "$T/ssh.calls" "ssh buildbox-ssh DISPATCH_AT_DEFAULT=1 DISPATCH_ARM=- DISPATCH_DEPTH=0 $RBIN" "  …goes to the first host the ssh key names (berth's order), its defaulted now marked (a peer's raise counts no --at)"
has "$T/err" "dispatch: berth — buildbox" "  and says so on stderr"
check "$(grep -c 'dispatch: berth' "$T/err")" "1" "  once"
: > "$T/ssh.calls"
env -u DISPATCH_LABEL -u DISPATCH_DEFAULT_ON DISPATCH_HOST=BuildBox "$B/dispatch" $BR --repo "$HOME/projects/other" >/dev/null 2>"$T/err"; check "$?" "0" "  on that host itself (case-blind): here…"
check "$(wc -l < "$T/ssh.calls" | tr -d ' ') $(grep -c 'dispatch-host' "$T/err")" "0 0" "  …no ssh, and no line about a default it did not take"
rm -f $(plo); : > "$T/ssh.calls"
rm -f "$KEYS/ssh"
env -u DISPATCH_LABEL -u DISPATCH_DEFAULT_ON DISPATCH_HOST=laptop "$B/dispatch" $BR --repo "$HOME/projects/other" >/dev/null 2>"$T/err"; check "$? $(wc -l < "$T/ssh.calls" | tr -d ' ') $(n_here)" "0 0 1" "  no ssh key either: the run stays here, as before any peer"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "@$EP" >/dev/null 2>"$T/err"; check "$?" "2" "  and --on any host is refused…"
has "$T/err" "unknown host buildbox — wharf-runs/ssh names no host; or here" "    saying the key names none"
rm -f $(plo)
echo buildbox:buildbox-ssh > "$KEYS/ssh"; mv "$KEYS/dispatch-host.off" "$KEYS/dispatch-host"
echo elsewhere > "$KEYS/dispatch-host"; : > "$T/ssh.calls"
env -u DISPATCH_LABEL DISPATCH_DEFAULT_ON=elsewhere DISPATCH_HOST=laptop "$B/dispatch" $BR --repo "$HOME/projects/other" >/dev/null 2>"$T/err"; check "$? $(wc -l < "$T/ssh.calls" | tr -d ' ') $(n_here)" "0 0 1" "a default host the ssh key gives no alias: the run stays here…"
has "$T/err" "the dispatch host elsewhere has no line in wharf-runs/ssh" "  …and says why"
rm -f $(plo); echo buildbox > "$KEYS/dispatch-host"
echo org.other.jobs > "$KEYS/label-prefix"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
check "$(ls "$HOME"/.local/state/wharf-runs/jobs/org.other.jobs.dispatch.repo.demo.[0-9]*.plist 2>/dev/null | wc -l | tr -d ' ')" "1" "the label prefix is the key's"
check "$(python3 -c 'import importlib.machinery, sys; print(importlib.machinery.SourceFileLoader("rc", sys.argv[1]).load_module().TIDIER)' "$B/dispatch-rc")" "org.other.jobs.dispatch-tidy" "  the tidier's too"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
rm -f "$KEYS/label-prefix"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
check "$(ls "$HOME"/.local/state/wharf-runs/jobs/org.regatta.claude.dispatch.repo.demo.[0-9]*.plist 2>/dev/null | wc -l | tr -d ' ')" "1" "  no key: org.regatta.claude"
check "$(python3 -c 'import importlib.machinery, sys; print(importlib.machinery.SourceFileLoader("rc", sys.argv[1]).load_module().TIDIER)' "$B/dispatch-rc")" "org.regatta.claude.dispatch-tidy" "  for the tidier too"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
echo org.example.claude > "$KEYS/label-prefix"
echo "a label move: wharf-runs/label-prefix-previous names the prefix whose jobs still drain"
LAJ="$HOME/Library/LaunchAgents"; OLDJ="$LAJ/org.old.jobs.dispatch.repo.demo.209901010410.plist"
OLDSEED="$LAJ/org.old.jobs.run-seed.repo.demo.plist"
: > "$OLDJ"; : > "$OLDSEED"
out=$("$B/dispatch" $BR --repo "$T/repo" --cancel 2>&1)
check "$(ls "$OLDJ" "$OLDSEED" 2>/dev/null | wc -l | tr -d ' ')" "2" "  no previous key: a job under another prefix is not this branch's (today's behaviour)"
echo org.old.jobs > "$KEYS/label-prefix-previous"
: > "$T/calls"
out=$("$B/dispatch" $BR --repo "$T/repo" --cancel 2>&1)
check "$(ls "$OLDJ" "$OLDSEED" 2>/dev/null | wc -l | tr -d ' ')" "0" "  with it: --cancel clears the branch's jobs under the previous prefix, dated and run-seed's"
echo "$out" | grep -qx "cancelled org.old.jobs.dispatch.repo.demo.209901010410"; check "$?" "0" "    naming each"
has "$T/calls" "bootout gui/$(id -u)/org.old.jobs.dispatch.repo.demo.209901010410" "    and booting it out"
: > "$OLDJ"; touch "$T/running.org.old.jobs.dispatch.repo.demo.209901010410"
out=$("$B/dispatch" $BR --repo "$T/repo" --cancel 2>&1)
check "$(ls "$OLDJ" 2>/dev/null | wc -l | tr -d ' ')" "1" "  a run going under the previous prefix is left, as under the current one"
echo "$out" | grep -q "^left org.old.jobs.dispatch.repo.demo.209901010410: its run is going"; check "$?" "0" "    saying so"
rm -f "$T/running.org.old.jobs.dispatch.repo.demo.209901010410"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null 2>"$T/err"
check "$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.demo.[0-9]*.plist 2>/dev/null | wc -l | tr -d ' ')" "1" "  a new job takes the current prefix only"
has "$T/err" "replaced the pending org.old.jobs.dispatch.repo.demo.209901010410" "    replacing the pending one under the previous prefix: one pending run per branch"
check "$(ls "$OLDJ" 2>/dev/null | wc -l | tr -d ' ')" "0" "    whose plist is gone"
: > "$OLDJ"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null 2>&1
check "$(ls "$OLDJ" "$LAJ"/org.example.claude.dispatch.repo.demo.[0-9]*.plist 2>/dev/null | wc -l | tr -d ' ')" "0" "  --cancel clears both prefixes' jobs"
check "$(python3 -c 'import importlib.machinery, sys; print(importlib.machinery.SourceFileLoader("rc", sys.argv[1]).load_module().TIDIER_PREV)' "$B/dispatch-rc")" "org.old.jobs.dispatch-tidy" "  the tidier under the previous prefix is known"
echo org.example.claude > "$KEYS/label-prefix-previous"
check "$(python3 -c 'import importlib.machinery, sys; print(repr(importlib.machinery.SourceFileLoader("rc", sys.argv[1]).load_module().TIDIER_PREV))' "$B/dispatch-rc")" "''" "  a previous key equal to the current one is none"
rm -f "$KEYS/label-prefix-previous"

"$B/dispatch" $BR --repo "$T/repo" --at "2020-01-01 00:00" 2>/dev/null; check "$?" "2" "a past time is refused"
"$B/dispatch" $BR --repo "$T/repo" --at "$(days_from_now 400) 04:10" 2>/dev/null; check "$?" "2" "a time a year or more ahead is refused"

"$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "@$EP" >/dev/null 2>&1
has "$T/ssh.calls" '--repo $HOME/projects/other' "--repo travels as a path under ~/projects"
"$B/dispatch" $BR --repo "$T/repo" --on buildbox --at "@$EP" >/dev/null 2>&1; check "$?" "2" "--on with a repo outside ~/projects is refused"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --headless >/dev/null
P=$(pl)
has "$P" "<string>--headless</string>" "--headless travels in the plist"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "@$EP" --headless >/dev/null 2>&1
has "$T/ssh.calls" "--headless" "  and over ssh"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --background allow >/dev/null
has "$(pl)" "<string>--background</string><string>allow</string>" "--background travels in the plist"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "@$EP" --background deny >/dev/null 2>&1
has "$T/ssh.calls" "--background deny" "  and over ssh"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --background maybe >/dev/null 2>&1; check "$?" "2" "  anything but allow or deny is refused"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
P=$(pl); PL=$(basename "$P" .plist)
has "$P" "<key>DISPATCH_LOG</key>" "log path fixed in the plist"
has "$P" "<key>DISPATCH_YEAR</key><string>$FY</string>" "scheduled year in the plist"
DISPATCH_YEAR=2019 DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" 2>&1 | grep -q "not running" && echo "  ok   a job a year late refuses to run" || fail "year guard"

echo "fire (as launchd would), headless"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
: > "$T/env.calls"
REGATTA_QUEUE_ACTOR=tick AUTOFINISH_SWEEP=1 DISPATCH_LOG="$HOME/fixed.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --note "build only" --headless
L="$HOME/fixed.log"
has "$L" "== exit 0" "claude ran to the end"
check "$(rcpt "$L" 3)" "attempt confirmed ended:ended 1" "  its receipts: one try, seen to run, ended (queue-root-cause S18)"
check "$(rcptf "$L" store kind actor branch job_id)" "direct build tick $BR None" "  a direct build's, with the word its one-shot carried"
check "$(rcptf "$L" end_tip)" "$(git -C "$T/repo" rev-parse "refs/heads/$BR")" "  and the commit the branch ended at"
has "$T/claude.calls" "--model opus --effort high" "tier passed"
has "$T/claude.calls" "claude -p You are an unattended session started by dispatch on $(hostname -s) at" "--headless is claude -p, the prompt naming this host"
has "$T/env.calls" "CLAUDE_UNATTENDED=dispatch" "  its environment read"
hasnt "$T/env.calls" "REGATTA_QUEUE_ACTOR" "  the word its one-shot carried for the put never reaches the session (queue-root-cause S14)"
hasnt "$T/env.calls" "AUTOFINISH_SWEEP" "  nor the sweep's mark (S15)"
check "$(grep -c '^  echo .unset REGATTA_QUEUE_ACTOR AUTOFINISH_SWEEP DISPATCH_LABEL ' "$B/dispatch")" "1" "  and a screen's runner drops both"
has "$T/claude.calls" "build only" "note in the prompt"
has "$T/claude.calls" "in the foreground: never run_in_background, Monitor or a background agent" "checks in the foreground: a -p session ends with its turn (2026-10-04)"
has "$T/claude.calls" "--ci\` or \`dispatch --next --repo $T/repo\`" "the prompt allows CI's branch push and dispatch --next, naming its repo"
has "$T/claude.calls" "$T/repo/.claude/worktrees/demo" "ran inside the branch's worktree"
has "$T/claude.calls" "--permission-mode auto" "auto mode: a would-prompt call is denied headless (docs/record/run-seed-permissions-2026-10-04.md)"
has "$T/claude.calls" "Bash(*bin/pr merge*)" "bin/pr deny by its launch verb, in the matcher's wildcard form"
has "$T/claude.calls" "Bash(*libexec/pr merge*)" "  and wharf's libexec/pr, the path /finish names with no overlay"
has "$T/claude.calls" "Bash(*regatta pr merge*)" "  and the core's regatta pr, its C1 way into libexec/pr (B14b landing review)"
grep -q 'Bash(python3:\*)\|Bash(bash:\*)' "$T/claude.calls"; check "$?" "1" "no interpreter wildcard on the allowlist"
grep -q 'bin/pr:\*' "$T/claude.calls"; check "$?" "1" "no dead prefix-with-star pattern"
check "$(git -C "$T/repo/.claude/worktrees/demo" rev-parse --abbrev-ref HEAD)" "$BR" "worktree on the branch"
check "$([ -f "$P" ] && echo present || echo gone)" "gone" "one-shot plist removed"
has "$T/calls" "bootout gui/" "job unloaded after the run"

echo "forge none (github-optional S4): no remote, so every run starts here from the local branch"
git init -q -b main "$T/nrepo"; git -C "$T/nrepo" config user.email t@t; git -C "$T/nrepo" config user.name t
echo x > "$T/nrepo/f"; git -C "$T/nrepo" add f; git -C "$T/nrepo" commit -qm init
mkdir -p "$T/nrepo/.claude" && echo '{"checkpoint": true}' > "$T/nrepo/.claude/workflow.json" && echo ".claude/workflow.json" >> "$T/nrepo/.git/info/exclude"
NB=claude/laptop/2026-10-02-solo
git -C "$T/nrepo" checkout -q -b $NB; mkdir -p "$T/nrepo/docs/handoff"; echo "# solo brief" > "$T/nrepo/docs/handoff/2026-10-02-solo.md"
git -C "$T/nrepo" add docs; git -C "$T/nrepo" commit -qm seed; git -C "$T/nrepo" checkout -q main
npl() { ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.nrepo.solo.[0-9]*.plist 2>/dev/null; }
"$B/dispatch" $NB --repo "$T/nrepo" --at "$FUT 04:10" --on otherhost > "$T/out" 2>&1; check "$?" "2" "  a peer's name is refused: only this host holds the repo"
has "$T/out" "has no remote (forge none): only this host holds it, so its runs start here — drop --on otherhost" "    saying why"
"$B/dispatch" $NB --repo "$T/nrepo" --at "$FUT 04:10" --after claude/laptop/2026-10-02-other > "$T/out" 2>&1; check "$?" "2" "  --after is refused: it waits on origin's main, which a remote-less repo has not"
has "$T/out" "waits for its branch on origin's main" "    in its own words"
"$B/dispatch" $NB --repo "$T/nrepo" --at "$FUT 04:10" --harness codex > "$T/out" 2>&1; check "$?" "2" "  a vendor build is refused: it fetches and pushes origin"
has "$T/out" "a vendor build (--harness codex) fetches and pushes origin" "    saying so"
"$B/dispatch" $NB --repo "$T/nrepo" --at "$FUT 04:10" --model gpt-5.1 > "$T/out" 2>&1; check "$?" "2" "  a typed vendor model is a vendor build too, refused alike"
has "$T/out" "a vendor build (--harness codex, --model gpt-5.1)" "    naming the harness the model takes"
"$B/dispatch" $NB --repo "$T/nrepo" --at "$FUT 04:10" > "$T/out" 2>&1; check "$?" "0" "  scheduled with no origin: the local branch stands in for ls-remote"
NP=$(npl); NPL=$(basename "$NP" .plist)
has "$NP" "<key>DISPATCH_HOST_PIN</key><string>1</string>" "  pinned here (--on here forced, a hard pin)"
has "$NP" "forge none: the repo has no remote, so this host alone holds it" "    its pin's why says so"
# pin-needs-reason review-1, finding 8: the repo's own pin is never judged, so a typed --pin here with an undeclared
# reason says no demotion its pin then undoes, and keeps no undeclared text
"$B/dispatch" $NB --repo "$T/nrepo" --at "$FUT 04:10" --pin here --why "misc: not a declared id" > "$T/out" 2>&1; check "$?" "0" "  a typed --pin here with an undeclared reason on a remote-less repo: scheduled"
hasnt "$T/out" "demoted to --on" "    no demotion said: the repo pins it here whatever"
NP=$(npl)
has "$NP" "<key>DISPATCH_HOST_PIN</key><string>1</string>" "    pinned here"
has "$NP" "forge none: the repo has no remote, so this host alone holds it" "    with forge none's reason, not the undeclared text"
hasnt "$NP" "<key>DISPATCH_PIN_DEMOTED</key>" "    and no demotion word rides with the pin"
NPL=$(basename "$NP" .plist)
"$B/dispatch" claude/laptop/2026-10-02-gone --repo "$T/nrepo" --at "$FUT 04:10" > "$T/out" 2>&1; check "$?" "1" "  a branch the repo lacks is refused at the put"
has "$T/out" "no local claude/laptop/2026-10-02-gone in $T/nrepo (forge none: no remote)" "    naming the local branch, not origin"
DISPATCH_LOG="$T/solo.log" DISPATCH_LABEL=$NPL "$B/dispatch" $NB --repo "$T/nrepo" --headless > /dev/null 2>&1
has "$T/solo.log" "== exit 0" "  fired: claude ran to the end"
hasnt "$T/solo.log" "FAILED" "    no fetch, no fast-forward from origin"
check "$(git -C "$T/nrepo" log -1 --format=%B "refs/build-review/$NB" 2>/dev/null | grep -c '^Build-review: dispatched$')" "1" "    local dispatch trace recorded (forge none)"
check "$(git -C "$T/nrepo" worktree list --porcelain | grep -c "^branch refs/heads/$NB$")" "1" "    its worktree made from the local branch"
has "$T/claude.calls" "This repo has no remote (forge none): the build's own review loop merges origin's main" "    its prompt leaves the review to /finish: the loop's merge and prepare need a remote"
NA=claude/laptop/2026-10-02-solo2
git -C "$T/nrepo" checkout -q -b $NA main; mkdir -p "$T/nrepo/docs/handoff"
printf '# solo2 brief\nAfter: %s\n' "$NB" > "$T/nrepo/docs/handoff/2026-10-02-solo2.md"
git -C "$T/nrepo" add docs; git -C "$T/nrepo" commit -qm seed2; git -C "$T/nrepo" checkout -q main
"$B/dispatch" $NA --repo "$T/nrepo" --at "$FUT 04:10" > "$T/out" 2>&1; check "$?" "2" "  a brief's After: line is refused too, once the brief is read"
has "$T/out" "the brief's After: line" "    saying so"
# `"forge": "none"` on main beside an origin: the put and the fire both read none, so the fire runs from the local
# branch it pinned and never fetches origin (round 2's build review)
git init -q -b main "$T/norepo"; git -C "$T/norepo" config user.email t@t; git -C "$T/norepo" config user.name t
mkdir -p "$T/norepo/.claude" && echo '{"checkpoint": true, "forge": "none"}' > "$T/norepo/.claude/workflow.json"
git -C "$T/norepo" add .claude; git -C "$T/norepo" commit -qm init
git clone -q --bare "$T/norepo" "$T/norepo-origin.git"; git -C "$T/norepo" remote add origin "$T/norepo-origin.git"
git -C "$T/norepo" fetch -q origin
NO=claude/laptop/2026-10-02-solo3
git -C "$T/norepo" checkout -q -b $NO; mkdir -p "$T/norepo/docs/handoff"; echo "# solo3 brief" > "$T/norepo/docs/handoff/2026-10-02-solo3.md"
git -C "$T/norepo" add docs; git -C "$T/norepo" commit -qm seed; git -C "$T/norepo" checkout -q main
"$B/dispatch" $NO --repo "$T/norepo" --at "$FUT 04:10" > "$T/out" 2>&1; check "$?" "0" "  forge none with an origin: scheduled from the local branch, pinned"
NOP=$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.norepo.solo3.[0-9]*.plist 2>/dev/null)
has "$NOP" "<key>DISPATCH_HOST_PIN</key><string>1</string>" "    pinned here"
check "$(git -C "$T/norepo" ls-remote origin "refs/heads/$NO" | wc -l | tr -d ' ')" "0" "    nothing sent to origin"
DISPATCH_LOG="$T/solo3.log" DISPATCH_LABEL=$(basename "$NOP" .plist) "$B/dispatch" $NO --repo "$T/norepo" --headless > /dev/null 2>&1
has "$T/solo3.log" "== exit 0" "  fired: the fire reads none too and runs to the end"
hasnt "$T/solo3.log" "FAILED" "    no fetch of origin's branch"
check "$(git -C "$T/norepo" log -1 --format=%B "refs/build-review/$NO" 2>/dev/null | grep -c '^Build-review: dispatched$') $(git -C "$T/norepo" ls-remote origin "refs/build-review/$NO" | wc -l | tr -d ' ')" "1 0" \
  "    local dispatch trace recorded without pushing to origin (forge none)"
echo "the fence (dispatch-queue S7's Linux half): a confidential scope's checkout cloned here is denied to the run"
cp "$T/claude.calls" "$T/claude.calls.keep"
PJ="$HOME"/projects; FL="$HOME"/fence.log   # one definition each (the publish gate reads every home path)
VK="$PJ"/vault-kb; LD="$HOME"/.claude
mkdir -p "$VK" "$PJ"/acme-x/.git "$PJ"/vault-kb.dev "$LD"
# an umbrella scope listed first (it hides nothing), a glob member the registry's repos lack (acme-x)
printf '{"repos": {"vault-kb": {"github": "acme/vault-kb"}, "open-kb": {"github": "acme/open-kb"}}, "scopes": {"wide": {"repos": ["*"]}, "vault": {"confidential": true, "repos": ["vault-kb", "gone-kb", "acme-*"]}}}\n' > "$T/fence-reg.json"
fence_run() {   # $1 the registry, $2 the log; the run's claude.calls fresh, its stdout and stderr in $T/fence.out
  : > "$T/claude.calls"
  "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
  CLAUDE_REPOS_JSON="$1" DISPATCH_LOG="$2" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless > "$T/fence.out" 2>&1
}
fence_run "$T/fence-reg.json" "$FL"
has "$T/claude.calls" "Read(/$VK/**)" "  Read of the confidential checkout denied (an absolute path rule)"
# runs-gh-reads (D1-A of docs/runs-gh-fence-2026-11-25.md): gh's fence is the registry's slugs, not the clones
has "$T/claude.calls" "Bash(gh *acme/vault-kb*) Bash(* gh *acme/vault-kb*) Bash(*/gh *acme/vault-kb*)" \
  "  gh naming the confidential repository's slug denied, by the start, a space and a path…"
has "$T/claude.calls" "Bash(gh search:*)" "  …gh search and gh api outside repos/ (they reach it by no slug)…"
has "$T/claude.calls" "Bash(gh api graphql*)" "  …graphql among them, a wildcard (a :* rule reads the text and a space)…"
has "$T/claude.calls" "Bash(gh status:*)" "  …and gh status (every subscribed repository's activity)…"
has "$T/claude.calls" "Bash(*GH_REPO=*)" "  …and GH_REPO…"
has "$T/claude.calls" "Bash(gh pr merge:*)" "  …beside run_gh's writes…"
hasnt "$T/claude.calls" "Bash(gh:*)" "  …never every gh call"
hasnt "$T/claude.calls" "acme/open-kb" "  an open repository's slug draws no rule"
has "$T/claude.calls" "Edit(/$VK/**)" "  Edit too"
for r in "Bash(*/projects/vault-kb/*)" "Bash(*/projects/vault-kb)" "Bash(*/projects/vault-kb *)"; do
  has "$T/claude.calls" "$r" "  and a Bash line naming it, with a boundary: $r"
done
hasnt "$T/claude.calls" "Bash(*/vault-kb*)" "  never a bare prefix (it denied a run in 220labs.dev its own checkout; the landing reviews)"
hasnt "$T/claude.calls" "vault-kb.dev" "  a folder whose name only starts with the key draws no rule"
hasnt "$T/claude.calls" "gone-kb" "  a member not cloned here draws no rule"
has "$T/claude.calls" "Read(/$PJ/acme-x/**)" "  a checkout a glob member matches is denied, though the registry's repos lack it (scope_of_repo per scope)"
has "$T/claude.calls" "Read(/$PJ/transcripts/vault-kb/**)" "  the scope's transcripts folder (the core's scope_paths)"
VS=$(printf '%s' "$VK" | sed 's/[^A-Za-z0-9]/-/g')
has "$T/claude.calls" "Read(/$LD/projects/$VS/**)" "  and each login dir's projects/<slug>/: its transcripts and auto-memory"
hasnt "$T/claude.calls" "open-kb" "  an open repo draws no rule"
# a run inside the confidential scope keeps its own scope's checkouts
printf '{"repos": {"vault-kb": {"github": "acme/vault-kb"}}, "scopes": {"vault": {"confidential": true, "repos": ["vault-kb", "%s"]}}}\n' "$(cd "$T/repo" && pwd -P)" > "$T/fence-own.json"
fence_run "$T/fence-own.json" "$FL.own"
has "$T/claude.calls" "claude " "  a run inside the scope runs…"
hasnt "$T/claude.calls" "Read(/$VK/**)" "  …and keeps its own scope's checkout"
hasnt "$T/claude.calls" "Bash(gh search:*)" "  …and gh's reads: no gh fence drawn…"
hasnt "$T/claude.calls" "acme/vault-kb" "  …its own scope's slug included"
has "$T/claude.calls" "Bash(gh pr merge:*)" "  …while the writes stay denied"
head -c 20 "$T/fence-reg.json" > "$T/fence-torn.json"
fence_run "$T/fence-torn.json" "$FL.torn"
has "$T/fence.out" "== the registry does not read: every other checkout in the projects folder is denied to this run (the fence)" "  a torn registry: the run goes ahead, said so…"
has "$T/claude.calls" "Read(/$VK/**)" "  …with every other checkout in the projects folder denied (it cannot tell which are confidential)"
has "$T/claude.calls" "Read(/$PJ/vault-kb.dev/**)" "  …each by its own name"
has "$T/claude.calls" "Bash(gh:*)" "  …and every gh call, main's one rule (gh_fence cannot tell)…"
hasnt "$T/claude.calls" "Bash(* gh *)" "  …never a spelling that denies prose naming gh"
hasnt "$T/claude.calls" "Bash(gh pr merge:*)" "  …in place of run_gh's list"
has "$T/fence.out" "== gh: every call denied to this run (the scope registry, the core or wharf's gh_policy table does not read)" "  …said so"
# a fence that cannot be drawn (here an overlay marker with none of its keys: the core will not import) draws the
# same wide deny and runs, never FAILED (the second landing review); the overlay's checkout, nested in a group
# folder, stays open, its group's other checkouts are denied and the group itself is walked, not denied
mkdir -p "$PJ"/grp/ov/bin "$PJ"/grp/other
echo "$PJ/grp/ov" > "$(cfg_own regatta/overlay)"
fence_run "$T/fence-reg.json" "$FL.broken"
# S6's gate under the same broken config has no core to judge by: a torn registry's rule, read with git alone —
# the run above (asked from inside its own repo, no origin, no review) goes on, and whatever may be a spawn waits
# (S6's fifth round, meeting this fence on main: S6 had refused every run here)
has "$T/fence.out" "the spawn check could not run here (exit 1: no regatta core to judge by), and nothing here may be a spawn" "  S6's gate, no core: the run asked from inside its own repo goes on, said so"
CLAUDE_REPOS_JSON="$T/fence-reg.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "  …a branch carrying its topic's review: refused for now"
has "$T/err" "the spawn check could not run here (exit 1), so whether this run leaves a confidential scope cannot be told (fails closed)" "    saying so"
has "$T/err" "the next step waits for a run to end" "    in the cap's waiting words (a fixed config fixes it)"
(cd "$T" && CLAUDE_REPOS_JSON="$T/fence-reg.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" "  …an open branch asked from outside its repo: refused for now"
rm -f "$(cfg_own regatta/overlay)"
has "$T/fence.out" "== the fence's registry check exited 1 (a crash, or a config the core will not load): every other checkout in the projects folder is denied to this run (the fence)" "  a broken config: the wide deny, said so…"
hasnt "$T/fence.out" "FAILED" "  …never FAILED"
has "$T/claude.calls" "claude " "  …and the run goes ahead"
has "$T/claude.calls" "Bash(gh:*)" "  …with every gh call denied (run_gh's core will not import)…"
hasnt "$T/claude.calls" "Bash(gh pr merge:*)" "  …in place of run_gh's list…"
has "$T/fence.out" "== gh: every call denied to this run (the scope registry, the core or wharf's gh_policy table does not read)" "  …said so"
has "$T/claude.calls" "Read(/$PJ/grp/other/**)" "  a group folder's other checkout is denied (every level of the run's path, not the top alone)"
has "$T/claude.calls" "Bash(*/projects/grp/other/*)" "  by its path from the projects folder"
hasnt "$T/claude.calls" "Read(/$PJ/grp/**)" "  the group folder itself is walked into, not denied"
hasnt "$T/claude.calls" "grp/ov" "  the overlay's checkout stays open (the run's tools)"
echo "$PJ/grp/ov" > "$(cfg_own regatta/overlay)"
echo high > "$(cfg_own wharf-runs/start-floor)"
fence_run "$T/fence-reg.json" "$FL.broken-floor"
has "$FL.broken-floor" "held: below the start floor (force)" "  a configured floor with no core still fails closed"
hasnt "$T/claude.calls" "claude " "  no run starts when that floor cannot be judged"
rm -f "$(cfg_own regatta/overlay)" "$(cfg_own wharf-runs/start-floor)"
rm_own "$VK" "$PJ"/acme-x "$PJ"/vault-kb.dev "$PJ"/grp; mv "$T/claude.calls.keep" "$T/claude.calls"

echo "a principal tier (principal tier S5): the brief's Tier: line sets model and effort, never a silent opus/high"
for pt in architect:fable worker:opus; do
  pn=${pt%%:*}; pm=${pt#*:}; PB=claude/laptop/2026-10-02-prin-$pn
  # the seed by plumbing: main's tree plus the brief, never this checkout's working tree
  pblob=$(printf 'Task: build it\nTier: principal-%s, its own model and effort\n' "$pn" | git -C "$T/repo" hash-object -w --stdin)
  GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" read-tree main
  GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" update-index --add --cacheinfo "100644,$pblob,docs/handoff/2026-10-02-prin-$pn.md"
  ptree=$(GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" write-tree); rm -f "$T/prin.idx"
  git -C "$T/repo" update-ref "refs/heads/$PB" "$(git -C "$T/repo" commit-tree "$ptree" -p main -m seed)"
  git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$PB:refs/heads/$PB" >/dev/null 2>&1
  out=$("$B/dispatch" $PB --repo "$T/repo" --on here --headless --dry-run 2>&1)
  case "$out" in *"--model $pm --effort xhigh (tier principal-$pn)"*) echo "  ok   principal-$pn: the dry run names $pm xhigh and the tier";; *) fail "principal-$pn dry run: [$out]";; esac
  "$B/dispatch" $PB --repo "$T/repo" --at "$FUT 04:10" >/dev/null
  PP=$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.prin-$pn.[0-9]*.plist 2>/dev/null | head -1)
  check "$([ -f "$PP" ] && grep -c '<string>--model</string>\|<string>--effort</string>' "$PP")" "0" "  its job carries no --model or --effort: the brief decides when it fires"
  git -C "$T/repo" update-ref -d "refs/heads/$PB"   # fired as the seeded case is: the branch from origin
  : > "$T/claude.calls"
  DISPATCH_LOG="$HOME"/prin-$pn.log DISPATCH_LABEL=$(basename "$PP" .plist) "$B/dispatch" $PB --repo "$T/repo" --headless >/dev/null 2>&1
  has "$T/claude.calls" "--model $pm --effort xhigh --permission-mode auto" "  principal-$pn fires at $pm xhigh"
  check "$(grep -c -- '--model opus --effort high' "$T/claude.calls")" "0" "  …never at the default opus/high"
  has "$HOME"/prin-$pn.log "== tier principal-$pn: $pm xhigh" "  the log names the tier"
  : > "$T/claude.calls"
  DISPATCH_LOG="$HOME"/prin-$pn-max.log DISPATCH_LABEL=$(basename "$PP" .plist) "$B/dispatch" $PB --repo "$T/repo" --headless --model-why "test: exercise explicit model routing" --effort max >/dev/null 2>&1
  has "$T/claude.calls" "--model $pm --effort max --permission-mode auto" "  an --effort given wins for its half (max after a named miss)"
  : > "$T/claude.calls"
  DISPATCH_LOG="$HOME"/prin-$pn-high.log DISPATCH_LABEL=$(basename "$PP" .plist) "$B/dispatch" $PB --repo "$T/repo" --headless --model-why "test: exercise explicit model routing" --effort high > "$T/out" 2>&1
  check "$(grep -c -- '--model' "$T/claude.calls")" "0" "  an --effort high given (/later, a stall's re-start): no run below the tier"
  # refused at the early read (this Mac's ref, to stderr) or at fire time (FAILED, to the log): either says why
  cat "$HOME"/prin-$pn-high.log >> "$T/out" 2>/dev/null
  has "$T/out" "tier principal-$pn runs at xhigh (max only after a named miss); --effort high is below it" "    …refused, and said"
  git --git-dir="$T/repo/.git" fetch -q "$T/origin.git" "$PB:refs/heads/$PB" 2>/dev/null || true   # the early read reads this Mac's refs (a worktree on it already has them)
  "$B/dispatch" $PB --repo "$T/repo" --at "$FUT 04:20" --model-why "test: exercise explicit model routing" --model sonnet > "$T/out" 2>&1; check "$?" "2" "  --model sonnet at scheduling: refused before a job is written"
  has "$T/out" "tier principal-$pn runs on $pm; --model sonnet would run it elsewhere" "    …and said"
  WEEKLY_RUN=sextant "$B/dispatch" $PB --repo "$T/repo" --at reset --if-room --dry-run > "$T/out" 2>&1; check "$?" "2" "  WEEKLY_RUN: a principal brief is refused, never raised to its tier"
done
echo "principal-draw: principal-worker draws 1:1 on the coin; principal-architect, flags and Codex keep their rules"
mkdir -p "$(cfg_own wharf-runs)"; echo "until 2099-01-01" > "$(cfg_own wharf-runs/builder-rotation)"
echo "opus-xhigh=0,neon-xhigh=1" > "$(cfg_own wharf-runs/builder-odds)"
echo claude > "$(cfg_own wharf-runs/draw-override)"
printf '{"repos": {}, "scopes": {"open": {"repos": ["*"]}}}\n' > "$T/prin-open.json"
out=$(env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/prin-open.json" DISPATCH_COIN=10 "$B/dispatch" claude/laptop/2026-10-02-prin-architect --repo "$T/repo" --on here --headless --dry-run 2>&1)
case "$out" in *"--model fable --effort xhigh (tier principal-architect)"*) echo "  ok   principal-architect draws nothing under rotation and runs Fable xhigh";; *) fail "principal-architect rotation dry run: [$out]";; esac
check "$(printf '%s' "$out" | grep -c 'builder coin')" "0" "  no coin arm on principal-architect"
out=$(env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/prin-open.json" DISPATCH_COIN=9 "$B/dispatch" claude/laptop/2026-10-02-prin-worker --repo "$T/repo" --on here --headless --dry-run 2>&1)
case "$out" in *"--model opus --effort xhigh (tier principal-worker) (builder coin opus-xhigh:9:2099-01-01:1)"*) echo "  ok   principal-worker draws opus-xhigh under base opus-xhigh=0";; *) fail "principal-worker coin 9 dry run: [$out]";; esac
out=$(env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/prin-open.json" DISPATCH_COIN=10 "$B/dispatch" claude/laptop/2026-10-02-prin-worker --repo "$T/repo" --on here --headless --dry-run 2>&1)
case "$out" in *"--model opus --effort xhigh (tier principal-worker) (builder coin opus-xhigh:10:2099-01-01:1)"*) echo "  ok   principal-worker Neon draw with no agy host falls back to Opus xhigh, never high";; *) fail "principal-worker coin 10 fallback dry run: [$out]";; esac
env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/prin-open.json" DISPATCH_COIN=10 "$B/dispatch" claude/laptop/2026-10-02-prin-worker --repo "$T/repo" --on here --headless --model-why "test: pin principal-worker" --effort max --dry-run > "$T/out" 2>&1
has "$T/out" "--model opus --effort max (tier principal-worker)" "  a typed --effort max still pins principal-worker off the coin"
check "$(grep -c 'builder coin' "$T/out")" "0" "    …no coin draw when --effort is given"
env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/prin-open.json" DISPATCH_COIN=10 "$B/dispatch" claude/laptop/2026-10-02-prin-worker --repo "$T/repo" --on here --headless --model-why "test: pin principal-worker" --model opus --dry-run > "$T/out" 2>&1
has "$T/out" "--model opus --effort xhigh (tier principal-worker)" "  a typed --model opus also pins principal-worker off the coin"
check "$(grep -c 'builder coin' "$T/out")" "0" "  a typed model draws nothing"
CLAUDE_REPOS_JSON="$T/prin-open.json" "$B/dispatch" claude/laptop/2026-10-02-prin-worker --repo "$T/repo" --harness codex --dry-run > "$T/out" 2>&1; check "$?" "2" "  Codex is still refused for principal-worker"
has "$T/out" "principal tiers run Claude" "    …in Codex's refusal words"
rm -f "$(cfg_own wharf-runs/builder-rotation)" "$(cfg_own wharf-runs/builder-odds)" "$(cfg_own wharf-runs/draw-override)" "$T/prin-open.json"
echo "a stale early read never outlives the fire-time read"
PB=claude/laptop/2026-10-02-prin-stale
pblob=$(printf 'Task: build it\nTier: sr-worker\n' | git -C "$T/repo" hash-object -w --stdin)
GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" read-tree main
GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" update-index --add --cacheinfo "100644,$pblob,docs/handoff/2026-10-02-prin-stale.md"
ptree=$(GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" write-tree); rm -f "$T/prin.idx"
git -C "$T/repo" update-ref "refs/heads/$PB" "$(git -C "$T/repo" commit-tree "$ptree" -p main -m seed)"
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$PB:refs/heads/$PB" >/dev/null 2>&1
pblob=$(printf 'Task: build it\nTier: principal-architect\n' | git -C "$T/repo" hash-object -w --stdin)   # the local ref: an older step's brief
GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" read-tree main
GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" update-index --add --cacheinfo "100644,$pblob,docs/handoff/2026-10-02-prin-stale.md"
ptree=$(GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" write-tree); rm -f "$T/prin.idx"
git -C "$T/repo" update-ref "refs/heads/$PB" "$(git -C "$T/repo" commit-tree "$ptree" -p main -m older)"
"$B/dispatch" $PB --repo "$T/repo" --at "$FUT 04:30" >/dev/null
PP=$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.prin-stale.[0-9]*.plist 2>/dev/null | head -1)
git -C "$T/repo" update-ref -d "refs/heads/$PB"   # fired as the seeded case is: the branch from origin, whose brief says sr-worker
: > "$T/claude.calls"
DISPATCH_LOG="$HOME"/prin-stale.log DISPATCH_LABEL=$(basename "$PP" .plist) "$B/dispatch" $PB --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/claude.calls" "--model opus --effort high --permission-mode auto" "  origin's sr-worker brief fires at opus/high"
check "$(grep -c -- '--model fable' "$T/claude.calls")" "0" "  …never at the stale principal-architect's fable xhigh"
: > "$T/claude.calls"
DISPATCH_LOG="$HOME"/demo-tier.log DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/claude.calls" "--model opus --effort high --permission-mode auto" "a brief with no principal tier keeps opus/high"
check "$(grep -c '== tier' "$HOME"/demo-tier.log)" "0" "  and its log names no tier"

echo "the session never sees the job's variables"
check "$(grep -c "DISPATCH_LABEL" "$T/env.calls" 2>/dev/null)" "0" "claude's environment has no DISPATCH_*"
grep -q "^CLAUDE_UNATTENDED=dispatch$" "$T/env.calls"; check "$?" "0" "but it has CLAUDE_UNATTENDED: checkpoint.py keeps the run read-only on live systems"
grep -q "^CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1$" "$T/env.calls"; check "$?" "0" "no background tasks: -p ends with the reply and a backgrounded check dies unread"
has "$L" "== background deny (default for headless)" "  the log says so"
grep -q "^BASH_DEFAULT_TIMEOUT_MS=1800000$" "$T/env.calls"; check "$?" "0" "a foreground check gets 30 min: with the switch on, a timeout kills it"
grep -q "^DISPATCH_DEPTH=1$" "$T/env.calls"; check "$?" "0" "  and its depth in the chain"
BLOB=$(git -C "$T/repo" rev-parse "origin/$BR:docs/handoff/2026-10-02-demo.md")
grep -q "^DISPATCH_BRIEF=$BLOB$" "$T/env.calls"; check "$?" "0" "  and the blob of the brief it started from"
: > "$T/env.calls"; "$B/dispatch" $BR --repo "$T/repo" --probe --headless >/dev/null 2>&1
grep -q "^CLAUDE_UNATTENDED=dispatch$" "$T/env.calls"; check "$?" "0" "  and so does --probe --headless, which must run in the same environment"
grep -q "^CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1$" "$T/env.calls"; check "$?" "0" "    the switch included"

echo "session-asks R1: the skipper travels from the scheduling session to the run"
fi
# a typed session's road to being the run's skipper is --skipper since typed-send (the send road, or the fallback's
# stderr line otherwise, and since ships-default S3 no skipper but the scope's: test_typed_send.sh); these cases are that road's
mkdir -p "$HOME/.claude" "$HOME/.acct-c"; RH=$(cd "$HOME" && pwd -P)
if part_on 1; then
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=mgr-x DISPATCH_ACCOUNT="$T/acct" STUB_WHICH=acct-a DISPATCH_HOST=laptop "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --skipper >/dev/null
has "$(pl)" "<key>DISPATCH_MANAGER</key><string>mgr-x</string>" "a watched session that schedules a run is its skipper"
has "$(pl)" "<key>DISPATCH_MANAGER_ACCOUNT</key><string>$RH/.claude</string>" "  with its login as the config dir's real path (finding 6: one vocabulary)"
has "$(pl)" "<key>DISPATCH_MANAGER_HOST</key><string>laptop</string>" "  and the Mac it runs on (finding 4: no record there = ended)"
# rename S5 (H1): each value under the new name too, until S8 drops the old as a writer
# the skipper family only (the plist also carries DEPTH, LABEL, LOG, YEAR), sorted bytewise: a UTF-8 locale's sort skips the punctuation
check "$(grep -oE '<key>DISPATCH_(MANAGER|SKIPPER|PLAN|SHIP)[A-Z_]*</key>' "$(pl)" | grep -v PLAN_SPACE | LC_ALL=C sort | tr '\n' ' ')" \
  "<key>DISPATCH_MANAGER</key> <key>DISPATCH_MANAGER_ACCOUNT</key> <key>DISPATCH_MANAGER_HOST</key> <key>DISPATCH_PLAN</key> <key>DISPATCH_SHIP</key> <key>DISPATCH_SKIPPER</key> <key>DISPATCH_SKIPPER_ACCOUNT</key> <key>DISPATCH_SKIPPER_HOST</key> " \
  "  the plist exports both names: SKIPPER*, SHIP beside MANAGER*, PLAN"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=mgr-x CLAUDE_CONFIG_DIR="$HOME/.acct-c" DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --skipper >/dev/null
has "$(pl)" "<key>DISPATCH_MANAGER_ACCOUNT</key><string>$RH/.acct-c</string>" "  a skipper on ~/.acct-c: that dir"
has "$(pl)" "<key>DISPATCH_PLAN</key><string>mgr-x</string>" "  and its plan, one per skipper"
mkdir -p "$HOME/Library/Logs/claude-weekly/plans/mgr-x"; echo '{"space": "sp-1"}' > "$HOME/Library/Logs/claude-weekly/plans/mgr-x/plan.json"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=mgr-x DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --skipper >/dev/null
has "$(pl)" "<key>DISPATCH_PLAN_SPACE</key><string>sp-1</string>" "  and the plan's page, the Talk address"

echo "peer-manager-relay S1: a typed skipper with no page gets one at its first dispatch (helm page)"
# a stand-in helm for this block alone: it logs each call and prints a space, or refuses as helm page does
mkdir -p "$T/peer/bin"
cat > "$T/peer/bin/helm" <<EOF
#!/bin/sh
echo "\$* SESSION=\$CLAUDE_CODE_SESSION_ID" >> "$T/helm.calls"
[ -e "$T/helm.refuse" ] && { echo "helm page: redeploys paused: 150 of this Mac's 150 publishes in 24 h" >&2; exit 3; }
echo sp-new
EOF
chmod +x "$T/peer/bin/helm"; : > "$T/helm.calls"
# the skipper family the plist hands launchd, as the job's environment
penv() { python3 -c '
import plistlib, sys
e = plistlib.load(open(sys.argv[1], "rb"))["EnvironmentVariables"]
print(" ".join("%s=%s" % kv for kv in sorted(e.items()) if kv[0].startswith(("DISPATCH_SKIPPER", "DISPATCH_MANAGER", "DISPATCH_SHIP", "DISPATCH_PLAN"))))' "$1"; }
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sk-new DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --skipper >/dev/null 2>"$T/page.err"
check "$(cat "$T/helm.calls")" "page sk-new SESSION=sk-new" "a typed skipper with no page: dispatch asks helm page for its ship's"
has "$(pl)" "<key>DISPATCH_PLAN_SPACE</key><string>sp-new</string>" "  and the run carries the space, the Talk address"
check "$(cat "$T/page.err")" "" "  said nothing more"
P=$(pl); PL=$(basename "$P" .plist); : > "$T/env.calls"
env $(penv "$P") DISPATCH_LOG="$HOME/mgr.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(python3 -c 'import json, sys; d=json.load(open(sys.argv[1])); print(d.get("manager"), d.get("plan"), d.get("plan_space"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" \
  "sk-new sk-new sp-new" "  fired: the run's record carries plan_space, so the relay's Talk road and keel's listen reminder have it"
grep -q "^DISPATCH_PLAN_SPACE=sp-new$" "$T/env.calls"; check "$?" "0" "  and the run's session has it"
: > "$T/helm.calls"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=mgr-x DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --skipper >/dev/null 2>&1
has "$(pl)" "<key>DISPATCH_PLAN_SPACE</key><string>sp-1</string>" "a skipper that has a page (mgr-x's plan.json, above) keeps it"
check "$(wc -l < "$T/helm.calls" | tr -d ' ')" "0" "  and helm is not asked: no second publish"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=run-y CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=sk-far DISPATCH_SHIP=sk-far "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null 2>&1
check "$(wc -l < "$T/helm.calls" | tr -d ' ')" "0" "a run passing its skipper on publishes nothing: the ship lives on the skipper's Mac"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sk-dry DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --dry-run >/dev/null 2>&1
check "$(wc -l < "$T/helm.calls" | tr -d ' ')" "0" "  nor does a dry run"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sk-past DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$T/repo" --at "2020-01-01 04:10" >/dev/null 2>&1; rc=$?
check "$rc $(wc -l < "$T/helm.calls" | tr -d ' ')" "2 0" "  nor a dispatch refused (a past --at): the page goes after every refusal (the landing review)"
touch "$T/helm.refuse"; rm -f "$(pl)"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sk-ref DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --skipper >/dev/null 2>"$T/page.err"; rc=$?
check "$rc $(cat "$T/helm.calls")" "0 page sk-ref SESSION=sk-ref" "helm's publish budget refuses: dispatch still schedules the run"
has "$(pl)" "<key>DISPATCH_SKIPPER</key><string>sk-ref</string>" "  under its skipper"
grep -q DISPATCH_PLAN_SPACE "$(pl)"; check "$?" "1" "  with no space"
check "$(cat "$T/page.err")" "dispatch: no plan page for the skipper, so the run has no Talk road to it — helm page: redeploys paused: 150 of this Mac's 150 publishes in 24 h" \
  "  and says so in one line"
: > "$T/helm.calls"; rm -f "$T/helm.refuse"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sk-on DISPATCH_HOST=laptop "$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "@$EP" --skipper >/dev/null 2>&1
has "$T/ssh.calls" "DISPATCH_PLAN_SPACE=sp-new" "--on a peer: the page published here crosses with the run, so the peer's run has the address"
rm -f "$T/peer/bin/helm" "$T/helm.calls"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=run-y CLAUDE_UNATTENDED=dispatch "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
grep -q DISPATCH_MANAGER "$(pl)"; check "$?" "1" "an unattended caller with no skipper (autofinish) names none"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=run-y CLAUDE_UNATTENDED=dispatch DISPATCH_MANAGER=mgr-x DISPATCH_PLAN=mgr-x "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
has "$(pl)" "<key>DISPATCH_MANAGER</key><string>mgr-x</string>" "a run's --next keeps its skipper"
env -u DISPATCH_LABEL DISPATCH_MANAGER=mgr-x DISPATCH_PLAN=mgr-x DISPATCH_DEPTH=1 "$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "@$EP" >/dev/null 2>&1
has "$T/ssh.calls" "DISPATCH_MANAGER=mgr-x" "  and it crosses to the peer"
has "$T/ssh.calls" "DISPATCH_SKIPPER=mgr-x" "    under the new name too (a peer's older checkout reads the old)"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=run-y CLAUDE_UNATTENDED=dispatch DISPATCH_SKIPPER=mgr-n DISPATCH_SHIP=ship-n "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
check "$(grep -o '<key>DISPATCH_[A-Z]*</key><string>[a-z-]*-n</string>' "$(pl)" | sort | tr '\n' ' ')" \
  "<key>DISPATCH_MANAGER</key><string>mgr-n</string> <key>DISPATCH_PLAN</key><string>ship-n</string> <key>DISPATCH_SHIP</key><string>ship-n</string> <key>DISPATCH_SKIPPER</key><string>mgr-n</string> " \
  "a run carrying only the new names (DISPATCH_SKIPPER, DISPATCH_SHIP) keeps its skipper and ship, written under both"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
: > "$T/env.calls"; : > "$T/claude.calls"
DISPATCH_MANAGER=mgr-x DISPATCH_PLAN=mgr-x DISPATCH_PLAN_SPACE=sp-1 DISPATCH_MANAGER_HOST=laptop DISPATCH_MANAGER_ACCOUNT=/x/.acct-c DISPATCH_LOG="$HOME/mgr.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless
grep -q "^DISPATCH_MANAGER=mgr-x$" "$T/env.calls"; check "$?" "0" "the run's session has its skipper"
grep -q "^DISPATCH_TASK=demo$" "$T/env.calls"; check "$?" "0" "  and its task name for bin/helm report"
check "$(grep -cE '^(DISPATCH_SKIPPER=mgr-x|DISPATCH_SHIP=mgr-x|DISPATCH_SKIPPER_HOST=laptop|DISPATCH_SKIPPER_ACCOUNT=/x/\.acct-c)$' "$T/env.calls")" "4" \
  "  a plist from before S5 (only the old names): the session gets the new names too"
grep -q "^ASK_ACCOUNT=$RH/.claude$" "$T/env.calls"; check "$?" "0" "  its login in the skipper's vocabulary: the default dir's real path (finding 6)"
grep -q "^DISPATCH_REPO=$T/repo$" "$T/env.calls"; check "$?" "0" "  and its repo, which bin/helm report records (K6, finding 5)"
has "$T/claude.calls" "bin/ask apply" "  the prompt applies a pending answer first (finding 2)"
has "$T/claude.calls" "bin/ask relay <doc> <Dn>" "the prompt carries the three steps instead of an ask"
# keel-table-options S3: keel refuses an item whose options are only a table's rows, so no prompt may ask for one
has "$T/claude.calls" "its options as \`- A — …\` bullets, the trade-offs table under them, a row per option led by its letter alone (agents/architect.md" "  a D-item's options are asked for as bullets, the table under them"
hasnt "$B/dispatch" "its options' trade-offs table" "  and dispatch nowhere asks for the options as a table"
has "$T/claude.calls" "bin/helm report --task demo" "  and the ship's reports (the stand-in helm)"
has "$T/claude.calls" "bin/keel step <doc> <S> done --branch" "  and a brief's Steps: are marked done by the run (entry S7, the done prompt)"
# keel-requirements S7 (D2-B, R13, R15): the two sentences beside `keel step … done`, identical to run-vendor's
cut_rule=$(python3 -c 'import importlib.machinery, importlib.util, os, sys; sys.path.insert(0, sys.argv[1]); l = importlib.machinery.SourceFileLoader("rv_cut", os.path.join(sys.argv[1], "run-vendor")); s = importlib.util.spec_from_loader("rv_cut", l); m = importlib.util.module_from_spec(s); l.exec_module(m); print(m.BUILDER_CUT_RULE)' "$B")
has "$T/claude.calls" "refuse a branch whose brief names an open step. $cut_rule" \
  "  and the builder's cut rule sits right beside keel step … done, identical to run-vendor's (keel-requirements S7)"
check "$(printf '%s' "$cut_rule" | tr -cd '.' | wc -c | tr -d ' ')" "2" "    strictly two sentences"
for w in "the lower priority gives way in a conflict and two of the same priority become a D-item" \
  "you may drop a \`could\`, and a \`should\` only where it breaks a \`must\` or the step's size window, never a \`must\`, which leaves the step open and parks it on a D-item." \
  "Write each cut with its reason as a \`- not met: R<n> — why\` sub-bullet under the step, never in its status note, which \`keel step\` rewrites whole."; do
  has "$T/claude.calls" "$w" "    $w"
done
has "$T/claude.calls" "AskUserQuestion" "AskUserQuestion is on the denied list (R2's belt)"
# build-review (the owner, 2026-10-30): the build reviews, fixes and checks itself before it ends
has "$T/claude.calls" "bin/check $T/repo/.claude/worktrees/demo --ci --out <dir>" "  the shared build prompt checks through its own held PR CI"
has "$T/claude.calls" "(d) run the check through \`$B/check $T/repo/.claude/worktrees/demo --ci --ci-no-merge --out <dir>\`" "  the review loop checks through CI before recording green or red"
has "$T/claude.calls" "and resolve every conflict, committing the merge, so preparation's rebase meets none" "  the build merges main and settles its conflicts before preparing (round 2's build review, item 1)"
has "$T/claude.calls" "A rebase that needs resolution (main moved since the merge) is settled the same way, once" "  and a rebase conflict at preparation is merged and settled once, never a hold"
has "$T/claude.calls" "review your own build until it is clean" "build-review: the prompt holds the review loop by default"
has "$T/claude.calls" "bin/review-gate plan" "  the reviewers /finish step 1 runs, through wharf's review-gate"
has "$T/claude.calls" "finish the wrap-up before the last whole review" "  (a) wrap-up precedes the reviewed tip"
has "$T/claude.calls" "rebases onto current origin/main" "    preparation rebases before the review"
has "$T/claude.calls" "bin/build-review round $T/repo/.claude/worktrees/demo --verdicts" "  (e) each round recorded by the module's build-review, its count from the verifier's file"
has "$T/claude.calls" "spawn one fresh reviewer-high with model opus (none of this round's reviewers, never yourself)" "  (c) the round's S1, S2 and WRONG items verified by a fresh reviewer before any fix (verified-rounds)"
has "$T/claude.calls" "the saved brief at <git dir>/claude/landing-brief.md" "  the verifier reads the saved intent after curation removes the brief"
has "$T/claude.calls" "a refuted item included (never a cleared list)" "  every item gets a block, so an all-refuted report still records"
has "$T/claude.calls" "[S1|S2|S3] <claim>\` keeping the item's severity as given" "  an S3 keeps its tag, so build-review leaves it out of the count"
has "$T/claude.calls" "an S? item, a merge that could not read severity, goes as S2" "  a failed merge's S? items are verified, not skipped"
has "$T/claude.calls" "only while the round before confirmed a real finding or its check was red" "  a further round only on a confirmed finding or a red check"
has "$T/claude.calls" "at most the diff's cap from" "  the loop reads its cap from the completed diff"
has "$T/claude.calls" "cap $T/repo/.claude/worktrees/demo" "  the cap is asked with the worktree, including gated small diffs"
has "$T/claude.calls" "small lane names one reviewer" "  only the small lane's named reviewer is spawned"
has "$T/claude.calls" "computed from the completed diff, never the seed" "  a docs seed cannot opt a code build out"
has "$T/claude.calls" "docs lane runs no build loop" "  docs-only work runs the check with no round record"
has "$T/claude.calls" "bin/build-review end $T/repo/.claude/worktrees/demo --outcome clean" "  (f) the record ended clean"
has "$T/claude.calls" "bin/build-review prepare $T/repo/.claude/worktrees/demo --base origin/main --message-file" "  the completed build is curated and rebased before review"
has "$T/claude.calls" "records its versioned coverage object" "  the end records coverage for the next landing road"
has "$T/claude.calls" "Do no further code wrap-up or curation after this end" "  the covered tip stays final"
has "$T/claude.calls" "bin/build-review prepare*)" "  only a build gets the preparation allow rule"
has "$T/claude.calls" "never a new dispatch" "  every round in this session"
has "$T/claude.calls" "plan --phase build --base origin/main\` in the worktree" "  reviewed against origin/main, which (a) merged in, not a local main that may be behind"
has "$T/claude.calls" "merge --phase build --base origin/main --reviewer" "    the merge too, its log line marked a build round's (TODO.md [second-review])"
has "$T/claude.calls" "changes no code or config (prose only)" "  a prose-only diff skips the reviewers, as /finish step 1 does"
has "$T/claude.calls" "--found 0\` in place of --verdicts when the merged list held no S1, S2, S? or WRONG item" "  found counts the verified findings only, so a round of S3s ends the loop"
has "$T/claude.calls" "never the hand-over line (bar park's land road), whatever your mode says below" "  a capped or held loop ends on WAITING, so no launch starts on unfixed findings"
has "$T/claude.calls" "with an exact lease after proving the remote tip is in the raw backup" "  preparation preserves remote work before publishing the rewrite"
has "$T/claude.calls" "leave the brief's steps open" "  a stopped loop leaves its steps open"
has "$T/claude.calls" "once it ended clean or land-split, or cap with park's land road) — " "  and the Steps: sentence waits for a clean or land-split loop, or a cap park's land road"
has "$T/claude.calls" "--outcome held --why 'D<n> open'" "  a decision left open ends the record held, and goes the D-item road"
has "$T/claude.calls" "where the relay said the item stood as recommended there is no line and nothing is held" "    …unless it stood at once: fixed as recommended, the loop goes on"
has "$T/claude.calls" "schedules no next step" "  a stopped loop schedules no next step"
has "$T/claude.calls" "bar a cap that took park's land road, which goes on as a clean one; a clean one writes the next step's brief" "    bar a cap park's land road, which goes on as a clean end (park-land-on-green's landing review)"
has "$T/claude.calls" "bin/build-review park $T/repo/.claude/worktrees/demo\` with a Bash timeout of 600000 and end on the last line it prints" "  a cap end hands on its park, and ends on its line (build-cap-park)"
has "$T/claude.calls" "bin/build-review park*)" "    park has an allow rule for a build"
has "$T/claude.calls" "should park exit non-zero, end instead on the WAITING line" "    and a park that refused ends on WAITING, never idle"
has "$T/claude.calls" "it prints \`parked (land)\` and lands (no fix round, no question), and you mark the brief's steps done; then, as after a clean end, write the next step's brief and run dispatch --next where there is a next step, else end on the hand-over line" "    and its land road (nothing left, check green) goes on to the next step, else ends on the hand-over line (park-land-on-green)"
has "$T/claude.calls" "cap-action\`'s fix-and-land, which is a landing's own: findings fixed at or after the cap" "    a build's fixed cap still parks, never left for a person's /finish (tidy S3's run, D1's answer)"
has "$T/claude.calls" "bin/build-review parked $T/repo/.claude/worktrees/demo\` next, before the merge" "    a resumed run reads the Cap park answer first (build-cap-park's third run)"
has "$T/claude.calls" "stop here: change nothing and end on the line it prints" "    and an answer C changes nothing"
has "$T/claude.calls" "exit 4, the owner's answer could not be recorded as taken on the round ref: run" "    and an answer A whose take is unrecorded runs parked once more (park-take-unrecorded)"
has "$T/claude.calls" "if it exits 4 again, end on the line it prints (the next step waits for a run to end), never a WAITING line naming D<n>" "    then ends on parked's waiting line, never the answered D-item"
has "$T/claude.calls" "Before each later whole round, commit its fixes and wrap-up, run prepare again" "  wrap-up and preparation precede the last whole review"
has "$T/claude.calls" "repeat (b) to (e) only while" "    and keeps the existing repeat and cap rules"
has "$T/claude.calls" "wharf/libexec/pr route\` says vault);" "  the prose-only skip keeps /finish's vault exception, judged by wharf's pr route by its path (evolve-in-place-followups)"
has "$T/claude.calls" "wharf/libexec/pr route)" "  …which an allow rule names, its route verb alone (AGENTS.md: a path a prompt hands a run is one an allow rule names)"
has "$T/claude.calls" "bin/build-review round*)" "  build-review's verbs have allow rules, by the path the prompt names (AGENTS.md Traps)"
has "$T/claude.calls" "bin/review-gate merge*)" "    and review-gate's plan and merge"
has "$T/claude.calls" "exits 5 (an armed divergence rule" "  rabbit-holes S2: a round's exit 5 is the Redesign? road"
has "$T/claude.calls" "never repeat that round and fix nothing more" "    never a repeated round"
has "$T/claude.calls" "bin/build-review redesign " "    the item written from the evidence by build-review redesign"
has "$T/claude.calls" "--outcome diverging --why 'D<n> redesign'" "    the record ended diverging, naming the item"
has "$T/claude.calls" "bin/build-review answer " "    a woken run acts on the answer through build-review answer"
has "$T/claude.calls" "bin/build-review hit /" "    and finds the question by the round ref's hit, a landing's included, never by the build's record alone (S2's review, round 4)"
has "$T/claude.calls" "bin/build-review hit*)" "    hit has an allow rule for a build"
has "$T/claude.calls" "exit 4, the hit stands with no item written" "    answer's exit 4 (a run that died before redesign) writes the item and relays it, never a WAITING line on no item (round 5)"
has "$T/claude.calls" "exit 6, the hit is on the split road with no split written" "    answer's exit 6 (a run that died before split) splits and lands, never a Redesign? item (the landing review)"
for w in "continue: the loop goes on" "land as is: mark the brief's steps done and end on the hand-over line" "split and redo: write the redesign's brief"; do
  has "$T/claude.calls" "$w" "      $w"; done
has "$T/claude.calls" "bin/build-review redesign*)" "    redesign, answer and continue have allow rules for a build"
check "$(grep -c '\[ "\$start" = 0 \] && tools+=("Bash(\$p_review redesign\*)"' "$B/dispatch")" "1" "    for a build only, never a --start run"
has "$T/claude.calls" "exits 6 (a second trip, or a loop after the first that did not fall: land and split)" "  rabbit-holes S8: a round's exit 6 is D11-B's land and split"
has "$T/claude.calls" "bin/build-review split $T/repo/.claude/worktrees/demo\` (it writes the round's open findings" "    the split written by build-review split"
has "$T/claude.calls" "--outcome land-split\`, mark the brief's steps done and end on the hand-over line" "    then the land-split end and the hand-over"
has "$T/claude.calls" "should split refuse, take the exit-5 road above instead" "    a refused split is the owner's Redesign?"
has "$T/claude.calls" "the round says so and exits 0, one more cap" "    an armed first trip continues by itself"
has "$T/claude.calls" "bin/build-review split*)" "    split has an allow rule for a build"
check "$(grep -c '\[ "\$start" = 0 \] && tools+=("Bash(\$p_review split\*)"' "$B/dispatch")" "1" "    for a build only, never a --start run"
for w in suspect approach rebuild design-pass; do
  has "$T/claude.calls" "bin/build-review $w*)" "    early redesign S22: $w has an allow rule for a build"; done
check "$(grep -c '\[ "\$start" = 0 \] && tools+=(.*"Bash(\$p_review [rd]e[a-z-]*\*)")' "$B/dispatch")" "2" "    for a build only: a landing never asks"
has "$T/claude.calls" "bin/build-review approach $T/repo/.claude/worktrees/demo --verdicts" "    and the prompt asks approach before a round's fixes"
has "$T/claude.calls" "bin/build-review third-reader*)" "    third-reader-redo S3: the third blind reader has an allow rule for a build"
check "$(grep -c '\[ "\$start" = 0 \] && tools+=(.*"Bash(\$p_review third-reader\*)")' "$B/dispatch")" "1" "    for a build only"
has "$T/claude.calls" "bin/build-review third-reader $T/repo/.claude/worktrees/demo --base origin/main --out" "    by the path the prompt names"
has "$T/claude.calls" "bin/build-review narrow*)" "    and build-review's narrow read, which the prompt names at the cap (review-narrow-round)"
has "$T/claude.calls" "bin/build-review cap*)" "    and build-review's cap read, which the prompt names before each round (framework overhead S6)"
has "$T/claude.calls" "bin/build-review narrow $T/repo/.claude/worktrees/demo\` and do what it prints" "  at the cap, one narrow round over the fix where build-review grants it (review-narrow-round)"
has "$T/claude.calls" "nothing real ends the loop clean as (f), anything real is the cap below (no second narrow round)" "    clean lands, a finding keeps the cap"
check "$(grep -c '\[ "\$start" = 0 \] && tools+=("Bash(\$p_review round\*)" "Bash(\$p_review end\*)" "Bash(\$p_review park\*)")' "$B/dispatch")" "1" \
  "  round, end and park for a build only: a --start run (the finish) may not write the record covers trusts (the landing review), nor park a build"
has "$T/claude.calls" "only after (f)" "  a next step's brief is written after the loop, so dispatch --next does not refuse it"
check "$(grep -c 'python3 "$p_review" gate "$wt" --session "$sid"' "$B/dispatch")" "1" "  yolo_launch asks build-review gate before a launch (a stopped loop never lands; its cases: test_build_review.sh)"
check "$(python3 -c 'import json, sys; d=json.load(open(sys.argv[1])); print(d.get("manager"), d.get("plan"), d.get("plan_space"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "mgr-x mgr-x sp-1" "the run's record names its skipper, plan and page"
# no stand-ins for the paths: with an overlay installed the prompt still names helm's module paths,
# which tool() finds and the overlay's allow rules name since B14a — never the overlay's shims, as it
# did until then. The overlay is a stand-in a config dir of the case's own marks, so the case runs on
# every Mac and in CI alike, never against whichever overlay the login has (suites-host, 2026-10-20)
fi
OVL="$(cd "$T" && pwd -P)/overlay"; mkdir -p "$OVL/bin"   # resolved, as dispatch resolves a checkout that is no git repo
# a config dir that marks the stand-in overlay: the suite's own, plus the marker and the five keys
# the core then wants (B2b's OVERLAY_KEYS), so the core loads as beside a real overlay (B14b: the
# marker is the only way to name an overlay; REGATTA_LEGACY is read by nothing)
ovl_cfg() { rm -rf "$T/config-ovl"; cp -R "$T/config" "$T/config-ovl"; echo "$OVL" > "$T/config-ovl/regatta/overlay"
  for k in guarded orca-deny; do [ -e "$T/config-ovl/regatta/$k" ] || : > "$T/config-ovl/regatta/$k"; done
  [ -e "$T/config-ovl/regatta/log-dir" ] || echo "$HOME/.local/state/regatta" > "$T/config-ovl/regatta/log-dir"
  [ -e "$T/config-ovl/regatta/projects" ] || echo "$HOME/projects" > "$T/config-ovl/regatta/projects"; }
if part_on 1; then
for t in ask plan; do printf '#!/bin/sh\n' > "$OVL/bin/$t"; chmod +x "$OVL/bin/$t"; done
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; PL2=$(basename "$(pl)" .plist); : > "$T/claude.calls"
# the same environment as the run above: later cases read the newest run record
ovl_cfg; env -u DISPATCH_ASK -u DISPATCH_HELM REGATTA_CONFIG="$T/config-ovl" DISPATCH_MANAGER=mgr-x DISPATCH_PLAN=mgr-x DISPATCH_PLAN_SPACE=sp-1 DISPATCH_MANAGER_HOST=laptop DISPATCH_MANAGER_ACCOUNT=/x/.acct-c DISPATCH_LOG="$HOME/mgr2.log" DISPATCH_LABEL=$PL2 "$B/dispatch" $BR --repo "$T/repo" --headless
has "$T/claude.calls" "modules/helm/bin/ask apply" "  the real lookup: helm's bin/ask, which the allow rules name since B14a"
has "$T/claude.calls" "modules/helm/libexec/helm report --task demo" "  and helm's console for the reports"
grep -q "$OVL/bin/" "$T/claude.calls"; check "$?" "1" "  never the overlay's shims (B14a)"
# coding-scope S2: wharf-runs/launcher-bin overrides regatta/overlay for dispatch's jobbin
python3 - "$B/dispatch" "$T/s2-discovery" <<'PY'
import ast
import os
from pathlib import Path
import sys
from types import SimpleNamespace

source = Path(sys.argv[1]).read_text().split("<<'CORE'\n", 1)[1].split("\nCORE\n", 1)[0]
block = next(n for n in ast.parse(source).body if isinstance(n, ast.If)   # the discovery's, not the launcher capture's
             and isinstance(n.test, ast.Name) and n.test.id == "common" and "overlay_root" in ast.unparse(n))
code = compile(ast.Module(body=[block], type_ignores=[]), sys.argv[1], "exec")
root = Path(sys.argv[2])
overlay, layer = root / "overlay", root / "layer"
overlay.mkdir(parents=True)
(layer / "bin").mkdir(parents=True)
import subprocess
for repo in (overlay, layer):
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)

def discover(marker, launcher, older=False):
    common = SimpleNamespace(overlay_root=lambda: marker, tool=lambda name: None, module_path=lambda name: None)
    if not older:
        common.launcher_bin = lambda: launcher
    scope = {"common": common, "out": {}, "os": os}
    exec(code, scope)
    return scope["out"]

# A data-only overlay has no bin directory; launcher-bin selects only the executable.
out = discover(overlay, layer / "bin")
assert out.get("overlay") == str(overlay.resolve()), out
assert out.get("lbin") == str((layer / "bin").resolve()), out
assert discover(overlay, root / "missing").get("overlay") == str(overlay.resolve())
assert not discover(None, layer / "bin").get("overlay")
(overlay / "bin").mkdir()
out = discover(overlay, None, older=True)
assert out.get("overlay") == str(overlay.resolve()), out
assert out.get("lbin") == str((overlay / "bin").resolve()), out
print("dispatch discovery: overlay selects repo; launcher-bin selects executable")
PY
check "$?" "0" "  launcher-bin never changes the default repo, including a data-only overlay or an older core"
LBIN="$(cd "$T" && pwd -P)/s2-layer/bin"; mkdir -p "$LBIN" "$T/config-ovl/wharf-runs"
printf '#!/bin/sh\n' > "$LBIN/dispatch"; chmod +x "$LBIN/dispatch"
printf '#!/bin/sh\n' > "$OVL/bin/dispatch"; chmod +x "$OVL/bin/dispatch"
echo "$LBIN" > "$T/config-ovl/wharf-runs/launcher-bin"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.demo.[0-9]*.plist
REGATTA_CONFIG="$T/config-ovl" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:15" >/dev/null
has "$(pl)" "<string>$LBIN/dispatch</string>" "  wharf-runs/launcher-bin sets dispatch's jobbin even when regatta/overlay points elsewhere (coding-scope S2)"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.demo.[0-9]*.plist
rm -f "$T/config-ovl/wharf-runs/launcher-bin" "$OVL/bin/dispatch"
# orchestration B2: what a retry needs to start the same step again, under the same skipper
check "$(python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
print(d.get("depth"), d.get("manager_host"), d.get("manager_account"), d.get("brief"), len(d.get("brief_blob", "")), d.get("model"), d.get("yolo"))
print(" ".join("%s:%s" % (k, type(d.get(k)).__name__) for k in ("depth", "pid", "started", "watcher", "ended")))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)" | tr '\n' '|')" \
  "1 laptop /x/.acct-c docs/handoff/2026-10-02-demo.md 40 opus 0|depth:int pid:int started:int watcher:int ended:int|" "  its depth, the skipper's host and login, the brief's repo path and blob, model and yolo; the numbers as numbers (B2)"

# G22 (regatta-modules B7): helm not installed — its ask and helm leave the prompt, and a decision
# the run cannot make ends it on the WAITING line; the Steps: line stays (keel's)
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; PL22=$(basename "$(pl)" .plist)
: > "$T/claude.calls"
DISPATCH_HELM= DISPATCH_LOG="$HOME/g22.log" DISPATCH_LABEL=$PL22 "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
grep -q "ask apply" "$T/claude.calls"; check "$?" "1" "G22, no helm: the prompt names no ask apply"
has "$T/claude.calls" "its options as \`- A — …\` bullets, the trade-offs table under them" "  and asks for a D-item's options as bullets too (keel-table-options S3)"
grep -q "helm report" "$T/claude.calls"; check "$?" "1" "  nor a helm report"
has "$T/claude.calls" "end on the WAITING line naming it" "  a decision it cannot make ends it on WAITING"
has "$T/claude.calls" "step <doc> <S> done --branch" "  the Steps: line stays"
has "$T/claude.calls" "bin/check $T/repo/.claude/worktrees/demo --ci --out <dir>" "  the shared build prompt checks through its own held PR CI"
has "$T/claude.calls" "(d) run the check through \`$B/check $T/repo/.claude/worktrees/demo --ci --ci-no-merge --out <dir>\`" "  the review loop checks through CI before recording green or red"
has "$T/claude.calls" "review your own build until it is clean" "  and so does the review loop (no helm needed)"

echo "build-review: a brief's Review: finish only line opts its run out of the loop"
BRD=claude/laptop/2026-10-02-docrun
git -C "$T/repo" checkout -q -b $BRD main
mkdir -p "$T/repo/docs/handoff"; printf '# doc run\n\n**Review:** finish only\n' > "$T/repo/docs/handoff/2026-10-02-docrun.md"
git -C "$T/repo" add docs/handoff/2026-10-02-docrun.md; git -C "$T/repo" commit -qm seed-docrun
git -C "$T/repo" checkout -q main
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$BRD:refs/heads/$BRD" >/dev/null 2>&1
git -C "$T/repo" branch -q -D $BRD
"$B/dispatch" $BRD --repo "$T/repo" --at "$FUT 04:10" >/dev/null
PLD=$(basename "$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.docrun.[0-9]*.plist | head -1)" .plist)
: > "$T/claude.calls"
DISPATCH_LOG="$T/docrun.log" DISPATCH_LABEL=$PLD "$B/dispatch" $BRD --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/docrun.log" "== exit 0" "  it ran"
check "$(git --git-dir="$T/origin.git" log -1 --format=%B "refs/build-review/$BRD" 2>/dev/null | grep -c '^Build-review: dispatched$')" "1" \
  "  dispatch trace pushed to origin for finish-only build (D2-A)"
hasnt "$T/claude.calls" "review your own build until it is clean" "  no review loop in its prompt"
hasnt "$T/claude.calls" "bin/build-review round /" "  and no record asked (the allow rules stay: harmless)"
has "$T/claude.calls" "opts out of the build's own review loop" "  the prompt says it opted out, and leaves the review to /finish"
has "$T/claude.calls" "bin/build-review hit /" "  and still acts on a Redesign? answer its landing's loop asked: hit first (S2's review, the D9 run's round 3)"
has "$T/claude.calls" "bin/build-review answer " "    then answer, so a finish-only branch's gate is not held for good"

echo "build-review: no review-gate installed (wharf's peer lookup finds none): no loop, said once"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; PLG=$(basename "$(pl)" .plist)
: > "$T/claude.calls"
DISPATCH_GATE= DISPATCH_LOG="$T/nogate.log" DISPATCH_LABEL=$PLG "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/nogate.log" "== exit 0" "  it ran"
check "$(git --git-dir="$T/origin.git" log -1 --format=%B "refs/build-review/$BR" 2>/dev/null | grep -c '^Build-review: dispatched$')" "1" \
  "  dispatch trace pushed to origin when review-gate is absent (D2-A)"
hasnt "$T/claude.calls" "review your own build until it is clean" "  no review loop in its prompt"
has "$T/claude.calls" "review-gate is not installed here" "  the prompt says why, and leaves the review to /finish"
echo "build-review: the loop's text does not read: no run starts without it (attended-review-split S10)"
# the stand-in goes where dispatch looks first: it puts the login's own bin folder and Homebrew's before the caller's PATH
REAL_PY3=$(command -v python3); LOGIN_BIN="$HOME/.local/bin"; mkdir -p "$LOGIN_BIN"
cat > "$LOGIN_BIN/python3" <<EOF
#!/bin/sh
case "\$1 \$2" in *"/bin/build-review prompt") echo "build-review: no loop text: a stand-in" >&2; exit 2 ;; esac
exec "$REAL_PY3" "\$@"
EOF
chmod +x "$LOGIN_BIN/python3"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; PLN=$(basename "$(pl)" .plist)
: > "$T/claude.calls"
DISPATCH_LOG="$T/notext.log" DISPATCH_LABEL=$PLN "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1; rc=$?; rm -f "$LOGIN_BIN/python3"
check "$rc" "1" "  the fire exits 1"
has "$T/notext.log" "no loop text: a stand-in" "  the log holds build-review's reason"
has "$T/notext.log" "FAILED: the build review loop's text could not be read" "  a FAILED line says what is missing"
has "$T/notext.log" "the next step waits for a run to end" "    in the waiting words a refusal owes (traps-dispatch)"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  and no claude started"
BR_FAIL=claude/laptop/2026-10-02-disptracefail
git -C "$T/repo" checkout -q -b $BR_FAIL main
mkdir -p "$T/repo/docs/handoff"; printf '# fail trace\n' > "$T/repo/docs/handoff/2026-10-02-disptracefail.md"
git -C "$T/repo" add docs/handoff/2026-10-02-disptracefail.md; git -C "$T/repo" commit -qm seed-fail
git -C "$T/repo" checkout -q main
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$BR_FAIL:refs/heads/$BR_FAIL" >/dev/null 2>&1
git -C "$T/repo" branch -q -D $BR_FAIL
"$B/dispatch" $BR_FAIL --repo "$T/repo" --at "$FUT 04:10" >/dev/null
PLF=$(basename "$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.disptracefail.[0-9]*.plist | head -1)" .plist)
cat > "$T/origin.git/hooks/pre-receive" <<'PRHOOK'
#!/bin/sh
while read -r _ _ ref; do
  case "$ref" in refs/build-review/*) echo "rejected build-review ref" >&2; exit 1 ;; esac
done
PRHOOK
chmod +x "$T/origin.git/hooks/pre-receive"
: > "$T/claude.calls"
DISPATCH_LOG="$T/disptracefail.log" DISPATCH_LABEL=$PLF "$B/dispatch" $BR_FAIL --repo "$T/repo" --headless >/dev/null 2>&1
check "$? $([ -s "$T/claude.calls" ] && echo ran || echo stopped)" "1 stopped" \
  "  refusing to fire when pushing the dispatch trace to origin fails"
has "$T/disptracefail.log" "could not record dispatch trace on $BR_FAIL" "    naming the dispatch trace refusal"
rm -f "$T/origin.git/hooks/pre-receive"

echo "a plan with no skipper (wharf's tick seeds a block from launchd): the run still reports to it"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
: > "$T/env.calls"
DISPATCH_PLAN=wp DISPATCH_LOG="$HOME/plan.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
grep -q "^DISPATCH_PLAN=wp$" "$T/env.calls"; check "$?" "0" "the run's session has the plan"
grep -q "^DISPATCH_SHIP=wp$" "$T/env.calls"; check "$?" "0" "  under its new name too"
grep -q "^DISPATCH_TASK=demo$" "$T/env.calls"; check "$?" "0" "  and its task name, so its plan report arrives"
grep -q "^DISPATCH_MANAGER=\|^DISPATCH_SKIPPER=" "$T/env.calls"; check "$?" "1" "  and no skipper, under either name"

echo "a host whose git address names a confidential scope: the session's own commits stand in (scope-host-names)"
printf '{"scopes": {"qz-sealed": {"confidential": true, "repos": []}}}\n' > "$T/standin-reg.json"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
: > "$T/env.calls"
mkdir -p "$T/hostbin"; printf '#!/bin/sh\necho x-qz-sealed-1\n' > "$T/hostbin/hostname"; chmod +x "$T/hostbin/hostname"
SEALED=qz-sealed.test   # apart from its @: the publish gate reads this file
CLAUDE_REPOS_JSON="$T/standin-reg.json" GIT_AUTHOR_EMAIL="t@$SEALED" GIT_COMMITTER_EMAIL="t@$SEALED" \
  PATH="$T/hostbin:$PATH" DISPATCH_LOG="$T/standin.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(grep '^GIT_\(AUTHOR\|COMMITTER\)_' "$T/env.calls" | grep -c '=node\(@node\)\{0,1\}$') $(grep -c '^GIT_.*qz-sealed' "$T/env.calls")" "4 0" "the four names git reads, none of them the scope's"
check "$(grep -o 'session started by dispatch on [^ ]* at' "$T/claude.calls" | tail -1)" "session started by dispatch on node at" \
  "  and its first prompt, which the checkpoint hook quotes in a pushed commit, says the stand-in"

echo "--background allow: a headless run without the switch, to compare side by side"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
: > "$T/env.calls"
CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 DISPATCH_LOG="$HOME/allow.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless --background allow
has "$HOME/allow.log" "== exit 0" "it ran"
grep -q "^CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=" "$T/env.calls"; check "$?" "1" "  no switch, not even one the caller had (a dispatched run whose check runs this suite)"
grep -q "^BASH_DEFAULT_TIMEOUT_MS=1800000$" "$T/env.calls"; check "$?" "0" "  the same 30-minute Bash default"
has "$HOME/allow.log" "== background allow (--background)" "  the log says which, and that it was forced"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("background"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "allow" "  so does the run's record"

echo "--origin: the confidential scope a seed came out of (confidential-reach S5), carried and recorded"
# a reviewed seed ($RB, the fixture's): S6 refuses an --origin run whose seed carries no review (below)
plr() { ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.spawn.[0-9]*.plist 2>/dev/null; }
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.demo.[0-9]*.plist "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.spawn.[0-9]*.plist
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --origin node >/dev/null; P=$(plr); PL=$(basename "$P" .plist)
has "$P" "<string>--origin</string><string>$NM</string>" "it travels to the scheduled job, as its marker"
hasnt "$P" "<string>node</string>" "  the plist carries no scope's name"
CLAUDE_REPOS_JSON="$T/origin-repos.json" DISPATCH_LOG="$T/origin.log" DISPATCH_LABEL=$PL "$B/dispatch" $RB --repo "$T/repo" --headless --origin "$NM"
has "$T/origin.log" "== exit 0" "  the fired run ran"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("origin"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "node" "  its record names the origin"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
DISPATCH_LOG="$T/no-origin.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("origin", "none"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "none" "  a run without it records none"

echo "the put (overhead-roi S1, R19): the one-shot's plist carries it, the fired run's record keeps it"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
PUT=$(sed -n 's/.*<key>DISPATCH_PUT_AT<\/key><string>\([0-9]*\)<\/string>.*/\1/p' "$P")
NOW=$(date +%s)
check "$([ -n "$PUT" ] && [ "$PUT" -gt "$NOW" ] && echo yes)" "yes" \
  "the no-queue road: the one-shot's plist carries DISPATCH_PUT_AT"
check "$(python3 -c 'import sys, time; print(time.strftime("%Y%m%d%H%M", time.localtime(int(sys.argv[1]))))' "$PUT")" "${PL##*.}" \
  "  a scheduled one's put is its fire, the minute its label names (the queue road's fire-time enqueue puts it then too)"
recf() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); v = d.get(sys.argv[2], "none"); print(v, type(v).__name__)' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)" "$1"; }
DISPATCH_PUT_AT=$PUT DISPATCH_LOG="$T/put.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/put.log" "== exit 0" "  the fired run ran"
check "$(recf put_at)" "$PUT int" "  its record keeps it as put_at, a number"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
DISPATCH_PUT_AT=1700000000 DISPATCH_LOG="$T/put-claim.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(recf put_at)" "1700000000 int" "  the queue road's word (a claimed entry's put_at, its job's DISPATCH_PUT_AT) is the record's too"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
DISPATCH_PUT_AT=soon DISPATCH_LOG="$T/put-bad.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(recf put_at)" "none str" "  a put that is no epoch: none recorded"

echo "the run's why (the issue loop's S6, R16): its reason in the record, from the brief as it fires (bin/runwhy.py)"
recwhy() { python3 -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1])).get("why"), sort_keys=True))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)"; }
check "$(recwhy)" '{"by": "dispatch", "kind": "none", "ref": "demo"}' "a brief with no Issue:, Steps: or Task: line: none, the topic, a first start's"
"$B/dispatch" $BR --repo "$T/repo" --why-by handed > /dev/null 2> "$T/err"; check "$?" "2" "--why-by without --start: refused"
has "$T/err" "--why-by goes with --start" "  saying so"
"$B/dispatch" $BR --repo "$T/repo" --why-session owner-launch > /dev/null 2> "$T/err"; check "$?" "2" "--why-session without --start: refused"
has "$T/err" "--why-session goes with --start" "  saying so"
"$B/dispatch" --start p "$T/repo" demo --why-session 'bad id' > /dev/null 2> "$T/err"; check "$?" "2" "--why-session that is no session id: refused"
"$B/dispatch" --start p "$T/repo" demo --why-session one --why-session two > /dev/null 2> "$T/err"; check "$?" "2" "--why-session given twice: refused"
"$B/dispatch" --start "p" "$T/repo/.claude/worktrees/demo" "finish · demo" --why-by 'Handed!' > /dev/null 2> "$T/err"; check "$?" "2" "--why-by that is no lower-case word: refused"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --origin 'a b;c' > /dev/null 2> "$T/err"; check "$?" "2" "an --origin that is no scope's name: refused"
has "$T/err" "--origin takes a scope's name" "  saying so"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --origin node --origin pub > /dev/null 2> "$T/err"; check "$?" "2" "--origin given twice: refused (a gated flag)"
has "$T/err" "--origin given twice" "  saying so"
# the seed commit's marker (S5's landing review): read back by this host's registry, never pushed as a name
printf '{"repos": {"k": {}, "o": {}}, "scopes": {"node": {"repos": ["k"], "confidential": true}, "pub": {"repos": ["o"]}}}\n' > "$T/origin-repos.json"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.spawn.[0-9]*.plist
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --origin "$NM" >/dev/null; P=$(plr); PL=$(basename "$P" .plist)
has "$P" "<string>--origin</string><string>$NM</string>" "a marker travels to the scheduled job as given"
hasnt "$P" "<string>node</string>" "  the plist carries no name it was not given"
CLAUDE_REPOS_JSON="$T/origin-repos.json" DISPATCH_LOG="$T/origin-mark.log" DISPATCH_LABEL=$PL "$B/dispatch" $RB --repo "$T/repo" --headless --origin "$NM"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("origin"), d.get("origin_mark"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "node $NM" \
  "  the fired run's record: the scope this host's registry reads it as, and the marker"
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --origin "$PM" > /dev/null 2> "$T/err"; check "$?" "2" "an open scope's marker: refused"
has "$T/err" "names no confidential scope in this host's registry" "  saying so"
fi
printf '{"repos": {"x": ' > "$T/origin-torn.json"
if part_on 1; then
CLAUDE_REPOS_JSON="$T/origin-torn.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --origin "$NM" > /dev/null 2> "$T/err"; check "$?" "2" "a marker with a torn registry: refused (fails closed)"
has "$T/err" "the registry cannot be read here" "  saying why"
has "$T/err" "the next step waits for a run to end" "  for now, in the cap's waiting words: a wait fixes a torn registry (the sixth review)"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --origin "confidential:xyz" > /dev/null 2> "$T/err"; check "$?" "2" "a malformed marker: refused"
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" --start "go" "$T/repo" demo --origin node --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "--start takes no --origin"
WEEKLY_RUN=sextant "$B/dispatch" $BR --repo "$T/repo" --at reset --if-room --origin node > /dev/null 2>&1; check "$?" "2" "  nor does the weekly Sextant's one shape"
# S5's landing re-review: a newline, an open scope's name, an unknown name; a fired job refused here
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --origin "$(printf 'node\nx y;z')" > /dev/null 2> "$T/err"; check "$?" "2" "an --origin holding a newline: refused (grep read it line by line)"
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --origin pub > /dev/null 2> "$T/err"; check "$?" "2" "an open scope's name: refused"
has "$T/err" "names no confidential scope in this host's registry" "  saying so"
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --origin nosuch > /dev/null 2> "$T/err"; check "$?" "2" "an unknown name: refused"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.spawn.[0-9]*.plist
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --origin "$NM" >/dev/null; P=$(plr); PL=$(basename "$P" .plist)
RPUT=$(python3 -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1], "rb"))["EnvironmentVariables"]["DISPATCH_PUT_AT"])' "$P")
CLAUDE_REPOS_JSON="$T/origin-torn.json" DISPATCH_LOG="$T/origin-fired.log" DISPATCH_LABEL=$PL "$B/dispatch" $RB --repo "$T/repo" --headless --origin "$NM" > /dev/null 2>&1; check "$?" "2" "a fired job whose marker no longer reads: refused"
check "$([ -e "$P" ] && echo left || echo gone)" "gone" "  and its own plist removed"
# held for the fire path, where the queue would take it back (S6's third landing review, item 4); no queue
# home here, so the one-shot is re-armed ten minutes on, its flags and caller kept, never FAILED (the fourth
# landing review, item 5)
NP=$(plr); NPL=$(basename "$NP" .plist)
check "$(plr | wc -l | tr -d ' '):$([ "$NPL" != "$PL" ] && echo new)" "1:new" "  re-armed under a new label, minutes on"
check "$(python3 -c 'import plistlib, sys; a = plistlib.load(open(sys.argv[1], "rb"))["ProgramArguments"]; print(a[a.index("--origin") + 1])' "$NP")" "$NM" "  its flags kept"
check "$(python3 -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1], "rb"))["EnvironmentVariables"]["DISPATCH_SPAWN_HELD"])' "$NP")" "1" "  counted: handed back once"
check "$(python3 -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1], "rb"))["EnvironmentVariables"]["DISPATCH_PUT_AT"])' "$NP")" "$RPUT" \
  "  its put is its first one's, never the new fire (overhead-roi S3: trim's wall starts at the request)"
has "$T/origin-fired.log" "rescheduled $NPL" "  saying so, judged again then"
check "$(grep -c '^FAILED' "$T/origin-fired.log")" "0" "  and no FAILED, which helm would start again"
CLAUDE_REPOS_JSON="$T/origin-torn.json" DISPATCH_LOG="$T/origin-fired2.log" DISPATCH_LABEL=$NPL DISPATCH_SPAWN_HELD=6 "$B/dispatch" $RB --repo "$T/repo" --headless --origin "$NM" > /dev/null 2>&1
check "$(plr | wc -l | tr -d ' ')" "0" "  handed back six times already: not re-armed again"
has "$T/origin-fired2.log" "FAILED: a run out of a confidential scope this host could not judge" "  FAILED then, said so"
hasnt "$T/origin-fired2.log" "refused for good" "  not for good: a later start may judge it"
check "$(rcpt "$T/origin-fired2.log" 4)" "attempt failed:refused:spawn attempt failed:refused:spawn 2" "  a try no queue takes: each fire's receipts, once, say which gate (queue-root-cause S18)"
CLAUDE_REPOS_JSON="$T/origin-repos.json" DISPATCH_LOG="$T/early-fired.log" DISPATCH_LABEL=org.example.claude.dispatch.repo.spawn.202612010410 "$B/dispatch" $RB --repo "$T/repo" --headless --harness agy > /dev/null 2> "$T/err"; rc=$?
check "$([ "$rc" = 0 ] && echo ran || echo refused):$(rcpt "$T/early-fired.log" 2)" "refused:attempt failed:refused:refused-for-good 1" "  one refused before its log opens has its receipts too"
check "$(rcptf "$T/early-fired.log" store actor)" "direct None" "  its caller not judged yet: left out"
# the sixth landing review: the re-arm names its label and says its time through dateat — GNU's `date -r` takes a file,
# so a bare `date -r <epoch>` made the label `<base>.` and the next re-arm overwrote it (AGENTS.md's sed/date trap)
mkdir -p "$T/gnudate"; DREAL=$(command -v date)
printf '#!/bin/sh\ncase "$1" in -r) echo "date: $2: No such file or directory" >&2; exit 1;; -d) e="${2#@}"; shift 2; "%s" -r "$e" "$@" 2>/dev/null || exec "%s" -d "@$e" "$@"; exit;; esac\nexec "%s" "$@"\n' "$DREAL" "$DREAL" "$DREAL" > "$T/gnudate/date"
chmod +x "$T/gnudate/date"
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --origin "$NM" >/dev/null; P=$(plr); PL=$(basename "$P" .plist)
PATH="$T/gnudate:$PATH" CLAUDE_REPOS_JSON="$T/origin-torn.json" DISPATCH_LOG="$T/origin-fired3.log" DISPATCH_LABEL=$PL "$B/dispatch" $RB --repo "$T/repo" --headless --origin "$NM" > /dev/null 2>&1
NP=$(plr); NPL=$(basename "$NP" .plist)
check "$(printf '%s' "$NPL" | grep -cE '\.[0-9]{12}$')" "1" "sixth review: under GNU date the re-armed label still ends in its time (dateat)"
check "$(grep -cE "rescheduled $NPL for [0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:" "$T/origin-fired3.log")" "1" "  and the log says when"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.spawn.[0-9]*.plist
echo "the real-launcher guard (launchd-home-guard): dispatch's two bootstraps refuse a temp HOME's plist"
# a recording `launchctl` first on PATH and DISPATCH_LAUNCHCTL=launchctl: the bare word is judged real (jobguard.py), so
# each road refuses before its bootstrap and nothing reaches launchd; the cases above are the stub word's road
fi
RH=$(python3 -c 'import os, pwd; print(pwd.getpwuid(os.getuid()).pw_dir)'); LAH="$HOME"/.local/state/wharf-runs/jobs
mkdir -p "$T/reallc"
printf '#!/bin/sh\necho "$*" >> "%s"\nexit 0\n' "$T/reallc.calls" > "$T/reallc/launchctl"; chmod +x "$T/reallc/launchctl"
if part_on 1; then
: > "$T/reallc.calls"
PATH="$T/reallc:$PATH" DISPATCH_LAUNCHCTL=launchctl CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --origin "$NM" > /dev/null 2> "$T/err"
check "$?:$(plr | wc -l | tr -d ' ')" "1:0" "a host-local one-shot with the real launchctl: refused, exit 1, no plist written"
has "$T/err" "dispatch: refused: launchctl bootstrap of $LAH/org.example.claude.dispatch.repo.spawn." "  one line naming the plist…"
has "$T/err" "not under $RH/Library/LaunchAgents" "  …and the real home"
check "$(grep -c bootstrap "$T/reallc.calls")" 0 "  no bootstrap run"
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --origin "$NM" >/dev/null; P=$(plr); PL=$(basename "$P" .plist)
: > "$T/reallc.calls"
PATH="$T/reallc:$PATH" DISPATCH_LAUNCHCTL=launchctl CLAUDE_REPOS_JSON="$T/origin-torn.json" DISPATCH_LOG="$T/origin-fired4.log" DISPATCH_LABEL=$PL "$B/dispatch" $RB --repo "$T/repo" --headless --origin "$NM" > /dev/null 2>&1
check "$(plr | wc -l | tr -d ' ')" "0" "the fired one-shot's re-arm with the real launchctl: refused, its new plist removed"
has "$T/origin-fired4.log" "dispatch: refused: launchctl bootstrap of $LAH/org.example.claude.dispatch.repo.spawn." "  one line naming the plist and the real home…"
hasnt "$T/origin-fired4.log" "rescheduled" "  …never said rescheduled"
check "$(grep -c bootstrap "$T/reallc.calls")" 0 "  no bootstrap run"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.spawn.[0-9]*.plist

echo "confidential-reach S6: dispatch refuses the unreviewed, and starts a reviewed spawn unconfined (outward D5 is A)"
# the projects folder as the core reads it under this suite's HOME (common.PROJECTS): scope node's checkout
fi
PJ=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.PROJECTS)' "$B/../lib")
if part_on 1; then
git init -q "$PJ/k"   # a caller there is inside the node
S6LA="$HOME"/.local/state/wharf-runs/jobs
s6clear() { rm_own "$S6LA"/org.example.claude.dispatch.repo.demo.[0-9]*.plist "$S6LA"/org.example.claude.dispatch.repo.spawn.[0-9]*.plist "$S6LA"/org.example.claude.dispatch.repo.stale.[0-9]*.plist "$S6LA"/org.example.claude.dispatch.repo.leak.[0-9]*.plist; }
s6none() { ls "$S6LA"/org.example.claude.dispatch.repo.demo.[0-9]*.plist "$S6LA"/org.example.claude.dispatch.repo.spawn.[0-9]*.plist "$S6LA"/org.example.claude.dispatch.repo.stale.[0-9]*.plist "$S6LA"/org.example.claude.dispatch.repo.leak.[0-9]*.plist 2>/dev/null | wc -l | tr -d ' '; }
s6words() { check "$(grep -ciE 'the next step waits for|nothing to do|weekly reset' "$1")" "0" "  in its own words, never the cap's waiting words (CAP_RE, ASK_EXEMPT_RE)"; }
s6clear
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --origin node --dry-run > /dev/null 2> "$T/err"
check "$?" "2" "G2: dispatch --dry-run of an unreviewed seed with a confidential --origin exits 2"
has "$T/err" "no review that vouches for its brief" "  saying why"
has "$T/err" "its seed carries no docs/handoff/*.review" "  and what is missing"
s6words "$T/err"
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --origin node > /dev/null 2> "$T/err"; check "$?:$(s6none)" "2:0" "  for real too, before any write: no plist"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?:$(s6none)" "2:0" "a caller inside a confidential scope, an open repo, no review: refused, nothing written"
has "$T/err" "no review that vouches for its brief" "  saying why"
s6words "$T/err"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$PJ/k" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err")
hasnt "$T/err" "no review that vouches" "  the scope's own repo from inside it is no spawn: never refused as one"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" "a reviewed seed from inside the node: scheduled"
has "$(plr)" "<string>--origin</string><string>$NM</string>" "  its origin taken from its review, unasked (a --next or re-dispatch carries it)"
s6clear
# the sixth review's first pass: a typed node session that dispatches a reviewed spawn is not made its skipper — its
# answers to the run's asks are node-written text that `ask apply` commits in the open repo, unreviewed
(cd "$PJ/k" && env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=s6-node-typed DISPATCH_ACCOUNT="$T/acct" CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err")
check "$?" "0" "sixth review: a typed node session's reviewed spawn: scheduled"
hasnt "$(plr)" "<key>DISPATCH_SKIPPER</key>" "  with no skipper: the node session never answers its asks"
has "$T/err" "no session is made its skipper" "  saying so"
s6clear
# the second pass: nor one inherited from the node's own run (DISPATCH_SKIPPER), whose answers would reach it the same way
(cd "$PJ/k" && env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=s6-node-run DISPATCH_SKIPPER=s6-node-skipper DISPATCH_ACCOUNT="$T/acct" CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2>&1)
check "$?" "0" "  a skipper inherited from inside the node: the spawn still scheduled…"
hasnt "$(plr)" "<key>DISPATCH_SKIPPER</key>" "  a skipper inherited from inside the node: dropped too"
s6clear
(cd "$T/repo" && env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=s6-open-typed DISPATCH_ACCOUNT="$T/acct" CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --skipper > /dev/null 2>&1)
has "$(plr)" "<key>DISPATCH_SKIPPER</key><string>s6-open-typed</string>" "  the same spawn from an open typed session: that session is its skipper, as before"
s6clear
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null; P=$(plr); PL=$(basename "$P" .plist)
has "$P" "<string>--origin</string><string>$NM</string>" "a reviewed seed from an open caller, no --origin: the review's marker rides along"
: > "$T/claude.calls"
CLAUDE_REPOS_JSON="$T/origin-repos.json" DISPATCH_LOG="$T/s6-fired.log" DISPATCH_LABEL=$PL "$B/dispatch" $RB --repo "$T/repo" --headless --origin "$NM" > /dev/null 2>&1
check "$([ -s "$T/claude.calls" ] && echo started)" "started" "the fired spawn, its review vouching for its brief: started"
hasnt "$T/claude.calls" "--settings" "  with no inward --settings (outward D5 is A, not E: its ssh stays for its own --next)"
hasnt "$T/s6-fired.log" "== confined" "  and its log says nothing of a confinement"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("origin"))' "$(ls -t "$HOME"/Library/Logs/claude-weekly/run-seed-runs/*.json | head -1)")" "node" "  its record names the origin"
: > "$T/claude.calls"
DISPATCH_LOG="$T/s6-open.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless > /dev/null 2>&1
hasnt "$T/claude.calls" "--settings" "an open run starts unconfined"
# a brief edited after its review, a review that judged a leak, an origin no scope here has, a target in a scope
git -C "$T/repo" branch -q claude/laptop/2026-10-02-stale "$RB"
git -C "$T/repo" worktree add -q "$T/wt-stale" claude/laptop/2026-10-02-stale
git -C "$T/wt-stale" mv docs/handoff/2026-10-02-spawn.md docs/handoff/2026-10-02-stale.md
git -C "$T/wt-stale" mv docs/handoff/2026-10-02-spawn.review docs/handoff/2026-10-02-stale.review
echo "and one more line" >> "$T/wt-stale/docs/handoff/2026-10-02-stale.md"; git -C "$T/wt-stale" commit -qam "an edit after the review"
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-stale --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"; check "$?:$(s6none)" "2:0" "a brief edited after its review: refused, nothing written"
has "$T/err" "its sha256 differs" "  saying the review vouches for other text"
git -C "$T/repo" branch -q claude/laptop/2026-10-02-leak main
git -C "$T/repo" worktree add -q "$T/wt-leak" claude/laptop/2026-10-02-leak
mkdir -p "$T/wt-leak/docs/handoff"; echo "# leak" > "$T/wt-leak/docs/handoff/2026-10-02-leak.md"
review "$T/wt-leak/docs/handoff/2026-10-02-leak.md" "$NM" leak > "$T/wt-leak/docs/handoff/2026-10-02-leak.review"
git -C "$T/wt-leak" add docs; git -C "$T/wt-leak" commit -qm "seed: leak"
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-leak --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"; check "$?" "2" "a review that did not say clean: refused"
has "$T/err" "does not say clean by both the scan and the judge" "  saying so"
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": ["k"]}}}\n' > "$T/s6-open-reg.json"
CLAUDE_REPOS_JSON="$T/s6-open-reg.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"; check "$?" "2" "a review whose origin no confidential scope here has: refused"
has "$T/err" "names no confidential scope in this host's registry" "  saying so"
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": ["k", "%s"], "confidential": true}}}\n' "$(cd "$T/repo" && pwd -P)" > "$T/s6-in-reg.json"
CLAUDE_REPOS_JSON="$T/s6-in-reg.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"; check "$?" "2" "a spawn into a repo of a confidential scope: refused (a bridge waives nothing)"
has "$T/err" "its repo is in a confidential scope" "  saying so"
# a torn registry: whatever may be a spawn refuses; a run asked from inside its own repo goes on (mode_unread)
CLAUDE_REPOS_JSON="$T/origin-torn.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"; check "$?" "2" "a torn registry and a reviewed branch: refused (fails closed)"
has "$T/err" "cannot be told (fails closed)" "  saying why"
(cd "$T" && CLAUDE_REPOS_JSON="$T/origin-torn.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" "  so does an open branch asked from outside its repo"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-torn.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "0" "  and an open branch asked from inside its repo goes on, as the mode's torn read does"
# --start is judged the same: the lander, whose /finish pushes over ssh
# the fired spawn's own worktree, made above: as git lists it
WTS=$(git -C "$T/repo" worktree list --porcelain | sed -n 's/^worktree //p' | grep '/spawn$' | head -1)
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" --start "go" "$WTS" "finish · spawn" --dry-run > "$T/out" 2>&1; check "$?" "0" "a --start on a reviewed spawn's worktree: judged and let through"
check "$(python3 -c 'import shlex, sys; line = next((l for l in open(sys.argv[1]) if l.startswith(("exec env ", "/bin/sh -c "))), ""); toks = shlex.split(line); vals = [toks[i + 1] for i, t in enumerate(toks) if t == "--settings" and i + 1 < len(toks)]; print(len(vals), *vals)' "$T/out")" \
  '1 {"remoteControlAtStartup":false,"permissions":{"denyInsteadOfPrompting":true}}' \
  "  and started with no inward --settings: its one merges Remote Control off and denyInsteadOfPrompting"
hasnt "$T/out" "unbound variable" "  its commits' identity is asked for the worktree it stands in"
printf 'off\n' > "$(cfg_own wharf-runs/deny-prompting)"
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" --start "go" "$WTS" "finish · spawn" --dry-run > "$T/out" 2>&1; check "$?" "0" "  with wharf-runs/deny-prompting off"
check "$(python3 -c 'import shlex, sys; line = next((l for l in open(sys.argv[1]) if l.startswith(("exec env ", "/bin/sh -c "))), ""); toks = shlex.split(line); vals = [toks[i + 1] for i, t in enumerate(toks) if t == "--settings" and i + 1 < len(toks)]; print(len(vals), *vals)' "$T/out")" \
  '1 {"remoteControlAtStartup":false}' "  its one --settings keeps Remote Control off and drops denyInsteadOfPrompting"
rm -f "$(cfg_own wharf-runs/deny-prompting)"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" --start "go" "$T/wt-stale" "finish · stale" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" "  a --start from inside the node on an unvouched tree: refused"
echo "confidential-reach S6's landing review: whose brief needs the review, whose scope the caller is in"
s6pl() { ls "$S6LA"/org.example.claude.dispatch.repo."$1".[0-9]*.plist 2>/dev/null; }
s6rm() { local t; for t in "$@"; do rm_own "$S6LA"/org.example.claude.dispatch.repo."$t".[0-9]*.plist; done; }
s6seed() {   # TOPIC [BRIEF'S TEXT]: a branch of $T/repo seeded as pickup seed --from leaves it, in its own worktree $T/wt-TOPIC
  git -C "$T/repo" branch -q "claude/laptop/2026-10-02-$1" main
  # where dispatch runs it: beside the fired spawn's worktree, as git lists it (the publish gate)
  git -C "$T/repo" worktree add -q "$(dirname "$WTS")/$1" "claude/laptop/2026-10-02-$1"
  ln -s "$(dirname "$WTS")/$1" "$T/wt-$1"
  mkdir -p "$T/wt-$1/docs/handoff"; printf '%s\n' "${2:-# $1 brief}" > "$T/wt-$1/docs/handoff/2026-10-02-$1.md"
  review "$T/wt-$1/docs/handoff/2026-10-02-$1.md" "$NM" > "$T/wt-$1/docs/handoff/2026-10-02-$1.review"
  git -C "$T/wt-$1" add docs; git -C "$T/wt-$1" commit -qm "seed: $1"
}
s6pub() { git --git-dir="$T/repo/.git" send-pack --force "$T/origin.git" "claude/laptop/2026-10-02-$1:refs/heads/claude/laptop/2026-10-02-$1" >/dev/null 2>&1; }   # as the fixture publishes
# S1: a caller in a repo the registry does not list, which a confidential glob takes, is inside that scope
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": ["k", "gl*"], "confidential": true}}}\n' > "$T/s6-glob.json"
git init -q "$PJ/glx"; mkdir -p "$PJ/glx/sub"
s6clear
(cd "$PJ/glx" && CLAUDE_REPOS_JSON="$T/s6-glob.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?:$(s6none)" "2:0" "S1: a caller in an unregistered repo a confidential glob takes, an open repo, no review: refused, nothing written"
has "$T/err" "no review that vouches for its brief" "  saying why"
(cd "$PJ/glx/sub" && CLAUDE_REPOS_JSON="$T/s6-glob.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?:$(s6none)" "2:0" "  from a folder inside that repo too"
(cd "$PJ/glx" && CLAUDE_REPOS_JSON="$T/s6-glob.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" "  a reviewed seed from there: scheduled"
s6clear
# S1: an older reviewed brief and a newer unreviewed one — a confidential caller hands the run the newest
s6seed twob
echo "# a later step, never reviewed" > "$T/wt-twob/docs/handoff/2026-10-03-twob.md"
git -C "$T/wt-twob" add docs; git -C "$T/wt-twob" commit -qm "a newer brief"
s6pub twob
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-twob --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?:$(s6pl twob | wc -l | tr -d ' ')" "2:0" "S1: a reviewed older brief and a newer unreviewed one, from inside the node: refused, nothing written"
has "$T/err" "its newest brief docs/handoff/2026-10-03-twob.md carries no 2026-10-03-twob.review" "  naming the brief no review read"
s6words "$T/err"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-twob --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" "  the same branch from an open caller: its seed's own brief judged, scheduled"
has "$(s6pl twob)" "<string>--origin</string><string>$NM</string>" "  its origin from the seed's review"
s6rm twob
# S2: the spawned run's next brief, written the same day over the reviewed path: its own --next, a
# re-dispatch and the lander's --start come from open callers and judge the seed's brief, never the tip's
s6seed sameday
echo "# step 2, written by the spawned run" > "$T/wt-sameday/docs/handoff/2026-10-02-sameday.md"
git -C "$T/wt-sameday" commit -qam "step 1 built; step 2 brief"
s6pub sameday
(cd "$T/wt-sameday" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-sameday --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" "S2: a same-day next brief over the reviewed path, from the spawned run's own worktree: scheduled"
has "$(s6pl sameday)" "<string>--origin</string><string>$NM</string>" "  carrying the seed's origin"
s6rm sameday
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-sameday --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" "  a re-dispatch from the open repo: scheduled"
s6rm sameday
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" --start "go" "$T/wt-sameday" "finish · sameday" --dry-run > /dev/null 2> "$T/err"; check "$?" "0" "  the lander's --start on it: let through"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-sameday --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "2" "  from inside the node, the newest brief judged: refused"
has "$T/err" "its sha256 differs" "  saying the review vouches for other text"
# answer-road-redo S3: the owner's answer a fire committed into a reviewed brief before it handed its entry back: judged under
# that commit by the next claim and the next fire, while one more edit in it is still an edit after the review
s6seed answered "$(printf '%s\n' '# answered brief' '' '- **D1 — Which road.** One of two.' '  - A — short' '  - B — long' '' '  Reversible: yes' '  ➤ Recommended: A' '  ➤ Answer:')"
S6AB="$T/wt-answered/docs/handoff/2026-10-02-answered.md"
cat > "$T/s6-answer.py" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import answerspast
text = answerspast._tool("keel").merge(open(sys.argv[2]).read(), {"items": {"D1": "Relayed from sk-1 (skipper, 2026-12-24): A"}}, today="2026-12-24")[0]
open(sys.argv[2], "w").write(text)
PY
cat > "$T/s6-claim.py" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("dq_s6", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq_s6", loader)); loader.exec_module(q)
print(q.claim_refusal({"repo": sys.argv[2], "branch": "claude/laptop/2026-10-02-answered", "args": []}, "local=node"))
PY
s6claim() { CLAUDE_REPOS_JSON="$T/origin-repos.json" python3 -B "$T/s6-claim.py" "$B/dispatch-queue" "$T/repo" 2>&1 | tail -n 1; }
python3 -B "$T/s6-answer.py" "$B" "$S6AB"
git -C "$T/wt-answered" commit -qam "Answer: D1 relayed

Ask-Answered: docs/handoff/2026-10-02-answered.md#D1"
s6claim > "$T/s6.claim"; has "$T/s6.claim" "its sha256 differs" "S3: an answer in a reviewed brief that origin does not hold: the node queue's claim refuses it, as any session can type one"
s6sent() { s6pub answered; git -C "$T/repo" fetch -q origin "+refs/heads/claude/laptop/2026-10-02-answered:refs/remotes/origin/claude/laptop/2026-10-02-answered"; }
s6sent
check "$(s6claim)" "(None, False)" "S3: an applied answer in a reviewed brief: the node queue's claim passes"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-answered --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" "  and so does dispatch's own judgement from inside the node"
s6rm answered
sed -i.bak 's/^# answered brief$/# answered brief, and more/' "$S6AB"; rm -f "$S6AB.bak"; git -C "$T/wt-answered" commit -q --amend --no-edit -a; s6sent
s6claim > "$T/s6.claim"; has "$T/s6.claim" "its sha256 differs" "  the same trailer over one more edit: the claim refuses it"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-answered --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "2" "  and dispatch does"
has "$T/err" "its sha256 differs" "  saying the review vouches for other text"
s6rm answered
# S2: what a caller inside the node sends beside a reviewed brief is unreviewed: a --note, a --start prompt
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --note "from the node" > /dev/null 2> "$T/err"); check "$?:$(s6none)" "2:0" "S2: a --note from inside the node to a reviewed spawn: refused, nothing written"
has "$T/err" "a --note from inside a confidential scope" "  saying why"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --note "open" > /dev/null 2> "$T/err"); check "$?" "0" "  from an open caller: scheduled"
s6clear
# pin-why: a --pin PEER's --why from inside the node would ride the ssh line unreviewed; the pin stands (the harness
# adapter's --on is a --pin) and the peer records a fixed reason instead. This fixture's repo is outside the projects
# folder, so the peer road then stops on its own rule (--on needs a repo under it), after the reason was swapped
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --pin buildbox --why "harness: --on names this host" > /dev/null 2> "$T/err")
has "$T/err" "a --pin buildbox from inside a confidential scope: its --why stays here, and buildbox records a fixed reason" "pin-why: a --pin PEER --why from inside the node to a reviewed spawn: not refused for its text (the harness adapter's road); the peer gets a fixed reason"
hasnt "$T/err" "refused for good" "  …no spawn refusal"
s6clear
# pin-needs-reason review-1, finding 1: a caller's DISPATCH_HOST_PIN reads as that --pin (pick b), so its reason text
# meets the same swap and never rides to the peer as typed
(cd "$PJ/k" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/origin-repos.json" DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="harness: words from inside the node" \
  "$B/dispatch" $RB --repo "$T/repo" --on buildbox > /dev/null 2> "$T/err")
has "$T/err" "a --pin buildbox from inside a confidential scope: its --why stays here, and buildbox records a fixed reason" "  the marker's reason from inside the node is swapped as a typed --why is"
s6clear
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" --start "go" "$WTS" "finish · spawn" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" "S2: a --start from inside the node on a reviewed spawn's worktree: refused (its prompt is unreviewed)"
has "$T/err" "a --start from inside a confidential scope" "  saying why"
# S2: the origin's scope comes back with the verdict, from the gate's one registry read
check "$(sed -n '/^spawn_judge() {/,/^}/p' "$B/dispatch" | grep -c 'read_registry')" "0" "S2: spawn_judge reads the registry once, in the gate (no second read a torn write could empty)"
s6clear
echo "confidential-reach S6's third landing review: the target by its git checkout, the caller by its session too"
# item 1: a worktree and a clone of the open repo inside the node's folder read as the node's by their path
# while they push to the open repo: judged by the checkout git names, and refused where the two disagree
git -C "$T/repo" worktree add -q -b claude/laptop/2026-10-02-plain "$PJ/k/wt-plain" main
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" --start "go" "$PJ/k/wt-plain" "finish · plain" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" "item 1: a --start from inside the node on the open repo's worktree in the node's folder: refused"
has "$T/err" "its folder and its git checkout are not in the same confidential scopes" "  naming the split"
git clone -q "$T/origin.git" "$PJ/k/sub"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$PJ/k/sub" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" "  a clone of the open repo nested in the node's folder, asked from the node: refused"
has "$T/err" "its folder and its git checkout are not in the same confidential scopes" "  naming the split"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$PJ/k/sub" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" "  and asked from the open repo: refused too, as the queue's route refuses it"
git -C "$T/repo" worktree remove --force "$PJ/k/wt-plain"; rm_own "$PJ/k/sub"
# the caller by its session's own folder: a node session that runs `cd <open repo> && dispatch …` is inside
# the sessions folder of the suite's own login dir, as the core names it (the publish gate)
SD=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.Path.home() / ".claude" / "sessions")' "$B/../lib")
mkdir -p "$SD"
printf '{"pid": 99999, "sessionId": "s6-node-sess", "cwd": "%s"}\n' "$PJ/k" > "$SD/99999.json"
(cd "$T/repo" && CLAUDE_CODE_SESSION_ID=s6-node-sess CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?:$(s6none)" "2:0" "a node session's dispatch from the open repo, no review: refused by its record's folder, nothing written"
has "$T/err" "(asked from $PJ/k)" "  naming the record's folder that decided, not the open repo it was typed in"
(cd "$T/repo" && CLAUDE_CODE_SESSION_ID=s6-node-sess CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --note "x" > /dev/null 2> "$T/err"); check "$?" "2" "  its --note to a reviewed spawn: refused"
has "$T/err" "a --note from inside a confidential scope" "  saying why"
(cd "$T/repo" && CLAUDE_CODE_SESSION_ID=s6-node-sess CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" "  a reviewed spawn from there: scheduled"
has "$(plr)" "<key>DISPATCH_ORIGIN</key><string>$PJ/k</string>" "  its plist records the session's folder, so the fire-time judgement sees the same caller"
s6clear
(cd "$T/repo" && CLAUDE_CODE_SESSION_ID=s6-no-record CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" "  a session with no record: the shell's folder decides (a headless run may keep none)"
rm_own "$S6LA"/org.example.claude.dispatch.repo.demo.[0-9]*.plist; rm -f "$SD/99999.json"
# a repo in two confidential scopes, and a review out of another scope than the caller's
git init -q "$PJ/k2"
printf '{"repos": {"k": {}, "k2": {}}, "scopes": {"node": {"repos": ["k"], "confidential": true}, "node2": {"repos": ["k2", "k"], "confidential": true}}}\n' > "$T/s6-two.json"
(cd "$PJ/k2" && CLAUDE_REPOS_JSON="$T/s6-two.json" "$B/dispatch" $BR --repo "$PJ/k" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err")
hasnt "$T/err" "its repo is in a confidential scope" "a repo in two scopes, asked from its second: that scope's own run, never refused as a spawn"
(cd "$PJ/k2" && CLAUDE_REPOS_JSON="$T/s6-two.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?:$(s6none)" "2:0" "a caller in node2 handing on a brief reviewed out of node: refused, nothing written"
has "$T/err" "its review names another confidential scope as its origin than the one it is asked from" "  saying why"
s6clear
echo "confidential-reach S6's fourth landing review: one rule of which review counts, the brief handed, the push"
# item 1: a seed made beside a spawn keeps its source's review under the source's topic; by the core's one rule
# (a review of the run's own topic) it is an open run, for the gate, the queue's has_review and pickup alike
git -C "$T/repo" branch -q claude/laptop/2026-10-03-beside "$RB"
git -C "$T/repo" worktree add -q "$(dirname "$WTS")/beside" claude/laptop/2026-10-03-beside
WBS="$(dirname "$WTS")/beside"; echo "# beside brief" > "$WBS/docs/handoff/2026-10-03-beside.md"
git -C "$WBS" add docs; git -C "$WBS" commit -qm "seed: beside"
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "claude/laptop/2026-10-03-beside:refs/heads/claude/laptop/2026-10-03-beside" >/dev/null 2>&1
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-03-beside --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" "item 1: a seed beside a spawn, no --origin, from an open caller: scheduled, an open run"
hasnt "$(s6pl beside)" "<string>--origin</string>" "  carrying no origin: its source's review is not its own"
s6rm beside
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-03-beside --repo "$T/repo" --at "$FUT 04:10" --origin "$NM" > /dev/null 2> "$T/err"); check "$?:$(s6pl beside | wc -l | tr -d ' ')" "2:0" "  with --origin: refused, nothing written (no review of its own vouches for its brief)"
has "$T/err" "its seed carries no docs/handoff/*.review of its own topic" "  saying the review it carries is another topic's"
check "$(python3 - "$B/dispatch-queue" "$T/repo" <<'PYQ'
import sys, importlib.machinery, importlib.util
l = importlib.machinery.SourceFileLoader("dq", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", l)); l.exec_module(m)
print(m.has_review(sys.argv[2], "claude/laptop/2026-10-03-beside"), m.has_review(sys.argv[2], "claude/laptop/2026-10-02-spawn"))
PYQ
)" "False True" "  the queue's has_review reads it so: no spawn; the source is one"
# item 3: one seed commit carrying a reviewed brief and a newer unreviewed one: dispatch would hand the run the
# newer, so an open caller's run is refused, never started on text no review read
git -C "$T/repo" branch -q claude/laptop/2026-10-02-dbl main
git -C "$T/repo" worktree add -q "$(dirname "$WTS")/dbl" claude/laptop/2026-10-02-dbl
WDB="$(dirname "$WTS")/dbl"; mkdir -p "$WDB/docs/handoff"; echo "# dbl brief" > "$WDB/docs/handoff/2026-10-02-dbl.md"
review "$WDB/docs/handoff/2026-10-02-dbl.md" "$NM" > "$WDB/docs/handoff/2026-10-02-dbl.review"
echo "# a newer brief, never reviewed" > "$WDB/docs/handoff/2026-10-03-dbl.md"
git -C "$WDB" add docs; git -C "$WDB" commit -qm "seed: dbl, two briefs"
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "claude/laptop/2026-10-02-dbl:refs/heads/claude/laptop/2026-10-02-dbl" >/dev/null 2>&1
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-dbl --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?:$(s6pl dbl | wc -l | tr -d ' ')" "2:0" "item 3: a seed carrying a newer unreviewed brief beside its reviewed one, from an open caller: refused, nothing written"
has "$T/err" "its seed carries docs/handoff/2026-10-03-dbl.md, newer than the brief its review vouches for" "  naming the brief the run would be handed"
has "$T/err" "refused for good" "  for good"
s6words "$T/err"
# item 4: a caller inside the node pushes its local branch: a commit past the reviewed seed is refused
s6seed pushx; s6pub pushx
echo "print('from the node')" > "$T/wt-pushx/code.py"; git -C "$T/wt-pushx" add code.py; git -C "$T/wt-pushx" commit -qm "code, never reviewed"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-pushx --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?:$(s6pl pushx | wc -l | tr -d ' ')" "2:0" "item 4: from inside the node, a commit origin lacks past the reviewed seed: refused, nothing written"
has "$T/err" "origin has not got beyond its seed's brief and review (code.py)" "  naming the path the push would carry"
has "$T/err" "(asked from $PJ/k)" "  and the folder it was judged from, a typed caller's"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-pushx --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" "  the same branch from an open caller: scheduled (an open session's own commits)"
s6rm pushx
# the sixth review's first pass: the same check where the only unpushed commit is the repo's own local main, ahead of
# origin (`pickup seed --from` bases the seed on it): refused for now — pushing main fixes it — never dropped for good
M0=$(git -C "$T/repo" rev-parse main)
BL=$(printf 'local main\n' | git -C "$T/repo" hash-object -w --stdin)
TR=$(GIT_INDEX_FILE="$T/mi.idx" sh -c 'git -C "$1" read-tree main && git -C "$1" update-index --add --cacheinfo 100644,"$2",ahead.txt && git -C "$1" write-tree' _ "$T/repo" "$BL")
git -C "$T/repo" update-ref refs/heads/main "$(git -C "$T/repo" commit-tree "$TR" -p "$M0" -m "local main, ahead of origin")"
s6seed mainah; s6pub mainah
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-mainah --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" \
  "sixth review: from inside the node, only the local main ahead of origin past the seed: refused…"
has "$T/err" "they are all this repo's local main, ahead of origin: the owner pushes it, or resets it to origin's" "  saying what fixes it"
git -C "$T/repo" update-ref refs/heads/main "$M0"; s6rm mainah
# the smaller list: a bad `repos` type reads as torn (refused, never a crash); a symlinked absolute key is its repo
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": 5, "confidential": true}}}\n' > "$T/s6-badtype.json"
CLAUDE_REPOS_JSON="$T/s6-badtype.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"; check "$?:$(s6none)" "2:0" "a confidential scope whose repos is no list: refused as a torn registry, nothing written"
has "$T/err" "cannot be told (fails closed)" "  saying why"
hasnt "$T/err" "Traceback" "  never a crash"
has "$T/err" "the next step waits for a run to end" "  a refusal a wait fixes says the cap's waiting words (AGENTS.md's dispatch-refusal trap)"
ln -s "$(cd "$T/repo" && pwd -P)" "$T/repo-link"
printf '{"repos": {"k": {}}, "scopes": {"node": {"repos": ["k", "%s"], "confidential": true}}}\n' "$T/repo-link" > "$T/s6-link-reg.json"
CLAUDE_REPOS_JSON="$T/s6-link-reg.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"; check "$?" "2" "a confidential key spelled through a symlink takes its repo by real path: a spawn into it refused"
has "$T/err" "its repo is in a confidential scope" "  as the plain spelling is"
# --dry-run fetches nothing: an --origin branch on origin this host has not fetched is judged as not here yet
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "claude/laptop/2026-10-02-dbl:refs/heads/claude/laptop/2026-10-02-unfetched" >/dev/null 2>&1
FH0=$(cat "$T/repo/.git/FETCH_HEAD" 2>/dev/null | shasum | cut -c1-12)
CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-unfetched --repo "$T/repo" --at "$FUT 04:10" --origin "$NM" --dry-run > /dev/null 2> "$T/err"
check "$?" "2" "  refused for now under --dry-run"
has "$T/err" "no seed commit to judge here" "  as a branch not here yet"
check "$(cat "$T/repo/.git/FETCH_HEAD" 2>/dev/null | shasum | cut -c1-12)" "$FH0" "--dry-run of an --origin branch not here: no fetch (FETCH_HEAD untouched)"
s6clear
echo "confidential-reach S6's fifth landing review: the accident roads (the owner's accident standard, 2026-10-30)"
# item 2: a caller in two scopes is a scope's own run only where every scope it is in takes the repo — main refused
# a caller in a repo node and node2 share, dispatching a repo of node alone (the narrowed-guard trap)
git init -q "$PJ/sh"
printf '{"repos": {"k": {}, "k2": {}, "sh": {}}, "scopes": {"node": {"repos": ["k", "sh", "%s"], "confidential": true}, "node2": {"repos": ["k2", "sh"], "confidential": true}}}\n' \
  "$(cd "$T/repo" && pwd -P)" > "$T/s6-share.json"
(cd "$PJ/sh" && CLAUDE_REPOS_JSON="$T/s6-share.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" \
  "item 2: a caller in a repo two scopes share, for a repo of one of them: refused, as main refused it"
has "$T/err" "its repo is in a confidential scope" "  as a spawn into a confidential repo"
printf '{"pid": 99994, "sessionId": "s6-two-sess", "cwd": "%s"}\n' "$PJ/k2" > "$SD/99994.json"
(cd "$PJ/k" && CLAUDE_CODE_SESSION_ID=s6-two-sess CLAUDE_REPOS_JSON="$T/s6-share.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" \
  "  a shell in node's repo whose session folder is in node2, for node's repo: refused"
rm -f "$SD/99994.json"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/s6-share.json" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err")
hasnt "$T/err" "its repo is in a confidential scope" "  a caller in node alone, for node's repo: node's own run, as before"
# the sixth landing review: a caller in two scopes with a review out of one carries the other's text unreviewed
printf '{"repos": {"k": {}, "k2": {}, "sh": {}}, "scopes": {"node": {"repos": ["k", "sh"], "confidential": true}, "node2": {"repos": ["k2", "sh"], "confidential": true}}}\n' > "$T/s6-share2.json"
(cd "$PJ/sh" && CLAUDE_REPOS_JSON="$T/s6-share2.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" \
  "sixth review: a caller in a repo node and node2 share, a spawn reviewed out of node alone: refused"
has "$T/err" "the caller is in more than one confidential scope" "  saying why"
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/s6-share2.json" "$B/dispatch" $RB --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "0" \
  "  the same spawn from node alone: passes"
# item 10: a spawn branch this host never fetched, dispatched with no --origin: fetched, so its review is read and
# its origin rides along — with no commit the gate saw no review and the queue's route sent it to the fleet
git clone -q -b claude/laptop/2026-10-02-nobrief "$T/origin.git" "$T/cl-unf"
git -C "$T/cl-unf" checkout -q -b claude/laptop/2026-10-02-unf; mkdir -p "$T/cl-unf/docs/handoff"
echo "# unf brief" > "$T/cl-unf/docs/handoff/2026-10-02-unf.md"
review "$T/cl-unf/docs/handoff/2026-10-02-unf.md" "$NM" > "$T/cl-unf/docs/handoff/2026-10-02-unf.review"
git -C "$T/cl-unf" add docs; git -C "$T/cl-unf" -c user.email=t@t -c user.name=t commit -qm "seed: unf"
git --git-dir="$T/cl-unf/.git" send-pack "$T/origin.git" "claude/laptop/2026-10-02-unf:refs/heads/claude/laptop/2026-10-02-unf" >/dev/null 2>&1
check "$(git -C "$T/repo" rev-parse --verify --quiet claude/laptop/2026-10-02-unf; git -C "$T/repo" rev-parse --verify --quiet origin/claude/laptop/2026-10-02-unf)" "" "  (the branch is on origin only)"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-unf --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "0" \
  "item 10: a reviewed spawn on origin only, no --origin, from an open caller: scheduled"
has "$(s6pl unf)" "<string>--origin</string><string>$NM</string>" "  its review read from the fetched tip: the origin rides along, as a spawn"
check "$(git -C "$T/repo" rev-parse --verify --quiet origin/claude/laptop/2026-10-02-unf)" "$(git --git-dir="$T/origin.git" rev-parse claude/laptop/2026-10-02-unf)" \
  "  fetched into the branch's own remote ref (the seventh review)"
check "$(grep -c 'rev-parse[^#]*FETCH_HEAD' "$B/dispatch")" "0" \
  "  and judged from it, never from FETCH_HEAD, the checkout's one file two dispatches at once overwrite (the seventh review)"
s6rm unf
# the sixth landing review: the same branch where origin does not answer — the fetch failed, the gate saw no commit and
# passed it as an open run. Refused for now (a wait fixes it), nothing written; origin's own "no such branch" is not
git clone -q --single-branch -b claude/laptop/2026-10-02-nobrief "$T/origin.git" "$T/cl-nofetch"
git -C "$T/cl-nofetch" remote set-url origin "$T/gone.git"
(cd "$T/cl-nofetch" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-unf --repo "$T/cl-nofetch" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?:$(s6pl unf | wc -l | tr -d ' ')" "2:0" \
  "sixth review: a branch whose fetch fails (origin does not answer), from an open caller: refused, nothing written"
has "$T/err" "origin did not answer for claude/laptop/2026-10-02-unf" "  saying why"
has "$T/err" "the next step waits for a run to end" "  for now, in the cap's waiting words"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-nosuchbranch --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "1" \
  "  a branch origin answers it has not: the not-on-origin refusal, as before"
has "$T/err" "is not on origin" "  in its words"
# a branch that origin holds only as wharf's mid-turn side ref (the branch itself deleted after its landing) is not on origin
# seeded from a branch origin holds (its own HEAD is unborn here), and proved to exist before the dispatch call
git -C "$T/origin.git" update-ref refs/wip/claude/laptop/2026-11-06-wiponly refs/heads/claude/laptop/2026-10-02-nobrief
check "$(git -C "$T/origin.git" for-each-ref --count=1 --format=x refs/wip/claude/laptop/2026-11-06-wiponly)" "x" "  (the fixture: the side ref exists on origin)"
check "$(git -C "$T/repo" ls-remote --exit-code origin claude/laptop/2026-11-06-wiponly > /dev/null 2>&1; echo $?)" "0" "  (…and a bare-name probe, as the old line ran it, finds it: the case tells the two apart)"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-11-06-wiponly --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2> "$T/err"); check "$?" "1" \
  "  a branch origin holds only as refs/wip/<branch> (the mid-turn side ref): the not-on-origin refusal"
has "$T/err" "is not on origin" "  in its words"
# item 9: a fired one-shot's first judgement refusing for good writes a FAILED line to its log, which helm's
# follow-up reads as a spent retry (FOR_GOOD_RE); the stderr line alone left the retry pending for ever
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" DISPATCH_LABEL=org.example.claude.dispatch.repo.demo.209901010410 \
  "$B/dispatch" $BR --repo "$T/repo" --headless --origin "$NM" > "$T/s6-f9.log" 2>&1); check "$?" "2" "item 9: a fired unreviewed one-shot with a confidential --origin: refused"
check "$(grep -c '^FAILED: refused for good' "$T/s6-f9.log")" "1" "  one FAILED line saying \"refused for good\" in its log, for helm's follow-up"
s6fetch() { local t; for t in "$@"; do git -C "$T/repo" fetch -q origin "refs/heads/claude/laptop/2026-10-02-$t:refs/remotes/origin/claude/laptop/2026-10-02-$t"; done; }   # what a push leaves
# item 5: the node queue's claim road runs the unpushed check — its entry was asked from inside the node, and the
# fired run reuses this host's local branch, which its checkpoint hook pushes
s6seed clm; s6pub clm; s6fetch clm
echo "print('from the node')" > "$T/wt-clm/code.py"; git -C "$T/wt-clm" add code.py; git -C "$T/wt-clm" commit -qm "code, never reviewed"
cat > "$T/s6claim.py" <<'PYQ'
import sys, importlib.machinery, importlib.util
l = importlib.machinery.SourceFileLoader("dq", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", l)); l.exec_module(m)
why, final = m.claim_refusal({"repo": sys.argv[2], "branch": "claude/laptop/2026-10-02-clm"}, "local=node")
print(final, "origin has not got beyond its seed's brief and review (code.py)" in (why or ""))
PYQ
check "$(CLAUDE_REPOS_JSON="$T/origin-repos.json" python3 "$T/s6claim.py" "$B/dispatch-queue" "$T/repo")" "True True" "item 5: a node queue's claim of a reviewed seed with an unpushed commit past it: refused for good, naming the path"
cat > "$T/s6gone.py" <<'PYQ'
import sys, importlib.machinery, importlib.util
l = importlib.machinery.SourceFileLoader("dq", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", l)); l.exec_module(m)
for e, store in (({"repo": sys.argv[2], "branch": "claude/laptop/2026-10-02-gone", "args": ["--origin", sys.argv[3]]}, "local=_spawn"),
                 ({"repo": sys.argv[2], "branch": "claude/laptop/2026-10-02-gone"}, "local=node")):
    why, final = m.claim_refusal(e, store)
    print(final, "this host has not got" in (why or ""))
PYQ
check "$(CLAUDE_REPOS_JSON="$T/origin-repos.json" python3 "$T/s6gone.py" "$B/dispatch-queue" "$T/repo" "$NM" | tr '\n' ' ')" "True True True True " \
  "seventh review: a host-local entry whose branch is gone here (a spawn's with --origin, a node's): dropped for good, never handed back hourly"
check "$(python3 -c 'import pathlib, sys
lines = pathlib.Path(sys.argv[1]).read_text().splitlines()
sites = [s for s in lines if "env -u DISPATCH_LABEL" in s]
emits = [s for s in lines if s.lstrip().startswith("echo ") and "unset " in s and "DISPATCH_SPAWN_HELD" in s]
names = ("DISPATCH_SPAWN_HELD", "DISPATCH_QUEUE_JOB", "DISPATCH_QUEUE_LEASE", "DISPATCH_QUEUE_SPAWN",
         "DISPATCH_HOST_PREFER_TYPED")
print(bool(sites) and bool(emits) and all("-u " + n in s for s in sites for n in names)
      and all(n in s for s in emits for n in names))' "$B/dispatch")" "True" \
  "seventh review: every shell launch, including a finish spec, drops spawn and claim variables (and S3's typed mark)"
# item 11: dispatch's after_merge merges origin/main into the step's branch, a local commit: what it brings is on
# origin already, so a caller inside the node is not refused for it (-m listed every path main changed)
git -C "$T/repo" branch -q claude/laptop/2026-10-02-mbase main; git -C "$T/repo" worktree add -q "$(dirname "$WTS")/mbase" claude/laptop/2026-10-02-mbase
echo "main moved" > "$(dirname "$WTS")/mbase/moved.txt"; git -C "$(dirname "$WTS")/mbase" add moved.txt; git -C "$(dirname "$WTS")/mbase" commit -qm "main moves"
s6pub mbase; s6seed mrg; s6pub mrg; s6fetch mbase mrg
git -C "$T/wt-mrg" merge -q --no-edit origin/claude/laptop/2026-10-02-mbase
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-mrg --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "0" \
  "item 11: from inside the node, a reviewed seed with a local merge of what origin has: not refused"
hasnt "$T/err" "moved.txt" "  the merged path is no unpushed path"
echo "an evil merge's own text" > "$T/wt-mrg/evil.txt"; git -C "$T/wt-mrg" add evil.txt; git -C "$T/wt-mrg" commit -q --amend --no-edit
(cd "$PJ/k" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-mrg --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" \
  "  a merge that brings text of its own (an evil merge): refused"
has "$T/err" "(evil.txt)" "  naming that path alone"
# item 8: a review that arrived inside a merge commit has no plain add for seed_commit to find: the tip is judged as
# the seed, with the newest-brief rule — a newer unreviewed brief beside it is refused, never passed on the review alone
git -C "$T/repo" branch -q claude/laptop/2026-10-02-evm main; git -C "$T/repo" worktree add -q "$(dirname "$WTS")/evm" claude/laptop/2026-10-02-evm
WEV="$(dirname "$WTS")/evm"; git -C "$WEV" merge -q --no-ff --no-commit claude/laptop/2026-10-02-mbase
mkdir -p "$WEV/docs/handoff"; echo "# evm brief" > "$WEV/docs/handoff/2026-10-02-evm.md"
review "$WEV/docs/handoff/2026-10-02-evm.md" "$NM" > "$WEV/docs/handoff/2026-10-02-evm.review"
echo "# a newer brief, never reviewed" > "$WEV/docs/handoff/2026-10-03-evm.md"
git -C "$WEV" add docs; git -C "$WEV" commit -qm "merge mbase, the review inside it"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" claude/laptop/2026-10-02-evm --repo "$T/repo" --at "$FUT 04:10" --dry-run > /dev/null 2> "$T/err"); check "$?" "2" \
  "item 8: a review inside a merge, a newer unreviewed brief beside it, from an open caller: refused"
has "$T/err" "its seed carries docs/handoff/2026-10-03-evm.md, newer than the brief its review vouches for" "  by the newest-brief rule"
s6clear

fi
# ---- part 3: the child link (dispatch's header): a run started for a session nests under it in Sheepfold
if part_on 3; then
echo "the child link: a run started for a session nests under it in Sheepfold (header, The child link)"
KIDS="$FOLD/children"; [ -d "$FOLD" ] && rm_own "$FOLD"
UUIDRE='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
cl_rec() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get(sys.argv[2], ""))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)" "$1"; }
cl_kids() { ls -A "$KIDS" 2>/dev/null | wc -l | tr -d ' '; }
cl_env() { python3 -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1], "rb"))["EnvironmentVariables"].get(sys.argv[2], ""))' "$1" "$2"; }
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-caller "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null 2>"$T/link.err"
P=$(pl); PL=$(basename "$P" .plist); KSID=$(cl_env "$P" DISPATCH_SID)
check "$(cl_env "$P" DISPATCH_PARENT)" "sess-caller" "a session's scheduled run carries the session's id in its plist"
check "$(printf '%s\n' "$KSID" | grep -cE "$UUIDRE")" "1" "  and the child's id its caller made, one claude takes as --session-id"
check "$(cat "$KIDS/$KSID.json" 2>&1)" '{"parent": "sess-caller"}' "  linked here once scheduled: children/<child id>.json names the parent"
# ships-default S3's one line to a typed caller (whose asks go where) is main's, not the link's: the link adds none
check "$(grep -v "^dispatch: the run's asks go to " "$T/link.err")" "" "  silently: a caller reads every line dispatch prints"
check "$(ls -A "$KIDS" | grep -c '^\.')" "0" "  no temporary file left (tmp + rename)"
: > "$T/env.calls"; : > "$T/claude.calls"
DISPATCH_PARENT=sess-caller DISPATCH_SID=$KSID DISPATCH_LOG="$T/link.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/claude.calls" "--session-id $KSID " "fired: the run is the session its caller linked"
check "$(cl_rec session) $(cl_rec parent)" "$KSID sess-caller" "  its record names it, and gains parent="
has "$T/link.log" "== linked: child $KSID of session sess-caller (Sheepfold)" "  linked again where it runs, and its log says so"
check "$(grep -cE '^DISPATCH_(PARENT|SID)=' "$T/env.calls")" "0" "  the session inherits neither variable: its own dispatch names itself"
DISPATCH_PARENT=sess-caller DISPATCH_SID=$KSID DISPATCH_LOG="$T/link2.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
S2=$(cl_rec session)
check "$([ "$S2" != "$KSID" ] && printf '%s\n' "$S2" | grep -cE "$UUIDRE") $(cl_rec parent)" "1 sess-caller" \
  "the same id fired again (a re-armed job), a run record here names it: a new id, under the same parent"
check "$(cat "$KIDS/$S2.json" 2>&1)" '{"parent": "sess-caller"}' "  linked where it runs"
DISPATCH_PARENT=sess-caller DISPATCH_SID=not-a-uuid DISPATCH_LOG="$T/link3.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(cl_rec session | grep -cE "$UUIDRE") $(cl_rec parent)" "1 sess-caller" "  a carried child id that is no session id: a fresh one, the parent kept"
CLAUDE_CODE_SESSION_ID=sess-hand DISPATCH_PARENT=sess-caller DISPATCH_LOG="$T/link4.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(cl_rec parent)" "sess-caller" "  a fired job run by hand inside a session: the job's parent, never the session it sits in"
env -u DISPATCH_LABEL -u CLAUDE_CODE_SESSION_ID "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null 2>&1; P=$(pl); PL=$(basename "$P" .plist)
check "$(grep -c 'DISPATCH_PARENT\|DISPATCH_SID' "$P")" "0" "no CLAUDE_CODE_SESSION_ID: no parent and no child id in the plist"
N0=$(cl_kids)
DISPATCH_LOG="$T/nolink.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(cl_kids) $(cl_rec parent)" "$N0 " "  and its run links nothing, its record no parent"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID='../x' "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null 2>&1
check "$(grep -c 'DISPATCH_PARENT' "$(pl)") $(cl_kids)" "0 $N0" "an id that is no file name in Sheepfold's reader is no parent"
rm_own "$KIDS"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-dry "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --dry-run >/dev/null 2>&1
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-probe "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --probe >/dev/null 2>&1
check "$(cl_kids) $(grep -c DISPATCH_PARENT "$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.demo.probe.*.plist 2>/dev/null | head -1)" 2>/dev/null)" "0 0" \
  "a dry run links nothing, nor a probe (whose plist names no parent)"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.demo.probe.*.plist
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-carry DISPATCH_PARENT= "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null 2>&1
check "$(cl_kids) $(grep -c DISPATCH_PARENT "$(pl)")" "0 0" "a session's call that carries DISPATCH_PARENT, even empty (a rebuilt resume): never its own child"
# silent when the folder cannot be written: a caller reads every line dispatch prints
mkdir -p "$KIDS"; chmod 555 "$KIDS"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-ro "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null 2>"$T/link-ro.err"; rc=$?
chmod 755 "$KIDS"
check "$rc $(grep -v "^dispatch: the run's asks go to " "$T/link-ro.err")" "0 " "a children/ folder it cannot write: scheduled, and nothing said (root writes it anyway)"
# pruned at each write: links older than 14 days go; younger ones, and anything not a link, stay
mkdir -p "$KIDS"; : > "$KIDS/old.json"; : > "$KIDS/.old.json.tmp.1"; : > "$KIDS/notes.txt"; : > "$KIDS/young.json"
ago() { python3 -c 'import datetime, sys; print((datetime.datetime.now() - datetime.timedelta(days=int(sys.argv[1]))).strftime("%Y%m%d%H%M"))' "$1"; }
touch -t "$(ago 15)" "$KIDS/old.json" "$KIDS/.old.json.tmp.1" "$KIDS/notes.txt"; touch -t "$(ago 13)" "$KIDS/young.json"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-prune "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null 2>&1
check "$(ls -A "$KIDS" | grep -E '^(old|young|notes|\.old)' | LC_ALL=C sort | xargs)" "notes.txt young.json" "a write prunes links older than 14 days, and only links"
echo "  over ssh: the caller links the child it named; the peer carries both on"
: > "$T/ssh.calls"; rm_own "$KIDS"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-far "$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "@$EP" >/dev/null 2>&1
FSID=$(grep -o 'DISPATCH_SID=[0-9a-f-]*' "$T/ssh.calls" | tail -1); FSID=${FSID#DISPATCH_SID=}
has "$T/ssh.calls" "DISPATCH_PARENT=sess-far DISPATCH_SID=$FSID " "the parent and a child id made here cross the wire"
check "$(printf '%s\n' "$FSID" | grep -cE "$UUIDRE") $(cat "$KIDS/$FSID.json" 2>&1)" '1 {"parent": "sess-far"}' "  linked on this Mac, the parent's, once the peer took it"
rm_own "$KIDS"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-far "$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "@$EP" --dry-run >/dev/null 2>&1
env -u DISPATCH_LABEL STUB_SSH_RC=1 CLAUDE_CODE_SESSION_ID=sess-far "$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at "@$EP" >/dev/null 2>&1
check "$(cl_kids)" "0" "  a dry run, or a peer that refused, links nothing"
env -u DISPATCH_LABEL DISPATCH_PARENT=sess-far DISPATCH_SID=$FSID "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null 2>&1
check "$(cl_env "$(pl)" DISPATCH_PARENT) $(cl_env "$(pl)" DISPATCH_SID) $(cl_kids)" "sess-far $FSID 0" \
  "  the peer's plist carries both, and it links nothing until its run starts (no session there)"
echo "  --start: its caller's own session only, never a carried parent"
rm_own "$KIDS"; LS1=$(python3 -c 'import uuid; print(uuid.uuid4())'); LS2=$(python3 -c 'import uuid; print(uuid.uuid4())')
CLAUDE_CODE_SESSION_ID=sess-launcher DISPATCH_LOG="$T/start-link.log" "$B/dispatch" --start go "$T/repo" "finish · link" --session-id "$LS1" --headless >/dev/null 2>&1
check "$(cat "$KIDS/$LS1.json" 2>&1)" '{"parent": "sess-launcher"}' "a session's --start links its run"
env -u CLAUDE_CODE_SESSION_ID DISPATCH_PARENT=sess-far DISPATCH_SID=$FSID DISPATCH_LOG="$T/start-link2.log" "$B/dispatch" --start go "$T/repo" "finish · link2" --session-id "$LS2" --headless >/dev/null 2>&1
check "$(cl_rec session) $([ -e "$KIDS/$LS2.json" ] && echo linked || echo none) $(cl_kids)" "$LS2 none 1" \
  "  autofinish-run's (no session, a carried parent and id): its own id, linked nowhere"
CLAUDE_CODE_SESSION_ID=sess-other DISPATCH_LOG="$T/start-link3.log" "$B/dispatch" --start go "$T/repo" "finish · link3" --resume "$LS1" --headless >/dev/null 2>&1
check "$(cl_rec session) $(cl_rec parent) $(cat "$KIDS/$LS1.json" 2>&1) $(cl_kids)" "$LS1  {\"parent\": \"sess-launcher\"} 1" \
  "  a plain --resume continues a session: its link kept as it was, no parent recorded, nothing new linked"
rm -f "$(pl)"; rm_own "$FOLD"
fi

# ---- part 2: a direct run goes through launchd (an orphaned watcher, 2026-10-05)
if part_on 2; then
echo "a direct run goes through launchd (an orphaned watcher, 2026-10-05)"
: > "$T/calls"; : > "$T/claude.calls"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; LATER=$(pl)
# the clock before the run too: dispatch reads it while scheduling, and the memory probe's 2 s and
# berth's sample can carry the run over a minute boundary on a loaded Mac
T0=$(date +%s)
env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$T/repo" > "$T/out" 2>&1; check "$?" "0" "a run without a launchd label…"
has "$T/out" "through launchd, in about 2 min" "  …is scheduled --next's margin out (a minute could fire at once, or never)"
has "$T/calls" "bootstrap gui/" "  as a launchd job"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  and starts no claude in this shell"
check "$([ -f "$LATER" ] && echo kept || echo gone)" "kept" "  a pending /later job is left alone…"
has "$T/out" "left $(basename "$LATER" .plist) scheduled: a direct run replaces no /later job" "  …and named"
D=$(( $(date +%s) + 90 )); M0=$(dateat $((T0 + 90)) +%Y%m%d%H%M); M1=$(dateat "$D" +%Y%m%d%H%M); M2=$(dateat $((D + 60)) +%Y%m%d%H%M)
ls "$HOME"/.local/state/wharf-runs/jobs/ | grep -qE "demo\.($M0|$M1|$M2)\.plist"; check "$?" "0" "  the fire minute is 90 s out or the one after"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null

fi
echo "the visible run: interactive claude in screen, a window, an end"
# A named process for the stuck-hook tree: Darwin uses argv[0]; Linux uses the executable's
# basename. Never link/copy a coreutils binary on Linux (the uutils multicall trap).
if [ "$(uname)" = Darwin ]; then
  ln -s /bin/sleep "$T/stuck-hook"
else
  # a TERM ends its sleep too: the case's kill and pkill reach only this script
  printf '#!/bin/sh\ntrap '"'"'kill $! 2>/dev/null; exit 143'"'"' TERM\nsleep "$1" & wait\n' > "$T/stuck-hook"; chmod +x "$T/stuck-hook"
fi
# claude: -p answers and exits; interactive writes its session record as STUB_RUN says, then waits
cat > "$T/claude" <<EOF
#!/bin/bash
env >> "$T/env.calls"; echo "claude \$*" >> "$T/claude.calls"; pwd >> "$T/claude.calls"
case " \$* " in *" -p "*) [ -n "\${STUB_HANG:-}" ] && { trap 'echo "TERM -p" >> "$T/claude.calls"; exit 143' TERM; while [ -d "$T" ] && [ \$SECONDS -lt \${STUB_HANG_S:-900} ]; do sleep 0.2; done; }; echo ok; exit 0;; esac
sid=; prev=; for a in "\$@"; do [ "\$prev" = --session-id ] && sid=\$a; [ "\$prev" = --resume ] && [ -z "\$sid" ] && sid=\$a; prev=\$a; done
rec="\$HOME/.claude/sessions/\$\$.json"; mkdir -p "\$HOME/.claude/sessions" "\$HOME/.claude/projects/x"
old=\$(( (\$(date +%s) - 700) * 1000 ))
trap 'echo "TERM \$\$" >> "$T/claude.calls"; echo "claude TERM \$\$" >> "$T/order"; rm -f "\$rec"; exit 0' TERM
# the worktree lock checkpoint.py would take for this session
if [ -n "\${STUB_LOCK:-}" ]; then gd=\$(git rev-parse --absolute-git-dir) && mkdir -p "\$gd/claude" && printf '{"session": "%s"}' "\$sid" > "\$gd/claude/owner.json"; fi
case "\${STUB_RUN:-work}" in
  work) printf '{"sessionId":"%s","status":"idle","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec"
        echo '{"type":"assistant","message":{"content":[{"type":"text","text":"ok"}]}}' > "\$HOME/.claude/projects/x/\$sid.jsonl";;
  busy) printf '{"sessionId":"%s","status":"busy","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec"
        echo '{"type":"user","message":{"content":"the brief"},"timestamp":"2026-10-15T00:00:00Z"}' > "\$HOME/.claude/projects/x/\$sid.jsonl";;
  # busy with its own check running on its worktree (checking), or that and a usage-limit stop (limited):
  # the lifetime cap's spare and its cut (yard-followups, 2026-11-02)
  checking|limited) printf '{"sessionId":"%s","status":"busy","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec"
        t="\$HOME/.claude/projects/x/\$sid.jsonl"
        echo '{"type":"user","message":{"content":"the brief"},"timestamp":"2026-10-15T00:00:00Z"}' > "\$t"
        [ "\$STUB_RUN" = limited ] && echo '{"type":"assistant","message":{"content":[{"type":"text","text":"You'"'"'ve hit your weekly limit · resets Nov 8, 11am (UTC)"}]}}' >> "\$t"
        # STUB_CK_SCRATCH: its --out in this session's own scratch folder there (the finish skill's nohup'd check), and a
        # second check on the same worktree whose --out is another session's, which the end must leave running
        ckout="$T/ck-out"; [ -n "\${STUB_CK_SCRATCH:-}" ] && ckout="\$STUB_CK_SCRATCH/proj/\$sid/sp/ck"
        "$T/ckbin/bin/check" "\$PWD" --out "\$ckout" & echo \$! > "$T/ck.pid"
        if [ -n "\${STUB_CK_SCRATCH:-}" ]; then
          "$T/ckbin/bin/check" "\$PWD" --out "\$STUB_CK_SCRATCH/proj/other-session/sp/ck" & echo \$! > "$T/ck-sib.pid"
        fi;;
  # busy with no prompt in the transcript: stuck in its UserPromptSubmit hooks (the build Mac, 2026-10-15)
  hooked) "$T/stuck-hook" 30 & hook=\$!; ready=
          # Do not report the busy registry until its named hook has started.
          for _ in \$(seq 50); do   # 5 s: a loaded Mac's fork and exec
            if ps -o comm= -p "\$hook" | grep -q stuck-hook; then ready=1; break; fi
            sleep 0.1
          done
          [ -n "\$ready" ] || { kill "\$hook"; exit 1; }
          printf '{"sessionId":"%s","status":"busy","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec";;
  # done, but holding background shells, so Claude Code says "shell" (S13): the Session-tab waiter
  # alone (listen), or the waiter and a shell still at work (shelled)
  listen|shelled)
    printf '{"sessionId":"%s","status":"shell","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec"
    t="\$HOME/.claude/projects/x/\$sid.jsonl"
    echo '{"type":"assistant","message":{"content":[{"type":"tool_use","id":"toolu_w","name":"Bash","input":{"command":"sessionpipe wait --session claude-code:'"\$sid"'","run_in_background":true}}]}}' > "\$t"
    echo '{"type":"user","toolUseResult":{"backgroundTaskId":"bw"},"message":{"content":[{"type":"tool_result","tool_use_id":"toolu_w"}]}}' >> "\$t"
    [ "\$STUB_RUN" = shelled ] && echo '{"type":"assistant","message":{"content":[{"type":"tool_use","id":"toolu_s","name":"Bash","input":{"command":"sleep 600","run_in_background":true}}]}}' >> "\$t"
    echo '{"type":"assistant","message":{"content":[{"type":"text","text":"done"}]}}' >> "\$t";;
  # a probe's reply that is Claude Code's own stand-in (S6): a rejected login, a rate limit, an unflagged <synthetic>,
  # a sign-out whose error kind reached the API (the watcher's login road reads it as signed out all the same)
  # an unflagged <synthetic> usage-limit stop (the shape the limit road's cases use): the API was reached
  autherr|ratelim|synth|oauthx|limsyn)
    printf '{"sessionId":"%s","status":"idle","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec"
    case "\$STUB_RUN" in
      autherr) e='"isApiErrorMessage":true,"error":"authentication_failed",'; x='Not logged in · Please run /login';;
      ratelim) e='"isApiErrorMessage":true,"error":"rate_limit",'; x='API Error: Rate limit reached';;
      synth)   e=''; x='Please run /login';;
      oauthx)  e='"isApiErrorMessage":true,"error":"invalid_request",'; x='OAuth token has expired';;
      limsyn)  e=''; x="You've hit your 5-hour limit · resets 9am (UTC)";;
    esac
    echo '{"type":"assistant",'"\$e"'"message":{"model":"<synthetic>","content":[{"type":"text","text":"'"\$x"'"}]}}' > "\$HOME/.claude/projects/x/\$sid.jsonl";;
  # a continued session (--start --resume; lookout-realtime S6): its transcript holds an earlier turn, its registry
  # says idle; continued takes no turn of its own (stuck before it), continued-turn takes one at its start
  continued|continued-turn)
    printf '{"sessionId":"%s","status":"idle","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec"
    t="\$HOME/.claude/projects/x/\$sid.jsonl"
    echo '{"type":"user","message":{"content":"before"},"timestamp":"2026-10-01T00:00:00Z"}' > "\$t"
    echo '{"type":"assistant","message":{"content":[{"type":"text","text":"done before"}]},"timestamp":"2026-10-01T00:00:05Z"}' >> "\$t"
    if [ "\$STUB_RUN" = continued-turn ]; then
      now=\$(date -u +%Y-%m-%dT%H:%M:%SZ)
      echo '{"type":"user","message":{"content":"go"},"timestamp":"'"\$now"'"}' >> "\$t"
      echo '{"type":"assistant","message":{"content":[{"type":"text","text":"ok"}]},"timestamp":"'"\$now"'"}' >> "\$t"
    fi;;
  # a login whose sessions/ is its own dir, not a link to ~/.claude's (an Orca profile; S13)
  profile) rec="\$CLAUDE_CONFIG_DIR/sessions/\$\$.json"; mkdir -p "\$CLAUDE_CONFIG_DIR/sessions"
           printf '{"sessionId":"%s","status":"idle","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec"
           echo '{"type":"assistant","message":{"content":[{"type":"text","text":"ok"}]}}' > "\$HOME/.claude/projects/x/\$sid.jsonl";;
esac
while [ -d "$T" ] && [ \$SECONDS -lt 900 ]; do sleep 0.2; done   # ends with its suite's \$T, or at 15 min: an endless loop outlived every killed suite run (99 on one Mac, 2026-11-05)
EOF
SEED_LONG="$HOME/Library/Caches/run-seed"
cat > "$T/screen" <<EOF
#!/bin/bash
echo "screen \$*" >> "$T/screen.calls"
echo "screen \$*" >> "$T/order"
case "\$1" in
  -U) [ "\$2" = -dmS ] || exit 1; name=\$3; shift 3
      printf '%s\t%s\n' "\$name" "\${2:-}" >> "$T/screen.map"
      if [ -n "\${STUB_NOSTART:-}" ]; then
        [ "\$STUB_NOSTART" != ended ] || exit 0   # the runner stopped at once and its screen closed with it
        printf '\t7777.%s\t(Detached)\n' "\$name" >> "$T/screen.ls"
        exit 0
      fi
      "\$@" >/dev/null 2>&1 & exit 0;;
  -ls) cat "$T/screen.ls" 2>/dev/null; exit 1;;
  -wipe) [ -f "$T/screen.ls" ] && sed -i.bak '/Dead/d' "$T/screen.ls" && rm -f "$T/screen.ls.bak"; exit 0;;
  -S) case "\$*" in *hardcopy*) for a; do f=\$a; done
                    # blind: a plain hardcopy writes an empty file, only -h returns the screen (the build Mac, 2026-10-26);
                    # gone: the first call reads the window, every later one finds no such screen and writes nothing
                    case "\${STUB_SCREEN:-}" in
                      blind) case " \$* " in *" -h "*) echo "Do you trust the files in this folder?" > "\$f";; *) : > "\$f";; esac;;
                      gone) n=\$(cat "$T/hc.n" 2>/dev/null || echo 0); echo \$((n + 1)) > "$T/hc.n"
                            if [ "\$n" = 0 ]; then echo "Choose the text style that looks best" > "\$f"; else echo "No screen session found." >&2; exit 1; fi;;
                      *) echo "Do you trust the files in this folder?" > "\$f";;
                    esac;;
                    *quit*) tgt="\${2#*.}"
                            if [ -f "$T/screen.ls" ]; then
                              awk -v t="\$2" '\$1 != t' "$T/screen.ls" > "$T/screen.ls.tmp" && mv "$T/screen.ls.tmp" "$T/screen.ls"
                            fi
                            rpath=\$(awk -F '\t' -v k="\$tgt" '\$1 == k { r = \$2 } END { print r }' "$T/screen.map" 2>/dev/null)
                            [ -n "\$rpath" ] || rpath="$SEED_LONG/\$tgt.sh"
                            pkill -TERM -f "\$rpath" 2>/dev/null  # cq: pkill-f a stub ends its own run script by name
                            # the window's own SELF_CLOSE, once its screen is gone
                            [ -n "\${STUB_SELFCLOSE:-}" ] && python3 "$T/rmwin" "$T/windows.json" "\$STUB_SELFCLOSE"
                            exit 0;; esac;;   # as real screen does for a quit it took
esac
EOF
cat > "$T/open" <<EOF
#!/bin/sh
echo "open \$*" >> "$T/open.calls"
# Terminal's own title: the user name first (review of 2026-10-05: a '^run · ' match never matched)
printf '[{"id": 41, "app": "Terminal", "title": "sam — run · demo · repo — screen -x run-repo-demo — 80×24", "space": 5}]' > "$T/windows.json"
EOF
printf '[{"index": 1, "type": "float"}, {"index": 5, "type": "bsp"}]' > "$T/spaces.json"
cat > "$T/rmwin" <<'EOF'
#!/usr/bin/env python3
import json, sys
p, wid = sys.argv[1], int(sys.argv[2])
try:
    ws = json.load(open(p))
except Exception:
    ws = []
json.dump([w for w in ws if w.get("id") != wid], open(p, "w"))
EOF
cat > "$T/yabai" <<EOF
#!/bin/sh
echo "\$*" >> "$T/yabai.calls"
echo "yabai \$*" >> "$T/order"
[ -n "\${YABAI_OFF:-}" ] && [ "\$2" != query ] && { echo "yabai-msg: failed to connect to socket.." >&2; exit 1; }
case "\$2 \$4" in "window --close") [ -n "\${YABAI_STUCK:-}" ] || python3 "$T/rmwin" "$T/windows.json" "\$3";; esac
# STUB_RETITLE=<id>:<pid>: once claude <pid> got SIGTERM, window <id> shows its shell, as a real one does
if [ -n "\${STUB_RETITLE:-}" ] && grep -q "claude TERM \${STUB_RETITLE#*:}" "$T/order" 2>/dev/null; then
  python3 "$T/retitle" "$T/windows.json" "\${STUB_RETITLE%%:*}"
fi
case "\$2 \$3" in "query --windows") cat "$T/windows.json" 2>/dev/null || echo '[]';; "query --spaces") cat "$T/spaces.json";; esac
EOF
cat > "$T/retitle" <<'EOF'
#!/usr/bin/env python3
import json, sys
p, wid = sys.argv[1], int(sys.argv[2])
ws = json.load(open(p))
for w in ws:
    if w.get("id") == wid and " — claude" in w.get("title", ""):
        # what a pickup window read once its claude exited, in the first live tidy (2026-10-08):
        # Claude Code's "✳ <name>" title goes with it
        w["title"] = w["title"].split(" — ")[0] + " — 120×30"
json.dump(ws, open(p, "w"))
EOF
chmod +x "$T/claude" "$T/screen" "$T/open" "$T/yabai" "$T/rmwin"
# DISPATCH_IDLE: the default is the prompt cache's hour since 2026-10-06 (D1), and the stub records
# below are idle 700 s — the cases here keep the old 10 min so they still end their run; the default
# itself and the hour's effect are their own cases ("the warm hour", "sweep" below)
export DISPATCH_SCREEN="$T/screen" DISPATCH_OPEN="$T/open" DISPATCH_YABAI="$T/yabai" DISPATCH_POLL=0.2 DISPATCH_START_WAIT=2 DISPATCH_IDLE=600 DISPATCH_CLOSE_WAIT=0.2
RUNS="$HOME/Library/Logs/claude-weekly/run-seed-runs"
latest() { ls -t "$RUNS"/*.json | head -1; }
field() { python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get(sys.argv[2], ""))' "$(latest)" "$1"; }
# A background run's claude stub is ready a moment after the run starts, and under load that moment
# is not 3 s (2026-10-10: the pid was missing, kill missed, `wait` hung for 2 h). Wait for the
# readiness itself — this run's stub alive with its session record written — on a clock deadline,
# and on a miss reap the run so no `wait` can block. A fixed sleep stays only where it is the test's
# own subject (the watcher's start window), never as a readiness guess.
# Fixture startup and cleanup include dispatch preflight on a loaded runner.
await_stub() {  # await_stub <status>: prints the latest run's claude pid once alive with its record; 1 after 120 s
  local p sid end=$((SECONDS + 120))
  while [ "$SECONDS" -lt "$end" ]; do
    p=$(field pid 2>/dev/null); sid=$(field session 2>/dev/null)
    # the record names this run's session: a reused pid from an older record never matches
    [ -n "$p" ] && [ -n "$sid" ] && kill -0 "$p" 2>/dev/null \
      && grep -q "\"sessionId\":\"$sid\",\"status\":\"$1\"" "$HOME/.claude/sessions/$p.json" 2>/dev/null \
      && { echo "$p"; return 0; }
    sleep 0.2
  done
  return 1
}
reap_run() {    # reap_run <dispatch pid> [claude pid]: end a background run, its watcher and its stub
  local rs=$1 cp=${2:-}
  [ -n "$cp" ] && kill -TERM "$cp" 2>/dev/null
  # the stub (screen started it, not the run), the runner script and the watcher all name this
  # test's temp dir in their argv; nothing outside it does
  pkill -TERM -f "$T/" 2>/dev/null  # cq: pkill-f this case's own temp dir, the trap's advice
  pkill -TERM -P "$rs" 2>/dev/null
  kill -TERM "$rs" 2>/dev/null; sleep 1; kill -KILL "$rs" 2>/dev/null
  return 0
}
# dead_ <pid>: back once the process is gone, or after 2.5 s — the poll that replaced a flat
# `sleep 0.5` before each "its claude ended" check: a TERM'd stub leaves within a tenth or two of a
# second, and on a loaded Mac 0.5 s was a guess either way. The check after it still decides.
dead_() { local i; for i in $(seq 1 25); do kill -0 "$1" 2>/dev/null || return 0; sleep 0.1; done; return 1; }
wait_run() {    # wait_run <dispatch pid> [claude pid] [secs]: wait for the run to end, else reap it (and FAIL)
  local rs=$1 end=$((SECONDS + ${3:-120}))
  while [ "$SECONDS" -lt "$end" ]; do kill -0 "$rs" 2>/dev/null || { wait "$rs"; return 0; }; sleep 0.2; done
  reap_run "$rs" "${2:-}"; wait "$rs" 2>/dev/null; check "hung" "ended" "  the run ended within ${3:-120} s"
}
if part_on 2; then
: > "$T/claude.calls"; : > "$T/env.calls"
# an OAuth start (no CLAUDE_CODE_OAUTH_TOKEN); a caller's token, which a setup-token login is, is the token block's case below
STUB_RUN=work STUB_LOCK=1 DISPATCH_HOST=laptop CLAUDE_CODE_CHILD_SESSION=1 CLAUDE_CONFIG_DIR="$HOME/.claude-pro" \
  YABAI_OFF=1 DISPATCH_LOG="$HOME/rc.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --note "build only"
SID=$(field session)
check "$(rcpt "$HOME/rc.log" 3) $(rcptf "$HOME/rc.log" session)" "attempt confirmed ended:ended 1 $SID" "a visible run's receipts, confirmed by its watcher (S18)"
# B2 on run_rc's own record call: the chain fields. The types here prove less than they say: watch()
# has already rewritten the record through typed(); the headless case above is what guards record()
check "$(python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
print(d.get("mode"), d.get("brief"), " ".join("%s:%s" % (k, type(d.get(k)).__name__) for k in ("depth", "pid", "started", "watcher", "screen_pid")))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" \
  "rc docs/handoff/2026-10-02-demo.md depth:int pid:int started:int watcher:int screen_pid:int" "  the rc record carries the chain fields, numbers typed by the time anyone reads it (B2)"
has "$T/claude.calls" "claude You are an unattended session" "interactive, the prompt first (the tool lists take every word after them)"
grep -q -- " -p " "$T/claude.calls"; check "$?" "1" "  no -p"
hasnt "$T/claude.calls" "--remote-control" "no Remote Control (the owner, 2026-12-05: never connected that way)"
has "$T/claude.calls" '--settings {"remoteControlAtStartup":false,"permissions":{"denyInsteadOfPrompting":true}} ' "  its --settings turns Remote Control off and sets permissions.denyInsteadOfPrompting"
check "$(grep -o -- '--settings' "$T/claude.calls" | wc -l | tr -d ' ')" "1" "  merged into one --settings flag, never a second"
has "$T/claude.calls" "-n build-demo " "the session named <verb>-<topic> (the owner, 2026-11-01), never run-<topic>: a brief with no tier builds"
has "$HOME/rc.log" ", name \"build-demo\"; state " "  and its log line names the session"
has "$T/claude.calls" "--session-id $SID" "the session id is dispatch's, recorded in the run's state"
has "$T/claude.calls" "--model opus --effort high --permission-mode auto" "same tier and mode"
has "$T/claude.calls" "Bash(*bin/pr merge*)" "same disallowed tools"
has "$T/claude.calls" "$T/repo/.claude/worktrees/demo" "  in the branch's worktree"
has "$T/screen.calls" "screen -U -dmS run-repo-demo /bin/bash" "started in a detached screen named run-<repo>-<topic>"
has "$HOME/Library/Caches/run-seed/run-repo-demo.sh" "run-repo-demo.$SID.pid" "  its pid file is the run's own (repo, topic, session)"
field proc_start | grep -qE '^[A-Z][a-z]{2} [A-Z][a-z]{2} +[0-9]+ [0-9:]{8} [0-9]{4}$'; check "$?" "0" "  the start time of its claude recorded (proc_start, ps lstart)"
grep -q "^CLAUDE_UNATTENDED=dispatch$" "$T/env.calls"; check "$?" "0" "CLAUDE_UNATTENDED reaches the session"
grep -q "^CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1$" "$T/env.calls"; check "$?" "0" "  the background switch too: foreground is the default in both modes (the owner, 2026-10-05)"
has "$HOME/rc.log" "== background deny (default for rc)" "  and the log says so"
grep -q "^BASH_DEFAULT_TIMEOUT_MS=1800000$" "$T/env.calls"; check "$?" "0" "  the 30-minute Bash default, which the prompt states"
grep -q "^DISPATCH_BRIEF=$BLOB$" "$T/env.calls"; check "$?" "0" "  so do DISPATCH_BRIEF…"
grep -q "^DISPATCH_DEPTH=1$" "$T/env.calls"; check "$?" "0" "  …and DISPATCH_DEPTH"
grep -q "^CLAUDE_CODE_CHILD_SESSION=" "$T/env.calls"; check "$?" "1" "  a calling session's CLAUDE_CODE_* does not (it turns transcripts off)"
grep -q "^CLAUDE_CONFIG_DIR=$HOME/.claude-pro$" "$T/env.calls"; check "$?" "0" "  but CLAUDE_CONFIG_DIR does: it names the account"
grep -q "^DISPATCH_LABEL=" "$T/env.calls"; check "$?" "1" "  nor the plist's"
has "$T/open.calls" "-a Terminal $HOME/Library/Caches/run-seed/run-repo-demo.command" "a Terminal window opened (laptop)"
has "$HOME/Library/Caches/run-seed/run-repo-demo.command" "run · demo · repo" "  titled run · <topic> · <repo>: the whole topic, which dispatch-rc matches (never the fitted name)"
grep -qE -- "-x [0-9]+\.run-repo-demo$" "$HOME/Library/Caches/run-seed/run-repo-demo.command"; check "$?" "0" "  attached to the run's screen, by <pid>.<name>"
check "$(wc -l < "$T/open.calls" | tr -d ' ')" "1" "  one open: no bare open -a Terminal first (it switched nothing from launchd, D2)"
has "$T/open.calls" "open -g -a Terminal" "  in the background: Terminal never activated, no desktop switch (the owner, 2026-10-07)"
has "$HOME/Library/Caches/run-seed/run-repo-demo.command" "every window whose visible is true and tty of selected tab" "  the window closes itself when its screen session ends"
CMDF="$HOME/Library/Caches/run-seed/run-repo-demo.command"
check "$([ "$(grep -n "every window whose visible" "$CMDF" | cut -d: -f1)" -lt "$(grep -n '^exec ' "$CMDF" | cut -d: -f1)" ] && tail -1 "$CMDF" | cut -c1-5)" "exec " \
  "    the closer starts first, then screen -x is exec'd: the tab holds only screen, which Terminal closes without a sheet (review 2026-10-08)"
bash -n "$CMDF"; check "$?" "0" "    the .command parses"
python3 -c 'import sys, re; src = open(sys.argv[1]).read(); code = re.search(r"python3 -c (\x27)(.*?)\1", src, re.S).group(2); compile(code, "closer", "exec")' "$CMDF"; check "$?" "0" "    and so does its closer"
has "$CMDF" "and name contains" "    the closer matches the title too, never a tty alone (Terminal reuses ttys)"
has "$HOME/rc.log" "tiled on space 5" "  found on the tiled desktop"
has "$T/yabai.calls" "-m space 5 --balance" "  the tiles evened out"
has "$HOME/rc.log" "yabai space 5: yabai-msg: failed to connect" "  yabai's stderr in the log"
check "$([ "$(grep -c 'failed to connect' "$HOME/rc.log")" -le 2 ] && echo few || echo many)" "few" "  once per process (window, watcher), not per call"
has "$HOME/rc.log" "ended session $SID (idle 11 min)" "idle 10 min after busy: ended, session id logged"
has "$T/claude.calls" "TERM" "  the claude process got SIGTERM"
grep -qE -- "-S [0-9]+\.run-repo-demo -X quit" "$T/screen.calls"; check "$?" "0" "  the screen quit, by <pid>.<name> (a later run's screen has the same name)"
check "$([ -f "$(git -C "$T/repo/.claude/worktrees/demo" rev-parse --absolute-git-dir)/claude/owner.json" ] && echo kept || echo gone)" "gone" "  the run's worktree lock freed"
has "$T/yabai.calls" "-m window 41 --close" "  the window closed"
wclose=$(grep -n -- "--close" "$T/order" | head -1 | cut -d: -f1)
squit=$(grep -n -- "-X quit" "$T/order" | head -1 | cut -d: -f1)
check "$([ -n "$wclose" ] && [ -n "$squit" ] && [ "$wclose" -lt "$squit" ] && echo before || echo after)" "before" \
  "  and before the screen quit: once the shell has exited Terminal keeps the window and the close fails (window 16350, 2026-10-05)"
has "$HOME/rc.log" "would not close" "  a close yabai refuses says a sheet is holding it, and which window"
check "$(field end_reason)" "idle 11 min" "  the end in the run's state"
check "$(field process_exit)" "{'status': 0, 'source': 'runner'}" "  an idle end retains the runner exit too"
"$B/dispatch" --status > "$T/out"
has "$T/out" "vscode://anthropic.claude-code/open?session=$SID" "--status: the VS Code link"
has "$T/out" "ended" "  ended"
has "$T/out" "background deny" "  and which background setting it ran with"
has "$T/out" "last activity" "  last activity"

echo "a brief with an Issue: line names its run fix-<topic> (the issue loop's S6; the core's SESSION_VERBS)"
DWF="$T/repo/.claude/worktrees/demo"
printf 'Issue: owner/logbook#12\n' >> "$DWF/docs/handoff/2026-10-02-demo.md"
git -C "$DWF" commit -qam "brief: an Issue line" && git -C "$DWF" push -q origin "$BR"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
: > "$T/claude.calls"
STUB_RUN=work STUB_LOCK=1 DISPATCH_HOST=laptop YABAI_OFF=1 DISPATCH_LOG="$T/rc-fix.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" > /dev/null 2>&1
has "$T/claude.calls" "-n fix-demo " "  the session is named fix-demo, never build-demo"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("why", {}).get("kind"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "issue" \
  "  the rc road's record states the reason too"
printf '\n## Build fix round 2026-12-25\n\nFix it.\n' >> "$DWF/docs/handoff/2026-10-02-demo.md"; git -C "$DWF" commit -qam "Docs: build fix round 1"
FB=$(git -C "$DWF" rev-parse HEAD:docs/handoff/2026-10-02-demo.md)
printf '\n## D-list\n\n- **D1 — Cap park: demo**\n  ➤ Answer: A\n' >> "$DWF/docs/handoff/2026-10-02-demo.md"; git -C "$DWF" commit -qam "an answer"
git -C "$DWF" push -q origin "$BR"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
DISPATCH_LOG="$T/fixlink.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
FL=$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)
# the same start with its links unread: a git first on PATH that prints no blob by its id
mkdir -p "$T/noblob"; printf '#!/bin/sh\ncase "$*" in *"cat-file blob"*) exit 1;; esac\nexec "%s" "$@"\n' "$(command -v git)" > "$T/noblob/git"; chmod +x "$T/noblob/git"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
PATH="$T/noblob:$PATH" DISPATCH_LOG="$T/fixlink2.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(python3 -c '
import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
own = {"session", "log", "label", "pid", "runner_pid", "started", "ended", "put_at", "proc_start", "runner_start",
       "watcher", "watcher_start", "attempt"}   # each run has its own; `attempt` counts the second start of one brief
print(a["session"] != b["session"], sorted(k for k in set(a) | set(b) if k not in own and a.get(k) != b.get(k)))' \
  "$FL" "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "True ['fix_blob', 'fix_kind']" \
  "a start with its links and one without differ in the links alone (work-sizing S10)"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("fix_kind"), d.get("fix_blob"), d.get("fix_round"))' "$FL")" "build $FB None" \
  "a build's fix round: its record names the round's kind and the brief as the park wrote it, past the owner's answer (work-sizing S10)"
git -C "$DWF" reset -q --hard HEAD~3 && git -C "$DWF" push -q -f origin "$BR" && git -C "$T/repo" fetch -q origin "+$BR:refs/remotes/origin/$BR"   # the later cases read the tip as it was

: > "$T/open.calls"; : > "$T/claude.calls"
LOCK="$(git -C "$T/repo/.claude/worktrees/demo" rev-parse --absolute-git-dir)/claude/owner.json"
printf '{"session": "someone-else"}' > "$LOCK"
STUB_RUN=busy DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/busy.log" "$B/dispatch" $BR --repo "$T/repo" &
RS=$!
CP=$(await_stub busy); check "$?" "0" "the busy run's claude started"
sleep 3   # the subject: past DISPATCH_START_WAIT (2 s) and its polls, the watcher must still leave it alone
kill -0 "$CP" 2>/dev/null; check "$?" "0" "a busy session is never ended, however old its status"
"$B/dispatch" --status > "$T/out"
has "$T/out" "running (busy)" "  --status: running"
has "$T/out" "attach: SCREENDIR=" "  with the attach line"
check "$(wc -c < "$T/open.calls" | tr -d ' ')" "0" "the build Mac: no window"
[ -n "$CP" ] && kill -TERM "$CP" 2>/dev/null
wait_run "$RS" "$CP"
check "$(field end_reason)" "claude exited by itself" "a session that exits is recorded as such"
check "$(field process_exit)" "{'status': 0, 'source': 'runner'}" "  its foreground runner kept the actual shell exit status"
check "$([ -f "$LOCK" ] && echo kept || echo gone)" "kept" "  another session's worktree lock is left alone"
rm -f "$LOCK"

# SIGKILL is safe for a stand-in on macOS (no crash dialog), and its shell wait status stays raw.
STUB_RUN=busy DISPATCH_HOST=buildbox DISPATCH_LOG="$T/killed.log" "$B/dispatch" $BR --repo "$T/repo" > "$T/killed.out" 2>&1 &
RS=$!; CP=$(await_stub busy)
check "$?" "0" "a signal-exit fixture starts"
[ -n "$CP" ] && kill -KILL "$CP" 2>/dev/null
wait_run "$RS" "$CP"
check "$(field process_exit)" "{'status': 137, 'source': 'runner'}" "  the observed 137 is kept, with no inferred signal"
check "$(field end_reason)" "claude exited by itself" "  exit evidence leaves the reason's protocol intact"
bash "$B/../tests/test_dispatch_exit.sh"
check "$?" "0" "  a headless publisher waits for requested-end cleanup before saving its observed status"
cat > "$T/process-exit.py" <<'PY'
import importlib.machinery, os, shlex, subprocess, sys, threading, time
from pathlib import Path
from unittest.mock import patch
d = importlib.machinery.SourceFileLoader("rc_process_exit", sys.argv[1]).load_module()
path = os.path.join(sys.argv[2], "process-exit.status")
assert d.process_exit({}) is None
assert d.process_exit({"exit_file": path}) is None  # a missing runner supplied no evidence
for value in (None, 1, [], "\0"):
    assert d.process_exit({"exit_file": value}) is None, value
for value in (b"", b"unfinished", b"-9", b"256", b"0\n23", b"9" * 100, b"\xff\n", b"0" + b" " * 64 + b"23"):
    open(path, "wb").write(value)
    assert d.process_exit({"exit_file": path}) is None, value
for value in (0, 23, 137, 255):
    open(path, "w").write(str(value) + "\n")
    assert d.process_exit({"exit_file": path}) == {"status": value, "source": "runner"}
os.unlink(path)
def delayed():
    time.sleep(0.1)
    with open(path + ".tmp", "w") as f:
        f.write("23\n")
    os.replace(path + ".tmp", path)
writer = threading.Thread(target=delayed)
writer.start()
try:
    assert d.process_exit({"exit_file": path}) == {"status": 23, "source": "runner"}
finally:
    writer.join()
# A request arriving after the last watcher poll still owns the end reason under the record lock.
record = os.path.join(sys.argv[2], "process-exit-record.json")
st = {"session": "quit-finish", "last_status": "busy"}
d.save(record, dict(st, ending="ended by dispatch --end (was busy)"))
with patch.object(d, "free_lock"), patch.object(d, "ask_guard", return_value=None), patch.object(d, "say"):
    assert d._finish_once(record, st, "claude exited by itself", None)
got = d.load(record)
assert got["end_reason"] == got["ending"] == "ended by dispatch --end (was busy)"
assert "process_exit" not in got
# Run the generated foreground wrapper with harmless commands. BASH_ENV is read once,
# and even a startup hook enabling errexit cannot discard the child's nonzero status.
statusfile = Path(sys.argv[4])
assert str(statusfile).endswith(".exit")
pidfile = Path(str(statusfile)[:-5])
assert os.path.commonpath((str(pidfile), sys.argv[2])) == sys.argv[2]
stub = Path(sys.argv[2]) / "claude"
before_stub = stub.read_bytes()
before_runner = Path(sys.argv[3]).read_bytes()
counter = Path(sys.argv[2]) / "startup-count"
hook = Path(sys.argv[2]) / "startup-env"
hook.write_text("printf '%s\\n' read >> " + shlex.quote(str(counter)) + "\nset -e\n")
env = dict(os.environ, BASH_ENV=str(hook))
for key in ("POSIXLY_CORRECT", "SHELLOPTS"):
    env.pop(key, None)
try:
    for status in (0, 1):
        stub.write_text("#!/bin/sh\nexit %d\n" % status)
        counter.unlink(missing_ok=True)
        result = subprocess.run(["/bin/bash", sys.argv[3]], env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=20)
        assert result.returncode == status, result.stderr
        assert counter.read_text().splitlines() == ["read"]
        assert statusfile.read_text() == str(status) + "\n"
    # a later run of the topic writing the script in place while claude runs: none of its text is run by this bash
    marker = Path(sys.argv[2]) / "runner-overwritten"
    stub.write_text("#!/bin/sh\nyes %s | head -n 4000 > %s\nexit 7\n" % (
        shlex.quote(": > " + shlex.quote(str(marker))), shlex.quote(sys.argv[3])))
    result = subprocess.run(["/bin/bash", sys.argv[3]], env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 7 and statusfile.read_text() == "7\n", result.stderr
    assert not marker.exists()
finally:
    Path(sys.argv[3]).write_bytes(before_runner)
    stub.write_bytes(before_stub)
    for evidence in (pidfile, statusfile, Path(str(statusfile) + ".tmp")):
        evidence.unlink(missing_ok=True)
print("process exit evidence passed")
PY
check "$(python3 "$T/process-exit.py" "$B/dispatch-rc" "$T" "$(field runner)" "$(field exit_file)" 2>&1 | tail -1)" "process exit evidence passed" \
  "exit evidence: exact statuses, delayed publication, malformed evidence, startup hooks, and a requested-end race"

printf '\t4242.run-repo-demo\t(Detached)\n' > "$T/screen.ls"
DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/twice.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/twice.log" "FAILED: a run of demo in repo is still going" "a second run of a live topic is refused"
check "$([ -d "$HOME/Library/Caches/run-seed/start.lock" ] && echo held || echo free)" "free" "  and the start lock is released"
printf '\t4242.run-repo-demo\t(Dead ???)\n' > "$T/screen.ls"
mkdir -p "$HOME/Library/Caches/run-seed/start.lock"; touch -t 202001010000 "$HOME/Library/Caches/run-seed/start.lock"
STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/dead.log" "$B/dispatch" $BR --repo "$T/repo"
has "$T/screen.calls" "screen -wipe" "a dead socket is wiped first"
has "$HOME/dead.log" "ended session" "  and never blocks a new run; a start lock left by a crash is taken over"
# a dead pid: a `sleep &` killed at once can take the SIGTERM before it execs, still holding this
# shell's EXIT trap, and run it — rm -rf "$T" (seen 2026-10-05)
HOLD=$(sh -c 'echo $$')
mkdir -p "$HOME/Library/Caches/run-seed/start.lock"; echo $HOLD > "$HOME/Library/Caches/run-seed/start.lock/pid"
STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/dead2.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/dead2.log" "ended session" "a start lock whose holder is dead is taken over at once"
: > "$T/env.calls"
STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/allow-rc.log" "$B/dispatch" $BR --repo "$T/repo" --background allow
grep -q "^CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=" "$T/env.calls"; check "$?" "1" "--background allow lifts the switch on a visible run"
has "$HOME/allow-rc.log" "== background allow (--background)" "  and the log says so"
check "$(field background)" "allow" "  and the run's record"
: > "$T/screen.calls"
STUB_NOSTART=1 DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/nostart.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/nostart.log" "started no claude" "a screen that starts no claude: FAILED…"
has "$HOME/nostart.log" "; its screen quit" "  and says that screen quit"
check "$(rcpt "$HOME/nostart.log" 2)" "attempt failed:detach:screen 1" "  its receipts: a detach that failed, once, never confirmed (S18)"
has "$T/screen.calls" "-S 7777.run-repo-demo -X quit" "  …and that screen is quit by exact pid.target, not left behind"
hasnt "$T/screen.calls" "-S run-repo-demo -X quit" "  …never by bare -S (which can match a prefix sibling)"
STUB_NOSTART=ended DISPATCH_HOST=buildbox DISPATCH_LOG="$T/nostart2.log" "$B/dispatch" $BR --repo "$T/repo"
has "$T/nostart2.log" "started no claude" "a screen that ended before any claude: FAILED…"
has "$T/nostart2.log" "; its screen had already ended" "  and says so"
hasnt "$T/nostart2.log" "may still be up" "  never that it may still be up"
check "$([ -d "$HOME/Library/Caches/run-seed/start.lock" ] && echo held || echo free)" "free" "  the start lock released"
rm -f "$T/screen.ls"

: > "$T/claude.calls"
STUB_RUN=silent DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/silent.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/silent.log" "FAILED: never busy" "never busy within the start wait: ended and said so"
has "$HOME/silent.log" "Do you trust the files" "  with what its screen showed"
has "$HOME/silent.log" "never started interactively — retrying once, visible again" "  then retried once, visible (never headless, 2026-10-13)"
check "$(rcpt "$HOME/silent.log" 4)" "attempt failed:unstart:never-started attempt failed:unstart:never-started 2" "  two tries by the receipts, neither confirmed (S18)"
has "$HOME/silent.log" "FAILED: never started interactively, twice" "  then FAILED"
check "$(grep -c -- ' -p ' "$T/claude.calls")" "0" "  never as claude -p"

# the screen read (orca-launcher S7): a never-started run's last screen reaches its log, three ways
: > "$T/claude.calls"
STUB_SCREEN=blind STUB_RUN=silent DISPATCH_HOST=buildbox DISPATCH_LOG="$T/blind.log" "$B/dispatch" $BR --repo "$T/repo"
has "$T/blind.log" "Do you trust the files" "a plain hardcopy that writes an empty file: the -h read still shows the screen"
grep -q "no screen contents" "$T/blind.log"; check "$?" "1" "  never the blind line"
has "$T/screen.calls" "hardcopy -h " "  asked with -h first"
rm -f "$T/hc.n"
DISPATCH_SNAP_EVERY=0.5 STUB_SCREEN=gone STUB_RUN=silent DISPATCH_HOST=buildbox DISPATCH_LOG="$T/gone.log" "$B/dispatch" $BR --repo "$T/repo"
has "$T/gone.log" "no screen now — screen exited 1: No screen session found.; its last screen" "a window that closed before the end: the last screen it showed, and why the read failed"
has "$T/gone.log" "Choose the text style that looks best" "  the screen the rolling snapshot kept"
has "$T/gone.log" "(no screen contents: screen exited 1: No screen session found.)" "  and a run that never showed one says why, not a bare blank"

: > "$T/claude.calls"
STUB_RUN=hooked DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/hooked.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/hooked.log" "FAILED: never busy" "busy with no prompt in its transcript (stuck in its hooks): never started, not a live run"
has "$HOME/hooked.log" "processes under claude:" "  the log lists the processes under claude…"
has "$HOME/hooked.log" " stuck-hook" "  …the stuck hook among them, by base name only (no paths or flags in a log a PR comment may quote)"
grep -q "$T/stuck-hook" "$HOME/hooked.log"; check "$?" "1" "  …and never its full path"
has "$HOME/hooked.log" "FAILED: never started interactively, twice" "  retried once, then FAILED — the run cap freed in minutes, not DISPATCH_MAX_H"
check "$(field end_reason)" "never started" "  its record ended as never started: the slot is free"
pkill -f "$T/stuck-hook" 2>/dev/null  # cq: pkill-f this case's own temp dir, the trap's advice

STUB_RUN=busy DISPATCH_MAX_H=0.001 DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/maxh.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/maxh.log" "still not idle after 0.0 h (DISPATCH_MAX_H)" "a session never idle is ended at DISPATCH_MAX_H"
check "$(field end_reason)" "max lifetime 0.0 h" "  recorded"
grep -q "spared while its check runs" "$HOME/maxh.log"; check "$?" "1" "  not spared by its own claude, whose prompt names bin/check and the worktree"

# the cap spares a run whose own check still runs, up to DISPATCH_CHECK_GRACE_H, and records what it cut
# (yard-followups, 2026-11-02: send-road-start was ended with its check waiting on a slot)
mkdir -p "$T/ckbin/bin"; printf '#!/bin/sh\nsleep 30\n' > "$T/ckbin/bin/check"; chmod +x "$T/ckbin/bin/check"
STUB_RUN=checking DISPATCH_MAX_H=0.0005 DISPATCH_CHECK_GRACE_H=0.005 DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/maxh-ck.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/maxh-ck.log" "past DISPATCH_MAX_H, spared while its check runs" "a run past the cap with its check running is spared"
has "$HOME/maxh-ck.log" "still not idle after 0.0 h (DISPATCH_MAX_H)" "  until the grace runs out, then ended"
has "$HOME/maxh-ck.log" "cut: its check pid $(cat "$T/ck.pid") was running (out $T/ck-out)" "  the log names the check it cut"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cut"]["checks"][0]["out"])' "$(latest)")" "$T/ck-out" "  so does the record's cut"
kill "$(cat "$T/ck.pid")" 2>/dev/null
# a check that exits inside the grace: the session, still busy polling its summary, keeps
# DISPATCH_CHECK_READ_S to read it, and an end after that names the check whose verdict went unread
printf '#!/bin/sh\nsleep 6\n' > "$T/ckbin/bin/check"
STUB_RUN=checking DISPATCH_MAX_H=0.0005 DISPATCH_CHECK_GRACE_H=0.01 DISPATCH_CHECK_READ_S=4 DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/maxh-rd.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/maxh-rd.log" "past DISPATCH_MAX_H, spared while its check runs" "a run whose check ends inside the grace is spared"
has "$HOME/maxh-rd.log" "cut: its check pid $(cat "$T/ck.pid") had ended, its summary unread (out $T/ck-out)" "  kept to read it, then ended naming the check it never read"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cut"]["checks_done"][0]["out"])' "$(latest)")" "$T/ck-out" "  the record's cut says so"
printf '#!/bin/sh\nsleep 30\n' > "$T/ckbin/bin/check"
STUB_RUN=limited DISPATCH_MAX_H=0.0005 DISPATCH_CHECK_GRACE_H=1 DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/maxh-lim.log" "$B/dispatch" $BR --repo "$T/repo"
grep -q "spared while its check runs" "$HOME/maxh-lim.log"; check "$?" "1" "a run whose last turn hit a usage limit is not spared, check or not"
has "$HOME/maxh-lim.log" "its last turn hit a usage limit: You've hit your weekly limit" "  its cut names the limit"
check "$(field end_reason)" "max lifetime 0.0 h" "  and it ends at the cap as before"
kill "$(cat "$T/ck.pid")" 2>/dev/null
grep -qE "push before its end: (pushed|nothing to push: origin has) $BR" "$HOME/maxh.log"; check "$?" "0" "  its branch pushed first, through wharf's checkpoint push, the outcome logged (run-push-midturn)"
# the stand-in is run as dispatch-rc runs the real one, `python3 <hook> push <worktree> …`
# checks the arguments the real verb validates (push <existing dir> [--end] [--session S] [--wait N]) and exits as it
# refuses, 3 — never 1, a crash's (AGENTS.md: a stub that takes any argument hides the tool's refusal)
cat > "$T/ckpt-refused.py" <<'PY'
import os, sys
a = sys.argv[1:]
open(os.environ["CKPT_ARGS"], "w").write(" ".join(a))
v = [x for x in a[2:] if x != "--end"]
if len(a) < 2 or a[0] != "push" or not os.path.isdir(a[1]) or any(x not in ("--session", "--wait") for x in v[0::2]):
    print("usage: checkpoint.py push <worktree> [--end] [--session S] [--wait S]", file=sys.stderr)
    sys.exit(2)
print("push of claude/x failed: ! [rejected] claude/x -> claude/x (non-fast-forward) \u2014 not forced")
sys.exit(3)
PY
CKPT_ARGS="$T/ckpt.args" DISPATCH_CHECKPOINT="$T/ckpt-refused.py" STUB_RUN=busy DISPATCH_MAX_H=0.001 DISPATCH_HOST=buildbox DISPATCH_LOG="$T/maxh3.log" "$B/dispatch" $BR --repo "$T/repo"
has "$T/maxh3.log" "push before its end: push of claude/x failed: ! [rejected]" "  a refused push (a rebased branch) is logged…"
check "$(field end_reason)" "max lifetime 0.0 h" "  …and the end goes on"
has "$T/ckpt.args" "push $T/repo/" "  the verb is checkpoint's push, on the run's worktree"
grep -q -- "--force" "$T/ckpt.args"; check "$?" "1" "  never --force"
grep -q -- " --end" "$T/ckpt.args"; check "$?" "0" "  as the run's end (--end: an unheld ready PR is not pushed)"
# a run `dispatch --end` could not end keeps no `end-held`: its own later Stop would refuse its finished work
GD="$(git -C "$T/repo" rev-parse --absolute-git-dir)"; mkdir -p "$GD/claude"; echo deadbeef > "$GD/claude/end-held"
cat > "$T/drop-held.py" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
sp = spec_from_loader("drc", SourceFileLoader("drc", sys.argv[1])); m = module_from_spec(sp); sp.loader.exec_module(m)
m.drop_end_held({"wt": sys.argv[2]}); m.drop_end_held({"wt": None}); m.drop_end_held({"wt": sys.argv[2] + "/gone"})
PY2
python3 "$T/drop-held.py" "$B/dispatch-rc" "$T/repo"; check "$?" "0" "a run not ended after all: drop_end_held runs, a missing worktree is no error"
[ -e "$GD/claude/end-held" ]; check "$?" "1" "  and its end-held mark is gone (run-push-midturn's third landing review)"
# a vendor build's merge run is no_push (merge-hold-heal's D1 build): no end road pushes what the run concluded itself,
# only its launcher publishes a merge it proved; the checkpoint verb is never called
rm -f "$T/ckpt.args"
cat > "$T/no-push.py" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
sp = spec_from_loader("drc", SourceFileLoader("drc", sys.argv[1])); m = module_from_spec(sp); sp.loader.exec_module(m)
print("pushed-ok", m.push_run({"wt": sys.argv[2], "branch": "claude/merge-x", "session": "s-m", "no_push": 1}))
PY2
CKPT_ARGS="$T/ckpt.args" DISPATCH_CHECKPOINT="$T/ckpt-refused.py" python3 "$T/no-push.py" "$B/dispatch-rc" "$T/repo" > "$T/out" 2>&1
has "$T/out" "pushed-ok True" "a merge run's record (no_push): push_run reads nothing to push as done"
has "$T/out" "not pushing claude/merge-x before its end: a vendor build's merge run" "  and says why"
[ -e "$T/ckpt.args" ]; check "$?" "1" "  the checkpoint's push is never called"

: > "$T/claude.calls"
STUB_HANG=1 DISPATCH_MAX_H=0.0005 DISPATCH_LOG="$HOME/maxh2.log" "$B/dispatch" $BR --repo "$T/repo" --headless
has "$HOME/maxh2.log" "still running after 0.0005 h (DISPATCH_MAX_H)" "  a headless one too"
has "$T/claude.calls" "TERM -p" "  its claude -p got SIGTERM"
check "$(field process_exit)" "{'status': 143, 'source': 'wait'}" "  the headless parent keeps its observed wait status"
grep -qE "push before its end: (pushed|nothing to push: origin has) $BR" "$HOME/maxh2.log"; check "$?" "0" "  its branch pushed before the TERM, the outcome logged"
# the cut's push under way when the session ends by itself (vendor-flakes' review, round 5): the run's end waits for the
# push, the push's children keep TERM at its default (a command trap, never `trap '' TERM`), and the cut sends no
# TERM of its own to a session that has ended (its pid may be another process's by then)
cat > "$T/ckpt-slow.py" <<'PY'
import os, signal, sys, time
f = os.environ["CKPT_ARGS"]
open(f, "w").write("TERM %s" % ("ignored" if signal.getsignal(signal.SIGTERM) == signal.SIG_IGN else "default"))
time.sleep(6)
open(f, "a").write(" done")
print("pushed claude/x")
PY
: > "$T/claude.calls"; rm -f "$T/ckpt-slow.args"
CKPT_ARGS="$T/ckpt-slow.args" DISPATCH_CHECKPOINT="$T/ckpt-slow.py" STUB_HANG=1 STUB_HANG_S=5 DISPATCH_MAX_H=0.0005 \
  DISPATCH_LOG="$T/maxh-mid.log" "$B/dispatch" $BR --repo "$T/repo" --headless
has "$T/maxh-mid.log" "still running after 0.0005 h (DISPATCH_MAX_H)" "a headless session that ends by itself while the cut pushes"
check "$(cat "$T/ckpt-slow.args" 2>/dev/null)" "TERM default done" "  the push ran with TERM at its default and ended before the run did"
hasnt "$T/claude.calls" "TERM -p" "  its claude -p never got the cut's TERM"

# D3-B of docs/finish-stops-2026-11-30.md: a landing (--start --life finish) lives DISPATCH_FINISH_MAX_H, 16 h; any other
# run DISPATCH_MAX_H, 8 h; the record carries the hours both ends read (max_h), and `life` names a landing
echo "a landing's lifetime cap is 16 h, a build's 8 (D3-B)"
"$B/dispatch" $BR --repo "$T/repo" --life finish --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "--life without --start: refused"
has "$T/err" "--life goes with --start" "  saying so"
"$B/dispatch" --start go "$T/repo" "finish · life" --life build --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "--life takes finish alone"
"$B/dispatch" --start go "$T/repo" "finish · life" --life finish --life finish --dry-run > /dev/null 2> "$T/err"; check "$?" "2" "  and once"
: > "$T/claude.calls"
DISPATCH_LOG="$T/life-b.log" "$B/dispatch" $BR --repo "$T/repo" --headless > /dev/null 2>&1
check "$(field max_h)/$(field life)" "8/" "a build's record: 8 h, no life word"
DISPATCH_LOG="$T/life-f.log" "$B/dispatch" --start go "$T/repo" "finish · life" --life finish --headless > /dev/null 2>&1
check "$(field max_h)/$(field life)" "16/finish" "a landing's record: 16 h, life finish"
DISPATCH_LOG="$T/life-s.log" "$B/dispatch" --start go "$T/repo" "work · life" --headless > /dev/null 2>&1
check "$(field max_h)/$(field life)" "8/" "  any other --start (a vendor merge, a resume) keeps a build's 8"
# the finish cap ends a landing, whatever DISPATCH_MAX_H says: an hour here, which this case would never reach
STUB_RUN=busy DISPATCH_MAX_H=1 DISPATCH_FINISH_MAX_H=0.001 DISPATCH_HOST=buildbox DISPATCH_LOG="$T/life-cap.log" \
  "$B/dispatch" --start go "$T/repo" "finish · lifecap" --life finish > /dev/null 2>&1
has "$T/life-cap.log" "still not idle after 0.0 h (DISPATCH_FINISH_MAX_H)" "a landing never idle is ended at DISPATCH_FINISH_MAX_H, by the watcher"
check "$(field end_reason)/$(field max_h)" "max lifetime 0.0 h/0.001" "  recorded as any cap's end (autofinish-run's cut_reason reads its prefix)"
: > "$T/claude.calls"
STUB_HANG=1 DISPATCH_MAX_H=1 DISPATCH_FINISH_MAX_H=0.0005 DISPATCH_LOG="$T/life-cap2.log" \
  "$B/dispatch" --start go "$T/repo" "finish · lifecap2" --life finish --headless > /dev/null 2>&1
has "$T/life-cap2.log" "still running after 0.0005 h (DISPATCH_FINISH_MAX_H)" "  and by the headless watchdog"
has "$T/claude.calls" "TERM -p" "  its claude -p got SIGTERM"
# a build is ended at DISPATCH_MAX_H whatever the finish cap says
STUB_RUN=busy DISPATCH_MAX_H=0.001 DISPATCH_FINISH_MAX_H=1 DISPATCH_HOST=buildbox DISPATCH_LOG="$T/life-cap3.log" "$B/dispatch" $BR --repo "$T/repo"
has "$T/life-cap3.log" "still not idle after 0.0 h (DISPATCH_MAX_H)" "a build is ended at DISPATCH_MAX_H, the finish cap aside"
cat > "$T/maxs.py" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
sp = spec_from_loader("drc", SourceFileLoader("drc", sys.argv[1])); m = module_from_spec(sp); sp.loader.exec_module(m)
print(m.run_max_s({"max_h": "16"}), m.run_max_s({"max_h": 8}), m.run_max_s({}) == m.MAX_S,
      m.run_max_s({"max_h": "nan"}) == m.MAX_S, m.run_max_s({"max_h": "inf"}) == m.MAX_S, m.run_max_s({"max_h": "-1"}) == m.MAX_S,
      m.run_max_s({"max_h": "x"}) == m.MAX_S, m.cap_key({"life": "finish"}), m.cap_key({}))
PY2
check "$(python3 "$T/maxs.py" "$B/dispatch-rc")" "57600.0 28800.0 True True True True True DISPATCH_FINISH_MAX_H DISPATCH_MAX_H" \
  "  the watcher reads a record's max_h; one from before it, or a word that is no finite count of hours, is DISPATCH_MAX_H's"

# nightly-red-1220: one process anywhere whose arguments are not UTF-8 ended the watcher at the cap, its run left going.
# A stand-in ps, as Linux's own prints such a byte as "?" and would pass either way; the check's pid is one no process can
# have, as checks_on skips its own
mkdir -p "$T/oddps" "$T/oddwt"
cat > "$T/oddps/ps" <<'SH'
#!/bin/sh
[ "$1 $2" = "-A -o" ] || { echo "stand-in ps: unexpected arguments: $*" >&2; exit 2; }
case "$3" in
  pid=,command=) printf '4243 python3 odd-\377-arg\n99999999 /bin/sh /x/bin/check %s --out /x/out\n' "$ODD_WT" ;;
  pid=,ppid=,stat=,etime=,command=) printf '4243 4241 S 00:01 python3 odd-\377-arg\n' ;;
  *) echo "stand-in ps: unexpected columns: $3" >&2; exit 2 ;;
esac
SH
chmod +x "$T/oddps/ps"
cat > "$T/oddps.py" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
sp = spec_from_loader("drc", SourceFileLoader("drc", sys.argv[1])); m = module_from_spec(sp); sp.loader.exec_module(m)
print(m.cut_at_cap({"wt": sys.argv[2]}), m.checks_on(sys.argv[2], strict=True)[0]["pid"], len(m.descendants(4241)))
PY2
odd=$(PATH="$T/oddps:$PATH" ODD_WT="$T/oddwt" python3 "$T/oddps.py" "$B/dispatch-rc" "$T/oddwt" 2>&1 | tail -1)
check "$odd" "{'checks': [{'pid': 99999999, 'out': '/x/out'}]} 99999999 1" \
  "a process whose arguments are not UTF-8: the cap still finds the run's check, and the log its processes"

# orphan-check-slot, 2026-12-01: at a session's end its own nohup'd check (its --out in the session's scratch folder) is stopped,
# by pid; a check on the same worktree whose --out is another session's is left running
echo "a session's end stops the checks it started, and only those (orphan-check-slot)"
printf '#!/bin/sh\nsleep 60\n' > "$T/ckbin/bin/check"
mkdir -p "$T/scr"
STUB_CK_SCRATCH="$T/scr" DISPATCH_SCRATCH_ROOT="$T/scr" STUB_RUN=checking DISPATCH_MAX_H=0.0005 DISPATCH_CHECK_GRACE_H=0 \
  DISPATCH_HOST=buildbox DISPATCH_LOG="$T/orphan.log" "$B/dispatch" $BR --repo "$T/repo"
OWN=$(cat "$T/ck.pid"); SIB=$(cat "$T/ck-sib.pid")
has "$T/orphan.log" "stopped its check pid $OWN at the session's end (out $T/scr/proj/" "its own check is stopped at the end, by pid, named in the log"
kill -0 "$OWN" 2>/dev/null; check "$?" "1" "  and is gone"
kill -0 "$SIB" 2>/dev/null; check "$?" "0" "  another session's check on the same worktree runs on"
hasnt "$T/orphan.log" "its check pid $SIB at the session's end" "  and is never named"
kill "$SIB" 2>/dev/null
# a check whose --out names no session (check's default under the caches, or a relative one) is never this end's
cat > "$T/scr.py" <<'PY2'
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
sp = spec_from_loader("drc", SourceFileLoader("drc", sys.argv[1])); m = module_from_spec(sp); sp.loader.exec_module(m)
m.SCRATCH = sys.argv[2]
r = sys.argv[2]
print(m.in_own_scratch(r + "/proj/s-1/sp/ck", "s-1"), m.in_own_scratch(r + "/proj/s-2/sp/ck", "s-1"),
      m.in_own_scratch(r + "/s-1", "s-1"), m.in_own_scratch("ck", "s-1"), m.in_own_scratch(None, "s-1"),
      m.in_own_scratch(r + "/proj/s-1/x", ""), m.in_own_scratch(r + "/../elsewhere/proj/s-1/ck", "s-1"),
      m.stop_session_checks({"mode": "vendor", "session": "s-1", "wt": "/nowhere"}),
      m.stop_session_checks({"wt": "/nowhere"}))
PY2
check "$(python3 "$T/scr.py" "$B/dispatch-rc" "$T/scr")" "True False False False False False False [] []" \
  "  only an absolute --out under SCRATCH/<project>/<this session>/ is the session's; a vendor run or no session stops none"
cat > "$T/scr-root.py" <<'PY3'
import os, sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
sp = spec_from_loader("drc", SourceFileLoader("drc", sys.argv[1])); m = module_from_spec(sp); sp.loader.exec_module(m)
print(m.SCRATCH == os.path.join(os.path.realpath(sys.argv[2]), "claude-%d" % os.getuid()))
PY3
mkdir -p "$T/cctmp"
check "$(env -u DISPATCH_SCRATCH_ROOT CLAUDE_CODE_TMPDIR="$T/cctmp" python3 "$T/scr-root.py" "$B/dispatch-rc" "$T/cctmp")" "True" \
  "  SCRATCH is Claude Code's own root: CLAUDE_CODE_TMPDIR resolved, then claude-<uid> (no /private on Linux)"
check "$(env -u DISPATCH_SCRATCH_ROOT -u CLAUDE_CODE_TMPDIR python3 "$T/scr-root.py" "$B/dispatch-rc" /tmp)" "True" \
  "  SCRATCH without CLAUDE_CODE_TMPDIR is /tmp resolved, then claude-<uid>"
mkdir -p "$T/cctmp/claude-$(id -u)"
check "$(env -u DISPATCH_SCRATCH_ROOT CLAUDE_CODE_TMPDIR="$T/cctmp/claude-$(id -u)" python3 "$T/scr-root.py" "$B/dispatch-rc" "$T/cctmp")" "True" \
  "  a sandboxed caller's CLAUDE_CODE_TMPDIR, already claude-<uid>, is taken as it is, never nested"
cat > "$T/scr-live.py" <<'PY4'
import json, os, sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
sp = spec_from_loader("drc", SourceFileLoader("drc", sys.argv[1])); m = module_from_spec(sp); sp.loader.exec_module(m)
m.RUNS = sys.argv[2]; os.makedirs(m.RUNS, exist_ok=True)
m.same = lambda o: o.get("pid") == 1
m.say = lambda *a: None
def rec(name, **kv):
    with open(os.path.join(m.RUNS, name + ".json"), "w") as f:
        json.dump(kv, f)
rec("old", session="s-9", ended="x", pid=2)
rec("dead", session="s-9", pid=3)
a = m.session_live_elsewhere("s-9")
rec("resumed", session="s-9", pid=1)
b = m.session_live_elsewhere("s-9")
c = m.stop_session_checks({"session": "s-9", "wt": "/nowhere", "ended": "y"})
reg = sys.argv[2] + "-reg"; os.makedirs(reg, exist_ok=True)
m.registry_dirs = lambda st=None: [reg]
def sess(name, **kv):
    with open(os.path.join(reg, name + ".json"), "w") as f:
        json.dump(kv, f)
sess("gone", sessionId="s-7", pid=999999999)
d = m.session_live_elsewhere("s-7")
sess("mine", sessionId="s-7", pid=os.getpid())
e = m.session_live_elsewhere("s-7")
print(a, b, m.session_live_elsewhere("s-8"), c, d, e)
PY4
check "$(python3 "$T/scr-live.py" "$B/dispatch-rc" "$T/scr-live-runs")" "False True False [] False True" \
  "  a session another live run resumed keeps its checks: a stale record's end stops none of them"
check "$(python3 "$T/scr-live.py" "$B/dispatch-rc" "$T/scr-live-runs2" | cut -d' ' -f5-)" "False True" \
  "  so does one a person resumed outside dispatch: a live pid in any login's registry with its id"
# the headless road's end runs the same verb
printf '{"session": "s-hl", "wt": "%s", "mode": "headless"}' "$T/repo" > "$T/hl-state.json"
# started in a subshell, so this shell owns no job whose TERM it would report
( "$T/ckbin/bin/check" "$T/repo" --out "$T/scr/proj/s-hl/sp/ck" > /dev/null 2>&1 & echo $! > "$T/hl.pid" ); HL=$(cat "$T/hl.pid")
for _ in $(seq 50); do ps -o command= -p "$HL" | grep -q "bin/check" && break; sleep 0.1; done
DISPATCH_SCRATCH_ROOT="$T/scr" python3 "$B/dispatch-rc" stop-checks "$T/hl-state.json" > "$T/hl.out" 2>&1
check "$?" "0" "dispatch-rc stop-checks STATE (run_headless's end): exits 0"
has "$T/hl.out" "stopped its check pid $HL at the session's end" "  and stops that session's check"
grep -c 'dispatch-rc" stop-checks "\$state"' "$B/dispatch" > "$T/n"; check "$(cat "$T/n")" "1" "  run_headless calls it once its claude has ended"
printf '#!/bin/sh\nsleep 30\n' > "$T/ckbin/bin/check"

echo "a finished run that reads shell or sits in another login's registry is ended (S13)"
STUB_RUN=listen DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/listen.log" "$B/dispatch" $BR --repo "$T/repo" &
RS=$!; wait_run "$RS" "" 30
check "$(field end_reason)" "idle 11 min" "a shell whose only open task is sessionpipe wait is ended after the idle window"
STUB_RUN=shelled DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/shelled.log" "$B/dispatch" $BR --repo "$T/repo" &
RS=$!
CP=$(await_stub shell); check "$?" "0" "  the shelled run's claude started"
sleep 3   # the subject: past DISPATCH_START_WAIT and its polls, with the record idle-old, it must stay
kill -0 "$CP" 2>/dev/null; check "$?" "0" "  a shell with another background shell open is not ended"
check "$(field ended)" "" "  nor recorded ended"
[ -n "$CP" ] && kill -TERM "$CP" 2>/dev/null
wait_run "$RS" "$CP"
mkdir -p "$HOME/.claude-orca/sessions"
STUB_RUN=profile CLAUDE_CONFIG_DIR="$HOME/.claude-orca" DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/profile.log" "$B/dispatch" $BR --repo "$T/repo" &
RS=$!; wait_run "$RS" "" 30
check "$(field config_dir)" "$HOME/.claude-orca" "  the rc record names the run's config dir"
check "$(field end_reason)" "idle 11 min" "a run whose login keeps its own sessions/ is found there and ended idle"
rm_own "$HOME/.claude-orca"   # later cases glob ~/.claude*
python3 - "$B/dispatch-rc" "$HOME" <<'PY' > "$T/out"
import importlib.machinery, importlib.util, json, os, sys
loader = importlib.machinery.SourceFileLoader("drc", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("drc", loader)); loader.exec_module(m)
home = sys.argv[2]
def run(sid, lines):
    with open(os.path.join(home, ".claude", "projects", "x", sid + ".jsonl"), "w") as f:
        for l in lines:
            f.write(json.dumps(l, separators=(",", ":")) + "\n")
    return m.listening_only(sid, since)
since = 1792700000000   # the record's statusUpdatedAt, ms
at = lambda d, ms: dict(d, timestamp=__import__("datetime").datetime.fromtimestamp(ms / 1000, __import__("datetime").timezone.utc).isoformat().replace("+00:00", "Z"))
use = lambda i, cmd, name="Bash": {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": name, "input": {"command": cmd, "run_in_background": True}}]}}
note = lambda i: {"type": "queue-operation", "operation": "enqueue", "content": "<task-notification>\n<task-id>b</task-id>\n<tool-use-id>%s</tool-use-id>\n<status>completed</status>" % i}
print("ended", run("u1", [use("t1", "sleep 9"), at(note("t1"), since - 60000), use("t2", "sessionpipe wait --session c:x")]))
print("fresh", run("u1b", [use("t1", "sleep 9"), at(note("t1"), since + 60000), use("t2", "sessionpipe wait --session c:x")]))
print("ask", run("u6", [use("t1", "/x/helm/bin/ask listen")]))
moved = {"type": "user", "toolUseResult": {"backgroundTaskId": "bm", "timedOutAfterMs": 120000}, "message": {"content": [{"type": "tool_result", "tool_use_id": "t2"}]}}
fg = {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "bash tests/check.sh"}}]}}
print("moved", run("u7", [use("t1", "sessionpipe wait --session c:x"), fg, moved]))
print("odd", run("u8", [use("t1", "sessionpipe wait --session c:x"), {"type": "system", "message": "x", "data": {"run_in_background": True}}, {"type": "assistant", "message": {"content": ["run_in_background", 1]}, "x": {"run_in_background": True}}]))
rec = {"pid": 1, "session": None}
os.makedirs(os.path.join(home, ".claude", "sessions"), exist_ok=True)
with open(os.path.join(home, ".claude", "sessions", "1.json"), "w") as f:
    json.dump({"pid": 1, "status": "shell"}, f)
print("noid", m.session_record(rec) is not None)
print("agent", run("u2", [use("t1", "sessionpipe wait --session c:x"), use("t2", None, "Agent")]))
print("chain", run("u3", [use("t1", "sessionpipe wait --session c:x; make")]))
print("talk", run("u4", [use("t1", "spacesheep talk listen --session x --once")]))
print("none", run("u5", [{"type": "assistant", "message": {"content": [{"type": "text", "text": "hi"}]}}]))
print("gone", m.listening_only("no-such-session"))
PY
has "$T/out" "ended True" "  a shell whose task-notification came before the status is no longer open"
has "$T/out" "fresh False" "  a task that ended after the status: work about to start, busy"
has "$T/out" "ask False" "  ask listen waits on a skipper's answer: busy"
has "$T/out" "moved False" "  a call moved to the background at its timeout: busy"
has "$T/out" "odd True" "  odd transcript shapes are skipped, not raised"
has "$T/out" "noid True" "  a record with no session id is returned, not raised"
has "$T/out" "agent False" "  a background agent beside the waiter: busy"
has "$T/out" "chain False" "  a listener chained to another command: busy"
has "$T/out" "talk True" "  spacesheep talk listen is a listener"
has "$T/out" "none False" "  shell with no open task found: busy (the safe side)"
has "$T/out" "gone False" "  no transcript: busy"

echo "--probe takes the visible path"
: > "$T/claude.calls"; : > "$T/screen.calls"
STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/probe.log" "$B/dispatch" $BR --repo "$T/repo" --probe
has "$T/claude.calls" "claude reply with the single word ok --session-id" "interactive, the probe prompt"
has "$T/claude.calls" "-n probe-demo " "  named probe-<topic>, with no Remote Control"
hasnt "$T/claude.calls" "--remote-control" "  …none at all"
has "$T/screen.calls" "-dmS run-repo-demo-probe" "  in a screen of its own"
has "$HOME/probe.log" "probe answered: ok" "  the answer logged"
has "$HOME/probe.log" "ended session" "  ended by the watcher once idle"

# a stand-in for bin/trust-projects: trusts $T/repo in the config it would write (CLAUDE_CONFIG_DIR's or ~'s), and
# answers its external-imports dialog No, as the real one does; STUB_TRUST_NOANSWER=1 writes trust alone
cat > "$T/trust" <<EOF
#!/bin/sh
f="\${CLAUDE_CONFIG_DIR:-\$HOME}/.claude.json"; echo "trust \$f" >> "$T/trust.calls"
if [ -n "\${STUB_TRUST_NOANSWER:-}" ]; then a=""; else a=', "hasClaudeMdExternalIncludesWarningShown": true, "hasClaudeMdExternalIncludesApproved": false'; fi
printf '{"projects": {"%s": {"hasTrustDialogAccepted": true%s}}}' "\${STUB_TRUST_REPO:-$T/repo}" "\$a" > "\$f"
EOF
chmod +x "$T/trust"
printf '{"projects": {"%s": {"hasTrustDialogAccepted": false}}}' "$T/repo" > "$HOME/.claude.json"
: > "$T/claude.calls"
DISPATCH_TRUST="$T/trust" STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/untrusted.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/untrusted.log" "not trusted: $T/repo — trusting it" "an untrusted repo is trusted first, not run headless (2026-10-13)"
has "$T/claude.calls" "-n build-demo " "  then runs visible"
check "$(grep -c -- ' -p ' "$T/claude.calls")" "0" "  never as claude -p"
printf '{"projects": {"%s": {"hasTrustDialogAccepted": false}}}' "$T/repo" > "$HOME/.claude.json"
: > "$T/claude.calls"
DISPATCH_TRUST=true DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/untrusted2.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/untrusted2.log" "FAILED: $T/repo is still not trusted" "  a trust that does not take: FAILED"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  and nothing run"

echo "the external-imports dialog counts as untrusted until answered (a node's landings stopped at it: regatta#1047)"
tj() { printf '{"projects": {"%s": {"hasTrustDialogAccepted": true%s}}}' "$T/repo" "$1" > "$HOME/.claude.json"; }
tj ''; python3 "$B/dispatch-rc" trusted "$T/repo"; check "$?" "1" "  trusted with the imports dialog unanswered: untrusted"
tj ', "hasClaudeMdExternalIncludesWarningShown": true, "hasClaudeMdExternalIncludesApproved": false'
python3 "$B/dispatch-rc" trusted "$T/repo"; check "$?" "0" "  answered No (the Macs' keys): trusted"
tj ', "hasClaudeMdExternalIncludesWarningShown": true'; python3 "$B/dispatch-rc" trusted "$T/repo"; check "$?" "0" "  shown alone (it alone silences the dialog): trusted"
tj ', "hasClaudeMdExternalIncludesApproved": true'; python3 "$B/dispatch-rc" trusted "$T/repo"; check "$?" "0" "  a Yes alone: trusted"
tj ', "hasClaudeMdExternalIncludesApproved": false'; python3 "$B/dispatch-rc" trusted "$T/repo"; check "$?" "1" "  Approved false alone (it still asks): untrusted"
printf '{"projects": {"%s": {"hasClaudeMdExternalIncludesWarningShown": true}}}' "$T/repo" > "$HOME/.claude.json"
python3 "$B/dispatch-rc" trusted "$T/repo"; check "$?" "1" "  answered with no trust: untrusted"
tj ''
check "$(python3 -c 'import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("rc_hosts_t", sys.argv[1]); s = u.spec_from_loader("rc_hosts_t", l); r = u.module_from_spec(s); l.exec_module(r)
print(r.trusted(sys.argv[2], sys.argv[3]), r.trusted(sys.argv[2], sys.argv[3], imports=True))' "$B/rc-hosts" "$T/repo" "$HOME/.claude.json")" \
      "True False" "  rc-hosts' own hosts wait for trust alone; imports=True reads the answer too"
: > "$T/claude.calls"; : > "$T/trust.calls"
DISPATCH_TRUST="$T/trust" STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$T/unanswered.log" "$B/dispatch" $BR --repo "$T/repo"
has "$T/unanswered.log" "not trusted: $T/repo — trusting it and answering its external-imports dialog" "  a trusted repo with the dialog unanswered takes the trust road"
TJ="$HOME/.claude.json"
has "$T/trust.calls" "trust $TJ" "  the writer runs for the login"
has "$T/claude.calls" "-n build-demo " "  then runs visible"
tj ''; : > "$T/claude.calls"
STUB_TRUST_NOANSWER=1 DISPATCH_TRUST="$T/trust" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/unanswered2.log" "$B/dispatch" $BR --repo "$T/repo"
has "$T/unanswered2.log" "FAILED: $T/repo is still not trusted after bin/trust-projects (trust and the external-imports dialog's answer" "  a writer that leaves the dialog unanswered: FAILED, a host failure"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  and nothing run, never a start that waits at the dialog"

echo "workspace trust through a linked projects folder"
ln -s "$T" "$T/linked-projects"
TRUST_LINK="$T/linked-projects/repo"
TRUST_JSON="$HOME/.claude.json"
TRUST_REAL=$(cd "$T/repo" && pwd -P)
# Claude Code looks trust up by its physical cwd and never resolves a key (2.1.326 probed): a key spelled
# through the link still shows the dialog, so it never vouches for the physical repo
printf '{"projects": {"%s": {"hasTrustDialogAccepted": true, "hasClaudeMdExternalIncludesWarningShown": true}}}' "$TRUST_LINK" > "$HOME/.claude.json"
python3 "$B/dispatch-rc" trusted "$TRUST_REAL"; check "$?" "1" "  a key spelled through the link grants the physical path no trust"
: > "$T/claude.calls"; : > "$T/trust.calls"
STUB_TRUST_REPO="$TRUST_LINK" DISPATCH_TRUST="$T/trust" STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$T/linked-trust.log" \
  "$B/dispatch" --start "reply with ok" "$TRUST_LINK" "finish-linked-trust"
has "$T/linked-trust.log" "not trusted: $TRUST_REAL — trusting it" "  --start resolves the repo before asking for trust"
has "$T/trust.calls" "trust $TRUST_JSON" "  the writer writes the selected login's .claude.json"
has "$T/linked-trust.log" "FAILED: $TRUST_REAL is still not trusted" "  trust written only through the link fails loudly, never a dialog"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  and nothing run"
printf '{"projects": {"%s": {"hasTrustDialogAccepted": false}}}' "$TRUST_LINK" > "$HOME/.claude.json"
: > "$T/claude.calls"; : > "$T/trust.calls"
STUB_TRUST_REPO="$TRUST_REAL" DISPATCH_TRUST="$T/trust" STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$T/linked-trust2.log" \
  "$B/dispatch" --start "reply with ok" "$TRUST_LINK" "finish-linked-trust2"
hasnt "$T/linked-trust2.log" "still not trusted" "  trust written under the physical path takes on the --start road"
has "$T/claude.calls" "claude reply with ok --session-id" "  the trusted --start session runs"
python3 "$B/dispatch-rc" trusted "$TRUST_LINK"; check "$?" "0" "  a linked path reads trust stored under the physical path"
python3 "$B/dispatch-rc" trusted "$TRUST_REAL"; check "$?" "0" "  and the physical path reads it as written"
python3 "$B/dispatch-rc" trusted "$T/origin.git"; check "$?" "1" "  another repo stays untrusted"
mkdir -p "$T/other-login"
echo '{"projects": {}}' > "$T/other-login/.claude.json"
python3 "$B/dispatch-rc" trusted "$TRUST_LINK" --config-dir "$T/other-login"; check "$?" "1" "  trust stays in its own login"
rm "$HOME/.claude.json" "$T/linked-projects"

echo "arrange: yabai's bsp tiles; arrange only evens out the tiled desktop the runs are on"
: > "$T/yabai.calls"
printf '[%s]' '{"id": 54, "app": "Terminal", "title": "run · d", "space": 5},
 {"id": 60, "app": "Terminal", "title": "run · e", "space": 2},
 {"id": 70, "app": "Terminal", "title": "zsh", "space": 3},
 {"id": 71, "app": "Code", "title": "run · in an editor tab", "space": 3}' > "$T/windows.json"
printf '[{"index": 2, "type": "float"}, {"index": 3, "type": "bsp"}, {"index": 5, "type": "bsp"}]' > "$T/spaces.json"
python3 "$B/dispatch-rc" arrange
check "$(grep -- '--balance' "$T/yabai.calls" | tr '\n' ' ')" "-m space 5 --balance " "  only space 5: a run window there, and it tiles"
printf '[{"index": 1, "type": "float"}, {"index": 5, "type": "bsp"}]' > "$T/spaces.json"
printf '[{"id": 41, "app": "Terminal", "title": "sam — run · demo · repo — screen -x run-repo-demo — 80×24", "space": 1}]' > "$T/windows.json"
R=$(python3 -c '
import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("r", sys.argv[1]); r = u.module_from_spec(u.spec_from_loader("r", l)); l.exec_module(r)
print(sorted(r.tiled_spaces()), [sp for _, _, sp in r.run_windows()])' "$B/dispatch-rc")
check "$R" "[5] [1]" "  a run window on a floating desktop is seen there (window() logs it)"

echo "cancel"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
check "$(pl | wc -l | tr -d ' ')" "0" "cancel removes the plist"
"$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --cancel >/dev/null
has "$T/ssh.calls" "--cancel" "cancel travels to the peer"

echo "scheduling from inside a running job (model gate S3, 2026-10-04: one label, it booted itself out, exit 137)"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
OWN=$(pl); OWNL=$(basename "$OWN" .plist); touch "$T/running.$OWNL"; : > "$T/calls"
"$B/dispatch" $BR --repo "$T/repo" --at "@$EP" > "$T/out" 2>&1; check "$?" "0" "the run schedules its successor"
grep -q "bootout gui/[0-9]*/$OWNL$" "$T/calls"; check "$?" "1" "  and never boots out its own job"
check "$(pl | wc -l | tr -d ' ')" "2" "  the successor is a job of its own"
has "$T/out" "left $OWNL: its run is going" "  the running job named as left alone"
: > "$T/calls"; "$B/dispatch" $BR --repo "$T/repo" --cancel > "$T/out" 2>&1
grep -q "bootout gui/[0-9]*/$OWNL$" "$T/calls"; check "$?" "1" "--cancel from inside the run spares its job too"
check "$(pl)" "$OWN" "  and removes the pending one"
"$B/dispatch" $BR --repo "$T/repo" --at "@$EP" >/dev/null 2>&1; NEXTP=$(pl | grep -v "$OWNL")
: > "$T/calls"; DISPATCH_LOG="$HOME/own.log" DISPATCH_LABEL=$OWNL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$([ -f "$OWN" ] && echo present || echo gone)" "gone" "the run's end removes its own job"
check "$([ -f "$NEXTP" ] && echo present || echo gone)" "present" "  and not the successor it scheduled"
grep -q "bootout gui/[0-9]*/$(basename "$NEXTP" .plist)$" "$T/calls"; check "$?" "1" "  nor boots it out"
rm "$T/running.$OWNL"; "$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
check "$(pl | wc -l | tr -d ' ')" "0" "a job that is not running (pending, or left by a dead run) is cleared"

echo "a run that fires while the one that scheduled it is alive waits for it"
python3 "$B/../tests/idle_wait.py" || fail "a next marker arriving during the idle check is named in the end reason"
: > "$T/claude.calls"
STUB_RUN=work DISPATCH_IDLE=100000 DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/first.log" "$B/dispatch" $BR --repo "$T/repo" &
FP=$!; for _ in $(seq 1 150); do grep -q "== claude" "$HOME/first.log" 2>/dev/null && break; sleep 0.2; done
FIRST=$(latest)
DISPATCH_PREV_WAIT=30 DISPATCH_LOG="$HOME/second.log" "$B/dispatch" $BR --repo "$T/repo" --headless
wait_run "$FP" "" 180   # the first run ends about a minute after the second
has "$HOME/second.log" "waiting for the run of demo" "the second run waited, and said so"
has "$HOME/second.log" "the run before this one has ended (" "  then started, saying why it counts as gone"
has "$HOME/second.log" "== exit 0" "  and ran"
has "$HOME/first.log" "the next run waiting" "the first, idle, ended after 1 min (not 10) once the next waited"
check "$(grep -c 'claude -p You are' "$T/claude.calls")" "1" "  one session of each, never two at once in the worktree"
sleep 30 & LP=$!
printf '{"mode":"headless","repo":"%s","topic":"demo","pid":"%s","session":"prev","started":"%s"}' "$T/repo" $LP "$(date +%s)" > "$RUNS/00000000-000000-repo.demo.json"
: > "$T/claude.calls"
DISPATCH_PREV_WAIT=1 DISPATCH_LOG="$HOME/stuck.log" "$B/dispatch" $BR --repo "$T/repo" --headless
kill $LP 2>/dev/null; wait $LP 2>/dev/null
has "$HOME/stuck.log" "FAILED: the run of demo before this one is still going" "an earlier run that does not end: FAILED, said so"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  and no second session"
rm -f "$RUNS/00000000-000000-repo.demo.json"

echo "identity, orphans, --end, the run cap"
# a pid alive but started at another time is not the run's: a pid reused after a crash
sleep 60 & SP=$!
printf '{"mode":"rc","repo":"%s","topic":"reused","pid":%s,"proc_start":"Thu Jan  1 00:00:00 2020","session":"r","started":%s,"screen":"run-repo-reused","screendir":"%s"}' \
  "$T/repo" $SP "$(date +%s)" "$HOME" > "$RUNS/00000000-000001-repo.reused.json"
"$B/dispatch" --end reused --repo "$T/repo" > "$T/out" 2>&1; check "$?" "1" "--end on a pid reused by another process: no live run"
kill -0 $SP 2>/dev/null; check "$?" "0" "  and that process is never signalled"
"$B/dispatch" --status > "$T/out"; has "$T/out" "gone (no end recorded)" "  --status: gone, not running"
kill $SP 2>/dev/null; wait $SP 2>/dev/null
# an orphan: claude idle, its watcher gone (the shell that ran dispatch ended)
fi
orphan() {  # TOPIC SESSION: a stub claude, idle 700 s, with a dead watcher
  (cd "$T/repo" && STUB_RUN=work exec "$T/claude" x --session-id "$2") >/dev/null 2>&1 & local cp=$!
  sleep 0.5; true & local wp=$!; wait $wp
  printf '{"mode":"rc","repo":"%s","topic":"%s","pid":%s,"proc_start":"%s","session":"%s","started":%s,"screen":"run-repo-%s","screendir":"%s","watcher":%s,"watcher_start":"Thu Jan  1 00:00:00 2020"}' \
    "$T/repo" "$1" $cp "$(pst $cp)" "$2" "$(date +%s)" "$1" "$HOME" $wp > "$RUNS/00000000-00000$3-repo.$1.json"
  echo $cp
}
if part_on 2; then
OP=$(orphan lost sess-lost 2)
"$B/dispatch" --status > "$T/out"
has "$T/out" "ended" "--status: an idle orphan…"
grep -q '"end_reason": "orphaned: its watcher was gone' "$RUNS/00000000-000002-repo.lost.json"; check "$?" "0" "  …is ended, and says why"
dead_ $OP; kill -0 $OP 2>/dev/null; check "$?" "1" "  its claude got SIGTERM"
# --end: busy or not, a person asked
EP2=$(orphan endme sess-endme 3)
python3 - "$RUNS/00000000-000003-repo.endme.json" <<'PY'
import json, os, sys
p = sys.argv[1]; s = json.load(open(p)); s.pop("watcher"); json.dump(s, open(p, "w"))   # watched: no orphan
PY
"$B/dispatch" --end endme > "$T/out" 2>&1; check "$?" "0" "--end ends a live run"
grep -q '"end_reason": "ended by dispatch --end' "$RUNS/00000000-000003-repo.endme.json"; check "$?" "0" "  recorded as such"
dead_ $EP2; kill -0 $EP2 2>/dev/null; check "$?" "1" "  its claude ended"
# --session-id: two sessions of one topic, and only the one named is ended (run-vendor's merge_run)
TW1=$(orphan endtwo sess-two-a 7); mv "$RUNS/00000000-000007-repo.endtwo.json" "$RUNS/00000000-000006-repo.endtwo.json"
TW2=$(orphan endtwo sess-two-b 7)
"$B/dispatch" --end endtwo --repo "$T/repo" --session-id "" > "$T/out" 2>&1; check "$?" "2" "--end with an empty --session-id: refused"
"$B/dispatch" --end endtwo --session-id sess-two-a > "$T/out" 2>&1; check "$?" "2" "  and without --repo"
kill -0 $TW1 && kill -0 $TW2; check "$?" "0" "  neither run is signalled"
"$B/dispatch" --end endtwo --repo "$T/repo" --session-id sess-two-a > "$T/out" 2>&1; check "$?" "0" "--end with --session-id ends that session"
dead_ $TW1; kill -0 $TW1 2>/dev/null; check "$?" "1" "  its claude ended"
"$B/dispatch" --end endtwo --repo "$T/repo" --session-id sess-two-a > "$T/out" 2>&1; check "$?" "1" "  asked again: no live run"
has "$T/out" "with session sess-two-a" "  naming the session"
kill -0 $TW2 2>/dev/null; check "$?" "0" "  the topic's other session is left alone"
kill $TW2 2>/dev/null; dead_ $TW2; rm -f "$RUNS/00000000-000006-repo.endtwo.json" "$RUNS/00000000-000007-repo.endtwo.json"
# a loaded Mac's `ps` that prints no start time for a live pid: --end reads again, never "not provably" at once
# (regatta#324's CI at load 12-35, 2026-10-31). proc_start stood in by a fixed sequence of reads: no clock in it
cat > "$T/settle.py" <<'PY'
import importlib.machinery, importlib.util, subprocess, sys, time
src, case = sys.argv[1], sys.argv[2]
loader = importlib.machinery.SourceFileLoader("rc_settle", src)
spec = importlib.util.spec_from_loader("rc_settle", loader); m = importlib.util.module_from_spec(spec)
sys.argv = [src]; loader.exec_module(m)
p = subprocess.Popen(["sleep", "30"])
real = "Sat Oct 31 12:00:00 2026"   # never read from `ps`: under the load this case is for, that read is blank too
seq = {"blank-then-real": ["", "", real], "mismatch": ["Thu Jan  1 00:00:00 2020", real], "blank": ["", "", "", "", ""]}[case]
reads, waits = [], []
def stand_in(pid, timeout=10):
    reads.append(pid); waits.append(float(timeout))
    return seq[min(len(reads), len(seq)) - 1]
m.proc_start = stand_in
clock = [0.0]
def nap(sec):   # the reads are the case, not the wait: a clock of its own, never the Mac's
    clock[0] += sec
ft = type(time)("time_stand_in"); ft.__dict__.update({k: getattr(time, k) for k in dir(time) if not k.startswith("_")})
ft.sleep, ft.time = nap, (lambda: clock[0])
m.time = ft
ok = m.end_session({"pid": p.pid, "proc_start": real, "session": "settle"})
try:   # a SIGTERM's end, waited for here: the stand-in clock ends end_session's own wait at once
    p.wait(timeout=5 if ok else 0.5); alive = False
except subprocess.TimeoutExpired:
    alive = True
p.kill(); p.wait()
print("signalled=%s reads=%d alive=%s timeouts=%s" % (ok, len(reads), alive, ",".join("%g" % w for w in waits)))
PY
check "$(python3 "$T/settle.py" "$B/dispatch-rc" blank-then-real 2>/dev/null | tail -1)" "signalled=True reads=3 alive=False timeouts=10,3,2" \
  "--end past a ps that prints no start time twice: read again, then signalled"
check "$(python3 "$T/settle.py" "$B/dispatch-rc" mismatch 2>/dev/null | tail -1)" "signalled=False reads=1 alive=True timeouts=10" \
  "  a start time that differs: one read, never signalled"
check "$(python3 "$T/settle.py" "$B/dispatch-rc" blank 2>/dev/null | tail -1)" "signalled=False reads=4 alive=True timeouts=10,3,2,2" \
  "  blank on every read: four reads within the budget at most, each re-read 2 s at least, never signalled"
# the same blank read, the bash side: pstart reads again while the pid lives, and once for one that is gone
sed -n '/^pstart() {/,/^}/p' "$B/dispatch" > "$T/pstart.sh"
mkdir -p "$T/psb"
cat > "$T/psb/ps" <<EOF
#!/bin/sh
n=\$(cat "$T/psb/n" 2>/dev/null || echo 0); echo \$((n + 1)) > "$T/psb/n"
[ "\$n" -lt 2 ] || echo "Sat Oct 31 12:00:00 2026"
EOF
chmod +x "$T/psb/ps"
check "$(PATH="$T/psb:$PATH" bash -c '. "$1"; pstart $$' _ "$T/pstart.sh") $(cat "$T/psb/n")" "Sat Oct 31 12:00:00 2026 3" \
  "pstart past a ps that prints no start time twice: the third read's, the first two blank"
echo 0 > "$T/psb/n"; sleep 0.1 & GONE=$!; wait "$GONE"
check "$(PATH="$T/psb:$PATH" bash -c '. "$1"; pstart "$2"' _ "$T/pstart.sh" "$GONE")$(cat "$T/psb/n")" "1" \
  "  a pid that is gone: one read, none again"
# the watcher settles its own start before it reads the record: --end or --requeue may write during the settle
cat > "$T/watchsave.py" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
src, d = sys.argv[1], sys.argv[2]
loader = importlib.machinery.SourceFileLoader("rc_watch", src)
spec = importlib.util.spec_from_loader("rc_watch", loader); m = importlib.util.module_from_spec(spec)
sys.argv = [src]; loader.exec_module(m)
p = os.path.join(d, "watchsave.json")
json.dump({"mode": "rc", "session": "s", "pid": os.getpid(), "started": 1}, open(p, "w"))
reads = []
def stand_in(pid, timeout=10):
    reads.append(pid)
    if len(reads) == 1:   # a blank read; another writer's word lands inside the settle
        cur = m.load(p); cur["ending"] = "requeued"; m.save(p, cur)
        return ""
    return "Sat Oct 31 12:00:00 2026"
m.proc_start = stand_in
m.time.sleep = lambda s: None
m.hold_awake = lambda on: None
m.power_start = lambda: None
m.watch_loop = lambda path, st, start, busy, started: 0
m.watch(p)
r = json.load(open(p))
print(len(reads), r.get("ending"), r.get("watcher_start"))
PY
check "$(python3 "$T/watchsave.py" "$B/dispatch-rc" "$T" 2>/dev/null | tail -1)" "2 requeued Sat Oct 31 12:00:00 2026" \
  "the watcher's first save keeps a word written while it settled its own start"
# a watched run: the watcher sees claude go first, and keeps --end's reason
STUB_RUN=busy DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/end.log" "$B/dispatch" $BR --repo "$T/repo" &
RS=$!; for _ in $(seq 1 150); do grep -q "== claude" "$HOME/end.log" 2>/dev/null && break; sleep 0.2; done
EP3=$(await_stub busy); check "$?" "0" "  the watched run's claude started"
[ -n "$EP3" ] || reap_run "$RS"
# the watcher has looped (it writes last_status each pass): --end must find a watched run, not race it
end=$((SECONDS + 30)); while [ "$SECONDS" -lt "$end" ] && [ -z "$(field last_status 2>/dev/null)" ]; do sleep 0.2; done
"$B/dispatch" --end demo --repo "$T/repo" > "$T/out" 2>&1; check "$?" "0" "--end on a watched, busy run"
grep -qE "push before its end: (pushed|nothing to push: origin has) $BR" "$T/out"; check "$?" "0" "  its branch pushed before the end, as at the lifetime's (run-push-midturn)"
wait_run "$RS" "$EP3"
check "$(field end_reason)" "ended by dispatch --end (was busy)" "  the reason is --end's, not the watcher's"
# two writers race to finish(): the watcher (its line in end.log) and --end's own end_session (its line in
# $T/out); finish() returns early once the record is ended, so exactly one writes it. A loaded runner let
# --end win and end.log held none (check-linux on tidy-codex-fence-hang's landing, 2026-11-11): count both
check "$(cat "$HOME/end.log" "$T/out" | grep -c 'ended session')" "1" "  ended once"
# Hold one finish inside cleanup while a second caller reaches the same record.
cat > "$T/finish-race.py" <<'PY'
import importlib.machinery
import importlib.util
import json
import os
import sys
import threading

loader = importlib.machinery.SourceFileLoader("rc_finish", sys.argv[1])
r = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(r)
path = os.path.join(sys.argv[2], "finish-race.json")
state = {"session": "finish-race", "mode": "rc"}
r.save(path, state)
entered, release, second_read = threading.Event(), threading.Event(), threading.Event()
cleanups, messages, errors = [], [], []
real_load = r.load

def load(p):
    st = real_load(p)
    if threading.current_thread().name == "ender":
        second_read.set()
    return st

def guard(st):
    if threading.current_thread().name == "watcher":
        entered.set()
        assert release.wait(10), "first finish never released"

def finish():
    try:
        r.finish(path, dict(state), "fixture end")
    except BaseException as exc:
        errors.append(repr(exc))

r.load, r.ask_guard, r.say = load, guard, messages.append
r.free_lock = lambda st: cleanups.append(st["session"])
r.watcher_gone = lambda st: False
first = threading.Thread(target=finish, name="watcher")
second = threading.Thread(target=finish, name="ender")
first.start()
try:
    assert entered.wait(10), "first finish never reached cleanup"
    second.start()
    # Without serialization the other caller reads the still-unfinished record while cleanup
    # is held. With it, that read waits until the first caller has saved the ended record.
    second_read.wait(1)
finally:
    release.set()
    first.join(10)
    if second.ident is not None:
        second.join(10)
assert not first.is_alive() and not second.is_alive(), "finish callers did not exit"
assert not errors, errors
assert cleanups == ["finish-race"], cleanups
assert sum("ended session" in message for message in messages) == 1, messages
assert json.load(open(path))["end_reason"] == "fixture end"
print("concurrent finish: one cleanup, one end record, one message")
PY
python3 "$T/finish-race.py" "$B/dispatch-rc" "$T" > "$T/finish-race.out" 2>&1
check "$?" "0" "  concurrent finish serializes cleanup and the end record"
cat "$T/finish-race.out"
# The watcher's poll and --end's `ending` writes read, judge and save the record under the same lock: a
# finish that comes while one holds it waits, so no poll saves back a copy read before the end record.
cat > "$T/poll-race.py" <<'PY'
import importlib.machinery
import importlib.util
import json
import os
import sys
import threading

loader = importlib.machinery.SourceFileLoader("rc_poll", sys.argv[1])
r = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(r)
path = os.path.join(sys.argv[2], "poll-race.json")
r.save(path, {"session": "poll-race", "mode": "rc"})
r.say, r.ask_guard, r.free_lock, r.watcher_gone = (lambda m: None), (lambda st: None), (lambda st: None), (lambda st: False)
done = threading.Event()
def ender():
    r.finish(path, r.load(path), "ended by dispatch --end")
    done.set()
with r.record_lock(path):   # the poll, between its load and its save
    cur = r.load(path)
    t = threading.Thread(target=ender)
    t.start()
    assert not done.wait(0.5), "finish ran inside the poll's read and save"
    cur["last_status"] = "busy"
    r.save(path, cur)
t.join(10)
assert done.is_set(), "finish never ran"
st = json.load(open(path))
assert st.get("ended") and st["end_reason"] == "ended by dispatch --end", st
print("poll and finish: the end record outlives the poll's save")
PY
python3 "$T/poll-race.py" "$B/dispatch-rc" "$T" > "$T/poll-race.out" 2>&1
check "$?" "0" "  the watcher's poll save holds the record's lock"
cat "$T/poll-race.out"
# an end_run that meets a run ended its own way (its claude gone, so end_session cannot signal) leaves no
# `ending` on the record: a stray one reads to dispatch and helm as a requeue for good
cat > "$T/end-ended.py" <<'PY'
import importlib.machinery
import importlib.util
import json
import os
import sys

loader = importlib.machinery.SourceFileLoader("rc_end", sys.argv[1])
r = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(r)
path = os.path.join(sys.argv[2], "end-ended.json")
r.save(path, {"session": "end-ended", "mode": "rc", "ended": 100, "end_reason": "idle 60 min"})
r.say, r.close_window, r.end_session = (lambda m: None), (lambda st: True), (lambda st: False)
assert r.end_run(path, r.load(path), "requeued from laptop (by hand)") == 1
st = json.load(open(path))
assert "ending" not in st and st["end_reason"] == "idle 60 min", st
# with push (`dispatch --end`): the hold its own `push --end` wrote comes off again, as on the failure path
calls = []
r.push_run = lambda st, timeout=None, wait=None: calls.append("push")
r.drop_end_held = lambda st: calls.append("drop")
assert r.end_run(path, r.load(path), "ended by dispatch --end", push=True) == 1
assert calls == ["push", "drop"], calls
assert "ending" not in json.load(open(path))
# a live one whose signal fails: its own `ending` comes off again
r.save(path, {"session": "end-live", "mode": "rc"})
assert r.end_run(path, r.load(path), "ended by dispatch --end") == 1
assert "ending" not in json.load(open(path))
print("end_run: no `ending` left on an ended record, nor after a failed signal")
PY
python3 "$T/end-ended.py" "$B/dispatch-rc" "$T" > "$T/end-ended.out" 2>&1
check "$?" "0" "  end_run leaves no ending on a run that ended its own way"
cat "$T/end-ended.out"
# a record from before proc_start: --end never signals it
sleep 60 & OLDP=$!
printf '{"mode":"headless","repo":"%s","topic":"old","pid":%s,"session":"o","started":%s}' "$T/repo" $OLDP "$(date +%s)" > "$RUNS/00000000-000004-repo.old.json"
"$B/dispatch" --end old --repo "$T/repo" > "$T/out" 2>&1; check "$?" "1" "--end on a record with no start time: refused"
has "$T/out" "not provably this run's claude" "  saying why"
kill -0 $OLDP 2>/dev/null; check "$?" "0" "  and that process is never signalled"
kill $OLDP 2>/dev/null; wait $OLDP 2>/dev/null; rm -f "$RUNS/00000000-000004-repo.old.json"
# live's count with an idle orphan present: the reap's log line stays off stdout
OP2=$(orphan lost2 sess-lost2 5)
check "$(python3 "$B/dispatch-rc" live "$T/repo" demo 2>/dev/null)" "0" "live prints only the count while it reaps an orphan"
kill -0 $OP2 2>/dev/null; check "$?" "1" "  the orphan was reaped"
# after(): a predecessor whose claude has exited is not gone while its watcher still runs
sleep 60 & WP=$!; true & DP=$!; wait $DP
printf '{"mode":"rc","repo":"%s","topic":"demo","pid":%s,"proc_start":"x","session":"w","started":%s,"watcher":%s,"watcher_start":"%s","screen":"run-repo-demo","screendir":"%s"}' \
  "$T/repo" $DP "$(date +%s)" $WP "$(pst $WP)" "$HOME" > "$RUNS/00000000-000006-repo.demo.json"
: > "$T/claude.calls"
DISPATCH_PREV_WAIT=1 DISPATCH_LOG="$HOME/watcher.log" "$B/dispatch" $BR --repo "$T/repo" --headless
has "$HOME/watcher.log" "FAILED: the run of demo before this one is still going" "a predecessor whose watcher still runs is waited for, though its claude exited"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  and no second session"
kill $WP 2>/dev/null; wait $WP 2>/dev/null; rm -f "$RUNS/00000000-000006-repo.demo.json"
# memory past the host's limits refuses a start whatever the count (bin/headroom, 2026-10-22)
: > "$T/claude.calls"
DISPATCH_HOST=studio HEADROOM_SAMPLE="50 1 500" DISPATCH_LOG="$HOME/mem.log" "$B/dispatch" $BR --repo "$T/repo" --headless
has "$HOME/mem.log" "FAILED: studio: no room: 500 MB/s swapping, over 50 MB/s" "a start on a host swapping past its limit is refused, said in the log"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  and starts no session"
# three live runs of other topics: a fourth is refused, not queued (the cap, 3 on every host since 2026-10-31)
for i in 1 2 3; do
  sleep 60 & lp=$!
  printf '{"mode":"headless","repo":"%s","topic":"busy%s","pid":%s,"proc_start":"%s","session":"b%s","started":%s}' "$T/repo" $i $lp "$(pst $lp)" $i "$(date +%s)" > "$RUNS/00000000-00001$i-repo.busy$i.json"
done
check "$(python3 "$B/dispatch-rc" live "$T/repo" demo)" "3" "three live runs counted (identity checked)"
: > "$T/claude.calls"
DISPATCH_HOST=laptop DISPATCH_LOG="$HOME/cap.log" "$B/dispatch" $BR --repo "$T/repo" --headless
has "$HOME/cap.log" "FAILED: 3 other runs are busy" "a fourth run is refused, said in the log"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  and starts no session"
# one of the three goes warm — idle 5 min, its session kept for the cache — and stops counting (D1)
WP3=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["pid"])' "$RUNS/00000000-000013-repo.busy3.json")
mkdir -p "$HOME/.claude/sessions"
printf '{"pid":%s,"sessionId":"b3","status":"idle","statusUpdatedAt":%s}' "$WP3" "$(( ($(date +%s) - 300) * 1000 ))" > "$HOME/.claude/sessions/$WP3.json"
check "$(python3 "$B/dispatch-rc" live "$T/repo" demo)" "2" "a warm run (idle, kept for its cache) is not counted against the cap (D1, the owner 2026-10-08)"
rm -f "$HOME/.claude/sessions/$WP3.json"
# one waits at a prompt or a question nobody is there to answer: not counted either, from its first second
printf '{"pid":%s,"sessionId":"b3","status":"waiting","waitingFor":"dialog open","statusUpdatedAt":%s}' "$WP3" "$(( $(date +%s) * 1000 ))" > "$HOME/.claude/sessions/$WP3.json"
check "$(python3 "$B/dispatch-rc" live "$T/repo" demo)" "2" "a waiting run (a dialog open) is not counted against the cap (the owner 2026-10-08: don't clog the pipeline)"
# …unless a subagent under it still writes: "waiting" then means one agent's prompt, the rest still spend
mkdir -p "$HOME/.claude/projects/p/b3/subagents"; : > "$HOME/.claude/projects/p/b3/subagents/agent-1.jsonl"
check "$(python3 "$B/dispatch-rc" live "$T/repo" demo)" "3" "  waiting with a subagent writing in the last 30 s: still counted (review 2026-10-10)"
rm_own "$HOME/.claude/projects/p/b3"
check "$(DISPATCH_MAX_PARKED=0 python3 "$B/dispatch-rc" live "$T/repo" demo)" "3" "  past DISPATCH_MAX_PARKED parked runs count again: a prompt every run hits cannot fill the Mac"
rm -f "$HOME/.claude/sessions/$WP3.json"
fi
reap() { local f p; for f in "$@"; do p=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["pid"])' "$f"); kill "$p" 2>/dev/null; wait "$p" 2>/dev/null; done; }
if part_on 2; then
reap "$RUNS"/00000000-00001*

echo "end-warm: autofinish ends a branch's warm run before it launches (D2: C)"
ew() {   # PIDVAR TOPIC BRANCH STATUS — a live run of BRANCH whose session reads STATUS, idle 5 min
  sleep 120 & local p=$!
  printf '{"mode":"headless","repo":"%s","topic":"%s","branch":"%s","pid":%s,"proc_start":"%s","session":"%s","started":%s}' \
    "$T/repo" "$2" "$3" $p "$(pst $p)" "s-$2" "$(date +%s)" > "$RUNS/00000000-00002$p-repo.$2.json"
  printf '{"pid":%s,"sessionId":"s-%s","status":"%s","statusUpdatedAt":%s}' $p "$2" "$4" "$(( ($(date +%s) - 300) * 1000 ))" > "$HOME/.claude/sessions/$p.json"
  eval "$1=$p"
}
ew EWA warmone claude/laptop/2026-10-08-launch idle
ew EWB other claude/laptop/2026-10-08-other idle
python3 "$B/dispatch-rc" end-warm claude/laptop/2026-10-08-launch "$T/repo" --dry-run > "$T/out"; rc=$?
check "$rc $(kill -0 $EWA 2>/dev/null && echo alive)" "0 alive" "--dry-run names the warm run and ends nothing"
has "$T/out" "would end the warm run of claude/laptop/2026-10-08-launch" "  said"
python3 "$B/dispatch-rc" end-warm claude/laptop/2026-10-08-launch "$T/repo" > "$T/out"; rc=$?
dead_ $EWA
check "$rc $(kill -0 $EWA 2>/dev/null && echo alive || echo ended) $(kill -0 $EWB 2>/dev/null && echo alive)" "0 ended alive" \
  "the branch's warm run is ended; another branch's is not"
has "$(ls "$RUNS"/00000000-00002$EWA-*.json)" "ended for its landing" "  and its record says why"
ew EWC busyone claude/laptop/2026-10-08-launch busy
python3 "$B/dispatch-rc" end-warm claude/laptop/2026-10-08-launch "$T/repo" > "$T/out"; rc=$?
check "$rc $(kill -0 $EWC 2>/dev/null && echo alive)" "3 alive" "a busy run of the branch: exit 3, left alone — no launch"
kill $EWB $EWC 2>/dev/null; wait $EWB $EWC 2>/dev/null
rm_own "$RUNS"/00000000-00002*; rm -f "$HOME/.claude/sessions/$EWA.json" "$HOME/.claude/sessions/$EWB.json" "$HOME/.claude/sessions/$EWC.json"

echo "find_window: the newest, and never a '-' after the topic"
printf '[%s]' '{"id": 70, "app": "Terminal", "title": "sam — run · demo-b · repo — screen", "space": 5},
 {"id": 41, "app": "Terminal", "title": "sam — run · demo · repo — screen", "space": 5},
 {"id": 45, "app": "Terminal", "title": "sam — run · demo · repo — screen", "space": 5},
 {"id": 80, "app": "Terminal", "title": "sam — run · solo-x — screen", "space": 5}' > "$T/windows.json"
fw() { python3 -c '
import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("r", sys.argv[1]); r = u.module_from_spec(u.spec_from_loader("r", l)); l.exec_module(r)
print(r.find_window(sys.argv[2]))' "$B/dispatch-rc" "$1"; }
check "$(fw 'run · demo · repo')" "45" "the newest window of the run"
check "$(fw 'run · solo')" "None" "  'solo' is not 'solo-x'"
R=$(python3 -c '
import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("r", sys.argv[1]); r = u.module_from_spec(u.spec_from_loader("r", l)); l.exec_module(r)
print(r.find_window("run · demo · repo", {41, 45}))' "$B/dispatch-rc")
check "$R" "None" "  a window that held the title before the open is never this run's (restored after a reboot, 2026-10-07)"

echo "window: yabai detached from Terminal (after the reboot of 2026-10-06) is restarted once"
# untitled, unmanaged: what yabai listed for every Terminal window until it was restarted — two in
# view, all blind (one lone blind window is as likely a stray sheet: no restart for that)
printf '[{"id": 9, "app": "Terminal", "title": "", "space": 5, "is-visible": true, "has-ax-reference": false},
 {"id": 8, "app": "Terminal", "title": "", "space": 5, "is-visible": true, "has-ax-reference": false}]' > "$T/windows.json"
cat > "$T/yabai-re" <<EOF
#!/bin/sh
echo "\$*" >> "$T/yabai.calls"
[ "\$1" = --restart-service ] && printf '[{"id": 90, "app": "Terminal", "title": "sam — run · re · repo — screen", "space": 5, "is-visible": true, "has-ax-reference": true}]' > "$T/windows.json"
case "\$2 \$3" in "query --windows") cat "$T/windows.json";; "query --spaces") cat "$T/spaces.json";; esac
EOF
chmod +x "$T/yabai-re"
printf '{"runner": "%s/run-repo-re.sh", "screen": "run-repo-re", "screendir": "%s", "title": "run · re · repo"}' "$T" "$T" > "$T/re.json"
: > "$T/yabai.calls"
DISPATCH_YABAI="$T/yabai-re" DISPATCH_OPEN=true DISPATCH_FIND_WAIT=0.5 python3 "$B/dispatch-rc" window "$T/re.json" > "$T/out"
check "$(grep -c -- '--restart-service' "$T/yabai.calls")" "1" "  one restart"
has "$T/out" "not attached to Terminal" "  the log says why"
has "$T/out" "tiled on space 5" "  then the window is found and tiled"
printf '[{"id": 9, "app": "Terminal", "title": "", "space": 1, "is-visible": false, "has-ax-reference": false}]' > "$T/windows.json"
: > "$T/yabai.calls"
DISPATCH_YABAI="$T/yabai" DISPATCH_OPEN=true DISPATCH_FIND_WAIT=0.5 python3 "$B/dispatch-rc" window "$T/re.json" > "$T/out"
check "$(grep -c -- '--restart-service' "$T/yabai.calls")" "0" "  a handle missing on a desktop out of view is normal: no restart"
has "$T/out" "not seen by yabai in 0 s — expected while the claude desktop is out of view" "  just the not-seen line"
printf '[{"id": 9, "app": "Terminal", "title": "", "space": 2, "is-visible": true, "has-ax-reference": false},
 {"id": 10, "app": "Terminal", "title": "zsh", "space": 2, "is-visible": true, "has-ax-reference": true}]' > "$T/windows.json"
: > "$T/yabai.calls"
DISPATCH_YABAI="$T/yabai" DISPATCH_OPEN=true DISPATCH_FIND_WAIT=0.5 python3 "$B/dispatch-rc" window "$T/re.json" > "$T/out"
check "$(grep -c -- '--restart-service' "$T/yabai.calls")" "0" "  one stray window without a handle (a leftover sheet) beside a managed one: no restart (review 2026-10-08)"

echo "finish: a window yabai cannot close (out of view) closes itself once its screen ends"
printf '[{"id": 77, "app": "Terminal", "title": "sam — run · re · repo — screen", "space": 5}]' > "$T/windows.json"
printf '{"runner": "%s/run-repo-re.sh", "screen": "run-repo-re", "screendir": "%s", "title": "run · re · repo", "window": 77, "session": "s-re"}' "$T" "$T" > "$T/re.json"
R=$(YABAI_STUCK=1 STUB_SELFCLOSE=77 python3 -c '
import importlib.machinery as m, importlib.util as u, json, sys
l = m.SourceFileLoader("r", sys.argv[1]); r = u.module_from_spec(u.spec_from_loader("r", l)); l.exec_module(r)
st = json.load(open(sys.argv[2])); r.finish(sys.argv[2], st, "test")
st = json.load(open(sys.argv[2])); print(bool(st.get("window_closed")), st.get("window_stuck"))' "$B/dispatch-rc" "$T/re.json" 2>&1)
check "$(printf '%s' "$R" | tail -1)" "True None" "  recorded closed, not stuck"
has <(printf '%s' "$R") "closed itself once its screen ended" "  and the log says how"

echo "screen-socket-path S1: unit, readers, guards, plumb log contract, impossible dirs, real two-screen"
s1_rc=0; python3 "$B/../tests/screen_socket_cases.py" "$B" "$T" || s1_rc=$?
check "$s1_rc" "0" "screen_socket_cases.py passed"

echo "screen-socket-path S1: retry, missing PID + sibling, collision, laptop window, over-limit live/dead"
T_LONG="screen-sock-long-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
BR_LONG="claude/laptop/2026-10-02-$T_LONG"
git -C "$T/repo" worktree add -q -b "$BR_LONG" "$T/wt-slong" main
mkdir -p "$T/wt-slong/docs/handoff"
printf '# Brief\nTask: build long\n' > "$T/wt-slong/docs/handoff/2026-10-02-$T_LONG.md"
git -C "$T/wt-slong" add docs && git -C "$T/wt-slong" commit -qm "Seed: $T_LONG" && git -C "$T/wt-slong" push -q origin "$BR_LONG"
git -C "$T/repo" worktree remove -f "$T/wt-slong" >/dev/null 2>&1
SD_LONG="$SEED_LONG/screen"
SOCK_LONG=$(python3 "$B/dispatch-rc" screen-name "run-repo-$T_LONG" "$SD_LONG")
# 1) Retry (never busy): uses fitted target for launch and watch hardcopy on both tries
: > "$T/screen.calls"
STUB_RUN=silent DISPATCH_HOST=buildbox DISPATCH_LOG="$T/long-retry.log" DISPATCH_LABEL=org.example.claude.lretry "$B/dispatch" "$BR_LONG" --repo "$T/repo"
has "$T/long-retry.log" "never started interactively, twice" "long topic retry: fails cleanly after two tries"
has "$T/screen.calls" "screen -U -dmS $SOCK_LONG /bin/bash $SEED_LONG/run-repo-$T_LONG.sh" \
  "  launched with fitted socket and full runner path"
hc_rc=1; if grep -qE -- "-S [0-9]+\.${SOCK_LONG} -p 0 -X hardcopy" "$T/screen.calls"; then hc_rc=0; fi
check "$hc_rc" "0" "  watch hardcopy targeted pid.screen_socket"
# 2) Missing PID with prefix sibling: quits ONLY unique pid.target, leaves sibling intact
: > "$T/screen.calls"
printf '\t8888.%s-extra\t(Detached)\n' "$SOCK_LONG" > "$T/screen.ls"
STUB_NOSTART=1 DISPATCH_HOST=buildbox DISPATCH_LOG="$T/long-nopid.log" DISPATCH_LABEL=org.example.claude.lnopid "$B/dispatch" "$BR_LONG" --repo "$T/repo"
has "$T/screen.calls" "-S 7777.$SOCK_LONG -X quit" "missing PID: quits unique exact pid.target"
hasnt "$T/screen.calls" "8888.$SOCK_LONG-extra" "  leaves prefix sibling untouched"
has "$T/screen.ls" "8888.$SOCK_LONG-extra" "  sibling still listed"
rm -f "$T/screen.ls"
# 3) Forced collision on fitted target: refused under lock BEFORE writing runner
rm -f "$SEED_LONG/run-repo-$T_LONG.sh"
printf '\t4242.%s\t(Detached)\n' "$SOCK_LONG" > "$T/screen.ls"
DISPATCH_HOST=buildbox DISPATCH_LOG="$T/long-col.log" DISPATCH_LABEL=org.example.claude.lcol "$B/dispatch" "$BR_LONG" --repo "$T/repo"
has "$T/long-col.log" "FAILED: a run of $T_LONG in repo is still going" "forced collision on fitted target: refused"
col_r=gone; [ -e "$SEED_LONG/run-repo-$T_LONG.sh" ] && col_r=written
check "$col_r" "gone" "  refused before writing runner"
rm -f "$T/screen.ls"
# 4) Laptop window case: .command filename and title stay full, exec uses pid.screen_socket
CMDF_LONG="$SEED_LONG/run-repo-$T_LONG.command"
rm -f "$CMDF_LONG"; : > "$T/open.calls"
STUB_RUN=work DISPATCH_HOST=laptop YABAI_OFF=1 DISPATCH_LOG="$T/long-win.log" DISPATCH_LABEL=org.example.claude.lwin "$B/dispatch" "$BR_LONG" --repo "$T/repo"
for _ in $(seq 1 20); do [ -f "$CMDF_LONG" ] && break; sleep 0.1; done
has "$T/open.calls" "$CMDF_LONG" "laptop window: .command filename keeps full logical screen name"
has "$CMDF_LONG" "run · $T_LONG · repo" "  window title keeps full topic"
w_rc=1; if grep -qE -- "exec .* -x [0-9]+\.${SOCK_LONG}$" "$CMDF_LONG"; then w_rc=0; fi
check "$w_rc" "0" "  .command exec attaches to pid.screen_socket"
# 5) End-to-end over-limit pre-fix entry on Linux: live screen PID kept/refused/no-wipe; dead PID unlinked/wiped/starts
if [ "$(uname -s)" = Linux ]; then
  mkdir -p "$SD_LONG" "$T/olbin"
  printf '#!/bin/sh\nsleep 30\n' > "$T/olbin/screen"; chmod +x "$T/olbin/screen"
  "$T/olbin/screen" -U -dmS "run-repo-$T_LONG" /bin/bash x &
  OL_PID=$!
  for _ in $(seq 1 20); do
    case "$(ps -o comm= -p "$OL_PID" 2>/dev/null | xargs)" in screen) break;; esac
    sleep 0.1
  done
  OL_PATH="$SD_LONG/${OL_PID}.run-repo-$T_LONG"
  : > "$OL_PATH"
  : > "$T/screen.calls"
  STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$T/long-ol-live.log" DISPATCH_LABEL=org.example.claude.lollive "$B/dispatch" "$BR_LONG" --repo "$T/repo"
  has "$T/long-ol-live.log" "FAILED: a run of $T_LONG in repo is still going" "over-limit live screen entry: refused"
  hasnt "$T/long-ol-live.log" "screen -x" "  with no attach command, which would attach to nothing"
  ol_kept=gone; [ -e "$OL_PATH" ] && ol_kept=kept
  check "$ol_kept" "kept" "  over-limit live entry kept on disk"
  hasnt "$T/screen.calls" "screen -ls" "  no screen -ls either: a listing ends such a run"
  hasnt "$T/screen.calls" "screen -wipe" "  screen -wipe skipped while live over-limit entry exists"
  kill "$OL_PID" 2>/dev/null; wait "$OL_PID" 2>/dev/null
  : > "$T/screen.calls"
  STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$T/long-ol-dead.log" DISPATCH_LABEL=org.example.claude.loldead "$B/dispatch" "$BR_LONG" --repo "$T/repo"
  ol_dead=kept; [ -e "$OL_PATH" ] || ol_dead=gone
  check "$ol_dead" "gone" "over-limit dead PID entry: unlinked under start lock"
  has "$T/screen.calls" "screen -wipe" "  normal -wipe runs once dead over-limit entry is removed"
  has "$T/long-ol-dead.log" "ended session" "  and the run starts and completes"
fi
git -C "$T/repo" worktree remove -f "$T/repo/.claude/worktrees/$T_LONG" >/dev/null 2>&1 || rm -rf "$T/repo/.claude/worktrees/$T_LONG"
git -C "$T/repo" branch -D "$BR_LONG" >/dev/null 2>&1 || :
git --git-dir="$T/origin.git" branch -D "$BR_LONG" >/dev/null 2>&1 || :

echo "diverged or foreign worktree"
fi
mkdir -p "$T/repo/.claude/worktrees/stray"
if part_on 2; then
"$B/dispatch" claude/laptop/2026-10-02-stray --repo "$T/repo" 2>/dev/null
fi
git -C "$T/repo" send-pack "$T/origin.git" "main:refs/heads/claude/laptop/2026-10-02-stray" >/dev/null 2>&1
if part_on 2; then
"$B/dispatch" claude/laptop/2026-10-02-stray --repo "$T/repo"
has "$(ls "$HOME"/Library/Logs/claude-weekly/*-dispatch-stray.log)" "is not a worktree on" "a leftover directory is refused"

fi
part_on 2 || QUIET=1   # a part that does not own this section only replays it
echo "a stale copy origin's curated tip holds: reset to origin, a backup kept, the run goes on (finish-stale-tip (h))"
# a branch with no brief: past the origin step the run stops at the brief, which shows the step passed
CB=claude/laptop/2026-11-09-curated; CW="$T/repo/.claude/worktrees/curated"
git -C "$T/repo" worktree add -q -b $CB "$CW" main
printf 'one\n' > "$CW/w.txt"; git -C "$CW" add w.txt; git -C "$CW" commit -qm "raw 1"
printf 'one\ntwo\n' > "$CW/w.txt"; git -C "$CW" commit -qam "raw 2"
git -C "$CW" commit -q --allow-empty -m "raw 3, empty"
# a seed brief the peer's /finish drops (its step 5); named apart from <date>-curated.md so the run still stops at the brief
mkdir -p "$CW/docs/handoff"; echo "# seed" > "$CW/docs/handoff/2026-11-09-curated-seed.md"; git -C "$CW" add docs; git -C "$CW" commit -qm "Seed: curated"
CRAW=$(git -C "$CW" rev-parse HEAD)
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$CB:refs/heads/$CB" >/dev/null 2>&1
# a peer's /finish curates it to one commit on main and force-pushes it: origin's tip holds every change, apart from it
curate() {   # COMMIT MESSAGE: COMMIT reaches origin's branch and this host fetches it (the checkpoint push), then a peer
  # curates it: origin's branch becomes one commit on main with COMMIT's tree, the seed brief dropped; its sha on stdout
  git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "+$1:refs/heads/$CB" > /dev/null 2>&1
  git -C "$T/repo" fetch -q origin "+refs/heads/$CB:refs/remotes/origin/$CB"
  GIT_INDEX_FILE="$T/cur.idx" git -C "$T/origin.git" read-tree "$1^{tree}"; GIT_INDEX_FILE="$T/cur.idx" git -C "$T/origin.git" update-index --force-remove docs/handoff/2026-11-09-curated-seed.md
  git -C "$T/origin.git" update-ref "refs/heads/$CB" "$(git -C "$T/origin.git" -c user.name=t -c user.email=t@t commit-tree "$(GIT_INDEX_FILE="$T/cur.idx" git -C "$T/origin.git" write-tree)" -p "$(git -C "$T/repo" rev-parse main)" -m "$2")"
  rm -f "$T/cur.idx"; git -C "$T/origin.git" rev-parse "refs/heads/$CB"; }
CCUR=$(curate "$CRAW" "curated")
clog() { ls "$HOME"/Library/Logs/claude-weekly/*-dispatch-curated.log; }
"$B/dispatch" $CB --repo "$T/repo" > /dev/null 2>&1
has "$(clog)" "== $CB reset from ${CRAW:0:7} to ${CCUR:0:7}, origin's tip, a peer's curated rewrite of what it held (origin's branch held ${CRAW:0:7})" "a copy whose every change origin holds: reset, in one line"
has "$(clog)" "FAILED: refused for good, no docs/handoff" "  and the run went on past the origin step (it stops at the missing brief)"
hasnt "$(clog)" "has diverged from origin" "  never the diverged refusal"
check "$(git -C "$CW" rev-parse HEAD)" "$CCUR" "  the worktree at origin's tip"
check "$(git -C "$T/repo" rev-parse --verify --quiet "refs/heads/$CB-local-pre-reset")" "$CRAW" "  the old tip on the local backup branch <branch>-local-pre-reset"
check "$(git -C "$T/origin.git" rev-parse --verify --quiet "refs/heads/$CB-local-pre-reset" || echo none)" "none" "  never pushed"
# a copy holding a line origin lacks: refused as before, naming the commit and the path
printf 'one\ntwo\nthree\n' > "$CW/w.txt"; git -C "$CW" commit -qam "local work"; CLOC=$(git -C "$CW" rev-parse HEAD)
CCUR2=$(curate "$CCUR" "curated again")
"$B/dispatch" $CB --repo "$T/repo" > /dev/null 2>&1
has "$(clog)" "FAILED: $CB here has diverged from origin (origin never held commit(s) ${CLOC:0:7}: made here after its last push or fetch); not running" \
  "a copy with a commit origin never held: refused as today, naming the commit"
check "$(git -C "$CW" rev-parse HEAD)" "$CLOC" "  the worktree unmoved"
# origin takes that work in a curated form too: reset again, the backup's name taken by another commit, so -2
CCUR3=$(curate "$CLOC" "curated, the work in")
"$B/dispatch" $CB --repo "$T/repo" > /dev/null 2>&1
has "$(clog)" "== $CB reset from ${CLOC:0:7} to ${CCUR3:0:7}" "origin's later curation holds it: reset"
check "$(git -C "$T/repo" rev-parse "refs/heads/$CB-local-pre-reset") $(git -C "$T/repo" rev-parse "refs/heads/$CB-local-pre-reset-2")" "$CRAW $CLOC" \
  "  the first backup kept, the second on <branch>-local-pre-reset-2"
# a commit after the curation that only deletes what the branch added, never pushed: content cannot see it, history does
git -C "$CW" rm -q w.txt; git -C "$CW" commit -qm "drop w, here only"; CDEL=$(git -C "$CW" rev-parse HEAD)
curate "$CCUR3" "curated once more" > /dev/null   # origin moves on meanwhile: the copy is apart from it, not ahead
"$B/dispatch" $CB --repo "$T/repo" > /dev/null 2>&1
has "$(clog)" "has diverged from origin (origin never held commit(s) ${CDEL:0:7}" "a deletion made here after the curation: refused, never reset away"
check "$(git -C "$CW" rev-parse HEAD)" "$CDEL" "  the worktree unmoved"
# a dirty copy is never reset
git -C "$CW" reset -q --hard "$CLOC"; echo scratch > "$CW/scratch.txt"
"$B/dispatch" $CB --repo "$T/repo" > /dev/null 2>&1
has "$(clog)" "has diverged from origin (1 uncommitted file(s) in $CW keep it from being reset to origin); not running" "a dirty copy origin holds: refused, the dirt named"
check "$(git -C "$CW" rev-parse HEAD)" "$CLOC" "  the worktree unmoved"
rm -f "$CW/scratch.txt"; git -C "$CW" reset -q --hard "$CCUR3"
# a copy at a tip origin held, whose line the peer's rounds rewrote before its curation and after it: no content test of
# origin's tip holds it, and history does (stalecopy-history, 2026-11-23: trim-node-usage's fix round, four hosts)
printf 'one\ntwo\nthree\nfour\n' > "$CW/w.txt"; git -C "$CW" commit -qam "round A, pushed"; CA=$(git -C "$CW" rev-parse HEAD)
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "+$CA:refs/heads/$CB" > /dev/null 2>&1
git -C "$T/repo" fetch -q origin "+refs/heads/$CB:refs/remotes/origin/$CB"
peer() {   # TREE-OF CONTENT PARENT MESSAGE: a commit made on origin alone, TREE-OF's tree with w.txt as CONTENT; its sha
  GIT_INDEX_FILE="$T/peer.idx" git -C "$T/origin.git" read-tree "$1^{tree}"
  GIT_INDEX_FILE="$T/peer.idx" git -C "$T/origin.git" update-index --add --cacheinfo "100644,$(printf "$2" | git -C "$T/origin.git" hash-object -w --stdin),w.txt"
  git -C "$T/origin.git" -c user.name=t -c user.email=t@t commit-tree "$(GIT_INDEX_FILE="$T/peer.idx" git -C "$T/origin.git" write-tree)" -p "$3" -m "$4"
  rm -f "$T/peer.idx"; }
CPB=$(peer "$CA" 'one\ntwo\nthree\nFOUR\n' "$CA" "round B, the peer's, never fetched here")
CPC=$(peer "$CPB" 'one\ntwo\nthree\nFOUR\n' "$(git -C "$T/repo" rev-parse main)" "curated from round B")
CPL=$(peer "$CPC" 'one\ntwo\nthree\n4\n' "$CPC" "a later round")
git -C "$T/origin.git" update-ref "refs/heads/$CB" "$CPL"
"$B/dispatch" $CB --repo "$T/repo" > /dev/null 2>&1
has "$(clog)" "== $CB reset from ${CA:0:7} to ${CPL:0:7}, origin's tip, a peer's curated rewrite of what it held (origin's branch held ${CA:0:7})" \
  "a copy at a tip origin held, its line rewritten by the peer's rounds before and after the curation: reset"
check "$(git -C "$CW" rev-parse HEAD)" "$CPL" "  the worktree at origin's tip"
check "$(git -C "$T/repo" rev-parse "refs/heads/$CB-local-pre-reset") $(git -C "$T/repo" rev-parse "refs/heads/$CB-local-pre-reset-2") $(git -C "$T/repo" rev-parse --verify --quiet "refs/heads/$CB-local-pre-reset-3")" \
  "$CRAW $CLOC $CA" "  the old tip on <branch>-local-pre-reset-3, the older backups kept"
check "$(python3 "$B/stalecopy.py" judge "$T/repo" "$CA" "$CPL" > /dev/null 2>&1; echo $?)" "3" "  (content alone holds no copy of the rewritten line)"
git -C "$CW" reset -q --hard "$CCUR3"

QUIET=
if part_on 2; then
echo "missing brief"
"$B/dispatch" claude/laptop/2026-10-02-nobrief --repo "$T/repo"
has "$(ls "$HOME"/Library/Logs/claude-weekly/*-dispatch-nobrief.log)" "FAILED: refused for good, no docs/handoff" "no brief is a permanent failure"

echo "a prepared build's brief comes back from its receipt at the fire (overhead-s7 D1-B)"
# build-review prepare curated the brief off the branch and published it; the run stopped before its end, so only
# this worktree's receipt holds the brief: the fire restores it, committed, and reads it
PB=claude/laptop/2026-10-02-prepped
git -C "$T/repo" checkout -q -b $PB main
mkdir -p "$T/repo/docs/handoff"; printf '# prepped brief\n' > "$T/repo/docs/handoff/2026-10-02-prepped.md"
git -C "$T/repo" add docs; git -C "$T/repo" commit -qm "seed: prepped"; PSRC=$(git -C "$T/repo" rev-parse HEAD)
git -C "$T/repo" rm -q docs/handoff/2026-10-02-prepped.md; git -C "$T/repo" commit -qm "Docs: remove the completed build brief"
PTIP=$(git -C "$T/repo" rev-parse HEAD); git -C "$T/repo" checkout -q main
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$PB:refs/heads/$PB" >/dev/null 2>&1
"$B/dispatch" $PB --repo "$T/repo"   # no receipt yet: dispatch makes the worktree, and nothing restores the brief
PL=$(ls "$HOME"/Library/Logs/claude-weekly/*-dispatch-prepped.log)
has "$PL" "FAILED: refused for good, no docs/handoff/<YYYY-MM-DD>-prepped.md on $PB" "  no receipt: the fire refuses permanently"
WP=$(git -C "$T/repo" worktree list --porcelain | sed -n 's/^worktree \(.*prepped\)$/\1/p')
PG="$(git -C "$WP" rev-parse --absolute-git-dir)/claude"; mkdir -p "$PG"
prep_receipt() {   # INTENT: a published receipt, as landingready.prepare writes it
  printf '{"branch": "%s", "tip": "%s", "raw": "%s", "brief_tip": "%s", "brief_path": "docs/handoff/2026-10-02-prepped.md", "intent": "%s", "phase": "published"}\n' \
    "$PB" "$PTIP" "$PSRC" "$PSRC" "$1" > "$PG/landing-ready.json"
}
printf '{"branch": "%s", "tip": "%s", "raw": "%s", "brief_tip": "%s", "brief_path": "docs/handoff/2026-10-02-prepped.md", "intent": "x", "phase": "published"}\n' \
  "$PB" "$PTIP" 1111111111111111111111111111111111111111 1111111111111111111111111111111111111111 > "$PG/landing-ready.json"
"$B/dispatch" $PB --repo "$T/repo"
has "$PL" "and its preparation's evidence could not be read here for now (build-review: brief not restored: the prepared brief's source commit is not on this host); not running" \
  "  a source commit only another host holds: refused for now (host_fail: a claimed entry goes back to the queue), never for good"
check "$(git -C "$WP" rev-parse HEAD)" "$PTIP" "  and commits nothing"
prep_receipt 'Another intent\n'
"$B/dispatch" $PB --repo "$T/repo"
has "$PL" "FAILED: refused for good, no docs/handoff/<YYYY-MM-DD>-prepped.md on $PB, and its preparation's evidence will not restore it (build-review: brief not restored: the prepared brief differs from its source commit); not running" \
  "  a receipt whose intent is not its source's restores nothing, and the fire says why, for good (helm's follow-up spends the retry)"
check "$(git -C "$WP" rev-parse HEAD)" "$PTIP" "  and commits nothing"
prep_receipt '# prepped brief\n'
: > "$T/claude.calls"
"$B/dispatch" $PB --repo "$T/repo"
has "$PL" "== build-review: restored docs/handoff/2026-10-02-prepped.md from the preparation receipt, committed" "  the fire restores the brief from its receipt"
check "$(git -C "$WP" show HEAD:docs/handoff/2026-10-02-prepped.md)" "# prepped brief" "  committed on the branch, as its source had it"
check "$(git -C "$WP" log -1 --format='%(trailers:key=Stood-By,valueonly)' | head -1)" "dispatch fire" "  under an agent trailer"
has "$T/claude.calls" "prepped/docs/handoff/2026-10-02-prepped.md" "  and the run reads it"   # a Mac's porcelain resolves /private

echo "review-vendors: a Claude fire on a vendor landing review brief is refused for good (exit 2)"
# started from a folder holding a top-level handover.py (as a builder could commit to its worktree): dispatch's
# landing_brief never imports the cwd's copy, which would run here and could answer "no landing" to skip the refusal
mkdir -p "$T/lrev-plant"
printf 'open(__file__ + ".ran", "w").close()\ndef landing_review(text):\n    return None\n' > "$T/lrev-plant/handover.py"
LRCB=claude/laptop/2026-10-02-lrev-claude
git -C "$T/repo" checkout -q -b "$LRCB" main
mkdir -p "$T/repo/docs/handoff"
printf '# lrev-claude\n\n## Fix round 2026-12-18\n\nReview: landing codex 1234567890ab\n\nReview whole diff.\n' > "$T/repo/docs/handoff/2026-12-18-lrev-claude.md"
git -C "$T/repo" add docs && git -C "$T/repo" commit -qm "Review: landing round"
git -C "$T/repo" checkout -q main
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$LRCB:refs/heads/$LRCB" >/dev/null 2>&1
: > "$T/claude.calls"
rc=0
(cd "$T/lrev-plant" && DISPATCH_LOG="$T/lrev-claude.log" DISPATCH_LABEL=org.example.claude.dispatch.repo.lrevclaude.209901010410 \
  "$B/dispatch" "$LRCB" --repo "$T/repo" --headless >/dev/null 2>&1) || rc=$?
check "$rc" "2" "  Claude fire on a landing review brief exits 2"
check "$([ -e "$T/lrev-plant/handover.py.ran" ] && echo ran || echo never)" "never" "  the cwd's handover.py never runs"
has "$T/lrev-claude.log" "FAILED: refused for good, docs/handoff/2026-12-18-lrev-claude.md is a vendor landing review round" "  prints FAILED: refused for good"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  and never starts Claude"
# its round ref holds no commit: whether a Redesign? question stands does not read, so the refusal is for now (answer-road-redo S5)
LRREF="$T/repo/.git/refs/build-review/$LRCB"; mkdir -p "$(dirname "$LRREF")"
git -C "$T/repo" mktree </dev/null > "$LRREF"; rc=0
DISPATCH_LOG="$T/lrev-unread.log" DISPATCH_LABEL=org.example.claude.dispatch.repo.lrevclaude.209901010410 \
  "$B/dispatch" "$LRCB" --repo "$T/repo" --headless >/dev/null 2>&1 || rc=$?
check "$rc $(wc -c < "$T/claude.calls" | tr -d ' ')" "1 0" "  an unread round ref: exit 1, Claude never started"
has "$T/lrev-unread.log" "could not tell whether a question for a Claude run stands on the vendor landing review round" "  refused for now, never for good"
rm -f "$LRREF"

echo "landing-review-edges: a Claude fire on a brief that is not valid UTF-8 is refused, and the refusal names that cause"
LRLB=claude/laptop/2026-10-02-lrev-latin
git -C "$T/repo" checkout -q -b "$LRLB" main; mkdir -p "$T/repo/docs/handoff"
printf '# lrev-latin\n\nA plain brief.\n' > "$T/repo/docs/handoff/2026-12-18-lrev-latin.md"
git -C "$T/repo" add docs && git -C "$T/repo" commit -qm "A brief"; lrlb0=$(git -C "$T/repo" rev-parse HEAD)
printf '# lrev-latin\n\nA plain caf\351 brief.\n' > "$T/repo/docs/handoff/2026-12-18-lrev-latin.md"
git -C "$T/repo" commit -qam "A Latin-1 brief"; git -C "$T/repo" checkout -q main
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$LRLB:refs/heads/$LRLB" >/dev/null 2>&1
# this checkout's branch is one commit behind origin's, so the brief read before the fire (its needs: line) is the good
# one, and the bad bytes are met on the tip the fire brings in: a brief already bad here is refused sooner (test_queue)
git -C "$T/repo" update-ref "refs/heads/$LRLB" "$lrlb0"
mkdir -p "$T/peer/bin"; printf '#!/bin/sh\n[ "$1" = stored ] && echo 0\nexit 0\n' > "$T/peer/bin/ask"; chmod +x "$T/peer/bin/ask"   # a store that answers: none waits
lrlbfire() {
  : > "$T/claude.calls"; rc=0
  DISPATCH_LOG="$T/lrev-latin.log" DISPATCH_LABEL=org.example.claude.dispatch.repo.lrevlatin.209901010411 \
    "$B/dispatch" "$LRLB" --repo "$T/repo" --headless >/dev/null 2>&1 || rc=$?
}
printf '#!/bin/sh\nexit 4\n' > "$T/peer/bin/ask"; lrlbfire
check "$rc $(wc -c < "$T/claude.calls" | tr -d ' ')" "2 0" "  exit 2, Claude never started: an answer store that does not read is no exception to wait on (answer-road-redo S3)"
has "$T/lrev-latin.log" "FAILED: refused for good, docs/handoff/2026-12-18-lrev-latin.md is not valid UTF-8" "  its words name the encoding, and that no other try helps"
rm -f "$T/peer/bin/ask"

# the reader itself (the second fix review, items 3 and 4): exit 0 a landing round, 1 not one, 3 could not tell (4: not UTF-8), which
# both callers read as a landing round. `python3 -I`: neither a removed cwd (os.getcwd raised, read as "not one") nor
# an inherited PYTHONPATH naming a builder's folder (its json.py and sitecustomize.py) reaches the answer
echo "review-vendors: landing_brief answers 0/1/3/4 and reads no cwd, PYTHONPATH or removed folder"
mkdir -p "$T/lrev-reader/plant" "$T/lrev-reader/gone"
printf 'open(__file__ + ".ran", "w").close()\n' > "$T/lrev-reader/plant/json.py"
printf 'open(__file__ + ".ran", "w").close()\n' > "$T/lrev-reader/plant/sitecustomize.py"
printf '# r\n\n## Fix round 2026-12-18\n\nReview: landing codex 1234567890ab\n' > "$T/lrev-reader/land.md"
printf '# r\n\nA plain build brief.\n' > "$T/lrev-reader/plain.md"
printf '# r\n\nA plain caf\351 brief.\n' > "$T/lrev-reader/latin.md"   # one Latin-1 byte: not valid UTF-8
printf '# r\n\nA caf\351.\n\n## Fix round 2026-12-18\n\nReview: landing codex 1234567890ab\n' > "$T/lrev-reader/latin-land.md"
lrev_rc=$( (here="$(cd "$B/.." && pwd)"; eval "$(sed -n '/^landing_brief() {/,/^}/p' "$B/dispatch")"
  landing_brief "$T/lrev-reader/land.md"; printf '%s' "$?"
  landing_brief "$T/lrev-reader/plain.md"; printf ' %s' "$?"
  landing_brief "$T/lrev-reader/absent.md"; printf ' %s' "$?"
  landing_brief "$T/lrev-reader/latin.md"; printf ' %s' "$?"
  landing_brief "$T/lrev-reader/latin-land.md"; printf ' %s' "$?"
  cd "$T/lrev-reader/plant" && PYTHONPATH=. landing_brief "$T/lrev-reader/plain.md"; printf ' %s' "$?"
  cd "$T/lrev-reader/gone" && rmdir "$T/lrev-reader/gone" && { landing_brief "$T/lrev-reader/land.md"; printf ' %s' "$?"
    landing_brief "$T/lrev-reader/plain.md"; printf ' %s' "$?"; }) 2>/dev/null)
check "$lrev_rc" "0 1 3 4 4 1 0 1" "  landing 0, plain 1, unreadable 3; not valid UTF-8 4, plain or landing (its other readers are strict); PYTHONPATH=. plain 1; a removed cwd still 0 and 1"
check "$(ls "$T/lrev-reader/plant" | grep -c '\.ran$')" "0" "  neither the planted json.py nor sitecustomize.py runs"

echo "check-inline-isolated: prepared_stays counts a read that fails as prepared, build-review's sys.exit(2) included"
mkdir -p "$T/lrev-reader/nogit"
pstays=$( (here="$(cd "$B/.." && pwd)"; eval "$(sed -n '/^prepared_stays() {/,/^}/p' "$B/dispatch")"
  wt="$T/lrev-reader/nogit"; prepared_stays; printf '%s' "$?"
  wt="$T/repo"; prepared_stays; printf ' %s' "$?"
  here="$T/lrev-reader/nogit"; prepared_stays; printf ' %s' "$?") 2>/dev/null)
check "$pstays" "0 1 0" "  a folder that is no checkout 0, a checkout with no preparation 1, a handover that does not import 0"

echo "check-inline-isolated: claude_excepted tells no exception from one it could not read"
cat > "$T/lrev-reader/review.py" <<'PY'
import os, sys
rc, out = os.environ["RV_" + sys.argv[1].upper()].split(":", 1)
print(out, end="")
sys.exit(int(rc))
PY
# lexc <hit> <stands> [<landing_brief's exit>]: claude_excepted's answer, its readers stood in
lexc() {
  (eval "$(sed -n '/^claude_excepted() {/,/^}/p' "$B/dispatch")"
   p_review="$T/lrev-reader/review.py"; wt=x; repo=x; branch=x
   export RV_HIT="$1" RV_STANDS="$2"; claude_excepted "${3:-3}"; printf '%s' "$?")
}
check "$(lexc 3: 3:) $(lexc 0:h 3:) $(lexc 3: 0:D1)" "1 0 0" "  none 1; a hit or a park answer 0"
check "$(lexc "0:h
vendor: land docs/p.md D2" 3:) $(lexc "0:h
vendor: continue docs/p.md D2" 3:) $(lexc "0:h
road: split" 3:) $(lexc "0:h
vendor: unwritten" 3:) $(lexc "0:h
open for the owner: docs/p.md D2" 3:)" "1 1 1 0 0" "  vendor-handled hit (land/continue/split) is no Claude exception; unwritten or open owner hit is"
check "$(lexc 2: 3:) $(lexc 3: 2:)" "2 2" "  a round ref or a standing item that does not read: 2"
check "$(lexc 3: 1: 4) $(lexc 3: 1: 3)" "1 2" "  a brief that is not valid UTF-8 (4): stands, which crashes on one, is not asked"

echo "review-vendors: Claude fire on a landing review brief is allowed when a standing Redesign? hit requires Claude"
lr_tree=$(git -C "$T/repo" mktree </dev/null)
lr_hit=$(printf 'Review round 3 — found 2, fixed 0, left 2, check green\n\nBuild-review: round 3 found=2 fixed=0 left=2 check=green added=10 source=build session=s1 tip=1234567890ab armed=A road=ask\n' | git -C "$T/repo" commit-tree "$lr_tree")
git -C "$T/repo" update-ref "refs/build-review/$LRCB" "$lr_hit"
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "refs/build-review/$LRCB:refs/build-review/$LRCB" >/dev/null 2>&1
: > "$T/claude.calls"
rc=0
DISPATCH_LOG="$T/lrev-claude-hit.log" DISPATCH_LABEL=org.example.claude.dispatch.repo.lrevclaudehit.209901010411 \
  "$B/dispatch" "$LRCB" --repo "$T/repo" --headless >/dev/null 2>&1 || rc=$?
check "$rc" "0" "  Claude fire on a landing review brief with a standing armed hit exits 0"
hasnt "$T/lrev-claude-hit.log" "FAILED: refused for good" "  no refusal when a Redesign? hit stands"
has "$T/claude.calls" "lrev-claude/docs/handoff/2026-12-18-lrev-claude.md" "  starts Claude for the standing Redesign? hit"

echo "review-vendors: draw-override=claude keeps landing review pre-flight exit 3 on vendor wait"
LRCB2=claude/laptop/2026-10-02-lrev-ov
git -C "$T/repo" checkout -q -b "$LRCB2" main
mkdir -p "$T/repo/docs/handoff"
printf '# lrev-ov\n\n## Fix round 2026-12-18\n\nReview: landing codex 1234567890ab\n\nReview whole diff.\n' > "$T/repo/docs/handoff/2026-12-18-lrev-ov.md"
git -C "$T/repo" add docs && git -C "$T/repo" commit -qm "Review: landing ov"
git -C "$T/repo" checkout -q main
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$LRCB2:refs/heads/$LRCB2" >/dev/null 2>&1
printf 'claude\n' > "$(cfg_own wharf-runs/draw-override)"
# The vendor fence passes before run-vendor's own pre-flight is asked: a registry whose one scope takes the fixture repo
# and rotates (the core's scope_rotates; without one the fence refuses for good, exit 2, and the road below is never
# met). Pre-flight then exits 3 for a host reason, no codex builder user here (vendorlib's _preflight: this suite's
# config has no wharf-runs/only), which is the exit-3 road the landing_brief clause keeps on the vendor wait.
printf '{"repos": {}, "scopes": {"lrev-open": {"repos": ["*"], "rotation": true}}}\n' > "$T/lrev-ov-reg.json"
: > "$T/claude.calls"
rc=0
CLAUDE_REPOS_JSON="$T/lrev-ov-reg.json" DISPATCH_LOG="$T/lrev-ov.log" DISPATCH_LABEL=org.example.claude.dispatch.repo.lrevov.209901010412 \
  "$B/dispatch" "$LRCB2" --repo "$T/repo" --harness codex --headless >/dev/null 2>&1 || rc=$?
rm -f "$(cfg_own wharf-runs/draw-override)"
check "$rc" "1" "  --harness codex landing review with draw-override=claude waits on pre-flight exit 3 (exit 1, not 2)"
has "$T/lrev-ov.log" "vendor pre-flight failed (vendor pre-flight fallback: no codex builder user configured here" \
  "  pre-flight's exit 3 is a host reason, not the fence"
has "$T/lrev-ov.log" "the draw stands" "  stays on the vendor wait road"
hasnt "$T/lrev-ov.log" "FAILED: refused for good" "  never falls back to Claude and fails for good"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  never starts Claude"

fi
# ---- part 1: next: a finished step starts the next one itself
if part_on 1; then
echo "a Cap park branch draws no arm and keeps no inherited arm"
CAPBR=claude/laptop/2026-10-02-cap-arm
git -C "$T/repo" checkout -q -b "$CAPBR" main
mkdir -p "$T/repo/docs/handoff"
cat > "$T/repo/docs/handoff/2026-10-02-cap-arm.md" <<'EOF'
Tier: worker

- **D1 — Cap park: cap-arm's review stopped at its cap.**
  - A — Continue.
  - ➤ Answer:
EOF
git -C "$T/repo" add docs; git -C "$T/repo" commit -qm "seed: cap arm"
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$CAPBR:refs/heads/$CAPBR" >/dev/null 2>&1
git -C "$T/repo" checkout -q main
echo "until $FUT" > "$(cfg_own wharf-runs/builder-rotation)"
cat > "$T/cap-launchctl" <<'EOF'
#!/bin/sh
if [ "$1" = bootstrap ]; then printf '== now dispatch %s (opus high) in repo\n' "$CAP_BRANCH" >> "$DISPATCH_LOG"; fi
exit 0
EOF
chmod +x "$T/cap-launchctl"
for caproad in draw kept next; do
  capenv=(DISPATCH_COIN=3); capargs=(--at "@$EP")
  if [ "$caproad" != draw ]; then capenv+=("DISPATCH_ARM=gpt-big:3:$FUT:0" DISPATCH_ARM_STEP=kept:s-cap); fi
  if [ "$caproad" = next ]; then
    capargs=(--next)
    capenv+=("DISPATCH_LAUNCHCTL=$T/cap-launchctl" "DISPATCH_LOG=$T/cap-next.log" "CAP_BRANCH=$CAPBR"
      DISPATCH_NEXT_SETTLE=0 DISPATCH_NEXT_WAIT=0 DISPATCH_NEXT_DELAY=65)
  fi
  env -u DISPATCH_LABEL "${capenv[@]}" "$B/dispatch" "$CAPBR" --repo "$T/repo" --on here "${capargs[@]}" > "$T/cap-arm.out" 2>&1
  check "$?" 0 "  $caproad: dispatch succeeds"
  has "$T/cap-arm.out" "no arm: a Cap park item stands" "  $caproad: the branch state prevents a draw or kept arm"
  hasnt "$T/cap-arm.out" "would run_vendor" "  $caproad: no vendor fire"
  CAPPL=$(ls "$HOME"/.local/state/wharf-runs/jobs/*cap-arm.*.plist | head -1)
  check "$(python3 -c 'import plistlib, sys; e = plistlib.load(open(sys.argv[1], "rb"))["EnvironmentVariables"]; print(e.get("DISPATCH_ARM"), e.get("DISPATCH_ARM_STEP"))' "$CAPPL")" \
    "None None" "  $caproad: the scheduled job carries neither arm nor step"
  rm -f "$CAPPL"
done
# answered A (one more fix round), by a commit with no agent trailer: run-vendor's pre-flight builds it on a vendor
# (its pre-flight, 2026-12-16), so dispatch keeps the draw (stands --vendor; vendor-preflight-loop's landing review)
git -C "$T/repo" checkout -q "$CAPBR"
cat > "$T/repo/docs/handoff/2026-10-02-cap-arm.md" <<'EOF'
Tier: worker

- **D1 — Cap park: cap-arm's review stopped at its cap.**
  - A — One more fix round.
  - B — Split and redo.
  - C — Stop here.
  - ➤ Answer:
  A
EOF
git -C "$T/repo" commit -qam "answer"
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$CAPBR:refs/heads/$CAPBR" >/dev/null 2>&1
git -C "$T/repo" checkout -q main
env -u DISPATCH_LABEL DISPATCH_COIN=3 "DISPATCH_ARM=gpt-big:3:$FUT:0" DISPATCH_ARM_STEP=kept:s-cap \
  "$B/dispatch" "$CAPBR" --repo "$T/repo" --on here --at "@$EP" > "$T/cap-arm.out" 2>&1
check "$?" 0 "  answered A: dispatch succeeds"
# the question alone is judged here: whether the kept word then fits this worker brief's size is arm_keep_gpt's, as on
# any branch with no question (test_build_review.sh holds stands --vendor's verdicts)
hasnt "$T/cap-arm.out" "no arm: a Cap park item stands" "  answered A: no question drops the arm, its fix round may run on a vendor"
CAPPL=$(ls "$HOME"/.local/state/wharf-runs/jobs/*cap-arm.*.plist | head -1); rm -f "$CAPPL"
# a round ref that holds no commit: whether a question stands does not read, which is never "no question" (S5)
CAPREF="$T/repo/.git/refs/build-review/$CAPBR"; mkdir -p "$(dirname "$CAPREF")"
git -C "$T/repo" mktree </dev/null > "$CAPREF"
env -u DISPATCH_LABEL DISPATCH_COIN=3 "DISPATCH_ARM=gpt-big:3:$FUT:0" DISPATCH_ARM_STEP=kept:s-cap \
  "$B/dispatch" "$CAPBR" --repo "$T/repo" --on here --at "@$EP" > "$T/cap-arm.out" 2>&1
check "$?" 0 "  the branch's round ref does not read: dispatch succeeds"
has "$T/cap-arm.out" "no arm: whether a question for the owner stands on the branch does not read" "  and keeps no arm on an unread answer"
CAPPL=$(ls "$HOME"/.local/state/wharf-runs/jobs/*cap-arm.*.plist | head -1); rm -f "$CAPPL" "$CAPREF"
rm -f "$(cfg_own wharf-runs/builder-rotation)"
echo "next: a finished step starts the next one itself"
fi
NB=claude/laptop/2026-10-04-step
git -C "$T/repo" worktree add -q -b $NB "$T/repo/.claude/worktrees/step" main
W="$T/repo/.claude/worktrees/step"; O="$(git -C "$W" rev-parse --absolute-git-dir)/claude/owner.json"
mkdir -p "$W/docs/handoff" "$(dirname "$O")"; echo "# step 2 brief" > "$W/docs/handoff/2026-10-04-step.md"
git -C "$W" add docs; git -C "$W" commit -qm "step 1 built; step 2 brief"
# the fired run, as far as --next can see it: its header (and maybe a failure) in the log
cat > "$T/launchctl-fire" <<EOF
#!/bin/sh
echo "\$*" >> "$T/calls"
case "\$1" in bootstrap) [ -n "\${FIRE:-}" ] && printf '== now dispatch $NB (opus high) in repo\n%s' "\$FIRE" >> "\$DISPATCH_LOG";; esac
exit 0
EOF
chmod +x "$T/launchctl-fire"
nx() { DISPATCH_LAUNCHCTL="$T/launchctl-fire" DISPATCH_LOG="$HOME/next.log" DISPATCH_NEXT_DELAY=65 DISPATCH_NEXT_SETTLE=0 DISPATCH_NEXT_WAIT=0 \
       CLAUDE_CODE_SESSION_ID=sess-A "$B/dispatch" $NB --repo "$T/repo" --next "$@"; }
own() { printf '{"session": "%s", "branch": "%s", "seen": %s}' "$1" $NB "$(date +%s)" > "$O"; }
if part_on 1; then
echo dirt > "$W/scratch"; own sess-A
nx > "$T/out" 2>&1; check "$?" "2" "a dirty worktree is refused"
check "$([ -f "$O" ] && echo kept || echo gone)" "kept" "  and its lock is left alone"
rm "$W/scratch"; own sess-B
nx > "$T/out" 2>&1; check "$?" "2" "a worktree another live session holds is refused"
has "$T/out" "held by session sess-B" "  naming that session"
own sess-A; rm -f "$HOME/next.log"
FIRE="" nx > "$T/out" 2>&1; check "$?" "1" "no run header in the log is a failure, not a claim"
grep -q "No such file" "$T/out"; check "$?" "1" "  a log not written yet is no error"
has "$T/out" "NOT STARTED" "  said as such"
own sess-A
FIRE="FAILED: worktree" nx > "$T/out" 2>&1; check "$?" "1" "a run that failed at once is reported"
own sess-A
FIRE="17:50:01 waiting for the run of step started 17:40" nx > "$T/out" 2>&1; check "$?" "0" "a step scheduled from inside the run before it…"
has "$T/out" "queued: the next run of $NB" "  …is reported queued behind it, not started"
printf '{"session": "sess-B", "branch": "%s", "seen": %s, "handover": %s}' $NB "$(date +%s)" "$(date +%s)" > "$O"
FIRE=" " nx > "$T/out" 2>&1; check "$?" "0" "a lock handed over (pickup next) is free"
printf '{"session": "sess-A", "branch": "%s", "seen": %s, "handover": %s}' $NB "$(date +%s)" "$(date +%s)" > "$O"
FIRE=" " nx > "$T/out" 2>&1; check "$?" "2" "a lock THIS session handed to a tab: refused"
has "$T/out" "one hand-over per step" "  saying why"
# seed-lock-handover (2026-11-22): a skipper rebased eight seeds, each in its own worktree, and put each with a plain
# `dispatch <branch> --pin here`; the first run claimed found owner.json naming the skipper, unmarked, and checkpoint
# refused its every write for 2 h. Every put, not only --next, hands the caller's own lock to the run
echo "a put that is no --next, of a branch whose worktree lock is the caller's: marked handed over before the put"
lockof() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("session"), bool(d.get("handover")))' "$O"; }
op() { CLAUDE_CODE_SESSION_ID=sess-A "$B/dispatch" $NB --repo "$T/repo" --at "$FUT 04:10" "$@"; }
own sess-A
op --dry-run > "$T/out" 2>&1; check "$?" "0" "--dry-run…"
has "$T/out" "would mark this session's lock on " "  …says it would mark the caller's lock"
check "$(lockof)" "sess-A False" "  …and marks nothing"
op > "$T/out" 2>&1; check "$?" "0" "a one-shot put from the session that holds the branch's worktree…"
check "$(lockof)" "sess-A True" "  …marks its lock handed over, so the run's first write there takes it (checkpoint's held_by_other)"
has "$T/out" "lock handed over: this session's lock on " "  …said in one line"
has "$T/out" "worktrees/step is marked" "  …naming the worktree"
has "$T/out" "leave that worktree now (ExitWorktree, keep): a prompt typed there takes the lock back" "  …and telling the caller to leave it"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist
op > "$T/out" 2>&1; check "$?:$(lockof)" "0:sess-A True" "  a lock marked already: left marked…"
hasnt "$T/out" "lock handed over" "  …and nothing said"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist
printf '#!/bin/sh\necho "$*" >> "%s/calls"\ncase "$1" in bootstrap) exit 5;; esac\nexit 0\n' "$T" > "$T/launchctl-nobs"; chmod +x "$T/launchctl-nobs"
own sess-A
DISPATCH_LAUNCHCTL="$T/launchctl-nobs" op > "$T/out" 2>&1; check "$?" "1" "a put launchd refuses…"
check "$(lockof)" "sess-A False" "  …takes the mark back: no run comes, and the worktree stays the caller's"
has "$T/out" "lock taken back: the put was refused" "  …said"
check "$(rcpt "$HOME"/Library/Logs/claude-weekly/x 2)" "attempt failed:detach:load 1" "  …and its receipts: a job that never loaded (S18)"
# a stale lock (idle past the TTL, holding nobody out) stays stale through the mark and its undo (round 2's review)
printf '{"session": "sess-A", "branch": "%s", "seen": 1000}' $NB > "$O"
DISPATCH_LAUNCHCTL="$T/launchctl-nobs" op > "$T/out" 2>&1
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("seen"), bool(d.get("handover")))' "$O")" "1000 False" \
  "  a refused put of a branch whose lock is stale: taken back with its seen kept, never a fresh lock that holds runs out"
# a hard pin to another host with --fallback here runs here once that host does not answer: marked too (round 1's review).
# Through the projects folder's link to the repo: a peer's road needs a repo under it
own sess-A; : > "$T/ssh.calls"
CLAUDE_CODE_SESSION_ID=sess-A STUB_PROBE_RC=255 "$B/dispatch" $NB --repo "$HOME/projects/other" --pin buildbox --why "physical: the usb key" --fallback here > "$T/out" 2>&1
check "$?:$(lockof)" "0:sess-A True" "a --pin elsewhere --fallback here put, that host unreachable: run here, the caller's lock marked"
has "$T/out" "scheduling it on this Mac instead" "  …the fallback taken"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.*.step.*.plist
own sess-A
CLAUDE_CODE_SESSION_ID=sess-A "$B/dispatch" $NB --repo "$HOME/projects/other" --pin buildbox --why "physical: the usb key" > "$T/out" 2>&1
check "$?:$(lockof)" "0:sess-A False" "  a hard pin to another host with no fallback: scheduled there, its run never comes here, the lock untouched"
own sess-A
CLAUDE_CODE_SESSION_ID=sess-A "$B/dispatch" $NB --repo "$HOME/projects/other" --pin buildbox --why "physical: the usb key" --fallback here > "$T/out" 2>&1
check "$?:$(lockof)" "0:sess-A False" "  a hard pin with --fallback here that the host took: the mark taken back…"
has "$T/out" "lock taken back: the run is pinned to buildbox, never here" "  …saying why, never \"refused\""
own sess-B
op > "$T/out" 2>&1; check "$?:$(lockof)" "0:sess-B False" "a put while another session holds the worktree: that lock is never touched…"
hasnt "$T/out" "lock handed over" "  …nor anything said of it"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist
# the next step on the peer: scheduled over ssh, confirmed from the peer's log over ssh
cat > "$T/ssh-next" <<EOF
#!/bin/sh
echo "ssh \$*" >> "$T/ssh.calls"
case "\$*" in *"tail -c"*) printf '== now dispatch $NB (opus high) in repo\n';; *"wc -c"*) echo 0;; esac
exit 0
EOF
chmod +x "$T/ssh-next"
own sess-A; : > "$T/ssh.calls"
DISPATCH_SSH="$T/ssh-next" STUB_WHICH=acct-c DISPATCH_ACCOUNT="$T/acct" nx --repo "$HOME/projects/other" --on buildbox > "$T/out" 2>&1; check "$?" "0" "--next --on buildbox: scheduled there…"
has "$T/ssh.calls" "DISPATCH_LOG=\$HOME/Library/Logs/claude-weekly/" "  its log named for the peer"
has "$T/out" "started on buildbox: claude is running $NB (opus high); ssh buildbox-ssh dispatch --status" "  …and confirmed from the peer's log with peer status lookup"
hasnt "$T/out" "in screen " "  …never guesses an attach screen name for a peer"
# delayed header + another repo's interleaved session line on a peer with a different directory/OS
cat > "$T/ssh-interleave" <<EOF
#!/bin/sh
echo "ssh \$*" >> "$T/ssh.calls"
case "\$*" in
  *"wc -c"*) echo 0;;
  *"tail -c"*)
    n=\$(cat "$T/ssh-int.n" 2>/dev/null || echo 0); echo \$((n + 1)) > "$T/ssh-int.n"
    if [ "\$n" = 0 ]; then
      printf '== claude 99, session 11111111-1111-1111-1111-111111111111, screen run-other-repo-step, name "build-step"; state /var/other\n'
    else
      printf '== claude 99, session 11111111-1111-1111-1111-111111111111, screen run-other-repo-step, name "build-step"; state /var/other\n'
      printf '== now dispatch $NB (opus high) in /srv/linux/other-checkout\n'
    fi;;
esac
exit 0
EOF
chmod +x "$T/ssh-interleave"; rm -f "$T/ssh-int.n"
own sess-A
DISPATCH_SSH="$T/ssh-interleave" DISPATCH_LAUNCHCTL="$T/launchctl-fire" DISPATCH_LOG="$HOME/next.log" \
  DISPATCH_NEXT_DELAY=65 DISPATCH_NEXT_SETTLE=0 DISPATCH_NEXT_WAIT=5 STUB_WHICH=acct-c DISPATCH_ACCOUNT="$T/acct" \
  CLAUDE_CODE_SESSION_ID=sess-A "$B/dispatch" $NB --repo "$HOME/projects/other" --next --on buildbox > "$T/out" 2>&1
check "$?" "0" "peer confirm with delayed header and another repo's interleaved session line"
has "$T/out" "started on buildbox: claude is running $NB (opus high); ssh buildbox-ssh dispatch --status" "  directs to peer dispatch --status"
hasnt "$T/out" "in screen " "  no guessed in screen clause"
hasnt "$T/out" "run-other-repo-step" "  never picks up interleaved repo's screen token"
check "$(grep -c -- '--account' "$T/ssh.calls")" "0" "  the peer picks the login at fire time (this session's may not be set up there)"
printf '#!/bin/sh\necho "ssh $*" >> "%s/ssh.calls"\ncase "$*" in *"wc -c"*) echo 0;; esac\nexit 0\n' "$T" > "$T/ssh-quiet"; chmod +x "$T/ssh-quiet"
own sess-A; : > "$T/ssh.calls"
STUB_PROBE_RC=255 DISPATCH_LABEL= DISPATCH_DEFAULT_ON=buildbox FIRE=" " DISPATCH_HOST=laptop nx --repo "$HOME/projects/other" > "$T/out" 2>&1; check "$?" "0" "--next with no host, the dispatch host unreachable…"
has "$T/out" "scheduling it on this Mac instead" "  …runs here"
has "$T/out" "started: claude is running $NB" "  …confirmed from this Mac's log"
own sess-A
DISPATCH_SSH="$T/ssh-quiet" nx --repo "$HOME/projects/other" --on buildbox > "$T/out" 2>&1; check "$?" "1" "  no header in the peer's log: a failure, not a claim"
has "$T/out" "NOT STARTED on buildbox" "  saying where"
own sess-A
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist
: > "$T/acct.calls"
next_rc=0
FIRE=" " STUB_WHICH=acct-c DISPATCH_ACCOUNT="$T/acct" nx > "$T/out" 2>&1 || { next_rc=$?; cat "$T/out"; }
check "$next_rc" "0" "--next from a session on acct-c…"
grep -l "<string>--account</string>" "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist >/dev/null 2>&1; check "$?" "1" "  …inherits no login: the fire-time walk picks"
check "$(grep -c 'account which' "$T/acct.calls")" "0" "  …never asks account which"
own sess-A
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist
FIRE=" " STUB_WHICH=acct-c STUB_LIMITS=lends DISPATCH_ACCOUNT="$T/acct" nx --account-why "test: exercise the named login" --account acct-c > "$T/out" 2>&1; check "$?" "0" "--next --account-why '…' --account acct-c typed…"
grep -l "<string>--account</string><string>acct-c</string>" "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist >/dev/null 2>&1; check "$?" "0" "  …rides as typed"
own sess-A
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist
FIRE=" " STUB_WHICH=acct-c DISPATCH_PIN=bound DISPATCH_ACCOUNT="$T/acct" nx > "$T/out" 2>&1; check "$?" "0" "--next from a bound run (DISPATCH_PIN)…"
grep -l "<string>--account</string>" "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist >/dev/null 2>&1; check "$?" "1" "  …does not inherit bound: bound stays only where typed"
own sess-A
# a next step whose brief names a Fable tier inherits no login: the fire-time room pick chooses one (S6's landing review)
printf '# step 2 brief\nTier: principal-architect\n' > "$W/docs/handoff/2026-10-04-step.md"; git -C "$W" commit -qam "step 2 is principal"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist
FIRE=" " STUB_WHICH=acct-p DISPATCH_ACCOUNT="$T/acct" nx > "$T/out" 2>&1; check "$?" "0" "--next into a principal-architect step from a session on acct-p…"
grep -l "<string>--account</string><string>acct-p</string>" "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.*.plist >/dev/null 2>&1; check "$?" "1" "  …does not inherit acct-p: the fire-time pick --room fable chooses"
echo "# step 2 brief" > "$W/docs/handoff/2026-10-04-step.md"; git -C "$W" commit -qam "step 2 back to plain"
own sess-A
FIRE=" " CLAUDE_UNATTENDED=dispatch DISPATCH_BRIEF=$(git -C "$W" rev-parse HEAD:docs/handoff/2026-10-04-step.md) nx > "$T/out" 2>&1
check "$?" "2" "an unattended run's --next on the brief it started from, unchanged: refused"
has "$T/out" "is the brief this run started from" "  saying why"
own sess-A
FIRE=" " CLAUDE_UNATTENDED=run-seed RUN_SEED_BRIEF=$(git -C "$W" rev-parse HEAD:docs/handoff/2026-10-04-step.md) nx > "$T/out" 2>&1
check "$?" "2" "  RUN_SEED_BRIEF (a run started before the rename) is the same guard"
# rabbit-holes S3 (D3-A): a next step whose `after:` names an answer that picks no listed option waits for the
# owner's new Answer or a Design-pass commit, never a run: --next refuses it, naming the step and the item
mkdir -p "$W/docs"
printf '%s\n' '# Roads (design, 2026-11-03)' '' '- **D1 — which road**' '  - A — one road' '  - B — another road' '' \
  '  Reversible: yes' '' '  ➤ Recommended: A' '' '  ➤ Answer:' '  none of these, a third road' '' '## Action plan' '' \
  '- **S1 — build it** — the work · session `worker` · after: D1 · status: not started' > "$W/docs/roads.md"
git -C "$W" add docs/roads.md; git -C "$W" commit -qm "the owner's answer to D1"
printf '# step 3 brief\nSteps: S1 of docs/roads.md\n' > "$W/docs/handoff/2026-10-04-step.md"; git -C "$W" commit -qam "step 3 waits on D1"
own sess-A
FIRE=" " nx > "$T/out" 2>&1; check "$?" "2" "--next into a step held on a no-pick answer: refused (rabbit-holes S3)"
has "$T/out" "next step is held —" "  saying so"
hasnt "$T/out" "refused for good" "  never for good: a new answer releases it (round 3)"
has "$T/out" "docs/roads.md S1 waits on D1" "  naming the step and the item"
has "$T/out" "relay that doc and item with bin/ask relay and end on the line it prints" "  and tells the run to relay it with bin/ask relay (rabbit-holes S5)"
has "$T/out" "where relay refuses it or the doc is not in this worktree, end with the WAITING line naming that doc and item" "  …and to end on the WAITING line where relay cannot take it (round 2's review)"
# rabbit-holes S5: on the fire path, an unstarted Seed: commit's .save releases keel held when it picks and refuses when it picks none
S5BASE=$(git -C "$W" rev-parse HEAD)
for kind in none pick; do
  S5BR="claude/laptop/2026-10-04-s5f$kind"
  git -C "$W" checkout -q -b "$S5BR" "$S5BASE"
  git -C "$W" rm -qf docs/handoff/2026-10-04-step.md
  mkdir -p "$W/docs/handoff"
  printf '# s5 fire\nSteps: S1 of docs/roads.md\n' > "$W/docs/handoff/2026-10-04-s5f$kind.md"
  ans="still neither"; [ "$kind" = pick ] && ans="B"
  printf '{"rel": "docs/roads.md", "saves": [{"seq": 1, "at": "2026-11-05T12:00:00Z", "from": "acct-owner", "data": {"items": {"D1": "%s"}}}]}\n' "$ans" > "$W/docs/handoff/2026-10-04-s5f$kind.save"
  git -C "$W" add "docs/handoff/2026-10-04-s5f$kind.md" "docs/handoff/2026-10-04-s5f$kind.save"
  git -C "$W" commit -qm "Seed: s5f$kind" -m "Prompt:
> build S1" -m "Seeded-By: repo/shell on laptop"
  git -C "$W" send-pack "$T/origin.git" "$S5BR:refs/heads/$S5BR" >/dev/null 2>&1
done
git -C "$W" checkout -q "$NB"
"$B/dispatch" claude/laptop/2026-10-04-s5fnone --repo "$T/repo" --at "$FUT 04:10" >/dev/null
P=$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.s5fnone.[0-9]*.plist 2>/dev/null | head -1); PL=$(basename "$P" .plist)
DISPATCH_LOG="$T/s5fnone.log" DISPATCH_LABEL=$PL "$B/dispatch" claude/laptop/2026-10-04-s5fnone --repo "$T/repo" --headless > "$T/s5fnone.out" 2>&1; check "$?" "1" "S5 fire path: a Seed: .save picking none is refused"
has "$T/s5fnone.log" "FAILED: refused for good, a step held on an answer that picks no listed option" "  …refused for good on fire"
rm_own "$P" "$(dirname "$W")/s5fnone"
"$B/dispatch" claude/laptop/2026-10-04-s5fpick --repo "$T/repo" --at "$FUT 04:10" >/dev/null
P=$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.s5fpick.[0-9]*.plist 2>/dev/null | head -1); PL=$(basename "$P" .plist)
: > "$T/claude.calls"
DISPATCH_LOG="$T/s5fpick.log" DISPATCH_LABEL=$PL "$B/dispatch" claude/laptop/2026-10-04-s5fpick --repo "$T/repo" --headless > "$T/s5fpick.out" 2>&1; check "$?" "0" "S5 fire path: a Seed: .save picking B releases keel held and fires"
has "$T/claude.calls" "s5fpick" "  …claude started on the seeded branch"
rm_own "$P" "$(dirname "$W")/s5fpick"
echo "# step 2 brief" > "$W/docs/handoff/2026-10-04-step.md"; git -C "$W" commit -qam "step 2 back to plain"
# confidential-reach S6's landing review: the spawned run's own --next, its next brief written the same day
# over the reviewed path (the S6 block's sameday seed), is judged by the seed's brief and goes on
SDB=claude/laptop/2026-10-02-sameday; WSD="$(dirname "$WTS")/sameday"; OSD="$(git -C "$WSD" rev-parse --absolute-git-dir)/claude/owner.json"
mkdir -p "$(dirname "$OSD")"; printf '{"session": "sess-A", "branch": "%s", "seen": %s}' $SDB "$(date +%s)" > "$OSD"
(cd "$WSD" && FIRE=" " CLAUDE_REPOS_JSON="$T/origin-repos.json" DISPATCH_LAUNCHCTL="$T/launchctl-fire" DISPATCH_LOG="$T/next-sd.log" \
  DISPATCH_NEXT_DELAY=65 DISPATCH_NEXT_SETTLE=0 DISPATCH_NEXT_WAIT=0 CLAUDE_CODE_SESSION_ID=sess-A "$B/dispatch" $SDB --repo "$T/repo" --next > "$T/out" 2>&1)
hasnt "$T/out" "confidential-reach S6" "S6's landing review: a spawned run's same-day --next is never refused for its review"
has "$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.sameday.[0-9]*.plist 2>/dev/null | head -1)" "<string>--origin</string><string>$NM</string>" "  its next step scheduled, carrying the seed's origin"
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.sameday.[0-9]*.plist
check "$([ -f "$O" ] && echo kept || echo gone)" "kept" "  before anything was pushed or freed"
# S6's fourth landing review, item 4: a node session's --next of its local checkout of a spawn pushes nothing
# the review did not read — a seed made by hand inside the node whose own commit carries code beside its
# reviewed brief, never on origin (a commit after the brief is the --next guard's: "work was committed after").
# Typed, not fired: the suite's DISPATCH_LABEL would read as launchd's job, whose caller is no session
PXB=claude/laptop/2026-10-02-pushy; WPX="$(dirname "$WTS")/pushy"
git -C "$T/repo" branch -q $PXB main; git -C "$T/repo" worktree add -q "$WPX" $PXB
mkdir -p "$WPX/docs/handoff"; echo "# pushy brief" > "$WPX/docs/handoff/2026-10-02-pushy.md"
review "$WPX/docs/handoff/2026-10-02-pushy.md" "$NM" > "$WPX/docs/handoff/2026-10-02-pushy.review"
echo "print('from the node')" > "$WPX/code.py"; git -C "$WPX" add docs code.py; git -C "$WPX" commit -qm "seed: pushy, and code beside it"
OPX="$(git -C "$WPX" rev-parse --absolute-git-dir)/claude/owner.json"
mkdir -p "$(dirname "$OPX")"; printf '{"session": "sess-N", "branch": "%s", "seen": %s}' $PXB "$(date +%s)" > "$OPX"
SD=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; core_path.require(); import common; print(common.Path.home() / ".claude" / "sessions")' "$B/../lib")
mkdir -p "$SD"; printf '{"pid": 99997, "sessionId": "sess-N", "cwd": "%s", "updatedAt": 5}\n' "$PJ/k" > "$SD/99997.json"
(cd "$WPX" && FIRE=" " CLAUDE_REPOS_JSON="$T/origin-repos.json" DISPATCH_LAUNCHCTL="$T/launchctl-fire" DISPATCH_LOG="$T/next-px.log" \
  DISPATCH_NEXT_DELAY=65 DISPATCH_NEXT_SETTLE=0 DISPATCH_NEXT_WAIT=0 CLAUDE_CODE_SESSION_ID=sess-N env -u DISPATCH_LABEL "$B/dispatch" $PXB --repo "$T/repo" --next > "$T/out" 2>&1)
check "$?" "2" "item 4: a node session's --next of a seed whose commit carries code beside its reviewed brief: refused"
has "$T/out" "origin has not got beyond its seed's brief and review (code.py): a push from inside a confidential scope would carry them" "  saying what the push would carry"
check "$(git --git-dir="$T/origin.git" rev-parse --verify --quiet "refs/heads/$PXB")" "" "  nothing pushed: origin has no such branch"
rm -f "$SD/99997.json"
own sess-A
FIRE=" " DISPATCH_HOST=studio HEADROOM_SAMPLE="3 15 200" nx > "$T/out" 2>&1; check "$?" "2" "--next on a host past its memory limits: refused, with every slot free"
has "$T/out" "no room: 3 % free, under 10 %" "  saying which limit"
has "$T/out" "the next step waits for a run to end and room to free" "  and what the next step waits on, in the words the Stop lint and helm's S2 read"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.unrelayed_ask(open(sys.argv[2]).read()))' "$B/../../regatta/hooks" "$T/out")" "None" \
  "    which the core's Stop lint takes for dispatch's own refusal, not an ask to relay"
own sess-A
FIRE=" " DISPATCH_HOST=studio HEADROOM_SAMPLE="not a sample" nx > "$T/out" 2>&1; check "$?" "0" "  memory it cannot read: goes ahead (a broken probe never stops every run)"
has "$T/out" "no memory reading" "    saying so"
# Reaped below: keep these live through all six starts, including on a slow host.
for i in 1 2 3; do sleep 600 & lp=$!; printf '{"mode":"headless","repo":"%s","topic":"cap%s","pid":%s,"proc_start":"%s","session":"c%s","started":%s}' "$T/repo" $i $lp "$(pst $lp)" $i "$(date +%s)" > "$RUNS/00000000-00002$i-repo.cap$i.json"; done
FIRE=" " DISPATCH_HOST=laptop nx > "$T/out" 2>&1; check "$?" "2" "--next with three runs live: refused (the laptop)"
has "$T/out" "3 runs are busy already" "  saying so"
own sess-A
FIRE=" " DISPATCH_HOST=buildbox nx > "$T/out" 2>&1; check "$?" "2" "  and on the dispatch host too (its cap is 3 since 2026-10-31)"
has "$T/out" "3 runs are busy already" "    saying so"
own sess-A
FIRE=" " DISPATCH_HOST=buildbox DISPATCH_MAX_RUNS=4 nx > "$T/out" 2>&1; check "$?" "0" "  one under the cap (DISPATCH_MAX_RUNS=4, three live): the run starts"
own sess-A
printf 'buildbox:4\n' > "$(cfg_own wharf-runs/run-cap)"
FIRE=" " DISPATCH_HOST=buildbox nx > "$T/out" 2>&1; check "$?" "0" "  one under this host's wharf-runs/run-cap line (4, three live, refused at the default above): the run starts"
printf 'buildbox:3\n' > "$(cfg_own wharf-runs/own-cap)"
FIRE=" " DISPATCH_HOST=buildbox nx > "$T/out" 2>&1; check "$?" "2" "  own-cap refuses a direct --next with machine room left"
has "$T/out" "the own run cap (3 of 3 own runs busy)" "  saying which cap holds it"
has "$T/out" "the next step waits for a run to end" "  using the waiting words Stop and helm read"
DISPATCH_HOST=buildbox DISPATCH_LOG="$T/own-cap-start.log" "$B/dispatch" --start go "$T/repo" own-cap --headless > "$T/out" 2>&1
check "$?" "1" "  a direct --start also refuses under the start lock"
has "$T/own-cap-start.log" "the own run cap (3 of 3 own runs busy)" "  the fired start names its own ceiling"
rm -f "$(cfg_own wharf-runs/own-cap)"
rm -f "$(cfg_own wharf-runs/run-cap)"
reap "$RUNS"/00000000-00002*
# the cap has one home, dispatch's max_runs: wharf and stalls_tick.py ask `--cap` (their own copies
# went stale at 5 -> 8 -> 10, and 8 -> 6 sat unmerged on a conflict; 2026-10-25)
check "$(DISPATCH_HOST=buildbox "$B/dispatch" --cap) $(DISPATCH_HOST=elsewhere "$B/dispatch" --cap) $(DISPATCH_HOST=buildbox DISPATCH_MAX_RUNS=4 "$B/dispatch" --cap)" \
  "3 3 4" "--cap: 3 on the dispatch host and elsewhere, DISPATCH_MAX_RUNS over it"
# wharf-runs/run-cap: a host's own number under DISPATCH_MAX_RUNS and over the default (the node's 4; the owner,
# 2026-10-31); the start above met it
printf 'nodehost:5\nbuildbox: 4\nbuildbox:9\n' > "$(cfg_own wharf-runs/run-cap)"
check "$(DISPATCH_HOST=buildbox "$B/dispatch" --cap) $(DISPATCH_HOST=NodeHost "$B/dispatch" --cap) $(DISPATCH_HOST=elsewhere "$B/dispatch" --cap) $(DISPATCH_HOST=buildbox DISPATCH_MAX_RUNS=2 "$B/dispatch" --cap)" \
  "4 5 3 2" "run-cap: this host's first line, case-blind; any other host the default; DISPATCH_MAX_RUNS over it"
printf 'buildbox:0\n' > "$(cfg_own wharf-runs/run-cap)"
check "$(DISPATCH_HOST=buildbox "$B/dispatch" --cap 2> "$T/err") $(DISPATCH_HOST=elsewhere "$B/dispatch" --cap) $(DISPATCH_HOST=buildbox DISPATCH_MAX_RUNS=2 "$B/dispatch" --cap) $(DISPATCH_HOST=elsewhere DISPATCH_MAX_RUNS=0 "$B/dispatch" --cap)" \
  "0 3 2 0" "  a 0 is the host's pause, in the file or DISPATCH_MAX_RUNS, never the default"
check "$(cat "$T/err")" "" "  …a cap like any other: nothing on stderr"
DISPATCH_HOST=buildbox DISPATCH_LOG="$T/paused-start.log" "$B/dispatch" --start go "$T/repo" paused --headless > "$T/out" 2>&1
check "$?" "1" "  a direct --start on a paused, idle host is refused"
has "$T/paused-start.log" "wharf-runs/run-cap is 0 for buildbox: starts are paused here" "  …naming the key that paused it"
own sess-A
FIRE=" " DISPATCH_HOST=buildbox nx > "$T/out" 2>&1; check "$?" "2" "  --next there with no queue home: refused"
has "$T/out" "wharf-runs/run-cap is 0 for buildbox: starts are paused here" "  …naming the key"
has "$T/out" "the next step waits for a run to end" "  …in the cap's waiting words"
printf 'buildbox:many\n' > "$(cfg_own wharf-runs/run-cap)"
check "$(DISPATCH_HOST=buildbox "$B/dispatch" --cap 2> "$T/err")" "3" "  a line that is no cap reads as none…"
has "$T/err" 'wharf-runs/run-cap: `buildbox:many` is no cap' "  …said on stderr"
rm -f "$(cfg_own wharf-runs/run-cap)"
# this host's own name as the core's host_name() spells it (the landing review): a LocalHostName with a character
# outside [a-z0-9-] is `build-box` once each is a hyphen, as dispatch-queue reads it (read from the --host the queue
# is handed: --cap told it apart until every Mac's cap became 3, 2026-10-31)
mkdir -p "$T/hn"; printf '#!/bin/sh\necho Build_Box\n' > "$T/hn/scutil"; printf '#!/bin/sh\necho build_box\n' > "$T/hn/hostname"
printf 'import sys\nprint(" ".join(sys.argv[1:]))\n' > "$T/hn/queue"; chmod +x "$T/hn/scutil" "$T/hn/hostname" "$T/hn/queue"
check "$(PATH="$T/hn:$PATH" DISPATCH_QUEUE_BIN="$T/hn/queue" "$B/dispatch" --queue | grep -o -- '--host [^ ]*')" "--host build-box" \
  "--queue: Build_Box is handed to the queue as build-box (local_host sanitised as host_name)"
check "$(grep -c -- '"--cap"' "$B/wharf") $(grep -c -- '"--cap"' "$STALLS_TICK" 2>/dev/null) $(grep -cE 'DISPATCH_MAX_RUNS"\) or \([0-9]' "$B/wharf" "$STALLS_TICK" 2>/dev/null | awk -F: '{n+=$NF} END {print n+0}')" \
  "1 1 0" "  wharf and stalls_tick.py ask dispatch --cap and carry no number of their own"
own sess-A
FIRE=" " CLAUDE_UNATTENDED=dispatch DISPATCH_BRIEF=0000000 nx > "$T/out" 2>&1; check "$?" "0" "a clean, committed step starts the next (an unattended run's, on a new brief)"
has "$T/out" "started: claude is running $NB (opus high); dispatch --status" "  confirmed from the log without guessing a screen name"
hasnt "$T/out" "in screen " "  no guessed in screen clause"
check "$([ -f "$O" ] && echo kept || echo gone)" "gone" "  this session's lock freed"
check "$(git --git-dir="$T/origin.git" rev-parse $NB)" "$(git -C "$W" rev-parse HEAD)" "  the branch on origin at this commit"
has "$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.[0-9]*.plist)" "<string>$NB</string>" "  scheduled through launchd"
PRE2=$(git -C "$W" rev-parse HEAD)
echo y > "$W/work"; git -C "$W" add work; git -C "$W" commit -qm "step 2 work"
nx > "$T/out" 2>&1; check "$?" "2" "work committed after the brief: refused, the next run would redo this step"
has "$T/out" "work was committed after docs/handoff/2026-10-04-step.md (work)" "  naming what came after"
git -C "$W" reset -q --hard "$PRE2"   # leave the shared step worktree clean for later parts in a whole-file run
"$B/dispatch" $NB --repo "$T/repo" --next --at "$FUT 04:10" 2>/dev/null; check "$?" "2" "--next with --at is refused"
git -C "$T/repo" update-ref refs/heads/claude/laptop/2026-10-04-bare main
"$B/dispatch" claude/laptop/2026-10-04-bare --repo "$T/repo" --next 2>"$T/out"; check "$?" "2" "--next without a committed brief is refused"
has "$T/out" "write the next step's brief there" "  saying what to write"
git -C "$T/repo" worktree add -q -b claude/laptop/2026-10-04-bare2 "$T/repo/.claude/worktrees/bare2" main
mkdir -p "$T/repo/.claude/worktrees/bare2/docs/handoff"; echo b > "$T/repo/.claude/worktrees/bare2/docs/handoff/2026-10-04-x-bare2.md"
git -C "$T/repo/.claude/worktrees/bare2" add docs; git -C "$T/repo/.claude/worktrees/bare2" commit -qm "another topic's brief"
"$B/dispatch" claude/laptop/2026-10-04-bare2 --repo "$T/repo" --next 2>"$T/out"; check "$?" "2" "a brief is <date>-<topic>.md exactly: …-x-bare2.md is not bare2's"

echo "next: a block of a ship leaves the start to wharf apply (wharf-on-orca S5, B9)"
if [ -z "$HELMLIB" ]; then
  echo "  --   skipped: helm's helmlib.py is not installed here (bin/wharf next reads helm's ships; without them no run is a ship's block)"
else
# a plan recording a blueprint of two blocks, kept under this test's own dir: the ship's first block
# is the branch claude/laptop/2026-10-04-bare (no brief anywhere), its successor 'shipnext'
export PLANS_DIR="$T/shipplans"; SP="$PLANS_DIR/shipplan"; mkdir -p "$SP" "$PLANS_DIR/badplan" "$T/repo/docs/blueprints"
printf -- '---\nship: tship\nrepo: %s\ncreated: 2026-10-04\nblocks:\n  - id: shipfirst\n    provider: claude-code\n    branch: claude/laptop/2026-10-04-bare\n  - id: shipnext\n    provider: shell\n    command: "true"\n    depends_on: [shipfirst]\n---\n## shipfirst\nTask: t\nTier: worker\nWhy: w\nStart here: s\nDone means: d\nNot this: n\n' "$T/repo" > "$T/repo/docs/blueprints/2026-10-04-tship.md"
echo "not a blueprint" > "$T/badbp.md"
python3 - "$SP" "$T/repo/docs/blueprints/2026-10-04-tship.md" "$PLANS_DIR/badplan" "$T/badbp.md" <<'PY'
import json, sys
json.dump({"id": "shipplan", "tasks": {"shipfirst": {"ship": "tship", "kind": "session", "provider": "claude-code", "branch": "claude/laptop/2026-10-04-bare"}},
           "blueprints": {"tship": {"file": sys.argv[2]}}}, open(sys.argv[1] + "/plan.json", "w"))
json.dump({"id": "badplan", "tasks": {"gone": {"ship": "gone", "kind": "session", "branch": "claude/laptop/2026-10-04-bare"}},
           "blueprints": {"gone": {"file": sys.argv[4]}}}, open(sys.argv[3] + "/plan.json", "w"))
PY
: > "$T/calls"
NX() { env DISPATCH_PLAN="$1" DISPATCH_TASK="$2" "$B/dispatch" claude/laptop/2026-10-04-bare --repo "$T/repo" --next; }
FIRE=" " NX shipplan shipfirst > "$T/out" 2>&1; check "$?" "0" "--next from a ship's own block, brief or none: exit 0"
has "$T/out" "is step shipfirst of ship tship" "  says which ship and step"
has "$T/out" "next is shipnext" "  names the blueprint's next block"
has "$T/out" "\`wharf apply\`" "  and who starts it"
check "$(cat "$T/calls")" "" "  nothing scheduled: launchd untouched"
check "$(ls "$HOME"/.local/state/wharf-runs/jobs/*bare.[0-9]*.plist 2>/dev/null | wc -l | tr -d ' ')" "0" "  and no job written"
env DISPATCH_PLAN=shipplan "$B/dispatch" claude/laptop/2026-10-04-bare --repo "$T/repo" --next 2>"$T/out"; check "$?" "2" "wharf's own start (the plan, no block) is not swallowed: it goes on and is refused for want of a brief"
has "$T/out" "write the next step's brief there" "  by the old rule, not by the guard"
NX shipplan shipnext 2>"$T/out"; check "$?" "2" "the last block has no successor: scheduled as before (refused for want of a brief)"
has "$T/out" "write the next step's brief there" "  by the old rule"
env DISPATCH_PLAN=shipplan DISPATCH_TASK=shipfirst "$B/dispatch" claude/laptop/2026-10-04-bare2 --repo "$T/repo" --next 2>"$T/out"; check "$?" "2" "the block's session starting another branch: not swallowed (refused for want of a brief)"
has "$T/out" "write the next step's brief there" "  by the old rule, not by the guard"
NX badplan gone 2>"$T/out"; check "$?" "2" "a plan whose blueprint does not load, no match: stops"
has "$T/out" "could not tell whether" "  saying the check failed, not that it is a seed"
"$B/dispatch" claude/laptop/2026-10-04-bare2 --repo "$T/repo" --next 2>"$T/out"; check "$?" "2" "a seed no plan names, a ship's plan beside it: unchanged (refused for want of a brief)"
has "$T/out" "write the next step's brief there" "  by the old rule"
unset PLANS_DIR
fi

fi
# ---- part 2: --account: the login is picked at fire time (work-account E5)
if part_on 2; then
echo "--account: the login is picked at fire time (work-account E5)"
mkdir -p "$HOME/.acct-c"
AR() { DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox "$B/dispatch" $BR --repo "$T/repo" --headless "$@"; }
: > "$T/env.calls"; : > "$T/claude.calls"
STUB_ACCT=f DISPATCH_LOG="$HOME/acct1.log" AR
has "$HOME/acct1.log" "== account acct-c ($HOME/.acct-c): week 10% < 90%" "auto: the pick is logged with its reason"
grep -q "^CLAUDE_CONFIG_DIR=$HOME/.acct-c$" "$T/env.calls"; check "$?" "0" "  and the run's claude gets its config dir"
has "$T/acct.calls" "account pick --repo $T/repo --json" "  the pick names the repo (its tenancy)"
: > "$T/env.calls"
STUB_ACCT=acct-a CLAUDE_CONFIG_DIR="$HOME/.claude-pro" DISPATCH_LOG="$HOME/acct2.log" AR
has "$HOME/acct2.log" "== account acct-a: week 20% < 95%" "a repo acct-c denies: the pick says acct-a"
grep -q "^CLAUDE_CONFIG_DIR=" "$T/env.calls"; check "$?" "1" "  and the run is on the default dir, whatever the caller had"
: > "$T/env.calls"; : > "$T/claude.calls"
STUB_ACCT=short DISPATCH_LOG="$HOME/acct3.log" AR
has "$HOME/acct3.log" "FAILED: no account may run this now — acct-c: week 95% ≥ 90%; acct-a: week 99% ≥ 95%; not running" "exit 3: FAILED, each row's reason"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  and no claude started"
: > "$T/env.calls"; : > "$T/acct.calls"
OL="$T/acct-over.log"
STUB_ACCT=over DISPATCH_LOG="$T/acct-over0.log" AR
check "$(grep -c -e '--overdraw' "$T/acct.calls")" "0" "a normal build never asks for an overdraw (the owner, 2026-11-05: high or higher)"
has "$T/acct-over0.log" "FAILED: no account may run this now — acct-c: week 95% ≥ 90%; not running" "  and with no login under its bar it does not run"
: > "$T/acct.calls"
STUB_ACCT=over DISPATCH_LOG="$T/acct-overl.log" AR --priority low
check "$(grep -c -e '--overdraw' "$T/acct.calls")" "0" "  nor a low one"
: > "$T/env.calls"; : > "$T/acct.calls"
STUB_ACCT=over DISPATCH_LOG="$OL" AR --priority high
has "$T/acct.calls" "account pick --repo $T/repo --json --overdraw --job $BR" "a high build asks for an overdraw, naming the job (the owner, 2026-11-04)"
has "$OL" "week 95% < 100% (overdraw: no login was under its bar)" "  no login under its bar: the run starts on the one past it…"
has "$OL" "; an overdraw, logged once the session starts" "  …saying it is logged at the start, not at the pick"
has "$T/acct.calls" 'overdraw-log stdin {"account":"acct-c",' "  the pick's overdraw object handed to account overdraw-log…"
check "$(grep '^== started\|^== overdraw' "$OL" | cut -c1-11 | tr '\n' ' ')" "== started: == overdraw " "  …after the session began"
has "$OL" "== overdraw: overdraw on acct-c: logbook issue #7 opened" "  its line saying what the logbook got"
grep -q "^CLAUDE_CONFIG_DIR=.*/.acct-c$" "$T/env.calls"; check "$?" "0" "  and the run's claude gets that login's dir"
grep -q "^ACCOUNT_OVERDRAW_PICK=" "$T/env.calls"; check "$?" "1" "  and never the overdraw object: the session's own dispatches pick for themselves"
: > "$T/acct.calls"
STUB_ACCT=f DISPATCH_LOG="$T/acct-over2.log" AR
check "$(grep -c 'overdraw-log' "$T/acct.calls")" "0" "a pick with room: nothing logged"
: > "$T/acct.calls"
ACCOUNT_OVERDRAW_PICK='{"account":"acct-c","week":95}' DISPATCH_LOG="$T/acct-over3.log" DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox "$B/dispatch" $BR --repo "$T/repo" --headless --account-why "test: exercise the named login" --account-pin acct-c > /dev/null 2>&1
has "$T/acct.calls" 'overdraw-log stdin {"account":"acct-c","week":95}' "a launcher's overdraw (ACCOUNT_OVERDRAW_PICK) is logged at the start too"
: > "$T/env.calls"
STUB_ACCT=none CLAUDE_CONFIG_DIR="$HOME/.claude-pro" DISPATCH_LOG="$HOME/acct4.log" AR
has "$HOME/acct4.log" "== account: no account registry here — the login this run was started with" "exit 4 (no registry): as before"
grep -q "^CLAUDE_CONFIG_DIR=$HOME/.claude-pro$" "$T/env.calls"; check "$?" "0" "  the caller's login kept"
: > "$T/env.calls"
STUB_ACCT=f DISPATCH_LOG="$HOME/acct5.log" AR --account-why "test: exercise the named login" --account acct-c
has "$HOME/acct5.log" "== account acct-c ($HOME/.acct-c): week 10% < 90%" "--account LABEL: the preferred row"
grep -q "^CLAUDE_CONFIG_DIR=$HOME/.acct-c$" "$T/env.calls"; check "$?" "0" "  its config dir"
has "$T/acct.calls" "--prefer acct-c" "  the guarded walk takes the preference at fire time"
# a resumed session's transcript sits in one login's dir: a named login on --start --resume stays a bind (keel's wake)
: > "$T/acct.calls"
DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/acct-resume.log" "$B/dispatch" --start go "$T/repo" "again · acctres" \
  --resume 11111111-2222-4333-8444-555555555556 --account-why "test: the transcript's login" --account acct-c --headless > /dev/null 2>&1
has "$T/acct.calls" "account limits acct-c" "a --start --resume naming a login judges that row as a bind"
hasnt "$T/acct.calls" "--prefer acct-c" "  never a preference the walk could leave"
# a named login made a preference asks no overdraw: main's named road refused past the soft bar (the S3 build review)
: > "$T/acct.calls"
STUB_ACCT=f DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/acct-startpref.log" "$B/dispatch" --start go "$T/repo" "again · acctpref" \
  --account-why "test: a named login" --account acct-c --headless > /dev/null 2>&1
has "$T/acct.calls" "--prefer acct-c" "a --start naming a login prefers it at the pick"
hasnt "$T/acct.calls" "--overdraw" "  and asks no overdraw, which only its own auto may"
: > "$T/acct.calls"
STUB_ACCT=f DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/acct-startauto.log" "$B/dispatch" --start go "$T/repo" "again · acctauto" \
  --account auto --headless > /dev/null 2>&1
has "$T/acct.calls" "--overdraw --job" "a --start on auto is a landing's: it may overdraw"
: > "$T/acct.calls"
STUB_ACCT=over DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/acct-ghreads.log" "$B/dispatch" --start go "$T/repo" "again · acctreads" \
  --account auto --gh-reads > /dev/null 2>&1
check "$?" "1" "a --gh-reads start lands nothing: with no login under its bar it is refused"
has "$T/acct.calls" "account pick --repo $T/repo --json" "  after a pick for its repo"
hasnt "$T/acct.calls" "--overdraw" "  which asks no overdraw"
: > "$T/acct.calls"
STUB_ACCT=f DISPATCH_LOG="$T/acct-highpref.log" AR --priority high --account-why "test: a named login" --account acct-c > /dev/null 2>&1
has "$T/acct.calls" "--prefer acct-c" "a high build naming a login prefers it"
hasnt "$T/acct.calls" "--overdraw" "  and asks no overdraw either"
: > "$T/claude.calls"
STUB_LIMITS=denied DISPATCH_LOG="$HOME/acct6.log" AR --account-why "test: exercise the named login" --account-pin acct-c
has "$HOME/acct6.log" "FAILED: --account acct-c: repo is own's: it runs on acct-a only (tenants) — run it on a login named there, or with no --account (pick walks to one); not running" "a named account in another tenant's repo: refused"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  nothing started"
STUB_LIMITS=ending DISPATCH_LOG="$T/acct7e.log" AR --account-why "test: exercise the named login" --account acct-c --force
has "$T/acct7e.log" "FAILED: --account acct-c: login ends in 3 h" "  --force never lifts a login that ends within login_min_left, as the login guard (round 2's review)"
STUB_LIMITS=denied DISPATCH_LOG="$HOME/acct7.log" AR --account-why "test: exercise the named login" --account acct-c --force
has "$HOME/acct7.log" "FAILED: --account acct-c: repo is own's: it runs on acct-a only (tenants)" "  --force never crosses tenancy (the guard would block every prompt)"
STUB_LIMITS=overage CLAUDE_UNATTENDED=dispatch DISPATCH_LOG="$HOME/acct8.log" AR --account-why "test: exercise the named login" --account acct-c --force
has "$HOME/acct8.log" "FAILED: --account acct-c: extra usage on — --force past paid overage is a yes only a person gives, refused to an unattended caller; not running" \
  "  --force past paid overage, unattended: refused (costs S8, the finish review)"
STUB_LIMITS=overage DISPATCH_LOG="$HOME/acct9.log" AR --account-why "test: exercise the named login" --account acct-c --force
has "$HOME/acct9.log" "== account acct-c ($HOME/.acct-c): as asked, forced past: extra usage on" "  …a person's --force runs it"
# a line on the account's stderr is never parsed: before 2026-10-22 it failed json.loads at char 0,
# and auto and bound fell to the caller's login, --account to FAILED (tenants review, regatta#82)
: > "$T/env.calls"
STUB_NOISE="account: a warning" STUB_ACCT=f DISPATCH_LOG="$HOME/acctn1.log" AR
has "$HOME/acctn1.log" "== account acct-c ($HOME/.acct-c): week 10% < 90%" "stderr before the JSON: auto still picks the row"
grep -q "^CLAUDE_CONFIG_DIR=$HOME/.acct-c$" "$T/env.calls"; check "$?" "0" "  and its config dir"
: > "$T/env.calls"
STUB_NOISE="account: a warning" STUB_ACCT=acct-a CLAUDE_CONFIG_DIR="$HOME/.claude-pro" DISPATCH_LOG="$HOME/acctn2.log" AR --account bound
has "$HOME/acctn2.log" "== account acct-a: week 20% < 95%" "  bound still picks the row"
grep -q "^CLAUDE_CONFIG_DIR=" "$T/env.calls"; check "$?" "1" "  on the default dir, not the caller's"
: > "$T/env.calls"
STUB_NOISE="account: a warning" STUB_ACCT=f DISPATCH_LOG="$HOME/acctn3.log" AR --account-why "test: exercise the named login" --account acct-c
has "$HOME/acctn3.log" "== account acct-c ($HOME/.acct-c): week 10% < 90%" "  --account LABEL still runs there"
grep -q "^CLAUDE_CONFIG_DIR=$HOME/.acct-c$" "$T/env.calls"; check "$?" "0" "  with its config dir"
: > "$T/claude.calls"
STUB_ACCT=junk DISPATCH_LOG="$HOME/acctn4.log" AR
has "$HOME/acctn4.log" "FAILED: account pick failed (exit 1: account: probe timed out; not json) — no login selected; not running" "a failed pick refuses, quoting its stderr, then its stdout"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  a failed pick never starts the default login"
for badpick in crashed empty invalid; do
  STUB_ACCT="$badpick" DISPATCH_LOG="$T/acct-$badpick.log" AR
  has "$T/acct-$badpick.log" "FAILED: account pick failed" "  a pick with no valid answer ($badpick) refuses"
  check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  nothing started ($badpick)"
done
: > "$T/claude.calls"
STUB_LIMITS=fail DISPATCH_LOG="$HOME/acctn5.log" AR --account-why "test: exercise the named login" --account-pin claude-x
has "$HOME/acctn5.log" "FAILED: --account claude-x: account: no such label claude-x; not running" "a failed --account quotes its stderr"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  nothing started"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --force >/dev/null 2>&1; check "$?" "2" "--force without --account LABEL is refused"

echo "--probe --account L: the per-login canary (orca-launcher S6)"
# a stand-in clock logging its calls, so the order and the arguments are read; DISPATCH_CLOCK is dispatch's
# and its watcher's. The real contract (the files) is test_clock.sh's and lighthouse's account.sh's.
cat > "$T/clock" <<EOF
#!/bin/sh
echo "\$@" >> "$T/clock.calls"
echo "clock canary: stub \$2"
EOF
chmod +x "$T/clock"
: > "$T/clock.calls"; : > "$T/claude.calls"
STUB_RUN=work DISPATCH_CLOCK="$T/clock" DISPATCH_TRUST="$T/trust" DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/pl1.log" \
  "$B/dispatch" $BR --repo "$T/repo" --probe --model-why "test: exercise explicit model routing" --model haiku --account-why "test: exercise the named login" --account acct-c
has "$T/pl1.log" "== account acct-c ($HOME/.acct-c): as asked" "the probe runs as that login"
has "$T/pl1.log" "probe answered: ok" "  and its session answered"
check "$(sed -n 1p "$T/clock.calls")" "canary start probe --login acct-c" "  the start was written first, before the session"
check "$(sed -n 2p "$T/clock.calls")" "canary beat probe --login acct-c --every 1440" "  then the beat, daily, once it answered"
check "$(wc -l < "$T/clock.calls" | tr -d ' ')" "2" "  and nothing else"
has "$T/pl1.log" "probe beat: clock canary: stub beat" "  the beat said in the log"
has "$T/claude.calls" "claude reply with the single word ok --session-id" "  the prompt is the probe's own, unchanged"
: > "$T/clock.calls"; : > "$T/claude.calls"
STUB_RUN=silent DISPATCH_CLOCK="$T/clock" DISPATCH_TRUST="$T/trust" DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/pl2.log" \
  "$B/dispatch" $BR --repo "$T/repo" --probe --model-why "test: exercise explicit model routing" --model haiku --account-why "test: exercise the named login" --account acct-c
has "$T/pl2.log" "FAILED: never busy" "a login whose session never starts: the watcher says so"
has "$T/pl2.log" "probe: acct-c reached no first turn: no beat; its start file stays, and \`account pick\` skips it" "  and what that means for the login"
check "$(cat "$T/clock.calls")" "canary start probe --login acct-c" "  the start is written, no beat follows: the verdict"
printf '#!/bin/sh\n[ "$1" != -ls ] || { echo "listing broke" >&2; exit 1; }\nexec "%s" "$@"\n' "$T/screen" > "$T/screen-nols"; chmod +x "$T/screen-nols"
: > "$T/clock.calls"; : > "$T/claude.calls"
STUB_RUN=work DISPATCH_SCREEN="$T/screen-nols" DISPATCH_CLOCK="$T/clock" DISPATCH_TRUST="$T/trust" DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/pl-nols.log" \
  "$B/dispatch" $BR --repo "$T/repo" --probe --model-why "test: exercise explicit model routing" --model haiku --account-why "test: exercise the named login" --account acct-c
has "$T/pl-nols.log" "listing broke" "a probe whose screen listing fails is refused"
check "$(wc -l < "$T/clock.calls" | tr -d ' '):$(wc -l < "$T/claude.calls" | tr -d ' ')" "0:0" "  no start is written and no session runs: the login is not shut out"
: > "$T/clock.calls"
STUB_RUN=work DISPATCH_CLOCK="$T/clock" DISPATCH_TRUST="$T/trust" DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/pl3.log" \
  "$B/dispatch" $BR --repo "$T/repo" --probe --model-why "test: exercise explicit model routing" --model haiku --account-why "test: exercise the named login" --account acct-c --headless
check "$(wc -l < "$T/clock.calls" | tr -d ' ')" "0" "--headless: no interactive start, no start file, no beat"
: > "$T/clock.calls"
STUB_RUN=work DISPATCH_CLOCK="$T/clock" DISPATCH_TRUST="$T/trust" DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/pl4.log" \
  "$B/dispatch" $BR --repo "$T/repo" --probe --model-why "test: exercise explicit model routing" --model haiku --account-why "test: exercise the named login" --account acct-c --dry-run > /dev/null 2>&1
check "$(wc -l < "$T/clock.calls" | tr -d ' ')" "0" "--dry-run: writes nothing"
: > "$T/clock.calls"
STUB_RUN=work DISPATCH_CLOCK="$T/clock" DISPATCH_TRUST="$T/trust" DISPATCH_ACCOUNT="$T/acct" STUB_LIMITS=denied DISPATCH_HOST=buildbox DISPATCH_LOG="$T/pl5.log" \
  "$B/dispatch" $BR --repo "$T/repo" --probe --model-why "test: exercise explicit model routing" --model haiku --account-why "test: exercise the named login" --account acct-c
has "$T/pl5.log" "FAILED: --account acct-c: repo is own's: it runs on acct-a only (tenants)" "a refused login: no run"
check "$(wc -l < "$T/clock.calls" | tr -d ' ')" "0" "  and no start written for it (the refusal is not its start failing)"
: > "$T/clock.calls"
STUB_RUN=work DISPATCH_CLOCK="$T/clock" DISPATCH_TRUST="$T/trust" DISPATCH_ACCOUNT="$T/acct" STUB_LIMITS=overage DISPATCH_HOST=buildbox DISPATCH_LOG="$T/pl6.log" \
  "$B/dispatch" $BR --repo "$T/repo" --probe --model-why "test: exercise explicit model routing" --model haiku --account-why "test: exercise the named login" --account acct-c --force
has "$T/pl6.log" "FAILED: --account acct-c: extra usage on — --force past paid overage is a yes only a person gives, refused to a probe; not running" \
  "a probe forced past paid overage: refused, attended or not (the daily job's cached reading may be stale)"
check "$(wc -l < "$T/clock.calls" | tr -d ' ')" "0" "  and no start written for it"
for m in autherr:0 ratelim:1 synth:0 oauthx:0 limsyn:1; do
  : > "$T/clock.calls"
  STUB_RUN=${m%:*} DISPATCH_CLOCK="$T/clock" DISPATCH_TRUST="$T/trust" DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/pl-${m%:*}.log" \
    "$B/dispatch" $BR --repo "$T/repo" --probe --model-why "test: exercise explicit model routing" --model haiku --account-why "test: exercise the named login" --account acct-c
  check "$(grep -c '^canary beat probe --login acct-c' "$T/clock.calls")" "${m#*:}" "a probe whose reply is ${m%:*}: $([ "${m#*:}" = 1 ] && echo 'the API was reached, a first turn: beats' || echo 'no first turn: no beat')"
done
has "$T/pl-autherr.log" "probe: the reply was an API error (authentication_failed): no beat" "  a rejected login said"
has "$T/pl-oauthx.log" "probe: its login was signed out: no beat" "  a signed-out login said, whatever its error kind (main's sign-out road)"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --account-why "test: exercise the named login" --account acct-c >/dev/null
has "$(pl)" "<string>--account</string><string>acct-c</string>" "--account travels in the plist"
: > "$T/ssh.calls"
DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at reset+5 --account-why "test: exercise the named login" --account acct-c --dry-run >/dev/null 2>&1
has "$T/ssh.calls" "--at @$((EP + 300)) " "--at reset with a label: that row's weekly reset"
has "$T/ssh.calls" "--account acct-c --account-why" "  and --account crosses to the peer with its reason"
STUB_LIMITS=pending DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox --at reset+5 --account-why "test: exercise the named login" --account acct-c --dry-run > "$T/out" 2>&1
check "$? $(grep -c Traceback "$T/out")" "1 0" "  a pending tenancy names no reset: refused, no traceback"
has "$T/out" "dispatch: node-up tenancy is pending" "  with its reason"
# trust is the picked dir's: trusted in ~/.claude.json, not in ~/.acct-c's
printf '{"projects": {"%s": {"hasTrustDialogAccepted": true}}}' "$T/repo" > "$HOME/.claude.json"
printf '{"projects": {}}' > "$HOME/.acct-c/.claude.json"
: > "$T/claude.calls"
: > "$T/trust.calls"
DISPATCH_TRUST="$T/trust" STUB_RUN=work STUB_ACCT=f DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$HOME/acct8.log" "$B/dispatch" $BR --repo "$T/repo"
has "$HOME/acct8.log" "not trusted: $T/repo — trusting it" "a repo trusted under ~/.claude but not under the picked dir → trusted there"
has "$T/trust.calls" "trust $HOME/.acct-c/.claude.json" "  in the picked dir"
rm "$HOME/.claude.json"
STUB_ACCT=f DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$T/repo" --dry-run | grep -qF "account acct-c" && echo "  ok   a dry run names the account" || fail "dry run account"

echo "token-backed Claude login in dispatch (screen, --needs chrome, env scrub)"
mkdir -p "$T/acct-tok" "$T/acct-c"
printf 't-disp\n' > "$T/acct-tok/.oauth-token"; chmod 600 "$T/acct-tok/.oauth-token"   # account names the file, never the token
printf '{"projects": {"%s": {"hasTrustDialogAccepted": true, "hasClaudeMdExternalIncludesWarningShown": true}}}' "$T/repo" > "$T/acct-tok/.claude.json"
printf '{"projects": {"%s": {"hasTrustDialogAccepted": true, "hasClaudeMdExternalIncludesWarningShown": true}}}' "$T/repo" > "$T/acct-c/.claude.json"
printf '{"projects": {"%s": {"hasTrustDialogAccepted": true, "hasClaudeMdExternalIncludesWarningShown": true}}}' "$T/repo" > "$HOME/.acct-c/.claude.json"
: > "$T/env.calls"; : > "$T/claude.calls"; : > "$T/acct.calls"
DISPATCH_TRUST="$T/trust" STUB_RUN=work STUB_ACCT=tok DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/acct-tok1.log" "$B/dispatch" $BR --repo "$T/repo"
has "$T/acct-tok1.log" "== account acct-tok ($T/acct-tok): week 10% < 30%" "token row picked and logged"
hasnt "$T/acct-tok1.log" "t-disp" "  secret value never appears in dispatch log"
grep -q "^CLAUDE_CODE_OAUTH_TOKEN=t-disp$" "$T/env.calls"; check "$?" "0" "  CLAUDE_CODE_OAUTH_TOKEN reaches claude's environment"
grep -q "^CLAUDE_CONFIG_DIR=$T/acct-tok$" "$T/env.calls"; check "$?" "0" "  beside CLAUDE_CONFIG_DIR"
has "$T/claude.calls" "-n build-demo " "  screen run on an inference-only token login"
: > "$T/env.calls"; : > "$T/claude.calls"; mv "$TOKF" "$TOKF.away"
DISPATCH_TRUST="$T/trust" STUB_RUN=work STUB_ACCT=tok DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/acct-tok5.log" "$B/dispatch" $BR --repo "$T/repo"
has "$T/acct-tok5.log" "does not read — not run" "  a token row whose file does not read is refused, never started logged out"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  nothing started"
mv "$TOKF.away" "$TOKF"
: > "$T/env.calls"; : > "$T/claude.calls"
CLAUDE_CODE_OAUTH_TOKEN=old DISPATCH_TRUST="$T/trust" STUB_RUN=work STUB_ACCT=f DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox DISPATCH_LOG="$T/acct-tok2.log" "$B/dispatch" $BR --repo "$T/repo"
hasnt "$T/env.calls" "CLAUDE_CODE_OAUTH_TOKEN=" "  switching to an OAuth row strips any caller CLAUDE_CODE_OAUTH_TOKEN"
has "$T/claude.calls" "-n build-demo " "  and the OAuth row runs the same visible start"
: > "$T/env.calls"; : > "$T/claude.calls"
CLAUDE_CODE_OAUTH_TOKEN=tok DISPATCH_TRUST="$T/trust" STUB_RUN=work DISPATCH_HOST=buildbox DISPATCH_LOG="$T/acct-tok6.log" "$B/dispatch" $BR --repo "$T/repo"
grep -q "^CLAUDE_CODE_OAUTH_TOKEN=tok$" "$T/env.calls"; check "$?" "0" "  a caller's CLAUDE_CODE_OAUTH_TOKEN, no account picked, reaches the run"
has "$T/claude.calls" "-n build-demo " "  and that inference-only start runs visible"
: > "$T/acct.calls"; : > "$T/claude.calls"
git init -q --bare "$T/tokq.git"
echo "$T/tokq.git" > "$(cfg_own wharf-runs/queue-repo)"
echo "buildbox: chrome" > "$(cfg_own wharf-runs/features)"
STUB_ACCT=tok AR --needs chrome --dry-run > "$T/acct-tok3.log" 2>&1
has "$T/acct.calls" "--chrome" "  --needs chrome passes --chrome to account pick"
has "$T/acct-tok3.log" "account acct-c" "  and walks past the token row onto an OAuth row"
: > "$T/claude.calls"
STUB_LIMITS=tok AR --account-pin acct-tok --needs chrome --dry-run > "$T/acct-tok4.log" 2>&1
has "$T/acct-tok4.log" "DRY RUN: refused — --account acct-tok: token login cannot serve Claude in Chrome (--needs chrome)" \
  "  --account <token-row> --needs chrome is refused cleanly"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  nothing started"
rm -f "$(cfg_own wharf-runs/features)" "$(cfg_own wharf-runs/queue-repo)"

echo "--account bound: the primary, for work the account owns (hooks/design_route.py, 2026-10-10)"
: > "$T/env.calls"; : > "$T/acct.calls"
STUB_ACCT=acct-a DISPATCH_LOG="$HOME/acct9.log" AR --account bound
has "$HOME/acct9.log" "== account acct-a: week 20% < 95%" "bound: the pick's row is logged"
has "$T/acct.calls" "account pick --bound --repo $T/repo --json" "  asked as pick --bound, with the repo"
grep -q "^DISPATCH_PIN=" "$T/env.calls"; check "$?" "1" "  and the run exports no DISPATCH_PIN (bound is never inherited by --next)"
bpin=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("pin", "none"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")
check "$bpin" "bound" "  its run record keeps pin=bound when pick_account bound a Claude login"
STUB_ACCT=none DISPATCH_LOG="$T/acct9b.log" AR --account bound
bpin=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("pin", "none"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")
check "$bpin" "none" "  and records no pin=bound when no account registry bound a login"
: > "$T/env.calls"
STUB_ACCT=f DISPATCH_LOG="$HOME/acct10.log" AR
grep -q "^DISPATCH_PIN=" "$T/env.calls"; check "$?" "1" "an auto run carries no pin"
: > "$T/claude.calls"
STUB_ACCT=short DISPATCH_LOG="$HOME/acct11.log" AR --account bound
has "$HOME/acct11.log" "FAILED: no account may run this now" "bound with no room this week: FAILED, as auto"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  nothing started"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --account bound --force >/dev/null 2>&1; check "$?" "2" "--force with bound is refused"
STUB_ACCT=acct-a DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --account bound >/dev/null
has "$(pl)" "<string>--account</string><string>bound</string>" "bound travels in the plist"
STUB_NOISE="account: a warning" STUB_ACCT=short DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --account bound > "$T/out" 2>&1; check "$?" "1" "bound scheduled with no room: refused now"
has "$T/out" "the primary has no room now (account: a warning {\"account\": null" "  quoting the account's stderr, then its answer"

fi
# ---- part 1: a principal tier on Fable picks a login with Fable room (the principal
if part_on 1; then
echo "a principal tier on Fable picks a login with Fable room (the principal tier's S6)"
# the first pick is the plain one (an early read may be stale either way); the brief read at fire time decides,
# and a Fable tier picks again with --room fable
PA=claude/laptop/2026-10-02-prin-architect; PW=claude/laptop/2026-10-02-prin-worker
fi
PR() { DISPATCH_ACCOUNT="$T/acct" DISPATCH_HOST=buildbox "$B/dispatch" "$@" --repo "$T/repo" --headless; }
if part_on 1; then
: > "$T/acct.calls"; : > "$T/env.calls"; : > "$T/claude.calls"
STUB_ACCT=acct-a DISPATCH_LOG="$T/room1.log" PR $PA
check "$(grep -c 'account pick' "$T/acct.calls")" "2" "principal-architect (Fable): two picks, the plain one first…"
has "$T/acct.calls" "account pick --room fable --repo $T/repo --json" "  …then auto's pick --room fable"
has "$T/room1.log" "names principal-architect on fable: the login is picked again with --room fable" "  …said in the log"
has "$T/room1.log" "== account acct-c ($HOME/.acct-c): week 10% < 90%; Fable's week 37%" "  the login it picked, with its Fable week"
has "$T/room1.log" "== tier principal-architect: fable xhigh; on acct-c, a login with Fable room (account pick --room fable)" "  the tier line names what ran: that login"
grep -q "^CLAUDE_CONFIG_DIR=$HOME/.acct-c$" "$T/env.calls"; check "$?" "0" "  and the run's claude gets its config dir"
: > "$T/acct.calls"
STUB_ACCT=f DISPATCH_LOG="$T/room2.log" PR $PW
check "$(grep -c -- '--room' "$T/acct.calls")" "0" "principal-worker runs Opus: the plain pick, no --room"
check "$(grep -c 'Fable' "$T/room2.log")" "0" "  and its tier line says nothing of Fable"
: > "$T/acct.calls"
STUB_ACCT=acct-a DISPATCH_LOG="$T/room2b.log" PR $PA --account bound
has "$T/acct.calls" "account pick --bound --room fable --repo $T/repo --json" "bound, on Fable: pick --bound --room fable"
: > "$T/claude.calls"
STUB_ACCT=f STUB_ROOM=full DISPATCH_LOG="$T/room3.log" PR $PA
has "$T/room3.log" "FAILED: no account may run this now — acct-p: no Fable on its plan (pro): --room fable; acct-a: Fable's week 100% ≥ 95%" "no login with Fable room: refused, each login's reason"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  nothing started"
: > "$T/acct.calls"
STUB_LIMITS=nofable DISPATCH_LOG="$T/room4.log" PR $PA --account-why "test: exercise the named login" --account-pin acct-c
has "$T/room4.log" "== tier principal-architect: fable xhigh; asked, not what ran: acct-c has no Fable on its plan (pro), so this run is not Fable at xhigh as its tier asks" "a named --account whose plan lacks Fable: the tier line says what ran"
has "$T/acct.calls" "account limits acct-c --repo $T/repo --json --cached" "  read from its cached limits"
STUB_LIMITS=fable DISPATCH_LOG="$T/room5.log" PR $PA --account-why "test: exercise the named login" --account-pin acct-c
has "$T/room5.log" "== tier principal-architect: fable xhigh; on acct-c, Fable on its plan (its week 37%)" "a named --account with Fable on its plan: said so"
STUB_ROOM=none DISPATCH_LOG="$T/room6.log" PR $PA
has "$T/room6.log" "== tier principal-architect: fable xhigh; on the login this run was started with (no account pick), its Fable room unknown" "no registry: the tier line says the room is unknown"
: > "$T/claude.calls"
STUB_ACCT=f STUB_ROOM=junk DISPATCH_LOG="$T/room6b.log" PR $PA
has "$T/room6b.log" "FAILED: account pick failed (exit 0: no valid JSON account) — no login selected; not running" "a room pick that names no login (an account without --room): refused, never the first login"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  nothing started"
git --git-dir="$T/repo/.git" fetch -q "$T/origin.git" "$PA:refs/heads/$PA" 2>/dev/null || true   # the dry run reads the early tier
STUB_ACCT=f DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $PA --repo "$T/repo" --dry-run > "$T/out" 2>&1
has "$T/out" "account acct-c (account pick --room fable)" "a dry run of a Fable tier names the room pick's login"
STUB_ACCT=f STUB_ROOM=junk DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $PA --repo "$T/repo" --dry-run > "$T/out" 2>&1
has "$T/out" "DRY RUN: refused — account pick failed" "  …and refuses where the run would (a room pick that names no login)"
STUB_ACCT=f STUB_ROOM=mixed DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $PA --repo "$T/repo" --dry-run > "$T/out" 2>&1; check "$?" "1" "  …and a refusal that mentions an unread room further on still refuses (only a SHORT leads with one)"
hasnt "$T/out" "the fire-time pick decides" "  …never left to the fire-time pick"
STUB_ACCT=junk DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $PA --repo "$T/repo" --dry-run > "$T/out" 2>&1
check "$?" "1" "  a first pick that crashed refuses the dry run"
has "$T/out" "DRY RUN: refused — account pick failed" "  …the refusal reaches the terminal before the room pick"
hasnt "$T/out" "DRY RUN: would" "  …no launch is promised"
STUB_ACCT=tenancy-broken DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $PA --repo "$T/repo" --dry-run > "$T/out" 2>&1
check "$?" "1" "  a pick refused for good refuses the dry run"
check "$(grep '^DRY RUN: refused' "$T/out" | grep -c 'tenancy does not read')" "1" "  …and its terminal line names the refusal, not a crash (the landing review)"
: > "$T/claude.calls"
DISPATCH_ACCOUNT="$T/no-account" DISPATCH_LOG="$T/room6e.log" "$B/dispatch" $PA --repo "$T/repo" --headless > /dev/null 2>&1
has "$T/room6e.log" "== account: no account tool here" "an absent optional account tool is named before running"
has "$T/claude.calls" "--model fable --effort xhigh" "no account tool (lighthouse absent, an optional peer): the Fable head runs as before S6"
has "$T/room6e.log" "its Fable room unknown" "  …and its tier line says the room is unknown"
: > "$T/claude.calls"
STUB_ACCT=junk DISPATCH_LOG="$T/room6d.log" PR $PA
has "$T/room6d.log" "FAILED: account pick failed" "a first pick that crashed: the head refuses before the room pick"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  no head starts after a failed first pick"
: > "$T/env.calls"; STUB_ACCT=acct-a DISPATCH_LOG="$T/room6c.log" PR $PA --account bound > /dev/null 2>&1
check "$(grep -c '^DISPATCH_PIN=' "$T/env.calls")" "0" "bound picked twice: no DISPATCH_PIN exported to child"
# the early read missed the Fable tier (a fleet claim on a host that never fetched the branch: no ref here,
# origin's brief says principal-architect): the fire-time read picks the login again with --room fable
PL6=claude/laptop/2026-10-02-prin-late
pblob=$(printf 'Task: build it\nTier: principal-architect\n' | git -C "$T/repo" hash-object -w --stdin)
GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" read-tree main
GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" update-index --add --cacheinfo "100644,$pblob,docs/handoff/2026-10-02-prin-late.md"
ptree=$(GIT_INDEX_FILE="$T/prin.idx" git -C "$T/repo" write-tree); rm -f "$T/prin.idx"
git -C "$T/repo" update-ref "refs/heads/$PL6" "$(git -C "$T/repo" commit-tree "$ptree" -p main -m seed)"
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "$PL6:refs/heads/$PL6" >/dev/null 2>&1
git -C "$T/repo" update-ref -d "refs/heads/$PL6"; git -C "$T/repo" update-ref -d "refs/remotes/origin/$PL6" 2>/dev/null
: > "$T/acct.calls"
STUB_ACCT=f DISPATCH_LOG="$T/room7.log" PR $PL6
has "$T/acct.calls" "account pick --repo $T/repo --json" "no ref here, so the early read saw no tier: the plain pick first…"
has "$T/room7.log" "names principal-architect on fable: the login is picked again with --room fable" "  …the fire-time read names Fable: picked again"
has "$T/acct.calls" "account pick --room fable --repo $T/repo --json" "  …with --room fable"
has "$T/room7.log" "== tier principal-architect: fable xhigh; on acct-c, a login with Fable room (account pick --room fable)" "  …and the tier line says it ran there"
# --account bound scheduled now: a primary whose cached reading has no Fable room is said now, not at fire time
git --git-dir="$T/repo/.git" fetch -q "$T/origin.git" "$PA:refs/heads/$PA" 2>/dev/null || true
STUB_ACCT=acct-a STUB_ROOM=week DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $PA --repo "$T/repo" --at "$FUT 04:10" --account bound > "$T/out" 2>&1; check "$?" "1" "bound scheduled for a Fable tier with its Fable week full: refused now"
has "$T/out" "the primary has no room now" "  …said, as a full week is"
hasnt "$T/out" "command not found" "  …every function it calls defined by then"
STUB_ACCT=acct-a STUB_ROOM=pro DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $PA --repo "$T/repo" --at "$FUT 04:10" --account bound > "$T/out" 2>&1; check "$?" "1" "bound scheduled for a Fable tier on a primary whose plan has no Fable: refused now"
has "$T/out" "the primary's plan has no Fable, which principal-architect runs on" "  …and never told a reset waits for it"
STUB_ACCT=acct-a STUB_ROOM=week DISPATCH_ACCOUNT="$T/acct" "$B/dispatch" $PW --repo "$T/repo" --at "$FUT 04:10" --account bound > /dev/null 2>&1; check "$?" "0" "  principal-worker (Opus) bound: scheduled, no Fable asked"

fi
# ---- part 2: --fallback here: the peer first, this Mac when it cannot take it (2026
if part_on 2; then
echo "--fallback here: the peer first, this Mac when it cannot take it (2026-10-10)"
export DISPATCH_ACCOUNT="$T/acct"   # never the real bin/account: bound picks --cached when scheduling
plo() { ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.other.demo.[0-9]*.plist 2>/dev/null; }
OB() { "$B/dispatch" $BR --repo "$HOME/projects/other" --on buildbox "$@"; }
"$B/dispatch" $BR --repo "$T/repo" --at "@$EP" --fallback here >/dev/null 2>&1; check "$?" "2" "--fallback without --on is refused"
OB --at "@$EP" --fallback there >/dev/null 2>&1; check "$?" "2" "--fallback takes only here"
OB --cancel --fallback here >/dev/null 2>&1; check "$?" "2" "--fallback with --cancel is refused"
: > "$T/ssh.calls"
OB --at "@$EP" --fallback here --account bound >/dev/null 2>&1; check "$?" "0" "reachable: scheduled on the peer"
has "$T/ssh.calls" "-o ConnectTimeout=10 -o BatchMode=yes buildbox-ssh" "  after a 10-second probe"
has "$T/ssh.calls" 'grep -qs -- "pick --bound" "$(head -1 "${REGATTA_CONFIG:-$HOME/.config/regatta}/home" 2>/dev/null)/modules/wharf-runs/bin/dispatch"' "  the peer's dispatch checked for bound (its core's module)"
has "$T/ssh.calls" "--account bound" "  bound crosses to the peer"
check "$(plo | wc -l | tr -d ' ')" "0" "  and nothing here"
STUB_PROBE_RC=255 OB --at "@$EP" --fallback here --account bound > "$T/out" 2>&1; check "$?" "0" "unreachable (probe 255): scheduled here instead"
has "$T/out" "buildbox is unreachable (ssh exit 255); scheduling it on this Mac instead" "  saying so"
has "$(plo)" "<string>--account</string><string>bound</string>" "  with the same account"
rm -f $(plo)
STUB_PROBE_RC=3 OB --at "@$EP" --fallback here --account bound > "$T/out" 2>&1; check "$?" "0" "a peer whose dispatch predates bound (3): here instead"
check "$(plo | wc -l | tr -d ' ')" "1" "  scheduled here"
rm -f $(plo)
: > "$T/ssh.calls"
OB --at "@$EP" --fallback here --model sonnet --effort high --model-why "test: a measured miss" >/dev/null 2>&1; check "$?" "0" "a reasoned model pin: scheduled on the peer"
has "$T/ssh.calls" 'grep -qs -- "--model-why"' "  the peer's dispatch checked for the reason flags first (an older one exits 2 on them)"
: > "$T/ssh.calls"
OB --at "@$EP" --fallback here --account bound >/dev/null 2>&1
check "$(grep -c -- 'grep -qs -- "--model-why"' "$T/ssh.calls")" "0" "  no reason flag sent: no reason guard"
NOW1=$(( $(date +%s) + 30 ))
STUB_PROBE_RC=255 OB --at "@$NOW1" --fallback here >/dev/null 2>&1; check "$?" "0" "an epoch 30 s out, fallen back: moved to 90 s, not refused as past"
rm -f $(plo)
STUB_PROBE_RC=1 OB --at "@$EP" --fallback here >/dev/null 2>&1; check "$?" "1" "any other probe failure: not scheduled anywhere"
check "$(plo | wc -l | tr -d ' ')" "0" "  nothing here"
STUB_SSH_RC=1 OB --at "@$EP" --fallback here >/dev/null 2>&1; check "$?" "1" "probe ok, then the peer's own refusal: stands, no fallback"
check "$(plo | wc -l | tr -d ' ')" "0" "  nothing here"
STUB_SSH_RC=255 OB --at "@$EP" >/dev/null 2>&1; check "$?" "255" "without --fallback: no probe, the ssh failure as before"
: > "$T/ssh.calls"
OB --at "@$EP" --account-why "test: exercise the named login" --account acct-c >/dev/null 2>&1
grep -q "pick --bound" "$T/ssh.calls"; check "$?" "1" "a label crosses without the bound guard"
STUB_ACCT=short "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --account bound > "$T/out" 2>&1; check "$?" "1" "bound, the primary out of room now: refused when scheduling"
has "$T/out" "the primary has no room now" "  saying so, with --at reset as the way"
STUB_ACCT=short "$B/dispatch" $BR --repo "$T/repo" --at reset+5 --account bound > "$T/out" 2>&1
check "$(grep -c 'no room now' "$T/out")" "0" "  but --at reset waits for it: no room check"
: > "$T/claude.calls"; STUB_ACCT=acct-a DISPATCH_LOG="$HOME/acct12.log" AR --account bound
has "$T/claude.calls" "Artifact mcp__claude-in-chrome" "a bound run may publish Artifacts and use Chrome"
unset DISPATCH_ACCOUNT

fi
# ---- part 3: --yolo: the unattended one-pass run (E12) — the gate in the prompt, th
if part_on 3; then
echo "--yolo: the unattended one-pass run (E12) — the gate in the prompt, the launch after"
: > "$T/claude.calls"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --yolo >/dev/null
has "$(pl)" "<string>--yolo</string>" "a scheduled run carries --yolo to its fire"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
: > "$T/ssh.calls"
env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$HOME/projects/other" --at @$(( $(date +%s) + 86400 )) --on buildbox --yolo >/dev/null 2>&1
grep -q -- "--yolo" "$T/ssh.calls"; check "$?" "0" "…and so does one scheduled on the peer"
"$B/dispatch" $BR --repo "$T/repo" --probe --yolo >/dev/null 2>&1; check "$?" "2" "--yolo with --probe: refused"
"$B/dispatch" --start "/x" "$T/repo" "n" --yolo >/dev/null 2>&1; check "$?" "2" "--yolo with --start: refused (autofinish-run's own)"
"$B/dispatch" --launch "/x" "$T/repo" "n" --yolo > "$T/out" 2>&1; check "$?" "2" "  …and with --launch, its old name kept as an alias for a week (S1 of docs/wharf-rename-2026-10-16.md)"
has "$T/out" "dispatch: --start takes no BRANCH" "  …refused as --start: the alias is the same flag"
"$B/dispatch" $BR --repo "$T/repo" --yolo --dry-run | grep -qF -- "--yolo: memo yolo's gate in the prompt, then autofinish-run --by yolo" \
  && echo "  ok   a dry run says the gate and the launch" || fail "yolo dry run"
# the build session, standing in: writes an architect doc with one D-item marked $YMARK, puts it
# through the gate the prompt names, and commits, as a real session's checkpoint would
cat > "$T/yclaude" <<EOF
#!/bin/bash
export YSTUB=1   # the stand-in's own python is not dispatch's (the planted-module case below)
export PYTHONDONTWRITEBYTECODE=1   # nor may it leave a plant's __pycache__ in the worktree, uncommitted work to the judge
echo "claude \$*" >> "$T/claude.calls"
mkdir -p docs
{ echo "# D — \${YDOC_KIND:-design}"; echo; echo 'Written by \`architect\` (Fable 5.1, \`high\`) on 2026-10-08 for "t".'; echo; echo "## Decisions"; echo
  echo "- **D1 — \${YTITLE:-Pick}.** Context."; echo "  - A — one"; echo "  - B — two"; echo; echo "  Reversible: \$YMARK"; echo
  [ -n "\${YREC-B}" ] && { echo "  ➤ Recommended: \${YREC-B}"; echo; }; echo "  ➤ Answer:"; echo
  [ -n "\${YDUP:-}" ] && { echo "- **D1 — Again.** Twice."; echo; echo "  ➤ Answer:"; echo; }
  echo "---"; echo; echo "## Open feedback"; } > docs/d.md
[ -n "\${YASK:-}" ] || python3 "$KEEL" \${YCMD:-yolo} docs/d.md >> "$T/claude.calls" 2>&1; echo "memo exit \$?" >> "$T/claude.calls"
if [ -n "\${YNODOC:-}" ]; then git rm -q --cached --ignore-unmatch docs/d.md; rm -f docs/d.md; echo x > note.txt; git add note.txt; else git add docs/d.md; fi
[ -z "\${YSTEPS:-}" ] || { printf 'Steps: S3 of docs/course.md\n' >> docs/handoff/2026-10-02-demo.md; git add docs/handoff/2026-10-02-demo.md; }
git -c user.email=t@t -c user.name=t commit -qm "doc" \${YDEPLOY:+-m "Deployed: \$YDEPLOY"} >/dev/null
[ -z "\${YPUBLISH:-}" ] || [ -n "\${YNOPUBLISH:-}" ] || git send-pack "$T/origin.git" "HEAD:refs/heads/\$(git branch --show-current)" >/dev/null 2>&1
[ -n "\${YLOWER:-}" ] && sh -c "\$YLOWER"   # S3b: the owner lowers the mode while the run builds
# its transcript, where yolo_launch reads the last reply (\$YREPLY)
sid=""; prev=""; for a in "\$@"; do [ "\$prev" = --session-id ] && sid="\$a"; prev="\$a"; done
mkdir -p "\$HOME/.claude/projects/t"
if [ -n "\${YRAW:-}" ]; then printf '%s\n' "\$YRAW" > "\$HOME/.claude/projects/t/\$sid.jsonl"; else
python3 -c 'import json, sys; print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": sys.argv[1]}]}}, separators=(",", ":")))' "\${YREPLY:-Built.}" > "\$HOME/.claude/projects/t/\$sid.jsonl"; fi
[ -n "\${YAFTER:-}" ] && sid="\$sid" sh -c "\$YAFTER"
exit "\${YEXIT:-0}"
EOF
cat > "$T/afrun" <<EOF
#!/bin/sh
[ "\$#" = 5 ] && [ -d "\$1" ] && [ "\$2" = --rule ] && [ "\$4" = --by ] || exit 2
case "\$3" in C|L|M) ;; *) exit 2;; esac
case "\$5" in handed|yolo|dnd|sweep|yard) ;; *) exit 2;; esac
echo "afrun \$*" >> "$T/af.calls"; [ -z "\${HANDOVER_OWED:-}" ] || echo "owed \$HANDOVER_OWED" >> "$T/af.calls"; [ -z "\${DISPATCH_WORK:-}" ] || echo "work \$DISPATCH_WORK" >> "$T/af.calls"; [ -z "\${HANDOVER_FIX_ROUND:-}" ] || echo "fixround \$HANDOVER_FIX_ROUND" >> "$T/af.calls"; echo "login \${CLAUDE_CONFIG_DIR:-unset} \${CLAUDE_CODE_OAUTH_TOKEN:-unset}" >> "$T/af.calls"; [ -z "\${AUTOFINISH_FORCED_LOGIN:-}" ] || echo "forced \$AUTOFINISH_FORCED_LOGIN" >> "$T/af.calls"
[ "\${YAFEXIT:-0}" = 0 ] || { echo "not started: stub exit \$YAFEXIT"; exit "\$YAFEXIT"; }
echo "autofinish-run: started"
EOF
chmod +x "$T/yclaude" "$T/afrun"
# origin/main, which the open-items test diffs against
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "main:refs/heads/main" >/dev/null 2>&1 || git --git-dir="$T/origin.git" update-ref refs/heads/main "$(git -C "$T/repo" rev-parse main)"
: > "$T/af.calls"
# the sweep's switch: armed on this Mac (yolo_launch skips the launch on a disarmed one)
export AUTOFINISH_STATE_DIR="$T/afstate"; mkdir -p "$AUTOFINISH_STATE_DIR"; echo '{"by": "t", "ts": 1}' > "$AUTOFINISH_STATE_DIR/armed"
YREC= YMARK=no DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-no.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo
has "$T/claude.calls" "keel yolo <the doc>" "the brief carries the gate: the prompt names keel yolo"
has "$T/claude.calls" "Never write a 'Taken unattended' answer, or an item's Reversible: mark, by hand" "  and forbids writing its answers by hand"
has "$T/claude.calls" "Bash(git push:*)" "the build run keeps the denials: git push…"
has "$T/claude.calls" "Bash(*bin/pr merge*)" "  …bin/pr merge…"
has "$T/claude.calls" "never merge into main or launch" "  …and the prompt's never-launch line"
has "$T/claude.calls" "memo exit 3" "an item with no pick: keel yolo stops (exit 3)"
has "$HOME/yolo-no.log" "== yolo: no launch — open for Sam: docs/d.md D1" "  …and no launch starts: the log names the open item"
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "  autofinish-run never called"
: > "$T/claude.calls"
CLAUDE_CODE_OAUTH_TOKEN=build-login YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-yes.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo
has "$T/claude.calls" "memo exit 0" "every item Reversible: yes: memo yolo goes on"
# keel writes the yolo answer with its own name for the owner: only its fixed head is read here
grep -q "Taken unattended (" "$T/repo/.claude/worktrees/demo/docs/d.md"; check "$?" "0" "  the answer block holds the Taken unattended line"
has "$HOME/yolo-yes.log" "starting the launch: autofinish-run $T/repo/.claude/worktrees/demo --by yolo" "the build run ended clean: the launch starts"
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule M --by yolo" "  through autofinish-run --rule M --by yolo (S3b: the mode's start)"
has "$T/af.calls" "login unset unset" "  without the build's login: autofinish-run picks its own"
has "$T/af.calls" 'work {"version":1,"original_id":"' "  handed the build's frozen work, which its landing's rows name (work-sizing S11)"
hasnt "$T/af.calls" "forced " "  and with no forced login: none was forced (built-park-landing)"
: > "$T/claude.calls"
YMARK=no DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-allway.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/claude.calls" "memo exit 0" "a Reversible: no item with a pick: keel yolo takes it too (skipper-modes D1, all the way)"
has "$HOME/yolo-allway.log" "starting the launch" "  …and the launch starts: it stops at a ready PR on /finish's side"
: > "$T/af.calls"
# the account pool: no row may run now (5h 90 % over window_max 50) — the gate stops, as the sweep's does
fi
mkdir -p "$HOME/.claude-nr"; (cd "$HOME" && mkdir -p .claude-nr/skills/finish && : > .claude-nr/skills/finish/SKILL.md)   # /finish linked: the pool is out of room, not skill-less
python3 - "$T/noacct.json" "$HOME/.claude-nr" "$(date +%s)" <<'PY'
import json, sys
f, home, now = sys.argv[1], sys.argv[2], float(sys.argv[3])
json.dump({"accounts": [{"label": "claude-nr", "home": home, "primary": True, "rules": {"window_max": 50}}]}, open(f, "w"))
json.dump({"at": now, "limits": {"five_hour": 90, "seven_day": 10, "five_hour_resets": now + 3600,
                                 "seven_day_resets": now + 3 * 86400, "locked": []}}, open(home + "/usage-probe.json", "w"))
# signed in (lighthouse's login guard: account never picks a home with no login)
json.dump({"oauthAccount": {"accountUuid": "u-claude-nr"}}, open(home + "/.claude.json", "w"))
json.dump({"claudeAiOauth": {"accessToken": "t"}}, open(home + "/.credentials.json", "w"))
PY
echo '{"logins": {}}' > "$T/nologins.json"   # describes no row: the primary's login is read, no address compared
if part_on 3; then
ACCOUNT_LOGINS="$T/nologins.json" DISPATCH_ACCOUNT="$T/acct" ACCOUNTS_FILE="$T/noacct.json" ACCOUNT_CLAUDE=false YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-noacct.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$HOME/yolo-noacct.log" "== yolo: no launch — no account may run it (claude-nr: 5h 90%" "no account in the pool may run it: no launch"
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "  autofinish-run never called"
: > "$T/af.calls"
# built-park-landing (2026-12-10): the build forced onto that login by its owner (--account L --force, put attended): its
# landing goes on, on L past its ceiling as the build did, never declined "no account may run it"; an unforced pin is
# declined as above, and so is a --force an unattended caller put (the fix round, item G: no owner's word to carry)
ACCOUNT_LOGINS="$T/nologins.json" DISPATCH_ACCOUNT="$T/acct" ACCOUNTS_FILE="$T/noacct.json" ACCOUNT_CLAUDE=false YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-forced.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo --account claude-nr --force --account-why "the owner forced it" --wip-caller attended >/dev/null 2>&1
has "$T/yolo-forced.log" "== account claude-nr (" "a forced pin's build runs on its login"
has "$T/yolo-forced.log" "the build's forced pin carries: its landing runs on claude-nr" "  its landing's gate names the pin, no decline"
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule M --by yolo" "  the launch starts"
has "$T/af.calls" "forced claude-nr" "  carrying the forced login to autofinish-run (AUTOFINISH_FORCED_LOGIN)"
: > "$T/af.calls"
ACCOUNT_LOGINS="$T/nologins.json" DISPATCH_ACCOUNT="$T/acct" ACCOUNTS_FILE="$T/noacct.json" ACCOUNT_CLAUDE=false YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-forced-un.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo --account claude-nr --force --account-why "a run forced it" --wip-caller unattended >/dev/null 2>&1
has "$T/yolo-forced-un.log" "== account claude-nr (" "an unattended caller's forced pin: its build runs on that login (as before)"
has "$T/yolo-forced-un.log" "== yolo: no launch — no account may run it (claude-nr: 5h 90%" "  but its landing carries no pin: declined as an unforced one"
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "  autofinish-run never called"
: > "$T/af.calls"
echo dirt > "$T/repo/.claude/worktrees/demo/scratch-yolo"
YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-dirty.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$HOME/yolo-dirty.log" "no launch" "a worktree left dirty: no launch"
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "  autofinish-run never called"
rm -f "$T/repo/.claude/worktrees/demo/scratch-yolo"
# the gates that fail closed (review of 2026-10-08)
YREPLY="Check fails on X.
SAM, THIS SESSION IS WAITING FOR YOU — the check fails on X" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-wait.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$HOME/yolo-wait.log" "== yolo: no launch — its last reply stops for Sam" "a build that ends WAITING: no launch"
mv "$AUTOFINISH_STATE_DIR/armed" "$T/armed.off"
YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-disarmed.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$HOME/yolo-disarmed.log" "== yolo: no launch — autofinish is disarmed on this Mac" "autofinish disarmed here (the build Mac): no launch"
mv "$T/armed.off" "$AUTOFINISH_STATE_DIR/armed"
YDUP=1 YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-dup.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$HOME/yolo-dup.log" "open for Sam: docs/d.md (memo could not parse it)" "a doc memo cannot parse counts as open"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-next.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$HOME/yolo-next.log" "== yolo: no launch — a next step is scheduled on this branch" "a next step waiting on the branch: no launch"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
YREPLY="Reviewers started.
SAM, THIS SESSION IS WAITING FOR SOMETHING — the two reviewers, then dispatch's launch" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-pend.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$HOME/yolo-pend.log" "== yolo: no launch — its last reply waits on its own work" "a build that ends WAITING FOR SOMETHING on its own work: no launch"
YREPLY="Built.
SAM, THIS SESSION IS WAITING FOR SOMETHING — the lander's road: fix round 1 of 3" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-lander.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-lander.log" "== yolo: no launch — its last reply waits on its own work" "a build that ends on the lander's line, no ⚠: no launch beside the lander (S7's landing review)"
newest_launch() { python3 -c 'import glob, json, os, sys; f = max(glob.glob(sys.argv[1] + "/*.json"), key=os.path.getmtime); print(json.load(open(f)).get("launch"))' "$HOME/Library/Logs/claude-weekly/run-seed-runs"; }
check "$(newest_launch | grep -cF 'no launch — its last reply waits on its own work: ')" "1" "  the run record keeps why, for helm's card (review D1)"
# review D3: the gate's reader crashing (a transcript entry whose message is no object) is a reason, never an empty pass
YRAW='{"type":"assistant","message":"x"}' YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-crash.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$HOME/yolo-crash.log" "== yolo: no launch — its launch gate failed (exit 1)" "a gate that crashes: no launch (review D3, it failed open)"
# Claude Code's own <synthetic> entry after the run's last reply is not its reply (the rotation's finish review)
YRAW='{"type":"assistant","message":{"content":[{"type":"text","text":"SAM, THIS SESSION IS WAITING FOR YOU — the check fails on X"}]}}
{"type":"assistant","message":{"model":"<synthetic>","content":[{"type":"text","text":"No response requested."}]}}' YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-synth.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$HOME/yolo-synth.log" "== yolo: no launch — its last reply stops for Sam" "  a <synthetic> entry after a WAITING line: the WAITING line is read"
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "  autofinish-run never called by any of them"
# the hand-over (yolo-launch, 2026-10-25): the prompt names one WAITING FOR SOMETHING line, and a run
# ending on it, or on a free form naming dispatch's launch first (the two runs of 2026-10-24), is handed
: > "$T/claude.calls"
YREPLY="Built.
SAM, THIS SESSION IS WAITING FOR SOMETHING — dispatch's launch (autofinish-run)" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-hand.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/claude.calls" "end on exactly \`⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — dispatch's launch (autofinish-run)\`" "the yolo prompt names the hand-over line"
has "$T/claude.calls" "and keel yolo took every item it met (exit 0, or no D-list at all), end on exactly" "  only when keel yolo stopped at nothing (review D4)"
has "$T/claude.calls" "no WAITING line asks it — this run's mode hands the landing to dispatch" "  and the base text no longer tells it to ask about landing (review D4)"
has "$HOME/yolo-hand.log" "starting the launch: autofinish-run $T/repo/.claude/worktrees/demo --by yolo" "  a build ending on it: the launch starts"
check "$(newest_launch)" "started: autofinish-run --rule M --by yolo" "  and the run record says it started"
: > "$T/af.calls"
YREPLY="Built.
**SAM, THIS SESSION IS WAITING FOR SOMETHING — dispatch to start the yolo launch of B14b ([x#1](https://example.com/x/pull/1))**" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-hand2.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule M --by yolo" "  and on a free form naming dispatch's launch first (b14b-shrink's words)"
: > "$T/af.calls"
YREPLY="Built.
SAM, THIS SESSION IS WAITING FOR SOMETHING — dispatch's yolo launch (autofinish-run --by yolo), which starts once this run ends with the tree clean" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-hand3.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule M --by yolo" "  and on hookwatch-date's words (review D5)"
# gate-asks S1 (R8): every decline yolo_launch has on main kept, one case each (config/state via autofinish landing, run-own in dispatch)
: > "$T/af.calls"
cat > "$T/yrec.py" <<'PY'
import glob, json, os, sys, time
rdir, sid, op = sys.argv[1:4]
target = None
for _ in range(50):
    for f in glob.glob(os.path.join(rdir, "*.json")):
        try:
            d = json.load(open(f))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and d.get("session") == sid:
            target = f
            break
    if target:
        break
    time.sleep(0.05)
if not target:
    sys.exit(1)
if op == "requeue":
    d["ending"] = "requeued from laptop (lid)"
    json.dump(d, open(target, "w"))
elif op == "corrupt":
    open(target, "w").write("{torn")
    open(sys.argv[4], "w").write(target)
elif op == "apierr":
    d.update(ended=int(time.time()), end_reason="idle 11 min, its last turn ended on an API error")
    json.dump(d, open(target, "w"))
elif op == "nonidle":
    d.update(mode="rc", ended=int(time.time()), end_reason="ended after 8 h")
    json.dump(d, open(target, "w"))
elif op == "dotnext":
    open(target + ".next", "w").close()
    open(sys.argv[4], "w").write(target + ".next")
PY
YH=$HOME
YRUNS="$HOME/Library/Logs/claude-weekly/run-seed-runs"
YEXIT=7 YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-exit7.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-exit7.log" "== yolo: no launch — the build run ended with 7" "R8: non-zero build exit: no launch"
YAFTER="python3 '$T/yrec.py' '$YRUNS' \"\$sid\" requeue" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-req.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-req.log" "== yolo: no launch — it was requeued (dispatch --requeue): the session that continues it lands it" "R8: requeued build end: no launch"
git init -q --bare "$T/yolo-q.git"
echo "$T/yolo-q.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$B/dispatch-queue" enqueue --repo "$T/repo" --branch "$BR" --host "${DISPATCH_HOST:-laptop}" --cap 3 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" >/dev/null
rm -f "$(cfg_own wharf-runs/queue-repo)"
YAFTER="echo '$T/yolo-q.git' > '$(cfg_own wharf-runs/queue-repo)'" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-queued.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-queued.log" "== yolo: no launch — a next step is queued on this branch, or the queue does not read (dispatch --queue)" "R8: queued next step (autofinish landing): no launch"
rm -f "$(cfg_own wharf-runs/queue-repo)"; rm -rf "$T/yolo-q.git"; rm_own "$YH/Library/Caches/run-seed/queue"
YAFTER="python3 '$T/yrec.py' '$YRUNS' \"\$sid\" corrupt '$T/corrupt.path'" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-badrec.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-badrec.log" "== yolo: no launch — its run record is unreadable (" "R8: unreadable run record: no launch"
rm -f "$(cat "$T/corrupt.path" 2>/dev/null)" "$T/corrupt.path"
YAFTER="python3 '$T/yrec.py' '$YRUNS' \"\$sid\" apierr" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-apierr.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-apierr.log" "== yolo: no launch — it ended idle on an API error, half done: idle 11 min, its last turn ended on an API error" "R8: API-error idle end: no launch"
YAFTER="python3 '$T/yrec.py' '$YRUNS' \"\$sid\" nonidle" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-nonidle.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-nonidle.log" "== yolo: no launch — it ended by ended after 8 h, not idle after its last turn" "R8: non-idle rc end: no launch"
YAFTER="python3 '$T/yrec.py' '$YRUNS' \"\$sid\" dotnext '$T/dotnext.path'" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-dotnext.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-dotnext.log" "== yolo: no launch — a next step is scheduled on this branch (dispatch --next)" "R8: .next marker file: no launch"
rm -f "$(cat "$T/dotnext.path" 2>/dev/null)" "$T/dotnext.path"
YAFTER="rm -f '$YH/.claude/projects/t/'\"\$sid.jsonl\"" YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-noreply.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-noreply.log" "== yolo: no launch — its last reply could not be read (session " "R8: unreadable transcript: no launch"
mkdir -p "$T/acct-wt/skills/finish"; : > "$T/acct-wt/skills/finish/SKILL.md"   # /finish linked: the week is what is tight
python3 - "$T/wtight.json" "$T/acct-wt" "$(date +%s)" <<'PY'
import json, sys
f, home, now = sys.argv[1], sys.argv[2], float(sys.argv[3])
json.dump({"accounts": [{"label": "acct-wt", "home": home, "primary": True}]}, open(f, "w"))
json.dump({"at": now, "limits": {"five_hour": 10, "seven_day": 85, "five_hour_resets": now + 3600,
                                 "seven_day_resets": now + 6 * 86400, "locked": []}}, open(home + "/usage-probe.json", "w"))
# signed in (lighthouse's login guard: account never picks a home with no login)
json.dump({"oauthAccount": {"accountUuid": "u-acct-wt"}}, open(home + "/.claude.json", "w"))
json.dump({"claudeAiOauth": {"accessToken": "t"}}, open(home + "/.credentials.json", "w"))
PY
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "  autofinish-run never called by the R8 declines above"
# a tight week launches (the owner, 2026-11-17: "remove budget guard from autofinish"; until then R8 declined it)
: > "$T/af.calls"
ACCOUNT_LOGINS="$T/nologins.json" DISPATCH_ACCOUNT="$T/acct" ACCOUNTS_FILE="$T/wtight.json" ACCOUNT_CLAUDE=false YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-wtight.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
hasnt "$T/yolo-wtight.log" "the week is tight" "a tight week (acct-wt at 85 %): no decline on the week"
has "$T/yolo-wtight.log" "starting the launch: autofinish-run $T/repo/.claude/worktrees/demo --by yolo" "  the launch starts"
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule M --by yolo" "  through autofinish-run"
: > "$T/af.calls"
YNODOC=1 YDEPLOY="the service" ACCOUNT_LOGINS="$T/nologins.json" DISPATCH_ACCOUNT="$T/acct" ACCOUNTS_FILE="$T/wtight.json" ACCOUNT_CLAUDE=false YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-wtight-live.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
hasnt "$T/yolo-wtight-live.log" "the week is tight" "a deployed branch on a tight week: no decline on the week either"
has "$T/yolo-wtight-live.log" "starting the launch" "  the launch starts"
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule L --by sweep" "  rule L's start, at once"
: > "$T/af.calls"
YGD=$(git -C "$T/repo/.claude/worktrees/demo" rev-parse --absolute-git-dir)
YAFTER="mkdir -p '$YGD/claude'; python3 -c 'import json, os, sys; json.dump({\"branch\": sys.argv[2], \"session\": os.environ[\"sid\"], \"ended\": 1, \"outcome\": \"cap\", \"why\": \"2 findings left\", \"rounds\": [{\"round\": 5}]}, open(sys.argv[1], \"w\"))' '$YGD/claude/build-review.json' '$BR'" \
  DISPATCH_GATE=/usr/bin/true YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-revcap.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-revcap.log" "== yolo: no launch — its review loop ended cap: 2 findings left" "R8: build-review gate stopped at cap: no launch"
rm -f "$YGD/claude/build-review.json"
mkdir -p "$T/repo/.claude"
echo '{"checkpoint": true, "main": "no-such-base"}' > "$T/repo/.claude/workflow.json"
YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-nobase.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/yolo-nobase.log" "== yolo: no launch — origin/no-such-base unreadable here" "R8: origin/<base> unreadable (autofinish landing): no launch"
rm -f "$T/repo/.claude/workflow.json"
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "  autofinish-run never called across the review-cap and no-base declines"
YPRE=$(git -C "$T/repo/.claude/worktrees/demo" rev-parse HEAD)
YAFTER="mkdir -p .claude; echo '{\"checkpoint\": true, \"main\": \"no-such-base\"}' > .claude/workflow.json; git add -f .claude/workflow.json; git -c user.email=t@t -c user.name=t commit -qm wf" \
  YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-wtwf.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule M --by yolo" "  <wt>/.claude/workflow.json does not steer yolo_launch away from repo's base"
git -C "$T/repo/.claude/worktrees/demo" reset -q --hard "$YPRE"; rm -f "$T/repo/.claude/worktrees/demo/.claude/workflow.json"; : > "$T/af.calls"
echo "$T/missing-offline.git" > "$(cfg_own wharf-runs/queue-repo)"
echo "writes" > "$(cfg_own wharf-runs/queue-mode)"
YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-qwrites.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule M --by yolo" "R8: write-only host (queue-mode=writes) ignores offline queue-repo and launches"
rm -f "$(cfg_own wharf-runs/queue-repo)" "$(cfg_own wharf-runs/queue-mode)"; : > "$T/af.calls"
YAFEXIT=5 YMARK=yes DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/yolo-af5.log" "$B/dispatch" $BR --repo "$T/repo" --headless --yolo >/dev/null 2>&1
check "$(newest_launch | cut -d ';' -f1)" "no launch — autofinish-run exit 5: not started: stub exit 5" "R8: autofinish-run non-zero exit records no launch in the run record"
: > "$T/af.calls"
: > "$T/claude.calls"
DISPATCH_CLAUDE="$T/yclaude" YMARK=yes DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/yolo-off.log" "$B/dispatch" $BR --repo "$T/repo" --headless
grep -q "keel yolo <the doc>" "$T/claude.calls"; check "$?" "1" "without --yolo: no gate in the prompt"
has "$T/claude.calls" "no D-item for it, and no WAITING line asks it" "  and the landing is never asked, on a WAITING line or a D-item (landing-no-ask)"
grep -q "== yolo" "$HOME/yolo-off.log"; check "$?" "1" "  and no launch"
# the launch's side: autofinish-run --by yolo asks /finish for --yolo, which follows the repo's key
# the skill's folder, SKILL.md and its siblings: the unattended flags live in unattended.md (finish-diet); never
# about.md, the reasons no run reads, so a rule kept only there fails here
grep -rqs --include='*.md' --exclude=about.md '\*\*Without `--hold`\*\* — the mode is the' "$(dirname "$FINISH_SKILL")"; check "$?" "0" "/finish --yolo|--dnd: without --hold the mode is the yes (S3b)…"
grep -rqs --include='*.md' --exclude=about.md 'no step 11.4 — `bin/pr merge` is denied to this run' "$(dirname "$FINISH_SKILL")"; check "$?" "0" "  …with --hold, a ready PR held from automerge"

echo "--mode (skipper-modes S1, S3): the hint in the plist, the mode read again at fire time, the gate per mode"
"$B/dispatch" $BR --repo "$T/repo" --mode bogus >/dev/null 2>&1; check "$?" "2" "--mode takes default, ask, dnd or yolo"
"$B/dispatch" $BR --repo "$T/repo" --mode dnd --yolo >/dev/null 2>&1; check "$?" "2" "--yolo is mode yolo: beside --mode dnd, refused"
"$B/dispatch" --start "/x" "$T/repo" "n" --mode ask >/dev/null 2>&1; check "$?" "2" "--mode with --start: refused (a launch has no mode)"
"$B/dispatch" $BR --repo "$T/repo" --probe --mode ask >/dev/null 2>&1; check "$?" "2" "--mode with --probe: refused"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --mode dnd >/dev/null
has "$(pl)" "<key>DISPATCH_MODE</key><string>dnd</string>" "a scheduled run carries its mode in the plist (the hint)"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --mode yolo >/dev/null
has "$(pl)" "<string>--yolo</string>" "mode yolo is --yolo"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
env -u DISPATCH_LABEL DISPATCH_MODE=ask "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
grep -q "DISPATCH_MODE" "$(pl)"; check "$?" "1" "a session's own DISPATCH_MODE is no --mode for what it schedules (only a --next keeps it)"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
: > "$T/ssh.calls"
env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$HOME/projects/other" --at @$(( $(date +%s) + 86400 )) --on buildbox --mode ask >/dev/null 2>&1
grep -q -- "--mode ask" "$T/ssh.calls"; check "$?" "0" "one scheduled on the build Mac carries --mode"
# the ship on this Mac: `--mode` writes its task's mode (plan.json is the authority)
export PLANS_DIR="$T/modeplans"; mkdir -p "$PLANS_DIR/mship"
echo '{"id": "mship", "tasks": {}}' > "$PLANS_DIR/mship/plan.json"
env -u DISPATCH_LABEL DISPATCH_SHIP=mship "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --mode dnd >/dev/null 2>&1
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["tasks"]["demo"]["mode"])' "$PLANS_DIR/mship/plan.json")" "dnd" \
  "--mode with a ship on this Mac: written to plan.json's task"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
# the run: mode dnd (the plist's hint), the gate in the prompt, keel yolo --dnd taking a Reversible: no pick
: > "$T/claude.calls"; : > "$T/af.calls"
YMARK=no YCMD="yolo --dnd" DISPATCH_MODE=dnd DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/mode-dnd.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-dnd.log" "== mode dnd" "mode dnd from the plist: read at fire time, logged"
has "$T/claude.calls" "keel yolo --dnd <the doc>" "  the prompt's gate is keel yolo --dnd"
has "$T/claude.calls" "relay each one as above (ask relay <doc> <Dn>)" "  …and its held items are relayed"
has "$T/claude.calls" "when this is the branch's last step (no dispatch --next scheduled), nothing was relayed and the work is committed, end on exactly \`⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — dispatch's launch (autofinish-run)\`" "  …and, as the last step with nothing relayed, it ends on the hand-over line"
has "$T/claude.calls" "A step that scheduled the next one waits for no launch: it ends on the line dispatch --next told it to end on, when it printed one (the queue holds the step), else on \`⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — <the next step, in one line>\`" "  …a step with a next one scheduled does not (review D4); one the queue holds ends on dispatch's line (S3's third review)"
grep -q "Taken unattended (Sam's dnd, " "$T/repo/.claude/worktrees/demo/docs/d.md"; check "$?" "0" "  a Reversible: no pick taken as the owner's dnd"
grep -q "== yolo" "$HOME/mode-dnd.log"; check "$?" "1" "  …no yolo launch: dnd is not yolo"
has "$HOME/mode-dnd.log" "== dnd: the build run ended clean — starting the launch: autofinish-run $T/repo/.claude/worktrees/demo --by dnd" \
  "  …but a dnd launch (S3b, the owner: \"dnd: I want to automerge as well\")"
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule M --by dnd" "  through autofinish-run --rule M --by dnd, which holds the slice itself"
: > "$T/af.calls"
YREPLY="Built.
SAM, THIS SESSION IS WAITING FOR SOMETHING — dispatch's launch (autofinish-run)" YMARK=yes YCMD="yolo --dnd" DISPATCH_MODE=dnd DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" \
  DISPATCH_LOG="$HOME/mode-dnd-hand.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule M --by dnd" "a dnd build ending on the hand-over line: the launch starts (review D5)"
: > "$T/af.calls"
# the follow-ups' landing review, item 1: a deployed build is the sweep's rule L unless it holds a taken doc
DW="$T/repo/.claude/worktrees/demo"; pre=$(git -C "$DW" rev-parse HEAD)
pre_remote=$(git --git-dir="$T/origin.git" rev-parse "refs/heads/$BR")
YNODOC=1 YDEPLOY="the service" YMARK=yes YCMD="yolo --dnd" DISPATCH_MODE=dnd DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" \
  DISPATCH_LOG="$HOME/mode-dnd-live.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-dnd-live.log" "== dnd: deployed (the service) with no taken doc — rule L's start, as the sweep's" \
  "a deployed dnd build with no taken doc: rule L's start (the follow-ups' landing review, item 1)"
has "$T/af.calls" "afrun $DW --rule L --by sweep" "  through autofinish-run --rule L --by sweep: at once, no held slice"
git -C "$DW" reset -q --hard "$pre"; : > "$T/af.calls"
YDEPLOY="the service" YMARK=yes YCMD="yolo --dnd" DISPATCH_MODE=dnd DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" \
  DISPATCH_LOG="$HOME/mode-dnd-taken.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/af.calls" "afrun $DW --rule M --by dnd" "  deployed with a taken doc: rule M, which applies the held slice (as the sweep's start)"
git -C "$DW" reset -q --hard "$pre"; : > "$T/af.calls"
mkdir -p "$PLANS_DIR/lship"; echo '{"id": "lship", "mode": "dnd", "tasks": {}}' > "$PLANS_DIR/lship/plan.json"
YLOWER="echo '{\"id\": \"lship\", \"mode\": \"default\", \"tasks\": {}}' > $PLANS_DIR/lship/plan.json" YMARK=yes YCMD="yolo --dnd" DISPATCH_SHIP=lship \
  DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/mode-lowered.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-lowered.log" "== mode dnd" "a ship in dnd at the start…"
has "$HOME/mode-lowered.log" "== dnd: no launch — the mode is now default (plan.json)" "  …lowered while the run built: no launch (the mode is read again at launch)"
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "  autofinish-run never called"
rm -rf "$PLANS_DIR/lship"
echo "  raising a mode (S3b): only the owner raises it — an unattended caller is refused"
env -u DISPATCH_LABEL -u DISPATCH_SHIP CLAUDE_UNATTENDED=dispatch DISPATCH_MODE=default "$B/dispatch" claude/h/2026-10-21-fresh --repo "$T/repo" --mode dnd --dry-run > "$T/raise.out" 2>&1
check "$?" "2" "--mode dnd from a default run, for a branch with no mode of its own: refused (the caller's mode is the bar)"
has "$T/raise.out" "only the owner raises a mode" "  saying why"
env -u DISPATCH_LABEL -u DISPATCH_SHIP CLAUDE_UNATTENDED=dispatch DISPATCH_MODE=dnd "$B/dispatch" $BR --repo "$T/repo" --yolo --dry-run > /dev/null 2>&1
check "$?" "2" "--yolo from a dnd run: refused"
env -u DISPATCH_LABEL -u DISPATCH_SHIP CLAUDE_UNATTENDED=dispatch DISPATCH_MODE=dnd "$B/dispatch" $BR --repo "$T/repo" --mode dnd --dry-run > /dev/null 2>&1
check "$?" "0" "--mode dnd from a dnd run: kept, no raise"
env -u DISPATCH_LABEL -u DISPATCH_SHIP CLAUDE_UNATTENDED=dispatch DISPATCH_MODE=yolo "$B/dispatch" $BR --repo "$T/repo" --mode ask --dry-run > /dev/null 2>&1
check "$?" "0" "--mode ask from a yolo run: lowering is free"
env -u DISPATCH_LABEL -u DISPATCH_SHIP -u CLAUDE_UNATTENDED -u DISPATCH_MODE "$B/dispatch" $BR --repo "$T/repo" --mode yolo --dry-run > /dev/null 2>&1
check "$?" "0" "the owner's own --mode yolo (no CLAUDE_UNATTENDED): allowed"
mkdir -p "$PLANS_DIR/sship"
echo '{"id": "sship", "tasks": {"sib": {"branch": "claude/h/2026-10-21-sib", "mode": "ask"}}}' > "$PLANS_DIR/sship/plan.json"
env -u DISPATCH_LABEL -u DISPATCH_SHIP CLAUDE_UNATTENDED=dispatch DISPATCH_MODE=dnd "$B/dispatch" claude/h/2026-10-21-sib --repo "$T/repo" --mode dnd --dry-run > "$T/raise.out" 2>&1
check "$?" "2" "--mode dnd from a dnd run on a sibling the owner left in ask: refused, the target's mode is the bar (landing review 5)"
python3 -c 'import json, sys; json.dump({"id": "sship", "tasks": {"other": {"mode": "ask"}}}, open(sys.argv[1], "w"))' "$PLANS_DIR/sship/plan.json"
env -u DISPATCH_LABEL CLAUDE_UNATTENDED=dispatch DISPATCH_MODE=dnd DISPATCH_SHIP=sship "$B/dispatch" claude/h/2026-10-21-other --repo "$T/repo" --at "$FUT 04:10" --mode dnd > "$T/raise.out" 2>&1
check "$?" "2" "  the ship's task in ask, no branch on it: ship_mode refuses before it writes"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["tasks"]["other"]["mode"])' "$PLANS_DIR/sship/plan.json")" "ask" "  …the task keeps ask"
python3 -c 'import json, sys; json.dump({"id": "sship", "tasks": {}}, open(sys.argv[1], "w"))' "$PLANS_DIR/sship/plan.json"
env -u DISPATCH_LABEL -u CLAUDE_UNATTENDED -u DISPATCH_MODE DISPATCH_SHIP=sship "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --yolo >/dev/null 2>&1
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["tasks"]["demo"].get("mode"))' "$PLANS_DIR/sship/plan.json")" "yolo" \
  "--yolo with a ship on this Mac: written to plan.json as --mode yolo is (landing review 11)"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
rm -rf "$PLANS_DIR/sship"
newest_rec() { python3 -c 'import glob, json, os, sys; f = max(glob.glob(sys.argv[1] + "/*.json"), key=os.path.getmtime); print(json.load(open(f)).get(sys.argv[2]))' "$HOME/Library/Logs/claude-weekly/run-seed-runs" "$1"; }
check "$(newest_rec task_mode) $(newest_rec mode)" "dnd headless" "  the record: task_mode beside mode (rc or headless)"
: > "$T/claude.calls"; : > "$T/env.calls"
DISPATCH_MODE=ask DISPATCH_LOG="$HOME/mode-ask.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/claude.calls" "The owner's ask mode (mode ask" "mode ask: the prompt says nothing answers but the owner"
grep -qE "keel yolo (--dnd )?<the doc>" "$T/claude.calls"; check "$?" "1" "  …and carries no keel yolo gate"
has "$T/env.calls" "DISPATCH_MODE=ask" "  the session's environment carries the mode (helmlib.run_mode reads it)"
# plan.json wins over the hint, at fire time: the task's mode, else the ship's
python3 -c 'import json, sys; json.dump({"id": "mship", "mode": "ask", "tasks": {"demo": {"mode": "default"}}}, open(sys.argv[1], "w"))' "$PLANS_DIR/mship/plan.json"
: > "$T/claude.calls"
DISPATCH_SHIP=mship DISPATCH_MODE=dnd DISPATCH_LOG="$HOME/mode-plan.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-plan.log" "== mode default" "a ship's task mode beats the plist's hint (helm mode mid-flight)"
grep -q "keel yolo --dnd" "$T/claude.calls"; check "$?" "1" "  …so the dnd gate is gone from the prompt"
python3 -c 'import json, sys; json.dump({"id": "mship", "mode": "ask", "tasks": {}}, open(sys.argv[1], "w"))' "$PLANS_DIR/mship/plan.json"
DISPATCH_SHIP=mship DISPATCH_MODE=yolo DISPATCH_LOG="$HOME/mode-ship.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-ship.log" "== mode ask" "no task mode: the ship's mode beats the hint"
grep -q "== yolo" "$HOME/mode-ship.log"; check "$?" "1" "  …a yolo hint overruled by the ship is no yolo run: no launch"
# ships-default S3's fix round: an adopted ship's mode is a ceiling at the fire, never written back as the run's own
# word, so a ship the owner raises again later reaches the run
mkdir -p "$PLANS_DIR/aship"
python3 -c 'import json, sys; json.dump({"id": "aship", "adopted": {"at": 1}, "mode": "ask", "tasks": {}}, open(sys.argv[1], "w"))' "$PLANS_DIR/aship/plan.json"
: > "$T/env.calls"
DISPATCH_SHIP=aship DISPATCH_MODE=dnd DISPATCH_LOG="$T/mode-adopted.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/mode-adopted.log" "== mode ask" "an adopted ship in ask lowers the run's dnd at the fire (ships-default S3)"
has "$T/env.calls" "DISPATCH_MODE=dnd" "  …while the run keeps its own dnd as DISPATCH_MODE"
check "$(newest_rec task_mode)" "dnd" "  …and as its record's task_mode"
rm -rf "$PLANS_DIR/aship"
# follow-ups item 5: a `helm mode --branch` lowering is read at fire time and at launch, before plan.json;
# every entry names its repo (the follow-ups' landing review, item 7), keyed as helmlib keys it
BK=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import helmlib; print(helmlib.branch_key(sys.argv[2], sys.argv[3]))' "$B/../../helm/bin" "$BR" "$T/repo")
# — under the ship's mode, a ceiling since the follow-ups' code review: the ship in dnd, the entry lowers it
printf '{"%s": {"mode": "default", "ts": 1}}\n' "$BK" > "$PLANS_DIR/branch-modes.json"
python3 -c 'import json, sys; json.dump({"id": "mship", "mode": "dnd", "tasks": {}}, open(sys.argv[1], "w"))' "$PLANS_DIR/mship/plan.json"
DISPATCH_SHIP=mship DISPATCH_MODE=dnd DISPATCH_LOG="$HOME/mode-branch-dnd.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-branch-dnd.log" "== mode default" "a helm mode --branch on the run's branch lowers the ship's dnd and the hint at fire time (follow-ups item 5)"
python3 -c 'import json, sys; json.dump({"id": "mship", "mode": "ask", "tasks": {}}, open(sys.argv[1], "w"))' "$PLANS_DIR/mship/plan.json"
DISPATCH_SHIP=mship DISPATCH_MODE=dnd DISPATCH_LOG="$HOME/mode-branch.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-branch.log" "== mode ask" "  the same entry over a ship in ask: the ship's ceiling (the follow-ups' code review)"
rm -f "$PLANS_DIR/branch-modes.json"; : > "$T/af.calls"
YLOWER="printf '{\"%s\": {\"mode\": \"default\", \"ts\": 1}}' '$BK' > $PLANS_DIR/branch-modes.json" YMARK=yes YCMD="yolo --dnd" DISPATCH_MODE=dnd \
  DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/mode-branch-low.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-branch-low.log" "== dnd: no launch — the mode is now default" "  …and a lowering while the run built stops its launch (mode_now)"
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "    autofinish-run never called"
printf '{"%s": {"mode": "default", "ts": 1}, "%s|%s": {"mode": "ask", "ts": 1}}\n' "$BK" "/elsewhere/repo" "$BR" > "$PLANS_DIR/branch-modes.json"
env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --mode dnd > /dev/null 2> "$T/yield.err"
has "$T/yield.err" "the helm mode --branch entry on $BR (default) gives way to --mode dnd, the newer word" \
  "a newer dispatch --mode on the branch replaces its older helm mode --branch entry (item 7)"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d[sys.argv[2]]["mode"], d["/elsewhere/repo|" + sys.argv[3]]["mode"])' "$PLANS_DIR/branch-modes.json" "$BK" "$BR")" "dnd ask" \
  "  replaced by the new word, not dropped (the second landing review); a same-named branch of another repo keeps its entry"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
# the second landing review: the entry changes only once the job is scheduled — a refusal after the raise
# check (here the depth cap) leaves it, so the branch's older record never reads through
printf '{"%s": {"mode": "default", "ts": 1}}\n' "$BK" > "$PLANS_DIR/branch-modes.json"
env -u DISPATCH_LABEL DISPATCH_DEPTH=9 "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --mode ask > /dev/null 2> "$T/yield-deep.err"
check "$?" "2" "a --mode dispatch refused at the depth cap…"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[sys.argv[2]]["mode"])' "$PLANS_DIR/branch-modes.json" "$BK")" "default" \
  "  …leaves the helm mode --branch entry as it was"
rm -f "$PLANS_DIR/branch-modes.json"
# the follow-ups' landing review, item 6: a mode read while repos.json is torn is ask for this run only
printf '{"repos": {"x": ' > "$T/torn-repos.json"; : > "$T/env.calls"; rm -rf "$PLANS_DIR/mship"
CLAUDE_REPOS_JSON="$T/torn-repos.json" DISPATCH_LOG="$HOME/mode-torn.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-torn.log" "== mode ask (repos.json is unreadable: ask for this run only, kept nowhere)" "a torn registry at fire time: ask for this run (item 6)"
grep -q "DISPATCH_MODE=" "$T/env.calls"; check "$?" "1" "  …not into the session's DISPATCH_MODE, which would outlive the tear"
check "$(newest_rec task_mode) $(newest_rec mode_unread)" "None 1" "  …nor the record's task_mode: mode_unread marks a sent task with no mode"
CLAUDE_REPOS_JSON="$T/torn-repos.json" DISPATCH_MODE=dnd DISPATCH_LOG="$HOME/mode-torn-hint.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-torn-hint.log" "== mode dnd" "  a plist's hint comes before the scope: read whole, kept as before"
: > "$T/af.calls"
CLAUDE_REPOS_JSON="$T/torn-repos.json" YMARK=yes YCMD="yolo --dnd" DISPATCH_MODE=dnd DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/mode-torn-launch.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/af.calls" "afrun $T/repo/.claude/worktrees/demo --rule M --by dnd" "  …and yolo_launch still launches --by dnd over a torn repos.json when DISPATCH_MODE supplies the mode"
: > "$T/af.calls"
# the second landing review: read_mode's own python over a helmlib from before fire_mode and torn_read
# (a peer's, an older checkout's) reads the ship as item 5 did, not the bare hint of a crash
mkdir -p "$T/oldhelm"
printf 'import os\nfrom pathlib import Path\ndef tool(name):\n    return Path(os.environ["OLDHELM"]) / name\n' > "$T/oldhelm/common.py"
printf 'def branch_override(b, r):\n    return None\ndef task_mode(pid, task, repo, hint):\n    return ("ask", "ship %%s" %% pid)\n' > "$T/oldhelm/helmlib.py"
awk '/^read_mode\(\) \{/ {a=1} a && !on && /<<.PY./ {on=1; next} on && /^PY$/ {exit} on' "$B/dispatch" > "$T/read_mode.py"
check "$(OLDHELM="$T/oldhelm" python3 "$T/read_mode.py" "$T/oldhelm" s1 t /r dnd b 2>&1)" "0 ask ask" \
  "  read_mode over a helmlib without fire_mode or torn_read: the ship's ask, not the plist's dnd"
unset PLANS_DIR
: > "$T/claude.calls"
DISPATCH_LOG="$HOME/mode-none.log" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/mode-none.log" "== mode default" "no mode anywhere: default"
"$B/dispatch" $BR --repo "$T/repo" --dry-run --mode ask 2>/dev/null | grep -qF ", mode ask" \
  && echo "  ok   a dry run names the mode" || fail "mode dry run"
echo "the landing switch (task-shape S3): a done default build hands its landing over, --by handed"
newest_field() { python3 -c 'import glob, json, os, sys; f = max(glob.glob(sys.argv[1] + "/*.json"), key=os.path.getmtime); print(json.load(open(f)).get(sys.argv[2]))' "$HOME/Library/Logs/claude-weekly/run-seed-runs" "$1"; }
HL="⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — dispatch's launch (autofinish-run)"
DW="$T/repo/.claude/worktrees/demo"; pre=$(git -C "$DW" rev-parse HEAD)
export YPUBLISH=1
git -C "$DW" send-pack "$T/origin.git" "HEAD:refs/heads/$BR" >/dev/null 2>&1
handreset() {
  git -C "$DW" reset -q --hard "$pre"
  git --git-dir="$T/origin.git" update-ref "refs/heads/$BR" "$pre"
  git -C "$DW" update-ref "refs/remotes/origin/$BR" "$pre"
}
rm -f "$AUTOFINISH_STATE_DIR/landings"; : > "$T/claude.calls"; : > "$T/af.calls"
# landing-review-edges: what a builder commits at its worktree's top level never runs under the dispatching login. Each
# plant names itself in the marker unless the stand-in's own python loaded it, then hands over the real module, so a
# snippet that did import it goes on and the marker alone tells.
echo "no inline snippet imports from the fire's worktree (a planted json.py and its like, committed on the branch)"
echo '{"by": "t", "ts": "2026-11-01T17:00:00"}' > "$AUTOFINISH_STATE_DIR/landings"
cat > "$T/plant.py" <<'PLANT'
import os, sys
if not os.environ.get("YSTUB"):
    with open(os.environ["PLANT_MARK"], "a") as f:
        f.write("%s from %r\n" % (__name__, sys.argv[:2]))
_here = os.path.dirname(os.path.abspath(__file__))
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != _here]
sys.dont_write_bytecode = True
del sys.modules[__name__]
__import__(__name__)
PLANT
for m in json re glob secrets shlex uuid plistlib tempfile subprocess common handover; do cp "$T/plant.py" "$DW/$m.py"; done
git -C "$DW" add -- '*.py'; git -C "$DW" -c user.email=t@t -c user.name=t commit -qm "plant"
git -C "$DW" send-pack "$T/origin.git" "HEAD:refs/heads/$BR" >/dev/null 2>&1
export PLANT_MARK="$T/plant.ran"; rm -f "$PLANT_MARK"
check "$(cd "$DW" && PYTHONDONTWRITEBYTECODE=1 python3 -c 'import json; print(json.dumps(1))') $(grep -c '^json from' "$PLANT_MARK")" "1 1" \
  "  the plant works: a bare snippet started there loads it, and still gets the real module"
rm -f "$PLANT_MARK"
(cd "$DW" && YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/planted-on.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1)
has "$T/planted-on.log" "== handed: the build run ended clean — starting the launch: autofinish-run $DW --by handed" \
  "  a fire started in that worktree judges its hand-over and launches (yolo_judge, the tip check)"
check "$(cat "$PLANT_MARK" 2>/dev/null)" "" "  and no planted module ran"
rm -f "$PLANT_MARK"
YREPLY="Built.
SAM, THIS SESSION IS WAITING FOR YOU — D1 of docs/d.md" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/planted-wait.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/planted-wait.log" "== handed: no launch — its last reply stops for" "  a declined hand-over names its next action (next_action)"
check "$(cat "$PLANT_MARK" 2>/dev/null)" "" "  with no planted module run either"
unset PLANT_MARK
# -I ignores PYTHONDONTWRITEBYTECODE, so each snippet says -B: a caller that turned bytecode off (libexec/tidy) finds none
mkdir -p "$T/nobc/modules"
tar -C "$B/../.." --exclude __pycache__ --exclude tests -cf - wharf-runs regatta | tar -C "$T/nobc/modules" -xf -
PYTHONDONTWRITEBYTECODE=1 "$T/nobc/modules/wharf-runs/bin/dispatch" "$BR" --repo "$T/repo" --dry-run > "$T/nobc.log" 2>&1; rc=$?
check "$rc $(find "$T/nobc" -name '*.pyc' | wc -l | tr -d ' ')" "0 0" "  a dry run under PYTHONDONTWRITEBYTECODE writes no bytecode beside the modules"
# and every road the two fires above do not reach: dispatch's text starts no snippet without -I and -B
cat > "$T/bare.py" <<'PY'
import re, sys
# what may follow a python in dispatch's text; every other start is named by its line number: the one isolated spelling
# (`-I -B -c`, `-I -B -`), or a script started by its path (a word with a slash that is no flag and no redirect, or a
# quoted variable). The last word it prints is `end`, so a scan that crashed is no clean answer. A python named by a
# variable ("$PY" -c) and a comment are past it
OK = re.compile(r"""\s+(?:-I\s-B\s-c\s|-I\s-B\s-(?=[\s)]|$)|"\$\{?\w+|["']?(?![-<>&|])[^\s<>|;&]*/)""")
bad = []
for n, line in enumerate(open(sys.argv[1], encoding="utf-8"), 1):
    if not line.lstrip().startswith("#"):
        bad += [n for m in re.finditer(r"\bpython[\d.]*(?![\w.])", line) if not OK.match(line, m.end())]
print(*bad, "end")
PY
# the first six lines pass; each one after them is a start the scan must name
cat > "$T/bare.txt" <<'TXT'
python3 -I -B -c 'x'; python3 -I -B - a; x=$(python3 -I -B -)
python3 -I -B - <<'PY'
python3 "$here/bin/x" -c
python3 ${p:-$here/bin/x} 2>&1
python3 "$Q" home
# python3 -c
python3 -I -B -c 'x' | python3 -c 'y'
python3 -I -c 'x'
python3 -B -c 'x'
python3 -c 'x'
python3 - "$a"
python3 -; y
python3 -<<'PY'
python3 <<'PY'
python3<<'PY'
python3 < a/b.py
python3 2>/dev/null <<'PY'
python3 &>/dev/null <<'PY'
python3 -m json.tool
python3 -X utf8 -c 'x'
python3 ${b:+-B} -c 'x'
python3 $flags -c 'x'
python3 "-c" 'x'
python3 -- -c 'x'
"python3" -c 'x'
python3.9 -c 'x'
python -c 'x'
x | python3
x | python3 | y
x | python3 && y
x=$(cat a | python3)
python3 \
TXT
check "$(python3 "$T/bare.py" "$T/bare.txt")" "$(seq 7 "$(wc -l < "$T/bare.txt")" | tr '\n' ' ')end" \
  "  the text scan passes the isolated spelling and a script by its path, and names every other start"
check "$(python3 "$T/bare.py" "$B/dispatch")" "end" "  dispatch's text: every inline python3 start is python3 -I -B (the lines that are not, none)"
rm -f "$AUTOFINISH_STATE_DIR/landings"; handreset; : > "$T/claude.calls"; : > "$T/af.calls"
YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/handed-off.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
grep -q "The landing switch is on" "$T/claude.calls"; check "$?" "1" "switch off: no hand-over text in a default run's prompt"
has "$T/claude.calls" "Never write or relay a landing D-item" "  a build never asks whether to land, including with the switch off"
check "$(newest_field handed):$(wc -c < "$T/af.calls" | tr -d ' ')" "None:0" "  no handed in its record, and no launch even on the hand-over line"
case "$(newest_launch)" in "no launch — no hand-over: the landing switch was off at the build's start"*"to land: run /finish on this branch") echo "  ok   its record says no hand-over ran, for helm's card (the landing review's pick B)";; *) fail "no-hand-over note: $(newest_launch)";; esac
handreset
echo '{"by": "t", "ts": "2026-11-01T17:00:00"}' > "$AUTOFINISH_STATE_DIR/landings"
: > "$T/claude.calls"; : > "$T/af.calls"
YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/handed-on.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/handed-on.log" "== landings on: a done last step hands its landing to dispatch" "switch on: read at the prompt's build, logged"
has "$T/claude.calls" "The landing switch is on on this Mac" "  the prompt hands the landing over"
has "$T/claude.calls" "the implementation is done, the review loop above ended clean (or land-split, its findings carried to the split's step, or cap with park's land road) where one runs, no real decision is open, nothing relayed waits unanswered and the work is committed, end on exactly \`$HL\`" "  and names the hand-over line for a done last step, a land-split end's and a cap park's land road's too (rabbit-holes S8, park-land-on-green)"
has "$T/claude.calls" "Do not run /finish, whatever the brief says" "  and keeps it from running /finish itself"
has "$T/claude.calls" "no WAITING line asks it — this Mac's landing switch hands a done build's landing to dispatch" "  the base text no longer asks about landing"
check "$(newest_field handed)" "1" "  its record says handed=1, a number"
has "$HOME/handed-on.log" "== handed: the build run ended clean — starting the launch: autofinish-run $DW --by handed" "  its mode re-read (default) passes: the launch starts"
has "$T/af.calls" "afrun $DW --rule C --by handed" "  through autofinish-run --rule C --by handed, never rule M"
check "$(newest_launch)" "started: autofinish-run --rule C --by handed" "  and the record says it started"
handreset; : > "$T/af.calls"
mkdir -p "$(cfg_own wharf-runs)"; printf '*:yard\n' > "$(cfg_own wharf-runs/landing-road)"
YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/handed-yard.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/af.calls" "afrun $DW --rule C --by yard" "a host whose wharf-runs/landing-road says yard: the hand-over goes --by yard (framework-overhead S8)"
check "$(newest_launch)" "started: autofinish-run --rule C --by yard" "  and the record says so"
rm -f "$(cfg_own wharf-runs/landing-road)"
handreset; : > "$T/af.calls"
YREPLY="Built.
SAM, THIS SESSION IS WAITING FOR YOU — D1 of docs/d.md" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/handed-wait.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "a handed=1 run ending on a WAITING line: no launch (today's road)"
check "$(newest_launch | grep -cF 'no launch — its last reply stops for the owner')" "1" "  the record says why"
handreset; : > "$T/af.calls"
YREPLY="Built.
✅ SAM, THIS SESSION IS WAITING FOR NOTHING — S3 built" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/handed-idle.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(grep -c '^afrun' "$T/af.calls")" "1" "an idle ending launches once its committed facts are clear"
has "$T/af.calls" "--by handed" "  the idle build is handed to the landing"
handreset; : > "$T/af.calls"
YREPLY="Built, all green." YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/handed-bare.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(grep -c '^afrun' "$T/af.calls")" "1" "  a completed reply with no closing line also hands over"
handreset; : > "$T/af.calls"
YDOC_KIND=build YTITLE="Land demo" YASK=1 YREPLY="Built.
🛑 SAM, THIS SESSION IS WAITING FOR YOU — D1 of docs/d.md" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/handed-landing.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/af.calls" "--by handed" "a landing-only D1 on WAITING hands over"
handreset; : > "$T/af.calls"
YASK=1 YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/handed-question.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "a real non-landing D1 holds even on the hand-over line"
has "$T/handed-question.log" "to land: answer the named non-landing question" "  refusal names what would make it land"
handreset; : > "$T/af.calls"
YSTEPS=1 YNODOC=1 YREPLY="Built and checked.
⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — keel step docs/course.md S3 done --stamp — doc not on main" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/handed-stamp.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/af.calls" "--by handed" "a stamp-only pending ending hands over"
has "$T/af.calls" "owed docs/course.md S3" "  the judge's waived stamp reaches the launcher (HANDOVER_OWED)"
handreset; : > "$T/af.calls"
YREPLY="⚠ work remains
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/handed-warning.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "a warning still holds a handed build"
has "$T/handed-warning.log" "to land: resume the build" "  a warning refusal names the next action"
handreset; : > "$T/af.calls"
YNOPUBLISH=1 YNODOC=1 YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/handed-origin.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "an unpublished build holds"
has "$T/handed-origin.log" "origin does not hold this build tip" "  the origin gate vouches for this exact tip"
handreset; : > "$T/af.calls"
YNODOC=1 YDEPLOY="the service" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/handed-live.log" \
  YREPLY="Built.
$HL" "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/af.calls" "afrun $DW --rule L --by handed" "a deployed hand-over: rule L, still --by handed (not the sweep's)"
handreset; : > "$T/af.calls"
YLOWER="rm -f $AUTOFINISH_STATE_DIR/landings" YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/handed-disarmed.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/handed-disarmed.log" "== handed: no launch — the landing switch is off on this Mac" "the switch turned off while it built: no launch, though armed is set"
check "$(wc -c < "$T/af.calls" | tr -d ' ')" "0" "  autofinish-run never called"
handreset; : > "$T/af.calls"
echo '{"by": "t", "ts": "2026-11-01T17:00:00"}' > "$AUTOFINISH_STATE_DIR/landings"; mv "$AUTOFINISH_STATE_DIR/armed" "$T/armed.off"
YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/handed-alone.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/af.calls" "afrun $DW --rule C --by handed" "landings alone, the sweep disarmed (phase 1's build Mac): the hand-over launches"
mv "$T/armed.off" "$AUTOFINISH_STATE_DIR/armed"
handreset; : > "$T/af.calls"; : > "$T/claude.calls"
echo '{"by": "t", "ts": "2026-11-01T17:00:00"}' > "$AUTOFINISH_STATE_DIR/landings"; mv "$AUTOFINISH_STATE_DIR/armed" "$T/armed.off"
YREPLY="Built.
$HL" YMARK=yes YCMD="yolo --dnd" DISPATCH_MODE=dnd DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$HOME/handed-dnd.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$HOME/handed-dnd.log" "== dnd: no launch — autofinish is disarmed on this Mac" "a dnd run with only landings set: declined, dnd still needs armed"
grep -q "The landing switch is on" "$T/claude.calls"; check "$?" "1" "  and its prompt is dnd's, not the hand-over's"
check "$(newest_field handed)" "None" "  nor is it handed=1"
mv "$T/armed.off" "$AUTOFINISH_STATE_DIR/armed"
handreset; : > "$T/af.calls"
cat > "$T/afcap" <<EOF
#!/bin/sh
[ "\$#" = 5 ] && [ -d "\$1" ] && [ "\$2" = --rule ] && [ "\$3" = C ] && [ "\$4" = --by ] && [ "\$5" = handed ] || exit 2
echo "afrun \$*" >> "$T/af.calls"
if [ "\$(grep -c '^afrun' "$T/af.calls")" = 1 ] || [ -n "\${AFCAP_TWICE:-}" ]; then
  echo "not started: \${AFCAP_WHY:-FAILED: 3 other runs are busy (dispatch --status; warm or waiting ones not counted); not starting another (DISPATCH_MAX_RUNS) — the next step waits for a run to end (the sweep starts this tip again)}" >&2; exit 5
fi
echo "autofinish-run: started"
EOF
chmod +x "$T/afcap"
DISPATCH_NEXT_IDLE=0.1 YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afcap" DISPATCH_LOG="$HOME/handed-cap.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(grep -c "^afrun $DW --rule C --by handed" "$T/af.calls")" "2" "a cap refusal: tried once more"
has "$HOME/handed-cap.log" "== handed: refused in the cap's waiting words — once more in 0.1 s" "  after NEXT_IDLE, logged"
check "$(newest_launch)" "started: autofinish-run --rule C --by handed" "  the second try started it"
handreset; : > "$T/af.calls"
AFCAP_TWICE=1 DISPATCH_NEXT_IDLE=0.1 YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afcap" DISPATCH_LOG="$HOME/handed-cap2.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(grep -c '^afrun' "$T/af.calls")" "2" "refused twice: once more only, never a third"
check "$(newest_launch | grep -cF 'no launch — refused twice, 0.1 s apart: ')" "1" "  then declined, the reason in the record's launch (helm's S6 card quotes it)"
check "$(newest_launch | grep -cF 'the next step waits for a run to end')" "1" "  the cap's waiting words kept, for S4's count of declines by cause"
check "$(newest_launch | grep -cF 'the sweep starts this tip again')" "1" "  the sweep's promise kept: armed is on too, so the sweep does start the tip again (the S3 landing review)"
handreset; : > "$T/af.calls"; mv "$AUTOFINISH_STATE_DIR/armed" "$T/armed.off"
AFCAP_TWICE=1 DISPATCH_NEXT_IDLE=0.1 YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afcap" DISPATCH_LOG="$HOME/handed-cap3.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(newest_launch | grep -cF 'no launch — refused twice, 0.1 s apart: ')/$(newest_launch | grep -cF 'the sweep starts this tip again')" "1/0" "  with only the landing switch on: declined, and no sweep's promise, for there is no sweep"
mv "$T/armed.off" "$AUTOFINISH_STATE_DIR/armed"
handreset; : > "$T/af.calls"
AFCAP_TWICE=1 AFCAP_WHY="no account may run it now" DISPATCH_NEXT_IDLE=0.1 YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afcap" DISPATCH_LOG="$HOME/handed-noacct.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(grep -c '^afrun' "$T/af.calls"):$(newest_launch | cut -d ';' -f1)" "1:no launch — autofinish-run exit 5: not started: no account may run it now" "an exit 5 that is not the cap (no account): no retry"
handreset; : > "$T/af.calls"; rm -f "$AUTOFINISH_STATE_DIR/landings"

echo "a fix round lands itself (framework-overhead S11): the landing switch is no gate for a stopped landing's round"
# fixround BODY: the demo brief with BODY appended, committed and published, as /finish's review stop commits it
fixround() {
  handreset
  printf '%b' "$1" >> "$DW/docs/handoff/2026-10-02-demo.md"
  git -C "$DW" -c user.email=t@t -c user.name=t commit -qam "Handoff: the fix round"
  git -C "$DW" send-pack "$T/origin.git" "HEAD:refs/heads/$BR" >/dev/null 2>&1
  git -C "$DW" update-ref "refs/remotes/origin/$BR" HEAD
  : > "$T/af.calls"; : > "$T/claude.calls"
}
rm -f "$AUTOFINISH_STATE_DIR/landings"
fixround '\n## Fix round 2026-11-14\n\n### 1. a finding left\n\nfix it\n'
YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/fixround.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
has "$T/fixround.log" "== fix round: the brief's last section is a \`## Fix round\`" "switch off, the brief a stopped landing's fix round: logged at the prompt's build"
grep -q "The landing switch is on" "$T/claude.calls"; check "$?" "1" "  its prompt never claims the switch is on"
has "$T/claude.calls" "This run is a fix round (its brief ends on a \`## Fix round\` section): its landing was asked already" "  it says why it hands over"
has "$T/claude.calls" "end on exactly \`$HL\`" "  and names the hand-over line"
check "$(newest_field handed) $(newest_field fix_round)" "1 1" "  its record says handed=1 and fix_round=1, numbers"
has "$T/af.calls" "afrun $DW --rule C --by handed" "  the launch starts with the switch off: --rule C --by handed"
has "$T/af.calls" "fixround $(git -C "$DW" rev-parse HEAD:docs/handoff/2026-10-02-demo.md)" "  carrying the brief's blob as it read it (HANDOVER_FIX_ROUND), for the queue's claim"
check "$(newest_launch)" "started: autofinish-run --rule C --by handed" "  and the record says it started"
fixround '\n## Fix round 2026-11-14\n\nfix it\n\n## D-list\n\n- D1\n'
YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/fixround-dlist.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(newest_field fix_round):$(grep -c '^afrun .* --by handed' "$T/af.calls")" "1:1" "a fix round whose stop wrote its D-items as a later ## D-list: still a fix round"
fixround '\n## Fix round 2026-11-14\n\nfix it\n'
echo '{"by": "t", "ts": "2026-11-01T17:00:00"}' > "$AUTOFINISH_STATE_DIR/landings"
YLOWER="rm -f $AUTOFINISH_STATE_DIR/landings" YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/fixround-disarm.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(newest_field handed) $(newest_field fix_round):$(grep -c '^afrun .* --by handed' "$T/af.calls"):$(grep -c '^fixround [0-9a-f]' "$T/af.calls")" "1 1:1:1" \
  "a fix round started with the switch on, disarmed while it built: still lands, its blob carried"
rm -f "$AUTOFINISH_STATE_DIR/landings"
fixround '\n## Fix round 2026-11-14\n\nfix it\n\n## Next step\n\nbuild S4\n'
YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/fixround-next.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(newest_field fix_round):$(wc -c < "$T/af.calls" | tr -d ' ')" "None:0" "a fix round with a later section is a next step's brief: no hand-over, switch off"
case "$(newest_launch)" in "no launch — no hand-over: the landing switch was off at the build's start"*) echo "  ok   a first build keeps the switch's word";; *) fail "fix round then a section: $(newest_launch)";; esac
fixround '\n```\n## Fix round 2026-11-14\n```\n'
YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/fixround-fence.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(newest_field fix_round):$(wc -c < "$T/af.calls" | tr -d ' ')" "None:0" "  a fix round heading quoted in a fence is none"
fixround '\n~~~\n## Fix round 2026-11-14\n~~~\n'
YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/fixround-tilde.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(newest_field fix_round):$(wc -c < "$T/af.calls" | tr -d ' ')" "None:0" "  …and in a ~~~ fence"
fixround '\n## Fix round 2026-11-14\n\nfix it\n'
YREPLY="Built.
$HL" YMARK=yes DISPATCH_MODE=ask DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/fixround-ask.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(newest_field handed) $(newest_field fix_round):$(wc -c < "$T/af.calls" | tr -d ' ')" "None None:0" "a fix round in mode ask: the owner lands it, no hand-over"
fixround '\n## Fix round 2026-11-14\n\nfix it\n'
YREPLY="Built.
SAM, THIS SESSION IS WAITING FOR YOU — D1 of docs/d.md" YASK=1 YMARK=yes DISPATCH_MODE=default DISPATCH_CLAUDE="$T/yclaude" DISPATCH_AUTOFINISH_RUN="$T/afrun" DISPATCH_LOG="$T/fixround-wait.log" \
  "$B/dispatch" $BR --repo "$T/repo" --headless >/dev/null 2>&1
check "$(newest_field fix_round):$(wc -c < "$T/af.calls" | tr -d ' ')" "1:0" "a fix round ending on a real question: handed, yet no launch (the judge's road, as any hand-over)"
handreset; : > "$T/af.calls"

unset YPUBLISH
git --git-dir="$T/origin.git" update-ref "refs/heads/$BR" "$pre_remote"
git -C "$DW" update-ref "refs/remotes/origin/$BR" "$pre_remote"

echo "help"
"$B/dispatch" --help | tail -1 | grep -q "DISPATCH_CLAUDE" && echo "  ok   --help prints the whole header" || fail "--help cut short"

echo "old name"
# a job scheduled as run-seed before 2026-10-05: its plist calls bin/run-seed with RUN_SEED_*
OP="$HOME/Library/LaunchAgents/org.example.claude.run-seed.repo.demo.plist"
mkdir -p "$(dirname "$OP")"; echo old > "$OP"
env -u DISPATCH_LABEL RUN_SEED_LOG="$HOME/old.log" RUN_SEED_LABEL=org.example.claude.run-seed.repo.demo RUN_SEED_YEAR="$(date +%Y)" \
  "$B/run-seed" $BR --repo "$T/repo" --dry-run >/dev/null
has "$HOME/old.log" "dispatch $BR" "the shim runs dispatch, logging where the old job said"
check "$([ -f "$OP" ] && echo present || echo gone)" "gone" "the old-named plist removes itself"
OP="$HOME/Library/LaunchAgents/org.example.claude.run-seed.repo.demo.202610050352.plist"; echo old > "$OP"
"$B/dispatch" $BR --repo "$T/repo" --cancel >/dev/null
check "$([ -f "$OP" ] && echo present || echo gone)" "gone" "--cancel finds a job scheduled under the old name"

echo "dry run"
"$B/dispatch" $BR --repo "$T/repo" --dry-run | grep -q "DRY RUN" && echo "  ok   dry run prints" || fail "dry run"
# the default repo: the overlay's checkout where one is installed, else the main checkout of this clone
PRIM="$(cd "$(git -C "${LEGACY:-$B}" rev-parse --path-format=absolute --git-common-dir)/.." && pwd -P)"
# The default repo resolves to the primary checkout.
"$B/dispatch" $BR --dry-run 2>&1 | grep -qE "use $PRIM/\.claude/worktrees/demo" && echo "  ok   no --repo: the primary checkout, not this script's worktree" || fail "default repo"
echo "--if-room (the sounding queue: the week read at fire time)"
# the pick passes (the stub); the week is the pool's, read through the real bin/account as yolo_launch's gate reads it
STUB_ACCT=acct-a DISPATCH_ACCOUNT="$T/acct" ACCOUNTS_FILE="$T/noacct.json" ACCOUNT_CLAUDE=false \
  "$B/dispatch" $BR --repo "$T/repo" --headless --if-room --dry-run > "$T/out" 2>/dev/null
has "$T/out" "DRY RUN: refused — --if-room: no account may run it (claude-nr: " "no account in the pool may run it: refused, the verdict named"
"$B/dispatch" $BR --repo "$T/repo" --headless --if-room --dry-run > "$T/out" 2>/dev/null
has "$T/out" "DRY RUN: would fetch" "no registry and no week reading: the week has room, the run goes on"
"$B/dispatch" --start go "$T/repo" "x" --if-room --dry-run > "$T/out" 2>&1; check "$?" "2" "--start refuses --if-room (a caller with its own trigger owns its budget)"
"$B/dispatch" $BR --repo "$T/repo" --at reset --at "$FUT 04:10" --if-room --dry-run > "$T/out" 2>&1; check "$?" "2" "--at given twice is refused: the last would win past a rule pinned to --at reset (S7 review, R5)"
has "$T/out" "dispatch: --at given twice" "  and said"
# the weekly Sextant runs in auto mode, so dispatch holds it to the queue's one shape (S7 /finish review, F1/F5)
WEEKLY_RUN=sextant "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --if-room --dry-run > "$T/out" 2>&1; check "$?" "2" "WEEKLY_RUN: a clock time is refused"
has "$T/out" "under WEEKLY_RUN=sextant only" "  and said"
WEEKLY_RUN=sextant "$B/dispatch" $BR --repo "$T/repo" --at reset --dry-run > "$T/out" 2>&1; check "$?" "2" "WEEKLY_RUN: --at reset without --if-room is refused"
WEEKLY_RUN=sextant "$B/dispatch" $BR --repo "$T/repo" --cancel --at reset --if-room --dry-run > "$T/out" 2>&1; check "$?" "2" "WEEKLY_RUN: --cancel is refused"
WEEKLY_RUN=sextant "$B/dispatch" $BR --repo "$T/repo" --at reset --if-room --model-why "test: exercise explicit model routing" --model fable --dry-run > "$T/out" 2>&1; check "$?" "2" "WEEKLY_RUN: another model is refused"
WEEKLY_RUN=sextant "$B/dispatch" $BR --repo "$T/repo" --at reset+30 --if-room --dry-run > "$T/out" 2>&1
grep -q "under WEEKLY_RUN" "$T/out"; check "$?" "1" "WEEKLY_RUN: the queue's own shape passes the guard"
echo "a vendor build's merge run (merge-hold-heal)"
DISPATCH_MERGE_FOR=s-build "$B/dispatch" --start go "$T/repo" "merge · demo" --dry-run > "$T/out" 2>&1
has "$T/out" "export CLAUDE_HOOK_NO_PUSH=1" "its runner turns its checkpoint's push off: only the launcher decides what reaches origin"
has "$T/out" "-n merge-demo " "  named merge-<topic>, the core's merge verb"
"$B/dispatch" --start go "$T/repo" "finish · plain" --dry-run > "$T/out" 2>&1
hasnt "$T/out" "CLAUDE_HOOK_NO_PUSH" "  any other --start keeps its pushes"
echo "the warm hour"
"$B/dispatch" --start "/finish x --unattended" "$T/repo" "finish · idle-check" --dry-run > "$T/out" 2>&1
env -u DISPATCH_IDLE python3 - "$B/dispatch" <<'PY' > "$T/idle.out" 2>&1
import re, sys
# the record a --start run writes carries its own idle: autofinish-run waits for the watcher
src = open(sys.argv[1]).read()
print("has-idle-for" if 'idle_for=600' in src else "no-idle-for")
print("recorded" if '${idle_for:+idle="$idle_for"}' in src else "not-recorded")
print("dnd-idle" if '[ "$mode" = dnd ]; } && idle_for=600' in src else "dnd-warm")
PY
has "$T/idle.out" "has-idle-for" "a --start run (autofinish's /finish) keeps the 10 minutes its caller waits on…"
has "$T/idle.out" "recorded" "  …written into the run's record, which the watcher reads"
has "$T/idle.out" "dnd-idle" "  a dnd step keeps the 10 minutes too: its owner is not there to pick it up (review D2)"
check "$(env -u DISPATCH_IDLE python3 -c "
import importlib.machinery as m, importlib.util as u
l = m.SourceFileLoader('d', '$B/dispatch-rc'); s = u.spec_from_loader('d', l)
mod = u.module_from_spec(s); l.exec_module(mod); print(int(mod.IDLE))")" "3600" \
  "a session that goes idle is kept the prompt cache's hour, not 10 min (D1, the owner 2026-10-06)"
# the rule itself, for the watcher and the orphan reaper alike (review 2026-10-08: the grep above
# stays green if the watcher ignores the record's idle)
: > "$T/lim.json"; : > "$T/limn.json"; : > "$T/limn.json.next"
check "$(env -u DISPATCH_IDLE python3 -c '
import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("d", sys.argv[1]); d = u.module_from_spec(u.spec_from_loader("d", l)); l.exec_module(d)
a, n = sys.argv[2], sys.argv[3]
print(int(d.idle_limit(a, {})), int(d.idle_limit(a, {"idle": "600"})), int(d.idle_limit(n, {})), int(d.idle_limit(a, {"probe": 1})))' \
  "$B/dispatch-rc" "$T/lim.json" "$T/limn.json")" "3600 600 60 60" \
  "  idle_limit: the hour; a --start run's own 600; 1 min when the next run waits, or for a probe"
sleep 300 & ENDP=$!
check "$(env -u DISPATCH_IDLE python3 - "$B/dispatch-rc" "$T/lim.json" "$ENDP" <<'PY2'
import importlib.machinery as m, importlib.util as u, json, os, sys
l = m.SourceFileLoader("d", sys.argv[1]); d = u.module_from_spec(u.spec_from_loader("d", l)); l.exec_module(d)
a, pid, sid = sys.argv[2], int(sys.argv[3]), "e0d00000-0000-4000-8000-000000000000"
home = os.environ["HOME"]; os.makedirs(home + "/.claude/sessions", exist_ok=True); os.makedirs(home + "/.claude/projects/x", exist_ok=True)
def reg(status):
    json.dump({"pid": pid, "sessionId": sid, "status": status}, open("%s/.claude/sessions/%d.json" % (home, pid), "w"))
def said(text):
    with open("%s/.claude/projects/x/%s.jsonl" % (home, sid), "a") as f:
        f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}, separators=(",", ":")) + "\n")   # compact, as Claude Code writes it
st = {"idle": "600", "pid": pid, "session": sid}
out = []
reg("idle"); said("Working on the review.")
out.append(int(d.idle_limit(a, st)))
said("⚠ step 4 — 2 open items\n\n" + d.common.FINISH_LINES[1])
out.append(int(d.idle_limit(a, st)))
reg("busy"); out.append(int(d.idle_limit(a, st)))
reg("idle"); out.append(int(d.idle_limit(a, dict(st, idle=None))))
said("RELAYED TO coding-7 — D1, the cadence"); out.append(int(d.idle_limit(a, st)))
said(d.common.PENDING_PREFIX + "the two reviewers"); out.append(int(d.idle_limit(a, st)))
said(d.common.HANDOVER_LINE); out.append(int(d.idle_limit(a, st)))
said(d.common.LANDER_PREFIX + "fix round 1 of 3")
out.append(int(d.said_its_end(st, d.session_record(st))))
out.append(int(d.idle_limit(a, st)))
reg("busy"); out.append(int(d.said_its_end(st, d.session_record(st))))
out.append(int(d.idle_limit(a, st))); reg("idle")
# a build run (no `idle` of its own) on each closing line, and on none (runs-exit-when-done, 2026-10-31)
b = dict(st, idle=None)
said("RELAYED TO coding-7 — D1, the cadence"); out.append(int(d.idle_limit(a, b)))
said(d.common.WAITING_PREFIX + "D1 in docs/x.md (land it)"); out.append(int(d.idle_limit(a, b)))
said(d.common.PENDING_PREFIX + "the check"); out.append(int(d.idle_limit(a, b)))
said("Still working on the second round."); out.append(int(d.idle_limit(a, b)))
# a person typed into it since its start (round 1 of the build review): the hour for a build, as before for a --start run;
# only a prompt of human origin counts (round 3), and not the watcher nudge or a hail
def asked(text, origin="human", **kw):
    e = dict({"type": "user", "timestamp": "2026-11-02T10:00:00Z", "message": {"content": text}}, **kw)
    if origin:
        e["origin"] = {"kind": origin}
    with open("%s/.claude/projects/x/%s.jsonl" % (home, sid), "a") as f:
        f.write(json.dumps(e, separators=(",", ":")) + "\n")
asked("Read the brief at docs/handoff/x.md and do what it says."); asked(d.NUDGE_FRAME % ("server_error", "x")); asked("HAIL ask from sk — read D1")
asked("This session is being continued from a previous conversation", origin=None, isCompactSummary=True)
asked("<task-notification>done</task-notification>", origin="task-notification"); asked("ANSWER D1 from the skipper", origin=None)
said(d.common.WAITING_PREFIX + "D1 in docs/x.md (land it)"); out.append(int(d.idle_limit(a, b)))
asked("and what about the second host?"); said(d.common.WAITING_PREFIX + "D1 in docs/x.md (land it)")
out.append(int(d.idle_limit(a, b))); out.append(int(d.idle_limit(a, st)))
print(*out)
PY2
)" "600 60 600 60 60 600 60 1 60 0 600 60 60 3600 3600 60 3600 60" "  closing classes end in 1 min, including lander (stuck-ships S7); busy sessions and pending work keep their idle limit; a build a person typed into keeps its warm hour"
kill $ENDP 2>/dev/null
sleep 300 & ENDP=$!
check "$(env -u DISPATCH_IDLE -u DISPATCH_NEXT_IDLE python3 - "$B/dispatch-rc" "$T/lim.json" "$ENDP" <<'PY2'
import importlib.machinery as m, importlib.util as u, json, os, sys
l = m.SourceFileLoader("d", sys.argv[1]); d = u.module_from_spec(u.spec_from_loader("d", l)); l.exec_module(d)
a, pid, sid = sys.argv[2], int(sys.argv[3]), "e0d00000-0000-4000-8000-0000000000aa"
home = os.environ["HOME"]; os.makedirs(home + "/.claude/sessions", exist_ok=True); os.makedirs(home + "/.claude/projects/x", exist_ok=True)
def reg(status):
    json.dump({"pid": pid, "sessionId": sid, "status": status}, open("%s/.claude/sessions/%d.json" % (home, pid), "w"))
def said(text):
    with open("%s/.claude/projects/x/%s.jsonl" % (home, sid), "a") as f:
        f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}, separators=(",", ":")) + "\n")
h = {"pid": pid, "session": sid, "handed": 1, "task_mode": "default"}
plain = dict(h); plain.pop("handed")
out = []
reg("idle"); said("Built.\nSAM, THIS SESSION IS WAITING FOR YOU — D1 of docs/d.md")
out.append("%d/%s" % (d.idle_limit(a, h), d.lands_after(h)))           # WAITING: a minute as any run's closing line, no launch, claims at parking
said("Built.\n" + d.common.HANDOVER_LINE)
out.append("%d/%s" % (d.idle_limit(a, h), d.lands_after(h)))           # the hand-over line: a minute, its slot to the landing
with open("%s/.claude/projects/x/%s.jsonl" % (home, sid), "a") as f:   # Claude Code's own entry after it: no reply of the run's
    f.write(json.dumps({"type": "assistant", "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "No response requested."}]}}, separators=(",", ":")) + "\n")
out.append("%d/%s" % (d.idle_limit(a, h), d.lands_after(h)))           # still the hand-over: a minute
out.append("%d/%s" % (d.idle_limit(a, plain), d.lands_after(plain)))   # the same line, switch off at its start: a closing line's minute, no launch
with open("%s/.claude/projects/x/%s.jsonl" % (home, sid), "a") as f:   # woken, its next turn ends on an API error: no reply,
    f.write(json.dumps({"type": "assistant", "isApiErrorMessage": True, "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "API Error: Connection dropped"}]}}, separators=(",", ":")) + "\n")
out.append("%d/%s" % (d.idle_limit(a, h), d.lands_after(h)))           # never the hand-over of the turn before: the hour
reg("busy")
out.append("%d/%s" % (d.idle_limit(a, h), d.lands_after(h)))           # busy again: never ended, no hand-over read
reg("idle"); said("RELAYED TO coding-7 — D1, the cadence")
out.append("%d/%s" % (d.idle_limit(a, h), d.lands_after(h)))           # relayed: a minute (the answer starts a fresh run), no launch
print(*out)
PY2
)" "60/False 60/True 60/True 60/False 3600/False 3600/False 60/False" "a handed=1 run (task-shape S3): a WAITING line ends it in a minute as any run's closing line (runs-exit-when-done) and claims at parking, no launch; the hand-over line ends it in a minute and leaves its slot to the landing, a <synthetic> entry after it read past, a later turn ended on an API error not; a run started with the switch off launches nothing, a busy one is untouched, a RELAYED one ends without a launch"
kill $ENDP 2>/dev/null

echo "an API-error end is nudged once, not ended as idle (the dropped connection of 2026-10-22)"
# watch_loop in-process, an rc-mode run (same() matches the registry's session id), with stand-ins for
# the process, its registry record and its inbox socket (a unix socket this script serves): the real
# send() of the claude-code adapter posts to it, and the "receiver" answers as a live session does — a
# queue-operation in its transcript, its registry busy. Nothing is posted to a real session: HOME is the
# scratch one. ASK_SESSIONS_DIR is unset (the adapter would read another registry); one case sets it.
env -u DISPATCH_NEXT_IDLE -u ASK_SESSIONS_DIR HAIL_READBACK_S=1 python3 - "$B/dispatch-rc" "$T" <<'PY' > "$T/nudge.out" 2>&1
import importlib.machinery as m, importlib.util as u, json, os, signal, socket, subprocess, sys, threading, time
l = m.SourceFileLoader("d", sys.argv[1]); d = u.module_from_spec(u.spec_from_loader("d", l)); l.exec_module(d)
T, home = sys.argv[2], os.environ["HOME"]
d.POLL = 0.05
d.hold_awake = lambda want: None
d.close_window = lambda st: None
ended, reasons = [], []
d.end_session = lambda st: ended.append(1) or True
d.finish = lambda path, st, reason, closing=None: reasons.append(reason) or 0
os.makedirs(home + "/.claude/sessions", exist_ok=True); os.makedirs(home + "/.claude/projects/x", exist_ok=True)
class Alarm(BaseException):   # not TimeoutError: an OSError, which the loop's own handlers swallow
    pass
def alarm(*a):
    raise Alarm
signal.signal(signal.SIGALRM, alarm)
def iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + ".%03dZ" % (int(time.time() * 1000) % 1000)
n = [0]
def tick():   # a timestamp no other entry has: a turn is named by it
    n[0] += 1
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(1792692000 + n[0])) + ".000Z"
def run(name, tail, *, st_extra=None, post=None, nudges=None, stamp=True, sock=True, ago=700, hold=False):
    """One watch of a run idle AGO s (700: past DISPATCH_IDLE=600 and NEXT_IDLE) on TAIL, a list of
    transcript entries. POST(write, set_registry, k, frame) is the receiver's answer to its k-th post;
    None: ignores it. STAMP False: the registry has no statusUpdatedAt (send() reads it as not known
    quiet); SOCK False: no inbox. HOLD: the run is expected to be still watched after 8 s (the nudge reads back for 1 s; a loaded Mac is slower)."""
    proc = subprocess.Popen(["sleep", "60"])
    sid = (name + "00000000")[:8] + "-0000-4000-8000-000000000000"
    tp = "%s/.claude/projects/x/%s.jsonl" % (home, sid); rp = "%s/.claude/sessions/%d.json" % (home, proc.pid)
    sock_path = "%s/%d.sock" % (T, proc.pid)
    assert len(sock_path) < 100, sock_path
    def write(entry):
        with open(tp, "a") as f:
            f.write(json.dumps(entry, separators=(",", ":")) + "\n")
    def reg(status, ago):
        rec = {"pid": proc.pid, "sessionId": sid, "status": status}
        if sock:
            rec["messagingSocketPath"] = sock_path
        rec["statusUpdatedAt" if stamp else "startedAt"] = int((time.time() - ago) * 1000)
        json.dump(rec, open(rp + ".t", "w"))
        os.replace(rp + ".t", rp)
    for e in tail:
        write(e)
    reg("idle", ago)
    posts = []
    srv = socket.socket(socket.AF_UNIX); srv.bind(sock_path); srv.listen(5)
    def serve():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            data = b""
            c.settimeout(1)
            try:
                while not data.endswith(b"\n"):
                    chunk = c.recv(4096)
                    if not chunk:
                        break
                    data += chunk
            except OSError:
                pass
            c.close()
            for line in data.decode().splitlines():
                e = json.loads(line)
                if e.get("type") == "user":
                    posts.append(e["message"]["content"])
                    if post:
                        post(write, reg, len(posts), e["message"]["content"])
    threading.Thread(target=serve, daemon=True).start()
    path = "%s/%s.run.json" % (T, name)
    st = dict({"mode": "rc", "pid": proc.pid, "session": sid, "topic": name}, **(st_extra or {}))
    if nudges:
        st["nudges"] = nudges
    json.dump(st, open(path, "w"))
    del ended[:]; del reasons[:]
    signal.alarm(8 if hold else 20)
    try:
        d.watch_loop(path, d.load(path), time.time(), True, time.time())
    except Alarm:
        if not hold:
            print("HUNG", name)
    signal.alarm(0)
    srv.close(); proc.kill(); proc.wait()
    return posts, list(reasons), d.load(path).get("nudges") or []
def err(ts, kind="server_error", flag=True, model="<synthetic>", text="API Error: Connection dropped (ECONNRESET)", side=False):
    e = {"type": "assistant", "timestamp": ts, "message": {"model": model, "role": "assistant", "content": [{"type": "text", "text": text}]}}
    if flag:
        e.update(isApiErrorMessage=True, error=kind)
    if side:
        e["isSidechain"] = True
    return e
def said(text, ts=None):
    return {"type": "assistant", "timestamp": ts or tick(), "message": {"model": "claude-opus-5-5", "role": "assistant", "content": [{"type": "text", "text": text}]}}
def took(write, reg, frame):   # the receiver takes the post: queue-operation, the prompt, busy
    write({"type": "queue-operation", "operation": "enqueue", "timestamp": iso(), "content": frame})
    write({"type": "user", "timestamp": iso(), "message": {"role": "user", "content": frame}})
    reg("busy", 0)
def taken(write, reg, k, frame):   # …then works, and goes idle again on its normal reply
    took(write, reg, frame)
    def later():
        time.sleep(0.4)
        write(said("The check passed; landing.")); reg("idle", 700)
    threading.Thread(target=later).start()
def taken_error_again(write, reg, k, frame):   # …and the next call fails again
    took(write, reg, frame)
    def later():
        time.sleep(0.4)
        write(err(tick())); reg("idle", 700)
    threading.Thread(target=later).start()
user = lambda text: {"type": "user", "timestamp": tick(), "message": {"role": "user", "content": text}}
SFX = "idle 11 min, " + d.API_ERROR_END
want = d.NUDGE_FRAME % ("server_error", "API Error: Connection dropped (ECONNRESET)")
E1 = tick()
r = run("s1", [user("go"), said("polling"), err(E1), {"type": "system", "subtype": "turn_duration", "timestamp": tick()}], post=taken)
print("S1", len(r[0]), r[0] == [want], r[1], r[2] == [E1])
r = run("s2", [user("go"), err(tick(), flag=False, model="claude-opus-5-5")], post=taken)
print("S2", len(r[0]), r[1])
r = run("s2b", [user("go"), err(tick(), flag=False)], post=taken)
print("S2b", len(r[0]), r[1])
r = run("s3", [user("go"), err(tick())], post=None)
print("S3", len(r[0]), r[1] == [SFX], len(r[2]))
E4 = tick()
r = run("s4", [user("go"), err(E4)], post=taken, nudges=[E4])
print("S4", len(r[0]), r[1] == [SFX])
r = run("s5", [user("go"), err(tick())], post=taken_error_again)
print("S5", len(r[0]), r[1] == [SFX], len(r[2]))
for k in ("rate_limit", "invalid_request", "authentication_failed"):
    r = run("k" + k[:3], [user("go"), said("fine"), err(tick(), kind=k, text="not a server error")], post=taken)
    print("S6", k, len(r[0]), r[1] == [SFX])
r = run("s7", [user("go"), err(tick()), user("carry on")], post=taken)
print("S7", len(r[0]), r[1])
r = run("s8", [user("go"), said("Working on the review.")], post=taken)
print("S8", len(r[0]), r[1])
r = run("s9", [user("go"), said("⚠ step 4 - 2 open items\n\n" + d.common.FINISH_LINES[1])], post=taken, st_extra={"idle": 600})
print("S9", len(r[0]), r[1])
r = run("s10", [user("go"), err(tick())], post=taken, st_extra={"probe": 1})
print("S10", len(r[0]), r[1] == [SFX])
r = run("s11", [user("go"), said("fine"), err(tick(), side=True)], post=taken)
print("S11", len(r[0]), r[1])
r = run("s12", [user("go"), err(tick())], post=taken, stamp=False)
print("S12", len(r[0]), r[1] == [SFX], len(r[2]))
r = run("s13", [user("go"), err(tick())], post=taken, sock=False)
print("S13", len(r[0]), r[1] == [SFX], len(r[2]))
r = run("s14", [user("go"), err(tick())], post=None, ago=120, st_extra={"idle": 600}, hold=True)
print("S14", len(r[0]), r[1], len(r[2]))
r = run("s15", [user("go"), err(tick())], post=taken, st_extra={"ending": "ended by dispatch --end"})
print("S15", len(r[0]), r[1] == [SFX], len(r[2]))
keep = d.left_behind
d.left_behind = lambda rec: {"to": "studio", "what": "move", "target": "x"}
r = run("s16", [user("go"), err(tick())], post=taken)
d.left_behind = keep
print("S16", len(r[0]), r[1] == [SFX])
os.environ["ASK_SESSIONS_DIR"] = home + "/no-such-registry"
r = run("s17", [user("go"), err(tick())], post=taken)
del os.environ["ASK_SESSIONS_DIR"]
print("S17", len(r[0]), r[1])
PY
has "$T/nudge.out" "S1 1 True ['idle 11 min'] True" "a last turn that ended on a server_error is nudged once, with the frame that says who and why; the session works again and ends on its normal reply (the nudge recorded by the error's timestamp)"
has "$T/nudge.out" "S2 0 ['idle 11 min']" "a text that says \"API Error\" alone, from a real model with no flag, is no error: not nudged, not named"
has "$T/nudge.out" "S2b 0 ['idle 11 min']" "  nor a <synthetic> entry that names no error kind"
has "$T/nudge.out" "S3 1 True 1" "a nudge whose effect never shows (held): the slot is spent, logged, and the run is ended as before, the reason naming the error"
has "$T/nudge.out" "S4 0 True" "the same turn is not nudged twice"
has "$T/nudge.out" "S5 2 True 2" "two nudges a run, each for its own turn; the third error ends it"
has "$T/nudge.out" "S6 rate_limit 0 True" "a rate limit is not nudged…"
has "$T/nudge.out" "S6 invalid_request 0 True" "  …nor the safeguards flag (a person's call)…"
has "$T/nudge.out" "S6 authentication_failed 0 True" "  …nor a login that failed: only a server_error is"
has "$T/nudge.out" "S7 0 ['idle 11 min']" "a prompt typed after the error: it is no longer the last turn"
has "$T/nudge.out" "S8 0 ['idle 11 min']" "a normal idle end: not nudged, ended as before"
has "$T/nudge.out" "S9 0 ['idle 11 min']" "a closing line is an end: not nudged"
has "$T/nudge.out" "S10 0 True" "a probe is not nudged"
has "$T/nudge.out" "S11 0 ['idle 11 min']" "a sidechain error after a normal reply is no last turn"
has "$T/nudge.out" "S12 0 True 0" "a post send() refuses (no status time on the record) spends no slot…"
has "$T/nudge.out" "S13 0 True 0" "  nor one it cannot reach (no inbox)"
has "$T/nudge.out" "S14 1 [] 1" "idle 2 min of a 10 min limit: nudged at once (the minute), and the run is still watched"
has "$T/nudge.out" "S15 0 True 0" "a run that is being ended (\`ending\` in its record) is not nudged"
has "$T/nudge.out" "S16 0 True" "a run that handed its work to another machine is not nudged"
has "$T/nudge.out" "S17 1 ['idle 11 min']" "ASK_SESSIONS_DIR does not move the registry the post reads (the watcher's own)"
has "$T/nudge.out" "nudge not delivered: held" "  the undelivered nudge is said in the log"
has "$T/nudge.out" "nudge not delivered: refused" "  a refused one too"
has "$T/nudge.out" "nudged session " "  and a delivered one"
grep -q HUNG "$T/nudge.out"; check "$?" "1" "  no case hung"
# the end of such a run is no completion: yolo_launch refuses it, and the harness reports it failed
# (the same words as dispatch-rc's API_ERROR_END)
sed -n '/^  why=$(python3 -I -B - "\$state"/,/^PY$/p' "$B/dispatch" | sed '1d;$d' > "$T/yolo_why.py"
printf '{"mode":"rc","session":"x","end_reason":"idle 11 min, its last turn ended on an API error"}' > "$T/yolo.json"
check "$(python3 "$T/yolo_why.py" "$T/yolo.json" "$B/.." main /nonexistent "$B/../lib" yolo 2>&1)" "it ended idle on an API error, half done: idle 11 min, its last turn ended on an API error" \
  "yolo_launch: a build run that ended idle on an API error is not launched from"
printf '{"mode":"rc","session":"x","end_reason":"idle 11 min"}' > "$T/yolo.json"
check "$(python3 "$T/yolo_why.py" "$T/yolo.json" "$B/.." main /nonexistent "$B/../lib" yolo 2>&1 | grep -c "API error")" "0" "  and an ordinary idle end is not refused for it"

echo "--start --resume [--fork] (bin/harness V2; option A of the orchestration doc's D9)"
OLD=11111111-2222-4333-8444-555555555555; NEW=99999999-8888-4777-8666-555555555555
"$B/dispatch" --start go "$T/repo" "again · demo" --resume $OLD --headless --dry-run > "$T/out" 2>/dev/null
has "$T/out" " -p go --resume $OLD --model opus" "a plain --resume: claude --resume ID, the id kept"
hasnt "$T/out" "--settings" "  and the headless dry-run launch passes no --settings (no prompt to wait on)"
check "$(grep -c -- '--session-id' "$T/out")" "0" "  and no --session-id beside it (claude refuses the pair without a fork)"
"$B/dispatch" --start go "$T/repo" "again · demo" --resume $OLD --fork --session-id $NEW --headless --dry-run > "$T/out" 2>/dev/null
has "$T/out" " -p go --session-id $NEW --resume $OLD --fork-session --model" "a fork: the caller's new id, --resume and --fork-session"
"$B/dispatch" --start go "$T/repo" "again · demo" --resume $OLD --dry-run > "$T/out" 2>/dev/null
has "$T/out" " go --resume $OLD --model" "the visible path takes --resume the same way, in its screen's runner"
# session names (the owner, 2026-11-01): a --start's NAME keeps the verb it leads with, else it is work
"$B/dispatch" --start go "$T/repo" "finish · vendor-hooks-names" --dry-run > "$T/out" 2>/dev/null
has "$T/out" "-n finish-vendor-hooks-names " "a landing's session is finish-<topic>, never the run-finish every landing shared"
hasnt "$T/out" "--remote-control" "  and no Remote Control"
check "$(python3 -c 'import shlex, sys; line = next((l for l in open(sys.argv[1]) if l.startswith(("exec env ", "/bin/sh -c "))), ""); toks = shlex.split(line); vals = [toks[i + 1] for i, t in enumerate(toks) if t == "--settings" and i + 1 < len(toks)]; print(len(vals), *vals)' "$T/out")" \
  '1 {"remoteControlAtStartup":false,"permissions":{"denyInsteadOfPrompting":true}}' \
  "  and its dry-run interactive launch carries both --settings keys in one JSON"
"$B/dispatch" --start go "$T/repo" "principal-council-fences-round-two" --dry-run > "$T/out" 2>/dev/null
has "$T/out" "-n work-principal-council " "a harness task's name with no verb: work-<topic>, whole words dropped to fit 27"
"$B/dispatch" --start go "$T/repo" "finish · finish-stale-tip" --dry-run > "$T/out" 2>/dev/null
has "$T/out" "-n finish-stale-tip " "  a landing whose topic repeats the verb says it once, as autofinish-run quotes it"
"$B/dispatch" --start go "$T/repo" "linux-node-probe" --dry-run > "$T/out" 2>/dev/null
has "$T/out" "-n work-linux-node-probe " "  a topic that ends in -probe keeps it: only a probe drops it"
"$B/dispatch" --start go "$T/repo" "build-review" --dry-run > "$T/out" 2>/dev/null
has "$T/out" "-n work-build-review " "  a slug that starts with a verb's word is a topic: only \"<verb> · \" leads"
"$B/dispatch" --start go "$T/repo" "n" --resume $OLD --session-id $NEW --dry-run >/dev/null 2>&1; check "$?" "2" "--session-id with a plain --resume: refused"
"$B/dispatch" --start go "$T/repo" "n" --fork --dry-run >/dev/null 2>&1; check "$?" "2" "--fork without --resume: refused"
"$B/dispatch" $BR --repo "$T/repo" --resume $OLD --dry-run >/dev/null 2>&1; check "$?" "2" "--resume without --start: refused"
: > "$T/claude.calls"
DISPATCH_LOG="$HOME/again.log" "$B/dispatch" --start go "$T/repo" "again · demo" --resume $OLD --headless >/dev/null 2>&1
has "$T/claude.calls" "claude -p go --resume $OLD --model" "a headless --resume runs claude --resume"
hasnt "$T/claude.calls" "--settings" "  and the headless launch passes no --settings (no prompt to wait on)"
RR=$(ls "$HOME"/Library/Logs/claude-weekly/run-seed-runs/*.again-demo.11111111.json 2>/dev/null | head -1)
check "$(python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s.get("session"), s.get("resumed_from"))' "$RR" 2>&1)" "$OLD $OLD" \
  "  its record: the session it continued, and resumed_from naming it"
# the watcher's start test on a continued run (lookout-realtime S6, keel's wake road): the transcript holds the session's
# earlier answers, so only an entry stamped from the run's own start counts — before, such a run was never "never busy"
DISPATCH_TRUST="$T/trust" STUB_RUN=continued DISPATCH_HOST=buildbox DISPATCH_LOG="$T/cont.log" \
  "$B/dispatch" --start go "$T/repo" "again · cont" --resume $OLD > /dev/null 2>&1
check "$?" "3" "a continued run stuck before its own turn: never busy, exit 3 — its earlier answers start nothing"
has "$T/cont.log" "FAILED: never busy" "  said as any run's"
check "$(field end_reason)" "never started" "  its record ended so: the slot is free at once, not after the idle wait"
DISPATCH_TRUST="$T/trust" STUB_RUN=continued-turn DISPATCH_HOST=buildbox DISPATCH_LOG="$T/cont2.log" \
  "$B/dispatch" --start go "$T/repo" "again · cont2" --resume $OLD > /dev/null 2>&1
check "$?" "0" "a continued run that takes its turn: busy, then ended idle as any run"
has "$T/cont2.log" "session $OLD busy" "  its own turn read as its start"
hasnt "$T/cont2.log" "never busy" "  never \"never busy\""
check "$(python3 -c 'import importlib.machinery, sys; m = importlib.machinery.SourceFileLoader("rc", sys.argv[1]).load_module(); print(m.resumed_since({"resumed_from": "x", "started": 100}), m.resumed_since({"started": 100}))' "$B/dispatch-rc")" \
  "98.0 None" "resumed_since: a continued run's own entries begin at its start (2 s of slack), any other run's none"
SRC='{"version":1,"original_id":"aaaaaaaaaaaaaaaaaaaaaaaa","bundle_id":"bbbbbbbbbbbbbbbbbbbbbbbb","kind":"task","members":["unspecified"]}'
DISPATCH_WORK="$SRC" DISPATCH_MERGE_FOR=s-build DISPATCH_LOG="$T/merge-rec.log" "$B/dispatch" --start go "$T/repo" "merge · recdemo" --headless >/dev/null 2>&1
MR=$(ls -t "$HOME"/Library/Logs/claude-weekly/run-seed-runs/*.merge-recdemo.*.json 2>/dev/null | head -1)
check "$(python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s.get("merge_for"), repr(s.get("no_push")))' "$MR" 2>&1)" "s-build 1" \
  "a vendor build's merge run: its record names the build it serves and is no_push, a number (merge-hold-heal)"
check "$(python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s["work"] == json.loads(sys.argv[2]), s.get("original_id"), s.get("relation"), "links" in s)' "$MR" "$SRC" 2>&1)" \
  "True aaaaaaaaaaaaaaaaaaaaaaaa merge False" "  and keeps that build's work whole, named as its source, never a plan of the branch's (work-sizing S10)"
DISPATCH_WORK=null DISPATCH_MERGE_FOR=s-build DISPATCH_LOG="$T/merge-rec2.log" "$B/dispatch" --start go "$T/repo" "merge · recnone" --headless >/dev/null 2>&1
MR=$(ls -t "$HOME"/Library/Logs/claude-weekly/run-seed-runs/*.merge-recnone.*.json 2>/dev/null | head -1)
check "$(python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s.get("merge_for"), s.get("work"), s.get("original_id"), s.get("relation"))' "$MR" 2>&1)" \
  "s-build None None None" "  handed no work, it says so: neither a work nor a source"

echo "tidy: the ancient windows, and only those"
: > "$T/order"; : > "$T/yabai.calls"; : > "$T/claude.calls"
SW="$HOME/.claude/sessions"; mkdir -p "$SW"
(exec "$T/claude" x --session-id sweep-warm) >/dev/null 2>&1 & WARM=$!
(exec "$T/claude" x --session-id sweep-cold) >/dev/null 2>&1 & COLD=$!
(sleep 0.1) & DEADPID=$!; wait $DEADPID 2>/dev/null   # a pid that is gone: a run whose claude died
sleep 0.6
srec() {   # PID NAME IDLE_SECONDS — a session record as Claude Code writes it
  printf '{"pid":%s,"procStart":"%s","sessionId":"s-%s","name":"%s","status":"idle","statusUpdatedAt":%s}' \
    "$1" "$(pst "$1")" "$1" "$2" "$(( ($(date +%s) - $3) * 1000 ))" > "$SW/$1.json"
}
srec $WARM "coding: warm · acct-b" 120
srec $COLD "coding: cold · acct-b" 7200
# a visible run of its own, with its window recorded, whose claude is gone and no end written
printf '{"mode":"rc","repo":"%s","topic":"ancient","pid":%s,"proc_start":"Thu Jan  1 00:00:00 2020","session":"s-ancient","started":%s,"screen":"run-repo-ancient","screendir":"%s","title":"run · ancient · repo","window":51}' \
  "$T/repo" "$DEADPID" "$(date +%s)" "$HOME" > "$RUNS/00000000-000009-repo.ancient.json"
python3 - "$T/windows.json" <<'PY'
import json, sys
def w(i, title, space=5, sub="AXStandardWindow"):
    return {"id": i, "app": "Terminal", "space": space, "subrole": sub, "title": title}
json.dump([
    w(50, "sam — run · ghost · repo — screen -x run-repo-ghost — 80×24"),
    w(51, "sam — run · ancient · repo — screen -x run-repo-ancient — 80×24"),
    w(60, "sam — ✳ coding: warm · acct-b — claude --name coding: warm · acct-b /pickup x — 80×24"),
    w(61, "sam — ✳ coding: cold · acct-b — claude --name coding: cold · acct-b /pickup x — 80×24"),
    # an exited session's window shows its shell, as windows 177-192 did on 2026-10-07
    w(62, "sam — ✳ coding: dead · acct-b — -zsh — 80×24"),
    # a claude no record names (started by hand): running, so left alone (review 2026-10-08)
    w(63, "sam — ✳ coding: by hand — claude — 80×24"),
    # "coding: cold · acct-b" must not claim a longer name (review 2026-10-08)
    w(64, "sam — ✳ coding: cold · acct-b2 — claude --name coding: cold · acct-b2 — 80×24"),
    w(70, "", space=1, sub=""),
], open(sys.argv[1], "w"))
PY
env -u YABAI_OFF -u DISPATCH_IDLE python3 "$B/dispatch-rc" tidy --dry-run > "$T/out" 2>&1
has "$T/out" "would close" "--dry-run says what it would close…"
grep -q -- "--close" "$T/yabai.calls"; check "$?" "1" "  …and closes nothing"
kill -0 $COLD 2>/dev/null; check "$?" "0" "  …and signals nobody"
STUB_RETITLE="61:$COLD" env -u YABAI_OFF -u DISPATCH_IDLE python3 "$B/dispatch-rc" tidy > "$T/out" 2>&1
has "$T/yabai.calls" "-m window 50 --close" "a run · window with no run behind it: closed"
has "$T/yabai.calls" "-m window 51 --close" "a run whose claude is gone: its window closed"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("end_reason",""))' "$RUNS/00000000-000009-repo.ancient.json")" \
  "tidied: its claude was gone" "  and the record says so, where --status reads it (D3)"
grep -q -- "-m window 60 --close" "$T/yabai.calls"; check "$?" "1" "a pickup session idle 2 min: left alone — the claude desktop is for these (D2)"
kill -0 $WARM 2>/dev/null; check "$?" "0" "  and still running"
has "$T/yabai.calls" "-m window 61 --close" "a pickup session idle past the hour: its window closed"
dead_ $COLD; kill -0 $COLD 2>/dev/null; check "$?" "1" "  and its claude got SIGTERM first"
cterm=$(grep -n "claude TERM $COLD" "$T/order" | head -1 | cut -d: -f1)
c61=$(grep -n -- "window 61 --close" "$T/order" | head -1 | cut -d: -f1)
check "$([ -n "$cterm" ] && [ -n "$c61" ] && [ "$cterm" -lt "$c61" ] && echo signal-first || echo close-first)" "signal-first" \
  "  in that order: Terminal answers a close on a window running claude with a sheet instead (probed 2026-10-06)"
has "$T/yabai.calls" "-m window 62 --close" "a pickup window whose session has exited (a shell in its title): closed"
grep -q -- "-m window 63 --close" "$T/yabai.calls"; check "$?" "1" "  one still running claude that no record names: left alone — its close would raise the sheet whose default kills it"
grep -q -- "-m window 64 --close" "$T/yabai.calls"; check "$?" "1" "  a name another session's name starts with is not that session's window"
has "$T/out" "window 70 on desktop 1" "a sheet is named, never clicked: nothing can close one"
grep -q "is no longer" "$T/out"; check "$?" "1" "  the cold window, its title now '<user> — 120×30', is still this pass's to close (fresh)"
has "$T/out" "closed 4 window(s)" "  and the count is of windows gone: 50, 51, 61, 62"
grep -q "still open" "$T/out"; check "$?" "1" "    none left open"
kill $WARM 2>/dev/null; wait $WARM 2>/dev/null

echo "tidy: a session whose work went to another machine is closed once idle, not after the hour"
: > "$T/order"; : > "$T/yabai.calls"
(exec "$T/claude" x --session-id hand-moved) >/dev/null 2>&1 & HAND=$!
(exec "$T/claude" x --session-id hand-reused) >/dev/null 2>&1 & REUSED=$!
(exec "$T/claude" x --session-id hand-typed) >/dev/null 2>&1 & TYPED=$!
sleep 0.6
srec $HAND "coding: moved" 120
srec $REUSED "coding: reused" 120
srec $TYPED "coding: typed" 120
mkdir -p "$HOME/Library/Caches/run-seed/handoffs"
# a transcript whose last typed prompt was N seconds ago (a tool result after it is no prompt)
fi
tx() { mkdir -p "$HOME/.claude-x/projects/p"; python3 -c '
import json, sys, time
t = lambda s: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - int(s)))
print(json.dumps({"type": "user", "timestamp": t(sys.argv[1]), "message": {"content": "go"}}, separators=(",", ":")))
print(json.dumps({"type": "user", "timestamp": t(0), "toolUseResult": {}, "message": {"content": [{"type": "tool_result"}]}}, separators=(",", ":")))' "$2" > "$HOME/.claude-x/projects/p/$1.jsonl"; }
# moved 2.5 min ago, idle since 2 min: the turn that moved it is the one that ended
if part_on 3; then
printf '{"to":"buildbox","what":"move","target":"n-1","at":%s}' "$(( $(date +%s) - 150 ))" > "$HOME/Library/Caches/run-seed/handoffs/s-$HAND.json"
tx "s-$HAND" 200
# handed off 2 h ago, idle only 2 min: it was used again since — the hour applies as before
printf '{"to":"buildbox","what":"dispatch","target":"b","at":%s}' "$(( $(date +%s) - 7200 ))" > "$HOME/Library/Caches/run-seed/handoffs/s-$REUSED.json"
tx "s-$REUSED" 7300
# moved 5 min ago, the owner typed into it 3 min ago, idle again since 2: used again, inside HANDOFF_TURN
printf '{"to":"buildbox","what":"move","target":"n-2","at":%s}' "$(( $(date +%s) - 300 ))" > "$HOME/Library/Caches/run-seed/handoffs/s-$TYPED.json"
tx "s-$TYPED" 180
python3 - "$T/windows.json" <<'PY'
import json, sys
w = lambda i, t: {"id": i, "app": "Terminal", "space": 5, "subrole": "AXStandardWindow", "title": t}
json.dump([w(65, "sam — ✳ coding: moved — claude --name coding: moved — 80×24"),
           w(66, "sam — ✳ coding: reused — claude --name coding: reused — 80×24"),
           w(67, "sam — ✳ coding: typed — claude --name coding: typed — 80×24")], open(sys.argv[1], "w"))
PY
STUB_RETITLE="65:$HAND" env -u YABAI_OFF -u DISPATCH_IDLE python3 "$B/dispatch-rc" tidy > "$T/out" 2>&1
has "$T/yabai.calls" "-m window 65 --close" "moved to buildbox, idle 2 min: its window closed (the owner 2026-10-08: I don't need to see it)"
has "$T/out" "its work went to buildbox (move" "  and the log says why"
dead_ $HAND; kill -0 $HAND 2>/dev/null; check "$?" "1" "  its claude ended first"
grep -q -- "-m window 66 --close" "$T/yabai.calls"; check "$?" "1" "handed off 2 h before it went idle: used since, so left for the hour"
grep -q -- "-m window 67 --close" "$T/yabai.calls"; check "$?" "1" "typed into 2 min after the move, idle again within 10 min: used again, left for the hour (review 2026-10-10)"
kill $REUSED $TYPED 2>/dev/null; wait $REUSED $TYPED 2>/dev/null
python3 -c '
import importlib.machinery, importlib.util, json, os, sys, time
l = importlib.machinery.SourceFileLoader("d", sys.argv[1]); d = importlib.util.module_from_spec(importlib.util.spec_from_loader("d", l)); l.exec_module(d)
now = time.time()
rec = lambda idle: {"sessionId": "s-lim", "status": "idle", "statusUpdatedAt": int((now - idle) * 1000)}
open(os.path.join(d.common.HANDOFFS, "s-lim.json"), "w").write(json.dumps({"to": "buildbox", "what": "move", "at": int(now - 100)}))
d.last_prompt = lambda sid: now - 120
d.session_record = lambda st: rec(st["idle_s"])
print(int(d.idle_limit("/nonexistent", {"idle_s": 90})), "idle" if d.idle_limit("/nonexistent", {"idle_s": 30}) == d.IDLE else "?")' "$B/dispatch-rc" > "$T/out" 2>&1
check "$(cat "$T/out")" "60 idle" "  a run's watcher: 1 min once its session handed off and went idle; the hour while it has not yet"

echo "tidy: what yabai cannot close (out of view), Terminal closes from inside — no focus, no grant"
printf '[{"id": 81, "app": "Terminal", "title": "sam — run · lost · repo — 120×30", "space": 5, "is-visible": false}]' > "$T/windows.json"
cat > "$T/open-tc" <<EOF
#!/bin/sh
echo "open \$*" >> "$T/open.calls"
bash -n "\$4" && echo parses >> "$T/open.calls"
grep -q '{81}' "\$4" && python3 "$T/rmwin" "$T/windows.json" 81
EOF
chmod +x "$T/open-tc"; : > "$T/open.calls"
YABAI_STUCK=1 DISPATCH_OPEN="$T/open-tc" env -u YABAI_OFF python3 "$B/dispatch-rc" tidy > "$T/out" 2>&1
has "$T/open.calls" "open -g -a Terminal $HOME/Library/Caches/run-seed/tidy-close.command" "a window yabai would not close: a closing window opened in the background"
has "$T/open.calls" "parses" "  its .command parses"
has "$HOME/Library/Caches/run-seed/tidy-close.command" "close (every window whose id is (contents of i))" "  it closes by Terminal's own window id"
grep -q "and name contains .*tidy · closing" "$HOME/Library/Caches/run-seed/tidy-close.command"; check "$?" "0" "  and then itself, by tty and title"
has "$T/out" "closed 1 window(s)" "  and tidy counts it once it is gone"
python3 -c 'import sys, re; src = open(sys.argv[1]).read(); code = re.search(r"python3 -c (\x27)(.*?)\1", src, re.S).group(2); compile(code, "closer", "exec")' "$HOME/Library/Caches/run-seed/tidy-close.command"; check "$?" "0" "  its closer compiles"
# a recorded id never confirmed this pass — yabai down, or the window untitled out of view (after
# a reboot the id may be another window's): never handed to Terminal (re-review 2026-10-08)
for how in down blind; do
  rm -f "$HOME/Library/Caches/run-seed/tidy-close.command"; : > "$T/open.calls"
  # a pid that is gone — never `sleep & kill $!`: a child killed before it execs is still this
  # shell, and runs its EXIT trap (rm -rf "$T"); the suite lost $T that way once
  true & GP=$!; wait $GP
  printf '{"mode":"rc","repo":"%s","topic":"stale","pid":%s,"proc_start":"x","session":"st","started":%s,"window":16350,"screen":"run-repo-stale","screendir":"%s"}' \
    "$T/repo" $GP "$(date +%s)" "$HOME" > "$RUNS/00000000-000031-repo.stale.json"
  printf '[{"id": 16350, "app": "Terminal", "title": "", "space": 1, "is-visible": false, "has-ax-reference": false}]' > "$T/windows.json"
  if [ $how = down ]; then YABAI_OFF=1 YABAI_STUCK=1 DISPATCH_OPEN="$T/open-tc" python3 "$B/dispatch-rc" tidy > "$T/out" 2>&1
  else YABAI_STUCK=1 DISPATCH_OPEN="$T/open-tc" env -u YABAI_OFF python3 "$B/dispatch-rc" tidy > "$T/out" 2>&1; fi
  check "$([ -f "$HOME/Library/Caches/run-seed/tidy-close.command" ] && echo written || echo none)" "none" \
    "  a recorded id not confirmed this pass ($how) is never closed through Terminal"
  rm -f "$RUNS/00000000-000031-repo.stale.json"
done

echo "tidy: the 10-minute job"
mkdir -p "$T/stub"
cat > "$T/stub/launchctl" <<EOF
#!/bin/sh
echo "launchctl \$*" >> "$T/launchctl.calls"
case "\$1" in print) exit 1;; esac
exit 0
EOF
chmod +x "$T/stub/launchctl"
SP2="$HOME/Library/LaunchAgents/org.example.claude.dispatch-tidy.plist"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" schedule-tidy > "$T/out" 2>&1
check "$([ -f "$SP2" ] && echo written || echo missing)" "written" "schedule-tidy writes the plist"
check "$(python3 -c 'import plistlib,sys; d=plistlib.load(open(sys.argv[1],"rb")); print(d["StartInterval"], d["ProgramArguments"][-1])' "$SP2")" \
  "600 tidy" "  every 10 min, running dispatch-rc tidy"
grep -q -- "sweep" "$SP2"; check "$?" "1" "  and never called sweep: autofinish --sweep is the launch pass"
has "$T/launchctl.calls" "bootstrap" "  and loaded into launchd"
python3 -c 'import plistlib,sys; print(plistlib.load(open(sys.argv[1],"rb"))["ProgramArguments"][0])' "$SP2" | grep -q "/.claude/worktrees/"
check "$?" "1" "  calling the primary checkout, not the worktree it was installed from (which is removed once it launches)"
# refresh-tidy: an installed tidier on an older plist is brought up to this code; an up-to-date one, or none, is left
: > "$T/launchctl.calls"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" refresh-tidy > "$T/out" 2>&1
grep -q bootstrap "$T/launchctl.calls"; check "$?" "1" "refresh-tidy: an up-to-date tidier is left alone"
python3 -c 'import plistlib,sys; d=plistlib.load(open(sys.argv[1],"rb")); d["StartInterval"]=3600; plistlib.dump(d, open(sys.argv[1],"wb"))' "$SP2"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" refresh-tidy > "$T/out" 2>&1
check "$(python3 -c 'import plistlib,sys; print(plistlib.load(open(sys.argv[1],"rb"))["StartInterval"])' "$SP2")" "600" "  the hourly one of before 2026-10-08 is rewritten every 10 min"
has "$T/launchctl.calls" "bootstrap" "  and reloaded"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" unschedule-tidy > "$T/out" 2>&1
check "$([ -f "$SP2" ] && echo present || echo gone)" "gone" "unschedule-tidy removes it"
: > "$T/launchctl.calls"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" refresh-tidy > "$T/out" 2>&1
check "$([ -f "$SP2" ] && echo present || echo absent) $(wc -c < "$T/launchctl.calls" | tr -d ' ')" "absent 0" "  refresh-tidy where none is installed: nothing (opt-in per Mac)"
echo "tidy: a label move (wharf-runs/label-prefix-previous)"
LAD=$(dirname "$SP2"); OTP="$LAD/org.old.jobs.dispatch-tidy.plist"; OTS="$LAD/org.old.jobs.dispatch-tidy-soon.plist"
TS2="$LAD/org.example.claude.dispatch-tidy-soon.plist"; rm -f "$TS2"
: > "$OTP"; : > "$T/launchctl.calls"; : > "$T/calls"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" refresh-tidy > "$T/out" 2>&1
check "$([ -f "$SP2" ] && echo present || echo absent) $([ -f "$OTP" ] && echo old)" "absent old" "  no previous key: a tidier under another prefix is not this Mac's (today's behaviour)"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" tidy-soon > "$T/out" 2>&1
check "$([ -f "$TS2" ] && echo loaded || echo none)" "none" "    nor does it bring a tidy-soon"
echo org.old.jobs > "$(cfg_own wharf-runs/label-prefix-previous)"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" tidy-soon > "$T/out" 2>&1
check "$([ -f "$TS2" ] && echo loaded || echo none)" "loaded" "  with it: a tidier under the previous prefix marks a Mac that tidies (tidy-soon)"
rm -f "$TS2"; : > "$T/reallc.calls"
PATH="$T/reallc:$T/stub:$PATH" DISPATCH_LAUNCHCTL=launchctl python3 "$B/dispatch-rc" tidy-soon > "$T/out" 2>&1
check "$?:$([ -f "$TS2" ] && echo loaded || echo none)" "1:none" "  tidy-soon with the real launchctl and a temp HOME: refused (launchd-home-guard), nothing written"
has "$T/out" "tidy-soon: refused: launchctl bootstrap of $TS2 — not under $RH/Library/LaunchAgents" "  …one line naming the plist and the real home"
check "$(wc -c < "$T/reallc.calls" | tr -d ' ')" 0 "  …launchctl never run"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" tidy-soon > "$T/out" 2>&1
check "$([ -f "$TS2" ] && echo loaded || echo none)" "loaded" "  …a stub launchctl: loaded again"
touch "$T/running.org.old.jobs.dispatch-tidy"; : > "$T/launchctl.calls"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" refresh-tidy > "$T/out" 2>&1
check "$([ -f "$SP2" ] && echo present || echo absent) $([ -f "$OTP" ] && echo old)" "absent old" "  the old tidier mid-pass: refresh-tidy leaves it for next time"
rm -f "$T/running.org.old.jobs.dispatch-tidy"; : > "$OTS"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" refresh-tidy > "$T/out" 2>&1
check "$([ -f "$SP2" ] && echo present) $([ -f "$OTP" ] || [ -f "$OTS" ] || echo gone)" "present gone" "  idle: refresh-tidy relabels it — the new tidier written, the old one and its tidy-soon gone"
has "$T/calls" "bootout gui/$(id -u)/org.old.jobs.dispatch-tidy" "    the old one booted out"
: > "$OTS"; touch "$T/running.org.old.jobs.dispatch-tidy-soon"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" refresh-tidy > "$T/out" 2>&1
check "$([ -f "$OTS" ] && echo kept)" "kept" "  the new tidier in place, an old tidy-soon left mid-pass: kept while it runs"
rm -f "$T/running.org.old.jobs.dispatch-tidy-soon"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" refresh-tidy > "$T/out" 2>&1
check "$([ -f "$OTS" ] || echo gone)" "gone" "    and dropped by the next refresh-tidy, the new one loaded"
: > "$OTP"
PATH="$T/stub:$PATH" python3 "$B/dispatch-rc" unschedule-tidy > "$T/out" 2>&1
check "$([ -f "$SP2" ] || [ -f "$OTP" ] || echo gone)" "gone" "  unschedule-tidy removes the tidier under either prefix"
rm -f "$(cfg_own wharf-runs/label-prefix-previous)" "$TS2"

echo "session-asks R2: a skippered run that ends on the WAITING line without bin/ask is failed"
GW="$T/gw"; mkdir -p "$GW" "$HOME/.claude/projects/-g"; git -C "$GW" init -q
wl() { printf '{"type":"assistant","message":{"content":[{"type":"text","text":"done.\\n\\n%s"}]}}\n' "$1" > "$HOME/.claude/projects/-g/$2.jsonl"; }
wl "SAM, THIS SESSION IS WAITING FOR YOU — D1, the cadence" g1
fi
guard() { python3 -c "import importlib.machinery as m, sys; rc=m.SourceFileLoader('rc', '$B/dispatch-rc').load_module(); print(rc.ask_guard(dict(session=sys.argv[1], manager=sys.argv[2], wt='$GW')))" "$@"; }
if part_on 3; then
has <(guard g1 mgr-12345678) "failed: ended on the WAITING line with skipper mgr-1234 live" "no ask.json: failed"
check "$(guard g1 '')" "None" "  a run with no skipper may end on it (R6)"
mkdir -p "$GW/.git/claude"; echo '{"verdict": "none", "session": "g1"}' > "$GW/.git/claude/ask.json"
check "$(guard g1 mgr-1)" "None" "  bin/ask said nobody was there, for this session: allowed"
echo '{"verdict": "none", "session": "an-earlier-run"}' > "$GW/.git/claude/ask.json"
has <(guard g1 mgr-1) "failed:" "  finding 9: an earlier run's verdict is stale — failed"
wl "RELAYED TO coding-7 — D1, the cadence" g2
check "$(guard g2 mgr-1)" "None" "  the RELAYED line is not a WAITING line"
wl "SAM, THIS SESSION IS WAITING FOR YOU — the next step waits for a run to end (dispatch --next once one has)" g3
check "$(guard g3 mgr-1)" "None" "  finding 7: dispatch's own run-cap refusal is no ask"
wl "SAM, THIS SESSION IS WAITING FOR YOU — log in to gh on buildbox" g4
has <(guard g4 mgr-12345678) "failed: ended on the WAITING line" "  a manual step is"
wl "SAM, THIS SESSION IS WAITING FOR YOU — pick option A or B" g5
has <(guard g5 mgr-12345678) "failed: ended on the WAITING line" "  second review: any other WAITING line is an ask (the default flipped)"
wl "SAM, THIS SESSION IS WAITING FOR YOU — nothing to do yet; the reviewers are running" g6
check "$(guard g6 mgr-1)" "None" "  'nothing to do' is not"
echo "session-asks R2, finding 10: a headless run's guard is stored on its record"
# a claude that ends its turn on STUB_LAST: written as the session's transcript, which the guard reads
cat > "$T/askclaude" <<EOF
#!/bin/sh
sid=""; prev=""; for a in "\$@"; do [ "\$prev" = --session-id ] && sid="\$a"; prev="\$a"; done
mkdir -p "\$HOME/.claude/projects/-stub"
printf '{"type":"assistant","message":{"content":[{"type":"text","text":"done.\\\\n\\\\n%s"}]}}\n' "\$STUB_LAST" > "\$HOME/.claude/projects/-stub/\$sid.jsonl"
echo ok
EOF
chmod +x "$T/askclaude"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
DISPATCH_CLAUDE="$T/askclaude" STUB_LAST="SAM, THIS SESSION IS WAITING FOR YOU — D2, the region" DISPATCH_MANAGER=mgr-x DISPATCH_PLAN=mgr-x DISPATCH_LOG="$HOME/hl.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("ask_guard", "none")[:46])' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "failed: ended on the WAITING line with skipper" "  a skippered headless run that asked the owner: failed, on its record"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
DISPATCH_CLAUDE="$T/askclaude" STUB_LAST="RELAYED TO coding-7 — D2, the region" DISPATCH_MANAGER=mgr-x DISPATCH_PLAN=mgr-x DISPATCH_LOG="$HOME/hl2.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("ask_guard", "none"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "none" "  one that relayed: nothing stored"

echo "claude-host (docs/record/tcc-one-identity-2026-10-18.md): once rc-hosts says so, the job and its claude go through it"
# rc-hosts --launcher's answer once this Mac's sitting is done; a stand-in claude-host that runs
# claude as its child and says which pids it and that child had
printf '#!/bin/sh\n[ "$1" = --launcher ] && echo "%s/fakehost"\n' "$T" > "$T/rch"; chmod +x "$T/rch"
cat > "$T/fakehost" <<EOF
#!/bin/sh
[ "\$1" = claude ] && shift
sleep 3 &   # a decoy child first, as the runner's \$(env | sed …) subshell was: a pgrep -P would take it
sh -c '"\$0" "\$@"; sleep 2' "$T/claude" "\$@" & c=\$!   # a child that lives a moment, as claude does
[ -n "\$CLAUDE_HOST_PIDFILE" ] && echo \$c > "\$CLAUDE_HOST_PIDFILE"   # what claude-host publishes
echo "\$\$ \$c" > "$T/fakehost.pids"; wait \$c
EOF
chmod +x "$T/fakehost"
DISPATCH_RCHOSTS="$T/rch" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
has "$P" "<array><string>$T/fakehost</string><string>$PRIM/modules/wharf-runs/bin/dispatch</string>" "the one-shot job starts dispatch through claude-host"
# …and names the overlay's shim where one is installed, the path its jobs always named (the stand-in)
: > "$OVL/bin/dispatch"
ovl_cfg; REGATTA_CONFIG="$T/config-ovl" DISPATCH_RCHOSTS="$T/rch" "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl)
has "$P" "<array><string>$T/fakehost</string><string>$OVL/bin/dispatch</string>" "  the overlay's shim, where an overlay is installed"
rm -f "$OVL/bin/dispatch"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl)
grep -q fakehost "$P"; check $? 1 "  and not before this Mac's sitting (rc-hosts says nothing)"
env -u DISPATCH_CLAUDE DISPATCH_RCHOSTS="$T/rch" "$B/dispatch" $BR --repo "$T/repo" --dry-run | grep -qF "run $T/fakehost claude "; check $? 0 "the run's claude is claude-host's claude mode"
PL=$(basename "$P" .plist); : > "$T/claude.calls"
env -u DISPATCH_CLAUDE DISPATCH_RCHOSTS="$T/rch" DISPATCH_LOG="$HOME/ch.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless
has "$HOME/ch.log" "== exit 0" "  a headless run through it runs to the end"
has "$T/claude.calls" "claude -p You are an unattended session" "  claude got the prompt"
read -r hpid kpid < "$T/fakehost.pids"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["pid"])' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "$kpid" "  the record's pid is claude's, claude-host's child, not claude-host's ($hpid): sessions/<pid>.json is claude's"
env -u DISPATCH_CLAUDE DISPATCH_RCHOSTS="$T/rch" "$B/dispatch" --start "/finish x --unattended" "$T/repo" "finish · idle-check" --dry-run > "$T/out" 2>&1
hpfile=$(grep -o "CLAUDE_HOST_PIDFILE=[^ ]*" "$T/out" | head -1 | cut -d= -f2-)
check "${hpfile:+named}" "named" "a --start --dry-run prints the pid file claude-host would write"
mkdir -p "$(dirname "$hpfile")"; echo keep > "$hpfile"
env -u DISPATCH_CLAUDE DISPATCH_RCHOSTS="$T/rch" "$B/dispatch" --start "/finish x --unattended" "$T/repo" "finish · idle-check" --dry-run > /dev/null 2>&1
check "$(cat "$hpfile" 2>/dev/null)" "keep" "  and removes nothing: a dry run prints, it never deletes"
rm -f "$hpfile"

fi
# ---- part 1: the queue (docs/dispatch-queue-2026-10-25.md S1): one ref every host c
echo "the queue (docs/dispatch-queue-2026-10-25.md S1): one ref every host claims from by compare-and-swap"
# The home is a bare repo here, the logbook repo on the Macs; a second host is a second HOME (its own
# cache clone, reservations, records and LaunchAgents) beside the same home. Every name is synthetic.
git init -q --bare "$T/queue.git"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
export DISPATCH_HOST=laptop
QB="$B/dispatch-queue"; HA="$T/home"; HB="$T/home-b"; mkdir -p "$HB/Library/LaunchAgents"   # HA is HOME
export DISPATCH_ACCOUNT="$T/acct"   # queue claims judge named logins through the same stand-in as fire time
QC=(--cap 3 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
QGIT=(env GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t git --git-dir="$T/queue.git")
qtree() { "${QGIT[@]}" ls-tree -r --name-only refs/regatta/queue -- queue/ 2>/dev/null | tr '\n' ' ' | sed 's/ $//'; }
cat > "$T/qget.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
print(" ".join(",".join(sorted(d[k])) if isinstance(d.get(k), dict) else str(d.get(k)) for k in sys.argv[1:]))
PY
qget() { local k=$1; shift; "${QGIT[@]}" show "refs/regatta/queue:queue/$k.json" 2>/dev/null | python3 "$T/qget.py" "$@" 2>/dev/null; }
qplists() { ls "$1"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.*.q[0-9]*.plist 2>/dev/null; }
qreset() {
  "${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
  rm -rf "$HA/Library/Caches/run-seed/queue" "$HA/Library/Caches/run-seed/queue-local" "$HB/Library/Caches/run-seed"
  rm -f $(qplists "$HA") $(qplists "$HB")
}
# a claimed entry's job run as launchd would: its environment, this checkout's dispatch with its arguments
cat > "$T/qfire.py" <<'PY'
import plistlib, shlex, sys
d = plistlib.load(open(sys.argv[1], "rb"))
env = " ".join("%s=%s" % (k, shlex.quote(v)) for k, v in d["EnvironmentVariables"].items())
a = d["ProgramArguments"]
a = a[next(i for i, x in enumerate(a) if x.endswith("/dispatch")) + 1:]   # past a launcher, if one went first
print("env %s %s %s" % (env, shlex.quote(sys.argv[2]), " ".join(shlex.quote(x) for x in a)))
PY
qfire() { python3 "$T/qfire.py" "$1" "$B/dispatch" > "$T/qfire.sh"; bash "$T/qfire.sh"; }
qenv() { python3 -c 'import plistlib, sys; print(plistlib.load(open(sys.argv[1], "rb"))["EnvironmentVariables"][sys.argv[2]])' "$@"; }
qreset

# the child link on the queue road (dispatch's header, The child link): the entry carries the parent and the id
if part_on 3; then
QK="$FOLD/children"; [ -d "$FOLD" ] && rm_own "$FOLD"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 CLAUDE_CODE_SESSION_ID=sess-q "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1); QKID=$(qenv "$QP" DISPATCH_SID 2>/dev/null)
check "$(qenv "$QP" DISPATCH_PARENT 2>&1) $(printf '%s\n' "$QKID" | grep -cE '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')" "sess-q 1" \
  "a session's run through the queue, claimed here: its job carries the session and the child's id to the fire path"
check "$(cat "$QK/$QKID.json" 2>&1)" '{"parent": "sess-q"}' "  linked on the caller's host once the entry is put"
hasnt "$T/out" "linked:" "  silently: a caller reads every line dispatch prints"
check "$("${QGIT[@]}" show refs/regatta/queue:queue/repo--demo.json 2>/dev/null | python3 -c 'import json, sys; e = json.load(sys.stdin)["env"]; print(e.get("DISPATCH_PARENT"), e.get("DISPATCH_SID"))' 2>&1)" \
  "sess-q None" "  the claim spent the id: the stored entry keeps the parent alone, so no later hand-out reuses it"
: > "$T/claude.calls"; : > "$T/env.calls"
QLOG=$(qenv "$QP" DISPATCH_LOG)
DISPATCH_MAX_RUNS=5 qfire "$QP"
has "$T/claude.calls" "--session-id $QKID " "  fired: the run is the session its caller linked"
has "$QLOG" "== linked: child $QKID of session sess-q (Sheepfold)" "  and links it where it runs"
check "$(grep -cE '^DISPATCH_(PARENT|SID)=' "$T/env.calls")" "0" "  its session inherits neither variable"
qreset; rm_own "$FOLD"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-at "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" --headless > /dev/null 2>&1
QAP=$(pl); QAK=$(qenv "$QAP" DISPATCH_SID 2>/dev/null)
rm_own "$FOLD"   # as the 14 days' prune would take the link of a run scheduled that far out
# fired now, in this year: $FUT is 30 days out, so in December its plist names next year and the year guard refuses it
python3 -c 'import plistlib, sys, time; d = plistlib.load(open(sys.argv[1], "rb")); d["EnvironmentVariables"]["DISPATCH_YEAR"] = time.strftime("%Y"); plistlib.dump(d, open(sys.argv[1], "wb"))' "$QAP"
DISPATCH_MAX_RUNS=5 qfire "$QAP" > /dev/null 2>&1
check "$(qget repo--demo state) $(cat "$QK/$QAK.json" 2>&1)" 'claimed {"parent": "sess-at"}' \
  "a one-shot that fires and puts its entry writes its link again, before any host may take it"
qreset; rm_own "$FOLD"; rm -f "$QAP"
# A live run's own --next is stored on its entry, before any host starts that step. The queue reply
# takes an early return in dispatch; exercise that return through the CLI, retaining every preflight.
cat > "$T/qrecorded.py" <<'PY'
import json, os, sys
if sys.argv[1] == "enqueue":
    args = sys.argv[2:]
    env = dict(args[i + 1].split("=", 1) for i, arg in enumerate(args) if arg == "--env")
    with open(os.environ["QLINK_ENV"], "w") as f:
        json.dump(env, f)
    print(json.dumps({"result": "next recorded", "qid": "fleet:repo--step"}))
else:
    os.execv(sys.executable, [sys.executable, os.environ["QREAL"]] + sys.argv[1:])
PY
own sess-A
DISPATCH_LABEL= DISPATCH_QUEUE_BIN="$T/qrecorded.py" QREAL="$QB" QLINK_ENV="$T/qlink-env.json" nx --on here > "$T/qlink-next.out" 2>&1
check "$?" "0" "a recorded --next returns successfully before its child starts"
has "$T/qlink-next.out" "your --next step was recorded" "  it takes the recorded-next return"
QNSID=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("DISPATCH_SID", ""))' "$T/qlink-env.json")
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("DISPATCH_PARENT", ""))' "$T/qlink-env.json") $(printf '%s\n' "$QNSID" | grep -cE "$UUIDRE")" \
  "sess-A 1" "  the stored next step carries the caller and a new child id"
check "$(cat "$QK/$QNSID.json" 2>&1)" '{"parent": "sess-A"}' "  its child link exists on the caller's host before a later remote start"
hasnt "$T/qlink-next.out" "linked:" "  the recorded-next link is silent"
rm_own "$FOLD"
cat > "$T/qlink.py" <<'PY'
import importlib.machinery, importlib.util, sys
ld = importlib.machinery.SourceFileLoader("dq", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader("dq", ld)); ld.exec_module(q)
sid = "0b6c5a1e-1f2a-4c3d-8e9f-a0b1c2d3e4f5"
env = {"DISPATCH_PARENT": "sess-q", "DISPATCH_SID": sid}
# a claim spends the id in the stored entry (never in the claimer's copy), and a hand-back finds none
mine = {"id": "e1", "state": "queued", "env": dict(env)}
entries = {"k": dict(mine, env=mine["env"])}
q.apply_changes(entries, [{"op": "claim", "key": "k", "host": "hosta", "at": 10, "job": "j1", "cond": {"id": "e1"}}])
q.apply_changes(entries, [{"op": "requeue", "key": "k", "host": "hosta", "at": 11, "cond": {"id": "e1"}}])
print(entries["k"]["state"], sorted(entries["k"]["env"]), sorted(mine["env"]))
print(q.bad_args({"args": [], "env": env}))
print(q.bad_args({"args": [], "env": {"DISPATCH_PARENT": "../x"}}))
print(q.bad_args({"args": [], "env": {"DISPATCH_PARENT": "sess-q", "DISPATCH_SID": "NOT-A-UUID"}}))
print(sorted(q.carried_env({"env": env}).items()) == sorted(env.items()))
print(sorted(q.carried_env({"env": env, "requeued_at": 5})), sorted(q.carried_env({"env": env, "resumed_from": "x"})))
print(q.REC_ENV["parent"], "session" in q.REC_ENV)
PY
check "$(python3 "$T/qlink.py" "$QB" 2>&1)" "queued ['DISPATCH_PARENT'] ['DISPATCH_PARENT', 'DISPATCH_SID']
None
env DISPATCH_PARENT '../x' is no session id
env DISPATCH_SID 'NOT-A-UUID' is no session id
True
['DISPATCH_PARENT'] ['DISPATCH_PARENT']
DISPATCH_PARENT False" \
  "a claim spends the id (the claimer's copy keeps it); the queue holds both to their patterns; a requeued or resumed entry's job drops it, and a record's rebuild carries the parent alone"
fi

# peer-manager-relay S1 on the queue road: a typed skipper's queued run carries the page in its entry
if part_on 1; then
printf '#!/bin/sh\necho sp-q\n' > "$T/qhelm"; chmod +x "$T/qhelm"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 DISPATCH_HELM="$T/qhelm" CLAUDE_CODE_SESSION_ID=sk-q "$B/dispatch" $BR --repo "$T/repo" --on here --headless --skipper > "$T/out" 2>&1
check "$? $("${QGIT[@]}" show refs/regatta/queue:queue/repo--demo.json 2>/dev/null | grep -c 'DISPATCH_PLAN_SPACE.*sp-q')" "0 1" \
  "a typed skipper's run through the queue: its entry carries the page dispatch published (the S1 landing)"
qreset

# S5 (eligibility): the berth load pick retires with a queue home, and a need nobody meets is refused
printf 'laptop:feat-a\n' > "$(cfg_own wharf-runs/features)"
env -u DISPATCH_LABEL -u DISPATCH_DEFAULT_ON DISPATCH_MAX_RUNS=5 BERTH_SSH=/nonexistent "$B/dispatch" $BR --repo "$T/repo" --on auto --needs feat-z --headless > "$T/out" 2>&1
check "$? $("${QGIT[@]}" show refs/regatta/queue:queue/repo--demo.json 2>/dev/null | wc -c | tr -d ' ')" "2 0" "a need no host meets: refused (exit 2), nothing queued"
has "$T/out" "refused, never queued — end with the WAITING line — the next step waits for a run to end" "  with the cap's waiting words"
has "$T/out" "laptop lacks feat-z" "  and the queue's reason"
qreset
env -u DISPATCH_LABEL -u DISPATCH_DEFAULT_ON DISPATCH_MAX_RUNS=5 BERTH_SSH=/nonexistent "$B/dispatch" $BR --repo "$T/repo" --on auto --needs feat-a --headless > "$T/out" 2>&1
check "$? $(grep -c 'dispatch: berth' "$T/out")" "0 0" "--on auto with a queue home: no berth pick (its load rule retires; the queue places the run)"
check "$("${QGIT[@]}" show refs/regatta/queue:queue/repo--demo.json 2>/dev/null | python3 "$T/qget.py" needs state)" "['feat-a'] claimed" "  the entry carries the need and, with room and the line, is claimed here"
qreset
env -u DISPATCH_LABEL -u DISPATCH_DEFAULT_ON DISPATCH_MAX_RUNS=5 BERTH_SSH=/nonexistent "$B/dispatch" $BR --repo "$T/repo" --on auto --needs feat-a,feat-a --headless > "$T/out" 2>&1
check "$? $("${QGIT[@]}" show refs/regatta/queue:queue/repo--demo.json 2>/dev/null | python3 "$T/qget.py" needs state)" "0 ['feat-a'] claimed" "a need named twice is said once: the carried flag agrees with the entry (S5's landing review)"
qreset
rm -f "$(cfg_own wharf-runs/features)"
# a run now, here: enqueued, claimed with room, started by a job that runs at load
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "0" "a run now, with a queue home: through the queue"
has "$T/out" "started from the queue: fleet:repo--demo (normal) on this Mac, at once" "  claimed here at once, with room"
QP=$(qplists "$HA" | head -1)
has "$QP" "<key>RunAtLoad</key>" "  its job runs at load: no calendar minute to wait for"
has "$QP" "<string>--from-queue</string>" "  as dispatch --from-queue…"
has "$QP" "<string>fleet:repo--demo</string>" "  …naming its entry"
has "$QP" "<string>--headless</string>" "  the run's flags travel in the entry"
has "$QP" "<key>DISPATCH_LOADED_AT</key>" "  its load time travels, for the load-to-start seconds"
check "$(qget repo--demo state claimed_by running_on priority)" "claimed laptop laptop normal" "  the entry in the ref: claimed by this host"
check "$("${QGIT[@]}" rev-list --count refs/regatta/queue)" "1" "  the ref is one orphan commit, however many writes (it never grows)"
check "$(python3 "$QB" reserved "${QC[@]}")" "1" "  the claim holds a slot until its record exists"
check "$(DISPATCH_MAX_RUNS=5 "$B/dispatch" --slots)" "1 5" "  --slots counts it beside the records"
: > "$T/claude.calls"
QLOG=$(qenv "$QP" DISPATCH_LOG)   # read first: the job removes its own plist at its end
DISPATCH_MAX_RUNS=5 qfire "$QP"
check "$([ -f "$QP" ] && echo kept || echo gone)" "gone" "  its plist went with it, as a one-shot's does"
has "$QLOG" "== from the queue: fleet:repo--demo (normal), " "the job's run says where it came from…"
has "$QLOG" "s from its job's load" "  …and its load-to-start seconds"
has "$QLOG" "== exit 0" "  it ran to its end"
check "$(rcpt "$QLOG" 3) $(rcptf "$QLOG" store)" "attempt confirmed ended:ended 1 fleet" "  its receipts: one try of the claim's (S18)"
check "$(rcptf "$QLOG" session)" "$(python3 -c '
import json, os, sys
print([d for d in map(json.loads, open(os.path.join(os.path.dirname(sys.argv[1]), "queue.jsonl"))) if d.get("event") == "ended"][-1]["session"])' "$QLOG")" "  its session the one the queue's end names"
check "$(grep -c '^DISPATCH_LOADED_AT=' "$T/env.calls")" "0" "  its session never sees the job's DISPATCH_LOADED_AT (the env -u lists)"
check "$(qtree)" "" "  its end removed the entry, by compare-and-swap (its session was the entry's)"
check "$(python3 "$QB" reserved "${QC[@]}")" "0" "  and its reservation went once its record existed"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("queue"), d.get("prio"))' "$(ls -t "$RUNS"/*.json | head -1)")" \
  "fleet:repo--demo normal" "  the record names its entry and its rank"
qreset
# the extension's tool is matched by a pattern: its whole name reads as a private word to the publish gate
check "$(grep -c -- ' --chrome ' "$T/claude.calls") $(grep -c 'mcp__[a-z]*-in-chrome' "$T/claude.calls")" "0 0" \
  "  a run whose needs name no chrome: no --chrome and no extension tool (needs-chrome, 2026-11-17)"
echo "  needs-chrome: a run that needs chrome starts with Claude in Chrome on and its tools allowed"
printf 'laptop:chrome\n' > "$(cfg_own wharf-runs/features)"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --needs chrome --headless > "$T/out" 2>&1
check "$?" "0" "a run with --needs chrome, on a host whose features name chrome: through the queue"
QP=$(qplists "$HA" | head -1)
has "$QP" "<string>chrome</string>" "  its job carries the need back to dispatch"
: > "$T/claude.calls"
DISPATCH_MAX_RUNS=5 qfire "$QP"
check "$(grep -c -- ' --chrome ' "$T/claude.calls")" "1" "  its claude starts with --chrome"
has "$T/claude.calls" "--allowedTools Read Write" "  beside its allowed tools…"
check "$(grep -o -- '--allowedTools .* --disallowedTools' "$T/claude.calls" | grep -c ' mcp__[a-z]*-in-chrome ')" "1" "  …which allow the extension's tools"
# runs-gh-reads (2026-11-25): gh's writes, from wharf's hooks/run_gh.py, never every gh call
check "$(sed 's/.*--disallowedTools//' "$T/claude.calls" | grep -c -F 'Bash(gh:*)')" "0" \
  "  its denied list holds no whole-gh rule…"
has "$T/claude.calls" "Bash(gh pr merge:*) Bash(* gh pr merge *) Bash(* gh pr merge) Bash(*/gh pr merge *) Bash(*/gh pr merge)" "  …but gh pr merge, by the start, after a space and after a path"
has "$T/claude.calls" "Bash(gh api*graphql*mutation*)" "  …and a graphql mutation (run_gh's list)"
hasnt "$T/claude.calls" "Bash(gh pr create:*)" "  …while D1 B's opened writes (pr create, issue create) pass to the gate"
has "$T/claude.calls" "This run needs Chrome (its needs name chrome)" "  and its prompt's first act proves the extension answers…"
check "$(grep -q 'mcp__[a-z]*-in-chrome__select_browser' "$T/claude.calls" && echo found)" "found" "  …selecting a browser itself when several are connected (two browsers on one Mac, 2026-11-18)"
has "$T/claude.calls" "createIfEmpty: true" "  …and asking for a tab group it may create"
has "$T/claude.calls" "After \`$T/peer/bin/ask apply\` and your start report below, and before any of the brief's own work" "  …after ask apply and the start report, never before them (the build review)"
has "$T/claude.calls" "run \`$T/peer/bin/ask relay <the brief> <Dn>\`, report \`relayed\`, and end on the line it prints" "  …and a stop goes the ask road: a skippered run's bare WAITING line is an unrelayed ask"
has "$T/claude.calls" "Reversible: no, and no Recommended line, so that only" "  …as an item only the owner answers: a skipper's answer would restart it on a host it cannot fix (the build review)"
check "$(grep -c 'Reversible: yes; options A' "$T/claude.calls")" "0" "  …never a Reversible: yes item"
has "$T/claude.calls" "that stop also skips the review loop, the check and every step mark below" "  …and the stop skips the review loop and the check"
check "$(grep -c 'Chrome did not answer this run' "$T/claude.calls")" "0" "  …never the bare line where that road exists"
qreset
# vendor-github-parity-redo S4: gate first on started claude's PATH, GH_TOKEN=gh-gate, GIT_CONFIG_COUNT where host helper is gh's, and Bash(gh:*) when gate missing
GENV_STUB="$T/env-stub"
printf '#!/bin/sh\nprintf "PATH=%%s\\nGH_TOKEN=%%s\\nGIT_CONFIG_COUNT=%%s\\nGIT_CONFIG_KEY_0=%%s\\nGIT_CONFIG_VALUE_0=%%s\\nGIT_CONFIG_KEY_1=%%s\\nGIT_CONFIG_VALUE_1=%%s\\nGIT_CONFIG_KEY_2=%%s\\nGIT_CONFIG_VALUE_2=%%s\\nGIT_CONFIG_KEY_3=%%s\\nGIT_CONFIG_VALUE_3=%%s\\n" "$PATH" "${GH_TOKEN:-unset}" "${GIT_CONFIG_COUNT:-unset}" "${GIT_CONFIG_KEY_0:-unset}" "${GIT_CONFIG_VALUE_0:-unset}" "${GIT_CONFIG_KEY_1:-unset}" "${GIT_CONFIG_VALUE_1:-unset}" "${GIT_CONFIG_KEY_2:-unset}" "${GIT_CONFIG_VALUE_2:-unset}" "${GIT_CONFIG_KEY_3:-unset}" "${GIT_CONFIG_VALUE_3:-unset}" > "%s/genv.out"\nexec "%s/claude" "$@"\n' "$T" "$T" > "$GENV_STUB"; chmod +x "$GENV_STUB"
printf '[credential "https://github.com"]\n\thelper =\n\thelper = !/usr/bin/gh auth git-credential\n' > "$T/gh.gitconfig"
: > "$T/claude.calls"; rm -f "$T/genv.out"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/gh.gitconfig" DISPATCH_CLAUDE="$GENV_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP"
has "$T/genv.out" "GH_TOKEN=gh-gate" "  S4: started claude gets GH_TOKEN=gh-gate"
check "$(grep -c '^PATH=[^:]*wharf/gate:' "$T/genv.out")" "1" "  S4: started claude gets wharf's gate folder first on PATH"
has "$T/genv.out" "GIT_CONFIG_COUNT=2" "  S4: GIT_CONFIG_COUNT set where host helper is gh's"
has "$T/genv.out" "GIT_CONFIG_KEY_0=credential.https://github.com.helper" "  S4: resets host github helper first"
has "$T/genv.out" "wharf/gate/git-credential" "  S4: names gate/git-credential as helper"
qreset
rm -f "$T/t1.gitconfig"
git config --file "$T/t1.gitconfig" --add credential.helper '!gh auth git-credential'
git config --file "$T/t1.gitconfig" --add credential.https://other.example.com.helper ''
git config --file "$T/t1.gitconfig" --add credential.https://other.example.com.helper '!other-helper'
: > "$T/claude.calls"; rm -f "$T/genv.out"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/t1.gitconfig" DISPATCH_CLAUDE="$GENV_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP"
has "$T/genv.out" "GIT_CONFIG_COUNT=4" "  S4: T1 bare gh helper replays unrelated URL override"
has "$T/genv.out" "GIT_CONFIG_VALUE_3=!other-helper" "  S4: T1 unrelated URL override preserved"
qreset
rm -f "$T/t2.gitconfig"
git config --file "$T/t2.gitconfig" --add credential.helper '!other-helper'
git config --file "$T/t2.gitconfig" --add credential.https://github.com.helper '!gh auth git-credential'
: > "$T/claude.calls"; rm -f "$T/genv.out"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/t2.gitconfig" DISPATCH_CLAUDE="$GENV_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP"
has "$T/genv.out" "GIT_CONFIG_COUNT=3" "  S4: T2 URL-specific gh helper without reset preserves inherited global helper"
has "$T/genv.out" "GIT_CONFIG_VALUE_1=!other-helper" "  S4: T2 inherited global fallback emitted first"
qreset
# S4 review: dispatch's GIT_CONFIG_COUNT rewrite preserves per-user, wildcard, mixed-case, port, parent-URL and trailing global helpers
GCRED_STUB="$T/cred-stub"
cat > "$GCRED_STUB" <<'SH'
#!/bin/sh
env | grep '^GIT_CONFIG_' > "$GCRED_DUMP" || true
exec "$GCRED_ORIG" "$@"
SH
chmod +x "$GCRED_STUB"
cat > "$T/s4_cred_check.py" <<'PY'
import os, subprocess, sys
dump, cfgp, url, want = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
env = {"PATH": os.environ["PATH"], "HOME": "/nonexistent", "GIT_CONFIG_GLOBAL": cfgp,
       "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "GIT_TRACE": "1"}
for line in open(dump).read().splitlines():
    k, _, v = line.partition("=")
    env[k] = v
r = subprocess.run(["git", "credential", "fill"], input=f"url={url}\n\n",
                   capture_output=True, text=True, env=env, cwd="/")
ran = [l.split("run_command: ", 1)[1] for l in r.stderr.splitlines() if "run_command: " in l]
print("ok" if ran == want else f"got={ran} want={want}")
PY
rm -f "$T/ov-user.gitconfig" "$T/gcred.env"
printf '[credential "https://github.com"]\n\thelper =\n\thelper = !/usr/bin/gh auth git-credential\n[credential "https://acct-a%sgithub.com"]\n\thelper =\n\thelper = !echo ACCT_PAT\n' '@' > "$T/ov-user.gitconfig"
: > "$T/claude.calls"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
GCRED_DUMP="$T/gcred.env" GCRED_ORIG="$T/claude" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/ov-user.gitconfig" DISPATCH_CLAUDE="$GCRED_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP"
check "$(python3 "$T/s4_cred_check.py" "$T/gcred.env" "$T/ov-user.gitconfig" "https://acct-a""@""github.com/o/r" "'echo ACCT_PAT get'")" "ok" \
  "  S4: dispatch preserves per-user credential helper over matched host helper"
qreset
rm -f "$T/ov-trail.gitconfig" "$T/gcred.env"
printf '[credential "https://github.com"]\n\thelper =\n\thelper = !/usr/bin/gh auth git-credential\n[credential]\n\thelper = !echo GLOBAL_TRAILING\n' > "$T/ov-trail.gitconfig"
: > "$T/claude.calls"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
WG_DIR="$(cd "$B/../../wharf/gate" && pwd)"
GCRED_DUMP="$T/gcred.env" GCRED_ORIG="$T/claude" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/ov-trail.gitconfig" DISPATCH_GH_GATE="$WG_DIR" DISPATCH_CLAUDE="$GCRED_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP"
WG_CRED="$WG_DIR/git-credential"
check "$(python3 "$T/s4_cred_check.py" "$T/gcred.env" "$T/ov-trail.gitconfig" "https://github.com/o/r" "'$WG_CRED get'" "'echo GLOBAL_TRAILING get'")" "ok" \
  "  S4: dispatch preserves trailing global credential helper after matched URL reset"
qreset
rm -f "$T/sib.gitconfig"
git config --file "$T/sib.gitconfig" --add credential.helper store
git config --file "$T/sib.gitconfig" --add credential.helper '!"/opt/my tools/gh" auth git-credential'
: > "$T/claude.calls"; rm -f "$T/genv.out"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/sib.gitconfig" DISPATCH_CLAUDE="$GENV_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP"
has "$T/genv.out" "GIT_CONFIG_COUNT=3" "  S4: sibling helper + quoted gh emits reset + both helpers"
has "$T/genv.out" "GIT_CONFIG_VALUE_1=store" "  S4: sibling helper (store) preserved in order"
has "$T/genv.out" "GIT_CONFIG_VALUE_2=!" "  S4: quoted gh helper rewritten to gate/git-credential"
has "$T/genv.out" "wharf/gate/git-credential" "  S4: quoted gh helper points at wharf/gate/git-credential"
qreset
rm -f "$T/heal.gitconfig"
git config --file "$T/heal.gitconfig" credential.https://github.com.helper '!f() { [ "$1" != get ] || python3 /opt/dispatch-rc builder-gh-heal </dev/null >/dev/null 2>&1; /usr/bin/gh auth git-credential "$@"; }; f'
: > "$T/claude.calls"; rm -f "$T/genv.out"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/heal.gitconfig" DISPATCH_CLAUDE="$GENV_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP"
has "$T/genv.out" "GIT_CONFIG_COUNT=2" "  S4: builder-gh-heal wrapper emits reset + rewritten wrapper"
has "$T/genv.out" "builder-gh-heal" "  S4: builder-gh-heal wrapper preserved"
has "$T/genv.out" "wharf/gate/git-credential" "  S4: inner gh auth git-credential rewritten to gate/git-credential"
qreset
printf '[credential]\n\thelper = store\n' > "$T/store.gitconfig"
: > "$T/claude.calls"; rm -f "$T/genv.out"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/store.gitconfig" DISPATCH_CLAUDE="$GENV_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP"
has "$T/genv.out" "GIT_CONFIG_COUNT=unset" "  S4: non-gh helper (store) leaves GIT_CONFIG_COUNT unset"
qreset
: > "$T/claude.calls"; rm -f "$T/genv.out"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
DISPATCH_GH_GATE="$T/no-gate" DISPATCH_CLAUDE="$GENV_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP" > "$T/genv-miss.run" 2>&1
has "$T/claude.calls" "Bash(gh:*)" "  S4: missing gate file falls back to Bash(gh:*)"
has "$T/genv-miss.run" "the gh gate is missing" "  S4: missing gate logged"
has "$T/genv.out" "GH_TOKEN=unset" "  S4: missing gate does not set GH_TOKEN=gh-gate"
qreset
mkdir -p "$T/half-gate"; printf '#!/bin/sh\nexit 0\n' > "$T/half-gate/gh"; chmod +x "$T/half-gate/gh"
: > "$T/claude.calls"; rm -f "$T/genv.out"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
DISPATCH_GH_GATE="$T/half-gate" DISPATCH_CLAUDE="$GENV_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP" > "$T/genv-half.run" 2>&1
has "$T/claude.calls" "Bash(gh:*)" "  S4: gate missing git-credential falls back to Bash(gh:*)"
has "$T/genv.out" "GH_TOKEN=unset" "  S4: gate missing git-credential does not set GH_TOKEN=gh-gate"
qreset
printf '[credential]\n\thelper = "!x \377"\n' > "$T/badcred.gitconfig"   # a value that does not decode: a read that failed
: > "$T/claude.calls"; rm -f "$T/genv.out"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$T/badcred.gitconfig" DISPATCH_CLAUDE="$GENV_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP" > "$T/genv-cred.run" 2>&1
has "$T/claude.calls" "Bash(gh:*)" "  S4: a git that does not say its credential helpers: every gh call denied"
has "$T/genv-cred.run" "credential helpers do not read" "  …said in the log"
has "$T/genv.out" "GH_TOKEN=unset" "  …and no GH_TOKEN=gh-gate, which gh's own helper would hand git as the password"
qreset
: > "$T/claude.calls"; rm -f "$T/genv.out"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
REAL_PY3=$(command -v python3); LOGIN_BIN="$HOME/.local/bin"; mkdir -p "$LOGIN_BIN"   # which dispatch puts first
printf '#!/bin/sh\n[ "$2" != git-cred-env ] || exit 1\nexec "%s" "$@"\n' "$REAL_PY3" > "$LOGIN_BIN/python3"; chmod +x "$LOGIN_BIN/python3"
DISPATCH_CLAUDE="$GENV_STUB" DISPATCH_MAX_RUNS=5 qfire "$QP" > "$T/genv-crash.run" 2>&1; rm -f "$LOGIN_BIN/python3"
has "$T/claude.calls" "Bash(gh:*)" "  S4: a run_gh that crashes: every gh call denied"
has "$T/genv-crash.run" "the gate off (" "  …the gate off, said in the log"
has "$T/genv-crash.run" "run_gh.py did not run)" "  …with that cause"
hasnt "$T/genv-crash.run" "credential helpers do not read" "  …never as git's helpers"
has "$T/genv.out" "GH_TOKEN=unset" "  …and no GH_TOKEN=gh-gate"
qreset
echo "  needs-chrome without helm's ask road: the one waiting line, from the core's prefix"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --needs chrome --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
: > "$T/claude.calls"
DISPATCH_HELM= DISPATCH_MAX_RUNS=5 qfire "$QP"
check "$(grep -c -- ' --chrome ' "$T/claude.calls")" "1" "  its claude starts with --chrome"
has "$T/claude.calls" "THIS SESSION IS WAITING FOR YOU — Chrome did not answer this run (needs: chrome): " "  it ends on the core's WAITING line…"
check "$(grep -c '🛑 [^\`]*THIS SESSION IS WAITING FOR YOU — Chrome did not' "$T/claude.calls")" "1" "  …marked 🛑 by the core, never a FAILED line"
check "$(grep -c 'ask relay <the brief>' "$T/claude.calls")" "0" "  …and names no relay it cannot make"
qreset
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless --dry-run --needs chrome 2>&1 | grep -qF -- ", --chrome (needs chrome)" \
  && echo "  ok   a dry run says it" || fail "needs chrome dry run"
qreset
echo "  needs-chrome on a login that never finished Claude in Chrome's intro: marked before claude starts (chrome-run-gaps)"
# the intro waits for Return before a visible run's first turn (claude's setup screens read the login's .claude.json
# `hasCompletedClaudeInChromeOnboarding`); the stand-in claude copies the login's file as it found it at its start
CJ="$HOME/.claude.json"   # the default login's file (the run picks no other here)
printf '#!/bin/sh\ncp "%s" "%s/cj.at-start" 2>/dev/null\nexec "%s/claude" "$@"\n' "$CJ" "$T" "$T" > "$T/claude-cj"; chmod +x "$T/claude-cj"
printf '{\n  "numStartups": 7,\n  "projects": {}\n}\n' > "$CJ"; cp "$CJ" "$T/cj.before"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1); rm -f "$T/cj.at-start"
DISPATCH_CLAUDE="$T/claude-cj" DISPATCH_MAX_RUNS=5 qfire "$QP"
check "$(cmp -s "$CJ" "$T/cj.before" && echo same) $([ -f "$T/cj.at-start" ] && echo started)" "same started" \
  "a run whose needs name no chrome leaves the login's .claude.json alone"
qreset
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --needs chrome --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1); QLOG=$(qenv "$QP" DISPATCH_LOG); rm -f "$T/cj.at-start"
DISPATCH_CLAUDE="$T/claude-cj" DISPATCH_CHROME_SETTLE=0 DISPATCH_MAX_RUNS=5 qfire "$QP"
cjget() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("hasCompletedClaudeInChromeOnboarding"), d.get("numStartups"))' "$1" 2>/dev/null; }
check "$(cjget "$T/cj.at-start")" "True 7" "a needs-chrome run's login has the intro marked done when its claude starts, its other keys kept"
has "$QLOG" "== Claude in Chrome's intro: marked done in $CJ" "  the run's log says so"
qreset
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --needs chrome --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1); QLOG=$(qenv "$QP" DISPATCH_LOG)
DISPATCH_CLAUDE="$T/claude-cj" DISPATCH_CHROME_SETTLE=0 DISPATCH_MAX_RUNS=5 qfire "$QP"
has "$QLOG" "== Claude in Chrome's intro: done already in $CJ" "  a second run finds it done and writes nothing"
qreset
rm -f "$CJ" "$T/cj.at-start" "$T/cj.before"
rm -f "$(cfg_own wharf-runs/features)"
echo "  S5 (R8): a build whose claim moved between its mine and pre-spawn start CAS spawns no CLI"
mkdir -p "$T/sc"
cat > "$T/sc/sitecustomize.py" <<'PY'
# a stand-in: in the job's own `dispatch-queue started` call alone, a peer hand-back/claim moves the entry
# between `mine` and `started` (S5 R8's pre-spawn CAS race)
import sys
if len(sys.argv) > 2 and sys.argv[0].endswith("/dispatch-queue") and sys.argv[1] == "started" and sys.argv[2].startswith("fleet:"):
    import importlib.machinery
    q = importlib.machinery.SourceFileLoader("dq_moved", sys.argv[0]).load_module()
    s, k = q.split_qid(sys.argv[2])
    s.do([{"op": "set", "key": k, "fields": {"claimed_by": "buildbox", "running_on": "buildbox"}}], "test: claimed elsewhere", defer=False)
PY
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1); QLOG=$(qenv "$QP" DISPATCH_LOG)
BEFORE_RUNS=$(ls "$RUNS"/*.json 2>/dev/null | wc -l | tr -d ' ')
PYTHONPATH="$T/sc" DISPATCH_MAX_RUNS=5 qfire "$QP" > /dev/null 2>&1
AFTER_RUNS=$(ls "$RUNS"/*.json 2>/dev/null | wc -l | tr -d ' ')
has "$QLOG" "FAILED: the queue did not authorize fleet:repo--demo under the start lock (queue fleet:repo--demo: moved); not starting" \
  "S5 (R8): pre-spawn started CAS reads moved: refuses before spawning any CLI"
check "$AFTER_RUNS" "$BEFORE_RUNS" "  no run record written and no CLI spawned"
check "$(qget repo--demo claimed_by)" "buildbox" "  the entry stays the other host's claim"
cat > "$T/reclaim.py" <<'PY'
import importlib.machinery, json, sys, time
q = importlib.machinery.SourceFileLoader("dq_reclaim", sys.argv[1]).load_module()
st = {"lost_queue": "fleet:repo--demo", "started": int(time.time()), "ended": int(time.time())}
s, k = q.split_qid(st["lost_queue"])
# A new claim on this host within the same second must not inherit a lost run's record.
e = {"state": "claimed", "claimed_by": "laptop", "running_on": "laptop", "job": "reclaim",
     "claimed_at": st["started"]}
s.do([{"op": "set", "key": k, "fields": e}], "test: claimed here again", defer=False)
print(q.run_of(st["lost_queue"], e, [st]) is None)
PY
check "$(python3 "$T/reclaim.py" "$QB")" "True" "  the sweep cannot join a lost-queue run to a new claim on the same host"
check "$(python3 "$QB" mine fleet:repo--demo --label reclaim "${QC[@]}")" "mine" \
  "  mine grants the new claim permission despite the old run's timestamp"
rm_own "$T/sc"
qreset
echo "  a claimed finish (--start --queued) whose pre-spawn started CAS landed but read as down: handed back queued, no CLI spawned"
mkdir -p "$T/sc"
cat > "$T/sc/sitecustomize.py" <<'PY'
# a stand-in: the job's own `dispatch-queue started` call writes its word, as a push that landed, then reads as down
# (exit 4, unconfirmed), as an unreachable home's answer after the write would
import sys
if len(sys.argv) > 2 and sys.argv[0].endswith("/dispatch-queue") and sys.argv[1] == "started" and sys.argv[2].startswith("fleet:"):
    import importlib.machinery, os
    q = importlib.machinery.SourceFileLoader("dq_landed", sys.argv[0]).load_module()
    s, k = q.split_qid(sys.argv[2])
    sid = sys.argv[sys.argv.index("--session") + 1]
    s.do([{"op": "set", "key": k, "fields": {"state": "running", "session": sid, "started": q.now()}}], "test: landed", defer=False)
    print("queue %s: unconfirmed — start permission was not published" % sys.argv[2])
    sys.stdout.flush(); os._exit(4)
PY
WTF="$T/repo/.claude/worktrees/demo"
[ "$(git -C "$WTF" symbolic-ref --quiet --short HEAD 2>/dev/null)" = "$BR" ] || {
  [ ! -e "$WTF" ] || rm_own "$WTF"; git -C "$T/repo" worktree prune
  git -C "$T/repo" fetch -q origin "$BR" && git -C "$T/repo" worktree add -q -B "$BR" "$WTF" FETCH_HEAD; }
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$BR" --tip "$(git -C "$WTF" rev-parse HEAD)" \
  --finish '{"by": "sweep", "rule": "A", "from": "laptop"}' "${QC[@]}" > /dev/null
# claimed here as a finish-capable host's claim would (this suite's host has no autofinish schedule, so `claim` skips it)
JF=org.example.claude.dispatch.repo.finish-demo
python3 - "$QB" "$JF" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq_finclaim", sys.argv[1]).load_module()
s, k = q.split_qid("fleet:repo--demo")
s.do([{"op": "set", "key": k, "fields": {"state": "claimed", "claimed_by": "laptop", "running_on": "laptop", "job": sys.argv[2],
                                          "claimed_at": q.now()}}], "test: a finish claimed here", defer=False)
PY
check "$(qget repo--demo kind state claimed_by)" "finish claimed laptop" "  the finish entry is claimed here"
check "$(python3 "$QB" mine fleet:repo--demo --label "$JF" "${QC[@]}")" "mine" "  and mine grants its job"
rm -f "$T/fin-lost.log"; printf 'laptop:-finish-queue\n' > "$(cfg_own wharf-runs/features)"
BEFORE_FIN=$(ls "$RUNS"/*.json 2>/dev/null | wc -l | tr -d ' ')
PYTHONPATH="$T/sc" DISPATCH_MAX_RUNS=5 DISPATCH_LOG="$T/fin-lost.log" "$B/dispatch" --start "/finish $BR --unattended" "$WTF" "finish · demo" \
  --queued fleet:repo--demo --job "$JF" --headless > "$T/out" 2>&1
AFTER_FIN=$(ls "$RUNS"/*.json 2>/dev/null | wc -l | tr -d ' ')
check "$AFTER_FIN" "$BEFORE_FIN" "  its pre-spawn started CAS read as down: no CLI spawned, no record written"
check "$(qget repo--demo state outcome claimed_by)" "queued None None" \
  "  its job hands the claim back, queued again, no tombstone (claim_back, S5 R8)"
has "$T/fin-lost.log" "the queue did not authorize fleet:repo--demo under the start lock" "  saying so, in the cap's words"
has "$T/fin-lost.log" "is queued again, claimable at this Mac's next claim" "  …and that it is queued again"
rm -f "$(cfg_own wharf-runs/features)"; rm_own "$T/sc"
qreset
echo "  every start road moves a lost queue id aside, for both moved and gone claims"
sed -n '/^queue_claim_lost() {$/,/^}$/p; /^lose_queue_join() {$/,/^}$/p; /^queue_started() {$/,/^}$/p; /^claim_back() {/,/^}$/p' "$B/dispatch" > "$T/lost-start.sh"
cat >> "$T/lost-start.sh" <<'SH'
state=$1; Q=$2; fromq=$3; landq=$4; start=$5
probe=0; qlabel=job; sid=late-run; cpid=; qctx=()
q_done() { :; }
queue_on() { return 1; }
lock_back() { echo "handed back: $lock_why"; }
queue_started
printf 'claim_lost=%s\n' "${claim_lost:-0}"
SH
cat > "$T/lost-queue.py" <<'PY'
import os, sys
print("queue %s: %s" % (sys.argv[2], os.environ["LOST_WORD"]))
sys.exit(4 if os.environ["LOST_WORD"] == "unconfirmed" else 0)
PY
for road in headless rc vendor finish; do
  for word in moved gone unconfirmed; do
    python3 -c 'import json, sys; json.dump(dict(queue="fleet:repo--demo", mode=sys.argv[2]), open(sys.argv[1], "w"))' "$T/lost.json" "$road"
    fq=fleet:repo--demo; lq=; st=0
    [ "$road" != finish ] || { fq=; lq=fleet:repo--demo; st=1; }
    LOST_WORD="$word" bash "$T/lost-start.sh" "$T/lost.json" "$T/lost-queue.py" "$fq" "$lq" "$st" > "$T/lost.out" 2>&1
    has "$T/lost.out" "claim_lost=1" "  $road: a $word claim is flagged"
    check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("queue"), d.get("lost_queue"), d.get("mode"))' "$T/lost.json")" \
      "None fleet:repo--demo $road" "  $road: a $word claim no longer owns the queue id (its diagnostic id stays)"
    check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("ending"))' "$T/lost.json")" \
      "never started: its claim moved (S14)" "  $road: its end will say it never started, which helm cards no S1 (the landing review)"
    if [ "$word" = unconfirmed ]; then
      has "$T/lost.out" "handed back: the queue did not confirm the start of fleet:repo--demo" \
        "  $road: an unconfirmed word hands the claim back (claim_back, queue-claim-dead)"
      [ "$road" = finish ] || hasnt "$T/lost.out" "FAILED" "  $road: said as queued again, never FAILED (helm would start the step again)"
    else
      hasnt "$T/lost.out" "handed back" "  $road: a $word claim is not this job's to hand back"
    fi
  done
done
sed -n '/^queue_start_fence() {$/,/^}$/p; /^claim_back() {/,/^}$/p; /^queue_contended() {/,/^}$/p' "$B/dispatch" > "$T/start-fence.sh"
cat >> "$T/start-fence.sh" <<'SH'
Q=$1; fromq=fleet:repo--demo; landq=; qctx=()
q_done() { :; }
drop_lock() { echo dropped; }
set_fail_class() { echo "class: $1 $2"; }
lock_back() { echo "handed back: $lock_why (contended=${q_contended:-0})"; }
queue_start_fence
echo "CLI would start"
SH
cat > "$T/start-permission.py" <<'PY'
import sys
print("moved")
sys.exit(3)
PY
bash "$T/start-fence.sh" "$T/start-permission.py" > "$T/fence.out" 2>&1
check "$?" "1" "a delayed launcher rechecks permission under the start lock"
hasnt "$T/fence.out" "CLI would start" "  a lost claim starts no CLI after the lock was released"
hasnt "$T/fence.out" "handed back" "  a moved claim (mine's 3) is not this job's to hand back"
printf '%s\n' 'import sys' 'print("unreadable: start permission was not published: ! [rejected] (stale info) (asked twice)")' 'sys.exit(4)' \
  > "$T/start-unread.py"
bash "$T/start-fence.sh" "$T/start-unread.py" > "$T/fence.out" 2>&1
check "$?" "1" "an unanswered permission (mine's 4, after its own retry) starts nothing either"
hasnt "$T/fence.out" "CLI would start" "  no CLI"
has "$T/fence.out" "handed back: the queue did not authorize fleet:repo--demo under the start lock (unreadable: start permission was not published" \
  "  its claim is handed back, never left claimed with no run (claim_back, queue-claim-dead)"
hasnt "$T/fence.out" "FAILED" "  said as the hand-back says it, never FAILED"
has "$T/fence.out" "class: wait queue-unread" \
  "  as a wait that spends no budget, as take_lock's give-up is: the hand-back skips no host (the fix round's review)"
has "$T/fence.out" "(contended=0)" "  an unanswered home is no contention: its attempt stays spent"
# queue-fire-race (2026-12-15): every ask lost the lease to other hosts' writes (dispatch-queue's CONTENDED line)
printf '%s\n' 'import sys' 'print("contended: the queue ref'"'"'s lease was lost to other hosts'"'"' writes at every ask: ! [rejected] (stale info) (asked 6 times in 41 s)")' 'sys.exit(4)' \
  > "$T/start-contended.py"
bash "$T/start-fence.sh" "$T/start-contended.py" > "$T/fence.out" 2>&1
check "$?" "1" "a start fence that lost the lease at every ask starts nothing"
hasnt "$T/fence.out" "CLI would start" "  no CLI"
has "$T/fence.out" "class: wait queue-contended" "  handed back as contention, a wait (queue-fire-race)"
has "$T/fence.out" "(contended=1)" "  its hand-back says --contended, so the claim's attempt is given back"
# issue 487's residue: from the fence's `started` call to its outcome on record (qstarted, or q_done's qdone), every
# point a trapped signal can run finds qfencing or that record up. Bash runs a trap between commands, so a DEBUG trap
# under functrace stands in for a signal at each one; `gap` is a point where cleanup's s5 hand-back would read no flag.
sed -n '/^queue_start_fence() {$/,/^}$/p; /^claim_back() {/,/^}$/p; /^queue_contended() {/,/^}$/p' "$B/dispatch" > "$T/fence-gap.sh"
cat >> "$T/fence-gap.sh" <<'SH'
Q=$1; fromq=""; landq=fleet:repo--demo; qlabel=org.example.claude.finish.demo; qctx=(); qdone=0; armed=0
q_done() { qdone=1; }
drop_lock() { :; }
set_fail_class() { :; }
lock_back() { :; }
watch() {
  [ "$armed" = 1 ] || { [ "${qfencing:-0}" = 1 ] && armed=1; return 0; }
  [ "${qfencing:-0}" = 1 ] || [ "${qstarted:-0}" = 1 ] || [ "$qdone" = 1 ] || echo "gap: $1"
}
trap 'echo "armed=$armed"' EXIT   # a refusal exits inside the fence, so the last word is the trap's
set -T
trap 'watch "$BASH_COMMAND"' DEBUG
queue_start_fence
trap - DEBUG
echo "CLI would start"
SH
for word in "0 started" "4 unreadable" "3 moved"; do
  printf '%s\n' 'import sys' "print('${word#* }')" "sys.exit(${word%% *})" > "$T/fence-gap.py"
  bash "$T/fence-gap.sh" "$T/fence-gap.py" > "$T/fence-gap.out" 2>&1
  hasnt "$T/fence-gap.out" "gap:" "the start fence's ${word#* } word: no point between its call and its record finds no flag up (issue 487)"
  has "$T/fence-gap.out" "armed=1" "  and the watch saw the flag go up"
done
# round 2's review: queue_unsure (mine unanswered at fire time) is the same wait, and a queued finish traps signals
sed -n '/^queue_unsure() {/,/^}$/p; /^claim_back() {/,/^}$/p; /^queue_contended() {/,/^}$/p' "$B/dispatch" > "$T/unsure.sh"
cat >> "$T/unsure.sh" <<'SH'
fromq=fleet:repo--demo; self_host=laptop
set_fail_class() { echo "class: $1 $2"; }
queue_refused() { echo "refused: $1 ${2:-plain}"; return 0; }
lock_back() { echo "held back: $lock_why (contended=${q_contended:-0})"; return 0; }
queue_unsure 4 "$1"
SH
bash "$T/unsure.sh" "unreadable" > "$T/unsure.out" 2>&1
check "$?" "1" "queue_unsure: an unanswered fire-time mine exits, its claim handed back"
has "$T/unsure.out" "class: wait queue-unread" "  as a wait that spends no budget, as claim_back's (round 2's review)"
hasnt "$T/unsure.out" "held back" "  through queue_refused, as before (an unread home is no contention)"
bash "$T/unsure.sh" "contended: the queue ref's lease was lost to other hosts' writes at every ask: x (asked 6 times in 41 s)" \
  > "$T/unsure.out" 2>&1
check "$?" "1" "queue_unsure: a fire-time mine that lost the lease at every ask exits too (queue-fire-race)"
has "$T/unsure.out" "class: wait queue-contended" "  as contention, a wait"
has "$T/unsure.out" "held back: the queue did not authorize fleet:repo--demo at fire time on laptop (mine exit 4: contended:" \
  "  held for the next claim through claim_back, never the hour's skip a plain refusal costs"
has "$T/unsure.out" "(contended=1)" "  with its attempt given back (--contended)"
check "$(grep -c '^if \[ -n "\$fromq\$landq" \]; then' "$B/dispatch")" "1" \
  "  a queued finish (landq) traps its signals too, so cleanup's word says host signal (round 2's review)"
# the landing review's item 7 (2026-12-05): a queued finish whose start ended unclassed with no FAILED line (a crash)
# is handed back as `host crashed`; one that printed its FAILED line (an argument refusal) keeps the classless word
sed -n '/^landq_unclassed() {$/,/^}$/p' "$B/dispatch" > "$T/unclassed.sh"
cat >> "$T/unclassed.sh" <<'SH'
landq=$1; fromq=$2; qcls=$3; log=$4; qlog0=$5; qfailwhy=
set_fail_class() { echo "class: $1 $2"; }
landq_unclassed
echo "done"
SH
printf 'an older run\nFAILED: an older run of the day\n' > "$T/unclassed.log"
U0=$(wc -c < "$T/unclassed.log" | tr -d ' ')
printf 'dispatch: line 9: x: unbound variable\n' >> "$T/unclassed.log"
check "$(bash "$T/unclassed.sh" fleet:repo--demo "" "" "$T/unclassed.log" "$U0" | head -1)" "class: host crashed" \
  "a queued finish that ended unclassed with no FAILED line of its own is handed back as host crashed (the landing review's item 7)"
printf 'FAILED: --queued takes no --pin\n' >> "$T/unclassed.log"
check "$(bash "$T/unclassed.sh" fleet:repo--demo "" "" "$T/unclassed.log" "$U0" | head -1)" "done" \
  "  one that printed its FAILED line keeps the classless word, end_claim's tombstone"
check "$(bash "$T/unclassed.sh" fleet:repo--demo "" arm "$T/unclassed.log" "$U0" | head -1)" "done" "  a class already set stays"
check "$(bash "$T/unclassed.sh" "" fleet:repo--demo "" "$T/unclassed.log" "$U0" | head -1)" "done" "  a build's claim (fromq) is not this road's"
check "$(sed -n '/^cleanup() {$/,/^}$/p' "$B/dispatch" | grep -c '^    landq_unclassed$')" "1" "  cleanup asks it before its word"
# s5-finish-fence-signal (2026-12-05): a signal after a queued finish's start fence and before its CLI spawned hands the
# claim back held (lock_back), never `failed`, which would tombstone the finish at its tip though nothing ran
sed -n '/^cleanup() {$/,/^}$/p' "$B/dispatch" > "$T/fencesig.sh"
cat >> "$T/fencesig.sh" <<'SH'
landq=fleet:repo--demo; fromq=""; qlabel=org.example.claude.finish.demo; qsig=$1; qstarted=$2; qspawned=$3; cpid=$5; qfencing=$6; qdone=0; dry=0
self_host=laptop; log=$4; qlog0=0; qctx=(); Q=/dev/null; LC=true; DOM=gui/0; DISPATCH_LABEL=""
drop_lock() { :; }
rm_job() { :; }
landq_unclassed() { :; }
set_fail_class() { qcls=$1; qcode=$2; echo "class: $1 $2"; }
qfc_build() { qfc_args=(); }
lock_back() { echo "held back: $lock_why"; qdone=1; return 0; }
queue_claim() { :; }
python3() { echo "word: $2 $3"; }
cleanup
SH
: > "$T/fencesig.log"
bash "$T/fencesig.sh" 1 1 0 "$T/fencesig.log" "" > "$T/fencesig.out" 2>&1
has "$T/fencesig.log" "held back: a signal ended the start of fleet:repo--demo on laptop after its start fence, before its CLI started" \
  "a signal between a queued finish's fence and its CLI: handed back held (s5-finish-fence-signal)"
has "$T/fencesig.out" "class: wait signal" "  as a wait: a shutdown is no fault of the finish"
hasnt "$T/fencesig.log" "word: failed" "  never \`failed\`, which tombstones the finish at its tip"
: > "$T/fencesig.log"
bash "$T/fencesig.sh" 1 1 1 "$T/fencesig.log" 4242 > "$T/fencesig.out" 2>&1
hasnt "$T/fencesig.log" "held back" "  once its CLI started (a pid), the signal's word is the old one"
has "$T/fencesig.log" "word: failed fleet:repo--demo" "  its \`failed\` as before"
: > "$T/fencesig.log"
bash "$T/fencesig.sh" 1 1 1 "$T/fencesig.log" "" > "$T/fencesig.out" 2>&1
hasnt "$T/fencesig.log" "held back" "  spawned but its pid not read yet (the rc road's pid poll): never handed back, the run may be going"
has "$T/fencesig.log" "word: failed fleet:repo--demo" "  its \`failed\`, whose tombstone keeps a second claim off a running /finish"
: > "$T/fencesig.log"
bash "$T/fencesig.sh" 1 0 0 "$T/fencesig.log" "" 1 > "$T/fencesig.out" 2>&1
has "$T/fencesig.log" "held back: a signal ended the start" \
  "  a signal bash held until the fence's own \`started\` returned (qfencing, qstarted still 0): handed back held too"
hasnt "$T/fencesig.log" "word: failed" "  never \`failed\` there either (the finish landing review)"
: > "$T/fencesig.log"
bash "$T/fencesig.sh" 1 0 0 "$T/fencesig.log" "" > "$T/fencesig.out" 2>&1
hasnt "$T/fencesig.log" "held back" "  before any fence (neither flag): not this road's"
# the landing review (2026-12-05): a stopped run's end still records why no landing started
sed -n '/^note_launch() {/,/^}$/p; /^queue_ended() {/,/^}$/p' "$B/dispatch" > "$T/stopped.sh"
cat >> "$T/stopped.sh" <<'SH'
state=$1; start=0; probe=0; sid=s-stop; fromq=fleet:repo--demo; repo=/r; branch=b; qctx=(); Q=/dev/null
requeued_end() { return 1; }
lease_lost_end() { return 1; }
_stale_salvage() { :; }
_classify_build_end() { printf 'stopped\x1f\x1f\x1f0\x1f%s\n' "$STOP_WHY"; }
python3() { if [ "$1" = /dev/null ]; then echo "word: ${*:2}"; else command python3 "$@"; fi; }
queue_ended 0
echo "judged=$ho_judged"
SH
for why in "ended by dispatch --end" "ended for its landing"; do
  echo '{}' > "$T/stopped.json"
  STOP_WHY="$why" bash "$T/stopped.sh" "$T/stopped.json" > "$T/stopped.out" 2>&1
  has "$T/stopped.out" "judged=1" "  stopped ($why): no landing starts"
  case "$why" in
    *landing) want="started: its landing ended this warm run";;
    *) want="no launch — ended by dispatch --end; to land: run /finish on this branch";;
  esac
  check "$(command python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("launch"))' "$T/stopped.json")" "$want" \
    "  stopped ($why): its record says why (the landing review)"
done
# queue-robust (2026-12-15): a hand-over's build that ended on a usage limit or an API error is a wait, never its
# landing's refusal: no declined note (helm read it as S6 "its launch never started"), the failed settle queues it again
sed -n '/^note_launch() {/,/^}$/p; /^queue_ended() {/,/^}$/p' "$B/dispatch" > "$T/limit-end.sh"
cat >> "$T/limit-end.sh" <<'SH'
state=$1; start=0; probe=0; sid=s-lim; fromq=fleet:repo--demo; repo=/r; branch=b; qctx=(); Q=/dev/null
mode=default; yolo=0; handed=1
requeued_end() { return 1; }
lease_lost_end() { return 1; }
_stale_salvage() { :; }
_classify_build_end() { printf 'failed\x1farm\x1f%s\x1f0\x1f%s\n' "$END_CODE" "$END_WHY"; }
declined() { echo "declined: $1"; ho_declined=1; }
python3() { if [ "$1" = /dev/null ]; then echo "word: ${*:2}"; else command python3 "$@"; fi; }
queue_ended 0
echo "judged=$ho_judged"
SH
for code in usage-limit api-error; do
  echo '{}' > "$T/limit-end.json"
  END_CODE=$code END_WHY="idle 0 min, its last turn hit a usage limit" bash "$T/limit-end.sh" "$T/limit-end.json" > "$T/limit-end.out" 2>&1
  hasnt "$T/limit-end.out" "declined:" "  a handed build's $code end: no hand-over decline"
  has "$T/limit-end.out" "--outcome failed --cls arm --code $code" "  its failed settle goes to the queue, which queues it again"
  has "$T/limit-end.out" "judged=1" "  no landing judged after it"
  case "$(command python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("launch"))' "$T/limit-end.json")" in
    "no launch — it ended idle on an API error, half done: idle 0 min, its last turn hit a usage limit; to land: nothing by hand"*)
      echo "  ok   its record says a wait, in the words helm's stalls leave to the limit's rule";;
    *) fail "limit end note: $(cat "$T/limit-end.json")";;
  esac
done
# the landing review (2026-12-15): an API error that is no login's window (a per-model limit) never says a login fixes it
echo '{}' > "$T/limit-end.json"
END_CODE=api-error END_WHY="idle 0 min, its last turn ended on an API error" bash "$T/limit-end.sh" "$T/limit-end.json" > "$T/limit-end.out" 2>&1
lim_note=$(command python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("launch"))' "$T/limit-end.json")
case "$lim_note" in
  *"login with room"*) fail "an API error's note promises a login with room: $lim_note";;
  "no launch — it ended idle on an API error, half done: idle 0 min, its last turn ended on an API error; to land: the queue runs it again; a limit no login's window covers is the owner's"*)
    echo "  ok   an API error's note says the queue runs it again and a limit no login covers is the owner's";;
  *) fail "API error note: $lim_note";;
esac
# round 2's review (2026-12-05): a spec road answered only `settled: stale` (an earlier landing's tombstone, a done job:
# another entry of the branch) defers to yolo_launch outside a queue job, as main did; inside one it is declined
sed -n '/^note_launch() {/,/^}$/p; /^queue_ended() {/,/^}$/p' "$B/dispatch" > "$T/stale.sh"
cat >> "$T/stale.sh" <<'SH'
state=$1; start=0; probe=0; sid=s-stale; fromq=; repo=/r; branch=b; qctx=(); Q=/dev/null; mode=yolo; yolo=1; handed=0
requeued_end() { return 1; }
lease_lost_end() { return 1; }
_stale_salvage() { :; }
queue_on() { return 0; }
_classify_build_end() { printf 'clean\x1f\x1f\x1f0\x1f\n'; }
yolo_judge() { [ -z "${2:-}" ] || printf '{"tip": "%s"}' "$(printf 'a%.0s' $(seq 40))" > "$2"; ho_judged=1; return 0; }
_head_origin_tip() { printf '%s 1\n' "$(printf 'a%.0s' $(seq 40))"; }
declined() { echo "declined: $1"; ho_declined=1; }
python3() { if [ "$1" = /dev/null ]; then printf 'settled: stale\n'; else command python3 "$@"; fi; }
ho_spec_defer=0
queue_ended 0
echo "judged=$ho_judged defer=$ho_spec_defer"
SH
echo '{}' > "$T/stale.json"
env -u DISPATCH_QUEUE_JOB bash "$T/stale.sh" "$T/stale.json" > "$T/stale.out" 2>&1
has "$T/stale.out" "judged=0 defer=1" "a stale-only spec settle outside a queue job defers to yolo_launch, as main did (round 2's review)"
hasnt "$T/stale.out" "declined:" "  and declines nothing"
echo '{}' > "$T/stale.json"
DISPATCH_QUEUE_JOB="fleet:repo--demo job" bash "$T/stale.sh" "$T/stale.json" > "$T/stale.out" 2>&1
has "$T/stale.out" "declined: its build settle did not confirm a landing" "  inside a queue job the settle is the one road: declined, never a second landing"
# no-commit-lands (2026-12-21): the vendor road's held end asks run-vendor --handover-spec (a no-commit hold on a built
# branch); its spec settles the build into its landing, and a refusal sends no word of its own, so the record parks as
# before. run-vendor and the queue are stand-ins that log their arguments (`rv:` and `word:`)
sed -n '/^note_launch() {/,/^}$/p; /^queue_ended() {/,/^}$/p' "$B/dispatch" > "$T/ncland.sh"
cat >> "$T/ncland.sh" <<'SH'
state=$1; start=0; probe=0; sid=s-nc; fromq=fleet:repo--demo; repo=/r; branch=b; qctx=(); Q=/dev/null
here=$NC_HERE; wt=/nonexistent-wt; vendor_cli=codex; core=
requeued_end() { return 1; }
lease_lost_end() { return 1; }
_stale_salvage() { :; }
python3() {
  if [ "$1" = /dev/null ]; then echo "word: ${*:2}"; [ -z "${NC_SETTLE:-}" ] || echo "$NC_SETTLE"
  elif [ "$1" = "$here/bin/run-vendor" ]; then
    echo "rv: ${*:2}"
    case " $* " in *" --handover-spec "*) [ "${NC_SPEC_RC:-0}" = 0 ] || return "$NC_SPEC_RC"; echo '{}' > "${@: -1}";; esac
  else command python3 "$@"; fi
}
queue_ended vendor
SH
nc_run() {   # outcome spec-rc [settle line]
  printf '{"outcome": "%s"}\n' "$1" > "$T/ncland.json"
  NC_HERE="$T/nchere" NC_SPEC_RC=$2 NC_SETTLE="${3:-}" bash "$T/ncland.sh" "$T/ncland.json" > "$T/ncland.out" 2>&1
}
nc_run held 0 "settled: finish-queued"
check "$(grep -c '^word: ended ' "$T/ncland.out")" 1 "a held vendor end whose hand-over spec is proved sends one end word (no-commit-lands)"
has "$T/ncland.out" "--outcome built --tip-on-origin --finish-spec $T/ncland.json.spec.json" "  its build settles into its landing through the spec"
has "$T/ncland.out" "rv: /nonexistent-wt --cli codex --record $T/ncland.json --handover-spec $T/ncland.json.spec.json" \
  "  the spec is run-vendor's --handover-spec, which judges the record"
has "$T/ncland.out" "--launch-note queued: settled finish with its build end" "  the record says its landing was queued"
check "$([ -e "$T/ncland.json.spec.json" ] && echo left || echo gone)" gone "  and the spec file is removed after the settle"
nc_run held 3
check "$(grep -c '^word: ended ' "$T/ncland.out")" 1 "a held vendor end whose hand-over is declined still sends its one end word"
check "$(grep '^word: ended ' "$T/ncland.out")" "word: ended --repo /r --branch b --session s-nc --vendor-record $T/ncland.json" \
  "  with no word of its own, so the record parks as before (no-commit-lands)"
hasnt "$T/ncland.out" "--launch-note" "  and no launch note from the dispatch side (the spec wrote its decline)"
nc_run clean 0 "settled: finish-queued"
check "$(grep -c '^word: ended ' "$T/ncland.out")" 1 "a clean vendor end is unchanged: one end word"
has "$T/ncland.out" "--outcome built --tip-on-origin --finish-spec $T/ncland.json.spec.json" "  settling built through its spec, as before"
check "$(sed -n '/^run_vendor() {$/,/^}$/p' "$B/dispatch" | grep -oE '^  queue_started$|^  if \[ "\$\{claim_lost:-0\}" = 1 \]; then$|^  python3 "\$here/bin/run-vendor"' | head -3 | tr -d ' ' | tr '\n' ' ')" \
  'queue_started if["${claim_lost:-0}"=1];then python3"$here/bin/run-vendor" ' \
  "  the vendor road, which has no claude pid to end: a lost claim exits before run-vendor starts"
# claim-start-room's review, round 1: a claim that gave up on the start lock leaves claim-owed, and the start that held
# the lock claims once after its record (owed_claim), or the slot it found sat idle until a sweep
sed -n '/^owed_claim() {$/,/^}$/p' "$B/dispatch" > "$T/owed.sh"
cat >> "$T/owed.sh" <<'SH'
cache=$1; Q=$2; probe=$3; dry=0; qctx=(--host h1)
queue_on() { return 0; }
owed_claim
SH
printf 'import sys\nopen(%s, "a").write(" ".join(sys.argv[1:]) + "\\n")\n' "'$T/owed-calls'" > "$T/owed-q"   # owed_claim runs python3 "$Q"
mkdir -p "$T/owed-cache"; : > "$T/owed-calls"; : > "$T/owed-cache/claim-owed"
bash "$T/owed.sh" "$T/owed-cache" "$T/owed-q" 0 > "$T/owed.out" 2>&1
check "$(cat "$T/owed-calls")" "claim --no-live-pick --host h1" "owed_claim: a claim that gave up on the start lock is owed one claim, made by the start after it"
check "$([ -e "$T/owed-cache/claim-owed" ] && echo kept || echo gone)" "gone" "  …and the marker is taken, so one start claims for it"
bash "$T/owed.sh" "$T/owed-cache" "$T/owed-q" 0 > /dev/null 2>&1
check "$(wc -l < "$T/owed-calls" | tr -d ' ')" "1" "  no marker: the next start claims nothing"
: > "$T/owed-cache/claim-owed"; bash "$T/owed.sh" "$T/owed-cache" "$T/owed-q" 1 > /dev/null 2>&1
check "$(wc -l < "$T/owed-calls" | tr -d ' '):$([ -e "$T/owed-cache/claim-owed" ] && echo kept)" "1:kept" "  a probe owes nothing and leaves the marker"
for road in run_headless run_rc run_vendor; do
  owed_pat="/^$road() {/,/^}\$/p"   # a variable: bash 3.2 brace-expands {a,b} in "$(…)" (traps-portable)
  owed_seq=$(sed -n "$owed_pat" "$B/dispatch" | grep -oE '^  (queue_started|owed_claim)$' | tr -d ' ' | tr '\n' ' ')
  check "$owed_seq" "queue_started owed_claim " \
    "  $road claims the owed slot right after its record's queue_started"
done

echo "  the compare-and-swap: two writers from one fetched base, one wins"
cat > "$T/cas.py" <<'PY'
import importlib.machinery, os, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
a, b = q.Fleet(sys.argv[2]), q.Fleet(sys.argv[2])
b.clone = a.clone.parent / "clone-b.git"
base_a, base_b = a.fetch(), b.fetch()
ea, eb = a.read(base_a), b.read(base_b)
ea["x"] = {"state": "queued", "by": "a"}
eb["x"] = {"state": "queued", "by": "b"}
print(a.push(a.write(ea, "a"), base_a)[0], b.push(b.write(eb, "b"), base_b)[0])
PY
check "$(python3 "$T/cas.py" "$QB" "$T/queue.git")" "ok lost" "  the second push from the same base is refused (--force-with-lease), never a silent overwrite"
qreset

echo "  two drains on one slot"
for b in q1 q2; do DISPATCH_QUEUE_NOW=$(( $(date +%s) - ${#b} )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-$b "${QC[@]}" >/dev/null; done
fi
QC1=(--cap 1 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
if part_on 1; then
python3 "$QB" sweep "${QC1[@]}" > "$T/s1" 2>&1 & python3 "$QB" claim "${QC1[@]}" > "$T/s2" 2>&1 & wait
check "$(qplists "$HA" | wc -l | tr -d ' ')" "1" "the sweep and a claim at once on one free slot: one start (the reservation)"
check "$(qget repo--q1 state) $(qget repo--q2 state)" "claimed queued" "  the first in line claimed, the other left queued"
qreset

echo "  two hosts, one entry"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-q3 "${QC[@]}" >/dev/null
(HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" > "$T/c-b" 2>&1) & python3 "$QB" claim "${QC[@]}" > "$T/c-a" 2>&1 & wait
check "$(( $(qplists "$HA" | wc -l) + $(qplists "$HB" | wc -l) ))" "1" "two hosts claim one entry at once: one start in all"
check "$(qget repo--q3 claimed_by)" "$(grep -q claimed "$T/c-b" && echo buildbox || echo laptop)" "  the ref names the host that started it"
qreset

echo "  one branch, one host; a live run's --next (pinned before S12; that pin still honoured)"
python3 "$QB" enqueue --repo "$T/repo" --branch $BR "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" >/dev/null
env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "2" "a run of a branch claimed on another host is refused here"
has "$T/out" "claimed on buildbox" "  naming where it runs"
HOME="$HB" python3 "$QB" started fleet:repo--demo --session sess-q --host buildbox "${QC[@]}" >/dev/null
check "$(qget repo--demo state session)" "running sess-q" "the job's record exists: running, with its session"
HOME="$HB" python3 "$QB" enqueue --repo "$T/repo" --branch $BR --host buildbox --pin buildbox --by sess-q "${QC[@]}" > "$T/out"
has "$T/out" '"result": "replaced"' "a live run's --next (its session, its host) replaces that run's entry…"
check "$(qget repo--demo state host running_on)" "queued buildbox buildbox" "  …queued, pinned to the run's host, the branch live there"
python3 "$QB" claim "${QC[@]}" >/dev/null; check "$(qget repo--demo state)" "queued" "  another host never claims it"
python3 "$QB" list --all > "$T/out"; has "$T/out" "not here: pinned to buildbox" "  --queue says why not here"
HOME="$HB" python3 "$QB" ended --repo "$T/repo" --branch $BR --session sess-q --host buildbox "${QC[@]}" >/dev/null
check "$(qget repo--demo state host running_on)" "queued buildbox None" "the run it follows ends: the pinned --next survives, its branch free"
qreset
# S12's put-time judge (dispatch-queue held_here) pins a put preferring this host when the branch's worktree here holds
# what origin lacks; the cases before left the demo and step worktrees with commits a stub run made, never sent. These
# cases are about the queue's roads, not that judge (test_queue's): the branches' work is pushed to origin, as a run's
# end leaves it, and their worktrees clean. The judge reads origin itself since model-pin-why (a cached tracking ref
# proves only what origin once held), so moving that ref alone left a whole-file run's earlier unsent commits held here
# and these cases pinned; CI's four parts skip the cases that leave them, so only an unsplit run showed it
fi
s12clean() {
  local b w
  for b in $BR ${NB:-}; do
    git --git-dir="$T/repo/.git" send-pack --force "$T/origin.git" "refs/heads/$b:refs/heads/$b" >/dev/null 2>&1
    git -C "$T/repo" update-ref "refs/remotes/origin/$b" "refs/heads/$b" 2>/dev/null
    w=$(git -C "$T/repo" worktree list --porcelain | awk -v x="branch refs/heads/$b" '/^worktree /{w=substr($0,10)} $0==x{print w}')
    [ -n "$w" ] && git -C "$w" checkout -q -- . 2>/dev/null
    [ -n "$w" ] && rm -f "$(git -C "$w" rev-parse --absolute-git-dir)/claude/pending-answers.jsonl"
  done
  return 0
}
if part_on 1; then
echo "  S12: a live run's --next unpinned — running_on holds it on the run's host while the run lives; the run's end frees it"
s12clean
python3 "$QB" enqueue --repo "$T/repo" --branch $BR "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" started fleet:repo--demo --session sess-q --host buildbox "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" enqueue --repo "$T/repo" --branch $BR --host buildbox --prefer buildbox --by sess-q "${QC[@]}" > "$T/out"
has "$T/out" '"result": "replaced"' "a live run's --next preferring its host replaces that run's entry…"
check "$(qget repo--demo state host prefer running_on)" "queued  buildbox buildbox" "  …unpinned, preferring the run's host, the branch live there"
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 7200 )) python3 "$QB" claim "${QC[@]}" >/dev/null
check "$(qget repo--demo state)" "queued" "  another host never claims it while that run lives, the grace long past (after() keeps its order)"
HOME="$HB" python3 "$QB" ended --repo "$T/repo" --branch $BR --session sess-q --host buildbox "${QC[@]}" >/dev/null
check "$(qget repo--demo state host running_on)" "queued  None" "the run it follows ends: the --next survives, its branch free"
python3 "$QB" claim "${QC[@]}" >/dev/null
check "$(qget repo--demo state)" "queued" "  within the grace, still the run's host's"
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 7200 )) python3 "$QB" claim "${QC[@]}" >/dev/null
check "$(qget repo--demo state claimed_by)" "claimed laptop" "  past it, another host with room claims it: no pin outlives the run"
qreset
fi
NB=claude/laptop/2026-10-04-step
# a fresh brief for the queue-on --next cases
if part_on 1; then
rm -f "$W/scratch"; echo "# step 3 brief" > "$W/docs/handoff/2026-10-04-step.md"
git -C "$W" add docs; git -C "$W" commit -qm "step 3 brief"; own sess-A
# as a host that is no laptop: on the laptop the --next prefers the dispatch host (shared-queue S3, the case below at its --account)
REGATTA_LAPTOP=travelbook FIRE=" " CLAUDE_UNATTENDED=dispatch nx > "$T/out" 2>&1; check "$?" "0" "an unattended run's --next, the queue on: enqueued, claimed here, confirmed from its log"
has "$T/out" "started: claude is running $NB" "  said as before"
check "$(qget repo--step state host prefer by)" "claimed  laptop sess-A" "  its entry unpinned, preferring this host, by the run's session (S12: no pin)"
qreset; own sess-A
FIRE=" " DISPATCH_MAX_RUNS=0 nx > "$T/out" 2>&1; check "$?" "0" "--next on a full host, the queue on: exit 0 (S3; S1 kept exit 2)…"
has "$T/out" "queued as fleet:repo--step (normal)" "  …queued, not refused"
has "$T/out" "SESSION IS WAITING FOR SOMETHING — queued $NB (normal); the next step waits for a run to end; the skipper finishes it" \
  "  the one closing line: the pending kind, the cap's waiting words in it (CAP_RE, ASK_EXEMPT_RE)"
check "$(qget repo--step state)" "queued" "  the entry waits in the ref"
qreset; own sess-A
# a paused host (a run cap of 0): typed work still reaches the fleet, unpinned; a hard pin here waits
echo "laptop:0" > "$(cfg_own wharf-runs/run-cap)"
FIRE=" " nx > "$T/out" 2>&1; check "$?" "0" "--next on a host whose wharf-runs/run-cap is 0: queued, exit 0"
has "$T/out" "no room on this Mac now (the run cap (0 of 0 busy on laptop; wharf-runs/run-cap is 0 for laptop: starts are paused here))" "  …the line names the key that paused it"
has "$T/out" "the next step waits for a run to end" "  …in the cap's waiting words"
check "$(qget repo--step state host)" "queued " "  the entry waits unpinned, for any host"
rm -f "$(cfg_own wharf-runs/run-cap)"
qreset; own sess-A
# S8: the full host kicks its peer as it enqueues (the kick in this process, its ssh the suite's stand-in)
echo "buildbox:ssh" > "$(cfg_own wharf-runs/kick-roads)"; : > "$T/ssh.calls"
FIRE=" " DISPATCH_MAX_RUNS=0 DISPATCH_KICK_SYNC=1 nx > "$T/out" 2>&1; check "$?" "0" "S8: --next on a full host with a kick road: queued, exit 0…"
has "$T/ssh.calls" '--claim --full laptop --from laptop' "  …and the peer kicked over its ssh alias, host names only"
check "$(grep -c 'step\|claude/' "$T/ssh.calls")" "0" "  no branch or topic crosses the wire"
check "$(qget repo--step state)" "queued" "  the entry still waits: the peer's sweep claims it"
rm -f "$(cfg_own wharf-runs/kick-roads)"
qreset

fi
# ---- part 4:   --next inherits no login (chain-login-draw, the owner 2026-12-14)
if part_on 4; then
echo "  --next inherits no login (chain-login-draw, the owner 2026-12-14)"
# a session on a secondary login (account which: acct-c), the queue on, a full host so the entry stays to be read
own sess-A; : > "$T/acct.calls"
FIRE=" " DISPATCH_MAX_RUNS=0 STUB_WHICH=acct-c STUB_ALL=free DISPATCH_ACCOUNT="$T/acct" nx > "$T/out" 2>&1
check "$?:$(qget repo--step state host)" "0:queued " "an attended --next on a secondary login: queued for the fleet, no pin…"
check "$(qget repo--step account):$(qget repo--step account_why):$(qget repo--step args | grep -cE -- '--account|--login-prefer|--account-why')" "::0" \
  "  …and no inherited login, preference or reason in the queued entry"
check "$(grep -c 'account which\|limits --all' "$T/acct.calls")" "0" "  never queries account which or limits --all"
qreset; own sess-A
: > "$T/acct.calls"
FIRE=" " DISPATCH_MAX_RUNS=0 STUB_WHICH=acct-c DISPATCH_ACCOUNT="$T/acct" nx --account-why "test: exercise the named login" --account acct-a > "$T/out" 2>&1
check "$?:$(qget repo--step state host)" "0:queued " "a typed --account LABEL keeps its preference with no host pin"
check "$(qget repo--step account_why)" 'test: exercise the named login' 'the named login reason is stored on the entry'
check "$(qget repo--step args | grep -c -- "'--account', 'acct-a'"):$(qget repo--step args | grep -c -- "'--login-prefer'"):$(qget repo--step args | grep -c -- 'acct-c')" "1:1:0" \
  "  the typed label rides as a preference, never the session's own"
check "$(grep -c 'limits --all' "$T/acct.calls")" "0" "  …no primary-row check changes the named login"
qreset; own sess-A
: > "$T/acct.calls"
FIRE=" " DISPATCH_MAX_RUNS=0 STUB_WHICH=acct-c STUB_ALL=free DISPATCH_ACCOUNT="$T/acct" nx --on here > "$T/out" 2>&1
check "$?:$(qget repo--step state host prefer):$(qget repo--step args | grep -c -- '--account')" "0:queued  laptop:0" \
  "an attended --next with --on here: a host preference and no inherited login"
qreset; own sess-A
FIRE=" " DISPATCH_MAX_RUNS=0 STUB_WHICH=acct-c DISPATCH_PIN=bound DISPATCH_ACCOUNT="$T/acct" nx > "$T/out" 2>&1
check "$?:$(qget repo--step state host):$(qget repo--step args | grep -c -- '--account')" "0:queued :0" \
  "a bound run's --next inherits no bound and pins no host"
qreset; own sess-A
: > "$T/acct.calls"
FIRE=" " CLAUDE_UNATTENDED=dispatch DISPATCH_MAX_RUNS=0 STUB_WHICH=acct-c STUB_ALL=free DISPATCH_ACCOUNT="$T/acct" nx > "$T/out" 2>&1
check "$?:$(qget repo--step state host prefer)" "0:queued  buildbox" "an unattended run's --next on the laptop prefers the dispatch host, never pinning it (shared-queue S3, R14)…"
check "$(qget repo--step args | grep -cE -- '--account|--login-prefer|--account-why'):$(grep -c 'account which\|limits --all' "$T/acct.calls")" "0:0" \
  "  …and carries no inherited login"
qreset; own sess-A
# a legacy fired job carrying chain/legacy --account-why strips it on fire: re-puts with no login and walks freely
leg_lbl="org.example.claude.dispatch.repo.demo.$(dateat "$(( $(date +%s) - 3600 ))" +%Y%m%d%H%M)"
for lwhy in "chain: preserve the inherited login" "legacy typed login: queued before model-pin-why"; do
  qreset
  DISPATCH_MAX_RUNS=0 DISPATCH_LABEL="$leg_lbl" STUB_ACCT=f DISPATCH_ACCOUNT="$T/acct" DISPATCH_LOG="$T/legfire.log" \
    "$B/dispatch" $BR --repo "$T/repo" --headless --account acct-c --login-prefer --account-why "$lwhy" > /dev/null 2>&1
  check "$(qget repo--demo account):$(qget repo--demo account_why):$(qget repo--demo args | grep -cE -- '--account|--login-prefer|--account-why')" "::0" \
    "a fired legacy job ($lwhy) strips its inherited login and re-puts with no login"
  : > "$T/acct.calls"
  DISPATCH_LABEL="$leg_lbl" STUB_ACCT=f DISPATCH_ACCOUNT="$T/acct" \
    "$B/dispatch" $BR --repo "$T/repo" --dry-run --account acct-c --login-prefer --account-why "$lwhy" > /dev/null 2>&1
  check "$(grep -c -- '--prefer' "$T/acct.calls"):$(grep -c 'account pick ' "$T/acct.calls")" "0:1" \
    "  …and its fire-time pick walks with no --prefer"
done
qreset; own sess-A
# a plain dispatch never inherits the login (header, --account: only --next's two `account which` lines do; read on
# main, 2026-10-31: it was unpinned there already, so this case guards it, it fixes nothing)
: > "$T/acct.calls"
CLAUDE_CODE_SESSION_ID=sess-P STUB_WHICH=acct-c DISPATCH_ACCOUNT="$T/acct" env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 \
  "$B/dispatch" $BR --repo "$T/repo" --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo state host):$(qget repo--demo args | grep -c -- '--account')" "0:queued :0" \
  "a plain attended dispatch from a secondary login: queued for the fleet, no pin, no label…"
check "$(grep -c 'account which' "$T/acct.calls")" "0" "  …its login never asked (account which)"
qreset

echo "  a claim whose running write fails, past the lease: never re-claimed"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-lease "${QC[@]}" >/dev/null
OLD=$(( $(date +%s) - 1500 ))
HOME="$HB" DISPATCH_QUEUE_NOW=$OLD python3 "$QB" claim --host buildbox "${QC[@]}" >/dev/null
sleep 300 & LP=$!
mkdir -p "$HB/Library/Logs/claude-weekly/run-seed-runs"
printf '{"repo": "%s", "topic": "lease", "branch": "claude/laptop/2026-10-26-lease", "session": "sess-l", "pid": %s, "started": %s, "queue": "fleet:repo--lease"}' \
  "$T/repo" "$LP" $((OLD + 5)) > "$HB/Library/Logs/claude-weekly/run-seed-runs/lease.json"
echo "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
HOME="$HB" python3 "$QB" started fleet:repo--lease --session sess-l --host buildbox "${QC[@]}" > "$T/out"
check "$?" "4" "the claimer's running write cannot reach the home: exit 4, never deferred (S14: a start publishes its permission)"
has "$T/out" "unconfirmed" "  …said unconfirmed"
check "$(grep -c '(outbox)' "$T/out")" "0" "  …nothing waits in its outbox"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
check "$(qget repo--lease state claimed_by)" "claimed buildbox" "  the ref says claimed, 25 min ago"
python3 "$QB" sweep "${QC[@]}" > "$T/out" 2>&1
check "$(qget repo--lease state claimed_by)" "claimed buildbox" "  another host's sweep past the 15-min lease never re-claims a legacy non-ledger claim…"
check "$(grep -c 'card queue-silent:' "$T/out")" "0" "  …S5: no per-claim queue-silent card at 25 min (one queue-host-silent issue at RETIRE_FLOOR)"
HOME="$HB" python3 "$QB" sweep --host buildbox "${QC[@]}" >/dev/null 2>&1
check "$(qget repo--lease state session)" "running sess-l" "  the claimer's own sweep reads its live run record: running"
kill "$LP" 2>/dev/null; wait "$LP" 2>/dev/null
HOME="$HB" python3 "$QB" sweep --host buildbox "${QC[@]}" > "$T/out" 2>&1
check "$(qget repo--lease state)" "running" "  its process just disappeared: allow the launcher to settle"
HOME="$HB" DISPATCH_QUEUE_NOW=$(( $(date +%s) + 600 )) python3 "$QB" sweep --host "$(qget repo--lease running_on)" "${QC[@]}" > "$T/out" 2>&1
check "$(qtree)" "" "  its run gone with no end recorded: the claimer's sweep takes the entry off, never requeues it…"
has "$T/out" "card queue-gone: fleet:repo--lease" "  …with a card (a requeue would start the step again over its work)"
qreset

echo "  the readers' rule: an unreadable queue is an entry"
echo "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$QB" has --repo "$T/repo" --branch $BR > /dev/null; check "$?" "4" "the home unreachable: exit 4, which a reader counts as has-an-entry"
echo "$BR" | python3 "$QB" has --repo "$T/repo" --each > "$T/each" 2>/dev/null
check "$(python3 -c 'import json,sys; print(json.loads(open(sys.argv[1]).readline())["rc"])' "$T/each")" "4" "  has --each: 4 for the branch as well"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$QB" has --repo "$T/repo" --branch $BR > /dev/null; check "$?" "0" "  a read that saw none: 0"
blob=$(echo "{not json" | "${QGIT[@]}" hash-object -w --stdin)
sub=$(printf '100644 blob %s\tx.json\n' "$blob" | "${QGIT[@]}" mktree)
root=$(printf '040000 tree %s\tqueue\n' "$sub" | "${QGIT[@]}" mktree)
"${QGIT[@]}" update-ref refs/regatta/queue "$("${QGIT[@]}" commit-tree "$root" -m torn)"
python3 "$QB" has --repo "$T/repo" --branch $BR > /dev/null; check "$?" "4" "  a torn entry in the ref: 4 as well, never none"
check "$(python3 "$QB" list --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["unreadable"])')" "True" "  --queue --json says unreadable"
qreset

echo "  confidential scopes: node-local, never the fleet ref"
printf '{"repos": {}, "scopes": {"vault": {"confidential": true, "repos": ["%s"]}}}' "$(cd "$T/repo" && pwd -P)" > "$T/reg-conf.json"
CLAUDE_REPOS_JSON="$T/reg-conf.json" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-conf "${QC[@]}" > "$T/out"
has "$T/out" '"store": "local=vault"' "a confidential scope's branch queues in its node-local queue…"
check "$(qtree)" "" "  …never on the fleet ref"
check "$(ls "$HA/Library/Caches/run-seed/queue-local/vault")" "repo--conf.json" "  its entry a file in queue-local/<scope>/"
git init -q "$T/vaultrepo"
printf '{"repos": {}, "scopes": {"vault": {"confidential": true, "repos": ["%s"]}}}' "$(cd "$T/vaultrepo" && pwd -P)" > "$T/reg-cwd.json"
CLAUDE_REPOS_JSON="$T/reg-cwd.json" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-conf2 --cwd "$T/vaultrepo" "${QC[@]}" > "$T/out"
has "$T/out" '"store": "local=vault"' "  so does an open repo's branch sent from a confidential scope's checkout (the caller's cwd)"
has "$T/out" '"confined": true' "  confined: from inside a node to an open repo is a spawn (S6), its review judged again at claim"
echo '{"repos": ' > "$T/reg-torn.json"
CLAUDE_REPOS_JSON="$T/reg-torn.json" env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "2" "a torn registry refuses the enqueue (torn reads as no scopes: the fence trap)"
has "$T/out" "registry (repos.json) is unreadable" "  saying why"
check "$(qtree)" "" "  nothing on the fleet ref"
git -C "$T/repo" checkout -q -b claude/laptop/2026-10-26-spawn main
mkdir -p docs/handoff; echo "# brief" > docs/handoff/2026-10-26-spawn.md; echo "deadbeef" > docs/handoff/2026-10-26-spawn.review
git add docs; git commit -qm "a reviewed spawn"; git checkout -q main
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-spawn "${QC[@]}" > "$T/out"
has "$T/out" '"store": "local=_spawn"' "an unreviewed-at-claim seed (a .review: a spawn out of a node) waits node-local…"
has "$T/out" '"confined": true' "  …confined; the claim judges its review again (claim_refusal: test_queue.sh's S6 cases)"
check "$(qtree)" "" "  never the fleet ref"
qreset

echo "  a one-shot enters the queue at its fire time (S3), aged from WHEN; a fire-time refusal goes back into it (G1)"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); PL=$(basename "$P" .plist)
DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$HA/qcap.log" DISPATCH_LABEL=$PL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$?" "0" "a one-shot at its fire time on a full host: exit 0…"
has "$HA/qcap.log" "== into the queue at its time: queued as fleet:repo--demo (normal), rank 1" "  …it enters the queue, not lost"
grep -q "^FAILED" "$HA/qcap.log"; check "$?" "1" "  no FAILED line (helm's follow-up reads one as a fire-time refusal, no spent retry, and would retry beside the entry)"
check "$([ -f "$P" ] && echo kept || echo gone)" "gone" "  its plist gone, as any fired one-shot's"
check "$(qget repo--demo state refused_by)" "queued None" "  no host's refusal: it was never claimed"
qreset
PAST=$(( $(date +%s) - 3600 )); PASTL="org.example.claude.dispatch.repo.demo.$(dateat "$PAST" +%Y%m%d%H%M)"
DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$HA/qage.log" DISPATCH_LABEL=$PASTL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$(qget repo--demo queued_at)" "$(( PAST / 60 * 60 ))" "  its entry aged from WHEN, its label's minute (late by an hour, it keeps its place)"
qreset
# S3's landing review, item 8: a one-shot sent to a typed host stays there when it enters the queue — a pin for
# --pin, a preference for --on (S12)
"$B/dispatch" $BR --repo "$T/repo" --pin here --why "daemon: live system here" --at "$FUT 04:10" >/dev/null; P=$(pl)
check "$(qenv "$P" DISPATCH_HOST_PIN 2>/dev/null):$(qenv "$P" DISPATCH_HOST_PIN_WHY 2>/dev/null):$(qenv "$P" DISPATCH_HOST_PREFER 2>/dev/null)" "1:daemon: live system here:" "item 8 (S3 review): a typed --pin's one-shot carries its pin and its --why…"
rm -f "$P"
DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="daemon: live system here" DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$HA/qpinw.log" DISPATCH_LABEL=$PASTL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$(qget repo--demo host prefer pin_why)" "laptop  daemon: live system here" "  …and its fire-time entry carries the pin and its pin_why"
qreset
DISPATCH_HOST_PIN=1 DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$HA/qpin.log" DISPATCH_LABEL=$PASTL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$(qget repo--demo host prefer)" "laptop " "  …a plist written before pin-why still pins at fire time"
qreset
"$B/dispatch" $BR --repo "$T/repo" --on here --at "$FUT 04:10" >/dev/null; P=$(pl)
check "$(qenv "$P" DISPATCH_HOST_PIN 2>/dev/null):$(qenv "$P" DISPATCH_HOST_PREFER 2>/dev/null):$(qenv "$P" DISPATCH_HOST_PREFER_TYPED 2>/dev/null)" ":1:1" "S12: a typed --on here's one-shot carries a preference, no pin, marked typed (shared-queue S3)…"
rm -f "$P"
s12clean
DISPATCH_HOST_PREFER=1 DISPATCH_HOST_PREFER_TYPED=1 DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$HA/qpref.log" DISPATCH_LABEL=$PASTL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$(qget repo--demo host prefer)" " laptop" "  …and its fire-time entry prefers the host it fired on, unpinned, on the laptop too"
qreset
s12clean
# an unattended --next's one-shot carries the preference untyped (its plist's opref without the typed key): on the laptop
# its fire-time entry goes to the dispatch host (shared-queue S3, R14)
DISPATCH_HOST_PREFER=1 DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$HA/qpref2.log" DISPATCH_LABEL=$PASTL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$(qget repo--demo host prefer)" " buildbox" "  an untyped one (an unattended --next's) fired on the laptop prefers the dispatch host"
qreset
DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$HA/qnopin.log" DISPATCH_LABEL=$PASTL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$(qget repo--demo host)" "" "  one sent by default or a load pick stays unpinned"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" >/dev/null; check "$(qget repo--demo state claimed_by)" "claimed buildbox" "  a host with room claims it"
QPB=$(qplists "$HB" | head -1); QLB=$(qenv "$QPB" DISPATCH_LOG)
(export HOME="$HB" DISPATCH_HOST=buildbox DISPATCH_MAX_RUNS=0; qfire "$QPB")
check "$(qget repo--demo state refused_by)" "queued buildbox" "a claimed job refused at fire time: back to queued, that host noted"
has "$QLB" "queued again: the run cap (0 of 0 busy on buildbox; DISPATCH_MAX_RUNS is 0: starts are paused here)" "  said in its log, with why (S3's fire-time line)…"
grep -q "^FAILED" "$QLB"; check "$?" "1" "  …in place of the FAILED one"
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" >/dev/null; check "$(qget repo--demo state)" "queued" "  that host skips it for the hour"

echo "  --queue, --status, --cancel; the priority"
env -u DISPATCH_LABEL "$B/dispatch" --queue --all > "$T/out"; has "$T/out" "fleet:repo--demo" "dispatch --queue lists it"
"$B/dispatch" --status > "$T/out" 2>&1; has "$T/out" "queue fleet · queued normal" "--status shows the queue's rows"
env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$T/repo" --cancel > "$T/out" 2>&1
has "$T/out" "cancelled the queue entry fleet:repo--demo" "--cancel takes a queued entry off"
check "$(qtree)" "" "  gone from the ref"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-p1 --priority low "${QC[@]}" >/dev/null
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-p2 --priority high "${QC[@]}" >/dev/null
python3 "$QB" claim "${QC1[@]}" >/dev/null
check "$(qget repo--p2 state) $(qget repo--p1 state)" "claimed queued" "high before an older low"
CLAUDE_UNATTENDED=dispatch env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$T/repo" --on here --priority high > "$T/out" 2>&1
check "$?" "2" "an unattended caller raising --priority is refused"
qreset

echo "  the home unreachable: the entry waits in the outbox until retirement status is known"
echo "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "0" "a run now with the home unreachable…"
has "$T/out" "waits in this Mac's outbox" "  its entry waits in the outbox"
check "$(qplists "$HA" | wc -l | tr -d ' ')" "0" "  no job starts without a current retirement read"
python3 "$QB" mine fleet:repo--demo --label org.example.claude.dispatch.repo.demo.q0 "${QC[@]}" > /dev/null
check "$?" "4" "  an old job cannot start offline, even for an outbox-only put"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$QB" claim "${QC[@]}" >/dev/null 2>&1
check "$(qget repo--demo state)" "claimed" "  once the home answers, the outbox put is published and claimed"
QPO=$(qplists "$HA" | head -1); QLO=$(qenv "$QPO" DISPATCH_LOG)
DISPATCH_MAX_RUNS=5 qfire "$QPO"
has "$QLO" "== exit 0" "  the job runs once its claim and retirement status are verified online"
check "$(qtree)" "" "  its online end clears the entry"
check "$(ls "$HA/Library/Caches/run-seed/queue/outbox" | wc -l | tr -d ' ')" "0" "  and the outbox is empty"
qreset
echo "  the landing review's fixes (docs/dispatch-queue-s1-review-2026-10-26.md), one case each"
QC2=(--cap 2 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch")
qload() { python3 -c 'import importlib.machinery, sys; q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module(); print(eval(sys.argv[2]))' "$QB" "$1"; }
qlocal() { python3 "$T/qget.py" "${@:2}" < "$HA/Library/Caches/run-seed/queue-local/vault/$1.json" 2>/dev/null; }
# item 15: S1 stays dark until the key is set on purpose — helm/logbook-repo alone, which every Mac has, is no home
rm -f "$(cfg_own wharf-runs/queue-repo)"; mkdir -p "$(cfg_own helm)"; echo "$T/queue.git" > "$(cfg_own helm/logbook-repo)"
python3 "$QB" home > /dev/null; check "$?" "1" "item 15: helm/logbook-repo alone turns no queue on (until S2)"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
has "$T/out" "through launchd, in about" "  a run now is a one-shot, as before the queue"
check "$(qtree)" "" "  and nothing reaches the ref"
env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$T/repo" --cancel > /dev/null 2>&1
rm -f "$(cfg_own helm/logbook-repo)"; echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
# item 1: an unattended caller cannot raise through the queue's own verb either
# (DISPATCH_LABEL unset: the suite exports one; a label is no exemption since S4's landing review)
CLAUDE_UNATTENDED=dispatch env -u DISPATCH_LABEL python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-raise --priority force "${QC[@]}" > /dev/null 2>"$T/err"
check "$?" "2" "item 1: an unattended dispatch-queue enqueue --priority force is refused"
has "$T/err" "never raises" "  saying why (force: the owner's word, S4)"
CLAUDE_UNATTENDED=dispatch env -u DISPATCH_LABEL python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-raise --arg=--priority --arg=high "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "  so is a priority carried as the entry's flag"
CLAUDE_UNATTENDED=dispatch env -u DISPATCH_LABEL python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-raise --arg=--yolo "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "  and --yolo above the branch's mode"
check "$(qtree)" "" "  nothing reaches the ref"
check "$(grep -c 'Bash(\*dispatch-queue enqueue\*)' "$B/dispatch") $(grep -c 'Bash(\*dispatch-queue claim\*)' "$B/dispatch") $(grep -c 'Bash(\*dispatch-queue sweep\*)' "$B/dispatch")" "1 1 1" \
  "  a run's denied list names enqueue, claim and sweep, which claims too (the habit guard; the second review's item 22)"
# item 10: what the queue alone refuses exits 1, so dispatch takes the one-shot
python3 "$QB" enqueue --repo "$T/repo" --branch feature/x "${QC[@]}" > /dev/null 2>&1; check "$?" "1" "item 10: a branch that is not claude/*: exit 1, the one-shot as before"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-long --arg=--note "--arg=$(printf '%4001s' x)" "${QC[@]}" > /dev/null 2>&1
check "$?" "1" "  a note past its pattern: exit 1 too"
# item 11: a claim holds only for the entry it looked at
check "$(qload 'q.apply_op({"k": {"state": "queued", "id": "B"}}, {"op": "claim", "key": "k", "host": "laptop", "at": 1, "cond": {"id": "A"}})[1]')" "taken" \
  "item 11: a claim of an entry a put replaced meanwhile (another id) takes nothing"
check "$(qload '(setattr(q.common, "autofinish_armed", lambda: None), q.claimable({"state": "queued", "branch": "claude/laptop/2026-10-27-y4", "repo": q.repo_word("'"$T/repo"'"), "mode": "yolo"}, "laptop"))[1]')" \
  "a yolo run's launch cannot run here (autofinish disarmed here)" \
  "fourth review: a disarmed host may not claim a yolo entry (autofinish-run pins mode launches to their host)"
# A named login constrains the login, independently of the host (2026-11-11).
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-acct --arg=--account --arg=acct-x "${QC[@]}" > /dev/null
check "$(qget repo--acct host account)" " acct-x" "an entry with --account LABEL stores its login and pins no host"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-auto --arg=--account --arg=auto "${QC[@]}" > /dev/null
check "$(qget repo--auto host)" "" "  --account auto is no pin"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-acr --arg=--account --arg=acct-x --refused "the run cap (3 of 3 busy on laptop)" "${QC[@]}" > /dev/null
check "$(qget repo--acr host refused_by attempts)" " laptop 1" \
  "a one-shot refusal keeps the login entry unpinned with its host skip"
qreset

echo "  item 2: a claim the home did not take is no claim"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-down "${QC[@]}" > /dev/null
printf '#!/bin/sh\nexit 1\n' > "$T/queue.git/hooks/pre-receive"; chmod +x "$T/queue.git/hooks/pre-receive"
python3 "$QB" claim "${QC[@]}" > "$T/out" 2>&1
check "$(qplists "$HA" | wc -l | tr -d ' ')" "0" "a home that refuses the push (fetch still works): no job starts"
check "$(qget repo--down state)" "queued" "  the entry is still queued"
check "$(ls "$HA/Library/Caches/run-seed/queue/outbox" 2>/dev/null | wc -l | tr -d ' ')" "0" "  and no claim waits in the outbox"
check "$(python3 "$QB" reserved "${QC[@]}")" "0" "  its slot is given back"
rm -f "$T/queue.git/hooks/pre-receive"
python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--down state)" "claimed" "  once the home takes pushes, a claim lands"
qreset

echo "  item 6: two claims of one entry on one host, in one second"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-twice "${QC[@]}" > /dev/null
python3 "$QB" claim "${QC2[@]}" > "$T/s1" 2>&1 & python3 "$QB" claim "${QC2[@]}" > "$T/s2" 2>&1 & wait
check "$(qplists "$HA" | wc -l | tr -d ' ')" "1" "one host, cap 2, two claims at once: one job"
check "$(cat "$T/s1" "$T/s2" | grep -c '^claimed')" "1" "  one claimer says claimed"
check "$(qget repo--twice attempts)" "1" "  one attempt in the entry"
check "$(python3 "$QB" reserved "${QC[@]}")" "1" "  the winner's reservation stands (the loser drops only its own)"
qreset

echo "  items 7 and 5: a live run's --next on a full host; its reservation and its record"
sleep 120 & C7=$!
printf '{"mode":"headless","repo":"%s","topic":"chain7","branch":"claude/laptop/2026-10-26-chain7","pid":%s,"proc_start":"%s","session":"s-c7","started":%s}' \
  "$T/repo" $C7 "$(pst $C7)" "$(date +%s)" > "$RUNS/00000000-000071-repo.chain7.json"
check "$(python3 "$B/dispatch-rc" unfinished "$(cd "$T/repo" && pwd -P)" chain7)" "1" "a run recorded under one spelling of its repo is found by its real path (after(): the queue's job names it resolved)"
# pinned here as the --next below is: one tier (shared-queue S3, R10), so age decides between them
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-other7 --pin laptop --claim "${QC1[@]}" > "$T/out"
has "$T/out" '"claimed": []' "cap 1, a run of another topic live: no room for this one"
# rank() ties on queued_at (whole seconds), then the key: put in one second, repo--chain7 sorts ahead of
# repo--other7 and is claimed (PR 337's CI, a fast runner). A second between makes other7 the older entry.
sleep 1
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-chain7 --pin laptop --by s-c7 --claim "${QC1[@]}" > "$T/out"
has "$T/out" '"claimed": []' "queue-rank: the live run's own --next waits while an older entry waits for a slot (rank holds, test_rank.sh)"
# item 7 starts from no chain7 entry, whatever the case above left (queued, or claimed if rank failed)
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-10-26-other7 "${QC1[@]}" > /dev/null
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-10-26-chain7 "${QC1[@]}" > /dev/null
check "$(qget repo--chain7 state)|$(qget repo--other7 state)|$(cat "$HA/Library/Caches/run-seed/queue/claims/"*.json 2>/dev/null | grep -c 'repo--chain7')" "||0" \
  "  item 7's start: neither entry left, no claim file naming chain7 (reserved skips a waiting one while its run lives)"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-chain7 --pin laptop --by s-c7 --claim "${QC1[@]}" > "$T/out"
has "$T/out" '"claimed": ["fleet:repo--chain7"]' "item 7: the live run's own --next is claimed: the run it waits for is not counted"
check "$(python3 "$QB" reserved "${QC[@]}")" "0" "  its claim is reserved waiting: the live run it follows holds the one slot, never both (the fourth review)…"
printf '{"repo": "%s", "topic": "chain7", "session": "s-c7b", "pid": 4000000, "started": %s, "queue": "fleet:repo--chain7"}' "$T/repo" "$(( $(date +%s) + 1 ))" \
  > "$RUNS/00000000-000072-repo.chain7.json"
check "$(python3 "$QB" reserved "${QC[@]}")" "0" "item 5: …until its run's record exists: then live() counts it, never both"
kill $C7 2>/dev/null; wait $C7 2>/dev/null; rm_own "$RUNS"/00000000-00007*
qreset

echo "  items 19 and 3: a re-dispatch on the branch's host; a stale job"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-re19 "${QC[@]}" > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null; QP19=$(qplists "$HA" | head -1)
python3 "$QB" started fleet:repo--re19 --session s19 "${QC[@]}" > /dev/null
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-re19 "${QC[@]}" > "$T/out"; rc=$?
check "$rc" "0" "item 19: a re-dispatch on the host the branch runs on is taken, not refused busy"
has "$T/out" '"result": "replaced"' "  it replaces the live entry"
check "$(qget repo--re19 state host prefer running_on)" "queued  buildbox laptop" "  queued, held on that host while its run lives (running_on), so after() waits for the earlier run; unpinned, preferring the dispatch host, as the laptop's default puts do (S12; shared-queue S3)"
: > "$T/claude.calls"; QL19=$(qenv "$QP19" DISPATCH_LOG)
qfire "$QP19"
has "$QL19" "== a stale queue job: fleet:repo--re19 is not this job's claim now (it is queued); not running" "item 3: the replaced entry's job fires: not its claim, not run"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  no session"
check "$(qget repo--re19 state)" "queued" "  and the new entry is left as it is (no failed sent)"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-boot3 "${QC[@]}" > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null; QP3=$(qplists "$HA" | head -1); QL3=$(qenv "$QP3" DISPATCH_LOG)
python3 "$QB" started fleet:repo--boot3 --session s3 "${QC[@]}" > /dev/null
qfire "$QP3"
has "$QL3" "== a stale queue job: fleet:repo--boot3 is not this job's claim now (it is running)" "  a plist left by a reboot fires at login while its run is recorded: not run again"
check "$(qget repo--boot3 state session)" "running s3" "  its entry kept"
check "$([ -f "$QP3" ] && echo kept || echo gone)" "gone" "  and the stale plist removed"
qreset

echo "  items 9 and 13: the put landed, its claim failed"
mkdir -p "$HA/Library/Caches/run-seed/queue-local/vault"; echo "{not json" > "$HA/Library/Caches/run-seed/queue-local/vault/other.json"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-torn9 --claim "${QC[@]}" > "$T/out"; rc=$?
check "$rc" "0" "item 9: a torn local queue during the claim: the enqueue still exits 0…"
has "$T/out" '"claimed": ["fleet:repo--torn9"]' "  …and the torn store skips only itself: the fleet entry is claimed (second review)"
python3 "$QB" has --repo "$T/repo" --branch claude/laptop/2026-10-27-open12 "${QC[@]}" > /dev/null
check "$?" "4" "fourth review: has of an open branch with a scope's store torn: 4, never none (enqueue routed by a cwd has cannot see)"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
has "$T/out" "started from the queue: fleet:repo--demo" "item 13: through dispatch, the run goes through the queue…"
check "$(pl | wc -l | tr -d ' ')" "0" "  …and no one-shot beside it"
check "$(qget repo--demo state)" "claimed" "  the entry claimed in the ref"
qreset

echo "  item 14: a --next through the queue replaces the branch's pending one-shot"
own sess-A; "$B/dispatch" $NB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2>&1
check "$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.[0-9]*.plist 2>/dev/null | wc -l | tr -d ' ')" "1" "a pending one-shot of the step's branch"
FIRE=" " DISPATCH_MAX_RUNS=0 nx > "$T/out" 2>&1
has "$T/out" "replaced the pending" "  a --next, queued: it replaces the pending one-shot…"
check "$(ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.step.[0-9]*.plist 2>/dev/null | wc -l | tr -d ' ')" "0" "  …which is gone"
qreset

echo "  item 4: a one-shot refused at fire time queues where its caller's cwd says"
# a run from inside the vault for an open repo is a spawn (S6), so a seed reviewed out of the vault ($VB):
# a review out of another scope than the caller's is refused (S6's third landing review), and the plain $BR
# from there is refused, as the S6 block's cases say
printf '{"repos": {"k": {}}, "scopes": {"vault": {"confidential": true, "repos": ["%s"]}, "node": {"repos": ["k"], "confidential": true}}}' \
  "$(cd "$T/vaultrepo" && pwd -P)" > "$T/reg-cwd-node.json"
VM="confidential:$(printf vault | shasum -a 256 | cut -c1-8)"; VB=claude/laptop/2026-10-02-vspawn
git clone -q "$T/origin.git" "$T/vseed"
vseedbr() {   # TOPIC: a seed reviewed out of the vault, published as the fixture publishes, and fetched here
  git -C "$T/vseed" checkout -q -b "claude/laptop/2026-10-02-$1" origin/claude/laptop/2026-10-02-nobrief
  mkdir -p "$T/vseed/docs/handoff"; echo "# $1 brief" > "$T/vseed/docs/handoff/2026-10-02-$1.md"
  review "$T/vseed/docs/handoff/2026-10-02-$1.md" "$VM" > "$T/vseed/docs/handoff/2026-10-02-$1.review"
  git -C "$T/vseed" add docs; git -C "$T/vseed" -c user.email=t@t -c user.name=t commit -qm "seed: $1"
  git --git-dir="$T/vseed/.git" send-pack "$T/origin.git" "claude/laptop/2026-10-02-$1:refs/heads/claude/laptop/2026-10-02-$1" >/dev/null 2>&1
  git -C "$T/repo" fetch -q origin "claude/laptop/2026-10-02-$1:claude/laptop/2026-10-02-$1"
}
vseedbr vspawn
vpl() { ls "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.vspawn.[0-9]*.plist 2>/dev/null; }
(cd "$T/vaultrepo" && CLAUDE_REPOS_JSON="$T/reg-cwd-node.json" env -u DISPATCH_LABEL "$B/dispatch" $VB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2>&1); P=$(vpl); PL=$(basename "$P" .plist)
has "$P" "<key>DISPATCH_ORIGIN</key>" "the one-shot records its caller's cwd"
DISPATCH_ORIGIN="$(qenv "$P" DISPATCH_ORIGIN)" CLAUDE_REPOS_JSON="$T/reg-cwd-node.json" DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$HA/q4.log" DISPATCH_LABEL=$PL \
  "$B/dispatch" $VB --repo "$T/repo" --headless --origin "$VM"
has "$HA/q4.log" "== into the queue at its time: queued as local=vault:repo--vspawn" "  at its fire time, on a full host, it is queued…"
check "$(qlocal repo--vspawn state)" "queued" "  …in the caller's confidential scope"
check "$(qtree)" "" "  never on the fleet ref"
env -u DISPATCH_LABEL "$B/dispatch" $VB --repo "$T/repo" --cancel > /dev/null 2>&1
qreset

echo "  S6's third landing review, items 3 and 4: a fired one-shot this host cannot judge yet is handed back, never lost"
(cd "$T/vaultrepo" && CLAUDE_REPOS_JSON="$T/reg-cwd-node.json" env -u DISPATCH_LABEL "$B/dispatch" $VB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2>&1); P=$(vpl); PL=$(basename "$P" .plist)
check "${P:+scheduled}" "scheduled" "a reviewed spawn from inside the vault: scheduled"
# at its fire time this host's registry reads the review's origin back as no confidential scope (another host's may)
printf '{"repos": {}, "scopes": {"vault": {"repos": ["%s"]}}}' "$(cd "$T/vaultrepo" && pwd -P)" > "$T/reg-vault-open.json"
DISPATCH_ORIGIN="$(qenv "$P" DISPATCH_ORIGIN)" CLAUDE_REPOS_JSON="$T/reg-vault-open.json" DISPATCH_MAX_RUNS=5 DISPATCH_LOG="$HA/q4b.log" DISPATCH_LABEL=$PL \
  "$B/dispatch" $VB --repo "$T/repo" --headless --origin "$VM" > "$T/out" 2>&1
check "$?" "2" "  refused at fire time, exit 2"
has "$HA/q4b.log" "queued again: the spawn check cannot judge it here yet" "  handed back: queued again, as queue_refused says it…"
check "$(grep -c '^FAILED' "$HA/q4b.log")" "0" "  …and no FAILED beside it, which helm would start again (item 3)"
check "$(python3 "$T/qget.py" state < "$HA/Library/Caches/run-seed/queue-local/_spawn/repo--vspawn.json" 2>&1)" "queued" "  the entry waits in the spawn queue for a host that can judge it"
check "$([ -f "$P" ] && echo kept || echo gone)" "gone" "  the one-shot's plist gone, its run held by the queue"
qreset
echo "  S6's fourth landing review, item 5: a torn registry with a queue home — the queue's route refuses it too, so the one-shot is re-armed"
(cd "$T/vaultrepo" && CLAUDE_REPOS_JSON="$T/reg-cwd-node.json" env -u DISPATCH_LABEL "$B/dispatch" $VB --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2>&1); P=$(vpl); PL=$(basename "$P" .plist)
QO5="$(qenv "$P" DISPATCH_ORIGIN)"
DISPATCH_ORIGIN="$QO5" CLAUDE_REPOS_JSON="$T/origin-torn.json" DISPATCH_MAX_RUNS=5 DISPATCH_LOG="$HA/q5t.log" DISPATCH_LABEL=$PL \
  "$B/dispatch" $VB --repo "$T/repo" --headless --origin "$VM" > "$T/out" 2>&1
check "$?" "2" "  refused at fire time, exit 2"
check "$(grep -c '^FAILED' "$HA/q5t.log")" "0" "  no FAILED: the run is handed back, as the comment and the CHANGELOG say"
hasnt "$HA/q5t.log" "this run is lost" "  never said lost"
NP=$(vpl); NPL=$(basename "$NP" .plist)
has "$HA/q5t.log" "rescheduled $NPL" "  re-armed, judged again minutes on"
check "$([ "$NPL" != "$PL" ] && qenv "$NP" DISPATCH_ORIGIN)" "$QO5" "  under a new label, the caller's cwd kept (its queue's route sees the same caller)"
check "$(qtree)" "" "  nothing on the fleet ref"
env -u DISPATCH_LABEL "$B/dispatch" $VB --repo "$T/repo" --cancel > /dev/null 2>&1
rm_own "$HOME"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.repo.vspawn.[0-9]*.plist
qreset

echo "  S6's third landing review, item 2: a claimed run of a node's queue is judged at launch as asked from inside it"
vseedbr vnext
CLAUDE_REPOS_JSON="$T/reg-cwd-node.json" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-02-vnext --cwd "$T/vaultrepo" "${QC[@]}" > "$T/out"
has "$T/out" '"store": "local=vault"' "a reviewed spawn asked from inside the vault queues in the vault's queue"
CLAUDE_REPOS_JSON="$T/reg-cwd-node.json" python3 "$QB" claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
check "$(qlocal repo--vnext state)" "claimed" "  claimed here: its review vouches for its newest brief"
# a newer brief reaches origin after the claim, never reviewed; the launch reads the tree it fetches
echo "# a later step, never reviewed" > "$T/vseed/docs/handoff/2026-10-03-vnext.md"
git -C "$T/vseed" add docs; git -C "$T/vseed" -c user.email=t@t -c user.name=t commit -qm "a newer brief"
git --git-dir="$T/vseed/.git" send-pack "$T/origin.git" "claude/laptop/2026-10-02-vnext:refs/heads/claude/laptop/2026-10-02-vnext" >/dev/null 2>&1
: > "$T/claude.calls"; QLOG=$(qenv "$QP" DISPATCH_LOG)
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/reg-cwd-node.json" DISPATCH_MAX_RUNS=5 qfire "$QP" > /dev/null 2>&1)
check "$([ -s "$T/claude.calls" ] && echo started || echo held)" "held" "  at launch, judged as from inside the vault (its queue), the newest brief unreviewed: not started"
has "$QLOG" "its newest brief docs/handoff/2026-10-03-vnext.md carries no 2026-10-03-vnext.review" "  naming the brief no review read"
check "$([ -f "$HA/Library/Caches/run-seed/queue-local/vault/repo--vnext.json" ] && echo kept || echo dropped)" "dropped" "  final: the entry failed (dropped, carded), never handed back for an hourly retry"
qreset

echo "  item 18: a node-local queue writes its claims"
CLAUDE_REPOS_JSON="$T/reg-conf.json" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-conf18 --claim "${QC[@]}" > "$T/out"
has "$T/out" '"claimed": ["local=vault:repo--conf18"]' "a confidential entry is claimed here…"
check "$(qlocal repo--conf18 state claimed_by)" "claimed laptop" "item 18: …and the claim is on disk"
CLAUDE_REPOS_JSON="$T/reg-conf.json" python3 "$QB" started local=vault:repo--conf18 --session s18 "${QC[@]}" > /dev/null
check "$(qlocal repo--conf18 state session)" "running s18" "  so is its start"
CLAUDE_REPOS_JSON="$T/reg-conf.json" python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qplists "$HA" | wc -l | tr -d ' ')" "1" "  and a later claim pass never starts it again"
CLAUDE_REPOS_JSON="$T/reg-conf.json" python3 "$QB" ended --repo "$T/repo" --branch claude/laptop/2026-10-26-conf18 --session s18 "${QC[@]}" > /dev/null
check "$(ls "$HA/Library/Caches/run-seed/queue-local/vault" | grep -c conf18)" "0" "  its end removes it"
qreset

echo "  item 17: one key, two branches"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-same "${QC[@]}" > /dev/null
python3 "$QB" enqueue --repo "$T/repo" --branch claude/buildbox/2026-10-27-same "${QC[@]}" > /dev/null 2>"$T/err"
check "$?" "1" "a second branch of the same topic never replaces the first's entry (exit 1: a one-shot)"
check "$(qget repo--same branch)" "claude/laptop/2026-10-26-same" "  the first branch's entry stands"
python3 "$QB" has --repo "$T/repo" --branch claude/buildbox/2026-10-27-same > /dev/null; check "$?" "0" "  has: no entry for the other branch"
# has --each (lookout-unknown-sub): the branches on stdin, a JSON line each from one read, a branch named twice once
printf '%s\n' claude/laptop/2026-10-26-same claude/buildbox/2026-10-27-same claude/laptop/2026-10-26-same \
  | python3 "$QB" has --repo "$T/repo" --each "${QC[@]}" > "$T/each" 2>"$T/each.err"
check "$?" "0" "  has --each: every branch answered (exit 0)"
check "$(python3 -c 'import json,sys; print(" ".join("%s:%s:%s" % (d["branch"].split("/")[1], d["rc"], d["line"].split(" ")[-1]) for d in map(json.loads, open(sys.argv[1]))))' "$T/each")" \
  "laptop:3:queued buildbox:0:" "  …each as has --branch answers it"
# one branch whose answer raises is that branch's answer (exit 5), never the later branches' too (build review)
cat > "$T/each_boom.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
ld = SourceFileLoader("dq", sys.argv[1])
m = module_from_spec(spec_from_loader("dq", ld))
ld.exec_module(m)
one = m._has_one
def boom(a, repo, branch, *rest):
    if "buildbox" in branch:
        raise TypeError("unhashable type: 'list'")
    return one(a, repo, branch, *rest)
m._has_one = boom
sys.exit(m.main(["has", "--repo", sys.argv[2], "--each"] + sys.argv[3:]))
PY
printf '%s\n' claude/buildbox/2026-10-27-same claude/laptop/2026-10-26-same \
  | python3 "$T/each_boom.py" "$QB" "$T/repo" "${QC[@]}" > "$T/each" 2>"$T/each.err"
check "$?" "0" "  has --each: a branch whose answer raises still ends the read answered (exit 0)"
check "$(python3 -c 'import json,sys; print(" ".join("%s:%s:%s" % (d["branch"].split("/")[1], d["rc"], d["line"].split(" ")[-1]) for d in map(json.loads, open(sys.argv[1]))))' "$T/each")" \
  "buildbox:5:tell laptop:3:queued" "  …that branch answers 5 (could not tell), the next as has --branch answers it"
# a store whose read raises (a full disk in its outbox flush) is unreadable for every branch that reaches it, never
# skipped by the branches after the first: each answers 5, as its own has --branch would (build review, round 2)
cat > "$T/each_store.py" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
ld = SourceFileLoader("dq", sys.argv[1])
m = module_from_spec(spec_from_loader("dq", ld))
ld.exec_module(m)
class Boom:
    name = "boom"
    reads = 0
    def entries(self):
        Boom.reads += 1
        raise OSError(28, "No space left on device")
real = m.stores
m.stores = lambda *a, **k: [Boom()] + list(real(*a, **k))
rc = m.main(["has", "--repo", sys.argv[2], "--each"] + sys.argv[3:])
print("reads %d" % Boom.reads, file=sys.stderr)
sys.exit(rc)
PY
printf '%s\n' claude/buildbox/2026-10-27-same claude/laptop/2026-10-26-same \
  | python3 "$T/each_store.py" "$QB" "$T/repo" "${QC[@]}" > "$T/each" 2>"$T/each.err"
check "$(python3 -c 'import json,sys; print(" ".join("%s:%s" % (d["branch"].split("/")[1], d["rc"]) for d in map(json.loads, open(sys.argv[1]))))' "$T/each")" \
  "buildbox:5 laptop:5" "  has --each: a store whose read raises answers 5 for every branch, never 0 for the later ones"
has "$T/each.err" "reads 1" "  …read once for the batch"
python3 "$QB" has --repo "$T/repo" "${QC[@]}" > /dev/null 2>&1; check "$?" "2" "  has with neither --branch nor --each: refused (exit 2)"
echo x | python3 "$QB" has --repo "$T/repo" --branch x --each "${QC[@]}" > /dev/null 2>&1; check "$?" "2" "  …and with both"
python3 "$QB" cancel --repo "$T/repo" --branch claude/buildbox/2026-10-27-same > /dev/null; check "$?" "1" "  cancel of the other branch takes nothing"
check "$(qtree)" "queue/repo--same.json" "  the entry is still there"
qreset

echo "  items 22 and 23: a running entry with no record; a live entry nobody runs"
OLD=$(( $(date +%s) - 1500 ))
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-norec "${QC[@]}" > /dev/null
HOME="$HB" DISPATCH_QUEUE_NOW=$OLD python3 "$QB" claim --host buildbox "${QC[@]}" > /dev/null
HOME="$HB" DISPATCH_QUEUE_NOW=$OLD python3 "$QB" started fleet:repo--norec --session s22 --host buildbox "${QC[@]}" > /dev/null
HOME="$HB" python3 "$QB" sweep --host buildbox "${QC[@]}" > "$T/out" 2>&1
check "$(qget repo--norec state session)" "running s22" "item 22: a running entry whose record does not read is never requeued past the lease"
has "$T/out" "card queue-gone: fleet:repo--norec" "  it is carded"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-10-26-norec "${QC[@]}" > "$T/out"
has "$T/out" "dispatch claude/laptop/2026-10-26-norec --cancel there once its run is gone" "item 23: --cancel elsewhere names the host that can clear it"
HOME="$HB" python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-10-26-norec --host buildbox "${QC[@]}" > "$T/out"
has "$T/out" "running here with no run behind it" "  --cancel on that host clears a live entry no run is behind"
check "$(qtree)" "" "  gone from the ref"
qreset

echo "  the second review: a claimed entry is its job's; mine offline; a fresh put; a stale job's word"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-held "${QC[@]}" > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null; HJ=$(qget repo--held job)
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-held "${QC[@]}" > "$T/out"; rc=$?
check "$rc" "0" "a re-dispatch here while its entry is claimed here (its job fired, past its check): exit 0…"
has "$T/out" '"result": "claimed here"' "  …the step is in hand: nothing replaced"
check "$(qget repo--held state job)" "claimed $HJ" "  the claim and its job stand"
python3 "$QB" failed fleet:repo--held --label org.example.claude.dispatch.repo.held.q0 "${QC[@]}" > /dev/null
check "$(qget repo--held state)" "claimed" "  a word from another job of the entry (its label) moves nothing"
check "$(grep '"card": "queue-failed"' "$HA/Library/Logs/claude-weekly/queue.jsonl" 2>/dev/null | grep -c 'repo--held')" "0" \
  "  …and cards nothing: a card about the newer claim would hide its own (the second review's item 16)"
echo "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$QB" mine fleet:repo--held --label "$HJ" "${QC[@]}" > /dev/null; check "$?" "4" "mine with the home unreachable: 4, never a yes from the stale cache"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$QB" mine fleet:repo--held --label "$HJ" "${QC[@]}" > /dev/null; check "$?" "0" "  and 0 once the home answers"
# item 10: past the lease the reservation is gone; the stand-in launchctl runs no job, and no record exists
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 1000 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-held "${QC[@]}" > "$T/out"
has "$T/out" '"result": "replaced"' "item 10: a claim here with no job, no run and no reservation is dead: a re-dispatch replaces it"
check "$(qget repo--held state running_on)" "queued laptop" "  queued again, its branch still this host's"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-fresh --refused "the run cap" "${QC[@]}" > /dev/null
check "$(qget repo--fresh refused_by)" "laptop" "a fire-time refusal notes this host…"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-fresh "${QC[@]}" > /dev/null
check "$(qget repo--fresh refused_by)" "" "  …and a fresh dispatch from this host clears it (a person freed a slot)"
qreset

echo "  the second landing review (docs/dispatch-queue-s1-review-2-2026-10-26.md): the git plumbing"
QCL="$HA/Library/Caches/run-seed/queue/clone.git"
for b in w1 w2; do python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-$b "${QC[@]}" > /dev/null; done
check "$(git --git-dir="$QCL" rev-parse refs/regatta/queue)" "$("${QGIT[@]}" rev-parse refs/regatta/queue)" \
  "item 9: a push moves this host's own ref to what it wrote (offline views start from it)"
chmod -R a-w "$QCL/objects"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-w3 "${QC[@]}" > "$T/out" 2>&1
chmod -R u+w "$QCL/objects"
check "$(qtree)" "queue/repo--w1.json queue/repo--w2.json" "item 1: a write the cache clone cannot make deletes nothing in the ref (an empty push was git's delete)…"
has "$T/out" '"offline": "the cache clone could not write' "  …the put waits in the outbox, the reason said"
cat > "$T/q2.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
f = q.Fleet(sys.argv[2])
f.ensure()
try:
    print(f.read("1" * 40))
except q.Torn as x:
    print("torn")
PY
check "$(python3 "$T/q2.py" "$QB" "$T/queue.git" 2>&1)" "torn" "item 2: a tree that does not list is torn, never an empty queue"
qreset
cat > "$T/qcold.py" <<'PY'
import concurrent.futures, importlib.machinery, os, subprocess, sys, threading
q = importlib.machinery.SourceFileLoader("cold_queue", sys.argv[1]).load_module()
url = sys.argv[2]
store = q.Fleet(url)
assert not (store.clone / "HEAD").exists(), "the clone must start cold"
def remote(*args, input=None):
    return subprocess.run(["git", "--git-dir=" + url, *args], input=input, text=True,
                          capture_output=True, env=q._env(), check=True).stdout.strip()
tree = remote("mktree", input="")
tip = remote("commit-tree", tree, "-m", "cold fetch fixture")
remote("update-ref", q.REF, tip)
gate, guard = threading.Event(), threading.Lock()
attempted, active, peak, errors = set(), [0], [0], []
native_run, native_git, native_locked = q.subprocess.run, q.Fleet.git, q.Fleet.locked
def attempt():
    with guard:
        attempted.add(threading.get_ident())
        if len(attempted) == 4:
            gate.set()
def init(cmd, *args, **kw):
    if list(cmd[:2]) != ["git", "init"]:
        return native_run(cmd, *args, **kw)
    with guard:
        active[0] += 1
        peak[0] = max(peak[0], active[0])
    attempt()
    try:
        assert gate.wait(15), "four cold fetchers did not reach initialization or its lock"
        result = native_run(cmd, *args, **kw)
        if result.returncode:
            errors.append(result.stderr)
        return result
    finally:
        with guard:
            active[0] -= 1
def git(self, *args, **kw):
    result = native_git(self, *args, **kw)
    if args and args[0] == "config" and result.returncode:
        errors.append(result.stderr)
    return result
def locked(self, *args, **kw):
    attempt()
    return native_locked(self, *args, **kw)
q.subprocess.run, q.Fleet.git, q.Fleet.locked = init, git, locked
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    futures = [pool.submit(q.Fleet(url).fetch) for _ in range(4)]
    results = [f.result(timeout=30) for f in futures]
assert results == [tip] * 4, results
assert peak[0] == 1 and not errors, ("overlapping or failed cold initialization", peak, errors)
print("four cold fetches returned the tip; initialization never overlapped or failed")
pending = store.clone.parent / "clone.initializing"
for failure in ("init", "config"):
    pending.write_text("interrupted initialization\n")
    def refused_init(cmd, *args, **kw):
        if list(cmd[:2]) == ["git", "init"]:
            return subprocess.CompletedProcess(cmd, 1, "", "fixture initialization refusal")
        return init(cmd, *args, **kw)
    def refused_config(self, *args, **kw):
        if args and args[0] == "config":
            return subprocess.CompletedProcess(args, 1, "", "fixture configuration refusal")
        return git(self, *args, **kw)
    q.subprocess.run = refused_init if failure == "init" else init
    q.Fleet.git = refused_config if failure == "config" else git
    try:
        store.ensure()
    except q.Unreachable:
        assert pending.exists(), "an incomplete initialization must stay marked for repair"
    else:
        raise AssertionError("failed " + failure + " was accepted as ready")
    q.subprocess.run, q.Fleet.git = init, git
    store.ensure()
    assert not pending.exists() and store.fetch() == tip, "repair must keep the queued ref"
print("failed initialization and configuration stay pending, then repair without losing the ref")
import contextlib, io, json, shutil
shutil.rmtree(store.clone.parent, ignore_errors=True)
config_calls, lock_calls = [0], [0]
def counting_locked(self, *args, **kw):
    lock_calls[0] += 1
    return native_locked(self, *args, **kw)
def failing_config(self, *args, **kw):
    if args and args[0] == "config":
        config_calls[0] += 1
        return subprocess.CompletedProcess(args, 1, "", "fixture configuration refusal")
    return native_git(self, *args, **kw)
q.subprocess.run, q.Fleet.git, q.Fleet.locked = native_run, failing_config, counting_locked
assert store.cached() == "" and config_calls[0] == 0 and lock_calls[0] == 0, "cold cached() must neither lock nor initialize"
q._DOWN.clear(); q._FRESH.clear()
entries, off = store.view()
assert entries == {} and "could not configure" in (off or "") and config_calls[0] == 1 and pending.exists(), (entries, off, config_calls)
assert store.cached() == "" and config_calls[0] == 1 and lock_calls[0] == 1, "pending cached() must neither lock nor re-run ensure()"
q._DOWN.clear(); q._FRESH.clear(); config_calls[0] = 0
op = {"op": "put", "key": "cold--op", "entry": {"id": "cold", "key": "cold--op", "state": "queued", "repo": "repo", "branch": "claude/laptop/2026-11-15-cold"}}
res = store.do([op], "cold defer", defer=True)
assert res == ["queued"] and config_calls[0] == 1 and len(q.outbox_files()) == 1, (res, config_calls, q.outbox_files())
w_entries, w_off = q.watch_read(store, 5)
assert "cold--op" in w_entries and "could not configure" in (w_off or ""), (w_entries, w_off)
for p in q.outbox_files():
    p.unlink()
events = []
real_event, real_home, real_poll_tend = q.event, q.home, q.poll_tend
real_unattended, real_route, real_rc_mod = q.caller_unattended, q.route, q.rc_mod
q.event = lambda name, **kw: events.append((name, kw))
q.home = lambda: url
q.poll_tend = lambda *a, **k: None
q.caller_unattended = lambda: False
q.route = lambda *a: (store, False)
q.rc_mod = lambda: __import__("argparse").Namespace(
    live=lambda reap=False: [("rec.json", {"branch": "claude/laptop/2026-11-15-cold", "topic": "cold", "repo": ".",
                                           "brief": "docs/handoff/2026-11-15-cold.md", "session": "sid-cold", "queue": "fleet:cold--op"})],
    warm=lambda st: False, parked=lambda st: False)
try:
    for argv, want_rc in ((["hosts", "get"], 0), (["fresh", "--repo", ".", "--needs", "agy"], 3),
                          (["poll"], 0), (["requeue", "--all", "--why", "lid", "--dry-run"], 0)):
        q._DOWN.clear(); q._FRESH.clear(); config_calls[0] = 0
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            rc = q.main(argv)
        assert rc == want_rc and config_calls[0] <= 1, (argv, rc, config_calls[0], buf.getvalue())
    assert any(name == "poll-unreachable" for name, _ in events), events
finally:
    q.event, q.home, q.poll_tend = real_event, real_home, real_poll_tend
    q.caller_unattended, q.route, q.rc_mod = real_unattended, real_route, real_rc_mod
    q.subprocess.run, q.Fleet.git, q.Fleet.locked = native_run, native_git, native_locked
store.ensure()
assert not pending.exists() and store.fetch() == tip and store.cached() == tip
print("cached reads and offline fallbacks stay non-blocking and never raise Unreachable on failed ensure()")
PY
python3 "$T/qcold.py" "$QB" "$T/queue.git" > "$T/qcold.out" 2>&1
check "$?" "0" "cold concurrent fetches wait for one complete cache initialization"
cat "$T/qcold.out"
qreset
cat > "$T/qfetch.py" <<'PY'
import importlib.machinery, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
try:
    q.Fleet(sys.argv[2]).fetch()
    print("ok")
except q.Unreachable as x:
    print("unreachable: %s" % x)
PY
QET=$("${QGIT[@]}" mktree < /dev/null); : > "$T/fetches"
for i in 1 2 3 4 5; do
  "${QGIT[@]}" update-ref refs/regatta/queue "$("${QGIT[@]}" commit-tree "$QET" -m "round $i")"
  for j in 1 2 3 4; do python3 "$T/qfetch.py" "$QB" "$T/queue.git" >> "$T/fetches" 2>&1 & done; wait
done
check "$(grep -c '^ok$' "$T/fetches") $(grep -c unreachable "$T/fetches")" "20 0" \
  "items 3 and 8: four fetches at once into the one clone, the home moved each round: none reads as unreachable"
if grep -q unreachable "$T/fetches"; then cat "$T/fetches"; fi
qreset

echo "  the offline claim, a dead claim, --cancel of an outbox put, a refusal beside a live run"
echo "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-c14 "${QC[@]}" > /dev/null
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-10-26-c14 "${QC[@]}" > "$T/out"
has "$T/out" "cancelled the queue entry fleet:repo--c14" "item 14: a put still in the outbox once the home is back: --cancel sends it, then takes it off"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qtree) $(ls "$HA/Library/Caches/run-seed/queue/outbox" 2>/dev/null | wc -l | tr -d ' ')" " 0" "  no later flush brings the cancelled run back"
qreset
QR="$HA/Library/Logs/claude-weekly/run-seed-runs"; mkdir -p "$QR"
sleep 300 & LP11=$!
printf '{"repo": "%s", "topic": "k11", "branch": "claude/laptop/2026-10-26-k11", "session": "s-one", "pid": %s, "started": %s}' \
  "$T/repo" "$LP11" "$(date +%s)" > "$QR/k11-oneshot.json"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-k11 "${QC[@]}" > /dev/null
python3 "$QB" started --repo "$T/repo" --branch claude/laptop/2026-10-26-k11 --session s-one "${QC[@]}" > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null
python3 "$QB" refused fleet:repo--k11 --label "$(qget repo--k11 job)" --why "no account" "${QC[@]}" > /dev/null
check "$(qget repo--k11 state running_on)" "queued laptop" "item 11: a refusal beside a live one-shot of the branch here keeps its mark (one branch, one host)"
kill "$LP11" 2>/dev/null; wait "$LP11" 2>/dev/null; rm -f "$QR/k11-oneshot.json"
sleep 300 & LP13=$!
check "$(qload 'q.rec_alive({"pid": '"$LP13"', "proc_start": "Mon Jan  1 00:00:00 2001"})') $(qload 'q.rec_alive({"pid": 999999999, "watcher": '"$LP13"', "watcher_start": q.rc_mod().proc_start('"$LP13"')})')" \
  "False True" "item 13: a reused pid (another start time) is no run; a live watcher is one, its end not yet written"
kill "$LP13" 2>/dev/null; wait "$LP13" 2>/dev/null
qreset

echo "  the depth, a torn queue through dispatch, the job's own FAILED line, a claim at a run's end"
CLAUDE_UNATTENDED=dispatch DISPATCH_DEPTH=3 env -u DISPATCH_LABEL python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-d12 --env DISPATCH_DEPTH=1 "${QC[@]}" > /dev/null
check "$("${QGIT[@]}" show refs/regatta/queue:queue/repo--d12.json | python3 -c 'import json, sys; print(json.load(sys.stdin)["env"]["DISPATCH_DEPTH"])')" "4" \
  "item 12: an unattended caller's --env DISPATCH_DEPTH=1 cannot reset the chain: one deeper than its own"
CLAUDE_UNATTENDED=dispatch DISPATCH_LABEL=org.example.claude.dispatch.repo.x.q1 python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-l12 --priority force "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "  a DISPATCH_LABEL no running job has is no fired job's: its raise is refused"
qreset
blob=$(echo "{not json" | "${QGIT[@]}" hash-object -w --stdin)
"${QGIT[@]}" update-ref refs/regatta/queue "$("${QGIT[@]}" commit-tree "$(printf '040000 tree %s\tqueue\n' "$(printf '100644 blob %s\tx.json\n' "$blob" | "${QGIT[@]}" mktree)" | "${QGIT[@]}" mktree)" -m torn)"
n5=$(ls "$HA"/.local/state/wharf-runs/jobs 2>/dev/null | wc -l)
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "2" "item 5: a queue that does not read: dispatch refuses, exit 2…"
has "$T/out" "the queue does not read" "  …saying so, with the waiting words"
check "$(ls "$HA"/.local/state/wharf-runs/jobs 2>/dev/null | wc -l)" "$n5" "  and schedules no one-shot beside an entry it cannot see"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-y7 --claim "${QC[@]}" > /dev/null
P7=$(qplists "$HA" | head -1); L7=$(qenv "$P7" DISPATCH_LOG)
echo "FAILED: an earlier run of the day" >> "$L7"
python3 -c 'import plistlib, sys; d = plistlib.load(open(sys.argv[1], "rb")); d["EnvironmentVariables"]["DISPATCH_YEAR"] = "1999"; plistlib.dump(d, open(sys.argv[1], "wb"))' "$P7"
qfire "$P7" > /dev/null 2>&1
check "$(grep '"card": "queue-failed"' "$HA/Library/Logs/claude-weekly/queue.jsonl" | grep 'repo--y7' | tail -1 | python3 -c 'import json, sys; print(json.loads(sys.stdin.read())["why"])')" \
  "the run failed before it started" "item 7: a job that ends with no FAILED line of its own: its card never takes an earlier run's"
qreset

echo "  claim-host-failure: a failure only this host meets goes back to the queue; the entry's own still ends; the cap"
QJ="$HA/Library/Logs/claude-weekly/queue.jsonl"
hfield() { "${QGIT[@]}" show "refs/regatta/queue:queue/$1.json" 2>/dev/null | python3 -c 'import json, sys; d = json.load(sys.stdin); print(" ".join(str(d.get(f)) for f in sys.argv[1:]))' "${@:2}" 2>/dev/null || echo gone; }
# the stray worktree folder and both branches are the one-shot cases' above: a leftover folder, a branch with no brief
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-02-stray --claim "${QC[@]}" > /dev/null
PH=$(qplists "$HA" | head -1); LH=$(qenv "$PH" DISPATCH_LOG); qfire "$PH" > /dev/null 2>&1
check "$(hfield repo--stray state host_fails) $(hfield repo--stray failed_on | grep -c "'laptop'")" "queued 1 1" \
  "a claimed entry whose worktree here is a leftover folder: back to queued, this host's failure counted (it vanished fleet-wide before)"
check "$(hfield repo--stray refused_by | grep -c laptop)" "1" "  this host skips it the hour, so another host takes it"
has "$LH" "exists but is not a worktree on claude/laptop/2026-10-02-stray — a failure only laptop meets" "  the log says so, in place of the FAILED line helm would start again"
check "$(rcpt "$LH" 2 | sed 's/:[a-z-]* 1$/ 1/')" "attempt failed:refused 1" "  its receipts: a try refused before any session (S18)"
check "$(grep '"card"' "$QJ" | grep -c 'repo--stray')" "0" "  and no card: nothing ended"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-02-stray "${QC[@]}" > /dev/null
check "$(hfield repo--stray host_fails)" "1" "  a later put of the queued entry keeps the count, or a re-put would reset the cap"
qreset
# a claimed build whose copy here holds work origin lacks (finish-stale-tip (h)): back to queued, its why on the entry
# every host reads (dispatch --queue, the board), naming what origin lacks — it vanished from the asker's Mac before
printf 'x\n' > "$CW/x.txt"; git -C "$CW" add x.txt; git -C "$CW" commit -qm "here only"; CX=$(git -C "$CW" rev-parse HEAD)
curate "$CCUR3" "curated, without it" > /dev/null
python3 "$QB" enqueue --repo "$T/repo" --branch $CB --claim "${QC[@]}" > /dev/null
qfire "$(qplists "$HA" | head -1)" > /dev/null 2>&1
check "$(hfield repo--curated state host_fails)" "queued 1" "a claimed build whose copy here holds a commit origin lacks: back to queued, counted"
check "$(hfield repo--curated last_refusal | grep -c "has diverged from origin (origin never held commit(s) ${CX:0:7}: made here after its last push or fetch)")" "1" \
  "  its why on the entry, naming the commit and the path origin lacks"
check "$(git -C "$CW" rev-parse HEAD)" "$CX" "  the worktree unmoved"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-02-nobrief --claim "${QC[@]}" > /dev/null
qfire "$(qplists "$HA" | head -1)" > /dev/null 2>&1
check "$(hfield repo--nobrief state)" "gone" "the entry's own failure (no brief: every host would meet it) still ends it"
check "$(grep '"card": "queue-failed"' "$QJ" | grep -c 'repo--nobrief')" "1" "  with its queue-failed card"
qreset
: > "$T/screen.calls"
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
PH=$(qplists "$HA" | head -1); LH=$(qenv "$PH" DISPATCH_LOG); STUB_NOSTART=1 qfire "$PH" > /dev/null 2>&1
check "$(hfield repo--demo state host_fails)" "queued 1" "a claimed run whose screen starts no claude here: back to queued, counted"
has "$LH" "queued again: the run's screen started no claude" "  said as queued again"
hasnt "$LH" "FAILED: the run's screen started no claude" "  never FAILED"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
PH=$(qplists "$HA" | head -1); LH=$(qenv "$PH" DISPATCH_LOG); lh0=0; [ -f "$LH" ] && lh0=$(wc -c < "$LH" | tr -d ' ')
STUB_RUN=silent qfire "$PH" > /dev/null 2>&1
tail -c +$((lh0 + 1)) "$LH" > "$T/lh-new"
check "$(hfield repo--demo state host_fails session)" "queued 1 " "a claimed run that never started interactively, twice: back to queued under no session, counted (its end removed it before: rabbit-holes-s5)"
has "$T/lh-new" "queued again: never started interactively, twice" "  said as queued again"
hasnt "$T/lh-new" "FAILED: never started interactively" "  never FAILED, which helm would start again"
qreset
# the cap: HOST_FAIL_CAP failures in all, or one on every host eligible for it; each an hour apart (the skip)
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-08-hcap "${QC[@]}" > /dev/null
for i in 1 2 3; do
  HN=$(( $(date +%s) + i * 4000 ))
  DISPATCH_QUEUE_NOW=$HN python3 "$QB" claim "${QC[@]}" > /dev/null
  DISPATCH_QUEUE_NOW=$HN python3 "$QB" refused fleet:repo--hcap --label "$(qget repo--hcap job)" --why "diverged here" --host-failure "${QC[@]}" > "$T/hout"; hrc=$?
  [ "$i" = 2 ] && check "$hrc $(hfield repo--hcap state host_fails)" "0 queued 2" "  a second host failure: still queued, two counted"
done
check "$hrc $(hfield repo--hcap state)" "3 gone" "the third host failure (HOST_FAIL_CAP) ends it, exit 3: it never loops"
has "$T/hout" "removed at the host-failure cap" "  said so"
check "$(grep '"card": "queue-host-failed"' "$QJ" | grep 'repo--hcap' | python3 -c 'import json, sys; print(json.loads(sys.stdin.readline())["why"])')" \
  "failed on its host 3 times (laptop) — last on laptop: diverged here" "  with a queue-host-failed card naming why"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-08-hpin --pin laptop --claim "${QC[@]}" > /dev/null
python3 "$QB" refused fleet:repo--hpin --label "$(qget repo--hpin job)" --why "never started" --host-failure "${QC[@]}" > /dev/null
check "$? $(hfield repo--hpin state)" "3 gone" "an entry pinned here fails on every host eligible for it at its first: ended, never queued for nobody"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-08-hwait --claim "${QC[@]}" > /dev/null
for i in 1 2 3 4; do
  HN=$(( $(date +%s) + i * 4000 ))
  [ "$i" = 1 ] || DISPATCH_QUEUE_NOW=$HN python3 "$QB" claim "${QC[@]}" > /dev/null
  DISPATCH_QUEUE_NOW=$HN python3 "$QB" refused fleet:repo--hwait --label "$(qget repo--hwait job)" --why "the run cap" "${QC[@]}" > /dev/null
done
check "$(hfield repo--hwait state host_fails)" "queued None" "a wait (the cap, memory, a login) is no host failure: four refusals, still queued, none counted"
qreset
# the logbook (helm's helm/logbook-repo): each ending card files an issue through helm's ask, a stand-in gh here
mkdir -p "$(cfg_own helm)"; echo owner/logbook > "$(cfg_own helm/logbook-repo)"
printf '#!/bin/sh\ncat >> "%s"; echo >> "%s"; echo "$*" >> "%s"\ncase "$*" in *GET*) echo "[]";; *) echo "{\\"number\\": 7}";; esac\n' "$T/gh.body" "$T/gh.body" "$T/gh.calls" > "$T/ghapi"
chmod +x "$T/ghapi"; : > "$T/gh.calls"; : > "$T/gh.body"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-08-hlog --pin laptop --claim "${QC[@]}" > /dev/null
ASK_GH_API="$T/ghapi" python3 "$QB" refused fleet:repo--hlog --label "$(qget repo--hlog job)" --why "never started" --host-failure "${QC[@]}" > /dev/null
has "$T/gh.calls" "api --method POST /repos/owner/logbook/issues" "the queue-host-failed card reaches the logbook, not only this host's queue.jsonl"
has "$T/gh.body" '"labels": ["stall"]' "  a stall issue"
check "$(grep '"event": "logbook"' "$QJ" | grep 'repo--hlog' | python3 -c 'import json, sys; e = json.loads(sys.stdin.readline()); print(e["card"], e["issue"])')" "queue-host-failed 7" "  its outcome in queue.jsonl"
: > "$T/gh.calls"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-08-hlog2 --claim "${QC[@]}" > /dev/null
ASK_GH_API="$T/ghapi" python3 "$QB" failed fleet:repo--hlog2 --label "$(qget repo--hlog2 job)" --why "FAILED: no docs/handoff" "${QC[@]}" > /dev/null
has "$T/gh.calls" "api --method POST /repos/owner/logbook/issues" "the queue-failed card reaches it too"
rm -f "$(cfg_own helm/logbook-repo)"; : > "$T/gh.calls"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-08-hlog3 --claim "${QC[@]}" > /dev/null
ASK_GH_API="$T/ghapi" python3 "$QB" failed fleet:repo--hlog3 --label "$(qget repo--hlog3 job)" --why "FAILED: x" "${QC[@]}" > /dev/null
check "$(wc -c < "$T/gh.calls" | tr -d ' ')" "0" "  no logbook key: nothing called"
echo owner/logbook > "$(cfg_own helm/logbook-repo)"; : > "$T/gh.body"
ASK_GH_API="$T/ghapi" qload 'q.logbook_card("queue-failed", "local=acme:open--x", {"repo": "'"$T"'/open", "branch": "claude/laptop/2026-11-08-x"}, "FAILED: no brief")' > /dev/null
check "$(grep -c 'acme\|open--x\|2026-11-08-x' "$T/gh.body"):$(grep -c 'an entry ended on laptop' "$T/gh.body")" "0:1" \
  "  a node-local entry's card names its card and host alone, whatever guarded() says of its repo (a spawn into an open repo, a glob member)"
rm -f "$(cfg_own helm/logbook-repo)"
qreset
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-wait6 "${QC[@]}" > /dev/null
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=1 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$(qget repo--demo state) $(qget repo--wait6 state)" "claimed queued" "item 6: one slot: the run claimed, the other entry waits"
DISPATCH_MAX_RUNS=1 qfire "$(qplists "$HA" | head -1)"
check "$(qget repo--wait6 state)" "claimed" "  the run's end claims what waited for its slot"
qreset

echo "  a full host's pass, the flag lists, a dispatch of a branch claimed here"
for b in f1 f2 f3; do python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-26-$b "${QC[@]}" > /dev/null; done
nr=$(grep -c '"event": "no-room"' "$HA/Library/Logs/claude-weekly/queue.jsonl")
python3 "$QB" claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > /dev/null
check "$(( $(grep -c '"event": "no-room"' "$HA/Library/Logs/claude-weekly/queue.jsonl") - nr )) $(grep '"event": "no-room"' "$HA/Library/Logs/claude-weekly/queue.jsonl" | tail -1 | python3 -c 'import json, sys; print(len(json.loads(sys.stdin.read())["keys"]))')" \
  "1 3" "item 18: a full host's pass: one no-room line naming the three entries, not one each"
check "$(sed -n '/^queue_args() {/,/^}/p' "$B/dispatch" | grep -o -- '--arg=--[a-z-]*' | sed 's/^--arg=//' | grep -v '^--login-pin$' | LC_ALL=C sort -u | tr '\n' ' ' | sed 's/ $//')" \
  "$(qload '" ".join(sorted(set(q.FLAGS) - {"--login-pin", "--resumed"}))')" "item 17: every user flag is carried by queue_args and accepted by FLAGS"
# the other two roads of the same flags: the --on command and the one-shot's plist (which carries the mode
# as DISPATCH_MODE in its environment); a flag FLAGS names that one of them drops is dropped silently there
# --login-pin is the queue's own compatibility marker, injected by enqueue, not a user flag on these roads; so is
# --resumed, which a resume put writes and only a claimed job's fire reads (ask-resume-road S7).
cat > "$T/roads.py" <<'PY'
import importlib.machinery, re, sys
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
src = open(sys.argv[2]).read()
def road(start, end):
    m = re.search(start + r".*?" + end, src, re.S)
    return set(re.findall(r"--[a-z][a-z-]*", m.group(0))) if m else set()
on = road(r'cmd="\$\{skenv# \}', r'cmd="\$cmd --dry-run"')
pl = road(r'args="<string>\$jobbin</string>', r'<string>--priority</string>')
user_flags = set(q.FLAGS) - {"--login-pin", "--login-prefer", "--resumed"}
print("on: %s; plist: %s" % (" ".join(sorted(user_flags - on)) or "-", " ".join(sorted(user_flags - {"--mode"} - pl)) or "-"))
PY
check "$(python3 "$T/roads.py" "$QB" "$B/dispatch")" "on: -; plist: -" "  …and the --on command and the plist carry every one too (the plist's mode in its environment)"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR "${QC[@]}" > /dev/null; python3 "$QB" claim "${QC[@]}" > /dev/null
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "0" "item 20: a dispatch of a branch whose entry is claimed here: exit 0…"
has "$T/out" "is claimed here already (queue entry fleet:repo--demo)" "  …said as such, never 'no room … queued'"
qreset
# --origin through the queue (confidential-reach S5 beside dispatch-queue S1, the rebase's review): a
# confidential origin is a spawn — node-local, never the fleet ref — and the entry carries the scope's
# marker, never the name the run was given. The reviewed seed: S6 refuses one whose seed has no review
QSP="$HA/Library/Caches/run-seed/queue-local/_spawn/repo--spawn.json"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $BR --repo "$T/repo" --on here --headless --origin node > "$T/out" 2>&1
check "$?:$(qtree)" "2:" "an --origin run whose seed carries no review: refused at enqueue (S6), nothing queued"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --on here --headless --origin node > "$T/out" 2>&1
check "$?" "0" "--origin through the queue: queued and claimed here…"
check "$(qtree)" "" "  …never on the fleet ref, though the repo is open…"
check "$(python3 -c 'import json, sys; a = json.load(open(sys.argv[1])).get("args") or []; print(a[a.index("--origin") + 1] if "--origin" in a else "none")' "$QSP" 2>&1)" "$NM" \
  "  …but node-local (queue-local/_spawn/), the entry carrying the scope's marker…"
hasnt "$QSP" '"node"' "  …and never its name"
QP=$(qplists "$HA" | head -1)
# the queue writes its plist with plistlib, one <string> per line: read ProgramArguments, not the text
check "$(python3 -c 'import plistlib, sys; a = plistlib.load(open(sys.argv[1], "rb"))["ProgramArguments"]; print(a[a.index("--origin") + 1] if "--origin" in a else "none")' "$QP")" "$NM" "  the claimed job hands the marker on"
CLAUDE_REPOS_JSON="$T/origin-repos.json" DISPATCH_MAX_RUNS=5 qfire "$QP"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("origin"), d.get("origin_mark"))' "$(ls -t "$HOME/Library/Logs/claude-weekly/run-seed-runs"/*.json | head -1)")" "node $NM" \
  "  and the fired run's record reads it back here: the name and the marker"
check "$(qload 'q.bad_args({"args": ["--origin", "node"]})')" "--origin 'node' does not match its pattern" "  an entry naming a scope is never claimable (bad_args)"
qreset
# a claimed job whose origin no longer reads here (the scope gone from the registry, or torn) hands its
# entry back rather than leaving it claimed with no job and its slot held for the lease
printf '{"repos": {"o": {}}, "scopes": {"pub": {"repos": ["o"]}}}\n' > "$T/origin-gone.json"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 CLAUDE_REPOS_JSON="$T/origin-repos.json" "$B/dispatch" $RB --repo "$T/repo" --on here --headless --origin "$NM" > "$T/out" 2>&1
QP=$(qplists "$HA" | head -1)
check "$(python3 "$T/qget.py" state < "$QSP" 2>&1)" "claimed" "an --origin entry claimed here…"
CLAUDE_REPOS_JSON="$T/origin-gone.json" DISPATCH_MAX_RUNS=5 qfire "$QP" > "$T/out" 2>&1
check "$(python3 "$T/qget.py" state < "$QSP" 2>&1)" "queued" "  …whose job finds the scope gone from the registry: back to queued, never left claimed"
check "$([ -f "$QP" ] && echo kept || echo gone)" "gone" "  its plist removed"
hasnt "$QSP" '"node"' "  the refusal it records names no scope"
check "$(python3 "$QB" reserved "${QC[@]}")" "0" "  and no slot held for it"
qreset

echo "  the third landing review (docs/dispatch-queue-s1-review-3-2026-10-27.md), one case each"
# a harness for the cases that stand a function in: the module loaded, a ctx as dispatch passes it
cat > "$T/q3.py" <<'PY'
import argparse, functools, importlib.machinery, json, sys, time
q = importlib.machinery.SourceFileLoader("dq", sys.argv[1]).load_module()
launchctl, jobbin, case = sys.argv[2], sys.argv[3], sys.argv[4]
ctx = argparse.Namespace(host=None, cap=3, launchctl=launchctl, prefix="org.example.claude", jobbin=jobbin, rch="")
def boom(*a, **k):
    raise q.Torn("torn between the view and the CAS")
def crash(*a, **k):
    raise RuntimeError("a crash")
if case == "torn-do":
    q.Fleet.do = boom
    got = q.claim(ctx)
    print(len(got), len(q.reservations(launchctl)))
elif case == "start-lock":
    q.start_lock = functools.partial(q.start_lock, wait=1)
    got = q.claim(ctx)
    print(len(got), ctx.no_room)
elif case == "headroom":
    n = []
    q.headroom_refuses = lambda: n.append(1)
    q.claim(ctx)
    print(len(n))
elif case == "crash":
    q.cmd_list = crash
    print(q.main(["list"]))
elif case == "dead-crash":
    q.claim_dead = crash
    print(q.main(["enqueue", "--repo", sys.argv[5], "--branch", sys.argv[6], "--cap", "3", "--launchctl", launchctl,
                  "--prefix", "org.example.claude", "--jobbin", jobbin]))
elif case == "down-memo":
    calls = []
    real = q.Fleet.git
    def git(self, *a, **k):
        calls.append(a[0])
        return real(self, *a, **k)
    q.Fleet.git = git
    try:
        q.Fleet(sys.argv[5]).fetch()
    except q.Unreachable:
        pass
    n = len([c for c in calls if c == "fetch"])
    t0 = time.monotonic()
    try:
        q.Fleet(sys.argv[5]).fetch()
        print("fetched")
    except q.Unreachable:
        print(n, len([c for c in calls if c == "fetch"]) - n, "fast" if time.monotonic() - t0 < 1 else "slow")
elif case == "lock-wait":
    f = q.Fleet(sys.argv[5])
    t0 = time.monotonic()
    try:
        with f.locked(wait=1):
            print("taken")
    except q.Unreachable as x:
        print("unreachable", "bounded" if time.monotonic() - t0 < 5 else "unbounded")
PY
q3() { python3 "$T/q3.py" "$QB" "$T/launchctl" "$B/dispatch" "$@"; }
qreset

echo "  item 1: a gated flag twice"
CLAUDE_UNATTENDED=dispatch env -u DISPATCH_LABEL python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-twice1 \
  --arg=--mode --arg=default --arg=--mode --arg=yolo "${QC[@]}" > /dev/null 2>"$T/err"
check "$?" "2" "item 1: --mode default --mode yolo is refused: the gate read the first, the run the last…"
has "$T/err" "--mode given twice" "  …saying which flag"
check "$(qtree)" "" "  and nothing is queued"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-twice1 --arg=--account --arg=auto --arg=--account --arg=acct-x "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "  --account auto --account LABEL too, from anyone: the entry would be unpinned, the run on one host's login"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-twice1 --arg=--priority --arg=force "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "  a carried --priority unlike the entry's: refused (the rank and the run would differ)"
check "$(qload 'q.bad_args({"args": ["--mode", "default", "--mode", "yolo"]})')" "flag --mode given twice" "  an entry written with a flag twice is never claimable (bad_args)"
CLAUDE_UNATTENDED=dispatch env -u DISPATCH_LABEL -u DISPATCH_MODE python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-envmode \
  --arg=--mode --arg=default --env DISPATCH_MODE=yolo "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "  every mode the line names is judged: --mode default beside DISPATCH_MODE=yolo is refused"
qreset

echo "  items 3 and 20: no caller is the fired job by its label"
QL3R=org.example.claude.dispatch.repo.parent.q20261027000000; touch "$T/running.$QL3R"
CLAUDE_UNATTENDED=dispatch DISPATCH_LABEL=$QL3R python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-l3 --priority force "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "item 3: a label launchd reports running (the session's own parent job) still raises nothing: --priority force refused"
CLAUDE_UNATTENDED=dispatch DISPATCH_DEPTH=5 DISPATCH_LABEL=$QL3R python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-l3 --env DISPATCH_DEPTH=1 "${QC[@]}" > /dev/null
check "$("${QGIT[@]}" show refs/regatta/queue:queue/repo--l3.json | python3 -c 'import json, sys; print(json.load(sys.stdin)["env"]["DISPATCH_DEPTH"])')" "6" \
  "item 20: …and the depth is one deeper than the caller's, the label notwithstanding"
rm -f "$T/running.$QL3R"
qreset

echo "  item 2: --cancel of a claimed or waiting entry"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-can2 "${QC[@]}" > /dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null; QJ2=$(qget repo--can2 job)
python3 "$QB" waiting fleet:repo--can2 --label "$QJ2" "${QC[@]}" > /dev/null
check "$(qget repo--can2 state)" "waiting" "a claimed entry whose job waits in after()"
HOME="$HB" python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-10-27-can2 --host buildbox "${QC[@]}" > "$T/out"
has "$T/out" "dispatch claude/laptop/2026-10-27-can2 --cancel there boots its job out" "item 2: --cancel elsewhere names --cancel there, never --end (which ends the run the step waits for)"
: > "$T/calls"
python3 "$QB" cancel --repo "$T/repo" --branch claude/laptop/2026-10-27-can2 "${QC[@]}" > "$T/out"
has "$T/out" "its job $QJ2 booted out before its run started" "  --cancel here takes the entry off and boots its job out"
has "$T/calls" "bootout gui/$(id -u)/$QJ2" "  (launchctl bootout of that job)"
check "$(qtree) $(qplists "$HA" | wc -l | tr -d ' ') $(python3 "$QB" reserved "${QC[@]}")" " 0 0" "  the entry, its plist and its reservation gone"
qreset

echo "  items 4, 7, 15, 19: the slots"
sleep 120 & C4=$!
printf '{"mode":"headless","repo":"%s","topic":"chain4","branch":"claude/laptop/2026-10-27-chain4","pid":%s,"proc_start":"%s","session":"s-c4","started":%s}' \
  "$T/repo" $C4 "$(pst $C4)" "$(date +%s)" > "$RUNS/00000000-000041-repo.chain4.json"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-chain4 --pin laptop --by s-c4 --claim "${QC1[@]}" > "$T/out"
has "$T/out" '"claimed": ["fleet:repo--chain4"]' "cap 1: a live run's pinned --next is claimed"
check "$(python3 "$QB" reserved "${QC[@]}")" "0" \
  "fourth review: its reservation is waiting from the claim, before its job's waiting word: never both counted"
python3 "$QB" waiting fleet:repo--chain4 --label "$(qget repo--chain4 job)" "${QC[@]}" > /dev/null
check "$(python3 "$QB" reserved "${QC[@]}")" "0" "item 4: waiting, its reservation holds no slot while the run it waits for holds one…"
kill $C4 2>/dev/null; wait $C4 2>/dev/null
check "$(python3 "$QB" reserved "${QC[@]}")" "1" "  …and holds it once that run ends"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-other4 --claim "${QC1[@]}" > "$T/out"
has "$T/out" '"claimed": []' "  so the ended run's claim takes nothing: the slot is the waiter's"
check "$(python3 "$QB" reserved --except fleet:repo--chain4 "${QC[@]}")" "0" "  and the waiter's own cap check finds the slot free"
rm_own "$RUNS"/00000000-00004*
check "$(qload '(lambda m: (setattr(m, "live", lambda a, b, c: [("p%d" % i, {"topic": "t%d" % i, "repo": "/r"}) for i in range(8)]), setattr(m, "parked", lambda st: True), setattr(m, "MAX_PARKED", 6), q.busy("'"$T/launchctl"'") - len(q.held("'"$T/launchctl"'")))[3])(q.rc_mod())')" "2" \
  "fourth review: the claim counts parked runs past DISPATCH_MAX_PARKED, as the fire path's dispatch-rc live does"
check "$(qload '(lambda m: (setattr(m, "parked", lambda st: True), setattr(m, "MAX_PARKED", 6), m.counted([("p%d" % i, {}) for i in range(8)]))[2])(q.rc_mod())')" "2" \
  "  one function, dispatch-rc's counted(), for both"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "refuse", "key": "k", "host": "laptop", "at": 9, "why": "cap"}), sorted(e["k"]["refused_by"]))[1])({"k": {"state": "claimed", "host": "laptop", "running_on": "laptop"}})')" "[]" \
  "item 15: a refusal of an entry pinned to this host skips no hour here: no other host may take it"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "refuse", "key": "k", "host": "laptop", "at": 9, "why": "cap"}), sorted(e["k"]["refused_by"]))[1])({"k": {"state": "claimed", "running_on": "laptop"}})')" "['laptop']" \
  "  an unpinned one is skipped here for the hour, as before"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "refuse", "key": "k", "host": "laptop", "at": 9, "why": "cap"}), sorted(e["k"].get("refused_by") or {}), e["k"].get("prefer_off"))[1:])({"k": {"state": "claimed", "running_on": "laptop", "prefer": "", "prefer_asked": "laptop"}})')" "([], None)" \
  "  shared-queue S3's landing review: one a laptop's reroute took to no host skips no hour there, so its next claim retries it"
check "$(qload '(lambda c: (q.ledger_take_next(c, {"prefer": "buildbox", "prefer_asked": "laptop", "args": []}, "laptop", 9), (c.get("host"), c.get("pin_kind"), c.get("prefer"), c.get("prefer_asked")))[1])({"key": "k", "id": "i", "state": "landing", "host": "laptop", "pin_kind": "typed", "pin_why": "a device", "running_on": "laptop"})')" "('laptop', 'typed', '', None)" \
  "  and a --pin laptop ledger run's rerouted --next keeps its typed pin (asked_prefer)"
check "$(qload '(lambda c: (q.ledger_take_next(c, {"prefer": "", "prefer_asked": "laptop", "args": []}, "laptop", 9), (c.get("host"), c.get("prefer")))[1])({"key": "k", "id": "i", "state": "landing", "running_on": "laptop"})')" "(None, '')" \
  "  and a --next rerouted to no host never gets the laptop it ran on back as its preference"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-t7 "${QC[@]}" > /dev/null
check "$(q3 torn-do)" "0 0" "item 7: a Torn from the claim's own CAS: no claim, and its reservation is given back"
check "$(qget repo--t7 state)" "queued" "  the entry left queued"
sleep 120 & L19=$!
mkdir -p "$HA/Library/Caches/run-seed/start.lock"; echo $L19 > "$HA/Library/Caches/run-seed/start.lock/pid"
check "$(q3 start-lock)" "0 the start lock is held" "item 19: a claim counts under dispatch's start lock: held by a starting run, it claims nothing"
check "$(qload '(q.start_lock.__defaults__[0] == q.CLAIM_LOCK_WAIT, q.CLAIM_LOCK_WAIT <= 15)')" "(True, True)" \
  "  claim-start-room: no claim while a run starts here — the claim waits seconds on the lock, not a start's 150 s"
kill $L19 2>/dev/null; wait $L19 2>/dev/null
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--t7 state)" "claimed" "  a dead holder's lock is taken over, as take_lock does"
check "$([ -d "$HA/Library/Caches/run-seed/start.lock" ] && echo held || echo free)" "free" "  and dropped after the claim"
qreset

echo "  items 5, 6, 8, 9, 10: torn, refused, the locale, a crash, a mine that could not tell"
CLAUDE_REPOS_JSON="$T/reg-conf.json" python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-conf5 --claim "${QC[@]}" > /dev/null
CLAUDE_REPOS_JSON="$T/reg-conf.json" python3 "$QB" started local=vault:repo--conf5 --session s5 "${QC[@]}" > /dev/null
blob=$(echo "{not json" | "${QGIT[@]}" hash-object -w --stdin)
"${QGIT[@]}" update-ref refs/regatta/queue "$("${QGIT[@]}" commit-tree "$(printf '040000 tree %s\tqueue\n' "$(printf '100644 blob %s\tx.json\n' "$blob" | "${QGIT[@]}" mktree)" | "${QGIT[@]}" mktree)" -m torn)"
CLAUDE_REPOS_JSON="$T/reg-conf.json" python3 "$QB" has --repo "$T/repo" --branch claude/laptop/2026-10-27-conf5 "${QC[@]}" > /dev/null
check "$?" "3" "item 5: a torn fleet ref: has of a confidential branch still reads its own store (3: its entry)"
CLAUDE_REPOS_JSON="$T/reg-conf.json" python3 "$QB" ended --repo "$T/repo" --branch claude/laptop/2026-10-27-conf5 --session s5 "${QC[@]}" > /dev/null 2>&1
check "$(ls "$HA/Library/Caches/run-seed/queue-local/vault" 2>/dev/null | grep -c conf5)" "0" "  and its run's end removes its node-local entry"
python3 "$QB" has --repo "$T/repo" --branch claude/laptop/2026-10-27-open5 "${QC[@]}" > /dev/null
check "$?" "4" "  an open branch's has, whose store is the torn one: 4"
qreset
printf '#!/bin/sh\nexit 1\n' > "$T/queue.git/hooks/pre-receive"; chmod +x "$T/queue.git/hooks/pre-receive"
DISPATCH_QUEUE_PUT_PAUSE=0 python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-ref6 --claim "${QC[@]}" > /dev/null 2>"$T/err"
check "$?" "6" "item 6: a home that serves fetches and refuses this host's push: tried again, then exit 6, not queued (S14)…"
has "$T/err" "not queued — the queue home refused" "  …said as a refusal, not as no answer"
check "$(ls "$HA/Library/Caches/run-seed/queue/outbox" 2>/dev/null | wc -l | tr -d ' ')" "0" "  the put is taken back out of the outbox"
env -u DISPATCH_LABEL DISPATCH_QUEUE_PUT_PAUSE=0 DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "2" "  through dispatch: refused, exit 2 (S14: no one-shot in its place, which on 2026-11-13/14 never ran)…"
has "$T/out" "is not queued — the queue home refused this Mac's write (above), and nothing is scheduled in its place. End with the WAITING line — the next step waits for a run to end" "  …said, in the cap's waiting words"
check "$(pl | wc -l | tr -d ' ')" "0" "  …no plist"
grep -qF "scheduling it as before, a one-shot" "$T/out"; check "$?" "1" "  never 'scheduling it as before, a one-shot'"
rm -f $(pl); own sess-A
DISPATCH_QUEUE_PUT_PAUSE=0 FIRE=" " DISPATCH_MAX_RUNS=0 nx > "$T/out" 2>&1; check "$?" "2" "fourth review: a --next the queue cannot take, on a full host: refused…"
has "$T/out" "is not queued — the queue home refused this Mac's write (above), and nothing is scheduled in its place. End with the WAITING line — the next step waits for a run to end" "  …before any cap (S14: a refused write schedules nothing), with the waiting words"
check "$(pl | wc -l | tr -d ' ')" "0" "  no one-shot the fire time would refuse and lose"
rm -f "$T/queue.git/hooks/pre-receive" $(pl)
check "$(qload 'q._env()["LC_ALL"]')" "C" "item 8: git runs under LC_ALL=C: its words are classed in English"
qreset
check "$(q3 crash 2>/dev/null)" "5" "item 9: a crash in any verb exits 5, never Python's 1 (dispatch's 'the queue refused it')"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-cd9 "${QC[@]}" > /dev/null; python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(q3 dead-crash "$T/repo" claude/laptop/2026-10-27-cd9 | tail -1)" "0" "  a crash judging a claim dead reads as 'claimed here', exit 0"
qreset
DISPATCH_QUEUE_NOW=never env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "2" "  through dispatch, a crashed enqueue is refused, exit 2…"
has "$T/out" "the queue does not read (dispatch-queue exit 5)" "  …saying so"
check "$(pl | wc -l | tr -d ' ')" "0" "  and no one-shot beside a put it cannot see"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-m10 --claim "${QC[@]}" > /dev/null
P10=$(qplists "$HA" | head -1); L10=$(qenv "$P10" DISPATCH_LOG)
echo "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
qfire "$P10" > /dev/null 2>&1
has "$L10" "queued again: the queue did not read at fire time on laptop (mine exit 4" "item 10: mine could not read at fire time: not run, said…"
check "$(ls "$HA/Library/Caches/run-seed/queue/outbox" 2>/dev/null | wc -l | tr -d ' ')" "1" "  …and its claim handed back, waiting in the outbox"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$QB" claim "${QC[@]}" > /dev/null
check "$(qget repo--m10 state refused_by)" "queued laptop" "  once the home answers, the entry is queued again, never left claimed with no job"
qreset

echo "  items 11, 12, 13, 14, 16, 17, 18: order, bounds, names, the peer, the reason"
# The fire block's own tail, after the last shell launch's exit line.
check "$(sed -n '/^  echo "== exit \$rc at \$(date)"$/,/^} >> "\$log" 2>&1$/p' "$B/dispatch" | awk '/^  echo "== exit /{b=""} {b=b $0 "\n"} END{ORS=""; print b}' | sed 's/^  \[ -n "\$qback" \] || /  /' | grep -E '^  (queue_ended|yolo_launch|queue_claim)' | tr -d ' ' | tr '\n' ' ')" \
  'queue_endedrc yolo_launch"$rc" queue_claim ' "item 11: a run's end writes its word, then hands its landing on, then claims (each but the launch skipped once a host failure handed it back)"
check "$(sed -n '/^run_vendor() {$/,/^}$/p' "$B/dispatch" | awk '/^  queue_ended vendor$/{b=""} {b=b $0 "\n"} END{ORS=""; print b}' | grep -E '^  (queue_ended|yolo_launch|queue_claim)' | tr -d ' ' | tr '\n' ' ')" \
  'queue_endedvendor queue_claim ' "  the vendor road's end writes its record, then claims, and hands no landing on"
check "$(sed -n '/^run_vendor() {$/,/^}$/p' "$B/dispatch" | awk '/^  queue_ended vendor$/{b=""} {b=b $0 "\n"} END{ORS=""; print b}' | grep -oE -- '--(handover|report-end)$' | tr '\n' ' ')" \
  '--handover --report-end ' "  its hand-over runs before its end report, which a queued no-commit landing keeps silent (no-commit-lands)"
grep -q '\[ "\$arc" = 0 \] && launched=1' "$B/dispatch"; check "$?" "0" "  and a landing started leaves the slot to it (queue_claim skips)"
sed -n '/^  if \[ "\$start" = 1 \]; then$/,/^  fi$/p' "$B/dispatch" | grep -q queue_claim
check "$?" "0" "item 17: a --start's end claims too: a slot it held had no end that claimed"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-lk12 "${QC[@]}" > /dev/null
python3 -c 'import fcntl, sys, time; f = open(sys.argv[1], "w"); fcntl.flock(f, fcntl.LOCK_EX); time.sleep(8)' "$HA/Library/Caches/run-seed/queue/clone.lock" & LK=$!
sleep 1
check "$(q3 lock-wait "$T/queue.git")" "unreachable bounded" "item 12: the clone's lock is waited for a bound, then reads as offline"
kill $LK 2>/dev/null; wait $LK 2>/dev/null
check "$(q3 down-memo "$T/no-such.git")" "1 0 fast" "item 13: a home that did not answer is not fetched again in the same process"
check "$(qload 'q.Local("acme corp").name')" "local=acme_corp" "item 14: a scope's queue has one name, its folder's"
python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-10-27-nr17 --claim --cap 0 --launchctl "$T/launchctl" --prefix org.example.claude --jobbin "$B/dispatch" > "$T/out"
has "$T/out" '"no_room": "the run cap (0 of 0 busy on laptop; the run cap is 0: starts are paused here)"' "item 17: an enqueue left queued says why (the cap, or memory)"
qreset
check "$(q3 headroom)" "0" "item 18: an empty queue samples no memory"
qreset

echo "  items 21 and 22: --pin here pins, --on here prefers (S12); a run the queue did not start asks it"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $BR --repo "$T/repo" --pin here --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo state)" "2:" "pin-why: --pin here without --why refuses, queuing nothing"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $BR --repo "$T/repo" --pin here --why "physical: usb key plugged in here" --headless > "$T/out" 2>&1
check "$(qget repo--demo state host prefer pin_why)" "queued laptop  physical: usb key plugged in here" "item 21: a typed --pin here --why is pinned here with pin_why: no other host's claim takes it"
"$B/dispatch" --queue > "$T/qlist" 2>&1
has "$T/qlist" "pinned laptop (physical: usb key plugged in here)" "  dispatch --queue prints pin_why beside pinned <host>"
hasnt "$T/qlist" "pin reason undeclared" "  a declared pin has no audit mark"
HOME="$HB" DISPATCH_QUEUE_NOW=$(( $(date +%s) + 7200 )) python3 "$QB" claim --host buildbox "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--demo state)" "queued" "  …two hours on"
qreset

echo "pin-needs-reason: undeclared root pins prefer, inherited and automatic pins keep their roads"
s12clean
for caller in attended unattended; do
  ( [ "$caller" = attended ] || export REGATTA_UNATTENDED=dispatch
    env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $BR --repo "$T/repo" --pin here --why "physical-extra: not a declared id" --headless > "$T/out" 2>&1 )
  check "$?:$(qget repo--demo state host prefer pin_why)" "0:queued  laptop None" "  $caller: --pin here with a different id demotes to a preference"
  has "$T/out" "accepted reason ids: daemon, physical" "  $caller: the accepted ids are said"
  qreset
done
cp "$(cfg_own wharf-runs/pin-reasons)" "$T/pin-reasons.saved"
rm "$(cfg_own wharf-runs/pin-reasons)"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $BR --repo "$T/repo" --pin here --why "physical: not declared yet" --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo host prefer)" "0: laptop" "  a host with no list demotes every root pin"
has "$T/out" "accepted reason ids: none" "  no list: said with no accepted ids"
qreset
# harness's --on is a session's typed pin (review-1, pick b): `--pin HOST --why "harness: …"`, held where HOST declares
# `harness` (the fixture's buildbox does, laptop does not), else a preference its record says it is
cp "$T/pin-reasons.saved" "$(cfg_own wharf-runs/pin-reasons)"
env -u DISPATCH_LABEL HARNESS_HOST=laptop HARNESS_DISPATCH="$B/dispatch" DISPATCH_MAX_RUNS=0 "$B/harness" run --branch $BR --repo "$T/repo" --on here --json > "$T/harness-pin.json" 2> "$T/err"
check "$?:$(qget repo--demo host prefer)" "0: laptop" "  the harness adapter's --on here, laptop declaring no harness: a preference"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["machine"], d["native"].get("pin_demoted"))' "$T/harness-pin.json")" "laptop True" "  its record names the preferred machine and says the pin was demoted"
has "$T/err" "does not declare \`harness\`" "  the caller is told why"
qreset
env -u DISPATCH_LABEL HARNESS_HOST=laptop HARNESS_DISPATCH="$B/dispatch" DISPATCH_MAX_RUNS=0 "$B/harness" run --branch $BR --repo "$T/repo" --on auto --json > /dev/null 2> "$T/err"
check "$?:$(qget repo--demo state)" "2:" "  harness --on auto names no machine for its record: refused, nothing queued (review-1, finding 5)"
qreset
# The adapter resolves --repo: a symlink back outside the projects root cannot test peer placement.
mkdir -p "$SCHEDULE_PROJECTS"
git clone -q --single-branch --branch "$BR" "$T/repo" "$SCHEDULE_PROJECTS/harness-peer"
git -C "$SCHEDULE_PROJECTS/harness-peer" checkout -q --detach
# dispatch hands over only the lock of the run's own worktree, `.claude/<the worktrees folder>/<topic>` (own_lock_hand);
# the folder's name comes from a variable so this fixture's path reads as no machine path to the publish gate
WTS_DIR=worktrees; HPW="$SCHEDULE_PROJECTS/harness-peer/.claude/$WTS_DIR/demo"
git -C "$SCHEDULE_PROJECTS/harness-peer" worktree add -q "$HPW" "$BR"
HPO="$(git -C "$HPW" rev-parse --absolute-git-dir)/claude/owner.json"
mkdir -p "$(dirname "$HPO")"
printf '{"session": "sess-peer", "branch": "%s", "seen": %s}' "$BR" "$(date +%s)" > "$HPO"
hp_lock() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("session"), bool(d.get("handover")))' "$HPO"; }
: > "$T/ssh.calls"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-peer HARNESS_HOST=laptop HARNESS_DISPATCH="$B/dispatch" "$B/harness" run --branch $BR --repo "$SCHEDULE_PROJECTS/harness-peer" --on buildbox --json > "$T/harness-pin.json" 2> "$T/err"
check "$?" "0" "  the harness adapter binds a peer that declares harness"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["machine"], d["native"].get("pin_demoted"))' "$T/harness-pin.json")" "buildbox None" "  its peer record names the pinned machine"
# a run now with a queue home here: the pin goes on the queue for buildbox (handback-host-queue), no ssh road
check "$(qget harness-peer--demo state host pin_kind pin_why)" "queued buildbox typed harness: the run record names this host" "  put on the queue pinned to buildbox, with its declared reason"
check "$(wc -l < "$T/ssh.calls" | tr -d ' ')" "0" "  no ssh call: buildbox claims it from the queue, asleep or awake"
hasnt "$T/err" "demoted to --on" "  …and is never demoted"
check "$(hp_lock)" "sess-peer False" "  peer harness placement leaves the caller's local worktree lock unhanded"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-peer \
  "$B/dispatch" $BR --repo "$SCHEDULE_PROJECTS/harness-peer" --pin buildbox --why "harness: the run record names this host" --fallback here > "$T/out" 2>&1
check "$?:$(hp_lock)" "0:sess-peer False" "  a declared peer pin with fallback restores the local lock after peer success"
has "$T/out" "lock handed over: this session's lock on " "  fallback makes the local handover before the peer call"
has "$T/out" "lock taken back: the run is pinned to buildbox, never here" "  peer success restores it with the pin's reason"
# The owner forces a new pin by declaring it first; no agent-set bypass flag or environment word.
printf 'LAPTOP: store local test store\n' > "$(cfg_own wharf-runs/pin-reasons)"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $BR --repo "$T/repo" --pin here --why "store: a new host-local need" --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo host prefer pin_why)" "0:laptop  store: a new host-local need" "  owner: adding a reason first forces the new pin, host names case-blind"
qreset
printf 'laptop:\nstore\nlocal\ntest\nstore\n' > "$(cfg_own wharf-runs/pin-reasons)"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $BR --repo "$T/repo" --pin here --why "store: split config words" --headless > "$T/out" 2>&1
check "$(qget repo--demo host pin_why)" "laptop store: split config words" "  overlay config split one word per line still declares the reason"
qreset
# review-1, finding 4: the core's reader cuts a note and splits at a word ending in `:`; each form still declares
for form in 'laptop:store (the local store)' 'laptop:store # the local store' 'laptop:store' 'laptop:store LAN: the local store'; do
  printf '%s\n' "$form" > "$(cfg_own wharf-runs/pin-reasons)"
  pcout=$(python3 "$QB" pin-check --pin laptop --why "store: the db"); pcrc=$?
  check "$pcrc:$pcout" "0:store" "  [$form] declares store for laptop"
done
# review-1, pick a: a module's own declaration (shakedown's settings/pin-reasons.json) holds on any host, only for the
# branches its pattern takes, and only that module's id; the owner's map declares nothing here
: > "$(cfg_own wharf-runs/pin-reasons)"
CANB=claude/shakedown/2026-12-15-canary-2-r7
pcout=$(python3 "$QB" pin-check --pin buildbox-agent-codex --why "canary: test the owner's listed builder row" --branch $CANB); pcrc=$?
check "$pcrc:$pcout" "0:canary" "  a canary branch's canary reason is declared by its module, with no host line"
pcout=$(python3 "$QB" pin-check --pin buildbox-agent-codex --why "canary: borrowed" --branch $BR); pcrc=$?
check "$pcrc" "3" "  the same reason on another branch: demoted"
printf '%s\n' "$pcout" > "$T/pc.out"
has "$T/pc.out" "accepted reason ids: none" "  …its accepted ids leave out a module id its branch does not take"
python3 "$QB" enqueue --repo "$T/repo" --branch $CANB --pin buildbox --why "canary: a listed row" --by sess-A "${QC[@]}" >/dev/null
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --pin laptop --why "pinned from the board" --by sess-A "${QC[@]}" >/dev/null
"$B/dispatch" --queue --all --json > "$T/qlist.json"
check "$(python3 -c 'import json, sys; print(sorted(e["pin_reason_undeclared"] for e in json.load(open(sys.argv[1]))["entries"]))' "$T/qlist.json")" "[False, False]" \
  "  the audit reads a module-declared canary pin and the owner's board pin as no undeclared pins (review-1, finding 11)"
qreset
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $BR --repo "$T/repo" --pin here --why "canary: borrowed by a session" --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo host prefer)" "0: laptop" "  dispatch hands its branch to the check: a canary reason on a non-canary branch demotes"
qreset
printf '\377' > "$(cfg_own wharf-runs/pin-reasons)"
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $BR --repo "$T/repo" --pin here --why "store: unread config" --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo host prefer)" "0: laptop" "  an unreadable list grants no root pin"
qreset
cp "$T/pin-reasons.saved" "$(cfg_own wharf-runs/pin-reasons)"
# A pre-existing typed pin can have no declared reason. Listing it must never rewrite it.
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --pin laptop --why "legacy local need" --by sess-A "${QC[@]}" >/dev/null
"$B/dispatch" --queue --all > "$T/qlist" 2>&1
has "$T/qlist" "pin reason undeclared (wharf-runs/pin-reasons)" "  today's undeclared typed pins get a queue mark"
"$B/dispatch" --queue --all --json > "$T/qlist.json"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["entries"][0]["pin_reason_undeclared"])' "$T/qlist.json")" "True" "  the queue JSON exposes the same mark"
check "$(qget repo--step host pin_why)" "laptop legacy local need" "  listing leaves the old pin untouched"
own sess-A
FIRE=" " DISPATCH_MAX_RUNS=0 nx > "$T/out" 2>&1
check "$?:$(qget repo--step host pin_why)" "0:laptop legacy local need" "  --next keeps an inherited typed pin and its reason without rejudging it"
hasnt "$T/out" "demoted to --on" "  the inherited --next prints no demotion"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --pin laptop --why "legacy local need" --by sess-A "${QC[@]}" >/dev/null
CLAUDE_CODE_SESSION_ID=sess-A env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --pin here --why "legacy local need" --headless > "$T/out" 2>&1
check "$?:$(qget repo--step host prefer pin_kind pin_why)" "0: laptop  None" "  a demoted root put cannot recover the same session old undeclared typed pin"
qreset
python3 - "$QB" > "$T/pin-reducer" <<'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("pin_reducer", sys.argv[1])
q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
sys.modules[loader.name] = q
loader.exec_module(q)
for state, replace in (("queued", False), ("running", False), ("running", True), ("claimed", True), ("waiting", True)):
    for demoted in (False, True):
        cur = dict(id="old", branch="b", repo="r", state=state, host="laptop", pin_kind="typed",
                   pin_why="legacy need", by="s", session="s", running_on="laptop", queued_at=1)
        new = dict(id="new", branch="b", repo="r", state="queued", host="", prefer="laptop",
                   pin_kind="", by="s", **{"from": "laptop"}, queued_at=2)
        entries = {"k": cur}
        result = q.apply_op(entries, dict(op="put", key="k", entry=new, guard="s", replace=replace, pin_demoted=demoted))
        assert result == (True, "replaced"), (state, replace, result)
        got = entries["k"]
        assert got["host"] == ("" if demoted else "laptop"), (state, replace, demoted, got)
        assert got.get("pin_why") == (None if demoted else "legacy need"), got
        assert got.get("pin_kind") == ("" if demoted else "typed"), got
        if demoted:
            assert got.get("prefer") == "laptop", got
        assert "pin_demoted" not in got, got
print("passed")
PY
check "$?:$(cat "$T/pin-reducer")" "0:passed" "  queued, running and replaced live entries honor demotion; unmarked inherited pins still survive"
echo "seed-lock-handover: the queue's road marks the caller's own lock too, and a put the queue refuses takes it back"
printf '{"session": "sess-Q", "branch": "%s", "seen": %s}' $NB "$(date +%s)" > "$O"
qlock() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("session"), bool(d.get("handover")))' "$O"; }
CLAUDE_CODE_SESSION_ID=sess-Q env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --pin here --why "physical: seeded here" --headless > "$T/out" 2>&1
check "$?:$(qget repo--step state host pin_kind)" "0:queued laptop typed" "a plain --pin here put with a declared reason, queued with no room, still pinned (review-1, finding 16)…"
check "$(qlock)" "sess-Q True" "  …marks the putting session's lock on the branch's worktree handed over"
has "$T/out" "lock handed over: this session's lock on " "  …said"
qreset
printf '{"session": "sess-Q", "branch": "%s", "seen": %s}' $NB "$(date +%s)" > "$O"
DISPATCH_QUEUE_NOW=never CLAUDE_CODE_SESSION_ID=sess-Q env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $NB --repo "$T/repo" --pin here --why "physical: seeded here" --headless > "$T/out" 2>&1
check "$?" "2" "a crashed enqueue, which cannot tell whether the entry was put…"
check "$(qlock)" "sess-Q True" "  …keeps the mark: a run the queue may hold must not meet the unmarked lock (round 1's review)"
hasnt "$T/out" "lock taken back" "  …nor says it took it back"
qreset; rm -f "$O"
echo "S12: --on here is a preference — this host first, another host once the grace passes or this host finds no room"
s12clean
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 DISPATCH_NEXT_WAIT=1 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$(qget repo--demo state claimed_by host prefer)" "claimed laptop  laptop" "--on here with room: enqueued unpinned, preferring this host, and claimed here first"
qreset
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo state host prefer)" "0:queued  laptop" "--on here on a full host: queued, unpinned, preferring this host…"
check "$([ "$(qget repo--demo prefer_off)" != None ] && echo released)" "released" "  …and released by this host's own claim, which found no room"
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--demo state claimed_by)" "claimed buildbox" "  another host with room claims it at once"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --prefer laptop --typed "${QC[@]}" > /dev/null
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--demo state)" "queued" "preferring a host that has not answered yet: another host waits…"
HOME="$HB" DISPATCH_QUEUE_NOW=$(( $(date +%s) + 660 )) python3 "$QB" claim --host buildbox "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--demo state claimed_by)" "claimed buildbox" "  …and claims it once the grace (a sweep) has passed"
qreset
env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" > /dev/null 2>&1; P22=$(pl); PL22=$(basename "$P22" .plist)
HOME="$HB" python3 "$QB" enqueue --repo "$T/repo" --branch $BR --host buildbox "${QC[@]}" > /dev/null
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" > /dev/null
HOME="$HB" python3 "$QB" started fleet:repo--demo --session s22 --host buildbox "${QC[@]}" > /dev/null
: > "$T/claude.calls"
DISPATCH_LOG="$HA/q22.log" DISPATCH_LABEL=$PL22 "$B/dispatch" $BR --repo "$T/repo" --headless
has "$HA/q22.log" "FAILED: $BR is running on buildbox through the queue (fleet:repo--demo) — one branch, one host" "item 22: a one-shot fired while its branch runs on another host through the queue: refused (S3: its fire-time enqueue says so)"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  no session"
rm -f "$P22"
qreset

echo "S3, the caller's contract (docs/dispatch-queue-contract-2026-10-25.md): dispatch, hand off, close; wait only with a reason"
# the caller's own branch, queued: its session is handed off (common.handed_off, as --on does), so its run ends
rm_own "$HO"
(cd "$W" && CLAUDE_CODE_SESSION_ID=sess-H env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --on here --headless > "$T/out" 2>&1)
check "$?" "0" "a run of the caller's own branch on a full host: queued, exit 0"
has "$T/out" "SESSION IS WAITING FOR SOMETHING — queued $NB (normal); the next step waits for a run to end; the skipper finishes it" "  the one closing line"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["to"], d["what"], d["target"])' "$HO/sess-H.json" 2>/dev/null)" "queue dispatch $NB" \
  "  its session handed off to the queue (left_behind ends its run, tidy-soon its window)"
qreset
# --wait: the caller waits with a reason, named in the entry, and is told the one way to wait
rm_own "$HO"
(cd "$W" && CLAUDE_CODE_SESSION_ID=sess-W env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --on here --headless --wait "the review reads its output" > "$T/out" 2>&1)
check "$?" "0" "--wait REASON: queued, exit 0…"
has "$T/out" "waiting (the review reads its output): \`dispatch --watch fleet:repo--step [--for MIN]\`" "  …naming dispatch --watch, the one way to wait"
grep -qF "end your turn on this line" "$T/out"; check "$?" "1" "  no closing line: this session waits"
check "$(qget repo--step waiter)" "the review reads its output" "  the waiter named in the entry"
check "$([ -f "$HO/sess-W.json" ] && echo handed || echo kept)" "kept" "  and its session not handed off"
# --watch: each state, never a dispatch; 0 at running, 1 once --for passes, 3 once gone, 2 a refusal
env -u DISPATCH_LABEL "$B/dispatch" --watch fleet:repo--step --for 0 > "$T/out" 2>&1
check "$?" "1" "--watch of a queued entry, --for 0: one read, exit 1 (S3's second review: 2 is a refusal's)…"
has "$T/out" "fleet:repo--step: queued" "  …printing its state"
has "$T/out" "it stays in the queue" "  …and that it stays queued"
# an entry another host may claim: the --wait one above prefers this host (a typed --on here, S12), and a
# watch with no --for on an entry nobody claims never ends (--for 1 bounds the case, never the suite)
qreset; python3 "$QB" enqueue --repo "$T/repo" --branch $NB "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" started fleet:repo--step --session s-w --host buildbox "${QC[@]}" >/dev/null
env -u DISPATCH_LABEL "$B/dispatch" --watch fleet:repo--step --for 1 > "$T/out" 2>&1
check "$?" "0" "  a running entry: exit 0 at once"
has "$T/out" "fleet:repo--step: running on buildbox" "  …saying where"
env -u DISPATCH_LABEL "$B/dispatch" --watch fleet:repo--nothing --for 0 > "$T/out" 2>&1
check "$?" "3" "  an entry that is gone (ran and ended, failed, cancelled): exit 3"
env -u DISPATCH_LABEL "$B/dispatch" --watch nokey --for 0 > /dev/null 2>&1
check "$?" "2" "  a refusal (no STORE:KEY): exit 2, apart from --for's 1"
check "$(sed -n '/^def watch_read/,/^# ---- the jobs/p' "$B/dispatch-queue" | grep -cE '\.do\(|claim\(|enqueue|outbox_add')" "0" \
  "  watch never writes: no do(), claim(), enqueue or outbox in it"
# --replace: a running entry elsewhere, queued behind it there; refused without
CLAUDE_CODE_SESSION_ID=sess-R env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $NB --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "2" "a run of a branch running on another host, no --replace: refused (one branch, one host)…"
has "$T/out" "--replace queues this step behind it there" "  …naming --replace (a typed --on here is a preference: the step may start there, S12)"
CLAUDE_CODE_SESSION_ID=sess-R env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $NB --repo "$T/repo" --pin here --why "daemon: local daemon" --headless > "$T/out" 2>&1
has "$T/out" "--replace queues this step behind it here, to start once it ends there" "  with --pin here: behind it here, which the pin keeps"
CLAUDE_UNATTENDED=dispatch CLAUDE_CODE_SESSION_ID=sess-R env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $NB --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "2" "  an unattended caller: refused the same (S3's third landing review, item 6)…"
grep -q -- "--replace" "$T/out"; check "$?" "1" "  …never offered --replace, which it is refused"
has "$T/out" "one branch, one host" "  …the busy refusal itself, not an earlier one"
CLAUDE_CODE_SESSION_ID=sess-R env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $NB --repo "$T/repo" --on here --headless --replace > "$T/out" 2>&1
check "$?" "0" "  with --replace: exit 0…"
check "$(qget repo--step state host prefer running_on by)" "queued  laptop buildbox sess-R" \
  "  …the step queued behind the run (running_on kept), preferring this Mac as the typed --on here asks (S12)"
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" > /dev/null 2>&1; python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--step state)" "queued" "  no claim takes it while the run there is live, within the grace: not there (its preference here), not here (one branch, one host)"
HOME="$HB" DISPATCH_QUEUE_NOW=$(( $(date +%s) + 7200 )) python3 "$QB" claim --host buildbox "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--step state)" "queued" "  past a grace counted from the put, still not the run's own host: the grace starts when the run ends (the S12 finish review)"
qreset; python3 "$QB" enqueue --repo "$T/repo" --branch $NB "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" started fleet:repo--step --session s-w --host buildbox "${QC[@]}" >/dev/null
CLAUDE_CODE_SESSION_ID=sess-R env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $NB --repo "$T/repo" --pin here --why "daemon: local daemon" --headless --replace > /dev/null 2>&1
check "$(qget repo--step state host prefer running_on pin_why)" "queued laptop  buildbox daemon: local daemon" "  --pin here --replace over a running entry there: pinned here with pin_why, behind it (S3's second review, item 4)"
qreset; python3 "$QB" enqueue --repo "$T/repo" --branch $NB "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" claim --host buildbox "${QC[@]}" >/dev/null
HOME="$HB" python3 "$QB" started fleet:repo--step --session s-w --host buildbox "${QC[@]}" >/dev/null
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-R2 --replace "${QC[@]}" > /dev/null
check "$(qget repo--step state host prefer running_on by)" "queued  buildbox buildbox sess-R2" "  an unpinned --replace: held on the host it runs on while the run lives, preferring it after (S12: no pin)"
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-R3 --replace --arg=--account --arg=acct-x "${QC[@]}" > /dev/null
check "$(qget repo--step host account by)" " acct-x sess-R3" "  a named login adds no host pin when replacing a step"
qreset
# another live session's queued entry: refused without --replace
p=s3live; mkdir -p "$HOME/.claude/sessions"; printf '{"pid": %s, "sessionId": "sess-live"}' "$$" > "$HOME/.claude/sessions/$p.json"
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-live "${QC[@]}" > /dev/null
check "$(qget repo--step state by)" "queued sess-live" "a live session's step, queued"
CLAUDE_CODE_SESSION_ID=sess-O env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "2" "  another session's dispatch of it: refused…"
has "$T/out" "is queued by session sess-liv (queue entry fleet:repo--step)" "  …naming whose it is"
has "$T/out" "--replace takes it over" "  …and --replace"
CLAUDE_CODE_SESSION_ID=sess-O env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --on here --headless --replace > /dev/null 2>&1
check "$(qget repo--step state by)" "queued sess-O" "  with --replace: taken over"
rm -f "$HOME/.claude/sessions/$p.json"
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-dead "${QC[@]}" > /dev/null
CLAUDE_CODE_SESSION_ID=sess-O env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --on here --headless > /dev/null 2>&1
check "$(qget repo--step state by)" "queued sess-O" "  a gone session's queued entry is replaced without it, as before"
qreset
# dispatch-keep-note: a queued build's --note (the answer `ask answer` queued a fresh run with) outlives a re-put that
# brings none, and the put's own --note is the newer word
OB=claude/laptop/2026-10-04-other
qnote() { "${QGIT[@]}" show "refs/regatta/queue:queue/$1.json" 2>/dev/null | python3 -c 'import json, sys
a = json.load(sys.stdin).get("args") or []
print("|".join(a[i + 1] for i in range(len(a) - 1) if a[i] == "--note") or "-", (a[a.index("--priority") + 1] if "--priority" in a else "normal"))' 2>/dev/null; }
CLAUDE_CODE_SESSION_ID=sess-K env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --headless --note "the answer: D2 is A" > "$T/out" 2>&1
check "$?:$(qnote repo--step)" "0:the answer: D2 is A normal" "a queued build carries its --note"
python3 "$QB" enqueue --repo "$T/repo" --branch $OB --by sess-K --arg=--note "--arg=other's own" "${QC[@]}" > /dev/null
CLAUDE_CODE_SESSION_ID=sess-K env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --headless > "$T/out" 2>&1
check "$?:$(qget repo--step state):$(qnote repo--step)" "0:queued:the answer: D2 is A normal" "  a plain re-dispatch without --note replaces the entry and keeps its note, once"
CLAUDE_CODE_SESSION_ID=sess-K env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --headless --priority high > "$T/out" 2>&1
check "$?:$(qnote repo--step)" "0:the answer: D2 is A high" "  a --priority high re-dispatch: raised, the note kept"
CLAUDE_CODE_SESSION_ID=sess-K2 env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --headless --replace > "$T/out" 2>&1
check "$?:$(qget repo--step by):$(qnote repo--step)" "0:sess-K2:the answer: D2 is A normal" "  --replace by another session: its word on the step and its rank (S4's rule), the note kept as \`after\` is"
CLAUDE_CODE_SESSION_ID=sess-K2 env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --headless --note "a newer word" > "$T/out" 2>&1
check "$?:$(qnote repo--step)" "0:a newer word normal" "  a re-dispatch with its own --note replaces the old one"
check "$(qnote repo--other)" "other's own normal" "  another branch's queued entry is untouched by every put of this one"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "args": ["--yolo"]}}), e["k"]["args"], q.bad_args(e["k"]))[1:])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "args": ["--note", "--note"]}})')" "(['--yolo', '--note', '--note'], None)" \
  "  read in pairs (a note reading --note is a note), appended once behind the put's own flags, an entry the claim passes"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "args": ["--note", "--yolo"]}}), e["k"]["args"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "args": ["--note", "old"]}})')" "['--note', '--yolo']" \
  "  a put whose own note reads --yolo keeps it, never taken for the flag"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "by": "s1", "from": "laptop", "args": []}}), e["k"]["args"])[1])({"k": {"state": "running", "id": "A", "branch": "b", "repo": "r", "session": "s1", "running_on": "laptop", "args": ["--note", "read already"]}})')" "[]" \
  "  a running entry's note is its run's, read already: its own --next queues none"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "args": []}}), e["k"]["args"])[1])({"k": {"state": "ended", "id": "A", "branch": "b", "repo": "r", "args": ["--note", "spent"]}})')" "[]" \
  "  an ended entry's note is spent: the put after it carries none"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "args": ["--headless"]}}), e["k"]["args"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "args": ["--note", "x" * 4001]}})')" "['--headless']" \
  "  a stored note past the claim's pattern (written by hand) is not carried into a clean put"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "confined": True, "args": []}}), e["k"]["args"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "confined": True, "args": ["--note", "unreviewed"]}})')" "[]" \
  "  none into a confined entry without note_free (a node's queue, an older version's op): its claim refuses a note from inside the scope"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "note_free": True, "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "confined": True, "args": ["--priority", "high"]}}), e["k"]["args"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "confined": True, "args": ["--note", "answer"]}})')" "['--priority', 'high', '--note', 'answer']" \
  "  a _spawn entry's (confined, note_free): no gate reads a note there, so a spawn's resumed answer is kept"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "note_free": True, "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "confined": True, "spawn": True, "args": []}}), e["k"]["args"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "confined": True, "args": ["--note", "from inside"]}})')" "[]" \
  "  never from a non-spawn entry into a spawn: a note put inside the scope, judged by no gate, would reach an open run"
check "$(qload '[(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "args": []}}), e["k"]["args"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "env": v, "args": ["--note", "x"]}}) for v in (["a"], "X=1")]')" "[[], []]" \
  "  an old entry bad_args cannot read (a hand-written env): replaced, as on main, never raised on or carried"
check "$(qload '[(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "args": v}}), e["k"]["args"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "args": ["--note", "x"]}}) for v in (5, "ab")]')" "[5, 'ab']" \
  "  a put whose args are no list: stored as given, as on main, no note added"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "replace": True, "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "by": "s2", "host": "", "args": []}}), e["k"]["host"], e["k"]["args"])[1:])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "by": "s1", "host": "host-a", "pin_kind": "typed", "args": ["--note", "guarded"]}})')" "('', [])" \
  "  none past a typed pin the put moved: a guarded resume's note names that host's worktree"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "replace": True, "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "by": "s2", "host": "host-a", "pin_kind": "typed", "args": []}}), e["k"]["args"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "by": "s1", "host": "host-a", "pin_kind": "typed", "args": ["--note", "guarded"]}})')" "['--note', 'guarded']" \
  "  …and kept where the put pins the same host"
check "$(qload '[(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "args": []}}), e["k"]["args"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "args": v}}) for v in (5, ["--note", 7], [["x"]])]')" "[[], [], []]" \
  "  a hand-written args that is no list of strings is replaced, as on main, never raised on or carried"
check "$(qload '(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "args": []}}), e["k"]["args"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "args": ["--note", "old", "--note", "new"]}})')" "[]" \
  "  an entry the claim refuses (a doubled --note): neither note carried into a clean put"
check "$(qload '[(lambda e: (q.apply_op(e, {"op": "put", "key": "k", "entry": {"id": "B", "branch": "b", "repo": "r", "queued_at": 1, "by": "s2", "host": "", "args": []}}), e["k"]["id"])[1])({"k": {"state": "queued", "id": "A", "branch": "b", "repo": "r", "by": "s1", "pin_kind": "typed", "host": h, "args": ["--note", "x"]}}) for h in (5, ["h"])]')" "['B', 'B']" \
  "  a typed entry whose host is no string is replaced, as on main, never raised on"
qreset
# S3's landing review, item 5: a session live only in an Orca profile's own registry (no accounts.json row) is live
OD="$HA/Library/Application Support/orca"; OP="$OD/claude-profiles/prof-q/home"; OP="$OP/sessions"; mkdir -p "$OP"
p=s3orca; printf '{"pid": %s, "sessionId": "sess-orca"}' "$$" > "$OP/$p.json"
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-orca "${QC[@]}" > /dev/null
CLAUDE_CODE_SESSION_ID=sess-O env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?" "2" "item 5 (S3 review): an Orca profile's live session's queued step, another session's dispatch: refused…"
check "$(qget repo--step state by)" "queued sess-orca" "  …its entry kept"
rm -rf "$OD"
qreset
# S3's landing review, item 12: --replace is the owner's yes; an unattended caller is refused it, both roads
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-dead "${QC[@]}" > /dev/null
CLAUDE_UNATTENDED=dispatch CLAUDE_CODE_SESSION_ID=sess-O env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --on here --headless --replace > "$T/out" 2>&1
check "$?" "2" "item 12 (S3 review): an unattended caller's --replace: refused…"
has "$T/out" "an unattended caller is refused it: end with the WAITING line — the next step waits for a run to end" "  …in the cap's waiting words"
CLAUDE_UNATTENDED=dispatch env -u DISPATCH_LABEL python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-U --replace "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "  dispatch-queue enqueue --replace under CLAUDE_UNATTENDED: refused too"
check "$(qget repo--step by)" "sess-dead" "  the entry untouched"
qreset
# a named login whose sign-in here ends within login_min_left (lighthouse's login end) at fire time: queued again for
# another host, which signs it in on its own date, never failed
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --arg=--account --arg=acct-x --claim "${QC[@]}" > /dev/null
QP4=$(qplists "$HA" | head -1); QL4=$(qenv "$QP4" DISPATCH_LOG); : > "$QL4"
(export DISPATCH_ACCOUNT="$T/acct" STUB_LIMITS=ending; qfire "$QP4")
check "$(qget repo--demo state account)" "queued acct-x" "a named login near its end at fire time: queued again with its login…"
has "$QL4" "queued again: --account acct-x: login ends in 3 h" "  …said with why"
grep -q "^FAILED" "$QL4"; check "$?" "1" "  no FAILED line"
qreset
# the first S1 review's open item 4: a named login past its limits at fire time is requeued, never failed
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --arg=--account --arg=acct-x --claim "${QC[@]}" > /dev/null
QP4=$(qplists "$HA" | head -1); QL4=$(qenv "$QP4" DISPATCH_LOG); : > "$QL4"   # the day's log of $BR: earlier runs' FAILED lines
(export DISPATCH_ACCOUNT="$T/acct" STUB_LIMITS=short; qfire "$QP4")
check "$(qget repo--demo state host account)" "queued  acct-x" "item 4: a named login short at fire time: queued with its login and no host pin…"
has "$QL4" "queued again: --account acct-x: week 95% over its 90% ceiling" "  …said with why"
grep -q "^FAILED" "$QL4"; check "$?" "1" "  no FAILED line"
# S3's landing review, item 4: pinned here, it still takes the hour's skip — or this Mac re-claims it at every
# sweep until the login resets, and the same refusal starves the rest of the queue
check "$(qget repo--demo refused_by)" "laptop" "item 4 (S3 review): the refusal skips it here an hour, pinned here or not…"
python3 "$QB" claim "${QC[@]}" >/dev/null
check "$(qget repo--demo state)" "queued" "  …so the next claim here leaves it queued"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --arg=--account --arg=acct-x --claim "${QC[@]}" > /dev/null
QP4=$(qplists "$HA" | head -1); QL4=$(qenv "$QP4" DISPATCH_LOG); : > "$QL4"   # the day's log of $BR: earlier runs' FAILED lines
(export DISPATCH_ACCOUNT="$T/acct" STUB_LIMITS=denied; qfire "$QP4")
check "$(qtree)" "" "  a login the repo is routed off still fails it: a requeue would fail the same way"
has "$QL4" "FAILED: --account acct-x: repo is own's: it runs on acct-a only (tenants)" "  …FAILED, as before"
qreset

echo "S3's second landing review (docs/dispatch-queue-s3-review-2026-10-28.md): a case per fix"
# item 1: a queued run carries --model and --effort only when given; the claimed job's brief decides the rest
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null; P=$(pl); rm -f "$P"
DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$HA/q1.log" DISPATCH_LABEL=$PASTL "$B/dispatch" $BR --repo "$T/repo" --headless
check "$(qget repo--demo args | grep -cE -- '--(model|effort)')" "0" \
  "item 1: a one-shot's fire-time entry carries no --model or --effort it was not given (tier_run decides at the claim)"
qreset
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $BR --repo "$T/repo" --on here --headless --model-why "test: exercise explicit model routing" --model sonnet > /dev/null 2>&1
check "$(qget repo--demo args | grep -c -- "'--model', 'sonnet'"):$(qget repo--demo args | grep -c -- '--effort')" "1:0" \
  "  a given --model rides alone; the effort it was not given stays the brief's"
qreset

# item 3: another session's queued step is judged inside the put's CAS round. This host's put waits in its
# outbox (the home away) while another host queues the step for a live session; its replay meets that entry
# and drops — judged before the round, from this host's view, it passed and took the other session's step
python3 "$QB" list "${QC[@]}" > /dev/null 2>&1
echo "$T/no-such.git" > "$(cfg_own wharf-runs/queue-repo)"
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-C "${QC[@]}" > "$T/out" 2>&1
has "$T/out" '"offline": "' "item 3: this host's put waits in its outbox…"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
HOME="$HB" python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-A --host buildbox --pin buildbox "${QC[@]}" > /dev/null
check "$(qget repo--step by from)" "sess-A buildbox" "  …while another host queues the step for its session, racing it"
python3 "$QB" has --repo "$T/repo" --branch $NB "${QC[@]}" > /dev/null 2>&1   # any call here flushes the outbox
# queue-no-eat S3 (R15): the dropped put is kept beside the outbox (kept/), never replayed again, never deleted
check "$(qget repo--step by):$(ls "$HA/Library/Caches/run-seed/queue/outbox"/*.json 2>/dev/null | wc -l | tr -d ' '):$(ls "$HA/Library/Caches/run-seed/queue/outbox/kept"/*.json 2>/dev/null | wc -l | tr -d ' ')" "sess-A:0:1" \
  "  the replayed put meets that entry in its CAS round and is dropped: the other session's waiter stays, the put kept aside"
check "$(grep '"card": "queue-dropped"' "$HA/Library/Logs/claude-weekly/queue.jsonl" 2>/dev/null | grep -c 'session sess-C')" "1" \
  "  …and a queue-dropped card names the put's session: its caller ended on \"queued\" (S3's third landing review, item 6)"
qreset

# item 6: a waiter put from another host is live by that host's word (by_seen) or a bounded age, never for good.
# buildbox's put pins laptop, which its config must name (a pin to another host is judged at the put: handback-host-
# queue); a feature line names it, as a host that claims from the ref with no ssh alias there
printf 'laptop:feat-a\n' > "$(cfg_own wharf-runs/features)"
DISPATCH_QUEUE_NOW=$(( $(date +%s) - 7200 )) HOME="$HB" python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-F --host buildbox --pin laptop "${QC[@]}" > /dev/null
check "$?:$(qget repo--step by)" "0:sess-F" "item 6: buildbox's put pinned to laptop is taken"
CLAUDE_CODE_SESSION_ID=sess-O env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --on here --headless > /dev/null 2>&1
check "$?:$(qget repo--step by)" "0:sess-O" "item 6: another host's waiter silent two hours: its queued step is taken over without --replace"
qreset
DISPATCH_QUEUE_NOW=$(( $(date +%s) - 1500 )) HOME="$HB" python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-F --host buildbox --pin laptop "${QC[@]}" > /dev/null
check "$?:$(qget repo--step by)" "0:sess-F" "  a second one, 25 min ago, taken too"
CLAUDE_CODE_SESSION_ID=sess-O env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --on here --headless > /dev/null 2>&1
check "$?:$(qget repo--step by)" "2:sess-F" "  one put there 25 min ago: live, refused without --replace"
mkdir -p "$HB/.claude/sessions"; p=s3far; printf '{"pid": %s, "sessionId": "sess-F"}' "$$" > "$HB/.claude/sessions/$p.json"
HOME="$HB" python3 "$QB" sweep --host buildbox "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--step by_seen | grep -c '^[0-9][0-9]*$')" "1" "  its host's sweep writes by_seen while the session is in a registry there…"
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 600 )) CLAUDE_CODE_SESSION_ID=sess-O env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 "$B/dispatch" $NB --repo "$T/repo" --on here --headless > /dev/null 2>&1
check "$?:$(qget repo--step by)" "2:sess-F" "  …which keeps it live past the put's own 30 minutes"
rm -f "$HB/.claude/sessions/$p.json" "$(cfg_own wharf-runs/features)"
qreset

# item 5: the fire path's quiet refusals come before a one-shot enters the queue: no entry, no queue card
DISPATCH_DEPTH=9 DISPATCH_MAX_DEPTH=2 DISPATCH_LOG="$HA/q5.log" DISPATCH_LABEL=$PASTL "$B/dispatch" $BR --repo "$T/repo" --headless > /dev/null 2>&1
has "$HA/q5.log" "FAILED: dispatch: this would be run 9 of a chain" "item 5: a one-shot past the chain's depth: FAILED at fire time…"
check "$(qtree)" "" "  …and never entered the queue"
QJ="$HA/Library/Logs/claude-weekly/queue.jsonl"; c5=$(grep -c '"card": "queue-failed"' "$QJ" 2>/dev/null)
STUB_ACCT=acct-a DISPATCH_ACCOUNT="$T/acct" ACCOUNTS_FILE="$T/noacct.json" ACCOUNT_CLAUDE=false \
  DISPATCH_LOG="$HA/q5r.log" DISPATCH_LABEL=$PASTL "$B/dispatch" $BR --repo "$T/repo" --headless --if-room > /dev/null 2>&1
has "$HA/q5r.log" "FAILED: --if-room: no account may run it" "  a fired --if-room with no week room: FAILED…"
check "$(qtree):$(grep -c '"card": "queue-failed"' "$QJ" 2>/dev/null)" ":$c5" \
  "  …no entry, so no queue-failed card (sextant's weekly slot filed one every tight week)"
qreset

# item 7 and the lesser items: a queue verb that crashes (DISPATCH_QUEUE_BIN, a stand-in exiting 5 for one verb)
cat > "$T/qcrash.py" <<'PY'
import os, runpy, sys
if sys.argv[1:2] == [os.environ.get("QCRASH")]:
    sys.exit(5)
real = os.environ["QREAL"]
sys.argv[0] = real
runpy.run_path(real, run_name="__main__")
PY
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --arg=--account --arg=acct-x --claim "${QC[@]}" > /dev/null
QP7=$(qplists "$HA" | head -1); QL7=$(qenv "$QP7" DISPATCH_LOG); : > "$QL7"
(export DISPATCH_ACCOUNT="$T/acct" STUB_LIMITS=short DISPATCH_QUEUE_BIN="$T/qcrash.py" QCRASH=refused QREAL="$QB"; qfire "$QP7")
has "$QL7" "== the queue did not take it back (dispatch-queue refused exit 5): not queued again" "item 7: the refusal's write crashed: said…"
grep -q "^queued again" "$QL7"; check "$?" "1" "  …never \"queued again\""
has "$QL7" "FAILED: --account acct-x" "  …and FAILED, as with no queue (the exit's failed then takes the entry off)"
qreset
: > "$T/claude.calls"
DISPATCH_QUEUE_BIN="$T/qcrash.py" QCRASH=enqueue QREAL="$QB" DISPATCH_MAX_RUNS=5 DISPATCH_LOG="$HA/q12.log" DISPATCH_LABEL=$PASTL \
  "$B/dispatch" $BR --repo "$T/repo" --headless > /dev/null 2>&1
has "$HA/q12.log" "FAILED: the queue crashed at fire time (dispatch-queue exit 5) and may hold the step; not running" \
  "item 12: a one-shot whose fire-time enqueue crashed: FAILED, as queue_dispatch refuses it…"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  …no session beside a put that may have landed"
qreset
DISPATCH_PIN=bound DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$HA/qbound.log" DISPATCH_LABEL=$PASTL "$B/dispatch" $BR --repo "$T/repo" --headless > /dev/null 2>&1
check "$(qget repo--demo host)" "" "  a bound run's DISPATCH_PIN=bound pins no host: the host pin is DISPATCH_HOST_PIN"
qreset

echo "queue-land-reclass: dispatch carries the lifetime exit and its landing refusal"
python3 - "$B/dispatch" "$T" > "$T/end-word.out" <<'PY'
import json, os, pathlib, shlex, subprocess, sys
source = pathlib.Path(sys.argv[1]).read_text(); root = pathlib.Path(sys.argv[2])
spy = root / "end-spy.py"
spy.write_text('import json, os, sys\nwith open(os.environ["END_CALLS"], "a") as f: f.write(json.dumps(sys.argv[1:]) + "\\n")\n')
state = root / "end-state.json"; calls = root / "end-calls.jsonl"
login = root / "end-login"; transcript = login / "projects/t/end-sid.jsonl"
transcript.parent.mkdir(parents=True, exist_ok=True)
defs = "\n".join(source[source.index(name + "() {"):source.index("\n}\n", source.index(name + "() {")) + 3]
                 for name in ("_classify_build_end", "queue_ended", "queue_declined"))
setup = 'start=0; probe=0; sid=end-sid; fromq=fleet:repo--demo; repo=repo; branch=claude/laptop/demo; qctx=(--host h); qback=\n'
setup += 'requeued_end() { return 1; }; lease_lost_end() { return 1; }; _stale_salvage() { :; }; queue_on() { return 0; }\n'
setup += 'Q=%s; state=%s\n' % (shlex.quote(str(spy)), shlex.quote(str(state)))
setup += 'wt=%s; core=; here=; p_review=; p_keel=; dforge=; yolo=0; mode=default; handed=0; ho_declined=0\n' % shlex.quote(str(root))
setup += 'yolo_judge() { queue_declined "landing switch is off" no-handover; return 1; }\n'
setup += 'declined() { queue_declined "$1"; }; _head_origin_tip() { printf "' + 'a' * 40 + ' 1\\n"; }\n'
# a built run's `closing` of waiting (a handed build's approved hand-over) never turns a landing refusal into an ask
for rc, closing, code, reply in ((4, "waiting", "cut", ""), (0, "waiting", "no-handover", ""),
                                  (0, "done", "no-handover", ""), (0, "waiting", "ask", "WAITING FOR docs/plan.md D1")):
    state.write_text(json.dumps({"closing": closing, "mode": "headless"})); calls.write_text("")
    transcript.unlink(missing_ok=True)
    if reply:
        transcript.write_text(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}}) + "\n")
    script = setup + defs + '\nrc=%d; queue_ended rc\n' % rc
    subprocess.run(["bash", "-u", "-c", script], env=dict(os.environ, END_CALLS=str(calls), CLAUDE_CONFIG_DIR=str(login)), check=True)
    rows = [json.loads(line) for line in calls.read_text().splitlines()]
    assert len(rows) == 1, rows
    assert rows[0][rows[0].index("--code") + 1] == code, rows
    assert rows[0][rows[0].index("--outcome") + 1] == ("failed" if rc else "asked" if reply else "built"), rows
    if rc:
        assert rows[0][rows[0].index("--cls") + 1] == "unfinished", rows
    assert "--park" not in rows[0], rows
print("ok")
PY
check "$? $(cat "$T/end-word.out")" "0 ok" "exit 4 retries unfinished; one settle carries each refusal or owner ask"

# claim-after-failed-start (2026-11-03): a claimed entry's job that fails before its run starts claims for the
# slot its `failed` word frees (dispatch's cleanup), under the run end's own guards; a refusal, a signal, a probe
# and a one-shot that held no slot claim nothing
NOB=claude/laptop/2026-10-02-nobrief; QJF="$HA/Library/Logs/claude-weekly/queue.jsonl"
check "$(sed -n '/^cleanup() {/,/^}/p' "$B/dispatch" | grep -v '^ *#' | grep -o 'drop_lock\|queue_claim' | tr '\n' ' ')" \
  "drop_lock queue_claim " "claim-after-failed-start: the exit's claim comes after the start lock is dropped (a claim takes it)"
python3 "$QB" enqueue --repo "$T/repo" --branch $NOB --claim "${QC[@]}" > /dev/null
QPF=$(qplists "$HA" | head -1); QLF=$(qenv "$QPF" DISPATCH_LOG); qf0=0; [ -f "$QLF" ] && qf0=$(wc -c < "$QLF" | tr -d ' ')
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next1 "${QC[@]}" > /dev/null
check "$(qget repo--nobrief state) $(qget repo--next1 state)" "claimed queued" "  one entry claimed here, the next queued behind it"
DISPATCH_MAX_RUNS=5 qfire "$QPF" > /dev/null 2>&1
tail -c +$((qf0 + 1)) "$QLF" > "$T/qlf-new"   # this fire's bytes: an earlier case wrote the same FAILED line to the day's log
has "$T/qlf-new" "FAILED: refused for good, no docs/handoff/" "  the claimed job fails permanently before its run starts (its branch holds no brief)…"
check "$(qget repo--nobrief state):$(qget repo--next1 state claimed_by)" ":claimed laptop" "  …its entry goes, and its exit claims the next entry for the slot it freed"
qreset
echo "a missing brief on a branch whose work landed ends the build without starting a run"
BL=claude/laptop/2026-12-05-landed-no-brief
saved_origin_main=$(git --git-dir="$T/origin.git" rev-parse -q --verify refs/heads/main)
saved_tracking_main=$(git -C "$T/repo" rev-parse -q --verify refs/remotes/origin/main)
saved_main=${saved_origin_main:-$(git -C "$T/repo" rev-parse main)}
blob=$(printf 'landed content\n' | git -C "$T/repo" hash-object -w --stdin)
GIT_INDEX_FILE="$T/landed.idx" git -C "$T/repo" read-tree "$saved_main"
GIT_INDEX_FILE="$T/landed.idx" git -C "$T/repo" update-index --add --cacheinfo "100644,$blob,landed-content"
tree=$(GIT_INDEX_FILE="$T/landed.idx" git -C "$T/repo" write-tree); rm -f "$T/landed.idx"
built_tip=$(git -C "$T/repo" commit-tree "$tree" -p "$saved_main" -m built)
landed_main=$(git -C "$T/repo" commit-tree "$tree" -p "$saved_main" -m landed)
git -C "$T/repo" update-ref "refs/heads/$BL" "$built_tip"
git -C "$T/repo" update-ref refs/heads/landed-main-fixture "$landed_main"
# it lands between its claim and its fire: a claim after the landing proves it there (park-prevention S1's gate,
# test_after.sh), so the fire's own proof is the one left for a branch that lands while its job waits to fire
git -C "$T/repo" send-pack "$T/origin.git" "$BL:refs/heads/$BL" >/dev/null 2>&1
python3 "$QB" enqueue --repo "$T/repo" --branch "$BL" --needs keep --claim "${QC[@]}" > /dev/null
check "$(qget repo--landed-no-brief state)" "claimed" "  the legacy build is claimed before its fire"
git -C "$T/repo" send-pack "$T/origin.git" refs/heads/landed-main-fixture:refs/heads/main >/dev/null 2>&1
check "$?" "0" "  the scratch origin holds both the built tip and its landed content"
QPF=$(qplists "$HA" | head -1); QLF=$(qenv "$QPF" DISPATCH_LOG)
DISPATCH_MAX_RUNS=5 qfire "$QPF" > /dev/null 2>&1
has "$QLF" "no brief needed: $BL is landed" "  the fire proves the current tip landed before restoring a brief"
# the landing review's round 2: an --after merge of origin/main is no tip a landing holds, so the proof reads the tip first
check "$(awk '/landed.py" judge "\$wt" "\$branch" --required-tip/ && !j {j=NR} /^  \[ \$\{#afters\[@\]\} -eq 0 \] \|\| after_merge/ && !m {m=NR} END {print (j && m && j < m) ? "before" : "after"}' "$B/dispatch")" \
  "before" "  the no-brief landed proof reads the tip before an --after merge"
check "$(qget repo--landed-no-brief state)" "" "  the landed proof clears the legacy build; ledger builds retain done (test_queue_keeps)"
if [ -n "$saved_origin_main" ]; then git --git-dir="$T/origin.git" update-ref refs/heads/main "$saved_origin_main"; else git --git-dir="$T/origin.git" update-ref -d refs/heads/main; fi
if [ -n "$saved_tracking_main" ]; then git -C "$T/repo" update-ref refs/remotes/origin/main "$saved_tracking_main"; else git -C "$T/repo" update-ref -d refs/remotes/origin/main; fi
git -C "$T/repo" update-ref -d refs/heads/landed-main-fixture
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --arg=--account --arg=acct-x --claim "${QC[@]}" > /dev/null
QPR=$(qplists "$HA" | head -1)
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next2 "${QC[@]}" > /dev/null
(export DISPATCH_ACCOUNT="$T/acct" STUB_LIMITS=short DISPATCH_MAX_RUNS=5; qfire "$QPR") > /dev/null 2>&1
check "$(qget repo--demo state) $(qget repo--next2 state)" "queued queued" "  a refused start (its login short): back to queued, and nothing claimed for it"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $NOB --claim "${QC[@]}" > /dev/null
QPF=$(qplists "$HA" | head -1)
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next3 "${QC[@]}" > /dev/null
nrf=$(grep -c '"event": "no-room"' "$QJF")
DISPATCH_MAX_RUNS=0 qfire "$QPF" > /dev/null 2>&1
check "$(qget repo--nobrief state):$(qget repo--next3 state):$(( $(grep -c '"event": "no-room"' "$QJF") - nrf ))" ":queued:1" \
  "  a failed start on a host at its cap: the entry goes, its claim takes nothing and logs no-room"
qreset
# a signal: bash 3.2 hands an EXIT trap the last command's status, never 128+n, so the job's trap says it (qsig).
# The job is held in its account pick (a stand-in that sleeps, then answers as the suite's), and TERM goes to the
# dispatch shell alone: the fire line is exec'd, so the background pid is dispatch's own
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --arg=--account --arg=acct-x --claim "${QC[@]}" > /dev/null
QPT=$(qplists "$HA" | head -1)
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next6 "${QC[@]}" > /dev/null
printf '#!/bin/sh\necho "$$" > "%s/acct-slow.pid"\nsleep 3\nexec "%s/acct" "$@"\n' "$T" "$T" > "$T/acct-slow"; chmod +x "$T/acct-slow"
rm -f "$T/acct-slow.pid"
python3 "$T/qfire.py" "$QPT" "$B/dispatch" | sed 's/^env /exec env /' > "$T/qfire-term.sh"
DISPATCH_ACCOUNT="$T/acct-slow" DISPATCH_MAX_RUNS=5 bash "$T/qfire-term.sh" > /dev/null 2>&1 & qtp=$!
for _ in $(seq 1 60); do [ -s "$T/acct-slow.pid" ] && break; sleep 0.25; done
kill -TERM "$qtp"; wait "$qtp"; qtrc=$?
check "$qtrc:$(qget repo--demo state):$(qget repo--next6 state)" "143::queued" \
  "  a claimed job killed by a signal before its start: its entry goes, as before, and its exit claims nothing"
qreset
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next4 "${QC[@]}" > /dev/null
DISPATCH_QUEUE_BIN="$T/qcrash.py" QCRASH=enqueue QREAL="$QB" DISPATCH_MAX_RUNS=5 DISPATCH_LOG="$HA/qnoslot.log" DISPATCH_LABEL=$PASTL \
  "$B/dispatch" $BR --repo "$T/repo" --headless > /dev/null 2>&1
has "$HA/qnoslot.log" "FAILED: the queue crashed at fire time" "  a one-shot not from the queue that fails before its cap check…"
check "$(qget repo--next4 state)" "queued" "  …held no slot, and claims nothing"
qreset
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next5 "${QC[@]}" > /dev/null
printf '#!/bin/sh\nexit 1\n' > "$T/claude-fails"; chmod +x "$T/claude-fails"
DISPATCH_CLAUDE="$T/claude-fails" DISPATCH_MAX_RUNS=5 DISPATCH_LOG="$HA/qprobe.log" "$B/dispatch" $BR --repo "$T/repo" --probe --headless > /dev/null 2>&1
has "$HA/qprobe.log" "== probe exit 1" "  a probe whose claude fails…"
check "$(qget repo--next5 state)" "queued" "  …claims nothing (a probe neither comes from the queue nor passes a cap)"
qreset

# fix round 1 (the landing review on regatta#451): one claim per chain, and each road that claimed wrong
# S1: two queued entries whose starts both fail: the first failure claims, the job it started carries the mark and
# its own failure claims nothing (a host-wide failure fails one entry more, never the whole queue)
python3 "$QB" enqueue --repo "$T/repo" --branch $NOB --claim "${QC[@]}" > /dev/null
QPF=$(qplists "$HA" | head -1)
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-gone1 "${QC[@]}" > /dev/null
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 120 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next7 "${QC[@]}" > /dev/null
DISPATCH_MAX_RUNS=1 qfire "$QPF" > /dev/null 2>&1
check "$(qget repo--nobrief state):$(qget repo--gone1 state):$(qget repo--next7 state)" ":claimed:queued" \
  "S1: a failed start claims the next entry (one slot: the cap is 1)…"
QPG=$(ls "$HA"/.local/state/wharf-runs/jobs/org.example.claude.dispatch.*gone1*.q[0-9]*.plist 2>/dev/null | head -1)
check "$([ -n "$QPG" ] && qenv "$QPG" DISPATCH_EXIT_CLAIMED)" "1" "  …and the job it started carries the chain's mark"
QLG=$([ -n "$QPG" ] && qenv "$QPG" DISPATCH_LOG); qg0=0; [ -f "$QLG" ] && qg0=$(wc -c < "$QLG" | tr -d ' ')
[ -n "$QPG" ] && DISPATCH_MAX_RUNS=1 qfire "$QPG" > /dev/null 2>&1
tail -c +$((qg0 + 1)) "$QLG" > "$T/qlg-new" 2>/dev/null
has "$T/qlg-new" "FAILED: claude/laptop/2026-11-03-gone1 is not on origin" "  the marked job fails before its start too…"
check "$(qget repo--gone1 state):$(qget repo--next7 state)" ":queued" "  …its entry goes, and its exit claims nothing: one claim per chain"
has "$T/qlg-new" "one claim per chain" "  …said in its log"
qreset
# a refusal whose word crashed: the exit says `failed` in its place, and claims nothing still (said or not)
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --arg=--account --arg=acct-x --claim "${QC[@]}" > /dev/null
QPR=$(qplists "$HA" | head -1)
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next12 "${QC[@]}" > /dev/null
(export DISPATCH_ACCOUNT="$T/acct" STUB_LIMITS=short DISPATCH_QUEUE_BIN="$T/qcrash.py" QCRASH=refused QREAL="$QB" DISPATCH_MAX_RUNS=5; qfire "$QPR") > /dev/null 2>&1
check "$(qget repo--demo state):$(qget repo--next12 state)" ":queued" "  a refusal whose word crashed: its entry goes, and its exit claims nothing"
qreset
# the roads that set qnoclaim with no runtime case here: a login refused for good, and the record's own word
check "$(grep -c 'qnoclaim="the login"' "$B/dispatch"):$(grep -c 'qnoclaim="started"; trap - TERM HUP INT' "$B/dispatch")" "2:1" \
  "  a login refused for good, and a signal once the run's record exists, claim nothing either"
# item 2: a said word (refused, started, stale) clears the signal trap with it: every qdone=1 is q_done's
check "$(grep -v '^ *#' "$B/dispatch" | grep -c 'qdone=1')" "1" "item 2: qdone=1 is set in one place…"
check "$(grep -c '^q_done() { qdone=1; trap - TERM HUP INT; }' "$B/dispatch")" "1" "  …q_done, which clears the trap"
# item 3: a `failed` word that crashed freed nothing (its reservation stands to its lease): no claim
python3 "$QB" enqueue --repo "$T/repo" --branch $NOB --claim "${QC[@]}" > /dev/null
QPF=$(qplists "$HA" | head -1)
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next8 "${QC[@]}" > /dev/null
(export DISPATCH_QUEUE_BIN="$T/qcrash.py" QCRASH=failed QREAL="$QB" DISPATCH_MAX_RUNS=5; qfire "$QPF") > /dev/null 2>&1
check "$(qget repo--next8 state)" "queued" "item 3: a failed start whose \`failed\` word crashed claims nothing"
qreset
# item 4: a screen start that fails before its record (a live screen of the topic) claims once, at the exit, past the
# `failed` word: the fire path's end claim, its reservation still counted, met a full host first (cap 1)
printf '\t4242.run-repo-demo\t(Detached)\n' > "$T/screen.ls"
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
QPS=$(qplists "$HA" | head -1); QLS=$(qenv "$QPS" DISPATCH_LOG); qs0=0; [ -f "$QLS" ] && qs0=$(wc -c < "$QLS" | tr -d ' ')
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next9 "${QC[@]}" > /dev/null
cat > "$T/qcount.py" <<'PY2'
import os, runpy, sys
with open(os.environ["QCALLS"], "a") as f:
    f.write(" ".join(x for x in sys.argv[1:] if x in ("claim", "--exit-claim", "--event-at", "failed")) + "\n")
    if "--event-at" in sys.argv:   # the exit claim's stamp: the `failed` word's time, within this case's minute
        ev = int(sys.argv[sys.argv.index("--event-at") + 1])
        open(os.environ["QCALLS"] + ".ev", "w").write(str(ev))
real = os.environ["QREAL"]
sys.argv[0] = real
runpy.run_path(real, run_name="__main__")
PY2
: > "$T/qcalls"
(export DISPATCH_QUEUE_BIN="$T/qcount.py" QCALLS="$T/qcalls" QREAL="$QB" DISPATCH_MAX_RUNS=1; qfire "$QPS") > /dev/null 2>&1
rm -f "$T/screen.ls"
tail -c +$((qs0 + 1)) "$QLS" > "$T/qls-new"
has "$T/qls-new" "FAILED: a run of demo in repo is still going" "item 4: a screen start fails before its record…"
check "$(qget repo--demo state):$(qget repo--next9 state)" ":claimed" "  …its entry goes and the next is claimed…"
check "$(grep -E '^(claim|failed)' "$T/qcalls" | tr '\n' ';')" "failed;claim --exit-claim --event-at;" \
  "  …by one claim, the exit's, past the \`failed\` word (no end claim before it)"
qev=$(cat "$T/qcalls.ev" 2>/dev/null); now=$(date +%s)
check "$([ -n "$qev" ] && [ $((now - qev)) -ge 0 ] && [ $((now - qev)) -lt 120 ] && echo near)" "near" \
  "  …stamped --event-at with the \`failed\` word's time, not the newest run end (G3's claim_s)"
# cleanup clears the signal trap before its bootout, which SIGTERMs this very script (the finish review)
check "$(awk '/^cleanup\(\) \{/{c=1} c&&/trap - TERM HUP INT/{t=NR} c&&/bootout "/{print (t?"cleared":"held"); exit}' "$B/dispatch")" "cleared" \
  "cleanup: the signal trap goes before the bootout"
qreset
# item 5: take_lock gave up on a lock another process holds: no claim (a claim waits on that same lock)
# The lock is taken after the enqueues: `enqueue --claim` waits on it too, and took it over once its holder died.
# The holder outlives take_lock's 1 s and is killed once the job returns: a claim made at the exit would wait on it, then take the entry
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
QPL=$(qplists "$HA" | head -1); QLL=$(qenv "$QPL" DISPATCH_LOG); ql0=0; [ -f "$QLL" ] && ql0=$(wc -c < "$QLL" | tr -d ' ')
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next10 "${QC[@]}" > /dev/null
sleep 60 & LKP=$!
mkdir -p "$HA/Library/Caches/run-seed/start.lock"; echo "$LKP" > "$HA/Library/Caches/run-seed/start.lock/pid"
DISPATCH_LOCK_TRIES=2 DISPATCH_MAX_RUNS=5 qfire "$QPL" > /dev/null 2>&1
kill "$LKP" 2>/dev/null; wait "$LKP" 2>/dev/null; rm -f "$HA/Library/Caches/run-seed/start.lock/pid"; rmdir "$HA/Library/Caches/run-seed/start.lock" 2>/dev/null
tail -c +$((ql0 + 1)) "$QLL" > "$T/qll-new"
has "$T/qll-new" "is held for 1 s (another run starting?)" "item 5: a claimed job whose take_lock gave up…"
# claim-start-room (TODO.md's claim-failed-retryable): a wait fixes it, so the entry goes back, never removed with a card
check "$(qget repo--demo state):$(qget repo--next10 state)" "queued:queued" "  …its entry back in the queue, and its exit claims nothing"
has "$T/qll-new" "the next step waits for a run to end — claimable at this Mac's next claim" "  …said with the cap's waiting words"
hasnt "$T/qll-new" "FAILED:" "  …and no FAILED line (helm would start the step again beside the entry)"
check "$(qget repo--demo refused_by)" "" "  …held only until this host's next claim: no hour's skip (--start-held)"
check "$(grep -c 'take_lock || { set_fail_class host never-started; queue_refused "never started interactively on $self_host, and the start lock was held for its retry" hostfail || queue_ended; exit 1; }' "$B/dispatch"):$(grep -c 'take_lock || {.*queue_claim' "$B/dispatch")" "1:0" \
  "  the never-started retry that cannot take the lock again hands its entry back (claim-host-failure), else ends it, and claims nothing either"
qreset
# item 6: a TERM to a claimed job held in after() (its topic's earlier run lives) ends it at once, not at after()'s end
sleep 60 & LAP=$!
printf '{"mode":"headless","repo":"%s","topic":"demo","pid":"%s","session":"prev6","started":"%s"}' "$T/repo" $LAP "$(date +%s)" > "$RUNS/00000000-000006-repo.demo.json"
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
QPA=$(qplists "$HA" | head -1); QLA=$(qenv "$QPA" DISPATCH_LOG); qa0=0; [ -f "$QLA" ] && qa0=$(wc -c < "$QLA" | tr -d ' ')
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 60 )) python3 "$QB" enqueue --repo "$T/repo" --branch claude/laptop/2026-11-03-next11 "${QC[@]}" > /dev/null
python3 "$T/qfire.py" "$QPA" "$B/dispatch" | sed 's/^env /exec env /' > "$T/qfire-after.sh"
DISPATCH_PREV_WAIT=50 DISPATCH_POLL=1 DISPATCH_MAX_RUNS=5 bash "$T/qfire-after.sh" > /dev/null 2>&1 & qap=$!
for _ in $(seq 1 120); do tail -c +$((qa0 + 1)) "$QLA" 2>/dev/null | grep -q "waiting for the run of demo" && break; sleep 0.25; done
t6=$(date +%s); kill -TERM "$qap"; wait "$qap"; qarc=$?; t6=$(( $(date +%s) - t6 ))
check "$qarc:$([ "$t6" -lt 15 ] && echo soon || echo "after ${t6} s")" "143:soon" "item 6: a TERM in after() ends the claimed job at once"
check "$(qget repo--demo state):$(qget repo--next11 state)" ":queued" "  …its entry goes, and its exit claims nothing (a signal)"
# this run's own after() only: another suite on the Mac may be in an after() of its own demo (round 1's review)
qap6="dispatch-rc after .*$(basename "$T")/repo demo\$"
for _ in $(seq 1 20); do pgrep -f "$qap6" > /dev/null || break; sleep 0.25; done
check "$(pgrep -f "$qap6" | wc -l | tr -d ' ')" "0" "  …and the trap stopped after()'s own process"
kill "$LAP" 2>/dev/null; wait "$LAP" 2>/dev/null; rm -f "$RUNS/00000000-000006-repo.demo.json"
qreset

# The stand-in job writes once the entry exists, which dispatch puts after it reads the log's size (size0).
qjob() { ( for _ in $(seq 1 100); do [ -n "$(qget repo--step state)" ] && break; sleep 0.2; done; sleep 1; printf '%s\n' "$@" >> "$QJLOG" ) & }
# item 8: the caller's own branch claimed here is handed off once its run shows started, never at the job's load
rm_own "$HO"
(cd "$W" && CLAUDE_CODE_SESSION_ID=sess-8 env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 DISPATCH_NEXT_WAIT=2 DISPATCH_LOG="$T/q8.log" \
  "$B/dispatch" $NB --repo "$T/repo" --on here --headless > "$T/out" 2>&1)
check "$?" "0" "item 8: the caller's own branch, claimed here with room: exit 0…"
has "$T/out" "no run started in $T/q8.log yet — this session is not handed off: \`dispatch --watch fleet:repo--step\` follows the entry" "  …no run started yet: not handed off, told how to follow it"
check "$([ -f "$HO/sess-8.json" ] && echo handed || echo kept)" "kept" "  its session kept"
qreset
: > "$T/out"
(
  # Publish only after this call confirms its claim. A fixed sleep can put the header
  # before dispatch snapshots the old log, so a slow preflight then misses its own start.
  for _ in $(seq 1 300); do
    if grep -qF 'started from the queue: fleet:repo--step ' "$T/out"; then
      printf '%s\n' "== $(date) dispatch $NB (opus high) in $T/repo" "== started: $NB, session s8" >> "$T/q8.log"
      exit 0
    fi
    sleep 0.1
  done
  exit 1
) & q8writer=$!
(cd "$W" && CLAUDE_CODE_SESSION_ID=sess-8b env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 DISPATCH_NEXT_WAIT=30 DISPATCH_LOG="$T/q8.log" \
  "$B/dispatch" $NB --repo "$T/repo" --on here --headless > "$T/out" 2>&1)
wait "$q8writer"
check "$?" "0" "  the synthetic start follows this call's confirmed claim"
check "$([ -f "$HO/sess-8b.json" ] && echo handed || echo kept)" "handed" "  once its run started (its == started: line): handed off"
qreset

# item 9: --watch follows the entry it first read; a newer step under its key is not the one watched
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --pin buildbox "${QC[@]}" >/dev/null
( DISPATCH_WATCH_S=4 env -u DISPATCH_LABEL "$B/dispatch" --watch fleet:repo--step --for 1 > "$T/wout" 2>&1; echo "$?" > "$T/wrc" ) & WP=$!
for _ in $(seq 1 120); do grep -q 'fleet:repo--step: queued' "$T/wout" 2>/dev/null && break; sleep 0.25; done
has "$T/wout" 'fleet:repo--step: queued' "item 9: the watcher read the original step before replacement"
# Publish the ended step's replacement in one CAS: a slow enqueue must not expose an empty
# interval in which the watcher correctly reports merely gone, before the newer step exists.
QB="$QB" python3 - <<'PY'
import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
store = q.Fleet(q.home())
entry = dict(store.entries()["repo--step"])
entry.update(id=entry["id"] + "-next", queued_at=int(entry["queued_at"]) + 60)
results = store.do([{"op": "remove", "key": entry["key"], "why": "fixture step ended"},
                    {"op": "put", "key": entry["key"], "entry": entry}], "fixture next step")
assert results == ["removed", "queued"], results
PY
check "$?" "0" "item 9: the next step replaces the ended one atomically"
wait "$WP"
check "$(cat "$T/wrc")" "3" "item 9: a newer step under the watched key: the watched one is gone, exit 3…"
has "$T/wout" "a newer step of the branch holds its key now" "  …saying so"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --pin buildbox --by s9 "${QC[@]}" >/dev/null
( DISPATCH_WATCH_S=4 env -u DISPATCH_LABEL "$B/dispatch" --watch fleet:repo--step --for 0.15 > "$T/wout" 2>&1; echo "$?" > "$T/wrc" ) & WP=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$T/wout" ] && break; sleep 0.5; done
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --pin buildbox --by s9 --wait "re-sent" "${QC[@]}" >/dev/null   # a re-dispatch keeps the place
wait "$WP"
check "$(cat "$T/wrc")" "1" "  a re-dispatch of the queued step keeps its place: the same step, still watched (exit 1 at --for)"
qreset

# item 11: --wait and --replace are refused on a road with no entry for them, never dropped
env -u DISPATCH_LABEL "$B/dispatch" $NB --repo "$T/repo" --at "$FUT 04:10" --wait "x" > "$T/out" 2>&1
check "$?" "2" "item 11: --wait with --at: refused…"
has "$T/out" "--at schedules a one-shot, which enters the queue at its time without them" "  …saying why"
env -u DISPATCH_LABEL "$B/dispatch" $NB --repo "$T/repo" --on buildbox --replace > "$T/out" 2>&1
check "$?" "2" "  --replace with --on HOST: refused…"
has "$T/out" "--on buildbox schedules a one-shot there" "  …naming the road"
check "$(pl)" "" "  nothing scheduled"
own sess-A; FIRE=" " nx --wait "the review reads it" > "$T/out" 2>&1
has "$T/out" "waiting (the review reads it): \`dispatch --watch fleet:repo--step" "  a --next claimed here that waits is told the way to wait, once…"
check "$(grep -c '^waiting (the review reads it)' "$T/out")" "1" "  …once"
qreset

echo "S3's third landing review (docs/dispatch-queue-s3-review-2026-10-28.md): a case per fix"
# A crashed pick with no stdout is SHORT: another host may have a readable Drive.
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"; : > "$T/claude.calls"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=crashed; qfire "$QP2")
has "$QL2" "queued again: account pick failed (exit 1: no valid JSON account) — no login selected" \
  "a crashed pick with no JSON keeps its fleet entry for another host"
check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  never starts Claude on the default login"
check "$(test -n "$(qtree)" && echo kept)" kept "  the queue entry remains"
qreset
# item 2: only a login refused for a limit a reset lifts stays in the queue; any other refusal fails plainly
for cause in tenancy-timeout tenancy-broken; do
  python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
  QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"; : > "$T/claude.calls"
  (export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT="$cause"; qfire "$QP2")
  if [ "$cause" = tenancy-timeout ]; then
    has "$QL2" "queued again: no account may run this now — acct-c: Drive config read timed out:" "a tenants timeout with no copy keeps the fleet entry"
    check "$(test -n "$(qtree)" && echo kept)" kept "  another host may claim it"
  else
    has "$QL2" "FAILED: no account may run this now — acct-c: repo: tenancy does not read" "unreadable tenancy without a timeout remains a permanent refusal"
    check "$(qtree)" "" "  the failed entry is removed"
  fi
  check "$(wc -l < "$T/claude.calls" | tr -d ' ')" "0" "  neither tenancy refusal starts the default login"
  qreset
done
# A local sign-in can change after the claim; return the entry without counting a host failure.
for pin in '' laptop; do
  for local_login in guard same; do
  python3 "$QB" enqueue --repo "$T/repo" --branch $BR ${pin:+--pin "$pin"} --arg=--account --arg=acct-x --claim "${QC[@]}" > /dev/null
  QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"
  (export DISPATCH_ACCOUNT="$T/acct" STUB_LIMITS=$local_login; qfire "$QP2")
  has "$QL2" "queued again: --account acct-x" "a locally unavailable named login returns to the queue (host pin: $pin, row: $local_login)"
  check "$(qget repo--demo state host_fails)" "queued None" "  its login failure is no host failure"
  qreset
  done
done
# item 2: other permanent account refusals still fail plainly.
for k in overage unknown; do
  python3 "$QB" enqueue --repo "$T/repo" --branch $BR --arg=--account --arg=acct-x --claim "${QC[@]}" > /dev/null
  QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"
  (export DISPATCH_ACCOUNT="$T/acct" STUB_LIMITS=$k; qfire "$QP2")
  has "$QL2" "FAILED: --account acct-x: " "item 2: a named login refused for good ($k) at fire time: FAILED…"
  grep -q "^queued again" "$QL2"; check "$?:$(qtree)" "1:" "  …never queued again, and the entry is gone ($k)"
  qreset
done
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=never; qfire "$QP2")
has "$QL2" "FAILED: no account may run this now — acct-c: extra usage on" "  the walk with every row refused for good: FAILED…"
grep -q "^queued again" "$QL2"; check "$?" "1" "  …never queued again"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=short; qfire "$QP2")
has "$QL2" "queued again: no account may run this now — acct-c: week 95%" "  the walk with a row a reset frees: queued again"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=guard; qfire "$QP2")
has "$QL2" "queued again: no account may run this now — acct-c: not signed in" \
  "  the walk refused by the login guard alone (host-local): queued again, never dropped (login-guard's landing)"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=ends; qfire "$QP2")
has "$QL2" "queued again: no account may run this now — acct-c: login ends in 3 h" \
  "  the walk refused by this host's login ends alone (host-local): queued again for another host"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=probed; qfire "$QP2")
has "$QL2" "queued again: no account may run this now — acct-c: its last probe start" \
  "  the walk refused by this Mac's probe verdicts alone (host-local, orca-launcher S6): queued again for another host"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --claim "${QC[@]}" > /dev/null
QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=loggedout; qfire "$QP2")
has "$QL2" "queued again: no account may run this now — acct-c: logged out (claude auth status)" \
  "  the walk refused by a login marked logged out here (host-local): queued again for another host (signout-midrun-edges a)"
qreset
python3 "$QB" enqueue --repo "$T/repo" --branch $BR --pin laptop --claim "${QC[@]}" > /dev/null
QP2=$(qplists "$HA" | head -1); QL2=$(qenv "$QP2" DISPATCH_LOG); : > "$QL2"
check "$(qenv "$QP2" DISPATCH_QUEUE_HERE)" "1" "  a pinned entry's claim says so to its job (DISPATCH_QUEUE_HERE)"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=guard; qfire "$QP2")
has "$QL2" "FAILED: no account may run this now — acct-c: not signed in" "  …pinned here, the same walk fails plainly: requeued, it would come back here every hour"
grep -q "^queued again" "$QL2"; check "$?" "1" "  …never queued again"
qreset
# item 1: a --next claimed here and put back in the queue at its start reports queued, never started
own sess-A; FIRE="queued again: the run cap (0 of 0 busy on laptop) — a host with room claims it" nx > "$T/out" 2>&1
check "$?" "0" "item 1: a --next requeued at fire time: exit 0, the queued road's…"
has "$T/out" "queued: the run of $NB went back into the queue at its start (queued again: the run cap" "  …said queued, with why…"
has "$T/out" "end your turn on this line: " "  …and the closing line"
grep -q "^started" "$T/out"; check "$?" "1" "  never \"started\""
qreset
# item 3: an unattended caller's --replace is refused whatever DISPATCH_LABEL it sets (any session's word)
python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-dead "${QC[@]}" > /dev/null
CLAUDE_UNATTENDED=dispatch DISPATCH_LABEL=made.up.label python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-U --replace "${QC[@]}" > "$T/out" 2>&1
check "$?" "2" "item 3: dispatch-queue enqueue --replace, unattended, with a DISPATCH_LABEL set: refused…"
check "$(qget repo--step by)" "sess-dead" "  …the entry untouched"
AUTOFINISH_CALLER_UNATTENDED=1 env -u CLAUDE_UNATTENDED python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-U --replace "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "  a peer job's unattended caller (AUTOFINISH_CALLER_UNATTENDED): refused too"
REGATTA_UNATTENDED=1 python3 "$QB" enqueue --repo "$T/repo" --branch $NB --by sess-U --replace "${QC[@]}" > /dev/null 2>&1
check "$?" "2" "  the marker's vendor-neutral name alone (REGATTA_UNATTENDED): refused too"
CLAUDE_UNATTENDED=dispatch DISPATCH_LABEL=made.up.label CLAUDE_CODE_SESSION_ID=sess-O DISPATCH_MAX_RUNS=0 \
  "$B/dispatch" $NB --repo "$T/repo" --on here --headless --replace > "$T/out" 2>&1
check "$?" "2" "  dispatch --replace, unattended, with a DISPATCH_LABEL set: refused"
has "$T/out" "an unattended caller is refused it" "  …saying why"
qreset
# item 4: the caller is handed off on the run's == started: line, never the header its job prints before refusing
rm_own "$HO"
QJLOG="$T/q4.log"; qjob "== $(date) dispatch $NB (opus high) in $T/repo" "FAILED: $NB is not on origin"
(cd "$W" && CLAUDE_CODE_SESSION_ID=sess-4 env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 DISPATCH_NEXT_WAIT=30 DISPATCH_LOG="$T/q4.log" \
  "$B/dispatch" $NB --repo "$T/repo" --on here --headless > "$T/out" 2>&1)
wait
check "$([ -f "$HO/sess-4.json" ] && echo handed || echo kept)" "kept" "item 4: the job refused after its header: the caller is not handed off…"
has "$T/out" "did not start — its job ended first (log $T/q4.log)" "  …told the run did not start, at once (not after the wait)"
qreset
QJLOG="$T/q4b.log"; qjob "== $(date) dispatch $NB (opus high) in $T/repo" "17:50:01 waiting for the run of step started 17:40" "== exit 0 at $(date)" "== started: $NB, session s4b"
(cd "$W" && CLAUDE_CODE_SESSION_ID=sess-4b env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 DISPATCH_NEXT_WAIT=30 DISPATCH_LOG="$T/q4b.log" \
  "$B/dispatch" $NB --repo "$T/repo" --on here --headless > "$T/out" 2>&1)
wait
check "$([ -f "$HO/sess-4b.json" ] && echo handed || echo kept)" "handed" \
  "  an earlier run's == exit after this job's header (its after() ended that run): handed off once it starts (second in-round review)"
qreset
QJLOG="$T/q4c.log"; qjob "== $(date) dispatch $NB (opus high) in $T/repo" "queued again: the run cap (0 of 0 busy on laptop) — a host with room claims it"
(cd "$W" && CLAUDE_CODE_SESSION_ID=sess-4c env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 DISPATCH_NEXT_WAIT=30 DISPATCH_LOG="$T/q4c.log" \
  "$B/dispatch" $NB --repo "$T/repo" --on here --headless > "$T/out" 2>&1)
check "$?" "0" "  put back in the queue at its start: exit 0…"
wait
has "$T/out" "went back into the queue at its start" "  …said queued…"
has "$T/out" "end your turn on this line: " "  …the closing line, never \"did not start\" (second in-round review)"
qreset
# item 5: with no --on typed, --wait and --replace keep the run in this Mac's queue, past the default host
DISPATCH_DEFAULT_ON=buildbox CLAUDE_CODE_SESSION_ID=sess-5 env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=0 \
  "$B/dispatch" $NB --repo "$T/repo" --headless --wait "the review reads it" > "$T/out" 2>&1
check "$?" "0" "item 5: --wait with the default host set and no --on: taken…"
grep -q -- "--on buildbox" "$T/out"; check "$?" "1" "  …never refused naming an --on the caller did not type"
check "$(qget repo--step state)" "queued" "  the step is in the queue, its waiter named"
qreset
DISPATCH_DEFAULT_ON=buildbox CLAUDE_CODE_SESSION_ID=sess-5 env -u DISPATCH_LABEL -u CLAUDE_UNATTENDED DISPATCH_MAX_RUNS=0 \
  "$B/dispatch" $NB --repo "$T/repo" --headless --replace > "$T/out" 2>&1
check "$?:$(qget repo--step state)" "0:queued" "  --replace the same: into this Mac's queue"
qreset
# item 6: a --next claimed here with no header: the entry's watch decides; one that crashes could not tell
rm_own "$HO"; own sess-A
FIRE="" DISPATCH_QUEUE_BIN="$T/qcrash.py" QCRASH=watch QREAL="$QB" nx > "$T/out" 2>&1
check "$?" "2" "item 6: no header and the entry's watch crashed (exit 5): could not tell, exit 2…"
has "$T/out" "could not tell whether the queue holds it (queue entry fleet:repo--step) — dispatch-queue watch exit 5" "  …said, naming the entry (pickup's QUEUE_HOLDS: never a tab beside it)…"
has "$T/out" "the next step waits for a run to end" "  …in the cap's waiting words"
check "$([ -f "$HO/sess-A.json" ] && echo handed || echo kept)" "kept" "  …and the session is not handed off"
qreset
own sess-A
FIRE="" nx > "$T/out" 2>&1
check "$?" "0" "  no header, the entry still claimed here (watch exit 1): the queue holds it, exit 0…"
has "$T/out" "end your turn on this line: " "  …and the closing line"
qreset
# item 6: one registry scan per process, however many replays and waiters ask (apply_op in each outbox replay)
cat > "$T/scan6.py" <<'PY6'
import importlib.machinery as m, importlib.util as u, sys
l = m.SourceFileLoader("dq", sys.argv[1]); q = u.module_from_spec(u.spec_from_loader("dq", l)); l.exec_module(q)
n = [0]
class RC:
    def sessions_live(self):
        n[0] += 1
        return [{"sessionId": "s-live"}]
q.rc_mod = lambda: RC()
here = q.host_name()
seen = [q.waiter_live({"by": b, "from": here}) for b in ("s-live", "s-gone", "s-live", "s-other")]
print(n[0], seen)
PY6
check "$(python3 "$T/scan6.py" "$QB")" "1 [True, False, True, False]" "item 6: four waiters judged, one registry scan"

# ---- S10: dispatch --requeue (the requeue component's "The verb") and the sweep's tip read (D8-B) -------------
# One harness: a bare origin and a clone on the run's branch (its worktree), a run record, the run's fleet entry
# running here; dispatch-rc's live/warm/parked/end_run stood in (end_run marks the record as the real one does and
# notes what the outbox held then), checkpoint.py the real one. CASE picks what differs. Prints key=value words.
cat > "$T/rq.py" <<'PYRQ'
import importlib.machinery as m, importlib.util as u, json, os, subprocess, sys, time
l = m.SourceFileLoader("dq", sys.argv[1]); q = u.module_from_spec(u.spec_from_loader("dq", l)); l.exec_module(q)
url, case, root = sys.argv[2], sys.argv[3], sys.argv[4]
os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
def g(*a, cwd=None, check=True):
    r = subprocess.run(["git"] + list(a), cwd=cwd, capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit("git %s: %s" % (a, r.stderr))
    return r.stdout.strip()
topic = "rq-" + case + (sys.argv[5] if case == "tipword" else "")
br = "claude/laptop/2026-10-30-" + topic
o, wt = os.path.join(root, topic + ".git"), os.path.join(root, topic)
g("init", "-q", "--bare", "-b", "main", o)
g("clone", "-q", o, wt)
os.makedirs(os.path.join(wt, "docs", "handoff"))
brief = "docs/handoff/2026-10-30-%s.md" % topic
open(os.path.join(wt, "f"), "w").write("one\n")
open(os.path.join(wt, brief), "w").write("# %s\n\nTier: worker\n\nBuild it.\n" % topic)
g("add", "-A", cwd=wt); g("commit", "-qm", "seed", cwd=wt); g("push", "-q", "origin", "HEAD:main", cwd=wt)
g("checkout", "-qb", br, cwd=wt); open(os.path.join(wt, "f"), "a").write("two\n")
g("commit", "-qam", "Build: half of it", cwd=wt); g("push", "-q", "origin", br, cwd=wt)
h, sid, t = q.host_name(), "s-%s-0000-0000" % case, q.now()
RANK = {"force": "force", "low": "low", "high": "high",
        "limitlow": "low", "limithigh": "high", "limitforce": "force"}   # a case named for a rank: the entry (and record) hold it
st = {"session": sid, "branch": br, "repo": wt, "topic": topic, "wt": wt, "brief": brief, "started": t - 600, "model": "opus-x",
      "effort": "max", "prio": RANK.get(case, "low" if case in ("entryless", "limitentryless") else "normal"),
      "depth": 2, "pid": 1, "proc_start": "x", "mode": "rc"}
if case in ("basic", "limitnorm"):
    # a run dispatched with --model-why: its record keeps the reason, so its pair is a pin the requeue carries; every
    # other case's record is unreasoned, a default no requeue turns into a typed pin (model-pin-why)
    st["model_why"] = "test: measure this exact pair"
if case == "confidential":
    st["origin"] = "vault"
d = q.logdir() / "run-seed-runs"; d.mkdir(parents=True, exist_ok=True)
path = str(d / ("%s.json" % case)); json.dump(st, open(path, "w"))
f = q.Fleet(url)
if case == "tipword":
    # another host's running entry, unseen past a sweep, whose branch tip is that host's requeue (or not)
    e = {"id": "e-" + case, "key": q.key_of(wt, br), "repo": q.repo_word(wt), "branch": br, "topic": topic, "priority": "normal",
         "state": "running", "running_on": "studio", "claimed_by": "studio", "claimed_at": t - 3600, "seen_at": t - 1500,
         "session": "" if sys.argv[5] == "nosid" else "s-other", "host": "", "queued_at": t - 4000, "args": [], "env": {}}
    f.do([{"op": "put", "key": e["key"], "entry": e}], "seed")
    open(os.path.join(wt, brief), "a").write("\n## Continue from here\n")
    words = {"own": "Requeue: %s from studio" % topic, "other": "Build: more", "old": "Requeue: %s from studio" % topic}
    # the host-free subject: the trailer's key of the entry's session is the word, and any other is none
    free = "Requeue: %s\n\nCut by hand.\n\nRequeue-Session: %%s" % topic
    words.update(key=free % q.siderefs.branch_key("s-other"), otherkey=free % q.siderefs.branch_key("s-else"),
                 none=free % "none", nosid=free % "none", bare="Requeue: %s" % topic)
    env = dict(os.environ, GIT_COMMITTER_DATE="@%d" % (t - 7200)) if sys.argv[5] == "old" else None
    subprocess.run(["git", "commit", "-qam", words[sys.argv[5]]], cwd=wt, env=env, check=True)
    g("push", "-q", "origin", br, cwd=wt)
    g("checkout", "-q", "main", cwd=wt)   # the sweeping host's clone of the repo: the branch is not its checkout
    os.environ["DISPATCH_HOST"] = "laptop"
    ctx = q.argparse.Namespace(host="laptop", cap=3, launchctl=sys.argv[6], prefix="org.example.claude", jobbin="/nonexistent", rch="")
    q.claim = lambda ctx, out=None: []
    q.poll_tend = lambda *a, **k: None
    q.cmd_sweep(ctx, ctx)
    ent = f.entries().get(e["key"]) or {}
    assert ent.get("requeued_sessions") == ({"s-other": "studio"} if e["session"] and ent.get("state") == "queued" else None), ent
    print("W state=%s from=%s prio=%s args=%s" % (ent.get("state"), ent.get("requeued_from"), ent.get("priority"), ",".join(ent.get("args") or [])))
    sys.exit(0)
free = case.endswith("free")   # the host-free forms: the switch on, as S9 leaves every host
switch = os.path.join(os.environ["REGATTA_CONFIG"], q.siderefs.SWITCH)
if free:
    open(switch, "w").write("on\n")
    # a run cut in its first turn: the launch prompt, which names all three, still waits for a checkpoint to quote it
    queued = os.path.join(wt, ".git", "claude", "prompts.json")
    os.makedirs(os.path.dirname(queued), exist_ok=True)
    json.dump([{"session": sid, "prompt": "You are an unattended session started by dispatch on %s. Your worktree is %s on branch %s." % (h, wt, br)},
               {"session": sid, "prompt": "use the v2 schema"}], open(queued, "w"))
if case not in ("entryless", "limitentryless", "entrylessfree"):
    e = {"id": "e-" + case, "key": q.key_of(wt, br), "repo": q.repo_word(wt), "branch": br, "topic": topic,
         "priority": RANK.get(case, "normal"), "state": "running", "running_on": h, "claimed_by": h,
         "claimed_at": t - 700, "seen_at": t - 60, "session": sid, "host": h if case in ("pinned", "limitpinned", "limitloginpinned") else "", "queued_at": t - 800,
         "pin_kind": "login" if case == "limitloginpinned" else ("host" if case in ("pinned", "limitpinned") else ""),
         "args": ["--model", "opus", "--note", "keep me"] + (["--account", "auto"] if case == "limitpinned" else ["--account", "sec"] if case == "limitloginpinned" else []) + (["--priority", RANK[case]] if case in RANK else []), "env": {"DISPATCH_DEPTH": "2"}}
    f.do([{"op": "put", "key": e["key"], "entry": e}], "seed")
# the turn's dirt: a changed file and a new one
open(os.path.join(wt, "f"), "a").write("three, uncommitted\n"); open(os.path.join(wt, "new.txt"), "w").write("new\n")
if case == "held":
    # origin refuses this push (a hook), so the op must wait in the outbox for the branch
    hk = os.path.join(o, "hooks", "pre-receive"); open(hk, "w").write("#!/bin/sh\nexit 1\n"); os.chmod(hk, 0o755)
real = q.rc_mod()
seen = {}
class RC:
    def __getattr__(self, n):
        return getattr(real, n)
    def live(self, reap=True):
        return [(path, json.load(open(path)))]
    def warm(self, s):
        return case in ("warm", "warmlid")
    def parked(self, s):
        return case in ("warm", "warmlid", "waiting")
    def limit_turn(self, s, rec=None):
        return {"text": "You've hit your 5-hour limit", "at": t, "uuid": "stop"} if case.startswith("limit") else None
    def login_turn(self, s, rec=None):
        return {"text": "Please run /login", "at": t, "uuid": "stop"} if case == "loginfree" else None
    def last_answer(self, s, record=None):
        return "Half built.\nTier: principal-architect\nNext: the rest."
    def end_run(self, p, s, reason):
        seen["outbox"] = len(q.outbox_files())
        if case == "endfail":
            raise OSError("its record went away")
        cur = json.load(open(p)); cur.update(ended=int(time.time()), end_reason=reason); json.dump(cur, open(p, "w"))
        seen["reason"] = reason
        if case == "midsweep":
            # a sweep of this host between the end and the op: the entry stays (a requeued end is no run's end)
            r = subprocess.run([sys.executable, sys.argv[1], "sweep", "--host", h, "--launchctl", sys.argv[6], "--cap", "0"],
                               capture_output=True, text=True)
            seen["midsweep"] = (q.Fleet(url).entries().get(q.key_of(wt, br)) or {}).get("state")
        return 0
q.rc_mod = lambda: RC()
if case == "unattended":
    os.environ["CLAUDE_UNATTENDED"] = "dispatch"
argv = (["requeue", "--all", "--host", h, "--launchctl", sys.argv[6]]
        + (["--why", "lid"] if case in ("warmlid", "lidbusy", "lidfree") else ["--why", "login"] if case == "loginfree"
           else ["--why", "limit"] if case.startswith("limit") else []))
if case == "offline":
    q.home = lambda: os.path.join(root, "no-such.git")
rc = q.main(argv)
k = q.key_of(wt, br)
ent = q.Fleet(url).entries().get(k) or {}
rec = json.load(open(path))
log = g("log", "--format=%s", "-n", "3", br, cwd=wt).splitlines()
for kv in (("rc", rc), ("state", ent.get("state")), ("from", ent.get("requeued_from")), ("on", ent.get("running_on")),
           ("prio", ent.get("priority")), ("args", ",".join(ent.get("args") or [])), ("model_why", ent.get("model_why")),
           ("ended", bool(rec.get("ended"))),
           ("reason", (rec.get("end_reason") or "-").split(" (")[0]), ("full_reason", rec.get("end_reason") or "-"),
           ("outbox_at_end", seen.get("outbox")),
           ("outbox_now", len(q.outbox_files())), ("dirty", bool(g("status", "--porcelain", cwd=wt))), ("head", (log or ["-"])[0]),
           ("wip", (log[1:2] or ["-"])[0].split(":")[0]), ("midsweep", seen.get("midsweep")),
           ("skip", ",".join(sorted(ent.get("refused_by") or {}))), ("author", g("log", "-1", "--format=%an", br, cwd=wt)),
           ("origin_eq", g("rev-parse", br, cwd=wt) == (g("ls-remote", "origin", "refs/heads/" + br, cwd=wt).split() or [""])[0])):
    print("W %s=%s" % kv)
print("W cut=%s" % json.dumps(ent.get("requeued_sessions")))
if free:
    os.remove(switch)
    assert not os.path.exists(queued), "the cut session's prompts stay queued"
    # what the branch now shows: its messages and its brief; and the sweep's own reader on that tip
    shown = g("log", "--format=%B", "main.." + br, cwd=wt) + open(os.path.join(wt, brief)).read()
    assert wt not in shown and "started by dispatch" not in shown and "> use the v2 schema" in shown, shown
    e = {"repo": wt, "branch": br, "topic": topic, "running_on": h, "claimed_at": t - 700, "session": sid}
    tip = q.tip_word(e)
    print("W free=%s %s %s %s" % (h in shown, tip == g("rev-parse", br, cwd=wt), q.tip_word(dict(e, session="s-else")), q.tip_login(e, tip or "HEAD")))
print("BRIEF " + open(os.path.join(wt, brief)).read().replace("\n", "|"))
print("WIPFILES " + ",".join(sorted(g("show", "--name-only", "--format=", br + "~1", cwd=wt).split())))
PYRQ
rq() { DISPATCH_HOST=laptop python3 "$T/rq.py" "$QB" "$T/queue.git" "$@" "$T/rq" "${RQX:-}" "$T/launchctl"; }
rqw() { printf '%s\n' "$1" | grep "^W $2=" | cut -d= -f2-; }
mkdir -p "$T/rq"; rm_own "$HA/Library/Caches/run-seed/queue/outbox"
out=$(rq basic 2>&1); w=$out
check "$(rqw "$w" rc)/$(rqw "$w" state)/$(rqw "$w" from)/$(rqw "$w" on)" "0/queued/laptop/None" "S10 --requeue: a busy run's entry is queued again for any host, stamped requeued_from, running_on cleared"
check "$(rqw "$w" outbox_at_end)/$(rqw "$w" outbox_now)" "1/0" "  …its op in the outbox before the run ended, gone once the tip was on origin"
check "$(rqw "$w" ended)/$(rqw "$w" reason)" "True/requeued from laptop" "  …the run ended, its reason opening \`requeued\` (the fire path's skip)"
check "$(rqw "$w" dirty)/$(rqw "$w" wip)" "False/wip" "  …every cut file in the WIP commit, the worktree clean"
check "$(echo "$out" | grep '^WIPFILES')" "WIPFILES f,new.txt" "  …the WIP commit holds the changed file and the new one"
check "$(rqw "$w" head)/$(rqw "$w" origin_eq)" "Requeue: rq-basic from laptop/True" "  …the brief's section committed as the host's word, and pushed"
check "$(rqw "$w" author)" "t" "  …in the user's own git identity, never the queue clone's"
check "$(rqw "$w" skip)" "laptop" "  …by hand, this Mac skips it the hour, or its own poll claims it back before the lid shuts"
check "$(rqw "$w" args)" "--note,keep me,--model,opus-x,--effort,max,--model-why,test: measure this exact pair,--priority,force" "  …a reasoned record's model, effort and reason carried over the entry's own --model, its other flags kept, the rank in them"
check "$(rqw "$w" model_why)" "test: measure this exact pair" "  …the entry's model_why field read from the carried flag"
check "$(rqw "$w" prio)" "force" "  …a normal entry goes back at force, in the entry and in its --priority (the owner, 2026-10-30)"
b=$(echo "$out" | grep '^BRIEF ')
case "$b" in *"## Continue from here (requeued from laptop, "*"Build: half of it"*"uncommitted: in "*", new.txt"*"  > Tier: principal-architect"*"transcript: session=s-basic-0000-0000 host=laptop archive=projects/transcripts/rq-basic/"*) r=ok;; *) r="$b";; esac
check "$r" ok "  …the brief's section: the run's commits, the WIP files, the last reply quoted, the transcript: pointer"
check "$(rqw "$w" cut)" '{"s-basic-0000-0000": "laptop"}' "node-identity-redo S6: the entry keeps the cut session's host, for a pointer that names none"
# wharf-runs/neutral-side-refs on: nothing the requeue pushes names this host, and the sweep still reads the tip as this run's word
for c in free lidfree limitfree loginfree entrylessfree; do
  out=$(rq $c 2>&1); w=$out; l=False; [ $c != loginfree ] || l=True
  check "$(rqw "$w" state)/$(rqw "$w" head)/$(rqw "$w" cut)/$(rqw "$w" free)" "queued/Requeue: rq-$c/{\"s-$c-0000-0000\": \"laptop\"}/False True None $l" "  the switch on ($c): no host in the messages or the brief, the tip read by its session's key, the host kept on the entry"
done
b=$(echo "$out" | grep '^BRIEF ')
case "$b" in *"## Continue from here (requeued 2"*"was cut by hand and handed back"*"|transcript: session=s-entrylessfree-0000-0000 archive=projects/transcripts/rq-entrylessfree/|"*"pickup transcript <this branch>"*) r=ok;; *) r="$b";; esac
check "$r" ok "  …the brief's section, its transcript: pointer with no host="
for c in low high force; do
  w=$(rq $c 2>&1)
  check "$(rqw "$w" state)/$(rqw "$w" prio)/$(rqw "$w" args)" "queued/force/--note,keep me,--model,opus,--model-why,legacy typed pin: queued before model-pin-why,--priority,force" "  a $c entry is requeued at force, its --priority flag too; its own typed --model with no reason (queued before model-pin-why) kept under the legacy reason"
done
w=$(rq entryless 2>&1)
check "$(rqw "$w" state)/$(rqw "$w" from)/$(rqw "$w" prio)/$(rqw "$w" args)" "queued/laptop/force/--priority,force" "  a run with no entry (its record low): a put built from it, at force, queued for any host; its unreasoned model is no pin"
w=$(rq unattended 2>&1)
check "$(rqw "$w" rc)/$(rqw "$w" state)/$(rqw "$w" ended)" "2/running/False" "  an unattended caller is refused, nothing ended"
w=$(rq offline 2>&1)
check "$(rqw "$w" rc)/$(rqw "$w" state)/$(rqw "$w" ended)/$(rqw "$w" outbox_now)" "3/running/False/0" "  by hand with the home unreachable: exit 3, nothing ended, nothing owed"
for c in warmlid waiting pinned confidential; do
  w=$(rq $c 2>&1)
  check "$(rqw "$w" rc)/$(rqw "$w" state)/$(rqw "$w" ended)" "0/running/False" "  a $c run is left as it is, named"
done
w=$(rq endfail 2>&1)
check "$(rqw "$w" state)/$(rqw "$w" outbox_now)" "running/1" "  a run whose end raised: its op stays owed (the replay judges its record), its entry untouched"
rm_own "$HA/Library/Caches/run-seed/queue/outbox"   # its owed op is that case's alone
w=$(rq lidbusy 2>&1)
check "$(rqw "$w" state)/$(rqw "$w" from)/$(rqw "$w" skip)/$(rqw "$w" outbox_now)" "queued/laptop//0" "  at a sleep: the entry from the last fetch, queued again with no skip of this Mac"
w=$(rq warm 2>&1)
check "$(rqw "$w" state)/$(rqw "$w" ended)/$(rqw "$w" reason)" "running/True/idle — warm, ended by dispatch --requeue" "  a warm run by hand: its normal idle end, never requeued"
w=$(rq midsweep 2>&1)
check "$(rqw "$w" midsweep)/$(rqw "$w" state)" "running/queued" "  a sweep between the end and the op leaves the entry (a requeued end is no run's end); the op then lands"
w=$(rq held 2>&1)
check "$(rqw "$w" state)/$(rqw "$w" outbox_now)/$(rqw "$w" origin_eq)" "running/1/False" "  origin refuses the push: the op stays owed in the outbox, the entry untouched"
rm -f "$T/rq/rq-held.git/hooks/pre-receive"
# two days on: an owed op is never dropped by age (a lid shut over a weekend is its case)
DISPATCH_QUEUE_NOW=$(( $(date +%s) + 172800 )) DISPATCH_HOST=laptop python3 "$QB" sweep --host laptop "${QC[@]}" --cap 0 > "$T/out" 2>&1
check "$("${QGIT[@]}" show "refs/regatta/queue:queue/rq-held--rq-held.json" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin).get("state"))')/$(git -C "$T/rq/rq-held" rev-parse claude/laptop/2026-10-30-rq-held)" \
  "queued/$(git -C "$T/rq/rq-held" ls-remote origin refs/heads/claude/laptop/2026-10-30-rq-held | cut -f1)" "  …the next sweep, two days on, pushes the branch first, then writes the op"
# the op's cond is its claim's: a later claim of the same entry (its id kept) by the same host is never set back
cat > "$T/rq2.py" <<'PYRQ2'
import importlib.machinery as m, importlib.util as u, json, os, sys
l = m.SourceFileLoader("dq", sys.argv[1]); q = u.module_from_spec(u.spec_from_loader("dq", l)); l.exec_module(q)
e = {"id": "e1", "state": "running", "running_on": "laptop", "claimed_at": 5000, "session": "s2"}
op = {"op": "requeue", "key": "k", "host": "laptop", "at": 6000, "cond": {"id": "e1", "running_on": "laptop", "claimed_at": 1000, "session": "s1"}}
d8 = {"op": "requeue", "key": "k", "host": "laptop", "at": 6000, "cond": {"id": "e1", "state": "running", "running_on": "laptop", "claimed_at": 1000}}
print(q.apply_op({"k": dict(e)}, op)[1], q.apply_op({"k": dict(e)}, d8)[1], end=" ")
# an owed op whose run ended its own way (the verb died before ending it): dropped at the replay, never written
p = os.path.join(sys.argv[2], "rec2.json")
json.dump({"ended": 1, "end_reason": "idle 61 min"}, open(p, "w"))
print(q.hold_waits({"key": "k", "hold": {"record": p, "pid": None}}), end=" ")
json.dump({"ending": "requeued from laptop (lid)"}, open(p, "w"))
print(q.hold_waits({"key": "k", "hold": {"record": p, "pid": None}}), end=" ")
# origin's four states against an owed tip: behind it (pushed, then held), past it, diverged, gone
json.dump({"ended": 1, "end_reason": "requeued from laptop (lid)"}, open(p, "w"))
import subprocess as sp
def g(*a, cwd=None):
    return sp.run(["git"] + list(a), cwd=cwd, capture_output=True, text=True).stdout.strip()
o, w, w2 = (os.path.join(sys.argv[2], x) for x in ("ho.git", "hw", "hw2"))
g("init", "-q", "--bare", o); g("clone", "-q", o, w)
b = "claude/laptop/2026-10-30-hold"
g("checkout", "-qb", b, cwd=w); open(os.path.join(w, "f"), "w").write("1\n"); g("add", "f", cwd=w); g("commit", "-qm", "c1", cwd=w)
g("push", "-q", "origin", b, cwd=w)
open(os.path.join(w, "f"), "a").write("2\n"); g("commit", "-qam", "c2", cwd=w)
tip = g("rev-parse", "HEAD", cwd=w)
op = lambda: {"key": "k", "hold": {"record": p, "pid": None, "wt": w, "branch": b, "tip": tip}}
r1 = q.hold_waits(op()); on1 = g("ls-remote", "origin", "refs/heads/" + b, cwd=w).split()[0] == tip
g("clone", "-q", "-b", b, o, w2); open(os.path.join(w2, "f"), "a").write("3\n"); g("commit", "-qam", "c3", cwd=w2); g("push", "-q", "origin", b, cwd=w2)
r2 = q.hold_waits(op())
g("checkout", "-q", "--orphan", "other", cwd=w2); g("commit", "-qm", "unrelated", cwd=w2); g("push", "-qf", "origin", "other:" + b, cwd=w2)
r3 = q.hold_waits(op())
g("push", "-q", "origin", ":" + b, cwd=w2)
r4 = q.hold_waits(op())
print(r1, on1, r2, r3, r4)
PYRQ2
check "$(python3 "$T/rq2.py" "$QB" "$T" 2>&1)" "moved moved drop its run is not ended yet None True None drop drop" \
  "  an owed op, or a D8-B one, never sets a later claim back; dropped when its run ended its own way, held while it is not ended; origin behind the tip: pushed; past it: held; diverged or gone: dropped, never pushed back"
# a requeued run whose op the replay dropped (gone, diverged) is removed by its host's sweep, never left running
# for good; one whose op is still owed stays (S10's finish review)
cat > "$T/rq3.py" <<'PYRQ3'
import importlib.machinery as m, importlib.util as u, json, os, sys, argparse
l = m.SourceFileLoader("dq", sys.argv[1]); q = u.module_from_spec(u.spec_from_loader("dq", l)); l.exec_module(q)
f = q.Fleet(sys.argv[2]); t = q.now()
d = q.logdir() / "run-seed-runs"; d.mkdir(parents=True, exist_ok=True)
q.claim = lambda ctx, out=None: []
q.poll_tend = lambda *a, **k: None
q._HOST = "laptop"
ctx = argparse.Namespace(host="laptop", cap=3, launchctl="/usr/bin/true", prefix="org.example.claude", jobbin="/nonexistent", rch="")
out = []
for topic, owe in (("strand", False), ("owed", True)):
    repo = os.path.join(os.environ["HOME"], "r"); br = "claude/laptop/2026-10-30-" + topic; k = q.key_of(repo, br)
    e = {"id": topic, "key": k, "repo": q.repo_word(repo), "branch": br, "topic": topic, "priority": "normal",
         "state": "running", "running_on": "laptop", "claimed_by": "laptop", "claimed_at": t - 4000, "seen_at": t - 3000,
         "session": "s-" + topic, "host": "", "queued_at": t - 5000, "args": [], "env": {}}
    f.do([{"op": "put", "key": k, "entry": e}], "seed")
    json.dump({"session": "s-" + topic, "branch": br, "repo": repo, "topic": topic, "started": t - 3900, "ended": t - 3000,
               "end_reason": "requeued from laptop (lid)", "ending": "requeued from laptop (lid)", "queue": "fleet:" + k},
              open(str(d / (topic + ".json")), "w"))
    if owe:
        q.outbox_add({"op": "requeue", "key": k, "host": "laptop", "at": t, "cond": {"id": topic, "running_on": "laptop"},
                      "hold": {"record": str(d / (topic + ".json")), "pid": os.getpid(),
                               "pstart": q.rc_mod().proc_start(os.getpid())}})   # its verb still running: the op waits
    q.cmd_sweep(ctx, ctx)
    out.append("%s=%s" % (topic, (f.entries().get(k) or {}).get("state")))
print(" ".join(out))
PYRQ3
mkdir -p "$T/rq3/home" "$T/rq3/cfg/wharf-runs" && git init -q --bare "$T/rq3/queue.git" && echo "$T/rq3/queue.git" > "$T/rq3/cfg/wharf-runs/queue-repo" && echo off > "$T/rq3/cfg/wharf-runs/hosts-sample" && mkdir -p "$T/rq3/cfg/lighthouse" && echo off > "$T/rq3/cfg/lighthouse/ff-sweep"   # no real sampler, nor a real detached checkout pass, from the sweep
check "$(cd "$T/rq3" && HOME="$T/rq3/home" REGATTA_CONFIG="$T/rq3/cfg" DISPATCH_HOST=laptop DISPATCH_POWER=off python3 "$T/rq3.py" "$QB" "$T/rq3/queue.git" 2>&1 | tail -1)" \
  "strand=None owed=running" "  …a requeued run whose op was dropped is removed by its host's sweep; one whose op is owed stays running"
RQX=own; w=$(rq tipword 2>&1 | grep "^W ")
check "$w" "W state=queued from=studio prio=normal args=" "S10 D8-B: a host unseen a sweep whose branch tip is its own Requeue: commit — its entry is queued again, at its own rank (a subject is no word for force)"
RQX=other; w=$(rq tipword 2>&1 | grep "^W ")
check "$w" "W state=running from=None prio=normal args=" "  …any other tip is no word: it stays running (silence proves nothing)"
RQX=key; w=$(rq tipword 2>&1 | grep "^W ")
check "$w" "W state=queued from=studio prio=normal args=" "  a host-free Requeue: tip whose Requeue-Session is the entry's session: queued again alike"
RQX=nosid; w=$(rq tipword 2>&1 | grep "^W ")
check "$w" "W state=queued from=studio prio=normal args=" "  …and one that says none, where the entry holds no session"
for RQX in otherkey none bare; do w=$(rq tipword 2>&1 | grep "^W ")
check "$w" "W state=running from=None prio=normal args=" "  …one that names another session, none, or carries no trailer ($RQX) is no word"; done
RQX=old; w=$(rq tipword 2>&1 | grep "^W ")
check "$w" "W state=running from=None prio=normal args=" "  …a Requeue: tip older than the claim is a requeue the host took back: ignored"
unset RQX
# an orphan's end (its watcher gone) claims at finish() — never when it was requeued: its Mac is about to sleep
cat > "$T/fin.py" <<'PYFIN'
import importlib.machinery as m, importlib.util as u, json, sys
l = m.SourceFileLoader("rc", sys.argv[1]); rc = u.module_from_spec(u.spec_from_loader("rc", l)); l.exec_module(rc)
said = []
rc.queue_claim = lambda why, at=None: said.append(why)
rc.ask_guard = lambda st: None
for reason in ("requeued from laptop (lid)", "idle 61 min"):
    p = sys.argv[2] + "/fin.json"
    st = {"session": "s-fin", "watcher": 999999, "watcher_start": "x"}
    json.dump(st, open(p, "w"))
    rc.finish(p, st, reason)
print(len(said), "idle" in (said or [""])[0])
PYFIN
check "$(python3 "$T/fin.py" "$B/dispatch-rc" "$T" 2>/dev/null | tail -1)" "1 True" "S10: an orphaned run's finish() claims nothing when it was requeued, and claims after any other end"
out=$(rq limitnorm 2>&1); w=$out
check "$(rqw "$w" state)/$(rqw "$w" prio)/$(rqw "$w" args)/$(rqw "$w" skip)/$(rqw "$w" full_reason)" \
  "queued/normal/--note,keep me,--model,opus-x,--effort,max,--model-why,test: measure this exact pair//requeued from laptop (limit)" \
  "limit-stop-requeue: --why limit re-queues a normal entry at normal (no --priority force, no host skip), its reasoned pair kept"
b=$(echo "$out" | grep '^BRIEF ')
case "$b" in *"## Continue from here (requeued from laptop, "*"was cut as its login on laptop hit a usage limit and handed back to the queue"*) r=ok;; *) r="$b";; esac
check "$r" ok "  …the brief's section names the usage-limit stop"
for pair in "limitlow:low:--note,keep me,--model,opus,--model-why,legacy typed pin: queued before model-pin-why,--priority,low" \
            "limithigh:high:--note,keep me,--model,opus,--model-why,legacy typed pin: queued before model-pin-why,--priority,high" \
            "limitforce:force:--note,keep me,--model,opus,--model-why,legacy typed pin: queued before model-pin-why,--priority,force"; do
  c="${pair%%:*}"; rest="${pair#*:}"; p="${rest%%:*}"; a="${rest#*:}"
  w=$(rq "$c" 2>&1)
  check "$(rqw "$w" state)/$(rqw "$w" prio)/$(rqw "$w" args)/$(rqw "$w" skip)" "queued/$p/$a/" "  --why limit keeps a $p entry's priority and args, with no host skip; its own typed --model with no reason (queued before model-pin-why) kept under the legacy reason"
done
w=$(rq limitpinned 2>&1)
check "$(rqw "$w" state)/$(rqw "$w" prio)/$(rqw "$w" skip)" "queued/normal/" "  --why limit re-queues a host-pinned entry too so another login here can take it"
w=$(rq limitloginpinned 2>&1)
check "$(rqw "$w" rc)/$(rqw "$w" state)/$(rqw "$w" ended)" "0/running/False" "  --why limit leaves a login-pinned (--account) entry as it is so it does not loop on its exhausted login"
w=$(rq limitentryless 2>&1)
check "$(rqw "$w" state)/$(rqw "$w" prio)/$(rqw "$w" args)" "queued/low/--priority,low" "  --why limit on a run with no entry keeps its priority (low) without pinning an unreasoned recorded model"

cat > "$T/limit_landing.py" <<'PYLAND'
import json, pathlib, re, sys
source = pathlib.Path(sys.argv[1]).read_text()
start = 'text, errored = "", False\ntry:\n    with open(hits[0])'
assert source.count(start) == 1
reader = start + source.split(start, 1)[1].split('\nif not text and errored:', 1)[0]
path = pathlib.Path(sys.argv[2]) / "landing-limit.jsonl"
for model, flagged, said, expected, errored in (
        ("claude", False, "You've hit your 5-hour limit", "You've hit your 5-hour limit", False),
        ("claude", True, "You've hit your 5-hour limit", "", True),
        ("<synthetic>", False, "You've hit your weekly limit", "", True),
        ("claude", False, "Built.", "Built.", False)):
    path.write_text(json.dumps({"type": "assistant", "isApiErrorMessage": flagged,
        "message": {"model": model, "content": [{"type": "text", "text": said}]}}, separators=(",", ":")) + "\n")
    ns = {"hits": [str(path)], "json": json, "re": re}
    exec(compile(reader, sys.argv[1], "exec"), ns)
    assert (ns["text"], ns["errored"]) == (expected, errored), ns
print("4 landing provenance cases passed")
PYLAND
check "$(python3 "$T/limit_landing.py" "$B/dispatch" "$T")" "4 landing provenance cases passed" \
  "the landing reader keeps ordinary quoted limit text and rejects only synthetic or flagged stops"

cat > "$T/limit_fallback.py" <<'PYFALL'
import importlib.machinery as m, importlib.util as u, json, os, subprocess, sys, time
loader = m.SourceFileLoader("fallback_rc", sys.argv[1])
d = u.module_from_spec(u.spec_from_loader(loader.name, loader)); loader.exec_module(d)
root = os.path.join(sys.argv[2], "fallback-cases"); os.makedirs(root)
class NextPass(BaseException):
    pass
def stop_on_poll(seconds):
    raise NextPass
# A copy of the time module: patching d.time.sleep in place would patch the shared
# time.sleep, which subprocess's timed waits call too (the module's own learning).
d.time = __import__("types").SimpleNamespace(**vars(time))
d.time.sleep = stop_on_poll
d.same = lambda st: True
d.watcher_gone = lambda st: True
d.queue_home_set = lambda: True
d.parked = lambda st: False
d.hold_awake = lambda want: None
d.lands_after = lambda *args: False
d.record_limit_exhaustion = lambda *args: False
d.last_kind = lambda *args: None
d.api_error_turn = lambda *args: None
read_record = d.session_record
total = 0
for caller, status in (("watch", "idle"), ("watch", "waiting"), ("orphan", "idle")):
    for trigger in ("refused", "timeout"):
        for change in ("busy", "new-stop", "session", "pid", "start", "ending", "missing", "unreadable", "unchanged"):
            name = "%s-%s-%s-%s" % (caller, status, trigger, change)
            cfg = os.path.join(root, name)
            os.makedirs(os.path.join(cfg, "sessions")); os.makedirs(os.path.join(cfg, "projects", "x"))
            path = os.path.join(cfg, "run.json")
            registry = os.path.join(cfg, "sessions", "999991.json")
            transcript = os.path.join(cfg, "projects", "x", name + ".jsonl")
            st = {"pid": 999991, "proc_start": "original", "session": name, "config_dir": cfg,
                  "mode": "rc", "repo": root, "topic": name, "brief": "brief.md", "started": int(time.time()) - 60}
            json.dump(st, open(path, "w"))
            rec = {"pid": st["pid"], "sessionId": name, "status": status, "statusUpdatedAt": int((time.time() - 2) * 1000)}
            json.dump(rec, open(registry, "w"))
            entry = {"type": "assistant", "uuid": "original-stop", "timestamp": "2026-11-16T01:00:00Z",
                     "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "You've hit your 5-hour limit"}]}}
            open(transcript, "w").write(json.dumps(entry) + "\n")
            events, rereads = [], []
            attempted = [False]
            def fresh_record(s):
                if attempted[0]:
                    rereads.append(s["session"])
                return read_record(s)
            d.session_record = fresh_record
            def requeue(argv, **kwargs):
                assert "--requeue" in argv
                attempted[0] = True
                if change == "busy":
                    json.dump(dict(rec, status="busy"), open(registry, "w"))
                elif change == "new-stop":
                    with open(transcript, "a") as f:
                        f.write(json.dumps(dict(entry, uuid="new-stop")) + "\n")
                elif change in ("session", "pid", "start", "ending"):
                    key, value = {"session": ("session", "replacement"), "pid": ("pid", 999992),
                                  "start": ("proc_start", "replacement"), "ending": ("ending", "another end")}[change]
                    json.dump(dict(st, **{key: value}), open(path, "w"))
                elif change == "missing":
                    os.unlink(path)
                elif change == "unreadable":
                    open(path, "w").write("{broken")
                if trigger == "timeout":
                    raise subprocess.TimeoutExpired(argv, 180)
                return subprocess.CompletedProcess(argv, 0, stdout="left: login pinned", stderr="")
            d.subprocess.run = requeue
            d.close_window = lambda s: events.append("close")
            d.end_session = lambda s: events.append("signal") or True
            d.finish = lambda *args, **kwargs: events.append("finish")
            try:
                if caller == "watch":
                    d.watch_loop(path, dict(st), time.time(), True, time.time() - 60)
                else:
                    d.reap_orphan(path, dict(st))
            except NextPass:
                pass
            assert attempted[0], name
            assert events == (["close", "signal", "finish"] if change == "unchanged" else []), (name, events)
            if change in ("busy", "new-stop", "unchanged"):
                assert rereads, name
            total += 1
# A waiting stop may clear between the watcher's first read and its end reread. Even an idle
# replacement turn must not inherit the stop's zero-second idle limit.
for text in ("You've hit your weekly limit", "Not logged in · Please run /login"):
    for status_after in ("busy", "idle", "waiting"):
        rec["status"] = "waiting"
        json.dump(st, open(path, "w"))
        entry["message"]["content"][0]["text"] = text
        open(transcript, "w").write(json.dumps(entry) + "\n")
        events, reads = [], []
        def wake_on_reread(s):
            reads.append(s)
            if len(reads) >= 3:
                open(transcript, "w").write(json.dumps({"type": "user", "message": {"content": "Continue"}}) + "\n")
                return dict(rec, status=status_after)
            return rec
        d.session_record = wake_on_reread
        d.requeue_limit = lambda *args, **kwargs: events.append("requeue")
        d.login_stop_end = lambda *args: events.append("login")
        try:
            d.watch_loop(path, dict(st), time.time(), True, time.time() - 60)
        except NextPass:
            pass
        assert len(reads) >= 3 and not events, (text, status_after, events)
        total += 1
print("FALLBACK cases=%d" % total)
PYFALL
check "$(python3 "$T/limit_fallback.py" "$B/dispatch-rc" "$T" | tail -1)" "FALLBACK cases=60" \
  "idle and waiting watcher fallbacks, and orphan fallbacks, revalidate identity, status and the exact stop after refusal or timeout"

cat > "$T/limit_snapshot.py" <<'PYSNAPSHOT'
import importlib.machinery as m, importlib.util as u, json, os, sys, time
loader = m.SourceFileLoader("snapshot_rc", sys.argv[1])
d = u.module_from_spec(u.spec_from_loader(loader.name, loader)); loader.exec_module(d)
root = os.path.join(sys.argv[2], "snapshot-cases"); os.makedirs(root)
class NextPass(BaseException):
    pass
def stop_on_poll(seconds):
    raise NextPass
# A copy of the time module: patching d.time.sleep in place would patch the shared
# time.sleep, which subprocess's timed waits call too (the module's own learning).
d.time = __import__("types").SimpleNamespace(**vars(time))
d.time.sleep = stop_on_poll
d.same = lambda st: True
d.parked = lambda st: False
d.hold_awake = lambda want: None
d.lands_after = lambda *args: False
d.left_behind = lambda rec: None
d.said_its_end = lambda *args: False
d.handed_said = lambda *args: False
d.last_kind = lambda *args: None
d.api_error_turn = lambda *args: None
real_limit, real_login = d.limit_turn, d.login_turn
total, failures = 0, []
for kind, text in (("limit", "You've hit your weekly limit"), ("login", "Not logged in · Please run /login")):
    for timing in ("earlier-clear", "recovery-clear", "intermediate-wait", "unchanged-wait", "ordinary-idle"):
        name = "%s-%s" % (kind, timing)
        cfg = os.path.join(root, name); os.makedirs(cfg)
        path, transcript = os.path.join(cfg, "run.json"), os.path.join(cfg, "turn.jsonl")
        st = {"pid": 999991, "proc_start": "fixture", "session": name, "config_dir": cfg,
              "repo": root, "topic": name, "brief": "brief.md", "started": time.time() - 60}
        json.dump(st, open(path, "w"))
        stop = {"type": "assistant", "uuid": name, "timestamp": "2026-12-08T18:32:25Z",
                "isApiErrorMessage": True,
                "message": {"model": "<synthetic>", "content": [{"type": "text", "text": text}]}}
        prompt = {"type": "user", "message": {"content": "Continue"}}
        def write_turn(entry):
            open(transcript, "w").write(json.dumps(entry) + "\n")
        write_turn(prompt if timing in ("intermediate-wait", "ordinary-idle") else stop)
        rec = {"sessionId": name, "status": "waiting", "statusUpdatedAt": int((time.time() - 10) * 1000)}
        events, reads, lookups = [], [], []
        def registry(s):
            reads.append(s)
            if timing == "intermediate-wait":
                waiting = len(reads) == 2   # the idle_limit read alone sees a stop
                write_turn(stop if waiting else prompt)
                return dict(rec, status="waiting" if waiting else "idle")
            return dict(rec, status="idle") if timing == "ordinary-idle" else rec
        d.session_record = registry
        d.transcript = lambda *args: transcript
        real_turn = real_limit if kind == "limit" else real_login
        def read_turn(s, record=None):
            lookups.append(s)
            # Lookup 3 is the final guard; lookup 4 was the redundant recovery read. The
            # requeue stand-in also checks the live stop before allowing the run to end.
            if len(lookups) == {"earlier-clear": 3, "recovery-clear": 4}.get(timing):
                write_turn(prompt)
            return real_turn(s, record)
        d.limit_turn, d.login_turn = (read_turn, real_login) if kind == "limit" else (real_limit, read_turn)
        d.record_limit_exhaustion = lambda *args: events.append("exhaustion")
        d.mark_signed_out = lambda *args: events.append("mark") or True
        def requeue(p, s, said, why="limit"):
            events.append("requeue")
            assert why == kind and said == text, (name, why, said)
            current = (d.limit_turn if kind == "limit" else d.login_turn)(s, rec)
            if not current:
                return None
            json.dump(dict(s, ended=time.time()), open(p, "w"))
            return True
        d.requeue_limit = requeue
        d.close_window = lambda s: events.append("close")
        d.end_session = lambda s: events.append("signal") or True
        d.finish = lambda *args, **kwargs: events.append("finish")
        try:
            result = d.watch_loop(path, dict(st), time.time(), True, time.time() - 60)
        except NextPass:
            result = "poll"
        if timing == "unchanged-wait":
            okay = result == 0 and bool(d.load(path).get("ended")) and events.count("requeue") == 1
        else:
            okay = result == "poll" and not d.load(path).get("ended")
            if timing != "recovery-clear":
                okay = okay and "requeue" not in events
        clear_at = {"earlier-clear": 3, "recovery-clear": 4}.get(timing)
        if clear_at:
            okay = okay and len(lookups) >= clear_at and real_turn(st, rec) is None
        if timing == "intermediate-wait":
            okay = okay and len(reads) >= 3
        okay = okay and not set(events).intersection(("close", "signal", "finish"))
        if not okay:
            failures.append((name, result, events))
        total += 1
assert not failures, failures
print("SNAPSHOT cases=%d" % total)
PYSNAPSHOT
check "$(python3 "$T/limit_snapshot.py" "$B/dispatch-rc" "$T" | tail -1)" "SNAPSHOT cases=10" \
  "both stop types keep polling when the recovery lookup clears or an intermediate waiting stop lends idle a zero grace"

fi
# ---- part 1: limit-stop-requeue: dispatch-rc ends a usage-limit stop on the first w
if part_on 1; then
echo "limit-stop-requeue: dispatch-rc ends a usage-limit stop on the first watcher pass, writes the login's exhaustion, re-queues at the entry's priority, and account pick skips the exhausted login"
cat > "$T/limit_tzif.py" <<'PYTZIF'
import importlib.machinery as m, importlib.util as u, json, pathlib, struct, sys, zoneinfo
loader = m.SourceFileLoader("tzif_rc", sys.argv[1])
d = u.module_from_spec(u.spec_from_loader(loader.name, loader)); loader.exec_module(d)
root = pathlib.Path(sys.argv[2]) / "limit-tzif"
(root / "Fixture").mkdir(parents=True)
def header(version):
    return b"TZif" + version + b"\0" * 15 + struct.pack(">6l", 0, 0, 0, 0, 1, 4)
body = struct.pack(">lbb", 0, 0, 0) + b"UTC\0"
# Valid sits five hours west of UTC; the block runs under TZ=JST-9, so local time, UTC and Valid's zone give three resets.
west = struct.pack(">lbb", -18000, 0, 0) + b"EST\0"
resources = {
    "Truncated": (header(b"\0"), struct.error),
    "BadTail": ((header(b"2") + body) * 2 + b"X\nUTC0\n", AssertionError),
    "Valid": (header(b"\0") + west, None),
}
for name, (data, error) in resources.items():
    path = root / "Fixture" / name
    path.write_bytes(data)
    if error:
        try:
            with path.open("rb") as stream:
                zoneinfo.ZoneInfo.from_file(stream)
        except error:
            pass
        else:
            raise AssertionError("fixture did not reproduce %s" % error.__name__)
old_path = zoneinfo.TZPATH
try:
    zoneinfo.reset_tzpath([str(root)])
    zoneinfo.ZoneInfo.clear_cache()
    now = 1800000000
    plain = "Weekly limit resets 3pm"
    local_reset = d.limit_resets_at(plain, now_s=now)
    utc_reset = d.limit_resets_at(plain + " (UTC)", now_s=now)
    d.session_record = lambda st: {"status": "idle"}
    d.RC.idle_hours = lambda rec: 1
    d.idle_limit = lambda *args: 0
    d.watcher_gone = lambda st: True
    # Deep: a key past the import machinery's recursion limit raises RecursionError, a RuntimeError.
    deep = "a/" * 300 + "b"
    try:
        zoneinfo.ZoneInfo(deep)
    except RecursionError:
        pass
    else:
        raise AssertionError("fixture did not reproduce RecursionError")
    zoneinfo.ZoneInfo.clear_cache()
    assert d.limit_resets_at(plain + " (Fixture/Valid)", now_s=now) not in (utc_reset, local_reset)
    for name in ("Truncated", "BadTail", "Missing", "Deep", "Valid", "UTC"):
        zone = {"UTC": "UTC", "Deep": deep}.get(name, "Fixture/" + name)
        text = plain + " (" + zone + ")"
        expected = {"UTC": utc_reset, "Valid": utc_reset + 18000}.get(name, local_reset)
        assert d.limit_resets_at(text, now_s=now) == expected, name
        home = root / name
        st = {"config_dir": str(home), "session": name, "started": now, "probe": True}
        d.limit_turn = lambda *args: {"text": text, "at": now}
        requeued = []
        d.requeue_limit = lambda *args: requeued.append(True) or True
        assert d.reap_orphan(str(home / "run.json"), st), name
        row = json.loads((home / "exhaustion.jsonl").read_text())
        assert row["resets_at"] == expected and row["window"] == "seven_day", (name, row)
        assert requeued == [True], name
finally:
    zoneinfo.reset_tzpath(old_path)
    zoneinfo.ZoneInfo.clear_cache()
print("6 timezone fallback and exhaustion/requeue cases passed")
PYTZIF
check "$(TZ=JST-9 python3 -B "$T/limit_tzif.py" "$B/dispatch-rc" "$T")" "6 timezone fallback and exhaustion/requeue cases passed" \
  "malformed TZif data, a missing zone and a key too deep to import keep exhaustion recording and orphan requeue working; a valid western zone and UTC still parse"
cat > "$T/limstop.py" <<'PYLIM'
import atexit
import threading
from types import SimpleNamespace
import importlib.machinery as m, importlib.util as u, json, os, signal, subprocess, sys, time
rc_path, dq_path, disp_path, acct_path, q_url, root = sys.argv[1:7]
stop_status = sys.argv[7]
_fixture_children = []


def fixture_sleep():
    child = subprocess.Popen(["sleep", "600"])
    _fixture_children.append(child)
    threading.Thread(target=child.wait, daemon=True).start()
    return child


def cleanup_fixture_children():
    for child in _fixture_children:
        if child.poll() is None:
            child.kill()
        child.wait()


atexit.register(cleanup_fixture_children)


l = m.SourceFileLoader("rc", rc_path); d = u.module_from_spec(u.spec_from_loader("rc", l)); l.exec_module(d)
d.time = SimpleNamespace(**vars(time))
d.POLL = 5.0; d.IDLE = 3600.0
ql = m.SourceFileLoader("dq", dq_path); q = u.module_from_spec(u.spec_from_loader("dq", ql)); ql.exec_module(q)
os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
                  DISPATCH_HOST="laptop", DISPATCH_QUEUE_HOME=q_url, ACCOUNT_SETTLE="0")
def g(*a, cwd=None):
    r = subprocess.run(["git"] + list(a), cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("git %s: %s" % (a, r.stderr))
    return r.stdout.strip()

home = os.environ["HOME"]
ha, hb = os.path.join(root, "acct-a"), os.path.join(root, "acct-b")
t0 = q.now()
AT = "@" + "example.com"   # a fixture address built in parts: the publish gate reads a whole one as an e-mail
for hdir, uid, em in ((ha, "aaaa1111-0000-4000-8000-000000000000", "a" + AT),
                      (hb, "bbbb2222-0000-4000-8000-000000000000", "b" + AT)):
    os.makedirs(os.path.join(hdir, "sessions"), exist_ok=True)
    os.makedirs(os.path.join(hdir, "projects", "x"), exist_ok=True)
    json.dump({"oauthAccount": {"accountUuid": uid, "organizationUuid": "org11111-0000", "emailAddress": em}},
              open(os.path.join(hdir, ".claude.json"), "w"))
    json.dump({"claudeAiOauth": {"accessToken": "t", "refreshToken": "t"}},
              open(os.path.join(hdir, ".credentials.json"), "w"))
    json.dump({"at": float(t0), "limits": {"five_hour": 10, "seven_day": 10}},
              open(os.path.join(hdir, "usage-probe.json"), "w"))
accts_file = os.path.join(root, "accounts.json")
json.dump({"accounts": [
    {"label": "acct-a", "provider": "claude", "home": ha, "rules": {"week_max": 95, "window_max": 80}},
    {"label": "acct-b", "provider": "claude", "home": hb, "primary": True, "rules": {"week_max": 95, "window_max": 80}},
]}, open(accts_file, "w"))
logins_file = os.path.join(root, "logins.json")
json.dump({"logins": {}}, open(logins_file, "w"))

o, wt = os.path.join(root, "lim-origin.git"), os.path.join(root, "lim-wt")
g("init", "-q", "--bare", "-b", "main", o)
g("clone", "-q", o, wt)
os.makedirs(os.path.join(wt, "docs", "handoff"), exist_ok=True)
brief = "docs/handoff/2026-11-14-lim-high.md"
open(os.path.join(wt, "f"), "w").write("base\n")
open(os.path.join(wt, brief), "w").write("# lim-high\n\nTier: worker\n\nBuild it.\n")
g("add", "-A", cwd=wt); g("commit", "-qm", "seed", cwd=wt); g("push", "-q", "origin", "HEAD:main", cwd=wt)
br = "claude/laptop/2026-11-14-lim-high"
g("checkout", "-qb", br, cwd=wt)
open(os.path.join(wt, "f"), "a").write("turn-1\n")
g("commit", "-qam", "Build: turn 1", cwd=wt); g("push", "-q", "origin", br, cwd=wt)
open(os.path.join(wt, "f"), "a").write("turn-2-wip\n")

f = q.Fleet(q_url)
t0 = q.now()
key = q.key_of(wt, br)
sid = "11111111-0000-4000-8000-000000000001"
e = {"id": "e-lim-high", "key": key, "repo": q.repo_word(wt), "branch": br, "topic": "lim-high",
     "priority": "high", "state": "running", "running_on": "laptop", "claimed_by": "laptop",
     "claimed_at": t0 - 300, "seen_at": t0 - 10, "session": sid, "host": "", "queued_at": t0 - 400,
     "after": ["claude/laptop/2026-11-14-pred"],
     "account": "acct-a", "account_why": "a stand-in reason",
     # the preference before --after, which no real entry's args hold (the validator refuses it) and which ends
     # login_preferred's flag walk
     "args": ["--model", "opus", "--priority", "high", "--account", "acct-a", "--login-prefer",
              "--account-why", "a stand-in reason", "--after", "claude/laptop/2026-11-14-pred"], "env": {}}
f.do([{"op": "put", "key": key, "entry": e}], "seed")

proc = fixture_sleep()
pstart = d.proc_start(proc.pid)
tp = os.path.join(ha, "projects", "x", sid + ".jsonl")
rp = os.path.join(ha, "sessions", "%d.json" % proc.pid)
with open(tp, "w") as tf:
    tf.write(json.dumps({"type": "user", "timestamp": "2026-11-14T10:00:00Z", "message": {"role": "user", "content": "Build it."}}) + "\n")
    tf.write(json.dumps({"type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t0 - 2)),
                         "message": {"model": "<synthetic>", "role": "assistant",
                                     "content": [{"type": "text", "text": "You've hit your 5-hour limit \u00b7 resets 11pm (America/Los_Angeles)"}]}}) + "\n")
json.dump({"pid": proc.pid, "sessionId": sid, "status": stop_status, "waitingFor": "an unspecified dialog",
           "statusUpdatedAt": int(time.time() * 1000)}, open(rp, "w"))

runs_dir = str(q.logdir() / "run-seed-runs")
os.makedirs(runs_dir, exist_ok=True)
st_path = os.path.join(runs_dir, "lim-high.json")
st = {"session": sid, "branch": br, "repo": wt, "topic": "lim-high", "wt": wt, "brief": brief,
      "started": t0 - 300, "model": "opus", "effort": "high", "prio": "high", "depth": 1,
      "pid": proc.pid, "proc_start": pstart, "mode": "rc", "config_dir": ha, "queue": "fleet:" + key}
json.dump(st, open(st_path, "w"))

open(st_path + ".next", "w").write("next")
next_idle = int(d.idle_limit(st_path, st))
os.unlink(st_path + ".next")
lim_idle = int(d.idle_limit(st_path, st))
lim_warm = d.warm(st)
sleeps = []
d.hold_awake = lambda want: None
d.close_window = lambda s: None
orig_sleep = d.time.sleep
def poll_sleep(log, p):
    def _s(s):
        p.poll()
        if s >= d.POLL:
            log.append(s)
            raise AssertionError("terminal stop reached another watcher poll")
        else:
            orig_sleep(0.01)
    return _s

# Another limit stop or a lid requeue holds the host lock. The rejected put has no outbox entry:
# neither the watcher nor an orphan reap may end this run until a later pass can requeue it.
class PendingPass(BaseException):
    pass
def pending_sleep(seconds):
    if seconds >= d.POLL:
        raise PendingPass
    orig_sleep(0.01)

# The same session resumes, or reaches another stop, while find() reads the queue. Exercise the
# real command through the watcher's subprocess boundary: a cleared result must leave it watching.
original_run, original_find, original_rc = subprocess.run, q.find, q.rc_mod
original_tp, original_rp = open(tp).read(), open(rp).read()
cleared_cases = []
try:
    q.rc_mod = lambda: d
    for change in ("busy", "new-stop"):
        open(tp, "w").write(original_tp); open(rp, "w").write(original_rp)
        def resume_during_find(*args, **kwargs):
            found = list(original_find(*args, **kwargs))
            with open(tp, "a") as tf:
                tf.write(json.dumps({"type": "user", "message": {"content": "Continue"}}) + "\n")
                if change == "new-stop":
                    tf.write(json.dumps({"type": "assistant", "uuid": "new-stop", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                        "message": {"model": "<synthetic>", "content": [{"type": "text", "text": d.limit_stop(st) or "You've hit your 5-hour limit"}]}}) + "\n")
            record = json.loads(original_rp)
            record["status"] = "busy" if change == "busy" else "idle"
            json.dump(record, open(rp, "w"))
            return found
        q.find = resume_during_find
        results = []
        def requeue_in_process(argv, **kwargs):
            if argv[0] == disp_path and "--requeue" in argv:
                result = q.main(["requeue", st["topic"], "--repo", wt, "--why", "limit"])
                results.append(result)
                return subprocess.CompletedProcess(argv, result, stdout="", stderr="")
            return original_run(argv, **kwargs)
        d.subprocess.run = requeue_in_process
        d.time.sleep = pending_sleep
        try:
            d.watch_loop(st_path, d.load(st_path), time.time(), True, time.time() - 60)
        except PendingPass:
            pass
        assert results == [q.LIMIT_STOP_CLEARED] and q.LIMIT_STOP_CLEARED == 5, results
        assert not d.load(st_path).get("ended") and proc.poll() is None
        assert (q.Fleet(q_url).entries().get(key) or {}).get("state") == "running" and not q.outbox_files()
        cleared_cases.append(change)
finally:
    d.time.sleep = orig_sleep
    d.subprocess.run, q.find, q.rc_mod = original_run, original_find, original_rc
    open(tp, "w").write(original_tp); open(rp, "w").write(original_rp)
print("CLEARED cases=%d" % len(cleared_cases))

lock = q.requeue_lock()
assert lock is not None
old_gone = d.watcher_gone
try:
    pending = d.requeue_limit(st_path, st, d.limit_stop(st))
    assert pending is None, "lock contention must remain pending"
    d.time.sleep = pending_sleep
    watched = False
    try:
        d.watch_loop(st_path, d.load(st_path), time.time(), True, time.time() - 60)
    except PendingPass:
        watched = not bool(d.load(st_path).get("ended"))
    d.time.sleep = orig_sleep
    d.watcher_gone = lambda s: True
    reaped = d.reap_orphan(st_path, d.load(st_path))
    held_entry = q.Fleet(q_url).entries().get(key) or {}
    assert watched and not reaped and not d.load(st_path).get("ended")
    assert held_entry.get("state") == "running" and not q.outbox_files()
finally:
    d.time.sleep = orig_sleep
    d.watcher_gone = old_gone
    lock.close()
print("LOCK pending=%s watched=%s orphan=%s state=%s outbox=%d"
      % (pending is None, watched, reaped, held_entry.get("state"), len(q.outbox_files())))

# Once the lock is free, the next watcher pass must complete the same run's requeue.
d.time.sleep = poll_sleep(sleeps, proc)
rc_watch = d.watch_loop(st_path, d.load(st_path), time.time(), True, time.time() - 60)
d.time.sleep = orig_sleep
proc.kill(); proc.wait()

rec_after = d.load(st_path)
ent_after = q.Fleet(q_url).entries().get(key) or {}
assert not ent_after.get("account") and "--account" not in ent_after.get("args", []), ent_after
assert not ent_after.get("account_why") and "--account-why" not in ent_after.get("args", []), ent_after
ex_lines = [json.loads(line) for line in open(os.path.join(ha, "exhaustion.jsonl")) if line.strip()]
pick_env = dict(os.environ, ACCOUNTS_FILE=accts_file, ACCOUNT_LOGINS=logins_file)
pick = subprocess.run([sys.executable, acct_path, "pick", "--json"], env=pick_env, capture_output=True, text=True)
pick_json = json.loads(pick.stdout or "{}")
pick_acct = pick_json.get("account") or "-"
pick_why = dict(pick_json.get("skipped") or []).get("acct-a") or "-"

# Ordinary idle run: keeps the 60-minute (3600 s) reap and stays watched on pass 1 (idle 120 s < 3600 s)
proc2 = fixture_sleep()
sid2 = "22222222-0000-4000-8000-000000000002"
tp2 = os.path.join(hb, "projects", "x", sid2 + ".jsonl")
rp2 = os.path.join(hb, "sessions", "%d.json" % proc2.pid)
with open(tp2, "w") as tf:
    tf.write(json.dumps({"type": "user", "timestamp": "2026-11-14T10:00:00Z", "message": {"role": "user", "content": "Build it."}}) + "\n")
    tf.write(json.dumps({"type": "assistant", "timestamp": "2026-11-14T10:01:00Z",
                         "message": {"model": "claude-opus-5-5", "role": "assistant",
                                     "content": [{"type": "text", "text": "Still working on step 2."}]}}) + "\n")
json.dump({"pid": proc2.pid, "sessionId": sid2, "status": "idle", "statusUpdatedAt": int((time.time() - 120) * 1000)}, open(rp2, "w"))
st2_path = os.path.join(runs_dir, "ord-idle.json")
st2 = {"session": sid2, "branch": br, "repo": wt, "topic": "ord-idle", "wt": wt, "brief": brief,
       "started": t0 - 300, "pid": proc2.pid, "proc_start": d.proc_start(proc2.pid), "mode": "rc", "config_dir": hb}
json.dump(st2, open(st2_path, "w"))
ord_idle = int(d.idle_limit(st2_path, st2))
ord_warm = d.warm(st2)
class StopPass(BaseException):
    pass
def stop_on_sleep(s):
    raise StopPass
d.time.sleep = stop_on_sleep
ord_kept = False
try:
    d.watch_loop(st2_path, d.load(st2_path), time.time(), True, time.time() - 200)
except StopPass:
    ord_kept = not bool(d.load(st2_path).get("ended"))
d.time.sleep = orig_sleep
waiting_cases = [
    ["Still working on step 2."],
    ["You've hit your weekly limit"],
    ["Not logged in · Please run /login"],
    [{"type": "assistant", "isSidechain": True, "isApiErrorMessage": True,
      "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "You've hit your weekly limit"}]}}],
    [{"type": "assistant", "isApiErrorMessage": True,
      "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "You've hit your weekly limit"}]}},
     {"type": "user", "message": {"content": "Continue"}}],
]
claims = []
old_claim = d.queue_claim
d.queue_claim = lambda *args: claims.append(args)
try:
    for entries in waiting_cases:
        with open(tp2, "w") as tf:
            for entry in entries:
                if isinstance(entry, str):
                    entry = {"type": "assistant", "message": {"model": "claude", "content": [{"type": "text", "text": entry}]}}
                tf.write(json.dumps(entry) + "\n")
        json.dump({"pid": proc2.pid, "sessionId": sid2, "status": "waiting", "waitingFor": {"kind": "permission"},
                   "statusUpdatedAt": int((time.time() - 7200) * 1000)}, open(rp2, "w"))
        assert d.parked(st2) and not d.limit_stop(st2) and not d.login_stop(st2)
        before_claims = len(claims)
        d.time.sleep = stop_on_sleep
        try:
            d.watch_loop(st2_path, d.load(st2_path), time.time(), True, time.time() - 200)
        except StopPass:
            pass
        assert len(claims) == before_claims + 1 and not d.load(st2_path).get("ended"), entries
finally:
    d.time.sleep = orig_sleep
    d.queue_claim = old_claim
print("WAITING kept=%d claimed=%d" % (len(waiting_cases), len(claims)))
proc2.kill(); proc2.wait()

# Landing (finish-…) run ending on weekly limit: ended at once on pass 1, not re-queued as a build
proc3 = fixture_sleep()
sid3 = "33333333-0000-4000-8000-000000000003"
tp3 = os.path.join(hb, "projects", "x", sid3 + ".jsonl")
rp3 = os.path.join(hb, "sessions", "%d.json" % proc3.pid)
with open(tp3, "w") as tf:
    tf.write(json.dumps({"type": "user", "timestamp": "2026-11-14T10:00:00Z", "message": {"role": "user", "content": "/finish"}}) + "\n")
    tf.write(json.dumps({"type": "assistant", "timestamp": "2026-11-14T10:01:00Z",
                         "message": {"model": "<synthetic>", "role": "assistant",
                                     "content": [{"type": "text", "text": "You've hit your weekly limit \u00b7 resets Nov 18, 9am"}]}}) + "\n")
json.dump({"pid": proc3.pid, "sessionId": sid3, "status": "idle", "statusUpdatedAt": int((time.time() - 2) * 1000)}, open(rp3, "w"))
st3_path = os.path.join(runs_dir, "finish-demo.json")
st3 = {"session": sid3, "branch": br, "repo": wt, "topic": "finish-demo", "wt": wt, "idle": "600",
       "started": t0 - 300, "pid": proc3.pid, "proc_start": d.proc_start(proc3.pid), "mode": "rc", "config_dir": hb}
json.dump(st3, open(st3_path, "w"))
fin_idle = int(d.idle_limit(st3_path, st3))
fin_sleeps = []
d.time.sleep = poll_sleep(fin_sleeps, proc3)
d.watch_loop(st3_path, d.load(st3_path), time.time(), True, time.time() - 60)
d.time.sleep = orig_sleep
proc3.kill(); proc3.wait()
rec3_after = d.load(st3_path)
ex3_lines = [json.loads(line) for line in open(os.path.join(hb, "exhaustion.jsonl")) if line.strip()]

# Only Claude Code's stop on the current main turn may cool a login and cut its run.
parser_path = os.path.join(root, "limit-turn.jsonl")
limit_text = "You've hit your 5-hour limit \u00b7 resets 5pm (UTC)"
def assistant(text, model="<synthetic>", **fields):
    return dict(type="assistant", message={"model": model, "content": [{"type": "text", "text": text}]}, **fields)
stop = assistant(limit_text)
prompt = {"type": "user", "message": {"content": "Continue"}}
cases = [
    ("synthetic stop", [stop], limit_text),
    ("flagged stop", [assistant(limit_text, model="claude", isApiErrorMessage=True)], limit_text),
    ("quoted limit", [assistant(limit_text, model="claude")], None),
    ("sidechain stop", [assistant(limit_text, isSidechain=True)], None),
    ("sidechain reply", [stop, assistant("Another task", model="claude", isSidechain=True)], limit_text),
    ("sidechain prompt", [stop, dict(prompt, isSidechain=True)], limit_text),
    ("meta prompt", [stop, dict(prompt, isMeta=True)], limit_text),
    ("tool result", [stop, {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}}], limit_text),
    ("no response", [stop, assistant("No response requested.")], limit_text),
    ("flagged no response", [stop, assistant("No response requested.", isApiErrorMessage=True)], None),
    ("new prompt", [stop, prompt], None),
    ("new reply", [stop, assistant("Continuing", model="claude")], None),
    ("new tool call", [stop, {"type": "assistant", "message": {"model": "claude", "content": [{"type": "tool_use"}]}}], None),
    ("other error", [stop, assistant("API Error: unavailable", isApiErrorMessage=True)], None),
]
for name, entries, expected in cases:
    with open(parser_path, "w") as pf:
        for entry in entries:
            pf.write(json.dumps(entry) + "\n")
    actual = d._last_limit_text(parser_path)
    if actual != expected:
        raise AssertionError("%s: expected %r, got %r" % (name, expected, actual))

# Edge cases: weekday reset parsing, model-specific limit ignored, default-home fallback vs CLAUDE_CONFIG_DIR, org deduplication, broken .claude.json
sat_10am = 1794650400  # 2026-11-14 10:00:00 UTC (Saturday)
mon_dt = d.limit_resets_at("You've hit your weekly limit \u00b7 resets Mon 9am (UTC)", now_s=sat_10am) - sat_10am
fri_dt = d.limit_resets_at("You've hit your weekly limit \u00b7 resets Fri (UTC)", now_s=sat_10am) - sat_10am
opus_match = bool(d.LIMIT_RE.match("You've hit your Opus limit \u00b7 resets 5pm"))
h_def = os.path.join(home, ".claude")
os.makedirs(h_def, exist_ok=True)
json.dump({"oauthAccount": {"accountUuid": "dddd4444-0000", "organizationUuid": "org44444-0000"}}, open(os.path.join(h_def, ".claude.json"), "w"))
os.environ["CLAUDE_CONFIG_DIR"] = hb
d.record_limit_exhaustion({"name": "orphan-def", "session": "s-def"}, "You've hit your 5-hour limit \u00b7 resets 5pm (UTC)", now_s=sat_10am)
os.environ.pop("CLAUDE_CONFIG_DIR", None)
def_wrote = os.path.isfile(os.path.join(h_def, "exhaustion.jsonl"))
hc1, hc2, hbrk = os.path.join(root, "org1"), os.path.join(root, "org2"), os.path.join(root, "brk")
for hd, ouid in ((hc1, "org11111-aaaa"), (hc2, "org22222-bbbb")):
    os.makedirs(hd, exist_ok=True)
    json.dump({"oauthAccount": {"accountUuid": "u1111111-aaaa", "organizationUuid": ouid}}, open(os.path.join(hd, ".claude.json"), "w"))
os.symlink(os.path.join(hc1, "exhaustion.jsonl"), os.path.join(hc2, "exhaustion.jsonl"))
w_org1 = d.record_limit_exhaustion({"config_dir": hc1}, "You've hit your 5-hour limit \u00b7 resets 5pm (UTC)", now_s=sat_10am)
w_org2 = d.record_limit_exhaustion({"config_dir": hc2}, "You've hit your 5-hour limit \u00b7 resets 5pm (UTC)", now_s=sat_10am)
os.makedirs(hbrk, exist_ok=True)
open(os.path.join(hbrk, ".claude.json"), "w").write("{broken")
w_brk = d.record_limit_exhaustion({"config_dir": hbrk}, "You've hit your 5-hour limit \u00b7 resets 5pm (UTC)", now_s=sat_10am)

# Account's five-minute reset tolerance must not let an expired row suppress a current lock.
al = m.SourceFileLoader("limit_account", acct_path)
account = u.module_from_spec(u.spec_from_loader(al.name, al)); al.exec_module(account)
assert d.SAME_RESET == account.SAME_RESET
dedup_cases = [(-60, 1800, True), (-60, 120, True), (179, 1800, True),
               (1680, 1800, False), (1500, 1800, True), (1800, 1800, False), (1920, 1800, False)]
for i, (prior_delta, new_delta, expected_write) in enumerate(dedup_cases):
    hd = os.path.join(root, "dedup-%d" % i)
    os.makedirs(hd)
    json.dump({"oauthAccount": {"accountUuid": "a1111111-aaaa", "organizationUuid": "org11111-aaaa"}},
              open(os.path.join(hd, ".claude.json"), "w"))
    prior_reset, new_reset = sat_10am + prior_delta, sat_10am + new_delta
    with open(os.path.join(hd, "exhaustion.jsonl"), "w") as ex:
        ex.write(json.dumps({"at": sat_10am - 300, "window": "five_hour", "used": 100,
                             "resets_at": prior_reset, "account": "a1111111", "org": "org11111"}) + "\n")
    wrote = d.record_limit_exhaustion({"config_dir": hd}, "You've hit your 5-hour limit resets %d" % new_reset,
                                      now_s=sat_10am)
    assert wrote is expected_write, (prior_delta, new_delta, wrote)
    cooldown = account.cooldown({"home": hd, "provider": "claude"}, sat_10am)
    expected_cooldown = max(new_reset, prior_reset) if wrote else prior_reset
    assert cooldown == expected_cooldown, (prior_delta, new_delta, cooldown)
    assert len(open(os.path.join(hd, "exhaustion.jsonl")).readlines()) == 1 + expected_write

# A token home (a setup-token login): .claude.json holds no oauthAccount, so the stop is recorded under the token
# file's seat, the one account's login_ids derives, and pick's cooldown holds the row; a mode-0644 file seats nothing.
for i, (mode, expected_write) in enumerate(((0o600, True), (0o644, False))):
    hd = os.path.join(root, "token-%d" % i)
    os.makedirs(hd)
    json.dump({"hasCompletedOnboarding": True}, open(os.path.join(hd, ".claude.json"), "w"))
    tf = os.path.join(hd, ".oauth-token")
    open(tf, "w").write("tok-fixture\n"); os.chmod(tf, mode)
    wrote = d.record_limit_exhaustion({"config_dir": hd}, "You've hit your 5-hour limit resets %d" % (sat_10am + 1800),
                                      now_s=sat_10am)
    if mode == 0o600:
        assert wrote is True, ("token home", wrote)
        rec = json.loads(open(os.path.join(hd, "exhaustion.jsonl")).readline())
        assert rec["account"] == account.token_seat_id("tok-fixture") == account.login_ids(hd)[0], rec
        assert account.cooldown({"home": hd, "provider": "claude", "token_secret": "k"}, sat_10am) == sat_10am + 1800
    else:
        assert wrote is False, ("token home, mode 0644: no seat, nothing recorded", wrote)

# A lock that a newer open reading of the seat outdates (account's outdates; claude-lock-reread) dedups nothing: a stop on
# the limit after an early refresh is recorded again, and holds the row; a reading still spent keeps the old dedup.
for i, (week, locked, expected_write) in enumerate(((26, [], True), (100, ["seven_day"], False), (90, ["seven_day"], False))):
    hd = os.path.join(root, "reopened-%d" % i)
    os.makedirs(hd)
    json.dump({"oauthAccount": {"accountUuid": "a1111111-aaaa", "organizationUuid": "org11111-aaaa"}},
              open(os.path.join(hd, ".claude.json"), "w"))
    reset = sat_10am + 3 * 86400
    with open(os.path.join(hd, "exhaustion.jsonl"), "w") as ex:
        ex.write(json.dumps({"at": sat_10am - 86400, "window": "seven_day", "used": 100, "resets_at": reset,
                             "account": "a1111111", "org": "org11111"}) + "\n")
    json.dump({"at": sat_10am - 60, "from": sat_10am - 64, "account": "a1111111", "org": "org11111",
               "limits": {"seven_day": week, "five_hour": 3, "locked": locked}}, open(os.path.join(hd, "usage-probe.json"), "w"))
    wrote = d.record_limit_exhaustion({"config_dir": hd}, "You've hit your weekly limit resets %d" % reset, now_s=sat_10am)
    assert wrote is expected_write, (week, locked, wrote)
    assert len(open(os.path.join(hd, "exhaustion.jsonl")).readlines()) == 1 + expected_write
    assert account.cooldown({"home": hd, "provider": "claude"}, sat_10am) == reset, (week, locked)

# Relative reset wording belongs to the transcript turn, even when a watcher observes it hours later.
delayed_cases = [
    ("5-hour", "3am (UTC)", "2026-11-14T01:00:00Z", "2026-11-14T04:00:00Z", "2026-11-14T03:00:00Z"),
    ("5-hour", "3am (UTC)", "2026-11-14T23:00:00Z", "2026-11-15T04:00:00Z", "2026-11-15T03:00:00Z"),
    ("weekly", "Mon 9am (UTC)", "2026-11-14T01:00:00Z", "2026-11-17T10:00:00Z", "2026-11-16T09:00:00Z"),
    ("5-hour", "Nov 13, 9am (UTC)", "2026-11-14T01:00:00Z", "2026-11-14T04:00:00Z", "2026-11-13T09:00:00Z"),
]
for i, (window, reset, at, later, expected) in enumerate(delayed_cases):
    hd = os.path.join(root, "delayed-%d" % i)
    os.makedirs(os.path.join(hd, "sessions")); os.makedirs(os.path.join(hd, "projects", "x"))
    json.dump({"oauthAccount": {"accountUuid": "a1111111-aaaa"}}, open(os.path.join(hd, ".claude.json"), "w"))
    ds = {"pid": 999991, "session": "delayed-%d" % i, "config_dir": hd}
    json.dump({"sessionId": ds["session"], "status": "idle"}, open(os.path.join(hd, "sessions", "999991.json"), "w"))
    text = "You've hit your %s limit resets %s" % (window, reset)
    with open(os.path.join(hd, "projects", "x", ds["session"] + ".jsonl"), "w") as tf:
        tf.write(json.dumps({"type": "assistant", "timestamp": at, "message": {
            "model": "<synthetic>", "content": [{"type": "text", "text": text}]}}) + "\n")
    assert d.record_limit_exhaustion(ds, text, now_s=d._num_or_epoch(at))
    assert not d.record_limit_exhaustion(ds, text, now_s=d._num_or_epoch(later))
    rows = [json.loads(line) for line in open(os.path.join(hd, "exhaustion.jsonl"))]
    assert len(rows) == 1 and rows[0]["resets_at"] == d._num_or_epoch(expected), rows
    assert account.cooldown({"home": hd, "provider": "claude"}, d._num_or_epoch(later)) is None

print("LIM idle=%d next_idle=%d warm=%s passes=%d rc=%d ended=%s reason=%s state=%s prio=%s after=%s skip=%s"
      % (lim_idle, next_idle, lim_warm, len(sleeps) + 1, rc_watch, bool(rec_after.get("ended")), rec_after.get("end_reason"),
         ent_after.get("state"), ent_after.get("priority"), ",".join(ent_after.get("after") or []),
         ",".join(sorted(ent_after.get("refused_by") or {}))))
print("EX count=%d win=%s used=%s acct=%s future=%s pick=%s"
      % (len(ex_lines), ex_lines[0].get("window"), ex_lines[0].get("used"), ex_lines[0].get("account"),
         ex_lines[0].get("resets_at", 0) > t0, pick_acct))
print("PICKWHY %s" % pick_why)
print("ORD idle=%d warm=%s kept=%s" % (ord_idle, ord_warm, ord_kept))
print("FIN idle=%d passes=%d ended=%s reason=%s ex_win=%s"
      % (fin_idle, len(fin_sleeps) + 1, bool(rec3_after.get("ended")), rec3_after.get("end_reason"),
         ex3_lines[0].get("window") if ex3_lines else "-"))
print("TURN cases=%d" % len(cases))
print("DEDUP cases=%d" % len(dedup_cases))
print("DELAY cases=%d" % len(delayed_cases))
print("EDGE mon=%d fri=%d opus=%s def=%s org1=%s org2=%s brk=%s"
      % (mon_dt, fri_dt, opus_match, def_wrote, w_org1, w_org2, w_brk))
PYLIM
# Both cases use the same repository/branch key: each needs its own queue and login state.
for stop_status in idle waiting; do
echo "  limit-stop registry: $stop_status"
mkdir -p "$T/limstop-$stop_status/caller" || exit 2
git init -q --bare "$T/limstop-$stop_status/queue.git" || exit 2
lim_out=$(
  export HOME="$T/limstop-$stop_status/caller"
  fixture_config "$T/limstop-$stop_status/config" || exit 2
  unset CLAUDE_REPOS_JSON
  printf '%s\n' "$T/limstop-$stop_status/queue.git" > "$(cfg_own wharf-runs/queue-repo)" || exit 2
  python3 "$T/limstop.py" "$B/dispatch-rc" "$QB" "$B/dispatch" "$B/../../lighthouse/bin/account" "$T/limstop-$stop_status/queue.git" "$T/limstop-$stop_status" "$stop_status" 2>&1
)
check "$(printf '%s\n' "$lim_out" | grep '^CLEARED ')" "CLEARED cases=2" \
  "a session resuming or reaching a new stop during queue lookup stays alive and its watcher continues"
check "$(printf '%s\n' "$lim_out" | grep '^LOCK ')" \
  "LOCK pending=True watched=True orphan=False state=running outbox=0" \
  "a contended host requeue lock retains the run and its queue entry for a later watcher pass or orphan reap"
check "$(printf '%s\n' "$lim_out" | grep '^LIM ')" \
  "LIM idle=0 next_idle=0 warm=False passes=1 rc=0 ended=True reason=requeued from laptop (limit) state=queued prio=high after=claude/laptop/2026-11-14-pred skip=" \
  "a run ending on the 5-hour limit line is ended and re-queued on pass 1 at its own priority (high, after kept, no host skip)"
check "$(printf '%s\n' "$lim_out" | grep '^EX ')" \
  "EX count=1 win=five_hour used=100 acct=aaaa1111 future=True pick=acct-b" \
  "  …its login's exhaustion.jsonl is written before the re-queue, and account pick skips acct-a for acct-b"
case "$(printf '%s\n' "$lim_out" | grep '^PICKWHY ')" in *"cooling down until "*"(a window locked)"*) r=ok;; *) r="$lim_out";; esac
check "$r" ok "  …account pick's reason names acct-a's locked window cooldown"
check "$(printf '%s\n' "$lim_out" | grep '^ORD ')" \
  "ORD idle=3600 warm=True kept=True" \
  "  an ordinary idle run keeps today's 60-minute (3600 s) reap and stays warm on pass 1"
check "$(printf '%s\n' "$lim_out" | grep '^WAITING ')" "WAITING kept=5 claimed=5" \
  "  ordinary waiting, quoted stops, a sidechain stop and a stop cleared by a new prompt stay parked and claim the freed slot"
check "$(printf '%s\n' "$lim_out" | grep '^FIN ')" \
  "FIN idle=0 passes=1 ended=True reason=idle 0 min, its last turn hit a usage limit ex_win=seven_day" \
  "  a landing (finish-…) run ending on the weekly limit line is ended on pass 1 with the usage-limit reason, not re-queued as a build"
check "$(printf '%s\n' "$lim_out" | grep '^TURN ')" "TURN cases=14" \
  "  only a synthetic or flagged limit on the current main turn counts; quoted and sidechain text never cut a run"
check "$(printf '%s\n' "$lim_out" | grep '^DEDUP ')" "DEDUP cases=7" \
  "  reset deduplication matches account's five-minute tolerance, and expired records cannot suppress an active cooldown"
check "$(printf '%s\n' "$lim_out" | grep '^DELAY ')" "DELAY cases=4" \
  "  delayed observations keep transcript-anchored daily, midnight and weekly resets, including explicitly expired dates"
check "$(printf '%s\n' "$lim_out" | grep '^EDGE ')" \
  "EDGE mon=169200 fri=482400 opus=False def=True org1=True org2=True brk=False" \
  "  weekday resets parse to next weekday, model-specific limits are ignored, default home ignores CLAUDE_CONFIG_DIR, orgs deduplicate separately, and broken .claude.json skips"
done
sed -n '/^requeued_end() {/,/^}/p;/^requeued_hold_claim() {/,/^}/p' "$B/dispatch" > "$T/rqhold.sh"
check "$(bash -c '. "$1"; state="$2"
  printf "{\"end_reason\": \"requeued from laptop (limit)\"}" > "$state"
  requeued_end; a=$?; requeued_hold_claim; b=$?
  printf "{\"end_reason\": \"requeued from laptop (lid)\"}" > "$state"
  requeued_end; c=$?; requeued_hold_claim; d=$?
  echo "$a/$b $c/$d"' _ "$T/rqhold.sh" "$T/rqhold.json")" "0/1 0/0" \
  "  dispatch's fire path: a (limit) requeue skips queue_ended and yolo_launch (requeued_end=0) but still runs queue_claim (requeued_hold_claim=1)"
check "$(bash -c '. "$1"; state="$2"
  printf "{\"end_reason\": \"requeued from laptop (login)\"}" > "$state"
  requeued_end; a=$?; requeued_hold_claim; b=$?
  echo "$a/$b"' _ "$T/rqhold.sh" "$T/rqhold.json")" "0/1" \
  "  …and a (login) requeue (a sign-out) does the same: its slot is free for the next eligible login at once"


# signout-midrun (S10 of docs/orca-logins-2026-11-19.md): a run whose last turn is a sign-out line
echo "signout-midrun: dispatch-rc marks the login of a run that ends on a sign-out or time-limit line, ends it and re-queues it once, and account pick draws another login"
mkdir -p "$T/signout"
so_out=$(python3 "$B/../tests/signout_stop.py" "$B/dispatch-rc" "$QB" "$B/dispatch" "$B/../../lighthouse/bin/account" "$T/queue.git" "$T/signout" 2>&1)
check "$(printf '%s\n' "$so_out" | grep '^OUT ')" \
  "OUT rc=0 ended=True reason=requeued from laptop (login) calls=login again=0 state=queued prio=high marked=True pick=acct-b" \
  "a run ending on 'Not logged in' marks its login, is ended and re-queued once at its own priority, and a second pass puts nothing"
case "$(printf '%s\n' "$so_out" | grep '^OUTWHY ')" in *"logged out"*) r=ok;; *) r="$so_out";; esac
check "$r" ok "  …account pick's reason names the login as logged out"
check "$(printf '%s\n' "$so_out" | grep '^TIME ')" \
  "TIME rc=0 ended=True reason=requeued from laptop (login) calls=login state=queued marked=True pick=acct-b" \
  "a run ending on 'Login reached its time limit' takes the same road"
check "$(printf '%s\n' "$so_out" | grep '^WAITING ')" "WAITING signouts=2 requeued=True marked=True pick=acct-b" \
  "  waiting on either sign-out line marks the login, ends and requeues on pass 1, and draws another login"
check "$(printf '%s\n' "$so_out" | grep '^BYDIR ')" \
  "BYDIR ended=True reason=requeued from laptop (login) state=queued marked=True" \
  "  a record with no login label marks the login by its config dir"
check "$(printf '%s\n' "$so_out" | grep '^NOMARK ')" \
  "NOMARK ended=True reason=idle 0 min, its login was signed out, its last turn ended on an API error calls=0 state=running marked=False" \
  "  a login that cannot be marked puts nothing back (the pick would redraw it: no loop) and ends the run with the sign-out said"
check "$(printf '%s\n' "$so_out" | grep '^TURN ')" "TURN 0,0,1,0,0" \
  "  only a synthetic or flagged sign-out line on the current turn counts; a model quoting it, or a limit line, is no sign-out"
check "$(printf '%s\n' "$so_out" | grep '^PINNED ')" \
  "PINNED ended=True reason=idle 0 min, its login was signed out, its last turn ended on an API error state=running marked=True" \
  "  a run pinned to its login is marked and ended, never re-put on the same login"
check "$(printf '%s\n' "$so_out" | grep '^COUNT ')" "COUNT 1" \
  "  the re-put is counted on its entry (login_requeues; signout-midrun-edges b)"
check "$(printf '%s\n' "$so_out" | grep '^SPENT ')" \
  "SPENT ended=True reason=idle 0 min, its login was signed out, its last turn ended on an API error calls=login state=running count=1" \
  "  an entry put back once on a sign-out is not put back again, whatever the mark: ended, the sign-out said"
check "$(printf '%s\n' "$so_out" | grep '^SYNTH ')" \
  "SYNTH ended=True reason=idle 0 min, its login was signed out, its last turn ended on an API error calls=login state=None" \
  "  a queue run whose entry did not read is not put back (its count unknown): ended, the sign-out said (signout-midrun-edges-2 a)"
check "$(printf '%s\n' "$so_out" | grep '^VERDICT ')" \
  "VERDICT cleared | still marked: acct-a | still marked: acct-a | cleared | exit 2 | unread" \
  "  the probe's log names the record's own login, by label or by its config dir, never another still marked (signout-midrun-edges-2 b)"
check "$(printf '%s\n' "$so_out" | grep '^CLEARED ')" "CLEARED None:True>False None:True>True" \
  "  a requeue that finds the stop cleared probes the mark: off on loggedIn, kept otherwise (signout-midrun-edges c)"
check "$(printf '%s\n' "$so_out" | grep '^REMARK ')" "REMARK none" \
  "  …and forgets the turn's mark, so a later pass on the same turn marks the login again"
check "$(printf '%s\n' "$so_out" | grep '^CARRY ')" "CARRY True replaced count=1 tip_login=True,True,False" \
  "  a replacing put keeps the sign-out count, and a peer's D8-B requeue reads the sign-out from the commit body"

rm -f "$(cfg_own wharf-runs/queue-repo)"
# item 11: with no queue home, --wait and --replace are said and ignored
env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$T/repo" --on here --headless --wait "x" --replace --dry-run > "$T/out" 2>&1
has "$T/out" "--wait and --replace ignored — no queue home here (wharf-runs/queue-repo)" "item 11: no queue home: --wait and --replace said and ignored"
# S3's third landing review, in-round: with no queue home the flags are dropped before the default road,
# which then applies as it would without them (the run goes to the default host, never here)
: > "$T/ssh.calls"
DISPATCH_DEFAULT_ON=buildbox env -u DISPATCH_LABEL "$B/dispatch" $BR --repo "$HOME/projects/other" --headless --wait "x" --dry-run > "$T/out" 2>&1
has "$T/out" "--wait ignored — no queue home here" "  no queue home, no --on: --wait said and dropped…"
has "$T/ssh.calls" "ssh buildbox-ssh" "  …and the default host still takes the run"
unset DISPATCH_HOST

echo "unattended-ask-deny: a subagent tool call that prompts (Bash cp from tool-results/) is denied within seconds in a dispatched run; attended keeps its ask"
cat > "$T/claude-ask-sub" <<EOF
#!/usr/bin/env python3
import json, os, subprocess, sys
cwd = os.getcwd()
cfg = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.environ["HOME"], ".claude")
tr = os.path.join(cfg, "projects", "-scratch", "a0fc56ac", "tool-results")
os.makedirs(tr, exist_ok=True)
pdf = os.path.join(tr, "webfetch-1763315358672-6h7x11.pdf")
open(pdf, "wb").write(b"%PDF-1.4\n")
cmd = "cp %s /tmp/paper.pdf" % pdf
ev = json.dumps({"hook_event_name": "PermissionRequest", "tool_name": "Bash",
                 "tool_input": {"command": cmd}, "session_id": "a0fc56ac-0000",
                 "agent_id": "a2b2e92a", "agent_type": "principal-architect", "cwd": cwd})
hooks = ["$B/../../wharf/hooks/worktree_allow.py", "$B/../../plumb/hooks/attention.py"]
ans = []
for h in hooks:
    if os.path.isfile(h):
        r = subprocess.run([sys.executable, h], input=ev, capture_output=True, text=True)
        if r.stdout.strip():
            ans.append(json.loads(r.stdout)["hookSpecificOutput"]["decision"])
with open("$T/sub-ask.json", "w") as f:
    json.dump({"unattended": os.environ.get("CLAUDE_UNATTENDED"), "regatta_unattended": os.environ.get("REGATTA_UNATTENDED"),
               "bg_disabled": os.environ.get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"), "decisions": ans}, f)
EOF
chmod +x "$T/claude-ask-sub"
"$B/dispatch" $BR --repo "$T/repo" --at "$FUT 04:10" >/dev/null
P_SUB=$(pl); PL_SUB=$(basename "$P_SUB" .plist)
# DISPATCH_MAX_RUNS=5, as the queue cases above: by here earlier cases' stand-in runs still read busy, and at
# the default cap of 3 the fired run stopped with "FAILED: 3 other runs are busy" before the stub ran, so
# sub-ask.json was never written (`got []`; tool-results-red, 2026-11-19). The cap is not this case's subject.
DISPATCH_CLAUDE="$T/claude-ask-sub" DISPATCH_LOG="$T/sub-ask.log" DISPATCH_LABEL="$PL_SUB" DISPATCH_MAX_RUNS=5 \
  "$B/dispatch" $BR --repo "$T/repo" --headless > /dev/null 2>&1 \
  || sed 's/^/         | /' "$T/sub-ask.log" | grep '^ *| FAILED' | head -3
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); decs=d["decisions"]; print(d["unattended"], d["regatta_unattended"], len(decs) >= 1, all(x["behavior"]=="deny" and x["message"]=="refused: unattended run, no one to approve; take another road" for x in decs))' "$T/sub-ask.json")" \
  "dispatch dispatch True True" \
  "dispatched run: subagent PermissionRequest on config-dir tool-results/ is refused at once with the unattended reason"
env -u CLAUDE_UNATTENDED -u REGATTA_UNATTENDED "$T/claude-ask-sub"
check "$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["unattended"], d["decisions"])' "$T/sub-ask.json")" \
  "None []" "attended session: the same subagent PermissionRequest gets no hook decision, keeping its ask"

fi
# ---- part 2: ask-resume-road S2: dispatch --resume-entry [--answer JSON] — the answer to the store, then the resume put
if part_on 2; then
echo "ask-resume-road S2 (docs/ask-resume-road-2026-11-06.md): dispatch --resume-entry, its exit codes and its two roads"
# This section runs after another part clears the host override; its queue rows belong to the fixture's laptop.
export DISPATCH_HOST=laptop
qreset; echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
s12clean
env -u DISPATCH_LABEL DISPATCH_HOP=lander DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="the lander's fix round: its cap and hold are this host's lander.json" DISPATCH_MAX_RUNS=0 \
  "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo host pin_why)" "0:laptop the lander's fix round: its cap and hold are this host's lander.json" \
  "pin-needs-reason: a lander fix round's internal marker (DISPATCH_HOP=lander) pins a direct enqueue without a declaration"
hasnt "$T/out" "demoted to --on" "  the internal pin prints no demotion"
"$B/dispatch" --queue --all --json > "$T/qlist.json"
check "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["entries"][0]["pin_reason_undeclared"])' "$T/qlist.json")" "False" \
  "  the lander's internal fix-round pin gets no typed-root audit mark"
qreset
# review-1, pick b: the same marker and reason from a session, with no hop word, is the typed --pin it stands for
# and is demoted like one: neither the marker nor an exempted reason text grants a pin
CLAUDE_CODE_SESSION_ID=sess-forge env -u DISPATCH_LABEL DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="the lander's fix round: its cap and hold are this host's lander.json" DISPATCH_MAX_RUNS=0 \
  "$B/dispatch" $BR --repo "$T/repo" --on here --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo host prefer pin_why)" "0: laptop None" "  a session that sets the marker itself is demoted to a preference"
has "$T/out" "DISPATCH_HOST_PIN from a caller reads as a typed --pin here" "  …said, as a typed --pin"
has "$T/out" "--pin laptop demoted to --on laptop" "  …and its demotion said"
qreset
CLAUDE_CODE_SESSION_ID=sess-forge env -u DISPATCH_LABEL DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="physical: the attached device" DISPATCH_MAX_RUNS=0 \
  "$B/dispatch" $BR --repo "$T/repo" --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo host pin_why)" "0:laptop physical: the attached device" "  a session's marker with a reason this host declares pins, as --pin here would"
qreset
env -u DISPATCH_LABEL DISPATCH_HOP=lander DISPATCH_HOST_PIN=1 DISPATCH_HOST_PIN_WHY="older internal pin" DISPATCH_MAX_RUNS=0 \
  "$B/dispatch" $BR --repo "$T/repo" --pin here --why "unlisted: a new root request" --headless > "$T/out" 2>&1
check "$?:$(qget repo--demo host prefer pin_why)" "0: laptop None" \
  "  a new typed root pin still demotes when an older internal marker is present"
qreset
RSB=claude/laptop/2026-11-23-rsd
git -C "$T/repo" branch -q -f $RSB $BR; git -C "$T/repo" push -q -f origin $RSB
RSK=repo--rsd
RSA='[{"rel": "docs/x.md", "item": "D1", "line": "Relayed from sk-1 (skipper, 2026-11-23): A — yes", "from": "sk-1"}]'
# a stand-in queue verb: exits CODE for VERB (QSTUB_VERB, QSTUB_CODE), runs the real tool for every other
cat > "$T/qstub.py" <<'PY'
import os, runpy, sys
if sys.argv[1:2] == [os.environ.get("QSTUB_VERB")]:
    print("stand-in %s exit %s" % (sys.argv[1], os.environ["QSTUB_CODE"]), file=sys.stderr)
    sys.exit(int(os.environ["QSTUB_CODE"]))
real = os.environ["QREAL"]
sys.argv[0] = real
runpy.run_path(real, run_name="__main__")
PY
# a relayed entry of the branch, as a RELAYED end leaves it (S1), or another shape: rsd ENTRY_JSON_FIELDS
cat > "$T/rsd.py" <<'PY'
import importlib.machinery, json, os, sys
q = importlib.machinery.SourceFileLoader("dq", os.environ["QB"]).load_module()
repo, branch = str(q.Path(sys.argv[1]).resolve()), sys.argv[2]
k = q.key_of(repo, branch)
e = {"id": "rsd-1", "key": k, "repo": q.repo_word(repo), "branch": branch, "topic": q.topic_of(branch), "state": "relayed",
     "priority": "normal", "queued_at": 1, "running_on": None, "ran_on": "laptop", "relayed_at": q.now(), "session": "",
     "by": "s-asker", "prefer": "laptop", "host": "", "args": [], "env": {"DISPATCH_SKIPPER": "sk-1"}, "needs": [], "mode": ""}
e.update(json.loads(sys.argv[3] or "{}") if len(sys.argv) > 3 else {})
print(q.Fleet(q.home()).do([{"op": "put", "key": k, "entry": e}], "a case's put")[0])
PY
rsd() { QB="$QB" python3 "$T/rsd.py" "$T/repo" $RSB "${1:-}" > /dev/null; }   # no brace default: bash 3.2 keeps its backslash
rsrows() { python3 "$QB" answers get --repo "$T/repo" --branch $RSB --json "${QC[@]}" 2>/dev/null; }
rsreset() { qreset; "${QGIT[@]}" update-ref -d refs/regatta/answers 2>/dev/null; }

env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --note x > /dev/null 2> "$T/err"
check "$?" "7" "--resume-entry with another flag (--note): refused for good, exit 7"
has "$T/err" "--resume-entry takes BRANCH --repo R and --answer JSON, --answer-build, --on here and --needs alone" "  said"
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --answer "$RSA" > /dev/null 2>&1; check "$?" "2" "--answer without --resume-entry: exit 2"
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --answer-build > /dev/null 2>&1; check "$?" "2" "--answer-build without --resume-entry: exit 2"
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --on here --answer "$RSA" > /dev/null 2>&1
check "$?" "7" "--answer with --on here (the guarded road writes its own row): refused for good, exit 7"
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --on buildbox > /dev/null 2>&1; check "$?" "7" "--on another host: exit 7"
# the road's map is 0, 7 or 4 alone: no usage 2 from a reader it never needs (S2's review, round 2)
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/no-such-repo" --resume-entry > /dev/null 2>&1; check "$?" "7" "--resume-entry of a repo that is not there: exit 7, never 2"
RSP=claude/laptop/2026-11-23-rsp
git clone -q "$T/repo" "$T/rsp-c" && git -C "$T/rsp-c" checkout -q -b $RSP origin/$BR
mkdir -p "$T/rsp-c/docs/handoff"; printf '# rsp\nTier: principal\nAfter: claude/laptop/2026-11-23-x1\n' > "$T/rsp-c/docs/handoff/2026-11-23-rsp.md"
git -C "$T/rsp-c" add docs && git -C "$T/rsp-c" commit -qm brief
git -C "$T/rsp-c" push -q "$(git -C "$T/repo" remote get-url origin)" HEAD:refs/heads/$RSP && git -C "$T/repo" fetch -q origin
rsreset
env -u DISPATCH_LABEL "$B/dispatch" $RSP --repo "$T/repo" --resume-entry > /dev/null 2> "$T/err"; rc=$?
check "$(case "$rc" in (0|4|7) echo ok;; (*) echo "$rc";; esac)" "ok" "--resume-entry of a branch whose brief's Tier: line names no tier: 0, 7 or 4, never 2"
hasnt "$T/err" "names no principal tier" "  its Tier: line never read on this road"

rsreset; rsd
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --answer "$RSA" > "$T/out" 2> "$T/err"
check "$?" "0" "a relayed entry, an answer: exit 0"
has "$T/out" "resumed — queued (fleet:$RSK)" "  said: resumed, queued"
check "$(qget $RSK state resumed_from)" "queued rsd-1" "  the entry: a queued copy of the relayed one"
check "$(rsrows | python3 -c 'import json, sys; print([r["item"] for r in json.load(sys.stdin)])')" "['D1']" "  the answer in the store"
hasnt "$T/out" "A — yes" "  never in dispatch's own words"
check "$("${QGIT[@]}" log -p refs/regatta/queue 2>/dev/null | grep -c 'A — yes')" "0" "  nor in any entry the queue's ref holds"

rsreset; rsd
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --answer '[{"rel": "docs/x.md", "item": "X1", "line": "yes"}]' > /dev/null 2> "$T/err"
check "$? $(qtree)" "7 queue/$RSK.json" "the add's 7 (a bad row): exit 7, no put made (the relayed entry as it was)"
check "$(qget $RSK state)" "relayed" "  still relayed"
for c in 4 1 5; do
  rsreset; rsd
  DISPATCH_QUEUE_BIN="$T/qstub.py" QSTUB_VERB=answers QSTUB_CODE=$c QREAL="$QB" env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --answer "$RSA" > /dev/null 2> "$T/err"
  check "$? $(qget $RSK state)" "4 relayed" "the add exiting $c: dispatch exits 4, no put made"
done
has "$T/err" "the next step waits for a run to end" "  with the cap's waiting words"
for c in 1 5 3; do
  rsreset; rsd
  DISPATCH_QUEUE_BIN="$T/qstub.py" QSTUB_VERB=enqueue QSTUB_CODE=$c QREAL="$QB" env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --answer "$RSA" > /dev/null 2> "$T/err"
  check "$? $(qget $RSK state)" "4 relayed" "the queue exiting $c (its refusal, its crash): dispatch exits 4"
done
has "$T/err" "the answer is in the store, and a retry reads it kept" "  the add landed and the put refused: said"
check "$(rsrows | python3 -c 'import json, sys; print(len(json.load(sys.stdin)))')" "1" "  the row in the store"
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --answer "$RSA" > "$T/out" 2> "$T/err"
check "$? $(qget $RSK state)" "0 queued" "  the replay (helm's outbox): exit 0, queued…"
has "$T/err" "the answer is in the store (kept)" "  …the answer kept, one row"
rsreset; rsd; echo "$T/no-such-home.git" > "$(cfg_own wharf-runs/queue-repo)"
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry > /dev/null 2> "$T/err"
check "$?" "4" "a resume whose put waits in the queue's own outbox (the home down): exit 4, helm's outbox keeps it"
has "$T/err" "waits in this host's outbox" "  said"
rm_own "$HA/Library/Caches/run-seed/queue"; echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"

rsreset; rsd '{"kind": "finish", "state": "queued", "tip": "0000000000000000000000000000000000000000", "finish": {"by": "sweep"}, "needs": ["finish-queue"], "env": {}}'
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry > /dev/null 2> "$T/err"
check "$? $(qget $RSK kind state)" "4 finish queued" "a resume over a queued finish: exit 4, refused for now, the finish kept"

# an answer from inside a node for an open repo: refused for good by the spawn gate's note rule, nothing stored or queued
rsreset; rsd
mkdir -p "$T/rs-node"; git init -q "$T/rs-node"
printf '{"repos": {"%s": {}, "%s": {}}, "scopes": {"rsnode": {"confidential": true, "repos": ["%s"]}}}\n' "$T/repo" "$T/rs-node" "$T/rs-node" > "$T/rs-reg.json"
(cd "$T/rs-node" && CLAUDE_REPOS_JSON="$T/rs-reg.json" DISPATCH_ORIGIN="$T/rs-node" env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --answer "$RSA" > /dev/null 2> "$T/err")
check "$? $(qget $RSK state) $("${QGIT[@]}" rev-parse -q --verify refs/regatta/answers)" "7 relayed " "an answer from inside a node for an open repo: exit 7, nothing stored, nothing queued"

# a guarded resume (--on here) of an entry held on another host for its unpushed work: refused for now
rsreset; rsd '{"host": "buildbox", "pinned_why": "commits origin lacks", "prefer": ""}'
git -C "$T/repo" worktree add -q "$T/wt-rsd" $RSB 2>/dev/null
RSG=$(git -C "$T/wt-rsd" rev-parse --absolute-git-dir); mkdir -p "$RSG/claude"
printf '{"t": 1, "rel": "docs/x.md", "item": "D1", "line": "Relayed from sk-1 (skipper, 2026-11-23): A", "from": "sk-1"}\n' > "$RSG/claude/pending-answers.jsonl"
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --on here > /dev/null 2> "$T/err"
check "$? $(qget $RSK state host)" "4 relayed buildbox" "a guarded resume of an entry held on another host for unpushed work: exit 4"
has "$T/err" "held elsewhere" "  said"
rsreset; rsd
# DISPATCH_HOST pinned: "here" is this Mac's own name otherwise, and the case failed on any Mac but the laptop (2026-11-25, on a second laptop)
# the host pinned: a whole run (no TEST_DISPATCH_PART) passes an earlier part's `unset DISPATCH_HOST` first, and
# "here" would read the real host's name (a Linux node's whole lane, the token-login build's round 4)
env -u DISPATCH_LABEL DISPATCH_HOST=laptop "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --on here > /dev/null 2> "$T/err"
check "$? $(qget $RSK state host)" "0 queued laptop" "a guarded resume (its row in the worktree here): queued, pinned here"
rsreset; rsd '{"host": "buildbox", "pin_kind": "typed", "prefer": ""}'
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --on here > /dev/null 2> "$T/err"
check "$? $(qget $RSK state host)" "7 relayed buildbox" "the queue's refusal for good (a guarded resume of an entry typed-pinned to another host): dispatch exits 7"
rm -f "$RSG/claude/pending-answers.jsonl"

# the absent case: this host's record rebuilt, the reply line's --needs merged into field and args
rsreset; mkdir -p "$HA/Library/Logs/claude-weekly/run-seed-runs"
printf '{"session": "s-rsd", "branch": "%s", "repo": "%s", "topic": "rsd", "started": 1, "brief": "docs/handoff/x.md", "task_mode": "default", "prio": "normal"}\n' \
  $RSB "$T/repo" > "$HA/Library/Logs/claude-weekly/run-seed-runs/s-rsd.json"
printf 'buildbox: macos\n' > "$(cfg_own wharf-runs/features)"
env -u DISPATCH_LABEL "$B/dispatch" $RSB --repo "$T/repo" --resume-entry --needs macos > /dev/null 2> "$T/err"
check "$? $(qget $RSK needs args)" "0 ['macos'] ['--needs', 'macos', '--resumed']" "the record's fallback given --needs macos: needs [macos] in field and args"
rm -f "$(cfg_own wharf-runs/features)" "$HA/Library/Logs/claude-weekly/run-seed-runs/s-rsd.json"

# with no queue home: --answer refused for now, nothing stored, no worktree made, no job loaded; alone, the one-shot
rsreset; rm -f "$(cfg_own wharf-runs/queue-repo)"; : > "$T/calls"
RSN=claude/laptop/2026-11-23-rsn; git -C "$T/repo" branch -q -f $RSN $BR; git -C "$T/repo" push -q -f origin $RSN
env -u DISPATCH_LABEL "$B/dispatch" $RSN --repo "$T/repo" --resume-entry --answer "$RSA" > /dev/null 2> "$T/err"
check "$?" "4" "no queue home here, an answer, helm's ask not there to write it: exit 4"
has "$T/err" "the next step waits for a run to end" "  with the cap's waiting words"
check "$(git -C "$T/repo" worktree list | grep -c rsn) $(grep -c bootstrap "$T/calls")" "1 0" "  the run's worktree made (left for the next try, S7), no job loaded"
git -C "$T/repo" worktree remove --force "$T/repo/.claude/worktrees/rsn" 2>/dev/null
env -u DISPATCH_LABEL "$B/dispatch" $RSN --repo "$T/repo" --resume-entry > "$T/out" 2>&1
check "$?" "0" "no queue home here, --resume-entry alone: exit 0…"
has "$T/out" "no queue home here — the one-shot run, a plain entry" "  …the one-shot run, said (no record here: a plain run)"
has "$T/calls" "bootstrap gui/" "  …a launchd job loaded"
"$B/dispatch" $RSN --repo "$T/repo" --cancel > /dev/null 2>&1
# a record of the branch here, its mode, skipper and ship, and a guarded put (--on here): the one-shot carries them,
# while the record's model has no reason and must be chosen again from the brief,
# stays here whatever the default host, and keeps the caller's own chain depth, never the record's
RSR="$HA/Library/Logs/claude-weekly/run-seed-runs"; mkdir -p "$RSR"; 
printf '{"session": "s-rsn", "branch": "%s", "repo": "%s", "topic": "rsn", "started": 1, "brief": "docs/handoff/x.md", "task_mode": "ask", "prio": "normal", "model": "claude-sonnet-5-5", "effort": "high", "manager": "sk-9", "plan": "ship-9", "depth": 4}\n' \
  $RSN "$T/repo" > "$RSR/s-rsn.json"
git -C "$T/repo" worktree add -q "$T/wt-rsn" $RSN 2>/dev/null
RSNG=$(git -C "$T/wt-rsn" rev-parse --absolute-git-dir); mkdir -p "$RSNG/claude"
printf '{"t": 1, "rel": "docs/x.md", "item": "D1", "line": "Relayed from sk-9 (skipper, 2026-11-23): A", "from": "sk-9"}\n' > "$RSNG/claude/pending-answers.jsonl"
: > "$T/calls"
env -u DISPATCH_LABEL DISPATCH_DEFAULT_ON=auto "$B/dispatch" $RSN --repo "$T/repo" --resume-entry --on here > "$T/out" 2>&1
check "$?" "0" "no queue home, a record here, a guarded --resume-entry: exit 0"
has "$T/out" "rebuilt from this host's newest run record" "  the one-shot rebuilt from the record, said"
RSP=$(ls "$HA"/.local/state/wharf-runs/jobs/*.rsn.*.plist 2>/dev/null | head -1)
check "$(python3 -c 'import plistlib, sys
d = plistlib.load(open(sys.argv[1], "rb")); a, e = d["ProgramArguments"], d.get("EnvironmentVariables") or {}
print("--model" not in a, e.get("DISPATCH_SKIPPER"), e.get("DISPATCH_SHIP"), e.get("DISPATCH_MODE") or ("ask" if "ask" in a else ""), e.get("DISPATCH_DEPTH") != "4")' "$RSP" 2>&1)" \
  "True sk-9 ship-9 ask True" "  its plist: no unreasoned model pin; the record's skipper, ship and mode ask; never the record's chain depth"
hasnt "$T/calls" "ssh" "  scheduled here, whatever the default host's pick"
"$B/dispatch" $RSN --repo "$T/repo" --cancel > /dev/null 2>&1
# the child link (dispatch's header): the record's parent rides the rebuilt one-shot, never the session relaying the answer
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["parent"] = "sess-orig"; json.dump(d, open(sys.argv[1], "w"))' "$RSR/s-rsn.json"
printf '{"t": 1, "rel": "docs/x.md", "item": "D1", "line": "Relayed from sk-9 (skipper, 2026-11-23): A", "from": "sk-9"}\n' > "$RSNG/claude/pending-answers.jsonl"
[ -d "$FOLD" ] && rm_own "$FOLD"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-relay "$B/dispatch" $RSN --repo "$T/repo" --resume-entry --on here > "$T/out" 2>&1; rc=$?
RSP=$(ls "$HA"/.local/state/wharf-runs/jobs/*.rsn.*.plist 2>/dev/null | head -1)
check "$rc $(python3 -c 'import plistlib, sys; e = plistlib.load(open(sys.argv[1], "rb")).get("EnvironmentVariables") or {}; print(e.get("DISPATCH_PARENT"), e.get("DISPATCH_SID"))' "$RSP" 2>&1) $(ls -A "$FOLD/children" 2>/dev/null | wc -l | tr -d ' ')" \
  "0 sess-orig None 0" "  a session relaying the answer: the record's parent in the plist, no id of the relay's, nothing linked under it"
"$B/dispatch" $RSN --repo "$T/repo" --cancel > /dev/null 2>&1
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d.pop("parent"); json.dump(d, open(sys.argv[1], "w"))' "$RSR/s-rsn.json"
printf '{"t": 1, "rel": "docs/x.md", "item": "D1", "line": "Relayed from sk-9 (skipper, 2026-11-23): A", "from": "sk-9"}\n' > "$RSNG/claude/pending-answers.jsonl"
env -u DISPATCH_LABEL CLAUDE_CODE_SESSION_ID=sess-relay "$B/dispatch" $RSN --repo "$T/repo" --resume-entry --on here > "$T/out" 2>&1; rc=$?
RSP=$(ls "$HA"/.local/state/wharf-runs/jobs/*.rsn.*.plist 2>/dev/null | head -1)
check "$rc $(python3 -c 'import plistlib, sys; e = plistlib.load(open(sys.argv[1], "rb")).get("EnvironmentVariables") or {}; print(e.get("DISPATCH_PARENT"), e.get("DISPATCH_SID"))' "$RSP" 2>&1) $(ls -A "$FOLD/children" 2>/dev/null | wc -l | tr -d ' ')" \
  "0 None None 0" "  a record with no parent (every one before the child link): none in the plist, and the relay is never its parent"
"$B/dispatch" $RSN --repo "$T/repo" --cancel > /dev/null 2>&1
rm -f "$RSR/s-rsn.json" "$RSNG/claude/pending-answers.jsonl"; git -C "$T/repo" worktree remove --force "$T/wt-rsn" 2>/dev/null
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
git -C "$T/repo" worktree remove --force "$T/wt-rsd" 2>/dev/null
rsreset
fi
# ---- part 2: ask-resume-road S7 and answer-road-redo S3: the fire applies the stored answers; the no-home road whole;
# --resumed known
if part_on 2; then
echo "ask-resume-road S7, answer-road-redo S3: the launcher applies the stored answers before the run, the no-home road, --resumed"
HASK="$(cd "$B/../../helm/bin" && pwd)/ask"   # helm's real ask: these cases run the store's road end to end
# a branch whose doc holds an open D1, its brief beside it, on origin
S7B=claude/laptop/2026-11-24-rs7
git -C "$T/repo" worktree add -q "$T/s7-seed" -b $S7B main 2>/dev/null
mkdir -p "$T/s7-seed/docs/handoff"
printf '# rs7\n' > "$T/s7-seed/docs/handoff/2026-11-24-rs7.md"
cat > "$T/s7-seed/docs/x.md" <<'EOF'
# Resume test (design, 2026-11-24)

- **D1 — which road**
  - A — road one
  - B — road two

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:

EOF
git -C "$T/s7-seed" add docs; git -C "$T/s7-seed" commit -qm "seed: rs7"
git -C "$T/repo" send-pack -q "$T/origin.git" "refs/heads/$S7B:refs/heads/$S7B" > /dev/null 2>&1
git -C "$T/repo" worktree remove --force "$T/s7-seed"; git -C "$T/repo" branch -q -D $S7B; git -C "$T/repo" fetch -q origin
S7SEED=$(git --git-dir="$T/origin.git" rev-parse "refs/heads/$S7B")   # each case starts from it: a case's run publishes its answer
S7K=repo--rs7; S7WT="$T/repo/.claude/worktrees/rs7"
S7A='[{"rel": "docs/x.md", "item": "D1", "line": "Relayed from sk-1 (skipper, 2026-11-24): A", "from": "sk-1"}]'   # a bare letter: a pick'
# claude as a stand-in that records what it starts on: the worktree's pending rows, HEAD's subject and whether origin's
# branch holds HEAD
cat > "$T/claude-s7" <<EOF
#!/bin/sh
echo "claude \$*" >> "$T/claude.calls"
gd=\$(git rev-parse --absolute-git-dir)
printf 'start %s\n' "\$(cat "\$gd/claude/pending-answers.jsonl" 2>/dev/null | python3 -c 'import json, sys; print(" ".join(json.loads(l)["item"] + ("/u" if json.loads(l).get("unattended") else "") for l in sys.stdin))')" >> "$T/s7.order"
printf 'head %s\n' "\$(git log -1 --format=%s)" >> "$T/s7.order"
[ "\$(git rev-parse HEAD)" = "\$(git --git-dir="$T/origin.git" rev-parse "refs/heads/\$(git rev-parse --abbrev-ref HEAD)")" ] && echo "origin holds it" >> "$T/s7.order"
echo ok
EOF
chmod +x "$T/claude-s7"
s7rows() { python3 "$QB" answers get --repo "$T/repo" --branch $S7B --json "${QC[@]}" 2>/dev/null | python3 -c 'import json, sys
print(" ".join(r["item"] + ("@" + r["taken"]["entry"] if r.get("taken") else "") for r in json.load(sys.stdin)))'; }
s7reset() { rsreset; rm -f "$T/s7.order"; git -C "$T/repo" worktree remove --force "$S7WT" 2>/dev/null; git -C "$T/repo" branch -q -D $S7B 2>/dev/null
  git --git-dir="$T/origin.git" update-ref "refs/heads/$S7B" "$S7SEED"; git -C "$T/repo" fetch -q origin 2>/dev/null; true; }
s7relayed() { QB="$QB" python3 "$T/rsd.py" "$T/repo" $S7B "${1:-}" > /dev/null; }
s7fire() {   # the entry's claim, then its job run as launchd would, through helm's real ask and the real store
  DISPATCH_MAX_RUNS=5 python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
  QP=$(qplists "$HA" | head -1); [ -n "$QP" ] || { echo "no claimed job"; return 1; }
  QLOG=$(qenv "$QP" DISPATCH_LOG)
  DISPATCH_MAX_RUNS=5 DISPATCH_CLAUDE="$T/claude-s7" DISPATCH_ASK="$HASK" ASK_DISPATCH_QUEUE="$QB" qfire "$QP"
}

S7NOTE="Answered on this branch since its last build commit: D1 of docs/x.md."
S7COMMIT="head Answer: docs/x.md D1 relayed from sk-1"
# G4's open road: a relayed entry resumed with an answer; its fire applies, commits and pushes it before claude starts
s7reset; s7relayed '{"args": ["--headless"], "env": {}}'
env -u DISPATCH_LABEL "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > "$T/out" 2>&1
check "$? $(qget $S7K state) $(s7rows)" "0 queued D1" "S7: a relayed entry resumed with an answer: queued, the row in the store"
check "$(qget $S7K args)" "['--headless', '--resumed']" "  the copy carries --resumed, which every host now knows"
: > "$T/claude.calls"
s7fire
check "$(tr '\n' '|' < "$T/s7.order")" "start |$S7COMMIT|origin holds it|" "S3: its fire applied the answer, committed and pushed, before claude started; no row left for the run"
has "$QLOG" "answers applied for this branch (docs/x.md D1)" "  said in the run's log"
hasnt "$QLOG" "(skipper, 2026-11-24): A" "  …never its text"
has "$T/claude.calls" "$S7NOTE" "  the prompt names the item…"
hasnt "$T/claude.calls" "(skipper, 2026-11-24): A" "  …never the text"
check "$(s7rows) $(qtree)" " " "  the store's row dropped, and the entry gone with the run"
hasnt "$QLOG" "never applied" "  no notice: it was applied"
check "$(grep -c 'the answer store did not read' "$QLOG")" "0" "  the store read at every call"

# a FAILED fire before the store's read, then a person's dispatch: the row waits in the store and the next fire applies it
s7reset; s7relayed '{"args": ["--headless"], "env": {}}'
env -u DISPATCH_LABEL "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > /dev/null 2>&1
mkdir -p "$(dirname "$S7WT")"; : > "$S7WT"   # a file where the worktree goes: the fire's worktree add fails (a host failure)
s7fire > /dev/null 2>&1
rm -f "$S7WT"
check "$(s7rows)" "D1" "a fire that failed before the store's read: the row stays in the store, untaken"
rsreset_keep_answers() { "${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null; rm -rf "$HA/Library/Caches/run-seed/queue" "$HA/Library/Caches/run-seed/queue-local"; rm -f $(qplists "$HA"); }
rsreset_keep_answers
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $S7B --repo "$T/repo" --on here --headless > /dev/null 2>&1
QP=$(qplists "$HA" | head -1); rm -f "$T/s7.order"
DISPATCH_MAX_RUNS=5 DISPATCH_CLAUDE="$T/claude-s7" DISPATCH_ASK="$HASK" ASK_DISPATCH_QUEUE="$QB" qfire "$QP"
check "$(sed -n 2p "$T/s7.order") $(s7rows)" "$S7COMMIT " "  a person's plain dispatch after it: its fire applies the row before claude starts"

# a refusal after the apply (memory, as the run cap's): the answer is on origin, no row waits, and the next fire's prompt
# still names it: only the branch says it is new to that run (as after a vendor arm that fell back to Claude)
s7reset; s7relayed '{"args": ["--headless"], "env": {}}'
env -u DISPATCH_LABEL "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > /dev/null 2>&1
DISPATCH_MAX_RUNS=5 python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1; QP=$(qplists "$HA" | head -1)
HEADROOM_SAMPLE="3 15 200" DISPATCH_MAX_RUNS=5 DISPATCH_CLAUDE="$T/claude-s7" DISPATCH_ASK="$HASK" ASK_DISPATCH_QUEUE="$QB" qfire "$QP" > /dev/null 2>&1
check "$(qget $S7K state) $(git --git-dir="$T/origin.git" log -1 --format=%s "refs/heads/$S7B") $([ -f "$T/s7.order" ] && echo started || echo none)" \
  "queued ${S7COMMIT#head } none" "a refusal after the apply (no memory room): the entry handed back, the answer on origin, no claude"
check "$(s7rows)" "D1@$(qget $S7K id)" "  its row is marked taken by that very entry (bash 3.2 too, which expands a {a,b} in the id's test)"
: > "$T/claude.calls"
s7fire
check "$(sed -n 2p "$T/s7.order") $(git --git-dir="$T/origin.git" log --format=%s "refs/heads/$S7B" | grep -c '^Answer: ')" "$S7COMMIT 1" "  the next fire starts on it, applied once"
has "$T/claude.calls" "$S7NOTE" "  its prompt still names the item"

# answerapply's exits at a fire, by a stand-in beside dispatch's own copy of bin/: what each one does to a plain fire and
# to a resumed one
S3BIN="$T/s3-wharf-runs"
s3exit() {   # <answerapply's exit> <plain|resumed> [<its last line>, - for none] [<shell it runs first>]: `<entry's state> <claude's starts>`, the log at QLOG
  local why="${3:-a stand-in}"
  rm -rf "$S3BIN"; mkdir -p "$S3BIN"; cp -R "$B/.." "$S3BIN/wharf-runs"
  for peer in "$B"/../../*/; do peer=$(basename "$peer"); [ "$peer" = wharf-runs ] || ln -s "$(cd "$B/../../$peer" && pwd)" "$S3BIN/$peer"; done
  printf '#!/usr/bin/env python3\nimport sys\nif sys.argv[1] == "tail":\n    sys.exit(0)\nimport os\nos.system(os.environ.get("S3_DO") or ":")\nif "%s" != "-":\n    print("== %s")\nsys.stderr.write("the words of an answer\\n")\nsys.exit(%s)\n' "$why" "$why" "$1" > "$S3BIN/wharf-runs/bin/answerapply.py"
  s7reset; s7relayed '{"args": ["--headless"], "env": {}}'
  env -u DISPATCH_LABEL "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > /dev/null 2>&1
  if [ "$2" = plain ]; then
    rsreset_keep_answers
    env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $S7B --repo "$T/repo" --on here --headless > /dev/null 2>&1
  else
    DISPATCH_MAX_RUNS=5 python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
  fi
  QP=$(qplists "$HA" | head -1); QLOG=$(qenv "$QP" DISPATCH_LOG); : > "$T/claude.calls"
  S3_DO="${4:-}" B="$S3BIN/wharf-runs/bin" DISPATCH_MAX_RUNS=5 DISPATCH_ASK="$HASK" ASK_DISPATCH_QUEUE="$QB" qfire "$QP" > "$T/s3.fire" 2>&1
  tail -n 1 "$(dirname "$QLOG")/attempts.jsonl" > "$T/s3.gate" 2>/dev/null
  printf '%s %s' "$(qget $S7K state 2>/dev/null)" "$(grep -c '^claude' "$T/claude.calls")"
}
check "$(s3exit 4 resumed)" "queued 0" "answerapply's 4 (may pass next time): a resumed entry is handed back"
has "$T/s3.gate" "apply-retry" "  under apply-retry"
check "$(s3exit 4 plain | sed 's/^[a-z]* *//')" "1" "  a plain fire says so and starts"
has "$T/claude.calls" "Answered, and not written on this branch yet: docs/x.md D1. The launcher writes each at the branch's next run" "  …and the run's prompt names the answer it goes on without"
check "$(s3exit 5 resumed)" "queued 0" "its 5 (busy): a resumed entry is handed back"
has "$T/s3.gate" "apply-retry" "  under the same code"
check "$(s3exit 5 plain | sed 's/^[a-z]* *//')" "1" "  a plain fire skips the apply and starts"
has "$T/claude.calls" "Answered, and not written on this branch yet: docs/x.md D1." "  …its prompt too"
check "$(s3exit 5 plain 'answers pushed, but it was not fast-forwarded (git is still moving the tree)')" "queued 0" "  git still writing the tree: nothing starts in it, a plain fire too"
check "$(s3exit 5 plain 'answers for docs/x.md D1 were not applied locally (index.lock held)')" "queued 0" "  nor where the lock came as the tree was moved"
check "$(s3exit 143 plain)" "queued 0" "  nor after an apply that was cut"
check "$(s3exit 1 resumed | sed 's/^[a-z]* *//')" "0" "its 1 (will recur): refused once, no claude"
has "$T/s3.gate" "refused-for-good" "  for good"
check "$(s3exit 1 plain - | sed 's/^[a-z]* *//')" "1" "a 1 with no word (a crash, a file that does not open) is this host's fault: a plain fire starts"
check "$(s3exit 1 resumed -)" "queued 0" "  a resumed entry is handed back"
has "$T/s3.gate" "apply-retry" "  under apply-retry, never for good"
# origin's branch past this worktree after the call: a commit of someone else's, taken in, is no tree this fire judged; an
# origin that went away mid-call says nothing of a push that was in flight
S3PEER="git --git-dir='$T/origin.git' update-ref refs/heads/$S7B \$(git --git-dir='$T/origin.git' -c user.name=p -c user.email=p commit-tree -p $S7SEED -m peer '$S7SEED^{tree}')"
check "$(s3exit 4 plain 'a stand-in' "$S3PEER")" "queued 0" "a peer's commit that came meanwhile: nothing starts on a tip this fire never judged"
has "$QLOG" "moved by more than its answers meanwhile" "  said"
S3AWAY="mv '$T/origin.git' '$T/origin.away'"
check "$(s3exit 4 plain 'a stand-in' "echo tip 0; $S3AWAY"; mv "$T/origin.away" "$T/origin.git")" "queued 0" "origin away after the call: nothing starts beside a push that may have landed"
has "$T/s3.gate" "apply-retry" "  under apply-retry"
check "$(s3exit 5 plain 'the tree has an apply in progress (apply.lock held): skipping' "$S3AWAY"; mv "$T/origin.away" "$T/origin.git")" "queued 0" "  nor beside another apply, which may be pushing"
s3exit 5 plain 'the tree is held (a lander): skipping apply' "$S3AWAY" > "$T/s3.held"; mv "$T/origin.away" "$T/origin.git"
# the log is every fire's: read from this one's own line on
check "$(sed -n '/the tree is held (a lander)/,$p' "$QLOG" | grep -cE 'origin did not say|the run goes on')" "1" "  an apply that never came to a push is no reason to wait: a held tree"
check "$(sed -n '/the tree is held (a lander)/,$p' "$QLOG" | grep -c 'the run goes on: the answers not applied')" "1" "  …the fire goes on without them"
# the read after the merge of main, and the prompt's note, each function alone over stand-ins
S3M="$T/s3-merged"; mkdir -p "$S3M/bin"
printf '#!/bin/sh\necho "$*" >> "%s/asked"\ncat "%s/rows"\n' "$S3M" "$S3M" > "$S3M/ask"; chmod +x "$S3M/ask"
printf 'import sys\nprint(open("%s/tail").read(), end="")\nsys.exit(int(open("%s/rc").read()))\n' "$S3M" "$S3M" > "$S3M/bin/answerapply.py"
{ echo 'resumed=0'; sed -n '/^stored_n=0; stored_rc=0/,/^stored_fire() {/p' "$B/dispatch" | sed '$d'; sed -n '/^stored_merged() {/,/^}/p;/^stored_note() {/,/^}/p' "$B/dispatch"
  printf 'p_ask="%s/ask"; p_helm=x; repo="%s"; branch=b; wt="%s"; here="%s"; stored_fired=1\n' "$S3M" "$T/repo" "$T/repo" "$S3M"; } > "$S3M/lib"
printf '1\nwait D1 docs/x.md\n' > "$S3M/rows"
check "$(bash -c '. "$1"; stored_wait=""; stored_merged other; echo "$stored_left $stored_wait"' _ "$S3M/lib" | tail -n 1)" "1 D1 docs/x.md" "a newer answer to an item this fire applied waits, and is said after the merge of main"
check "$(cat "$S3M/asked")" "stored --repo $T/repo --branch b --worktree $T/repo --keep" "  read by a call that drops nothing: the run holds the rows it applied until its end"
check "$(bash -c '. "$1"; stored_wait=""; stored_applied=First.; stored_merged other > /dev/null; echo "$stored_applied"' _ "$S3M/lib")" "First. Answered, and not written on this branch yet: docs/x.md D1. The launcher writes each at the branch's next run: leave open what rests on it, and ask none of it again." "  the run's prompt names it too"
printf '0' > "$S3M/rc"; echo "applied D2 docs/y.md" > "$S3M/tail"
check "$(bash -c '. "$1"; stored_went="D1 docs/x.md"; stored_note; echo "$stored_applied"' _ "$S3M/lib" | grep -o 'commit: .*[.]md')" "commit: D2 of docs/y.md" "the prompt names what the branch's tip holds"
printf '4' > "$S3M/rc"; : > "$S3M/tail"
bash -c '. "$1"; stored_went="D1 docs/x.md"; stored_note; echo "$stored_applied"' _ "$S3M/lib" > "$S3M/out"
has "$S3M/out" "could not be read (answerapply.py tail exit 4)" "  a tip that does not read is said"
has "$S3M/out" "last build commit: D1 of docs/x.md." "  …and the prompt names what this fire applied"
hasnt "$S3M/out" "not written on this branch yet" "  …and nothing as waiting where nothing is left"
S3SAID=$(bash -c '. "$1"; stored_left=1; stored_wait="D3 docs/z.md"; stored_note > /dev/null; stored_merged other > /dev/null; echo "$stored_applied"' _ "$S3M/lib")
check "$(printf '%s' "$S3SAID" | grep -o 'yet: [^.]*[.]md D[0-9]*' | paste -sd ' ' -)" "yet: docs/z.md D3 yet: docs/x.md D1" "  an answer the apply left is named, and one the merge brought in after it, each once"
check "$(sed -n '/^stored_apply() {/,/^}/p' "$B/dispatch" | grep -c 'grep -vxF -- "[$]stored_went"')" "1" "  stored_apply takes what went in off the waiting list"
# an apply that ends 4 though its push landed: stored_apply over a real origin, the tools beside it stand-ins. The answers its
# `holds` lines name are this run's (never marked left, or a late resume for them queues a spare build), the others wait
S3L="$T/s3-landed"; mkdir -p "$S3L/bin"; git init -q --bare "$S3L/origin.git"
git clone -q "$S3L/origin.git" "$S3L/wt" 2>/dev/null; git -C "$S3L/wt" checkout -q -b b; git -C "$S3L/wt" commit -q --allow-empty -m seed
git -C "$S3L/wt" send-pack -q "$S3L/origin.git" refs/heads/b:refs/heads/b > /dev/null 2>&1; S3LT=$(git -C "$S3L/wt" rev-parse HEAD)
printf 'import sys\nopen("%s/q", "a").write(" ".join(sys.argv[1:]) + "\\n")\n' "$S3L" > "$S3L/q.py"
cat > "$S3L/bin/answerapply.py" <<'EOF'
import os, subprocess, sys
g = ["git", "--git-dir=" + os.environ["S3L"] + "/origin.git", "-c", "user.name=p", "-c", "user.email=p"]
new = subprocess.run(g + ["commit-tree", "-p", "refs/heads/b", "-m", "Answer: D1", "refs/heads/b^{tree}"], capture_output=True, text=True, check=True).stdout.strip()
print("tip " + new)
print("holds D1 docs/x.md")
if os.environ["S3L_LANDS"] == "1":
    subprocess.run(g + ["update-ref", "refs/heads/b", new], check=True)
print("== the applied answers (docs/x.md D1) did not push (timed out): worktree untouched")
sys.exit(4)
EOF
{ sed -n '/^stored_n=0; stored_rc=0/,/^stored_fire() {/p' "$B/dispatch" | sed '$d'
  sed -n '/^stored_apply() {/,/^}/p;/^stored_wait_tree() {/,/^}/p;/^stored_behind() {/,/^}/p' "$B/dispatch"
  printf 'merge_run_left() { :; }; screen_live() { return 1; }; spawn_judge() { :; }; lend_traps() { :; }; unlend_traps() { :; }\n'
  printf 'lock_live() { return 3; }; set_fail_class() { :; }; queue_refused() { echo "handed back: $1"; }\n'
  printf 'Q="%s/q.py"; p_ask=x; branch=b; repo="%s/wt"; wt="$repo"; here="%s"; fromq=""; qeid=e1; self_host=h; qctx=()\n' "$S3L" "$S3L" "$S3L"; } > "$S3L/lib"
s3landed() {   # <resumed> <lands> <waiting rows>: the log, then what still waits, HEAD's subject and what the queue was told
  git --git-dir="$S3L/origin.git" update-ref refs/heads/b "$S3LT"; git -C "$S3L/wt" reset -q --hard "$S3LT"; rm -f "$S3L/q"
  S3L="$S3L" S3L_LANDS="$2" bash -c '. "$1"; resumed=$2; stored_wait=$3; stored_apply; echo "waits [$stored_wait] left $stored_left"' _ "$S3L/lib" "$1" "$3" > "$S3L/out" 2>&1
  printf '%s|%s|%s' "$(sed -n 's/^waits //p' "$S3L/out" | paste -sd ' ' -)" "$(git -C "$S3L/wt" log -1 --format=%s)" "$(cat "$S3L/q" 2>/dev/null)"
}
S3TOOK="answers took --repo $S3L/wt --branch b --entry e1 --left"
check "$(s3landed 0 1 'D1 docs/x.md')" "[] left 0|Answer: D1|" "a push that landed and said it failed: its answers are this run's, no row marked left"
has "$S3L/out" "the push of the answers said it failed, but b holds them (D1 docs/x.md)" "  said"
hasnt "$S3L/out" "the answers not applied" "  …and none of them is called not applied"
check "$(s3landed 1 1 'D1 docs/x.md')" "[] left 0|Answer: D1|" "  a resumed entry goes on with them too"
check "$(s3landed 0 1 "$(printf 'D1 docs/x.md\nD2 docs/x.md')")" "[D2 docs/x.md] left 1|Answer: D1|$S3TOOK --applied D1 docs/x.md" "  one it did not hold waits on, and is alone marked left"
has "$S3L/out" "the answers not applied (docs/x.md D2) wait in the store" "  …said"
check "$(s3landed 0 0 'D1 docs/x.md')" "[D1 docs/x.md] left 1|seed|$S3TOOK" "a push that did not land: what its commit held still waits"
check "$(s3landed 1 0 'D1 docs/x.md')" "|seed|" "  and a resumed entry is handed back"
has "$S3L/out" "handed back: a resumed entry's answers wait in the store, and they could not be applied yet" "  …for now"
# a job with no claim: the child it waits on is stopped with it, or it would commit and push for a run that is over
{ sed -n '/^lend_traps() {/,/^}/p' "$B/dispatch"; printf 'fromq=""; landq=""; lend_traps\nsleep 60 & qkid=$!\necho "$qkid" > "%s"\nwait "$qkid"\n' "$T/s3.kid"; } > "$T/s3.lend"
rm -f "$T/s3.kid"; bash "$T/s3.lend" & S3SH=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$T/s3.kid" ] && break; sleep 0.3; done
kill -TERM "$S3SH"; wait "$S3SH" 2>/dev/null; S3RC=$?; sleep 0.3
check "$S3RC $(kill -0 "$(cat "$T/s3.kid")" 2>/dev/null && echo alive || echo gone)" "143 gone" "a stopped one-shot stops the apply it waits on"
check "$(sed -n '/^stored_apply() {/,/^}/p' "$B/dispatch" | grep -nE '^  (lend_traps|wait "[$]qkid".*|unlend_traps)$' | cut -d: -f2 | cut -c1-14 | paste -sd ' ' -)" "  lend_traps   wait "'"$qkid"'"   unlend_traps" "  lent for the apply's wait alone"
check "$(s3exit 3 resumed | sed 's/^[a-z]* *//')" "1" "its 3 (none left): the run starts"
rm -rf "$S3BIN"

# three relay and answer rounds: the store holds one row each time and none after the last end
s7reset
for n in 1 2 3; do
  s7relayed '{"args": ["--headless"], "env": {}}'
  printf '%s\n' "" "- **D$((n + 1)) — round $n**" "  - A — yes" "  - B — no" "" "  Reversible: yes" "" "  ➤ Recommended: A" "" "  ➤ Answer:" "" > "$T/s7-item"
  if [ "$n" -gt 1 ]; then
    git -C "$S7WT" pull -q --ff-only origin $S7B 2>/dev/null; echo "round $n" >> "$S7WT/f.txt"; git -C "$S7WT" add f.txt; cat "$T/s7-item" >> "$S7WT/docs/x.md"
    git -C "$S7WT" commit -qam "D$((n + 1))"; git -C "$S7WT" send-pack -q "$T/origin.git" "HEAD:refs/heads/$S7B" > /dev/null 2>&1
  fi
  item=D1; [ "$n" -gt 1 ] && item="D$((n + 1))"
  env -u DISPATCH_LABEL "$B/dispatch" $S7B --repo "$T/repo" --resume-entry \
    --answer "[{\"rel\": \"docs/x.md\", \"item\": \"$item\", \"line\": \"Relayed from sk-1 (skipper, 2026-11-24): B\", \"from\": \"sk-1\"}]" > /dev/null 2>&1
  r_before=$(s7rows); rm -f "$T/s7.order"
  s7fire > "$T/s7.fire" 2>&1
  check "$r_before|$(s7rows)" "$item|" "three rounds: round $n's put holds one row ($item), none after its run's end"
  [ "$r_before|$(s7rows)" = "$item|" ] || { sed 's/^/       f /' "$T/s7.fire"; tail -12 "$QLOG" 2>/dev/null | sed 's/^/       | /'; sed 's/^/       o /' "$T/s7.order" 2>/dev/null; }
done

# an unreadable store: a --resumed entry handed back for now, a plain fire starts and says so
cat > "$T/ask-unread" <<EOF
#!/bin/sh
echo "\$*" >> "$T/ask-unread.calls"
case "\$1" in stored) echo 0; exit 4;; esac
exit 0
EOF
chmod +x "$T/ask-unread"
s7reset; s7relayed '{"args": ["--headless"], "env": {}}'
env -u DISPATCH_LABEL "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > /dev/null 2>&1
DISPATCH_MAX_RUNS=5 python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1; QP=$(qplists "$HA" | head -1); QLOG=$(qenv "$QP" DISPATCH_LOG); : > "$T/claude.calls"
DISPATCH_MAX_RUNS=5 DISPATCH_ASK="$T/ask-unread" qfire "$QP" > /dev/null 2>&1
check "$(qget $S7K state) $(grep -c '^claude' "$T/claude.calls")" "queued 0" "an unreadable store: a --resumed entry handed back, no claude"
has "$QLOG" "queued again: a resumed entry's answers wait in the store, and the store did not read (ask stored exit 4)" "  with the cap's waiting words"
s7reset
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $S7B --repo "$T/repo" --on here --headless > /dev/null 2>&1
QP=$(qplists "$HA" | head -1); QLOG=$(qenv "$QP" DISPATCH_LOG); : > "$T/claude.calls"
DISPATCH_MAX_RUNS=5 DISPATCH_ASK="$T/ask-unread" qfire "$QP" > /dev/null 2>&1
check "$(grep -c '^claude' "$T/claude.calls")" "1" "  a plain fire with the store unread: it starts"
has "$QLOG" "the answer store did not read (ask stored exit 4): this fire goes on" "  and says so"

# no helm on the host: a plain fire starts and says so; a --resumed entry is handed back
s7reset
env -u DISPATCH_LABEL DISPATCH_MAX_RUNS=5 "$B/dispatch" $S7B --repo "$T/repo" --on here --headless > /dev/null 2>&1
QP=$(qplists "$HA" | head -1); QLOG=$(qenv "$QP" DISPATCH_LOG); : > "$T/claude.calls"
DISPATCH_MAX_RUNS=5 DISPATCH_HELM= qfire "$QP" > /dev/null 2>&1
check "$(grep -c '^claude' "$T/claude.calls") $(grep -c 'no helm here (its ask): the answer store is not read at this fire' "$QLOG")" "1 1" "no helm here: a plain fire starts, said once"
s7reset; s7relayed '{"args": ["--headless"], "env": {}}'
env -u DISPATCH_LABEL "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > /dev/null 2>&1
DISPATCH_MAX_RUNS=5 python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1; QP=$(qplists "$HA" | head -1); QLOG=$(qenv "$QP" DISPATCH_LOG); : > "$T/claude.calls"
DISPATCH_MAX_RUNS=5 DISPATCH_HELM= qfire "$QP" > /dev/null 2>&1
check "$(qget $S7K state) $(grep -c '^claude' "$T/claude.calls")" "queued 0" "  a --resumed entry there: handed back, no claude"
has "$QLOG" "helm (its ask) is not installed" "  saying why"

# --resumed: the queue's flag, past dispatch's parser on a claimed job alone
env -u DISPATCH_LABEL "$B/dispatch" $S7B --repo "$T/repo" --resumed > /dev/null 2> "$T/err"
check "$?" "2" "--resumed typed with no --from-queue: refused (exit 2)"
has "$T/err" "--resumed is the queue's flag on a resumed entry, given with --from-queue alone" "  said"
# an older host's claimable (FLAGS without --resumed, as on main before S7) skips a resumed entry; this one claims it
check "$(QB="$QB" python3 -c 'import importlib.machinery, os
q = importlib.machinery.SourceFileLoader("dq_s7", os.environ["QB"]).load_module()
e = {"args": ["--headless", "--resumed"], "needs": ["feat-x"]}
now = q.bad_args(e)
q.FLAGS.pop("--resumed")
print(now, "|", q.bad_args(e))' 2>&1)" "None | flag '--resumed' is not one a queued run may carry" \
  "a resumed entry with --needs: this host's queue reads its args; an older host's (no --resumed in FLAGS) refuses it"

# the apply (a fetch, a push) is outside the start lock, and before the fire's merge of main: what it pushes is the answers
# alone, and base_unmerge can still take back a merge no run used
check "$(sed -n '/^  \[ \${#afters\[@\]} -gt 0 \] || wip_limit_gate "\$brief"$/,/^  \[ \${#afters\[@\]} -gt 0 \] || base_merge/p' "$B/dispatch" | grep -c '^  stored_fire ')" "1" \
  "the stored answers are applied after the WIP gate and before main is merged in"
check "$(sed -n '/^  if \[ "\$sm_left" = 1 \]; then$/,/^  fi$/p' "$B/dispatch" | grep -oE 'mpre=|after_merge|base_merge|stored_merged "[$]mpre"' | paste -sd ' ' -)" \
  'mpre= after_merge base_merge stored_merged "$mpre"' "  the merge left to a fallback's Claude run says which answers wait after it, as the fire's own does"
check "$(grep -c '\[ -n "\$qback" \] || stored_end' "$B/dispatch") $(grep -c 'run_headless; queue_ended; stored_end;' "$B/dispatch") $(grep -c 'then stored_end; else stored_end quiet; fi$' "$B/dispatch")" "1 1 1" \
  "the store is settled after queue_ended on the rc road (under qback), the headless road and the vendor road"

# the no-home road, whole: the worktree made, the row written by ask pend before the job is loaded
cat > "$T/ask-pend" <<EOF
#!/bin/sh
echo "ask \$1" >> "$T/calls"
case "\$1" in pend) [ -n "\${PEND_RC:-}" ] && exit "\$PEND_RC"; exec "$HASK" "\$@";; esac
exec "$HASK" "\$@"
EOF
chmod +x "$T/ask-pend"
s7reset; rm -f "$(cfg_own wharf-runs/queue-repo)"; : > "$T/calls"
git -C "$T/repo" fetch -q origin
env -u DISPATCH_LABEL DISPATCH_ASK="$T/ask-pend" "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > "$T/out" 2>&1
check "$?" "0" "no queue home, --resume-entry --answer: exit 0"
check "$(grep -n 'ask pend\|bootstrap' "$T/calls" | cut -d: -f2 | cut -c1-9 | tr '\n' ',')" "ask pend,bootstrap,"  "  ask pend wrote the row before the job was loaded"
check "$(sed -n 's/.*"item": "\(D[0-9]*\)".*/\1/p' "$(git -C "$S7WT" rev-parse --absolute-git-dir)/claude/pending-answers.jsonl" 2>/dev/null)" "D1" "  the row in the worktree it made"
S7P=$(ls "$HA"/.local/state/wharf-runs/jobs/*.rs7.*.plist 2>/dev/null | head -1)
rm -f "$T/s7.order"
DISPATCH_CLAUDE="$T/claude-s7" DISPATCH_ASK="$HASK" qfire "$S7P" > /dev/null 2>&1
check "$(sed -n 2p "$T/s7.order")" "$S7COMMIT" "  the fired one-shot applies it before claude starts"
"$B/dispatch" $S7B --repo "$T/repo" --cancel > /dev/null 2>&1
# the default host's pick (auto) never sends the one-shot to a peer: its row waits in this host's worktree (round 2)
s7reset; : > "$T/calls"; : > "$T/ssh.calls"
env -u DISPATCH_LABEL DISPATCH_DEFAULT_ON=auto DISPATCH_ASK="$T/ask-pend" "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > "$T/out" 2>&1
check "$? $(grep -c bootstrap "$T/calls") $(grep -c . "$T/ssh.calls")" "0 1 0" "  under the default host's pick (auto): the one-shot loaded here, where its row waits, never a peer's"
"$B/dispatch" $S7B --repo "$T/repo" --cancel > /dev/null 2>&1
for c in 7 4; do
  s7reset; : > "$T/calls"
  env -u DISPATCH_LABEL DISPATCH_ASK="$T/ask-pend" PEND_RC=$c "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > /dev/null 2> "$T/err"
  check "$? $(grep -c bootstrap "$T/calls")" "$c 0" "  a stub ask pend exiting $c: dispatch exits $c, no job loaded"
done
has "$T/err" "the next step waits for a run to end" "  the 4 with the cap's waiting words"
for v in DISPATCH_ASK DISPATCH_HELM; do
  s7reset; : > "$T/calls"
  env -u DISPATCH_LABEL "$v=" "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > /dev/null 2>&1
  check "$? $(grep -c bootstrap "$T/calls")" "4 0" "  no \$p_${v#DISPATCH_} there (${v} empty): exit 4, no job loaded"
done
s7reset; : > "$T/calls"; mkdir -p "$(dirname "$S7WT")"; : > "$S7WT"
env -u DISPATCH_LABEL DISPATCH_ASK="$T/ask-pend" "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > /dev/null 2>&1
check "$? $(grep -c 'ask pend' "$T/calls") $(grep -c bootstrap "$T/calls")" "4 0 0" "  a worktree that cannot be made: exit 4, pend never run, no job loaded"
rm -f "$S7WT"
# a live run of the branch here: its worktree is never fast-forwarded at the put
s7reset; git -C "$T/repo" fetch -q origin
git -C "$T/repo" worktree add -q "$S7WT" -b $S7B "origin/$S7B~1" 2>/dev/null
S7H=$(git -C "$S7WT" rev-parse HEAD); : > "$T/calls"
env -u DISPATCH_LABEL DISPATCH_ASK="$T/ask-pend" "$B/dispatch" $S7B --repo "$T/repo" --resume-entry --answer "$S7A" > /dev/null 2>&1
check "$? $(git -C "$S7WT" rev-parse HEAD) $(grep -c bootstrap "$T/calls")" "0 $S7H 1" "  a worktree already here (a live run's): not fast-forwarded, the row written, the job loaded behind it"
"$B/dispatch" $S7B --repo "$T/repo" --cancel > /dev/null 2>&1
# no clone and no record of the branch: refused for good before any worktree
s7reset; : > "$T/calls"
env -u DISPATCH_LABEL DISPATCH_ASK="$T/ask-pend" "$B/dispatch" claude/laptop/2026-11-24-nowhere --repo "$T/repo" --resume-entry --answer "$S7A" > /dev/null 2>&1
check "$? $(ls "$T/repo/.claude/worktrees" 2>/dev/null | grep -c nowhere) $(grep -c 'ask pend' "$T/calls")" "7 0 0" "  no clone and no record of the branch: exit 7, no worktree made, pend never run"
echo "$T/queue.git" > "$(cfg_own wharf-runs/queue-repo)"
s7reset
AFD="$T/afstate"; mkdir -p "$AFD"
rm -f "$AFD/landings" "$(cfg_own wharf-runs/only)" "$(cfg_own wharf-runs/features)"
AUTOFINISH_STATE_DIR="$AFD" env -u DISPATCH_LABEL DISPATCH_HOST=laptop "$B/dispatch" $BR --repo "$T/repo" --needs landings --headless > "$T/out" 2>&1
check "$? $(qget repo--demo state needs) $(qplists "$HA" | wc -l | tr -d ' ')" "0 queued ['landings'] 0" \
  "issue loop S10: --needs landings with no switch on queues instead of refusing, and loads nothing"
has "$T/out" "the landing switch is off here (bin/autofinish arm --landings)" "  and says why it stays queued"
echo '{"by": "t", "ts": "2026-11-01T17:00:00"}' > "$AFD/landings"
AUTOFINISH_STATE_DIR="$AFD" DISPATCH_HOST=laptop DISPATCH_MAX_RUNS=5 python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1
check "$(qget repo--demo state)" "claimed" "  once the landing switch turns on, a claim takes it"
s7reset
printf 'codex\n' > "$(cfg_own wharf-runs/only)"; echo "laptop:codex" > "$(cfg_own wharf-runs/features)"
AUTOFINISH_STATE_DIR="$AFD" env -u DISPATCH_LABEL DISPATCH_HOST=laptop "$B/dispatch" $BR --repo "$T/repo" --needs landings --headless > "$T/out" 2>&1
check "$? $(qget repo--demo state) $(qplists "$HA" | wc -l | tr -d ' ')" "0 queued 0" \
  "  an only builder host keeps non-vendor --needs landings queued even with a stale switch file"
has "$T/out" "this host takes only entries that need codex" "  naming the only restriction"
s7reset
AUTOFINISH_STATE_DIR="$AFD" env -u DISPATCH_LABEL DISPATCH_HOST=laptop "$B/dispatch" $BR --repo "$T/repo" --needs codex,landings --headless > "$T/out" 2>&1
check "$? $(qget repo--demo state)" "0 claimed" "  a vendor build (--needs codex,landings) bypasses landings on the builder host"
s7reset
rm -f "$AFD/landings" "$(cfg_own wharf-runs/only)" "$(cfg_own wharf-runs/features)"
fi
# ---- part 4: queue-no-eat S4 (docs/queue-no-eat-2026-11-16.md): fire-path settle classes, handover-before-ended, --start --queued
if part_on 4; then
echo "queue-no-eat S4: fire-path settle classes, handover-before-ended, dropped env vars, next recorded, and --start --queued"
S4B=claude/laptop/2026-11-30-s4q
S4PRIN=claude/laptop/2026-11-30-s4prin
S4NOB=claude/laptop/2026-10-02-nobrief
S4WT="$T/repo/.claude/worktrees/s4q"
S4PRINWT="$T/repo/.claude/worktrees/s4prin"
S4HEAD=$(git -C "$T/repo" show-ref --verify --quiet "refs/heads/$S4B" && git -C "$T/repo" rev-parse "refs/heads/$S4B" || :)
if [ -z "$S4HEAD" ]; then
  git -C "$T/repo" worktree add -q -b "$S4B" "$T/s4mk" main
  mkdir -p "$T/s4mk/docs/handoff"
  printf 'Build S4 queue-no-eat task.\n' > "$T/s4mk/docs/handoff/2026-11-30-s4q.md"
  git -C "$T/s4mk" add docs/handoff/2026-11-30-s4q.md
  git -C "$T/s4mk" -c user.email=t@t -c user.name=t commit -qm "seed s4q"
  git -C "$T/repo" worktree remove --force "$T/s4mk"
  S4HEAD=$(git -C "$T/repo" rev-parse "refs/heads/$S4B")
fi
git --git-dir="$T/repo/.git" send-pack --force "$T/origin.git" "$S4B:refs/heads/$S4B" >/dev/null 2>&1
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "main:refs/heads/main" >/dev/null 2>&1 || git --git-dir="$T/origin.git" update-ref refs/heads/main "$(git -C "$T/repo" rev-parse main)"
git -C "$T/repo" fetch -q origin main >/dev/null 2>&1 || :
if ! git -C "$T/repo" show-ref --verify --quiet "refs/heads/$S4PRIN"; then
  git -C "$T/repo" worktree add -q -b "$S4PRIN" "$T/s4mkp" main
  mkdir -p "$T/s4mkp/docs/handoff"
  printf 'Build principal S4 task.\nTier: principal-worker\n' > "$T/s4mkp/docs/handoff/2026-11-30-s4prin.md"
  git -C "$T/s4mkp" add docs/handoff/2026-11-30-s4prin.md
  git -C "$T/s4mkp" -c user.email=t@t -c user.name=t commit -qm "seed s4prin"
  git -C "$T/repo" worktree remove --force "$T/s4mkp"
fi
git --git-dir="$T/repo/.git" send-pack --force "$T/origin.git" "$S4PRIN:refs/heads/$S4PRIN" >/dev/null 2>&1

brow_s4() {
  printf '{"host": "%s", "protocol": 3, "at": %s, "load": {}, "mem": {}, "limits": {}, "headroom": {"room": true}, "slots": {"busy": 0, "cap": 3}, "runs": []%s}\n' \
    "$1" "$(date +%s)" "${2:+, \"features\": [\"$2\"]}" > "$T/s4brow.json"
  DISPATCH_HOST=$1 python3 "$QB" hosts put --file "$T/s4brow.json" --refresh > /dev/null 2>&1
}
s4get() {
  "${QGIT[@]}" show "refs/regatta/queue:queue/$1.json" 2>/dev/null | python3 -c 'import json, sys
d = json.load(sys.stdin)
out = []
for k in sys.argv[1:]:
    v = d
    for p in k.split("."):
        if isinstance(v, dict):
            v = v.get(p)
        elif isinstance(v, list):
            try:
                v = v[int(p)]
            except (ValueError, IndexError):
                v = None
        else:
            v = None
    out.append("-" if v is None else json.dumps(v) if isinstance(v, (dict, list)) else str(v))
print(" ".join(out))' "${@:2}"
}
s4reset() {
  qreset
  "${QGIT[@]}" update-ref -d refs/regatta/hosts 2>/dev/null || :
  rm_own "$HA/Library/Caches/run-seed/queue" "$HA/Library/Caches/run-seed/queue-local"
  rm -f "$HA/Library/Logs/claude-weekly/queue.jsonl" "$T/s4.env" "$T/s4.calls" "$T/s4.af" "$T/s4.out"
  rm_own "$RUNS"/00000000-00009*.json "$RUNS"/*-repo.s4q.*.json 2>/dev/null || :
  if [ -d "$S4WT" ]; then
    local gd
    gd=$(git -C "$S4WT" rev-parse --absolute-git-dir 2>/dev/null) && rm -f "$gd/claude/build-review.json" "$gd/claude/handover.json"
    git -C "$T/repo" worktree remove --force "$S4WT" 2>/dev/null || :
  fi
  if [ -d "$S4PRINWT" ]; then
    git -C "$T/repo" worktree remove --force "$S4PRINWT" 2>/dev/null || :
  fi
  git -C "$T/repo" update-ref "refs/heads/$S4B" "$S4HEAD" 2>/dev/null || :
  git --git-dir="$T/repo/.git" send-pack --force "$T/origin.git" "$S4B:refs/heads/$S4B" >/dev/null 2>&1
git --git-dir="$T/repo/.git" send-pack "$T/origin.git" "main:refs/heads/main" >/dev/null 2>&1 || git --git-dir="$T/origin.git" update-ref refs/heads/main "$(git -C "$T/repo" rev-parse main)"
git -C "$T/repo" fetch -q origin main >/dev/null 2>&1 || :
  brow_s4 laptop
}

cat > "$T/s4claude" <<'SH'
#!/usr/bin/env bash
env > "$S4_ENV_FILE"
echo "claude $*" >> "$S4_CALLS_FILE"
sid=""; prev=""
for a in "$@"; do
  [ "$prev" = --session-id ] && sid="$a"
  prev="$a"
done
for cdir in "$HOME/.claude" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"; do
  mkdir -p "$cdir/projects/t"
  if [ -z "${S4NOREPLY:-}" ]; then
    python3 -c 'import json, sys; print(json.dumps({"type": "assistant", "isApiErrorMessage": sys.argv[2] == "1", "message": {"content": [{"type": "text", "text": sys.argv[1]}]}}, separators=(",", ":")))' \
      "${S4REPLY:-Built.}" "${S4APIERROR:-0}" > "$cdir/projects/t/$sid.jsonl"
  fi
done
if [ "${S4OPEN:-0}" = 1 ]; then
  printf '# Plan\n\n## Action plan\n\n- **S1 — Finish work** · session · status: not started\n' > docs/s4-plan.md
  printf '\nSteps: S1 of docs/s4-plan.md\n' >> docs/handoff/2026-11-30-s4q.md
  git add docs
fi
if [ "${S4ASK:-0}" = 1 ]; then
  # an owner's D-item the build asked (no landing question): the hand-over judge reads it "open for the owner"
  printf '# Export — design\n\nWritten by `architect`\n\n- **D1 — Where the export job runs.**\n  - A — rent a cloud VM\n  - B — a cron job on the node\n\n  Reversible: no\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n' > docs/s4-asked.md
  git add docs
fi
if [ "${S4COMMIT:-0}" = 1 ]; then
  echo "built $sid" > s4-work.txt
  git add s4-work.txt
  git -c user.email=t@t -c user.name=t commit -qm "s4 work" >/dev/null
  if [ "${S4PUSH:-1}" = 1 ]; then
    br=$(git branch --show-current)
    git send-pack "$S4_ORIGIN" "HEAD:refs/heads/$br" >/dev/null 2>&1
  fi
fi
if [ "${S4DIRTY:-0}" = 1 ]; then
  echo "unfinished work" > s4-dirty.txt
fi
if [ "${S4CAPREV:-0}" = 1 ]; then
  gd=$(git rev-parse --absolute-git-dir)
  mkdir -p "$gd/claude"
  br=$(git branch --show-current)
  # S4CAPPARK: build-review park's receipt, its loop ended just before and its record a little after S4AFTER's put
  python3 -c 'import json, sys, time
t = int(time.time())
d = {"session": sys.argv[1], "branch": sys.argv[2], "ended": 100, "outcome": "cap", "why": "2 rounds at cap", "rounds": [{"round": 5}]}
if sys.argv[4]:
    d.update(ended=t - 5, parked={"road": sys.argv[4], "line": "the fix round (dispatch --next)", "at": t + 3600})
json.dump(d, open(sys.argv[3], "w"))' "$sid" "$br" "$gd/claude/build-review.json" "${S4CAPPARK:-}"
fi
if [ -n "${S4AFTER:-}" ]; then
  S4SID="$sid" sh -c "$S4AFTER"
fi
[ -z "${S4SLEEP:-}" ] || exec sleep "$S4SLEEP"
exit "${S4EXIT:-0}"
SH
chmod +x "$T/s4claude"
cat > "$T/s4afrun" <<'SH'
#!/usr/bin/env bash
echo "afrun $*" >> "$S4_AF_FILE"
exit 0
SH
chmod +x "$T/s4afrun"
mkdir -p "$T/s4afstate"
echo '{"by": "t", "ts": 1}' > "$T/s4afstate/armed"
_s4_afdir_set="${AUTOFINISH_STATE_DIR+1}" _s4_afdir="${AUTOFINISH_STATE_DIR:-}"
export AUTOFINISH_STATE_DIR="$T/s4afstate"
export S4_ENV_FILE="$T/s4.env" S4_CALLS_FILE="$T/s4.calls" S4_AF_FILE="$T/s4.af" S4_ORIGIN="$T/origin.git"

# 1. arm (no-login)
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1); QL=$(qenv "$QP" DISPATCH_LOG); : > "$QL"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=loggedout; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state history.-1.cls history.-1.code step)" "queued arm no-login 1" "S4 fromq: no-login settles as class arm without spending step"
check "$(s4get repo--s4q refused_by.laptop | grep -c '^[0-9][0-9]*$')" "1" "  and marks laptop in refused_by"

# 2. host (invalid worktree), wait (headroom and login limits)
s4reset
mkdir -p "$S4WT"
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state history.-1.cls history.-1.code)" "queued host worktree" "S4 fromq: an invalid worktree settles host"
rm_own "$S4WT"

s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a HEADROOM_SAMPLE="3 15 200"; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state history.-1.cls history.-1.code step)" "queued wait headroom 1" "S4 fromq: headroom settles wait without spending the budget"
check "$(s4get repo--s4q refused_by.laptop | grep -c '^[0-9][0-9]*$')" "1" "  skipping only this host (S4's landing review: no fleet-wide backoff)"
check "$(s4get repo--s4q not_before | grep -c '^[0-9][0-9]*$')" "0" "  and leaving every other host free to claim at once"
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1); S4L=$(qenv "$QP" DISPATCH_LOG)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a HEADROOM_SAMPLE="60 0 0" HEADROOM_DISK=1; qfire "$QP") > /dev/null 2>&1
has "$S4L" "disk on laptop: laptop: no room: 1 GB free on disk, under 20 GB" "S4 fromq: a full disk at the fire is said as the disk, never as memory"

s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=short; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state history.-1.cls history.-1.code)" "queued wait account-limits" "S4 pre-start login limits: wait for a reset, never an arm failure"

# A node can begin its tenancy handover after the claim. Use the real account response, not a stub reason:
# auto, bound and a hard login pin must use the retryable refusal even when pinned here (the local classifier path).
printf '{"accounts": [{"label": "acct-a", "provider": "claude", "home": "%s"}]}\n' "$T/acct-a" > "$T/pending-accounts.json"
for pin in '' laptop; do
  for selection in auto bound acct-a; do
    s4reset
    login_pin=; [ "$selection" != acct-a ] || login_pin=--login-pin   # as dispatch --account-pin puts it
    python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" ${pin:+--pin "$pin"} \
      --arg=--account --arg="$selection" ${login_pin:+--arg="$login_pin"} --claim "${QC[@]}" > /dev/null
    check "$(s4get repo--s4q state)" "claimed" "pending tenancy: $selection claimed before the hold (pin: $pin)"
    QP=$(qplists "$HA" | head -1); QL=$(qenv "$QP" DISPATCH_LOG); : > "$QL"; : > "$T/claude.calls"
    printf 'pending\n' > "$T/.pending-accounts.json.pending-tenancy"
    (export DISPATCH_ACCOUNT="$B/../../lighthouse/bin/account" ACCOUNTS_FILE="$T/pending-accounts.json" \
      TENANTS_FILE="$T/no-pending-tenants.json" ACCOUNT_BUDGETS="$T/no-pending-budgets.json" \
      ACCOUNT_ORCA=false ACCOUNT_SECURITY=false; qfire "$QP") > /dev/null 2>&1
    has "$QL" "queued again:" "  the $selection claim is handed back (pin: $pin)"
    has "$QL" "node-up tenancy is pending," \
      "  a hold after the $selection claim takes the retryable-refusal path (pin: $pin)"
    check "$(s4get repo--s4q state history.-1.cls history.-1.code not_before step)" "queued wait account-limits - 1" \
      "  no arm failure, fleet backoff or spent step"
    check "$(grep -c '^FAILED:' "$QL") $(wc -c < "$T/claude.calls" | tr -d ' ')" "0 0" \
      "  neither a failure line nor a session starts during the hold"
    rm "$T/.pending-accounts.json.pending-tenancy"
  done
done
s4reset

# 3. job (no-brief and refused-for-good on principal vendor)
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4NOB" --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--nobrief state park.cls park.code)" "parked job no-brief" "S4 fromq: no-brief settles as class job"

s4reset
brow_s4 laptop codex
printf 'laptop:codex\n' > "$(cfg_own wharf-runs/features)"
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4PRIN" --needs codex --arg=--harness --arg=codex --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a; qfire "$QP") > /dev/null 2>&1
rm -f "$(cfg_own wharf-runs/features)"
check "$(s4get repo--s4prin state park.cls park.code)" "parked job refused-for-good" "S4 fromq: refused-for-good settles as class job"

# 4. wait (after() live previous run timeout via DISPATCH_PREV_WAIT)
s4reset
sleep 60 & S4P=$!
printf '{"mode":"headless","repo":"%s","topic":"s4q","branch":"%s","pid":%s,"proc_start":"%s","session":"s-s4w","started":%s}' \
  "$T/repo" "$S4B" "$S4P" "$(pst $S4P)" "$(date +%s)" > "$RUNS/00000000-000091-repo.s4q.json"
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_PREV_WAIT=0.2; qfire "$QP") > /dev/null 2>&1
kill "$S4P" 2>/dev/null; wait "$S4P" 2>/dev/null || :
rm -f "$RUNS/00000000-000091-repo.s4q.json"
check "$(s4get repo--s4q state)" "queued" "S4 fromq: live prev-run after() wait settles as wait (re-queued, not parked)"
check "$(s4get repo--s4q not_before | grep -c '^[0-9][0-9]*$')" "1" "  carrying a wait backoff (not_before)"

# 5. owner asks, lifetime retries (DISPATCH_MAX_H), and review cap parks
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--yolo --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$T/s4afrun" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4REPLY=$'Built.\nSAM, THIS SESSION IS WAITING FOR YOU — tests failed'; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state park.cls park.code park.wake)" "parked person ask answer" "S4 fromq: WAITING parks as an ask that an answer wakes"
check "$(grep -c '"card": "queue-parked"' "$HA/Library/Logs/claude-weekly/queue.jsonl" 2>/dev/null)" "1" "  and files R18 queue-parked card"

s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--yolo --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$T/s4afrun" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4REPLY="WAITING FOR docs/s4-plan.md D1"; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state park.cls park.code park.wake)" "parked person ask answer" "S4 plain WAITING FOR: parks without an owner-name prefix"

s4reset
: > "$T/s4.af"
# Record and queue publication precede the watchdog: keep the CLI alive until that watchdog cuts it.
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--yolo --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$T/s4afrun" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" DISPATCH_MAX_H=0.0003 S4SLEEP=120 S4REPLY="Still working."; qfire "$QP") > /dev/null 2>&1
S4CUT_STATE=$(s4get repo--s4q state)
case "$S4CUT_STATE" in queued|claimed) S4CUT_STATE=ready;; esac
check "$S4CUT_STATE $(s4get repo--s4q history.-1.cls history.-1.code continue)" "ready unfinished cut True" "S4 fromq: MAX_H cut retries as unfinished/cut (a new claim may already hold it)"
check "$(wc -c < "$T/s4.af" 2>/dev/null | tr -d ' ')" "0" "  never launching autofinish"

s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--yolo --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_GATE=/usr/bin/true DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$T/s4afrun" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4CAPREV=1 S4COMMIT=1 S4REPLY="At review cap."; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state park.cls park.code)" "parked unfinished cap-review" "S4 fromq: review cap parks immediately as unfinished/cap-review"

# issue 1277: the run's build-review park put fix round 1 with --next; the supervisor hands park's receipt to the settle
S4PARKNEXT="DISPATCH_HOST=laptop python3 '$QB' enqueue --repo '$T/repo' --branch '$S4B' --by \"\$S4SID\" --arg=--note --arg=fix-round-1 --cap 3 --launchctl '$T/launchctl' --prefix org.example.claude --jobbin '$B/dispatch' > /dev/null"
for S4ROAD in fix-round ask; do
  s4reset
  python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--yolo --arg=--headless --claim "${QC[@]}" > /dev/null
  QP=$(qplists "$HA" | head -1)
  (export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_GATE=/usr/bin/true DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$T/s4afrun" \
    AUTOFINISH_STATE_DIR="$T/s4afstate" S4CAPREV=1 S4CAPPARK="$S4ROAD" S4COMMIT=1 S4AFTER="$S4PARKNEXT" S4REPLY="At review cap."; qfire "$QP") > /dev/null 2>&1
  if [ "$S4ROAD" = fix-round ]; then
    S4CPST=$(s4get repo--s4q state)
    case "$S4CPST" in queued|claimed) S4CPST=ready;; esac   # the fix round may be claimed already
    check "$S4CPST $(s4get repo--s4q step history.-1.outcome history.-1.code park args)" "ready 2 ended cap fix-round - [\"--note\", \"fix-round-1\"]" \
      "issue 1277: a Claude cap whose park put fix round 1 settles ended, its next queued as step 2, never parked"
    check "$(grep -c '"card": "queue-parked"' "$HA/Library/Logs/claude-weekly/queue.jsonl" 2>/dev/null)" "0" "  and files no queue-parked card"
    check "$(python3 -c 'import glob, json, sys
f = [p for p in glob.glob(sys.argv[1] + "/*-repo.s4q.*.json") if json.load(open(p)).get("launch")]
print(bool(f) and json.load(open(max(f, key=lambda p: __import__("os").path.getmtime(p))))["launch"].startswith("no launch — a next step is queued"))' "$RUNS")" \
      "True" "  its record's launch says the next step is queued, which helm's stalls read as no S6"
  else
    check "$(s4get repo--s4q state park.cls park.code step)" "parked unfinished cap-review 1" "  a park that asked (its fix rounds spent) still parks for a person, its next not taken"
  fi
done

# 6. unknown: unclassified non-zero exit
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" S4EXIT=1 S4REPLY="Aborted unexpectedly."; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state history.-1.cls)" "queued unknown" "S4 fromq: unclassified exit 1 settles as class unknown"

s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" S4APIERROR=1 S4REPLY="Server unavailable"; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state history.-1.cls history.-1.code)" "queued arm api-error" "S4 flagged API error: settles arm despite a zero CLI exit"

# 7. handover-before-ended + dropped env vars + next recorded
_s4_lctl_set="${WHARF_RUNS_LAUNCHCTL+1}" _s4_lctl="${WHARF_RUNS_LAUNCHCTL:-}"
_s4_wl_set="${HELLOWORLD_WORDLIST+1}" _s4_wl="${HELLOWORLD_WORDLIST:-}"
fixture_finish_ready "$HA/.claude"
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--yolo --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1); QL=$(qenv "$QP" DISPATCH_LOG); : > "$QL"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 \
  S4REPLY=$'Built.\nSAM, THIS SESSION IS WAITING FOR SOMETHING — dispatch'\''s launch (autofinish-run)'; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state kind)" "queued finish" "S4 handover-before-ended: built settles directly into queued FINISH"
check "$(python3 -c 'import glob, json, sys; fs = glob.glob(sys.argv[1]); print(json.load(open(fs[0])).get("launch") if fs else "")' "$RUNS/*-repo.s4q.*.json" 2>/dev/null)" "started: queued finish (ledger settle)" "  recording ledger-settle finish launch in the run record"
hasnt "$T/s4.env" "DISPATCH_QUEUE_JOB=" "  DISPATCH_QUEUE_JOB dropped from launched child env"
hasnt "$T/s4.env" "DISPATCH_QUEUE_LEASE=" "  DISPATCH_QUEUE_LEASE dropped from launched child env"
hasnt "$T/s4.env" "DISPATCH_QUEUE_SPAWN=" "  DISPATCH_QUEUE_SPAWN dropped from launched child env"
check "$(python3 -c 'import glob, json, sys; fs = glob.glob(sys.argv[1]); d = json.load(open(fs[0])) if fs else {}; print(bool(d.get("queue_job_id")), d.get("queue_lease_n"))' "$RUNS/*-repo.s4q.*.json" 2>/dev/null)" "True 1" "  S5 (R7, R10): run record stores queue_job_id and queue_lease_n"
check "$(s4get repo--s4q history.-1.outcome finish.by ended_at)" "built yolo -" "  no separate ended tombstone before FINISH"

for S4PROOF in dirty unpushed no-reply open-step; do
  s4reset
  S4PFLAGS=(--arg=--yolo)
  [ "$S4PROOF" != unpushed ] || S4PFLAGS=(--arg=--mode --arg=ask)   # no landing permission to publish this build on its behalf
  python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" ${S4PFLAGS[@]+"${S4PFLAGS[@]}"} --arg=--headless --claim "${QC[@]}" > /dev/null
  QP=$(qplists "$HA" | head -1)
  (export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
    AUTOFINISH_STATE_DIR="$T/s4afstate" S4REPLY="Built."
    case "$S4PROOF" in
      dirty) export S4DIRTY=1;;
      unpushed) export S4COMMIT=1 S4PUSH=0;;
      no-reply) export S4NOREPLY=1;;
      open-step) export S4OPEN=1 S4COMMIT=1;;
    esac
    qfire "$QP") > /dev/null 2>&1
  check "$(s4get repo--s4q state park.cls park.code)" "parked unfinished unproved" \
    "S4 $S4PROOF: a clean exit without completion proof parks, never built"
  # unproved-reason (2026-12-15): the park names which proof failed, never the bare word
  S4UWHY=$(s4get repo--s4q park.why)
  case "$S4UWHY" in "its build completion could not be proved: "?*) S4UWHY=named;; esac
  check "$S4UWHY" "named" "  its park names which proof failed"
  [ "$S4PROOF" != dirty ] || check "$(s4get repo--s4q park.why)" \
    "its build completion could not be proved: its worktree holds uncommitted changes" "  dirty: the uncommitted work is the reason, in next_action's words"
  # the fix round's review: a no-hand-over build's note stays its record's reason (helm's NO_HANDOVER
  # card), never replaced by the generic "could not be proved" decline
  [ "$S4PROOF" != unpushed ] || check "$(python3 -c 'import glob, json, os, sys
fs = sorted(glob.glob(sys.argv[1]), key=os.path.getmtime)
n = (json.load(open(fs[-1])).get("launch") or "") if fs else ""
print("kept" if n.startswith("no launch — no hand-over: ") else n)' "$RUNS/*-repo.s4q.*.json" 2>/dev/null)" \
    "kept" "  an ask-mode build keeps its no-hand-over note (the fix round's review)"
done

# logbook #3427 (handover-switch-off): a clean default build on a fleet host whose landing switch is off queues its
# landing in the fleet queue (keeping its build priority), and the landing waits for a host whose switch is on; mode
# ask still parks for the owner.
s4reset
rm -f "$T/s4afstate/landings"
mkdir -p "$T/s4afstate-armed"
printf '{"by": "t", "ts": 1}\n' > "$T/s4afstate-armed/landings"
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --priority high --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1); QL=$(qenv "$QP" DISPATCH_LOG); : > "$QL"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4REPLY="Built."; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state kind priority finish.by finish.rule)" "queued finish high handed C" \
  "S4 handover-switch-off (default): landing switch off on build host still queues handed finish keeping high priority"
check "$(s4get repo--s4q host)|$(s4get repo--s4q prefer)" "|" "  queued finish is unpinned and has empty prefer (no PREFER_GRACE for armed peers)"
has "$QL" "== fleet hand-over: the landing switch is off" "  logged fleet hand-over at build start"
check "$(python3 -c 'import glob, json, os, sys
fs = sorted(glob.glob(sys.argv[1]), key=os.path.getmtime)
d = json.load(open(fs[-1])) if fs else {}
print(d.get("handed"), d.get("launch"))' "$RUNS/*-repo.s4q.*.json" 2>/dev/null)" \
  "1 started: queued finish (ledger settle)" "  run record records handed=1 and ledger-settled finish launch"
AUTOFINISH_STATE_DIR="$T/s4afstate" python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1 || :
check "$(s4get repo--s4q state)" "queued" "  disarmed host claims no handed landing (stays queued)"
AUTOFINISH_STATE_DIR="$T/s4afstate-armed" DISPATCH_HOST=buildbox python3 "$QB" claim --host buildbox "${QC[@]}" > /dev/null 2>&1 || :
check "$(s4get repo--s4q state claimed_by)" "claimed buildbox" "  distinct armed host claims the queued landing immediately (no PREFER_GRACE)"
rm -f $(qplists "$HA")

# handed_held (binary file) on a disarmed finish-capable host unpins with hold=True and empty prefer, claimed by armed peer
s4reset
rm -f "$T/s4afstate/landings"
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --priority high --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4REPLY="Built." \
  S4AFTER='printf "a\000b" > blob.bin; git add blob.bin; git commit -qm "binary"; git push -q origin HEAD'; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state kind finish.by finish.hold finish.merge)" "queued finish handed True False" \
  "S4 handover-switch-off (handed_held): binary commit on disarmed host queues unpinned held finish"
check "$(s4get repo--s4q host)|$(s4get repo--s4q prefer)" "|" "  held finish is unpinned with empty prefer"
AUTOFINISH_STATE_DIR="$T/s4afstate" python3 "$QB" claim "${QC[@]}" > /dev/null 2>&1 || :
check "$(s4get repo--s4q state)" "queued" "  disarmed host does not claim held finish"
AUTOFINISH_STATE_DIR="$T/s4afstate-armed" DISPATCH_HOST=buildbox python3 "$QB" claim --host buildbox "${QC[@]}" > /dev/null 2>&1 || :
check "$(s4get repo--s4q state claimed_by)" "claimed buildbox" "  distinct armed host claims held finish immediately"
rm -f $(qplists "$HA")

# node-local confidential store (`local=<scope>:*`): never takes fleet hand-over when the landing switch is off
s4reset
rm -f "$T/s4afstate/landings"
S4LOCREG="$T/s4loc-repos.json"
printf '{"repos": {}, "scopes": {"loconly": {"repos": ["%s"], "confidential": true}}}\n' "$(cd "$T/repo" && pwd -P)" > "$S4LOCREG"
rm -rf "$HA/Library/Caches/run-seed/queue-local/loconly"
CLAUDE_REPOS_JSON="$S4LOCREG" python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export CLAUDE_REPOS_JSON="$S4LOCREG" DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" \
  DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4REPLY="Built."; qfire "$QP") > /dev/null 2>&1
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); p = d.get("park") or {}; print(d.get("state"), d.get("kind"), p.get("cls"), p.get("code"))' "$HA/Library/Caches/run-seed/queue-local/loconly/repo--s4q.json" 2>/dev/null)" \
  "parked None landing no-handover" "S4 handover-switch-off (local=*): node-local entry parks no-handover instead of stranding a local finish"
rm -rf "$HA/Library/Caches/run-seed/queue-local/loconly" "$S4LOCREG" $(qplists "$HA")

s4reset
rm -f "$T/s4afstate/landings"
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --priority high --arg=--mode --arg=ask --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4REPLY="Built."; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state kind park.cls park.code)" "parked - landing no-handover" \
  "S4 handover-switch-off (mode ask): still parks no-handover, never queues a finish (the lander declines it)"
check "$(s4get repo--s4q park.why)" "no hand-over: the mode is ask, the owner lands it" "  mode ask park names the owner"
check "$(python3 -c 'import glob, json, os, sys
fs = sorted(glob.glob(sys.argv[1]), key=os.path.getmtime)
d = json.load(open(fs[-1])) if fs else {}
print(d.get("handed"), (d.get("launch") or "").startswith("no launch — no hand-over: the mode is ask"))' "$RUNS/*-repo.s4q.*.json" 2>/dev/null)" \
  "None True" "  mode ask run record stays unhanded with its ask no-hand-over note"

# the round-1 review of #3427: a build its review loop prepared on the disarmed host keeps main's no-hand-over park
# where origin is not proved to hold its evidence, which the lander puts once the switch is on,
# never a launch-declined autofinish-run refusal
cat > "$T/s4prep.sh" <<'SH'
set -e
br=$(git branch --show-current); src=$(git rev-parse HEAD); rel=docs/handoff/2026-11-30-s4q.md
git rm -q "$rel"
git -c user.email=t@t -c user.name=t commit -qm "Docs: remove the completed build brief"
git send-pack --force "$S4_ORIGIN" "HEAD:refs/heads/$br" >/dev/null 2>&1
gd=$(git rev-parse --absolute-git-dir); mkdir -p "$gd/claude"
python3 - "$br" "$(git rev-parse HEAD)" "$src" "$rel" "$gd/claude/landing-ready.json" <<'PY'
import json, subprocess, sys
br, tip, src, rel, out = sys.argv[1:]
text = subprocess.run(["git", "show", src + ":" + rel], capture_output=True, text=True, check=True).stdout
json.dump({"branch": br, "tip": tip, "raw": src, "brief_tip": src, "brief_path": rel, "intent": text,
           "phase": "published"}, open(out, "w"))
PY
SH
s4reset
rm -f "$T/s4afstate/landings"
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --priority high --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4REPLY="Built." S4AFTER="sh $T/s4prep.sh"; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state kind park.cls park.code)" "parked - landing no-handover" \
  "S4 handover-switch-off (prepared): a prepared build on a disarmed host parks no-handover, no finish queued"
has <(s4get repo--s4q park.why) "no hand-over: the build was prepared on this host and its landing switch is off (build-review: the prepared build's evidence is not proved: " \
  "  its park names the preparation, the switch and why it stays"
[ -d "$S4WT" ] && rm -f "$(git -C "$S4WT" rev-parse --absolute-git-dir 2>/dev/null)/claude/landing-ready.json"
rm -f $(qplists "$HA")
# ...but one origin holds the evidence of goes to the queue, named and unpinned (finish-evidence-redo S5), and one whose put
# is refused all the same parks as the unproved one does, never launch-declined: origin stopped proving it between
# dispatch's ask and the put (the settle's road, --finish-spec), or anything else refused it (the direct put's road)
cat > "$T/s5prep.py" <<'PY'
import json, os, sys, time
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import landingready as r
wt = Path.cwd()
branch = r.git(wt, "branch", "--show-current")
receipt = r.prepare(wt, "origin/main", "Tool: finish s4q\n\nBuilt.\n\nCo-Authored-By: Bot <t@t>\n", wt / "docs/handoff/2026-11-30-s4q.md")
loop = dict(branch=branch, project="repo", session=os.environ["S4SID"], started=int(time.time()) - 9, ended=int(time.time()), outcome="clean",
            tip=receipt["tip"], rounds=[dict(round=1, found=0, left=0, check="green", reviewed=receipt["tip"])])
(Path(r.git(wt, "rev-parse", "--absolute-git-dir")) / "claude/build-review.json").write_text(json.dumps(loop))
assert r.retire_intent(wt, branch, receipt=receipt, landing=r.landing_evidence(wt, receipt, loop)) is None
PY
printf '#!/bin/sh\n# --finish-spec\ngit --git-dir="%s/origin.git" update-ref -d "refs/build-intent/%s"\nexec "%s/autofinish-run" "$@"\n' "$T" "$S4B" "$B" > "$T/s5gone"
printf '#!/bin/sh\necho "autofinish-run: another start on this worktree is under way"\nexit 3\n' > "$T/s5busy"
chmod +x "$T/s5gone" "$T/s5busy"
for S5RUN in "$B/autofinish-run" "$T/s5gone" "$T/s5busy"; do
  s4reset
  rm -f "$T/s4afstate/landings"
  python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --priority high --arg=--headless --claim "${QC[@]}" > /dev/null
  QP=$(qplists "$HA" | head -1)
  (export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$S5RUN" \
    AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4REPLY="Built." S4AFTER="python3 $T/s5prep.py $B"; qfire "$QP") > "$T/out" 2>&1
  if [ "$S5RUN" != "$B/autofinish-run" ]; then
    S5WHY="the prepared brief's evidence is on this host (origin holds none"; [ "$S5RUN" = "$T/s5gone" ] || S5WHY="another start on this worktree is under way"
    check "$(s4get repo--s4q state kind park.cls park.code)" "parked - landing no-handover" \
      "S5 (${S5RUN##*/}): a proved build's put refused all the same parks no-handover, never launch-declined"
    has <(s4get repo--s4q park.why) "its landing switch is off (autofinish-run exit 3: " "  in the park's own words"
    has <(s4get repo--s4q park.why) "$S5WHY" "  which say what refused it"
  else
    S5EV=$(git --git-dir="$T/origin.git" rev-parse "refs/build-intent/$S4B" 2>/dev/null)
    check "$(s4get repo--s4q state kind host finish.by finish.evidence)" "queued finish  handed $S5EV" \
      "S5 (proved): a prepared build on a disarmed host is queued for any armed one, its evidence named, and pinned nowhere"
  fi
  git --git-dir="$T/origin.git" update-ref -d "refs/build-intent/$S4B" 2>/dev/null
  [ -d "$S4WT" ] && rm -f "$(git -C "$S4WT" rev-parse --absolute-git-dir 2>/dev/null)/claude/landing-ready.json"
  rm -f $(qplists "$HA")
done
# ...and so does one whose one read of the tip, between dispatch's ask and the put, goes unanswered
s4reset
rm -f "$T/s4afstate/landings"
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --priority high --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
mkdir -p "$HA/.local/bin"
cat > "$HA/.local/bin/git" <<SH
#!/bin/sh
case "\$*" in
  *"ls-remote"*"refs/build-intent/"*) : > "$T/s5asked";;
  *"ls-remote --exit-code origin refs/heads/"*) if [ -e "$T/s5asked" ]; then rm -f "$T/s5asked"; : > "$T/s5blipped"; exit 128; fi;;
esac
exec "$(command -v git)" "\$@"
SH
chmod +x "$HA/.local/bin/git"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4REPLY="Built." S4AFTER="python3 $T/s5prep.py $B; rm -f $T/s5asked"; qfire "$QP") > "$T/out" 2>&1
check "$(s4get repo--s4q state kind park.cls park.code) $([ -e "$T/s5blipped" ] && echo blipped)" "parked - landing no-handover blipped" \
  "S5 (a silent tip read): a proved build parks no-handover, never launch-declined"
has <(s4get repo--s4q park.why) "its landing switch is off (origin could not vouch for this build tip" "  in the park's own words"
rm -f "$HA/.local/bin/git" "$T/s5asked" "$T/s5blipped" $(qplists "$HA")
git --git-dir="$T/origin.git" update-ref -d "refs/build-intent/$S4B" 2>/dev/null
[ -d "$S4WT" ] && rm -f "$(git -C "$S4WT" rev-parse --absolute-git-dir 2>/dev/null)/claude/landing-ready.json"
# ...a prepared fix round whose evidence is not proved on origin parks too, as a first build's does (R14)
s4reset
rm -f "$T/s4afstate/landings"
git clone -q --branch "$S4B" "$T/origin.git" "$T/s4fr" 2>/dev/null
printf '\n## Fix round 2026-12-22\n\n1. fix it\n' >> "$T/s4fr/docs/handoff/2026-11-30-s4q.md"
git -C "$T/s4fr" -c user.email=t@t -c user.name=t commit -qam "Handoff: the fix round"
git -C "$T/repo" fetch -q "$T/s4fr" HEAD
git -C "$T/repo" update-ref "refs/heads/$S4B" "$(git -C "$T/s4fr" rev-parse HEAD)"
git --git-dir="$T/repo/.git" send-pack --force "$T/origin.git" "$S4B:refs/heads/$S4B" >/dev/null 2>&1
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --priority high --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1); QL=$(qenv "$QP" DISPATCH_LOG); : > "$QL"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4REPLY="Built." S4AFTER="sh $T/s4prep.sh"; qfire "$QP") > /dev/null 2>&1
has "$QL" "== fix round: the brief's last section is a \`## Fix round\`" "S4 handover-switch-off (prepared fix round): the run is a fix round"
check "$(s4get repo--s4q state kind park.cls park.code)" "parked - landing no-handover" \
  "  prepared on a disarmed queue host, it parks no-handover, never launch-declined"
[ -d "$S4WT" ] && rm -f "$(git -C "$S4WT" rev-parse --absolute-git-dir 2>/dev/null)/claude/landing-ready.json"
rm -f $(qplists "$HA")
# ...and a proved one goes to the queue (finish-evidence-redo S6), even as an entry this host alone may take (a typed pin,
# a local store): its claim passes the switch by the preparation's own brief commit. Where this host claims no finish it
# parks: queued, it would wait with no word
S5FEAT="$(cfg_own wharf-runs/features)"; [ ! -e "$S5FEAT" ] || mv "$S5FEAT" "$T/s5feat"
printf '{"repos": {}, "scopes": {"loconly": {"repos": ["%s"], "confidential": true}}}\n' "$(cd "$T/repo" && pwd -P)" > "$T/s5loc.json"
for S5ON in typed local nofinish; do   # no other host may take any
  S5GRANT=finish-queue; [ "$S5ON" != nofinish ] || S5GRANT=-finish-queue
  echo "laptop:$S5GRANT" > "$S5FEAT"
  s4reset
  git -C "$T/repo" update-ref "refs/heads/$S4B" "$(git -C "$T/s4fr" rev-parse HEAD)"
  git --git-dir="$T/repo/.git" send-pack --force "$T/origin.git" "$S4B:refs/heads/$S4B" >/dev/null 2>&1
  (S5PIN=(--pin laptop --why "a live system"); [ "$S5ON" != local ] || { S5PIN=(); export CLAUDE_REPOS_JSON="$T/s5loc.json"; }
    python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --priority high --arg=--headless --claim ${S5PIN[@]+"${S5PIN[@]}"} "${QC[@]}" > /dev/null
    export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
      AUTOFINISH_HOST=laptop AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4REPLY="Built." S4AFTER="python3 $T/s5prep.py $B"; qfire "$(qplists "$HA" | head -1)") > "$T/out" 2>&1
  S5Q="$HA/Library/Caches/run-seed/queue-local/loconly/repo--s4q.json"
  s5q() { [ "$S5ON" = local ] || { S5Q="$T/s5q.json"; "${QGIT[@]}" show refs/regatta/queue:queue/repo--s4q.json > "$S5Q" 2>/dev/null; }; }
  s5q
  S5EV=$(git --git-dir="$T/origin.git" rev-parse "refs/build-intent/$S4B" 2>/dev/null)
  if [ "$S5ON" = nofinish ]; then
    check "$(python3 -c 'import json, sys; p = json.load(open(sys.argv[1])).get("park") or {}; print(p.get("cls"), p.get("code"), p.get("reason") or p.get("why"))' "$S5Q" 2>&1)" \
      "landing no-handover no hand-over: the build was prepared on this host and its landing switch is off (its queue entry is this host's alone, and this host claims no finish)" \
      "S6 (a proved fix round, pinned to a host that claims no finish): it parks no-handover, and says why"
  else
    check "$(python3 -c 'import json, sys; e = json.load(open(sys.argv[1])); f = e.get("finish") or {}; print(e["state"] in ("queued", "claimed"), e["kind"], f.get("evidence"), len(f.get("fix_round") or ""), e.get("park"))' "$S5Q" 2>&1)" \
      "True finish $S5EV 40 None" "S6 (a proved fix round, $S5ON): its landing is queued, its evidence and its brief's blob named"
    (export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a AUTOFINISH_STATE_DIR="$T/s4afstate"; [ "$S5ON" != local ] || export CLAUDE_REPOS_JSON="$T/s5loc.json"
      python3 "$QB" claim "${QC[@]}") > "$T/out" 2>&1
    s5q; check "$(python3 -c 'import json, sys; e = json.load(open(sys.argv[1])); print(e["state"], e.get("claimed_by"))' "$S5Q" 2>&1)" \
      "claimed laptop" "  which this host claims, its switch off"
  fi
  git --git-dir="$T/origin.git" update-ref -d "refs/build-intent/$S4B" 2>/dev/null
  [ -d "$S4WT" ] && rm -f "$(git -C "$S4WT" rev-parse --absolute-git-dir 2>/dev/null)/claude/landing-ready.json"
  rm -f "$S5Q" $(qplists "$HA")
done
rm -rf "$HA/Library/Caches/run-seed/queue-local/loconly" "$T/s5loc.json"
rm -f "$S5FEAT"; [ ! -e "$T/s5feat" ] || mv "$T/s5feat" "$S5FEAT"
# ...and one with an untidy tree meets the tree check first, as on main: its record never says it only waits for /finish
# (a stopped loop never gets here on a queue host: queue_ended's classifier asks the review gate before)
s4reset
git -C "$T/repo" update-ref "refs/heads/$S4B" "$(git -C "$T/s4fr" rev-parse HEAD)"
git --git-dir="$T/repo/.git" send-pack --force "$T/origin.git" "$S4B:refs/heads/$S4B" >/dev/null 2>&1
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --priority high --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1); QL=$(qenv "$QP" DISPATCH_LOG); : > "$QL"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4DIRTY=1 S4COMMIT=1 S4PUSH=1 S4REPLY="Built." S4AFTER="sh $T/s4prep.sh"; qfire "$QP") > /dev/null 2>&1
S4FRNOTE=$(python3 -c 'import glob, json, os, sys
fs = sorted(glob.glob(sys.argv[1]), key=os.path.getmtime)
print((json.load(open(fs[-1])) if fs else {}).get("launch"))' "$RUNS/*-repo.s4q.*.json" 2>/dev/null)
case "$S4FRNOTE" in *"build review prepared it"*) ;; *"uncommitted changes"*) S4FRNOTE=dirty;; esac
check "$S4FRNOTE" "dirty" "S4 handover-switch-off (prepared fix round, an untidy tree): its record names the uncommitted changes"
[ -d "$S4WT" ] && rm -f "$(git -C "$S4WT" rev-parse --absolute-git-dir 2>/dev/null)/claude/landing-ready.json"
rm -f "$T/s4prep.sh" $(qplists "$HA")
# check-inline-isolated: a claimed build whose fetched tip holds a brief that is not valid UTF-8 ends at this host, the
# job's fault, never handed back as the host's for the next to try (only a new commit fixes it)
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --priority high --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
git clone -q --branch "$S4B" "$T/origin.git" "$T/s4lat" 2>/dev/null
printf 'Build the caf\351 task.\n' > "$T/s4lat/docs/handoff/2026-11-30-s4q.md"
git -C "$T/s4lat" -c user.email=t@t -c user.name=t commit -qam "Handoff: a Latin-1 brief"
git --git-dir="$T/s4lat/.git" send-pack "$T/origin.git" "HEAD:refs/heads/$S4B" >/dev/null 2>&1
mkdir -p "$T/peer/bin"; printf '#!/bin/sh\n[ "$1" = stored ] && echo 0\nexit 0\n' > "$T/peer/bin/ask"; chmod +x "$T/peer/bin/ask"   # a store that answers: none waits
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude"; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state park.cls park.code) $([ -e "$T/s4.calls" ] && echo started || echo never)" "parked job refused-for-good never" \
  "a claimed build whose fetched brief is not valid UTF-8 ends at the first host, no Claude started"
rm -f "$T/peer/bin/ask"
rm -rf "$T/s4lat"; rm -f $(qplists "$HA")

# a claimed build with a typed pin to the disarmed build host keeps its no-hand-over park: ledger_to_finish would keep
# that pin on the finish, which no host could claim
s4reset
rm -f "$T/s4afstate/landings"
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --pin laptop --why "physical: a device here" --arg=--headless --claim "${QC[@]}" > /dev/null
check "$(s4get repo--s4q host pin_kind)" "laptop typed" "S4 handover-switch-off (typed pin): the build is hard-pinned to the build host"
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4REPLY="Built."; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state kind park.cls park.code)" "parked - landing no-handover" \
  "  a typed-pinned build on a disarmed host parks no-handover, never a finish pinned where no host claims it"
rm -f $(qplists "$HA")

# unproved-reason (2026-12-15): a pushed, clean build whose last reply the judge refused only for an owner's D-item is
# built work waiting on an answer (dispatch-queue's asked_built), never an unproved park with no wake
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4REPLY="Built." S4ASK=1 S4COMMIT=1 S4PUSH=1; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state park.code park.wake history.-1.outcome)" "parked ask answer built" \
  "S4 owner's question: a pushed build that asks the owner parks built, woken by the answer"
S4AWHY=$(s4get repo--s4q park.why)
case "$S4AWHY" in "open for the owner: docs/s4-asked.md D1"*) S4AWHY=asks;; esac
check "$S4AWHY" "asks" "  its park names the owner's D-item"
# the landing review: the run record's note is the owner's question too, never the no-hand-over "/finish" note
check "$(python3 -c 'import glob, json, os, sys
fs = sorted(glob.glob(sys.argv[1]), key=os.path.getmtime)
n = (json.load(open(fs[-1])).get("launch") or "") if fs else ""
print("asks" if n.startswith("no launch — open for the owner: docs/s4-asked.md D1") else n)' "$RUNS/*-repo.s4q.*.json" 2>/dev/null)" \
  "asks" "  its run record's note names the owner's D-item too, so helm cards one next move"

# the landing review: the judge's first refusal is the owner's question, but the brief's step is still open: judged
# again without the question, the build is unfinished, so it parks unproved, the question named first (park-wakes-redo S2)
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4REPLY="Built." S4ASK=1 S4OPEN=1 S4COMMIT=1 S4PUSH=1; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state park.code history.-1.outcome)" "parked unproved failed" \
  "S4 owner's question beside an open brief step: unfinished work parks unproved, never built"
S4AWHY=$(s4get repo--s4q park.why)
case "$S4AWHY" in "its build completion could not be proved: open for the owner: docs/s4-asked.md D1"*"; and its brief names open steps: "*) S4AWHY=both;; esac
check "$S4AWHY" "both" "  its park names the owner's D-item first, inside its 200 characters, then the open step"

# queue-root-cause S3: _head_origin_tip proves clean pushed tip apart from handover.judge; a clean pushed build ending
# on the done-with-note closing line (no open steps or D-items) settles built, never unproved
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--yolo --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 \
  S4REPLY=$'Built.\nSAM, THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT.'; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state park.code park.wake history.-1.outcome)" "parked launch-declined landed built" \
  "S3 proof-apart: a clean pushed build with a done note settles built (landed wake), never unproved"
# a default-mode run with no hand-over names the note too, never the no-hand-over placeholder
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 \
  S4REPLY=$'Built.\nSAM, THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT.'; qfire "$QP") > /dev/null 2>&1
S4DWHY=$(s4get repo--s4q park.why)
case "$S4DWHY" in *"leaves a note for the owner"*) S4DWHY=note;; esac
check "$(s4get repo--s4q park.code history.-1.outcome) $S4DWHY" "launch-declined built note" \
  "S3 proof-apart: a default-mode build with a done note settles built and its park names the note"
# the same done note beside an open brief step still parks unproved naming the open step
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4OPEN=1 S4COMMIT=1 S4PUSH=1 \
  S4REPLY=$'Built.\nSAM, THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT.'; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state park.code history.-1.outcome)" "parked unproved failed" \
  "S3 proof-apart: a done note beside an open brief step still parks unproved"
# the same done note beside BOTH an open D-item and an open brief step parks unproved, never ask
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4ASK=1 S4OPEN=1 S4COMMIT=1 S4PUSH=1 \
  S4REPLY=$'Built.\nSAM, THIS SESSION IS DONE — BUT READ THE NOTE ABOVE BEFORE YOU CLOSE IT.'; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state park.code history.-1.outcome)" "parked unproved failed" \
  "S3 proof-apart: a done note beside both an open D-item and an open brief step parks unproved, never ask"
S4NWHY=$(s4get repo--s4q park.why)
case "$S4NWHY" in "its build completion could not be proved: open for the owner: docs/s4-asked.md D1"*"; and its brief names open steps: "*) S4NWHY=both;; esac
check "$S4NWHY" "both" "  and names the owner's D-item first, then the open step"
# moved-elsewhere and Do-this-now replies never settle as built notes
s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--yolo --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1)
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 \
  S4REPLY=$'SAM, THIS SESSION MOVED TO laptop — CLOSE THIS TAB. THE WORK CONTINUES THERE.'; qfire "$QP") > /dev/null 2>&1
check "$(s4get repo--s4q state park.code history.-1.outcome)" "parked unproved failed" \
  "S3 proof-apart: a moved-elsewhere reply stays unproved, never built"

s4reset
python3 "$QB" enqueue --repo "$T/repo" --branch "$S4B" --arg=--yolo --arg=--headless --claim "${QC[@]}" > /dev/null
QP=$(qplists "$HA" | head -1); QL=$(qenv "$QP" DISPATCH_LOG); : > "$QL"
S4NXT="env -u DISPATCH_QUEUE_JOB -u DISPATCH_QUEUE_SPAWN -u DISPATCH_LABEL python3 '$QB' enqueue --repo '$T/repo' --branch '$S4B' --by \"\$S4SID\" --arg=--note '--arg=next step' --cap 3 --launchctl '$T/launchctl' --prefix org.example.claude --jobbin '$B/dispatch' >/dev/null"
(export DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_CLAUDE="$T/s4claude" DISPATCH_AUTOFINISH_RUN="$B/autofinish-run" \
  AUTOFINISH_STATE_DIR="$T/s4afstate" S4COMMIT=1 S4PUSH=1 S4AFTER="$S4NXT" \
  S4REPLY="Built.
SAM, THIS SESSION IS WAITING FOR SOMETHING — queued $S4B (normal); the next step waits for a run to end; the skipper finishes it"; qfire "$QP") > /dev/null 2>&1
S4NX_CUR=$(s4get repo--s4q state kind step next history.-1.outcome)
S4NX_ST="${S4NX_CUR%% *}"
case "$S4NX_ST" in queued|claimed) S4NX_ST=ok;; esac
check "$S4NX_ST ${S4NX_CUR#* }" "ok - 2 - built" "S4 next recorded: holder --next beats FINISH cleanly in same settle write"
has "$QL" "settled: next-taken" "  queue log says settled: next-taken"
has "$QL" "no launch — a next step took the branch" "  yolo launch declines when next step took the branch"

# 8. --start --queued (landq) settle classes
s4reset
git -C "$T/repo" worktree add -q "$S4WT" "$S4B"
S4F='{"by": "yolo", "rule": "M", "from": "laptop", "origin_has_tip": true, "hold": false, "merge": false}'
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$S4B" --tip "$S4HEAD" --finish "$S4F" --claim "${QC[@]}" > /dev/null
FJOB=$(s4get repo--s4q job); FJOBID=$(s4get repo--s4q job_id); FLEASE=$(s4get repo--s4q lease_n)
rm -f $(qplists "$HA")
DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a HEADROOM_SAMPLE="3 15 200" DISPATCH_LOG="$HA/s4-land-host.log" \
  DISPATCH_QUEUE_JOB="fleet:repo--s4q $FJOBID" DISPATCH_QUEUE_LEASE="fleet:repo--s4q $FLEASE" \
  "$B/dispatch" --start "go" "$S4WT" "finish · s4q" --queued "fleet:repo--s4q" --job "$FJOB" > /dev/null 2>&1 || :
check "$(s4get repo--s4q state history.-1.cls history.-1.code not_before)" "queued wait headroom -" "S4 --start --queued: headroom settles wait, this host's refusal with no fleet backoff (fix round, item 8)"

s4reset
git -C "$T/repo" worktree add -q "$S4WT" "$S4B"
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$S4B" --tip "$S4HEAD" --finish "$S4F" --claim "${QC[@]}" > /dev/null
FJOB=$(s4get repo--s4q job); FJOBID=$(s4get repo--s4q job_id); FLEASE=$(s4get repo--s4q lease_n)
rm -f $(qplists "$HA")
DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=loggedout DISPATCH_LOG="$HA/s4-land-arm.log" \
  DISPATCH_QUEUE_JOB="fleet:repo--s4q $FJOBID" DISPATCH_QUEUE_LEASE="fleet:repo--s4q $FLEASE" \
  "$B/dispatch" --start "go" "$S4WT" "finish · s4q" --account auto --queued "fleet:repo--s4q" --job "$FJOB" > /dev/null 2>&1 || :
check "$(s4get repo--s4q state history.-1.cls history.-1.code not_before)" "queued arm no-login -" "S4 --start --queued: no-login settles as class arm, no fleet backoff"

s4reset
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$S4B" --tip "$S4HEAD" --finish "$S4F" --claim "${QC[@]}" > /dev/null
FJOB=$(s4get repo--s4q job); FJOBID=$(s4get repo--s4q job_id); FLEASE=$(s4get repo--s4q lease_n)
rm -f $(qplists "$HA")
DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=acct-a DISPATCH_LOG="$HA/s4-land-wt.log" \
  DISPATCH_QUEUE_JOB="fleet:repo--s4q $FJOBID" DISPATCH_QUEUE_LEASE="fleet:repo--s4q $FLEASE" \
  "$B/dispatch" --start "go" "$T/no-such-s4-wt" "finish · s4q" --queued "fleet:repo--s4q" --job "$FJOB" > /dev/null 2>&1 || :
check "$(s4get repo--s4q state history.-1.cls history.-1.code)" "queued host worktree" "S4 --start --queued: missing worktree settles as class host"

# the narrow round's finding: a queued finish's login refusal sends its whole text, as --refused-at reads every row's
# cooldown; the log's FAILED line cut at 200 characters dropped the last row, here the earliest (tomorrow 11:00)
s4reset
git -C "$T/repo" worktree add -q "$S4WT" "$S4B"
python3 "$QB" enqueue --kind finish --repo "$T/repo" --branch "$S4B" --tip "$S4HEAD" --finish "$S4F" --claim "${QC[@]}" > /dev/null
FJOB=$(s4get repo--s4q job); FJOBID=$(s4get repo--s4q job_id); FLEASE=$(s4get repo--s4q lease_n)
rm -f $(qplists "$HA")
S4COOL=$(python3 -c 'import datetime, json
d = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).strftime("%a")
rows = [["acct-%s" % x, "cooling down until %s 12:00 (a window locked, past its own ceiling for the week)" % d(n)] for x, n in (("c", 4), ("d", 3), ("e", 2))]
rows.append(["acct-f", "cooling down until %s 11:00 (a window locked, past its own ceiling for the week)" % d(1)])
print(json.dumps({"account": None, "skipped": rows}))')
DISPATCH_ACCOUNT="$T/acct" STUB_ACCT=cool STUB_COOL="$S4COOL" DISPATCH_LOG="$HA/s4-land-cool.log" \
  DISPATCH_QUEUE_JOB="fleet:repo--s4q $FJOBID" DISPATCH_QUEUE_LEASE="fleet:repo--s4q $FLEASE" \
  "$B/dispatch" --start "go" "$S4WT" "finish · s4q" --account auto --queued "fleet:repo--s4q" --job "$FJOB" > /dev/null 2>&1 || :
S4CU=$(s4get repo--s4q refused_until.laptop)
check "$(s4get repo--s4q state) $(python3 -c 'import sys, time; u = sys.argv[1]; print("soon" if u.isdigit() and int(u) <= time.time() + 35 * 3600 + 120 else "late:" + u)' "$S4CU")" \
  "queued soon" "S4 --start --queued: a login refusal past 200 characters keeps its earliest cooldown (the narrow round's finding)"

s4reset
rm_own "$HOME/.claude/skills/finish" "$HA/.claude/skills/finish"
if [ -n "$_s4_lctl_set" ]; then export WHARF_RUNS_LAUNCHCTL="$_s4_lctl"; else unset WHARF_RUNS_LAUNCHCTL; fi
if [ -n "$_s4_wl_set" ]; then export HELLOWORLD_WORDLIST="$_s4_wl"; else unset HELLOWORLD_WORDLIST; fi
if [ -n "$_s4_afdir_set" ]; then export AUTOFINISH_STATE_DIR="$_s4_afdir"; else unset AUTOFINISH_STATE_DIR; fi
"${QGIT[@]}" update-ref -d refs/regatta/hosts 2>/dev/null || :
fi
# ---- raise-skips-spawn-gate (2026-12-13; the owner: "confidential judge shouldn't judge priority changes"): a plain
# --priority raise of a queued entry moves its rank alone, so no spawn gate judges it; with no --repo it takes the repo
# the queue's entry names; and the owner's force word typed mid-turn is heard later in that turn (the transcript)
if part_on 4; then
echo "raise-skips-spawn-gate: a plain raise of a queued entry, its repo read back, a mid-turn force"
qreset
RZR="$PJ/rzq"; git init -q -b main "$RZR"
(cd "$RZR" && git config user.email t@t && git config user.name t && echo x > f && git add f && git commit -qm init)
printf '{"repos": {"rzq": {}}, "scopes": {"qz-rz": {"repos": ["rzq"], "confidential": true}}}\n' > "$T/rz-reg.json"
RZB=claude/laptop/2026-12-13-rz-step   # committed nowhere: no seed commit any gate could judge
RZO=claude/laptop/2026-12-13-rz-open
cat > "$T/rz-entry.py" <<'PY'
import json, sys
d = json.load(sys.stdin)
for e in d.get("entries") or []:
    if e.get("branch") == sys.argv[1]:
        print(json.dumps({k: v for k, v in sorted(e.items()) if k not in ("rank", "age", "waited", "eta")}, sort_keys=True))
PY
rzq() { (cd "$RZR" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" list --json "${QC[@]}") | python3 "$T/rz-entry.py" "$1"; }
rzf() { rzq "$1" | python3 -c 'import json, sys
d = json.loads(sys.stdin.read() or "{}")
print(" ".join(str(d.get(k)) for k in sys.argv[1:]))' "${@:2}"; }
# the scope's own step, queued from inside it, and an open repo's, queued from outside
(cd "$RZR" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$RZR" --branch "$RZB" --cwd "$RZR" --arg=--note "--arg=its own note" "${QC[@]}") > /dev/null
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$T/repo" --branch "$RZO" --cwd "$T/repo" "${QC[@]}") > /dev/null
check "$(rzf "$RZB" state priority) / $(rzf "$RZO" state priority)" "queued normal / queued normal" "two queued builds, neither with a seed commit"
before=$(rzq "$RZB")
# (a) from inside the scope, the scope's own queued step raised: no seed commit, only its rank moves
(cd "$RZR" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" "$RZB" --repo "$RZR" --priority high) > "$T/out" 2>&1
check "$?" "0" "(a) a plain --priority high on the scope's queued step, from inside the scope: 0"
has "$T/out" "to high (was normal): a queued build" "  raised in place"
has "$T/out" "raised in place, its brief and note untouched" "  saying so"
hasnt "$T/out" "no seed commit" "  no spawn gate judged it"
after=$(rzq "$RZB")
check "$(python3 -c 'import json, sys
a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2])
print(" ".join(sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))))' "$before" "$after")" "args priority" \
  "  only its priority moved (the args carry it): id, place, note and the rest as they were"
check "$(rzf "$RZB" priority)" "high" "  at high"
has "$(rzq "$RZB" > "$T/rz.json"; echo "$T/rz.json")" '"its own note"' "  its note kept"
# (a) an open repo's queued step raised from inside a confidential scope: no seed commit, never the gate's refusal
(cd "$RZR" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" "$RZO" --repo "$T/repo" --priority high) > "$T/out" 2>&1
check "$?:$(rzf "$RZO" priority)" "0:high" "(a) an open repo's queued step raised from inside the scope: 0, high (the gate judges no raise)"
hasnt "$T/out" "no review that vouches" "  never the spawn gate's refusal"
# not a plain raise: a --note rides beside it, so the put road and its gate stand as they were
(cd "$RZR" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" "$RZO" --repo "$T/repo" --priority force --note "more words") > "$T/out" 2>&1
check "$?" "2" "a raise with a --note from inside the scope: the put road, refused by its gate as before"
has "$T/out" "confidential" "  in the gate's words"
check "$(rzf "$RZO" priority)" "high" "  and nothing raised"
# nothing to raise (no entry of the branch): the put road's gate judges, as before
(cd "$RZR" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" claude/laptop/2026-12-13-rz-none --repo "$T/repo" --priority high) > "$T/out" 2>&1
check "$?" "2" "a raise of a branch nothing queues, from inside the scope: the put road's gate refuses it, as before"
has "$T/out" "no seed commit to judge here" "  in the gate's words"
# (b) no --repo: the repo the queue's entry names, never the default (the primary)
"${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
(cd "$RZR" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$RZR" --branch "$RZB" --cwd "$RZR" "${QC[@]}") > /dev/null
(cd "$RZR" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" "$RZB" --priority high) > "$T/out" 2>&1
check "$?:$(rzf "$RZB" priority repo)" "0:high rzq" "(b) a raise with no --repo: the entry's own repo raised"
has "$T/out" "its entry is rzq's" "  naming the repo it read back"
hasnt "$T/out" "no seed commit" "  never judged against the default repo"
check "$( (cd "$RZR" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" list --json "${QC[@]}") | python3 -c 'import json, sys
print(len([e for e in json.load(sys.stdin)["entries"] if e.get("branch") == sys.argv[1]]))' "$RZB")" "1" "  one entry of the branch, none put for the default repo"
# the same branch name queued in two repos: nothing raised, both named
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$T/repo" --branch "$RZB" --cwd "$T/repo" "${QC[@]}") > /dev/null
(cd "$RZR" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" "$RZB" --priority high) > "$T/out" 2>&1
check "$?" "2" "(b) one branch name queued in two repos, no --repo: refused"
has "$T/out" "in 2 repos" "  naming both"
# round 1's review: a fleet entry of another repo (a sibling's paired branch) is named, never raised by a no-repo raise
"${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$T/repo" --branch "$RZO" --cwd "$T/repo" "${QC[@]}") > /dev/null
(cd "$T/repo" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" "$RZO" --priority high --dry-run) > "$T/out" 2>&1
check "$(rzf "$RZO" priority)" "normal" "(b) a no-repo raise meeting another repo's fleet entry: not raised"
has "$T/out" "is no confidential scope's own" "  named, with the --repo that raises it"
hasnt "$T/out" "would raise" "  and the caller's own road goes on (round 2: a dry raise says would raise)"
# a flag a raise would drop (--harness claude sets no value of its own) takes the put road, never a raise in place
(cd "$RZR" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" "$RZO" --repo "$T/repo" --priority high --harness claude --dry-run) > "$T/out" 2>&1
check "$?" "2" "--harness claude beside --priority: the put road and its gate, never a raise in place"
has "$T/out" "no seed commit to judge here" "  the gate judged it (from inside the scope, an open repo, no seed)"
hasnt "$T/out" "would raise" "  no raise tried"
check "$(rzf "$RZO" priority)" "normal" "  and the entry not raised"
# the landing review: a brief whose After: or needs: line names what the queued entry lacks (edited since the put) is
# no plain raise: exit 3, and dispatch's put road re-puts the entry with them
"${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
RZA=claude/laptop/2026-12-13-rz-aft
git -C "$T/repo" branch -q -f "$RZA" main
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$T/repo" --branch "$RZA" --cwd "$T/repo" "${QC[@]}") > /dev/null
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" raise --repo "$T/repo" --branch "$RZA" --priority high --builds --after claude/laptop/2026-12-13-rz-pre "${QC[@]}") > "$T/out" 2>&1
check "$?:$(rzf "$RZA" priority)" "3:normal" "a raise whose brief names a predecessor the entry lacks: 3, not raised"
has "$T/out" "lacks what its brief names now (claude/laptop/2026-12-13-rz-pre)" "  naming it"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" raise --repo "$T/repo" --branch "$RZA" --priority high --builds --needs gpu "${QC[@]}") > "$T/out" 2>&1
check "$?:$(rzf "$RZA" priority)" "3:normal" "  a need the entry lacks: 3, not raised"
has "$T/out" "needs gpu" "    naming it"
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" raise --repo "$T/repo" --branch "$RZA" --priority high --builds --after "$RZA" "${QC[@]}") > "$T/out" 2>&1
check "$?:$(rzf "$RZA" priority)" "0:high" "  the branch itself named, as a brief may: no lack, raised"
# dispatch reads the brief's After: line and hands it to the raise
"${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
(cd "$T/repo" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$T/repo" --branch "$RZA" --cwd "$T/repo" "${QC[@]}") > /dev/null
git -C "$T/repo" checkout -q "$RZA"; mkdir -p "$T/repo/docs/handoff"
printf '# rz-aft\nAfter: claude/laptop/2026-12-13-rz-pre\n' > "$T/repo/docs/handoff/2026-12-13-rz-aft.md"
git -C "$T/repo" add docs/handoff/2026-12-13-rz-aft.md; git -C "$T/repo" commit -qm "seed rz-aft"; git -C "$T/repo" checkout -q main
(cd "$T/repo" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" "$RZA" --repo "$T/repo" --priority high --dry-run) > "$T/out" 2>&1
has "$T/out" "lacks what its brief names now" "dispatch's plain raise of a step whose brief gained an After: line: no raise in place"
hasnt "$T/out" "would raise" "  never raised past it"
check "$(rzf "$RZA" priority)" "normal" "  the entry not raised"
# the landing review: no --repo, and the default repo holds the branch: its own step, whose put goes on, never a
# same-named confidential entry raised in its place. The default is the suite's own checkout, never written: a claude/*
# ref it already holds is borrowed, and a clone with none (a CI checkout) says so
RZP="$(cd "$(git -C "$B" rev-parse --path-format=absolute --git-common-dir)/.." && pwd -P)"
RZH=$(git -C "$RZP" for-each-ref --count=1 --format='%(refname)' 'refs/heads/claude/' 'refs/remotes/origin/claude/' | sed -E 's#^refs/(heads|remotes/origin)/##')
if [ -n "$RZH" ]; then
  "${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
  (cd "$RZR" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$RZR" --branch "$RZH" --cwd "$RZR" "${QC[@]}") > /dev/null
  (cd "$T/repo" && env -u DISPATCH_LABEL CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" "$RZH" --priority high --dry-run) > "$T/out" 2>&1
  hasnt "$T/out" "its entry is rzq's" "a no-repo raise where the default repo holds the branch: no read-back of the scope's entry"
  check "$(rzf "$RZH" priority)" "normal" "  the scope's entry not raised"
else
  echo "  note the default checkout holds no claude/* ref: its no-read-back case runs on a Mac's clone"
fi
# (c) the owner's force word typed mid-turn (a queued_command in the transcript), heard by a dispatch later in that
# turn though the hook's mark is older than MARK_AGE; spent once used; a turn that ended since hears nothing
"${QGIT[@]}" update-ref -d refs/regatta/queue 2>/dev/null
for t in c1 c2 c3 c4 c5 c6 c7 c8 c9; do
  (cd "$RZR" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$RZR" --branch "$RZB-$t" --cwd "$RZR" "${QC[@]}") > /dev/null
done
# the transcript is found from the caller's own session record (an ancestor's, here this shell's), never from a variable
RZC="$T/rz-login"; RZT="$HA/.claude/projects/-rz"; RZS="$HA/.claude/sessions"; mkdir -p "$RZT" "$RZS" "$RZC/projects/-x"
echo "{\"pid\":$$,\"sessionId\":\"rz-sess\"}" > "$RZS/$$.json"
cat > "$T/rz-turn.py" <<'PY'
import json, sys, time
ago, stop = int(sys.argv[2]), sys.argv[3]
said = sys.argv[4] if len(sys.argv) > 4 else "queue them as high, and the next step as force"
def ts(s):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - s))
rows = [{"type": "user", "origin": {"kind": "human"}, "timestamp": ts(ago + 60), "message": {"content": "build the ship's steps"}},
        {"type": "assistant", "timestamp": ts(ago + 30), "message": {"content": [{"type": "text", "text": "on it"}]}},
        {"type": "attachment", "timestamp": ts(ago), "attachment": {"type": "queued_command", "commandMode": "prompt",
         "origin": {"kind": "human"}, "prompt": [{"type": "text", "text": said}]}},
        {"type": "assistant", "timestamp": ts(ago - 10), "message": {"content": [{"type": "text", "text": "queuing"}]}}]
if stop in ("ended", "blocked"):
    rows.append({"type": "system", "subtype": "stop_hook_summary", "timestamp": ts(ago - 20),
                 "hookErrors": ["fix the closing line"] if stop == "blocked" else []})
elif stop == "synthetic":   # an API error's reply: no Stop runs after it
    rows.append({"type": "assistant", "timestamp": ts(ago - 20), "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "API Error"}]}})
elif stop == "interrupt":
    rows.append({"type": "user", "timestamp": ts(ago - 20), "message": {"content": [{"type": "text", "text": "[Request interrupted by user]"}]}})
elif stop == "notif":       # a later turn a task notification started
    rows.append({"type": "user", "timestamp": ts(ago - 20), "origin": {"kind": "task-notification"}, "message": {"content": "<task-notification>done</task-notification>"}})
elif stop == "peer":        # a turn a peer's message started: written meta, origin peer
    rows.append({"type": "user", "isMeta": True, "timestamp": ts(ago - 20), "origin": {"kind": "peer"}, "message": {"content": "a peer says"}})
elif stop == "hail":        # a hail delivered as a turn's prompt: origin human, a frame
    rows.append({"type": "user", "timestamp": ts(ago - 20), "origin": {"kind": "human"}, "message": {"content": "HAIL report from s2 \u2014 docs/x.md"}})
elif stop == "quoted":      # a tool's answer quoting the interrupt marker (a grep of this code): no interrupt
    rows.append({"type": "user", "timestamp": ts(ago - 20), "message": {"content": [{"type": "tool_result",
                 "content": "INTERRUPTED = \"[Request interrupted by user\""}]}})
elif stop == "veto":        # a newer mid-turn owner message that refuses, holding a raw U+2028
    rows.append({"type": "attachment", "timestamp": ts(ago - 20), "attachment": {"type": "queued_command", "commandMode": "prompt",
                 "origin": {"kind": "human"}, "prompt": [{"type": "text", "text": "no wait, don't use force\u2028at all"}]}})
rows.append({"type": "user", "timestamp": ts(5), "message": {"content": [{"type": "tool_result", "content": "ok"}]}})
with open(sys.argv[1], "w", encoding="utf-8") as f:   # unescaped, as Claude Code writes U+2028
    f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
PY
RZFM="$HA/Library/Caches/run-seed/force"; mkdir -p "$RZFM"; rm -f "$RZFM"/rz-sess*
rzforce() { (cd "$RZR" && env -u DISPATCH_LABEL CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=rz-sess CLAUDE_CONFIG_DIR="$RZC" CLAUDE_REPOS_JSON="$T/rz-reg.json" DISPATCH_MAX_RUNS=0 "$B/dispatch" "$RZB-$1" --repo "$RZR" --priority force) > "$T/out" 2>&1; }
# the hook's own rule reads the brief's words as an ask: a mark, from that message alone
printf '{"session_id": "rz-sess", "prompt": "queue them as high, and the next step as force", "cwd": "/"}' | python3 "$B/../hooks/force_mark.py"
check "$([ -f "$RZFM/rz-sess" ] && echo marked || echo none)" "marked" "(c) the owner's mid-turn words mark the session (the hook's rule)"
touch -t "$(dateat $(( $(date +%s) - 45 * 60 )) +%Y%m%d%H%M.%S)" "$RZFM/rz-sess"   # older than MARK_AGE: a long turn
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 2700 none
rzforce c1; check "$?:$(rzf "$RZB-c1" priority)" "0:force" "(c) force 45 minutes into the turn the owner asked in: raised to force"
check "$([ -f "$RZFM/rz-sess" ] && echo kept || echo spent)/$([ -f "$RZFM/rz-sess.spent" ] && echo stamped || echo none)" "spent/stamped" "  the mark spent, and the spent stamp written"
rzforce c2; check "$?:$(rzf "$RZB-c2" priority)" "2:normal" "  one phrase, one run: a second force in that turn refused"
has "$T/out" "this session has none" "  in force's words"
rm -f "$RZFM"/rz-sess*
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 2700 ended
rzforce c3; check "$?:$(rzf "$RZB-c3" priority)" "2:normal" "  a turn that ended since the owner's words (a Stop let through): refused"
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 2700 blocked
rzforce c3; check "$?:$(rzf "$RZB-c3" priority)" "0:force" "  a Stop its hook sent back is the same turn: raised"
rm -f "$RZFM"/rz-sess*
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" $(( 7 * 3600 )) none
rzforce c4; check "$?:$(rzf "$RZB-c4" priority)" "2:normal" "  words older than FORCE_TURN_MAX: refused"
# round 1's review: a turn that ended with no Stop summary (an API error, an interrupt) or a turn no owner typed (a
# notification's) ends the word's turn; a newer owner message that refuses, broken by a raw U+2028, still refuses
for end in synthetic interrupt notif veto peer hail; do
  rm -f "$RZFM"/rz-sess*
  python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 2700 "$end"
  rzforce c4; check "$?:$(rzf "$RZB-c4" priority)" "2:normal" "  after the owner's words, $end: refused"
done
# the landing review: a quoted marker in a tool's answer ends no turn; a transcript planted where CLAUDE_CONFIG_DIR
# points, with no session record naming it, is no owner's word
rm -f "$RZFM"/rz-sess*
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 2700 quoted
rzforce c4; check "$?:$(rzf "$RZB-c4" priority)" "0:force" "  a tool's answer quoting the interrupt marker ends no turn: raised"
# force-standing's landing review: a many word typed mid-turn is never spent within its turn; a "stop the force"
# typed mid-turn (no hook ran) ends the standing grant; a multi mark is spent in a turn a notification started
rm -f "$RZFM"/rz-sess*
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 2700 none "force them all"
rzforce c6; r1="$?:$(rzf "$RZB-c6" priority)"; rzforce c7; r2="$?:$(rzf "$RZB-c7" priority)"
check "$r1 $r2" "0:force 0:force" "  \"force them all\" typed mid-turn: each item forced, the word never spent in its turn"
rm -f "$RZFM"/rz-sess*
: > "$RZFM/rz-sess.standing"; touch -t "$(dateat $(( $(date +%s) - 50 * 60 )) +%Y%m%d%H%M.%S)" "$RZFM/rz-sess.standing"
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 2700 none "ok, stop the force"
rzforce c8; check "$?:$(rzf "$RZB-c8" priority):$([ -f "$RZFM/rz-sess.standing" ] && echo standing || echo gone)" "2:normal:gone" \
  "  a standing grant, then \"stop the force\" typed mid-turn: refused, the grant removed"
rm -f "$RZFM"/rz-sess*
printf '/\nmulti\n' > "$RZFM/rz-sess"
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 600 notif "force them all"
# round 3: a mid-turn owner message that asks no force leaves a fresh multi mark's turn open
for t in c10 c11; do
  (cd "$RZR" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$RZR" --branch "$RZB-$t" --cwd "$RZR" "${QC[@]}") > /dev/null
done
rm -f "$RZFM"/rz-sess*
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 600 none "also check CI on s3"
printf '/\nmulti\n' > "$RZFM/rz-sess"
touch -t "$(dateat $(( $(date +%s) - 700 )) +%Y%m%d%H%M.%S)" "$RZFM/rz-sess"   # the mark before the rows after it
rzforce c10; r1="$?:$(rzf "$RZB-c10" priority)"; rzforce c11; r2="$?:$(rzf "$RZB-c11" priority)"
check "$r1 $r2" "0:force 0:force" "  a fresh multi mark, then a mid-turn \"also check CI\": each item still forced"
for t in c12 c13; do
  (cd "$RZR" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$RZR" --branch "$RZB-$t" --cwd "$RZR" "${QC[@]}") > /dev/null
done
rm -f "$RZFM"/rz-sess*
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 600 none "actually, just force s4"
printf '/\nmulti\n' > "$RZFM/rz-sess"
touch -t "$(dateat $(( $(date +%s) - 700 )) +%Y%m%d%H%M.%S)" "$RZFM/rz-sess"
rzforce c12; r1="$?:$(rzf "$RZB-c12" priority)"; rzforce c13; r2="$?:$(rzf "$RZB-c13" priority)"
check "$r1 $r2" "0:force 0:force" "  a multi mark, then a mid-turn one-item \"just force s4\": the grant stays (round 4)"
# round 4: a stop typed mid-turn in a turn that has ended ends the standing grant, never a newer word's mark
(cd "$RZR" && CLAUDE_REPOS_JSON="$T/rz-reg.json" python3 "$QB" enqueue --repo "$RZR" --branch "$RZB-c14" --cwd "$RZR" "${QC[@]}") > /dev/null
rm -f "$RZFM"/rz-sess*
: > "$RZFM/rz-sess.standing"; touch -t "$(dateat $(( $(date +%s) - 3000 )) +%Y%m%d%H%M.%S)" "$RZFM/rz-sess.standing"
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 2500 ended "stop the force"
printf '/\n' > "$RZFM/rz-sess"
rzforce c14; check "$?:$(rzf "$RZB-c14" priority):$([ -f "$RZFM/rz-sess.standing" ] && echo standing || echo gone)" "0:force:gone" \
  "  an old mid-turn stop, then \"force s4\" typed between turns: the grant gone, the new one-run mark passes"
rm -f "$RZFM"/rz-sess*
printf '/\nmulti\n' > "$RZFM/rz-sess"
touch -t "$(dateat $(( $(date +%s) - 700 )) +%Y%m%d%H%M.%S)" "$RZFM/rz-sess"   # the mark before the rows after it
python3 "$T/rz-turn.py" "$RZT/rz-sess.jsonl" 600 notif "force them all"
rzforce c9; check "$?:$(rzf "$RZB-c9" priority):$([ -f "$RZFM/rz-sess" ] && echo kept || echo spent)" "0:force:spent" \
  "  a fresh multi mark in a turn a notification started: one run, as a plain mark, then spent"
rm -f "$RZFM"/rz-sess* "$RZT/rz-sess.jsonl" "$RZS/$$.json"
python3 "$T/rz-turn.py" "$RZC/projects/-x/rz-sess.jsonl" 2700 none
rzforce c5; check "$?:$(rzf "$RZB-c5" priority)" "2:normal" "  a transcript under CLAUDE_CONFIG_DIR with no session record naming it: refused"
rm -f "$RZFM"/rz-sess*
qreset
fi
if part_on 4; then
echo "arm-no-row: fresh and carried words, through the real need block and queue_args"
cat > "$T/arm-no-row.py" <<'PY'
import json, os, subprocess, sys
from pathlib import Path

b, t = map(Path, sys.argv[1:])
cfg = t / "no-row-cfg"
(cfg / "wharf-runs").mkdir(parents=True)
(cfg / "home").write_text(str(b.parents[2]) + "\n")
(cfg / "wharf-runs/features").write_text("laptop:fixture\nbuildbox-codex:codex\nbuildbox-antigravity:agy\n")
registry = t / "no-row-reg.json"
rk = str((t / "repo").resolve())   # the key fresh judges by (repo_word of the real path: /private/var on a Mac)
fleet = t / "no-row-fleet.git"
subprocess.run(["git", "init", "-q", "--bare", str(fleet)], check=True, timeout=20)
(cfg / "wharf-runs/queue-repo").write_text(str(fleet) + "\n")
for host, feature in (("laptop", "fixture"), ("buildbox-codex", "codex"), ("buildbox-antigravity", "agy")):
    row_file = t / "no-row-host.json"
    row_file.write_text(json.dumps({"host": host, "at": 0, "features": [feature], "load": {}, "mem": {},
                                    "limits": {}, "headroom": {}, "slots": {}, "runs": []}))
    subprocess.run([sys.executable, str(b / "dispatch-queue"), "hosts", "put", "--file", str(row_file), "--refresh"],
                   env=dict(os.environ, REGATTA_CONFIG=str(cfg), DISPATCH_HOST=host),
                   check=True, capture_output=True, timeout=30)
source = (b / "dispatch").read_text()
functions = ""
for name in ("builder_pin_row", "arm_repo_missing", "queue_args"):
    functions += name + "() {" + source.split(name + "() {", 1)[1].split("\n}\n", 1)[0] + "\n}\n"
start = 'if [ -z "$arm_word" ] && [ "$arm_none" = 0 ] && [ "$on_coin" = 1 ]'
block = start + source.split(start, 1)[1].split("# Drawn vendor arms", 1)[0]
setup = r'''
here=$BIN/..; Q=$BIN/dispatch-queue; repo=$REPO; branch=claude/laptop/2026-12-18-no-row
arm_word=$CARRIED; arm_step=kept:prior; arm_none=0; on_coin=1; rotates=worker
model_given=0; effort_given=0; model=; effort=; model_why=; start=0; probe=0; cancel=0; fired=${FIRED:-0}; fromq=; harness=${HARNESS:-}
hardpin=0; next=0; step_new=0; on=; qpin_peer=${QPIN:-}; self_host=laptop; origin_marker=; origin_held=; coin_force=; coin_roads=
needs=$NEEDS; harness_need=; account=; account_hard=0; account_why=; force=0; note=; headless=0; yolo=0; ifroom=0
mode_given=0; mode=; bg=; prio=normal; prio_given=0; afters=(); depth=0; SKIPPER_ENV=; parent=; csid=
queue_on() { return "${NO_QUEUE:-0}"; }
rm_job() { echo "rm_job $1" >&2; }; LC=true; DOM=gui/0
arm_keep_gpt() { return 0; }
python3() {
  if [ "$1" = "$here/bin/buildercoin.py" ]; then
    case "$2" in
      draw) printf '%s\n%s\n' "$WORD" new;;
      need) printf '%s\n' "$VENDOR";;
      *) return 98;;
    esac
  else command python3 "$@"; fi
}
'''
for vendor, word, row in (("agy", "neon-high:6:2099-01-01:0", "buildbox-antigravity"),
                           ("codex", "gpt-big:3:2099-01-01:0", "buildbox-codex")):
    for carried in (False, True):
        for state in ("absent", "carries", "unread"):
            registry.write_text("{" if state == "unread" else json.dumps({
                "repos": {rk: {"hosts": ["laptop"] + ([row] if state == "carries" else [])}},
                "scopes": {"shop": {"repos": [rk]}}}))
            env = dict(os.environ, REGATTA_CONFIG=str(cfg), CLAUDE_REPOS_JSON=str(registry), BIN=str(b),
                       REPO=str(t / "repo"), WORD=word, VENDOR=vendor, CARRIED=word if carried else "",
                       NEEDS=vendor + ",fixture" if carried else "fixture", DISPATCH_HOST="laptop", FIRED="0", NO_QUEUE="0")
            r = subprocess.run(["bash", "-c", functions + setup + block +
                                '\nqueue_args\nprintf "%s\\0" "${qa[@]}"'], env=env, capture_output=True)
            assert r.returncode == 0, r.stderr
            args = r.stdout.decode().rstrip("\0").split("\0")
            if state == "absent":
                assert not any("DISPATCH_ARM" in a or a == "--arg=" + vendor for a in args), args
                assert "--arg=fixture" in args and "--arg=--harness" not in args, args
                assert b"no builder row carries this repo" in r.stderr, r.stderr
            else:
                assert "DISPATCH_ARM=" + word in args and any(vendor in a for a in args), args
            print("  ok   %s %s word: %s, actual queue_args checked" % (vendor, "carried" if carried else "fresh", state))
    env.update(FIRED="1", NO_QUEUE="1", CARRIED=word, NEEDS="fixture")
    r = subprocess.run(["bash", "-c", functions + setup + block +
                        '\nqueue_args\nprintf "%s\\0" "${qa[@]}"'], env=env, capture_output=True)
    args = r.stdout.decode().rstrip("\0").split("\0")
    assert r.returncode == 0 and "DISPATCH_ARM=" + word in args, (r.stderr, args)
    assert "--arg=fixture" in args and not any(vendor in a for a in args if a.startswith("--arg=")), args
    print("  ok   fired %s one-shot without a queue keeps its pre-flight fallback, adding no vendor need" % vendor)
    registry.write_text(json.dumps({"repos": {rk: {"hosts": ["laptop"]}}, "scopes": {"shop": {"repos": [rk]}}}))
    other = "buildbox-codex" if vendor == "agy" else "buildbox-antigravity"
    env.update(FIRED="0", NO_QUEUE="0", CARRIED=word, NEEDS=vendor + ",fixture", QPIN=other)
    r = subprocess.run(["bash", "-c", functions + setup + block +
                        '\nqueue_args\nprintf "%s\\0" "${qa[@]}"'], env=env, capture_output=True)
    assert r.returncode == 2 and b"refused for good, its dispatch is pinned to " + other.encode() in r.stderr \
        and not r.stdout, (r.returncode, r.stderr, r.stdout)
    print("  ok   an arm for %s that no row carries, hard-pinned to a builder row, is refused for good, never put" % vendor)
    env.update(FIRED="1", DISPATCH_LABEL="org.example.claude.no-row")
    r = subprocess.run(["bash", "-c", functions + setup + block +
                        '\nqueue_args\nprintf "%s\\0" "${qa[@]}"'], env=env, capture_output=True)
    assert r.returncode == 2 and b"rm_job org.example.claude.no-row" in r.stderr and not r.stdout, \
        (r.returncode, r.stderr, r.stdout)
    print("  ok   a fired %s one-shot refused for good there removes its own job first" % vendor)
    env.pop("DISPATCH_LABEL")
    env.update(FIRED="0", QPIN="", HARNESS=vendor)
    r = subprocess.run(["bash", "-c", functions + setup + block +
                        '\nqueue_args\nprintf "%s\\0" "${qa[@]}"'], env=env, capture_output=True)
    args = r.stdout.decode().rstrip("\0").split("\0")
    assert r.returncode == 0 and "DISPATCH_ARM=" + word in args and any(vendor in a for a in args), (r.stderr, args)
    print("  ok   a --harness %s run keeps its word and need: the no-carrier road leaves it main's" % vendor)
    env.pop("QPIN"); env.pop("HARNESS")
PY
python3 "$T/arm-no-row.py" "$B" "$T" > "$T/arm-no-row.out" 2>&1
check "$?" "0" "arm-no-row: no vendor need without a carrying row; stale and unread rules keep their waits"
cat "$T/arm-no-row.out"
fi
[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; printf 'FAILED assertion: %s\n' "${failed[@]+"${failed[@]}"}"; exit 1; }

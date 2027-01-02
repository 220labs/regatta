#!/usr/bin/env bash
# Tests for bin/autofinish-run (autofinish E1) and the dispatch --start it starts through — a scratch
# HOME, a scratch repo with a bare origin, and stand-ins for claude, screen, GitHub's API and (for
# the crash cases) dispatch itself. No session, screen, window or GitHub call is real, bar one case's
# name lookups and one GET of api.github.com/zen (the waiter-fork-crash case: errors swallowed, so offline passes).
#   bash modules/wharf-runs/tests/test_autofinish_run.sh
# TEST_AUTOFINISH_START_ONLY=1 runs the startup and same-tip refusal cases alone.
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
# a dispatch session runs this suite inside its own run: its markers would change what is tested
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED RUN_SEED_DEPTH RUN_SEED_BRIEF RUN_SEED_LABEL RUN_SEED_LOG RUN_SEED_YEAR \
      DISPATCH_DEPTH DISPATCH_BRIEF DISPATCH_LABEL DISPATCH_LOG DISPATCH_YEAR \
      DISPATCH_MAX_DEPTH DISPATCH_MAX_RUNS DISPATCH_MAX_H DISPATCH_FINISH_MAX_H DISPATCH_CHECK_STOP_S DISPATCH_SCRATCH_ROOT \
      AUTOFINISH_DISPATCH AUTOFINISH_ACCOUNT \
      ACCOUNTS_FILE ACCOUNT_NOW ACCOUNT_CLAUDE CLAUDE_CODE_OAUTH_TOKEN
unset SKIPPER_GEN SKIPPER_SCOPE SKIPPER_ACCOUNT HELM_HOLD_EVERY HELM_HOLD_PARENT   # the lease's inputs (S4)
unset DISPATCH_SHIP DISPATCH_PLAN   # a ship's block running this suite: --by ship would read it as one (S6)
# …and by pattern, since a fixed list goes stale (AGENTS.md's attended-behaviour trap): every DISPATCH_*,
# RUN_SEED_*, SKIPPER_*, HELM_* and AUTOFINISH_* a run carries, its background switch, its session, and the
# registry a caller points at (the rotation's fence reads it)
for v in $(env | sed -nE 's/^((DISPATCH|RUN_SEED|SKIPPER|HELM|AUTOFINISH)_[A-Za-z0-9_]*)=.*/\1/p'); do unset "$v"; done
unset CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID CLAUDE_REPOS_JSON REGATTA_BUILD_AGENT CODEX_THREAD_ID CODEX_SESSION_ID AGY_SESSION_ID ANTIGRAVITY_CONVERSATION_ID GEMINI_SESSION_ID
# One day for every day-named log, the script's and the suite's alike (autofinish-run's AUTOFINISH_DAY):
# a case that crossed local midnight read the new day's empty file (a CI run at 00:00 PDT, 2026-10-26, the
# night-landings digest's finding 7). Set after the reset above, which unsets AUTOFINISH_*.
export AUTOFINISH_DAY="$(date +%Y-%m-%d)"
# dispatch speaks within seconds; a case that wants it silent shortens the wait itself (the verdict wait, AUTOFINISH_VERDICT_S)
export AUTOFINISH_VERDICT_S=20
B="$(cd "$(dirname "$0")/../bin" && pwd)"   # the module's bin/ (B7: the suites moved to tests/)
# the regatta core's hooks/ (common.py), found as the tools find it (lib/core_path.py); wharf's peers by its tool()
CORE="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; print(core_path.find_hooks() or "")' "$B/../lib")"
[ -n "$CORE" ] || { echo "FAIL: the regatta core is missing"; exit 1; }
# Resolved: a runner Mac's TMPDIR sits under a link (/var -> /private/var), and dispatch's trust read
# (rc-hosts' trusted) matches the repo's resolved path to .claude.json's keys as strings, so an unresolved $T read
# the origin gate's `land` repo as untrusted there alone (13 cases, main's nightly on 2026-11-08 and -09; AGENTS.md's
# runner-TMPDIR trap). A sandboxed session's /private/tmp and Linux have no link, so only the nightly showed it.
# Two steps, stopped on failure: `cd ""` succeeds, so a failed mktemp would make $T the current folder and the
# EXIT trap would delete it.
T=$(mktemp -d /tmp/wr-af.XXXXXX 2>/dev/null || mktemp -d) && [ -n "$T" ] && T=$(cd "$T" && pwd -P) || { echo "FAIL: no scratch dir"; exit 1; }
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
trap 'rm -rf "$T"' EXIT
fails=0
has()   { broke has "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1" 2>/dev/null; then echo "  ok   $3"; else echo "  FAIL $3: missing [$2]"; sed 's/^/         | /' "$1" 2>/dev/null | tail -20; fails=$((fails+1)); fi; }
hasnt() { broke hasnt "$@" && { fails=$((fails+1)); return; }; if grep -qF -- "$2" "$1" 2>/dev/null; then echo "  FAIL $3: found [$2]"; fails=$((fails+1)); else echo "  ok   $3"; fi; }
. "$(cd "$(dirname "$0")" && pwd)/config_fixture.sh"; fixture_config "$T/config"   # the suite's own config dir, never the login's (config_fixture.sh)
require_process_probe test_autofinish_run || exit $?
# a pinned blueprint is read by PyYAML, installed per user on these Macs: keep its site when HOME moves (--by ship, S6)
export PYTHONUSERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"
export HOME="$T/home"; mkdir -p "$HOME"
# build-review's log_path reads these before HOME: a caller's value would send a case's writes (lr-vbuild's
# vendor-builds.jsonl, written then unlinked) into its real log folder
unset BUILD_REVIEW_LOG REVIEW_GATE_LOG USAGE_DATA
export ACCOUNTS_FILE="$T/no-accounts.json"   # no registry unless a case names one: the default is the config dir's lighthouse/accounts.json, the real one (B9)
export CLAUDE_CONFIG_DIR="$HOME/.claude"   # kept for the session: it names the account

# the repo: main with a contract, a claude/* branch in its own worktree, both on a bare origin that
# answers to a GitHub URL (the runner reads owner/name from the configured URL)
git init -q --bare "$T/origin.git"
git init -q -b main "$T/repo"; R="$T/repo"
git -C "$R" config user.email t@t; git -C "$R" config user.name t
printf -- '- check: `true` — prose after the command, as a repo may have it\n' > "$R/AGENTS.md"
git -C "$R" add AGENTS.md; git -C "$R" commit -qm init
git -C "$R" remote add origin https://github.com/test/repo.git
git -C "$R" config url."$T/origin.git".insteadOf https://github.com/test/repo.git
BR=claude/laptop/2026-10-05-demo
W="$R/.claude/worktrees/demo"
git -C "$R" worktree add -q -b $BR "$W" main
echo work > "$W/f"; git -C "$W" add f; git -C "$W" commit -qm "the work" -m "Prompt: build the demo"
# published without a push verb in this file's text (the checkpoint hook reads command text)
git -C "$R" send-pack "$T/origin.git" "$BR:refs/heads/$BR" "main:refs/heads/main" >/dev/null 2>&1
git -C "$R" update-ref refs/remotes/origin/main main  # as a fetched primary has it
GD="$(git -C "$W" rev-parse --absolute-git-dir)"; CD="$R/.git"
STATE="$GD/claude/autofinish.json"; LOCK="$GD/claude/owner.json"
echo "finish-two-phase S2: hand-over command contract"
"$B/autofinish-run" lander handover --worktree "$W" > "$T/handover.out" 2>&1
check "$?" "2" "handover requires the check output and report"
has "$T/handover.out" "--summary CHECK_OUT --body-file REPORT" "  naming both evidence paths"
"$B/autofinish-run" lander handover --worktree "$W" --summary "$T/check" --body-file "$T/report" --dry > "$T/handover.out" 2>&1
check "$?" "3" "handover refuses an attended caller, even dry"
has "$T/handover.out" "own unattended finish" "  naming the caller fact"
"$B/autofinish-run" lander armed --road verdict --worktree "$W" > "$T/handover.out" 2>&1
check "$?" "3" "handover's verdict road is unarmed before S4"
"$B/autofinish-run" lander show --summary "$T/check" > "$T/handover.out" 2>&1
check "$?" "2" "handover evidence flags are refused on other verbs"
next_tip() { git -C "$W" commit -q --allow-empty -m "$1"; }

# claude: snapshots what it finds at its start, then plays STUB_RUN — reply with STUB_REPLY's text and
# go idle, crash, or stay busy (and, on SIGTERM, leave its lock behind as R29 saw). The reply is compact
# JSON, as Claude Code writes it: dispatch-rc's replied() reads `"type":"assistant"`, and a spaced dump
# made every reply run wait out DISPATCH_START_WAIT and end "never started" (3 s a run, 27 runs)
cat > "$T/claude" <<EOF
#!/bin/bash
[ -z "\${STUB_START_DELAY:-}" ] || sleep "\$STUB_START_DELAY"
echo "claude \$*" >> "$T/claude.calls"; env > "$T/claude.env"
sid=; prev=; for a in "\$@"; do [ "\$prev" = --session-id ] && sid=\$a; prev=\$a; done
gd=\$(git rev-parse --absolute-git-dir)
cp "\$gd/claude/owner.json" "$T/at-start.\$sid.lock" 2>/dev/null
[ -z "\${STUB_READY_DELAY:-}" ] || sleep "\$STUB_READY_DELAY"
[ -n "\${STUB_MARK:-}" ] && touch "\$gd/claude/finishing"
[ -n "\${STUB_FINISH:-}" ] && printf '{"session": "%s", "phase": "finish", "outcome": "%s", "ended": 1}' "\$sid" "\$STUB_FINISH" > "\$gd/claude/build-review-finish.json"
cp "\$gd/claude/autofinish.json" "$T/at-start.\$sid.state" 2>/dev/null
[ -s "\$gd/claude/autofinish-bundle.md" ] && cp "\$gd/claude/autofinish-bundle.md" "$T/at-start.\$sid.bundle"
rec="\$HOME/.claude/sessions/\$\$.json"; mkdir -p "\$HOME/.claude/sessions" "\$HOME/.claude/projects/x"
old=\$(( (\$(date +%s) - 700) * 1000 ))
trap 'rm -f "\$rec"; exit 0' TERM
case "\${STUB_RUN:-reply}" in
  reply) python3 -c 'import json, sys; print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": open(sys.argv[1]).read()}]}}, separators=(",", ":")))' "\$STUB_REPLY" > "\$HOME/.claude/projects/x/\$sid.jsonl"
         printf '{"sessionId":"%s","status":"idle","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec";;
  crash) exit 1;;
  busy)  printf '{"sessionId":"%s","status":"busy","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec"
         echo '{"type":"user","message":{"content":"/finish"},"timestamp":"2026-10-15T00:00:00Z"}' > "\$HOME/.claude/projects/x/\$sid.jsonl"
         trap 'printf "{\\"session\\": \\"%s\\"}" "\$sid" > "\$gd/claude/owner.json"; rm -f "\$rec"; exit 0' TERM;;
  working) printf '{"sessionId":"%s","status":"busy","statusUpdatedAt":%s}' "\$sid" \$old > "\$rec"   # at work, never idle: a progress line, then a tool call
         { echo '{"type":"user","message":{"content":"/finish"},"timestamp":"2026-10-15T00:00:00Z"}'
           python3 -c 'import json, sys; print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": open(sys.argv[1]).read()}]}}, separators=(",", ":")))' "\$STUB_REPLY"
         } > "\$HOME/.claude/projects/x/\$sid.jsonl";;
esac
printf '%s\n' \$\$ > "$T/at-ready.\$sid.pid"
while [ -d "$T" ] && [ \$SECONDS -lt 900 ]; do sleep 0.2; done   # ends with its suite's \$T, or at 15 min: an endless loop outlived every killed suite run (99 on one Mac, 2026-11-05)
EOF
cat > "$T/screen" <<EOF
#!/bin/bash
case "\$1" in
  -U) [ "\$2" = -dmS ] || exit 1; shift 3; "\$@" >/dev/null 2>&1 & exit 0;;
  -ls) exit 1;;
  -S) case "\$*" in *quit*) pkill -TERM -f "run-seed/\${2#*.}.sh" 2>/dev/null;; esac;;  # cq: pkill-f a stub ends its own run script by name
esac
exit 0
EOF
# GitHub: one open PR, #7; a closed merged one, #42; every call logged
cat > "$T/api_stub.py" <<'EOF'
import json, os
def api(method, path, body=None, tok=None, timeout=15):
    with open(os.environ["STUB_API_LOG"], "a") as f:
        f.write(json.dumps({"method": method, "path": path, "body": body}, ensure_ascii=False) + "\n")
    if method == "GET" and "state=open" in path:
        return 200, [{"number": 7, "html_url": "https://github.com/test/repo/pull/7"}]
    if method == "GET" and "state=closed" in path:
        return 200, ([] if os.environ.get("STUB_NO_MERGED") else [{"number": 42, "merged_at": "2026-10-05T00:00:00Z"}])
    if method == "POST":
        return 201, {"id": 1}
    return 404, None
EOF
echo '[]' > "$T/prs.json"
chmod +x "$T/claude" "$T/screen"
# The stub runs git, cp and Python before it writes its transcript, and the rotation's case exercises a 3 s
# stand-in startup: two seconds under the CI lanes' load can expire before that setup, losing the model-call
# and outcome assertions. Allow 20 s; a missing reply is tested by the crash case.
export DISPATCH_CLAUDE="$T/claude" DISPATCH_SCREEN="$T/screen" DISPATCH_HOST=buildbox DISPATCH_POLL=0.2 DISPATCH_START_WAIT=20 \
       AUTOFINISH_API_STUB="$T/api_stub.py" STUB_API_LOG="$T/api.log" PICKUP_PRS="$T/prs.json"
LOGS="$HOME/Library/Logs/claude-weekly"; AFLOG="$LOGS/autofinish-$AUTOFINISH_DAY.log"
field() { python3 -c 'import json, sys; v = json.load(open(sys.argv[1])).get(sys.argv[2]); print("null" if v is None else v)' "$STATE" "$1"; }
# The state is written before the final log line: wait for both before asserting either.
ended() {
  local sid outcome end
  sid=$(field session)
  for _ in $(seq 1 150); do
    end=$(field ended 2>/dev/null); outcome=$(field outcome 2>/dev/null)
    if [ -n "$end" ] && [ "$end" != null ] &&
       grep -F " run repo $BR $outcome " "$AFLOG" 2>/dev/null | grep -qF "session=${sid:0:8} "; then return 0; fi
    sleep 0.2
  done
  echo "  (no complete end recorded for $sid in 30 s)"
  tail -10 "$AFLOG" 2>/dev/null
  return 1
}
# A process found by pgrep may still be setting up, or belong to the preceding run. The stub
# names its pid only after its transcript, registry row and signal trap exist. Dispatch's own
# record must exist too, so its watcher can see an end even if the test signals immediately.
stub_pid() {
  local sid pid
  sid=$(field session) || return 1
  for _ in $(seq 1 150); do
    if [ -s "$T/at-ready.$sid.pid" ] && grep -qs '"title"' "$LOGS"/run-seed-runs/*."${sid:0:8}".json; then
      read -r pid < "$T/at-ready.$sid.pid"
      if [ "$(field session)" = "$sid" ] && [ "$(field ended)" = null ] && kill -0 "$pid" 2>/dev/null; then
        printf '%s\n' "$pid"; return 0
      fi
      break
    fi
    [ "$(field ended 2>/dev/null)" = null ] || break
    sleep 0.2
  done
  echo "  FAIL busy session $sid did not become ready" >&2
  cat "$T/stub-start.out" >&2 2>/dev/null
  tail -30 "$HOME/Library/Logs/claude-weekly/$AUTOFINISH_DAY-dispatch-finish-demo.log" >&2 2>/dev/null
  return 1
}
af() { CLAUDE_CODE_CHILD_SESSION=1 CLAUDE_CODE_SESSION_ID=caller "$B/autofinish-run" "$W" "$@"; }
start_stub() {
  local rc=0
  af "$@" > "$T/stub-start.out" 2>&1 || rc=$?
  if [ "$rc" != 0 ]; then cat "$T/stub-start.out" >&2; return "$rc"; fi
  stub_pid
}

echo "a stop: the lock before the start, the state at each stage, the ⚠ on the PR"
printf 'Ran the check: all pass.\n\n⚠ step 4 — 2 open items before this branch can be finished:\n1. the README row — not recorded anywhere\n2. a test for --x — TODO.md\n\nSAM, THIS SESSION IS WAITING FOR YOU — two open items, above\n' > "$T/stop.txt"
TIP=$(git -C "$W" rev-parse HEAD)
start=$(date +%s)
echo force > "$(cfg_own wharf-runs/start-floor)"
STUB_REPLY="$T/stop.txt" af --rule A --by sweep --session owner-launch > "$T/out" 2>&1; check "$?" "0" "started"
rm -f "$(cfg_own wharf-runs/start-floor)"
has "$T/out" 'started: /finish' "a direct finish starts under a force floor (its one-use finish-pick receipt)"
# The elapsed call includes preflight, then the configured verdict wait. The positive started assertion
# above still refuses a not-confirmed result; a valid verdict near 20 s must not fail an earlier 15 s bound.
check "$(( $(date +%s) - start <= AUTOFINISH_VERDICT_S + 10 ))" "1" "  the caller returned after dispatch spoke, within its verdict window and setup allowance"
has "$T/out" 'started: /finish claude/laptop/2026-10-05-demo --unattended — window "finish-demo"' "  and said where to watch"
SID=$(field session)
ended
check "$(python3 - "$LOGS/run-seed-runs" "$SID" <<'PY'
import json, pathlib, sys
rows = [json.loads(p.read_text()) for p in pathlib.Path(sys.argv[1]).glob("*.json")]
print(next(r["why"]["session"] for r in rows if r.get("session") == sys.argv[2]))
PY
)" "owner-launch" "the launching session reaches the real dispatch run record as why.session"
S0="$T/at-start.$SID"
has "$S0.lock" "\"session\": \"$SID\"" "the lock named the session before claude started (P8)"
has "$S0.bundle" "── context ──" "  the bundle (pickup's context_bundle) was written before the start"
has "$S0.bundle" "the work" "    with the branch's commits"
# landing-start-one-branch: the bundle judged every claude/* branch of the repo to print one, 20 to 54 minutes on about
# 2,000 branches, so the claim went back to the queue before dispatch started (2026-12-20 to 23)
git init -q -b main "$T/two"
git -C "$T/two" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
git -C "$T/two" branch claude/laptop/2026-10-05-other
git -C "$T/two" worktree add -q -b "$BR" "$T/two-demo" main
echo work > "$T/two-demo/f"; git -C "$T/two-demo" add f
git -C "$T/two-demo" -c user.email=t@t -c user.name=t commit -q -m "the work" -m "Prompt: build it"
cat > "$T/bundle_probe.py" <<'PY'
import importlib.util, sys
from importlib.machinery import SourceFileLoader
l = SourceFileLoader("afr_bundle", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("afr_bundle", l)); l.exec_module(m)
pk, seen = m.load_bin("pickup"), []
real, m.load_bin = pk.branch_info, lambda name: pk
pk.branch_info = lambda root, main, name, *a, **k: (seen.append(name), real(root, main, name, *a, **k))[1]
text = m.pickup_bundle(m.Tree(sys.argv[2]))
print(seen == [sys.argv[3]], "── context ──" in text, "the work" in text)
PY
check "$(python3 "$T/bundle_probe.py" "$B/autofinish-run" "$T/two-demo" "$BR" 2>&1)" "True True True" \
  "  and the bundle judges its own branch alone, beside another claude/* branch"
python3 - "$S0.state" "$SID" "$TIP" > "$T/out" <<'PY'
import json, sys
st = json.load(open(sys.argv[1]))
keys = ["started", "session", "tip", "by", "rule", "window", "account", "ended", "outcome", "pr", "gate", "launched_by"]
# pre_size: the start's merge base, tip and stamps, kept on disk for a bury or a record after a fast-forward (work-sizing S4);
# build_source: the commit handed over, and no original_id where nothing names the build (S11)
ok = (list(st) == keys + ["pre_size", "build_source", "attempt"] and st["build_source"] == {"build_tip": sys.argv[3]} and isinstance(st["pre_size"], dict) and st["session"] == sys.argv[2] and st["tip"] == sys.argv[3] and st["by"] == "sweep"
      and st["rule"] == "A" and st["window"] == "finish-demo" and st["ended"] is None and st["outcome"] is None
      and st["pr"] is None and st["gate"] is None and st["started"] and st["launched_by"] == "claude-code:owner-launch")
print("ok" if ok else st)
PY
check "$(cat "$T/out")" "ok" "  the state at the start: the contract's keys exactly, ended/outcome/pr/gate null"
check "$(field outcome)" "stopped" "the state after the end: stopped"
check "$(field gate)" "G4" "  at G4 (step 4 named in the ⚠ line)"
check "$(field pr)" "7" "  on the branch's PR"
check "$(python3 -c 'import json, sys; print(list(json.load(open(sys.argv[1]))))' "$STATE")" \
      "['started', 'session', 'tip', 'by', 'rule', 'window', 'account', 'ended', 'outcome', 'pr', 'gate', 'launched_by', 'base', 'base_tip', 'hold_cause', 'size_pair', 'band', 'split_band', 'band_version', 'landing_road', 'split_landing_road', 'pre_size', 'build_source', 'attempt']" \
      "  still the contract's keys, base/tip and work-sizing S4 stamps and the start's pre_size and source once ended (no push read: no pushed)"
# rcpt [N]: the last N receipts (attempts.py, queue-root-cause S33), a word each, how many tries they are, then the last's fields
rcpt() { python3 -c '
import json, sys
rows = [json.loads(x) for x in open(sys.argv[1])][-int(sys.argv[2]):]
print(" ".join(":".join([r["event"]] + [r[k] for k in ("outcome", "gate") if r.get(k)]) for r in rows), len({r["attempt"] for r in rows}),
      *(str(rows[-1].get(k)) for k in sys.argv[3:]))' "$LOGS/attempts.jsonl" "$@" 2>&1; }
check "$(rcpt 3 kind store by session tip)" "attempt confirmed ended:stopped:G4 1 finish direct sweep $SID $TIP" \
  "its receipts: one try, confirmed by the session's own watcher, ended at its gate (queue-root-cause S33)"
has "$T/api.log" '"method": "POST", "path": "/repos/test/repo/issues/7/comments"' "the stop posted as a PR comment through the api"
has "$T/api.log" '⚠ step 4 — 2 open items' "  carrying the ⚠ block"
hasnt "$T/api.log" "WAITING FOR YOU" "  without the closing line"
has "$CD/claude/autofinished" "stopped $BR G4 ⚠ step 4 — 2 open items before this branch can be finished:" "the autofinished line (design section 7)"
has "$AFLOG" " run repo $BR started session=${SID:0:8}" "the log: the start"
check "$(grep " run repo $BR started session=${SID:0:8}" "$AFLOG" | grep -c ' by=sweep .* window="finish-demo" actor=sweep — ')" "1" \
  "  naming who started it, after by= and window= (queue-root-cause S15)"
cat > "$T/actors.py" <<'PY'
import importlib.machinery, importlib.util, os, sys, types
sp = importlib.util.spec_from_loader("afr", importlib.machinery.SourceFileLoader("afr", sys.argv[1]))
af = importlib.util.module_from_spec(sp); sp.loader.exec_module(af)
for n in af.PRIO_UNATTENDED + (af.ACTOR_ENV, af.SWEEP_ENV):
    os.environ.pop(n, None)
def row(**env):
    os.environ.update(env)
    try:
        return {w: af.landing_actor(w) for w in af.BY_WORDS + (af.YARD,)}
    finally:
        for n in env:
            os.environ.pop(n)
def want(override, typed):
    return dict(typed=typed, override=override, handed="session", brief="session", yolo="session", dnd="session", yard="session",
                ship="tick", chain="tick", lander="tick", sweep="sweep", tidy="sweep")
assert row() == want("person", "person"), row()
for n in af.PRIO_UNATTENDED:
    assert row(**{n: "1"}) == want("session", "session"), (n, row(**{n: "1"}))
assert row(AUTOFINISH_SWEEP="1") == want("sweep", "person"), row(AUTOFINISH_SWEEP="1")
assert row(AUTOFINISH_SWEEP="1", REGATTA_UNATTENDED="1") == want("sweep", "session")
assert row(REGATTA_QUEUE_ACTOR="tick") == want("person", "person"), "a caller's ambient word is not the landing's"
A = types.SimpleNamespace
assert af.initiator(A(asked=("chain", False, None)), A(by="handed")) == "tick", "a chain relaunch of a hand-over is the tick's"
assert [af.initiator(A(), A(by="typed", entry_actor=w)) for w in af.ACTORS] == list(af.ACTORS), "a claimed or resumed landing: its entry's"
assert af.initiator(A(), A(by="typed", entry_actor=None)) == "person", "an entry from before S14: its word's"
os.environ.update(REGATTA_QUEUE_ACTOR="tick", AUTOFINISH_SWEEP="1")
two = {"REGATTA_QUEUE_ACTOR", "AUTOFINISH_SWEEP"}
assert not two & set(af.start_env(A(runlog="/x"))) and two <= set(af.DROP_JOB)
seen = {}
af.subprocess = A(run=lambda cmd, **kw: seen.update(kw, cmd=cmd) or A(returncode=0, stdout="queue x: set", stderr=""),
                  TimeoutExpired=af.subprocess.TimeoutExpired)
st = {"queue": "fleet:x", "session": "s"}
assert af.finished_word(st, "stopped", "G3", None) and seen["cmd"][seen["cmd"].index("--actor") + 1] == "session", seen
assert not two & set(seen["env"]), "a run's own word carries no other's"
assert "--end-tip" not in seen["cmd"] and af.finished_word(st, "stopped", "G3", None, end_tip="a" * 40) and seen["cmd"][seen["cmd"].index("--end-tip") + 1] == "a" * 40, seen
assert af.finished_word(st, "died", None, None, actor="sweep") and seen["cmd"][seen["cmd"].index("--actor") + 1] == "sweep", seen
print("ok")
PY
check "$(python3 "$T/actors.py" "$B/autofinish-run" 2>&1 | tail -1)" "ok" "  every --by word's actor, attended or not, the sweep's own override, a claimed landing's, and neither word passed on"
has "$AFLOG" " run repo $BR stopped gate=G4 pr=#7 session=${SID:0:8}" "  and the end, in <iso> run <repo> <branch> <outcome> form"
check "$([ -f "$LOCK" ] && echo kept || echo gone)" "gone" "the lock released after the end"
has "$T/claude.calls" "claude /finish $BR --unattended --session-id $SID --model opus" \
    "claude: the prompt, the chosen id, opus, and no Remote Control (the owner, 2026-12-05)"
has "$T/claude.calls" "-n finish-demo " "  the session named finish-<topic>"
has "$T/claude.calls" "--permission-mode auto" "  auto mode"
for a in "EnterWorktree" "Bash(git:*)" "Agent Bash(./bootstrap.sh --check)"; do
  has "$T/claude.calls" "$a" "  allowed: $a"
done
# B14b (B14a's D1-A): the module tools /finish names and wharf's carried.py in the regatta main
# checkout, one rule per tool (never modules/*/bin/* wholesale: the landing review); a stand-in main
# checkout under ~ (never ~/projects: a later case links that to $T)
mkdir -p "$HOME/rg"; git init -q "$HOME/rg"
python3 - "$B/autofinish-run" "$HOME/rg" > "$T/rules" <<'PY'
import importlib.machinery, os, sys, types
af = importlib.machinery.SourceFileLoader("afr", sys.argv[1]).load_module()
af.common.regatta_root = lambda: af.pathlib.Path(sys.argv[2])
t = types.SimpleNamespace(branch="b", path="/w", window="finish · w", primary="/p")
for hold in (None, "ask"):
    cmd = af.start_cmd(t, "sid", hold=hold)
    for i, a in enumerate(cmd):
        if a in ("--allow", "--undeny"):
            print("%s %s %s" % (hold or "-", a, cmd[i + 1]))
PY
for r in "~/rg/modules/wharf/libexec/pr rerun-red*" \
         "python3 $HOME/rg/modules/wharf/libexec/pr rerun-red*" \
         "~/rg/modules/regatta/bin/regatta pr rerun-red*" \
         "python3 $HOME/rg/modules/regatta/bin/regatta pr rerun-red*" \
         "python3 ~/rg/modules/keel/bin/keel*" "$HOME/rg/modules/wharf-runs/bin/check*" \
         "python3 $HOME/rg/modules/wharf/hooks/carried.py*" "~/rg/modules/regatta/bin/regatta which*" \
         "~/rg/modules/wharf-runs/bin/build-review covers*" "~/rg/modules/wharf-runs/bin/build-review landing-review*" \
         "$HOME/rg/modules/helm/bin/ask apply*"; do
  has "$T/rules" "- --allow Bash($r)" "  allowed in the regatta main checkout: $r"
done
# pr's own rules (logbook [landing-allow-rule]): auto mode drops a rule whose star is joined to the path, so each
# names the path, a space and the verb; the reads take no star, since some of their flags write
for w in "ready *" "merge *" status route strays "strays --local" carried; do
  check "$(grep -c -x -F -e "- --allow Bash(~/rg/modules/wharf/libexec/pr $w)" -e "- --allow Bash($HOME/rg/modules/wharf/libexec/pr $w)" "$T/rules")" "2" \
    "  pr $w allowed by full path, in both spellings"
done
check "$(grep -F -- '- --allow ' "$T/rules" | grep -F 'libexec/pr' | grep -v -F 'rerun-red' | wc -l | tr -d ' ')" "14" "  and no other pr rule"
check "$(grep -c -F -- 'libexec/pr*' "$T/rules")" "0" "  no star joined to pr's path (auto mode drops that rule)"
check "$(python3 - "$B/dispatch" "$T/rules" <<'PY'
import fnmatch, re, sys
denied = re.findall(r'"Bash\((.*?)\)"', re.search(r"^denied=\((.*?)\)$", open(sys.argv[1]).read(), re.M).group(1))
rows = [line.rstrip("\n").split(" ", 2) for line in open(sys.argv[2])]
for hold in ("-", "ask"):
    rules = [(k, r[len("Bash("):-1]) for h, k, r in rows if h == hold and r.startswith("Bash(")]
    kept = [d for d in denied if ("--undeny", d) not in rules]
    merges = [r for k, r in rules if k == "--allow" and "/pr merge" in r]
    print(hold, len(merges), sum(any(fnmatch.fnmatchcase(m, d) for d in kept) for m in merges))
PY
)" "- 2 0
ask 2 2" "  a held landing keeps a deny rule over every pr merge spelling it is allowed (a deny wins); any other keeps none"
has "$T/rules" "ask --allow Bash(~/rg/modules/wharf/libexec/pr rerun-red*)" "  held landings keep pr rerun-red allowed too"
has "$T/rules" "ask --allow Bash(~/rg/modules/regatta/bin/regatta pr rerun-red*)" "  and regatta pr rerun-red on held landings"
check "$(grep -c -F -- 'regatta/bin/regatta*' "$T/rules") $(grep -c -F -- 'regatta/bin/regatta pr*' "$T/rules")" "0 0" \
  "  regatta pr is pre-approved for rerun-red alone, never whole (no merge, close or stuck)"
check "$(grep -c -F -- 'build-review*' "$T/rules") $(grep -c -E -- 'build-review (round|end)\*' "$T/rules")" "0 0" "  build-review by its covers verb, never a build's round or end (TODO.md [second-review] D1-B)"
for r in "~/rg/modules/wharf-runs/bin/build-review round * --phase finish*" "$HOME/rg/modules/wharf-runs/bin/build-review end * --phase finish*" \
         "~/rg/modules/wharf-runs/bin/build-review picks*" "~/rg/modules/wharf-runs/bin/build-review narrow*" \
         "~/rg/modules/wharf-runs/bin/build-review cap-action * --phase finish*"; do
  has "$T/rules" "- --allow Bash($r)" "  the landing's own loop by its finish phase alone (landing-fixes-in-run): $r"
done
check "$(grep -c -- '--allow Bash(.*modules/\*' "$T/rules")" "0" "  no wholesale modules/*/bin/* rule (it pre-approved clock, scope-pass, regatta pr merge)"
check "$(grep -c -F -- '- --undeny Bash(*regatta pr merge*)' "$T/rules") $(grep -c -F -- 'ask --undeny Bash(*regatta pr merge*)' "$T/rules")" "1 0" \
  "  a held launch keeps the core's regatta pr merge denied; any other lifts it"
check "$(python3 - "$B/autofinish-run" <<'PY'
import importlib.machinery, sys, types
af = importlib.machinery.SourceFileLoader("afr", sys.argv[1]).load_module()
af.common.regatta_root = lambda: None
cmd = af.start_cmd(types.SimpleNamespace(branch="b", path="/w", window="finish · w", primary="/p"), "sid")
print(sum(1 for i, a in enumerate(cmd) if a == "--allow" and "modules/" in cmd[i + 1]))
PY
)" "0" "  no regatta checkout (a plugin install): no such rule"
# D3-B of docs/finish-stops-2026-11-30.md: a landing's run is dispatch's finish class, ended at 16 h, not a build's 8;
# the word, never the hours: those are dispatch's (its header, Limits)
check "$(python3 - "$B/autofinish-run" <<'PY'
import importlib.machinery, importlib.util, sys, types
sp = importlib.util.spec_from_loader("afr", importlib.machinery.SourceFileLoader("afr", sys.argv[1]))
af = importlib.util.module_from_spec(sp); sp.loader.exec_module(af)
af.common.regatta_root = lambda: None
cmd = af.start_cmd(types.SimpleNamespace(branch="b", path="/w", window="finish · w", primary="/p"), "sid", hold="ask",
                   caller_session="owner-launch")
print(" ".join(cmd[i] + " " + cmd[i + 1] for i, a in enumerate(cmd) if a in ("--life", "--why-session")))
PY
)" "--life finish --why-session owner-launch" "a held landing keeps its lifetime class and launching session"
# built-park-landing (2026-12-10): the build's forced pin (AUTOFINISH_FORCED_LOGIN, dispatch's hand-over) goes to dispatch
# --start as that login, forced, with its reason; with none the start names no login and picks as before
check "$(python3 - "$B/autofinish-run" <<'PY'
import importlib.machinery, importlib.util, os, sys, types
sp = importlib.util.spec_from_loader("afr", importlib.machinery.SourceFileLoader("afr", sys.argv[1]))
af = importlib.util.module_from_spec(sp); sp.loader.exec_module(af)
af.common.regatta_root = lambda: None
t = types.SimpleNamespace(branch="b", path="/w", window="finish · w", primary="/p")
out = []
for v in ("claude-a", "", "auto", "a b"):
    os.environ["AUTOFINISH_FORCED_LOGIN"] = v
    cmd = af.start_cmd(t, "sid")
    i = cmd.index("--account") if "--account" in cmd else -1
    out.append(" ".join(cmd[i:i + 3]) if i >= 0 else "none")
    out.append(str("--account-why" in cmd and "AUTOFINISH_FORCED_LOGIN" in af.DROP_JOB))
print("; ".join(out))
PY
)" "--account claude-a --force; True; none; False; none; False; none; False" "a forced build's landing starts on its login, forced (--account L --force); anything else names none"
# the fix round (items F, G, I): the queue's login shape alone (finish_bad's: no `+`, at most 60); an unattended
# caller's bare AUTOFINISH_FORCED_LOGIN is no owner's word; a person's `--account L --force` sets the pin, refused to an
# unattended caller, half of the pair, a non-label, or a claimed finish
check "$(python3 - "$B/autofinish-run" <<'PY'
import argparse, importlib.machinery, importlib.util, os, sys
sp = importlib.util.spec_from_loader("afr", importlib.machinery.SourceFileLoader("afr", sys.argv[1]))
af = importlib.util.module_from_spec(sp); sp.loader.exec_module(af)
for n in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "SKIPPER_SCOPE", "AUTOFINISH_FORCED_LOGIN"):
    os.environ.pop(n, None)
out = []
for v in ("acct+x", "a" * 61, "a" * 60):
    os.environ["AUTOFINISH_FORCED_LOGIN"] = v
    out.append("pin" if af.forced_login() else "none")
os.environ["AUTOFINISH_FORCED_LOGIN"] = "claude-a"
os.environ["CLAUDE_UNATTENDED"] = "1"
out.append("unattended:" + ("pin" if af.forced_login() else "none"))
os.environ.pop("CLAUDE_UNATTENDED")
os.environ["SKIPPER_SCOPE"] = "s"   # the skipper scope is unattended too, as forced_flag_refusal reads it (second review)
out.append("skipper:" + ("pin" if af.forced_login() else "none"))
os.environ.pop("SKIPPER_SCOPE")
os.environ.pop("AUTOFINISH_FORCED_LOGIN")
def flag(acct, force, env=None, queue=None):
    os.environ.pop("AUTOFINISH_FORCED_LOGIN", None)
    for k, v in (env or {}).items():
        os.environ[k] = v
    try:
        why = af.forced_flag_refusal(argparse.Namespace(account=acct, force=force, queue=queue))
    finally:
        for k in (env or {}):
            os.environ.pop(k)
    return "refused" if why else "set " + str(af.forced_login())
out += [flag("claude-a", True), flag(None, False), flag("claude-a", False), flag(None, True), flag("auto", True),
        flag("a b", True), flag("claude-a", True, {"REGATTA_UNATTENDED": "1"}), flag("claude-a", True, {"SKIPPER_SCOPE": "s"}),
        flag("claude-a", True, queue="fleet:k")]
print("; ".join(out))
PY
)" "none; none; pin; unattended:none; skipper:none; set claude-a; set None; refused; refused; refused; refused; refused; refused; refused" "a forced pin: the queue's login shape, never an unattended caller's env; --account L --force a person's only"
# relaunch-forced-pin (2026-12-15, D1-A of docs/queue-robust-2026-12-15.md: a relaunch is the same landing): each road
# reads the force from the stop it continues (its record's `forced`, which start_here writes), whoever calls; the limit
# road and a chain whose pick skips that very login move off it; a claim or a typed start reads none of it here
check "$(python3 - "$B/autofinish-run" <<'PY'
import argparse, importlib.machinery, importlib.util, os, sys
sp = importlib.util.spec_from_loader("afr", importlib.machinery.SourceFileLoader("afr", sys.argv[1]))
af = importlib.util.module_from_spec(sp); sp.loader.exec_module(af)
for n in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "SKIPPER_SCOPE", "AUTOFINISH_FORCED_LOGIN"):
    os.environ.pop(n, None)
stop = {"session": "s-stop", "outcome": "stopped", "gate": "no-landing", "forced": "claude-a"}
def road(by, src=stop, **kw):
    a = argparse.Namespace(by=by, queue=kw.pop("queue", None), road=kw.pop("road", None), skip_login=kw.pop("skip", []),
                           skip_until=None, skip_always=[])
    return str(af.relaunch_forced(None, a, src))
out = ["chain:" + road("chain"), "lander:" + road("lander", road="refinish"), "login-road:" + road("lander", road="login"),
       "limit-road:" + road("lander", road="limit"), "chain-skips-it:" + road("chain", skip=["claude-a"]),
       "chain-skips-another:" + road("chain", skip=["claude-b"]), "typed:" + road("typed"), "sweep:" + road("sweep"),
       "claimed:" + road("chain", queue="fleet:k"), "unforced:" + road("chain", src={"outcome": "stopped"}),
       "auto:" + road("chain", src=dict(stop, forced="auto")), "bad:" + road("chain", src=dict(stop, forced="a b"))]
print("; ".join(out))
PY
)" "chain:claude-a; lander:claude-a; login-road:claude-a; limit-road:None; chain-skips-it:None; chain-skips-another:claude-a; typed:None; sweep:None; claimed:None; unforced:None; auto:None; bad:None" \
  "a chain or lander relaunch reads its stop's forced login; the limit road and a chain skipping that login move off it"
# relaunch-forced-pin's landing review and its fix round (D1-A, 2026-12-15): a run that moved off the force (the limit
# road, a chain's skip) keeps it as `forced_off` with when that lapses (`forced_off_until`: the limit road's reset as
# reput_skip reads it, the chain skip's deadline); no relaunch goes back to it before then, and once it has passed the
# relaunch asks the put to resume it (D2-A), never on this host's record alone; a tombstone's stop (no account) alike
check "$(python3 - "$B/autofinish-run" <<'PY'
import argparse, importlib.machinery, importlib.util, os, sys, time
sp = importlib.util.spec_from_loader("afr", importlib.machinery.SourceFileLoader("afr", sys.argv[1]))
af = importlib.util.module_from_spec(sp); sp.loader.exec_module(af)
for n in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "SKIPPER_SCOPE", "AUTOFINISH_FORCED_LOGIN"):
    os.environ.pop(n, None)
af.cached_limit_rows = lambda: []   # no registry rows: reput_skip reads the 5-hour span from now
now = time.time()
fut, past = int(now) + 3600, int(now) - 60
off = {"session": "s-off", "outcome": "stopped", "gate": "G1", "account": "claude-b", "forced_off": "claude-a"}
ran = {"session": "s-ran", "outcome": "stopped", "gate": "no-landing", "account": "claude-a", "forced": "claude-a"}
def sus(by, src, **kw):
    a = argparse.Namespace(by=by, queue=kw.pop("queue", None), road=kw.pop("road", None), skip_login=kw.pop("skip", []),
                           skip_until=kw.pop("until", None), skip_always=[])
    if af.relaunch_forced(None, a, src):
        return "carried"
    login, until, resume = af.suspended_force(None, a, src)
    u = "none" if until is None else ("future" if until > now else "past")
    return "%s/%s/%s" % (login, u, "resume" if resume else "held")
out = ["no-until:" + sus("chain", off), "future:" + sus("chain", dict(off, forced_off_until=fut)),
       "past:" + sus("lander", dict(off, forced_off_until=past), road="refinish"),
       "tomb:" + sus("lander", dict(off, account=None, forced_off_until=fut), road="login"),
       "limit-road:" + sus("lander", dict(off, forced_off_until=past), road="limit"),
       "chain-skips-it:" + sus("chain", dict(off, forced_off_until=past), skip=["claude-a"], until=fut),
       "chain-skips-another:" + sus("chain", dict(off, forced_off_until=fut), skip=["claude-b"], until=fut + 10),
       "ran-limit:" + sus("lander", ran, road="limit"), "ran-skip:" + sus("chain", ran, skip=["claude-a"], until=fut),
       "ran-on:" + sus("chain", ran), "claimed:" + sus("chain", off, queue="fleet:k"),
       "unforced:" + sus("chain", {"outcome": "stopped"}), "bad-until:" + sus("chain", dict(off, forced_off_until=True)),
       "keys:" + str(all(k in af.OPTIONAL_KEYS and k in af.STOP_KEYS for k in ("forced_off", "forced_off_until"))),
       "contract:" + str(af.contract({"forced_off": "claude-a", "forced_off_until": fut}).get("forced_off_until") == fut)]
af.cached_limit_rows = lambda: [{"label": "claude-a", "home": "/nowhere/a"}]
out.append("here:%s/%s" % (af.resume_here("claude-a"), af.resume_here("claude-z")))
# a row alone is no usable login: each mark dispatch refuses even under --force keeps the force suspended (review item 7)
for mark in ("logged_out", "login_off", "denied", "login_end_off", "same_as"):
    af.cached_limit_rows = lambda m=mark: [{"label": "claude-a", "home": "/nowhere/a", m: True}]
    out.append("%s:%s" % (mark, af.resume_here("claude-a")))
af.cached_limit_rows = lambda: [{"label": "claude-a", "home": "/nowhere/a", "here": False}]
out.append("not-here:%s" % af.resume_here("claude-a"))
# resume_locally settles the ask on a start no put judges (no queue home, or a put the queue did not take: item 3)
for rows in ([{"label": "claude-a", "home": "/nowhere/a"}], [{"label": "claude-a", "home": "/nowhere/a", "denied": True}]):
    af.cached_limit_rows = lambda r=rows: r
    af.FORCE_CARRIED[0], af.FORCE_SUSPENDED[0], af.FORCE_RESUME[0] = None, "claude-a", True
    af.resume_locally()
    out.append("local:%s/%s/%s" % (af.FORCE_CARRIED[0], af.FORCE_SUSPENDED[0], af.FORCE_RESUME[0]))
print("; ".join(out))
PY
)" "no-until:claude-a/none/resume; future:claude-a/future/held; past:claude-a/none/resume; tomb:claude-a/future/held; limit-road:claude-a/none/held; chain-skips-it:claude-a/future/held; chain-skips-another:claude-a/future/held; ran-limit:claude-a/future/held; ran-skip:claude-a/future/held; ran-on:carried; claimed:None/none/held; unforced:None/none/held; bad-until:claude-a/none/resume; keys:True; contract:True; here:True/False; logged_out:False; login_off:False; denied:False; login_end_off:False; same_as:False; not-here:False; local:claude-a/None/False; local:None/claude-a/False" \
  "  a run off the force keeps it with its lapse (forced_off_until): held before it, the put asked once it has passed"
# the record start_here writes (read from a dry start, contract(st)) on each road that moves off the force: the limit
# road (start() suspends it with the reset), a claimed limit road (its carried force suspended there, with the reset), a
# chain skipping it (with the skip deadline); and a carried force recorded as `forced`, nothing suspended beside it
check "$(python3 - "$B/autofinish-run" <<'PY'
import argparse, contextlib, importlib.machinery, importlib.util, io, os, sys, time, types
sp = importlib.util.spec_from_loader("afr", importlib.machinery.SourceFileLoader("afr", sys.argv[1]))
af = importlib.util.module_from_spec(sp); sp.loader.exec_module(af)
for n in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "SKIPPER_SCOPE", "AUTOFINISH_FORCED_LOGIN"):
    os.environ.pop(n, None)
now = time.time()
fut = int(now) + 3600
class Seen(BaseException):
    pass
def cap(st):
    raise Seen(st)
af.cached_limit_rows = lambda: []
af.contract = cap
af.use_account = lambda cfg: None
af.draw_arm = lambda t: (None, "rotation off: a test")
af.open_sessions = lambda *a: []
af.start_cmd = lambda *a, **k: ["dispatch"]
af.stop_line = lambda t, prev: "no-landing hit your limit"
af.account_pick = lambda t, cached=False, skip=None: ("claude-b", None, "picked")
ran = {"session": "s-ran", "outcome": "stopped", "gate": "no-landing", "account": "claude-a", "forced": "claude-a"}
def record(by, carried=None, **kw):
    t = types.SimpleNamespace(ladder=(None, None, False, None), path="/w", tip="a" * 40, session="finish · w",
                              state_dir="/w/claude", branch="b", runlog="/w/log", stop=ran, warm_ended=True,
                              limit_pick=("claude-b", None, "picked") if kw.get("road") == "limit" else None)
    a = argparse.Namespace(by=by, road=kw.get("road"), dry=True, queue=kw.get("queue"), merge=False, sent_from=None,
                           rule="C", session=None, job=None, priority=None, skip_login=kw.get("skip", []),
                           skip_until=kw.get("until"), skip_always=[])
    af.FORCE_CARRIED[0] = carried
    af.FORCE_SUSPENDED[0], af.FORCE_SUSPENDED_UNTIL[0], af.FORCE_RESUME[0] = (
        (None, None, False) if carried or a.queue else af.suspended_force(t, a, ran))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            af.start_here(t, a, None, by, "")
    except Seen as s:
        st = s.args[0]
        u = st.get("forced_off_until")
        return "%s/%s/%s/%s" % (st.get("account"), st.get("forced"), st.get("forced_off"),
                                "none" if u is None else ("future" if u > now else "past"))
    return "no record"
print("; ".join(["limit:" + record("lander", road="limit"),
                 "claimed-limit:" + record("lander", carried="claude-a", road="limit", queue="fleet:k"),
                 "chain-skip:" + record("chain", skip=["claude-a"], until=fut),
                 "carried:" + record("chain", carried="claude-a")]))
PY
)" "limit:claude-b/None/claude-a/future; claimed-limit:claude-b/None/claude-a/future; chain-skip:claude-b/None/claude-a/future; carried:claude-a/claude-a/None/none" \
  "  start_here records the suspended force with its lapse on the limit road, a claimed limit road and a chain skip"
check "$(python3 - "$B/autofinish-run" <<'PY'
import importlib.machinery, importlib.util, os, sys, types
sp = importlib.util.spec_from_loader("afr", importlib.machinery.SourceFileLoader("afr", sys.argv[1]))
af = importlib.util.module_from_spec(sp); sp.loader.exec_module(af)
af.common.regatta_root = lambda: None
os.environ.pop("AUTOFINISH_FORCED_LOGIN", None)
os.environ["CLAUDE_UNATTENDED"] = "1"   # the tick or a skipper's session relaunching: the carried force is no env's
af.FORCE_CARRIED[0] = "claude-a"
t = types.SimpleNamespace(branch="b", path="/w", window="finish · w", primary="/p")
cmd = af.start_cmd(t, "sid")
i = cmd.index("--account") if "--account" in cmd else -1
out = [" ".join(cmd[i:i + 3]) if i >= 0 else "none", str("forced" in af.OPTIONAL_KEYS and "forced" in af.STOP_KEYS),
       str(af.contract({"forced": "claude-a"}).get("forced"))]
af.FORCE_CARRIED[0] = None
out.append(str(af.forced_login()))
print("; ".join(out))
PY
)" "--account claude-a --force; True; claude-a; None" \
  "  the carried force reaches dispatch --start under an unattended caller, and the record keeps it (forced) for the next relaunch"
hasnt "$T/claude.calls" "Bash(true" "  no allow rule for the contract's check: a branch may change it unwatched since D1-A (2026-10-13)"
sed 's/.*--disallowedTools//' "$T/claude.calls" > "$T/denied"
has "$T/denied" "Bash(ssh:*) Bash(python3 scripts/deploy.py:*)" "  denied: dispatch's list…"
has "$T/denied" "Bash(gh pr merge:*)" "  …gh's writes among it (wharf's hooks/run_gh.py; runs-gh-reads, 2026-11-25)…"
check "$(grep -c -F 'Bash(gh:*)' "$T/denied")" "0" "  …never every gh call"
hasnt "$T/denied" "git push" "  …minus git push"
hasnt "$T/denied" "bin/pr" "  …and bin/pr (the ref guards judge them)"
grep -q '^CLAUDE_CODE_CHILD_SESSION=' "$T/claude.env"; check "$?" "1" "the caller's CLAUDE_CODE_* never reaches the session"
grep -q '^CLAUDE_CODE_SESSION_ID=caller' "$T/claude.env"; check "$?" "1" "  nor its session id"
grep -q '^CLAUDE_CONFIG_DIR=' "$T/claude.env"; check "$?" "1" "  CLAUDE_CONFIG_DIR=~/.claude is the default login: unset, or it runs logged out (bin/account's header)"
has "$AFLOG" "the caller's CLAUDE_CONFIG_DIR, kept: it has no /finish skill, and no account registry here" \
  "  a dir without the /finish skill is kept, as before, where no pick can answer (no registry here), and the log says so"
grep -q '^CLAUDE_UNATTENDED=dispatch$' "$T/claude.env"; check "$?" "0" "  CLAUDE_UNATTENDED is dispatch's"
grep -q '^CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1$' "$T/claude.env"; check "$?" "0" "  background tasks off: dispatch's foreground default reaches the /finish runner"

echo "no retry on the same tip"
: > "$T/claude.calls"
STUB_REPLY="$T/stop.txt" af > "$T/out" 2>&1; check "$?" "3" "a second start on the stopped tip is refused"
has "$T/out" "no retry on the same tip" "  saying why"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  and no session starts"
check "$(field session)" "$SID" "  the state still the stopped run's"
has "$AFLOG" " run repo $BR refused tip=${TIP:0:7}" "  logged"

if [ "${TEST_AUTOFINISH_START_ONLY:-}" = 1 ]; then
  [ "$fails" = 0 ] || { echo "$fails FAILED"; exit 1; }
  echo "startup cases: all ok"
  exit 0
fi

echo "a launch read back"
next_tip "fix the open items"; : > "$T/api.log"
printf 'merged #42: Pull Request successfully merged\nrollback: cd %s && git revert --no-edit aaa..bbb && GIT_PUSH_OK=1 git push origin main\n\n⛵ 🚢 ⚓ **Shipped:** %s — #42\n\nSAM, IT'"'"'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'"'"'T FORGOTTEN ANYTHING.\n' "$R" "$BR" > "$T/launch.txt"
echo '{"by":"sam","ts":0,"now":true}' > "$GD/claude/autofinish"
STUB_REPLY="$T/launch.txt" af --rule C --by override > "$T/out" 2>&1; check "$?" "0" "started on the new tip"
ended
check "$([ -e "$GD/claude/autofinish" ] && echo kept || echo gone)" "gone" "/autofinish's marker cleared once the run ended"
check "$(field outcome)" "launched" "launched"
check "$(field pr)" "42" "  as #42, read from the reply"
check "$(field gate)" "null" "  no gate"
hasnt "$T/api.log" '"POST"' "  no comment"
has "$CD/claude/autofinished" "launched $BR #42" "the autofinished line"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; e = common.autofinished(sys.argv[2])[-1]; print(e["outcome"] + ":" + e["branch"])' "$CORE" "$CD")" "launched:$BR" "  …which the hooks' reader parses (common.autofinished)"
has "$AFLOG" " run repo $BR launched pr=#42 " "the log: launched…"
has "$AFLOG" "rollback: cd $R && git revert" "  …with the rollback line"
check "$([ -f "$LOCK" ] && echo kept || echo gone)" "gone" "the lock released"

echo "an improvised ending is a stop, never a launch (R16)"
next_tip "more"; : > "$T/api.log"
printf 'All done, I think this is fine.\n' > "$T/vague.txt"
STUB_REPLY="$T/vague.txt" af > /dev/null 2>&1; ended
check "$(field outcome)" "stopped" "stopped"
check "$(field gate)" "no-landing" "  gate no-landing"
has "$T/api.log" "All done, I think this is fine." "  posted"

echo "an empty branch is a nothing-to-land stop, in either word (rename S4; the gate token keeps its word)"
for w in land launch; do
  next_tip "empty $w"; : > "$T/api.log"
  printf 'Nothing to %s: %s is empty (nothing committed)\n\nSAM, IT'"'"'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'"'"'T FORGOTTEN ANYTHING.\n' "$w" "$BR" > "$T/empty.txt"
  STUB_REPLY="$T/empty.txt" af > /dev/null 2>&1; ended
  check "$(field outcome)/$(field gate)" "stopped/nothing-to-land" "  'Nothing to $w': stopped/nothing-to-land"
done

echo "a ⚠ anywhere is a stop, whatever else the reply names (review, 2026-10-05)"
next_tip "stop naming a merge"; : > "$T/api.log"
printf 'Rebased onto origin/main.\n\n⚠ step 11 — rebase conflict after origin/main moved (merged #57 touched hooks/x.py)\nrollback: none needed — nothing was pushed\n\nSAM, THIS SESSION IS WAITING FOR YOU — the conflict, above\n' > "$T/stop57.txt"
STUB_REPLY="$T/stop57.txt" af > /dev/null 2>&1; ended
check "$(field outcome)/$(field gate)/$(field pr)" "stopped/G11/7" "a stop naming 'merged #57' and a rollback line: stopped at G11, on the branch's own PR"
check "$(tail -1 "$CD/claude/autofinished" | cut -d' ' -f2-4)" "stopped $BR G11" "  the autofinished line says stopped, never launched #57"
has "$T/api.log" "merged #57 touched hooks/x.py" "  and the stop is on the PR"
hasnt "$T/api.log" "**Do this now** — the fix round" "  a stop past the review (G11) carries no fix-round line"

echo "a review stop (G1r) hands its fix round on at the landing's priority, never a plain normal build (landing-fixes-in-run)"
next_tip "review stop"; : > "$T/api.log"
printf 'Ran the check: all pass.\n\n⚠ step 1 — the review found 2 real items, one a Reversible: no choice (D1 in the fix round brief)\n\nSAM, THIS SESSION IS WAITING FOR YOU — the choice, above\n' > "$T/g1r.txt"
STUB_REPLY="$T/g1r.txt" af > /dev/null 2>&1; ended
check "$(field outcome)/$(field gate)" "stopped/G1r" "a G1r stop whose run kept no review loop of its own (a plan refused, a principal route)"
hasnt "$T/api.log" "**Do this now** — the fix round" "  carries no fix-round line: there is no fix round to hand on"
next_tip "review stop, held"; : > "$T/api.log"
STUB_FINISH=held STUB_REPLY="$T/g1r.txt" af > /dev/null 2>&1; ended
check "$(field outcome)/$(field gate)/$(field priority)" "stopped/G1r/null" "a landing with no --priority whose own loop ended held stops at G1r; its state keeps no priority"
has "$T/api.log" "**Do this now** — the fix round, at the landing's priority (\`high\`" "  the PR comment's Do this now: the fix round at high, a finish's fix ahead of the builds"
# the line names the repo by its real path: a runner's TMPDIR is a link (/var -> /private/var), and the tool prints what pwd -P does
has "$T/api.log" "dispatch $BR --repo $(cd "$R" && pwd -P) --priority high" "  as one dispatch line naming the branch, the repo and the priority"
has "$T/api.log" "never a plain \`normal\` dispatch" "  saying why not normal"
next_tip "review stop, high"; : > "$T/api.log"
STUB_FINISH=cap STUB_REPLY="$T/g1r.txt" af --priority high > /dev/null 2>&1; ended
check "$(field gate)/$(field priority)" "G1r/high" "a landing started --priority high keeps it in its state"
has "$T/api.log" "--priority high" "  and its fix round goes at it"
python3 - "$B/autofinish-run" "$W" <<'EOF' > "$T/out"
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr", sys.argv[1]).load_module()
t = m.Tree(sys.argv[2])
for p in ("force", "high", None, "low"):
    print(m.fix_round_line(t, {"priority": p}).split("--priority ")[-1].split("`")[0])
EOF
check "$(tr '\n' ' ' < "$T/out")" "force high high high " "  fix_round_line: the landing's own force or high, else high"
python3 - "$B/autofinish-run" <<'EOF' > "$T/out"
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr", sys.argv[1]).load_module()
for t in ("merged #42: Pull Request successfully merged",
          "merged [regatta#700 (WIP: pr link lint)](https://github.com/o/regatta/pull/700): ok"):
    print(m.MERGED_RE.search(t).group(1))
EOF
check "$(tr '\n' ' ' < "$T/out")" "42 700 " "MERGED_RE reads pr merge's line in both forms: #N, and [repo#N (title)](url) since 2026-11-12"
next_tip "review stop, worded as the check"; : > "$T/api.log"
printf '⚠ step 1 — 2 real findings left at the round cap (3 rounds); the check is green\n\nSAM, THIS SESSION IS WAITING FOR YOU — the findings, above\n' > "$T/g1.txt"
STUB_FINISH=cap STUB_REPLY="$T/g1.txt" af > /dev/null 2>&1; ended
check "$(field gate)" "G1" "a capped loop whose stop names the check first reads G1"
has "$T/api.log" "**Do this now** — the fix round" "  and still hands its fix round on: its own loop ended cap (round 2's verifier)"

next_tip "review stop, fixed at the cap"; : > "$T/api.log"
STUB_FINISH=fixed-at-cap STUB_REPLY="$T/g1r.txt" af > /dev/null 2>&1; ended
check "$(field outcome)/$(field gate)" "stopped/G1r" "a G1r stop after a loop that ended fixed-at-cap (review-economy S2, D4-B)"
hasnt "$T/api.log" "**Do this now** — the fix round" "  carries no fix-round line: its narrow round's findings were fixed in the run"
cat > "$T/findings_left.py" <<'EOF'
import json, os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr", sys.argv[1]).load_module()
t = m.Tree(sys.argv[2])
f = os.path.join(t.state_dir, m.FINISH_LOOP)
out = []
for o in ("held", "cap", "fixed-at-cap", "clean"):
    with open(f, "w") as h:
        json.dump({"session": "s9", "phase": "finish", "outcome": o, "ended": 1}, h)
    out.append("%s=%s" % (o, m.findings_left(t, {"session": "s9"})))
os.remove(f)   # the cases after this one read the record the stub writes, or none
print(" ".join(out))
EOF
check "$(python3 "$T/findings_left.py" "$B/autofinish-run" "$W")" "held=True cap=True fixed-at-cap=False clean=False" \
  "  findings_left: held and cap alone, so G1r's fix round and lander round run for the held case"

echo "a launch whose number nobody read: no #None"
next_tip "launch, no number"; : > "$T/api.log"
printf '⛵ 🚢 ⚓ **Shipped:** %s — launched\n\nSAM, IT'"'"'S FINE — THIS SESSION IS REALLY DONE. YOU HAVEN'"'"'T FORGOTTEN ANYTHING.\n' "$BR" > "$T/launch-nonum.txt"
STUB_NO_MERGED=1 STUB_REPLY="$T/launch-nonum.txt" af > /dev/null 2>&1; ended
check "$(field outcome)/$(field pr)" "launched/null" "launched, no PR number read"
check "$(tail -1 "$CD/claude/autofinished" | cut -d' ' -f2-)" "launched $BR" "  the line ends at the branch: no #None"
# Either word (rename S3, 2026-10-19): the phrase comes from regatta's core, whose S3 half goes in apart
# from this repo's; each order must leave both checks green. Rename S8 (a week on) asserts the new word only.
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.autofinished_phrase(common.autofinished(sys.argv[2])[-1]))' "$CORE" "$CD" | sed 's/ landed as / launched as /')" \
      "$BR launched as #?" "  which the hooks' reader says as #? (rename S3: in the new word)"

echo "rename S2 (M7): an outcome in the word S4 writes is a launch to every check record() makes"
: > "$T/api.log"
python3 - "$B/autofinish-run" "$W" <<'EOF' > "$T/out" 2>&1
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr", sys.argv[1]).load_module()
t = m.Tree(sys.argv[2])
m.read_outcome = lambda t, sid, log_from: ("launched", 43, None, ["Shipped: #43"])
m.record(t, m.read_state(t), 0, 0, "a why a stop would carry", [])
EOF
check "$(field outcome)/$(field pr)/$(field gate)" "launched/43/null" "  the state: launched as #43, no gate"
hasnt "$T/api.log" '"POST"' "  no comment, as for launched"
check "$(tail -1 "$CD/claude/autofinished" | cut -d' ' -f2-)" "launched $BR #43" "  the autofinished line in its own word, the shape of landed's"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.autofinished_phrase(common.autofinished(sys.argv[2])[-1]))' "$CORE" "$CD" | sed 's/ landed as / launched as /')" \
      "$BR launched as #43" "  which the hooks' reader says in the new word (rename S3)"
has "$AFLOG" " run repo $BR launched pr=#43 " "  and the log's end line, which the door's RUN_LAUNCHED reads"

echo "a fake crash: claude exits at once, and dispatch itself dies"
next_tip "crash"; : > "$T/api.log"
STUB_RUN=crash af > /dev/null 2>&1; ended
check "$(field outcome)" "never-started" "claude crashed before a reply: never-started"
check "$([ -f "$LOCK" ] && echo kept || echo gone)" "gone" "  the lock released"
has "$T/api.log" "autofinish never started" "  said on the PR"
check "$(tail -1 "$CD/claude/autofinished" | cut -d' ' -f2-3)" "never-started $BR" "  the autofinished line: <iso> never-started <branch> <line>"
check "$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; e = common.autofinished(sys.argv[2])[-1]; print(e["outcome"] + ":" + e["branch"] + ":" + str(bool(e["detail"])))' "$CORE" "$CD")" \
      "never-started:$BR:True" "  …which the hooks' reader parses as never-started, with its line"
echo "memory past the host's limit: dispatch --start refuses before any session (bin/headroom)"
next_tip "no room"; : > "$T/api.log"
HEADROOM_SAMPLE="50 1 500" af > /dev/null 2>&1; ended
check "$(field outcome)/$(field gate)" "never-started/refused" "a launch on a host swapping past its limit: never-started at gate refused, as at the cap"
next_tip "start crash"; : > "$T/api.log"
cat > "$T/dispatch-crash" <<EOF
#!/bin/bash
echo "\$(ps -o pgid= -p \$\$ | tr -d ' ') \$PPID" > "$T/crash.who"
echo "dispatch: crashed" >&2; exit 137
EOF
chmod +x "$T/dispatch-crash"
AUTOFINISH_DISPATCH="$T/dispatch-crash" af > /dev/null 2>&1; ended
check "$([ -f "$LOCK" ] && echo kept || echo gone)" "gone" "dispatch crashed before any session: the lock released in finally"
check "$(field outcome)/$(field gate)" "never-started/refused" "  recorded as refused: never started"
check "$(wc -c < "$T/api.log" | tr -d ' ')" "0" "  nothing on the PR: nothing ran"
read -r PG WP < "$T/crash.who"
check "$([ "$PG" != "$(ps -o pgid= -p $$ | tr -d ' ')" ] && echo own || echo shared)" "own" "the waiter runs in its own process group (setsid), not the caller's"
AUTOFINISH_DISPATCH="$T/dispatch-crash" af > "$T/out" 2>&1; check "$?" "5" "a tip that never started may start again (and says dispatch refused it: exit 5)"
ended
# a record written before S1 of docs/wharf-rename-2026-10-16.md says `not-launched`: still read as refused
python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["gate"] = "not-launched"; json.dump(d, open(sys.argv[1], "w"))' "$STATE"
af --dry > "$T/out" 2>&1; check "$?" "0" "  an old record's gate not-launched reads as refused: the tip may start again"

echo "a fake SIGTERM end: the session ended by SIGTERM, leaving its lock behind (R29)"
next_tip "term"; : > "$T/claude.calls"
CP=$(STUB_RUN=busy DISPATCH_START_WAIT=20 start_stub); r=$?
check "$r" "0" "the busy stub and dispatch record are ready for this session"
[ -n "$CP" ] || exit 1
kill -TERM "$CP"
ended
check "$([ -f "$LOCK" ] && echo kept || echo gone)" "gone" "the lock the dead session left is gone after the end"
check "$(field outcome)" "never-started" "  no reply: never-started"
has "$HOME/Library/Logs/claude-weekly/$AUTOFINISH_DAY-dispatch-finish-demo.log" "claude exited by itself" "  the watcher saw claude go"

echo "the waiter itself ended by SIGTERM: finally still runs"
next_tip "waiter"
cat > "$T/dispatch-hang" <<EOF
#!/bin/bash
echo \$PPID > "$T/hang.waiter"; exec sleep 60
EOF
chmod +x "$T/dispatch-hang"
AUTOFINISH_VERDICT_S=2 AUTOFINISH_DISPATCH="$T/dispatch-hang" af > /dev/null 2>&1
for _ in $(seq 1 50); do [ -s "$T/hang.waiter" ] && break; sleep 0.2; done
check "$([ -f "$LOCK" ] && echo held || echo free)" "held" "the lock is held while the run goes"
kill -TERM "$(cat "$T/hang.waiter")"
ended
check "$([ -f "$LOCK" ] && echo kept || echo gone)" "gone" "the waiter's SIGTERM: the lock released in finally"
has "$AFLOG" "the waiter ended: signal 143" "  and the log says why"
next_tip "waiter, live"; : > "$T/claude.calls"
# Readiness, not a flat sleep or a process-name match: on a loaded runner the stub can still be
# starting then, and the suite's usual two-second start deadline can end it before this SIGTERM.
# Exercise that ordering with a startup longer than both old waits; hang cases keep their short deadline.
CP=$(STUB_RUN=busy STUB_MARK=1 STUB_READY_DELAY=3 DISPATCH_START_WAIT=20 start_stub); r=$?
check "$r" "0" "the delayed busy stub and dispatch record are ready for this session"
[ -n "$CP" ] || exit 1
# the waiter: its pid in autofinish-waiter.json (an exec'd `autofinish-run waiter` since waiter-fork-crash,
# 2026-11-03: no process keeps the runner's own command line)
# this run's file, never the last case's: its session is the one the run's state names
WSID=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["session"])' "$GD/claude/autofinish.json" 2>/dev/null)
for _ in $(seq 1 50); do
  python3 -c 'import json, sys; sys.exit(json.load(open(sys.argv[1])).get("session") != sys.argv[2])' \
    "$GD/claude/autofinish-waiter.json" "$WSID" 2>/dev/null && break; sleep 0.2
done
WPID=$(python3 -c 'import json, sys; w = json.load(open(sys.argv[1])); print(w["pid"] if w.get("session") == sys.argv[2] else "")' \
       "$GD/claude/autofinish-waiter.json" "$WSID" 2>/dev/null)
check "$(ps -o args= -p "$WPID" | grep -c 'autofinish-run waiter')" "1" "the waiter runs as an exec'd \`autofinish-run waiter\`"
check "$([ -f "$GD/claude/finishing" ] && echo set || echo unset)" "set" "a /finish under way (its finishing marker set)…"
kill -TERM "$WPID"
ended
for _ in $(seq 1 25); do kill -0 "$CP" 2>/dev/null || break; sleep 0.1; done   # a poll, not a flat 0.5 s: the check decides
kill -0 "$CP" 2>/dev/null; check "$?" "1" "  …whose waiter is ended: its session is ended first"
check "$([ -f "$LOCK" ] && echo kept || echo gone)" "gone" "  then the lock released"
check "$([ -f "$GD/claude/finishing" ] && echo kept || echo gone)" "gone" "  and the finishing marker removed"
python3 - "$LOGS/run-seed-runs" "$WSID" > "$T/end.reason" <<'PY'
import json, pathlib, sys
for path in pathlib.Path(sys.argv[1]).glob("*.json"):
    rec = json.loads(path.read_text())
    if rec.get("session") == sys.argv[2]:
        print(rec.get("end_reason"))
PY
check "$(cat "$T/end.reason")" "ended with its autofinish waiter" "  this session's dispatch record says why it ended"
# waiter-end-lock (2026-12-24): the watcher's locked write reads the record, works, then saves its copy. The waiter's
# mark waits for it; written in between, it was lost and the end read "claude exited by itself" (two landings red in one evening)
check "$(python3 - "$B/autofinish-run" "$T/lock.json" <<'PY' 2>&1
import importlib.machinery, importlib.util, json, sys, threading, time
def load_file(name, path):
    ld = importlib.machinery.SourceFileLoader(name, path)
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, ld))
    ld.exec_module(m)
    return m
afr, path = load_file("afr_lock", sys.argv[1]), sys.argv[2]
rc = afr.load_bin("dispatch-rc")
json.dump({"session": "s-lock"}, open(path, "w"))
rc.same, rc.end_session, rc.finish = (lambda st: True), (lambda st, **k: True), (lambda *a, **k: None)
afr.load_bin, afr.run_record = (lambda name: rc), (lambda sid: (path, None))
held = threading.Event()
def watcher():
    with rc.record_lock(path):
        cur = rc.load(path)
        held.set()
        time.sleep(1)
        cur["attempt"] = "confirmed"
        rc.save(path, cur)
t = threading.Thread(target=watcher)
t.start()
held.wait(10)
live = afr.end_live_run("s-lock")
t.join()
cur = rc.load(path)
print(live, cur.get("ending"), cur.get("attempt"))
# the run ends its own way while the waiter waits on the lock: the waiter neither marks it nor ends it
json.dump({"session": "s-lock"}, open(path, "w"))
held.clear()
def own_end():
    with rc.record_lock(path):
        cur = rc.load(path)
        held.set()
        time.sleep(1)
        cur.update(ended=1, end_reason="claude exited by itself")
        rc.save(path, cur)
t = threading.Thread(target=own_end)
t.start()
held.wait(10)
live = afr.end_live_run("s-lock")
t.join()
cur = rc.load(path)
print(live, cur.get("ending"), cur.get("end_reason"))
PY
)" "True ended with its autofinish waiter confirmed
False None claude exited by itself" "  a write the watcher has under way keeps the waiter's reason, and its own; a run that ended meanwhile gets no mark"
# the other way round: the watcher's first save (its pid) waits for a write under way, and neither drops the other's
check "$(python3 - "$B/dispatch-rc" "$T/lock-watch.json" <<'PY' 2>&1
import importlib.machinery, importlib.util, json, os, sys, threading, time
ld = importlib.machinery.SourceFileLoader("rc_lock", sys.argv[1])
rc = importlib.util.module_from_spec(importlib.util.spec_from_loader("rc_lock", ld))
ld.exec_module(rc)
path = sys.argv[2]
json.dump({"session": "s-lock"}, open(path, "w"))
class Saved(Exception):
    pass
def stop_here(**k):
    raise Saved   # the first step after the save: the watch itself never starts
rc.proc_start_settled, rc.publish_slots = (lambda pid: "start"), stop_here
held = threading.Event()
def ender():
    with rc.record_lock(path):
        cur = rc.load(path)
        held.set()
        time.sleep(1)
        cur["ending"] = "ended by hand"
        rc.save(path, cur)
t = threading.Thread(target=ender)
t.start()
held.wait(10)
try:
    rc.watch(path)
except Saved:
    pass
t.join()
cur = rc.load(path)
print(cur.get("ending"), cur.get("watcher") == os.getpid())
PY
)" "ended by hand True" "  the watcher's first save and a write under way both keep their marks"

echo "a lock held by a session at work is never taken (review, 2026-10-05)"
next_tip "locks"
# Slow runs can spend more than five minutes on these dry starts. Keep the holder
# alive for the group, with an hour bound and cleanup both here and on early exit.
sleep 3600 & HOLDER=$!; trap 'kill $HOLDER 2>/dev/null; rm -rf "$T"' EXIT
H=4f1e0000-0000-4000-8000-000000000000
mkdir -p "$HOME/.claude/sessions"
holder() { # holder <status> <seen-ago-s> [handover]: session H live in the registry with that status, and owning the lock
  echo "{\"pid\": $HOLDER, \"sessionId\": \"$H\", \"cwd\": \"$W\", \"status\": \"$1\"}" > "$HOME/.claude/sessions/holder.json"
  echo "{\"session\": \"$H\", \"branch\": \"$BR\", \"seen\": $(( $(date +%s) - $2 ))${3:+, \"handover\": $(date +%s)}}" > "$LOCK"; }
holder shell 60
af --dry > "$T/out" 2>&1; check "$?" "3" "the lock's session is live with a background shell (the Session-tab waiter): refused"
has "$T/out" "live and shell" "  saying so"
holder shell 60 handover
af --dry > "$T/out" 2>&1; check "$?" "0" "  the same lock marked handover (wharf settled the block): the dry run starts"
af --dry --by typed --session caller-0000-4000-8000-000000000000 > /dev/null 2>&1; check "$?" "0" "  a typed hand-off may take a handed-over lock too"
holder busy 60 handover
af --dry > "$T/out" 2>&1; check "$?" "3" "  handed over but busy (its last turn still running): refused"
holder busy 60
af --dry > "$T/out" 2>&1; check "$?" "3" "the lock's session is live and busy: refused, whoever calls (the sweep here)"
has "$T/out" "held by session ${H:0:8}, live and busy" "  saying whose and why"
htr() { # htr <cwd> [path]: H's transcript, its newest entry at that cwd; with a path, a tool call naming it just now
  mkdir -p "$CLAUDE_CONFIG_DIR/projects/fixture"
  printf '{"type": "user", "cwd": "%s", "message": {"role": "user", "content": "go on"}}\n' "$1" > "$CLAUDE_CONFIG_DIR/projects/fixture/$H.jsonl"
  [ -z "${2:-}" ] || printf '{"type": "assistant", "cwd": "%s", "timestamp": "%s", "message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Bash", "input": {"command": "check %s"}}]}}\n' \
    "$1" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$2" >> "$CLAUDE_CONFIG_DIR/projects/fixture/$H.jsonl"; }
htr "$T/elsewhere"; holder busy 2700
af --dry > /dev/null 2>&1; check "$?" "0" "busy, but gone to other work (its transcript outside, no write here for 45 min): taken (overhead-roi S1's 4 h, 2026-11-19)"
holder busy 600
af --dry > "$T/out" 2>&1; check "$?" "3" "  gone, but it wrote here 10 min ago (a background subagent under its id): refused"
holder shell 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  gone, but shell (a background command, maybe in this worktree, writes no clock): refused"
htr "$T/elsewhere" "$W"; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  its cwd outside, but a tool call just named the worktree (work on it by path): refused"
htr "$T/elsewhere" "~acct-a/elsewhere/${W#"$R"/}/docs"; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  …named home-relative (~acct-a/…, its last three parts match any spelling): refused"
htr "$T/elsewhere" "$W-2"; holder busy 2700
af --dry > /dev/null 2>&1; check "$?" "0" "  …a sibling worktree named alike (demo-2) is not this one: taken"
# htc <min> <kind>: H's transcript, its cwd outside at the end, one call naming $W <min> minutes old — kind: yes (its
# result then), no (none yet), bg (run_in_background, no end), bg-ended (its end 45 min ago, as the CLI queues it: an
# attachment), moved (a foreground call the CLI moved to the background, no end), late (its result 1 min ago), inside
# (a relative background call made from inside $W, no end), prompt (no call: a user prompt naming $W just now), blob (yes,
# then the CLI's stampless api-request-blob copies of the call and its result), stopped (inside, then a TaskStop of its
# task 45 min ago), queued (no call: a prompt naming $W typed mid-turn, queued as an attachment, just now), quoted (yes,
# its output quoting the CLI's background words), monitor (a Monitor naming $W, no end), async (an Agent briefed with $W
# that the CLI launched async, no end), stall (inside, then a status-less notice naming its task), unconfirmed (inside,
# then a TaskStop the CLI could not confirm), sibling (no result yet: a `cd ../<topic>` from a sibling worktree),
# period (no call: a queued prompt naming $W at a sentence's end), interim (async, then an interim `completed` for an agent
# that "is waiting on" its own work), async-ended (async, then its final notice), quoted-note (monitor, then a finished
# `git log` whose output quotes a final notice for its task), two-blocks (inside, then one queued row holding its
# status-less notice beside another task's final one), sync-agent (an Agent briefed with $W that ran in the foreground
# and finished: its result carries an agentId)
htc() {
  python3 "$T/htc.py" "$CLAUDE_CONFIG_DIR/projects/fixture/$H.jsonl" "$T/elsewhere" "$W" "$1" "$2"; }
cat > "$T/htc.py" <<'PY'
import datetime, json, sys, time
p, cwd, w, mins, kind = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), sys.argv[5]
st = lambda m: datetime.datetime.fromtimestamp(time.time() - 60 * m, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
at = w if kind == "inside" else cwd
inp = {"command": "bash tests/check.sh" if kind == "inside" else "bash " + w + "/tests/check.sh"}
if kind in ("stopped", "stall", "unconfirmed"):
    at, inp = w, {"command": "bash tests/check.sh"}
if kind == "sibling":
    at, inp = w + "-2", {"command": "cd ../" + w.rsplit("/", 1)[1] + " && bash tests/check.sh"}
if kind in ("interim", "async-ended", "sync-agent"):
    kind, sub = ("sync" if kind == "sync-agent" else "async"), kind
elif kind in ("quoted-note", "two-blocks"):
    kind, sub = ("monitor" if kind == "quoted-note" else "inside"), kind
else:
    sub = kind
if kind == "inside":
    at, inp = w, {"command": "bash tests/check.sh"}
name = {"monitor": "Monitor", "async": "Agent", "sync": "Agent"}.get(kind, "Bash")
if kind == "monitor":
    inp = {"command": "tail -f " + w + "/log", "persistent": True}
if kind in ("async", "sync"):
    inp = {"prompt": "Review the worktree " + w + ", base main"}
if kind in ("bg", "bg-ended", "inside", "stopped", "stall", "unconfirmed"):
    inp["run_in_background"] = True
rows = []
if kind not in ("prompt", "queued", "period"):
    rows.append({"type": "assistant", "cwd": at, "timestamp": st(mins), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "tu1", "name": name, "input": inp}]}})
if kind not in ("no", "prompt", "queued", "sibling", "period"):
    text = {"monitor": "Monitor started (task bm4q8r2xz, persistent — runs until TaskStop or session end)",
            "async": "Async agent launched successfully.", "sync": "Review done: no findings.",
            "moved": "Command did not complete within its 120s timeout and was moved to the background (ID: bk7f3a9zq)",
            "quoted": "1036:BG words: moved to the background, running in background"}.get(
        kind, "Command running in background with ID: bk7f3a9zq" if "run_in_background" in inp else "ok")
    r = {"type": "user", "cwd": at, "timestamp": st(1 if kind == "late" else mins),
         "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "tu1", "content": text}]}}
    if text.startswith("Command"):
        r["toolUseResult"] = {"backgroundTaskId": "bk7f3a9zq"}
    if kind == "monitor":
        r["toolUseResult"] = {"taskId": "bm4q8r2xz", "persistent": True, "timeoutMs": 0}
    if kind == "async":
        r["toolUseResult"] = {"status": "async_launched", "agentId": "a9f8e7d6c5"}
    if kind == "sync":
        r["toolUseResult"] = {"status": "completed", "agentId": "a9f8e7d6c5"}
    rows.append(r)
note = lambda tid, rest: "<task-notification><task-id>" + tid + "</task-id>" + rest + "</task-notification>"
if sub in ("interim", "async-ended"):
    rows.append({"type": "attachment", "timestamp": st(45), "attachment": {"type": "queued_command", "prompt": note(
        "a9f8e7d6c5", "<status>completed</status><summary>Agent \"Review\" " + (
            "is waiting on its own background work" if sub == "interim" else "completed") + "</summary>")}})
if sub == "quoted-note":
    rows.append({"type": "assistant", "cwd": cwd, "timestamp": st(45), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "tu3", "name": "Bash", "input": {"command": "git log -3"}}]}})
    rows.append({"type": "user", "cwd": cwd, "timestamp": st(45), "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "tu3", "content": "Prompts (oldest first):\n> " + note(
            "bm4q8r2xz", "<status>completed</status>")}]}})
if sub == "two-blocks":
    rows.append({"type": "attachment", "timestamp": st(45), "attachment": {"type": "queued_command", "prompt":
        note("bk7f3a9zq", "<summary>new output</summary>") + "\n" + note("bq0ther99", "<status>completed</status>")}})
if kind == "blob":
    rows += [{"type": "api-request-blob", "message": dict(x["message"])} for x in list(rows)]
if kind == "stopped":
    rows.append({"type": "assistant", "cwd": at, "timestamp": st(45), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "tu2", "name": "TaskStop", "input": {"task_id": "bk7f3a9zq"}}]}})
    rows.append({"type": "user", "cwd": at, "timestamp": st(45), "toolUseResult": {"task_id": "bk7f3a9zq", "task_type": "local_bash"},
                 "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "tu2",
                 "content": "Successfully stopped task: bk7f3a9zq (bash tests/check.sh)"}]}})
if kind == "stall":
    rows.append({"type": "attachment", "timestamp": st(45), "attachment": {"type": "queued_command", "prompt":
        "<task-notification><task-id>bk7f3a9zq</task-id><tool-use-id>tu1</tool-use-id><summary>appears to be waiting for interactive input</summary></task-notification>"}})
if kind == "unconfirmed":
    rows.append({"type": "assistant", "cwd": at, "timestamp": st(45), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "tu2", "name": "TaskStop", "input": {"task_id": "bk7f3a9zq"}}]}})
    rows.append({"type": "user", "cwd": at, "timestamp": st(45), "toolUseResult": {"task_id": "bk7f3a9zq", "task_type": "local_bash"},
                 "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "tu2",
                 "content": "Task bk7f3a9zq may still be running: the machine that runs it did not confirm the stop"}]}})
if kind == "period":
    rows.append({"type": "attachment", "timestamp": st(1), "attachment": {"type": "queued_command", "prompt": "now finish " + w + "."}})
if kind == "queued":
    rows.append({"type": "attachment", "timestamp": st(1), "attachment": {"type": "queued_command", "prompt": "now finish " + w}})
if kind == "bg-ended":
    rows.append({"type": "attachment", "timestamp": st(45), "attachment": {"type": "queued_command", "prompt":
        "<task-notification><task-id>bk7f3a9zq</task-id><tool-use-id>tu1</tool-use-id><status>completed</status></task-notification>"}})
rows.append({"type": "user", "cwd": cwd, "timestamp": st(1 if kind == "prompt" else 2), "message": {"role": "user",
             "content": "land " + w if kind == "prompt" else "go on"}})
open(p, "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
htc 50 yes; holder busy 2700
af --dry > /dev/null 2>&1; check "$?" "0" "  a call naming it 50 min ago, finished: taken"
htc 50 no; holder waiting 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a call naming it 50 min ago with no result yet (a permission prompt still open): refused"
htc 50 bg; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a background call naming it 50 min ago whose task never reported its end: refused"
htc 60 bg-ended; holder busy 2700
af --dry > /dev/null 2>&1; check "$?" "0" "  …and once its task-notification came, queued as an attachment 45 min ago: taken"
htc 50 moved; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a foreground call the CLI moved to the background, no end yet: refused (the round-3 review, 2026-11-21)"
htc 50 late; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a call naming it 50 min ago whose result came 1 min ago: refused (recent by its result)"
htc 60 inside; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a relative background call made from inside it, no end yet, then a cd out: refused"
htc 0 prompt; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a prompt naming it a minute ago, no call yet: refused"
htc 50 blob; holder busy 2700
af --dry > /dev/null 2>&1; check "$?" "0" "  …a finished call 50 min old beside the CLI's stampless api-request-blob copies: taken (the landing review, 2026-11-21)"
htc 60 stopped; holder busy 2700
af --dry > /dev/null 2>&1; check "$?" "0" "  a background call made from inside it whose task was stopped (TaskStop) 45 min ago: taken"
htc 0 queued; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a prompt naming it typed mid-turn (a queued_command attachment) a minute ago: refused"
htc 50 quoted; holder busy 2700
af --dry > /dev/null 2>&1; check "$?" "0" "  a finished call 50 min old whose output quotes the CLI's background words: taken"
htc 60 monitor; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a Monitor naming it 60 min ago, never stopped: refused (round 2 of the landing review, 2026-11-21)"
htc 60 async; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  an Agent briefed with it that the CLI launched async 60 min ago, no end: refused"
htc 60 stall; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a background call from inside it whose only notice is a status-less stall: refused"
htc 300 unconfirmed; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  …and one whose TaskStop the CLI could not confirm: refused"
htc 50 sibling; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a call from a sibling worktree naming it as ../<topic>, no result yet: refused"
htc 0 period; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a queued prompt naming it at a sentence's end (a closing period): refused"
htc 60 interim; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  an async Agent whose only notice is an interim completed (is waiting on its own work): refused (the landing review, 2026-11-22)"
htc 60 async-ended; holder busy 2700
af --dry > /dev/null 2>&1; check "$?" "0" "  …and once its final notice came, 45 min ago: taken"
htc 60 quoted-note; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a Monitor whose final notice only a tool's output quotes (a git log): refused"
htc 60 two-blocks; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  a background task whose status-less notice shares a row with another task's final one: refused"
htc 50 sync-agent; holder busy 2700
af --dry > /dev/null 2>&1; check "$?" "0" "  an Agent briefed with it that ran in the foreground and finished 50 min ago (its agentId no background): taken"
htr "$W/sub"; holder busy 2700
af --dry > "$T/out" 2>&1; check "$?" "3" "  its transcript inside the worktree: refused, however old the write"
rm -f "$CLAUDE_CONFIG_DIR/projects/fixture/$H.jsonl"
af --dry > "$T/out" 2>&1; check "$?" "3" "  no transcript to read: refused (an unknown cwd is never gone)"
holder waiting 60
af --dry > "$T/out" 2>&1; check "$?" "3" "  live and waiting on a dialog: refused too"
has "$T/out" "live and waiting" "    (the live-session rule, not the typed one)"
holder idle 60
af --dry > /dev/null 2>&1; check "$?" "0" "live and idle: the sweep may take it (the panel is told at its next prompt)"
af --dry --by typed --session caller-0000-4000-8000-000000000000 > "$T/out" 2>&1; check "$?" "3" "  a typed hand-off may not: the lock is another session's, unexpired"
has "$T/out" "not the one that typed /finish" "  saying so"
af --dry --by typed --session "$H" > /dev/null 2>&1; check "$?" "0" "  the caller's own lock is no refusal"
rm "$HOME/.claude/sessions/holder.json"; holder idle 60; rm "$HOME/.claude/sessions/holder.json"
af --dry --by typed --session caller-0000-4000-8000-000000000000 > /dev/null 2>&1; check "$?" "3" "  a dead holder's unexpired lock still refuses a typed hand-off"
holder idle 7300; rm "$HOME/.claude/sessions/holder.json"
af --dry --by typed --session caller-0000-4000-8000-000000000000 > /dev/null 2>&1; check "$?" "0" "  an expired one does not"
rm -f "$LOCK"
kill "$HOLDER" 2>/dev/null
wait "$HOLDER" 2>/dev/null
trap 'rm -rf "$T"' EXIT

echo "one start at a time: autofinish.json.lock (O_EXCL), around the refusals and the writes"
SL="$GD/claude/autofinish.json.lock"
cp "$STATE" "$T/state.before"; : > "$T/claude.calls"
echo 99999 > "$SL"
af > "$T/out" 2>&1; check "$?" "3" "a start lock another start holds: refused"
has "$T/out" "another start on this worktree is under way" "  saying so"
check "$(cmp -s "$STATE" "$T/state.before" && echo same || echo changed):$(wc -c < "$T/claude.calls" | tr -d ' ')" "same:0" "  nothing written, nothing started"
check "$([ -f "$SL" ] && echo kept || echo gone)" "kept" "  and the holder's lock left alone"
python3 -c 'import os,sys,time; t=time.time()-180; os.utime(sys.argv[1], (t,t))' "$SL"
STUB_REPLY="$T/stop.txt" af > /dev/null 2>&1; check "$?" "0" "a start lock older than 2 min is a start that died: taken over"
ended
check "$([ -f "$SL" ] && echo kept || echo gone)" "gone" "  and freed once the start returned"

echo "a detach that fails gives the lock back (review, 2026-10-05)"
next_tip "detach fails"
printf '{"session": "panel-0000-4000-8000-000000000000", "branch": "%s", "seen": 1}' "$BR" > "$LOCK"; cp "$LOCK" "$T/lock.before"
python3 - "$B/autofinish-run" "$W" <<'EOF' > "$T/out" 2>&1
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_run", sys.argv[1]).load_module()
def no_fork(*_):
    raise OSError("fork: resource temporarily unavailable")
m.detach = no_fork
print("rc=%s" % m.main([sys.argv[2], "--rule", "A", "--by", "sweep"]))
EOF
has "$T/out" "rc=1" "the detach failed: exit 1"
check "$(cmp -s "$LOCK" "$T/lock.before" && echo restored || echo changed)" "restored" "  the previous lock restored, byte for byte"
check "$(field outcome)/$(field gate)" "never-started/refused" "  the state ended never-started at refused: nothing ran"
check "$([ -f "$SL" ] && echo kept || echo gone)" "gone" "  the start lock freed"
check "$(rcpt 2 end_tip)" "attempt failed:detach:waiter 1 $(git -C "$W" rev-parse HEAD)" "  its receipts: a try that never ran, once"
af --dry > /dev/null 2>&1; check "$?" "0" "  and that tip may start again"
rm -f "$LOCK"
python3 - "$B/autofinish-run" "$W" <<'EOF' > /dev/null 2>&1
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_run", sys.argv[1]).load_module()
def no_fork(*_):
    raise OSError("fork failed")
m.detach = no_fork
m.main([sys.argv[2], "--rule", "A", "--by", "sweep"])
EOF
check "$([ -f "$LOCK" ] && echo kept || echo gone)" "gone" "  with no lock before it, ours is removed"

echo "the waiter is a fresh interpreter: a parent that resolved names first still gets its end (waiter-fork-crash, 2026-11-03)"
# macOS: once a process has called getaddrinfo, a forked child's next one may die in Apple's Network framework
# (SIGSEGV; fourteen waiters on the laptop died so, 2026-11-01/03, detach()'s docstring). The race is not
# deterministic, so the case proves both halves: the waiter's own GitHub call (the stop's comment, through a
# stub that resolves names in the waiter's process) runs in a process exec'd as `autofinish-run waiter`, and the
# run records its end. Offline, the resolves fail with an error, which is no crash either.
next_tip "a parent that resolved names"; : > "$T/api.log"; rm -f "$T/gai.log" "$T/claude.env"
RL="$LOGS/$AUTOFINISH_DAY-dispatch-finish-demo.log"; RL0=$(wc -c < "$RL" 2>/dev/null || echo 0)   # the day's log: earlier cases wrote it too
cat > "$T/api_stub_gai.py" <<'EOF'
import importlib.util, json, os, socket, sys
_spec = importlib.util.spec_from_file_location("api_stub_base", os.environ["STUB_API_BASE"])
_base = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_base)
def api(method, path, body=None, tok=None, timeout=15):
    said = []
    for host in ("localhost", "github.com", "api.github.com"):
        try:
            socket.getaddrinfo(host, 443); said.append("ok")
        except OSError as e:
            said.append(type(e).__name__)
    with open(os.environ["STUB_GAI_LOG"], "a") as f:
        f.write(json.dumps({"argv": sys.argv[1:], "spec": os.environ.get("AUTOFINISH_WAITER_SPEC") is not None, "gai": said}) + "\n")
    return _base.api(method, path, body, tok, timeout)
EOF
STUB_REPLY="$T/stop.txt" AUTOFINISH_API_STUB="$T/api_stub_gai.py" STUB_API_BASE="$T/api_stub.py" STUB_GAI_LOG="$T/gai.log" \
  CLAUDE_CODE_CHILD_SESSION=1 CLAUDE_CODE_SESSION_ID=caller python3 - "$B/autofinish-run" "$W" <<'EOF' > "$T/out" 2>&1
import socket, sys, urllib.request
from importlib.machinery import SourceFileLoader
for host in ("localhost", "github.com", "api.github.com"):
    try:
        socket.getaddrinfo(host, 443)
    except OSError:
        pass
try:   # what the night's callers did before their detach: an HTTPS call, which loads the Network framework
    urllib.request.urlopen("https://api.github.com/zen", timeout=5).read()
except Exception:
    pass
m = SourceFileLoader("autofinish_run", sys.argv[1]).load_module()
print("rc=%s" % m.main([sys.argv[2], "--rule", "A", "--by", "sweep"]))
EOF
has "$T/out" "rc=0" "a caller that resolved names and called GitHub first: started"
ended; check "$(field outcome)/$(field gate)" "stopped/G4" "  the waiter recorded the run's end"
has "$T/api.log" '"method": "POST"' "  its comment went through GitHub's stand-in, from the waiter"
check "$(python3 -c 'import json, sys; print(sorted({" ".join(json.loads(l)["argv"]) for l in open(sys.argv[1])}))' "$T/gai.log" 2>&1)" "['waiter']" \
      "  every GitHub call of the run ran in the waiter, a process exec'd as \`autofinish-run waiter\`"
check "$(python3 -c 'import json, sys; print({json.loads(l)["spec"] for l in open(sys.argv[1])})' "$T/gai.log" 2>&1)" "{False}" \
      "  its spec left the environment before the waiter ran"
check "$([ -f "$T/claude.env" ] && echo ran || echo missing)" "ran" "  claude ran for this case"
hasnt "$T/claude.env" "AUTOFINISH_WAITER_" "  nor its spec or ready fd reached claude's"
check "$(python3 -c 'import json, sys; print(all(set(json.loads(l)["gai"]) <= {"ok", "gaierror"} for l in open(sys.argv[1])))' "$T/gai.log" 2>&1)" "True" \
      "  and the waiter's own getaddrinfo calls came back (an answer, or an error offline)"
tail -c +$((RL0 + 1)) "$RL" > "$T/rl.new"
has "$T/rl.new" "autofinish-run: bundle " "  its log line written, by this run"
python3 - "$B/autofinish-run" "$W" "$T/gone.log" <<'EOF' > "$T/out" 2>&1
import os, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_run", sys.argv[1]).load_module()
t = m.Tree(sys.argv[2])
PY = sys.executable   # m.sys is this sys: the cases below change it, so the real one is kept here
cases = (("a waiter not in WAITERS", lambda: m.detach("print", t, (), sys.argv[3])),
         ("a spec that will not encode", lambda: (setattr(m.sys, "executable", "x\ud83d"),   # a lone surrogate:
                                                 m.detach("wait_for_end", t, ({}, []), sys.argv[3]))),   # no exec encodes it
         ("no interpreter named", lambda: (setattr(m.sys, "executable", ""),
                                           m.detach("wait_for_end", t, ({}, []), sys.argv[3]))),
         ("an interpreter that is gone", lambda: (setattr(m.sys, "executable", "/nonexistent/python3"),
                                                 m.detach("wait_for_end", t, ({}, []), sys.argv[3]))),
         ("a waiter that dies at its start", lambda: (setattr(m.sys, "executable", PY),
                                                     m.detach("wait_for_end", t, ({},), sys.argv[3]))))
for name, fix in cases:
    try:
        fix()
        print(name, "detached")
    except OSError as e:
        print(name, "OSError:", e)
EOF
has "$T/out" "a waiter not in WAITERS OSError: no such waiter: print" "detach names its waiter from WAITERS, never any function"
has "$T/out" "a spec that will not encode OSError: the waiter's spec does not encode" "  a spec no exec could carry: the caller's OSError"
has "$T/out" "no interpreter named OSError: no interpreter to exec the waiter with" "  no sys.executable: the caller's OSError"
has "$T/out" "an interpreter that is gone OSError: [Errno 2] the waiter's exec failed: No such file or directory" \
    "  an exec that fails is the caller's OSError (its callers give the lock back), never a silent grandchild"
has "$T/out" "a waiter that dies at its start OSError: the waiter died at its start" \
    "  a waiter whose arguments do not bind says no ok: the caller's OSError, not a lock held for 10 min"
has "$T/gone.log" "TypeError" "  and its traceback is in the run's log"

echo "the login: picked at start from the account pool (work-account E5, 2026-10-08)"
ln -s "$T" "$HOME/projects"   # bin/account names a repo by its path under ~/projects: $T/repo is "repo"
mkdir -p "$HOME/.acct-c"
# each login dir holds the /finish skill: a landing's pick skips one without it, and a kept dir without it is picked off
for d in "$HOME/.acct-c" "$HOME/.claude"; do mkdir -p "$d/skills/finish"; : > "$d/skills/finish/SKILL.md"; done
# pool <repos acct-a's tenant holds, off acct-c> <acct-c 5h> <acct-a 5h>: both rows read just now, so no probe runs
# (a deny list on acct-c until deny-drift, 2026-11-03: tenancy routes, nothing bans)
pool() {
  python3 - "$T/accounts.json" "$HOME" "$@" <<'EOF'
import json, os, sys, time
f, home, held, i5, d5 = sys.argv[1], sys.argv[2], json.loads(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
reg = {"accounts": [
    {"label": "acct-c", "home": home + "/.acct-c", "rules": {"window_max": 50}},
    {"label": "acct-a", "home": home + "/.claude", "primary": True, "rules": {"window_max": 50}}]}
if held:
    reg["accounts"][1]["tenant"] = "own"
    reg["tenants"] = {"own": {"repos": held}}
json.dump(reg, open(f, "w"))
now = time.time()
# each home signed in (lighthouse's login guard: account never picks a home with no login), by uuid alone: the
# logins file describes no row, so no e-mail is compared and the primary is judged as before
for d in (home + "/.acct-c", home + "/.claude"):
    cj = home + "/.claude.json" if d == home + "/.claude" else d + "/.claude.json"
    try:   # merged in: the file keeps what trust-projects wrote there
        cur = json.load(open(cj))
    except (OSError, ValueError):
        cur = {}
    cur = cur if isinstance(cur, dict) else {}
    cur["oauthAccount"] = {"accountUuid": "u-" + d.rsplit("/", 1)[1].strip(".")}
    # and the suite's repo trusted there, its external-imports dialog answered: with no .claude.json, dispatch-rc's
    # `trusted` read "can't tell" as trusted
    repo = os.path.join(os.path.dirname(home), "repo")
    for r in {repo, os.path.realpath(repo)}:
        cur.setdefault("projects", {}).setdefault(r, {}).update(
            {"hasTrustDialogAccepted": True, "hasClaudeMdExternalIncludesWarningShown": True})
    json.dump(cur, open(cj, "w"))
    json.dump({"claudeAiOauth": {"accessToken": "t"}}, open(d + "/.credentials.json", "w"))
for d, fh in ((home + "/.acct-c", i5), (home + "/.claude", d5)):
    try:
        os.unlink(d + "/exhaustion.jsonl")
    except OSError:
        pass
    json.dump({"at": now, "limits": {"five_hour": fh, "seven_day": 6, "five_hour_resets": now + 3600,
                                     "seven_day_resets": now + 86400, "locked": []}}, open(d + "/usage-probe.json", "w"))
EOF
}
echo '{"logins": {}}' > "$T/logins.json"
export ACCOUNTS_FILE="$T/accounts.json" ACCOUNT_CLAUDE=false ACCOUNT_LOGINS="$T/logins.json"
# the sweep's launchd job: no login of its own in the env
afp() { env -u CLAUDE_CONFIG_DIR -u CLAUDE_CODE_OAUTH_TOKEN CLAUDE_CODE_CHILD_SESSION=1 CLAUDE_CODE_SESSION_ID=caller "$B/autofinish-run" "$W" "$@"; }
# afl <dir> <token> …: a caller with these login variables ("" leaves one out)
afl() { local cfg=$1 tok=$2; shift 2; env -u CLAUDE_CONFIG_DIR -u CLAUDE_CODE_OAUTH_TOKEN ${cfg:+CLAUDE_CONFIG_DIR=$cfg} ${tok:+CLAUDE_CODE_OAUTH_TOKEN=$tok} CLAUDE_CODE_CHILD_SESSION=1 CLAUDE_CODE_SESSION_ID=caller "$B/autofinish-run" "$W" "$@"; }
next_tip "pool: acct-c"; pool '[]' 10 10
STUB_REPLY="$T/stop.txt" afp --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "started with no CLAUDE_CONFIG_DIR in the caller's env"
ended
grep -q "^CLAUDE_CONFIG_DIR=$HOME/.acct-c$" "$T/claude.env"; check "$?" "0" "  acct-c, first in the walk: its CLAUDE_CONFIG_DIR reaches the session"
check "$(field account)" "acct-c" "  the state names the account"
has "$AFLOG" " run repo $BR started session=$(field session | cut -c1-8) tip=$(git -C "$W" rev-parse --short=7 HEAD) rule=A by=sweep account=acct-c" "  so does the start's log line"
has "$AFLOG" "by=sweep account=acct-c — ⚠ step 4" "  and the end's"
has "$T/out" ", account acct-c;" "  and the caller's line"
next_tip "pool: denied"; pool '["repo"]' 10 10
STUB_REPLY="$T/stop.txt" afp --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "a repo acct-a's tenant holds starts too"
ended
check "$(field account)" "acct-a" "  on the next row, acct-a"
grep -q '^CLAUDE_CONFIG_DIR=' "$T/claude.env"; check "$?" "1" "  the default dir: CLAUDE_CONFIG_DIR unset (bin/account's header)"
next_tip "pool: explicit"; pool '[]' 10 10
STUB_REPLY="$T/stop.txt" afl "$HOME/.acct-c" "" --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "a caller with CLAUDE_CONFIG_DIR of its own"
ended
grep -q "^CLAUDE_CONFIG_DIR=$HOME/.acct-c$" "$T/claude.env"; check "$?" "0" "  keeps it, with no pick: an explicit choice (bin/autofinish passes its gate's pick this way)"
next_tip "pool: explicit, cooling down"; pool '[]' 10 10
printf '{"at": %s, "window": "seven_day", "used": 99, "resets_at": %s, "session": "t"}\n' "$(date +%s)" "$(( $(date +%s) + 3600 ))" > "$HOME/.acct-c/exhaustion.jsonl"
STUB_REPLY="$T/stop.txt" afl "$HOME/.acct-c" "" --rule A --by sweep > "$T/out" 2>&1; rc=$?; rm -f "$HOME/.acct-c/exhaustion.jsonl"
check "$rc" "0" "a caller whose own login is cooling down"
ended
check "$(field account)" "acct-a" "  is not kept: the pick moves the run off the locked row"
grep -q '^CLAUDE_CONFIG_DIR=' "$T/claude.env"; check "$?" "1" "  the default dir: CLAUDE_CONFIG_DIR unset"
has "$AFLOG" "acct-c is cooling down, so picked" "  and the start's log line says why"
# the caller second in the walk, on the default dir: pick returns acct-c at once and never judges it
next_tip "pool: explicit default, cooling down"; pool '[]' 10 10
printf '{"at": %s, "window": "five_hour", "used": 100, "resets_at": %s, "session": "t"}\n' "$(date +%s)" "$(( $(date +%s) + 3600 ))" > "$HOME/.claude/exhaustion.jsonl"
STUB_REPLY="$T/stop.txt" afl "$HOME/.claude" "" --rule A --by sweep > "$T/out" 2>&1; rc=$?; rm -f "$HOME/.claude/exhaustion.jsonl"
check "$rc" "0" "a caller on the default login, cooling down, behind an eligible row"
ended
check "$(field account)" "acct-c" "  is not kept either: its row is read by its home, not from pick's skipped"
has "$AFLOG" "acct-a is cooling down, so picked" "  the log line names the default row"
next_tip "pool: explicit, not signed in"; pool '[]' 10 10
python3 -c 'import json,sys; f=sys.argv[1] + "/.claude.json"; d=json.load(open(f)); d.pop("oauthAccount"); json.dump(d, open(f, "w"))' "$HOME/.acct-c"
STUB_REPLY="$T/stop.txt" afl "$HOME/.acct-c" "" --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "a caller whose own login the login guard refuses (not signed in)"
ended
check "$(field account)" "acct-a" "  is not kept: the pick moves it, as off a lock (the build review, 2026-11-08)"
grep -q '^CLAUDE_CONFIG_DIR=' "$T/claude.env"; check "$?" "1" "  the default dir: CLAUDE_CONFIG_DIR unset"
next_tip "pool: explicit, login ends"; pool '[]' 10 10
# lighthouse's login end (orca-logins S2): the home's record says its sign-in ends in 3 h, under login_min_left's 6 h
le_rec() { python3 -c 'import json,os,sys,time; f=os.path.join(os.environ["HOME"], ".acct-c", "login-ends.json")
if sys.argv[1] == "rm":
    os.path.exists(f) and os.unlink(f)
else:
    json.dump({"at": int(time.time()), "ends": int(time.time()) + 10800 + 3 * 86400, "answered": True, "why": None, "seat": ["u-acct-c", None]}, open(f, "w"))' "$1"; }
le_rec put
STUB_REPLY="$T/stop.txt" afl "$HOME/.acct-c" "" --rule A --by sweep > "$T/out" 2>&1; rc=$?; le_rec rm; unset -f le_rec
check "$rc" "0" "a caller whose own login ends within login_min_left"
ended
check "$(field account)" "acct-a" "  is not kept: a landing would outlive it, so the pick moves it (round 2's review)"
next_tip "pool: explicit, parked"; pool '[]' 10 10
python3 -c 'import json,sys; f=sys.argv[1]; d=json.load(open(f)); d["accounts"][0]["enabled"]=False; json.dump(d, open(f, "w"))' "$T/accounts.json"
STUB_REPLY="$T/stop.txt" afl "$HOME/.acct-c" "" --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "a caller on a parked row (enabled: false)"
ended
check "$(field account)" "acct-a" "  is not kept: the pick moves it"
next_tip "pool: explicit, no finish skill"; pool '[]' 10 10
(cd "$HOME/.acct-c" && mv skills skills.away)
STUB_REPLY="$T/stop.txt" afl "$HOME/.acct-c" "" --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "a caller whose own login dir has no /finish skill (a node's login made after boot)"
ended
check "$(field account)" "acct-a" "  is not kept: 'Unknown command: /finish' there, so the pick moves it"
has "$AFLOG" "acct-c has no /finish skill, so picked" "  and the start's log line says why"
next_tip "pool: no finish skill, no caller's dir"; pool '[]' 10 10
STUB_REPLY="$T/stop.txt" afp --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "the sweep's pick, acct-c first in the walk without the skill"
ended
check "$(field account)" "acct-a" "  passes it over for the next row (account pick --for finish)"
(cd "$HOME/.acct-c" && mv skills.away skills)
next_tip "pool: explicit default"; pool '[]' 10 10
STUB_REPLY="$T/stop.txt" afl "$HOME/.claude" "" --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "a caller with CLAUDE_CONFIG_DIR=~/.claude"
ended
grep -q '^CLAUDE_CONFIG_DIR=' "$T/claude.env"; check "$?" "1" "  the default login runs with it unset (bin/account's header), though acct-c has room"
next_tip "pool: token"; pool '[]' 10 10
STUB_REPLY="$T/stop.txt" afl "$HOME/.acct-c" x --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "a caller with a token and a dir"
ended
check "$(field account)" "oauth-token" "  the token outranks the dir: the state says so, with no space for the log's key=value"
next_tip "pool: none"; pool '[]' 90 90; : > "$T/claude.calls"; SBEFORE=$(field session)
afp --rule A --by sweep > "$T/out" 2>&1; check "$?" "3" "no row may run now: refused"
has "$T/out" "no account may run this now — acct-c: 5h 90.0% > 50%" "  with each row's reason"
has "$T/out" "acct-a: 5h 90.0% > 50%" "    the primary's too"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  no session starts"
check "$(field session)" "$SBEFORE" "  no state written: the next tick tries this tip again"
has "$AFLOG" " run repo $BR refused tip=$(git -C "$W" rev-parse --short=7 HEAD) rule=A by=sweep — no account may run" "  logged"
pool '[]' 10 10
afp --dry > "$T/out" 2>&1; check "$?" "0" "--dry picks too"
has "$T/out" "account acct-c ($HOME/.acct-c): " "  and says which"
printf '#!/bin/sh\necho nope\nexit 1\n' > "$T/acct-broken"; chmod +x "$T/acct-broken"
AUTOFINISH_ACCOUNT="$T/acct-broken" afp --dry > "$T/out" 2>&1; check "$?" "0" "an unreadable pick still starts"
has "$T/out" "account unchanged: account pick failed (nope) — the login this run was started with" "  on the login it was started with"
ACCOUNTS_FILE="$T/no-registry.json" afp --dry > "$T/out" 2>&1; check "$?" "0" "no registry (the pick's exit 4) still starts"
has "$T/out" "account unchanged: no account registry here — the login this run was started with" "  on the login it was started with"
# a typed hand-off waits in cold_prompt's 45 s: its pick reads the cache, never probes
printf '#!/bin/sh\necho "$*" >> "%s"\necho "{}"\nexit 1\n' "$T/acct.calls" > "$T/acct-log"; chmod +x "$T/acct-log"
next_tip "pool: typed"; : > "$T/acct.calls"
STUB_REPLY="$T/stop.txt" AUTOFINISH_ACCOUNT="$T/acct-log" afp --rule C --by typed > "$T/out" 2>&1; check "$?" "0" "a typed hand-off starts"
ended
check "$(sed 's/--repo [^ ]*repo /--repo R /' "$T/acct.calls")" "pick --for finish --repo R --json --cached --overdraw --job $BR" "  its finish pick was --cached (an overdraw judged too: the pick only decides)"
next_tip "pool: overdraw"; : > "$T/acct.calls"
STUB_REPLY="$T/stop.txt" AUTOFINISH_ACCOUNT="$T/acct-log" afp --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "a sweep's landing starts"
ended
check "$(sed 's/--repo [^ ]*repo /--repo R /' "$T/acct.calls")" "pick --for finish --repo R --json --overdraw --job $BR" \
  "  its fresh pick asks for an overdraw, naming the branch (the owner, 2026-11-04: a landing is a job too)"
unset ACCOUNT_CLAUDE; export ACCOUNTS_FILE="$T/no-accounts.json"; rm "$HOME/projects"

echo "refusals"
"$B/autofinish-run" "$R" > "$T/out" 2>&1; check "$?" "2" "the primary checkout is refused"
git -C "$R" worktree add -q "$T/plain" -b feature main
"$B/autofinish-run" "$T/plain" > "$T/out" 2>&1; check "$?" "2" "a branch that is not claude/* is refused"
has "$T/out" "not a claude/* branch" "  saying why"

echo "dry run"
next_tip "dry"; : > "$T/claude.calls"
cp "$STATE" "$T/state.before"
af --dry > "$T/out" 2>&1; check "$?" "0" "--dry exits 0"
has "$T/out" "would write $STATE" "  names the state it would write"
has "$T/out" "would write $LOCK: session" "  and the lock"
has "$T/out" "env REGATTA_UNATTENDED=dispatch CLAUDE_UNATTENDED=dispatch" "  dispatch's dry run: the runner command carries the marker under both names (vendor-fence)"
has "$T/out" "-n finish-demo " "  with the whole claude command line"
check "$(wc -c < "$T/claude.calls" | tr -d ' ')" "0" "  starts nothing"
check "$(cmp -s "$STATE" "$T/state.before" && echo same || echo changed)" "same" "  writes no state"
check "$([ -f "$LOCK" ] && echo held || echo free)" "free" "  takes no lock"
af --dry --by yolo > "$T/out" 2>&1; check "$?" "0" "--by yolo (E12: the launch of a dispatch --yolo run)"
has "$T/out" "/finish\ $BR\ --unattended\ --yolo" "  asks /finish for --yolo, which follows the repo's merge key"
has "$T/out" "--undeny 'Bash(git push:*)'" "  and lifts the push denial for the launching run only"
cp "$T/out" "$T/out.yolo"
af --dry > "$T/out" 2>&1
grep -q -- "--unattended\\ --yolo" "$T/out"; check "$?" "1" "  any other caller: no --yolo"
check "$(grep -c -- "--undeny 'Bash(\*bin/pr merge\*)'" "$T/out") $(grep -c -- "--undeny 'Bash(\*bin/pr merge\*)'" "$T/out.yolo")" "1 0" \
  "  a yolo launch outside a merge: auto repo keeps bin/pr merge denied; any other lifts it"
check "$(grep -c -- "--undeny 'Bash(\*libexec/pr merge\*)'" "$T/out") $(grep -c -- "--undeny 'Bash(\*libexec/pr merge\*)'" "$T/out.yolo")" "1 0" \
  "  libexec/pr merge alike, the path /finish names with no overlay"

echo "--merge: the owner's up-front yes, carried into the run (override and typed only)"
af --dry --merge > "$T/out" 2>&1; check "$?" "0" "--merge --dry"
has "$T/out" "/finish\ $BR\ --unattended\ --merge" "  the prompt carries --merge"
has "$T/out" '"merge": true' "  and the state it would write says so"
check "$(cmp -s "$STATE" "$T/state.before" && echo same || echo changed)" "same" "  the dry run writes no state"
af --dry --merge --by typed > "$T/out" 2>&1; check "$?" "0" "  --by typed may carry it"
has "$T/out" "--unattended\ --merge" "  into the prompt"
for by in sweep chain yolo; do
  af --dry --merge --by $by > "$T/out" 2>&1; check "$?" "2" "  --by $by is refused"
  check "$(wc -l < "$T/out" | tr -d ' ')" "1" "    in one line"
  has "$T/out" "needs a person's yes" "    saying why"
done
CLAUDE_UNATTENDED=dispatch af --dry --merge > "$T/out" 2>&1; check "$?" "2" "  an unattended caller is refused"
has "$T/out" "unattended run" "    saying why"
af --dry > "$T/out" 2>&1
grep -q -- "--merge" "$T/out"; check "$?" "1" "a launch without it: no --merge in the prompt"
grep -q '"merge"' "$T/out"; check "$?" "1" "  and no merge key in the state"

echo "the lease (skipper-resilience S4): a launch acting for a leased ship (DISPATCH_SHIP) is fenced by its generation"
LB="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; t = common.tool("leaselib.py"); print(t.parent if t else "")' "$CORE")"
if [ -z "$LB" ]; then echo "  --   skipped: helm's leaselib.py is not installed here"; else
  export PLANS_DIR="$T/plans"
  python3 - "$LB" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import helmlib, leaselib
helmlib.new_plan("lp", "leased"); helmlib.new_plan("np", "unleased")
leaselib.write_yard("lp", "dock", "testhost", "the suite")
leaselib.take("lp", "dock", "skp-1", 99999, None)
PY
  af --dry > /dev/null 2>&1; rc0=$?
  DISPATCH_SHIP=np af --dry > "$T/out" 2>&1; check "$?" "$rc0" "DISPATCH_SHIP naming a ship with no lease: the dry run's exit as without it"
  hasnt "$T/out" "refused" "  nothing refused"
  hasnt "$T/out" "lease at gen" "  and no word of a lease"
  st0=$(cat "$STATE" 2>/dev/null)
  DISPATCH_SHIP=lp af --dry > "$T/out" 2>&1; check "$?" "4" "DISPATCH_SHIP naming a leased ship the caller does not hold: exit 4"
  has "$T/out" "autofinish-run: refused: lease at gen 1 held by skipper · dock — you are gen none; stand down (helm skipper --stand-down)" "  the spec's line"
  check "$(grep -c '"lease": "refused"' "$T/plans/lp/events.jsonl")" "0" "  a dry run writes no event"
  DISPATCH_SHIP=lp af > "$T/out" 2>&1; check "$?" "4" "  a real start: refused"
  check "$(grep -c '"lease": "refused"' "$T/plans/lp/events.jsonl")" "1" "    one 'refused' event in the ship"
  check "$(cat "$STATE" 2>/dev/null)" "$st0" "    and nothing written: its state is as it was"
  DISPATCH_SHIP= DISPATCH_PLAN=lp af --dry > /dev/null 2>&1; check "$?" "4" "  the older name, DISPATCH_PLAN, the same (DISPATCH_SHIP cleared: a skippered run exports it)"
  DISPATCH_SHIP=lp SKIPPER_GEN=1 af --dry > /dev/null 2>&1; check "$?" "$rc0" "  SKIPPER_GEN at the lease's gen: the launch goes ahead"
  DISPATCH_SHIP=lp SKIPPER_GEN=0 af --dry > /dev/null 2>&1; check "$?" "4" "  SKIPPER_GEN stale: refused"
  unset PLANS_DIR
fi
next_tip "merge"
STUB_REPLY="$T/stop.txt" af --rule C --merge > "$T/out" 2>&1; check "$?" "0" "a real --merge start"
has "$T/out" "started: /finish $BR --unattended --merge" "  said what it started"
SID=$(field session); ended
check "$(field merge)" "True" "  autofinish.json carries merge: true"
grep "started session=${SID:0:8}" "$AFLOG" | grep -q " merge=yes "; check "$?" "0" "  and the log's start line says merge=yes"
has "$T/claude.calls" "/finish $BR --unattended --merge" "  and claude was given the prompt with --merge"
# its stub claude is gone before the next case looks for "the" claude it started (pgrep below)
for _ in $(seq 1 100); do pgrep -f "$T/claude /finish" > /dev/null || break; sleep 0.2; done
next_tip "after merge"

echo "a dispatch run of the branch: a warm one is ended first, a busy one stops the launch (D2: C)"
RS="$HOME/Library/Logs/claude-weekly/run-seed-runs"; mkdir -p "$RS" "$HOME/.claude/sessions"
sleep 120 & BP=$!
printf '{"mode":"headless","repo":"%s","topic":"demo","branch":"%s","pid":%s,"proc_start":"%s","session":"s-busy","started":%s}' \
  "$R" "$BR" $BP "$(TZ=UTC LC_ALL=C ps -o lstart= -p $BP | xargs)" "$(date +%s)" > "$RS/00000000-000077-repo.demo.json"
printf '{"pid":%s,"sessionId":"s-busy","status":"busy","statusUpdatedAt":%s}' $BP "$(( $(date +%s) * 1000 ))" > "$HOME/.claude/sessions/$BP.json"
af --dry > "$T/out" 2>&1; check "$?" "3" "a busy run of the branch: not started"
has "$T/out" "is busy (session s-busy)" "  saying which"
printf '{"pid":%s,"sessionId":"s-busy","status":"idle","statusUpdatedAt":%s}' $BP "$(( ($(date +%s) - 900) * 1000 ))" > "$HOME/.claude/sessions/$BP.json"
af --dry > "$T/out" 2>&1; check "$?" "0" "a warm one: the dry run goes on…"
has "$T/out" "would end the warm run of $BR" "  …naming the run it would end first"
kill $BP 2>/dev/null; wait $BP 2>/dev/null; rm -f "$RS/00000000-000077-repo.demo.json" "$HOME/.claude/sessions/$BP.json"

echo "a runner that died: dead() reads it, bury() records it, its tip starts once more (2026-10-07)"
next_tip "died"; DTIP=$(git -C "$W" rev-parse HEAD); : > "$T/api.log"; rm -f "$LOCK" "$GD/claude/autofinish"
DSID=dddddddd-0000-4000-8000-000000000000
RUNS="$LOGS/run-seed-runs"; mkdir -p "$RUNS"; DREC="$RUNS/finish-demo.dddddddd.json"
ME_START=$(TZ=UTC LC_ALL=C ps -o lstart= -p $$ | tr -s ' ' | sed 's/^ //; s/ $//')
# died <minutes since start>: the state a dead runner leaves — started, no outcome — its lock, its marker
died() {
  python3 - "$STATE" "$DSID" "$DTIP" "$1" <<'EOF'
import datetime, json, sys
iso = (datetime.datetime.now().astimezone() - datetime.timedelta(minutes=int(sys.argv[4]))).isoformat(timespec="seconds")
json.dump({"started": iso, "session": sys.argv[2], "tip": sys.argv[3], "by": "sweep", "rule": "D", "window": "finish · demo",
           "ended": None, "outcome": None, "pr": None, "gate": None}, open(sys.argv[1], "w"))
EOF
  printf '{"session": "%s", "branch": "%s", "seen": 0}' "$DSID" "$BR" > "$LOCK"; touch "$GD/claude/finishing"
}
# rec <pid> <proc_start> <watcher> <watcher_start> [ended epoch]: dispatch's record of the run
rec() { printf '{"session": "%s", "mode": "rc", "pid": "%s", "proc_start": "%s", "watcher": "%s", "watcher_start": "%s"%s, "last_status": "busy"}' \
          "$DSID" "$1" "$2" "$3" "$4" "${5:+, \"ended\": \"$5\"}" > "$DREC"; }
dead() { python3 - "$B/autofinish-run" "$W" <<'EOF'
import json, sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr", sys.argv[1]).load_module()
t = m.Tree(sys.argv[2])
print(m.dead(t, m.read_state(t)) or "alive")
EOF
}
died 30
rec $$ "$ME_START" 99998 "Thu Jan  1 00:00:00 2026"; check "$(dead)" "alive" "its claude's pid alive with its start time: alive"
rec $$ "Thu Jan  1 00:00:00 2026" $$ "$ME_START"; check "$(dead)" "alive" "  its watcher alive: alive"
rec $$ "Thu Jan  1 00:00:00 2026" 99998 "Thu Jan  1 00:00:00 2026"
check "$(dead)" "claude (pid $$) and its watcher (pid 99998) are gone, and dispatch wrote no end" "a reused pid and a gone watcher: dead"
rec 99997 "" "" ""; check "$(dead)" "alive" "  no watcher recorded and a fresh record: alive (dispatch may be starting it)"
touch -t 202001010000 "$DREC"; check "$(dead)" "claude (pid 99997) and its watcher (pid never recorded) are gone, and dispatch wrote no end" "  an old one: dead"
rec 99997 "" 99998 "" $(( $(date +%s) - 60 )); check "$(dead)" "alive" "dispatch ended it a minute ago: its waiter is recording — alive"
rec 99997 "" 99998 "" $(( $(date +%s) - 1200 )); case "$(dead)" in "dispatch ended the run 20 min ago"*) echo "  ok     20 min ago and no outcome: dead";; *) echo "  FAIL ended 20 min: $(dead)"; fails=$((fails+1));; esac
rm -f "$DREC"; check "$(dead)" "no dispatch record 30 min after its start" "no dispatch record half an hour on: dead"
died 2; check "$(dead)" "alive" "  two minutes on: alive (it may not have reached dispatch)"
died 30; rm -f "$DREC"
printf '{"session": "%s", "pid": %s, "start": "%s"}' "$DSID" $$ "$ME_START" > "$GD/claude/autofinish-waiter.json"
deadsd() { python3 - "$B/autofinish-run" "$W" "$GD/claude" <<'EOF'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr", sys.argv[1]).load_module()
t = m.Tree(sys.argv[2])
print(m.dead(t, m.read_state(t), state_dir=sys.argv[3]) or "alive")
EOF
}
check "$(deadsd)" "alive" "its waiter still running (a Mac asleep before dispatch wrote its record): alive, whatever the clock (review 2026-10-08)"
printf '{"session": "%s", "pid": %s, "start": "Thu Jan  1 00:00:00 2026"}' "$DSID" $$ > "$GD/claude/autofinish-waiter.json"
check "$(deadsd)" "no dispatch record 30 min after its start" "  a waiter pid reused by another process: judged as before"
rm -f "$GD/claude/autofinish-waiter.json"

echo "  bury"
died 30; rec 99997 "" 99998 ""; touch -t 202001010000 "$DREC"
# named for the day the run started, as autofinish-run named it (half an hour ago may be yesterday)
DLOG="$LOGS/$(python3 -c 'import datetime; print((datetime.datetime.now() - datetime.timedelta(minutes=30)).date())')-dispatch-finish-demo.log"; printf 'dispatch: started\ndispatch: busy, step 11.2\n' > "$DLOG"
cp "$CD/claude/autofinished" "$T/record.before" 2>/dev/null || : > "$T/record.before"
bury() { python3 - "$B/autofinish-run" "$W" <<'EOF'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr", sys.argv[1]).load_module()
t = m.Tree(sys.argv[2])
print(m.bury(t, m.dead(t, m.read_state(t)) or "test") or "nothing")
EOF
}
bury > "$T/out" 2>&1
has "$T/out" "run repo $BR died session=dddddddd tip=${DTIP:0:7} rule=D by=sweep account=- — dispatch: busy, step 11.2" "returns the log line"
has "$AFLOG" "run repo $BR died session=dddddddd tip=${DTIP:0:7} rule=D by=sweep account=- — dispatch: busy, step 11.2; commented on #7" "  logged, with the comment"
check "$(field outcome):$(field gate):$([ "$(field ended)" != null ] && echo ended)" "died:null:ended" "  the state: died, ended, no gate"
check "$([ -f "$LOCK" ] && echo held || echo free):$([ -e "$GD/claude/finishing" ] && echo marker || echo none)" "free:none" "  the dead session's lock and marker gone"
diff "$T/record.before" "$CD/claude/autofinished" | grep '^>' | sed 's/^> [^ ]* //' > "$T/rec.new"
check "$(cat "$T/rec.new")" "died $BR ${DTIP:0:7} dispatch: busy, step 11.2" "  one line in autofinished: died <branch> <tip7> <dispatch's last line>"
has "$T/api.log" '"path": "/repos/test/repo/issues/7/comments"' "  one comment on the PR"
has "$T/api.log" "autofinish runner died" "    headed as a death"
has "$T/api.log" "the runner died before an outcome: the Mac lost power or the process was killed; nothing merged" "    in the brief's words"
check "$(bury)" "nothing" "a second bury finds it ended: nothing"
python3 - "$CORE" "$CD" <<'EOF' > "$T/out"
import sys
sys.path.insert(0, sys.argv[1])
import common
e = common.autofinished(sys.argv[2])[-1]
print(e["outcome"], common.autofinished_phrase(e))
print(common.autofinish_outcome({"outcome": "died"}))
EOF
has "$T/out" "died $BR died before an outcome at ${DTIP:0:7}: dispatch: busy, step 11.2" "common reads it: sync.py's line"
has "$T/out" "autofinish's runner died here before an outcome" "  and the old panel's prompt note"
died 30; printf '{"session": "someone-else", "branch": "%s", "seen": 0}' "$BR" > "$LOCK"; rm -f "$DREC"
bury > /dev/null 2>&1
has "$LOCK" '"session": "someone-else"' "a lock another session took since is left as it is"
check "$([ -e "$GD/claude/finishing" ] && echo marker || echo none)" "marker" "  and so is the marker"
rm -f "$LOCK" "$GD/claude/finishing"
died 30; rec 99997 "" 99998 "" $(( $(date +%s) - 1200 ))
out=$(bury 2>&1)
case "$out" in *"recorded after its waiter died"*) echo "  ok   dispatch ended it, only the waiter died: recorded from its reply, as the waiter would have (review 2026-10-08)";;
  *) echo "  FAIL waiter-only death: $out"; fails=$((fails+1));; esac
check "$([ "$(field outcome)" != died ] && echo "not died")" "not died" "  its outcome is the reply's, never died"
rm -f "$DREC"; died 30; bury > /dev/null 2>&1   # back to a died state for the start below
rm -f "$LOCK" "$GD/claude/finishing"
: > "$T/claude.calls"
STUB_REPLY="$T/stop.txt" af --rule D --by sweep > "$T/out" 2>&1; check "$?" "0" "a died tip is no same-tip refusal: it starts again"
ended

echo "--by chain: the tick relaunches an S4 stop only, twice per tip (orchestration B3)"
CHAINF="$GD/claude/autofinish-chain.json"
af --dry --by chain > "$T/out" 2>&1; check "$?" "3" "the G4 stop just above: no chain relaunch"
has "$T/out" "ended stopped at G4, not stopped by the network — no chain relaunch" "  saying why"
printf 'API Error: Connection refused — a firewall or proxy may be blocking it (ECONNREFUSED)\n' > "$T/net.txt"
next_tip "chain: a network stop"; NTIP=$(git -C "$W" rev-parse HEAD)
# Establish the stop before testing the chain policy. An initial never-started/refused caused
# nine downstream failures (issue [dispatch-fetch-race]). Retry only dispatch's confirmed pre-start
# refusal (5) on this tip, at most twice. A start or an unconfirmed start returns 0: wait for it
# without starting another. Every refusal keeps its original words in the suite's output.
net_rc=5
for net_try in 1 2 3; do
  STUB_REPLY="$T/net.txt" af --rule D --by sweep > "$T/network-start.$net_try" 2>&1; net_rc=$?
  if [ "$net_rc" = 0 ]; then ended || net_rc=1; break; fi
  echo "  (network-stop fixture, attempt $net_try: exit $net_rc)"
  cat "$T/network-start.$net_try"
  [ "$net_rc" = 5 ] || break
  ended || { net_rc=1; break; }
  [ "$(field tip)/$(field outcome)/$(field gate)" = "$NTIP/never-started/refused" ] || break
  [ "$net_try" = 3 ] || sleep 1
done
check "$net_rc" "0" "the network-stop fixture starts before the chain policy is tested"
check "$(field outcome)/$(field gate)" "stopped/no-landing" "a network stop: stopped at no-landing"
af --dry > "$T/out" 2>&1; check "$?" "3" "  every other caller: no retry on the same tip, as before"
STUB_REPLY="$T/net.txt" af --rule D --by chain > "$T/out" 2>&1; check "$?" "0" "--by chain relaunches it"
ended
check "$(field tip)/$(field by)" "$NTIP/chain" "  on the same tip, recorded by chain"
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["tip"] == sys.argv[2], len(d["sessions"]))' "$CHAINF" "$NTIP")" "True 1" \
  "  counted in autofinish-chain.json against this tip"
has "$AFLOG" "tip=${NTIP:0:7} rule=D by=chain via=chain account=" "  the log says the tick started it"
# a chain start dispatch refused before any session (refused) leaves the stop and is not counted
AUTOFINISH_DISPATCH="$T/dispatch-crash" af --rule D --by chain > /dev/null 2>&1; ended
check "$(field gate)" "refused" "a chain start dispatch refused…"
STUB_REPLY="$T/net.txt" af --rule D --by chain > "$T/out" 2>&1; check "$?" "0" "  …is no relaunch spent: the second starts"
ended
check "$(python3 -c 'import json, sys; print(len(json.load(open(sys.argv[1]))["sessions"]))' "$CHAINF")" "2" "  the file counts it once a later start ran: two, the refused one dropped"
af --dry --by chain > "$T/out" 2>&1; check "$?" "3" "a third chain relaunch on the tip is refused"
has "$T/out" "2 chain relaunches on this tip already" "  saying how many"
printf 'Not logged in · Please run /login\n' > "$T/login.txt"
next_tip "chain: a login stop"
STUB_REPLY="$T/login.txt" af --rule D --by sweep > /dev/null 2>&1; ended
af --dry --by chain > "$T/out" 2>&1; check "$?" "3" "a no-landing stop that is a login (LOGIN_RE), not the network: refused"
has "$T/out" "no network, sleep or usage-limit stop" "  saying so"
echo "  a login's usage limit is relaunched as a network stop is (queue-followthrough, 2026-11-01)"
printf "You've hit your 5-hour limit · resets 9:20pm (America/Los_Angeles)\n" > "$T/limit.txt"
next_tip "chain: a usage-limit stop"; LTIP=$(git -C "$W" rev-parse HEAD); rm -f "$CHAINF"; : > "$T/api.log"
STUB_REPLY="$T/limit.txt" af --rule D --by sweep > /dev/null 2>&1; ended
check "$(field outcome)/$(field gate)" "stopped/no-landing" "a usage-limit stop: stopped at no-landing"
has "$T/api.log" "A login's usage limit stopped it, not the branch" "  its PR comment says a login stopped it (P4)"
hasnt "$T/api.log" "Nothing retries on this tip" "    never the plain stop's words"
af --dry > "$T/out" 2>&1; check "$?" "3" "  every other caller: no retry on the same tip, as before"
# no login has room: the pick refuses before any session (count_chain runs after it), and no relaunch is spent
afa() { ACCOUNTS_FILE="$T/accounts.json" ACCOUNT_CLAUDE=false afp "$@"; }   # the pool's registry (the accounts' cases above)
pool '[]' 90 90; SBEFORE=$(field session)
afa --rule D --by chain > "$T/out" 2>&1; check "$?" "3" "  --by chain while no login has room: refused"
has "$T/out" "no account may run this now" "    by the pick"
check "$(field session):$([ -e "$CHAINF" ] && echo counted || echo none)" "$SBEFORE:none" "    no state written, no relaunch counted: the next tick tries again"
pool '[]' 10 10
STUB_REPLY="$T/limit.txt" afa --rule D --by chain > "$T/out" 2>&1; check "$?" "0" "  a login with room: --by chain relaunches it"
ended
check "$(field tip)/$(field by)/$(field account)" "$LTIP/chain/acct-c" "    on the same tip, recorded by chain, on the login the pick chose"
STUB_REPLY="$T/limit.txt" afa --rule D --by chain > /dev/null 2>&1; ended
afa --dry --by chain > "$T/out" 2>&1; check "$?" "3" "  a third relaunch on the tip is refused: the cap counts a limit's relaunches too"
has "$T/out" "2 chain relaunches on this tip already" "    saying how many"
echo "  a limit stop's own login is left out of the relaunch's pick (overhead S12)"
next_tip "chain: skip the stopped login"; STIP=$(git -C "$W" rev-parse HEAD); rm -f "$CHAINF"
pool '[]' 10 10
STUB_REPLY="$T/limit.txt" afa --rule D --by sweep > /dev/null 2>&1; ended
check "$(field account)" "acct-c" "  the stopped run was on acct-c, first in the walk"
afa --dry --by sweep --skip-login acct-c > "$T/out" 2>&1; check "$?" "2" "  --skip-login with any other --by: refused"
has "$T/out" "--skip-login and --skip-until go with --by chain" "    saying why"
afa --dry --by chain > "$T/out" 2>&1; check "$?" "0" "  a plain relaunch: acct-c has room, so it takes it again"
has "$T/out" "account acct-c" "    the pick's own order"
afa --dry --by chain --skip-login acct-c > "$T/out" 2>&1; check "$?" "0" "  --skip-login acct-c: the dry run starts"
has "$T/out" "account acct-a" "    on acct-a, the next row, though acct-c has room"
STUB_REPLY="$T/limit.txt" afa --rule D --by chain --skip-login acct-c > /dev/null 2>&1; ended
check "$(field tip)/$(field by)/$(field account)" "$STIP/chain/acct-a" "  the relaunch runs on acct-a, recorded by chain"
pool '[]' 10 95; rm -f "$CHAINF"
afa --dry --by chain --skip-login acct-c > "$T/out" 2>&1; check "$?" "3" "  acct-c skipped and acct-a full: no login may run it"
has "$T/out" "no account may run this now" "    by the pick, which the tick or the next claim tries again"
pool '[]' 10 10
echo "  a landing cut at dispatch's lifetime cap while still at work is S4, relaunched once (finish-turn-end)"
printf 'The check is at script 9 of 16 (wharf-runs, the largest) with no failures yet. Still polling.\n' > "$T/progress.txt"
next_tip "chain: a lifetime-cap cut"; CTIP=$(git -C "$W" rev-parse HEAD); rm -f "$CHAINF"; : > "$T/api.log"
STUB_RUN=working DISPATCH_FINISH_MAX_H=0.002 STUB_REPLY="$T/progress.txt" af --rule D --by sweep > "$T/out" 2>&1
check "$?" "0" "a landing whose session never goes idle starts"
ended
check "$(field tip)/$(field outcome)/$(field gate)" "$CTIP/stopped/no-landing" "  dispatch's cap ends it: stopped at no-landing"
check "$(tail -1 "$CD/claude/autofinished" | cut -d' ' -f2-)" \
  "stopped $BR no-landing Cut at its lifetime cap while still at work (max lifetime 0.0 h)" \
  "  its autofinished line leads with the cut, from the run record's end reason, not the progress line"
has "$T/api.log" "Still polling." "  the PR comment still quotes its last words"
has "$T/api.log" "The lifetime cap cut a run still at work" "  and says the cut"
has "$T/api.log" "the relaunch gate is off" "    and, with no relaunch gate on here, that nothing retries it by itself"
hasnt "$T/api.log" "Nothing retries on this tip" "    (not the plain stop's words)"
af --dry > "$T/out" 2>&1; check "$?" "3" "  every other caller: no retry on the same tip, as before"
af --dry --by chain > "$T/out" 2>&1; check "$?" "0" "  --by chain may relaunch it"
STUB_RUN=working DISPATCH_FINISH_MAX_H=0.002 STUB_REPLY="$T/progress.txt" af --rule D --by chain > "$T/out" 2>&1
check "$?" "0" "  the relaunch starts on the same tip"
ended
check "$(field tip)/$(field by)/$(field gate)" "$CTIP/chain/no-landing" "    and is cut again"
has "$T/api.log" "this tip was relaunched before: nothing retries it" "    its comment says no relaunch follows"
af --dry --by chain > "$T/out" 2>&1; check "$?" "3" "  a second relaunch of a cut is refused: once per tip, never a loop"
has "$T/out" "a cut is relaunched only on a tip not relaunched before" "    saying why"
echo "  a session quitting mid-work gets the same one relaunch, with its own words"
next_tip "chain: an unexpected busy quit"; QTIP=$(git -C "$W" rev-parse HEAD); rm -f "$CHAINF"; : > "$T/api.log"
for by in sweep chain; do
  STUB_RUN=working STUB_REPLY="$T/progress.txt" af --rule D --by "$by" > "$T/out" 2>&1
  check "$?" "0" "  the $by run starts"
  CP=$(stub_pid)
  sid=$(field session)
  for _ in $(seq 1 150); do
    grep -qs '"last_status": "busy"' "$LOGS"/run-seed-runs/*."${sid:0:8}".json && break
    sleep 0.2
  done
  [ -n "$CP" ] && kill -KILL "$CP" 2>/dev/null   # a crash: the stub's own TERM trap exits 0, a person's quit (below)
  ended
  check "$(field tip)/$(field gate)" "$QTIP/no-landing" "    its unexpected quit stops on the same tip"
  check "$(tail -1 "$CD/claude/autofinished" | cut -d' ' -f4-)" \
    "no-landing Session quit by itself while still at work (claude exited by itself)" "    the record says quit, without a lifetime cap"
done
has "$T/api.log" "The session quit by itself while still at work" "  the PR comment says how it stopped"
hasnt "$T/api.log" "lifetime cap" "    no lifetime-cap claim in either comment"
has "$T/api.log" "this tip was relaunched before: nothing retries it" "  the second quit parks"
af --dry --by chain > "$T/out" 2>&1; check "$?" "3" "  a second quit cannot buy another relaunch"
has "$T/out" "session quit by itself while still at work with 1 chain relaunch" "    the refusal names the quit and the shared count"
next_tip "chain: a person's own quit"; PTIP=$(git -C "$W" rev-parse HEAD); rm -f "$CHAINF"
STUB_RUN=working STUB_REPLY="$T/progress.txt" af --rule D --by sweep > "$T/out" 2>&1
check "$?" "0" "  a run a person will quit starts"
CP=$(stub_pid); sid=$(field session)
for _ in $(seq 1 150); do
  grep -qs '"last_status": "busy"' "$LOGS"/run-seed-runs/*."${sid:0:8}".json && break
  sleep 0.2
done
[ -n "$CP" ] && kill -TERM "$CP" 2>/dev/null   # the stub exits 0, as claude does on /exit
ended
check "$(field tip)/$(field gate)" "$PTIP/no-landing" "    its quit, exit 0 while busy, stops on its tip"
check "$(tail -1 "$CD/claude/autofinished" | cut -d' ' -f4- | cut -c1-10)" "no-landing" "    its line is a plain stop's"
check "$(tail -1 "$CD/claude/autofinished" | grep -c "quit by itself")" "0" "    and is recorded as no unexpected quit"
af --dry --by chain > "$T/out" 2>&1; check "$?" "3" "    so the chain never relaunches it"
has "$T/out" "no chain relaunch" "    the refusal says it is no such stop"
printf "You've hit your 5-hour limit · resets 9:20pm (America/Los_Angeles)\n" > "$T/cut-limit.txt"
next_tip "chain: a cut on a limit's turn"; rm -f "$CHAINF"
STUB_RUN=working DISPATCH_FINISH_MAX_H=0.002 STUB_REPLY="$T/cut-limit.txt" af --rule D --by sweep > /dev/null 2>&1; ended
check "$(tail -1 "$CD/claude/autofinished" | cut -d' ' -f4-5)" "no-landing You've" \
  "  a cut whose last turn hit a usage limit stays the limit's stop (its own road picks another login)"
echo "  a limit stop at the run's own end goes back at once (overhead S12): the fleet, or the limit road where origin lacks the tip"
cat > "$T/reput.py" <<'PY'
import importlib.machinery, os, subprocess, sys, time, json
from unittest.mock import patch
b, wt = sys.argv[1:3]
sys.path.insert(0, b)
af = importlib.machinery.SourceFileLoader("af_reput", os.path.join(b, "autofinish-run")).load_module()
t = af.Tree(wt)
sid = "11111111-2222-3333-4444-555555555555"
st = {"session": sid, "by": "sweep", "rule": "D", "account": "acct-c", "tip": t.tip}
done = dict(st, outcome="stopped", gate="no-landing", ended="2026-11-14T00:00:00Z")
LIMIT = "no-landing You've hit your 5-hour limit · resets 9pm"
calls = []
ROWS = []
real_run = subprocess.run
def run(cmd, **kw):
    if cmd and os.path.basename(str(cmd[0])) == "git":
        return real_run(cmd, **kw)
    calls.append(cmd)
    return subprocess.CompletedProcess(cmd, 0, "queued: fleet:repo--x (a finish of abc1234), any host", "")
def go(origin, stop=LIMIT, armed=None, state=done, stt=st, **env):
    calls.clear()
    with patch.object(af, "read_state", return_value=state), patch.object(af, "last_stop", return_value=stop), \
            patch.object(af, "relaunch_gate_off", return_value=armed), patch.object(af, "read_origin", return_value=origin), \
            patch.object(af, "log"), patch.object(af.subprocess, "run", side_effect=run), \
            patch.object(af, "cached_limit_rows", return_value=ROWS), \
            patch.dict(os.environ, env):
        return af.limit_reput(t, stt)
def tail(c):
    return c[3:]
r = go(t.tip)
assert r and len(calls) == 1 and tail(calls[0])[:6] == ["--by", "chain", "--rule", "D", "--skip-login", "acct-c"], calls
assert tail(calls[0])[6] == "--skip-until" and 0 < int(tail(calls[0])[7]) - time.time() <= 5 * 3600 + 5, calls
assert calls[0][1].endswith("autofinish-run") and calls[0][0] == sys.executable, calls
print("chain-put")
r = go("0" * 40)
assert r and tail(calls[0]) == ["--by", "lander", "--road", "limit", "--rule", "D"], calls
print("limit-road")
# the waiter's Tree carries the start's spent budget: the origin read must not depend on it (a real read_origin here)
t.deadline, t.reserve = time.time() - 1800, 25
calls.clear()
with patch.object(af, "read_state", return_value=done), patch.object(af, "last_stop", return_value=LIMIT), \
        patch.object(af, "relaunch_gate_off", return_value=None), patch.object(af, "cached_limit_rows", return_value=ROWS), \
        patch.object(af, "quiet_git", return_value=(0, t.tip + "\trefs/heads/x", "")), patch.object(af, "log"), \
        patch.object(af.subprocess, "run", side_effect=run):
    assert af.limit_reput(t, st) and calls and "chain" in calls[0], calls
del t.deadline, t.reserve
print("spent-budget")
# a config dir as the account is mapped to its row's label; a path no row names is dropped; the reset rides along
home = os.path.join(os.path.dirname(wt), "acct-home"); os.makedirs(home, exist_ok=True)
reset = int(time.time()) + 3000
open(os.path.join(home, "exhaustion.jsonl"), "w").write(json.dumps({"window": "five_hour", "at": time.time(), "resets_at": reset}) + "\n")
ROWS[:] = [{"label": "acct-c", "home": home}]
go(t.tip, state=dict(done, account=home), stt=dict(st, account=home))
assert tail(calls[0]) == ["--by", "chain", "--rule", "D", "--skip-login", "acct-c", "--skip-until", str(reset)], calls
go(t.tip, state=dict(done, account="/nowhere/.claude-x"), stt=dict(st, account="/nowhere/.claude-x"))
assert tail(calls[0]) == ["--by", "chain", "--rule", "D"], calls
# no own exhaustion row, a copied one (another seat's) aside: the registry row's own reading of the window
os.remove(os.path.join(home, "exhaustion.jsonl"))
reg = int(time.time()) + 1200
ROWS[:] = [{"label": "acct-c", "home": home, "limits": {"five_hour_resets": reg, "seven_day_resets": reg + 86400}}]
go(t.tip, state=dict(done, account=home), stt=dict(st, account=home))
assert tail(calls[0])[-2:] == ["--skip-until", str(reg)], calls
go(t.tip, stop="no-landing You've hit your weekly limit · resets Mon", state=dict(done, account=home), stt=dict(st, account=home))
assert tail(calls[0])[-2:] == ["--skip-until", str(reg + 86400)], calls
ROWS[:] = []
print("label-mapped")
# the gate is the relaunch switches alone: a tick with no lander roads (helm's LANDER_ROADS) does not stop the re-put
with patch.object(af.common, "autofinish_armed", return_value={"by": "t"}):
    assert af.relaunch_gate_off() is None
with patch.object(af.common, "autofinish_armed", return_value=None), patch.object(af.common, "autofinish_landings", return_value=None, create=True):
    assert af.relaunch_gate_off()
print("gate")
# the skip lapses with the window: live_skip
ns = lambda **k: type("A", (), dict({"by": "chain", "skip_login": ["acct-c"], "skip_until": None}, **k))()
assert af.live_skip(ns(skip_until=time.time() + 60)) == ["acct-c"] and af.live_skip(ns(skip_until=time.time() - 1)) == [] \
    and af.live_skip(ns()) == ["acct-c"] and af.live_skip(type("A", (), dict(by="sweep", skip_login=["x"]))()) == []
print("lapses")
r = go(t.tip, state=dict(done, account="oauth-token"), stt=dict(st, account="oauth-token"))
assert tail(calls[0]) == ["--by", "chain", "--rule", "D"], calls
print("token-no-skip")
# a lifetime-cap cut (finish-turn-end): the fleet with no login left out; never the limit road; never mid-rebase
CUT = "no-landing Cut at its lifetime cap while still at work (max lifetime 8.0 h)"
r = go(t.tip, stop=CUT)
assert r and " cut-reput " in r and tail(calls[0]) == ["--by", "chain", "--rule", "D"], (r, calls)
assert go("0" * 40, stop=CUT) is None and not calls, calls
busy = os.path.join(t.gitdir, "rebase-merge")
os.makedirs(busy)
try:
    assert go(t.tip, stop=CUT) is None and not calls, calls
    assert go(t.tip) is None and not calls, calls   # a limit stop mid-rebase too
finally:
    os.rmdir(busy)
with patch.object(af, "last_stop", return_value=CUT):
    assert af.chain_refusal(t, dict(done, tip=t.tip), claimed=False) is None
# a check the cap cut, still running, holds the re-put (the tick's); one that ended does not
# (a pid counts while dispatch-rc's checks_on still reads it as this worktree's check: a reused number does not)
real_rc = af.load_bin("dispatch-rc")
def rc_with(live):
    return type("RC", (), {"checks_on": staticmethod(lambda wt, strict=False: live), "JOB_ENV": real_rc.JOB_ENV})
with patch.object(af, "run_record", return_value=("p", {"cut": {"checks": [{"pid": 4242}]}})), \
        patch.object(af, "load_bin", return_value=rc_with([{"pid": 4242, "out": None}])):
    assert go(t.tip, stop=CUT) is None and not calls, calls
# ps unread (checks_on strict raises): a check may still run, so the re-put holds
def rc_unread(wt, strict=False):
    if strict:
        raise OSError("ps refused")
    return []
with patch.object(af, "run_record", return_value=("p", {"cut": {"checks": [{"pid": 4242}]}})), \
        patch.object(af, "load_bin", return_value=type("RC", (), {"checks_on": staticmethod(rc_unread),
                                                                    "JOB_ENV": real_rc.JOB_ENV})):
    assert go(t.tip, stop=CUT) is None and not calls, calls
with patch.object(af, "run_record", return_value=("p", {"cut": {"checks": [{"pid": 4242}]}})), \
        patch.object(af, "load_bin", return_value=rc_with([{"pid": 9999, "out": None}])):
    assert go(t.tip, stop=CUT) and calls, calls
# what is a cut: a reply that never closed, from the cap's own end reason
R = {"end_reason": "max lifetime 8.0 h"}
assert af.cut_reason(R, "The check is at script 9 of 16. Still polling.") == "max lifetime 8.0 h"
assert af.cut_reason(R, "Lighthouse next: the OAuth token cases.\nStill polling.")   # a login named mid-progress
for txt in ("Two open items.\n\nSAM, THIS SESSION IS WAITING FOR YOU — two open items, above",
            "PR readied.\n\n⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — automerge lands it",
            "You've hit your Opus limit · resets 3pm", "You\u2019ve hit your limit · resets 3pm",
            "You've hit your 5-hour limit · resets 9pm", "Not logged in · Please run /login", "API Error: 500"):
    assert af.cut_reason(R, txt) is None, txt
assert af.cut_reason({"end_reason": "idle 61 min"}, "Still polling.") is None
assert af.cut_reason(dict(R, cut={"limit": "You've hit your 5-hour limit"}), "Still polling.") is None
assert af.S4_RE.match(af.CUT_WORDS) and af.CUT_RE.match(af.CUT_WORDS)
# A spontaneous quit needs an observed busy status, no requested ending, and the cap's same exclusions.
Q = {"end_reason": "claude exited by itself", "last_status": "busy"}
assert af.cut_reason(Q, "Still polling.") == Q["end_reason"]
assert af.cut_reason(Q, "The OAuth token cases.\nStill polling.")
for status in (None, "idle", "waiting", "no record"):
    assert af.cut_reason(dict(Q, last_status=status), "Still polling.") is None, status
assert af.cut_reason(dict(Q, ending="ended by dispatch --end"), "Still polling.") is None
# a person's own quit exits 0 (/exit, Ctrl-D twice) and parks; a crash, a signal or an unrecorded status is unexpected
assert af.cut_reason(dict(Q, process_exit={"status": 0, "source": "runner"}), "Still polling.") is None
for status in (1, 129, 137, 143):
    assert af.cut_reason(dict(Q, process_exit={"status": status, "source": "runner"}), "Still polling.") == Q["end_reason"], status
assert af.cut_reason(dict(Q, end_reason="ended by dispatch --end (was busy)"), "Still polling.") is None
for txt in ("API Error: 500", "Your computer went to sleep", "ECONNREFUSED at the API",
            "You've hit your weekly limit", "You've hit your Opus limit", "You've hit your limit",
            "Progress.\nYou've hit your session limit", "Not logged in · Please run /login",
            "SAM, THIS SESSION IS WAITING FOR YOU — answer needed",
            "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — CI"):
    assert af.cut_reason(Q, txt) is None, txt
QUIT = "no-landing " + af.QUIT_WORDS + " (claude exited by itself)"
assert go(t.tip, stop=QUIT) and tail(calls[0]) == ["--by", "chain", "--rule", "D"], calls
assert go("0" * 40, stop=QUIT) is None and not calls
with patch.object(af, "last_stop", return_value=QUIT), patch.object(af, "chain_spent", return_value=[]):
    assert af.chain_refusal(t, dict(done, tip=t.tip)) is None
with patch.object(af, "last_stop", return_value=QUIT), patch.object(af, "chain_spent", return_value=["prior-network"]):
    assert "1 chain relaunch" in af.chain_refusal(t, dict(done, tip=t.tip))
# Both kinds spend the same budget, including the claim already counted at enqueue.
with patch.object(af, "last_stop", return_value=CUT), patch.object(af, "chain_spent", return_value=["prior-quit"]):
    assert af.chain_refusal(t, dict(done, tip=t.tip))
    assert af.chain_refusal(t, dict(done, tip=t.tip), claimed=True) is None
with patch.object(af, "run_record", return_value=("p", Q)), patch.object(af, "last_reply", return_value="Still polling."):
    outcome, pr, gate, lines = af.read_outcome(t, sid, 0)
    assert (outcome, gate) == ("stopped", "no-landing") and lines[0].startswith(af.QUIT_WORDS), lines
# Ctrl-C, then out: the transcript's last user row says a person stopped it; one they answered since is no quit's
import json, os, tempfile
def user_row(content, **kw):
    return json.dumps(dict({"type": "user", "message": {"role": "user", "content": content}}, **kw)) + "\n"
STOPPED = user_row([{"type": "text", "text": "[Request interrupted by user for tool use]"}])
RESULT = user_row([{"type": "tool_result", "tool_use_id": "t1", "content": "[Request interrupted by user] quoted"}])
fd, rows = tempfile.mkstemp()
os.close(fd)
try:
    for text, asked in ((STOPPED, True), (user_row("[Request interrupted by user]"), True), (RESULT, False),
                        (STOPPED + user_row("go on"), False), (user_row("go on") + STOPPED + user_row("x", isMeta=True), True),
                        (user_row("go on") + user_row("[Request interrupted by user]", isSidechain=True), False), ("{torn\n", False)):
        with open(rows, "w") as f:
            f.write(text)
        with patch.object(af, "transcript", return_value=rows), patch.object(af, "run_record", return_value=("p", Q)), \
                patch.object(af, "last_reply", return_value="Still polling."):
            assert af.interrupted(sid) is asked, text
            assert af.read_outcome(t, sid, 0)[3][0].startswith(af.QUIT_WORDS) is not asked, text
finally:
    os.unlink(rows)
with patch.object(af, "transcript", return_value=None):
    assert af.interrupted(sid) is False
with patch.object(af, "chain_spent", return_value=[]), patch.object(af, "relaunch_gate_off", return_value=None), \
        patch.object(af, "git", return_value=t.tip):
    line = af.cut_retry_line(t, st, af.QUIT_WORDS)
    assert "quit by itself" in line and "relaunched once" in line and "lifetime" not in line, line
# the comment says what comes next
head = t.tip
with patch.object(af, "chain_spent", return_value=["s1"]):
    assert "relaunched before" in af.cut_retry_line(t, st)
with patch.object(af, "chain_spent", return_value=[]), patch.object(af, "relaunch_gate_off", return_value="off"):
    assert "the relaunch gate is off" in af.cut_retry_line(t, st)
with patch.object(af, "chain_spent", return_value=[]), patch.object(af, "relaunch_gate_off", return_value=None), \
        patch.object(af, "git", return_value=head):
    assert "it is relaunched once on this tip" in af.cut_retry_line(t, st)
with patch.object(af, "chain_spent", return_value=[]), patch.object(af, "relaunch_gate_off", return_value=None), \
        patch.object(af, "git", side_effect=lambda *a: head if "HEAD" in a else "0" * 40):
    assert "origin lacks its HEAD" in af.cut_retry_line(t, st)
print("lifetime-cut")
for label, kw in (("a login stop", dict(stop="no-landing Not logged in · Please run /login")),
                  ("a weekly-model limit", dict(stop="no-landing You've hit your Opus limit · resets 9pm")),
                  ("a WAITING line quoting it", dict(stop="no-landing ⏳ SAM, THIS SESSION IS WAITING — You've hit your 5-hour limit")),
                  ("a G4 stop", dict(stop="G4 ⚠ step 4")),
                  ("a lander start", dict(stt=dict(st, by="lander"))),
                  ("the gate off", dict(armed="the relaunch gate is off")),
                  ("origin unread", dict(origin=None)),
                  ("a run that went on", dict(state=dict(done, outcome="launched"))),
                  ("another session's end", dict(state=dict(done, session="x"))),
                  ("the opt-out", dict(AUTOFINISH_NO_REPUT="1"))):
    kw.setdefault("origin", t.tip)
    assert go(**kw) is None and not calls, (label, calls)
    print("none:", label)
# curated locally before the limit stop (HEAD == end_tip != start tip, origin still at start tip): limit road here, never chain
orig_tip, cur_tip, post_tip = "a" * 40, t.tip, "b" * 40
r = go(orig_tip, state=dict(done, tip=orig_tip, end_tip=cur_tip), stt=dict(st, tip=orig_tip))
assert r and tail(calls[0]) == ["--by", "lander", "--road", "limit", "--rule", "D"], calls
# curated and pushed before the limit stop (HEAD == origin == pushed != start tip): chain relaunch into the fleet
r = go(cur_tip, state=dict(done, tip=orig_tip, pushed=cur_tip, end_tip=cur_tip), stt=dict(st, tip=orig_tip))
assert r and tail(calls[0])[:6] == ["--by", "chain", "--rule", "D", "--skip-login", "acct-c"], calls
with patch.object(af, "last_stop", return_value=LIMIT):
    assert af.chain_refusal(t, dict(done, tip=orig_tip, pushed=cur_tip), claimed=False) is None
# commits added past end_tip, or a dirty tree: limit_reput leaves it alone
assert go(cur_tip, state=dict(done, tip=orig_tip, end_tip=post_tip), stt=dict(st, tip=orig_tip)) is None and not calls
dirty_f = os.path.join(wt, "untracked-dirty.tmp")
open(dirty_f, "w").write("x\n")
try:
    assert go(t.tip) is None and not calls
finally:
    os.remove(dirty_f)
print("curated-reput")
# P4 (docs/queue-stability-2026-12-15.md): a limit stop's re-put that leaves it alone says why in the day's log, and the
# stop's PR comment says what the re-put will do, never "Nothing retries on this tip"
logged = []
def declined(stop=LIMIT, gate=None, dirty=False, origin=t.tip):
    logged.clear()
    if dirty:
        open(dirty_f, "w").write("x\n")
    try:
        with patch.object(af, "read_state", return_value=done), patch.object(af, "last_stop", return_value=stop), \
                patch.object(af, "relaunch_gate_off", return_value=gate), \
                patch.object(af, "read_origin", return_value=origin), patch.object(af, "log", side_effect=logged.append):
            assert af.limit_reput(t, st) is None
    finally:
        if dirty:
            os.remove(dirty_f)
    return list(logged)
for kw, why in ((dict(gate="the relaunch gate is off"), "the relaunch gate is off"),
                (dict(dirty=True), "uncommitted work in the worktree"),
                (dict(origin=None), "origin did not answer")):
    said = declined(**kw)
    assert len(said) == 1 and " limit-reput " in said[0] and "not requeued: " + why in said[0], (kw, said)
assert not declined(stop="G4 ⚠ step 4", gate="off"), logged   # no limit stop: nothing to say
def retry(stt=st, gate=None, spent=(), origin=None, raise_=False, dead=None):
    def g(*a):
        if "status" in a:
            return ""
        return t.tip if "HEAD" in a else (origin or t.tip)
    with patch.object(af, "relaunch_gate_off", return_value=gate), \
            patch.object(af, "chain_spent", side_effect=OSError("x") if raise_ else None, return_value=list(spent)), \
            patch.object(af, "automerge_refusal", return_value=dead), patch.object(af, "git", side_effect=g):
        return af.limit_retry_line(t, stt, LIMIT.partition(" ")[2])
line = retry()
assert "goes back to the queue on this tip at once" in line and "leaving the stopped login out" in line, line
assert "acct-c" not in line, line   # a comment never names the login: its label may be an address
assert "this host's limit road starts it again" in retry(origin="0" * 40)
line = retry(origin="0" * 40, dead=af.Refusal("no automerge.yml", af.DEAD_ROAD_RC))
assert "no lander road may push here" in line and "starts it again" not in line, line
line = retry(spent=("s1", "s2"))
assert "2 chain relaunches already" in line and "nothing retries it by itself" in line, line
line = retry(gate="the relaunch gate is off")
assert "the relaunch gate is off: nothing retries it by itself" in line, line
# what the re-put leaves alone, the tick's relaunch may still take: never "nothing retries it"
def buried(on):
    t.buried = on
with patch.dict(os.environ, AUTOFINISH_NO_REPUT="1"):
    left = [(retry(), "AUTOFINISH_NO_REPUT is set")]
left.append((retry(stt=dict(st, by="lander")), "a lander road's run"))
buried(True)
try:
    left.append((retry(), "it was recorded after its waiter died"))
    said = declined()
    assert len(said) == 1 and "not requeued: it was recorded after its waiter died" in said[0], said
finally:
    buried(False)
for line, why in left:
    assert "not put back at once (" in line and why in line and "tick's relaunch may take it" in line \
        and "nothing retries" not in line, line
assert "did not read here" in retry(raise_=True)
line = retry(stt=dict(st, account="oauth-token"))
assert "goes back to the queue" in line and "leaving" not in line, line
# bury() of a run whose waiter alone died: its record and the re-put's log line are written as a buried end's
seen = []
held_f = os.path.join(os.path.dirname(t.path), "start-lock.tmp")
open(held_f, "w").close()
with patch.object(af, "take_start_lock", return_value=held_f), \
        patch.object(af, "read_state", return_value={"session": st["session"], "by": "chain"}), \
        patch.object(af, "release", return_value=[]), \
        patch.object(af, "run_record", return_value=(None, {"ended": "2026-12-15T00:00:00+00:00"})), \
        patch.object(af, "record", side_effect=lambda t_, *a, **k: seen.append(("record", t_.buried))), \
        patch.object(af, "limit_reput", side_effect=lambda t_, st_: seen.append(("reput", t_.buried))):
    assert "recorded after its waiter died" in af.bury(t, "gone")
assert seen == [("record", True), ("reput", True)] and t.buried is False, seen
print("limit-said")
# enqueue unpins a handed (or mode default/ask) usage-limit chain relaunch to the fleet, carrying chain_by="handed" and hold
enq_lines = []
real_popen = subprocess.Popen
def fake_popen(cmd, stdout=None, **kw):
    if "--queue-finish" not in cmd:
        return real_popen(cmd, stdout=stdout, **kw)
    enq_lines.append(cmd)
    if stdout is not None:
        stdout.write(json.dumps({"qid": "fleet:repo--x", "result": "queued", "rank": 1, "claimed": []}) + "\n")
    class P:
        args = cmd
        returncode = 0
        def wait(self, timeout=None): return 0
    return P()
for mode_val, hold_val, by_val, want_hold, want_cby in (
    (None, None, "handed", False, "handed"),
    ("default", None, "chain", False, None),
    ("ask", "mode is ask", "handed", True, "handed"),
):
    enq_lines.clear()
    t2 = af.Tree(wt)
    t2.warm_ended = True
    t2.ladder = (hold_val, mode_val, False, None)
    t2.asked = ("chain", False, None)
    t2.handover = (by_val == "handed", ["docs/x.md S1"] if by_val == "handed" else [])
    t2.chain_holds = False
    a2 = type("A", (), dict(on=None, rule="C", by="chain", merge=False, hold=False, digest=None,
                            skip_login=["acct-c"], skip_until=1900000000, priority=None, session=None, dry=False))()
    with patch.object(af, "finish_runs_here", return_value=True), patch.object(af, "read_origin", return_value=t2.tip), \
            patch.object(af, "fleet_held", return_value=None), \
            patch.object(af, "count_chain"), patch.object(af, "lander_after_start"), patch.object(af, "log"), \
            patch.object(af.subprocess, "Popen", side_effect=fake_popen):
        assert af.enqueue(t2, a2, by_val, " via=chain") == 0
    cmd = enq_lines[0]
    assert "--pin" not in cmd and "--prefer" not in cmd, cmd
    fin = json.loads(cmd[cmd.index("--finish") + 1])
    assert fin["by"] == "chain" and fin["skip"] == ["acct-c"] and fin["hold"] is want_hold, fin
    assert fin.get("chain_by") == want_cby, fin
    if by_val == "handed":
        assert fin.get("owed") == ["docs/x.md S1"], fin
# even when no login label could be skipped (oauth-token) or skip_until was omitted (tick's --skip-login), enqueue unpins and fills skip_until
enq_lines.clear()
t3 = af.Tree(wt); t3.warm_ended = True; t3.ladder = (None, None, False, None); t3.asked = ("chain", False, None)
t3.handover = (True, ["docs/x.md S1"]); t3.chain_holds = False
a3 = type("A", (), dict(on=None, rule="C", by="chain", merge=False, hold=False, digest=None,
                        skip_login=["acct-c"], skip_until=None, priority=None, session=None, dry=False))()
with patch.object(af, "finish_runs_here", return_value=True), patch.object(af, "read_origin", return_value=t3.tip), \
        patch.object(af, "fleet_held", return_value=None), \
        patch.object(af, "last_stop", return_value=LIMIT), patch.object(af, "read_state", return_value=done), \
        patch.object(af, "reput_skip", return_value=(["acct-c"], 1900000123)), \
        patch.object(af, "count_chain"), patch.object(af, "lander_after_start"), patch.object(af, "log"), \
        patch.object(af.subprocess, "Popen", side_effect=fake_popen):
    assert af.enqueue(t3, a3, "handed", " via=chain") == 0
    a3.skip_login = []
    assert af.enqueue(t3, a3, "handed", " via=chain") == 0
assert json.loads(enq_lines[0][enq_lines[0].index("--finish") + 1])["skip_until"] == 1900000123
assert "--pin" not in enq_lines[1] and "--prefer" not in enq_lines[1]
assert json.loads(enq_lines[1][enq_lines[1].index("--finish") + 1])["chain_by"] == "handed"
# held here (pending answers, uncommitted work, origin unproved): the limit put keeps this host first (S12's landing review)
enq_lines.clear()
with patch.object(af, "finish_runs_here", return_value=True), patch.object(af, "read_origin", return_value=t3.tip), \
        patch.object(af, "fleet_held", return_value="answers wait in its pending-answers file"), \
        patch.object(af, "last_stop", return_value=LIMIT), patch.object(af, "read_state", return_value=done), \
        patch.object(af, "reput_skip", return_value=(["acct-c"], 1900000123)), \
        patch.object(af, "count_chain"), patch.object(af, "lander_after_start"), patch.object(af, "log"), \
        patch.object(af.subprocess, "Popen", side_effect=fake_popen):
    a3.skip_login = ["acct-c"]
    assert af.enqueue(t3, a3, "handed", " via=chain") == 0
assert "--prefer" in enq_lines[0] and "--pin" not in enq_lines[0], enq_lines
# lander-limit-pin: a chain relaunch onto a ready PR (chain_holds) after a usage-limit stop stays pinned here only while
# a login here has room; with none it goes to the fleet, where another host's login clears the wait
for room, want_pin in ((False, False), (True, True), ("unsure", True)):
    enq_lines.clear()
    t4 = af.Tree(wt); t4.warm_ended = True; t4.ladder = (None, None, False, None); t4.asked = ("chain", False, None)
    t4.handover = (False, []); t4.chain_holds = True
    a4 = type("A", (), dict(on=None, rule="C", by="chain", merge=False, hold=False, digest=None,
                            skip_login=["acct-c"], skip_until=1900000000, priority=None, session=None, dry=False))()
    pick = dict(side_effect=af.NoAccount("acct-d: cooling down")) if room is False else \
        dict(side_effect=RuntimeError("pick crashed")) if room == "unsure" else dict(return_value=("acct-d", None, "room"))
    with patch.object(af, "finish_runs_here", return_value=True), patch.object(af, "read_origin", return_value=t4.tip), \
            patch.object(af, "fleet_held", return_value=None), \
            patch.object(af, "last_stop", return_value=LIMIT), patch.object(af, "read_state", return_value=done), \
            patch.object(af, "live_skip", return_value=["acct-c"]), patch.object(af, "account_pick", **pick) as picked, \
            patch.object(af, "count_chain"), patch.object(af, "lander_after_start"), patch.object(af, "log"), \
            patch.object(af.subprocess, "Popen", side_effect=fake_popen):
        assert af.enqueue(t4, a4, "chain", " via=chain") == 0
    assert picked.call_args[1].get("skip") == ["acct-c"] and picked.call_args[1].get("cached") is True, picked.call_args
    cmd = enq_lines[0]
    assert ("--pin" in cmd) is want_pin, (room, cmd)
    if want_pin:
        assert "--why=" + af.CHAIN_HOLD_WHY in cmd, cmd
    else:
        assert "--prefer" not in cmd, cmd
# a pick that cannot answer under the skip (no account tool, a failed pick, no registry) is no verdict: the real
# account_pick raises PickUnanswered there, and the pin stays (the landing review)
for acct, reply in ((None, None), ("account", subprocess.CompletedProcess(["account"], 1, "", "picker failed")),
                    ("account", subprocess.CompletedProcess(["account"], 4, "", "no registry"))):
    enq_lines.clear()
    with patch.dict(os.environ):
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        with patch.object(af, "finish_runs_here", return_value=True), patch.object(af, "read_origin", return_value=t4.tip), \
                patch.object(af, "fleet_held", return_value=None), \
                patch.object(af, "last_stop", return_value=LIMIT), patch.object(af, "read_state", return_value=done), \
                patch.object(af, "live_skip", return_value=["acct-c"]), patch.object(af, "ACCOUNT", acct), \
                patch.object(af.common, "run_group", return_value=reply), \
                patch.object(af, "count_chain"), patch.object(af, "lander_after_start"), patch.object(af, "log"), \
                patch.object(af.subprocess, "Popen", side_effect=fake_popen):
            assert af.enqueue(t4, a4, "chain", " via=chain") == 0
    assert "--pin" in enq_lines[0] and "--why=" + af.CHAIN_HOLD_WHY in enq_lines[0], (acct, reply, enq_lines)
# a chain relaunch onto a ready PR with no limit stop keeps its pin, and asks no pick
enq_lines.clear()
a4.skip_login = []
with patch.object(af, "finish_runs_here", return_value=True), patch.object(af, "read_origin", return_value=t4.tip), \
        patch.object(af, "fleet_held", return_value=None), \
        patch.object(af, "last_stop", return_value="no-landing API Error: 500 Internal server error"), \
        patch.object(af, "read_state", return_value=done), \
        patch.object(af, "account_pick", side_effect=AssertionError("a pick for a relaunch no limit stopped")), \
        patch.object(af, "count_chain"), patch.object(af, "lander_after_start"), patch.object(af, "log"), \
        patch.object(af.subprocess, "Popen", side_effect=fake_popen):
    assert af.enqueue(t4, a4, "chain", " via=chain") == 0
assert "--pin" in enq_lines[0], enq_lines
print("limit-chain-unpinned")
# fleet_held: a held_here that raises is no verdict, and holds
class DQ:
    def __init__(self, r): self.r = r
    def held_here(self, repo, branch, evidence=False):
        if isinstance(self.r, Exception): raise self.r
        return self.r
for r, want in ((None, None), ("answers wait", "answers wait"), (RuntimeError("git timed out"), "could not judge (git timed out)")):
    with patch.object(af, "load_bin", return_value=DQ(r)):
        assert af.fleet_held(t3) == want, (r, af.fleet_held(t3))
print("fleet-held")
# the chain cap counts a stop's lineage: a relaunch on the stop's curated end_tip keeps the count of the tip it stopped from
lin = af.Tree(wt)
A, A2 = "a" * 40, lin.tip
cf = os.path.join(lin.state_dir, af.CHAIN)
saved = open(cf).read() if os.path.exists(cf) else None
try:
    with open(cf, "w") as f:
        json.dump({"tip": A, "sessions": ["s1", "s2"]}, f)
    stop_curated = dict(done, tip=A, end_tip=A2)
    assert af.chain_runs(lin, stop_curated) == ["s1", "s2"], af.chain_runs(lin, stop_curated)
    assert af.chain_runs(lin) == [] and af.chain_runs(lin, dict(done, tip="c" * 40)) == []
    with patch.object(af, "last_stop", return_value=LIMIT):
        assert "2 chain relaunches" in (af.chain_refusal(lin, stop_curated) or ""), af.chain_refusal(lin, stop_curated)
    af.count_chain(lin, stop_curated, "s3")
    assert json.load(open(cf)) == {"tip": A2, "sessions": ["s1", "s2", "s3"]}
finally:
    if saved is None:
        os.remove(cf)
    else:
        open(cf, "w").write(saved)
print("chain-lineage")
# review round 2 regressions:
# (a) record() omits end_tip when HEAD == tip (contract keys unchanged), writes end_tip when HEAD moved, and keeps prev_stop on REFUSED_GATES
rec_written = []
with patch.object(af, "RECORD", "reput-record.tmp"), \
        patch.object(af, "read_outcome", return_value=("stopped", None, "G4", ["held"])), \
        patch.object(af, "comment", return_value=(None, "")), \
        patch.object(af, "landing_fields", return_value={"base": "main", "base_tip": "c" * 40}), \
        patch.object(af, "automerge_at_end", return_value=None), \
        patch.object(af, "finished_word"), patch.object(af, "rotation_row", return_value=None), \
        patch.object(af, "write_state", side_effect=lambda _t, s: rec_written.append(af.contract(dict(s)))), \
        patch.object(af, "log"):
    af.record(t, {"started": "2026-11-14T00:00:00Z", "session": sid, "tip": t.tip, "by": "typed", "rule": "C",
                  "window": "w", "account": "acct-c", "_prev_stop": {"session": "old"}}, 0, 0, None, [], end_tip=t.tip)
    af.record(t, {"started": "2026-11-14T00:00:00Z", "session": sid, "tip": "a" * 40, "by": "typed", "rule": "C",
                  "window": "w", "account": "acct-c"}, 0, 0, None, [], end_tip=t.tip)
    af.record(t, {"started": "2026-11-14T00:00:00Z", "session": sid, "tip": "a" * 40, "by": "typed", "rule": "C",
                  "window": "w", "account": "acct-c"}, 0, 0, None, [])
try:
    os.remove(os.path.join(t.common, "claude", "reput-record.tmp"))
except OSError:
    pass
assert list(rec_written[0].keys()) == ["started", "session", "tip", "by", "rule", "window", "account",
                                       "ended", "outcome", "pr", "gate", "base", "base_tip",
                                       "hold_cause", "size_pair", "band", "split_band", "band_version",
                                       "landing_road", "split_landing_road"], rec_written[0]
assert rec_written[1].get("end_tip") == t.tip, rec_written[1]
assert "end_tip" not in rec_written[2], rec_written[2]   # no trusted snapshot: never infer one from a later HEAD
# S8: neither a later writer nor a later commit in this session supplies the readied head.
ready_path = os.path.join(t.state_dir, af.STATE)
ready_before = open(ready_path).read() if os.path.isfile(ready_path) else None
with open(ready_path, "w") as f:
    json.dump(dict(session=sid, ready_branch=t.branch, ready_pr=7, ready_head="a" * 40), f)
assert af.readied_head(t, "another-session", 7) is None
assert af.readied_head(t, sid, 8) is None
with patch.object(af, "RECORD", "reput-record.tmp"), \
        patch.object(af, "read_outcome", return_value=("launched", 7, None, ["Shipped: #7"])), \
        patch.object(af, "landing_fields", return_value={"pushed": "b" * 40}) as lf, \
        patch.object(af, "push_sent", return_value="b" * 7) as ps, \
        patch.object(af, "automerge_at_end", return_value=None), \
        patch.object(af, "rotation_row", return_value=None), patch.object(af, "log"), \
        patch.object(af, "write_state", side_effect=lambda _t, s: rec_written.append(af.contract(dict(s)))), \
        patch.object(af, "queue_word", return_value=(0, "landing", "")) as word:
    rec_written.clear()
    af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3),
              0, 0, None, [], end_tip="b" * 40)
    saved = rec_written[0]
    assert saved["ready_head"] == "a" * 40, saved
    args = word.call_args.args
    assert args[args.index("--actor") + 1] == "session", args   # its own end, whoever started it (queue-root-cause S15)
    assert args[args.index("--head") + 1] == "a" * 40, args
    assert args[args.index("--pr") + 1] == "7", args
    assert args[args.index("--job-id") + 1] == "job-demo" and args[args.index("--lease-n") + 1] == "3", args
    assert args[args.index("--heads") + 1] == "b" * 40, args   # the head its session ended on (head-moved-own-push)
    assert saved["ready_heads"] == ["b" * 40], saved
    # head-moved-own-push: every head this session readied rides beside the last, and the head it ended on
    with open(ready_path, "w") as f:
        json.dump(dict(session=sid, ready_branch=t.branch, ready_pr=7, ready_head="a" * 40,
                       ready_heads=["d" * 40, "x", "a" * 40]), f)
    rec_written.clear()
    af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3, ready_heads=["e" * 40]),
              0, 0, None, [], end_tip="b" * 40)
    args = word.call_args.args
    assert args[args.index("--head") + 1] == "a" * 40, args
    assert args[args.index("--heads") + 1] == "d" * 40 + "," + "b" * 40, args
    assert rec_written[0]["ready_heads"] == ["d" * 40, "b" * 40], rec_written[0]
    # no receipt of this session: no heads, an earlier record's list included
    with open(ready_path, "w") as f:
        json.dump(dict(session="another-session", ready_branch=t.branch, ready_pr=7, ready_head="a" * 40,
                       ready_heads=["d" * 40]), f)
    rec_written.clear()
    af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3, ready_heads=["e" * 40]),
              0, 0, None, [], end_tip="b" * 40)
    args = word.call_args.args
    assert "--heads" not in args and args[args.index("--head") + 1] == "", args
    assert "ready_heads" not in rec_written[0], rec_written[0]
    # the head it ended on, but not one its own push sent (the checkpoint hook's push, a stranger's): never owned
    with open(ready_path, "w") as f:
        json.dump(dict(session=sid, ready_branch=t.branch, ready_pr=7, ready_head="a" * 40), f)
    for sent, pushed in ((None, "b" * 40), ("c" * 7, "c" * 40), ("c" * 7, None)):
        ps.return_value, lf.return_value = sent, {"pushed": pushed}
        rec_written.clear()
        af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3),
                  0, 0, None, [], end_tip="b" * 40)
        args = word.call_args.args
        assert "--heads" not in args and args[args.index("--head") + 1] == "a" * 40, (sent, pushed, args)
        assert "ready_heads" not in rec_written[0], rec_written[0]
    # its own last push sent the head it ended on, and its merge deleted the branch before the session ended (origin
    # reads no head: `pushed` unknown), or a later push moved origin on: still its own head (regatta#1542, 2026-12-15:
    # readied 6f7ed6c, rebased and pushed f115246 itself, merged there, parked "head moved" before this)
    ps.return_value = "b" * 9
    for pushed in (None, "c" * 40):
        lf.return_value = {"pushed": pushed}
        rec_written.clear()
        af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3),
                  0, 0, None, [], end_tip="b" * 40)
        args = word.call_args.args
        assert args[args.index("--head") + 1] == "a" * 40 and args[args.index("--heads") + 1] == "b" * 40, (pushed, args)
        assert rec_written[0]["ready_heads"] == ["b" * 40], rec_written[0]
    # an up-to-date last push sent nothing: origin's head equals the end, but the hook may have pushed it
    lf.return_value = {"pushed": "b" * 40}
    ps.return_value = af.UP_TO_DATE
    rec_written.clear()
    af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3),
              0, 0, None, [], end_tip="b" * 40)
    assert "--heads" not in word.call_args.args, word.call_args.args
    # ci-push-head-owned (logbook #2762): check --ci's pushed heads ride in ready_heads and prove done: landed,
    # while a foreign head still parks person-class head moved (R5); wrong branch or no ready receipt owns nothing
    ci_head = "6" * 40
    foreign_head = "7" * 40
    with open(ready_path, "w") as f:
        json.dump(dict(session=sid, ready_branch=t.branch, ready_pr=7, ready_head="a" * 40,
                       ci_pushed_branch=t.branch, ci_pushed_heads=[ci_head]), f)
    ps.return_value = None
    lf.return_value = {"pushed": None}
    rec_written.clear()
    af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3),
              0, 0, None, [], end_tip=ci_head)
    args = word.call_args.args
    assert args[args.index("--head") + 1] == "a" * 40, args
    assert args[args.index("--heads") + 1] == ci_head, args
    assert rec_written[0]["ready_heads"] == [ci_head], rec_written[0]
    # End-to-end through dispatch-queue's ledger: check-pushed head proves done: landed; foreign head parks head moved
    _prev_dwb, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        dq = af.common.load_source("dq_ci_push", os.path.join(os.path.dirname(af.__file__), "dispatch-queue"))
    finally:
        sys.dont_write_bytecode = _prev_dwb
    def _ledger_entry():
        e = {"id": "p1", "key": "repo--demo", "repo": t.primary, "branch": t.branch, "topic": "demo",
             "state": "queued", "priority": "normal", "queued_at": 100, "put_at": 100, "by": "s", "from": "host-a",
             "attempts": 0, "session": "", "args": [], "env": {}, "needs": ["finish-queue"], "kind": "finish",
             "tip": "a" * 40, "job_id": "job-demo", "step": 1, "step_since": 0, "history": [], "lease_n": 0}
        E = {"repo--demo": e}
        assert dq.apply_op(E, {"op": "claim", "key": "repo--demo", "host": "host-a", "at": 200, "job": "j", "hw": 0})[0]
        assert dq.apply_op(E, {"op": "set", "key": "repo--demo", "fields": {"state": "running", "session": sid, "started": 210}})[0]
        res = dq.apply_op(E, {"op": "finish-result", "key": "repo--demo", "job_id": "job-demo", "n": 1,
                              "session": sid, "outcome": "launched", "gate": "", "pr": 7,
                              "head": args[args.index("--head") + 1], "heads": args[args.index("--heads") + 1], "at": 300})
        assert res == (True, "landing"), res
        return E
    E_ok = _ledger_entry()
    r_ok = dq.apply_op(E_ok, {"op": "prove", "key": "repo--demo", "job_id": "job-demo", "at": 400,
                              "proof": {"head": ci_head, "pr": 7}})
    assert r_ok == (True, "done") and E_ok["repo--demo"]["proof"]["road"] == "landed", (r_ok, E_ok)
    E_bad = _ledger_entry()
    r_bad = dq.apply_op(E_bad, {"op": "prove", "key": "repo--demo", "job_id": "job-demo", "at": 400,
                                "proof": {"head": foreign_head, "pr": 7}})
    assert r_bad == (True, "parked") and E_bad["repo--demo"]["park"]["cls"] == "person" \
        and E_bad["repo--demo"]["park"]["code"] == "head moved", (r_bad, E_bad)
    # Wrong ci_pushed_branch is ignored
    with open(ready_path, "w") as f:
        json.dump(dict(session=sid, ready_branch=t.branch, ready_pr=7, ready_head="a" * 40,
                       ci_pushed_branch="claude/other/branch", ci_pushed_heads=[ci_head]), f)
    rec_written.clear()
    af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3),
              0, 0, None, [], end_tip=ci_head)
    assert "--heads" not in word.call_args.args and "ready_heads" not in rec_written[0], (word.call_args.args, rec_written[0])
    # record() waits on autofinish.json.rw.lock so a concurrent check push finishes before record reads the receipt
    lock_path = os.path.join(t.state_dir, af.STATE_RW_LOCK)
    held_f = os.path.join(t.state_dir, "rec-rw.held")
    go_f = os.path.join(t.state_dir, "rec-rw.go")
    for fp in (held_f, go_f):
        if os.path.exists(fp):
            os.remove(fp)
    with open(ready_path, "w") as f:
        json.dump(dict(session=sid, ready_branch=t.branch, ready_pr=7, ready_head="a" * 40), f)
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import fcntl, json, sys, time; from pathlib import Path\n"
         "lk = open(sys.argv[1], 'a'); fcntl.flock(lk.fileno(), fcntl.LOCK_EX)\n"
         "Path(sys.argv[2]).write_text('1')\n"
         "d = time.monotonic() + 10\n"
         "while not Path(sys.argv[3]).exists() and time.monotonic() < d: time.sleep(0.02)\n"
         "p = Path(sys.argv[4]); row = json.loads(p.read_text())\n"
         "row.update(ci_pushed_branch=sys.argv[5], ci_pushed_heads=[sys.argv[6]])\n"
         "p.write_text(json.dumps(row) + '\\n'); lk.close()\n",
         lock_path, held_f, go_f, ready_path, t.branch, ci_head])
    try:
        dl = time.monotonic() + 10
        while not os.path.exists(held_f) and time.monotonic() < dl:
            time.sleep(0.02)
        assert os.path.exists(held_f)
        def _release():
            time.sleep(0.15)
            open(go_f, "w").write("1")
        import threading as _thr
        rt = _thr.Thread(target=_release)
        rt.start()
        rec_written.clear()
        af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3),
                  0, 0, None, [], end_tip=ci_head)
        rt.join(timeout=10)
        assert holder.wait(timeout=10) == 0
    finally:
        open(go_f, "w").write("1")
        holder.wait(timeout=10)
        for fp in (held_f, go_f):
            if os.path.exists(fp):
                os.remove(fp)
    assert word.call_args.args[word.call_args.args.index("--heads") + 1] == ci_head, word.call_args.args
# landing-workflow-scope: a G11 stop GitHub refused for the token's want of the workflow scope is the host's fault,
# said to the queue as `finished --fault workflow-scope` (it queues the entry again elsewhere); any other stop is not
REFUSED = ("remote: refusing to allow an OAuth App to create or update workflow `.github/workflows/check.yml` "
           "without `workflow` scope")
wf_tx = os.path.join(t.common, "claude", "wf-transcript.jsonl")


def wf_transcript(rows):
    with open(wf_tx, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def wf_turn(tid, cmd, body, side=False):
    use = {"isSidechain": side, "message": {"content": [{"type": "tool_use", "name": "Bash", "id": tid,
                                                         "input": {"command": cmd}}]}}
    res = {"isSidechain": side, "message": {"content": [{"type": "tool_result", "tool_use_id": tid,
                                                         "content": [{"type": "text", "text": body}]}]}}
    return [use, res]


with patch.object(af, "transcript", return_value=wf_tx), patch.object(af, "tree_changes_workflow", return_value=True):
    wf_transcript(wf_turn("p1", "git push --force-with-lease=refs/heads/b:%s -u origin b" % ("a" * 40),
                          "To github.com:o/r.git\n ! [remote rejected] b -> b (" + REFUSED + ")"))
    assert af.push_refused_workflow("s") is True
    assert af.host_fault(t, "s", "stopped", "G11", ["⚠ step 11 — the push was refused"]) == "workflow-scope"
    assert af.host_fault(t, "s", "stopped", "G1", ["⚠ step 1"]) is None          # only a push or merge stop (G11)
    assert af.host_fault(t, "s", "launched", None, []) is None
    # the words in a diff or a log the session printed are no push's answer; a subagent's push is not the session's
    wf_transcript(wf_turn("d1", "git diff origin/main", "+# " + REFUSED)
                  + wf_turn("p2", "git push -u origin b", REFUSED, side=True))
    assert af.push_refused_workflow("s") is False
    assert af.host_fault(t, "s", "stopped", "G11", ["⚠ step 11 — rebase conflict"]) is None
    # a command that only names the words (a grep of a diff) is no push, though its output carries the refusal's lines
    wf_transcript(wf_turn("g1", "git -C /wt diff origin/main...HEAD | grep -n -e push -e scope",
                          " ! [remote rejected] b -> b (" + REFUSED + ")"))
    assert af.push_refused_workflow("s") is False
    # a push whose answer only quotes the words in prose, not in git's shape, is no refusal either
    wf_transcript(wf_turn("p3", "git -C /wt push -u origin b", "Everything up-to-date\n+# " + REFUSED))
    assert af.push_refused_workflow("s") is False
    wf_transcript(wf_turn("p4", "git -C /wt push -u origin b", "To github.com:o/r.git\n ! [remote rejected] b -> b ("
                          + REFUSED + ")"))
    assert af.push_refused_workflow("s") is True
    # the stop's own lines quoting GitHub's reply say it too (the incident's stop said it in prose)
    assert af.host_fault(t, "s", "stopped", "G11", ["⚠ step 11 — the push was refused. GitHub's exact reply: "
                                                 "`refusing to allow an OAuth App to create or update workflow "
                                                 "check.yml without workflow scope`"]) == "workflow-scope"
    assert af.host_fault(t, "s", "stopped", "G11", ["refusing to allow a Personal Access Token to create or update "
                                                 "workflow x"]) == "workflow-scope"
with patch.object(af, "transcript", return_value=wf_tx), patch.object(af, "tree_changes_workflow", return_value=False):
    # a tree that changes no workflow file met no such refusal, whatever its stop quotes (G11 covers rebase and merge)
    assert af.host_fault(t, "s", "stopped", "G11", ["⚠ step 11 — " + REFUSED]) is None
with patch.object(af, "transcript", return_value=os.path.join(t.common, "claude", "no-such-transcript.jsonl")):
    assert af.push_refused_workflow("s") is False
os.remove(wf_tx)
with patch.object(af, "RECORD", "reput-record.tmp"), \
        patch.object(af, "comment", return_value=(None, "")), \
        patch.object(af, "landing_fields", return_value={}), patch.object(af, "push_refused_workflow", return_value=False), \
        patch.object(af, "tree_changes_workflow", return_value=True), \
        patch.object(af, "automerge_at_end", return_value=None), \
        patch.object(af, "rotation_row", return_value=None), patch.object(af, "log"), \
        patch.object(af, "write_state"), \
        patch.object(af, "queue_word", return_value=(0, "queued", "")) as word:
    for said, want in ((["⚠ step 11 — push refused: " + REFUSED], ["--fault", "workflow-scope"]),
                       (["⚠ step 11 — rebase conflict"], [])):
        with patch.object(af, "read_outcome", return_value=("stopped", None, "G11", said)):
            af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3), 0, 0, None, [],
                      end_tip=t.tip)
            args = list(word.call_args.args)
            t.buried = True   # a dead waiter's end, recorded by bury(): the sweep's move (queue-root-cause S15)
            af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3), 0, 0, None, [],
                      end_tip=t.tip)
            t.buried = False
        dead = word.call_args.args
        assert (args[args.index("--actor") + 1], dead[dead.index("--actor") + 1]) == ("session", "sweep"), (args, dead)
        got = args[args.index("--fault"):args.index("--fault") + 2] if "--fault" in args else []
        assert got == want and args[args.index("--gate") + 1] == "G11", (said, args)
    # a held landing's G11 is "held" by then: the owner's tap, never a host's fault
    with patch.object(af, "read_outcome", return_value=("stopped", None, "G11", ["⚠ step 11 — " + REFUSED])):
        af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3, hold="ladder"),
                  0, 0, None, [], end_tip=t.tip)
    assert "--fault" not in word.call_args.args, word.call_args.args
    # unmocked gate_of -> host_fault when the step-11 line omits "push"/"remote:" around workflow check.yml
    wf_bare = "⚠ step 11 — " + REFUSED.replace("remote: ", "")
    assert af.gate_of(wf_bare) == "G11"
    assert af.host_fault(t, "s1", "stopped", af.gate_of(wf_bare), [wf_bare]) == "workflow-scope"
    wf_label = "⚠ step 11.2 — check: failed, the push was refused: " + REFUSED.replace("remote: ", "")
    assert af.host_fault(t, "s1", "stopped", af.gate_of(wf_label), [wf_label]) == "workflow-scope"
    with patch.object(af, "run_record", return_value=("fixture", {"ended": 1})), \
            patch.object(af, "last_reply", return_value=wf_bare):
        af.record(t, dict(st, queue="fleet:repo--demo", queue_job_id="job-demo", queue_lease_n=3), 0, 0, None, [],
                  end_tip=t.tip)
    wf_args = list(word.call_args.args)
    assert wf_args[wf_args.index("--gate") + 1] == "G11" and wf_args[wf_args.index("--fault") + 1] == "workflow-scope", wf_args
print("workflow-scope host fault")
os.remove(os.path.join(t.common, "claude", "reput-record.tmp"))
if ready_before is None:
    os.remove(ready_path)
else:
    with open(ready_path, "w") as f:
        f.write(ready_before)
# An up-to-date push has no named SHA: a later writer's HEAD on origin is not the stopped session's push.
with patch.object(af, "RECORD", "reput-record.tmp"), \
        patch.object(af, "read_outcome", return_value=("stopped", None, "no-landing", ["You've hit your 5-hour limit"])), \
        patch.object(af, "comment", return_value=(None, "")), patch.object(af, "main_of", return_value="main"), \
        patch.object(af, "remote_heads", return_value={t.branch: "c" * 40, "main": "a" * 40}), \
        patch.object(af, "push_sent", return_value=af.UP_TO_DATE), patch.object(af, "automerge_at_end", return_value=None), \
        patch.object(af, "finished_word"), patch.object(af, "rotation_row", return_value=None), patch.object(af, "log"), \
        patch.object(af, "git", side_effect=lambda path, *args: "" if args[0] == "status" else "c" * 40), \
        patch.object(af, "write_state", side_effect=lambda _t, s: rec_written.append(af.contract(dict(s)))):
    for captured in ("b" * 40, None, "c" * 40):
        rec_written.clear()
        af.record(t, dict(st, tip="a" * 40), 0, 0, None, [], end_tip=captured)
        saved = rec_written[0]
        assert saved.get("pushed") == ("c" * 40 if captured == "c" * 40 else None), saved
        if captured != "c" * 40:
            later = af.Tree.__new__(af.Tree)
            later.__dict__.update(vars(t), tip="c" * 40)
            assert af.chain_refusal(later, saved), saved
            with patch.object(af, "read_state", return_value=saved), patch.object(af, "last_stop", return_value=LIMIT), \
                    patch.object(af, "relaunch_gate_off", return_value=None), patch.object(af, "read_origin", return_value="c" * 40), \
                    patch.object(af.subprocess, "run") as retried:
                assert af.limit_reput(later, saved) is None
                retried.assert_not_called()
os.remove(os.path.join(t.common, "claude", "reput-record.tmp"))
print("pushed-snapshot")
rec_written.clear()
with patch.object(af, "read_outcome", return_value=("never-started", None, "refused", ["busy"])), \
        patch.object(af, "finished_word"), patch.object(af, "rotation_row", return_value=None), \
        patch.object(af, "write_state", side_effect=lambda _t, s: rec_written.append(af.contract(dict(s)))), \
        patch.object(af, "log"):
    af.record(t, {"started": "2026-11-14T00:00:00Z", "session": sid, "tip": t.tip, "by": "chain", "rule": "C",
                  "window": "w", "account": "acct-d", "_prev_stop": dict(done)}, 0, 3, "refused", [])
assert rec_written[0].get("prev_stop", {}).get("account") == "acct-c", rec_written[0]
# (b) REFUSED_GATES unwrap (Finding 1) & reset-window clearing (Finding 2) across reput_skip, enqueue, and live_skip
open(os.path.join(home, "exhaustion.jsonl"), "w").write(
    json.dumps({"window": "five_hour", "at": time.time() - 18000, "resets_at": int(time.time()) - 600}) + "\n")
ROWS[:] = [{"label": "acct-c", "home": home}]
with patch.object(af, "cached_limit_rows", return_value=ROWS), patch.object(af, "last_stop", return_value=LIMIT), \
        patch.object(af, "read_state", return_value=dict(done, started="2026-11-14T00:00:00+00:00")):
    assert af.reput_skip(dict(done, started="2026-11-14T00:00:00+00:00"), LIMIT) == ([], None)
    a_reset = ns(skip_login=["acct-c"], skip_until=None)
    assert af.live_skip(a_reset, t) == []
    enq_lines.clear()
    with patch.object(af, "finish_runs_here", return_value=True), patch.object(af, "read_origin", return_value=t3.tip), \
        patch.object(af, "fleet_held", return_value=None), \
            patch.object(af, "count_chain"), patch.object(af, "lander_after_start"), patch.object(af, "log"), \
            patch.object(af.subprocess, "Popen", side_effect=fake_popen):
        a3.skip_login, a3.skip_until = ["acct-c"], None
        assert af.enqueue(t3, a3, "handed", " via=chain") == 0
    fin_reset = json.loads(enq_lines[0][enq_lines[0].index("--finish") + 1])
    assert "skip" not in fin_reset and "skip_until" not in fin_reset, fin_reset
fut_reset = int(time.time()) + 2400
open(os.path.join(home, "exhaustion.jsonl"), "w").write(
    json.dumps({"window": "five_hour", "at": time.time(), "resets_at": fut_reset}) + "\n")
refused_with_prev = {"session": "s-ref", "tip": t.tip, "by": "handed", "rule": "D", "account": "acct-d",
                     "ended": "2026-11-14T00:05:00Z", "outcome": "never-started", "gate": "refused", "prev_stop": dict(done)}
refused_no_prev = {k: v for k, v in refused_with_prev.items() if k != "prev_stop"}
with patch.object(af, "cached_limit_rows", return_value=ROWS), patch.object(af, "last_stop", return_value=LIMIT):
    assert af.reput_skip(refused_with_prev, LIMIT) == (["acct-c"], fut_reset)
    assert af.reput_skip(refused_no_prev, LIMIT) == ([], None)
    with patch.object(af, "read_state", return_value=refused_with_prev):
        assert af.resolve_chain_skip(t, ns(skip_login=["acct-d"], skip_until=None)) == (["acct-c"], fut_reset)
    with patch.object(af, "read_state", return_value=refused_no_prev):
        assert af.resolve_chain_skip(t, ns(skip_login=["acct-d"], skip_until=None)) == ([], None)
# Inferring the stopped login's aliases and reset keeps unrelated explicit exclusions, through a claim too.
ROWS.append({"label": "acct-c-alias", "home": home})
with patch.object(af, "cached_limit_rows", return_value=ROWS), patch.object(af, "last_stop", return_value=LIMIT), \
        patch.object(af, "read_state", return_value=done):
    requested = ns(skip_login=["acct-c", "acct-b"], skip_until=None)
    assert af.resolve_chain_skip(t, requested) == (["acct-c", "acct-b", "acct-c-alias"], fut_reset)
    with patch.object(af, "own_reset_state", return_value=(True, "reset")):
        assert af.resolve_chain_skip(t, requested) == (["acct-b"], None)
    with patch.object(af, "read_state", return_value=refused_with_prev):
        corrected = af.resolve_chain_skip(t, ns(skip_login=["acct-d", "acct-b"], skip_until=None))
        assert corrected == (["acct-b", "acct-c", "acct-c-alias"], fut_reset), corrected
        explicit_refused = ns(skip_login=["acct-c", "acct-d", "acct-b"], skip_until=None)
        assert af.resolve_chain_skip(t, explicit_refused) == (["acct-c", "acct-d", "acct-b", "acct-c-alias"], fut_reset)
        with patch.object(af, "own_reset_state", return_value=(True, "reset")):
            assert af.resolve_chain_skip(t, explicit_refused) == (["acct-d", "acct-b"], None)
    with patch.object(af, "read_state", return_value=refused_no_prev):
        assert af.resolve_chain_skip(t, ns(skip_login=["acct-d", "acct-b"], skip_until=None)) == (["acct-b"], None)
    explicit = ns(skip_login=["acct-c", "acct-b"], skip_until=fut_reset)
    assert af.resolve_chain_skip(t, explicit) == (["acct-c", "acct-b"], fut_reset)
    with patch.object(af.time, "time", return_value=fut_reset + 1):
        assert af.resolve_chain_skip(t, explicit) == ([], None)
    enq_lines.clear()
    a3.skip_login, a3.skip_until = ["acct-c", "acct-b"], None
    with patch.object(af, "finish_runs_here", return_value=True), patch.object(af, "read_origin", return_value=t3.tip), \
        patch.object(af, "fleet_held", return_value=None), \
            patch.object(af, "count_chain"), patch.object(af, "lander_after_start"), \
            patch.object(af.subprocess, "Popen", side_effect=fake_popen):
        assert af.enqueue(t3, a3, "handed", " via=chain") == 0
    mixed = json.loads(enq_lines[0][enq_lines[0].index("--finish") + 1])
    assert mixed["skip"] == ["acct-c", "acct-b", "acct-c-alias"] and mixed["skip_always"] == ["acct-b"], mixed
    claimed = []
    entry = {"branch": t.branch, "tip": t.tip, "repo": t.primary, "put_at": 0, "finish": mixed}
    with patch.object(af, "queue_word", side_effect=lambda *a: (0, json.dumps(entry), "") if a[0] == "mine" else (0, "", "")), \
            patch.object(af, "queued_worktree", return_value=(wt, 0, "")), patch.object(af, "read_state", return_value=None), \
            patch.object(af.common, "autofinish_landings", return_value={"by": "test"}), \
            patch.object(af, "run_main", side_effect=lambda args: claimed.append(args) or 0), \
            patch.dict(os.environ, DISPATCH_LABEL="job-mixed"):
        assert af.queued_main(["fleet:repo--mixed", "--branch", t.branch, "--repo", t.primary]) == 0
    assert af.live_skip(claimed[0], t) == mixed["skip"]
    with patch.object(af.time, "time", return_value=fut_reset + 1):
        assert af.live_skip(claimed[0], t) == ["acct-b"]
print("skip-unrelated-kept")
os.remove(os.path.join(home, "exhaustion.jsonl"))
ROWS[:] = []
# (c) end_tip on origin without pushed set (Finding 6): limit_reput queues --by chain and chain_refusal / stopped_on accept it
end_no_push = dict(done, tip=orig_tip, end_tip=cur_tip)
r = go(cur_tip, state=end_no_push, stt=dict(st, tip=orig_tip))
assert r and tail(calls[0])[:6] == ["--by", "chain", "--rule", "D", "--skip-login", "acct-c"], calls
with patch.object(af, "last_stop", return_value=LIMIT):
    assert af.chain_refusal(t, end_no_push, claimed=False) is None
    assert af.stopped_on(t, end_no_push) is True
# (d) enqueue keeps --prefer <self_host> when origin is unreadable or push fails so dispatch-queue's held_here pins it (Finding 8)
for rem_val, push_rc in ((None, 0), ("0" * 40, 1)):
    enq_lines.clear()
    a3.skip_login, a3.skip_until = ["acct-c"], 1900000000
    with patch.object(af, "finish_runs_here", return_value=True), patch.object(af, "read_origin", return_value=rem_val), \
            patch.object(af, "is_ancestor", return_value=True), \
            patch.object(af, "quiet_git", return_value=(push_rc, "", "push denied")), \
            patch.object(af, "count_chain"), patch.object(af, "lander_after_start"), patch.object(af, "log"), \
            patch.object(af.subprocess, "Popen", side_effect=fake_popen):
        assert af.enqueue(t3, a3, "handed", " via=chain") == 0
    assert "--prefer" in enq_lines[0], (rem_val, push_rc, enq_lines[0])
# the fix round of 2026-12-15 (D1-A, D2-A): a suspended force rides on the put with its lapse; one whose lapse has
# passed asks the put to resume it (forced_resume), which judges it there; a carried force is a login, nothing beside it
for carried, susp, until, resume, want in ((None, "acct-a", 1900000000, False, {"forced_off": "acct-a", "forced_off_until": 1900000000}),
                                           (None, "acct-a", None, True, {"forced_off": "acct-a", "forced_resume": True}),
                                           (None, "acct-a", None, False, {"forced_off": "acct-a"}),
                                           ("acct-a", None, None, False, {"login": "acct-a"})):
    enq_lines.clear()
    af.FORCE_CARRIED[0], af.FORCE_SUSPENDED[0], af.FORCE_SUSPENDED_UNTIL[0], af.FORCE_RESUME[0] = carried, susp, until, resume
    with patch.object(af, "finish_runs_here", return_value=True), patch.object(af, "read_origin", return_value=t3.tip), \
            patch.object(af, "fleet_held", return_value=None), patch.object(af, "count_chain"), \
            patch.object(af, "lander_after_start"), patch.object(af.subprocess, "Popen", side_effect=fake_popen):
        assert af.enqueue(t3, a3, "handed", " via=chain") == 0
    put = json.loads(enq_lines[0][enq_lines[0].index("--finish") + 1])
    got = {k: put[k] for k in ("login", "forced_off", "forced_off_until", "forced_resume") if k in put}
    assert got == want, (carried, susp, until, resume, got)
af.FORCE_CARRIED[0], af.FORCE_SUSPENDED[0], af.FORCE_SUSPENDED_UNTIL[0], af.FORCE_RESUME[0] = None, None, None, False
print("handed-unpinned")
# logbook #3427: on a finish-capable host whose landing switch is off, a handed build with a ladder hold unpins with
# hold=True and omits --prefer / meta["prefer"] so armed peers claim without PREFER_GRACE; a failed queue put prints
# run again: and refuses rather than calling start_here(); and start() with no queue home refuses local start_here().
import contextlib as _cl, io as _io
enq_lines.clear()
t_h = af.Tree(wt); t_h.warm_ended = True; t_h.ladder = ("a binary (blob.bin)", "default", False, None)
t_h.asked = ("handed", False, None); t_h.handover = (True, []); t_h.chain_holds = False
a_h = type("A", (), dict(on=None, rule="C", by="handed", merge=False, hold=False, digest=None,
                         priority=None, session=None, dry=False, finish_spec=False))()
with patch.object(af, "finish_runs_here", return_value=True), patch.object(af.common, "autofinish_landings", return_value=None), \
        patch.object(af, "read_origin", return_value=t_h.tip), patch.object(af, "log"), \
        patch.object(af, "fleet_held", return_value=None), \
        patch.object(af.subprocess, "Popen", side_effect=fake_popen):
    assert af.enqueue(t_h, a_h, "handed", "") == 0
cmd_h = enq_lines[0]
assert "--pin" not in cmd_h and "--prefer" not in cmd_h, cmd_h
fin_h = json.loads(cmd_h[cmd_h.index("--finish") + 1])
assert fin_h["by"] == "handed" and fin_h["hold"] is True and fin_h["merge"] is False, fin_h
# finish-spec mode on the same disarmed host also unpins with hold=True and empty prefer
a_hs = type("A", (), dict(on=None, rule="C", by="handed", merge=False, hold=False, digest=None,
                          priority=None, session=None, dry=False, finish_spec=True))()
spec_buf = _io.StringIO()
with patch.object(af, "finish_runs_here", return_value=True), patch.object(af.common, "autofinish_landings", return_value=None), \
        patch.object(af, "read_origin", return_value=t_h.tip), patch.object(af, "fleet_held", return_value=None), \
        _cl.redirect_stdout(spec_buf):
    assert af.enqueue(t_h, a_hs, "handed", "") == 0
spec_d = json.loads(spec_buf.getvalue().strip().splitlines()[-1])
assert spec_d["meta"]["host"] == "" and spec_d["meta"]["prefer"] == "", spec_d
assert spec_d["finish"]["hold"] is True and spec_d["finish"]["merge"] is False, spec_d
# queue put failure (exit 6, empty JSON) on a disarmed finish-capable host refuses with run again:, never start_here()
def fail_popen(cmd, stdout=None, **kw):
    if "--queue-finish" not in cmd:
        return real_popen(cmd, stdout=stdout, **kw)
    if stdout is not None:
        stdout.write("home unreachable\n")
    class P:
        args = cmd
        returncode = 6
        def wait(self, timeout=None): return 6
    return P()
fail_buf = _io.StringIO()
with patch.object(af, "finish_runs_here", return_value=True), patch.object(af.common, "autofinish_landings", return_value=None), \
        patch.object(af, "read_origin", return_value=t_h.tip), patch.object(af, "refuse", return_value=3) as ref_q, \
        patch.object(af, "start_here", side_effect=AssertionError("disarmed host must never fall back to start_here")), \
        patch.object(af.subprocess, "Popen", side_effect=fail_popen), _cl.redirect_stdout(fail_buf):
    assert af.enqueue(t_h, a_h, "handed", "") == 3
assert "run again:" in fail_buf.getvalue(), fail_buf.getvalue()
assert "landing switch is off" in ref_q.call_args.args[2], ref_q.call_args.args[2]
# start() with no queue_home() on a disarmed host refuses --by handed instead of calling start_here()
a_loc = type("A", (), dict(on=None, rule="C", by="handed", merge=False, hold=False, digest=None,
                           priority=None, session=None, dry=False, queue=None, road=None, finish_spec=False))()
t_loc = af.Tree(wt); t_loc.deadline = time.time() + 60
with patch.object(af, "queue_home", return_value=None), patch.object(af.common, "autofinish_landings", return_value=None), \
        patch.object(af, "tree_refusal", return_value=None), patch.object(af, "lock_refusal", return_value=None), \
        patch.object(af, "read_state", return_value=None), patch.object(af, "refusal", return_value=None), \
        patch.object(af, "tip_gate", return_value=None), patch.object(af, "landing", return_value=(None, "default", None)), \
        patch.object(af, "refuse", return_value=3) as ref_loc, \
        patch.object(af, "start_here", side_effect=AssertionError("disarmed host must never start_here")):
    assert af.start(t_loc, a_loc) == 3
assert "landing switch is off" in ref_loc.call_args.args[2], ref_loc.call_args.args[2]
# ...and its --dry preview says the same refusal, never a start the real call would refuse (#3427's build review)
a_dry = type("A", (), dict(on=None, rule="C", by="handed", merge=False, hold=False, digest=None,
                           priority=None, session=None, dry=True, queue=None, road=None, finish_spec=False))()
with patch.object(af, "queue_home", return_value=None), patch.object(af.common, "autofinish_landings", return_value=None), \
        patch.object(af, "tree_refusal", return_value=None), patch.object(af, "lock_refusal", return_value=None), \
        patch.object(af, "read_state", return_value=None), patch.object(af, "refusal", return_value=None), \
        patch.object(af, "tip_gate", return_value=None), patch.object(af, "landing", return_value=(None, "default", None)), \
        patch.object(af, "refuse", return_value=3) as ref_dry, \
        patch.object(af, "start_here", side_effect=AssertionError("a dry preview must not report a start here")):
    assert af.start(t_loc, a_dry) == 3
assert "landing switch is off" in ref_dry.call_args.args[2], ref_dry.call_args.args[2]
# a chain relaunch of a handed landing keeps its old road on a disarmed standalone host: the relaunch gate and the
# claim's chain_by rule judge it, never the fresh hand-over's refusal (the round-1 review of #3427)
t_ch = af.Tree(wt); t_ch.deadline = time.time() + 60; t_ch.asked = ("chain", False, None)
a_ch = type("A", (), dict(on=None, rule="C", by="chain", merge=False, hold=False, digest=None,
                          priority=None, session=None, dry=False, queue=None, road=None, finish_spec=False))()
assert not af.landings_off("chain", af.HANDED, False) and not af.landings_off(af.HANDED, af.HANDED, True)
with patch.object(af.common, "autofinish_landings", return_value=None):
    assert af.landings_off(af.HANDED, af.HANDED, False)
with patch.object(af, "queue_home", return_value=None), patch.object(af.common, "autofinish_landings", return_value=None), \
        patch.object(af, "tree_refusal", return_value=None), patch.object(af, "lock_refusal", return_value=None), \
        patch.object(af, "read_state", return_value=None), patch.object(af, "refusal", return_value=None), \
        patch.object(af, "tip_gate", return_value=None), patch.object(af, "landing", return_value=(None, "default", None)), \
        patch.object(af, "refuse", side_effect=AssertionError("a chain relaunch is not the fresh hand-over's refusal")), \
        patch.object(af, "resume_locally"), patch.object(af, "start_here", return_value=0) as sh_ch:
    assert af.start(t_ch, a_ch) == 0
assert sh_ch.called
print("disarmed-handed-safe")
# With a skip active, failed picks refuse before ending a warm run; ordinary picks keep their fallback.
pick_tree = af.Tree(wt)
pick_tree.ladder = (None, None, False, None)
pick_tree.deadline = time.time() + 60
pick_args = af.argparse.Namespace(by="chain", dry=False, queue="fleet:repo--skip", skip_login=["acct-c"],
                                 skip_until=time.time() + 60)
for error in (subprocess.TimeoutExpired("account", 15), OSError("picker unavailable"),
              subprocess.CompletedProcess(["account"], 1, "", "picker failed"),
              subprocess.CompletedProcess(["account"], 0, "not json", ""),
              subprocess.CompletedProcess(["account"], 0, "{}", ""),
              subprocess.CompletedProcess(["account"], 4, "", "no registry")):
    failure = dict(side_effect=error if isinstance(error, Exception) else None, return_value=error)
    with patch.dict(os.environ):
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        with patch.object(af, "ACCOUNT", "account"), \
                patch.object(af.common, "run_group", **failure), \
                patch.object(af, "end_warm", side_effect=AssertionError("a failed pick ended the warm run")), \
                patch.object(af, "refuse", return_value=3) as refused:
            assert af.start_here(pick_tree, pick_args, None, "chain", "") == 3
            assert "no account may run this now" in str(refused.call_args[0][2]), refused.call_args
        with patch.object(af, "ACCOUNT", "account"), patch.object(af.common, "run_group", **failure):
            assert af.account_pick(pick_tree)[:2] == (None, None)
with patch.dict(os.environ):
    os.environ.pop("CLAUDE_CONFIG_DIR", None)
    os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
    with patch.object(af, "ACCOUNT", None):
        try:
            af.account_pick(pick_tree, skip=["acct-c"])
        except af.NoAccount:
            pass
        else:
            raise AssertionError("an active skip needs an account tool")
print("skip-pick-refused")
# A refused pick's rows go to the queue cut at 300 characters: a near-end login first must leave the next row's reset in them.
near = ("login ends in 2 h (any time from Mon 14:00 PST to Thu 14:00 PST), under login_min_left 6 h: a run would outlive it"
        " — renew it: CLAUDE_CONFIG_DIR=%s claude auth login" % ("/long" * 40))
full = subprocess.CompletedProcess(["account"], 3, json.dumps({"account": None, "skipped": [
    ["acct-near", near], ["acct-full", "week 96% ≥ 75% (week soft ceiling); resets Fri 08:00"]]}), "")
with patch.dict(os.environ):
    os.environ.pop("CLAUDE_CONFIG_DIR", None)
    os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
    with patch.object(af, "ACCOUNT", "account"), patch.object(af.common, "run_group", return_value=full):
        try:
            af.account_pick(pick_tree)
        except af.NoAccount as e:
            said = "no login has room now (%s): the limit road waits" % e
            assert "acct-near: login ends in 2 h" in said and "acct-full: week 96%" in said[:300], said
        else:
            raise AssertionError("a pick that refused every login named one")
print("near-end-row-leaves-the-reset")
# An inherited default directory has no `which` label; any active skip must still use the picker.
default_dir = os.path.join(os.path.expanduser("~"), ".claude")
for inherited in (default_dir, os.path.join(os.path.dirname(wt), "acct-inherited")):
    picked = os.path.join(os.path.dirname(wt), "acct-next")
    reply = subprocess.CompletedProcess(["account"], 0, json.dumps({"account": "acct-next", "env": {"CLAUDE_CONFIG_DIR": picked}}), "")
    with patch.dict(os.environ, CLAUDE_CONFIG_DIR=inherited):
        os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        with patch.object(af, "ACCOUNT", "account"), patch.object(af, "cooling_down", return_value=None), \
                patch.object(af, "has_finish", return_value=True), \
                patch.object(af.subprocess, "run", return_value=subprocess.CompletedProcess(["account", "which"], 0, "", "")) as which, \
                patch.object(af.common, "run_group", return_value=reply) as pick:
            assert af.account_pick(pick_tree, skip=["acct-default"])[:2] == ("acct-next", picked)
            which.assert_not_called()
            # run_group also serves the registry's cached metadata read (`limits --all --parked --json
            # --cached`, the inherited home's row); only a `pick` call is the picker
            picks = [c[0][0] for c in pick.call_args_list if c[0][0][1] == "pick"]
            assert len(picks) == 1 and picks[0][picks[0].index("--skip") + 1] == "acct-default", pick.call_args_list
            pick.reset_mock()
            assert af.account_pick(pick_tree)[1] == ("" if inherited == default_dir else None)
            which.assert_called_once()
            assert not [c for c in pick.call_args_list if c[0][0][1] == "pick"], pick.call_args_list
print("inherited-skip-picked")
# node-up's tenancy hold: `limits --all` lists no row then, enabled or parked, so the caller's own login must not be kept.
for parked in (False, True):
    rows = subprocess.CompletedProcess(["account"], 0, "[]", "")
    with patch.dict(os.environ, CLAUDE_CONFIG_DIR=os.path.join(os.path.dirname(wt), "acct-inherited")), \
            patch.object(af, "ACCOUNT", "account"), patch.object(af, "has_finish", return_value=True), \
            patch.object(af.common, "run_group", return_value=rows), patch.object(af, "cooling_down", return_value=parked or None), \
            patch.object(af.common, "node_tenancy_pending", return_value=True):
        try:
            got = af.account_pick(pick_tree)
        except af.NoAccount as e:
            assert "node-up tenancy is pending," in str(e), e
        else:
            raise AssertionError("a held node kept the caller's login: %s" % (got,))
print("held-node-no-login")
# SessionEnd can release ownership and a new writer can commit before dispatch returns to the waiter.
# Both the waiter and recovery must use the owned snapshot, never a later HEAD or the absence of an owner.
from contextlib import ExitStack, nullcontext
from types import SimpleNamespace
import io, signal
sys.path.insert(0, os.path.join(os.path.dirname(b), "..", "wharf", "hooks"))
import checkpoint as cp
real_release = af.release
def release_then_commit(tree, session):
    notes = real_release(tree, session)
    assert af.common.read_owner(tree.state_dir) is None
    subprocess.run(["git", "-C", wt, "commit", "-q", "--allow-empty", "-m", "another writer after release"], check=True)
    return notes
saved_signals = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)}
try:
    for path in ("waiter", "bury", "waiter-ended", "bury-ended", "waiter-unknown", "bury-unknown"):
        af.common.write_owner(t.state_dir, sid, t.branch)
        snapshot = os.path.join(t.state_dir, af.common.OWNER_HEAD_FILE)
        if os.path.exists(snapshot):
            os.remove(snapshot)
        race_state = dict(st, tip="a" * 40)
        rec_written.clear()
        def dispatch_end():
            if path.endswith("-ended"):
                payload = {"hook_event_name": "SessionEnd", "cwd": wt, "session_id": sid}
                with patch.object(cp.sys, "stdin", io.StringIO(json.dumps(payload))), \
                        patch.object(cp, "load_workflow", return_value={"checkpoint": True}), \
                        patch.object(cp, "already_handled", return_value=False), patch.object(cp, "push_held", return_value=True):
                    cp.main()
                assert af.common.read_owner(t.state_dir) is None
            elif path.endswith("-unknown"):
                os.remove(os.path.join(t.state_dir, af.common.OWNER_FILE))
            else:
                return 0
            subprocess.run(["git", "-C", wt, "commit", "-q", "--allow-empty", "-m", "new writer before waiter returns"], check=True)
            return 0
        with ExitStack() as patches:
            for p in (
                patch.object(af, "RECORD", "reput-record.tmp"), patch.object(af, "release", side_effect=release_then_commit),
                patch.object(af, "read_outcome", return_value=("stopped", None, "no-landing", ["You've hit your 5-hour limit"])),
                patch.object(af, "comment", return_value=(None, "")), patch.object(af, "landing_fields", return_value={}),
                patch.object(af, "automerge_at_end", return_value=None), patch.object(af, "finished_word"),
                patch.object(af, "rotation_row", return_value=None), patch.object(af, "log"),
                patch.object(af, "write_state", side_effect=lambda _t, s: rec_written.append(af.contract(dict(s)))),
                patch.object(af, "limit_reput"), patch.object(af, "write_bundle", return_value="fixture"),
                patch.object(af, "start_env", return_value={}),
                patch.object(af.common, "finish_pick_env", return_value=nullcontext(({}, ()))),
                patch.object(af, "load_bin", return_value=SimpleNamespace(proc_start=lambda pid: "fixture")),
                patch.object(af.subprocess, "Popen", side_effect=lambda *a, **k: SimpleNamespace(wait=dispatch_end) if a[0] == ["fixture-dispatch"] else real_popen(*a, **k)),
                patch.object(af, "read_state", return_value=race_state),
                patch.object(af, "take_start_lock", return_value=os.path.join(t.state_dir, "fixture-start.lock")),
                patch.object(af, "run_record", return_value=("fixture", {"ended": 1})),
            ):
                patches.enter_context(p)
            if path.startswith("waiter"):
                af.wait_for_end(t, race_state, ["fixture-dispatch"])
            else:
                dispatch_end()
                assert af.bury(t, "fixture waiter died")
        assert rec_written[0].get("end_tip") == (None if path.endswith("-unknown") else t.tip), (path, rec_written)
        assert af.moved_since_stop(af.Tree(wt), rec_written[0], "limit"), (path, rec_written)
        assert af.Tree(wt).tip not in af.stop_tips(rec_written[0]), (path, rec_written)
        subprocess.run(["git", "-C", wt, "reset", "-q", "--hard", t.tip], check=True)
finally:
    for signum, handler in saved_signals.items():
        signal.signal(signum, handler)
    subprocess.run(["git", "-C", wt, "reset", "-q", "--hard", t.tip], check=True)
    try:
        os.remove(os.path.join(t.common, "claude", "reput-record.tmp"))
    except OSError:
        pass
print("end-tip-before-release")
# limit-finish-pending: a finish stopped by a usage limit after its entry already reads ended or finish-pending
# records its outcome and is re-put by --by chain --skip-login; a later put is not held busy parked
dq = af.load_bin("dispatch-queue")
for kind_case in ("ended", "finish-pending", "finish-pending-empty-session"):
    q_key = "repo--fp-" + kind_case
    q_id = "fleet:" + q_key
    cur_tip_fp = t.tip
    orig_tip_fp = "b" * 40 if kind_case != "ended" else cur_tip_fp
    ent = {
        "id": "id-" + kind_case, "kind": dq.FINISH, "state": "running", "job_id": "job-" + kind_case, "lease_n": 1,
        "session": "" if kind_case == "finish-pending-empty-session" else sid,
        "running_on": "buildbox", "claimed_by": "buildbox", "claimed_at": 900, "started": 905,
        "tip": orig_tip_fp, "needs": ["finish-queue", "keep"], "branch": t.branch, "repo": t.primary,
        "finish": {"by": "handed", "rule": "D", "merge": False, "hold": False, "from": "laptop"},
        "history": [], "step": 1, "step_since": 0,
    }
    store_e = {q_key: dict(ent)}
    dq.apply_op(store_e, dq.end_op(q_key, store_e[q_key], {"session": ent["session"]}, at=1000))
    if kind_case.startswith("finish-pending"):
        dq.apply_op(store_e, dq.legacy_finish_op(q_key, store_e[q_key], 1400, "buildbox"))
        assert store_e[q_key]["park"]["code"] == "finish-pending", store_e[q_key]
    fp_st = dict(st, tip=orig_tip_fp, queue=q_id, queue_job_id=ent["job_id"], queue_lease_n=1)
    fp_done = dict(fp_st, outcome="stopped", gate="no-landing", ended="2026-12-18T16:24:00Z",
                   end_tip=cur_tip_fp, pushed=cur_tip_fp)
    reput_cmds = []
    fin_calls = []

    def fp_run(cmd, **kw):
        if cmd and os.path.basename(str(cmd[0])) == "git":
            return real_run(cmd, **kw)
        reput_cmds.append(cmd)
        skip_i = cmd.index("--skip-login")
        put_entry = {
            "id": "put-%s-%d" % (kind_case, len(reput_cmds)), "kind": dq.FINISH, "state": "queued",
            "job_id": "job-put-" + kind_case, "lease_n": 0, "tip": cur_tip_fp,
            "needs": ["finish-queue", "keep"], "branch": t.branch, "repo": t.primary,
            "from": "buildbox", "unattended": False,
            "finish": {"by": "chain", "rule": "D", "from": "buildbox", "skip": [cmd[skip_i + 1]]},
            "history": [], "step": 1, "step_since": 0,
        }
        changed, res = dq.apply_op(store_e, {"op": "put", "key": q_key, "entry": put_entry})
        if changed:
            return subprocess.CompletedProcess(cmd, 0, "queued: %s (a finish of %s), any host" % (q_id, cur_tip_fp[:7]), "")
        return subprocess.CompletedProcess(cmd, 0, "held: %s — not started here; wait for it" % res, "")

    def fp_queue_word(*argv):
        fin_calls.append(argv)
        assert argv[0] == "finished" and argv[1] == q_id, argv
        a_sid = argv[argv.index("--session") + 1]
        a_out = argv[argv.index("--outcome") + 1]
        a_gate = argv[argv.index("--gate") + 1]
        a_jid = argv[argv.index("--job-id") + 1] if "--job-id" in argv else None
        a_ln = int(argv[argv.index("--lease-n") + 1]) if "--lease-n" in argv else None
        cur_e = store_e[q_key]
        if not dq._finish_result_match(cur_e, a_sid, a_jid, a_ln):
            return 0, "queue %s: not this run's finish (moved)" % q_id, ""
        op_fr = {"op": "finish-result", "key": q_key, "job_id": a_jid or cur_e.get("job_id"),
                 "n": a_ln if a_ln is not None else cur_e.get("lease_n"),
                 "session": a_sid, "outcome": a_out, "gate": a_gate, "pr": "", "head": "", "heads": [],
                 "line": argv[argv.index("--line") + 1] if "--line" in argv else "", "at": 2000,
                 "cond": {"id": cur_e["id"]}}
        _, r_fr = dq.apply_op(store_e, op_fr)
        return 0, "queue %s: %s" % (q_id, r_fr), ""

    with patch.object(af, "read_state", return_value=fp_done), patch.object(af, "last_stop", return_value=LIMIT), \
            patch.object(af, "relaunch_gate_off", return_value=None), patch.object(af, "read_origin", return_value=cur_tip_fp), \
            patch.object(af, "log"), patch.object(af.subprocess, "run", side_effect=fp_run), \
            patch.object(af, "queue_word", side_effect=fp_queue_word), \
            patch.object(af, "cached_limit_rows", return_value=[]):
        out_line = af.limit_reput(t, fp_st)
    assert out_line and "queued: " in out_line, (kind_case, out_line)
    assert len(reput_cmds) == 2 and len(fin_calls) == 1, (kind_case, reput_cmds, fin_calls)
    assert tail(reput_cmds[1])[:6] == ["--by", "chain", "--rule", "D", "--skip-login", "acct-c"], reput_cmds[1]
    assert store_e[q_key]["state"] == "queued" and store_e[q_key]["tip"] == cur_tip_fp, store_e[q_key]
    assert store_e[q_key]["finish"]["by"] == "chain" and store_e[q_key]["finish"]["skip"] == ["acct-c"], store_e[q_key]
# recording the stop's outcome alone on a finish-pending park lifts busy parked for a later put,
# and finished_word omits --lease-n when queue_lease_n is None and returns False on rejection
q_key2 = "repo--fp-later"
ent2 = {
    "id": "id-later", "kind": dq.FINISH, "state": "running", "job_id": "job-later", "lease_n": 1,
    "session": sid, "running_on": "buildbox", "claimed_by": "buildbox", "claimed_at": 900, "started": 905,
    "tip": "b" * 40, "needs": ["finish-queue", "keep"], "branch": t.branch, "repo": t.primary,
    "finish": {"by": "handed", "rule": "D", "from": "laptop"}, "history": [], "step": 1, "step_since": 0,
}
store2 = {q_key2: dict(ent2)}
dq.apply_op(store2, dq.end_op(q_key2, store2[q_key2], {"session": sid}, at=1000))
dq.apply_op(store2, dq.legacy_finish_op(q_key2, store2[q_key2], 1400, "buildbox"))
later_put = {
    "id": "put-later", "kind": dq.FINISH, "state": "queued", "job_id": "job-put-later", "lease_n": 0,
    "tip": t.tip, "needs": ["finish-queue", "keep"], "branch": t.branch, "repo": t.primary,
    "from": "buildbox", "unattended": False, "finish": {"by": "sweep", "rule": "D", "from": "buildbox"},
    "history": [], "step": 1, "step_since": 0,
}
assert dq.apply_op(store2, {"op": "put", "key": q_key2, "entry": later_put}) == (False, "busy parked: its finish outcome has not arrived")
seen_qw = []
with patch.object(af, "queue_word", side_effect=lambda *a: (seen_qw.append(a), (0, "queue fleet:x: parked", ""))[1]):
    assert af.finished_word({"queue": "fleet:x", "session": sid, "queue_job_id": "j1", "queue_lease_n": None},
                            "stopped", "no-landing", None) is True
assert "--lease-n" not in seen_qw[0] and "--job-id" in seen_qw[0], seen_qw
with patch.object(af, "queue_word", return_value=(0, "queue fleet:x: not this run's finish (moved)", "")):
    assert af.finished_word({"queue": "fleet:x", "session": sid}, "stopped", "no-landing", None) is False
with patch.object(af, "queue_word", return_value=(5, "", "timeout")):
    assert af.finished_word({"queue": "fleet:x", "session": sid}, "stopped", "no-landing", None) is False
r_fr2 = dq.apply_op(store2, {"op": "finish-result", "key": q_key2, "job_id": "job-later", "n": 1, "session": sid,
                             "outcome": "stopped", "gate": "no-landing", "pr": "", "head": "", "heads": [], "at": 2000,
                             "cond": {"id": "id-later"}})
assert r_fr2 == (True, "parked") and store2[q_key2]["park"]["wake"] == "lander", (r_fr2, store2[q_key2])
assert dq.apply_op(store2, {"op": "put", "key": q_key2, "entry": later_put}) == (True, "replaced")
print("limit-finish-pending")
PY
python3 "$T/reput.py" "$B" "$W" > "$T/out" 2>&1; rc=$?
check "$rc" "0" "the end's re-put: judged on the stop, started once"
has "$T/out" "chain-put" "  where origin holds the tip: --by chain --skip-login <the stopped login>, the fleet queue"
has "$T/out" "limit-road" "  where origin lacks it: --by lander --road limit, here"
has "$T/out" "token-no-skip" "  a token's run: no login to leave out"
has "$T/out" "lifetime-cut" "  a lifetime-cap cut: the fleet, no login left out; origin lacking the tip or a rebase mid-way: left alone"
has "$T/out" "spent-budget" "  the waiter Tree's spent start budget does not stop the origin read"
has "$T/out" "label-mapped" "  a config dir as the account: its row's label, with the window's reset; a path no row names, dropped"
has "$T/out" "lapses" "  the skip lapses once the window has reset"
has "$T/out" "gate" "  the gate is the relaunch switches alone, not a tick's lander roads"
has "$T/out" "curated-reput" "  curated locally: limit road; curated and pushed: fleet chain; post-stop commit or dirty tree: untouched"
has "$T/out" "limit-said" "  a declined re-put logs why, and the stop's comment says what the re-put does (P4)"
has "$T/out" "handed-unpinned" "  handed and mode default/ask usage-limit relaunches unpin to the fleet with chain_by=handed and hold"
has "$T/out" "disarmed-handed-safe" "  disarmed finish-capable host unpins held handed finishes with empty prefer and never falls back to start_here()"
has "$T/out" "skip-pick-refused" "  failed picks with an active skip refuse before ending the warm run"
has "$T/out" "near-end-row-leaves-the-reset" "  a near-end login first in the pick: the next login's reset stays in the words the queue keeps"
has "$T/out" "inherited-skip-picked" "  inherited directories use the picker under a login skip, including the default directory"
has "$T/out" "held-node-no-login" "  a node whose tenancy is pending starts on no login, the caller's own included"
has "$T/out" "end-tip-before-release" "  waiter and recovery keep the owned HEAD; a commit after release stays outside the limit road"
has "$T/out" "pushed-snapshot" "  an up-to-date push uses the owned HEAD snapshot; a later writer's HEAD cannot trigger a retry"
has "$T/out" "fleet-held" "  held here (pending answers, uncommitted work, no verdict): the limit put keeps this host first"
has "$T/out" "limit-chain-unpinned" "  a ready-PR chain relaunch after a limit stop: pinned here only while a login here has room"
has "$T/out" "chain-lineage" "  the chain cap counts a stop's lineage: a relaunch on its curated tip keeps the earlier count"
has "$T/out" "workflow-scope host fault" "  a G11 stop GitHub refused for the token's workflow scope says --fault workflow-scope, read from the stop or the push's answer; no other stop does"
has "$T/out" "skip-unrelated-kept" "  inferred resets expire only the stopped login's exclusions, keeping unrelated exclusions through a claim"
has "$T/out" "limit-finish-pending" "  an entry already ended or finish-pending before a limit stop records its outcome, re-puts via chain, and lifts busy parked"
for w in "a login stop" "a weekly-model limit" "a WAITING line quoting it" "a G4 stop" "a lander start" "the gate off" "origin unread" "a run that went on" "another session's end" "the opt-out"; do
  has "$T/out" "none: $w" "  nothing started for $w"
done
printf "⏳ SAM, THIS SESSION IS WAITING FOR SOMETHING — You've hit your 5-hour limit, CI first\n" > "$T/limitq.txt"
next_tip "chain: a WAITING line quoting the limit"
STUB_REPLY="$T/limitq.txt" af --rule D --by sweep > /dev/null 2>&1; ended
af --dry --by chain > "$T/out" 2>&1; check "$?" "3" "  a WAITING line that quotes the limit is no S4 stop (R4): refused"
has "$T/out" "no network, sleep or usage-limit stop" "    by the pattern"
printf "You've hit your Opus limit · resets Fri 9am\n" > "$T/limito.txt"
next_tip "chain: a per-model limit"
STUB_REPLY="$T/limito.txt" af --rule D --by sweep > /dev/null 2>&1; ended
af --dry --by chain > "$T/out" 2>&1; check "$?" "3" "  a per-model limit, which no pick judges, is no S4 stop: refused"
has "$T/out" "no network, sleep or usage-limit stop" "    by the pattern"
rm -f "$CHAINF"
echo "  a yolo launch stopped by the network is relaunched as a yolo one"
next_tip "chain: yolo"
STUB_REPLY="$T/net.txt" af --rule C --by yolo > /dev/null 2>&1; ended
check "$(field by)/$(field gate)" "yolo/no-landing" "the yolo landing stopped at no-landing"
af --dry --by chain > "$T/out" 2>&1; check "$?" "0" "--by chain --dry"
has "$T/out" ", by yolo via=chain" "  runs it as yolo, the tick named"
has "$T/out" "/finish\ $BR\ --unattended\ --yolo" "  /finish --yolo again"
check "$(grep -c -- "--undeny 'Bash(\*bin/pr merge\*)'" "$T/out")" "0" "  and bin/pr merge still denied in a repo without merge: auto"
STUB_REPLY="$T/net.txt" af --rule C --by chain > /dev/null 2>&1; ended
check "$(field by)" "yolo" "  the state says yolo, so the next chain relaunch reads it as one"
rm -f "$CHAINF"
echo "  a brief launch stays one on a chain relaunch, and a relaunch carries the hold (autofinish-exclude landing review, finding 5)"
next_tip "chain: brief"
BRIEFF="$(git -C "$W" rev-parse --path-format=absolute --git-common-dir)/claude/autofinish-briefs/$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' "$BR").json"
mkdir -p "$(dirname "$BRIEFF")"; echo '{}' > "$BRIEFF"
STUB_REPLY="$T/net.txt" af --rule C --by brief > /dev/null 2>&1; ended
check "$(field by)/$(field gate):$([ -e "$BRIEFF" ] && echo there || echo gone)" "brief/no-landing:gone" \
  "the brief landing stopped at no-landing, and the yes at the brief is used up (finding 7)"
af --dry --by chain > "$T/out" 2>&1; check "$?" "0" "--by chain --dry"
has "$T/out" ", by brief via=chain" "  runs it as brief: landing() and bin/pr judge it by brief_held again"
python3 - "$STATE" <<'PYH'
import json, sys
d = json.load(open(sys.argv[1])); d.update(by="sweep", hold="held for the test"); json.dump(d, open(sys.argv[1], "w"))
PYH
af --dry --by chain > "$T/out" 2>&1
has "$T/out" "held at a ready PR — held for the test" "  a run held at its start: the chain relaunch keeps the hold"
rm -f "$CHAINF"
echo "  a handed launch stays one on a chain relaunch (task-shape S2)"
next_tip "chain: handed"
mkdir -p "$HOME/.local/state/autofinish"
printf '{"by": "t", "ts": 1}\n' > "$HOME/.local/state/autofinish/landings"
STUB_REPLY="$T/net.txt" af --rule C --by handed > /dev/null 2>&1; ended
rm -f "$HOME/.local/state/autofinish/landings"
check "$(field by)/$(field gate)" "handed/no-landing" "the handed landing stopped at no-landing"
af --dry --by chain > "$T/out" 2>&1; check "$?" "0" "--by chain --dry"
has "$T/out" ", by handed via=chain" "  runs it as handed: no person's yes is minted by the tick"
rm -f "$CHAINF"

echo "the landing ladder (skipper-modes S3b): autofinish-run reads the mode from plan.json itself"
MRUNS="$HOME/Library/Logs/claude-weekly/run-seed-runs"; mkdir -p "$MRUNS"
modefix() { printf '{"branch": "%s", "started": 1, "task_mode": "%s", "repo": "%s"}\n' "$BR" "$1" "$R" > "$MRUNS/zz-mode.json"; }
undeny_merge() { grep -c -- "--undeny 'Bash(\*bin/pr merge\*)'" "$1"; }
has "$T/out.yolo" "mode none: held at a ready PR — mode default — a taken answer never lands there (yolo-veto D1)" \
  "no sent task: a yolo launch holds, as before (yolo-veto D1 for default)"
has "$T/out.yolo" "--unattended\ --yolo\ --hold" "  /finish is told --hold"
next_tip "modes: the dry runs"
modefix yolo
af --dry --by yolo > "$T/out" 2>&1; check "$?" "0" "mode yolo, --by yolo --dry"
has "$T/out" "mode yolo: may merge, past the check and the review gate" "  the ship in yolo: it may merge"
has "$T/out" "/finish\ $BR\ --unattended\ --yolo --session-id" "  no --hold"
check "$(undeny_merge "$T/out")" "1" "  bin/pr merge lifted for this run"
CLAUDE_UNATTENDED=dispatch af --dry --by yolo > "$T/out" 2>&1
has "$T/out" "mode yolo: may merge" "  an unattended caller gets what plan.json says: the mode, not its label, is the yes"
modefix dnd
af --dry --by dnd > "$T/out" 2>&1; check "$?" "0" "mode dnd, --by dnd --dry"
has "$T/out" '"eff_mode": "dnd"' "  autofinish.json records the mode landing() judged it by (follow-ups item 4)"
has "$T/out" '"land_mode": "dnd"' "  …and the branch's mode it read, which bin/pr names beside the mode now (follow-ups' landing review, item 8)"
has "$T/out" "mode dnd: may merge" "  plain work lands under dnd without a contract field"
has "$T/out" "/finish\ $BR\ --unattended\ --dnd --session-id" "  /finish is told --dnd"
af --dry --by yolo > "$T/out" 2>&1
has "$T/out" "mode dnd: may merge" "  a yolo launch of a ship lowered to dnd is judged by dnd's slice"
modefix default
CLAUDE_UNATTENDED=dispatch af --dry --by dnd > "$T/out" 2>&1
has "$T/out" "held at a ready PR — mode default — a taken answer never lands there" "an unattended --by dnd on a default ship: held (the label grants nothing)"
check "$(undeny_merge "$T/out")" "0" "  bin/pr merge denied"
modefix ask
af --dry --by sweep --rule A > "$T/out" 2>&1
has "$T/out" "mode ask: held at a ready PR — mode ask — nothing lands by itself" "mode ask: the sweep's rule A start holds"
has "$T/out" "/finish\ $BR\ --unattended\ --hold --session-id" "  /finish --unattended --hold"
check "$(undeny_merge "$T/out")" "0" "  bin/pr merge denied"
af --dry > "$T/out" 2>&1
has "$T/out" "mode ask: may merge" "  the owner's own /autofinish (override, attended) is no 'by itself': today's rules"
CLAUDE_UNATTENDED=dispatch af --dry > "$T/out" 2>&1
has "$T/out" "mode ask: held at a ready PR" "  the same label from an unattended caller holds"
printf "PR #7 is ready.\n\n⚠ step 11 — held: PR #7 waits for the owner's tap\n" > "$T/held.txt"
next_tip "held: mode ask"
STUB_REPLY="$T/held.txt" af --rule A --by sweep > /dev/null 2>&1; ended
check "$(field gate)/$(field hold)" "held/mode ask — nothing lands by itself" "a held run that stops at step 11: gate held, the class in the state"
has "$CD/claude/autofinished" "stopped $BR held held (mode ask — nothing lands by itself): ⚠ step 11 — held: PR #7 waits for the owner's tap" \
  "  the autofinished line names the class (the board's held card reads it)"
printf "PR #8 is ready.\n\n⚠ step 11 — held: [repo#8 (check: scoped suites)](https://github.com/o/r/pull/8) waits for the owner's tap\n" > "$T/held.txt"
next_tip "held: a summary naming the check"
STUB_REPLY="$T/held.txt" af --rule A --by sweep > /dev/null 2>&1; ended
check "$(field gate)" "held" "  a held stop whose PR summary names the check stays held (step 11's check split reads the head, 'held')"
printf "PR #9 is ready.\n\n⚠ step 11 — [repo#9 (check line runs the shard)](https://github.com/o/r/pull/9) waits for the owner's tap\n" > "$T/held.txt"
next_tip "held: link-led summary naming the check"
STUB_REPLY="$T/held.txt" af --rule A --by sweep > /dev/null 2>&1; ended
check "$(field gate)" "held" "  a held stop opening with a PR link whose summary names the check (without held:) still stays held"
# the real line of 2026-12-19 (a landing parked two days at G11): check.md's hour of no verdict is the check's stop
printf "Curated and pushed.\n\n⚠ step 11 — check: no check verdict after an hour of waiting. CI has no line for this repo. The branch is curated and pushed, but it is not readied or merged, and no PR is open.\n" > "$T/held.txt"
next_tip "step 11 check: no verdict"
STUB_REPLY="$T/held.txt" af --rule A --by sweep > /dev/null 2>&1; ended
check "$(field gate)" "G1" "a step-11 stop for no check verdict is the check's G1, never G11 (nor held: no PR waits for a tap)"
printf "Check failed.\n\n⚠ step 11.2 — FAILED 0/2 CI checks passed\n" > "$T/held.txt"
next_tip "step 11.2 partial check summary"
STUB_REPLY="$T/held.txt" af --rule A --by sweep > /dev/null 2>&1; ended
check "$(field gate)" "G1" "  a step-11.2 partial/zero check failure summary under a hold stays G1, never G11 or held"
rm -f "$MRUNS/zz-mode.json"
echo "  E12's merge:auto standing yes: only for a yolo launch with no mode, from a caller who is no run (landing review 3, 4c)"
mauto() { python3 - "$B/autofinish-run" "$W" "$R" "$BR" "$@" <<'PYMA'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_run_ma", sys.argv[1]).load_module()
m.merge_auto = lambda t: True
t = type("T", (), {"path": sys.argv[2], "primary": sys.argv[3], "branch": sys.argv[4]})()
print(m.landing(t, "yolo", "C")[int(sys.argv[5]) if len(sys.argv) > 5 else 0])
PYMA
}
check "$(mauto)" "None" "a yolo launch with no mode in a merge:auto repo, attended: may merge (E12)"
check "$(mauto 2)" "yolo" "  its eff_mode is yolo, for bin/pr's re-check (follow-ups item 4)"
check "$(CLAUDE_UNATTENDED=dispatch mauto 2)" "None" "  from an unattended caller: no eff_mode, so bin/pr holds it too"
check "$(CLAUDE_UNATTENDED=dispatch mauto)" "mode default — a taken answer never lands there (yolo-veto D1)" \
  "  the same from an unattended caller (any run may type --by yolo): held"
modefix default
check "$(mauto)" "mode default — a taken answer never lands there (yolo-veto D1)" "  a ship lowered to default: held, the standing yes is for no mode only"
rm -f "$MRUNS/zz-mode.json"
echo "  a ship launch is judged by held_slice too: the keel's yes predates the diff (S6's finish review)"
shipland() { python3 - "$B/autofinish-run" "$W" "$R" "$BR" "$1" "$2" <<'PYSL'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_run_sl", sys.argv[1]).load_module()
real = SourceFileLoader("autofinish_sl", sys.argv[1].rsplit("/", 1)[0] + "/autofinish").load_module()
class Af:
    LAND_MODES = ("yolo", "dnd")
    effective_mode = staticmethod(real.effective_mode)   # the one rule, shared with bin/pr (item 8)
    mode_unreadable = staticmethod(real.mode_unreadable)
    def landing_mode(self, branch, repo):
        if sys.argv[6] == "!":
            return None, "the mode is unreadable (RuntimeError)"
        return (None, "no sent task") if sys.argv[6] == "-" else (sys.argv[6], "ship s")
    def held_slice(self, repo, wt, main, mode): return "gated under %s" % mode
m._lander = (lambda: None) if sys.argv[5] == "absent" else (lambda: Af())
t = type("T", (), {"path": sys.argv[2], "primary": sys.argv[3], "branch": sys.argv[4]})()
print(m.landing(t, "ship", "C")[0])
PYSL
}
check "$(shipland af -)" "gated under yolo" "a --by ship launch with no landing mode: held_slice under yolo (the gates, autofinish_exclude, in_place)"
check "$(shipland af dnd)" "gated under dnd" "  a ship in dnd: dnd's held slice"
check "$(shipland absent -)" "the lander's judge did not load (bin/autofinish)" "  the lander absent: held, never merged unjudged"
echo "  a brief launch is judged by brief_held: the yes at the brief predates the diff (autofinish-exclude S7)"
briefland() { python3 - "$B/autofinish-run" "$W" "$R" "$BR" "$1" "$2" <<'PYBL'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_run_bl", sys.argv[1]).load_module()
class Af:
    LAND_MODES = ("yolo", "dnd")
    def landing_mode(self, branch, repo): return (None if sys.argv[6] == "-" else sys.argv[6], "the mode")
    def mode_unreadable(self, why): return False
    def brief_held(self, repo, wt, main): return None if sys.argv[5] == "lands" else "a held path (leak/l.py)"
    def held_slice(self, repo, wt, main, mode): return "held_slice was asked"
m._lander = (lambda: None) if sys.argv[5] == "absent" else (lambda: Af())
t = type("T", (), {"path": sys.argv[2], "primary": sys.argv[3], "branch": sys.argv[4]})()
print(m.landing(t, "brief", "C")[0])
PYBL
}
check "$(briefland lands -)" "None" "a --by brief launch whose diff is class 1 or 3: may merge"
check "$(briefland held -)" "a held path (leak/l.py)" "  class 2 or the list in the diff: held at a ready PR, by brief_held, not held_slice"
check "$(briefland lands ask)" "mode ask — nothing lands by itself" "  mode ask holds it: the yes at the brief is no person at the keyboard"
check "$(briefland absent -)" "the lander's judge did not load (bin/autofinish)" "  the lander absent: held"
check "$(shipland af !)" "the mode is unreadable now (the mode is unreadable (RuntimeError))" \
  "  a mode the start cannot read: held, never judged yolo as no mode (the second landing review)"
echo "  a handed launch (task-shape S2, D1-C): judged as a typed /finish, never a person's yes"
handland() { python3 - "$B/autofinish-run" "$W" "$R" "$BR" "$1" "$2" "${3:-C}" "${4:-handed}" "${5:-}" <<'PYHL'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_run_hl", sys.argv[1]).load_module()
real = SourceFileLoader("autofinish_hl", sys.argv[1].rsplit("/", 1)[0] + "/autofinish").load_module()
class Af:
    LAND_MODES = ("yolo", "dnd")
    effective_mode = staticmethod(real.effective_mode)
    def landing_mode(self, branch, repo): return (None if sys.argv[6] in "-!" else sys.argv[6], "the mode")
    def mode_unreadable(self, why): return sys.argv[6] == "!"
    def fix_branch(self, branch): return sys.argv[9] == "fix"
    def handed_held(self, repo, wt, main, **kw):
        if sys.argv[5] == "raises":
            raise OSError("git")
        return None if sys.argv[5] == "lands" else "a held path (hooks/h.py; the handed slice, task-shape D1)"
    def held_slice(self, repo, wt, main, mode): return "held_slice under %s" % mode
m._lander = (lambda: None) if sys.argv[5] == "absent" else (lambda: Af())
t = type("T", (), {"path": sys.argv[2], "primary": sys.argv[3], "branch": sys.argv[4]})()
print(m.landing(t, sys.argv[8], sys.argv[7])[0])
PYHL
}
check "$(handland lands default)" "None" "a --by handed launch in mode default: may merge, judged by handed_held"
check "$(CLAUDE_UNATTENDED=dispatch handland lands default)" "None" "  from dispatch's unattended caller too: the label is the road, the slice the judge"
check "$(handland held default)" "a held path (hooks/h.py; the handed slice, task-shape D1)" "  a slice handed_held names (D1-A or B later) holds it"
check "$(handland raises default)" "the handed slice could not be read (OSError)" "  a judge that raises: held"
check "$(handland absent default)" "the lander's judge did not load (bin/autofinish)" "  the lander absent: held"
check "$(handland lands ask)" "mode ask — nothing lands by itself" "  mode ask holds it: handed is never in PERSON_BY"
check "$(handland lands !)" "the mode is unreadable now (the mode)" "  a mode that cannot be read: held, as a mode launch is (mode ask is its one wall)"
check "$(handland lands default M)" "held_slice under default" "  with rule M it is a mode launch, judged by held_slice under the mode (so S3 never sends that pair)"
echo "  a fix branch (the issue loop's S6): judged as a hand-over whatever label its start carries"
check "$(handland held default E sweep fix)|$(handland held default L sweep fix)|$(handland held default C chain fix)|$(handland held default C tidy fix)" \
  "a held path (hooks/h.py; the handed slice, task-shape D1)|a held path (hooks/h.py; the handed slice, task-shape D1)|a held path (hooks/h.py; the handed slice, task-shape D1)|a held path (hooks/h.py; the handed slice, task-shape D1)" \
  "  the sweep's rules, a chain relaunch and the tidy pass hold a fix branch by handed_held"
check "$(handland held default E sweep)" "None" "  a plain branch on the sweep's road keeps today's rules"
check "$(handland raises default E sweep fix)" "the fix branch's slice could not be read (OSError)" "  a judge that raises: held"
check "$(handland held default C typed fix)" "None" "  a person's own typed launch keeps its own rules"
check "$(handland lands ! E sweep fix)" "the mode is unreadable now (the mode)" "  a mode that cannot be read holds a fix's start, as pr's re-judge does"
python3 - "$B/autofinish-run" > "$T/out" 2>&1 <<'PYHC'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("autofinish_run_hc", sys.argv[1]).load_module()
print(m.HANDED in m.CHAIN_KEEPS, m.HANDED in m.PERSON_BY, m.HANDED in m.MERGE_BY)
print(m.ladder_stay(type("T", (), {})(), type("A", (), {"rule": "C"})(), "handed"))
T = lambda mode, hold=None, chain=False: type("T", (), {"ladder": (hold, mode, False, None), "chain_holds": chain})()
C, M = type("A", (), {"rule": "C"})(), type("A", (), {"rule": "M"})()
print(" ".join(str(m.ladder_travels(*a)) for a in (
    (T(None), C, "handed"), (T("default"), C, "handed"), (T("default", "a binary"), C, "typed"),
    (T("ask", "mode ask"), C, "handed"), (T("yolo"), C, "yolo"), (T("dnd"), C, "dnd"), (T(None), M, "handed"),
    (T(None), C, "ship"), (T(None), C, "brief"), (T(None), C, "lander"), (T(None, chain=True), C, "handed"),
    (T(None, "the mode is unreadable now (helm absent)"), C, "handed"))))
PYHC
check "$(sed -n 1p "$T/out")" "True False False" "  handed in CHAIN_KEEPS, never in PERSON_BY or MERGE_BY"
check "$(sed -n 2p "$T/out")" "a --by handed launch is judged by this host's plans (mode ask holds it)" \
  "  ladder_stay pins its finish to this host"
check "$(sed -n 3p "$T/out")" "True True False False False False False False False False False False" \
  "  ladder_travels (#1153): a holdless hand-over or mode default goes to the fleet; a ladder hold (a binary, an unreadable mode), a merge by mode, ship, brief, lander, chain or mode ask stays"
next_tip "handed: the dry runs"
modefix default
# with this host's landing switch on: a disarmed host with no queue home refuses a handed start, --dry too (#3427)
mkdir -p "$HOME/.local/state/autofinish"
printf '{"by": "t", "ts": 1}\n' > "$HOME/.local/state/autofinish/landings"
af --dry --by handed > "$T/out" 2>&1; check "$?" "0" "mode default, --by handed --dry"
has "$T/out" "mode default: may merge, past the check and the review gate" "  a done default build's hand-over carries no hold (D1-C)"
has "$T/out" "/finish $BR --unattended" "  a plain /finish --unattended before the hand-over note"
has "$T/out" "This is a done build handed to its landing." "  the multiline note rides in the same prompt"
has "$T/out" '"by": "handed"' "  the state says handed, which bin/pr re-judges by handed_held"
af --dry --by handed --rule M > "$T/out" 2>&1
has "$T/out" "held at a ready PR — mode default — a taken answer never lands there (yolo-veto D1)" "  --by handed --rule M: held"
af --dry --by handed --merge > "$T/out" 2>&1; check "$?" "2" "--merge with --by handed: refused, exit 2"
has "$T/out" "--merge needs a person's yes" "  saying why"
rm -f "$MRUNS/zz-mode.json" "$HOME/.local/state/autofinish/landings"

echo "--hold: the keel's no (skipper-resilience S6), whatever the mode"
next_tip "s6: hold"
af --dry --hold > "$T/out" 2>&1; check "$?" "0" "--hold --dry"
has "$T/out" "/finish\ $BR\ --unattended\ --hold --session-id" "  /finish <branch> --unattended --hold"
has "$T/out" '"hold": "the keel holds it (--hold)"' "  the state's hold says the keel holds it"
check "$(undeny_merge "$T/out")" "0" "  bin/pr merge stays denied"
af --dry --hold --merge > "$T/out" 2>&1; check "$?" "2" "--hold with --merge: refused"
has "$T/out" "ask opposite things" "  saying why"
af --dry --digest "$(printf '%064d' 0)" > "$T/out" 2>&1; check "$?" "2" "--digest without --by ship: refused"
SKIPPER_SCOPE=dock af --dry --merge > "$T/out" 2>&1; check "$?" "2" "--merge from a skipper (SKIPPER_SCOPE): refused as an unattended run is"
has "$T/out" "SKIPPER_SCOPE=dock" "  naming it"
AUTOFINISH_CALLER_UNATTENDED=1 af --dry --merge > "$T/out" 2>&1; check "$?" "2" "--merge under AUTOFINISH_CALLER_UNATTENDED: refused, never sent to fall back here"
has "$T/out" "AUTOFINISH_CALLER_UNATTENDED=1" "  naming it"

echo "--by ship: the keel's yes, read again from the plan store (S6)"
if [ -z "$LB" ]; then echo "  --   skipped: helm's helmlib.py is not installed here"; else
  export PLANS_DIR="$T/shipplans"
  # the tick's caller: no session id; the suite's af() is a session's
  afs() { env -u CLAUDE_CODE_SESSION_ID CLAUDE_CODE_CHILD_SESSION=1 "$B/autofinish-run" "$W" "$@"; }
  # shipfix <plan> <ship> <front-matter line> <laid mode> <keel merge> <block branch>: a pinned ship as --yard records it; prints the digest
  # the pin's repo is the registry key of the suite's repo, as --yard pins it; "elsewhere" names another repo
  RKEY=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.repo_key(sys.argv[2]))' "$CORE" "$R")
  shipfix() { python3 - "$LB" "$B" "$RKEY" "$@" <<'PYS'
import json, os, sys
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2])
import helmlib, blueprintlib
rkey = sys.argv[3]
pid, ship, extra, laid, keel, branch = sys.argv[4:10]
if len(sys.argv) > 10:
    rkey = sys.argv[10]
helmlib.new_plan(pid, ship)
copy = os.path.join(str(helmlib.plan_dir(pid)), "blueprint-%s.md" % ship)
text = ("---\nship: %s\nrepo: demo\ncreated: 2026-10-05\n%sblocks:\n  - id: demo\n    provider: orca\n    agent: claude\n"
        "    branch: %s\n---\n## demo\nTask: t\nTier: worker\nWhy: w\nStart here: s\nDone means: d\nNot this: n\n") % (
        ship, extra.replace("\\n", "\n"), branch)
open(copy, "w").write(text)
d = blueprintlib.digest(blueprintlib.load(copy, key=rkey))
p = helmlib.load_plan(pid)
p.setdefault("blueprints", {})[ship] = {"file": copy, "digest": d, "pin": {"repo": rkey, "branch": "b", "rel": "r.md", "digest": d},
                                        "laid_by": {"mode": laid, "depth": 0, "session": None, "host": "h", "t": 1},
                                        "merge": {"value": keel, "why": "default" if keel == "yes" else "keel"}}
helmlib.save_plan(p)
print(d)
PYS
}
  DY=$(shipfix sy ship-yes '' attended yes "$BR")
  DN=$(shipfix sn ship-no 'merge: no\n' attended yes "$BR")
  DU=$(shipfix su ship-un '' unattended yes "$BR")
  DK=$(shipfix sk ship-keel '' attended no "$BR")
  DB=$(shipfix sb ship-other '' attended yes claude/laptop/2026-10-05-other)
  DR=$(shipfix sr ship-repo 'sent_by: x\n' attended yes "$BR" elsewhere)
  check "$(printf '%s\n' "$DY" "$DN" "$DU" "$DK" "$DB" "$DR" | sort -u | grep -c '^[0-9a-f]\{64\}$')" "6" "(the fixture: six ships, six digests)"
  afs --dry --merge --by ship --digest "$DY" > "$T/out" 2>&1; check "$?" "0" "the tick's --merge --by ship --digest at an attended, merge-yes pin: accepted"
  has "$T/out" "/finish\ $BR\ --unattended\ --merge" "  the prompt carries --merge"
  check "$(undeny_merge "$T/out")" "1" "  bin/pr merge lifted"
  afs --dry --merge --by ship > "$T/out" 2>&1; check "$?" "2" "  without --digest: refused"
  has "$T/out" "--by ship needs --digest D" "    saying so"
  for env_ in CLAUDE_CODE_SESSION_ID=s-1 CLAUDE_UNATTENDED=dispatch SKIPPER_SCOPE=dock DISPATCH_DEPTH=1 DISPATCH_SHIP=sy DISPATCH_PLAN=sy; do
    # --hold, not --merge (which refuses CLAUDE_UNATTENDED and SKIPPER_SCOPE on its own, above), and no session id
    # of the suite's own (a /finish runs this check inside one): --by ship's own check, naming the marker it read
    env -u CLAUDE_CODE_SESSION_ID "$env_" "$B/autofinish-run" "$W" --dry --by ship --hold > "$T/out" 2>&1
    check "$?" "2" "  from a caller that is not the tick ($env_): refused"
    has "$T/out" "is the yard's tick's, and this caller is " "    saying whose it is"
    has "$T/out" "$env_" "    naming $env_"
  done
  afs --dry --by ship > "$T/out" 2>&1; check "$?" "2" "--by ship with neither --merge nor --hold: refused"
  has "$T/out" "the tick's landing call: --merge --digest D, or --hold" "  saying so"
  afs --dry --by ship --hold --digest "$DY" > "$T/out" 2>&1; check "$?" "2" "  --digest with --hold: refused (it goes with --merge)"
  afs --dry --by ship --hold > "$T/out" 2>&1; check "$?" "0" "the tick's --by ship --hold: accepted, no digest asked"
  has "$T/out" "/finish\ $BR\ --unattended\ --hold --session-id" "  /finish --unattended --hold"
  check "$(undeny_merge "$T/out")" "0" "  bin/pr merge denied"
  afs --dry --merge --by ship --digest "$DR" > "$T/out" 2>&1; check "$?" "2" "a pin of another repo whose block branch has this name: refused"
  has "$T/out" "is not in ship ship-repo of plan sr's repo elsewhere" "  saying so (a branch name repeats across repos)"
  afs --dry --merge --by ship --digest "$DN" > "$T/out" 2>&1; check "$?" "2" "a digest whose blueprint says merge: no: refused"
  has "$T/out" "blueprint says merge: no" "  saying so"
  afs --dry --merge --by ship --digest "$DU" > "$T/out" 2>&1; check "$?" "2" "laid_by unattended: refused"
  has "$T/out" "was laid unattended" "  saying so"
  afs --dry --merge --by ship --digest "$DK" > "$T/out" 2>&1; check "$?" "2" "the keel said no (--no-merge): refused"
  has "$T/out" "keel said no" "  saying so"
  afs --dry --merge --by ship --digest "$DB" > "$T/out" 2>&1; check "$?" "2" "a ship whose blocks do not own this branch: refused"
  has "$T/out" "is no step branch of ship ship-other" "  saying so"
  afs --dry --merge --by ship --digest "$(printf '%064d' 7)" > "$T/out" 2>&1; check "$?" "2" "a digest no ship here is pinned at: refused"
  echo tampered >> "$T/shipplans/sy/blueprint-ship-yes.md"
  afs --dry --merge --by ship --digest "$DY" > "$T/out" 2>&1; check "$?" "2" "a pinned copy no longer at its digest: refused"
  has "$T/out" "is not at" "  saying so"
  echo "  the keel's hold is sticky: a later launch of the worktree keeps it"
  next_tip "s6: sticky hold"
  STUB_REPLY="$T/held.txt" afs --rule C --by ship --hold > /dev/null 2>&1; ended
  check "$(field hold)" "the keel holds it (--hold)" "a real --by ship --hold start: the state's hold"
  next_tip "s6: the sweep's retry"
  af --dry --by sweep --rule A > "$T/out" 2>&1
  has "$T/out" "held at a ready PR — the keel holds it (--hold)" "  the sweep's next start on the worktree: still held"
  has "$T/out" "--unattended\ --hold --session-id" "    /finish --unattended --hold"
  af --dry --merge > "$T/out" 2>&1
  hasnt "$T/out" "--hold --merge" "  a person's --merge beside the keel's hold: no --merge in the prompt"
  python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["hold"] = "mode ask — nothing lands by itself"; json.dump(d, open(sys.argv[1], "w"))' "$STATE"
  next_tip "s6: the keel's hold under another hold"
  af --dry --by sweep --rule A > "$T/out" 2>&1
  has "$T/out" "held at a ready PR — the keel holds it (--hold)" "  a hold recorded for another reason first: the keel's own key keeps it"
  rm -f "$STATE"   # the keel's hold is this fixture's alone: the cases below start from a worktree with no launch
  unset PLANS_DIR; unset -f afs shipfix
fi

echo "the sessions open on the branch are told, by the run's own session (the owner, 2026-10-18)"
next_tip "notify"; : > "$T/claude.calls"
sleep 300 & PANEL_PID=$!
PANEL=11111111-2222-4333-8444-555555555555
mkdir -p "$HOME/.claude/sessions"
sleep 300 & MUTE_PID=$!; sleep 300 & TWIN_PID=$!
MUTE=22222222-2222-4333-8444-555555555555
printf '{"pid":%s,"sessionId":"%s","cwd":"%s","status":"idle","name":"demo-panel","messagingSocketPath":"/tmp/cc-socks/x.sock"}' \
  $PANEL_PID $PANEL "$W" > "$HOME/.claude/sessions/$PANEL_PID.json"
printf '{"pid":%s,"sessionId":"%s","cwd":"%s","status":"idle","name":"demo-mute"}' \
  $MUTE_PID $MUTE "$W" > "$HOME/.claude/sessions/$MUTE_PID.json"
af --dry > "$T/out" 2>&1
has "$T/out" "autofinish-notify.json: tell 11111111, 22222222" "--dry says whom it would tell"
CP=$(STUB_RUN=busy start_stub --rule A --by sweep); check "$?" "0" "the notification run's stub is ready"
SID=$(field session)
# stub_pid waited for dispatch's record too: notify reads it.
has "$GD/claude/autofinish-notify.json" "\"$PANEL\"" "the panels open on the worktree are recorded at the start"
hasnt "$T/claude.calls" "SendMessage" "  no allow rule for SendMessage: the classifier judges each send"
# a session elsewhere with the panel's name: ListAgents needs its row, not the bare name
printf '{"pid":%s,"sessionId":"33333333-2222-4333-8444-555555555555","cwd":"/elsewhere","status":"idle","name":"demo-panel","messagingSocketPath":"/tmp/cc-socks/y.sock"}' \
  $TWIN_PID > "$HOME/.claude/sessions/$TWIN_PID.json"
env -u CLAUDE_CODE_SESSION_ID "$B/autofinish-run" notify "$W" > "$T/out" 2>&1
has "$T/out" "nothing to send: the run on $BR is session ${SID:0:8}, not this one (no CLAUDE" "no session id: closed, nothing to send"
CLAUDE_CODE_SESSION_ID=$PANEL "$B/autofinish-run" notify "$W" > "$T/out" 2>&1
has "$T/out" "nothing to send: the run on $BR is session ${SID:0:8}, not this one" "another session gets no lines to send"
CLAUDE_CODE_SESSION_ID=$SID "$B/autofinish-run" notify "$W" > "$T/out" 2>&1; check "$?" "0" "notify, from the run's session"
has "$T/out" "SendMessage to demo-panel  — 1 other live session(s) share the name: send to the ListAgents row whose cwd is $W" "  names the panel, and its cwd where the name is shared"
has "$T/out" "skip demo-mute — binds no inbox" "  skips a session with no inbox, naming the backstop"
has "$T/out" "autofinish picked up this session's branch $BR" "  says the branch is taken"
has "$T/out" "The run: session $SID (ListAgents lists it by its cwd, $(git -C "$W" rev-parse --show-toplevel)), window \"finish-demo\"" "  the run's id, how to find it, and its window"
has "$T/out" "rule A (by sweep)" "  its rule"
has "$T/out" "/autofinish off stops only the next start" "  and how to stop it, honestly"
has "$AFLOG" "notify session=${SID:0:8} asked=11111111 skipped=1" "  the day's log says who was asked"
CLAUDE_CODE_SESSION_ID=$SID "$B/autofinish-run" notify "$W" > "$T/out" 2>&1
has "$T/out" "nothing to send: the lines were printed at" "a second call prints nothing again"
[ -z "$CP" ] || kill -TERM "$CP"; ended
CLAUDE_CODE_SESSION_ID=$SID "$B/autofinish-run" notify "$W" > "$T/out" 2>&1
has "$T/out" "nothing to send: no autofinish run is under way" "an ended run sends nothing"
kill $PANEL_PID $MUTE_PID $TWIN_PID 2>/dev/null
rm -f "$HOME/.claude/sessions/$PANEL_PID.json" "$HOME/.claude/sessions/$MUTE_PID.json" "$HOME/.claude/sessions/$TWIN_PID.json"

echo "the finisher rotation: a coin per start, the fence first, one row per run (S2 of docs/bench-continuous-2026-10-24.md)"
ROT="$T/config/wharf-runs/finisher-rotation"; ROWS="$LOGS/finisher-rotation.jsonl"
rows() { if [ -f "$ROWS" ]; then wc -l < "$ROWS" | tr -d ' '; else echo 0; fi; }
reg() { printf '{"repos": {}, "scopes": {"work": {"repos": ["*/repo", "*/repo2"]%s}}}\n' "$1" > "$T/repos.json"; }
armof() { python3 -c 'import json, sys; a = json.load(open(sys.argv[1])).get("arm"); print("none" if a is None else "%s %s %s" % (a["name"], a["coin"], a["forced"]))' "$STATE"; }
export CLAUDE_REPOS_JSON="$T/repos.json"; reg ""
next_tip "rotation: the dry runs"   # a tip no run ended on: the same-tip refusal would print nothing else
af --dry > "$T/out" 2>&1
has "$T/out" "finisher today's: rotation off: no wharf-runs/finisher-rotation" "no key: today's finisher"
hasnt "$T/out" "--model claude-" "  no model flag: dispatch's default, as before"
echo "until 2020-01-01" > "$ROT"
af --dry > "$T/out" 2>&1
has "$T/out" "finisher today's: rotation off: it ended 2020-01-01" "a window that has passed: today's finisher, by itself"
echo "soon" > "$ROT"
af --dry > "$T/out" 2>&1
has "$T/out" "rotation off: wharf-runs/finisher-rotation says 'soon', not \`until YYYY-MM-DD\`" "a line that does not parse: off, and says why"
echo "until 2099-12-31" > "$ROT"
AUTOFINISH_COIN=1 af --dry > "$T/out" 2>&1
has "$T/out" "finisher sonnet-medium (sonnet, medium): rotation on until 2099-12-31; coin 1: sonnet-medium" "in the window, coin 1: Sonnet at medium"
has "$T/out" "--model sonnet --effort medium" "  passed to dispatch by its alias"
echo "2099-12-31" > "$ROT"
AUTOFINISH_COIN=0 af --dry > "$T/out" 2>&1
has "$T/out" "finisher opus-medium (opus, medium)" "coin 0: today's finisher spelled out, Opus at medium (a bare date reads too)"
has "$T/out" "--model opus --effort medium" "  with the same flags as the other arm"
printf 'until\n2099-12-31\n' > "$ROT"   # bootstrap.sh's config_values: one word per line
AUTOFINISH_COIN=1 af --dry > "$T/out" 2>&1
has "$T/out" "rotation on until 2099-12-31; coin 1: sonnet-medium" "the key as bootstrap.sh writes it, a word per line: on"
printf '{"repos": {}, "scopes": {"home": {"repos": ["*/repo"]}, "work": {"repos": ["*/repo"], "confidential": true, "rotation": false}}}\n' > "$T/repos.json"
af --dry > "$T/out" 2>&1
has "$T/out" "rotation fenced: scope work does not rotate (rotation: false)" "a repo in an open scope and one with rotation: false: fenced, not only the first scope judged"
printf '{"repos": {}, "scopes": {"work": {"repos": ["*/repo"], "confidential": true, "rotation": "no"}}}\n' > "$T/repos.json"
af --dry > "$T/out" 2>&1
has "$T/out" "rotation fenced: scope work's rotation is 'no', not true or false" "a rotation that is no bool: fenced (a narrowing key that does not read)"
printf '{"repos": {}, "scopes": {"home": {"repos": ["*/repo"]}, "work": {"repos": ["*/repo"], "confidential": true}}}\n' > "$T/repos.json"
AUTOFINISH_COIN=1 af --dry > "$T/out" 2>&1
has "$T/out" "finisher sonnet-medium (sonnet, medium): rotation on until 2099-12-31; coin 1: sonnet-medium" "a confidential scope with no rotation key draws (the drawing shape)"
printf '{"repos": {}, "scopes": {"work": {"repos": 5}}}\n' > "$T/repos.json"
af --dry > "$T/out" 2>&1
has "$T/out" "rotation fenced: the scope registry does not walk (TypeError)" "a scope whose repos is no list: fenced, never a crashed start"
reg ""
check "$(python3 - "$B/autofinish-run" "$R" <<'PY'
import collections, importlib.machinery, sys, types
af = importlib.machinery.SourceFileLoader("afr", sys.argv[1]).load_module()
t = types.SimpleNamespace(primary=sys.argv[2])
n = collections.Counter(af.draw_arm(t)[0]["name"] for _ in range(64))
print(" ".join(sorted(n)) if min(n.values()) >= 10 else n)
PY
)" "opus-medium sonnet-medium" "an unforced coin draws both arms (64 draws, each at least 10)"

next_tip "rotation: sonnet"; : > "$T/claude.calls"; N0=$(rows)
AUTOFINISH_COIN=1 STUB_START_DELAY=3 STUB_REPLY="$T/stop.txt" af --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "a start in the window, even when the stand-in needs 3 s to reply"
ended; SID=$(field session)
has "$T/claude.calls" "--model sonnet --effort medium" "  claude ran the drawn arm"
check "$(armof)" "sonnet-medium 1 True" "  the state's arm: name, coin, forced"
has "$AFLOG" "by=sweep arm=sonnet-medium account=" "  the start's log line names it"
check "$(rows)" "$((N0 + 1))" "  one row at the end"
check "$(tail -1 "$ROWS" | python3 -c '
import json, sys
r = json.load(sys.stdin)
print(r["arm"], r["coin"], r["forced"], r["model"], r["effort"], r["outcome"], r["gate"], r["pr"], r["host"], r["repo"], r["session"] == sys.argv[1], r["voided"], r["fix_48h"])' "$SID")" \
  "sonnet-medium 1 True sonnet medium stopped G4 7 buildbox repo True no-reply None" "  the row: coin, arm, model, outcome, gate, PR, host; the stub returns no model (no-reply); the fix read later"

reg ', "confidential": true'
next_tip "rotation: confidential, drawing"; : > "$T/claude.calls"; N0=$(rows)
AUTOFINISH_COIN=1 STUB_REPLY="$T/stop.txt" af --rule A --by sweep > /dev/null 2>&1; ended
has "$T/claude.calls" "--model sonnet --effort medium" "a confidential scope with no rotation key: claude ran the drawn arm"
check "$(rows)" "$((N0 + 1))" "  one row at the end"
check "$(tail -1 "$ROWS" | python3 -c 'import json, sys; r = json.load(sys.stdin); print(r["arm"], r["scope"], r["confidential"])')" "sonnet-medium work True" \
  "  the row carries its scope and confidential: true, so trim can tell"
reg ', "confidential": true, "rotation": false'
next_tip "rotation: confidential"; : > "$T/claude.calls"; N0=$(rows)
af --dry > "$T/out" 2>&1
has "$T/out" "finisher today's: rotation fenced: scope work does not rotate (rotation: false) — today's finisher, no row" "a confidential scope with rotation: false: today's finisher (the opted-out shape)"
AUTOFINISH_COIN=1 STUB_REPLY="$T/stop.txt" af --rule A --by sweep > /dev/null 2>&1; ended
hasnt "$T/claude.calls" "--model claude-" "  no arm passed, whatever the coin"
check "$(armof)" "none" "  no arm in the state"
has "$AFLOG" "arm=off (rotation fenced: scope work does not rotate (rotation: false)" "  the key there, no arm: the start line says why"
check "$(rows)" "$N0" "  and no row"
next_tip "rotation: fenced dry runs"
printf '{"repos": {}, "scopes": {"work": {"repos": ["*/other"]}}}\n' > "$T/repos.json"
af --dry > "$T/out" 2>&1
has "$T/out" "rotation fenced: repo is in no scope" "a repo in no scope: fenced, never known not to be confidential"
printf '{"repos": {}, "scopes": {<<<<<<< HEAD\n' > "$T/repos.json"
af --dry > "$T/out" 2>&1
check "$?" "3" "a torn registry: the start waits for a readable registry"
has "$T/out" "not starting — the registry $T/repos.json does not parse (JSONDecodeError)" "a torn registry: fenced, not open"
"$B/autofinish-run" rotation > "$T/out" 2>&1; check "$?" "3" "  and the rows are not shown (exit 3)"

reg ""
# ev26-guest-merge: whole at run_main's read, torn at landing()'s: refused to wait, never a hold in the record
next_tip "registry: torn between two reads"; : > "$T/claude.calls"
cat > "$T/tear.py" <<'PY'
import importlib.machinery, os, sys
af = importlib.machinery.SourceFileLoader("afr", sys.argv[1]).load_module()
judge = af.landing
def landing(*a):
    with open(os.environ["CLAUDE_REPOS_JSON"], "w") as f:
        f.write("{torn")
    return judge(*a)
af.landing = landing
sys.exit(af.main(sys.argv[2:]))
PY
CLAUDE_CODE_CHILD_SESSION=1 CLAUDE_CODE_SESSION_ID=caller python3 "$T/tear.py" "$B/autofinish-run" "$W" --rule A --by sweep > "$T/out" 2>&1
check "$?" "3" "a registry torn between a start's two reads: refused, exit 3"
has "$T/out" "does not parse" "  the file named"
hasnt "$T/claude.calls" "--model" "  no session"
hasnt "$STATE" "does not parse" "  and no hold recorded"
reg ""
next_tip "rotation: fenced mid-run"; N0=$(rows)
CP=$(AUTOFINISH_COIN=0 STUB_RUN=busy start_stub --rule A --by sweep); check "$?" "0" "the rotation run's stub is ready"
check "$(armof)" "opus-medium 0 True" "a run that drew its arm in an open scope…"
reg ', "confidential": true, "rotation": false'
[ -z "$CP" ] || kill -TERM "$CP"; ended
check "$(rows)" "$N0" "  …writes no row once the scope opted out of the coins"
has "$AFLOG" "no rotation row: scope work does not rotate (rotation: false)" "  and its end line says so"

reg ""
mkdir -p "$CLAUDE_CONFIG_DIR/projects/cost/s1/subagents"
cat > "$T/cost.py" <<'PY'
import importlib.machinery, json, os, sys, types
af = importlib.machinery.SourceFileLoader("afr", sys.argv[1]).load_module()
d = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "projects", "cost")
def a(model, rid, inp, out):
    return json.dumps({"type": "assistant", "requestId": rid, "message": {"model": model, "usage": {
        "input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}})
with open(os.path.join(d, "s1.jsonl"), "w") as f:   # a streamed reply's last block counts; <synthetic> never
    f.write("\n".join([a("claude-sonnet-5-5", "r1", 1000, 10), a("claude-sonnet-5-5", "r1", 1000, 100),
                       a("claude-haiku-5-5", "r2", 500, 5), a("<synthetic>", "r3", 0, 0)]) + "\n")
with open(os.path.join(d, "s1", "subagents", "agent-x.jsonl"), "w") as f:
    f.write(a("claude-opus-5-5", "r9", 1000000, 0) + "\n")
print(json.dumps(af.transcript_cost("s1"), sort_keys=True))
t = types.SimpleNamespace(primary=sys.argv[2], repo="repo", branch="b", tip="0" * 40, path=sys.argv[2])
for name, model in (("sonnet-medium", "sonnet"), ("opus-medium", "opus"), ("full-id", "claude-sonnet-5-5")):
    af.rotation_row(t, {"session": "s1", "arm": {"name": name, "model": model, "effort": "medium", "coin": 0}}, "launched", None, 9)
    with open(os.path.join(af.LOGS, af.ROTATION_LOG)) as f:
        r = json.loads(f.readlines()[-1])
    print(name, r["voided"], r["models_unrequested"], r["cost_usd"], r["agents_cost_usd"])
af.rotation_row(t, {"session": "no-such", "arm": {"name": "sonnet-medium", "model": "sonnet", "coin": 1}}, "never-started", "never-started", None)
with open(os.path.join(af.LOGS, af.ROTATION_LOG)) as f:
    r = json.loads(f.readlines()[-1])
print("silent", r["voided"])
PY
python3 "$T/cost.py" "$B/autofinish-run" "$R" > "$T/out" 2>&1
has "$T/out" '{"agents_cost_usd": 4.0, "cost_usd": 0.0031, "models": {"claude-haiku-5-5": 505, "claude-sonnet-5-5": 1100}}' "the cost from the transcript, at usage-report's prices, the agents apart"
has "$T/out" "sonnet-medium None ['claude-haiku-5-5'] 0.0031 4.0" "  a row in the arm's model: scored, the unrequested model named"
has "$T/out" "full-id None ['claude-haiku-5-5'] 0.0031 4.0" "  an arm recorded by a full id before the aliases reads as it did"
has "$T/out" "opus-medium fallback ['claude-haiku-5-5', 'claude-sonnet-5-5'] 0.0031 4.0" "  a session that never answered in its arm's model: voided, fallback"
has "$T/out" "silent no-reply" "  a session that returned no model at all: voided, no-reply"
cat > "$T/drop.py" <<'PY'
import json, sys   # the cost case's rows are no part of the settle cases below
with open(sys.argv[1]) as f:
    keep = [l for l in f if json.loads(l).get("branch") != "b"]
with open(sys.argv[1], "w") as f:
    f.writelines(keep)
PY
python3 "$T/drop.py" "$ROWS"
# the main-red compare's copy beside the state (finish-red-main): the row keeps this run's verdict and counts, never
# another session's
mkdir -p "$T/mrstate"
cat > "$T/mainred.py" <<'PY'
import importlib.machinery, json, os, sys, types
af = importlib.machinery.SourceFileLoader("afr", sys.argv[1]).load_module()
sd = sys.argv[3]
with open(os.path.join(sd, af.MAIN_RED), "w") as f:
    json.dump({"verdict": "land", "both": 3, "branch_only": [], "no_verdict": [], "touched": [], "ci_red": [],
               "session": "s-mr", "tip": "abc"}, f)
t = types.SimpleNamespace(primary=sys.argv[2], repo="repo", branch="b", tip="0" * 40, path=sys.argv[2], state_dir=sd)
for sid in ("s-mr", "s-other"):
    af.rotation_row(t, {"session": sid}, "launched", None, 9)
    with open(os.path.join(af.LOGS, af.ROTATION_LOG)) as f:
        print(sid, json.dumps(json.loads(f.readlines()[-1])["main_red"], sort_keys=True))
t2 = types.SimpleNamespace(primary=sys.argv[2], repo="repo", branch="b", tip="0" * 40, path=sys.argv[2])
print("no state dir", af.main_red_of(t2, {"session": "s-mr"}))
PY
python3 "$T/mainred.py" "$B/autofinish-run" "$R" "$T/mrstate" > "$T/out" 2>&1
has "$T/out" 's-mr {"both": 3, "branch_only": 0, "ci_red": 0, "no_verdict": 0, "tip": "abc", "touched": 0, "verdict": "land"}' \
  "a landing past main's red: its row keeps the compare's verdict and counts"
has "$T/out" "s-other null" "  a record another session wrote: no read of this run"
has "$T/out" "no state dir None" "  a run with no state folder: none"
python3 "$T/drop.py" "$ROWS"

R2="$T/repo2"; git init -q -b main "$R2"; git -C "$R2" config user.email t@t; git -C "$R2" config user.name t
c2() { echo "$1" >> "$R2/$2"; git -C "$R2" add "$2"; GIT_AUTHOR_DATE="$3" GIT_COMMITTER_DATE="$3" git -C "$R2" commit -qm "$4"; }
c2 a f 2026-09-30T00:00:00Z "init"
c2 b f 2026-10-01T00:00:00Z "the work"
c2 c f 2026-10-01T05:00:00Z "Wharf: fix the demo's stop"
c2 d g 2026-10-01T06:00:00Z "Other: a fix in a file the landing never touched"
c2 e f 2026-10-02T01:00:00Z "Docs: the demo's line"
c2 h f 2026-10-04T00:00:00Z "Wharf: fix after the window"
git -C "$R2" update-ref refs/remotes/origin/main main
for pr in 42 43; do
  printf '{"ts": "2026-10-01T00:00:00-07:00", "host": "laptop", "repo": "repo2", "primary": "%s", "slug": "test/repo2", "main": "main", "branch": "b%s", "arm": "opus-medium", "outcome": "launched", "pr": %s, "cost_usd": 1.5, "settled": null}\n' "$R2" $pr $pr >> "$ROWS"
done
# 44's window ends 2026-10-05, past origin/main's tip: a stale ref is no read; the forced row is no draw
printf '{"ts": "2026-10-03T00:00:00-07:00", "host": "other", "repo": "repo2", "primary": "%s", "slug": "test/repo2", "main": "main", "branch": "b44", "arm": "opus-medium", "outcome": "launched", "pr": 44, "settled": null}\n' "$R2" >> "$ROWS"
printf '{"ts": "2026-10-03T00:00:00-07:00", "host": "other", "repo": "repo2", "primary": "%s", "slug": "test/repo2", "main": "main", "branch": "b45", "arm": "sonnet-medium", "forced": true, "outcome": "stopped", "gate": "G4", "settled": null}\n' "$R2" >> "$ROWS"
cat > "$T/api_settle.py" <<'PY'
import datetime
def api(method, path, body=None, tok=None, timeout=15):
    if path == "/repos/test/repo2/pulls/42":
        return 200, {"merged_at": "2026-10-01T00:00:00Z"}
    if path == "/repos/test/repo2/pulls/43":   # merged an hour ago: its 48 h are still open
        return 200, {"merged_at": (datetime.datetime.utcnow() - datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if path == "/repos/test/repo2/pulls/44":
        return 200, {"merged_at": "2026-10-03T00:00:00Z"}
    if path.startswith("/repos/test/repo2/pulls/4") and "/files" in path:
        return 200, [{"filename": "f"}]
    if path.startswith("/repos/test/repo2/pulls/4") and "/commits" in path:
        return 200, [{"commit": {"message": "the work\n\nPrompt: build it"}}]
    return 404, None
PY
AUTOFINISH_API_STUB="$T/api_settle.py" "$B/autofinish-run" rotation --settle > "$T/out" 2>&1; check "$?" "0" "rotation --settle"
has "$T/out" "1 settled now" "  settles the launch 48 h past its merge, not the young one"
check "$(grep '"b42"' "$ROWS" | python3 -c 'import json, sys; r = json.load(sys.stdin); print(r["touched_48h"], r["fix_48h"], bool(r["settled"]))')" "2 1 True" \
  "  the commits within 48 h on the same files, its own left out; one says fix"
check "$(grep '"b43"' "$ROWS" | python3 -c 'import json, sys; print(json.load(sys.stdin)["settled"])')" "None" "  the young one waits"
check "$(grep '"b44"' "$ROWS" | python3 -c 'import json, sys; print(json.load(sys.stdin)["settled"])')" "None" "  one whose window ends past origin/main's tip waits for a fresher ref"
"$B/autofinish-run" rotation --json > "$T/out" 2>&1
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["hosts"].get("laptop"), d["arms"]["opus-medium"]["fix_48h"], d["arms"]["opus-medium"]["settled"], d["fenced_now"], d["forced"] > 0, "sonnet-medium" in d["arms"])' "$T/out")" \
  "2 1 1 0 True False" "rotation --json: each host's runs (its share of the landings), the arm's fixes of its settled launches; forced rows in no arm"
reg ', "confidential": true, "rotation": false'
"$B/autofinish-run" rotation --json > "$T/out" 2>&1
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["rows"], d["fenced_now"] > 0)' "$T/out")" "0 True" "  a repo whose scope opted out now: its rows are passed over"
reg ', "confidential": true'
"$B/autofinish-run" rotation --json > "$T/out" 2>&1
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["rows"] > 0, d["fenced_now"])' "$T/out")" "True 0" "  a confidential scope that rotates: its rows are counted"
rm -f "$ROT"; unset CLAUDE_REPOS_JSON

echo "the ledger reads a landing: the pushed head, a row for every run, --settle's nine conditions (task-shape S1)"
export CLAUDE_REPOS_JSON="$T/repos.json"; reg ""
cat > "$T/push.py" <<'PY'
import importlib.machinery, json, os, subprocess, sys, types
from unittest.mock import patch
af = importlib.machinery.SourceFileLoader("afr", sys.argv[1]).load_module()
t = af.Tree(sys.argv[2]); br = t.branch
head = af.remote_heads(t, br, "main"); sha = head[br]
d = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "projects", "push"); os.makedirs(d, exist_ok=True)
def tr(sid, calls, extra=()):
    with open(os.path.join(d, sid + ".jsonl"), "w") as f:
        for i, (cmd, out) in enumerate(calls):
            f.write(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "u%d" % i, "name": "Bash", "input": {"command": cmd}}]}}) + "\n")
            f.write(json.dumps({"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "u%d" % i, "content": out}]}}) + "\n")
        for row in extra:
            f.write(json.dumps(row) + "\n")
send = "git push --force-with-lease -u origin "
upd = lambda new, ref, old="1111111", sep="...": " + %s%s%s %s -> %s (forced update)" % (old, sep, new, ref, ref)
tr("p-ok", [(send + br, "To github.com:test/repo.git\n" + upd(sha[:7], br) + "\nbranch set up to track")])
tr("p-list", [(send + br, [{"type": "text", "text": upd(sha[:9], br, sep="..")}])])
tr("p-later", [(send + br, upd(sha[:7], br)), (send + br, upd("2222222", br, old=sha[:7]))])
tr("p-cat", [("cat push.log", upd(sha[:7], br))])
tr("p-other", [(send + "claude/x/other", upd(sha[:7], "claude/x/other"))])
tr("p-gone", [(send + "claude/x/gone", upd(sha[:7], "claude/x/gone"))])
tr("p-blob", [(send + br, upd(sha[:7], br))], extra=[
    {"type": "api-request-blob", "message": {"content": [
        {"type": "tool_use", "id": "u0", "name": "Bash", "input": {"command": send + br}},
        {"type": "tool_result", "tool_use_id": "u0", "content": upd("3333333", br)}]}}])
utd = "Everything up-to-date"
tr("p-utd", [(send + br, utd)])
tr("p-utd-other", [(send + "claude/x/other", utd)])
tr("p-utd-gone", [(send + "claude/x/gone", utd)])
for sid in ("p-ok", "p-list", "p-later", "p-cat", "p-other", "p-none", "p-blob"):
    f = af.landing_fields(t, sid)
    print(sid, f["pushed"] == sha if f["pushed"] else None, f["pushed"] != t.tip, f["base"], f["base_tip"] == head["main"])
gone = types.SimpleNamespace(primary=t.primary, branch="claude/x/gone")
print("p-gone", af.landing_fields(gone, "p-gone")["pushed"])
print("p-gone-end", af.landing_fields(gone, "p-gone", end_tip=sha)["pushed"] == sha)
print("p-gone-moved", af.landing_fields(gone, "p-gone", end_tip="0" * 40)["pushed"])
print("p-utd-gone", af.landing_fields(gone, "p-utd-gone", end_tip=sha)["pushed"])
print("p-later-end", af.landing_fields(t, "p-later", end_tip="2" * 40)["pushed"])
with patch.object(af, "remote_heads", return_value=None):
    print("p-gone-offline", af.landing_fields(gone, "p-gone", end_tip=sha)["pushed"])
print("p-utd-moved", af.landing_fields(t, "p-utd", end_tip=t.tip)["pushed"])
wt = os.path.join(d, "wt-utd")
subprocess.run(["git", "-C", t.primary, "fetch", "-q", "origin", br], check=True)
subprocess.run(["git", "-C", t.primary, "worktree", "add", "-q", "--detach", wt, "FETCH_HEAD"], check=True)
at = types.SimpleNamespace(primary=t.primary, branch=br, path=wt)
print("p-utd", af.landing_fields(at, "p-utd", end_tip=sha)["pushed"] == sha, "p-utd-other", af.landing_fields(at, "p-utd-other", end_tip=sha)["pushed"])
print("p-utd-unknown", af.landing_fields(at, "p-utd")["pushed"])
PY
python3 "$T/push.py" "$B/autofinish-run" "$W" > "$T/out" 2>&1
has "$T/out" "p-ok True True main True" "pushed: the sha the run's own push sent, origin's branch holding it at the end; never the local HEAD; the base and its tip"
has "$T/out" "p-list True True" "  a tool result as a list of text blocks, a fast-forward's two dots"
has "$T/out" "p-later None" "  a later push that origin does not hold: unknown, never the earlier one"
has "$T/out" "p-cat None" "  a push report the session only printed: no push"
has "$T/out" "p-other None" "  a push of another branch: no push of this one"
has "$T/out" "p-none None" "  no transcript: unknown"
has "$T/out" "p-blob True True" "  api-request-blob transcript rows are ignored by push_sent"
has "$T/out" "p-gone None" "  a branch origin no longer has (merged and deleted), without an owned HEAD: unknown"
has "$T/out" "p-gone-end True" "  …and with an owned HEAD matching the session's push report: resolved to that full sha (settle-pushed-unknown)"
has "$T/out" "p-gone-moved None" "  …and unknown when the owned HEAD does not match the push report"
has "$T/out" "p-utd-gone None" "  …and unknown when the last push was up-to-date (names no sha)"
has "$T/out" "p-later-end None" "  …and unknown when origin still has the branch at a different head even if end_tip matches"
has "$T/out" "p-gone-offline None" "  …and unknown when ls-remote fails (origin did not answer)"
has "$T/out" "p-utd True p-utd-other None" "  a push that found origin up to date: origin's head, the worktree at it (the hook pushed first); never another branch's"
has "$T/out" "p-utd-moved None" "  …and unknown while the worktree's HEAD is not origin's head"
has "$T/out" "p-utd-unknown None" "  …and unknown without an owned HEAD snapshot even when today's HEAD matches origin"

next_tip "ledger: a run with no arm"; N0=$(rows)
STUB_REPLY="$T/stop.txt" af --rule A --by sweep > /dev/null 2>&1; ended; SID=$(field session)
check "$(rows)" "$((N0 + 1))" "the rotation off: a row all the same"
RREC=$(ls "$LOGS"/run-seed-runs/*."${SID:0:8}".json | head -1)
check "$(tail -1 "$ROWS" | python3 -c '
import json, sys
r = json.load(sys.stdin); d = json.load(open(sys.argv[1]))
print(r["arm"], r["coin"], r["forced"], r["model"] == d["model"] and bool(r["model"]), r["effort"], r["by"], r["rule"],
      r["outcome"], r["gate"], r["pushed"], r["base"], r["base_tip"] == sys.argv[2], r["landing"])' "$RREC" "$(git -C "$T/origin.git" rev-parse main)")" \
  "None None False True medium sweep A stopped G4 None main True None" "  arm null, the model dispatch ran and the finish skill's effort (not dispatch's), by and rule; the base and its tip; no push read (the stub never pushed)"
check "$(python3 -c 'import json, sys; s = json.load(open(sys.argv[1])); print(s.get("base"), "pushed" in s, len(s.get("base_tip") or ""))' "$STATE")" \
  "main False 40" "  the record gains the base and its tip; an unknown push is left out"
"$B/autofinish-run" rotation --json > "$T/out" 2>&1
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["armless"] >= 1, d["arms"]["(no arm)"]["runs"] == d["armless"])' "$T/out")" \
  "True True" "  rotation counts arm-less rows apart, never in an arm"

# --settle: no-landing rows of repo2; P<n> the head the run pushed, BT main's tip at the run's end
LIVE="$T/r2-live"; git -C "$R2" worktree add -q -b b-live "$LIVE" main
# a peer's run ends in the repo's autofinished, its row on that Mac: one after l-peer's row; l-peerown's own end
# before its row, and a never-started line after it (nothing ran)
AFD="$(git -C "$R2" rev-parse --path-format=absolute --git-common-dir)/claude"; mkdir -p "$AFD"
printf '%s\n' "2026-10-10T11:30:00-07:00 stopped l-peer no-landing a peer's run" \
  "2026-10-10T10:20:00-07:00 stopped l-peerown no-landing its own end" \
  "2026-10-10T11:30:00-07:00 never-started l-peerown nothing ran" >> "$AFD/autofinished"
mkdir -p "$T/link" && ln -s "$R2" "$T/link/repo2"   # another spelling of repo2 (its scope's glob still matches)
mkdir -p "$(git -C "$LIVE" rev-parse --absolute-git-dir)/claude"
printf '{"started": "2026-10-10T11:00:00-07:00", "session": "l-live-2"}\n' > "$(git -C "$LIVE" rev-parse --absolute-git-dir)/claude/autofinish.json"
python3 - "$ROWS" "$R2" "$T/link/repo2" "$CLAUDE_CONFIG_DIR" "$T/alt-acct" "$LOGS/run-seed-runs" <<'PY'
import json, os, sys
rows, primary, link, cdir, alt_cdir, runs_dir = sys.argv[1:7]
def row(b, pr, sid=None, started="2026-10-10T10:00:00-07:00", nopr=False, **k):
    r = {"ts": "2026-10-10T13:00:00-07:00", "host": "laptop", "repo": "repo2", "primary": primary, "slug": "test/repo2",
         "main": "main", "branch": b, "session": sid or b, "started": started, "arm": "opus-medium", "coin": 0,
         "outcome": "stopped", "gate": "no-landing", "pr": pr, "pushed": "%040x" % pr, "base": "main", "base_tip": "b" * 40,
         "settled": None, "landing": None}
    if nopr:   # merged before the run ended: no open PR to record
        r["pr"] = None
    r.update(k)
    return r
def write_tr(root, sid, cmd, out, at="2026-10-10T18:30:00Z", mode="w"):   # 11:30 PDT: before the rows' ts, 13:00
    p = os.path.join(root, "projects", "settle")
    os.makedirs(p, exist_ok=True)
    stamp = {"timestamp": at} if at else {}
    with open(os.path.join(p, sid + ".jsonl"), mode) as f:
        f.write(json.dumps({"type": "assistant", **stamp, "message": {"content": [
            {"type": "tool_use", "id": "u0", "name": "Bash", "input": {"command": cmd}}]}}) + "\n")
        f.write(json.dumps({"type": "user", **stamp, "message": {"content": [
            {"type": "tool_result", "tool_use_id": "u0", "content": out}]}}) + "\n")
send = "git push --force-with-lease -u origin "
upd = lambda new, ref: " + 1111111...%s %s -> %s (forced update)" % (new, ref, ref)
# settle-pushed-unknown: rows whose merge deleted the branch before ls-remote ran (`pushed: None`)
write_tr(cdir, "l-gone-ok", send + "l-gone-ok", upd("f115246", "l-gone-ok"))
write_tr(cdir, "l-gone-moved", send + "l-gone-moved", upd("f226357", "l-gone-moved"))
write_tr(cdir, "l-gone-reset", send + "l-gone-reset", upd("b" * 7, "l-gone-reset"))
write_tr(cdir, "l-gone-mcs", send + "l-gone-mcs", upd("f337468", "l-gone-mcs"))
write_tr(cdir, "l-gone-utd", send + "l-gone-utd", "Everything up-to-date")
write_tr(cdir, "l-gone-short", send + "l-gone-short", upd("f448579", "l-gone-short"))
write_tr(cdir, "l-gone-exact", send + "l-gone-exact", upd("f66a79b", "l-gone-exact"))
write_tr(cdir, "l-gone-empty", send + "l-gone-empty", upd("f77b8ac", "l-gone-empty"))
write_tr(cdir, "l-gone-later", send + "l-gone-later", upd("f88c9bd", "l-gone-later"))
# a session resumed after its row was written: that push is a later run's (settle-fallback-until)
AFTER = "2026-10-10T20:30:00Z"   # 13:30 PDT
write_tr(cdir, "l-gone-resumed", send + "l-gone-resumed", upd("f99dace", "l-gone-resumed"), at=AFTER)
write_tr(cdir, "l-gone-both", send + "l-gone-both", upd("faaebdf", "l-gone-both"))
write_tr(cdir, "l-gone-both", send + "l-gone-both", upd("2222222", "l-gone-both"), at=AFTER, mode="a")
write_tr(cdir, "l-gone-unstamped", send + "l-gone-unstamped", upd("fbbfce0", "l-gone-unstamped"), at=None)
# the PR merged before the run ended: comment() found no open PR, so the row has no `pr` either
write_tr(cdir, "l-nopr-sent", send + "l-nopr-sent", upd("fccad01", "l-nopr-sent"))
write_tr(cdir, "l-nopr-other", send + "l-nopr-other", upd("fddbe12", "l-nopr-other"))
# alternate login config_dir recorded in run-seed-runs, not CLAUDE_CONFIG_DIR or the default config dir
write_tr(alt_cdir, "l-gone-acct", send + "l-gone-acct", upd("f55968a", "l-gone-acct"))
os.makedirs(runs_dir, exist_ok=True)
with open(os.path.join(runs_dir, "2026-10-10.l-gone-a.json"), "w") as f:
    json.dump({"session": "l-gone-acct", "config_dir": alt_cdir}, f)
out = [row("l-ok", 60), row("l-reset", 61, pushed="b" * 40), row("l-net0", 62), row("l-older", 63),
       row("l-missing", 64, base_tip=None), row("l-moved", 65),
       row("l-later", 66, sid="l9a"), row("l-later", 66, sid="l9b", started="2026-10-10T11:00:00-07:00"),
       row("l-before", 67), row("l-base", 68), row("l-mcs", 69), row("l-by", 70), row("l-open", 71), row("l-closed", 72),
       row("b-live", 74, sid="l-live-1"), row("l-stopped", 75, gate="G1r"),
       row("l-peer", 76, ts="2026-10-10T10:30:00-07:00"), row("l-peerown", 77, ts="2026-10-10T10:30:00-07:00"),
       row("l-spell", 78, sid="ls-a"), row("l-spell", 78, sid="ls-b", started="2026-10-10T11:00:00-07:00", primary=link),
       row("l-ns", 79, sid="ln-a"), row("l-ns", 79, sid="ln-b", started="2026-10-10T11:00:00-07:00",
                                         outcome="never-started", gate="never-started"),
       row("l-gone-ok", 80, pushed=None), row("l-gone-moved", 81, pushed=None),
       row("l-gone-reset", 82, pushed=None), row("l-gone-mcs", 83, pushed=None),
       row("l-gone-utd", 84, pushed=None), row("l-gone-nopush", 85, pushed=None),
       row("l-gone-acct", 86, pushed=None), row("l-gone-short", 87, pushed=None),
       row("l-gone-exact", 88), row("l-gone-empty", 89, pushed=None),
       row("l-gone-later", 90, pushed=None),
       row("l-gone-later", 90, sid="l-gone-later-2", started="2026-10-10T11:00:00-07:00", gate="G1r"),
       row("l-gone-resumed", 91, pushed=None), row("l-gone-both", 92, pushed=None),
       row("l-gone-unstamped", 93, pushed=None),
       row("l-nopr-sent", 94, nopr=True, pushed=None), row("l-nopr-full", 95, nopr=True),
       row("l-nopr-other", 96, nopr=True, pushed=None)]
old = row("l-old", 73)
for k in ("pushed", "base", "base_tip", "landing"):
    old.pop(k)
out.append(old)
with open(rows, "a") as f:
    f.writelines(json.dumps(r) + "\n" for r in out)
PY
cat > "$T/api_land.py" <<'PY'
import json, os
MERGED = "2026-10-10T19:00:00Z"   # 12:00 PDT: after every row's start but l-before's merge
def api(method, path, body=None, tok=None, timeout=15):
    with open(os.environ["STUB_LAND_LOG"], "a") as f:
        f.write(path + "\n")
    if path.startswith("/repos/test/repo2/pulls?state=closed&"):   # the listing: no merged_by, additions or deletions
        b = path.split("head=test:", 1)[1]
        heads = {"l-nopr-sent": [(97, "e" * 40, b, "main"), (98, "fccad01" + "a" * 33, "another", "main"),
                                 (94, "fccad01" + "a" * 33, b, "main")],
                 "l-nopr-full": [(99, "%040x" % 95, b, "release"), (95, "%040x" % 95, b, "main")],
                 "l-nopr-other": [(96, "e" * 40, b, "main")]}.get(b, [])
        return 200, [{"number": n, "state": "closed", "merged_at": MERGED, "head": {"sha": s, "ref": r}, "base": {"ref": t}}
                     for n, s, r, t in heads]
    if not path.startswith("/repos/test/repo2/pulls/") or "/" in path[len("/repos/test/repo2/pulls/"):]:
        return 404, None
    n = int(path.rsplit("/", 1)[1]); pushed = "%040x" % n
    p = {"number": n, "state": "closed", "merged_at": MERGED, "base": {"ref": "main"}, "head": {"sha": pushed},
         "merge_commit_sha": "c" * 40, "merged_by": {"login": "automerge"}, "additions": 3, "deletions": 1}
    p.update({61: {"head": {"sha": "b" * 40}},             # (5) the branch reset onto main: the head is main's tip
              62: {"additions": 0, "deletions": 0},        # (8) commits that net to nothing
              63: {"head": {"sha": "d" * 40}},             # (4) an older PR of the branch, merged at another head
              65: {"head": {"sha": "e" * 40}},             # (4) origin's head moved after the run: a second push merged
              67: {"merged_at": "2026-10-10T16:00:00Z"},   # (2) merged before the run started
              68: {"base": {"ref": "release"}},            # (3) merged into another base
              69: {"merge_commit_sha": pushed},            # (6) no merge commit apart from the head
              70: {"merged_by": None},                     # (7) nobody merged it
              71: {"state": "open", "merged_at": None},    # open: read again later
              72: {"merged_at": None},                     # closed unmerged
              80: {"head": {"sha": "f115246" + "a" * 33}}, # settle-pushed-unknown: merged at session's own push
              81: {"head": {"sha": "e" * 40}},             # merged at a head the push report does not name: left open
              82: {"head": {"sha": "b" * 40}},             # (5) push_sent matches head, which equals base_tip
              83: {"head": {"sha": "f337468" + "a" * 33}, "merge_commit_sha": "f337468" + "a" * 33},  # (6)
              86: {"head": {"sha": "f55968a" + "a" * 33}}, # alternate login config_dir via run_record
              87: {"head": {"sha": "f448579"}},             # malformed truncated API head: left open
              88: {"head": {"sha": "f66a79b" + "a" * 33}}, # (4) transcript cannot override recorded pushed
              89: {"head": {"sha": "f77b8ac" + "a" * 33}, "additions": 0, "deletions": 0},  # (8)
              90: {"head": {"sha": "f88c9bd" + "a" * 33}},  # (9) a later finish ran
              91: {"head": {"sha": "f99dace" + "a" * 33}},  # merged at the resumed session's own later push
              92: {"head": {"sha": "faaebdf" + "a" * 33}},  # merged at the push before the row, not the later one
              93: {"head": {"sha": "fbbfce0" + "a" * 33}},
              94: {"head": {"sha": "fccad01" + "a" * 33}}}.get(n, {}))
    return 200, p
PY
: > "$T/api_land.log"
STUB_LAND_LOG="$T/api_land.log" AUTOFINISH_API_STUB="$T/api_land.py" "$B/autofinish-run" rotation --settle > "$T/out" 2>&1; check "$?" "0" "rotation --settle over no-landing rows"
has "$T/out" "10 landing(s) settled now" "  ten runs proved landed (four via push_sent, two whose row had no PR)"
land() { python3 - "$ROWS" "$1" <<'PY'
import json, sys
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r.get("session") == sys.argv[2]:
        print(r.get("landing"), (r.get("landing_why") or "-").split(" ")[0], r.get("merged_at"))
PY
}
check "$(land l-ok)" "settled - 2026-10-10T19:00:00Z" "  all nine hold: launched (settled), the merge time kept"
check "$(land l-reset)" "unknown (5) 2026-10-10T19:00:00Z" "  a branch reset onto main (the head is the base's tip): unknown (5)"
check "$(land l-net0)" "unknown (8) 2026-10-10T19:00:00Z" "  work that nets to nothing: unknown (8)"
check "$(land l-older)" "unknown (4) 2026-10-10T19:00:00Z" "  an older merged PR at another head: unknown (4)"
check "$(land l-missing)" "None - None" "  a field missing: never read (1)"
check "$(land l-moved)" "unknown (4) 2026-10-10T19:00:00Z" "  origin's head moved after the run, a second push merged: unknown (4)"
check "$(land l9a)" "unknown (9) 2026-10-10T19:00:00Z" "  a later run readied the same head before the merge: the earlier row unknown (9)"
check "$(land l9b)" "settled - 2026-10-10T19:00:00Z" "  …and the later one settles"
check "$(land l-before)" "unknown (2) 2026-10-10T16:00:00Z" "  merged before the run started: unknown (2)"
check "$(land l-base)" "unknown (3) 2026-10-10T19:00:00Z" "  merged into another base: unknown (3)"
check "$(land l-mcs)" "unknown (6) 2026-10-10T19:00:00Z" "  no merge commit apart from the head: unknown (6)"
check "$(land l-by)" "unknown (7) 2026-10-10T19:00:00Z" "  no merged_by: unknown (7)"
check "$(land l-open)" "None - None" "  an open PR: read again at the next settle"
check "$(land l-closed)" "unknown (2) None" "  closed unmerged: unknown"
check "$(land l-peer)" "unknown (9) 2026-10-10T19:00:00Z" "  a peer Mac's run on the branch ended after the row, before the merge (its autofinished line): unknown (9)"
check "$(land l-peerown)" "settled - 2026-10-10T19:00:00Z" "  …but the row's own end before it, and a never-started line, are no later run"
check "$(land ls-a)" "unknown (9) 2026-10-10T19:00:00Z" "  a later run whose row spells the repo by a link (same_repo, real paths): unknown (9)"
check "$(land ls-b)" "settled - 2026-10-10T19:00:00Z" "  …and the later one settles"
check "$(land ln-a)" "settled - 2026-10-10T19:00:00Z" "  a later row that never started ran nothing: no later run (9)"
check "$(land l-live-1)" "unknown (9) 2026-10-10T19:00:00Z" "  a later run still going (its worktree's record, no row yet): unknown (9)"
check "$(land l-stopped)" "None - None" "  a stop at another gate is never settled"
check "$(land l-old)" "None - None" "  a row from before S1, its branch's PR merged: never settled on its branch name"
check "$(land l-gone-ok)" "settled - 2026-10-10T19:00:00Z" "  pushed unknown (branch deleted by merge), transcript push_sent matches merged head: settled (settle-pushed-unknown)"
check "$(land l-gone-moved)" "None - None" "  pushed unknown, merged head is not the transcript's: left open (check --ci pushes heads no report names)"
check "$(land l-gone-reset)" "unknown (5) 2026-10-10T19:00:00Z" "  pushed unknown, transcript push_sent matches base_tip: unknown (5)"
check "$(land l-gone-mcs)" "unknown (6) 2026-10-10T19:00:00Z" "  pushed unknown, merge_commit_sha equals merged head: unknown (6)"
check "$(land l-gone-utd)" "None - None" "  pushed unknown, transcript only had up-to-date push: never read (1)"
check "$(land l-gone-nopush)" "None - None" "  pushed unknown, no transcript push report: never read (1)"
check "$(land l-gone-acct)" "settled - 2026-10-10T19:00:00Z" "  pushed unknown, transcript in alternate login config_dir via run_record: settled"
check "$(land l-gone-short)" "None - None" "  pushed unknown, malformed short API head: left open"
check "$(land l-gone-exact)" "unknown (4) 2026-10-10T19:00:00Z" "  recorded pushed disagrees with merged head: transcript cannot override it"
check "$(land l-gone-empty)" "unknown (8) 2026-10-10T19:00:00Z" "  pushed unknown, matching transcript but an empty diff: unknown (8)"
check "$(land l-gone-later)" "unknown (9) 2026-10-10T19:00:00Z" "  pushed unknown, matching transcript but a later finish ran: unknown (9)"
check "$(land l-gone-resumed)" "None - None" "  the only push came after the row was written (a resumed session): never read (settle-fallback-until)"
check "$(land l-gone-both)" "settled - 2026-10-10T19:00:00Z" "  …and with a push before the row too, that one is the run's: settled"
check "$(land l-gone-unstamped)" "None - None" "  …and an unstamped transcript row is no push of this run"
check "$(land l-nopr-sent)" "settled - 2026-10-10T19:00:00Z" "  no PR recorded (it merged before the run ended): found by the transcript's head, never by the branch alone"
check "$(land l-nopr-full)" "settled - 2026-10-10T19:00:00Z" "  …and by the recorded pushed head, a newer PR of it into another base passed over"
check "$(land l-nopr-other)" "None - None" "  …and a branch whose merged PR has another head is never read"
check "$(python3 -c 'import json, sys
for l in open(sys.argv[1]):
    r = json.loads(l)
    if r.get("session") in ("l-nopr-sent", "l-nopr-full", "l-nopr-other"): print(r["pr"], end=" ")' "$ROWS")" "94 95 None " "  the PR found is written into the row, for its 48 h read"
check "$(grep -cE '/pulls/(64|73|75|84|85|91|93|96|97|98|99)$' "$T/api_land.log")" "0" "  and neither it, a row with no push proof, the row missing a field nor another gate's stop asked GitHub"
"$B/autofinish-run" rotation --json > "$T/out" 2>&1
check "$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d["arms"]["opus-medium"]["landed_settled"])' "$T/out")" \
  "10" "  rotation: launched (settled) counted on its own"
: > "$T/api_land.log"
STUB_LAND_LOG="$T/api_land.log" AUTOFINISH_API_STUB="$T/api_land.py" "$B/autofinish-run" rotation --settle > "$T/out" 2>&1
has "$T/out" "0 landing(s) settled now" "  a second settle changes no row it read"
check "$(sed -nE 's|^/repos/test/repo2/pulls/([6-9][0-9])$|\1|p' "$T/api_land.log" | sort -u | tr '\n' ' ')" "60 66 71 77 78 79 80 81 86 87 92 94 95 " \
  "  and asks GitHub again only for the rows left open and the settled rows' 48 h (of these cases' PRs)"
python3 - "$B/autofinish-run" "$R2" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, os, sys, types
af = importlib.machinery.SourceFileLoader("afr", sys.argv[1]).load_module()
t = types.SimpleNamespace(primary=sys.argv[2], repo="repo2", branch="l-gone-moved")
print("found", af._verdict_settle_rotation(t, {"session": "l-gone-moved", "pr": 81, "head": "e" * 40}, "2026-10-10T19:00:00Z"))
bad = os.path.join(af.RUNS, "2026-10-10.l-nodict.json")
with open(bad, "w") as f:
    f.write("[]")
print("nodict", af.push_sent("l-nodict", "l-nodict"))
os.remove(bad)
PY
has "$T/out" "found True" "  the lander's verdict after a settle finds the row"
check "$(land l-gone-moved)" "settled - 2026-10-10T19:00:00Z" "  …and settles it: the settle before it left the row open"
has "$T/out" "nodict None" "  a run record that is no object is passed over, never a crash"
rm -f "$LOGS/run-seed-runs/2026-10-10.l-gone-a.json"

python3 - "$B/autofinish-run" > "$T/out" 2>&1 <<'PY'
import importlib.machinery, sys
af = importlib.machinery.SourceFileLoader("afr", sys.argv[1]).load_module()
for w in ("⚠ step 1 — not merged: the check failed twice", "⚠ step 1 — the review found 3 defects",
          "⚠ the checkpoint hook refused the commit", "⚠ the panel session is still alive",
          "⚠ step 11 — the merge was refused", "⚠ the review gate refused", "⚠ 2 open items", "⚠ the live system differs",
          "⚠ step 1 — the check failed; the review never ran", "⚠ the deployment differs", "⚠ the branch is still unmerged",
          "⚠ automerge refused: the base is protected", "⚠ the redeploy differs", "⚠ the worktree deadlocked",
          "⚠ step 1 — review: D2 asked of the skipper",
          "⚠ step 11 — no check verdict after an hour of waiting. This repo has no CI line, and the laptop had no room "
          "for the local check. Everything else passed. The branch is curated and pushed, but it is not readied or merged, "
          "and no PR is open.",
          "⚠ step 11 — check: no check verdict after an hour of waiting. CI has no line for this repo (no "
          "`.github/ci/share.sh` or `.github/ci/line`). Each try's last summary line:",
          "⚠ step 11.2 — check: no verdict",
          "⚠ step 11 — push refused: the lease on origin's branch moved (the check had passed)",
          "⚠ step 11 — the check passed, but the merge was refused",
          "⚠ step 11 — rebase conflict after origin/main moved (merged #57 touched hooks/x.py)",
          "⚠ step 11: no check verdict after an hour of waiting.",
          "⚠ step 11 — the check passed; the merge was refused",
          "⚠ step 11 — check green. pr merge refused: the PR is DIRTY",
          "⚠ step 11.3 — the check passed and the review is clean; held: a binary",
          "⚠ step 11 — [repo#9 (the check line's shares)](https://github.com/o/r/pull/9) is ready but not merged",
          "⚠ step 11 — [repo#9 (check line runs the shard)](https://github.com/o/r/pull/9) waits for the owner's tap",
          "⚠ step 11 — [repo#9 ([S3] check line)](https://github.com/o/r/pull/9) waits for the owner's tap",
          "⚠ step 11 — [repo#54 (summary)](https://github.com/o/r/pull/54) check failed",
          "⚠ step 11 — [repo#54 (merge prep)](https://github.com/o/r/pull/54): check failed",
          "⚠ step 11 — [repo#9 (check)](https://github.com/o/r/pull/9): the check passed; merge refused",
          "⚠ step 11 — CI's required `check` failed on [repo#93 (summary)](https://github.com/o/r/pull/93), so the PR didn't merge",
          "⚠ step 11.2 — FAILED 0/2 CI checks passed",
          "⚠ step 11.2 — FAILED 1/2 CI checks passed",
          "⚠ step 11 — check failed (1/2 checks passed)",
          "⚠ step 11 — check failed — 2/3 checks passed (local inputs included)",
          "⚠ step 11 — 2/2 CI checks passed; merge refused",
          "⚠ step 11 — 2/2 checks passed; held: a binary",
          "⚠ step 11 — refusing to allow an OAuth App to create or update workflow `.github/workflows/check.yml` without `workflow` scope",
          "⚠ step 11.1 — conflict in `.github/workflows/check.yml`",
          "⚠ step 11 — conflict in `modules/wharf-runs/tests/check.sh`",
          "⚠ step 11 — `.github/workflows/check.yml` rejected",
          "⚠ step 11.2 — modules/wharf-runs/tests/check.sh failed",
          "⚠ step 11.2 — CI red after its one rerun: wharf-runs-core's `test_builder_coin` fails on the PR's required `check-linux`",
          "⚠ step 11 — CI: the required macOS `check` is red because the runner can't open a TLS connection to GitHub. Nothing was merged.",
          "⚠ step 11.2 — check: FAILED 11/13, 2 red before the linger stopped the line",
          "⚠ step 11 — check.yml failed on the PR",
          "⚠ step 11 — the checks are green; the merge was refused",
          "⚠ step 11 — all checks are green; held: a binary",
          "⚠ step 11 — the required `check` passed; the merge was refused",
          "⚠ step 11 — check: green; `pr merge` refused: main moved",
          "⚠ step 11 — PR #7 waits for the owner's tap, its checks are green",
          "⚠ step 11 — the check passed, but the launch failed",
          "⚠ step 11.2 — check: push refused, the lease on origin's branch moved",
          "⚠ step 11 — the required check never ran: refusing to allow an OAuth App to create or update workflow `.github/workflows/ci.yml` without `workflow` scope",
          "⚠ step 11.4 — GitHub refused, a required check is still pending",
          "⚠ step 11.3 — `pr ready` refused, the failed check's receipt names another tip",
          "⚠ step 11 — shard 3/8 check passed; merge refused",
          "⚠ step 11 — `claude/laptop/2026-12-19-g11-check-stop` is ready and waits for the owner's tap",
          "⚠ step 11 — PR #9 (the failed check line) waits for the owner's tap",
          "⚠ step 11 — main is already checked out at /x, so the pull was refused"):
    print(af.gate_of(w))
PY
check "$(tr '\n' ' ' < "$T/out")" "G1 G1r stop stop G11 G1r G4 G1 G1 G1 G11 G11 G1 G0 G1r G1 G1 G1 G11 G11 G11 G1 G11 G11 G11 G11 G11 G11 G1 G1 G11 G11 G1 G1 G1 G1 G11 G11 G11 G11 G11 G11 G1 G1 G1 G1 G1 G11 G11 G11 G11 G11 G11 G11 G11 G11 G11 G11 G11 G11 G11 " \
  "gate_of: step first (step 1 never the merge's G11), step 1 split into G1r and G1 (G1r only when the review is the stop it names); words as words (checkpoint no check, alive no live; deployment, unmerged, automerge, redeploy and deadlocked still read); the finish skill's ask road's line is G1r, the gate stalls' asked exemption reads (framework overhead S13); step 11's check stop (the real lines of 2026-12-18/19, a sub-step's, the colon form, partial check counts, check.sh failures) is G1, a push, merge, conflict or rebase refusal, workflow-scope refusal, .yml workflow path or a held stop G11 even where it names the check it passed, past the head's ';' or '. ' too; links, branch names and PR summaries stripped before the cut; G1 needs a red word"
rm -f "$ROT"; unset CLAUDE_REPOS_JSON

echo "the verdict: what the caller prints is what dispatch reached, never predicted (night-landings finding 1)"
# stand-ins for dispatch --start: (a) the run's header, its own --session-id ($6) in it, then it goes on; (b) FAILED for
# room, exit 1; (c) silent (dispatch-hang); (d) another session's header and FAILED line in the shared log, then silent
cat > "$T/dispatch-header" <<EOF
#!/bin/bash
echo \$PPID > "$T/hdr.waiter"
echo "== claude 4242, session \$6, screen s, name \"finish-demo\"; state /x"
exec sleep 60
EOF
cat > "$T/dispatch-sibling" <<EOF
#!/bin/bash
echo \$PPID > "$T/sib.waiter"
echo "== claude 999, session aaaaaaaa-0000-4000-8000-000000000000, screen s, name \"finish-demo\"; state /x"
echo "FAILED: buildbox: no room: 86 % free, under 101 % (wharf-runs/headroom buildbox:); not starting another"
exec sleep 60
EOF
cat > "$T/dispatch-noroom" <<EOF
#!/bin/bash
echo "FAILED: buildbox: no room: 86 % free, under 101 % (wharf-runs/headroom buildbox:); not starting another"; exit 1
EOF
chmod +x "$T/dispatch-header" "$T/dispatch-sibling" "$T/dispatch-noroom"

next_tip "verdict: header"; : > "$T/api.log"
AUTOFINISH_DISPATCH="$T/dispatch-header" af > "$T/out" 2> "$T/err"; check "$?" "0" "a run's header in the log: started, exit 0"
has "$T/out" 'started: /finish claude/laptop/2026-10-05-demo --unattended — window "finish-demo"' "  the line is the started one"
check "$(field ended)" "null" "  the run goes on: not ended"
check "$([ -f "$LOCK" ] && echo held || echo free)" "held" "  and holds the lock"
kill -TERM "$(cat "$T/hdr.waiter")"; ended

next_tip "verdict: a sibling's lines"; : > "$T/api.log"; rm -f "$T/sib.waiter"
AUTOFINISH_VERDICT_S=2 AUTOFINISH_DISPATCH="$T/dispatch-sibling" af > "$T/out" 2> "$T/err"; check "$?" "0" "another session's header and FAILED line: not this run's verdict, exit 0"
has "$T/out" "not confirmed after 2 s:" "  not confirmed, neither started nor refused"
hasnt "$T/out" "started:" "  no \"started\" line for another session's header"
hasnt "$T/err" "not started" "  no refusal for another session's FAILED line"
check "$(field ended)" "null" "  the run is not ended: the waiter settles it"
for _ in $(seq 1 50); do [ -s "$T/sib.waiter" ] && break; sleep 0.2; done
kill -TERM "$(cat "$T/sib.waiter")"; ended

next_tip "verdict: no room"; : > "$T/api.log"
AUTOFINISH_DISPATCH="$T/dispatch-noroom" af > "$T/out" 2> "$T/err"; check "$?" "5" "dispatch refused for room: exit 5, not 0 and not 1"
has "$T/err" "not started: buildbox: no room: 86 % free, under 101 % (wharf-runs/headroom buildbox:); not starting another" "  dispatch's own FAILED text"
has "$T/err" "the next step waits for a run to end" "  in the cap's waiting words (CAP_RE, ASK_EXEMPT_RE)"
hasnt "$T/out" "started" "  no \"started\" line"
ended
check "$(field outcome)/$(field gate)" "never-started/refused" "  the state: never-started at refused, ended"
check "$([ -f "$LOCK" ] && echo kept || echo gone)" "gone" "  the lock given back"
check "$(wc -c < "$T/api.log" | tr -d ' ')" "0" "  nothing on the PR: nothing ran"
next_tip "verdict: refused, again"
AUTOFINISH_DISPATCH="$T/dispatch-noroom" af > /dev/null 2>&1; check "$?" "5" "  the tip may start again, and is refused again as plainly"; ended

next_tip "verdict: silent"; : > "$T/api.log"; rm -f "$T/hang.waiter"
AUTOFINISH_VERDICT_S=2 AUTOFINISH_DISPATCH="$T/dispatch-hang" af > "$T/out" 2> "$T/err"; check "$?" "0" "dispatch silent past the bound: exit 0, as callers read a start that may begin"
has "$T/out" "not confirmed after 2 s: dispatch has not said whether the run began" "  not confirmed, on stdout"
has "$T/out" 'window "finish-demo"; read '"$LOGS/$AUTOFINISH_DAY-dispatch-finish-demo.log" "  naming the window and the log"
hasnt "$T/out" "started:" "  no \"started\" line"
check "$(field ended)" "null" "  the run is not ended: the waiter settles it"
check "$([ -f "$LOCK" ] && echo held || echo free)" "held" "  the lock stays"
for _ in $(seq 1 50); do [ -s "$T/hang.waiter" ] && break; sleep 0.2; done
kill -TERM "$(cat "$T/hang.waiter")"; ended

echo "a second repo, its own origin: the origin gate's fixture (the peer road's until finish-as-task)"
# the laptop's repo in the projects folder, on its own bare origin
git init -q --bare "$T/land.git"
L="$HOME/projects/land"; git init -q -b main "$L"
git -C "$L" config user.email t@t; git -C "$L" config user.name t
printf -- '- check: `true`\n' > "$L/AGENTS.md"; git -C "$L" add AGENTS.md; git -C "$L" commit -qm init
git -C "$L" remote add origin https://github.com/test/land.git
git -C "$L" config url."$T/land.git".insteadOf https://github.com/test/land.git
LB=claude/laptop/2026-10-22-land; LW="$L/.claude/worktrees/land"
git -C "$L" worktree add -q -b $LB "$LW" main
echo work > "$LW/f"; git -C "$LW" add f; git -C "$LW" commit -qm "the land work" -m "Prompt: land it from the peer"
git -C "$L" send-pack "$T/land.git" "$LB:refs/heads/$LB" "main:refs/heads/main" >/dev/null 2>&1
git -C "$L" update-ref refs/remotes/origin/main main
LGD="$(git -C "$LW" rev-parse --absolute-git-dir)"; LSTATE="$LGD/claude/autofinish.json"; LLOCK="$LGD/claude/owner.json"
lfield() { python3 -c 'import json, sys; v = json.load(open(sys.argv[1])).get(sys.argv[2]); print("null" if v is None else v)' "$LSTATE" "$1"; }
lended() { for _ in $(seq 1 200); do [ "$(lfield ended 2>/dev/null)" != null ] && [ -n "$(lfield ended 2>/dev/null)" ] && return 0; sleep 0.2; done; echo "  (no end recorded here in 40 s)"; tail -5 "$LOGS"/*-dispatch-finish-land.log 2>/dev/null; return 1; }
laf() { AUTOFINISH_HOST=laptop CLAUDE_CODE_SESSION_ID=caller "$B/autofinish-run" "$LW" "$@"; }
lnext() { git -C "$LW" commit -q --allow-empty -m "$1"; }

echo "the origin gate: a tip origin moved past is fast-forwarded or refused (finish-stale-tip)"
# lsync: origin's branch at this worktree's tip. origin_on <message>: origin gains a commit this worktree never saw,
# its sha on stdout. Both without a push verb in this file's text, as the fixture above (the checkpoint hook reads command text)
lsync() { git -C "$L" send-pack "$T/land.git" "+$LB:refs/heads/$LB" >/dev/null 2>&1; }
# Each changes a file, gate-file.txt, to its message: a fast-forward that moved only HEAD would show
origin_on() { local o="$T/land.git" p b; p=$(git -C "$o" rev-parse "refs/heads/$LB"); b=$(printf '%s\n' "$1" | git -C "$o" hash-object -w --stdin)
  GIT_INDEX_FILE="$T/land.idx" git -C "$o" read-tree "$p"; GIT_INDEX_FILE="$T/land.idx" git -C "$o" update-index --add --cacheinfo "100644,$b,gate-file.txt"
  git -C "$o" update-ref "refs/heads/$LB" "$(git -C "$o" -c user.name=t -c user.email=t@t commit-tree "$(GIT_INDEX_FILE="$T/land.idx" git -C "$o" write-tree)" -p "$p" -m "$1")"
  rm -f "$T/land.idx"; git -C "$o" rev-parse "refs/heads/$LB"; }
catch_up() { git -C "$LW" fetch -q origin; git -C "$LW" merge -q --ff-only "$(git -C "$T/land.git" rev-parse "refs/heads/$LB")"; }
lhead() { git -C "$LW" rev-parse HEAD; }
calls() { wc -l < "$T/claude.calls" | tr -d ' '; }

lnext "gate: a stop on this tip"; lsync; GOLD=$(lhead)
STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; lended
GNEW=$(origin_on "the build, on origin")
STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "0" "here, behind and clean: started, though its old tip has a stop on record"
has "$T/out" "autofinish-run: $LB fast-forwarded from ${GOLD:0:7} to ${GNEW:0:7}, origin's tip: that tip is the one landed" "  saying so in one line"
hasnt "$T/out" "no retry on the same tip" "  the tip refusal read the tip it lands"
check "$(lhead)/$(cat "$LW/gate-file.txt")" "$GNEW/the build, on origin" "  the worktree is at origin's tip, its files too"
check "$(lfield tip)" "$GNEW" "  and the run's state names it"
lended
has "$T/at-start.$(lfield session).bundle" "fast-forwarded this worktree from ${GOLD:0:7} to ${GNEW:0:7}" "  its bundle says what it took in: /finish's own step finds nothing to take"
has "$T/at-start.$(lfield session).bundle" "the build, on origin" "    naming the commits"
STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "3" "  that tip's stop then holds it, as any tip's"
has "$T/out" "no retry on the same tip" "    the same-tip refusal, on the tip it landed"

GOLD=$(lhead); GNEW=$(origin_on "more of the build, on origin")
STUB_REPLY="$T/launch.txt" laf > "$T/out" 2>&1; check "$?" "0" "no --on here, no queue home: behind and clean, started here"
has "$T/out" "$LB fast-forwarded from ${GOLD:0:7} to ${GNEW:0:7}" "  fast-forwarded first"
lended
lnext "past that launch: a launched tip keeps its refusal, below"; lsync

GOLD=$(lhead); GNEW=$(origin_on "a third, on origin"); git -C "$LW" fetch -q origin
STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "0" "origin's commit already fetched here: the same fast-forward"
check "$(lhead)" "$GNEW" "  at origin's tip"
lended

GOLD=$(lhead); GNEW=$(origin_on "a typed turn")
AUTOFINISH_SEND_BUDGET=110 STUB_REPLY="$T/stop.txt" laf --on here --by typed > "$T/out" 2>&1; check "$?" "0" "a typed start, behind and clean: a person's, so it lands that tip"
check "$(lhead)/$(lfield tip)" "$GNEW/$GNEW" "  moved, and the state names it"
lended

GOLD=$(lhead); GNEW=$(origin_on "the sweep's turn"); N=$(calls)
STUB_REPLY="$T/stop.txt" laf --on here --rule A --by sweep > "$T/out" 2>&1; check "$?" "6" "the sweep, behind and clean: refused, nothing ran"
has "$T/out" "this start was judged on ${GOLD:0:7}, not ${GNEW:0:7}: the next start judges that tip" "  its gates judged the old tip"
check "$(lhead)" "$GNEW" "  the tree moved, so the next pass judges that tip"
check "$(calls)" "$N" "  no session began"
STUB_REPLY="$T/stop.txt" laf --on here --rule A --by sweep > "$T/out" 2>&1; check "$?" "0" "  the next pass starts it"
hasnt "$T/out" "fast-forwarded" "    with nothing left to move"
has "$T/at-start.$(lfield session).bundle" "fast-forwarded this worktree from ${GOLD:0:7} to ${GNEW:0:7}" "    its bundle names the move the pass before made (landing review)"
has "$T/at-start.$(lfield session).bundle" "git diff ${GOLD:0:7} ${GNEW:0:7} -- <memo>" "    and the diff that shows an answer, never keel pull"
lended
for by in yolo brief; do
  GOLD=$(lhead); GNEW=$(origin_on "the $by turn"); N=$(calls)
  STUB_REPLY="$T/stop.txt" laf --on here --by "$by" > "$T/out" 2>&1; check "$?" "6" "--by $by, behind and clean: stopped too, no verdict judged that tip"
  has "$T/out" "this start was judged on ${GOLD:0:7}" "  saying so"
  check "$(lhead)/$(calls)" "$GNEW/$N" "  the tree moved, no session"
done
GOLD=$(lhead); GNEW=$(origin_on "an unattended person's word"); N=$(calls)
CLAUDE_UNATTENDED=dispatch STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "--by override from an unattended run: a label, no person: stopped too"
check "$(lhead)/$(calls)" "$GNEW/$N" "  the tree moved, no session"

GOLD=$(lhead); GNEW=$(origin_on "a skipper's word"); N=$(calls)
SKIPPER_SCOPE=dock STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "--by override from a skipper: no person either (wharf --watch's launch names no --by)"
check "$(lhead)/$(calls)" "$GNEW/$N" "  the tree moved, no session"
GOLD=$(lhead); GNEW=$(origin_on "a chain's turn"); N=$(calls)
printf '#!/bin/bash\necho "ending the warm run of it"\n' > "$T/warm-noted"; chmod +x "$T/warm-noted"
AUTOFINISH_END_WARM="$T/warm-noted" STUB_REPLY="$T/stop.txt" laf --on here --by chain > "$T/out" 2>&1; check "$?" "3" "--by chain, no stop of its kind on this tip: refused as on main"
hasnt "$T/out" "ending the warm run" "  no warm run ended for it"
check "$(lhead)/$(calls)" "$GOLD/$N" "  and nothing moved"
catch_up

GOLD=$(lhead); GNEW=$(origin_on "ahead of a dirty tree"); echo scratch > "$LW/untracked.txt"; N=$(calls); before=$(cksum < "$LSTATE")
STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "here, behind and dirty: refused"
has "$T/out" "origin's $LB is at ${GNEW:0:7}, ahead of this worktree's tip ${GOLD:0:7}, and 1 uncommitted file(s) keep it from fast-forwarding" "  saying why"
check "$(lhead)/$(calls)" "$GOLD/$N" "  the tree unmoved, no session"
check "$(cksum < "$LSTATE")" "$before" "  the state untouched"
has "$AFLOG" "refused tip=${GOLD:0:7} rule=C by=override — origin's $LB is at ${GNEW:0:7}, ahead" "  logged as a refusal"
# a warm run ended first may be what made the dirt: its end is judged before the worktree is
printf '#!/bin/bash\necho "ending the warm run of it"\nrm -f "%s"\n' "$LW/untracked.txt" > "$T/warm-cleans"; chmod +x "$T/warm-cleans"
AUTOFINISH_END_WARM="$T/warm-cleans" STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "0" "behind, the dirt a warm run's: ended first, then fast-forwarded"
check "$(lhead)" "$GNEW" "  the tree moved"
lended

# a busy run sees no fast-forward: end-warm's check is the one that reads a run on any login
GOLD=$(lhead); GNEW=$(origin_on "beside a busy run"); N=$(calls)
printf '#!/bin/bash\necho "a run of it is busy (session s): not ending it, not launching"\nexit 3\n' > "$T/warm-busy"; chmod +x "$T/warm-busy"
AUTOFINISH_END_WARM="$T/warm-busy" STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "behind, a dispatch run busy on it: refused"
has "$T/out" "origin's $LB is at ${GNEW:0:7}, ahead of this worktree's tip ${GOLD:0:7}, not fast-forwarded yet: its dispatch run could not be ended first" "  naming origin's ahead tip, then the busy run (finish-stale-tip (b))"
check "$(lhead)/$(calls)" "$GOLD/$N" "  its tree not moved under it"
catch_up

GNEW=$(origin_on "apart, on origin"); echo here > "$LW/apart.txt"; git -C "$LW" add apart.txt; git -C "$LW" commit -qm "apart, here"; GOLD=$(lhead); N=$(calls)
STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "here, diverged: refused"
has "$T/out" "origin's $LB is at ${GNEW:0:7}, apart from this worktree's tip ${GOLD:0:7}: neither holds the other" "  saying so"
has "$T/out" "origin never held commit(s) ${GOLD:0:7}: made here after its last push or fetch" "  naming what origin never held"
check "$(lhead)/$(calls)" "$GOLD/$N" "  the tree unmoved, no session"
# a peer's /finish curated the branch and force-pushed it (finish-stale-tip (a)): origin's tip holds every change here
# this copy also holds a seed brief, which the peer's /finish drops (its step 5): the curated tip lacks it
mkdir -p "$LW/docs/handoff"; echo "# seed" > "$LW/docs/handoff/2026-11-09-land.md"; git -C "$LW" add docs; git -C "$LW" commit -qm "Seed: land"
GOLD=$(lhead)
git -C "$L" send-pack "$T/land.git" "+$GOLD:refs/heads/$LB" > /dev/null 2>&1; git -C "$LW" fetch -q origin   # pushed and seen, then curated
GIT_INDEX_FILE="$T/cur.idx" git -C "$T/land.git" read-tree "$GOLD^{tree}"; GIT_INDEX_FILE="$T/cur.idx" git -C "$T/land.git" update-index --force-remove docs/handoff/2026-11-09-land.md
GCUR=$(git -C "$T/land.git" -c user.name=t -c user.email=t@t commit-tree "$(GIT_INDEX_FILE="$T/cur.idx" git -C "$T/land.git" write-tree)" -p "$GNEW" -m "curated by a peer"); rm -f "$T/cur.idx"
git -C "$T/land.git" update-ref "refs/heads/$LB" "$GCUR"
# a warm run that will not end keeps the reset's verdict in its words: cold_prompt then names the reset, never --here
AUTOFINISH_END_WARM="$T/warm-busy" STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "here, a stale copy beside a busy dispatch run: refused"
has "$T/out" "apart from this worktree's tip ${GOLD:0:7} but holding every change of it, not reset yet: its dispatch run could not be ended first" "  naming the reset, then the run"
check "$(lhead)/$(calls)" "$GOLD/$N" "  its tree not moved under it"
STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "0" "here, a stale copy origin's curated tip holds: reset, and started"
has "$T/out" "$LB reset from ${GOLD:0:7} to ${GCUR:0:7}, origin's tip, a peer's curated rewrite of what it held (origin's branch held ${GOLD:0:7})" "  saying so in one line"
check "$(lhead)/$(lfield tip)" "$GCUR/$GCUR" "  the worktree at origin's tip, and the run's state names it"
check "$(git -C "$L" rev-parse "refs/heads/$LB-local-pre-reset")" "$GOLD" "  the old tip on the local backup branch, its seed brief with it"
# the session starts detached: count its call once its end is recorded, never before (a loaded runner, 2026-12-13)
lended
check "$(calls)" "$((N + 1))" "  a session began"
has "$T/at-start.$(lfield session).bundle" "reset this worktree from ${GOLD:0:7} (kept on the local branch $LB-local-pre-reset" "  its bundle names the reset and the backup"

lnext "gate: equal"; lsync; GOLD=$(lhead)
laf --on here --dry > "$T/out" 2>&1
has "$T/out" "tip ${GOLD:0:7}" "equal: the dry run names the tip"
hasnt "$T/out" "origin's" "  and the gate says nothing"
lnext "gate: ahead"; GOLD=$(lhead)
laf --on here --dry > "$T/out" 2>&1
has "$T/out" "tip ${GOLD:0:7}" "ahead of origin: unchanged too"
hasnt "$T/out" "origin's" "  no word from the gate"
lsync

GOLD=$(lhead); GNEW=$(origin_on "a dry look"); before=$(cksum < "$LSTATE")
echo scratch > "$LW/dry-dirty.txt"
laf --on here --dry > "$T/out" 2>&1; check "$?" "6" "--dry, origin's commit not here, dirty worktree: refused (finish-stale-tip (d))"
has "$T/out" "1 uncommitted file(s) keep it from moving" "  naming the dirty tree"
rm -f "$LW/dry-dirty.txt"
AUTOFINISH_END_WARM="$T/warm-busy" laf --on here --dry > "$T/out" 2>&1; check "$?" "6" "--dry, origin's commit not here, warm run busy: refused"
has "$T/out" "not moved yet: its dispatch run could not be ended first" "  naming the busy run"
laf --on here --dry > "$T/out" 2>&1; check "$?" "0" "--dry, origin's commit not here: exit 0"
has "$T/out" "origin's $LB is at ${GNEW:0:7}, not here: a start fetches it and judges it" "  says what a start does, and fetches nothing"
check "$(git -C "$LW" rev-parse --verify --quiet "$GNEW^{commit}" >/dev/null && echo fetched || echo absent)/$(lhead)" "absent/$GOLD" "  nothing written"
git -C "$LW" fetch -q origin
laf --on here --dry > "$T/out" 2>&1
has "$T/out" "would fast-forward $LB from ${GOLD:0:7} to ${GNEW:0:7}, origin's tip, and land that" "--dry, the commit here: says it would move"
has "$T/out" "tip ${GNEW:0:7}" "  and judges the tip that lands"
check "$(lhead)" "$GOLD" "  the tree unmoved"
laf --on here --dry --rule A --by sweep > "$T/out" 2>&1; check "$?" "6" "--dry --by sweep, origin's commit not here: stops, as a start would"
has "$T/out" "this start was judged on ${GOLD:0:7}" "  saying so"
git -C "$LW" fetch -q origin

# a run launched on this tip, whose own push moved origin on: main's same-tip refusal stands, and the tree stays
python3 - "$LSTATE" "$GOLD" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d.update(tip=sys.argv[2], ended="2026-10-05T00:00:00+00:00", outcome="launched", gate=None, pr=7, host="buildbox"); json.dump(d, open(sys.argv[1], "w"))
PY
laf --on here --merge > "$T/out" 2>&1; check "$?" "3" "a run launched on this tip, origin past it by that run's push: refused"
has "$T/out" "no retry on the same tip" "  the same-tip refusal"
check "$(lhead)" "$GOLD" "  the tree unmoved"

# a tree in use is never moved: the run going, then a live session's lock
python3 - "$LSTATE" "$GOLD" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d.update(tip=sys.argv[2], ended=None, outcome=None, gate=None, session="77777777-0000-4000-8000-000000000000")
d.pop("host", None); json.dump(d, open(sys.argv[1], "w"))
PY
laf --on here > "$T/out" 2>&1; check "$?" "3" "a run on the tip not ended: refused"
has "$T/out" "has not ended" "  for that"
check "$(lhead)" "$GOLD" "  its tree not moved under it"
python3 - "$LSTATE" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d.update(ended="2026-10-05T00:00:00+00:00", outcome="stopped", gate="G4"); json.dump(d, open(sys.argv[1], "w"))
PY
mkdir -p "$HOME"/.claude/sessions; printf '{"pid": %s, "sessionId": "88888888-0000-4000-8000-000000000000", "cwd": "%s", "status": "busy"}' "$$" "$LW" > "$HOME"/.claude/sessions/gate.json
printf '{"session": "88888888-0000-4000-8000-000000000000", "branch": "%s", "seen": %s}' "$LB" "$(date +%s)" > "$LLOCK"
laf --on here > "$T/out" 2>&1; check "$?" "3" "a live session's lock: refused"
has "$T/out" "the worktree's lock is held by session 88888888" "  for that"
check "$(lhead)" "$GOLD" "  its tree not moved under it"
rm -f "$LLOCK" "$HOME"/.claude/sessions/gate.json

git -C "$LW" merge -q --ff-only "$GNEW"; catch_up; GOLD=$(lhead); N=$(calls)
printf '#!/bin/bash\necho "ending the warm run of it"\ngit -C "%s" update-ref "refs/heads/%s" "$(git -C "%s" -c user.name=t -c user.email=t@t commit-tree "%s^{tree}" -p "%s" -m "pushed as it ended")"\n' \
  "$T/land.git" "$LB" "$T/land.git" "$GOLD" "$GOLD" > "$T/warm-moves-here"; chmod +x "$T/warm-moves-here"
AUTOFINISH_END_WARM="$T/warm-moves-here" STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "here, a warm run's end moves origin: read again, refused"
has "$T/out" "moved on to" "  saying so"
check "$(calls)" "$N" "  no session"
catch_up; GOLD=$(lhead); N=$(calls)
# a warm run's end on the gate's own road: its last commit is the tip judged, and origin is read past any failure
GOLD=$(lhead); GNEW=$(origin_on "a warm run commits too"); N=$(calls)
# a checkpoint holding a line origin lacks: an empty one holds no change, and origin's tip would hold it (finish-stale-tip (a))
printf '#!/bin/bash\necho "ending the warm run of it"\necho checkpoint > "%s/warm.txt"\ngit -C "%s" add warm.txt\ngit -C "%s" commit -q -m "its last checkpoint"\n' "$LW" "$LW" "$LW" > "$T/warm-commits"; chmod +x "$T/warm-commits"
AUTOFINISH_END_WARM="$T/warm-commits" STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "behind, its warm run's last commit sets the tip apart: refused"
has "$T/out" "apart from this worktree's tip $(git -C "$LW" rev-parse --short=7 HEAD)" "  judged on the tip that commit made"
check "$(calls)" "$N" "  no session"
git -C "$LW" reset -q --hard "$GOLD"; catch_up
GOLD=$(lhead); GNEW=$(origin_on "a warm run takes it in"); N=$(calls)
printf '#!/bin/bash\necho "ending the warm run of it"\ngit -C "%s" fetch -q origin\ngit -C "%s" merge -q --ff-only "%s"\n' "$LW" "$LW" "$GNEW" > "$T/warm-takes"; chmod +x "$T/warm-takes"
AUTOFINISH_END_WARM="$T/warm-takes" STUB_REPLY="$T/stop.txt" laf --on here --rule A --by sweep > "$T/out" 2>&1; check "$?" "6" "the sweep, its warm run took origin in: the tip is not the one it judged"
has "$T/out" "this start was judged on ${GOLD:0:7}, not ${GNEW:0:7}" "  saying so"
check "$(calls)" "$N" "  no session"
git -C "$LW" reset -q --hard "$GOLD"
GOLD=$(lhead); GNEW=$(origin_on "origin goes away"); N=$(calls)
printf '#!/bin/bash\necho "ending the warm run of it"\ngit -C "%s" remote set-url origin "%s"\n' "$L" "$T/gone.git" > "$T/warm-cuts"; chmod +x "$T/warm-cuts"
AUTOFINISH_END_WARM="$T/warm-cuts" STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "proved behind, origin unreadable as the warm run ended: refused, no second pass"
has "$T/out" "could not be read to confirm tip ${GOLD:0:7}" "  saying so"
check "$(lhead)/$(calls)" "$GOLD/$N" "  the tree unmoved, no session"
git -C "$L" remote set-url origin https://github.com/test/land.git; catch_up
GOLD=$(lhead); N=$(calls)
AUTOFINISH_END_WARM="$T/warm-cuts" STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "equal, but a warm run ended here and origin went: refused, start_here reads strictly"
has "$T/out" "could not be read to confirm tip ${GOLD:0:7}" "  saying so"
check "$(calls)" "$N" "  no session"
git -C "$L" remote set-url origin https://github.com/test/land.git

# the one pass, and what is no pass: origin that cannot be read, a commit that cannot be fetched
lnext "gate: offline"; lsync
git -C "$L" remote set-url origin "$T/gone.git"
STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "0" "origin unreadable: started, as it always was"
has "$T/out" "was not compared with origin's" "  saying so"
lended
git -C "$L" remote set-url origin https://github.com/test/land.git
GOLD=$(lhead); GNEW=$(origin_on "not fetchable"); mkdir -p "$T/nofetch"; N=$(calls)
printf '#!/bin/bash\nfor a; do [ "$a" = fetch ] && { echo "fatal: fetch stand-in" >&2; exit 1; }; done\nexec %s "$@"\n' "$(command -v git)" > "$T/nofetch/git"; chmod +x "$T/nofetch/git"
PATH="$T/nofetch:$PATH" STUB_REPLY="$T/stop.txt" laf --on here > "$T/out" 2>&1; check "$?" "6" "origin's commit not here, its fetch failing: refused, the tip surely lacks it"
has "$T/out" "origin's $LB is at ${GNEW:0:7}, which this worktree lacks, and fetching it failed: fatal: fetch stand-in" "  saying so"
check "$(lhead)/$(calls)" "$GOLD/$N" "  the tree unmoved, no session"
catch_up

rm -rf "$(cfg_own wharf-runs)"

echo "force-any: autofinish-run --priority, judged here, carried to dispatch --start (a queued finish's raise: test_finish_queue.sh)"
RS="${LOGS%/Logs/claude-weekly}/Caches/run-seed"   # under the suite's HOME, as LOGS is
FM="$RS/force"; mkdir -p "$FM"; rm -f "$FM/caller"
next_tip "force-any"
af --dry > "$T/out" 2>&1; check "$?" "0" "baseline: a dry run starts"
CLAUDE_UNATTENDED=dispatch af --dry --priority force > "$T/out" 2>&1; check "$?" "2" "--priority force from an unattended caller: refused"
has "$T/out" "an unattended caller never raises to it (CLAUDE_UNATTENDED)" "  saying why"
af --dry --priority force > "$T/out" 2>&1; check "$?" "2" "--priority force from a session without its force mark: refused"
has "$T/out" "use the force" "  with force-ok's words"
SKIPPER_SCOPE=x af --dry --priority high > "$T/out" 2>&1; check "$?" "2" "--priority high from a skipper with no high record of its own: refused"
: > "$FM/caller"
af --dry --priority force > "$T/out" 2>&1; check "$?" "0" "with the session's mark: the dry run starts"
has "$T/out" "--session-id" "  (the start command shown)"
check "$(grep -c -- "--priority force" "$T/out")" "1" "  --priority force on the dispatch --start line it would run"
check "$([ -f "$FM/caller" ] && echo kept || echo spent)" "kept" "  a dry run spends nothing"
af --dry --priority high > "$T/out" 2>&1; check "$?" "0" "--priority high from a session: no mark asked"
check "$(AUTOFINISH_SEND_BUDGET=30 REGATTA_UNATTENDED=x CLAUDE_UNATTENDED=x python3 -c 'import sys, types
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr", sys.argv[1]).load_module()
e = m.start_env(types.SimpleNamespace(runlog="/dev/null"))
print(" ".join(n for n in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_SEND_BUDGET") if n in e) or "none")' "$B/autofinish-run" 2>&1 | tail -1)" "none" \
  "start_env drops the unattended marker under both names and cold_prompt's send budget (the detached --start judges no caller)"
check "$(env -u CLAUDE_UNATTENDED -u AUTOFINISH_CALLER_UNATTENDED REGATTA_UNATTENDED=x python3 -c 'import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr", sys.argv[1]).load_module()
print(m.unattended_caller(), "REGATTA_UNATTENDED" in m.SHIP_NOT_TICK)' "$B/autofinish-run" 2>&1 | tail -1)" "True True" \
  "the marker under its new name alone: an unattended caller, and no ship tick (force-any's fix round)"

echo "dispatch --start's own guards"
"$B/dispatch" --start p "$W" n --undeny 'Bash(nope)' --dry-run > "$T/out" 2>&1; check "$?" "2" "--undeny of an entry not on the list is refused"
"$B/dispatch" $BR --allow x > /dev/null 2>&1; check "$?" "2" "--allow without --start is refused"
"$B/dispatch" --start p "$W" n --at "2030-01-01 00:00" > /dev/null 2>&1; check "$?" "2" "--start with --at is refused"
# --launch: the old name, an alias for a week (S1 of docs/wharf-rename-2026-10-16.md; S8 drops it)
"$B/dispatch" --start p "$W" n --session-id 00000000-0000-4000-8000-000000000001 --dry-run > "$T/out-start" 2>&1; check "$?" "0" "--start --dry-run"
"$B/dispatch" --launch p "$W" n --session-id 00000000-0000-4000-8000-000000000001 --dry-run > "$T/out" 2>&1; check "$?" "0" "the alias --launch still starts"
check "$(diff "$T/out-start" "$T/out" > /dev/null && echo same || echo differs)" "same" "  …the very run --start would"
# --gh-reads (pr-desk S13, lighthouse's issue rounds): the run any --start is, bar one export the gate and the hook read
"$B/dispatch" --start p "$W" n --session-id 00000000-0000-4000-8000-000000000001 --gh-reads --dry-run > "$T/out" 2>&1; check "$?" "0" "--start --gh-reads: a dry run"
check "$(diff "$T/out-start" "$T/out" | sed -n 's/^[<>] //p')" "export CLAUDE_HOOK_NO_PUSH=1 REGATTA_GH_READS=1" "  …one line apart from a plain start: the same instructions, rules, skills, memory and tools"
check "$(grep -cE -e '--(setting-sources|tools|bare|strict-mcp-config|system-prompt|disable-slash-commands)' "$T/out")" "0" "  …and nothing that keeps a file or a tool out of the session"
DISPATCH_MAX_RUNS=0 DISPATCH_LOG="$T/full.log" "$B/dispatch" --start p "$W" n --session-id 00000000-0000-4000-8000-000000000002 --gh-reads > "$T/out" 2>&1; check "$?" "1" "--start --gh-reads on a host with no room is refused"
check "$(grep -cE '^FAILED: [0-9]+ other runs are busy .*; not starting another' "$T/full.log") $(grep -c '^FAILED' "$T/out")" "1 0" "  …in DISPATCH_LOG's file, not on its stdout: where lighthouse's issue round looks"
"$B/dispatch" $BR --gh-reads > /dev/null 2>&1; check "$?" "2" "--gh-reads without --start is refused"
"$B/dispatch" --start p "$W" n --gh-reads --headless --dry-run > /dev/null 2>&1; check "$?" "2" "--gh-reads with --headless is refused"
"$B/dispatch" --launch p "$W" n --at "2030-01-01 00:00" > "$T/out" 2>&1; check "$?" "2" "  …with --start's guards"
has "$T/out" "dispatch: --start takes no BRANCH" "  …saying --start, the word now"
"$B/dispatch" --start p "$W" n --priority low --dry-run > "$T/out" 2>&1; check "$?" "2" "--start --priority low: refused (a landing takes normal, high or force)"
"$B/dispatch" --start p "$W" n --session-id 00000000-0000-4000-8000-000000000001 --priority high --dry-run > "$T/out" 2>&1; check "$?" "0" "--start --priority high: a dry run (force-any)"
CLAUDE_UNATTENDED=dispatch "$B/dispatch" --start p "$W" n --priority force --dry-run > "$T/out" 2>&1; check "$?" "2" "--start --priority force, unattended: refused"
CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=s-nomark "$B/dispatch" --start p "$W" n --priority force --dry-run > "$T/out" 2>&1; check "$?" "2" "--start --priority force from a session without its mark: refused"
has "$T/out" "use the force" "  with force-ok's words"

echo "the review stop's dispatch line preserves every shell argument"
cat > "$T/fix-command.py" <<'PY'
import shlex, sys
from importlib.machinery import SourceFileLoader
from types import SimpleNamespace
m = SourceFileLoader("afr", sys.argv[1]).load_module()
m.HERE = "/tmp/tool's directory"
t = SimpleNamespace(primary="/tmp/shop's project", branch="claude/test/fix;$value")
command = m.fix_round_line(t, {"priority": "force"}).split("dispatch): `", 1)[1].split("`.", 1)[0]
print(shlex.split(command) == [m.HERE + "/dispatch", t.branch, "--repo", t.primary, "--priority", "force"])
PY
check "$(python3 "$T/fix-command.py" "$B/autofinish-run")" "True" \
  "the PR comment quotes the tool and repo paths with spaces and apostrophes, and a branch with shell syntax"

echo "vendor landing review round: round_cmd and fix_round_line carry --harness without --on here or the host pin"
git init -q -b main "$T/lr-cmd"
printf 'x = 1\n' > "$T/lr-cmd/x.py"; git -C "$T/lr-cmd" add x.py && git -C "$T/lr-cmd" commit -q -m init
for spec in "codex:codex" "antigravity:agy" "plain:"; do
  cli="${spec%%:*}"; br="claude/laptop/2026-12-18-lr-$cli"
  git -C "$T/lr-cmd" checkout -q -b "$br" main
  mkdir -p "$T/lr-cmd/docs/handoff"
  if [ "$cli" = plain ]; then
    printf '# lr-%s\n\n## Fix round 2026-12-18\n\nFix findings.\n' "$cli" > "$T/lr-cmd/docs/handoff/2026-12-18-lr-$cli.md"
  else
    printf '# lr-%s\n\n## Fix round 2026-12-18\n\nReview: landing %s 1234567890ab\n\nReview whole diff.\n' "$cli" "$cli" > "$T/lr-cmd/docs/handoff/2026-12-18-lr-$cli.md"
  fi
  git -C "$T/lr-cmd" add docs && git -C "$T/lr-cmd" commit -q -m "brief $cli"
done
git -C "$T/lr-cmd" checkout -q main
cat > "$T/lr-cmd.py" <<'PYLR'
import importlib.machinery, importlib.util, sys
from types import SimpleNamespace
_loader = importlib.machinery.SourceFileLoader("afr_lr", sys.argv[1])
_spec = importlib.util.spec_from_file_location("afr_lr", sys.argv[1], loader=_loader)
m = importlib.util.module_from_spec(_spec); _loader.exec_module(m)
repo = sys.argv[2]
for cli, want in (("codex", "codex"), ("antigravity", "agy"), ("plain", None)):
    t = SimpleNamespace(primary=repo, path=repo, branch="claude/laptop/2026-12-18-lr-" + cli)
    argv, env = m.round_cmd(t, {})
    assert env["DISPATCH_RANK_SAID"] == "0", "the round's high is the lander's, never a rank a person typed (ship-priority R6)"
    line = m.fix_round_line(t, {"priority": "high"})
    if want:
        assert "--harness" in argv and argv[argv.index("--harness") + 1] == want, (cli, argv)
        assert "--on" not in argv and "here" not in argv, (cli, argv)
        assert "DISPATCH_HOST_PIN" not in env and "DISPATCH_HOST_PIN_WHY" not in env, (cli, env)
        assert ("--priority high --harness " + want + "`") in line, (cli, line)
    else:
        assert "--harness" not in argv, (cli, argv)
        assert "--on" in argv and "here" in argv, (cli, argv)
        assert env.get("DISPATCH_HOST_PIN") == "1" and "DISPATCH_HOST_PIN_WHY" in env, (cli, env)
        assert "--harness" not in line, (cli, line)
print("ok")
PYLR
check "$(python3 "$T/lr-cmd.py" "$B/autofinish-run" "$T/lr-cmd")" "ok" \
  "  round_cmd and fix_round_line add --harness (codex/agy) and drop --on here and the host pin; ordinary fix rounds keep them"

cat > "$T/lr-vbuild.py" <<'PYVB'
import importlib.machinery, importlib.util, json, os, sys
from pathlib import Path
from types import SimpleNamespace
_loader = importlib.machinery.SourceFileLoader("afr_vb", sys.argv[1])
_spec = importlib.util.spec_from_file_location("afr_vb", sys.argv[1], loader=_loader)
m = importlib.util.module_from_spec(_spec); _loader.exec_module(m)
repo = sys.argv[2]
branch = "claude/laptop/2026-12-18-lr-codex"
t = SimpleNamespace(primary=repo, path=repo, branch=branch)
br = m.load_bin("build-review")
vpath = Path(br.log_path()).parent / "vendor-builds.jsonl"
assert str(vpath.resolve()).startswith(str(Path(sys.argv[3]).resolve()) + "/"), vpath   # never a real log folder
vpath.parent.mkdir(parents=True, exist_ok=True)
old_rec = {"branch": branch, "repo": "/builder/projects/" + os.path.basename(repo), "mode": "vendor",
           "brief": "docs/handoff/2026-12-18-lr-codex.md", "started": 1000,
           "manager": "sk-old", "manager_host": "host-a"}
new_rec = {"branch": branch, "repo": "/linux-row/work/" + os.path.basename(repo), "mode": "vendor",
           "brief": "docs/handoff/2026-12-18-lr-codex.md", "started": 2000,
           "manager": "sk-new", "manager_host": "host-b", "plan": "docs/ship.md"}
other_rec = {"branch": branch, "repo": "/builder/projects/other-repo", "mode": "vendor",
             "brief": "docs/handoff/2026-12-18-lr-codex.md", "started": 9000, "manager": "sk-wrong"}
held_rec = dict(new_rec, started=9500, manager="sk-held", outcome="held", why="held: x")   # vendorhandover's held_row
vpath.write_text("\n".join(json.dumps(r) for r in (old_rec, new_rec, other_rec, held_rec)) + "\n")
rec = m.round_record(t)
assert rec is not None and rec["manager"] == "sk-new" and rec["started"] == 2000, rec
# the imported row's skipper rides on the lander's round (round_cmd carries it as helm's tick re-dispatch does)
cmd = m.round_cmd(t, rec)
assert isinstance(cmd, tuple) and cmd[1] is not None, cmd
assert "sk-new" in cmd[1].values() and "host-b" in cmd[1].values() and "docs/ship.md" in cmd[1].values(), cmd[1]
# RUNS/*.json newer than vendor-builds.jsonl wins; older loses
os.makedirs(m.RUNS, exist_ok=True)
local_older = os.path.join(m.RUNS, "lr-codex-old.json")
with open(local_older, "w") as f:
    json.dump({"branch": branch, "repo": repo, "brief": "docs/handoff/2026-12-18-lr-codex.md",
               "started": 1500, "manager": "sk-local-old"}, f)
rec2 = m.round_record(t)
assert rec2["manager"] == "sk-new", rec2
with open(local_older, "w") as f:
    json.dump({"branch": branch, "repo": repo, "brief": "docs/handoff/2026-12-18-lr-codex.md",
               "started": 3000, "manager": "sk-local-new"}, f)
rec3 = m.round_record(t)
assert rec3["manager"] == "sk-local-new", rec3
os.unlink(local_older)
vpath.unlink()
print("ok")
PYVB
check "$(BUILD_REVIEW_LOG="$T/log-lrvb/build-review.jsonl" python3 "$T/lr-vbuild.py" "$B/autofinish-run" "$T/lr-cmd" "$T")" "ok" \
  "  round_record scans vendor-builds.jsonl by branch and repo basename and picks newest started across both sources"

echo "the yard (framework-overhead S8, D3-C): --by yard lands a covered tip with no session, else today's /finish road"
mkdir -p "$(cfg_own wharf-runs)"; printf 'yardhost:yard\nfinishhost:finish\n' > "$(cfg_own wharf-runs/landing-road)"
check "$(AUTOFINISH_HOST=yardhost "$B/autofinish-run" landing-road 2>/dev/null)" "yard" "landing-road: a host whose line says yard reads yard"
check "$(AUTOFINISH_HOST=finishhost "$B/autofinish-run" landing-road 2>/dev/null)" "finish" "  one whose line says finish reads finish"
check "$(AUTOFINISH_HOST=otherhost "$B/autofinish-run" landing-road 2>/dev/null)" "finish" "  one with no line reads finish, the default"
printf 'bandhost:lt100=yard,ge1000=finish\nbadhost:lt100=yard,ge1000=maybe\n' >> "$(cfg_own wharf-runs/landing-road)"
check "$(AUTOFINISH_HOST=bandhost "$B/autofinish-run" landing-road 2>/dev/null)" "docs=yard,lt100=yard,lt300=finish,lt1000=finish,ge1000=finish" \
  "  banded (overhead-roi S8): the value as read, each band's word, a band left out reading the next larger band's"
check "$(AUTOFINISH_HOST=bandhost "$B/autofinish-run" landing-road --band any 2>/dev/null)" "yard" "  --band any, dispatch's read: yard where any band reads yard"
check "$(AUTOFINISH_HOST=bandhost "$B/autofinish-run" landing-road --band lt100 2>/dev/null) $(AUTOFINISH_HOST=bandhost "$B/autofinish-run" landing-road --band lt300 2>/dev/null)" "yard finish" \
  "  --band B: that band's road"
check "$(AUTOFINISH_HOST=badhost "$B/autofinish-run" landing-road --band any 2>/dev/null)" "finish" "  a band whose word is neither road: every band finish"
check "$(AUTOFINISH_HOST=yardhost "$B/autofinish-run" landing-road --band ge1000 2>/dev/null)" "yard" "  one word serves every band"
printf 'docsyard:docs=yard,ge1000=finish\n' >> "$(cfg_own wharf-runs/landing-road)"
check "$(AUTOFINISH_HOST=docsyard "$B/autofinish-run" landing-road --band any 2>/dev/null) $(AUTOFINISH_HOST=docsyard "$B/autofinish-run" landing-road --band docs 2>/dev/null)" "finish yard" \
  "  finding 14: docs=yard alone leaves --band any at finish (docs never land on the yard), while --band docs reads yard"
printf 'yardhost:yard\nfinishhost:finish\n' > "$(cfg_own wharf-runs/landing-road)"
"$B/autofinish-run" "$W" --by yard --merge > "$T/out" 2>&1; check "$?" "2" "--by yard --merge: refused, the yard is no person's yes"
has "$T/out" "--merge needs a person's yes" "  in --merge's words"
cat > "$T/yard-words.py" <<'PYYW'
import sys
from importlib.machinery import SourceFileLoader
m = SourceFileLoader("afr_yw", sys.argv[1]).load_module()
print(m.YARD in m.BY_WORDS, m.YARD in m.PERSON_BY, m.YARD in m.MERGE_BY, m.ROAD_BANDS is m.limit_values.BANDS)
PYYW
check "$(python3 "$T/yard-words.py" "$B/autofinish-run")" "False False False True" \
  "  never in BY_WORDS (the queue never sees it), PERSON_BY or MERGE_BY; ROAD_BANDS is imported from limit_values.BANDS (finding 17)"
cat > "$T/yard-br" <<'PYBR'
#!/usr/bin/env python3
"""build-review's stand-in for the yard: covers --road yard from YARD_COV, code_patch from code.py's text (YARD_PROSE:
none), the preparation readers from YARD_UNPREPARED."""
import json, os, subprocess, sys
def code_patch(wt, base, tip):
    if os.environ.get("YARD_PROSE"):
        return ""
    r = subprocess.run(["git", "-C", wt, "show", "%s:code.py" % tip], capture_output=True, text=True)
    return None if r.returncode else "h-" + r.stdout.strip()
import re
PROSE_RE = re.compile(r"(^docs/|^TODO\.md$|(^|/)CHANGELOG\.md$)")
def prepared_evidence(top):
    """The receipt's curated tip: YARD_PREP_REV (default HEAD) as the worktree reads it."""
    if os.environ.get("YARD_UNPREPARED"):
        return None
    rev = os.environ.get("YARD_PREP_REV", "HEAD")
    tip = subprocess.run(["git", "-C", top, "rev-parse", rev], capture_output=True, text=True).stdout.strip()
    return {"tip": tip, "brief_path": "docs/handoff/2026-11-21-yard.md", "intent": "the intent",
            "phase": os.environ.get("YARD_PREP_PHASE", "published")}
def stale_preparation(top):
    return None
if __name__ == "__main__":
    a = sys.argv[1:]
    with open(os.environ["YARD_LOG"], "a") as f:
        f.write("covers %s\n" % " ".join(a[2:]))
    tip = subprocess.run(["git", "-C", a[1], "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    cov = os.environ.get("YARD_COV", "covered")
    d = {"version": 1, "covered": cov == "covered", "why": "the stand-in says %s" % cov, "tip": tip,
         "code_hash": code_patch(a[1], "x", tip), "band": os.environ.get("YARD_BAND", "lt100") or None,
         "audit": {"share": 20, "draw": 50, "audited": False}}
    print(json.dumps(d))
    sys.exit(0 if d["covered"] else 1)
PYBR
cat > "$T/yard-pr" <<'PYPR'
#!/usr/bin/env python3
"""wharf's pr, stood in: ready names #7; restack does what YARD_RESTACK says; every call logged with the record it met."""
import json, os, subprocess, sys
gd = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()
try:
    st = json.load(open(os.path.join(gd, "claude", "autofinish.json")))
except (OSError, ValueError):
    st = {}
with open(os.environ["YARD_LOG"], "a") as f:
    f.write("pr %s by=%s own=%s\n" % (" ".join(sys.argv[1:]), st.get("by"),
                                      st.get("session") == os.environ.get("CLAUDE_CODE_SESSION_ID")))
verb, how = sys.argv[1], os.environ.get("YARD_RESTACK", "none")
# the argv the real pr takes from the yard: ready and hold alone, restack <N>; anything else its usage error, exit 2
if not ((verb in ("ready", "hold") and len(sys.argv) == 2) or (verb == "restack" and len(sys.argv) == 3
                                                                  and sys.argv[2].isdigit())):
    print("pr: usage")
    sys.exit(2)
if verb == "hold" and os.environ.get("YARD_HOLD") == "fail":
    print("pr: #7 could not be labelled hold (HTTP 502)")
    sys.exit(1)
if verb == "ready":
    if os.environ.get("YARD_READY") == "hang":   # killed at its clock, with the child it left (a git push's stand-in)
        subprocess.Popen(["sh", "-c", 'sleep 4; echo orphan > "$YARD_ORPHAN"'])
        import time
        time.sleep(60)
    if os.environ.get("YARD_READY") == "refuse":
        print("pr: NOT readied — the stand-in refuses")
        sys.exit(1)
    print("https://github.com/test/repo/pull/7")
elif verb == "restack" and how == "refuse":
    print("pr restack #7: refused — a conflict outside the list files")
    sys.exit(1)
elif verb == "restack" and how == "held":   # restack_one's words for a PR the owner labelled hold
    print("#7 claude/x: labelled `hold`, it waits for the owner's tap: left alone")
    sys.exit(1)
elif verb == "restack" and how in ("list", "code"):
    o, br, c = os.environ["YARD_ORIGIN"], os.environ["YARD_BRANCH"], os.environ["YARD_SCRATCH"]
    subprocess.run(["git", "clone", "-q", "-b", br, o, c], check=True)
    for k, v in (("user.email", "t@t"), ("user.name", "t")):
        subprocess.run(["git", "-C", c, "config", k, v], check=True)
    with open(os.path.join(c, "CHANGELOG.md" if how == "list" else "code.py"), "a") as f:
        f.write("restacked\n")
    # a rebase's new head: the tip rewritten, apart from it
    subprocess.run(["git", "-C", c, "commit", "-q", "-a", "--amend", "-m", "restacked"], check=True)
    subprocess.run(["git", "-C", c, "send-pack", "--force", o, "%s:refs/heads/%s" % (br, br)], check=True,
                   capture_output=True)
    print("pr restack #7: restacked")
elif verb == "restack":
    print("pr restack #7: nothing to do")
PYPR
cat > "$T/yard-hw" <<'PYHW'
#!/usr/bin/env python3
"""helloworld's check-message, stood in: --range A..B --repo R alone; YARD_MSG=refuse refuses as a finding does."""
import os, sys
a = sys.argv[1:]
if not (len(a) == 5 and a[0] == "check-message" and a[1] == "--range" and ".." in a[2] and a[3] == "--repo"):
    print("helloworld: usage")
    sys.exit(2)
with open(os.environ["YARD_LOG"], "a") as f:
    f.write("hw %s\n" % a[0])
if os.environ.get("YARD_MSG") == "refuse":
    print("REFUSED — 1 finding(s): a private word in a subject")
    sys.exit(1)
print("clean")
PYHW
chmod +x "$T/yard-br" "$T/yard-pr" "$T/yard-hw"
cat > "$T/yard.py" <<'PYYARD'
import json, os, subprocess, sys, time
from importlib.machinery import SourceFileLoader
from types import SimpleNamespace
B, T, ROAD = sys.argv[1], sys.argv[2], sys.argv[3]
Y = os.path.join(T, "yard")
os.makedirs(Y)
LOG = os.environ["YARD_LOG"] = os.path.join(Y, "calls")
os.environ["AUTOFINISH_BUILD_REVIEW"], os.environ["AUTOFINISH_PR"] = os.path.join(T, "yard-br"), os.path.join(T, "yard-pr")
os.environ["AUTOFINISH_HELLOWORLD"] = os.path.join(T, "yard-hw")
SW = os.environ["AUTOFINISH_STATE_DIR"] = os.path.join(Y, "afstate")
os.makedirs(SW)
def g(cwd, *a):
    return subprocess.run(["git", "-C", cwd, *a], capture_output=True, text=True, check=True).stdout.strip()
O, R = os.path.join(Y, "origin.git"), os.path.join(Y, "repo")
subprocess.run(["git", "init", "-q", "--bare", O], check=True)
subprocess.run(["git", "init", "-q", "-b", "main", R], check=True)
g(R, "config", "user.email", "t@t"); g(R, "config", "user.name", "t")
os.makedirs(os.path.join(R, ".github", "workflows")); os.makedirs(os.path.join(R, ".helloworld"))
for f, text in ((".github/workflows/automerge.yml", "on: pull_request\n"), ("code.py", "a = 1\n"),
                ("CHANGELOG.md", "## Unreleased\n"), (".helloworld/allowlist.txt", "code.py\n")):
    open(os.path.join(R, f), "w").write(text)
g(R, "add", "-A"); g(R, "commit", "-qm", "init")
# a GitHub URL insteadOf points at the bare copy, as the suite's main fixture: the yard is GitHub's road (S4's forge test)
g(R, "remote", "add", "origin", "https://github.com/test/yard.git"); g(R, "config", "url.%s.insteadOf" % O, "https://github.com/test/yard.git")
BR, W = "claude/yardhost/2026-11-21-yard", os.path.join(R, ".claude", "worktrees", "yard")
g(R, "worktree", "add", "-q", "-b", BR, W, "main")
os.environ.update(YARD_ORIGIN=O, YARD_BRANCH=BR)
m = SourceFileLoader("afr_yard", os.path.join(B, "autofinish-run")).load_module()
REAL_LOAD = m.load_bin
# the PR's mergeable_state after a restack (finding 3 of #1108): MERGE holds the answers of successive reads, the last one
# kept ("unread": the read gives nothing, "stale": a clean answer for another head); no network, no wait between reads
MERGE, READS = ["clean"], [0]
def fake_detail(t):
    READS[0] += 1
    s = MERGE.pop(0) if len(MERGE) > 1 else MERGE[0]
    if s == "unread":
        return None
    head = subprocess.run(["git", "ls-remote", O, "refs/heads/" + BR], capture_output=True, text=True).stdout.split()[0]
    return {"mergeable_state": "clean" if s == "stale" else s, "head": {"sha": "0" * 40 if s == "stale" else head}}
m.pr_detail, m.YARD_MERGE_WAIT_S = fake_detail, 0
m.common.merged_pr = lambda s, b, sha, tok=None: None   # no network: no merged PR unless a case says so
STATE = os.path.join(g(W, "rev-parse", "--absolute-git-dir"), "claude", "autofinish.json")
n = [0]
def tip(publish=True, code=None):
    """A new tip on the branch (code.py's text changed where given), sent to origin unless publish is False."""
    n[0] += 1
    if code is not None:
        open(os.path.join(W, "code.py"), "w").write(code)
    g(W, "add", "-A"); g(W, "commit", "-q", "--allow-empty", "-m", "work %d" % n[0])
    if publish:
        g(R, "send-pack", "--force", O, "%s:refs/heads/%s" % (BR, BR), "main:refs/heads/main")
def run(host="yardhost", hold=None, owed=(), dry=False, rule="C", left_s=600, switch=True, **env):
    """yard_try on a fresh Tree with left_s of the start's budget left: (rc, calls, the record after, the record before, t)."""
    os.environ["AUTOFINISH_HOST"] = host
    for k in ("YARD_COV", "YARD_READY", "YARD_RESTACK", "HANDOVER_FIX_ROUND", "YARD_UNPREPARED", "YARD_PROSE",
              "YARD_PREP_REV", "YARD_MSG", "YARD_HOLD", "YARD_PREP_PHASE", "YARD_BAND"):
        os.environ.pop(k, None)
    os.environ.update(env)
    os.environ["YARD_SCRATCH"] = os.path.join(Y, "scratch-%d" % n[0])
    if switch:
        json.dump({"by": "t", "ts": "2026-11-21T00:00:00"}, open(os.path.join(SW, "landings"), "w"))
    elif os.path.exists(os.path.join(SW, "landings")):
        os.unlink(os.path.join(SW, "landings"))
    open(LOG, "w").close()
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    before = {"session": "prev", "tip": "0" * 40, "by": "handed", "ended": "2026-11-20T00:00:00Z", "outcome": "stopped"}
    json.dump(before, open(STATE, "w"))
    t = m.Tree(W)
    t.budget, t.deadline, t.reserve = m.SEND_BUDGET, time.time() + left_s, m.STAY_RESERVE
    t.ladder, t.handover = (hold, "default", False, None), (True, list(owed))
    args = SimpleNamespace(dry=dry, rule=rule, priority=None, queue=None)
    rc = m.yard_try(t, args, hold)
    after = json.load(open(STATE)) if os.path.exists(STATE) else None
    lines = open(LOG).read().splitlines()   # the message scan's line kept only where a case asks about it
    return rc, lines if os.environ.get("YARD_MSG") else [c for c in lines if not c.startswith("hw ")], after, before, t
def say(label, got):
    print("%s: %s" % (label, got))
def short(calls):
    return [c.split(" by=")[0] for c in calls]

tip(code="a = 2\n")
for label, kw in (("unset", dict(host="otherhost")), ("finish", dict(host="finishhost")), ("switch", dict(switch=False)),
                  ("ask", dict(hold="mode ask — nothing lands by itself")), ("ruleL", dict(rule="L")),
                  ("owed", dict(owed=["docs/plan.md S3"])), ("fixround", dict(HANDOVER_FIX_ROUND="f" * 40)),
                  ("unprepared", dict(YARD_UNPREPARED="1")), ("preparing", dict(YARD_PREP_PHASE="preparing"))):
    rc, calls, after, before, t = run(**kw)
    say(label, (rc, calls, after == before, t.reserve == m.STAY_RESERVE))
# github-optional S4: off GitHub the yard readies nothing (pr ready names no PR there, and pr hold refuses)
for label, fg in (("forge-git", "git"), ("forge-none", "none")):
    m.load_bin = (lambda real, fg: (lambda name: SimpleNamespace(forge_of=lambda repo, main="main": fg)
                                    if name == "autofinish" else real(name)))(m.load_bin, fg)
    rc, calls, after, before, t = run()
    say(label, (rc, calls, after == before, t.reserve == m.STAY_RESERVE))
    m.load_bin = REAL_LOAD
t = m.Tree(W); t.forge = "none"; t.deadline = time.time() + 60
os.environ["GIT_TRACE"] = os.path.join(Y, "trace-none")
say("origin-none", (m.read_origin(t, strict=True) == t.tip, t.origin_tip == t.tip,
                    "ls-remote" in (open(os.environ["GIT_TRACE"]).read() if os.path.exists(os.environ["GIT_TRACE"]) else "")))
del os.environ["GIT_TRACE"]
NR = os.path.join(Y, "nrepo"); NB = "claude/yardhost/2026-11-25-solo"
subprocess.run(["git", "init", "-q", "-b", "main", NR], check=True); g(NR, "config", "user.email", "t@t"); g(NR, "config", "user.name", "t")
os.makedirs(os.path.join(NR, ".claude")); open(os.path.join(NR, ".claude", "workflow.json"), "w").write('{"merge": "auto"}\n')
g(NR, "add", "-A"); g(NR, "commit", "-qm", "init"); g(NR, "branch", NB)
NT = g(NR, "rev-parse", NB)
wt0, code0, _ = m.queued_worktree(NR, NB, NT, pinned=True)
g(NR, "worktree", "remove", "--force", wt0)
g(NR, "branch", "-f", NB, "main"); g(NR, "commit", "-q", "--allow-empty", "-m", "on"); g(NR, "branch", "-f", NB, "main")
wt1, code1, why1 = m.queued_worktree(NR, NB, NT, pinned=True)
tn = SimpleNamespace(path=NR, primary=NR, forge="none")
say("none-queued", (bool(wt0), code0, wt1, code1, "forge none" in (why1 or ""), m.merge_auto(tn)))
# another host's put met in a remote-less clone of the same name: handed back (4), never tombstoned for every host (5)
wt2, code2, why2 = m.queued_worktree(NR, "claude/yardhost/2026-11-25-elsewhere", NT, sent=True)
say("none-sent", (wt2, code2, "put on another host" in (why2 or "")))
rc, calls, after, before, t = run(YARD_COV="not-covered")
say("uncovered", (rc, [c.split()[0] for c in calls], "--road yard" in calls[0], after == before))
rc, calls, after, before, t = run(YARD_PROSE="1")
say("prose", (rc, [c.split()[0] for c in calls], after == before))
rc, calls, after, before, t = run(dry=True)
say("dry", (rc, [c.split()[0] for c in calls], after == before))
# the road by size band (overhead-roi S8): a band kept on finish, or one that does not read, is /finish's after covers
open(ROAD, "w").write("yardhost:lt100=finish,ge1000=yard\n")
import io
err, sys.stderr = sys.stderr, io.StringIO()
rc, calls, after, before, t = run(YARD_BAND="lt100")
said = sys.stderr.getvalue()
rc2, calls2, after2, before2, _ = run(YARD_BAND="")
said2 = sys.stderr.getvalue()
rc3, calls3, after3, before3, _ = run(YARD_BAND="lt300", dry=True)
sys.stderr = err
open(ROAD, "w").write("yardhost:yard\nfinishhost:finish\n")
say("band-finish", (rc, [c.split()[0] for c in calls], after == before, "band (lt100)" in said))
say("band-unread", (rc2, [c.split()[0] for c in calls2], after2 == before2, "band (unread)" in said2))
say("band-yard", (rc3, [c.split()[0] for c in calls3], after3 == before3))
rc, calls, after, before, t = run(YARD_MSG="refuse")
say("message", (rc, calls, after == before))
tip(code="a = 3\n")
rc, calls, after, before, t = run(YARD_PREP_REV="HEAD~1")
say("postprep", (rc, calls, after == before))
open(os.path.join(W, "CHANGELOG.md"), "a").write("- a line\n")
tip()
rc, calls, after, before, t = run(YARD_PREP_REV="HEAD~1")
say("postprose", (rc, short(calls), after["outcome"]))
tip()
os.makedirs(os.path.join(W, "docs", "handoff"))
open(os.path.join(W, "docs", "handoff", "2026-11-21-yard.md"), "w").write("Task: the yard\n")
tip()
rc, calls, after, before, t = run()
say("brief", (rc, calls, after == before))
g(W, "rm", "-q", "-r", "docs/handoff")
os.makedirs(os.path.join(W, "docs", "handoff"))
open(os.path.join(W, "docs", "handoff", "2026-11-20-yard.review"), "w").write("reviewed\n")
tip(publish=False)
g(W, "rm", "-q", "-r", "docs/handoff")
tip()
rc, calls, after, before, t = run()
say("seed", (rc, calls, after == before))
g(W, "reset", "-q", "--hard", "HEAD~3")   # the brief's and the seed's three commits off the branch; the next tip() sends it with --force
os.makedirs(os.path.join(W, "docs"), exist_ok=True)
open(os.path.join(W, "docs", "digest.md"), "w").write(
    "# Digest\n\n## D-list\n\n- **D1 — Which colour**\n  - A — red\n  - B — blue\n\n  Reversible: yes\n\n"
    "  ➤ Recommended: A\n\n  ➤ Answer:\n\n")
tip()
rc, calls, after, before, t = run()
say("dlist", (rc, calls, after == before))
g(W, "rm", "-q", "docs/digest.md")
tip(publish=False)
rc, calls, after, before, t = run()
say("unpushed", (rc, calls, after == before))
tip()
rc, calls, after, before, t = run(YARD_READY="refuse")
say("ready-refused", (rc, short(calls), after == before, t.reserve == m.STAY_RESERVE))
rc, calls, after, before, t = run()
rec = open(os.path.join(R, ".git", "claude", "autofinished")).read().splitlines()[-1]
say("lands", (rc, calls, after["by"], after["outcome"], after["pr"], after["tip"] == t.tip, bool(after["ended"]),
              rec.split()[1:4]))
say("lands-source", after["build_source"] == {"build_tip": t.tip})
say("lands-dials", sorted((after.get("dials") or {}).items()))
tip()
rc, calls, after, before, t = run(YARD_RESTACK="list", left_s=1)
head = g(R, "ls-remote", O, "refs/heads/" + BR).split()[0]
say("restacked", (rc, short(calls), after["outcome"], after.get("end_tip") == head != t.tip))
g(W, "fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (BR, BR)); g(W, "reset", "-q", "--hard", "origin/" + BR)
tip()
old = g(W, "rev-parse", "HEAD")
rc, calls, after, before, t = run(YARD_RESTACK="code", left_s=1)
head = g(R, "ls-remote", O, "refs/heads/" + BR).split()[0]
say("moved", (rc, short(calls), after == before, t.tip == head == g(W, "rev-parse", "HEAD"),
              g(W, "rev-parse", "refs/heads/%s-stale-%s" % (BR, old[:7])) == old, t.deadline - time.time() > 60,
              t.judged == t.origin_tip == head))
say("moved-source", (m.frozen_source(t, None, SimpleNamespace())["build_tip"] == old != t.tip,))
tip()
old = g(W, "rev-parse", "HEAD")
g(W, "branch", "%s-stale-%s" % (BR, old[:7]), "main")   # the backup's name taken: the tree cannot follow
rc, calls, after, before, t = run(YARD_RESTACK="code")
say("moved-stuck", (rc, short(calls), after["outcome"], after["gate"], g(W, "rev-parse", "HEAD") == old))
g(W, "fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (BR, BR)); g(W, "reset", "-q", "--hard", "origin/" + BR)
tip()
rc, calls, after, before, t = run(YARD_RESTACK="refuse", left_s=1)
say("restack-refused", (rc, short(calls), after == before, t.tip == g(W, "rev-parse", "HEAD"), t.deadline - time.time() > 60))
tip()
rc, calls, after, before, t = run(YARD_RESTACK="refuse", YARD_HOLD="fail")
say("unheld", (rc, short(calls), after["outcome"], after["gate"]))
tip()
rc, calls, after, before, t = run(YARD_RESTACK="held")
say("owner-held", (rc, short(calls), after["outcome"], after["gate"]))
# main's own seed brief, which the branch carries from its fork: never the branch's to remove, so still the yard's
os.makedirs(os.path.join(R, "docs", "handoff"), exist_ok=True)
for f in ("2026-11-17-seed.md", "2026-11-17-seed.review"):
    open(os.path.join(R, "docs", "handoff", f), "w").write("a seed on main\n")
g(R, "add", "-A"); g(R, "commit", "-qm", "Seed: on main")
g(W, "merge", "-q", "--no-edit", "main")
tip()
rc, calls, after, before, t = run()
say("main-seed", (rc, short(calls), after["outcome"]))
tip()
os.environ["YARD_ORPHAN"] = os.path.join(Y, "orphan")
clocks = dict(m.YARD_PR_S)
m.YARD_PR_S["ready"] = 2
rc, calls, after, before, t = run(YARD_READY="hang")
m.YARD_PR_S.clear(); m.YARD_PR_S.update(clocks)
time.sleep(5)
say("ready-hang", (rc, short(calls), after["outcome"], after["gate"], os.path.exists(os.environ["YARD_ORPHAN"])))
tip()
real_record = m.yard_record
def broken(*a, **k):
    raise OSError("disk full")
m.yard_record = broken
import io
err, sys.stderr = sys.stderr, io.StringIO()   # the crash's own traceback, kept off the suite's Traceback scan
rc, calls, after, before, t = run()
sys.stderr = err
m.yard_record = real_record
say("end-crash", (rc, short(calls)))
open(os.path.join(R, ".helloworld", "allowlist.txt"), "a").write("more.py\n")
# board feedback waiting in the worktree's intake: only /finish's step 4 runs `ask apply` (the landing review, round 1);
# keel from this checkout, as the suite judges its own modules
KEEL = os.path.join(B, "..", "..", "keel", "bin", "keel")
real_ls = m.common.load_source
def ls_keel(name, path, _real=real_ls):
    mod = _real(name, path)
    if name == "handover":
        mod.keel_module = (lambda real: (lambda p=None: real(KEEL)))(mod.keel_module)
    return mod
m.common.load_source = ls_keel
INTAKE = os.path.join(g(W, "rev-parse", "--absolute-git-dir"), "claude", "pending-answers.jsonl")
open(INTAKE, "w").write(json.dumps({"rel": "docs/d.md", "item": "feedback", "line": "Words.", "kind": "feedback",
                                    "branch": BR, "event": "ev-yard"}) + "\n")
rc, calls, after, before, t = run()
say("feedback", (rc, calls, after == before, t.reserve == m.STAY_RESERVE))
os.unlink(INTAKE)
m.common.load_source = real_ls
g(R, "commit", "-qam", "main publishes more")
tip()
rc, calls, after, before, t = run()
say("allowlist", (rc, calls, after == before))
# finding 1 of #1108: any file of the gate's folders moving on main since the fork is main publishing, the legacy folder too
g(W, "merge", "-q", "--no-edit", "main")
tip()
rc, calls, after, before, t = run()
say("synced", (rc, short(calls), after["outcome"]))
for label, rel in (("exemptions", ".helloworld/exemptions.txt"), ("words", ".helloworld/words"),
                   ("legacy", ".opensource/allowlist.txt")):
    os.makedirs(os.path.dirname(os.path.join(R, rel)), exist_ok=True)
    open(os.path.join(R, rel), "w").write("main publishes %s\n" % label)
    g(R, "add", "-A"); g(R, "commit", "-qm", "main: %s" % rel)
    tip()
    rc, calls, after, before, t = run()
    say(label, (rc, calls, after == before))
    g(W, "merge", "-q", "--no-edit", "main")
    tip()
# finding 2: a pr that never started is no pr killed at its clock: the PR was never readied, so /finish, nothing held
real_popen, real_tf = m.subprocess.Popen, m.tempfile.TemporaryFile
def no_start(*a, **k):
    argv = a[0] if a else k.get("args")
    if isinstance(argv, list) and argv[1:3] == [os.environ["AUTOFINISH_PR"], "ready"]:
        raise OSError(7, "Argument list too long")
    return real_popen(*a, **k)
def no_file(*a, **k):
    raise OSError(24, "Too many open files")
for label, patch in (("nostart-popen", lambda: setattr(m.subprocess, "Popen", no_start)),
                     ("nostart-file", lambda: setattr(m.tempfile, "TemporaryFile", no_file))):
    patch()
    try:
        rc, calls, after, before, t = run()
    finally:
        m.subprocess.Popen, m.tempfile.TemporaryFile = real_popen, real_tf
    say(label, (rc, short(calls), after == before, t.reserve == m.STAY_RESERVE))
# finding 3: pr restack's "nothing to do" right after pr ready may be GitHub's mergeable_state still unknown
for label, answers in (("merge-dirty", ["dirty"]), ("merge-unknown", ["unknown"]), ("merge-unread", ["unread"]),
                       ("merge-stale", ["stale"]), ("merge-settles", ["unknown", "unknown", "clean"]),
                       ("merge-merged", ["unknown", "unread"])):
    tip()
    MERGE[:], READS[0] = answers, 0
    # automerge merged the PR between the reads: no open PR reads, and GitHub holds the merged one for this very head
    real_slug, real_merged = m.slug, m.common.merged_pr
    if label == "merge-merged":
        m.slug, m.common.merged_pr = (lambda t: "test/yard"), (lambda s, b, sha, tok=None: {"number": 7} if sha else None)
    try:
        rc, calls, after, before, t = run()
    finally:
        m.slug, m.common.merged_pr = real_slug, real_merged
    say(label, (rc, short(calls), after == before, t.reserve == m.STAY_RESERVE, READS[0]))
MERGE[:] = ["clean"]
PYYARD
python3 "$T/yard.py" "$B" "$T" "$(cfg_own wharf-runs/landing-road)" > "$T/yard.out" 2>&1
for c in unset finish switch ask ruleL owed fixround unprepared preparing forge-git forge-none feedback; do
  has "$T/yard.out" "$c: (None, [], True, True)" "  the yard declines, asking nothing (no covers, no pr), the record and the stay's reserve as they were: $c"
done
has "$T/yard.out" "the yard leaves claude/yardhost/2026-11-21-yard to /finish — pending board feedback on the branch (1): /finish's step 4 applies it" \
  "  board feedback waiting in the intake: the yard leaves it to /finish's step 4, which runs ask apply (the landing review)"
for c in brief seed dlist postprep unpushed allowlist; do
  has "$T/yard.out" "$c: (None, [], True)" "  the yard declines, asking nothing (no covers, no pr), the record as it was: $c"
done
has "$T/yard.out" "forge none: no pull request to ready and no automerge; /finish lands it with pr merge" \
  "  off GitHub (forge git or none, github-optional S4) the yard readies nothing: /finish's pr merge lands it"
has "$T/yard.out" "none-queued: (True, 0, None, 5, True, True)" "  forge none: a queued finish's worktree is made from the local branch, a branch moved on ends it (5, never a fetch's 4); merge auto read from local main"
has "$T/yard.out" "none-sent: (None, 4, True)" "  forge none here, the finish put on another host: handed back (4), never a fleet-wide tombstone (5)"
has "$T/yard.out" "origin-none: (True, True, False)" "  forge none: origin's tip is the local tip, read strictly with no ls-remote (no origin to ask)"
has "$T/yard.out" "message: (None, ['hw check-message'], True)" "  helloworld's message scan refuses (/finish's step 9): declined before covers"
has "$T/yard.out" "postprose: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7'], 'launched')" \
  "  prose alone after the preparation's tip (a step stamp, a CHANGELOG line): still the yard's"
has "$T/yard.out" "unheld: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7', 'pr hold', 'pr hold'], 'stopped', 'unheld')" \
  "  a hold that will not take (asked twice): a stop naming the ready, unheld PR, never a fallback automerge could overtake"
has "$T/yard.out" "uncovered: (None, ['covers'], True, True)" "  covers --road yard says no (a vendor build 100+ lines or on an excluded path, a code hash moved): /finish"
has "$T/yard.out" "prose: (None, ['covers'], True)" "  a covered change with no code: /finish lands prose"
has "$T/yard.out" "dry: (0, ['covers'], True)" "  --dry: says it would land, writes nothing, readies nothing"
has "$T/yard.out" "band-finish: (None, ['covers'], True, True)" "  a change whose band the road keeps on finish (lt100=finish): /finish, named by its band (overhead-roi S8)"
has "$T/yard.out" "band-unread: (None, ['covers'], True, True)" "  a change whose band covers could not read: /finish"
has "$T/yard.out" "band-yard: (0, ['covers'], True)" "  a band the road sends to the yard (lt300, from ge1000's word): the yard's"
has "$T/yard.out" "ready-refused: (None, ['covers --base origin/main --json --road yard', 'pr ready'], True, True)" \
  "  pr ready refused: /finish, the record and the stay's reserve put back (no same-tip refusal meets the start)"
has "$T/yard.out" "lands: (0, ['covers --base origin/main --json --road yard', 'pr ready by=yard own=True', 'pr restack 7 by=yard own=True'], 'yard', 'launched', 7, True, True, ['launched', 'claude/yardhost/2026-11-21-yard', '#7'])" \
  "a covered tip lands with no session: pr ready under a record by yard (pr's re-judge reads it), restack, launched #7 in autofinished"
has "$T/yard.out" "lands-dials: [('wharf-runs/landing-audit', '20'), ('wharf-runs/landing-road', 'yard')]" \
  "  finding 18: the yard's autofinish.json keeps dials (wharf-runs/landing-road and wharf-runs/landing-audit)"
has "$T/yard.out" "lands-source: True" "  its record freezes the build it lands (work-sizing S11)"
has "$T/yard.out" "moved-source: (True,)" "  and the /finish it gives way to keeps the commit handed over, not the restacked head"
has "$T/yard.out" "restacked: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7'], 'launched', True)" \
  "  a restack on the list files keeps the code hash: launched, the new head its end_tip (with a second of the start's budget left)"
has "$T/yard.out" "moved: (None, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7', 'pr hold'], True, True, True, True, True)" \
  "  a restack that moved the code: held, the tree moved to the new head (the old kept on -stale-), /finish with its budget whole"
has "$T/yard.out" "moved-stuck: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7', 'pr hold'], 'stopped', 'held', True)" \
  "  the tree cannot follow (a backup's name taken): the yard's own stop, held, exit 0 (something ran)"
has "$T/yard.out" "restack-refused: (None, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7', 'pr hold'], True, True, True)" \
  "  a restack refused: held again, /finish on the same tip with its budget whole"
has "$T/yard.out" "owner-held: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7', 'pr hold'], 'stopped', 'held')" \
  "  the owner's hold on the PR (restack leaves it alone): the yard stops held, never a /finish session"
has "$T/yard.out" "the preparation never published (phase preparing)" "  a preparation that stopped before its push (receipt preparing): /finish curates it"
has "$T/yard.out" "ready-hang: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr hold'], 'stopped', 'held', False)" \
  "  pr ready killed at its clock (the PR may be ready): held and stopped, never a fallback; its child killed with it"
has "$T/yard.out" "end-crash: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7'])" \
  "  a crash writing the end after pr ready readied the PR: exit 0, never a code read as not started"
has "$T/yard.out" "the yard crashed after readying #7" "    said with the yard's mark"
for c in exemptions words legacy; do
  has "$T/yard.out" "$c: (None, [], True)" "  main's $c file moved since the fork (finding 1 of #1108): declined, asking nothing, the gate runs on /finish's rebased tip"
done
has "$T/yard.out" "synced: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7'], 'launched')" \
  "  the fork taken up to main: still the yard's (the moved cases are the folder's own)"
for c in nostart-popen nostart-file; do
  has "$T/yard.out" "$c: (None, ['covers --base origin/main --json --road yard'], True, True)" \
    "  a pr that never started ($c): the PR never readied, so /finish and the record put back, never a held or unheld stop (finding 2 of #1108)"
done
for c in "merge-dirty:1" "merge-unknown:4" "merge-unread:4" "merge-stale:4"; do
  has "$T/yard.out" "${c%%:*}: (None, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7', 'pr hold'], True, True, ${c##*:})" "  a restack's \"nothing to do\" on a PR GitHub reads ${c%%:*}: held, /finish on the same tip (finding 3 of #1108)"
done
has "$T/yard.out" "merge-merged: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7'], False, False, 2)" \
  "  a PR automerge merged between the reads: the landing is done, launched, never a pr hold on a merged PR (round 2's finding)"
has "$T/yard.out" "merge-settles: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7'], False, False, 3)" \
  "  a mergeable_state that settles clean within the reads: launched"
has "$T/yard.out" "main-seed: (0, ['covers --base origin/main --json --road yard', 'pr ready', 'pr restack 7'], 'launched')" \
  "  a seed brief main carries (inherited, not the branch's): still the yard's"
check "$(grep -c ' by=yard account=- actor=session — ' "$AFLOG" | sed 's/^[1-9][0-9]*$/some/')" "some" "a yard's start is a session's in the log (queue-root-cause S15)"
grep -q Traceback "$T/yard.out" && { echo "  FAIL the yard's cases crashed"; sed 's/^/         | /' "$T/yard.out" | tail -20; fails=$((fails+1)); }
next_tip "the yard's dry start"
mkdir -p "$T/yard-switch"; echo '{"by": "t", "ts": "2026-11-21T00:00:00"}' > "$T/yard-switch/landings"
AUTOFINISH_STATE_DIR="$T/yard-switch" AUTOFINISH_HOST=yardhost af --dry --by yard --rule C > "$T/out" 2>&1; check "$?" "0" "--by yard through the whole start (--dry): judged past the refusals and landing()"
has "$T/out" "the yard leaves $BR to /finish — origin/main has no .github/workflows/automerge.yml" "  a base with no automerge.yml: nothing would merge a readied PR, so /finish"
has "$T/out" "by handed" "  and the start goes on as handed, today's road"
rm -f "$(cfg_own wharf-runs/landing-road)"

echo "token-backed Claude logins in autofinish-run (use_account, cooling_down, registered vs ad-hoc)"
check "$(python3 - "$B/autofinish-run" "$T" <<'PY'
import importlib.machinery, importlib.util, json, os, sys
p, t = sys.argv[1], sys.argv[2]
af = os.path.join(t, "af-tok-accounts.json")
th = os.path.join(t, "af-tok-home")
oh = os.path.join(t, "af-oauth-home")
os.makedirs(th, exist_ok=True); os.makedirs(oh, exist_ok=True)
open(os.path.join(th, ".oauth-token"), "w").write("standin-afr-tok\n")
json.dump({"accounts": [{"label": "seat-tok", "provider": "claude", "home": th, "token_secret": "S"},
                        {"label": "seat-oa", "provider": "claude", "home": oh}]}, open(af, "w"))
os.environ["ACCOUNTS_FILE"] = af
l = importlib.machinery.SourceFileLoader("afr_tok", p)
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("afr_tok", l)); l.exec_module(m)
# 1. Picked token row sets both vars; switching to OAuth row strips CLAUDE_CODE_OAUTH_TOKEN
m._LAST_PICKED_TOKEN[0] = "standin-afr-tok"
m.use_account(th)
s1 = (os.environ.get("CLAUDE_CONFIG_DIR") == th, os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") == "standin-afr-tok")
m._LAST_PICKED_TOKEN[0] = None
m.use_account(oh)
s2 = (os.environ.get("CLAUDE_CONFIG_DIR") == oh, "CLAUDE_CODE_OAUTH_TOKEN" not in os.environ)
# 2. Inherited registered token row: _row_for_home reports token_login=True, and switching to OAuth strips token
os.environ["CLAUDE_CONFIG_DIR"] = th
os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = "standin-afr-tok"
r1 = m._row_for_home(th)
s3 = bool(r1 and r1.get("token_login") is True)
m._LAST_PICKED_TOKEN[0] = None
m.use_account(oh)
s4 = "CLAUDE_CODE_OAUTH_TOKEN" not in os.environ
# 3. account names a token row by its file, not the token itself; token_of reads it, and a row without one reads None
s5 = (m.token_of({"token_file": os.path.join(th, ".oauth-token")}) == "standin-afr-tok", m.token_of({"env": {}}) is None)
# A leftover home file never changes a known OAuth row; an explicit caller token still outranks that row.
from types import SimpleNamespace
from unittest.mock import patch
open(os.path.join(oh, ".oauth-token"), "w").write("standin-old\n")
oa_row = {"label": "seat-oa", "home": oh}
tok_row = {"label": "seat-tok", "home": th, "token_login": True, "token_file": os.path.join(th, ".oauth-token")}
cases = [(oa_row, oh, None, None, "seat-oa"),
         (oa_row, oh, "standin-caller", "standin-caller", "oauth-token"),
         (None, oh, None, "standin-old", "seat-oa"),
         (None, oh, "standin-caller", "standin-caller", "oauth-token"),
         (tok_row, th, "standin-afr-tok", "standin-afr-tok", "seat-tok")]
s6 = True
for registry_row, home, caller, want, label in cases:
    with patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": home}), patch.object(m, "ACCOUNT", "fixture-account"), \
            patch.object(m, "_row_for_home", return_value=registry_row), patch.object(m, "cooling_down", return_value=None), \
            patch.object(m, "has_finish", return_value=True), patch.object(m.subprocess, "run", return_value=SimpleNamespace(
                returncode=0, stdout="seat-tok" if home == th else "seat-oa")):
        os.environ.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        if caller:
            os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = caller
        picked = m.account_pick(SimpleNamespace())
        m.use_account(picked[1])
        s6 = s6 and picked[0] == label and os.environ.get("CLAUDE_CODE_OAUTH_TOKEN") == want
# A pick naming a token file that no longer reads is refused, never a start logged out on the home of that row.
gone = os.path.join(t, "af-gone-home", ".oauth-token")
pick_out = json.dumps({"account": "seat-gone", "env": {"CLAUDE_CONFIG_DIR": os.path.dirname(gone)},
                       "token_login": True, "token_file": gone, "reason": "week 10%"})
s7 = False
with patch.dict(os.environ, {}, clear=False), patch.object(m, "ACCOUNT", "fixture-account"), \
        patch.object(m, "_caller_account_state", return_value=(None, None, "", False, False, None)), \
        patch.object(m.common, "run_group", return_value=SimpleNamespace(returncode=0, stdout=pick_out, stderr="")):
    try:
        m.account_pick(SimpleNamespace(primary=t, branch="b"))
    except m.NoAccount as e:
        s7 = "does not read" in str(e)
print(all(s1), all(s2), s3, s4, all(s5), s6, s7)
PY
)" "True True True True True True True" "autofinish-run preserves known OAuth rows, caller tokens, and unknown-home token fallback; refuses a token row whose file does not read"

# helm-board-ux S5: a board land the owner signed with a passkey (--by board), and boardsign's verifier: each refusal a case
echo "== the board land (board_cases.py)"
python3 "$(cd "$(dirname "$0")" && pwd)/board_cases.py" "$B" "$R" "$T" > "$T/board.out" 2>&1; rc=$?
cat "$T/board.out"
check "$rc" "0" "every board land case above passed"
grep -q Traceback "$T/board.out" && { echo "  FAIL the board cases crashed"; fails=$((fails+1)); }

echo "== answer-road-redo S9: finish start applies stored answers, APPLY_MIN_TYPED, apply_hold and hand-backs"
cat > "$T/s9_unit.py" <<'PY'
import argparse, contextlib, io, json, os, signal, subprocess, sys, time, types
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from unittest.mock import patch

af_path, wt, repo, br = sys.argv[1:5]
ld = SourceFileLoader("afr_s9", af_path)
af = module_from_spec(spec_from_loader("afr_s9", ld))
ld.exec_module(af)


def mk_tree(tip="a" * 40, budget=110, reserve=25):
    t = af.Tree(wt)
    t.tip = t.judged = tip
    t.origin_tip = tip
    t.primary = repo
    t.branch = br
    t.budget = budget
    t.reserve = reserve
    t.deadline = time.time() + budget
    t.ladder = (None, "default", False, None)
    t.stored_waits = []
    t.stored_applied = []
    t.stored_ask = t.stored_repo = t.stored_entry = None
    t.waiting_rows = None
    t.same_tip_held = None
    t.handed = False
    return t


def mk_args(**over):
    base = dict(
        worktree=wt, rule="C", by="handed", merge=False, hold=False, digest=None, session=None, on="here",
        why_session=None, priority=None, dry=False, queue="fleet:repo--demo", job="j1", queue_job_id="jid-1",
        queue_lease_n=2, queue_entry_tip=None, sent=False, sent_from=None, road=None, entry_land_by=None,
        entry_chain_by=None, entry_actor="session", skip_login=[], skip_until=None, skip_always=[],
        resumed_from=None, resumed_at=None, queue_entry_id="e-9", queue_repo=repo, launcher="",
        queued_tip=None, stale_to=None, landing_evidence=None, landing_asked=None, finish_spec=False,
    )
    base.update(over)
    return argparse.Namespace(**base)


# 1. Pre-refusal waiting-row count lifts same-tip refusal for typed queued finish without running answerapply inline
prev_stop = {"tip": "a" * 40, "ended": "2026-12-26T00:00:00Z", "outcome": "stopped", "gate": "G4", "session": "s-prev"}
t1 = mk_tree(budget=af.SEND_BUDGET_TYPED, reserve=af.STAY_RESERVE_TYPED)
a_typed = mk_args(by="typed", queue=None, queue_entry_id=None)
with patch.object(af, "read_state", return_value=prev_stop), \
        patch.object(af, "tree_refusal", return_value=None), patch.object(af, "lock_refusal", return_value=None), \
        patch.object(af, "store_refusal", return_value=None), patch.object(af, "tip_gate", return_value=None), \
        patch.object(af, "count_waiting_rows", return_value=([["D1", "docs/memo.md"]], None)) as cnt, \
        patch.object(af, "landing", return_value=(None, "default", None)), \
        patch.object(af, "queue_home", return_value=True), \
        patch.object(af, "enqueue", return_value=0) as enq, \
        patch.object(af, "stored_write", side_effect=AssertionError("queued typed /finish must not apply inline")):
    assert af.start(t1, a_typed) == 0
assert cnt.called and enq.called and t1.waiting_rows == [["D1", "docs/memo.md"]]
assert getattr(t1.same_tip_held, "same_tip", False) is True

# 1b. With 0 waiting rows, same-tip refusal still stops the start
t1b = mk_tree(budget=af.SEND_BUDGET_TYPED, reserve=af.STAY_RESERVE_TYPED)
with patch.object(af, "read_state", return_value=prev_stop), \
        patch.object(af, "tree_refusal", return_value=None), patch.object(af, "lock_refusal", return_value=None), \
        patch.object(af, "store_refusal", return_value=None), patch.object(af, "tip_gate", return_value=None), \
        patch.object(af, "count_waiting_rows", return_value=([], None)), \
        patch.object(af, "refuse", return_value=3) as ref:
    assert af.start(t1b, a_typed) == 3
assert getattr(ref.call_args[0][2], "same_tip", False) is True

# 1b2. A claim of a tip that ran here, the store unread: handed back and counted, never ended; no claim: as before
for q_, code_ in (("fleet:repo--demo", "store-unread"), (None, None)):
    with patch.object(af, "read_state", return_value=prev_stop), \
            patch.object(af, "tree_refusal", return_value=None), patch.object(af, "lock_refusal", return_value=None), \
            patch.object(af, "store_refusal", return_value=None), patch.object(af, "tip_gate", return_value=None), \
            patch.object(af, "count_waiting_rows", return_value=([], "ask stored exit 4")), \
            patch.object(af, "refuse", return_value=3) as ref:
        assert af.start(mk_tree(), mk_args(by="typed", queue=q_)) == 3
    assert ref.call_args[0][2].handback == code_ and bool(ref.call_args[0][2].same_tip) == (q_ is None), q_

# 1b3. No person's start and a queue home: the queue would refuse its put (tomb_holds), so it stops here, no store read
with patch.object(af, "read_state", return_value=prev_stop), \
        patch.object(af, "tree_refusal", return_value=None), patch.object(af, "lock_refusal", return_value=None), \
        patch.object(af, "store_refusal", return_value=None), patch.object(af, "tip_gate", return_value=None), \
        patch.object(af, "queue_home", return_value=True), \
        patch.object(af, "count_waiting_rows", side_effect=AssertionError("no person's")), \
        patch.object(af, "refuse", return_value=3) as ref:
    assert af.start(mk_tree(), mk_args(by="handed", queue=None)) == 3
assert ref.call_args[0][2].same_tip

# 1b4. A claim of an entry put for its waiting answers, on a host with no record of the run that stopped: the tip is held
# there too, unless the tree went on past it
for entry_tip, held_ in (("a" * 40, True), ("d" * 40, False)):
    tw = mk_tree()
    with patch.object(af, "read_state", return_value={}), patch.object(af, "refusal", return_value=None), \
            patch.object(af, "tree_refusal", return_value=None), patch.object(af, "lock_refusal", return_value=None), \
            patch.object(af, "store_refusal", return_value=None), patch.object(af, "tip_gate", return_value=None), \
            patch.object(af, "landing", side_effect=KeyboardInterrupt), contextlib.suppress(KeyboardInterrupt):
        af.start(tw, mk_args(by="typed", queue_entry={"tip": entry_tip, "answers_wait": True}))
    assert bool(tw.same_tip_held) is held_, (entry_tip, tw.same_tip_held)

# 1c. If same-tip was lifted because rows waited, and answerapply exits 3 (none_waiting), held refusal fires again
t1c = mk_tree()
t1c.same_tip_held = af.Refusal("ended — no retry on the same tip", same_tip=True)
with patch.object(af, "ask_tool", return_value="/stub/ask"), \
        patch.object(af, "run_answer_apply", return_value=(3, "", "")):
    w = af.stored_write(t1c, mk_args(by="typed"))
assert w is t1c.same_tip_held

# 1d. Launched or unended prev is never a same_tip_candidate; lander/chain are never candidates
assert not af.same_tip_candidate(t1, dict(prev_stop, outcome="launched"), "typed")
assert not af.same_tip_candidate(t1, dict(prev_stop, ended=None), "typed")
assert not af.same_tip_candidate(t1, prev_stop, "lander")
assert not af.same_tip_candidate(t1, prev_stop, "chain")
assert af.same_tip_candidate(t1, prev_stop, "typed")

# 2. Direct unqueued typed /finish checks APPLY_MIN_TYPED (23 s) and refuses naming rows when short
assert af.APPLY_MIN_TYPED == 23
t2 = mk_tree(budget=25, reserve=af.STAY_RESERVE_TYPED)  # 19 s check budget < 23 s
t2.waiting_rows = [["D1", "docs/memo.md"], ["D2", "docs/other.md"]]
a_direct = mk_args(by="typed", queue=None, queue_entry_id=None)
with patch.object(af, "ask_tool", return_value="/stub/ask"), \
        patch.object(af, "has_pending_rows", return_value=True), \
        patch.object(af, "queue_home", return_value=False), \
        patch.object(af, "apply_hold", return_value=None), \
        patch.object(af, "run_answer_apply", side_effect=AssertionError("must refuse under APPLY_MIN_TYPED")):
    w2 = af.stored_write(t2, a_direct)
assert isinstance(w2, af.Refusal) and "D1 docs/memo.md" in w2 and "D2 docs/other.md" in w2 and "23 s" in w2, w2

# 2b. Direct unqueued typed /finish with NO pending rows and no queue home never refuses even under 23 s
t2b = mk_tree(budget=15, reserve=af.STAY_RESERVE_TYPED)
with patch.object(af, "ask_tool", return_value="/stub/ask"), \
        patch.object(af, "has_pending_rows", return_value=False), \
        patch.object(af, "queue_home", return_value=False):
    assert af.stored_write(t2b, a_direct) is None

# 2c. Direct unqueued typed /finish with >= 23 s runs answerapply with bounded budget
t2c = mk_tree(budget=40, reserve=af.STAY_RESERVE_TYPED)  # 34 s >= 23 s
seen_b = []
with patch.object(af, "ask_tool", return_value="/stub/ask"), \
        patch.object(af, "has_pending_rows", return_value=True), \
        patch.object(af, "queue_home", return_value=False), \
        patch.object(af, "apply_hold", return_value=None), \
        patch.object(af, "run_answer_apply", side_effect=lambda t_, ask_, b_, **kw: (seen_b.append(b_), (3, "", ""))[1]):
    assert af.stored_write(t2c, a_direct) is None
assert len(seen_b) == 1 and 23 <= seen_b[0] <= 26.5, seen_b   # the rest is the start's own (APPLY_TAIL_TYPED)

# 3. apply_hold: live run refusal or queue_holds blocks non-claimed apply; same_tip alone does not
t3 = mk_tree()
with patch.object(af, "read_state", return_value={}), \
        patch.object(af, "refusal", return_value="a run is going on this worktree (session s, tip t)"):
    assert "a run is going on this worktree" in af.apply_hold(t3, a_direct)


class FakeHolds:
    waits = []

    def __init__(self, q, timeout=None):
        self.waits.append(timeout)

    def why(self, r_, b_, here=None, finish_holds=False):
        assert finish_holds
        return "its next step waits in dispatch's queue (q1 running)"


fake_qh = types.SimpleNamespace(Holds=FakeHolds)
same_r = af.Refusal("ended — no retry on the same tip", same_tip=True)
real_load = af.load_bin
with patch.object(af, "read_state", return_value={}), patch.object(af, "refusal", return_value=same_r), \
        patch.object(af, "queue_home", return_value=True), \
        patch.object(af, "load_bin", side_effect=lambda n: fake_qh if n == "queue_holds.py" else real_load(n)):
    assert "waits in dispatch's queue" in af.apply_hold(t3, a_direct)
assert FakeHolds.waits and FakeHolds.waits[-1] == af.ANSWER_HOLD_S
with patch.object(af, "read_state", return_value={}), patch.object(af, "refusal", return_value=same_r), \
        patch.object(af, "queue_home", return_value=False):
    assert af.apply_hold(t3, a_direct) is None

# 4. start_here runs stored_write past account_pick, updates st["tip"], queue_entry_tip, and start_cmd prompt
t4 = mk_tree(tip="a" * 40)
t4.warm_ended = True
a4 = mk_args(by="handed", session="panel-sid")
with patch.object(af, "forced_login", return_value=None), patch.object(af, "live_skip", return_value=[]), \
        patch.object(af, "account_pick", side_effect=af.NoAccount("acct-d: cooling down")), \
        patch.object(af, "stored_write", side_effect=AssertionError("must not apply before account_pick")), \
        patch.object(af, "refuse", return_value=3) as ref4:
    assert af.start_here(t4, a4, None, "handed", "") == 3
assert "no account may run this now" in ref4.call_args[0][2]

written_st = []
t4b = mk_tree(tip="a" * 40)
t4b.warm_ended = True
a4b = mk_args(by="handed", session="panel-sid")
captured_cmd = []
buf = io.StringIO()
with contextlib.ExitStack() as stack:
    for name, val in (
        ("forced_login", None), ("live_skip", []), ("account_pick", ("acct-d", None, "room")),
        ("use_account", None), ("draw_arm", (None, "rotation off: no key")), ("open_sessions", []),
        ("start_hold_reason", None), ("pre_landing_size", None), ("frozen_source", {"build_tip": "a" * 40}),
        ("ask_tool", "/stub/ask"), ("git", "b" * 40), ("write_targets", None), ("log", None),
        ("await_verdict", ("started", "")), ("verdict_bound", 5), ("hold_started", None), ("lander_after_start", None),
    ):
        stack.enter_context(patch.object(af, name, return_value=val))
    raa = stack.enter_context(patch.object(
        af, "run_answer_apply",
        return_value=(0, "== answers applied\napplied D1 docs/memo.md\n", "SECRET ANSWER TEXT\n"),
    ))
    stack.enter_context(patch.object(af, "write_state", side_effect=lambda _t, s: written_st.append(dict(s))))
    stack.enter_context(patch.object(af.common, "write_owner"))
    stack.enter_context(patch.object(af, "detach", side_effect=lambda _w, _t, a_, _l: captured_cmd.append(a_[1])))
    stack.enter_context(contextlib.redirect_stdout(buf))
    assert af.start_here(t4b, a4b, prev_stop, "handed", "") == 0
out4 = buf.getvalue()
assert "SECRET ANSWER TEXT" not in out4, "stderr words must never leak to stdout/log"
assert raa.call_args.kwargs["entry"] == "e-9" and raa.call_args.kwargs["session"] == "panel-sid"
assert written_st[0]["tip"] == "b" * 40 and written_st[0]["queue_entry_tip"] == "a" * 40, written_st[0]
assert written_st[0]["_prev_stop"] is None, written_st[0]
assert any("The launcher applied D1 of docs/memo.md before this run started" in str(x) for x in captured_cmd[0]), captured_cmd[0]
assert t4b.stored_ask == "/stub/ask" and t4b.stored_entry == "e-9"

# 5. Exit taxonomy: 0 not-ff -> apply-retry; 5 busy (lock vs moving); 4 unread vs retry vs local move; 1 recur vs dirty-no-waits
t5 = mk_tree(tip="a" * 40)
a_res = mk_args(by="handed", resumed_from="old-1")
a_plain = mk_args(by="handed", resumed_from=None)
with patch.object(af, "ask_tool", return_value="/stub/ask"):
    # 0 not fast-forwarded -> apply-retry
    with patch.object(af, "run_answer_apply", return_value=(0, "== answers pushed, but wt was not fast-forwarded\napplied D1 docs/a.md\n", "")), \
            patch.object(af, "git", return_value="a" * 40):
        r0 = af.stored_write(mk_tree(), a_plain)
    assert isinstance(r0, af.Refusal) and r0.handback == "apply-retry", r0
    # 5 busy: an idle session's lock, which lock_refusal let this claim past -> the row is named to the run, as before S9
    for a_ in (a_plain, a_res):
        tn = mk_tree()
        with patch.object(af, "run_answer_apply", return_value=(5, "== wt is held (other): skipping apply\n", "")), \
                patch.object(af, "stored_lines", return_value=(["1", "wait D4 docs/n.md"], None)) as sl:
            assert af.stored_write(tn, a_) is None
        assert "--write" in sl.call_args[0] and tn.stored_waits == [["D4", "docs/n.md"]], tn.stored_waits
    # 5 busy: another apply runs -> its tree is about to move: every claim hands back
    with patch.object(af, "run_answer_apply", return_value=(5, "== wt has an apply in progress (apply.lock held): skipping\n", "")):
        for a_ in (a_plain, a_res):
            r5r = af.stored_write(mk_tree(), a_)
            assert isinstance(r5r, af.Refusal) and r5r.handback == "apply-retry", r5r
    # 5 busy: git still moving or index.lock held -> always refuses with apply-retry
    with patch.object(af, "run_answer_apply", return_value=(5, "== git is still moving the tree\n", "")):
        r5m = af.stored_write(mk_tree(), a_plain)
    assert isinstance(r5m, af.Refusal) and r5m.handback == "apply-retry", r5m
    with patch.object(af, "run_answer_apply", return_value=(5, "== wt has git moving the tree (index.lock held): skipping apply\n", "")):
        r5i = af.stored_write(mk_tree(), a_plain)
    assert isinstance(r5i, af.Refusal) and r5i.handback == "apply-retry", r5i
    # 143 / -15 signal cut: always refuses with apply-retry (even on non-claimed starts)
    for cut_rc in (143, 129, -15, -1):
        with patch.object(af, "has_pending_rows", return_value=True), \
                patch.object(af, "queue_home", return_value=False), \
                patch.object(af, "apply_hold", return_value=None), \
                patch.object(af, "run_answer_apply", return_value=(cut_rc, "", "")):
            rcut = af.stored_write(mk_tree(), a_direct)
        assert isinstance(rcut, af.Refusal) and rcut.handback == "apply-retry", (cut_rc, rcut)
    # 4 store-unread: resumed hands back store-unread (no skip-hour), plain warns & proceeds
    with patch.object(af, "run_answer_apply", return_value=(4, "== the answer store did not read (exit 4): nothing applied\n", "")), \
            patch.object(af, "git", return_value="a" * 40):
        r4u = af.stored_write(mk_tree(), a_res)
        assert af.stored_write(mk_tree(), a_plain) is None
    assert isinstance(r4u, af.Refusal) and r4u.store_unread and r4u.handback == "store-unread", r4u
    # 4 push retry: claimed hands back apply-retry
    with patch.object(af, "run_answer_apply", return_value=(4, "== the applied answers (docs/a.md D1) did not push (rejected)\n", "")), \
            patch.object(af, "git", return_value="a" * 40):
        r4p = af.stored_write(mk_tree(), a_plain)
    assert isinstance(r4p, af.Refusal) and not r4p.store_unread and r4p.handback == "apply-retry", r4p
    # 4 local HEAD moved (forge=none): refuses apply-retry
    with patch.object(af, "run_answer_apply", return_value=(4, "== answers were not applied locally\n", "")), \
            patch.object(af, "git", return_value="c" * 40):
        r4m = af.stored_write(mk_tree(), a_plain)
    assert isinstance(r4m, af.Refusal) and r4m.handback == "apply-retry", r4m
    # 1 will_recur (row fault): for_tip refusal
    with patch.object(af, "run_answer_apply", return_value=(1, "== kept D1 docs/a.md (will_recur): the doc is not committed on this branch\n", "")):
        r1 = af.stored_write(mk_tree(), a_plain)
    assert isinstance(r1, af.Refusal) and r1.for_tip, r1
    # 1 dirty worktree on plain finish: 0 waiting rows -> proceeds cleanly; waiting rows -> for_tip refusal
    with patch.object(af, "run_answer_apply", return_value=(1, "== wt has uncommitted changes: refusing apply\n", "")), \
            patch.object(af, "count_waiting_rows", return_value=([], None)):
        assert af.stored_write(mk_tree(), a_plain) is None
    with patch.object(af, "run_answer_apply", return_value=(1, "== wt has uncommitted changes: refusing apply\n", "")), \
            patch.object(af, "count_waiting_rows", return_value=([["D1", "docs/a.md"]], None)):
        r1d = af.stored_write(mk_tree(), a_plain)
    assert isinstance(r1d, af.Refusal) and r1d.for_tip, r1d
    # 1 and 4 with no row waiting: the fault costs a plain claim nothing (an open rebase; a drop owed to the store)
    with patch.object(af, "count_waiting_rows", return_value=([], None)), patch.object(af, "git", return_value="a" * 40):
        for rc_, out_ in ((1, "== wt has an open git operation (rebase-merge): refusing apply\n"),
                          (4, "== the answer store kept a row origin's branch answers (store drop pending)\n")):
            with patch.object(af, "run_answer_apply", return_value=(rc_, out_, "")):
                assert af.stored_write(mk_tree(), a_plain) is None, rc_
                rr = af.stored_write(mk_tree(), a_res)
            assert isinstance(rr, af.Refusal), (rc_, rr)

    # 1, the count unread: never said as "no stored answer waits"
    with patch.object(af, "run_answer_apply", return_value=(1, "== wt has uncommitted changes: refusing apply\n", "")), \
            patch.object(af, "count_waiting_rows", return_value=([], "ask stored exit 4")), \
            contextlib.redirect_stdout(io.StringIO()) as said:
        assert af.stored_write(mk_tree(), a_plain) is None
    assert "did not read (ask stored exit 4)" in said.getvalue() and "no stored answer waits" not in said.getvalue()
    # 4, a store that answered and kept an old row, in answerapply's full words: its rows are known, so handed back
    with patch.object(af, "run_answer_apply", return_value=(
            4, "== the answer store kept a row origin's branch answers (store drop pending)\n"
               "== the answer store did not read (exit 4): nothing applied\n", "")), \
            patch.object(af, "git", return_value="a" * 40), \
            patch.object(af, "count_waiting_rows", return_value=([["D2", "docs/a.md"]], None)):
        r4d = af.stored_write(mk_tree(), a_plain)
    assert isinstance(r4d, af.Refusal) and r4d.handback == "apply-retry", r4d
    # out of time: a claim's fault passes (never for_tip), and costs one with no answer waiting nothing
    with patch.object(af, "git", return_value="a" * 40):
        with patch.object(af, "run_answer_apply", return_value=("unsettled", "", "")):
            ru = af.stored_write(mk_tree(), a_plain)
        assert isinstance(ru, af.Refusal) and ru.handback == "apply-retry" and not ru.for_tip, ru
        for rows_, want_ in (([], None), ([["D1", "docs/a.md"]], "apply-retry")):
            with patch.object(af, "run_answer_apply", return_value=(None, "", "")), \
                    patch.object(af, "count_waiting_rows", return_value=(rows_, None)):
                rn = af.stored_write(mk_tree(), a_plain)
            assert getattr(rn, "handback", None) == want_, (rows_, rn)
    # no time left to apply: the claim is told of the rows, as before S9 (each floor leaves the push its 10 s and some)
    tl = mk_tree(budget=af.ANSWER_APPLY_FLOOR + 20)
    with patch.object(af, "run_answer_apply", side_effect=AssertionError("too little time")), \
            patch.object(af, "stored_lines", return_value=(["1", "wait D4 docs/n.md"], None)):
        assert af.stored_write(tl, a_plain) is None
    assert tl.stored_waits == [["D4", "docs/n.md"]]
    # 0 with a row kept: applied and waiting are both named; the store unread then, the kept line is what is known
    part = "== kept D2 docs/b c.md (will_recur): the doc is not committed\n== answers applied\napplied D1 docs/a.md\n"
    for got_, named in (((["2", "wait D2 docs/b c.md", "wait D3 docs/a.md"], None), [["D2", "docs/b c.md"], ["D3", "docs/a.md"]]),
                        (([], "ask stored exit 4"), [["D2", "docs/b c.md"]])):
        tp = mk_tree()
        with patch.object(af, "run_answer_apply", return_value=(0, part, "")), patch.object(af, "git", return_value="b" * 40), \
                patch.object(af, "log"), patch.object(af, "stored_lines", return_value=got_) as sl:
            assert af.stored_write(tp, a_plain) is None
        assert (tp.stored_applied, tp.stored_waits) == ([["D1", "docs/a.md"]], named), tp.stored_waits
        assert "--write" in sl.call_args[0], sl.call_args
    # a typed start with no queue: what did not apply is named; a tree behind origin or still moving is marked for the hook
    with patch.object(af, "has_pending_rows", return_value=True), patch.object(af, "queue_home", return_value=False), \
            patch.object(af, "apply_hold", return_value=None), patch.object(af, "git", return_value="a" * 40), \
            patch.object(af, "local_pending_rows", return_value=[["D1", "docs/a.md"]]):
        for rc_, out_ in ((4, "== the applied answers (D1 docs/a.md) were not pushed: under 10 s of the budget left\n"), (None, ""),
                          (4, "== out of budget before reading the answer store\n")):
            with patch.object(af, "run_answer_apply", return_value=(rc_, out_, "")):
                rt = af.stored_write(mk_tree(budget=40, reserve=6), a_direct)
            assert isinstance(rt, af.Refusal) and "D1 docs/a.md" in rt and "run /finish again" in rt, rt
        for rc_, out_, words in ((0, "== answers pushed to origin (c), but wt was not fast-forwarded (x)\n", "not fast-forwarded yet:"),
                                 ("moved", "", "not fast-forwarded yet:"),
                                 ("unsettled", "", "finishes on its own (never killed mid-move)"),
                                 (5, "applied D1 docs/a.md\n", "finishes on its own (never killed mid-move)")):
            with patch.object(af, "run_answer_apply", return_value=(rc_, out_, "")):
                rb = af.stored_write(mk_tree(budget=40, reserve=6), a_direct)
            assert rb.tree_behind and words in rb, (rc_, rb)

    # A claim whose tip may not move (a chain's, a lander's, a merge yes, a land-split's evidence) applies nothing itself: its
    # rows go to the worktree's pending answers and the prompt, as before S9; a start that is no claim reads no store
    rec = {"tip": "a" * 40, "build_record": {"run": {"tip": "a" * 40}, "review": {"outcome": "land-split"}}}
    noted = ["1", "wait D4 docs/n.md", "wrote D4 docs/n.md"]
    held_ship = {"tip": "a" * 40, "finish": {"by": "ship", "merge": True}}   # start() cleared args.merge for its hold
    kept = (dict(by="chain"), dict(by="lander"), dict(by="typed", merge=True), dict(by="handed", queue_entry=rec),
            dict(by="ship", merge=False, queue_entry=held_ship))
    with patch.object(af, "run_answer_apply", side_effect=AssertionError("this claim's tip may not move")):
        for over in kept:
            tn = mk_tree()
            with patch.object(af, "stored_lines", return_value=(noted, None)) as sl:
                assert af.stored_write(tn, mk_args(**over)) is None, over
            assert "--write" in sl.call_args[0], over
            assert (tn.stored_waits, tn.stored_entry, tn.tip) == ([["D4", "docs/n.md"]], "e-9", "a" * 40), over
            with patch.object(af, "stored_lines", return_value=([], "ask stored exit 4")):
                assert af.stored_write(mk_tree(), mk_args(**over)) is None, over
        with patch.object(af, "stored_lines", side_effect=AssertionError("no claim")):
            for by_ in ("chain", "lander"):
                assert af.stored_write(mk_tree(), mk_args(by=by_, queue=None, queue_entry_id=None)) is None
        # let by for its waiting rows and none left: the same tip never runs again
        th = mk_tree()
        th.same_tip_held = af.Refusal("ended — no retry on the same tip", same_tip=True)
        with patch.object(af, "stored_lines", return_value=(["0"], None)):
            assert af.stored_write(th, mk_args(by="typed", merge=True)) is th.same_tip_held
    riding = [{"tip": "a" * 40, "build_record": {"run": {"tip": "a" * 40, "review_mode": m}}} for m in ("full", "docs_only", "free")]
    assert all(af.answers_ride({"by": "handed"}, r) for r in riding) and not af.answers_ride({"by": "handed"}, rec)

# 6. queued_main routes store-unread and apply-retry with --cls wait --code <c> and NO --skip-hour
for code, ref_obj in (
    ("store-unread", af._store_unread_refusal("the answer store did not read")),
    ("apply-retry", af.Refusal("answers did not push", handback="apply-retry")),
):
    q_words = []

    def fake_qword(*argv):
        q_words.append(argv)
        if argv[0] == "mine":
            return 0, json.dumps({"branch": br, "tip": "a" * 40, "finish": {"by": "handed", "rule": "C"}, "id": "e-9"}), ""
        return 0, "queue x: queued", ""

    def fake_run_main(a_):
        a_.refused_why = ref_obj
        return 3

    with patch.dict(os.environ, {"DISPATCH_LABEL": "job-s9"}), \
            patch.object(af, "queue_word", side_effect=fake_qword), \
            patch.object(af.common, "autofinish_landings", return_value=True), \
            patch.object(af, "claimed_worktree", return_value=("a" * 40, (wt, 0, None))), \
            patch.object(af, "forge_none", return_value=True), \
            patch.object(af, "run_main", side_effect=fake_run_main), \
            patch.object(af, "try_open", side_effect=lambda a_, *_: setattr(a_, "attempt", None)), \
            patch.object(af, "try_end"), \
            contextlib.redirect_stdout(io.StringIO()):
        assert af.queued_main(["fleet:repo--demo", "--repo", repo, "--branch", br]) == 0
    refused_call = [w for w in q_words if w[0] == "refused"][-1]
    assert "--cls" in refused_call and refused_call[refused_call.index("--cls") + 1] == "wait", refused_call
    assert "--code" in refused_call and refused_call[refused_call.index("--code") + 1] == code, refused_call
    assert "--skip-hour" not in refused_call, refused_call

# 7. run_answer_apply timeout sends SIGTERM (no git reset --keep), detects moved origin vs clean timeout
class SlowProc:
    pid = 999999
    returncode = 0
    late = 1
    def __init__(self, *a, **kw):
        self.n = 0
        argvs.append(a[0])
    def communicate(self, timeout=None):
        self.n += 1
        if self.n <= self.late:
            raise subprocess.TimeoutExpired("answerapply", timeout)
        return "== timed out\n", ""


sigs, argvs = [], []
# held: origin's tip is an ancestor (nothing pushed); else it was pushed: a claim waits once more, and a third ask or a
# typed start's second is past every wait
for held, late, budget_, claim_, want in ((True, 1, 110, True, None), (False, 2, 110, True, "moved"), (False, 1, 110, True, 0),
                                          (False, 1, 110, False, 0), (False, 1, 110, "sweep", "moved"), (False, 1, 40, False, "moved")):
    # no claim: dispatch's hand-over, which nobody times, waits as a claim does; the sweep's caller stops waiting
    sweep_, claim_ = claim_ == "sweep", claim_ is True
    sigs.clear()
    SlowProc.late = late
    fake_sub = types.SimpleNamespace(**dict(
        vars(subprocess), Popen=SlowProc,
        run=lambda *a, **kw: types.SimpleNamespace(returncode=0, stdout="c" * 40 + "\trefs/heads/x\n", stderr=""),
    ))
    t7 = mk_tree(tip="a" * 40, budget=budget_)
    with patch.object(af, "subprocess", fake_sub), \
            patch.object(af.os, "killpg", side_effect=lambda p, s: sigs.append(s)), \
            patch.object(af, "git", return_value="a" * 40), \
            patch.object(af, "forge_of", return_value="github"), \
            patch.object(af, "ancestor_clean", return_value=held), \
            patch.object(af, "porcelain_dirty", return_value=([], None)), \
            patch.dict(os.environ, {af.SWEEP_ENV: "1"} if sweep_ else {}), \
            contextlib.redirect_stdout(io.StringIO()):
        got_rc = af.run_answer_apply(t7, "/stub/ask", 30, claimed=claim_)[0]
    assert got_rc == want and sigs == ([] if want == 0 else [signal.SIGTERM]), (held, late, budget_, got_rc, sigs)
    child = float(argvs[-1][argvs[-1].index("--budget") + 1])
    assert child == (26 if budget_ == 40 else 20), child   # typed: 23 s leave 9 before the push, not 3
assert af.ANSWER_APPLY_FLOOR - af.ANSWER_APPLY_MARGIN >= 20   # a claim's floor: the push's 10 s and 10 before it

# 8. a warm run that commits as it is ended leaves the held stop behind: the new tip never ran. The put says no
# --answers-wait, and a start here goes on with nothing to apply
moved8 = mk_tree()
moved8.same_tip_held, moved8.waiting_rows = af.Refusal("no retry on the same tip", same_tip=True), [["D1", "docs/a.md"]]
with patch.object(af, "end_warm", return_value=None), patch.object(af, "git", return_value="e" * 40), \
        patch.object(af, "forge_of", return_value="github"), patch.object(af, "judged_stop", return_value=None), \
        patch.object(af, "ladder_stay", side_effect=KeyboardInterrupt), contextlib.suppress(KeyboardInterrupt):
    af.enqueue(moved8, mk_args(by="typed", queue=None, on=None), "typed", "")
assert (moved8.tip, moved8.same_tip_held, moved8.waiting_rows) == ("e" * 40, None, None), moved8.same_tip_held


def warm8(t_, _a, cap=None):
    t_.warm_stopped = True


for claim_, why_, tip_, code_ in ((None, None, "e" * 40, None), (None, "ahead", "a" * 40, af.ORIGIN_RC), ("q", "ahead", "a" * 40, 3)):
    t8 = mk_tree()
    t8.same_tip_held = af.Refusal("no retry on the same tip", same_tip=True)
    seen8 = []

    def write8(t_, _a):
        seen8.append((t_.tip, t_.same_tip_held))
        if why_:
            return af._ahead("not fast-forwarded yet: x")
        raise KeyboardInterrupt

    with contextlib.ExitStack() as stack:
        for name, val in (
            ("forced_login", None), ("live_skip", []), ("account_pick", ("acct-d", None, "room")), ("tip_gate", None),
            ("use_account", None), ("draw_arm", (None, "rotation off: no key")), ("open_sessions", []),
            ("start_hold_reason", None), ("pre_landing_size", None), ("frozen_source", None), ("git", tip_), ("log", None),
        ):
            stack.enter_context(patch.object(af, name, return_value=val))
        stack.enter_context(patch.object(af, "end_warm", side_effect=warm8))
        stack.enter_context(patch.object(af, "stored_write", side_effect=write8))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        got8 = None
        with contextlib.suppress(KeyboardInterrupt):
            got8 = af.start_here(t8, mk_args(by="typed", queue=claim_), None, "typed", "")
    assert got8 == code_ and seen8[0][0] == tip_ and (seen8[0][1] is None) == (tip_ == "e" * 40), (claim_, why_, got8, seen8)

# 9. S10: an answer's wake on the tip its run stopped at is let by for that answer alone: the refusal is held, and with no
# row left to apply (exit 3) it stands. One whose stop this clone never saw, or with no park to go back to, holds nothing
PARK9 = {"park_was": {"park": {"code": "ask", "wake": "answer"}}}
for prev9, entry9, want9 in ((prev_stop, PARK9, True), (dict(prev_stop, tip="b" * 40), PARK9, False), (None, PARK9, False), (prev_stop, {}, False)):
    wake9 = mk_args(resumed_from="e-8", resumed_at=time.time(), queued_tip="a" * 40, queue_entry=entry9)
    t9 = mk_tree()
    with patch.object(af, "read_state", return_value=prev9), patch.object(af, "git", return_value="a" * 40), \
            patch.object(af, "tree_refusal", return_value=None), patch.object(af, "lock_refusal", return_value=None), \
            patch.object(af, "store_refusal", return_value=None), patch.object(af, "tip_gate", return_value=None), \
            patch.object(af, "landing", side_effect=KeyboardInterrupt), contextlib.suppress(KeyboardInterrupt):
        af.start(t9, wake9)
    assert bool(getattr(t9.same_tip_held, "same_tip", False)) is want9, (prev9, t9.same_tip_held)
    assert bool(getattr(t9.same_tip_held, "answers_spent", False)) is want9
    with patch.object(af, "ask_tool", return_value="/stub/ask"), patch.object(af, "run_answer_apply", return_value=(3, "", "")), \
            contextlib.redirect_stdout(io.StringIO()):
        why9 = af.stored_write(t9, wake9)
    assert why9 is t9.same_tip_held and bool(why9) is want9, why9
# the claim hands that one back to its park, never `failed`
words9 = []
for entry9, spent9, word9 in ((dict(PARK9, resumed_from="e-8"), True, ("refused", "answers-spent")),
                              (dict(PARK9, resumed_from="e-8"), False, ("failed", None)),   # the woken run's own stop
                              ({"resumed_from": "e-8"}, True, ("failed", None))):
    words9.clear()

    def qword9(*argv):
        if argv[0] == "mine":
            return 0, json.dumps(dict(entry9, branch=br, tip="a" * 40, finish={"by": "handed", "rule": "C"}, id="e-9")), ""
        words9.append(argv)
        return 0, "queue x: parked", ""

    def main9(a_):
        held9 = af.Refusal("ended — no retry on the same tip", same_tip=True)
        held9.answers_spent = spent9
        with contextlib.redirect_stderr(io.StringIO()):
            return af.refuse(mk_tree(), a_, held9)   # the real one, which makes the refusal anew

    with patch.dict(os.environ, {"DISPATCH_LABEL": "x.dispatch.demo"}), patch.object(af, "queue_word", side_effect=qword9), \
            patch.object(af, "run_main", side_effect=main9), patch.object(af.common, "autofinish_landings", return_value=True), \
            patch.object(af, "claimed_worktree", return_value=("a" * 40, (wt, 0, None))), patch.object(af, "forge_none", return_value=True), \
            patch.object(af, "try_open", side_effect=lambda a_, *_: setattr(a_, "attempt", None)), patch.object(af, "try_end"), \
            contextlib.redirect_stdout(io.StringIO()):
        af.queued_main(["fleet:repo--demo", "--repo", repo, "--branch", br])
    got9 = [(w[0], w[w.index("--code") + 1] if "--code" in w else None) for w in words9]
    assert got9 == [word9], (entry9, spent9, words9)

# 10. S10: the entry's own tip is recorded wherever the claim runs past it, by answers or a warm run's last commit
for tips_, given_, want_ in ((("e" * 40, "e" * 40), None, "a" * 40), (("a" * 40, "e" * 40), None, "a" * 40),
                             (("a" * 40, "e" * 40), "9" * 40, "9" * 40), (("a" * 40, "a" * 40), None, None)):
    t10, a10 = mk_tree(), mk_args(queued_tip="a" * 40, queue_entry_tip=given_)
    with contextlib.ExitStack() as stack:
        for name, val in (
            ("forced_login", None), ("live_skip", []), ("account_pick", ("acct-d", None, "room")), ("tip_gate", None),
            ("use_account", None), ("draw_arm", (None, "rotation off: no key")), ("open_sessions", []),
            ("start_hold_reason", None), ("pre_landing_size", None), ("frozen_source", None), ("git", tips_[0]), ("log", None),
        ):
            stack.enter_context(patch.object(af, name, return_value=val))
        stack.enter_context(patch.object(af, "end_warm", side_effect=warm8))
        stack.enter_context(patch.object(af, "stored_write", side_effect=lambda t_, _a: setattr(t_, "tip", tips_[1])))
        stack.enter_context(patch.object(af, "start_cmd", side_effect=KeyboardInterrupt))
        with contextlib.suppress(KeyboardInterrupt):
            af.start_here(t10, a10, None, "handed", "")
    assert a10.queue_entry_tip == want_, (tips_, given_, a10.queue_entry_tip)

# 11. S10, the owed build step on a real repo: an apply that pushed and could not go on here is judged at the next start, by
# the answer commits since; an answer keeps an owed step and any other commit ends it
import tempfile
keel = af.common.load_source("keel_s10", str(af.common.tool("keel")))
W11 = os.path.realpath(tempfile.mkdtemp())
g11 = lambda *a: subprocess.run(["git", "-C", W11, *a], capture_output=True, text=True, check=True).stdout.strip()   # noqa: E731
subprocess.run(["git", "init", "-q", "-b", br, W11], check=True)
BRIEF11, NOTE11 = "docs/handoff/%s.md" % br.rsplit("/", 1)[-1], os.path.join(W11, ".git", "claude", af.ANSWERS_BUILD)
os.makedirs(os.path.dirname(NOTE11))
os.makedirs(os.path.join(W11, "docs", "handoff"))
ITEM11 = "- **%s — Which road.** One of two.\n  - A — the short one\n  - B — the long one\n\n  Reversible: yes\n  ➤ Recommended: A\n  ➤ Answer:\n"
for rel11 in (BRIEF11, "docs/x.md"):
    with open(os.path.join(W11, rel11), "w", encoding="utf-8") as fh:
        fh.write("# Plan\n\n" + ITEM11 % "D1")


def commit11(msg):
    g11("add", "-A")
    g11("commit", "-q", "--allow-empty", "-m", msg)
    return g11("rev-parse", "HEAD")


def answer11(rel):
    path = os.path.join(W11, rel)
    with open(path, encoding="utf-8") as fh:
        text = keel.merge(fh.read(), {"items": {"D1": "Relayed from sk-1 (skipper, 2026-12-24): A"}}, today="2026-12-24")[0]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return commit11("Answer: %s D1\n\nAsk-Answered: %s#D1" % (rel, rel))


def tree11(**over):
    t = mk_tree(tip=g11("rev-parse", "HEAD"))
    t.path, t.state_dir, t.primary = W11, os.path.dirname(NOTE11), W11
    for k, v in over.items():
        setattr(t, k, v)
    return t


def note11():
    if not os.path.exists(NOTE11):
        return None
    with open(NOTE11) as fh:
        got = json.load(fh)
    return got["tip"], got["why"]


direct = mk_args(queue=None, queue_entry_id=None)
base11 = commit11("the docs")
for out11, rc11, moved11 in (("applied D1 %s\n== pushed; %s was not fast-forwarded" % (BRIEF11, W11), 0, False), ("", "moved", False),
                             ("", 143, False), ("", 4, True), ("", 4, False)):
    af.answers_owed(tree11(), drop=True)
    g11("reset", "-q", "--hard", base11)
    t11 = tree11()
    with patch.object(af, "ask_tool", return_value="/stub/ask"), patch.object(af, "queue_home", return_value=True), \
            patch.object(af, "apply_hold", return_value=None), patch.object(af, "_apply_budget", return_value=(60, None)), \
            patch.object(af, "local_pending_rows", return_value=[]), patch.object(af, "touch_lock"), \
            patch.object(af, "run_answer_apply", side_effect=lambda *a, **k: (moved11 and commit11("moved"), (rc11, out11, ""))[1]), \
            contextlib.redirect_stdout(io.StringIO()):
        why11 = af.stored_write(t11, direct)
    owes11 = rc11 != 4 or moved11
    assert bool(why11) is owes11 and note11() == ((base11, None) if owes11 else None), (rc11, moved11, why11, note11())
g11("reset", "-q", "--hard", base11)
af.owe_build(tree11(), base11, None)
assert af.answers_owed(tree11()) is None and note11() == (base11, None)   # the push is not here yet: kept
one11 = answer11(BRIEF11)
assert "the build's own question: D1 " + BRIEF11 in af.answers_owed(tree11())
af.owe_build(tree11(), one11, "the brief's question")
two11 = answer11("docs/x.md")
assert af.answers_owed(tree11()) == "the brief's question"   # a second answer builds nothing
past11 = af.load_bin("answerspast.py")
with patch.object(past11, "_git", side_effect=past11.Unread("git did not answer")), \
        patch.object(af, "load_bin", return_value=past11), contextlib.redirect_stdout(io.StringIO()) as said11:
    assert af.answers_owed(tree11()) is None
assert "did not read" in said11.getvalue() and note11()   # no verdict: the note stays
# and stays through the same start's own apply, clean or cut; what it names is judged once it reads
for rc11, reads11, want11 in ((0, False, (False, (one11, "the brief's question"))), ("moved", False, (True, (two11, "the brief's question"))),
                              (0, True, (True, (two11, "the brief's question")))):   # as the cut before left it
    t11, hits11 = tree11(), []
    with patch.object(af, "ask_tool", return_value="/stub/ask"), patch.object(af, "queue_home", return_value=True), \
            patch.object(af, "apply_hold", return_value=None), patch.object(af, "_apply_budget", return_value=(60, None)), \
            patch.object(af, "local_pending_rows", return_value=[]), patch.object(af, "touch_lock"), patch.object(af, "still_waiting", return_value=[]), \
            patch.object(af, "answers_build_work", return_value=None), patch.object(af, "log"), \
            patch.object(af, "hand_to_build", side_effect=lambda t, a, w: hits11.append(w) or af.Refusal("put")), \
            patch.object(past11, "_git", side_effect=past11.Unread("git did not answer")) as git11, patch.object(af, "load_bin", return_value=past11), \
            patch.object(af, "run_answer_apply", side_effect=lambda *a, **k: (commit11("Answer: x"), reads11 and setattr(git11, "side_effect", lambda *g: b""),
                                                                              (rc11, "", ""))[2]), contextlib.redirect_stdout(io.StringIO()):
        why11 = af.stored_write(t11, direct)
    assert (bool(why11), note11()) == want11 and hits11 == (["the brief's question"] if reads11 else []), (rc11, reads11, why11, note11(), hits11)
    g11("reset", "-q", "--hard", two11)
commit11("a warm session's summary, no file changed")
assert af.answers_owed(tree11()) == "the brief's question"
af.owe_build(tree11(), base11, None)
with patch.object(past11, "answers_between", side_effect=past11.Unread("git did not answer")), \
        patch.object(af, "load_bin", return_value=past11), contextlib.redirect_stdout(io.StringIO()):
    assert af.answers_owed(tree11()) is None and note11() == (base11, None)   # a read that fails there is no crash
assert "the build's own question" in af.answers_owed(tree11())
# with a queue home the put side pays it: the claim the finish becomes never reads the note
for rc11 in (0, 6):
    t11 = tree11()
    with patch.object(af, "read_state", return_value=None), patch.object(af, "tree_refusal", return_value=None), \
            patch.object(af, "lock_refusal", return_value=None), patch.object(af, "store_refusal", return_value=None), \
            patch.object(af, "tip_gate", return_value=None), patch.object(af, "landing", return_value=(None, "default", None)), \
            patch.object(af, "queue_home", return_value=True), patch.object(af, "enqueue", side_effect=AssertionError("put as a finish")), \
            patch.object(af, "hand_to_build", side_effect=lambda t, a, w: setattr(t, "handed", not rc11) or (af.Refusal("not queued") if rc11 else None)), \
            contextlib.redirect_stderr(io.StringIO()):
        assert af.start(t11, mk_args(by="typed", queue=None, queue_entry_id=None)) == rc11
with open(os.path.join(W11, "code.py"), "w") as fh:
    fh.write("x = 1\n")
code11 = commit11("a build's commit")
assert af.answers_owed(tree11()) is None and note11() is None
# a cut apply's answers past PRE: an older note reaching PRE by answers stands, one a code commit ended gives way
for tip11, why_, pre11, want11 in ((base11, None, two11, (base11, None)), (two11, "w", two11, (two11, "w")),
                                   (one11, "w", code11, (code11, None)), ("0" * 39 + "1", "w", code11, (code11, None))):
    af.owe_build(tree11(), tip11, why_)
    af.owe_cut(tree11(), pre11)
    assert note11() == want11, (tip11, why_, pre11, note11())
af.owe_build(tree11(), base11, None)
with patch.object(past11, "_git", side_effect=past11.Unread("git did not answer")), patch.object(af, "load_bin", return_value=past11):
    af.owe_cut(tree11(), code11)
assert note11() == (base11, None)   # no verdict and no why: the older one still covers the most
assert past11.judge(W11, "0" * 39 + "1", code11)[1] and not past11.judge(W11, "0" * 39 + "1", code11, empty=True)[1]   # else a hand-back
af.owe_build(tree11(), "0" * 39 + "1", "w")
assert af.answers_owed(tree11()) is None and note11() is None   # a tip that is no commit here never reads: dropped
# the bound counts the commits passed over: a code commit under more of them than are listed is no answers' move
for _ in range(past11.MAX_COMMITS + 1):
    commit11("no file changed")
assert past11.judge(W11, two11, g11("rev-parse", "HEAD"), empty=True) == ("more than %d commits" % past11.MAX_COMMITS, False)
g11("reset", "-q", "--hard", code11)
# a submodule's move alone changes a file, whatever its committed `ignore` says
with open(os.path.join(W11, ".gitmodules"), "w") as fh:
    fh.write('[submodule "s"]\n\tpath = s\n\turl = ./s\n\tignore = all\n')
g11("add", ".gitmodules")
g11("update-index", "--add", "--cacheinfo", "160000,%s,s" % one11)
g11("commit", "-q", "-m", "a submodule")
sub11 = g11("rev-parse", "HEAD")
g11("update-index", "--cacheinfo", "160000,%s,s" % two11)
g11("commit", "-q", "-m", "its move")
no11, unread11 = past11.judge(W11, sub11, g11("rev-parse", "HEAD"), empty=True)
assert no11 and not unread11, (no11, unread11)
g11("reset", "-q", "--hard", code11)

# 12. S10, the put: the caller's lock goes to the build and comes back where none comes; with no time to wait nothing is
# put; a refusal blocks the tab; a pushed apply that spent an untimed start's budget still puts
DISP = os.path.join(W11, "dispatch-stub")
with open(DISP, "w") as fh:
    fh.write("#!/bin/sh\necho put >> %s.calls\nexit $S12_RC\n" % DISP)
os.chmod(DISP, 0o755)
typed12 = dict(budget=af.SEND_BUDGET_TYPED, reserve=af.STAY_RESERVE_TYPED)
for rc12, over12, puts12, handed12, marked12 in (
        ("0", {}, 1, True, True), ("4", {}, 1, False, False), ("7", {}, 1, False, False),
        ("0", dict(typed12, deadline=time.time() + 8), 0, False, False), ("0", {"deadline": time.time() - 30}, 1, True, True)):
    with contextlib.suppress(OSError):
        os.remove(DISP + ".calls")
    af.common.write_owner(os.path.dirname(NOTE11), "sess-12", br)
    t12 = tree11(**over12)
    with patch.object(af, "DISPATCH", DISP), patch.dict(os.environ, {"S12_RC": rc12}), contextlib.redirect_stdout(io.StringIO()), \
            patch.object(af, "log"):
        why12 = af.hand_to_build(t12, mk_args(queue=None, session="sess-12"), "work")
    puts = open(DISP + ".calls").read().count("put") if os.path.exists(DISP + ".calls") else 0
    lock12 = af.common.read_owner(os.path.dirname(NOTE11))
    assert (puts, t12.handed, bool(lock12.get("handover")), bool(why12)) == (puts12, handed12, marked12, not handed12 and rc12 != "7"), (rc12, over12, puts, lock12, why12)
    assert not why12 or (why12.build_owed and note11() == (t12.tip, "work")), (rc12, note11())

print("s9-unit-ok")
PY
s9_out=$(python3 "$T/s9_unit.py" "$B/autofinish-run" "$W" "$R" "$BR" 2>&1); rc=$?
check "$rc" "0" "answer-road-redo S9 unit cases pass (refusal lift, APPLY_MIN_TYPED, apply_hold, taxonomy, hand-backs)"
[ "$rc" = 0 ] || printf '%s\n' "$s9_out" | sed 's/^/         | /' | tail -25

# End-to-end with real bin/answerapply.py on an unqueued direct typed /finish (no queue home):
# stub ask implements `stored` (exiting 4 with NO_STORE_RE, counting WT's pending rows) and `apply --json`
cat > "$T/s9-ask" <<'EOF'
#!/usr/bin/env python3
import json, os, subprocess, sys
sub = sys.argv[1] if len(sys.argv) > 1 else ""
if sub == "stored":
    wt = sys.argv[sys.argv.index("--worktree") + 1] if "--worktree" in sys.argv else os.getcwd()
    gd = subprocess.run(["git", "-C", wt, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, check=True).stdout.strip()
    pf = os.path.join(gd, "claude", "pending-answers.jsonl")
    rows = []
    if os.path.exists(pf):
        for ln in open(pf):
            if ln.strip():
                rows.append(json.loads(ln))
    print(len(rows))
    for r in rows:
        print("wait %s %s" % (r["item"], r["rel"]))
    sys.stderr.write("no queue home here (wharf-runs/queue-repo)\n")
    sys.exit(4)
if sub == "apply":
    wt = os.getcwd()
    gd = subprocess.run(["git", "-C", wt, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, check=True).stdout.strip()
    pf = os.path.join(gd, "claude", "pending-answers.jsonl")
    rows = [json.loads(ln) for ln in open(pf) if ln.strip()] if os.path.exists(pf) else []
    out = []
    for r in rows:
        rel, item = r["rel"], r["item"]
        os.makedirs(os.path.dirname(os.path.join(wt, rel)), exist_ok=True)
        with open(os.path.join(wt, rel), "a") as fh:
            fh.write("\n## %s\n\nAnswer: %s\n" % (item, r["line"]))
        subprocess.run(["git", "-C", wt, "add", rel], check=True)
        subprocess.run(["git", "-C", wt, "commit", "-q", "--only", "-m", "Answer: %s %s" % (rel, item),
                        "-m", "Ask-Answered: %s#%s" % (rel, item), "--", rel], check=True)
        sha = subprocess.run(["git", "-C", wt, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        out.append({"item": item, "rel": rel, "status": "applied", "commit": sha})
    if os.path.exists(pf):
        os.remove(pf)
    for row in out:
        print(json.dumps(row))
    sys.exit(0)
sys.exit(0)
EOF
chmod +x "$T/s9-ask"
next_tip "s9: direct typed finish with real answerapply.py"
git -C "$R" send-pack "$T/origin.git" "$BR:refs/heads/$BR" >/dev/null 2>&1
mkdir -p "$GD/claude"
printf '{"rel":"docs/memo.md","item":"D1","line":"A","from":"owner"}\n' > "$GD/claude/pending-answers.jsonl"
PRE=$(git -C "$W" rev-parse HEAD)
# Under APPLY_MIN_TYPED (24 - 6 = 18 < 23): refuses naming D1 docs/memo.md without moving HEAD
rc=0
AUTOFINISH_ASK="$T/s9-ask" AUTOFINISH_SEND_BUDGET=24 STUB_REPLY="$T/stop.txt" af --by typed > "$T/out" 2> "$T/err" || rc=$?
check "$rc" "3" "direct typed /finish under APPLY_MIN_TYPED with waiting row: refused (exit 3)"
has "$T/err" "D1 docs/memo.md" "  names the waiting row"
has "$T/err" "23 s" "  names APPLY_MIN_TYPED"
check "$(git -C "$W" rev-parse HEAD)" "$PRE" "  HEAD untouched"
# Full typed budget (40 - 6 = 34 >= 23): applies via real answerapply.py, pushes, starts finish at new tip
rc=0
AUTOFINISH_ASK="$T/s9-ask" AUTOFINISH_SEND_BUDGET=40 STUB_REPLY="$T/stop.txt" af --by typed > "$T/out" 2> "$T/err" || rc=$?
check "$rc" "0" "direct typed /finish with >= APPLY_MIN_TYPED: applies via real answerapply.py and starts (exit 0)"
has "$T/out" "the stored answers are on the branch at" "  says answers applied before finish"
has "$T/out" "started: /finish $BR" "  and starts /finish"
NEW_TIP=$(git -C "$W" rev-parse HEAD)
check "$(git -C "$W" rev-parse HEAD^)" "$PRE" "  committed answer on top of previous tip"
check "$(git -C "$R" ls-remote origin "refs/heads/$BR" | cut -f1)" "$NEW_TIP" "  pushed to origin"
check "$(field tip)" "$NEW_TIP" "  autofinish.json records the applied tip"
has "$W/docs/memo.md" "Answer: A" "  worktree fast-forwarded with the answer"
ended
# Now prev is stopped at G4 on NEW_TIP; a new pending row lifts the same-tip refusal and applies via real answerapply.py
printf '{"rel":"docs/memo.md","item":"D2","line":"B","from":"owner"}\n' > "$GD/claude/pending-answers.jsonl"
rc=0
AUTOFINISH_ASK="$T/s9-ask" AUTOFINISH_SEND_BUDGET=40 STUB_REPLY="$T/stop.txt" af --by typed > "$T/out" 2> "$T/err" || rc=$?
check "$rc" "0" "stopped tip with new waiting row: lifts same-tip refusal, applies D2 and starts (exit 0)"
has "$T/out" "the stored answers are on the branch at" "  applied D2 before start"
check "$(git -C "$W" rev-parse HEAD^)" "$NEW_TIP" "  committed D2 on top of stopped tip"
has "$W/docs/memo.md" "Answer: B" "  D2 answer written into doc"
ended
rm -f "$GD/claude/pending-answers.jsonl" "$GD/claude/answers-dropped.jsonl"

# ev26-guest-merge: `"merge": "theirs"` holds landing() for every `by` value and refuses --merge
cat > "$T/guest_afr.py" <<'PY'
import importlib.machinery, importlib.util, json, os, subprocess, sys
from pathlib import Path

afr_path, tmp = sys.argv[1], Path(sys.argv[2])
_spec = importlib.util.spec_from_loader("afr_guest", importlib.machinery.SourceFileLoader("afr_guest", afr_path))
m = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(m)
d = tmp / "guest-afr"
wt = tmp / "guest-afr-wt"
d.mkdir()
env = {**os.environ, "GIT_CONFIG_GLOBAL": str(tmp / "guest-gitconfig"), "GIT_CONFIG_NOSYSTEM": "1"}
(tmp / "guest-gitconfig").write_text("[user]\nname = test\nemail = t@t\n[init]\ndefaultBranch = main\n")
def g(*a, cwd=None):
    subprocess.run(["git", "-C", str(cwd or d), *a], check=True, capture_output=True, text=True, env=env)
g("init", "-q")
(d / "a.txt").write_text("1\n")
g("add", "a.txt"); g("commit", "-q", "-m", "Init")
g("remote", "add", "origin", "https://github.com/other-team/guest-repo.git")
g("worktree", "add", "-q", str(wt), "-b", "claude/box/2026-12-27-guest")
(wt / "a.txt").write_text("2\n")
g("add", "a.txt", cwd=wt); g("commit", "-q", "-m", "Work", cwd=wt)
reg = tmp / "guest-afr-repos.json"
reg.write_text(json.dumps({"repos": {"guest": {"github": "Other-Team/Guest-Repo", "merge": "theirs"}}}))
os.environ["CLAUDE_REPOS_JSON"] = str(reg)
t = m.Tree(str(wt))
for by in ("handed", "typed", "override", "board", "yolo", "dnd", "ship", "brief", "lander", "sweep", "chain"):
    hold, mode, eff = m.landing(t, by, "C")
    assert hold and "merging is theirs" in hold and mode is None and eff is None, (by, hold, mode, eff)
# a held stop's report is not posted on the other team's pull request
m.post_comment = lambda *a, **k: (_ for _ in ()).throw(AssertionError("posted"))
m.common.find_pr = lambda *a, **k: {"number": 12}   # the record still names it
assert m.comment(t, {"session": "s"}, "stopped", "held", ["x"]) == (12, "no comment: another team's repo gets no run report")
assert m.merge_refusal(t, False) is None   # a start that asks no merge goes on, to the ready PR
# --merge is refused (exit 2) even for an attended caller
att_env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED")}
att_env["CLAUDE_REPOS_JSON"] = str(reg)
r = subprocess.run([sys.executable, afr_path, str(wt), "--by", "typed", "--merge", "--dry"],
                   capture_output=True, text=True, env=att_env)
assert r.returncode == 2 and "--merge refused" in r.stderr and "merging is theirs" in r.stderr, (r.returncode, r.stderr)
# Ordinary repo (without merge: theirs): typed and override are not held
reg.write_text(json.dumps({"repos": {"guest": {"github": "Other-Team/Guest-Repo"}}}))
for by in ("typed", "override"):
    hold, _, _ = m.landing(t, by, "C")
    assert hold is None, (by, hold)
# insteadOf alias, scp :/, multi-URL origin (first URL wins), and insteadOf rewrite onto guest repo all hold
reg.write_text(json.dumps({"repos": {"guest": {"github": "Other-Team/Guest-Repo", "merge": "theirs"}}}))
g("config", "url.https://github.com/.insteadOf", "gh-alias:")
g("config", "remote.origin.url", "gh-alias:other-team/guest-repo.git")
hold, _, _ = m.landing(t, "typed", "C")
assert hold and "merging is theirs" in hold, hold
g("config", "remote.origin.url", "git@" + "github.com:/other-team/guest-repo.git")
hold, _, _ = m.landing(t, "typed", "C")
assert hold and "merging is theirs" in hold, hold
g("config", "--replace-all", "remote.origin.url", "https://github.com/other-team/guest-repo.git")
g("config", "--add", "remote.origin.url", "https://github.com/our-org/ordinary.git")
hold, _, _ = m.landing(t, "typed", "C")
assert hold and "merging is theirs" in hold, hold
g("config", "--replace-all", "remote.origin.url", "https://github.com/our-org/ordinary.git")
g("config", "url.https://github.com/other-team/guest-repo.git.insteadOf", "https://github.com/our-org/ordinary.git")
hold, _, _ = m.landing(t, "typed", "C")
assert hold and "merging is theirs" in hold, hold
reg.write_text("{torn")
g("config", "--unset-all", "url.https://github.com/other-team/guest-repo.git.insteadOf")
g("config", "--replace-all", "remote.origin.url", "/tmp/not-github.git")
hold, _, _ = m.landing(t, "typed", "C")
assert hold and str(reg) in hold, hold
# no road writes there while whose repo it is cannot be told, and a claimed --merge finish goes back to the queue
g("config", "--replace-all", "remote.origin.url", "https://github.com/our-org/ordinary.git")
n, said = m.comment(t, {"session": "s"}, "stopped", "held", ["x"])
assert n == 12 and str(reg) in said, (n, said)
for merge in (True, False):   # a handed start too: the hold it would record is carried by every relaunch
    no = m.merge_refusal(t, merge)
    assert no.rc == 3 and no.store_unread and str(reg) in no, (merge, no, no.rc)
r = subprocess.run([sys.executable, afr_path, str(wt), "--by", "typed"], capture_output=True, text=True, env=att_env)
assert r.returncode == 3 and str(reg) in r.stderr, (r.returncode, r.stderr)
reg.write_text(json.dumps({"repos": {"guest": {"github": "Other-Team/Guest-Repo", "merge": "theirs"}}}))
assert m.merge_refusal(t) is None
g("config", "--replace-all", "remote.origin.url", "https://github.com/other-team/guest-repo.git")
no = m.merge_refusal(t)
assert no.rc == 2 and not no.store_unread, (no, no.rc)
print("guest_afr ok")
PY
check "$(python3 "$T/guest_afr.py" "$B/autofinish-run" "$T" 2>&1 | tail -1)" "guest_afr ok" \
  "autofinish-run: merge: theirs holds landing() for every by (handed, typed, override, board…) and refuses --merge"
echo "== answer-road-redo S10: applied answers that leave build work go to a build step, never to a finish"
cat > "$T/s10-dispatch" <<EOF
#!/bin/bash
case " \$* " in *" --resume-entry "*) ;; *) exec "$B/dispatch" "\$@";; esac
echo "\$*" >> "$T/s10.calls"; env | grep -E '^(DISPATCH_|RUN_SEED_)' >> "$T/s10.env"
echo "\${S10_SAID:-dispatch: resumed}" >&2; exit "\${S10_RC:-0}"
EOF
chmod +x "$T/s10-dispatch"
OWED="$GD/claude/answers-build.json"
s10row() { printf '{"rel":"%s","item":"D1","line":"A","from":"owner"}\n' "$1" > "$GD/claude/pending-answers.jsonl"; }
s10() {   # one typed start with room to apply; its exit in $rc
  : > "$T/s10.calls"; : > "$T/s10.env"; rc=0
  AUTOFINISH_DISPATCH="$T/s10-dispatch" AUTOFINISH_ASK="$T/s9-ask" AUTOFINISH_SEND_BUDGET=60 DISPATCH_PARENT=me RUN_SEED_X=1 \
    STUB_REPLY="$T/stop.txt" af --by typed > "$T/out" 2> "$T/err" || rc=$?
}
s10tip() { next_tip "$1"; git -C "$R" send-pack "$T/origin.git" "$BR:refs/heads/$BR" >/dev/null 2>&1; }
BRIEF10="docs/handoff/${BR##*/}.md"
s10tip "s10: the brief's own question"; s10row "$BRIEF10"; WAS=$(field session); s10
check "$rc" "0" "an answer to the dispatch brief's question: exit 0, handed on"
has "$T/out" "held: a build step of $BR is queued, the applied answers leaving build work (an answer to the build's own question: D1 $BRIEF10)" "  said as held, which cold_prompt blocks on"
has "$T/s10.calls" "$BR --repo $R --resume-entry --answer-build" "  put through dispatch's one resume road"
check "$(cat "$T/s10.env")" "" "  with none of the caller's own dispatch words"
hasnt "$T/out" "started:" "  no finish started"
check "$(field session)" "$WAS" "  and no run recorded"
check "$(git -C "$R" ls-remote origin "refs/heads/$BR" | cut -f1)" "$(git -C "$W" rev-parse HEAD)" "  the answer pushed first"
check "$([ -f "$LOCK" ] && echo kept || echo gone) $([ -f "$OWED" ] && echo owed || echo settled)" "gone settled" "  the lock given back, nothing owed"
s10tip "s10: the put refused for now"; s10row "$BRIEF10"; S10_RC=4 S10_SAID="refused for now: the store did not answer" s10
check "$rc" "6" "the put refused for now: refused as the origin gate is, so no /finish runs in the tab"
has "$T/err" "its build step was not queued (refused for now: the store did not answer): the next start puts it again" "  said"
check "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["tip"])' "$OWED")" "$(git -C "$W" rev-parse HEAD)" "  owed at the applied tip"
s10
check "$rc $(grep -c -- --answer-build "$T/s10.calls") $([ -f "$OWED" ] && echo owed || echo settled)" "0 1 settled" "  the next start, no row left: put again, and settled"
s10tip "s10: refused for good"; s10row "$BRIEF10"; S10_RC=7 S10_SAID="no record of a build" s10; ended
check "$rc $([ -f "$OWED" ] && echo owed || echo settled)" "0 settled" "refused for good: nothing owed, no start blocked for ever"
has "$T/out" "refused for good (no record of a build): the finish goes on" "  said"
has "$T/out" "started: /finish $BR" "  and the finish starts"
echo '{"tip": "0000000", "why": "old"}' > "$OWED"; s10tip "s10: owed at another tip"; s10; ended
check "$rc $([ -f "$OWED" ] && echo owed || echo gone) $(wc -l < "$T/s10.calls" | tr -d ' ')" "0 gone 0" "one owed at another tip is dropped, nothing put"
s10tip "s10: a stop doc"; mkdir -p "$W/docs/handoff"; printf '# a stop\n\nStop-Doc: yes\n' > "$W/$BRIEF10"
git -C "$W" add "$BRIEF10"; git -C "$W" commit -qm "the stop doc"; git -C "$R" send-pack "$T/origin.git" "$BR:refs/heads/$BR" >/dev/null 2>&1
s10row "$BRIEF10"; s10; ended
check "$rc $(wc -l < "$T/s10.calls" | tr -d ' ')" "0 0" "an owner stop's doc: its answer is the finish's to record, no build step"
has "$T/out" "started: /finish $BR" "  the finish starts"
rm -f "$GD/claude/pending-answers.jsonl" "$GD/claude/answers-dropped.jsonl" "$OWED"

[ "$fails" = 0 ] && echo "all ok" || { echo "$fails FAILED"; exit 1; }

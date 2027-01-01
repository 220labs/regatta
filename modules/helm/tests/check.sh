#!/usr/bin/env bash
# helm's check: the no-peer cases and the schema (peers.sh, a scratch checkout of the core and
# helm alone), the two hooks as wired (hooks.sh), then the two suites B12 moved in — test_ask.sh (ask, asklib, surfaces) and
# test_helm.sh (helm, helmlib, helm_render, stalls, stalls_tick), each under the old names and the
# new (rename S5). Every suite runs on its own config dir (tests/config_fixture.sh: a synthetic
# owner, people and hosts) and finds its peers in modules/*/, so none needs an overlay checkout
# (the scrub, 2026-10-22). A core that refuses to load fails. Beside them, the VS Code extension
# (vscode/: `npm ci && npm run check` compiles, tests and packages it; regatta-vscode, 2026-11-02),
# which needs Node 22+, npm and the npm registry, and fails, never skips, without them. It builds in
# a copy in its own temp dir, never in the tree: node_modules there (130 MB, 9,000 files) would be
# copied by peers.sh and walked by the core's check and the scoped check's scope (round-1 review).
#   bash modules/helm/tests/check.sh
#   bash modules/helm/tests/check.sh --list-shards     (the partition, nothing run)
#   bash modules/helm/tests/check.sh --shard NAME      (one group: a Linux job's)
#   HELM_CHECK_JOBS=1 bash …                           (one side part after another, unset: min(8, cgroup CPU quota))
# Shards (suite-cap-split, 2026-12-03): the whole suite ran 22.7 min (median) on the fastest Linux runner and past
# the 40-minute step on the slower ones, so check-linux runs it as one job per shard (`helm-<shard>` ids, .github/ci/
# share.sh reads --list-shards), as wharf-runs' shards do; a plain run is every part, as before. Within a run the
# serial parts go first, in their order, then the side-by-side ones together. Every suite here passes on Linux.
# test_ask runs its whole narrative twice, under the old names and the new (rename S5), one after the other: its two
# halves are shards of their own, `test_ask:old` and `test_ask:new` (HELM_NAMES, which the suite reads), so neither
# job waits on both. A plain run still runs test_ask whole, both halves. test_helm's two passes each consume
# a worker slot, in its ships shard and in a plain run, rather than forking inside one slot.
set -u
D="$(cd "$(dirname "$0")" && pwd)"
M="$(cd "$D/.." && pwd)"
rc=0
# The board's own backlog build is a detached `helm backlog --json` that outlives a case and races its cleanup
# (board-pass-load's review): off in every part; test_backlog.py's cases of that road clear it themselves.
export PLAN_NO_BACKLOG=1
# the daily report's detached job (day_brief.py) asks a model and outlives a case alike
export HELM_DAY_JOB=0
# the parts: SERIAL one after another, each a file under tests/ named whole (build-review's covers reads a suite as
# run here by its file's name); SIDE together, each a tests/<part>.sh (vscode: the extension's build, below)
SERIAL="peers.sh hooks.sh landing.sh test_feedback.sh test_vendor_records.sh test_main_check.sh test_lander_tick.sh test_stuck.sh test_backlog.py test_backlog_course.py test_backlog_start.py test_backlog_bugs.py test_board_inbox.py test_board_input.py test_board_room.py test_board_proof.py test_board_publish.py test_board_seen.py backlog_proof.js test_issues.py test_issues_writer.py test_issues_ships.py test_bug_writer.py test_skipper_token.py test_skipper_wake.py test_comms_cards.py test_day_report.py test_scope_days.py test_doc_pages.py test_doc_watch.py test_tug_score.py test_tug.py test_orphans.py vsce_pin.py"
SIDE="test_ask test_helm test_board test_engine test_charter test_answer test_digest test_scope_doc test_apply_rows test_day_figures vscode"
SHARDS="ask-old ask-new ships rest"
shard_parts() {
  case "$1" in
    ask-old) echo "test_ask:old" ;;
    ask-new) echo "test_ask:new" ;;
    ships) echo "test_helm:old test_helm:new" ;;
    rest) echo "$SERIAL test_board test_engine test_charter test_answer test_digest test_scope_doc test_apply_rows test_day_figures vscode" ;;
    *) return 2 ;;
  esac
}
# every part in exactly one shard (a side part's two name halves, `<part>:old` and `<part>:new`, count as the part once),
# and no shard naming a part this script does not run: a misspelt or a new part fails here, before a Linux job could
# leave it out unseen
listed=""; for sh in $SHARDS; do
  got=$(shard_parts "$sh") || { echo "FAIL shard partition: $sh names no group"; exit 2; }; listed="$listed $got"; done
whole=""
for p in $listed; do
  case "$p" in
    *:old|*:new)
      b="${p%:*}"; other="$b:old"; [ "$p" != "$other" ] || other="$b:new"
      case " $SIDE " in *" $b "*) ;; *) echo "FAIL shard partition: $p halves $b, no side-by-side part"; exit 2 ;; esac
      case " $listed " in *" $other "*) ;; *) echo "FAIL shard partition: $p without $other"; exit 2 ;; esac
      [ "$(printf '%s\n' $listed | grep -cxF -- "$p")" = 1 ] || { echo "FAIL shard partition: $p is in more than one shard"; exit 2; }
      [ "${p#*:}" = new ] || whole="$whole $b" ;;
    *:*) echo "FAIL shard partition: $p names no half (old or new)"; exit 2 ;;
    *) whole="$whole $p" ;;
  esac
done
for p in $SERIAL $SIDE $whole; do
  n=0; for q in $whole; do [ "$q" != "$p" ] || n=$((n + 1)); done
  case " $SERIAL $SIDE " in *" $p "*) ;; *) n=0 ;; esac
  [ "$n" = 1 ] || { echo "FAIL shard partition: $p is in $n shards"; exit 2; }
done
PARTS="$SERIAL $SIDE"
case "$#:${1:-}" in
  0:) ;;
  1:--list-shards) for sh in $SHARDS; do printf '%s\t%s\n' "$sh" "$(shard_parts "$sh")"; done; exit 0 ;;
  2:--shard) PARTS="$(shard_parts "$2")" || { echo "FAIL unknown shard: $2"; exit 2; } ;;
  *) echo "usage: $0 [--list-shards | --shard NAME]" >&2; exit 2 ;;
esac
_SL="$D/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$M/lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "helm's check" "$0" ${1+"$@"} || exit 2
want() { case " $PARTS " in *" $1 "*) return 0 ;; esac; return 1; }
jobs="${HELM_CHECK_JOBS:-}"
if [ -z "$jobs" ]; then
  jobs=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import cgroup; print(cgroup.pool_jobs(8))' "$M/lib" 2>/dev/null || echo 8)
fi
# a leading zero or five digits refused too: `[ n -lt 00 ]` is never true and a 20-digit count is no integer to `[`, and
# either left the side loop below spinning (round 1 of the fix round's review)
case "$jobs" in ''|*[!0-9]*|0*|?????*) echo "FAIL HELM_CHECK_JOBS must be a whole number from 1 to 9999, got [$jobs]"; exit 2;; esac
python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import common' "$M/lib" \
  || { echo "FAIL: the core does not load here (its line above)"; rc=1; }
# Full Google Chrome dies on a Mac builder login with no display session (renderrelay's note): fall back to render_shell.
if [ -z "${KEEL_CHROME:-}" ] && [ "$(uname -s)" = Darwin ] && [ -f "$M/../keel/bin/keel" ]; then
  kc=$(python3 -c 'import importlib.machinery as M, importlib.util as U, subprocess, sys
s = U.spec_from_loader("m", M.SourceFileLoader("m", sys.argv[1])); m = U.module_from_spec(s); s.loader.exec_module(m); c = m.chrome_path(); ok = not c
try: ok = ok or b"</html>" in subprocess.run([c, "--headless=new", "--disable-gpu", "--no-first-run", "--use-mock-keychain", "--dump-dom", "about:blank"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30).stdout
except (OSError, subprocess.TimeoutExpired): pass
print("" if ok else (m.render_shell() or "/nonexistent/no-chrome"))' "$M/../keel/bin/keel" 2>/dev/null) && [ -n "$kc" ] && export KEEL_CHROME="$kc"
fi
# a serial part's label: the list drives the run, so a part in SERIAL runs (or fails here, with no label), and no
# part runs that SERIAL lacks (round-1 review: a call line beside the list could leave a new part out of every shard)
label() {
  case "$1" in
    peers.sh) echo peers ;;
    hooks.sh) echo hooks ;;
    landing.sh) echo "landing cards" ;;
    test_feedback.sh) echo "feedback intake" ;;
    test_vendor_records.sh) echo "vendor records" ;;
    test_main_check.sh) echo "main check" ;;
    test_lander_tick.sh) echo "lander tick" ;;   # stuck-ships S3: the tick's lander roads
    test_stuck.sh) echo "stuck ships" ;;
    test_backlog.py) echo backlog ;;
    test_backlog_course.py) echo "backlog course" ;;
    test_backlog_start.py) echo "backlog start" ;;
    test_backlog_bugs.py) echo "bug line" ;;
    test_board_inbox.py) echo "board inbox" ;;   # idea-start S3: the inbox, and a drain over a torn board file
    test_board_input.py) echo "board input" ;;   # idea-start S21: checked signed append, bounded log snapshots and envelope classifier
    test_board_room.py) echo "board room" ;;   # idea-start S22, S31: the room's unbroken run, the losses and resets two reads show, and the binding
    test_board_proof.py) echo "board proof" ;;   # idea-start S26: local drain proof, missing-proof matrix and child validation
    test_board_publish.py) echo "board publishers" ;;
    test_board_seen.py) echo "board seen" ;;   # owner-time: how long the board was on screen
    backlog_proof.js) echo "backlog proof" ;;
    test_issues.py) echo issues ;;
    test_issues_writer.py) echo "issues writer" ;;
    test_issues_ships.py) echo "issues ships" ;;   # queue-issues S4: ships, blocked-by and the Project
    test_bug_writer.py) echo "bug writer" ;;   # the issue loop S2: issue_open's quiet road, the outbox
    test_skipper_token.py) echo "skipper token" ;;
    test_skipper_wake.py) echo "skipper wake" ;;
    test_comms_cards.py) echo "comms draft cards" ;;
    test_day_report.py) echo "day report" ;;   # the daily report: landings by ship, the summary and its job
    test_scope_days.py) echo "scope day report" ;;   # scope-console S9: a confidential scope's own daily report, and its fences
    test_doc_pages.py) echo "doc pages" ;;   # helm-course-links: a card links the doc's page, whichever host deployed it
    test_doc_watch.py) echo "doc watch" ;;   # confidential-doc-watch: confidential pages open beyond their Team
    test_tug_score.py) echo "tug score" ;;   # queue-root-cause S28: the tug's dry week against the ledger
    test_tug.py) echo "tug, dry" ;;   # queue-root-cause S2: the pass, its log and the week's report
    test_orphans.py) echo "held orphans" ;;   # held-orphans-steps S1: the read rule, `helm orphans`
    vsce_pin.py) echo "vsce pin" ;;   # marketplace.yml's hand-named vsce held to the extension's lock
    *) return 1 ;;
  esac
}
for p in $SERIAL; do
  want "$p" || continue
  l="$(label "$p")" || { echo "FAIL $p: a serial part with no label in check.sh"; rc=1; continue; }
  echo "== $l"
  # by the extension word, never an `*.<ext>` pattern, which covers would read as running every such file
  case "${p##*.}" in
    py) python3 -B "$D/$p" ;;
    js) node "$D/$p" ;;
    *) bash "$D/$p" ;;
  esac || rc=1
done
# test_ask, test_helm, test_board, test_engine, test_charter, test_answer, test_digest, test_scope_doc, test_apply_rows and the extension share nothing (each its own mktemp dir; the suites their own config dir
# and HOME, the extension npm's cache in the caller's HOME): side by side,
# each printed whole in this order once it ends (suite-time, 2026-10-23)
O=$(mktemp -d); pids=(); running=()   # pids: start order, for wait and print; running: the pool's
# cut short (Ctrl-C, check's TERM, CI's timeout): the suites are ended too — background jobs ignore
# SIGINT — and what each printed so far is shown, not deleted unseen with $O (landing review)
# each job's children too (the extension's npm, tsc, vsce), by parent pid, never a -f pattern (AGENTS.md Traps)
halt() { for p in ${running[@]+"${running[@]}"}; do pkill -TERM -P "$p" 2>/dev/null; done
  kill ${running[@]+"${running[@]}"} 2>/dev/null
  for f in "$O"/*; do [ -f "$f" ] && [ -s "$f" ] && { echo "== $(basename "$f") (cut short)"; cat "$f"; }; done; exit "$1"; }
trap 'rm -rf "$O"' EXIT; trap 'halt 130' INT; trap 'halt 143' TERM
vscode() {
  set -o pipefail   # a failing tar -c is the copy failing, not hidden by tar -x (this job's subshell only)
  command -v npm >/dev/null || { echo "FAIL: npm is not on PATH; the extension needs Node 22+ and npm"; return 1; }
  node -e 'process.exit(Number(+process.versions.node.split(".")[0] < 22))' \
    || { echo "FAIL: the extension's build needs Node 22+ (vsce 4); found $(node --version)"; return 1; }
  # a build of the tree's own (a hand `npm ci` there) stays out of the copy; no dependency's install
  # script runs as this login (vsce-sign's postinstall: packaging signs nothing)
  mkdir "$O/vscode-build" && tar -C "$M/vscode" --exclude=./node_modules --exclude=./out --exclude='*.vsix' -cf - . \
    | tar -C "$O/vscode-build" -xf - && cd "$O/vscode-build" && npm ci --no-audit --no-fund --ignore-scripts && npm run check
}
# this run's side parts in SIDE's order, a name half (`test_ask:old`) in its part's place, at most $jobs at once
side=""
for s in $SIDE; do for p in $PARTS; do
  case "$p" in
    "$s")
      if [ "$s" = test_helm ]; then side="$side $s:old $s:new"; else side="$side $p"; fi ;;
    "$s:old"|"$s:new") side="$side $p" ;;
  esac
done; done
for s in $side; do
  while :; do
    # a slot is read from the parts still running, pruned once seen ended, as lighthouse's pool does: a pid kept after
    # its part ended could be handed to another process and hold the slot (the fix round's second review)
    live=()
    for p in ${running[@]+"${running[@]}"}; do kill -0 "$p" 2>/dev/null && live+=("$p"); done
    running=(${live[@]+"${live[@]}"})
    [ "${#running[@]}" -lt "$jobs" ] && break
    sleep 0.1
  done
  case "$s" in
    vscode) vscode > "$O/vscode" 2>&1 & pids+=($!); running+=($!) ;;
    *:*) HELM_NAMES="${s#*:}" bash "$D/${s%%:*}.sh" > "$O/$s" 2>&1 & pids+=($!); running+=($!) ;;
    *) bash "$D/$s.sh" > "$O/$s" 2>&1 & pids+=($!); running+=($!) ;;
  esac
done
i=0
for s in $side; do
  wait "${pids[$i]}" || rc=1; i=$((i+1))
  echo "== $s"; cat "$O/$s"; rm -f "$O/$s"
done
exit $rc

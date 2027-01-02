#!/usr/bin/env bash
# lighthouse's check: every suite beside this file, each in scratch dirs it makes itself (HOME
# moved, REGATTA_CONFIG pinned), no network. A suite that needs a Mac (zsh, launchd, BSD tools)
# skips itself elsewhere with one printed line, so CI on ubuntu runs the rest.
#   bash modules/lighthouse/tests/check.sh
#   LIGHTHOUSE_CHECK_JOBS=1 bash …   (one after another, as before ci-parallel: to bisect a flake)
# Suites side by side (ci-parallel, 2026-11-22): one after another they were 893 s on a Linux runner, account
# alone 381 of it (check-linux run 44993791630), so LIGHTHOUSE_CHECK_JOBS suites (unset: min(6, cgroup
# CPU quota), R16) run at once, longest first, each to its own log, printed whole in name order once all have ended. No suite writes a
# fixed path another reads (each mktemps its own; the /tmp strings in hooks.sh and parity.sh are text fed to a
# guard). The suites stay in this script's process group, and a signal stops each one's whole tree.
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "lighthouse's check" "$0" ${1+"$@"} || exit 2
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
jobs="${LIGHTHOUSE_CHECK_JOBS:-}"
if [ -z "$jobs" ]; then
  jobs=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import cgroup; print(cgroup.pool_jobs(6))' "$D/../lib" 2>/dev/null || echo 6)
fi
case "$jobs" in ''|*[!0-9]*|0) echo "FAIL LIGHTHOUSE_CHECK_JOBS must be a whole number of 1 or more, got [$jobs]"; exit 2;; esac
suites=()
for s in "$D"/*.sh; do
  # dev.sh is beacon's opt-in smoke under wrangler dev: it downloads wrangler, so never here
  case "$(basename "$s")" in check.sh|dev.sh) continue;; esac
  suites+=("$(basename "$s" .sh)")
done
logs=$(mktemp -d "${TMPDIR:-/tmp}/lighthouse-check.XXXXXX")
trap 'rm -rf "$logs"' EXIT
# the longest first, so the slowest is never started last (seconds on the Linux runner above; the rest under 20)
order=""
for s in overlay account health hooks parity hosts ops reef; do
  case " ${suites[*]} " in *" $s "*) order="$order $s";; esac
done
for s in "${suites[@]}"; do case " $order " in *" $s "*) ;; *) order="$order $s";; esac; done
run_one() {   # <suite>: its log and its exit, in $logs
  bash "$D/$1.sh" > "$logs/$1.log" 2>&1
  echo $? > "$logs/$1.rc"
}
tree() {   # <pid>: it and every descendant, parents first
  local c
  echo "$1"
  for c in $(pgrep -P "$1" 2>/dev/null); do tree "$c"; done
}
pids=()
kill_tree() {   # <pid>: TERM it and every descendant; only a whole number above 1 ever reaches kill (`-1` is every process)
  local p list=()
  for p in $(tree "$1"); do case "$p" in ''|0*|1|*[!0-9]*) ;; *) list+=("$p");; esac; done
  [ "${#list[@]}" = 0 ] || kill -TERM "${list[@]}" 2>/dev/null
}
stop() {   # <exit code>: TERM every running suite's tree, show what each logged so far
  local p f
  for p in ${pids[@]+"${pids[@]}"}; do kill_tree "$p"; done
  for f in "$logs"/*.log; do [ -f "$f" ] && { echo "== $(basename "$f" .log) (interrupted)"; cat "$f"; }; done
  exit "$1"
}
# Each trap first ignores all three signals, which $(tree …)'s subshell inherits: bash 3.2 runs this trap in that subshell
# when a second signal lands as it starts, and the logs it prints became kill's arguments; a `-1` among their words
# signalled every process of the login (2026-12-22, traps-portable.md).
hush="trap '' INT TERM HUP"
trap "$hush; stop 130" INT; trap "$hush; stop 143" TERM; trap "$hush; stop 129" HUP
# a pool of $jobs: bash 3.2 has no `wait -n`, so a free slot is read from the running pids, a tenth of a second apart
for s in $order; do
  while :; do
    live=()
    for p in ${pids[@]+"${pids[@]}"}; do kill -0 "$p" 2>/dev/null && live+=("$p"); done
    pids=(${live[@]+"${live[@]}"})
    [ "${#pids[@]}" -lt "$jobs" ] && break
    sleep 0.1
  done
  run_one "$s" &
  pids+=($!)
done
for p in ${pids[@]+"${pids[@]}"}; do wait "$p"; done
# Each log is printed with cat, which stops at a full pipe left O_NONBLOCK (the CLI leaves CI's step pipe so):
# blocking again first, stderr cleared as fd 3 (wharf-runs' check.sh, docs/runner-interference-2026-11-02.md)
python3 -c 'import fcntl, os; [fcntl.fcntl(f, fcntl.F_SETFL, fcntl.fcntl(f, fcntl.F_GETFL) & ~os.O_NONBLOCK) for f in (1, 3)]' 3>&2 2>/dev/null
for s in "${suites[@]}"; do
  echo "== $s"
  cat "$logs/$s.log" 2>/dev/null
  r=$(cat "$logs/$s.rc" 2>/dev/null || echo missing)
  [ "$r" = 0 ] || { echo "  FAIL $s exited $r"; rc=1; }
done
# beacon's Worker against stubs: node --test, with node:sqlite (Node 22.13 or later) standing in
# for the Durable Object's storage. beacon is off the allowlist until listed, so the public twin has
# this file but not the suite: absent, it is skipped; present, Node is required.
if [ -f "$D/worker.test.mjs" ]; then
  echo "== worker"
  if ! command -v node >/dev/null 2>&1 || ! node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=13)?0:1)'; then
    echo "beacon's Worker suite needs Node 22.13 or later; found $(node --version 2>/dev/null || echo none)"
    rc=1
  else
    node --test --no-warnings=ExperimentalWarning "$D/worker.test.mjs" || rc=1
  fi
fi
# deadman's Worker against stubs (its Durable Object on node:sqlite, a stub GitHub and Resend):
# node --test, Node 22.13 or later as beacon's. Off the allowlist until listed, as beacon: absent, skipped;
# present, Node is required.
if [ -f "$D/deadman.test.mjs" ]; then
  echo "== deadman worker"
  if ! command -v node >/dev/null 2>&1 || ! node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22||(a===22&&b>=13)?0:1)'; then
    echo "deadman's Worker suite needs Node 22.13 or later; found $(node --version 2>/dev/null || echo none)"
    rc=1
  else
    node --test --no-warnings=ExperimentalWarning "$D/deadman.test.mjs" || rc=1
  fi
fi
exit $rc

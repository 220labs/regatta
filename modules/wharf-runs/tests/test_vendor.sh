#!/usr/bin/env bash
# Scratch HOME, local git origins, and vendor stand-ins that validate real CLI
# flags. Never starts a real vendor, Claude, launchd, or a network connection.
set -eu
B="$(cd "$(dirname "$0")/../bin" && pwd)"
# in /tmp, never the login's busy $TMPDIR: the Codex fence walks a temp root that holds HOME or the checkout, a row
# per entry, and the runner's ran past the argument limit (Errno 7, the reconcile's macOS check; test_harness's T too)
# inside a Codex run the fence refuses /tmp: the run's own TMPDIR then, a small folder; a named root never falls back
# u+rwx before rm: a slice cut mid-case skips its cleanups, and a fixture's mode-000 folder (the Antigravity
# fixture's owner-home) then fails rm and stays in a persistent runner's /tmp (job 151801629385, 2026-12-14)
# On a Linux CI runner that keeps its work dir in RAM (wharf's `work=` host policy), the job's own temp folder, not /tmp:
# the container's /tmp is on the node's 10 GB disk, which this suite's 167 to 254 MB a job filled (vendor-tmp-off-disk,
# 2026-12-23). The fence never walks it: it is no fence root, and the job's TMPDIR is its sibling $RUNNER_TEMP/tmp. Else: /tmp.
ram=""
if [ -z "${TEST_VENDOR_TMPDIR:-}" ] && [ "$(uname)" = Linux ] && [ "${RUNNER_ENVIRONMENT:-}" = self-hosted ] \
   && [ -d "${RUNNER_TEMP:-}" ] && [ "$(stat -f -c %T "$RUNNER_TEMP" 2>/dev/null)" = tmpfs ]; then
  ram=1; TEST_VENDOR_TMPDIR=$RUNNER_TEMP
fi
T=$(mktemp -d "${TEST_VENDOR_TMPDIR:-/tmp}/test-vendor.XXXXXX" 2>/dev/null || mktemp -d "${TEST_VENDOR_TMPDIR:-${TMPDIR:-/tmp}}/test-vendor.XXXXXX"); T=$(cd "$T" && pwd -P); trap 'chmod -R u+rwx "$T" 2>/dev/null || true; rm -rf "$T"' EXIT
cfg_own() { local c="${REGATTA_CONFIG:-}" t="${T:-}" r="${1-}" u h=; u=$(id -un 2>/dev/null); case "$u" in (""|*[!A-Za-z0-9._@-]*) ;; (*) eval "h=~$u";; esac; case "$h" in ("~"*) h=;; esac; if [ -n "$t" ] && [ "$t" != / ] && [ -d "$t" ] && case "$c" in ("$t"/?*) true;; (*) false;; esac && case "$c${r:+/$r}/" in (*/../*|*/./*|*//*) false;; (*) true;; esac && case "${h:+$h/.config/regatta/}" in ("$t"/*) false;; (*) true;; esac; then printf '%s\n' "$c${r:+/$r}"; return 0; fi; echo "cfg_own: refused ${r:-.}: REGATTA_CONFIG ${c:-(unset)} is not a dir of its own under the suite's T ${t:-(unset)}" >&2; echo /dev/null/refused; return 1; }
# the job log says where the scratch is (never in a TEST_VENDOR_LIST run, whose output is read)
[ -z "$ram" ] || [ -n "${TEST_VENDOR_LIST:-}" ] || df -PTh "$T"
: > "$T/started"
export HOME="$T/home" REGATTA_CONFIG="$T/config" CODEX_HOME="$T/codex"
export PYTHONPYCACHEPREFIX="$T/pycache"
[ -z "${TEST_VENDOR_LIST:-}" ] || WHARF_RUNS_CACHED_START=off   # a list starts no tool
. "$(cd "$(dirname "$0")" && pwd)/cached_start.sh"   # the tools a case starts: compiled once a run, not once a start
mkdir -p "$HOME" "$(cfg_own wharf-runs)"
# no detached `hosts sample` from a case's claim (dispatch-queue's sample_soon): it outlives its case and puts a
# hosts row reading the current protocol into a later case's queue home, which turns that case's ledger on, so a
# job-class `failed` parks the entry instead of removing it (issue [vendor-s7-pin-race]; config_fixture.sh writes the same for the other suites)
echo off > "$(cfg_own wharf-runs/hosts-sample)"
# TEST_VENDOR_PART=k/n selects a job before its workers take slices. The three Linux jobs keep
# vendor-1 and vendor-2 on subsets of their old halves. Only the last job runs the prelude.
# TEST_VENDOR_LIST=1 prints the ids each slice would run, and runs none: test_shards adds the parts up with it.
unset TEST_VENDOR_SLICE
OK=1; ON=1; judge=""
case "${TEST_VENDOR_PART:-}" in
  "") ;;
  *[!0-9/]*|*/*/*|/*|*/|0*|*/0*) echo "FAIL TEST_VENDOR_PART must be k/n with 1 <= k <= n, got [$TEST_VENDOR_PART]"; exit 2 ;;
  */*) OK=${TEST_VENDOR_PART%/*}; ON=${TEST_VENDOR_PART#*/}
    [ "$OK" -le "$ON" ] || { echo "FAIL TEST_VENDOR_PART must be k/n with 1 <= k <= n, got [$TEST_VENDOR_PART]"; exit 2; } ;;
  *) echo "FAIL TEST_VENDOR_PART must be k/n with 1 <= k <= n, got [$TEST_VENDOR_PART]"; exit 2 ;;
esac
if [ "$OK" = "$ON" ] && [ -z "${TEST_VENDOR_LIST:-}" ]; then
# builder-config-leak (2026-11-12): test_vendor.py run by itself, as a node's agy builder, took that login's live config
# dir from its caller, and VendorTests' setUpClass left its features `laptop:codex` and its only `codex`. Run so, with
# a live-looking dir outside its temp root, it now refuses before its first write and leaves the dir as it was.
L="$T/live"; mkdir -p "$L/wharf-runs"
printf 'node-x-antigravity:agy\n' > "$L/wharf-runs/features"; printf 'agy\n' > "$L/wharf-runs/only"
r=0; out=$(REGATTA_CONFIG="$L" HOME="$T/live-home" python3 "$(dirname "$0")/test_vendor.py" "$B" "$T/direct" 2>&1) || r=$?
got="$r|$(cat "$L/wharf-runs/features" "$L/wharf-runs/only" | tr '\n' ' ')|$(cd "$L" && find . -type f | sort | tr '\n' ' ')"
if [ "$got" != "2|node-x-antigravity:agy agy |./wharf-runs/features ./wharf-runs/only " ] || [ "${out#*refused — REGATTA_CONFIG=}" = "$out" ]; then
  echo "FAIL run by itself with a live config dir, test_vendor.py must refuse and write nothing: got [$got] $out"; exit 1
fi
echo "ok   run by itself with a live config dir outside its temp root: refused (exit 2), the dir as it was (builder-config-leak)"
judge=1
fi
# queue-no-eat S14: the merge run's judge (bin/remedy.py), a stand-in CLI behind the real writes wall. It took three
# minutes on one core before a slice began, so it runs beside them (wharf-runs-test-time, 2026-12-28)
judge_cases() { TMPDIR="$T" exec python3 "$(dirname "$0")/test_remedy.py" > "$T/remedy.out" 2>&1; }
judge_said() {   # <its exit>
  [ "$1" = 0 ] || { cat "$T/remedy.out"; echo "FAIL the merge judge's cases (tests/test_remedy.py)"; return 1; }
  echo "ok   the merge judge's cases (tests/test_remedy.py): $(grep -c ' \.\.\. ok$' "$T/remedy.out") passed"
}
# Workers (ci-parallel, 2026-11-22): the cases are bound by process and git work (one Python startup and a git push
# after another), so TEST_VENDOR_JOBS slices run at once, unset 6, or fewer where the cgroup's CPU quota is smaller (R16,
# ci-solid S2: each slice still starts processes, which a 3-CPU runner shares), slice k of n each (test_vendor.py's
# load_tests), each with a T, HOME, config dir and CODEX_HOME of its own, as the whole suite has. Named cases
# ("$@", a hand run's class or case) and TEST_VENDOR_JOBS=1 run in one process, as before. Each slice's lines stream
# as they come, prefixed `[k]`, so a cut shard (a step timeout's TERM, or a KILL) still shows how far each slice got
# (check.sh streams a lone lane for that: issue [runner-dispatch]; the landing review, 2026-11-22); a slice's exit
# is its `rc` file, and a slice without one (killed) fails.
# Which classes (test_vendor.py's load_tests): every class, on Linux too since vendor-linux (2026-11-22: VendorTests pins
# the Linux builder wall to a Mac's answer, its MAC_WALL_SITE); TEST_VENDOR_CLASSES / TEST_VENDOR_EXCLUDE narrow a run.
export TEST_VENDOR_EXCLUDE="${TEST_VENDOR_EXCLUDE-}" TEST_VENDOR_CLASSES="${TEST_VENDOR_CLASSES:-}"
jobs="${TEST_VENDOR_JOBS:-}"
if [ -z "$jobs" ]; then
  jobs=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import core_path; h = core_path.find_hooks(); h and sys.path.insert(0, h); import cgroup; print(cgroup.pool_jobs(6))' "$(dirname "$0")/../lib" 2>/dev/null || echo 6)
fi
if ! [[ "$jobs" =~ ^0*([1-9][0-9]*)$ ]]; then
  echo "FAIL TEST_VENDOR_JOBS must be a whole number of 1 or more, got [$jobs]"; exit 2
fi
jobs=${BASH_REMATCH[1]}   # decimal, without padding, including in each worker's k/n selector
if [ $# -gt 0 ] || [ "$jobs" = 1 ]; then
  if [ -n "$judge" ]; then r=0; (judge_cases) || r=$?; judge_said "$r" || exit 1; fi
  python3 "$(dirname "$0")/test_vendor.py" "$B" "$T" "$@"; exit $?
fi
pids=(); judge_pid=""   # the judge apart: once it was waited for, its pid may be another process's
# every slice's python (its pid file) and its printer: a TERM to the printer alone would leave the python running
stop() {
  for k in $(seq "$jobs"); do [ -s "$T/slice-$k/pid" ] && kill "$(cat "$T/slice-$k/pid")" 2>/dev/null; done || true
  kill ${pids[@]+"${pids[@]}"} $judge_pid 2>/dev/null || true; wait || true
  [ -z "$judge" ] || cat "$T/remedy.out" 2>/dev/null || true; exit "$1"
}
# a trapped signal waits for the foreground command, never for `wait` (AGENTS.md Traps): stop every slice, then go
trap 'stop 143' TERM
trap 'stop 130' INT
trap 'stop 129' HUP
D="$(cd "$(dirname "$0")" && pwd)"
[ -z "$judge" ] || { judge_cases & judge_pid=$!; }
for k in $(seq "$jobs"); do
  W="$T/slice-$k"; mkdir -p "$W"
  (
    T="$W"; export HOME="$W/home" REGATTA_CONFIG="$W/config" CODEX_HOME="$W/codex"   # the slices share $T/pycache, filled above: Python writes a cache file whole or not at all
    # Worker count depends on CPU quota. It must never change a job's membership.
    export TEST_VENDOR_SLICE="$k/$jobs"
    mkdir -p "$HOME" "$(cfg_own wharf-runs)"
    echo off > "$(cfg_own wharf-runs/hosts-sample)"   # as above, per slice
    rc=0; sh -c 'echo $$ > "$1/pid"; shift; exec "$@"' sh "$W" python3 "$D/test_vendor.py" "$B" "$W" 2>&1 || rc=$?
    echo "$rc" > "$W/rc"
  ) | if [ -n "${TEST_VENDOR_LIST:-}" ]; then
    # a list is read, not watched: macOS's sed -u writes a line in pieces, so six at once on one pipe join two ids
    exec sed "s/^/[$k] /" > "$W/list"
  else exec sed -u "s/^/[$k] /"; fi &
  pids+=($!)
done
r=0; failed=""; jr=0
if [ -n "$judge" ]; then wait "$judge_pid" || jr=$?; judge=""; judge_pid=""
  # red, it is slice 0 to ci_log.py, which reads a failed slice's lines apart from the rest
  if [ "$jr" = 0 ]; then judge_said 0; else r=1; failed=" 0"; judge_said "$jr" | sed 's/^/[0] /'; fi
fi
wait
[ -z "${TEST_VENDOR_LIST:-}" ] || for k in $(seq "$jobs"); do cat "$T/slice-$k/list"; done
for k in $(seq "$jobs"); do [ "$(cat "$T/slice-$k/rc" 2>/dev/null)" = 0 ] || { r=1; failed="$failed $k"; }; done
[ "$r" = 0 ] && echo "test_vendor: part $OK of $ON, $jobs slices, all passed" || echo "FAIL test_vendor: slice(s)$failed of $jobs failed (lines [k] above)"   # as ci_log.py reads it
# on a RAM runner, what the run cost: its scratch, the container's memory peak (tmpfs counts), and what is new on the
# root disk, read in a runner's container alone (podman's marker): on a host the walk would be over every login's files
if [ -n "$ram" ] && [ -z "${TEST_VENDOR_LIST:-}" ]; then
  root="?"
  [ ! -e /run/.containerenv ] || root=$(find / -xdev -type f -newer "$T/started" -printf '%b\n' 2>/dev/null | awk '{ n += $1 } END { printf "%d", n / 2048 }') || root="?"
  printf '  (test_vendor: scratch %s MiB at its end, memory.peak %s MiB, new on the root disk %s MiB)\n' "$(du -sm "$T" 2>/dev/null | cut -f1)" \
    "$(awk '{ printf "%d", $1 / 1048576 }' /sys/fs/cgroup/memory.peak 2>/dev/null || echo '?')" "$root"
fi
# a full disk fails every slice's cases at once, as test failures (four runners of one host, 2026-12-14 16:20:11 UTC,
# Errno 28 in one transcript only): name the free space, so the log says which it was
[ "$r" = 0 ] || df -Pk "$T" 2>/dev/null | awk 'NR == 2 { printf "  (test_vendor: %d MiB free on %s)\n", $4 / 1024, $6 }'
exit $r

#!/usr/bin/env bash
# wharf-runs' check: every tool's suite (the core's check compiles this module's Python).
# Scratch paths only; no Orca, no network, no real launchd (the launcher sentinel below fails the check on a call). A suite this checkout lacks is skipped
# with a line (a trimmed copy; every suite is public since the scrub, 2026-10-22).
#   bash modules/wharf-runs/tests/check.sh     (the suites in three lanes at once; timings in CHANGELOG)
#   WHARF_RUNS_CHECK_LANES=1 bash …            (one after another, as before 2026-10-27: to bisect a
#                                               flake, or on a Mac too loaded for three at once)
#   bash … --list-shards                      (the partition, without running anything)
#   bash … --shard pickup                     (one group: a share's job; off macOS still LINUX_OK's suites only)
#   bash … --shard dispatch-2                 (test_dispatch's part 2 of 4: TEST_DISPATCH_PART=2/4 on that suite; the lanes run it whole;
#                                               test_queue, test_ship and test_build_review run in two parts each, test_vendor in three)
#   WHARF_RUNS_LINUX_PROOF=1 bash … --shard NAME      (a Linux proof run: the group's every suite, unproven ones too)
# Lanes (docs/wharf-runs-suite-time-2026-10-23.md D1-A): the suites are bound by process and git work,
# not by sleeps, so the wall is cut by running them side by side, each in its own scratch dir (one
# mktemp each; none writes a fixed path another reads). test_dispatch starts lane 1 because it is one of
# the two longest suites (it still shares the load: its stuck-hook case failed once with three suite
# groups at once, a start-up race the lanes do not remove); the lane lists below are balanced by time. Each lane writes to its own log, printed
# whole, in lane order, as each is reached (a lane that ends early waits for the ones before it); a one-lane run
# (`--shard`, WHARF_RUNS_CHECK_LANES=1) prints its log as it runs instead. The exit fails if any lane
# fails or its log shows a shell error that fails nothing by itself (AGENTS.md Traps). The lanes stay in
# this script's process group, so bin/check's signal to the group stops them too: never `set -m` here.
set -u
D="$(cd "$(dirname "$0")" && pwd)"
M="$(dirname "$D")"
rc=0
# shellcheck source=modules/wharf-runs/tests/tier_skip.sh
. "$D/tier_skip.sh"   # the suites a round's shard leaves to the landing check (tier_why, tier_count); none unless the job says so
failures=()
fail() { echo "  FAIL $*"; failures+=("$*"); rc=1; }
# The line names this script once (a Mac's whole line runs it in lanes); .github/ci/share.sh reads
# --list-shards and runs each shard as an id of its own: check-linux the twenty-two on the Linux list, the Mac
# share macos (`share.sh whole` runs this script once, in lanes). Off macOS a shard runs LINUX_OK's suites only, as the default does (the twin's
# `check (the rest)` runs macos on ubuntu, its suites left to a Mac); WHARF_RUNS_LINUX_PROOF=1 runs the rest too, to prove one.
[ -f "$D/suites" ] || { echo "FAIL tests/suites is missing"; exit 2; }
SUITES="$(sed -e 's/#.*//' "$D/suites" | tr -s ' \n\t' ' ')"   # the declared list: one stem per line (build-review reads the same file)
SHARDS="core autofinish dispatch-1 dispatch-2 dispatch-3 dispatch-4 pickup jobs landing wharf queue-1 queue-2 queue-3 queue-4 queue-5 tools review-1 review-2 vendor-1 vendor-2 vendor-3 check-ci macos"
# test_dispatch was 1,098 of the Linux share's seconds, one sequential script: its shards are four parts of it
# (TEST_DISPATCH_PART=k/4, ci-parallel's dispatch-split, 2026-11-22), one id each in the share, so four jobs. A shard
# entry `<suite>:k/n` runs part k of n of that suite (TEST_<SUITE>_PART=k/n on it); the whole line runs it whole, from
# tests/suites.
DISPATCH_PARTS=4
shard_suites() {
  case "$1" in
    core) echo "orca-host orca-serve-agent test_orca_runtime test_headroom test_systemd test_builder_coin test_builder_host test_kick_socket test_agy test_shards test_scratch_tidy test_run_leftovers test_answerapply" ;;
    autofinish) echo "test_autofinish" ;;
    dispatch-[1-4]) echo "test_dispatch:${1#dispatch-}/$DISPATCH_PARTS" ;;
    pickup) echo "test_pickup test_seed_from test_door" ;;
    jobs) echo "node test_hail test_clock test_berth test_canary_probe" ;;
    landing) echo "test_autofinish_run" ;;
    wharf) echo "test_wharf" ;;
    # Leave test_ship's cross-project cases here, move the rest to a fresh id. A round
    # (.github/ci/round.py) can carry an earlier green by id, so no old id gains cases.
    queue-1) echo "test_queue:1/2" ;;
    queue-2) echo "test_priority test_ship:1/2 test_finish_capable test_lander test_main_red" ;;
    queue-3) echo "test_queue:2/2" ;;
    queue-4) echo "test_after test_rank test_finish_queue" ;;
    queue-5) echo "test_ship:2/2" ;;
    # test_build_review in two parts since 2026-12-30: 1,593 s of this job, which the 40-min step of a GitHub runner cut
    tools) echo "peers cold_prompt test_check test_tidy test_harness test_rc_hosts" ;;
    review-1) echo "test_build_review:1/2" ;;
    review-2) echo "test_build_review:2/2" ;;
    # test_typed_send rides here: dispatch-1..4 hold test_dispatch's parts only (the partition check reads them so)
    # test_vendor.py keeps the old halves on their ids except for the cases vendor-3 takes.
    # test_vendor_promote.sh runs the cases of test_vendor_promote.py, which this line names for build-review's `vouchable`:
    # imported by test_vendor.py, a gated fix's cases were a helper's change, and no narrow round could read the fix
    vendor-1) echo "test_vendor:1/3 test_typed_send test_vendor_promote" ;;
    # test_claude_road.sh the same way, with test_claude_road.py's (early-redesign S22)
    vendor-2) echo "test_vendor:2/3 test_claude_road" ;;
    vendor-3) echo "test_vendor:3/3" ;;
    check-ci) echo "test_check_ci test_handover" ;;
    macos) echo "test_harness_mac test_rc_hosts_mac test_vendor_mac test_remedy_mac" ;;
    *) return 2 ;;
  esac
}
# Fail a misspelled or duplicated entry before it can silently lose coverage in the jobs.
partition=""; parted=""
for shard in $SHARDS; do
  for entry in $(shard_suites "$shard"); do
    case "$entry" in *:*) parted="$parted $entry" ;; *) partition="$partition $entry" ;; esac
  done
done
# a suite run in parts (`<suite>:k/n`) counts once, and only when its parts are exactly 1/n to n/n
for base in $(printf '%s\n' $parted | sed 's/:.*//' | sort -u); do
  [ -n "$base" ] || continue
  have=$(printf '%s\n' $parted | sed -n "s/^$base://p" | sort | tr '\n' ' ')
  n=${have%% *}; n=${n#*/}
  want=""; for k in $(seq "$n"); do want="$want$k/$n "; done
  [ "$have" = "$want" ] || { echo "FAIL shard partition: $base's parts are [$have], not [$want]"; exit 2; }
  partition="$partition $base"
done
for s in $SUITES $partition; do
  count=0
  for entry in $partition; do [ "$entry" != "$s" ] || count=$((count + 1)); done
  case " $SUITES " in *" $s "*) ;; *) count=0 ;; esac
  [ "$count" = 1 ] || { echo "FAIL shard partition: $s occurs $count times"; exit 2; }
done
selected=""
case "$#:${1:-}" in
  0:) ;;
  1:--list-shards)
    for shard in $SHARDS; do printf '%s\t%s\n' "$shard" "$(shard_suites "$shard")"; done
    exit 0 ;;
  2:--shard)
    selected="$2"
    SUITES="$(shard_suites "$selected")" || { echo "FAIL unknown shard: $selected"; exit 2; } ;;
  *) echo "usage: $0 [--list-shards | --shard NAME]" >&2; exit 2 ;;
esac
echo "== C1: every bin/ name is free on a stock PATH (tidy sits in libexec/, reached as \`regatta tidy\`)"
for f in "$M"/bin/*; do
  [ -f "$f" ] || continue
  n=$(basename "$f")
  case "$n" in *.py) continue;; esac
  if PATH=/usr/bin:/bin:/usr/sbin:/sbin command -v "$n" >/dev/null 2>&1; then
    fail "bin/$n is shadowed by $(PATH=/usr/bin:/bin:/usr/sbin:/sbin command -v "$n")"
  fi
done
if [ -f "$M/libexec/tidy" ] && [ -f "$M/../regatta/bin/regatta" ]; then
  p=$(python3 "$M/../regatta/bin/regatta" which tidy)
  # `which` prints the resolved path; $M keeps a linked checkout's spelling (AGENTS.md's real-path trap)
  [ "$p" = "$(cd "$M" && pwd -P)/libexec/tidy" ] && echo "  ok   regatta which tidy: $p" || fail "regatta which tidy: $p"
fi
echo "== lib/core_path.py is wharf's, byte for byte (one finder, two copies: a process loads both modules)"
if [ -f "$M/lib/core_path.py" ] && [ -f "$M/../wharf/lib/core_path.py" ]; then
  cmp -s "$M/lib/core_path.py" "$M/../wharf/lib/core_path.py" && echo "  ok   identical" || fail "lib/core_path.py differs from wharf's"
else
  echo "  --   skipped: no lib/core_path.py here, or no wharf beside it"
fi
# check_scope.py reads paths, so it would skip this module's suites on a change to a peer its tools resolve by
# name (common.tool) and no file spells out: modules/lighthouse (account, hosts), modules/plumb (usage-report,
# tier_check.py), modules/aurora (scope-pass), modules/atlas (knowledge-commit), modules/helloworld. Named here
# for the macOS share's scope; test_check.sh holds the list to it.
# Off macOS (CI's ubuntu) only the suites proven there run: the twenty-two Linux shards' (test_kick_socket's
# stub-server cases where python3 has websockets 14.0+, which .github/ci/linux-tools.sh unpacks from
# PyPI's checked wheel; test_agy, written portable, agy-road, and test_orca_runtime, the Orca adapter's road per
# OS, yard-orca-serve, in core). A suite joins this list only after
# a Linux pass (WHARF_RUNS_LINUX_PROOF=1), never by skipping what it checks, and in the change that puts its
# shard on .github/ci/linux-ids: a listed shard whose suite is off this list runs nothing there and passes
# (test_shards holds the two together).
# test_harness and test_rc_hosts run their portable parts in the Linux shard `tools` (harness-linux, 2026-11-22: 453 and
# 128 cases, 83 s and 7 s in .circleci/linux-local.sh); their darwin parts, the Mac shard `macos` through
# test_harness_mac.sh (Codex research mode under the real sandbox-exec seatbelt, two live cases) and
# test_rc_hosts_mac.sh (claude-host's clang and codesign build, TCC; from wharf-runs' own bin/claude-host.c since coding-scope S2, so CI's macOS share runs it too).
# check.sh runs both suites as `portable` (TEST_HARNESS_PART, TEST_RC_HOSTS_PART, below), so a Mac's whole line
# never runs a darwin part twice; a plain test_harness.sh on a Mac still runs both.
# test_check_ci and test_handover waited in `macos` for their Linux proof until ci-parallel (2026-11-22), which proved
# them in .circleci/linux-local.sh (140 s there) and gave them the Linux shard `check-ci`. test_vendor was 3,850 of
# `macos`'s 4,503 s (regatta#873's run); its Linux proof failed 138 cases, all VendorTests (codex's pre-flight reads the
# host as Linux and wants a walled builder user). vendor-linux (2026-11-22) pinned VendorTests' builder wall to the
# Mac's answer in the test, and all of test_vendor now runs in three Linux vendor shards (original proof: 545 cases, 194 s in an 8 GB
# container); test_vendor_mac.sh runs RenderRelayTests' three Mac cases (sandbox-exec, real Chrome) and
# ScratchParentTests' live Codex one, in `macos`, and test_remedy_mac.sh the merge judge's cases behind the seatbelt.
# Proven on GitHub's ubuntu by #500's check-linux (2026-11-05, run 41984282738): every shard but `queue`, whose
# finish-queue cases read the Mac's claim and memory floors (4 failed). `queue` joined once those cases judged a
# prepared host by stand-ins (config_fixture.sh's fixture_finish_ready; test_queue's systemctl for a systemd user
# manager, which the self-hosted runners lack; mac-share-speed, 2026-11-06); `macos` stays.
# `pickup` (test_pickup, test_seed_from) passed there too, failed 19 cases on the self-hosted runners' old image
# (no lsof, which pickup's `ide_windows` runs) and is back since the runners were reinstalled (runner-lsof, 2026-11-06).
# test_door joined `pickup` with its Linux pass (fence-start-door, 2026-11-24: an ubuntu node, every case green).
LINUX_OK=" test_vendor test_vendor_promote test_claude_road test_canary_probe test_check_ci test_handover test_harness test_rc_hosts orca-host orca-serve-agent test_autofinish test_headroom test_systemd test_typed_send test_builder_coin test_kick_socket test_builder_host test_shards test_dispatch node test_hail test_clock test_berth test_autofinish_run test_wharf peers cold_prompt test_check test_build_review test_tidy test_agy test_orca_runtime test_pickup test_seed_from test_door test_queue test_priority test_after test_ship test_rank test_finish_queue test_finish_capable test_lander test_main_red test_scratch_tidy test_run_leftovers test_answerapply "
# Off macOS the rest is left to a Mac, said per suite. WHARF_RUNS_SKIP_LINUX_OK=1 runs only the rest on
# a Mac, for a hand run: no share sets it since wharf-runs-linux, which runs shards instead.
# the darwin parts are their wrappers' own (the `macos` shard): here each suite runs its portable part
export TEST_HARNESS_PART="${TEST_HARNESS_PART:-portable}" TEST_RC_HOSTS_PART="${TEST_RC_HOSTS_PART:-portable}"
LEFT_TO_MAC="not run on this host (a macOS run of this line covers it; where a pull request's check runs on a Mac, pr merge waits for it)"
# Lanes 1 and 2 are named; lane 3 is every other suite. A suite added to tests/suites also goes in one shard, or
# the partition check above refuses every run.
# Balanced on main's nightly part 1 (a runner Mac, wharf-runs alone; seconds, run 44787259761, 2026-11-20): with
# test_dispatch alone in lane 1 the lanes took 1704, 1197 and 6115 s (test_vendor 2093 of lane 3), and on
# 2026-11-21 lane 3 ran the job out at its 120-min cut (run 44926652399). Moved out of lane 3:
# test_build_review 623 and test_queue 545 behind test_dispatch, which still starts alone; test_autofinish_run 412,
# test_check_ci 328, test_wharf 302, node 281 and test_builder_coin 231 into lane 2. The same nights' times give
# lanes of 2476/2315/2244 (11-18), 2500/2407/2253 (11-19) and 2872/2751/3393 s (11-20). Move a suite when a lane
# runs long: the nightly's lane lines (`== lane N of 3: … — exit E, S s`) are the reading.
LANE1="test_dispatch test_build_review test_queue"
LANE2="test_harness test_pickup test_autofinish test_autofinish_run test_check_ci test_wharf node test_builder_coin"
for s in $LANE1 $LANE2; do   # a name only here would run in lane 1 or 2 and silently drop out of modes 1 and 2
  [ -z "$selected" ] || break
  case " $SUITES " in *" $s "*) ;; *) echo "  FAIL a lane list names $s, which is not in SUITES"; exit 2;; esac
  n_s=0; for t in $LANE1 $LANE2; do [ "$t" = "$s" ] && n_s=$((n_s + 1)); done
  [ "$n_s" = 1 ] || { echo "  FAIL the lane lists name $s $n_s times, so it would run in two lanes at once"; exit 2; }
done

run_suite() {   # <suite>[:k/n]: its header and the suite (part k of n), or the line saying why it is skipped; its seconds
  local e=$1 s t r why part=""
  s=${e%%:*}; case "$e" in *:*) part=${e#*:} ;; esac
  echo "== $e"
  if [ ! -f "$D/$s.sh" ]; then echo "  --   skipped: not in this checkout"; return 0; fi
  if [ "$(uname)" != Darwin ]; then
    if [ -z "${WHARF_RUNS_LINUX_PROOF:-}" ] && [ "${LINUX_OK#* $s }" = "$LINUX_OK" ]; then echo "  --   skipped: Linux proof pending, $LEFT_TO_MAC"; return 0; fi
  fi
  # a hand run's complement of the Linux list (no share sets it since wharf-runs-linux)
  if [ -n "${WHARF_RUNS_SKIP_LINUX_OK:-}" ] && [ "${LINUX_OK#* $s }" != "$LINUX_OK" ]; then echo "  --   skipped: run on Linux (the macOS share)"; return 0; fi
  if [ -n "$selected" ] && why=$(tier_why "$s"); then echo "  SKIP $e: $why"; return 0; fi
  t=$(date +%s)
  if [ -n "$part" ]; then env "$(printf %s "$s" | tr '[:lower:]' '[:upper:]')_PART=$part" bash "$D/$s.sh"; else bash "$D/$s.sh"; fi; r=$?
  echo "  ($e: $(( $(date +%s) - t )) s, exit $r)"
  return $r
}
run_lane() {   # <end file> <suite>…: the suites in the order given, then the lane's end time; fails if any suite does
  local end=$1 s r=0
  shift
  for s in "$@"; do run_suite "$s" || r=1; done
  date +%s > "$end"
  return $r
}
without() {   # <words> <drop>: the words of the first not in the second, in order
  local w out=""
  for w in $1; do case " $2 " in *" $w "*) ;; *) out="$out $w";; esac; done
  echo $out
}

n="${WHARF_RUNS_CHECK_LANES:-3}"
[ -z "$selected" ] || n=1   # one shard, one lane: a Linux job has its own VM, and `share.sh whole` runs the plain script
case "$n" in
  1) lanes=("$SUITES") ;;
  2) lanes=("test_dispatch" "$(without "$SUITES" test_dispatch)") ;;
  3) lanes=("$LANE1" "$LANE2" "$(without "$SUITES" "$LANE1 $LANE2")") ;;
  *) echo "  FAIL WHARF_RUNS_CHECK_LANES must be 1, 2 or 3 (got $n)"; exit 2 ;;
esac
logs=$(mktemp -d "${TMPDIR:-/tmp}/wharf-runs-lanes.XXXXXX")
pids=()
tree() {   # <pid>: it and every descendant, parents first
  local c
  echo "$1"
  for c in $(pgrep -P "$1" 2>/dev/null); do tree "$c"; done
}
kill_tree() {   # <pid>: TERM it and every descendant; only a whole number above 1 ever reaches kill (`-1` is every process)
  local p list=()
  for p in $(tree "$1"); do case "$p" in ''|0*|1|*[!0-9]*) ;; *) list+=("$p");; esac; done
  [ "${#list[@]}" = 0 ] || kill -TERM "${list[@]}" 2>/dev/null
}
stop_lanes() {   # <exit code>: TERM each running lane's whole tree, so no suite outlives the check; show the logs so far
  local i f
  for i in "${!pids[@]}"; do   # an ended lane's pid may be reused by now: its end file says so
    [ -f "$logs/lane-$((i + 1)).end" ] || kill_tree "${pids[$i]}"
  done
  if [ "${#lanes[@]}" = 1 ]; then   # one lane was streamed (below): print only what it had not printed yet
    f="$logs/lane-1.log"
    [ -f "$f" ] && { echo "== lane-1.log (interrupted, the rest)"; tail -c +"$((streamed + 1))" "$f"; }
  else
    for f in "$logs"/lane-*.log; do [ -f "$f" ] && { echo "== $(basename "$f") (interrupted)"; cat "$f"; }; done
  fi
  exit "$1"
}
trap 'rm -rf "$logs"' EXIT
# Each trap first ignores all three signals, which $(tree …)'s subshell inherits: bash 3.2 runs this trap in that subshell
# when a second signal lands as it starts, and the logs it prints became kill's arguments; a `-1` among their words
# signalled every process of the login (2026-12-22, traps-portable.md).
hush="trap '' INT TERM HUP"
trap "$hush; stop_lanes 130" INT; trap "$hush; stop_lanes 143" TERM; trap "$hush; stop_lanes 129" HUP
# Each lane's log is printed with cat, which stops at the first full pipe when the pipe is O_NONBLOCK (the
# CLI leaves CI's step pipe so): every lane printout of regatta#388's runs stopped near 64 KiB, the failing
# case unprinted, and cat's own EAGAIN line lost with it. Blocking again before the lanes print, whoever set it
# (docs/runner-interference-2026-11-02.md; check.yml's claude wrapper is the other half). Stderr is
# cleared as fd 3, a copy of it: a plain 2>/dev/null would clear /dev/null's flag and leave the pipe's.
python3 -c 'import fcntl, os; [fcntl.fcntl(f, fcntl.F_SETFL, fcntl.fcntl(f, fcntl.F_GETFL) & ~os.O_NONBLOCK) for f in (1, 3)]' 3>&2 2>/dev/null
# The launcher sentinel (launchd-home-guard, 2026-11-14): `launchctl` first on every suite's PATH and, where the host has
# them, `systemctl` and `systemd-run` (a name the host lacks stays absent, so `command -v` reads as before). Each refuses
# a verb that would change a job — exit 1, the call recorded — and hands a read (print, show, is-system-running…) to the
# real command. A suite stubs its launcher in front of it, so a call that reaches it would have reached this login's
# launchd or user manager: the check fails naming it. A suite that sets PATH outright is not seen; bin/jobguard.py still
# refuses its temp HOME's plist on the queue's and dispatch's roads.
sentinel="$logs/sentinel"; mkdir -p "$sentinel"; : > "$logs/sentinel.calls"
for name in launchctl systemctl systemd-run; do
  real=$(command -v "$name" 2>/dev/null) || continue
  case "$name" in
    launchctl) writes="bootstrap bootout load unload kickstart enable disable submit remove start stop kill setenv unsetenv config" ;;
    systemctl) writes="start stop restart try-restart reload reload-or-restart enable disable reenable daemon-reload reset-failed clean kill mask unmask link set-environment unset-environment edit" ;;
    systemd-run) writes="*" ;;
  esac
  cat > "$sentinel/$name" <<SH
#!/bin/sh
verb=""; for a in "\$@"; do case "\$a" in -*) ;; *) verb=\$a; break;; esac; done
case " $writes " in
  " * "|*" \$verb "*)
    { printf '%s %s\n' "$name" "\$*"; printf '    cwd %s, HOME %s\n' "\$PWD" "\$HOME"; p=\$\$
      for i in 1 2 3 4 5 6; do p=\$(ps -o ppid= -p "\$p" 2>/dev/null | tr -d ' '); case "\$p" in ''|0|1) break;; esac
        printf '    < %s\n' "\$(ps -o args= -p "\$p" 2>/dev/null | cut -c1-200)"; done; } >> "$logs/sentinel.calls"
    echo "$name: refused by wharf-runs' check (its launcher sentinel): a suite reached the real $name" >&2
    exit 1 ;;
esac
exec "$real" "\$@"
SH
  chmod +x "$sentinel/$name"
done
export PATH="$sentinel:$PATH"
if [ "${#lanes[@]}" = 1 ]; then echo "== lanes: 1, printed as it runs"
else echo "== lanes: ${#lanes[@]} at once, each printed whole, in order"; fi
t0=$(date +%s)
for i in "${!lanes[@]}"; do
  # shellcheck disable=SC2086  # word-split on purpose: a lane is a list of names
  run_lane "$logs/lane-$((i + 1)).end" ${lanes[$i]} > "$logs/lane-$((i + 1)).log" 2>&1 &
  pids+=($!)
done
streamed=0   # the bytes of lane 1's log stream_lane has printed: stop_lanes prints only the rest
stream_lane() {   # <pid> <log>: print the log as it grows until the lane ends, then the rest
  local size
  # the end file first, as stop_lanes: an ended lane's pid may be reused; kill -0 for a lane killed before writing it
  while [ ! -f "$logs/lane-1.end" ] && kill -0 "$1" 2>/dev/null; do
    # 2>/dev/null before the <, so a log the lane has not opened yet is a silent 0; tail's EPIPE under an
    # ignored SIGPIPE (a runner's children) stays out of the job log too
    size=$(wc -c 2>/dev/null < "$2" | tr -d ' '); size=${size:-0}
    [ "$size" -gt "$streamed" ] && { { tail -c +"$((streamed + 1))" "$2" | head -c "$((size - streamed))"; } 2>/dev/null; streamed=$size; }
    sleep 2
  done
  tail -c +"$((streamed + 1))" "$2" 2>/dev/null
}
for i in "${!lanes[@]}"; do
  log="$logs/lane-$((i + 1)).log"
  if [ "${#lanes[@]}" = 1 ]; then
    # One lane (a shard's job, or WHARF_RUNS_CHECK_LANES=1) prints as it runs: a job cut at its timeout dies by
    # the runner's kill, never reaching stop_lanes' dump, and a buffered lane showed nothing past `== lanes:`
    # (six Linux dispatch-shard cuts on a slow self-hosted runner, 2026-11-20/21; issue [runner-dispatch]).
    echo "== lane 1 of 1: ${lanes[$i]} (printed as it runs)"
    stream_lane "${pids[$i]}" "$log"
    wait "${pids[$i]}"; lrc=$?
    end=$(cat "$logs/lane-1.end" 2>/dev/null || date +%s)
    echo "== lane 1 of 1 — exit $lrc, $(( end - t0 )) s"
  else
    wait "${pids[$i]}"; lrc=$?
    end=$(cat "$logs/lane-$((i + 1)).end" 2>/dev/null || date +%s)
    echo "== lane $((i + 1)) of ${#lanes[@]}: ${lanes[$i]} — exit $lrc, $(( end - t0 )) s"
    cat "$log"
  fi
  [ "$lrc" = 0 ] || rc=1
  # a case that never parsed, or a helper never defined, prints this and fails nothing (AGENTS.md Traps)
  if grep -q -e 'bad substitution' -e 'command not found' "$log"; then
    echo "  FAIL lane $((i + 1))'s log shows a shell error, so a case may not have run:"
    grep -n -e 'bad substitution' -e 'command not found' "$log" | sed 's/^/    /'
    rc=1
  fi
done
echo "== lanes: all ended in $(( $(date +%s) - t0 )) s"
if [ -s "$logs/sentinel.calls" ]; then
  fail "a suite reached the real launcher (check's sentinel refused each call; stub it, as bin/jobguard.py's header says):"
  sed 's/^/    /' "$logs/sentinel.calls"
fi
if [ "$(uname)" != Darwin ] && [ -z "${WHARF_RUNS_LINUX_PROOF:-}" ]; then
  left=""
  for s in $SUITES; do [ -f "$D/$s.sh" ] && [ "${LINUX_OK#* $s }" = "$LINUX_OK" ] && left="$left $s"; done
  [ -z "$left" ] || echo "== macOS only, $LEFT_TO_MAC:$left"
fi
# shellcheck disable=SC2086  # word-split on purpose: a shard's list of names
[ -z "$selected" ] || tier_count $SUITES
if [ "$rc" != 0 ]; then
  # run-vendor gives a repair turn only the final 30 lines. Keep failures visible after later passing suites,
  # with the suite name even when no assertion printed. The full lane logs above keep unabridged context.
  # The check's own failures (before or after the lanes) print last, after the lanes' newest entries, so a
  # long lane list never pushes a root cause out of the 24.
  echo "== failure summary (last 24 entries; full logs above)"
  keep=24; for failure in ${failures[@]+"${failures[@]}"}; do keep=$((keep - 1)); done; [ "$keep" -gt 0 ] || keep=0
  {
    for log in "$logs"/lane-*.log; do
      awk -v suites=" $SUITES " '
        /^== / && index(suites, " " substr($0, 4) " ") { suite = substr($0, 4) }
        /^[[:space:]]*ok([[:space:]]|$)/ { next }
        /^[[:space:]]*(FAIL|ERROR)([[:space:]:]|$)/ || /bad substitution|command not found/ ||
        /^[[:space:]]*\([^:]+: .*exit [1-9][0-9]*\)/ {
          print "[" suite "] " substr($0, 1, 350) (length($0) > 350 ? " [truncated]" : "")
        }
      ' "$log"
    done
  } | tail -n "$keep"
  for failure in ${failures[@]+"${failures[@]}"}; do printf '[check] FAIL %s\n' "$failure"; done | tail -24
fi
exit $rc

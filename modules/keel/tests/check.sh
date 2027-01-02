#!/usr/bin/env bash
# keel's check: the D-list suite (alone first: it races under load), then side by side the Stop-hook
# lint's, owed's, the lookout's (crosstalk S3), sheep_gate's confidential scopes and its rows' names and ends. Scratch paths only; no
# network. On a Mac some cases read the overlay's peers (atlas's docs-index, helm's helm_render
# (plan_render before rename S5), plumb's knowledge-numbers) through the core's tool().
#   bash modules/keel/tests/check.sh
#   bash modules/keel/tests/check.sh --list-shards     (the partition, nothing run)
#   bash modules/keel/tests/check.sh --shard NAME      (one group: a Linux job's)
#   KEEL_CHECK_JOBS=1 bash …                           (one side part after another, unset: min(4, cgroup CPU quota))
# The stand sweep shares modules/wharf-runs/bin/autofinish's records rule: changes there reach this suite.
# Shards (suite-cap-split, 2026-12-03): the whole suite ran 12.1 min (median) on the fastest Linux runner and about
# 36 to 40 on the slower ones, near or past their 40-minute step, so check-linux runs it as one job per shard (`keel-<shard>`
# ids, .github/ci/share.sh reads --list-shards), as wharf-runs' shards do; a plain run is every part, as before, in
# the same order: PRE one after another, then SIDE together, then POST one after another. Every suite passes on Linux.
# test_lookout alone had grown to 38 to 46 of `side`'s 39 to 53 minutes on a cloud runner (2027-01-01), so the shards run it
# in parts: an entry `<part>:k/n` is part k of n of that suite (TEST_<PART>_PART=k/n on it), and a plain run has it whole.
set -u
unset TEST_LOOKOUT_PART   # left exported by a hand run, it would make a plain run a quarter of that suite, and green
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
# the parts, each a file under tests/ (plugin: the module's own validate, below)
PRE="plugin landing overruled plan_merge keel"
SIDE="paste-paths owed test_lookout sheep_gate sheep_row"
POST="sheep_control sheep_trust sheep_wait approve routed ui decision picks course watch_job scope_pages mirror_scope never_mirrored repo_team reader deploy_saves lookout_turns lookout_feed"
SHARDS="dlist side rest"
# test_lookout's second, third and fourth part, and the suite that holds the shards (on lines of their own, so a branch that adds
# a suite above merges)
SIDE="$SIDE shards"; SHARDS="$SHARDS lookout-2 lookout-3 lookout-4"
shard_parts() {
  case "$1" in
    dlist) echo "$PRE" ;;
    # `side` keeps the first part beside the four short suites; the others are on ids of their own: a round
    # (.github/ci/round.py) carries an earlier green by id, so no old id gains cases
    side) echo "paste-paths owed test_lookout:1/4 sheep_gate sheep_row" ;;
    # shards.sh reads test_lookout's sections, so it rides with a part of it: a change to that suite alone starts no other shard
    lookout-2) echo "test_lookout:2/4 shards" ;;
    lookout-3) echo "test_lookout:3/4" ;;
    lookout-4) echo "test_lookout:4/4" ;;
    rest) echo "$POST" ;;
    *) return 2 ;;
  esac
}
# every part in exactly one shard, and no shard naming a part this script does not run: a misspelt or a new part
# fails here, before a Linux job could leave it out unseen. A suite in parts (`<part>:k/n`) counts once, and only when
# its parts are exactly 1/n to n/n
listed=""; split=""
for sh in $SHARDS; do
  got=$(shard_parts "$sh") || { echo "FAIL shard partition: $sh names no group"; exit 2; }
  for p in $got; do case "$p" in *:*) split="$split $p" ;; *) listed="$listed $p" ;; esac; done
done
for p in $(printf '%s\n' $split | sed 's/:.*//' | sort -u); do
  have=$(printf '%s\n' $split | sed -n "s/^$p://p" | sort | tr '\n' ' ')
  n=${have%% *}; n=${n#*/}
  want=""; for k in $(seq "$n"); do want="$want$k/$n "; done
  [ "$have" = "$want" ] || { echo "FAIL shard partition: $p's parts are [$have], not [$want]"; exit 2; }
  listed="$listed $p"
done
for p in $PRE $SIDE $POST $listed; do
  n=0; for q in $listed; do [ "$q" != "$p" ] || n=$((n + 1)); done
  case " $PRE $SIDE $POST " in *" $p "*) ;; *) n=0 ;; esac
  [ "$n" = 1 ] || { echo "FAIL shard partition: $p is in $n shards"; exit 2; }
done
PARTS="$PRE $SIDE $POST"
case "$#:${1:-}" in
  0:) ;;
  1:--list-shards) for sh in $SHARDS; do printf '%s\t%s\n' "$sh" "$(shard_parts "$sh")"; done; exit 0 ;;
  2:--shard) PARTS="$(shard_parts "$2")" || { echo "FAIL unknown shard: $2"; exit 2; } ;;
  *) echo "usage: $0 [--list-shards | --shard NAME]" >&2; exit 2 ;;
esac
_SL="$D/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$D/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "keel's check" "$0" ${1+"$@"} || exit 2
want() { case " $PARTS " in *" $1 "*|*" $1:"*) return 0 ;; esac; return 1; }
part_of() { printf '%s\n' $PARTS | sed -n "s/^$1://p"; }   # k/n where this run has one part of suite $1, else nothing
jobs="${KEEL_CHECK_JOBS:-}"
if [ -z "$jobs" ]; then
  jobs=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import cgroup; print(cgroup.pool_jobs(4))' "$D/../lib" 2>/dev/null || echo 4)
fi
# a leading zero or five digits refused too: either left the side loop below spinning (as helm's check.sh says)
case "$jobs" in ''|*[!0-9]*|0*|?????*) echo "FAIL KEEL_CHECK_JOBS must be a whole number from 1 to 9999, got [$jobs]"; exit 2;; esac
# Full Google Chrome dies on a Mac builder login with no display session (renderrelay's note): fall back to render_shell.
if [ -z "${KEEL_CHROME:-}" ] && [ "$(uname -s)" = Darwin ]; then
  kc=$(python3 -c 'import importlib.machinery as M, importlib.util as U, subprocess, sys
s = U.spec_from_loader("m", M.SourceFileLoader("m", sys.argv[1])); m = U.module_from_spec(s); s.loader.exec_module(m); c = m.chrome_path(); ok = not c
try: ok = ok or b"</html>" in subprocess.run([c, "--headless=new", "--disable-gpu", "--no-first-run", "--use-mock-keychain", "--dump-dom", "about:blank"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30).stdout
except (OSError, subprocess.TimeoutExpired): pass
print("" if ok else (m.render_shell() or "/nonexistent/no-chrome"))' "$D/../bin/keel" 2>/dev/null) && [ -n "$kc" ] && export KEEL_CHROME="$kc"
fi
# PRE in its order, the list driving the run: a part with no arm here fails, and none runs that PRE lacks (round-1
# review: hand-written handlers beside the list could leave a new part out of every shard)
for p in $PRE; do
  want "$p" || continue
  case "$p" in
    plugin)   # the module's own validate, beside the repo's (its marketplace row lands with the scrub)
      command -v claude >/dev/null 2>&1 || continue
      # captured, never on the job's own fds: the CLI leaves the pipes it was given O_NONBLOCK, and every later
      # write of this suite could then fail EAGAIN on a loaded runner (docs/runner-interference-2026-11-02.md)
      out=$(claude plugin validate --strict "$D/.." 2>&1 </dev/null) || { echo "plugin.json: claude plugin validate --strict fails"; printf '%s\n' "$out"; rc=1; } ;;
    landing) echo "== landing lint"; bash "$D/landing.sh" || rc=1 ;;
    overruled) echo "== overruled"; bash "$D/overruled.sh" || rc=1 ;;
    plan_merge) echo "== plan merge"; bash "$D/plan_merge.sh" || rc=1 ;;
    keel) echo "== keel"; bash "$D/keel.sh" || rc=1 ;;
    *) echo "FAIL $p: a PRE part with no runner in check.sh"; rc=1 ;;
  esac
done
# the side parts share nothing (each its own mktemp dir and state dirs): side by side once keel.sh
# is done, each printed whole in this order once it ends (suite-time, 2026-10-23)
O=$(mktemp -d); pids=(); running=()   # pids: start order, for wait and print; running: the pool's
# cut short (Ctrl-C, check's TERM, CI's timeout): the suites are ended too — background jobs ignore
# SIGINT — and what each printed so far is shown, not deleted unseen with $O (landing review)
halt() { kill ${running[@]+"${running[@]}"} 2>/dev/null
  for f in "$O"/*; do [ -s "$f" ] && { echo "== $(basename "$f") (cut short)"; cat "$f"; }; done; exit "$1"; }
trap 'rm -rf "$O"' EXIT; trap 'halt 130' INT; trap 'halt 143' TERM
side=""; for s in $SIDE; do want "$s" && side="$side $s"; done
for s in $side; do
  while :; do
    # a slot is read from the parts still running, pruned once seen ended, as lighthouse's pool does (helm's check.sh too): a pid kept after
    # its part ended could be handed to another process and hold the slot (the fix round's second review)
    live=()
    for p in ${running[@]+"${running[@]}"}; do kill -0 "$p" 2>/dev/null && live+=("$p"); done
    running=(${live[@]+"${live[@]}"})
    [ "${#running[@]}" -lt "$jobs" ] && break
    sleep 0.1
  done
  k=$(part_of "$s"); v="$(printf '%s' "$s" | tr '[:lower:]-' '[:upper:]_')_PART"   # only side parts are split, so only here
  env ${k:+"$v=$k"} bash "$D/$s.sh" > "$O/$s" 2>&1 & pids+=($!); running+=($!)
done
i=0
for s in $side; do
  wait "${pids[$i]}" || rc=1; i=$((i+1))
  echo "== $s"; cat "$O/$s"; rm -f "$O/$s"
done
# sheep_control and routed (S2) came after that audit, ui (helm-ui S10), decision (S8), picks (rabbit-holes S3) and
# course (S9) after them, watch_job (lookout-realtime S5), then scope_pages (sheep-teams S4), sheep_trust (hooks-everywhere)
# beside sheep_control, mirror_scope (sheep-mirror-default S1), never_mirrored (the overlay's list)
# reader (reader-page S5), deploy_saves (keel-deploy-saves S12), lookout_turns (lookout-pass-faster) and lookout_feed last: alone, until someone shows they share nothing
# with the side parts
for s in $POST; do want "$s" || continue; echo "== $s"; bash "$D/$s.sh" || rc=1; done
exit $rc

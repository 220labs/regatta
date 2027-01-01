#!/usr/bin/env bash
# plumb's check: crew-report's suite (synthetic transcripts under a scratch HOME; no network), then
# usage-report's (with every plumb file's no-peer cases), day-report's and its vendor spend's, interruptions', trim's, asks' and tier-check's, then the benches' own
# tests (G37). Every suite writes its own config dir and names no overlay (the plumb scrub,
# 2026-10-22), so the Macs, CI and the public twin run the same cases. A case whose peer is a module
# this copy lacks (an install of plumb alone) is skipped in one line. A core
# that refuses to load fails.
#   bash modules/plumb/tests/check.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "plumb's check" "$0" ${1+"$@"} || exit 2
D="$(cd "$(dirname "$0")" && pwd)"
M="$(cd "$D/.." && pwd)"
rc=0
# the core loads, and names the peers this copy has (common.tool(): modules/*/ first)
peer() { python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import common
p = common.tool(sys.argv[2]); print(p or "")' "$M/lib" "$1"; }
if ! python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import find_core; sys.path.insert(0, find_core.hooks()); import common' "$M/lib"; then
  echo "FAIL: the core does not load here (its line above)"; rc=1
fi
for s in crew-report crew-report-attribution crew-report-hours usage-report knowledge-numbers day-report day-fixed day-backlog day-attention day-spend day-resources day-report-vendor interruptions trim asks tier-check landing-report step-report; do
  echo "== $s"
  if [ ! -f "$D/$s.sh" ]; then echo "  skip: $s not in this copy"; continue; fi
  bash "$D/$s.sh" || rc=1
done
if [ -d "$M/bench" ]; then
  echo "== bench"
  if [ -z "$(peer keel)" ]; then
    echo "  skip: decisions/test_corpus.sh reads keel's parser, not in this copy"
  else
    bash "$M/bench/decisions/test_corpus.sh" > "${TMPDIR:-/tmp}/plumb-corpus.$$" 2>&1 \
      && echo "  ok   decisions/test_corpus.sh" || { cat "${TMPDIR:-/tmp}/plumb-corpus.$$"; rc=1; }
    rm -f "${TMPDIR:-/tmp}/plumb-corpus.$$"
  fi
  if [ -z "$(peer session_status.py)" ]; then
    echo "  skip: sessions/test_collect.py and the sessions benches read wharf's session_status.py, not in this copy"
    benches="decisions/jev.py decisions/corpus.py"
  else
    (cd "$M/bench/sessions" && python3 test_collect.py > /dev/null 2>&1) \
      && echo "  ok   sessions/test_collect.py" || { echo "  FAIL sessions/test_collect.py"; rc=1; }
    benches="decisions/jev.py sessions/arms.py sessions/collect.py sessions/score.py decisions/corpus.py sessions/sheet.py"
  fi
  # builders/: the harness's pure parts (labels, the isolation rule, cost, the ledger); stdlib, no peer
  python3 "$M/bench/builders/test_bench.py" > "${TMPDIR:-/tmp}/plumb-builders.$$" 2>&1 \
    && echo "  ok   builders/test_bench.py" || { cat "${TMPDIR:-/tmp}/plumb-builders.$$"; rc=1; }
  rm -f "${TMPDIR:-/tmp}/plumb-builders.$$"
  # stalls/: plan.stall's shadow bench; stdlib, no peer. Held off the publish allowlist until it scores
  if [ ! -f "$M/bench/stalls/test_stalls.py" ]; then
    echo "  skip: stalls/test_stalls.py, not in this copy"
  else
    python3 "$M/bench/stalls/test_stalls.py" > "${TMPDIR:-/tmp}/plumb-stalls.$$" 2>&1 \
      && echo "  ok   stalls/test_stalls.py" || { cat "${TMPDIR:-/tmp}/plumb-stalls.$$"; rc=1; }
    rm -f "${TMPDIR:-/tmp}/plumb-stalls.$$"
    benches="$benches stalls/score.py"
  fi
  # the void gate: synthetic runs, the writers it guards, and the real records where this checkout has them
  python3 "$M/bench/test_voidgate.py" > "${TMPDIR:-/tmp}/plumb-voidgate.$$" 2>&1 \
    && echo "  ok   bench/test_voidgate.py" || { cat "${TMPDIR:-/tmp}/plumb-voidgate.$$"; rc=1; }
  rm -f "${TMPDIR:-/tmp}/plumb-voidgate.$$"
  python3 "$M/bench/builders/bench" --help > /dev/null 2>&1 && echo "  ok   bench/builders/bench --help" || { echo "  FAIL bench/builders/bench --help"; rc=1; }
  # G37: each bench with arguments that loads a peer starts and reads them. jev.py and arms.py load
  # jev lazily, sheet.py on use, so for those three this proves start-up only; docs.py has no --help.
  for b in $benches; do
    python3 "$M/bench/$b" --help > /dev/null 2>&1 && echo "  ok   bench/$b --help" || { echo "  FAIL bench/$b --help"; rc=1; }
  done
fi
exit $rc

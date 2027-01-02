#!/usr/bin/env bash
# Tests for bin/answerapply.py (answer-road-redo S2): clean disposable worktree apply and 6-state taxonomy.
# Runs test_answerapply.py classes in parallel, each against its own scratch repositories, HOME and config dir.
#   bash modules/wharf-runs/tests/test_answerapply.sh
set -u
. "$(cd "$(dirname "$0")" && pwd)/cached_start.sh"   # the Python tools below start from the bytecode cache
D="$(cd "$(dirname "$0")" && pwd)"
T="$(mktemp -d)" && [ -n "$T" ] || { echo "  FAIL no scratch folder"; exit 1; }
trap 'rm -rf "$T"' EXIT
fails=0 pids=""
classes="$(sed -n -e '/^class Case(/d' -e 's/^class \([A-Za-z][A-Za-z0-9_]*\)(.*/\1/p' "$D/test_answerapply.py")"
[ -n "$classes" ] || { echo "  FAIL no classes in test_answerapply.py"; exit 1; }
for c in $classes; do
  python3 -B "$D/test_answerapply.py" "$c" > "$T/$c.log" 2>&1 &
  pids="$pids $c:$!"
done
for cp in $pids; do
  wait "${cp#*:}"; rc=$?
  cat "$T/${cp%%:*}.log"
  if [ "$rc" = 0 ] && ! grep -q '^Ran 0 tests' "$T/${cp%%:*}.log"; then
    echo "  ok   ${cp%%:*}"
  else
    echo "  FAIL ${cp%%:*} (exit $rc)"
    fails=$((fails + 1))
  fi
done
[ "$fails" = 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }

#!/usr/bin/env bash
# Tests for libexec/scratch-tidy (node-scratch-tidy-redo S1, 2026-12-25): whose each temp folder of a
# Linux node's sessions is, what of it a pass would clear, and what --apply removes.
# The cases are test_scratch_tidy.py's; each runs the tool as a process on a scratch temp root, HOME, config dir and process table
# (InUse's cases of a real process read the real one),
# in an environment of its own, so its classes run side by side.
#   bash modules/wharf-runs/tests/test_scratch_tidy.sh
set -u
. "$(cd "$(dirname "$0")" && pwd)/cached_start.sh"   # the Python tools below start from the bytecode cache
D="$(cd "$(dirname "$0")" && pwd)"
T="$(mktemp -d)" && [ -n "$T" ] || { echo "  FAIL no scratch folder"; exit 1; }
trap 'rm -rf "$T"' EXIT
fails=0 pids=""
# every class but the bases, Case and those that start with _: one that holds no case fails, so none is left out unsaid
classes="$(sed -n -e '/^class Case(/d' -e 's/^class \([A-Za-z][A-Za-z0-9_]*\)(.*/\1/p' "$D/test_scratch_tidy.py")"
[ -n "$classes" ] || { echo "  FAIL no classes in test_scratch_tidy.py"; exit 1; }
for c in $classes; do
  python3 -B "$D/test_scratch_tidy.py" "$c" > "$T/$c.log" 2>&1 &
  pids="$pids $c:$!"
done
for cp in $pids; do
  wait "${cp#*:}"; rc=$?
  cat "$T/${cp%%:*}.log"
  if [ "$rc" = 0 ] && ! grep -q '^Ran 0 tests' "$T/${cp%%:*}.log"; then echo "  ok   ${cp%%:*}"; else echo "  FAIL ${cp%%:*} (exit $rc)"; fails=$((fails + 1)); fi
done
[ "$fails" = 0 ] && echo "all passed" || { echo "$fails failed"; exit 1; }

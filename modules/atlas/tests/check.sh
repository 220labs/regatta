#!/usr/bin/env bash
# atlas's check: the docs map (docs-index), routines kept in git (routine), and the module's own
# cases — the core and peers found from a module path (G19, G20), the bulletin, knowledge-commit's
# refusals and its landing without wharf; knowledge-home on fixtures; linked-notes on scratch clones. Scratch paths only; no network.
#   bash modules/atlas/tests/check.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "atlas's check" "$0" ${1+"$@"} || exit 2
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
for s in docs-index routine atlas knowledge-home memory-twins linked-notes layer-check; do
  echo "== $s"
  bash "$D/$s.sh" || rc=1
done
exit $rc

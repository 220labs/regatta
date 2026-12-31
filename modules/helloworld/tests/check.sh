#!/usr/bin/env bash
# helloworld's check: the publish gate's suite (every scan pattern planted once, publish and
# publish --pr against local bare repos and a fake gh), name-check's (a local stub answers for
# every registry), and publish reporting. Scratch paths only; no external network.
#   bash modules/helloworld/tests/check.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "helloworld's check" "$0" ${1+"$@"} || exit 2
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
for s in helloworld name-check; do
  echo "== $s"
  bash "$D/$s.sh" || rc=1
done
echo "== publish reporting"
python3 -B "$D/publish-report.py" || rc=1
echo "== release"
python3 -B "$D/release.py" || rc=1
exit $rc

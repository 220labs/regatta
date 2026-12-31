#!/usr/bin/env bash
# aurora's check: the suite's one day (midnight), weekly-run and install.sh, then week-digest's fence, scope-pass (one scope's pass), weekly-run (the proof by cycle, over two hosts' records), pass-claim (its start under a claim), scope-wall (the weekly council's writable boundary), scope-council (its roster, its evidence and its scope owner) and evolve's probes, its S3 verbs (coverage, conformance, the schemas) and its people lens, under a scratch HOME and config dir (no network, no claude).
#   bash modules/aurora/tests/check.sh
# scope-wall and scope-council run peers' code, modules/wharf/bin/council and modules/wharf-runs/bin/harness, and scope-council reads
# modules/lighthouse/bin/account's words: named here so CI's scope sees it.
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; [ -n "$_SL" ] && [ -f "$_SL" ] && . "$_SL" || exit 2
type launcher_sentinel_wrap >/dev/null 2>&1 && launcher_sentinel_wrap "aurora's check" "$0" ${1+"$@"} || exit 2
D="$(cd "$(dirname "$0")" && pwd)"
# One day for the whole suite: the cases read the day or the week once and a tool reads it again later, so a midnight
# between the two (00:00 UTC in CI) failed them. A fixed zone in which it is now 12:xx, as wharf-runs' pin_midday
# (config_fixture.sh), for the shell's `date` and every Python child alike; tests/midnight.sh holds it.
TZ="MIDDAY$(printf '%+d' $((10#$(date -u +%H) - 12)))"; export TZ
rc=0
for s in midnight aurora week-digest memory-diff scope-pass weekly-run pass-claim scope-wall scope-council evolve evolve-schemas evolve-pass evolve-reconcile evolve-meta evolve-people; do
  echo "== $s"
  bash "$D/$s.sh" || rc=1
done
exit $rc

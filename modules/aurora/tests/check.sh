#!/usr/bin/env bash
# aurora's check: weekly-run and install.sh, then week-digest's fence, scope-pass (one scope's pass), weekly-run (the proof by cycle, over two hosts' records), scope-wall (the weekly council's writable boundary), scope-council (its roster, its evidence and its scope owner) and evolve's probes, its S3 verbs (coverage, conformance, the schemas) and its people lens, under a scratch HOME and config dir (no network, no claude).
#   bash modules/aurora/tests/check.sh
# scope-wall and scope-council run peers' code, modules/wharf/bin/council and modules/wharf-runs/bin/harness, and scope-council reads
# modules/lighthouse/bin/account's words: named here so CI's scope sees it.
set -u
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
for s in aurora week-digest memory-diff scope-pass weekly-run scope-wall scope-council evolve evolve-schemas evolve-pass evolve-reconcile evolve-meta evolve-people; do
  echo "== $s"
  bash "$D/$s.sh" || rc=1
done
exit $rc

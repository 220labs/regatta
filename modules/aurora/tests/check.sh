#!/usr/bin/env bash
# aurora's check: weekly-run and install.sh, then week-digest's fence, scope-pass (one scope's pass), scope-wall (the weekly council's writable boundary) and evolve's probes and its S3 verbs (coverage, conformance, the schemas), under a scratch HOME and config dir (no network, no claude).
#   bash modules/aurora/tests/check.sh
# scope-wall runs peers' code, modules/wharf/bin/council and modules/wharf-runs/bin/harness: named here so CI's scope sees it.
set -u
D="$(cd "$(dirname "$0")" && pwd)"
rc=0
for s in aurora week-digest memory-diff scope-pass scope-wall evolve evolve-schemas evolve-pass evolve-reconcile evolve-meta; do
  echo "== $s"
  bash "$D/$s.sh" || rc=1
done
exit $rc

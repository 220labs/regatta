#!/usr/bin/env bash
# bin/agy-proof on a scratch HOME: a stand-in for the Antigravity UI runs the hooks a made project names, as the
# vendor's docs say it does, under a stub `ps` that puts them in an app bundle. No Antigravity, no login, no network.
#   bash modules/lighthouse/tests/agy_proof.sh
set -u
export PYTHONDONTWRITEBYTECODE=1
exec python3 "$(cd "$(dirname "$0")" && pwd)/agy_proof_test.py"

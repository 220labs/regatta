#!/usr/bin/env bash
# `vendor-hooks profile` on a scratch HOME: the rows a person reads before editing in Antigravity's UI, with the guards
# really run and agy-proof reading a stand-in app and records. No Antigravity, no login, no network.
#   bash modules/lighthouse/tests/agy_profile.sh
set -u
export PYTHONDONTWRITEBYTECODE=1
exec python3 "$(cd "$(dirname "$0")" && pwd)/agy_profile_test.py"

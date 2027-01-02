#!/usr/bin/env bash
# Lighthouse's billing-unlink Cloud Run function (spend-guard S4): zero, forecast, positive (disarmed and armed),
# wrong source, mixed scope, replay, partial success, already unlinked, access refusal, retry, API client contract
# and IAM role specification. Pure stand-ins, no network, no cloud calls.
#   bash modules/lighthouse/tests/billing_unlink.sh
set -u
export PYTHONDONTWRITEBYTECODE=1
exec python3 "$(cd "$(dirname "$0")" && pwd)/billing_unlink_test.py"

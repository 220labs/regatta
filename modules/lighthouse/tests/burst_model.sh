#!/usr/bin/env bash
# lighthouse's bin/burst-model and lib/burst_model.py: the utilization model's cases (burst_model_test.py), on a
# made-up log and roster. No network, no cloud, no GitHub.
#   bash modules/lighthouse/tests/burst_model.sh
set -u
C="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONDONTWRITEBYTECODE=1
python3 "$C/tests/burst_model_test.py"

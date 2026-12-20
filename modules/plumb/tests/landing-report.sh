#!/usr/bin/env bash
# Synthetic GitHub responses only; no network, host config or git writes.
set -eu
D="$(cd "$(dirname "$0")" && pwd)"
PYTHONDONTWRITEBYTECODE=1 python3 "$D/landing_report.py"

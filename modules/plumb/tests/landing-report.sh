#!/usr/bin/env bash
# Synthetic GitHub responses and scratch git replays; no network or host config.
set -eu
D="$(cd "$(dirname "$0")" && pwd)"
PYTHONDONTWRITEBYTECODE=1 python3 "$D/landing_report.py"

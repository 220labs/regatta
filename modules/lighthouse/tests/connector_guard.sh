#!/usr/bin/env bash
# Offline connector verdicts, real scope/start rules, and hook matcher isolation.
set -eu
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/user" "$T/config"
export HOME="$T/user" REGATTA_CONFIG="$T/config" PYTHONDONTWRITEBYTECODE=1
python3 "$(dirname "$0")/connector_guard_test.py" "$T"

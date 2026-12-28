#!/usr/bin/env bash
# lighthouse's bin/careen and lib/careen.py: the roll's rule and `careen plan`'s cases (careen_test.py), on made-up
# nodes and readings. No network, no cloud, no ssh.
#   bash modules/lighthouse/tests/careen.sh
set -u
C="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d "${TMPDIR:-/tmp}/careen.XXXXXX") || exit 1
trap 'rm -rf "$T"' EXIT
mkdir "$T/user" "$T/config" || exit 1
export PYTHONDONTWRITEBYTECODE=1 HOME="$T/user" REGATTA_CONFIG="$T/config"
python3 "$C/tests/careen_test.py"

#!/usr/bin/env bash
# lighthouse's bin/careen, lib/careen.py and lib/careen_live.py: the roll's rule, the verbs and the live readers (careen_test.py), on made-up
# nodes, readings and stand-in programs. No network, no cloud, no ssh.
#   bash modules/lighthouse/tests/careen.sh
set -u
C="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d "${TMPDIR:-/tmp}/careen.XXXXXX") || exit 1
trap 'rm -rf "$T"' EXIT
mkdir "$T/user" "$T/config" || exit 1
export PYTHONDONTWRITEBYTECODE=1 HOME="$T/user" REGATTA_CONFIG="$T/config"
python3 "$C/tests/careen_test.py" || exit $?
python3 "$C/tests/careen_hands_test.py" || exit $?
python3 "$C/tests/careen_roll_test.py"

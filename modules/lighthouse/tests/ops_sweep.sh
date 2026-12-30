#!/usr/bin/env bash
# lighthouse's `ops sweep` (lib/ops_sweep.py; issue-loop S30): the cases are ops_sweep.py's, on stand-ins for GitHub and
# the queue in its own process. Nothing live is read.
#   bash modules/lighthouse/tests/ops_sweep.sh
set -eu
C="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d) || exit 2
[ -n "$T" ] && [ -d "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
export HOME="$T/hm" REGATTA_CONFIG="$T/config"
mkdir -p "$HOME" "$T/config"
python3 "$C/tests/ops_sweep.py" "$C/bin/ops" "$T"

#!/usr/bin/env bash
# lighthouse's `ops judge` (lib/ops_judge.py; issue-loop S28): the cases are ops_judge.py's, on stand-ins for GitHub and
# the vendors, over scratch git repositories. Nothing live is read.
#   bash modules/lighthouse/tests/ops_judge.sh
set -eu
C="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d) || exit 2
[ -n "$T" ] && [ -d "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
export HOME="$T/hm" REGATTA_CONFIG="$T/config"
mkdir -p "$HOME" "$T/config"
python3 "$C/tests/ops_judge.py" "$C/bin/ops" "$T"

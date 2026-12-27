#!/usr/bin/env bash
# lighthouse's `ops bound` (lib/ops_bound.py; backlog-flow S3): the cases are ops_bound.py's, on a stand-in for GitHub in
# its own process. Nothing live is read.
#   bash modules/lighthouse/tests/ops_bound.sh
set -eu
C="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d) || exit 2
[ -n "$T" ] && [ -d "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
export HOME="$T/hm" REGATTA_CONFIG="$T/config"
unset LIGHTHOUSE_DESK CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED
mkdir -p "$HOME" "$T/config"
python3 "$C/tests/ops_bound.py" "$C/bin/ops" "$T"

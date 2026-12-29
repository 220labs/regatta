#!/usr/bin/env bash
# lighthouse's `ops bound` shared close, R10 logbook fence and recovery cases (ops-prune S1), the recurring prune (S2), the git readers (S3) and the judgment (S4):
# the cases are ops_prune.py's, on a strict stand-in for GitHub in its own process. Nothing live is read.
#   bash modules/lighthouse/tests/ops_prune.sh
set -eu
C="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d) || exit 2
[ -n "$T" ] && [ -d "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
export HOME="$T/hm" REGATTA_CONFIG="$T/config"
unset LIGHTHOUSE_DESK CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
mkdir -p "$HOME" "$T/config"
python3 "$C/tests/ops_prune.py" "$C/bin/ops" "$T"

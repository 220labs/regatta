#!/usr/bin/env bash
# lighthouse's `ops bound`, the readers that find a commit of main which shows a bug over (ops-prune S5–S6: a path or symbol that is gone):
# the cases are ops_prune_git.py's, on ops_prune.py's strict stand-in for GitHub, its gate and a clone of its own. Nothing live is read.
#   bash modules/lighthouse/tests/ops_prune_git.sh
set -eu
C="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d) || exit 2
[ -n "$T" ] && [ -d "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
export HOME="$T/hm" REGATTA_CONFIG="$T/config"
unset LIGHTHOUSE_DESK CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
mkdir -p "$HOME" "$T/config"
python3 "$C/tests/ops_prune_git.py" "$C/bin/ops" "$T"

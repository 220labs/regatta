#!/usr/bin/env bash
# early-redesign S22: a Claude build's road (test_claude_road.py) in a temp root, HOME and config dir of its own, its
# scratch repositories in that root too; words after the script's name pick cases.
set -eu
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d "${TMPDIR:-/tmp}/test-claude-road.XXXXXX"); T=$(cd "$T" && pwd -P); trap 'rm -rf "$T"' EXIT
export HOME="$T/home" REGATTA_CONFIG="$T/config" PYTHONPYCACHEPREFIX="$T/pycache" TMPDIR="$T"
. "$(cd "$(dirname "$0")" && pwd)/cached_start.sh"   # the Python tools below start from the bytecode cache
mkdir -p "$HOME" "$T/config"
python3 "$D/test_claude_road.py" "$D/../bin" "$T" "$@"

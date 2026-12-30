#!/usr/bin/env bash
# Tests for a long-lived `sheep wait`'s reads of sheep.json (laptop-load P13, 2026-12-15): pin_of parses the file
# only when it changed and keeps one pin, and drain_saves rewrites nothing on an empty answer. A scratch HOME, config
# and state; spacesheep is a stub. No network.
#   bash modules/keel/tests/sheep_wait.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
unset CLAUDE_CONFIG_DIR REGATTA_HOME SESSIONPIPE_STATE SESSIONPIPE_CONFIG BASH_ENV
mkdir -p "$T/home" "$T/config" "$T/state"
export HOME="$T/home" REGATTA_CONFIG="$T/config" XDG_STATE_HOME="$T/state" XDG_CONFIG_HOME="$T/xdg-config"
export MEMO_SHEEP_STATE="$T/state/memo"
python3 "$D/sheep_wait.py" || exit 1

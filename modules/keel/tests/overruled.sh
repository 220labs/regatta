#!/usr/bin/env bash
# Closed stand verdicts, scratch git repositories only; no network or caller state.
set -eu
B="$(cd "$(dirname "$0")/../bin" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
. "$B/../tests/config.sh"; keel_config "$T/config"; keel_git_config "$T/git"
export HOME="$T/house" MEMO_STATE_DIR="$T/state" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$HOME"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS CLAUDE_CODE_SESSION_ID DISPATCH_BRIEF
python3 "$B/../tests/overruled.py" "$B" "$T"

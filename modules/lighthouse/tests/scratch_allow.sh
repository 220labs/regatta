#!/usr/bin/env bash
# Scratch permission proofs, under an isolated home/config and a real git fixture.
set -eu
L="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
export HOME="$T/login" REGATTA_CONFIG="$T/config" REGATTA_STATE="$T/state"
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1 PYTHONDONTWRITEBYTECODE=1
unset CLAUDE_PROJECT_DIR REGATTA_HOME REGATTA_WORKTREE
mkdir -p "$T/login" "$T/config"
python3 "$L/tests/scratch_allow.py" "$L" "$T"

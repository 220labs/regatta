#!/usr/bin/env bash
# Scope console S2: authorized runs and queues, remote reads, health metadata; no live services.
set -eu
R="$(cd "$(dirname "$0")/../../.." && pwd)"
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
export HOME="$T/h" REGATTA_CONFIG="$T/config" REGATTA_HOME="$R" PYTHONDONTWRITEBYTECODE=1
export CLAUDE_REPOS_JSON="$T/repos.json" HOSTS_SCOPE_PEERS= PLAN_NO_HOSTS=1
unset CLAUDE_PROJECT_DIR CLAUDE_CONFIG_DIR REGATTA_LAPTOP REGATTA_LAPTOPS
mkdir -p "$HOME"
python3 "$R/modules/lighthouse/tests/scope_console_cases.py" "$R" "$T"

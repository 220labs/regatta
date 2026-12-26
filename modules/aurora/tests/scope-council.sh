#!/usr/bin/env bash
# The weekly council's roster (council-pass-redo S2, lib/scope_council.py), its cases in scope_council_cases.py: scratch
# repos and config, wharf's real council and wharf-runs' real harness, stand-ins for account and the two vendor CLIs.
# Nothing is started; no model, login or network, any OS.
#   bash modules/aurora/tests/scope-council.sh
set -u
D="$(cd "$(dirname "$0")" && pwd -P)"
T="$(mktemp -d)" && [ -n "$T" ] || exit 1
T="$(cd "$T" && pwd -P)"
trap 'rm -rf "$T"' EXIT
# the caller's own session and run marks would each refuse a pass, and its peers' overrides would stand in for theirs
for v in $(env | sed -nE 's/^((CLAUDE|REGATTA|HARNESS|COUNCIL|GATE|DISPATCH|PLAN|WEEKLY|CODEX|ACCOUNT|GIT)[A-Z0-9_]*)=.*/\1/p'); do unset "$v"; done
unset CI
export HOME="$T/h" GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1 REGATTA_CONFIG="$T/cfg" SCOPE_COUNCIL_T="$T"
export CLAUDE_REPOS_JSON="$T/repos.json" COUNCIL_ACCOUNT="$T/account" COUNCIL_AGY="$T/agy" HARNESS_CODEX="$T/codex"
mkdir -p "$HOME" "$T/cfg/regatta"
printf '[user]\n\tname = t\n\temail = t\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
# the Codex arm on the runner's road: a host with a `codex` user would take it by default and ask sudo for real
HN="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())' "$D/../../regatta/hooks")" && [ -n "$HN" ] || exit 1
echo "$HN:-" > "$T/cfg/regatta/council-codex-user"
python3 "$D/scope_council_cases.py"

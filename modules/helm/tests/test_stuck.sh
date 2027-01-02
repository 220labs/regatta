#!/usr/bin/env bash
# Stuck-ships S8: real lander store and git branches; synthetic GitHub and dispatch only.
set -u
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d) || exit 2
trap 'rm -rf "$T"' EXIT
. "$D/config_fixture.sh"
fixture_config "$T/config" || exit 2
unset CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS
unset AUTOFINISH_CALLER_UNATTENDED AUTOFINISH_API_STUB SKIPPER_SCOPE SKIPPER_GEN SKIPPER_ACCOUNT
for v in $(env | sed -n 's/^\(DISPATCH_[A-Za-z0-9_]*\)=.*/\1/p') $(env | sed -n 's/^\(RUN_SEED_[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
export HOME="$T/fixhome" STALLS_STATE_DIR="$T/tick" STALLS_LOG="$T/stalls.jsonl" AUTOFINISH_STATE_DIR="$T/lander"
export CLAUDE_REPOS_JSON="$T/registry.json" PLAN_HOST=testhost AUTOFINISH_HOST=testhost
export PYTHONDONTWRITEBYTECODE=1 GIT_CONFIG_GLOBAL="$T/gitconfig"
mkdir -p "$HOME" "$STALLS_STATE_DIR" || exit 2
printf '[user]\n name = t\n email = t@t\n[init]\n defaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
printf '{"repos": {}, "scopes": {}, "machine_account": "machine-bot"}\n' > "$CLAUDE_REPOS_JSON"
python3 -B "$D/stuck_cases.py" "$T" && python3 -B "$D/topic_cases.py" "$T"

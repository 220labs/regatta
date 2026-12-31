#!/usr/bin/env bash
# knowledge-numbers' cases on synthetic transcripts and stub peer tools, under a HOME and config of their own; no network.
set -eu
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d) || exit 1
[ -n "$T" ] || exit 1
T="$(cd "$T" && pwd -P)"
trap 'rm -rf "$T"' EXIT
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR
unset CLAUDE_CODE_SESSION_ID CLAUDE_UNATTENDED CLAUDE_CODE_DISABLE_BACKGROUND_TASKS REGATTA_UNATTENDED
export REGATTA_CONFIG="$T/config" HOME="$T/kn-user" CLAUDE_REPOS_JSON="$T/repos.json"
export ACCOUNTS_FILE="$T/no-accounts" KNOWLEDGE_NUMBERS_ROOT="$T/code" ATLAS_RECORDS="$T/no-records"
export PYTHONDONTWRITEBYTECODE=1
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
printf '[user]\n\tname = Suite\n\temail = suite\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
mkdir -p "$T/config" "$T/kn-user/projects" "$T/code"
python3 "$D/knowledge_numbers_cases.py" "$T" "$D/../bin/knowledge-numbers"

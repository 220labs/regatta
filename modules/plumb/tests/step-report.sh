#!/usr/bin/env bash
# step-report's cases on a synthetic registry and logs, under a HOME and config of their own; no network, no model.
set -eu
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d) || exit 1
trap 'rm -rf "$T"' EXIT
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_COMMON_DIR   # a hook's name the caller's repository, over `git -C`
T="$(cd "$T" && pwd -P)"
export REGATTA_CONFIG="$T/config" HOME="$T/Fixture-user" CLAUDE_REPOS_JSON="$T/repos.json" PYTHONDONTWRITEBYTECODE=1
export GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1
printf '[user]\n\tname = Suite\n\temail = suite\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
mkdir -p "$T/Fixture-user/projects"
python3 "$D/step_report_cases.py" "$T" "$D/../bin/step-report"
python3 "$D/step_outcomes_cases.py" "$T" "$D/../bin/step-report"
python3 "$D/step_timeline_cases.py" "$D/../lib"
python3 "$D/step_verdict_cases.py" "$D/../lib"
python3 "$D/step_publish_cases.py" "$T" "$D/../bin/step-report"

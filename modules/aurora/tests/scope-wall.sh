#!/usr/bin/env bash
# The weekly council's writable boundary (council-pass-redo S1): wharf's real box copy behind the core's real fence, two
# shell stand-ins for the vendor CLIs. The cases are scope_wall_cases.py's. Containment is proved on a Mac alone, outside
# any vendor sandbox, where a skip is a failure; off a Mac a green run's last line says it was not proved. Scratch dirs only.
#   bash modules/aurora/tests/scope-wall.sh
set -u
D="$(cd "$(dirname "$0")" && pwd -P)"
T="$(mktemp -d)" && [ -n "$T" ] || exit 1
T="$(cd "$T" && pwd -P)"
trap 'rm -rf "$T"' EXIT
for v in $(env | sed -n 's/^\(COUNCIL_[A-Z0-9_]*\)=.*/\1/p; s/^\(HARNESS_[A-Z0-9_]*\)=.*/\1/p; s/^\(GIT_[A-Z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset CLAUDE_CONFIG_DIR CODEX_HOME CLAUDE_REPOS_JSON
export HOME="$T/h" GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1 REGATTA_CONFIG="$T/cfg"
# TMPDIR stays the caller's: the start probe binds a unix socket under it, near macOS's 104-byte path cap
export COUNCIL_TMP="$T/runs" SCOPE_WALL_T="$T" REGATTA_FENCE_HOLDERS="$T/holders-none"
mkdir -p "$HOME" "$T/cfg"
: > "$REGATTA_FENCE_HOLDERS"   # the start probe reads every process of this login; stand-ins reach no vendor
printf '[user]\n\tname = t\n\temail = t\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
python3 "$D/scope_wall_cases.py"

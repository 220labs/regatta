#!/usr/bin/env bash
# lighthouse's lib/ops_scopes.py (docs/issue-desk-one-scope-2027-01-01.md S7): a confidential scope's issues leave nothing in
# the desk's shared log dir, in-process on a stand-in GitHub and gate. No network; scratch HOME, config and log dirs.
#   bash modules/lighthouse/tests/ops_scopes.sh
set -u
for v in $(env | sed -n 's/^\(CLAUDE[A-Za-z0-9_]*\)=.*/\1/p'); do unset "$v"; done
unset REGATTA_UNATTENDED LIGHTHOUSE_DESK REGATTA_HOME REGATTA_OVERLAY BEACON_CONFIG
C="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d) || exit 2
[ -n "$T" ] && [ -d "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
export HOME="$T/hm" REGATTA_CONFIG="$T/config"
mkdir -p "$HOME" "$T/config/regatta" "$T/config/lighthouse" "$T/config/helm"
printf '%s\n' "$T/logs" > "$T/config/regatta/log-dir"
printf '%s\n' "$T/projects" > "$T/config/regatta/projects"
: > "$T/config/regatta/guarded"
printf '%s\n' acme/logbook > "$T/config/helm/logbook-repo"
echo '{"repos": ["*"]}' > "$T/config/lighthouse/ops.json"
python3 "$C/tests/ops_scopes_cases.py" "$C/bin/ops" "$T"

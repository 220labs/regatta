#!/usr/bin/env bash
# crew-report's hours: launchers' prompts, reply reading, one clock, the overhead spread and the owner's lines, on
# synthetic transcripts under a HOME and config of its own. Every name is made up.
#   bash modules/plumb/tests/crew-report-hours.sh
set -eu
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d) || exit 1
trap 'rm -rf "$T"' EXIT
export PYTHONDONTWRITEBYTECODE=1 TZ=UTC
export CREW_REPORT_NO_DRAIN=1 CREW_REPORT_KEEL=none CREW_REPORT_PUBLISH=none CREW_REPORT_USAGE_REPORT=none
unset CLAUDE_CONFIG_DIR CREW_REPORT_CONFIG REGATTA_LEGACY REGATTA_HOME CLAUDE_CODE_SESSION_ID
python3 "$D/crew_report_hours_cases.py" "$T" "$D/../bin/crew-report"

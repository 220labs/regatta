#!/usr/bin/env bash
# Tests for hooks/sheep_gate.py's board rows (sheep-row-name-and-close, 2026-12-23): a vendor session its launcher
# named shows that name from its first event, and a session fenced after it had sent something is ended once, with no
# text. The gate runs in front of a stand-in for sessionpipe's worker (sheep_row_worker.js), which writes the outbox a
# sink would be sent. The fence itself is sheep_gate.sh's. A scratch HOME and config dir; no network.
#   bash modules/keel/tests/sheep_row.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
# what the gate reads of its caller's environment (sheep_row_cases.py sets HOME, the config dir and the state dir itself)
unset CLAUDE_REPOS_JSON CLAUDE_PROJECT_DIR REGATTA_HOME PLAN_HARNESS REGATTA_COUNCIL_ARM
unset PLAN_SESSION_NAME PLAN_SESSION_LAUNCH SESSIONPIPE_SOCKET SESSIONPIPE_STATE SHEEP_POLICY_HOME CLAUDE_CODE_HOST_SESSION_ID
unset BASH_ENV   # a CI job's PATH, re-read by every bash stub (keel.sh says why)
command -v node >/dev/null 2>&1 || { echo "sheep_row: sessionpipe requires Node, none on PATH"; exit 1; }
fails=0; pids=()
for g in name close edges settle queue; do   # each on its own scratch home: side by side
  python3 "$D/sheep_row_cases.py" "$T" "$g" > "$T/$g.out" 2>&1 & pids+=($!)
done
i=0
for g in name close edges settle queue; do
  wait "${pids[$i]}" || fails=$((fails+1)); i=$((i+1)); echo "-- $g"; cat "$T/$g.out"
done
if [ "$fails" -eq 0 ]; then echo "sheep_row: all ok"; else echo "sheep_row: $fails group(s) failing"; exit 1; fi

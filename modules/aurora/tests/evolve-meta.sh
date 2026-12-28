#!/usr/bin/env bash
# evolve meta (Evolve S13): the weekly review of the loop's own slices. The cases are evolve_meta_cases.py's, run in
# four parts at once; what only a Mac can show (the sandbox's denials) is the probe's, before a vendor's first slice.
# Scratch dirs only; no network, no model, any OS.
#   bash modules/aurora/tests/evolve-meta.sh
set -u
D="$(cd "$(dirname "$0")" && pwd -P)"
T="$(mktemp -d)" && [ -n "$T" ] || exit 1
T="$(cd "$T" && pwd -P)"
trap 'rm -rf "$T"' EXIT
export HOME="$T/h" TMPDIR="$T/tmp" GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1 REGATTA_CONFIG="$T/cfg"
unset CLAUDE_UNATTENDED REGATTA_UNATTENDED CLAUDE_REPOS_JSON EVOLVE_STATE EVOLVE_SCOPE_PASS PLUMB_STATE ASKS_STATE
unset NORTH_STAR CLAUDE_BIN GATE_TABLE GATE_LOG
mkdir -p "$HOME" "$TMPDIR" "$T/cfg"
printf '[user]\n\tname = t\n\temail = t\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
pids=""
for i in 1 2 3 4; do
  python3 "$D/evolve_meta_cases.py" --part "$i/4" > "$T/part$i" 2>&1 &
  pids="$pids $!"
done
rc=0; i=0
for p in $pids; do
  i=$((i + 1))
  wait "$p" || rc=1
  sed 's/^/  /' "$T/part$i"
done
[ "$rc" = 0 ] && echo "all passed"
exit "$rc"

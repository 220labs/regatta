#!/usr/bin/env bash
# The weekly council's roster (council-pass-redo S2, lib/scope_council.py; scope_council_cases.py), its evidence (S3,
# lib/scope_packet.py; scope_packet_cases.py), the arms' papers for the pen (S8, the same file; scope_papers_cases.py),
# its scope owner (S4, lib/scope_owner.py; scope_owner_cases.py),
# that owner's supervisor (S11, lib/scope_supervisor.py and .sh; scope_supervisor_cases.py), its parallel arm
# supervision (S6, lib/scope_council.py; scope_supervision_cases.py) and the recovery of one that died (S7,
# lib/scope_recovery.py; scope_recovery_cases.py):
# scratch repos and config, wharf's real council, wharf-runs' real harness, the real evolve and scope-pass, stand-ins
# for account and the two vendor CLIs.
# Nothing is started; no model, login or network, any OS.
#   bash modules/aurora/tests/scope-council.sh
set -u
D="$(cd "$(dirname "$0")" && pwd -P)"
R="$(mktemp -d)" && [ -n "$R" ] || exit 1
R="$(cd "$R" && pwd -P)"
trap 'rm -rf "$R"' EXIT
# the caller's own session and run marks would each refuse a pass, and its peers' overrides would stand in for theirs
for v in $(env | sed -nE 's/^((AURORA|CLAUDE|REGATTA|HARNESS|COUNCIL|GATE|DISPATCH|PLAN|WEEKLY|CODEX|ACCOUNT|GIT|EVOLVE|ATLAS|USAGE|ASKS|SCOPE)[A-Z0-9_]*)=.*/\1/p'); do unset "$v"; done
unset CI
cases() (   # cases <roster|owner|sup|rec|papers|0|1|2|3>: roster, owner+supervisor, S6 parallel supervision, recovery, papers, or a quarter of packet
  T="$R/$1"
  export HOME="$T/h" GIT_CONFIG_GLOBAL="$T/gitconfig" GIT_CONFIG_NOSYSTEM=1 REGATTA_CONFIG="$T/cfg" SCOPE_COUNCIL_T="$T"
  export CLAUDE_REPOS_JSON="$T/repos.json" COUNCIL_ACCOUNT="$T/account" COUNCIL_AGY="$T/agy" HARNESS_CODEX="$T/codex"
  mkdir -p "$HOME" "$T/cfg/regatta"
  printf '[user]\n\tname = t\n\temail = t\n[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"
  if [ "$1" = owner ]; then
    rc=0
    python3 "$D/scope_owner_cases.py" || rc=1
    python3 "$D/scope_supervisor_cases.py" || rc=1
    exit "$rc"
  fi
  if [ "$1" = sup ]; then
    exec python3 "$D/scope_supervision_cases.py"
  fi
  if [ "$1" = rec ]; then
    exec python3 "$D/scope_recovery_cases.py"
  fi
  if [ "$1" = papers ]; then
    exec python3 "$D/scope_papers_cases.py"
  fi
  # the Codex arm on the runner's road: a host with a `codex` user would take it by default and ask sudo for real
  HN="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import common; print(common.host_name())' "$D/../../regatta/hooks")" && [ -n "$HN" ] || exit 1
  echo "$HN:-" > "$T/cfg/regatta/council-codex-user"
  if [ "$1" != roster ]; then   # what evolve and scope-pass read besides
    mkdir -p "$T/log" "$T/cfg/atlas"
    echo "$T" > "$T/cfg/regatta/projects"
    echo "$T/log" > "$T/cfg/regatta/log-dir"
    printf 'vault\n%s\n' "$T/vault" > "$T/cfg/atlas/vault"
    export SCOPE_PACKET_PART="$1/4"
    exec python3 "$D/scope_packet_cases.py"
  fi
  exec python3 "$D/scope_council_cases.py"
)
pids=""
for k in owner sup rec papers 0 1 2 3; do cases "$k" > "$R/$k.out" 2>&1 & pids="$pids $!"; done
rc=0
cases roster || rc=1
for p in $pids; do wait "$p" || rc=1; done
cat "$R/owner.out" "$R/sup.out" "$R/rec.out" "$R/papers.out" "$R"/[0-3].out
exit $rc

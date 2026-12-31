# shellcheck shell=bash
# tier_skip.sh — the suites a shard's job leaves out: a build round's Linux check runs what the change touches, and the
# landing check runs every suite. Sourced by check.sh, whose `--shard` runs alone read it.
#   TIER_LEFT   `<suite><TAB><why>` a line, from the check's planner (.github/ci/tiers.py, where a checkout has it).
#               Unset or empty, nothing is left out: a landing check, main's runs, a whole line and a run by hand never set it.
# The planner leaves a suite out of a shard only where check.sh names this file, so a checkout without it runs the
# shard whole. Every suite left out prints its reason, and the count at the end: a shard's green never hides a skip.
TIER_LINES="${TIER_LEFT:-}"
unset TIER_LEFT   # a suite that runs a check.sh of its own must not inherit this run's list

tier_why() {   # <suite>: 0 and its reason where this run leaves it out; 1 where it runs
  local name why
  while IFS=$'\t' read -r name why; do
    [ -n "$name" ] && [ "$name" = "$1" ] || continue
    echo "${why:-no reason given}"
    return 0
  done <<< "$TIER_LINES"
  return 1
}

tier_count() {   # <suite or part>…: the line that ends a shard which left some out
  local e left=""
  for e in "$@"; do tier_why "${e%%:*}" > /dev/null && left="$left $e"; done
  [ -z "$left" ] || echo "== left out of this shard, each SKIP above with its reason:$left"
}

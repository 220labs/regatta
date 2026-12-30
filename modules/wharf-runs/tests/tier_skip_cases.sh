# shellcheck shell=bash
# shellcheck disable=SC2154  # T, D and the helpers are test_shards.sh's, which sources this
# tier_skip_cases.sh — the suites a round's shard leaves to the landing check (tier_skip.sh), sourced by test_shards.sh: its stand-in
# tree ($T/tree, each suite saying `ran:`), its run, ran and check, and $T/out are that file's.
TAB=$(printf '\t')
TIER_LEFT="test_priority${TAB}not this change's
test_lander${TAB}" run --shard queue-2
check "$?:$(ran)" "0:$(printf '%s\n' test_finish_capable test_main_red test_ship:1/2)" "a shard's job runs all but the suites TIER_LEFT names"
check "$(grep -c '^  SKIP ' "$T/out"):$(grep '^  SKIP ' "$T/out" | tr '\n' '|')" \
  "2:  SKIP test_priority: not this change's|  SKIP test_lander: no reason given|" "  each left one prints its line and its reason"
check "$(grep '^== left out' "$T/out")" "== left out of this shard, each SKIP above with its reason: test_priority test_lander" "  and the count closes the log"
TIER_LEFT="test_ship${TAB}two parts, one suite" run --shard queue-5
check "$?:$(ran):$(grep -c '^  SKIP test_ship:2/2: two parts, one suite$' "$T/out")" "0::1" "a suite in parts is left out by its name, whichever part the shard holds"
TIER_LEFT="test_lande${TAB}x" run --shard queue-2
check "$(ran | grep -c .):$(grep -c 'left out' "$T/out")" "5:0" "a name that is no suite of the shard leaves nothing out"
TIER_LEFT="test_priority${TAB}x" run
check "$?:$(ran | grep -c '^test_priority$')" "0:1" "the whole line leaves nothing out, whatever the environment holds"
# a suite that runs a check.sh of its own (this one does) must not inherit the job's list
printf '#!/bin/sh\necho "ran:test_rank${TIER_LEFT+ sees it}"\n' > "$T/tree/tests/test_rank.sh"
TIER_LEFT="test_after${TAB}x" run --shard queue-4
check "$(ran)" "$(printf '%s\n' test_finish_queue test_rank)" "a suite that runs does not see the list"
if [ -f "$D/../../../.github/ci/tiers.py" ]; then   # private: the public twin has no tiers
  python3 -B "$D/../../../.github/ci/tiers.py" lint > "$T/out" 2>&1; check "$?" 0 "the map of test tiers names this module's suites and tools as they are"
  grep '^  FAIL' "$T/out"
  # test_shards tests what leaves suites out, so no map may leave it out
  check "$(grep -c 'wharf-runs:test_shards is not in the map: it always runs' "$T/out")" 1 "  and never leaves this suite out"
fi

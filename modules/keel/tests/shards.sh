#!/usr/bin/env bash
# keel's shards lose no case and run none twice (keel-side-split, 2027-01-01). check.sh's own partition check holds the
# list of parts; this holds what each job then runs: every shard on stand-in suites against a plain run, the real
# test_lookout's sections against its parts, and the ids CI starts against the shards.
#   bash modules/keel/tests/shards.sh
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/find_core.py" --suite-lib)" || exit 2; . "$_SL"
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
unset TEST_LOOKOUT_PART KEEL_CHECK_JOBS

echo "the real check.sh over stand-in suites: each shard runs its own list, and together they are a plain run"
mkdir -p "$T/keel/tests" "$T/keel/lib" "$T/regatta/tests/lib" "$T/bin"
cp "$D/check.sh" "$T/keel/tests/"; cp "$_SL" "$T/regatta/tests/lib/suite.sh"
printf '#!/bin/sh\necho ran:plugin\n' > "$T/bin/claude"; chmod +x "$T/bin/claude"
run() { PATH="$T/bin:$PATH" KEEL_CHROME=none KEEL_CHECK_JOBS="${J:-4}" /bin/bash "$T/keel/tests/check.sh" "$@" > "$T/out" 2>&1; }
ran() { sed -n 's/^ran://p' "$T/out" | sort; }
run --list-shards; check "$?" 0 "the shards list, nothing run"
cp "$T/out" "$T/shards"
names=$(cut -f1 "$T/shards")
parts=$(cut -f2 "$T/shards" | tr ' ' '\n' | sed 's/:.*//' | sort -u)
for p in $parts; do
  v="$(printf '%s' "$p" | tr '[:lower:]-' '[:upper:]_')_PART"
  printf '#!/bin/sh\necho "ran:%s${%s:+:$%s}"\n' "$p" "$v" "$v" > "$T/keel/tests/$p.sh"
done
# plugin is no file under tests/: check.sh asks the claude CLI for it and prints its output only when it fails
rm -f "$T/keel/tests/plugin.sh"
run; check "$?" 0 "a plain run passes"
check "$(ran)" "$(printf '%s\n' "$parts" | grep -vx plugin)" "  every suite once, whole: no part asked of any"
export TEST_LOOKOUT_PART=2/4; run; unset TEST_LOOKOUT_PART
check "$(ran | grep test_lookout)" "test_lookout" "  …and whole still where the caller's shell has a part exported"
: > "$T/union"
for n in $names; do
  for J in 1 4; do
    run --shard "$n"; check "$?:$(ran | tr '\n' ' ')" \
      "0:$(awk -F'\t' -v n="$n" '$1 == n { print $2 }' "$T/shards" | tr ' ' '\n' | grep -vx plugin | sort | tr '\n' ' ')" "  $n runs its list and no more ($J at once)"
  done
  ran >> "$T/union"
done
check "$(sort "$T/union" | uniq -d)" "" "  no suite, and no part of one, in two shards"
check "$(sed 's/:.*//' "$T/union" | sort -u)" "$(printf '%s\n' "$parts" | grep -vx plugin)" "  the shards together are the plain run"
printf '#!/bin/sh\necho "ran:test_lookout:$TEST_LOOKOUT_PART"; [ "$TEST_LOOKOUT_PART" != 2/4 ]\n' > "$T/keel/tests/test_lookout.sh"
run --shard lookout-2; check "$?" 1 "  a failed part fails its shard"
run --shard lookout-3; check "$?" 0 "  and no other"
run --shard nowhere; check "$?" 2 "an unknown shard is refused"
broken() {   # NAME SED WANT: a check.sh so edited refuses to list
  sed "$2" "$D/check.sh" > "$T/keel/tests/check.sh"
  cmp -s "$D/check.sh" "$T/keel/tests/check.sh" && check same edited "  the edit for [$1] took"
  run --list-shards; check "$?:$(grep -cF "$3" "$T/out")" "2:1" "refused: $1"
}
broken "a part of a suite in no shard" 's/lookout-3 lookout-4"$/lookout-3"/' "test_lookout's parts are [1/4 2/4 3/4 ], not [1/4 2/4 3/4 4/4 ]"
broken "a part of a suite in two shards" 's|echo "paste-paths owed test_lookout:1/4|& test_lookout:2/4|' "test_lookout's parts are [1/4 2/4 2/4 3/4 4/4 ]"
broken "a suite both whole and in parts" 's|echo "paste-paths owed test_lookout:1/4|& test_lookout|' "test_lookout is in 2 shards"
broken "a suite in no shard" 's|echo "paste-paths owed |echo "paste-paths |' "owed is in 0 shards"

echo "test_lookout's sections: each in one part, no case outside them"
# the judge of a suite's sections is wharf-runs' (test_queue, test_ship and test_build_review are held by it too)
cover="$D/../../wharf-runs/tests/parts_cover.py"
if [ -f "$cover" ]; then
  python3 "$cover" "$D/test_lookout.sh" TEST_LOOKOUT_PART 4 > "$T/out" 2>&1; rc=$?
  check "$rc" 0 "test_lookout's sections: $(cat "$T/out")"
else
  echo "  --   skipped: no wharf-runs beside this module"
fi
for p in 0/4 5/4 3/2 1/3 x; do
  TEST_LOOKOUT_PART="$p" bash "$D/test_lookout.sh" > "$T/out" 2>&1
  check "$?:$(grep -c '^FAIL TEST_LOOKOUT_PART must be k/n' "$T/out")" "2:1" "  TEST_LOOKOUT_PART=$p is refused"
done

echo "the ids CI starts"
ids="$D/../../../.github/ci/linux-ids"
if [ -f "$ids" ]; then
  check "$(grep '^keel-' "$ids" | sort)" "$(printf 'keel-%s\n' $names | sort)" "the Linux list names every shard and no other"
else
  echo "  --   skipped: no .github/ci/linux-ids beside this module"
fi

echo
[ "$fails" = 0 ] && echo "shards: all passed" || echo "shards: $fails FAILED"
[ "$fails" = 0 ]

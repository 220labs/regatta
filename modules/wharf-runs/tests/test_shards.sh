#!/usr/bin/env bash
# The selectors against stand-in suites: coverage, refusals, Linux proof runs and the Mac share.
# No process inspection (pgrep is a stand-in), network or real HOME; also exercise the portable fixture helpers.
set -u
_SL="$(dirname "${BASH_SOURCE[0]}")/../../regatta/tests/lib/suite.sh"; [ -f "$_SL" ] || _SL="$(python3 "$(dirname "${BASH_SOURCE[0]}")/../lib/core_path.py" --suite-lib)" || exit 2; . "$_SL"
# check.sh's own modes, from whoever started this suite: the stand-in runs below set each where meant
unset WHARF_RUNS_LINUX_PROOF WHARF_RUNS_SKIP_LINUX_OK WHARF_RUNS_CHECK_LANES TEST_DISPATCH_PART TEST_QUEUE_PART TEST_SHIP_PART TEST_VENDOR_PART NO_PART
D="$(cd "$(dirname "$0")" && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
fails=0
export HOME="$T/home"; mkdir -p "$HOME" "$T/config"
. "$D/config_fixture.sh"
printf 'caller must stay unchanged\n' > "$T/caller-gitconfig"
export GIT_CONFIG_GLOBAL="$T/caller-gitconfig"
fixture_config "$T/config"
export HOME="$T/other-home"; mkdir -p "$HOME"
git config --global user.name Moved
check "$(git config --global user.name):$(git config --global user.email):$(git config --global init.defaultBranch)" \
  "Moved:t@t:main" "the fixture's identity survives a HOME move"
check "$(cat "$T/caller-gitconfig")" "caller must stay unchanged" "the caller's global config is untouched"
printf 'busy\n' > "$T/edit"; sedi 's/busy/idle/' "$T/edit"
check "$(cat "$T/edit"):$([ -e "$T/edit.bak" ] && echo backup || echo clean)" "idle:clean" "portable sed edits and removes its backup"
check "$(TZ=UTC dateat 0 +%Y-%m-%d)" "1970-01-01" "an epoch formatted by BSD or GNU date"
in2() { python3 -c 'import datetime; print((datetime.date.today()+datetime.timedelta(days=2)).isoformat())'; }
before="$(in2)"; got="$(days_from_now 2)"; after="$(in2)"   # either side of a midnight the call may straddle
check "$([ "$got" = "$before" ] || [ "$got" = "$after" ] && echo yes || echo "$got")" yes "relative calendar days"
python3 -c 'import plistlib,sys; plistlib.dump(dict(ProgramArguments=["a", "--after", "b"]), open(sys.argv[1], "wb"))' "$T/p.plist"
check "$(plistget "$T/p.plist" ProgramArguments)" '["a","--after","b"]' "plist assertions use the same compact JSON on both OSes"

mkdir -p "$T/tree/tests" "$T/tree/bin" "$T/stub"
cat > "$T/stub/ps" <<'SH'
#!/bin/sh
[ "$#" = 4 ] && [ "$1" = -o ] && [ "$2" = lstart= ] && [ "$3" = -p ] && [ "$4" -gt 0 ] || exit 64
case "${TEST_PS:-}" in deny) exit 1;; empty) exit 0;; esac
printf 'Mon Jan  1 00:00:00 2001\n'
SH
chmod +x "$T/stub/ps"; export PATH="$T/stub:$PATH"
require_process_probe probe > "$T/probe" 2>&1
check "$?" 0 "the process probe uses the arguments the real ps requires"
TEST_PS=deny require_process_probe probe > "$T/probe" 2>&1
check "$?" 2 "denied process inspection refuses a suite before its assertions"
check "$(cat "$T/probe")" "  FAIL probe: cannot read this test process with ps; process inspection is required" "the refusal names the missing capability"
# check.sh's failure summary keeps a line by this rule (its awk): a refusal that misses it reaches the summary as "exit 2" alone
check "$(grep -cE '^[[:space:]]*(FAIL|ERROR)([[:space:]:]|$)' "$T/probe")" 1 "the process refusal reaches check.sh's failure summary"
TEST_PS=empty require_process_probe probe > "$T/probe" 2>&1
check "$?" 2 "an empty ps answer cannot pass process assertions"
rm -f "$T/stub/ps"
require_tool probe sh "why" > "$T/probe" 2>&1
check "$?" 0 "a host tool on PATH passes"
require_tool probe no-such-tool-here "its window cases read it" > "$T/probe" 2>&1
check "$?" 2 "a missing host tool refuses a suite before its assertions"
check "$(cat "$T/probe")" "  FAIL probe: no-such-tool-here is not on PATH; its window cases read it" "the refusal names the tool and why"
check "$(grep -cE '^[[:space:]]*(FAIL|ERROR)([[:space:]:]|$)' "$T/probe")" 1 "the tool refusal reaches check.sh's failure summary"
mkdir -p "$T/regatta/tests/lib"
cp "$_SL" "$T/regatta/tests/lib/suite.sh"
cp "$D/check.sh" "$T/tree/tests/check.sh"; cp "$D/suites" "$D/tier_skip.sh" "$T/tree/tests/"
runner="$T/tree/tests/check.sh"
bash "$runner" --list-shards > "$T/shards"
check "$?" 0 "listing shards needs no suite execution"
all="$(cut -f2 "$T/shards" | tr ' ' '\n' | sort)"
check "$(printf '%s\n' "$all" | uniq -d)" "" "shards have no overlapping suites"
# test_dispatch runs in four parts (`test_dispatch:k/4`, TEST_DISPATCH_PART), a shard each; a run of it whole is one suite
check "$(printf '%s\n' "$all" | grep '^test_dispatch:' | tr '\n' ' ')" "test_dispatch:1/4 test_dispatch:2/4 test_dispatch:3/4 test_dispatch:4/4 " "test_dispatch is four parts, one per shard"
check "$(printf '%s\n' "$all" | grep -E '^test_(queue|vendor):' | tr '\n' ' ')" "test_queue:1/2 test_queue:2/2 test_vendor:1/3 test_vendor:2/3 test_vendor:3/3 " "two queue and three vendor parts, one per shard"
allbase="$(printf '%s\n' "$all" | sed 's/:.*//' | sort -u)"
printf '#!/bin/sh\nprintf "%%s\\n" "$TEST_OS"\n' > "$T/stub/uname"; chmod +x "$T/stub/uname"
for s in $all; do   # a stand-in says which part of its suite it was asked for; a suite in no parts reads no variable
  v=NO_PART; case "$s" in *:*) v="$(printf %s "${s%%:*}" | tr '[:lower:]' '[:upper:]')_PART" ;; esac
  printf '#!/bin/sh\necho "ran:%s${%s:+:$%s}"\n' "${s%%:*}" "$v" "$v" > "$T/tree/tests/${s%%:*}.sh"
done
export PATH="$T/stub:$PATH" TEST_OS=Linux
run() { bash "$runner" "$@" > "$T/out" 2>&1; }
ran() { sed -n 's/^ran://p' "$T/out" | sort; }
for shard in $(cut -f1 "$T/shards"); do
  case "$shard" in macos|macos-*) continue;; esac
  WHARF_RUNS_LINUX_PROOF=1 run --shard "$shard"; check "$?" 0 "Linux proof selector: $shard exits 0"
  want="$(awk -F'\t' -v s="$shard" '$1==s {print $2}' "$T/shards" | tr ' ' '\n' | sort)"
  check "$(ran)" "$want" "  runs exactly $shard's suites, including candidates"
done
run --shard queue-1; check "$?:$(ran)" "0:test_queue:1/2" "off macOS a plain selector runs the queue shards, proven there since mac-share-speed: test_queue's first part"
run --shard queue-3; check "$?:$(ran)" "0:test_queue:2/2" "  its second part"
run --shard queue-2; check "$?:$(ran)" "0:$(printf '%s\n' test_finish_capable test_lander test_main_red test_priority test_ship:1/2)" "  the cross-project ship cases and four other suites"
run --shard queue-4; check "$?:$(ran)" "0:$(printf '%s\n' test_after test_finish_queue test_rank)" "  three in queue-4"
run --shard queue-5; check "$?:$(ran)" "0:test_ship:2/2" "  the remaining ship cases alone in queue-5"
run --shard review-1; check "$?:$(ran)" "0:test_build_review:1/2" "  test_build_review's first part alone in review-1"
run --shard review-2; check "$?:$(ran)" "0:test_build_review:2/2" "  its second part alone in review-2"
run --shard tools; check "$?:$(ran)" "0:$(printf '%s\n' cold_prompt peers test_check test_harness test_rc_hosts test_tidy)" "  and tools without it"
run --shard dispatch-3; check "$(ran)" "test_dispatch:3/4" "off macOS a plain selector runs its proven suites, a part of dispatch for its shard"
run --shard unknown; check "$?" 2 "an unknown shard is refused"
run --shard; check "$?" 2 "a missing shard name is refused"
run --list-shards extra; check "$?" 2 "extra arguments are refused"
# shellcheck source=modules/wharf-runs/tests/tier_skip_cases.sh
. "$D/tier_skip_cases.sh"
run --shard macos; check "$(ran)" "" "the macOS shard names its OS requirements on Linux"
run; check "$?" 0 "the default Linux mode still runs only proven suites"
proven="$(ran)"
check "$(printf '%s\n' "$proven" | grep -c '^test_dispatch$')" 1 "the unsharded Linux default runs dispatch, proven by #500's Linux run"
check "$(printf '%s\n' "$proven" | grep -c '^test_check_ci$')" 1 "the unsharded Linux default runs check-ci, proven since ci-parallel"
check "$(printf '%s\n' "$proven" | grep -c '^test_vendor$')" 1 "the unsharded Linux default runs vendor, proven since ci-parallel"
check "$(printf '%s\n' "$proven" | grep -c '^test_vendor_mac$')" 0 "the unsharded Linux default leaves test_vendor's Mac cases to a Mac"
check "$(printf '%s\n' "$proven" | grep -c '^test_harness$')" 1 "the unsharded Linux default runs test_harness's portable part, proven since harness-linux"
check "$(printf '%s\n' "$proven" | grep -c '^test_harness_mac$')" 0 "the unsharded Linux default leaves the macos shard's darwin parts to a Mac"
TEST_OS=Darwin WHARF_RUNS_SKIP_LINUX_OK=1 run
mac="$(ran)"
check "$(printf '%s\n' "$mac" | grep -c '^test_harness_mac$')" 1 "the unsharded Mac remainder still covers the macos shard"
check "$(printf '%s\n' "$proven" "$mac" | sort)" "$allbase" "the unsharded Linux and Mac shares cover every suite exactly once"
printf '#!/bin/sh\necho "helper: command not found" >&2\nexit 0\n' > "$T/tree/tests/test_dispatch.sh"
run --shard dispatch-1; check "$?" 1 "a hidden shell error fails a Linux shard even when its suite exits 0"

# The vendor launcher gets only the last 30 lines of a failed check. Later passing suites must not hide
# the assertion, a hidden shell error, or a failure before the lanes start.
cat > "$T/tree/tests/test_shards.sh" <<'SH'
#!/bin/sh
echo ran:test_shards
i=0
while [ "$i" -lt 100 ]; do echo "  ok   later passing assertion $i"; i=$((i + 1)); done
SH
printf '#!/bin/sh\necho "  FAIL the early assertion: expected [a] got [b]"\nexit 3\n' > "$T/tree/tests/test_dispatch.sh"
run; check "$?" 1 "an early failed suite keeps the whole check red after later passing output"
tail -30 "$T/out" > "$T/tail"
check "$(grep -cF '[test_dispatch]   FAIL the early assertion: expected [a] got [b]' "$T/tail")" 1 \
  "the launcher-sized tail names the failing suite and its earlier assertion"
check "$(grep -cE '\[test_dispatch\].*exit 3\)' "$T/tail")" 1 "the tail also keeps the failed suite's exit code"
printf '#!/bin/sh\necho "helper: command not found" >&2\nexit 0\n' > "$T/tree/tests/test_dispatch.sh"
run; check "$?" 1 "a hidden shell error keeps the whole check red after later passing output"
tail -30 "$T/out" > "$T/tail"
check "$(grep -cF '[test_dispatch] helper: command not found' "$T/tail")" 1 "the tail names the suite with a hidden shell error"
printf '#!/bin/sh\necho "ran:test_dispatch${TEST_DISPATCH_PART:+:$TEST_DISPATCH_PART}"\n' > "$T/tree/tests/test_dispatch.sh"
touch "$T/tree/bin/check"
run --shard core; check "$?" 0 "bin/check is not shadowed by suite.sh's check function"
rm -f "$T/tree/bin/check"
touch "$T/tree/bin/read"
run --shard core; check "$?" 1 "a shell builtin collision still fails before the lanes"
check "$(tail -30 "$T/out" | grep -cF 'FAIL bin/read is shadowed by read')" 1 "the tail names the shadowing builtin"
rm -f "$T/tree/bin/read"
touch "$T/tree/bin/sh"
run --shard core; check "$?" 1 "a stock-PATH collision still fails before the lanes"
check "$(tail -30 "$T/out" | grep -cF 'FAIL bin/sh is shadowed by')" 1 "the tail preserves a failure outside the lanes"
rm -f "$T/tree/bin/sh"
mkdir -p "$T/tree/lib" "$T/wharf/lib"
printf 'one\n' > "$T/tree/lib/core_path.py"; printf 'two\n' > "$T/wharf/lib/core_path.py"
run --shard core; check "$?" 1 "a core-finder mismatch still fails before the lanes"
check "$(tail -30 "$T/out" | grep -cF "FAIL lib/core_path.py differs from wharf's")" 1 "the tail preserves the finder mismatch"
rm -f "$T/tree/lib/core_path.py" "$T/wharf/lib/core_path.py"
# a long lane list never pushes the check's own failure out of the summary (round 1's review of the summary)
printf '#!/bin/sh\ni=0\nwhile [ "$i" -lt 30 ]; do echo "  FAIL lane assertion $i"; i=$((i + 1)); done\nexit 1\n' > "$T/tree/tests/test_dispatch.sh"
touch "$T/tree/bin/sh"
run; check "$?" 1 "a pre-lane failure and 30 lane failures fail the check"
check "$(tail -30 "$T/out" | grep -cF '[check] FAIL bin/sh is shadowed by')" 1 "the summary keeps the pre-lane failure past 30 lane entries"
check "$(tail -30 "$T/out" | grep -cF '[test_dispatch]   FAIL lane assertion 29')" 1 "…and the lanes' newest entry beside it"
rm -f "$T/tree/bin/sh"
printf '#!/bin/sh\necho "ran:test_dispatch${TEST_DISPATCH_PART:+:$TEST_DISPATCH_PART}"\n' > "$T/tree/tests/test_dispatch.sh"
printf '#!/bin/sh\necho ran:test_shards\n' > "$T/tree/tests/test_shards.sh"

# The real suites behind the parts (ci-shard-split, 2026-12-22): their parts add up to the whole, no case twice, read
# without running one. test_vendor lists the ids each slice would run (TEST_VENDOR_LIST), at a slice count a runner's
# quota gives and at the unset one. parts_cover.py reads the shell sections of test_queue, test_ship
# and test_build_review.
if [ -f "$D/test_vendor.sh" ]; then
  vlist() (
    set -o pipefail
    TEST_VENDOR_LIST=1 TEST_VENDOR_PART="$1" TEST_VENDOR_JOBS="$2" bash "$D/test_vendor.sh" 2>&1 | sed -n 's/^\(\[[0-9]*\] \)*case //p' | LC_ALL=C sort
  )
  vlist "" 1 > "$T/v.whole"
  check "$?" 0 "the whole vendor list ran to completion"
  check "$([ "$(wc -l < "$T/v.whole")" -gt 1000 ] && echo yes)$(uniq -d "$T/v.whole")" yes "test_vendor lists its cases whole, each once ($(wc -l < "$T/v.whole" | tr -d ' '))"
  # The old ids ran odd and even cases respectively. A cached green must still cover
  # everything left on that id, even when the next runner has a different CPU quota.
  for k in 1 2 3; do
    awk -v k="$k" '(NR % 3 == 0 ? 3 : (NR % 2 ? 1 : 2)) == k' "$T/v.whole" > "$T/want.$k"
  done
  for j in 1 3 6; do
    for k in 1 2 3; do
      vlist "$k/3" "$j" > "$T/v.$k" && cmp "$T/want.$k" "$T/v.$k"
      check "$?" 0 "  vendor-$k keeps its cases with $j worker(s) ($(wc -l < "$T/v.$k" | tr -d ' '))"
    done
    LC_ALL=C sort "$T/v.1" "$T/v.2" "$T/v.3" | cmp - "$T/v.whole"
    check "$?" 0 "  three vendor parts in $j slices each are the whole, none twice"
    if [ "$j" = 3 ]; then
      vlist 1/3 03 > "$T/v.padded" && cmp "$T/v.1" "$T/v.padded"
      check "$?" 0 "  TEST_VENDOR_JOBS=03 selects the same cases as 3"
    fi
  done
  for p in 0/2 3/2 1/0 x/2 1 1/2/2 /2; do
    TEST_VENDOR_LIST=1 TEST_VENDOR_PART="$p" bash "$D/test_vendor.sh" > "$T/out" 2>&1
    check "$?:$(grep -c '^FAIL TEST_VENDOR_PART must be k/n' "$T/out")" "2:1" "  TEST_VENDOR_PART=$p is refused"
  done
fi
if [ -f "$D/test_ship.sh" ]; then
  python3 "$D/parts_cover.py" "$D/test_ship.sh" TEST_SHIP_PART 2 > "$T/out" 2>&1; rc=$?
  check "$rc" 0 "test_ship's sections: $(cat "$T/out")"
  TEST_SHIP_PART=3/2 bash "$D/test_ship.sh" > "$T/out" 2>&1
  check "$?:$(grep -c '^FAIL TEST_SHIP_PART must be k/n' "$T/out")" "2:1" "  TEST_SHIP_PART=3/2 is refused"
fi
if [ -f "$D/test_build_review.sh" ]; then
  python3 "$D/parts_cover.py" "$D/test_build_review.sh" TEST_BUILD_REVIEW_PART 2 > "$T/out" 2>&1; rc=$?
  check "$rc" 0 "test_build_review's sections: $(cat "$T/out")"
  TEST_BUILD_REVIEW_PART=3/2 bash "$D/test_build_review.sh" > "$T/out" 2>&1
  check "$?:$(grep -c '^FAIL TEST_BUILD_REVIEW_PART must be k/n' "$T/out")" "2:1" "  TEST_BUILD_REVIEW_PART=3/2 is refused"
fi
# keel's test_lookout is held by the same judge (keel's shards.sh); a change to the judge alone starts these suites, not keel's
if [ -f "$D/../../keel/tests/test_lookout.sh" ]; then
  python3 "$D/parts_cover.py" "$D/../../keel/tests/test_lookout.sh" TEST_LOOKOUT_PART 4 > "$T/out" 2>&1; rc=$?
  check "$rc" 0 "keel's test_lookout's sections: $(cat "$T/out")"
fi
if [ -f "$D/test_queue.sh" ]; then
  python3 "$D/parts_cover.py" "$D/test_queue.sh" TEST_QUEUE_PART 2 > "$T/out" 2>&1; rc=$?
  check "$rc" 0 "test_queue's sections: $(cat "$T/out")"
  # the judge itself, on copies broken each way a hand edit could break them
  mkdir -p "$T/broken"
  broken() {   # NAME PYTHON WANT: the copy the edit makes is refused, for that reason
    python3 -c 'import sys; s = open(sys.argv[1]).read(); t = eval(sys.argv[3]); assert t != s; open(sys.argv[2], "w").write(t)' "$D/test_queue.sh" "$T/broken/q.sh" "$2"
    python3 "$D/parts_cover.py" "$T/broken/q.sh" TEST_QUEUE_PART 2 > "$T/out" 2>&1; rc=$?
    check "$rc:$(grep -c "$3" "$T/out")" "1:1" "  refused: $1"
  }
  broken "a case after the last section" 's + "check a a stray\n"' "outside every section"
  broken "a section no part runs" 's.replace("% PART_N + 1 ))", "% PART_N + 2 ))")' "section 2 runs in 0 of the 2 parts"
  broken "a part asked for inside a section" 's.replace("\nif part_on 2; then\n", "\nif part_on 2; then\n  if part_on 1; then\n  check a a lost\n  fi\n", 1)' "a part asked for outside the header"
  broken "a part read by the header's own variables" 's.replace("\nfi   # part 1\n", "\n[ \"$PART_K\" = 1 ] || PART_N=1\nfi   # part 1\n", 1)' "a part asked for outside the header"
  broken "a section left open" 's.replace("\nfi   # part 2\n", "\n", 1)' "not closed"
  for p in 0/2 3/2 2/1 1/3 x; do
    TEST_QUEUE_PART="$p" bash "$D/test_queue.sh" > "$T/out" 2>&1
    check "$?:$(grep -c '^FAIL TEST_QUEUE_PART must be k/n' "$T/out")" "2:1" "  TEST_QUEUE_PART=$p is refused"
  done
fi

# share.sh derives shard ids from check.yml's line; both Actions matrices read this list. A copy of the
# module without the repo around it (a plugin install) has no share.sh: said, as test_check.sh does.
repo="$(cd "$D/../../.." && pwd)"
if [ -f "$repo/.github/ci/share.sh" ]; then
mkdir -p "$T/share/.github/ci" "$T/share/.github/workflows" "$T/share/.circleci/parts"
cp "$repo/.github/ci/share.sh" "$T/share/.github/ci/"
cat > "$T/share/.github/workflows/check.yml" <<'YAML'
jobs:
  check:
    steps:
      - name: check
        run: |
          bash modules/wharf-runs/tests/check.sh --shard dispatch && bash modules/wharf-runs/tests/check.sh --shard pickup
YAML
printf 'wharf-runs-dispatch\nwharf-runs-pickup\n' > "$T/share/.github/ci/linux-ids"
printf 'id: [wharf-runs-dispatch, wharf-runs-pickup]\n' > "$T/share/.circleci/parts/check-linux.yml"
check "$(bash "$T/share/.github/ci/share.sh" linux-ids)" '["wharf-runs-dispatch", "wharf-runs-pickup"]' "shard selectors become distinct Linux job ids"
mkdir -p "$T/share/modules/wharf-runs/tests"
printf '#!/bin/sh\n[ "$#" = 2 ] && [ "$1" = --shard ] && [ "$2" = dispatch ] || exit 2\necho dispatched\n' > "$T/share/modules/wharf-runs/tests/check.sh"
bash "$T/share/.github/ci/share.sh" linux wharf-runs-dispatch > "$T/out" 2>&1
check "$?" 0 "a shard id runs its command with the selector intact"
check "$(grep -cx dispatched "$T/out")" 1 "the selected shard executes once"
printf 'id: [wharf-runs-dispatch]\n' > "$T/share/.circleci/parts/check-linux.yml"
bash "$T/share/.github/ci/share.sh" linux-ids > "$T/out" 2>&1
check "$?" 2 "a missing shard in CircleCI's static matrix is refused"
# A command guarded on a file (keel's and helm's: `{ [ ! -f F ] || bash <path>; }`) whose script lists shards is one id
# per shard too, the guard kept on each; `whole` still runs it once, as the line names it (suite-cap-split, 2026-12-03)
cat > "$T/share/.github/workflows/check.yml" <<'YAML'
jobs:
  check:
    steps:
      - name: check
        run: |
          { [ ! -f modules/g/hooks/gate.py ] || bash modules/g/tests/check.sh; } && { [ ! -f modules/g/hooks/gate.py ] || bash modules/g/tests/check.sh --x; }
YAML
mkdir -p "$T/share/modules/g/tests" "$T/share/modules/g/hooks"; : > "$T/share/modules/g/hooks/gate.py"
printf '#!/bin/sh\ncase "$#:$1" in\n  1:--list-shards) printf "one\\ta b\\ntwo\\tc\\n" ;;\n  2:--shard) echo "shard:$2" ;;\n  0:) echo whole ;;\n  *) echo "other:$*" ;;\nesac\n' > "$T/share/modules/g/tests/check.sh"
printf 'g-one\ng-two\n' > "$T/share/.github/ci/linux-ids"
printf 'id: [g-one, g-two]\n' > "$T/share/.circleci/parts/check-linux.yml"
check "$(bash "$T/share/.github/ci/share.sh" ids | cut -f1 | tr '\n' ' ')" "g-one g-two g " "a guarded command with shards is one id per shard; a guard around other words stays one id, the module's"
check "$(bash "$T/share/.github/ci/share.sh" ids | sed -n 2p | cut -f2)" "{ [ ! -f modules/g/hooks/gate.py ] || bash modules/g/tests/check.sh --shard two; }" "  the selector sits before the guard's close"
bash "$T/share/.github/ci/share.sh" linux g-two > "$T/out" 2>&1
check "$?:$(grep -c '^shard:two$' "$T/out")" "0:1" "  its Linux job runs that shard once"
rm -f "$T/share/modules/g/hooks/gate.py"
bash "$T/share/.github/ci/share.sh" linux g-two > "$T/out" 2>&1
check "$?:$(grep -c '^shard:' "$T/out")" "0:0" "  and passes, running nothing, where the guarded file is absent (a twin without it)"
: > "$T/share/modules/g/hooks/gate.py"
CI_SHARE_JOBS=1 bash "$T/share/.github/ci/share.sh" whole > "$T/out" 2>&1
check "$?:$(grep -c '^whole$' "$T/out"):$(grep -c '^shard:' "$T/out")" "0:1:0" "  whole runs the guarded script once, unsharded"

# The real check lines name wharf-runs once (a Mac's lanes; an older branch's check.sh), and share.sh
# expands it into one id per shard. Exercise the shares with the same stand-in suites, so CI wiring
# cannot duplicate or drop a script.
bash "$repo/.github/ci/share.sh" ids > "$T/ids"
check "$?" 0 "the wired check line has ids"
bash "$repo/.github/ci/share.sh" line "$repo" > "$T/line"
check "$?" 0 "the wired check line reads"
bash "$repo/.github/ci/share.sh" linux-ids > "$T/linux-ids"
check "$?" 0 "the wired Linux list agrees with CircleCI"
python3 - "$repo" "$T" <<'PY'
import json, pathlib, sys
repo, t = map(pathlib.Path, sys.argv[1:])
groups = [line.split("\t")[0] for line in (t / "shards").read_text().splitlines()]
commands = ["bash modules/wharf-runs/tests/check.sh --shard " + g for g in groups]
pairs = [line.split("\t", 1) for line in (t / "ids").read_text().splitlines()]
wired = [(i, c) for i, c in pairs if "modules/wharf-runs/tests/" in c]
assert wired == [("wharf-runs-" + g, c) for g, c in zip(groups, commands)], wired
plain = ["bash modules/wharf-runs/tests/check.sh"]
line = (t / "line").read_text().splitlines()
assert [c for c in line if "modules/wharf-runs/tests/" in c] == plain, line
# The root contract is private and absent from the public twin; its workflow is always present.
if (repo / "AGENTS.md").exists():
    contract = next(line for line in (repo / "AGENTS.md").read_text().splitlines() if line.startswith("- check:"))
    contract = contract.split("`", 2)[1].split(" && ")
    assert [c for c in contract if "modules/wharf-runs/tests/" in c] == plain
linux = json.loads((t / "linux-ids").read_text())
# `macos` needs a Mac; `queue` failed on Linux in #500's run (its finish-queue cases read the Mac's claim floors) until
# they judged a prepared host by stand-ins (mac-share-speed, 2026-11-06); `pickup` failed on the self-hosted runners
# while their image lacked lsof; the image has it (runner-lsof, 2026-11-06)
candidates = ["wharf-runs-" + g for g in groups if g != "macos" and not g.startswith("macos-")]
assert [i for i in linux if i.startswith("wharf-runs")] == candidates, linux
assert len(groups) == 23 and len(candidates) == 22
heavy = json.loads((repo / ".github/ci/linux-fast.json").read_text())["suites"]
assert all(i in heavy for i in candidates if i.startswith(("wharf-runs-queue-", "wharf-runs-review-", "wharf-runs-vendor-"))), heavy
# a shard on the Linux list runs LINUX_OK's suites only off macOS: one of its suites off LINUX_OK would be a
# green check-linux that ran nothing, so a suite joins LINUX_OK in the change that lists its shard
import re
linux_ok = set(re.search(r'^LINUX_OK="([^"]*)"', (repo / "modules/wharf-runs/tests/check.sh").read_text(), re.M).group(1).split())
suites = dict(line.split("\t") for line in (t / "shards").read_text().splitlines())
missing = [(i, s) for i in candidates for s in suites[i[len("wharf-runs-"):]].split() if s.split(":")[0] not in linux_ok]
assert not missing, missing
(t / "commands").write_text("\n".join(commands) + "\n")
(t / "candidates").write_text("\n".join(candidates) + "\n")
(t / "whole-line").write_text(" && ".join(plain))
share = t / "share"
(share / ".github/workflows/check.yml").write_text("jobs:\n  check:\n    steps:\n      - name: check\n        run: |\n          " + " && ".join(plain + ["bash modules/extra/tests/check.sh"]) + "\n")
(share / ".github/ci/linux-ids").write_text("\n".join(candidates) + "\n")
(share / ".circleci/parts/check-linux.yml").write_text("id: [" + ", ".join(candidates) + "]\n")
PY
check "$?" 0 "the workflow and any root contract name wharf-runs once; its ids are all 23 groups, 22 on Linux"
# Restore the script used above to demonstrate hidden errors before replaying the whole partition.
printf '#!/bin/sh\necho "ran:test_dispatch${TEST_DISPATCH_PART:+:$TEST_DISPATCH_PART}"\n' > "$T/tree/tests/test_dispatch.sh"
cp -R "$T/tree/." "$T/share/modules/wharf-runs/"
mkdir -p "$T/share/modules/regatta/tests/lib"
cp "$_SL" "$T/share/modules/regatta/tests/lib/suite.sh"
mkdir -p "$T/share/modules/extra/tests"
printf '#!/bin/sh\necho ran:uncovered\n' > "$T/share/modules/extra/tests/check.sh"
TEST_OS=Darwin bash "$T/share/.github/ci/share.sh" macos > "$T/out" 2>&1
check "$?" 0 "the Mac share executes the wired remainder"
check "$(ran)" "$(printf '%s\n' test_harness_mac test_rc_hosts_mac test_remedy_mac test_vendor_mac uncovered | sort)" "the Mac share runs macos and an uncovered command, without Linux candidates"
ran > "$T/covered"
TEST_OS=Linux bash "$T/share/.github/ci/share.sh" rest > "$T/out" 2>&1
check "$?" 0 "the twin's rest on Linux passes: macos leaves its suites to a Mac"
check "$(ran)" "uncovered" "  and runs none of the Mac-only suites there"
while IFS= read -r id; do
  TEST_OS=Linux bash "$T/share/.github/ci/share.sh" linux "$id" > "$T/out" 2>&1
  check "$?" 0 "the wired Linux job runs: $id"
  ran >> "$T/covered"
done < "$T/candidates"
check "$(sort "$T/covered")" "$(printf '%s\n' "$all" uncovered | sort)" "the PR's two shares execute every script exactly once"
(cd "$T/share" && TEST_OS=Darwin bash -c "$(cat "$T/whole-line")") > "$T/out" 2>&1
check "$?" 0 "the Mac whole line runs wharf-runs once, in lanes"
check "$(ran)" "$allbase" "the Mac whole line executes every script exactly once, the suites in parts whole"
TEST_OS=Darwin bash "$T/share/.github/ci/share.sh" whole > "$T/out" 2>&1
check "$?" 0 "share.sh whole passes on a Mac"
check "$(grep -c '^== lanes: [0-9]* at once' "$T/out")" 1 "  runs wharf-runs' check.sh once, not shard by shard"
check "$(grep -c '^== lanes: 3 at once' "$T/out")" 1 "  in its three lanes"
check "$(ran)" "$(printf '%s\n' "$allbase" uncovered | sort)" "  and executes every script exactly once"
check "$(grep -c "(in wharf-runs-core's run)" "$T/out")" 22 "  its summary names each other shard as run in the first one's"
CHECK_CMDS="$(cat "$T/commands")" python3 "$repo/modules/wharf-runs/bin/check_scope.py" \
  "$repo" origin/main modules/wharf-runs/tests/check.sh > "$T/scope"
check "$?" 0 "the shared scope reader accepts every shard command"
check "$(grep -c '^RUN' "$T/scope"):$(grep -c '^SKIP' "$T/scope")" "23:0" "a wharf-runs test change reaches all 23 shards for check and share.sh"
# check-scope: judges every shard's scripts (the cases here read the real tree's shards)
CHECK_CMDS="$(cat "$T/commands")" python3 "$repo/modules/wharf-runs/bin/check_scope.py" \
  "$repo" origin/main modules/wharf-runs/tests/test_autofinish.sh > "$T/scope-one"
check "$?" 0 "per-shard scope accepts one shard's script change"
check "$(grep -c '^RUN' "$T/scope-one"):$(grep -c '^SKIP' "$T/scope-one")" "3:20" "a shard script change reaches its own shard and the two that judge every shard (core, tools)"
CHECK_CMDS="$(cat "$T/commands")" python3 "$repo/modules/wharf-runs/bin/check_scope.py" \
  "$repo" origin/main modules/wharf-runs/tests/test_dispatch.sh > "$T/scope-parts"
check "$(grep -c '^RUN' "$T/scope-parts"):$(grep -c '^SKIP' "$T/scope-parts")" "6:17" "a part-split suite change reaches its four shards and the two judging ones alone"
printf 'test_extra\n' >> "$T/share/modules/wharf-runs/tests/suites"
bash "$T/share/.github/ci/share.sh" ids > "$T/out" 2>&1
check "$?" 2 "a broken shard partition refuses the ids"
check "$(grep -c 'wharf-runs-FAIL' "$T/out"):$(grep -c 'FAIL shard partition: test_extra' "$T/out")" "0:1" "  naming check.sh's own line, never as ids"
# the runner is held to its declared list (vouchable-stem D1-A): build-review vouches a stem tests/suites lists, so a
# runner that ran another set, or ran with no list, would let a stem vouch that no check runs
cp "$D/suites" "$T/share/modules/wharf-runs/tests/suites"
bash "$T/share/modules/wharf-runs/tests/check.sh" --list-shards | cut -f2 | tr ' ' '\n' | sed 's/:.*//' | sort -u > "$T/listed"
check "$(sed -e 's/#.*//' "$D/suites" | tr -s ' \t' '\n\n' | sed '/^$/d' | sort | diff - "$T/listed" >/dev/null && echo same)" "same" "check.sh's shards partition exactly the stems of tests/suites"
grep -v '^test_queue$' "$D/suites" > "$T/share/modules/wharf-runs/tests/suites"
bash "$T/share/modules/wharf-runs/tests/check.sh" --list-shards > "$T/out" 2>&1; rc=$?
check "$rc:$(grep -c 'FAIL shard partition: test_queue occurs 0 times' "$T/out")" "2:1" "a stem the list drops while a shard still names it: the runner refuses, so the list is what runs"
# a suite run in parts counts only with every part named: a copy whose pattern leaves dispatch-4 without suites
cp "$D/suites" "$T/share/modules/wharf-runs/tests/suites"
sed 's/dispatch-\[1-4\])/dispatch-[1-3])/' "$D/check.sh" > "$T/share/modules/wharf-runs/tests/check-parts.sh"
bash "$T/share/modules/wharf-runs/tests/check-parts.sh" --list-shards > "$T/out" 2>&1; rc=$?
check "$rc:$(grep -c "FAIL shard partition: test_dispatch's parts are \[1/4 2/4 3/4 \]" "$T/out")" "2:1" "a part no shard names: the runner refuses, so no part of a suite is lost silently"
rm -f "$T/share/modules/wharf-runs/tests/check-parts.sh" "$T/share/modules/wharf-runs/tests/suites"
bash "$T/share/modules/wharf-runs/tests/check.sh" --list-shards > "$T/out" 2>&1; rc=$?
check "$rc:$(grep -c 'FAIL tests/suites is missing' "$T/out")" "2:1" "no tests/suites: the runner refuses, never runs an empty set"
else
  echo "  --   skipped: no .github/ci/share.sh beside this module (a copy without the repo)"
fi

# check.sh's own stop code, cut from it, with a stand-in pgrep. A second TERM that lands in $(tree …)'s subshell as it
# starts ran the trap there, a race no case can time, so this holds the two walls: the subshell's children inherit all three
# signals ignored (the stand-in sends itself each and lives), and a word that is no pid above 1 never reaches kill. `kill` is a
# recorder, so nothing is signalled but the stand-ins themselves.
S="$T/stop"; mkdir -p "$S/bin" "$S/logs"
cat > "$S/bin/pgrep" <<SH
#!/bin/sh
for s in INT TERM HUP; do kill -\$s \$\$; done
echo lived >> "$S/lived"
[ "\$2" != 99999991 ] || echo "-1 0 1 00 01 lane-1.log 99999992"
SH
chmod +x "$S/bin/pgrep"
printf 'missing [head -1 0 1 4242]\n' > "$S/logs/lane-1.log"
{ printf 'logs=%s; lanes=(a b); streamed=0\n' "$S/logs"
  printf 'kill() { [ "$1" != -0 ] || return 1; printf "%%s\\n" "$*" >> %s; }   # -0 asks, and signals nothing\n' "$S/args"
  sed -n '/^tree() {/,/HUP$/p' "$D/check.sh"
  printf 'pids=(99999991)\ncommand kill -TERM $$\nsleep 5\n'; } > "$S/run.sh"
PATH="$S/bin:$PATH" bash "$S/run.sh" > "$S/out" 2>&1
check "$?" 143 "a stopped check exits 143"
check "$(sort -u "$S/lived" 2>/dev/null)" lived "a second INT, TERM or HUP is ignored while it lists a tree"
check "$(cat "$S/args")" "-TERM 99999991 99999992" "only whole numbers above 1 reach kill, never -1, 0, 1, 00, 01 or a log's words"

# Standalone wharf-runs/tests/check.sh wraps itself via launcher_sentinel_wrap so surviving lane
# grandchildren are drained on 3-lane normal exit, 1-lane --shard exit, and SIGTERM before removing
# the sentinel directory (suite-job-guard).
mkdir -p "$T/wr-behind"
printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s/wr-behind.calls"\necho "standin $*"\n' "$T" > "$T/wr-behind/launchctl"
chmod +x "$T/wr-behind/launchctl"
wr_path=""; _oifs="$IFS"; IFS=:
for _d in $PATH; do [ -n "${_LAUNCHER_SENTINEL:-}" ] && [ "$_d" = "$_LAUNCHER_SENTINEL/bin" ] && continue; wr_path="${wr_path:+$wr_path:}$_d"; done
IFS="$_oifs"
cp "$T/tree/tests/test_autofinish.sh" "$T/test_autofinish.orig"
wr_pid_gone() {
  python3 -c '
import os, subprocess, sys
pid = sys.argv[1].strip()
if not pid: print(0); sys.exit(0)
try:
    os.kill(int(pid), 0)
except ProcessLookupError:
    print(1); sys.exit(0)
except OSError:
    pass
r = subprocess.run(["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True, errors="replace")
st = r.stdout.strip() if r.returncode == 0 else "LIVE"
print(int(not st or st.startswith(("Z", "X"))))
' "$1"
}
cat > "$T/tree/tests/test_autofinish.sh" <<SH
#!/bin/sh
echo ran:test_autofinish
(sleep 15; launchctl bootstrap gui/501 /tmp/wr-gc-leak.plist) </dev/null >/dev/null 2>&1 &
echo "\$!" > "$T/wr-gc.pid"
SH
rm -f "$T/wr-behind.calls" "$T/wr-gc.pid"
env -u _LAUNCHER_SENTINEL PATH="$T/wr-behind:$wr_path" TEST_OS=Linux bash "$runner" > "$T/wr-3lane.out" 2>&1; rc=$?
check "$rc:$([ -f "$T/wr-behind.calls" ] && echo reached || echo clean):$(wr_pid_gone "$(cat "$T/wr-gc.pid" 2>/dev/null)")" "0:clean:1" \
  "standalone check.sh (3 lanes): surviving lane grandchild is drained before sentinel removal"
rm -f "$T/wr-behind.calls" "$T/wr-gc.pid"
env -u _LAUNCHER_SENTINEL PATH="$T/wr-behind:$wr_path" TEST_OS=Linux bash "$runner" --shard autofinish > "$T/wr-1lane.out" 2>&1; rc=$?
check "$rc:$([ -f "$T/wr-behind.calls" ] && echo reached || echo clean):$(wr_pid_gone "$(cat "$T/wr-gc.pid" 2>/dev/null)")" "0:clean:1" \
  "standalone check.sh (--shard, 1 lane): surviving lane grandchild is drained before sentinel removal"
cat > "$T/tree/tests/test_autofinish.sh" <<'SH'
#!/bin/sh
echo ran:test_autofinish
(trap 'kill "$_s" 2>/dev/null || true; launchctl bootstrap gui/501 /tmp/wr-drain-leak.plist || true; exit 0' TERM; sleep 15 & _s=$!; wait "$_s") </dev/null >/dev/null 2>&1 &
SH
rm -f "$T/wr-behind.calls"
env -u _LAUNCHER_SENTINEL PATH="$T/wr-behind:$wr_path" TEST_OS=Linux bash "$runner" --shard autofinish > "$T/wr-drain.out" 2>&1; rc=$?
check "$rc:$([ -f "$T/wr-behind.calls" ] && echo reached || echo clean):$(grep -c 'launchctl bootstrap gui/501 /tmp/wr-drain-leak.plist' "$T/wr-drain.out")" "1:clean:1" \
  "standalone check.sh: a surviving grandchild calling launchctl during drain fails naming the call without reaching the real launcher"
cat > "$T/tree/tests/test_autofinish.sh" <<'SH'
#!/bin/sh
launchctl bootstrap gui/501 /tmp/wr-direct-leak.plist || true
SH
rm -f "$T/wr-behind.calls"
env -u _LAUNCHER_SENTINEL PATH="$T/wr-behind:$wr_path" TEST_OS=Linux bash "$runner" --shard autofinish > "$T/wr-direct.out" 2>&1; rc=$?
check "$rc:$([ -f "$T/wr-behind.calls" ] && echo reached || echo clean):$(grep -c 'launchctl bootstrap gui/501 /tmp/wr-direct-leak.plist' "$T/wr-direct.out")" "1:clean:1" \
  "standalone check.sh: unstubbed launchctl bootstrap fails naming the call without reaching the launcher behind the sentinel"
cat > "$T/tree/tests/test_autofinish.sh" <<SH
#!/bin/sh
(trap '' TERM; : > "$T/wr-term.ready"; sleep 0.6; launchctl bootstrap gui/501 /tmp/wr-term-leak.plist || true; sleep 60) </dev/null >/dev/null 2>&1 &
echo "\$!" > "$T/wr-term.pid"
sleep 10
SH
rm -f "$T/wr-behind.calls" "$T/wr-term.ready" "$T/wr-term.pid"
wr_term_res=$(python3 -c '
import os, signal, subprocess, sys, time
runner, ready_f, pid_f, behind_f, path = sys.argv[1:6]
env = dict(os.environ, PATH=path, TEST_OS="Linux", LAUNCHER_SENTINEL_GRACE="2")
env.pop("_LAUNCHER_SENTINEL", None)
def pid_gone(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return True
    except OSError:
        pass
    r = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        return False
    st = r.stdout.strip()
    return not st or st.startswith(("Z", "X"))
p = subprocess.Popen(["bash", runner, "--shard", "autofinish"], env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
ready = False
spid = ""
try:
    end = time.monotonic() + 10.0
    while time.monotonic() < end:
        if os.path.exists(ready_f) and os.path.exists(pid_f) and os.path.getsize(pid_f) > 0:
            ready = True
            spid = open(pid_f).read().strip()
            break
        time.sleep(0.02)
    if ready:
        os.kill(p.pid, signal.SIGTERM)
        p.communicate(timeout=20)
finally:
    if p.poll() is None:
        try: os.killpg(p.pid, signal.SIGKILL)
        except OSError: pass
        try: p.communicate(timeout=2)
        except Exception: pass
time.sleep(0.7)
print(f"{int(ready)}:{p.returncode}:{int(bool(spid) and pid_gone(spid))}:{int(os.path.exists(behind_f))}")
' "$runner" "$T/wr-term.ready" "$T/wr-term.pid" "$T/wr-behind.calls" "$T/wr-behind:$wr_path" 2>&1)
check "$wr_term_res" "1:143:1:0" \
  "standalone check.sh: SIGTERM drains a TERM-ignoring grandchild before removing the sentinel"
mv "$T/test_autofinish.orig" "$T/tree/tests/test_autofinish.sh"

# suites-midnight-pin (2026-12-23): a suite that reads the day into a name and compares it with one a tool dates later fails
# when midnight passes between the two, so each such suite pins its day first (config_fixture.sh's pin_midday)
unpinned=""
for f in "$D"/*.sh; do
  day=$(grep -nE '^[A-Z]*TODAY=\$\(date ' "$f" | head -n 1 | cut -d: -f1); [ -n "$day" ] || continue
  pin=$(grep -nE '^pin_midday( |$)' "$f" | head -n 1 | cut -d: -f1)
  [ -n "$pin" ] && [ "$pin" -lt "$day" ] || unpinned="$unpinned ${f##*/}"
done
check "$unpinned" "" "every suite that reads the day into TODAY calls pin_midday first"

# a tool a suite starts from the bytecode cache runs as a plain start runs it (cached_start/, wharf-runs-test-time, 2026-12-28)
python3 "$D/test_cached_start.py" > "$T/cached.out" 2>&1; rc=$?; check "$rc" 0 "tools started from the bytecode cache (tests/test_cached_start.py)"
[ "$rc" = 0 ] || cat "$T/cached.out"

[ "$fails" = 0 ] && echo "test_shards: all passed" || echo "test_shards: $fails FAILED"
[ "$fails" = 0 ]
